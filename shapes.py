# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Light polygon geometry:
#  * finding the model faces that lie behind (or on) a light's polygons, the
#    nearest layer of a similar shape (Recalculate Polygons)
#  * replacing a lamp's faces by a simpler shape that covers them (a quad or
#    one convex outline) so fewer game polygons are used
#  * putting the corona in the middle of the polygons, optionally a little
#    inside the model

import math

import bpy
from mathutils import Matrix, Vector

from .polygons import FACE_COLOR_ATTR, area, newell


# ---------------------------------------------------------------------------
# Matching a light to the model faces behind it
# ---------------------------------------------------------------------------

def _world_mesh(ob):
    mw = ob.matrix_world
    co = [mw @ v.co for v in ob.data.vertices]
    return co, [list(p.vertices) for p in ob.data.polygons]


def _face_centres(ob, me=None):
    """World centres and unit normals of every face of ob (numpy arrays)."""
    import numpy as np
    me = me or ob.data
    n = len(me.polygons)
    c = np.empty(n * 3)
    me.polygons.foreach_get("center", c)
    nr = np.empty(n * 3)
    me.polygons.foreach_get("normal", nr)
    mw = np.array(ob.matrix_world)
    c = c.reshape(n, 3) @ mw[:3, :3].T + mw[:3, 3]
    nm = np.array(ob.matrix_world.to_3x3().inverted_safe().transposed())
    nr = nr.reshape(n, 3) @ nm.T
    ln = np.linalg.norm(nr, axis=1)
    ln[ln < 1e-12] = 1.0
    return c, nr / ln[:, None]


def _light_frame(co, faces):
    """(total area, unit normal or None) of a light's polygons."""
    total, s = 0.0, Vector()
    for f in faces:
        pts = [co[i] for i in f]
        total += area(pts)
        s += newell(pts)
    return total, (s.normalized() if s.length > 1e-12 else None)


def model_mesh(ob, depsgraph=None):
    """The model as it is shown: (mesh, temporary). With modifiers (a Mirror
    modifier makes the other side of the vehicle only here) a temporary
    mesh of the evaluated object - remove it with free_model_mesh; else the
    object's own mesh."""
    if ob.type != 'MESH':
        return None, False
    if not any(m.show_viewport for m in ob.modifiers):
        return ob.data, False
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    try:
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=False,
                                             depsgraph=dg)
    except (RuntimeError, TypeError):
        return ob.data, False
    return me, True


def free_model_mesh(me, temporary):
    if temporary and me is not None and me.users == 0:
        bpy.data.meshes.remove(me)


_DEBUG = None       # a dict: _match_behind notes what it found (tests)
EDGE_ON = 0.25      # a light face turned more than ~75 degrees from its facing looks for nothing
FIT_MIN = 0.6       # model faces less than this part under the light are never taken
FIT_FULL = 0.8      # ... and count fully only from this part on
SUB_SLACK = 0.02    # leaving out faces mostly outside the light may cost this much likeness


def _light_normal(light):
    """The way a light's polygons face in the world (area-weighted face
    normals; right also for a light mirrored with a negative scale, whose
    corners run the other way round in the world). None when they cancel out."""
    nm = light.matrix_world.to_3x3().inverted_safe().transposed()
    s = Vector()
    for p in light.data.polygons:
        n = nm @ p.normal
        if n.length > 1e-12:
            s += n.normalized() * p.area
    return s.normalized() if s.length > 1e-12 else None


def match_behind(light, src, space, on_tol=3.0, depth=10.0, layer_gap=0.75, min_similar=0.55,
                 mesh=None):
    """See _match_behind. When nothing of a similar shape lies behind the
    light, the other side is tried too (a light whose polygons face into
    the model, e.g. after flipping or mirroring)."""
    faces, info = _match_behind(light, src, space, on_tol, depth, layer_gap, min_similar, mesh)
    if faces and info is not None and info['similar'] >= min_similar:
        return faces, info
    f2, i2 = _match_behind(light, src, space, on_tol, depth, layer_gap, min_similar, mesh,
                           flip=True)
    if i2 is not None and f2 and (info is None or not faces or i2['similar'] > info['similar']):
        i2['flipped'] = True
        return f2, i2
    return faces, info


def _match_behind(light, src, space, on_tol=3.0, depth=10.0, layer_gap=0.75, min_similar=0.55,
                  mesh=None, flip=False):
    """The faces of src (mesh: the mesh to use, e.g. with its modifiers
    applied; default its own) under the light's polygons, found two ways:
    each model face whose middle lies over the light's outline (seen along
    the face's own normal), and each model face that rays from points of the
    light (face middles, part way to the corners) meet going back into the
    model. Facing the same way, from on_tol in front of the light to depth
    behind it (game units). The faces found are split into layers by how far
    behind the light they are (a lens, the reflector behind it, the body
    behind that ...); the nearest layer of about the light's shape and size
    is taken. Sizes are compared as seen from the way the light faces (its
    own faces too: the sides of a curved lens count less, faces seen
    edge-on not at all). A layer whose faces reach well past the light's
    outline - less than FIT_MIN of them under it, like a whole body panel
    behind a small lamp - is never taken: the light would grow across the
    model. Returns (faces, info) - info: {'depth', 'similar', 'layers',
    'fit'} or None; faces [] with info when nothing fits."""
    from mathutils.bvhtree import BVHTree
    import numpy as np
    me = mesh or (src.data if src.type == 'MESH' else None)
    if light.type != 'MESH' or me is None or not light.data.polygons or not me.polygons:
        return [], None
    lco, lfaces = _world_mesh(light)
    bvh = BVHTree.FromPolygons(lco, lfaces)
    l_area, l_n = _light_frame(lco, lfaces)
    if l_area <= 0.0:
        return [], None
    l_n = _light_normal(light) or l_n
    if flip and l_n is not None:
        l_n = -l_n
    k = space.k
    tol_b, depth_b, gap_b = on_tol / k, depth / k, layer_gap / k
    lo = np.min(np.array([tuple(p) for p in lco]), axis=0) - depth_b - tol_b
    hi = np.max(np.array([tuple(p) for p in lco]), axis=0) + depth_b + tol_b
    cs, ns = _face_centres(src, me)
    near = np.nonzero(np.all((cs >= lo) & (cs <= hi), axis=1))[0]
    if not len(near):
        return [], None
    sw = src.matrix_world
    sco = me.vertices
    polys = me.polygons

    # sample points on the light: face middles and points part way to the
    # corners. Each face counts with its area seen from the way the light
    # faces - the measure the model faces get below - so the sides of a lens
    # shell or a curved light do not make it look bigger than it is, and a
    # face seen edge-on looks for nothing behind it
    samples = []
    l_seen = 0.0
    for f in lfaces:
        pts = [lco[v] for v in f]
        m = sum(pts, Vector()) / len(pts)
        nf = newell(pts)
        if nf.length < 1e-12:
            continue
        nf.normalize()
        if l_n is not None and nf.dot(l_n) < 0.0:
            nf = -nf
        seen = area(pts) * (abs(nf.dot(l_n)) if l_n is not None else 1.0)
        l_seen += seen
        if l_n is not None and nf.dot(l_n) < EDGE_ON:
            continue
        # spread over the face, each point standing for an equal part of
        # its area (a big face counts more than a small one)
        mids = [(p + q) / 2.0 for p, q in zip(pts, pts[1:] + pts[:1])]
        qs = [m] + [m.lerp(p, t) for p in pts for t in (0.35, 0.7)] + \
             [m.lerp(q, t) for q in mids for t in (0.5, 0.85)]
        w = seen / len(qs)
        samples += [(q, nf, w) for q in qs]
    if l_seen > 0.0:
        l_area = l_seen

    found = {}                                      # face -> (signed depth, light normal)
    for i in near.tolist():
        c = Vector(cs[i].tolist())
        n = Vector(ns[i].tolist())
        best = None
        for d in (n, -n):
            loc, nor, _j, _dist = bvh.ray_cast(c - d * tol_b, d, depth_b + tol_b)
            if loc is None or abs(nor.dot(n)) < 0.7:
                continue
            ln = nor if (l_n is None or nor.dot(l_n) >= 0.0) else -nor
            signed = (c - loc).dot(ln)          # + in front of the light, - behind it
            if signed > tol_b or signed < -depth_b:
                continue
            if best is None or abs(signed) < abs(best[0]):
                best = (signed, ln)
        if best is not None:
            found[i] = best

    # the other way round: from the light back into the model (finds faces
    # whose middle is just off the light's outline, e.g. on a mirrored side
    # that is not exactly symmetric)
    nverts, ntris, back = [], [], []
    for i in near.tolist():
        vs = polys[i].vertices
        base = len(nverts)
        nverts += [sw @ sco[v].co for v in vs]
        ntris.append(list(range(base, base + len(vs))))
        back.append(i)
    nb = BVHTree.FromPolygons(nverts, ntris)
    for m, nf, _w in samples:
        for start, d, reach in ((m + nf * tol_b, -nf, depth_b + tol_b),):
            loc, nor, j, _dist = nb.ray_cast(start, d, reach)
            if loc is None or abs(nor.dot(nf)) < 0.5:
                continue
            i = back[j]
            signed = (loc - m).dot(nf)
            if i not in found or abs(signed) < abs(found[i][0]):
                found[i] = (signed, nf)

    if not found:
        return [], None
    reach = depth_b + 2.0 * tol_b

    def inside(pts, ln):
        """Part of a face (points spread over it) that lies over the light's
        outline, seen along the light's normal."""
        m = sum(pts, Vector()) / len(pts)
        qs = [m] + [m.lerp(p, 0.8) for p in pts] + \
             [m.lerp((p + q) / 2.0, 0.8) for p, q in zip(pts, pts[1:] + pts[:1])]
        hit = 0
        for q in qs:
            if bvh.ray_cast(q, ln, reach)[0] is not None or \
                    bvh.ray_cast(q, -ln, reach)[0] is not None:
                hit += 1
        return hit / len(qs)

    cands, frac = [], {}
    for i, (signed, ln) in found.items():
        n = Vector(ns[i].tolist())
        pts = [sw @ sco[v].co for v in polys[i].vertices]
        cands.append((signed, i, area(pts) * abs(n.dot(ln))))     # area seen from the light
        frac[i] = inside(pts, ln)               # how much of the face is under the light
        if _DEBUG is not None:
            _DEBUG.setdefault("cands", []).append((round(signed * k, 2), i,
                                                   round(cands[-1][2] * k * k, 2),
                                                   round(frac[i], 2)))
    cands.sort()
    layers = [[cands[0]]]
    for e in cands[1:]:
        if e[0] - layers[-1][-1][0] > gap_b:
            layers.append([e])
        else:
            layers[-1].append(e)

    total_w = sum(w for _m, _n, w in samples)

    def coverage(layer):
        """(part of the light's sample points over these faces, {face: points
        that land on it first})"""
        if not samples or total_w <= 0.0:
            return 1.0, {}
        verts = []
        tris = []
        for e in layer:
            base = len(verts)
            vs = polys[e[1]].vertices
            verts += [sw @ sco[v].co for v in vs]
            tris.append(list(range(base, base + len(vs))))
        lb = BVHTree.FromPolygons(verts, tris)
        hit, per = 0, {}
        for m, nf, w in samples:
            j = lb.ray_cast(m + nf * tol_b, -nf, depth_b + 2.0 * tol_b)[2]
            if j is not None:
                hit += w
                per[layer[j][1]] = per.get(layer[j][1], 0.0) + w
        return hit / total_w, per

    def fit_of(faces_):
        """Part of the faces (seen from the light) that lies under the light's
        outline: 1 for faces of the light's shape, low for a big panel a
        small lamp sits on."""
        a = sum(e[2] for e in faces_)
        if a <= 1e-18:
            return 1.0
        return sum(e[2] * frac[e[1]] for e in faces_) / a

    def score(faces_):
        a = sum(e[2] for e in faces_)
        size = min(a, l_area) / max(a, l_area, 1e-12)
        cov, per = coverage(faces_)
        fit = fit_of(faces_)
        sim = (0.5 * size + 0.5 * cov) * min(1.0, fit / FIT_FULL)
        return sim, size, cov, per, fit

    scored = []
    for layer in layers:
        # the whole layer, the faces mostly under the light, and the faces
        # the light really lies on (a body panel just behind a small lens,
        # or the next lens a light only overlaps a little, is left out when
        # that is closer to the light's shape and size)
        sim, size, cov, per, fit = score(layer)
        best = (sim, size, cov, layer, fit)
        need = 0.15 * total_w
        subs = ([e for e in layer if frac[e[1]] >= 0.5],
                [e for e in layer if frac[e[1]] >= 0.5 or per.get(e[1], 0) >= need])
        for sub in subs:
            if sub and len(sub) < len(layer):
                r = score(sub)
                # a better match - or one about as good that leaves out
                # faces mostly outside the light (the sliver of an end cap
                # beside a lens would stick out past it)
                if r[0] > best[0] + 1e-6 or (r[0] >= best[0] - SUB_SLACK and
                                             r[4] > best[4] + 0.05):
                    best = (r[0], r[1], r[2], sub, r[4])
        sim, size, cov, layer, fit = best
        mid = sum(e[0] for e in layer) / len(layer)
        if _DEBUG is not None:
            _DEBUG.setdefault("scored", []).append((round(sim, 2), round(size, 2), round(cov, 2),
                                                    round(mid * k, 2), len(layer), round(fit, 2)))
        scored.append((sim, mid, layer, fit))
    # faces reaching far past the light are never taken (it would grow
    # across the model)
    fitting = [s for s in scored if s[3] >= FIT_MIN]
    good = [s for s in fitting if s[0] >= min_similar]
    if good:
        # the nearest similar layer (one just behind beats one just in front)
        pick = min(good, key=lambda s: abs(s[1]) * (1.0 if s[1] <= 0.0 else 1.5))
    else:
        pick = max(fitting or scored, key=lambda s: s[0])
        if pick[0] < 0.25 or pick[3] < FIT_MIN:
            return [], {'depth': pick[1] * k, 'similar': pick[0], 'layers': len(layers),
                        'fit': pick[3]}
    faces = sorted(e[1] for e in pick[2])
    return faces, {'depth': pick[1] * k, 'similar': pick[0], 'layers': len(layers),
                   'fit': pick[3]}


def model_meshes(context, light):
    """The model meshes of the scene (no lights, no radiation planes, not
    the light itself), visible ones first."""
    from .properties import RADIATION_TAG
    out = []
    for ob in context.scene.objects:
        if ob == light or ob.type != 'MESH' or ob.light_settings.enable \
                or ob.get(RADIATION_TAG) or not ob.data.polygons:
            continue
        out.append(ob)
    out.sort(key=lambda o: not o.visible_get())
    return out


def find_model_faces(context, light, space, on_tol=3.0, depth=10.0, prefer=None):
    """(model object, faces, info, mesh used, temporary) of the nearest model
    faces of a similar shape behind the light, over every model mesh of the
    scene as shown (modifiers applied, so the mirrored side of a Mirror
    modifier counts). prefer (the light's 'Made From') wins when it has a
    good match. (None, [], info, None, False) when nothing is found - info
    of the best match left out (faces reaching far past the light) or None.
    Free the mesh with free_model_mesh."""
    dg = context.evaluated_depsgraph_get()
    obs = model_meshes(context, light)
    if prefer is not None and prefer in obs:
        obs.remove(prefer)
        obs.insert(0, prefer)
    best = None
    rejected = None
    for ob in obs:
        me, tmp = model_mesh(ob, dg)
        faces, info = match_behind(light, ob, space, on_tol, depth, mesh=me)
        if not faces:
            # the nearest faces left out for reaching far past the light
            # (the panel it sits on), for the message
            if info is not None and info.get('fit', 1.0) < FIT_MIN and (
                    rejected is None or abs(info['depth']) < abs(rejected['depth'])):
                rejected = dict(info, model=ob.name)
            free_model_mesh(me, tmp)
            continue
        key = (info['similar'] < 0.55, ob != prefer or info['similar'] < 0.55,
               round(abs(info['depth']), 2), -info['similar'])
        if best is None or key < best[0]:
            if best is not None:
                free_model_mesh(best[4], best[5])
            best = (key, ob, faces, info, me, tmp)
        else:
            free_model_mesh(me, tmp)
    if best is None:
        return None, [], rejected, None, False
    return best[1], best[2], best[3], best[4], best[5]


def guess_source(context, light, space, on_tol=3.0, depth=10.0):
    """(model object, faces, info) - see find_model_faces."""
    ob, faces, info, me, tmp = find_model_faces(context, light, space, on_tol, depth)
    free_model_mesh(me, tmp)
    return ob, faces, info


# ---------------------------------------------------------------------------
# A part of the model made a light ('Make Emergency 4 Light' on a lamp model)
# ---------------------------------------------------------------------------

MODEL_FILE_KEY = "em4_v3o_file"     # the v3o importer marks the model parts it makes with this
FRONT_ANGLE = math.radians(60.0)    # a part's faces turned less than this from its front
BODY_SIDES = 0.15                   # a 3D body: faces seen side-on carry this part of its area,
BODY_DEPTH = 0.3                    # it is this deep (game units)
BODY_THIN = 0.05                    # and this part of its width


def part_facing(ob, space, frame=None):
    """World direction a lamp part faces (features.light_direction: its face
    normals, or the way a closed lamp is thin, away from the vehicle)."""
    from .features import game_dir_to_world, light_direction
    d, _kind = light_direction(ob, space, frame)
    return game_dir_to_world(space, d)


def _is_body(ob, n, space):
    """True when ob's mesh is a 3D body facing n (world): deep, with faces
    seen side-on all round its front (a lamp housing) - not a flat or
    curved sheet of light polygons, nor one wrapped round a corner."""
    me = ob.data
    mw = ob.matrix_world
    co = [mw @ v.co for v in me.vertices]
    if len(co) < 4:
        return False
    u = n.orthogonal().normalized()
    w = n.cross(u).normalized()

    def extent(d):
        s = [p.dot(d) for p in co]
        return (max(s) - min(s)) * space.k
    depth = extent(n)
    if depth < max(BODY_DEPTH, BODY_THIN * max(extent(u), extent(w))):
        return False
    nm = mw.to_3x3().inverted_safe().transposed()
    total = side = ring_abs = 0.0
    ring = Vector()
    for p in me.polygons:
        nw = nm @ p.normal
        if nw.length < 1e-12:
            continue
        nw.normalize()
        a = area([co[v] for v in p.vertices])
        total += a
        if abs(nw.dot(n)) < 0.5:
            side += a
            flat = nw - n * nw.dot(n)
            if flat.length > 1e-12:
                ring += flat.normalized() * a
                ring_abs += a
    # the sides face every way round (they cancel out), not one way like
    # a lamp that wraps round the corner of a bar
    return total > 0.0 and side >= BODY_SIDES * total and ring.length <= 0.5 * ring_abs


def is_model_part(light, space):
    """True when a light's mesh is a part of the model, not light polygons:
    a lamp model made a light with 'Make Emergency 4 Light' - a part the v3o
    importer made, or a 3D body (a lamp housing) - that the tool never made
    polygons for. Recalculate Polygons gives such a part back to the model
    and makes a light from its front (operators.light_from_part) instead of
    looking for model faces behind it: the part itself is the lamp."""
    from .polygons import GAME_LIMITS_PROP
    from .properties import SRC_FACES
    if light.type != 'MESH' or not light.data.polygons:
        return False
    if any(key in light for key in (SRC_SHAPE, SRC_KEEP, SRC_FACES, GAME_LIMITS_PROP)):
        return False            # made by the tool, or imported from a prototype
    if light.get(MODEL_FILE_KEY):
        return True
    return _is_body(light, part_facing(light, space), space)


def front_faces(ob, n, max_angle=FRONT_ANGLE, me=None):
    """The faces of ob (me: the mesh to use, default its own) seen from the
    front (world direction n): turned less than max_angle from n and not
    hidden behind other faces of it (a reflector inside the lens, the back
    of the housing). [face index]."""
    from mathutils.bvhtree import BVHTree
    me = me or ob.data
    mw = ob.matrix_world
    co = [mw @ v.co for v in me.vertices]
    if not co or not me.polygons:
        return []
    tree = BVHTree.FromPolygons(co, [list(p.vertices) for p in me.polygons])
    nm = mw.to_3x3().inverted_safe().transposed()
    lo = Vector([min(p[i] for p in co) for i in range(3)])
    hi = Vector([max(p[i] for p in co) for i in range(3)])
    eps = max((hi - lo).length * 1e-4, 1e-7)
    limit = math.cos(max_angle)
    out = []
    for p in me.polygons:
        nw = nm @ p.normal
        if nw.length < 1e-12 or nw.normalized().dot(n) < limit:
            continue
        hit = tree.ray_cast(mw @ p.center + n * eps, n)
        if hit[0] is not None and hit[2] != p.index:
            continue                            # another face of the part in front
        out.append(p.index)
    return out


# ---------------------------------------------------------------------------
# Simpler shapes: fewer game polygons
# ---------------------------------------------------------------------------

def _hull_2d(pts):
    """Convex hull (counter-clockwise) of 2D points [(x, y, payload)]."""
    pts = sorted(set((round(p[0], 9), round(p[1], 9)) for p in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 1e-18:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 1e-18:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]

# ---------------------------------------------------------------------------
# The light's own shape: remembered when it is made from model faces, so a
# light scaled or edited since keeps its new shape (Recalculate snaps it onto
# the model instead of going back to the faces it was made from)
# ---------------------------------------------------------------------------

SRC_SHAPE = "em4_src_shape"     # object property: shape_signature when made from model faces
SRC_KEEP = "em4_src_keep"       # object property: the polygons are the light's own shape
SRC_CUT = "em4_src_cut"         # object property: Keep Shape cut them to follow a curve (once)


def shape_signature(ob):
    """[scale x, y, z, corners, area, width, depth, height] of a light - the
    same after moving, turning or mirroring it (Ctrl+M or Clone and Mirror),
    different after scaling it or editing its polygons."""
    me = ob.data
    sc = [abs(v) for v in ob.matrix_world.to_scale()]
    if not me.vertices:
        return sc + [0.0, 0.0, 0.0, 0.0, 0.0]
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    return sc + [float(len(me.vertices)), sum(p.area for p in me.polygons),
                 max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)]


def remember_shape(ob, keep=False, cut=False):
    """Note the light's shape as it is now (after making it from the model
    or snapping it). keep: the shape is the light's own (Keep Shape). cut:
    Keep Shape has just cut its polygons to follow a curve, so it never
    cuts them again (a light made from model faces may be cut again)."""
    if ob is None or ob.type != 'MESH':
        return
    ob[SRC_SHAPE] = shape_signature(ob)
    if keep:
        ob[SRC_KEEP] = 1
        if cut:
            ob[SRC_CUT] = 1
    else:
        ob.pop(SRC_KEEP, None)
        ob.pop(SRC_CUT, None)


def shape_changed(ob, rel=0.005):
    """True when the light was scaled or its polygons edited since its shape
    was noted; None when no shape was noted (lights made before 3.2)."""
    old = ob.get(SRC_SHAPE)
    if old is None:
        return None
    old = [float(v) for v in old]
    new = shape_signature(ob)
    if len(old) != len(new):
        return True
    big = max(max(new[5:]), 1e-9)
    for i, (a, b) in enumerate(zip(old, new)):
        scale = max(abs(a), abs(b), 1e-9) if i < 5 else big
        if abs(a - b) > rel * scale + 1e-9:
            return True
    return False


def _surface_tree(context, light, space, on_tol, depth, prefer=None):
    """BVH of the model faces near the light, (tree, [object per triangle])."""
    from mathutils.bvhtree import BVHTree
    import numpy as np
    k = space.k
    lco, _lf = _world_mesh(light)
    if not lco:
        return None, []
    pad = (depth + on_tol) / k
    arr = np.array([tuple(p) for p in lco])
    lo, hi = arr.min(0) - pad, arr.max(0) + pad
    dg = context.evaluated_depsgraph_get()
    verts, tris, owner = [], [], []
    obs = model_meshes(context, light)
    if prefer is not None and prefer in obs:
        obs.remove(prefer)
        obs.insert(0, prefer)
    for ob in obs:
        if not ob.visible_get() and ob != prefer:
            continue
        me, tmp = model_mesh(ob, dg)
        try:
            if me is None or not me.polygons:
                continue
            cs, _ns = _face_centres(ob, me)
            mw = ob.matrix_world
            flip = mw.is_negative           # mirrored object: corners run the other way
            for i in np.nonzero(np.all((cs >= lo) & (cs <= hi), axis=1))[0].tolist():
                vs = list(me.polygons[i].vertices)
                if flip:
                    vs.reverse()
                base = len(verts)
                verts += [mw @ me.vertices[v].co for v in vs]
                tris.append(list(range(base, base + len(vs))))
                owner.append(ob)
        finally:
            free_model_mesh(me, tmp)
    if not tris:
        return None, []
    return BVHTree.FromPolygons(verts, tris), owner


SNAP_ON = 0.25          # game units: a corner this close to the model surface is on it
SNAP_GRAZE = 0.17       # a ray meeting a face at less than ~10 degrees slides past it
SNAP_CUT = 0.25         # game units: a polygon whose middle sinks deeper into the model is cut
SNAP_SLIVER = 0.02      # a cut may not leave a piece smaller than this part of the light
SNAP_SIDE = 1.0         # game units: a corner never slides further than this across the light
SNAP_SIDE_REL = 0.05    # ... (or this part of the light's size, when that is more)
SNAP_SIDE_STAND = 1.5   # ... plus this many times as far as the light stands off the model


def _ray_surface(tree, start, direction, length, facing, graze=SNAP_GRAZE):
    """(point, triangle) of the first face along the ray that the ray meets
    head-on (|face normal . facing| > graze, either side, so flipped model
    faces count), or (None, None). Faces met edge-on are passed: a light
    corner on the rim of a lamp must not slide past it into the parts
    behind."""
    step = max(length * 1e-5, 1e-7)
    gone = 0.0
    for _i in range(64):
        if gone >= length:
            break
        hit = tree.ray_cast(start + direction * gone, direction, length - gone)
        if hit[0] is None:
            break
        if abs(hit[1].dot(facing)) > graze:
            return hit[0], hit[2]
        gone += hit[3] + step
    return None, None


def _corner_normals(bm, mw, fallback):
    """World normal of every corner of a light mesh: the area-weighted normals
    of its own polygons (a light that wraps round a corner has corners that
    face different ways); fallback where they cancel out."""
    nm = mw.to_3x3().inverted_safe().transposed()
    fn = {}
    for f in bm.faces:
        w = nm @ f.normal
        fn[f.index] = w.normalized() * f.calc_area() if w.length > 1e-12 else Vector()
    out = []
    for v in bm.verts:
        s = sum((fn[f.index] for f in v.link_faces), Vector())
        out.append(s.normalized() if s.length > 1e-12 and s.dot(fallback) > -0.5 else fallback)
    return out


def _seg_dist(p, a, b):
    """Distance from p to the segment a - b."""
    ab = b - a
    l2 = ab.length_squared
    if l2 <= 0.0:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length


def _straight_corners(pts, fixed, tol):
    """Indices of the corners of a closed outline (world points) that can go
    because they lie within tol of the straight edges left without them
    (Douglas-Peucker: no part of the outline moves by more than tol).
    fixed: indices that stay. The same outline gives the same answer
    whichever corner it starts at, and the outline left has nothing more
    to give (running it again changes nothing)."""
    n = len(pts)
    if n <= 3:
        return set()
    anchors = sorted(set(fixed))
    if len(anchors) < 2:
        a = anchors[0] if anchors else min(range(n), key=lambda i: tuple(pts[i]))
        far = max(range(n), key=lambda i: (pts[i] - pts[a]).length_squared)
        anchors = sorted({a, far})
    keep = set(anchors)
    for s, i in enumerate(anchors):
        j = anchors[(s + 1) % len(anchors)]
        if j <= i:
            j += n
        stack = [(i, j)]
        while stack:
            lo, hi = stack.pop()
            a, b = pts[lo % n], pts[hi % n]
            best, at = tol, None
            for m in range(lo + 1, hi):
                d = _seg_dist(pts[m % n], a, b)
                if d > best:
                    best, at = d, m
            if at is not None:
                keep.add(at % n)
                stack += [(lo, at), (at, hi)]
    if len(keep) < 3:
        return set()
    return set(range(n)) - keep


def _drop_straight_corners(bm, mw, tol):
    """Remove the corners of the light's polygons of more than 4 corners that
    only sit on a straight edge (within tol, Blender units, in the world):
    the corners Keep Shape before 1.4 put in every edge of such a polygon
    each time instead of cutting it. Triangles and quads, and corners where
    polygons meet, stay as they are. Returns how many went."""
    import bmesh
    drop = []
    for f in bm.faces:
        loop = [lp.vert for lp in f.loops]
        if len(loop) <= 4:
            continue
        fixed = [i for i, v in enumerate(loop) if len(v.link_faces) != 1 or len(v.link_edges) != 2]
        drop += [loop[i] for i in _straight_corners([mw @ v.co for v in loop], fixed, tol)]
    if drop:
        bmesh.ops.dissolve_verts(bm, verts=drop, use_face_split=False, use_boundary_tear=False)
    return len(drop)


def _sink_depth(bm, mw, n, land):
    """How deep the middle of a polygon sinks into the model at most
    (Blender units; 0 when every middle is on the surface or in front of
    it). A flat polygon over a rounded lens has its middle inside the
    lens, where the game can't draw it."""
    nm = mw.to_3x3().inverted_safe().transposed()
    deep = 0.0
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        fd = nm @ f.normal
        fd = fd.normalized() if fd.length > 1e-12 else n
        h, _o = land(c, fd)
        if h is not None:
            deep = max(deep, (h - c).dot(fd))
    return deep


def _light_axes(bm, mw, n):
    """(long way, short way, middle) of a light: the directions across it at
    right angles to n in which its corners spread most and least."""
    pts = [mw @ v.co for v in bm.verts]
    mid = sum(pts, Vector()) / len(pts)
    u = n.orthogonal().normalized()
    w = n.cross(u).normalized()
    suu = suw = sww = 0.0
    for p in pts:
        a, b = (p - mid).dot(u), (p - mid).dot(w)
        suu += a * a
        suw += a * b
        sww += b * b
    ang = 0.5 * math.atan2(2.0 * suw, suu - sww)
    long = (u * math.cos(ang) + w * math.sin(ang)).normalized()
    return long, n.cross(long).normalized(), mid


def _cut_edges(bm, mw, n, along):
    """Cut in the middle the edges that run along `along` (None: every edge),
    so each polygon falls in two (or four). False when that doesn't cut
    every polygon it touches in pieces (bmesh would only add a corner to
    some: a triangle cut in one edge, a quad in one, three or two side by
    side edges) or the light has polygons of more than 4 corners."""
    import bmesh
    if any(len(f.verts) > 4 for f in bm.faces):
        return False
    if along is None:
        edges = list(bm.edges)
    else:
        other = n.cross(along)
        edges = [e for e in bm.edges
                 if abs((mw @ e.verts[1].co - mw @ e.verts[0].co).dot(along)) >
                 abs((mw @ e.verts[1].co - mw @ e.verts[0].co).dot(other))]
        cut = set(edges)
        for f in bm.faces:
            on = [lp.edge in cut for lp in f.loops]
            c = sum(on)
            if len(on) == 3 and c == 1:
                return False
            if len(on) == 4 and c not in (0, 4) and not (c == 2 and on[0] == on[2]):
                return False
    if not edges:
        return False
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
    return True


def _cut_planes(bm, mw, dirs, mid):
    """Cut the polygons along planes through the light's middle, at right
    angles to these world directions (works for any number of corners).
    False when no polygon was cut."""
    import bmesh
    inv = mw.inverted()
    m3t = mw.to_3x3().transposed()
    before = len(bm.faces)
    for d in dirs:
        no = m3t @ d
        if no.length < 1e-12:
            return False
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                               dist=1e-6, plane_co=inv @ mid, plane_no=no.normalized())
    return len(bm.faces) > before


def snap_outline(context, light, space, on_tol=6.0, depth=12.0, prefer=None, max_polys=8):
    """Keep Shape: lay the light's own polygons (as scaled / edited) onto the
    model surface behind them - each corner along its own normal (the way
    its polygons face) onto the first model face it meets head-on, from
    on_tol in front to depth behind (game units). A corner already on the
    surface stays where it is, so a corner on the rim of a lamp cannot slip
    past it into the parts inside. Corners that only sit on a straight edge
    go first (SNAP_ON). A curved surface that the middle of a polygon sinks
    into (SNAP_CUT): the polygons are cut once - never again on the next
    Keep Shape - in the fewest pieces that follow it (in two along the
    light's long or short way, else in four), at most max_polys. Returns
    (model object, info) or (None, None) when no model surface lies behind
    most of the corners."""
    import bmesh
    k = space.k
    n = _light_normal(light)
    if n is None or not light.data.polygons:
        return None, None
    tree, owner = _surface_tree(context, light, space, on_tol, depth, prefer)
    if tree is None:
        return None, None
    tol_b, depth_b, on_b = on_tol / k, depth / k, SNAP_ON / k
    mw = light.matrix_world
    inv = mw.inverted()
    lco = [mw @ v.co for v in light.data.vertices]
    size_b = (Vector([max(p[i] for p in lco) for i in range(3)]) -
              Vector([min(p[i] for p in lco) for i in range(3)])).length
    # how far the light as a whole stands off the model (in front of it or
    # sunk in): the middle of its corners' distances to the nearest model
    # surface (a light made of a whole lamp, lying on it: none). Laying on
    # a light that stands off moves the corners of its sides across a bit.
    gaps = sorted(near[3] for near in (tree.find_nearest(p, tol_b + depth_b) for p in lco)
                  if near[0] is not None)
    stand = gaps[len(gaps) // 2] if gaps else 0.0
    side_b = max(SNAP_SIDE / k, SNAP_SIDE_REL * size_b) + SNAP_SIDE_STAND * stand

    def land(p, d):
        # the first surface met from in front; a corner already on a surface
        # stays there, unless that surface lies under another one (a corner
        # sunk into the parts inside a lamp comes back out)
        h, i = _ray_surface(tree, p + d * tol_b, -d, tol_b + depth_b, d)
        near = tree.find_nearest(p, on_b)
        if near[0] is not None and (h is None or (h - p).dot(d) <= on_b):
            h, o = near[0], owner[near[2]]
        elif h is not None:
            o = owner[i]
        else:
            return None, None
        # a corner never slides across the light: a corner of a side polygon
        # (a light made of a whole lamp, sides and all) whose ray comes back
        # out onto the body panel the lamp sits on, or goes on in to the far
        # side of the lamp, stays where it is. Only a light standing off the
        # model (pushed out in front, sunk in) moves its corners across more.
        off = h - p
        if (off - n * off.dot(n)).length > side_b:
            return p.copy(), None
        return h, o

    def snap_mesh(bm):
        bm.verts.index_update()
        bm.faces.index_update()
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        world = [mw @ v.co for v in bm.verts]
        dirs = _corner_normals(bm, mw, n)
        got = [land(p, d) for p, d in zip(world, dirs)]
        hits = [(i, h) for i, (h, _o) in enumerate(got) if h is not None]
        landed = sum(1 for _h, o in got if o is not None)
        if len(hits) * 2 < len(world) or not landed:
            return None
        # a corner with no surface behind it (beside the model) moves as its
        # landed neighbours did, else as the landed corners did on average
        move = {i: h - world[i] for i, h in hits}
        mean = sum(move.values(), Vector()) / len(move)
        count = {}
        moved = 0.0
        for i, (h, o) in enumerate(got):
            if h is None:
                near = [move[e.other_vert(bm.verts[i]).index] for e in bm.verts[i].link_edges
                        if e.other_vert(bm.verts[i]).index in move]
                h = world[i] + (sum(near, Vector()) / len(near) if near else mean)
            p = h
            moved = max(moved, (p - world[i]).length)
            bm.verts[i].co = inv @ p
            if o is not None:
                count[o] = count.get(o, 0) + 1
        bm.normal_update()
        return max(count, key=count.get), moved, landed, len(world)

    bm = bmesh.new()
    bm.from_mesh(light.data)
    tidied = _drop_straight_corners(bm, mw, on_b)
    res = snap_mesh(bm)
    if res is None:
        bm.free()
        return None, None
    sink = _sink_depth(bm, mw, n, land)
    cut = 0
    if sink * k > SNAP_CUT and max_polys > 0 and not light.get(SRC_CUT):
        # the cheapest cut whose pieces lie on the surface, else the one
        # they sink least with (when that is clearly better)
        long, short, mid = _light_axes(bm, mw, n)
        least = SNAP_SLIVER * sum(f.calc_area() for f in bm.faces)
        best = None
        for make in (lambda b: _cut_edges(b, mw, n, long), lambda b: _cut_edges(b, mw, n, short),
                     lambda b: _cut_planes(b, mw, [long], mid),
                     lambda b: _cut_planes(b, mw, [short], mid),
                     lambda b: _cut_edges(b, mw, n, None),
                     lambda b: _cut_planes(b, mw, [long, short], mid)):
            b2 = bm.copy()
            r2 = None
            if make(b2) and len(b2.faces) <= max_polys and \
                    min(f.calc_area() for f in b2.faces) >= least:
                r2 = snap_mesh(b2)
            if r2 is None:
                b2.free()
                continue
            s2 = _sink_depth(b2, mw, n, land)
            key = (0, len(b2.faces), s2) if s2 * k <= SNAP_CUT else (1, s2, len(b2.faces))
            if best is None or key < best[0]:
                if best is not None:
                    best[1].free()
                best = (key, b2, r2, s2)
            else:
                b2.free()
        if best is not None and (best[0][0] == 0 or best[3] <= 0.75 * sink):
            bm.free()
            _key, bm, r2, sink = best
            res = (r2[0], max(res[1], r2[1]), r2[2], r2[3])
            cut = len(bm.faces)
        elif best is not None:
            best[1].free()
    bm.to_mesh(light.data)
    bm.free()
    light.data.update()
    ob, moved, nh, nv = res
    return ob, {'moved': moved * k, 'corners': nv, 'landed': nh, 'cut': cut, 'off': sink * k,
                'tidied': tidied}


def _area_2d(poly):
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        s += x0 * y1 - x1 * y0
    return abs(s) * 0.5


def _min_rect(hull):
    """Smallest rectangle around a convex hull (rotating calipers):
    (area, 4 corners counter-clockwise)."""
    best = None
    n = len(hull)
    for i in range(n):
        x0, y0 = hull[i]
        x1, y1 = hull[(i + 1) % n]
        ex, ey = x1 - x0, y1 - y0
        ln = math.hypot(ex, ey)
        if ln < 1e-12:
            continue
        ux, uy = ex / ln, ey / ln
        vx, vy = -uy, ux
        us = [x * ux + y * uy for x, y in hull]
        vs = [x * vx + y * vy for x, y in hull]
        a = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or a < best[0]:
            u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
            corners = [(u * ux + v * vx, u * uy + v * vy)
                       for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
            best = (a, corners)
    return best


def _line_meet(a, b, c, d):
    """Where line a-b meets line c-d (2D), or None."""
    x1, y1 = a
    x2, y2 = b
    x3, y3 = c
    x4, y4 = d
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-18:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def _fewer_corners(hull, max_points):
    """A convex outline of at most max_points corners that still covers the
    hull: the shortest edge is dropped by stretching its two neighbours until
    they meet (the least extra area each time)."""
    poly = list(hull)
    while len(poly) > max_points:
        n = len(poly)
        best = None
        for i in range(n):
            a, b = poly[i - 1], poly[i]
            c, d = poly[(i + 1) % n], poly[(i + 2) % n]
            # drop edge b-c: lines a-b and c-d meet at m
            m = _line_meet(a, b, c, d)
            if m is None:
                continue
            # m must lie beyond b and c (the outline gets bigger, stays convex)
            if (m[0] - b[0]) * (b[0] - a[0]) + (m[1] - b[1]) * (b[1] - a[1]) < 0.0:
                continue
            if (m[0] - c[0]) * (c[0] - d[0]) + (m[1] - c[1]) * (c[1] - d[1]) < 0.0:
                continue
            extra = _area_2d([b, m, c])
            if best is None or extra < best[0]:
                best = (extra, i, m)
        if best is None:
            return None
        _e, i, m = best
        j = (i + 1) % n
        poly[i] = m
        del poly[j]
    return poly


def face_islands(me, faces):
    """Faces in groups that touch: [[face index]]. Faces sharing a corner
    (also unmerged vertices at the same place) are one island."""
    key = {}
    parent = {f: f for f in faces}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for f in faces:
        for v in me.polygons[f].vertices:
            k = tuple(round(c, 5) for c in me.vertices[v].co)
            other = key.setdefault(k, f)
            if other != f:
                a, b = find(f), find(other)
                if a != b:
                    parent[a] = b
    groups = {}
    for f in faces:
        groups.setdefault(find(f), []).append(f)
    return list(groups.values())


def overlap_seen(pa, pb, n, need=0.5):
    """True when the points pa and pb lie over each other seen along n (a
    lens over its reflector): their extents across n overlap by at least
    need of the smaller one, both ways. Side by side they don't."""
    from .polygons import _plane_axes
    for ax in _plane_axes(n):
        a = [p.dot(ax) for p in pa]
        b = [p.dot(ax) for p in pb]
        lo, hi = max(min(a), min(b)), min(max(a), max(b))
        small = min(max(a) - min(a), max(b) - min(b))
        if hi < lo or hi - lo < need * small:
            return False
    return True


LENS_DEPTH = 3.0    # game units: a lens may lie at least this far in front of its reflector


def close_along(pa, pb, n, slack=LENS_DEPTH):
    """True when the points pa and pb are no further apart along n than
    the bigger of them is across n (at least slack): a lens over its
    reflector. Two lamps that face each other across the vehicle (a left and
    a right side marker) lie over each other seen along n too, but a whole
    vehicle apart."""
    from .polygons import _plane_axes
    a = [p.dot(n) for p in pa]
    b = [p.dot(n) for p in pb]
    gap = max(min(a) - max(b), min(b) - max(a), 0.0)
    size = 0.0
    for ax in _plane_axes(n):
        for ps in (pa, pb):
            t = [p.dot(ax) for p in ps]
            size = max(size, max(t) - min(t))
    return gap <= max(slack, size)


def facing_of(a, b):
    """The way two pieces with area-weighted normals a and b face together
    (the second turned round when it faces the other way), or None."""
    n = a + b if a.dot(b) >= 0.0 else a - b
    if n.length < 1e-12:
        n = a if a.length > 1e-12 else b
    return n.normalized() if n.length > 1e-12 else None


TOUCH = 0.1     # game units: pieces closer than this touch (faces left unwelded)


def lens_groups(me, faces=None, to_game=None, touch=TOUCH):
    """The separate lenses among a light's faces: [[face index]]. Faces that
    touch are one lens - also pieces less than touch apart (a lamp built
    from unwelded faces) - and so are separate pieces lying over each other
    seen from the way they face (a lens over its reflector, LED cups behind
    their cover) when they are close along it (close_along: 2.7, lamps on
    opposite sides of the vehicle stay apart). Pieces side by side with a
    gap - the heads of a traffic advisor, the lamps of a light bar - stay
    apart however close they are. to_game(local point) gives game units
    (else touch and LENS_DEPTH are in local units)."""
    from mathutils.bvhtree import BVHTree
    faces = list(range(len(me.polygons))) if faces is None else list(faces)
    isl = face_islands(me, faces)
    if len(isl) < 2:
        return isl
    polys = me.polygons
    conv = to_game or (lambda co: co.copy())
    at = {}
    for g in isl:
        for f in g:
            for v in polys[f].vertices:
                if v not in at:
                    at[v] = conv(me.vertices[v].co)
    vids = [sorted({v for f in g for v in polys[f].vertices}) for g in isl]
    pts = [[at[v] for v in vs] for vs in vids]
    nrm = [sum((newell([at[v] for v in polys[f].vertices]) for f in g), Vector()) for g in isl]
    box = [(Vector([min(p[i] for p in ps) for i in range(3)]),
            Vector([max(p[i] for p in ps) for i in range(3)])) for ps in pts]
    trees = {}

    def tree(i):
        if i not in trees:
            local = {v: k for k, v in enumerate(vids[i])}
            trees[i] = BVHTree.FromPolygons(pts[i], [[local[v] for v in polys[f].vertices]
                                                     for f in isl[i]])
        return trees[i]

    def touching(i, j):
        (alo, ahi), (blo, bhi) = box[i], box[j]
        if any(alo[k] - bhi[k] > touch or blo[k] - ahi[k] > touch for k in range(3)):
            return False
        for a, b in ((i, j), (j, i)):
            t = tree(b)
            for p in pts[a]:
                hit = t.find_nearest(p, touch)
                if hit[0] is not None and hit[3] <= touch:
                    return True
        return False
    parent = list(range(len(isl)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i in range(len(isl)):
        for j in range(i + 1, len(isl)):
            if find(i) == find(j):
                continue
            n = facing_of(nrm[i], nrm[j])
            if (n is not None and overlap_seen(pts[i], pts[j], n)
                    and close_along(pts[i], pts[j], n)) or touching(i, j):
                parent[find(j)] = find(i)
    groups = {}
    for i, g in enumerate(isl):
        groups.setdefault(find(i), []).extend(g)
    return [sorted(g) for g in sorted(groups.values(), key=min)]


def _regions(me, faces, max_angle):
    """Faces in groups that touch and face about the same way."""
    vkey = {}
    for v in me.vertices:
        vkey[v.index] = tuple(round(c, 5) for c in v.co)
    edge_faces = {}
    for f in faces:
        vs = [vkey[v] for v in me.polygons[f].vertices]
        for i in range(len(vs)):
            e = tuple(sorted((vs[i], vs[(i + 1) % len(vs)])))
            edge_faces.setdefault(e, []).append(f)
    nbr = {f: set() for f in faces}
    for fs in edge_faces.values():
        for a in fs:
            for b in fs:
                if a != b:
                    nbr[a].add(b)
    cos_lim = math.cos(max_angle)
    seen, out = set(), []
    for f in faces:
        if f in seen:
            continue
        n0 = me.polygons[f].normal
        group, todo = [], [f]
        seen.add(f)
        while todo:
            g = todo.pop()
            group.append(g)
            for h in nbr[g]:
                if h not in seen and me.polygons[h].normal.dot(n0) >= cos_lim:
                    seen.add(h)
                    todo.append(h)
        out.append(group)
    return out


def simple_outlines(me, limits, slack=0.15, max_angle=math.radians(20.0), faces=None):
    """[(list of local points, face indices replaced)] - one simple outline
    for every group of faces it can stand in for: a rectangle, else the convex
    outline (at most limits.max_points corners) when it is no more than slack
    (part) bigger than the faces and they are flat enough."""
    from .polygons import _plane_axes
    out = []
    faces = list(range(len(me.polygons))) if faces is None else list(faces)
    for group in _regions(me, faces, max_angle):
        vs = sorted({v for f in group for v in me.polygons[f].vertices})
        if len(vs) < 3:
            continue
        nsum = sum((me.polygons[f].normal * me.polygons[f].area for f in group), Vector())
        if nsum.length < 1e-12:
            continue
        n = nsum.normalized()
        pts = [me.vertices[v].co for v in vs]
        o = sum(pts, Vector()) / len(pts)
        size = max((p - o).length for p in pts) * 2.0
        if size <= 0.0:
            continue
        if max(abs((p - o).dot(n)) for p in pts) > max(limits.flatness, 0.02) * size:
            continue                                # curved: leave it as it is
        u, v = _plane_axes(n)
        p2 = [((p - o).dot(u), (p - o).dot(v)) for p in pts]
        a_faces = sum(me.polygons[f].area * abs(me.polygons[f].normal.dot(n)) for f in group)
        if a_faces <= 0.0:
            continue
        hull = _hull_2d(p2)
        if len(hull) < 3:
            continue
        rect = _min_rect(hull)
        shape = None
        if rect is not None and rect[0] <= a_faces * (1.0 + slack):
            shape = rect[1]
        else:
            h = hull if len(hull) <= limits.max_points else _fewer_corners(hull, limits.max_points)
            if h is not None and _area_2d(h) <= a_faces * (1.0 + slack):
                shape = h
        if shape is None:
            continue
        corners = sum(len(me.polygons[f].vertices) for f in group)
        if len(group) == 1 and len(shape) >= corners:
            continue                                # already as simple
        out.append(([o + u * x + v * y for x, y in shape], group))
    return out


def _covered(tris2d, poly, grid=48):
    """Part of the convex polygon poly (2D, counter-clockwise) that the 2D
    triangles cover, on a grid of sample points."""
    import numpy as np
    P = np.array(poly)
    lo, hi = P.min(0), P.max(0)
    xs = np.linspace(lo[0], hi[0], grid + 2)[1:-1]
    ys = np.linspace(lo[1], hi[1], grid + 2)[1:-1]
    X, Y = np.meshgrid(xs, ys)
    pts = np.stack((X.ravel(), Y.ravel()), 1)
    inside = np.ones(len(pts), bool)
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        inside &= (b[0] - a[0]) * (pts[:, 1] - a[1]) - (b[1] - a[1]) * (pts[:, 0] - a[0]) >= -1e-12
    pts = pts[inside]
    if not len(pts):
        return 0.0
    hit = np.zeros(len(pts), bool)
    for a, b, c in tris2d:
        d1 = (b[0] - a[0]) * (pts[:, 1] - a[1]) - (b[1] - a[1]) * (pts[:, 0] - a[0])
        d2 = (c[0] - b[0]) * (pts[:, 1] - b[1]) - (c[1] - b[1]) * (pts[:, 0] - b[0])
        d3 = (a[0] - c[0]) * (pts[:, 1] - c[1]) - (a[1] - c[1]) * (pts[:, 0] - c[0])
        neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
        pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
        hit |= ~(neg & pos)
    return float(hit.mean())


def whole_outline(ob, me, limits, space, cover=0.8, max_angle=math.radians(40.0), faces=None):
    """One polygon for the whole lamp (or for these faces of it, one lens),
    seen from the way it shines: its outline (a rectangle, else a convex
    outline of at most max_points corners) at the front of the lamp, when
    the lamp's faces cover at least cover of it and the lamp does not wrap
    round a corner. A lens built from many faces at different depths (LED
    cups, a curved cover) becomes one flat polygon. Returns a list of local
    points or None."""
    from .features import game_dir_to_world, light_direction
    from .polygons import _plane_axes
    if faces is None:
        polys = me.polygons
        vlist = None
        co = [v.co for v in me.vertices]
    else:
        polys = [me.polygons[f] for f in faces]
        vlist = sorted({v for p in polys for v in p.vertices})
        co = [me.vertices[v].co for v in vlist]
    if len(polys) < 2:
        return None
    # the way the lamp shines (the front of a closed lens)
    d, _kind = light_direction(ob, space)
    w = ob.matrix_world.inverted_safe().to_3x3() @ game_dir_to_world(space, d)
    ref = w if w.length > 1e-12 else max(polys, key=lambda p: p.area).normal
    nsum, total = Vector(), 0.0
    for p in polys:
        nsum += p.normal * p.area * (1.0 if p.normal.dot(ref) >= 0.0 else -1.0)
        total += p.area
    if nsum.length < 1e-12 or total <= 0.0:
        return None
    n = nsum.normalized()
    if n.dot(ref) < 0.0:
        n = -n
    c = math.cos(max_angle)
    aligned = sum(p.area for p in polys if abs(p.normal.dot(n)) >= c)
    if aligned < 0.75 * total:
        return None                                 # wraps round: keep its shape
    o = sum(co, Vector()) / len(co)
    u, v = _plane_axes(n)
    p2 = [((p - o).dot(u), (p - o).dot(v)) for p in co]
    hull = _hull_2d(p2)
    if len(hull) < 3:
        return None
    me.calc_loop_triangles()
    if vlist is None:
        tris = [tuple(p2[i] for i in t.vertices) for t in me.loop_triangles]
    else:
        at = {vi: k for k, vi in enumerate(vlist)}
        keep = set(faces)
        tris = [tuple(p2[at[i]] for i in t.vertices) for t in me.loop_triangles
                if t.polygon_index in keep]
    front = max((p - o).dot(n) for p in co)
    shape = None
    rect = _min_rect(hull)
    if rect is not None and _covered(tris, rect[1]) >= cover:
        shape = rect[1]
    else:
        h = hull if len(hull) <= limits.max_points else _fewer_corners(hull, limits.max_points)
        if h is not None and _covered(tris, h) >= cover:
            shape = h
    if shape is None:
        return None
    return [o + n * front + u * x + v * y for x, y in shape]


def facing_outlines(me, limits, cover=0.8, max_angle=math.radians(40.0), faces=None):
    """[(local points, faces)]: faces (of these faces: one lens) that point
    the same way (within max_angle of their group's direction, touching or
    not) as one outline at the front of the group - a rounded LED module
    becomes its top, its lens, its ends ... - where the faces cover at least
    cover of it."""
    from .polygons import _plane_axes
    polys = me.polygons
    groups = []                                     # [normal sum, [faces]]
    cos_lim = math.cos(max_angle)
    for p in sorted(polys if faces is None else [polys[f] for f in faces],
                    key=lambda p: -p.area):
        if p.normal.length < 1e-9:
            continue
        for g in groups:
            if g[0].normalized().dot(p.normal) >= cos_lim:
                g[0] += p.normal * max(p.area, 1e-12)
                g[1].append(p.index)
                break
        else:
            groups.append([p.normal * max(p.area, 1e-12), [p.index]])
    if not any(len(g[1]) > 1 for g in groups):
        return []
    me.calc_loop_triangles()
    tris_of = {}
    for t in me.loop_triangles:
        tris_of.setdefault(t.polygon_index, []).append(tuple(t.vertices))
    # faces pointing the same way but at different depths (the two ends of a
    # module, a lens and the cup behind it) are different layers
    layers = []
    for nsum, fs in groups:
        if len(fs) < 2 or nsum.length < 1e-12:
            continue
        n = nsum.normalized()
        size = math.sqrt(sum(polys[f].area for f in fs))
        fs = sorted(fs, key=lambda f: polys[f].center.dot(n))
        cur = [fs[0]]
        for f in fs[1:]:
            if polys[f].center.dot(n) - polys[cur[-1]].center.dot(n) > 0.15 * size:
                layers.append((nsum, cur))
                cur = [f]
            else:
                cur.append(f)
        layers.append((nsum, cur))
    out = []
    for nsum, fs in layers:
        if len(fs) < 2:
            continue
        n = nsum.normalized()
        vs = sorted({v for f in fs for v in polys[f].vertices})
        co = {v: me.vertices[v].co for v in vs}
        o = sum(co.values(), Vector()) / len(co)
        u, v = _plane_axes(n)
        p2 = {i: ((c - o).dot(u), (c - o).dot(v)) for i, c in co.items()}
        hull = _hull_2d(list(p2.values()))
        if len(hull) < 3:
            continue
        tris = [tuple(p2[i] for i in t) for f in fs for t in tris_of.get(f, [])]
        shape = None
        rect = _min_rect(hull)
        if rect is not None and _covered(tris, rect[1]) >= cover:
            shape = rect[1]
        else:
            h = hull if len(hull) <= limits.max_points else _fewer_corners(hull, limits.max_points)
            if h is not None and _covered(tris, h) >= cover:
                shape = h
        if shape is None:
            continue
        front = max((c - o).dot(n) for c in co.values())
        out.append(([o + n * front + u * x + v * y for x, y in shape], fs))
    return out


def _replace_mesh(ob, verts, faces):
    me = ob.data
    new = bpy.data.meshes.new(me.name)
    new.from_pydata([tuple(v) for v in verts], [], faces)
    new.update()
    ob.data = new
    if me.users == 0:
        bpy.data.meshes.remove(me)
    new.name = ob.name


STAND_OFF = 0.05       # a simpler outline may stand off its faces by this part of its size
# 3.1: a lens of a few flat facets meeting at a crease (a light bar segment's
# front and its sloped top edge, 39 degrees apart) keeps a polygon per facet:
# made one flat plate it tilted half way between them (losiii's KME bar)
FACET_FLAT = math.radians(3.0)     # faces this close in direction are one flat facet
FACET_CREASE = math.radians(20.0)  # facets this far apart are not flattened into one
FACET_SHARE = 0.15                 # ... when each is at least this part of the area
FACET_MAX = 6                      # more flat pieces: a curved cover or LED cups
STAND_OFF_MIN = 0.5    # ... or by this many game units (small lamps)


def _stands_off(ob, me, faces, pts):
    """(farthest, size) in world units: how far the outline pts (local)
    stands off the faces it would replace at most, measured square to the
    outline (at its corners, the middles of its edges, its middle and half
    way to each corner) - and how big it is. A point beside the faces counts
    only its height over the nearest face, so an outline reaching past them
    in their own plane is fine (how much of it they cover is checked
    elsewhere) but one sticking out into the air past a bend is not.
    (inf, size) when no point lies over the faces."""
    from mathutils.bvhtree import BVHTree
    mw = ob.matrix_world
    w = [mw @ Vector(p) for p in pts]
    size = max((a - b).length for a in w for b in w)
    nn = newell(w)
    if nn.length < 1e-12 or size <= 0.0:
        return float("inf"), size
    nn.normalize()
    tree = BVHTree.FromPolygons([mw @ v.co for v in me.vertices],
                                [list(me.polygons[f].vertices) for f in faces])
    c = sum(w, Vector()) / len(w)
    samples = w + [(w[i] + w[(i + 1) % len(w)]) * 0.5 for i in range(len(w))] + \
        [c] + [(c + p) * 0.5 for p in w]
    far, over = 0.0, 0
    reach = 2.0 * size
    for s in samples:
        ds = [h[3] for h in (tree.ray_cast(s, nn, reach), tree.ray_cast(s, -nn, reach))
              if h[0] is not None]
        if ds:
            over += 1
            far = max(far, min(ds))
        else:
            near = tree.find_nearest(s)
            if near[0] is not None:
                far = max(far, abs((s - near[0]).dot(nn)))
    return (far if over else float("inf")), size


def faceted(me, faces=None):
    """True when the faces are a few flat facets (at most FACET_MAX) of
    which two big ones (each FACET_SHARE of the area or more) meet at
    FACET_CREASE or more: a lens with a front and a sloped edge, a box. A
    curved cover or LED cups are many small pieces and are not."""
    faces = list(range(len(me.polygons))) if faces is None else list(faces)
    if len(faces) < 2:
        return False
    regions = _regions(me, faces, FACET_FLAT)
    if not 2 <= len(regions) <= FACET_MAX:
        return False
    total = sum(me.polygons[f].area for f in faces)
    if total <= 0.0:
        return False
    big = []
    for g in regions:
        a = sum(me.polygons[f].area for f in g)
        n = sum((me.polygons[f].normal * me.polygons[f].area for f in g), Vector())
        if a >= FACET_SHARE * total and n.length > 1e-12:
            big.append(n.normalized())
    c = math.cos(FACET_CREASE)
    return any(big[i].dot(big[j]) < c for i in range(len(big)) for j in range(i + 1, len(big)))


def _on_faces(ob, me, faces, pts, space):
    """True when the simpler outline pts stays on the faces it replaces (a
    lamp that wraps round a rounded corner must not become one flat plate
    floating in front of it)."""
    far, size = _stands_off(ob, me, list(faces), pts)
    return far <= max(STAND_OFF * size, STAND_OFF_MIN / space.k)


def simplify_light(ob, limits, slack=0.15, space=None, whole=True):
    """Replace the light's faces with fewer, simpler polygons: the whole lamp
    as one outline at its front where that covers it (whole_outline), else
    each flat group of faces as one rectangle or convex outline (see
    simple_outlines). An outline is only used where it stays on the faces
    it replaces (_on_faces). A lens of a few flat facets meeting at a crease
    (faceted) keeps a polygon per facet (3.1). Every lens is simplified on its own
    (lens_groups): separate heads side by side, like a traffic advisor's,
    keep a polygon each and are never joined into one across the gaps
    between them. Returns (faces before, after)."""
    if ob.type != 'MESH' or not ob.data.polygons:
        return 0, 0
    me = ob.data
    before = len(me.polygons)
    if FACE_COLOR_ATTR in me.attributes:
        return before, before                       # coloured faces: keep them
    if space is None:
        from .gamedata import GameSpace
        space = GameSpace.from_scene(bpy.context.scene)
    mw = ob.matrix_world
    lenses = lens_groups(me, to_game=lambda co: space.to_game(mw @ co))
    if len(lenses) < 2:
        if faceted(me):
            shapes = []                             # a facet each: simple_outlines below
        else:
            if whole and before > 1:
                pts = whole_outline(ob, me, limits, space)
                if pts is not None and _on_faces(ob, me, range(before), pts, space):
                    _replace_mesh(ob, pts, [list(range(len(pts)))])
                    return before, 1
            shapes = [s for s in facing_outlines(me, limits)
                      if _on_faces(ob, me, s[1], s[0], space)]
    else:
        shapes = []
        for lens in lenses:
            if len(lens) < 2 or faceted(me, lens):
                continue                            # simple_outlines below
            pts = whole_outline(ob, me, limits, space, faces=lens) if whole else None
            if pts is not None and _on_faces(ob, me, lens, pts, space):
                shapes.append((pts, lens))
                continue
            shapes += [s for s in facing_outlines(me, limits, faces=lens)
                       if _on_faces(ob, me, s[1], s[0], space)]
    taken = {f for _pts, group in shapes for f in group}
    shapes += [s for s in simple_outlines(me, limits, slack,
                                          faces=[f for f in range(before) if f not in taken])
               if _on_faces(ob, me, s[1], s[0], space)]
    if not shapes:
        return before, before
    replaced = {f for _pts, group in shapes for f in group}
    verts, faces, vmap = [], [], {}
    for p in me.polygons:
        if p.index in replaced:
            continue
        idx = []
        for v in p.vertices:
            if v not in vmap:
                vmap[v] = len(verts)
                verts.append(me.vertices[v].co.copy())
            idx.append(vmap[v])
        faces.append(idx)
    for pts, _group in shapes:
        base = len(verts)
        verts += pts
        faces.append(list(range(base, base + len(pts))))
    _replace_mesh(ob, verts, faces)
    return before, len(ob.data.polygons)


# ---------------------------------------------------------------------------
# Corona placement
# ---------------------------------------------------------------------------

def polygon_centre(ob):
    """Area centre of the light's polygons (world), or None."""
    if ob.type != 'MESH' or not ob.data.polygons:
        return None
    mw = ob.matrix_world
    co, faces = _world_mesh(ob)
    total, acc = 0.0, Vector()
    for f in faces:
        pts = [co[i] for i in f]
        a = area(pts)
        acc += (sum(pts, Vector()) / len(pts)) * a
        total += a
    if total <= 1e-18:
        return mw @ (sum((v.co for v in ob.data.vertices), Vector()) / len(ob.data.vertices))
    return acc / total


def move_origin(ob, world_point):
    """Put the light's origin (its corona) at world_point; the polygons and
    any children stay where they are."""
    local = ob.matrix_world.inverted_safe() @ world_point
    if local.length < 1e-9:
        return False
    if ob.type == 'MESH':
        if ob.data.users > 1:                       # linked duplicate: own mesh
            ob.data = ob.data.copy()
        ob.data.transform(Matrix.Translation(-local))
        ob.data.update()
    kids = [(c, c.matrix_world.copy()) for c in ob.children]
    ob.matrix_world = ob.matrix_world @ Matrix.Translation(local)
    for c, mw in kids:
        c.matrix_world = mw
    return True


def place_corona(ob, space, frame=None, inside=None, depth=None):
    """Corona to the middle of all the light's polygons and, with 'Corona
    Inside' on, depth game units behind them (into the model, against the way
    the lamp shines). Returns the world point or None."""
    c = polygon_centre(ob)
    if c is None:
        return None
    ls = ob.light_settings
    inside = ls.corona_inside if inside is None else inside
    depth = ls.corona_depth if depth is None else depth
    if inside and depth > 0.0:
        from .features import game_dir_to_world, light_direction
        d, _kind = light_direction(ob, space, frame)
        w = game_dir_to_world(space, d)
        if w.length > 1e-12:
            c = c - w.normalized() * space.length_to_blender(depth)
    move_origin(ob, c)
    return c


# ---------------------------------------------------------------------------
# Auto corona size. The game draws a corona the same size on screen however
# far the camera is (em4.exe 0x46b894 - 0x46b9b3: the sprite's half size is
# Corona Size x the camera's distance x 0.0004), so the size is how big the
# lamp's glow looks at any distance. 2.8: sized per kind of lamp (losiii's
# sizes): light bar lamps about 15, side lamps 10, markers from 9, head and
# tail lights 12 to 15, never over CORONA_AUTO_MAX. Each kind's size is for
# its usual lamp and grows with the square root of the lamp's size. The
# usual lamp sizes (box: the square root of the two longest sides of the
# box round the polygons multiplied, game units) are measured: light bar,
# side and marker lamps on losiii's KME engine and truck (the medians of
# their 30 bar, 32 side and 38 marker lamps, whose coronas losiii set to
# 15, 10 and 7 there), head and tail lights over the 11,292 head and 5,160
# brake lamps of 17 mods (em4tests/em4re/corona_sizes.py). Blinkers count
# as tail lights (mods: box 5.4, close to the brake lights' 6.0).
# ---------------------------------------------------------------------------

CORONA_AUTO_MAX = 25.0
SIDE_FACING = 0.7           # a warning lamp facing at least this much sideways is a side lamp
# kind: (size for the usual lamp, the usual lamp's box, smallest, largest)
CORONA_ROLES = {
    'BAR': (15.0, 7.7, 10.0, 25.0),       # warning lamps of a light bar, front / back
    'SIDE': (10.0, 7.3, 10.0, 25.0),      # warning lamps on the vehicle's sides
    'MARKER': (9.0, 2.9, 9.0, 25.0),      # markers, clearance lamps (standard lights), traffic lights
    'HEAD': (13.5, 9.6, 12.0, 15.0),      # headlights
    'TAIL': (13.5, 6.0, 12.0, 15.0),      # tail / brake lights, blinkers
}
CORONA_ROLE_NAMES = {'BAR': "light bar", 'SIDE': "side", 'MARKER': "marker",
                     'HEAD': "headlight", 'TAIL': "tail light"}
_TYPE_ROLE = {'0': 'MARKER', '1': 'TAIL', '3': 'HEAD', '5': 'MARKER', '6': 'MARKER',
              '7': 'MARKER', '8': 'TAIL', '9': 'TAIL'}


def corona_role_of_type(lighttype):
    """The kind of lamp a light type is for Auto Corona Size; 'BAR' for the
    warning lights (blue and special lights), which are side lamps when they
    face sideways (features.corona_role)."""
    return _TYPE_ROLE.get(str(lighttype), 'BAR')


def lamp_box_size(obs, space):
    """Size of a lamp (its lights' polygons together) in game units: the
    square root of its box's two longest sides multiplied - the size of its
    front. None when it has no polygons."""
    if not isinstance(obs, (list, tuple)):
        obs = [obs]
    pts = []
    for ob in obs:
        if ob is None or ob.type != 'MESH' or not ob.data.polygons:
            continue
        mw = ob.matrix_world
        me = ob.data
        pts += [space.to_game(mw @ me.vertices[v].co)
                for v in {v for p in me.polygons for v in p.vertices}]
    if len(pts) < 3:
        return None
    ext = sorted((max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)),
                 reverse=True)
    return math.sqrt(max(ext[0], 0.0) * max(ext[1], 0.0))


def auto_corona_size(obs, space, role='BAR'):
    """Corona Size for a lamp (one light or the lights of one lamp) of a
    kind (CORONA_ROLES) from its size: the kind's size for its usual lamp,
    with the square root of the lamp's size, within the kind's smallest and
    largest (never over CORONA_AUTO_MAX); the kind's size without polygons."""
    size, usual, lo, hi = CORONA_ROLES.get(role, CORONA_ROLES['BAR'])
    box = lamp_box_size(obs, space)
    if box is not None:
        size *= math.sqrt(max(box, 0.0) / usual)
    return round(min(max(size, lo), hi, CORONA_AUTO_MAX), 1)
