# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Per-object light settings, per-scene settings and add-on preferences.

import math

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from . import gamedata


# The game's light types and visibilities (e4p values 'lighttype' and
# 'lightvis'). The identifier is the value written to the file.
LIGHT_TYPE_ITEMS = [
    ('0', "Standard Light", "Game light type 0: an ordinary light", 0),
    ('1', "Brake Light", "Game light type 1: a vehicle's brake light", 1),
    ('2', "Blue Light", "Game light type 2: a vehicle's warning light (blue light)", 2),
    ('3', "Head Light", "Game light type 3: a vehicle's head light", 3),
    ('4', "Special Light", "Game light type 4: a special light", 4),
    ('5', "Traffic Light Green", "Game light type 5: the green lamp of a traffic light", 5),
    ('6', "Traffic Light Yellow", "Game light type 6: the yellow lamp of a traffic light", 6),
    ('7', "Traffic Light Red", "Game light type 7: the red lamp of a traffic light", 7),
    ('8', "Blinker Left", "Game light type 8: a vehicle's left turn signal", 8),
    ('9', "Blinker Right", "Game light type 9: a vehicle's right turn signal", 9),
]
LIGHT_TYPE_NAMES = {item[0]: item[1] for item in LIGHT_TYPE_ITEMS}

LIGHT_VIS_ITEMS = [
    ('0', "Always", "Game value 0: shown day and night", 0),
    ('1', "Only At Night", "Game value 1: shown at night only", 1),
    ('2', "Random At Night", "Game value 2: shown at night, at random", 2),
]


def _file_items(names):
    return [(n, n, "", i) for i, n in enumerate(names)]


# Legacy fixed lists: the game's lightmap and corona file names in
# alphabetical order. Blender stores an enum as its number, so these lists
# (and their order) must stay exactly as in earlier versions for old .blend
# files to keep their values. The texture actually used is the *_name string
# below, which can be any texture of the game or the mod.
LEGACY_LIGHTMAPS = [
    "circle.tga", "circle_bold.tga", "circle_small.tga", "headlight.tga",
    "headlight2.tga", "lightmap0_nos3tc.tga", "lightmap2_nos3tc.tga",
    "lightmap5_rhc.tga", "rectangle.tga", "rectangle2.tga", "rectangle3.tga",
    "semicircle.tga", "spotlight.tga", "tunnel.tga",
]
LEGACY_CORONAS = [
    "corona0.tga", "corona1.tga", "corona10_red.tga", "corona10_yellow.tga",
    "corona11_blue.tga", "corona11_white.tga", "corona11_yellow.tga",
    "corona12.tga", "corona2_yellow.tga", "corona3_blue.tga", "corona3_red.tga",
    "corona3_white.tga", "corona3_yellow.tga", "corona4_blue.tga",
    "corona4_green.tga", "corona4_red.tga", "corona4_white.tga",
    "corona4_yellow.tga", "corona5_blue.tga", "corona5_white.tga",
    "corona5_yellow.tga", "corona6_blue.tga", "corona6_green.tga",
    "corona6_red.tga", "corona6_yellow.tga", "corona7_blue.tga",
    "corona7_red.tga", "corona7_white.tga", "corona7_yellow.tga",
    "corona8_green.tga", "corona8_red.tga", "corona8A_red.tga",
    "corona_barrier.tga", "corona_bluelight.tga", "corona_greenlight.tga",
    "corona_radar.tga", "corona_redlight.tga",
]

# What each of the game's lightmaps (Textures/Lightmaps) looks like, for the
# pickers, and where its light starts. The game stretches the whole lightmap
# over each 4-corner radiation area (Position 2 is texture corner u 0 v 0,
# Position 1 u 1 v 0, Position 3 u 0 v 1, preview.RAD_UV), so a rectangle
# that puts this spot of the texture at the lamp makes the light come from
# the lamp. Origins and looks measured on the textures; "Stock": how many of
# the 624 radiating lights of the game's own prototypes use it.
#   name: (short look, description, light origin (u, v), spread)
#   spread: the texture direction (u, v) the light runs in from its origin;
#           None for a glow centred in the texture
LIGHTMAP_INFO = {
    "semicircle.tga": (
        "half glow from one edge",
        "Half glow: bright along one edge, fading away from it in a half circle. The lamp "
        "sits at the middle of that edge. Stock: 269 lights - the brake lights and most "
        "standard lights", (0.48, 0.03), (0.0, 1.0)),
    "headlight.tga": (
        "headlight beam",
        "Headlight beam with streaks: it starts at one edge and spreads across the area. "
        "The lamp sits at that edge. Stock: 170 lights - nearly all headlights",
        (0.95, 0.48), (-1.0, 0.0)),
    "circle_bold.tga": (
        "big bright round glow",
        "Big, bright round glow filling most of the area. Stock: 101 lights - every blue "
        "light that lights the ground", (0.5, 0.5), None),
    "circle.tga": (
        "soft round glow",
        "Soft round glow in the middle, fading out before the edges. Stock: 32 lights",
        (0.5, 0.5), None),
    "lightmap0_nos3tc.tga": (
        "soft round glow",
        "Soft round glow, the same as circle.tga. Stock: 28 lights", (0.5, 0.5), None),
    "circle_small.tga": (
        "small round glow",
        "Small round glow in the middle; most of the area stays dark. Stock: 14 lights",
        (0.5, 0.5), None),
    "lightmap5_rhc.tga": (
        "bright hard-edged disc",
        "Bright round disc with a hard edge. Stock: 2 lights", (0.5, 0.5), None),
    "headlight2.tga": (
        "headlight beam, dark middle",
        "Headlight beam like headlight.tga, with a darker middle. The lamp sits at the edge "
        "it starts from. Stock: 1 light", (0.94, 0.49), (-1.0, 0.0)),
    "spotlight.tga": (
        "narrow spot beam",
        "Narrow beam from the middle of one edge, widening as it goes. The lamp sits at "
        "that edge. Stock: not used", (0.52, 0.05), (0.0, 1.0)),
    "tunnel.tga": (
        "half disc on one edge",
        "Bright half disc standing on one edge. The lamp sits at the middle of that edge. "
        "Stock: not used", (0.5, 0.98), (0.0, -1.0)),
    "rectangle.tga": (
        "square glow",
        "Square glow: bright in the middle, fading towards the edges in squares. Stock: "
        "1 light", (0.5, 0.5), None),
    "rectangle2.tga": (
        "plain white",
        "Plain white: lights the whole area evenly, up to hard edges. Stock: 1 light",
        (0.5, 0.5), None),
    "lightmap2_nos3tc.tga": (
        "plain white",
        "Plain white over the whole area, like rectangle2.tga. Stock: 1 light",
        (0.5, 0.5), None),
    "lightcinema_nos3tc.tga": (
        "coloured stripes",
        "Blue and teal stripes over the whole area (cinema lights). Stock: 4 lights",
        (0.5, 0.5), None),
    "rectangle3.tga": (
        "black (no light)",
        "All black: shows no light. Stock: not used", (0.5, 0.5), None),
}
# the order the pickers list them in (most used first)
LIGHTMAP_ORDER = list(LIGHTMAP_INFO)
_NO_INFO = ("", "", (0.5, 0.5), None)


def lightmap_info(name):
    """(short look, description, light origin (u, v), spread) of a lightmap.
    A texture not in LIGHTMAP_INFO (a mod's own) counts as a glow centred in
    the texture, with no description."""
    return LIGHTMAP_INFO.get((name or "").strip().lower(), _NO_INFO)


LIGHTMAP_ITEMS = [(n, n, lightmap_info(n)[1], i) for i, n in enumerate(LEGACY_LIGHTMAPS)]
CORONA_ITEMS = _file_items(LEGACY_CORONAS)

# name property -> (legacy enum property, legacy names, texture kind)
TEXTURE_PROPS = {
    "coronatex_name": ("coronatex", LEGACY_CORONAS, gamedata.CORONA),
    "lightmap_name": ("lightmap", LEGACY_LIGHTMAPS, gamedata.LIGHTMAP),
    "polytexture_name": ("polytexture", LEGACY_LIGHTMAPS, gamedata.LIGHTMAP),
}


def texture_name(ls, name_prop):
    """Texture file name of a light (new string, else the legacy enum)."""
    v = getattr(ls, name_prop).strip()
    if v:
        return v
    return getattr(ls, TEXTURE_PROPS[name_prop][0])


def fill_texture_names(ls):
    """Copy legacy enum values into the empty texture name strings."""
    for name_prop, (enum_prop, _names, _kind) in TEXTURE_PROPS.items():
        if not getattr(ls, name_prop).strip():
            setattr(ls, name_prop, getattr(ls, enum_prop))


def _name_updater(name_prop):
    enum_prop, names, _kind = TEXTURE_PROPS[name_prop]
    lookup = {n.lower(): n for n in names}

    def update(self, context):
        # keep the legacy enum in step when the texture is one of its items
        v = getattr(self, name_prop).strip().lower()
        if v in lookup and getattr(self, enum_prop) != lookup[v]:
            setattr(self, enum_prop, lookup[v])
        _redraw()
    return update


def _redraw(self=None, context=None):
    wm = bpy.context.window_manager
    if wm is None:
        return
    for window in wm.windows:
        if window.screen is None:
            continue
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _enable_update(self, context):
    if self.enable:
        fill_texture_names(self)
        if self.light_index <= 0:
            # the next Order number (export order = the order lights are added)
            top = 0
            for o in bpy.data.objects:
                ls = getattr(o, "light_settings", None)
                if ls is not None and ls.enable and ls != self:
                    top = max(top, ls.light_index)
            self.light_index = top + 1
    _redraw()


# ---------------------------------------------------------------------------
# Emergency 4 value limits. Taken from the lights of all 37,537 prototypes of
# the game and the installed mods (127,203 lights): corona size 0 - 198,
# flash frequency 0 - 17.4, flash offset 0 - 10, intensity limit 0 - 0.99,
# burn status 1, 3 or 7 (bits: intact / damaged / burnt), positions up to
# 8,770 game units from the model origin. The settings cannot go past these
# (also not by paste or import) and the export clamps them once more.
# ---------------------------------------------------------------------------
CORONA_MAX = 256.0
FLASHFREQ_MAX = 20.0
FLASHOFFS_MAX = 10.0
ILIMIT_MAX = 0.99
BURNSTATUS_MIN, BURNSTATUS_MAX = 1, 7
COORD_MAX = 10000.0        # game units, any axis (corona, polygons, radiation)
POLY_OFFSET_MAX = 20.0


def clamp(v, lo, hi, default=None):
    """v limited to lo..hi; NaN / inf -> default (or lo)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return lo if default is None else default
    if not math.isfinite(v):
        return lo if default is None else default
    return min(max(v, lo), hi)


# ---------------------------------------------------------------------------
# Flashing - the game's flash, as read from em4.exe (and checked against the
# stock vehicles):
#  * every light runs on the game clock t (all lights in step)
#  * Flash Frequency <= 0.001: steady, full brightness
#  * else v = (sin(pi * (t * frequency + offset)) + 1) / 2, a wave 0..1
#    - one cycle takes 2 / Flash Frequency seconds, Flash Offset 2.0 is one
#      cycle (stock left / right lights use 0 and 1.0)
#  * Cap Intensity on: the light is off while v is below the Intensity
#    Limit; while on, its brightness is v - it fades from the limit up to
#    full and back down (the 'decay'). On for 0.5 - asin(2 limit - 1) / pi
#    of a cycle: 100 % at 0, 50 % at 0.5, 36 % at 0.71 (stock blinkers),
#    20 % at 0.9, 14 % at 0.95, 9 % at 0.98, 6.4 % at 0.99
#  * Cap Intensity off: the Intensity Limit is not used at all, the light
#    pulses smoothly from 0 to full and back
#    (878 of the 881 flashing stock lights have Cap Intensity on; the other
#    three have limit 0)
#  * the brightness scales the corona, the radiation and the polygons; a
#    'Polygon Darken' light keeps its polygons at full colour
# A Multi-Flash is written as several lights at the same spot with their own
# Flash Offset (and, edited flash by flash, their own frequency and limit):
# 14,884 lamps in the game and mod files are built like that, 4,297 of them
# with a different Intensity Limit per flash (long + short flashes).
# ---------------------------------------------------------------------------
OFFSET_CYCLE = 2.0      # Flash Offset units in one flash cycle
STEADY_FREQ = 0.001     # the game treats lower frequencies as steady
MAX_FLASHES = 8         # flashes of one Multi-Flash light
BURST_ITEMS = [
    ('1', "Single", "One flash per cycle"),
    ('2', "Double", "Two quick flashes per cycle"),
    ('3', "Triple", "Three quick flashes per cycle"),
    ('4', "Quad", "Four quick flashes per cycle"),
]


def cycle_seconds(freq):
    """Length of one flash cycle in seconds (0 for a steady light)."""
    return OFFSET_CYCLE / freq if freq > STEADY_FREQ else 0.0


def duty_for_limit(limit):
    """Part of a cycle a flash with this Intensity Limit is on (Cap
    Intensity on)."""
    limit = clamp(limit, 0.0, ILIMIT_MAX, 0.0)
    return 0.5 - math.asin(min(max(2.0 * limit - 1.0, -1.0), 1.0)) / math.pi


def limit_for_duty(duty):
    """Intensity Limit that keeps a flash on for duty of a cycle (Cap
    Intensity on; the shortest flash is 6.4 % at limit 0.99)."""
    duty = min(max(duty, 0.0), 1.0)
    return min(max((1.0 + math.cos(math.pi * duty)) * 0.5, 0.0), ILIMIT_MAX)


MIN_DUTY = duty_for_limit(ILIMIT_MAX)
SHORT_FLASH = 0.034         # s: about two frames at 60 fps


# ---------------------------------------------------------------------------
# Flash patterns, timed from real warning lights (not the stock vehicles):
#  * UN ECE R65 (blue / amber special warning lamps, Europe): 2 - 4 flashes,
#    or groups of flashes, a second (120 - 240 a minute)
#  * NFPA 1901 13.8.11 (US fire apparatus): at least 75 flashes a minute per
#    light; NFPA 1900 (2024): 60 - 240 a minute. Steady-burning allowed.
#  * SAE J595 / J845: up to 4 Hz
#  * Whelen: SignalAlert 120 (single, alternating), DoubleFlash 75 / 150,
#    CometFlash 120 (4 impulses), RapidFire 240
#  * Federal Signal JetSolaris JLX: Alternate Quad Flash 76 QFPM, 40 ms per
#    lighthead in its wrap-around sweeps
#  * FAA 14 CFR 23 / 25 / 27 / 29.1401: anti-collision 40 - 100 a minute
# Each: bursts a minute per light, flashes per burst, on-time of one flash
# (ms), start-to-start of the flashes in a burst (ms), two groups in turn.
# The game cannot flash shorter than 6.4 % of a cycle (Intensity Limit
# 0.99): shorter on-times are rounded up to that.
# ---------------------------------------------------------------------------
PATTERN_ITEMS = [
    ('TOGETHER', "All Together", "Every lamp flashes at the same time, 120 a minute (Whelen "
                                 "120 single flashes a minute, simultaneous)"),
    ('SINGLE_ALT', "Alternating Single", "Two groups in turn, one 70 ms flash each, 120 a "
                                         "minute (Whelen SignalAlert 120, Federal Signal "
                                         "alternating single)"),
    ('WIGWAG', "Wig-Wag", "Two groups in turn with long, soft flashes (on ~40 % of the cycle, "
                          "fading in and out), 75 a minute - headlight / halogen style "
                          "(NFPA 1901: at least 75 a minute)"),
    ('DOUBLE', "Double Flash", "Two groups in turn, two 50 ms flashes each, 75 a minute "
                               "(Whelen DoubleFlash 75)"),
    ('DOUBLE_FAST', "Double Flash 150", "Two groups in turn, two quick flashes each, 150 a "
                                        "minute (Whelen DoubleFlash 150)"),
    ('TRIPLE', "Triple Flash", "Two groups in turn, three 50 ms flashes each, 75 a minute"),
    ('QUAD', "Quad Flash", "Two groups in turn, four quick flashes each, 76 a minute (Federal "
                           "Signal Alternate Quad Flash 76 QFPM)"),
    ('COMET', "Comet Flash", "Two groups in turn, a burst of four very quick flashes, 120 a "
                             "minute (Whelen CometFlash 120)"),
    ('RAPID', "Rapid Fire", "Two groups in turn, one short flash each, 240 a minute - the "
                            "fastest NFPA 1900 / SAE J595 allow (Whelen RapidFire 240)"),
    ('LED_TRIPLE', "LED Triple (2 short + 1 long)",
     "Modern LED pattern: two groups in turn, each with two short flashes and a longer "
     "third flash (twice as long), 75 a minute (every flash set on its own - see Edit "
     "Each Flash)"),
    ('LAFD_TRIPLE', "LAFD / California LED Triple",
     "Two quick flashes followed by a long one (about three times as long), sides in turn, "
     "75 a minute - the LED strobe look of LAFD / California apparatus. California also "
     "wants one steady-burning red light facing forward (Vehicle Code 25252): give that "
     "lamp Steady"),
    ('EU_SINGLE', "EU Single Flash (R65)", "All together, one flash 3 times a second (UN R65: "
                                           "2 - 4 flashes a second)"),
    ('EU_DOUBLE', "EU Double Flash (R65)", "Two groups in turn, a double flash twice a second "
                                           "(UN R65: 2 - 4 groups a second)"),
    ('CHASE', "Chase", "The lamps flash one after another along the row, 60 ms each, 120 "
                       "sweeps a minute"),
    ('STEADY', "Steady", "No flashing (steady-burning lights are allowed by NFPA)"),
    ('FAA_BEACON', "FAA Anti-Collision Beacon",
     "Red anti-collision beacon (top / belly / tail): one 150 ms flash 50 times a minute - FAA "
     "14 CFR 23 / 25 / 27 / 29.1401 allow 40 - 100"),
    ('FAA_STROBE', "FAA Strobe", "White anti-collision strobe (wing tips / tail): the shortest "
                                 "flash the game can do, 50 times a minute"),
    ('FAA_STROBE2', "FAA Double Strobe", "White strobe with two very short flashes, 50 times a "
                                         "minute"),
    ('FAA_PULSE', "FAA Pulse Landing Lights", "Landing / taxi lights left and right in turn, "
                                              "45 times a minute, on half the time"),
    ('FAA_POSITION', "FAA Position Lights", "Steady navigation lights (red left, green right, "
                                            "white tail)"),
]
# key: (bursts a minute, flashes, on ms (0 = shortest), step ms, two groups)
PATTERN_SPEC = {
    'TOGETHER': (120, 1, 60, 0, False),
    'SINGLE_ALT': (120, 1, 70, 0, True),
    'WIGWAG': (75, 1, 320, 0, True),
    'DOUBLE': (75, 2, 50, 120, True),
    'DOUBLE_FAST': (150, 2, 35, 75, True),
    'TRIPLE': (75, 3, 50, 110, True),
    'QUAD': (76, 4, 45, 85, True),
    'COMET': (120, 4, 0, 60, True),
    'RAPID': (240, 1, 40, 0, True),
    'LED_TRIPLE': (75, 3, 50, 0, True),
    'LAFD_TRIPLE': (75, 3, 50, 0, True),
    'EU_SINGLE': (180, 1, 50, 0, False),
    'EU_DOUBLE': (120, 2, 40, 90, True),
    'CHASE': (120, 1, 60, 0, False),
    'STEADY': (0, 1, 0, 0, False),
    'FAA_BEACON': (50, 1, 150, 0, False),
    'FAA_STROBE': (50, 1, 0, 0, False),
    'FAA_STROBE2': (50, 2, 0, 120, False),
    'FAA_PULSE': (45, 1, 640, 0, True),
    'FAA_POSITION': (0, 1, 0, 0, False),
}
# Bursts with flashes of different length: [(start ms, on ms)] from the start
# of the burst. Must end within half a cycle (the other side's turn).
BURST_SHAPES = {
    'LED_TRIPLE': [(0, 50), (105, 50), (210, 100)],
    'LAFD_TRIPLE': [(0, 50), (100, 50), (200, 170)],
}
GROUP_ITEMS = [
    ('SIDE', "Left / Right", "Lamps on the left flash against lamps on the right (lamps on the "
                             "centre line take turns along the row)"),
    ('ORDER', "Every Other", "Every other lamp along the row"),
    ('FRONT_BACK', "Front / Back", "Front lamps against rear lamps"),
    # added last: Blender stores the item's number, earlier files keep theirs
    ('AUTO', "Auto (Left / Right or Front / Back)",
     "Found from where the lamps are: lamps left and right of the centre line flash in turn "
     "(one side 0.0, the other 1.0); lamps on the centre line, or all on one side, go front "
     "against back"),
]


def pattern_timing(key):
    """(Flash Frequency, flashes, Intensity Limit, two groups, Flash Gap or
    0) of a pattern, worked out from its real timing."""
    per_min, flashes, on_ms, step_ms, two = PATTERN_SPEC[key]
    if per_min <= 0:
        return 0.0, flashes, 0.0, two, 0.0
    cycle = 60.0 / per_min
    freq = round(OFFSET_CYCLE / cycle, 4)
    limit = round(limit_for_duty(on_ms / 1000.0 / cycle), 4) if on_ms > 0 else ILIMIT_MAX
    gap = round(step_ms / 1000.0 / cycle, 4) if step_ms > 0 else 0.0
    return freq, flashes, limit, two, gap


def pattern_name(key):
    return dict((k, n) for k, n, _d in PATTERN_ITEMS).get(key, key)


def _pattern_update(self, context):
    if self.use_pattern:
        from .features import light_pattern_update
        light_pattern_update(self, context)


def _get_flash_length(self):
    return 100.0 * duty_for_limit(self.intensitylimit)


def _set_flash_length(self, value):
    # panel only (never copied): goes to the selected lights like the limit
    lim = round(limit_for_duty(value / 100.0), 4)
    if hasattr(self, "extra_flashes"):          # a light
        _spread(self, lambda ls: None if abs(lim - ls.intensitylimit) <= 1e-6
                else set_flash_limit(ls, lim))
    else:                                       # one flash of a Multi-Flash
        _ITEM_LIMIT_SETTER(self, lim)


def flash_lines(ls, freq=None, limit=None, capint=None):
    """How a flash looks in the game, in short lines for the panel."""
    freq = ls.flashfreq if freq is None else freq
    limit = ls.intensitylimit if limit is None else limit
    capint = ls.capint if capint is None else capint
    if freq <= STEADY_FREQ:
        return ["Steady, full brightness"]
    cyc = cycle_seconds(freq)
    if not capint:
        return ["Pulses dark - full - dark", "every %.2f s (limit not used)" % cyc]
    d = duty_for_limit(limit)
    if d >= 0.999:
        return ["Always on, brightness", "pulses 0 - 100 %% every %.2f s" % cyc]
    on = d * cyc
    lines = ["On %s of every %.2f s" % (("%d ms" % round(on * 1000)) if on < 0.2
                                         else ("%.2f s" % on), cyc),
             "Brightness %d - 100 %%" % round(100 * clamp(limit, 0.0, ILIMIT_MAX, 0.0))]
    if on < SHORT_FLASH:
        lines.append("Very short: may be missed at low fps")
    return lines


def flash_summary(ls, freq=None, limit=None, capint=None):
    """One line about how a flash looks in the game."""
    freq = ls.flashfreq if freq is None else freq
    limit = ls.intensitylimit if limit is None else limit
    capint = ls.capint if capint is None else capint
    if freq <= STEADY_FREQ:
        return "Steady, full brightness"
    cyc = cycle_seconds(freq)
    if not capint:
        return "Pulses 0 - 100 %% and back every %.2f s (limit not used)" % cyc
    d = duty_for_limit(limit)
    if d >= 0.999:
        return "Always on, brightness pulses 0 - 100 %% every %.2f s" % cyc
    on = d * cyc
    text = "On %s of %.2f s, brightness %d - 100 %%" % (
        ("%d ms" % round(on * 1000)) if on < 0.2 else ("%.2f s" % on), cyc,
        round(100 * clamp(limit, 0.0, ILIMIT_MAX, 0.0)))
    if on < SHORT_FLASH:
        text += " - may be missed at low frame rates"
    return text


def flash_duty(ls):
    """Part of a flash cycle a single flash of this light is on."""
    return duty_for_limit(ls.intensitylimit)


def flash_list(ls):
    """[(frequency, offset, limit)] of every flash of the light, its own
    first. Further flashes come a Flash Gap later each (a later flash has a
    smaller offset), or are edited one by one ('Edit Each Flash')."""
    first = (ls.flashfreq, ls.flashoffs, ls.intensitylimit)
    if ls.burst_custom:
        return [first] + [(f.flashfreq, f.flashoffs, f.intensitylimit)
                          for f in ls.extra_flashes][:MAX_FLASHES - 1]
    return _simple_flashes(ls)


def _simple_flashes(ls):
    """flash_list from Multi-Flash and Flash Gap alone."""
    first = (ls.flashfreq, ls.flashoffs, ls.intensitylimit)
    if ls.flashfreq <= 0.0:
        return [first]
    out = [first]
    for k in range(1, int(ls.flash_burst)):
        offs = (ls.flashoffs - k * ls.burst_gap * OFFSET_CYCLE) % OFFSET_CYCLE
        out.append((ls.flashfreq, offs, ls.intensitylimit))
    return out


def burst_count(ls):
    return len(flash_list(ls))


def burst_offsets(ls):
    """Flash Offset of each flash of the light (one for a single flash)."""
    return [o for _f, o, _l in flash_list(ls)]


def set_extra_flashes(ls, items):
    """Replace the separately edited flashes: items = [(freq, offset, limit)]."""
    ls.extra_flashes.clear()
    for f, o, l in list(items)[:MAX_FLASHES - 1]:
        it = ls.extra_flashes.add()
        it.flashfreq = f
        it.flashoffs = o
        it.intensitylimit = l


def move_flashes(ls, delta):
    """Move the separately edited flashes ('Edit Each Flash') by delta Flash
    Offset units, so the whole Multi-Flash keeps its shape."""
    if abs(delta) < 1e-9:
        return
    for f in ls.extra_flashes:
        f.flashoffs = (f.flashoffs + delta) % OFFSET_CYCLE


def set_flash_offset(ls, value, wrap=None):
    """Set a light's Flash Offset; its other flashes move along with it (a
    left / right pair keeps the same Multi-Flash, half a cycle apart).
    wrap: e.g. OFFSET_CYCLE to keep the value within one cycle (1.0 + 1.0
    gives 0.0, not 2.0)."""
    value = clamp(value, -1e6, 1e6, 0.0)
    if wrap:
        value %= wrap
    value = clamp(value, 0.0, FLASHOFFS_MAX, 0.0)
    move_flashes(ls, value - ls.flashoffs)
    ls.flashoffs = value


def copy_burst(src, dst):
    """Give dst the Multi-Flash of src: the same flashes, the same time after
    dst's own first flash (dst keeps its own Flash Offset)."""
    d = dst.flashoffs - src.flashoffs
    set_extra_flashes(dst, [(f.flashfreq, (f.flashoffs + d) % OFFSET_CYCLE, f.intensitylimit)
                            for f in src.extra_flashes])
    if dst.flash_burst != src.flash_burst:
        dst.flash_burst = src.flash_burst
    if abs(dst.burst_gap - src.burst_gap) > 1e-9:
        dst.burst_gap = src.burst_gap
    if dst.burst_custom != src.burst_custom:
        dst.burst_custom = src.burst_custom     # extras are already there: kept


# ---------------------------------------------------------------------------
# Timing edits in the panel. The panel and the Light Manager show the edit_*
# copies of the timing settings: an edit made there on a selected light goes
# to every selected light (like holding Alt), and a new Flash Offset moves the
# light's other flashes along. Scripts set the real settings (flashfreq,
# flashoffs, ...), which change only that light.
# ---------------------------------------------------------------------------
_spreading = False


def other_selected_lights(ob):
    """The other selected lights, when ob is selected; else []."""
    try:
        if ob is None or not ob.select_get():
            return []
        sel = list(getattr(bpy.context, "selected_editable_objects", None) or [])
    except (RuntimeError, ReferenceError, AttributeError):
        return []
    out = []
    for o in sel:
        if o == ob or o.type not in {'MESH', 'EMPTY'} or o.get(RADIATION_TAG):
            continue
        ls = getattr(o, "light_settings", None)
        if ls is not None and ls.enable:
            out.append(o)
    return out


def _spread(ls, apply):
    """apply(light_settings) on ls and, when its light is selected, on every
    other selected light."""
    global _spreading
    apply(ls)
    if _spreading:
        return
    _spreading = True
    others = []
    try:
        others = other_selected_lights(ls.id_data)
        for o in others:
            apply(o.light_settings)
        _bar_follow([ls.id_data] + others)
    finally:
        _spreading = False
    _redraw()


def _bar_follow(obs):
    """Lamps of a built light bar: their other parts and, with 'Mirror
    Sides', their partner on the other half follow (features.bar_follow)."""
    obs = [o for o in obs if o is not None and "em4_bar" in o]
    if obs:
        from .features import bar_follow
        bar_follow(obs)


def _set_value(ident, value):
    def apply(ls):
        if getattr(ls, ident) != value:
            setattr(ls, ident, value)
    return apply


def _setter(ident):
    def setv(self, value):
        _spread(self, _set_value(ident, value))
    return setv


def _getter(ident):
    return lambda self: getattr(self, ident)


def _set_offset_edit(self, value):
    _spread(self, lambda ls: set_flash_offset(ls, value))


def set_flash_frequency(ls, value):
    """Set a light's Flash Frequency; every other flash of its Multi-Flash
    follows: those at the same speed get the new one, those at their own
    speed keep the same ratio to it (a pattern keeps its shape)."""
    old = ls.flashfreq
    if abs(old - value) <= 1e-9:
        return
    for f in ls.extra_flashes:
        if abs(f.flashfreq - old) < 1e-4:
            f.flashfreq = value
        elif old > STEADY_FREQ and value > STEADY_FREQ:
            f.flashfreq = clamp(f.flashfreq * value / old, 0.0, FLASHFREQ_MAX, f.flashfreq)
    ls.flashfreq = value


def set_flash_limit(ls, value):
    """Set a light's Intensity Limit (flash 1's length); the other flashes of
    its Multi-Flash are made longer or shorter in the same proportion (a
    short-short-long burst stays short-short-long)."""
    value = clamp(value, 0.0, ILIMIT_MAX, 0.0)
    old = ls.intensitylimit
    if abs(old - value) <= 1e-9:
        return
    d0, d1 = duty_for_limit(old), duty_for_limit(value)
    if d0 > 1e-6:
        r = d1 / d0
        for f in ls.extra_flashes:
            f.intensitylimit = round(limit_for_duty(min(duty_for_limit(f.intensitylimit) * r,
                                                        1.0)), 4)
    ls.intensitylimit = value


def _set_limit_edit(self, value):
    _spread(self, lambda ls: set_flash_limit(ls, value))


def _set_freq_edit(self, value):
    _spread(self, lambda ls: set_flash_frequency(ls, value))


_BURST_IDS = [k for k, _n, _d in BURST_ITEMS]


def _get_burst_edit(self):
    return _BURST_IDS.index(self.flash_burst)


def _set_burst_edit(self, value):
    _spread(self, _set_value("flash_burst", _BURST_IDS[value]))


def _item_index(ls, item):
    p = item.as_pointer()
    for i, f in enumerate(ls.extra_flashes):
        if f.as_pointer() == p:
            return i
    return -1


def _item_setter(ident):
    """Setter of a flash of a Multi-Flash in the panel: the same flash of the
    other selected lights changes too (its offset relative to each light's
    own first flash)."""
    def setv(self, value):
        global _spreading
        if getattr(self, ident) != value:
            setattr(self, ident, value)
        ob = self.id_data
        ls = getattr(ob, "light_settings", None)
        if _spreading or ls is None:
            _redraw()
            return
        i = _item_index(ls, self)
        _spreading = True
        try:
            sel = other_selected_lights(ob)
            for o in sel:
                other = o.light_settings
                if i < 0 or not other.burst_custom or \
                        len(other.extra_flashes) != len(ls.extra_flashes):
                    copy_burst(ls, other)
                    continue
                f = other.extra_flashes[i]
                if ident == "flashoffs":
                    f.flashoffs = (other.flashoffs + value - ls.flashoffs) % OFFSET_CYCLE
                elif getattr(f, ident) != value:
                    setattr(f, ident, value)
            _bar_follow([ob] + sel)
        finally:
            _spreading = False
        _redraw()
    return setv


_ITEM_LIMIT_SETTER = _item_setter("intensitylimit")

# the edit_* panel copies; never copied, pasted or saved in presets
UI_EDIT_PROPS = frozenset({
    "edit_flashfreq", "edit_flashoffs", "edit_intensitylimit", "edit_capint",
    "edit_flash_burst", "edit_burst_gap", "edit_burst_custom",
    "lamp_flashfreq", "lamp_flashoffs", "lamp_flash_length",
    "edit_corona", "edit_lightcolor", "lamp_color", "lamp_corona", "bar_corona",
    "edit_polygoncolor", "edit_look_color", "edit_showcorona", "edit_showpoly",
    "edit_radiate", "edit_lighttype", "edit_lightvis",
})


# Light bar panel: the timing of one lamp of a built bar. Only that lamp
# changes (not the other selected lights), all its flashes with it, and with
# 'Mirror Sides' on its partner on the other half of the bar gets the same
# flashes half a cycle later (features.bar_lamp_edit).
def _lamp_setter(what):
    def setv(self, value):
        from .features import bar_lamp_edit
        bar_lamp_edit(self.id_data, what, value)
        _redraw()
    return setv


# Colour and corona size. The Corona box: an edit goes to every selected
# light, and a lamp of a built bar takes its other parts and (Mirror Lamps)
# its partner on the other half along. The Light Bar box: one lamp (and its
# partner), or every lamp at once (features.bar_lamp_look / bar_look_all).
def _spread_look(ls, apply):
    global _spreading
    apply(ls)
    if _spreading:
        return
    _spreading = True
    try:
        others = other_selected_lights(ls.id_data)
        for o in others:
            apply(o.light_settings)
        bars = [o for o in [ls.id_data] + others if o is not None and "em4_bar" in o]
        if bars:
            from .features import bar_look_follow
            bar_look_follow(bars, apply)
    finally:
        _spreading = False
    _redraw()


def _rgb(value, default):
    try:
        return tuple(clamp(value[i], 0.0, 1.0, default[i]) for i in range(3))
    except (TypeError, IndexError):
        return tuple(default)


def _set_corona_edit(self, value):
    v = clamp(value, 0.0, CORONA_MAX, self.corona)
    _spread_look(self, lambda ls: setattr(ls, "corona", v))


def _get_color_edit(self):
    return tuple(self.lightcolor)


def _set_color_edit(self, value):
    c = _rgb(value, self.lightcolor)
    _spread_look(self, lambda ls: setattr(ls, "lightcolor", c))


def _get_polycolor_edit(self):
    return tuple(self.polygoncolor)


def _set_polycolor_edit(self, value):
    c = _rgb(value, self.polygoncolor)
    _spread_look(self, lambda ls: setattr(ls, "polygoncolor", c))


def _set_look_color_edit(self, value):
    """One colour for everything of every selected light: Light Color (also
    the radiation's), Polygon Color and a corona texture of that colour."""
    from .features import set_look
    c = _rgb(value, self.lightcolor)
    near = [self.id_data] + other_selected_lights(self.id_data)
    _spread_look(self, lambda ls: set_look([ls.id_data], 'color', c, near))


def _spread_plain(ls, apply):
    """apply(light_settings) on ls and every other selected light - not on
    the other parts of a bar's lamp (only one of them shows the corona)."""
    global _spreading
    apply(ls)
    if _spreading:
        return
    _spreading = True
    try:
        for o in other_selected_lights(ls.id_data):
            apply(o.light_settings)
    finally:
        _spreading = False
    _redraw()


def _plain_setter(ident):
    def setv(self, value):
        _spread_plain(self, _set_value(ident, value))
    return setv


def _enum_edit(ident, items):
    """get / set of an enum copy whose edits go to every selected light."""
    ids = [it[0] for it in items]

    def get(self):
        try:
            return ids.index(getattr(self, ident))
        except ValueError:
            return 0

    def setv(self, value):
        if 0 <= value < len(ids):
            _spread_plain(self, _set_value(ident, ids[value]))
    return get, setv


_TYPE_EDIT = _enum_edit("lighttype", LIGHT_TYPE_ITEMS)
_VIS_EDIT = _enum_edit("lightvis", LIGHT_VIS_ITEMS)


def _lamp_look_setter(what):
    def setv(self, value):
        from .features import bar_lamp_look
        bar_lamp_look(self.id_data, what, value)
        _redraw()
    return setv


def _set_bar_corona(self, value):
    from .features import bar_look_all
    bar_look_all(self.id_data, 'corona', value)
    _redraw()


def _corona_place_update(self, context):
    ob = self.id_data
    if context is None or not self.enable or ob.type != 'MESH' or not ob.data.polygons:
        return
    from .shapes import place_corona
    place_corona(ob, gamedata.GameSpace.from_scene(context.scene))
    _redraw()


def flash_wave(freq, offs, limit, t, capint=True):
    """Brightness 0..1 of one flash at time t (seconds), as the game works
    it out: off below the Intensity Limit (Cap Intensity on), else the
    height of the wave."""
    if freq <= STEADY_FREQ:
        return 1.0
    v = (math.sin(math.pi * (t * freq + offs)) + 1.0) * 0.5
    if capint and v < clamp(limit, 0.0, ILIMIT_MAX, 0.0):
        return 0.0
    return v


def flash_brightness(ls, t):
    """Brightness 0..1 of a light at time t (seconds), every flash included."""
    return max(flash_wave(f, o, l, t, ls.capint) for f, o, l in flash_list(ls))


def wave_peak(freq, offs, limit, ta, tb, capint=True):
    """Highest brightness 0..1 of one flash from ta to tb (seconds, ta <= tb),
    worked out exactly: 1 when a crest of the wave falls in between, else the
    higher end. The Intensity Limit cut can't change where the highest point
    is, so it is applied afterwards."""
    if freq <= STEADY_FREQ:
        return 1.0
    pa, pb = ta * freq + offs, tb * freq + offs
    # crests of sin(pi * p) are at p = 0.5 + 2k
    if 0.5 + 2.0 * math.ceil((pa - 0.5) * 0.5) <= pb:
        v = 1.0
    else:
        v = (max(math.sin(math.pi * pa), math.sin(math.pi * pb)) + 1.0) * 0.5
    if capint and v < clamp(limit, 0.0, ILIMIT_MAX, 0.0):
        return 0.0
    return v


def flashes_peak(flashes, capint, ta, tb):
    """wave_peak over a flash_list: the light's highest brightness from ta to tb."""
    return max(wave_peak(f, o, l, ta, tb, capint) for f, o, l in flashes)


def flash_peak(ls, ta, tb):
    """Highest brightness 0..1 of a light from ta to tb (seconds), every flash
    included. The preview draws this for each redraw, so a flash shorter
    than the time between two redraws still shows (sampling only the moment
    of the redraw drops it now and then)."""
    if tb <= ta:
        return flash_brightness(ls, tb)
    return flashes_peak(flash_list(ls), ls.capint, ta, tb)


def _on_masks(flashes, samples=720):
    """On / off of each flash over one cycle (all flashes at one frequency):
    flash_wave(f, o, l, t) > 0, worked out the same way for a whole row."""
    period = cycle_seconds(flashes[0][0])
    ts = [period * i / samples for i in range(samples)]
    sin, pi = math.sin, math.pi
    out = []
    for f, o, l in flashes:
        if f <= STEADY_FREQ:
            out.append([True] * samples)
            continue
        lim = clamp(l, 0.0, ILIMIT_MAX, 0.0)
        out.append([not v < lim and v > 0.0
                    for v in [(sin(pi * (t * f + o)) + 1.0) * 0.5 for t in ts]])
    return out


def _segments(mask):
    """Number of separate on-stretches in a cyclic on / off list."""
    n = len(mask)
    return sum(1 for i in range(n) if mask[i] and not mask[i - 1]) or (1 if all(mask) else 0)


_burst_memo = {}
BURST_MEMO_MAX = 1024       # timings kept (a vehicle has a few dozen)


def burst_problem(ls):
    """Why the flashes of a Multi-Flash will not show as separate flashes,
    or None. Kept per timing: the panels ask for every light at each
    redraw, and the check samples each flash over a whole cycle."""
    key = (tuple(flash_list(ls)), ls.burst_custom, ls.flash_burst, ls.capint, ls.burst_gap)
    try:
        return _burst_memo[key]
    except KeyError:
        pass
    if len(_burst_memo) >= BURST_MEMO_MAX:
        _burst_memo.clear()
    problem = _burst_memo[key] = _burst_problem(*key)
    return problem


def _burst_problem(flashes, custom, burst, capint, gap):
    """burst_problem from the timing alone: flash_list, Edit Each Flash,
    Multi-Flash, Cap Intensity and Flash Gap."""
    freq = flashes[0][0]            # the light's own flash comes first
    if not custom and burst != '1' and freq <= 0.0:
        return "Multi-Flash needs a Flash Frequency"
    if len(flashes) < 2:
        return None
    if not capint:
        return "Cap Intensity is off: the game ignores the Intensity Limit, so the " \
               "flashes pulse into each other"
    if freq <= 0.0:
        return "flash 1 has Flash Frequency 0: it is always on"
    for i, (f, _o, _l) in enumerate(flashes[1:], 2):
        if f <= 0.0:
            return "flash %d has Flash Frequency 0: it is always on" % i
    if any(abs(f - flashes[0][0]) > 1e-6 for f, _o, _l in flashes):
        return None          # different frequencies: the flashes drift past each other
    masks = _on_masks(flashes)
    for a in range(len(masks)):
        if not any(masks[a]):
            return "flash %d never lights up" % (a + 1)
        for b in range(a + 1, len(masks)):
            if any(x and y for x, y in zip(masks[a], masks[b])):
                if not custom:
                    return "the flashes run together - raise the Flash Gap or the Intensity Limit"
                return "flashes %d and %d run together - move their Flash Offsets apart or " \
                       "raise their Intensity Limit" % (a + 1, b + 1)
    combined = [any(m[i] for m in masks) for i in range(len(masks[0]))]
    if sum(combined) > 0.9 * len(combined) or (
            not custom
            and (len(flashes) - 1) * gap + duty_for_limit(flashes[0][2]) > 0.95):
        return "the flashes fill the whole cycle - lower the Flash Gap or the frequency"
    return None


# Bright Light (game value 'brightlight'), as em4.exe draws it:
#  * the map has two light levels that follow the time of day (0x4675c0:
#    tables 0x9d5f90 and 0x9d5f30 x the console value e4_lightfactor, 1.0).
#    The normal level is 1.0 at night (21:00 - 5:00) and 0.2 at midday
#    (9:00 - 14:00); the bright level is the other way round, 0.32 at night
#    and 1.0 at midday (MAP_LEVELS in preview.py)
#  * radiation and polygons are coloured with the normal level, or with the
#    bright one when Bright Light is on (0x46e0ee, 0x46e974). Coronas use
#    neither: their colour is white with the light's brightness as alpha
#    (0x46bcc1)
#  * a bug in the game: once a light is built, each change of its brightness
#    (every flash) recolours its polygons in 0x46bf30, which for a Bright
#    Light multiplies the colour by brightness / 255 and again / 255 instead
#    of by brightness x level / 255 / 255 - black, and a black polygon
#    leaves the lens as it is (blend dst_color, one). A steady Bright Light
#    keeps the colour it was built with until the map's level changes, then
#    it turns black as well. Polygon Darken is not affected (full colour).
#    No stock light uses Bright Light (0 of 2,838); 510 mod lights do.
def bright_problem(ls, has_polys):
    """What the game does wrong with the polygons of a Bright Light, or
    None."""
    if not ls.brightlight or not has_polys or ls.polydarken:
        return None
    if any(f > STEADY_FREQ for f, _o, _l in flash_list(ls)):
        return ("Bright Light: the game draws its polygons black while it flashes, so they "
                "don't show (a bug in the game) - turn Bright Light off")
    return ("Bright Light: the game draws its polygons at a third at night and black once "
            "the map's light level changes (a bug in the game) - turn Bright Light off")


# Lamps: game files build one lamp from a lit light (corona + radiation) and
# polygon-only partners at the same spot with the same timing. Only one of
# them may radiate, else the game draws the radiation twice.
LAMP_SPOT = 5.0            # game units between coronas of one lamp


def same_timing(a, b):
    """Two lights (light_settings) that flash together."""
    return (a.lighttype == b.lighttype and a.lightvis == b.lightvis
            and abs(a.flashfreq - b.flashfreq) < 1e-4
            and abs(a.flashoffs - b.flashoffs) < 1e-4)


def same_lamp(ob_a, ob_b, space):
    """Two light objects that are parts of one lamp: same timing, coronas
    (object origins) at the same spot."""
    if not same_timing(ob_a.light_settings, ob_b.light_settings):
        return False
    d = ob_a.matrix_world.translation - ob_b.matrix_world.translation
    return d.length * space.k <= LAMP_SPOT


def double_radiation(obs, space):
    """Pairs of radiating lights that are parts of one lamp (same_lamp; each
    light's settings are read once, not once per pair)."""
    rad = []
    for o in obs:
        ls = o.light_settings
        if ls.enable and ls.radiate:
            rad.append((o, ls.lighttype, ls.lightvis, ls.flashfreq, ls.flashoffs,
                        o.matrix_world.translation.copy()))
    k = space.k
    pairs = []
    for i, (a, ta, va, fa, oa, pa) in enumerate(rad):
        for j in range(i + 1, len(rad)):
            b, tb, vb, fb, ob, pb = rad[j]
            if (ta == tb and va == vb and abs(fa - fb) < 1e-4 and abs(oa - ob) < 1e-4
                    and (pa - pb).length * k <= LAMP_SPOT):
                pairs.append((a, b))
    return pairs


RADIATION_TAG = "em4_radiation_of"      # custom property on a radiation plane object


def plane_owner(plane):
    """The light a radiation plane belongs to, or None.

    The plane carries the name of its light (RADIATION_TAG). A copy of a light
    (Shift+D, Ctrl+C / Ctrl+V) also points at the plane, but the plane keeps
    the original's name, so only one light owns it. When the light was renamed
    the old name is gone: then the one light pointing at the plane owns it."""
    if plane is None:
        return None
    tag = plane.get(RADIATION_TAG)
    if isinstance(tag, str) and tag:
        light = bpy.data.objects.get(tag)
        if light is not None and light.light_settings.radiation_obj == plane:
            return light
    users = [o for o in bpy.data.objects
             if o.light_settings.radiation_obj == plane and o != plane]
    if len(users) == 1:
        return users[0]
    return None


RAD_MIN_CORNERS, RAD_MAX_CORNERS = 3, 8
SRC_FACES = "em4_src_faces"    # object property: face indices of the model the light was made from
SRC_ANGLE = "em4_src_angle"    # object property: Merge Face Angle used when it was made
POS_PROPS = tuple("pos%d" % i for i in range(1, RAD_MAX_CORNERS + 1))


def alert_label(layout, text, icon='ERROR'):
    """A problem line in red (Blender's alert colour) on a row of its own,
    so nothing drawn after it turns red too."""
    row = layout.row()
    row.alert = True
    row.label(text=text, icon=icon)
    return row


def plane_corners(ob):
    """Local corner positions of a radiation plane in outline order (the
    order of its face when it has one face, else vertex order), or None when
    it does not have 3 - 8 corners."""
    if ob.mode == 'EDIT':
        import bmesh
        bm = bmesh.from_edit_mesh(ob.data)
        bm.faces.ensure_lookup_table()
        if len(bm.faces) == 1 and len(bm.faces[0].verts) == len(bm.verts):
            co = [v.co.copy() for v in bm.faces[0].verts]
        else:
            co = [v.co.copy() for v in bm.verts]
    else:
        me = ob.data
        if len(me.polygons) == 1 and len(me.polygons[0].vertices) == len(me.vertices):
            co = [me.vertices[i].co.copy() for i in me.polygons[0].vertices]
        else:
            co = [v.co.copy() for v in me.vertices]
    if not RAD_MIN_CORNERS <= len(co) <= RAD_MAX_CORNERS:
        return None
    return co


def exi_collection(scene):
    """The collection new lights go in ("EXI", which Export > Collections
    reads): this file's own one (not one linked from a library), made when
    missing and linked into the scene when it is not part of it, so a new
    light never ends up outside the scene."""
    col = next((c for c in bpy.data.collections
                if c.name == "EXI" and c.library is None and c.override_library is None), None)
    if col is None:
        col = bpy.data.collections.new("EXI")
    if col != scene.collection and col not in scene.collection.children_recursive:
        scene.collection.children.link(col)
    return col


def select_new(context, obs):
    """Select obs (the first one active) and unselect the rest. Objects the
    view layer cannot select (their collection is excluded or hidden) are
    skipped; returns how many of obs could not be selected."""
    for o in context.selected_objects:
        o.select_set(False)
    missed = 0
    first = True
    for o in obs:
        try:
            o.select_set(True)
            if first:
                context.view_layer.objects.active = o
                first = False
        except (RuntimeError, ValueError):
            missed += 1
    return missed


def radiation_plane(ls):
    """The movable radiation plane object of a light, or None (also None when
    it was deleted from the scene, does not have 3 - 8 corners or belongs to
    another light - a copy made with Shift+D still points at the original's
    plane)."""
    ob = ls.radiation_obj
    if ob is None or ob.type != 'MESH' or not ob.users_collection:
        return None
    if plane_owner(ob) != ls.id_data:
        return None
    if plane_corners(ob) is None:
        return None
    return ob


def set_plane_corners(plane, world_pts):
    """Give a radiation plane these world corners (any count 3 - 8): one face
    in outline order. A mesh shared with another object is copied first."""
    if plane.data.users > 1:
        plane.data = plane.data.copy()
    inv = plane.matrix_world.inverted()
    me = plane.data
    me.clear_geometry()
    me.from_pydata([inv @ p for p in world_pts], [], [tuple(range(len(world_pts)))])
    me.update()


def corner_count(ls):
    return min(max(int(ls.rad_corners), RAD_MIN_CORNERS), RAD_MAX_CORNERS)


def radiation_points(ls):
    """The 3 - 8 radiation corners in world space, in outline order: from the
    radiation plane object while there is one (live, also in Edit Mode), else
    Position 1 - N."""
    from mathutils import Vector
    ob = radiation_plane(ls)
    if ob is None:
        return [Vector(getattr(ls, POS_PROPS[i])) for i in range(corner_count(ls))]
    mw = ob.matrix_world
    return [mw @ c for c in plane_corners(ob)]


def set_radiation_points(ls, pts):
    """Store 3 - 8 world corners as Position 1 - N. Fewer than 3 corners are
    refused (ValueError); more than 8 keep the first 8."""
    pts = list(pts)[:RAD_MAX_CORNERS]
    if len(pts) < RAD_MIN_CORNERS:
        raise ValueError("a radiation area needs at least %d corners" % RAD_MIN_CORNERS)
    ls.rad_corners = len(pts)
    for name, p in zip(POS_PROPS, pts):
        setattr(ls, name, tuple(p))


def radiation_pieces(pts):
    """Cut a radiation outline into the 4-corner areas the game uses (every
    game light has exactly 4 radiation points). 4 corners stay as they are;
    others become a fan of quads from corner 1. A 3-corner rest becomes a
    quad with a 4th corner half way along its closing edge (same shape, no
    zero-length edge)."""
    pts = [p.copy() for p in pts]
    n = len(pts)
    if n == 4:
        return [pts]
    pieces = []
    i = 1
    while i + 1 < n:
        if i + 2 < n:
            pieces.append([pts[0], pts[i], pts[i + 1], pts[i + 2]])
            i += 2
        else:
            a, b, c = pts[0], pts[i], pts[i + 1]
            pieces.append([a, b, c, (c + a) * 0.5])
            i += 1
    return pieces


# area_skew above this: the lightmap is visibly sheared (95% of the game's
# own radiation areas are below 0.22)
SKEW_WARN = 0.2


def area_skew(piece):
    """How far a 4-corner radiation area is from a parallelogram: the gap
    between the midpoints of its two diagonals over the longer diagonal (0 =
    a parallelogram). The game maps the lightmap onto its two triangles by
    the corners, so a skewed area shears the lightmap and moves its middle
    off the area's middle."""
    p0, p1, p2, p3 = piece
    size = max((p2 - p0).length, (p3 - p1).length)
    if size < 1e-9:
        return 0.0
    return ((p0 + p2) - (p1 + p3)).length * 0.5 / size


def radiation_problem(pts, short=False):
    """Why the game cannot show this radiation outline as one lightmap (one
    line; short: for the sidebar), or ""."""
    n = len(pts)
    if n == 3:
        if short:
            return "3 corners: the lightmap is squeezed into a triangle"
        return ("radiation of 3 corners: the game needs 4 and squeezes the lightmap into "
                "a triangle")
    if n != 4:
        k = len(radiation_pieces(pts))
        if short:
            return "%d corners: the game shows the lightmap %d times" % (n, k)
        return ("radiation of %d corners: the game shows the whole lightmap again in each "
                "of its %d 4-corner pieces" % (n, k))
    s = area_skew(pts)
    if s > SKEW_WARN:
        if short:
            return "Skewed (%d%%): the game shears the lightmap" % round(100.0 * s)
        return ("radiation area skewed (%d%%): the game shears the lightmap and moves its "
                "middle" % round(100.0 * s))
    return ""


def bake_radiation(ls):
    """Write the radiation plane's corners into Position 1 - N."""
    if radiation_plane(ls) is not None:
        set_radiation_points(ls, radiation_points(ls))


def copy_light_settings(src, dst):
    """Copy every light setting from one light_settings group to another.
    The radiation plane object is not shared: its current corners are
    copied as Position 1 - N."""
    for prop in src.bl_rna.properties:
        ident = prop.identifier
        if ident in {"rna_type", "name", "radiation_obj", "flash_length", "use_pattern",
                     "pattern", "pattern_groups", "light_index"} or ident in UI_EDIT_PROPS \
                or prop.is_readonly or prop.type == 'COLLECTION':
            continue
        setattr(dst, ident, getattr(src, ident))
    set_extra_flashes(dst, [(f.flashfreq, f.flashoffs, f.intensitylimit)
                            for f in src.extra_flashes])
    if radiation_plane(src) is not None:
        set_radiation_points(dst, radiation_points(src))


class EM4FlashItem(bpy.types.PropertyGroup):
    """One more flash of a Multi-Flash light (exported as its own light)."""
    flashfreq: FloatProperty(
        name="Frequency", default=2.0, min=0.0, max=FLASHFREQ_MAX, update=_redraw,
        description="Speed of this flash: one cycle takes 2 / frequency seconds")
    flashoffs: FloatProperty(
        name="Offset", default=0.0, min=0.0, max=FLASHOFFS_MAX, step=1, update=_redraw,
        description="When this flash comes (2.0 = a whole cycle; a smaller offset comes later)")
    intensitylimit: FloatProperty(
        name="Limit", default=0.98, min=0.0, max=ILIMIT_MAX, step=1, update=_redraw,
        description="Higher = shorter flash (9 % of a cycle at 0.98, 6.4 % at 0.99)")
    flash_length: FloatProperty(
        name="Length", subtype='PERCENTAGE', min=100.0 * MIN_DUTY, max=100.0,
        precision=1, get=_get_flash_length, set=_set_flash_length,
        description="How long this flash is on, in percent of its cycle (sets the Limit)")
    # panel copies: an edit goes to the same flash of every selected light
    edit_flashfreq: FloatProperty(
        name="Frequency", min=0.0, max=FLASHFREQ_MAX,
        get=_getter("flashfreq"), set=_item_setter("flashfreq"),
        description="Speed of this flash: one cycle takes 2 / frequency seconds (all "
                    "selected lights)")
    edit_flashoffs: FloatProperty(
        name="Offset", min=0.0, max=FLASHOFFS_MAX, step=1,
        get=_getter("flashoffs"), set=_item_setter("flashoffs"),
        description="When this flash comes (2.0 = a whole cycle; a smaller offset comes "
                    "later). Selected lights: the same time after their own first flash")
    edit_intensitylimit: FloatProperty(
        name="Limit", min=0.0, max=ILIMIT_MAX, step=1,
        get=_getter("intensitylimit"), set=_item_setter("intensitylimit"),
        description="Higher = shorter flash (9 % of a cycle at 0.98, 6.4 % at 0.99; all "
                    "selected lights)")


def _custom_update(self, context):
    """Switching 'Edit Each Flash' on starts from the current Multi-Flash."""
    if self.burst_custom and not len(self.extra_flashes):
        flashes = _simple_flashes(self)    # start from the simple Multi-Flash
        set_extra_flashes(self, flashes[1:] or [
            (self.flashfreq, (self.flashoffs - 0.3) % OFFSET_CYCLE, self.intensitylimit)])
    _redraw()


_D_FREQ = ("Speed of the flashing: one flash cycle takes 2 / Flash Frequency seconds (2.5 = "
           "1.25 flashes a second, like the stock blinkers; 0 = steady light)")
_D_OFFS = ("Shifts the flash in time: 2.0 is one whole flash cycle, so 1.0 = half a cycle "
           "(left / right in turn, like the stock vehicles), 0.5 = a quarter")
_D_OFFS_MOVE = ". The light's other flashes (Multi-Flash) move along with it"
_D_FREQ_MOVE = (". Its other flashes (Multi-Flash) follow: the same speed, or the same "
                "ratio to it")
_D_LIMIT_MOVE = ". Its other flashes (Multi-Flash) get longer or shorter with it"
_D_LIMIT = ("With Cap Intensity on, the light is off while its flash wave (0 - 1) is below "
            "this, and fades from this up to full while on. Higher = shorter flash: on for "
            "100 % of a cycle at 0, 50 % at 0.5, 36 % at 0.71 (stock blinkers), 20 % at 0.9, "
            "14 % at 0.95, 9 % at 0.98, 6.4 % at 0.99. Not used with Cap Intensity off")
_D_BURST = ("Flashes per cycle. Double / triple / quad are exported as more lights at the "
            "same spot, each a Flash Gap later (how the game's own vehicles do it)")
_D_GAP = ("Time from one flash of a Multi-Flash to the next, in parts of a flash cycle. Must "
          "be longer than one flash (see the Intensity Limit)")
_D_CUSTOM = ("Give every flash of the Multi-Flash its own Flash Frequency, Flash Offset and "
             "Intensity Limit (e.g. two short flashes and a long one). Flash 1 is the light's "
             "own setting")
_D_CAPINT = ("On (how the stock flashing lights are set): the light switches off below the "
             "Intensity Limit. Off: the limit is not used and the light pulses smoothly from "
             "dark to full")
_D_SEL = ". Changes every selected light"


class light_settings(bpy.types.PropertyGroup):
    # The class name, the property identifiers and their defaults are what a
    # .blend file stores, so they stay as they are: lights saved by every
    # earlier version (and by the old "Emergency4 (.e4p)" add-on) load with
    # their settings.
    lighttype: EnumProperty(
        name="Light Type",
        description="Game value 'lighttype': what kind of light this is in Emergency 4",
        items=LIGHT_TYPE_ITEMS,
        default='2',
    )
    lightvis: EnumProperty(
        name="Light Visibility",
        description="Game value 'lightvis': when the light is shown",
        items=LIGHT_VIS_ITEMS,
        default='0',
    )
    # legacy texture enums (hidden; see *_name)
    lightmap: EnumProperty(name="Lightmap (legacy)", items=LIGHTMAP_ITEMS)
    polytexture: EnumProperty(name="Polygon Lightmap (legacy)", items=LIGHTMAP_ITEMS)
    coronatex: EnumProperty(name="Corona Texture (legacy)", items=CORONA_ITEMS)

    coronatex_name: StringProperty(
        name="Corona Texture",
        description="Corona texture file (from the mod's or the game's Textures/Coronas folder)",
        default="",
        update=_name_updater("coronatex_name"),
    )
    lightmap_name: StringProperty(
        name="Lightmap",
        description="Lightmap used for the radiation (Textures/Lightmaps)",
        default="",
        update=_name_updater("lightmap_name"),
    )
    polytexture_name: StringProperty(
        name="Polygon Texture",
        description="Texture of the light polygons (Textures/Lightmaps)",
        default="",
        update=_name_updater("polytexture_name"),
    )
    lightcolor: FloatVectorProperty(
        name="Light Color",
        subtype='COLOR',
        default=[1.0, 1.0, 1.0],
        min=0,
        max=1,
        update=_redraw,
    )
    polygoncolor: FloatVectorProperty(
        name="Polygon Color",
        subtype='COLOR',
        default=[1.0, 1.0, 1.0],
        min=0,
        max=1,
        update=_redraw,
    )
    corona: FloatProperty(
        name="Corona Size",
        description="Corona size in game units (game files: 2 - 198)",
        default=50.0,
        min=0, max=CORONA_MAX,
        update=_redraw,
    )
    showcorona: BoolProperty(name="Show Corona", default=False, update=_redraw)
    radiate: BoolProperty(name="Radiation", default=False, update=_redraw)
    flashfreq: FloatProperty(
        name="Flash Frequency", description=_D_FREQ,
        default=0, min=0, max=FLASHFREQ_MAX, update=_redraw,
    )
    flashoffs: FloatProperty(
        name="Flash Offset", description=_D_OFFS,
        default=0, min=0, max=FLASHOFFS_MAX, update=_redraw,
    )
    intensitylimit: FloatProperty(
        name="Intensity Limit", description=_D_LIMIT,
        default=0, min=0, max=ILIMIT_MAX, update=_redraw,
    )
    flash_length: FloatProperty(
        name="Flash Length",
        description="How long the light is on, in percent of a flash cycle (Cap Intensity "
                    "on). Sets the Intensity Limit" + _D_SEL,
        subtype='PERCENTAGE', min=100.0 * MIN_DUTY, max=100.0, precision=1,
        get=_get_flash_length, set=_set_flash_length,
    )
    flash_burst: EnumProperty(
        name="Multi-Flash", description=_D_BURST,
        items=BURST_ITEMS, default='1', update=_redraw)
    burst_gap: FloatProperty(
        name="Flash Gap", description=_D_GAP,
        default=0.16, min=0.02, max=0.45, step=1, update=_redraw)
    burst_custom: BoolProperty(
        name="Edit Each Flash", default=False, update=_custom_update, description=_D_CUSTOM)
    extra_flashes: CollectionProperty(type=EM4FlashItem)
    # the timing as the panel shows it: an edit there goes to every selected
    # light, and a new Flash Offset moves the other flashes along (UI_EDIT_PROPS)
    edit_flashfreq: FloatProperty(
        name="Flash Frequency", description=_D_FREQ + _D_FREQ_MOVE + _D_SEL, min=0, max=FLASHFREQ_MAX,
        get=_getter("flashfreq"), set=_set_freq_edit)
    edit_flashoffs: FloatProperty(
        name="Flash Offset", description=_D_OFFS + _D_OFFS_MOVE + _D_SEL, min=0, max=FLASHOFFS_MAX,
        get=_getter("flashoffs"), set=_set_offset_edit)
    edit_intensitylimit: FloatProperty(
        name="Intensity Limit", description=_D_LIMIT + _D_LIMIT_MOVE + _D_SEL, min=0,
        max=ILIMIT_MAX, get=_getter("intensitylimit"), set=_set_limit_edit)
    edit_flash_burst: EnumProperty(
        name="Multi-Flash", description=_D_BURST + _D_SEL, items=BURST_ITEMS,
        get=_get_burst_edit, set=_set_burst_edit)
    edit_burst_gap: FloatProperty(
        name="Flash Gap", description=_D_GAP + _D_SEL, min=0.02, max=0.45, step=1,
        get=_getter("burst_gap"), set=_setter("burst_gap"))
    edit_burst_custom: BoolProperty(
        name="Edit Each Flash", description=_D_CUSTOM + _D_SEL,
        get=_getter("burst_custom"), set=_setter("burst_custom"))
    edit_capint: BoolProperty(
        name="Cap Intensity", description=_D_CAPINT + _D_SEL,
        get=_getter("capint"), set=_setter("capint"))
    use_pattern: BoolProperty(
        name="Preset Pattern", default=False, update=_pattern_update,
        description="Time this light (and the other selected lights) with a preset flash "
                    "pattern based on real warning lights. Changing the pattern applies it again")
    pattern: EnumProperty(
        name="Pattern", items=PATTERN_ITEMS, default='DOUBLE', update=_pattern_update,
        description="Preset flash pattern (timings from UN R65, NFPA, SAE and Whelen / Federal "
                    "Signal patterns)")
    pattern_groups: EnumProperty(
        name="Groups", items=GROUP_ITEMS, default='SIDE', update=_pattern_update,
        description="Which lamps flash against which, for patterns with two groups")
    showpoly: BoolProperty(name="Show Polygon", default=True, update=_redraw)
    capint: BoolProperty(
        name="Cap Intensity", default=True, update=_redraw, description=_D_CAPINT)
    polyglow: BoolProperty(
        name="Textured Polygon",
        description="Game value 'textured': the game draws the light polygons 4/3 bigger with "
                    "its soft-edged litpolygon_glow.tga over them (the Polygon Texture is not "
                    "used for it). Shown so in the Live Preview",
        default=False, update=_redraw,
    )
    polydarken: BoolProperty(
        name="Polygon Darken", default=False, update=_redraw,
        description="Game value 'darklight': the polygons keep their full colour while the "
                    "light is on instead of fading with the flash")
    fakevol: BoolProperty(name="Fake Volume", description="Billboard", default=False)
    brightlight: BoolProperty(
        name="Bright Light", default=False, update=_redraw,
        description="Game value 'brightlight': the radiation and polygons follow the "
                    "daylight - full at midday, a third at night (normal lights: full at "
                    "night, a fifth at midday). The game draws the polygons of a flashing "
                    "Bright Light black, so leave it off on lights with polygons")
    pos1: FloatVectorProperty(name="Position 1", size=3, default=[1.0, 1.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos2: FloatVectorProperty(name="Position 2", size=3, default=[-1.0, 1.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos3: FloatVectorProperty(name="Position 3", size=3, default=[-1.0, -1.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos4: FloatVectorProperty(name="Position 4", size=3, default=[1.0, -1.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos5: FloatVectorProperty(name="Position 5", size=3, default=[0.0, 0.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos6: FloatVectorProperty(name="Position 6", size=3, default=[0.0, 0.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos7: FloatVectorProperty(name="Position 7", size=3, default=[0.0, 0.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    pos8: FloatVectorProperty(name="Position 8", size=3, default=[0.0, 0.0, 0.0],
                              subtype='TRANSLATION', update=_redraw)
    rad_corners: IntProperty(
        name="Radiation Corners",
        description="Corners of the radiation area (3 - 8). The game uses 4 per light: other "
                    "shapes are exported as several 4-corner areas (extra lights that flash "
                    "together), each showing the whole lightmap",
        default=4, min=RAD_MIN_CORNERS, max=RAD_MAX_CORNERS, update=_redraw)
    burnstatus: IntProperty(
        name="Burn Status",
        description="Damage states in which the light works (game value 'burnstatus': "
                    "1 = intact, 3 = also damaged, 7 = also burnt; 3 in most game files)",
        default=3, min=BURNSTATUS_MIN, max=BURNSTATUS_MAX,
    )
    showpos: BoolProperty(name="Show Positions", default=False)
    radiation_obj: PointerProperty(
        type=bpy.types.Object,
        name="Radiation Plane",
        description="Movable plane that sets the radiation positions (made with 'Edit "
                    "Radiation Plane'). While it exists, its 4 corners are used",
        poll=lambda self, ob: ob.type == 'MESH',
        update=_redraw,
    )
    poly_source: PointerProperty(
        type=bpy.types.Object,
        name="Made From",
        description="The model object the light polygons were made from (Create EM4 Light). "
                    "Recalculate Polygons copies its faces again",
        poll=lambda self, ob: ob.type == 'MESH' and ob != self.id_data,
    )
    corona_inside: BoolProperty(
        name="Corona Inside Model", default=False, update=_corona_place_update,
        description="Put the corona a little behind the light polygons, inside the model "
                    "(more realistic glow from within the lamp). Create EM4 Light, Recalculate "
                    "Polygons and Centre Corona keep it there")
    corona_depth: FloatProperty(
        name="Depth", default=1.5, min=0.0, max=50.0, step=10, update=_corona_place_update,
        description="How far behind the middle of the light polygons the corona sits, in game "
                    "units (1.5 = about 2.5 cm at scale 6000)")
    rip_simplify: BoolProperty(
        name="Simple Shapes", default=True,
        description="Create EM4 Light / Recalculate Polygons: replace faces by one rectangle or "
                    "convex outline where it covers them (at most 15 % bigger), so the light "
                    "uses fewer game polygons")
    lamp_flashfreq: FloatProperty(
        name="Frequency", min=0.0, max=FLASHFREQ_MAX, get=_getter("flashfreq"),
        set=_lamp_setter("flashfreq"),
        description="This lamp's Flash Frequency; all its flashes follow (Mirror Sides: its "
                    "partner on the other half too)")
    lamp_flashoffs: FloatProperty(
        name="Offset", min=0.0, max=FLASHOFFS_MAX, step=5, get=_getter("flashoffs"),
        set=_lamp_setter("flashoffs"),
        description="This lamp's Flash Offset; all its flashes move with it (Mirror Sides: its "
                    "partner gets the same, half a cycle later)")
    lamp_flash_length: FloatProperty(
        name="Length", subtype='PERCENTAGE', min=100.0 * MIN_DUTY, max=100.0, precision=0,
        get=_get_flash_length, set=_lamp_setter("length"),
        description="How long this lamp's first flash is on (its other flashes scale with it)")
    lamp_color: FloatVectorProperty(
        name="Colour", subtype='COLOR', size=3, min=0.0, max=1.0,
        get=_get_color_edit, set=_lamp_look_setter('color'),
        description="This lamp's colour: its Light Color (also the colour of its radiation), "
                    "Polygon Color and a corona texture of that colour, on all its parts "
                    "(Mirror Lamps: its partner on the other half too)")
    lamp_corona: FloatProperty(
        name="Corona", min=0.0, max=CORONA_MAX, get=_getter("corona"),
        set=_lamp_look_setter('corona'),
        description="This lamp's Corona Size in game units (Mirror Lamps: its partner on "
                    "the other half too)")
    bar_corona: FloatProperty(
        name="Corona Size (All Lamps)", min=0.0, max=CORONA_MAX, get=_getter("corona"),
        set=_set_bar_corona,
        description="Corona Size of every lamp of the light bar (or of all the lights "
                    "selected together), in game units")
    edit_corona: FloatProperty(
        name="Corona Size", min=0.0, max=CORONA_MAX, get=_getter("corona"),
        set=_set_corona_edit,
        description="Corona size in game units (game files: 2 - 198)" + _D_SEL
                    + "; a lamp of a light bar takes its partner along (Mirror Lamps)")
    edit_lightcolor: FloatVectorProperty(
        name="Light Color", subtype='COLOR', size=3, min=0.0, max=1.0,
        get=_get_color_edit, set=_set_color_edit,
        description="The light's colour (game key 'color'), also the colour of its "
                    "radiation" + _D_SEL + "; a lamp of a light bar takes its partner "
                    "along (Mirror Lamps)")
    edit_polygoncolor: FloatVectorProperty(
        name="Polygon Color", subtype='COLOR', size=3, min=0.0, max=1.0,
        get=_get_polycolor_edit, set=_set_polycolor_edit,
        description="Colour of the light polygons (game key 'litpolycolor')" + _D_SEL
                    + "; a lamp of a light bar takes its partner along (Mirror Lamps)")
    edit_look_color: FloatVectorProperty(
        name="Colour (All)", subtype='COLOR', size=3, min=0.0, max=1.0,
        get=_get_color_edit, set=_set_look_color_edit,
        description="One colour for everything: Light Color (corona tint and radiation), "
                    "Polygon Color and a corona texture of that colour" + _D_SEL
                    + ". Set them one by one below for different colours")
    edit_showcorona: BoolProperty(
        name="Show Corona", get=_getter("showcorona"), set=_plain_setter("showcorona"),
        description="Show the corona" + _D_SEL)
    edit_showpoly: BoolProperty(
        name="Show Polygon", get=_getter("showpoly"), set=_plain_setter("showpoly"),
        description="Show the light polygons" + _D_SEL)
    edit_radiate: BoolProperty(
        name="Radiation", get=_getter("radiate"), set=_plain_setter("radiate"),
        description="The light lights up its radiation area" + _D_SEL)
    edit_lighttype: EnumProperty(
        name="Light Type", items=LIGHT_TYPE_ITEMS, get=_TYPE_EDIT[0], set=_TYPE_EDIT[1],
        description="Game value 'lighttype': what kind of light this is in Emergency 4"
                    + _D_SEL)
    edit_lightvis: EnumProperty(
        name="Light Visibility", items=LIGHT_VIS_ITEMS, get=_VIS_EDIT[0], set=_VIS_EDIT[1],
        description="Game value 'lightvis': when the light is shown" + _D_SEL)
    fromobj: PointerProperty(
        type=bpy.types.Object,
        name="Get From Plane",
        description="A mesh whose corners (3 - 8) become the radiation positions (Load)",
    )
    # legacy (old add-on: 1.0 moved the polygons by only 0.01 game units);
    # kept so old files load, not used any more - see poly_offset
    normaloffset: FloatProperty(name="Normal Offset (legacy)", default=1.0, min=0)
    poly_offset: FloatProperty(
        name="Polygon Offset",
        description="Push the light polygons out of the model surface, in game units "
                    "(0.25 = about 4 mm at scale 6000). Stops them flickering with or "
                    "hiding inside the model. Rounded faces are pushed out together",
        default=0.25,
        min=0.0,
        max=POLY_OFFSET_MAX,
        step=5,
        update=_redraw,
    )
    enable: BoolProperty(name="Enable Light", default=False, update=_enable_update)
    light_index: IntProperty(
        name="Order", default=0, min=0,
        description="When the light was added: lights are exported in this order (their "
                    "ids in the file). Renaming a light does not change it; the Light "
                    "Manager's 'Use as Export Order' sets it from a sorted list")
    rip_lighttype: EnumProperty(
        name="Light Type",
        description="Light type of the light Create EM4 Light makes",
        items=LIGHT_TYPE_ITEMS,
        default='2',
    )
    rip_decimateAngle: FloatProperty(
        name="Merge Face Angle",
        description="Faces meeting at less than this angle are merged into one",
        subtype='ANGLE',
        default=0.0872664625,
        max=1.5707963249999999,
        min=0,
    )


# ---------------------------------------------------------------------------
# Scene settings
# ---------------------------------------------------------------------------

AXIS_ITEMS = [
    ('X', "X", ""), ('Y', "Y", ""), ('Z', "Z", ""),
    ('-X', "-X", ""), ('-Y', "-Y", ""), ('-Z', "-Z", ""),
]


def _mod_update(self, context):
    gamedata.clear_caches()
    from . import preview
    preview.clear_texture_cache()
    _redraw()


def _limits_update(self, context):
    from . import preview
    preview.clear_poly_cache()
    _redraw()


def _axis_update(self, context):
    # forward and up must use different axes
    if self.axis_forward[-1] == self.axis_up[-1]:
        for ax in ('Z', 'Y', 'X'):
            if ax != self.axis_forward[-1]:
                self.axis_up = ax
                break
    _limits_update(self, context)


def _manager_index_update(self, context):
    from .features import manager_index_update
    manager_index_update(self, context)


class EM4CommandItem(bpy.types.PropertyGroup):
    """One command of the vehicle (name = the command's name)."""


class EM4SceneSettings(bpy.types.PropertyGroup):
    mod_folder: StringProperty(
        name="Mod Folder",
        description="Your mod's folder (the one containing Prototypes, Models, Textures). "
                    "Its prototypes and textures are used before the game's",
        subtype='DIR_PATH',
        default="",
        update=_mod_update,
    )
    model_scale: IntProperty(
        name="Model Scale",
        description="Must be the same as the scale used to import/export the v3o model "
                    "(v3o default 6000). Converts Blender units to game units",
        default=6000,
        min=100, max=100000,
        update=_limits_update,
    )
    mirror_look: BoolProperty(
        name="Mirror Lamps", default=True,
        description="Light bars: a lamp's colour and corona size go to its partner on the "
                    "other half too (the first and the last lamp, the second and the one "
                    "before the last ...)",
    )
    axis_forward: EnumProperty(
        name="Forward",
        description="Same as 'Forward' in the v3o import",
        items=AXIS_ITEMS,
        default='-Y',
        update=_axis_update,
    )
    # --- limits: keep every light polygon drawable by the game ---
    max_points: IntProperty(
        name="Max Points per Polygon",
        description="Polygons with more points are split (game files use 3 - 9)",
        default=8, min=3, max=32,
        update=_limits_update,
    )
    max_polys: IntProperty(
        name="Max Polygons per Light",
        description="A light with more polygons is split into several lights that flash "
                    "together. Only the first one has the corona and radiation; the extra ones "
                    "only carry polygons (game files mostly use 1 - 8)",
        default=8, min=1, max=64,
        update=_limits_update,
    )
    max_lights: IntProperty(
        name="Warn Above Lights",
        description="Warn when a prototype gets more lights than this (0 = never). The game has "
                    "no hard limit this low: released mods run vehicles with about 350 lights "
                    "and buildings with over 500",
        default=1024, min=0, max=100000,
    )
    flatness: FloatProperty(
        name="Flatness Tolerance",
        description="How far a polygon may bend out of its plane, as a part of its size, "
                    "before it is split (curved surfaces)",
        default=0.02, min=0.0, max=0.5, precision=3, step=0.1,
        update=_limits_update,
    )
    smooth_angle: FloatProperty(
        name="Smooth Angle",
        description="Faces meeting at less than this angle are pushed out together by Polygon "
                    "Offset and stay joined (rounded lights); sharper edges are pushed apart",
        subtype='ANGLE',
        default=math.radians(60.0), min=0.0, max=math.radians(180.0),
        update=_limits_update,
    )
    min_poly_size: FloatProperty(
        name="Min Polygon Size",
        description="Polygons smaller than this (square root of the area, game units) are "
                    "not exported - too small to see",
        default=0.1, min=0.0, max=10.0,
        update=_limits_update,
    )
    axis_up: EnumProperty(
        name="Up",
        description="Same as 'Up' in the v3o import",
        items=AXIS_ITEMS,
        default='Z',
        update=_axis_update,
    )
    # --- the prototype the lights belong to (kept from import / last export) ---
    proto_file: StringProperty(
        name="Prototype File",
        description="The prototype the lights were imported from or last exported to. "
                    "Export writes back into it and keeps everything except the lights",
        subtype='FILE_PATH',
        default="",
    )
    # --- Light Manager list ---
    manager_index: IntProperty(name="Light", default=-1, update=_manager_index_update,
                               options={'SKIP_SAVE'})
    manager_type: EnumProperty(
        name="Type", description="Show only lights of this type",
        items=[('ALL', "All Types", "Every light", 100)] + LIGHT_TYPE_ITEMS, default='ALL')
    manager_sort: EnumProperty(
        name="Sort", default='ADDED', items=[
            ('ADDED', "Order Added", "In the order the lights were added - the export order "
                                     "(renaming does not change it)", 'SORTTIME', 0),
            ('COLOR', "Colour", "By colour (Red, White, Yellow, Blue, Green, Amber, Purple), "
                                "then name. The corona texture's colour counts, else the "
                                "Light Color", 'COLOR', 1),
            ('NAME', "Name", "By name", 'SORTALPHA', 2),
            ('TYPE', "Type", "By light type", 'LIGHT', 3),
            ('FREQ', "Timing", "By Flash Frequency, then Flash Offset", 'TIME', 4),
            ('BAR', "Light Bar", "By light bar and the lamp's place in it (left / front end "
                                 "first), then mirror pairs, then the rest", 'LIGHT_AREA', 5),
            ('SIDE', "Position", "Left side front to back, the middle, then the right side",
             'ORIENTATION_GLOBAL', 6)])
    manager_color: EnumProperty(
        name="Colour", description="Show only lights of this colour",
        default='ALL', items=[
            ('ALL', "All Colours", "Every colour", 'COLOR', 0),
            ('RED', "Red", "", 'SEQUENCE_COLOR_01', 1),
            ('WHITE', "White", "", 'SNAP_FACE', 2),
            ('YELLOW', "Yellow", "", 'SEQUENCE_COLOR_03', 3),
            ('BLUE', "Blue", "", 'SEQUENCE_COLOR_05', 4),
            ('GREEN', "Green", "", 'SEQUENCE_COLOR_04', 5),
            ('AMBER', "Amber", "", 'SEQUENCE_COLOR_02', 6),
            ('PURPLE', "Purple", "", 'SEQUENCE_COLOR_06', 7)])
    manager_group: EnumProperty(
        name="Show", description="Show only these lights", default='ALL', items=[
            ('ALL', "All Lights", "Every light", 'LIGHT', 0),
            ('SELECTED', "Selected", "The selected lights", 'RESTRICT_SELECT_OFF', 1),
            ('BAR', "In a Light Bar", "Lamps of a light bar or traffic advisor", 'LIGHT_AREA', 2),
            ('LOOSE', "Not in a Bar", "Lights that are not lamps of a light bar", 'DOT', 3),
            ('PAIRED', "Mirror Pairs", "Linked mirror pairs (Clone and Mirror, Link Pair)",
             'MOD_MIRROR', 4),
            ('FLASHING', "Flashing", "Lights that flash", 'TIME', 5),
            ('STEADY', "Steady", "Lights that burn steady", 'LIGHT_SUN', 6),
            ('NO_SOURCE', "No Made From", "Polygon lights that do not know the model they "
                                          "were made from (Recalculate finds it)", 'QUESTION', 7),
            ('HIDDEN', "Hidden", "Lights hidden in the viewport - they are NOT exported",
             'HIDE_ON', 8)])
    manager_timeline: BoolProperty(
        name="Timeline", default=False,
        description="Show one flash cycle of each light as a row of blocks (all on the same "
                    "time scale) instead of its frequency and offset")
    manager_rename: StringProperty(
        name="Names", default="{type} {side} {n:02}",
        description="Batch Rename pattern: {type} light type, {side} L / R / C, {n} number "
                    "front to back on that side, {colour}, {bar} bar number, {name} old name")
    manager_problems: BoolProperty(
        name="Problems Only", default=False,
        description="Show only lights with a problem (corona size 0, invisible, double "
                    "radiation, bad radiation area or Multi-Flash, broken mirror pair)")
    vehicle_commands: CollectionProperty(type=EM4CommandItem)
    commands_index: IntProperty(name="Command", default=-1)
    commands_edited: BoolProperty(
        name="Commands Edited", default=False,
        description="The vehicle's commands were changed here: export writes this list")
    proto_edits: StringProperty(
        name="Prototype Settings Changed",
        description="The prototype settings changed here (export writes only these)",
        default="",
        options={'HIDDEN'},
    )
    proto_data: StringProperty(
        name="Kept Prototype",
        description="Copy of the whole prototype (settings, commands, children, physics, "
                    "...) saved in this .blend",
        default="",
        options={'HIDDEN'},
    )


# ---------------------------------------------------------------------------
# Add-on preferences
# ---------------------------------------------------------------------------

def _prefs_update(self, context):
    gamedata.clear_caches()
    from . import preview
    preview.clear_texture_cache()
    _redraw()


class EM4Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    game_folder: StringProperty(
        name="Emergency 4 Folder",
        description="Game install folder (the one containing 'Data' and 'Mods')",
        subtype='DIR_PATH',
        default="",
        update=_prefs_update,
    )
    default_mod_folder: StringProperty(
        name="Default Mod Folder",
        description="Mod folder used when a scene has none set",
        subtype='DIR_PATH',
        default="",
        update=_prefs_update,
    )
    ui_compact: BoolProperty(
        name="Compact Panels",
        description="Hide the settings used less often in the light panel (copy / paste rows, "
                    "options, per-part edits, radiation corner fields). Every part of the "
                    "panel also folds away on its own")

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "ui_compact")
        row = layout.row(align=True)
        row.prop(self, "game_folder")
        row.operator("em4.detect_game_folder", text="", icon='VIEWZOOM')
        row = layout.row(align=True)
        row.prop(self, "default_mod_folder")
        row.operator("em4.pick_mod", text="", icon='DOWNARROW_HLT').target = 'PREFS'
        if self.game_folder and not gamedata.game_folder():
            alert_label(layout, "Folder not found")
        elif not self.game_folder and gamedata.game_folder():
            layout.label(text="Found automatically: " + gamedata.game_folder(), icon='CHECKMARK')


classes = (
    EM4FlashItem,
    light_settings,
    EM4CommandItem,
    EM4SceneSettings,
    EM4Preferences,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Object.light_settings = PointerProperty(type=light_settings)
    bpy.types.Scene.em4_lights = PointerProperty(type=EM4SceneSettings)


def unregister():
    del bpy.types.Scene.em4_lights
    del bpy.types.Object.light_settings
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
