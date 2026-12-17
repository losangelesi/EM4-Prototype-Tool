# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Sidebar panels: 3D Viewport > N panel > "EM4 Light".

import os

import bpy

from . import gamedata
from .properties import alert_label
from .properties import (
    POS_PROPS, RADIATION_TAG, TEXTURE_PROPS, corner_count, plane_owner,
    radiation_pieces, radiation_plane, radiation_points,
    lightmap_info, radiation_problem, texture_name,
)


def _old_addon_enabled(context):
    return "io_scene_e4p" in context.preferences.addons


def _compact():
    p = gamedata.prefs()
    return bool(p is not None and p.ui_compact)


def _section(layout, idname, title, icon, default_closed=False):
    """A part of the light panel that folds away (Blender remembers it is
    open or closed). Returns the layout to draw into, or None while closed."""
    if hasattr(layout, "panel"):
        header, body = layout.panel(idname, default_closed=default_closed)
        header.label(text=title, icon=icon)
        return body
    box = layout.box()
    box.label(text=title, icon=icon)
    return box


def _wrap(text, width=58):
    """Split a long message into lines for labels (at '; ' and spaces)."""
    out = []
    for part in str(text or "").split("; "):
        line = ""
        for word in part.split(" "):
            if line and len(line) + 1 + len(word) > width:
                out.append(line)
                line = "   " + word
            else:
                line = (line + " " + word) if line else word
        if line:
            out.append(line)
    return out


def _draw_last_export(layout, context):
    """Last Export: what the last export wrote, its warnings and the game
    checks of the file (kept in the scene until the next export)."""
    from . import export_e4p
    rep = export_e4p.last_report(context.scene)
    if rep is None:
        return
    ok = bool(rep.get("ok"))
    warns = [w for w in rep.get("warnings") or [] if w]
    checks = [c for c in rep.get("checks") or [] if isinstance(c, list) and len(c) == 2]
    bad = [t for lvl, t in checks if lvl in ('ERROR', 'WARNING')]
    if not ok:
        title, icon = "Last Export: failed", 'CANCEL'
    elif warns or bad:
        n = len(warns) + len([t for t in bad if t not in warns])
        title, icon = "Last Export: %d warning%s" % (n, "" if n == 1 else "s"), 'ERROR'
    else:
        title, icon = "Last Export: OK", 'CHECKMARK'
    body = _section(layout, "em4_files_last_export", title, icon, default_closed=ok)
    if not body:
        return
    row = body.row(align=True)
    row.label(text="%s  %s" % (os.path.basename(rep.get("file", "")) or "?", rep.get("time", "")),
              icon='FILE')
    row.operator("em4.clear_last_export", text="", icon='X')
    col = body.column(align=True)
    col.alert = not ok
    for i, line in enumerate(_wrap(rep.get("message", ""))[:12]):
        col.label(text=line, icon=('INFO' if ok else 'CANCEL') if i == 0 else 'BLANK1')
    if warns:
        col = body.column(align=True)
        for w in warns[:12]:
            for i, line in enumerate(_wrap(w)):
                col.label(text=line, icon='ERROR' if i == 0 else 'BLANK1')
    if checks:
        col = body.column(align=True)
        col.label(text="Game checks:")
        icons = {'OK': 'CHECKMARK', 'WARNING': 'ERROR', 'ERROR': 'CANCEL'}
        for lvl, t in checks[:20]:
            if lvl == 'WARNING' and t in warns:
                continue                 # shown above
            for i, line in enumerate(_wrap(t)):
                col.label(text=line, icon=icons.get(lvl, 'DOT') if i == 0 else 'BLANK1')


def _type_name(ls):
    try:
        return ls.bl_rna.properties["lighttype"].enum_items[ls.lighttype].name
    except (KeyError, AttributeError):
        return ls.lighttype


def _texture_row(layout, ls, name_prop, label):
    kind = TEXTURE_PROPS[name_prop][2]
    row = layout.row(align=True)
    row.prop(ls, name_prop, text=label)
    op = row.operator("em4.pick_texture", text="", icon='VIEWZOOM')
    op.prop = name_prop
    if name_prop == "coronatex_name":
        row.menu("EM4_MT_corona_colors", text="", icon='COLOR')
    elif name_prop == "lightmap_name":
        row.menu("EM4_MT_lightmaps", text="", icon='IMAGE_DATA')
        look = lightmap_info(texture_name(ls, name_prop))[0]
        if look:
            layout.label(text=look[0].upper() + look[1:], icon='BLANK1')
    name = getattr(ls, name_prop).strip()
    if name and (gamedata.game_folder() or gamedata.mod_folder()) \
            and not gamedata.find_texture(kind, name):
        alert_label(layout, "'%s' not found in the mod / game" % name)


def _part_row(layout, part):
    """Copy / Paste buttons for the flashing or the corona."""
    from .operators import _clipboard
    row = layout.row(align=True)
    label = "Flashing" if part == 'FLASH' else "Corona"
    row.operator("em4.copy_part", text="Copy " + label, icon='COPYDOWN').part = part
    sub = row.row(align=True)
    sub.enabled = _clipboard.get("part_" + part) is not None
    sub.operator("em4.paste_part", text="Paste " + label, icon='PASTEDOWN').part = part


def _poly_info(layout, context, ob):
    """How the faces of this light will look in the game file."""
    from . import preview
    from .gamedata import GameSpace
    from .polygons import Limits
    lim = Limits.from_scene(context.scene).for_object(ob)
    try:
        polys, st = preview.light_polygons(ob, context.evaluated_depsgraph_get(),
                                           GameSpace.from_scene(context.scene), lim)
    except Exception as e:   # never break the panel
        alert_label(layout, "Polygon check failed: %s" % e)
        return
    n_lights = max(1, (len(polys) + lim.max_polys - 1) // lim.max_polys)
    col = layout.column(align=True)
    col.label(text="%d faces -> %d game polygons (max %d points)"
              % (st.faces, len(polys), st.max_points), icon='INFO')
    if st.split_faces:
        col.label(text="%d curved / concave / large faces split" % st.split_faces)
    if st.skipped_faces:
        alert_label(col, "%d faces too small or broken, skipped" % st.skipped_faces)
    if n_lights > 1:
        col.label(text="Exported as %d lights of max %d polygons:" % (n_lights, lim.max_polys))
        col.label(text="1 lit + %d polygon-only (no corona / radiation)" % (n_lights - 1))
    if lim.key() != Limits.from_scene(context.scene).key():
        col.label(text="Game file limits kept (%d points, %d polygons)" % (lim.max_points, lim.max_polys))
    if not polys:
        alert_label(col, "No polygon will be exported")


_summary_cache = {}


def _draw_kept_prototype(layout, context):
    """What export keeps: the prototype remembered from import / last export."""
    from . import export_e4p
    s = context.scene.em4_lights
    if not s.proto_data:
        # 2.9: keep a prototype without importing its lights (3.0: or find it
        # by name)
        row = layout.row(align=True)
        row.operator("em4.load_prototype", text="Load Prototype...", icon='FILEBROWSER')
        row.operator("em4.load_prototype_search", text="", icon='VIEWZOOM')
        return
    key = hash(s.proto_data)
    info = _summary_cache.get(key)
    if info is None:
        kept = export_e4p.kept_prototype(context.scene)
        info = export_e4p.prototype_summary(kept[1]) if kept else None
        _summary_cache.clear()
        _summary_cache[key] = info or {}
    box = layout.box()
    col = box.column(align=True)
    row = col.row(align=True)
    row.label(text="Prototype: %s" % os.path.basename(s.proto_file), icon='FILE_3D')
    row.operator("em4.update_prototype", text="", icon='FILE_REFRESH')
    row.operator("em4.load_prototype", text="", icon='FILEBROWSER')
    row.operator("em4.load_prototype_search", text="", icon='VIEWZOOM')
    row.operator("em4.forget_prototype", text="", icon='X')
    if export_e4p.file_changed(context.scene):
        sub = col.column(align=True)
        sub.alert = True
        sub.label(text="The file changed (game editor?)", icon='ERROR')
        sub.operator("em4.update_prototype", icon='FILE_REFRESH')
    from .vehicle import draw_auto_update
    draw_auto_update(col, context)
    if not info:
        col.alert = True
        col.label(text="Kept copy unreadable - import again", icon='ERROR')
        return
    from .protoattrs import vehicle_type_label
    from .parts import pending as parts_pending
    if info.get("person"):
        col.label(text="%s (person)" % info["name"])
    elif info["tasktype"] is not None:
        col.label(text="%s, %s" % (info["name"], vehicle_type_label(info["tasktype"])))
    else:
        col.label(text=info["name"])
    col.label(text="%d children, %d animations%s" % (
        info["children"], info["animations"], ", physics" if info["physics"] else ""))
    col.label(text="Export keeps all of this", icon='CHECKMARK')
    parts = ["lights"] + (["commands"] if s.commands_edited else []) + \
        (["settings"] if s.proto_edits else []) + \
        (["parts"] if parts_pending(context.scene) else [])
    col.label(text="Only %s change" % (", ".join(parts[:-1]) + " and " + parts[-1]
                                       if len(parts) > 1 else parts[0]), icon='BLANK1')
    if s.proto_file and not os.path.isfile(s.proto_file):
        col.label(text="File moved or deleted - export rebuilds it from the copy", icon='INFO')


class EM4_PT_files(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_em4bl_files"
    bl_label = "Game & Mod"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM4 Light"

    def draw(self, context):
        from .protoattrs import draw_scope
        with draw_scope(context.scene):
            EM4_PT_files._draw(self, context)       # any self with a layout

    def _draw(self, context):
        layout = self.layout
        s = context.scene.em4_lights
        prefs = gamedata.prefs()

        if _old_addon_enabled(context):
            box = layout.box()
            box.alert = True
            box.label(text="Disable the old 'Emergency4 (.e4p)' add-on", icon='ERROR')
            box.label(text="(Preferences > Add-ons) - both use the same settings")

        # the buttons used every time first
        col = layout.column(align=True)
        row = col.row(align=True)
        row.scale_y = 1.2
        row.operator("import_scene.em4_lights", text="Import Lights...", icon='IMPORT')
        row.operator("export_scene.em4_lights", text="Export Lights...", icon='EXPORT')
        row = col.row(align=True)
        row.operator("export_scene.em4_lights", text="New Prototype...",
                     icon='FILE_NEW').mode = 'NEW'
        row.operator("em4.check_prototype", text="Check", icon='CHECKMARK')
        col.operator("em4.auto_rig", text="Auto Light Rig...", icon='OUTLINER_OB_LIGHT')
        from .vehicle import draw_vehicle_buttons
        draw_vehicle_buttons(col, context)
        _draw_last_export(layout, context)

        problem = not gamedata.game_folder() or (s.mod_folder and not gamedata.mod_folder(context.scene))
        body = _section(layout, "em4_files_folders", "Folders & Scale", 'FILE_FOLDER',
                        default_closed=not problem)
        if body:
            col = body.column(align=True)
            if prefs is not None:
                row = col.row(align=True)
                row.prop(prefs, "game_folder", text="Game")
                row.operator("em4.detect_game_folder", text="", icon='VIEWZOOM')
                if not prefs.game_folder and gamedata.game_folder():
                    col.label(text="Found: " + gamedata.game_folder(), icon='CHECKMARK')
            row = col.row(align=True)
            row.prop(s, "mod_folder", text="Mod")
            row.operator("em4.pick_mod", text="", icon='DOWNARROW_HLT').target = 'SCENE'
            pmod = "" if s.mod_folder else gamedata.prototype_mod_folder(context.scene)
            if pmod:
                col.label(text="The prototype's mod: " + os.path.basename(pmod), icon='CHECKMARK')
            col = body.column(align=True)
            col.use_property_split = True
            col.use_property_decorate = False
            col.prop(s, "model_scale")
            row = col.row(align=True)
            row.prop(s, "axis_forward", text="Forward / Up")
            row.prop(s, "axis_up", text="")
            header, sub = body.panel("EM4_files_limits", default_closed=True)
            header.label(text="Polygon Limits")
            if sub:
                sub.use_property_split = True
                sub.use_property_decorate = False
                from .operators import draw_limits
                draw_limits(sub, s)
            body.operator("em4.refresh", icon='FILE_REFRESH')
        if not gamedata.game_folder():
            alert_label(layout, "Set the Emergency 4 folder (Folders & Scale)")
        elif s.mod_folder and not gamedata.mod_folder(context.scene):
            alert_label(layout, "Mod folder not found")
        elif gamedata.mod_folder(context.scene) and not gamedata.prototype_dirs(context.scene):
            layout.label(text="No Prototypes folder in this mod", icon='INFO')

        _draw_kept_prototype(layout, context)
        from .protoattrs import draw_proto_settings
        draw_proto_settings(layout, context)
        from .commands import draw_commands
        draw_commands(layout, context)
        from . import workbench
        workbench.draw_children(layout, context)
        from .parts import draw_parts
        draw_parts(layout, context)
        workbench.draw_backups(layout, context)

        body = _section(layout, "em4_files_tools", "Light Checks", 'CHECKMARK',
                        default_closed=True)
        if body:
            body.operator("em4.check_lights", icon='CHECKMARK')
            body.operator("em4.clean_duplicates", text="Clean Duplicates...", icon='TRASH')
            body.operator("em4.fix_double_radiation", text="Fix Double Radiation",
                          icon='LIGHT_SPOT')


def _pair_box(layout, ob):
    """Mirror pair made by Clone and Mirror (Link Pair)."""
    from .features import PAIR_ID, PAIR_OFFSET, pair_partner
    if PAIR_ID not in ob:
        return
    box = layout.box()
    other = pair_partner(ob)
    row = box.row(align=True)
    if other is None:
        row.alert = True
        row.label(text="Mirror partner deleted or copied", icon='ERROR')
    else:
        row.label(text="Mirrored with '%s'" % other.name, icon='MOD_MIRROR')
    row.operator("em4.pair_unlink", text="", icon='UNLINKED')
    if other is not None:
        off = float(ob.get(PAIR_OFFSET, 0.0))
        box.label(text="Changes here go to the partner too" + (
            " (flash offset %+g)" % off if off else ""))
        box.operator("em4.pair_sync", icon='FILE_REFRESH')


def _can_enable(ob):
    """True for the objects the light panel offers the light settings for
    (its header checkbox): meshes and empties in Object Mode, not a light's
    radiation plane."""
    return (ob is not None and ob.type in {'MESH', 'EMPTY'} and ob.mode == 'OBJECT'
            and not (ob.type == 'MESH' and ob.get(RADIATION_TAG) is not None
                     and plane_owner(ob) is not None))


class EM4_PT_light(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_em4bl_light"
    bl_label = "Emergency 4 Light"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM4 Light"

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def draw_header(self, context):
        # Blender's rule: the checkbox every setting depends on goes in the header
        ob = context.active_object
        if _can_enable(ob):
            self.layout.prop(ob.light_settings, "enable", text="")

    def draw_header_preset(self, context):
        ob = context.active_object
        pr = gamedata.prefs()
        if pr is not None and _can_enable(ob) and ob.light_settings.enable:
            self.layout.prop(pr, "ui_compact", text="", emboss=False,
                             icon='FULLSCREEN_EXIT' if pr.ui_compact else 'FULLSCREEN_ENTER')

    def draw(self, context):
        ob = context.active_object
        layout = self.layout
        lt = ob.light_settings

        if ob.mode == 'EDIT' and ob.type == 'MESH' and ob.get(RADIATION_TAG) is not None:
            owner = plane_owner(ob)
            if owner is not None:
                import bmesh
                n = len(bmesh.from_edit_mesh(ob.data).verts)
                box = layout.box()
                box.label(text="Radiation plane of '%s'" % owner.name, icon='LIGHT_SPOT')
                if 3 <= n <= 8:
                    row = box.row(align=True)
                    row.label(text="Corners: %d" % n)
                    row.operator("em4.radiation_remove_corner", text="", icon='REMOVE')
                    row.operator("em4.radiation_add_corner", text="", icon='ADD')
                    box.label(text="+ adds on the selected edge / after the selected corner")
                    box.label(text="- removes the selected corner")
                else:
                    box.alert = True
                    box.label(text="%d corners: radiation needs 3 - 8" % n, icon='ERROR')
                    box.label(text="'%s' keeps its last corners until this is fixed" % owner.name)
                return
        if ob.mode == 'EDIT':
            if ob.type == 'MESH' and lt.enable:
                # editing a light's own polygons: its pattern stays at hand
                box = layout.box()
                box.label(text="Flashing of '%s'" % ob.name, icon='TIME')
                from .features import draw_pattern_row
                draw_pattern_row(box, lt)
                from .properties import flash_lines
                for i, line in enumerate(flash_lines(lt)):
                    box.label(text=line, icon='LIGHT' if i == 0 else 'BLANK1')
            if ob.type == 'MESH':
                layout.label(text="Copy selected faces into a new light:")
                layout.prop(lt, "rip_lighttype")
                layout.prop(lt, "rip_decimateAngle")
                row = layout.row(align=True)
                row.prop(lt, "rip_simplify")
                row.prop(lt, "corona_inside", text="Corona Inside")
                if lt.corona_inside:
                    layout.prop(lt, "corona_depth", text="Corona Depth")
                layout.operator("em4.rip_to_light", icon='LIGHT')
                layout.separator()
                layout.label(text="Or cut the selected faces into lamps:")
                layout.operator("em4.build_lightbar", icon='MESH_PLANE')
            else:
                layout.label(text="Switch to Object Mode")
            return
        if ob.mode != 'OBJECT':
            layout.label(text="Switch to Object Mode")
            return

        owner = (plane_owner(ob) if ob.type == 'MESH' and ob.get(RADIATION_TAG) is not None
                 else None)
        if owner is not None and ob.mode == 'OBJECT':
            box = layout.box()
            box.label(text="Radiation plane of '%s'" % owner.name, icon='LIGHT_SPOT')
            box.label(text="Move / rotate / scale it, or edit its corners (3 - 8)")
            pts = radiation_points(owner.light_settings)
            row = box.row(align=True)
            row.label(text="Corners: %d" % len(pts))
            row.operator("em4.radiation_remove_corner", text="", icon='REMOVE')
            row.operator("em4.radiation_add_corner", text="", icon='ADD')
            box.operator("em4.apply_radiation", icon='CHECKMARK')
            return
        if ob.type not in {'MESH', 'EMPTY'}:
            layout.label(text="Only meshes and empties can be EM4 lights", icon='INFO')
            return
        from .operators import _clipboard
        if not lt.enable:
            # the header checkbox, as a big button while this is no light yet
            layout.prop(lt, "enable", text="Make Emergency 4 Light", toggle=1, icon='LIGHT')
            if _clipboard["settings"] is not None:
                # quickest way to make a new light: take the settings of one copied before
                layout.operator("em4.paste_light_settings",
                                text="Paste Settings From '%s'" % _clipboard["settings_from"],
                                icon='PASTEDOWN')
            if ob.type == 'MESH':
                layout.operator("em4.build_lightbar", text="Build Light Bar From This Mesh",
                                icon='MESH_PLANE')
            from .features import ROT_ON, draw_rotator
            if ROT_ON in ob:
                draw_rotator(layout.box(), ob)
            return
        layout.use_property_split = True
        layout.use_property_decorate = False
        compact = _compact()

        if ob.type == 'EMPTY':
            layout.label(text="Corona-only light (no polygons)", icon='INFO')

        body = _section(layout, "em4_sec_light", "Light: " + _type_name(lt), 'LIGHT')
        if body:
            row = body.row(align=True)
            row.operator("em4.duplicate_light", icon='DUPLICATE')
            row.operator("em4.mirror_light", icon='MOD_MIRROR')
            if not compact:
                row = body.row(align=True)
                row.operator("em4.copy_settings", icon='COPYDOWN')
                row = body.row(align=True)
                row.operator("em4.copy_light_settings", icon='COPYDOWN')
                row.operator("em4.paste_light_settings", icon='PASTEDOWN')
            from .properties import other_selected_lights
            n_sel = len(other_selected_lights(ob))
            if n_sel:
                body.label(text="Type, visibility and Show change all %d selected lights"
                           % (n_sel + 1), icon='RESTRICT_SELECT_OFF')
            row = body.row(align=True)
            row.prop(lt, "edit_lighttype")
            row.operator("em4.load_preset", text="", icon='PRESET')
            body.prop(lt, "edit_lightvis")
            col = body.column(heading="Show")
            col.prop(lt, "edit_showcorona", text="Corona")
            col.prop(lt, "edit_showpoly", text="Polygon")
            col.prop(lt, "edit_radiate", text="Radiation")
            if not compact:
                col = body.column(heading="Options")
                col.prop(lt, "fakevol")
                col.prop(lt, "polydarken")
                col.prop(lt, "brightlight")
            from .properties import bright_problem
            if bright_problem(lt, ob.type == 'MESH' and lt.showpoly and len(ob.data.polygons) > 0):
                alert_label(body, "Bright Light: the game won't show these polygons")
            if not compact:
                body.prop(lt, "burnstatus")

        _pair_box(layout, ob)
        from .features import (BAR_KIND_ITEMS, bar_group, draw_bar_box, draw_body_lighting,
                               is_body_lighting)
        g = bar_group(context)
        # lamps spread over the vehicle: the group is body lighting, its
        # buttons first
        as_body = is_body_lighting(g, gamedata.GameSpace.from_scene(context.scene))
        if g is not None:
            if as_body:
                title = "Body Lighting: %d lamps" % g.n
            elif g.bar_id is None:
                title = "Lights Together: %d lamps" % g.n
            else:
                title = "%s: %d lamps" % (dict((k, n) for k, n, _d in BAR_KIND_ITEMS)[g.kind], g.n)
            body = _section(layout, "em4_sec_bar", title, 'AUTO' if as_body else 'LIGHT_AREA')
            if body:
                if as_body:
                    draw_body_lighting(body, context, boxed=False)
                    body.separator()
                    body.label(text="Timing together:", icon='TIME')
                draw_bar_box(body, context, boxed=False)
        if not as_body:
            body = _section(layout, "em4_sec_body", "Body Lighting", 'AUTO')
            if body:
                draw_body_lighting(body, context, boxed=False)

        body = _section(layout, "em4_sec_corona", "Corona", 'LIGHT_SUN')
        if body:
            _texture_row(body, lt, "coronatex_name", "Texture")
            from .properties import other_selected_lights
            n_sel = len(other_selected_lights(ob))
            if n_sel:
                body.label(text="Size and colours change all %d selected lights" % (n_sel + 1),
                           icon='RESTRICT_SELECT_OFF')
                body.prop(lt, "edit_look_color")
            row = body.row(align=True)
            row.prop(lt, "edit_corona")
            row.operator("em4.corona_auto", text="Auto")
            body.prop(lt, "edit_lightcolor")
            if not compact:
                _part_row(body, 'CORONA')
            row = body.row(align=True)
            row.operator("em4.corona_to_cursor", icon='PIVOT_CURSOR')
            if ob.type == 'MESH':
                row.operator("em4.center_corona", icon='PIVOT_MEDIAN')
            if not compact:
                row = body.row(align=True)
                row.operator("em4.add_corona_copy", icon='LIGHT_POINT')
                row.operator("em4.select_same_corona", text="", icon='RESTRICT_SELECT_OFF')

        body = _section(layout, "em4_sec_flash", "Flashing", 'TIME')
        if body:
            from .features import draw_pattern_row
            draw_pattern_row(body, lt)
            from .properties import other_selected_lights
            n_sel = len(other_selected_lights(ob))
            if n_sel:
                body.label(text="Timing edits change all %d selected lights" % (n_sel + 1),
                           icon='RESTRICT_SELECT_OFF')
            body.prop(lt, "edit_flashfreq")
            body.prop(lt, "edit_flashoffs")
            row = body.row(align=True)
            row.active = lt.capint
            row.prop(lt, "edit_intensitylimit")
            row.prop(lt, "flash_length", text="Length")
            body.prop(lt, "edit_capint")
            from .features import draw_flashes
            draw_flashes(body, lt)
            body.operator("em4.flash_pattern", icon='SEQ_STRIP_DUPLICATE')
            from .features import draw_rotator
            draw_rotator(body, ob)
            if not compact:
                _part_row(body, 'FLASH')

        if ob.type == 'MESH':
            body = _section(layout, "em4_sec_poly", "Polygon (%d)" % len(ob.data.polygons),
                            'MESH_PLANE')
            if body:
                if lt.showpoly:
                    _poly_info(body, context, ob)
                _texture_row(body, lt, "polytexture_name", "Texture")
                body.prop(lt, "edit_polygoncolor")
                if not compact:
                    body.prop(lt, "polyglow")
                    body.prop(lt, "poly_offset")
                if ob.get("em4_v3o_file") and not any(
                        k in ob for k in ("em4_src_shape", "em4_src_keep", "em4_src_faces")):
                    # a lamp model made a light: as a light it is left out
                    # of the model export (cheap check: keys only)
                    col = body.column(align=True)
                    alert_label(col, "This is a part of the model, not light polygons",
                                icon='ERROR')
                    col.label(text="Recalculate keeps it in the model and makes")
                    col.label(text="a new light from its front faces")
                row = body.row(align=True)
                row.prop(lt, "poly_source")
                row.operator("em4.recalc_polygons", text="", icon='FILE_REFRESH')
                n_sel = sum(1 for o in context.selected_objects if o.type == 'MESH'
                            and o.light_settings.enable)
                row = body.row(align=True)
                row.operator("em4.recalc_polygons", icon='FILE_REFRESH',
                             text="Recalculate %d Lights" % n_sel if n_sel > 1 else
                             "Recalculate Polygons")
                row.operator("em4.recalc_polygons", text="Keep Shape").method = 'SHAPE'
                if n_sel > 1:
                    body.operator("em4.join_lights", text="Join %d Lights & Recalculate..." % n_sel,
                                  icon='AUTOMERGE_ON')

        pts = radiation_points(lt)
        body = _section(layout, "em4_sec_rad", "Radiation" + (" (%d corners)" % len(pts)
                                                             if lt.radiate else " (off)"),
                        'LIGHT_SPOT', default_closed=not lt.radiate)
        if body:
            _texture_row(body, lt, "lightmap_name", "Lightmap")
            # the game colours the radiation with the Light Color
            body.prop(lt, "edit_lightcolor", text="Color (Light Color)")
            plane = radiation_plane(lt)
            if plane is not None:
                body.label(text="Using plane '%s'" % plane.name, icon='MESH_PLANE')
                row = body.row(align=True)
                row.operator("em4.edit_radiation", text="Select Plane", icon='RESTRICT_SELECT_OFF')
                row.operator("em4.apply_radiation", text="Apply", icon='CHECKMARK')
            else:
                if lt.radiation_obj is not None:
                    alert_label(body, "Radiation plane deleted, not 3 - 8 corners or "
                                      "another light's")
                body.operator("em4.edit_radiation", icon='MESH_PLANE')
                if not compact:
                    row = body.row(align=True)
                    row.prop(lt, "fromobj", text="Plane")
                    row.operator("em4.load_points", text="Load")
            row = body.row(align=True)
            row.label(text="Corners: %d (%d game area%s)" % (
                len(pts), len(radiation_pieces(pts)), "" if len(radiation_pieces(pts)) == 1 else "s"))
            row.operator("em4.radiation_remove_corner", text="", icon='REMOVE')
            row.operator("em4.radiation_add_corner", text="", icon='ADD')
            problem = radiation_problem(pts, short=True) if lt.radiate else ""
            if problem:
                alert_label(body, problem)
                body.operator("em4.radiation_rectangle", icon='MESH_PLANE')
            row = body.row(align=True)
            row.operator("em4.radiation_reset", icon='MESH_GRID')
            row.operator("em4.radiation_auto", icon='LIGHT_SPOT')
            if not compact:
                row = body.row(align=True)
                row.operator("em4.copy_radiation", icon='COPYDOWN')
                row.operator("em4.paste_radiation", icon='PASTEDOWN')
                body.operator("em4.mirror_radiation", icon='MOD_MIRROR')
                if _clipboard["radiation"] is not None:
                    body.label(text="Copied positions: '%s'" % _clipboard["radiation_from"],
                               icon='INFO')
                body.prop(lt, "showpos", toggle=1)
                if lt.showpos:
                    for i in range(corner_count(lt)):
                        body.prop(lt, POS_PROPS[i])


class EM4_PT_preview(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_em4bl_preview"
    bl_label = "Live Preview"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM4 Light"

    def draw_header(self, context):
        self.layout.prop(context.scene.em4_preview, "enable", text="")

    def draw(self, context):
        s = context.scene.em4_preview
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(s, "screenshot", toggle=True, icon='RESTRICT_RENDER_OFF')
        if s.screenshot:
            layout.label(text="Radiation planes and helper lines hidden", icon='INFO')
        layout.active = s.enable

        col = layout.column()
        col.prop(s, "animate")
        sub = col.column()
        sub.active = s.animate
        sub.prop(s, "use_scene_time")
        row = sub.row()
        row.active = not s.use_scene_time
        row.prop(s, "speed")
        col.prop(s, "night")
        row = col.row(align=True)
        row.prop(s, "dark", icon='HIDE_ON' if s.dark else 'LIGHT_SUN')
        sub = row.row(align=True)
        sub.active = s.dark
        sub.prop(s, "darkness", text="")

        col = layout.column(heading="Show")
        col.prop(s, "show_polygons")
        col.prop(s, "show_radiation")
        col.prop(s, "show_poly_edges")
        col.prop(s, "coronas_on_top")
        col.prop(s, "hide_blocked")
        col.prop(s, "show_timeline")

        col = layout.column()
        col.prop(s, "use_game_textures")
        sub = col.column()
        sub.active = s.use_game_textures
        sub.prop(s, "tint_coronas")
        if s.use_game_textures and not (gamedata.game_folder() or gamedata.mod_folder()):
            alert_label(col, "Set the game / mod folder in 'Game & Mod'")
        col.prop(s, "corona_brightness")
        col.prop(s, "corona_scale")
        col.prop(s, "light_level")


classes = (
    EM4_PT_files,
    EM4_PT_light,
    EM4_PT_preview,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
