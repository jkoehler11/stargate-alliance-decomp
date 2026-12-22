#!/usr/bin/env python3
"""Names for methods that override a named one, read from the class tables (docs/LINEAGE_NAMES.md, PLAN 4.6 and 4.8).

Slot 35 of every actor's class table is `Tick`: a class that overrides a method puts its own body in the slot the base class
gave it. So one name in a slot names the bodies every related class has there. `tools/lineage-vtable-names.py` used this once,
with the names of that day. Many base methods got their names later, from exports, labels and the Linux and Mac clients.

* A *family* is one slot of the highest class that has it, with every class below it. All its bodies are one method.
* A *witness* is a body of the family with a name from elsewhere: not from this tool, not from the alignment's own overrides.
* A body that fills two slots, or slots of unrelated classes, is folded by the linker. It is no witness and gets no name.
* One witness is enough and two that disagree refuse the family.

The control asks each witness's name of the other witnesses of its family.

    slot-override-names.py --xbe DUMP/default.xbe --write-doc [--apply]
    slot-override-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import collections
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import source_labels  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn = _load("renderer_names", "renderer-names.py")
lv = rn.lv
OUT = os.path.join(lv.ROOT, "inventory", "slot_override_names.csv")
DOC = os.path.join(lv.ROOT, "docs", "LINEAGE_NAMES.md")
MARK = ("<!-- generated:slot-override-names -->", "<!-- /generated:slot-override-names -->")
COLUMNS = ["address", "size", "class", "slot", "family", "method", "witnesses", "name", "verdict"]
NAMED, RIGHT, WRONG = "named", "control: right", "control: wrong"
TAG = "the class table says which method it overrides"
OWNER = re.compile(r"^([AU])(\w+)_(?:InternalConstructor|StaticClass|GetPrivateStaticClass|InitializePrivateStaticClass)$")
INHERITED = re.compile(r"fork-class override|fork override")


def families(tables, parents):
    """{(top table, slot): {table: body}}; the top is the highest ancestor whose table is long enough to have the slot."""
    out = collections.defaultdict(dict)
    for t, slots in tables.items():
        chain = [t]
        while parents.get(chain[-1]) in tables:
            chain.append(parents[chain[-1]])
        for i, va in enumerate(slots):
            top = [c for c in chain if i < len(tables[c])][-1]
            out[top, i][t] = va
    return out


def solve(tables, parents, classes, names, prefix, witness, open_):
    """Rows for the bodies in `open_` and for every witness that another witness can be asked about."""
    where = collections.defaultdict(set)
    for t, slots in tables.items():
        for i, va in enumerate(slots):
            where[va].add((t, i))

    def owner(va):
        """The one class all holders of the body descend from, if it holds the body too and always in one slot."""
        holders = {t for t, _i in where[va]}
        if len({i for _t, i in where[va]}) != 1:
            return None
        for t in holders:
            below = {h for h in holders if t in ancestry(h)}
            if below == holders:
                return t
        return None

    def ancestry(t):
        while t is not None:
            yield t
            t = parents.get(t)

    rows = []
    for (top, slot), bodies in families(tables, parents).items():
        owned = {va: owner(va) for va in set(bodies.values())}
        # `<class>_<method>` of the class that owns the body; the class may have an underscore of its own.
        said = {va: names[va][len(prefix[classes[t]]) + 1:] for va, t in owned.items()
                if t and va in witness and classes[t] in prefix and names.get(va, "").startswith(prefix[classes[t]] + "_")}
        for va, t in owned.items():
            if not t or (va not in open_ and va not in said):
                continue
            others = {m for w, m in said.items() if w != va}
            if not others:
                continue
            method = others.pop() if len(others) == 1 else ""
            row = {"class": classes[t], "slot": slot, "family": classes[top], "method": method,
                   "witnesses": sum(w != va for w in said), "name": "%s_%s" % (prefix.get(classes[t], ""), method) if method else ""}
            if va in said:
                verdict = RIGHT if said[va] == method else WRONG
            else:
                verdict = NAMED if method and classes[t] in prefix else "refused: the witnesses disagree" if not method else "refused: no prefix"
            rows.append((va, dict(row, verdict=verdict)))
    return rows


def generate(args):
    names = {va: n for va, (n, _s) in lv.function_names(args.functions).items()}
    sizes = {va: s for va, (_n, s) in lv.function_names(args.functions).items()}
    evidence_of = {int(r["address"], 16): r["evidence"] for r in lv.read_csv(args.overrides)}
    own = {va for va, e in evidence_of.items() if TAG in e}
    labels = source_labels.load()
    xbe = _load("xbe", "xbe.py").Xbe(args.xbe)
    classes = {int(r["table_va"], 16): r["class"] for r in lv.read_csv(lv.TABLE_NAMES)}
    tables = {int(r["table_va"], 16): struct.unpack("<%dI" % int(r["slots"]), xbe.read_va(int(r["table_va"], 16), 4 * int(r["slots"])))
              for r in lv.read_csv(lv.TABLES) if int(r["table_va"], 16) in classes}
    parents = {int(r["table_va"], 16): int(r["parent_va"], 16) for r in lv.read_csv(lv.EDGES) if r["parent_va"]}
    prefix = {m[2]: m[1] + m[2] for m in map(OWNER.match, names.values()) if m}
    open_ = {va for va, n in names.items() if rn.PLACEHOLDER.match(n) or labels.get(va) == n or va in own}
    witness = {va for va in names if va not in open_ and not INHERITED.search(evidence_of.get(va, ""))}
    rows = [dict(r, address="0x%08x" % va, size=sizes[va]) for va, r in sorted(solve(tables, parents, classes, names, prefix, witness, open_))]
    taken = collections.Counter(n for va, n in names.items() if va not in own)
    taken.update(r["name"] for r in rows if r["verdict"] == NAMED)
    for r in rows:
        if r["verdict"] == NAMED and taken[r["name"]] > 1:
            r["verdict"] = "refused: the name is taken"
    return rows


def evidence(r):
    return "%s: slot %s of %s is %s in %s other bodies of the classes below %s; see tools/slot-override-names.py" % (
        TAG, r["slot"], r["class"], r["method"], r["witnesses"], r["family"])


def report(rows):
    n = collections.Counter(r["verdict"] for r in rows)
    return "\n".join(["| verdict | functions |", "|---|---:|"] + ["| %s | %d |" % x for x in sorted(n.items(), key=lambda x: (-x[1], x[0]))])


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    named = [r for r in rows if r["verdict"] == NAMED]
    bad = [r["address"] for r in named if names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += [n for n, k in collections.Counter(r["name"] for r in named).items() if k > 1]
    # Base 1 with children 2 and 3. Slot 1 has two names that agree, slot 2 two that do not, and body 99 is in two slots.
    tables = {1: (10, 11, 12), 2: (10, 21, 22, 99), 3: (30, 31, 32, 99, 99)}
    got = solve(tables, {2: 1, 3: 1}, {1: "Base", 2: "Two", 3: "Three"},
                {10: "ABase_Init", 11: "ABase_Tick", 12: "ABase_Draw", 21: "ATwo_Tick", 22: "ATwo_Paint", 30: "FUN_30", 31: "FUN_31", 32: "FUN_32", 99: "FUN_99"},
                {c: "A" + c for c in ("Base", "Two", "Three")}, {10, 11, 12, 21, 22}, {30, 31, 32, 99})
    want = {30: ("AThree_Init", NAMED), 31: ("AThree_Tick", NAMED), 32: ("", "refused: the witnesses disagree"), 11: ("ABase_Tick", RIGHT),
            21: ("ATwo_Tick", RIGHT), 12: ("ABase_Paint", WRONG), 22: ("ATwo_Draw", WRONG)}
    if {va: (r["name"], r["verdict"]) for va, r in got} != want:
        bad.append("synthetic tables: %r" % got)
    if bad or not named:
        print("FAIL slot-override-names: %s" % ", ".join(map(str, bad[:8])))
        return 1
    n = collections.Counter(r["verdict"] for r in rows)
    print("ok   slot-override-names: %d named; control %d right, %d wrong" % (len(named), n[RIGHT], n[WRONG]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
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
        print("ok   slot-override-names: the page matches the artifact" if ok else "FAIL slot-override-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe:
        ap.error("--xbe is required to generate")
    rows = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        rn.apply([dict(r, verdict=rn.NAMED) for r in rows if r["verdict"] == NAMED], {}, args, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
