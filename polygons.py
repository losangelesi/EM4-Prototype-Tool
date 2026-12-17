# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Turns the faces of a light mesh into polygons the game can draw.
#
# The game draws every light polygon as a triangle fan from its first point,
# so a polygon must be flat and convex or parts of it are drawn wrong or not
# at all. Light meshes on rounded bodywork (beacons, curved light bars, faces
# copied from the model) are neither, so each face is:
#
#   1. pushed out of the model by Polygon Offset. Faces that meet smoothly
#      (less than Smooth Angle) share one averaged normal at their common
#      corners, so they stay joined - pushing each face along its own normal
#      opened gaps between them (the "dashed ring" around round lights).
#   2. kept as one polygon only if it is flat, convex and has at most
#      Max Points; otherwise it is triangulated and the triangles are merged
#      back into the largest flat, convex pieces allowed.
#   3. dropped if it is too small to be seen.
#
# Export and the live preview both use this, so the viewport shows exactly
# the polygons that end up in the game.

import math

from mathutils import Vector

FACE_COLOR_ATTR = "em4_polycolor"
GAME_LIMITS_PROP = "em4_game_limits"   # [points, polygons] the imported light used
KEEP_FACE_ATTR = "em4_gameface"   # 1 on faces read from a game file: written back whole
KEEP_MAX_POINTS = 32
REFLEX_TOLERANCE = 0.2   # sin of the largest allowed inward bend (~11 degrees)


class Limits:
    def __init__(self, max_points=8, max_polys=8, flatness=0.02,
                 smooth_angle=math.radians(60.0), min_size=0.1):
        self.max_points = max(3, int(max_points))
        self.max_polys = max(1, int(max_polys))
        self.flatness = max(0.0, float(flatness))
        self.smooth_angle = float(smooth_angle)
        self.min_size = max(0.0, float(min_size))      # game units

    @classmethod
    def from_scene(cls, scene):
        s = getattr(scene, "em4_lights", None)
        if s is None:
            return cls()
        return cls(s.max_points, s.max_polys, s.flatness, s.smooth_angle, s.min_poly_size)

    def key(self):
        return (self.max_points, self.max_polys, round(self.flatness, 6),
                round(self.smooth_angle, 6), round(self.min_size, 6))

    def for_object(self, ob):
        """These limits, raised to what the game file this light was imported
        from already used (GAME_LIMITS_PROP: [points, polygons]). Stock
        lights have polygons of up to 15 points and up to 44 polygons; the
        game draws them, so an unchanged imported light is written back
        as it was instead of being split."""
        got = ob.get(GAME_LIMITS_PROP) if ob is not None else None
        if got is None or len(got) != 2:
            return self
        pts, polys = int(got[0]), int(got[1])
        if pts <= self.max_points and polys <= self.max_polys:
            return self
        return Limits(max(self.max_points, min(pts, 32)), max(self.max_polys, min(polys, 64)),
                      self.flatness, self.smooth_angle, self.min_size)


class PolyStats:
    def __init__(self):
        self.faces = 0
        self.polygons = 0
        self.split_faces = 0
        self.skipped_faces = 0
        self.max_points = 0


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def newell(pts):
    n = Vector((0.0, 0.0, 0.0))
    for i in range(len(pts)):
        a = pts[i]
        b = pts[(i + 1) % len(pts)]
        n.x += (a.y - b.y) * (a.z + b.z)
        n.y += (a.z - b.z) * (a.x + b.x)
        n.z += (a.x - b.x) * (a.y + b.y)
    return n


def area(pts):
    return newell(pts).length * 0.5


def _plane_axes(normal):
    n = normal.normalized() if normal.length > 1e-12 else Vector((0, 0, 1))
    a = Vector((1, 0, 0)) if abs(n.x) < 0.9 else Vector((0, 1, 0))
    u = n.cross(a).normalized()
    v = n.cross(u)
    return u, v


def is_convex_2d(pts2d):
    """True for a simple, (nearly) convex outline. Slight bends (as found in
    many game files) are allowed; dents, bow-ties and double windings not."""
    n = len(pts2d)
    if n < 3:
        return False
    area2 = 0.0
    for i in range(n):
        ax, ay = pts2d[i]
        bx, by = pts2d[(i + 1) % n]
        area2 += ax * by - bx * ay
    if abs(area2) < 1e-12:
        return False
    sign = 1.0 if area2 > 0 else -1.0
    turning = 0.0
    for i in range(n):
        ax, ay = pts2d[i]
        bx, by = pts2d[(i + 1) % n]
        cx, cy = pts2d[(i + 2) % n]
        e1x, e1y = bx - ax, by - ay
        e2x, e2y = cx - bx, cy - by
        l1 = math.hypot(e1x, e1y)
        l2 = math.hypot(e2x, e2y)
        if l1 < 1e-12 or l2 < 1e-12:
            continue
        cr = (e1x * e2y - e1y * e2x) / (l1 * l2)
        dot = (e1x * e2x + e1y * e2y) / (l1 * l2)
        if cr * sign < -REFLEX_TOLERANCE:
            return False
        turning += math.atan2(cr, dot)
    return abs(abs(turning) - 2.0 * math.pi) < 0.5


def is_convex(pts):
    n = newell(pts)
    if n.length < 1e-15:
        return False
    u, v = _plane_axes(n)
    return is_convex_2d([(p.dot(u), p.dot(v)) for p in pts])


def is_flat(pts, tolerance):
    """Largest distance from the polygon's plane <= tolerance * its size."""
    if len(pts) <= 3:
        return True
    n = newell(pts)
    if n.length < 1e-15:
        return False
    n.normalize()
    c = sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)
    size = max((p - c).length for p in pts) * 2.0
    if size <= 0.0:
        return False
    dev = max(abs((p - c).dot(n)) for p in pts)
    return dev <= tolerance * size


def _dedupe(idx, co):
    out = []
    for i in idx:
        if out and (co[out[-1]] - co[i]).length < 1e-9:
            continue
        out.append(i)
    while len(out) > 1 and (co[out[0]] - co[out[-1]]).length < 1e-9:
        out.pop()
    return out


FAN_BEND = 15.0         # degrees a fan triangle may tilt from the polygon's plane


def fan_bend(pts):
    """Largest angle (degrees) between the polygon's normal and the normal of
    one of the triangles the game draws (a fan from the first point); 180
    for a triangle facing the other way."""
    n = newell(pts)
    if n.length < 1e-15:
        return 180.0
    n.normalize()
    worst = 0.0
    p0 = pts[0]
    for i in range(1, len(pts) - 1):
        t = (pts[i] - p0).cross(pts[i + 1] - p0)
        if t.length < 1e-15:
            continue
        worst = max(worst, math.degrees(n.angle(t.normalized())))
    return worst


def _good(idx, co, limits):
    """One game polygon is enough: few enough points, convex, and flat - or
    only bent so little that the game's fan shows it as it is (stock models
    are full of such quads; splitting them would only cost polygons)."""
    pts = [co[i] for i in idx]
    if len(idx) > limits.max_points or len(set(idx)) != len(idx) or not is_convex(pts):
        return False
    return is_flat(pts, limits.flatness) or fan_bend(pts) <= FAN_BEND


def split_face(loop_verts, tris, co, limits):
    """Index lists of flat convex pieces covering one face (co: index -> point)."""
    verts = _dedupe(list(loop_verts), co)
    if len(verts) < 3:
        return []
    if _good(verts, co, limits):
        return [verts]

    polys = [list(t) for t in tris if len(set(t)) == 3]
    merged = True
    while merged:
        merged = False
        for i in range(len(polys)):
            p = polys[i]
            edges = {(p[k], p[(k + 1) % len(p)]) for k in range(len(p))}
            for j in range(i + 1, len(polys)):
                q = polys[j]
                if len(p) + len(q) - 2 > limits.max_points:
                    continue
                shared = None
                for k in range(len(q)):
                    e = (q[(k + 1) % len(q)], q[k])      # q's edge, reversed
                    if e in edges:
                        shared = e
                        break
                if shared is None:
                    continue
                a, b = shared                           # p: a->b, q: b->a
                ip = p.index(b)
                p2 = p[ip:] + p[:ip]                    # b ... a
                iq = q.index(a)
                q2 = q[iq:] + q[:iq]                    # a ... b
                cand = p2 + q2[1:-1]
                if not _good(cand, co, limits):
                    continue
                polys[i] = cand
                del polys[j]
                merged = True
                break
            if merged:
                break
    return polys


# ---------------------------------------------------------------------------
# Normal offset with smooth groups
# ---------------------------------------------------------------------------

def corner_normals(me, face_normals, smooth_angle):
    """{(vertex, face): unit normal}. Faces meeting at an edge at less than
    smooth_angle share an averaged normal at that edge's corners."""
    parent = {}

    def find(x):
        root = x
        while parent.get(root, root) != root:
            root = parent[root]
        while parent.get(x, x) != root:
            parent[x], x = root, parent[x]
        return root

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    edge_faces = {}
    for p in me.polygons:
        vs = p.vertices
        for i in range(len(vs)):
            a, b = vs[i], vs[(i + 1) % len(vs)]
            edge_faces.setdefault((a, b) if a < b else (b, a), []).append(p.index)

    cos_limit = math.cos(smooth_angle)
    for (a, b), faces in edge_faces.items():
        if len(faces) != 2:
            continue
        f1, f2 = faces
        n1, n2 = face_normals[f1], face_normals[f2]
        if n1 is None or n2 is None or n1.dot(n2) < cos_limit:
            continue
        union((a, f1), (a, f2))
        union((b, f1), (b, f2))

    sums = {}
    for p in me.polygons:
        n = face_normals[p.index]
        if n is None:
            continue
        for v in p.vertices:
            r = find((v, p.index))
            sums[r] = sums.get(r, Vector((0.0, 0.0, 0.0))) + n
    out = {}
    for p in me.polygons:
        fn = face_normals[p.index]
        if fn is None:
            continue
        for v in p.vertices:
            s = sums.get(find((v, p.index)))
            out[(v, p.index)] = s.normalized() if s is not None and s.length > 1e-9 else fn
    return out


def kept_faces(me):
    """Faces imported from a game file (KEEP_FACE_ATTR): the game drew them as
    they are, however bent, so they are written back whole."""
    attr = me.attributes.get(KEEP_FACE_ATTR)
    if attr is None or attr.domain != 'FACE' or attr.data_type not in ('INT', 'BOOLEAN', 'INT8'):
        return None
    return [bool(d.value) for d in attr.data]


def face_colors(me):
    attr = me.attributes.get(FACE_COLOR_ATTR)
    if attr is None or attr.domain != 'FACE' or attr.data_type != 'INT':
        return None
    return [d.value & 0xFFFFFFFF for d in attr.data]


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------

def world_polygons(me, matrix_world, normal_offset, space, limits, stats=None):
    """[(world points, colour or None)] for the faces of a light mesh.

    normal_offset is in game units; space converts lengths (GameSpace)."""
    if stats is None:
        stats = PolyStats()
    mw = matrix_world
    nmat = mw.to_3x3().inverted_safe().transposed()
    flip = mw.determinant() < 0.0
    offset = space.length_to_blender(normal_offset)
    world = [mw @ v.co for v in me.vertices]

    face_n = []
    for p in me.polygons:
        n = nmat @ p.normal
        face_n.append(n.normalized() if n.length > 1e-12 else None)
    cn = corner_normals(me, face_n, limits.smooth_angle) if offset != 0.0 else {}

    me.calc_loop_triangles()
    tris_by_face = {}
    for t in me.loop_triangles:
        tris_by_face.setdefault(t.polygon_index, []).append(tuple(t.vertices))
    colors = face_colors(me)
    keep = kept_faces(me)
    min_area = space.length_to_blender(limits.min_size) ** 2

    out = []
    for p in me.polygons:
        stats.faces += 1
        if face_n[p.index] is None:
            stats.skipped_faces += 1
            continue
        if offset != 0.0:
            co = {v: world[v] + cn[(v, p.index)] * offset for v in p.vertices}
        else:
            co = {v: world[v] for v in p.vertices}
        whole = _dedupe(list(p.vertices), co) if keep and keep[p.index] else None
        if whole and 3 <= len(whole) <= KEEP_MAX_POINTS:
            pieces = [whole]
        else:
            pieces = split_face(p.vertices, tris_by_face.get(p.index, []), co, limits)
        if len(pieces) != 1 or len(pieces[0]) != len(p.vertices):
            stats.split_faces += 1
        color = (colors[p.index] if colors else 0) or None
        for piece in pieces:
            pts = [co[i] for i in piece]
            if flip:
                pts.reverse()
            if area(pts) < min_area or not all(math.isfinite(c) for q in pts for c in q):
                stats.skipped_faces += 1
                continue
            out.append((pts, color))
            stats.max_points = max(stats.max_points, len(pts))
    stats.polygons += len(out)
    return out


def object_polygons(ob, depsgraph, space, limits, apply_modifiers=True, stats=None):
    """world_polygons() for a light object (handles the temporary mesh)."""
    ls = ob.light_settings
    ob_eval = ob.evaluated_get(depsgraph) if apply_modifiers else ob.original
    try:
        me = ob_eval.to_mesh()
    except RuntimeError:
        return []
    if me is None:
        return []
    try:
        return world_polygons(me, ob_eval.matrix_world.copy(), ls.poly_offset, space, limits, stats)
    finally:
        ob_eval.to_mesh_clear()


def _centre(poly):
    pts = poly[0]
    return sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)


def group_polygons(polys, size, anchor=None):
    """Split a light's polygons into as few groups of at most `size` as
    possible, of even size, each made of polygons lying next to each other
    (so every extra light covers one patch of the light, not scattered
    pieces). The group nearest `anchor` (the corona) comes first; it is the
    one written with the corona and radiation. Polygon order inside a group
    is kept."""
    size = max(1, int(size))
    if len(polys) <= size:
        return [list(polys)]
    centres = [_centre(p) for p in polys]

    def split(idx, n_groups):
        if n_groups <= 1:
            return [sorted(idx)]
        # cut across the longest side of the patch
        lo = Vector(tuple(min(centres[i][k] for i in idx) for k in range(3)))
        hi = Vector(tuple(max(centres[i][k] for i in idx) for k in range(3)))
        axis = max(range(3), key=lambda k: hi[k] - lo[k])
        order = sorted(idx, key=lambda i: (centres[i][axis], i))
        left_groups = n_groups // 2
        cut = int(round(len(order) * left_groups / n_groups))
        return split(order[:cut], left_groups) + split(order[cut:], n_groups - left_groups)

    n = (len(polys) + size - 1) // size
    groups = [g for g in split(list(range(len(polys))), n) if g]
    if anchor is not None:
        first = min(range(len(groups)), key=lambda g: min(
            (centres[i] - anchor).length for i in groups[g]))
        groups.insert(0, groups.pop(first))
    return [[polys[i] for i in g] for g in groups]
