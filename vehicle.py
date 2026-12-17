# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# 3.0: the whole vehicle in one go.
#
#   * Make Part Prototype: selected meshes (a wheel, a door, a cannon, a
#     light bar) become a prototype of their own - their own .v3o and .e4p
#     in the mod, with the settings the game's own parts of that kind have -
#     and are added to the vehicle at their place with a new ID. The meshes
#     are then marked and left out of the vehicle's model (a part is never
#     baked into the body).
#   * Export Vehicle: the checks, then the prototype (lights, settings,
#     commands, part changes), the unit file and the body's .v3o in one go,
#     each file backed up first.
#   * Check Mod: every prototype of the mod - reads, writes back byte for
#     byte, its stored path is where it is, its model and child files
#     exist, no two parts or lights share an ID - with the safe fixes.
#   * Update Automatically: the kept prototype is read again by itself when
#     the game's editor saved it (Update Prototype, with the changes not
#     exported kept).
#   * Find Prototype: load a prototype of the mod or the game by typing part
#     of its name.
#
# The values of a new part's prototype are those most of the game's own
# have (statistics over the part prototypes of the 684 stock vehicles and of
# the mods' children): no physics, no burned models, and
#   Wheels / Doors   Placement 1, Lit 0, Collision 1, TerrainClass 0, FakeShadow 0
#   Superstructures  Placement 1, Lit 1, Collision 1, TerrainClass 1, FakeShadow 0
#   Children         Placement 3, Lit 1, Collision 1, TerrainClass 0, FakeShadow 1
# and EditingNotes 2097183. The game's part files sit in the vehicles' own
# Prototypes folders (Prototypes/Vehicles/...), so a new part goes next to
# its vehicle, its model next to the vehicle's model.

import copy
import os
import re
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from mathutils import Matrix, Vector

from . import e4pfile, gamedata
from .properties import alert_label

SOURCE_TAG = "em4_part_source"      # a mesh made a part prototype: its .e4p ('mod:...')
AUTO_NOTE = "em4_auto_update_note"  # scene: what the last automatic Update did

PART_VALUES = {
    "Wheels": {"Placement": 1, "Lit": 0, "Collision": 1, "TerrainClass": 0, "FakeShadow": 0},
    "Doors": {"Placement": 1, "Lit": 0, "Collision": 1, "TerrainClass": 0, "FakeShadow": 0},
    "Superstructures": {"Placement": 1, "Lit": 1, "Collision": 1, "TerrainClass": 1,
                        "FakeShadow": 0},
    "Children": {"Placement": 3, "Lit": 1, "Collision": 1, "TerrainClass": 0, "FakeShadow": 1},
}
PART_EDITING_NOTES = 2097183
GROUP_WORD = {"Children": "child", "Wheels": "wheel", "Doors": "door",
              "Superstructures": "superstructure"}
_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def _same(a, b):
    return bool(a and b) and os.path.normcase(os.path.normpath(os.path.abspath(a))) == \
        os.path.normcase(os.path.normpath(os.path.abspath(b)))


def game_data():
    game = gamedata.game_folder()
    return os.path.join(game, "Data") if game else ""


def in_game_data(path):
    """True for a file inside the game's own Data folder (never written)."""
    data = game_data()
    if not data or not path:
        return False
    a = os.path.normcase(os.path.normpath(os.path.abspath(path)))
    d = os.path.normcase(os.path.normpath(os.path.abspath(data)))
    return a == d or a.startswith(d + os.sep)


def rel_folder(mod_path, top):
    """'mod:Prototypes/Vehicles/ZZ/x.e4p', 'Prototypes' -> 'Vehicles/ZZ'
    (the folder under top), '' when the path is not under top."""
    p = str(mod_path or "").replace("\\", "/")
    if p.lower().startswith("mod:"):
        p = p[4:]
    bits = [b for b in p.split("/") if b]
    if len(bits) < 2 or bits[0].lower() != top.lower():
        return ""
    return "/".join(bits[1:-1])


def mod_file(mod, rel):
    """The file for 'Prototypes/a/b.e4p' in the mod: existing folders found
    whatever their case, the rest as written."""
    bits = [b for b in rel.replace("\\", "/").split("/") if b]
    cur = mod
    for i, b in enumerate(bits[:-1]):
        nxt = gamedata.find_dir_ci(cur, b)
        if not nxt:
            return os.path.join(cur, *bits[i:])
        cur = nxt
    if os.path.isdir(cur):
        for e in os.listdir(cur):
            if e.lower() == bits[-1].lower():
                return os.path.join(cur, e)
    return os.path.join(cur, bits[-1])


def clean_name(name):
    return _BAD_NAME.sub("_", str(name or "")).strip().strip(".")


def _writable_mod(scene):
    mod = gamedata.mod_folder(scene)
    if not mod:
        raise RuntimeError("Set the Mod folder (Folders & Scale): the files go into your mod")
    if in_game_data(mod) or _same(mod, game_data()):
        raise RuntimeError("The mod folder is the game's Data folder - the game's files are "
                           "never written; set your mod")
    return mod


def part_paths(scene, name):
    """{'e4p', 'e4p_mod', 'v3o', 'v3o_mod'} of a new part called name: next
    to the vehicle's prototype and its model, in the mod."""
    from .parts import _kept
    mod = _writable_mod(scene)
    hp, _roots, proto = _kept(scene)
    pf = rel_folder(hp, "Prototypes") or "Vehicles"
    mf = rel_folder(str(proto.get("ModelName", "") or "") if proto is not None else "",
                    "Models") or pf
    e4p_rel = "Prototypes/%s/%s.e4p" % (pf, name)
    v3o_rel = "Models/%s/%s.v3o" % (mf, name)
    return {"e4p": mod_file(mod, e4p_rel), "e4p_mod": "mod:" + e4p_rel,
            "v3o": mod_file(mod, v3o_rel), "v3o_mod": "mod:" + v3o_rel}


# ---------------------------------------------------------------------------
# Writing a v3o with the EM4 v3o importer/exporter
# ---------------------------------------------------------------------------

def v3o_problem(scene):
    """Why no v3o can be written now, or ''."""
    if not hasattr(bpy.ops.export_scene, "v3o"):
        return "The EM4 v3o importer/exporter add-on is not enabled - it writes the models"
    return gamedata.v3o_scale_problem(int(round(scene.em4_lights.model_scale)))


def write_v3o(context, objects, filepath, shift=None):
    """Write these meshes as one .v3o with the scene's scale and axes. With
    shift (a Blender point) temporary copies are written, moved so that
    point is the model's origin (the meshes themselves do not move)."""
    scene = context.scene
    why = v3o_problem(scene)
    if why:
        raise RuntimeError(why)
    s = scene.em4_lights
    vl = context.view_layer
    before = list(context.selected_objects)
    active = vl.objects.active
    col = None
    copies = []
    try:
        if shift is not None:
            col = bpy.data.collections.new("EM4 Part Export")
            scene.collection.children.link(col)
            move = Matrix.Translation(-Vector(shift))
            for ob in objects:
                c = ob.copy()
                c.animation_data_clear()
                for key in (SOURCE_TAG, "em4_v3o_file"):
                    if key in c:
                        del c[key]
                c.parent = None
                c.constraints.clear()
                col.objects.link(c)
                c.matrix_world = move @ ob.matrix_world
                copies.append(c)
            chosen = copies
        else:
            chosen = list(objects)
        for o in before:
            o.select_set(False)
        for o in chosen:
            o.hide_set(False)
            o.select_set(True)
        vl.objects.active = chosen[0]
        vl.update()
        d = os.path.dirname(filepath)
        if d:
            os.makedirs(d, exist_ok=True)
        res = bpy.ops.export_scene.v3o(
            filepath=filepath, use_selection=True, use_naming=False, center_objects=False,
            use_mesh_modifiers=True, global_scale=int(round(s.model_scale)),
            axis_forward=s.axis_forward, axis_up=s.axis_up, show_alpha=False,
            write_vmo=False)
        if 'FINISHED' not in res or not os.path.isfile(filepath):
            raise RuntimeError("The v3o export did not write %s" % os.path.basename(filepath))
    finally:
        for c in copies:
            try:
                bpy.data.objects.remove(c)
            except ReferenceError:
                pass
        if col is not None:
            bpy.data.collections.remove(col)
        for o in context.selected_objects:
            o.select_set(False)
        for o in before:
            try:
                o.select_set(True)
            except (ReferenceError, RuntimeError):
                pass
        try:
            vl.objects.active = active
        except (ReferenceError, RuntimeError):
            pass


# ---------------------------------------------------------------------------
# Make Part Prototype
# ---------------------------------------------------------------------------

def part_prototype(name, model_name, group):
    """A part's own prototype: an object with what the game's own parts of
    this kind have (no physics, no burned models)."""
    from .prototype import scratch_prototype
    proto = scratch_prototype(name, model_name, 'OBJECT')
    for key, value in PART_VALUES[group].items():
        proto.set_int(key, value)
    proto.set_int("EditingNotes", PART_EDITING_NOTES)
    return proto


def part_candidates(objects):
    """The meshes that can become a part: not lights, radiation planes,
    Prototype Parts, their models or meshes already made a part."""
    out = []
    for ob in objects:
        if ob.type != 'MESH':
            continue
        if getattr(ob, "light_settings", None) is not None and ob.light_settings.enable:
            continue
        if ob.get("em4_radiation_of") or "em4_part" in ob or "em4_part_model" in ob \
                or ob.get(SOURCE_TAG):
            continue
        out.append(ob)
    return out


def part_origin(objects, mode, depsgraph):
    """The part's origin in Blender space: the middle of the meshes' box
    ('CENTER') or the active / first mesh's origin ('OBJECT')."""
    if mode == 'OBJECT':
        return objects[0].matrix_world.translation.copy()
    lo = hi = None
    for ob in objects:
        ev = ob.evaluated_get(depsgraph)
        for c in ev.bound_box:
            p = ob.matrix_world @ Vector(c)
            lo = p.copy() if lo is None else Vector(map(min, lo, p))
            hi = p.copy() if hi is None else Vector(map(max, hi, p))
    return (lo + hi) * 0.5


def default_origin(objects, group):
    """'CENTER' for a wheel (it turns and steers about its middle) and for
    meshes whose origin was never set (at the world origin), else 'OBJECT'
    (a door's origin is its hinge)."""
    if group == "Wheels":
        return 'CENTER'
    o = objects[0].matrix_world.translation if objects else Vector()
    return 'CENTER' if o.length < 1e-6 else 'OBJECT'


def default_part_name(context, objects, group):
    from .parts import _kept
    hp, _r, _p = _kept(context.scene)
    stem = os.path.splitext(str(hp or "").replace("\\", "/").split("/")[-1])[0] or "vehicle"
    base = clean_name(objects[0].name) if objects else GROUP_WORD[group]
    return clean_name("%s_%s" % (stem, base)).replace(" ", "_")


def make_part(context, objects, group, name, origin='CENTER', overwrite=False, hide=True):
    """Make these meshes a part prototype of the kept vehicle (see the top
    of this file). Returns {'part', 'e4p', 'v3o', 'pos', 'id', 'notes'}."""
    from . import parts as PA
    from .export_e4p import write_verified
    from .workbench import make_backup
    scene = context.scene
    hp, _roots, proto = PA._kept(scene)
    if proto is None:
        raise RuntimeError("Import or load the vehicle's prototype first - the part is added to it")
    if PA.editing(scene):
        raise RuntimeError("Finish Edit Parts first (Apply or Cancel)")
    objs = part_candidates(objects)
    if not objs:
        raise RuntimeError("Select the part's meshes (not lights, radiation planes or "
                           "Prototype Parts)")
    name = clean_name(name)
    if not name:
        raise RuntimeError("Give the part a name (its file name)")
    paths = part_paths(scene, name)
    if not overwrite:
        there = [p for p in (paths["e4p"], paths["v3o"]) if os.path.exists(p)]
        if there:
            raise RuntimeError("%s already exists - pick another name or tick Overwrite"
                               % os.path.basename(there[0]))
    why = v3o_problem(scene)
    if why:
        raise RuntimeError(why)
    PA.apply_parts(context)              # the other parts' places as they are now
    space = gamedata.GameSpace.from_scene(scene)
    dg = context.evaluated_depsgraph_get()
    at = part_origin(objs, origin, dg)
    notes = []
    for p in (paths["v3o"], paths["e4p"]):
        if os.path.isfile(p):
            make_backup(p)
    write_v3o(context, objs, paths["v3o"], shift=at)
    p = part_prototype(name, paths["v3o_mod"], group)
    data = e4pfile.dumps(paths["e4p_mod"], [p])
    os.makedirs(os.path.dirname(paths["e4p"]), exist_ok=True)
    write_verified(paths["e4p"], data, paths["e4p_mod"], 0)
    pos = Vector(space.to_game(at))
    node = PA.new_child_node(group, paths["e4p_mod"], pos, PA.next_child_id(proto))
    if group == "Wheels":
        # (331 of the 713 stock wheels steer: the front ones)
        steer = 1 if pos.x > 0.0 else 0
        node.child("VehicleWheel").set_int("Steering", steer)
        notes.append("%s wheel: Steering %s" % ("a front" if steer else "a rear",
                                               "on" if steer else "off"))
    elif group == "Doors":
        notes.append("check the door's swing (Doors Open): it opens 90 degrees about its "
                     "up axis through its origin")
    new, more = PA._add_node(context, group, node)
    for o in objs:
        o[SOURCE_TAG] = paths["e4p_mod"]
        if hide:
            o.hide_set(True)
    return {"part": new, "e4p": paths["e4p"], "v3o": paths["v3o"], "pos": pos,
            "id": node.get("ID"), "notes": notes + more}


def source_meshes(scene):
    return [o for o in scene.objects if o.get(SOURCE_TAG)]


# ---------------------------------------------------------------------------
# Export Vehicle
# ---------------------------------------------------------------------------

def vehicle_model_file(context):
    """(the file the body's model is written to, '') or ('', why not)."""
    from .parts import _kept
    scene = context.scene
    s = scene.em4_lights
    _hp, _roots, proto = _kept(scene)
    if proto is None:
        return "", "no prototype kept"
    model = str(proto.get("ModelName", "") or "")
    rel = model[4:] if model.lower().startswith("mod:") else model
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel.lower().startswith("models/"):
        return "", "the prototype's ModelName (%s) is not a mod:Models/... path" % (model or "empty")
    mod = gamedata.mod_of_prototype(bpy.path.abspath(s.proto_file))
    if not mod:
        return "", "the prototype is not in a mod's Prototypes folder"
    if in_game_data(mod) or _same(mod, game_data()):
        return "", "a game prototype - the game's model is never written"
    path = mod_file(mod, rel)
    if not os.path.isfile(path):
        data = game_data()
        if data and os.path.isfile(mod_file(data, rel)):
            return "", ("%s is the game's model - written into the mod it would replace it for "
                        "every prototype of the mod; give the vehicle a model of its own"
                        % model)
    return path, ""


def export_vehicle(context, write_model=True, write_prototype=True, force=False):
    """Check, then write the prototype (with the unit file) and the body's
    .v3o. Returns {'messages': [...], 'warnings': [...], 'model': path or ''}."""
    from . import export_e4p as X
    from .prototype import model_objects
    from .workbench import make_backup, run_checks
    scene = context.scene
    s = scene.em4_lights
    if not s.proto_data or not s.proto_file:
        raise RuntimeError("No prototype kept - import or load the vehicle's prototype first")
    proto_file = bpy.path.abspath(s.proto_file)
    if in_game_data(proto_file):
        raise RuntimeError("%s is the game's own prototype - the game's files are never "
                           "written; save it into your mod (New Prototype)"
                           % os.path.basename(proto_file))
    model_file, why = vehicle_model_file(context) if write_model else ("", "")
    meshes = model_objects(context) if write_model else []
    if write_model and model_file and not meshes:
        why, model_file = "no model meshes in the scene", ""
    if write_model and model_file:
        p = v3o_problem(scene)
        if p:
            why, model_file = p, ""
    errors = [i[2] for i in run_checks(context) if i[0] == 'ERROR']
    if model_file:
        # the model this export writes is not missing (the first export of
        # a new model)
        from .parts import _kept
        _hp, _r, proto = _kept(scene)
        mine = ("model not found: %s" % (proto.get("ModelName", "") or "")).lower()
        errors = [e for e in errors if e.lower() != mine]
    if errors and not force:
        raise RuntimeError("Nothing written - Check Prototype finds %d error%s: %s"
                           % (len(errors), "" if len(errors) == 1 else "s", "; ".join(errors[:3])))
    out = {"messages": [], "warnings": [], "model": ""}
    if write_prototype:
        stats, msg = X.export(context, proto_file, mode='KEEP')
        X.store_report(scene, True, proto_file, msg, stats.warnings, stats.checks)
        out["messages"].append(msg)
        out["warnings"] += list(stats.warnings)
    if write_model:
        if model_file:
            backup = make_backup(model_file) if os.path.isfile(model_file) else ""
            write_v3o(context, meshes, model_file)
            out["model"] = model_file
            out["messages"].append("Model %s written (%d mesh%s)%s" % (
                os.path.basename(model_file), len(meshes), "" if len(meshes) == 1 else "es",
                " (backup: %s)" % os.path.basename(backup) if backup else ""))
            n = len(source_meshes(scene))
            if n:
                out["messages"].append("%d mesh%s made part prototypes left out" %
                                       (n, "" if n == 1 else "es"))
        else:
            out["warnings"].append("Model not written: %s" % why)
    return out


# ---------------------------------------------------------------------------
# Check Mod
# ---------------------------------------------------------------------------

def file_index(root):
    """Lower-case 'models/...' / 'prototypes/...' paths of the files under
    root's Models and Prototypes folders."""
    out = set()
    if not root:
        return out
    for top in ("Models", "Prototypes"):
        d = gamedata.find_dir_ci(root, top)
        if not d:
            continue
        for r, _ds, fs in os.walk(d):
            rel = os.path.relpath(r, d).replace("\\", "/")
            pre = top.lower() + "/" + ("" if rel == "." else rel.lower() + "/")
            for f in fs:
                out.add(pre + f.lower())
    return out


def _exists(name, index):
    rel = str(name or "")
    rel = rel[4:] if rel.lower().startswith("mod:") else rel
    rel = rel.replace("\\", "/").lstrip("/").lower()
    return rel in index


def _is_text_prototype(raw):
    """An XML prototype (UTF-16 or 8-bit text starting with '<')."""
    for bom, lt in ((b"\xff\xfe", b"<\x00"), (b"\xfe\xff", b"\x00<"),
                    (b"\xef\xbb\xbf", b"<"), (b"", b"<")):
        if raw.startswith(bom) and raw[len(bom):].lstrip(b" \t\r\n\x00").startswith(lt.strip(b"\x00")):
            return True
    return False


def check_file(path, index):
    """[(level, text, fix)] for one prototype; level ERROR / WARN, fix
    'PATH' / 'FIELDS' / ''. Also returns (header path, roots, raw bytes)."""
    from .parts import CHILD_GROUPS, NO_ID
    from .prototype import REQUIRED_NODES, ensure_fields, kind_of
    out = []
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as exc:
        return [('ERROR', "cannot be read: %s" % exc, "")], (None, None, None)
    try:
        hp, roots = e4pfile.loads(raw)
    except (e4pfile.E4PError, ValueError, IndexError, UnicodeDecodeError) as exc:
        if _is_text_prototype(raw):
            # the game has a few XML prototypes (Persons/PersonChildPhysics)
            return [('WARN', "a text (XML) prototype: not checked", "")], (None, None, raw)
        return [('ERROR', "unreadable: %s" % exc, "")], (None, None, raw)
    if e4pfile.dumps(hp, roots) != raw:
        out.append(('WARN', "reads, but is not written back byte for byte (exporting into it "
                            "changes more than what changed)", ""))
    here = gamedata.prototype_path_for(path)
    if here and here.lower() != str(hp or "").lower():
        out.append(('WARN', "its stored path %s is not where it is (%s)" % (hp, here), 'PATH'))
    proto = next((r for r in roots if r.name == "Prototype"), None)
    if proto is None:
        out.append(('ERROR', "no Prototype node", ""))
        return out, (hp, roots, raw)
    model = str(proto.get("ModelName", "") or "")
    kids = [c for g in CHILD_GROUPS if proto.child(g) is not None for c in proto.child(g).children]
    if proto.get("isparticle"):
        pass            # a particle: its ModelName names an effect, not a file
    elif not model and not kids:
        # (mods use some as invisible helpers)
        out.append(('WARN', "no model (ModelName empty) and no children: nothing shows", ""))
    elif model and not _exists(model, index):
        out.append(('ERROR', "model %s not found" % model, ""))
    for key in ("HalfBurnedModelName", "FullBurnedModelName"):
        b = str(proto.get(key, "") or "")
        if b and not _exists(b, index):
            out.append(('WARN', "%s %s not found" % (key, b), ""))
    missing = sorted({str(c.get("Filename", "") or "") for c in kids
                      if c.get("Filename") and not _exists(c.get("Filename"), index)})
    if missing:
        out.append(('ERROR', "%d child prototype%s not found: %s" % (
            len(missing), "" if len(missing) == 1 else "s", ", ".join(missing[:3])), ""))
    ids = [c.get("ID") for c in kids if isinstance(c.get("ID"), int) and c.get("ID") != NO_ID]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        out.append(('WARN', "parts share an ID: %s" % ", ".join(str(i) for i in dup[:6]), ""))
    lights = proto.child("lights")
    if lights is not None:
        lids = [l.get("id") for l in lights.children if l.name == "light"]
        if len(lids) != len(set(lids)):
            out.append(('ERROR', "two lights have the same id", ""))
    test = copy.deepcopy(proto)
    added = ensure_fields(test, kind_of(test))
    if added:
        out.append(('WARN', "missing or wrong for the editor: %s" % "; ".join(added[:3]),
                    'FIELDS'))
    for name in REQUIRED_NODES:
        if proto.child(name) is None and not added:
            out.append(('ERROR', "no %s node" % name, ""))
    return out, (hp, roots, raw)


SAFE_MOD_FIXES = ('PATH', 'FIELDS')


def fix_file(path, problems, hp, roots, raw):
    """Apply the safe fixes of one file (backed up, verified). Returns the
    fixes made, [] when none could be made."""
    from .export_e4p import write_verified
    from .prototype import ensure_fields, kind_of
    from .workbench import make_backup
    fixes = [p[2] for p in problems if p[2] in SAFE_MOD_FIXES]
    if not fixes or roots is None or e4pfile.dumps(hp, roots) != raw:
        return []             # (a file not written back byte for byte is left alone)
    if in_game_data(path):
        return []
    done = []
    if 'PATH' in fixes:
        here = gamedata.prototype_path_for(path)
        if here:
            hp = here
            done.append('PATH')
    if 'FIELDS' in fixes:
        proto = next((r for r in roots if r.name == "Prototype"), None)
        if proto is not None and ensure_fields(proto, kind_of(proto)):
            done.append('FIELDS')
    if done:
        make_backup(path)
        write_verified(path, e4pfile.dumps(hp, roots), hp)
    return done


def check_mod(scene, fix=False, mod=None):
    """Check every prototype of the mod. Returns {'mod', 'files', 'rows':
    [(level, rel file, text, fix)], 'fixed': n files, 'clean': n files}."""
    mod = mod or gamedata.mod_folder(scene)
    if not mod:
        raise RuntimeError("Set the Mod folder first (Folders & Scale)")
    pdir = gamedata.find_dir_ci(mod, "Prototypes")
    if not pdir:
        raise RuntimeError("No Prototypes folder in %s" % mod)
    if fix and (in_game_data(mod) or _same(mod, game_data())):
        raise RuntimeError("The game's own files are never changed - check them without fixing")
    data = game_data()
    index = file_index(mod) | (file_index(data) if data and not _same(data, mod) else set())
    rows, files, fixed, clean = [], 0, 0, 0
    for root, dirs, fs in os.walk(pdir):
        dirs.sort(key=str.lower)
        for f in sorted(fs, key=str.lower):
            if not f.lower().endswith(".e4p"):
                continue
            full = os.path.join(root, f)
            rel = os.path.relpath(full, mod).replace("\\", "/")
            files += 1
            problems, (hp, roots, raw) = check_file(full, index)
            if fix and problems:
                done = fix_file(full, problems, hp, roots, raw)
                if done:
                    fixed += 1
                    problems = [p for p in problems if p[2] not in done]
            if not problems:
                clean += 1
            rows += [(lvl, rel, text, fx) for lvl, text, fx in problems]
    return {"mod": mod, "files": files, "rows": rows, "fixed": fixed, "clean": clean}


_mod_report = {"result": None, "when": ""}
REPORT_TEXT = "EM4 Check Mod"


def report_text(result):
    lines = ["Check Mod: %s" % result["mod"],
             "%d prototypes, %d without problems, %d errors, %d warnings%s" % (
                 result["files"], result["clean"],
                 sum(1 for r in result["rows"] if r[0] == 'ERROR'),
                 sum(1 for r in result["rows"] if r[0] == 'WARN'),
                 ", %d fixed" % result["fixed"] if result["fixed"] else ""), ""]
    for lvl, rel, text, fx in result["rows"]:
        lines.append("%-5s %s: %s%s" % (lvl, rel, text, "  [safe fix]" if fx else ""))
    return "\n".join(lines) + "\n"


def _store_report(result):
    _mod_report["result"] = result
    _mod_report["when"] = time.strftime("%H:%M:%S")
    t = bpy.data.texts.get(REPORT_TEXT) or bpy.data.texts.new(REPORT_TEXT)
    t.clear()
    t.write(report_text(result))


# ---------------------------------------------------------------------------
# Update Automatically
# ---------------------------------------------------------------------------

AUTO_SECONDS = 1.0
SETTLE_SECONDS = 1.0       # the file unchanged this long: the editor is done saving
_auto_failed = {}          # scene pointer -> (file, time, size) whose update failed


def auto_update_scene(context, scene):
    """Update the scene's kept prototype if its file changed (the game's
    editor saved it) and nothing is in the way. Returns the result of
    update_prototype, or None when nothing was done."""
    from . import export_e4p as X
    from .parts import editing
    s = scene.em4_lights
    if not getattr(scene, "em4_auto_update", False) or not s.proto_data or not s.proto_file:
        return None
    f = bpy.path.abspath(s.proto_file)
    try:
        st = os.stat(f)
    except OSError:
        return None
    if time.time() - st.st_mtime < SETTLE_SECONDS:
        return None
    if not X.file_changed(scene) or editing(scene):
        return None
    vl = context.view_layer
    ob = vl.objects.active if vl is not None else None
    if ob is not None and ob.mode != 'OBJECT':
        return None
    key = (f, st.st_mtime_ns, st.st_size)
    if _auto_failed.get(scene.as_pointer()) == key:
        return None
    try:
        res = X.update_prototype(context)
    except Exception as exc:          # a file the editor is still writing, ...
        _auto_failed[scene.as_pointer()] = key
        scene[AUTO_NOTE] = "Automatic update failed (%s) - Update Prototype tries again" % exc
        return None
    _auto_failed.pop(scene.as_pointer(), None)
    what = "%d parts shown" % res.get("shown", 0)
    if res.get("waiting"):
        what += ", kept: " + res["waiting"]
    scene[AUTO_NOTE] = "Updated from the file at %s (%s)" % (time.strftime("%H:%M"), what)
    return res


def _auto_timer():
    try:
        wm = bpy.context.window_manager
        windows = list(wm.windows) if wm is not None else []
    except AttributeError:
        return AUTO_SECONDS
    done = set()
    for win in windows:
        scene = win.scene
        if scene is None or scene.as_pointer() in done:
            continue
        done.add(scene.as_pointer())
        if not getattr(scene, "em4_auto_update", False) or not scene.em4_lights.proto_data:
            continue
        area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), None)
        region = next((r for r in area.regions if r.type == 'WINDOW'), None) if area else None
        try:
            with bpy.context.temp_override(window=win, area=area, region=region):
                res = auto_update_scene(bpy.context, scene)
                if res is not None:
                    try:
                        bpy.ops.ed.undo_push(message="EM4 Update Prototype (automatic)")
                    except RuntimeError:
                        pass
        except Exception:
            continue
        if res is not None:
            for a in win.screen.areas:
                a.tag_redraw()
    return AUTO_SECONDS


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _kept_poll(cls, context):
    if context.mode != 'OBJECT':
        cls.poll_message_set("Object Mode only")
        return False
    if not context.scene.em4_lights.proto_data:
        cls.poll_message_set("Import or load the vehicle's prototype first")
        return False
    from .parts import editing
    if editing(context.scene):
        cls.poll_message_set("Finish Edit Parts first (Apply or Cancel)")
        return False
    return True


class EM4_OT_make_part(bpy.types.Operator):
    """Make the selected meshes a prototype of their own (a wheel, door, superstructure or child): their own .v3o and .e4p in the mod with the settings the game's parts of that kind have, added to the vehicle at their place with a new ID. The meshes are then hidden and left out of the vehicle's model"""
    bl_idname = "em4.make_part"
    bl_label = "Make Part Prototype"
    bl_options = {'REGISTER', 'UNDO'}

    group: EnumProperty(
        name="Kind",
        items=[('Wheels', "Wheel", "A vehicle wheel (turns, the front ones steer)"),
               ('Doors', "Door", "A door that opens about its origin"),
               ('Superstructures', "Superstructure", "A turning part (ladder, cannon...)"),
               ('Children', "Child", "A child prototype (light bar, sign, siren...)")],
        default='Wheels')
    name: StringProperty(name="Name", description="The part's file name (no extension)",
                         default="")
    origin: EnumProperty(
        name="Origin",
        items=[('CENTER', "Middle", "The middle of the meshes' box (a wheel's hub)"),
               ('OBJECT', "Object Origin", "The active mesh's origin (a door's hinge: set "
                                           "the origin there first)")],
        default='CENTER')
    overwrite: BoolProperty(name="Overwrite", default=False,
                            description="Replace files of this name (backed up first)")
    hide: BoolProperty(name="Hide the Meshes", default=True,
                       description="Hide the meshes afterwards: the part shows its model now")

    @classmethod
    def poll(cls, context):
        if not _kept_poll(cls, context):
            return False
        if not part_candidates(context.selected_objects):
            cls.poll_message_set("Select the part's meshes")
            return False
        return True

    def invoke(self, context, event):
        objs = part_candidates(context.selected_objects)
        act = context.active_object
        if act in objs:
            objs.remove(act)
            objs.insert(0, act)
        low = objs[0].name.lower() if objs else ""
        if "wheel" in low or "tire" in low or "tyre" in low:
            self.group = 'Wheels'
        elif "door" in low or "tuer" in low or "tür" in low:
            self.group = 'Doors'
        elif "ladder" in low or "cannon" in low or "leiter" in low or "korb" in low:
            self.group = 'Superstructures'
        elif "bar" in low or "light" in low:
            self.group = 'Children'
        self.name = default_part_name(context, objs, self.group)
        self.origin = default_origin(objs, self.group)
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        col = self.layout.column()
        col.use_property_split = True
        col.use_property_decorate = False
        objs = part_candidates(context.selected_objects)
        col.label(text="%d mesh%s" % (len(objs), "" if len(objs) == 1 else "es"), icon='MESH_DATA')
        col.prop(self, "group")
        col.prop(self, "name")
        col.prop(self, "origin")
        col.prop(self, "overwrite")
        col.prop(self, "hide")
        try:
            paths = part_paths(context.scene, clean_name(self.name) or "x")
        except RuntimeError as exc:
            alert_label(col, str(exc))
            return
        col.label(text=paths["e4p_mod"], icon='FILE')
        col.label(text=paths["v3o_mod"], icon='MESH_DATA')
        if not self.overwrite and any(os.path.exists(paths[k]) for k in ("e4p", "v3o")):
            alert_label(col, "A file of this name exists (Overwrite replaces it)")
        why = v3o_problem(context.scene)
        if why:
            alert_label(col, why)

    def execute(self, context):
        objs = part_candidates(context.selected_objects)
        act = context.active_object
        if act in objs:
            objs.remove(act)
            objs.insert(0, act)
        if not self.name.strip():
            self.name = default_part_name(context, objs, self.group)
        try:
            res = make_part(context, objs, self.group, self.name, self.origin,
                            self.overwrite, self.hide)
        except (RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        new = res["part"]
        for o in context.selected_objects:
            o.select_set(False)
        new.select_set(True)
        context.view_layer.objects.active = new
        msg = "%s: %s and %s written, added with ID %s - the next export writes it" % (
            new.name, os.path.basename(res["e4p"]), os.path.basename(res["v3o"]), res["id"])
        if res["notes"]:
            msg += "; " + "; ".join(res["notes"][:2])
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_export_vehicle(bpy.types.Operator):
    """Check, then write the whole vehicle: the prototype (lights, settings, commands, part changes), the unit file and the body's .v3o (without its parts). Every file is backed up first"""
    bl_idname = "em4.export_vehicle"
    bl_label = "Export Vehicle"
    bl_options = {'REGISTER'}

    write_prototype: BoolProperty(name="Prototype and Unit File", default=True)
    write_model: BoolProperty(name="Model (.v3o)", default=True,
                              description="The vehicle's body: the scene's model meshes "
                                          "without lights, parts and part meshes")
    force: BoolProperty(name="Despite Errors", default=False,
                        description="Write even when Check Prototype finds errors")

    @classmethod
    def poll(cls, context):
        return _kept_poll(cls, context)

    def invoke(self, context, event):
        self.force = False
        return context.window_manager.invoke_props_dialog(self, width=480)

    def draw(self, context):
        col = self.layout.column()
        s = context.scene.em4_lights
        col.prop(self, "write_prototype")
        if self.write_prototype:
            col.label(text=os.path.basename(s.proto_file), icon='FILE')
        col.prop(self, "write_model")
        if self.write_model:
            path, why = vehicle_model_file(context)
            if path:
                col.label(text=os.path.basename(path), icon='MESH_DATA')
            else:
                alert_label(col, "Not written: " + why)
        col.prop(self, "force")
        col.label(text="Check Prototype runs first; files are backed up", icon='INFO')

    def execute(self, context):
        try:
            res = export_vehicle(context, self.write_model, self.write_prototype, self.force)
        except (RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        for w in res["warnings"][:6]:
            self.report({'WARNING'}, w)
        self.report({'INFO'}, "; ".join(res["messages"]) or "Nothing written")
        return {'FINISHED'}


class EM4_OT_check_mod(bpy.types.Operator):
    """Check every prototype of the mod: it reads and writes back byte for byte, its stored path is where it is, its model and child files exist, no two parts or lights share an ID. The full list goes to the text 'EM4 Check Mod'"""
    bl_idname = "em4.check_mod"
    bl_label = "Check Mod"

    fix: BoolProperty(name="Fix Safe", default=False,
                      description="Fix what is safe (the stored path, fields the editor needs); "
                                  "every changed file is backed up first")

    @classmethod
    def poll(cls, context):
        if not gamedata.mod_folder(context.scene):
            cls.poll_message_set("Set the Mod folder first")
            return False
        return True

    def invoke(self, context, event):
        if not self.run(context):
            return {'CANCELLED'}
        return context.window_manager.invoke_popup(self, width=620)

    def run(self, context):
        try:
            res = check_mod(context.scene, self.fix)
        except (RuntimeError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return False
        _store_report(res)
        return True

    def execute(self, context):
        if not self.run(context):
            return {'CANCELLED'}
        res = _mod_report["result"]
        n_err = sum(1 for r in res["rows"] if r[0] == 'ERROR')
        n_warn = sum(1 for r in res["rows"] if r[0] == 'WARN')
        self.report({'WARNING'} if n_err or n_warn else {'INFO'},
                    "%d prototypes: %d errors, %d warnings%s" % (
                        res["files"], n_err, n_warn,
                        ", %d fixed" % res["fixed"] if res["fixed"] else ""))
        return {'FINISHED'}

    def draw(self, context):
        draw_mod_report(self.layout)


def draw_mod_report(layout, limit=40):
    res = _mod_report["result"]
    if res is None:
        return
    rows = res["rows"]
    n_err = sum(1 for r in rows if r[0] == 'ERROR')
    n_warn = sum(1 for r in rows if r[0] == 'WARN')
    layout.label(text="Check Mod %s: %d prototypes, %d errors, %d warnings" % (
        os.path.basename(res["mod"]), res["files"], n_err, n_warn),
        icon='ERROR' if n_err else ('INFO' if n_warn else 'CHECKMARK'))
    if res["fixed"]:
        layout.label(text="%d files fixed (backed up)" % res["fixed"], icon='TOOL_SETTINGS')
    if not rows:
        layout.label(text="Every prototype reads and is complete", icon='CHECKMARK')
        return
    n_fix = len({r[1] for r in rows if r[3] in SAFE_MOD_FIXES})
    if n_fix:
        layout.operator("em4.check_mod", text="Fix Safe (%d files)" % n_fix,
                        icon='TOOL_SETTINGS').fix = True
    col = layout.column(align=True)
    icons = {'ERROR': 'CANCEL', 'WARN': 'ERROR'}
    for lvl, rel, text, _fx in sorted(rows, key=lambda r: r[0] != 'ERROR')[:limit]:
        row = col.row()
        row.alert = lvl == 'ERROR'
        row.label(text="%s: %s" % (rel.split("/", 1)[-1], text), icon=icons.get(lvl, 'INFO'))
    if len(rows) > limit:
        col.label(text="... %d more in the text '%s'" % (len(rows) - limit, REPORT_TEXT))


def _prototype_search(self, context, text):
    from .prototype import search_templates
    return search_templates(context.scene, text)


class EM4_OT_load_prototype_search(bpy.types.Operator):
    """Load a prototype of the mod or the game, found by typing part of its name (as Load Prototype)"""
    bl_idname = "em4.load_prototype_search"
    bl_label = "Find Prototype"
    bl_options = {'REGISTER', 'UNDO'}

    prototype: StringProperty(
        name="Prototype", default="",
        description="Type part of the name or folder, e.g. 'rtw' or 'police stw' (the mod's "
                    "first, then the game's)",
        search=_prototype_search, search_options={'SUGGESTION'})
    import_lights: BoolProperty(name="Import Its Lights", default=False)
    show_parts: BoolProperty(name="Show Parts", default=True)
    import_model: BoolProperty(name="Import Model", default=False)

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT':
            return False
        from .parts import editing
        if editing(context.scene):
            cls.poll_message_set("Finish Edit Parts first (Apply or Cancel)")
            return False
        return True

    def invoke(self, context, event):
        scene = context.scene
        self.import_lights = not any(o.light_settings.enable for o in scene.objects)
        self.import_model = not any(
            o.type == 'MESH' and not o.light_settings.enable and "em4_part" not in o
            and "em4_part_model" not in o and not o.get("em4_radiation_of")
            for o in scene.objects)
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        from .prototype import resolve_template
        from .export_e4p import waiting_changes
        col = self.layout.column()
        col.use_property_split = True
        col.prop(self, "prototype", icon='VIEWZOOM')
        if self.prototype.strip():
            path = resolve_template(self.prototype, context.scene)
            if path:
                col.label(text=("Game: " if in_game_data(path) else "Mod: ") +
                          os.path.basename(path), icon='FILE')
            else:
                alert_label(col, "Not found in the mod or the game")
        col.prop(self, "import_lights")
        col.prop(self, "show_parts")
        col.prop(self, "import_model")
        scene = context.scene
        waiting = waiting_changes(scene) if scene.em4_lights.proto_data else ""
        if waiting:
            alert_label(col, "Not exported yet, dropped: " + waiting)

    def execute(self, context):
        from .prototype import resolve_template
        path = resolve_template(self.prototype, context.scene)
        if not path:
            self.report({'ERROR'}, "Prototype not found: %s" % (self.prototype or "(none)"))
            return {'CANCELLED'}
        return bpy.ops.em4.load_prototype('EXEC_DEFAULT', filepath=path,
                                          import_lights=self.import_lights,
                                          show_parts=self.show_parts,
                                          import_model=self.import_model)


class EM4_OT_show_part_meshes(bpy.types.Operator):
    """Show the meshes made part prototypes again (they stay out of the vehicle's model)"""
    bl_idname = "em4.show_part_meshes"
    bl_label = "Show Part Meshes"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(source_meshes(context.scene))

    def execute(self, context):
        obs = source_meshes(context.scene)
        for o in obs:
            o.hide_set(False)
        self.report({'INFO'}, "%d mesh%s shown" % (len(obs), "" if len(obs) == 1 else "es"))
        return {'FINISHED'}


def draw_vehicle_buttons(layout, context):
    """Export Vehicle / Check Mod (Game & Mod panel)."""
    row = layout.row(align=True)
    row.operator("em4.export_vehicle", icon='EXPORT')
    row.operator("em4.check_mod", icon='CHECKMARK')


def draw_auto_update(col, context):
    scene = context.scene
    col.prop(scene, "em4_auto_update")
    note = scene.get(AUTO_NOTE)
    if isinstance(note, str) and note and scene.em4_auto_update:
        col.label(text=note, icon='FILE_REFRESH')


classes = (EM4_OT_make_part, EM4_OT_export_vehicle, EM4_OT_check_mod,
           EM4_OT_load_prototype_search, EM4_OT_show_part_meshes)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.em4_auto_update = BoolProperty(
        name="Update Automatically", default=True,
        description="Read the kept prototype again by itself when the game's editor saved "
                    "it (as Update Prototype: the scene's lights and the changes not "
                    "exported stay)")
    if not bpy.app.timers.is_registered(_auto_timer):
        bpy.app.timers.register(_auto_timer, first_interval=AUTO_SECONDS, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_auto_timer):
        bpy.app.timers.unregister(_auto_timer)
    del bpy.types.Scene.em4_auto_update
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
