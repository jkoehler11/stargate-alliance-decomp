#!/usr/bin/env python3
"""Methods of the plain C++ classes, named from the class tables of UT2004's Mac client (docs/LINEAGE_NAMES.md, PLAN 4.8).

A class like `FCollisionOctree` is no UObject, so no registration names its table. The Mac client of build 3236 has a symbol for the
table of each such class, and every slot leads to a function with a name. GCC keeps two destructors in a table where the Xbox compiler
keeps one that also frees the object. After that the methods are in the same order.

A table of the image (`inventory/class_plain_tables.csv`) is the table of class C when both have the same number of slots and

* a constructor or destructor the map names after C stores the table, or
* a slot holds a body with the name of C's method in that slot.

A slot with another name, of a body only this table holds, refuses the table. So does a second class. When several tables fit one class,
only one that a constructor of the class stores is taken. A table with more slots than the Mac's lines up as far as its last known method.

A body only this table holds takes the name of its slot. A body several tables share takes it when it is in the same slot of all of them,
none is the table of a UObject, and the Mac says one of them inherits it. A name of a base class on a body only one table holds is
refused: the game has an override there. Overloads are refused, because the two compilers order them differently.

The control takes each slot whose body has a name already, finds the class without that slot, and compares.

    plain-class-names.py --xbe DUMP/default.xbe --mac ut2004-bin --write-doc [--apply]
    plain-class-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import bisect
import collections
import importlib.util
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import source_labels  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn, lnm = _load("renderer_names", "renderer-names.py"), _load("linux_name_match", "linux-name-match.py")
lm, lv = rn.lm, rn.lv
PLAIN = os.path.join(lv.ROOT, "inventory", "class_plain_tables.csv")
OUT = os.path.join(lv.ROOT, "inventory", "plain_class_names.csv")
DOC = os.path.join(lv.ROOT, "docs", "LINEAGE_NAMES.md")
MARK = ("<!-- generated:plain-class-names -->", "<!-- /generated:plain-class-names -->")
COLUMNS = ["table", "class", "found_by", "slot", "address", "size", "name", "verdict"]
TAG = "the Mac client's class table names it"
NAMED, ADDED, RIGHT, WRONG = "named", "added", "control: right", "control: wrong"
OWNER = re.compile(r"(?:deleting_)?[cd]tor_(\w+)$")
PURE = "pure"


def mac_tables(path):
    """{class: [name of each slot]} for the plain classes; two destructors in a row are one slot."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] != b"\xfe\xed\xfa\xce":
        sys.exit("%s is no 32-bit PowerPC Mach-O file" % path)
    segments, at = [], 28
    for _ in range(struct.unpack_from(">I", data, 16)[0]):
        command, size = struct.unpack_from(">II", data, at)
        if command == 1:
            segments.append(struct.unpack_from(">4I", data, at + 24))
        at += size
    lines = subprocess.run(["llvm-nm", path], capture_output=True, text=True, check=True).stdout.splitlines()
    symbols = [(int(p[0], 16), p[2]) for p in (line.split(" ") for line in lines) if len(p) == 3 and p[1] in "TtSsDd" and not p[2].endswith(".eh")]
    texts = subprocess.run(["c++filt"], input="\n".join(s.removeprefix("_") for _va, s in symbols), capture_output=True, text=True,
                           check=True).stdout.splitlines()
    at_, tables = {}, {}
    for (va, _s), text in zip(symbols, texts):
        m = re.match(r"vtable for (F\w+)$", text)
        if m:
            tables[m[1]] = va
        elif " for " not in text:
            at_.setdefault(va, text)
    edges = sorted({va for va, _s in symbols})
    out = {}
    for cls, va in tables.items():
        k = bisect.bisect_right(edges, va)
        end = edges[k] if k < len(edges) else va
        blob = next((data[fo + va - a:fo + end - a] for a, n, fo, fs in segments if a <= va and end <= a + min(n, fs)), b"")
        slots = []
        for p in struct.unpack(">%dI" % (len(blob) // 4), blob[:len(blob) // 4 * 4])[2:]:
            text = at_.get(p, "")
            name = PURE if "pure" in text else lnm.short_name(text) if text else None
            if name and name.startswith("dtor_"):
                if slots and slots[-1] == "deleting_" + name:
                    continue
                name = "deleting_" + name
            slots.append(name)
        while slots and slots[-1] is None:
            slots.pop()
        if slots:
            out[cls] = slots
    return out


def solve(tables, mac, names, stores, objects=()):
    """[row] for every slot of a table whose class is certain. `names` holds real names only, `stores` {table: classes whose constructor
    stores it}, `objects` the tables that belong to a UObject."""
    held = collections.defaultdict(set)
    for table, bodies in tables.items():
        for i, va in enumerate(bodies):
            held[va].add((table, i))

    def class_of(table, skip=None):
        """(class, evidence, number of slots that line up), or None."""
        found = []
        for cls, slots in mac.items():
            more = len(tables[table]) - len(slots)
            if more < 0:
                continue
            pairs = [(i, va, n) for i, (va, n) in enumerate(zip(tables[table], slots)) if n and n != PURE and i != skip and va in names]
            good = [i for i, va, n in pairs if names[va] == n and n.startswith(cls + "_")]
            deep = max(good, default=-1) + 1 if more else len(slots)
            bad = [i for i, va, n in pairs if i < deep and names[va] != n and len(held[va]) == 1 and not n.startswith("deleting_")]
            built = cls in stores.get(table, ())
            if deep and not bad and (good or built):
                found.append((cls, "slot %s" % " ".join(map(str, good)) if good else "constructor", deep, built))
        return found[0] if len(found) == 1 else None
    sure = {t: c for t, c in ((t, class_of(t)) for t in tables if t not in objects) if c}
    claimed = collections.defaultdict(list)
    for t, c in sure.items():
        claimed[c[0]].append(t)
    for claimants in claimed.values():
        built = [t for t in claimants if sure[t][3]]
        for t in claimants if len(claimants) > 1 else ():
            if built != [t]:
                del sure[t]

    def inherited(va):
        """The one name for a body several tables share: the same slot everywhere, and a base class's method for one of them."""
        if len({i for _t, i in held[va]}) > 1 or any(t in objects for t, _i in held[va]):
            return None
        said = {(sure[t][0], mac[sure[t][0]][i]) for t, i in held[va] if t in sure and i < sure[t][2]}
        found = {n for _c, n in said}
        return found.pop() if len(found) == 1 and any(n and not n.startswith((c + "_", "deleting_")) for c, n in said) else None
    rows, done = [], set()
    for table in sorted(sure):
        for i, va in enumerate(tables[table][:sure[table][2]]):
            known = names.get(va, "")
            cls, how, deep, _built = (class_of(table, i) if known else sure[table]) or ("", "", 0, False)
            if va in done or i >= deep:
                continue
            name, alone = mac[cls][i], len(held[va]) == 1
            if not name or name == PURE or (known and not alone and inherited(va) != name):
                continue
            own = name.startswith((cls + "_", "deleting_"))
            if known:
                verdict = RIGHT if known == name else WRONG
            elif not alone and inherited(va) != name:
                verdict = "refused: another table holds the body"
            elif alone and not own:
                verdict = "refused: the class overrides it only here"
            elif mac[cls].count(name) > 1:
                verdict = "refused: an overload"
            else:
                verdict = NAMED
            done.add(va)
            rows.append({"table": "0x%08x" % table, "class": cls, "found_by": how, "slot": i, "address": "0x%08x" % va, "name": name, "verdict": verdict})
    return rows


def generate(args):
    own = {int(r["address"], 16) for r in lv.read_csv(lm.BOUNDARIES) if r["action"] == "add" and TAG in r["evidence"]}
    mine = own | {int(r["address"], 16) for r in lv.read_csv(args.overrides) if TAG in r["evidence"]}
    functions = {va: f for va, f in lv.function_names(args.functions).items() if va not in own}
    labels = source_labels.load()
    names = {va: n for va, (n, _s) in functions.items() if va not in mine and not rn.PLACEHOLDER.match(n) and labels.get(va) != n}
    xbe = _load("xbe", "xbe.py").Xbe(args.xbe)
    tables = {}
    for r in lv.read_csv(PLAIN):
        va, n = int(r["table_va"], 16), int(r["slots"])
        tables[va] = struct.unpack("<%dI" % n, xbe.read_va(va, 4 * n))
    stores = collections.defaultdict(set)
    for va, (name, size) in functions.items():
        m = OWNER.match(name)
        if m and va not in mine:
            blob = xbe.read_va(va, size)
            for table in tables:
                if struct.pack("<I", table) in blob:
                    stores[table].add(m[1])
    # A body that a UObject's table holds too was folded by the linker.
    objects = {int(r["table_va"], 16) for r in lv.read_csv(lv.TABLES)} - set(tables)
    for r in lv.read_csv(lv.TABLES):
        va, n = int(r["table_va"], 16), int(r["slots"])
        if va in objects:
            tables[va] = struct.unpack("<%dI" % n, xbe.read_va(va, 4 * n))
    rows = solve(tables, mac_tables(args.mac), names, stores, objects)
    starts = [int(r["address"], 16) for r in rows if int(r["address"], 16) not in functions]
    sizes = lm.measure(starts, xbe.read_va, lm.limits(starts, functions))
    # A row the map has for an assert inside a body cuts the body in two. Such a row gives way when the whole body closes behind it.
    edges, tails = sorted(functions), {}
    for va in starts:
        if va in sizes:
            continue
        k = bisect.bisect_right(edges, va)
        if k + 1 < len(edges) and labels.get(edges[k]) == functions[edges[k]][0]:
            rest = {v: f for v, f in functions.items() if v != edges[k]}
            got = lm.measure([va], xbe.read_va, lm.limits([va], rest)).get(va)
            if got and va + got >= edges[k] + functions[edges[k]][1]:
                sizes[va], tails[edges[k]] = got, va
    taken = collections.Counter(n for va, (n, _s) in functions.items() if va not in mine)
    for r in rows:
        va = int(r["address"], 16)
        r["size"] = functions[va][1] if va in functions else sizes.get(va, "")
        if r["verdict"] == NAMED and taken[r["name"]]:
            r["verdict"] = "refused: the name is taken"
        elif r["verdict"] == NAMED and va not in functions:
            r["verdict"] = ADDED if va in sizes else "refused: the end is not certain"
    added = {int(r["address"], 16) for r in rows if r["verdict"] == ADDED}
    return rows, {fragment: va for fragment, va in tails.items() if va in added}


def evidence(r):
    return "%s: slot %s of the table of %s at %s, found by its %s; see tools/plain-class-names.py" % (TAG, r["slot"], r["class"], r["table"], r["found_by"])


def report(rows):
    done = [r for r in rows if r["verdict"] in (NAMED, ADDED)]
    out = ["| verdict | functions |", "|---|---:|"] + ["| %s | %d |" % kv for kv in sorted(collections.Counter(r["verdict"] for r in rows).items())]
    out += ["", "| class | table | found by | named | added to the map |", "|---|---|---|---:|---:|"]
    for table, cls, how in sorted({(r["table"], r["class"], r["found_by"]) for r in done}):
        n = collections.Counter(r["verdict"] for r in done if r["table"] == table)
        out.append("| `%s` | `%s` | %s | %d | %d |" % (cls, table, how, n[NAMED], n[ADDED]))
    return "\n".join(out)


def selftest():
    mac = {"FOne": ["deleting_dtor_FOne", "FOne_Get", "FOne_Set", "FOne_Put", "FOne_Put"], "FTwo": ["deleting_dtor_FTwo", "FTwo_Get", PURE],
           "FSix": ["FSix_A", "FSix_B", "FSix_C"], "FKid": ["FKid_A", "FSix_B", "FSix_C"], "FBig": ["FBig_A", "FBig_B", "FBig_C"]}
    # Table 1 has an anchor and an overload, 2 a constructor, 3 the right length and no evidence. Table 4 is a base and 5 its child: 41 is
    # inherited, and 52 is an override the Mac's class does not have. Table 6 has more slots than FBig and lines up to slot 1.
    tables = {1: (10, 11, 12, 13, 14), 2: (20, 21, 99), 3: (30, 31, 99), 4: (40, 41, 42), 5: (50, 41, 52), 6: (60, 61, 62, 63)}
    names = {11: "FOne_Get", 40: "FSix_A", 50: "FKid_A", 61: "FBig_B"}
    got = {int(r["address"], 16): (r["name"], r["verdict"]) for r in solve(tables, mac, names, {2: {"FTwo"}})}
    want = {10: ("deleting_dtor_FOne", NAMED), 12: ("FOne_Set", NAMED), 13: ("FOne_Put", "refused: an overload"), 14: ("FOne_Put", "refused: an overload"),
            20: ("deleting_dtor_FTwo", NAMED), 21: ("FTwo_Get", NAMED), 41: ("FSix_B", NAMED), 42: ("FSix_C", NAMED),
            52: ("FSix_C", "refused: the class overrides it only here"), 60: ("FBig_A", NAMED)}
    return [] if got == want else ["synthetic tables: %r" % got]


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    done = [r for r in rows if r["verdict"] in (NAMED, ADDED)]
    bad = selftest() + [r["address"] for r in done if names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += [n for n, k in collections.Counter(r["name"] for r in done).items() if k > 1]
    if bad or not done:
        print("FAIL plain-class-names: %s" % ", ".join(map(str, bad[:8])))
        return 1
    n = collections.Counter(r["verdict"] for r in rows)
    print("ok   plain-class-names: %d named, %d of them added to the map; control %d right, %d wrong" % (len(done), n[ADDED], n[RIGHT], n[WRONG]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--mac", help="ut2004-bin of the Mac client, build 3236")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out))
        print("ok   plain-class-names: the page matches the artifact" if ok else "FAIL plain-class-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.mac:
        ap.error("--xbe and --mac are required to generate")
    rows, tails = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        done = {NAMED: rn.NAMED, ADDED: rn.ADDED}
        rn.apply([dict(r, verdict=done[r["verdict"]]) for r in rows if r["verdict"] in done], tails, args, evidence, "plain-class-names.py")
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
