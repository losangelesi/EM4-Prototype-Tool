# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Import the lights of an Emergency 4 prototype (.e4p) as editable Blender
# light objects: lights with polygons become meshes, corona-only lights
# become Empties. Exporting them again gives the same lights.

import math
import os

import bpy
from mathutils import Vector

from . import e4pfile, gamedata
from .gamedata import GameSpace
from .polygons import FACE_COLOR_ATTR, GAME_LIMITS_PROP, KEEP_FACE_ATTR, Limits
from .properties import (
    BURNSTATUS_MAX, BURNSTATUS_MIN, CORONA_MAX, FLASHFREQ_MAX, FLASHOFFS_MAX, ILIMIT_MAX,
    LIGHT_TYPE_NAMES, clamp, fill_texture_names, set_radiation_points,
)


def _int(v, default=0):
    """A whole number from a file value (int, float or text), else default."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return int(f) if math.isfinite(f) else default


def _num(v, default=0.0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _rgb(u32):
    u32 = _int(u32, 0xFFFFFFFF) & 0xFFFFFFFF
    return (((u32 >> 16) & 255) / 255.0, ((u32 >> 8) & 255) / 255.0, (u32 & 255) / 255.0)


OFFSET_PROP = "em4_offset"       # offset of a light without corona (local)


def _parse_offset(s):
    try:
        parts = [float(p) for p in str(s).replace(";", ",").split(",")]
    except ValueError:
        return None
    if len(parts) != 3:
        return None
    return Vector(parts)


def _points(node):
    out = []
    for p in node.children:
        if p.name == "point":
            out.append(Vector((_num(p.get("x", 0.0)), _num(p.get("y", 0.0)), _num(p.get("z", 0.0)))))
    return out


def _litpolygons(light):
    polys = []
    for c in light.children:
        if c.name == "polydata":
            polys += [lp for lp in c.children if lp.name == "litpolygon"]
        elif c.name == "litpolygon":          # older layout without polydata
            polys.append(c)
    return polys


def resolve_model_path(model_name, scene=None, mod=None):
    """'mod:Models/x.v3o' -> full path in the mod (or game Data) folder, or ''.
    Looked for as the game does, in the mod first, then the game's Data:
    the scene's mod (gamedata.mod_folder), the mod the kept prototype is in
    (2.9), the mod given (a prototype file's own, gamedata.mod_of_prototype)."""
    if not model_name:
        return ""
    rel = model_name[4:] if model_name.lower().startswith("mod:") else model_name
    rel = rel.replace("\\", "/").lstrip("/")
    bases = []
    for m in (gamedata.mod_folder(scene), gamedata.prototype_mod_folder(scene), mod or ""):
        if m and os.path.isdir(m) and \
                os.path.normcase(m) not in [os.path.normcase(b) for b in bases]:
            bases.append(m)
    game = gamedata.game_folder()
    if game:
        bases.append(os.path.join(game, "Data"))
    for base in bases:
        p = gamedata.find_dir_ci(base, *rel.split("/")[:-1])
        if p:
            name = rel.split("/")[-1]
            full = os.path.join(p, name)
            if os.path.isfile(full):
                return full
            try:
                for e in os.listdir(p):
                    if e.lower() == name.lower():
                        return os.path.join(p, e)
            except OSError:
                pass
    return ""


def import_model(context, proto, filepath=""):
    """Import a prototype's own v3o model (the EM4 v3o importer/exporter
    add-on). filepath: the prototype's file, whose mod is searched too.
    Returns a warning, '' when imported."""
    model = str(proto.get("ModelName", "") or "")
    path = resolve_model_path(model, context.scene, gamedata.mod_of_prototype(filepath))
    if not path:
        return "Model %r not found in the mod / game folder" % model
    if not hasattr(bpy.ops.import_scene, "v3o"):
        return "The v3o add-on is not enabled - model not imported"
    s = context.scene.em4_lights
    why = gamedata.v3o_scale_problem(s.model_scale)
    if why:
        return why
    try:
        bpy.ops.import_scene.v3o(filepath=path, inverse_scale=s.model_scale,
                                 axis_forward=s.axis_forward, axis_up=s.axis_up)
    except (RuntimeError, TypeError) as e:
        return "Model import failed: %s" % e
    return ""


def import_lights(context, filepath, *, space=None, collection_name="", select=True):
    """Create light objects from a prototype. Returns (objects, warnings, prototype)."""
    if space is None:
        space = GameSpace.from_scene(context.scene)
    limits = Limits.from_scene(context.scene)
    path, roots = e4pfile.load(filepath)
    proto = next((r for r in roots if r.name == "Prototype"), None)
    if proto is None:
        raise RuntimeError("No Prototype in %s" % os.path.basename(filepath))
    lights_node = proto.child("lights")
    lights = [l for l in lights_node.children if l.name == "light"] if lights_node else []

    proto_name = proto.get("Name") or os.path.splitext(os.path.basename(filepath))[0]
    col = bpy.data.collections.new(collection_name or ("EM4 Lights - %s" % proto_name))
    context.scene.collection.children.link(col)

    warnings = []
    created = []
    for index, light in enumerate(lights):
        lid = _int(light.get("id", index + 1), index + 1)
        ltype = str(_int(light.get("lighttype", 0)))
        if ltype not in LIGHT_TYPE_NAMES:
            warnings.append("light %d: unknown light type %s, set to Standard" % (lid, ltype))
            ltype = '0'
        lvis = str(_int(light.get("lightvis", 0)))
        if lvis not in ('0', '1', '2'):
            lvis = '0'

        corona_on = _int(light.get("corona", 0)) != 0
        offset = _parse_offset(light.get("offset", "0, 0, 0"))
        if offset is None:
            warnings.append("light %d: unreadable offset %r" % (lid, light.get("offset")))
            offset = Vector((0, 0, 0))

        lps = _litpolygons(light)
        poly_pts = []
        poly_colors = []
        for lp in lps:
            pts = [space.to_blender(p) for p in _points(lp)]
            if len(pts) >= 3:
                poly_pts.append(pts)
                poly_colors.append(_int(lp.get("litpolycolor", 0xFFFFFFFF), 0xFFFFFFFF) & 0xFFFFFFFF)

        if corona_on or not poly_pts:
            origin = space.to_blender(offset)
        else:
            allp = [p for pts in poly_pts for p in pts]
            origin = sum(allp, Vector((0, 0, 0))) / len(allp)

        # the id first, so sorting by name (as the export does) keeps the order
        name = "%02d %s" % (lid, LIGHT_TYPE_NAMES[ltype])
        if poly_pts:
            verts, faces = [], []
            for pts in poly_pts:
                start = len(verts)
                verts += [p - origin for p in pts]
                faces.append(list(range(start, start + len(pts))))
            me = bpy.data.meshes.new(name)
            me.from_pydata(verts, [], faces)
            me.validate(clean_customdata=False)
            if len(set(poly_colors)) > 1 and len(me.polygons) == len(poly_colors):
                # polygons with different colours: keep each one's colour
                attr = me.attributes.new(FACE_COLOR_ATTR, 'INT', 'FACE')
                for d, c in zip(attr.data, poly_colors):
                    d.value = c - 0x100000000 if c >= 0x80000000 else c
            if len(me.polygons) == len(poly_pts):
                # these faces are the game's own polygons: exported whole
                keep = me.attributes.new(KEEP_FACE_ATTR, 'INT', 'FACE')
                keep.data.foreach_set("value", [1] * len(me.polygons))
            me.update()
            ob = bpy.data.objects.new(name, me)
        else:
            ob = bpy.data.objects.new(name, None)
            ob.empty_display_type = 'SPHERE'
            size = space.length_to_blender(_num(light.get("coronasize", 10.0), 10.0)) * 0.5
            ob.empty_display_size = min(max(size, 0.02), 0.5)
        ob.location = origin
        col.objects.link(ob)
        if not corona_on and offset.length > 1e-6:
            # the game keeps an offset on lights without corona too: kept
            # relative to the light, so it moves with it
            ob[OFFSET_PROP] = list(space.to_blender(offset) - origin)
        if poly_pts and (max(len(p) for p in poly_pts) > limits.max_points
                         or len(poly_pts) > limits.max_polys):
            # the game file uses more than the add-on's limits: keep that
            ob[GAME_LIMITS_PROP] = [max(len(p) for p in poly_pts), len(poly_pts)]

        ls = ob.light_settings
        ls.polytexture_name = "rectangle2.tga"   # game default, replaced below
        ls.lighttype = ltype
        ls.lightvis = lvis
        ls.showcorona = corona_on
        ls.radiate = _int(light.get("radiate", 0)) != 0
        ls.fakevol = _int(light.get("billboard", 0)) != 0
        ls.flashfreq = clamp(light.get("flashfreq", 0.0), 0.0, FLASHFREQ_MAX, 0.0)
        fo = _num(light.get("flashoffs", 0.0))
        if not 0.0 <= fo <= FLASHOFFS_MAX:
            fo = fo % 1.0
        ls.flashoffs = fo
        ls.corona = clamp(light.get("coronasize", 0.0), 0.0, CORONA_MAX, 20.0)
        ls.lightcolor = _rgb(light.get("color", 0xFFFFFFFF))
        ls.capint = _int(light.get("capintensity", 0)) != 0
        ls.intensitylimit = clamp(light.get("ilimit", 0.0), 0.0, ILIMIT_MAX, 0.0)
        ls.brightlight = _int(light.get("brightlight", 0)) != 0
        ls.polydarken = _int(light.get("darklight", 0)) != 0
        ls.burnstatus = int(clamp(light.get("burnstatus", 3), BURNSTATUS_MIN, BURNSTATUS_MAX, 3))
        ls.coronatex_name = str(light.get("coronatex", "") or "")
        ls.lightmap_name = str(light.get("lightmap", "") or "")
        ls.showpoly = bool(poly_pts)
        ls.poly_offset = 0.0       # the points are already where the game draws them
        if lps:
            first = lps[0]
            ls.polygoncolor = _rgb(first.get("litpolycolor", 0xFFFFFFFF))
            ls.polyglow = _int(first.get("textured", 0)) != 0
            tex = first.get("texture")
            if tex:
                ls.polytexture_name = str(tex)
        fill_texture_names(ls)
        ls.enable = True

        rad = None
        for c in light.children:
            if c.name == "points":
                rad = _points(c)
                break
        if rad and 3 <= len(rad) <= 8:
            set_radiation_points(ls, [space.to_blender(p) for p in rad])
        created.append(ob)

    if select:
        for o in context.selected_objects:
            o.select_set(False)
        for ob in created:
            ob.select_set(True)
        if created:
            context.view_layer.objects.active = created[0]
    return created, warnings, proto
