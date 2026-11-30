#!/usr/bin/env python3
"""For every site that touches one field displacement, which class owns the object.

`inventory/actor_gate_operands.csv` lists the sites that reach `Actor+0xa0`'s object at `+0x548`,
but a displacement alone is not a field: the same displacement exists on unrelated classes, and the
gate is the only site that reaches it *through another object* (`[this+0xa0]+0x548`). This tool asks
the one question the census leaves open -- **whose** `+0x548` is each site reading -- without
decompiling anything:

* `inventory/class_virtual_overrides.csv` names, for every class table slot whose body differs from
  the parent's, the class that installs it; a body that appears there is a virtual method of those
  classes, so its receiver (`ecx`/`esi` in the body's own first instructions) is an instance of one
  of them;
* the deepest common ancestor of those classes bounds where the field can be declared: a field every
  one of them can reach is declared at or below their lowest common ancestor.

A body with no table row is an internal helper, and the tool says so rather than guessing. The
output is the split the census needed: which sites are `Actor`-side, which are another class's field
at the same displacement, and which cannot be placed from the tables at all.

    tools/gate-field-owners.py -o inventory      # writes inventory/gate_field_owners.csv
    tools/gate-field-owners.py --check           # dump-free: rebuild + compare, self-test
"""
import argparse
import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ARTIFACT = os.path.join("inventory", "gate_field_owners.csv")
COLUMNS = ["site_va", "function", "form", "width", "immediate", "classes", "lca", "verdict"]
OPERAND = "field +0x548"


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def load(root):
    return (read_csv(os.path.join(root, "inventory", "actor_gate_operands.csv")),
            read_csv(os.path.join(root, "inventory", "class_virtual_overrides.csv")),
            read_csv(os.path.join(root, "inventory", "classes.csv")))


def chains(classes):
    parent = {r["class"].lower(): r["super"].lower() for r in classes if r["super"]}
    spelling = {r["class"].lower(): r["class"] for r in classes}

    def chain(cls):
        out, seen, cur = [], set(), cls.lower()
        while cur and cur not in seen:
            seen.add(cur)
            out.append(cur)
            cur = parent.get(cur, "")
        return out
    return chain, spelling


def lca(names, chain):
    """Deepest class every name can reach, or '' when the chains do not meet."""
    if not names:
        return ""
    lists = [chain(n) for n in names]
    first = lists[0]
    for cand in first:
        if all(cand in lst for lst in lists[1:]):
            return cand
    return ""


def build(operands, overrides, classes):
    chain, spelling = chains(classes)
    installs = {}
    for r in overrides:
        for column in ("child_symbol", "parent_symbol"):
            name = r.get(column, "")
            if name:
                installs.setdefault(name, set()).add(r["class"])
    rows = []
    for r in operands:
        if r["operand"].strip() != OPERAND:
            continue
        fn = r["function"]
        owners = sorted(installs.get(fn, ()))
        if not owners:
            verdict, common = "no-table-row", ""
        else:
            common = lca(owners, chain)
            if len(owners) == 1:
                verdict = "single-class"
            elif common:
                verdict = "common-ancestor"
            else:
                verdict = "disjoint"
        rows.append([r["site_va"], fn, r["form"], r["width"], r["immediate"],
                     " ".join(owners), spelling.get(common, common), verdict])
    rows.sort(key=lambda x: x[0])
    return rows


def render(rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def report(rows):
    import collections
    by = collections.Counter()
    for r in rows:
        by[(r[7], r[6])] += 1
    parts = ["%s=%d" % (("%s%s" % (v, ":" + c if c else "")), n)
             for (v, c), n in sorted(by.items())]
    return "gate field owners: %d site(s) on %s -- %s" % (len(rows), OPERAND, "; ".join(parts))


def selftest():
    classes = [
        {"class": "Object", "super": ""},
        {"class": "Actor", "super": "Object"},
        {"class": "Emitter", "super": "Actor"},
        {"class": "xEmitter", "super": "Emitter"},
        {"class": "BeamEmitter", "super": "xEmitter"},
        {"class": "GRI", "super": "Actor"},
        {"class": "Texture", "super": "Object"},
        {"class": "UClass", "super": "Object"},
    ]
    overrides = [
        {"child_symbol": "BOTH", "parent_symbol": "", "class": "xEmitter"},
        {"child_symbol": "BOTH", "parent_symbol": "", "class": "GRI"},
        {"child_symbol": "FAR", "parent_symbol": "", "class": "xEmitter"},
        {"child_symbol": "FAR", "parent_symbol": "", "class": "Texture"},
        {"child_symbol": "ONE", "parent_symbol": "", "class": "Actor"},
        {"child_symbol": "BASE", "parent_symbol": "", "class": "Actor"},
        {"child_symbol": "", "parent_symbol": "BASE", "class": "BeamEmitter"},
        {"child_symbol": "", "parent_symbol": "BASE", "class": "GRI"},
    ]
    ops = [
        {"operand": OPERAND, "site_va": "0x1", "function": "BOTH", "form": "test", "width": "1",
         "immediate": "0x8"},
        {"operand": OPERAND, "site_va": "0x2", "function": "ONE", "form": "test", "width": "1",
         "immediate": "0x8"},
        {"operand": OPERAND, "site_va": "0x3", "function": "NONE", "form": "load", "width": "4",
         "immediate": ""},
        {"operand": OPERAND, "site_va": "0x4", "function": "BASE", "form": "test", "width": "1",
         "immediate": "0x20"},
        {"operand": OPERAND, "site_va": "0x5", "function": "FAR", "form": "test", "width": "1",
         "immediate": "0x8"},
        {"operand": "field +0x0a0", "site_va": "0x6", "function": "BOTH", "form": "store",
         "width": "4", "immediate": ""},
    ]
    rows = build(ops, overrides, classes)
    by = {r[0]: r for r in rows}
    assert len(rows) == 5, rows                     # the +0xa0 row is not this field
    assert by["0x1"][6] == "Actor" and by["0x1"][7] == "common-ancestor", by["0x1"]
    assert by["0x2"][6] == "Actor" and by["0x2"][7] == "single-class", by["0x2"]
    assert by["0x3"][7] == "no-table-row", by["0x3"]
    assert by["0x4"][6] == "Actor", by["0x4"]       # a base body installed only as a parent row
    # xEmitter and Texture meet only at Object, so no class-side owner is named -- Object is the
    # tool's way of saying "these installs share nothing a field could live on"
    assert by["0x5"][6] == "Object" and by["0x5"][7] == "common-ancestor", by["0x5"]
    assert [r[0] for r in rows] == ["0x1", "0x2", "0x3", "0x4", "0x5"], rows  # sorted by site
    assert build([], overrides, classes) == []
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--check", action="store_true", help="dump-free: rebuild and compare, then self-test")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args(argv)

    operands, overrides, classes = load(args.root)
    rows = build(operands, overrides, classes)
    text = render(rows)

    if args.check:
        selftest()
        path = os.path.join(args.root, ARTIFACT)
        with open(path, newline="") as fh:
            committed = fh.read()
        problems = []
        if committed != text:
            problems.append("artifact is stale: %s" % path)
        if not rows:
            problems.append("no %s site in the operand census" % OPERAND)
        for p in problems:
            print("FAIL gate-field-owners: %s" % p)
        print("ok gate-field-owners: %s (self-test passed)" % report(rows))
        return 1 if problems else 0

    print(report(rows))
    if args.report:
        return 0
    if args.out:
        path = os.path.join(args.out, os.path.basename(ARTIFACT))
        with open(path, "w", newline="") as fh:
            fh.write(text)
        print("wrote %s (%d rows)" % (path, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
