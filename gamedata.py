# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Game / mod folders, texture lists, .tga loading and the coordinate mapping
# between Blender and Emergency 4.

import os
import re
import struct

import bpy
from mathutils import Vector
from bpy_extras.io_utils import axis_conversion

ADDON_ID = __package__

CORONA = 'CORONA'
LIGHTMAP = 'LIGHTMAP'

_SUBDIR = {
    CORONA: ("Textures", "Coronas"),
    LIGHTMAP: ("Textures", "Lightmaps"),
}

TEXTURE_EXTS = (".tga", ".dds", ".png", ".jpg", ".bmp")


# ---------------------------------------------------------------------------
# Folders
# ---------------------------------------------------------------------------

def prefs():
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None


def _abs(path):
    if not path:
        return ""
    return os.path.normpath(bpy.path.abspath(path))


_auto_game = {}      # "folder": the install detect_game_folder found (once a session)


def auto_game_folder():
    """The Emergency 4 install found on this computer (Steam, GOG, Program
    Files), looked up once a session; '' when none."""
    if "folder" not in _auto_game:
        try:
            _auto_game["folder"] = detect_game_folder()
        except Exception:       # registry or a library file unreadable: not found
            _auto_game["folder"] = ""
    return _auto_game["folder"]


def game_folder():
    """Game install folder (contains 'Data'), or ''. With no folder set in
    the preferences the install found on this computer is used, so the tool
    works straight away (also after the 1.1 rename, which starts with empty
    preferences). A folder that is set but missing gives '' (no guessing)."""
    p = prefs()
    if p is None:
        return ""
    folder = _abs(p.game_folder) if p.game_folder else auto_game_folder()
    return folder if folder and os.path.isdir(folder) else ""


def mod_of_prototype(path):
    """The folder holding the Prototypes folder a prototype file is in
    (<game>/Mods/<mod> or <game>/Data), or '' for a file outside one."""
    if not path:
        return ""
    d = os.path.dirname(_abs(path))
    while os.path.basename(d).lower() != "prototypes":
        parent = os.path.dirname(d)
        if parent == d:
            return ""
        d = parent
    return os.path.dirname(d)


def prototype_mod_folder(scene=None):
    """The mod the scene's kept prototype is in, or '' (none kept, a game
    prototype, a file outside a Prototypes folder). 2.9: a prototype's
    children and models are found in its own mod with no Mod folder set
    (before, only the game's Data was searched then, so a mod's own
    wheels, children and superstructures were 'not found')."""
    if scene is None:
        scene = bpy.context.scene
    s = getattr(scene, "em4_lights", None) if scene else None
    root = mod_of_prototype(s.proto_file) if s is not None and s.proto_file else ""
    if not root or not os.path.isdir(root):
        return ""
    game = game_folder()
    if game and os.path.normcase(root) == os.path.normcase(os.path.join(game, "Data")):
        return ""                   # the game's own prototype: Data is searched anyway
    return root


def mod_folder(scene=None):
    """Active mod folder (contains 'Prototypes', 'Models', ...), or '': the
    scene's Mod folder (set but missing: '' - no guessing), else the mod
    the kept prototype is in (2.9), else the preferences' default mod."""
    if scene is None:
        scene = bpy.context.scene
    s = getattr(scene, "em4_lights", None) if scene else None
    if s is not None and s.mod_folder:
        folder = _abs(s.mod_folder)
        return folder if os.path.isdir(folder) else ""
    folder = prototype_mod_folder(scene)
    if folder:
        return folder
    p = prefs()
    folder = _abs(p.default_mod_folder) if p else ""
    return folder if folder and os.path.isdir(folder) else ""


def find_dir_ci(base, *parts):
    """Join path parts, matching each part case-insensitively."""
    cur = base
    for part in parts:
        if not cur or not os.path.isdir(cur):
            return ""
        direct = os.path.join(cur, part)
        if os.path.isdir(direct):
            cur = direct
            continue
        low = part.lower()
        try:
            match = next((e for e in os.listdir(cur) if e.lower() == low
                          and os.path.isdir(os.path.join(cur, e))), None)
        except OSError:
            match = None
        if match is None:
            return ""
        cur = os.path.join(cur, match)
    return cur


def texture_dirs(kind, scene=None):
    """Folders searched for a texture kind, mod first (mods override the game)."""
    dirs = []
    mod = mod_folder(scene)
    if mod:
        d = find_dir_ci(mod, *_SUBDIR[kind])
        if d:
            dirs.append(d)
    game = game_folder()
    if game:
        d = find_dir_ci(game, "Data", *_SUBDIR[kind])
        if d:
            dirs.append(d)
    return dirs


def prototype_dirs(scene=None):
    dirs = []
    mod = mod_folder(scene)
    if mod:
        d = find_dir_ci(mod, "Prototypes")
        if d:
            dirs.append(d)
    game = game_folder()
    if game:
        d = find_dir_ci(game, "Data", "Prototypes")
        if d:
            dirs.append(d)
    return dirs


def list_mods():
    game = game_folder()
    mods = find_dir_ci(game, "Mods") if game else ""
    if not mods:
        return []
    try:
        return sorted((e for e in os.listdir(mods) if os.path.isdir(os.path.join(mods, e))),
                      key=str.lower)
    except OSError:
        return []


def mods_root():
    game = game_folder()
    return find_dir_ci(game, "Mods") if game else ""


# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

_list_cache = {}


def _dir_stamp(d):
    try:
        return os.stat(d).st_mtime_ns
    except OSError:
        return 0


def list_textures(kind, scene=None):
    """[(name, source)] of the textures of one kind; source is 'mod' or 'game'."""
    dirs = texture_dirs(kind, scene)
    key = (kind, tuple((d, _dir_stamp(d)) for d in dirs))
    cached = _list_cache.get(kind)
    if cached and cached[0] == key:
        return cached[1]
    seen = {}
    for i, d in enumerate(dirs):
        source = 'mod' if (i == 0 and mod_folder(scene) and d.startswith(mod_folder(scene))) else 'game'
        try:
            entries = os.listdir(d)
        except OSError:
            continue
        for e in entries:
            if e.lower().endswith(TEXTURE_EXTS) and os.path.isfile(os.path.join(d, e)):
                seen.setdefault(e.lower(), (e, source))
    items = sorted(seen.values(), key=lambda it: it[0].lower())
    _list_cache[kind] = (key, items)
    return items


def find_texture(kind, name, scene=None):
    """Full path of a texture (mod overrides game), or ''."""
    if not name:
        return ""
    low = name.lower()
    for d in texture_dirs(kind, scene):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
        try:
            for e in os.listdir(d):
                if e.lower() == low:
                    return os.path.join(d, e)
        except OSError:
            pass
    return ""


def find_game_texture(name):
    """Full path of a file in the game's own Data/Textures folder, or ''.
    For textures the game's shader.vsf names without 'mod:' (the lightmaps
    and coronas, which a mod can replace, are loaded with 'mod:/'), such as
    litpolygon_glow.tga."""
    game = game_folder()
    d = find_dir_ci(game, "Data", "Textures") if game else ""
    if not d or not name:
        return ""
    p = os.path.join(d, name)
    if os.path.isfile(p):
        return p
    low = name.lower()
    try:
        for e in os.listdir(d):
            if e.lower() == low and os.path.isfile(os.path.join(d, e)):
                return os.path.join(d, e)
    except OSError:
        pass
    return ""


def v3o_scale_problem(scale):
    """Why the v3o importer cannot load a model at this Model Scale, or ''.
    Its 'Scale by 1/' has its own range and Blender would quietly clamp a
    value outside it, so model and lights would no longer match. The range
    is read from the importer itself (nothing is assumed about its version)."""
    try:
        prop = bpy.ops.import_scene.v3o.get_rna_type().properties["inverse_scale"]
        lo, hi = prop.hard_min, prop.hard_max
    except Exception:           # importer missing or different: nothing to compare
        return ""
    if lo <= scale <= hi:
        return ""
    return ("Model Scale %d is outside the v3o importer's range (%d - %d), so the model "
            "would not match the lights - model not imported" % (scale, lo, hi))


def clear_caches():
    _list_cache.clear()
    _auto_game.clear()


def read_tga(path):
    """Decode a .tga -> (width, height, rows) with rows bottom-to-top and
    pixels as (r, g, b, a) 0..255. Supports the types the game uses:
    uncompressed and RLE true-colour/greyscale, 8/16/24/32 bit."""
    with open(path, "rb") as f:
        b = f.read()
    if len(b) < 18:
        raise ValueError("not a TGA file")
    id_len, cmap_type, img_type = b[0], b[1], b[2]
    cmap_len = struct.unpack_from("<H", b, 5)[0]
    cmap_bits = b[7]
    w, h = struct.unpack_from("<HH", b, 12)
    bpp, desc = b[16], b[17]
    if img_type not in (2, 3, 10, 11) or w == 0 or h == 0 or w > 4096 or h > 4096:
        raise ValueError("unsupported TGA (type %d, %dx%d)" % (img_type, w, h))
    if bpp not in (8, 16, 24, 32):
        raise ValueError("unsupported TGA bit depth %d" % bpp)
    off = 18 + id_len + (cmap_len * ((cmap_bits + 7) // 8) if cmap_type else 0)
    bp = bpp // 8
    n = w * h
    if img_type in (2, 3):
        raw = b[off:off + n * bp]
        if len(raw) < n * bp:
            raise ValueError("TGA data is truncated")
    else:
        out = bytearray()
        i = off
        need = n * bp
        while len(out) < need:
            if i >= len(b):
                raise ValueError("TGA data is truncated")
            c = b[i]
            i += 1
            cnt = (c & 0x7F) + 1
            if c & 0x80:
                out += b[i:i + bp] * cnt
                i += bp
            else:
                out += b[i:i + bp * cnt]
                i += bp * cnt
        raw = bytes(out[:need])

    px = []
    if bp == 4:
        for i in range(0, n * 4, 4):
            px.append((raw[i + 2], raw[i + 1], raw[i], raw[i + 3]))
    elif bp == 3:
        for i in range(0, n * 3, 3):
            px.append((raw[i + 2], raw[i + 1], raw[i], 255))
    elif bp == 2 and img_type in (3, 11):      # 16 bit greyscale: grey + alpha
        for i in range(0, n * 2, 2):
            v = raw[i]
            px.append((v, v, v, raw[i + 1]))
    elif bp == 2:
        for i in range(0, n * 2, 2):
            v = raw[i] | (raw[i + 1] << 8)
            r = ((v >> 10) & 31) * 255 // 31
            g = ((v >> 5) & 31) * 255 // 31
            bl = (v & 31) * 255 // 31
            px.append((r, g, bl, 255 if (v & 0x8000 or not desc & 0x0F) else 0))
    else:  # 8 bit greyscale: use it as intensity and alpha
        for v in raw:
            px.append((v, v, v, v))

    rows = [px[r * w:(r + 1) * w] for r in range(h)]
    if desc & 0x20:       # stored top-to-bottom -> make bottom-to-top
        rows.reverse()
    if desc & 0x10:       # stored right-to-left
        rows = [list(reversed(r)) for r in rows]
    return w, h, rows


# ---------------------------------------------------------------------------
# Prototype path stored inside an .e4p
# ---------------------------------------------------------------------------

# where a prototype saved outside any Prototypes folder says it lives
DEFAULT_PROTOTYPE_DIR = "mod:Prototypes/Vehicles/"


def prototype_path_for(filepath):
    """'mod:Prototypes/...' for a file inside a mod's (or the game's)
    Prototypes folder, else None."""
    parts = re.split(r"[\\/]+", os.path.normpath(os.path.abspath(filepath)))
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].lower() == "prototypes":
            return "mod:" + "/".join(["Prototypes"] + parts[i + 1:])
    return None


def model_path_for(filepath):
    """'mod:Models/...' for a file inside a mod's (or the game's) Models
    folder, else None - what a prototype's ModelName holds."""
    parts = re.split(r"[\\/]+", os.path.normpath(os.path.abspath(filepath)))
    for i in range(len(parts) - 2, -1, -1):
        if parts[i].lower() == "models":
            return "mod:" + "/".join(["Models"] + parts[i + 1:])
    return None


def default_prototype_path(filepath):
    path = prototype_path_for(filepath)
    if path:
        return path
    name = os.path.splitext(os.path.basename(filepath))[0]
    return DEFAULT_PROTOTYPE_DIR + name + ".e4p"


# ---------------------------------------------------------------------------
# Steam auto-detect
# ---------------------------------------------------------------------------

GAME_DIR_NAMES = ("EMERGENCY 4 Deluxe", "Emergency 4 Deluxe", "Emergency 4", "EMERGENCY 4")


def _steam_libraries():
    roots = []
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env)
        if base:
            roots.append(os.path.join(base, "Steam"))
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for name in ("SteamPath", "InstallPath"):
                        try:
                            roots.append(os.path.normpath(winreg.QueryValueEx(k, name)[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    libs = []
    for root in roots:
        if root not in libs:
            libs.append(root)
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, encoding="utf-8", errors="replace") as f:
                for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                    p = os.path.normpath(m.group(1).replace("\\\\", "\\"))
                    if p not in libs:
                        libs.append(p)
        except OSError:
            pass
    return libs


def detect_game_folder():
    candidates = []
    for lib in _steam_libraries():
        for name in GAME_DIR_NAMES:
            candidates.append(os.path.join(lib, "steamapps", "common", name))
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env)
        if base:
            for name in GAME_DIR_NAMES:
                candidates.append(os.path.join(base, name))
            candidates.append(os.path.join(base, "GOG Galaxy", "Games", "Emergency 4 Deluxe"))
    for c in candidates:
        if os.path.isdir(os.path.join(c, "Data", "Prototypes")) or os.path.isdir(os.path.join(c, "Data")):
            return c
    return ""


# ---------------------------------------------------------------------------
# Coordinates
# ---------------------------------------------------------------------------
#
# The v3o importer turns a model vertex (gx, gy, gz) into the local position
# (-gy, gx, gz) / scale and gives the object the axis conversion matrix A
# (default: 180 degrees around Z). Light coordinates in an .e4p are the model
# coordinates / 100 (checked against thousands of game and mod vehicles), so
#     e4p = (L.y, -L.x, L.z) * scale / 100   with   L = A^-1 @ world
# Using the same scale and axes as the v3o import puts lights exactly on the
# model in game.

class GameSpace:
    def __init__(self, scale=6000, axis_forward='-Y', axis_up='Z'):
        self.scale = float(scale)
        self.k = self.scale / 100.0          # game units per Blender unit
        self.A = axis_conversion(to_forward=axis_forward, to_up=axis_up).to_3x3()
        self.A_inv = self.A.transposed()     # rotation matrix: inverse = transpose

    @classmethod
    def from_scene(cls, scene):
        s = getattr(scene, "em4_lights", None)
        if s is None:
            return cls()
        return cls(s.model_scale, s.axis_forward, s.axis_up)

    def to_game(self, world):
        L = self.A_inv @ Vector(world)
        k = self.k
        return Vector((L.y * k, -L.x * k, L.z * k))

    def dir_to_game(self, world_dir):
        L = self.A_inv @ Vector(world_dir)
        return Vector((L.y, -L.x, L.z))

    def to_blender(self, game):
        k = self.k
        L = Vector((-game[1] / k, game[0] / k, game[2] / k))
        return self.A @ L

    def length_to_blender(self, game_length):
        return game_length / self.k

    def length_to_game(self, blender_length):
        return blender_length * self.k
