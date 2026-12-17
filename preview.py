# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Live viewport preview of Emergency 4 lights.
#
# Draws, for every visible object with "Enable Light" on:
#   * the corona, using the real corona texture from the mod / game folder
#     (a soft round glow when there is none),
#   * the light polygons exactly as exported (offset, split into game
#     polygons); Textured Polygon as the game draws it: grown to 4/3 with
#     the game's litpolygon_glow.tga laid over it,
#   * the radiation area (Position 1-4) as an outline, and in Dark Scene lit
#     with its lightmap the way the game maps it (with Fake Volume its first
#     4-corner area turned to face the view, as the game does),
# and animates the flashing from Flash Frequency / Flash Offset / Intensity Limit.
# How the game draws them is from the em4.exe disassembly (0x46b680 coronas,
# 0x46d5a0 radiation, 0x46e260 polygons) and the game's Data/shader.vsf.
#
# Corona textures: the shape of a game corona is in the ALPHA channel and the
# RGB only carries the colour (fully transparent pixels are often white).
# The game adds the texture to the screen as colour * alpha, so the preview
# decodes the .tga itself and uploads premultiplied colour. Loading it as a
# Blender image instead is what produced the hard rings / dark halo before.
#
# Speed: one shader (texture x colour x brightness) draws everything but the
# outlines. All coronas with the same texture are one draw; a light's
# polygons and radiation are batches kept from frame to frame - while a
# light flashes only its brightness changes.
#
# The flash model is an approximation of the game (the exact formula is not
# documented): frequency = cycles per second, offset = fraction of a cycle,
# a higher intensity limit gives a shorter blink. Each redraw shows the
# highest brightness since the one before (flash_peak), so a short blink
# can't fall between two redraws.
#
# Cost: the 3D views are redrawn 30 times a second only while something
# moves (a visible light flashes, or the timeline playhead runs). Texture
# paths, the timeline and the corona occlusion are cached (per 3D view
# where it matters), so a frame does no disk access.

import math
import struct
import time

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import gamedata
from .gamedata import GameSpace
from .polygons import Limits, PolyStats, world_polygons
from .properties import (STEADY_FREQ, cycle_seconds, flash_list, flash_peak, flashes_peak,
                         radiation_pieces, radiation_points, texture_name)

_draw_handle = None
_timeline_handle = None
_start_time = time.monotonic()
_draw_failed = False

# The map's two light levels over the day, hour 0 - 23 (em4.exe 0x4675c0,
# tables 0x9d5f90 and 0x9d5f30; see Bright Light in properties.py): normal
# lights get the first, Bright Lights the second. Coronas get neither.
MAP_LEVELS = (
    (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.84, 0.55, 0.32, 0.2, 0.2, 0.2,
     0.2, 0.2, 0.2, 0.21, 0.32, 0.49, 0.63, 0.8, 0.96, 1.0, 1.0, 1.0),
    (0.32, 0.32, 0.32, 0.32, 0.32, 0.32, 0.45, 0.6, 0.85, 1.0, 1.0, 1.0,
     1.0, 1.0, 1.0, 0.96, 0.8, 0.63, 0.5, 0.4, 0.32, 0.32, 0.32, 0.32),
)


def bright_level(level):
    """The Bright Light level that goes with the normal level `level`, as
    the morning hours 5:00 - 9:00 pair them (night 1.0 -> 0.32, midday
    0.2 -> 1.0; in the evening the game's pairs differ by up to 0.07)."""
    normal, bright = MAP_LEVELS[0][5:10], MAP_LEVELS[1][5:10]
    if level >= normal[0]:
        return bright[0]
    for i in range(1, len(normal)):
        if level >= normal[i]:
            f = (level - normal[i]) / (normal[i - 1] - normal[i])
            return bright[i] + f * (bright[i - 1] - bright[i])
    return bright[-1]


REDRAW_HZ = 30          # redraws per second while the preview animates
LINE_WIDTH = 2.0        # outlines, in pixels at Resolution Scale 1

_tex_cache = {}   # (path, PREMULTIPLIED / COLOUR_ONLY) -> GPUTexture or None
_path_cache = {}  # (scene, kind, texture name) -> (time looked up, path)
PATH_RECHECK = 2.0      # seconds before a texture file is looked up on disk again
_rad_cache = {}   # object name -> (key, radiation drawing); see _rad_drawing
RAD_KEPT = 512          # radiation drawings kept before the cache starts again

GLOW = 'GLOW'                       # texture kind: the game's own Data/Textures
GLOW_TEXTURE = "litpolygon_glow.tga"

# How a .tga becomes a GPU texture:
#  * coronas: colour x alpha, the game adds them as src_alpha, one; the image
#    is upright on the screen-facing quad (bottom row at v = 0)
#  * lightmaps and the polygon glow: colour only (their shaders, dst_color,
#    one, don't use alpha) with the top row at v = 0, as the game samples
#    them (196 stock semicircle.tga lights sit at the texture's bright top
#    edge; their light is at v = 0.17 on average)
PREMULTIPLIED = 'PREMULTIPLIED'
COLOUR_ONLY = 'COLOUR_ONLY'


def texture_path(kind, name, scene):
    """Path of a game texture (gamedata.CORONA / LIGHTMAP, or GLOW), or ''.
    The disk is searched at most every PATH_RECHECK seconds per texture, not
    on every redraw (Refresh Game Files, a folder change and a file load
    clear it at once)."""
    key = (scene.as_pointer(), kind, name)
    now = time.monotonic()
    hit = _path_cache.get(key)
    if hit is not None and now - hit[0] < PATH_RECHECK:
        return hit[1]
    if kind == GLOW:
        path = gamedata.find_game_texture(name)
    else:
        path = gamedata.find_texture(kind, name, scene)
    _path_cache[key] = (now, path)
    return path


def corona_path(name, scene):
    return texture_path(gamedata.CORONA, name, scene)


def _texture(path, how):
    """The GPU texture of a .tga (cached; None when it can't be read)."""
    if not path or not path.lower().endswith(".tga"):
        return None
    key = (path, how)
    if key in _tex_cache:
        return _tex_cache[key]
    tex = None
    try:
        w, h, rows = gamedata.read_tga(path)
        data = []
        if how == COLOUR_ONLY:
            for row in reversed(rows):          # read_tga gives the bottom row first
                for r, g, b, _a in row:
                    data += (r / 255.0, g / 255.0, b / 255.0, 1.0)
        else:
            for row in rows:
                for r, g, b, a in row:
                    af = a / 255.0
                    data += (r / 255.0 * af, g / 255.0 * af, b / 255.0 * af, af)
        buf = gpu.types.Buffer('FLOAT', w * h * 4, data)
        tex = gpu.types.GPUTexture((w, h), format='RGBA16F', data=buf)
    except Exception as e:
        print("EM4 preview: could not load %s: %s" % (path, e))
        tex = None
    _tex_cache[key] = tex
    return tex


def corona_texture(name, scene):
    return _texture(corona_path(name, scene), PREMULTIPLIED)


def lightmap_texture(name, scene):
    """A radiation lightmap (Textures/Lightmaps, the mod's first)."""
    return _texture(texture_path(gamedata.LIGHTMAP, name, scene), COLOUR_ONLY)


def polygon_glow_texture(scene):
    """Textures/litpolygon_glow.tga: the game's texture for Textured Polygon."""
    return _texture(texture_path(GLOW, GLOW_TEXTURE, scene), COLOUR_ONLY)


def clear_texture_cache(self=None, context=None):
    _tex_cache.clear()
    _path_cache.clear()
    _rad_cache.clear()      # the drawings hold the old textures
    for entry in _poly_cache.values():
        entry[3].clear()


# Textures made here (no file): the soft round glow coronas get when their
# texture is missing, and plain white for the untextured parts
_made = {}
SOFT_GLOW_SIZE = 64


def _made_texture(name, size, value):
    tex = _made.get(name)
    if tex is None:
        data = []
        for y in range(size):
            for x in range(size):
                data += (value(x, y),) * 4
        buf = gpu.types.Buffer('FLOAT', size * size * 4, data)
        tex = _made[name] = gpu.types.GPUTexture((size, size), format='RGBA16F', data=buf)
    return tex


def soft_glow(r):
    """Brightness of the generated corona glow at r (0 centre, 1 rim): full
    in the middle, fading with no edge or ring to nothing at the rim."""
    return (1.0 - r * r) ** 2 if r < 1.0 else 0.0


def soft_glow_texture():
    h = SOFT_GLOW_SIZE / 2.0
    return _made_texture("glow", SOFT_GLOW_SIZE, lambda x, y: soft_glow(
        math.hypot(x + 0.5 - h, y + 0.5 - h) / h))


def white_texture():
    return _made_texture("white", 1, lambda x, y: 1.0)


# ---------------------------------------------------------------------------
# The preview's shader: texture x vertex colour x a brightness, so all
# coronas with one texture are one draw, and a light's polygons and
# radiation are a batch kept from frame to frame (only the brightness
# changes while it flashes)
# ---------------------------------------------------------------------------

_shaders = {}

_VERT = """
void main()
{
  v_uv = texCoord;
  v_col = color;
  gl_Position = ModelViewProjectionMatrix * vec4(pos, 1.0);
}
"""

# srgbTarget: Blender sets it while the 3D view draws into its sRGB overlay
# buffer; the colour is then converted exactly like Blender's own shaders
# do (blender_srgb_to_framebuffer_space), so the preview looks the same as
# with them
_FRAG = """
void main()
{
  vec4 c = texture(image, v_uv) * v_col * vec4(level, level, level, 1.0);
  if (srgbTarget) {
    vec3 x = max(c.rgb, vec3(0.0));
    c.rgb = mix(x * (1.0 / 12.92), pow((x + 0.055) * (1.0 / 1.055), vec3(2.4)),
                step(vec3(0.04045), x));
  }
  fragColor = c;
}
"""


def tex_shader():
    """The shader, or None where the GPU can't make it (then the preview
    draws with Blender's built-in shaders, one corona at a time)."""
    if "tex" not in _shaders:
        sh = None
        try:
            iface = gpu.types.GPUStageInterfaceInfo("em4_preview_iface")
            iface.smooth('VEC2', "v_uv")
            iface.smooth('VEC4', "v_col")
            info = gpu.types.GPUShaderCreateInfo()
            info.push_constant('MAT4', "ModelViewProjectionMatrix")
            info.push_constant('FLOAT', "level")
            info.push_constant('BOOL', "srgbTarget")
            info.sampler(0, 'FLOAT_2D', "image")
            info.vertex_in(0, 'VEC3', "pos")
            info.vertex_in(1, 'VEC2', "texCoord")
            info.vertex_in(2, 'VEC4', "color")
            info.vertex_out(iface)
            info.fragment_out(0, 'VEC4', "fragColor")
            info.vertex_source(_VERT)
            info.fragment_source(_FRAG)
            sh = gpu.shader.create_from_info(info)
        except Exception as e:
            print("EM4 preview: using the built-in shaders (%s)" % e)
            sh = None
        _shaders["tex"] = sh
    return _shaders["tex"]


def _bind_tex_shader(sh):
    sh.bind()
    sh.uniform_float("ModelViewProjectionMatrix",
                     gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix())


def _draw_tex(sh, batch, tex, level):
    sh.uniform_sampler("image", tex)
    sh.uniform_float("level", level)
    batch.draw(sh)
    draw_stats["draws"] += 1


# per frame: "draws" (shader draws), "coronas" (corona draws); "made":
# drawings made since the start (tests: a second frame makes none)
draw_stats = {"draws": 0, "coronas": 0, "made": 0}


class _Drawing:
    """The triangles of one part of a light: points, texture coordinates,
    colours (at brightness 1), its texture, and the batch of them for the
    preview shader (None with the built-in shaders)."""
    __slots__ = ("pos", "uv", "col", "tex", "batch")

    def __init__(self, pos, uv, col, tex, sh):
        self.pos, self.uv, self.col, self.tex = pos, uv, col, tex
        self.batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "texCoord": uv, "color": col}) \
            if sh is not None and pos else None
        draw_stats["made"] += 1


# ---------------------------------------------------------------------------
# Light polygons, exactly as exported (cached per object)
# ---------------------------------------------------------------------------

# object name -> (key, polygons, stats, {look: drawing}); the drawings (see
# _poly_drawing) go with the polygons they were made from
_poly_cache = {}
LOOKS_KEPT = 4          # drawings kept per light (colour / texture changes)


def clear_poly_cache(self=None, context=None):
    _poly_cache.clear()


def _poly_entry(ob, depsgraph, space, limits):
    ls = ob.light_settings
    ob_eval = ob.evaluated_get(depsgraph)
    mw = ob_eval.matrix_world
    key = (tuple(tuple(r) for r in mw), round(ls.poly_offset, 6), space.k, limits.key())
    hit = _poly_cache.get(ob.name)
    if hit is not None and hit[0] == key:
        return hit
    stats = PolyStats()
    polys = world_polygons(ob_eval.data, mw.copy(), ls.poly_offset, space, limits, stats)
    hit = _poly_cache[ob.name] = (key, polys, stats, {})
    return hit


def light_polygons(ob, depsgraph, space, limits):
    """(world polygons, PolyStats) of a mesh light, cached until it changes."""
    hit = _poly_entry(ob, depsgraph, space, limits)
    return hit[1], hit[2]


# ---------------------------------------------------------------------------
# Textured Polygon, as em4.exe draws it (0x46e260, litpolygon_glow shader)
# ---------------------------------------------------------------------------

GLOW_SCALE = 1.3333333730697632     # em4.exe 0x9d60f0: textured polygons grow by 4/3
_F32 = struct.Struct("<f")


def _f32(x):
    """x rounded to a 32-bit float, like the game's SSE maths."""
    return _F32.unpack(_F32.pack(x))[0]


def litpoly_uvs(g):
    """Texture coordinates of a light polygon's points (game space, as
    floats), worked out like em4.exe 0x46e440 - 0x46ee66: the polygon's
    normal (made to point to the side its corners mostly turn around, then
    flipped when the first non-zero of its area sums z, x, y is negative),
    Euler angles (0, acos(nx) - 90, acos(ny) - 90) through Vision's
    EulerToMatrix (vision71.dll 0x10023830: Rz Ry Rx), and u, v = the first
    two rows times each point, each stretched to 0..1 over the polygon.
    The signs are decided in 32-bit floats in the game's order, so a
    standing polygon gets the same side as in the game."""
    f = _f32
    n = len(g)
    if n < 3:
        return [(0.5, 0.5)] * n
    p0, p1, pl = g[0], g[1], g[-1]
    ax, ay, az = f(p0[0] - pl[0]), f(p0[1] - pl[1]), f(p0[2] - pl[2])
    bx, by, bz = f(p1[0] - pl[0]), f(p1[1] - pl[1]), f(p1[2] - pl[2])
    nx = f(f(bz * ay) - f(by * az))
    ny = f(f(az * bx) - f(bz * ax))
    nz = f(f(by * ax) - f(ay * bx))
    length = f(math.sqrt(nx * nx + ny * ny + nz * nz))           # em4.exe 0x402450
    if not length > 0.0 or not math.isfinite(length):
        # no normal: the game's maths gives no number here
        return [(0.5, 0.5)] * n
    nx, ny, nz = f(nx / length), f(ny / length), f(nz / length)
    # area sums (the z one closed, x and y without the closing edge) and
    # the corner vote; the game starts the vote at -1 and skips the last corner
    sz = f(f(pl[0] * p0[1]) - f(pl[1] * p0[0]))
    sx = sy = 0.0
    vote = -1
    for i in range(n - 1):
        a, b, prev = g[i], g[i + 1], g[i - 1]
        sz = f(f(f(b[1] * a[0]) - f(b[0] * a[1])) + sz)
        sy = f(f(f(a[2] * b[0]) - f(b[2] * a[0])) + sy)
        sx = f(f(f(b[2] * a[1]) - f(a[2] * b[1])) + sx)
        e1 = (f(a[0] - prev[0]), f(a[1] - prev[1]), f(a[2] - prev[2]))
        e2 = (f(b[0] - prev[0]), f(b[1] - prev[1]), f(b[2] - prev[2]))
        cx = f(f(e1[1] * e2[2]) - f(e1[2] * e2[1]))
        cy = f(f(e1[2] * e2[0]) - f(e1[0] * e2[2]))
        cz = f(f(e1[0] * e2[1]) - f(e1[1] * e2[0]))
        d = f(f(f(nz * cz) + f(ny * cy)) + f(cx * nx))
        vote += 1 if d >= 0.0 else -1
    if vote < 0:
        nx, ny, nz = -nx, -ny, -nz
    side = sz if sz != 0.0 else (sx if sx != 0.0 else sy)
    if side < 0.0:
        nx, ny, nz = -nx, -ny, -nz
    nl = math.sqrt(nx * nx + nz * nz + ny * ny)
    pitch = math.acos(max(-1.0, min(1.0, nx / nl))) - 0.5 * math.pi     # B, about y
    roll = math.acos(max(-1.0, min(1.0, ny / nl))) - 0.5 * math.pi      # C, about x
    sb, cb, sc, cc = math.sin(pitch), math.cos(pitch), math.sin(roll), math.cos(roll)
    us = [cb * p[0] + sb * sc * p[1] + sb * cc * p[2] for p in g]
    vs = [cc * p[1] - sc * p[2] for p in g]
    u0, v0 = min(us), min(vs)
    du, dv = max(us) - u0, max(vs) - v0
    du = du if du != 0.0 else 1.0
    dv = dv if dv != 0.0 else 1.0
    return [((u - u0) / du, (v - v0) / dv) for u, v in zip(us, vs)]


def glow_polygon(pts, space):
    """A Textured Polygon as the game draws it: grown to 4/3 about the mean
    of its points (em4.exe 0x469060), with texture coordinates from
    litpoly_uvs. pts are world points; -> (world points, [(u, v)])."""
    f = _f32
    g = [tuple(f(c) for c in space.to_game(p)) for p in pts]   # as the .e4p stores them
    sx = sy = sz = 0.0
    for x, y, z in g:
        sx, sy, sz = f(x + sx), f(y + sy), f(z + sz)
    inv = f(1.0 / len(g))
    c = (f(inv * sx), f(inv * sy), f(inv * sz))
    grown = [tuple(f(ci + f(f(pi - ci) * GLOW_SCALE)) for pi, ci in zip(p, c)) for p in g]
    return [space.to_blender(p) for p in grown], litpoly_uvs(grown)


def _poly_drawing(entry, ls, space, scene, sh, use_tex):
    """A light's polygons as the game draws them (kept with the polygons,
    one per look): Textured Polygon grown to 4/3 with litpolygon_glow.tga
    over it, else in plain colour. Each polygon is a fan from its first
    point; Polygon Darken polygons are plain (the game's darken shader
    needs a texture the game doesn't have)."""
    glow = None
    if use_tex and ls.polyglow and not ls.polydarken:
        glow = polygon_glow_texture(scene)      # None: not found, plain colour
    base = (ls.polygoncolor[0], ls.polygoncolor[1], ls.polygoncolor[2])
    look = (base, id(glow) if glow is not None else None, tuple(map(tuple, space.A)), space.k,
            sh is not None)
    looks = entry[3]
    d = looks.get(look)
    if d is not None:
        return d
    pos, uv, col = [], [], []
    for pts, face_color in entry[1]:
        if face_color is not None:
            c = (((face_color >> 16) & 255) / 255.0, ((face_color >> 8) & 255) / 255.0,
                 (face_color & 255) / 255.0, 1.0)
        else:
            c = (base[0], base[1], base[2], 1.0)
        if glow is not None:
            pts, uvs = glow_polygon(pts, space)
        else:
            uvs = [(0.5, 0.5)] * len(pts)
        for i in range(1, len(pts) - 1):
            for j in (0, i, i + 1):
                pos.append(pts[j])
                uv.append(uvs[j])
                col.append(c)
    d = _Drawing(pos, uv, col, glow or white_texture(), sh)
    if len(looks) >= LOOKS_KEPT:
        looks.clear()
    looks[look] = d
    return d


# the radiation area: the game writes Position 1 - 4 with these texture
# coordinates and draws the triangles 2 1 3 and 1 3 4 (em4.exe 0x46d5a0)
RAD_UV = ((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0))
RAD_TRIS = (1, 0, 2, 0, 2, 3)


def view_position(rv3d):
    """Where the game's camera would be for this 3D view: the eye of a
    perspective view; an orthographic view looks from far away along its
    direction (returned as None, with the direction second)."""
    vi = rv3d.view_matrix.inverted()
    if rv3d.is_perspective:
        return vi.translation.copy(), None
    return None, -vi.to_3x3().col[2].normalized()


def fake_volume_quad(piece, light_pos, eye, look, space):
    """The 4 corners of a Fake Volume (billboard) radiation area as the game
    lays them out each frame (em4.exe 0x46d635 - 0x46dd64, the look-at matrix
    from 0x472985 = vision71 MatrixLookAt(camera, light, up (0, 0, 1))):
    each corner's offset l from the centre, in the light's game axes (x
    forward, y left, z up), turned 90 degrees about y (0x473700) and laid
    out along d (from the camera to the light), L = up x d and U = d x L:
    corner = centre + d * l.z + L * l.y - U * l.x. A flat area becomes a
    sprite facing the camera, its forward edge pointing down. All in Blender
    space (the game's axes through the scene's axis settings)."""
    from mathutils import Vector
    ex = space.A @ Vector((0.0, 1.0, 0.0))        # game x (forward)
    ey = space.A @ Vector((-1.0, 0.0, 0.0))       # game y (left)
    ez = space.A @ Vector((0.0, 0.0, 1.0))        # game z (up)
    c = (piece[0] + piece[1] + piece[2] + piece[3]) * 0.25
    d = (light_pos - eye) if eye is not None else look
    if d.length < 1e-9:
        return [p.copy() for p in piece]
    d = d.normalized()
    side = ez.cross(d)
    if side.length < 1e-6:
        # straight from above: the game's matrix has no side then; keep the
        # area as it is
        return [p.copy() for p in piece]
    side.normalize()
    upv = d.cross(side).normalized()
    out = []
    for p in piece:
        o = p - c
        lx, ly, lz = o.dot(ex), o.dot(ey), o.dot(ez)
        out.append(c + d * lz + side * ly - upv * lx)
    return out


def _rad_drawing(ob, ls, q, scene, sh, use_tex, view=None):
    """The lit radiation area of a light (kept until it, its lightmap or its
    colour changes): its lightmap over each 4-corner area, else plain. With
    Fake Volume (view = (eye, look, space)) the first area faces the view."""
    tex = (lightmap_texture(texture_name(ls, "lightmap_name"), scene) if use_tex else None) \
        or white_texture()
    c = ls.lightcolor
    pieces = radiation_pieces(q)
    if view is not None and pieces:
        eye, look, space = view
        pieces[0] = fake_volume_quad(pieces[0], ob.matrix_world.translation, eye, look, space)
    key = (tuple(tuple(p) for piece in pieces for p in piece), id(tex), (c[0], c[1], c[2]),
           sh is not None)
    hit = _rad_cache.get(ob.name)
    if hit is not None and hit[0] == key:
        return hit[1]
    colour = (c[0], c[1], c[2], 1.0)
    pos, uv, col = [], [], []
    for piece in pieces:
        for i in RAD_TRIS:
            pos.append(piece[i])
            uv.append(RAD_UV[i])
            col.append(colour)
    d = _Drawing(pos, uv, col, tex, sh)
    if ob.name not in _rad_cache and len(_rad_cache) >= RAD_KEPT:
        _rad_cache.clear()
    _rad_cache[ob.name] = (key, d)
    return d


# bumped by every depsgraph update: the corona occlusion traces again only
# when something in the scene changed (or the view, see _blocked_coronas)
_scene_gen = [0]


@bpy.app.handlers.persistent
def _on_depsgraph_update(scene, depsgraph):
    _scene_gen[0] += 1
    for update in depsgraph.updates:
        if update.is_updated_geometry:
            idb = update.id
            if isinstance(idb, bpy.types.Object):
                _poly_cache.pop(idb.original.name, None)
            else:
                # a mesh changed: we don't know which objects use it
                _poly_cache.clear()
                return


@bpy.app.handlers.persistent
def _on_file_or_undo(*_args):
    # objects of another file, or an older state of this one, can have the
    # same names as the cached ones
    _poly_cache.clear()
    _rad_cache.clear()
    _occl.clear()
    _anim_cache.clear()
    _clear_timeline()


_RESET_HANDLERS = ("load_post", "undo_post", "redo_post")


# ---------------------------------------------------------------------------
# Flash model
# ---------------------------------------------------------------------------

# flash_peak and flash_brightness live in properties (Multi-Flash included)


def preview_time(scene):
    settings = scene.em4_preview
    if settings.use_scene_time:
        fps = scene.render.fps / scene.render.fps_base
        return scene.frame_current / fps
    return (time.monotonic() - _start_time) * settings.speed


def frame_span(scene):
    """Flash time one redraw stands for: a scene frame with Use Timeline,
    else the time between two animation redraws (times Speed)."""
    settings = scene.em4_preview
    if settings.use_scene_time:
        return scene.render.fps_base / scene.render.fps
    return settings.speed / REDRAW_HZ


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

# Corona occlusion, like the game: it traces from the camera to each corona
# (every 5 frames) and hides the corona outright when the model is in the way.
# Kept per 3D view: with two views (or Quad View) one shared entry was
# out of date at every redraw, so the rays were traced again each frame.
# Traced again when the view, the scene (any depsgraph update), the frame or
# the coronas change, and at least every OCCL_MAX_AGE seconds.
_occl = {}        # 3D view -> (view key, time, hidden corona names)
OCCL_VIEWS = 16   # views kept before the cache starts again
OCCL_MAX_AGE = 1.0


def _blocked_coronas(scene, depsgraph, rv3d, lights, space):
    view_inv = rv3d.view_matrix.inverted()
    key = tuple(round(v, 4) for row in view_inv for v in row) + (
        scene.as_pointer(), scene.frame_current, _scene_gen[0],
        tuple(ob.name for ob, _ls in lights))
    now = time.monotonic()
    view = rv3d.as_pointer()
    hit = _occl.get(view)
    if hit is not None and hit[0] == key and now - hit[1] < OCCL_MAX_AGE:
        return hit[2]
    eye = view_inv.translation
    back = view_inv.to_3x3().col[2].normalized()      # towards the viewer
    skip_tol = space.length_to_blender(2.0)
    hidden = set()
    for ob, _ls in lights:
        pos = ob.matrix_world.translation
        origin = eye.copy() if rv3d.is_perspective else pos + back * 10000.0
        d = pos - origin
        dist = d.length
        if dist < 1e-6:
            continue
        d /= dist
        reach = dist - max(skip_tol, 0.005 * dist)
        o = origin.copy()
        for _step in range(12):
            hit, loc, _n, _i, hob, _m = scene.ray_cast(depsgraph, o, d, distance=reach - (o - origin).length)
            if not hit:
                break
            if hob is None or (getattr(hob, "light_settings", None) is not None
                               and hob.light_settings.enable) or hob.get("em4_radiation_of"):
                o = loc + d * 1e-4        # lenses and radiation planes don't block
                if (o - origin).length >= reach:
                    break
                continue
            hidden.add(ob.name)
            break
    if view not in _occl and len(_occl) >= OCCL_VIEWS:
        _occl.clear()
    _occl[view] = (key, now, hidden)
    return hidden


def _light_objects(context):
    view_layer = context.view_layer
    for ob in context.scene.objects:
        ls = getattr(ob, "light_settings", None)
        if ls is None or not ls.enable:
            continue
        if not ob.visible_get(view_layer=view_layer):
            continue
        yield ob, ls


def draw_callback():
    global _draw_failed
    if _draw_failed:
        return
    context = bpy.context
    scene = context.scene
    if scene is None:
        return
    settings = getattr(scene, "em4_preview", None)
    if settings is None or not settings.enable:
        return
    rv3d = context.region_data
    if rv3d is None:
        return
    try:
        _draw(context, scene, settings, rv3d)
    except Exception as e:
        # stop drawing instead of failing on every redraw (an ID property
        # can't be changed from inside a draw callback)
        _draw_failed = True
        print("EM4 preview stopped after an error:", repr(e))
    finally:
        gpu.state.blend_set('NONE')
        gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(True)


def reset_error():
    global _draw_failed
    _draw_failed = False


def _draw_lines(pos, col):
    """Anti-aliased lines of the same width on every GPU. (Wide lines through
    the plain colour shader are deprecated in Blender and stay 1 pixel on
    GPUs without wide-line support.)"""
    shader = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
    batch = batch_for_shader(shader, 'LINES', {"pos": pos, "color": col})
    shader.bind()
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    shader.uniform_float("lineWidth", LINE_WIDTH * bpy.context.preferences.system.pixel_size)
    shader.uniform_bool("lineSmooth", True)
    batch.draw(shader)


def _draw_drawings(sh, items):
    """Draw [(drawing, brightness)] with the preview shader (one draw each,
    nothing made), or - without it - untextured with Blender's shader."""
    if sh is not None:
        _bind_tex_shader(sh)
        for d, level in items:
            if d.batch is not None:
                _draw_tex(sh, d.batch, d.tex, level)
        return
    pos, col = [], []
    for d, level in items:
        pos += d.pos
        col += [(c[0] * level, c[1] * level, c[2] * level, c[3]) for c in d.col]
    if pos:
        shader = gpu.shader.from_builtin('SMOOTH_COLOR')
        batch_for_shader(shader, 'TRIS', {"pos": pos, "color": col}).draw(shader)
        draw_stats["draws"] += 1


CORONA_UV = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
CORONA_TRIS = (0, 1, 2, 0, 2, 3)


def _draw_coronas(sh, coronas):
    """Draw [(texture, 4 corners, colour)]: one draw per texture with the
    preview shader, else one per corona with Blender's."""
    if sh is not None:
        groups = {}
        for tex, corners, rgba in coronas:
            g = groups.get(id(tex))
            if g is None:
                g = groups[id(tex)] = (tex, [], [], [])
            for i in CORONA_TRIS:
                g[1].append(corners[i])
                g[2].append(CORONA_UV[i])
                g[3].append(rgba)
        _bind_tex_shader(sh)
        for tex, pos, uv, col in groups.values():
            batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "texCoord": uv, "color": col})
            _draw_tex(sh, batch, tex, 1.0)
            draw_stats["coronas"] += 1
        return
    img = gpu.shader.from_builtin('IMAGE_COLOR')
    img.bind()
    for tex, corners, rgba in coronas:
        img.uniform_sampler("image", tex)
        img.uniform_float("color", rgba)
        batch_for_shader(img, 'TRIS', {
            "pos": [corners[i] for i in CORONA_TRIS],
            "texCoord": [CORONA_UV[i] for i in CORONA_TRIS],
        }).draw(img)
        draw_stats["draws"] += 1
        draw_stats["coronas"] += 1


def _draw(context, scene, settings, rv3d):
    t = preview_time(scene)
    shot = settings.screenshot          # Screenshot Mode: no helper lines
    span = frame_span(scene)
    view_rot = rv3d.view_matrix.inverted().to_3x3()
    right = view_rot.col[0].normalized()
    up = view_rot.col[1].normalized()
    space = GameSpace.from_scene(scene)
    limits = Limits.from_scene(scene)
    eye, look = view_position(rv3d)
    sh = tex_shader()
    use_tex = settings.use_game_textures
    draw_stats["draws"] = draw_stats["coronas"] = 0

    line_pos, line_col = [], []
    rad_items, poly_items = [], []      # (drawing, brightness)
    coronas = []                        # (texture, corners, colour)

    depsgraph = context.evaluated_depsgraph_get()
    lights = [(ob, ls) for ob, ls in _light_objects(context)
              if settings.night or ls.lightvis == '0']
    hidden = set()
    if settings.hide_blocked:
        hidden = _blocked_coronas(scene, depsgraph, rv3d,
                                  [(o, l) for o, l in lights if l.showcorona and l.corona > 0.0],
                                  space)

    for ob, ls in lights:
        # the brightest moment since the redraw before: a blink shorter than
        # the time between two redraws still shows
        b = flash_peak(ls, t - span, t) if settings.animate else 1.0
        # the radiation and the polygons follow the map's light level, or its
        # bright level with Bright Light; coronas follow neither
        lvl = bright_level(settings.light_level) if ls.brightlight else settings.light_level
        selected = ob.select_get()

        if ls.showcorona and b > 0.0 and ls.corona > 0.0 and ob.name not in hidden:
            center = ob.matrix_world.translation.copy()
            radius = 0.5 * space.length_to_blender(ls.corona) * settings.corona_scale
            k = b * settings.corona_brightness
            tex = corona_texture(texture_name(ls, "coronatex_name"), scene) if use_tex else None
            r, u = right * radius, up * radius
            corners = [center - r - u, center + r - u, center + r + u, center - r + u]
            c = ls.lightcolor
            if tex is not None:
                if settings.tint_coronas:
                    rgba = (c[0] * k, c[1] * k, c[2] * k, 1.0)
                else:
                    rgba = (k, k, k, 1.0)
                coronas.append((tex, corners, rgba))
            else:
                # no texture: a soft round glow in the light colour
                g = min(1.0, k)
                coronas.append((soft_glow_texture(), corners, (c[0] * g, c[1] * g, c[2] * g, 1.0)))

        if ob.type == 'MESH' and ls.showpoly and settings.show_polygons:
            entry = _poly_entry(ob, depsgraph, space, limits.for_object(ob))
            polys = entry[1]
            # Polygon Darken (darklight): full colour while on, else it
            # fades with the flash. The game draws the polygons of a
            # flashing Bright Light black (properties.bright_problem)
            if ls.polydarken:
                pb = 0.6
            elif ls.brightlight and any(f > STEADY_FREQ for f, _o, _l in flash_list(ls)):
                pb = 0.0
            else:
                pb = 0.6 * b * lvl
            if b > 0.0 and polys and pb > 0.0:
                poly_items.append((_poly_drawing(entry, ls, space, scene, sh, use_tex), pb))
            if settings.show_poly_edges and selected and not shot:
                ec = (1.0, 0.55, 0.1, 0.9)
                for pts, _c in polys:
                    for i in range(len(pts)):
                        line_pos += [pts[i], pts[(i + 1) % len(pts)]]
                        line_col += [ec, ec]

        if ls.radiate and settings.show_radiation:
            q = radiation_points(ls)
            if (settings.dark or shot) and b > 0.0 and len(q) >= 3:
                # at night (and in Screenshot Mode) the radiation lights up its area
                view = (eye, look, space) if ls.fakevol else None
                rad_items.append((_rad_drawing(ob, ls, q, scene, sh, use_tex, view),
                                  0.22 * b * lvl))
            if shot:
                continue
            a = 0.9 if selected else 0.35
            rc = (ls.lightcolor[0], ls.lightcolor[1], ls.lightcolor[2], a * max(b * lvl, 0.25))
            n = len(q)
            for i in range(n):
                line_pos += [q[i], q[(i + 1) % n]]
                line_col += [rc, rc]
            if n != 4 and selected:
                # where the outline is cut into the game's 4-corner areas
                dc = (rc[0], rc[1], rc[2], 0.3 * rc[3])
                for piece in radiation_pieces(q)[:-1]:
                    line_pos += [piece[0], piece[3]]
                    line_col += [dc, dc]

    if settings.dark:
        from .workbench import draw_dark
        draw_dark(settings.darkness)

    # everything is added to the screen (the colours are already scaled by
    # the brightness: premultiplied)
    gpu.state.depth_mask_set(False)
    gpu.state.depth_test_set('LESS_EQUAL')
    if rad_items or poly_items:
        gpu.state.blend_set('ADDITIVE_PREMULT')
        _draw_drawings(sh, rad_items + poly_items)

    if line_pos:
        gpu.state.blend_set('ALPHA')
        _draw_lines(line_pos, line_col)

    if coronas:
        gpu.state.blend_set('ADDITIVE_PREMULT')
        gpu.state.depth_test_set('NONE' if settings.coronas_on_top else 'LESS_EQUAL')
        _draw_coronas(sh, coronas)


# ---------------------------------------------------------------------------
# Flash timeline: how bright each selected light is, over two seconds
# ---------------------------------------------------------------------------

TIMELINE_SECONDS = 2.0
TIMELINE_ROWS = 16
_TL_SAMPLES = 240

# The rows are worked out once per two-second window (and again when a
# light's timing, colour or the selection changes), and everything but the
# playhead and the text is one cached batch per panel size (3D views of
# different widths each keep theirs): a redraw only draws.
_tl = {"key": None, "rows": None, "batches": {}}
TL_SIZES = 8            # panel sizes kept before the batches start again


def _clear_timeline():
    _tl.update(key=None, rows=None, batches={})


def _timeline_lights(context):
    lights = [ob for ob in context.selected_objects
              if getattr(ob, "light_settings", None) is not None and ob.light_settings.enable
              and not ob.get("em4_radiation_of")]
    from .export_e4p import _natural_key
    lights.sort(key=lambda o: _natural_key(o.name))
    return lights


def _timeline_data(context, t):
    """(cache key, rows, playhead 0..1, selected lights not shown); the rows
    are those of timeline_rows."""
    lights = _timeline_lights(context)
    w = TIMELINE_SECONDS
    t0 = math.floor(t / w) * w
    shown = lights[:TIMELINE_ROWS]
    specs = tuple((ob.name, tuple(flash_list(ob.light_settings)), ob.light_settings.capint,
                   tuple(ob.light_settings.lightcolor),
                   cycle_seconds(ob.light_settings.flashfreq) <= 0.0) for ob in shown)
    key = (t0, specs)
    if _tl["key"] != key:
        n = _TL_SAMPLES
        rows = []
        for name, flashes, capint, colour, steady in specs:
            # each sample is the highest brightness in its slice of the
            # window, so a short flash can't fall between two samples
            levels = [flashes_peak(flashes, capint, t0 + w * i / n, t0 + w * (i + 1) / n)
                      for i in range(n)]
            segs, start = [], None
            for i in range(n + 1):
                on = i < n and levels[i] > 0.0
                if on and start is None:
                    start = i
                elif not on and start is not None:
                    segs.append((start / n, i / n))
                    start = None
            rows.append((name, colour, segs, steady, levels))
        _tl.update(key=key, rows=rows, batches={})
    return key, _tl["rows"], (t - t0) / w, len(lights) - len(shown)


def timeline_rows(context, t):
    """[(name, colour, [(start, end) in 0..1 of the window], steady,
    [brightness 0..1 per sample])] for the selected lights, the playhead
    position 0..1 and how many selected lights are not shown."""
    _key, rows, head, more = _timeline_data(context, t)
    return rows, head, more


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y0), (x1, y1), (x0, y1)]


def _timeline_geometry(rows, ui, bar_w):
    """Points and colours of the timeline but the playhead, in drawing
    order: the panel, per light its bar, the band where it is on and its
    brightness curve, then the half-second ticks."""
    row_h, name_w = 18 * ui, 110 * ui
    x, y = 20 * ui, 40 * ui
    top = y + row_h * len(rows)
    bx = x + name_w
    pos, col = [], []

    def fill(pts, colour):
        pos.extend(pts)
        col.extend([colour] * len(pts))

    fill(_rect(x - 4 * ui, y - 4 * ui, x + name_w + bar_w + 4 * ui, top + 18 * ui),
         (0.0, 0.0, 0.0, 0.55))
    for k, (_name, colour, segs, steady, levels) in enumerate(rows):
        ry = top - row_h * (k + 1)
        y0, y1 = ry + 2 * ui, ry + row_h - 2 * ui
        fill(_rect(bx, y0, bx + bar_w, y1), (0.18, 0.18, 0.18, 0.9))
        c = (min(colour[0] * 1.2 + 0.1, 1.0), min(colour[1] * 1.2 + 0.1, 1.0),
             min(colour[2] * 1.2 + 0.1, 1.0), 1.0 if not steady else 0.6)
        # faint band where the light is on, solid curve for its brightness
        band = (c[0], c[1], c[2], 0.25)
        for a, b in segs:
            fill(_rect(bx + a * bar_w, y0, bx + max(b * bar_w, a * bar_w + 1.0), y1), band)
        n = len(levels)
        i = 0
        while i < n:
            v = levels[i]
            j = i + 1
            while j < n and levels[j] == v:
                j += 1              # one rectangle for a run of equal samples
            if v > 0.0:
                fill(_rect(bx + bar_w * i / n, y0, bx + bar_w * j / n,
                           y0 + max((y1 - y0) * v, 1.0)), c)
            i = j
    m = int(TIMELINE_SECONDS * 2)   # one tick per half second
    for i in range(m + 1):
        tx = bx + bar_w * i / m
        fill(_rect(tx - 0.5, y - 3 * ui, tx + 0.5, y), (0.7, 0.7, 0.7, 0.8))
    return pos, col


def draw_timeline(context, region_width, ui, t):
    """Draw the flash timeline in the corner of a view (pixel space)."""
    _key, rows, head, more = _timeline_data(context, t)
    if not rows:
        return
    import blf
    row_h, name_w = 18 * ui, 110 * ui
    bar_w = min(320 * ui, region_width - name_w - 40 * ui)
    if bar_w < 60:
        return
    x, y = 20 * ui, 40 * ui
    top = y + row_h * len(rows)
    bx = x + name_w
    gpu.state.blend_set('ALPHA')
    smooth = gpu.shader.from_builtin('SMOOTH_COLOR')
    batches = _tl["batches"]        # of these rows (_timeline_data renews it)
    batch = batches.get((ui, bar_w))
    if batch is None:
        if len(batches) >= TL_SIZES:
            batches.clear()
        pos, col = _timeline_geometry(rows, ui, bar_w)
        batch = batches[(ui, bar_w)] = batch_for_shader(smooth, 'TRIS', {"pos": pos, "color": col})
    batch.draw(smooth)
    hx = bx + head * bar_w
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'TRIS', {"pos": _rect(hx - 1, y, hx + 1, top)})
    shader.bind()
    shader.uniform_float("color", (1.0, 1.0, 1.0, 0.9))
    batch.draw(shader)
    font = 0
    blf.size(font, 11 * ui)
    blf.color(font, 0.85, 0.85, 0.85, 1.0)
    blf.position(font, x, top + 4 * ui, 0)
    blf.draw(font, "Flash timeline (%g s, height = brightness)%s" % (
        TIMELINE_SECONDS, "  +%d more selected" % more if more else ""))
    for k, row in enumerate(rows):
        name = row[0]
        blf.position(font, x, top - row_h * (k + 1) + 3 * ui, 0)
        blf.draw(font, name if len(name) <= 16 else name[:14] + "..")


def timeline_callback():
    context = bpy.context
    scene = context.scene
    settings = getattr(scene, "em4_preview", None) if scene else None
    if settings is None or not (settings.enable and settings.show_timeline) or settings.screenshot:
        return
    region = context.region
    if region is None or context.mode != 'OBJECT':
        return
    try:
        draw_timeline(context, region.width, context.preferences.view.ui_scale,
                      preview_time(scene))
    except Exception as e:
        print("EM4 flash timeline:", repr(e))
    finally:
        gpu.state.blend_set('NONE')


# ---------------------------------------------------------------------------
# Animation timer: redraws the 3D views while something in the preview moves
# ---------------------------------------------------------------------------

ANIM_RECHECK = 0.5      # seconds a "something moves" answer is kept
_anim_cache = {}        # (scene, view layer) -> when it was last seen moving


def scene_animates(scene, view_layer, settings):
    """True while the animated preview changes from one redraw to the next:
    a light it draws flashes, or the flash timeline shows a playhead. (A
    light with a steady flash among its flashes stays at full brightness.)"""
    timeline = settings.show_timeline
    if timeline:
        act = view_layer.objects.active
        timeline = act is None or act.mode == 'OBJECT'
    for ob in scene.objects:
        ls = getattr(ob, "light_settings", None)
        if ls is None or not ls.enable:
            continue
        if timeline and ob.select_get(view_layer=view_layer) and not ob.get("em4_radiation_of"):
            return True
        if not (settings.night or ls.lightvis == '0'):
            continue
        if not ob.visible_get(view_layer=view_layer):
            continue
        if all(f > STEADY_FREQ for f, _o, _l in flash_list(ls)):
            return True
    return False


def _redraw_timer():
    wm = bpy.context.window_manager
    if wm is None:
        return 0.5
    animating = False
    now = time.monotonic()
    for window in wm.windows:
        scene = window.scene
        s = getattr(scene, "em4_preview", None)
        if s is None or not (s.enable and s.animate) or s.use_scene_time:
            continue
        view_layer = window.view_layer
        key = (scene.as_pointer(), view_layer.as_pointer())
        seen = _anim_cache.get(key)
        # "moves" is kept a moment (the check walks every object); "still"
        # is checked again at every tick, so a new flash starts at once
        if seen is None or now - seen >= ANIM_RECHECK:
            if not scene_animates(scene, view_layer, s):
                _anim_cache.pop(key, None)
                continue
            if key not in _anim_cache and len(_anim_cache) >= 32:
                _anim_cache.clear()
            _anim_cache[key] = now
        animating = True
        if window.screen is None:
            continue
        # only the view itself: the sidebar's panels don't change with the
        # flashes, and redrawing them 30 times a second made Blender slow
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                for region in area.regions:
                    if region.type == 'WINDOW':
                        region.tag_redraw()
    return 1.0 / REDRAW_HZ if animating else 0.25


def _tag_redraw(self=None, context=None):
    reset_error()
    _occl.clear()         # a light setting changed: which coronas are blocked may too
    wm = bpy.context.window_manager
    if wm is None:
        return
    for window in wm.windows:
        if window.screen is None:
            continue
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


# ---------------------------------------------------------------------------
# Settings (per scene)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Screenshot Mode: only what the game shows - the radiation plane objects
# and every helper line are hidden, the coronas, polygons and the radiation's
# glow stay
# ---------------------------------------------------------------------------

SHOT_HIDDEN = "em4_shot_hidden"     # scene: names of the planes Screenshot Mode hid


def set_screenshot_planes(scene, view_layer, on):
    """Hide the radiation plane objects shown in view_layer (on), or show
    again the ones hidden that way (off) - a plane hidden by hand stays
    hidden. Returns how many changed."""
    from .properties import RADIATION_TAG
    n = 0
    if on:
        hid = [str(x) for x in scene.get(SHOT_HIDDEN, [])]
        for o in scene.objects:
            if o.get(RADIATION_TAG) is None or o.name in hid:
                continue
            try:
                if o.visible_get(view_layer=view_layer):
                    o.hide_set(True, view_layer=view_layer)
                    hid.append(o.name)
                    n += 1
            except RuntimeError:
                pass                    # not in this view layer
        scene[SHOT_HIDDEN] = hid
    else:
        for name in scene.get(SHOT_HIDDEN, []):
            o = scene.objects.get(str(name))
            if o is None or o.get(RADIATION_TAG) is None:
                continue
            try:
                if o.hide_get(view_layer=view_layer):
                    o.hide_set(False, view_layer=view_layer)
                    n += 1
            except RuntimeError:
                pass
        if SHOT_HIDDEN in scene:
            del scene[SHOT_HIDDEN]
    return n


def _screenshot_update(self, context):
    if self.screenshot:
        self.enable = True              # the lights are drawn by the preview
    vl = getattr(context, "view_layer", None) if context is not None else None
    if vl is not None:
        set_screenshot_planes(context.scene, vl, self.screenshot)
    if context is not None and context.scene is not None:
        from .parts import set_screenshot_parts
        set_screenshot_parts(context.scene, self.screenshot)
    _tag_redraw()


class EM4PreviewSettings(bpy.types.PropertyGroup):
    enable: bpy.props.BoolProperty(
        name="Live Preview",
        description="Draw Emergency 4 coronas, light polygons and radiation in the 3D viewport",
        default=False,
        update=_tag_redraw,
    )
    animate: bpy.props.BoolProperty(
        name="Animate Flashing",
        description="Play the flash pattern (Flash Frequency / Offset / Intensity Limit)",
        default=True,
        update=_tag_redraw,
    )
    use_scene_time: bpy.props.BoolProperty(
        name="Use Timeline",
        description="Drive the flashing from the current frame instead of real time "
                    "(scrub the timeline to step through a pattern)",
        default=False,
        update=_tag_redraw,
    )
    speed: bpy.props.FloatProperty(
        name="Speed",
        description="Slow down or speed up the real-time flash preview",
        default=1.0, min=0.05, max=4.0,
    )
    night: bpy.props.BoolProperty(
        name="Night",
        description="Show lights set to 'Only At Night' / 'Random At Night'",
        default=True,
        update=_tag_redraw,
    )
    dark: bpy.props.BoolProperty(
        name="Dark Scene",
        description="See the lights like at night: the viewport is darkened (the model stays "
                    "faintly visible) and the lights and their radiation are drawn on top. "
                    "Also in the 3D view header",
        default=False,
        update=lambda self, context: __import__(__package__ + ".workbench",
                                                fromlist=["x"]).dark_update(self, context),
    )
    darkness: bpy.props.FloatProperty(
        name="Darkness", description="How dark the scene gets (1 = black)",
        default=0.85, min=0.0, max=0.98, subtype='FACTOR', update=_tag_redraw)
    show_polygons: bpy.props.BoolProperty(name="Polygons", default=True, update=_tag_redraw)
    show_radiation: bpy.props.BoolProperty(name="Radiation", default=True, update=_tag_redraw)
    show_poly_edges: bpy.props.BoolProperty(
        name="Polygon Outlines",
        description="Outline the game polygons of selected lights (shows how faces are split)",
        default=True, update=_tag_redraw)
    coronas_on_top: bpy.props.BoolProperty(
        name="Coronas On Top",
        description="Draw coronas over geometry, like the game (it draws them without a depth "
                    "test). Off: cut by the model where it is in front",
        default=True,
        update=_tag_redraw,
    )
    hide_blocked: bpy.props.BoolProperty(
        name="Hide Blocked Coronas",
        description="Like the game: a corona disappears completely when the model is between "
                    "it and the camera (the game checks a line to each corona; lenses and "
                    "other lights don't count)",
        default=True,
        update=_tag_redraw,
    )
    light_level: bpy.props.FloatProperty(
        name="Map Light Level",
        description="The map's light level for radiation and polygons: 1.0 at night, 0.2 at "
                    "midday. Bright Lights get the daylight level that goes with it (0.32 at "
                    "night, 1.0 at midday); coronas are never dimmed (preview only)",
        default=1.0, min=0.0, max=1.0, subtype='FACTOR',
        update=_tag_redraw,
    )
    use_game_textures: bpy.props.BoolProperty(
        name="Game Textures",
        description="Draw with the textures from the mod / game folder: the corona texture, "
                    "the radiation lightmap (Dark Scene) and the game's polygon glow for "
                    "Textured Polygon. Off: soft round coronas and plain colours",
        default=True,
        update=_tag_redraw,
    )
    tint_coronas: bpy.props.BoolProperty(
        name="Tint With Light Color",
        description="Multiply the corona texture by the Light Color (off: texture colours as they are)",
        default=False,
        update=_tag_redraw,
    )
    corona_brightness: bpy.props.FloatProperty(
        name="Corona Brightness",
        description="Brightness of the corona (preview only, not exported)",
        default=1.0, min=0.1, max=10.0,
        update=_tag_redraw,
    )
    show_timeline: bpy.props.BoolProperty(
        name="Flash Timeline",
        description="Show when each selected light is on, over two seconds, in the corner of "
                    "the 3D view (Object Mode)",
        default=True, update=_tag_redraw)
    corona_scale: bpy.props.FloatProperty(
        name="Corona Scale",
        description="Visual size multiplier for coronas (preview only, not exported)",
        default=1.0, min=0.05, max=10.0,
        update=_tag_redraw,
    )
    screenshot: bpy.props.BoolProperty(
        name="Screenshot Mode",
        description="For pictures: hides the radiation plane objects and every helper line "
                    "(radiation and polygon outlines, the flash timeline, the children "
                    "markers, the axes of the parts Show Parts made and the physics boxes) "
                    "and keeps the coronas, the light polygons, the glow of the radiation "
                    "on the ground (also without Dark Scene) and the child models. Off: what "
                    "it hid is shown again. Preview only: nothing is exported differently",
        default=False,
        update=_screenshot_update,
    )


def register():
    global _draw_handle
    bpy.utils.register_class(EM4PreviewSettings)
    bpy.types.Scene.em4_preview = bpy.props.PointerProperty(type=EM4PreviewSettings)
    _draw_handle = bpy.types.SpaceView3D.draw_handler_add(draw_callback, (), 'WINDOW', 'POST_VIEW')
    global _timeline_handle
    _timeline_handle = bpy.types.SpaceView3D.draw_handler_add(timeline_callback, (), 'WINDOW',
                                                              'POST_PIXEL')
    if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
    for name in _RESET_HANDLERS:
        h = getattr(bpy.app.handlers, name)
        if _on_file_or_undo not in h:
            h.append(_on_file_or_undo)
    if not bpy.app.timers.is_registered(_redraw_timer):
        bpy.app.timers.register(_redraw_timer, first_interval=0.25, persistent=True)


def unregister():
    global _draw_handle
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
    for name in _RESET_HANDLERS:
        h = getattr(bpy.app.handlers, name)
        if _on_file_or_undo in h:
            h.remove(_on_file_or_undo)
    clear_poly_cache()
    if bpy.app.timers.is_registered(_redraw_timer):
        bpy.app.timers.unregister(_redraw_timer)
    if _draw_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, 'WINDOW')
        _draw_handle = None
    global _timeline_handle
    if _timeline_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_timeline_handle, 'WINDOW')
        _timeline_handle = None
    clear_texture_cache()
    _made.clear()
    _shaders.clear()
    _clear_timeline()
    _occl.clear()
    _anim_cache.clear()
    del bpy.types.Scene.em4_preview
    bpy.utils.unregister_class(EM4PreviewSettings)
