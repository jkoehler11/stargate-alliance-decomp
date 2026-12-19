#!/usr/bin/env python3
"""What Perception changed in the engine's native code, by what a compiler cannot change (PLAN 4.8, docs/systems/FORK_NATIVE.md).

The image and UT2004 3236 (the build the engine was cut from, docs/ENGINE_LINEAGE.md section 3) were compiled for different
machines: SSE against x87, other inlining, other scheduling. So bodies are not compared. These facts about a body are:

**strings** it addresses, **floats** it loads from read-only data, and the integers it **pushes** or **compares** with.
Dropped, because the two builds differ in them everywhere: the guard labels (appUnwindf's arguments, `Class::Method`) the Xbox
build does not have, source paths above the file name, header names, package names, strings in six or more functions, and
the floats 0, 0.5, 1, 2, 1/255 and 2^32 (the unsigned conversion). A string or float that a direct callee on the other side holds was inlined and is no difference, and neither is a float the other side writes
into an instruction.

Verdicts: `emptied` (only returns here, has a body there), `filled` (the reverse), `differs` (a string or float on one side
only), `agrees` (the same strings and floats and at least one, or the same pushed and compared integers and at least one
push), `no evidence` (nothing to compare). `differs` is evidence of a change. `agrees` is not proof of no change.

Pairs come from registration records, class-table alignment, exception labels, the render interface, unique strings, calls from
proven bodies (tools/stock-logic-match.py) and unique names, so a pair is as good as its name.

Controls, in stock_native_control.csv: the same rule with each image body against the stock body next to its own in size, and
with every other stock build given. Stock 3236 against the other stock builds shows what the rule sees of a known change
and what it reports where the code is the same.

    stock-native-diff.py --xbe DUMP/default.xbe --build 3236=DIR [--build LABEL=DIR ...] -o inventory --write-doc
    stock-native-diff.py --check | --check-doc

The artifacts hold names, counts and float values. No string and no code is written.
"""
import argparse
import bisect
import collections
import csv
import importlib.util
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
_spec = importlib.util.spec_from_file_location("lineage_body_names", os.path.join(HERE, "lineage-body-names.py"))
bn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bn)
lv = bn.lv

DOC = os.path.join(ROOT, "docs", "systems", "FORK_NATIVE.md")
MARK = ("<!-- generated:stock-native-diff -->", "<!-- /generated:stock-native-diff -->")
BASE = "3236"
MODULES = ("Core", "Engine", "IpDrv", "Fire", "XInterface", "D3DDrv")
VERDICTS = ("agrees", "differs", "emptied", "filled", "no evidence")
FIELDS = ["address", "name", "paired_by", "verdict", "instructions", "instructions_stock", "strings_shared", "strings_here",
          "strings_stock", "floats_shared", "floats_here", "floats_stock"]
CONTROL_FIELDS = ["against"] + [v.replace(" ", "_") for v in VERDICTS]
GUARD = re.compile(r"^([A-Z]\w*(<.*>)?::~?[\w ]+(::\w+)?|\(%s.*\))$")
LABEL = re.compile(r"^([A-Z]\w*)::(\w+)$")
PATH = re.compile(r"[\\/]([\w]+\.(?:cpp|h))$", re.I)
PACKAGES = {"Core", "Engine", "Fire", "IpDrv", "XInterface", "GUI", "Gui", "None"}
SHARED = 6
LINKED = "call from a proven body"      # tools/stock-logic-match.py
EVERYWHERE = {0.0, 0.5, 1.0, 2.0, 0.0039216, 4295000000.0}
NOT_LOADS = {"fst", "fstp", "fist", "fistp", "fnstcw", "fldcw", "fild", "fiadd", "fimul", "fidiv", "fisub"}
EMPTY, BODY = 3, 12

Facts = collections.namedtuple("Facts", "count strings floats ints calls returns immediates code labels")


# -- reading bodies ----------------------------------------------------------
def disassemble(blobs):
    """{key: [(mnemonic, operands, offset in the blob, offset of the blob)]} in one objdump run."""
    keys, starts, data = list(blobs), [], bytearray()
    for k in keys:
        starts.append(len(data))
        data += blobs[k][1] + b"\xcc" * 32
    with tempfile.NamedTemporaryFile(suffix=".bin") as fh:
        fh.write(data)
        fh.flush()
        text = subprocess.run(["objdump", "-D", "-z", "-b", "binary", "-m", "i386", "-M", "intel", "--no-show-raw-insn",
                               fh.name], capture_output=True, text=True, check=True).stdout
    out = {k: [] for k in keys}
    for line in text.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\t(\S+)\s*(.*)$", line)
        if m:
            at = int(m.group(1), 16)
            i = bisect.bisect_right(starts, at) - 1
            if at - starts[i] < len(blobs[keys[i]][1]):
                out[keys[i]].append((m.group(2), m.group(3), at - starts[i], starts[i]))
    return out


def string_at(data):
    n = 0
    while n + 1 < len(data) and data[n + 1] == 0 and (32 <= data[n] < 127 or data[n] in (9, 10, 13)):
        n += 2
    if n >= 6 and data[n:n + 2] == b"\0\0":
        return data[:n].decode("utf-16le")
    n = 0
    while n < len(data) and (32 <= data[n] < 127 or data[n] in (9, 10, 13)):
        n += 1
    return data[:n].decode() if n >= 4 and data[n:n + 1] == b"\0" else None


def real(x):
    """The float as the artifacts spell it, or None for one that says nothing."""
    x = abs(x)
    return float("%.5g" % x) if x == x and 1e-9 < x < 1e12 and float("%.5g" % x) not in EVERYWHERE else None


def facts(insns, va, read, section, unwinds=lambda va: False):
    """`read(va, size)`; `section(va)` is "const", "data" or "" for an address; `unwinds(va)` is true for appUnwindf.

    Strings addressed between an appUnwindf call and the call before it are its arguments: the guard label of the
    function or block, which the Xbox build does not have. Blocks share the call, so a jump is followed to it."""
    def goes(args, base):
        m = re.match(r"0x([0-9a-f]+)$", args)
        return int(m.group(1), 16) - base + va if m else None

    def through(args):
        m = re.search(r"ds:0x([0-9a-f]+)$", args)
        return int(m.group(1), 16) if m else None

    index = {at: i for i, (_op, _args, at, _base) in enumerate(insns)}
    guards, held = set(), {}  # the calls to appUnwindf; the imports registers hold
    for i, (op, args, _at, base) in enumerate(insns):
        if op == "mov" and re.match(r"e\w\w,", args):
            held[args[:3]] = through(args)
        elif op == "call" and any(unwinds(t) for t in (goes(args, base), through(args), held.get(args)) if t is not None):
            guards.add(i)

    def reaches(at):
        """True if the first call the code at blob offset `at` comes to is appUnwindf."""
        i = index.get(at)
        for _step in range(12):
            if i is None or i >= len(insns) or insns[i][0] == "call":
                return i in guards
            op, args, _at, base = insns[i]
            i = index.get(goes(args, base) - va) if op == "jmp" and goes(args, base) is not None else i + 1
        return False
    code = hash(tuple((op, "" if op == "call" else "%x" % (goes(args, base) - va) if goes(args, base) is not None and op[0] == "j"
                       else re.sub(r"0x[0-9a-f]{7,8}", lambda m: "data" if section(int(m.group(0), 16)) else m.group(0), args))
                      for op, args, _at, base in insns))
    strings, floats, ints, calls, immediates, recent, labels = (set() for _ in range(7))
    for i, (op, args, _at, base) in enumerate(insns):
        direct = re.match(r"0x([0-9a-f]+)$", args)
        if op in ("call", "jmp"):
            target = goes(args, base) if direct else through(args)
            if target is not None:
                calls.add(target & 0xFFFFFFFF)
            if op == "call":
                (labels if i in guards else strings).update(recent)
                recent = set()
            elif direct:
                (labels if reaches(target - va) else strings).update(recent)
                recent = set()
            continue
        tail = re.search(r"(?:^|,)0x([0-9a-f]{5,8})$", args)
        if tail and section(int(tail.group(1), 16)):
            s = string_at(read(int(tail.group(1), 16), 400))
            if s:
                recent.add(s)
        if tail:
            immediates.add(real(struct.unpack("<f", struct.pack("<I", int(tail.group(1), 16)))[0]))
        small = direct if op == "push" else re.search(r",0x([0-9a-f]{1,8})$", args) if op == "cmp" else None
        if small and not re.match(r"[abcd]h,", args):
            v = int(small.group(1), 16)
            v -= (v > 0x7FFFFFFF) << 32
            if 3 <= abs(v) < 0x10000:
                ints.add((op, v))
        where = re.search(r"PTR ds:0x([0-9a-f]+)$", args)
        if where and op not in NOT_LOADS and (op[0] == "f" or op[-2:] in ("ss", "sd")) \
                and section(int(where.group(1), 16)) == "const":
            wide = "QWORD" in args
            data = read(int(where.group(1), 16), 8 if wide else 4)
            if len(data) == (8 if wide else 4):
                floats.add(real(struct.unpack("<d" if wide else "<f", data)[0]))
    heads = [i[0] for i in insns]
    quiet = bool(heads) and heads[-1] == "ret" and all(h in ("ret", "xor", "mov", "or") for h in heads)
    return Facts(len(insns), strings | recent, floats - {None}, ints, calls, quiet, immediates - {None}, code, labels)


def stock_build(directory):
    """({plain name: Facts} for names one function has, {(module, va): Facts}, {(module, va): resolver for its calls})."""
    by_name, by_va, imports = collections.defaultdict(list), {}, {}
    for m in MODULES:
        path = os.path.join(directory, m + ".dll")
        if not os.path.exists(path):
            continue
        dll = lv.Runtime(path, m)
        with open(path, "rb") as fh:
            raw = fh.read()
        pe = struct.unpack_from("<I", raw, 0x3C)[0]
        count, opt = struct.unpack_from("<H", raw, pe + 6)[0], struct.unpack_from("<H", raw, pe + 20)[0]
        sections = [struct.unpack_from("<8sII", raw, pe + 24 + opt + 40 * i) for i in range(count)]

        def section(va, dll=dll, sections=sections):
            return next(({b".rdata": "const", b".data": "data"}.get(n.rstrip(b"\0"), "")
                         for n, size, at in sections if at <= va - dll.base < at + size), "")

        def read(va, size, dll=dll):
            return dll.mem[va - dll.base:va - dll.base + size] if 0 < va - dll.base < len(dll.mem) else b""
        exits = {dll.base + rva for rva, n in dll.symbol.items() if "appUnwindf" in n} | \
            {va for va, n in dll.imports.items() if "appUnwindf" in n}
        blobs = {dll.base + rva: (dll.base + rva, dll.mem[rva:rva + size]) for rva, size in dll.size.items()}
        for va, insns in disassemble(blobs).items():
            f = facts(insns, va, read, section, exits.__contains__)
            by_va[m, va] = f
            name = bn.plain(dll.symbol.get(va - dll.base, ""))
            if name:
                by_name[name].append((m, va))
        imports[m] = {va: bn.plain(symbol) for va, symbol in dll.imports.items()}
    single = {n: keys[0] for n, keys in by_name.items() if len(keys) == 1}
    single.update(labelled(single, by_va))
    return single, by_va, imports


def labelled(exported, by_va):
    """{name: key} for functions without an export, by the exception label only they have (tools/lineage-label-names.py).

    Constructors are left out: the overloads of one class share a label."""
    has, owners = set(exported.values()), collections.defaultdict(list)
    for key, f in by_va.items():
        names = {m.groups() for m in map(LABEL.match, f.labels) if m}
        if len(names) == 1:
            owners[next(iter(names))].append(key)
    return {"%s_%s" % t: keys[0] for t, keys in owners.items()
            if len(keys) == 1 and t[0] != t[1] and keys[0] not in has and "%s_%s" % t not in exported}


def image_build(path, functions):
    from xbe import Xbe  # noqa: PLC0415 - dump reader
    xbe = Xbe(path)

    def section(va):
        s = next((s for s in xbe.sections if s.contains(va)), None)
        return "" if s is None else "const" if "rdata" in s.name else "data" if "data" in s.name.lower() else ""

    def read(va, size):
        s = next((s for s in xbe.sections if s.contains(va)), None)
        return b"" if s is None else xbe.read_va(va, min(size, s.va + s.vsize - va)) or b""
    blobs = {va: (va, xbe.read_va(va, size)) for va, (_n, size) in functions.items()}
    return {va: facts(insns, va, read, section) for va, insns in disassemble(blobs).items()}


def pair(functions, single):
    """{image va: (stock name, source)}: registration, then class table, then a name only one body has."""
    out = {}

    def add(va, name, source):
        if name in single and va in functions and va not in out:
            out[va] = (name, source)
    for r in lv.read_csv(bn.TARGETS):
        if r["body"] and r["name"] == "int" + r["name"][3:4] + r["class"] + "exec" + r["function"]:
            add(int(r["body"], 16), "%s%s_exec%s" % (r["name"][3:4], r["class"], r["function"]), "registration")
    for path in (os.path.join(ROOT, "inventory", "lineage_ut2004_names.csv"), lv.OUT):
        for r in lv.read_csv(path):
            if r["kind"] == "stock method" and float(r["posterior"]) >= 0.99 and r["name"] \
                    and "folded" not in r["verdict"] and "disagree" not in r["verdict"]:
                add(int(r["address"], 16), r["name"], "class table")
    for r in lv.read_csv(os.path.join(ROOT, "inventory", "lineage_label_names.csv")):
        if not r["verdict"].startswith("refused"):
            add(int(r["address"], 16), r["name"], "exception label")
    for r in lv.read_csv(os.path.join(ROOT, "inventory", "lineage_map_adds.csv")):
        if not r["verdict"].startswith("refused"):
            add(int(r["address"], 16), r["name"], r["source"])
    for path in (os.path.join(ROOT, "inventory", "lineage_ut2004_names.csv"), bn.OUT):
        for r in lv.read_csv(path):
            if r["rule"] == "literal" and r["name"] and not r["verdict"].startswith("refused"):
                add(int(r["address"], 16), r["name"], "unique string")
    links = os.path.join(ROOT, "inventory", "stock_logic_links.csv")
    for r in lv.read_csv(links) if os.path.exists(links) else ():
        if r["verdict"] == "named":
            add(int(r["address"], 16), r["name"], LINKED)
    held = collections.Counter(n for n, _s in functions.values())
    for va, (name, _size) in functions.items():
        if held[name] == 1:
            add(va, name, "name")
    uses = collections.Counter(n for n, _s in out.values())
    return {va: p for va, p in sorted(out.items()) if uses[p[0]] == 1}


# -- comparing ---------------------------------------------------------------
def words(strings):
    """Strings that can tell two sources apart: no guard label, package name or header; a source path is its file name."""
    out = set()
    for s in (s.strip() for s in strings):
        m = PATH.search(s)
        s = m.group(1).lower() if m else s
        if s and not GUARD.match(s) and s not in PACKAGES and not s.lower().endswith(".h"):
            out.add(s)
    return out


def common(*builds):
    """Strings that six or more functions of one build hold."""
    out = set()
    for build in builds:
        count = collections.Counter(s for f in build for s in words(f.strings))
        out |= {s for s, n in count.items() if n >= SHARED and not s.endswith(".cpp")}
    return out


def verdict(a, b, inlined_a, inlined_b, skip):
    """(verdict, {"strings"/"floats": (shared, here only, stock only)}); `inlined_*` are the direct callees' facts."""
    sides = {}
    for what, get in (("strings", lambda f: words(f.strings) - skip), ("floats", lambda f: f.floats)):
        x, y = get(a), get(b)
        there = set().union(*(get(f) for f in inlined_b)) if inlined_b else set()
        here = set().union(*(get(f) for f in inlined_a)) if inlined_a else set()
        if what == "floats":  # one compiler loads a constant from memory, the other writes it into the instruction
            there, here = there | b.immediates, here | a.immediates
        sides[what] = (x & y, x - y - there, y - x - here)
    if a.returns and a.count <= EMPTY and b.count >= BODY:
        return "emptied", sides
    if b.returns and b.count <= EMPTY and a.count >= BODY:
        return "filled", sides
    if any(s[1] or s[2] for s in sides.values()):
        return "differs", sides
    if any(s[0] for s in sides.values()):
        return "agrees", sides
    pushes = any(op == "push" for op, _v in a.ints)
    return "agrees" if pushes and a.ints == b.ints else "no evidence", sides


def callees(build, key):
    single, by_va, imports = build
    out = []
    for t in by_va[key].calls:
        target = (key[0], t) if (key[0], t) in by_va else single.get(imports[key[0]].get(t, ""))
        out += [by_va[target]] if target else []
    return out


def stock_pair(old, new):
    """{"changed"/"unchanged": verdicts} of one stock build against another: how much of a known change the rule sees.

    Changed means the instructions differ once addresses are blanked."""
    skip = common(old[1].values(), new[1].values())
    out = {"changed": collections.Counter(), "unchanged": collections.Counter()}
    for name, key in old[0].items():
        if name in new[0]:
            a, b = new[1][new[0][name]], old[1][key]
            v = verdict(a, b, callees(new, new[0][name]), callees(old, key), skip)[0]
            out["unchanged" if a.code == b.code else "changed"][v] += 1
    return out


class Comparer:
    def __init__(self, image, build):
        self.image = image
        self.build = build
        self.single, self.by_va = build[:2]
        self.skip = common(image.values(), self.by_va.values())

    def __call__(self, va, name):
        key = self.single[name]
        a, b = self.image[va], self.by_va[key]
        return verdict(a, b, [self.image[t] for t in a.calls if t in self.image], callees(self.build, key), self.skip)


def generate(args):
    builds = dict(spec.split("=", 1) for spec in args.build)
    if BASE not in builds:
        sys.exit("--build %s=DIR is the baseline and is required" % BASE)
    functions = lv.function_names(args.functions)
    image = image_build(args.xbe, functions)
    stock = {label: stock_build(path) for label, path in builds.items()}
    pairs = pair(functions, stock[BASE][0])
    compare = {label: Comparer(image, b) for label, b in stock.items()}
    rows = []
    for va, (name, source) in pairs.items():
        v, sides = compare[BASE](va, name)
        row = {"address": "0x%08x" % va, "name": name, "paired_by": source, "verdict": v, "instructions": image[va].count,
               "instructions_stock": stock[BASE][1][stock[BASE][0][name]].count}
        for what, (shared, here, there) in sides.items():
            row.update({what + "_shared": len(shared), what + "_here": len(here), what + "_stock": len(there)})
        for column, k in (("floats_here", 1), ("floats_stock", 2)):
            row[column] = ";".join("%g" % x for x in sorted(sides["floats"][k]))
        rows.append(row)
        if args.show and v not in ("agrees", "no evidence"):
            print(v, name, row["instructions"], row["instructions_stock"],
                  [sorted(x)[:6] for s in sides.values() for x in s[1:]])
    control = []
    for label in builds:
        there = [(va, n) for va, (n, _s) in pairs.items() if all(n in b[0] for b in stock.values())]
        control.append(("the game against " + label, collections.Counter(compare[label](va, n)[0] for va, n in there)))
    by_size = sorted(pairs, key=lambda va: (stock[BASE][1][stock[BASE][0][pairs[va][0]]].count, va))
    control.append(("the game against %s, the function next in size" % BASE, collections.Counter(
        compare[BASE](va, pairs[other][0])[0] for va, other in zip(by_size, by_size[1:]))))
    for label in builds:
        if label != BASE:
            control += [("stock %s against %s, %s code" % (BASE, label, k), c)
                        for k, c in stock_pair(stock[BASE], stock[label]).items()]
    lv.write_csv(os.path.join(args.out, "stock_native_diff.csv"), FIELDS, rows)
    lv.write_csv(os.path.join(args.out, "stock_native_control.csv"), CONTROL_FIELDS,
                 [dict({v.replace(" ", "_"): c[v] for v in VERDICTS}, against=label) for label, c in control])


# -- reporting ---------------------------------------------------------------
def load(directory):
    return [lv.read_csv(os.path.join(directory, n)) for n in ("stock_native_diff.csv", "stock_native_control.csv")]


def report(rows, control):
    out = ["| verdict | functions |", "|---|---:|"]
    count = collections.Counter(r["verdict"] for r in rows)
    out += ["| %s | %d |" % (v, count[v]) for v in VERDICTS]
    out += ["| **paired** | **%d** |" % len(rows), "", "| compared | %s |" % " | ".join(VERDICTS),
            "|---|" + "---:|" * len(VERDICTS)]
    out += ["| %s | %s |" % (r["against"], " | ".join(r[f] for f in CONTROL_FIELDS[1:])) for r in control]
    found = collections.Counter()
    for r in rows:
        if r["verdict"] == "differs":
            sides = [(int(r["strings_here"]), int(r["strings_stock"])), (bool(r["floats_here"]), bool(r["floats_stock"]))]
            for what, (here, there) in zip(("string", "float"), sides):
                if here or there:
                    found[what, "on both sides" if here and there else "only in the game" if here else "only in 3236"] += 1
    out += ["", "| `differs` by | on both sides | only in the game | only in 3236 |", "|---|---:|---:|---:|"]
    out += ["| %s | %s |" % (what, " | ".join(str(found[what, k]) for k in ("on both sides", "only in the game", "only in 3236")))
            for what in ("string", "float")]
    out += ["", "| floats in 3236 | floats here | functions |", "|---|---|---|"]
    swaps = collections.defaultdict(list)
    for r in rows:
        if r["verdict"] == "differs" and r["floats_here"] and r["floats_stock"]:
            swaps[r["floats_stock"], r["floats_here"]].append(r["name"])
    out += ["| %s | %s | %s |" % (a.replace(";", ", "), b.replace(";", ", "), ", ".join("`%s`" % n for n in sorted(names)))
            for (a, b), names in sorted(swaps.items(), key=lambda kv: (-len(kv[1]), kv[1]))]
    for v in ("emptied", "filled"):
        out += ["", "%s: %s." % (v.capitalize(), ", ".join("`%s`" % r["name"] for r in sorted(
            (r for r in rows if r["verdict"] == v), key=lambda r: r["name"])) or "none")]
    return "\n".join(out)


def doc_block(path, text=None):
    return lv.doc_block(path, text, MARK)


def check(args):
    bad = []

    def f(count=40, strings=(), floats=(), ints=(), returns=False, immediates=()):
        return Facts(count, set(strings), set(floats), set(ints), set(), returns, set(immediates), 0, set())
    cases = [
        ("agrees", f(strings=["Bad link", "x\\src\\UnFoo.cpp"]), f(strings=["Bad link", ".\\UnFoo.cpp", "AFoo::Bar"]), [], []),
        ("differs", f(floats=[6250000.0]), f(floats=[1440000.0]), [], []),
        ("agrees", f(floats=[3.0, 7.0]), f(floats=[3.0]), [], [f(floats=[7.0])]),
        ("agrees", f(floats=[3.0, 7.0]), f(floats=[3.0], immediates=[7.0]), [], []),
        ("emptied", f(1, returns=True), f(50), [], []),
        ("filled", f(50), f(2, returns=True), [], []),
        ("agrees", f(ints=[("push", 66)]), f(ints=[("push", 66)]), [], []),
        ("no evidence", f(ints=[("push", 66)]), f(ints=[("push", 67)]), [], []),
        ("no evidence", f(ints=[("cmp", 66)]), f(ints=[("cmp", 66)]), [], []),
        ("no evidence", f(strings=["Engine"]), f(strings=["everywhere"]), [], []),
    ]
    for i, (want, a, b, na, nb) in enumerate(cases):
        got = verdict(a, b, na, nb, {"everywhere"})[0]
        if got != want:
            bad.append("synthetic case %d is %s, not %s" % (i, got, want))
    text = {0x2000: b"L\0a\0b\0e\0l\0\0\0", 0x3000: b"T\0e\0x\0t\0\0\0"}
    code = [("push", "0x3000", 0, 0), ("call", "0x50", 5, 0), ("push", "0x2000", 10, 0), ("call", "0x60", 15, 0), ("push", "0x2000", 20, 0),
            ("jmp", "0xa", 25, 0), ("ret", "", 27, 0)]
    got = facts([(o, a.replace("x3", "x103").replace("x2", "x102"), n, b) for o, a, n, b in code], 0,
                lambda va, _n: text[va - 0x100000], lambda va: "const" if va > 0x100000 else "", lambda va: va == 0x60)
    if got.strings != {"Text"} or got.labels != {"Label"}:
        bad.append("guard labels are not told from strings: %s" % sorted(got.strings))
    rows, control = load(args.out)
    for key in ("address", "name"):
        twice = [k for k, n in collections.Counter(r[key] for r in rows).items() if n > 1]
        if twice:
            bad.append("%s is paired twice" % twice[0])
    known = lv.function_names(args.functions)
    for r in rows:
        if int(r["address"], 16) not in known:
            bad.append("%s is not in the function map" % r["address"])
        differs = bool(r["floats_here"] or r["floats_stock"] or int(r["strings_here"]) or int(r["strings_stock"]))
        if (r["verdict"] == "differs") != differs and r["verdict"] not in ("emptied", "filled"):
            bad.append("%s: verdict and counts disagree" % r["name"])
    same = {r["against"].split()[-1]: r for r in control if re.match(r"the game against \S+$", r["against"])}
    best = max(int(r["agrees"]) - int(r["differs"]) for r in same.values())
    if int(same[BASE]["agrees"]) - int(same[BASE]["differs"]) != best:
        bad.append("another build fits better than %s" % BASE)
    for r in control:
        if "unchanged code" in r["against"] and int(r["differs"]) * 100 > int(r["agrees"]):
            bad.append("%s: the rule reports changes where there are none" % r["against"])
    wrong = next(r for r in control if "next in size" in r["against"])
    if int(wrong["agrees"]) * 20 > int(same[BASE]["agrees"]):
        bad.append("wrong pairs agree too often")
    print("FAIL stock-native-diff: " + "; ".join(bad[:8]) if bad else
          "ok   stock-native-diff: %d pairs reconcile, no build fits better than %s; synthetic cases pass" % (len(rows), BASE))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--build", action="append", default=[], metavar="LABEL=DIR")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--show", action="store_true", help="print the differing strings to the terminal only")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = doc_block(args.check_doc) == report(*load(args.out))
        print("ok   stock-native-diff: the page matches the artifacts" if ok else
              "FAIL stock-native-diff: %s is stale" % os.path.relpath(args.check_doc, ROOT))
        return not ok
    if not args.xbe:
        ap.error("--xbe is required to generate")
    generate(args)
    if args.write_doc:
        doc_block(args.write_doc, report(*load(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
