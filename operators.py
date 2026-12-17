# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Light editing tools, texture / mod pickers and the import / export operators.

import math
import os
import re

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    StringProperty,
)
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Matrix, Vector

from . import e4pfile, export_e4p, gamedata, import_e4p, preview
from .properties import alert_label
from .polygons import is_convex, newell
from .properties import (
    exi_collection,
    select_new,
    set_extra_flashes,
    LIGHT_TYPE_NAMES,
    RADIATION_TAG,
    TEXTURE_PROPS,
    bake_radiation,
    copy_light_settings,
    COORD_MAX,
    FLASHOFFS_MAX,
    RAD_MAX_CORNERS,
    RAD_MIN_CORNERS,
    SRC_ANGLE,
    SRC_FACES,
    fill_texture_names,
    plane_corners,
    plane_owner,
    radiation_plane,
    same_lamp,
    set_plane_corners,
    set_radiation_points,
    radiation_points,
    texture_name,
    OFFSET_CYCLE,
    UI_EDIT_PROPS,
    set_flash_offset,
)


def _light_poll(context):
    ob = context.active_object
    return ob is not None and ob.mode == 'OBJECT' and ob.light_settings.enable


# ---------------------------------------------------------------------------
# Light tools
# ---------------------------------------------------------------------------

class EM4_OT_corona_to_cursor(bpy.types.Operator):
    """Move the corona (the object origin) of the selected lights to the 3D cursor. The light polygons stay where they are"""
    bl_idname = "em4.corona_to_cursor"
    bl_label = "Corona to 3D Cursor"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(context.selected_editable_objects)

    def execute(self, context):
        skipped = move_origins(context.selected_editable_objects,
                               context.scene.cursor.location.copy(), context.view_layer)
        preview.clear_poly_cache()
        if skipped:
            self.report({'WARNING'}, "Linked from a library, not changed: " + ", ".join(skipped))
        return {'FINISHED'}


def _shift_origin(ob, local):
    """Move ob's origin by local, a vector in ob's own (mesh) space. Its
    children parented to the object keep their exact world matrix (their
    parent inverse takes the move back); children parented to its vertices
    stay with the vertices, which do not move."""
    # world = parent @ parent inverse @ basis, basis = T(location) @ R @ S:
    # world @ T(local) only adds (R @ S) @ local to the location
    ob.location = ob.location + ob.matrix_basis.to_3x3() @ local
    back = Matrix.Translation(-local)
    for c in ob.children:
        if c.parent_type == 'OBJECT':
            c.matrix_parent_inverse = back @ c.matrix_parent_inverse


def move_origins(obs, target, view_layer):
    """Put the origin (corona) of each mesh in obs at target, a world
    position, and leave its faces and children where they are. A mesh used
    by several objects is moved once and all its objects shift with it, so
    nothing moves on screen. An empty (corona-only light) moves to target,
    its children with it. Returns the names of objects linked from a
    library (left alone)."""
    target = Vector(target)
    skipped = []
    meshes = []
    for ob in obs:
        if ob.type not in {'MESH', 'EMPTY'}:
            continue
        if ob.library is not None or (ob.data is not None and ob.data.library is not None):
            skipped.append(ob.name)
        elif ob.type == 'EMPTY':
            ob.matrix_world.translation = target
            # an empty further on may hang from this one
            view_layer.update()
        else:
            meshes.append(ob)
    # moving a mesh's origin leaves its faces and children where they are in
    # the world, so the meshes can go in any order
    done = set()
    for ob in meshes:
        me = ob.data
        if me.name_full in done:
            continue
        done.add(me.name_full)
        users = [o for o in bpy.data.objects if o.data == me]
        if any(o.library is not None for o in users):
            skipped.append(ob.name)
            continue
        local = ob.matrix_world.inverted_safe() @ target
        me.transform(Matrix.Translation(-local), shape_keys=True)
        me.update()
        for user in users:
            _shift_origin(user, local)
    return skipped


class EM4_OT_add_corona_copy(bpy.types.Operator):
    """Copy the active light's corona to new corona-only lights (Empties). They export with the same settings but without light polygons, so you can build flash patterns from several coronas without duplicating geometry"""
    bl_idname = "em4.add_corona_copy"
    bl_label = "Add Corona Copy"
    bl_options = {'REGISTER', 'UNDO'}

    count: IntProperty(name="Count", description="Number of corona copies to create",
                       default=1, min=1, max=64)
    spacing: FloatVectorProperty(
        name="Spacing", description="Distance between successive copies (world space)",
        size=3, subtype='TRANSLATION', default=(0.0, 0.0, 0.0))
    offset_step: FloatProperty(
        name="Flash Offset Step",
        description="Added to the Flash Offset of each successive copy (2.0 = one flash "
                    "cycle: 1.0 = in turn, 0.5 = four-step chase)",
        default=1.0, min=-10.0, max=10.0, step=5)
    place: EnumProperty(
        name="Place At",
        items=[('CORONA', "Same Position", "Start at the source light's corona"),
               ('CURSOR', "3D Cursor", "Start at the 3D cursor")],
        default='CORONA')
    grab: BoolProperty(name="Move After Adding",
                       description="Start moving the new copies with the mouse right away",
                       default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _light_poll(context)

    def execute(self, context):
        src = context.active_object
        src_ls = src.light_settings
        start = (context.scene.cursor.location.copy() if self.place == 'CURSOR'
                 else src.matrix_world.translation.copy())
        spacing = Vector(self.spacing)
        first = 1 if (self.place == 'CORONA' and spacing.length > 0.0) else 0
        collections = list(src.users_collection) or [context.scene.collection]

        new_objects = []
        for i in range(self.count):
            ob = bpy.data.objects.new(src.name + "_corona", None)
            ob.empty_display_type = 'SPHERE'
            ob.empty_display_size = 0.05
            for col in collections:
                col.objects.link(ob)
            # stay attached to the vehicle the source light is parented to
            ob.parent = src.parent
            ob.matrix_world = Matrix.Translation(start + spacing * (i + first))
            ls = ob.light_settings
            copy_light_settings(src_ls, ls)
            fill_texture_names(ls)
            ls.fromobj = None
            ls.enable = True
            ls.showcorona = True
            ls.showpoly = False
            ls.radiate = False
            if self.offset_step:
                set_flash_offset(ls, src_ls.flashoffs + self.offset_step * (i + 1), 10.0)
            new_objects.append(ob)

        for ob in context.selected_objects:
            ob.select_set(False)
        for ob in new_objects:
            ob.select_set(True)
        context.view_layer.objects.active = new_objects[-1]
        return {'FINISHED'}

    def invoke(self, context, event):
        result = self.execute(context)
        if 'FINISHED' in result and self.grab:
            bpy.ops.transform.translate('INVOKE_DEFAULT')
        return result


def space_for_fit(context):
    return gamedata.GameSpace.from_scene(context.scene)


class EM4_OT_duplicate_light(bpy.types.Operator):
    """Copy the selected lights completely - polygons, corona and all settings. Several selected lights (e.g. a whole light bar) are copied together and keep their layout. Use Count, Spacing and Flash Offset Step to build rows of lights with chase patterns in one go"""
    bl_idname = "em4.duplicate_light"
    bl_label = "Duplicate Light"
    bl_options = {'REGISTER', 'UNDO'}

    count: IntProperty(name="Count", description="Number of copies", default=1, min=1, max=64)
    spacing: FloatVectorProperty(
        name="Spacing", description="Distance between successive copies (world space). "
                                    "0 = copies stay in place and follow the mouse",
        size=3, subtype='TRANSLATION', default=(0.0, 0.0, 0.0))
    offset_step: FloatProperty(
        name="Flash Offset Step",
        description="Added to the Flash Offset of each successive copy (2.0 = one flash "
                    "cycle: 0 = together, 1.0 = in turn, 0.5 = four-step chase)",
        default=0.0, min=-10.0, max=10.0, step=5)
    place: EnumProperty(
        name="Place At",
        items=[('SAME', "Same Position", "Start at the original lights"),
               ('CURSOR', "3D Cursor", "Move the active light's copy to the 3D cursor "
                                       "(other selected lights keep their distance to it)")],
        default='SAME')
    linked: BoolProperty(
        name="Linked Polygons",
        description="Copies share the polygons of the original: editing the shape of one "
                    "changes all (settings stay separate)",
        default=False)
    grab: BoolProperty(name="Move After Adding",
                       description="Start moving the copies with the mouse right away",
                       default=False, options={'SKIP_SAVE'})
    fit: BoolProperty(
        name="Fit to Model", default=True,
        description="Copies placed elsewhere (Spacing, 3D Cursor) are turned to sit on the "
                    "model part they land on the way the original sits on its own (a curved "
                    "bar or body); the radiation turns along")
    snap: BoolProperty(
        name="Use the Model's Faces", default=True,
        description="Make each placed copy's polygons again from the model faces it lies on "
                    "(not with Linked Polygons)")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(
            ob.light_settings.enable for ob in context.selected_editable_objects)

    def execute(self, context):
        active = context.active_object
        sources = [o for o in context.selected_editable_objects if o.light_settings.enable]
        if active in sources:
            sources.remove(active)
            sources.insert(0, active)
        anchor = sources[0].matrix_world.translation.copy()
        start = (context.scene.cursor.location - anchor) if self.place == 'CURSOR' \
            else Vector((0.0, 0.0, 0.0))
        spacing = Vector(self.spacing)
        first = 1 if (self.place == 'SAME' and spacing.length > 0.0) else 0

        new_objects = []
        new_active = None
        surface = None
        if self.fit and (spacing.length > 0.0 or self.place == 'CURSOR'):
            from .features import ModelSurface
            surface = ModelSurface(context)
        n_fit = 0
        for i in range(self.count):
            move = start + spacing * (i + first)
            shift = Matrix.Translation(move)
            for src in sources:
                ob = src.copy()
                if src.data is not None and not self.linked:
                    ob.data = src.data.copy()
                # an animation would pull the copy back onto the original
                ob.animation_data_clear()
                for col in (src.users_collection or [context.scene.collection]):
                    col.objects.link(ob)
                ob.matrix_world = shift @ src.matrix_world
                ls = ob.light_settings
                fill_texture_names(ls)
                # the radiation plane (world positions) moves with the light;
                # the copy gets positions, not the original's plane object
                ls.radiation_obj = None
                set_radiation_points(ls, [p + move for p in radiation_points(src.light_settings)])
                ob.pop(SRC_FACES, None)       # moved copy: not on the source faces any more
                for k in ("em4_bar", "em4_bar_kind", "em4_bar_index", "em4_bar_count",
                          "em4_bar_mirror", "em4_bar_pattern", "em4_bar_seed"):
                    ob.pop(k, None)
                from .features import clear_pair
                clear_pair(ob)                # a copy is not part of the mirror pair
                if self.offset_step:
                    # the whole Multi-Flash moves along, not just its first flash
                    set_flash_offset(ls, src.light_settings.flashoffs
                                     + self.offset_step * (i + 1), 10.0)
                if surface is not None and move.length > 0.0:
                    from .features import fit_copy
                    r = fit_copy(src, ob, shift, surface, space_for_fit(context),
                                 snap=self.snap and not self.linked)
                    if r is not None and (r[1] > math.radians(0.25) or r[2]):
                        n_fit += 1
                new_objects.append(ob)
                if src == sources[0]:
                    new_active = ob

        for ob in context.selected_objects:
            ob.select_set(False)
        for ob in new_objects:
            ob.select_set(True)
        context.view_layer.objects.active = new_active
        self.report({'INFO'}, "Added %d lights%s" % (
            len(new_objects), (", %d fitted to the model" % n_fit) if n_fit else ""))
        return {'FINISHED'}

    def invoke(self, context, event):
        result = self.execute(context)
        if 'FINISHED' in result and self.grab:
            bpy.ops.transform.translate('INVOKE_DEFAULT')
        return result


class EM4_OT_select_same_corona(bpy.types.Operator):
    """Select every EM4 light whose corona sits at the same spot as the active one (edit all coronas of one lamp together)"""
    bl_idname = "em4.select_same_corona"
    bl_label = "Select Coronas At Same Spot"
    bl_options = {'REGISTER', 'UNDO'}

    tolerance: FloatProperty(name="Tolerance", default=0.01, min=0.0, subtype='DISTANCE')
    same_timing: BoolProperty(
        name="Same Timing Only", default=False,
        description="Only lights that also flash together (same type, frequency and offset): "
                    "the parts of one lamp")

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.mode == 'OBJECT'

    def execute(self, context):
        act = context.active_object
        p = act.matrix_world.translation
        space = gamedata.GameSpace.from_scene(context.scene)
        n = 0
        for ob in context.visible_objects:
            if not ob.light_settings.enable:
                continue
            if self.same_timing:
                # one lamp: same timing, coronas within LAMP_SPOT game units
                if ob != act and not same_lamp(ob, act, space):
                    continue
            elif (ob.matrix_world.translation - p).length > self.tolerance:
                continue
            ob.select_set(True)
            n += 1
        self.report({'INFO'}, "Selected %d light%s" % (n, "" if n == 1 else "s"))
        return {'FINISHED'}


_SWAP = {"left": "right", "right": "left", "l": "r", "r": "l"}
# whole words only ("Bright" and "Blue_Light" must stay as they are):
# Left / RIGHT / left as a word, and L / R as a suffix
# after "_", "." or " " (Blinker_L, Bar.R, Lamp L.001)
_MIRROR_RE = re.compile(r"(?<![a-z])(left|right)(?![a-z])"
                        r"|(?<=[_. ])([lr])(?=$|[_. \d])", re.IGNORECASE)


_SWAP_FB = {"front": "rear", "rear": "front", "back": "front"}
_MIRROR_FB_RE = re.compile(r"(?<![a-z])(front|rear|back)(?![a-z])", re.IGNORECASE)


def _mirror_name(name, left_right=True, front_back=False):
    """Name for a mirrored copy: Left <-> Right (and L / R suffixes) when
    mirrored left / right, Front <-> Rear when mirrored front / back; with
    nothing to swap "_mirror" is added."""
    def swapper(table):
        def swap(m):
            word = m.group(0)
            new = table[word.lower()]
            if word.isupper():
                return new.upper()
            if word[0].isupper():
                return new.capitalize()
            return new
        return swap
    out, n = name, 0
    if left_right:
        out, k = _MIRROR_RE.subn(swapper(_SWAP), out)
        n += k
    if front_back:
        out, k = _MIRROR_FB_RE.subn(swapper(_SWAP_FB), out)
        n += k
    return out if n else name + "_mirror"


class EM4_OT_mirror_light(bpy.types.Operator):
    """Copy the selected lights to the other side of the vehicle: mirrored left / right, front / back or both (diagonal). Polygons, corona and radiation are mirrored; left / right blinkers and names are swapped"""
    bl_idname = "em4.mirror_light"
    bl_label = "Clone and Mirror"
    bl_options = {'REGISTER', 'UNDO'}

    mirror_x: BoolProperty(
        name="Left / Right", default=True,
        description="Mirror across the model's centre line (the game's left / right, whatever "
                    "the Forward setting is)")
    mirror_y: BoolProperty(
        name="Front / Back", default=False,
        description="Mirror front <-> back (both on = the diagonally opposite corner)")
    mirror_z: BoolProperty(name="Up / Down", default=False,
                           description="Mirror the height (rarely needed)")
    centre: EnumProperty(
        name="Mirror Through",
        items=[('MODEL', "Model Centre", "The model origin (the vehicle's centre lines)"),
               ('CURSOR', "3D Cursor", "Planes through the 3D cursor (e.g. the middle of a "
                                       "light bar that is not on the centre line)")],
        default='MODEL')
    link: BoolProperty(
        name="Link Pair", default=False, options={'SKIP_SAVE'},
        description="Off (normal): the copy is a light of its own. On: the copy stays linked - "
                    "changing the colour, flashing, corona or radiation of one changes the "
                    "other (mirrored) until you unlink them")
    flash_offset: FloatProperty(
        name="Flash Offset", default=0.0, min=-10.0, max=10.0, step=5,
        description="Added to the copy's Flash Offset and kept between the pair when they are "
                    "synced (2.0 = one flash cycle: 1.0 = they flash in turn)")
    fit: BoolProperty(
        name="Fit to Model", default=True,
        description="Turn the copy (about any axis) to sit on the model part it lands on the "
                    "way the original sits on its own - for parts that are not mirror images "
                    "(fins, mirror housings, bars turned differently)")
    turn_radiation: BoolProperty(
        name="Turn Radiation Too", default=False,
        description="Off (normal): the radiation area is an exact mirror image of the "
                    "original's. On: it turns with the fit, like the lamp")
    fit_limit: FloatProperty(
        name="Max Turn", default=math.radians(35.0), min=math.radians(1.0),
        max=math.radians(90.0), subtype='ANGLE',
        description="Larger differences are taken to be another part: the copy is not turned")
    snap: BoolProperty(
        name="Use the Model's Faces", default=True,
        description="Make the copy's polygons again from the model faces it lies on (exact fit "
                    "on the other side; Recalculate Polygons works on the copy)")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        col = layout.column(heading="Mirror", align=True)
        col.prop(self, "mirror_x")
        col.prop(self, "mirror_y")
        col.prop(self, "mirror_z")
        layout.prop(self, "centre")
        layout.prop(self, "fit")
        sub = layout.column()
        sub.active = self.fit
        sub.prop(self, "fit_limit")
        sub.prop(self, "snap")
        sub.prop(self, "turn_radiation")
        layout.prop(self, "link")
        layout.prop(self, "flash_offset")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(
            ob.light_settings.enable for ob in context.selected_editable_objects)

    def execute(self, context):
        axes = [i for i, on in ((1, self.mirror_x), (0, self.mirror_y), (2, self.mirror_z)) if on]
        if not axes:
            self.report({'WARNING'}, "Pick at least one direction to mirror")
            return {'CANCELLED'}
        space = gamedata.GameSpace.from_scene(context.scene)
        S3 = _game_mirror(space, axes)
        S = S3.to_4x4()
        c = context.scene.cursor.location.copy() if self.centre == 'CURSOR'             else Vector((0.0, 0.0, 0.0))
        # mirror through c: p' = c + S3 @ (p - c)
        S_world = Matrix.Translation(c) @ S @ Matrix.Translation(-c)
        flip = len(axes) % 2 == 1          # an odd number of mirrors turns faces inside out
        new_objects = []
        from .features import ModelSurface, fit_copy
        surface = ModelSurface(context) if self.fit else None
        fitted = []
        # left / right blinkers change sides with a left / right mirror
        blinker_swap = {'8': '9', '9': '8'} if self.mirror_x else {}
        for src in [o for o in context.selected_editable_objects if o.light_settings.enable]:
            twin = src.copy()
            if src.data is not None:
                twin.data = src.data.copy()
            twin.name = _mirror_name(src.name, self.mirror_x, self.mirror_y)
            # an (unmirrored) animation would pull the copy back to this side
            twin.animation_data_clear()
            # world' = S_world @ world. Keep a positive object scale by
            # mirroring the mesh itself: matrix' = S_world @ M @ S,
            # vertices' = S @ vertices. The parent (vehicle) is kept.
            twin.matrix_world = S_world @ src.matrix_world @ S
            if twin.type == 'MESH':
                twin.data.transform(S)
                if flip:
                    twin.data.flip_normals()
                twin.data.update()
            ts = twin.light_settings
            ts.radiation_obj = None
            set_radiation_points(ts, [S_world @ p for p in radiation_points(src.light_settings)])
            twin.pop(SRC_FACES, None)    # the mirror image sits on other faces
            twin.pop(SRC_EVAL, None)
            for k in ("em4_bar", "em4_bar_kind", "em4_bar_index", "em4_bar_count",
                      "em4_bar_mirror", "em4_bar_pattern", "em4_bar_seed"):
                twin.pop(k, None)
            from .features import clear_pair, link_pair
            clear_pair(twin)
            if self.flash_offset:
                # within one cycle (0.0 + 1.0 = 1.0, 1.0 + 1.0 = 0.0), and the
                # light's other flashes (Multi-Flash) move along with it
                set_flash_offset(ts, ts.flashoffs + self.flash_offset, OFFSET_CYCLE)
            ts.lighttype = blinker_swap.get(ts.lighttype, ts.lighttype)
            for col in (src.users_collection or [context.scene.collection]):
                col.objects.link(twin)
            fit = None
            if surface is not None:
                fit = fit_copy(src, twin, S_world, surface, space, self.fit_limit, self.snap,
                               self.turn_radiation)
                if fit is not None and (fit[1] > math.radians(0.25) or fit[2]):
                    fitted.append("%s %.0f\u00b0%s" % (twin.name, math.degrees(fit[1]),
                                                       " (model faces)" if fit[2] else ""))
            if self.link:
                link_pair(src, twin, axes, c, self.flash_offset, fit[0] if fit else None,
                          self.turn_radiation)
            new_objects.append(twin)
        for ob in context.selected_objects:
            ob.select_set(False)
        for ob in new_objects:
            ob.select_set(True)
        if new_objects:
            context.view_layer.objects.active = new_objects[-1]
        if fitted:
            self.report({'INFO'}, "Fitted to the model: " + ", ".join(fitted))
        return {'FINISHED'}


class EM4_OT_rip_to_light(bpy.types.Operator):
    """Copy the selected faces into a new EM4 light object (the model is not changed)"""
    bl_idname = "em4.rip_to_light"
    bl_label = "Create EM4 Light"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH' and ob.mode == 'EDIT'

    def execute(self, context):
        model = context.active_object
        model_ls = model.light_settings
        light_type = model_ls.rip_lighttype
        angle = model_ls.rip_decimateAngle

        # Object Mode writes the Edit Mode selection into the mesh
        bpy.ops.object.mode_set(mode='OBJECT')
        faces = [p.index for p in model.data.polygons if p.select]
        if not faces:
            bpy.ops.object.mode_set(mode='EDIT')
            self.report({'ERROR'}, "Select the faces to turn into a light first")
            return {'CANCELLED'}

        name = LIGHT_TYPE_NAMES.get(light_type, "Light")
        light = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        exi_collection(context.scene).objects.link(light)
        # the light sits where the model sits: same parent, same transform
        light.parent = model.parent
        light.parent_type = model.parent_type
        if model.parent_type == 'BONE':
            light.parent_bone = model.parent_bone
        elif model.parent_type in {'VERTEX', 'VERTEX_3'}:
            light.parent_vertices = tuple(model.parent_vertices)
        light.matrix_parent_inverse = model.matrix_parent_inverse.copy()
        light.matrix_world = model.matrix_world.copy()

        ls = light.light_settings
        # the model's light options (Corona Inside Model, Polygon Offset ...)
        # carry over; the light type's preset sets the look
        copy_light_settings(model_ls, ls)
        ls.lighttype = light_type
        ls.enable = True
        # remember where the polygons came from (Recalculate Polygons)
        ls.poly_source = model
        light[SRC_FACES] = faces
        light[SRC_ANGLE] = float(angle)
        apply_preset(ls, size_corona=False)       # sized below, with its polygons
        # the selected faces, merged where they meet at less than the angle
        build_from_source(light, model, faces, angle)

        from .polygons import Limits
        from .shapes import place_corona, simplify_light
        simple = ""
        if model_ls.rip_simplify:
            a, b = simplify_light(light, Limits.from_scene(context.scene))
            if b < a:
                simple = " (%d faces -> %d simple polygon%s)" % (a, b, "" if b == 1 else "s")
        # the corona in the middle of all the faces (inside the model with
        # 'Corona Inside Model'), not the middle of their bounding box
        place_corona(light, gamedata.GameSpace.from_scene(context.scene))
        from .features import corona_role
        from .shapes import auto_corona_size, remember_shape
        remember_shape(light)
        if ls.showcorona:               # sized for the lamp now it has its polygons
            sp = gamedata.GameSpace.from_scene(context.scene)
            ls.corona = auto_corona_size(light, sp, corona_role(light, sp))

        hidden = select_new(context, [light])
        preview.clear_poly_cache()
        self.report({'INFO'}, "Created '%s' from %d face%s%s" % (
            light.name, len(faces), "" if len(faces) == 1 else "s", simple))
        if hidden:
            self.report({'WARNING'}, "'%s' is in the EXI collection, which this view layer "
                                     "hides or excludes - show it in the Outliner" % light.name)
        return {'FINISHED'}


def _rgb(r, g, b):
    """A game colour (0 - 255 each) as a Blender colour."""
    return (r / 255.0, g / 255.0, b / 255.0)


def _look(vis, lightmap, corona_tex, color, poly_color, corona_size, corona,
          freq=0.0, offs=0.0, limit=0.0, capint=False, burn=3):
    return {
        "lightvis": vis, "lightmap_name": lightmap, "polytexture_name": "rectangle2.tga",
        "coronatex_name": corona_tex, "lightcolor": color, "polygoncolor": poly_color,
        "corona": corona_size, "showcorona": corona, "radiate": False,
        "flashfreq": freq, "flashoffs": offs, "intensitylimit": limit, "capint": capint,
        "polyglow": False, "polydarken": False, "fakevol": False, "brightlight": False,
        "burnstatus": burn, "showpoly": True,
    }


# Load Preset: a light type set up the way most of the game's own lamps of
# that type are. Measured over the 4,294 stock prototypes with
# em4tests/em4re/stock_light_looks.py: per setting the most common value of
# the type's lamps with polygons (brake lights: all 317 brake lamps, only 10
# have polygons). None of these lamps radiate themselves (the stock vehicles
# use separate radiation lights) and none uses Textured Polygon, Darken,
# Fake Volume or Bright Light. Special lights (11 stock lamps, hardly two
# alike) take the standard light's. The polygons stay shown.
STOCK_LOOKS = {
    '0': _look('2', "lightmap0_nos3tc.tga", "corona0.tga", _rgb(100, 100, 100),
               _rgb(150, 150, 150), 128.0, False),
    '1': _look('0', "semicircle.tga", "corona10_red.tga", _rgb(100, 10, 10),
               _rgb(100, 10, 10), 20.0, True),
    '2': _look('0', "circle_bold.tga", "corona_bluelight.tga", _rgb(10, 35, 140),
               _rgb(10, 35, 140), 35.0, True, 3.0, 0.0, 0.98, True, 7),
    '3': _look('1', "lightmap0_nos3tc.tga", "corona12.tga", _rgb(100, 100, 100),
               _rgb(255, 255, 255), 20.0, True, burn=7),
    '5': _look('0', "circle.tga", "corona0.tga", _rgb(0, 70, 0), _rgb(0, 255, 0), 128.0, False),
    '6': _look('0', "circle.tga", "corona0.tga", _rgb(255, 255, 0), _rgb(255, 255, 0), 128.0,
               False),
    '7': _look('0', "circle.tga", "corona0.tga", _rgb(70, 0, 0), _rgb(255, 0, 0), 128.0, False),
    '8': _look('1', "lightmap0_nos3tc.tga", "corona10_yellow.tga", _rgb(110, 45, 100),
               _rgb(200, 200, 0), 20.0, True, 2.5, 0.1, 0.71, True, 7),
}
STOCK_LOOKS['4'] = STOCK_LOOKS['0']
STOCK_LOOKS['9'] = STOCK_LOOKS['8']


def apply_preset(ls, size_corona=True):
    """Give a light its type's stock look (STOCK_LOOKS). 2.7: a shown
    corona gets the auto size for the light's lamp instead of the stock 20 /
    35; 2.8: by its kind (features.corona_role, shapes.CORONA_ROLES: light
    bar lamps about 15, side lamps 10, head and tail lights 12 to 15).
    size_corona False: the caller sizes it (the light has no polygons yet,
    or its lamp is not all there)."""
    for prop, value in STOCK_LOOKS.get(ls.lighttype, STOCK_LOOKS['0']).items():
        setattr(ls, prop, value)
    if ls.showcorona and size_corona:
        from .features import corona_role
        from .shapes import auto_corona_size
        scene = getattr(bpy.context, "scene", None)
        ob = ls.id_data
        if scene is not None and isinstance(ob, bpy.types.Object):
            sp = gamedata.GameSpace.from_scene(scene)
            ls.corona = auto_corona_size(ob, sp, corona_role(ob, sp))


class EM4_OT_load_preset(bpy.types.Operator):
    """Give the light the look most of the game's own lights of its type have: colours, textures, corona, flash timing and visibility. Its shape and radiation positions stay"""
    bl_idname = "em4.load_preset"
    bl_label = "Load Preset"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        apply_preset(context.object.light_settings)
        return {'FINISHED'}


def _radiation_owner(context):
    """(light object, its settings) for the active light or the active
    radiation plane object."""
    ob = context.active_object
    if ob is None:
        return None, None
    if ob.light_settings.enable:
        return ob, ob.light_settings
    owner = plane_owner(ob) if ob.get(RADIATION_TAG) is not None else None
    if owner is not None:
        return owner, owner.light_settings
    return None, None


def _claim_plane(light, plane):
    """Make the plane carry the light's current name (after a rename) and
    give it its own mesh (a linked copy would move another plane too)."""
    if plane.get(RADIATION_TAG) != light.name:
        plane[RADIATION_TAG] = light.name
    if plane.data is not None and plane.data.users > 1:
        plane.data = plane.data.copy()


def _remove_stray_planes(light, keep=None):
    """Delete radiation planes made for this light that no light uses any
    more (copies made with Shift+D / Ctrl+V, or left over after a rename), so
    a light only ever has one plane. Returns how many were removed."""
    used = {o.light_settings.radiation_obj for o in bpy.data.objects}
    stray = [o for o in bpy.data.objects
             if o != keep and o.type == 'MESH' and o.get(RADIATION_TAG) == light.name
             and o not in used and not o.light_settings.enable and o.library is None]
    for o in stray:
        me = o.data
        bpy.data.objects.remove(o)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    return len(stray)


class EM4_OT_edit_radiation(bpy.types.Operator):
    """Turn the radiation positions into a plane you can move, rotate and scale (G / R / S) or reshape (its 4 corners in Edit Mode). The light uses the plane's corners live; Apply writes them back and removes the plane"""
    bl_idname = "em4.edit_radiation"
    bl_label = "Edit Radiation Plane"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob, _ls = _radiation_owner(context)
        return ob is not None and context.mode == 'OBJECT'

    def execute(self, context):
        light, ls = _radiation_owner(context)
        plane = radiation_plane(ls)
        own = ls.radiation_obj
        if (plane is None and own is not None and own.type == 'MESH' and own.users_collection
                and plane_owner(own) == light):
            # its own plane with a wrong corner count: keep the edit, select it
            plane = own
            self.report({'WARNING'}, "The radiation plane has %d corners - it needs %d - %d. "
                                     "'%s' keeps its last corners until it is fixed"
                        % (len(own.data.vertices), RAD_MIN_CORNERS, RAD_MAX_CORNERS, light.name))
        elif plane is not None:
            _claim_plane(light, plane)
        else:
            # deleted, broken or another light's plane (this light is a copy):
            # this light gets a plane of its own
            if ls.radiation_obj is not None:
                ls.radiation_obj = None
            pts = radiation_points(ls)
            centre = sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)
            me = bpy.data.meshes.new(light.name + " radiation")
            me.from_pydata([p - centre for p in pts], [], [tuple(range(len(pts)))])
            me.update()
            plane = bpy.data.objects.new(light.name + " radiation", me)
            plane[RADIATION_TAG] = light.name
            plane.display_type = 'WIRE'
            plane.show_in_front = True
            plane.show_name = True
            for col in (light.users_collection or [context.scene.collection]):
                col.objects.link(plane)
            # follow the vehicle the light is parented to
            plane.parent = light.parent
            plane.matrix_world = Matrix.Translation(centre)
            ls.radiation_obj = plane
            removed = _remove_stray_planes(light, keep=plane)
            if removed:
                self.report({'INFO'}, "Removed %d unused radiation plane%s of '%s'"
                            % (removed, "" if removed == 1 else "s", light.name))
            if not ls.radiate:
                self.report({'INFO'}, "Radiation is off for this light - turn it on to "
                                      "export the plane")
        for o in context.selected_objects:
            o.select_set(False)
        plane.hide_set(False)
        plane.select_set(True)
        context.view_layer.objects.active = plane
        return {'FINISHED'}


class EM4_OT_apply_radiation(bpy.types.Operator):
    """Write the radiation plane's corners into Position 1-4 and remove the plane"""
    bl_idname = "em4.apply_radiation"
    bl_label = "Apply Radiation Plane"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob, ls = _radiation_owner(context)
        return ob is not None and ls.radiation_obj is not None and context.mode == 'OBJECT'

    def execute(self, context):
        light, ls = _radiation_owner(context)
        plane = ls.radiation_obj
        own = plane is not None and plane_owner(plane) == light
        if (own and radiation_plane(ls) is None and plane.users_collection
                and plane.type == 'MESH'):
            self.report({'WARNING'}, "The radiation plane has %d corners - it needs %d - %d. "
                                     "Fix it (or delete the plane) and apply again"
                        % (len(plane.data.vertices), RAD_MIN_CORNERS, RAD_MAX_CORNERS))
            return {'CANCELLED'}
        bake_radiation(ls)
        ls.radiation_obj = None
        if own:
            me = plane.data
            bpy.data.objects.remove(plane)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
        _remove_stray_planes(light)
        for o in context.selected_objects:
            o.select_set(False)
        if light.visible_get():
            light.select_set(True)
        context.view_layer.objects.active = light
        return {'FINISHED'}


class EM4_OT_load_points(bpy.types.Operator):
    """Use the corners (3 - 8) of the 'Get From Plane' mesh as the radiation positions"""
    bl_idname = "em4.load_points"
    bl_label = "Load"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.light_settings.fromobj is not None

    def execute(self, context):
        ls = context.object.light_settings
        plane = ls.fromobj
        if plane.type != 'MESH':
            self.report({'ERROR'}, "The plane must be a mesh")
            return {'CANCELLED'}
        corners = plane_corners(plane)
        if corners is None:
            self.report({'ERROR'}, "The plane must have %d - %d corners"
                        % (RAD_MIN_CORNERS, RAD_MAX_CORNERS))
            return {'CANCELLED'}
        # radiation positions are world positions
        set_radiation_points(ls, [plane.matrix_world @ c for c in corners])
        ls.fromobj = None
        ls.radiation_obj = None
        return {'FINISHED'}


class EM4_OT_copy_settings(bpy.types.Operator):
    """Copy the light settings of the active object to all selected objects"""
    bl_idname = "em4.copy_settings"
    bl_label = "Copy to Selected"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None and len(context.selected_editable_objects) > 1

    def execute(self, context):
        src = context.object
        for ob in context.selected_editable_objects:
            if ob != src:
                copy_light_settings(src.light_settings, ob.light_settings)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Copy / paste through an add-on clipboard. Light settings and radiation
# positions are kept separately, so copying one does not replace the other.
# The clipboard lasts for the Blender session (also across opened files).
# ---------------------------------------------------------------------------

# not copied as "settings": the on/off switch (paste turns the light on),
# object links, the radiation positions (own copy / paste), panel state and
# the Create EM4 Light (Edit Mode) options
_SETTINGS_SKIP = {
    "rna_type", "name", "enable", "radiation_obj", "fromobj", "flash_length", "light_index",
    "use_pattern", "pattern", "pattern_groups",
    "pos1", "pos2", "pos3", "pos4", "pos5", "pos6", "pos7", "pos8", "rad_corners",
    "showpos", "poly_source",
    "rip_lighttype", "rip_decimateAngle",
} | set(UI_EDIT_PROPS)          # the panel's copies of the timing settings

# Settings that belong to a light's own polygons rather than to its look; a
# paste keeps the target's values:
#  - poly_offset: imported lights use 0 (their points already are where the
#    game draws them), lights made from model faces need it to sit on top of
#    the bodywork - pasting it would sink new polygons into the model or lift
#    imported ones off it
#  - showpoly: whether this light shows its polygons (off on corona-only
#    lights; pasting it would hide a new light's polygons)
_KEEP_ON_PASTE = {"poly_offset", "showpoly"}
# a corona-only light (Empty) has no polygons: its polygon look settings are
# unused leftovers and are not pasted either
_POLYGON_LOOK = {"polygoncolor", "polytexture", "polytexture_name", "polyglow"}

_clipboard = {
    "settings": None,          # {property: value} in property order
    "settings_from": "",
    "settings_has_polygons": True,   # False when copied from a corona-only light (Empty)
    "radiation": None,         # 4 world positions
    "radiation_origin": None,  # corona (object origin) of the light they came from
    "radiation_from": "",
    "radiation_dir": None,    # world direction the copied light's lens faces (or None)
}


def _plain(value):
    """RNA value -> plain Python value (vectors and colours -> tuples)."""
    if isinstance(value, (str, bool, int, float)):
        return value
    return tuple(value)


def read_light_settings(ls):
    """The copyable settings of a light as {property: value}."""
    data = {}
    for prop in ls.bl_rna.properties:
        ident = prop.identifier
        if ident in _SETTINGS_SKIP or prop.is_readonly or prop.type in {'POINTER', 'COLLECTION'}:
            continue
        data[ident] = _plain(getattr(ls, ident))
    data["extra_flashes"] = _flash_items(ls)
    # texture names as the light really uses them (old files: legacy enum only)
    for name_prop in TEXTURE_PROPS:
        data[name_prop] = texture_name(ls, name_prop)
    return data


def _flash_items(ls):
    return tuple((f.flashfreq, f.flashoffs, f.intensitylimit) for f in ls.extra_flashes)


def write_light_settings(ls, data, keep=frozenset()):
    """Set the copied settings on a light (except the ones in keep) and turn
    it on. Only settings are written - the object's geometry is never touched."""
    for ident, value in data.items():   # legacy enums come before the *_name strings
        if ident in keep or not hasattr(ls, ident):
            continue
        if ident == "extra_flashes":
            set_extra_flashes(ls, value)
            continue
        try:
            setattr(ls, ident, value)      # numbers are limited to the game's range here
        except (TypeError, ValueError):
            pass
    ls.enable = True


def paste_keep_set():
    keep = set(_KEEP_ON_PASTE)
    if not _clipboard["settings_has_polygons"]:
        keep |= _POLYGON_LOOK
    return keep


def _paste_targets(context):
    """Selected objects that can be lights (meshes and empties; not the
    movable radiation planes)."""
    return [ob for ob in context.selected_editable_objects
            if ob.type in {'MESH', 'EMPTY'} and not ob.get(RADIATION_TAG)]


def _clip_light_name(key):
    name = _clipboard[key]
    return ("'%s'" % name) if name else "another light"


class EM4_OT_copy_light_settings(bpy.types.Operator):
    """Copy the active light's settings (type, textures, colours, corona, flashing, options) to paste them onto other lights later. Radiation positions are copied separately"""
    bl_idname = "em4.copy_light_settings"
    bl_label = "Copy Settings"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return _light_poll(context)

    def execute(self, context):
        ob = context.active_object
        _clipboard["settings"] = read_light_settings(ob.light_settings)
        _clipboard["settings_from"] = ob.name
        _clipboard["settings_has_polygons"] = ob.type == 'MESH'
        self.report({'INFO'}, "Copied the light settings of '%s'" % ob.name)
        return {'FINISHED'}


class EM4_OT_paste_light_settings(bpy.types.Operator):
    """Paste the copied light settings onto the selected objects and turn them into EM4 lights. Their polygons, Show Polygon, Polygon Offset and radiation positions are not changed"""
    bl_idname = "em4.paste_light_settings"
    bl_label = "Paste Settings"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        if _clipboard["settings"] is None:
            return "Nothing copied yet - use Copy Settings on a light first"
        return ("Paste the light settings copied from %s onto the selected objects and turn "
                "them into EM4 lights. Their polygons, Show Polygon, Polygon Offset and "
                "radiation positions are not changed" % _clip_light_name("settings_from"))

    @classmethod
    def poll(cls, context):
        return (_clipboard["settings"] is not None and context.mode == 'OBJECT'
                and bool(_paste_targets(context)))

    def execute(self, context):
        targets = _paste_targets(context)
        keep = paste_keep_set()
        for ob in targets:
            write_light_settings(ob.light_settings, _clipboard["settings"], keep)
        self.report({'INFO'}, "Pasted the settings of %s onto %d object%s" % (
            _clip_light_name("settings_from"), len(targets), "" if len(targets) == 1 else "s"))
        return {'FINISHED'}


def _facing(context, ob, space=None, surface=None):
    """World direction ob faces: the model surface it sits on, else its lens;
    None when its shape does not tell (corona-only lights, beacons)."""
    from .features import ModelSurface, _lens_centre, game_dir_to_world, light_direction
    space = space or gamedata.GameSpace.from_scene(context.scene)
    if ob.type != 'MESH' or not ob.data.polygons:
        return None
    surface = surface or ModelSurface(context)
    g, kind = light_direction(ob, space, surface.frame)
    if kind not in ('NORMALS', 'LENS'):
        return None
    d = game_dir_to_world(space, g)
    seat = surface.under(_lens_centre(ob), d, max(ob.dimensions) or 0.01)
    if seat is not None and abs((_lens_centre(ob) - seat[0]).dot(seat[1]))             <= 1.5 * (max(ob.dimensions) or 0.01):
        d = seat[1]
    return tuple(d)


def _yaw(a, b, up):
    """Signed angle about up from a to b, both flattened onto the ground; None
    when either points mostly up / down."""
    a = a - up * a.dot(up)
    b = b - up * b.dot(up)
    if a.length < 0.3 or b.length < 0.3:
        return None
    a.normalize()
    b.normalize()
    return math.atan2(a.cross(b).dot(up), a.dot(b))


class EM4_OT_copy_radiation(bpy.types.Operator):
    """Copy the active light's 4 radiation positions (from its radiation plane while one is being edited) to paste them onto other lights"""
    bl_idname = "em4.copy_radiation"
    bl_label = "Copy Positions"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        ob, _ls = _radiation_owner(context)
        return ob is not None and context.mode == 'OBJECT'

    def execute(self, context):
        light, ls = _radiation_owner(context)
        _clipboard["radiation"] = [tuple(p) for p in radiation_points(ls)]
        _clipboard["radiation_origin"] = tuple(light.matrix_world.translation)
        _clipboard["radiation_from"] = light.name
        _clipboard["radiation_dir"] = _facing(context, light)
        self.report({'INFO'}, "Copied the radiation positions of '%s'" % light.name)
        return {'FINISHED'}


_MIRROR_ITEMS = [
    ('AUTO', "Auto", "Mirror when the light sits on the other side of the model's centre line "
                     "than the copied light"),
    ('ON', "Mirror", "Always mirror"),
    ('OFF', "Off", "Never mirror"),
]


def _game_mirror(space, axes):
    """World 3x3 matrix that mirrors the given game axes (0 = front / back,
    1 = left / right, 2 = up / down) through the model origin, whatever the
    Forward / Up settings are."""
    cols = []
    for e in (Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0))):
        g = space.to_game(e)
        for i in axes:
            g[i] = -g[i]
        cols.append(space.to_blender(g))
    return Matrix((cols[0], cols[1], cols[2])).transposed()


def _lamp_parts(ob, lights, space):
    """The lights that make one lamp with ob (ob included)."""
    return [o for o in lights if o == ob or same_lamp(o, ob, space)]


def one_radiation_per_lamp(context, done, space):
    """The lights in done were just given radiation. In every lamp (lights at
    the same spot with the same timing) only one radiates: the one with the
    corona first, then one of done, then one that radiated already. Returns
    notes on the lights whose radiation was turned off."""
    lights = [o for o in context.scene.objects
              if o.light_settings.enable and not o.get(RADIATION_TAG)]
    was = {o: o.light_settings.radiate for o in lights}
    given = set(done)
    quiet = []
    for ob in done:
        parts = _lamp_parts(ob, lights, space)
        if ob not in parts:             # e.g. a light hidden from the scene's list
            parts.append(ob)
        best = min(parts, key=lambda o: (not o.light_settings.showcorona,
                                         o not in given, not was.get(o, False), o.name))
        ob.light_settings.radiate = ob == best
        if ob != best:
            quiet.append("'%s' (part of '%s')" % (ob.name, best.name))
        else:
            # a polygon-only part that radiated as well: the lamp keeps only
            # the radiation given here
            for o in parts:
                if o != ob and o not in given and o.light_settings.radiate:
                    o.light_settings.radiate = False
                    quiet.append("'%s' (part of '%s')" % (o.name, ob.name))
    return quiet


class EM4_OT_mirror_radiation(bpy.types.Operator):
    """Give the light on the other side of the vehicle an exact mirror image of this light's radiation area (finds the light at the mirrored spot)"""
    bl_idname = "em4.mirror_radiation"
    bl_label = "Mirror Radiation to Other Side"
    bl_options = {'REGISTER', 'UNDO'}

    mirror_x: BoolProperty(name="Left / Right", default=True)
    mirror_y: BoolProperty(name="Front / Back", default=False)
    tolerance: FloatProperty(
        name="Search Distance", default=30.0, min=1.0, max=500.0,
        description="How far (game units) from the mirrored spot the other light may be")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return context.mode == 'OBJECT' and ob is not None and ob.light_settings.enable \
            and bool(radiation_points(ob.light_settings))

    def execute(self, context):
        axes = [i for i, on in ((1, self.mirror_x), (0, self.mirror_y)) if on]
        if not axes:
            return {'CANCELLED'}
        space = gamedata.GameSpace.from_scene(context.scene)
        S = _game_mirror(space, axes).to_4x4()
        src = context.active_object
        target = S @ src.matrix_world.translation
        best, dist = None, None
        for ob in context.scene.objects:
            if ob is src or ob.get(RADIATION_TAG) or not ob.light_settings.enable:
                continue
            d = (ob.matrix_world.translation - target).length * space.k
            if d <= self.tolerance and (dist is None or d < dist):
                best, dist = ob, d
        if best is None:
            self.report({'WARNING'}, "No light within %g game units of the mirrored spot"
                        % self.tolerance)
            return {'CANCELLED'}
        pts = [S @ p for p in radiation_points(src.light_settings)]
        _store_radiation(best, best.light_settings, pts)
        self.report({'INFO'}, "Mirrored the radiation of %s onto %s" % (src.name, best.name))
        return {'FINISHED'}


class EM4_OT_paste_radiation(bpy.types.Operator):
    """Paste the copied radiation positions onto the selected lights. Lights on the other side of the vehicle get them mirrored. Only one light of a lamp radiates"""
    bl_idname = "em4.paste_radiation"
    bl_label = "Paste Positions"
    bl_options = {'REGISTER', 'UNDO'}

    place: EnumProperty(
        name="Place",
        items=[('RELATIVE', "Relative to Light",
                "Same radiation area around each light's corona as around the copied "
                "light's corona (moved along with the light, like Duplicate Light)"),
               ('EXACT', "Exact Positions",
                "The very same world positions as the copied light (mirrored through the "
                "model's centre when mirroring)")],
        default='RELATIVE')
    mirror_x: EnumProperty(
        name="Mirror Left / Right", items=_MIRROR_ITEMS, default='AUTO',
        description="Mirror the radiation across the model's centre line (left <-> right). "
                    "Auto: when the light is on the other side than the copied light")
    mirror_y: EnumProperty(
        name="Mirror Front / Back", items=_MIRROR_ITEMS, default='AUTO',
        description="Mirror the radiation front <-> back. Auto: when the light is in the "
                    "other half of the model (front / rear) than the copied light")
    flip_z: BoolProperty(name="Flip Up / Down", default=False,
                         description="Mirror the radiation height (for a light pointing down "
                                     "copied from one pointing up)")
    centre: FloatProperty(
        name="Centre Tolerance", default=3.0, min=0.0, max=1000.0,
        description="Lights closer than this to the centre line (game units) count as "
                    "being on it and are never mirrored automatically")
    turn_on: BoolProperty(name="Turn On Radiation",
                          description="Switch Radiation on for the lights pasted onto",
                          default=True)
    one_per_lamp: BoolProperty(
        name="One Radiation per Lamp", default=True,
        description="Lights at the same spot with the same timing are one lamp (a lit light "
                    "and its polygon-only parts): only one of them radiates - the one with "
                    "the corona - so the radiation is not drawn twice")
    turn: BoolProperty(
        name="Turn With Light", default=True,
        description="Relative to Light: when a light faces another way than the copied one "
                    "(after mirroring), turn the area round the light to match its lens")

    @classmethod
    def description(cls, context, properties):
        if _clipboard["radiation"] is None:
            return "Nothing copied yet - use Copy Positions on a light first"
        return ("Paste the radiation positions copied from %s onto the selected lights "
                "(relative to each light's corona, or the exact positions). Lights on the "
                "other side of the vehicle get them mirrored; only one light of a lamp "
                "radiates" % _clip_light_name("radiation_from"))

    @classmethod
    def poll(cls, context):
        return (_clipboard["radiation"] is not None and context.mode == 'OBJECT'
                and any(ob.light_settings.enable for ob in _paste_targets(context)))

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "place")
        sub = layout.row()
        sub.active = self.place == 'RELATIVE'
        sub.prop(self, "turn")
        col = layout.column(align=True)
        col.prop(self, "mirror_x")
        col.prop(self, "mirror_y")
        col.prop(self, "flip_z")
        layout.prop(self, "centre")
        layout.prop(self, "turn_on")
        sub = layout.row()
        sub.active = self.turn_on
        sub.prop(self, "one_per_lamp")

    def _mirror_axes(self, src_g, tgt_g):
        axes = []
        for i, mode in ((1, self.mirror_x), (0, self.mirror_y)):
            if mode == 'ON':
                axes.append(i)
            elif (mode == 'AUTO' and src_g[i] * tgt_g[i] < 0.0
                  and abs(src_g[i]) > self.centre and abs(tgt_g[i]) > self.centre):
                axes.append(i)
        if self.flip_z:
            axes.append(2)
        return axes

    def execute(self, context):
        space = gamedata.GameSpace.from_scene(context.scene)
        points = [Vector(p) for p in _clipboard["radiation"]]
        origin = Vector(_clipboard["radiation_origin"])
        src_g = space.to_game(origin)
        targets = [ob for ob in _paste_targets(context) if ob.light_settings.enable]
        done, skipped, mirrored = [], [], []
        src_dir = _clipboard.get("radiation_dir")
        surface = None
        turned = 0
        if self.turn and self.place == 'RELATIVE' and src_dir is not None:
            from .features import ModelSurface, world_up
            surface = ModelSurface(context)
            up = world_up(space)
        for ob in targets:
            ls = ob.light_settings
            tgt = ob.matrix_world.translation.copy()
            axes = self._mirror_axes(src_g, space.to_game(tgt))
            M = _game_mirror(space, axes) if axes else Matrix.Identity(3)
            if self.place == 'RELATIVE':
                pts = [tgt + M @ (p - origin) for p in points]
                d = _facing(context, ob, space, surface) if surface is not None else None
                yaw = _yaw(M @ Vector(src_dir), Vector(d), up) if d is not None else None
                if yaw is not None and math.radians(1.0) < abs(yaw) < math.radians(150.0):
                    Rz = Matrix.Rotation(yaw, 3, up)
                    pts = [tgt + Rz @ (p - tgt) for p in pts]
                    turned += 1
            else:
                pts = [M @ p for p in points]
            plane = radiation_plane(ls)
            if plane is not None:
                # the light is using its radiation plane: move its corners there
                if plane.mode == 'EDIT':
                    skipped.append(ob.name)
                    continue
                _claim_plane(ob, plane)
                set_plane_corners(plane, pts)
            elif ls.radiation_obj is not None:
                # another light's plane (this light is a copy) or a deleted one:
                # this light keeps its own positions only
                ls.radiation_obj = None
            set_radiation_points(ls, pts)
            done.append(ob)
            if axes:
                mirrored.append(ob.name)

        quiet = []
        if self.turn_on and done:
            if self.one_per_lamp:
                quiet = one_radiation_per_lamp(context, done, space)
            else:
                for ob in done:
                    ob.light_settings.radiate = True

        if skipped:
            self.report({'WARNING'}, "Leave Edit Mode on the radiation plane of: %s"
                        % ", ".join(skipped))
        msg = "Pasted the radiation positions of %s onto %d light%s" % (
            _clip_light_name("radiation_from"), len(done), "" if len(done) == 1 else "s")
        if mirrored:
            msg += ", mirrored on %s" % _short_list(mirrored)
        if quiet:
            msg += ". Radiation off on %s - one radiation per lamp" % _short_list(quiet)
        self.report({'INFO'}, msg)
        return {'FINISHED'} if done else {'CANCELLED'}


def _short_list(names, n=6):
    if len(names) <= n:
        return ", ".join(names)
    return "%s and %d more" % (", ".join(names[:n]), len(names) - n)


# ---------------------------------------------------------------------------
# Radiation outline: 3 - 8 corners
# ---------------------------------------------------------------------------

def _store_radiation(light, ls, pts, select=None):
    """New corners for a light: onto its radiation plane while it has one,
    and into Position 1 - N. select: corner index to leave selected on the
    plane (ready to move with G in Edit Mode)."""
    plane = radiation_plane(ls)
    if plane is None and ls.radiation_obj is not None and plane_owner(ls.radiation_obj) == light \
            and ls.radiation_obj.type == 'MESH' and ls.radiation_obj.users_collection:
        plane = ls.radiation_obj       # its own plane with a wrong corner count: fix it
    if plane is not None:
        _claim_plane(light, plane)
        set_plane_corners(plane, pts)
        me = plane.data
        for v in me.vertices:
            v.select = v.index == select
        for e in me.edges:
            e.select = False
        for p in me.polygons:
            p.select = False
    set_radiation_points(ls, pts)


_NEW_CORNER = "em4_new_corner"      # object property: world position of the corner '+' added


def _tri_area(a, b, c):
    return 0.5 * (b - a).cross(c - a).length


def _corner_poll(context):
    """The active light, or its radiation plane in Object or Edit Mode."""
    ob, ls = _radiation_owner(context)
    if ob is None:
        return False
    if context.mode == 'OBJECT':
        return True
    act = context.active_object
    return context.mode == 'EDIT_MESH' and act is not None and act == ls.radiation_obj


def _selected_corners(light, ls):
    """Corner indices (outline order) of the plane vertices selected in Edit
    Mode, or []."""
    plane = ls.radiation_obj
    if plane is None or plane.type != 'MESH' or plane_owner(plane) != light:
        return []
    me = plane.data
    if len(me.polygons) == 1 and len(me.polygons[0].vertices) == len(me.vertices):
        order = list(me.polygons[0].vertices)
    else:
        order = list(range(len(me.vertices)))
    return sorted(order.index(v.index) for v in me.vertices if v.select and v.index in order)


def outward_corner(pts, i, push=0.25, keep_convex=True):
    """A new corner for the edge from corner i to the next one: half way
    along it, pushed out of the shape (in its plane) by push x the edge
    length, so the outline really changes and the new corner is easy to
    grab. With keep_convex it is pushed less when the shape would get a dent
    (convex shapes export cleanly)."""
    n = len(pts)
    a, b = pts[i], pts[(i + 1) % n]
    mid = (a + b) * 0.5
    edge = b - a
    normal = newell(pts)
    if normal.length < 1e-12 or edge.length < 1e-12 or push <= 0.0:
        return mid
    out = edge.cross(normal.normalized())
    if out.length < 1e-12:
        return mid
    out.normalize()
    centre = sum(pts, Vector((0.0, 0.0, 0.0))) / n
    if out.dot(mid - centre) < 0.0:
        out = -out
    f = push
    while f > 0.01:
        cand = mid + out * edge.length * f
        if not keep_convex or is_convex(pts[:i + 1] + [cand] + pts[i + 1:]):
            return cand
        f *= 0.5
    return mid


class EM4_OT_radiation_add_corner(bpy.types.Operator):
    """Add a corner to the radiation area (up to 8) for more complex ground shapes. The new corner is pushed out of the edge so the shape grows, and is left selected on the radiation plane (G to move it in Edit Mode). The game uses 4 corners per light: other shapes are exported as several 4-corner areas that flash together"""
    bl_idname = "em4.radiation_add_corner"
    bl_label = "Add Corner"
    bl_options = {'REGISTER', 'UNDO'}

    corner: IntProperty(
        name="After Corner", default=0, min=0, max=RAD_MAX_CORNERS,
        description="Add the new corner on the edge after this corner (0 = the selected "
                    "plane corner / edge, else the longest edge)")
    push: FloatProperty(
        name="Push Out", default=0.25, min=0.0, max=1.0, subtype='FACTOR',
        description="How far the new corner sticks out of the edge, as a part of the edge "
                    "length (0 = on the edge)")
    keep_convex: BoolProperty(
        name="Keep Convex", default=True,
        description="Push the new corner out less when the shape would get a dent")

    @classmethod
    def poll(cls, context):
        return _corner_poll(context)

    def execute(self, context):
        light, ls = _radiation_owner(context)
        edit = context.mode == 'EDIT_MESH'
        if edit:
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            pts = radiation_points(ls)
            n = len(pts)
            if n >= RAD_MAX_CORNERS:
                self.report({'WARNING'}, "The radiation area already has %d corners - the most "
                                         "allowed" % RAD_MAX_CORNERS)
                return {'CANCELLED'}
            sel = _selected_corners(light, ls) if radiation_plane(ls) is not None else []
            if 1 <= self.corner <= n:
                i = self.corner - 1
            elif len(sel) == 2 and (sel[1] - sel[0] == 1 or (sel[0] == 0 and sel[1] == n - 1)):
                i = sel[0] if sel[1] - sel[0] == 1 else n - 1     # the selected edge
            elif len(sel) == 1:
                i = sel[0]                                         # after the selected corner
            else:
                i = max(range(n), key=lambda k: (pts[(k + 1) % n] - pts[k]).length)
            new = outward_corner(pts, i, self.push, self.keep_convex)
            pts.insert(i + 1, new)
            _store_radiation(light, ls, pts, select=i + 1)
            # '-' right after '+' takes this corner off again
            light[_NEW_CORNER] = list(new)
        finally:
            if edit:
                bpy.ops.object.mode_set(mode='EDIT')
        self.report({'INFO'}, "Radiation area of '%s' has %d corners now (corner %d is new)"
                    % (light.name, n + 1, i + 2))
        return {'FINISHED'}


class EM4_OT_radiation_remove_corner(bpy.types.Operator):
    """Remove a corner from the radiation area (at least 3 corners stay): the selected plane corner, else the one that changes the shape least"""
    bl_idname = "em4.radiation_remove_corner"
    bl_label = "Remove Corner"
    bl_options = {'REGISTER', 'UNDO'}

    corner: IntProperty(
        name="Corner", default=0, min=0, max=RAD_MAX_CORNERS,
        description="Corner to remove (0 = the selected plane corner, else the one that "
                    "changes the shape least)")

    @classmethod
    def poll(cls, context):
        return _corner_poll(context)

    def execute(self, context):
        light, ls = _radiation_owner(context)
        edit = context.mode == 'EDIT_MESH'
        if edit:
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            pts = radiation_points(ls)
            n = len(pts)
            if n <= RAD_MIN_CORNERS:
                self.report({'WARNING'}, "A radiation area needs at least %d corners - "
                                         "nothing was removed" % RAD_MIN_CORNERS)
                return {'CANCELLED'}
            sel = _selected_corners(light, ls) if radiation_plane(ls) is not None else []
            last = light.get(_NEW_CORNER)
            last = [k for k in range(n) if last is not None and len(last) == 3
                    and (pts[k] - Vector(last)).length < 1e-5]
            if 1 <= self.corner <= n:
                i = self.corner - 1
            elif len(sel) == 1:
                i = sel[0]
            elif last:
                i = last[0]               # the corner '+' just added
            else:
                i = min(range(n), key=lambda k: _tri_area(pts[k - 1], pts[k], pts[(k + 1) % n]))
            del pts[i]
            _store_radiation(light, ls, pts)
            light.pop(_NEW_CORNER, None)
        finally:
            if edit:
                bpy.ops.object.mode_set(mode='EDIT')
        self.report({'INFO'}, "Removed corner %d - the radiation area of '%s' has %d corners"
                    % (i + 1, light.name, n - 1))
        return {'FINISHED'}


class EM4_OT_radiation_reset(bpy.types.Operator):
    """Give the light a new radiation area on the ground below its corona (a square or regular shape with 3 - 8 corners)"""
    bl_idname = "em4.radiation_reset"
    bl_label = "New Radiation Area"
    bl_options = {'REGISTER', 'UNDO'}

    size: FloatProperty(name="Size", default=100.0, min=1.0, max=4000.0,
                        description="Width of the area in game units")
    corners: IntProperty(name="Corners", default=4, min=RAD_MIN_CORNERS, max=RAD_MAX_CORNERS)
    height: FloatProperty(name="Ground Height", default=0.0, min=-COORD_MAX, max=COORD_MAX,
                          description="Height of the area in game units (0 = the model's "
                                      "ground, where game radiation lies)")
    turn_on: BoolProperty(name="Turn On Radiation", default=True)

    @classmethod
    def poll(cls, context):
        ob, _ls = _radiation_owner(context)
        return ob is not None and context.mode == 'OBJECT'

    def execute(self, context):
        light, ls = _radiation_owner(context)
        space = gamedata.GameSpace.from_scene(context.scene)
        g = space.to_game(light.matrix_world.translation)
        r = 0.5 * self.size
        if self.corners == 4:
            r *= math.sqrt(2.0)          # a square of the given width
        start = math.pi / 4.0 if self.corners == 4 else math.pi / 2.0
        pts = []
        for i in range(self.corners):
            a = start + 2.0 * math.pi * i / self.corners
            pts.append(space.to_blender((g.x + r * math.cos(a), g.y + r * math.sin(a), self.height)))
        _store_radiation(light, ls, pts)
        if self.turn_on:
            ls.radiate = True
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Copy / paste a part of the settings: flashing or corona
# ---------------------------------------------------------------------------

_PARTS = {
    'FLASH': ("Flashing", ("flashfreq", "flashoffs", "intensitylimit", "capint",
                           "flash_burst", "burst_gap", "burst_custom", "extra_flashes")),
    'CORONA': ("Corona", ("showcorona", "corona", "coronatex", "coronatex_name", "lightcolor")),
}
_PART_ITEMS = [('FLASH', "Flashing", "Flash Frequency, Flash Offset, Intensity Limit, "
                                     "Cap Intensity, Multi-Flash (also each flash)"),
               ('CORONA', "Corona", "Show Corona, Corona Size, Corona Texture, Light Color")]


def _read_part(ls, part):
    data = {}
    for ident in _PARTS[part][1]:
        if ident == "extra_flashes":
            data[ident] = _flash_items(ls)
        elif ident in TEXTURE_PROPS:
            data[ident] = texture_name(ls, ident)
        else:
            data[ident] = _plain(getattr(ls, ident))
    return data


class EM4_OT_copy_part(bpy.types.Operator):
    """Copy only the flashing or only the corona of the active light"""
    bl_idname = "em4.copy_part"
    bl_label = "Copy"
    bl_options = {'REGISTER'}

    part: EnumProperty(name="Part", items=_PART_ITEMS, default='FLASH')

    @classmethod
    def description(cls, context, properties):
        return "Copy only the %s of the active light (%s)" % (
            _PARTS[properties.part][0].lower(), ", ".join(_PARTS[properties.part][1][:4]))

    @classmethod
    def poll(cls, context):
        return _light_poll(context)

    def execute(self, context):
        ob = context.active_object
        _clipboard["part_" + self.part] = _read_part(ob.light_settings, self.part)
        _clipboard["part_%s_from" % self.part] = ob.name
        self.report({'INFO'}, "Copied the %s of '%s'" % (_PARTS[self.part][0].lower(), ob.name))
        return {'FINISHED'}


class EM4_OT_paste_part(bpy.types.Operator):
    """Paste the copied flashing or corona onto the selected lights"""
    bl_idname = "em4.paste_part"
    bl_label = "Paste"
    bl_options = {'REGISTER', 'UNDO'}

    part: EnumProperty(name="Part", items=_PART_ITEMS, default='FLASH')
    offset_step: FloatProperty(
        name="Flash Offset Step", default=0.0, min=-FLASHOFFS_MAX, max=FLASHOFFS_MAX, step=5,
        description="Flashing only: added to the Flash Offset of each further light, in name "
                    "order (2.0 = one flash cycle: 1.0 = alternating, 0.5 = four-step chase)")

    @classmethod
    def description(cls, context, properties):
        data = _clipboard.get("part_" + properties.part)
        name = _PARTS[properties.part][0].lower()
        if data is None:
            return "Nothing copied yet - use Copy %s on a light first" % _PARTS[properties.part][0]
        return "Paste the %s copied from '%s' onto the selected lights" % (
            name, _clipboard.get("part_%s_from" % properties.part, ""))

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(
            ob.light_settings.enable for ob in _paste_targets(context))

    def draw(self, context):
        self.layout.use_property_split = True
        self.layout.prop(self, "part")
        if self.part == 'FLASH':
            self.layout.prop(self, "offset_step")

    def execute(self, context):
        data = _clipboard.get("part_" + self.part)
        if data is None:
            self.report({'WARNING'}, "Nothing copied yet - use Copy %s first"
                        % _PARTS[self.part][0])
            return {'CANCELLED'}
        targets = sorted((ob for ob in _paste_targets(context) if ob.light_settings.enable),
                         key=lambda o: export_e4p._natural_key(o.name))
        for n, ob in enumerate(targets):
            ls = ob.light_settings
            for ident, value in data.items():
                if ident == "extra_flashes":
                    set_extra_flashes(ls, value)
                    continue
                try:
                    setattr(ls, ident, value)     # limited to the game's range here
                except (TypeError, ValueError):
                    pass
            if self.part == 'FLASH' and self.offset_step:
                step = self.offset_step * n
                ls.flashoffs = (data["flashoffs"] + step) % FLASHOFFS_MAX
                for f in ls.extra_flashes:       # the whole Multi-Flash moves along
                    f.flashoffs = (f.flashoffs + step) % FLASHOFFS_MAX
        self.report({'INFO'}, "Pasted the %s of '%s' onto %d light%s" % (
            _PARTS[self.part][0].lower(), _clipboard.get("part_%s_from" % self.part, ""),
            len(targets), "" if len(targets) == 1 else "s"))
        return {'FINISHED'} if targets else {'CANCELLED'}


# ---------------------------------------------------------------------------
# Recalculate the light polygons from the model they were made from
# ---------------------------------------------------------------------------

def _poly_centroid(mw, me, indices):
    total, acc = 0.0, Vector((0.0, 0.0, 0.0))
    for i in indices:
        p = me.polygons[i]
        a = max(p.area, 1e-12)
        acc += (mw @ p.center) * a
        total += a
    return acc / total if total else None


def match_source_faces(light, src, tolerance, space=None):
    """Faces of src behind (or on) the light's polygons - the nearest layer of
    a similar shape (shapes.match_behind). tolerance in Blender units."""
    from .shapes import match_behind
    space = space or gamedata.GameSpace.from_scene(bpy.context.scene)
    on = space.length_to_game(tolerance)
    faces, _info = match_behind(light, src, space, on_tol=on, depth=max(10.0, 3.0 * on))
    return faces              # faces of src's own mesh (no modifiers)


SRC_EVAL = "em4_src_eval"   # object property: SRC_FACES are of the model with its modifiers


def build_from_source(light, src, faces, angle, mesh=None):
    """Replace the light's mesh with these faces of src (mesh: the mesh to
    take them from, e.g. the model with its modifiers; default its own),
    merged like Create EM4 Light does. The light keeps its origin (corona)
    and transform."""
    import bmesh
    keep = set(faces)
    bm = bmesh.new()
    bm.from_mesh(mesh or src.data)
    bm.faces.ensure_lookup_table()
    drop = [f for f in bm.faces if f.index not in keep]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context='FACES')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    if angle > 0.0 and bm.faces:
        # the same as the Decimate (Planar) modifier Create EM4 Light uses
        bmesh.ops.dissolve_limit(bm, angle_limit=angle, use_dissolve_boundaries=False,
                                 verts=list(bm.verts), edges=list(bm.edges), delimit=set())
    m = light.matrix_world.inverted() @ src.matrix_world
    bm.transform(m)
    if m.determinant() < 0.0:
        # model or light mirrored with a negative scale: keep the faces
        # pointing out of the model
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    old = light.data
    me = bpy.data.meshes.new(old.name)
    bm.to_mesh(me)
    bm.free()
    for layer in list(me.uv_layers):
        me.uv_layers.remove(layer)
    me.update()
    light.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me.name = light.name
    return len(me.polygons)


class EM4_OT_recalc_polygons(bpy.types.Operator):
    """Make the light polygons again from the model (every selected light at once): the faces the light was made from, else the nearest model faces of about the light's shape behind it - never faces reaching far past it. A light scaled or edited since it was made keeps its new shape, laid onto the model surface. Finds the model by itself when 'Made From' is empty. A part of the model made a light (a lamp model) stays in the model as it is, and a new light is made from its front. The corona goes to the middle of the new polygons"""
    bl_idname = "em4.recalc_polygons"
    bl_label = "Recalculate Polygons"
    bl_options = {'REGISTER', 'UNDO'}

    method: EnumProperty(
        name="Faces",
        items=[('AUTO', "Auto", "Scaled or edited since it was made: keep its shape, laid "
                                "onto the model. Else the faces it was made from while it is "
                                "still on them, else the model faces behind it when they have "
                                "its shape, else keep its shape"),
               ('STORED', "As Made", "The faces the light was made from (Create EM4 Light)"),
               ('MATCH', "Behind the Light", "The nearest model faces of about the light's "
                                             "shape behind (or on) its polygons"),
               ('SHAPE', "Keep Shape", "The light's own polygons as they are (scaled, edited), "
                                       "each corner laid onto the model surface behind it")],
        default='AUTO')
    merge_angle: FloatProperty(
        name="Merge Face Angle", subtype='ANGLE', default=math.radians(5.0),
        min=0.0, max=math.radians(90.0),
        description="Faces meeting at less than this angle are merged into one (default: the "
                    "angle the light was made with)")
    depth: FloatProperty(
        name="Search Depth", default=12.0, min=0.5, max=200.0,
        description="Behind the Light: how far behind the light's polygons (game units) model "
                    "faces are looked for. The nearest layer of a similar shape is taken")
    tolerance: FloatProperty(
        name="In Front", default=6.0, min=0.01, max=50.0,
        description="Behind the Light: how far in front of the light's polygons (game units) a "
                    "model face may be (a mirrored light can end up a little inside the model)")
    simplify: BoolProperty(
        name="Simple Shapes", default=True,
        description="Replace faces by one rectangle or convex outline where it covers them (at "
                    "most 15 % bigger), so the light uses fewer game polygons")
    centre_corona: BoolProperty(
        name="Corona to the Middle", default=True,
        description="Put the corona in the middle of the new polygons (inside the model when "
                    "the light has 'Corona Inside Model')")

    all_selected: BoolProperty(
        name="All Selected Lights", default=True,
        description="Recalculate every selected light (else only the active one)")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(_recalc_targets(context, True))

    def execute(self, context):
        lights = _recalc_targets(context, self.all_selected)
        if not lights:
            self.report({'ERROR'}, "Select a light with polygons")
            return {'CANCELLED'}
        angle = self.merge_angle if self.properties.is_property_set("merge_angle") else None
        results = []
        made = []
        for light in lights:
            try:
                results.append((light, recalc_light(
                    context, light, self.method, angle, self.depth, self.tolerance,
                    self.simplify, self.centre_corona, made=made)))
            except (RuntimeError, ValueError) as exc:
                results.append((light, ('ERROR', "'%s': %s" % (light.name, exc))))
        if made:
            # model parts given back to the model: their new lights are
            # selected instead (the parts are no lights any more)
            keep = [o for o in context.selected_objects
                    if o.type == 'MESH' and o.light_settings.enable]
            act = context.view_layer.objects.active
            select_new(context, made + [o for o in keep if o not in made])
            if act is not None and act.light_settings.enable:
                context.view_layer.objects.active = act
        done = [r for r in results if r[1][0] == 'INFO']
        if len(results) == 1:
            level, msg = results[0][1]
            self.report({level}, msg)
            return {'FINISHED'} if done else {'CANCELLED'}
        rest = [m for _l, (lvl, m) in results if lvl != 'INFO']
        msg = "Recalculated %d of %d lights" % (len(done), len(results))
        if rest:
            msg += " - not changed: " + "; ".join(rest[:3]) + (" ..." if len(rest) > 3 else "")
        self.report({'INFO'} if done else {'WARNING'}, msg)
        return {'FINISHED'} if done else {'CANCELLED'}


def _recalc_targets(context, all_selected):
    """The lights Recalculate works on: the selected light meshes (the active
    one first), or only the active one."""
    def ok(o):
        return o is not None and o.type == 'MESH' and o.light_settings.enable

    act = context.active_object
    if not all_selected:
        return [act] if ok(act) else []
    out = [act] if ok(act) and act.select_get() else []
    out += [o for o in context.selected_objects if ok(o) and o != act]
    if not out and ok(act):
        out = [act]
    return out


def light_from_part(context, part, angle, simplify=True, centre_corona=True):
    """Recalculate Polygons on a part of the model that was made a light
    (shapes.is_model_part): the part goes back to the model as it is (its
    faces untouched, no longer a light, so the model export has it again)
    and a new light is made from its front faces - the lens as seen from
    the way the lamp faces, merged and simplified like Create EM4 Light -
    with the part's light settings. Returns (level, message, new light)."""
    from .features import ModelFrame
    from .polygons import Limits
    from .shapes import (front_faces, lens_groups, part_facing, place_corona, remember_shape,
                         simplify_light)
    space = gamedata.GameSpace.from_scene(context.scene)
    pls = part.light_settings
    n = part_facing(part, space, ModelFrame.from_scene(context, space))
    faces = front_faces(part, n)
    if not faces:
        return 'ERROR', ("'%s' is a part of the model, but none of its faces faces the front - "
                         "select its lens faces in Edit Mode and use Create EM4 Light"
                         % part.name), None
    name = LIGHT_TYPE_NAMES.get(pls.lighttype, "Light")
    light = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    exi_collection(context.scene).objects.link(light)
    # where the part is: same parent, same transform (the corona moves to
    # the middle of the polygons below)
    light.parent = part.parent
    light.parent_type = part.parent_type
    if part.parent_type == 'BONE':
        light.parent_bone = part.parent_bone
    elif part.parent_type in {'VERTEX', 'VERTEX_3'}:
        light.parent_vertices = tuple(part.parent_vertices)
    light.matrix_parent_inverse = part.matrix_parent_inverse.copy()
    light.matrix_world = part.matrix_world.copy()
    ls = light.light_settings
    copy_light_settings(pls, ls)       # also the radiation corners, as positions
    for ident in ("light_index", "use_pattern", "pattern", "pattern_groups"):
        setattr(ls, ident, getattr(pls, ident))
    plane = radiation_plane(pls)
    if plane is not None:              # the part's radiation plane goes with it
        ls.radiation_obj = plane
        plane[RADIATION_TAG] = light.name
    ls.enable = True
    ls.poly_source = part
    light[SRC_FACES] = sorted(faces)
    light[SRC_ANGLE] = float(angle)
    build_from_source(light, part, faces, angle)
    lenses = len(lens_groups(part.data, faces,
                             to_game=lambda co: space.to_game(part.matrix_world @ co)))
    if simplify:
        _a, n_polys = simplify_light(light, Limits.from_scene(context.scene), space=space)
    else:
        n_polys = len(light.data.polygons)
    if centre_corona:
        place_corona(light, space)
    remember_shape(light)
    # the part is a model part again
    pls.radiation_obj = None
    pls.enable = False
    preview.clear_poly_cache()
    return 'INFO', ("'%s' is a part of the model: it stays in the model as it was, and the new "
                    "light '%s' was made from its %d front face%s (%d polygon%s)%s" % (
                        part.name, light.name, len(faces), "" if len(faces) == 1 else "s",
                        n_polys, "" if n_polys == 1 else "s",
                        " - %d separate lenses: Build Light Bar makes a lamp of each" % lenses
                        if lenses > 1 else "")), light


def recalc_light(context, light, method='AUTO', merge_angle=None, depth=12.0,
                 tolerance=6.0, simplify=True, centre_corona=True, ignore_changed=False,
                 made=None):
    """Recalculate Polygons on one light (see EM4_OT_recalc_polygons).
    merge_angle None: the angle the light was made with (else 5 degrees).
    ignore_changed: in AUTO, a light scaled or edited since it was made still
    gets the model faces behind it when they have its shape (Join Lights).
    A part of the model made a light gets a new light of its own instead
    (light_from_part), appended to made (a list) when given.
    Returns (level, message): 'INFO' done, 'WARNING' nothing changed,
    'ERROR' could not run."""
    from .polygons import Limits
    from .shapes import (FIT_MIN, find_model_faces, free_model_mesh, is_model_part,
                         model_mesh, place_corona, simplify_light)
    ls = light.light_settings
    space = gamedata.GameSpace.from_scene(context.scene)
    src = ls.poly_source
    if src is not None and (src.type != 'MESH' or src == light):
        src = None
    if src is not None and src.mode == 'EDIT':
        return 'ERROR', "Leave Edit Mode on '%s' first" % src.name
    if light.mode == 'EDIT':
        return 'ERROR', "Leave Edit Mode on '%s' first" % light.name
    tol = tolerance / space.k
    if merge_angle is None:
        angle = float(light[SRC_ANGLE]) if SRC_ANGLE in light else math.radians(5.0)
    else:
        angle = merge_angle
    if is_model_part(light, space):
        # its faces are the lamp: never replace them by faces of the model
        # behind it (the panel it sits on)
        level, msg, new = light_from_part(context, light, angle, simplify, centre_corona)
        if new is not None and made is not None:
            made.append(new)
        return level, msg

    from .shapes import SRC_KEEP, remember_shape, shape_changed, snap_outline
    changed = shape_changed(light)          # None: made before 3.2
    mode = method
    if mode == 'AUTO' and not ignore_changed and (changed or light.get(SRC_KEEP)):
        mode = 'SHAPE'                       # scaled / edited: its own shape
    faces, how, found, mesh, tmp = None, "", "", None, False
    stored = [int(i) for i in light.get(SRC_FACES, [])]
    if mode in {'AUTO', 'STORED'} and src is not None and stored:
        # the faces it was made from (of the model as shown when they were)
        mesh, tmp = model_mesh(src) if light.get(SRC_EVAL) else (src.data, False)
        n_src = len(mesh.polygons)
        use = all(0 <= i < n_src for i in stored)
        if use and mode == 'AUTO' and light.data.polygons:
            # a copy moved elsewhere (Shift+D), or the model changed: the
            # stored faces must still be where the light is, about as big
            # (a light made before 3.2 may have been scaled since: closer)
            here = _poly_centroid(light.matrix_world, light.data,
                                  range(len(light.data.polygons)))
            there = _poly_centroid(src.matrix_world, mesh, stored)
            size = max(light.dimensions) if light.dimensions.length else 0.0
            sl = abs(light.matrix_world.to_3x3().determinant()) ** (2.0 / 3.0)
            ss = abs(src.matrix_world.to_3x3().determinant()) ** (2.0 / 3.0)
            a_here = sum(p.area for p in light.data.polygons) * sl
            a_there = sum(mesh.polygons[i].area for i in stored) * ss
            ratio = min(a_here, a_there) / max(a_here, a_there, 1e-18)
            use = (here - there).length <= max(4.0 * tol, 0.5 * size) and \
                ratio > (0.4 if changed is False else 0.85)
        if use:
            faces, how = stored, "the faces it was made from"
        else:
            free_model_mesh(mesh, tmp)
            mesh, tmp = None, False
    if faces is None and mode == 'STORED':
        return 'ERROR', ("'%s': the faces it was made from are not known (or the model "
                         "changed) - use 'Behind the Light'" % light.name)
    if not light.data.polygons:
        free_model_mesh(mesh, tmp)
        return 'ERROR', "'%s' has no polygons" % light.name
    info = None
    new_src = None
    if faces is None and mode in {'AUTO', 'MATCH'}:
        # every model mesh of the scene as shown (a Mirror modifier's other
        # side included); 'Made From' first when it matches well
        new_src, faces, info, mesh, tmp = find_model_faces(
            context, light, space, tolerance, depth, prefer=src)
        if mode == 'AUTO' and new_src is not None and info['similar'] < 0.8:
            # no model faces of its shape (e.g. it covers part of a lens):
            # keep its own shape; the faces only if that finds no surface
            mode = 'SHAPE'
        elif mode == 'AUTO' and new_src is None and info is not None:
            # only faces reaching far past it (the panel a small lamp sits
            # on): keep its own shape, laid onto them
            mode = 'SHAPE'
        elif new_src is None:
            faces = None
    if mode == 'SHAPE':
        if light.data.users > 1:
            light.data = light.data.copy()
        ob, sinfo = snap_outline(context, light, space, tolerance, depth, prefer=src)
        if ob is not None:
            free_model_mesh(mesh, tmp)
            if ob != src:
                found = " (model '%s'%s)" % (ob.name, ", was '%s'" % src.name if src else "")
            ls.poly_source = ob
            for key in (SRC_FACES, SRC_EVAL):
                light.pop(key, None)
            if centre_corona:
                place_corona(light, space)
            remember_shape(light, keep=True, cut=bool(sinfo['cut']))
            preview.clear_poly_cache()
            return 'INFO', ("Kept the shape of '%s'%s and laid it on '%s': %d of %d "
                            "corners on the model, moved up to %.2f units%s%s%s" % (
                                light.name, " (scaled or edited)" if changed else "",
                                ob.name, sinfo['landed'], sinfo['corners'],
                                sinfo['moved'],
                                ", %d corner%s on straight edges removed" % (
                                    sinfo['tidied'], "" if sinfo['tidied'] == 1 else "s")
                                if sinfo['tidied'] else "",
                                ", cut into %d polygons to follow the curve" % sinfo['cut']
                                if sinfo['cut'] else "",
                                found))
        if not faces:
            free_model_mesh(mesh, tmp)
            return 'WARNING', ("No model surface lies behind most corners of '%s' "
                               "(Search Depth %.1f, In Front %.1f game units) - "
                               "nothing changed" % (light.name, depth, tolerance))
    if faces is None or (new_src is None and not stored):
        free_model_mesh(mesh, tmp)
        why = ""
        if new_src is None and info is not None and info.get('fit', 1.0) < FIT_MIN:
            why = (". The faces behind it on '%s' reach far past its outline (only %d%% of "
                   "them lie under it): taking them would spread the light across the model "
                   "- Keep Shape lays it on as it is" % (info.get('model', "?"),
                                                         round(100 * info['fit'])))
        return 'WARNING', ("No model faces of a similar shape lie behind '%s' "
                           "(Search Depth %.1f, In Front %.1f game units) - "
                           "nothing changed%s" % (light.name, depth, tolerance, why))
    if new_src is not None:
        if new_src != src:
            found = " (model '%s'%s)" % (new_src.name, ", was '%s'" % src.name if src else "")
        src = new_src
        ls.poly_source = src
        how = "the model faces behind it (%.1f units %s, %d%% alike)" % (
            abs(info['depth']), "behind" if info['depth'] <= 0.0 else "in front",
            round(100 * info['similar']))
    shared = light.data.users > 1
    try:
        n = build_from_source(light, src, faces, angle, mesh)
    finally:
        free_model_mesh(mesh, tmp)
    light[SRC_FACES] = sorted(set(faces))
    light[SRC_ANGLE] = angle
    if tmp:
        light[SRC_EVAL] = 1          # indices of the model with its modifiers
    else:
        light.pop(SRC_EVAL, None)
    if simplify:
        _a, n = simplify_light(light, Limits.from_scene(context.scene))
    if centre_corona:
        place_corona(light, space)
    remember_shape(light)
    preview.clear_poly_cache()
    return 'INFO', ("Recalculated '%s' from %s of '%s': %d face%s -> %d polygon%s%s%s"
                    % (light.name, how, src.name, len(faces), "" if len(faces) == 1 else "s",
                       n, "" if n == 1 else "s", found,
                       " (its polygons were shared with other lights: only it got the new "
                       "ones)" if shared else ""))


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

class EM4_OT_check_lights(bpy.types.Operator):
    """Run all export checks on the scene's lights without writing a file: double radiation, values out of the game's range, invisible lights, too small polygons, light count"""
    bl_idname = "em4.check_lights"
    bl_label = "Check Lights"
    bl_options = {'REGISTER'}

    use_selection: BoolProperty(name="Selected Only", default=False)
    _warnings = []
    _summary = ""

    def execute(self, context):
        if context.mode != 'OBJECT':
            self.report({'WARNING'}, "Switch to Object Mode first")
            return {'CANCELLED'}
        stats = export_e4p.check_lights(context, self.use_selection)
        EM4_OT_check_lights._warnings = list(stats.warnings)
        EM4_OT_check_lights._summary = "%d light objects -> %d game lights (%d extra)" % (
            stats.objects, stats.lights, stats.extra_lights)
        for w in stats.warnings[:50]:
            self.report({'WARNING'}, w)
        self.report({'INFO'}, "%s, %d warning%s" % (
            EM4_OT_check_lights._summary, len(stats.warnings),
            "" if len(stats.warnings) == 1 else "s"))
        return {'FINISHED'}

    def invoke(self, context, event):
        result = self.execute(context)
        if 'FINISHED' in result:
            return context.window_manager.invoke_popup(self, width=560)
        return result

    def draw(self, context):
        col = self.layout.column(align=True)
        col.label(text=EM4_OT_check_lights._summary, icon='INFO')
        if not EM4_OT_check_lights._warnings:
            col.label(text="No problems found", icon='CHECKMARK')
        for w in EM4_OT_check_lights._warnings[:40]:
            alert_label(col, w)
        if len(EM4_OT_check_lights._warnings) > 40:
            col.label(text="... %d more (see the Info editor)"
                      % (len(EM4_OT_check_lights._warnings) - 40))


class EM4_OT_fix_double_radiation(bpy.types.Operator):
    """Turn Radiation off on the extra lights of lamps that radiate twice (lights at the same spot with the same timing). The light with the corona keeps its radiation"""
    bl_idname = "em4.fix_double_radiation"
    bl_label = "Fix Double Radiation"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        space = gamedata.GameSpace.from_scene(context.scene)
        lights = [o for o in context.scene.objects
                  if o.light_settings.enable and not o.get(RADIATION_TAG)]
        off = []
        for ob in lights:
            if not ob.light_settings.radiate:
                continue
            parts = [o for o in _lamp_parts(ob, lights, space) if o.light_settings.radiate]
            if len(parts) < 2:
                continue
            best = min(parts, key=lambda o: (not o.light_settings.showcorona, o.name))
            for o in parts:
                if o != best:
                    o.light_settings.radiate = False
                    off.append(o.name)
        if off:
            self.report({'INFO'}, "Radiation turned off on %s" % _short_list(off))
        else:
            self.report({'INFO'}, "No lamp radiates twice")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Texture / mod / folder pickers
# ---------------------------------------------------------------------------

_texture_items_cache = []


def _texture_items(self, context):
    global _texture_items_cache
    kind = TEXTURE_PROPS[self.prop][2] if self.prop in TEXTURE_PROPS else gamedata.CORONA
    items = []
    tex = gamedata.list_textures(kind, context.scene)
    if kind == gamedata.CORONA:
        # grouped by colour; the colour is in the label, so typing 'red' finds them
        from .workbench import COLOR_NAMES, COLOR_ORDER, corona_color
        tex = sorted(tex, key=lambda t: (COLOR_ORDER[corona_color(t[0])], t[0].lower()))
        for i, (name, source) in enumerate(tex):
            items.append((name, "%s  -  %s" % (COLOR_NAMES[corona_color(name)], name),
                          "From the %s folder" % source,
                          'FILE_IMAGE' if source == 'game' else 'PACKAGE', i))
    else:
        # the look in the label, so typing 'glow' or 'beam' finds them
        from .properties import lightmap_info
        for i, (name, source) in enumerate(tex):
            look, desc = lightmap_info(name)[:2]
            label = "%s  -  %s" % (name, look) if look else name
            tip = "From the %s folder" % source
            if desc and self.prop == "lightmap_name":
                tip = "%s. %s" % (desc, tip)
            items.append((name, label, tip, 'FILE_IMAGE' if source == 'game' else 'PACKAGE', i))
    if not items:
        items = [('NONE', "No textures found - set the game / mod folder", "", 'ERROR', 0)]
    _texture_items_cache = items     # keep the strings alive (Blender requirement)
    return items


class EM4_OT_pick_texture(bpy.types.Operator):
    """Choose a texture from the mod / game folders (sets it on all selected lights)"""
    bl_idname = "em4.pick_texture"
    bl_label = "Choose Texture"
    bl_options = {'REGISTER', 'UNDO'}
    bl_property = "texture"

    prop: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    texture: EnumProperty(name="Texture", items=_texture_items)

    @classmethod
    def description(cls, context, properties):
        if properties.prop == "lightmap_name" and properties.name:
            from .properties import lightmap_info
            desc = lightmap_info(properties.name)[1]
            if desc:
                return "%s: %s (sets it on all selected lights)" % (properties.name, desc)
        return cls.__doc__

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def invoke(self, context, event):
        if self.name:
            return self.execute(context)
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        tex = self.name or self.texture
        if self.prop not in TEXTURE_PROPS or not tex or tex == 'NONE':
            return {'CANCELLED'}
        targets = [context.object] + [o for o in context.selected_editable_objects
                                      if o != context.object and o.light_settings.enable]
        for ob in targets:
            setattr(ob.light_settings, self.prop, tex)
        return {'FINISHED'}


_mod_items_cache = []


def _mod_items(self, context):
    global _mod_items_cache
    mods = gamedata.list_mods()
    items = [(m, m, "", 'PACKAGE', i) for i, m in enumerate(mods)]
    if not items:
        items = [('NONE', "No mods found - set the Emergency 4 folder first", "", 'ERROR', 0)]
    _mod_items_cache = items
    return items


class EM4_OT_pick_mod(bpy.types.Operator):
    """Choose one of the installed mods (Emergency 4/Mods) as the mod folder"""
    bl_idname = "em4.pick_mod"
    bl_label = "Choose Mod"
    bl_options = {'REGISTER', 'UNDO'}
    bl_property = "mod"

    mod: EnumProperty(name="Mod", items=_mod_items)
    target: EnumProperty(items=[('SCENE', "Scene", ""), ('PREFS', "Preferences", "")],
                         default='SCENE', options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if self.mod == 'NONE':
            self.report({'ERROR'}, "Set the Emergency 4 folder in the add-on preferences first")
            return {'CANCELLED'}
        folder = os.path.join(gamedata.mods_root(), self.mod)
        if self.target == 'PREFS':
            p = gamedata.prefs()
            if p is not None:
                p.default_mod_folder = folder
        else:
            context.scene.em4_lights.mod_folder = folder
        return {'FINISHED'}


class EM4_OT_detect_game_folder(bpy.types.Operator):
    """Look for the Emergency 4 install (Steam libraries and usual folders)"""
    bl_idname = "em4.detect_game_folder"
    bl_label = "Find Emergency 4"

    def execute(self, context):
        folder = gamedata.detect_game_folder()
        if not folder:
            self.report({'WARNING'}, "Emergency 4 not found - choose the folder by hand")
            return {'CANCELLED'}
        p = gamedata.prefs()
        if p is not None:
            p.game_folder = folder
            context.preferences.is_dirty = True
        self.report({'INFO'}, "Found %s" % folder)
        return {'FINISHED'}


class EM4_OT_refresh(bpy.types.Operator):
    """Re-read the texture lists and corona textures from disk"""
    bl_idname = "em4.refresh"
    bl_label = "Refresh Game Files"

    def execute(self, context):
        gamedata.clear_caches()
        preview.clear_texture_cache()
        preview.reset_error()
        for area in context.screen.areas if context.screen else []:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Import / export
# ---------------------------------------------------------------------------

def draw_limits(layout, s):
    col = layout.column(align=True)
    col.prop(s, "max_points")
    col.prop(s, "max_polys")
    col.prop(s, "max_lights")
    col = layout.column(align=True)
    col.prop(s, "flatness")
    col.prop(s, "smooth_angle")
    col.prop(s, "min_poly_size")


def _start_dir(context):
    dirs = gamedata.prototype_dirs(context.scene)
    return dirs[0] if dirs else ""


class EM4_OT_import_e4p(bpy.types.Operator, ImportHelper):
    """Import the lights of an Emergency 4 prototype (.e4p) as editable light objects"""
    bl_idname = "import_scene.em4_lights"
    bl_label = "Import EM4 Lights"
    bl_options = {'REGISTER', 'UNDO', 'PRESET'}

    filename_ext = ".e4p"
    filter_glob: StringProperty(default="*.e4p", options={'HIDDEN'})

    keep_prototype: BoolProperty(
        name="Keep Prototype",
        description="Remember this prototype (settings, commands, children, physics, ...). "
                    "Export then writes the lights back into it and keeps everything else",
        default=True)
    import_model: BoolProperty(
        name="Import Model",
        description="Also import the prototype's v3o model (needs the EM4 v3o "
                    "importer/exporter add-on, which also reads the game's packed models)",
        default=False)

    def invoke(self, context, event):
        if not self.filepath:
            d = _start_dir(context)
            if d:
                self.filepath = d + os.sep
        return ImportHelper.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "keep_prototype")
        layout.prop(self, "import_model")
        s = context.scene.em4_lights
        col = layout.column(align=True)
        col.label(text="Uses the scene's Model Scale (%d)" % s.model_scale, icon='INFO')

    def execute(self, context):
        if context.active_object is not None and context.active_object.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except RuntimeError:
                pass
        if not self.filepath or not os.path.isfile(bpy.path.abspath(self.filepath)):
            self.report({'ERROR'}, "Choose an .e4p file to import")
            return {'CANCELLED'}
        try:
            objects, warnings, proto = import_e4p.import_lights(context, self.filepath)
        except (e4pfile.E4PError, OSError, RuntimeError) as e:
            self.report({'ERROR'}, "Import failed: %s" % e)
            return {'CANCELLED'}
        if self.keep_prototype:
            old = export_e4p.kept_prototype(context.scene)
            export_e4p.remember_prototype(context.scene, self.filepath)
            export_e4p.refresh_parts(context, old)    # the parts shown: this one's
        for w in warnings[:10]:
            self.report({'WARNING'}, w)

        if self.import_model:
            w = import_e4p.import_model(context, proto, bpy.path.abspath(self.filepath))
            if w:
                self.report({'WARNING'}, w)

        self.report({'INFO'}, "Imported %d lights from %s" % (len(objects), os.path.basename(self.filepath)))
        return {'FINISHED'}


def _parts_editing(cls, context):
    from .parts import editing
    if editing(context.scene):
        cls.poll_message_set("Finish Edit Parts first (Apply or Cancel)")
        return True
    return False


class EM4_OT_load_prototype(bpy.types.Operator, ImportHelper):
    """Keep a prototype (.e4p) in this scene without importing its lights: the next export writes the scene's lights into it, and its settings, commands, children, wheels, doors and physics can be shown and edited here"""
    bl_idname = "em4.load_prototype"
    bl_label = "Load Prototype"
    bl_options = {'REGISTER', 'UNDO'}

    filename_ext = ".e4p"
    filter_glob: StringProperty(default="*.e4p", options={'HIDDEN'})

    import_lights: BoolProperty(
        name="Import Its Lights",
        description="Also import the prototype's lights as light objects (as Import Lights "
                    "does). Off: the scene's lights stay, and the next export writes them "
                    "into this prototype",
        default=False)
    show_parts: BoolProperty(
        name="Show Parts",
        description="Show its children, doors, wheels and physics shapes (Prototype Parts), "
                    "with their models from its mod or the game",
        default=True)
    import_model: BoolProperty(
        name="Import Model",
        description="Also import the prototype's own v3o model (needs the EM4 v3o "
                    "importer/exporter add-on)",
        default=False)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and not _parts_editing(cls, context)

    def invoke(self, context, event):
        scene = context.scene
        kept = bpy.path.abspath(scene.em4_lights.proto_file) if scene.em4_lights.proto_file else ""
        if kept and os.path.isdir(os.path.dirname(kept)):
            self.filepath = kept
        elif not self.filepath:
            d = _start_dir(context)
            if d:
                self.filepath = d + os.sep
        # a scene with no lights / no model yet gets the prototype's
        self.import_lights = not any(o.light_settings.enable for o in scene.objects)
        self.import_model = not any(
            o.type == 'MESH' and not o.light_settings.enable and "em4_part" not in o
            and "em4_part_model" not in o and not o.get("em4_radiation_of")
            for o in scene.objects)
        return ImportHelper.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "import_lights")
        layout.prop(self, "show_parts")
        layout.prop(self, "import_model")
        scene = context.scene
        waiting = export_e4p.waiting_changes(scene) if scene.em4_lights.proto_data else ""
        if waiting:
            col = layout.column(align=True)
            col.alert = True
            col.label(text="Not exported yet, dropped:", icon='ERROR')
            col.label(text=waiting)
            col.label(text="(Update Prototype keeps them)")

    def execute(self, context):
        path = bpy.path.abspath(self.filepath) if self.filepath else ""
        if not path or not os.path.isfile(path):
            self.report({'ERROR'}, "Choose an .e4p file to load")
            return {'CANCELLED'}
        try:
            res = export_e4p.load_prototype(context, path, self.import_lights, self.show_parts)
        except (e4pfile.E4PError, OSError, RuntimeError) as e:
            self.report({'ERROR'}, "Load failed: %s" % e)
            return {'CANCELLED'}
        if self.import_model:
            w = import_e4p.import_model(context, res["proto"], path)
            if w:
                self.report({'WARNING'}, w)
        for n in res["notes"][:8]:
            self.report({'WARNING'}, n)
        msg = "Keeps %s" % os.path.basename(path)
        if res["lights"]:
            msg += ", %d lights imported" % len(res["lights"])
        if res["shown"]:
            msg += ", %d parts shown" % res["shown"]
        self.report({'INFO'}, msg + " - export writes the lights into it")
        return {'FINISHED'}


class EM4_OT_update_prototype(bpy.types.Operator):
    """Read the kept prototype's file again after changing it in the game's editor: its children, wheels, doors, physics, settings and commands become the file's. The scene's lights, and the changes made here and not exported yet, are kept"""
    bl_idname = "em4.update_prototype"
    bl_label = "Update Prototype"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        s = context.scene.em4_lights
        return bool(s.proto_data and s.proto_file) and context.mode == 'OBJECT' \
            and not _parts_editing(cls, context)

    def execute(self, context):
        try:
            res = export_e4p.update_prototype(context)
        except (e4pfile.E4PError, OSError, RuntimeError) as e:
            self.report({'ERROR'}, "Update failed: %s" % e)
            return {'CANCELLED'}
        name = os.path.basename(context.scene.em4_lights.proto_file)
        if res["changed"]:
            msg = "Updated from %s" % name
            if res["shown"]:
                msg += " - %d parts shown again" % res["shown"]
        else:
            msg = "%s has not changed - nothing to update" % name
        if res["waiting"]:
            msg += "; waiting for the export: %s" % res["waiting"]
        for n in res["notes"][:6]:
            self.report({'WARNING'}, n)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_forget_prototype(bpy.types.Operator):
    """Forget the kept prototype (the files are not changed). Export then writes into whatever file you pick"""
    bl_idname = "em4.forget_prototype"
    bl_label = "Forget Prototype"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        export_e4p.forget_prototype(context.scene)
        return {'FINISHED'}


_template_cache = {}


def _template_search(context, text):
    from . import prototype
    return prototype.search_templates(context.scene, text)


class EM4_OT_export_e4p(bpy.types.Operator, ExportHelper):
    """Export the EM4 lights to a prototype (.e4p)"""
    bl_idname = "export_scene.em4_lights"
    bl_label = "Export EM4 Lights"
    bl_options = {'PRESET'}

    filename_ext = ".e4p"
    filter_glob: StringProperty(default="*.e4p", options={'HIDDEN'})

    mode: EnumProperty(
        name="Write To",
        items=[
            ('KEEP', "Keep Prototype",
             "Only the lights change. Into an existing file: its settings, commands, "
             "children, physics... stay as they are (also editor changes made since the "
             "import). A new file name: a copy of the imported prototype. A .bak is made first"),
            ('MERGE', "Existing Prototype",
             "Put the lights into an existing prototype (must exist). Everything else in "
             "it is kept; a .bak copy is made first"),
            ('NEW', "New Prototype",
             "Write a whole new prototype: a copy of a template prototype (its settings, "
             "commands, children, wheels, doors, physics fitted to this model) with these "
             "lights instead of its own - or one made from scratch"),
        ],
        default='KEEP')
    template_source: EnumProperty(
        name="Start From",
        items=[('FILE', "Template Prototype",
                "Copy everything except the lights from a prototype of the mod or the game"),
               ('IMPORTED', "Imported Prototype",
                "Copy everything except the lights from the prototype imported into this "
                "scene"),
               ('SCRATCH', "From Scratch",
                "Default settings, no commands or children - like the old editor's empty "
                "prototype")],
        default='FILE')
    template: StringProperty(
        name="Template",
        description="The prototype to copy (everything but its lights): type to search the "
                    "mod's and the game's prototypes, e.g. 'police stw', or paste a file path",
        default="",
        search=lambda self, context, text: _template_search(context, text),
        search_options={'SUGGESTION'})
    physics: EnumProperty(
        name="Physics",
        items=[('FIT', "Fit to Model",
                "The template's physics boxes, moved and stretched to cover this model like "
                "they covered the template's (mass, friction... kept)"),
               ('BOX', "One Box",
                "A single physics box fitted to the model the way the game's vehicles have "
                "them"),
               ('COPY', "As Template", "The template's physics unchanged"),
               ('NONE', "None", "No physics (decorations, lights only)")],
        default='FIT')
    scratch_kind: EnumProperty(
        name="Kind",
        description="What a prototype made from scratch is",
        items=[('AUTO', "By Folder",
                "A vehicle when saved in Prototypes/Vehicles, else an object"),
               ('VEHICLE', "Vehicle",
                "Vehicle settings (task type, sound, passengers...), an explosion and a "
                "wreck as most game vehicles have them"),
               ('OBJECT', "Object", "The settings every prototype has")],
        default='AUTO')
    keep_children: BoolProperty(
        name="Children, Wheels, Doors",
        description="Copy the template's children, wheels, doors and superstructures (they "
                    "point at the template's own child prototypes - move them in the editor "
                    "if this model's differ)",
        default=True)
    fit_selected: BoolProperty(
        name="Fit to Selected",
        description="Fit the physics to the selected meshes only (else every visible mesh "
                    "that is not a light)",
        default=False)
    merge_mode: EnumProperty(
        name="Existing Lights",
        items=[('REPLACE', "Replace", "Remove the prototype's lights and write these instead"),
               ('APPEND', "Keep and Add", "Keep the prototype's lights and add these after them")],
        default='REPLACE')
    use_selection: BoolProperty(name="Selection Only", description="Write only the selected lights",
                                default=False)
    use_naming: BoolProperty(
        name="Only 'EXI' Collections",
        description="Export only lights in collections whose name starts with 'EXI'",
        default=False)
    use_mesh_modifiers: BoolProperty(name="Apply Modifiers", default=True)
    prototype_path: StringProperty(
        name="Prototype Path",
        description="Path stored inside a new prototype. Empty: worked out from where the "
                    "file is saved (mod:Prototypes/...)",
        default="")
    model_name: StringProperty(
        name="Model",
        description="Optional model for a new prototype, e.g. mod:Models/Vehicles/x.v3o",
        default="")
    export_xml: BoolProperty(name="Also Write XML", description="Readable copy for checking",
                             default=False)

    def _template(self, context):
        """(Prototype node or None, label, error)."""
        if self.template_source == 'SCRATCH':
            return None, "", ""
        if self.template_source == 'IMPORTED':
            kept = export_e4p.kept_prototype(context.scene)
            if kept is None:
                return None, "", "No prototype imported into this scene"
            proto = next((r for r in kept[1] if r.name == "Prototype"), None)
            return proto, os.path.basename(context.scene.em4_lights.proto_file), \
                "" if proto is not None else "The imported prototype has no Prototype node"
        from . import prototype
        path = prototype.resolve_template(self.template, context.scene)
        if not path:
            return None, "", ("Pick a template prototype" if not self.template.strip()
                              else "Template not found: %s" % self.template)
        if self.filepath and os.path.normcase(os.path.abspath(path)) == \
                os.path.normcase(os.path.abspath(self.filepath)):
            return None, "", "The template is the file being written - use Keep Prototype"
        key = (path, os.path.getmtime(path))
        hit = _template_cache.get(key)
        if hit is None:
            try:
                hit = prototype.load_template(path)[1]
            except (e4pfile.E4PError, OSError, RuntimeError) as e:
                return None, "", "Template unreadable: %s" % e
            _template_cache.clear()
            _template_cache[key] = hit
        return hit, os.path.basename(path), ""

    def invoke(self, context, event):
        if context.scene.em4_lights.proto_data and not self.template:
            self.template_source = 'IMPORTED'
        kept = context.scene.em4_lights.proto_file
        if self.mode == 'NEW' and kept and os.path.isdir(os.path.dirname(kept)):
            # a new file next to the imported one, named after the .blend
            name = bpy.path.display_name_from_filepath(bpy.data.filepath) or "new_prototype"
            self.filepath = os.path.join(os.path.dirname(kept), bpy.path.clean_name(name) +
                                         self.filename_ext)
        elif kept and os.path.isdir(os.path.dirname(kept)):
            # write back where the lights came from
            self.filepath = kept
        elif not self.filepath or os.path.dirname(self.filepath) == "":
            d = _start_dir(context)
            if d:
                name = bpy.path.display_name_from_filepath(bpy.data.filepath) or "lights"
                self.filepath = os.path.join(d, name + self.filename_ext)
        return ExportHelper.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, "mode")
        exists = os.path.isfile(self.filepath)
        if self.mode == 'KEEP':
            box = layout.box()
            col = box.column(align=True)
            if exists:
                layout.prop(self, "merge_mode")
                col.label(text="Writes into this prototype:", icon='CHECKMARK')
                col.label(text="only the lights change, the rest is kept")
            elif context.scene.em4_lights.proto_data:
                col.label(text="New file from the imported prototype:", icon='DUPLICATE')
                col.label(text="all its settings and commands are kept")
            else:
                col.alert = True
                col.label(text="No prototype imported and no file here:", icon='ERROR')
                col.label(text="writes a new light-only prototype")
        elif self.mode == 'MERGE':
            layout.prop(self, "merge_mode")
            layout.label(text="Pick the prototype file to change", icon='INFO')
        else:
            self._draw_new(context, layout, exists)

        header, body = layout.panel("EM4_export_include", default_closed=False)
        header.label(text="Include")
        if body:
            body.prop(self, "use_selection")
            body.prop(self, "use_naming")
            body.prop(self, "use_mesh_modifiers")
            body.prop(self, "export_xml")

        s = context.scene.em4_lights
        header, body = layout.panel("EM4_export_limits", default_closed=True)
        header.label(text="Limits (%d points, %d polygons per light)" % (s.max_points, s.max_polys))
        if body:
            draw_limits(body, s)

        header, body = layout.panel("EM4_export_space", default_closed=True)
        header.label(text="Model Scale %d, %s / %s" % (s.model_scale, s.axis_forward, s.axis_up))
        if body:
            body.prop(s, "model_scale")
            body.prop(s, "axis_forward")
            body.prop(s, "axis_up")

    def _draw_new(self, context, layout, exists):
        from . import prototype
        if exists:
            col = layout.column(align=True)
            col.alert = True
            col.label(text="Replaces the whole file (a backup is made)", icon='ERROR')
            col.label(text="Keep Prototype changes only the lights")
        layout.prop(self, "template_source")
        if self.template_source == 'FILE':
            layout.prop(self, "template", icon='VIEWZOOM')
        proto, label, error = self._template(context)
        box = layout.box()
        col = box.column(align=True)
        if error:
            col.alert = True
            col.label(text=error, icon='ERROR')
        elif proto is not None:
            col.label(text="Copies %s, all but its lights:" % label, icon='DUPLICATE')
            for line in prototype.summary_lines(proto):
                col.label(text=line, icon='BLANK1')
        else:
            col.label(text="Stock settings, no commands or children", icon='FILE_NEW')
        path = self.prototype_path.strip() or gamedata.default_prototype_path(self.filepath)
        kind = self._kind(path) if proto is None else prototype.kind_of(proto)
        if proto is None:
            layout.prop(self, "scratch_kind")
            if kind == 'PERSON':
                r = layout.row()
                r.alert = True
                r.label(text="Persons need a person template (Start From: Template)",
                        icon='ERROR')
            else:
                layout.label(text="Makes a%s" % (" vehicle (explosion, wreck, passengers...)"
                                                  if kind == 'VEHICLE' else "n object"),
                             icon='INFO')
        layout.prop(self, "physics")
        if self.physics in ('FIT', 'BOX') or proto is None:
            bounds = prototype.model_bounds(context, gamedata.GameSpace.from_scene(context.scene),
                                            self.fit_selected)
            if self.physics in ('FIT', 'BOX'):
                layout.prop(self, "fit_selected")
            if self.physics == 'NONE':
                pass
            elif bounds is None:
                has = proto is not None and proto.child("PhysicsObject") is not None
                r = layout.row()
                r.alert = not has
                r.label(text="No model mesh to fit to - %s" % (
                    "the model file's box, else the template's physics" if has else
                    "the model file's box, else a default %s box" % (
                        "vehicle" if kind == 'VEHICLE' else "object")), icon='ERROR')
            else:
                size = bounds[1] - bounds[0]
                layout.label(text="Model %.0f x %.0f x %.0f (long, wide, high)" % tuple(size),
                             icon='MESH_CUBE')
        if self.physics == 'NONE' and kind == 'VEHICLE':
            r = layout.row()
            r.alert = True
            r.label(text="A vehicle without physics cannot drive or collide", icon='ERROR')
        if proto is not None:
            layout.prop(self, "keep_children")
        layout.prop(self, "prototype_path")
        r = layout.row()
        folder = prototype.folder_of(path)
        bad = not path.lower().startswith("mod:prototypes/") or \
            folder.lower() not in [f.lower() for f in prototype.EDITOR_FOLDERS]
        r.alert = bad
        r.label(text=path, icon='ERROR' if bad else 'CHECKMARK')
        if bad:
            layout.label(text="The editor lists only Prototypes/%s" %
                         ", ".join(prototype.EDITOR_FOLDERS), icon='BLANK1')
        layout.prop(self, "model_name")
        if not self.model_name.strip():
            auto, mfile = prototype.scene_model_name(context)
            if auto:
                layout.label(text="Empty: the scene's model, %s" % auto, icon='CHECKMARK')
            elif mfile:
                r = layout.row()
                r.alert = True
                r.label(text="%s is not in a Models folder - set Model" %
                        os.path.basename(mfile), icon='ERROR')
            elif proto is not None:
                layout.label(text="Empty: keeps the template's model", icon='INFO')
            else:
                r = layout.row()
                r.alert = True
                r.label(text="Set Model - a prototype without one is not written", icon='ERROR')

    def _kind(self, path):
        from . import prototype
        if self.scratch_kind != 'AUTO':
            return self.scratch_kind
        return prototype.kind_for_folder(prototype.folder_of(path))

    def execute(self, context):
        fp = bpy.path.abspath(self.filepath) if self.filepath else ""
        if not fp or not os.path.basename(fp) or os.path.isdir(fp):
            self.report({'ERROR'}, "Choose a file to export to")
            return {'CANCELLED'}
        if self.mode == 'MERGE' and not os.path.isfile(self.filepath):
            self.report({'ERROR'}, "Choose an existing prototype file to add the lights to")
            return {'CANCELLED'}
        template, label = None, ""
        if self.mode == 'NEW':
            template, label, error = self._template(context)
            if error:
                self.report({'ERROR'}, error)
                return {'CANCELLED'}
        kind = None
        if self.mode == 'NEW' and template is None and self.scratch_kind != 'AUTO':
            kind = self.scratch_kind
        try:
            stats, msg = export_e4p.export(
                context, self.filepath,
                mode=self.mode, merge_mode=self.merge_mode,
                use_selection=self.use_selection, use_collections=self.use_naming,
                apply_modifiers=self.use_mesh_modifiers,
                model_name=self.model_name.strip(), prototype_path=self.prototype_path,
                export_xml=self.export_xml, template=template, template_name=label,
                physics=self.physics if self.mode == 'NEW' else 'COPY',
                keep_children=self.keep_children, fit_selected=self.fit_selected,
                kind=kind)
        except (e4pfile.E4PError, OSError, RuntimeError) as e:
            export_e4p.store_report(context.scene, False, self.filepath,
                                    "Export failed: %s" % e)
            self.report({'ERROR'}, "Export failed: %s" % e)
            return {'CANCELLED'}
        export_e4p.store_report(context.scene, True, self.filepath, msg, stats.warnings,
                                stats.checks)
        for w in stats.warnings[:10]:
            self.report({'WARNING'}, w)
        if stats.split_faces:
            self.report({'INFO'}, "%d faces were curved, concave or had more than %d points "
                        "and were split" % (stats.split_faces, context.scene.em4_lights.max_points))
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_clear_last_export(bpy.types.Operator):
    """Clear the Last Export report"""
    bl_idname = "em4.clear_last_export"
    bl_label = "Clear Last Export"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if export_e4p.REPORT_KEY in context.scene:
            del context.scene[export_e4p.REPORT_KEY]
        return {'FINISHED'}


classes = (
    EM4_OT_clear_last_export,
    EM4_OT_mirror_radiation,
    EM4_OT_corona_to_cursor,
    EM4_OT_duplicate_light,
    EM4_OT_add_corona_copy,
    EM4_OT_select_same_corona,
    EM4_OT_mirror_light,
    EM4_OT_rip_to_light,
    EM4_OT_load_preset,
    EM4_OT_edit_radiation,
    EM4_OT_apply_radiation,
    EM4_OT_load_points,
    EM4_OT_copy_settings,
    EM4_OT_copy_light_settings,
    EM4_OT_paste_light_settings,
    EM4_OT_copy_radiation,
    EM4_OT_paste_radiation,
    EM4_OT_radiation_add_corner,
    EM4_OT_radiation_remove_corner,
    EM4_OT_radiation_reset,
    EM4_OT_copy_part,
    EM4_OT_paste_part,
    EM4_OT_recalc_polygons,
    EM4_OT_check_lights,
    EM4_OT_fix_double_radiation,
    EM4_OT_pick_texture,
    EM4_OT_pick_mod,
    EM4_OT_detect_game_folder,
    EM4_OT_refresh,
    EM4_OT_import_e4p,
    EM4_OT_load_prototype,
    EM4_OT_update_prototype,
    EM4_OT_forget_prototype,
    EM4_OT_export_e4p,
)


def menu_func_import(self, context):
    self.layout.operator(EM4_OT_import_e4p.bl_idname, text="Emergency 4 Lights (.e4p)")


def menu_func_export(self, context):
    self.layout.operator(EM4_OT_export_e4p.bl_idname, text="Emergency 4 Lights (.e4p)")


def _object_menu_state(context):
    """(has_light, can_paste) for the object context menu."""
    if context.mode != 'OBJECT':
        return False, False
    has_light = any(getattr(o, "light_settings", None) and o.light_settings.enable
                    for o in context.selected_objects)
    can_paste = _clipboard["settings"] is not None and bool(_paste_targets(context))
    return has_light, can_paste


def menu_func_object(self, context):
    if any(_object_menu_state(context)):
        self.layout.separator()
        self.layout.menu(EM4_MT_object_context.bl_idname, icon='LIGHT')


def menu_func_edit_mesh(self, context):
    ob = context.active_object
    if context.mode != 'EDIT_MESH' or ob is None or ob.type != 'MESH' \
            or ob.get(RADIATION_TAG) is not None:     # a radiation plane: its corners
        return
    layout = self.layout
    layout.separator()
    layout.operator(EM4_OT_rip_to_light.bl_idname, text="Create EM4 Light From Faces", icon='LIGHT')
    layout.operator("em4.build_lightbar", text="Build Light Bar From Faces", icon='MESH_PLANE')


class EM4_MT_object_context(bpy.types.Menu):
    """The light tools of the object context menu (right-click)"""
    bl_idname = "EM4_MT_object_context"
    bl_label = "Emergency 4 Light"

    def draw(self, context):
        _draw_object_items(self.layout, context)


def _draw_object_items(layout, context):
    has_light, can_paste = _object_menu_state(context)
    if has_light:
        layout.operator(EM4_OT_duplicate_light.bl_idname, text="Duplicate Light", icon='DUPLICATE')
        layout.operator(EM4_OT_duplicate_light.bl_idname, text="Duplicate & Move",
                        icon='ORIENTATION_GLOBAL').grab = True
        # set every direction: an operator otherwise reuses the last-used values
        for text, lr, fb in (("Left / Right", True, False), ("Front / Back", False, True),
                             ("Diagonal", True, True)):
            op = layout.operator(EM4_OT_mirror_light.bl_idname, text="Clone & Mirror " + text,
                                 icon='MOD_MIRROR')
            op.mirror_x, op.mirror_y, op.mirror_z = lr, fb, False
            op.link = False
        layout.operator(EM4_OT_add_corona_copy.bl_idname, text="Add Corona Copy", icon='LIGHT_POINT')
        layout.operator("em4.center_corona", text="Centre Corona", icon='PIVOT_MEDIAN')
        layout.operator("em4.radiation_auto", text="Auto Radiation", icon='LIGHT_SPOT')
        layout.operator("em4.radiation_rectangle", text="Make Radiation Rectangle",
                        icon='MESH_PLANE')
        layout.operator("em4.make_rotator", text="Halogen Rotator...", icon='FILE_REFRESH')
    active = context.active_object
    if active is not None and active.light_settings.enable:
        layout.operator(EM4_OT_copy_light_settings.bl_idname, text="Copy Light Settings",
                        icon='COPYDOWN')
    if can_paste:
        layout.operator(EM4_OT_paste_light_settings.bl_idname, text="Paste Light Settings",
                        icon='PASTEDOWN')
    if active is not None and active.light_settings.enable:
        layout.operator(EM4_OT_copy_part.bl_idname, text="Copy Flashing",
                        icon='COPYDOWN').part = 'FLASH'
        layout.operator(EM4_OT_copy_part.bl_idname, text="Copy Corona",
                        icon='COPYDOWN').part = 'CORONA'
    if has_light:
        for part, label in (('FLASH', "Flashing"), ('CORONA', "Corona")):
            if _clipboard.get("part_" + part) is not None:
                layout.operator(EM4_OT_paste_part.bl_idname, text="Paste " + label,
                                icon='PASTEDOWN').part = part
        op = layout.operator(EM4_OT_select_same_corona.bl_idname, text="Select Lamp Parts",
                             icon='RESTRICT_SELECT_OFF')
        op.same_timing = True
    if has_light:
        layout.operator(EM4_OT_copy_radiation.bl_idname, text="Copy Radiation Positions",
                        icon='COPYDOWN')
        if _clipboard["radiation"] is not None:
            layout.operator(EM4_OT_paste_radiation.bl_idname, text="Paste Radiation Positions",
                            icon='PASTEDOWN')


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.utils.register_class(EM4_MT_object_context)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)
    bpy.types.VIEW3D_MT_object_context_menu.append(menu_func_object)
    bpy.types.VIEW3D_MT_edit_mesh_context_menu.append(menu_func_edit_mesh)


def unregister():
    bpy.types.VIEW3D_MT_edit_mesh_context_menu.remove(menu_func_edit_mesh)
    bpy.types.VIEW3D_MT_object_context_menu.remove(menu_func_object)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.utils.unregister_class(EM4_MT_object_context)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
