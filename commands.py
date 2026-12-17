# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Vehicle commands of the prototype: the buttons a unit gets in the game.
#
# A .e4p keeps them as  commands > command(name="MoveTo") ...  in the order the
# game shows them. Names are either built into the game (MoveTo, EnterCar, ...)
# or 'object Name : CommandScript' in a script of the game or the mod
# (Scripts/Game/Command/*.script).
#
# The scene keeps an edited list only after the first change: until then the
# export leaves the prototype's own commands untouched (byte for byte).

import os
import re
import struct

import bpy
from bpy.props import IntProperty, StringProperty, EnumProperty

from . import e4pfile, gamedata

# a 'command' node with one string attribute 'name' (see e4pfile)
_NODE = re.compile(
    rb'\x07\x00\x00\x00c\x00o\x00m\x00m\x00a\x00n\x00d\x00\x00\x00\x00\x00\x01\x00\x00\x00'
    rb'\x04\x00\x00\x00n\x00a\x00m\x00e\x00\x04\x00\x00\x00(.{4})', re.S)
_SCRIPT = re.compile(rb'object\s+(\w+)\s*:\s*CommandScript\b')
_COMMENT = re.compile(rb'//[^\n]*|/\*.*?\*/', re.S)

_cache = {"key": None, "items": [], "info": {}, "groups": {}}

# Who uses a command and what for, read from the prototypes that carry it
# (Persons / Vehicles, and the department folders) - or, for a script no
# prototype uses yet, from the script (SetPossibleCallers, Vcmd / Pcmd names,
# words in its file name and code).
UNITS = [('VEHICLE', "Vehicle", 'AUTO'), ('PERSON', "Person", 'USER'),
         ('BOTH', "Vehicle & Person", 'COMMUNITY'),
         ('DUMMY', "Script Flag (added while a script runs)", 'SCRIPT'),
         ('MISSION', "Mission Only", 'BOOKMARKS'), ('OTHER', "Other", 'QUESTION')]
SERVICES = [('AIR', "Helicopter / Air"), ('FIRE', "Fire"), ('EMS', "EMS"),
            ('POLICE', "Police"), ('RESCUE', "Rescue / Tech"), ('GENERAL', "General")]
_MISSION = re.compile(r'^(m\d+|md\d+|tut)[a-z_]', re.I)
# helicopters first: their prototypes sit in the Ambulance / Police / TEC folders
_AIR = r'\bfly|fly ?to|heli|hubschr|\brth\b|air ?ambul|air ?rescue|airlift|' \
       r'landing|hover|\brope|let ?down'
_SERVICE_WORDS = [
    ('AIR', _AIR),
    ('FIRE', r'fire|feuer|\bfd\b|lafd|fdny|engine|ladder|brush|hazmat|hose|pump|cannon|'
             r'extinguish|\bcool|wye|basket|dlk|\btlf|\bhlf|\belw|\bwlf|\bfmb|tanker|water ?supply'),
    ('EMS', r'ambul|\bems|medic|rettung|\brtw|\bktw|\bnef\b|notarzt|\bitw|doctor|heal|patient|'
            r'stretcher|triage|\bdog'),
    ('POLICE', r'polic|polizei|\bpd\b|sheriff|swat|\bsek\b|lapd|nypd|\bchp|trooper|k9|arrest|'
               r'weapon|shoot|\baim|roadblock|road ?block|ticket|negotiat|flashgrenade'),
    ('RESCUE', r'\btec\b|\bthw|technic|\btow|crane|rescue|engineer|planate|winch|shears|'
               r'chainsaw|jumppad|\blift|boat|ship|bridge|evacuat'),
]


def _service_of(text):
    t = text.lower()
    for key, pat in _SERVICE_WORDS:
        if re.search(pat, t):
            return key
    return None


def _unit_of_path(rel):
    p = rel.lower().replace("\\", "/")
    if "person" in p or re.search(r'(^|/)(people|units?|crew|staff)/', p):
        return 'PERSON'
    if re.search(r'vehicle|fahrzeug|(^|/)(cars?|trucks?|helis?|boats?|water craft)/', p):
        return 'VEHICLE'
    return 'OTHER'


def _walk(root, ext):
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            if f.lower().endswith(ext):
                yield os.path.join(dp, f)


def _proto_commands(root, counts, uses):
    for p in _walk(root, ".e4p"):
        try:
            with open(p, "rb") as fh:
                b = fh.read()
        except OSError:
            continue
        rel = os.path.relpath(p, root)
        where = (_unit_of_path(rel), _service_of(rel) or 'GENERAL')
        for m in _NODE.finditer(b):
            n = struct.unpack("<I", m.group(1))[0]
            if 0 < n < 200:
                name = b[m.end():m.end() + 2 * n].decode("utf-16-le", "replace")
                counts[name] = counts.get(name, 0) + 1
                u = uses.setdefault(name, {})
                u[where] = u.get(where, 0) + 1


def _script_commands(root, found, hints):
    for p in _walk(root, ".script"):
        try:
            with open(p, "rb") as fh:
                b = _COMMENT.sub(b"", fh.read())
        except OSError:
            continue
        rel = os.path.relpath(p, root)
        ms = list(_SCRIPT.finditer(b))
        for i, m in enumerate(ms):
            name = m.group(1).decode("latin-1")
            found.setdefault(name, rel)
            body = b[m.end():ms[i + 1].start() if i + 1 < len(ms) else len(b)]
            body = body.decode("latin-1", "replace")
            callers = re.search(r'SetPossibleCallers\s*\(([^)]*)\)', body)
            unit = None
            if callers:
                c = callers.group(1)
                v, pe = "ACTOR_VEHICLE" in c, "ACTOR_PERSON" in c
                unit = 'BOTH' if v and pe else 'VEHICLE' if v else 'PERSON' if pe else None
            if unit is None:
                low = name.lower()
                unit = 'VEHICLE' if low.startswith(("vcmd", "v_")) else \
                    'PERSON' if low.startswith(("pcmd", "p_")) else None
            if unit is None:
                # what the script turns its caller into
                nv = len(re.findall(r'\bVehicle\s+\w+\s*\(\s*Caller\s*\)', body))
                np_ = len(re.findall(r'\bPerson\s+\w+\s*\(\s*Caller\s*\)', body))
                unit = 'VEHICLE' if nv > np_ else 'PERSON' if np_ > nv else None
            svc = _service_of(name) or _service_of(os.path.basename(rel))
            if svc is None:
                # the service the code talks about most
                best, n_best = None, 0
                low = body.lower()
                for key, pat in _SERVICE_WORDS:
                    k = len(re.findall(pat, low))
                    if k > n_best:
                        best, n_best = key, k
                svc = best if n_best >= 2 else None
            h = hints.setdefault(name, {})
            if unit and "unit" not in h:
                h["unit"] = unit
            if svc and "service" not in h:
                h["service"] = svc


def _group(uses, hint, name=""):
    """(unit, service) of a command from where it is used, else its script."""
    low = name.lower()
    if low.startswith("dummy") or _MISSION.match(name):
        svc = hint.get("service") or _service_of(name) or 'GENERAL'
        return ('DUMMY' if low.startswith("dummy") else 'MISSION'), svc
    unit, service = _group_uses(uses, hint)
    if re.search(_AIR, low):
        service = 'AIR'             # FlyTo, FlyToLanding, LiftWithRope ...
    return unit, service


def _group_uses(uses, hint):
    if not uses:
        return hint.get("unit", 'OTHER'), hint.get("service", 'GENERAL')
    units, svcs = {}, {}
    for (u, sv), k in uses.items():
        units[u] = units.get(u, 0) + k
        if sv != 'GENERAL':
            svcs[sv] = svcs.get(sv, 0) + k
    v, pe = units.get('VEHICLE', 0), units.get('PERSON', 0)
    if v + pe:
        unit = 'BOTH' if min(v, pe) >= 0.25 * (v + pe) else ('VEHICLE' if v > pe else 'PERSON')
    else:
        unit = hint.get("unit", 'OTHER')
    if svcs:
        top = max(svcs, key=svcs.get)
        # used much the same by several services: a general command
        service = top if svcs[top] >= 0.65 * sum(svcs.values()) else 'GENERAL'
    else:
        service = hint.get("service", 'GENERAL')
    return unit, service


def scan(scene=None, refresh=False):
    """{name: info} of every command the game and the active mod know.
    info: game / mod (counts on prototypes), game_script / mod_script (file),
    unit (VEHICLE / PERSON / BOTH / OTHER), service (FIRE / EMS / ...)."""
    game = gamedata.game_folder()
    mod = gamedata.mod_folder(scene)
    key = (game, mod)
    if not refresh and _cache["key"] == key:
        return _cache["info"]
    info, uses, hints = {}, {}, {}
    parts = []
    if game:
        d = gamedata.find_dir_ci(game, "Data", "Prototypes")
        s = gamedata.find_dir_ci(game, "Data", "Scripts")
        parts += [("game", d, None), ("game_script", None, s)]
    if mod:
        d = gamedata.find_dir_ci(mod, "Prototypes")
        s = gamedata.find_dir_ci(mod, "Scripts")
        parts += [("mod", d, None), ("mod_script", None, s)]
    for kind, protos, scripts in parts:
        found = {}
        if protos:
            _proto_commands(protos, found, uses)
        if scripts:
            _script_commands(scripts, found, hints)
        for name, v in found.items():
            info.setdefault(name, {})[kind] = v
    groups = {}
    for name, i in info.items():
        i["unit"], i["service"] = _group(uses.get(name), hints.get(name, {}), name)
        if i["unit"] != 'DUMMY':
            groups.setdefault((i["unit"], i["service"]), []).append(name)
    for v in groups.values():
        v.sort(key=str.lower)
    items = []
    # Dummy... commands are flags scripts give a unit while it runs (no prototype
    # carries one and nobody can press them), so they are not offered
    for name in sorted((n for n, i in info.items() if i["unit"] != 'DUMMY'), key=str.lower):
        # the search list matches the group too: type 'fire', 'person', ...
        items.append((name, "%s   (%s)" % (name, group_label(name, info)),
                      describe(name, info)))
    _cache.update(key=key, info=info, items=items, groups=groups)
    return info


def group_label(name, info=None):
    i = (info if info is not None else _cache["info"]).get(name)
    if not i:
        return "unknown"
    u = dict((k, n) for k, n, _i in UNITS)[i.get("unit", 'OTHER')]
    sv = dict(SERVICES)[i.get("service", 'GENERAL')]
    return "%s, %s" % (u, sv)


def unit_icon(name):
    i = _cache["info"].get(name)
    return dict((k, ic) for k, _n, ic in UNITS)[i.get("unit", 'OTHER')] if i else 'ERROR'


def prototype_unit(scene):
    """VEHICLE / PERSON / OTHER for the kept prototype (by its folder)."""
    f = scene.em4_lights.proto_file
    return _unit_of_path(f) if f else 'VEHICLE'


def describe(name, info=None):
    """Where a command comes from, in words."""
    i = (info if info is not None else _cache["info"]).get(name)
    if not i:
        return "Not found in the game or the active mod (another mod's script, or a typo?)"
    out = [group_label(name, info)]
    if "mod_script" in i:
        out.append("mod script %s" % i["mod_script"])
    if "game_script" in i:
        out.append("game script %s" % i["game_script"])
    if "game_script" not in i and "mod_script" not in i:
        out.append("built into the game")
    if "game" in i:
        out.append("on %d game prototypes" % i["game"])
    if "mod" in i:
        out.append("on %d mod prototypes" % i["mod"])
    return ", ".join(out)


def is_known(name):
    return name in _cache["info"]


_kept_cache = {"key": None, "names": []}


def kept_commands(scene):
    """Command names of the prototype kept in the scene ([] without one).
    Read once per kept prototype: the panel asks at every redraw, and a
    big prototype takes a tenth of a second to read."""
    data = scene.em4_lights.proto_data
    key = hash(data) if data else None
    if _kept_cache["key"] != key:
        names = []
        if key is not None:
            from .export_e4p import kept_prototype
            kept = kept_prototype(scene)
            proto = next((r for r in kept[1] if r.name == "Prototype"), None) if kept else None
            node = proto.child("commands") if proto is not None else None
            if node is not None:
                names = [c.get("name", "") for c in node.children]
        _kept_cache.update(key=key, names=names)
    return list(_kept_cache["names"])


def current(scene):
    """The commands the next export writes (edited list or the prototype's)."""
    s = scene.em4_lights
    if s.commands_edited:
        return [c.name for c in s.vehicle_commands]
    return kept_commands(scene)


def _start_editing(scene):
    s = scene.em4_lights
    if s.commands_edited:
        return
    s.vehicle_commands.clear()
    for n in kept_commands(scene):
        s.vehicle_commands.add().name = n
    s.commands_index = len(s.vehicle_commands) - 1
    s.commands_edited = True


def reset(scene):
    s = scene.em4_lights
    s.vehicle_commands.clear()
    s.commands_edited = False


def apply_to(scene, proto):
    """Write the edited command list into a Prototype node. Returns the
    number of commands written, or None when nothing was edited."""
    s = scene.em4_lights
    if not s.commands_edited:
        return None
    node = proto.child("commands")
    if node is None:
        node = e4pfile.Node("commands")
        idx = next((i + 1 for i, c in enumerate(proto.children) if c.name == "defanim"),
                   next((i for i, c in enumerate(proto.children) if c.name == "lights"),
                        len(proto.children)))
        proto.children.insert(idx, node)
    node.children = [e4pfile.Node("command", attrs=[["name", e4pfile.TYPE_STRING, c.name]])
                     for c in s.vehicle_commands if c.name.strip()]
    return len(node.children)


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _command_items(self, context):
    scan(context.scene)
    return _cache["items"] or [("", "(no commands found - set the game folder)", "")]


class EM4_OT_command_add(bpy.types.Operator):
    """Add a command to the vehicle (from the game and the active mod)"""
    bl_idname = "em4.command_add"
    bl_label = "Add Command"
    bl_property = "command"
    bl_options = {'REGISTER', 'UNDO'}

    command: EnumProperty(name="Command", items=_command_items)

    def invoke(self, context, event):
        scan(context.scene)
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if not self.command:
            return {'CANCELLED'}
        scene = context.scene
        _start_editing(scene)
        s = scene.em4_lights
        if any(c.name == self.command for c in s.vehicle_commands):
            self.report({'INFO'}, "%s is already on the vehicle" % self.command)
            return {'CANCELLED'}
        at = min(max(s.commands_index + 1, 0), len(s.vehicle_commands))
        s.vehicle_commands.add().name = self.command
        s.vehicle_commands.move(len(s.vehicle_commands) - 1, at)
        s.commands_index = at
        return {'FINISHED'}


class EM4_OT_command_add_name(bpy.types.Operator):
    """Add a command by typing its name (e.g. from another mod)"""
    bl_idname = "em4.command_add_name"
    bl_label = "Add Command By Name"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Name")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        n = self.name.strip()
        if not n:
            return {'CANCELLED'}
        scene = context.scene
        _start_editing(scene)
        s = scene.em4_lights
        if any(c.name == n for c in s.vehicle_commands):
            return {'CANCELLED'}
        s.vehicle_commands.add().name = n
        s.commands_index = len(s.vehicle_commands) - 1
        if not is_known(n):
            self.report({'WARNING'}, "%s is not in the game or the active mod" % n)
        return {'FINISHED'}


class EM4_OT_command_remove(bpy.types.Operator):
    """Remove the selected command from the vehicle"""
    bl_idname = "em4.command_remove"
    bl_label = "Remove Command"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=-1, options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        _start_editing(scene)
        s = scene.em4_lights
        i = self.index if self.index >= 0 else s.commands_index
        if not 0 <= i < len(s.vehicle_commands):
            return {'CANCELLED'}
        s.vehicle_commands.remove(i)
        s.commands_index = min(i, len(s.vehicle_commands) - 1)
        return {'FINISHED'}


class EM4_OT_command_move(bpy.types.Operator):
    """Move the selected command (the game shows them in this order)"""
    bl_idname = "em4.command_move"
    bl_label = "Move Command"
    bl_options = {'REGISTER', 'UNDO'}

    direction: EnumProperty(items=[('UP', "Up", ""), ('DOWN', "Down", "")])

    def execute(self, context):
        scene = context.scene
        _start_editing(scene)
        s = scene.em4_lights
        i = s.commands_index
        j = i - 1 if self.direction == 'UP' else i + 1
        if not (0 <= i < len(s.vehicle_commands) and 0 <= j < len(s.vehicle_commands)):
            return {'CANCELLED'}
        s.vehicle_commands.move(i, j)
        s.commands_index = j
        return {'FINISHED'}


class EM4_OT_command_edit(bpy.types.Operator):
    """Start editing the vehicle's commands (export then writes this list)"""
    bl_idname = "em4.command_edit"
    bl_label = "Edit Commands"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _start_editing(context.scene)
        return {'FINISHED'}


class EM4_OT_command_revert(bpy.types.Operator):
    """Drop the edits: export keeps the prototype's own commands"""
    bl_idname = "em4.command_revert"
    bl_label = "Revert Commands"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        reset(context.scene)
        return {'FINISHED'}


class EM4_OT_command_refresh(bpy.types.Operator):
    """Read the game's and the mod's scripts and prototypes again (after
    adding or renaming a command script in the mod)"""
    bl_idname = "em4.command_refresh"
    bl_label = "Refresh Commands"

    def execute(self, context):
        info = scan(context.scene, refresh=True)
        mod = sum(1 for i in info.values() if "mod_script" in i)
        self.report({'INFO'}, "%d commands known, %d from mod scripts" % (len(info), mod))
        for area in context.screen.areas if context.screen else []:
            area.tag_redraw()
        return {'FINISHED'}


_UNIT_ORDER = {'VEHICLE': ('VEHICLE', 'BOTH', 'PERSON', 'MISSION', 'OTHER', 'DUMMY'),
               'PERSON': ('PERSON', 'BOTH', 'VEHICLE', 'MISSION', 'OTHER', 'DUMMY'),
               'OTHER': ('VEHICLE', 'PERSON', 'BOTH', 'MISSION', 'OTHER', 'DUMMY')}
_SERVICE_ORDER = ('GENERAL', 'AIR', 'FIRE', 'EMS', 'POLICE', 'RESCUE')


def _sort_key(scene):
    units = _UNIT_ORDER[prototype_unit(scene)]
    def key(item):
        k, name = item
        i = _cache["info"].get(name)
        if not i:
            return (len(units), 0, k)
        return (units.index(i["unit"]), _SERVICE_ORDER.index(i["service"]), k)
    return key


class EM4_OT_command_sort(bpy.types.Operator):
    """Sort the vehicle's commands by group (this unit's own commands first, then
    General, Fire, EMS, Police, Rescue). The game shows the buttons in list order"""
    bl_idname = "em4.command_sort"
    bl_label = "Sort by Group"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        scan(scene)
        _start_editing(scene)
        s = scene.em4_lights
        names = [c.name for c in s.vehicle_commands]
        order = [n for _k, n in sorted(enumerate(names), key=_sort_key(scene))]
        for i, n in enumerate(order):
            j = next(k for k in range(i, len(s.vehicle_commands)) if s.vehicle_commands[k].name == n)
            if j != i:
                s.vehicle_commands.move(j, i)
        return {'FINISHED'}


class EM4_UL_commands(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_prop, index=0):
        known = is_known(item.name)
        row = layout.row(align=True)
        split = row.split(factor=0.66, align=True)
        left = split.row(align=True)
        left.alert = not known
        left.label(text="%d  %s" % (index + 1, item.name), icon=unit_icon(item.name))
        right = split.row(align=True)
        right.active = False
        i = _cache["info"].get(item.name)
        right.label(text=dict(SERVICES)[i["service"]] if i else "unknown")


def _group_menu_class(unit, service):
    uname = dict((k, n) for k, n, _i in UNITS)[unit]

    def draw(self, context):
        scene = context.scene
        scan(scene)
        have = set(current(scene))
        layout = self.layout
        layout.operator_context = 'EXEC_DEFAULT'
        names = _cache["groups"].get((unit, service), [])
        cols = max(1, (len(names) + 24) // 25)
        flow = layout.column_flow(columns=cols) if cols > 1 else layout.column()
        for n in names:
            op = flow.operator("em4.command_add", text=n,
                               icon='CHECKMARK' if n in have else 'NONE')
            op.command = n

    return type("EM4_MT_cmd_%s_%s" % (unit, service), (bpy.types.Menu,), {
        "bl_idname": "EM4_MT_cmd_%s_%s" % (unit, service),
        "bl_label": "%s - %s" % (uname, dict(SERVICES)[service]),
        "draw": draw,
    })


_GROUP_MENUS = [_group_menu_class(u, sv) for u, _n, _i in UNITS if u != 'DUMMY'
                for sv, _s in SERVICES]


class EM4_MT_command_add(bpy.types.Menu):
    bl_idname = "EM4_MT_command_add"
    bl_label = "Add Command"

    def draw(self, context):
        scene = context.scene
        scan(scene)
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator("em4.command_add", text="Search All...", icon='VIEWZOOM')
        layout.operator("em4.command_add_name", text="Type a Name...", icon='GREASEPENCIL')
        for unit in _UNIT_ORDER[prototype_unit(scene)]:
            if unit == 'DUMMY':
                continue
            groups = [(sv, len(_cache["groups"].get((unit, sv), []))) for sv in _SERVICE_ORDER]
            groups = [(sv, n) for sv, n in groups if n]
            if not groups:
                continue
            layout.separator()
            uname, uicon = next((n, i) for k, n, i in UNITS if k == unit)
            layout.label(text=uname, icon=uicon)
            for sv, n in groups:
                layout.menu("EM4_MT_cmd_%s_%s" % (unit, sv),
                            text="%s (%d)" % (dict(SERVICES)[sv], n))


class EM4_MT_command_specials(bpy.types.Menu):
    bl_idname = "EM4_MT_command_specials"
    bl_label = "Commands"

    def draw(self, context):
        layout = self.layout
        layout.operator("em4.command_sort", icon='SORTALPHA')
        layout.operator("em4.command_add_name", icon='GREASEPENCIL')
        layout.separator()
        layout.operator("em4.command_refresh", icon='FILE_REFRESH')
        layout.operator("em4.command_revert", icon='LOOP_BACK')


def draw_commands(layout, context):
    """Commands box of the Game & Mod panel."""
    scene = context.scene
    s = scene.em4_lights
    if not (s.proto_data or s.commands_edited):
        return
    scan(scene)
    header, body = layout.panel("EM4_files_commands", default_closed=True)
    names = current(scene)
    header.label(text="Commands (%d)%s" % (len(names), ", edited" if s.commands_edited else ""),
                 icon='TOOL_SETTINGS')
    header.operator("em4.command_refresh", text="", icon='FILE_REFRESH', emboss=False)
    if not body:
        return
    if not s.commands_edited:
        col = body.column(align=True)
        for n in names:
            split = col.split(factor=0.66, align=True)
            r = split.row()
            r.alert = not is_known(n)
            r.label(text=n, icon=unit_icon(n))
            r = split.row()
            r.active = False
            i = _cache["info"].get(n)
            r.label(text=dict(SERVICES)[i["service"]] if i else "unknown")
        if not names:
            col.label(text="No commands")
        row = body.row(align=True)
        row.menu("EM4_MT_command_add", icon='ADD')
        row.operator("em4.command_edit", text="Edit", icon='GREASEPENCIL')
        body.label(text="Export keeps these as they are", icon='CHECKMARK')
        return
    row = body.row()
    row.template_list("EM4_UL_commands", "", s, "vehicle_commands", s, "commands_index", rows=6)
    col = row.column(align=True)
    col.menu("EM4_MT_command_add", text="", icon='ADD')
    col.operator("em4.command_remove", text="", icon='REMOVE')
    col.separator()
    col.menu("EM4_MT_command_specials", text="", icon='DOWNARROW_HLT')
    col.separator()
    col.operator("em4.command_move", text="", icon='TRIA_UP').direction = 'UP'
    col.operator("em4.command_move", text="", icon='TRIA_DOWN').direction = 'DOWN'
    if 0 <= s.commands_index < len(s.vehicle_commands):
        n = s.vehicle_commands[s.commands_index].name
        box = body.column(align=True)
        i = _cache["info"].get(n)
        if i is None:
            box.alert = True
            box.label(text="Not in the game or this mod", icon='ERROR')
        else:
            box.label(text=group_label(n), icon=unit_icon(n))
            src = i.get("mod_script") or i.get("game_script")
            box.label(text=("Script: " + os.path.basename(src)) if src else "Built into the game",
                      icon='FILE_SCRIPT' if src else 'BLANK1')
            pu = prototype_unit(scene)
            if pu in ('VEHICLE', 'PERSON') and i["unit"] not in (pu, 'BOTH', 'OTHER'):
                box.label(text="Usually on %ss" % i["unit"].lower(), icon='INFO')
    body.label(text="Export writes this list, in this order", icon='EXPORT')


classes = (
    EM4_OT_command_add,
    EM4_OT_command_add_name,
    EM4_OT_command_remove,
    EM4_OT_command_move,
    EM4_OT_command_edit,
    EM4_OT_command_revert,
    EM4_OT_command_refresh,
    EM4_OT_command_sort,
    EM4_UL_commands,
    *_GROUP_MENUS,
    EM4_MT_command_add,
    EM4_MT_command_specials,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
