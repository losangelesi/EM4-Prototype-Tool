# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Reader / writer for the binary Emergency 4 prototype format (.e4p).
#
# Layout (all little endian):
#   file   = string(path) uint32(root_count) node*
#   node   = uint32(1) string(name) uint32(child_count) node*
#            uint32(attr_count) attr*
#   attr   = string(name) uint32(type) value
#            type 1 = uint32, type 2 = float32, type 4 = string
#   string = uint32(utf16_unit_count) utf-16-le data
#
# Reading and writing again gives a byte-identical file, so an existing
# prototype can be edited (e.g. its lights replaced) without touching the rest.

import struct

TYPE_INT = 1
TYPE_FLOAT = 2
TYPE_STRING = 4

_U32 = struct.Struct("<I")
_F32 = struct.Struct("<f")
_F32_MAX = 3.4028234663852886e38


class E4PError(Exception):
    pass


class Node:
    __slots__ = ("name", "children", "attrs", "tag")

    def __init__(self, name, children=None, attrs=None, tag=1):
        self.name = name
        self.children = children if children is not None else []
        # ordered list of [key, type, value]
        self.attrs = attrs if attrs is not None else []
        self.tag = tag

    # -- attributes -------------------------------------------------------
    def get(self, key, default=None):
        for k, _t, v in self.attrs:
            if k == key:
                return v
        return default

    def set(self, key, typ, value):
        for a in self.attrs:
            if a[0] == key:
                a[1] = typ
                a[2] = value
                return
        self.attrs.append([key, typ, value])

    def set_int(self, key, value):
        self.set(key, TYPE_INT, int(value) & 0xFFFFFFFF)

    def set_float(self, key, value):
        self.set(key, TYPE_FLOAT, float(value))

    def set_str(self, key, value):
        self.set(key, TYPE_STRING, str(value))

    # -- children ---------------------------------------------------------
    def child(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def find_all(self, name):
        if self.name == name:
            yield self
        for c in self.children:
            yield from c.find_all(name)

    def __repr__(self):
        return "Node(%r, %d children, %d attrs)" % (self.name, len(self.children), len(self.attrs))


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

class _Reader:
    __slots__ = ("b", "i")

    def __init__(self, data):
        self.b = data
        self.i = 0

    def u32(self):
        if self.i + 4 > len(self.b):
            raise E4PError("unexpected end of file")
        v = _U32.unpack_from(self.b, self.i)[0]
        self.i += 4
        return v

    def f32(self):
        if self.i + 4 > len(self.b):
            raise E4PError("unexpected end of file")
        v = _F32.unpack_from(self.b, self.i)[0]
        self.i += 4
        return v

    def string(self):
        n = self.u32()
        end = self.i + 2 * n
        if end > len(self.b):
            raise E4PError("string runs past the end of the file")
        v = self.b[self.i:end].decode("utf-16-le", errors="surrogatepass")
        self.i = end
        return v

    def node(self, depth=0):
        if depth > 256:
            raise E4PError("nesting too deep")
        tag = self.u32()
        name = self.string()
        n = self.u32()
        if n > 1000000:
            raise E4PError("bad child count")
        children = [self.node(depth + 1) for _ in range(n)]
        na = self.u32()
        if na > 100000:
            raise E4PError("bad attribute count")
        attrs = []
        for _ in range(na):
            key = self.string()
            typ = self.u32()
            if typ == TYPE_INT:
                val = self.u32()
            elif typ == TYPE_FLOAT:
                val = self.f32()
            elif typ == TYPE_STRING:
                val = self.string()
            else:
                raise E4PError("unknown attribute type %d (%r)" % (typ, key))
            attrs.append([key, typ, val])
        return Node(name, children, attrs, tag)


def is_binary_e4p(data):
    """False for the XML/UTF-16 text variant some game files use."""
    if len(data) < 8:
        return False
    # The file starts with the length of the path string. A text file
    # (UTF-16 BOM or "<?xml") gives a huge number there, so this check
    # tells the two apart without guessing from the first character.
    n = _U32.unpack_from(data, 0)[0]
    return 0 < n < 4096 and 4 + 2 * n + 4 <= len(data)


def loads(data):
    """Parse bytes -> (path, [root nodes])."""
    if not is_binary_e4p(data):
        raise E4PError("not a binary .e4p prototype (XML/text prototypes are not supported)")
    r = _Reader(data)
    path = r.string()
    count = r.u32()
    if count > 1000:
        raise E4PError("bad root count")
    roots = [r.node() for _ in range(count)]
    if r.i != len(data):
        raise E4PError("%d unexpected bytes at the end of the file" % (len(data) - r.i))
    return path, roots


def load(filepath):
    with open(filepath, "rb") as f:
        return loads(f.read())


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _w_string(out, s):
    data = s.encode("utf-16-le", errors="surrogatepass")
    out.append(_U32.pack(len(data) // 2))
    out.append(data)


def _w_node(out, node):
    out.append(_U32.pack(node.tag))
    _w_string(out, node.name)
    out.append(_U32.pack(len(node.children)))
    for c in node.children:
        _w_node(out, c)
    out.append(_U32.pack(len(node.attrs)))
    for key, typ, val in node.attrs:
        _w_string(out, key)
        out.append(_U32.pack(typ))
        if typ == TYPE_INT:
            out.append(_U32.pack(int(val) & 0xFFFFFFFF))
        elif typ == TYPE_FLOAT:
            v = float(val)
            if v == v and abs(v) > _F32_MAX:      # past float32: packing would fail
                v = _F32_MAX if v > 0 else -_F32_MAX
            out.append(_F32.pack(v))
        elif typ == TYPE_STRING:
            _w_string(out, str(val))
        else:
            raise E4PError("cannot write attribute type %r" % (typ,))


def dumps(path, roots):
    out = []
    _w_string(out, path)
    out.append(_U32.pack(len(roots)))
    for n in roots:
        _w_node(out, n)
    return b"".join(out)


def save(filepath, path, roots):
    data = dumps(path, roots)
    with open(filepath, "wb") as f:
        f.write(data)


# ---------------------------------------------------------------------------
# XML (same layout as the game editor's XML export, for checking by eye)
# ---------------------------------------------------------------------------

def _xml_escape(s):
    return (s.replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def _xml_value(typ, val):
    if typ == TYPE_INT:
        v = int(val)
        if v >= 0x80000000:
            v -= 0x100000000
        return "int", str(v)
    if typ == TYPE_FLOAT:
        return "float", repr(round(float(val), 6))
    return "str", _xml_escape(str(val))


def _xml_node(lines, node, indent):
    attrs = "".join(' %s:%s="%s"' % (_xml_value(t, v)[0], k, _xml_value(t, v)[1])
                    for k, t, v in node.attrs)
    pad = "  " * indent
    if node.children:
        lines.append('%s<%s%s>' % (pad, node.name, attrs))
        for c in node.children:
            _xml_node(lines, c, indent + 1)
        lines.append('%s</%s>' % (pad, node.name))
    else:
        lines.append('%s<%s%s/>' % (pad, node.name, attrs))


def to_xml(path, roots):
    lines = ['<?xml version="1.0"?>',
             '<BinaryPrototype path="%s" generator="EM4 Prototype Tool">' % _xml_escape(path)]
    for n in roots:
        _xml_node(lines, n, 1)
    lines.append("</BinaryPrototype>")
    return "\n".join(lines) + "\n"
