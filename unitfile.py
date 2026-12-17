# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# The unit file (Units/.../unit.xml) of the prototype: what the game uses for
# a squad unit's crew seats, patient / prisoner places, speed, price, default
# crew and buyable equipment (EM4 Deluxe). The prototype's own NumPassengers /
# NumTransports are not used for squad vehicles.
#
# Changes are stored with the prototype settings (keys "unit.*") and written
# into every <missions> block (campaign and free play) of the mod's unit.xml,
# text-level, so formatting, comments and other tags stay as they are.

import os
import re

import bpy
from bpy.props import IntProperty, PointerProperty, StringProperty

from . import gamedata

SCALARS = [
    ("space", "Crew Seats", "Seats for the crew (<space>). The game shows this many crew "
              "places when you buy / equip the unit"),
    ("loadspace", "Transport Places", "Patients / prisoners / persons it can carry "
                  "(<loadspace>)"),
    ("speed", "Speed", "Top speed (<speed>; stock: RTW 100, NEF 120, helicopters 160)"),
    ("price", "Price", "Price to buy it (<price>)"),
]
_ORDER = ["prototype", "prototypes", "price", "speed", "space", "loadspace", "count",
          "hidden", "sendmode"]
_MISS = re.compile(r'<missions\b[^>]*(?<!/)>.*?</missions>', re.S)   # not <missions />
_ENCODINGS = {"utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff", "utf-8-sig": b"\xef\xbb\xbf",
              "utf-8": b"", "latin-1": b""}
_PERS = re.compile(r'<personnel\s*/>|<personnel\s*>(.*?)</personnel>', re.S)
_EQUIP = re.compile(r'<equipment\s*/>|<equipment\s*>(.*?)</equipment>', re.S)
_UNIT = re.compile(r'<unit\s+id\s*=\s*"([^"]*)"\s*(?:/>|>(.*?)</unit>)', re.S)


def _read(path):
    """(text, encoding). The encoding is kept for writing back, so the bytes
    that are not changed stay as they were (a file that is not UTF-8, e.g.
    with German comments in ANSI, is read as Latin-1, which keeps every byte)."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:2] == b"\xff\xfe":
        return b[2:].decode("utf-16-le", errors="surrogatepass"), "utf-16-le"
    if b[:2] == b"\xfe\xff":
        return b[2:].decode("utf-16-be", errors="surrogatepass"), "utf-16-be"
    if b[:3] == b"\xef\xbb\xbf":
        try:
            return b[3:].decode("utf-8"), "utf-8-sig"
        except UnicodeDecodeError:
            return b[3:].decode("latin-1"), "latin-1"
    try:
        return b.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return b.decode("latin-1"), "latin-1"


def _write(path, text, enc):
    bom = _ENCODINGS.get(enc, b"")
    codec = "utf-8" if enc == "utf-8-sig" else enc
    data = bom + text.encode(codec, errors="xmlcharrefreplace" if codec == "latin-1" else "surrogatepass")
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _norm(p):
    p = p.replace("\\", "/").strip().lower()
    return p[4:].lstrip("/") if p.startswith("mod:") else p.lstrip("/")


# ---------------------------------------------------------------------------
# Finding the unit file
# ---------------------------------------------------------------------------

_find_cache = {}
_read_cache = {}
_ids_cache = {}


def clear_caches():
    _find_cache.clear()
    _read_cache.clear()
    _ids_cache.clear()


def _unit_roots(scene=None):
    """[(folder, editable)] - the mod's Units folder first, then the game's."""
    out = []
    mod = gamedata.mod_folder(scene)
    d = gamedata.find_dir_ci(mod, "Units") if mod else ""
    if d:
        out.append((d, True))
    game = gamedata.game_folder()
    d = gamedata.find_dir_ci(game, "Data", "Units") if game else ""
    if d:
        out.append((d, False))
    return out


def _unit_files(root):
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            if f.lower() == "unit.xml":
                yield os.path.join(dp, f)


def prototype_path(scene):
    """The prototype's own path ('mod:Prototypes/...e4p') as the game knows it."""
    from . import protoattrs
    protoattrs.originals(scene)
    return protoattrs._orig_cache.get("path", "")


def find(scene):
    """(unit.xml path, editable) for the kept prototype, or ('', False)."""
    want = _norm(prototype_path(scene))
    if not want:
        return "", False
    key = (want, gamedata.mod_folder(scene), gamedata.game_folder())
    if key not in _find_cache:
        hit = ("", False)
        for root, editable in _unit_roots(scene):
            for p in _unit_files(root):
                try:
                    t, _e = _read(p)
                except OSError:
                    continue
                names = re.findall(r'<prototype\s+name\s*=\s*"([^"]*)"', t)
                if any(_norm(n) == want for n in names):
                    hit = (p, editable)
                    break
            if hit[0]:
                break
        _find_cache[key] = hit
    return _find_cache[key]


def unit_ids(kind, scene=None):
    """Ids of the Personnel / Equipment units (mod first, then the game)."""
    key = (kind, gamedata.mod_folder(scene), gamedata.game_folder())
    if key not in _ids_cache:
        ids = []
        for root, _ed in _unit_roots(scene):
            d = gamedata.find_dir_ci(root, kind)
            if not d:
                continue
            for p in _unit_files(d):
                try:
                    m = re.search(r'<unit\s+id\s*=\s*"([^"]*)"', _read(p)[0])
                except OSError:
                    m = None
                if m and m.group(1) not in ids:
                    ids.append(m.group(1))
        _ids_cache[key] = sorted(ids, key=str.lower)
    return _ids_cache[key]


# ---------------------------------------------------------------------------
# Reading / editing the text
# ---------------------------------------------------------------------------

def _scalar(block, tag):
    m = re.search(r'<%s\s+value\s*=\s*"([^"]*)"' % tag, block)
    if not m:
        return None
    try:
        return int(float(m.group(1)))
    except ValueError:
        return None


def _list(block, rx):
    m = rx.search(block)
    if not m or not m.group(1):
        return []
    return [(u.group(1), u.group(2) or "") for u in _UNIT.finditer(m.group(1))]


def parse_block(block):
    d = {tag: _scalar(block, tag) for tag, _l, _d in SCALARS}
    d["crew"] = [[i, _scalar(inner, "defaultcount") or 0] for i, inner in _list(block, _PERS)]
    d["equipment"] = [i for i, _inner in _list(block, _EQUIP)]
    return d


def parse(text):
    """Values of the free play block (else the first), and whether the
    blocks differ."""
    blocks = [m.group(0) for m in _MISS.finditer(text)]
    if not blocks:
        return None
    vals = [parse_block(b) for b in blocks]
    fp = text.find("<freeplay")
    main = 0
    if fp >= 0:
        starts = [m.start() for m in _MISS.finditer(text)]
        main = next((i for i, s in enumerate(starts) if s > fp), 0)
    out = dict(vals[main])
    out["differs"] = any(v != vals[main] for v in vals)
    out["blocks"] = len(blocks)
    return out


def read(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime_ns, st.st_size)
    if _read_cache.get("key") != key:
        try:
            text, _enc = _read(path)
        except OSError:
            return None
        _read_cache.update(key=key, vals=parse(text))
    return _read_cache["vals"]


def _nl(text):
    return "\r\n" if "\r\n" in text else "\n"


def _line_indent(block, pos):
    start = block.rfind("\n", 0, pos) + 1
    m = re.match(r'[ \t]*', block[start:])
    return m.group(0)


def _set_scalar(block, tag, value, nl):
    rx = re.compile(r'(<%s\s+value\s*=\s*")[^"]*(")' % tag)
    if rx.search(block):
        return rx.sub(lambda m: m.group(1) + str(int(value)) + m.group(2), block, count=1)
    # not there: add it after the tag that comes before it in stock files
    mine = _ORDER.index(tag)
    best = None
    for t in _ORDER[:mine]:
        for m in re.finditer(r'<%s\b' % t, block):
            end = block.find(">", m.start())
            if t == "prototypes":
                end = block.find("</prototypes>", m.start())
                end = block.find(">", end) if end >= 0 else -1
            if end >= 0 and (best is None or end > best[0]):
                best = (end + 1, _line_indent(block, m.start()))
    if best is None:
        i = block.find(">") + 1
        best = (i, _line_indent(block, 0) + "\t")
    pos, ind = best
    return block[:pos] + nl + ind + '<%s value="%d" />' % (tag, int(value)) + block[pos:]


def _set_list(block, rx, name, items, nl, crew):
    have = parse_block(block)["crew" if crew else "equipment"]
    if [list(x) if crew else x for x in items] == have:
        return block                    # nothing to change here
    m = rx.search(block)
    old = {i: inner for i, inner in (_list(block, rx) if m else [])}
    if m:
        ind = _line_indent(block, m.start())
    else:
        p = _PERS.search(block) or re.search(r'<(speed|space|loadspace|price)\b', block)
        ind = _line_indent(block, p.start()) if p else "\t\t\t"
    if not items:
        new = "<%s />" % name
    else:
        lines = ["<%s>" % name]
        for it in items:
            if crew:
                uid, n = it
                inner = old.get(uid)
                if inner is not None and re.search(r'<defaultcount\b', inner):
                    inner = re.sub(r'(<defaultcount\s+value\s*=\s*")[^"]*(")',
                                   lambda mm: mm.group(1) + str(int(n)) + mm.group(2), inner, count=1)
                    lines.append('%s\t<unit id="%s">%s</unit>' % (ind, uid, inner))
                else:
                    lines.append('%s\t<unit id="%s">' % (ind, uid))
                    lines.append('%s\t\t<defaultcount value="%d" />' % (ind, int(n)))
                    lines.append('%s\t</unit>' % ind)
            else:
                lines.append('%s\t<unit id="%s" />' % (ind, it))
        lines.append("%s</%s>" % (ind, name))
        new = nl.join(lines)
    if m:
        return block[:m.start()] + new + block[m.end():]
    # add after personnel (equipment) or before </missions>
    anchor = _PERS.search(block) if not crew else None
    pos = anchor.end() if anchor else block.rfind("</missions>")
    if anchor:
        return block[:pos] + nl + ind + new + block[pos:]
    close_ind = _line_indent(block, pos)
    return block[:pos].rstrip(" \t") + ind + new + nl + close_ind + block[pos:]


def edit_text(text, changes):
    """Apply {space/loadspace/speed/price: int, crew: [[id, n]], equipment: [id]}
    to every <missions> block."""
    nl = _nl(text)
    for m in reversed(list(_MISS.finditer(text))):
        b = m.group(0)
        for tag, _l, _d in SCALARS:
            if tag in changes:
                b = _set_scalar(b, tag, changes[tag], nl)
        if "crew" in changes:
            b = _set_list(b, _PERS, "personnel", changes["crew"], nl, True)
        if "equipment" in changes:
            b = _set_list(b, _EQUIP, "equipment", changes["equipment"], nl, False)
        text = text[:m.start()] + b + text[m.end():]
    return text


# ---------------------------------------------------------------------------
# Values and changes (kept with the prototype settings)
# ---------------------------------------------------------------------------

def _edits(scene):
    from . import protoattrs
    return protoattrs.edits(scene)


def original(scene, key):
    path, _ed = find(scene)
    vals = read(path) if path else None
    if not vals:
        return [] if key in ("crew", "equipment") else None
    return vals.get(key)


def current(scene, key):
    e = _edits(scene)
    return e["unit." + key] if "unit." + key in e else original(scene, key)


def set_value(scene, key, value):
    from . import protoattrs
    e = dict(_edits(scene))
    if key in ("crew", "equipment"):
        value = [list(x) if isinstance(x, (list, tuple)) else x for x in value]
    else:
        value = int(value)
    if value == original(scene, key):
        e.pop("unit." + key, None)
    else:
        e["unit." + key] = value
    protoattrs._set_edits(scene, e)


def changes(scene):
    return {k[5:]: v for k, v in _edits(scene).items() if k.startswith("unit.")}


def apply(scene):
    """Write the changes into the mod's unit.xml. Returns a message, or ''."""
    ch = changes(scene)
    if not ch:
        return ""
    path, editable = find(scene)
    if not path:
        return "unit file not found - seats / speed / crew not written"
    if not editable:
        return "the unit file is in the game's Data folder - copy it into the mod to change it"
    text, enc = _read(path)
    if not _MISS.search(text):
        return "the unit file has no <missions> block - seats / speed / crew not written"
    new = edit_text(text, ch)
    _read_cache.clear()
    if new == text:
        bad = []                            # already like this
    else:
        from .workbench import make_backup
        make_backup(path)
        _write(path, new, enc)
        bad = _not_written(path, ch)
    if bad:
        return "unit.xml written, but %s did not read back as set - check the file" % ", ".join(bad)
    from . import protoattrs
    e = {k: v for k, v in _edits(scene).items() if not k.startswith("unit.")}
    protoattrs._set_edits(scene, e)
    _read_cache.clear()
    return "unit.xml updated (%s)" % ", ".join(sorted(ch))


def _not_written(path, ch):
    """The changed values that the file does not have now (in any block)."""
    text, _enc = _read(path)
    blocks = [parse_block(m.group(0)) for m in _MISS.finditer(text)]
    if not blocks:
        return sorted(ch)
    bad = []
    for k, v in ch.items():
        want = [list(x) for x in v] if k == "crew" else (list(v) if k == "equipment" else int(v))
        if any(b.get(k) != want for b in blocks):
            bad.append(k)
    return sorted(bad)


def crew_total(crew):
    return sum(int(n) for _i, n in crew)


# ---------------------------------------------------------------------------
# Blender side
# ---------------------------------------------------------------------------

def _make_scalar(tag, label, desc):
    def get(self):
        v = current(self.id_data, tag)
        return int(v) if v is not None else 0

    def set_(self, v):
        set_value(self.id_data, tag, v)
    return IntProperty(name=label, description=desc, min=0, soft_max=500, get=get, set=set_)


EM4UnitSettings = type("EM4UnitSettings", (bpy.types.PropertyGroup,), {"__annotations__": {
    "u_" + tag: _make_scalar(tag, label, desc) for tag, label, desc in SCALARS}})


class EM4_OT_unit_crew(bpy.types.Operator):
    """Change how many of this crew member the unit comes with"""
    bl_idname = "em4.unit_crew"
    bl_label = "Crew"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    unit: StringProperty()
    delta: IntProperty(default=1)

    def execute(self, context):
        crew = [list(x) for x in current(context.scene, "crew")]
        for c in crew:
            if c[0] == self.unit:
                c[1] = max(0, int(c[1]) + self.delta)
                break
        else:
            if self.delta > 0:
                crew.append([self.unit, self.delta])
        crew = [c for c in crew if c[1] > 0] if self.delta < 0 else crew
        set_value(context.scene, "crew", crew)
        return {'FINISHED'}


class EM4_OT_unit_equipment(bpy.types.Operator):
    """Add or remove equipment the unit offers"""
    bl_idname = "em4.unit_equipment"
    bl_label = "Equipment"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    unit: StringProperty()
    add: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        eq = list(current(context.scene, "equipment"))
        if self.add and self.unit not in eq:
            eq.append(self.unit)
        elif not self.add and self.unit in eq:
            eq.remove(self.unit)
        set_value(context.scene, "equipment", eq)
        return {'FINISHED'}


class EM4_OT_unit_save(bpy.types.Operator):
    """Write the seat / speed / crew changes into the mod's unit.xml now (export
    does this too). The first time, the file is backed up as unit.xml.bak"""
    bl_idname = "em4.unit_save"
    bl_label = "Save Unit File"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(changes(context.scene))

    def execute(self, context):
        try:
            msg = apply(context.scene)
        except OSError as exc:
            self.report({'ERROR'}, "Could not write the unit file: %s" % exc)
            return {'CANCELLED'}
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class EM4_OT_unit_open(bpy.types.Operator):
    """Open the unit file's folder"""
    bl_idname = "em4.unit_open"
    bl_label = "Open Unit Folder"

    def execute(self, context):
        path, _ed = find(context.scene)
        if not path:
            self.report({'WARNING'}, "No unit.xml uses this prototype")
            return {'CANCELLED'}
        bpy.ops.wm.path_open(filepath=os.path.dirname(path))
        return {'FINISHED'}


class EM4_MT_unit_add_crew(bpy.types.Menu):
    bl_idname = "EM4_MT_unit_add_crew"
    bl_label = "Add Crew"

    def draw(self, context):
        have = {c[0] for c in current(context.scene, "crew")}
        ids = unit_ids("Personnel", context.scene)
        flow = self.layout.column_flow(columns=max(1, (len(ids) + 24) // 25))
        for i in ids:
            op = flow.operator("em4.unit_crew", text=i, icon='CHECKMARK' if i in have else 'NONE')
            op.unit, op.delta = i, 1
        if not ids:
            self.layout.label(text="No Units/Personnel found")


class EM4_MT_unit_add_equipment(bpy.types.Menu):
    bl_idname = "EM4_MT_unit_add_equipment"
    bl_label = "Add Equipment"

    def draw(self, context):
        have = set(current(context.scene, "equipment"))
        ids = unit_ids("Equipment", context.scene)
        for i in ids:
            op = self.layout.operator("em4.unit_equipment", text=i,
                                      icon='CHECKMARK' if i in have else 'NONE')
            op.unit, op.add = i, True
        if not ids:
            self.layout.label(text="No Units/Equipment found")


def draw(layout, context, kind='VEHICLE'):
    """Seats, Speed & Crew group of Prototype Settings."""
    scene = context.scene
    path, editable = find(scene)
    e = _edits(scene)
    n = sum(1 for k in e if k.startswith("unit."))
    h, b = layout.panel("EM4_protoset_UNITFILE", default_closed=False)
    h.label(text="Seats, Speed & Crew" + (" (%d changed)" % n if n else ""), icon='COMMUNITY')
    if not b:
        return
    if not path:
        b.label(text="No unit.xml uses this prototype", icon='INFO')
        b.label(text="(Units folder of the mod or the game)", icon='BLANK1')
        return
    vals = read(path) or {}
    row = b.row(align=True)
    rel = os.path.join(os.path.basename(os.path.dirname(path)), "unit.xml")
    row.label(text=rel, icon='FILE' if editable else 'LOCKED')
    row.operator("em4.unit_open", text="", icon='FILEBROWSER', emboss=False)
    if not editable:
        b.label(text="In the game's Data: copy it into the mod to edit", icon='INFO')
    us = scene.em4_unit
    col = b.column(align=True)
    col.use_property_split = True
    col.use_property_decorate = False
    col.enabled = editable
    for tag, label, _d in SCALARS:
        if current(scene, tag) is None and "unit." + tag not in e:
            continue
        row = col.row(align=True)
        row.prop(us, "u_" + tag, text=label)
        if "unit." + tag in e:
            row.operator("em4.proto_revert", text="", icon='LOOP_BACK', emboss=False).key = "unit." + tag
        else:
            row.label(text="", icon='BLANK1')
    if kind != 'VEHICLE':
        if n:
            b.operator("em4.unit_save", icon='FILE_TICK')
        return
    crew = current(scene, "crew")
    seats = current(scene, "space")
    box = b.column(align=True)
    box.enabled = editable
    row = box.row()
    row.label(text="Crew (%d)" % crew_total(crew))
    if "unit.crew" in e:
        row.operator("em4.proto_revert", text="", icon='LOOP_BACK', emboss=False).key = "unit.crew"
    for uid, cnt in crew:
        r = box.row(align=True)
        r.label(text=uid, icon='USER')
        op = r.operator("em4.unit_crew", text="", icon='REMOVE')
        op.unit, op.delta = uid, -1
        r.label(text=str(cnt))
        op = r.operator("em4.unit_crew", text="", icon='ADD')
        op.unit, op.delta = uid, 1
    box.menu("EM4_MT_unit_add_crew", icon='ADD')
    if seats is not None and crew_total(crew) > seats:
        r = box.row()
        r.alert = True
        r.label(text="Crew %d > %d seats" % (crew_total(crew), seats), icon='ERROR')
    eq = current(scene, "equipment")
    box = b.column(align=True)
    box.enabled = editable
    row = box.row()
    row.label(text="Equipment (%d)" % len(eq))
    if "unit.equipment" in e:
        row.operator("em4.proto_revert", text="", icon='LOOP_BACK', emboss=False).key = "unit.equipment"
    for uid in eq:
        r = box.row(align=True)
        r.label(text=uid, icon='TOOL_SETTINGS')
        op = r.operator("em4.unit_equipment", text="", icon='X', emboss=False)
        op.unit, op.add = uid, False
    box.menu("EM4_MT_unit_add_equipment", icon='ADD')
    if vals.get("differs"):
        b.label(text="Campaign and free play differ - both get these", icon='INFO')
    if n:
        row = b.row()
        row.operator("em4.unit_save", icon='FILE_TICK')
        b.label(text="Export writes these too", icon='BLANK1')


classes = (
    EM4UnitSettings,
    EM4_OT_unit_crew,
    EM4_OT_unit_equipment,
    EM4_OT_unit_save,
    EM4_OT_unit_open,
    EM4_MT_unit_add_crew,
    EM4_MT_unit_add_equipment,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.em4_unit = PointerProperty(type=EM4UnitSettings)


def unregister():
    del bpy.types.Scene.em4_unit
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
