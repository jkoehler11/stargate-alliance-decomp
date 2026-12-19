#!/usr/bin/env python3
"""Functions the engine's class macros and class templates make, one set per native class (docs/LINEAGE_NAMES.md, PLAN 4.8).

`IMPLEMENT_CLASS` gives every native class the same functions. One of them, `GetPrivateStaticClass`, builds the class object and
passes the C++ name of the class, so its body says which class it belongs to. It passes the name without its first letter, and that
letter (`A` or `U`) still stands in front of it. Everything else follows from references:

* `InitializePrivateStaticClass` is called right after the getter's result is stored;
* `InternalConstructor` and `StaticConstructor` are the last two pointers the getter hands to `UClass`;
* the constructor is what `InternalConstructor` jumps to;
* the templates (`Cast`, `ConstructObject` ...) have one shape each and reach exactly one getter.

Nothing is guessed from a shape alone: a body needs the shape and the getter. A body two classes share is named only when one of
them is the base of all others. Functions the map lacks are measured with the rule of `tools/lineage-map-adds.py` and added.

    class-macro-names.py --xbe DUMP/default.xbe --build 3236=SYSTEM --write-doc [--apply]
    class-macro-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lm = _load("lineage_map_adds", "lineage-map-adds.py")
lv, sn = lm.lv, lm.sn

INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT = os.path.join(INVENTORY, "class_macro_names.csv")
CONTROL = os.path.join(INVENTORY, "class_macro_control.csv")
EDGES = os.path.join(INVENTORY, "class_super_edges.csv")
MARK = ("<!-- generated:class-macro-names -->", "<!-- /generated:class-macro-names -->")
COLUMNS = ["role", "class", "address", "size", "name", "verdict"]
ADDED, NAMED, KEPT, LABEL = "added", "named", "keeps its name", "keeps its label"
MISREAD = {"new": "system"}  # the older class readers took the allocation tag for the name; docs/NATIVE_CLASS_TREE.md has it
SIZEOF_UCLASS = "0x520"
PATTERN = {"GetPrivateStaticClass": "%s_GetPrivateStaticClass", "InitializePrivateStaticClass": "%s_InitializePrivateStaticClass",
           "InternalConstructor": "%s_InternalConstructor", "StaticConstructor": "%s_StaticConstructor", "constructor": "ctor_%s",
           "StaticClass": "%s_StaticClass", "Cast": "Cast_%s", "CastChecked": "CastChecked_%s",
           "ConstructObject": "ConstructObject_%s", "FindObjectChecked": "FindObjectChecked_%s",
           "TObjectIterator": "ctor_TObjectIterator_%s", "operator new (text name)": "%s_new_TCHAR",
           "operator new (FName)": "%s_new_FName"}
ADDRESS = re.compile(r"0x[0-9a-f]{5,}")


def number(text):
    return int(text, 16) if re.match(r"0x[0-9a-f]+$", text) else None


def mask(insns):
    return tuple((op, "" if op[0] == "j" or op == "call" and number(a) is not None else ADDRESS.sub("#", a)) for op, a, _t, _b in insns)


class Image:
    def __init__(self, xbe, functions):
        self.xbe, self.functions = xbe, functions
        self.insns = sn.disassemble({va: (va, xbe.read_va(va, n)) for va, (_name, n) in functions.items() if n > 0})

    def target(self, va, args, base):
        """Where a direct call or jump goes, through jump stubs. Offsets are relative to the body."""
        y = number(args)
        if y is None:
            return None
        y = (y - base + va) & 0xFFFFFFFF
        for _hop in range(4):
            try:
                raw = self.xbe.read_va(y, 5)
            except Exception:  # noqa: BLE001 - outside every section
                return y
            if raw[0] != 0xE9:
                return y
            y = (y + 5 + int.from_bytes(raw[1:], "little", signed=True)) & 0xFFFFFFFF
        return y

    def wide(self, va):
        try:
            raw = self.xbe.read_va(va, 160)
        except Exception:  # noqa: BLE001
            return ""
        text = raw.decode("utf-16-le", "ignore").split("\0")[0]
        return text if text and all(31 < ord(c) < 127 for c in text) else ""


def getters(image, text):
    """{getter: (C++ class name, InternalConstructor, StaticConstructor)}."""
    out = {}
    for va, insns in image.insns.items():
        pushed = [number(a) for op, a, _t, _b in insns if op == "push" and number(a) is not None]
        if int(SIZEOF_UCLASS, 16) not in pushed:
            continue
        names = [image.wide(v - 2) for v in pushed if v >= text[1] and image.wide(v - 2)[:1] in ("A", "U")
                 and image.wide(v - 2)[1:] == image.wide(v)]
        code = [v for v in pushed if text[0] <= v < text[1]]
        if len(names) == 1 and len(code) >= 3:
            out[va] = (names[0], code[2], code[1])  # behind the exception handler; a class flag pushed later may look like code
    return out


def uses(image, found):
    """What each body does with getters: {body: [(getter, slot, initialiser)]}."""
    out = collections.defaultdict(list)
    for va, insns in image.insns.items():
        for k, (op, a, _t, base) in enumerate(insns):
            if op != "call" or image.target(va, a, base) not in found:
                continue
            slot = init = None
            for op2, a2, _t2, base2 in insns[k + 1:k + 5]:
                m = re.match(r"(?:DWORD PTR )?ds:(0x[0-9a-f]+),eax$", a2)
                if op2 == "mov" and m:
                    slot = int(m.group(1), 16)
                if op2 == "call":
                    init = image.target(va, a2, base2)
                    break
            out[va].append((image.target(va, a, base), slot, init))
    return out


def template(image, va, insns):
    """The template a body is a copy of, by what it does besides reaching its getter."""
    ops = mask(insns)
    direct = [image.target(va, a, b) for op, a, _t, b in insns if op == "call" and number(a) is not None]
    named = {image.functions.get(y, ("",))[0] for y in direct if y}
    texts = {image.wide(number(a)) for op, a, _t, _b in insns if op == "push" and number(a) is not None}
    asserts = {number(a) for op, a, _t, _b in insns if op == "push"}
    walk = ("mov", "eax,DWORD PTR [eax+0x28]") in ops
    if len(insns) == 10 and len(direct) == 2 and ops[0][0] == "mov" and ops[-1] == ("ret", ""):
        return "StaticClass"
    if len(insns) == 32 and walk and len(direct) == 2 and ("mov", "esi,DWORD PTR [esp+0x8]") in ops:
        return "Cast"
    if walk and "Cast of %s to %s failed" in texts and len(insns) == 57:
        return "CastChecked"
    if walk and len(insns) == 42 and 0x51E in asserts and len(direct) == 5:
        return "ConstructObject"
    if len(insns) == 19 and "UObject_StaticFindObjectChecked" in named:
        return "FindObjectChecked"
    if len(insns) == 25 and 0x543 in asserts:
        return "TObjectIterator"
    if direct and direct[-1] == ALLOCATE and len(insns) in (24, 33):
        return "operator new (text name)" if len(insns) == 33 else "operator new (FName)"
    return ""


ALLOCATE = 0x0006C8A0  # eight arguments, the class first: UObject::StaticAllocateObject, which every class's operator new calls


def holder(classes, parent):
    """The one class that is an ancestor of (or is) every class in the set, or None."""
    def line(c):
        seen = []
        while c and c not in seen:
            seen.append(c)
            c = parent.get(c)
        return seen
    return next((c for c in sorted(classes) if all(c in line(d) for d in classes)), None)


def parents(found):
    full = {n[1:].lower(): n for n, _i, _s in found.values()}
    return {full[r["target_class"].lower()]: full.get(r["parent_class"].lower())
            for r in lv.read_csv(EDGES) if r["target_class"].lower() in full}


def table_targets():
    return {int(r["body_va"], 16) for r in lv.read_csv(os.path.join(INVENTORY, "xbe_class_table_slots.csv")) if r.get("body_va")}


def own_bodies():
    return {int(r["address"], 16) for r in lv.read_csv(lm.BOUNDARIES) if r["action"] == "add" and TAG in r["evidence"]}


TAG = "a function the class macros make"


def generate(args):
    from xbe import Xbe  # noqa: PLC0415 - dump reader
    xbe = Xbe(args.xbe)
    own = own_bodies()
    functions = {va: f for va, f in lv.function_names(args.functions).items() if va not in own}
    image = Image(xbe, functions)
    text = (min(functions), next(s["va"] + s["size"] for s in sections(xbe) if s["name"] == ".text"))
    found = getters(image, text)
    if len({n for n, _i, _s in found.values()}) != len(found):
        sys.exit("two getters hold one class name")
    parent, used = parents(found), uses(image, found)
    claims = collections.defaultdict(set)  # (role, address) -> classes
    slots = collections.defaultdict(set)
    for va, (cls, internal, static) in found.items():
        claims["GetPrivateStaticClass", va].add(cls)
        claims["InternalConstructor", internal].add(cls)
        claims["StaticConstructor", static].add(cls)
    for va, rows in used.items():
        for g, slot, init in rows:
            slots[slot].add(g)
            if init:
                claims["InitializePrivateStaticClass", init].add(found[g][0])
        kinds = {g for g, _s, _i in rows}
        role = template(image, va, image.insns[va]) if len(kinds) == 1 else ""
        if role:
            claims[role, va].add(found[next(iter(kinds))][0])
    new = [va for _role, va in claims if va not in functions]
    sizes = measure(new, xbe, functions)
    code = sn.disassemble({va: (va, xbe.read_va(va, n)) for va, n in sizes.items()})
    jumps, odd = {}, 0
    for (role, va), classes in list(claims.items()):
        if role != "InternalConstructor":
            continue
        body = code.get(va, ())
        if [op for op, _a, _t, _b in body] not in (["mov", "test", "je", "jmp", "ret"], ["mov", "test", "je", "push", "call", "ret"]):
            odd += 1  # the second form passes the constructor a default argument
        elif len(classes) == 1:
            _op, a, _t, base = body[-2]
            jumps[next(iter(classes))] = image.target(va, a, base)
    shared = collections.Counter(jumps.values())
    for cls, y in jumps.items():
        if shared[y] == 1:
            claims["constructor", y].add(cls)
    more = [va for _role, va in claims if va not in functions and va not in sizes]
    sizes.update(measure(more, xbe, functions, sizes))
    rows = []
    for (role, va), classes in sorted(claims.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        cls = next(iter(classes)) if len(classes) == 1 else holder(classes, parent)
        rows.append({"role": role, "class": cls or "", "address": "0x%08x" % va, "name": PATTERN[role] % cls if cls else "",
                     "size": functions[va][1] if va in functions else sizes.get(va, ""), "verdict": "" if cls else "refused: shared"})
    decide(rows, functions)
    control = controls(args, found, slots, jumps, functions)
    count = sum(role == "InternalConstructor" for role, _va in claims)
    control.append({"control": "InternalConstructor tests its argument and goes to one constructor", "right": count - odd, "wrong": odd,
                    "unknown": 0})
    lv.write_csv(args.out, COLUMNS, rows)
    lv.write_csv(args.control, ["control", "right", "wrong", "unknown"], control)
    return rows


def sections(xbe):
    return [{"name": s.name, "va": s.va, "size": s.vsize} for s in xbe.sections]


def measure(starts, xbe, functions, more=()):
    return lm.measure(starts, xbe.read_va, lm.limits(starts, functions, more))


def is_label(name):
    """The module and source file an assertion gives; module attribution reads it, so it stays."""
    return bool(MODULE.match(name))


MODULE = re.compile(r"(Core|Engine|Gui|IpDrv|Fire|Gameplay|XboxAudio|XboxDrv|XboxLive|D3DDrv|stargategame|stargatevehicles)_")


def decide(rows, functions):
    uses_of, roles = collections.Counter(r["name"] for r in rows if r["name"]), collections.Counter(r["address"] for r in rows)
    taken = {n: va for va, (n, _s) in functions.items()}
    for r in rows:
        va = int(r["address"], 16)
        if r["verdict"]:
            continue
        if roles[r["address"]] > 1:
            r["verdict"] = "refused: two roles"
        elif va in functions and functions[va][0] != r["name"] and not functions[va][0].startswith("FUN_"):
            r["verdict"] = LABEL if is_label(functions[va][0]) else KEPT
        elif uses_of[r["name"]] > 1 or taken.get(r["name"], va) != va:
            r["verdict"] = "refused: name already used"
        elif va in functions:
            r["verdict"] = NAMED
        else:
            r["verdict"] = ADDED if r["size"] else "refused: the end is not certain"


def controls(args, found, slots, jumps, functions):
    names = {n for n, _i, _s in found.values()}
    directory = dict(s.split("=", 1) for s in args.build)["3236"]
    stock = set()
    for f in sorted(os.listdir(directory)):
        if f.lower().endswith(".dll"):
            with open(os.path.join(directory, f), "rb") as fh:
                stock |= {m.decode() for m in re.findall(rb"\?PrivateStaticClass@(\w+)@@", fh.read())}
    bare = {n[1:].lower(): n for n in stock}
    rows = [{"control": "class name and its first letter, against 3236's exports", "right": sum(n in stock for n in names),
             "wrong": sum(n not in stock and n[1:].lower() in bare for n in names),
             "unknown": sum(n[1:].lower() not in bare for n in names)}]
    edge = {int(r["target_slot"], 16): r["target_class"].lower() for r in lv.read_csv(EDGES)}
    edge = {s: MISREAD.get(n, n) for s, n in edge.items()}
    by_slot = {s: found[next(iter(g))][0][1:].lower() for s, g in slots.items() if s and len(g) == 1}
    rows.append({"control": "class of a class pointer, against inventory/class_super_edges.csv",
                 "right": sum(edge.get(s) == n for s, n in by_slot.items()),
                 "wrong": sum(s in edge and edge[s] != n for s, n in by_slot.items()), "unknown": sum(s not in edge for s in by_slot)})
    ctor = {functions[y][0][5:].lower(): c for c, y in jumps.items() if y in functions and functions[y][0].startswith("ctor_")}
    ctor = {MISREAD.get(n, n): c for n, c in ctor.items()}
    rows.append({"control": "constructor behind InternalConstructor, against the name it has from its class table",
                 "right": sum(n in (c.lower(), c[1:].lower()) for n, c in ctor.items()),
                 "wrong": sum(n not in (c.lower(), c[1:].lower()) for n, c in ctor.items()), "unknown": len(jumps) - len(ctor)})
    return rows


def evidence(r):
    return "%s: %s of %s; see tools/class-macro-names.py" % (TAG, r["role"], r["class"])


def apply(rows, args):
    lv.apply_names([dict(r, verdict=lv.NAMED) for r in rows if r["verdict"] == NAMED], args.functions, args.overrides,
                   lambda r: "inferred: " + evidence(r))
    have = {r["address"] for r in lv.read_csv(lm.BOUNDARIES)} | {r["address"].lower() for r in lv.read_csv(args.overrides)}
    new = [r for r in rows if r["verdict"] == ADDED and r["address"] not in have]
    with open(lm.BOUNDARIES, "a", newline="") as b, open(args.overrides, "a", newline="") as o:
        bw, ow = csv.writer(b, lineterminator="\n"), csv.writer(o, lineterminator="\r\n")
        for r in new:
            why = "%s; %s bytes to the return or jump no branch passes" % (evidence(r), r["size"])
            bw.writerow([r["address"], "add", r["name"], r["size"], why])
            ow.writerow([r["address"], r["name"], "added to the map by symbols/xbe_boundaries.csv: " + why] + [""] * 6 + [r["size"]])
    print("boundaries: +%d rows" % len(new))


def report(rows, control):
    verdicts = [ADDED, NAMED, LABEL, KEPT]
    count = collections.Counter((r["role"], r["verdict"] if r["verdict"] in verdicts else "refused") for r in rows)
    out = ["| function | added to the map | named | has a source label | has another name | refused |", "|---|---:|---:|---:|---:|---:|"]
    for role in PATTERN:
        out.append("| `%s` | %s |" % (PATTERN[role] % "Class", " | ".join(str(count[role, v]) for v in verdicts + ["refused"])))
    out.append("| **all** | %s |" % " | ".join(str(sum(n for (_r, w), n in count.items() if w == v)) for v in verdicts + ["refused"]))
    out += ["", "| control | right | wrong | unknown |", "|---|---:|---:|---:|"]
    out += ["| %(control)s | %(right)s | %(wrong)s | %(unknown)s |" % r for r in control]
    return "\n".join(out)


def selftest():
    bad = []
    up = {"AActor": "UObject", "APawn": "AActor", "UModel": "UObject"}
    for want, classes in (("AActor", {"AActor", "APawn"}), (None, {"APawn", "UModel"}), ("UObject", {"UObject", "APawn"})):
        if holder(classes, up) != want:
            bad.append("holder %r" % classes)
    functions = {1: ("FUN_1", 5), 2: ("Core_UnObj", 5), 3: ("AActor_Tick", 5)}
    rows = [{"address": "0x%08x" % k, "name": n, "size": s, "verdict": ""}
            for k, n, s in ((1, "Cast_A", 5), (2, "Cast_B", 5), (3, "Cast_C", 5), (4, "Cast_D", 14), (5, "Cast_E", ""), (6, "AActor_Tick", 3))]
    decide(rows, functions)
    if [r["verdict"] for r in rows] != [NAMED, LABEL, KEPT, ADDED, "refused: the end is not certain", "refused: name already used"]:
        bad.append("verdicts %r" % [r["verdict"] for r in rows])
    return bad


def check(args):
    bad, rows = selftest(), lv.read_csv(args.out)
    names = lv.function_names(args.functions)
    bounds = {r["address"]: r for r in lv.read_csv(lm.BOUNDARIES) if r["action"] == "add"}
    for r in rows:
        if r["verdict"] in (ADDED, NAMED) and names.get(int(r["address"], 16), ("", 0)) != (r["name"], int(r["size"])):
            bad.append("%(address)s is not %(name)s, %(size)s bytes, in the map" % r)
        if r["verdict"] == ADDED and bounds.get(r["address"], {}).get("target") != r["name"]:
            bad.append("%(address)s has no boundary row" % r)
    bad += ["control fails: %(control)s" % r for r in lv.read_csv(args.control) if int(r["wrong"]) or not int(r["right"])]
    if bad:
        print("FAIL class-macro-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   class-macro-names: %d rows, %d bodies added and %d named, each in the map; synthetic cases pass"
          % (len(rows), sum(r["verdict"] == ADDED for r in rows), sum(r["verdict"] == NAMED for r in rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--build", action="append", default=[], metavar="LABEL=SYSTEM")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--control", default=CONTROL)
    ap.add_argument("--write-doc", nargs="?", const=lv.DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=lv.DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out), lv.read_csv(args.control))
        print("ok   class-macro-names: the page matches the artifact" if ok else
              "FAIL class-macro-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.build:
        ap.error("--xbe and --build are required to generate")
    bad = selftest()
    if bad:
        sys.exit("selftest: " + "; ".join(bad))
    rows = generate(args)
    if args.apply:
        apply(rows, args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
