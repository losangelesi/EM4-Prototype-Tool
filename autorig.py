# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Auto Light Rig: finds the lamps of a vehicle model by itself and makes
every light of it in one go.

How a lamp is found
  - every face of the model gets the colour of its texture where it lies
    (sampled at its UV middle and half way to each corner; a face without a
    texture: its material colour)
  - red, amber, blue and white faces are lens candidates; colours that cover
    much of the model (paint, stripes) are not lenses, unless the face is a
    see-through surface (the v3o SRF 'transparency 2' of glass and lenses)
  - on a vehicle painted red, amber or blue a patch of that colour on the
    roof (red also in the grille) is still a lamp when it is a light bar
    piece or clearly another shade than the paint - brighter, more
    saturated or of another hue (a beacon on a fire engine) - or
    see-through; shades close to the paint are paint
  - touching candidate faces of one colour (by position: v3o models keep a
    vertex per face) make one lens; a long one on the roof is cut into lamps
    (a light bar), any other large one is paint and left out
  - where the lens sits on the model gives its job: white at the front = head
    light, red at the back = brake / tail light, amber at a corner or a mirror
    = blinker (left / right from its side), blue = emergency light, red /
    amber on the roof = emergency light of that colour, small amber / red on
    the flank = side marker

What is made
  every lamp as a light made from its own model faces (Recalculate, Keep
  Shape and Made From work on it as on a light made by hand), corona in the
  middle, the light type's preset, the lens colour; emergency lights get a
  flash pattern (left / right found by itself), head and emergency lights a
  radiation area from where their lens faces, left / right lamps become linked
  mirror pairs. Everything goes into the collection 'EM4 Auto Rig'; running it
  again replaces only the lights it made itself."""

import math

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Vector

from . import gamedata, preview
from .properties import OFFSET_CYCLE, PATTERN_ITEMS, SRC_ANGLE, SRC_FACES, alert_label

RIG_TAG = "em4_autorig"            # object property on the lights it made: the role
RIG_COLLECTION = "EM4 Auto Rig"

NONE, RED, AMBER, BLUE, WHITE, GREY = range(6)
CLASS_NAMES = {RED: "red", AMBER: "amber", BLUE: "blue", WHITE: "white", GREY: "light grey"}
LENS_CLASSES = (RED, AMBER, BLUE, WHITE, GREY)
PAINT_COLOUR = 0.08      # a lens colour covering more of the model is its paint
MAX_LENS_AREA = 260.0     # square game units: larger patches are paint (stock lenses 20 - 150)

_WHITE = (1.0, 0.97, 0.9)
_RED = (1.0, 0.0, 0.0)
_AMBER = (1.0, 0.55, 0.0)
_BLUE = (0.0, 0.25, 1.0)
# role: (light type, colour, corona texture, name)
ROLES = {
    'HEAD': ('3', _WHITE, "corona5_white.tga", "Head Light"),
    'TAIL': ('1', _RED, "corona3_red.tga", "Brake Light"),
    'BLINK': ('8', _AMBER, "corona3_yellow.tga", "Blinker"),
    'BLUE': ('2', _BLUE, "corona5_blue.tga", "Blue Light"),
    'RED_EMERG': ('2', _RED, "corona3_red.tga", "Red Light"),
    'AMBER_EMERG': ('2', _AMBER, "corona3_yellow.tga", "Amber Light"),
    'WHITE_EMERG': ('2', _WHITE, "corona5_white.tga", "White Flasher"),
    'MARKER': ('0', None, None, "Marker"),
    'REVERSE': ('0', _WHITE, "corona5_white.tga", "Reverse Light"),
}
ROLE_ORDER = ('HEAD', 'TAIL', 'BLINK', 'BLUE', 'RED_EMERG', 'AMBER_EMERG', 'WHITE_EMERG',
              'MARKER', 'REVERSE')
EMERGENCY = ('BLUE', 'RED_EMERG', 'AMBER_EMERG', 'WHITE_EMERG')
ROLE_LABELS = {'HEAD': "head lights", 'TAIL': "brake / tail", 'BLINK': "blinkers",
               'BLUE': "blue", 'RED_EMERG': "red emergency", 'AMBER_EMERG': "amber warning",
               'WHITE_EMERG': "white flashers", 'MARKER': "markers", 'REVERSE': "reverse"}


# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------

def hsv(rgb):
    """(h 0-1, s, v) arrays of an (n, 3) array of sRGB colours 0-1."""
    import numpy as np
    rgb = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    mx = rgb.max(1)
    mn = rgb.min(1)
    d = mx - mn
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    h = np.zeros(len(rgb))
    m = d > 1e-6
    rc = m & (mx == r)
    gc = m & ~rc & (mx == g)
    bc = m & ~rc & ~gc
    dd = np.maximum(d, 1e-9)
    h[rc] = ((g - b)[rc] / dd[rc]) % 6.0
    h[gc] = (b - r)[gc] / dd[gc] + 2.0
    h[bc] = (r - g)[bc] / dd[bc] + 4.0
    return h / 6.0, s, mx


def colour_classes(rgb):
    """NONE / RED / AMBER / BLUE / WHITE / GREY for each colour of an (n, 3)
    array. The game's own lens textures are small and dull (checked on the
    stock vehicles): head light glass is light grey (value 0.6 - 0.85), blue
    lenses dark navy (value down to 0.14), so the bands are wide and where
    the lens sits decides the rest."""
    import numpy as np
    h, s, v = hsv(rgb)
    out = np.zeros(len(h), dtype=np.int8)
    sat = s >= 0.45
    out[(s < 0.2) & (v >= 0.6)] = GREY
    out[(s < 0.18) & (v >= 0.82)] = WHITE
    out[sat & (v >= 0.33) & ((h < 0.045) | (h > 0.93))] = RED
    out[sat & (v >= 0.5) & (h >= 0.045) & (h < 0.17)] = AMBER
    out[(s >= 0.5) & (v >= 0.12) & (h >= 0.5) & (h < 0.75)] = BLUE
    return out


def _to_srgb(c):
    return tuple(max(0.0, min(1.0, x)) ** (1.0 / 2.2) for x in c[:3])


def material_info(mat):
    """(image or None, sRGB base colour, see-through) of a material."""
    if mat is None:
        return None, (0.8, 0.8, 0.8), False
    img = None
    base = _to_srgb(mat.diffuse_color)
    if mat.node_tree is not None:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is not None:
            inp = bsdf.inputs[0]
            base = _to_srgb(inp.default_value)
            if inp.is_linked and inp.links[0].from_node.type == 'TEX_IMAGE':
                img = inp.links[0].from_node.image
        if img is None:
            img = next((n.image for n in mat.node_tree.nodes
                        if n.type == 'TEX_IMAGE' and n.image is not None), None)
    semi = getattr(mat, "em4_transparency", None) == 'SEMI'
    if not semi:
        srf = mat.get("em4_srf")
        if isinstance(srf, str):
            try:
                import json
                f = json.loads(srf)
                semi = len(f) > 6 and str(f[6]).strip() == '2'
            except (ValueError, TypeError):
                pass
    return img, base, semi


class _Pixels:
    """Image pixels as a numpy array, loaded once per run."""

    def __init__(self):
        self.cache = {}

    def get(self, img):
        import numpy as np
        if img is None:
            return None
        key = img.as_pointer()
        if key not in self.cache:
            arr = None
            try:
                w, h = img.size
                if w > 0 and h > 0 and len(img.pixels) == w * h * img.channels:
                    a = np.empty(w * h * img.channels, dtype=np.float32)
                    img.pixels.foreach_get(a)
                    a = a.reshape(h, w, img.channels)
                    if img.channels >= 3:
                        arr = a[:, :, :3]
                    else:
                        arr = np.repeat(a[:, :, :1], 3, axis=2)
            except (RuntimeError, ValueError, TypeError):
                arr = None
            self.cache[key] = arr
        return self.cache[key]


def _loop_uvs(me):
    import numpy as np
    layer = me.uv_layers.active
    if layer is None:
        return None
    n = len(me.loops)
    a = np.empty(n * 2, dtype=np.float32)
    try:
        layer.uv.foreach_get("vector", a)
    except AttributeError:
        layer.data.foreach_get("uv", a)
    return a.reshape(n, 2)


def face_colours(ob, pixels):
    """((n, 3) sRGB colour of each face, (n,) see-through) of a mesh object."""
    import numpy as np
    me = ob.data
    nf = len(me.polygons)
    mats = [material_info(s.material) for s in ob.material_slots] or [material_info(None)]
    mi = np.zeros(nf, dtype=np.int32)
    me.polygons.foreach_get("material_index", mi)
    mi = np.clip(mi, 0, len(mats) - 1)
    rgb = np.array([m[1] for m in mats], dtype=np.float64)[mi]
    semi = np.array([m[2] for m in mats], dtype=bool)[mi]
    uv = _loop_uvs(me)
    if uv is None or nf == 0:
        return rgb, semi
    start = np.zeros(nf, dtype=np.int64)
    total = np.zeros(nf, dtype=np.int64)
    me.polygons.foreach_get("loop_start", start)
    me.polygons.foreach_get("loop_total", total)
    face_of_loop = np.repeat(np.arange(nf), total)
    cen = np.add.reduceat(uv.astype(np.float64), start, axis=0) / total[:, None]
    for k, (img, _base, _semi) in enumerate(mats):
        px = pixels.get(img)
        if px is None:
            continue
        faces = np.nonzero(mi == k)[0]
        if not len(faces):
            continue
        h, w = px.shape[:2]

        def look(uvs):
            x = np.clip((np.mod(uvs[:, 0], 1.0) * w).astype(np.int64), 0, w - 1)
            y = np.clip((np.mod(uvs[:, 1], 1.0) * h).astype(np.int64), 0, h - 1)
            return px[y, x].astype(np.float64)

        # the middle counts as much as all the corners together
        loops = np.nonzero(np.isin(face_of_loop, faces))[0]
        f = face_of_loop[loops]
        half = (uv[loops] + cen[f]) * 0.5
        acc = np.zeros((nf, 3))
        np.add.at(acc, f, look(half))
        rgb[faces] = (acc[faces] / total[faces, None] + look(cen[faces])) * 0.5
    return rgb, semi


# ---------------------------------------------------------------------------
# Lenses
# ---------------------------------------------------------------------------

class Lens:
    def __init__(self, ob, faces, cls, centre, lo, hi, area, rgb, semi, normal=None, bar=False):
        self.ob, self.faces, self.cls = ob, faces, cls
        self.centre, self.lo, self.hi, self.area = centre, lo, hi, area
        self.rgb, self.semi = rgb, semi
        self.normal = normal if normal is not None else Vector((0.0, 0.0, 0.0))
        self.bar = bar              # a lamp cut out of a light bar
        self.derived = False        # corona only, placed beside another lamp
        self.distinct = True        # clearly not the paint's shade (see _distinct)
        self.role = None
        self.side = 'C'
        self.light = None

    @property
    def extent(self):
        return max(self.hi[i] - self.lo[i] for i in range(3))


def _game(space, pts, k=None):
    """(n, 3) world points (or directions with k=1) -> game units."""
    import numpy as np
    k = space.k if k is None else k
    A_inv = np.array(space.A_inv)
    L = np.asarray(pts, dtype=np.float64) @ A_inv.T
    return np.stack((L[:, 1] * k, -L[:, 0] * k, L[:, 2] * k), 1)


def _islands(face_ids, face_keys):
    """Groups of faces that touch (share a vertex position)."""
    parent = {f: f for f in face_ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    first = {}
    for f in face_ids:
        for k in face_keys[f]:
            o = first.setdefault(k, f)
            if o != f:
                ra, rb = find(o), find(f)
                if ra != rb:
                    parent[ra] = rb
    groups = {}
    for f in face_ids:
        groups.setdefault(find(f), []).append(f)
    return list(groups.values())


class Detection:
    def __init__(self):
        self.lenses = []
        self.notes = []
        self.paint = 0          # candidate faces left out as paint
        self.large = 0          # large patches left out
        self.faces = 0
        self.share = {}         # part of the model's area each colour covers
        self.paint_colour = PAINT_COLOUR
        self.paint_hsv = []     # [(class, h, s, v)] of each paint colour


# how far a lamp's shade must be from the paint's (of its colour) to count
# as a lamp on a vehicle painted that colour: lamps glow brighter or are
# purer than the paint, or of another hue (one hue bin is 1/24)
DISTINCT_VALUE = 0.12
DISTINCT_SAT = 0.15
DISTINCT_HUE = 0.03


def _hue_gap(a, b):
    d = abs(a - b) % 1.0
    return min(d, 1.0 - d)


def _distinct(det, cls, rgb, semi):
    """A lens of class cls and colour rgb is not one of the paint's shades."""
    if semi:
        return True
    import numpy as np
    h, s, v = (float(x[0]) for x in hsv(np.array([rgb])))
    for pc, ph, ps, pv in det.paint_hsv:
        if pc != cls:
            continue
        if not (v - pv >= DISTINCT_VALUE or s - ps >= DISTINCT_SAT
                or _hue_gap(h, ph) >= DISTINCT_HUE):
            return False
    return True


def detect(context, space, objects, frame, max_lens=45.0, paint_share=0.06, min_area=1.0,
           bar_piece=30.0):
    """Find the lenses on the model objects. Returns a Detection."""
    import numpy as np
    det = Detection()
    # a higher Paint Share lets red / amber lamps through on a red / amber vehicle
    det.paint_colour = max(PAINT_COLOUR, paint_share * 4.0 / 3.0)
    pixels = _Pixels()
    per = []
    total_area = 0.0
    for ob in objects:
        me = ob.data
        nf = len(me.polygons)
        if nf == 0:
            continue
        det.faces += nf
        rgb, semi = face_colours(ob, pixels)
        cls = colour_classes(rgb)
        mw = np.array(ob.matrix_world)
        nv = len(me.vertices)
        co = np.empty(nv * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(nv, 3) @ mw[:3, :3].T + mw[:3, 3]
        gv = _game(space, co)
        cen = np.empty(nf * 3)
        me.polygons.foreach_get("center", cen)
        gc = _game(space, cen.reshape(nf, 3) @ mw[:3, :3].T + mw[:3, 3])
        area = np.empty(nf)
        me.polygons.foreach_get("area", area)
        nrm = np.empty(nf * 3)
        me.polygons.foreach_get("normal", nrm)
        nrm = _game(space, nrm.reshape(nf, 3) @ np.linalg.inv(mw[:3, :3]), 1.0)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]
        scale = abs(np.linalg.det(mw[:3, :3])) ** (1.0 / 3.0) * space.k
        area = area * scale * scale
        total_area += float(area.sum())
        per.append((ob, rgb, semi, cls, gv, gc, area, nrm))

    # paint: a colour (fine bins of hue / saturation / value) that covers much
    # of the model is not a lens
    bins = {}
    keyed = []
    for ob, rgb, semi, cls, gv, gc, area, _n in per:
        h, s, v = hsv(rgb)
        key = (np.floor(h * 24).astype(np.int64) * 16 + np.floor(np.minimum(s, 0.999) * 4)
               .astype(np.int64) * 4 + np.floor(np.minimum(v, 0.999) * 4).astype(np.int64))
        keyed.append(key)
        for c in LENS_CLASSES:
            m = cls == c
            if m.any():
                ks = key[m]
                ar = area[m]
                u, inv = np.unique(ks, return_inverse=True)
                sums = np.bincount(inv, weights=ar)
                for k, a in zip(u.tolist(), sums.tolist()):
                    bins[k] = bins.get(k, 0.0) + a
    paint = {k for k, a in bins.items() if total_area > 0 and a > paint_share * total_area}
    # the paint's own colours (area-weighted mean of each paint bin; hue as an
    # angle, red sits at both ends)
    acc = {}
    for (_ob, rgb, _semi, cls, _gv, _gc, area, _n), key in zip(per, keyed):
        if not paint:
            break
        m = np.isin(key, list(paint)) & (cls != NONE)
        if not m.any():
            continue
        h, s, v = hsv(rgb[m])
        for k, c, hh, ss, vv, a in zip(key[m].tolist(), cls[m].tolist(), h.tolist(), s.tolist(),
                                       v.tolist(), area[m].tolist()):
            e = acc.setdefault(k, [0.0, 0.0, 0.0, 0.0, 0.0, {}])
            e[0] += a * math.cos(2 * math.pi * hh)
            e[1] += a * math.sin(2 * math.pi * hh)
            e[2] += a * ss
            e[3] += a * vv
            e[4] += a
            e[5][c] = e[5].get(c, 0.0) + a
    for k, (cx, cy, ss, vv, a, by_cls) in acc.items():
        if a > 0.0:
            c = max(by_cls, key=by_cls.get)
            det.paint_hsv.append((c, (math.atan2(cy, cx) / (2 * math.pi)) % 1.0, ss / a, vv / a))
    for _ob, _rgb, _semi, cls, _gv, _gc, area, _n in per:
        for c in LENS_CLASSES:
            det.share[c] = det.share.get(c, 0.0) + float(area[cls == c].sum())
    for c in det.share:
        det.share[c] /= max(total_area, 1e-9)

    for (ob, rgb, semi, cls, gv, gc, area, nrm), key in zip(per, keyed):
        me = ob.data
        nv = len(gv)
        # vertex position keys (0.05 game units), so faces of a v3o model
        # that only share positions still touch
        q = np.round(gv * 20.0).astype(np.int64)
        _u, vkey = np.unique(q, axis=0, return_inverse=True)
        vkey = vkey.reshape(-1)
        cand = cls != NONE
        # grey / white faces count only where a white lamp can be: the front
        # or back skin facing along the vehicle (head / reverse lamps) or the
        # roof - else the trim around a head lamp joins it into one big patch
        c, hh = frame.centre, frame.half
        rx = (gc[:, 0] - c.x) / hh.x
        rz = (gc[:, 2] - (c.z - hh.z)) / max(2.0 * hh.z, 1e-6)
        white_ok = ((np.abs(rx) > 0.8) & (np.abs(nrm[:, 0]) > 0.5) & (rz < 0.6)) | (rz > 0.8)
        cand &= ~(((cls == GREY) & ~(white_ok & (rx > 0.0) & (rz < 0.6)))
                  | ((cls == WHITE) & ~white_ok))
        is_paint = np.isin(key, list(paint)) & ~semi if paint else np.zeros(len(cls), bool)
        det.paint += int((cand & is_paint).sum())
        cand &= ~is_paint
        ids = np.nonzero(cand)[0]
        if not len(ids):
            continue
        face_keys = {}
        polys = me.polygons
        for f in ids.tolist():
            face_keys[f] = [int(vkey[v]) for v in polys[f].vertices]
        for c in LENS_CLASSES:
            fc = [f for f in ids.tolist() if cls[f] == c]
            if not fc:
                continue
            for group in _islands(fc, face_keys):
                pieces = _cut_bar(group, gc, gv, polys, frame, c, max_lens, bar_piece, det)
                for piece in pieces:
                    a = float(area[piece].sum())
                    if a < min_area:
                        continue
                    vs = np.array([v for f in piece for v in polys[f].vertices])
                    lo = gv[vs].min(0)
                    hi = gv[vs].max(0)
                    w = area[piece] / max(a, 1e-9)
                    centre = Vector((gc[piece] * w[:, None]).sum(0).tolist())
                    col = tuple((rgb[piece] * w[:, None]).sum(0).tolist())
                    n = Vector((nrm[piece] * area[piece][:, None]).sum(0).tolist())
                    n = n.normalized() if n.length > 1e-9 else n
                    lens = Lens(ob, sorted(piece), c, centre, Vector(lo.tolist()),
                                Vector(hi.tolist()), a, col, bool(semi[piece].any()),
                                n, len(pieces) > 1)
                    lens.distinct = _distinct(det, c, col, lens.semi)
                    det.lenses.append(lens)
    return det


def _rel(frame, g):
    """(front / back -1..1, left / right -1..1, height 0 bottom..1 top)."""
    c, h = frame.centre, frame.half
    bottom = c.z - h.z
    return ((g.x - c.x) / h.x, (g.y - c.y) / h.y, (g.z - bottom) / max(2.0 * h.z, 1e-6))


def _cut_bar(group, gc, gv, polys, frame, cls, max_lens, piece_len, det):
    """A patch larger than max_lens: on the roof in an emergency colour it is
    a light bar, cut into lamps of about piece_len along its length; elsewhere
    it is paint (stripes, signs) and left out."""
    import numpy as np
    vs = np.array([v for f in group for v in polys[f].vertices])
    lo = gv[vs].min(0)
    hi = gv[vs].max(0)
    ext = hi - lo
    if float(ext.max()) <= max_lens:
        return [group]
    mid = Vector(((lo + hi) * 0.5).tolist())
    _rx, _ry, rz = _rel(frame, mid)
    small_side = sorted(ext.tolist())[1]
    if cls in (WHITE, GREY) or rz < 0.75 or small_side > max_lens:
        det.large += 1
        return []
    axis = int(np.argmax(ext))
    n = max(2, int(math.ceil(float(ext[axis]) / piece_len)))
    edges = np.linspace(lo[axis], hi[axis], n + 1)
    out = [[] for _ in range(n)]
    for f in group:
        i = int(np.searchsorted(edges, gc[f][axis], side='right')) - 1
        out[min(max(i, 0), n - 1)].append(f)
    return [p for p in out if p]


def assign_roles(det, frame, centre_tol=4.0, beside_blinkers=True):
    """Give every lens its job from its colour, where it sits and which way
    it faces (checked against the stock vehicles: lenses sit on the outer
    skin, head and tail lamps face along the vehicle, stripes and panels
    face sideways and are much larger)."""
    for lens in det.lenses:
        rx, ry, rz = _rel(frame, lens.centre)
        f = lens.normal
        along = abs(f.x) > 0.5                 # faces front / back (either way round)
        side = abs(f.y) > 0.6
        small = lens.bar or lens.area <= MAX_LENS_AREA
        roof = rz > 0.8
        front = rx > 0.82
        rear = rx < -0.82
        mirror = abs(ry) > 0.8 and -0.3 < rx < 0.75 and 0.35 < rz < 0.8 and lens.area < 40.0
        c = lens.cls
        role = None
        if not small:
            role = None
        elif c == BLUE:
            # on the roof, or low in the grille / bumper (higher up at the
            # front is the windscreen). On a vehicle painted blue a roof
            # patch is a lamp only as for red / amber: a light bar piece, or
            # a small patch clearly not the paint's shade. Over the 207
            # stock vehicles this drops 14 roof patches of blue paint and
            # no stock lamp; checking the grille / bumper too would lose 6.
            roof_ok = lens.bar or det.share.get(BLUE, 0.0) < det.paint_colour or \
                (lens.distinct and lens.extent <= 30.0)
            if (roof and roof_ok) or ((front or rear) and along and rz < 0.55):
                role = 'BLUE'
        elif c == RED:
            # a red vehicle's roof is paint, not lamps - unless a light bar or a
            # patch clearly brighter / purer than the paint (a beacon)
            emerg_ok = lens.bar or det.share.get(RED, 0.0) < det.paint_colour or                 (lens.distinct and lens.extent <= 30.0)
            if rear and along and not roof:
                role = 'TAIL'
            elif emerg_ok and ((roof and lens.area <= 120.0) or (
                    front and along and 0.2 < rz < 0.55 and abs(ry) < 0.6 and lens.area < 60.0)):
                role = 'RED_EMERG'
            elif side and lens.area < 40.0 and 0.15 < rz < 0.7:
                role = 'MARKER'
        elif c == AMBER:
            if roof:
                if (lens.bar or det.share.get(AMBER, 0.0) < det.paint_colour or
                        (lens.distinct and lens.extent <= 30.0)) and lens.area <= 120.0:
                    role = 'AMBER_EMERG'
            elif ((front or rear) and abs(ry) > 0.35) or mirror:
                role = 'BLINK'
            elif side and lens.area < 40.0 and 0.15 < rz < 0.7:
                role = 'MARKER'
        elif c in (WHITE, GREY):
            if front and along and rz < 0.6 and abs(ry) > 0.2 and 4.0 <= lens.area <= 200.0:
                role = 'HEAD'
            elif c == WHITE and rear and along and rz < 0.6 and lens.area <= 120.0:
                role = 'REVERSE'
            elif c == WHITE and roof and lens.area <= 120.0:
                role = 'WHITE_EMERG'
        lens.role = role
        dy = lens.centre.y - frame.centre.y
        lens.side = 'L' if dy > centre_tol else 'R' if dy < -centre_tol else 'C'
    _keep_outer(det, frame)
    if beside_blinkers:
        _beside_blinkers(det, frame)


def _keep_outer(det, frame):
    """Per side only the head lamps nearest the front / tail lamps nearest the
    back count (a grey part behind the real lamp is not a second lamp)."""
    for role, sign in (('HEAD', 1.0), ('TAIL', -1.0)):
        for side in ('L', 'R', 'C'):
            ls = [l for l in det.lenses if l.role == role and l.side == side]
            if len(ls) < 2:
                continue
            best = max(sign * l.centre.x for l in ls)
            for l in ls:
                if best - sign * l.centre.x > 12.0:
                    l.role = None


def _beside_blinkers(det, frame):
    """Blinkers the model has no amber lens for: the stock vehicles keep
    them in the head / tail lamp (a corona at its outer edge, 5 - 10 units
    out). One per corner that has a head or tail lamp and no blinker."""
    have = set()
    for l in det.lenses:
        if l.role == 'BLINK':
            have.add((l.side, l.centre.x > frame.centre.x))
    for role in ('HEAD', 'TAIL'):
        front = role == 'HEAD'
        for side in ('L', 'R'):
            if (side, front) in have:
                continue
            lamps = [l for l in det.lenses if l.role == role and l.side == side]
            if not lamps:
                continue
            base = max(lamps, key=lambda l: abs(l.centre.y - frame.centre.y))
            y = base.hi.y - 3.0 if side == 'L' else base.lo.y + 3.0
            c = Vector((base.centre.x, y, base.centre.z))
            b = Lens(base.ob, [], AMBER, c, c.copy(), c.copy(), 0.0, (1.0, 0.55, 0.0), False,
                     base.normal.copy())
            b.derived = True
            b.role = 'BLINK'
            b.side = side
            det.lenses.append(b)
            have.add((side, front))


def summary(det, roles):
    counts = {}
    for lens in det.lenses:
        if lens.role in roles:
            counts[lens.role] = counts.get(lens.role, 0) + 1
    return [(r, counts[r]) for r in ROLE_ORDER if counts.get(r)]


# ---------------------------------------------------------------------------
# Building the lights
# ---------------------------------------------------------------------------

def _rig_collection(context):
    col = bpy.data.collections.get(RIG_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(RIG_COLLECTION)
    if col.name not in context.scene.collection.children and not any(
            col.name in c.children for c in bpy.data.collections):
        context.scene.collection.children.link(col)
    return col


def remove_rig(context):
    """Remove the lights an earlier Auto Light Rig made (only those)."""
    n = 0
    for ob in [o for o in context.scene.objects if o.get(RIG_TAG)]:
        me = ob.data if ob.type == 'MESH' else None
        bpy.data.objects.remove(ob)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
        n += 1
    return n


def _lens_mesh(lens, name, merge_angle):
    """A mesh of the lens faces, in world units around the lens middle."""
    import bmesh
    ob = lens.ob
    me_src = ob.data
    mw = ob.matrix_world
    bm = bmesh.new()
    index = {}
    for f in lens.faces:
        p = me_src.polygons[f]
        vs = []
        for v in p.vertices:
            w = mw @ me_src.vertices[v].co
            key = (round(w.x, 5), round(w.y, 5), round(w.z, 5))
            bv = index.get(key)
            if bv is None:
                bv = index[key] = bm.verts.new(w)
            vs.append(bv)
        if len(set(vs)) >= 3:
            try:
                bm.faces.new(vs)
            except ValueError:
                pass            # a face twice (two-sided lens): keep one
    if mw.determinant() < 0.0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    if merge_angle > 0.0 and bm.faces:
        bmesh.ops.dissolve_limit(bm, angle_limit=merge_angle, use_dissolve_boundaries=False,
                                 verts=list(bm.verts), edges=list(bm.edges), delimit=set())
    centre = Vector()
    for v in bm.verts:
        centre += v.co
    centre /= max(len(bm.verts), 1)
    for v in bm.verts:
        v.co -= centre
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return me, centre


def build(context, det, space, frame, roles, pattern='WIGWAG', radiation=True, pairs=True,
          merge_angle=math.radians(5.0)):
    """Make the lights of the lenses whose role is in roles. Returns the lights."""
    from .features import (_mark_pattern, apply_pattern, radiation_shape)
    from .operators import _store_radiation, apply_preset
    from .shapes import place_corona, remember_shape
    col = _rig_collection(context)
    lenses = [l for l in det.lenses if l.role in roles]
    # name order: front to back, left to right
    lenses.sort(key=lambda l: (ROLE_ORDER.index(l.role), -l.centre.x, -l.centre.y))
    count = {}
    made = []
    for lens in lenses:
        ltype, colour, corona_tex, label = ROLES[lens.role]
        if lens.role == 'BLINK':
            ltype = '8' if lens.side != 'R' else '9'
        count[lens.role] = count.get(lens.role, 0) + 1
        name = "%s %s%02d" % (label, lens.side, count[lens.role])
        if lens.derived:
            # corona only, at the edge of the lamp it shares (stock blinkers)
            ob = bpy.data.objects.new(name, None)
            ob.empty_display_type = 'SPHERE'
            ob.empty_display_size = max(space.length_to_blender(6.0), 0.02)
            ob.location = space.to_blender(lens.centre)
        else:
            me, centre = _lens_mesh(lens, name, merge_angle)
            if not me.polygons:
                bpy.data.meshes.remove(me)
                continue
            ob = bpy.data.objects.new(name, me)
            ob.location = centre
        col.objects.link(ob)
        ls = ob.light_settings
        ls.lighttype = ltype
        ls.enable = True
        apply_preset(ls)
        if colour is None:          # marker: the lens's own colour
            colour = _RED if lens.cls == RED else _AMBER
            corona_tex = "corona3_red.tga" if lens.cls == RED else "corona3_yellow.tga"
            ls.lightvis = '1'
            ls.showcorona = True
            from .shapes import auto_corona_size
            ls.corona = auto_corona_size(ob, space, 'MARKER')
            ls.radiate = False
            ls.flashfreq = 0.0
        ls.lightcolor = colour
        ls.polygoncolor = colour
        ls.coronatex_name = corona_tex
        if lens.role == 'REVERSE':
            ls.radiate = False
            ls.lightvis = '1'
        ob[RIG_TAG] = lens.role
        if lens.derived:
            ls.showpoly = False
        else:
            ls.poly_source = lens.ob
            ob[SRC_FACES] = list(lens.faces)
            ob[SRC_ANGLE] = float(merge_angle)
            context.view_layer.update()
            place_corona(ob, space, frame)
            remember_shape(ob)
        lens.light = ob
        made.append(ob)

    # emergency lights: one flash pattern over all of them
    emerg = [[l.light] for l in lenses if l.light is not None and l.role in EMERGENCY]
    if emerg and pattern != 'NONE':
        apply_pattern(emerg, space, pattern, 'AUTO')
        _mark_pattern(emerg, pattern, 'AUTO')

    if radiation:
        from .features import ModelSurface
        surface = ModelSurface(context, clear=True)
        for lens in lenses:
            ob = lens.light
            if ob is None:
                continue
            ls = ob.light_settings
            if lens.role == 'HEAD':
                preset = 'HEAD_HALOGEN'
            elif lens.role in EMERGENCY:
                preset = 'AUTO'
            else:
                continue
            pts, _desc, lm = radiation_shape(space, ob, frame, preset=preset, surface=surface)
            _store_radiation(ob, ls, pts)
            ls.lightmap_name = lm
            ls.radiate = True
    else:
        for ob in made:
            if ob.light_settings.lighttype in ('2', '3'):
                ob.light_settings.radiate = False

    n_pairs = 0
    if pairs:
        n_pairs = _pair_up(lenses, space, frame)
    preview.clear_poly_cache()
    preview._tag_redraw()
    return made, n_pairs


def _pair_up(lenses, space, frame, tol=8.0):
    """Left / right lamps of the same job at mirrored spots become linked
    mirror pairs (editing one changes the other)."""
    from .features import link_pair
    cy = frame.centre.y if abs(frame.centre.y) > 3.0 else 0.0
    centre = space.to_blender(Vector((frame.centre.x, cy, frame.centre.z)))
    left = [l for l in lenses if l.light is not None and l.side == 'L']
    right = [l for l in lenses if l.light is not None and l.side == 'R']
    used = set()
    n = 0
    for a in left:
        want = Vector((a.centre.x, 2.0 * cy - a.centre.y, a.centre.z))
        best, dist = None, max(tol, 0.25 * a.extent)
        for b in right:
            if id(b) in used or b.role != a.role:
                continue
            d = (b.centre - want).length
            if d < dist:
                best, dist = b, d
        if best is None:
            continue
        used.add(id(best))
        off = (best.light.light_settings.flashoffs - a.light.light_settings.flashoffs) \
            % OFFSET_CYCLE
        link_pair(a.light, best.light, [1], centre, off)
        n += 1
    return n


# ---------------------------------------------------------------------------
# Operator
# ---------------------------------------------------------------------------

_last = {}


class EM4_OT_auto_rig(bpy.types.Operator):
    """Find the lamps of the vehicle model by themselves (lens colours of the texture and where they sit) and make all its lights: head lights, brake lights, blinkers, emergency lights with a flash pattern, markers - with radiation and mirror pairs"""
    bl_idname = "em4.auto_rig"
    bl_label = "Auto Light Rig"
    bl_options = {'REGISTER', 'UNDO'}

    scope: EnumProperty(name="Model", default='VISIBLE', items=[
        ('VISIBLE', "All Visible Meshes", "Every visible mesh that is not a light"),
        ('SELECTED', "Selected Meshes", "Only the selected meshes")])
    use_head: BoolProperty(name="Head Lights", default=True)
    use_tail: BoolProperty(name="Brake / Tail", default=True)
    use_blink: BoolProperty(name="Blinkers", default=True)
    use_emergency: BoolProperty(name="Emergency", default=True,
                                description="Blue, red and amber lamps on the roof / grille")
    use_white_flash: BoolProperty(name="White Flashers", default=False,
                                  description="White lenses on the roof as flashing lights")
    use_marker: BoolProperty(name="Side Markers", default=True)
    use_reverse: BoolProperty(name="Reverse Lights", default=False,
                              description="White lenses at the back (steady, at night)")
    pattern: EnumProperty(name="Flash Pattern", items=PATTERN_ITEMS + [
        ('NONE', "Preset Timing", "Keep the Blue Light preset's timing")], default='WIGWAG')
    radiation: BoolProperty(name="Radiation", default=True,
                            description="Head and emergency lights light the ground the way "
                                        "their lens faces")
    pairs: BoolProperty(name="Mirror Pairs", default=True,
                        description="Left / right lamps become linked mirror pairs")
    replace: BoolProperty(name="Replace Last Rig", default=True,
                          description="Remove the lights an earlier Auto Light Rig made first "
                                      "(lights made any other way are never touched)")
    max_lens: FloatProperty(name="Max Lens Size", default=45.0, min=5.0, max=400.0,
                            description="Larger patches of one colour are paint (game units); "
                                        "on the roof they are cut into light bar lamps")
    paint_share: FloatProperty(name="Paint Share", default=0.06, min=0.005, max=0.5,
                               subtype='FACTOR',
                               description="A colour covering more of the model than this is "
                                           "paint, not a lens (see-through lenses always count). "
                                           "Raise it for red lamps on a red vehicle")
    merge_angle: FloatProperty(name="Merge Faces", default=math.radians(5.0), min=0.0,
                               max=math.radians(45.0), subtype='ANGLE',
                               description="Join the lens's faces lying flatter than this into "
                                           "bigger polygons")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def _roles(self):
        r = set()
        if self.use_head:
            r.add('HEAD')
        if self.use_tail:
            r.add('TAIL')
        if self.use_blink:
            r.add('BLINK')
        if self.use_emergency:
            r.update(('BLUE', 'RED_EMERG', 'AMBER_EMERG'))
        if self.use_white_flash:
            r.add('WHITE_EMERG')
        if self.use_marker:
            r.add('MARKER')
        if self.use_reverse:
            r.add('REVERSE')
        return r

    def _detect(self, context):
        from .features import ModelFrame
        from .prototype import model_objects
        space = gamedata.GameSpace.from_scene(context.scene)
        obs = [o for o in model_objects(context, self.scope == 'SELECTED') if not o.get(RIG_TAG)]
        frame = ModelFrame.from_scene(context, space)
        det = detect(context, space, obs, frame, self.max_lens, self.paint_share)
        assign_roles(det, frame)
        return det, space, frame, obs

    def invoke(self, context, event):
        det, _space, _frame, obs = self._detect(context)
        _last["found"] = summary(det, set(ROLES))
        _last["meshes"] = len(obs)
        _last["faces"] = det.faces
        _last["paint"] = det.paint
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "scope")
        found = _last.get("found") or []
        box = layout.box()
        col = box.column(align=True)
        if found:
            col.label(text="Found on %d meshes (%d faces):" % (_last.get("meshes", 0),
                                                              _last.get("faces", 0)),
                      icon='VIEWZOOM')
            col.label(text=", ".join("%d %s" % (n, ROLE_LABELS[r]) for r, n in found[:5]))
            if len(found) > 5:
                col.label(text=", ".join("%d %s" % (n, ROLE_LABELS[r]) for r, n in found[5:]))
        else:
            alert_label(col, "No lamp lenses found on the model")
        col = layout.column(heading="Make")
        col.prop(self, "use_head")
        col.prop(self, "use_tail")
        col.prop(self, "use_blink")
        col.prop(self, "use_emergency")
        col.prop(self, "use_white_flash")
        col.prop(self, "use_marker")
        col.prop(self, "use_reverse")
        layout.prop(self, "pattern")
        layout.prop(self, "radiation")
        layout.prop(self, "pairs")
        layout.prop(self, "replace")
        hdr, body = layout.panel("em4_autorig_detect", default_closed=True)
        hdr.label(text="Detection")
        if body is not None:
            body.prop(self, "max_lens")
            body.prop(self, "paint_share")
            body.prop(self, "merge_angle")

    def execute(self, context):
        removed = remove_rig(context) if self.replace else 0
        det, space, frame, obs = self._detect(context)
        if not obs:
            self.report({'ERROR'}, "No model mesh found (visible meshes that are not lights)")
            return {'CANCELLED'}
        roles = self._roles()
        made, n_pairs = build(context, det, space, frame, roles, self.pattern, self.radiation,
                              self.pairs, self.merge_angle)
        if not made:
            self.report({'WARNING'}, "No lamp lenses found - try a larger Paint Share or select "
                                     "the model meshes")
            return {'CANCELLED'}
        for o in list(context.selected_objects):
            o.select_set(False)
        for o in made:
            o.select_set(True)
        context.view_layer.objects.active = made[0]
        parts = ["%d %s" % (n, ROLE_LABELS[r]) for r, n in summary(det, roles)]
        msg = "Auto Light Rig: %d lights (%s)" % (len(made), ", ".join(parts))
        if n_pairs:
            msg += ", %d mirror pairs" % n_pairs
        if removed:
            msg += "; %d lights of the last rig replaced" % removed
        self.report({'INFO'}, msg)
        return {'FINISHED'}


classes = (EM4_OT_auto_rig,)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
