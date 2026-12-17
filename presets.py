# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Timing presets: save the timing of a light bar (or of lights selected
together) under a name and put it on other lights - also in other .blend
files. Kept in timing_presets.json in the extension's user folder. A few
starter presets come with the add-on.

A preset: {"name", "kind" (EMERGENCY / TA), "mirror" (0 off, 1 opposite,
2 in step), "lamps": [one timing per lamp, from the left (front) end]}.
A lamp's timing: its own flash and its Multi-Flash, as the light settings
hold them."""

import json
import os

import bpy
from bpy.props import EnumProperty, StringProperty

from . import preview
from .properties import BURST_SHAPES, OFFSET_CYCLE, set_extra_flashes

PRESET_PREFIX = "PRESET:"           # BAR_PATTERN of a bar timed from a preset


# ---------------------------------------------------------------------------
# A lamp's timing as plain data
# ---------------------------------------------------------------------------

def lamp_timing(ls):
    return {"freq": round(ls.flashfreq, 4), "offs": round(ls.flashoffs, 4),
            "limit": round(ls.intensitylimit, 4), "capint": bool(ls.capint),
            "burst": ls.flash_burst, "gap": round(ls.burst_gap, 4),
            "custom": bool(ls.burst_custom),
            "extra": [[round(f.flashfreq, 4), round(f.flashoffs, 4), round(f.intensitylimit, 4)]
                      for f in ls.extra_flashes]}


def apply_lamp_timing(ls, d, shift=0.0):
    """Put a saved timing on a light, shift Flash Offset units later."""
    def later(o):
        return round((float(o) - shift) % OFFSET_CYCLE, 4)
    set_extra_flashes(ls, [(float(f), later(o), float(l)) for f, o, l in d.get("extra", [])])
    ls.flashfreq = float(d["freq"])
    ls.flashoffs = later(d["offs"])
    ls.intensitylimit = float(d["limit"])
    ls.capint = bool(d.get("capint", True))
    ls.burst_gap = float(d.get("gap", ls.burst_gap))
    ls.flash_burst = str(d.get("burst", '1'))
    ls.burst_custom = bool(d.get("custom", False))
    ls.use_pattern = False


def _flashes_dict(flashes):
    """lamp timing of [(freq, offset, limit)] (first = the light's own)."""
    (f0, o0, l0), rest = flashes[0], flashes[1:]
    return {"freq": f0, "offs": o0, "limit": l0, "capint": True,
            "burst": str(min(len(flashes), 4)), "gap": 0.16, "custom": bool(rest),
            "extra": [list(x) for x in rest]}


# ---------------------------------------------------------------------------
# Starter presets (8 lamps; stretched to any count)
# ---------------------------------------------------------------------------

def _starters():
    from .features import shape_flashes, shaped_flashes

    def burst(n_flash, on=0.06, dark=0.06):
        return [(k * (on + dark) + on / 2.0, on) for k in range(n_flash)]

    out = []

    def add(name, lamps, mirror=1, kind='EMERGENCY'):
        out.append({"name": name, "kind": kind, "mirror": mirror, "starter": True,
                    "lamps": [_flashes_dict(fl) for fl in lamps]})

    f = 1.25                                    # 1.6 s cycle
    left = shape_flashes(f, 0.0, burst(2, 0.07, 0.05))
    right = shape_flashes(f, 0.5, burst(2, 0.07, 0.05))
    add("Wig-Wag Doubles", [left] * 4 + [right] * 4)
    left = shape_flashes(f, 0.0, burst(4, 0.045, 0.045))
    right = shape_flashes(f, 0.5, burst(4, 0.045, 0.045))
    add("Quad Alternating", [left] * 4 + [right] * 4)
    a = shape_flashes(f, 0.0, burst(3, 0.05, 0.05))
    b = shape_flashes(f, 0.5, burst(3, 0.05, 0.05))
    add("Cross (Outer / Inner)", [a, a, b, b, a, a, b, b], mirror=2)
    lafd = []
    for speed, offs in ((2.40, 0.0), (2.53, 0.62), (2.61, 1.31), (2.47, 0.27)):
        lafd.append(shaped_flashes(speed, offs, BURST_SHAPES['LAFD_TRIPLE']))
    mirrored = [[(fr, round((o - 1.0) % OFFSET_CYCLE, 4), l) for fr, o, l in fl]
                for fl in reversed(lafd)]
    add("LAFD Drift", lafd + mirrored)
    add("Slow Sweep", [shape_flashes(0.8, i / 8.0, [(0.06, 0.12)]) for i in range(8)], mirror=0)
    add("Steady Burn + Flash Ends", [shape_flashes(f, 0.0, burst(3))] +
        [[(0.0, 0.0, 0.99)]] * 6 + [shape_flashes(f, 0.5, burst(3))], mirror=0)
    return out


# ---------------------------------------------------------------------------
# The preset file
# ---------------------------------------------------------------------------

_CONFIG = "em4prototypetool"
# where EM4 Prototype Tool 1.x and EM4 Blender Lights 3.x kept their presets
# (folders in Blender's config folder)
_OLD_CONFIG = ("em4prototypetool", "em4blenderlights")
_PRESET_NAME = "timing_presets.json"


def _preset_folder(create):
    """The extension's user folder: Blender keeps it when the extension is
    updated and deletes it when the extension is uninstalled. Loaded some
    other way (the test suite loads the source folder), Blender's config
    folder."""
    try:
        return bpy.utils.extension_path_user(__package__, create=create)
    except ValueError:
        return bpy.utils.user_resource('CONFIG', path=_CONFIG, create=create)


def preset_file(create=False):
    """The user's preset file. The folder is only made when a preset is saved,
    not each time the list is read. Until the first save here, the presets of
    an older version (in Blender's config folder) are read; that file is never
    changed, the next save writes all of them into the new one."""
    folder = _preset_folder(create)
    if not folder:          # Blender could not make it: never fall back to the current folder
        raise OSError("The folder for the EM4 Prototype Tool's presets could not be made")
    path = os.path.join(folder, _PRESET_NAME)
    if not create and not os.path.isfile(path):
        for old in _OLD_CONFIG:
            od = bpy.utils.user_resource('CONFIG', path=old)
            if od and os.path.isfile(os.path.join(od, _PRESET_NAME)):
                return os.path.join(od, _PRESET_NAME)
    return path


def _valid_lamp(d):
    try:
        float(d["freq"]), float(d["offs"]), float(d["limit"])
        for f, o, l in d.get("extra", []):
            float(f), float(o), float(l)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False
    return True


def user_presets():
    """The presets saved in the user's config folder (a damaged file or
    entry is left out, never an error)."""
    try:
        with open(preset_file(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    presets = data.get("presets", []) if isinstance(data, dict) else []
    if not isinstance(presets, list):
        return []
    return [p for p in presets
            if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"].strip()
            and isinstance(p.get("lamps"), list) and p["lamps"]
            and all(isinstance(d, dict) and _valid_lamp(d) for d in p["lamps"])]


def _write(presets):
    path = preset_file(create=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "presets": presets}, fh, indent=1)
    os.replace(tmp, path)


def all_presets():
    mine = user_presets()
    names = {p["name"] for p in mine}
    return mine + [p for p in _starters() if p["name"] not in names]


def find_preset(name):
    for p in all_presets():
        if p["name"] == name:
            return p
    return None


_ITEMS = []         # enum items must stay referenced while Blender uses them


def _preset_items(_self, _context):
    _ITEMS[:] = [(p["name"], p["name"], "%d lamps%s" % (len(p["lamps"]),
                                                        ", comes with the add-on"
                                                        if p.get("starter") else ""))
                 for p in all_presets()] or [('NONE', "(none)", "")]
    return _ITEMS


_MINE = []


def _mine_items(_self, _context):
    _MINE[:] = [(p["name"], p["name"], "") for p in user_presets()] or [('NONE', "(none)", "")]
    return _MINE


# ---------------------------------------------------------------------------
# Putting a preset on lamps
# ---------------------------------------------------------------------------

def preset_index(n_src, n, i, mirror):
    """Which lamp of a preset of n_src lamps lamp i of n gets (and whether it
    is a right-half lamp taking a left lamp's timing mirrored)."""
    if n_src == 1 or n == 1:
        return 0
    if mirror:
        h_src, h = (n_src + 1) // 2, (n + 1) // 2
        k = i if i < h else n - 1 - i
        j = round(k * (h_src - 1) / max(h - 1, 1)) if h > 1 else 0
        j = min(j, h_src - 1)
        if n % 2 and i == n // 2 and n_src % 2:
            return n_src // 2
        return j if i < h else n_src - 1 - j
    return round(i * (n_src - 1) / (n - 1))


def apply_preset(g, preset):
    """Time the lamps of a BarGroup from a preset."""
    from .features import BAR_MIRROR, _sync_parts, group_as_bar
    lamps = preset["lamps"]
    mirror = int(preset.get("mirror", 0))
    for i, rep in enumerate(g.reps):
        apply_lamp_timing(rep.light_settings, lamps[preset_index(len(lamps), g.n, i, mirror)])
    _sync_parts(g.units)
    kind = preset.get("kind", 'EMERGENCY')
    group_as_bar(g, kind, PRESET_PREFIX + preset["name"], 0)
    for o in g.lights():
        o[BAR_MIRROR] = mirror if kind == 'EMERGENCY' else 0


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class EM4_OT_timing_preset_apply(bpy.types.Operator):
    """Put a saved timing on the light bar or the lights selected together. A preset made for another number of lamps is stretched to fit (pairs stay pairs)"""
    bl_idname = "em4.timing_preset_apply"
    bl_label = "Apply Timing Preset"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(name="Preset", items=_preset_items)

    @classmethod
    def poll(cls, context):
        from .features import _group_poll
        return _group_poll(context)

    def execute(self, context):
        from .features import bar_group
        g = bar_group(context)
        p = find_preset(self.preset)
        if g is None or p is None:
            self.report({'ERROR'}, "No such preset")
            return {'CANCELLED'}
        try:
            apply_preset(g, p)
        except (KeyError, TypeError, ValueError) as exc:
            self.report({'ERROR'}, "The preset '%s' is damaged: %s" % (p.get("name", "?"), exc))
            return {'CANCELLED'}
        preview._tag_redraw()
        self.report({'INFO'}, "'%s' (%d lamps) on %d lamps" % (p["name"], len(p["lamps"]), g.n))
        return {'FINISHED'}


class EM4_OT_timing_preset_save(bpy.types.Operator):
    """Save the timing of the light bar (or the lights selected together) as a preset, for any .blend file"""
    bl_idname = "em4.timing_preset_save"
    bl_label = "Save Timing Preset"

    name: StringProperty(name="Name", default="")

    @classmethod
    def poll(cls, context):
        from .features import _group_poll
        return _group_poll(context)

    def invoke(self, context, event):
        from .features import BAR_PATTERN, bar_group
        g = bar_group(context)
        if not self.name and g is not None:
            pat = g.active.get(BAR_PATTERN, "") if g.bar_id is not None else ""
            self.name = pat[len(PRESET_PREFIX):] if pat.startswith(PRESET_PREFIX) else \
                "My Bar (%d lamps)" % g.n
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        from .features import BAR_MIRROR, bar_group
        g = bar_group(context)
        name = self.name.strip()
        if g is None or not name:
            self.report({'ERROR'}, "Give the preset a name")
            return {'CANCELLED'}
        kind = g.kind if g.bar_id is not None else 'EMERGENCY'
        mirror = int(g.active.get(BAR_MIRROR, 0)) if g.bar_id is not None else 0
        p = {"name": name, "kind": kind, "mirror": mirror,
             "lamps": [lamp_timing(r.light_settings) for r in g.reps]}
        mine = [q for q in user_presets() if q["name"] != name]
        replaced = len(mine) < len(user_presets())
        try:
            _write(mine + [p])
        except OSError as exc:
            self.report({'ERROR'}, "Could not save the preset: %s" % exc)
            return {'CANCELLED'}
        self.report({'INFO'}, "%s preset '%s' (%d lamps) in %s" % (
            "Replaced" if replaced else "Saved", name, g.n, preset_file()))
        return {'FINISHED'}


class EM4_OT_timing_preset_delete(bpy.types.Operator):
    """Delete one of your saved timing presets (the ones that come with the add-on stay)"""
    bl_idname = "em4.timing_preset_delete"
    bl_label = "Delete Timing Preset"

    preset: EnumProperty(name="Preset", items=_mine_items)

    @classmethod
    def poll(cls, context):
        return bool(user_presets())

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        mine = user_presets()
        left = [q for q in mine if q["name"] != self.preset]
        if len(left) == len(mine):
            return {'CANCELLED'}
        try:
            _write(left)
        except OSError as exc:
            self.report({'ERROR'}, "Could not change the preset file: %s" % exc)
            return {'CANCELLED'}
        self.report({'INFO'}, "Deleted preset '%s'" % self.preset)
        return {'FINISHED'}


def draw_presets(layout):
    row = layout.row(align=True)
    row.operator_menu_enum("em4.timing_preset_apply", "preset", text="Timing Preset",
                           icon='PRESET')
    row.operator("em4.timing_preset_save", text="", icon='ADD')
    row.operator_menu_enum("em4.timing_preset_delete", "preset", text="", icon='REMOVE')


classes = (
    EM4_OT_timing_preset_apply,
    EM4_OT_timing_preset_save,
    EM4_OT_timing_preset_delete,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
