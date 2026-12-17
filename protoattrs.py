# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Prototype settings editor: the vehicle's / person's own settings (vehicle
# type, what it can be used for, the equipment it carries, model, material,
# shadows ...) edited in Blender instead of the game editor.
#
# Only what you change is stored (as a small JSON dict in the scene) and only
# that is written on export - every other byte of the prototype stays as it was.
# The names and numbers come from em4.exe's own script enums (VT_, OF_,
# PLACEMENT_, TERRAIN_, ROLE_, GENDER_, BEHAVIOUR_ANIMAL_).

import json
import os
import re

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)

from . import gamedata
from .e4pfile import TYPE_FLOAT, TYPE_INT, TYPE_STRING

# ---------------------------------------------------------------------------
# What the numbers mean (from em4.exe)
# ---------------------------------------------------------------------------

VEHICLE_TYPES = [
    (0, "None", "VT_NOSQUAD: not a squad vehicle (civil cars, trailers, wrecks)"),
    (1, "FGRR Recovery Crane", "VT_THW_FGRR_BKF (stock fgr)"),
    (2, "FGRB Mobile Bridge", "VT_THW_FGRB_BLF (stock fgrb)"),
    (3, "FGRI Engineer Vehicle", "VT_THW_FGRI_EKW (stock fgri)"),
    (4, "ASF Tow Car", "VT_FIREFIGHTERS_ASF (stock asf)"),
    (5, "Dekon P", "VT_FIREFIGHTERS_DEKONP (stock dekonp)"),
    (6, "DLK Aerial Ladder", "VT_FIREFIGHTERS_DLK (stock dlk)"),
    (7, "RW Equipment Vehicle", "VT_FIREFIGHTERS_RW (stock rw)"),
    (8, "TLF Water Tender", "VT_FIREFIGHTERS_TLF (stock tlf)"),
    (9, "LF Fire Fighting Plane", "VT_FIREFIGHTERS_LF (stock lf)"),
    (10, "FLB Fire Boat", "VT_FIREFIGHTERS_FLB (stock flb)"),
    (11, "LPF Fire Fighting Tank", "VT_FIREFIGHTERS_LPF (stock lpf)"),
    (12, "FMB Fire Motor Boat", "VT_FIREFIGHTERS_FMB (stock fmb)"),
    (13, "TFMB Boat Transporter", "VT_FIREFIGHTERS_TFMB (stock tfmb)"),
    (14, "SW Troop Carrier", "VT_POLICE_SW (stock sw)"),
    (15, "MTW Personnel Carrier", "VT_POLICE_MTW (stock mtw)"),
    (16, "PHC Police Helicopter", "VT_POLICE_PHC (stock phc)"),
    (17, "STW Patrol Car", "VT_POLICE_STW (stock stw)"),
    (18, "WAW Water Thrower", "VT_POLICE_WAW (stock waw)"),
    (19, "Police Getaway Car", "VT_POLICE_GETAWAY (stock getawaycar)"),
    (20, "ITW Ambulance Bus", "VT_AMBULANCE_ITW (stock itw)"),
    (21, "NEF Emergency Doctor", "VT_AMBULANCE_NEF (stock nef)"),
    (22, "RHC Rescue Helicopter", "VT_AMBULANCE_RHC (stock rhc)"),
    (23, "RHF Rescue Dog Vehicle", "VT_AMBULANCE_RHF (stock rhf)"),
    (24, "RTW Ambulance", "VT_AMBULANCE_RTW (stock rtw)"),
    (25, "Taxi", "VT_TAXI"),
    (26, "Bus", "VT_BUS"),
    (27, "Car with Driver", "VT_DRIVERCAR (civil cars that drive around)"),
    (28, "Gangster Getaway", "VT_GANGSTER_GETAWAY"),
    (29, "TV Helicopter", "VT_TV_HELI (stock tvheli01)"),
    (100, "FGRR Bulldozer", "VT_THW_FGRR_RL (stock fgr_rb_dozer)"),
    (101, "FGRR Bulldozer Carrier", "VT_THW_FGRR_TRL (stock fgr_rb)"),
    (102, "FGRT Helicopter", "VT_THW_FGRT_BH (stock fgr_t)"),
    (200, "GTF Fire Group Transport", "VT_FIREFIGHTERS_GTF (stock gtf)"),
    (300, "GTW Police Group Transport", "VT_POLICE_GTW (stock gtw)"),
    (400, "Trans Aid / Evac", "VT_AMBULANCE_TRANSEVAC (stock transevac)"),
    (500, "All Squad Vehicles", "VT_ALL_SQUAD_VEHICLES"),
]
PLACEMENTS = [
    (0, "None", "PLACEMENT_NONE: stays exactly where it is put (bridges, floors)"),
    (1, "Axis Aligned", "PLACEMENT_AXISALIGNED: sits on the ground, stays upright "
                        "(houses, most civil cars)"),
    (2, "Box Aligned", "PLACEMENT_BOXALIGNED: tilts with the ground under its box (rubble)"),
    (3, "Aligned Corners", "PLACEMENT_ALIGNED_CORNERS: tilts to the ground under its corners"),
    (4, "Aligned Sampled", "PLACEMENT_ALIGNED_SAMPLED: tilts to ground samples (boxes, mines)"),
    (5, "Physics", "PLACEMENT_PHYSICS: placed by the physics (signs, barriers)"),
    (6, "Custom", "PLACEMENT_CUSTOM_PLACEMENT: what squad vehicles and persons use"),
    (7, "Aligned Corners Floor", "PLACEMENT_ALIGNED_CORNERS_FLOOR"),
]
TERRAINS = [
    (0, "Anything", "TERRAIN_ANYTHING (houses, objects)"),
    (1, "Car", "TERRAIN_CAR: roads (STW, NEF, civil cars)"),
    (2, "Truck", "TERRAIN_TRUCK: roads for big vehicles (RTW, DLK, TLF ...)"),
    (3, "Offroad", "TERRAIN_OFFROAD: also off the road (RHF, FGRI)"),
    (4, "Track Vehicle", "TERRAIN_TRACKVEHICLE: rails (trains)"),
    (5, "Boat", "TERRAIN_BOAT: shallow water (FMB)"),
    (6, "Ship", "TERRAIN_SHIP: deep water (FLB, ships)"),
    (7, "Diver", "TERRAIN_DIVER"),
    (8, "Air", "TERRAIN_AIRPLANE: helicopters and planes (RHC, PHC, LF)"),
    (9, "Civilian", "TERRAIN_CIVILIAN: civil persons and animals"),
    (10, "Squad", "TERRAIN_SQUAD: squad persons"),
    (11, "Squad Car", "TERRAIN_SQUADCAR"),
    (12, "Heli Landing", "TERRAIN_HELILANDING"),
    (13, "Animal", "TERRAIN_ANIMAL"),
    (14, "Virtual Floor", "TERRAIN_VIRTUALFLOOR"),
    (15, "Traffic", "TERRAIN_TRAFFIC"),
]
SQUADS = [
    (0, "None", "Not a squad person (civilians, animals)"),
    (1, "Fire Department", "Firefighters, divers"),
    (2, "Police", "Police officers"),
    (3, "Rescue / EMS", "Doctors, paramedics, rescue dogs"),
    (4, "TEC", "Engineers, crane and bridge crews"),
]
ROLES = [
    (0, "Unknown", "ROLE_UNKNOWN"),
    (1, "Civilian", "ROLE_CIVILIAN"),
    (2, "Squad", "ROLE_SQUAD: a player unit"),
    (3, "Gangster", "ROLE_GANGSTER"),
    (4, "Drowning", "ROLE_DROWNING"),
    (5, "Animal", "ROLE_ANIMAL"),
]
GENDERS = [
    (0, "Male", "GENDER_MALE"),
    (1, "Female", "GENDER_FEMALE"),
    (2, "Child", "GENDER_CHILD"),
    (3, "Animal", "GENDER_ANIMAL"),
]
ANIMALS = [
    (0, "None / Normal", "BEHAVIOUR_ANIMAL_NORMAL (all persons that are not animals)"),
    (1, "Cat", "BEHAVIOUR_ANIMAL_CAT"),
    (2, "Sheep", "BEHAVIOUR_ANIMAL_SHEEP"),
    (3, "Cow", "BEHAVIOUR_ANIMAL_COW"),
    (4, "Wolf", "BEHAVIOUR_ANIMAL_WOLF"),
    (5, "Horse", "BEHAVIOUR_ANIMAL_HORSE"),
    (6, "Deer", "BEHAVIOUR_ANIMAL_DEER"),
    (7, "Crow", "BEHAVIOUR_ANIMAL_CROW"),
    (8, "Dove", "BEHAVIOUR_ANIMAL_DOVE"),
    (9, "Seagull", "BEHAVIOUR_ANIMAL_SEAGULL"),
    (10, "Attacking Wolf", "BEHAVIOUR_ANIMAL_ATTACKINGWOLF"),
    (11, "Pigeon", "BEHAVIOUR_ANIMAL_PIGEON"),
    (12, "Polar Bear", "BEHAVIOUR_ANIMAL_POLARBEAR"),
    (13, "Dog", "13: the stock dog01 uses this"),
]
SOUNDS = [
    (-1, "None", "No engine sound set (civil cars)"),
    (0, "Set 0", "Stock: STW, TLF, DLK, ITW, LPF, WAW"),
    (1, "Set 1", "Stock: NEF, RTW, SW, MTW, PHC, ASF"),
    (2, "Set 2", "Stock: RW, RHC, RHF, TFMB, FGRI"),
]
VOICES = [
    (-1, "None", "No voice (animals, rescue dog)"),
    (0, "Voice 0", "Stock: doctors"),
    (1, "Voice 1", "Stock: rescue dog leader, captain"),
    (2, "Voice 2", "Stock: paramedics"),
]

# Flags = OF_ object flags
ABILITY_BITS = [
    (4, "Usable", "OF_USABLE"),
    (64, "Accessible", "OF_ACCESSIBLE: persons can get in"),
    (16, "Transportable", "OF_TRANSPORTABLE: can be towed (ASF)"),
    (2048, "Recoverable", "OF_RECOVERABLE: can be lifted by the crane (FGRR)"),
    (32, "Pullable", "OF_PULLABLE"),
    (8, "Bulldozable", "OF_BULLDOZABLE"),
    (32768, "Bulldozer Carry", "OF_CARRYABLE_BY_BULLDOZER"),
    (128, "Coolable", "OF_COOLABLE: can be cooled with water"),
    (256, "Shootable", "OF_SHOOTABLE"),
    (512, "Cutable", "OF_CUTABLE: can be cut open with shears"),
    (1024, "Megaphone", "OF_USABLE_WITH_MEGAPHONE"),
    (4096, "Flotsam", "OF_FLOTSAM: floats on water"),
]
EQUIP_BITS = [
    (65536, "Fire Extinguisher", "OF_HAS_FIRE_EXTINGUISHER: firefighters can take one here"),
    (524288, "Hose", "OF_HAS_HOSE"),
    (8388608, "Fire Axe", "OF_HAS_FIREAXE"),
    (262144, "Chainsaw", "OF_HAS_CHAINSAW"),
    (131072, "Shears", "OF_HAS_SHEARS"),
    (1048576, "Jump Pad", "OF_HAS_JUMPPAD"),
    (2097152, "Road Block", "OF_HAS_ROADBLOCK"),
    (4194304, "Flash Grenade", "OF_HAS_FLASHGRENADE"),
]
STATE_BITS = [
    (2, "Locked", "OF_LOCKED: starts locked"),
    (8192, "Hidden", "OF_HIDDEN: starts hidden"),
    (1, "Person Enclosed", "OF_PERSON_ENCLOSED: a person is trapped inside"),
]
ALL_BITS = ABILITY_BITS + EQUIP_BITS + STATE_BITS


class Field:
    __slots__ = ("key", "kind", "label", "desc", "items", "unit", "search",
                 "node", "attr", "type", "default", "path", "min", "max")

    def __init__(self, key, kind, label, desc="", items=None, unit='ALL', search=None,
                 path=False, default=None, min=None, max=None):
        self.key = key
        self.kind = kind            # BOOL INT FLOAT STR ENUM FLAGS
        self.label = label
        self.desc = desc
        self.items = items
        self.unit = unit            # ALL VEHICLE PERSON
        self.search = search
        self.path = path            # a file path the game must find
        self.node, _, self.attr = key.rpartition(".")
        self.type = {'FLOAT': TYPE_FLOAT, 'STR': TYPE_STRING}.get(kind, TYPE_INT)
        if default is None:
            default = {'BOOL': False, 'FLOAT': 0.0, 'STR': ""}.get(kind, 0)
        self.default = default
        self.min, self.max = min, max

    @property
    def prop(self):
        return "a_" + self.key.replace(".", "_")


GROUPS = [
    ('UNIT', "Unit", 'AUTO', [
        Field("Name", 'STR', "Name", "Name in the editor and in scripts"),
        Field("TaskType", 'ENUM', "Vehicle Type", "What the game and the scripts treat the "
              "vehicle as (VT_ ...). Scripts check this, e.g. to find a DLK or an RTW",
              VEHICLE_TYPES, 'VEHICLE'),
        Field("NumPassengers", 'INT', "Proto Passengers", "NumPassengers of the prototype "
              "(civil vehicles: the driver; most squad vehicles 0). The crew seats the "
              "game uses for a squad unit are Crew Seats in the unit file below",
              unit='VEHICLE', min=0, max=64),
        Field("NumTransports", 'INT', "Proto Transports", "NumTransports of the prototype "
              "(stock: GTW 10, ITW 9, Dekon P 2, RHF 1, most 0). The patient / prisoner "
              "places the game uses for a squad unit are Transport Places in the unit file",
              unit='VEHICLE', min=0, max=64),
        Field("Driver", 'STR', "Driver", "Person prototype that drives it (civil cars)",
              unit='VEHICLE', search='PERSONS', path=True),
        Field("Sound", 'ENUM', "Sound Set", "Engine sound set (-1 = none)", SOUNDS, 'VEHICLE',
              default=-1),
        Field("Role", 'ENUM', "Role", "ROLE_ ...", ROLES, 'PERSON'),
        Field("SquadType", 'ENUM', "Squad", "Which service the person belongs to", SQUADS,
              'PERSON'),
        Field("Gender", 'ENUM', "Gender", "GENDER_ ...", GENDERS, 'PERSON'),
        Field("Voice", 'ENUM', "Voice", "Voice set (-1 = none)", VOICES, 'PERSON', default=-1),
        Field("AnimalRole", 'ENUM', "Animal", "How an animal behaves", ANIMALS, 'PERSON'),
    ]),
    ('MOVE', "Movement & Placement", 'ORIENTATION_GLOBAL', [
        Field("TerrainClass", 'ENUM', "Moves On", "Where it can drive / walk / fly "
              "(TERRAIN_ ...). Helicopters: Air", TERRAINS),
        Field("Placement", 'ENUM', "Placement", "How it sits on the ground", PLACEMENTS),
        Field("Collision", 'BOOL', "Collision", "Other units drive / walk around it"),
        Field("TerrainNameN", 'STR', "Footprint", "Terrain it marks under itself "
              "(terrain.xml, normal state)", search='TERRAIN', default="Barricade"),
        Field("TerrainNameHB", 'STR', "Footprint Half Burned", search='TERRAIN',
              default="Barricade"),
        Field("TerrainNameFB", 'STR', "Footprint Burned", search='TERRAIN',
              default="Barricade"),
    ]),
    ('FLAGS', "Abilities & Equipment", 'TOOL_SETTINGS', [
        Field("Flags", 'FLAGS', "Flags", "Object flags (OF_ ...)"),
    ]),
    ('MODEL', "Model & Fire", 'MESH_DATA', [
        Field("ModelName", 'STR', "Model", "The .v3o model", search='MODELS', path=True),
        Field("HalfBurnedModelName", 'STR', "Half Burned", "Model when half burned "
              "(empty = none)", search='MODELS', path=True),
        Field("FullBurnedModelName", 'STR', "Burned", "Model when burned (empty = none)",
              search='MODELS', path=True),
        Field("Material", 'STR', "Material", "How it burns (materials.xml: combustion, max "
              "temperature, burn time ...)", search='MATERIALS'),
        Field("DirtSpot", 'BOOL', "Burn Mark", "Leaves a burn mark on the ground"),
        Field("DirtSpotTexture", 'STR', "Burn Mark Texture", search='DIRT'),
        Field("Explosion.Emitter", 'STR', "Explosion", "Particle emitter when it explodes",
              search='EMITTERS', path=True),
        Field("Explosion.Wreck", 'STR', "Wreck", "Prototype it turns into after exploding",
              search='WRECKS', path=True),
        Field("ResistanceShot", 'FLOAT', "Shot Resistance", "Gunfire it takes (stock: most "
              "0, getaway car 1000, SW / WAW / LF 5000, ships 9999999)", min=0.0),
        Field("SmokeLevelDuration", 'FLOAT', "Smoke Level Duration", "Stock: 1.5 most, "
              "0.1 or 10 some", min=0.0),
        Field("isparticle", 'BOOL', "Particle Effect", "The prototype is a particle effect "
              "(216 stock objects: smoke, sparks ...), not a model"),
    ]),
    ('DISPLAY', "Shadows & Display", 'SHADING_RENDERED', [
        Field("CastShadow", 'BOOL', "Cast Shadow"),
        Field("ReceiveShadow", 'BOOL', "Receive Shadow"),
        Field("FakeShadow", 'BOOL', "Fake Shadow", "Blob shadow under it"),
        Field("ShadowCull", 'INT', "Shadow Cull", "Stock: 0 (one vehicle 2)", min=0, max=8),
        Field("Lit", 'BOOL', "Lit", "Lit by the scene lights"),
        Field("Ambient", 'BOOL', "Ambient"),
        Field("PureAmbient", 'BOOL', "Pure Ambient"),
        Field("Reflection", 'BOOL', "Reflection", "Environment reflection (car paint)"),
        Field("AlphaReflection", 'BOOL', "Alpha Reflection"),
    ]),
    ('NOTES', "Editor Checklist", 'CHECKBOX_HLT', [
        Field("EditingNotes", 'NOTES', "Editing Notes",
              "The editor's checklist (EditingNotes): for each part 'ok', 'not needed' "
              "or open"),
    ]),
]
FIELDS = {f.key: f for _g, _n, _i, fs in GROUPS for f in fs}

# EditingNotes (em4.exe 0x41b953, the editor's "Prototype editing flags"
# report): column i is ok with bit 16 + i, not needed ("unnoetig") with bit
# i, open with neither. Stock vehicles: 0x370008 (all ok, Fire not needed)
NOTE_COLUMNS = ("Physics", "Children", "Lights", "Fire", "Traits", "General")
NOTE_STATES = [('OPEN', "Open", "Still to do ('-' in the editor)"),
               ('OK', "Ok", "Done"),
               ('NONE', "Not Needed", "Not needed for this prototype ('unnoetig')")]


def note_state(value, i):
    v = int(value) & 0xFFFFFFFF
    if v & (0x10000 << i):
        return 'OK'
    if v & (1 << i):
        return 'NONE'
    return 'OPEN'


def set_note(value, i, state):
    v = int(value) & 0xFFFFFFFF
    v &= ~((0x10000 << i) | (1 << i))
    if state == 'OK':
        v |= 0x10000 << i
    elif state == 'NONE':
        v |= 1 << i
    return v

# order of the attributes in stock prototypes, for attributes a file lacks
ORDER = ["Name", "isparticle", "ModelName", "HalfBurnedModelName", "FullBurnedModelName",
         "Placement", "CastShadow", "ReceiveShadow", "Lit", "Ambient", "PureAmbient",
         "Collision", "ShadowCull", "Flags", "EditingNotes", "TerrainClass", "TerrainNameN",
         "TerrainNameHB", "TerrainNameFB", "FakeShadow", "Reflection", "DirtSpot",
         "AlphaReflection", "DirtSpotTexture", "Voice", "Sound", "Gender", "Role",
         "SquadType", "TaskType", "Material", "AnimalRole", "Driver", "ResistanceShot",
         "NumPassengers", "NumTransports", "SmokeLevelDuration"]


def _s32(v):
    v = int(v) & 0xFFFFFFFF
    return v - 0x100000000 if v >= 0x80000000 else v


def enum_label(items, value):
    return next((n for v, n, _d in items if v == value), str(value))


def vehicle_type_label(value):
    return "%s (%d)" % (enum_label(VEHICLE_TYPES, _s32(value)), _s32(value)) \
        if value is not None else "-"


# ---------------------------------------------------------------------------
# Values: the kept prototype's, plus the changes made here
# ---------------------------------------------------------------------------

_orig_cache = {"key": None, "vals": {}, "nodes": set()}
_edit_cache = {"src": None, "d": {}}


def _proto_node(roots):
    return next((r for r in roots if r.name == "Prototype"), None)


def read_values(proto):
    """{key: (type, value)} of a Prototype node (ints signed), and its child
    node names."""
    vals = {k: (t, _s32(v) if t == TYPE_INT else v) for k, t, v in proto.attrs}
    for f in FIELDS.values():
        if f.node:
            n = proto.child(f.node)
            if n is not None and n.get(f.attr) is not None:
                vals[f.key] = (TYPE_STRING, n.get(f.attr))
    return vals, {c.name for c in proto.children}


# While a panel draws, the kept prototype is looked at once: originals() is
# asked for every setting shown, and each time it read and hashed the whole
# kept copy (850 KB for a big vehicle). See draw_scope.
_scope = {}


class draw_scope:
    """with draw_scope(scene): originals(scene) is worked out once inside
    (nothing changes the kept prototype while a panel draws)."""

    def __init__(self, scene):
        self.key = scene.as_pointer()
        self.outer = False

    def __enter__(self):
        self.outer = self.key in _scope
        if not self.outer:
            _scope[self.key] = None
        return self

    def __exit__(self, *_exc):
        if not self.outer:
            _scope.pop(self.key, None)
        return False


def originals(scene):
    ptr = scene.as_pointer()
    hit = _scope.get(ptr)
    if hit is not None:
        return hit
    s = scene.em4_lights
    key = hash(s.proto_data) if s.proto_data else None
    if _orig_cache["key"] != key or not _orig_cache["vals"]:
        from . import export_e4p
        proto = None
        path = ""
        if s.proto_data:
            kept = export_e4p.kept_prototype(scene)
            proto = _proto_node(kept[1]) if kept else None
            path = kept[0] if kept else ""
        if proto is None:
            # nothing imported: what an export makes from scratch
            from .prototype import scratch_prototype
            proto = scratch_prototype("", "", 'VEHICLE')
        vals, nodes = read_values(proto)
        _orig_cache.update(key=key, vals=vals, nodes=nodes, path=path)
    if ptr in _scope:
        _scope[ptr] = _orig_cache["vals"]
    return _orig_cache["vals"]


def edits(scene):
    src = scene.em4_lights.proto_edits
    if src != _edit_cache["src"]:
        try:
            d = json.loads(src) if src else {}
        except ValueError:
            d = {}
        _edit_cache.update(src=src, d=d if isinstance(d, dict) else {})
    return _edit_cache["d"]


def _set_edits(scene, d):
    scene.em4_lights.proto_edits = json.dumps(d, sort_keys=True) if d else ""


def original(scene, key):
    f = FIELDS[key]
    v = originals(scene).get(key)
    if v is None:
        return f.default
    return bool(v[1]) if f.kind == 'BOOL' else v[1]


def current(scene, key):
    e = edits(scene)
    return e[key] if key in e else original(scene, key)


def _same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return abs(float(a) - float(b)) <= 1e-6 * max(1.0, abs(float(a)))
    return a == b


def set_value(scene, key, value):
    e = dict(edits(scene))
    f = FIELDS[key]
    if f.kind == 'BOOL':
        value = bool(value)
    elif f.kind == 'FLOAT':
        value = float(value)
    elif f.kind != 'STR':
        value = _s32(value)
    if _same(value, original(scene, key)):
        e.pop(key, None)
    else:
        e[key] = value
    _set_edits(scene, e)


def revert(scene, key=""):
    if not key:
        _set_edits(scene, {})
        return
    e = dict(edits(scene))
    e.pop(key, None)
    _set_edits(scene, e)


def unit_kind(scene):
    """VEHICLE / PERSON / OTHER, from what the prototype holds."""
    vals = originals(scene)
    if "Role" in vals or "SquadType" in vals:
        return 'PERSON'
    if "TaskType" in vals:
        return 'VEHICLE'
    from .commands import prototype_unit
    u = prototype_unit(scene) if scene.em4_lights.proto_file else 'OTHER'
    return u if u in ('VEHICLE', 'PERSON') else 'OTHER'


def fields_for(scene, fields):
    kind = unit_kind(scene)
    out = []
    for f in fields:
        if f.unit != 'ALL' and f.unit != kind:
            continue
        if f.node and f.node not in _orig_cache["nodes"] and f.key not in edits(scene):
            continue                # no Explosion node in this prototype
        out.append(f)
    return out


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def _insert_at(node, key):
    try:
        mine = ORDER.index(key)
    except ValueError:
        return len(node.attrs)
    best = None
    for i, (k, _t, _v) in enumerate(node.attrs):
        if k in ORDER and ORDER.index(k) < mine:
            best = i
    return len(node.attrs) if best is None else best + 1


def apply_to(scene, proto):
    """Write the changed settings into a Prototype node. Returns how many."""
    n = 0
    for key, value in sorted(edits(scene).items()):
        f = FIELDS.get(key)
        if f is None:
            continue
        node = proto
        if f.node:
            node = proto.child(f.node)
            if node is None:
                # e.g. an Explosion set on a prototype that had none
                from .e4pfile import Node
                from .prototype import _place
                node = Node(f.node)
                _place(proto, node)
        old = next((a for a in node.attrs if a[0] == f.attr), None)
        typ = old[1] if old is not None else f.type
        if typ == TYPE_FLOAT:
            v = float(value)
        elif typ == TYPE_STRING:
            v = str(value)
        else:
            v = int(value) & 0xFFFFFFFF
        if old is not None:
            old[1], old[2] = typ, v
        else:
            node.attrs.insert(_insert_at(node, f.attr) if node is proto else len(node.attrs),
                              [f.attr, typ, v])
        n += 1
    return n


def copy_from(scene, roots, groups):
    """Take the settings of another prototype (the given groups). Returns
    how many changed."""
    proto = _proto_node(roots)
    if proto is None:
        return 0
    vals, _nodes = read_values(proto)
    before = dict(edits(scene))
    for gid, _n, _i, fields in GROUPS:
        if gid not in groups:
            continue
        for f in fields:
            if f.key in ("Name",) or f.key not in vals:
                continue
            v = vals[f.key][1]
            set_value(scene, f.key, bool(v) if f.kind == 'BOOL' else v)
    after = edits(scene)
    return sum(1 for k in set(before) | set(after) if before.get(k) != after.get(k))


# ---------------------------------------------------------------------------
# Suggestions for text fields (searchable while typing)
# ---------------------------------------------------------------------------

_lists = {}


def clear_lists():
    _lists.clear()
    _found.clear()


def _read_text(path):
    try:
        with open(path, "rb") as fh:
            b = fh.read()
    except OSError:
        return ""
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", errors="replace")
    return b.decode("utf-8", errors="replace")


def _spec_names(file, tag):
    out = []
    for base in (gamedata.mod_folder(), os.path.join(gamedata.game_folder(), "Data")
                 if gamedata.game_folder() else ""):
        d = gamedata.find_dir_ci(base, "Specs") if base else ""
        if d:
            p = os.path.join(d, file)
            if os.path.isfile(p):
                out += re.findall(r'<%s\s+name="([^"]+)"' % tag, _read_text(p))
    return list(dict.fromkeys(out))


def _files(parts, exts, prefix):
    """'mod:...' paths of files below a folder of the mod and the game."""
    out = []
    for base in (gamedata.mod_folder(), os.path.join(gamedata.game_folder(), "Data")
                 if gamedata.game_folder() else ""):
        d = gamedata.find_dir_ci(base, *parts) if base else ""
        if not d:
            continue
        for dp, _dn, fn in os.walk(d):
            for f in fn:
                if f.lower().endswith(exts):
                    rel = os.path.relpath(os.path.join(dp, f), base).replace("\\", "/")
                    out.append(prefix + rel)
    return list(dict.fromkeys(out))


def suggestions(kind):
    key = (kind, gamedata.game_folder(), gamedata.mod_folder())
    if key not in _lists:
        if kind == 'MATERIALS':
            v = _spec_names("materials.xml", "material")
        elif kind == 'TERRAIN':
            v = _spec_names("terrain.xml", "terrain")
        elif kind == 'DIRT':
            v = ["burned_heavy01.tga", "burned_light01.tga", "burned_light02.tga",
                 "smutspotlarge01.TGA", "smutspotlarge02.TGA"]
        elif kind == 'PERSONS':
            v = _files(("Prototypes", "Persons"), (".e4p",), "mod:")
        elif kind == 'WRECKS':
            v = _files(("Prototypes", "Objects", "Wrecks"), (".e4p",), "mod:")
        elif kind == 'EMITTERS':
            # stock prototypes write mod:/Emitter/x.xml, the files are in Emitters
            v = ["mod:/Emitter/" + p.split("/", 1)[1] for p in _files(("Emitters",), (".xml",), "mod:")]
        elif kind == 'MODELS':
            v = _files(("Models",), (".v3o",), "mod:")
        else:
            v = []
        _lists[key] = v
    return _lists[key]


def _search_fn(kind):
    def search(self, context, edit_text):
        t = edit_text.lower()
        names = suggestions(kind)
        hits = [n for n in names if t in n.lower()] if t else names
        return hits[:300]
    return search


_found = {}


def path_ok(path, scene=None):
    """True when the game finds the file ('mod:' paths: mod, then game Data)."""
    if not path or path == "(null)":
        return True
    if path not in _found:
        from .import_e4p import resolve_model_path
        ok = bool(resolve_model_path(path, scene))
        if not ok:
            # the game reads mod:/Emitter/... from the Emitters folder
            rel = path[4:] if path.lower().startswith("mod:") else path
            rel = rel.replace("\\", "/").lstrip("/")
            if rel.lower().startswith("emitter/"):
                ok = bool(resolve_model_path("mod:Emitters/" + rel[8:], scene))
        _found[path] = ok
    return _found[path]


# ---------------------------------------------------------------------------
# Blender properties (they read / write the values above)
# ---------------------------------------------------------------------------

_enum_cache = {}


def _enum_list(f, value):
    k = (f.key, value)
    lst = _enum_cache.get(k)
    if lst is None:
        vals = [v for v, _n, _d in f.items]
        lst = [("v%d" % v, n, d, i) for i, (v, n, d) in enumerate(f.items)]
        if value not in vals:
            lst.append(("v%d" % value, "Other (%d)" % value, "A value the game's lists do "
                        "not name - kept as it is", len(lst)))
        _enum_cache[k] = lst
    return lst


def _make_prop(f):
    scene_of = lambda self: self.id_data

    if f.kind == 'BOOL':
        return BoolProperty(name=f.label, description=f.desc,
                            get=lambda self: bool(current(scene_of(self), f.key)),
                            set=lambda self, v: set_value(scene_of(self), f.key, v))
    if f.kind == 'INT':
        kw = {}
        if f.min is not None:
            kw.update(min=f.min, soft_min=f.min)
        if f.max is not None:
            kw.update(soft_max=f.max)
        return IntProperty(name=f.label, description=f.desc,
                           get=lambda self: int(current(scene_of(self), f.key)),
                           set=lambda self, v: set_value(scene_of(self), f.key, v), **kw)
    if f.kind == 'FLOAT':
        return FloatProperty(name=f.label, description=f.desc, min=f.min or 0.0,
                             soft_max=10000.0, precision=2,
                             get=lambda self: float(current(scene_of(self), f.key)),
                             set=lambda self, v: set_value(scene_of(self), f.key, v))
    if f.kind == 'STR':
        kw = {}
        if f.search:
            kw["search"] = _search_fn(f.search)
            kw["search_options"] = {'SUGGESTION'}
        return StringProperty(name=f.label, description=f.desc,
                              get=lambda self: str(current(scene_of(self), f.key)),
                              set=lambda self, v: set_value(scene_of(self), f.key, v), **kw)
    if f.kind == 'ENUM':
        def items(self, context):
            return _enum_list(f, int(current(self.id_data, f.key)))

        def get(self):
            v = int(current(self.id_data, f.key))
            return next(i for i, it in enumerate(_enum_list(f, v)) if it[0] == "v%d" % v)

        def set_(self, i):
            v = int(current(self.id_data, f.key))
            lst = _enum_list(f, v)
            if 0 <= i < len(lst):
                set_value(self.id_data, f.key, int(lst[i][0][1:]))
        return EnumProperty(name=f.label, description=f.desc, items=items, get=get, set=set_)
    return None


def _make_bit(bit, label, desc):
    def get(self):
        return bool(int(current(self.id_data, "Flags")) & bit)

    def set_(self, v):
        cur = int(current(self.id_data, "Flags")) & 0xFFFFFFFF
        cur = (cur | bit) if v else (cur & ~bit)
        set_value(self.id_data, "Flags", cur)
    return BoolProperty(name=label, description=desc, get=get, set=set_)


def _make_note(i):
    def get(self):
        return [s for s, _n, _d in NOTE_STATES].index(
            note_state(current(self.id_data, "EditingNotes"), i))

    def set_(self, k):
        v = set_note(current(self.id_data, "EditingNotes"), i, NOTE_STATES[k][0])
        set_value(self.id_data, "EditingNotes", v)
    return EnumProperty(name=NOTE_COLUMNS[i], description="Editor checklist: %s" % NOTE_COLUMNS[i],
                        items=NOTE_STATES, get=get, set=set_)


def _annotations():
    ann = {}
    for f in FIELDS.values():
        p = _make_prop(f)
        if p is not None:
            ann[f.prop] = p
    for bit, label, desc in ALL_BITS:
        ann["f_%d" % bit] = _make_bit(bit, label, desc)
    for i in range(len(NOTE_COLUMNS)):
        ann["n_%d" % i] = _make_note(i)
    return ann


EM4ProtoSettings = type("EM4ProtoSettings", (bpy.types.PropertyGroup,),
                        {"__annotations__": _annotations()})


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class EM4_OT_proto_revert(bpy.types.Operator):
    """Put this setting back to the prototype's value (all settings when none is given)"""
    bl_idname = "em4.proto_revert"
    bl_label = "Revert Setting"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    key: StringProperty(options={'HIDDEN'})

    def execute(self, context):
        revert(context.scene, self.key)
        return {'FINISHED'}


class EM4_OT_proto_revert_all(bpy.types.Operator):
    """Drop every change to the prototype settings"""
    bl_idname = "em4.proto_revert_all"
    bl_label = "Revert All Settings"
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        revert(context.scene)
        return {'FINISHED'}


_GROUP_ITEMS = [(g, n, "", i, 1 << k) for k, (g, n, i, _f) in enumerate(GROUPS)]


class EM4_OT_proto_copy_from(bpy.types.Operator):
    """Take settings from another prototype - e.g. a stock DLK's vehicle type,
    equipment and terrain for a new ladder truck (the name is never copied)"""
    bl_idname = "em4.proto_copy_from"
    bl_label = "Copy Settings From Prototype"
    bl_options = {'REGISTER', 'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.e4p", options={'HIDDEN'})
    groups: EnumProperty(name="Copy", items=_GROUP_ITEMS, options={'ENUM_FLAG'},
                         default={'UNIT', 'MOVE', 'FLAGS'})

    def invoke(self, context, event):
        if not self.filepath:
            d = gamedata.find_dir_ci(gamedata.game_folder(), "Data", "Prototypes", "Vehicles") \
                if gamedata.game_folder() else ""
            if d:
                self.filepath = d + os.sep
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        col = self.layout.column()
        col.label(text="Copy:")
        col.prop(self, "groups")

    def execute(self, context):
        from . import e4pfile
        if not self.filepath or not os.path.isfile(bpy.path.abspath(self.filepath)):
            self.report({'ERROR'}, "Choose the .e4p prototype to copy from")
            return {'CANCELLED'}
        try:
            _path, roots = e4pfile.load(self.filepath)
        except (OSError, e4pfile.E4PError) as exc:
            self.report({'ERROR'}, "Could not read %s: %s" % (os.path.basename(self.filepath), exc))
            return {'CANCELLED'}
        n = copy_from(context.scene, roots, set(self.groups))
        self.report({'INFO'}, "%d settings taken from %s" % (n, os.path.basename(self.filepath)))
        return {'FINISHED'}


class EM4_OT_proto_refresh(bpy.types.Operator):
    """Read the lists of models, materials, persons, wrecks ... again and check
    the file paths again"""
    bl_idname = "em4.proto_refresh"
    bl_label = "Refresh Lists"

    def execute(self, context):
        clear_lists()
        from . import unitfile
        unitfile.clear_caches()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

def _field_row(col, scene, ps, f, e):
    row = col.row(align=True)
    if f.path and not path_ok(str(current(scene, f.key)), scene):
        row.alert = True
    row.prop(ps, f.prop, text=f.label)
    if f.key in e:
        row.operator("em4.proto_revert", text="", icon='LOOP_BACK', emboss=False).key = f.key
    else:
        row.label(text="", icon='BLANK1')
    if f.path and not path_ok(str(current(scene, f.key)), scene):
        r = col.row()
        r.alert = True
        r.label(text="Not found in the mod or the game", icon='ERROR')


def _draw_flags(body, scene, ps, e):
    for title, bits in (("Can Be", ABILITY_BITS), ("Carries Equipment", EQUIP_BITS),
                        ("At Start", STATE_BITS)):
        row = body.row()
        row.label(text=title)
        if title == "Can Be" and "Flags" in e:
            row.operator("em4.proto_revert", text="", icon='LOOP_BACK', emboss=False).key = "Flags"
        grid = body.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for bit, _label, _d in bits:
            grid.prop(ps, "f_%d" % bit, toggle=True)
    known = sum(b for b, _l, _d in ALL_BITS)
    other = (int(current(scene, "Flags")) & 0xFFFFFFFF) & ~known
    if other:
        body.label(text="Other flag bits kept: %d" % other, icon='INFO')


def draw_proto_settings(layout, context):
    """Prototype Settings box of the Game & Mod panel."""
    scene = context.scene
    s = scene.em4_lights
    e = edits(scene)
    if not (s.proto_data or e):
        return
    originals(scene)
    ps = scene.em4_proto
    header, body = layout.panel("EM4_files_protoset", default_closed=True)
    header.label(text="Prototype Settings%s" % (" (%d changed)" % len(e) if e else ""),
                 icon='PROPERTIES')
    if not body:
        return
    kind = unit_kind(scene)
    if kind == 'VEHICLE':
        body.label(text="Vehicle: %s" % vehicle_type_label(current(scene, "TaskType")),
                   icon='AUTO')
    elif kind == 'PERSON':
        body.label(text="Person: %s" % enum_label(SQUADS, current(scene, "SquadType")),
                   icon='USER')
    for gid, gname, gicon, fields in GROUPS:
        fs = fields_for(scene, fields)
        if not fs:
            continue
        n = sum(1 for f in fs if f.key in e)
        h, b = body.panel("EM4_protoset_" + gid, default_closed=gid != 'UNIT')
        h.label(text=gname + (" (%d changed)" % n if n else ""), icon=gicon)
        if not b:
            continue
        if gid == 'FLAGS':
            _draw_flags(b, scene, ps, e)
        elif gid == 'NOTES':
            col = b.column(align=True)
            col.use_property_split = True
            col.use_property_decorate = False
            for i in range(len(NOTE_COLUMNS)):
                col.prop(ps, "n_%d" % i)
            if "EditingNotes" in e:
                b.operator("em4.proto_revert", text="Revert Checklist",
                           icon='LOOP_BACK').key = "EditingNotes"
        else:
            col = b.column(align=True)
            col.use_property_split = True
            col.use_property_decorate = False
            for f in fs:
                _field_row(col, scene, ps, f, e)
        if gid == 'UNIT' and kind in ('VEHICLE', 'PERSON'):
            from . import unitfile
            unitfile.draw(body, context, kind)
    row = body.row(align=True)
    row.operator("em4.proto_copy_from", text="Copy From...", icon='DUPLICATE')
    sub = row.row(align=True)
    sub.enabled = bool(e)
    sub.operator("em4.proto_revert_all", text="Revert", icon='LOOP_BACK')
    row.operator("em4.proto_refresh", text="", icon='FILE_REFRESH')
    body.label(text="Export writes only what changed" if e else "Nothing changed",
               icon='EXPORT' if e else 'CHECKMARK')


classes = (
    EM4ProtoSettings,
    EM4_OT_proto_revert,
    EM4_OT_proto_revert_all,
    EM4_OT_proto_copy_from,
    EM4_OT_proto_refresh,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.em4_proto = PointerProperty(type=EM4ProtoSettings)


def unregister():
    del bpy.types.Scene.em4_proto
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
