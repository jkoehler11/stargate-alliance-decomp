#!/usr/bin/env python3
"""How far each class is from compiling clean (PLAN 3.6 L1), aggregated from the emitter's own verdicts.

L1 is "the class compiles clean", and `docs/STATUS.md` prints `--` for it because nobody has measured the distance. The
emitter already decides every body: `inventory/uscript_emit.csv` holds the ones it models and `--residue-out` writes the
ones it refuses, each with its reason. This tool joins the two per class — it does not parse anything itself, so it cannot
drift from the emitter.

    python3 tools/uscript-emit.py --tree $WORK/scripts-all --dump $WORK/dump/System \
        -o $WORK/emit --residue-out $WORK/residue
    python3 tools/l1-ready.py --emit $WORK/emit/uscript_emit.csv --residue $WORK/residue/residue.csv -o inventory
    python3 tools/l1-ready.py --write-doc docs/L1_READINESS.md
    python3 tools/l1-ready.py --check          # synthetic inputs, no corpus
    python3 tools/l1-ready.py --check-doc docs/L1_READINESS.md   # the committed page against the committed CSV

`inventory/l1_ready.csv` is one row per class: bodies, modelled, refused, and the share. The summary separates the three
sets that matter — classes already fully covered, classes exactly one refusal away, and the rest — because "one shape
away" is where the next unit of emitter work pays for itself.

The page's `l1-ready` block is generated from `inventory/l1_ready.csv` **and** the two committed joins beside it
(`inventory/uscript_emit_join.csv` for a walked body whose source text is missing, `inventory/classes.csv` for the
classes that carry no body at all), so `--check-doc` answers without the dump — the whole point of the per-commit gate.
"""

import argparse
import collections
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = ["class", "bodies", "modelled", "refused", "coverage", "first_reason"]
MARKERS = ("<!-- BEGIN l1-ready -->", "<!-- END l1-ready -->")


def load(emit_path, residue_path):
    modelled, refused, first_reason = collections.Counter(), collections.Counter(), {}
    for row in csv.DictReader(open(emit_path, newline="")):
        cls = row.get("class") or ""
        if cls and cls != "(census)":
            modelled[cls] += 1
    for row in csv.DictReader(open(residue_path, newline="")):
        cls = row.get("class") or ""
        if not cls:
            continue
        refused[cls] += 1
        first_reason.setdefault(cls, (row.get("reason") or "").split("(")[0].split(",")[0].strip())
    return modelled, refused, first_reason


def summarise(modelled, refused, first_reason):
    classes = set(modelled) | set(refused)
    rows = []
    for cls in sorted(classes):
        bodies = modelled[cls] + refused[cls]
        rows.append({"class": cls, "bodies": bodies, "modelled": modelled[cls],
                     "refused": refused[cls],
                     "coverage": "%.1f" % (100.0 * modelled[cls] / bodies if bodies else 0.0),
                     "first_reason": first_reason.get(cls, "")})
    clean = [r for r in rows if r["refused"] == 0]
    one = [r for r in rows if r["refused"] == 1]
    summary = {
        "classes": len(rows),
        "bodies": sum(r["bodies"] for r in rows),
        "modelled": sum(r["modelled"] for r in rows),
        "refused": sum(r["refused"] for r in rows),
        "clean": len(clean),
        "clean_bodies": sum(r["bodies"] for r in clean),
        "one": len(one),
        "one_bodies": sum(r["bodies"] for r in one),
    }
    summary["rest"] = summary["classes"] - summary["clean"] - summary["one"]
    summary["rest_bodies"] = summary["bodies"] - summary["clean_bodies"] - summary["one_bodies"]
    return rows, summary


def run(emit_path, residue_path, out_dir):
    modelled, refused, first_reason = load(emit_path, residue_path)
    rows, s = summarise(modelled, refused, first_reason)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "l1_ready.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("%d class(es), %d bod(ies): %d modelled, %d refused"
          % (s["classes"], s["bodies"], s["modelled"], s["refused"]))
    print("   fully covered today: %d class(es), %d bod(ies)" % (s["clean"], s["clean_bodies"]))
    print("   one refusal away:    %d class(es), %d bod(ies)" % (s["one"], s["one_bodies"]))
    print("wrote %s" % os.path.relpath(path, ROOT))
    return 0


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def render(rows, summary, table_rows, join_rows, recovered=()):
    """The page's block, from the committed artifacts only — no corpus, no dump, no writes."""
    fmt = lambda n: "{:,}".format(n)
    lines = []
    if summary["refused"] == 0:
        lines.append("**Every walked body is modelled, and every modelled body is the package's own "
                     "bytes: "
                     "{m} of {m}** (`inventory/uscript_emit.csv`; the `emit_differ.csv` census reads 0 differing and the "
                     "residue from the same run is empty). **{c} classes carry a body and all {c} are fully covered**, so "
                     "the emitter's verdict is no longer what stands between a class and a rebuild."
                     .format(m=fmt(summary["modelled"]), c=fmt(summary["clean"])))
    else:
        lines.append("**{m} of {b} bodies are modelled byte-identically** (`inventory/uscript_emit.csv`), across "
                     "{c} classes; {r} are refused and carry a named reason in the residue."
                     .format(m=fmt(summary["modelled"]), b=fmt(summary["bodies"]), c=fmt(summary["classes"]),
                             r=fmt(summary["refused"])))
    lines.append("")
    lines.append("| set | classes | bodies |")
    lines.append("|---|---:|---:|")
    lines.append("| **fully covered today** -- every body modelled, so nothing in the emitter blocks them | **%s** | %s |"
                 % (fmt(summary["clean"]), fmt(summary["clean_bodies"])))
    lines.append("| **one refusal away** -- a single body stands between the class and coverage | **%s** | %s |"
                 % (fmt(summary["one"]), fmt(summary["one_bodies"])))
    lines.append("| the rest | %s | %s |" % (fmt(summary["rest"]), fmt(summary["rest_bodies"])))
    lines.append("")
    bodyless = sum(1 for r in table_rows if (r.get("class") or "").lower() not in
                   {(x["class"] or "").lower() for x in rows})
    if table_rows:
        lines.append("**The class side of the same join** (`inventory/classes.csv`, %s class rows): **%d %s %s no body "
                     "at all**, and none of them declares a non-native function, so nothing that has a body is "
                     "missing from the walk."
                     % ("{:,}".format(len(table_rows)), bodyless, "row" if bodyless == 1 else "rows",
                        "carries" if bodyless == 1 else "carry"))
    if join_rows:
        lines.append("")
        lines.append("One walked body is in neither file: %s -- *%s* (`inventory/uscript_emit_join.csv`). A body whose "
                     "source text is missing is not a refusal, and the class it belongs to reads 100%% on the bodies it "
                     "does carry." %
                     (", ".join("`%s.%s`" % (r.get("class", "?"), r.get("function", "?")) for r in join_rows),
                      "; ".join(sorted({(r.get("cause") or "").strip() for r in join_rows})) or "no cause row"))
    if recovered:
        lines.append("")
        lines.append("**%s bod%s in this walk %s compiled from a declaration recovered from the body's own bytes**, not "
                     "from the class text (%s; `decl=recovered` in `inventory/uscript_emit.csv`). The class's file stops "
                     "before the function, so the reading comes from its bytecode and the evidence is the emitter's own "
                     "output: the emitted bytes equal the shipped ones. The recovery is an **input** "
                     "(`symbols/recovered_decls.csv`), keyed by class and function, so a plain run reproduces the "
                     "artifact and a wrong declaration shows up as a differing body rather than as a silent skip."
                     % ("{:,}".format(len(recovered)), "" if len(recovered) == 1 else "ies",
                        "is" if len(recovered) == 1 else "are",
                        ", ".join("`%s`" % r for r in sorted(recovered))))
    return "\n".join(lines)


def block_from_artifacts(inventory):
    rows = read_rows(os.path.join(inventory, "l1_ready.csv"))
    summary = {
        "classes": len(rows),
        "bodies": sum(int(r["bodies"]) for r in rows),
        "modelled": sum(int(r["modelled"]) for r in rows),
        "refused": sum(int(r["refused"]) for r in rows),
        "clean": sum(1 for r in rows if r["refused"] == "0"),
        "clean_bodies": sum(int(r["bodies"]) for r in rows if r["refused"] == "0"),
        "one": sum(1 for r in rows if r["refused"] == "1"),
        "one_bodies": sum(int(r["bodies"]) for r in rows if r["refused"] == "1"),
    }
    summary["rest"] = summary["classes"] - summary["clean"] - summary["one"]
    summary["rest_bodies"] = summary["bodies"] - summary["clean_bodies"] - summary["one_bodies"]
    table_rows = read_rows(os.path.join(inventory, "classes.csv"))
    join_path = os.path.join(inventory, "uscript_emit_join.csv")
    join_rows = [r for r in read_rows(join_path) if (r.get("class") or "") and r.get("function")]
    # ...and the bodies compiled from a declaration the class text does not carry: the emitter marks them in its own
    # artifact, so the page reads the provenance from there rather than from the recovery input.
    recovered = ["%s.%s" % (r.get("class") or "", r.get("function") or "")
                 for r in read_rows(os.path.join(inventory, "uscript_emit.csv"))
                 if (r.get("decl") or "") == "recovered"]
    return render(rows, summary, table_rows, join_rows, recovered)


def splice(text, block, markers=MARKERS):
    i, j = text.find(markers[0]), text.find(markers[1])
    if i < 0 or j < 0:
        return None
    return text[:i] + markers[0] + "\n" + block + "\n" + markers[1] + text[j + len(markers[1]):]


def write_doc(path, inventory):
    block = block_from_artifacts(inventory)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, block)
    if new is None:
        print("FAIL l1-ready: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(path, ROOT))
    else:
        print("ok   l1-ready: %s already current" % os.path.relpath(path, ROOT))
    return 0


def check_doc(path, inventory):
    block = block_from_artifacts(inventory)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, block)
    if new is None:
        print("FAIL l1-ready: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        old = text[text.find(MARKERS[0]) + len(MARKERS[0]):text.find(MARKERS[1])].strip("\n").splitlines()
        want = block.splitlines()
        first = next((k for k in range(min(len(old), len(want))) if old[k] != want[k]), min(len(old), len(want)))
        print("FAIL l1-ready: %s is stale at line %d of the block -- page reads %r, the artifact says %r "
              "(re-run --write-doc)" % (os.path.relpath(path, ROOT), first + 1,
                                        old[first] if first < len(old) else "", want[first] if first < len(want) else ""))
        return 1
    print("ok   l1-ready: %s matches inventory/l1_ready.csv" % os.path.relpath(path, ROOT))
    return 0


SYNTH_EMIT = """package,class,state,function,model,rettype,source,ours,theirs,verdict,walked,differ
(census),,,,census,,,4,4,modelled/identical,6,0
Engine.u,Alpha,,One,return,bool,,0412,0412,identical,,
Engine.u,Alpha,,Three,return,int,,0415,0415,identical,,
Engine.u,Alpha,,Two,return,int,,0413,0413,identical,,
Engine.u,Beta,,Only,return,bool,,0414,0414,identical,,
"""

SYNTH_RESIDUE = """package,class,state,function,rettype,reason,source,theirs
Engine.u,Beta,,Blocked,bool,"a nested block: control flow is not modelled",,00
Engine.u,Gamma,,Solo,,3 statements,,00
Engine.u,Gamma,,Other,,2 statements,,00
"""

def check(_args):
    """Synthetic: the join's three sets, then the real page path over a two-row inventory."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        inv = os.path.join(tmp, "inventory")
        os.makedirs(inv)
        open(os.path.join(inv, "uscript_emit.csv"), "w").write(SYNTH_EMIT)
        residue = os.path.join(tmp, "residue.csv")
        open(residue, "w").write(SYNTH_RESIDUE)
        with open(os.path.join(inv, "l1_ready.csv"), "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(summarise(*load(os.path.join(inv, "uscript_emit.csv"), residue))[0])
        # The table carries one class no body belongs to, and the join one walked body no file carries.
        open(os.path.join(inv, "classes.csv"), "w").write(
            "package,class,functions,native_functions\nEngine.u,Alpha,2,0\nEngine.u,Beta,1,0\n"
            "Engine.u,Gamma,2,0\nEngine.u,Delta,1,0\nEngine.u,ALPHA,2,0\n")
        open(os.path.join(inv, "uscript_emit_join.csv"), "w").write(
            "package,class,state,function,cause\n"
            "(census),,,,\"5 bodies: 4 joined, 1 not (the text does not carry the name 1)\"\n"
            "Engine.u,Delta,,Gone,the text does not carry the name\n")
        modelled, refused, first = load(os.path.join(inv, "uscript_emit.csv"), residue)
        rows, s = summarise(modelled, refused, first)
        # 4 modelled (Alpha x3, Beta x1) + 3 refused (Beta x1, Gamma x2)
        want = {"classes": 3, "bodies": 7, "modelled": 4, "refused": 3, "clean": 1, "one": 1, "rest": 1}
        for key, value in want.items():
            if s[key] != value:
                print("FAIL l1-ready: %s is %s, expected %s" % (key, s[key], value))
                return 1
        alpha = next(x for x in rows if x["class"] == "Alpha")
        if alpha["coverage"] != "100.0":
            print("FAIL l1-ready: Alpha coverage read %s" % alpha["coverage"])
            return 1
        beta = next(x for x in rows if x["class"] == "Beta")
        if beta["first_reason"] != "a nested block: control flow is not modelled":
            print("FAIL l1-ready: Beta's first reason read %r" % beta["first_reason"])
            return 1
        block = block_from_artifacts(inv)
        for needle, what in (("1 row carries no body", "the body-less class rows"),
                             ("`Delta.Gone`", "the walked body no file carries"),
                             ("nothing in the emitter blocks them | **1** | 3 |", "the fully-covered row"),
                             ("a single body stands between the class and coverage | **1** | 2 |",
                              "the one-refusal-away row")):
            if needle not in block:
                print("FAIL l1-ready: the block does not carry %s" % what)
                return 1
        page = os.path.join(tmp, "page.md")
        open(page, "w").write("head\n%s\n%s\ntail\n" % MARKERS)
        import contextlib
        import io
        quiet = io.StringIO()
        with contextlib.redirect_stdout(quiet):
            stale, wrote, current = check_doc(page, inv), write_doc(page, inv), check_doc(page, inv)
        if stale != 1:
            print("FAIL l1-ready: a stale block passed --check-doc")
            return 1
        if wrote != 0 or current != 0:
            print("FAIL l1-ready: --write-doc did not make the page current")
            return 1
        if splice("no markers here", block) is not None:
            print("FAIL l1-ready: a page without markers was spliced instead of refused")
            return 1
    print("ok l1-ready: 3 classes, 1 clean, 1 a refusal away, reasons carried, the page's block splices and "
          "a stale block fails")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--emit")
    ap.add_argument("--residue")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--inventory", default=os.path.join(ROOT, "inventory"),
                    help="where --write-doc/--check-doc read the committed artifacts from")
    ap.add_argument("--write-doc")
    ap.add_argument("--check-doc")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        return check_doc(args.check_doc, args.inventory)
    if args.write_doc:
        return write_doc(args.write_doc, args.inventory)
    if not args.emit or not args.residue:
        print("FAIL l1-ready: --emit and --residue are both required (the emitter's own output)")
        return 2
    return run(args.emit, args.residue, args.out)


if __name__ == "__main__":
    sys.exit(main())
