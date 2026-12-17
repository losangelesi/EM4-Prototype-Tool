# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Workbench tools for working on prototypes outside the game editor:
#   - corona textures grouped by colour (with thumbnails)
#   - Dark Scene: see the lights at night, the model stays faintly visible
#   - Check Prototype: one report of everything the game would trip over
#   - Children, Doors & Wheels: listed, checked and shown in the viewport
#   - Backups: a copy before every write, listed with Restore

import os
import re
import shutil
import time

import blf
import bpy
import gpu
from bpy.props import BoolProperty, IntProperty, PointerProperty, StringProperty
from bpy.utils import previews as _bpy_previews
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector

from . import gamedata
from .properties import alert_label

# ---------------------------------------------------------------------------
# Corona textures by colour
# ---------------------------------------------------------------------------

COLORS = [
    ('RED', "Red", ("red", "rot")),
    ('WHITE', "White", ("white", "weiss", "clear")),
    ('YELLOW', "Yellow", ("yellow", "gelb")),
    ('BLUE', "Blue", ("blue", "blau")),
    ('GREEN', "Green", ("green", "gruen")),
    ('AMBER', "Amber", ("amber", "orange")),
    ('PURPLE', "Purple", ("purple", "violet", "magenta")),
    ('OTHER', "Other", ()),
]
COLOR_NAMES = {k: n for k, n, _w in COLORS}


def corona_color(name):
    """Colour group of a corona texture, from its file name."""
    low = os.path.splitext(name.lower())[0]
    for key, _n, words in COLORS:
        if any(w in low for w in words):
            return key
    return 'OTHER'


COLOR_ORDER = {k: i for i, (k, _n, _w) in enumerate(COLORS)}


def color_of_rgb(rgb):
    """Colour group of a light colour (hue)."""
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*rgb[:3])
    if s < 0.25 or v < 0.05:
        return 'WHITE'
    h *= 360.0
    if h < 15 or h >= 330:
        return 'RED'
    if h < 45:
        return 'AMBER'
    if h < 70:
        return 'YELLOW'
    if h < 170:
        return 'GREEN'
    if h < 260:
        return 'BLUE'
    return 'PURPLE'


def light_color(ls):
    """Colour group of a light: its corona texture's colour (what you see in
    the game), else its Light Color."""
    from .properties import texture_name
    if ls.showcorona:
        c = corona_color(texture_name(ls, "coronatex_name"))
        if c != 'OTHER':
            return c
    return color_of_rgb(ls.lightcolor)


def corona_groups(scene):
    """[(colour key, [texture names])] of the corona textures found."""
    groups = {}
    for name, _src in gamedata.list_textures(gamedata.CORONA, scene):
        groups.setdefault(corona_color(name), []).append(name)
    return [(k, groups[k]) for k, _n, _w in COLORS if k in groups]


_previews = None


def texture_icon(kind, name, scene=None):
    """icon_value of a texture thumbnail (0 when it can't be loaded)."""
    global _previews
    if _previews is None:
        _previews = _bpy_previews.new()
    key = "%s:%s" % (kind, name.lower())
    if key in _previews:
        return _previews[key].icon_id
    path = gamedata.find_texture(kind, name, scene)
    if not path:
        return 0
    try:
        return _previews.load(key, path, 'IMAGE').icon_id
    except (RuntimeError, KeyError):
        return 0


class EM4_MT_corona_colors(bpy.types.Menu):
    """Corona textures of the game and the mod, one column per colour"""
    bl_idname = "EM4_MT_corona_colors"
    bl_label = "Corona Textures by Colour"

    def draw(self, context):
        layout = self.layout
        groups = corona_groups(context.scene)
        if not groups:
            alert_label(layout, "No corona textures found - set the game / mod folder")
            return
        cur = ""
        ob = context.object
        if ob is not None:
            from .properties import texture_name
            cur = texture_name(ob.light_settings, "coronatex_name").lower()
        flow = layout.grid_flow(row_major=False, columns=len(groups), even_columns=True)
        for key, names in groups:
            col = flow.column(align=True)
            col.label(text="%s (%d)" % (COLOR_NAMES[key], len(names)))
            col.separator()
            for n in names:
                ic = texture_icon(gamedata.CORONA, n, context.scene)
                label = os.path.splitext(n)[0]
                if n.lower() == cur:
                    op = col.operator("em4.pick_texture", text=label, icon='CHECKMARK',
                                      depress=True)
                elif ic:
                    op = col.operator("em4.pick_texture", text=label, icon_value=ic)
                else:
                    op = col.operator("em4.pick_texture", text=label, icon='BLANK1')
                op.prop = "coronatex_name"
                op.name = n


# ---------------------------------------------------------------------------
# Lightmaps by look
# ---------------------------------------------------------------------------

LIGHTMAP_GROUPS = (
    ("Beams & Half Glows", ("semicircle.tga", "headlight.tga", "headlight2.tga",
                            "spotlight.tga", "tunnel.tga")),
    ("Round Glows", ("circle_bold.tga", "circle.tga", "circle_small.tga",
                     "lightmap0_nos3tc.tga", "lightmap5_rhc.tga")),
    ("Even & Other", ("rectangle.tga", "rectangle2.tga", "lightmap2_nos3tc.tga",
                      "lightcinema_nos3tc.tga", "rectangle3.tga")),
)


class EM4_MT_lightmaps(bpy.types.Menu):
    """The game's lightmaps by look (hover one for what it does), and the mod's own"""
    bl_idname = "EM4_MT_lightmaps"
    bl_label = "Lightmaps by Look"

    def draw(self, context):
        from .properties import LIGHTMAP_INFO, texture_name
        layout = self.layout
        cur = ""
        ob = context.object
        if ob is not None:
            cur = texture_name(ob.light_settings, "lightmap_name").lower()
        found = [n for n, _src in gamedata.list_textures(gamedata.LIGHTMAP, context.scene)]
        others = sorted((n for n in found if n.lower() not in LIGHTMAP_INFO), key=str.lower)
        groups = list(LIGHTMAP_GROUPS) + ([("Mod / Other", tuple(others))] if others else [])
        flow = layout.grid_flow(row_major=False, columns=len(groups), even_columns=True)
        for title, names in groups:
            col = flow.column(align=True)
            col.label(text=title)
            col.separator()
            for n in names:
                look = LIGHTMAP_INFO.get(n.lower(), ("",))[0]
                label = os.path.splitext(n)[0] + (" - " + look if look else "")
                ic = texture_icon(gamedata.LIGHTMAP, n, context.scene)
                if n.lower() == cur:
                    op = col.operator("em4.pick_texture", text=label, icon='CHECKMARK',
                                      depress=True)
                elif ic:
                    op = col.operator("em4.pick_texture", text=label, icon_value=ic)
                else:
                    op = col.operator("em4.pick_texture", text=label, icon='BLANK1')
                op.prop = "lightmap_name"
                op.name = n
        if not found:
            alert_label(layout, "Lightmaps not found - set the game / mod folder for pictures")


# ---------------------------------------------------------------------------
# Dark Scene (drawn by the preview, see preview._draw)
# ---------------------------------------------------------------------------

def draw_dark(alpha):
    """Darken everything drawn so far (the model, the grid); the lights are
    drawn on top afterwards."""
    sh = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
        gpu.matrix.load_identity()
        gpu.matrix.load_projection_matrix(Matrix.Identity(4))
        pts = [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, -1, 0), (1, 1, 0), (-1, 1, 0)]
        sh.uniform_float("color", (0.0, 0.0, 0.015, alpha))
        batch_for_shader(sh, 'TRIS', {"pos": pts}).draw(sh)


def dark_update(self, context):
    if self.dark:
        self.enable = True          # the lights are drawn by the preview
        self.night = True
    from .preview import _tag_redraw
    _tag_redraw()


def draw_header_toggle(self, context):
    p = getattr(context.scene, "em4_preview", None)
    if p is None:
        return
    row = self.layout.row(align=True)
    row.prop(p, "dark", text="", icon='HIDE_ON' if p.dark else 'LIGHT_SUN')
    row.prop(p, "screenshot", text="", icon='RESTRICT_RENDER_OFF')


# ---------------------------------------------------------------------------
# Children, doors, wheels, superstructures of the kept prototype
# ---------------------------------------------------------------------------

CHILD_GROUPS = [("Children", "Child", 'OBJECT_DATA', (0.2, 0.85, 1.0, 1.0)),
                ("Doors", "Door", 'MOD_SOLIDIFY', (1.0, 0.85, 0.2, 1.0)),
                ("Wheels", "Wheel", 'MESH_CIRCLE', (0.75, 0.75, 0.75, 1.0)),
                ("Superstructures", "Superstructure", 'MOD_BUILD', (1.0, 0.4, 0.9, 1.0))]
_child_cache = {"key": None, "items": []}


def children(scene):
    """[{group, name, file, pos (game), rot (3x3 rows)}] of the kept prototype."""
    s = scene.em4_lights
    key = hash(s.proto_data) if s.proto_data else None
    if _child_cache["key"] != key:
        items = []
        if key is not None:
            from .export_e4p import kept_prototype
            kept = kept_prototype(scene)
            proto = next((r for r in kept[1] if r.name == "Prototype"), None) if kept else None
            for node_name, label, _icon, _col in CHILD_GROUPS:
                node = proto.child(node_name) if proto is not None else None
                for c in (node.children if node is not None else []):
                    f = str(c.get("Filename", "") or "")
                    try:
                        r = [float(x) for x in str(c.get("Rotation", "")).split()]
                    except ValueError:
                        r = []
                    if len(r) != 9:
                        r = [1, 0, 0, 0, 1, 0, 0, 0, 1]
                    items.append({
                        "group": node_name, "label": label,
                        "name": str(c.get("Name", "") or "") or os.path.splitext(os.path.basename(f))[0],
                        "file": f,
                        "pos": (float(c.get("PosX", 0.0) or 0.0), float(c.get("PosY", 0.0) or 0.0),
                                float(c.get("PosZ", 0.0) or 0.0)),
                        "rot": [r[0:3], r[3:6], r[6:9]],
                    })
        _child_cache.update(key=key, items=items)
    return _child_cache["items"]


def child_location(scene, item):
    from .gamedata import GameSpace
    return GameSpace.from_scene(scene).to_blender(item["pos"])


def _child_axes(space, item):
    """Blender directions of the child's own x / y / z axes."""
    o = space.to_blender((0, 0, 0))
    rows = item["rot"]
    cols = [(rows[0][i], rows[1][i], rows[2][i]) for i in range(3)]
    return [(space.to_blender(c) - o) for c in cols]


def _shot(scene):
    """Screenshot Mode of the Live Preview: no helper drawings."""
    p = getattr(scene, "em4_preview", None)
    return p is not None and p.screenshot


def draw_children_3d():
    context = bpy.context
    scene = context.scene
    b = getattr(scene, "em4_bench", None) if scene else None
    if b is None or not b.show_children or not scene.em4_lights.proto_data or _shot(scene):
        return
    items = children(scene)
    if not items:
        return
    from .parts import PART_TAG, PARTS_COLLECTION
    col = bpy.data.collections.get(PARTS_COLLECTION)
    if col is not None and any(o.get(PART_TAG) not in (None, "Geom") for o in col.objects):
        return          # Show Parts made them: their own axes show (the names are drawn)
    from .gamedata import GameSpace
    space = GameSpace.from_scene(scene)
    size = space.length_to_blender(25.0)
    pos, col = [], []
    colors = {g: c for g, _l, _i, c in CHILD_GROUPS}
    for it in items:
        p = space.to_blender(it["pos"])
        c = colors[it["group"]]
        for i, a in enumerate(_child_axes(space, it)):
            a = a.normalized() * size if a.length > 1e-9 else Vector((0, 0, 0))
            shade = (c[0] * (1.0 - 0.25 * i), c[1] * (1.0 - 0.25 * i), c[2] * (1.0 - 0.25 * i), 1.0)
            pos += [p - a * 0.35, p + a]
            col += [shade, shade]
    sh = gpu.shader.from_builtin('SMOOTH_COLOR')
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    gpu.state.line_width_set(2.0)
    batch_for_shader(sh, 'LINES', {"pos": pos, "color": col}).draw(sh)
    gpu.state.line_width_set(1.0)
    gpu.state.blend_set('NONE')


def draw_children_labels():
    context = bpy.context
    scene = context.scene
    b = getattr(scene, "em4_bench", None) if scene else None
    if b is None or not b.show_children or not scene.em4_lights.proto_data or _shot(scene):
        return
    region, rv3d = context.region, context.region_data
    if region is None or rv3d is None:
        return
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from .gamedata import GameSpace
    space = GameSpace.from_scene(scene)
    colors = {g: c for g, _l, _i, c in CHILD_GROUPS}
    font = 0
    blf.size(font, 11)
    for it in children(scene):
        p2 = location_3d_to_region_2d(region, rv3d, space.to_blender(it["pos"]))
        if p2 is None:
            continue
        c = colors[it["group"]]
        blf.color(font, c[0], c[1], c[2], 0.95)
        blf.position(font, p2.x + 6, p2.y + 4, 0)
        blf.draw(font, "%s: %s" % (it["label"], it["name"]))


class EM4_OT_child_cursor(bpy.types.Operator):
    """Put the 3D cursor on this child (add a light there with Shift+A, or use
    Clone and Mirror's 3D Cursor option)"""
    bl_idname = "em4.child_cursor"
    bl_label = "3D Cursor to Child"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty()

    def execute(self, context):
        items = children(context.scene)
        if not 0 <= self.index < len(items):
            return {'CANCELLED'}
        context.scene.cursor.location = child_location(context.scene, items[self.index])
        return {'FINISHED'}


def draw_children(layout, context):
    scene = context.scene
    if not scene.em4_lights.proto_data:
        return
    items = children(scene)
    if not items:
        return
    from .protoattrs import path_ok
    missing = [it for it in items if not path_ok(it["file"], scene)]
    h, body = layout.panel("EM4_files_children", default_closed=True)
    h.label(text="Children, Doors & Wheels (%d)%s" % (len(items), ", %d missing" % len(missing)
                                                         if missing else ""),
            icon='OUTLINER' if not missing else 'ERROR')
    h.prop(scene.em4_bench, "show_children", text="", icon='HIDE_OFF' if scene.em4_bench.show_children
           else 'HIDE_ON', emboss=False)
    if not body:
        return
    icons = {g: i for g, _l, i, _c in CHILD_GROUPS}
    col = body.column(align=True)
    for i, it in enumerate(items):
        row = col.row(align=True)
        ok = path_ok(it["file"], scene)
        row.alert = not ok
        row.label(text=it["name"], icon=icons[it["group"]] if ok else 'ERROR')
        sub = row.row()
        sub.active = False
        sub.label(text=it["label"])
        row.operator("em4.child_cursor", text="", icon='PIVOT_CURSOR', emboss=False).index = i
    if missing:
        body.label(text="Red: the prototype file is not in the mod or the game", icon='INFO')
    body.prop(scene.em4_bench, "show_children", text="Show in Viewport")


# ---------------------------------------------------------------------------
# Backups
# ---------------------------------------------------------------------------

_STAMP = re.compile(r'\.(\d{8}-\d{6})\.bak$', re.I)


def make_backup(path, keep=None):
    """Copy a file before it is written: '<file>.bak' once (the original) and
    '<file>.<date-time>.bak' each time, the newest 'keep' of those kept.
    Returns the copy made (or '')."""
    if not os.path.isfile(path):
        return ""
    if keep is None:
        b = getattr(bpy.context.scene, "em4_bench", None)
        keep = b.keep_backups if b is not None else 10
    first = path + ".bak"
    made = ""
    if not os.path.exists(first):
        shutil.copy2(path, first)
        made = first
    if keep > 0:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        p = "%s.%s.bak" % (path, stamp)
        n = 1
        while os.path.exists(p):
            p = "%s.%s-%d.bak" % (path, stamp, n)
            n += 1
        shutil.copy2(path, p)
        made = made or p
        old = [b for b in _list_backups(path)
               if _STAMP.search(b) or re.search(r'\.\d{8}-\d{6}-\d+\.bak$', b)]
        for b in old[keep:]:
            try:
                os.remove(b)
            except OSError:
                pass
    _backup_cache.clear()
    return made


# file -> (its folder's date, when listed, its backups): the Files panel
# lists them at every redraw. Listed again when the folder changes (a file
# added or removed), after BACKUP_RECHECK seconds, and after make_backup.
_backup_cache = {}
BACKUP_RECHECK = 2.0


def backups(path):
    """Backups of a file, newest first (the original '.bak' last)."""
    try:
        stamp = os.stat(os.path.dirname(path)).st_mtime_ns
    except OSError:
        return []
    key = os.path.normcase(os.path.abspath(path))
    now = time.monotonic()
    hit = _backup_cache.get(key)
    if hit is not None and hit[0] == stamp and now - hit[1] < BACKUP_RECHECK:
        return list(hit[2])
    out = _list_backups(path)
    if key not in _backup_cache and len(_backup_cache) >= 32:
        _backup_cache.clear()
    _backup_cache[key] = (stamp, now, out)
    return list(out)


def _list_backups(path):
    """backups, read from the folder now."""
    d, base = os.path.split(path)
    try:
        names = os.listdir(d)
    except OSError:
        return []
    low = base.lower() + "."
    out = [os.path.join(d, n) for n in names if n.lower().startswith(low) and n.lower().endswith(".bak")]
    stamped = sorted((p for p in out if not p.lower().endswith(base.lower() + ".bak")),
                     key=lambda p: os.path.getmtime(p), reverse=True)
    first = [p for p in out if p.lower().endswith(base.lower() + ".bak")]
    return stamped + first


_info_cache = {}


def backup_info(path):
    """Short description: date and what is in it."""
    try:
        st = os.stat(path)
    except OSError:
        return "?"
    key = (path, st.st_mtime_ns)
    if key not in _info_cache:
        when = time.strftime("%d %b %H:%M", time.localtime(st.st_mtime))
        what = ""
        if ".e4p" in path.lower():
            try:
                from . import e4pfile
                _p, roots = e4pfile.load(path)
                proto = next((r for r in roots if r.name == "Prototype"), None)
                if proto is not None:
                    lights = proto.child("lights")
                    cmds = proto.child("commands")
                    what = "%d lights, %d commands" % (
                        sum(1 for c in lights.children if c.name == "light") if lights else 0,
                        len(cmds.children) if cmds else 0)
            except Exception:
                what = "unreadable"
        elif path.lower().endswith(".xml.bak") or ".xml." in path.lower():
            try:
                from . import unitfile
                v = unitfile.parse(unitfile._read(path)[0]) or {}
                what = "%s seats, %s places, speed %s" % (v.get("space"), v.get("loadspace"), v.get("speed"))
            except Exception:
                what = "unreadable"
        tag = "original" if not _STAMP.search(path) and not re.search(r'\d{8}-\d{6}', path) else ""
        _info_cache[key] = "%s%s  %s" % (when, " (original)" if tag else "", what)
    return _info_cache[key]


class EM4_OT_backup_restore(bpy.types.Operator):
    """Put this backup back in place of the file (the current file is backed up
    first, so this can be undone the same way)"""
    bl_idname = "em4.backup_restore"
    bl_label = "Restore Backup"
    bl_options = {'REGISTER'}

    path: StringProperty(options={'HIDDEN'})
    target: StringProperty(options={'HIDDEN'})

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title="Restore %s?" % os.path.basename(self.target),
            message="From %s" % backup_info(self.path), confirm_text="Restore")

    def execute(self, context):
        if not (os.path.isfile(self.path) and self.target):
            self.report({'ERROR'}, "Backup not found")
            return {'CANCELLED'}
        try:
            make_backup(self.target)
            shutil.copy2(self.path, self.target)
        except OSError as exc:
            self.report({'ERROR'}, "Could not restore %s: %s" % (os.path.basename(self.target), exc))
            return {'CANCELLED'}
        scene = context.scene
        msg = "Restored %s" % os.path.basename(self.target)
        if self.target.lower().endswith(".e4p"):
            if os.path.normcase(self.target) == os.path.normcase(scene.em4_lights.proto_file):
                from .export_e4p import remember_prototype
                remember_prototype(scene, self.target)
            msg += " - the lights in Blender are unchanged (Import Lights to load the restored ones)"
        else:
            from . import unitfile
            unitfile.clear_caches()
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_backup_folder(bpy.types.Operator):
    """Open the folder with the file and its backups"""
    bl_idname = "em4.backup_folder"
    bl_label = "Open Folder"

    path: StringProperty(options={'HIDDEN'})

    def execute(self, context):
        if self.path:
            bpy.ops.wm.path_open(filepath=os.path.dirname(self.path))
        return {'FINISHED'}


def _backup_rows(col, target, limit=8):
    bs = backups(target)
    if not bs:
        col.label(text="No backups yet", icon='BLANK1')
        return
    for p in bs[:limit]:
        row = col.row(align=True)
        row.label(text=backup_info(p), icon='FILE_BACKUP')
        op = row.operator("em4.backup_restore", text="", icon='RECOVER_LAST')
        op.path, op.target = p, target
    if len(bs) > limit:
        col.label(text="... %d more" % (len(bs) - limit), icon='BLANK1')


def draw_backups(layout, context):
    scene = context.scene
    s = scene.em4_lights
    target = s.proto_file
    if not target:
        return
    from . import unitfile
    upath, editable = unitfile.find(scene) if s.proto_data else ("", False)
    n = len(backups(target)) + (len(backups(upath)) if upath else 0)
    h, body = layout.panel("EM4_files_backups", default_closed=True)
    h.label(text="Backups (%d)" % n, icon='FILE_BACKUP')
    if not body:
        return
    row = body.row(align=True)
    row.label(text=os.path.basename(target), icon='FILE_3D')
    row.operator("em4.backup_folder", text="", icon='FILEBROWSER', emboss=False).path = target
    _backup_rows(body.column(align=True), target)
    if upath and editable:
        row = body.row(align=True)
        row.label(text="unit.xml", icon='FILE')
        row.operator("em4.backup_folder", text="", icon='FILEBROWSER', emboss=False).path = upath
        _backup_rows(body.column(align=True), upath)
    col = body.column()
    col.use_property_split = True
    col.use_property_decorate = False
    col.prop(scene.em4_bench, "keep_backups")


# ---------------------------------------------------------------------------
# Check Prototype
# ---------------------------------------------------------------------------

_report = {"items": [], "when": ""}
SECTIONS = [("LIGHTS", "Lights"), ("TEXTURES", "Textures"), ("EXPORT", "Export"),
            ("PROTOTYPE", "Prototype"), ("CHILDREN", "Children"), ("COMMANDS", "Commands"),
            ("UNIT", "Unit File"), ("PENDING", "Not Written Yet")]


def run_checks(context):
    """[(level, section, text, object name or '')]; level ERROR / WARN / INFO."""
    from . import commands as CM, export_e4p as X, features as F, protoattrs as PA, unitfile as U
    from .properties import texture_name
    scene = context.scene
    s = scene.em4_lights
    out = []
    space = F._space(context)
    lights = F._scene_lights(context)
    if not lights:
        out.append(('WARN', 'LIGHTS', "No EM4 lights in the scene", ""))
    doubled = F._doubled(context, space)
    folders = bool(gamedata.game_folder() or gamedata.mod_folder(scene))
    hidden = [o for o in lights if not o.visible_get()]
    if hidden:
        out.append(('WARN', 'LIGHTS', "%d light%s hidden in the viewport - hidden lights are "
                    "not exported" % (len(hidden), "" if len(hidden) == 1 else "s"), "",
                    'UNHIDE'))
    from .shapes import shape_changed
    from .lighttools import duplicate_faces, duplicate_lights
    copies = {}
    for dup, orig in duplicate_lights(lights, space):
        copies[dup.name] = orig.name
        out.append(('WARN', 'LIGHTS', "%s: an exact copy of %s (same polygons, corona and "
                    "settings) - drawn twice as bright" % (dup.name, orig.name), dup.name,
                    'DELETE_COPY'))
    for ob in F.doubled_coronas(lights, space):
        if ob.name in copies:
            continue                     # the whole light is a copy: see above
        out.append(('WARN', 'LIGHTS', "%s: corona drawn twice - another light with the same "
                    "colour and timing has its corona at the same spot" % ob.name, ob.name,
                    'CORONA_OFF'))
    for ob in lights:
        if ob.name not in copies and ob.visible_get():
            n = len(duplicate_faces(ob, space))
            if n:
                out.append(('WARN', 'LIGHTS', "%s: %d polygon%s there twice (drawn on top of "
                            "each other)" % (ob.name, n, "" if n == 1 else "s"), ob.name,
                            'DEDUPE_FACES'))
        for p in F.light_problems(ob, space, doubled):
            out.append(('WARN', 'LIGHTS', "%s: %s" % (ob.name, p), ob.name, _fix_for(p)))
        ls = ob.light_settings
        if ob.type == 'MESH' and ls.showpoly and ob.data.polygons and ls.poly_source is None:
            out.append(('INFO', 'LIGHTS', "%s: does not know the model it was made from "
                        "(Made From) - Recalculate Polygons can't use it" % ob.name, ob.name,
                        'FIND_SOURCE'))
        if ob.type == 'MESH' and shape_changed(ob):
            out.append(('INFO', 'LIGHTS', "%s: scaled or edited since it was made from the "
                        "model - Recalculate keeps its new shape" % ob.name, ob.name, 'KEEP_SHAPE'))
        if not folders:
            continue
        for prop, kind, used in (("coronatex_name", gamedata.CORONA, ls.showcorona and ls.corona > 0),
                                 ("lightmap_name", gamedata.LIGHTMAP, ls.radiate)):
            n = texture_name(ls, prop)
            if used and n and not gamedata.find_texture(kind, n, scene):
                out.append(('ERROR', 'TEXTURES', "%s: %s not in the mod or the game" % (ob.name, n),
                            ob.name))
    if lights:
        try:
            st = X.check_lights(context)
            for w in st.warnings:
                out.append(('WARN', 'EXPORT', w, ""))
        except Exception as exc:
            out.append(('ERROR', 'EXPORT', "Export check failed: %s" % exc, ""))
    if not folders:
        out.append(('WARN', 'TEXTURES', "Set the game folder (Game & Mod) to check textures and files",
                    ""))
    if s.proto_data:
        kind = PA.unit_kind(scene)
        for f in PA.FIELDS.values():
            if f.path and (f.unit == 'ALL' or f.unit == kind):
                v = str(PA.current(scene, f.key))
                if v and not PA.path_ok(v, scene):
                    out.append(('ERROR', 'PROTOTYPE', "%s not found: %s" % (f.label, v), ""))
        here = gamedata.prototype_path_for(s.proto_file) if s.proto_file else ""
        own = PA._orig_cache.get("path", "")
        if here and own and here.lower() != own.lower():
            out.append(('INFO', 'PROTOTYPE', "Its own path is %s - export sets it to %s" % (own, here), ""))
        # what the editor and the game need (prototype.game_checks)
        from . import prototype as P
        kept = X.kept_prototype(scene)
        proto = next((r for r in kept[1] if r.name == "Prototype"), None) if kept else None
        if proto is not None:
            for lvl, t in P.game_checks(proto, here or kept[0], s.proto_file, scene):
                if lvl == 'OK' or t.startswith("The path stored"):
                    continue
                out.append(('ERROR' if lvl == 'ERROR' else 'WARN', 'PROTOTYPE', t, ""))
        for it in children(scene):
            if not PA.path_ok(it["file"], scene):
                out.append(('ERROR', 'CHILDREN', "%s %s: %s not found" % (it["label"], it["name"],
                                                                            it["file"]), ""))
        if proto is not None:
            # door, wheel and ID settings the game and the editor need
            from .parts import part_checks, is_house
            for lvl, t in part_checks(proto, is_house(scene)):
                out.append((lvl, 'CHILDREN', t, ""))
        CM.scan(scene)
        for n in CM.current(scene):
            if not CM.is_known(n):
                out.append(('WARN', 'COMMANDS', "%s is not a command of the game or the mod" % n, ""))
        if kind == 'VEHICLE' and int(PA.current(scene, "TaskType")) != 0:
            upath, editable = U.find(scene)
            if not upath:
                out.append(('WARN', 'UNIT', "No unit.xml uses this prototype - it can't be bought "
                            "or sent in the game", ""))
            else:
                seats = U.current(scene, "space")
                crew = U.current(scene, "crew")
                if seats is not None and U.crew_total(crew) > seats:
                    out.append(('ERROR', 'UNIT', "Crew %d does not fit %d seats"
                                % (U.crew_total(crew), seats), ""))
                known = set(U.unit_ids("Personnel", scene))
                for uid, _n in crew:
                    if known and uid not in known:
                        out.append(('WARN', 'UNIT', "Crew %s is not a Units/Personnel id" % uid, ""))
                known = set(U.unit_ids("Equipment", scene))
                for uid in U.current(scene, "equipment"):
                    if known and uid not in known:
                        out.append(('WARN', 'UNIT', "Equipment %s is not a Units/Equipment id" % uid, ""))
        e = PA.edits(scene)
        n_set = sum(1 for k in e if not k.startswith("unit."))
        n_unit = sum(1 for k in e if k.startswith("unit."))
        if n_set:
            out.append(('INFO', 'PENDING', "%d prototype settings changed - Export writes them" % n_set, ""))
        if n_unit:
            out.append(('INFO', 'PENDING', "%d unit file changes - Export or Save Unit File writes them"
                        % n_unit, ""))
        if s.commands_edited:
            out.append(('INFO', 'PENDING', "Commands changed - Export writes them", ""))
        from .parts import pending as parts_pending
        n_parts = parts_pending(scene)
        if n_parts:
            out.append(('INFO', 'PENDING', "%d Prototype Parts change%s - Export (Keep Prototype) "
                        "writes them" % (n_parts, "" if n_parts == 1 else "s"), ""))
    else:
        out.append(('INFO', 'PROTOTYPE', "No prototype imported: only the lights were checked", ""))
    seen, uniq = set(), []
    for it in out:
        if it[2] not in seen:
            seen.add(it[2])
            uniq.append(tuple(it) + ("",) * (5 - len(it)))
    return uniq


def _fix_for(problem):
    """The fix for a light problem text, '' when there is none to do safely."""
    for start, fix in (("corona on but Corona Size 0", 'CORONA_SIZE'),
                       ("no corona, polygon or radiation", 'SHOW_CORONA'),
                       ("radiates twice", 'RAD_OFF'),
                       ("mirror pair broken", 'UNLINK'),
                       ("Bright Light: the game draws its polygons", 'BRIGHT_OFF'),
                       ("radiation of ", 'RAD_RECT'),
                       ("radiation area skewed", 'RAD_RECT')):
        if problem.startswith(start):
            return fix
    return ""


FIX_LABELS = {
    'CORONA_SIZE': "Corona Size like the others",
    'SHOW_CORONA': "Show its corona",
    'RAD_OFF': "Radiation off on this one",
    'UNLINK': "Unlink the pair",
    'UNHIDE': "Unhide all lights",
    'CORONA_OFF': "Corona off on this one",
    'FIND_SOURCE': "Find the model (Made From)",
    'KEEP_SHAPE': "Lay its shape onto the model now",
    'DEDUPE_FACES': "Remove the polygons there twice",
    'DELETE_COPY': "Delete this copy (Undo brings it back)",
    'BRIGHT_OFF': "Bright Light off",
    'RAD_RECT': "Make its radiation one rectangle",
}
SAFE_FIXES = {'CORONA_SIZE', 'SHOW_CORONA', 'RAD_OFF', 'UNLINK', 'UNHIDE', 'CORONA_OFF',
              'FIND_SOURCE', 'DEDUPE_FACES', 'BRIGHT_OFF'}


def _typical_corona(context, skip=None):
    from . import features as F
    sizes = sorted(o.light_settings.corona for o in F._scene_lights(context)
                   if o != skip and o.light_settings.showcorona and o.light_settings.corona > 0)
    return sizes[len(sizes) // 2] if sizes else 10.0


def apply_fix(context, fix, name):
    """Do one fix; returns a short text of what was done, or ''."""
    from . import features as F
    ob = context.scene.objects.get(name) if name else None
    space = F._space(context)
    if fix == 'UNHIDE':
        n = 0
        for o in F._scene_lights(context):
            if o.hide_get():
                o.hide_set(False)
                n += 1
            o.hide_viewport = False
        return "%d lights shown" % n
    if ob is None:
        return ""
    ls = ob.light_settings
    if fix == 'CORONA_SIZE':
        ls.corona = _typical_corona(context, ob)
        return "%s: Corona Size %.1f" % (ob.name, ls.corona)
    if fix == 'SHOW_CORONA':
        ls.showcorona = True
        if ls.corona <= 0.0:
            ls.corona = _typical_corona(context, ob)
        return "%s: corona on" % ob.name
    if fix == 'RAD_OFF':
        if ob.name in F._doubled(context, space):     # the other one may be fixed already
            ls.radiate = False
            return "%s: radiation off" % ob.name
        return ""
    if fix == 'CORONA_OFF':
        if ob in F.doubled_coronas(F._scene_lights(context), space):
            ls.showcorona = False
            return "%s: corona off" % ob.name
        return ""
    if fix == 'UNLINK':
        F.clear_pair(ob)
        return "%s: pair unlinked" % ob.name
    if fix == 'BRIGHT_OFF':
        if ls.brightlight:
            ls.brightlight = False
            return "%s: Bright Light off" % ob.name
        return ""
    if fix == 'FIND_SOURCE':
        from .shapes import guess_source
        src, faces, info = guess_source(context, ob, space, 6.0, 12.0)
        if src is not None:
            ls.poly_source = src
            return "%s: made from '%s'" % (ob.name, src.name)
        return ""
    if fix == 'DEDUPE_FACES':
        from .lighttools import duplicate_faces, remove_faces
        n = remove_faces(ob, duplicate_faces(ob, space)) if ob.type == 'MESH' else 0
        return "%s: %d polygon%s there twice removed" % (ob.name, n, "" if n == 1 else "s")             if n else ""
    if fix == 'DELETE_COPY':
        from .lighttools import _delete_light, _reindex, duplicate_lights
        if any(d == ob for d, _o in duplicate_lights(F._scene_lights(context), space)):
            name = ob.name
            _reindex(_delete_light(ob))
            return "%s: copy deleted" % name
        return ""
    if fix == 'RAD_RECT':
        from .operators import _store_radiation
        from .properties import radiation_points, radiation_problem, texture_name
        pts = radiation_points(ls)
        if not ls.radiate or not radiation_problem(pts):
            return ""
        _store_radiation(ob, ls, F.fit_rectangle(space, ob, pts,
                                                 texture_name(ls, "lightmap_name")))
        return "%s: radiation made one rectangle" % ob.name
    if fix == 'KEEP_SHAPE':
        if context.mode != 'OBJECT' or ob.type != 'MESH':
            return ""
        from .operators import recalc_light
        level, _msg = recalc_light(context, ob, 'SHAPE')
        return "%s: shape laid onto the model" % ob.name if level == 'INFO' else ""
    return ""


class EM4_OT_check_fix(bpy.types.Operator):
    """Fix this problem (or every problem that can be fixed safely), then check again"""
    bl_idname = "em4.check_fix"
    bl_label = "Fix"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    fix: StringProperty()
    name: StringProperty()
    all_safe: BoolProperty(default=False)

    def execute(self, context):
        done = []
        if self.all_safe:
            # a fix can show another problem (a corona size given to one of two
            # lights at the same spot): again until nothing changes
            tried = set()
            for _round in range(4):
                n0 = len(done)
                for it in run_checks(context):
                    key = (it[4], it[3])
                    if it[4] in SAFE_FIXES and key not in tried:
                        tried.add(key)
                        t = apply_fix(context, it[4], it[3])
                        if t:
                            done.append(t)
                if len(done) == n0:
                    break
        else:
            t = apply_fix(context, self.fix, self.name)
            if t:
                done.append(t)
        _report["items"] = run_checks(context)
        _report["when"] = time.strftime("%H:%M:%S")
        from . import preview
        preview._tag_redraw()
        self.report({'INFO'} if done else {'WARNING'},
                    ("Fixed: " + "; ".join(done[:6]) + (" ..." if len(done) > 6 else ""))
                    if done else "Nothing to fix")
        return {'FINISHED'}


class EM4_OT_select_light(bpy.types.Operator):
    """Select this light"""
    bl_idname = "em4.select_light"
    bl_label = "Select Light"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: StringProperty()

    def execute(self, context):
        ob = context.scene.objects.get(self.name)
        if ob is None or context.mode != 'OBJECT':
            return {'CANCELLED'}
        for o in context.selected_objects:
            o.select_set(False)
        if ob.visible_get():
            ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


class EM4_OT_check_prototype(bpy.types.Operator):
    """Check everything the game would trip over: lights, textures, model and
    child files, commands, the unit file (seats, crew, equipment) and what is
    not written yet"""
    bl_idname = "em4.check_prototype"
    bl_label = "Check Prototype"

    def invoke(self, context, event):
        _report["items"] = run_checks(context)
        _report["when"] = time.strftime("%H:%M:%S")
        return context.window_manager.invoke_popup(self, width=560)

    def execute(self, context):
        _report["items"] = run_checks(context)
        items = _report["items"]
        n_err = sum(1 for i in items if i[0] == 'ERROR')
        n_warn = sum(1 for i in items if i[0] == 'WARN')
        self.report({'WARNING'} if n_err or n_warn else {'INFO'},
                    "%d errors, %d warnings" % (n_err, n_warn))
        return {'FINISHED'}

    def draw(self, context):
        draw_report(self.layout)


def draw_report(layout):
    items = _report["items"]
    n_err = sum(1 for i in items if i[0] == 'ERROR')
    n_warn = sum(1 for i in items if i[0] == 'WARN')
    layout.label(text="Check Prototype: %d errors, %d warnings" % (n_err, n_warn),
                 icon='ERROR' if n_err else ('INFO' if n_warn else 'CHECKMARK'))
    if not n_err and not n_warn:
        layout.label(text="Nothing the game would trip over", icon='CHECKMARK')
    n_fix = sum(1 for i in items if len(i) > 4 and i[4] in SAFE_FIXES)
    if n_fix:
        op = layout.operator("em4.check_fix", text="Fix All Safe (%d)" % n_fix, icon='TOOL_SETTINGS')
        op.all_safe = True
    icons = {'ERROR': 'CANCEL', 'WARN': 'ERROR', 'INFO': 'INFO'}
    for key, title in SECTIONS:
        rows = [i for i in items if i[1] == key]
        if not rows:
            continue
        box = layout.box()
        box.label(text=title)
        col = box.column(align=True)
        for it in rows:
            level, _sec, text, obname = it[:4]
            fix = it[4] if len(it) > 4 else ""
            row = col.row(align=True)
            row.alert = level == 'ERROR'
            row.label(text=text, icon=icons[level])
            if fix:
                op = row.operator("em4.check_fix", text="", icon='TOOL_SETTINGS')
                op.fix, op.name = fix, obname
            if obname:
                row.operator("em4.select_light", text="", icon='RESTRICT_SELECT_OFF').name = obname


# ---------------------------------------------------------------------------
# Export order and renames: every light keeps the number of when it was
# added (Order), and references by name follow a rename
# ---------------------------------------------------------------------------

_names = {}            # session_uid -> name


def _renamed(old, ob):
    from .features import ROT_OF
    from .properties import RADIATION_TAG
    for o in bpy.data.objects:
        if o.get(ROT_OF) == old:
            o[ROT_OF] = ob.name
        if o.get(RADIATION_TAG) == old and getattr(ob, "light_settings", None) is not None \
                and ob.light_settings.radiation_obj == o:
            o[RADIATION_TAG] = ob.name
    from . import preview
    preview._poly_cache.pop(old, None)


def maintain():
    """Follow renames and give new / copied lights the next Order number."""
    try:
        objs = list(bpy.data.objects)
    except AttributeError:
        return None
    for o in objs:
        old = _names.get(o.session_uid)
        if old is not None and old != o.name:
            _renamed(old, o)
    _names.clear()
    _names.update({o.session_uid: o.name for o in objs})
    lights = [o for o in objs if o.library is None and getattr(o, "light_settings", None)
              is not None and o.light_settings.enable]
    from .export_e4p import _natural_key
    seen, need = set(), []
    for o in sorted(lights, key=lambda o: (o.light_settings.light_index or 1 << 30, o.session_uid)):
        i = o.light_settings.light_index
        if i <= 0 or i in seen:
            need.append(o)
        else:
            seen.add(i)
    if need:
        top = max(seen, default=0)
        # lights from before 2.x keep their name order, copies come last
        for o in sorted(need, key=lambda o: (o.light_settings.light_index > 0,
                                             _natural_key(o.name), o.session_uid)):
            top += 1
            o.light_settings.light_index = top
    return None


def _schedule(*_args):
    # asks the timer itself, not a flag: opening a file drops waiting timers
    if not bpy.app.timers.is_registered(maintain):
        bpy.app.timers.register(maintain, first_interval=0.0)


@bpy.app.handlers.persistent
def _on_depsgraph(scene, depsgraph):
    for u in depsgraph.updates:
        if isinstance(u.id, bpy.types.Object) or isinstance(u.id, bpy.types.Scene):
            _schedule()
            return


_msg_owner = object()


def _subscribe():
    bpy.msgbus.clear_by_owner(_msg_owner)
    bpy.msgbus.subscribe_rna(key=(bpy.types.Object, "name"), owner=_msg_owner, args=(),
                             notify=_schedule)


@bpy.app.handlers.persistent
def _on_load(_dummy=None):
    _names.clear()
    _subscribe()
    _schedule()


class EM4_OT_manager_apply_order(bpy.types.Operator):
    """Make the export order (Order, the light ids in the file) follow the list
    as it is sorted now - e.g. sort by Colour, then apply. Lights the list
    hides keep their place"""
    bl_idname = "em4.manager_apply_order"
    bl_label = "Use as Export Order"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from .features import manager_sorted
        shown = manager_sorted(context)
        slots = sorted(o.light_settings.light_index for o in shown)
        for o, i in zip(shown, slots):
            o.light_settings.light_index = i
        self.report({'INFO'}, "Export order set for %d lights" % len(shown))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Settings, registration
# ---------------------------------------------------------------------------

def _show_children_update(self, context):
    from .parts import show_part_kind
    show_part_kind(context, 'CHILDREN', self.show_children)
    _redraw_views()


def _show_physics_update(self, context):
    from .parts import show_part_kind
    show_part_kind(context, 'PHYSICS', self.show_physics)
    _redraw_views()


class EM4BenchSettings(bpy.types.PropertyGroup):
    show_children: BoolProperty(
        name="Show Children", default=False,
        description="Show the prototype's children, doors, wheels and superstructures in the "
                    "3D view: their axes and names, and the parts Show Parts made with their "
                    "models (off hides them all), e.g. to place lights next to a door or rotor",
        update=_show_children_update)
    show_physics: BoolProperty(
        name="Show Physics", default=True,
        description="Show the physics boxes Show Parts made (off hides them; the children "
                    "stay)",
        update=_show_physics_update)
    keep_backups: IntProperty(
        name="Keep Backups", default=10, min=0, max=100,
        description="Dated backups kept of each prototype / unit file written (the original "
                    ".bak is always kept). 0: only the original")


def _redraw_views():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'VIEW_3D':
                a.tag_redraw()


classes = (
    EM4_MT_corona_colors,
    EM4_MT_lightmaps,
    EM4_OT_manager_apply_order,
    EM4_OT_child_cursor,
    EM4_OT_backup_restore,
    EM4_OT_backup_folder,
    EM4_OT_select_light,
    EM4_OT_check_prototype,
    EM4_OT_check_fix,
    EM4BenchSettings,
)
_handles = []


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.em4_bench = PointerProperty(type=EM4BenchSettings)
    _handles.append(bpy.types.SpaceView3D.draw_handler_add(draw_children_3d, (), 'WINDOW', 'POST_VIEW'))
    _handles.append(bpy.types.SpaceView3D.draw_handler_add(draw_children_labels, (), 'WINDOW',
                                                           'POST_PIXEL'))
    bpy.types.VIEW3D_HT_header.append(draw_header_toggle)
    bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)
    bpy.app.handlers.load_post.append(_on_load)
    _subscribe()
    _schedule()


def unregister():
    global _previews
    for lst, fn in ((bpy.app.handlers.depsgraph_update_post, _on_depsgraph),
                    (bpy.app.handlers.load_post, _on_load)):
        if fn in lst:
            lst.remove(fn)
    bpy.msgbus.clear_by_owner(_msg_owner)
    if bpy.app.timers.is_registered(maintain):
        bpy.app.timers.unregister(maintain)
    bpy.types.VIEW3D_HT_header.remove(draw_header_toggle)
    for h in _handles:
        bpy.types.SpaceView3D.draw_handler_remove(h, 'WINDOW')
    _handles.clear()
    if _previews is not None:
        _bpy_previews.remove(_previews)
        _previews = None
    del bpy.types.Scene.em4_bench
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
