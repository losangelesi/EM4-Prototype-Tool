# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""New Prototype: a whole prototype (settings, commands, children,
physics, ...) made from a template prototype, with this scene's lights.

What the game reads (from em4.exe and 4,294 stock prototypes):

* PhysicsObject  version, name, collMode, noMulti, freezed, static, refBody,
  x y z, modelTransX/Y/Z, Enabled, UseAlwayPhysicsGeometry - or FileRef
  (persons share one physics file).
* modelTrans is the centre of the model's bounding box (CBOX) - the editor
  puts the physics body there (median difference 0.00 over 242 vehicles).
* RigidBody  name, collMode, x y z, R0..R8 (rotation), rollfrict; holds Geoms.
* Geom  class 1 Box (width, height, length), 2 Sphere (radius),
  3 Cylinder / 4 Capsule (length, radius); mass, density, friction,
  bounce, bounceVel, x y z, Yaw Pitch Roll (or R0..R8).
  A box's centre in model space = modelTrans + body x y z + geom x y z.
  Its sizes are full sizes: width along the model's X (front to back),
  height along Y (side to side), length along Z (up).
  Cylinders and capsules run along their own Z (em4.exe 0x911210 /
  0x911000: corners +-radius in x / y, +-length/2 in z); a capsule's length
  leaves out its round ends. Yaw turns about X, Pitch about Y, Roll about Z
  (em4.exe 0x5740c0; checked on stock models: Pitch 90 lays a cylinder
  along X, Yaw -90 along Y).
* RouterCollisions  one Collision (body, geom, collision) per geom - the
  editor's "RouterCollision" tick box (path finding).

What makes the editor and the game find a prototype:

* the path stored in the file is 'mod:Prototypes/' + where the file is
  (4,280 of 4,294 stock files); the game looks prototypes up by it
* the editor lists the folders Objects, Persons, Vehicles, Houses and
  OpenHouses of Prototypes (em4.exe 0x592e7c); vehicles live in Vehicles
* every prototype has the same 23 attributes in the same order, vehicles 9
  more (Sound ... SmokeLevelDuration), persons 6 more; the nodes Children,
  animations, defanim, commands and lights are always there

Stock boxes cover the model's box closely: ~97 % of its length, ~94 % of
its width, from ~3 % below its bottom to ~1 % under its top."""

import copy
import math
import os
import sys
import time

from mathutils import Matrix, Vector

from . import e4pfile, gamedata
from .e4pfile import TYPE_FLOAT, TYPE_INT, TYPE_STRING, Node

CHILD_NODES = ("Children", "Wheels", "Doors", "Superstructures")
PHYSICS_NODES = ("PhysicsObject", "RouterCollisions")
EDITOR_FOLDERS = ("Objects", "Persons", "Vehicles", "Houses", "OpenHouses")

# how stock boxes sit in the model's bounding box (fraction of its size cut
# off at the low / high end of each axis; negative = sticks out)
FIT_LOW = (0.013, 0.025, -0.03)
FIT_HIGH = (0.016, 0.025, 0.007)

# a new box's physics (a stock car: friction 2 x mass)
BOX_DEFAULTS = {"mass": 1000.0, "density": 1.0, "friction": 2000.0, "bounce": 0.2,
                "bounceVel": 0.1}
ROLLFRICT = 27.5
MIN_GEOM = 1.0          # smallest physics size written (game units)

# a model of the median stock vehicle's size (265 vehicles: physics 202 x 89
# x 80) / a small object - for a default box when no model can be measured
DEFAULT_BOUNDS = {
    'VEHICLE': ((-104.0, -45.5, 0.0), (104.0, 45.5, 82.0)),
    'OBJECT': ((-25.0, -25.0, 0.0), (25.0, 25.0, 50.0)),
}

# every prototype's attributes, in the order of the stock files (4,294) -
# defaults as the stock objects have them
BASE_ATTRS = (
    ("Name", TYPE_STRING, ""), ("isparticle", TYPE_INT, 0), ("ModelName", TYPE_STRING, ""),
    ("HalfBurnedModelName", TYPE_STRING, ""), ("FullBurnedModelName", TYPE_STRING, ""),
    ("Placement", TYPE_INT, 1), ("CastShadow", TYPE_INT, 1), ("ReceiveShadow", TYPE_INT, 1),
    ("Lit", TYPE_INT, 1), ("Ambient", TYPE_INT, 0), ("PureAmbient", TYPE_INT, 0),
    ("Collision", TYPE_INT, 1), ("ShadowCull", TYPE_INT, 0), ("Flags", TYPE_INT, 0),
    ("EditingNotes", TYPE_INT, 3211278), ("TerrainClass", TYPE_INT, 0),
    ("TerrainNameN", TYPE_STRING, "Barricade"), ("TerrainNameHB", TYPE_STRING, "Barricade"),
    ("TerrainNameFB", TYPE_STRING, "Barricade"), ("FakeShadow", TYPE_INT, 1),
    ("Reflection", TYPE_INT, 0), ("DirtSpot", TYPE_INT, 0), ("AlphaReflection", TYPE_INT, 0),
)
# a vehicle's own (after DirtSpotTexture, as the vehicle class saves them,
# em4.exe 0x4c4a00); values of most stock vehicles (272)
VEHICLE_ATTRS = (
    ("Sound", TYPE_INT, 0xFFFFFFFF), ("Gender", TYPE_INT, 0), ("TaskType", TYPE_INT, 0),
    ("Material", TYPE_STRING, "Car"), ("Driver", TYPE_STRING, ""),
    ("ResistanceShot", TYPE_FLOAT, 0.0), ("NumPassengers", TYPE_INT, 0),
    ("NumTransports", TYPE_INT, 0), ("SmokeLevelDuration", TYPE_FLOAT, 1.5),
)
PERSON_KEYS = ("Voice", "Gender", "Role", "SquadType", "Material", "AnimalRole")
VEHICLE_VALUES = {"Placement": 6, "Lit": 0, "Flags": 2448, "EditingNotes": 3604488,
                  "TerrainClass": 1, "Reflection": 1, "DirtSpot": 1}
VEHICLE_DIRT_TEXTURE = "burned_heavy01.tga"
VEHICLE_EXPLOSION = (("Emitter", "mod:/Emitter/explosioncar01.xm"),
                     ("Wreck", "mod:Prototypes/Objects/Wrecks/"))
REQUIRED_NODES = ("Children", "animations", "defanim", "commands", "lights")
NODE_ORDER = ("Children", "PhysicsObject", "RouterCollisions", "animations", "defanim",
              "commands", "lights", "Explosion", "Resistance", "Wheels", "Doors",
              "Superstructures", "Ceiling", "Walls", "JumppadTarget", "contvol")


# ---------------------------------------------------------------------------
# Templates: prototypes in the mod and the game
# ---------------------------------------------------------------------------

_LIST = {"key": None, "items": [], "when": 0.0}


def list_templates(scene=None):
    """Prototype files of the mod and the game as 'Vehicles/Police/stw.e4p'
    (the mod's first). Cached for a minute."""
    dirs = gamedata.prototype_dirs(scene)
    key = tuple(dirs)
    if _LIST["key"] == key and time.time() - _LIST["when"] < 60.0:
        return _LIST["items"]
    seen, items = set(), []
    for d in dirs:
        for root, _dirs, files in os.walk(d):
            for f in files:
                if not f.lower().endswith(".e4p"):
                    continue
                rel = os.path.relpath(os.path.join(root, f), d).replace("\\", "/")
                if rel.lower() not in seen:
                    seen.add(rel.lower())
                    items.append(rel)
    items.sort(key=str.lower)
    _LIST.update(key=key, items=items, when=time.time())
    return items


def search_templates(scene, text, limit=300):
    words = text.lower().replace("\\", "/").split()
    out = []
    for rel in list_templates(scene):
        low = rel.lower()
        if all(w in low for w in words):
            out.append(rel)
            if len(out) >= limit:
                break
    return out


def resolve_template(text, scene=None):
    """Full path of a template given as a file path, 'mod:Prototypes/...'
    or 'Vehicles/Police/stw.e4p' (mod first, then the game). '' if none."""
    text = (text or "").strip().strip('"')
    if not text:
        return ""
    if os.path.isabs(text) and os.path.isfile(text):
        return text
    rel = text[4:] if text.lower().startswith("mod:") else text
    rel = rel.replace("\\", "/").lstrip("/")
    if rel.lower().startswith("prototypes/"):
        rel = rel[len("prototypes/"):]
    parts = rel.split("/")
    for d in gamedata.prototype_dirs(scene):
        folder = gamedata.find_dir_ci(d, *parts[:-1]) if len(parts) > 1 else d
        if not folder:
            continue
        try:
            for e in os.listdir(folder):
                if e.lower() == parts[-1].lower():
                    return os.path.join(folder, e)
        except OSError:
            pass
    return ""


def load_template(path):
    """(roots, Prototype node) of a template file."""
    _p, roots = e4pfile.load(path)
    proto = next((r for r in roots if r.name == "Prototype"), None)
    if proto is None:
        raise RuntimeError("%s has no Prototype node" % os.path.basename(path))
    return roots, proto


def resolve_game_path(name, scene=None):
    """'mod:Models/x.v3o' / 'mod:Prototypes/x.e4p' -> the file in the mod
    (first) or the game's Data folder, or ''."""
    from .import_e4p import resolve_model_path
    return resolve_model_path(name, scene)


# ---------------------------------------------------------------------------
# The model in the scene
# ---------------------------------------------------------------------------

def model_objects(context, selected_only=False):
    """The model's meshes: visible meshes that are not EM4 lights,
    radiation planes, Prototype Parts or meshes made a part prototype (3.0,
    only the selected ones with selected_only)."""
    from .properties import RADIATION_TAG
    out = []
    for ob in context.scene.objects:
        if ob.type != 'MESH' or not ob.visible_get():
            continue
        if getattr(ob, "light_settings", None) is not None and ob.light_settings.enable:
            continue
        if ob.get(RADIATION_TAG) or "em4_part" in ob or "em4_part_model" in ob \
                or ob.get("em4_part_source"):
            continue
        if selected_only and not ob.select_get():
            continue
        out.append(ob)
    return out


def model_bounds(context, space, selected_only=False):
    """(low, high) corners of the model's box in game units, or None."""
    import numpy as np
    lo = hi = None
    for ob in model_objects(context, selected_only):
        me = ob.data
        n = len(me.vertices)
        if not n:
            continue
        co = np.empty(n * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        co = co.reshape(n, 3)
        mw = ob.matrix_world
        A = np.array(space.A_inv.to_3x3() @ mw.to_3x3())
        t = np.array(space.A_inv.to_3x3() @ mw.translation)
        w = co @ A.T + t
        # GameSpace.to_game: (y, -x, z) * k
        g = np.stack((w[:, 1], -w[:, 0], w[:, 2]), axis=1) * space.k
        a, b = g.min(axis=0), g.max(axis=0)
        lo = a if lo is None else np.minimum(lo, a)
        hi = b if hi is None else np.maximum(hi, b)
    if lo is None:
        return None
    return Vector(lo.tolist()), Vector(hi.tolist())


def scene_model_file(context):
    """The .v3o file the scene's model came from (the v3o import and export
    record it on the meshes, 'em4_v3o_file'), or ''. With several, the one
    with the most vertices."""
    weight = {}
    for ob in model_objects(context):
        f = ob.get("em4_v3o_file")
        if isinstance(f, str) and f:
            weight[f] = weight.get(f, 0) + len(ob.data.vertices)
    for f in sorted(weight, key=lambda k: -weight[k]):
        if os.path.isfile(f):
            return f
    return ""


def scene_model_name(context):
    """('mod:Models/...' of the scene's model, its file) or ('', file / '')."""
    f = scene_model_file(context)
    if not f:
        return "", ""
    return gamedata.model_path_for(f) or "", f


def _sibling_module(suffix):
    for name, mod in list(sys.modules.items()):
        if name.endswith(suffix) and mod is not None:
            return mod
    return None


def model_file_bounds(path):
    """(low, high) in game units of a .v3o file (its CBOX line, else its
    vertices), or None. Packed stock models need the v3o add-on."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    text = None
    if raw[:64].lstrip().startswith((b"[", b"VNUM", b"SRF", b"D,", b"V,")) or b"\nD," in raw[:20000]:
        text = raw.decode("latin-1", "replace")
    else:
        vmo, v3o = _sibling_module(".vmofile"), _sibling_module(".v3ofile")
        if vmo is None or v3o is None:
            return None
        try:
            text = v3o.decode(vmo.unpack_info(raw)[0])
        except Exception:      # packed in a way the add-on cannot read
            return None
    lo = hi = None
    for line in text.splitlines():
        s = line.strip()
        if s.upper().startswith("CBOX"):
            try:
                v = [float(x) for x in s.split(",")[1:7]]
                return Vector(v[0:3]), Vector(v[3:6])
            except ValueError:
                pass
        if s.startswith("D,") or s.startswith("D "):
            try:
                p = [float(x) * 0.01 for x in s[2:].replace(",", " ").split()[:3]]
            except ValueError:
                continue
            if len(p) < 3:
                continue
            lo = p if lo is None else [min(a, b) for a, b in zip(lo, p)]
            hi = p if hi is None else [max(a, b) for a, b in zip(hi, p)]
    if lo is None:
        return None
    return Vector(lo), Vector(hi)


def fit_target(lo, hi):
    """The box stock physics would give a model of this bounding box."""
    size = hi - lo
    t_lo = Vector([lo[i] + FIT_LOW[i] * size[i] for i in range(3)])
    t_hi = Vector([hi[i] - FIT_HIGH[i] * size[i] for i in range(3)])
    return t_lo, t_hi


# ---------------------------------------------------------------------------
# Physics
# ---------------------------------------------------------------------------

def _num(node, key, default=0.0):
    v = node.get(key, default) if node is not None else default
    return float(v) if isinstance(v, (int, float)) and math.isfinite(float(v)) else default


def _geoms(po):
    """[(rigid body, geom)] of a PhysicsObject."""
    if po is None:
        return []
    return [(rb, g) for rb in po.children if rb.name == "RigidBody"
            for g in rb.children if g.name == "Geom"]


def euler_matrix(yaw, pitch, roll):
    """A geom's turn from Yaw / Pitch / Roll (radians) as em4.exe builds it
    (0x5740c0): Yaw about X, Pitch about Y, Roll about Z. Column i = where
    the geom's own axis i points in the model."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cr, sr = math.cos(roll), math.sin(roll)
    return Matrix(((cr * cp, -sr * cp, -sp),
                   (sr * cy - sp * sy * cr, cr * cy + sp * sy * sr, -cp * sy),
                   (sp * cy * cr + sr * sy, cr * sy - sp * cy * sr, cp * cy)))


def euler_from(M):
    """(yaw, pitch, roll) of a turn made by euler_matrix."""
    sp = max(-1.0, min(1.0, -M[0][2]))
    pitch = math.asin(sp)
    if abs(math.cos(pitch)) > 1e-6:
        roll = math.atan2(-M[0][1], M[0][0])
        yaw = math.atan2(-M[1][2], M[2][2])
    else:
        yaw = 0.0
        roll = math.atan2(M[1][0], M[1][1])
    return yaw, pitch, roll


def geom_matrix(g):
    """(turn, 'R' or 'YPR') of a geom: R0..R8 rows when the file has them,
    else Yaw / Pitch / Roll."""
    if g.get("R0") is not None:
        r = [_num(g, "R%d" % i, 1.0 if i in (0, 4, 8) else 0.0) for i in range(9)]
        return Matrix((r[0:3], r[3:6], r[6:9])), 'R'
    return euler_matrix(_num(g, "Yaw"), _num(g, "Pitch"), _num(g, "Roll")), 'YPR'


def geom_local_size(g):
    """Full size of a geom along its own x, y, z."""
    c = int(g.get("class", 1) or 1)
    if c == 1:
        return Vector((_num(g, "width"), _num(g, "height"), _num(g, "length")))
    r = _num(g, "radius")
    if c == 2:
        return Vector((2 * r, 2 * r, 2 * r))
    return Vector((2 * r, 2 * r, _num(g, "length") + (2 * r if c == 4 else 0.0)))


def _geom_extent(g):
    """Full size of a geom along the model's X, Y, Z (turned as it is)."""
    M, _k = geom_matrix(g)
    s = geom_local_size(g)
    return Vector([sum(abs(M[i][j]) * s[j] for j in range(3)) for i in range(3)])


def physics_box(po):
    """(low, high) in model space of all the geoms together, or None."""
    mt = Vector([_num(po, "modelTrans" + a) for a in "XYZ"])
    lo = hi = None
    for rb, g in _geoms(po):
        c = mt + Vector([_num(rb, a) for a in "xyz"]) + Vector([_num(g, a) for a in "xyz"])
        h = _geom_extent(g) / 2.0
        a, b = c - h, c + h
        lo = a if lo is None else Vector(map(min, lo, a))
        hi = b if hi is None else Vector(map(max, hi, b))
    return None if lo is None else (lo, hi)


def fit_physics(po, lo, hi):
    """Move and stretch a template's geoms so they cover a model with this
    bounding box the way they covered the template's model. Keeps their
    mass, friction, rotation, ... Returns the number of geoms fitted."""
    have = physics_box(po)
    if have is None:
        return 0
    mt_old = Vector([_num(po, "modelTrans" + a) for a in "XYZ"])
    geoms = [(rb, g, mt_old + Vector([_num(rb, a) for a in "xyz"]) +
              Vector([_num(g, a) for a in "xyz"])) for rb, g in _geoms(po)]
    t_lo, t_hi = fit_target(lo, hi)
    h_lo, h_hi = have
    scale = Vector([(t_hi[i] - t_lo[i]) / max(h_hi[i] - h_lo[i], 1e-6) for i in range(3)])
    centre = (lo + hi) / 2.0                    # where the editor puts modelTrans
    for a, v in zip("XYZ", centre):
        po.set_float("modelTrans" + a, round(v, 3))
    for rb, g, c_old in geoms:
        body = Vector([_num(rb, a) for a in "xyz"])
        c_new = Vector([t_lo[i] + (c_old[i] - h_lo[i]) * scale[i] for i in range(3)])
        for a, v in zip("xyz", c_new - centre - body):
            g.set_float(a, round(v, 3))
        # each of the geom's own axes is stretched like the model axis it
        # lies along (a cylinder laid along X with Pitch 90 gets X's)
        M, _k = geom_matrix(g)
        own = [max(range(3), key=lambda i: abs(M[i][j])) for j in range(3)]
        s_own = [scale[own[j]] for j in range(3)]
        cls = int(g.get("class", 1) or 1)
        if cls == 1:
            for key, j in (("width", 0), ("height", 1), ("length", 2)):
                g.set_float(key, round(max(_num(g, key) * s_own[j], MIN_GEOM), 3))
        else:
            r = _num(g, "radius")
            if cls == 2:
                g.set_float("radius", round(max(r * sum(s_own) / 3.0, MIN_GEOM / 2), 3))
            else:
                g.set_float("radius", round(max(r * (s_own[0] + s_own[1]) / 2.0, MIN_GEOM / 2), 3))
                g.set_float("length", round(max(_num(g, "length") * s_own[2], 0.0), 3))
    return len(geoms)


def fit_children(proto, have, target):
    """Move the children, doors, wheels and superstructures with the fit:
    from where they were in the template's box to the same place in the
    new one. Wheels keep their height above the bottom (a wheel model does
    not grow with the vehicle). Returns the number moved."""
    h_lo, h_hi = have
    t_lo, t_hi = target
    scale = [(t_hi[i] - t_lo[i]) / max(h_hi[i] - h_lo[i], 1e-6) for i in range(3)]
    n = 0
    for group in CHILD_NODES:
        node = proto.child(group)
        if node is None:
            continue
        for c in node.children:
            if c.get("PosX") is None:
                continue
            old = [_num(c, "Pos" + a) for a in "XYZ"]
            new = [t_lo[i] + (old[i] - h_lo[i]) * scale[i] for i in range(3)]
            if group == "Wheels":
                new[2] = t_lo[2] + (old[2] - h_lo[2])
            for a, v in zip("XYZ", new):
                c.set_float("Pos" + a, round(v, 3))
            n += 1
    return n


def new_physics(lo, hi, values=None):
    """(PhysicsObject, RouterCollisions) with one box fitted to a model of
    this bounding box - as the editor writes them."""
    v = dict(BOX_DEFAULTS)
    if values:
        v.update(values)
    t_lo, t_hi = fit_target(lo, hi)
    centre = (lo + hi) / 2.0
    box_c = (t_lo + t_hi) / 2.0 - centre
    size = Vector([max(s, MIN_GEOM) for s in (t_hi - t_lo)])
    geom = Node("Geom", attrs=[
        ["class", TYPE_INT, 1],
        ["mass", TYPE_FLOAT, v["mass"]],
        ["density", TYPE_FLOAT, v["density"]],
        ["friction", TYPE_FLOAT, v["friction"]],
        ["bounce", TYPE_FLOAT, v["bounce"]],
        ["bounceVel", TYPE_FLOAT, v["bounceVel"]],
        ["x", TYPE_FLOAT, round(box_c.x, 3)],
        ["y", TYPE_FLOAT, round(box_c.y, 3)],
        ["z", TYPE_FLOAT, round(box_c.z, 3)],
        ["Yaw", TYPE_FLOAT, 0.0],
        ["Pitch", TYPE_FLOAT, 0.0],
        ["Roll", TYPE_FLOAT, 0.0],
        ["width", TYPE_FLOAT, round(size.x, 3)],
        ["height", TYPE_FLOAT, round(size.y, 3)],
        ["length", TYPE_FLOAT, round(size.z, 3)],
    ])
    body = Node("RigidBody", children=[geom], attrs=[
        ["name", TYPE_STRING, ""],
        ["collMode", TYPE_INT, 4],
        ["x", TYPE_FLOAT, 0.0], ["y", TYPE_FLOAT, 0.0], ["z", TYPE_FLOAT, 0.0],
    ] + [["R%d" % i, TYPE_FLOAT, 1.0 if i in (0, 4, 8) else 0.0] for i in range(9)] + [
        ["rollfrict", TYPE_FLOAT, v.get("rollfrict", ROLLFRICT)],
    ])
    po = Node("PhysicsObject", children=[body], attrs=[
        ["version", TYPE_STRING, "0.1"],
        ["name", TYPE_STRING, ""],
        ["collMode", TYPE_INT, 4],
        ["noMulti", TYPE_INT, 0],
        ["freezed", TYPE_INT, 1],
        ["static", TYPE_INT, 0],
        ["refBody", TYPE_INT, 0],
        ["x", TYPE_FLOAT, 0.0], ["y", TYPE_FLOAT, 0.0], ["z", TYPE_FLOAT, 0.0],
        ["modelTransX", TYPE_FLOAT, round(centre.x, 3)],
        ["modelTransY", TYPE_FLOAT, round(centre.y, 3)],
        ["modelTransZ", TYPE_FLOAT, round(centre.z, 3)],
        ["Enabled", TYPE_INT, 0],
        ["UseAlwayPhysicsGeometry", TYPE_INT, 1],
    ])
    router = Node("RouterCollisions", children=[router_collision(0, 0)])
    return po, router


def router_collision(body, geom, on=1):
    return Node("Collision", attrs=[["body", TYPE_INT, body], ["geom", TYPE_INT, geom],
                                    ["collision", TYPE_INT, on]])


def _place(proto, node, after=None):
    """Put a node where stock files have it (replacing one of its name)."""
    for i, c in enumerate(proto.children):
        if c.name == node.name:
            proto.children[i] = node
            return
    if node.name in NODE_ORDER:
        rank = NODE_ORDER.index(node.name)
        idx = len(proto.children)
        for i, c in enumerate(proto.children):
            if c.name in NODE_ORDER and NODE_ORDER.index(c.name) > rank:
                idx = i
                break
        proto.children.insert(idx, node)
        return
    idx = 0
    for i, c in enumerate(proto.children):
        if c.name in (after or ("Children",)):
            idx = i + 1
    proto.children.insert(idx, node)


def sanitize_physics(po):
    """Sizes / numbers the game cannot use made safe: every geom at least
    MIN_GEOM big, mass and friction above 0, no NaN. Returns [notes]."""
    notes = []
    if po is None or po.get("FileRef"):
        return notes
    for bi, (rb, g) in enumerate(_geoms(po)):
        cls = int(g.get("class", 1) or 1)
        if cls not in (1, 2, 3, 4):
            g.set("class", TYPE_INT, 1)
            notes.append("physics geom %d had class %s - made a box" % (bi + 1, cls))
            cls = 1
        keys = ("width", "height", "length") if cls == 1 else \
            (("radius",) if cls == 2 else ("radius", "length"))
        for k in keys:
            v = _num(g, k, -1.0)
            low = 0.0 if (k == "length" and cls == 4) else (MIN_GEOM / 2 if k == "radius" else MIN_GEOM)
            if v < low or (v <= 0.0 and low > 0.0):
                g.set_float(k, low if low > 0.0 else 0.0)
                notes.append("physics geom %d: %s %s -> %g" % (bi + 1, k, round(v, 3), low))
        for k in ("x", "y", "z"):
            if g.get(k) is not None and not math.isfinite(float(g.get(k) or 0.0)):
                g.set_float(k, 0.0)
                notes.append("physics geom %d: %s was not a number - 0" % (bi + 1, k))
        for k in ("mass", "friction"):
            if g.get(k) is not None and _num(g, k, 0.0) <= 0.0:
                g.set_float(k, BOX_DEFAULTS[k])
                notes.append("physics geom %d: %s was 0 - %g" % (bi + 1, k, BOX_DEFAULTS[k]))
    return notes


def ensure_router(proto):
    """One RouterCollisions Collision per geom, as the editor writes them."""
    po = proto.child("PhysicsObject")
    if po is None or po.get("FileRef"):
        return
    router = proto.child("RouterCollisions")
    have = {(c.get("body"), c.get("geom")): c for c in router.children} if router else {}
    want = []
    bodies = [rb for rb in po.children if rb.name == "RigidBody"]
    for bi, rb in enumerate(bodies):
        for gi, _g in enumerate([g for g in rb.children if g.name == "Geom"]):
            want.append(have.get((bi, gi)) or router_collision(bi, gi))
    if router is None:
        router = Node("RouterCollisions")
        _place(proto, router)
    router.children = want


# ---------------------------------------------------------------------------
# What the editor and the game need in the file
# ---------------------------------------------------------------------------

def kind_of(proto):
    """'PERSON', 'VEHICLE' or 'OBJECT' by the attributes the class saves."""
    if proto.get("Role") is not None:
        return 'PERSON'
    if proto.get("TaskType") is not None:
        return 'VEHICLE'
    return 'OBJECT'


def folder_of(header_path):
    """Top folder under Prototypes of a stored path ('Vehicles'), or ''."""
    p = (header_path or "").replace("\\", "/")
    i = p.lower().find("prototypes/")
    if i < 0:
        return ""
    rest = p[i + len("prototypes/"):].split("/")
    return rest[0] if len(rest) > 1 else ""


def kind_for_folder(folder):
    f = (folder or "").lower()
    if f == "vehicles":
        return 'VEHICLE'
    if f == "persons":
        return 'PERSON'
    return 'OBJECT'


def _convert(t, v):
    if t == TYPE_INT:
        return int(round(float(v))) & 0xFFFFFFFF      # the file holds u32
    if t == TYPE_FLOAT:
        return float(v)
    return str(v)


def _insert_attr(proto, order, key, typ, value):
    """Add an attribute after the one before it in the stock order."""
    keys = [a[0] for a in proto.attrs]
    idx = 0
    pos = [k for k, _t, _d in order].index(key)
    for k, _t, _d in reversed(order[:pos]):
        if k in keys:
            idx = keys.index(k) + 1
            break
    proto.attrs.insert(idx, [key, typ, value])


def ensure_fields(proto, kind):
    """Add what the editor / the game read but this prototype lacks (in the
    stock order) and fix wrong value types. Returns [notes]."""
    notes = []
    order = list(BASE_ATTRS)
    if kind == 'VEHICLE':
        order += [("DirtSpotTexture", TYPE_STRING, VEHICLE_DIRT_TEXTURE)] + list(VEHICLE_ATTRS)
    for key, typ, default in order:
        cur = next((a for a in proto.attrs if a[0] == key), None)
        if cur is None:
            if key == "DirtSpotTexture":
                continue             # optional (some vehicles have none)
            value = VEHICLE_VALUES.get(key, default) if kind == 'VEHICLE' else default
            _insert_attr(proto, order, key, typ, value)
            notes.append("%s added (%r)" % (key, value))
        elif cur[1] != typ:
            try:
                cur[2] = _convert(typ, cur[2])
                cur[1] = typ
                notes.append("%s written as %s" % (key, {TYPE_INT: "a whole number",
                                                        TYPE_FLOAT: "a number",
                                                        TYPE_STRING: "text"}[typ]))
            except (TypeError, ValueError):
                cur[1], cur[2] = typ, default
                notes.append("%s was unreadable - %r" % (key, default))
    for name in REQUIRED_NODES:
        if proto.child(name) is None:
            node = Node(name, attrs=[["name", TYPE_STRING, "none"]] if name == "defanim" else [])
            _place(proto, node)
            notes.append("%s node added" % name)
    d = proto.child("defanim")
    if d is not None and d.get("name") is None:
        d.attrs.insert(0, ["name", TYPE_STRING, "none"])
        notes.append("defanim name 'none' added")
    return notes


def _ids_ok(lights):
    ids = [l.get("id") for l in lights.children if l.name == "light"]
    return len(ids) == len(set(ids))


def game_checks(proto, header_path, filepath, scene=None, lights_written=None):
    """What would keep the editor or the game from using this prototype.
    Returns [(level, text)], level 'ERROR' (do not write), 'WARNING' or 'OK'."""
    out = []
    kind = kind_of(proto)
    folder = folder_of(header_path)
    here = gamedata.prototype_path_for(filepath) if filepath else None
    if not here:
        out.append(('WARNING', "The file is not inside a 'Prototypes' folder - the game finds "
                               "prototypes by their path; save it in <mod>/Prototypes/%s/..."
                    % ("Vehicles" if kind == 'VEHICLE' else "Objects")))
    elif here.lower() != (header_path or "").lower():
        out.append(('WARNING', "The path stored in the file (%s) is not where it is saved (%s)"
                    % (header_path, here)))
    else:
        out.append(('OK', "Path %s" % header_path))
    if folder and folder.lower() not in [f.lower() for f in EDITOR_FOLDERS]:
        out.append(('WARNING', "The editor lists only Prototypes/%s - '%s' does not show there"
                    % (", ".join(EDITOR_FOLDERS), folder)))
    elif folder:
        want = {'VEHICLE': "vehicles", 'PERSON': "persons"}.get(kind)
        if want and folder.lower() != want:
            out.append(('WARNING', "A %s prototype in Prototypes/%s - stock %s are in "
                                   "Prototypes/%s" % (kind.lower(), folder, want, want.title())))
        elif kind == 'OBJECT' and folder.lower() == "persons":
            # (objects in Prototypes/Vehicles are fine: the game's wheels,
            # doors and superstructures are saved there)
            out.append(('WARNING', "No person settings (Role) but saved in Prototypes/%s"
                        % folder))
    model = str(proto.get("ModelName", "") or "")
    n_kids = sum(len(proto.child(k).children) for k in CHILD_NODES if proto.child(k) is not None)
    if not model and not n_kids:
        out.append(('ERROR', "No model (ModelName is empty) - set Model"))
    elif not model:
        out.append(('WARNING', "No model (ModelName is empty) - only its %d children show"
                    % n_kids))
    elif not model.lower().startswith("mod:"):
        out.append(('WARNING', "ModelName %r does not start with 'mod:' as the game's do" % model))
    elif scene is not None and not resolve_game_path(model, scene):
        out.append(('WARNING', "Model %s is not in the mod or the game folder (yet)" % model))
    else:
        out.append(('OK', "Model %s" % model))
    for key in ("HalfBurnedModelName", "FullBurnedModelName"):
        b = str(proto.get(key, "") or "")
        if b and scene is not None and not resolve_game_path(b, scene):
            out.append(('WARNING', "%s %s not found" % (key, b)))
    if not str(proto.get("Name", "") or "").strip():
        out.append(('WARNING', "No Name (the editor shows the file name)"))
    po = proto.child("PhysicsObject")
    if po is None:
        if kind == 'VEHICLE':
            out.append(('WARNING', "A vehicle without physics cannot drive or collide - "
                                   "pick Physics: Fit to Model or One Box"))
    elif po.get("FileRef"):
        out.append(('OK', "Physics from %s" % po.get("FileRef")))
    else:
        g = _geoms(po)
        router = proto.child("RouterCollisions")
        if not g:
            # (13 stock animals and persons have one: they do not collide)
            out.append(('WARNING' if kind != 'VEHICLE' else 'ERROR',
                        "PhysicsObject without a geom (box) - it does not collide"))
        else:
            small = [i + 1 for i, (_rb, gg) in enumerate(g) if min(geom_local_size(gg)) < MIN_GEOM * 0.999
                     and int(gg.get("class", 1) or 1) != 4]
            if small:
                out.append(('WARNING', "Physics geom %s smaller than %g units" % (small, MIN_GEOM)))
            if router is None or len(router.children) != len(g):
                out.append(('WARNING', "RouterCollisions does not have one entry per geom"))
            box = physics_box(po)
            if box is not None:
                s = box[1] - box[0]
                out.append(('OK', "Physics %d geom%s, %.0f x %.0f x %.0f" %
                            (len(g), "" if len(g) == 1 else "s", s.x, s.y, s.z)))
    missing = []
    if scene is not None:
        for group in CHILD_NODES:
            node = proto.child(group)
            for c in (node.children if node is not None else []):
                f = str(c.get("Filename", "") or "")
                if f and not resolve_game_path(f, scene):
                    missing.append(f)
    if missing:
        out.append(('WARNING', "%d child prototype%s not found: %s" % (
            len(missing), "" if len(missing) == 1 else "s", ", ".join(sorted(set(missing))[:3]))))
    lights = proto.child("lights")
    if lights is not None and not _ids_ok(lights):
        out.append(('ERROR', "Two lights have the same id"))
    elif lights is not None and lights_written is not None:
        out.append(('OK', "%d light%s" % (lights_written, "" if lights_written == 1 else "s")))
    for name in REQUIRED_NODES:
        if proto.child(name) is None:
            out.append(('ERROR', "No %s node" % name))
    return out


# ---------------------------------------------------------------------------
# Building the prototype
# ---------------------------------------------------------------------------

def _stem(path):
    return os.path.splitext(path.replace("\\", "/").split("/")[-1])[0]


def burned_name(template_model, template_burned, new_model):
    """The new model's burned model, named like the template's
    ('itw.v3o' / 'itw_hb.v3o' -> 'mine.v3o' / 'mine_hb.v3o'), or ''."""
    if not template_burned or not new_model:
        return ""
    old, burned = _stem(template_model), _stem(template_burned)
    if not old or not burned.lower().startswith(old.lower()):
        return ""
    folder = new_model.replace("\\", "/").rsplit("/", 1)[0] + "/" if "/" in new_model else ""
    ext = os.path.splitext(template_burned)[1] or os.path.splitext(new_model)[1]
    return folder + _stem(new_model) + burned[len(old):] + ext


def scratch_prototype(name, model_name, kind='VEHICLE'):
    """A prototype made from scratch with what stock prototypes of this kind
    have (a vehicle: the values of most stock vehicles, an Explosion)."""
    proto = Node("Prototype")
    proto.children = [Node("Children"), Node("animations"),
                      Node("defanim", attrs=[["name", TYPE_STRING, "none"]]),
                      Node("commands"), Node("lights")]
    for key, typ, default in BASE_ATTRS:
        v = default
        if kind == 'VEHICLE':
            v = VEHICLE_VALUES.get(key, default)
        proto.attrs.append([key, typ, v])
    proto.set_str("Name", name)
    proto.set_str("ModelName", model_name)
    if kind == 'VEHICLE':
        proto.attrs.append(["DirtSpotTexture", TYPE_STRING, VEHICLE_DIRT_TEXTURE])
        for key, typ, default in VEHICLE_ATTRS:
            proto.attrs.append([key, typ, default])
        proto.children.append(Node("Explosion", attrs=[[k, TYPE_STRING, v] for k, v in VEHICLE_EXPLOSION]))
    return proto


def build(template, name, model_name, *, physics='FIT', keep_children=True,
          bounds=None, kind=None, scene=None, fit_kids=True):
    """A new Prototype node from a template (a Prototype node, or None for
    one made from scratch). Everything but the lights is copied; returns
    (prototype, [notes]).

    Physics is never left out by accident: FIT / BOX fit to bounds (the
    scene's model), else to the model file's own box, else the template's
    physics as it is, else a default box of a stock vehicle's (object's)
    size. Only physics 'NONE' writes none."""
    notes = []
    if template is None:
        kind = kind or 'VEHICLE'
        proto = scratch_prototype(name, model_name, kind)
        # nothing to copy: As Template means a fitted box too
        physics = {'FIT': 'BOX', 'COPY': 'BOX'}.get(physics, physics)
    else:
        proto = copy.deepcopy(template)
        kind = kind_of(proto)
        lights = proto.child("lights")
        if lights is not None:
            lights.children = []
        proto.set_str("Name", name)
        old_model = template.get("ModelName", "")
        if model_name:
            proto.set_str("ModelName", model_name)
            for key in ("HalfBurnedModelName", "FullBurnedModelName"):
                if proto.get(key) is not None:
                    b = burned_name(old_model, template.get(key, ""), model_name)
                    if b and scene is not None and not resolve_game_path(b, scene):
                        notes.append("%s %s does not exist - left empty (the model is used)"
                                     % (key, b))
                        b = ""
                    proto.set_str(key, b)
        else:
            notes.append("Model: still the template's (%s) - set Model" % old_model)
        if not keep_children:
            n = 0
            for key in CHILD_NODES:
                node = proto.child(key)
                if node is not None:
                    n += len(node.children)
                    if key == "Children":
                        node.children = []
                    else:
                        proto.children.remove(node)
            if n:
                notes.append("%d children / wheels / doors left out" % n)

    if bounds is None and physics in ('FIT', 'BOX'):
        path = resolve_game_path(str(proto.get("ModelName", "") or ""), scene) if scene else ""
        fb = model_file_bounds(path) if path else None
        if fb is not None:
            bounds = fb
            notes.append("physics fitted to the model file's box (no model mesh in the scene)")

    po = proto.child("PhysicsObject")
    have = physics_box(po) if po is not None and not po.get("FileRef") else None
    if physics == 'NONE':
        for key in PHYSICS_NODES:
            node = proto.child(key)
            if node is not None:
                proto.children.remove(node)
        notes.append("no physics" + (" - a vehicle without physics cannot drive"
                                     if kind == 'VEHICLE' else ""))
    elif po is not None and po.get("FileRef"):
        if physics in ('FIT', 'BOX'):
            notes.append("physics is shared from %s - kept" % po.get("FileRef"))
    elif physics in ('FIT', 'BOX') and bounds is not None:
        if physics == 'FIT' and po is not None and _geoms(po):
            n = fit_physics(po, *bounds)
            notes.append("%d physics box%s fitted to the model" % (n, "" if n == 1 else "es"))
        else:
            _new_box(proto, po, bounds)
            notes.append("1 physics box fitted to the model")
    elif po is None or not _geoms(po):
        # nothing measured and nothing to copy: a default box, so the game
        # has physics to collide and drive with
        b = DEFAULT_BOUNDS['VEHICLE' if kind == 'VEHICLE' else 'OBJECT']
        bounds = (Vector(b[0]), Vector(b[1]))
        _new_box(proto, po, bounds)
        notes.append("no model to measure - a default %s-sized physics box (check it in "
                     "Prototype Parts)" % ("vehicle" if kind == 'VEHICLE' else "object"))
    elif physics in ('FIT', 'BOX'):
        notes.append("no model to fit the physics to - the template's kept as it is")
    po = proto.child("PhysicsObject")
    if fit_kids and template is not None and have is not None and po is not None \
            and not po.get("FileRef") and physics in ('FIT', 'BOX'):
        now = physics_box(po)
        if now is not None:
            n = fit_children(proto, have, now)
            if n:
                notes.append("%d children / wheels / doors moved with the fit" % n)
    notes += sanitize_physics(po)
    ensure_router(proto)
    fixed = ensure_fields(proto, kind)
    if template is not None:
        # a template missing what the game reads (old or hand-made files)
        notes += ["fixed: " + n for n in fixed]
    update_checklist(proto)
    return proto, notes


def update_checklist(proto, lights=None):
    """The editor's checklist (EditingNotes) for what is in the prototype:
    Physics and Children ok (or not needed when there are none), Lights the
    same when the number of lights is given. The other columns as they were."""
    from .protoattrs import set_note
    v = int(proto.get("EditingNotes", 0) or 0)
    po = proto.child("PhysicsObject")
    v = set_note(v, 0, 'OK' if po is not None else 'NONE')
    kids = sum(len(proto.child(k).children) for k in CHILD_NODES if proto.child(k) is not None)
    v = set_note(v, 1, 'OK' if kids else 'NONE')
    if lights is not None:
        v = set_note(v, 2, 'OK' if lights else 'NONE')
    proto.set("EditingNotes", TYPE_INT, v)


def _new_box(proto, po, bounds):
    old = _geoms(po)[0][1] if po is not None and _geoms(po) else None
    values = {k: _num(old, k, BOX_DEFAULTS[k]) for k in BOX_DEFAULTS} if old else None
    new_po, router = new_physics(*bounds, values=values)
    if po is not None:          # keep the template's own settings
        for key in ("collMode", "noMulti", "freezed", "static", "Enabled",
                    "UseAlwayPhysicsGeometry"):
            if po.get(key) is not None:
                new_po.set(key, TYPE_INT, po.get(key))
    _place(proto, new_po)
    _place(proto, router)


def summary_lines(proto):
    """Short text about a template for the export dialog."""
    po = proto.child("PhysicsObject")
    out = []
    name = proto.get("Name", "")
    out.append("%s  (%s, %s)" % (name, _stem(proto.get("ModelName", "")) or "no model",
                                 kind_of(proto).lower()))
    kids = sum(len(proto.child(k).children) for k in CHILD_NODES if proto.child(k) is not None)
    cmds = proto.child("commands")
    out.append("%d commands, %d children / wheels / doors" % (
        len(cmds.children) if cmds is not None else 0, kids))
    if po is None:
        out.append("no physics")
    elif po.get("FileRef"):
        out.append("physics from %s" % po.get("FileRef"))
    else:
        g = _geoms(po)
        out.append("physics: %d box%s" % (len(g), "" if len(g) == 1 else "es"))
    return out
