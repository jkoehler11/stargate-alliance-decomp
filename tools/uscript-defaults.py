#!/usr/bin/env python3
"""Write a class's defaults property stream -- the half of a compiler's defaults job no tool here did.

`tools/defaults-emit.py` renders the *text* a compiler would consume (`defaultproperties { ... }`), and the package
writer writes function bodies and class texts. A rebuilt class also carries a **binary property stream** at the end
of its `Class` export, and nothing here has ever written one: an edited default therefore still shipped the retail
bytes. This tool is that writer, and it is measured the only way a writer can be: by reproducing streams that already
exist.

Two measurements, in the order of what they prove about the encoder:

  * **identity** -- every located block is parsed, re-encoded from the parse, and compared with the shipped bytes.
    This proves the tag encoder: the name index, the info byte (type, size class, bool bit, array bit), the struct
    name index, the size forms and the `None` terminator. It says nothing about *text*.
  * **text** -- each class's `defaultproperties` block in the source tree is parsed as text, typed against the
    class's own declared properties, encoded, and compared with the shipped stream. This is the compile: text in,
    bytes out.

    python3 tools/uscript-defaults.py DUMP/System --tree TREE -o inventory/defaults_write.csv
    python3 tools/uscript-defaults.py DUMP/System --tree TREE --write-dir STREAMS   # + a stream per class
    python3 tools/uscript-defaults.py DUMP/System --tree TREE --edit PKG.Class.Prop=Value --write-dir EDIT
    python3 tools/uscript-defaults.py DUMP/System --tree TREE --edits-file EDITS --write-dir EDIT
    python3 tools/uscript-defaults.py --check                                       # dump-free (in `make ci`)

A `--write-dir` carries `manifest.csv` (package, class, start, length, stream) beside `<Package>/<Class>.props`, and
`tools/uscript-package.py --defaults-dir` splices those streams into the class payloads and re-lays the package.

**The tag rules are measured from the shipped streams, not guessed.** `--rules` prints the histogram the encoder
follows: a `Bool` is the info byte `0x53` with its value in bit 7 and *no* payload; a variable-length value (class
5/6/7) also sets bit 6, which is why a `Str` of 85 bytes is `0x5d` and an `Array` is always `0x59`; a `Name` and an
`Object` take their size class from the width of the index they serialise as; an empty FString is the single byte
`00`; and a scalar property with an index (`Health(0)=7`) is one tag per element with the index in the info byte,
while a declared `array<T>` property is one `Array` tag with a count.
"""
import argparse
import collections
import csv
import hashlib
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402

TYPES = {0: "Invalid", 1: "Byte", 2: "Int", 3: "Bool", 4: "Float", 5: "Object", 6: "Name",
         7: "String", 8: "Class", 9: "Array", 10: "Struct", 11: "Vector", 12: "Rotator",
         13: "Str", 14: "Map", 15: "FixedArray"}
TYPE_ID = dict((v, k) for k, v in TYPES.items())
SIZES = {0: 1, 1: 2, 2: 4, 3: 12, 4: 16}

# The declared-property kind -> the tag type its value serialises as. A `Class<X>` property is written as an
# **`Object`** tag in this build -- 1,431 of the 1,434 `Object` tags and only 3 `Class` tags ship -- so
# `UClassProperty` maps to 5 and the text's `class'Package.Name'` resolves through the class's import. A
# **`UDelegateProperty`** is type 7 with a value that is not a string: two compact indices, `{class, function}`
# (`tools/delegate-defaults.py`), which `compile_text` writes by its own branch rather than through `enc_scalar`.
KIND_TYPE = {
    "UByteProperty": 1, "UIntProperty": 2, "UBoolProperty": 3, "UFloatProperty": 4,
    "UObjectProperty": 5, "UNameProperty": 6, "UStrProperty": 13, "UClassProperty": 5,
    "UStructProperty": 10, "UArrayProperty": 9, "UDelegateProperty": 7,
}
REFUSED_KINDS = {"UPointerProperty"}

# The structs the engine serialises as a packed tuple: the three `0x000795f0` skips. `Plane` is **not** one of
# them in this build -- it arrives as four tagged floats (29 bytes) -- so it is refused rather than guessed at.
STRUCT_ATOMIC = {
    "Vector": ("<3f", ("X", "Y", "Z")),
    "Rotator": ("<3i", ("Pitch", "Yaw", "Roll")),
    "Color": ("4B", ("R", "G", "B", "A")),
}
ELEMENT_PACK = {"float": ("<f", 4), "int": ("<i", 4), "byte": ("<B", 1), "bool": ("<B", 1)}

# A struct's value is a **tagged block of its own fields** (`prop-stream.struct_fields` reads it that way), so
# compiling one from text is the one place the tags are not self-describing: the block carries field names and
# tag types, but the rendered text carries only `(Min=..,Max=..)`, and the *declared* type of each field is what
# says which tag to write. `inventory/struct_members.csv` (`tools/struct-members.py`) is that declaration, the
# same artifact `uscript-emit.py` reads for struct member types.
MEMBER_PRIMITIVE = {"byte": 1, "int": 2, "bool": 3, "float": 4, "name": 6, "string": 13, "str": 13}
MEMBER_OBJECT = {"object": 5, "class": 5, "pointer": 5}
MEMBER_KIND = {"byte": "UByteProperty", "int": "UIntProperty", "bool": "UBoolProperty",
               "float": "UFloatProperty", "name": "UNameProperty", "string": "UStrProperty",
               "str": "UStrProperty", "object": "UObjectProperty", "class": "UObjectProperty",
               "pointer": "UObjectProperty"}
STRUCT_ATOMIC_CI = dict((k.lower(), k) for k in STRUCT_ATOMIC)
REV_KIND = {1: "UByteProperty", 2: "UIntProperty", 3: "UBoolProperty", 4: "UFloatProperty",
            5: "UObjectProperty", 6: "UNameProperty", 13: "UStrProperty", 9: "UArrayProperty",
            10: "UStructProperty"}
STRUCT_TABLE = {}


def struct_table(path=None):
    """`{(struct, member): declared type}` and the struct names, from `inventory/struct_members.csv`."""
    key = path or "default"
    if key in STRUCT_TABLE:
        return STRUCT_TABLE[key]
    path = path or os.path.join(ROOT, "inventory", "struct_members.csv")
    members, structs = {}, set()
    if os.path.isfile(path):
        with open(path, newline="") as fh:
            for r in csv.DictReader(fh):
                members[(r["struct"].lower(), r["member"].lower())] = r["type"]
                structs.add(r["struct"].lower())
    STRUCT_TABLE[key] = (members, structs)
    return members, structs


Loaded = {}


def load(name, filename):
    """Load a sibling tool by path (`defaults-emit`, `class-defaults` and `prop-stream` have hyphenated names)."""
    if name in Loaded:
        return Loaded[name]
    path = os.path.join(HERE, filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    Loaded[name] = mod
    return mod


# ----------------------------------------------------------------------------------------------- the codecs

def read_index(buf, off):
    """UE2 compact index: first byte carries sign, a continuation flag and the low six bits."""
    b = buf[off]
    sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = buf[off]
        off += 1
        cont = b & 0x80
        val |= (b & 0x7F) << shift
        shift += 7
    return (-val if sign else val), off


def write_index(value):
    """The inverse of `read_index`, and the reason the identity sweep exists: an off-by-one bit reads as a tag."""
    sign = 0x80 if value < 0 else 0
    val = abs(value)
    first = (val & 0x3F) | sign
    rest = val >> 6
    if rest:
        first |= 0x40
    out = bytearray([first])
    while rest:
        b = rest & 0x7F
        rest >>= 7
        if rest:
            b |= 0x80
        out.append(b)
    return bytes(out)


def read_array_index(buf, off):
    b1 = buf[off]
    off += 1
    if (b1 & 0xC0) == 0xC0:
        v = ((b1 & 0x3F) << 24) | (buf[off] << 16) | (buf[off + 1] << 8) | buf[off + 2]
        return v, off + 3
    if b1 & 0x80:
        return ((b1 & 0x7F) << 8) | buf[off], off + 1
    return b1, off


def write_array_index(value):
    if value < 0x80:
        return bytes([value])
    # The two-byte form sets bit 7 and the four-byte form sets bits 7 and 6, so the high seven bits may only
    # reach 0x3E: 0x7F00 would read back as a four-byte index (`0xC0` marker).
    if (value >> 8) < 0x3F:
        return bytes([0x80 | (value >> 8), value & 0xFF])
    return bytes([0xC0 | ((value >> 24) & 0x3F), (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF])


def size_class(size):
    """The size class a value of `size` bytes is written with: the fixed widths first, then 1/2/4-byte lengths."""
    for cls, width in SIZES.items():
        if size == width:
            return cls
    if size < 0x100:
        return 5
    if size < 0x10000:
        return 6
    return 7


def size_prefix(cls, size):
    if cls == 5:
        return bytes([size & 0xFF])
    if cls == 6:
        return struct.pack("<H", size)
    if cls == 7:
        return struct.pack("<I", size)
    return b""


def canonical_byte(type_id, size, array_index=0, force_cls=None):
    """Info byte the shipped streams use: type, size class, bit 6 for a stored length, bit 7 for an array index."""
    cls = force_cls if force_cls is not None else size_class(size)
    tb = (cls << 4) | type_id
    if cls >= 5:
        tb |= 0x40
    if array_index:
        tb |= 0x80
    return tb


def encode_tag(name_idx, type_id, value, size, struct_idx=None, array_index=0, bool_value=None,
               type_byte=None, force_cls=None):
    """One tag: `index name`, info byte, (struct name), (size prefix), (array index), value bytes."""
    out = bytearray(write_index(name_idx))
    if type_byte is None:
        type_byte = canonical_byte(type_id, size, array_index, force_cls)
    out.append(type_byte)
    if type_id == 10 and struct_idx is not None:
        out += write_index(struct_idx)
    cls = (type_byte >> 4) & 7
    out += size_prefix(cls, size)
    if (type_byte & 0x80) and type_id != 3:
        out += write_array_index(array_index)
    out += value
    return bytes(out)


def fstring_layout(text):
    """The FString form this build ships: a compact-index length (text + NUL), the bytes, then the NUL.

    Measured over the corpus's `Str` tags (`--rules` prints the layout histogram) and over the 22 prefixes
    that reach the second form: **every** tag's `size - text bytes` is 2, and the prefix is a compact index
    whose value is the text length plus one -- one byte below 64 characters, two above (`41 01` for 64), and
    the four-byte form exists for the same reason. An empty string is the single byte `00`, because its
    prefix counts a NUL it does not store.
    """
    raw = text.encode("latin-1", "replace")
    if not raw:
        return b"\x00"
    return write_index(len(raw) + 1) + raw + b"\x00"


# ----------------------------------------------------------------------------------------------- package view

class View:
    """Name / import / export lookups a text value needs to reach the index it serialises as."""

    def __init__(self, pkg):
        self.pkg = pkg
        self.names = collections.defaultdict(list)
        for i in range(len(pkg.names)):
            self.names[pkg.name(i)].append(i)
        self.imports = collections.defaultdict(list)
        self.classrefs = collections.defaultdict(list)
        outer_object = load("defaults_emit", "defaults-emit.py").outer_object
        for i, imp in enumerate(pkg.imports):
            # The text spells the object's **Outer**, which is a package for most imports and a class for a
            # subobject (`Sound'GoauldDrone.TakeHit'`); keying on `class_package` made two differently-owned
            # objects of one name the same key, so the second was unreachable. Same rule as the renderer.
            owner = outer_object(pkg, -(i + 1)) or pkg.name(imp["class_package"])
            key = (pkg.name(imp["class"]).lower(), owner.lower(), pkg.name(imp["name"]))
            self.imports[key].append(-(i + 1))
            if pkg.name(imp["class"]) == "Class":
                outer = self.outer_name(pkg, -(i + 1))
                if outer:
                    # A class reference's import is a `Class` whose *outer* is the package the class lives in;
                    # the rendered text spells that outer, not the class's own package.
                    self.classrefs[(outer.lower(), pkg.name(imp["name"]))].append(-(i + 1))
        self.exports = collections.defaultdict(list)
        for e in pkg.exports:
            self.exports[(pkg.class_name_of(e).lower(), pkg.name(e["name"]))].append(e["index"] + 1)
        # The class export being compiled: two classes can carry a subobject of the same name, so an export
        # reference without a package is resolved to the one whose outer is this class.
        self.outer = None
        # The export table a reference resolves duplicate `(class, name)` pairs against: the class export for a
        # class's own block, the **container class** for a subobject block (its siblings' Outer is the class).
        self.ref_outer = None
        # Names the change loop's writer will append to the table: a `var` the merged tree declares that the
        # shipped package carries no record for gets its name appended at stage 6 (`tools/uscript-package.py`
        # `--add ...var:NAME`). `pending_ok` is that set (lowercased) and `pending` records each index this
        # compile used, which the writer verifies against the index its own append landed on.
        self.pending = []
        self.pending_ok = set()

    def begin_class(self):
        """Start one class: reset the class's own pending-name allowance and return the package counter's
        position before it. The counter itself spans the package -- a per-class reset gave two classes' added
        properties the same next index and the writer appended them one after another."""
        self.pending_ok = set()
        return len(self.pending)

    def _pending(self, text):
        idx = len(self.pkg.names or []) + len(self.pending)
        self.names[text] = [idx]
        self.pending.append((text, idx))
        return idx, None

    @staticmethod
    def outer_name(pkg, ref):
        """The package an imported object lives in (`defaults-emit.outer_package`, by the same rule)."""
        try:
            imp = pkg.imports[-ref - 1] if ref < 0 else pkg.exports[ref - 1]
        except IndexError:
            return None
        outer = struct.unpack("<i", struct.pack("<I", imp["package"]))[0]
        if outer < 0:
            tbl, i = pkg.imports, -outer - 1
            if not 0 <= i < len(tbl) or pkg.name(tbl[i]["class"]) != "Package":
                return None
        elif outer > 0:
            tbl, i = pkg.exports, outer - 1
            if not 0 <= i < len(tbl) or pkg.class_name_of(tbl[i]) != "Package":
                return None
        else:
            return None
        return pkg.name(tbl[i]["name"])

    def name(self, text):
        hits = self.names.get(text)
        if not hits:
            if text is not None and text.lower() in self.pending_ok:
                return self._pending(text)
            return None, "no-such-name"
        return hits[0], (None if len(hits) == 1 else "name-duplicate")

    def name_any(self, text):
        """`name`, but a struct or field name the source spells in another case still finds its entry.

        The rendered text spells a struct's name and its fields the way the *declaration* does (`Range`,
        `Min`, `Max`); `struct_members.csv` is lowercase, so the lookup has to close that case difference
        without inventing a second name.
        """
        hits = self.names.get(text)
        if hits:
            return hits[0], (None if len(hits) == 1 else "name-duplicate")
        low = text.lower()
        for candidate, indexes in self.names.items():
            if candidate.lower() == low:
                return indexes[0], (None if len(indexes) == 1 else "name-duplicate")
        if text is not None and low in self.pending_ok:
            return self._pending(text)
        return None, "no-such-name"

    def ref(self, cls, package, obj):
        if cls == "None":
            return 0, None
        if package:
            hits = self.imports.get((cls.lower(), package.lower(), obj))
            if hits:
                return hits[0], (None if len(hits) == 1 else "ref-duplicate")
            if cls.lower() == "class":
                hits = self.classrefs.get((package.lower(), obj))
                if hits:
                    return hits[0], (None if len(hits) == 1 else "ref-duplicate")
            return None, "no-such-import"
        hits = self.exports.get((cls.lower(), obj))
        if hits:
            dis = self.ref_outer if self.ref_outer is not None else self.outer
            if len(hits) > 1 and dis is not None:
                for h in hits:
                    if self.pkg.exports[h - 1].get("outer") == dis:
                        return h, "ref-outer"
            return hits[0], (None if len(hits) == 1 else "ref-duplicate")
        return None, "no-such-export"


# ----------------------------------------------------------------------------------------------- text

HEAD = re.compile(r"(?m)^[ \t]*_?defaultproperties[ \t]*\r?\n[ \t]*\{")
LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\((\d+)\))?[ \t]*=(.*)$")
REF = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)'([^']*)'$")
TUPLE = re.compile(r"^\((.*)\)$", re.S)
FLAGS = re.compile(r"^(?:(?:editinlinenotify|editinline|export|localized|const|private|protected)\s+)+", re.I)


def text_blocks(text):
    """`(class lines, [(subobject name, its lines)])` from the class's last `defaultproperties` block.

    A default subobject is a direct `Begin Object ... Name=..` .. `End Object` pair in the same block the class
    lines live in (`defaults-emit.py` renders one block for each inline reference and each subobject's own
    properties). Its lines are the block the compiler consumes for that subobject's payload stream, so they are
    kept per name here while the class-level lines stay in source order.
    """
    heads = list(HEAD.finditer(text))
    if not heads:
        return None, []
    rest = text[heads[-1].end():]
    end = re.search(r"(?m)^[ \t]*\}", rest)
    body = rest[:end.start()] if end else rest
    out, subs, cur, depth = [], [], None, 0
    for raw in body.splitlines():
        line = re.sub(r"//.*$", "", raw).strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("begin object"):
            depth += 1
            if depth == 1:
                m = re.search(r"\bName=(\w+)", line)
                cur = [m.group(1) if m else None, []]
            elif cur is not None:
                # A nested Begin Object is kept in its parent's lines; it is not a sibling subobject.
                cur[1].append(line.rstrip(";").strip())
            continue
        if low.startswith("end object"):
            depth = max(0, depth - 1)
            if depth == 0 and cur is not None:
                subs.append((cur[0], cur[1]))
                cur = None
            continue
        if depth:
            if cur is not None and depth == 1:
                cur[1].append(line.rstrip(";").strip())
            continue
        out.append(line.rstrip(";").strip())
    return out, subs


def split_source(text):
    """`(base, block)`: a class source without its last `defaultproperties` block, and the block itself.

    A compile-loop `--edit` file may carry the class's `defaultproperties` block, which `uscript-package.py`
    compiles into the defaults stream and must not write into the `ScriptText` payload (the payload never
    carries one for 2,317 of 2,319 classes). The block runs from the last `defaultproperties` head through its
    closing brace line; the base is the exact prefix before that line (`block` is None when the source carries
    no block), so a file formed as the extracted class text with the block appended -- or appended after its
    own trailing blank line -- recovers the extracted text byte for byte.
    """
    heads = list(HEAD.finditer(text))
    if not heads:
        return text, None
    m = heads[-1]
    rest = text[m.end():]
    end = re.search(r"(?m)^[ \t]*\}", rest)
    if not end:
        raise ValueError("the defaultproperties block is not closed")
    block = text[m.start():m.end() + end.end()]
    return text[:m.start()], block


def block_lines(text):
    """The lines of the class's last `defaultproperties` block, comments stripped, subobject blocks dropped."""
    lines, _subs = text_blocks(text)
    return lines


def parse_block_edits(specs):
    """`{(package.lower(), class.lower()): path}` for `Package.Class=BLOCKFILE` specs."""
    out = {}
    for spec in specs or []:
        if "=" not in spec:
            raise ValueError("--block-edit wants Package.Class=BLOCKFILE")
        where, path = spec.split("=", 1)
        if "." not in where:
            raise ValueError("--block-edit wants Package.Class=BLOCKFILE")
        pkg, cls = where.split(".", 1)
        out[(pkg.lower(), cls.lower())] = path
    return out


def unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return text


class Refused(Exception):
    """A text value the writer will not guess at; the message names the rule it stopped on."""

    def __init__(self, reason, name=""):
        Exception.__init__(self, reason)
        self.reason = reason
        self.name = name


def enum_index(ctx, meta, text):
    """A byte written as an enum element name -> its value, from the enum the property's type names."""
    friendly = (meta or ("", ""))[1] or ""
    tail = friendly.split(".")[-1].strip(">")
    elems = ctx["enums"].get(tail)
    if not elems:
        elems = ctx.get("enums_ci", {}).get(tail.lower())
    if not elems:
        return None
    low = [e.lower() for e in elems]
    if text.lower() in low:
        return low.index(text.lower())
    return None


def ref_bytes(view, cls, path):
    if cls == "None":
        return write_index(0)
    if "." in path:
        package, obj = path.split(".", 1)
    else:
        package, obj = "", path
    idx, note = view.ref(cls, package, obj)
    if idx is None:
        raise Refused(note, path)
    return write_index(idx)


def enc_scalar(ctx, view, meta, kind, text):
    """One untagged value: (type id, bytes, size or None, struct index or None, bool value or None)."""
    t = KIND_TYPE[kind]
    text = text.strip()
    if t == 1:
        try:
            v = int(text, 0)
        except ValueError:
            v = enum_index(ctx, meta, text)
            if v is None:
                raise Refused("byte", text)
        if not 0 <= v <= 255:
            raise Refused("byte-range", text)
        return 1, bytes([v]), 1, None, None
    if t == 2:
        try:
            return 2, struct.pack("<i", int(text, 0)), 4, None, None
        except ValueError:
            raise Refused("int", text)
    if t == 3:
        low = text.lower()
        if low not in ("true", "false"):
            raise Refused("bool", text)
        return 3, b"", 0, None, low == "true"
    if t == 4:
        try:
            return 4, struct.pack("<f", float(text)), 4, None, None
        except ValueError:
            raise Refused("float", text)
    if t == 6:
        idx, note = view.name(unquote(text))
        if idx is None:
            raise Refused(note, text)
        b = write_index(idx)
        return 6, b, len(b), None, None
    if t in (5, 8):
        b = ref_from_text(view, text)
        return t, b, len(b), None, None
    if t == 13:
        return 13, fstring_layout(unquote(text)), None, None, None
    if t == 7:
        # A delegate default is `{object, name}`: the class whose function handles the event, then that
        # function. The rendered text carries the handler's name (`__OnWatch__Delegate=BeingWatched`), so the
        # object is the class's own export and the name is the one the text spells. 39 of 39 delegate tags in
        # the corpus bind the class to a function it declares, so this is the whole shape, not a guess.
        if view.outer is None:
            raise Refused("delegate-no-outer", text)
        name = unquote(text)
        if name.lower() == "none":
            raise Refused("delegate-none", text)
        nidx, note = view.name(name)
        if nidx is None:
            raise Refused(note, text)
        b = write_index(view.outer) + write_index(nidx)
        return 7, b, len(b), None, None
    raise Refused("type-" + TYPES.get(t, "?"), text)


def split_fields(text):
    """Split a rendered tuple's inside on its top-level commas, respecting quotes and nested parentheses."""
    parts, depth, quote, cur, i = [], 0, None, [], 0
    while i < len(text):
        ch = text[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and i + 1 < len(text):
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def tuple_pairs(text):
    """`(A=1,B=(X=2.0),C="s,d")` -> `[(A,1),(B,(X=2.0)),(C,"s,d")]`; the renderer's `render_tagged_struct` shape."""
    t = text.strip()
    if not (t.startswith("(") and t.endswith(")")):
        raise Refused("struct-shape", text)
    pairs = []
    for part in split_fields(t[1:-1]):
        if "=" not in part:
            raise Refused("struct-shape", part)
        k, v = part.split("=", 1)
        pairs.append((k.strip(), v.strip()))
    if not pairs:
        raise Refused("struct-shape", text)
    return pairs


def ref_from_text(view, text):
    """A reference the text writes as `Class'Package.Name'` (or `None`) -> the compact index it ships as."""
    text = text.strip()
    if text.lower() == "none":
        return write_index(0)
    m = REF.match(text)
    if not m:
        raise Refused("ref-shape", text)
    return ref_bytes(view, m.group(1), m.group(2))


def declared_id(ctx, declared):
    """The tag type a declared member type serialises as: (type id, the declaration lowercased)."""
    low = declared.strip().lower()
    if re.match(r"array<.*>$", low):
        return 9, low
    if low in MEMBER_PRIMITIVE:
        return MEMBER_PRIMITIVE[low], low
    if low in MEMBER_OBJECT or low.startswith("class<"):
        return 5, low
    if low in STRUCT_ATOMIC or low in ctx.get("structs", ()):
        return 10, low
    tail = low.split(".")[-1].strip(">")
    if (low in ctx.get("enums", {}) or low in ctx.get("enums_ci", {})
            or tail in ctx.get("enums", {}) or tail in ctx.get("enums_ci", {})):
        return 1, low
    if low in ctx.get("classes", ()):
        return 5, low
    raise Refused("member-type-" + low, declared)


def typed_tag(ctx, view, name, declared, text, depth=0):
    """One tag for a struct field: the field's **declared** type picks the tag type, its text the value."""
    nidx, note = view.name_any(name)
    if nidx is None:
        raise Refused(note, name)
    type_id, low = declared_id(ctx, declared)
    if type_id == 9:
        inner = re.match(r"array<(.*)>$", low).group(1).strip()
        body = split_fields(text.strip()[1:-1]) if text.strip().startswith("(") else [text.strip()]
        if text.strip() in ("()", ""):
            body = []
        blob = bytearray(write_index(len(body)))
        for element in body:
            blob += array_element(ctx, view, inner, element)
        return encode_tag(nidx, 9, bytes(blob), len(blob))
    if type_id == 10:
        struct_name = declared.strip().split(".")[-1].strip(">")
        type_id, value, size, sidx, _b = struct_bytes(ctx, view, (str(type_id), declared), text, struct_name,
                                                      depth + 1)
        return encode_tag(nidx, type_id, value, size, struct_idx=sidx)
    kind = REV_KIND.get(type_id, declared)
    type_id, value, size, sidx, booly = enc_scalar(ctx, view, (kind, declared), kind, text)
    if type_id == 3:
        return encode_tag(nidx, 3, b"", 0, type_byte=0x53 | (0x80 if booly else 0))
    if size is None:
        size = len(value)
    return encode_tag(nidx, type_id, value, size, struct_idx=sidx)


def tagged_block(ctx, view, struct_name, pairs, depth=0):
    """A struct's value as the property block it ships as: every field's tag, then the `None` terminator."""
    if depth > 4:
        raise Refused("struct-depth", struct_name)
    members = ctx.get("members") or {}
    out = bytearray()
    for field, value in pairs:
        declared = members.get((struct_name.lower(), field.lower()))
        if declared is None:
            raise Refused("struct-member", struct_name + "." + field)
        out += typed_tag(ctx, view, field, declared, value, depth + 1)
    none_idx, _n = view.name("None")
    if none_idx is None:
        raise Refused("no-None", "None")
    out += write_index(none_idx)
    return bytes(out)


def atomic_struct(view, text, struct_name):
    """A `Vector`/`Rotator`/`Color` value as the packed tuple the engine's own serialiser writes."""
    struct_name = STRUCT_ATOMIC_CI.get(struct_name.lower(), struct_name)
    layout = STRUCT_ATOMIC[struct_name]
    fmt, names = layout
    m = TUPLE.match(text.strip())
    if not m:
        raise Refused("struct-shape", text)
    got = {}
    for part in split_fields(m.group(1)):
        if "=" not in part:
            raise Refused("struct-shape", text)
        k, v = part.split("=", 1)
        got[k.strip()] = v.strip()
    vals = []
    for name in names:
        if name not in got:
            raise Refused("struct-field", text)
        if fmt == "4B":
            vals.append(int(got[name], 0) & 0xFF)
        elif fmt == "<3i":
            vals.append(int(got[name], 0))
        else:
            vals.append(float(got[name]))
    sidx, _note = view.name(struct_name)
    if sidx is None:
        # An atomic struct name the package never spelled (`Vector` in a package that only uses it through a
        # new `var`) takes a pending index beside the added property's name (`pending.csv`), which the writer
        # appends before its own edits (docs/COMPILE.md).
        view.pending_ok.add(struct_name.lower())
        sidx, _note = view.name(struct_name)
    if sidx is None:
        raise Refused("struct-name", struct_name)
    return struct.pack(fmt, *vals), sidx


def struct_bytes(ctx, view, meta, text, struct_name, depth=0):
    """A struct value: a packed tuple for the three atomic structs, a tagged block for every other one."""
    if struct_name.lower() in STRUCT_ATOMIC_CI:
        packed, sidx = atomic_struct(view, text, struct_name)
        return 10, packed, len(packed), sidx, None
    block = tagged_block(ctx, view, struct_name, tuple_pairs(text), depth)
    sidx, note = view.name_any(struct_name)
    if sidx is None and struct_name.lower() in (ctx.get("structs") or ()):
        # A non-atomic corpus struct the package never spelled (`Range` in `UWindow`) takes a pending name
        # index; `struct_members.csv` is the member declaration the tagged block is compiled against.
        view.pending_ok.add(struct_name.lower())
        sidx, note = view.name_any(struct_name)
    if sidx is None:
        raise Refused("struct-name", struct_name)
    return 10, block, len(block), sidx, None


def array_element(ctx, view, inner, text):
    """One untagged array element of a declared `array<T>` property."""
    low = inner.lower()
    text = text.strip()
    if low in ELEMENT_PACK:
        fmt, _width = ELEMENT_PACK[low]
        if low == "float":
            return struct.pack(fmt, float(text))
        if low == "bool":
            return struct.pack(fmt, 1 if text.lower() == "true" else 0)
        if low == "byte":
            return struct.pack(fmt, int(text, 0) & 0xFF)
        return struct.pack(fmt, int(text, 0))
    if low == "name":
        idx, note = view.name(unquote(text))
        if idx is None:
            raise Refused(note, text)
        return write_index(idx)
    if low in ("string", "str"):
        return fstring_layout(unquote(text))
    if low in [k.lower() for k in STRUCT_ATOMIC]:
        # An array of an atomic struct writes the packed tuple per element, not a tagged block.
        name = [k for k in STRUCT_ATOMIC if k.lower() == low][0]
        packed, _sidx = atomic_struct(view, text, name)
        return packed
    if low == "object" or low.startswith("class<"):
        return ref_from_text(view, text)
    if low in ctx.get("structs", ()):
        # Every other struct's element is a property block of its own fields, terminated by `None` -- the rule
        # `tools/map-to-t3d.py`'s `decode_struct_elements` measures over the level payloads. An element of a
        # struct array therefore ends at *its own* terminator, not at the array's end.
        return tagged_block(ctx, view, low, tuple_pairs(text))
    if low in ctx.get("classes", ()):
        # `array<X>` where `X` is a class is an array of object references (inline-exported subobjects), not of
        # structs: each element is one compact index into the export/import tables.
        return ref_from_text(view, text)
    raise Refused("array-element-" + inner, text)


def delegate_owner(view, ctx, subject, container_index, handler):
    """The export a delegate default binds: its own subject, or the container class that declares the handler.

    A class-level delegate binds the class export (`view.outer`). A default subobject's delegate binds the
    subobject itself when its class chain declares the handler, and its **container class** otherwise -- measured
    on all 194 delegate values in subobject blocks: 155 subobject, 39 container, and the 39 are exactly the ones
    whose handler the subobject's closure does not declare.
    """
    if subject is not None and container_index is not None and ctx.get("declares"):
        if not ctx["declares"](subject, handler):
            return container_index
    return view.outer


def compile_text(ctx, view, lines, meta_of, subject=None, container_index=None):
    """Encode a parsed `defaultproperties` block; returns (bytes, notes) or raises `Refused`."""
    order, single, indexed = [], {}, collections.defaultdict(dict)
    for line in lines:
        m = LINE.match(line)
        if not m:
            raise Refused("line-shape", line[:40])
        name, index, raw = m.group(1), m.group(2), m.group(3).strip()
        if name not in single and name not in indexed:
            order.append(name)
        if index is None:
            single[name] = raw
        else:
            indexed[name][int(index)] = raw
    out = bytearray()
    notes = collections.Counter()
    for name in order:
        meta = meta_of(name)
        if meta is None:
            raise Refused("undeclared", name)
        kind = meta[0]
        if kind in REFUSED_KINDS or kind not in KIND_TYPE:
            raise Refused("kind-" + kind, name)
        nidx, _note = view.name(name)
        if nidx is None:
            raise Refused("no-such-name", name)
        if kind == "UDelegateProperty":
            # A delegate's default is `{object reference, function name}` -- two compact indices, not text
            # (`tools/delegate-defaults.py`, U18). The object is the class itself, i.e. this export, and the
            # name index is the bound function's; the width follows the indices, so a two-byte pair is
            # `0x17` and a three-byte one `0x57`.
            handler = (single.get(name) or "").strip()
            fidx, note = view.name(handler)
            if fidx is None:
                raise Refused("delegate-name", handler)
            if view.outer is None:
                raise Refused("delegate-no-class", name)
            owner = delegate_owner(view, ctx, subject, container_index, handler)
            blob = write_index(owner) + write_index(fidx)
            out += encode_tag(nidx, 7, blob, len(blob))
            notes["delegate"] += 1
            continue
        values = indexed.get(name)
        if values and 0 not in values and name in single:
            # An element at index 0 is rendered without the parenthesis (`UDefaultProperty` does that), so the
            # first element of a static array arrives as a plain `Name=value` line beside its siblings.
            values[0] = single[name]
        if values:
            if kind == "UArrayProperty":
                mt = re.match(r"array<(.*)>$", (meta[1] or "").strip())
                if mt is None:
                    raise Refused("array-inner", name)
                inner = FLAGS.sub("", mt.group(1).strip())
                if sorted(values) != list(range(len(values))):
                    raise Refused("array-gap", name)
                body = bytearray(write_index(len(values)))
                for i in sorted(values):
                    body += array_element(ctx, view, inner, values[i])
                out += encode_tag(nidx, 9, bytes(body), len(body))
                notes["array"] += 1
            else:
                if kind == "UStructProperty":
                    # A fixed-size array of a struct (`var Color TeamColors[4]`) is one tag per element, the index
                    # in its info byte, and each element encoded exactly as a scalar struct's value is.
                    struct_name = (meta[1] or "").split(".")[-1]
                    for i in sorted(values):
                        type_id, value, size, sidx, _b = struct_bytes(ctx, view, meta, values[i], struct_name)
                        out += encode_tag(nidx, type_id, value, size, struct_idx=sidx, array_index=i)
                        notes["indexed"] += 1
                    continue
                # A scalar with an index is one tag per element, each carrying the index in its info byte.
                for i in sorted(values):
                    type_id, value, size, sidx, booly = enc_scalar(ctx, view, meta, kind, values[i])
                    if type_id == 3:
                        out += encode_tag(nidx, 3, b"", 0, type_byte=0x53 | (0x80 if booly else 0))
                        continue
                    if size is None:
                        size = len(value)
                    out += encode_tag(nidx, type_id, value, size, struct_idx=sidx, array_index=i)
                    notes["indexed"] += 1
            continue
        if name not in single:
            continue
        text = single[name]
        if kind == "UStructProperty":
            struct_name = (meta[1] or "").split(".")[-1]
            type_id, value, size, sidx, _b = struct_bytes(ctx, view, meta, text, struct_name)
            out += encode_tag(nidx, type_id, value, size, struct_idx=sidx)
        else:
            type_id, value, size, sidx, booly = enc_scalar(ctx, view, meta, kind, text)
            if type_id == 3:
                out += encode_tag(nidx, 3, b"", 0, type_byte=0x53 | (0x80 if booly else 0))
                continue
            if size is None:
                size = len(value)
            out += encode_tag(nidx, type_id, value, size, struct_idx=sidx)
        notes["scalar"] += 1
    none_idx, _note = view.name("None")
    if none_idx is None:
        raise Refused("no-None", "None")
    out += write_index(none_idx)
    return bytes(out), notes


# ----------------------------------------------------------------------------------------------- identity

def encode_parsed(view, props, buf):
    """Re-encode a parsed block; the terminator is the shipped one, so only the tags are the encoder's work."""
    out = bytearray()
    for p in props:
        idx, note = view.name(p["name"])
        if idx is None:
            raise Refused("no-such-name", p["name"])
        sidx = None
        if p["type"] == "Struct":
            sidx, snote = view.name(p["struct"])
            if sidx is None:
                raise Refused("no-struct-name", p["struct"])
        out += encode_tag(idx, TYPE_ID.get(p["type"], 0),
                          bytes(buf[p["value_offset"]:p["value_offset"] + p["size"]]), p["size"],
                          struct_idx=sidx, array_index=p.get("array_index", 0),
                          type_byte=p["type_byte"])
    return bytes(out)


# ----------------------------------------------------------------------------------------------- sweep

COLUMNS = ["package", "blocks", "tags", "identity_exact", "identity_differ", "scalar_blocks",
           "text_exact", "text_differ", "text_refused", "struct_blocks", "array_blocks", "streams_written",
           "bytes_shipped", "bytes_written", "edited",
           "subobjects", "sub_exact", "sub_differ", "sub_refused", "sub_missing", "sub_streams",
           "sub_bytes_shipped", "sub_bytes_written", "sub_edited", "added_blocks"]


def locate(de, pkg, cls, supers, declared_all):
    got, reason = de.block_of(pkg, cls, supers, declared_all)
    if got is None:
        return None, reason
    props, start, _trailer = got
    data = pkg.data[de.exp_offset(pkg, cls):de.exp_offset(pkg, cls) + de.exp_size(pkg, cls)]
    buf = data[start:]
    _p, end, why = de.ps.read_block(buf, pkg, True)
    if why != "None":
        return None, "block-unterminated"
    return {"props": props, "start": start, "buf": buf, "end": end}, None


def property_flags(path=None):
    """(class, property) -> its declaration flags, from the committed property inventory."""
    path = path or os.path.join(ROOT, "inventory", "class_properties.csv")
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            out[(r["class"], r["property"])] = r.get("property_flags") or ""
    return out


def meta_for(meta, supers, cls, flags=None, own=None):
    """name -> (kind, friendly_type, flags) closed over the class's ancestors.

    `own` is the tree's own `var` declarations (`tree_var_meta`): a `var` the change loop adds to the text has
    no row in the shipped property inventory, so its declaration is the metadata its default tag is typed by.
    """
    def meta_of(name):
        cur, seen = cls, set()
        while cur and cur not in seen:
            seen.add(cur)
            if name in meta.get(cur, {}):
                kind, friendly = meta[cur][name]
                return kind, friendly, (flags or {}).get((cur, name), "")
            cur = supers.get(cur)
        if own and name is not None and name.lower() in own:
            kind, friendly = own[name.lower()]
            return kind, friendly, ""
        return None
    return meta_of


def tree_var_meta(text, ctx):
    """`{name_lower: (kind, friendly_type)}` for the class-level `var`s a merged tree text declares.

    The defaults compiler types each tag from the shipped property inventory (`class_properties.csv`); a `var`
    an edit adds has no row there. Its own declaration is that metadata, by the same rule the `var` census
    scored (`tools/uscript-vars.py`): the kind is the inventory's `U`-prefixed spelling of
    `property_kind()`'s answer and the friendly type is the declaration's type text (the enum/struct keyword
    dropped, `array<X>`/`Class<X>` normalised, a named type kept as written).
    """
    try:
        uv = load("uscript_vars", "uscript-vars.py")
        decls, _probs = uv.parse_class_vars(text)
    except Exception:                                            # noqa: BLE001 - a text that does not parse types nothing
        return {}
    out = {}
    for d in decls:
        if d.get("inline"):
            continue
        t = re.sub(r"(?i)^(?:enum|struct)\s+", "", (d.get("type") or "").strip()).strip()
        low = t.lower()
        if low == "pointer":
            kind, friendly = "UPointerProperty", "pointer"
        elif low.startswith("array"):
            m = re.match(r"(?i)^array\s*<(.*)>$", t)
            kind, friendly = "UArrayProperty", ("array<%s>" % (m.group(1).strip() if m else ""))
        elif low.startswith("delegate"):
            kind, friendly = "UDelegateProperty", "delegate<%s>" % (re.sub(r"(?i)^delegate\s*<?|>$", "", t).strip())
        elif low.startswith("class"):
            m = re.match(r"(?i)^class\s*<(.*)>$", t)
            kind, friendly = "UClassProperty", ("Class<%s>" % (m.group(1).strip() if m else "Object"))
        elif low in MEMBER_PRIMITIVE:
            kind, friendly = MEMBER_KIND[low], ("string" if low == "str" else low)
        else:
            tail = low.rsplit(".", 1)[-1]
            if tail in ctx.get("structs", ()):
                kind = "UStructProperty"
            elif (tail in {k.lower() for k in ctx.get("enums", {})}
                  or tail in ctx.get("enums_ci", {})):
                kind = "UByteProperty"
            else:
                kind = "UObjectProperty"
            friendly = t
        out[(d.get("name") or "").lower()] = (kind, friendly)
    return out


def function_decls(path=None):
    """`{class (lower): {function (lower)}}` from `inventory/function_flags.csv`."""
    path = path or os.path.join(ROOT, "inventory", "function_flags.csv")
    out = collections.defaultdict(set)
    if os.path.isfile(path):
        with open(path, newline="") as fh:
            for r in csv.DictReader(fh):
                out[r["class"].lower()].add(r["function"].lower())
    return out


def order_stats(system_dir, tree):
    """The declaration-order rule scored against the shipped blocks (`--order-stats`).

    A block the class does not spell is *added* to at a position, so the page needs the rule's own score: every
    shipped block whose every tag name resolves to a class-level `var` line along the derived-first chain is
    scored for ascending rank, and the blocks that do not resolve or repeat a name are counted beside it.

    Measured over the 18 packages after the scan was fixed (class-level lines only, comments blanked, templated
    types admitted): **1,986 blocks -- 317 one-tag, 188 repeat a name, 296 unresolved, 1,185 scored, 1,185
    ascending, 0 out of order**. The same scorer on the scan it replaces (every `var`-looking line in the text,
    plain type, list order deduped by case) read 600 scored / 591 ascending / 9 out of order, and the 9 were the
    bug rather than the blocks: `rank` kept the *last* occurrence of a repeated name.
    """
    de = load("defaults_emit", "defaults-emit.py")
    supers = de.cd.super_map()
    declared_all = de.cd.declared_properties()
    var_index = tree_var_index(tree)
    cache, stats = {}, collections.Counter()
    for fname in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            cls = pkg.name(e["name"])
            got, _why = de.block_of(pkg, cls, supers, declared_all)
            if got is None:
                continue
            props = got[0]
            stats["blocks"] += 1
            if len(props) < 2:
                stats["one-tag"] += 1
                continue
            names = [p["name"].lower() for p in props]
            if len(set(names)) != len(names):
                stats["duplicate-names"] += 1
                continue
            order = [n.lower() for n in declaration_order(var_index, supers, cls, cache)]
            rank = dict((n, i) for i, n in enumerate(order))
            if not all(n in rank for n in names):
                stats["unresolved"] += 1
                continue
            stats["scored"] += 1
            ranks = [rank[n] for n in names]
            if ranks == sorted(ranks):
                stats["ascending"] += 1
            else:
                stats["out-of-order"] += 1
    print("%d blocks: %d one-tag, %d repeat a name, %d unresolved, %d scored, %d ascending, %d out of order"
          % (stats["blocks"], stats["one-tag"], stats["duplicate-names"], stats["unresolved"], stats["scored"],
             stats["ascending"], stats["out-of-order"]))


def rules(system_dir):
    """The shipped tag-rule histogram the encoder follows (`--rules`)."""
    de = load("defaults_emit", "defaults-emit.py")
    ps = load("prop_stream", "prop-stream.py")
    supers = de.cd.super_map()
    declared_all = de.cd.declared_properties()
    tb = collections.Counter()
    layout = collections.Counter()
    for fname in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            cls = pkg.name(e["name"])
            got, _reason = de.block_of(pkg, cls, supers, declared_all)
            if got is None:
                continue
            props, start, _t = got
            data = pkg.data[de.exp_offset(pkg, cls):de.exp_offset(pkg, cls) + de.exp_size(pkg, cls)]
            buf = data[start:]
            for p in props:
                tb[(p["type"], p["type_byte"])] += 1
                if p["type"] == "Str":
                    text = ps.read_fstring(buf, p["value_offset"], p["size"])
                    raw = len((text or "").encode("latin-1", "replace"))
                    layout[((p["type_byte"] >> 4) & 7, p["size"] - raw)] += 1
    by_type = collections.defaultdict(list)
    for (t, b), n in tb.most_common():
        by_type[t].append("%#04x %d" % (b, n))
    for t, items in by_type.items():
        print("%-8s %s" % (t, ", ".join(items[:6])))
    print("Str layout (size class, size - text bytes): %s" % dict(layout.most_common(8)))


def sweep(system_dir, tree=None, write_dir=None, edits=None, outdir=None, show=None, quiet=False,
          only=None, block_edits=None):
    de = load("defaults_emit", "defaults-emit.py")
    ps = de.ps
    supers = de.cd.super_map()
    declared_all = de.cd.declared_properties()
    meta = de.property_meta()
    flags = property_flags()
    enums, _conflicts = de.global_enums(system_dir)
    members, structs = struct_table()
    sup_low = dict((k.lower(), (v.lower() if v else None)) for k, v in supers.items())
    fns = function_decls()
    var_index = tree_var_index(tree) if edits else {}
    order_cache = {}

    def decl_order(cls):
        return declaration_order(var_index, supers, cls, order_cache)

    def declares(cls, fn):
        c, seen = cls.lower(), set()
        while c and c not in seen:
            seen.add(c)
            if fn.lower() in fns.get(c, ()):
                return True
            c = sup_low.get(c)
        return False

    # `classes` is what tells an `array<X>` whose `X` is a class name (object references) from one whose `X` is a
    # struct (a tagged block per element); `members` is the declaration a tagged struct is compiled against.
    ctx = {"enums": enums, "enums_ci": dict((k.lower(), v) for k, v in enums.items()),
           "members": members, "structs": structs,
           "classes": set(k.lower() for k in supers), "declares": declares}
    rows = []
    tot = collections.Counter()
    reasons = collections.Counter()
    residue = []
    manifest = []
    manifest_subs = []
    manifest_pending = []
    edit_pkgs, edit_for = edit_index(edits)
    block_edits = dict(block_edits or {})
    if block_edits:
        edit_pkgs = set(edit_pkgs) | {pk for pk, _ck in block_edits}
    edited_written = set()
    sub_written = set()
    for fname in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pname = fname[:-2]
        if edit_pkgs and pname.lower() not in edit_pkgs:
            continue
        if only is not None and pname.lower() not in only:
            continue
        pkg = Package(os.path.join(system_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        view = View(pkg)
        none_idx = view.name("None")[0]
        row = dict((c, 0) for c in COLUMNS) | {"package": pname}
        for exp in pkg.exports:
            if pkg.class_name_of(exp) != "Class":
                continue
            cls = pkg.name(exp["name"])
            cls_edits = edit_for.get((pname.lower(), cls.lower())) if edit_pkgs else None
            class_edits = [e for e in (cls_edits or []) if not e.get("subobject")]
            sub_edits = [e for e in (cls_edits or []) if e.get("subobject")]
            block_path = block_edits.get((pname.lower(), cls.lower()))
            class_block = block_path is not None
            if edit_pkgs and not (cls_edits or class_block):
                continue
            got, _reason = locate(de, pkg, cls, supers, declared_all)
            lines, subs = None, []
            own_meta = {}
            # A pending name takes the next slot at the end of the package's name table. The counter spans
            # the whole package (a per-class reset gave two classes' added properties the same index and the
            # writer appended them one after the other); `pending_start` remembers what this class added.
            pending_start = view.begin_class()
            if tree is not None:
                path = os.path.join(tree, pname, cls + ".uc")
                if os.path.isfile(path):
                    tree_text = open(path, "r", encoding="latin-1").read()
                    lines, subs = text_blocks(tree_text)
                    own_meta = tree_var_meta(tree_text, ctx)
                    have_names = {n.lower() for n in view.names}
                    view.pending_ok = {nm for nm in own_meta if nm not in have_names}
                    # A `name` default the edit introduces has no table entry either; the value itself is an
                    # explicit input (`--default-edit ...=NewName`), so it takes a pending index beside the
                    # added property's name (`View._pending`) and the writer appends both at stage 6.
                    for e in class_edits:
                        if e.get("value") is not None:
                            cand = unquote(e["value"]).strip()
                            if re.match(r"^[A-Za-z_]\w*$", cand) and cand.lower() not in have_names:
                                view.pending_ok.add(cand.lower())
                else:
                    reasons["text:no-tree-file"] += 1
            block_subs = set()
            if class_block:
                # A block edit is the class's whole `defaultproperties` text: the class lines replace the
                # merged tree's block, and a subobject block the file spells replaces that subobject's lines
                # (a subobject it does not spell keeps the rendered one).
                try:
                    with open(block_path, "r", encoding="latin-1") as fh:
                        blines, bsubs = text_blocks(fh.read())
                except OSError as exc:
                    reasons["block:read"] += 1
                    residue.append((pname, cls, "block read: %s" % exc))
                    class_block = False
                    blines, bsubs = None, []
                if class_block and blines is None:
                    reasons["block:no-block"] += 1
                    residue.append((pname, cls, "block edit carries no defaultproperties block"))
                    class_block = False
                if class_block:
                    lines = blines
                    override = {}
                    for sname, slines in bsubs:
                        if sname:
                            override[sname.lower()] = slines
                            block_subs.add(sname.lower())
                    subs = [(sname, override.get((sname or "").lower(), slines)) for sname, slines in (subs or [])]
                    have = {(s or "").lower() for s, _sl in subs}
                    for sname, slines in bsubs:
                        if sname and sname.lower() not in have:
                            subs.append((sname, slines))
                            have.add(sname.lower())
            class_edited = bool(class_edits) or class_block
            want_class = got is not None and (not edit_pkgs or class_edited)
            if got is not None:
                row["blocks"] += 1
                props, buf, end = got["props"], got["buf"], got["end"]
                row["tags"] += len(props)
                shipped = bytes(buf[:end])
                row["bytes_shipped"] += len(shipped)
                types = set(p["type"] for p in props)
                if types & {"Struct", "Vector", "Rotator"}:
                    row["struct_blocks"] += 1
                if "Array" in types:
                    row["array_blocks"] += 1
                if types <= {"Byte", "Int", "Bool", "Float", "Name", "Str", "String", "Object", "Class"}:
                    row["scalar_blocks"] += 1
                view.outer = exp["index"] + 1
                view.ref_outer = exp["index"] + 1
                try:
                    enc = encode_parsed(view, props, buf)
                    ok = (none_idx is not None and buf[len(enc):end] == write_index(none_idx)
                          and enc == shipped[:len(enc)])
                    row["identity_exact" if ok else "identity_differ"] += 1
                    if not ok:
                        reasons["identity-differ"] += 1
                except Refused as exc:
                    row["identity_differ"] += 1
                    reasons["identity:" + exc.reason] += 1
            if tree is None:
                continue
            if want_class and lines is not None:
                try:
                    for e in class_edits:
                        lines = apply_edit(lines, e, decl_order(cls))
                    enc, _notes = compile_text(ctx, view, lines,
                                               meta_for(meta, supers, cls, flags, own_meta))
                except Refused as exc:
                    row["text_refused"] += 1
                    reasons["text:" + exc.reason] += 1
                    residue.append((pname, cls, "refused " + exc.reason))
                    enc = None
                except (ValueError, struct.error, IndexError, KeyError) as exc:
                    row["text_refused"] += 1
                    reasons["text:%s" % type(exc).__name__] += 1
                    residue.append((pname, cls, "refused " + type(exc).__name__))
                    enc = None
                if enc is not None:
                    row["bytes_written"] += len(enc)
                    if enc == shipped:
                        row["text_exact"] += 1
                    else:
                        row["text_differ"] += 1
                        reasons["text-differ"] += 1
                        residue.append((pname, cls, "differs"))
                        if show and show.lower() == cls.lower():
                            report_diff(shipped, enc, props)
                    if write_dir and (enc == shipped or class_edited):
                        rel = os.path.join(pname, cls + ".props")
                        os.makedirs(os.path.join(write_dir, pname), exist_ok=True)
                        with open(os.path.join(write_dir, rel), "wb") as fh:
                            fh.write(enc)
                        row["streams_written"] += 1
                        if class_edited:
                            edited_written.add((pname.lower(), cls.lower()))
                            if enc != shipped:
                                row["edited"] = 1
                        for nm, nidx in view.pending[pending_start:]:
                            manifest_pending.append([pname, cls, nm, nidx])
                        manifest.append([pname, cls, got["start"], len(enc), len(shipped), rel,
                                         hashlib.sha256(enc).hexdigest()])

            # A class the locator places no block for (`block_of` returns None) carries no defaults stream at
            # all: its `Class` payload is the record only. An edit on it writes the first block, appended at the
            # payload's end -- the position every located block occupies after its record -- and the manifest
            # row's `shipped_length` is 0 so the writer appends rather than splices (docs/UNKNOWNS.md U58).
            if got is None and class_edited:
                start = len(pkg.data[exp["offset"]:exp["offset"] + exp["size"]])
                base_lines = list(lines or [])
                try:
                    for e in class_edits:
                        base_lines = apply_edit(base_lines, e, decl_order(cls))
                    enc2, _notes2 = compile_text(ctx, view, base_lines,
                                                 meta_for(meta, supers, cls, flags, own_meta))
                except Refused as exc:
                    row["text_refused"] += 1
                    reasons["text:" + exc.reason] += 1
                    residue.append((pname, cls, "refused " + exc.reason))
                    enc2 = None
                except (ValueError, struct.error, IndexError, KeyError) as exc:
                    row["text_refused"] += 1
                    reasons["text:%s" % type(exc).__name__] += 1
                    residue.append((pname, cls, "refused " + type(exc).__name__))
                    enc2 = None
                if enc2 is not None:
                    row["added_blocks"] += 1
                    row["bytes_written"] += len(enc2)
                    row["edited"] = 1
                    if write_dir:
                        rel = os.path.join(pname, cls + ".props")
                        os.makedirs(os.path.join(write_dir, pname), exist_ok=True)
                        with open(os.path.join(write_dir, rel), "wb") as fh:
                            fh.write(enc2)
                        row["streams_written"] += 1
                        edited_written.add((pname.lower(), cls.lower()))
                        for nm, nidx in view.pending[pending_start:]:
                            manifest_pending.append([pname, cls, nm, nidx])
                        manifest.append([pname, cls, start, len(enc2), 0, rel,
                                         hashlib.sha256(enc2).hexdigest()])

            # A class's default subobjects: each `Begin Object ... Name=..` block is the property stream of one
            # export whose Outer is this class. They compile with their own class's declarations and their own
            # export for a delegate's object reference, while an object reference resolves duplicates against the
            # container class (their siblings' Outer).
            for sname, sublines in subs:
                cands = [x for x in pkg.exports if pkg.name(x["name"]) == sname
                         and x.get("outer") == exp["index"] + 1]
                if len(cands) != 1:
                    row["sub_missing"] += 1
                    reasons["sub-export-%d" % len(cands)] += 1
                    continue
                se = cands[0]
                skind = pkg.class_name_of(se)
                sdata = pkg.data[se["offset"]:se["offset"] + se["size"]]
                sgot, swhy = de.block_for_export(pkg, se, skind, supers, declared_all)
                if sgot is None:
                    if sdata == b"\x00":
                        sstart, block = 0, b"\x00"
                    else:
                        row["sub_missing"] += 1
                        reasons["sub-block:" + str(swhy)] += 1
                        continue
                else:
                    _sp, sstart, _sclean = sgot
                    _pp, send, sret = ps.read_block(sdata[sstart:], pkg, False)
                    if sret != "None" or send <= 0:
                        row["sub_missing"] += 1
                        reasons["sub-block:" + str(sret)] += 1
                        continue
                    block = sdata[sstart:sstart + send]
                row["subobjects"] += 1
                these = [e for e in sub_edits if (e.get("subobject") or "").lower() == sname.lower()]
                block_sub = class_block and bool(sname) and sname.lower() in block_subs
                sview = View(pkg)
                sview.outer = se["index"] + 1
                sview.ref_outer = exp["index"] + 1
                try:
                    for e in these:
                        sublines = apply_edit(sublines, e)
                    senc, _snotes = compile_text(ctx, sview, sublines, meta_for(meta, supers, skind, flags),
                                                 subject=skind, container_index=exp["index"] + 1)
                except Refused as exc:
                    row["sub_refused"] += 1
                    reasons["sub-text:" + exc.reason] += 1
                    residue.append((pname, cls + "." + sname, "refused " + exc.reason))
                    continue
                except (ValueError, struct.error, IndexError, KeyError) as exc:
                    row["sub_refused"] += 1
                    reasons["sub-text:%s" % type(exc).__name__] += 1
                    residue.append((pname, cls + "." + sname, "refused " + type(exc).__name__))
                    continue
                row["sub_bytes_written"] += len(senc)
                if senc == block:
                    row["sub_exact"] += 1
                else:
                    row["sub_differ"] += 1
                    reasons["sub-text-differ"] += 1
                    residue.append((pname, cls + "." + sname, "differs"))
                if write_dir and ((not edit_pkgs and senc == block) or these or block_sub):
                    rel = os.path.join(pname, cls + "." + sname + ".props")
                    os.makedirs(os.path.join(write_dir, pname), exist_ok=True)
                    with open(os.path.join(write_dir, rel), "wb") as fh:
                        fh.write(senc)
                    row["sub_streams"] += 1
                    if these or block_sub:
                        sub_written.add((pname.lower(), cls.lower(), sname.lower()))
                        if senc != block:
                            row["sub_edited"] = 1
                    manifest_subs.append([pname, cls, sname, sstart, len(senc), len(block), rel,
                                          hashlib.sha256(senc).hexdigest()])
        if row["blocks"] or row["subobjects"] or row["added_blocks"]:
            rows.append(row)
            for k, v in row.items():
                if k != "package":
                    tot[k] += v
    if write_dir:
        os.makedirs(write_dir, exist_ok=True)
        with open(os.path.join(write_dir, "manifest.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "start", "length", "shipped_length", "stream", "sha256"])
            w.writerows(manifest)
        with open(os.path.join(write_dir, "subobjects.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "subobject", "start", "length", "shipped_length", "stream", "sha256"])
            w.writerows(manifest_subs)
        # A tag whose property name the shipped table lacks used a **pending** index (the writer appends the
        # name at stage 6); the writer checks the index its own append landed on against these rows.
        with open(os.path.join(write_dir, "pending.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "name", "index"])
            w.writerows(manifest_pending)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "defaults_write.csv")
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            for row in rows:
                w.writerow(row)
        print("wrote %s" % path)
    if not quiet:
        print("%d packages, %d blocks, %d tags" % (len(rows), tot["blocks"], tot["tags"]))
        print("identity: %d exact, %d differ (%.1f%%)"
              % (tot["identity_exact"], tot["identity_differ"],
                 100.0 * tot["identity_exact"] / tot["blocks"] if tot["blocks"] else 0.0))
        if tree is not None:
            print("text: %d exact, %d differ, %d refused; %d scalar blocks, %d struct, %d array"
                  % (tot["text_exact"], tot["text_differ"], tot["text_refused"], tot["scalar_blocks"],
                     tot["struct_blocks"], tot["array_blocks"]))
            print("subobjects: %d exact, %d differ, %d refused, %d missing"
                  % (tot["sub_exact"], tot["sub_differ"], tot["sub_refused"], tot["sub_missing"]))
        if write_dir:
            print("wrote %d class stream(s) and %d subobject stream(s) to %s"
                  % (tot["streams_written"], tot["sub_streams"], write_dir))
        if reasons:
            print("refusals and differences: %s" % dict(reasons.most_common(14)))
            for where, cls, why in residue[:20]:
                # Named, not counted: a residue of three blocks is only useful to the next run by its class.
                print("  %s.%s: %s" % (where, cls, why))
    if edits or block_edits:
        # An edit that writes no stream is a refusal, not a pass: the change loop would splice nothing for that
        # class and the build would hand back the shipped bytes with the edit silently dropped. Name each one.
        edit_problems = []
        for (pk, ck), elist in edit_for.items():
            for e in elist:
                sub = (e.get("subobject") or "").lower()
                if sub:
                    if (pk, ck, sub) not in sub_written:
                        why = next((w for p, c, w in residue
                                    if p.lower() == pk and c.lower() == ck + "." + sub),
                                   "no block located" if tree is not None else "no --tree given")
                        edit_problems.append("%s.%s.%s.%s: no stream written (%s)"
                                             % (pk, ck, e["subobject"], e["property"], why))
                elif (pk, ck) not in edited_written:
                    why = next((w for p, c, w in residue if p.lower() == pk and c.lower() == ck),
                               "no block located" if tree is not None else "no --tree given")
                    edit_problems.append("%s.%s.%s: no stream written (%s)"
                                         % (pk, ck, e["property"], why))
        for (pk, ck) in sorted(block_edits or {}):
            if write_dir and (pk, ck) not in edited_written:
                why = next((w for p, c, w in residue if p.lower() == pk and c.lower() == ck),
                           "no block located" if tree is not None else "no --tree given")
                edit_problems.append("%s.%s: block edit wrote no stream (%s)" % (pk, ck, why))
        tot["edit_problems"] = edit_problems
    return rows, tot, reasons

def only_packages(spec, system_dir):
    """`({bare package names}, missing)` for a `--only PKG[,PKG]` filter -- None when no filter is given.

    The change loop's half of stage 4b, the rule `tools/uscript-package.py`'s `--only` already keeps: a name may
    carry the `.u` spelling or not, and a name the System directory does not carry is returned as missing
    rather than matching nothing -- a filter that matches nothing compiles zero blocks and exits 0, which is a
    complete report of an empty corpus.
    """
    if not spec or not spec.strip():
        return None, []
    want = {p.strip().lower() for p in spec.split(",") if p.strip()}
    want = {p if p.endswith(".u") else p + ".u" for p in want}
    got = {f.lower() for f in os.listdir(system_dir) if f.lower().endswith(".u")}
    missing = sorted(want - got)
    return {p[:-2] for p in want & got}, missing


def edit_index(edits):
    """`(packages, {(package, class): [edit, ...]})` -- the filter a `--edit` run works under.

    A compile loop edits one package (or a few), so an edit names the packages to open and the class in each to
    rewrite; every other class is skipped rather than compiled and written again, which is what keeps a change
    loop to one package's blocks. Several edits may name two properties of one class (they apply in the order
    given) or two classes of one package.
    """
    pkgs, by_class = set(), {}
    for e in edits or []:
        pkgs.add(e["package"].lower())
        by_class.setdefault((e["package"].lower(), e["class"].lower()), []).append(e)
    return pkgs, by_class


def split_edit_property(spec):
    """`Prop` or `Prop(3)` -> `(property, index)`; the index names one fixed-array element line."""
    m = re.match(r"^([A-Za-z_]\w*)\((\d+)\)$", spec)
    if m:
        return m.group(1), int(m.group(2))
    return spec, None


DROP_MARK = "@DROP"


def drop_block_lines(lines, edit):
    """Remove every line a dropped declaration's `@DROP` edit names: the block's lines minus the tag.

    A class-level `var` the change loop drops (`--drop PKG/CLASS.var:NAME`) takes its `defaultproperties`
    tag with it -- a compiler writes no tag for a declaration that is gone -- so stage 4b compiles the
    class's block with the line cut and the writer splices that stream. The edit's value is the marker
    `@DROP` (`Pkg.Class.Property=@DROP`), a spelling no default value carries, so a block line's own text
    cannot be mistaken for it; the property is matched case-insensitively on the `Name=` shape with or
    without an index (`Name(0)=`). A property the block does not spell is refused by name rather than
    compiling the shipped stream unchanged: a drop that removes no tag is not the edit the caller asked for.
    """
    prop = edit["property"]
    idx = edit.get("index")
    out, hit = [], 0
    for line in lines:
        m = LINE.match(line)
        if m and m.group(1).lower() == prop.lower():
            got = int(m.group(2)) if m.group(2) else None
            if idx is None or got == idx:
                hit += 1
                continue
        out.append(line)
    if not hit:
        raise Refused("edit-property-absent", prop)
    return out


def block_names(text, name):
    """True when the class text's last `defaultproperties` block spells a line for `name` (reads no dump)."""
    lines, _subs = text_blocks(text or "")
    if lines is None:
        return False
    return any((m.group(1).lower() == name.lower()) for m in (LINE.match(line) for line in lines) if m)


def apply_edit(lines, edit, order=None):
    """Rewrite one `Name=value` line (or one indexed element), or add the line when the block has none.

    A rendered block is the shipped tag stream, so a property the class inherits and never overrode has no line
    in the text. An edit names the line it means: `Prop` rewrites the property's own line, `Prop(3)` rewrites
    that fixed-array element line (`Months(3)=April`) and is refused `edit-index-absent` when the block carries
    the property but not that index -- an indexed-only block still refuses a plain `Prop` edit
    `edit-property-absent`. When the block carries no line for the property at all, an indexed edit inserts its
    first element line (`Prop(0)=value`) at the property's declaration rank, so a newly added `array<T>` var
    can take a default element. An edit for a property the block does not spell at all adds the line at its
    **declaration** rank when the caller passes the class chain's `var` order (`order`, derived-first), else
    last: the shipped blocks follow that order, **1,185 of 1,185** blocks whose every tag resolves to a
    class-level `var` line along the chain ascending it (`--order-stats`, `docs/UNKNOWNS.md` U58).
    A name the class closure does not declare is refused by `compile_text` as `undeclared`.
    """
    if edit.get("op") == "drop":
        return drop_block_lines(lines, edit)
    prop = edit["property"]
    idx = edit.get("index")
    out, hit, indexed, present = [], 0, False, False
    for line in lines:
        m = LINE.match(line)
        if m and m.group(1).lower() == prop.lower():
            present = True
            got_idx = int(m.group(2)) if m.group(2) else None
            if idx is None:
                if got_idx is None:
                    out.append("%s=%s" % (m.group(1), edit["value"]))
                    hit += 1
                    continue
                indexed = True
            elif got_idx == idx:
                out.append("%s(%d)=%s" % (m.group(1), idx, edit["value"]))
                hit += 1
                continue
        out.append(line)
    if not hit:
        if idx is not None:
            if not present:
                return insert_by_declaration(out, "%s(%d)=%s" % (prop, idx, edit["value"]), prop, order)
            raise Refused("edit-index-absent", "%s(%d)" % (prop, idx))
        if indexed:
            raise Refused("edit-property-absent", prop)
        out = insert_by_declaration(out, "%s=%s" % (prop, edit["value"]), prop, order)
    return out


def insert_by_declaration(lines, new_line, prop, order):
    """Insert an added line at the property's declaration rank; last when its rank is unknown."""
    if not order:
        return lines + [new_line]
    rank = {}
    for i, n in enumerate(order):
        rank.setdefault(n.lower(), i)
    mine = rank.get(prop.lower())
    if mine is None:
        return lines + [new_line]
    for i, line in enumerate(lines):
        m = LINE.match(line)
        if not m:
            continue
        r = rank.get(m.group(1).lower())
        if r is not None and r > mine:
            return lines[:i] + [new_line] + lines[i:]
    return lines + [new_line]


def tree_var_index(tree):
    """`{class (lower): path}` over an extracted tree (`<TREE>/<Package>/<Class>.uc`)."""
    out = {}
    if not tree:
        return out
    for d in sorted(os.listdir(tree)):
        dp = os.path.join(tree, d)
        if not os.path.isdir(dp):
            continue
        for f in sorted(os.listdir(dp)):
            if f.lower().endswith(".uc"):
                out.setdefault(f[:-3].lower(), os.path.join(dp, f))
    return out


# `uscript-emit.py`'s `VAR_DECL_MOD` with the type group widened to admit a template (`Class<FractalTexture>`,
# `array<string>`). The emitter keeps its own copy: this one is the order rule's and nothing else reads it.
VAR_DECL = re.compile(
    r"(?m)^[ \t]*(?:var|Automated)\s*(?:\([^)]*\))?\s*(?:(?:const|config|globalconfig|private|protected|"
    r"public|transient|native|editconst|editinline|editinlineuse|edfindable|editinlinenotify|export|noimport|"
    r"duplicatetransient|localized|input|travel|cache|noexport|deprecated|atomic|repnotify|nontransactional)\s+)*"
    r"([A-Za-z_]\w*(?:\s*<[^>\n]*>)?)\s+([A-Za-z_]\w*)\s*(?:\[[^\]\n]*\])?\s*"
    r"((?:,\s*[A-Za-z_]\w*\s*(?:\[[^\]\n]*\])?\s*)*)")


def mask_depth(text):
    """`(masked, depth)`: comments and string literals blanked in place, and the brace depth at each character.

    Blanking is length-preserving, so an offset in `masked` is the same offset in `text`. Both halves are
    needed by the `var` scan: a `var` line inside a function body or a `struct` block declares a **local** or a
    struct **field** (`Canvas.uc` has `var Actor A;` in a function; `GameInfo.uc` has a struct's `MaxPlayers`
    above the class's own), and a trailing `//` comment on a multi-line declaration hides its continuation
    (`MaterialBlendingOp, // first
 FrameBufferBlendingOp;`) unless the comment is blanked first.
    """
    out = list(text)
    n, i, state = len(text), 0, 0        # 0 code, 1 line comment, 2 block comment, 3 "..." 4 '...'
    while i < n:
        c = text[i]
        if state == 0:
            if c == "/" and i + 1 < n and text[i + 1] == "/":
                state = 1
                out[i] = out[i + 1] = " "
            elif c == "/" and i + 1 < n and text[i + 1] == "*":
                state = 2
                out[i] = out[i + 1] = " "
            elif c == '"':
                state = 3
                out[i] = " "
            elif c == "'":
                state = 4
                out[i] = " "
        elif state == 1:
            if c == "\n":
                state = 0
            else:
                out[i] = " "
        elif state == 2:
            if c == "*" and i + 1 < n and text[i + 1] == "/":
                state = 0
                out[i] = out[i + 1] = " "
            elif c != "\n":
                out[i] = " "
        elif state == 3:
            out[i] = " "
            if c == '"':
                state = 0
        else:
            out[i] = " "
            if c == "'":
                state = 0
        i += 1
    depth, d = [], 0
    for c in out:
        depth.append(d)
        if c == "{":
            d += 1
        elif c == "}":
            d = max(0, d - 1)
    return "".join(out), depth


def class_var_names(text):
    """`[(name, rest)]` for every class-level `var` line, in declaration order.

    Only a line that starts at brace depth 0 is a class property: function bodies and `struct` blocks hold
    `var` statements too and neither is a property of the class. Templates count as types. Measured over the
    tree: 11,028 depth-0 `var` lines, 10,996 matched by the pattern here (the 32 left are dotted enum types
    like `var Actor.EMsgTone Tone;` and three declarations split over a line, none of them a defaults tag).
    """
    masked, depth = mask_depth(text)
    out = []
    for m in VAR_DECL.finditer(masked):
        if depth[m.start()] == 0:
            out.append((m.group(2), m.group(3) or ""))
    return out


def declaration_order(var_index, supers, cls, cache):
    """The property names of a class chain in the compiler's own order: own `var`s, then each super's.

    The names are deduped **lowercased** (`declaration_order` used to test `name.lower() not in order` against a
    mixed-case list, so every repeat -- a super redeclaring a field, a local in a function body -- appended a
    second entry, and every rank built from the list kept the *last* one). The scan is `class_var_names`'s:
    depth-0 lines only, comments blanked, templates admitted.
    """
    key = cls.lower()
    if key in cache:
        return cache[key]
    order, seen, seen_names, cur = [], set(), set(), cls
    while cur and cur.lower() not in seen:
        seen.add(cur.lower())
        path = var_index.get(cur.lower())
        if path and os.path.isfile(path):
            for name, rest in class_var_names(open(path, encoding="latin-1").read()):
                for nm in [name] + re.findall(r"[A-Za-z_]\w*", rest):
                    if nm and nm.lower() not in seen_names:
                        seen_names.add(nm.lower())
                        order.append(nm)
        cur = supers.get(cur)
    cache[key] = order
    return order


def report_diff(shipped, enc, props):
    print("  shipped %d bytes, written %d bytes" % (len(shipped), len(enc)))
    n = min(len(shipped), len(enc))
    at = next((i for i in range(n) if shipped[i] != enc[i]), n)
    print("  first difference at %d: shipped %s / written %s"
          % (at, shipped[max(0, at - 8):at + 12].hex(" "), enc[max(0, at - 8):at + 12].hex(" ")))
    print("  shipped tags: %s" % ", ".join("%s:%s" % (p["name"], p["type"]) for p in props[:8]))


# ----------------------------------------------------------------------------------------------- self-test

def check(_args=None):
    """Dump-free: the codecs against known bytes, a text block typed by a fake package, and the refusals."""
    problems = []
    for value in list(range(-300, 300)) + [-1, -2, -127, -128, -16384, 16383, 16384, 70000]:
        enc = write_index(value)
        back, off = read_index(enc, 0)
        if back != value or off != len(enc):
            problems.append("index %d -> %r -> %d" % (value, enc, back))
    for value in [0, 1, 127, 128, 255, 256, 0x3EFF, 0x3F00, 0x7F80, 32767, 0x3FFFFF]:
        enc = write_array_index(value)
        back, off = read_array_index(enc, 0)
        if back != value or off != len(enc):
            problems.append("array index %d -> %r -> %d" % (value, enc, back))
    if size_class(4) != 2 or size_class(12) != 3 or size_class(100) != 5:
        problems.append("size class")
    if canonical_byte(13, 85) != 0x5D or canonical_byte(9, 85) != 0x59:
        problems.append("info byte")
    if fstring_layout("ab") != b"\x03ab\x00" or fstring_layout("") != b"\x00":
        problems.append("fstring")
    if encode_tag(5, 4, struct.pack("<f", 0.25), 4) != b"\x05\x24" + struct.pack("<f", 0.25):
        problems.append("tag float")
    if encode_tag(2, 3, b"", 0, type_byte=0x53 | 0x80) != b"\x02\xd3\x00":
        problems.append("tag bool")

    class Fake:
        names = [(n,) for n in ["None", "Health", "bHidden", "DrawScale", "Foo", "Bar", "Damage",
                                "Body", "Mesh", "Light", "Sound", "Core", "Min", "Max", "Range",
                                "Weight", "Tint", "Remote", "Local", "VoiceDesc", "Tone"]]
        data = b""

        def __init__(self):
            self.imports = [{"class": 10, "class_package": 11, "name": 4, "package": 0}]
            self.exports = []

        def name(self, i):
            return self.names[i][0]

        def class_name_of(self, e):
            return "Class"

    view = View(Fake())
    # The struct member declarations are the committed artifact; the self-test carries its own two-row copy so it
    # stays dump-free, which is what makes it a per-commit gate.
    ctx = {"enums": {"EDamageType": ["Dmg_None", "Dmg_Fire"]},
           "members": {("range", "min"): "float", ("range", "max"): "float"},
           "structs": {"range"}, "classes": {"material", "actor"}}
    kinds = {"Health": ("UIntProperty", "int"), "bHidden": ("UBoolProperty", "bool"),
             "DrawScale": ("UFloatProperty", "float"), "Damage": ("UByteProperty", "Actor.EDamageType"),
             "Light": ("UObjectProperty", "Actor"), "Foo": ("UArrayProperty", "array<float>")}
    enc, _notes = compile_text(ctx, view, ["Health=100", "bHidden=True", "DrawScale=0.25"], kinds.get)
    want = (encode_tag(1, 2, struct.pack("<i", 100), 4)
            + encode_tag(2, 3, b"", 0, type_byte=0xD3)
            + encode_tag(3, 4, struct.pack("<f", 0.25), 4)
            + write_index(0))
    if enc != want:
        problems.append("text block %r != %r" % (enc, want))
    enc, _n = compile_text(ctx, view, ["Damage=Dmg_Fire"], kinds.get)
    if enc != encode_tag(view.name("Damage")[0], 1, b"\x01", 1) + write_index(0):
        problems.append("enum byte %r" % enc)
    enc, _n = compile_text(ctx, view, ["Foo(0)=1.0", "Foo(1)=2.0"], kinds.get)
    if enc != encode_tag(4, 9, b"\x02" + struct.pack("<2f", 1.0, 2.0), 9) + write_index(0):
        problems.append("array %r" % enc)
    enc, _n = compile_text(ctx, view, ["Health(0)=7"], kinds.get)
    if enc != encode_tag(1, 2, struct.pack("<i", 7), 4, array_index=0) + write_index(0):
        problems.append("indexed scalar %r" % enc)
    enc, _n = compile_text(ctx, view, ["Light=Sound'Core.Foo'"], kinds.get)
    if enc != encode_tag(9, 5, write_index(-1), 1) + write_index(0):
        problems.append("object ref %r" % enc)
    enc, _n = compile_text(ctx, view, ["Foo(0)=None"], lambda n: ("UArrayProperty", "array<Material>"))
    if enc != encode_tag(4, 9, b"\x01\x00", 2) + write_index(0):
        problems.append("class-element array %r" % enc)
    # A `var` the merged tree declares and the shipped inventory lacks: the declaration types the tag
    # (`tree_var_meta`) and its name takes a pending index at the table's end, recorded in `pending` for the
    # writer to check its own append landed there (docs/L1_READINESS.md).
    pview = View(Fake())
    pview.pending_ok = {"probeval"}
    enc, _n = compile_text(ctx, pview, ["ProbeVal=7"], lambda n: ("UIntProperty", "int") if n == "ProbeVal" else None)
    if enc != encode_tag(21, 2, struct.pack("<i", 7), 4) + write_index(0):
        problems.append("pending name tag %r" % enc)
    if pview.pending != [("ProbeVal", 21)]:
        problems.append("pending names %r" % pview.pending)
    # A second class's added property takes the next slot at the table's end, not the one the first took:
    # `begin_class` keeps the package-wide counter and only resets the class's allowance.
    if pview.begin_class() != 1:
        problems.append("begin_class restarted the pending counter")
    pview.pending_ok = {"probetwo"}
    enc, _n = compile_text(ctx, pview, ["ProbeTwo=9"], lambda n: ("UIntProperty", "int") if n == "ProbeTwo" else None)
    if enc != encode_tag(22, 2, struct.pack("<i", 9), 4) + write_index(0):
        problems.append("second pending name tag %r" % enc)
    if pview.pending != [("ProbeVal", 21), ("ProbeTwo", 22)]:
        problems.append("pending names across classes %r" % pview.pending)
    # A `name` default value the table lacks takes a pending index after the added property's own name.
    pview.begin_class()
    pview.pending_ok = {"probename", "probefresh"}
    enc, _n = compile_text(ctx, pview, ["ProbeName=ProbeFresh"],
                           lambda n: ("UNameProperty", "name") if n == "ProbeName" else None)
    if enc != encode_tag(23, 6, write_index(24), 1) + write_index(0):
        problems.append("pending name-value tag %r" % enc)
    if pview.pending != [("ProbeVal", 21), ("ProbeTwo", 22), ("ProbeName", 23), ("ProbeFresh", 24)]:
        problems.append("pending name-value rows %r" % pview.pending)
    # A pending non-atomic struct type name beside the added property's name (`Range` in `UWindow`): the
    # struct name is not in the package's table, so both names take successive pending indices.
    sv = View(Fake())
    sv.pending_ok = {"proberange", "probestruct"}
    ctxs = dict(ctx)
    ctxs["structs"] = set(ctx["structs"]) | {"probestruct"}
    ctxs["members"] = dict(ctx["members"])
    ctxs["members"][("probestruct", "min")] = "float"
    ctxs["members"][("probestruct", "max")] = "float"
    enc, _n = compile_text(ctxs, sv, ["ProbeRange=(Min=1.0,Max=2.0)"],
                           lambda n: ("UStructProperty", "ProbeStruct") if n == "ProbeRange" else None)
    block_b = (encode_tag(12, 4, struct.pack("<f", 1.0), 4)
               + encode_tag(13, 4, struct.pack("<f", 2.0), 4) + write_index(0))
    want_s = encode_tag(21, 10, block_b, len(block_b), struct_idx=22) + write_index(0)
    if enc != want_s or sv.pending != [("ProbeRange", 21), ("ProbeStruct", 22)]:
        problems.append("pending struct name %r %r" % (enc, sv.pending))
    tm = tree_var_meta("class A;\nvar int ProbeVal;\nvar array<float> Arr;\nvar bool Flag;\n"
                       "var enum EDamageType Dmg;\nvar Range R;\nvar Actor Who;\n", ctx)
    want_tm = {"probeval": ("UIntProperty", "int"), "arr": ("UArrayProperty", "array<float>"),
               "flag": ("UBoolProperty", "bool"), "dmg": ("UByteProperty", "EDamageType"),
               "r": ("UStructProperty", "Range"), "who": ("UObjectProperty", "Actor")}
    if tm != want_tm:
        problems.append("tree_var_meta %r" % (tm,))
    # A delegate is `{class export, function name}`, not text: U18's shape, encoded from a name.
    view.outer = 3
    enc, _n = compile_text(ctx, view, ["Mesh=Body"], lambda n: ("UDelegateProperty", "delegate<OnClick>"))
    if enc != encode_tag(8, 7, write_index(3) + write_index(7), 2) + write_index(0):
        problems.append("delegate %r" % enc)
    try:
        compile_text(ctx, view, ["Mesh=Nobody"], lambda n: ("UDelegateProperty", "delegate<OnClick>"))
        problems.append("unknown delegate handler not refused")
    except Refused as exc:
        if exc.reason != "delegate-name":
            problems.append("delegate refusal %r" % exc.reason)
    view.outer = None
    block = (encode_tag(12, 4, struct.pack("<f", 1.0), 4)
             + encode_tag(13, 4, struct.pack("<f", 2.0), 4) + write_index(0))
    enc, _n = compile_text(ctx, view, ["Bar=(Min=1.0,Max=2.0)"],
                           lambda n: ("UStructProperty", "Engine.Range"))
    if enc != encode_tag(5, 10, block, len(block), struct_idx=14) + write_index(0):
        problems.append("tagged struct %r" % enc)
    try:
        compile_text(ctx, view, ["Bar=(Nope=1.0)"], lambda n: ("UStructProperty", "Engine.Range"))
        problems.append("unknown struct member not refused")
    except Refused as exc:
        if exc.reason != "struct-member":
            problems.append("struct member refusal %r" % exc.reason)
    try:
        compile_text(ctx, view, ["Nope=1"], lambda n: None)
        problems.append("undeclared not refused")
    except Refused as exc:
        if exc.reason != "undeclared":
            problems.append("undeclared refusal %r" % exc.reason)
    lines = ["Health=1", "Bar(1)=2.0", "Foo=(Min=1.0,Max=2.0)"]
    if apply_edit(lines, {"property": "health", "value": "7"}) != ["Health=7", "Bar(1)=2.0", "Foo=(Min=1.0,Max=2.0)"]:
        problems.append("apply_edit rewrite")
    both = apply_edit(apply_edit(lines, {"property": "Health", "value": "7"}),
                      {"property": "Foo", "value": "(Min=2.0,Max=3.0)"})
    if both != ["Health=7", "Bar(1)=2.0", "Foo=(Min=2.0,Max=3.0)"]:
        problems.append("apply_edit two edits %r" % both)
    try:
        apply_edit(lines, {"property": "Bar", "value": "3.0"})
        problems.append("apply_edit matched an indexed line")
    except Refused as exc:
        if exc.reason != "edit-property-absent":
            problems.append("apply_edit refusal %r" % exc.reason)
    # A dropped declaration's `@DROP` edit cuts its line (plain or indexed); a property the block does not
    # spell is refused by name, and a block that names the property is what the stage 4b hook tests.
    if apply_edit(lines, {"property": "health", "op": "drop"}) != ["Bar(1)=2.0", "Foo=(Min=1.0,Max=2.0)"]:
        problems.append("apply_edit drop %r" % apply_edit(lines, {"property": "health", "op": "drop"}))
    if apply_edit(["Foo(0)=1", "Foo(1)=2", "Health=1"], {"property": "Foo", "op": "drop"}) != ["Health=1"]:
        problems.append("apply_edit drop of an indexed property")
    try:
        apply_edit(lines, {"property": "Nope", "op": "drop"})
        problems.append("apply_edit drop of an absent property not refused")
    except Refused as exc:
        if exc.reason != "edit-property-absent":
            problems.append("apply_edit drop refusal %r" % exc.reason)
    if not (block_names("class A;\r\ndefaultproperties\r\n{\r\n\tHealth=1\r\n}\r\n", "Health")
            and not block_names("class A;\r\ndefaultproperties\r\n{\r\n\tHealth=1\r\n}\r\n", "Nope")
            and not block_names("class A;\r\n", "Health")):
        problems.append("block_names")
    # An edit naming a property the block does not spell at all appends the line last; the tag then compiles at
    # the end of the stream, and a name the closure does not declare is still refused (`undeclared`).
    if apply_edit(lines, {"property": "Other", "value": "5"}) != lines + ["Other=5"]:
        problems.append("apply_edit append %r" % apply_edit(lines, {"property": "Other", "value": "5"}))
    if apply_edit([], {"property": "Health", "value": "1"}) != ["Health=1"]:
        problems.append("apply_edit append to an empty block")
    if split_edit_property("Months(3)") != ("Months", 3) or split_edit_property("Months") != ("Months", None):
        problems.append("split_edit_property %r %r" % (split_edit_property("Months(3)"),
                                                       split_edit_property("Months")))
    ix = apply_edit(["Months(0)=January", "Months(3)=April"], {"property": "Months", "index": 3,
                                                               "value": "Apriltide"})
    if ix != ["Months(0)=January", "Months(3)=Apriltide"]:
        problems.append("apply_edit indexed rewrite %r" % ix)
    try:
        apply_edit(["Months(0)=January"], {"property": "Months", "index": 3, "value": "X"})
        problems.append("apply_edit indexed absent not refused")
    except Refused as exc:
        if exc.reason != "edit-index-absent":
            problems.append("apply_edit indexed refusal %r" % exc.reason)
    # A property the block does not spell at all has no earlier index to continue: its first element line is
    # inserted at its declaration rank (a newly added array var taking a default).
    added_ix = apply_edit(["Health=1"], {"property": "ProbeArr", "index": 0, "value": "3"},
                          order=["Health", "ProbeArr"])
    if added_ix != ["Health=1", "ProbeArr(0)=3"]:
        problems.append("apply_edit indexed append %r" % (added_ix,))
    try:
        apply_edit(["Health=1"], {"property": "Health", "index": 0, "value": "2"})
        problems.append("apply_edit index on an unindexed line not refused")
    except Refused as exc:
        if exc.reason != "edit-index-absent":
            problems.append("apply_edit index-on-plain refusal %r" % exc.reason)
    ord_lines = apply_edit(["B=1", "D=2"], {"property": "C", "value": "3"}, order=["A", "B", "C", "D"])
    if ord_lines != ["B=1", "C=3", "D=2"]:
        problems.append("insert_by_declaration rank %r" % ord_lines)
    if apply_edit(["B=1"], {"property": "C", "value": "3"}, order=["A", "B", "C"]) != ["B=1", "C=3"]:
        problems.append("insert_by_declaration last")
    if apply_edit(["B=1"], {"property": "Z", "value": "9"}, order=["A", "B"]) != ["B=1", "Z=9"]:
        problems.append("insert_by_declaration unknown rank")
    # A repeated name in the order takes its FIRST rank: `declaration_order` used to append repeats (it compared
    # a lowercased name against a mixed-case list) and the rank dict kept the last index, which read as nine
    # out-of-order blocks. `B`'s first rank is 1, so the line goes before `C`, not after it.
    if apply_edit(["A=1", "C=2"], {"property": "B", "value": "9"},
                  order=["A", "B", "C", "B"]) != ["A=1", "B=9", "C=2"]:
        problems.append("insert_by_declaration first occurrence %r"
                        % apply_edit(["A=1", "C=2"], {"property": "B", "value": "9"},
                                     order=["A", "B", "C", "B"]))
    # The order scan: a templated type is a type, a multi-line comma list behind a comment keeps its
    # continuation, and a `var` inside a `struct` or a function body is not a class property.
    scan = ("class Foo extends Bar;\n"
            "var() Class<FractalTexture> Class;\n"
            "enum EMode\n{\n\tM_One,\n};\n"
            "struct Sub\n{\n\tvar int Hidden;\n};\n"
            "var() EMode Width, Height;\n"
            "var() EMode MaterialBlendingOp,\t\t// first\n\t\t\tFrameBufferBlendingOp;\n"
            "function X()\n{\n\tvar int Local;\n\t// var int Commented;\n}\n")
    got_names = []
    for _n, _rest in class_var_names(scan):
        got_names.append(_n)
        got_names += re.findall(r"[A-Za-z_]\w*", _rest)
    if got_names != ["Class", "Width", "Height", "MaterialBlendingOp", "FrameBufferBlendingOp"]:
        problems.append("class_var_names scan %r" % got_names)
    import tempfile as _tempfile
    _d = _tempfile.mkdtemp()
    try:
        with open(os.path.join(_d, "bar.uc"), "w", encoding="latin-1") as fh:
            fh.write("class Bar extends Object;\nvar() int First;\nvar() int Second;\n")
        with open(os.path.join(_d, "foo.uc"), "w", encoding="latin-1") as fh:
            fh.write(scan)
        _idx = {"bar": os.path.join(_d, "bar.uc"), "foo": os.path.join(_d, "foo.uc")}
        _ord = declaration_order(_idx, {"Foo": "Bar"}, "Foo", {})
        if _ord != ["Class", "Width", "Height", "MaterialBlendingOp", "FrameBufferBlendingOp",
                    "First", "Second"]:
            problems.append("declaration_order chain %r" % _ord)
    finally:
        for _f in os.listdir(_d):
            os.remove(os.path.join(_d, _f))
        os.rmdir(_d)

    enc, _n = compile_text(ctx, view, ["DrawScale=0.25", "Health=9"], kinds.get)
    if enc != (encode_tag(3, 4, struct.pack("<f", 0.25), 4) + encode_tag(1, 2, struct.pack("<i", 9), 4)
               + write_index(0)):
        problems.append("appended line compiles last %r" % enc)
    try:
        compile_text(ctx, view, apply_edit([], {"property": "Nope", "value": "1"}), kinds.get)
        problems.append("appended undeclared property not refused")
    except Refused as exc:
        if exc.reason != "undeclared":
            problems.append("appended undeclared refusal %r" % exc.reason)
    pkgs, by_class = edit_index([{"package": "IpDrv", "class": "A", "property": "P", "value": "1"},
                                 {"package": "IpDrv", "class": "A", "property": "Q", "value": "2"},
                                 {"package": "StargateMenus", "class": "B", "property": "R", "value": "3"},
                                 {"package": "StargateMenus", "class": "B", "subobject": "Panel",
                                  "property": "S", "value": "4"}])
    if (pkgs != {"ipdrv", "stargatemenus"} or sorted(by_class) != [("ipdrv", "a"), ("stargatemenus", "b")]
            or [e["property"] for e in by_class[("ipdrv", "a")]] != ["P", "Q"]
            or [e.get("subobject") for e in by_class[("stargatemenus", "b")]] != [None, "Panel"]):
        problems.append("edit_index filter %r %r" % (sorted(pkgs), sorted(by_class)))
    top, subs = text_blocks("defaultproperties\n{\n A=1\n Begin Object Class=X Name=Panel\n B=2\n"
                            " End Object\n C=3\n}\n")
    if top != ["A=1", "C=3"] or subs != [("Panel", ["B=2"])]:
        problems.append("text_blocks %r %r" % (top, subs))
    # A class source carrying a `defaultproperties` block splits into the base text (its ScriptText payload) and
    # the block (its compiled defaults stream): the base is stable under a second split, and appending the block
    # to the base (the shape a source file carrying both has) splits back to the same base.
    _src = ("class Probe extends Actor;\r\nvar() int A;\r\n\r\n"
            "defaultproperties\r\n{\r\n\tA=1\r\n}\r\n")
    _base, _blk = split_source(_src)
    if _base != "class Probe extends Actor;\r\nvar() int A;\r\n\r\n" or not _blk.startswith("defaultproperties"):
        problems.append("split_source base %r block %r" % (_base, _blk))
    if split_source(_base) != (_base, None):
        problems.append("split_source a blockless source changed it")
    if split_source(_base + _blk) != (_base, _blk):
        problems.append("split_source did not split an appended block back to its base")
    if parse_block_edits(["IpDrv.MasterServerUplink=/tmp/b.uc", "Alpha.Beta=/tmp/c.uc"]) != {
            ("ipdrv", "masterserveruplink"): "/tmp/b.uc", ("alpha", "beta"): "/tmp/c.uc"}:
        problems.append("parse_block_edits %r" % (parse_block_edits(["IpDrv.MasterServerUplink=/tmp/b.uc"]),))
    if declared_id({"enums": {"EMsgTone": ["Low", "Mid"]}, "enums_ci": {"emsgtone": ["Low", "Mid"]}},
                   "actor.emsgtone") != (1, "actor.emsgtone"):
        problems.append("dotted enum member type")
    ctx_d = dict(ctx, declares=lambda subject, fn: fn != "Remote")
    view.outer = 3
    enc, _n = compile_text(ctx_d, view, ["Mesh=Remote"], lambda n: ("UDelegateProperty", "delegate<OnClick>"),
                           subject="GUIButton", container_index=9)
    if enc != encode_tag(8, 7, write_index(9) + write_index(17), 2) + write_index(0):
        problems.append("delegate container owner %r" % enc)
    enc, _n = compile_text(ctx_d, view, ["Mesh=Local"], lambda n: ("UDelegateProperty", "delegate<OnClick>"),
                           subject="GUIButton", container_index=9)
    if enc != encode_tag(8, 7, write_index(3) + write_index(18), 2) + write_index(0):
        problems.append("delegate subject owner %r" % enc)

    class DupPkg:
        names = [(n,) for n in ["None", "Panel"]]

        def __init__(self):
            self.imports = []
            self.exports = [{"index": 0, "name": 1, "outer": 3}, {"index": 1, "name": 1, "outer": 9}]

        def name(self, i):
            return self.names[i][0]

        def class_name_of(self, e):
            return "GUIButton"

    dv = View(DupPkg())
    dv.outer = 3
    dv.ref_outer = 9
    hit, _note = dv.ref("GUIButton", "", "Panel")
    if hit != 2:
        problems.append("ref_outer disambiguation %r" % hit)
    # The `--only` filter stage 4b takes in the change loop: either spelling selects the package, and a name the
    # directory does not carry is a refusal rather than a filter that matches nothing and exits 0.
    import shutil
    import tempfile
    o_tmp = tempfile.mkdtemp(prefix="sg1-defaults-only-")
    try:
        for fn in ("Alpha.u", "Beta.u"):
            open(os.path.join(o_tmp, fn), "w").close()
        if only_packages("Alpha,Alpha.u", o_tmp) != ({"alpha"}, []):
            problems.append("--only filter %r" % (only_packages("Alpha,Alpha.u", o_tmp),))
        if only_packages("Alpha,Gamma.u", o_tmp) != ({"alpha"}, ["gamma.u"]):
            problems.append("--only absent package %r" % (only_packages("Alpha,Gamma.u", o_tmp),))
        if only_packages("", o_tmp) != (None, []):
            problems.append("--only empty spec %r" % (only_packages("", o_tmp),))
    finally:
        shutil.rmtree(o_tmp, ignore_errors=True)
    for p in problems:
        print("FAIL uscript-defaults: %s" % p)
    if not problems:
        print("uscript-defaults --check: codecs, a three-tag block, an enum byte, an array, an indexed scalar, "
              "an object reference, an object-reference array, a tagged struct, a line rewrite and its "
              "class filter, subobject block parsing, a source/block split with block-edit parsing, a dotted "
              "enum member type, a container-bound delegate, "
              "ref_outer duplicate resolution, the --only filter, and three refusals")
    return 1 if problems else 0


# ----------------------------------------------------------------------------------------------- doc block

DOC_BEGIN = "<!-- generated:defaults-write -->"
DOC_END = "<!-- /generated -->"


def render_doc(csv_path):
    rows = list(csv.DictReader(open(csv_path, newline="")))
    total = collections.Counter()
    for r in rows:
        for k, v in r.items():
            if k != "package":
                total[k] += int(v)
    sub_total = total["sub_exact"] + total["sub_differ"] + total["sub_refused"] + total["sub_missing"]
    lines = [DOC_BEGIN, "",
             "**%d of %d located class blocks re-encode from their own parse; %d of %d compile from the rendered "
             "text, byte for byte; and %d of %d default subobject blocks compile from the same tree, byte for "
             "byte.**" % (total["identity_exact"], total["blocks"], total["text_exact"],
                            total["blocks"], total["sub_exact"], sub_total), "",
             "| | blocks |", "|---|---:|",
             "| located class blocks | %d |" % total["blocks"],
             "| identity: re-encoded from the parse | **%d exact** |" % total["identity_exact"],
             "| class text: compiled from the tree | **%d exact**, %d differ, %d refused |"
             % (total["text_exact"], total["text_differ"], total["text_refused"]),
             "| class blocks carrying a struct | %d |" % total["struct_blocks"],
             "| class blocks carrying an array | %d |" % total["array_blocks"],
             "| default subobject blocks | **%d exact** of %d (%d differ, %d refused, %d missing) |"
             % (total["sub_exact"], sub_total, total["sub_differ"], total["sub_refused"], total["sub_missing"]),
             "| class blocks added where the payload carried none | %d |" % total.get("added_blocks", 0),
             "", DOC_END]
    return "\n".join(lines)


def splice(text, block):
    if DOC_BEGIN in text:
        start = text.index(DOC_BEGIN)
        # The end marker is generic and a page carries several blocks, so it is the one *after* this begin.
        end = text.index(DOC_END, start) + len(DOC_END)
        return text[:start] + block + text[end:]
    return text.rstrip() + "\n\n" + block + "\n"


def write_doc(path, block):
    text = open(path, "r", encoding="utf-8").read()
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(splice(text, block))


def check_doc(path, block):
    text = open(path, "r", encoding="utf-8").read()
    if splice(text, block) != text:
        print("FAIL uscript-defaults: %s is stale; run with --write-doc" % path)
        return 1
    print("uscript-defaults --check-doc: %s matches the artifact" % path)
    return 0


# ----------------------------------------------------------------------------------------------- entry

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system", nargs="?", help="a System directory: every .u in it")
    ap.add_argument("--tree", help="the source tree stage 3/4 writes (<TREE>/<Package>/<Class>.uc)")
    ap.add_argument("--only", metavar="PKG", help="compile only these packages' blocks (comma separated, with "
                                                  "or without `.u`): the change loop's half, so one edited "
                                                  "package does not pay the whole corpus (a name the dump does "
                                                  "not carry is refused)")
    ap.add_argument("--write-dir", help="write a stream per compiled class here, plus manifest.csv")
    ap.add_argument("--edit", action="append",
                    help="Package.Class[.Subobject].Property=Value: rewrite one line before compiling "
                         "(repeatable)")
    ap.add_argument("--edits-file", metavar="PATH",
                    help="a file of Package.Class.Property=Value lines (one edit each, `#` comments)")
    ap.add_argument("--block-edit", action="append", metavar="PACKAGE.CLASS=BLOCKFILE",
                    help="compile that class's class `defaultproperties` block from BLOCKFILE instead of the tree's")
    ap.add_argument("--block-edits-file", metavar="PATH",
                    help="a file of Package.Class=BLOCKFILE lines (one block edit each, `#` comments)")
    ap.add_argument("--block-has", nargs=2, metavar=("FILE", "NAME"),
                    help="exit 0 when the file's defaultproperties block spells a line for NAME")
    ap.add_argument("--split-edit-source", nargs=3, metavar=("SRC", "BASE", "BLOCK"),
                    help="split SRC into the class source without its `defaultproperties` block (BASE) and the "
                         "block itself (BLOCK); prints `block` or `noblock`")
    ap.add_argument("-o", "--out", help="directory for defaults_write.csv")
    ap.add_argument("--show", help="print the first difference for this class")
    ap.add_argument("--rules", action="store_true", help="print the shipped tag-rule histogram")
    ap.add_argument("--order-stats", action="store_true",
                    help="score added lines' declaration-order rule over the shipped blocks (needs --tree)")
    ap.add_argument("--csv", help="the artifact to render the doc block from")
    ap.add_argument("--write-doc")
    ap.add_argument("--check-doc")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.block_has:
        bpath, bname = args.block_has
        try:
            with open(bpath, "r", encoding="latin-1", newline="") as fh:
                btext = fh.read()
        except OSError:
            print("no")
            return 1
        ok = block_names(btext, bname)
        print("yes" if ok else "no")
        return 0 if ok else 1
    if args.check:
        return check()
    if args.split_edit_source:
        src, basep, blockp = args.split_edit_source
        try:
            with open(src, "r", encoding="latin-1", newline="") as fh:
                text = fh.read()
            base, block = split_source(text)
        except (OSError, ValueError) as exc:
            print("FAIL uscript-defaults: --split-edit-source %s: %s" % (src, exc))
            return 2
        with open(basep, "w", encoding="latin-1", newline="") as fh:
            fh.write(base)
        with open(blockp, "w", encoding="latin-1", newline="") as fh:
            fh.write(block or "")
        print("block" if block is not None else "noblock")
        return 0
    if args.rules:
        rules(args.system)
        return 0
    if args.order_stats:
        if not args.tree:
            ap.error("--order-stats needs --tree (the merged source tree)")
        order_stats(args.system, args.tree)
        return 0
    if args.write_doc or args.check_doc:
        # The block is a rendering of the committed artifact, so the gate is dump-free: `make ci` compares what
        # `inventory/defaults_write.csv` records with what the page says, and only a sweep needs the packages.
        if not args.csv:
            ap.error("--write-doc/--check-doc need --csv (the committed artifact)")
        block = render_doc(args.csv)
        if args.write_doc:
            write_doc(args.write_doc, block)
            print("wrote %s" % args.write_doc)
        if args.check_doc:
            return check_doc(args.check_doc, block)
        return 0
    if not args.system:
        ap.error("a System directory is required")
    specs = list(args.edit or [])
    if args.edits_file:
        with open(args.edits_file, encoding="utf-8") as fh:
            specs += [ln.strip() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    edits = []
    for spec in specs:
        m4 = re.match(r"^(\w+)\.(\w+)\.(\w+)\.([A-Za-z_]\w*(?:\(\d+\))?)=(.*)$", spec, re.S)
        if m4:
            prop, idx = split_edit_property(m4.group(4))
            drop = m4.group(5).strip() == DROP_MARK
            edits.append({"package": m4.group(1), "class": m4.group(2), "subobject": m4.group(3),
                          "property": prop, "index": idx, "value": None if drop else m4.group(5),
                          "op": "drop" if drop else None})
            continue
        m = re.match(r"^(\w+)\.(\w+)\.([A-Za-z_]\w*(?:\(\d+\))?)=(.*)$", spec, re.S)
        if not m:
            ap.error("--edit wants Package.Class[.Subobject].Property[(Index)]=Value")
        prop, idx = split_edit_property(m.group(3))
        drop = m.group(4).strip() == DROP_MARK
        edits.append({"package": m.group(1), "class": m.group(2), "property": prop, "index": idx,
                      "value": None if drop else m.group(4), "op": "drop" if drop else None})
    only = None
    if args.only:
        only, missing = only_packages(args.only, args.system)
        if missing:
            print("FAIL uscript-defaults: --only names no package present in the dump: %s" % ", ".join(missing))
            return 2
    block_specs = list(args.block_edit or [])
    if args.block_edits_file:
        with open(args.block_edits_file, encoding="utf-8") as fh:
            block_specs += [ln.strip() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    try:
        block_edits = parse_block_edits(block_specs)
    except ValueError as exc:
        print("FAIL uscript-defaults: %s" % exc)
        return 2
    if block_edits and not args.tree:
        print("FAIL uscript-defaults: a block edit needs --tree (its declarations come from the tree)")
        return 2
    _rows, tot, _reasons = sweep(args.system, tree=args.tree, write_dir=args.write_dir, edits=edits,
                                 outdir=args.out, show=args.show, only=only, block_edits=block_edits)
    problems = tot.get("edit_problems") or []
    for why in problems:
        print("FAIL uscript-defaults: %s" % why)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main() or 0)
