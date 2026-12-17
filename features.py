# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Tools for lighting complex vehicles: flash patterns (with Multi-Flash),
# the Light Manager list, automatic radiation from the light's direction,
# linked mirror pairs and the light bar builder.

import math

import bpy
from bpy.app.handlers import persistent
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty,
                       StringProperty)
from mathutils import Matrix, Vector

from . import gamedata, preview
from .properties import alert_label
from .polygons import is_convex
from .properties import (
    exi_collection, select_new,
    LAMP_SPOT, MAX_FLASHES, OFFSET_CYCLE, RAD_MAX_CORNERS, RAD_MIN_CORNERS, RADIATION_TAG,
    SRC_ANGLE, SRC_FACES, bright_problem, burst_problem, cycle_seconds, double_radiation,
    duty_for_limit,
    GROUP_ITEMS, PATTERN_ITEMS, PATTERN_SPEC, pattern_name, pattern_timing,
    BURST_SHAPES, flash_lines,
    limit_for_duty, radiation_pieces, radiation_points, set_extra_flashes,
    MIN_DUTY, STEADY_FREQ, burst_count, flash_brightness, set_flash_frequency, set_flash_limit,
    set_flash_offset,
    LIGHTMAP_INFO, LIGHTMAP_ORDER, lightmap_info, radiation_problem, texture_name,
)


def _space(context):
    return gamedata.GameSpace.from_scene(context.scene)


def _is_light(ob):
    return (ob is not None and ob.type in {'MESH', 'EMPTY'} and ob.light_settings.enable
            and not ob.get(RADIATION_TAG))


def _selected_lights(context):
    return [ob for ob in context.selected_editable_objects if _is_light(ob)]


# ---------------------------------------------------------------------------
# Flash patterns
# ---------------------------------------------------------------------------

# PATTERN_ITEMS, PATTERN_SPEC and GROUP_ITEMS live in properties (a light
# keeps its preset pattern)
_PATTERN = {k: pattern_timing(k)[:4] for k in PATTERN_SPEC}
_PATTERN_GAP = {k: pattern_timing(k)[4] for k in PATTERN_SPEC}


def cluster_lamps(lights, space):
    """Group lights whose coronas sit at the same spot (one lamp: the lit light
    and its parts). Keeps the order of lights."""
    lamps = []
    for ob in lights:
        g = space.to_game(ob.matrix_world.translation)
        for lamp in lamps:
            if (lamp[1] - g).length <= LAMP_SPOT:
                lamp[0].append(ob)
                break
        else:
            lamps.append(([ob], g))
    return [(obs, g) for obs, g in lamps]


def _row_axis(points):
    """0 (front / back) or 1 (left / right): the game axis the lamps spread along."""
    if len(points) < 2:
        return 1
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    return 1 if (max(ys) - min(ys)) >= (max(xs) - min(xs)) else 0


def auto_gap(limit, flashes, room=0.45):
    """Flash Gap for a Multi-Flash: clearly longer than one flash, the whole
    burst within room (part of a cycle: half for patterns with two groups)."""
    duty = duty_for_limit(limit)
    if flashes <= 1:
        return 0.16
    gap = duty * 1.6
    if (flashes - 1) * gap + duty > room:
        gap = max(duty * 1.15, (room - duty) / (flashes - 1))
    return min(max(gap, 0.02), 0.45)


def led_triple(freq, offs, short_limit=0.98):
    """The two further flashes of an LED triple: a second short flash, then a
    longer one (about twice as long), with a dark gap as long as a short
    flash before each. [(freq, offset, limit)] - a later flash has a smaller offset."""
    ds = duty_for_limit(short_limit)
    dl = min(1.9 * ds, 0.25)
    c2 = 2.0 * ds                          # dark as long as a short flash between them
    c3 = c2 + ds / 2 + ds + dl / 2
    return [(freq, (offs - c2 * OFFSET_CYCLE) % OFFSET_CYCLE, short_limit),
            (freq, (offs - c3 * OFFSET_CYCLE) % OFFSET_CYCLE, limit_for_duty(dl))]


def shaped_flashes(freq, offs, shape, short_limit=0.0):
    """[(freq, offset, limit)] of a burst given as [(start ms, on ms)] from
    the burst's start; the first is the light's own flash. short_limit > 0
    sets the first flash's limit and scales the others with it."""
    cyc = cycle_seconds(freq)
    scale = 1.0
    if short_limit > 0.0:
        scale = duty_for_limit(short_limit) * cyc * 1000.0 / shape[0][1]
    c0 = (shape[0][0] + shape[0][1] / 2.0) * scale
    out = []
    for start, on in shape:
        c = (start + on / 2.0) * scale
        dt = (c - c0) / 1000.0 / cyc            # part of a cycle after the first flash
        out.append((freq, round((offs - dt * OFFSET_CYCLE) % OFFSET_CYCLE, 4),
                    round(limit_for_duty(on * scale / 1000.0 / cyc), 4)))
    return out


def auto_group(g, pos, rank, centre_tol=3.0):
    """Group (0 / 1) of a lamp at game position g among lamps at pos, for
    'Auto' grouping: left / right of the centre line when the lamps are on
    both sides, else front / back of the middle of the lamps, else every
    other lamp along the row."""
    left = any(p.y > centre_tol for p in pos)
    right = any(p.y < -centre_tol for p in pos)
    if left and right and abs(g.y) > centre_tol:
        return 0 if g.y > 0.0 else 1
    xs = [p.x for p in pos]
    mid = (max(xs) + min(xs)) * 0.5
    if max(xs) - min(xs) > 2.0 * centre_tol and abs(g.x - mid) > centre_tol:
        return 0 if g.x > mid else 1
    return rank % 2


def auto_group_kind(pos, centre_tol=3.0):
    """'SIDE', 'FRONT_BACK' or 'ORDER': what 'Auto' grouping goes by."""
    if any(p.y > centre_tol for p in pos) and any(p.y < -centre_tol for p in pos):
        return 'SIDE'
    xs = [p.x for p in pos]
    if xs and max(xs) - min(xs) > 2.0 * centre_tol:
        return 'FRONT_BACK'
    return 'ORDER'


def apply_pattern(lamps, space, pattern, groups='SIDE', frequency=0.0, limit=0.0,
                  base_offset=0.0, centre_tol=3.0):
    """Set the timing of lamps (lists of light objects, each list one lamp)
    to a pattern. base_offset: part of a cycle. Returns [(lamp, group, offset)]."""
    freq0, flashes, limit0, two = _PATTERN[pattern]
    freq = frequency if frequency > 0.0 else freq0
    lim = limit if limit > 0.0 else limit0
    gap = (_PATTERN_GAP.get(pattern) if not limit > 0.0 else 0.0) \
        or auto_gap(lim, flashes, 0.45 if two else 0.9)
    pos = [sum((space.to_game(o.matrix_world.translation) for o in lamp), Vector()) / len(lamp)
           for lamp in lamps]
    axis = _row_axis(pos)
    order = sorted(range(len(lamps)), key=lambda i: (pos[i][axis], pos[i][1 - axis]))
    rank = {i: r for r, i in enumerate(order)}
    out = []
    for i, lamp in enumerate(lamps):
        g = pos[i]
        if pattern == 'CHASE':
            # one after another along the row (a later flash has a smaller offset)
            grp, frac = rank[i], -rank[i] / max(len(lamps), 1)
        elif two:
            if groups == 'AUTO':
                grp = auto_group(g, pos, rank[i], centre_tol)
            elif groups == 'SIDE':
                grp = 0 if g.y > centre_tol else 1 if g.y < -centre_tol else rank[i] % 2
            elif groups == 'FRONT_BACK':
                grp = 0 if g.x > centre_tol else 1 if g.x < -centre_tol else rank[i] % 2
            else:
                grp = rank[i] % 2
            frac = 0.5 * grp
        else:
            grp, frac = 0, 0.0
        offs = round(((frac + base_offset) % 1.0) * OFFSET_CYCLE, 4)
        for ob in lamp:
            ls = ob.light_settings
            ls.flashfreq = freq
            ls.flashoffs = offs
            ls.intensitylimit = lim
            if freq > 0.0:
                ls.capint = True        # the limit only works with Cap Intensity on
            if pattern in BURST_SHAPES:
                fl = shaped_flashes(freq, offs, BURST_SHAPES[pattern],
                                    limit if limit > 0.0 else 0.0)
                ls.intensitylimit = fl[0][2]
                set_extra_flashes(ls, fl[1:])
                ls.burst_custom = True
                ls.flash_burst = str(min(len(fl), 4))
            else:
                ls.burst_custom = False
                ls.flash_burst = str(flashes)
                ls.burst_gap = gap
        out.append((lamp, grp, offs))
    return out


class EM4_OT_flash_pattern(bpy.types.Operator):
    """Give the selected lights a flash pattern: all together, wig-wag, double / triple / quad flash, LED triple (2 short + 1 long), chase or an FAA aircraft pattern. Lights at the same spot are one lamp and flash together"""
    bl_idname = "em4.flash_pattern"
    bl_label = "Flash Pattern"
    bl_options = {'REGISTER', 'UNDO'}

    pattern: EnumProperty(name="Pattern", items=PATTERN_ITEMS, default='WIGWAG')
    groups: EnumProperty(name="Groups", items=GROUP_ITEMS, default='SIDE')
    frequency: FloatProperty(name="Frequency", default=0.0, min=0.0, max=20.0,
                             description="Flash Frequency: one cycle takes 2 / frequency "
                                         "seconds (0 = the pattern's own)")
    limit: FloatProperty(name="Intensity Limit", default=0.0, min=0.0, max=0.99,
                         description="Higher = shorter flashes (0 = the pattern's own; LED "
                                     "triple: the short flashes)")
    base_offset: FloatProperty(name="Start Offset", default=0.0, min=0.0, max=1.0,
                               description="Shift the whole pattern in time (parts of a cycle) "
                                           "- e.g. to run against another group of lights")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(_selected_lights(context))

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "pattern")
        sub = layout.column()
        sub.active = _PATTERN[self.pattern][3]
        sub.prop(self, "groups")
        layout.prop(self, "frequency")
        layout.prop(self, "limit")
        layout.prop(self, "base_offset")
        f = self.frequency or _PATTERN[self.pattern][0]
        if f > 0.0:
            layout.label(text="%.0f cycles a minute (%.2f s each)" % (60.0 / cycle_seconds(f),
                                                                     cycle_seconds(f)))
        draw_pattern_source(layout, self.pattern)

    def execute(self, context):
        from .operators import one_radiation_per_lamp
        space = _space(context)
        lights = _selected_lights(context)
        lamps = [obs for obs, _g in cluster_lamps(lights, space)]
        apply_pattern(lamps, space, self.pattern, self.groups, self.frequency, self.limit,
                      self.base_offset)
        # the parts of a lamp share the timing now: only one of them radiates
        rad = [o for lamp in lamps for o in lamp if o.light_settings.radiate]
        quiet = one_radiation_per_lamp(context, rad, space) if rad else []
        _mark_pattern(lamps, self.pattern, self.groups, self.frequency or self.limit
                      or self.base_offset)
        msg = "%s on %d lamp%s (%d lights)" % (
            pattern_name(self.pattern), len(lamps),
            "" if len(lamps) == 1 else "s", len(lights))
        if quiet:
            msg += ". Radiation off on %d extra part%s" % (len(quiet), "" if len(quiet) == 1 else "s")
        self.report({'INFO'}, msg)
        preview._tag_redraw()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Body lighting: several lamps around the vehicle set up in one go
# ---------------------------------------------------------------------------

BODY_KINDS = [
    ('MARKER', "DOT Marker",
     "Clearance / side marker lights (US FMVSS 108): amber on the front half of the vehicle, "
     "red on the rear half, steady, shown at night"),
    ('HEAD', "Headlight", "Head lights: Head Light type, white, steady, radiation ahead"),
    ('BRAKE', "Brake Light", "Brake lights: Brake Light type, red, steady"),
    ('EMERGENCY', "Emergency Pattern",
     "Emergency lights (Blue Light type, colours kept) with a flash pattern. Left / right or "
     "front / back is found from where the lamps are: one side 0.0, the other 1.0"),
]
_AMBER = (1.0, 0.55, 0.0)
_RED = (1.0, 0.0, 0.0)


def body_lamps(context, space=None):
    """(selected lights, their lamps) when they are at two or more spots, else None."""
    lights = _selected_lights(context)
    if len(lights) < 2:
        return None
    space = space or _space(context)
    lamps = [obs for obs, _g in cluster_lamps(lights, space)]
    return (lights, lamps) if len(lamps) >= 2 else None


def _steady(ls):
    ls.flashfreq = 0.0
    ls.flashoffs = 0.0
    ls.burst_custom = False
    ls.flash_burst = '1'
    set_extra_flashes(ls, [])
    ls.use_pattern = False


class EM4_OT_body_lighting(bpy.types.Operator):
    """Set up the selected lights (one or more lamps) as body lighting: DOT markers, headlights, brake lights or an emergency flash pattern that finds left / right or front / back by itself"""
    bl_idname = "em4.body_lighting"
    bl_label = "Body Lighting"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(name="Lights", items=BODY_KINDS, default='EMERGENCY')
    pattern: EnumProperty(name="Pattern", items=PATTERN_ITEMS, default='LAFD_TRIPLE')
    groups: EnumProperty(name="Groups", items=GROUP_ITEMS, default='AUTO')
    frequency: FloatProperty(name="Frequency", default=0.0, min=0.0, max=20.0,
                             description="Flash Frequency (0 = the pattern's own)")
    radiation: BoolProperty(name="Radiation", default=True,
                            description="Headlights: light the road ahead (one radiation per "
                                        "lamp)")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and len(_selected_lights(context)) >= 1

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "kind")
        if self.kind == 'EMERGENCY':
            layout.prop(self, "pattern")
            sub = layout.column()
            sub.active = _PATTERN[self.pattern][3]
            sub.prop(self, "groups")
            layout.prop(self, "frequency")
            draw_pattern_source(layout, self.pattern)
        elif self.kind == 'HEAD':
            layout.prop(self, "radiation")

    def execute(self, context):
        from .operators import apply_preset, one_radiation_per_lamp, _store_radiation
        space = _space(context)
        lights = _selected_lights(context)
        lamps = [obs for obs, _g in cluster_lamps(lights, space)]
        frame = ModelFrame.from_scene(context, space)
        msg = ""
        if self.kind == 'EMERGENCY':
            for ob in lights:
                ob.light_settings.lighttype = '2'
            apply_pattern(lamps, space, self.pattern, self.groups, self.frequency)
            _mark_pattern(lamps, self.pattern, self.groups, bool(self.frequency))
            pos = [sum((space.to_game(o.matrix_world.translation) for o in lamp), Vector())
                   / len(lamp) for lamp in lamps]
            way = self.groups if self.groups != 'AUTO' else auto_group_kind(pos)
            msg = "%s, %s" % (pattern_name(self.pattern), {
                'SIDE': "left / right 0.0 / 1.0", 'FRONT_BACK': "front / back 0.0 / 1.0",
                'ORDER': "every other lamp"}.get(way, way))
            rad = [o for lamp in lamps for o in lamp if o.light_settings.radiate]
            if rad:
                one_radiation_per_lamp(context, rad, space)
        else:
            front = back = 0
            for ob in lights:
                ls = ob.light_settings
                if self.kind == 'MARKER':
                    g = space.to_game(ob.matrix_world.translation)
                    ahead = g.x >= frame.centre.x
                    c = _AMBER if ahead else _RED
                    front += ahead
                    back += not ahead
                    ls.lighttype = '0'
                    ls.lightvis = '1'                 # at night
                    ls.lightcolor = c
                    ls.polygoncolor = c
                    ls.coronatex_name = "corona3_yellow.tga" if ahead else "corona3_red.tga"
                    from .shapes import auto_corona_size
                    ls.corona = auto_corona_size(ob, space, 'MARKER')
                    ls.showcorona = True
                    ls.radiate = False
                    _steady(ls)
                else:
                    ls.lighttype = '3' if self.kind == 'HEAD' else '1'
                    apply_preset(ls)
                    _steady(ls)
                    if ob.type == 'EMPTY':
                        ls.showpoly = False
                    if self.kind == 'HEAD':
                        ls.lightcolor = (1.0, 0.97, 0.9)
                        ls.radiate = False
            if self.kind == 'HEAD' and self.radiation:
                surface = ModelSurface(context, clear=True)
                for lamp in lamps:
                    ob = lamp[0]
                    pts, _desc, lm = radiation_shape(space, ob, frame, preset='HEAD_HALOGEN',
                                                     surface=surface)
                    _store_radiation(ob, ob.light_settings, pts)
                    ob.light_settings.lightmap_name = lm
                    ob.light_settings.radiate = True
            msg = dict((k, n) for k, n, _d in BODY_KINDS)[self.kind]
            if self.kind == 'MARKER':
                msg += ": %d amber (front), %d red (rear)" % (front, back)
        self.report({'INFO'}, "%s on %d lamps (%d lights)" % (msg, len(lamps), len(lights)))
        preview._tag_redraw()
        return {'FINISHED'}


BODY_SPACING = 20.0     # game units: lamps this far apart (the usual nearest one) are body lighting


def warning_lights(scene):
    """The scene's warning lights: the light types Auto Corona Size sizes as
    light bar or side lamps (blue and special lights)."""
    from .shapes import corona_role_of_type
    return [o for o in scene.objects
            if _is_light(o) and corona_role_of_type(o.light_settings.lighttype) == 'BAR']


def _faces_sideways(obs, space, frame):
    """True / False when the lamp's lens or face normals point sideways or
    not; None when its shape does not tell (corona-only lights, beacons)."""
    from .shapes import SIDE_FACING
    d, how = light_direction(obs[0], space, frame, parts=obs)
    if how not in ('NORMALS', 'LENS'):
        return None
    return abs(d.y) >= SIDE_FACING


def corona_role(obs, space, frame=None, others=None):
    """The kind of lamp Auto Corona Size sizes obs as (one light, or the
    lights of one lamp; shapes.CORONA_ROLES): by its light type, and a
    warning lamp facing sideways is a side lamp - unless a warning lamp
    facing front, back or up is within BODY_SPACING: then it is in a light
    bar (a roof bar's side and end lamps; losiii's KME engine: those sit
    6 - 13 game units from the bar's front / back lamps, its body side lamps
    over 100 from any other). others: the warning lights to look among
    (warning_lights of the scene when None)."""
    from .shapes import corona_role_of_type
    if not isinstance(obs, (list, tuple)):
        obs = [obs]
    role = corona_role_of_type(obs[0].light_settings.lighttype)
    if role != 'BAR' or not _faces_sideways(obs, space, frame):
        return role
    g = space.to_game(obs[0].matrix_world.translation)
    names = {o.name for o in obs}
    for o in (warning_lights(bpy.context.scene) if others is None else others):
        if o.name in names or o.type != 'MESH' or not o.data.polygons:
            continue
        if (space.to_game(o.matrix_world.translation) - g).length > BODY_SPACING:
            continue
        if _faces_sideways([o], space, frame) is False:
            return 'BAR'
    return 'SIDE'


def is_body_lighting(g, space):
    """True when lights selected together, or the lamps of a built
    emergency bar (2.7: also one built from both sides of the vehicle), are
    body lighting: their lamps spread over the vehicle (grille, corners,
    sides), the nearest other lamp of most of them more than BODY_SPACING
    away - not side by side in a light bar. Traffic advisors, turn signals
    and brake lights built as bars stay what they are."""
    if g is None or g.n < 2 or (g.bar_id is not None and g.kind != 'EMERGENCY'):
        return False
    pos = [space.to_game(r.matrix_world.translation) for r in g.reps]
    near = sorted(min((pos[i] - pos[j]).length for j in range(len(pos)) if j != i)
                  for i in range(len(pos)))
    return near[len(near) // 2] > BODY_SPACING


STAGGER_ORDERS = [
    ('AUTO', "Auto", "Along the vehicle's length or width, whichever the lamps spread over more"),
    ('FRONT_BACK', "Front to Back", "The front lamp first"),
    ('LEFT_RIGHT', "Left to Right", "The vehicle's left lamp first"),
    ('AROUND', "Around", "Round the vehicle, clockwise seen from above, from the front"),
]


def stagger_order(pos, order):
    """Indexes of the lamps at game positions pos in flash order."""
    n = len(pos)
    if order == 'AUTO':
        span = [max(p[i] for p in pos) - min(p[i] for p in pos) for i in (0, 1)]
        order = 'FRONT_BACK' if span[0] >= span[1] else 'LEFT_RIGHT'
    if order == 'FRONT_BACK':                       # game +x is the front
        return sorted(range(n), key=lambda i: (-pos[i].x, -pos[i].y))
    if order == 'LEFT_RIGHT':                       # game +y is the vehicle's left
        return sorted(range(n), key=lambda i: (-pos[i].y, -pos[i].x))
    c = sum(pos, Vector()) / n
    return sorted(range(n), key=lambda i: ((-math.atan2(pos[i].y - c.y, pos[i].x - c.x))
                                           % (2.0 * math.pi), i))


class EM4_OT_body_stagger(bpy.types.Operator):
    """Spread the flash start of the selected lamps evenly along the vehicle (front to back, left to right or round it): a chase or sequential pattern. All flashes of a lamp move together; frequency and flash length stay as they are"""
    bl_idname = "em4.body_stagger"
    bl_label = "Stagger Flashes"
    bl_options = {'REGISTER', 'UNDO'}

    order: EnumProperty(name="Order", items=STAGGER_ORDERS, default='AUTO')
    spread: FloatProperty(
        name="Spread", default=OFFSET_CYCLE, min=0.0, max=OFFSET_CYCLE,
        description="Flash Offset spread over the lamps: lamp k (of n) starts at Start + "
                    "Spread x k / n. 2.0 = one whole flash cycle (evenly round it), 1.0 = half")
    start: FloatProperty(name="Start", default=0.0, min=0.0, max=OFFSET_CYCLE,
                         description="Flash Offset of the first lamp")
    reverse: BoolProperty(name="Reverse", default=False, description="The other way round")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and len(_selected_lights(context)) >= 2

    def execute(self, context):
        space = _space(context)
        lamps = cluster_lamps(_selected_lights(context), space)
        if len(lamps) < 2:
            self.report({'ERROR'}, "Select lights at two or more spots")
            return {'CANCELLED'}
        idx = stagger_order([g for _obs, g in lamps], self.order)
        if self.reverse:
            idx.reverse()
        n = len(idx)
        steady = 0
        for k, i in enumerate(idx):
            for ob in lamps[i][0]:
                ls = ob.light_settings
                set_flash_offset(ls, (self.start + self.spread * k / n) % OFFSET_CYCLE)
                ls.use_pattern = False
            steady += all(o.light_settings.flashfreq <= STEADY_FREQ for o in lamps[i][0])
        msg = "Staggered %d lamps, Flash Offset %g to %g" % (
            n, round(self.start % OFFSET_CYCLE, 3),
            round((self.start + self.spread * (n - 1) / n) % OFFSET_CYCLE, 3))
        if steady:
            msg += " (%d steady lamp%s: no flashing to move)" % (steady, "" if steady == 1 else "s")
        self.report({'INFO'}, msg)
        preview._tag_redraw()
        return {'FINISHED'}


def draw_body_lighting(layout, context, boxed=True):
    """'Body Lighting' box: always shown in the light panel - the buttons work
    on every selected light (one lamp or many)."""
    lights = _selected_lights(context)
    space = _space(context)
    lamps = [obs for obs, _g in cluster_lamps(lights, space)]
    box = layout.box() if boxed else layout.column()
    head = box.row()
    if boxed:
        head.label(text="Body Lighting", icon='AUTO')
    head.label(text="%d lamp%s, %d light%s" % (len(lamps), "" if len(lamps) == 1 else "s",
                                               len(lights), "" if len(lights) == 1 else "s"))
    col = box.column(align=True)
    col.enabled = bool(lights)
    row = col.row(align=True)
    for kind, label in (('MARKER', "DOT Marker"), ('HEAD', "Headlight"), ('BRAKE', "Brake Light")):
        row.operator("em4.body_lighting", text=label).kind = kind
    op = col.operator("em4.body_lighting", text="Emergency Pattern", icon='SEQ_STRIP_DUPLICATE')
    op.kind = 'EMERGENCY'
    if len(lamps) >= 2:
        pos = [sum((space.to_game(o.matrix_world.translation) for o in lamp), Vector())
               / len(lamp) for lamp in lamps]
        way = auto_group_kind(pos)
        box.label(text={'SIDE': "Left / right found: one side 0.0, the other 1.0",
                        'FRONT_BACK': "Front / back found: front 0.0, back 1.0",
                        'ORDER': "In one line: every other lamp in turn"}[way], icon='INFO')
    elif lights:
        box.label(text="Select more lamps (Shift+click) to time them together", icon='INFO')
    ob = context.active_object
    if len(lights) >= 2 and _is_light(ob) and ob in lights:
        # the look of every selected lamp at once (each one can still be
        # changed on its own below)
        ls = ob.light_settings
        col = box.column(align=True)
        col.label(text="Every selected lamp:", icon='RESTRICT_SELECT_OFF')
        col.prop(ls, "edit_look_color")
        row = col.row(align=True)
        row.prop(ls, "edit_lightcolor", text="Light")
        row.prop(ls, "edit_polygoncolor", text="Polygon")
        col.prop(ls, "edit_corona")
        row = col.row(align=True)
        row.prop(ls, "edit_showcorona", text="Corona", toggle=True)
        row.prop(ls, "edit_showpoly", text="Polygon", toggle=True)
        row.prop(ls, "edit_radiate", text="Radiation", toggle=True)
        if len(lamps) >= 2:
            box.operator("em4.body_stagger", icon='SORTTIME')


def draw_pattern_source(layout, key):
    """The real timing behind a pattern, in short lines."""
    per_min, flashes, on_ms, step_ms, two = PATTERN_SPEC[key]
    col = layout.column(align=True)
    if per_min <= 0:
        col.label(text="Steady, no flashing", icon='INFO')
        return
    freq, _n, limit, _two, _gap = pattern_timing(key)
    cyc = cycle_seconds(freq)
    if key in BURST_SHAPES:
        shape = BURST_SHAPES[key]
        mins = [max(on, 1000.0 * duty_for_limit(0.99) * cyc) for _s, on in shape]
        col.label(text="%d a minute%s" % (per_min, ", sides in turn" if two else ""), icon='INFO')
        col.label(text=" + ".join("%d" % round(m) for m in mins) + " ms flashes", icon='BLANK1')
        return
    on = duty_for_limit(limit) * cyc
    col.label(text="%d a minute%s" % (per_min, ", sides in turn" if two else ""), icon='INFO')
    text = "%d x %d ms" % (flashes, round(on * 1000)) if flashes > 1 else "%d ms flash" % round(on * 1000)
    if step_ms:
        text += ", %d ms apart" % step_ms
    col.label(text=text, icon='BLANK1')
    if on_ms and on * 1000 > on_ms + 2:
        col.label(text="Real %d ms - the game's shortest is %d" % (on_ms, round(on * 1000)),
                  icon='BLANK1')


_pattern_busy = False


def _mark_pattern(lamps, pattern, groups, custom=False):
    """Remember the preset pattern on the lights (shown in their panel)."""
    global _pattern_busy
    _pattern_busy = True
    try:
        for lamp in lamps:
            for ob in lamp:
                ls = ob.light_settings
                if custom:
                    ls.use_pattern = False
                    continue
                ls.pattern = pattern
                ls.pattern_groups = groups
                ls.use_pattern = True
    finally:
        _pattern_busy = False


def light_pattern_update(ls, context):
    """'Preset Pattern' on a light (or a new pick in its list): apply it to
    the light and the other selected lights, as one group."""
    global _pattern_busy
    if _pattern_busy or context is None:
        return
    ob = ls.id_data
    if not _is_light(ob):
        return
    from .operators import one_radiation_per_lamp
    space = _space(context)
    lights = [ob]
    if ob.select_get():
        lights += [o for o in _selected_lights(context) if o is not ob]
    lamps = [obs for obs, _g in cluster_lamps(lights, space)]
    _pattern_busy = True
    try:
        apply_pattern(lamps, space, ls.pattern, ls.pattern_groups)
    finally:
        _pattern_busy = False
    _mark_pattern(lamps, ls.pattern, ls.pattern_groups)
    rad = [o for lamp in lamps for o in lamp if o.light_settings.radiate]
    if rad:
        one_radiation_per_lamp(context, rad, space)
    preview._tag_redraw()


def draw_pattern_row(layout, ls):
    """Preset Pattern tick box and list for one light."""
    col = layout.column()
    col.prop(ls, "use_pattern")
    sub = col.column()
    sub.active = ls.use_pattern
    sub.prop(ls, "pattern", text="Pattern")
    if ls.use_pattern:
        if PATTERN_SPEC[ls.pattern][4]:
            sub.prop(ls, "pattern_groups", text="Groups")
        draw_pattern_source(sub, ls.pattern)
        freq, _n, limit, _two, _gap = pattern_timing(ls.pattern)
        if abs(ls.flashfreq - freq) > 1e-3 or (freq > 0 and ls.pattern not in BURST_SHAPES
                                               and abs(ls.intensitylimit - limit) > 1e-3):
            sub.label(text="Changed by hand since", icon='INFO')


class EM4_OT_flash_add(bpy.types.Operator):
    """Add one more flash to the light and the other selected lights (exported as one more light at the same spot). It comes a little after the last flash"""
    bl_idname = "em4.flash_add"
    bl_label = "Add Flash"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.light_settings.enable and \
            1 + len(ob.light_settings.extra_flashes) < MAX_FLASHES

    def execute(self, context):
        from .properties import other_selected_lights
        ob = context.active_object
        n = 0
        for o in [ob] + other_selected_lights(ob):     # every selected light
            ls = o.light_settings
            if not ls.burst_custom:
                ls.burst_custom = True        # starts from the current Multi-Flash
                n += 1
                continue
            if 1 + len(ls.extra_flashes) >= MAX_FLASHES:
                continue
            last = ls.extra_flashes[-1] if len(ls.extra_flashes) else None
            f, off, l = (last.flashfreq, last.flashoffs, last.intensitylimit) if last else \
                (ls.flashfreq, ls.flashoffs, ls.intensitylimit)
            gap = max(1.6 * duty_for_limit(l), 0.05)
            it = ls.extra_flashes.add()
            it.flashfreq, it.intensitylimit = f, l
            it.flashoffs = (off - gap * OFFSET_CYCLE) % OFFSET_CYCLE
            n += 1
        if n > 1:
            self.report({'INFO'}, "Added a flash to %d lights" % n)
        preview._tag_redraw()
        return {'FINISHED'}


class EM4_OT_flash_remove(bpy.types.Operator):
    """Remove this flash (from every selected light)"""
    bl_idname = "em4.flash_remove"
    bl_label = "Remove Flash"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=0, min=0)

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and len(ob.light_settings.extra_flashes) > 0

    def execute(self, context):
        from .properties import other_selected_lights
        ob = context.active_object
        for o in [ob] + other_selected_lights(ob):     # every selected light
            ls = o.light_settings
            if not ls.burst_custom or self.index >= len(ls.extra_flashes):
                continue
            ls.extra_flashes.remove(self.index)
            if not len(ls.extra_flashes):
                ls.burst_custom = False
                ls.flash_burst = '1'
        preview._tag_redraw()
        return {'FINISHED'}


def draw_flashes(layout, ls):
    """Multi-Flash part of the Flashing box."""
    if not ls.burst_custom:
        layout.prop(ls, "edit_flash_burst")
        if ls.flash_burst != '1':
            layout.prop(ls, "edit_burst_gap")
    layout.prop(ls, "edit_burst_custom")
    if ls.burst_custom:
        col = layout.column(align=True)
        row = col.row(align=True)
        row.label(text="")
        row.label(text="Frequency")
        row.label(text="Offset")
        row.label(text="Limit")
        row.label(text="Length")
        row.label(text="", icon='BLANK1')
        row = col.row(align=True)
        row.label(text="Flash 1")
        row.prop(ls, "edit_flashfreq", text="")
        row.prop(ls, "edit_flashoffs", text="")
        row.prop(ls, "edit_intensitylimit", text="")
        row.prop(ls, "flash_length", text="")
        row.label(text="", icon='BLANK1')
        for i, f in enumerate(ls.extra_flashes):
            row = col.row(align=True)
            row.label(text="Flash %d" % (i + 2))
            row.prop(f, "edit_flashfreq", text="")
            row.prop(f, "edit_flashoffs", text="")
            row.prop(f, "edit_intensitylimit", text="")
            row.prop(f, "flash_length", text="")
            row.operator("em4.flash_remove", text="", icon='X').index = i
        if 1 + len(ls.extra_flashes) < MAX_FLASHES:
            layout.operator("em4.flash_add", icon='ADD')
        layout.label(text="Each flash is one more light at the same spot", icon='INFO')
    problem = burst_problem(ls)
    if problem:
        col = layout.column()
        col.alert = True
        col.label(text=problem[:1].upper() + problem[1:], icon='ERROR')
    if cycle_seconds(ls.flashfreq) > 0.0:
        col = layout.column(align=True)
        for i, line in enumerate(flash_lines(ls)):
            col.label(text=line, icon='LIGHT' if i == 0 else 'BLANK1')
        col.label(text="%.0f a minute (offset 2.0 = 1 cycle)"
                  % (60.0 / cycle_seconds(ls.flashfreq)), icon='TIME')
        if not ls.capint and ls.intensitylimit > 0.0:
            col.label(text="Cap Intensity off: limit not used", icon='INFO')


# ---------------------------------------------------------------------------
# Automatic radiation from the light's direction
# ---------------------------------------------------------------------------

class ModelFrame:
    """Where the vehicle is, in game units: centre, half size per axis and the
    ground height. Taken from the visible model meshes (not the lights), with
    the outer 3 % of the vertices left out so a rotor or an aerial does not
    stretch it."""

    def __init__(self, centre, half, ground):
        self.centre, self.half, self.ground = centre, half, ground

    @classmethod
    def default(cls):
        return cls(Vector((0.0, 0.0, 50.0)), Vector((150.0, 60.0, 50.0)), 0.0)

    @classmethod
    def from_scene(cls, context, space):
        import numpy as np
        chunks = []
        A_inv = np.array(space.A_inv)
        for ob in context.scene.objects:
            if ob.type != 'MESH' or ob.light_settings.enable or ob.get(RADIATION_TAG) \
                    or not ob.visible_get():
                continue
            me = ob.data
            n = len(me.vertices)
            if n == 0:
                continue
            co = np.empty(n * 3, dtype=np.float64)
            me.vertices.foreach_get("co", co)
            co = co.reshape(n, 3)
            if n > 20000:
                co = co[::n // 20000 + 1]
            mw = np.array(ob.matrix_world)
            w = co @ mw[:3, :3].T + mw[:3, 3]
            L = w @ A_inv.T
            chunks.append(np.stack((L[:, 1] * space.k, -L[:, 0] * space.k, L[:, 2] * space.k), 1))
        if not chunks:
            return cls.default()
        g = np.concatenate(chunks)
        lo = np.percentile(g, 3.0, axis=0)
        hi = np.percentile(g, 97.0, axis=0)
        ground = float(np.min(g[:, 2])) if len(g) < 50 else float(np.percentile(g[:, 2], 0.3))
        centre = Vector(((lo + hi) * 0.5).tolist())
        half = Vector([max(float(v), 10.0) for v in (hi - lo) * 0.5])
        return cls(centre, half, ground)

    def outward(self, g):
        """Direction from the vehicle's middle to g, each axis measured in parts
        of the vehicle's size (a light at the nose of a long vehicle points
        forward, one on its flank sideways)."""
        rel = Vector(((g.x - self.centre.x) / self.half.x, (g.y - self.centre.y) / self.half.y,
                      (g.z - self.centre.z) / self.half.z))
        return rel.normalized() if rel.length > 1e-6 else Vector((0.0, 0.0, 1.0))


def light_direction(ob, space, frame=None, parts=None, surface=None):
    """(game direction the light shines in, how it was found).

    parts: the lights of ob's lamp (same spot and timing): their polygons
    together make the lens, so every part gets the same direction.

    - NORMALS: an open lens shell (its faces point mostly one way): the
      area-weighted face normal
    - LENS: a flat lens, also a closed or two-sided one whose normals cancel
      out: the axis it is thin along, the side away from the vehicle
    - BEACON: a tall round light (rotating beacon): up
    - POSITION: no usable shape (corona-only lights, round bulbs): away from
      the middle of the vehicle
    surface (a ModelSurface): the side a lens faces is the side with room in
    front of it (_ray_side): the lamp housing sits right behind a lens, in
    front there is air, a clear cover or the vehicle further off. Without it,
    or when the model does not tell, normals pointing into the vehicle are
    turned round."""
    import numpy as np
    frame = frame or ModelFrame.default()
    g = space.to_game(ob.matrix_world.translation)
    out = frame.outward(g)
    meshes = [o for o in (parts or [ob]) if o.type == 'MESH' and o.data.polygons]
    if not meshes:
        return out, 'POSITION'
    s, total, pts = Vector(), 0.0, []
    for o in meshes:
        mw = o.matrix_world
        nm = mw.to_3x3().inverted_safe().transposed()
        for p in o.data.polygons:
            n = nm @ p.normal
            if n.length > 1e-12:
                s += space.dir_to_game(n.normalized()) * p.area
                total += p.area
        pts += [tuple(space.to_game(mw @ v.co)) for v in o.data.vertices]
    openness = s.length / total if total > 0.0 else 0.0
    pts = np.array(pts)
    flat = tall = False
    thin = None
    if len(pts) >= 3:
        w, v = np.linalg.eigh(np.cov((pts - pts.mean(0)).T, bias=True))
        e0, e1, e2 = (max(float(x), 0.0) for x in w)
        thin = Vector(v[:, 0].tolist())
        long_axis = Vector(v[:, 2].tolist())
        flat = e1 > 1e-9 and e0 < 0.2 * e1
        tall = e2 > 2.5 * max(e1, 1e-9) and abs(long_axis.z) > 0.8
    if openness >= 0.35:
        d, kind = s.normalized(), 'NORMALS'
    elif flat:
        d, kind = thin.normalized(), 'LENS'
        if openness > 0.1:
            # a lens shell that is open on one side: its normals tell the side
            d = d if s.dot(d) >= 0.0 else -d
    elif tall:
        return Vector((0.0, 0.0, 1.0)), 'BEACON'
    elif openness > 0.1:
        d, kind = s.normalized(), 'NORMALS'
    else:
        return out, 'POSITION'
    side = _ray_side(meshes, space, surface)
    if side is not None:
        return (d if d.dot(side) >= 0.0 else -d), kind
    # normals that tell a side (open shell) are only turned round when they
    # point well into the vehicle; a two-sided lens just faces away from it
    if d.dot(out) < (-0.3 if openness > 0.1 else 0.0):
        d = -d          # inside-out faces / the other side of the lens
    return d, kind


# ---------------------------------------------------------------------------
# Radiation presets. Sizes in game units, from the light's height above the
# ground (H) and a brightness factor b from the corona size (corona 18 = 1).
# The game's own lights for scale: a side light 75 units up with corona 20
# reaches ~120, a roof beacon 156 up lights a ~90 x 90 square.
#   shape   CONE: fan on the ground in the light's direction
#           AUTO: cone, or a circle for lights facing up / down
#           AROUND: circle around the light (all-round lights)
#           SPOT: ellipse where the beam meets the ground
#   aim     FLAT: only the horizontal direction of the lens counts (lamps
#           that light the road ahead, whatever their lens tilt)
#           TILT: a lens tilted down shortens the cone
#   diffuse a diffuse lens (LED, flasher, tail light; no reflector beam):
#           with the model at hand the cone points where the lamp's light
#           reaches the ground (_ground_aim)
#   facing  where the cone points when the lens gives no direction
#   reach   (base, per unit of height) x b
#   near    width at the light: (x corona size, min, max)
#   up/down circle radius for lights facing up / down: (base, per height) x b
# ---------------------------------------------------------------------------

RAD_PRESET_ITEMS = [
    ('AUTO', "Auto (from Light Type)",
     "Head Light -> Halogen Headlight, Brake Light -> Brake / Tail, Blinker -> Turn Signal, "
     "Blue Light -> Rotating Beacon (tall round lights) or LED Emergency, others -> From "
     "Lens Direction"),
    ('DIRECTION', "From Lens Direction", "General light: cone the way the lens faces (shorter "
                                         "when tilted down), circle when it faces up / down"),
    ('HEAD_LED', "LED Headlight", "Long, wide, even beam on the road ahead"),
    ('HEAD_HALOGEN', "Halogen Headlight", "Shorter, narrower beam on the road ahead"),
    ('SPOT', "Spotlight / Searchlight", "Narrow beam: a small oval where the lens points at "
                                        "the ground (long and thin when it points far)"),
    ('EMERG_LED', "LED Emergency Light", "Flasher / LED bar: short wide fan the way it faces, "
                                         "small circle when it faces up"),
    ('EMERG_HALOGEN', "Halogen Rotating Beacon", "Rotator: lights all round the light"),
    ('BRAKE', "Brake / Tail Light", "Small wide glow behind the light"),
    ('TURN', "Turn Signal", "Small very wide glow out of the corner"),
    ('SCENE', "Scene / Work Light", "Floodlight lighting a wide area beside / behind the "
                                    "vehicle"),
    ('MARKER', "Aircraft Marker", "Navigation / position / anti-collision light: a faint "
                                  "small circle"),
]
_RAD = {
    'DIRECTION': dict(shape='AUTO', aim='TILT', facing='OUT', spread=55, reach=(60, 0.8),
                      near=(1.75, 10, 80), up=(30, 0.15), down=(40, 0.6), corners=6,
                      diffuse=True),
    'HEAD_LED': dict(shape='CONE', aim='FLAT', facing='FRONT', spread=55, reach=(300, 1.0),
                     near=(1.5, 20, 60), corners=6),
    'HEAD_HALOGEN': dict(shape='CONE', aim='FLAT', facing='FRONT', spread=40, reach=(200, 0.8),
                         near=(1.2, 15, 50), corners=6),
    'SPOT': dict(shape='SPOT', aim='TILT', facing='FRONT', spread=18, reach=(350, 1.0),
                 corners=8),
    'EMERG_LED': dict(shape='AUTO', aim='TILT', facing='OUT', spread=120, reach=(70, 0.5),
                      near=(1.75, 10, 80), up=(35, 0.2), down=(40, 0.5), corners=6,
                      diffuse=True),
    'EMERG_HALOGEN': dict(shape='AROUND', up=(55, 0.3), corners=8),
    'BRAKE': dict(shape='CONE', aim='FLAT', facing='REAR', spread=100, reach=(35, 0.2),
                  near=(2.0, 15, 60), corners=5, diffuse=True),
    'TURN': dict(shape='CONE', aim='FLAT', facing='OUT', spread=130, reach=(35, 0.2),
                 near=(1.5, 10, 50), corners=5, diffuse=True),
    'SCENE': dict(shape='CONE', aim='FLAT', facing='OUT', spread=140, reach=(150, 0.6),
                  near=(2.0, 20, 100), corners=7),
    'MARKER': dict(shape='AROUND', up=(15, 0.1), corners=6),
}
_PRESET_NAMES = {k: n for k, n, _d in RAD_PRESET_ITEMS}


def preset_for(ob, kind):
    """The radiation preset Auto picks for a light."""
    t = ob.light_settings.lighttype
    if t == '3':
        return 'HEAD_HALOGEN'
    if t == '1':
        return 'BRAKE'
    if t in ('8', '9'):
        return 'TURN'
    if t == '2':
        return 'EMERG_HALOGEN' if kind == 'BEACON' else 'EMERG_LED'
    return 'DIRECTION'


def _brightness(ls):
    """Size factor from the corona: a bigger corona is a brighter light."""
    if not ls.showcorona or ls.corona <= 0.0:
        return 0.8
    return min(max(ls.corona / 18.0, 0.5), 2.0)


def _describe(d):
    h = Vector((d.x, d.y))
    if d.z > 0.6:
        return "up"
    if d.z < -0.75:
        return "down"
    if abs(h.x) >= abs(h.y):
        way = "forward" if h.x > 0 else "backward"
    else:
        way = "sideways"
    tilt = math.degrees(math.atan2(-d.z, max(h.length, 1e-9)))
    if tilt > 5:
        return "%s, %d deg down" % (way, round(tilt))
    if tilt < -5:
        return "%s, %d deg up" % (way, round(-tilt))
    return way


def _ring(centre, along, across, h, n):
    side = Vector((-h.y, h.x))
    return [centre + h * (along * math.cos(2.0 * math.pi * k / n + math.pi / n))
            + side * (across * math.sin(2.0 * math.pi * k / n + math.pi / n)) for k in range(n)]


# ---------------------------------------------------------------------------
# Radiation rectangles. The game stretches the whole lightmap over each
# 4-corner radiation area by fixed texture corners (preview.RAD_UV), on two
# triangles: an area that is not a parallelogram shears the lightmap, and
# each 4-corner piece of a longer outline shows the whole lightmap again.
# The game's own lights each have one near-parallelogram area (85% of the
# 624 stock areas are within 10% of one), laid out so the lightmap's light
# starts at the lamp (LIGHTMAP_INFO): a headlight.tga beam runs from the
# lamp's edge, a semicircle.tga half glow has its bright edge at the lamp, a
# round glow is centred on the lit spot.
# ---------------------------------------------------------------------------

def _side(h):
    return Vector((-h.y, h.x))


def _unit(h, fallback=(1.0, 0.0)):
    """Horizontal unit vector of h (game x, y), fallback when it has none."""
    h = Vector((h[0], h[1]))
    return h.normalized() if h.length > 1e-6 else Vector(fallback)


def is_glow(name):
    """True for a lightmap whose light is centred in the texture (a round
    glow), False for one whose light starts at an edge (a beam, a half
    glow)."""
    return lightmap_info(name)[3] is None


def glow_rectangle(centre, h, along, across):
    """Position 1 - 4 (game x, y) of a rectangle 2 x along by 2 x across,
    turned along h and centred on centre: for a lightmap with its glow in the
    middle."""
    h = _unit(h)
    eu = h * (-2.0 * max(along, 0.5))
    ev = _side(h) * (2.0 * max(across, 0.5))
    p1 = centre - eu * 0.5 - ev * 0.5
    return [p1 + eu, p1, p1 + ev, p1 + eu + ev]


def beam_rectangle(name, base, h, length, width):
    """Position 1 - 4 (game x, y) of a rectangle for a lightmap whose light
    starts at an edge: the light's origin in the texture (LIGHTMAP_INFO) sits
    at base, and its light runs `length` along h to the far edge, `width`
    across. Corners in the order and turn of the game's own headlight
    areas."""
    (uo, vo), (su, sv) = lightmap_info(name)[2:]
    h = _unit(h)
    # texture distance from the origin to the far edge, along the spread
    f = uo if su < 0 else 1.0 - uo if su > 0 else vo if sv < 0 else 1.0 - vo
    a = h * (max(length, 1.0) / max(f, 0.05))       # the whole texture along the spread
    c = _side(h) * max(width, 1.0)
    eu = a * su + c * sv            # texture u, v -> ground: spread -> h, across -> side
    ev = a * sv - c * su
    p1 = base - eu * uo - ev * vo
    return [p1 + eu, p1, p1 + ev, p1 + eu + ev]


def lightmap_rectangle(name, base, h, length, width):
    """The rectangle of a lamp at base lighting `length` along h, `width`
    wide, for this lightmap: a beam or half glow starts at the lamp, a round
    glow is centred on the lit ground in front of it."""
    if is_glow(name):
        h = _unit(h)
        return glow_rectangle(base + h * (0.5 * length), h, 0.5 * length, 0.5 * width)
    return beam_rectangle(name, base, h, length, width)


def cone_width(length, half, near):
    """Width of the rectangle for a cone `length` long that opens by half
    (radians) to each side: its far width, at least `near` and 0.3 x the
    length, at most twice the length."""
    return min(max(2.0 * length * math.tan(half), near, 0.3 * length), 2.0 * length)


def fitting_lightmap(preset, form):
    """The lightmap Auto Radiation gives a light, the way the game's own
    lights use them: headlights headlight.tga, blue lights circle_bold.tga,
    aircraft markers circle_small.tga, other all-round or downward lights and
    spots circle.tga, other cones (brake lights, turn signals, ...)
    semicircle.tga."""
    if preset in ('HEAD_LED', 'HEAD_HALOGEN') and form == 'CONE':
        return "headlight.tga"
    if preset in ('EMERG_LED', 'EMERG_HALOGEN'):
        return "circle_bold.tga"
    if preset == 'MARKER':
        return "circle_small.tga"
    return "semicircle.tga" if form == 'CONE' else "circle.tga"


def _lightmap_items(first):
    return first + [(n, "%s - %s" % (n[:-4] if n.lower().endswith(".tga") else n,
                                      LIGHTMAP_INFO[n][0]), LIGHTMAP_INFO[n][1])
                    for n in LIGHTMAP_ORDER]


RAD_AREA_ITEMS = [
    ('RECTANGLE', "Rectangle", "One 4-corner area laid out for the lightmap, as the game's own "
                               "lights have it: the lightmap's light starts at the lamp and "
                               "nothing is skewed"),
    ('OUTLINE', "Outline", "A cone or circle outline of 3 - 8 corners (as up to 2.5): the game "
                           "shows the whole lightmap again, skewed, in each 4-corner piece of "
                           "it"),
]
_KEEP_LIGHTMAP = ('KEEP', "Keep Each Light's", "Keep the lightmap each light has and lay the "
                                               "rectangle out for it")
RAD_LIGHTMAP_ITEMS = _lightmap_items([
    ('AUTO', "Fitting", "The lightmap that fits the preset, the way the game's own lights use "
                        "them: headlights headlight.tga (beam), blue lights circle_bold.tga, "
                        "aircraft markers circle_small.tga, other all-round / downward lights "
                        "and spots circle.tga, brake lights, turn signals and other cones "
                        "semicircle.tga (half glow)"),
    _KEEP_LIGHTMAP])
FIT_LIGHTMAP_ITEMS = _lightmap_items([_KEEP_LIGHTMAP])


def radiation_shape(space, ob, frame=None, preset='AUTO', shape='PRESET', auto_size=True,
                    size=1.0, spread=0.0, length=130.0, near=35.0, radius=60.0, corners=0,
                    height=0.0, parts=None, surface=None, area='RECTANGLE', lightmap='AUTO'):
    """(world corners of a radiation area for the light, short description,
    the lightmap it is laid out for - None for an outline).

    area: 'RECTANGLE' (one 4-corner area laid out for the lightmap: 'AUTO'
    fitting_lightmap, 'KEEP' the light's own, or a texture name) or
    'OUTLINE' (a cone / circle outline of `corners` corners).

    preset: one of RAD_PRESET_ITEMS (how far / wide / which way the light
    throws). shape: 'PRESET', or 'CONE' / 'CIRCLE' to force one. spread,
    corners: 0 = the preset's. auto_size off: length / near / radius as given.
    size scales the whole auto-sized area. surface: the model
    (ModelSurface(context, clear=True)): the lens side from the model around
    it, and a diffuse lamp's cone points where its light reaches the ground
    (_ground_aim); a lamp facing up whose light comes down on one side gets a
    cone that way instead of a circle."""
    frame = frame or ModelFrame.from_scene(bpy.context, space)
    ls = ob.light_settings
    g = space.to_game(ob.matrix_world.translation)
    d, kind = light_direction(ob, space, frame, parts, surface)
    if preset == 'AUTO':
        preset = preset_for(ob, kind)
    P = _RAD[preset]
    n = corners if corners >= RAD_MIN_CORNERS else P['corners']
    spread = spread if spread > 0.0 else P.get('spread', 55)
    half = math.radians(min(max(spread, 1.0), 170.0)) * 0.5
    ground = frame.ground + height
    H = max(g.z - ground, 0.0)
    b = _brightness(ls)
    hl = Vector((d.x, d.y)).length
    aim = None
    if surface is not None and surface.bvh is not None and P.get('diffuse') \
            and kind in ('NORMALS', 'LENS') and shape != 'CIRCLE':
        aim = _ground_aim(space, parts or [ob], d, ground, surface)
    up = kind == 'BEACON' or (d.z > 0.6 and aim is None)
    down = not up and d.z < -0.75
    turned = None           # degrees the cone is turned off the lens direction
    if aim is not None and hl >= 0.2:
        turned = math.degrees(Vector((d.x, d.y)).angle(aim))
        if turned < AIM_KEEP:       # a few bits of the body near the lamp: no turn
            aim, turned = Vector((d.x, d.y)).normalized(), 0.0
    base = Vector((g.x, g.y))
    form = P['shape']
    if shape == 'CONE':
        form = 'CONE'
    elif shape == 'CIRCLE':
        form = 'AROUND' if not (down or d.z < -0.3) or form == 'AROUND' else 'DOWN'
    elif form == 'AUTO':
        form = 'AROUND' if up else 'DOWN' if down else 'CONE'
    elif form == 'SPOT' and hl < 0.1:
        form = 'DOWN'
    lm = None
    if area == 'RECTANGLE':
        if lightmap == 'AUTO':
            lm = fitting_lightmap(preset, form)
        elif lightmap == 'KEEP':
            lm = texture_name(ls, "lightmap_name")
        else:
            lm = lightmap
    glow = lm is not None and is_glow(lm)

    def circle_r(key, fallback):
        r0, rh = P.get(key, fallback)
        return (r0 + rh * H) * b * size if auto_size else radius

    if form == 'AROUND':
        R = circle_r('up', (30, 0.15))
        if lm is None:
            pts = _ring(base, R, R, Vector((1.0, 0.0)), n)
            what = "circle around it, radius %d" % round(R)
        elif glow:
            pts = glow_rectangle(base, Vector((1.0, 0.0)), R, R)
            what = "square around it, %d across" % round(2 * R)
        else:
            pts = beam_rectangle(lm, base, frame.outward(g), R, 2.0 * R)
            what = "rectangle out from it, %d x %d" % (round(R), round(2 * R))
    elif form == 'DOWN':
        if preset == 'SPOT':
            R = max(H * math.tan(half), 12.0) * size if auto_size else radius
        else:
            R = circle_r('down', (40, 0.6))
        centre = base.copy()
        if hl > 1e-6 and d.z < 0.0:   # where the slanted beam meets the ground
            shift = Vector((d.x, d.y)) / max(-d.z, 0.2) * H
            if shift.length > 2.0 * R:
                shift *= 2.0 * R / shift.length
            centre += shift
        if lm is None:
            pts = _ring(centre, R, R, Vector((1.0, 0.0)), n)
            what = "circle where it meets the ground, radius %d" % round(R)
        elif glow:
            pts = glow_rectangle(centre, centre - base, R, R)
            what = "square where it meets the ground, %d across" % round(2 * R)
        else:
            off = centre - base
            pts = beam_rectangle(lm, base, off if off.length > 1e-6 else frame.outward(g),
                                 off.length + R, 2.0 * R)
            what = "rectangle %d x %d from it to where it meets the ground" % (
                round(off.length + R), round(2 * R))
    else:
        h = aim.copy() if aim is not None else Vector((d.x, d.y))
        if h.length < 0.2:       # the lens gives no horizontal direction
            facing = P.get('facing', 'OUT')
            if facing == 'FRONT':
                h = Vector((1.0, 0.0))
            elif facing == 'REAR':
                h = Vector((-1.0, 0.0))
            else:
                o = frame.outward(g)
                h = Vector((o.x, o.y))
        if h.length < 1e-6:
            h = Vector((1.0, 0.0))
        h.normalize()
        r0, rh = P.get('reach', (60, 0.8))
        reach = (r0 + rh * H) * b
        if form == 'SPOT':
            if d.z < -0.05:
                D = min(H * hl / -d.z, reach)       # the beam meets the ground here
            else:
                D = reach * 0.7
            if auto_size:
                across = max(math.hypot(D, H) * math.tan(half), 12.0) * size
                along = across / max(math.sin(math.atan2(H, max(D, 1e-6))), 0.3)
                D *= size
            else:
                across = along = radius
            if lm is None:
                pts = _ring(base + h * D, along, across, h, n)
            elif glow:
                pts = glow_rectangle(base + h * D, h, along, across)
            else:
                pts = beam_rectangle(lm, base, h, D + along, 2.0 * across)
            what = "spot %d out, %d x %d" % (round(D), round(2 * along), round(2 * across))
        else:
            if auto_size:
                L = reach
                if P.get('aim') == 'TILT' and d.z < -0.1 and hl > 1e-6:
                    hit = H * hl / -d.z      # the beam meets the ground this far out
                    if hit < 0.6 * L:
                        L = max(1.5 * hit, 0.5 * L)
                k, lo, hi = P.get('near', (1.75, 10, 80))
                w0 = min(max(k * ls.corona, lo), hi) if ls.corona > 0 else lo
                L *= size
                w0 *= size
            else:
                L, w0 = length, near
            if lm is None:
                side = Vector((-h.y, h.x))
                arc = max(n - 2, 2)
                far = []
                for i in range(arc):
                    a = -half + 2.0 * half * i / (arc - 1)
                    far.append(base + Vector((h.x * math.cos(a) - h.y * math.sin(a),
                                              h.x * math.sin(a) + h.y * math.cos(a))) * L)
                if n == 3:
                    pts = [base] + far
                else:
                    pts = [base - side * (w0 * 0.5)] + far + [base + side * (w0 * 0.5)]
                what = "cone %d long" % round(L)
            else:
                C = cone_width(L, half, w0)
                pts = lightmap_rectangle(lm, base, h, L, C)
                what = "rectangle %d long, %d wide" % (round(L), round(C))
    pts = pts[:RAD_MAX_CORNERS]
    if aim is not None and form == 'CONE':
        if turned is not None and turned >= AIM_KEEP:
            what += ", turned %d deg to where its light reaches the ground" % round(turned)
        elif turned is None or d.z > 0.6:
            what += ", towards where its light reaches the ground"
    if lm is not None:
        what += ", %s" % lm
    desc = "%s, faces %s (%s): %s" % (_PRESET_NAMES[preset], _describe(d), kind.lower(), what)
    return [space.to_blender((p.x, p.y, ground)) for p in pts], desc, lm


class EM4_OT_radiation_auto(bpy.types.Operator):
    """Make the radiation area of the selected lights from a preset (headlight, spotlight, emergency light, brake light, turn signal, ...), where each light sits, which way its lens faces (the light polygons of the whole lamp and the model around them) and, for a diffuse lamp, where its light reaches the ground past the model. Sized from the light's height above the ground and its corona size. Each light gets one rectangle laid out for a fitting lightmap, as the game's own lights have, so the light starts at the lamp"""
    bl_idname = "em4.radiation_auto"
    bl_label = "Auto Radiation"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(name="Preset", items=RAD_PRESET_ITEMS, default='AUTO')
    area: EnumProperty(name="Area", items=RAD_AREA_ITEMS, default='RECTANGLE')
    lightmap: EnumProperty(name="Lightmap", items=RAD_LIGHTMAP_ITEMS, default='AUTO',
                           description="The lightmap each rectangle is laid out for (set on "
                                       "the lights)")
    shape: EnumProperty(name="Shape", default='PRESET', items=[
        ('PRESET', "From Preset", "The preset's shape"),
        ('CONE', "Cone", "Fan out on the ground in the light's direction"),
        ('CIRCLE', "Circle", "Round area around / under the light")])
    auto_size: BoolProperty(name="Auto Size", default=True,
                            description="Size each area from the preset, the light's height "
                                        "above the ground and its corona size")
    size: FloatProperty(name="Size", default=1.0, min=0.1, max=5.0,
                        description="Make every auto-sized area bigger or smaller")
    spread: FloatProperty(name="Spread", default=0.0, min=0.0, max=170.0,
                          description="Opening angle of the cone / spot in degrees "
                                      "(0 = the preset's)")
    length: FloatProperty(name="Length", default=130.0, min=10.0, max=4000.0,
                          description="Reach of the cone, game units")
    near: FloatProperty(name="Near Width", default=35.0, min=0.0, max=1000.0,
                        description="Width of the cone at the light, game units")
    radius: FloatProperty(name="Radius", default=60.0, min=5.0, max=2000.0,
                          description="Circle / spot radius, game units")
    corners: IntProperty(name="Corners", default=0, min=0, max=RAD_MAX_CORNERS,
                         description="3 - 8 (0 = the preset's)")
    height: FloatProperty(name="Ground Offset", default=0.0, min=-1000.0, max=1000.0,
                          description="Raise or lower the area from the model's ground "
                                      "(game units)")
    one_per_lamp: BoolProperty(name="One Radiation per Lamp", default=True)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(_selected_lights(context))

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "preset")
        layout.prop(self, "area")
        if self.area == 'RECTANGLE':
            layout.prop(self, "lightmap")
        layout.prop(self, "shape")
        if self.area == 'OUTLINE':
            layout.prop(self, "corners")
        layout.prop(self, "spread")
        layout.prop(self, "auto_size")
        col = layout.column()
        if self.auto_size:
            col.prop(self, "size")
        else:
            col.prop(self, "length")
            col.prop(self, "near")
            col.prop(self, "radius")
        layout.prop(self, "height")
        layout.prop(self, "one_per_lamp")
        col = layout.column(align=True)
        for line in _auto_notes[:8]:
            col.label(text=line)

    def execute(self, context):
        from .operators import _lamp_parts, _store_radiation, one_radiation_per_lamp
        space = _space(context)
        surface = ModelSurface(context, clear=True)
        frame = surface.frame
        lights = [o for o in context.scene.objects if _is_light(o)]
        done, notes = [], []
        for ob in _selected_lights(context):
            parts = _lamp_parts(ob, lights, space)
            pts, desc, lm = radiation_shape(space, ob, frame, self.preset, self.shape,
                                            self.auto_size, self.size, self.spread, self.length,
                                            self.near, self.radius, self.corners, self.height,
                                            parts, surface, self.area, self.lightmap)
            _store_radiation(ob, ob.light_settings, pts)
            if lm and self.lightmap != 'KEEP':
                ob.light_settings.lightmap_name = lm
            ob.light_settings.radiate = True
            done.append(ob)
            notes.append("%s: %s" % (ob.name, desc))
        quiet = one_radiation_per_lamp(context, done, space) if self.one_per_lamp else []
        _auto_notes[:] = notes
        msg = "; ".join(notes) if len(notes) <= 3 else \
            "Radiation made for %d lights" % len(done)
        if quiet:
            msg += "; off on %d extra lamp part%s" % (len(quiet), "" if len(quiet) == 1 else "s")
        self.report({'INFO'}, msg)
        return {'FINISHED'}


_auto_notes = []


def _centroid(q):
    """Area centroid of a 2D outline (the corners' mean when it has none)."""
    a = cx = cy = 0.0
    for i, p in enumerate(q):
        r = q[(i + 1) % len(q)]
        c = p.x * r.y - r.x * p.y
        a += c
        cx += (p.x + r.x) * c
        cy += (p.y + r.y) * c
    if abs(a) < 1e-9:
        return sum(q, Vector((0.0, 0.0))) / len(q)
    return Vector((cx / (3.0 * a), cy / (3.0 * a)))


def fit_rectangle(space, ob, pts, name, frame=None, relayout=False):
    """World corners of one 4-corner radiation area the game draws without
    skew, from the outline pts of light ob, for the lightmap `name`. A
    4-corner area becomes the parallelogram closest to it (the lightmap stays
    where it was), unless relayout; any other outline (or with relayout) a
    rectangle over the same ground laid out for the lightmap: from the lamp
    towards the outline's middle (outwards when the outline is around the
    lamp). Flat at the outline's mean height."""
    g = [space.to_game(p) for p in pts]
    z = sum(p.z for p in g) / len(g)
    q = [Vector((p.x, p.y)) for p in g]
    if len(q) == 4 and not relayout:
        c = sum(q, Vector((0.0, 0.0))) / 4.0
        eu = ((q[0] - q[1]) + (q[3] - q[2])) * 0.5
        ev = ((q[2] - q[1]) + (q[3] - q[0])) * 0.5
        p1 = c - (eu + ev) * 0.5
        rect = [p1 + eu, p1, p1 + ev, p1 + eu + ev]
    else:
        lamp = space.to_game(ob.matrix_world.translation)
        base = Vector((lamp.x, lamp.y))
        mid = _centroid(q)
        size = max((a - b).length for a in q for b in q)
        if (mid - base).length > 0.1 * size:
            h = _unit(mid - base)
        else:
            frame = frame or ModelFrame.from_scene(bpy.context, space)
            h = _unit(frame.outward(lamp))
        side = _side(h)
        along = [(p - base).dot(h) for p in q]
        across = [(p - base).dot(side) for p in q]
        if is_glow(name):
            centre = base + h * (0.5 * (min(along) + max(along))) \
                + side * (0.5 * (min(across) + max(across)))
            rect = glow_rectangle(centre, h, 0.5 * (max(along) - min(along)),
                                  0.5 * (max(across) - min(across)))
        else:
            rect = beam_rectangle(name, base, h, max(along),
                                  2.0 * max(abs(a) for a in across))
    return [space.to_blender((p.x, p.y, z)) for p in rect]


class EM4_OT_radiation_rectangle(bpy.types.Operator):
    """Make the radiation of the selected lights one 4-corner area the game draws as it looks here: an outline of 3 or 5 - 8 corners (the game shows the whole lightmap again in each 4-corner piece of it) becomes a rectangle over the same ground laid out for the lightmap, a skewed 4-corner area the parallelogram closest to it"""
    bl_idname = "em4.radiation_rectangle"
    bl_label = "Make Rectangle"
    bl_options = {'REGISTER', 'UNDO'}

    lightmap: EnumProperty(name="Lightmap", items=FIT_LIGHTMAP_ITEMS, default='KEEP',
                           description="The lightmap the rectangle is laid out for (another "
                                       "one is set on the lights)")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(o.light_settings.radiate
                                                for o in _selected_lights(context))

    def execute(self, context):
        from .operators import _short_list, _store_radiation
        space = _space(context)
        frame = ModelFrame.from_scene(context, space)
        keep = self.lightmap == 'KEEP'
        made, same = [], 0
        for ob in _selected_lights(context):
            ls = ob.light_settings
            if not ls.radiate:
                continue
            pts = radiation_points(ls)
            name = texture_name(ls, "lightmap_name") if keep else self.lightmap
            new = fit_rectangle(space, ob, pts, name, frame, relayout=not keep)
            if len(pts) == 4 and all((a - b).length < 1e-4 for a, b in zip(pts, new)) \
                    and keep:
                same += 1
                continue
            _store_radiation(ob, ls, new)
            if not keep:
                ls.lightmap_name = name
            made.append(ob.name)
        preview._tag_redraw()
        if not made:
            self.report({'INFO'}, "Every radiation is already a straight 4-corner area")
            return {'FINISHED'}
        msg = "Rectangle made on %s" % _short_list(made)
        if not keep:
            msg += " (lightmap %s)" % self.lightmap
        if same:
            msg += "; %d already straight" % same
        self.report({'INFO'}, msg)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Linked mirror pairs
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Smart rotation: a copied or mirrored light is turned to sit on the part of
# the model where it lands the way the original sits on its own part (a fin
# or mirror housing that is turned differently on the other side, a curved
# light bar, ...).
# ---------------------------------------------------------------------------
def world_up(space):
    return (space.to_blender(Vector((0.0, 0.0, 1.0))) - space.to_blender(Vector())).normalized()


def game_dir_to_world(space, g):
    return (space.A @ Vector((-g[1], g[0], g[2]))).normalized()


def keep_height(pts, ref, space):
    """pts with the height (game up) of ref: a turned radiation area stays on
    the ground."""
    up = world_up(space)
    return [p - up * (p - r).dot(up) for p, r in zip(pts, ref)]


class ModelSurface:
    """The visible model meshes (no lights, no radiation planes) as one BVH
    tree in world space, for finding the surface a light sits on.

    clear: also keep what lets light through, for ray(): a material that
    shows its texture's alpha (the image's Alpha plugged into the shader's
    Alpha, or the v3o importer's SRF line says transparency 2) is clear where
    its texture is; a material with an Alpha below 1 lets that much through
    everywhere (_light_through)."""

    def __init__(self, context, exclude=(), clear=False):
        import numpy as np
        from mathutils.bvhtree import BVHTree
        dg = context.evaluated_depsgraph_get()
        verts, tris, base = [], [], 0
        kinds, uvs, known = [], [], {}
        self._through = [None]                  # 0: stops light
        for ob in context.scene.objects:
            if ob.type != 'MESH' or ob.light_settings.enable or ob.get(RADIATION_TAG) \
                    or not ob.visible_get() or ob in exclude:
                continue
            ev = ob.evaluated_get(dg)
            try:
                me = ev.to_mesh()
            except RuntimeError:
                continue
            if me is None:
                continue
            me.calc_loop_triangles()
            nv, nt = len(me.vertices), len(me.loop_triangles)
            if nv and nt:
                co = np.empty(nv * 3)
                me.vertices.foreach_get("co", co)
                co = co.reshape(nv, 3)
                mw = np.array(ob.matrix_world)
                co = co @ mw[:3, :3].T + mw[:3, 3]
                tv = np.empty(nt * 3, dtype=np.int64)
                me.loop_triangles.foreach_get("vertices", tv)
                verts += co.tolist()
                tris += (tv.reshape(nt, 3) + base).tolist()
                base += nv
                if clear:
                    kind, uv = _clear_tris(ob, me, nt, self._through, known)
                    kinds.append(kind)
                    uvs.append(uv)
            ev.to_mesh_clear()
        self.bvh = BVHTree.FromPolygons(verts, tris, all_triangles=True) if tris else None
        self.frame = ModelFrame.from_scene(context, gamedata.GameSpace.from_scene(context.scene))
        self.clear = clear and any(k.any() for k in kinds)
        if self.clear:
            self._co = np.array(verts)
            self._tris = np.array(tris, dtype=np.int64)
            self._kind = np.concatenate(kinds)
            self._uv = np.concatenate(uvs)

    def _opacity(self, i, loc):
        """How much of the light triangle i stops at loc (world), 0..1."""
        src = self._through[self._kind[i]]
        if src is None:
            return 1.0
        if src[0] == 'ALPHA':
            return src[1]
        import numpy as np
        _t, w, h, alpha = src
        p0, p1, p2 = self._co[self._tris[i]]
        # barycentric coordinates of loc: loc = p0 + b1 e1 + b2 e2
        e1, e2, q = p1 - p0, p2 - p0, np.array(loc) - p0
        d11, d12, d22 = e1 @ e1, e1 @ e2, e2 @ e2
        q1, q2 = q @ e1, q @ e2
        den = d11 * d22 - d12 * d12
        if den <= 1e-30:
            return 1.0
        b1 = (d22 * q1 - d12 * q2) / den
        b2 = (d11 * q2 - d12 * q1) / den
        u, v = (1.0 - b1 - b2) * self._uv[i, 0] + b1 * self._uv[i, 1] + b2 * self._uv[i, 2]
        x = int(math.floor((float(u) % 1.0) * w)) % w      # nearest texel, repeated;
        y = int(math.floor((float(v) % 1.0) * h)) % h      # rows from the bottom (v = 0)
        return alpha[y * w + x] / 255.0

    def ray(self, origin, direction, dist):
        """Light sent from origin along direction (world, unit) for dist:
        (distance to the surface that stops it or None, the part of the light
        that gets there: 1 = all, less after clear surfaces, that surface's
        normal or None). A clear surface lets 1 - alpha of the light through
        (built with clear=True; else every surface stops it)."""
        if self.bvh is None:
            return None, 1.0, None
        light, o, left, gone = 1.0, Vector(origin), dist, 0.0
        for _n in range(RAY_LAYERS):
            loc, nor, i, dd = self.bvh.ray_cast(o, direction, left)
            if loc is None:
                return None, light, None
            gone += dd
            a = self._opacity(i, loc) if self.clear else 1.0
            if a >= 0.999:
                return gone, light, nor
            light *= 1.0 - a
            if light < RAY_MIN_LIGHT:
                return gone, light, nor
            o = loc + direction * RAY_STEP
            left -= dd + RAY_STEP
            gone += RAY_STEP
            if left <= 0.0:
                return None, light, None
        return gone, light, None

    def under(self, centre, n, size):
        """(point, normal) of the surface a lamp of this size at centre facing
        n sits on: rays from just outside the lamp along -n at its middle and 4
        points around it, the normals averaged. None when there is none."""
        if self.bvh is None:
            return None
        r = max(size, 1e-4)
        t = n.orthogonal().normalized()
        b = n.cross(t).normalized()
        hit0, normals = None, []
        for off in (Vector(), t * 0.35 * r, -t * 0.35 * r, b * 0.35 * r, -b * 0.35 * r):
            loc, nor, _i, _d = self.bvh.ray_cast(centre + off + n * 2.0 * r, -n, 4.0 * r)
            if loc is None:
                continue
            if nor.dot(n) < 0.0:
                nor = -nor
            if nor.dot(n) < 0.5:          # the rim of a housing, not the lens seat
                continue
            normals.append(nor)
            if off.length == 0.0:
                hit0 = loc
        if hit0 is None or not normals:
            return None
        return hit0, sum(normals, Vector()).normalized()


def _light_through(mat):
    """How a material lets light through: None (it does not), ('IMAGE',
    image): as clear as its texture's alpha, ('ALPHA', a): its shader's Alpha
    everywhere. The material's own look in Blender decides (an image's Alpha
    plugged into the Principled BSDF's Alpha), else the v3o importer's SRF
    line (transparency 2: the game shows the texture's alpha) or the v3o
    add-on's EM4 Transparency of the material, as the export writes it."""
    import json
    if mat is None or mat.node_tree is None:
        return None
    mode = getattr(mat, "em4_transparency", 'AUTO')
    if mode == 'OPAQUE':
        return None
    nodes = mat.node_tree.nodes
    out = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    s = out.inputs.get("Surface") if out is not None else None
    bsdf = s.links[0].from_node if s is not None and s.is_linked else None
    if bsdf is None or bsdf.type != 'BSDF_PRINCIPLED':
        bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
    alpha = bsdf.inputs.get("Alpha") if bsdf is not None else None
    if alpha is None:
        return None
    if alpha.is_linked:
        link = alpha.links[0]
        if link.from_node.type == 'TEX_IMAGE' and link.from_node.image is not None \
                and link.from_socket.name == "Alpha":
            return ('IMAGE', link.from_node.image)
        return None
    try:
        srf = json.loads(mat["em4_srf"]) if mat.get("em4_srf") else None
    except (ValueError, TypeError):
        srf = None
    if mode == 'SEMI' or (srf and len(srf) > 6 and str(srf[6]).strip() == '2'):
        base = bsdf.inputs.get("Base Color")
        n = base.links[0].from_node if base is not None and base.is_linked else None
        if n is not None and n.type == 'TEX_IMAGE' and n.image is not None:
            return ('IMAGE', n.image)
    if alpha.default_value < 0.999:
        return ('ALPHA', float(alpha.default_value))
    return None


def _alpha_texels(img):
    """('IMAGE', width, height, alpha 0..255 per texel row by row from the
    bottom) of an image with clear texels, else None (no alpha, not loaded)."""
    import numpy as np
    try:
        if img.source not in {'FILE', 'GENERATED'}:
            return None
        w, h = img.size
        if w <= 0 or h <= 0 or img.channels < 4 or img.alpha_mode == 'NONE':
            return None
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
    except (RuntimeError, AttributeError, ValueError, TypeError):
        return None
    a = np.round(np.clip(px[3::4], 0.0, 1.0) * 255.0).astype(np.uint8)
    if a.min() >= 255:
        return None
    return ('IMAGE', w, h, a)


def _clear_tris(ob, me, nt, through, known):
    """(per loop triangle of me: index into through (0 = stops light), the
    UVs of its corners). through / known collect what the materials let
    through, each image read once."""
    import numpy as np
    slots = []
    for s in (ob.material_slots or [None]):
        lt = _light_through(s.material if s is not None else None)
        if lt is None:
            slots.append(0)
            continue
        key = (lt[0], lt[1].name if lt[0] == 'IMAGE' else lt[1])
        if key not in known:
            data = _alpha_texels(lt[1]) if lt[0] == 'IMAGE' else lt
            known[key] = 0
            if data is not None:
                known[key] = len(through)
                through.append(data)
        slots.append(known[key])
    sk = np.array(slots, dtype=np.int64)
    mi = np.empty(nt, dtype=np.int64)
    me.loop_triangles.foreach_get("material_index", mi)
    kind = sk[np.clip(mi, 0, len(sk) - 1)]
    uv = np.zeros((nt, 3, 2), dtype=np.float32)
    layer = me.uv_layers.active
    if kind.any() and layer is not None:
        nl = len(me.loops)
        luv = np.empty(nl * 2, dtype=np.float32)
        layer.uv.foreach_get("vector", luv)
        tl = np.empty(nt * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("loops", tl)
        uv = luv.reshape(nl, 2)[tl.reshape(nt, 3)]
    return kind, uv


# Rays for the lens side and the radiation aim (game units unless said)
RAY_SKIP = 0.25         # rays start this far out from the lens
RAY_LAYERS = 16         # at most this many clear surfaces along one ray
RAY_MIN_LIGHT = 0.02    # less light left than this: the ray counts as stopped
RAY_STEP = 1e-5         # Blender units past a clear surface before going on
SIDE_POLYS = 12         # the largest polygons of a lamp looked at for its side
SIDE_RAYS = 24          # rays on each side of each
SIDE_ROOM = 60.0        # room in front of a polygon counted up to this far
SIDE_MARGIN = 0.15      # one side must have this much more room (0..1) ...
SIDE_SHARE = 0.3        # ... over at least this share of the lens
AIM_RAYS = 512          # rays for where a lamp's light reaches the ground
AIM_SKY = 600.0         # a ray going up the model does not stop within this
AIM_CLEAR = 0.5         # the ground light must come out at least this one-sided
AIM_KEEP = 10.0         # degrees: a smaller turn off the lens direction is left out


def _cosine_dirs(n, count):
    """count unit directions over the half space round n, spread the way a
    flat diffuse lens sends out its light (Lambert's cosine law: as many per
    solid angle as the cosine of the angle to n). Malley's method: points
    spread evenly over the unit disk (a Fibonacci spiral, r = sqrt((i + 0.5)
    / count), turning by the golden angle) lifted straight up onto the half
    sphere."""
    n = Vector(n).normalized()
    t = n.orthogonal().normalized()
    b = n.cross(t)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    out = []
    for i in range(count):
        r = math.sqrt((i + 0.5) / count)
        a = i * golden
        z = math.sqrt(max(1.0 - r * r, 0.0))
        out.append(t * (r * math.cos(a)) + b * (r * math.sin(a)) + n * z)
    return out


def _ray_side(meshes, space, surface):
    """The side the lens of these light meshes faces (game direction, not
    unit), or None when the model does not tell. For each of the largest
    polygons, how far light gets on either side (rays spread like a lens's
    light, through clear surfaces, counted up to SIDE_ROOM); the side with
    clearly more room is its front. The vote is weighted by area."""
    if surface is None or surface.bvh is None:
        return None
    k = space.k
    polys = []
    for o in meshes:
        mw = o.matrix_world
        nm = mw.to_3x3().inverted_safe().transposed()
        for p in o.data.polygons:
            n = nm @ p.normal
            if n.length > 1e-12 and p.area > 0.0:
                polys.append((p.area, mw @ p.center, n.normalized()))
    polys.sort(key=lambda x: -x[0])
    polys = polys[:SIDE_POLYS]
    total = sum(a for a, _c, _n in polys)
    vote = Vector()
    for a, c, nw in polys:
        room = []
        for s in (1.0, -1.0):
            got = 0.0
            for dd in _cosine_dirs(space.dir_to_game(nw * s), SIDE_RAYS):
                wd = game_dir_to_world(space, dd)
                hit, light, _nor = surface.ray(c + wd * (RAY_SKIP / k), wd,
                                               (SIDE_ROOM - RAY_SKIP) / k)
                got += light * (1.0 if hit is None else min(hit * k / SIDE_ROOM, 1.0))
            room.append(got / SIDE_RAYS)
        if room[0] > room[1] + SIDE_MARGIN:
            vote += space.dir_to_game(nw) * a
        elif room[1] > room[0] + SIDE_MARGIN:
            vote -= space.dir_to_game(nw) * a
    return vote if total > 0.0 and vote.length > SIDE_SHARE * total else None


def _lamp_centre(lamps):
    """Area centre (world) of the polygons of a lamp's lights, else the first
    one's origin."""
    s, total = Vector(), 0.0
    for o in lamps:
        if o.type == 'MESH':
            mw = o.matrix_world
            for p in o.data.polygons:
                s += (mw @ p.center) * p.area
                total += p.area
    return s / total if total > 0.0 else lamps[0].matrix_world.translation.copy()


def _ground_aim(space, lamps, d, ground, surface):
    """Horizontal game direction (unit) in which a lamp's light reaches the
    ground, or None: the top of the body gets more of it than the ground
    (a lamp lighting the roof or bonnet next to it keeps its lens
    direction), or it comes down all round.

    The lamp is a flat diffuse lens (Lambert): AIM_RAYS rays spread by the
    cosine law about its direction d from the middle of its polygons, going
    through clear surfaces with what their alpha lets through. A ray that
    comes down on the ground plane (game height ground) counts with the light
    it still has, in its horizontal direction (the light-weighted mean
    direction of the light on the ground); one that stops on a surface facing
    up counts for the body."""
    k = space.k
    lc = _lamp_centre(lamps)
    H = space.to_game(lc).z - ground
    if H <= RAY_SKIP:
        return None
    toward, on_ground, on_top = Vector((0.0, 0.0)), 0.0, 0.0
    for dd in _cosine_dirs(d, AIM_RAYS):
        down = dd.z < -1e-6
        reach = H / -dd.z if down else AIM_SKY
        wd = game_dir_to_world(space, dd)
        hit, light, nor = surface.ray(lc + wd * (RAY_SKIP / k), wd, (reach - RAY_SKIP) / k)
        if hit is None:
            if down:
                h = Vector((dd.x, dd.y))
                if h.length > 1e-9:
                    toward += h.normalized() * light
                on_ground += light
        elif nor is not None:
            n = space.dir_to_game(nor).normalized()
            if n.dot(dd) > 0.0:
                n = -n                          # the side the ray came from
            if n.z > 0.5:
                on_top += light
    if on_ground <= 0.0 or on_ground < on_top or toward.length < AIM_CLEAR * on_ground:
        return None
    return toward.normalized()


def _lens_centre(ob):
    """Area centre of a light's polygons (world), else its origin."""
    if ob.type == 'MESH' and ob.data.polygons:
        mw = ob.matrix_world
        area = sum(p.area for p in ob.data.polygons)
        if area > 0.0:
            return mw @ (sum((p.center * p.area for p in ob.data.polygons), Vector()) / area)
    return ob.matrix_world.translation.copy()


def _eval_indices(mesh_ob, me, stored):
    """The faces of me (mesh_ob with its modifiers) at the same spot as the
    stored faces of mesh_ob's own mesh, or None."""
    from mathutils.kdtree import KDTree
    own = mesh_ob.data.polygons
    if any(i >= len(own) for i in stored):
        return None
    kd = KDTree(len(me.polygons))
    for p in me.polygons:
        kd.insert(p.center, p.index)
    kd.balance()
    out = []
    for i in stored:
        p = own[i]
        hit = [j for _co, j, _d in kd.find_range(p.center, 1e-5 + 1e-4 * p.area ** 0.5)
               if abs(me.polygons[j].area - p.area) <= 0.02 * p.area + 1e-12]
        if not hit:
            return None
        out.append(hit[0])
    return out


def _matching_faces(mesh_ob, stored, X, tol, centre, me=None):
    """The faces of mesh_ob that make the same lamp where the stored faces land
    when moved by the world transform X (centre: the lamp's middle before the
    move). The faces that match one to one (same spot within tol, same way,
    about as big) tell how far the lamp there sits from where X puts it; then
    every face within the lamp's outline is taken (the middle of a lens may be
    cut into other triangles). Returns (faces, shift) or ([], None)."""
    from mathutils.kdtree import KDTree
    polys = (me or mesh_ob.data).polygons
    if not stored or any(i >= len(polys) for i in stored):
        return [], None
    mw = mesh_ob.matrix_world
    nm = mw.to_3x3().inverted_safe().transposed()
    L = X.to_3x3()
    kd = KDTree(len(polys))
    for p in polys:
        kd.insert(mw @ p.center, p.index)
    kd.balance()
    keep, used, shifts = set(stored), set(), []
    want = {}
    for i in stored:
        p = polys[i]
        want_c = X @ (mw @ p.center)
        want_n = (L @ (nm @ p.normal)).normalized()
        want[i] = (want_c, want_n)
        best = None
        for co, j, d in kd.find_range(want_c, tol):
            if j in used or j in keep:
                continue
            q = polys[j]
            n = (nm @ q.normal).normalized()
            if abs(n.dot(want_n)) < 0.9 or not (0.7 < q.area / max(p.area, 1e-12) < 1.4):
                continue
            if best is None or d < best[1]:
                best = (j, d, co)
        if best is not None:
            used.add(best[0])
            shifts.append(best[2] - want_c)
    if len(used) < 0.5 * len(stored):
        return [], None
    shift = sum(shifts, Vector()) / len(shifts)
    radius = max((mw @ polys[i].center - centre).length for i in stored)
    mid = X @ centre + shift
    faces = []
    for co, j, d in kd.find_range(mid, radius * 1.08 + 1e-5):
        if j in keep:
            continue
        d, wn = min((((co - (w + shift)).length, wn) for w, wn in want.values()),
                    key=lambda e: e[0])
        n = (nm @ polys[j].normal).normalized()
        if d <= tol and abs(n.dot(wn)) >= 0.8:
            faces.append(j)
    a0 = sum(polys[i].area for i in stored)
    a1 = sum(polys[j].area for j in faces)
    if not faces or not (0.75 < a1 / max(a0, 1e-12) < 1.33):
        return [], None
    return sorted(faces), shift


def fit_copy(src, copy, T, surface, space, limit=math.radians(35.0), snap=True,
             turn_radiation=True):
    """copy was made from src by the world transform T (a mirror and / or a
    move). Turn and move it (about any axis) so it sits on the model where it
    landed the way src sits on its own part, and with snap make its polygons
    again from the model faces it then lies on (exact fit; Recalculate
    Polygons works on it). turn_radiation off: the radiation area stays where
    T put it (an exact mirror image of the original's). Returns (turn F
    (4x4), angle, faces) or None."""
    from .operators import SRC_ANGLE as _SA, SRC_FACES as _SF, SRC_EVAL as _SE, \
        build_from_source, _store_radiation
    from .shapes import free_model_mesh, model_mesh, remember_shape
    if src.type != 'MESH' or not src.data.polygons or surface.bvh is None:
        return None
    g, kind = light_direction(src, space, surface.frame)
    if kind in ('POSITION', 'BEACON'):
        return None
    n = game_dir_to_world(space, g)
    size = max(src.dimensions) or 0.01
    c = _lens_centre(src)
    seat = surface.under(c, n, size)
    if seat is None:
        return None
    h_s, n_s = seat
    if abs((c - h_s).dot(n_s)) > 1.5 * size:
        return None                         # not mounted on the model
    L = T.to_3x3()
    n_m = (L @ n).normalized()
    n_sm = (L @ n_s).normalized()
    h_m = T @ h_s
    dst = surface.under(T @ c, n_m, size)
    if dst is None:
        return None
    h_d, n_d = dst
    ang = n_sm.angle(n_d, 0.0)
    if ang > limit:
        return None
    R = n_sm.rotation_difference(n_d).to_matrix().to_4x4()
    F = Matrix.Translation(h_d) @ R @ Matrix.Translation(-h_m)
    copy.matrix_world = F @ copy.matrix_world
    ls = copy.light_settings
    old = radiation_points(ls)
    if turn_radiation and old and (ang > 1e-4 or (h_d - h_m).length > 1e-6):
        _store_radiation(copy, ls, keep_height([F @ q for q in old], old, space))
    faces = []
    src_mesh = src.light_settings.poly_source
    if snap and copy.type == 'MESH' and copy.data.users == 1 and src_mesh is not None             and src_mesh.type == 'MESH' and src_mesh.mode != 'EDIT' and _SF in src:
        stored = [int(i) for i in src[_SF]]
        me, tmp, evald = None, False, False
        if src.get(_SE):
            me, tmp = model_mesh(src_mesh)
            evald = tmp
            faces, shift = _matching_faces(src_mesh, stored, F @ T, 0.2 * size, c, me)
        else:
            faces, shift = _matching_faces(src_mesh, stored, F @ T, 0.2 * size, c)
            if not faces:
                # the other side only made by a modifier (Mirror): look in
                # the model as shown
                me, tmp = model_mesh(src_mesh)
                ev = _eval_indices(src_mesh, me, stored) if tmp else None
                if ev:
                    evald = True
                    faces, shift = _matching_faces(src_mesh, ev, F @ T, 0.2 * size, c, me)
        if not faces:
            free_model_mesh(me, tmp)
        if faces:
            # onto the lamp that is really there
            Sh = Matrix.Translation(shift)
            copy.matrix_world = Sh @ copy.matrix_world
            F = Sh @ F
            pts = radiation_points(ls)
            if pts and turn_radiation:
                _store_radiation(copy, ls, [q + shift for q in pts])
            try:
                build_from_source(copy, src_mesh, faces, float(src.get(_SA, 0.0)),
                                  me if evald else None)
            finally:
                free_model_mesh(me, tmp)
            copy[_SF] = sorted(faces)
            copy[_SA] = float(src.get(_SA, 0.0))
            remember_shape(copy)
            if evald:
                copy[_SE] = 1
            else:
                copy.pop(_SE, None)
    return F, ang, faces


PAIR_ID = "em4_pair"            # same number on both lights of a pair
PAIR_ROLE = "em4_pair_role"     # 0 = original, 1 = mirrored copy
PAIR_AXES = "em4_pair_axes"     # mirrored game axes (0 front/back, 1 left/right, 2 up/down)
PAIR_CENTRE = "em4_pair_centre"  # point mirrored through (world)
PAIR_OFFSET = "em4_pair_offset"  # copy's Flash Offset minus the original's
PAIR_FIT = "em4_pair_fit"       # the copy's turn onto the model after mirroring (4x4)
PAIR_RADTURN = "em4_pair_radturn"   # the radiation turns with the fit (else an exact mirror)
PAIR_PROPS = (PAIR_ID, PAIR_ROLE, PAIR_AXES, PAIR_CENTRE, PAIR_OFFSET, PAIR_FIT, PAIR_RADTURN)
# never synced: the light's own polygon placement and its name-like settings
_PAIR_SKIP = {"lighttype", "flashoffs", "extra_flashes"}


def clear_pair(ob):
    for k in PAIR_PROPS:
        ob.pop(k, None)


def link_pair(a, b, axes, centre, offset, fit=None, turn_radiation=False):
    ids = [int(o[PAIR_ID]) for o in bpy.data.objects if PAIR_ID in o]
    pid = max(ids, default=0) + 1
    for o in (a, b):
        other = pair_partner(o)
        if other is not None and other not in (a, b):
            clear_pair(other)
    for role, o in enumerate((a, b)):
        o[PAIR_ID] = pid
        o[PAIR_ROLE] = role
        o[PAIR_AXES] = list(axes)
        o[PAIR_CENTRE] = list(centre)
        o[PAIR_OFFSET] = float(offset)
        if fit is not None:
            o[PAIR_FIT] = [v for row in fit for v in row]
        if turn_radiation:
            o[PAIR_RADTURN] = 1
    for o in (a, b):
        _last_sig[o.as_pointer()] = _signature(o)


def pair_partner(ob):
    """The other light of ob's mirror pair, or None (also when a Shift+D copy
    made the pair ambiguous)."""
    if ob is None or PAIR_ID not in ob:
        return None
    pid = ob[PAIR_ID]
    same = [o for o in bpy.data.objects if o.get(PAIR_ID) == pid]
    if len(same) != 2:
        return None
    other = same[0] if same[1] == ob else same[1]
    if other.get(PAIR_ROLE) == ob.get(PAIR_ROLE):
        return None
    return other


def _pair_matrix(ob, space):
    """World matrix from ob's side of the pair to its partner's: the mirror,
    and the turn the copy got to sit on the model (Fit to Model)."""
    from .operators import _game_mirror
    S3 = _game_mirror(space, [int(i) for i in ob.get(PAIR_AXES, [1])])
    c = Vector(ob.get(PAIR_CENTRE, (0.0, 0.0, 0.0)))
    base = Matrix.Translation(c) @ S3.to_4x4() @ Matrix.Translation(-c)
    f = ob.get(PAIR_FIT)
    if f is None or len(f) != 16:
        return base
    F = Matrix([list(f[0:4]), list(f[4:8]), list(f[8:12]), list(f[12:16])])
    return F @ base if ob.get(PAIR_ROLE, 0) == 0 else base @ F.inverted_safe()


def _pair_matrix_plain(ob, space):
    from .operators import _game_mirror
    S3 = _game_mirror(space, [int(i) for i in ob.get(PAIR_AXES, [1])])
    c = Vector(ob.get(PAIR_CENTRE, (0.0, 0.0, 0.0)))
    return Matrix.Translation(c) @ S3.to_4x4() @ Matrix.Translation(-c)


def sync_pair(src, dst, space=None):
    """Copy src's light settings to its mirror partner dst: everything except
    the light type (blinkers swap sides when mirrored left / right) and the
    Flash Offset (kept apart by the pair's offset); the radiation area is
    mirrored."""
    from .operators import _store_radiation, read_light_settings
    space = space or gamedata.GameSpace.from_scene(bpy.context.scene)
    s, d = src.light_settings, dst.light_settings
    for ident, value in read_light_settings(s).items():
        if ident in _PAIR_SKIP or not hasattr(d, ident):
            continue
        try:
            if getattr(d, ident) != value and not (
                    isinstance(value, tuple) and tuple(getattr(d, ident)) == value):
                setattr(d, ident, value)
        except (TypeError, ValueError):
            pass
    lr = 1 in [int(i) for i in src.get(PAIR_AXES, [])]
    t = s.lighttype
    if lr and t in ('8', '9'):
        t = '9' if t == '8' else '8'
    if d.lighttype != t:
        d.lighttype = t
    off = float(src.get(PAIR_OFFSET, 0.0))
    sign = 1.0 if src.get(PAIR_ROLE, 0) == 0 else -1.0
    # within one cycle: a pair 1.0 apart is 0.0 / 1.0 (not 1.0 / 2.0)
    fo = (s.flashoffs + sign * off) % OFFSET_CYCLE
    if abs(d.flashoffs - fo) > 1e-6:
        d.flashoffs = fo
    extra = [(f.flashfreq, (f.flashoffs + sign * off) % OFFSET_CYCLE, f.intensitylimit)
             for f in s.extra_flashes]
    have = [(f.flashfreq, f.flashoffs, f.intensitylimit) for f in d.extra_flashes]
    if len(extra) != len(have) or any(abs(a - b) > 1e-6 for x, y in zip(extra, have)
                                      for a, b in zip(x, y)):
        set_extra_flashes(d, extra)
    # the radiation is an exact mirror image unless it was set to turn with
    # the fit
    M = _pair_matrix(src, space) if src.get(PAIR_RADTURN) else _pair_matrix_plain(src, space)
    src_pts = radiation_points(s)
    pts = keep_height([M @ p for p in src_pts], [_pair_matrix_plain(src, space) @ p for p in src_pts],
                      space)
    if any((a - b).length > 1e-6 for a, b in zip(pts, radiation_points(d))) \
            or len(pts) != len(radiation_points(d)):
        _store_radiation(dst, d, pts)


def _signature(ob):
    from .operators import read_light_settings
    ls = ob.light_settings
    data = read_light_settings(ls)
    items = tuple(sorted((k, v) for k, v in data.items() if k not in _PAIR_SKIP))
    pts = tuple(tuple(round(c, 5) for c in p) for p in radiation_points(ls))
    # the Multi-Flash too: editing one of its flashes changes the partner
    flashes = tuple(tuple(round(v, 5) for v in f) for f in data.get("extra_flashes", ()))
    return items, ls.lighttype, round(ls.flashoffs, 6), flashes, pts


_last_sig = {}
_busy = False


def sync_pairs(context=None):
    """Bring every mirror pair in line: when one light of a pair changed since
    the last call, its partner follows."""
    global _busy
    if _busy:
        return 0
    paired = [o for o in bpy.data.objects if PAIR_ID in o]
    if not paired:
        _last_sig.clear()
        return 0
    _busy = True
    synced = 0
    try:
        space = gamedata.GameSpace.from_scene((context or bpy.context).scene)
        seen = set()
        for a in paired:
            if a in seen:
                continue
            b = pair_partner(a)
            if b is None:
                continue
            seen.update((a, b))
            if not (a.light_settings.enable and b.light_settings.enable):
                continue
            ka, kb = a.as_pointer(), b.as_pointer()
            sa, sb = _signature(a), _signature(b)
            la, lb = _last_sig.get(ka), _last_sig.get(kb)
            if la is not None and lb is not None:
                if sa != la and sb == lb:
                    sync_pair(a, b, space)
                    synced += 1
                elif sb != lb and sa == la:
                    sync_pair(b, a, space)
                    synced += 1
            _last_sig[ka], _last_sig[kb] = _signature(a), _signature(b)
    finally:
        _busy = False
    return synced


@persistent
def _on_depsgraph(scene, depsgraph):
    try:
        sync_pairs()
    except Exception as e:            # never break Blender's update loop
        print("EM4 mirror pair sync:", repr(e))


@persistent
def _on_load(*_args):
    # after loading or undo the objects are new: start the change tracking again
    _last_sig.clear()


class EM4_OT_pair_sync(bpy.types.Operator):
    """Copy this light's settings to its mirror partner now (mirrored radiation, swapped blinker side, the pair's flash offset)"""
    bl_idname = "em4.pair_sync"
    bl_label = "Sync to Partner"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and pair_partner(context.active_object) is not None

    def execute(self, context):
        ob = context.active_object
        other = pair_partner(ob)
        sync_pair(ob, other)
        _last_sig[ob.as_pointer()] = _signature(ob)
        _last_sig[other.as_pointer()] = _signature(other)
        self.report({'INFO'}, "'%s' now matches '%s' (mirrored)" % (other.name, ob.name))
        return {'FINISHED'}


class EM4_OT_pair_unlink(bpy.types.Operator):
    """Stop syncing this light with its mirror partner"""
    bl_idname = "em4.pair_unlink"
    bl_label = "Unlink Pair"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and PAIR_ID in ob

    def execute(self, context):
        ob = context.active_object
        other = pair_partner(ob)
        clear_pair(ob)
        if other is not None:
            clear_pair(other)
        self.report({'INFO'}, "Unlinked '%s'%s" % (ob.name, " and '%s'" % other.name if other else ""))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Light Manager
# ---------------------------------------------------------------------------

def light_problems(ob, space, doubled=frozenset()):
    """Short descriptions of what is wrong with a light."""
    ls = ob.light_settings
    out = []
    if ob.name in doubled:
        out.append("radiates twice with another part of its lamp")
    if ls.showcorona and ls.corona <= 0.0:
        out.append("corona on but Corona Size 0")
    has_poly = ob.type == 'MESH' and ls.showpoly and len(ob.data.polygons) > 0
    if not ls.showcorona and not has_poly and not ls.radiate:
        out.append("no corona, polygon or radiation - invisible")
    p = burst_problem(ls)
    if p:
        out.append("Multi-Flash: " + p)
    p = bright_problem(ls, has_poly)
    if p:
        out.append(p)
    if ls.radiate:
        pts = radiation_points(ls)
        for piece in radiation_pieces(pts):
            g = [space.to_game(q) for q in piece]
            if 0.5 * ((g[2] - g[0]).cross(g[3] - g[1])).length < 1.0:
                out.append("radiation area flat or in a line")
                break
        if len(pts) > 4 and not is_convex(pts):
            out.append("radiation outline not convex")
        p = radiation_problem(pts)
        if p:
            out.append(p + " - Make Rectangle")
    if PAIR_ID in ob and pair_partner(ob) is None:
        out.append("mirror pair broken (partner deleted or copied) - Unlink")
    return out


def doubled_coronas(lights, space, dist=0.5):
    """Lights whose corona is drawn on top of another light's: same spot
    (dist game units), colour, size class and timing - each but the first
    (the corona would look twice as bright)."""
    out, seen = [], []
    for ob in lights:
        ls = ob.light_settings
        if not ls.showcorona or ls.corona <= 0.0 or not ob.visible_get():
            continue
        g = space.to_game(ob.matrix_world.translation)
        key = (tuple(round(c, 2) for c in ls.lightcolor), ls.coronatex_name,
               round(ls.flashfreq, 3), round(ls.flashoffs, 3), ls.lightvis)
        for g2, key2 in seen:
            if key2 == key and (g - g2).length <= dist:
                out.append(ob)
                break
        else:
            seen.append((g, key))
    return out


def _scene_lights(context):
    names = {o.name for o in context.scene.objects}
    return [o for o in bpy.data.objects if o.name in names and _is_light(o)]


def _doubled(context, space):
    return {o.name for pair in double_radiation(_scene_lights(context), space) for o in pair}


# The problems of every light, worked out once per Light Manager redraw: its
# summary line, its list and the rows of the active light all need them, and
# light_problems is the slow part of the panel. Set only while
# EM4_PT_manager.draw runs (the list's filter_items runs inside it).
_draw_memo = {}


def _problems_for(context, lights):
    """{object pointer: light_problems} of these lights, from the Light
    Manager redraw that is running, else worked out now."""
    memo = _draw_memo.get("problems")
    if memo is not None and all(o.as_pointer() in memo for o in lights):
        return memo
    space = _space(context)
    doubled = _doubled(context, space)
    return {o.as_pointer(): light_problems(o, space, doubled) for o in lights}


def manager_shown(context):
    """The lights the Light Manager shows with the scene's filter settings
    (the name filter of the list itself not included)."""
    s = context.scene.em4_lights
    lights = _scene_lights(context)
    probs = _problems_for(context, lights) if s.manager_problems else {}
    out = []
    from .workbench import light_color
    for ob in lights:
        if s.manager_type != 'ALL' and ob.light_settings.lighttype != s.manager_type:
            continue
        if s.manager_color != 'ALL' and light_color(ob.light_settings) != s.manager_color:
            continue
        if s.manager_problems and not probs[ob.as_pointer()]:
            continue
        if not _group_ok(s.manager_group, ob):
            continue
        out.append(ob)
    return out


def _group_ok(group, ob):
    ls = ob.light_settings
    if group == 'ALL':
        return ob.visible_get()
    if group == 'HIDDEN':
        return not ob.visible_get()
    if not ob.visible_get():
        return False
    return {
        'SELECTED': lambda: ob.select_get(),
        'BAR': lambda: BAR_ID in ob,
        'LOOSE': lambda: BAR_ID not in ob,
        'PAIRED': lambda: PAIR_ID in ob,
        'FLASHING': lambda: ls.flashfreq > STEADY_FREQ,
        'STEADY': lambda: ls.flashfreq <= STEADY_FREQ,
        'NO_SOURCE': lambda: ob.type == 'MESH' and ls.poly_source is None,
    }.get(group, lambda: True)()


_list_problems = {}
_list_period = {"p": 0.0}


def manager_sort_key(s):
    from .export_e4p import _natural_key
    from .workbench import COLOR_ORDER, light_color
    if s.manager_sort == 'TYPE':
        return lambda o: (o.light_settings.lighttype, _natural_key(o.name))
    if s.manager_sort == 'FREQ':
        return lambda o: (o.light_settings.flashfreq, o.light_settings.flashoffs, _natural_key(o.name))
    if s.manager_sort == 'COLOR':
        return lambda o: (COLOR_ORDER.get(light_color(o.light_settings), 99), _natural_key(o.name))
    if s.manager_sort == 'ADDED':
        return lambda o: (o.light_settings.light_index or 1 << 30, _natural_key(o.name))
    if s.manager_sort == 'BAR':
        return lambda o: ((0, int(o[BAR_ID]), int(o.get(BAR_INDEX, 0))) if BAR_ID in o else
                          (1, int(o[PAIR_ID]), int(o.get(PAIR_ROLE, 0))) if PAIR_ID in o else
                          (2, 0, 0), _natural_key(o.name))
    if s.manager_sort == 'SIDE':
        space = GameSpaceCache.get()

        def side_key(o):
            g = space.to_game(o.matrix_world.translation)
            return ({'L': 0, 'C': 1, 'R': 2}[_side_of(space, o)], -round(g.x, 1), _natural_key(o.name))
        return side_key
    return lambda o: _natural_key(o.name)


class GameSpaceCache:
    @staticmethod
    def get():
        return gamedata.GameSpace.from_scene(bpy.context.scene)


def manager_sorted(context):
    """The lights the Light Manager shows, in its order."""
    return sorted(manager_shown(context), key=manager_sort_key(context.scene.em4_lights))


class EM4_UL_lights(bpy.types.UIList):
    """Every EM4 light of the scene"""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        ob = item
        ls = ob.light_settings
        row = layout.row(align=True)
        split = row.split(factor=0.42, align=True)
        warn = _list_problems.get(ob.name)
        name_icon = 'ERROR' if warn else ('MESH_PLANE' if ob.type == 'MESH' else 'LIGHT_POINT')
        if context.scene.em4_lights.manager_sort == 'ADDED':
            n = split.row(align=True)
            n.alignment = 'LEFT'
            sub = n.row(align=True)
            sub.active = False
            sub.label(text="%d" % ls.light_index)
            n.prop(ob, "name", text="", emboss=False, icon=name_icon)
        else:
            split.prop(ob, "name", text="", emboss=False, icon=name_icon)
        r = split.row(align=True)
        r.prop(ls, "lightcolor", text="")
        s = context.scene.em4_lights
        tag = _tag(ob)
        if s.manager_timeline:
            r.label(text=timeline(ls, _list_period.get("p", 0.0), 16))
        else:
            # a selected light's edit goes to every selected light
            r.prop(ls, "edit_flashfreq", text="")
            r.prop(ls, "edit_flashoffs", text="")
        if tag:
            t = r.row(align=True)
            t.active = False
            t.label(text=tag)
        r.prop(ls, "radiate", text="", icon='LIGHT_SPOT')

    def filter_items(self, context, data, propname):
        objs = getattr(data, propname)
        shown = manager_shown(context)
        keep = {o.name for o in shown}
        probs = _problems_for(context, shown)
        _list_problems.clear()
        _list_problems.update({o.name: probs[o.as_pointer()] for o in shown})
        _list_period["p"] = max((cycle_seconds(o.light_settings.flashfreq) for o in shown
                                 if o.light_settings.flashfreq > STEADY_FREQ), default=0.0)
        flags = []
        for ob in objs:
            ok = ob.name in keep
            if ok and self.filter_name:
                ok = self.filter_name.lower() in ob.name.lower()
            flags.append(self.bitflag_filter_item if ok else 0)
        if self.use_filter_invert:
            flags = [0 if f else self.bitflag_filter_item for f in flags]
        s = context.scene.em4_lights
        okey = manager_sort_key(s)
        lights_ok = {o.name for o in shown}
        # only lights are drawn; other objects sort after them
        key = lambda i: (0, okey(objs[i])) if objs[i].name in lights_ok else (1, [], i)
        ordered = sorted(range(len(objs)), key=key)
        order = [0] * len(objs)
        for new, old in enumerate(ordered):
            order[old] = new
        return flags, order


class EM4_OT_manager_select(bpy.types.Operator):
    """Select every light the Light Manager shows (type / problem filter)"""
    bl_idname = "em4.manager_select"
    bl_label = "Select Shown"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        shown = manager_shown(context)
        for o in context.selected_objects:
            o.select_set(False)
        n = 0
        for o in shown:
            if o.visible_get():
                o.select_set(True)
                n += 1
        if n:
            context.view_layer.objects.active = next(o for o in shown if o.select_get())
        self.report({'INFO'}, "Selected %d light%s" % (n, "" if n == 1 else "s"))
        return {'FINISHED'}


class EM4_PT_manager(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_em4bl_manager"
    bl_label = "Light Manager"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM4 Light"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        _draw_memo["problems"] = _problems_for(context, _scene_lights(context))
        try:
            EM4_PT_manager._draw(self, context)     # any self with a layout
        finally:
            _draw_memo.clear()

    def _draw(self, context):
        layout = self.layout
        s = context.scene.em4_lights
        st = manager_stats(context)
        col = layout.column(align=True)
        col.label(text="%d lights, %d coronas, %d radiating, %d flashing, %d bar%s" % (
            st["lights"], st["coronas"], st["radiating"], st["flashing"], st["bars"],
            "" if st["bars"] == 1 else "s"), icon='LIGHT')
        row = col.row(align=True)
        row.label(text="%d polygons shown" % st["polys"], icon='MESH_PLANE')
        if st["problems"]:
            row.alert = True
            row.label(text="%d with problems" % st["problems"], icon='ERROR')
        if st["hidden"]:
            row = col.row(align=True)
            row.alert = True
            row.label(text="%d hidden: not exported" % st["hidden"], icon='HIDE_ON')
            row.operator("em4.manager_isolate", text="Show All").show_all = True
        row = layout.row(align=True)
        row.prop(s, "manager_group", text="")
        row.prop(s, "manager_type", text="")
        row.prop(s, "manager_color", text="")
        row.prop(s, "manager_problems", text="", icon='ERROR')
        row = layout.row(align=True)
        row.prop(s, "manager_sort", text="Sort")
        sub = row.row(align=True)
        sub.enabled = s.manager_sort != 'ADDED'
        sub.operator("em4.manager_apply_order", text="", icon='SORTSIZE')
        row.prop(s, "manager_timeline", text="", icon='SEQ_STRIP_DUPLICATE')
        layout.template_list("EM4_UL_lights", "", bpy.data, "objects", s, "manager_index", rows=8)
        row = layout.row(align=True)
        row.operator("em4.manager_select", icon='RESTRICT_SELECT_OFF')
        row.operator_menu_enum("em4.manager_select_same", "mode", text="Select Same",
                               icon='RESTRICT_SELECT_OFF')
        row = layout.row(align=True)
        row.operator("em4.manager_isolate", icon='HIDE_OFF')
        row.operator("em4.manager_isolate", text="Show All", icon='HIDE_ON').show_all = True
        row = layout.row(align=True)
        row.operator("em4.manager_rename", text="Batch Rename...", icon='SORTALPHA')
        row.operator("em4.check_prototype", icon='CHECKMARK')
        row = layout.row(align=True)
        row.operator("em4.flash_pattern", icon='TIME')
        row = layout.row(align=True)
        row.operator("em4.radiation_auto", icon='LIGHT_SPOT')
        row.operator("em4.radiation_rectangle", icon='MESH_PLANE')
        row = layout.row(align=True)
        row.operator("em4.build_lightbar", icon='MESH_PLANE')
        ob = context.active_object
        if _is_light(ob):
            probs = _problems_for(context, [ob])[ob.as_pointer()]
            col = layout.column(align=True)
            for p in probs:
                alert_label(col, "%s: %s" % (ob.name, p))


# --- Light Manager tools ----------------------------------------------------

def _side_of(space, ob, tol=3.0):
    y = space.to_game(ob.matrix_world.translation).y
    return 'L' if y > tol else ('R' if y < -tol else 'C')


def manager_stats(context):
    """Counts for the Light Manager's summary line."""
    lights = _scene_lights(context)
    probs = _problems_for(context, lights)
    bars = {int(o[BAR_ID]) for o in lights if BAR_ID in o}
    return {
        "lights": len(lights),
        "coronas": sum(1 for o in lights if o.light_settings.showcorona),
        "radiating": sum(1 for o in lights if o.light_settings.radiate),
        "flashing": sum(1 for o in lights if o.light_settings.flashfreq > STEADY_FREQ),
        "bars": len(bars),
        "hidden": sum(1 for o in lights if not o.visible_get()),
        "problems": sum(1 for o in lights if probs[o.as_pointer()]),
        "polys": sum(len(o.data.polygons) for o in lights
                     if o.type == 'MESH' and o.light_settings.showpoly),
    }


class EM4_OT_manager_select_same(bpy.types.Operator):
    """Select every light like the active one: same timing, colour, type, light bar or mirror pair (Shift: add to the selection)"""
    bl_idname = "em4.manager_select_same"
    bl_label = "Select Same"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(name="Same", default='TIMING', items=[
        ('TIMING', "Timing", "Same Flash Frequency and Offset (and Multi-Flash)"),
        ('FREQ', "Speed", "Same Flash Frequency, any offset"),
        ('COLOR', "Colour", "Same colour"),
        ('TYPE', "Type", "Same light type"),
        ('BAR', "Light Bar", "Lamps of the same light bar"),
        ('PAIR', "Mirror Partner", "The light and its mirror partner"),
        ('SIDE', "Side", "Lights on the same side of the vehicle")])
    extend: BoolProperty(name="Extend", default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _is_light(context.active_object)

    def invoke(self, context, event):
        self.extend = event.shift
        return self.execute(context)

    def execute(self, context):
        from .workbench import light_color
        act = context.active_object
        a = act.light_settings
        space = _space(context)

        def burst(ls):
            return [(round(f.flashfreq, 3), round(f.flashoffs, 3)) for f in ls.extra_flashes]
        test = {
            'TIMING': lambda o: (abs(o.light_settings.flashfreq - a.flashfreq) < 1e-3 and
                                 abs(o.light_settings.flashoffs - a.flashoffs) < 1e-3 and
                                 burst(o.light_settings) == burst(a)),
            'FREQ': lambda o: abs(o.light_settings.flashfreq - a.flashfreq) < 1e-3,
            'COLOR': lambda o: light_color(o.light_settings) == light_color(a),
            'TYPE': lambda o: o.light_settings.lighttype == a.lighttype,
            'BAR': lambda o: BAR_ID in act and o.get(BAR_ID) == act[BAR_ID],
            'PAIR': lambda o: o == act or o == pair_partner(act),
            'SIDE': lambda o: _side_of(space, o) == _side_of(space, act),
        }[self.mode]
        if not self.extend:
            for o in context.selected_objects:
                o.select_set(False)
        n = 0
        for o in _scene_lights(context):
            if o.visible_get() and test(o):
                o.select_set(True)
                n += 1
        act.select_set(True)
        self.report({'INFO'}, "%d light%s with the same %s" % (
            n, "" if n == 1 else "s", self.mode.lower().replace("_", " ")))
        return {'FINISHED'}


class EM4_OT_manager_isolate(bpy.types.Operator):
    """Hide every EM4 light the Light Manager does not show (filters), to work on a few. Hidden lights are not exported: Show All Lights before exporting (Check Prototype warns)"""
    bl_idname = "em4.manager_isolate"
    bl_label = "Isolate Shown"
    bl_options = {'REGISTER', 'UNDO'}

    show_all: BoolProperty(name="Show All Lights", default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        lights = _scene_lights(context)
        if self.show_all:
            n = 0
            for o in lights:
                if o.hide_get():
                    o.hide_set(False)
                    n += 1
            self.report({'INFO'}, "%d light%s shown again" % (n, "" if n == 1 else "s"))
            return {'FINISHED'}
        keep = {o.name for o in manager_shown(context)}
        n = 0
        for o in lights:
            hide = o.name not in keep
            if hide and o.select_get():
                o.select_set(False)
            o.hide_set(hide)
            n += hide
        self.report({'WARNING'} if n else {'INFO'},
                    "%d light%s hidden - hidden lights are not exported" % (n, "" if n == 1 else "s"))
        return {'FINISHED'}


class EM4_OT_manager_rename(bpy.types.Operator):
    """Rename the lights the Light Manager shows by a pattern: light type, side (L / R / C) and a number front to back on each side - e.g. 'Blue Light L 01'"""
    bl_idname = "em4.manager_rename"
    bl_label = "Batch Rename"
    bl_options = {'REGISTER', 'UNDO'}

    pattern: StringProperty(name="Names", default="{type} {side} {n:02}",
                            description="{type} {side} {n} {colour} {bar} {name}")
    only_selected: BoolProperty(name="Only Selected", default=False,
                                description="Only the selected lights the list shows")

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(manager_shown(context))

    def invoke(self, context, event):
        self.pattern = context.scene.em4_lights.manager_rename
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "pattern")
        layout.prop(self, "only_selected")
        obs = self._targets(context)
        names = self._names(context, obs)
        col = layout.column(align=True)
        col.label(text="%d light%s, e.g.:" % (len(obs), "" if len(obs) == 1 else "s"))
        for o in obs[:4]:
            col.label(text="%s  ->  %s" % (o.name, names.get(o.name, "?")))

    def _targets(self, context):
        obs = manager_shown(context)
        if self.only_selected:
            obs = [o for o in obs if o.select_get()]
        return obs

    def _names(self, context, obs):
        from .properties import LIGHT_TYPE_NAMES
        from .workbench import light_color
        space = _space(context)
        groups = {}
        for o in obs:
            g = space.to_game(o.matrix_world.translation)
            side = _side_of(space, o)
            key = (side, o.light_settings.lighttype if "{type}" in self.pattern else "")
            groups.setdefault(key, []).append((-g.x, -g.z, o))
        out = {}
        for (side, _t), items in groups.items():
            items.sort(key=lambda e: (e[0], e[1], e[2].name))
            for n, (_x, _z, o) in enumerate(items, 1):
                ls = o.light_settings
                try:
                    out[o.name] = self.pattern.format(
                        type=LIGHT_TYPE_NAMES.get(ls.lighttype, "Light"), side=side, n=n,
                        colour=light_color(ls).title(), color=light_color(ls).title(),
                        bar=int(o.get(BAR_ID, 0)), name=o.name).strip()
                except (KeyError, ValueError, IndexError):
                    out[o.name] = o.name
        return out

    def execute(self, context):
        obs = self._targets(context)
        names = self._names(context, obs)
        context.scene.em4_lights.manager_rename = self.pattern
        # two passes: a new name may be another light's old one
        for o in obs:
            o.name = "~em4tmp~" + o.name
        n = 0
        for o in obs:
            old = o.name[len("~em4tmp~"):]
            o.name = names.get(old, old)
            n += o.name != old
        self.report({'INFO'}, "Renamed %d light%s" % (n, "" if n == 1 else "s"))
        return {'FINISHED'}


def _tag(ob):
    if BAR_ID in ob:
        return "B%d.%d" % (int(ob[BAR_ID]), int(ob.get(BAR_INDEX, 0)) + 1)
    if PAIR_ID in ob:
        return "P%d%s" % (int(ob[PAIR_ID]), "'" if ob.get(PAIR_ROLE) else "")
    return ""


def manager_index_update(self, context):
    i = self.manager_index
    if not 0 <= i < len(bpy.data.objects):
        return
    ob = bpy.data.objects[i]
    if ob.name not in context.view_layer.objects or context.mode != 'OBJECT':
        return
    for o in context.selected_objects:
        o.select_set(False)
    if ob.visible_get():
        ob.select_set(True)
    context.view_layer.objects.active = ob


# ---------------------------------------------------------------------------
# Auto Corona Size
# ---------------------------------------------------------------------------

class EM4_OT_corona_auto(bpy.types.Operator):
    """Size the corona of every selected light by its kind of lamp and its size: light bar lamps about 15, side lamps 10, markers from 9, head and tail lights 12 to 15, bigger lamps a little bigger, never over 25. The game draws a corona the same size on screen at any distance"""
    bl_idname = "em4.corona_auto"
    bl_label = "Auto Corona Size"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(_selected_lights(context))

    def execute(self, context):
        from .shapes import CORONA_ROLE_NAMES, auto_corona_size
        space = _space(context)
        done, bars = {}, {}
        by_role = {}
        others = warning_lights(context.scene)
        lights = _selected_lights(context)
        for ob in lights:
            # a built bar lamp's parts are one lamp: size them together
            bid = ob.get(BAR_ID)
            unit = [ob]
            if bid is not None:
                if bid not in bars:
                    bars[bid] = bar_units(bid)
                unit = bars[bid].get(int(ob.get(BAR_INDEX, 0)), [ob])
            key = tuple(sorted(o.name for o in unit))
            if key not in done:
                role = corona_role(unit, space, others=others)
                done[key] = auto_corona_size(unit, space, role)
                by_role.setdefault(role, []).append(done[key])
            ob.light_settings.corona = done[key]

        def span(v):
            return "%g" % v[0] if v[0] == v[-1] else "%g - %g" % (v[0], v[-1])
        self.report({'INFO'}, "Corona Size of %d light%s: %s" % (
            len(lights), "" if len(lights) == 1 else "s", ", ".join(
                "%s %s" % (CORONA_ROLE_NAMES[r], span(sorted(by_role[r])))
                for r in CORONA_ROLE_NAMES if r in by_role)))
        preview._tag_redraw()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Centre Corona
# ---------------------------------------------------------------------------

class EM4_OT_center_corona(bpy.types.Operator):
    """Move the corona (the light's origin) to the middle of its own polygons. The polygons stay where they are"""
    bl_idname = "em4.center_corona"
    bl_label = "Centre Corona"
    bl_options = {'REGISTER', 'UNDO'}

    method: EnumProperty(name="Centre", default='AREA', items=[
        ('AREA', "Polygon Centre", "Middle of the polygons, weighted by their size (inside "
                                   "the model with 'Corona Inside Model')"),
        ('BOUNDS', "Bounds Centre", "Middle of the box around the polygons")])

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(
            o.type == 'MESH' and o.data.polygons for o in _selected_lights(context))

    def execute(self, context):
        space = _space(context)
        moved = []
        for ob in _selected_lights(context):
            if ob.type != 'MESH' or not ob.data.polygons:
                continue
            me = ob.data
            if self.method == 'AREA':
                from .shapes import place_corona
                before = ob.matrix_world.translation.copy()
                place_corona(ob, space)
                d = (space.to_game(ob.matrix_world.translation) - space.to_game(before)).length
                if d > 1e-6:
                    moved.append((ob.name, d))
                continue
            # 'BOUNDS': the middle of the box around the polygons
            cos = [me.vertices[i].co for p in me.polygons for i in p.vertices]
            c = Vector([(min(v[i] for v in cos) + max(v[i] for v in cos)) * 0.5
                        for i in range(3)])
            if c.length < 1e-9:
                continue
            if me.users > 1:            # linked duplicate: give it its own mesh
                ob.data = me = me.copy()
            kids = [(k, k.matrix_world.copy()) for k in ob.children]
            before = ob.matrix_world.translation.copy()
            me.transform(Matrix.Translation(-c))
            me.update()
            ob.matrix_world = ob.matrix_world @ Matrix.Translation(c)
            for k, mw in kids:
                k.matrix_world = mw
            moved.append((ob.name, (space.to_game(ob.matrix_world.translation)
                                    - space.to_game(before)).length))
        preview.clear_poly_cache()
        if not moved:
            self.report({'INFO'}, "Coronas already in the middle")
        elif len(moved) == 1:
            self.report({'INFO'}, "Corona of '%s' moved %.1f game units to the middle of its "
                                  "polygons" % moved[0])
        else:
            self.report({'INFO'}, "Centred the corona of %d lights" % len(moved))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Halogen rotator: Emergency 4 cannot turn a light, so the rotator is an
# illusion made of timing. N corona-only beams sit in a ring around the lamp
# and flash one after another (Flash Offset steps of 1/N, the Intensity Limit
# set so each beam is on for a bit more than its 1/N of a turn) - the light
# seems to go round. Each beam can throw a radiation cone outward, so the
# light also sweeps over the ground. The lens polygons flicker at the beam
# rate.
# ---------------------------------------------------------------------------

ROT_OF = "em4_rotator_of"       # on a beam: name of its rotator lamp
ROT_ON = "em4_rotator"          # on the lamp: number of beams
ROT_ORIG = "em4_rotator_orig"   # on the lamp: its own settings before (JSON)
_ROT_KEEP = ("enable", "showcorona", "showpoly", "radiate", "flashfreq", "flashoffs",
             "intensitylimit", "flash_burst", "burst_gap", "burst_custom")
ROTATOR_WARNING = (
    "Emergency 4 has no rotating lights.",
    "This fakes one: beams around the lamp flash one",
    "after another (Flash Offset / Intensity Limit), so",
    "the light seems to turn and sweep the ground.",
    "Every beam is one more light in the prototype.",
)


def rotator_beams(ob):
    return sorted((o for o in bpy.data.objects if o.get(ROT_OF) == ob.name),
                  key=lambda o: o.name)


def rotator_hub(ob):
    """The rotator lamp of a beam (or ob itself when it is one), or None."""
    if ob is None:
        return None
    if ROT_ON in ob:
        return ob
    name = ob.get(ROT_OF)
    return bpy.data.objects.get(name) if name else None


def beam_duty(count, overlap=1.3):
    """Part of a turn each beam is on: a bit more than its share, so the beams
    run into each other like a real sweep (at most half - the longest flash
    the game can do)."""
    return min(overlap / count, 0.5)


def _restore_hub(hub):
    import json
    data = hub.get(ROT_ORIG)
    if data:
        try:
            for k, v in json.loads(data).items():
                if hasattr(hub.light_settings, k):
                    setattr(hub.light_settings, k, v)
        except (ValueError, TypeError):
            pass
    for k in (ROT_ON, ROT_ORIG):
        hub.pop(k, None)


def remove_rotator(hub):
    n = 0
    for b in rotator_beams(hub):
        bpy.data.objects.remove(b, do_unlink=True)
        n += 1
    _restore_hub(hub)
    return n


# each rotator beam is one rectangle with a headlight beam starting at the lamp
ROTATOR_LIGHTMAP = "headlight.tga"


class EM4_OT_make_rotator(bpy.types.Operator):
    """Fake a halogen rotating beacon (Emergency 4 cannot turn lights): beams around the lamp flash one after another so the light seems to turn and sweep the ground"""
    bl_idname = "em4.make_rotator"
    bl_label = "Halogen Rotator"
    bl_options = {'REGISTER', 'UNDO'}

    count: IntProperty(name="Beams", default=6, min=3, max=12,
                       description="More beams = smoother turning, but each is one more light")
    turns: FloatProperty(name="Turns per Second", default=2.0, min=0.2, max=10.0,
                         description="Rotation speed (2 = 120 rpm, a typical halogen rotator)")
    clockwise: BoolProperty(name="Clockwise", default=True,
                            description="Turning direction seen from above")
    start: FloatProperty(name="Start Offset", default=0.0, min=0.0, max=1.0,
                         description="Shift the rotation in time (part of a turn), e.g. 0.5 "
                                     "for a second rotator that runs against this one")
    overlap: FloatProperty(name="Beam Overlap", default=1.3, min=0.8, max=2.5,
                           description="How long each beam is on, in beam slots (1 = each "
                                       "beam exactly its share of a turn, more = softer sweep)")
    radius: FloatProperty(name="Ring Radius", default=0.0, min=0.0, max=200.0,
                          description="Distance of the beams from the corona, game units "
                                      "(0 = the edge of the lens)")
    corona_scale: FloatProperty(name="Beam Corona", default=1.0, min=0.1, max=3.0,
                                description="Beam corona size as a part of the lamp's")
    radiation: BoolProperty(name="Sweeping Radiation", default=True,
                            description="Each beam throws a cone outward, so the light sweeps "
                                        "round on the ground")
    reach: FloatProperty(name="Beam Reach", default=0.0, min=0.0, max=2000.0,
                         description="Length of each beam's cone on the ground, game units "
                                     "(0 = from the height and corona size)")
    lens: EnumProperty(name="Lens Polygons", default='FLICKER', items=[
        ('FLICKER', "Flicker", "The lens flashes with every beam (looks lit from every side)"),
        ('STEADY', "Steady", "The lens is lit all the time"),
        ('OFF', "Off", "No lens polygons")])

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return context.mode == 'OBJECT' and ob is not None and (
            _is_light(ob) or ROT_ON in ob) and ROT_OF not in ob

    def invoke(self, context, event):
        hub = context.active_object
        if ROT_ON in hub:
            self.count = int(hub[ROT_ON])
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        box.alert = True
        col = box.column(align=True)
        for i, line in enumerate(ROTATOR_WARNING):
            col.label(text=line, icon='ERROR' if i == 0 else 'BLANK1')
        layout.use_property_split = True
        layout.prop(self, "count")
        layout.prop(self, "turns")
        layout.prop(self, "clockwise")
        layout.prop(self, "start")
        layout.prop(self, "overlap")
        layout.prop(self, "radius")
        layout.prop(self, "corona_scale")
        layout.prop(self, "lens")
        layout.prop(self, "radiation")
        sub = layout.row()
        sub.active = self.radiation
        sub.prop(self, "reach")

    def execute(self, context):
        import json
        from .operators import read_light_settings, write_light_settings
        hub = context.active_object
        if ROT_ON in hub:
            remove_rotator(hub)         # rebuild from the lamp's own settings
        hl = hub.light_settings
        orig = {k: (tuple(v) if not isinstance(v, (str, bool, int, float)) else v)
                for k in _ROT_KEEP for v in [getattr(hl, k)]}
        space = _space(context)
        frame = ModelFrame.from_scene(context, space)
        mw = hub.matrix_world
        g = space.to_game(mw.translation)
        n = self.count
        # ring radius: the lens edge, measured on the ground plane
        r = self.radius
        if r <= 0.0:
            if hub.type == 'MESH' and hub.data.vertices:
                r = max((space.to_game(mw @ v.co) - g).xy.length for v in hub.data.vertices) * 0.9
            r = max(r, 1.0)
        duty = beam_duty(n, self.overlap)
        limit = limit_for_duty(duty)
        b = _brightness(hl)
        H = max(g.z - frame.ground, 0.0)
        reach = self.reach if self.reach > 0.0 else (90.0 + 0.6 * H) * b
        spread = min(360.0 / n * 1.15, 100.0)
        near = min(max(1.5 * hl.corona, 10.0), 60.0) if hl.corona > 0 else 15.0
        # turning direction seen from above in Blender (whatever the axis setup)
        a0 = space.to_blender((1.0, 0.0, 0.0))
        a1 = space.to_blender((0.0, 1.0, 0.0))
        up = space.to_blender((0.0, 0.0, 1.0))
        ccw_positive = a0.cross(a1).dot(up) > 0.0     # game +x -> +y turns counter-clockwise
        sign = -1.0 if self.clockwise == ccw_positive else 1.0
        settings = read_light_settings(hl)
        settings.update(showcorona=True, showpoly=False, flash_burst='1', burst_custom=False)
        cols = hub.users_collection or [context.scene.collection]
        beams = []
        for k in range(n):
            a = sign * 2.0 * math.pi * k / n
            d = Vector((math.cos(a), math.sin(a), 0.0))
            pos = g + d * r
            e = bpy.data.objects.new("%s Rot%02d" % (hub.name, k + 1), None)
            e.empty_display_type = 'SPHERE'
            e.empty_display_size = space.length_to_blender(max(r * 0.3, 0.5))
            for c in cols:
                c.objects.link(e)
            e.matrix_world = Matrix.Translation(space.to_blender(pos))
            ls = e.light_settings
            write_light_settings(ls, settings)
            ls.corona = hl.corona * self.corona_scale
            ls.flashfreq = self.turns * OFFSET_CYCLE     # one turn = one flash cycle
            # beam k peaks k/n of a turn after beam 0 (a bigger offset peaks earlier)
            ls.flashoffs = round(((self.start - k / n) % 1.0) * OFFSET_CYCLE, 4)
            ls.intensitylimit = limit
            ls.capint = True
            ls.radiate = self.radiation
            if self.radiation:
                from .properties import set_radiation_points
                beam = beam_rectangle(ROTATOR_LIGHTMAP, Vector((pos.x, pos.y)), d, reach,
                                      cone_width(reach, math.radians(spread) * 0.5, near))
                set_radiation_points(ls, [space.to_blender((p.x, p.y, frame.ground))
                                          for p in beam])
                ls.lightmap_name = ROTATOR_LIGHTMAP
            e[ROT_OF] = hub.name
            beams.append(e)
        hub[ROT_ORIG] = json.dumps(orig)
        hub[ROT_ON] = n
        if hub.type == 'MESH' and self.lens != 'OFF':
            hl.showcorona = False
            hl.radiate = False
            hl.showpoly = True
            hl.flash_burst = '1'
            hl.burst_custom = False
            if self.lens == 'STEADY':
                hl.flashfreq = 0.0
            else:
                hl.flashfreq = min(self.turns * OFFSET_CYCLE * n, 20.0)
                hl.flashoffs = (self.start % 1.0) * OFFSET_CYCLE
                hl.intensitylimit = 0.5
        else:
            hl.enable = False           # the hub only marks the middle; the beams are the light
        for o in context.selected_objects:
            o.select_set(False)
        for e in beams:
            e.select_set(True)
        hub.select_set(True)
        context.view_layer.objects.active = hub
        self.report({'WARNING'}, "Rotator faked with %d beams (%d extra lights): each on %d%% "
                                 "of a turn, %.1f turns / s - Emergency 4 cannot turn lights"
                    % (n, n, round(duty * 100), self.turns))
        return {'FINISHED'}


class EM4_OT_remove_rotator(bpy.types.Operator):
    """Delete the rotator's beams and give the lamp back its own settings"""
    bl_idname = "em4.remove_rotator"
    bl_label = "Remove Rotator"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and rotator_hub(context.active_object) is not None

    def execute(self, context):
        hub = rotator_hub(context.active_object)
        n = remove_rotator(hub)
        if not hub.light_settings.enable:
            hub.light_settings.enable = True
        context.view_layer.objects.active = hub
        hub.select_set(True)
        self.report({'INFO'}, "Removed %d beams from '%s'" % (n, hub.name))
        return {'FINISHED'}


def draw_rotator(layout, ob):
    """Rotator part of the Flashing box."""
    hub = rotator_hub(ob)
    if hub is None:
        layout.operator("em4.make_rotator", text="Halogen Rotator...", icon='FILE_REFRESH')
        return
    col = layout.column(align=True)
    n = len(rotator_beams(hub))
    if hub == ob:
        col.label(text="Halogen rotator: %d beams" % n, icon='FILE_REFRESH')
    else:
        col.label(text="Beam of the rotator '%s'" % hub.name, icon='FILE_REFRESH')
    col.label(text="Faked with timing - EM4 cannot turn lights", icon='INFO')
    row = layout.row(align=True)
    if hub == ob:
        row.operator("em4.make_rotator", text="Rebuild", icon='FILE_REFRESH')
    row.operator("em4.remove_rotator", text="Remove", icon='X')


# ---------------------------------------------------------------------------
# Light bar builder
# ---------------------------------------------------------------------------

def _corona_for(color):
    r, g, b = color
    if b > max(r, g) * 1.3:
        return "corona5_blue.tga"
    if r > 0.6 and g > 0.45 and b < 0.35:
        return "corona3_yellow.tga"
    if r > max(g, b) * 1.3:
        return "corona3_red.tga"
    return "corona5_white.tga"


SIDE_PATTERN_ITEMS = [
    ('VEHICLE', "Vehicle Sides",
     "As the pattern's Groups: lamps left of the vehicle's centre line against lamps right of "
     "it (a bar on one side of the vehicle flashes all together)"),
    ('HALVES', "Bar Halves in Turn",
     "The bar's own two halves flash in turn (0.0 / 1.0), split at the middle of the row - "
     "also for a bar on one side of the vehicle. With a left and a right bar selected: left "
     "against right"),
    ('CROSS', "Crossover (X)",
     "The outer lamps of one half with the inner lamps of the other half, then the other way "
     "round"),
    ('SWEEP', "Staggered Sweep",
     "Each half flashes lamp by lamp from the middle outwards; the other half does the same "
     "half a cycle later"),
    ('INOUT', "Inside / Outside",
     "The inner lamps of both halves against the outer lamps"),
]


def side_pattern_parts(n, side_pattern):
    """Part of a cycle each of n lamps (in order along the row) flashes
    later, for an even row of 4 or more lamps; None when the side pattern
    does not apply (Vehicle Sides, odd rows, fewer than 4 lamps)."""
    if side_pattern == 'VEHICLE' or n < 4 or n % 2:
        return None
    m = n // 2                              # lamps per half
    out = []
    for k in range(n):
        half = 0 if k < m else 1
        j = (m - 1 - k) if half == 0 else (k - m)     # 0 = next to the middle
        inner = j < (m + 1) // 2
        if side_pattern == 'HALVES':
            late = 0.5 * half
        elif side_pattern == 'CROSS':
            late = 0.5 * (half ^ (0 if inner else 1))
        elif side_pattern == 'INOUT':
            late = 0.0 if inner else 0.5
        else:                                   # SWEEP: middle outwards, halves in turn
            late = 0.5 * half + 0.5 * j / m
        out.append(late)
    return out


def _face_parts(ob, faces, space):
    """The separate parts of a mesh's faces (each LED head / segment): faces
    touching at a corner (also unmerged vertices at the same place) are one
    part, and parts lying over each other seen from the way they face (a
    lens over its reflector) are joined. Parts side by side stay apart, also
    in a second row above or below (2.3: a row of a traffic advisor no
    longer joins the head above it), and pieces less than shapes.TOUCH game
    units apart (faces left unwelded) are one part. Returns [[face index]]
    along the row."""
    from .shapes import lens_groups
    me = ob.data
    mw = ob.matrix_world
    parts = lens_groups(me, faces, to_game=lambda co: space.to_game(mw @ co))
    if len(parts) < 2:
        return parts
    merged = [(part, [space.to_game(mw @ me.vertices[v].co)
                      for v in {v for f in part for v in me.polygons[f].vertices}])
              for part in parts]
    centres = [sum(p, Vector()) / len(p) for _fs, p in merged]
    axis = _row_axis(centres)
    order = sorted(range(len(merged)), key=lambda k: (centres[k][axis], centres[k][1 - axis]))
    return [merged[k][0] for k in order]


def seg_size(src, faces, space):
    """Size of a segment (its faces of src) in game units: the diagonal of
    the box around it."""
    mw = src.matrix_world
    me = src.data
    g = [space.to_game(mw @ me.vertices[v].co)
         for v in {v for f in faces for v in me.polygons[f].vertices}]
    if not g:
        return 0.0
    return (Vector([max(p[i] for p in g) for i in range(3)])
            - Vector([min(p[i] for p in g) for i in range(3)])).length


def _slices(ob, faces, space, n):
    """faces cut into n equal slices along the bar: ([[face index]] without
    the empty slices, number of empty slices)."""
    mw = ob.matrix_world
    gpos = {i: space.to_game(mw @ ob.data.polygons[i].center) for i in faces}
    axis = _row_axis(list(gpos.values()))
    t = {i: g[axis] for i, g in gpos.items()}
    lo, hi = min(t.values()), max(t.values())
    width = (hi - lo) / n if hi > lo else 1.0
    out = [[] for _ in range(n)]
    for i in faces:
        k = min(int((t[i] - lo) / width), n - 1) if hi > lo else 0
        out[k].append(i)
    return [s for s in out if s], sum(1 for s in out if not s)


# ---------------------------------------------------------------------------
# Light bars as a whole: every lamp of a built bar (or traffic advisor, turn
# signals, brake lights) carries the bar's number and its place in the row,
# so the bar can be re-timed, mirrored and shown as a timeline later.
# ---------------------------------------------------------------------------

BAR_ID = "em4_bar"              # same number on every lamp of one bar
BAR_KIND = "em4_bar_kind"       # 'EMERGENCY', 'TA', 'TURN', 'BRAKE'
BAR_INDEX = "em4_bar_index"     # 0 = the vehicle's left end (front end for a row along it)
BAR_COUNT = "em4_bar_count"     # lamps in the bar
BAR_MIRROR = "em4_bar_mirror"   # 0 off, 1 partner half a cycle later, 2 partner in step
BAR_PATTERN = "em4_bar_pattern"  # timing used (shown in the panel)
BAR_SEED = "em4_bar_seed"
BAR_PROPS = (BAR_ID, BAR_KIND, BAR_INDEX, BAR_COUNT, BAR_MIRROR, BAR_PATTERN, BAR_SEED)

BAR_KIND_ITEMS = [
    ('EMERGENCY', "Emergency Light Bar",
     "Warning lamps with a flash pattern, random pairs or LAFD-style drifting pairs"),
    ('TA', "Traffic Advisor",
     "Amber lamps in a row with arrow, chase, scatter and warning patterns (left / right "
     "worked out from where the lamps are)"),
    ('TURN', "Turn Signals",
     "Blinker Left on the vehicle's left side, Blinker Right on its right, amber, timed like the "
     "stock vehicles (2.5 / 0.71)"),
    ('BRAKE', "Brake / Tail Lights", "Brake Light type, red, steady"),
]
_KIND_NAME = {'EMERGENCY': "Lightbar", 'TA': "Traffic Advisor", 'TURN': "Turn Signal",
              'BRAKE': "Brake Light"}
_AUTO_MERGE = {'EMERGENCY': LAMP_SPOT, 'TA': LAMP_SPOT, 'TURN': 20.0, 'BRAKE': 20.0}
AUTO_HEAD = 0.4     # auto merge: a segment this part of the distance across is a lamp head

TIMING_ITEMS = [
    ('PATTERN', "Pattern", "The flash pattern on every lamp, the halves timed by the Side "
                           "Pattern"),
    ('RANDOM', "Random Pairs",
     "Every pair of lamps (mirrored about the middle of the bar) gets its own random burst - "
     "single, double, triple, quad, LED triple, long-short ... - at its own spot in the cycle. "
     "The two lamps of a pair stay half a cycle apart. New seed = new pattern"),
    ('LAFD', "LAFD Random (Pairs Drift)",
     "LAFD triple bursts (2 short + 1 long) on every lamp, every pair at a slightly different "
     "speed, so the pairs slide past each other and the bar never looks the same twice - like "
     "the LAFD rigs. The two lamps of a pair stay half a cycle apart"),
]

# Traffic advisor patterns: (name, description, cycle seconds)
TA_PATTERNS = [
    ('LEFT', "Left Arrow (Build)", "Lamps light one by one from right to left and stay on, then "
                                   "all go dark: traffic passes on the left", 1.2),
    ('RIGHT', "Right Arrow (Build)", "Lamps light one by one from left to right and stay on, "
                                     "then all go dark: traffic passes on the right", 1.2),
    ('CENTER_OUT', "Center Out (Build)", "From the middle to both ends, the lamps stay on: "
                                         "traffic passes on either side", 1.2),
    ('LEFT_CHASE', "Left Chase", "One lamp at a time runs from right to left", 1.0),
    ('RIGHT_CHASE', "Right Chase", "One lamp at a time runs from left to right", 1.0),
    ('CENTER_CHASE', "Center Out Chase", "One lamp each side runs from the middle to the "
                                         "ends", 1.0),
    ('OUTSIDE_IN', "Outside In (Build)", "From both ends to the middle, the lamps stay on", 1.2),
    ('BOUNCE', "Bounce", "One lamp runs to the right end and back (two flashes a cycle)", 1.4),
    ('SCATTER', "Scatter", "The lamps flash in a random order, twice a cycle each (new seed = "
                           "new order)", 0.9),
    ('WARN_HALVES', "Warning: Halves", "Left half against right half, double flashes", 0.8),
    ('WARN_EVEN_ODD', "Warning: Even / Odd", "Every other lamp in turn, double flashes", 0.8),
    ('WARN_ENDS', "Warning: Ends", "The outer lamps left and right in turn, the middle with "
                                   "quick flashes in between", 0.8),
]
TA_ITEMS = [(k, n, d) for k, n, d, _c in TA_PATTERNS]
_TA_CYCLE = {k: c for k, _n, _d, c in TA_PATTERNS}
_TA_NAME = {k: n for k, n, _d, _c in TA_PATTERNS}


def ta_shape(pattern, n, i, seed=0):
    """[(centre, length)] in parts of a cycle for lamp i (0 = left end) of n
    lamps of a traffic advisor."""
    import random
    W = 0.7                                 # the sweep, then a short hold and dark
    mid = (n - 1) / 2.0
    steps = (n + 1) // 2
    r_mid = int(abs(i - mid))               # 0 next to the middle
    md = MIN_DUTY * 1.05

    def build(r, k):
        s, e = W * r / k, W + 0.08
        return [((s + e) * 0.5, e - s)]

    def chase(r, k):
        step = W / k
        return [((r + 0.5) * step, max(step * 1.25, md))]

    def double(c):
        return [(c - 0.07, max(0.08, md)), (c + 0.07, max(0.08, md))]

    if pattern == 'LEFT':
        return build(n - 1 - i, n)
    if pattern == 'RIGHT':
        return build(i, n)
    if pattern == 'CENTER_OUT':
        return build(r_mid, steps)
    if pattern == 'OUTSIDE_IN':
        return build(steps - 1 - r_mid, steps)
    if pattern == 'LEFT_CHASE':
        return chase(n - 1 - i, n)
    if pattern == 'RIGHT_CHASE':
        return chase(i, n)
    if pattern == 'CENTER_CHASE':
        return chase(r_mid, steps)
    if pattern == 'BOUNCE':
        step = 0.5 / max(n, 1)
        d = max(step * 1.25, md)
        a = (i + 0.5) * step
        b = 1.0 - a
        if b - a < 1.5 * d:                 # the turning lamp at the right end
            return [(0.5, b - a + d)]
        if 1.0 - (b - a) < 1.5 * d:         # the left end: back and out again
            return [(0.0, 1.0 - (b - a) + d)]
        return [(a, d), (b, d)]
    if pattern == 'SCATTER':
        rng = random.Random(seed * 7919 + 13)
        first = list(range(n))
        second = list(range(n))
        rng.shuffle(first)
        rng.shuffle(second)
        step = 0.5 / max(n, 1)
        d = max(step * 1.1, md)
        return [((first.index(i) + 0.5) * step, d), (0.5 + (second.index(i) + 0.5) * step, d)]
    if pattern == 'WARN_HALVES':
        if n % 2 and i == n // 2:
            return double(0.25) + double(0.75)
        return double(0.25 if i < n / 2.0 else 0.75)
    if pattern == 'WARN_EVEN_ODD':
        return double(0.25 if i % 2 == 0 else 0.75)
    # WARN_ENDS
    ends = max(1, n // 4)
    if i < ends:
        return double(0.25)
    if i >= n - ends:
        return double(0.75)
    return [(0.0, max(0.08, md)), (0.5, max(0.08, md))]


def shape_flashes(freq, start, shape):
    """[(freq, offset, limit)] of flashes at start + centre (parts of a
    cycle; a later flash has a smaller offset), each on for its length."""
    out = []
    for c, d in shape:
        late = start + c
        out.append((freq, round(((-late) % 1.0) * OFFSET_CYCLE, 4),
                    round(limit_for_duty(min(max(d, MIN_DUTY), 1.0)), 4)))
    return out


def set_flashes(ls, flashes):
    """Give a light these flashes: the first is its own, the others its
    Multi-Flash (Edit Each Flash)."""
    f0, o0, l0 = flashes[0]
    ls.flashfreq = f0
    ls.flashoffs = o0
    ls.intensitylimit = l0
    if f0 > 0.0:
        ls.capint = True
    if len(flashes) > 1:
        set_extra_flashes(ls, flashes[1:])
        ls.burst_custom = True
        ls.flash_burst = str(min(len(flashes), 4))
    else:
        set_extra_flashes(ls, [])
        ls.burst_custom = False
        ls.flash_burst = '1'
    ls.use_pattern = False


# random bursts for 'Random Pairs': (on ms of each flash, dark ms between)
_RANDOM_SHAPES = [
    ([70], 0), ([170], 0), ([50, 50], 60), ([45, 45, 45], 55), ([40, 40, 40, 40], 45),
    ([50, 50, 170], 50), ([140, 50], 70), ([50, 140], 70), ([60, 60], 110),
]


def random_burst(rng, cyc):
    """([(centre, length)] parts of a cycle, length of the burst) - a
    random burst that fits in half a cycle of cyc seconds."""
    ons, gap = rng.choice(_RANDOM_SHAPES)
    ons = [o * rng.uniform(0.85, 1.2) for o in ons]
    gap *= rng.uniform(0.85, 1.25)
    min_on = MIN_DUTY * cyc * 1000.0 * 1.05
    ons = [max(o, min_on) for o in ons]
    gap = max(gap, 0.7 * min_on)
    room = 0.45 * cyc * 1000.0
    while True:
        out, t = [], 0.0
        for o in ons:
            out.append((t + o / 2.0, o))
            t += o + gap
        span = t - gap
        if span <= room or len(ons) == 1:
            break
        ons = ons[:-1]
    span = min(span, room)
    k = 1.0 / (cyc * 1000.0)
    return [(c * k, o * k) for c, o in out], span * k


def mirror_timing(src_ob, dst_ob, shift):
    """dst gets src's flashes (all of them), shift Flash Offset units later
    (1.0 = half a cycle: the opposite side's turn)."""
    a, b = src_ob.light_settings, dst_ob.light_settings
    if src_ob == dst_ob:
        return
    set_extra_flashes(b, [(f.flashfreq, round((f.flashoffs - shift) % OFFSET_CYCLE, 4),
                           f.intensitylimit) for f in a.extra_flashes])
    b.flashfreq = a.flashfreq
    b.flashoffs = round((a.flashoffs - shift) % OFFSET_CYCLE, 4)
    b.intensitylimit = a.intensitylimit
    b.capint = a.capint
    b.burst_gap = a.burst_gap
    b.flash_burst = a.flash_burst
    b.burst_custom = a.burst_custom
    b.use_pattern = False


def bar_units(bar_id):
    """{index: [lamps]} of a bar (a lamp may be several lights: the lit one
    and polygon-only parts)."""
    out = {}
    for ob in bpy.data.objects:
        if ob.get(BAR_ID) == bar_id and _is_light(ob):
            out.setdefault(int(ob.get(BAR_INDEX, 0)), []).append(ob)
    for obs in out.values():
        obs.sort(key=lambda o: (not o.light_settings.showcorona, o.name))
    return out


def bar_rep(obs):
    """The lit light of a lamp."""
    return obs[0]


def _partner_shift(mode):
    return 1.0 if mode == 1 else 0.0


def bar_follow(obs):
    """After the timing of obs was changed by hand: the other parts of each
    lamp follow it, and with 'Mirror Sides' on the partner lamp on the other
    half of the bar gets the same flashes (half a cycle later, or in step).
    The first light in obs wins when both lamps of a pair were changed."""
    done = set()
    for ob in obs:
        if ob is None or ob.name in done or BAR_ID not in ob:
            continue
        units = bar_units(ob[BAR_ID])
        idx = int(ob.get(BAR_INDEX, 0))
        count = int(ob.get(BAR_COUNT, len(units)))
        for o in units.get(idx, []):
            if o != ob:
                mirror_timing(ob, o, 0.0)
            done.add(o.name)
        mode = int(ob.get(BAR_MIRROR, 0))
        pidx = count - 1 - idx
        if mode and pidx != idx:
            for o in units.get(pidx, []):
                if o.name in done:
                    continue
                mirror_timing(ob, o, _partner_shift(mode))
                done.add(o.name)


def bar_lamp_edit(ob, what, value):
    """One lamp's timing from the bar panel (all its flashes follow)."""
    ls = ob.light_settings
    if what == 'flashfreq':
        set_flash_frequency(ls, value)
    elif what == 'flashoffs':
        set_flash_offset(ls, value)
    elif what == 'length':
        set_flash_limit(ls, round(limit_for_duty(value / 100.0), 4))
    ls.use_pattern = False
    bar_follow([ob])


# A lamp's look: colour (Light Color - also its radiation's colour -, Polygon
# Color and a corona texture of that colour) and corona size. One lamp from
# the Light Bar box or the Corona box, its other parts and with Mirror Lamps
# (scene setting) its partner on the other half; or every lamp at once.
BAR_COLOR_ITEMS = [
    ('HALVES', "Halves", "One colour on each half of the bar"),
    ('ALTERNATE', "Alternate", "Every other lamp, mirrored about the middle"),
    ('SAME', "One Colour", "Colour A only"),
    ('RED', "All Red", "Every lamp red (fire apparatus)")]


def scheme_color(scheme, a, b, ku, n):
    """Colour of lamp ku of n in Build Light Bar's order (ku 0 = the end
    the row is sorted from, bar index n - 1)."""
    if scheme == 'SAME':
        return tuple(a)
    if scheme == 'RED':
        return (1.0, 0.0, 0.0)
    if scheme == 'ALTERNATE':
        return tuple(a) if min(ku, n - 1 - ku) % 2 == 0 else tuple(b)
    return tuple(a) if ku < n / 2.0 or (n % 2 == 1 and ku == n // 2) else tuple(b)


def _mirror_look():
    s = getattr(getattr(bpy.context, "scene", None), "em4_lights", None)
    return True if s is None else bool(s.mirror_look)


_FAMILY = {'AMBER': 'YELLOW'}       # amber lamps use the yellow textures
# Build Light Bar's corona textures, by colour group
_GROUP_TEXTURE = {'RED': "corona3_red.tga", 'BLUE': "corona5_blue.tga",
                  'YELLOW': "corona3_yellow.tga", 'WHITE': "corona5_white.tga"}


def _family(group):
    return _FAMILY.get(group, group)


def corona_texture_for(color, ls, near=()):
    """The corona texture of a light that gets this colour: its own when
    that is of the colour already (or its name tells no colour), else one
    that the near lights (its bar), then the scene's lights use for that
    colour, else Build Light Bar's texture of that colour, else the first
    of that colour in the mod / game folders, else white."""
    from .properties import texture_name
    from .workbench import color_of_rgb, corona_color
    want = _family(color_of_rgb(color))
    cur = texture_name(ls, "coronatex_name")
    if cur and (corona_color(cur) == 'OTHER' or _family(corona_color(cur)) == want):
        return cur
    seen = set()
    for o in list(near) + list(bpy.data.objects):
        if o.name in seen or not _is_light(o):
            continue
        seen.add(o.name)
        t = texture_name(o.light_settings, "coronatex_name")
        if t and _family(corona_color(t)) == want:
            return t
    if want in _GROUP_TEXTURE:
        return _GROUP_TEXTURE[want]
    try:
        found = gamedata.list_textures(gamedata.CORONA, bpy.context.scene)
    except (AttributeError, OSError, RuntimeError):
        found = []
    for name in sorted((n for n, _src in found), key=str.lower):
        if _family(corona_color(name)) == want:
            return name
    return _GROUP_TEXTURE['WHITE']


def set_look(obs, what, value, near=()):
    """Colour ('color') or Corona Size ('corona') of these lights."""
    from .properties import CORONA_MAX, clamp, texture_name
    if what == 'corona':
        for o in obs:
            ls = o.light_settings
            v = clamp(value, 0.0, CORONA_MAX, ls.corona)
            if abs(ls.corona - v) > 1e-9:
                ls.corona = v
        return
    for o in obs:
        ls = o.light_settings
        try:
            c = tuple(clamp(value[i], 0.0, 1.0, ls.lightcolor[i]) for i in range(3))
        except (TypeError, IndexError):
            return
        ls.lightcolor = c
        ls.polygoncolor = c
        tex = corona_texture_for(c, ls, near)
        if tex and tex != texture_name(ls, "coronatex_name"):
            ls.coronatex_name = tex


def _look_group(ob):
    """The lamps ob's colour / corona edits are worked out in: the Light Bar
    box's group when ob is in it, else ob's built bar, else None."""
    try:
        g = bar_group(bpy.context)
    except (AttributeError, RuntimeError, ReferenceError, TypeError):
        g = None
    if g is not None and g.index_of(ob) >= 0:
        return g
    if ob is not None and BAR_ID in ob:
        d = bar_units(ob[BAR_ID])
        if d:
            g = BarGroup([d[i] for i in sorted(d)], ob.get(BAR_KIND, 'EMERGENCY'), ob[BAR_ID], ob)
            if g.index_of(ob) >= 0:
                return g
    return None


def lamp_and_partner(g, ob):
    """The lights of ob's lamp and, with Mirror Lamps, of its partner."""
    k = g.index_of(ob)
    out = list(g.units[k])
    p = g.n - 1 - k
    if _mirror_look() and p != k:
        out += g.units[p]
    return out


def bar_lamp_look(ob, what, value):
    """One lamp's colour or corona size from the Light Bar box: all its
    parts, and with Mirror Lamps its partner on the other half."""
    if ob is None:
        return
    g = _look_group(ob)
    if g is None:
        set_look([ob], what, value)
        return
    set_look(lamp_and_partner(g, ob), what, value, g.lights())


def bar_look_all(ob, what, value):
    """Colour or corona size of every lamp of ob's bar (or of the lights
    selected together)."""
    if ob is None:
        return
    g = _look_group(ob)
    obs = g.lights() if g is not None else [ob]
    set_look(obs, what, value, obs)


def bar_look_follow(obs, apply):
    """After a colour or corona edit in the Corona box on obs (all already
    changed): the other parts of each lamp of a built bar get it too, and
    with Mirror Lamps its partner lamp on the other half."""
    done = {o.name for o in obs}
    mirror = _mirror_look()
    bars = {}
    for ob in obs:
        if BAR_ID not in ob:
            continue
        bid = ob[BAR_ID]
        if bid not in bars:
            bars[bid] = bar_units(bid)
        units = bars[bid]
        idx = int(ob.get(BAR_INDEX, 0))
        count = int(ob.get(BAR_COUNT, len(units)))
        targets = list(units.get(idx, []))
        pidx = count - 1 - idx
        if mirror and pidx != idx:
            targets += units.get(pidx, [])
        for o in targets:
            if o.name not in done:
                apply(o.light_settings)
                done.add(o.name)


def _close_groups(points, dist, joinable=None):
    """Indexes of points in groups: points closer than dist (game units) to
    another point of the group (and joinable(i, j), when given)."""
    n = len(points)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i in range(n):
        for j in range(i + 1, n):
            if (points[i] - points[j]).length < dist and (joinable is None or joinable(i, j)):
                a, b = find(i), find(j)
                if a != b:
                    parent[b] = a
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return sorted(groups.values(), key=lambda g: min(g))


def _mirror_mode_of(reps):
    """1 when the lamps of each pair are half a cycle apart, 2 when in step,
    else 0."""
    n = len(reps)
    if n < 2:
        return 0
    modes = set()
    for k in range(n // 2):
        a, b = reps[k].light_settings, reps[n - 1 - k].light_settings
        if abs(a.flashfreq - b.flashfreq) > 1e-4:
            return 0
        d = (a.flashoffs - b.flashoffs) % OFFSET_CYCLE
        if abs(d - 1.0) < 0.05:
            modes.add(1)
        elif d < 0.05 or d > OFFSET_CYCLE - 0.05:
            modes.add(2)
        else:
            return 0
    return modes.pop() if len(modes) == 1 else 0


def time_units(reps, kind, space, opts):
    """Time the lamps of a bar (reps: one light per lamp, index 0 = the
    left / front end). opts: an object with the timing settings (the
    operator). Returns a short description."""
    n = len(reps)
    if kind == 'TA':
        cyc = _TA_CYCLE[opts.ta_pattern]
        freq = opts.frequency if opts.frequency > 0.0 else round(OFFSET_CYCLE / cyc, 4)
        for i, ob in enumerate(reps):
            set_flashes(ob.light_settings,
                        shape_flashes(freq, 0.0, ta_shape(opts.ta_pattern, n, i, opts.seed)))
        return _TA_NAME[opts.ta_pattern]
    if kind == 'TURN':
        for ob in reps:
            ls = ob.light_settings
            set_flashes(ls, [(opts.frequency or 2.5, 0.0, 0.71)])
        return "blinkers 2.5 / 0.71"
    if kind == 'BRAKE':
        for ob in reps:
            _steady(ob.light_settings)
        return "steady"
    # emergency
    if opts.timing == 'PATTERN':
        apply_pattern([[o] for o in reps], space, opts.pattern, opts.groups, opts.frequency)
        two = _PATTERN[opts.pattern][3]
        # side_pattern_parts goes along the row from the other end: the halves
        # are symmetric, so the order does not matter
        late = side_pattern_parts(n, opts.side_pattern) if two else None
        if late is not None:
            for ob, part in zip(reps, late):
                set_flash_offset(ob.light_settings, (-part % 1.0) * OFFSET_CYCLE, OFFSET_CYCLE)
        _mark_pattern([[o] for o in reps], opts.pattern, opts.groups,
                      bool(opts.frequency) or late is not None)
        text = pattern_name(opts.pattern)
        if late is not None:
            text += ", " + dict((k, nm) for k, nm, _d in SIDE_PATTERN_ITEMS)[opts.side_pattern]
        return text
    import random
    base = opts.frequency if opts.frequency > 0.0 else pattern_timing('LAFD_TRIPLE')[0]
    for k in range((n + 1) // 2):
        rng = random.Random(opts.seed * 7919 + k * 104729 + 1)
        a, b = reps[k], reps[n - 1 - k]
        if opts.timing == 'RANDOM':
            freq = base
            shape, span = random_burst(rng, cycle_seconds(freq))
            start = rng.uniform(0.0, max(0.5 - span, 0.0))
            fl = shape_flashes(freq, start, shape)
        else:                               # LAFD: each pair its own speed
            spread = opts.speed_spread / 100.0
            freq = round(base * (1.0 + spread * rng.uniform(-1.0, 1.0)), 3)
            offs = round(rng.uniform(0.0, OFFSET_CYCLE), 4)
            fl = shaped_flashes(freq, offs, BURST_SHAPES['LAFD_TRIPLE'])
        set_flashes(a.light_settings, fl)
        if b != a:
            mirror_timing(a, b, 1.0)
    return "%s (seed %d)" % (dict((k, nm) for k, nm, _d in TIMING_ITEMS)[opts.timing], opts.seed)


def _tag_bar(units, reps, kind, pattern, seed, bar_id=None):
    if bar_id is None:
        bar_id = max((int(o[BAR_ID]) for o in bpy.data.objects if BAR_ID in o), default=0) + 1
    n = len(units)
    mode = _mirror_mode_of(reps) if kind == 'EMERGENCY' else 0
    for i, obs in enumerate(units):
        for o in obs:
            o[BAR_ID] = bar_id
            o[BAR_KIND] = kind
            o[BAR_INDEX] = i
            o[BAR_COUNT] = n
            o[BAR_MIRROR] = mode
            o[BAR_PATTERN] = pattern
            o[BAR_SEED] = seed
    return bar_id


def _sync_parts(units):
    """The polygon-only parts of each lamp get its lit light's timing."""
    for obs in units:
        for o in obs[1:]:
            mirror_timing(obs[0], o, 0.0)


class _TimingProps:
    """Timing options shared by Build Light Bar and Re-time Bar."""
    timing: EnumProperty(name="Timing", items=TIMING_ITEMS, default='PATTERN')
    pattern: EnumProperty(name="Pattern", items=PATTERN_ITEMS, default='LAFD_TRIPLE')
    groups: EnumProperty(name="Groups", items=GROUP_ITEMS, default='SIDE')
    side_pattern: EnumProperty(
        name="Side Pattern", items=SIDE_PATTERN_ITEMS, default='HALVES',
        description="For 4, 6, 8 ... lamps: how the two halves of the row are timed against "
                    "each other (each lamp keeps the whole pattern, e.g. the LAFD triple)")
    ta_pattern: EnumProperty(name="Traffic Advisor", items=TA_ITEMS, default='LEFT')
    frequency: FloatProperty(name="Frequency", default=0.0, min=0.0, max=20.0,
                             description="Flash Frequency (0 = the pattern's own)")
    seed: IntProperty(name="Seed", default=1, min=0, max=99999,
                      description="Random Pairs / LAFD Random / Scatter: another number gives "
                                  "another pattern")
    speed_spread: FloatProperty(
        name="Speed Spread", subtype='PERCENTAGE', default=12.0, min=0.0, max=40.0,
        description="LAFD Random: how much faster or slower each pair may run than the others")

    def draw_timing(self, layout, kind, n):
        if kind == 'TA':
            layout.prop(self, "ta_pattern")
            if self.ta_pattern == 'SCATTER':
                layout.prop(self, "seed")
            layout.prop(self, "frequency")
            return
        if kind != 'EMERGENCY':
            return
        layout.prop(self, "timing")
        if self.timing == 'PATTERN':
            layout.prop(self, "pattern")
            two = _PATTERN[self.pattern][3]
            if two and n >= 4 and n % 2 == 0:
                box = layout.box()
                box.prop(self, "side_pattern")
                if self.side_pattern == 'VEHICLE':
                    box.prop(self, "groups")
                box.label(text="%d lamps, %d per half" % (n, n // 2), icon='INFO')
            else:
                sub = layout.column()
                sub.active = two
                sub.prop(self, "groups")
        else:
            row = layout.row(align=True)
            row.prop(self, "seed")
            if self.timing == 'LAFD':
                layout.prop(self, "speed_spread")
            if n < 2:
                layout.label(text="Needs 2 or more lamps", icon='INFO')
            elif n < 4:
                layout.label(text="%d lamps: %s" % (n, "one pair" if n == 2 else
                                                    "one pair and the middle lamp"), icon='INFO')
        layout.prop(self, "frequency")
        if self.timing == 'PATTERN':
            draw_pattern_source(layout, self.pattern)


class EM4_OT_build_lightbar(_TimingProps, bpy.types.Operator):
    """Build a row of lamps: every segment of the selected faces (or equal slices) becomes a lamp laid exactly on it, with simple polygons and its corona in the middle. Light bar, traffic advisor, turn signals or brake lights. Segments closer than the Merge Distance become one lamp. Works on the selected faces in Edit Mode, else on the selected meshes (e.g. a left and a right bar together)"""
    bl_idname = "em4.build_lightbar"
    bl_label = "Build Light Bar"
    bl_options = {'REGISTER', 'UNDO'}

    _last_count = 0          # lamps made by the last run (for the options shown)

    kind: EnumProperty(name="Build", items=BAR_KIND_ITEMS, default='EMERGENCY')
    split: EnumProperty(name="Lamps From", default='PARTS', items=[
        ('PARTS', "Each Segment",
         "Every separate part of the faces (each LED head / segment) becomes one lamp, laid "
         "exactly on it"),
        ('SLICES', "Equal Slices", "Each bar is cut into 'Lamps' equal slices along its length")])
    count: IntProperty(name="Lamps", default=6, min=1, max=32,
                       description="Lamps per bar (Equal Slices; also used when a bar is one "
                                   "piece)")
    close_lamps: EnumProperty(name="Close Segments", default='MERGE', items=[
        ('MERGE', "Merge Into One Lamp",
         "Segments closer than the Merge Distance become one lamp: one light with all their "
         "faces and one corona in their middle (a brake light of 6 LEDs is one lamp). With "
         "the auto distance, a segment as big as a lamp head (a traffic advisor's) stays "
         "its own lamp"),
        ('CORONA', "One Corona Each",
         "Each segment stays its own light, but only one of a close group keeps its corona and "
         "radiation; the others are polygons lit with it (same timing)"),
        ('KEEP', "Keep All", "Every segment its own lamp with its own corona")])
    merge_distance: FloatProperty(
        name="Merge Distance", default=0.0, min=0.0, max=200.0,
        description="Segments whose middles are closer than this (game units) are one lamp. "
                    "0 = auto: 5 for light bars and traffic advisors, 20 for turn signals and "
                    "brake lights - but only small segments (LEDs, less than 0.4 of that "
                    "across) are merged: lamp heads close together stay separate lamps. Set a "
                    "distance to merge everything closer than it")
    name: bpy.props.StringProperty(name="Name", default="",
                                   description="Name of the lamps (empty: from what is built)")
    color_a: FloatVectorProperty(name="Colour A", subtype='COLOR', size=3, min=0.0, max=1.0,
                                 default=(0.0, 0.25, 1.0))
    color_b: FloatVectorProperty(name="Colour B", subtype='COLOR', size=3, min=0.0, max=1.0,
                                 default=(1.0, 0.0, 0.0))
    colors: EnumProperty(name="Colours", default='HALVES', items=BAR_COLOR_ITEMS)
    steady_red: BoolProperty(
        name="Steady Red Lamp", default=False,
        description="One forward-facing lamp (the one nearest the middle) burns steady red, as "
                    "California Vehicle Code 25252 asks of emergency vehicles")
    radiation: EnumProperty(name="Radiation", default='ENDS', items=[
        ('NONE', "None", "No radiation"),
        ('ENDS', "Outer Lamps", "The two outer lamps radiate sideways"),
        ('ALL', "Every Lamp", "Every lamp radiates (Auto Radiation)")])
    merge_angle: FloatProperty(name="Merge Face Angle", subtype='ANGLE',
                               default=math.radians(5.0), min=0.0, max=math.radians(90.0))
    simplify: BoolProperty(
        name="Simple Shapes", default=True,
        description="Replace each lamp's faces by one rectangle or convex outline where it "
                    "covers them (at most 15 % bigger): fewer game polygons")
    corona_size: FloatProperty(
        name="Corona Size", default=0.0, min=0.0, max=25.0,
        description="0 = auto: each lamp's from its kind and size (Auto Corona Size: light bar "
                    "lamps about 15, side lamps 10, turn signals and brake lights 12 to 15; at "
                    "most 25)")
    corona_inside: BoolProperty(
        name="Corona Inside Model", default=False,
        description="Put each corona a little behind its lamp's polygons, inside the model")
    corona_depth: FloatProperty(name="Depth", default=1.5, min=0.0, max=50.0,
                                description="How far behind the polygons, in game units")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH' and context.mode in {'OBJECT', 'EDIT_MESH'} \
            and not ob.light_settings.enable and not ob.get(RADIATION_TAG)

    def _lamp_count(self):
        return self.count if self.split == 'SLICES' else EM4_OT_build_lightbar._last_count

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "kind")
        layout.prop(self, "split")
        layout.prop(self, "count")
        layout.prop(self, "name")
        box = layout.box()
        box.prop(self, "close_lamps")
        sub = box.row()
        sub.active = self.close_lamps != 'KEEP'
        sub.prop(self, "merge_distance",
                 text="Merge Distance" if self.merge_distance > 0.0
                 else "Merge Distance (auto %g)" % _AUTO_MERGE[self.kind])
        if self.kind == 'EMERGENCY':
            layout.prop(self, "colors")
            sub = layout.row()
            sub.active = self.colors != 'RED'
            sub.prop(self, "color_a")
            sub = layout.row()
            sub.active = self.colors not in {'SAME', 'RED'}
            sub.prop(self, "color_b")
        n = self._lamp_count()
        self.draw_timing(layout, self.kind, n)
        if self.kind == 'TURN':
            layout.label(text="Left side: Blinker Left, right side: Blinker Right", icon='INFO')
            layout.prop(self, "frequency")
        elif self.kind == 'BRAKE':
            layout.label(text="Brake Light type, red, steady", icon='INFO')
        if self.kind == 'EMERGENCY':
            layout.prop(self, "steady_red")
        if self.kind in {'EMERGENCY', 'TA'}:
            layout.prop(self, "radiation")
        layout.prop(self, "corona_size",
                    text="Corona Size" if self.corona_size > 0.0 else "Corona Size (auto)")
        layout.prop(self, "corona_inside")
        sub = layout.row()
        sub.active = self.corona_inside
        sub.prop(self, "corona_depth")
        layout.prop(self, "simplify")
        layout.prop(self, "merge_angle")

    def _sources(self, context):
        """([(object, [face index])] to build from, came from Edit Mode)."""
        if context.mode == 'EDIT_MESH':
            obs = [o for o in context.objects_in_mode if o.type == 'MESH']
            bpy.ops.object.mode_set(mode='OBJECT')
            out = [(o, [p.index for p in o.data.polygons if p.select]) for o in obs]
            return [(o, fs) for o, fs in out if fs], True
        obs = [o for o in context.selected_editable_objects
               if o.type == 'MESH' and not o.light_settings.enable and not o.get(RADIATION_TAG)]
        act = context.active_object
        if act not in obs:
            obs.insert(0, act)
        return [(o, [p.index for p in o.data.polygons]) for o in obs if len(o.data.polygons)], False

    @staticmethod
    def _seg(src, fs, space):
        mw = src.matrix_world
        polys = src.data.polygons
        area = sum(max(polys[i].area, 1e-12) for i in fs)
        centre = sum((mw @ polys[i].center * max(polys[i].area, 1e-12) for i in fs),
                     Vector()) / area
        return (src, fs, space.to_game(centre), centre)

    def execute(self, context):
        from .operators import apply_preset, build_from_source, _store_radiation
        from .polygons import Limits
        from .shapes import auto_corona_size, place_corona, remember_shape, simplify_light
        sources, was_edit = self._sources(context)
        if not sources:
            if was_edit:
                bpy.ops.object.mode_set(mode='EDIT')
                self.report({'ERROR'}, "Select the light bar's faces first")
            else:
                self.report({'ERROR'}, "The mesh has no faces")
            return {'CANCELLED'}
        space = _space(context)
        limits = Limits.from_scene(context.scene)
        kind = self.kind

        # the segments of every bar: (source, faces, game centre, world centre)
        segs, empty, notes = [], 0, []
        for src, faces in sources:
            if self.split == 'PARTS':
                parts = _face_parts(src, faces, space)
                if len(parts) > 64 or (len(parts) < 2 and kind in {'EMERGENCY', 'TA'}):
                    why = "is one piece" if len(parts) < 2 else "has more than 64 parts"
                    parts, e = _slices(src, faces, space, max(1, self.count))
                    empty += e
                    notes.append("'%s' %s: cut into %d slices" % (src.name, why, len(parts)))
            else:
                parts, e = _slices(src, faces, space, max(1, self.count))
                empty += e
            segs += [self._seg(src, fs, space) for fs in parts]
        if not segs:
            self.report({'ERROR'}, "No lamps could be made")
            return {'CANCELLED'}
        n_parts = len(segs)

        # segments too close for coronas of their own; with the auto
        # distance only small ones (LEDs of one lamp), not whole lamp heads
        # side by side (a traffic advisor's)
        auto = self.merge_distance <= 0.0
        dist = self.merge_distance if not auto else _AUTO_MERGE[kind]

        def joinable(segs):
            if not auto:
                return None
            size = [seg_size(s[0], s[1], space) for s in segs]
            return lambda i, j: max(size[i], size[j]) < AUTO_HEAD * dist
        if self.close_lamps == 'MERGE':
            merged = []
            for g in _close_groups([s[2] for s in segs], dist, joinable(segs)):
                by_src = {}
                for i in g:
                    by_src.setdefault(segs[i][0], []).extend(segs[i][1])
                for src, fs in by_src.items():
                    merged.append(self._seg(src, sorted(set(fs)), space))
            segs = merged
        axis = _row_axis([s[2] for s in segs])
        segs.sort(key=lambda s: (s[2][axis], s[2][1 - axis]))
        if self.close_lamps == 'CORONA':
            groups = _close_groups([s[2] for s in segs], dist, joinable(segs))
        else:
            groups = [[i] for i in range(len(segs))]
        # lamps in order along the row (each a group of segments)
        groups.sort(key=lambda g: sum(segs[i][2][axis] for i in g) / len(g))
        # 2.7: a row along each side of the vehicle (body lighting from a
        # left and a right mesh, or one mesh round the body): each lamp's
        # partner (index k and n - 1 - k) is its mirror image across the
        # vehicle and the halves are the sides, left front lamp first. Built
        # from the other end, as the row is (turned round below)
        sides = None
        if axis == 0 and len(groups) >= 2:
            gpos = [sum((segs[i][2] for i in g), Vector()) / len(g) for g in groups]
            spread = max((a - b).length for a in gpos for b in gpos)
            sides = mirror_order(gpos, match=max(12.0, 0.05 * spread))
            if sides is not None:
                groups = [groups[i] for i in reversed(sides)]

        col = exi_collection(context.scene)
        base = self.name.strip() or _KIND_NAME[kind]
        nu = len(groups)
        units = []
        frame = ModelFrame.from_scene(context, space)
        polys_before = polys_after = 0
        made = 0
        for ku, g in enumerate(groups):
            mid = sum((segs[i][2] for i in g), Vector()) / len(g)
            unit = []
            for i in sorted(g, key=lambda i: (segs[i][2] - mid).length):
                src, fs, gpos, centre = segs[i]
                made += 1
                name = "%s %02d" % (base, ku + 1) if len(g) == 1 else \
                    "%s %02d.%d" % (base, ku + 1, len(unit) + 1)
                me = bpy.data.meshes.new(name)
                ob = bpy.data.objects.new(name, me)
                col.objects.link(ob)
                ob.matrix_world = Matrix.Translation(centre)
                build_from_source(ob, src, fs, self.merge_angle)
                ls = ob.light_settings
                ls.lighttype = {'EMERGENCY': '2', 'TA': '2', 'BRAKE': '1'}.get(kind, '8')
                if kind == 'TURN':
                    ls.lighttype = '8' if gpos.y >= 0.0 else '9'   # +y: the vehicle's left
                ls.enable = True
                apply_preset(ls, size_corona=False)      # sized below
                if kind == 'EMERGENCY':
                    c = scheme_color(self.colors, self.color_a, self.color_b, ku, nu)
                elif kind in {'TA', 'TURN'}:
                    c = _AMBER
                else:
                    c = _RED
                ls.lightcolor = c
                ls.polygoncolor = c
                ls.coronatex_name = _corona_for(c)
                ls.showcorona = not unit             # one corona per lamp
                ls.showpoly = True
                ls.radiate = False
                ls.poly_source = src
                ob[SRC_FACES] = sorted(fs)
                ob[SRC_ANGLE] = float(self.merge_angle)
                if self.simplify:
                    a, b = simplify_light(ob, limits)
                else:
                    a = b = len(ob.data.polygons)
                polys_before += a
                polys_after += b
                # the corona in the middle of all the lamp's faces
                ls["corona_inside"] = self.corona_inside   # no update: placed just below
                ls["corona_depth"] = self.corona_depth
                place_corona(ob, space, frame, self.corona_inside, self.corona_depth)
                remember_shape(ob)
                unit.append(ob)
            units.append(unit)
        EM4_OT_build_lightbar._last_count = nu
        # the coronas: as asked, else from the kind and size of each whole
        # lamp, once every lamp is there (a lamp facing sideways next to
        # lamps facing front or back is a light bar lamp, else a side lamp)
        others = warning_lights(context.scene) if self.corona_size <= 0.0 else None
        for unit in units:
            size = self.corona_size if self.corona_size > 0.0 else auto_corona_size(
                unit, space, corona_role(unit, space, frame, others))
            for o in unit:
                o.light_settings.corona = size

        # index 0 = the vehicle's left end (front end for a row along the
        # vehicle): the row was sorted from the other end
        units.reverse()
        reps = [bar_rep(u) for u in units]
        desc = time_units(reps, kind, space, self)
        _sync_parts(units)
        pattern = self.ta_pattern if kind == 'TA' else \
            (self.pattern if self.timing == 'PATTERN' else self.timing)
        _tag_bar(units, reps, kind, pattern, self.seed)

        steady = None
        surface = None
        if (kind == 'EMERGENCY' and self.steady_red) or \
                (kind in {'EMERGENCY', 'TA'} and self.radiation in {'ALL', 'ENDS'}):
            surface = ModelSurface(context, clear=True)
        if kind == 'EMERGENCY' and self.steady_red:
            mid = sum((space.to_game(o.matrix_world.translation) for o in reps), Vector()) / nu
            ahead = []
            for ob in reps:
                d, _kind = light_direction(ob, space, frame, surface=surface)
                if d.x > 0.5:
                    g = space.to_game(ob.matrix_world.translation)
                    ahead.append(((g - mid).length, ob.name, ob))
            if ahead:
                steady = min(ahead)[2]
                for o in units[reps.index(steady)]:
                    ls = o.light_settings
                    ls.lightcolor = (1.0, 0.0, 0.0)
                    ls.polygoncolor = (1.0, 0.0, 0.0)
                    ls.coronatex_name = _corona_for((1.0, 0.0, 0.0))
                    _steady(ls)
                    o[BAR_MIRROR] = 0

        rad = []
        if kind in {'EMERGENCY', 'TA'}:
            if self.radiation == 'ALL':
                rad = reps
            elif self.radiation == 'ENDS':
                rad = [reps[0], reps[-1]] if nu > 1 else reps
        bar_centre = sum((space.to_game(o.matrix_world.translation) for o in reps), Vector()) / nu
        for ob in rad:
            g = space.to_game(ob.matrix_world.translation)
            out = g - bar_centre
            out.z = 0.0
            if sides is not None:
                out = Vector((0.0, g.y, 0.0))       # out from the vehicle's side
            if self.radiation == 'ENDS' and out.length > 1e-6:
                lm = fitting_lightmap('EMERG_LED', 'CONE')
                pts = _cone_towards(space, ob, out.normalized(), lm)     # sideways from the end
            else:
                pts, _desc, lm = radiation_shape(space, ob, frame, surface=surface)
            _store_radiation(ob, ob.light_settings, pts)
            ob.light_settings.lightmap_name = lm
            ob.light_settings.radiate = True
        lamps = [o for u in units for o in u]
        hidden = select_new(context, [reps[0]] + [o for o in lamps if o != reps[0]])
        preview.clear_poly_cache()
        msg = "Built %d %s lamp%s from %s: %s" % (
            nu, dict((k, nm) for k, nm, _d in BAR_KIND_ITEMS)[kind], "" if nu == 1 else "s",
            ", ".join("'%s'" % s.name for s, _f in sources), desc)
        if sides is not None:
            msg += ". Both sides of the vehicle: each lamp's partner is the one across from it"
        if n_parts > nu:
            msg += ". %d segments closer than %g units: %s" % (
                n_parts, dist, "merged" if self.close_lamps == 'MERGE'
                else "%d coronas switched off" % (made - nu))
        if polys_after < polys_before:
            msg += ". Simple shapes: %d -> %d faces" % (polys_before, polys_after)
        if steady is not None:
            msg += ", steady red: %s" % steady.name
        elif kind == 'EMERGENCY' and self.steady_red:
            msg += ", no forward-facing lamp for the steady red"
        if notes:
            msg += " (%s)" % "; ".join(notes)
        if empty:
            msg += " (%d slice%s had no faces)" % (empty, "" if empty == 1 else "s")
        self.report({'INFO'}, msg)
        if hidden:
            self.report({'WARNING'}, "The new lamps are in the EXI collection, which this view "
                                     "layer hides or excludes - show it in the Outliner")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# The Light Bar box: for a lamp of a built bar, or for any lights selected
# together (lamps at two or more spots) - their timing as one group
# ---------------------------------------------------------------------------

class BarGroup:
    """Lamps worked on together: units = [[lights of one lamp, lit one
    first]] from the left (front) end; partners are unit k and n - 1 - k.
    bar_id None: a plain selection, not (yet) a bar."""

    def __init__(self, units, kind, bar_id, active):
        self.units, self.kind, self.bar_id, self.active = units, kind, bar_id, active
        self.n = len(units)
        self.reps = [bar_rep(u) for u in units]

    def index_of(self, ob):
        for i, u in enumerate(self.units):
            if ob in u:
                return i
        return -1

    def lights(self):
        return [o for u in self.units for o in u]


def mirror_order(pos, tol=3.0, match=12.0):
    """Lamps at game positions pos in mirror pairs across the vehicle's
    centre line: the lamps left of it from the outer (front) end in, the
    lamps on it, then the right lamps so each one's mirror image on the left
    is its partner (k and n - 1 - k). None when a lamp off the centre line
    has no mirror image within match."""
    n = len(pos)
    left = [i for i in range(n) if pos[i].y > tol]
    right = [i for i in range(n) if pos[i].y < -tol]
    mid = [i for i in range(n) if abs(pos[i].y) <= tol]
    if not left or len(left) != len(right):
        return None
    axis = _row_axis([pos[i] for i in left]) if len(left) > 1 else 0
    order_left = sorted(left, key=lambda i: (-pos[i][axis], -pos[i][1 - axis], -pos[i].z))
    used, pairs = set(), []
    for i in order_left:
        m = Vector((pos[i].x, -pos[i].y, pos[i].z))
        free = [j for j in right if j not in used]
        j = min(free, key=lambda j: (pos[j] - m).length)
        if (pos[j] - m).length > match:
            return None
        used.add(j)
        pairs.append((i, j))
    mid.sort(key=lambda i: (-pos[i].x, -pos[i].z))
    return [i for i, _j in pairs] + mid + [j for _i, j in reversed(pairs)]


def _order_lamps(pos, tol=3.0, match=12.0):
    """Order of lamps at game positions pos for a group: in mirror pairs
    (mirror_order), else along the row from the left (front) end."""
    order = mirror_order(pos, tol, match)
    if order is not None:
        return order
    axis = _row_axis(pos)
    return sorted(range(len(pos)), key=lambda i: (-pos[i][axis], -pos[i][1 - axis]))


def bar_group(context):
    """The group the Light Bar box works on: the active light's built bar
    (while only lamps of it are selected), else the selected lights when they
    are at two or more spots; None otherwise."""
    ob = context.active_object
    if not _is_light(ob):
        return None
    sel = _selected_lights(context)
    if BAR_ID in ob:
        d = bar_units(ob[BAR_ID])
        names = {o.name for u in d.values() for o in u}
        if d and all(o.name in names for o in sel):
            return BarGroup([d[i] for i in sorted(d)], ob.get(BAR_KIND, 'EMERGENCY'),
                            ob[BAR_ID], ob)
    if len(sel) < 2:
        return None
    space = _space(context)
    lamps = cluster_lamps(sel, space)
    if len(lamps) < 2:
        return None
    order = _order_lamps([g for _obs, g in lamps])
    units = [sorted(lamps[i][0], key=lambda o: (not o.light_settings.showcorona, o.name))
             for i in order]
    return BarGroup(units, 'EMERGENCY', None, ob)


def active_bar(context):
    """The active light when it belongs to a built bar."""
    ob = context.active_object
    if ob is None or BAR_ID not in ob or not _is_light(ob):
        return None
    return ob


def _reindex_bar(bar_id):
    """Number the lamps left of a bar 0, 1, 2 ... again (after some of them
    went to another group); a bar of one lamp is no bar."""
    d = bar_units(bar_id)
    keys = sorted(d)
    for i, k in enumerate(keys):
        for o in d[k]:
            if len(keys) < 2:
                for p in BAR_PROPS:
                    o.pop(p, None)
            else:
                o[BAR_INDEX] = i
                o[BAR_COUNT] = len(keys)


def group_as_bar(g, kind, pattern, seed):
    """Tag a selected group as a bar (it keeps its Mirror Sides, pattern and
    timeline). Lamps taken out of other bars leave them."""
    if g.bar_id is not None:
        _tag_bar(g.units, g.reps, kind, pattern, seed, bar_id=g.bar_id)
        return g.bar_id
    old = {int(o[BAR_ID]) for o in g.lights() if BAR_ID in o}
    for o in g.lights():
        for p in BAR_PROPS:
            o.pop(p, None)
    bid = _tag_bar(g.units, g.reps, kind, pattern, seed)
    for b in old:
        _reindex_bar(b)
    g.bar_id, g.kind = bid, kind
    return bid


def timeline(ls, period, slots=24):
    """One cycle of a light as a row of blocks (on / off)."""
    if period <= 0.0:
        return "█" * slots
    out = []
    for k in range(slots):
        on = any(flash_brightness(ls, period * (k + j / 4.0) / slots) > 0.0 for j in range(4))
        out.append("█" if on else "░")
    return "".join(out)


def _group_poll(context):
    return context.mode == 'OBJECT' and bar_group(context) is not None


class _RetimeBase(_TimingProps):
    new_seed: BoolProperty(name="New Random Seed", default=False, options={'SKIP_SAVE'})
    _force_kind = None

    @classmethod
    def poll(cls, context):
        return _group_poll(context)

    def _kind(self, g):
        return getattr(self, "_force_kind", None) or g.kind

    def draw(self, context):
        g = bar_group(context)
        if g is None:
            return
        layout = self.layout
        layout.use_property_split = True
        kind = self._kind(g)
        self.draw_timing(layout, kind, g.n)
        if kind == 'TURN':
            layout.prop(self, "frequency")

    def execute(self, context):
        import random
        g = bar_group(context)
        if g is None:
            return {'CANCELLED'}
        kind = self._kind(g)
        if self.new_seed:
            self.seed = random.randint(1, 99999)
            self.new_seed = False
        desc = time_units(g.reps, kind, _space(context), self)
        _sync_parts(g.units)
        pattern = self.ta_pattern if kind == 'TA' else \
            (self.pattern if self.timing == 'PATTERN' else self.timing)
        was_bar = g.bar_id is not None
        group_as_bar(g, kind, pattern, self.seed)
        preview._tag_redraw()
        self.report({'INFO'}, "%d lamps%s: %s" % (
            g.n, "" if was_bar else " (now grouped as a light bar)", desc))
        return {'FINISHED'}


class EM4_OT_bar_retime(_RetimeBase, bpy.types.Operator):
    """Give the light bar - or the selected lights together - a new timing: a pattern, random pairs (2 or more lamps), LAFD drifting pairs. Selected lights are grouped as a light bar"""
    bl_idname = "em4.bar_retime"
    bl_label = "Re-time Lights Together"
    bl_options = {'REGISTER', 'UNDO'}


class EM4_OT_bar_ta_pattern(_RetimeBase, bpy.types.Operator):
    """Traffic advisor pattern on the bar - or on the selected lights in a row (left / right from where they are)"""
    bl_idname = "em4.bar_ta_pattern"
    bl_label = "Traffic Advisor Pattern"
    bl_options = {'REGISTER', 'UNDO'}
    _force_kind = 'TA'


class EM4_OT_bar_select(bpy.types.Operator):
    """Select the lamps of this light bar, or click a lamp: make it the active one (it stays in the selection; one not selected is selected alone)"""
    bl_idname = "em4.bar_select"
    bl_label = "Select Bar Lamps"
    bl_options = {'REGISTER', 'UNDO'}

    lamp: bpy.props.StringProperty(name="Lamp", default="", options={'SKIP_SAVE'})
    extend: BoolProperty(name="Extend", default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _group_poll(context)

    def invoke(self, context, event):
        self.extend = event.shift
        return self.execute(context)

    def execute(self, context):
        g = bar_group(context)
        if g is None:
            return {'CANCELLED'}
        if self.lamp:
            target = bpy.data.objects.get(self.lamp)
            if target is None:
                return {'CANCELLED'}
            if target.select_get() or self.extend:
                target.select_set(True)
                context.view_layer.objects.active = target
                return {'FINISHED'}
            obs = [target]
        else:
            obs = g.lights()
        if not self.extend:
            for o in context.selected_objects:
                o.select_set(False)
        for o in obs:
            if o.visible_get():
                o.select_set(True)
        context.view_layer.objects.active = obs[0]
        return {'FINISHED'}


class EM4_OT_bar_mirror(bpy.types.Operator):
    """Mirror Sides: how a lamp's partner on the other side follows when its timing is changed (also from the Flashing box). With a side given: copy that side's timing to the other side now. Selected lights are grouped as a light bar"""
    bl_idname = "em4.bar_mirror"
    bl_label = "Mirror Sides"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(name="Mirror Sides", default='OPPOSITE', items=[
        ('OFF', "Off", "Each lamp on its own"),
        ('OPPOSITE', "Opposite", "The partner lamp gets the same flashes half a cycle later "
                                 "(sides in turn)"),
        ('STEP', "In Step", "The partner lamp flashes together with it")])
    copy_from: EnumProperty(name="Copy", default='NONE', options={'SKIP_SAVE'}, items=[
        ('NONE', "Only Set", "Only set how partners follow"),
        ('LEFT', "Left Half", "The left (front) half's timing goes to the right (rear) half"),
        ('RIGHT', "Right Half", "The right (rear) half's timing goes to the left (front) half")])

    @classmethod
    def poll(cls, context):
        return _group_poll(context)

    def execute(self, context):
        g = bar_group(context)
        if g is None:
            return {'CANCELLED'}
        mode = {'OFF': 0, 'OPPOSITE': 1, 'STEP': 2}[self.mode]
        if g.bar_id is None:
            group_as_bar(g, 'EMERGENCY', "", 0)
        n = g.n
        for o in g.lights():
            o[BAR_MIRROR] = mode
        done = 0
        if self.copy_from != 'NONE':
            shift = 1.0 if mode != 2 else 0.0
            for i in range(n // 2):
                a, b = (i, n - 1 - i) if self.copy_from == 'LEFT' else (n - 1 - i, i)
                src = g.reps[a]
                for o in g.units[b]:
                    mirror_timing(src, o, shift)
                for o in g.units[a][1:]:
                    mirror_timing(src, o, 0.0)
                done += 1
        preview._tag_redraw()
        self.report({'INFO'}, "Mirror Sides: %s%s" % (
            self.mode.title(), (", %d lamp%s copied" % (done, "" if done == 1 else "s"))
            if done else ""))
        return {'FINISHED'}


class EM4_OT_bar_adjust(bpy.types.Operator):
    """Change the timing of every lamp of the bar (or every selected light) together: faster / slower, earlier / later, longer / shorter flashes. All flashes of each lamp change with it"""
    bl_idname = "em4.bar_adjust"
    bl_label = "Adjust All Together"
    bl_options = {'REGISTER', 'UNDO'}

    speed: FloatProperty(name="Speed", subtype='PERCENTAGE', default=100.0, min=10.0, max=400.0)
    shift: FloatProperty(name="Later By", default=0.0, min=-1.0, max=1.0, step=1,
                         description="Parts of a cycle (0.5 = half a cycle later)")
    length: FloatProperty(name="Flash Length", subtype='PERCENTAGE', default=100.0, min=20.0,
                          max=300.0)

    @classmethod
    def poll(cls, context):
        return _group_poll(context)

    def execute(self, context):
        g = bar_group(context)
        if g is None:
            return {'CANCELLED'}
        for o in g.lights():
            ls = o.light_settings
            if ls.flashfreq <= STEADY_FREQ:
                continue
            if abs(self.speed - 100.0) > 1e-6:
                set_flash_frequency(ls, round(min(ls.flashfreq * self.speed / 100.0, 20.0), 4))
            if abs(self.shift) > 1e-9:
                set_flash_offset(ls, ls.flashoffs - self.shift * OFFSET_CYCLE, OFFSET_CYCLE)
            if abs(self.length - 100.0) > 1e-6:
                d = duty_for_limit(ls.intensitylimit) * self.length / 100.0
                set_flash_limit(ls, round(limit_for_duty(min(max(d, MIN_DUTY), 1.0)), 4))
            ls.use_pattern = False
        preview._tag_redraw()
        return {'FINISHED'}


class EM4_OT_bar_colors(bpy.types.Operator):
    """Colour the lamps of the light bar (or the selected lights together) as Build Light Bar does: halves, every other lamp, one colour or all red. Each lamp gets the Light Color (also its radiation's colour), the Polygon Color and a corona texture of its colour"""
    bl_idname = "em4.bar_colors"
    bl_label = "Bar Colours"
    bl_options = {'REGISTER', 'UNDO'}

    colors: EnumProperty(name="Colours", default='HALVES', items=BAR_COLOR_ITEMS)
    color_a: FloatVectorProperty(name="Colour A", subtype='COLOR', size=3, min=0.0, max=1.0,
                                 default=(0.0, 0.25, 1.0))
    color_b: FloatVectorProperty(name="Colour B", subtype='COLOR', size=3, min=0.0, max=1.0,
                                 default=(1.0, 0.0, 0.0))

    @classmethod
    def poll(cls, context):
        return _group_poll(context)

    def invoke(self, context, event):
        g = bar_group(context)
        if g is None:
            return {'CANCELLED'}
        # the bar's colours now, where Build Light Bar puts Colour A and B
        self.color_a = tuple(g.reps[-1].light_settings.lightcolor)
        self.color_b = tuple(g.reps[0].light_settings.lightcolor)
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "colors")
        sub = layout.row()
        sub.active = self.colors != 'RED'
        sub.prop(self, "color_a")
        sub = layout.row()
        sub.active = self.colors not in {'SAME', 'RED'}
        sub.prop(self, "color_b")

    def execute(self, context):
        g = bar_group(context)
        if g is None:
            return {'CANCELLED'}
        n = g.n
        near = g.lights()
        for i, unit in enumerate(g.units):
            set_look(unit, 'color', scheme_color(self.colors, self.color_a, self.color_b,
                                                 n - 1 - i, n), near)
        preview._tag_redraw()
        self.report({'INFO'}, "%d lamps: %s" % (
            n, dict((k, nm) for k, nm, _d in BAR_COLOR_ITEMS)[self.colors]))
        return {'FINISHED'}


def draw_bar_box(layout, context, boxed=True):
    """'Light Bar' box: for a built bar or lights selected together - patterns,
    random timing, Mirror Sides, a timeline of every lamp and the active
    lamp's own timing."""
    g = bar_group(context)
    if g is None:
        return
    ob = g.active
    kind = g.kind
    box = layout.box() if boxed else layout.column()
    head = box.row(align=True)
    if g.bar_id is None:
        head.label(text="Selected Lights Together: %d lamps" % g.n, icon='LIGHT_AREA')
    else:
        head.label(text="%s: %d lamps" % (dict((k, nm) for k, nm, _d in BAR_KIND_ITEMS)[kind],
                                          g.n), icon='LIGHT_AREA')
        head.operator("em4.bar_select", text="", icon='RESTRICT_SELECT_OFF')
    pat = ob.get(BAR_PATTERN, "") if g.bar_id is not None else ""
    if kind == 'TA' or g.bar_id is None:
        box.operator_menu_enum("em4.bar_ta_pattern", "ta_pattern", icon='FORWARD',
                               text="Traffic Advisor: %s" % _TA_NAME.get(pat, "pattern...")
                               if kind == 'TA' else "Traffic Advisor Pattern")
    if pat.startswith("PRESET:"):
        box.label(text="Timing: preset '%s'" % pat[7:], icon='PRESET')
    if kind == 'EMERGENCY':
        if pat and not pat.startswith("PRESET:"):
            name = dict((k, nm) for k, nm, _d in TIMING_ITEMS).get(pat) or pattern_name(pat)
            box.label(text="Timing: %s" % name, icon='SEQ_STRIP_DUPLICATE')
        row = box.row(align=True)
        op = row.operator("em4.bar_retime", text="Random Pairs", icon='MOD_NOISE')
        op.timing = 'RANDOM'
        op.new_seed = True
        op = row.operator("em4.bar_retime", text="LAFD Random", icon='MOD_NOISE')
        op.timing = 'LAFD'
        op.new_seed = True
        row = box.row(align=True)
        row.operator_menu_enum("em4.bar_retime", "pattern", text="Pattern")
        row.operator_menu_enum("em4.bar_retime", "side_pattern", text="Sides")
        mode = int(ob.get(BAR_MIRROR, -1)) if g.bar_id is not None else -1
        row = box.row(align=True)
        row.label(text="Mirror Sides:")
        for key, label, m in (('OFF', "Off", 0), ('OPPOSITE', "Opposite", 1), ('STEP', "In Step", 2)):
            row.operator("em4.bar_mirror", text=label, depress=(mode == m)).mode = key
        row = box.row(align=True)
        shown = 'STEP' if mode == 2 else 'OPPOSITE'
        op = row.operator("em4.bar_mirror", text="Left → Right", icon='MOD_MIRROR')
        op.mode, op.copy_from = shown, 'LEFT'
        op = row.operator("em4.bar_mirror", text="Right → Left", icon='MOD_MIRROR')
        op.mode, op.copy_from = shown, 'RIGHT'
    box.operator("em4.bar_adjust", icon='PREFERENCES')
    from .presets import draw_presets
    draw_presets(box)
    # colours and corona size: every lamp here, one lamp below
    row = box.row(align=True)
    row.operator("em4.bar_colors", text="Colours...", icon='COLOR')
    row.prop(context.scene.em4_lights, "mirror_look", toggle=True, icon='MOD_MIRROR')
    box.prop(ob.light_settings, "bar_corona")

    period = max((cycle_seconds(r.light_settings.flashfreq) for r in g.reps), default=0.0)
    col = box.column(align=True)
    col.label(text="Timeline (one cycle%s), left / front first:" % (
        ", %.2f s" % period if period else ""), icon='TIME')
    act_idx = g.index_of(ob)
    f0 = g.reps[0].light_settings.flashfreq
    for i, r in enumerate(g.reps):
        row = col.row(align=True)
        op = row.operator("em4.bar_select", text="%02d" % (i + 1), depress=(i == act_idx))
        op.lamp = r.name
        ls = r.light_settings
        mark = " %.2f" % ls.flashfreq if abs(ls.flashfreq - f0) > 1e-3 else ""
        row.label(text=timeline(ls, period) + mark)
    # the active lamp's own timing (all its flashes follow; Mirror Sides: its partner too)
    ls = ob.light_settings
    sub = box.column(align=True)
    sub.label(text="Lamp %02d, %s (%d flash%s):" % (act_idx + 1, ob.name, burst_count(ls),
                                                   "" if burst_count(ls) == 1 else "es"))
    row = sub.row(align=True)
    row.prop(ls, "lamp_flashfreq")
    row.prop(ls, "lamp_flashoffs")
    sub.prop(ls, "lamp_flash_length")
    row = sub.row(align=True)
    row.prop(ls, "lamp_color")
    row.prop(ls, "lamp_corona")
    if g.n > 1 and context.scene.em4_lights.mirror_look:
        p = g.n - 1 - act_idx
        if p != act_idx:
            sub.label(text="Colour and corona also go to lamp %02d" % (p + 1),
                      icon='MOD_MIRROR')


def _cone_towards(space, ob, direction, lightmap, spread=80.0, length=350.0, near=40.0):
    """A radiation rectangle from the light in a game-space direction, laid
    out for the lightmap."""
    g = space.to_game(ob.matrix_world.translation)
    h = _unit(direction, (0.0, 1.0))
    rect = lightmap_rectangle(lightmap, Vector((g.x, g.y)), h, length,
                              cone_width(length, math.radians(spread) * 0.5, near))
    return [space.to_blender((p.x, p.y, 0.0)) for p in rect]


# ---------------------------------------------------------------------------

classes = (
    EM4_OT_flash_pattern,
    EM4_OT_body_lighting,
    EM4_OT_body_stagger,
    EM4_OT_flash_add,
    EM4_OT_flash_remove,
    EM4_OT_radiation_auto,
    EM4_OT_radiation_rectangle,
    EM4_OT_pair_sync,
    EM4_OT_pair_unlink,
    EM4_UL_lights,
    EM4_OT_manager_select,
    EM4_OT_manager_select_same,
    EM4_OT_manager_isolate,
    EM4_OT_manager_rename,
    EM4_PT_manager,
    EM4_OT_build_lightbar,
    EM4_OT_bar_retime,
    EM4_OT_bar_ta_pattern,
    EM4_OT_bar_select,
    EM4_OT_bar_mirror,
    EM4_OT_bar_adjust,
    EM4_OT_bar_colors,
    EM4_OT_center_corona,
    EM4_OT_corona_auto,
    EM4_OT_make_rotator,
    EM4_OT_remove_rotator,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    if _on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)
    for h in (bpy.app.handlers.load_post, bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _on_load not in h:
            h.append(_on_load)


def unregister():
    for h in (bpy.app.handlers.load_post, bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _on_load in h:
            h.remove(_on_load)
    if _on_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
