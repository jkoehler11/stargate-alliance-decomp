#!/usr/bin/env python3
"""The per-class manifest a compile loop reads -- a join of the four artifacts a stage 5-6 write rests on.

`docs/COMPILE.md` says what a compile *has* (inputs per class) and what each writer *does* (bodies, texts,
defaults, the table edit); this tool joins them at class granularity so one row states whether a rebuild would
write that class from this project's own output, and the join is also a **drift gate**: an artifact that carries a
class another artifact does not, or a defaults state that contradicts the flags rule, fails `--check` rather than
being read past.

    make compile-manifest                       # writes inventory/compile_manifest.csv
    tools/compile-manifest.py --check           # recompute and compare (make ci, no dump)
    tools/compile-manifest.py --write-doc docs/COMPILE.md

Columns:

| column | from | meaning |
|---|---|---|
| `functions` / `native` | `inventory/compile_readiness.csv` | declarations the class spells, and how many are native |
| `bodies` / `state_bodies` | `inventory/uscript_emit.csv` | bodies the emitter writes for the class, class-scope and in states |
| `defaults_state` | `inventory/compile_readiness.csv` | the block the class carries (read / not-applicable / empty / no-block / contradicted) |
| `flags` / `flags_exact` | `inventory/function_flags_rule.csv` | declarations whose `FunctionFlags` word the rule reproduces |
| `pairs_residue` | `inventory/header_run_residue.csv` | U46 change points the class carries (left as shipped by the writer) |
| `written` / `note` | this tool | 1 when nothing blocks the write, and the first thing that does |
"""

import argparse
import collections
import csv
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INV = os.path.join(ROOT, "inventory")
COLUMNS = ["package", "class", "functions", "native", "bodies", "state_bodies", "defaults_state", "flags",
           "flags_exact", "pairs_residue", "written", "note"]
MARK_OPEN, MARK_CLOSE = "<!-- generated:compile-manifest -->", "<!-- /generated -->"
OK_STATES = ("read", "not-applicable", "empty", "no-block")


def read(path, **kw):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def rows(inv=INV):
    ready = read(os.path.join(inv, "compile_readiness.csv"))
    emit = read(os.path.join(inv, "uscript_emit.csv"))
    flags = read(os.path.join(inv, "function_flags_rule.csv"))
    residue = read(os.path.join(inv, "header_run_residue.csv"))

    def pname(v):
        # The emit artifacts name the file (`AmbientCreatures.u`), the readiness table the package
        # (`AmbientCreatures`); the join is on the package, so the suffix is not part of the key.
        return v[:-2] if v.endswith(".u") else v

    bodies = collections.Counter()
    state_bodies = collections.Counter()
    for r in emit:
        if not r.get("class") or not r.get("function") or r.get("package", "").startswith("("):
            continue
        key = (pname(r["package"]), r["class"])
        bodies[key] += 1
        if r.get("state"):
            state_bodies[key] += 1
    frows = collections.Counter()
    fexact = collections.Counter()
    for r in flags:
        key = (pname(r["package"]), r["class"])
        frows[key] += 1
        fexact[key] += 1 if r.get("exact") == "1" else 0
    res = collections.Counter((pname(r["package"]), r["class"]) for r in residue if r.get("class"))

    out, problems = [], []
    for r in ready:
        key = (r["package"], r["class"])
        state = r.get("defaults_state") or ""
        notes = []
        if state not in OK_STATES:
            notes.append("defaults:%s" % (state or "?"))
        if r.get("blockers"):
            notes.append("readiness:%s" % r["blockers"])
        if frows[key] and fexact[key] != frows[key]:
            notes.append("flags:%d of %d" % (frows[key] - fexact[key], frows[key]))
        if res[key]:
            notes.append("pairs:U46 x%d" % res[key])
        # Not every class ships a body, and the two reasons are not the same thing: a class whose text declares no
        # declaration has nothing to write (`no-functions`), and a class whose every declaration is `native` has no
        # script body in any package (`native-only`). A class that declares script functions and has no emitted
        # body is the one shape that is a gap, and it is named rather than counted as unwritten.
        fdecl, fnative = int(r.get("functions") or 0), int(r.get("native_functions") or 0)
        if not fdecl:
            notes.append("no-functions")
        elif key not in bodies:
            notes.append("native-only" if fnative >= fdecl else "no-bodies: %d of %d declared" % (fdecl, fnative))
        out.append({"package": r["package"], "class": r["class"], "functions": r.get("functions", ""),
                    "native": r.get("native_functions", ""), "bodies": bodies.get(key, 0),
                    "state_bodies": state_bodies.get(key, 0), "defaults_state": state, "flags": frows.get(key, 0),
                    "flags_exact": fexact.get(key, 0), "pairs_residue": res.get(key, 0),
                    # Three of these are *not* blockers: a class with no declaration has nothing to write, one
                    # whose declarations are all `native` has no script body anywhere, and a U46 pair is text the
                    # writer leaves as shipped (the class's own text does not change there). Everything else --
                    # a defaults state outside the four, a readiness blocker, a flags word the rule misses, a
                    # declared function with no emitted body -- stops the class, and is `written` 0.
                    "written": 0 if any(n.split(":")[0] in ("defaults", "readiness", "flags", "no-bodies")
                                        for n in notes) else 1,
                    "note": " ".join(notes)})
    # The drift gate: an artifact naming a class the readiness table does not is a class one writer would write and
    # a rebuild would not describe -- a disagreement to fix, not to average away.
    known = {(r["package"], r["class"]) for r in ready}
    for key in sorted({k for k in list(bodies) + list(frows)} - known):
        problems.append("artifact names %s/%s, which inventory/compile_readiness.csv does not" % key)
    out.sort(key=lambda r: (r["package"], r["class"]))
    return out, problems


def summary(out):
    total = len(out)
    written = sum(r["written"] for r in out)
    per = collections.Counter()
    for r in out:
        per[r["package"]] += 1
    return {"classes": total, "written": written, "not_written": total - written,
            "bodies": sum(r["bodies"] for r in out), "state_bodies": sum(r["state_bodies"] for r in out),
            "flags": sum(r["flags"] for r in out), "flags_exact": sum(r["flags_exact"] for r in out),
            "pairs_classes": sum(1 for r in out if r["pairs_residue"]),
            "pairs_rows": sum(r["pairs_residue"] for r in out), "packages": len(per),
            "no_functions": sum(1 for r in out if r["note"].startswith("no-functions")),
            "native_only": sum(1 for r in out if r["note"].startswith("native-only"))}


def block(out):
    s = summary(out)
    lead = ("**%d of %d classes are written from this project's own output; the %d with nothing to write, the %d "
            "that are native-only and the %d whose U46 pairs are left as shipped are counted here and named in the "
            "artifact's `note` column.**" if s["not_written"] == 0 else
            "**%d of %d classes are written from this project's own output, and the %d that are not are named.**")
    lines = [lead % ((s["written"], s["classes"], s["no_functions"], s["native_only"], s["pairs_classes"])
                     if s["not_written"] == 0 else (s["written"], s["classes"], s["not_written"])), "",
             "| package | classes | bodies | state bodies | flags exact | pair residue rows | written |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    per = collections.defaultdict(lambda: collections.Counter())
    for r in out:
        c = per[r["package"]]
        c["classes"] += 1
        c["bodies"] += r["bodies"]
        c["state"] += r["state_bodies"]
        c["flags"] += r["flags_exact"]
        c["residue"] += r["pairs_residue"]
        c["written"] += r["written"]
    for p in sorted(per):
        c = per[p]
        lines.append("| `%s` | %d | %d | %d | %d | %d | %d |" % (p, c["classes"], c["bodies"], c["state"],
                                                                c["flags"], c["residue"], c["written"]))
    lines.append("| **all** | **%d** | **%d** | **%d** | **%d** | **%d** | **%d** |"
                 % (s["classes"], s["bodies"], s["state_bodies"], s["flags"], s["pairs_rows"], s["written"]))
    return "\n".join(lines)


def splice(text, new):
    i = text.find(MARK_OPEN)
    j = text.find(MARK_CLOSE, i + len(MARK_OPEN)) if i >= 0 else -1
    if i < 0 or j < 0:
        raise SystemExit("docs/COMPILE.md carries no %s ... %s block" % (MARK_OPEN, MARK_CLOSE))
    return text[:i + len(MARK_OPEN)] + "\n\n" + new + "\n\n" + text[j:]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", default=os.path.join(INV, "compile_manifest.csv"))
    ap.add_argument("--check", action="store_true", help="recompute and compare with the committed CSV")
    ap.add_argument("--write-doc", metavar="PATH", help="splice the table into a doc's generated block")
    ap.add_argument("--check-doc", metavar="PATH", help="compare the doc's block with this run")
    args = ap.parse_args()
    out, problems = rows()
    if problems:
        for p in problems:
            print("FAIL compile-manifest: %s" % p)
        if len(problems) > 6:
            print("FAIL compile-manifest: %d more" % (len(problems) - 6))
        return 1
    body = block(out)
    if args.check_doc:
        doc = open(args.check_doc, encoding="utf-8").read()
        if splice(doc, body) != doc:
            print("FAIL compile-manifest: the table in %s is not this run's" % args.check_doc)
            return 1
        print("ok   compile-manifest: %s carries the generated table" % args.check_doc)
        return 0
    if args.check:
        if not os.path.exists(args.out):
            print("FAIL compile-manifest: %s is missing" % args.out)
            return 1
        have = read(args.out)
        want = [{c: str(r[c]) for c in COLUMNS} for r in out]
        if have != want:
            bad = [(h, w) for h, w in zip(have, want) if h != w][:3]
            print("FAIL compile-manifest: %d of %d rows differ from the artifacts" % (len(bad), len(want)))
            for h, w in bad:
                where = "%s/%s" % (h.get("package", "?"), h.get("class", "?"))
                diff = ", ".join("%s %r -> %r" % (c, h.get(c), w[c]) for c in COLUMNS if h.get(c) != w[c])
                print("     %s: %s" % (where, diff))
            return 1
        print("ok   compile-manifest: %d rows agree with the artifacts" % len(want))
        return 0
    if args.write_doc:
        doc = open(args.write_doc, encoding="utf-8").read()
        open(args.write_doc, "w", encoding="utf-8").write(splice(doc, body))
        print("wrote the compile-manifest table in %s" % args.write_doc)
        return 0
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(out)
    s = summary(out)
    print("wrote %s: %d classes, %d written, %d not, %d bodies, %d flags exact, %d residue rows in %d classes"
          % (args.out, s["classes"], s["written"], s["not_written"], s["bodies"], s["flags_exact"],
             s["pairs_rows"], s["pairs_classes"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
