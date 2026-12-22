#!/usr/bin/env python3
"""Which native bodies do the same as their UT2004 3236 counterpart, shown path by path (PLAN 4.8, docs/systems/FORK_NATIVE.md).

tools/stock-native-diff.py compares constants and tools/stock-field-diff.py compares fields. This runs both bodies over symbols
(tools/symbolic-body.py) and compares what a caller can see: conditions, stores, calls with their arguments, the result. What the
builds may differ in is translated: a field by its property name, a method slot by the aligned class tables, an address or a
called function by one partner that it keeps through the body.

Verdicts: `same` (every path equal), `same, two rounds` (loops compared for their first two rounds), `not shown` (with the reason:
the bodies come out unequal, or an instruction or stack the executor does not do). `not shown` is no evidence of a change: the two
compilers inline differently. `same, other layout`: equal once an array element has another size, or a member or method slot that the
class tables do not know stands elsewhere. Each has one partner in all bodies of its class (stock_logic_layout.csv); a body that
contradicts the others proves nothing.

Two things that are in every build's way are taken out: the source path and line of an assertion, and the read counter that the
game has in front of each archive read.

A body that is the same calls the same functions, so a call to a body without a partner gives it one; the new pair is compared
too, until nothing new turns up. A link is kept when no other proven body contradicts it, on either side. It names the body
when the stock function has a name of its own that the map does not use yet.

Controls, in stock_logic_control.csv: each body against the next paired function of its class; the pairs whose constants differ,
which must not come out the same; and the links with every known partner hidden, against the partners they should find.

    stock-logic-match.py --xbe DUMP/default.xbe --system DUMP/System --build DIR -o inventory --write-doc [--apply]
    stock-logic-match.py --check | --check-doc
"""
import argparse
import collections
import importlib.util
import multiprocessing
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fd = _module("stock_field_diff", "stock-field-diff.py")
sy = _module("symbolic_body", "symbolic-body.py")
cl, sn, bn, lv = fd.cl, fd.sn, fd.bn, fd.lv

DOC = os.path.join(ROOT, "docs", "systems", "FORK_NATIVE.md")
MARK = ("<!-- generated:stock-logic-match -->", "<!-- /generated:stock-logic-match -->")
RESIZED = "same, other layout"
VERDICTS = ("same", "same, two rounds", RESIZED, "not shown")
FIELDS = ["address", "name", "paired_by", "by_constants", "by_fields", "verdict", "reason", "steps"]
LINK_FIELDS = ["address", "known_as", "stock", "name", "called_from", "bodies", "verdict"]
LAYOUT_FIELDS = ["kind", "class", "game", "stock", "bodies", "seen_in"]
CONTROL_FIELDS = ["control", "right", "wrong", "not_shown"]
SHORT, OPENED = 16, 60
FTOL2 = bytes.fromhex("558bec83ec2083e4f0d9c0d9542418df7c2410")      # the compiler's float conversion                  # instructions of a callee that is run in place
SHL64 = ("cmp cl,0x40", "cmp cl,0x20", "shld edx,eax,cl")      # the first of the compiler's 64-bit shift
MMX_COPY = bytes.fromhex("558bec535657833d")     # Core's memcpy for processors with MMX; the game copies in place
HEADER = 40                 # bytes of UObject before the first property of a class


def ret_bytes(insns):
    found = {int(a or "0", 16) for o, a, _t, _b in insns if o == "ret"}
    return next(iter(found)) if len(found) == 1 else None


def as_float(raw):
    """A double as the float it came from, or None."""
    v = struct.unpack("<d", raw)[0]
    try:
        f = struct.pack("<f", v)
    except OverflowError:
        return None
    return struct.unpack("<I", f)[0] if struct.unpack("<f", f)[0] == v or abs(struct.unpack("<f", f)[0] - v) <= abs(v) * 1e-7 else None


class Build:
    """What the executor asks about one build; subclassed for the image and for a set of DLLs."""
    own_pops = hint = None
    opened = frozenset()

    def open(self, target):
        body = self.bodies.get(target[1]) if target[1] in self.opened else None
        return body if body and len(body) <= OPENED else None

    def inside(self, target):
        self.here = target[1] if target else self.root

    def value_of(self, raw, width):
        return as_float(raw) if width == 8 else int.from_bytes(raw, "little")

    def pops(self, target):
        return self.ret.get(target[1]) if isinstance(target, tuple) and target[0] == "f" else None

    def short(self, target):
        """A body of a few instructions without a call or a jump: both builds run it in place."""
        va = target[1]
        if self.library(va):
            return None
        if va not in self.small:
            b = self.bodies.get(va) if not isinstance(va, str) else None
            self.small[va] = b if b and len(b) <= SHORT and b[-1][0] == "ret" and not any(
                o in ("call", "ret") or o[0] == "j" or o.startswith("cmov") for o, _a, _t, _b in b[:-1]) else None
        return self.small[va]

    def library(self, _va):
        """The other build imports the C library, so its functions stay calls."""
        return False

    def intrinsic(self, target):
        """The compiler's conversion helper: takes the x87 top, returns an integer."""
        if target[1] in ("_ftol", "_ftol2") or self.code(target[1])[:len(FTOL2)] == FTOL2:
            return "f2i"
        b = self.bodies.get(target[1]) if not isinstance(target[1], str) else None
        if b and tuple("%s %s" % x[:2] for x in b[:6] if x[0] in ("cmp", "shld")) == SHL64:
            return "shl64"
        return "f2i" if b and len(b) < 60 and any(o == "fistp" and "QWORD" in a for o, a, _t, _b in b) and \
            not any(o == "fld" and "[ebp+" in a or o == "call" for o, a, _t, _b in b) else None

    def follow(self, va):
        for _ in range(4):
            body = self.bodies.get(va)
            if not body or body[0][0] != "jmp" or len(body) != 1 or not fd.HEX.match(body[0][1]):
                return va
            va = (int(body[0][1], 16) - body[0][3] + va) & 0xffffffff
        return va


def without_counter(body):
    """A body without the game's own read counter (docs/systems/FORK_NATIVE.md): `Read += n; if (Read & 0xffff) LoadingBar();`, which
    stands in front of each archive read and would hide everything behind it."""
    i = next((k for k, (o, a, _t, _b) in enumerate(body) if (o, a) == ("test", "eax,0xffff")), None)
    if i is None:
        return body
    load = next((k for k in range(i - 1, -1, -1) if body[k][0] == "mov" and re.match(r"^eax,ds:0x", body[k][1])), None)
    add = next((k for k in range(i - 1, -1, -1) if body[k][0] == "add" and body[k][1].startswith("eax,")), None)
    if None in (load, add):
        return body
    counter = body[load][1].split(",")[1]
    store = next((k for k in range(i + 1, len(body)) if body[k][:2] == ("mov", counter + ",eax")), None)
    jump = next((k for k in range(i + 1, len(body)) if body[k][0] == "je"), None)
    if None in (store, jump) or body[jump + 1][0] != "call":
        return body
    gone = {load, add, i, store, jump, jump + 1}
    return [x for k, x in enumerate(body) if k not in gone]


class Image(Build):
    def library(self, va):
        return self.names.get(va, "").startswith("_")

    def code(self, _va):
        return b""

    def __init__(self, side, xbe):
        self.tree, self.bodies, self.names, self.xbe = side.tree, side.bodies, side.names, xbe
        self.bodies = {va: without_counter(b) for va, b in side.bodies.items()}
        self.ret = {va: ret_bytes(b) for va, b in self.bodies.items()}
        self.memo, self.small = {}, {}
        self.statics = self.class_globals()

    def class_globals(self):
        """The globals that hold a class object. The game fills each at first use, `if (!G) { G = make(package); link(); }`, where
        a DLL has the object itself, so reading one is the class."""
        fills, stores = set(), collections.Counter()
        for body in self.bodies.values():
            for i, (op, args, _at, _base) in enumerate(body):
                m = re.match(r"^(?:DWORD PTR )?ds:0x([0-9a-f]+),", args) if op == "mov" else None
                if not m:
                    continue
                g = int(m.group(1), 16)
                stores[g] += 1
                before = [x for x in body[max(0, i - 4):i] if x[0] in ("call", "push")]
                if args.endswith(",eax") and [x[0] for x in before[-2:]] == ["push", "call"] and fd.HEX.match(before[-2][1]) \
                        and self.is_text(int(before[-2][1], 16)) and any(x[0] == "call" for x in body[i + 1:i + 3]):
                    stores[g] -= 1
                    fills.add(g)
        return {g for g in fills if not stores[g]}

    def view(self, va, hint=None):
        self.here = self.root = va
        self.own_pops = hint if self.ret.get(va) is None else self.ret[va]
        return self

    def enter(self, _target):
        return None

    def leave(self, _kept):
        pass

    def section(self, va):
        return next((s for s in self.xbe.sections if s.contains(va)), None)

    def number(self, n):
        if n < 0x11000 or n > 0x2000000:
            return n
        if n not in self.memo:
            s = self.section(n)
            text = None
            if s is not None and s.name != ".text":
                text = sn.string_at(self.xbe.read_va(n, min(400, s.va + s.vsize - n)) or b"")
            self.memo[n] = n if s is None else ("s", text) if text else ("g", None, n)
        return self.memo[n]

    def is_text(self, n):
        v = self.number(n)
        return isinstance(v, tuple) and v[0] == "s"

    def read(self, addr, width):
        if addr[0] != "g":
            return None
        if addr[2] in self.statics and width == 4:
            return addr
        s = self.section(addr[2])
        if s is None or "rdata" not in s.name:
            return None
        return self.value_of(self.xbe.read_va(addr[2], width), width)

    def callee(self, text, insn):
        va = self.follow((text - insn[3] + self.here) & 0xffffffff)
        return ("f", va), self.ret.get(va)

    def function(self, v):
        if isinstance(v, int):  # a path that calls a constant, such as a null pointer
            return ("const", v)
        return ("f", self.follow(v[2])) if v[0] == "g" and v[2] in self.bodies else v


class Stock(Build):
    def code(self, va):
        return b"" if isinstance(va, str) else bytes(self.dlls[va >> 28].mem[va & 0xfffffff:(va & 0xfffffff) + len(FTOL2)])

    def inside(self, target):
        super().inside(target)
        self.module, self.dll = self.here >> 28, self.dlls[self.here >> 28]

    def __init__(self, directory):
        self.side, self.places = fd.stock_side(directory)
        self.tree, self.bodies = self.side.tree, self.side.bodies
        self.dlls, self.symbols, self.exported, self.memo, self.slots = {}, {}, {}, {}, {}
        self.small = {}
        for i, m in enumerate(sn.MODULES):
            dll = lv.Runtime(os.path.join(directory, m + ".dll"), m)
            shift = (i + 1) << 28
            self.dlls[i + 1] = dll
            self.symbols.update({shift + rva: s for rva, s in dll.symbol.items()})
            for rva, s in dll.exports.items():
                self.exported[s] = shift + dll.jump.get(rva, rva) if dll.lo <= rva < dll.hi else None
            with open(os.path.join(directory, m + ".dll"), "rb") as fh:
                raw = fh.read()
            pe = struct.unpack_from("<I", raw, 0x3C)[0]
            count, opt = struct.unpack_from("<H", raw, pe + 6)[0], struct.unpack_from("<H", raw, pe + 20)[0]
            self.slots[i + 1] = [struct.unpack_from("<8sII", raw, pe + 24 + opt + 40 * k) for k in range(count)]
        self.ret = {va: ret_bytes(b) for va, b in self.bodies.items()}

    def enter(self, target):
        kept = self.module, self.dll
        self.module, self.dll = target[1] >> 28, self.dlls[target[1] >> 28]
        return kept

    def leave(self, kept):
        self.module, self.dll = kept

    def view(self, va, _hint=None):
        self.here = self.root = va
        self.own_pops = self.ret.get(va)
        self.module = va >> 28
        self.dll = self.dlls[self.module]
        return self

    def section(self, rva):
        return next((n.rstrip(b"\0") for n, size, at in self.slots[self.module] if at <= rva < at + size), None)

    def number(self, n):
        rva = n - self.dll.base
        if not 0x1000 <= rva < len(self.dll.mem):
            return n
        key = self.module, n
        if key not in self.memo:
            text = sn.string_at(self.dll.mem[rva:rva + 400]) if not self.dll.lo <= rva < self.dll.hi and n not in self.dll.imports else None
            symbol = self.dll.exports.get(rva)
            self.memo[key] = ("s", text) if text else ("g", symbol, 0) if symbol and not self.dll.lo <= rva < self.dll.hi else ("g", self.module, n)
        return self.memo[key]

    def read(self, addr, width):
        if addr[0] != "g" or not isinstance(addr[1], int):
            return None
        if addr[2] in self.dll.imports:
            return ("g", self.dll.imports[addr[2]], 0)
        rva = addr[2] - self.dll.base
        return self.value_of(self.dll.mem[rva:rva + width], width) if self.section(rva) == b".rdata" else None

    def named(self, symbol):
        va = self.exported.get(symbol)
        return self.through(va) if va else symbol

    def through(self, va):
        """Past a jump to a body or to an import."""
        va = self.follow(va)
        body, dll = self.bodies.get(va), self.dlls.get(va >> 28)
        if not body and dll and bytes(dll.mem[(va & 0xfffffff):(va & 0xfffffff) + len(MMX_COPY)]) == MMX_COPY:
            return "memcpy"
        m = re.match(r"^DWORD PTR ds:0x([0-9a-f]+)$", body[0][1]) if body and body[0][0] == "jmp" else None
        raw = dll.mem[(va & 0xfffffff):(va & 0xfffffff) + 6] if not body else b""
        if m or raw[:2] == b"\xff\x25":
            at = int(m.group(1), 16) if m else int.from_bytes(raw[2:], "little")
            return self.named(dll.imports[at]) if at in dll.imports else "import %x" % at
        return va

    def callee(self, text, insn):
        va = self.through((text - insn[3] + self.here) & 0xffffffff)
        return ("f", va), self.ret.get(va)

    def function(self, v):
        if isinstance(v, int):  # a path that calls a constant, such as a null pointer
            return ("const", v)
        if v[0] == "g" and isinstance(v[1], str) and v[2] == 0:
            return ("f", self.named(v[1]))
        if v[0] == "g" and v[1] == self.module:
            va = (self.module << 28) + v[2] - self.dll.base
            if va in self.bodies:
                return ("f", self.through(va))
        return v

def returns(symbol):
    """The kind of result a decorated method or function name declares."""
    m = re.search(r"@@(?:[A-Z][AB][EBCF]?|[A-Z]A|S[AG]|Y[AG])(.*)$", symbol or "")
    if not m:
        return "word"
    t = m.group(1)
    return "void" if t.startswith("X") else "float" if t[:1] in ("M", "N") else "byte" if t.startswith(("_N", "E", "D", "C")) else "word"


def parameters(symbol):
    """{argument word: class name} for the object pointers a decorated name lists, up to the first type of unknown size."""
    m = re.search(r"@@(?:[A-Z][AB][EBCF]|S[AG]|Y[AG])(.*)$", symbol or "")
    if not m:
        return {}
    t, out, word, seen, first = m.group(1), {}, 0, [], True
    one = re.compile(r"_N|[HIJKMEDCGF]|X|\?A[AB]?|[PAQ][AB][VU](\w+)@@|[PAQ][AB](?:[HIJKMEDCGFX]|_N|P[AB][VU]?\w*@@)|W4\w+@@|\d")
    while t:
        n = one.match(t)
        if not n or t[0] in "Z@":
            break
        token = n.group(0)
        t = t[n.end():]
        if token.startswith("?"):
            continue
        name = n.group(1)
        if token.isdigit():
            if int(token) >= len(seen):
                break
            name = seen[int(token)]
        elif len(token) > 1 and not first:
            seen.append(name)
        if first:
            first = False
            if token == "N":
                pass
            continue
        if token == "X":
            break
        if name:
            out[word] = name
        word += 1
    return out


class Rules:
    def __init__(self, image, stock, partner, slots):
        self.sides, self.partner, self.slots = (image, stock), partner, slots
        self.back = {b: a for a, b in partner.items()}
        self.keys = None, None
        self.assumed, self.assumed_bits = self.moves()
        self.arguments, self.family, self.labels = {}, {}, {}
        self.by_hand = image.tree.by_hand() | stock.tree.by_hand()     # the script does not say where their members are
        self.union = collections.defaultdict(set)
        for (_c, a), found in slots.items():
            self.union[a] |= found

    def moves(self):
        """Offsets that hold the same property of some class in both builds, for objects whose class is unknown."""
        a, b = (s.tree for s in self.sides)
        words, bits = set(), set()
        for name, key in a.classes.items():
            if name not in b.classes:
                continue
            there = {f.name.lower(): f for f in b.layout(b.classes[name])[1]}
            for f in a.layout(key)[1]:
                g = there.get(f.name.lower())
                if g and g.kind == f.kind:
                    if f.mask:
                        bits.add((8 * f.offset + f.mask.bit_length() - 1, 8 * g.offset + g.mask.bit_length() - 1))
                    words.update((f.offset + k, g.offset + k) for k in range(min(f.bytes, g.bytes, 48)))
        return words, bits

    def kind(self, side, e):
        """The class of an object: its key in the class tables, or the name of a class only the C++ code has."""
        if e == ("this",):
            return self.keys[side]
        if isinstance(e, tuple) and e[0] == "arg":
            name = self.arguments.get(e[1], "")
            return (self.sides[side].tree.classes.get(name[1:].lower()) or name) if name[:1] in ("A", "U") else None
        if isinstance(e, tuple) and e[0] == "ld" and e[2] == 4:
            base, at = sy.Unifier.split(e[1])
            key = self.kind(side, base)
            if isinstance(key, tuple):
                tree = self.sides[side].tree
                f = tree.at(key, at)
                if f and f[0].kind == "Object" and f[0].offset == at and f[0].ref in tree.classes:
                    return tree.classes[f[0].ref]
            elif isinstance(key, str) and at == 40 and key.endswith(("Channel", "Download")):
                return "UNetConnection"            # UChannel::Init and UDownload::ReceiveFile keep their argument there
        return None

    def class_name(self, key):
        if not self.labels:
            self.labels = {k: n for n, k in self.sides[0].tree.classes.items()}
        return self.labels[key]

    def offset(self, ca, cb, a, b, _width):
        if isinstance(ca, str) and isinstance(cb, str) and min(a, b) >= HEADER:
            return a == b or (a, b) in self.assumed or (ca,)
        if isinstance(ca, tuple) and isinstance(cb, tuple) and a >= HEADER and b >= HEADER:
            ta, tb = self.sides[0].tree, self.sides[1].tree
            fa, fb = ta.at(ca, a), tb.at(cb, b)
            if fa and fb:
                if any(x.name.lower() == y.name.lower() and a - x.offset == b - y.offset for x in fa for y in fb):
                    return True
            if (fa or fb) and self.class_name(ca) not in self.by_hand:
                return False
            return a - ta.layout(ca)[0] == b - tb.layout(cb)[0] or (self.class_name(ca),)
        return a == b or (a, b) in self.assumed

    def bit(self, ca, cb, a, b):
        if isinstance(ca, tuple) and isinstance(cb, tuple):
            fa, fb = self.sides[0].tree.at(ca, a // 8), self.sides[1].tree.at(cb, b // 8)
            if fa and fb and fa[0].kind == "Bool" == fb[0].kind:
                na = {f.name.lower() for f in fa if f.mask == 1 << a - 8 * f.offset}
                return bool(na & {f.name.lower() for f in fb if f.mask == 1 << b - 8 * f.offset})
        return a == b or (a, b) in self.assumed_bits

    def line(self, key):
        """The slots known for a class: of its parents, and of every class below it up to the slots they share."""
        if key not in self.family:
            tree, top, parents = self.sides[0].tree, key, set()
            while key:
                parents.add(key)
                key = tree.layout(key)[2]
            found = collections.defaultdict(set)
            for (name, slot), stock in self.slots.items():
                k = tree.classes.get(name)
                walk = k
                while walk and walk != top:
                    walk = tree.layout(walk)[2]
                if k in parents or walk == top:
                    found[slot] |= stock
            self.family[top] = found
            return found
        return self.family[key]

    def slot(self, ca, _cb, a, b):
        known = self.line(ca) if isinstance(ca, tuple) else {}
        if a in known:
            return b in known[a]
        if b in self.union[a] if a in self.union else a == b:
            return True
        return (ca if isinstance(ca, str) else self.class_name(ca), "slot") if ca else False

    def target(self, a, b):
        a, b = a[1], b[1]
        if isinstance(a, str):
            return a == b
        if a in self.partner or b in self.back:
            return self.partner.get(a) == b
        return True

    def globals(self, a, b, bound):
        if a[0] == "s":
            return a[1] == b[1]
        key, base = ((b[1], None), a[2] - b[2]) if isinstance(b[1], str) else ((b[1], b[2]), a[2])
        # one address, one partner, both ways
        return bound.setdefault(key, base) == base and bound.setdefault(("back", a[2]), b) == b

    def plain(self, a, b):
        if a[0] == "f" and isinstance(a[1], str):
            return True
        symbol = b[1] if b[0] == "f" and isinstance(b[1], str) else self.sides[1].symbols.get(b[1], "") if b[0] == "f" else ""
        return bool(symbol) and ("@@Y" in symbol or "@@S" in symbol or "@@" not in symbol)


def slot_pairs():
    """{(game class, slot): {stock slot}} from the aligned class tables."""
    out = collections.defaultdict(set)
    for r in lv.read_csv(os.path.join(ROOT, "inventory", "lineage_ut2004_names.csv")):
        if r["rule"] == "class table" and float(r["posterior"] or 0) >= 0.99 and r["runtime_slot"]:
            out[r["class"].lower(), int(r["slot"])].add(int(r["runtime_slot"]))
    return out


def ends(tree):
    """The argument bytes the first path of a tree removes."""
    while tree[0] in ("if", "call"):
        tree = tree[2] if tree[0] == "if" else tree[7]
    return tree[3] if tree[0] == "end" and tree[3] != "as given" else None


class Matcher:
    def __init__(self, image, stock, partner, slots):
        self.image, self.stock, self.rules = image, stock, Rules(image, stock, partner, slots)
        self.trees, self.last = {}, {}

    def tree(self, build, va, hint=None, rounds=sy.ROUNDS):
        key = build is self.image, va, hint, build.opened, rounds
        if key not in self.trees:
            try:
                self.trees[key] = sy.Machine(build.bodies[va], build.view(va, hint), rounds).tree()
            except (sy.Unsupported, RecursionError) as e:
                self.trees[key] = "%s" % (e if isinstance(e, sy.Unsupported) else "too deep")
        return self.trees[key]

    def __call__(self, va, place, name):
        """Compare as they are; if that fails, again with the functions opened that only one of the two calls."""
        self.image.opened = self.stock.opened = frozenset()
        first = _v, why, _u = self.compare(va, place, name)
        if why != "unequal":
            return first
        kept = self.last[va]
        for sides in ((1, 1), (1, 0), (0, 1)):         # on both sides, or on one where the other cannot be followed
            self.image.opened = self.stock.opened = frozenset()
            self.last[va] = kept
            for _ in range(3):
                a, b = called(self.last[va]), called(self.tree(self.stock, place))
                left, right = self.image.opened, self.stock.opened
                if sides[0]:
                    left = left | {x for x in a if not isinstance(x, str) and self.rules.partner.get(x) not in b}
                if sides[1]:
                    right = right | {x for x in b if not isinstance(x, str) and self.rules.back.get(x) not in a}
                if (left, right) == (self.image.opened, self.stock.opened):
                    break
                self.image.opened, self.stock.opened = left, right
                again = self.compare(va, place, name)
                if again[0] != "not shown":
                    return again
                if again[1] != "unequal":
                    break
        self.last[va] = kept
        self.image.opened = self.stock.opened = frozenset()
        return first

    def compare(self, va, place, name):
        """One compiler tests a loop at its end, the other at its start, so a round more on one side may be the same."""
        first = self.once(va, place, name)
        if first[1] != "unequal":
            return first
        kept = self.last[va]
        for more in ((1, 0), (0, 1)) if has_cut(kept) or has_cut(self.tree(self.stock, place)) else ():
            again = self.once(va, place, name, *more)
            if again[0] != "not shown":
                return again
        self.last[va] = kept
        return first

    def once(self, va, place, name, more_a=0, more_b=0):
        b = self.tree(self.stock, place, None, sy.ROUNDS + more_b)
        # a body that ends in a jump takes its argument bytes from the function it jumps to
        pops = self.stock.ret.get(place)
        a = self.last[va] = self.tree(self.image, va, ends(b) if pops is None and not isinstance(b, str) else pops, sy.ROUNDS + more_a)
        if isinstance(a, str) or isinstance(b, str):
            return "not shown", "game: " + a if isinstance(a, str) else "3236: " + b, None
        own = name.split("_")[0] if name[:1] in ("A", "U") else None
        self.rules.keys = tuple(fd.class_of(name, t) or own for t in (self.image.tree, self.stock.tree))
        self.rules.arguments = parameters(self.stock.symbols.get(place))
        u = sy.Unifier(self.rules, returns(self.stock.symbols.get(place)))
        if not u.tree(a, b):
            u = sy.Unifier(self.rules, u.returns, resized=True)
            if not u.tree(a, b):
                return "not shown", "unequal", None
            return RESIZED, "", u
        if u.cut and steps(a) < 3:
            return "not shown", "too many paths", None
        return "same, two rounds" if u.cut else "same", "", u


def called(tree):
    """The functions a tree calls by address."""
    out, todo = set(), [tree]
    while todo:
        t = todo.pop()
        while t[0] in ("if", "call"):
            if t[0] == "if":
                todo.append(t[2])
                t = t[3]
            else:
                if t[1][0] == "f":
                    out.add(t[1][1])
                t = t[7]
    return out


def has_cut(tree):
    while tree[0] in ("if", "call"):
        if tree[0] == "if" and has_cut(tree[2]):
            return True
        tree = tree[3] if tree[0] == "if" else tree[7]
    return tree[0] == "cut"


def steps(tree):
    """Conditions, calls, stores and results a comparison covers."""
    n = 0
    while tree[0] in ("if", "call"):
        if tree[0] == "if":
            n += 1 + steps(tree[2])
            tree = tree[3]
        else:
            n += 1 + len(tree[5])
            tree = tree[7]
    return n + (len(tree[4]) + 1 if tree[0] == "end" else 0)


MATCHER = None
REASONS = (("unequal", "unequal"), ("too many paths", "too many paths"), ("switch", "switch"), ("esp", "stack not followed"),
           ("guess", "stack not followed"), ("tail call", "stack not followed"), ("stack", "stack not followed"))


def reason(text):
    return next((v for k, v in REASONS if k in text), "instruction not modelled") if text else ""


def moves(u):
    """{(kind, class, place in the game): place in stock} a proof needed: element sizes, members and method slots."""
    out = {}
    for k, z in (u.sizes if u else {}).items():
        kind, cls, at = ("element size", "", k) if isinstance(k, int) else ("member", k[0], k[1]) if len(k) == 2 else ("slot", k[0], k[2])
        if at != z:
            out[kind, cls.lstrip("UA") if cls[:1].isupper() else cls, at] = z
    return out


def _job(job):
    va, place, name = job
    v, why, u = MATCHER(va, place, name)
    a = MATCHER.last[va]
    MATCHER.trees.clear()
    return v, why, dict(u.targets) if u else {}, moves(u), steps(a) if v != "not shown" else ""


def run(matcher, jobs):
    """Compare many pairs at once: [(verdict, reason, targets, moves, steps)]."""
    global MATCHER
    MATCHER = matcher
    with multiprocessing.get_context("fork").Pool() as pool:
        return pool.map(_job, jobs, chunksize=4)


def contradicted(results):
    """The bodies whose proof puts a member or slot elsewhere than the others of its class do."""
    seen = collections.defaultdict(lambda: collections.defaultdict(set))
    for va, r in results.items():
        for (kind, cls, at), z in r[3].items():
            if kind != "element size":
                seen[kind, cls, at][z].add(va)
                seen[kind, cls, "back", z][at].add(va)
    return {va for found in seen.values() if len(found) > 1 for vas in found.values() for va in vas}


def link(matcher, pairs, hidden=False):
    """Compare, collect the functions proven bodies call, pair them, and compare those, until nothing is new.

    Answers (results {address: (verdict, reason, targets, moves, steps)}, links {address: (stock key, [callers])}, dropped addresses)."""
    known = {} if hidden else dict(pairs)
    matcher.rules.partner, matcher.rules.back = known, {b: a for a, b in known.items()}
    names = dict(pairs)
    results, seen, todo = {}, collections.defaultdict(lambda: collections.defaultdict(list)), sorted(pairs)
    while todo:
        found = run(matcher, [(va, names[va], matcher.name_of(names[va])) for va in todo])
        results.update({va: (v, reason(why)) + rest for va, (v, why, *rest) in zip(todo, found) for rest in [tuple(rest)]})
        for va in contradicted(results):
            results[va] = "not shown", "layout contradicted", {}, {}, ""
        for va in todo:
            for a, b in results[va][2].items():
                if not isinstance(a[1], str):
                    seen[a[1]][b[1]].append(va)
        claims = collections.Counter(b for found in seen.values() for b in found)
        links = {a: next(iter(f.items())) for a, f in seen.items() if len(f) == 1 and claims[next(iter(f))] == 1}
        if hidden:
            break
        todo = []
        for a, (b, _who) in sorted(links.items()):
            if a not in names and not isinstance(b, str):
                names[a] = known[a] = b
                matcher.rules.back[b] = a
                if a in matcher.image.bodies and b in matcher.stock.bodies:
                    todo.append(a)
    return results, {a: v for a, v in links.items() if hidden or a not in pairs}, sorted(a for a in seen if a not in links)


def plain_of(stock, matcher, va):
    return bn.plain(stock.symbols.get(matcher.rules.partner.get(va), "") or "")


def generate(args):
    functions = lv.function_names(args.functions)
    side = fd.image_side(args.xbe, args.system, functions)
    image, stock = Image(side, _module("xbe", "xbe.py").Xbe(args.xbe)), Stock(args.build)
    table = sn.load(args.out)[0]
    fields = {r["address"]: r["verdict"] for r in fd.load(args.out)[0]}
    rows = {int(r["address"], 16): r for r in table if r["name"] in stock.places and int(r["address"], 16) in image.bodies}
    # the pairs this tool made are made again, not taken for granted
    pairs = {va: stock.places[r["name"]] for va, r in rows.items() if r["paired_by"] != sn.LINKED}
    labels = {place: name for name, place in stock.places.items()}
    matcher = Matcher(image, stock, {}, slot_pairs())
    matcher.name_of = lambda place: labels.get(place) or bn.plain(stock.symbols.get(place, "")) or ""
    found = link(matcher, pairs, hidden=True)[1]
    right = sum(pairs[a] == b for a, (b, _w) in found.items() if a in pairs)
    wrong = sum(pairs[a] != b for a, (b, _w) in found.items() if a in pairs)
    control = [{"control": "links with the known partners hidden", "right": right, "wrong": wrong, "not_shown": ""}]
    results, links, dropped = link(matcher, pairs)
    peers = collections.defaultdict(list)
    for va in sorted(pairs):
        peers[rows[va]["name"].split("_")[0]].append(va)
    count = collections.Counter()
    jobs = [(va, pairs[other], rows[other]["name"]) for group in peers.values() for va, other in zip(group, group[1:])]
    for v, _why, _targets, _moves, long in run(matcher, jobs):
        count["not shown" if v == "not shown" else "long" if long > 3 else "short"] += 1
        count["by layout"] += v == RESIZED
    control += [{"control": "the next function of the class, over three steps", "right": "", "wrong": count["long"], "not_shown": ""},
                {"control": "the next function of the class, three steps or fewer", "right": "", "wrong": count["short"],
                 "not_shown": count["not shown"]},
                {"control": "of these two, only with another layout", "right": "", "wrong": count["by layout"], "not_shown": ""}]
    differ = [results[va][0] for va, r in rows.items() if va in pairs and r["verdict"] in ("differs", "emptied", "filled")]
    control.append({"control": "pairs whose constants differ", "right": "", "wrong": sum(v != "not shown" for v in differ),
                    "not_shown": differ.count("not shown")})
    out = []
    late = [va for va in rows if va not in results]
    results.update({va: (got[0], reason(got[1])) + tuple(got[2:]) for va, got in
                    zip(late, run(matcher, [(va, stock.places[rows[va]["name"]], rows[va]["name"]) for va in late]))})
    for va, r in rows.items():
        v, why, _targets, _moves, long = results[va]
        out.append({"address": r["address"], "name": r["name"], "paired_by": r["paired_by"], "by_constants": r["verdict"],
                    "by_fields": fields.get(r["address"], ""), "verdict": v, "reason": why,
                    "steps": long})
    by_move = collections.defaultdict(list)
    for va in sorted(results):
        for (kind, cls, at), z in results[va][3].items():
            by_move[kind, cls, at, z].append(rows[va]["name"] if va in rows else plain_of(stock, matcher, va) or "0x%08x" % va)
    moved = [{"kind": k, "class": c, "game": a, "stock": z, "bodies": len(n), "seen_in": " ".join(n[:4])} for (k, c, a, z), n in sorted(by_move.items())]
    used = {n for n, _s in functions.values()}
    plain = {a: bn.plain(stock.symbols.get(b, "")) if not isinstance(b, str) else "" for a, (b, _w) in links.items()}
    twice = collections.Counter(plain.values())
    named, linked = {}, []
    for a, (b, callers) in sorted(links.items()):
        have, name = functions.get(a, ("", 0))[0], plain[a]
        symbol = b if isinstance(b, str) else stock.symbols.get(b, "")
        verdict = ("not in the map" if not have else "no stock name" if not name else "keeps its label" if not have.startswith("FUN_")
                   and have != name else "named" if have == name else "refused: name taken" if name in used or twice[name] > 1 else "named")
        if verdict == "named":
            named[a] = name
        linked.append({"address": "0x%08x" % a, "known_as": "" if have.startswith("FUN_") or have == name else have,
                       "stock": symbol or "%s+0x%x" % (sn.MODULES[(b >> 28) - 1], b & 0xfffffff), "name": name,
                       "called_from": rows[callers[0]]["name"] if callers[0] in rows else plain.get(callers[0], "") or "0x%08x" % callers[0],
                       "bodies": results.get(a, ("",))[0], "verdict": verdict})
    # the C library was identified by its own signatures (symbols/xbox_functions.csv), so its names are a test
    library = [(re.sub(r"@\d+$", "", r["known_as"]).strip("_").removesuffix("_default").replace("wtol", "wtoi"), r["stock"].strip("_")) for r in linked
               if r["known_as"].startswith("_") and re.match(r"^_*[a-zA-Z]+$", r["stock"])]
    control.append({"control": "linked C library functions, against their signature", "right": sum(a == b for a, b in library),
                    "wrong": sum(a != b for a, b in library), "not_shown": ""})
    print("%d links dropped for a contradiction" % len(dropped))
    lv.write_csv(os.path.join(args.out, "stock_logic_match.csv"), FIELDS, out)
    lv.write_csv(os.path.join(args.out, "stock_logic_links.csv"), LINK_FIELDS, linked)
    lv.write_csv(os.path.join(args.out, "stock_logic_control.csv"), CONTROL_FIELDS, control)
    lv.write_csv(os.path.join(args.out, "stock_logic_layout.csv"), LAYOUT_FIELDS, moved)
    if args.apply:
        _module("vehicle_origin", "vehicle-origin.py").apply(args.functions, named)


# -- reporting ---------------------------------------------------------------
def load(directory):
    return [lv.read_csv(os.path.join(directory, n)) for n in ("stock_logic_match.csv", "stock_logic_links.csv", "stock_logic_control.csv",
                                                                   "stock_logic_layout.csv")]


def unsettled(r):
    return r["by_constants"] == "no evidence" and r["by_fields"] in ("", "no evidence")


def report(rows, links, control, layout):
    groups = (("constants agree", lambda r: r["by_constants"] == "agrees"),
              ("constants differ", lambda r: r["by_constants"] in ("differs", "emptied", "filled")),
              ("no constants, fields agree", lambda r: r["by_constants"] == "no evidence" and r["by_fields"] == "agrees"),
              ("no constants, fields differ", lambda r: r["by_constants"] == "no evidence" and r["by_fields"] == "differs"),
              ("neither", unsettled), ("**all**", lambda r: True))
    out = ["| before this | same | same, loops for two rounds | same, other layout | not shown |", "|---|---:|---:|---:|---:|"]
    for label, test in groups:
        c = collections.Counter(r["verdict"] for r in rows if test(r))
        out.append("| %s | %s |" % (label, " | ".join(str(c[v]) for v in VERDICTS)))
    why = collections.Counter(r["reason"] for r in rows if r["reason"])
    out += ["", "| not shown because | pairs |", "|---|---:|"] + ["| %s | %d |" % kn for kn in sorted(why.items(), key=lambda kn: -kn[1])]
    out += ["", "| control | right | wrong | not shown |", "|---|---:|---:|---:|"]
    out += ["| %s | %s | %s | %s |" % tuple(r[k] for k in CONTROL_FIELDS) for r in control]
    kinds = collections.Counter(r["verdict"] for r in links)
    out += ["", "| functions linked by a call from a proven body | %d |" % len(links), "|---|---:|"]
    out += ["| %s | %d |" % kn for kn in sorted(kinds.items(), key=lambda kn: -kn[1])]
    out += ["", "| what | class | the game | 3236 | bodies |", "|---|---|---:|---:|---:|"]
    return "\n".join(out + ["| %s | %s | %s | %s | %s |" % (r["kind"], "`%s`" % r["class"] if r["class"] else "", r["game"], r["stock"], r["bodies"])
                            for r in layout])


class ToyEnv:
    """Addresses from 0x1000 are data; field +8 of the game's object is +4 of the stock one."""
    own_pops = None

    def number(self, n):
        return ("g", None, n) if 0x1000 <= n < 0x9000 else n

    def read(self, _addr, _width):
        return None

    def callee(self, text, insn):
        return ("f", text), {0x90: 4, 0x91: 0}.get(text)

    def pops(self, _target):
        return None

    def function(self, v):
        return v

    def short(self, _target):
        return None

    def inside(self, _target):
        pass

    intrinsic = open = short


class ToyOpen(ToyEnv):
    """0x92: return the argument if it is not 0, else 5."""
    def callee(self, text, insn):
        return ("f", text), 4 if text == 0x92 else super().callee(text, insn)[1]

    def open(self, target):
        lines = "mov eax,DWORD PTR [esp+0x4]; test eax,eax; jne 0x4; mov eax,0x5; ret 0x4".split("; ")
        return [tuple((x.split(" ", 1) + [""])[:2]) + (i, 0) for i, x in enumerate(lines)] if target[1] == 0x92 else None


class ToyRules:
    def kind(self, _side, _e):
        return None

    def offset(self, _ca, _cb, a, b, _w):
        return a == b or (a, b) == (8, 4)

    def bit(self, _ca, _cb, a, b):
        return a == b or (a, b) == (64, 32)

    def slot(self, _ca, _cb, a, b):
        return a == b

    def target(self, _a, _b):
        return True

    def globals(self, a, b, bound):
        return bound.setdefault(b, a) == a and bound.setdefault(("back", a), b) == b

    def plain(self, _a, _b):
        return False


def toy(text, env=ToyEnv):
    lines = [x.strip() for x in text.split(";")]
    return sy.Machine([tuple((x.split(" ", 1) + [""])[:2]) + (i, 0) for i, x in enumerate(lines)], env()).tree()


COPY = ("push esi; push edi; mov esi,DWORD PTR [esp+0x10]; mov edi,DWORD PTR [esp+0xc]; mov eax,DWORD PTR [ecx+%s]; mov ecx,eax; shr ecx,0x2; "
        "rep movs DWORD PTR es:[edi],DWORD PTR ds:[esi]; mov ecx,eax; and ecx,0x3; rep movs BYTE PTR es:[edi],BYTE PTR ds:[esi]; "
        "pop edi; pop esi; ret")
CASES = [  # (equal?, result, game, stock)
    (True, "word", "mov eax,DWORD PTR [ecx+0x8]; ret", "push ebp; mov ebp,esp; push ecx; mov eax,DWORD PTR [ecx+0x4]; mov esp,ebp; pop ebp; ret"),
    (False, "word", "mov eax,DWORD PTR [ecx+0x8]; ret", "mov eax,DWORD PTR [ecx+0xc]; ret"),
    (True, "void", "xorps xmm0,xmm0; movss DWORD PTR [ecx+0x8],xmm0; ret", "mov DWORD PTR [ecx+0x4],0x0; ret"),
    # if (a < b) return 1; return 0, with SSE and with x87
    (True, "word", "movss xmm0,DWORD PTR [esp+0x4]; comiss xmm0,DWORD PTR [esp+0x8]; jae 0x5; mov eax,0x1; ret; xor eax,eax; ret",
     "fld DWORD PTR [esp+0x4]; fcomp DWORD PTR [esp+0x8]; fnstsw ax; test ah,0x5; jp 0x7; mov eax,0x1; ret; xor eax,eax; ret"),
    (False, "word", "movss xmm0,DWORD PTR [esp+0x4]; comiss xmm0,DWORD PTR [esp+0x8]; ja 0x5; mov eax,0x1; ret; xor eax,eax; ret",
     "fld DWORD PTR [esp+0x4]; fcomp DWORD PTR [esp+0x8]; fnstsw ax; test ah,0x5; jp 0x7; mov eax,0x1; ret; xor eax,eax; ret"),
    # a bit, tested in its byte and in its word; the other bit
    (True, "word", "test BYTE PTR [ecx+0x8],0x1; je 0x4; mov eax,0x2; ret; xor eax,eax; ret",
     "mov eax,DWORD PTR [ecx+0x4]; test al,0x1; jne 0x5; xor eax,eax; ret; mov eax,0x2; ret"),
    (False, "word", "test BYTE PTR [ecx+0x8],0x2; je 0x4; mov eax,0x2; ret; xor eax,eax; ret",
     "mov eax,DWORD PTR [ecx+0x4]; test al,0x1; jne 0x5; xor eax,eax; ret; mov eax,0x2; ret"),
    # a call with an argument; another argument; a table method whose arguments must be guessed
    (True, "void", "push esi; mov esi,ecx; push 0x7; call 0x90; mov DWORD PTR [esi+0x8],eax; pop esi; ret",
     "push edi; mov edi,ecx; push 0x7; call 0x90; mov DWORD PTR [edi+0x4],eax; pop edi; ret"),
    (False, "void", "push 0x7; call 0x90; ret", "push 0x8; call 0x90; ret"),
    (True, "void", "push esi; mov eax,DWORD PTR [ecx]; push 0x1; push 0x2; call DWORD PTR [eax+0x10]; pop esi; ret",
     "mov eax,DWORD PTR [ecx]; push 0x1; push 0x2; call DWORD PTR [eax+0x10]; ret"),
    (False, "void", "mov eax,DWORD PTR [ecx]; call DWORD PTR [eax+0x10]; ret", "mov eax,DWORD PTR [ecx]; call DWORD PTR [eax+0x14]; ret"),
    # a store more
    (False, "void", "mov DWORD PTR [ecx+0x8],0x1; mov DWORD PTR [ecx+0x10],0x1; ret", "mov DWORD PTR [ecx+0x4],0x1; ret"),
    # a negation and a subtraction from 0; a mask that could be an address
    (True, "float", "fldz; fsub DWORD PTR [esp+0x4]; ret", "fld DWORD PTR [esp+0x4]; fchs; ret"),
    (True, "word", "test DWORD PTR [ecx+0x10],0x2000; je 0x4; mov eax,0x2; ret; xor eax,eax; ret",
     "mov eax,DWORD PTR [ecx+0x10]; test ah,0x20; jne 0x5; xor eax,eax; ret; mov eax,0x2; ret"),
    # a copy of unknown length; of another length
    (True, "void", COPY % "0x8", COPY % "0x4"),
    (False, "void", COPY % "0x8", COPY % "0x10"),
    # one global used twice is not two globals
    # both hand their arguments on by a jump; one changes them first
    (True, "word", "jmp 0x93", "jmp 0x93"),
    (False, "word", "mov DWORD PTR [ecx+0x8],0x1; jmp 0x93", "jmp 0x93"),
    (False, "word", "mov eax,ds:0x1000; add eax,DWORD PTR ds:0x1000; ret", "mov eax,ds:0x2000; add eax,DWORD PTR ds:0x2004; ret"),
]
RESIZES = [  # (equal only with another layout?, game, stock)
    (True, "mov eax,DWORD PTR [esp+0x4]; lea eax,[eax+eax*4]; shl eax,0x5; mov eax,DWORD PTR [ecx+eax*1+0x30]; ret",
     "mov eax,DWORD PTR [esp+0x4]; imul eax,eax,0x70; mov eax,DWORD PTR [ecx+eax*1+0x30]; ret"),
    (False, "mov eax,DWORD PTR [esp+0x4]; imul eax,eax,0xa0; mov eax,DWORD PTR [ecx+eax*1+0x30]; ret",
     "mov eax,DWORD PTR [esp+0x4]; imul eax,eax,0x70; mov eax,DWORD PTR [ecx+eax*1+0x34]; ret"),
    # one size cannot stand for two
    (False, "mov eax,DWORD PTR [esp+0x4]; mov edx,eax; imul eax,eax,0xa0; imul edx,edx,0xa0; mov eax,DWORD PTR [ecx+eax*1]; add eax,DWORD PTR [ecx+edx*1]; ret",
     "mov eax,DWORD PTR [esp+0x4]; mov edx,eax; imul eax,eax,0x70; imul edx,edx,0x60; mov eax,DWORD PTR [ecx+eax*1]; add eax,DWORD PTR [ecx+edx*1]; ret"),
]
OPEN = [  # the game calls a helper with a branch, stock has it in place; with the right and with a wrong number
    (True, "word", "push DWORD PTR [ecx+0x8]; call 0x92; ret", "mov eax,DWORD PTR [ecx+0x4]; test eax,eax; jne 0x4; mov eax,0x5; ret"),
    (False, "word", "push DWORD PTR [ecx+0x8]; call 0x92; ret", "mov eax,DWORD PTR [ecx+0x4]; test eax,eax; jne 0x4; mov eax,0x6; ret"),
]


def check(args):
    bad = []
    for i, (want, kind, a, b) in enumerate(OPEN):
        if sy.Unifier(ToyRules(), kind).tree(toy(a, ToyOpen), toy(b, ToyOpen)) != want:
            bad.append("synthetic case %d of the opened callees is %s" % (i, not want))
    for i, (want, kind, a, b) in enumerate(CASES):
        if sy.Unifier(ToyRules(), kind).tree(toy(a), toy(b)) != want:
            bad.append("synthetic case %d is %s" % (i, not want))
    for i, (want, a, b) in enumerate(RESIZES):
        a, b = toy(a), toy(b)
        if sy.Unifier(ToyRules()).tree(a, b) or sy.Unifier(ToyRules(), resized=True).tree(a, b) != want:
            bad.append("synthetic case %d of the element sizes is %s" % (i, not want))
    if parameters("?f@AX@@QAEHPAVAActor@@MVFVector@@PAVAPawn@@@Z") != {0: "AActor"} or returns("?f@AX@@UAEMXZ") != "float":
        bad.append("decorated names are misread")
    rows, links, control, layout = load(args.out)
    constants = {r["address"]: r for r in sn.load(args.out)[0]}
    for r in rows:
        other = constants.get(r["address"])
        if not other or (other["name"], other["verdict"]) != (r["name"], r["by_constants"]):
            bad.append("%s is stale against stock_native_diff.csv" % r["name"])
    by = {r["control"]: r for r in control}
    blind = by["links with the known partners hidden"]
    if int(blind["wrong"]) * 20 > int(blind["right"]):
        bad.append("links are wrong %s times of %s" % (blind["wrong"], int(blind["right"]) + int(blind["wrong"])))
    proven = sum(r["verdict"] != "not shown" for r in rows)
    if sum(int(r["wrong"]) for r in control[1:] if not r["control"].startswith("of these")) * 10 > proven:
        bad.append("wrong pairs come out the same too often")
    functions = lv.function_names(args.functions)
    if len({(r["kind"], r["class"], r["game"]) for r in layout if r["class"]}) != sum(bool(r["class"]) for r in layout):
        bad.append("a member has two places")
    for r in links:
        if r["verdict"] == "named" and functions.get(int(r["address"], 16), ("",))[0] != r["name"]:
            bad.append("%s does not have its name in the map" % r["address"])
    print("FAIL stock-logic-match: " + "; ".join(bad[:8]) if bad else
          "ok   stock-logic-match: %d of %d pairs proven, %d functions linked; %d synthetic cases pass" % (proven, len(rows), len(links), len(CASES) + len(OPEN) + len(RESIZES)))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--system")
    ap.add_argument("--build", help="System folder of UT2004 3236")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    sys.setrecursionlimit(20000)
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, None, MARK) == report(*load(args.out))
        print("ok   stock-logic-match: the page matches the artifacts" if ok else "FAIL stock-logic-match: the page is stale")
        return not ok
    if not (args.xbe and args.system and args.build):
        ap.error("--xbe, --system and --build are required to generate")
    generate(args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(*load(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
