#!/usr/bin/env python3
"""Which object fields a native body uses, here and in UT2004 3236 (PLAN 4.8, docs/systems/FORK_NATIVE.md).

tools/stock-native-diff.py compares the constants of the paired functions; most have none. This compares the fields they touch.
`this` arrives in ecx. `trace` follows it, and every object it reaches through an object property, along the branches of the
body, and names each offset with tools/class-layout.py, which lays the classes out from the packages of the same build. So a
field that moved between the builds still has the same name.

Left out: the fields of `Object` (every body uses them), objects the trace loses (arguments, globals, results of calls, values
parked on the stack of a body without a frame pointer). A field a direct callee on the other side uses was inlined and is no
difference. Neither is a field of a `noexport` class: its C++ header is written by hand and may be in another order, so the name
of the offset is unsure (`USound_GetRadius` reads the offset the game's script gives to `DataSize`).

Verdicts: `agrees` (a shared field and no other), `differs`, `no evidence` (nothing traced, or nothing shared and nothing
left over). A field the other build does not declare at all cannot be the compiler's doing; those have columns of their own.

Controls, in stock_field_control.csv: each image body against the next paired function of the same class; stock 3236 against
the other stock builds, for bodies with the same and with other instructions.

    stock-field-diff.py --xbe DUMP/default.xbe --system DUMP/System --build 3236=DIR [--build LABEL=DIR ...] -o inventory --write-doc
    stock-field-diff.py --check | --check-doc
"""
import argparse
import collections
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cl = _module("class_layout", "class-layout.py")
sn = _module("stock_native_diff", "stock-native-diff.py")
bn, lv = sn.bn, sn.lv

DOC = os.path.join(ROOT, "docs", "systems", "FORK_NATIVE.md")
MARK = ("<!-- generated:stock-field-diff -->", "<!-- /generated:stock-field-diff -->")
BASE = sn.BASE
VERDICTS = ("agrees", "differs", "no evidence")
FIELDS = ["address", "name", "by_constants", "verdict", "shared", "here", "stock", "only_here", "only_stock", "undeclared_in_stock",
          "undeclared_here"]
CONTROL_FIELDS = ["against", "agrees", "differs", "no_evidence", "agrees_on_3"]

PARTS = {}
for _f, _names in {"eax": ("ax", "al", "ah"), "ebx": ("bx", "bl", "bh"), "ecx": ("cx", "cl", "ch"), "edx": ("dx", "dl", "dh")}.items():
    PARTS.update({_names[0]: (_f, 0), _names[1]: (_f, 0), _names[2]: (_f, 8)})
PARTS.update({"si": ("esi", 0), "di": ("edi", 0), "bp": ("ebp", 0)})
REGISTERS = {"eax", "ebx", "ecx", "edx", "esi", "edi", "ebp"}
MEMORY = re.compile(r"(?:(\w+) PTR )?(?:\w\w:)?\[(e\w\w)(?:\+(e\w\w)(?:\*(\d))?)?(?:([+-])0x([0-9a-f]+))?\]")
HEX = re.compile(r"^0x[0-9a-f]+$")
READS = {"cmp", "test", "push", "fld", "fadd", "fmul", "fsub", "fsubr", "fcom", "fcomp", "fdiv", "fdivr", "fild", "fiadd", "fimul",
         "fisub", "comiss", "ucomiss", "comisd", "ucomisd", "jmp", "call", "fucomp", "fcomi", "mul", "div", "idiv", "fldcw"}
ENDS = {"ret", "retf", "int3", "hlt"}
STRINGS = ("rep", "movs", "stos", "cmps", "scas", "lods")
MASKS = {"BYTE": 0xff, "WORD": 0xffff}
VTABLE_AND_OBJECT = 24


# -- following the object ----------------------------------------------------
def step(op, args, regs, tree, out):
    """Run one instruction over `regs` {register or frame slot: value}; note fields in the set `out` unless it is None.

    A value is ("object", class key, offset), ("bits", class key, offset, shift) or ("frame",)."""
    def touch(value, offset, bits=None):
        at = value[2] + offset
        found = tree.at(value[1], at) if at >= VTABLE_AND_OBJECT else []
        if found and out is not None:
            if found[0].kind == "Bool":
                if bits:
                    bits <<= 8 * (at - found[0].offset)
                    out.update((f.owner, f.name) for f in found if f.mask & bits)
            else:
                out.add((found[0].owner, found[0].name))
        return found

    if op.startswith(STRINGS) and not op.startswith("movss") and (op.startswith("rep") or "es:" in args or op.startswith("lods")):
        for r in ("esi", "edi", "ecx") + (("eax",) if "lods" in op else ()):
            regs.pop(r, None)
        return
    part = args.split(",") if args else []
    mem = MEMORY.search(args)
    if op == "call":
        base = regs.get(mem.group(2)) if mem else None
        if base and base[0] == "object":
            touch(base, int(mem.group(6) or "0", 16))
        for r in ("eax", "ecx", "edx"):
            regs.pop(r, None)
        return
    if op == "mov" and args == "ebp,esp":
        regs["ebp"] = ("frame",)
        return
    if op == "leave":
        regs.pop("ebp", None)
        return
    if op in ("cdq", "mul", "div", "idiv"):
        regs.pop("edx", None)
        if op != "cdq":
            regs.pop("eax", None)
    if op == "xchg":
        for r in part:
            regs.pop(PARTS.get(r, (r, 0))[0], None)
    value = None
    if mem:
        offset = int(mem.group(6) or "0", 16) * (-1 if mem.group(5) == "-" else 1)
        base, index, stores = regs.get(mem.group(2)), mem.group(3), part[0].endswith("]")
        if base == ("frame",):
            if op == "mov" and not index and not stores:
                value = regs.get(offset)
            elif stores and op not in READS:
                kept = regs.get(part[1]) if op == "mov" and len(part) == 2 and not index else None
                if kept and kept != ("frame",):
                    regs[offset] = kept
                else:
                    regs.pop(offset, None)
        else:
            if not (base and base[0] == "object") and index and not mem.group(4):
                base = regs.get(index)
            if base and base[0] == "object":
                if op == "lea":
                    if offset:
                        touch(base, offset)
                    if not index:
                        value = ("object", base[1], base[2] + offset)
                else:
                    bits = None
                    if len(part) == 2 and HEX.match(part[1]) and op in ("test", "or", "and"):
                        width = MASKS.get(mem.group(1), 0xffffffff)
                        bits = int(part[1], 16) & width
                        if op == "and":
                            bits = ~bits & width
                    found = touch(base, offset, bits)
                    if found and op == "mov" and not stores:
                        f = found[0]
                        if f.kind == "Object" and f.ref in tree.classes and base[2] + offset == f.offset:
                            value = ("object", tree.classes[f.ref], 0)
                        elif f.kind == "Bool":
                            value = ("bits", base[1], base[2] + offset, 0)
    if not part or part[0].endswith("]"):
        return
    full, shift = PARTS.get(part[0], (part[0], 0))
    if full not in REGISTERS:
        return
    held = regs.get(full)
    if held and held[0] == "bits" and len(part) == 2 and op in ("test", "and", "or", "shr"):
        if HEX.match(part[1]):
            n = int(part[1], 16)
            if op == "shr":
                regs[full] = held[:3] + (held[3] + n,)
                return
            if n < 0x80000000:
                touch(held, 0, n << shift + held[3])
            if op in ("and", "or"):
                regs.pop(full)
            return
        if op == "test":
            return
    if op in READS or op == "xchg":
        return
    if op == "mov" and len(part) == 2 and not mem:
        value = regs.get(part[1])
    elif op in ("add", "sub") and len(part) == 2 and HEX.match(part[1]) and held and held[0] == "object":
        n = int(part[1], 16)
        n -= (n >> 31) << 32
        value = held[:2] + (held[2] + (n if op == "add" else -n),)
    # a flag loaded into al keeps its place: the bits of al are the low bits of the value
    if value and value != ("frame",) and (full == part[0] or value[0] == "bits" and not shift):
        regs[full] = value
    else:
        regs.pop(full, None)


def trace(insns, key, tree):
    """{(class, field)} a body uses when ecx holds an object of class `key`."""
    count = len(insns)
    where = {at: i for i, (_op, _args, at, _base) in enumerate(insns)}
    leaders, jumps = {0}, {}
    for i, (op, args, _at, base) in enumerate(insns):
        if op[0] == "j" or op.startswith("loop"):
            target = args.split()[-1] if args else ""
            j = where.get(int(target, 16) - base) if HEX.match(target) else None
            if j is not None:
                jumps[i] = j
                leaders.add(j)
            leaders.add(i + 1)
        elif op in ENDS:
            leaders.add(i + 1)
    leaders = sorted(x for x in leaders if x < count)
    stop = dict(zip(leaders, leaders[1:] + [count]))
    entry, switch = {0: {"ecx": ("object", key, 0)}} if count else {}, None

    def meet(a, b):
        return {r: v for r, v in a.items() if b.get(r) == v}

    def run(block, out):
        regs = dict(entry[block])
        for i in range(block, stop[block]):
            step(insns[i][0], insns[i][1], regs, tree, out)
        return regs

    def flow(work):
        nonlocal switch
        while work:
            block = work.pop()
            regs, last = run(block, None), stop[block] - 1
            op, args = insns[last][:2]
            after = [jumps[last]] if last in jumps else []
            if op == "jmp" and "[" in args:
                switch = regs if switch is None else meet(switch, regs)
            if op != "jmp" and op not in ENDS and stop[block] < count:
                after.append(stop[block])
            for b in after:
                new = dict(regs) if b not in entry else meet(entry[b], regs)
                if b not in entry or new != entry[b]:
                    entry[b] = new
                    work.append(b)
    flow([0] if count else [])
    for block in leaders:                       # the cases of a switch, reached through a table
        if block not in entry and switch is not None:
            entry[block] = dict(switch)
            flow([block])
    out = set()
    for block in leaders:
        if block in entry:
            run(block, out)
    return out


# -- two builds --------------------------------------------------------------
def class_of(name, tree):
    """AActor_Tick -> the key of Actor."""
    head = name.split("_")[0]
    return tree.classes.get(head[1:].lower()) if head[:1] in ("A", "U") else None


def targets(insns, va):
    return [(int(args, 16) - base + va) & 0xffffffff for op, args, _at, base in insns if op in ("call", "jmp") and HEX.match(args)]


class Side:
    """One build: names -> bodies, and the fields of a body and of its direct callees."""
    def __init__(self, tree, bodies, names):
        self.tree, self.bodies, self.names, self.memo = tree, bodies, names, {}
        self.by_hand = tree.by_hand()
        self.declared = {f.name.lower() for key in tree.classes.values() for f in tree.layout(key)[1]}

    def fields(self, va, key):
        if (va, key) not in self.memo:
            self.memo[va, key] = {f for f in trace(self.bodies[va], key, self.tree) if f[0] != "Object"}
        return self.memo[va, key]

    def below(self, va, key):
        out = set()
        for t in targets(self.bodies[va], va):
            if t != va and t in self.bodies:
                out |= self.fields(t, class_of(self.names.get(t, ""), self.tree) or key)
        return out

    def both(self, va, name):
        key = class_of(name, self.tree)
        return self.fields(va, key), self.below(va, key)


def image_side(xbe, system, functions):
    image = _module("xbe", "xbe.py").Xbe(xbe)
    blobs = {va: (va, image.read_va(va, size)) for va, (_n, size) in functions.items() if size}
    return Side(cl.Tree(system), sn.disassemble({va: b for va, b in blobs.items() if b[1]}), {va: n for va, (n, _s) in functions.items()})


def stock_side(directory):
    """(side, {name: address}); the modules are put side by side because each DLL may prefer the same base."""
    single = sn.stock_build(directory)[0]
    bodies, names, places = {}, {}, {}
    for i, module in enumerate(sn.MODULES):
        dll = lv.Runtime(os.path.join(directory, module + ".dll"), module)
        shift = (i + 1) << 28
        got = sn.disassemble({rva: (rva, dll.mem[rva:rva + size]) for rva, size in dll.size.items()})
        bodies.update({shift + rva: insns for rva, insns in got.items()})
        names.update({shift + rva: bn.plain(s) for rva, s in dll.symbol.items() if bn.plain(s)})
        places[module] = shift - dll.base
    found = {name: places[key[0]] + key[1] for name, key in single.items() if places[key[0]] + key[1] in bodies}
    return Side(cl.Tree(directory), bodies, names), found


def verdict(a, b, unsure=frozenset()):
    """a, b: (fields, fields of direct callees) -> (verdict, shared, only a, only b); `unsure`: classes with a header by hand"""
    low = [{(c.lower(), f.lower()): (c, f) for c, f in part} for part in a + b]
    shared = set(low[0]) & set(low[2])
    only_a = {low[0][k] for k in set(low[0]) - set(low[2]) - set(low[3]) if k[0] not in unsure}
    only_b = {low[2][k] for k in set(low[2]) - set(low[0]) - set(low[1]) if k[0] not in unsure}
    return "differs" if only_a or only_b else "agrees" if shared else "no evidence", shared, only_a, only_b


def spell(fields):
    return ";".join("%s.%s" % f for f in sorted(fields))


def generate(args):
    builds = dict(spec.split("=", 1) for spec in args.build)
    if BASE not in builds:
        sys.exit("--build %s=DIR is the baseline and is required" % BASE)
    functions = lv.function_names(args.functions)
    paired = [(int(r["address"], 16), r["name"], r["verdict"]) for r in sn.load(args.out)[0]]
    functions.update({va: (name, functions[va][1]) for va, name, _v in paired})
    image = image_side(args.xbe, args.system, functions)
    stock = {label: stock_side(path) for label, path in builds.items()}
    base, places = stock[BASE]
    rows, control = [], []

    def count(label, results):
        c = collections.Counter()
        for v, shared, _a, _b in results:
            c[v] += 1
            c["agrees_on_3"] += v == "agrees" and len(shared) >= 3
        control.append({"against": label, "agrees": c["agrees"], "differs": c["differs"], "no_evidence": c["no evidence"],
                        "agrees_on_3": c["agrees_on_3"]})
    usable = [(va, n, v) for va, n, v in paired if va in image.bodies and n in places and class_of(n, image.tree) and class_of(n, base.tree)]
    for va, name, constants in usable:
        a, b = image.both(va, name), base.both(places[name], name)
        v, shared, here, there = verdict(a, b, image.by_hand | base.by_hand)
        rows.append({"address": "0x%08x" % va, "name": name, "by_constants": constants, "verdict": v, "shared": len(shared),
                     "here": len(a[0]), "stock": len(b[0]), "only_here": spell(here), "only_stock": spell(there),
                     "undeclared_in_stock": spell(f for f in here if f[1].lower() not in base.declared),
                     "undeclared_here": spell(f for f in there if f[1].lower() not in image.declared)})
    everywhere = [(va, n) for va, n, _v in usable if all(n in p for _s, p in stock.values())]
    for label, (side, where) in stock.items():
        count("the game against " + label, [verdict(image.both(va, n), side.both(where[n], n), image.by_hand | side.by_hand) for va, n in everywhere])
    peers = collections.defaultdict(list)
    for va, name, _v in usable:
        peers[name.split("_")[0]].append((va, name))
    count("the game against %s, the next function of the class" % BASE, [
        verdict(image.both(va, n), base.both(places[other], other), image.by_hand | base.by_hand) for group in peers.values()
        for (va, n), (_va, other) in zip(group, group[1:])])
    for label, (side, where) in stock.items():
        if label == BASE:
            continue
        kinds = {"unchanged": [], "changed": []}
        for name, at in places.items():
            if name in where and class_of(name, base.tree) and class_of(name, side.tree):
                same = shape(base.bodies[at]) == shape(side.bodies[where[name]])
                kinds["unchanged" if same else "changed"].append(verdict(base.both(at, name), side.both(where[name], name),
                                                                          base.by_hand | side.by_hand))
        for kind in ("changed", "unchanged"):
            count("stock %s against %s, %s code" % (BASE, label, kind), kinds[kind])
    lv.write_csv(os.path.join(args.out, "stock_field_diff.csv"), FIELDS, rows)
    lv.write_csv(os.path.join(args.out, "stock_field_control.csv"), CONTROL_FIELDS, control)


def shape(insns):
    """The instructions without their numbers: offsets and addresses move between builds, operations do not."""
    return [(op, re.sub(r"0x[0-9a-f]+", "#", args)) for op, args, _at, _base in insns]


# -- reporting ---------------------------------------------------------------
def load(directory):
    return [lv.read_csv(os.path.join(directory, n)) for n in ("stock_field_diff.csv", "stock_field_control.csv")]


def report(rows, control):
    cross = collections.Counter((r["by_constants"], r["verdict"]) for r in rows)
    out = ["| by constants | fields agree | fields differ | no field evidence |", "|---|---:|---:|---:|"]
    out += ["| %s | %s |" % (c, " | ".join(str(cross[c, v]) for v in VERDICTS)) for c in sn.VERDICTS if any(cross[c, v] for v in VERDICTS)]
    out += ["| **all** | %s |" % " | ".join("**%d**" % sum(r["verdict"] == v for r in rows) for v in VERDICTS), "",
            "| compared | agrees | of them on 3 fields or more | differs | no evidence |", "|---|---:|---:|---:|---:|"]
    out += ["| %s | %s |" % (r["against"], " | ".join(r[k] for k in ("agrees", "agrees_on_3", "differs", "no_evidence"))) for r in control]
    for column, title in (("undeclared_in_stock", "Fields only the game declares, in functions 3236 has"),
                          ("undeclared_here", "Fields only 3236 declares, gone from functions the game has")):
        users = collections.defaultdict(lambda: (set(), set()))
        for r in rows:
            for owner, field in (f.split(".") for f in r[column].split(";") if f):
                users[owner][0].add(field)
                users[owner][1].add(r["name"])
        out += ["", "%s: %d fields, %d functions." % (title, sum(len(f) for f, _n in users.values()),
                                                      sum(bool(r[column]) for r in rows)), "",
                "| class | fields | used in |", "|---|---|---|"]
        out += ["| `%s` | %s | %s |" % (owner, *(", ".join("`%s`" % x for x in sorted(part)) for part in users[owner]))
                for owner in sorted(users)]
    return "\n".join(out)


def doc_block(path, text=None):
    return lv.doc_block(path, text, MARK)


class Toy:
    """Two classes for the synthetic cases: Box {A 0x20, flags One|Two 0x24, Link -> Box 0x28}."""
    classes = {"box": "box"}
    fields = [cl.Field("Box", "A", 0x20, 4, "Float", 0, None), cl.Field("Box", "One", 0x24, 4, "Bool", 1, None),
              cl.Field("Box", "Two", 0x24, 4, "Bool", 2, None), cl.Field("Box", "Link", 0x28, 4, "Object", 0, "box")]

    def at(self, _key, offset):
        return [f for f in self.fields if f.offset <= offset < f.offset + 4]


def check(args):
    bad = []

    def names(*code):
        return {f for _c, f in trace([(op, a, i, 0) for i, (op, a) in enumerate(code)], "box", Toy())}
    cases = [
        ({"A"}, [("mov", "esi,ecx"), ("fld", "DWORD PTR [esi+0x20]"), ("ret", "")]),
        ({"Two"}, [("test", "BYTE PTR [ecx+0x24],0x2"), ("ret", "")]),
        ({"Two"}, [("mov", "eax,DWORD PTR [ecx+0x24]"), ("shr", "eax,0x1"), ("test", "al,0x1"), ("ret", "")]),
        ({"Two"}, [("mov", "al,BYTE PTR [ecx+0x24]"), ("test", "al,0x2"), ("ret", "")]),
        ({"One"}, [("mov", "eax,DWORD PTR [ecx+0x24]"), ("or", "eax,0x1"), ("ret", "")]),
        ({"Link", "A"}, [("mov", "eax,DWORD PTR [ecx+0x28]"), ("mov", "eax,DWORD PTR [eax+0x20]"), ("ret", "")]),
        (set(), [("call", "0x99"), ("mov", "eax,DWORD PTR [ecx+0x20]"), ("ret", "")]),
        # an early return restores the register on its own path only
        ({"A"}, [("mov", "esi,ecx"), ("je", "0x4"), ("pop", "esi"), ("ret", ""), ("mov", "eax,DWORD PTR [esi+0x20]"), ("ret", "")]),
        # two ways in that disagree about esi
        (set(), [("je", "0x2"), ("mov", "esi,ecx"), ("mov", "eax,DWORD PTR [esi+0x20]"), ("ret", "")]),
        ({"A"}, [("push", "ebp"), ("mov", "ebp,esp"), ("mov", "DWORD PTR [ebp-0x4],ecx"), ("call", "0x99"),
                 ("mov", "edx,DWORD PTR [ebp-0x4]"), ("fld", "DWORD PTR [edx+0x20]"), ("ret", "")]),
    ]
    for i, (want, code) in enumerate(cases):
        got = names(*code)
        if got != want:
            bad.append("synthetic case %d traces %s" % (i, sorted(got)))
    a, b, c = ("Box", "A"), ("Box", "B"), ("box", "a")
    for want, x, y in (("agrees", ({a}, set()), ({c}, set())), ("agrees", ({a, b}, set()), ({a}, {b})),
                       ("differs", ({a, b}, set()), ({a}, set())), ("no evidence", (set(), set()), (set(), set()))):
        if verdict(x, y)[0] != want:
            bad.append("%s is %s, not %s" % ((x, y), verdict(x, y)[0], want))
    if verdict(({a}, set()), ({b}, set()), {"box"})[0] != "no evidence":
        bad.append("a class with a header by hand counts as a difference")
    rows, control = load(args.out)
    known = {r["address"]: r for r in sn.load(args.out)[0]}
    for r in rows:
        other = known.get(r["address"])
        if not other or (other["name"], other["verdict"]) != (r["name"], r["by_constants"]):
            bad.append("%s is stale against stock_native_diff.csv" % r["name"])
        if (r["verdict"] == "differs") != bool(r["only_here"] or r["only_stock"]):
            bad.append("%s: verdict and fields disagree" % r["name"])
    by = {r["against"]: r for r in control}
    right, wrong = by["the game against " + BASE], by["the game against %s, the next function of the class" % BASE]

    def share(r, k):
        return int(r[k]) / max(1, int(r["agrees"]) + int(r["differs"]))
    if share(right, "agrees") < 3 * share(wrong, "agrees") or share(right, "agrees_on_3") < 10 * share(wrong, "agrees_on_3"):
        bad.append("wrong pairs agree too often")
    for r in control:
        if "unchanged code" in r["against"] and int(r["differs"]) * 100 > int(r["agrees"]):
            bad.append("%s: changes where there are none" % r["against"])
    print("FAIL stock-field-diff: " + "; ".join(bad[:8]) if bad else
          "ok   stock-field-diff: %d pairs reconcile, controls hold; synthetic cases pass" % len(rows))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--system")
    ap.add_argument("--build", action="append", default=[], metavar="LABEL=DIR")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = doc_block(args.check_doc) == report(*load(args.out))
        print("ok   stock-field-diff: the page matches the artifacts" if ok else "FAIL stock-field-diff: the page is stale")
        return not ok
    if not (args.xbe and args.system):
        ap.error("--xbe and --system are required to generate")
    generate(args)
    if args.write_doc:
        doc_block(args.write_doc, report(*load(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
