#!/usr/bin/env python3
"""Names from the exception labels of the UT2004 DLLs, for stock functions without an export (docs/LINEAGE_NAMES.md, PLAN 4.8).

Most engine functions end in a handler that hands their own `Class::Method` to appUnwindf. The Windows build keeps those
labels, so a function that is not exported still says what it is. This gives the unique-literal rule of
`tools/lineage-body-names.py` a name where it had to refuse for want of one, and opens the renderer, which exports next to nothing.

A label is used when the function has exactly one, no other function has it, no export has that name, and a `U` or `A` class in it
is a class of the DLLs or of the image. Epic's own exports are the control: their label must spell their name. Two builds
are read, 3236 and 3369, and where both name a body they must agree.

    lineage-label-names.py --xbe DUMP/default.xbe --build 3236=SYSTEM --build 3369=SYSTEM --write-doc [--apply]
    lineage-label-names.py --check | --check-doc          # committed artifact, no dump

The artifact holds names and counts. Labels are quoted only as the names they give.
"""
import argparse
import collections
import contextlib
import importlib.util
import io
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_spec = importlib.util.spec_from_file_location("stock_native_diff", os.path.join(HERE, "stock-native-diff.py"))
sn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sn)
bn, lv = sn.bn, sn.lv

OUT = os.path.join(lv.ROOT, "inventory", "lineage_label_names.csv")
CONTROL = os.path.join(lv.ROOT, "inventory", "lineage_label_control.csv")
MARK = ("<!-- generated:lineage-label-names -->", "<!-- /generated:lineage-label-names -->")
MODULES = ("Core", "Engine", "IpDrv", "Fire", "XInterface", "XGame", "UWeb", "Onslaught", "D3DDrv")
COLUMNS = ["address", "size", "name", "module", "literals", "ratio", "builds", "verdict"]
LABEL = re.compile(r"^([A-Z]\w*)::(\w+)$")
CLASH = "refused: the builds disagree"


def label_names(labels, exported, classes):
    """({key: (class, method)}, agree, disagree) from {key: labels} and {key: exported name}."""
    owners = collections.defaultdict(list)
    for key, texts in labels.items():
        found = {m.groups() for m in map(LABEL.match, texts) if m}
        found = {("U" + c if c not in classes and "U" + c in classes else c, f) for c, f in found}
        if len(found) == 1:
            owners[next(iter(found))].append(key)
    used, out = set(exported.values()), {}
    agree = disagree = 0
    for (c, f), keys in owners.items():
        if len(keys) > 1 or c[0] in "UA" and c not in classes:
            continue
        name = bn.plain(mangle(c, f))
        if keys[0] in exported:
            agree += name == exported[keys[0]]
            disagree += name not in used
        elif name not in used:
            out[keys[0]] = (c, f)
    return out, agree, disagree


def mangle(c, f):
    """A symbol `plain` reads, which no real export has."""
    return "??0%s@@label" % c if c == f else "?%s@%s@@LABEL" % (f, c)


def stock_labels(directory, classes):
    sn.MODULES = MODULES
    single, by_va, _imports = sn.stock_build(directory)
    exported = {key: name for name, key in single.items()}
    known = classes | {n.split("_")[0] for n in single if "_" in n}
    return label_names({k: f.labels for k, f in by_va.items()}, exported, known)


def literal_rows(args, directory, found):
    """The unique-literal rule, with the labels standing in for the exports that are missing."""
    real = lv.Runtime

    class Labelled(real):
        def __init__(self, path, module):
            real.__init__(self, path, module)
            for (m, va), (c, f) in found.items():
                if m == module:
                    self.symbol.setdefault(va - self.base, mangle(c, f))
    lv.Runtime, lv.MODULES = Labelled, MODULES
    try:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            rows = bn.generate(argparse.Namespace(xbe=args.xbe, runtime=directory, functions=args.functions, max_ratio=2.5,
                                                  overrides=args.overrides, out=os.path.join(tmp, "b.csv")))
    finally:
        lv.Runtime = real
    module = {mangle(*t): m for (m, _va), t in found.items()}
    return [dict(r, module=module[r["runtime_symbol"]]) for r in rows
            if r["rule"] == "literal" and r.get("runtime_symbol") in module]


def merge(by_build):
    """One row per body. The first build's row stands; a build that names it differently refuses it."""
    out = {}
    for label, rows in by_build.items():
        for r in rows:
            have = out.setdefault(r["address"], dict({c: r.get(c, "") for c in COLUMNS}, builds=label))
            if have["builds"] != label:
                have["builds"] += " " + label
                if have["name"] != r["name"]:
                    have["verdict"] = CLASH
                elif have["verdict"] != lv.NAMED and r["verdict"] == lv.NAMED:
                    have["verdict"] = r["verdict"]
    return bn.settle([out[a] for a in sorted(out)])


def generate(args):
    classes = {p + r["class"] for r in lv.read_csv(lv.TABLE_NAMES) for p in "UA"}
    by_build, control = {}, []
    for spec in args.build:
        label, directory = spec.split("=", 1)
        found, agree, disagree = stock_labels(directory, classes)
        by_build[label] = literal_rows(args, directory, found)
        control.append({"build": label, "exports_agree": agree, "exports_disagree": disagree, "labels": len(found)})
    rows = merge(by_build)
    lv.write_csv(args.out, COLUMNS, rows)
    lv.write_csv(args.control, ["build", "exports_agree", "exports_disagree", "labels"], control)
    return rows


def evidence(r):
    return "inferred: %s unique literal%s of the UT2004 %s function whose exception label is this name" % (
        r["literals"], "s" if int(r["literals"]) > 1 else "", r["builds"].replace(" ", " and "))


def report(rows, control):
    out = ["| verdict | bodies |", "|---|---:|"]
    count = collections.Counter(r["verdict"] for r in rows)
    out += ["| %s | %d |" % kv for kv in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))]
    out += ["", "| build | functions named only by a label | exports whose label is their name | exports whose label is not |",
            "|---|---:|---:|---:|"]
    out += ["| %(build)s | %(labels)s | %(exports_agree)s | %(exports_disagree)s |" % r for r in control]
    return "\n".join(out)


def selftest():
    got = label_names({1: {"UFoo::Bar"}, 2: {"GUIBox::Draw", "text"}, 3: {"FZip::FZip"}, 4: {"UFoo::Twice"}, 5: {"UFoo::Twice"},
                       6: {"UFoo::Out"}, 7: {"UNone::X"}, 8: {"UFoo::A", "UFoo::B"}, 9: {"UFoo::Wrong"}},
                      {6: "UFoo_Out", 9: "UFoo_Right"}, {"UFoo", "UGUIBox"})
    bad = [] if got == ({1: ("UFoo", "Bar"), 2: ("UGUIBox", "Draw"), 3: ("FZip", "FZip")}, 1, 1) else ["labels %r" % (got,)]

    def row(a, n, v=lv.NAMED):
        return {"address": a, "name": n, "verdict": v}
    rows = merge({"x": [row("1", "A"), row("2", "B"), row("4", "D")], "y": [row("1", "A"), row("2", "C"), row("3", "D")]})
    got = [(r["address"], r["verdict"], r["builds"]) for r in rows]
    twice = "refused: name claimed twice"
    if got != [("1", lv.NAMED, "x y"), ("2", CLASH, "x y"), ("3", twice, "y"), ("4", twice, "x")]:
        bad.append("merged %r" % got)
    return bad


def check(args):
    bad, rows = selftest(), lv.read_csv(args.out)
    names = lv.function_names(args.functions)
    have = {r["address"].lower(): r["name"] for r in lv.read_csv(args.overrides)}
    named = [r for r in rows if r["verdict"] == lv.NAMED]
    for r in named:
        if names.get(int(r["address"], 16), ("",))[0] != r["name"] or have.get(r["address"]) != r["name"]:
            bad.append("%(address)s is not %(name)s in the map and the overrides" % r)
    for r in lv.read_csv(args.control):
        if int(r["exports_disagree"]) * 20 > int(r["exports_agree"]):
            bad.append("the labels of %s misname their exports too often" % r["build"])
    if bad:
        print("FAIL lineage-label-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   lineage-label-names: %d rows, %d bodies named, each in the map and the overrides; synthetic cases pass"
          % (len(rows), len(named)))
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
        print("ok   lineage-label-names: the page matches the artifact" if ok else
              "FAIL lineage-label-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.build:
        ap.error("--xbe and --build are required to generate")
    bad = selftest()
    if bad:
        sys.exit("selftest: " + "; ".join(bad))
    rows = generate(args)
    if args.apply:
        lv.apply_names(rows, args.functions, args.overrides, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
