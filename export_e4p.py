# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Build Emergency 4 light nodes from Blender objects and write them either as
# a new light prototype or into an existing prototype (replacing its lights).

import base64
import copy
import hashlib
import math
import os
import re

import bpy
from mathutils import Vector

from . import e4pfile
from .e4pfile import Node
from .gamedata import GameSpace, default_prototype_path, prototype_path_for
from .polygons import Limits, PolyStats, group_polygons, is_convex, object_polygons
from .properties import (
    BURNSTATUS_MAX, BURNSTATUS_MIN, CORONA_MAX, COORD_MAX, FLASHFREQ_MAX,
    FLASHOFFS_MAX, ILIMIT_MAX, LIGHT_TYPE_NAMES, bright_problem, burst_problem, clamp,
    flash_list,
    double_radiation,
    radiation_pieces, radiation_points, radiation_problem, texture_name,
)

def em4_color(rgb):
    """Blender colour (0..1 floats) -> unsigned 0xFFRRGGBB."""
    def c(v):
        return max(0, min(255, int(round(v * 255.0))))
    return 0xFF000000 | (c(rgb[0]) << 16) | (c(rgb[1]) << 8) | c(rgb[2])


def _finite(v):
    return all(math.isfinite(x) for x in v)


class ExportStats(PolyStats):
    def __init__(self):
        super().__init__()
        self.lights = 0
        self.objects = 0
        self.extra_lights = 0
        self.poly_parts = 0        # extra lights for polygons over the limit
        self.rad_parts = 0         # radiation-only lights (radiation pieces)
        self.flash_copies = 0      # the further flashes of Multi-Flash lights
        self.bright_polys = []     # lights with Bright Light and polygons
        self.rad_unlike = []       # radiation the game cannot show as one lightmap
        self.multi_flash = 0       # lights exported with more than one flash
        self.max_polys = 0
        self.warnings = []
        self.checks = []           # prototype.game_checks of the file written


def _warn_once(stats, msg):
    if msg not in stats.warnings:
        stats.warnings.append(msg)


def _game_point(space, p, stats, what):
    """World position -> game position, finite and within the game's range."""
    g = space.to_game(Vector(p))
    if not _finite(g):
        _warn_once(stats, "%s: invalid position - written as 0, 0, 0" % what)
        return Vector((0.0, 0.0, 0.0))
    if max(abs(g.x), abs(g.y), abs(g.z)) > COORD_MAX:
        _warn_once(stats, "%s: position more than %d game units from the model origin "
                          "- limited to %d" % (what, COORD_MAX, COORD_MAX))
        g = Vector([clamp(c, -COORD_MAX, COORD_MAX) for c in g])
    return g


def _quad_area(pts):
    """Area of a (possibly bent) quad: half the length of the cross product
    of its diagonals."""
    a, b, c, d = pts
    return 0.5 * ((c - a).cross(d - b)).length


def light_values(ls):
    """The light's game values, each limited to what Emergency 4 uses."""
    lt = ls.lighttype if ls.lighttype in LIGHT_TYPE_NAMES else '2'
    return {
        "flashfreq": clamp(ls.flashfreq, 0.0, FLASHFREQ_MAX, 0.0),
        "flashoffs": clamp(ls.flashoffs, 0.0, FLASHOFFS_MAX, 0.0),
        "coronasize": clamp(ls.corona, 0.0, CORONA_MAX, 20.0),
        "ilimit": clamp(ls.intensitylimit, 0.0, ILIMIT_MAX, 0.0),
        "lighttype": int(lt),
        "lightvis": min(max(int(ls.lightvis), 0), 2),
        "burnstatus": int(clamp(ls.burnstatus, BURNSTATUS_MIN, BURNSTATUS_MAX, 3)),
    }


def _point_node(p):
    n = Node("point")
    n.set_float("x", p[0])
    n.set_float("y", p[1])
    n.set_float("z", p[2])
    return n


def _light_node(ls, light_id, offset, corona, radiate, billboard, polys, space,
                stats, name, rad_pts):
    light = Node("light")
    vals = light_values(ls)

    # radiation area (always 4 points, world positions)
    pts = Node("points")
    for p in rad_pts:
        pts.children.append(_point_node(_game_point(space, p, stats, name + " radiation")))
    light.children.append(pts)

    polydata = Node("polydata")
    poly_color = em4_color(ls.polygoncolor)
    poly_tex = texture_name(ls, "polytexture_name")
    for world_pts, face_color in polys:
        lp = Node("litpolygon")
        for p in world_pts:
            lp.children.append(_point_node(_game_point(space, p, stats, name + " polygon")))
        lp.set_int("litpolycolor", face_color if face_color is not None else poly_color)
        lp.set_int("textured", 1 if ls.polyglow else 0)
        lp.set_str("texture", poly_tex)
        polydata.children.append(lp)
    polydata.set_int("polygon", 1 if polys else 0)
    light.children.append(polydata)

    light.set_int("id", light_id)
    light.set_int("radiate", 1 if radiate else 0)
    light.set_int("corona", 1 if corona else 0)
    light.set_int("billboard", 1 if billboard else 0)
    light.set_str("offset", offset)
    light.set_float("flashfreq", vals["flashfreq"])
    light.set_float("flashoffs", vals["flashoffs"])
    light.set_float("coronasize", vals["coronasize"])
    light.set_int("color", em4_color(ls.lightcolor))
    light.set_str("lightmap", texture_name(ls, "lightmap_name"))
    light.set_str("coronatex", texture_name(ls, "coronatex_name"))
    light.set_int("capintensity", 1 if ls.capint else 0)
    light.set_float("ilimit", vals["ilimit"])
    light.set_int("lighttype", vals["lighttype"])
    light.set_int("lightvis", vals["lightvis"])
    light.set_int("burnstatus", vals["burnstatus"])
    light.set_int("brightlight", 1 if ls.brightlight else 0)
    light.set_int("darklight", 1 if ls.polydarken else 0)
    return light


def build_lights(ob, first_id, depsgraph, space, limits, apply_modifiers, stats):
    """Light nodes for one object. A light with more polygons than the limit
    is written as several lights with identical settings and timing. Only the
    first one is lit (corona, radiation, billboard); the extra lights only
    carry polygons, like the polygon-only lights in the game files (offset
    0, 0, 0, no corona, no radiation).

    A radiation area with other than 4 corners is cut into 4-corner pieces
    (the game reads exactly 4 radiation points per light). The first piece is
    on the lit light, the others go onto the extra lights, and when there are
    not enough of those onto radiation-only lights (no corona, no polygons,
    offset 0, 0, 0 - 3,661 of these in the game and mod files)."""
    ls = ob.light_settings
    limits = limits.for_object(ob)
    polys = []
    if ob.type == 'MESH' and ls.showpoly:
        polys = object_polygons(ob, depsgraph, space, limits, apply_modifiers, stats)

    if ls.showcorona:
        o = _game_point(space, ob.matrix_world.translation, stats, ob.name + " corona")
        offset = "%d, %d, %d" % (round(o.x), round(o.y), round(o.z))
    elif ob.get("em4_offset") is not None and len(ob["em4_offset"]) == 3:
        # no corona, but the imported light had an offset: written back
        o = _game_point(space, ob.matrix_world @ Vector(ob["em4_offset"]), stats,
                        ob.name + " offset")
        offset = "%d, %d, %d" % (round(o.x), round(o.y), round(o.z))
    else:
        offset = "0, 0, 0"

    groups = group_polygons(polys, limits.max_polys, ob.matrix_world.translation)
    rad = radiation_points(ls)
    pieces = radiation_pieces(rad)
    count = max(len(groups), len(pieces) if ls.radiate else 1)
    nodes = []
    for i in range(count):
        first = i == 0
        group = groups[i] if i < len(groups) else []
        piece = pieces[i] if i < len(pieces) else pieces[0]
        nodes.append(_light_node(
            ls, first_id + i,
            offset if first else "0, 0, 0",
            ls.showcorona and first, ls.radiate and i < len(pieces), ls.fakevol and first,
            group, space, stats, ob.name, piece))
        stats.max_polys = max(stats.max_polys, len(group))
    # Multi-Flash: the whole light again for every further flash (more lights
    # at the same spot, as the game's own double flashes are built), each
    # with its own Flash Frequency, Flash Offset and Intensity Limit
    flashes = flash_list(ls)
    if len(flashes) > 1:
        base = list(nodes)
        for freq, offs, limit in flashes[1:]:
            for node in base:
                c = copy.deepcopy(node)
                c.set_int("id", first_id + len(nodes))
                c.set_float("flashfreq", clamp(freq, 0.0, FLASHFREQ_MAX, 0.0))
                c.set_float("flashoffs", clamp(offs, 0.0, FLASHOFFS_MAX, 0.0))
                c.set_float("ilimit", clamp(limit, 0.0, ILIMIT_MAX, 0.0))
                nodes.append(c)
    stats.extra_lights += len(nodes) - 1
    stats.poly_parts += max(0, len(groups) - 1)
    stats.rad_parts += count - max(1, len(groups))
    stats.flash_copies += len(nodes) - count
    stats.lights += len(nodes)
    stats.objects += 1

    vals = light_values(ls)
    raw = {"flashfreq": ls.flashfreq, "flashoffs": ls.flashoffs, "coronasize": ls.corona,
           "ilimit": ls.intensitylimit, "burnstatus": ls.burnstatus}
    for key, v in raw.items():
        v = float(v)
        if not math.isfinite(v) or abs(v - vals[key]) > 1e-6:
            stats.warnings.append("%s: %s %g is outside the game's range - written as %g"
                                  % (ob.name, key, v, vals[key]))
    if ls.radiate:
        if any(_quad_area([space.to_game(Vector(p)) for p in piece]) < 1.0 for piece in pieces):
            stats.warnings.append("%s: radiation corners lie on top of each other or in a line "
                                  "- that part of the radiation will not show" % ob.name)
        if len(rad) > 4 and not is_convex(rad):
            stats.warnings.append("%s: the radiation outline is not convex - its 4-corner "
                                  "pieces may overlap or reach outside it" % ob.name)
        if radiation_problem(rad):
            stats.rad_unlike.append(ob.name)
    problem = burst_problem(ls)
    if problem:
        stats.warnings.append("%s: Multi-Flash - %s" % (ob.name, problem))
    if bright_problem(ls, bool(polys)):
        stats.bright_polys.append(ob.name)
    if len(flashes) > 1:
        stats.multi_flash += 1
    if ls.showcorona and ls.corona <= 0.0:
        stats.warnings.append("%s: corona is on but Corona Size is 0" % ob.name)
    if not ls.showcorona and not polys and not ls.radiate:
        stats.warnings.append("%s: no corona, polygon or radiation - invisible in game" % ob.name)
    if ob.type == 'MESH' and ls.showpoly and not polys:
        stats.warnings.append("%s: 'Show Polygon' is on but no polygon is big enough to export" % ob.name)
    return nodes


def finish_warnings(stats):
    """Warnings about all the lights together, after build_lights ran for
    each of them."""
    names = stats.bright_polys
    if names:
        shown = ", ".join(names[:4]) + (", ..." if len(names) > 4 else "")
        stats.warnings.append(
            "%d light%s with Bright Light and polygons (%s): the game draws those polygons "
            "black as soon as the light flashes or the map's light level changes (a bug in "
            "the game) - turn Bright Light off (Check Prototype: Fix All Safe)"
            % (len(names), "" if len(names) == 1 else "s", shown))
    names = stats.rad_unlike
    if names:
        shown = ", ".join(names[:4]) + (", ..." if len(names) > 4 else "")
        stats.warnings.append(
            "%d light%s with a radiation the game cannot show as one lightmap (%s): not 4 "
            "corners (the game shows the whole lightmap again in each 4-corner piece) or a "
            "skewed 4-corner area (the lightmap is sheared) - Make Rectangle lays each out "
            "as one rectangle" % (len(names), "" if len(names) == 1 else "s", shown))


def _natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def light_objects(context, use_selection, use_collections):
    """Objects to export in the order they were added (Order), then by name
    ("Light 2" before "Light 10"); the light ids in the file follow this
    order, so renaming a light does not change them."""
    view_layer = context.view_layer
    candidates = []
    if use_collections:
        for col in bpy.data.collections:
            if col.name.split("_", 1)[0].startswith("EXI"):
                candidates += list(col.all_objects)
    else:
        candidates = list(context.scene.objects)
    seen = set()
    out = []
    for ob in candidates:
        if ob.name in seen:
            continue
        seen.add(ob.name)
        ls = getattr(ob, "light_settings", None)
        if ls is None or not ls.enable:
            continue
        if ob.type not in {'MESH', 'EMPTY'}:
            continue
        if not ob.visible_get(view_layer=view_layer):
            continue
        if use_selection and not ob.select_get(view_layer=view_layer):
            continue
        out.append(ob)
    out.sort(key=lambda o: (o.light_settings.light_index or 1 << 30, _natural_key(o.name)))
    return out


# ---------------------------------------------------------------------------
# Prototype files
# ---------------------------------------------------------------------------

def _lights_node(proto):
    lights = proto.child("lights")
    if lights is None:
        lights = Node("lights")
        # stock order: Children, PhysicsObject, RouterCollisions, animations,
        # defanim, commands, lights, ...
        idx = next((i + 1 for i, c in enumerate(proto.children) if c.name == "commands"),
                   len(proto.children))
        proto.children.insert(idx, lights)
    return lights


# ---------------------------------------------------------------------------
# The prototype kept in the .blend (everything except the lights)
# ---------------------------------------------------------------------------

def remember_prototype(scene, filepath, data=None):
    """Keep a copy of a prototype file in the scene, so an export can write
    back every setting, command, child, physics, ... unchanged."""
    if data is None:
        with open(filepath, "rb") as f:
            data = f.read()
    s = scene.em4_lights
    s.proto_data = base64.b64encode(data).decode("ascii")
    s.proto_file = filepath
    scene[STAMP_PROP] = file_digest(data)
    # the file now has its own commands and settings: nothing left to write
    from .commands import reset
    reset(scene)
    s.proto_edits = ""
    from .parts import clear_edits
    clear_edits(scene)          # applied part edits are in the file now


def kept_prototype(scene):
    """(header path, roots) of the prototype kept in the scene, or None."""
    s = scene.em4_lights
    if not s.proto_data:
        return None
    try:
        return e4pfile.loads(base64.b64decode(s.proto_data))
    except (ValueError, e4pfile.E4PError):
        return None


def forget_prototype(scene):
    scene.em4_lights.proto_data = ""
    scene.em4_lights.proto_file = ""
    scene.em4_lights.proto_edits = ""
    if STAMP_PROP in scene:
        del scene[STAMP_PROP]
    from .parts import clear_edits
    clear_edits(scene)


# ---------------------------------------------------------------------------
# Load / Update Prototype (2.9)
# ---------------------------------------------------------------------------

STAMP_PROP = "em4_proto_stamp"   # scene: digest of the file as last read / written
_changed_cache = {}


def file_digest(data):
    return hashlib.sha1(data).hexdigest()


def file_changed(scene):
    """True when the kept prototype's file changed since this scene read
    or wrote it (saved by the game's editor); False when not, or unknown.
    The panel asks at every redraw: the file is read again only when its
    time or size changes."""
    s = scene.em4_lights
    if not s.proto_file or not s.proto_data:
        return False
    f = bpy.path.abspath(s.proto_file)
    try:
        st = os.stat(f)
    except OSError:
        return False
    stamp = scene.get(STAMP_PROP)
    key = (f, st.st_mtime_ns, st.st_size, stamp or hash(s.proto_data))
    hit = _changed_cache.get(scene.as_pointer())
    if hit is not None and hit[0] == key:
        return hit[1]
    try:
        with open(f, "rb") as fh:
            data = fh.read()
    except OSError:
        return False
    if stamp:
        changed = file_digest(data) != stamp
    else:
        # kept before 2.9: the kept copy is the file as last read or written,
        # unless part changes went into it since (then: unknown)
        from .parts import pending
        changed = not pending(scene) and base64.b64decode(s.proto_data) != data
    _changed_cache[scene.as_pointer()] = (key, changed)
    return changed


def waiting_changes(scene):
    """What this scene changed in the kept prototype and has not exported
    yet, in words ('' for nothing)."""
    from .parts import pending
    s = scene.em4_lights
    out = []
    n = pending(scene)
    if n:
        out.append("%d part change%s" % (n, "" if n == 1 else "s"))
    if s.commands_edited:
        out.append("commands")
    if s.proto_edits:
        out.append("settings")
    return ", ".join(out)


def _proto_of(roots):
    return next((r for r in roots if r.name == "Prototype"), None) if roots else None


def _parts_bytes(roots):
    """What Show Parts shows of a prototype (children, doors, wheels,
    superstructures, physics) as bytes."""
    proto = _proto_of(roots)
    if proto is None:
        return None
    nodes = [c for c in proto.children
             if c.name in ("Children", "Doors", "Wheels", "Superstructures", "PhysicsObject")]
    return e4pfile.dumps("mod:Prototypes/parts.e4p", nodes) if nodes else b""


def refresh_parts(context, old):
    """Show the kept prototype's parts again when they are not the ones
    shown (2.9): after the game's editor moved, added or removed parts
    (Update Prototype, an export into the changed file), or another
    prototype was kept, the shown parts were the old ones - and Apply
    Parts wrote by their places onto other parts. old: (path, roots) kept
    before, or None. Returns the number of parts shown again."""
    from . import parts
    scene = context.scene
    if not parts.part_objects(scene):
        return 0
    new = kept_prototype(scene)
    if new is None:
        parts.remove_parts(context)
        return 0
    if old is not None and _parts_bytes(old[1]) == _parts_bytes(new[1]):
        return 0
    flags = (list(scene.get(parts.FLAGS_PROP, [])) + [1, 1, 1])[:3]
    n, _notes = parts.build_parts(context, bool(flags[0]), bool(flags[1]), bool(flags[2]))
    return n


def update_prototype(context):
    """Read the kept prototype's file again - after it was changed in the
    game's editor (Update Prototype, 2.9). The kept copy becomes the file
    as it is now with this scene's part changes not exported yet on top
    (they keep waiting, each on its own part); changed commands and
    settings keep waiting too (export writes them over the file's). The
    scene's lights stay. Shown parts are shown again. Returns {changed,
    notes, shown, waiting}."""
    from . import parts
    scene = context.scene
    s = scene.em4_lights
    f = bpy.path.abspath(s.proto_file) if s.proto_file else ""
    if not f or not os.path.isfile(f):
        raise RuntimeError("The prototype's file is not there (moved or deleted?): %s"
                           % (s.proto_file or "no file"))
    if parts.editing(scene):
        raise RuntimeError("Finish Edit Parts first (Apply or Cancel)")
    with open(f, "rb") as fh:
        data = fh.read()
    path, roots = e4pfile.loads(data)
    proto = _proto_of(roots)
    if proto is None:
        raise RuntimeError("%s has no Prototype node" % os.path.basename(f))
    if parts.part_objects(scene):
        parts.apply_parts(context)       # parts moved here and not applied: kept too
    old = kept_prototype(scene)
    old_proto = _proto_of(old[1]) if old else None
    notes = parts.rebase(scene, old_proto, proto)
    if old_proto is not None:
        def lights(p):
            n = p.child("lights")
            return e4pfile.dumps("mod:Prototypes/lights.e4p", [n]) if n is not None else b""
        if lights(old_proto) != lights(proto):
            notes.append("The file's lights are not the ones this scene last wrote (changed "
                         "in the editor?) - an export writes the scene's lights over them; "
                         "Import Lights brings the file's in")
    new_data = e4pfile.dumps(path, roots)
    e4pfile.loads(new_data)                  # must read back
    changed = old is None or e4pfile.dumps(old[0], old[1]) != new_data
    s.proto_data = base64.b64encode(new_data).decode("ascii")
    scene[STAMP_PROP] = file_digest(data)
    shown = refresh_parts(context, old)
    return {"changed": changed, "notes": notes, "shown": shown,
            "waiting": waiting_changes(scene)}


def load_prototype(context, filepath, lights=False, show_parts=True):
    """Keep a prototype in the scene (Load Prototype, 2.9): what Import
    Lights' Keep Prototype does, with its lights imported only when lights
    is True. Changes waiting for the prototype kept before are dropped. The
    parts shown are this prototype's (show_parts), none otherwise.
    Returns {proto, lights, notes, shown}."""
    from . import parts
    from .import_e4p import import_lights
    scene = context.scene
    if parts.editing(scene):
        raise RuntimeError("Finish Edit Parts first (Apply or Cancel)")
    _path, roots = e4pfile.load(filepath)
    proto = _proto_of(roots)
    if proto is None:
        raise RuntimeError("%s has no Prototype node" % os.path.basename(filepath))
    notes = []
    dropped = waiting_changes(scene) if scene.em4_lights.proto_data else ""
    if dropped:
        notes.append("Not exported, dropped: %s for %s" % (
            dropped, os.path.basename(scene.em4_lights.proto_file) or "the prototype kept before"))
    made = []
    if lights:
        made, warnings, _p = import_lights(context, filepath)
        notes += warnings[:10]
    remember_prototype(scene, filepath)
    shown = 0
    if show_parts:
        flags = (list(scene.get(parts.FLAGS_PROP, [])) + [1, 1, 1])[:3]
        shown, more = parts.build_parts(context, bool(flags[0]), bool(flags[1]), bool(flags[2]))
        notes += more
    elif parts.part_objects(scene):
        parts.remove_parts(context)          # the prototype kept before's
    return {"proto": proto, "lights": made, "notes": notes, "shown": shown}


def is_light_only(roots):
    """True for a prototype that only holds lights (what 'New Light
    Prototype' writes) - nothing would be lost by replacing it."""
    proto = next((r for r in roots if r.name == "Prototype"), None)
    if proto is None:
        return True
    for c in proto.children:
        if c.name in ("lights", "defanim"):
            continue
        if c.children:
            return False
        if c.name not in ("Children", "animations", "commands"):
            return False
    return True


def prototype_summary(roots):
    """Short facts about a prototype for the panel."""
    proto = next((r for r in roots if r.name == "Prototype"), None)
    if proto is None:
        return None
    def kids(name):
        n = proto.child(name)
        return [c for c in n.children] if n is not None else []
    return {
        "name": proto.get("Name", ""),
        "model": proto.get("ModelName", ""),
        "tasktype": proto.get("TaskType"),
        "person": proto.get("Role") is not None,
        "commands": [c.get("name", "") for c in kids("commands")],
        "children": len(kids("Children")) + len(kids("Superstructures")) + len(kids("Doors")),
        "animations": len(kids("animations")),
        "lights": sum(1 for c in kids("lights") if c.name == "light"),
        "physics": proto.child("PhysicsObject") is not None,
    }


def _fingerprint(path, roots):
    """The file's bytes without its lights - must not change on export."""
    r = copy.deepcopy(roots)
    for proto in r:
        if proto.name == "Prototype":
            n = proto.child("lights")
            if n is not None:
                n.children = []
    return e4pfile.dumps(path, r)


def _same_file(a, b):
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) ==         os.path.normcase(os.path.abspath(bpy.path.abspath(b)))


def _backup(filepath):
    """The original as '<file>.bak' once, a dated copy before every write."""
    from .workbench import make_backup
    made = make_backup(filepath)
    if made:
        return made
    return None


def _check_file(p, data, header_path, n_lights):
    """Raise RuntimeError unless file p holds exactly data: a prototype with
    this stored path and this many lights."""
    with open(p, "rb") as f:
        got = f.read()
    if got != data:
        raise RuntimeError("the file on disk differs from what was written (%d of %d bytes)"
                           % (len(got), len(data)))
    try:
        hp, roots = e4pfile.loads(got)
    except e4pfile.E4PError as exc:
        raise RuntimeError("it does not read back: %s" % exc)
    if hp != header_path:
        raise RuntimeError("its stored path reads back as %r" % hp)
    proto = next((r for r in roots if r.name == "Prototype"), None)
    if proto is None:
        raise RuntimeError("no Prototype node reads back")
    lights = proto.child("lights")
    n = sum(1 for l in lights.children if l.name == "light") if lights is not None else -1
    if n_lights is not None and n != n_lights:
        raise RuntimeError("%d lights read back, %d were written" % (n, n_lights))


def write_verified(filepath, data, header_path, n_lights=None):
    """Write a prototype so it is either written completely or not at all:
    to '<file>.tmp', read back and compared, moved over the file, read back
    again. On any failure the old file is put back byte for byte (a new one
    removed) and RuntimeError says what happened."""
    old = None
    if os.path.isfile(filepath):
        with open(filepath, "rb") as f:
            old = f.read()
    tmp = filepath + ".tmp"
    name = os.path.basename(filepath)
    replaced = False
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _check_file(tmp, data, header_path, n_lights)
        os.replace(tmp, filepath)
        replaced = True
        _check_file(filepath, data, header_path, n_lights)
    except (OSError, RuntimeError) as exc:
        kept = "the old file is unchanged" if old is not None else "no file was written"
        if replaced:
            try:
                if old is None:
                    os.remove(filepath)
                else:
                    with open(tmp, "wb") as f:
                        f.write(old)
                    os.replace(tmp, filepath)
            except OSError as exc2:
                kept = ("putting the old file back failed too (%s) - restore it from its "
                        ".bak" % exc2)
        raise RuntimeError("Writing %s failed: %s - %s" % (name, exc, kept))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


REPORT_KEY = "em4_last_export"


def store_report(scene, ok, filepath, message, warnings=(), checks=()):
    """Keep the last export's result on the scene for the Last Export box."""
    import json
    import time
    rep = {"ok": bool(ok), "file": filepath or "", "message": message or "",
           "warnings": [str(w) for w in list(warnings)[:40]],
           "checks": [[str(l), str(t)] for l, t in list(checks)[:40]],
           "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        scene[REPORT_KEY] = json.dumps(rep)
    except (TypeError, AttributeError, RuntimeError):
        pass


def last_report(scene):
    """The dict store_report kept, or None."""
    import json
    raw = scene.get(REPORT_KEY) if scene is not None else None
    if not isinstance(raw, str):
        return None
    try:
        rep = json.loads(raw)
    except ValueError:
        return None
    return rep if isinstance(rep, dict) else None


def check_lights(context, use_selection=False, use_collections=False):
    """Run every export check without writing anything. Returns ExportStats
    (lights, extra lights, warnings)."""
    space = GameSpace.from_scene(context.scene)
    limits = Limits.from_scene(context.scene)
    depsgraph = context.evaluated_depsgraph_get()
    obs = light_objects(context, use_selection, use_collections)
    stats = ExportStats()
    for a, b in double_radiation(obs, space):
        stats.warnings.append(
            "%s and %s radiate at the same spot with the same timing - the radiation is "
            "drawn twice (brighter). Turn Radiation off on one of them" % (a.name, b.name))
    next_id = 1
    for ob in obs:
        next_id += len(build_lights(ob, next_id, depsgraph, space, limits, True, stats))
    finish_warnings(stats)
    max_lights = getattr(context.scene.em4_lights, "max_lights", 0)
    if max_lights and stats.lights > max_lights:
        stats.warnings.append("%d lights (more than 'Warn Above Lights', %d) - very many lights cost "
                              "frame rate; the game itself has no fixed limit this low"
                              % (stats.lights, max_lights))
    return stats


def export(context, filepath, *, mode='NEW', merge_mode='REPLACE',
           use_selection=False, use_collections=False, apply_modifiers=True,
           model_name="", prototype_path="", export_xml=False,
           space=None, limits=None, template=None, template_name="",
           physics='COPY', keep_children=True, fit_selected=False, kind=None):
    """Write the lights. Returns (stats, message).

    mode KEEP:  into the existing file at filepath (only its lights change);
                when there is none, a copy of the prototype kept from import
                with the new lights. Without either, a new light prototype.
    mode MERGE: into the existing file at filepath (must exist).
    mode NEW:   a new prototype. With template (a Prototype node) a copy of
                it without its lights - settings, commands, children,
                physics (fitted to the model with physics FIT / BOX) - else
                one made from scratch (kind 'VEHICLE' / 'OBJECT', None: by
                the Prototypes folder it is saved in) that always gets a
                physics box. An empty model_name is the scene's model (the
                .v3o it was imported from / exported to).

    The game checks (prototype.game_checks) run before writing: an ERROR
    writes nothing. Every write is verified (written to a .tmp, read back,
    compared, then put in place and read again); if anything fails the old
    file is put back as it was."""
    if space is None:
        space = GameSpace.from_scene(context.scene)
    if limits is None:
        limits = Limits.from_scene(context.scene)

    # leave Edit Mode so mesh edits are included
    active = context.view_layer.objects.active
    if active is not None and active.mode != 'OBJECT':
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except RuntimeError:
            raise RuntimeError("Could not switch to Object Mode - switch manually and export again")

    depsgraph = context.evaluated_depsgraph_get()
    obs = light_objects(context, use_selection, use_collections)
    if not obs:
        raise RuntimeError("No objects with 'Enable Light' to export "
                           "(check Selection Only / By Collection and hidden objects)")

    stats = ExportStats()
    scene = context.scene
    exists = os.path.isfile(filepath)
    source = "new"
    note = ""
    roots = None
    n_parts = 0
    if mode == 'KEEP':
        if exists:
            mode = 'MERGE'
        else:
            kept = kept_prototype(scene)
            if kept is not None:
                path, roots = kept
                old_path = path
                path = prototype_path.strip() or default_prototype_path(filepath)
                source = "kept"
                mode = 'MERGE'
                if path != old_path:
                    note = "prototype path set to %s" % path
            else:
                mode = 'NEW'
                stats.warnings.append(
                    "No prototype imported and no file to write into - wrote a new light "
                    "prototype (its vehicle settings are defaults)")
    elif mode == 'NEW' and exists and not _same_file(filepath, scene.em4_lights.proto_file):
        try:
            _p, old = e4pfile.load(filepath)
        except e4pfile.E4PError:
            old = None
        if old is not None and not is_light_only(old):
            raise RuntimeError(
                "%s is a full prototype (settings, commands, physics...) this scene did not "
                "make - 'New Prototype' would replace it. Use 'Keep Prototype', or save the "
                "new one under another name" % os.path.basename(filepath))

    if mode == 'MERGE':
        if roots is None:
            if not exists:
                raise RuntimeError("Prototype to add the lights to does not exist: %s" % filepath)
            path, roots = e4pfile.load(filepath)
            source = "file"
            # a file moved or renamed outside the editor: point its path at
            # where it is now (the game looks prototypes up by this path)
            here = prototype_path_for(filepath)
            if here and here.lower() != path.lower():
                note = "prototype path updated from %s to %s" % (path, here)
                path = here
        proto = next((r for r in roots if r.name == "Prototype"), None)
        if proto is None:
            raise RuntimeError("%s has no Prototype node" % os.path.basename(filepath))
        from .commands import apply_to
        from . import protoattrs
        n_commands = apply_to(scene, proto)
        n_settings = protoattrs.apply_to(scene, proto)
        from . import parts
        if source == "kept" or _same_file(filepath, scene.em4_lights.proto_file):
            # the kept copy has the parts added / removed already; the file
            # on disk gets them now
            n_parts, part_notes = parts.apply_to(scene, proto, structure=(source == "file"))
            stats.warnings += part_notes
        elif parts.pending(scene):
            stats.warnings.append(
                "The Prototype Parts changes are for %s - not written into this file"
                % os.path.basename(scene.em4_lights.proto_file))
        before = _fingerprint(path, roots)
        lights = _lights_node(proto)
        if merge_mode == 'REPLACE':
            lights.children = []
            first_id = 1
        else:
            ids = [int(l.get("id", 0)) for l in lights.children if l.name == "light"]
            first_id = (max(ids) + 1) if ids else 1
    else:
        name = os.path.splitext(os.path.basename(filepath))[0]
        path = prototype_path.strip() or default_prototype_path(filepath)
        from . import prototype as P
        if isinstance(template, str):
            # a file path / 'mod:Prototypes/...' given instead of the node
            tpath = P.resolve_template(template, scene)
            if not tpath:
                raise RuntimeError("Template prototype not found: %s" % template)
            template_name = template_name or os.path.basename(tpath)
            template = P.load_template(tpath)[1]
        notes = []
        model_name = (model_name or "").strip()
        if not model_name:
            auto, mfile = P.scene_model_name(context)
            if auto:
                model_name = auto
                notes.append("Model %s (the model in the scene)" % auto)
            elif mfile:
                stats.warnings.append(
                    "The scene's model %s is not inside a 'Models' folder - the game loads "
                    "models from <mod>/Models/...; set Model" % os.path.basename(mfile))
        if template is None:
            kind = kind or P.kind_for_folder(P.folder_of(path))
            if kind == 'PERSON':
                raise RuntimeError(
                    "A person cannot be made from scratch (it needs a person's settings, "
                    "voice and animations) - pick a person prototype as the template. "
                    "Nothing was written")
        else:
            kind = None
        bounds = None
        if physics in ('FIT', 'BOX') or template is None:
            bounds = P.model_bounds(context, space, fit_selected)
        proto, more = P.build(template, name, model_name, physics=physics,
                              keep_children=keep_children, bounds=bounds,
                              kind=kind, scene=scene)
        notes += more
        roots = [proto]
        if template is not None:
            source = "template"
            note = "; ".join(["made from %s" % (template_name or "the template")] + notes)
        elif notes:
            note = "; ".join(notes)
        if exists:
            note += ("; " if note else "") + "the old file was backed up"
        from .commands import apply_to
        from . import protoattrs
        n_commands = apply_to(scene, proto)
        n_settings = protoattrs.apply_to(scene, proto)
        lights = proto.child("lights")
        first_id = 1

    for a, b in double_radiation(obs, space):
        stats.warnings.append(
            "%s and %s radiate at the same spot with the same timing - the radiation is "
            "drawn twice (brighter). Turn Radiation off on one of them" % (a.name, b.name))

    next_id = first_id
    for ob in obs:
        nodes = build_lights(ob, next_id, depsgraph, space, limits, apply_modifiers, stats)
        lights.children.extend(nodes)
        next_id += len(nodes)
    finish_warnings(stats)

    total = sum(1 for l in lights.children if l.name == "light")
    max_lights = getattr(context.scene.em4_lights, "max_lights", 0)
    if max_lights and total > max_lights:
        stats.warnings.append("The prototype now has %d lights (more than 'Warn Above Lights', %d) - "
                              "very many lights cost frame rate" % (total, max_lights))

    from . import prototype as P
    if source in ("new", "template"):
        # a new prototype: the editor's checklist for what it now has
        P.update_checklist(proto, lights=total)
    checks = P.game_checks(proto, path, filepath, scene, total)
    stats.checks = checks
    if source in ("new", "template"):
        # (an existing prototype only gets its lights changed: what else is
        # wrong in it was so before - the report shows it, nothing blocks)
        errors = [t for lvl, t in checks if lvl == 'ERROR']
        if errors:
            raise RuntimeError("Not written - the editor / the game could not use it: %s"
                               % "; ".join(errors))
        for lvl, t in checks:
            if lvl == 'WARNING':
                _warn_once(stats, t)

    data = e4pfile.dumps(path, roots)
    e4pfile.loads(data)  # sanity check: must read back
    if mode == 'MERGE' and merge_mode == 'REPLACE' and _fingerprint(path, roots) != before:
        raise RuntimeError("Internal error: something besides the lights would change - "
                           "nothing was written")

    backup = _backup(filepath) if exists else None
    write_verified(filepath, data, path, total)

    if export_xml:
        with open(filepath + ".xml", "w", encoding="utf-8", newline="\n") as f:
            f.write(e4pfile.to_xml(path, roots))

    from . import unitfile
    try:
        unit_msg = unitfile.apply(scene)
    except OSError as exc:
        unit_msg = ""
        stats.warnings.append("Could not write the unit file: %s" % exc)

    if mode == 'MERGE' or source == "template":
        # the .blend now keeps this version (editor changes included); with a
        # new prototype from a template, Keep Prototype exports go on from it
        old_kept = kept_prototype(scene)
        remember_prototype(scene, filepath, data)
        if refresh_parts(context, old_kept):
            note += ("; " if note else "") + "the parts are shown again (the file's differ)"

    msg = "Exported %d lights (%d polygons) to %s" % (stats.lights, stats.polygons,
                                                     os.path.basename(filepath))
    if source == "file":
        msg += " - everything else in the prototype kept"
    elif source == "kept":
        msg += " - new file from the imported prototype, all its settings kept"
    elif source == "template":
        msg += " - a new prototype"
    if note:
        msg += "; " + note
    if n_commands is not None:
        msg += "; %d commands written" % n_commands
    if n_settings:
        msg += "; %d prototype settings changed" % n_settings
    if n_parts:
        msg += "; %d parts moved / sized" % n_parts
    if unit_msg:
        msg += "; " + unit_msg
    if stats.extra_lights:
        parts = []
        if stats.poly_parts:
            parts.append("%d for polygons over the %d-polygon limit"
                         % (stats.poly_parts, limits.max_polys))
        if stats.rad_parts:
            parts.append("%d radiation piece%s (radiation with more than 4 corners)"
                         % (stats.rad_parts, "" if stats.rad_parts == 1 else "s"))
        if stats.flash_copies:
            parts.append("%d further Multi-Flash flash%s"
                         % (stats.flash_copies, "" if stats.flash_copies == 1 else "es"))
        msg += "; %d more light%s at the same spot%s: %s" % (
            stats.extra_lights, "" if stats.extra_lights == 1 else "s",
            "" if stats.extra_lights == 1 else "s", ", ".join(parts))
    if backup:
        msg += " (backup: %s)" % os.path.basename(backup)
    return stats, msg
