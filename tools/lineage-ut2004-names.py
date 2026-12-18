#!/usr/bin/env python3
"""The naming rules of docs/LINEAGE_NAMES.md against a second stock build, UT2004 3369 (PLAN 4.8).

`tools/lineage-vtable-names.py` and `tools/lineage-body-names.py` read UE2 Runtime 2226. This tool runs the class-table
alignment and the unique-literal rule of those two against the Windows DLLs of Epic's free UT2004 3369 patch, which
is nearer to the image: it has the vehicles, the LIPSinc runtime, the map cache and the GUI classes 2226 lacks.

The two references check each other. A body both name with confidence must get one name. Where they differ the body is
refused, whichever of the two looks better. The committed 2226 artifacts are the other side of that comparison, and this
tool never writes them.

    lineage-ut2004-names.py --xbe DUMP/default.xbe --runtime UT2004-Patch/System --write-doc [--apply]
    lineage-ut2004-names.py --xbe DUMP/default.xbe --runtime UT2004-Patch/System --compare UE2RT/System
    lineage-ut2004-names.py --check | --check-doc        # committed artifact, no dump

The artifact counts literals and never quotes one.
"""
import argparse
import collections
import contextlib
import importlib.util
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bn = _load("lineage_body_names", "lineage-body-names.py")
lv = bn.lv
NAMED = lv.NAMED
OUT = os.path.join(lv.ROOT, "inventory", "lineage_ut2004_names.csv")
CONTROL = os.path.join(lv.ROOT, "inventory", "lineage_ut2004_control.csv")
DOC_MARK = ("<!-- generated:lineage-ut2004-names -->", "<!-- /generated:lineage-ut2004-names -->")
MODULES = ("Core", "Engine", "IpDrv", "Fire", "XInterface", "XGame", "UWeb", "Onslaught", "D3DDrv")
COLUMNS = ["rule", "address", "size", "class", "slot", "runtime_class", "runtime_slot", "posterior", "kind",
           "runtime_symbol", "literals", "ratio", "control", "name", "other_reference", "verdict"]
CLASHES = ("refused: the references disagree", "refused: the two rules disagree", "refused: name claimed twice")


def other_names(vtable, body, min_posterior=0.99):
    """{rule: {address: name}}: what UE2 Runtime 2226 says, whether or not the map took it."""
    return {"class table": {r["address"]: r["name"] for r in vtable
                            if r["name"] and float(r["posterior"]) >= min_posterior},
            "literal": {r["address"]: r["name"] for r in body if r["rule"] == "literal" and r["name"]}}


def merge(vtable, literal, other):
    """One list of rows from both rules, with the references compared and no name or body claimed twice."""
    rows = [dict(r, rule="class table", control=r["literal"]) for r in vtable]
    rows += [dict(r) for r in literal if r["rule"] == "literal"]
    for r in rows:
        r["other_reference"] = ""
        theirs = other[r["rule"]].get(r["address"])
        if r["name"] and theirs and (r["rule"] == "literal" or float(r["posterior"]) >= 0.99):
            r["other_reference"] = "agree" if theirs == r["name"] else "disagree"
            if r["other_reference"] == "disagree" and r["verdict"] == NAMED:
                r["verdict"] = CLASHES[0]
    claims = collections.defaultdict(set)
    for r in rows:
        if r["verdict"] == NAMED:
            claims[r["address"]].add(r["name"])
    holders = collections.defaultdict(set)
    for a, names in claims.items():
        for n in names:
            holders[n].add(a)
    for r in rows:
        if r["verdict"] == NAMED and len(claims[r["address"]]) > 1:
            r["verdict"] = CLASHES[1]
        elif r["verdict"] == NAMED and len(holders[r["name"]]) > 1:
            r["verdict"] = CLASHES[2]
    return rows


def generate(args):
    other = other_names(lv.read_csv(lv.OUT), lv.read_csv(bn.OUT))
    lv.MODULES = MODULES
    with tempfile.TemporaryDirectory() as tmp:
        sub = argparse.Namespace(**vars(args))
        sub.out, sub.max_ratio, sub.min_posterior = os.path.join(tmp, "v.csv"), 2.5, 0.99
        lv.generate(sub)
        vtable = lv.read_csv(sub.out)
        sub.out = os.path.join(tmp, "b.csv")
        bn.generate(sub)
        rows = merge(vtable, lv.read_csv(sub.out), other)
    lv.write_csv(args.out, COLUMNS, [{c: r.get(c, "") for c in COLUMNS} for r in rows])
    return rows


def coverage(aligner, common):
    """What the image's class tables share with one stock build, counted where a class first declares a slot.

    Only a slot with an exported method counts on the stock side: a stock table without a following export runs on
    into its neighbour (`TexCoordMaterial`), and what it picks up there has no name."""
    out = {"declared": 0, "matched": 0, "image": 0, "image_only": 0, "missing": []}
    for c in sorted(common):
        p = aligner.near[c]
        while p and p not in common:
            p = aligner.near[p]
        i0, j0 = (len(aligner.image[p]), len(aligner.stock[p])) if p else (0, 0)
        slots = aligner.slots(c)
        got = {j for _k, j, _q in slots.values()}
        for j, symbol in enumerate(aligner.stock[c][j0:], j0):
            if symbol[0] == "?":
                out["declared"] += 1
                out["matched"] += j in got
                if j not in got:
                    out["missing"].append("%s (slot %d)" % (bn.plain(symbol) or symbol, j))
        out["image"] += max(0, len(aligner.image[c]) - i0)
        out["image_only"] += sum(i not in slots for i in range(i0, len(aligner.image[c])))
    return out


def compare(args):
    """Both builds against the image over the classes all three have (docs/UNKNOWNS.md U76). Writes nothing."""
    aligners, propose = {}, lv.propose
    for label, runtime in (("UE2 Runtime 2226", args.compare), ("the --runtime build", args.runtime)):
        def keep(aligner, *rest, _label=label):
            aligners[_label] = aligner
            return propose(aligner, *rest)
        lv.propose = keep
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            lv.generate(argparse.Namespace(**dict(vars(args), runtime=runtime, min_posterior=0.99,
                                                  out=os.path.join(tmp, "v.csv"), control=os.path.join(tmp, "c.csv"))))
    lv.propose = propose
    common = set.intersection(*(set(a.common) for a in aligners.values()))
    print("%d classes have a table in the image and in both builds" % len(common))
    for label, aligner in aligners.items():
        c = coverage(aligner, common)
        print("%s: %d of %d declared methods have a slot in the image; %d of the image's %d slots have none there"
              % (label, c["matched"], c["declared"], c["image_only"], c["image"]))
        print("  without one: %s" % ", ".join(c["missing"]))


def evidence(r):
    if r["rule"] == "class table":
        return "%s of UT2004 3369" % lv.slot_evidence(r)
    return "%s of UT2004 3369" % bn.evidence(r)


def report(rows, ctrl):
    out = ["| rule | verdict | bodies |", "|---|---|---:|"]
    count = collections.Counter((r["rule"], r["verdict"]) for r in rows)
    out += ["| %s | %s | %d |" % (k + (n,))
            for k, n in sorted(count.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1]))]
    out += ["", "| control | agree | disagree |", "|---|---:|---:|"]
    for rule in ("class table", "literal"):
        c = collections.Counter(r["other_reference"] for r in rows if r["rule"] == rule)
        out.append("| %s: the same body against UE2 Runtime 2226 | %d | %d |" % (rule, c["agree"], c["disagree"]))
    c = collections.Counter(r["control"] for r in rows if r["rule"] == "literal")
    out.append("| literal: the 2226 class tables or a registration record | %d | %d |" % (c["agree"], c["disagree"]))
    out += ["| class table: literals, alignment shifted by %s | %s | %s |" % (r["shift"], r["agree"], r["disagree"])
            for r in ctrl]
    return "\n".join(out)


def selftest():
    def v(address, name, posterior="1.0"):
        return {"address": address, "name": name, "posterior": posterior, "literal": "", "verdict": NAMED}

    def b(address, name):
        return {"rule": "literal", "address": address, "name": name, "control": "", "verdict": NAMED}
    other = {"class table": {"0x1": "A_x", "0x2": "A_y"}, "literal": {"0x7": "A_q"}}
    rows = merge([v("0x1", "A_x"), v("0x2", "A_z"), v("0x3", "A_w"), v("0x4", "A_p"), v("0x8", "A_s")],
                 [b("0x3", "A_v"), b("0x5", "A_p"), b("0x6", "A_t"), b("0x7", "A_r"), b("0x8", "A_s")], other)
    got = [(r["address"], r["verdict"]) for r in rows]
    want = [("0x1", NAMED), ("0x2", CLASHES[0]), ("0x3", CLASHES[1]), ("0x4", CLASHES[2]), ("0x8", NAMED),
            ("0x3", CLASHES[1]), ("0x5", CLASHES[2]), ("0x6", NAMED), ("0x7", CLASHES[0]), ("0x8", NAMED)]
    return [] if got == want else ["merged %r" % got]


def check(args):
    bad, rows = selftest(), lv.read_csv(args.out)
    names = lv.function_names(args.functions)
    have = {r["address"].lower(): r["name"] for r in lv.read_csv(args.overrides)}
    other = other_names(lv.read_csv(lv.OUT), lv.read_csv(bn.OUT))
    holder = {}
    for r in rows:
        if r["verdict"] != NAMED:
            continue
        a = r["address"]
        if holder.setdefault(r["name"], a) != a:
            bad.append("%s is claimed twice" % r["name"])
        if names.get(int(a, 16), ("",))[0] != r["name"] or have.get(a) != r["name"]:
            bad.append("%s is not %s in the map and the overrides" % (a, r["name"]))
        if "disagree" in (r["control"], r["other_reference"]) or other[r["rule"]].get(a, r["name"]) != r["name"]:
            bad.append("%s is named against a control" % a)
    if bad:
        print("FAIL lineage-ut2004-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   lineage-ut2004-names: %d rows, %d bodies named, each in the map and the overrides, none against "
          "UE2 Runtime 2226; synthetic cases pass" % (len(rows), len(holder)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe")
    ap.add_argument("--runtime", help="the System folder of the UT2004 3369 Windows patch")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--control", default=CONTROL)
    ap.add_argument("--compare", help="the UE2 Runtime 2226 System folder: count shared slots against both, write nothing")
    ap.add_argument("--write-doc", nargs="?", const=lv.DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=lv.DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        if lv.doc_block(args.check_doc, mark=DOC_MARK) != report(lv.read_csv(args.out), lv.read_csv(args.control)):
            print("FAIL lineage-ut2004-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
            return 1
        print("ok   lineage-ut2004-names: the page matches the artifact")
        return 0
    if not args.xbe or not args.runtime:
        ap.error("--xbe and --runtime are required to generate")
    bad = selftest()
    if bad:
        sys.exit("selftest: " + "; ".join(bad))
    if args.compare:
        compare(args)
        return 0
    rows = generate(args)
    if args.apply:
        lv.apply_names(rows, args.functions, args.overrides, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), DOC_MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
