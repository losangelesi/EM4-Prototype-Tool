# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prototype Parts: the kept prototype's physics geoms, children, doors,
wheels and superstructures as objects in the scene - move, turn and size them
in the viewport like any object, swing the doors open to see where they go,
copy, add or remove children, then Apply Parts writes them back into the
kept prototype (the next export with Keep Prototype writes the file).

What the game reads (em4.exe and the stock files, see EM4_Editor_Guide.md)
  - a physics geom's middle = modelTrans + the body's x y z + the geom's x y z
  - a box's width / height / length are full sizes along its own x / y / z;
    a sphere has a radius; a cylinder (class 3) and a capsule (class 4) run
    along their own z: radius, and length (a capsule's leaves out its round
    ends). Yaw turns about x, Pitch about y, Roll about z (em4.exe 0x5740c0)
  - a child's PosX / PosY / PosZ is where its own origin sits in the model;
    Rotation is 9 numbers, rows of the matrix that turns the child's own
    axes into the model's (column i = where the child's axis i points),
    written with 3 decimals as the editor does
  - a door turns about its Axis (in its own axes: 313 of the 323 stock
    doors use 0 0 1, 10 use 0 1 0) by OpenAngle degrees (the sign is the
    way it opens)
  - every child has an ID no other child of the prototype has (the game
    finds a door's object by it)
  - the editor writes Wheels / Doors / Superstructures only when there are any

Each part's own game settings (em4.exe, checked 2026-12-01):
  - a door is Revolving (Type 0: it turns about its Axis by OpenAngle) or
    Sliding (Type 1: the game plays its model's own animation instead,
    VisAnimation_cl::Start at 0x4fb8ca). The vehicle editor's door box
    (0x5d356f) offers the Axis X / Y / Z only (X when AxisX is 1, Y when
    AxisY is 1, else Z), Action Type None 0 / Equipment 1 / Person 2 /
    Special 3 (the script enum DAT_NONE..DAT_SPECIAL), open and close
    sounds, a group and a name; the house editor's (0x57c025) Closed 0 /
    Open 16 / Locked 17 / Always Open 18 and an Entrance Door tick
  - to open a door for an action (0x4fb5f0) the game takes the FIRST door
    of that action type: group 0 opens it alone, another group opens every
    door of that group
  - a wheel steers or not (VehicleWheel Steering; 331 of 713 stock wheels)
  - a child's BurnStatus is three ticks of the editor's child box: intact
    1, half burnt 2, burnt 4 (0x57e172; a 0 in the file reads as 7);
    Instantiate is the box's 'Instantiate' tick: on, the game makes the
    child an object of its own when the parent is placed (0x44ea30); off,
    it stays part of the parent's model, shown by its burn states
  - the game finds superstructures by Name (SUPER_NAMES, em4.exe 0x9dc5d8..)

Only the parts that were moved, turned, sized, given another file, another
angle (doors) or other settings are written; everything else stays exactly
as it was."""

import base64
import json
import math
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty,
                       StringProperty)
from mathutils import Matrix, Quaternion, Vector

from . import e4pfile, gamedata
from .properties import alert_label
from .e4pfile import TYPE_FLOAT, TYPE_INT, TYPE_STRING, Node

PART_TAG = "em4_part"              # group: Children / Doors / Wheels / Superstructures / Geom
PART_INDEX = "em4_part_index"      # index in its group (Geom: [body, geom])
PART_WAS = "em4_part_was"          # the values it was built from (changed or not)
PART_FILE = "em4_part_file"        # a child's Filename (edit it with Set File)
PART_MODEL = "em4_part_model"      # on a child's model meshes: they belong to a part
DOOR_ANGLE = "em4_door_angle"      # door's OpenAngle (edit it on the door)
EDITS_PROP = "em4_parts_edits"     # scene: applied part values not yet in the file (JSON)
OPS_PROP = "em4_parts_ops"         # scene: parts added / removed, not yet in the file (JSON)
FLAGS_PROP = "em4_parts_flags"     # scene: what Show Parts showed [physics, children, models]
PARTS_COLLECTION = "EM4 Parts"
CHILD_GROUPS = ("Children", "Doors", "Wheels", "Superstructures")
GEOM_CLASSES = {1: "Box", 2: "Sphere", 3: "Cylinder", 4: "Capsule"}
GROUP_LABEL = {"Children": "Child", "Doors": "Door", "Wheels": "Wheel",
               "Superstructures": "Superstructure"}
GROUP_TYPE = {"Children": 0, "Wheels": 2, "Doors": 3, "Superstructures": 4}
GROUP_ICON = {"Children": 'OBJECT_DATA', "Doors": 'MOD_SOLIDIFY', "Wheels": 'MESH_CIRCLE',
              "Superstructures": 'MOD_BUILD', "Geom": 'MESH_CUBE'}
SEGMENTS = 16
IDENTITY_TEXT = "1.000 0.000 0.000 0.000 1.000 0.000 0.000 0.000 1.000"
GEOM_WAS_LEN = 15                  # centre 3, own size 3, turn 9
PART_KIND = "em4_part_kind"        # the node's name: Child, or FireChild (no settings here)
PART_FIELDS = "em4_part_fields"    # the game settings it was built from (JSON)
DOOR_AXIS_RAW = "em4_door_axis_raw"  # the door's Axis as the file has it
EDIT_LOCK = "em4_parts_edit_lock"  # an object Edit Parts made unselectable
EDITING_PROP = "em4_parts_editing"   # scene: the parts Edit Parts is editing ('ALL' or a group)
STEER_TAG = "em4_steer"            # the empty a wheel's model hangs from (Steering preview)

# the editor's door Axis choices (the door's own axes)
DOOR_AXES = {'X': (1.0, 0.0, 0.0), 'Y': (0.0, 1.0, 0.0), 'Z': (0.0, 0.0, 1.0)}
# what a door is opened for: vehicle doors (the vehicle editor) and house
# doors (the house editor) - both are the file's ActionType
VEHICLE_ACTIONS = (
    ('NONE', "None", "No action of the game opens it (scripts can open it by name)", 0),
    ('EQUIPMENT', "Equipment", "Opened when equipment is taken out or put back", 1),
    ('PERSON', "Person", "Opened when people get in or out", 2),
    ('SPECIAL', "Special", "Opened for the vehicle's special action (e.g. the ambulance's rear "
                           "doors for the stretcher)", 3))
HOUSE_STATES = (
    ('CLOSED', "Closed", "A house door, closed at the start", 0),
    ('OPEN', "Open", "A house door, open at the start", 16),
    ('LOCKED', "Locked", "A house door, locked", 17),
    ('ALWAYS', "Always Open", "A house door that is always open", 18))
DOOR_TYPES = (
    ('TURN', "Revolving", "Turns about its axis by the Open Angle", 0),
    ('SLIDE', "Sliding", "The game plays the door model's own animation (Axis and Open Angle "
                         "are not used)", 1))
# superstructures the game finds by name (em4.exe 0x9dc5d8 - 0x9dc948, next
# to the vehicle code that moves them), with the stock vehicles using them
SUPER_NAMES = (
    ("rifle", "Drive-by shooting rifle (civil cars, getaway car)"),
    ("cannon", "Water cannon (TLF, LPF, FLB, WaW, DLK)"),
    ("base", "Turntable ladder base (DLK), crane base (FGR)"),
    ("l1", "Turntable ladder section 1 (DLK)"),
    ("l2", "Turntable ladder section 2 (DLK)"),
    ("l3", "Turntable ladder section 3 (DLK)"),
    ("l4", "Turntable ladder section 4 (DLK)"),
    ("basket", "Turntable ladder basket (DLK)"),
    ("arm", "Crane arm (FGR)"),
    ("arm2", "Crane arm 2 (FGR)"),
    ("arm3", "Crane arm 3 (FGR)"),
    ("arm4", "Crane arm 4 (FGR)"),
    ("hook", "Crane hook (FGR)"),
    ("boat", "Boat on the boat carrier (FGRB)"),
    ("support1", "Boat carrier stand 1 (FGRB)"),
    ("support2", "Boat carrier stand 2 (FGRB)"),
    ("FMB", "Boat trailer part (TFMB)"),
    ("FMB1", "Boat trailer part 1 (TFMB)"),
    ("RL", "Wheel loader carrier part (FGR_RB)"),
    ("RL1", "Wheel loader carrier part 1 (FGR_RB)"),
    ("RL2", "Wheel loader carrier part 2 (FGR_RB)"),
    ("liftarm", "Lift arm (FGR_T)"),
    ("spotlight", "Spotlight (RW)"),
    ("connector0", "Tube connector 0 (GTF)"),
    ("connector1", "Tube connector 1 (GTF)"),
    ("connector2", "Tube connector 2 (GTF)"),
    ("connector3", "Tube connector 3 (GTF)"))
SUPER_NAME_TEXT = dict(SUPER_NAMES)
DOOR_PREVIEW = (
    ('ALL', "All Doors", "Doors Open turns every revolving door"),
    ('PERSON', "Person", "Only the doors the game opens when people get in or out: the first "
                         "Person door, with the doors of its group"),
    ('EQUIPMENT', "Equipment", "Only the doors the game opens for equipment: the first "
                               "Equipment door, with the doors of its group"),
    ('SPECIAL', "Special", "Only the doors the game opens for the special action: the first "
                           "Special door, with the doors of its group"))
_PREVIEW_ACTION = {'PERSON': 2, 'EQUIPMENT': 1, 'SPECIAL': 3}
INT_MAX = 2 ** 31 - 1


# ---------------------------------------------------------------------------
# Game <-> Blender
# ---------------------------------------------------------------------------

def _lin(f):
    """Linear part of a point mapping (columns = images of the unit axes)."""
    o = Vector(f(Vector((0.0, 0.0, 0.0))))
    cols = [Vector(f(e)) - o for e in (Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)),
                                        Vector((0.0, 0.0, 1.0)))]
    return Matrix((cols[0], cols[1], cols[2])).transposed()


def rotation_rows(text):
    try:
        r = [float(x) for x in str(text or "").split()]
    except ValueError:
        r = []
    if len(r) != 9:
        r = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    return Matrix((r[0:3], r[3:6], r[6:9]))


def rotation_text(R):
    vals = [R[i][j] for i in range(3) for j in range(3)]
    return " ".join("%.3f" % (0.0 if abs(v) < 5e-4 else v) for v in vals)


def _flat(R):
    return [R[a][b] for a in range(3) for b in range(3)]


def child_matrix(space, pos, R):
    """World matrix of a part at game position pos turned by R (own axes ->
    model axes): its local Blender axes follow the part's own."""
    G = _lin(space.to_game)
    B = _lin(space.to_blender)
    M = (B @ R @ G).to_4x4()
    M.translation = space.to_blender(Vector(pos))
    return M


def child_values(space, M):
    """(game position, R) of a part's world matrix (scale left out)."""
    G = _lin(space.to_game)
    B = _lin(space.to_blender)
    L = M.to_3x3().normalized()
    R = (G @ L @ B).to_quaternion().to_matrix()
    return Vector(space.to_game(M.translation)), R


# mirrored to the other side of the model (game y -> -y): the copy is the
# part mirrored, then turned half round about its own up axis so it is not
# a mirror image - stock right wheels are the left ones turned 180 degrees
# (diag -1 -1 1), stock right doors the left ones the same way
_MIRROR_Y = Matrix(((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)))


def mirrored_rotation(R):
    """R of the copy of a part on the other side of the model."""
    # the part's own axis that runs most along the model's forward (x) axis
    # is flipped with the model's y: a proper turn again (det +1)
    a = max((0, 1), key=lambda j: abs(R[0][j]))
    F = Matrix.Identity(3)
    F[a][a] = -1.0
    return _MIRROR_Y @ R @ F


# ---------------------------------------------------------------------------
# A part's own game settings (Object.em4_part_game)
# ---------------------------------------------------------------------------

_loading = [False]                   # filling em4_part from the file: no previews


def _clamp_int(v, default=0):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return max(0, min(v, INT_MAX))


def door_axis_key(ax):
    """'X' / 'Y' / 'Z' as the editor shows the axis (it tests AxisX == 1,
    then AxisY == 1, else Z), 'OTHER' when it is not one of the three."""
    t = tuple(float(v) for v in ax)
    for k, v in DOOR_AXES.items():
        if all(abs(a - b) < 1e-6 for a, b in zip(t, v)):
            return k
    return 'OTHER'


def door_axis(ob):
    """The door's axis in its own game axes, as the settings have it now."""
    p = ob.em4_part_game
    if p.axis in DOOR_AXES:
        return Vector(DOOR_AXES[p.axis])
    raw = list(ob.get(DOOR_AXIS_RAW, [0.0, 0.0, 1.0]))
    v = Vector(raw) if len(raw) == 3 else Vector((0.0, 0.0, 1.0))
    return v if v.length > 1e-9 else Vector((0.0, 0.0, 1.0))


def _get_choice(items, raw):
    nums = [it[3] for it in items]
    return raw if raw in nums else nums[0]


def _get_vehicle_action(self):
    return _get_choice(VEHICLE_ACTIONS, self.action)


def _set_vehicle_action(self, value):
    self.action = value


def _get_house_state(self):
    return _get_choice(HOUSE_STATES, self.action)


def _set_house_state(self, value):
    self.action = value


def _get_door_type(self):
    return _get_choice(DOOR_TYPES, self.door_type_value)


def _set_door_type(self, value):
    self.door_type_value = value


def _door_preview_update(self, context):
    if not _loading[0] and context is not None and context.scene is not None:
        swing_doors(context.scene)


def _axis_update(self, context):
    if _loading[0]:
        return
    ob = self.id_data
    if isinstance(ob, bpy.types.Object) and ob.get(PART_TAG) == "Doors" and context is not None:
        aim_hinge(ob, gamedata.GameSpace.from_scene(context.scene))
        swing_doors(context.scene)


def _steer_update(self, context):
    if not _loading[0] and context is not None and context.scene is not None:
        steer_wheels(context.scene)


def _super_names(self, context, text):
    ob = self.id_data
    if not isinstance(ob, bpy.types.Object) or ob.get(PART_TAG) != "Superstructures":
        return []
    t = (text or "").lower()
    return [(n, d) for n, d in SUPER_NAMES if t in n.lower() or t in d.lower()]


class EM4PartSettings(bpy.types.PropertyGroup):
    """The game settings of a child, door, wheel or superstructure shown by
    Show Parts (Apply Parts writes the changed ones)."""
    child_name: StringProperty(
        name="Name", default="",
        description="The part's Name in the prototype. The game finds superstructures by "
                    "name (cannon, l1, basket...); most children, doors and wheels have none",
        search=_super_names, search_options={'SUGGESTION'})
    instantiate: BoolProperty(
        name="Instantiate", default=False,
        description="The editor's 'Instantiate' tick. On: when the parent is placed, the "
                    "game makes the child an object of its own (named by Name, with its own "
                    "physics). Off: it stays part of the parent's model, shown by its burn "
                    "states (on in 530 of the game's 3,687 children, nearly all on houses "
                    "and objects)")
    burn_intact: BoolProperty(name="Intact", default=True,
                              description="Shown while the object is intact (BurnStatus 1)")
    burn_half: BoolProperty(name="Half Burnt", default=True,
                            description="Shown while the object is half burnt (BurnStatus 2)")
    burn_full: BoolProperty(name="Burnt", default=True,
                            description="Shown when the object is burnt out (BurnStatus 4)")
    steering: BoolProperty(
        name="Steers", default=False, update=_steer_update,
        description="The wheel turns when the vehicle steers (VehicleWheel Steering; most "
                    "stock vehicles steer with the front axle)")
    axis: EnumProperty(
        name="Axis", default='Z', update=_axis_update,
        items=[('X', "X", "Turns about its own x axis"),
               ('Y', "Y", "Turns about its own y axis (a flap or a tailgate; 10 stock doors)"),
               ('Z', "Z", "Turns about its own z axis (upright hinge; 313 stock doors)"),
               ('OTHER', "Other", "The file has another axis (kept; the editor shows it as Z)")],
        description="The axis the door turns about, in the door's own axes (the editor offers "
                    "X, Y and Z)")
    door_type_value: IntProperty(name="Type Value", default=0, min=0, max=INT_MAX,
                                 update=_door_preview_update)
    door_type: EnumProperty(
        name="Type", items=[it[:4] for it in DOOR_TYPES], get=_get_door_type,
        set=_set_door_type, update=_door_preview_update,
        description="How the door opens in the game (the file's Type)")
    action: IntProperty(name="Action Type Value", default=0, min=0, max=INT_MAX,
                        update=_door_preview_update)
    vehicle_action: EnumProperty(
        name="Used For", items=[it[:4] for it in VEHICLE_ACTIONS], get=_get_vehicle_action,
        set=_set_vehicle_action, update=_door_preview_update,
        description="Which of the game's actions open this door (the file's ActionType, as the "
                    "vehicle editor offers it)")
    house_state: EnumProperty(
        name="State", items=[it[:4] for it in HOUSE_STATES], get=_get_house_state,
        set=_set_house_state, update=_door_preview_update,
        description="The house door's state (the file's ActionType, as the house editor "
                    "offers it)")
    group: IntProperty(
        name="Group", default=0, min=0, max=999, update=_door_preview_update,
        description="Doors with the same group number (not 0) open together: when the game "
                    "opens one for an action it opens the whole group (0 = on its own)")
    entrance: BoolProperty(
        name="Entrance", default=False,
        description="The house's entrance door (the house editor's Entrance Door tick; the "
                    "game warns when an open house has none)")
    open_sound: StringProperty(
        name="Open Sound", default="",
        description="Sound played when the door opens (empty in every stock door)")
    close_sound: StringProperty(
        name="Close Sound", default="",
        description="Sound played when the door closes (empty in every stock door)")


def burn_value(p):
    v = (1 if p.burn_intact else 0) | (2 if p.burn_half else 0) | (4 if p.burn_full else 0)
    return v or 7                    # the game reads 0 as 7


def fields_now(ob):
    """{key: [type, value]} of the part's game settings as they are now
    ('Door.X' / 'VehicleWheel.X' for the settings in the part's own node)."""
    if ob.get(PART_KIND, "Child") != "Child" or ob.get(PART_TAG) not in CHILD_GROUPS:
        return {}
    p = ob.em4_part_game
    group = ob[PART_TAG]
    f = {"Name": [TYPE_STRING, p.child_name], "Instantiate": [TYPE_INT, int(p.instantiate)],
         "BurnStatus": [TYPE_INT, burn_value(p)]}
    if group == "Wheels":
        f["VehicleWheel.Steering"] = [TYPE_INT, int(p.steering)]
    elif group == "Doors" and ob.get("em4_door_node"):
        if p.axis in DOOR_AXES:
            for k, v in zip(("AxisX", "AxisY", "AxisZ"), DOOR_AXES[p.axis]):
                f["Door." + k] = [TYPE_FLOAT, v]
        f["Door.Type"] = [TYPE_INT, p.door_type_value]
        f["Door.ActionType"] = [TYPE_INT, p.action]
        f["Door.OpenSound"] = [TYPE_STRING, p.open_sound]
        f["Door.CloseSound"] = [TYPE_STRING, p.close_sound]
        f["Door.GroupId"] = [TYPE_INT, p.group]
        f["Door.Entrance"] = [TYPE_INT, int(p.entrance)]
    return f


def load_fields(ob, node, group):
    """Fill the part's em4_part_game from its node and remember what it was."""
    ob[PART_KIND] = node.name
    cid = node.get("ID")
    if isinstance(cid, int) and 0 <= cid <= INT_MAX:
        ob["em4_part_id"] = cid           # shown in the panel
    if node.name != "Child":
        return
    p = ob.em4_part_game
    _loading[0] = True
    try:
        p.child_name = str(node.get("Name", "") or "")
        p.instantiate = bool(_clamp_int(node.get("Instantiate", 0)))
        bs = _clamp_int(node.get("BurnStatus", 7), 7) or 7
        p.burn_intact, p.burn_half, p.burn_full = bool(bs & 1), bool(bs & 2), bool(bs & 4)
        if group == "Wheels":
            w = node.child("VehicleWheel")
            p.steering = bool(_clamp_int(w.get("Steering", 0) if w is not None else 0))
        d = node.child("Door") if group == "Doors" else None
        if d is not None:
            ob["em4_door_node"] = 1
            ax = [float(d.get(k, dv) if d.get(k, dv) is not None else dv)
                  for k, dv in (("AxisX", 0.0), ("AxisY", 0.0), ("AxisZ", 1.0))]
            ob[DOOR_AXIS_RAW] = ax
            p.axis = door_axis_key(ax)
            p.door_type_value = _clamp_int(d.get("Type", 0))
            p.action = _clamp_int(d.get("ActionType", 0))
            p.group = min(_clamp_int(d.get("GroupId", 0)), 999)
            p.entrance = bool(_clamp_int(d.get("Entrance", 0)))
            p.open_sound = str(d.get("OpenSound", "") or "")
            p.close_sound = str(d.get("CloseSound", "") or "")
    finally:
        _loading[0] = False
    ob[PART_FIELDS] = json.dumps(fields_now(ob))


def changed_fields(ob):
    """[(key, type, value)] of the settings changed since the part was
    built or last applied (None when it was built by an older version)."""
    raw = ob.get(PART_FIELDS)
    if raw is None:
        return None
    try:
        was = json.loads(raw)
    except ValueError:
        return None
    out = []
    for key, (typ, value) in fields_now(ob).items():
        old = was.get(key)
        if old is None:
            out.append((key, typ, value))
        elif typ == TYPE_FLOAT:
            if abs(float(old[1]) - float(value)) > 1e-6:
                out.append((key, typ, value))
        elif old[1] != value:
            out.append((key, typ, value))
    return out


def is_house(scene):
    """The kept prototype is a house (its doors use the house editor's states)."""
    f = str(scene.em4_lights.proto_file or "").replace("\\", "/").lower()
    return "/openhouses/" in f or "/houses/" in f


# ---------------------------------------------------------------------------
# Building
# ---------------------------------------------------------------------------

def _collection(context):
    col = bpy.data.collections.get(PARTS_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(PARTS_COLLECTION)
    if not any(c == col for c in context.scene.collection.children_recursive):
        context.scene.collection.children.link(col)
    return col


def part_objects(scene):
    return [o for o in scene.objects if PART_TAG in o]


def _remove_objects(obs):
    n = 0
    for ob in obs:
        me = ob.data if ob.type == 'MESH' else None
        bpy.data.objects.remove(ob)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
        n += 1
    return n


# ---------------------------------------------------------------------------
# Showing and hiding the parts. Blender hides none of an object's children
# with it, so a part's model and its hinge / steering helpers follow the part:
# its eye (sync_part_visibility), the Children eye (em4_bench.show_children,
# also the Children, Doors & Wheels list's) and the Physics eye
# (show_part_kind). Screenshot Mode turns only the markers off
# (set_screenshot_parts): the axes of each part and the physics boxes; the
# child models stay in the picture.
# ---------------------------------------------------------------------------

SHOT_PARTS = "em4_shot_parts"      # scene: names of the markers Screenshot Mode turned off
_hide_seen = {}                    # part name -> its eye's state when last looked at


def _followers(part):
    """The model objects and hinge / steering helpers that hang from a part."""
    return [o for o in part.children_recursive if PART_MODEL in o or o.get("em4_part_hinge")]


def _set_hidden(obs, hidden, view_layer):
    n = 0
    for o in obs:
        try:
            if o.hide_get(view_layer=view_layer) != hidden:
                o.hide_set(hidden, view_layer=view_layer)
                n += 1
        except RuntimeError:
            pass                    # not in this view layer
    return n


@persistent
def sync_part_visibility(scene, depsgraph):
    """A part hidden or shown with its eye takes its model and hinge with it
    (only when its eye changed, so a model can still be hidden on its own)."""
    col = bpy.data.collections.get(PARTS_COLLECTION)
    if col is None:
        return
    vl = depsgraph.view_layer
    for o in col.objects:
        if PART_TAG not in o or o.get(PART_TAG) == "Geom":
            continue
        try:
            hidden = o.hide_get(view_layer=vl)
        except RuntimeError:
            continue
        was = _hide_seen.get(o.name)
        _hide_seen[o.name] = hidden
        if was is not None and was != hidden:
            _set_hidden(_followers(o), hidden, vl)


def show_part_kind(context, kind, show):
    """Show or hide (eye) every part of a kind: 'CHILDREN' (children, doors,
    wheels and superstructures, with their models and hinges) or 'PHYSICS'
    (the physics boxes). Returns how many objects changed."""
    vl = context.view_layer
    n = 0
    for o in context.scene.objects:
        g = o.get(PART_TAG)
        if g is None or (g == "Geom") != (kind == 'PHYSICS'):
            continue
        n += _set_hidden([o] + _followers(o), not show, vl)
        _hide_seen[o.name] = not show
    return n


def set_screenshot_parts(scene, on):
    """Screenshot Mode: turn the parts' markers off - the axes of each child,
    door, wheel and superstructure, the door hinges' arrows and the physics
    boxes - by Disable in Viewports, so their eyes and the child models
    hanging from them are left alone and the models stay in the picture.
    Off: the markers turned off that way come back. Returns how many
    changed."""
    n = 0
    if on:
        hid = [str(x) for x in scene.get(SHOT_PARTS, [])]
        for o in scene.objects:
            marker = (o.type == 'EMPTY' and (PART_TAG in o or o.get("em4_part_hinge"))) \
                or o.get(PART_TAG) == "Geom"
            if marker and not o.hide_viewport and o.name not in hid:
                o.hide_viewport = True
                hid.append(o.name)
                n += 1
        scene[SHOT_PARTS] = hid
    else:
        for name in scene.get(SHOT_PARTS, []):
            o = scene.objects.get(str(name))
            if o is not None and o.hide_viewport:
                o.hide_viewport = False
                n += 1
        if SHOT_PARTS in scene:
            del scene[SHOT_PARTS]
    return n


def remove_parts(context):
    """Remove the objects Show Parts made (only those, and the child models
    it imported for them)."""
    return _remove_objects([o for o in context.scene.objects if PART_TAG in o or PART_MODEL in o
                            or o.get("em4_part_hinge")])


def _kept(scene):
    from .export_e4p import kept_prototype
    kept = kept_prototype(scene)
    if not kept:
        return None, None, None
    proto = next((r for r in kept[1] if r.name == "Prototype"), None)
    return kept[0], kept[1], proto


def _store_kept(scene, path, roots):
    scene.em4_lights.proto_data = base64.b64encode(e4pfile.dumps(path, roots)).decode("ascii")


def geom_shape(geom):
    """(class, full size along its own x, y, z) of a Geom node."""
    from .prototype import geom_local_size
    cls = int(geom.get("class", 1) or 1)
    size = geom_local_size(geom)
    return cls, tuple(max(float(v), 0.01) for v in size)


def _rings_mesh(rings, seg, top_pole=None, bottom_pole=None, caps=False):
    """verts / faces of a body of revolution about z: rings [(z, radius)]
    from the bottom up, optional single pole points, or flat end caps."""
    verts, faces = [], []
    for z, rad in rings:
        for j in range(seg):
            a = 2.0 * math.pi * j / seg
            verts.append((rad * math.cos(a), rad * math.sin(a), z))
    for k in range(len(rings) - 1):
        a0, a1 = k * seg, (k + 1) * seg
        for j in range(seg):
            j1 = (j + 1) % seg
            faces.append((a0 + j, a0 + j1, a1 + j1, a1 + j))
    if bottom_pole is not None:
        p = len(verts)
        verts.append((0.0, 0.0, bottom_pole))
        for j in range(seg):
            faces.append((p, (j + 1) % seg, j))
    if top_pole is not None:
        p = len(verts)
        verts.append((0.0, 0.0, top_pole))
        a = (len(rings) - 1) * seg
        for j in range(seg):
            faces.append((p, a + j, a + (j + 1) % seg))
    if caps:
        faces.append(tuple(reversed(range(seg))))
        a = (len(rings) - 1) * seg
        faces.append(tuple(a + j for j in range(seg)))
    return verts, faces


def shape_points(cls, size, seg=SEGMENTS):
    """(verts, faces) of a geom in its own game axes, centred on 0."""
    sx, sy, sz = size
    if cls == 1:
        h = (sx / 2.0, sy / 2.0, sz / 2.0)
        verts = [(ix * h[0], iy * h[1], iz * h[2])
                 for ix in (-1, 1) for iy in (-1, 1) for iz in (-1, 1)]
        faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        return verts, faces
    r = (sx + sy) / 4.0
    if cls == 3:
        return _rings_mesh([(-sz / 2.0, r), (sz / 2.0, r)], seg, caps=True)
    # sphere / capsule: half rings of a sphere, the capsule's split by its
    # straight middle (length = the whole size less the two round ends)
    half = 0.0 if cls == 2 else max(sz / 2.0 - r, 0.0)
    steps = 4
    rings = []
    for k in range(1, steps + 1):          # bottom end up to its equator
        t = -math.pi / 2 + (math.pi / 2) * k / steps
        rings.append((-half + r * math.sin(t), r * math.cos(t)))
    for k in range(0 if half > 0.0 else 1, steps):      # top end from its equator
        t = (math.pi / 2) * k / steps
        rings.append((half + r * math.sin(t), r * math.cos(t)))
    return _rings_mesh(rings, seg, top_pole=half + r, bottom_pole=-half - r)


def _geom_object(name, space, centre, cls, size, M):
    """A wire mesh object of a geom, its local axes the geom's own."""
    B = _lin(space.to_blender)
    verts, faces = shape_points(cls, size)
    me = bpy.data.meshes.new(name)
    me.from_pydata([B @ Vector(v) for v in verts], [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = child_matrix(space, centre, M)
    ob.display_type = 'WIRE'
    ob.show_in_front = True
    ob.hide_render = True
    return ob


def _vec(node, a, b, c):
    return Vector((float(node.get(a, 0.0) or 0.0), float(node.get(b, 0.0) or 0.0),
                   float(node.get(c, 0.0) or 0.0)))


def _model_path(scene, proto_file, cache):
    """v3o file of a child prototype (its ModelName), or ''."""
    from .import_e4p import resolve_model_path
    if proto_file in cache:
        return cache[proto_file]
    path = resolve_model_path(proto_file, scene)
    model = ""
    if path:
        try:
            _p, roots = e4pfile.load(path)
            proto = next((r for r in roots if r.name == "Prototype"), None)
            if proto is not None:
                model = resolve_model_path(str(proto.get("ModelName") or ""), scene)
        except (OSError, e4pfile.E4PError, ValueError):
            model = ""
    cache[proto_file] = model
    return model


def can_import_models():
    return hasattr(bpy.types, "IMPORT_SCENE_OT_v3o") or "v3o" in dir(bpy.ops.import_scene)


def _import_model(context, path, models, col):
    """Objects of a v3o model (imported once, then linked copies)."""
    s = context.scene.em4_lights
    if path not in models:
        before = set(bpy.data.objects)
        try:
            bpy.ops.import_scene.v3o(filepath=path, import_animations=False,
                                     inverse_scale=int(round(s.model_scale)),
                                     axis_forward=s.axis_forward, axis_up=s.axis_up)
        except (RuntimeError, TypeError, AttributeError):
            models[path] = None
            return []
        new = [o for o in bpy.data.objects if o not in before]
        for o in new:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col.objects.link(o)
        models[path] = new
        return new
    src = models[path]
    if not src:
        return []
    out = []
    for o in src:
        c = o.copy()                  # shares the mesh: one wheel model for all wheels
        c.parent = None
        col.objects.link(c)
        out.append(c)
    return out


def _body_turned(body):
    R = [float(body.get("R%d" % i, 1.0 if i in (0, 4, 8) else 0.0) or 0.0) for i in range(9)]
    return any(abs(R[i] - (1.0 if i in (0, 4, 8) else 0.0)) > 1e-3 for i in range(9))


def _child_object(context, space, col, group, i, c, cache, notes):
    """The empty (and model) of one child / door / wheel / superstructure."""
    from .prototype import _stem
    scene = context.scene
    pos = _vec(c, "PosX", "PosY", "PosZ")
    R = rotation_rows(c.get("Rotation"))
    f = str(c.get("Filename", "") or "")
    name = "%s %d %s" % (GROUP_LABEL[group], i + 1, _stem(f) or c.name)
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = 'ARROWS'
    ob.empty_display_size = max(space.length_to_blender(20.0), 0.02)
    ob.matrix_world = child_matrix(space, pos, R)
    ob.lock_scale = (True, True, True)      # the game has no scale for a part
    ob[PART_TAG] = group
    ob[PART_INDEX] = i
    ob[PART_WAS] = list(pos) + _flat(R)
    if c.get("Filename") is not None:
        ob[PART_FILE] = f
    col.objects.link(ob)
    load_fields(ob, c, group)
    holder = ob
    door = c.child("Door")
    if group == "Doors" and door is not None:
        ang = float(door.get("OpenAngle", 0.0) or 0.0)
        ob[DOOR_ANGLE] = ang
        ob["em4_door_angle_was"] = ang
        holder = _hinge(ob, name, door_axis(ob), space, col)
    elif group == "Wheels":
        holder = _steer_pivot(ob, name, space, col)
    if cache["models"] and f:
        path = _model_path(scene, f, cache["paths"])
        if not path:
            notes.append("%s: model not found" % name)
            return ob
        for m in _import_model(context, path, cache["imported"], col):
            mb = m.matrix_world.copy()
            m.parent = holder
            m.matrix_parent_inverse = Matrix.Identity(4)
            m.matrix_basis = mb
            m[PART_MODEL] = 1
            m.hide_select = True          # pick the part, not its model
    return ob


def _model_cache(models, scene=None):
    ok = bool(models) and can_import_models()
    why = "" if ok or not models else "Child models not loaded: the v3o import add-on is not enabled"
    if ok and scene is not None:
        why = gamedata.v3o_scale_problem(int(round(scene.em4_lights.model_scale)))
        ok = not why
    return {"models": ok, "why": why, "paths": {}, "imported": {}}


def build_parts(context, physics=True, children=True, models=True):
    """Objects for the kept prototype's parts. Returns (count, notes)."""
    from .prototype import geom_matrix
    scene = context.scene
    _path, _roots, proto = _kept(scene)
    if proto is None:
        return 0, ["No prototype kept in this scene (import one or make a New Prototype)"]
    space = gamedata.GameSpace.from_scene(scene)
    remove_parts(context)
    col = _collection(context)
    scene[FLAGS_PROP] = [int(bool(physics)), int(bool(children)), int(bool(models))]
    notes = []
    n = 0
    ph = proto.child("PhysicsObject")
    if physics and ph is not None and ph.child("RigidBody") is not None:
        mt = _vec(ph, "modelTransX", "modelTransY", "modelTransZ")
        bodies = [b for b in ph.children if b.name == "RigidBody"]
        for bi, body in enumerate(bodies):
            bxyz = _vec(body, "x", "y", "z")
            if _body_turned(body):
                notes.append("physics body %d is turned (a person's): its geoms are shown "
                             "without the body's turn" % (bi + 1))
            geoms = [g for g in body.children if g.name == "Geom"]
            for gi, geom in enumerate(geoms):
                cls, size = geom_shape(geom)
                M, _k = geom_matrix(geom)
                centre = mt + bxyz + _vec(geom, "x", "y", "z")
                name = "Physics %s %d.%d" % (GEOM_CLASSES.get(cls, "Geom"), bi + 1, gi + 1)
                ob = _geom_object(name, space, centre, cls, size, M)
                ob[PART_TAG] = "Geom"
                ob[PART_INDEX] = [bi, gi]
                ob[PART_WAS] = list(centre) + list(size) + _flat(M)
                ob["em4_geom_class"] = cls
                col.objects.link(ob)
                n += 1
    elif physics and ph is not None and ph.get("FileRef"):
        notes.append("Physics is in %s (shared file, not shown)" % ph.get("FileRef"))
    if not children:
        if scene.get(EDITING_PROP):
            edit_lock(context, str(scene[EDITING_PROP]))
        return n, notes
    cache = _model_cache(models, scene)
    if cache["why"]:
        notes.append(cache["why"])
    for group in CHILD_GROUPS:
        node = proto.child(group)
        if node is None:
            continue
        for i, c in enumerate(node.children):
            _child_object(context, space, col, group, i, c, cache, notes)
            n += 1
    swing_doors(scene)
    if scene.get(EDITING_PROP):
        edit_lock(context, str(scene[EDITING_PROP]))
    return n, notes


def _swing(swing, door_ob, f):
    swing.rotation_euler = (0.0, 0.0, math.radians(float(door_ob.get(DOOR_ANGLE, 0.0))) * f)


def doors_opening(doors, mode):
    """The doors the game opens for an action (0x4fb5f0): the first door of
    that action type, alone with group 0, else with every door of its group.
    'ALL': every door. doors in the prototype's order."""
    if mode not in _PREVIEW_ACTION:
        return set(doors)
    want = _PREVIEW_ACTION[mode]
    first = next((d for d in doors if d.em4_part_game.action == want and d.get("em4_door_node")), None)
    if first is None:
        return set()
    g = first.em4_part_game.group
    if g == 0:
        return {first}
    return {d for d in doors if d.get("em4_door_node") and d.em4_part_game.group == g}


def swing_doors(scene):
    """Turn the shown doors to Doors Open x their Open Angle: every
    revolving door, or those the game opens for the chosen action. Sliding
    doors stay shut (the game plays their model's animation)."""
    f = scene.em4_parts_door_open
    swings = [sw for sw in scene.objects if sw.get("em4_swing") and sw.parent is not None
              and sw.parent.parent is not None]
    if not swings:
        return
    doors = sorted([o for o in scene.objects if o.get(PART_TAG) == "Doors"],
                   key=lambda o: int(o.get(PART_INDEX, 0)))
    opening = doors_opening(doors, scene.em4_parts_door_action)
    for sw in swings:
        door = sw.parent.parent
        turns = door in opening and door.em4_part_game.door_type_value == 0
        _swing(sw, door, f if turns else 0.0)


def _door_open_update(self, context):
    swing_doors(self)


def _hinge_parts(door_ob):
    """(hinge, swing, model holder) under a door, or None."""
    h = next((o for o in door_ob.children if o.get("em4_part_hinge")), None)
    sw = next((o for o in h.children if o.get("em4_swing")), None) if h is not None else None
    inner = next((o for o in sw.children if o.get("em4_part_hinge")), None) if sw is not None else None
    return (h, sw, inner) if inner is not None else None


def _hinge_turn(axis_game, space):
    B = _lin(space.to_blender)
    a = (B @ Vector(axis_game))
    a = a.normalized() if a.length > 1e-9 else Vector((0.0, 0.0, 1.0))
    # the arrow (local Z) along the axis; the door turns about local Z
    return Vector((0.0, 0.0, 1.0)).rotation_difference(a)


def aim_hinge(door_ob, space):
    """Turn the door's hinge to its axis (after the Axis setting changed);
    its model stays where it is."""
    parts = _hinge_parts(door_ob)
    if parts is None:
        return False
    h, _sw, inner = parts
    q = _hinge_turn(door_axis(door_ob), space)
    h.rotation_mode = 'QUATERNION'
    h.rotation_quaternion = q
    inner.rotation_mode = 'QUATERNION'
    inner.rotation_quaternion = q.inverted()
    return True


def _steer_pivot(wheel_ob, name, space, col):
    """An empty under the wheel that turns about the wheel's own up axis by
    Steering (preview) when the wheel steers; the wheel's model hangs from it."""
    B = _lin(space.to_blender)
    up = B @ Vector((0.0, 0.0, 1.0))
    up = up.normalized() if up.length > 1e-9 else Vector((0.0, 0.0, 1.0))
    p = bpy.data.objects.new(name + " Steer", None)
    p.empty_display_type = 'PLAIN_AXES'
    p.empty_display_size = 0.001
    col.objects.link(p)
    p.parent = wheel_ob
    p.matrix_parent_inverse = Matrix.Identity(4)
    p.rotation_mode = 'QUATERNION'
    p[STEER_TAG] = list(up)
    p["em4_part_hinge"] = 1
    p.hide_select = True
    _steer(p, wheel_ob, bpy.context.scene.em4_parts_steer)
    return p


def _steer(pivot, wheel_ob, angle):
    up = Vector(list(pivot[STEER_TAG]))
    a = angle if wheel_ob.em4_part_game.steering else 0.0
    pivot.rotation_quaternion = Quaternion(up, a)


def steer_wheels(scene):
    """Turn every shown wheel that steers by Steering (preview)."""
    angle = scene.em4_parts_steer
    for p in scene.objects:
        if p.get(STEER_TAG) is not None and p.parent is not None:
            _steer(p, p.parent, angle)


def _steer_preview_update(self, context):
    steer_wheels(self)


def _hinge(door_ob, name, axis_game, space, col):
    """An empty under the door that turns about the door's axis by Doors
    Open x the door's angle (set by the slider), the door's model hangs from it."""
    B = _lin(space.to_blender)
    a = (B @ axis_game)
    a = a.normalized() if a.length > 1e-9 else Vector((0.0, 0.0, 1.0))
    h = bpy.data.objects.new(name + " Hinge", None)
    h.empty_display_type = 'SINGLE_ARROW'
    h.empty_display_size = door_ob.empty_display_size * 1.5
    col.objects.link(h)
    h.parent = door_ob
    h.matrix_parent_inverse = Matrix.Identity(4)
    h.matrix_basis = Matrix.Identity(4)
    # point the arrow (local Z) along the axis, turn about local Z
    h.rotation_mode = 'QUATERNION'
    h.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(a)
    swing = bpy.data.objects.new(name + " Swing", None)
    swing.empty_display_type = 'PLAIN_AXES'
    swing.empty_display_size = 0.001
    col.objects.link(swing)
    swing.parent = h
    swing.matrix_parent_inverse = Matrix.Identity(4)
    swing.rotation_mode = 'XYZ'
    swing["em4_swing"] = 1
    _swing(swing, door_ob, bpy.context.scene.em4_parts_door_open)
    # the model hangs in the door's axes: undo the hinge's own turn
    inner = bpy.data.objects.new(name + " Model", None)
    inner.empty_display_type = 'PLAIN_AXES'
    inner.empty_display_size = 0.001
    col.objects.link(inner)
    inner.parent = swing
    inner.matrix_parent_inverse = Matrix.Identity(4)
    inner.rotation_mode = 'QUATERNION'
    inner.rotation_quaternion = h.rotation_quaternion.inverted()
    for o in (h, swing, inner):
        o["em4_part_hinge"] = 1
        o.hide_select = True
    return inner


# ---------------------------------------------------------------------------
# Edits waiting for the export
# ---------------------------------------------------------------------------

def edits(scene):
    """{(group, index): {attr: [type, value]}} of the applied part edits the
    prototype file does not have yet ('Door.OpenAngle' for a door's angle)."""
    try:
        raw = json.loads(scene.get(EDITS_PROP, "") or "[]")
    except ValueError:
        raw = []
    out = {}
    for e in raw:
        try:
            idx = tuple(e["i"]) if isinstance(e["i"], list) else int(e["i"])
            out[(str(e["g"]), idx)] = {str(k): [int(t), v] for k, (t, v) in e["set"].items()}
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _save_edits(scene, d):
    raw = [{"g": g, "i": list(i) if isinstance(i, tuple) else i, "set": attrs}
           for (g, i), attrs in sorted(d.items(), key=lambda kv: str(kv[0]))]
    if raw:
        scene[EDITS_PROP] = json.dumps(raw)
    elif EDITS_PROP in scene:
        del scene[EDITS_PROP]


def ops(scene):
    """[{'op': 'add' / 'remove', 'g': group, ...}] - parts added or removed
    since the file was written, in the order they were made."""
    try:
        raw = json.loads(scene.get(OPS_PROP, "") or "[]")
    except ValueError:
        return []
    return [o for o in raw if isinstance(o, dict) and o.get("op") in ("add", "remove")
            and o.get("g") in CHILD_GROUPS]


def _save_ops(scene, lst):
    if lst:
        scene[OPS_PROP] = json.dumps(lst)
    elif OPS_PROP in scene:
        del scene[OPS_PROP]


def pending(scene):
    """Number of part changes the file does not have yet."""
    return len(edits(scene)) + len(ops(scene))


def clear_edits(scene):
    for key in (EDITS_PROP, OPS_PROP):
        if key in scene:
            del scene[key]


_NODE_HEADER = "mod:Prototypes/part.e4p"     # (a file needs a path; not used)


def _node_b64(node):
    """A node as text to keep in the scene: a one-node .e4p, base64."""
    data = e4pfile.dumps(_NODE_HEADER, [node])
    e4pfile.loads(data)                       # must read back
    return base64.b64encode(data).decode("ascii")


def _node_from_b64(text):
    _p, roots = e4pfile.loads(base64.b64decode(text))
    return roots[0]


def _key(node):
    """What tells a child apart from the others: its ID (unique in a
    prototype, and not changed by Apply Parts), else its file."""
    i = node.get("ID")
    if isinstance(i, int):
        return [node.name, "", i]
    return [node.name, str(node.get("Filename", "") or ""), -1]


def _as_mod_path(f):
    """'Objects/x.e4p' / 'Prototypes/Objects/x.e4p' -> 'mod:Prototypes/Objects/x.e4p'."""
    f = f.strip().strip('"').replace("\\", "/")
    if f.lower().startswith("mod:"):
        return f
    f = f.lstrip("/")
    if f.lower().startswith("prototypes/"):
        f = f[len("prototypes/"):]
    return "mod:Prototypes/" + f


def _target(proto, group, index):
    """The node an edit is for (None when the prototype has no such part)."""
    try:
        if group == "Geom":
            ph = proto.child("PhysicsObject")
            bodies = [b for b in ph.children if b.name == "RigidBody"]
            return [g for g in bodies[index[0]].children if g.name == "Geom"][index[1]]
        return proto.child(group).children[index]
    except (AttributeError, IndexError, TypeError):
        return None


def _set(node, key, typ, value):
    """Set an attribute of a part ('Door.X' / 'VehicleWheel.X': in its own
    node; a wheel without one gets it, a door without one is no door)."""
    if "." in key:
        sub, key = key.split(".", 1)
        child = node.child(sub)
        if child is None:
            if sub != "VehicleWheel":
                return False
            child = Node(sub)
            node.children.append(child)
        node = child
    node.set(key, typ, value)
    return True


def _group_node(proto, group, create=False):
    node = proto.child(group)
    if node is None and create:
        from .prototype import _place
        node = Node(group)
        _place(proto, node)
    return node


def _drop_empty(proto, group):
    """The editor writes Wheels / Doors / Superstructures only with parts."""
    node = proto.child(group)
    if node is not None and group != "Children" and not node.children:
        proto.children.remove(node)


def _child_ids(proto):
    """The IDs the prototype's parts have (not NO_ID, which many can share)."""
    return {c.get("ID") for g in CHILD_GROUPS if proto.child(g) is not None
            for c in proto.child(g).children
            if isinstance(c.get("ID"), int) and c.get("ID") != NO_ID}


def _apply_op(proto, op, notes, renumbered=None):
    """Put one added / removed part into a Prototype node. An added part
    whose ID the prototype has now (a part the game's editor added since)
    gets a new one, in op too (renumbered: {(group, old ID): new ID})."""
    group = op["g"]
    if op["op"] == "add":
        try:
            node = _node_from_b64(op["node"])
        except (KeyError, ValueError, e4pfile.E4PError):
            notes.append("an added %s could not be read - not written" % GROUP_LABEL[group])
            return False
        nid = node.get("ID")
        if isinstance(nid, int) and nid in _child_ids(proto):
            # each part needs its own ID (the game finds a door's object by it)
            new = next_child_id(proto)
            node.set("ID", TYPE_INT, new)
            op["node"] = _node_b64(node)
            if renumbered is not None:
                renumbered[(group, nid)] = new
            notes.append("the added %s's ID %d is used in the file now - it gets ID %d"
                         % (GROUP_LABEL[group].lower(), nid, new))
        _group_node(proto, group, create=True).children.append(node)
        return True
    node = proto.child(group)
    kids = node.children if node is not None else []
    want = op.get("key")
    i = op.get("i", -1)
    hit = None
    if isinstance(i, int) and 0 <= i < len(kids) and _key(kids[i]) == want:
        hit = i
    else:
        hit = next((j for j, c in enumerate(kids) if _key(c) == want), None)
    if hit is None:
        notes.append("removed %s (ID %s) is not in the file - nothing removed"
                     % (GROUP_LABEL[group], want[2] if want and want[2] >= 0 else want[1]))
        return False
    del kids[hit]
    _drop_empty(proto, group)
    return True


def _nth_key(kids, i):
    """(key, how many parts before kids[i] have the same key)."""
    k = _key(kids[i])
    return k, sum(1 for c in kids[:i] if _key(c) == k)


def _find_key(kids, key, nth):
    seen = 0
    for j, c in enumerate(kids):
        if _key(c) == key:
            if seen == nth:
                return j
            seen += 1
    return None


def _physics_shape(proto):
    ph = proto.child("PhysicsObject") if proto is not None else None
    if ph is None:
        return None
    return [sum(1 for g in b.children if g.name == "Geom") for b in ph.children
            if b.name == "RigidBody"]


def map_edits(scene, proto, kept_proto, renumbered=None):
    """The waiting part values by their place in proto: ({(group, index):
    attrs}, notes). They are kept by their place in the kept copy; in a
    file the game's editor changed since (parts added, removed or put in
    another order) the same part is found by its ID (else its file), so a
    change never lands on another part (2.9). A part the file no longer
    has, or physics shaped differently, drops the change (noted)."""
    out, notes = {}, []
    for (group, index), attrs in edits(scene).items():
        if kept_proto is None:
            out[(group, index)] = attrs
            continue
        if group == "Geom":
            if _physics_shape(kept_proto) == _physics_shape(proto):
                out[(group, index)] = attrs
            else:
                notes.append("physics shape %d.%d: the file's physics changed - its change "
                             "is not written" % (index[0] + 1, index[1] + 1))
            continue
        node = kept_proto.child(group)
        kids = node.children if node is not None else []
        if not isinstance(index, int) or not 0 <= index < len(kids):
            notes.append("%s %s: not in the kept prototype - its change is not written"
                         % (GROUP_LABEL.get(group, group), index))
            continue
        key, nth = _nth_key(kids, index)
        if renumbered and key[2] >= 0 and (group, key[2]) in renumbered:
            key = [key[0], key[1], renumbered[(group, key[2])]]
        there = proto.child(group)
        others = there.children if there is not None else []
        j = _find_key(others, key, nth)
        if j is None and key[2] < 0 and len(others) == len(kids):
            j = index           # no ID, its file changed here: the same place
        if j is None:
            notes.append("%s %d (%s) is not in the file any more - its change is not written"
                         % (GROUP_LABEL[group], index + 1,
                            "ID %d" % key[2] if key[2] >= 0 else os.path.basename(key[1])))
            continue
        out[(group, j)] = attrs
    return out, notes


def apply_to(scene, proto, structure=True):
    """Write the part changes into a Prototype node (the export calls this
    on the prototype it writes): the parts added / removed (structure, for
    the file on disk - the kept copy has them already), then the values,
    each on its own part also when the file changed (map_edits).
    Returns (parts changed, notes)."""
    n, notes = 0, []
    renumbered = {}
    if structure:
        for op in ops(scene):
            if _apply_op(proto, op, notes, renumbered):
                n += 1
    waiting, more = map_edits(scene, proto, _kept(scene)[2], renumbered)
    notes += more
    for (group, index), attrs in waiting.items():
        node = _target(proto, group, index)
        if node is None:
            notes.append("part %s %s not in this prototype - not written" % (group, index))
            continue
        for key, (typ, value) in attrs.items():
            _set(node, key, typ, value)
        n += 1
    return n, notes


def rebase(scene, kept_proto, proto):
    """Put this scene's waiting part changes on a prototype just read from
    its file (Update Prototype, 2.9): the parts added / removed, then the
    values, which keep waiting by their places in it. A removed part the
    file no longer has is done. Returns notes."""
    notes = []
    renumbered = {}
    kept_ops = []
    for op in ops(scene):
        if _apply_op(proto, op, notes, renumbered):
            kept_ops.append(op)
    waiting, more = map_edits(scene, proto, kept_proto, renumbered)
    notes += more
    for (group, index), attrs in waiting.items():
        node = _target(proto, group, index)
        if node is None:
            continue
        for key, (typ, value) in attrs.items():
            _set(node, key, typ, value)
    _save_ops(scene, kept_ops)
    _save_edits(scene, waiting)
    return notes


# ---------------------------------------------------------------------------
# Writing back
# ---------------------------------------------------------------------------

def geom_now(ob, space):
    """(game centre, full size along its own axes, turn R) of a geom object
    as it is now (moved, turned, scaled or edited), or None if mirrored."""
    G = _lin(space.to_game)
    B = _lin(space.to_blender)
    W = ob.matrix_world
    T = G @ W.to_3x3() @ B               # own axes -> model axes, with the scale
    if T.determinant() <= 1e-12:
        return None
    scale = [T.col[j].length for j in range(3)]
    R = Matrix([[T[i][j] / scale[j] for j in range(3)] for i in range(3)])
    R = R.to_quaternion().to_matrix()     # straighten small skews
    pts = [G @ v.co for v in ob.data.vertices]
    lo = [min(p[j] for p in pts) for j in range(3)]
    hi = [max(p[j] for p in pts) for j in range(3)]
    size = Vector([(hi[j] - lo[j]) * scale[j] for j in range(3)])
    mid = Vector([(hi[j] + lo[j]) / 2.0 * scale[j] for j in range(3)])
    centre = Vector(space.to_game(W.translation)) + R @ mid
    return centre, size, R


def _geom_sizes(cls, size):
    """[(attr, value)] of a geom of this class and own size."""
    if cls == 1:
        return [(k, max(v, 0.1)) for k, v in zip(("width", "height", "length"), size)]
    if cls == 2:
        return [("radius", max(sum(size) / 6.0, 0.05))]
    r = max((size[0] + size[1]) / 4.0, 0.05)
    length = size[2] - (2.0 * r if cls == 4 else 0.0)
    return [("radius", r), ("length", max(length, 0.0 if cls == 4 else 0.1))]


def _apply_geom(ob, space, ph, bodies, put, notes, tol):
    from .prototype import euler_from
    try:
        bi, gi = [int(x) for x in ob[PART_INDEX]]
        body = bodies[bi]
        geom = [g for g in body.children if g.name == "Geom"][gi]
    except (IndexError, ValueError, TypeError, KeyError):
        notes.append("%s: no longer in the prototype" % ob.name)
        return False
    if ob.type != 'MESH' or not ob.data.vertices:
        return False
    was = list(ob.get(PART_WAS, []))
    if len(was) != GEOM_WAS_LEN:
        notes.append("%s was shown by an older version - Rebuild the parts, then edit it"
                     % ob.name)
        return False
    now = geom_now(ob, space)
    if now is None:
        notes.append("%s is mirrored (negative scale) - not written" % ob.name)
        return False
    centre, size, R = now
    moved = any(abs(a - b) > tol for a, b in zip(centre, was[0:3]))
    sized = any(abs(a - b) > tol for a, b in zip(size, was[3:6]))
    turned = any(abs(a - b) > 1e-3 for a, b in zip(_flat(R), was[6:15]))
    if not (moved or sized or turned):
        return False
    gk = (bi, gi)
    mt = _vec(ph, "modelTransX", "modelTransY", "modelTransZ")
    local = centre - mt - _vec(body, "x", "y", "z")
    for k, v in zip(("x", "y", "z"), local):
        put(geom, "Geom", gk, k, TYPE_FLOAT, round(v, 3))
    cls = int(geom.get("class", 1) or 1)
    if sized:
        for k, v in _geom_sizes(cls, size):
            put(geom, "Geom", gk, k, TYPE_FLOAT, round(v, 3))
    if turned:
        if geom.get("R0") is not None:
            for i, v in enumerate(_flat(R)):
                put(geom, "Geom", gk, "R%d" % i, TYPE_FLOAT, round(v, 6))
        else:
            for k, v in zip(("Yaw", "Pitch", "Roll"), euler_from(R)):
                put(geom, "Geom", gk, k, TYPE_FLOAT, round(v, 6))
    ob[PART_WAS] = list(centre) + list(size) + _flat(R)
    return True


def apply_parts(context, tol=0.01):
    """Write the parts that changed into the kept prototype. Returns
    (number written, notes)."""
    scene = context.scene
    path, roots, proto = _kept(scene)
    if proto is None:
        return 0, ["No prototype kept in this scene"]
    space = gamedata.GameSpace.from_scene(scene)
    notes = []
    done = 0
    waiting = edits(scene)

    def put(node, group, index, key, typ, value):
        _set(node, key, typ, value)
        waiting.setdefault((group, index), {})[key] = [typ, value]

    ph = proto.child("PhysicsObject")
    bodies = [b for b in ph.children if b.name == "RigidBody"] if ph is not None else []
    for ob in part_objects(scene):
        group = ob[PART_TAG]
        if group == "Geom":
            if _apply_geom(ob, space, ph, bodies, put, notes, tol):
                done += 1
            continue
        node = proto.child(group)
        ci = int(ob[PART_INDEX])
        try:
            c = node.children[ci]
        except (AttributeError, IndexError, ValueError, TypeError):
            notes.append("%s: no longer in the prototype" % ob.name)
            continue
        was = list(ob.get(PART_WAS, []))
        pos, R = child_values(space, ob.matrix_world)
        now = list(pos) + _flat(R)
        moved = len(was) != 12 or any(abs(a - b) > tol for a, b in zip(now[:3], was[:3]))
        turned = len(was) != 12 or any(abs(a - b) > 1e-3 for a, b in zip(now[3:], was[3:]))
        door = c.child("Door")
        angle_changed = group == "Doors" and door is not None and DOOR_ANGLE in ob and \
            abs(float(ob[DOOR_ANGLE]) - float(ob.get("em4_door_angle_was", ob[DOOR_ANGLE]))) > 1e-4
        new_file = str(ob.get(PART_FILE, "") or "")
        file_changed = c.get("Filename") is not None and PART_FILE in ob and \
            new_file != str(c.get("Filename", "") or "")
        if moved or turned:
            put(c, group, ci, "PosX", TYPE_FLOAT, round(pos.x, 3))
            put(c, group, ci, "PosY", TYPE_FLOAT, round(pos.y, 3))
            put(c, group, ci, "PosZ", TYPE_FLOAT, round(pos.z, 3))
            if c.get("Rotation") is not None:
                put(c, group, ci, "Rotation", TYPE_STRING, rotation_text(R))
            elif turned:
                notes.append("%s has no turn in the file (a %s) - only its place is written"
                             % (ob.name, c.name))
            ob[PART_WAS] = now
        if angle_changed:
            put(c, group, ci, "Door.OpenAngle", TYPE_FLOAT, round(float(ob[DOOR_ANGLE]), 3))
            ob["em4_door_angle_was"] = float(ob[DOOR_ANGLE])
        if file_changed:
            put(c, group, ci, "Filename", TYPE_STRING, new_file)
        # (None: shown by 2.4 or older - the panel asks for a Rebuild first)
        settings = (changed_fields(ob) if c.name == "Child" else None) or []
        for key, typ, value in settings:
            put(c, group, ci, key, typ, value)
        if settings:
            ob[PART_FIELDS] = json.dumps(fields_now(ob))
        if moved or turned or angle_changed or file_changed or settings:
            done += 1
    if done:
        _store_kept(scene, path, roots)
        _save_edits(scene, waiting)
    return done, notes


# ---------------------------------------------------------------------------
# Adding and removing children
# ---------------------------------------------------------------------------

NO_ID = 0xFFFFFFFF      # a part without an ID: 255 of the 63,076 parts of the game and mods


def next_child_id(proto):
    """An ID no child, door, wheel or superstructure of the prototype has
    (2.9: NO_ID left out - one more than it is 2^32, which the file stores
    as 0)."""
    ids = _child_ids(proto)
    return (max(ids) + 1) if ids else 1


def new_child_node(group, filename, pos, child_id):
    """A child node as the editor writes one (the values most stock ones have)."""
    c = Node("Child", attrs=[
        ["Type", TYPE_INT, GROUP_TYPE[group]], ["ID", TYPE_INT, child_id],
        ["Name", TYPE_STRING, ""], ["Filename", TYPE_STRING, filename],
        ["PosX", TYPE_FLOAT, round(pos[0], 3)], ["PosY", TYPE_FLOAT, round(pos[1], 3)],
        ["PosZ", TYPE_FLOAT, round(pos[2], 3)], ["Rotation", TYPE_STRING, IDENTITY_TEXT],
        ["Instantiate", TYPE_INT, 0], ["BurnStatus", TYPE_INT, 7]])
    if group == "Wheels":
        c.children.append(Node("VehicleWheel", attrs=[["Steering", TYPE_INT, 0]]))
    elif group == "Doors":
        c.children.append(Node("Door", attrs=[
            ["AxisX", TYPE_FLOAT, 0.0], ["AxisY", TYPE_FLOAT, 0.0], ["AxisZ", TYPE_FLOAT, 1.0],
            ["OpenAngle", TYPE_FLOAT, 90.0], ["Type", TYPE_INT, 0], ["ActionType", TYPE_INT, 2],
            ["OpenSound", TYPE_STRING, ""], ["CloseSound", TYPE_STRING, ""],
            ["GroupId", TYPE_INT, 0], ["Entrance", TYPE_INT, 0]]))
    elif group == "Superstructures":
        c.children.append(Node("VehicleSuperstructure"))
    return c


def _add_node(context, group, node):
    """Append a child node to the kept prototype, note it for the export and
    show it. Returns (the new part object, notes)."""
    scene = context.scene
    path, roots, proto = _kept(scene)
    _group_node(proto, group, create=True).children.append(node)
    _store_kept(scene, path, roots)
    lst = ops(scene)
    lst.append({"op": "add", "g": group, "node": _node_b64(node)})
    _save_ops(scene, lst)
    notes = []
    flags = list(scene.get(FLAGS_PROP, [1, 1, 1]))
    space = gamedata.GameSpace.from_scene(scene)
    cache = _model_cache(bool(flags[2]) if len(flags) > 2 else True, scene)
    if cache["why"]:
        notes.append(cache["why"])
    ob = _child_object(context, space, _collection(context), group,
                       len(proto.child(group).children) - 1, node, cache, notes)
    if group == "Doors":
        swing_doors(scene)
    return ob, notes


def copy_part(context, ob, side='MIRROR'):
    """A copy of a shown child / door / wheel / superstructure (with a new
    ID), on the other side of the model or in the same place."""
    import copy as _copy
    apply_parts(context)             # its place as it is now, and the others'
    scene = context.scene
    _path, _roots, proto = _kept(scene)
    group = ob[PART_TAG]
    src = _target(proto, group, int(ob[PART_INDEX]))
    if src is None:
        raise RuntimeError("%s is no longer in the prototype" % ob.name)
    node = _copy.deepcopy(src)
    if node.get("ID") is not None:
        node.set("ID", TYPE_INT, next_child_id(proto))
    notes = []
    if side == 'MIRROR' and node.get("PosY") is not None:
        node.set_float("PosY", round(-float(node.get("PosY") or 0.0), 3))
        if node.get("Rotation") is not None:
            node.set_str("Rotation", rotation_text(mirrored_rotation(rotation_rows(node.get("Rotation")))))
        if group == "Doors":
            notes.append("a door's model is made for one side - set the other side's file "
                         "(Set File) and check the swing with Doors Open")
    new, more = _add_node(context, group, node)
    return new, notes + more


def add_part(context, group, filename):
    """A new child / door / wheel / superstructure at the 3D cursor."""
    apply_parts(context)
    scene = context.scene
    _path, _roots, proto = _kept(scene)
    space = gamedata.GameSpace.from_scene(scene)
    pos = Vector(space.to_game(scene.cursor.location))
    node = new_child_node(group, filename, pos, next_child_id(proto))
    return _add_node(context, group, node)


def remove_part_objects(context, obs):
    """Remove these children / doors / wheels / superstructures from the
    kept prototype (and their objects). Returns (number removed, notes)."""
    apply_parts(context)
    scene = context.scene
    path, roots, proto = _kept(scene)
    lst = ops(scene)
    waiting = edits(scene)
    notes = []
    gone = 0
    by_group = {}
    for ob in obs:
        if ob.get(PART_TAG) in CHILD_GROUPS:
            by_group.setdefault(ob[PART_TAG], []).append(ob)
    for group, group_obs in by_group.items():
        for ob in sorted(group_obs, key=lambda o: -int(o[PART_INDEX])):
            i = int(ob[PART_INDEX])
            node = _target(proto, group, i)
            if node is None:
                notes.append("%s: no longer in the prototype" % ob.name)
                continue
            lst.append({"op": "remove", "g": group, "i": i, "key": _key(node)})
            del proto.child(group).children[i]
            # the waiting values of the parts after it move up one place
            moved = {}
            for (g, idx), attrs in waiting.items():
                if g != group:
                    moved[(g, idx)] = attrs
                elif idx < i:
                    moved[(g, idx)] = attrs
                elif idx > i:
                    moved[(g, idx - 1)] = attrs
            waiting = moved
            for other in part_objects(scene):
                if other.get(PART_TAG) == group and int(other[PART_INDEX]) > i:
                    other[PART_INDEX] = int(other[PART_INDEX]) - 1
            _remove_objects([d for d in ob.children_recursive] + [ob])
            gone += 1
        _drop_empty(proto, group)
    if gone:
        _store_kept(scene, path, roots)
        _save_ops(scene, lst)
        _save_edits(scene, waiting)
    return gone, notes


# ---------------------------------------------------------------------------
# Edit Parts: only the parts can be picked and moved
# ---------------------------------------------------------------------------

EDIT_CHOICES = (
    ('ALL', "All Parts", "Children, doors, wheels, superstructures and physics shapes"),
    ('Children', "Children", "Only the children"),
    ('Doors', "Doors", "Only the doors"),
    ('Wheels', "Wheels", "Only the wheels"),
    ('Superstructures', "Superstructures", "Only the superstructures"),
    ('Geom', "Physics", "Only the physics shapes"))
EDIT_LABEL = {k: n for k, n, _d in EDIT_CHOICES}


def editing(scene):
    """'ALL' / a group while Edit Parts is on, else ''."""
    return str(scene.get(EDITING_PROP, "") or "")


def _editable(ob, only):
    g = ob.get(PART_TAG)
    return g is not None and (only == 'ALL' or g == only)


def edit_lock(context, only):
    """Make every object of the scene but the chosen parts unpickable (each
    marked, so Done / Cancel unlocks exactly those). Returns the number of
    parts that can be edited."""
    scene = context.scene
    n = 0
    for ob in scene.objects:
        if _editable(ob, only):
            if ob.get(EDIT_LOCK):            # locked by an edit of other parts
                ob.hide_select = False
                del ob[EDIT_LOCK]
            n += 1
            continue
        if ob.library is not None or ob.hide_select or PART_MODEL in ob or ob.get("em4_part_hinge"):
            continue                          # can't be picked anyway / not ours to change
        ob.hide_select = True
        ob[EDIT_LOCK] = 1
        try:
            ob.select_set(False)
        except RuntimeError:                  # not in the view layer
            pass
    scene[EDITING_PROP] = only
    return n


def edit_unlock(scene):
    """Edit Parts off: everything it locked can be picked again."""
    n = 0
    for ob in bpy.data.objects:
        if ob.get(EDIT_LOCK):
            if ob.library is None:
                ob.hide_select = False
            del ob[EDIT_LOCK]
            n += 1
    if EDITING_PROP in scene:
        del scene[EDITING_PROP]
    return n


# ---------------------------------------------------------------------------
# What the game and the editor need of the parts (Check Prototype)
# ---------------------------------------------------------------------------

def part_checks(proto, house):
    """[(level, text)] about the prototype's children, doors and wheels."""
    out = []
    ids = {}
    for g in CHILD_GROUPS:
        node = proto.child(g)
        for i, c in enumerate(node.children if node is not None else []):
            cid = c.get("ID")
            if isinstance(cid, int) and cid != 0xFFFFFFFF:
                ids.setdefault(cid, []).append("%s %d" % (GROUP_LABEL[g], i + 1))
    for cid, who in sorted(ids.items()):
        if len(who) > 1:
            out.append(('WARN', "ID %d is used by %s - the game finds a door's object by its ID, "
                                "so each part needs its own" % (cid, ", ".join(who))))
    doors = proto.child("Doors")
    for i, c in enumerate(doors.children if doors is not None else []):
        d = c.child("Door")
        label = "Door %d" % (i + 1)
        if d is None:
            out.append(('WARN', "%s has no Door settings (axis, angle, use) - the editor writes "
                                "them for every door" % label))
            continue
        act = _clamp_int(d.get("ActionType", 0))
        typ = _clamp_int(d.get("Type", 0))
        if typ not in (0, 1):
            out.append(('WARN', "%s: Type %d - the game knows 0 (revolving) and 1 (sliding)"
                        % (label, typ)))
        if house and act in (1, 2, 3):
            out.append(('WARN', "%s: Action Type %d is a vehicle door's - the house editor "
                                "offers Closed, Open, Locked and Always Open" % (label, act)))
        elif not house and act in (16, 17, 18):
            out.append(('WARN', "%s: Action Type %d is a house door's - the vehicle editor "
                                "offers None, Equipment, Person and Special" % (label, act)))
        elif act not in (0, 1, 2, 3, 16, 17, 18):
            out.append(('WARN', "%s: Action Type %d is none the editor offers" % (label, act)))
        ax = [float(d.get(k, dv) or 0.0) for k, dv in (("AxisX", 0.0), ("AxisY", 0.0), ("AxisZ", 1.0))]
        if door_axis_key(ax) == 'OTHER':
            out.append(('INFO', "%s turns about %.2f %.2f %.2f - the editor offers only X, Y "
                                "and Z and shows it as Z" % (label, ax[0], ax[1], ax[2])))
    wheels = proto.child("Wheels")
    if wheels is not None and wheels.children:
        steer = 0
        for c in wheels.children:
            w = c.child("VehicleWheel")
            steer += 1 if w is not None and _clamp_int(w.get("Steering", 0)) else 0
        if not steer:
            out.append(('INFO', "No wheel steers (Steers on the front wheels; a forklift or a "
                                "trailer may have none)"))
    return out


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _has_kept(context):
    return bool(context.scene.em4_lights.proto_data)


def _child_part(ob):
    return ob is not None and ob.get(PART_TAG) in CHILD_GROUPS


def _file_search(context, text):
    from .prototype import search_templates
    return ["mod:Prototypes/" + rel for rel in search_templates(context.scene, text, 200)]


class EM4_OT_parts_build(bpy.types.Operator):
    """Show the kept prototype's physics geoms, children, doors, wheels and superstructures as objects: move, turn and size them, swing the doors open, then Apply Parts"""
    bl_idname = "em4.parts_build"
    bl_label = "Show Parts"
    bl_options = {'REGISTER', 'UNDO'}

    physics: BoolProperty(name="Physics Geoms", default=True)
    children: BoolProperty(name="Children, Doors, Wheels", default=True)
    models: BoolProperty(name="Load Their Models", default=True,
                         description="Import each child's v3o model (needs the v3o import "
                                     "add-on); wheels share one model")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _has_kept(context)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        n, notes = build_parts(context, self.physics, self.children, self.models)
        if not n:
            self.report({'WARNING'}, "; ".join(notes) or "The prototype has no parts")
            return {'CANCELLED'}
        _hide_seen.clear()
        b = context.scene.em4_bench
        if self.children and not b.show_children:
            b.show_children = True      # the eye shows them: one click hides them again
        if self.physics and not b.show_physics:
            b.show_physics = True
        p = getattr(context.scene, "em4_preview", None)
        if p is not None and p.screenshot:
            set_screenshot_parts(context.scene, True)
        msg = "%d parts in '%s'" % (n, PARTS_COLLECTION)
        if notes:
            msg += " - " + "; ".join(notes[:3])
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_parts_apply(bpy.types.Operator):
    """Write the parts you moved, turned or sized (and changed door angles and files) into the kept prototype. The next export with Keep Prototype writes them to the file"""
    bl_idname = "em4.parts_apply"
    bl_label = "Apply Parts"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _has_kept(context) and bool(part_objects(context.scene))

    def execute(self, context):
        n, notes = apply_parts(context)
        msg = ("%d part%s applied - the next export writes them into the prototype"
               % (n, "" if n == 1 else "s")) if n else "Nothing changed"
        if notes:
            msg += "; " + "; ".join(notes[:3])
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_parts_copy(bpy.types.Operator):
    """Copy the active child, door, wheel or superstructure (a new ID) - to the other side of the model, or in the same place"""
    bl_idname = "em4.parts_copy"
    bl_label = "Copy Part"
    bl_options = {'REGISTER', 'UNDO'}

    side: EnumProperty(
        name="Place",
        items=[('MIRROR', "Other Side", "Mirrored across the model's middle (left <-> right), "
                                        "turned as stock right / left parts are"),
               ('SAME', "Same Place", "Exactly where the part is (move it after)")],
        default='MIRROR')

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _has_kept(context) and _child_part(context.active_object)

    def execute(self, context):
        src = context.active_object
        try:
            new, notes = copy_part(context, src, self.side)
        except RuntimeError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        for o in context.selected_objects:
            o.select_set(False)
        new.select_set(True)
        context.view_layer.objects.active = new
        msg = "%s added - the next export writes it" % new.name
        if notes:
            msg += "; " + "; ".join(notes[:2])
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_parts_add(bpy.types.Operator):
    """Add a child, door, wheel or superstructure at the 3D cursor"""
    bl_idname = "em4.parts_add"
    bl_label = "Add Part"
    bl_options = {'REGISTER', 'UNDO'}

    group: EnumProperty(
        name="Add",
        items=[('Children', "Child", "A child prototype (lamp, siren, sign...)"),
               ('Wheels', "Wheel", "A vehicle wheel"),
               ('Doors', "Door", "A door that opens (Open Angle 90 about its up axis)"),
               ('Superstructures', "Superstructure", "A turning part (ladder, cannon...)")],
        default='Children')
    filename: StringProperty(
        name="File",
        description="The part's prototype: type to search the mod's and the game's, "
                    "e.g. 'wheel'",
        default="",
        search=lambda self, context, text: _file_search(context, text),
        search_options={'SUGGESTION'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _has_kept(context)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        col = self.layout.column()
        col.use_property_split = True
        col.prop(self, "group")
        col.prop(self, "filename", icon='VIEWZOOM')
        from .prototype import resolve_game_path
        if not self.filename.strip():
            alert_label(col, "Pick the part's prototype")
        elif not resolve_game_path(_as_mod_path(self.filename), context.scene):
            alert_label(col, "Not found in the mod or the game")
        col.label(text="Placed at the 3D cursor", icon='PIVOT_CURSOR')

    def execute(self, context):
        from .prototype import resolve_game_path
        if not self.filename.strip():
            self.report({'ERROR'}, "Pick the part's prototype (File)")
            return {'CANCELLED'}
        f = _as_mod_path(self.filename)
        if not resolve_game_path(f, context.scene):
            self.report({'WARNING'}, "%s is not in the mod or the game (yet)" % f)
        new, notes = add_part(context, self.group, f)
        for o in context.selected_objects:
            o.select_set(False)
        new.select_set(True)
        context.view_layer.objects.active = new
        msg = "%s added - the next export writes it" % new.name
        if notes:
            msg += "; " + "; ".join(notes[:2])
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_parts_delete(bpy.types.Operator):
    """Remove the selected children, doors, wheels and superstructures from the prototype (the next export writes it; Undo brings them back)"""
    bl_idname = "em4.parts_delete"
    bl_label = "Remove Part"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _has_kept(context) and \
            any(_child_part(o) for o in context.selected_objects)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        obs = [o for o in context.selected_objects if _child_part(o)]
        n, notes = remove_part_objects(context, obs)
        msg = "%d part%s removed - the next export writes it" % (n, "" if n == 1 else "s")
        if notes:
            msg += "; " + "; ".join(notes[:2])
        self.report({'INFO'}, msg)
        return {'FINISHED'} if n else {'CANCELLED'}


class EM4_OT_parts_set_file(bpy.types.Operator):
    """Pick another prototype file for the active child, door, wheel or superstructure (Apply Parts writes it)"""
    bl_idname = "em4.parts_set_file"
    bl_label = "Set File"
    bl_options = {'REGISTER', 'UNDO'}

    filename: StringProperty(
        name="File",
        description="Type to search the mod's and the game's prototypes",
        default="",
        search=lambda self, context, text: _file_search(context, text),
        search_options={'SUGGESTION'})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return _has_kept(context) and _child_part(ob) and PART_FILE in ob

    def invoke(self, context, event):
        self.filename = str(context.active_object.get(PART_FILE, "") or "")
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        from .prototype import resolve_game_path
        col = self.layout.column()
        col.prop(self, "filename", icon='VIEWZOOM')
        if self.filename.strip() and not resolve_game_path(_as_mod_path(self.filename),
                                                           context.scene):
            alert_label(col, "Not found in the mod or the game")

    def execute(self, context):
        if not self.filename.strip():
            self.report({'ERROR'}, "Pick a prototype file")
            return {'CANCELLED'}
        f = _as_mod_path(self.filename)
        context.active_object[PART_FILE] = f
        self.report({'INFO'}, "File %s - Apply Parts writes it (Rebuild shows its model)" % f)
        return {'FINISHED'}


class EM4_OT_parts_swing(bpy.types.Operator):
    """Turn the doors to their Open Angle again (after changing one)"""
    bl_idname = "em4.parts_swing"
    bl_label = "Update Door Swing"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        swing_doors(context.scene)
        return {'FINISHED'}


class EM4_OT_parts_remove(bpy.types.Operator):
    """Remove the part objects Show Parts made (the prototype is not changed - Apply Parts first to keep edits)"""
    bl_idname = "em4.parts_remove"
    bl_label = "Hide Parts"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(part_objects(context.scene))

    def execute(self, context):
        edit_unlock(context.scene)
        n = remove_parts(context)
        self.report({'INFO'}, "%d part objects removed" % n)
        return {'FINISHED'}


class EM4_OT_parts_edit(bpy.types.Operator):
    """Edit the parts on their own: everything else can't be picked, so only the parts move (G) and turn (R). Apply writes them into the prototype, Cancel puts them back"""
    bl_idname = "em4.parts_edit"
    bl_label = "Edit Parts"
    bl_options = {'REGISTER', 'UNDO'}

    only: EnumProperty(name="Edit", items=EDIT_CHOICES, default='ALL',
                       description="Which parts can be picked while editing")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _has_kept(context)

    def execute(self, context):
        scene = context.scene
        if not part_objects(scene):
            flags = list(scene.get(FLAGS_PROP, [1, 1, 1]))
            flags = (flags + [1, 1, 1])[:3]
            build_parts(context, bool(flags[0]), bool(flags[1]), bool(flags[2]))
        n = edit_lock(context, self.only)
        if not n:
            edit_unlock(scene)
            self.report({'WARNING'}, "No %s shown to edit" % EDIT_LABEL[self.only].lower()
                        if self.only != 'ALL' else "The prototype has no parts to edit")
            return {'CANCELLED'}
        ob = context.view_layer.objects.active
        if ob is None or not _editable(ob, self.only):
            first = next((o for o in sorted(scene.objects, key=lambda o: o.name)
                          if _editable(o, self.only) and o.visible_get()), None)
            if first is not None:
                for o in context.selected_objects:
                    o.select_set(False)
                first.select_set(True)
                context.view_layer.objects.active = first
        self.report({'INFO'}, "Editing %d %s: only they can be picked (G move, R turn) - Apply "
                              "when done" % (n, "parts" if self.only == 'ALL'
                                             else EDIT_LABEL[self.only].lower()))
        return {'FINISHED'}


class EM4_OT_parts_edit_done(bpy.types.Operator):
    """Finish Edit Parts: Apply writes the moved, turned and changed parts into the kept prototype (the next export writes the file); Cancel puts every part back as the prototype has it. Everything can be picked again"""
    bl_idname = "em4.parts_edit_done"
    bl_label = "Finish Editing Parts"
    bl_options = {'REGISTER', 'UNDO'}

    apply: BoolProperty(name="Apply", default=True,
                        description="Write the changes (off: put the parts back)")

    @classmethod
    def poll(cls, context):
        return bool(editing(context.scene))

    def execute(self, context):
        scene = context.scene
        msg = ""
        if self.apply and _has_kept(context):
            n, notes = apply_parts(context)
            msg = ("%d part%s applied - the next export writes them" % (n, "" if n == 1 else "s")
                   if n else "Nothing changed")
            if notes:
                msg += "; " + "; ".join(notes[:2])
        elif _has_kept(context):
            flags = (list(scene.get(FLAGS_PROP, [1, 1, 1])) + [1, 1, 1])[:3]
            edit_unlock(scene)
            build_parts(context, bool(flags[0]), bool(flags[1]), bool(flags[2]))
            msg = "Parts put back as the prototype has them"
        edit_unlock(scene)
        self.report({'INFO'}, msg or "Editing parts finished")
        return {'FINISHED'}


def draw_parts(layout, context):
    """'Prototype Parts' section of the Game & Mod panel."""
    scene = context.scene
    if not scene.em4_lights.proto_data:
        return
    obs = part_objects(scene)
    h, body = layout.panel("EM4_files_parts", default_closed=not obs)
    h.label(text="Prototype Parts" + (" (%d shown)" % len(obs) if obs else ""), icon='MOD_PHYSICS')
    if not body:
        return
    edit = editing(scene)
    if edit:
        # like the radiation plane: edit, then Apply or Cancel
        col = body.column(align=True)
        col.label(text="Editing %s: only they can be picked" % (
            "the parts" if edit == 'ALL' else EDIT_LABEL.get(edit, edit).lower()), icon='RESTRICT_SELECT_OFF')
        row = col.row(align=True)
        row.operator("em4.parts_edit_done", text="Apply", icon='CHECKMARK').apply = True
        row.operator("em4.parts_edit_done", text="Cancel", icon='CANCEL').apply = False
    else:
        row = body.row(align=True)
        row.operator("em4.parts_build", text="Show Parts..." if not obs else "Rebuild...",
                     icon='HIDE_OFF')
        sub = row.row(align=True)
        sub.enabled = bool(obs)
        sub.operator("em4.parts_apply", icon='CHECKMARK')
        sub.operator("em4.parts_remove", text="", icon='X')
        row = body.row(align=True)
        row.operator("em4.parts_edit", text="Edit Parts", icon='RESTRICT_SELECT_OFF').only = 'ALL'
        row.operator_menu_enum("em4.parts_edit", "only", text="", icon='DOWNARROW_HLT')
    if obs:
        b = scene.em4_bench
        row = body.row(align=True)
        row.prop(b, "show_children", text="Children", toggle=True,
                 icon='HIDE_OFF' if b.show_children else 'HIDE_ON')
        row.prop(b, "show_physics", text="Physics", toggle=True,
                 icon='HIDE_OFF' if b.show_physics else 'HIDE_ON')
        row = body.row(align=True)
        row.operator("em4.parts_add", text="Add Part...", icon='ADD')
        row.operator("em4.parts_copy", text="Copy", icon='DUPLICATE')
        row.operator("em4.parts_delete", text="", icon='TRASH')
    if not edit:
        # 3.0: a mesh of the model becomes a part of its own
        row = body.row(align=True)
        row.operator("em4.make_part", text="Make Part Prototype...", icon='MOD_BUILD')
        from .vehicle import source_meshes
        if source_meshes(scene):
            row.operator("em4.show_part_meshes", text="", icon='HIDE_OFF')
    if obs:
        if any(o.get(PART_TAG) == "Doors" for o in obs):
            row = body.row(align=True)
            row.prop(scene, "em4_parts_door_open", slider=True)
            row.prop(scene, "em4_parts_door_action", text="")
        if any(o.get(PART_TAG) == "Wheels" for o in obs):
            body.prop(scene, "em4_parts_steer", slider=True)
        ob = context.active_object
        if _child_part(ob):
            draw_part_settings(body.box(), context, ob)
        elif ob is not None and ob.get(PART_TAG) == "Geom":
            body.label(text="%s: move, turn, scale (in its own axes)" %
                       GEOM_CLASSES.get(int(ob.get("em4_geom_class", 1)), "Geom"), icon='INFO')
        if not edit:
            body.label(text="Move / turn / scale the parts, then Apply", icon='INFO')
    n = pending(scene)
    if n:
        body.label(text="%d part change%s wait for the next export" % (n, "" if n == 1 else "s"),
                   icon='EXPORT')


def draw_part_settings(box, context, ob):
    """The active child / door / wheel / superstructure's game settings."""
    group = ob[PART_TAG]
    row = box.row(align=True)
    row.label(text=ob.name, icon=GROUP_ICON.get(group, 'OBJECT_DATA'))
    if PART_FILE in ob:
        row = box.row(align=True)
        row.label(text=os.path.basename(str(ob[PART_FILE])) or "(no file)", icon='FILE')
        row.operator("em4.parts_set_file", text="", icon='FILEBROWSER')
    if group == "Doors" and DOOR_ANGLE in ob:
        row = box.row(align=True)
        row.prop(ob, '["%s"]' % DOOR_ANGLE, text="Open Angle")
        row.operator("em4.parts_swing", text="", icon='FILE_REFRESH')
    if ob.get(PART_KIND, "Child") != "Child":
        box.label(text="A %s: only its place is edited here" % ob.get(PART_KIND), icon='INFO')
        return
    if PART_FIELDS not in ob:
        alert_label(box, "Shown by an older version: Rebuild to edit its settings")
        return
    p = ob.em4_part_game
    col = box.column()
    col.use_property_split = True
    col.use_property_decorate = False
    col.prop(p, "child_name")
    if group == "Superstructures":
        name = p.child_name.strip()
        if name in SUPER_NAME_TEXT:
            col.label(text=SUPER_NAME_TEXT[name], icon='CHECKMARK')
        elif name:
            col.label(text="Not a name the game looks for", icon='INFO')
        else:
            col.label(text="The game finds superstructures by name", icon='INFO')
    elif group == "Wheels":
        col.prop(p, "steering")
    elif group == "Doors" and ob.get("em4_door_node"):
        col.prop(p, "axis")
        if p.door_type_value not in (0, 1):
            alert_label(col, "Type %d: the game knows Revolving and Sliding" % p.door_type_value)
        col.prop(p, "door_type")
        if p.door_type_value == 1:
            col.label(text="Plays the door model's own animation", icon='INFO')
        house = is_house(context.scene)
        if house:
            if p.action not in [it[3] for it in HOUSE_STATES]:
                alert_label(col, "Action Type %d: not a house door state" % p.action)
            col.prop(p, "house_state")
            col.prop(p, "entrance")
        else:
            if p.action not in [it[3] for it in VEHICLE_ACTIONS]:
                alert_label(col, "Action Type %d: not a vehicle door use" % p.action)
            col.prop(p, "vehicle_action")
        col.prop(p, "group")
        col.prop(p, "open_sound")
        col.prop(p, "close_sound")
    elif group == "Children":
        col.prop(p, "instantiate")
        row = col.row(heading="Shown", align=True)
        row.prop(p, "burn_intact", toggle=True)
        row.prop(p, "burn_half", toggle=True)
        row.prop(p, "burn_full", toggle=True)
        if not (p.burn_intact or p.burn_half or p.burn_full):
            col.label(text="None ticked: the game shows it always", icon='INFO')
    pid = ob.get("em4_part_id")
    if pid is not None:
        box.label(text="ID %d" % int(pid))
    box.label(text="Apply Parts writes the changes", icon='INFO')


classes = (EM4_OT_parts_build, EM4_OT_parts_apply, EM4_OT_parts_copy, EM4_OT_parts_add,
           EM4_OT_parts_delete, EM4_OT_parts_set_file, EM4_OT_parts_swing, EM4_OT_parts_remove,
           EM4_OT_parts_edit, EM4_OT_parts_edit_done)


def register():
    bpy.utils.register_class(EM4PartSettings)
    bpy.types.Object.em4_part_game = PointerProperty(type=EM4PartSettings)
    bpy.types.Scene.em4_parts_door_open = FloatProperty(
        name="Doors Open", default=0.0, min=0.0, max=1.0, subtype='FACTOR',
        description="Swing the doors shown by Show Parts open (preview only)",
        update=_door_open_update)
    bpy.types.Scene.em4_parts_door_action = EnumProperty(
        name="Doors For", items=DOOR_PREVIEW, default='ALL', update=_door_open_update,
        description="Which doors Doors Open swings: all, or those the game opens for an "
                    "action (preview only)")
    bpy.types.Scene.em4_parts_steer = FloatProperty(
        name="Steering", default=0.0, min=-math.radians(45.0), max=math.radians(45.0),
        subtype='ANGLE', update=_steer_preview_update,
        description="Turn the wheels that steer (preview only)")
    for c in classes:
        bpy.utils.register_class(c)
    if sync_part_visibility not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(sync_part_visibility)


def unregister():
    if sync_part_visibility in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(sync_part_visibility)
    _hide_seen.clear()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    del bpy.types.Scene.em4_parts_steer
    del bpy.types.Scene.em4_parts_door_action
    del bpy.types.Scene.em4_parts_door_open
    del bpy.types.Object.em4_part_game
    bpy.utils.unregister_class(EM4PartSettings)
