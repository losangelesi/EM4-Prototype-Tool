# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Join Lights and Clean Duplicates.

Join Lights
  the selected lights become one (the active light keeps its settings, name
  and place in pairs / bars), its polygons made again from the model in the
  same go: the faces they were all made from when they came from one model
  and still sit on it, else the model faces behind the joined shape when
  they have its shape, else the joined shape laid onto the model. Polygons
  that are there twice (lights that overlapped) are removed.

Clean Duplicates
  polygons a light has twice (the same corners, either way round) and lights
  that are exact copies of another one (the same polygons, corona and
  settings - Shift+D left in place, an import made twice): the game would
  draw them twice, twice as bright. Only visible lights count (hidden ones
  are not exported)."""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty

from . import gamedata, preview
from .properties import SRC_ANGLE, SRC_FACES, alert_label

DUP_TOL = 0.05        # game units: corners closer than this are the same point


def _light_mesh(o):
    return o is not None and o.type == 'MESH' and o.light_settings.enable


def _keys(points, faces):
    """A key per face: its corners (rounded to DUP_TOL), in any order."""
    q = 1.0 / DUP_TOL
    pts = [tuple(int(round(c * q)) for c in p) for p in points]
    return [frozenset(pts[i] for i in f) for f in faces]


def _game_points(ob, space, verts=None):
    mw = ob.matrix_world
    return [space.to_game(mw @ v.co) for v in (verts if verts is not None else ob.data.vertices)]


def duplicate_faces(ob, space):
    """Indices of the faces of a light mesh that repeat an earlier face."""
    if ob.type != 'MESH':
        return []
    me = ob.data
    keys = _keys(_game_points(ob, space), [p.vertices for p in me.polygons])
    seen, out = set(), []
    for i, k in enumerate(keys):
        if len(k) < 3:
            continue
        if k in seen:
            out.append(i)
        else:
            seen.add(k)
    return out


def remove_faces(ob, indices):
    """Delete these faces (and corners nothing else uses) from a light mesh.
    A light not scaled or edited since it was made stays so (Recalculate
    still uses the faces it was made from)."""
    if not indices:
        return 0
    from .shapes import SRC_KEEP, remember_shape, shape_changed
    unchanged = shape_changed(ob) is False
    if ob.data.users > 1:
        ob.data = ob.data.copy()          # only this light changes
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    drop = [bm.faces[i] for i in sorted(set(indices)) if i < len(bm.faces)]
    bmesh.ops.delete(bm, geom=drop, context='FACES_ONLY')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    if unchanged:
        remember_shape(ob, keep=bool(ob.get(SRC_KEEP)))
    return len(drop)


def _settings_key(ob):
    from .operators import read_light_settings
    from .properties import radiation_points
    ls = ob.light_settings

    def plain(v):
        if isinstance(v, float):
            return round(v, 5)
        if isinstance(v, (list, tuple)):
            return tuple(plain(x) for x in v)
        return v

    data = read_light_settings(ls)
    items = tuple(sorted((k, plain(v)) for k, v in data.items()))
    rad = tuple(tuple(round(c, 4) for c in p) for p in radiation_points(ls)) if ls.radiate else ()
    return items, rad


def _light_key(ob, space):
    q = 1.0 / DUP_TOL
    corona = tuple(int(round(c * q)) for c in space.to_game(ob.matrix_world.translation))
    polys = frozenset()
    if ob.type == 'MESH' and ob.light_settings.showpoly:
        me = ob.data
        polys = frozenset(k for k in _keys(_game_points(ob, space), [p.vertices for p in me.polygons])
                          if len(k) >= 3)
    return corona, polys, _settings_key(ob)


def duplicate_lights(lights, space):
    """[(copy, original)]: visible lights that are exact copies of an earlier
    light (the export's order) - the same corona, polygons and settings."""
    from .export_e4p import _natural_key
    order = sorted([o for o in lights if o.visible_get()],
                   key=lambda o: (getattr(o.light_settings, "light_index", 0),
                                  _natural_key(o.name)))
    seen, out = {}, []
    for ob in order:
        try:
            k = _light_key(ob, space)
        except (AttributeError, TypeError, ValueError):
            continue
        if k in seen:
            out.append((ob, seen[k]))
        else:
            seen[k] = ob
    return out


def _forget(ob):
    """Take a light out of its mirror pair and light bar before it goes;
    the partner left alone is unlinked. Returns the bar ids it was in."""
    from .features import BAR_ID, clear_pair, pair_partner
    bars = set()
    partner = pair_partner(ob)
    if partner is not None:
        clear_pair(partner)
    clear_pair(ob)
    if BAR_ID in ob:
        bars.add(ob[BAR_ID])
    return bars


def _delete_light(ob):
    """Remove a light object (and a radiation plane only it used)."""
    from .properties import plane_owner
    plane = ob.light_settings.radiation_obj
    if plane is not None and plane_owner(plane) == ob and not any(
            o != ob and o.light_settings.radiation_obj == plane for o in bpy.data.objects):
        bpy.data.objects.remove(plane)
    bars = _forget(ob)
    me = ob.data if ob.type == 'MESH' else None
    bpy.data.objects.remove(ob)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)
    return bars


def _reindex(bars):
    from .features import _reindex_bar
    for b in bars:
        _reindex_bar(b)


def clean_duplicates(context, lights=None):
    """Remove the exact copies of lights and the polygons lights have twice.
    Returns (lights removed [names], polygons removed, lights with doubled
    polygons)."""
    from .features import _scene_lights, _space
    space = _space(context)
    lights = list(lights) if lights is not None else _scene_lights(context)
    gone = []
    bars = set()
    names = [o.name for o in lights]
    for dup, _orig in duplicate_lights(lights, space):
        gone.append(dup.name)
        bars |= _delete_light(dup)
    _reindex(bars)
    left = [context.scene.objects[n] for n in names
            if n not in gone and n in context.scene.objects]
    polys, touched = 0, 0
    for ob in left:
        idx = duplicate_faces(ob, space)
        if idx:
            polys += remove_faces(ob, idx)
            touched += 1
    if gone or polys:
        preview.clear_poly_cache()
    return gone, polys, touched


# ---------------------------------------------------------------------------
# Join Lights
# ---------------------------------------------------------------------------

def _stored_union(lights, space):
    """(model, faces, evaluated) when every light was made from faces of the
    same model and still sits on them, else None."""
    from .operators import SRC_EVAL, _poly_centroid
    from .shapes import free_model_mesh, model_mesh, shape_changed
    srcs = {o.light_settings.poly_source for o in lights}
    if len(srcs) != 1:
        return None
    src = next(iter(srcs))
    if src is None or src.type != 'MESH' or src.mode == 'EDIT' or any(o == src for o in lights):
        return None
    if any(SRC_FACES not in o for o in lights) or len({bool(o.get(SRC_EVAL)) for o in lights}) != 1:
        return None
    evaluated = bool(lights[0].get(SRC_EVAL))
    mesh, tmp = model_mesh(src) if evaluated else (src.data, False)
    try:
        n_src = len(mesh.polygons)
        union = set()
        tol = 6.0 / space.k
        for o in lights:
            stored = [int(i) for i in o[SRC_FACES]]
            if not stored or not all(0 <= i < n_src for i in stored):
                return None
            if shape_changed(o) or not o.data.polygons:
                return None              # scaled / edited since: not its faces any more
            here = _poly_centroid(o.matrix_world, o.data, range(len(o.data.polygons)))
            there = _poly_centroid(src.matrix_world, mesh, stored)
            size = max(o.dimensions) if o.dimensions.length else 0.0
            if here is None or there is None or (here - there).length > max(4.0 * tol, 0.5 * size):
                return None              # moved away from them (a copy)
            union.update(stored)
        return src, sorted(union), evaluated
    finally:
        free_model_mesh(mesh, tmp)


def merge_meshes(target, others, space):
    """Put the polygons of the other lights into target's mesh (in target's
    own axes) and drop the ones that are there twice. Returns the number of
    polygons dropped."""
    bm = bmesh.new()
    bm.from_mesh(target.data)
    inv = target.matrix_world.inverted()
    for o in others:
        m = inv @ o.matrix_world
        part = bmesh.new()
        part.from_mesh(o.data)
        part.transform(m)
        if m.determinant() < 0.0:
            bmesh.ops.reverse_faces(part, faces=list(part.faces))
        tmp = bpy.data.meshes.new("em4_join_tmp")
        part.to_mesh(tmp)
        part.free()
        bm.from_mesh(tmp)                 # adds to what is there
        bpy.data.meshes.remove(tmp)
    mw = target.matrix_world
    q = 1.0 / DUP_TOL
    seen, drop = set(), []
    for f in bm.faces:
        k = frozenset(tuple(int(round(c * q)) for c in space.to_game(mw @ v.co)) for v in f.verts)
        if len(k) < 3:
            continue
        if k in seen:
            drop.append(f)
        else:
            seen.add(k)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context='FACES_ONLY')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    old = target.data
    me = bpy.data.meshes.new(old.name)
    bm.to_mesh(me)
    bm.free()
    for layer in list(me.uv_layers):
        me.uv_layers.remove(layer)
    me.update()
    target.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me.name = target.name
    return len(drop)


def join_lights(context, target, others, recalc='AUTO', centre_corona=True):
    """Join the other lights into target and make its polygons again.
    Returns (lights joined, polygons there twice, how it was recalculated,
    level 'INFO' / 'WARNING')."""
    from .operators import SRC_EVAL, build_from_source, recalc_light
    from .polygons import Limits
    from .shapes import (SRC_CUT, SRC_KEEP, free_model_mesh, model_mesh, place_corona,
                         remember_shape, simplify_light)
    space = gamedata.GameSpace.from_scene(context.scene)
    others = [o for o in others if o != target]
    lights = [target] + others
    union = _stored_union(lights, space) if recalc == 'AUTO' else None
    angle = max((float(o[SRC_ANGLE]) for o in lights if SRC_ANGLE in o), default=None)
    twice = merge_meshes(target, others, space)
    bars = set()
    for o in others:
        bars |= _delete_light(o)
    _reindex(bars)
    for key in (SRC_FACES, SRC_EVAL, SRC_KEEP, SRC_CUT):
        target.pop(key, None)             # the joined polygons are not those faces
    context.view_layer.update()           # the model search reads the scene as shown
    level, how = 'INFO', ""
    if union is not None:
        src, faces, evaluated = union
        a = angle if angle is not None else 0.0872665
        mesh, tmp = model_mesh(src) if evaluated else (src.data, False)
        try:
            n = build_from_source(target, src, faces, a, mesh)
        finally:
            free_model_mesh(mesh, tmp)
        target[SRC_FACES] = faces
        target[SRC_ANGLE] = a
        if evaluated:
            target[SRC_EVAL] = 1
        _a, n = simplify_light(target, Limits.from_scene(context.scene))
        if centre_corona:
            place_corona(target, space)
        remember_shape(target)
        how = "made again from the %d model faces they were made from (%d polygon%s)" % (
            len(faces), n, "" if n == 1 else "s")
    elif recalc in ('AUTO', 'SHAPE'):
        remember_shape(target, keep=True)
        level, how = recalc_light(context, target, recalc, merge_angle=angle,
                                  centre_corona=centre_corona, ignore_changed=True)
        if level != 'INFO' and recalc == 'AUTO':
            # no model faces of its shape found at all: lay the joined shape on
            level, how = recalc_light(context, target, 'SHAPE', merge_angle=angle,
                                      centre_corona=centre_corona)
        if level != 'INFO':
            # nothing on the model to lay it onto: the joined polygons as they are
            if centre_corona:
                place_corona(target, space)
            remember_shape(target, keep=True)
            level = 'WARNING'
    else:
        if centre_corona:
            place_corona(target, space)
        remember_shape(target, keep=True)
        how = "polygons kept as they were"
    preview.clear_poly_cache()
    return len(others), twice, how, level


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _selected_light_meshes(context):
    return [o for o in context.selected_objects if _light_mesh(o)]


def _join_target(context, sel):
    """The light the others join: the active one when it is selected."""
    act = context.active_object
    return act if act in sel else sel[0]


class EM4_OT_join_lights(bpy.types.Operator):
    """Join the selected lights into the active one (it keeps its settings) and make the polygons again from the model in one go; polygons there twice are removed"""
    bl_idname = "em4.join_lights"
    bl_label = "Join Lights"
    bl_options = {'REGISTER', 'UNDO'}

    recalc: EnumProperty(
        name="Polygons",
        items=[('AUTO', "Recalculate",
                "The model faces they were made from (one model), else the model faces "
                "behind the joined shape when they have its shape, else the joined shape "
                "laid onto the model"),
               ('SHAPE', "Keep Shape", "The joined polygons, each corner laid onto the model"),
               ('NONE', "As They Are", "Only join them (and remove polygons there twice)")],
        default='AUTO')
    centre_corona: BoolProperty(name="Corona to the Middle", default=True,
                                description="Put the corona in the middle of the joined polygons")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and len(_selected_light_meshes(context)) >= 2

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        col = self.layout.column()
        sel = _selected_light_meshes(context)
        if len(sel) < 2:
            alert_label(col, "Select two or more lights with polygons")
            return
        target = _join_target(context, sel)
        col.label(text="%d lights into '%s' (its settings are kept)" % (len(sel), target.name),
                  icon='AUTOMERGE_ON')
        col.prop(self, "recalc")
        col.prop(self, "centre_corona")

    def execute(self, context):
        sel = _selected_light_meshes(context)
        if len(sel) < 2:
            self.report({'ERROR'}, "Select two or more lights with polygons")
            return {'CANCELLED'}
        target = _join_target(context, sel)
        name = target.name
        n, twice, how, level = join_lights(context, target, [o for o in sel if o != target],
                                           self.recalc, self.centre_corona)
        target = context.scene.objects.get(name)
        if target is not None:
            for o in context.selected_objects:
                o.select_set(False)
            target.select_set(True)
            context.view_layer.objects.active = target
        msg = "Joined %d light%s into '%s'" % (n, "" if n == 1 else "s", name)
        if twice:
            msg += "; %d polygon%s that were there twice removed" % (twice, "" if twice == 1 else "s")
        if how:
            msg += "; " + how
        self.report({level}, msg)
        return {'FINISHED'}


class EM4_OT_clean_duplicates(bpy.types.Operator):
    """Remove lights that are exact copies of another (same polygons, corona and settings) and polygons a light has twice - the game draws them twice as bright"""
    bl_idname = "em4.clean_duplicates"
    bl_label = "Clean Duplicates"
    bl_options = {'REGISTER', 'UNDO'}

    selected_only: BoolProperty(name="Selected Lights Only", default=False)

    def _lights(self, context):
        from .features import _scene_lights, _selected_lights
        return _selected_lights(context) if self.selected_only else _scene_lights(context)

    def invoke(self, context, event):
        from .features import _space
        space = _space(context)
        lights = self._lights(context)
        self._dups = [(a.name, b.name) for a, b in duplicate_lights(lights, space)]
        self._faces = sum(len(duplicate_faces(o, space)) for o in lights
                          if o.name not in {a for a, _b in self._dups})
        if not self._dups and not self._faces:
            self.report({'INFO'}, "No duplicate lights or polygons")
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        col = self.layout.column(align=True)
        dups = getattr(self, "_dups", [])
        if dups:
            col.label(text="Removes %d light%s that copy another:" % (
                len(dups), "" if len(dups) == 1 else "s"), icon='TRASH')
            for a, b in dups[:8]:
                col.label(text="%s  (= %s)" % (a, b), icon='BLANK1')
            if len(dups) > 8:
                col.label(text="... and %d more" % (len(dups) - 8), icon='BLANK1')
        n = getattr(self, "_faces", 0)
        if n:
            col.label(text="Removes %d polygon%s lights have twice" % (n, "" if n == 1 else "s"),
                      icon='MESH_PLANE')
        col.label(text="Undo (Ctrl+Z) brings them back", icon='INFO')

    def execute(self, context):
        gone, polys, touched = clean_duplicates(context, self._lights(context))
        if not gone and not polys:
            self.report({'INFO'}, "No duplicate lights or polygons")
            return {'CANCELLED'}
        msg = []
        if gone:
            msg.append("%d duplicate light%s removed (%s)" % (
                len(gone), "" if len(gone) == 1 else "s", ", ".join(gone[:4]) +
                (" ..." if len(gone) > 4 else "")))
        if polys:
            msg.append("%d polygon%s there twice removed from %d light%s" % (
                polys, "" if polys == 1 else "s", touched, "" if touched == 1 else "s"))
        self.report({'INFO'}, "; ".join(msg))
        return {'FINISHED'}


classes = (EM4_OT_join_lights, EM4_OT_clean_duplicates)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
