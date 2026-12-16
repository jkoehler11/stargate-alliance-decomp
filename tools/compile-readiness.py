#!/usr/bin/env python3
"""What the compile loop (PLAN 3.6) would have, per class, measured from committed artifacts.

The compile loop's compiler is this project's own front end (`tools/uscript-emit.py`): every body the corpus
walks compiles to the shipped bytes and the writer reproduces 18 of 18 packages, so what this page measures is
whether each class's *inputs* are present. This joins the four things a class needs and reports, per class, which of
them is missing:

* **source** — the class's shipped `ScriptText` (2,319 of 2,319, `inventory/package_script_text.csv`)
* **defaults** — the default-property bytes the class carries, read from the two artifacts that located them:
  `inventory/class_defaults_emit_classes.csv` (the renderer's per-class verdict) and
  `inventory/class_defaults_misses.csv` (the verdict rule's reason). Three states are inputs rather than gaps:
  a block the renderer writes whose every tag the class declares (`read`), no block at all because the class has
  no properties anywhere in its ancestry (`not-applicable`), and no defaults buffer in the payload because the
  class record's closing group ends on the payload's terminator (`empty` — `docs/CLASS_DEFAULTS.md`, *The record
  ends on the payload's terminator*). A class whose only located parse contradicts its own declaration
  (`contradicted`) is the one that blocks.
* **ancestry** — the superclass is known, so the tree can be ordered for compiling
  (`inventory/classes.csv`)
* **declarations** — the class's own function and native counts, which say whether `ucc` would have C++ to
  bind to (`inventory/classes.csv`)

The state test is the *inherited closure*, not the class's own property list — 1,215 classes declare nothing
themselves and inherit everything they have (`inventory/class_properties.csv`).

    python3 tools/compile-readiness.py -o inventory
    python3 tools/compile-readiness.py --check
"""
import argparse
import collections
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rows(name):
    path = os.path.join(ROOT, "inventory", name)
    if not os.path.isfile(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


BEGIN = "<!-- generated:compile-readiness -->"
END = "<!-- /generated -->"
STATES = ("read", "not-applicable", "empty", "no-block", "contradicted")
READY = ("read", "not-applicable", "empty", "no-block")


def report_block(per_class, by_package, totals):
    """The part of docs/COMPILE.md that is a measurement, generated so it cannot be hand-edited stale."""
    total = len(per_class)
    state_at = 8          # the row order is the header below: defaults_state is the ninth column
    ready = sum(1 for r in per_class if r[state_at] in READY)
    out = [BEGIN, ""]
    out.append("**%s of %s classes (%s%%) have every input.**" % (format(ready, ","), format(total, ","),
                                                                 "%.1f" % (100.0 * ready / total)))
    out += ["", "| `defaults_state` | classes | evidence | blocks the compile loop? |", "|---|---:|---|---|"]
    blocks = {"read": "no", "not-applicable": "no", "empty": "no", "no-block": "no",
              "contradicted": "yes"}
    label = {"read": "`read` — a block the renderer writes, every tag a property the class declares",
             "not-applicable": "`not-applicable` — no properties anywhere in its ancestry",
             "empty": "`empty` — the record closes on the payload's terminator: no defaults buffer",
             "no-block": "`no-block` — a located parse contradicts the class and no offset of the payload "
                         "carries a block that names only declared properties",
             "contradicted": "`contradicted` — a located parse the class cannot account for"}
    evidence = {"read": "`clean` in the emit ledger",
                "not-applicable": "nothing to set",
                "empty": "`empty-block` in the misses ledger",
                "no-block": "`no-block` in `inventory/defaults_no_block.csv`, control 40 of 40 recovered",
                "contradicted": "`type-contradiction`, `single-property` or `trailer-over-64`"}
    for state in STATES:
        n = sum(1 for r in per_class if r[state_at] == state)
        out.append("| %s | %s | %s | %s |"
                   % (label[state], format(n, ","), evidence[state], blocks[state]))
    out += ["", "| package | classes | ready | empty | no-block | contradicted |",
            "|---|---:|---:|---:|---:|---:|"]
    for pkg, d in sorted(by_package.items(), key=lambda kv: -kv[1]["classes"]):
        pct = 100.0 * d["ready"] / d["classes"] if d["classes"] else 0.0
        out.append("| `%s` | %s | %.1f%% | %s | %s | %s |"
                   % (pkg, d["classes"], pct, d["state-empty"], d["state-no-block"],
                      d["state-contradicted"]))
    out += ["", "Blockers across the tree: " + (", ".join("%s %d" % (b, totals[b]) for b in
                                                          ("no-source", "defaults-contradicted",
                                                           "super-not-in-tree") if totals[b]) or "none") + ".",
            "", END]
    return "\n".join(out)          # no trailing newline: the document supplies the one after the marker


def write_doc(path, block, write):
    """Splice (or compare) the generated block in a document between BEGIN and END."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as exc:
        print("FAIL compile-readiness: %s" % exc)
        return 1
    if BEGIN not in text or END not in text:
        print("FAIL compile-readiness: %s has no %s block" % (path, BEGIN))
        return 1
    head, rest = text.split(BEGIN, 1)
    _old, tail = rest.split(END, 1)
    want = head + block + tail
    if write:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(want)
        print("wrote %s" % path)
        return 0
    if want != text:
        print("FAIL compile-readiness: %s is stale -- run `make compile-readiness-doc`" % path)
        return 1
    print("ok   compile-readiness: docs/COMPILE.md matches a fresh computation")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", help="directory for the rollup CSV (default: inventory/)")
    ap.add_argument("--check", action="store_true", help="fail if the committed artifacts disagree")
    ap.add_argument("--report", action="store_true", help="print the markdown block docs/COMPILE.md carries")
    ap.add_argument("--write-doc", metavar="PATH", help="splice that block into a document between its markers")
    ap.add_argument("--check-doc", metavar="PATH", help="fail if the document's block is stale (in `make ci`)")
    args = ap.parse_args()
    outdir = args.out or os.path.join(ROOT, "inventory")

    classes = rows("classes.csv")
    defaults = {(r["package"], r["class"]): r for r in rows("class_defaults_per_class.csv")}
    # The renderer's per-class ledger is the default set this page counts, not the locator's floor of two:
    # `clean` is the renderer's own verdict that every tag in the block is a property the class declares.
    emitted = {(r["package"], r["class"]): r for r in rows("class_defaults_emit_classes.csv")}
    misses = {(r["package"], r["class"]): r for r in rows("class_defaults_misses.csv")}
    no_block = {(r["package"], r["class"]): r for r in rows("defaults_no_block.csv")
                if r.get("kind") == "class"}
    props = collections.Counter((r["package"], r["class"]) for r in rows("class_properties.csv"))
    source = {r["package"]: int(r["script_text_exports"]) for r in rows("package_script_text.csv")}
    # package names in the inventory are not case-consistent (`GamePlay` vs `package_of_super=Gameplay`),
    # so ancestry is matched case-insensitively -- otherwise 70 classes look orphaned when they are not.
    known = {(r["package"].lower(), r["class"].lower()) for r in classes}
    package_classes = collections.Counter(r["package"] for r in classes)

    if not emitted:
        print("FAIL compile-readiness: inventory/class_defaults_emit_classes.csv is missing -- the defaults "
              "ledger is an input, not a cross-check (`make defaults-emit`)")
        return 1

    per_class, by_package = [], collections.defaultdict(lambda: collections.Counter())
    totals = collections.Counter()
    disagree = []
    for r in classes:
        key = (r["package"], r["class"])
        d, e, m = defaults.get(key), emitted.get(key), misses.get(key)
        declared_props = props.get(key, 0)
        # the closure any defaults block could legitimately set: own properties plus every ancestor's
        closure, cur, seen = 0, r["class"], set()
        while cur and cur not in seen:
            seen.add(cur)
            closure += props.get((r["package"], cur), 0)
            cur = r["super"]
        blockers = []
        has_source = package_classes[r["package"]] > 0 and source.get(r["package"], 0) > 0
        if not has_source:
            blockers.append("no-source")
        reason = m["reason"] if m else ""
        if e is None:
            # A class the renderer has no row for cannot be counted either way; that is a stale ledger, not a gap.
            disagree.append(" ".join(key))
            evidence, defaults_state = "missing", "contradicted"
        elif closure == 0:
            evidence, defaults_state = "nothing-to-set", "not-applicable"
        elif e["status"] == "clean":
            # the renderer writes a block whose every tag is a declared property (a one-tag block included:
            # the floor of two is the locator's confidence rule, not what a class carries).
            evidence, defaults_state = "clean", "read"
        elif reason == "empty-block":
            # the class record's closing group ends on the payload's terminator: the shipped class carries
            # an empty defaults stream, so a rebuild writes nothing and reproduces the bytes.
            evidence, defaults_state = "empty-block", "empty"
        elif no_block.get(key, {}).get("verdict") == "no-block":
            # A located parse contradicts the class, and scanning every offset of the payload finds no block
            # that names only declared properties, terminates and ends on the payload's last byte -- while the
            # same scan recovers the block of 40 of 40 control classes. So the payload carries no block; it is
            # a missing block, not a type the grammar gets wrong (`inventory/defaults_no_block.csv`).
            evidence, defaults_state = "no-block", "no-block"
        else:
            # a parse names a declared property whose recorded type its kind forbids, or an undeclared value
            # wider than the grammar decodes -- the bytes contradict the class, so no block is claimed.
            evidence, defaults_state = reason or e["status"], "contradicted"
            blockers.append("defaults-contradicted")
        # The two ledgers must agree on every class the page calls read or empty; drift is a stale artifact.
        if e is not None:
            if defaults_state == "read" and e["status"] != "clean":
                disagree.append("%s %s (read but emit status %s)" % (key[0], key[1], e["status"]))
            if defaults_state == "empty" and (e["status"] == "clean" or reason != "empty-block"):
                disagree.append("%s %s (empty but emit status %s, reason %s)"
                                % (key[0], key[1], e["status"], reason or "-"))
        sup = r["super"]
        if sup and (r["package_of_super"] or "") and \
                (r["package_of_super"].lower(), sup.lower()) not in known and \
                (r["package"].lower(), sup.lower()) not in known:
            blockers.append("super-not-in-tree")
        ready = not blockers
        totals["ready"] += 1 if ready else 0
        for b in blockers:
            totals[b] += 1
            by_package[r["package"]][b] += 1
        by_package[r["package"]]["classes"] += 1
        by_package[r["package"]]["ready"] += 1 if ready else 0
        by_package[r["package"]]["state-" + defaults_state] += 1
        per_class.append([r["package"], r["class"], r["functions"], r["native_functions"],
                          declared_props, closure, d["defaults"] if d else 0,
                          e["properties"] if e else 0, defaults_state, evidence, ";".join(blockers)])

    per_class.sort()
    if disagree:
        print("FAIL compile-readiness: the defaults ledgers disagree on %d class(es): %s"
              % (len(disagree), "; ".join(disagree[:6])))
        return 1

    if not (args.report or args.write_doc or args.check_doc):
        print("%-22s %6s %6s %s" % ("package", "classes", "ready", "blockers"))
        for pkg in sorted(by_package):
            c = by_package[pkg]
            detail = ", ".join("%s %d" % (b, c[b]) for b in ("no-source", "defaults-contradicted",
                                                             "super-not-in-tree") if c[b])
            print("%-22s %6d %6.1f%% %s" % (pkg, c["classes"], 100.0 * c["ready"] / c["classes"], detail or "-"))
        n = len(classes)
        print("\n%d classes: %d ready for the compile loop (%.1f%%); blockers: %s"
          % (n, totals["ready"], 100.0 * totals["ready"] / n if n else 0.0,
             ", ".join("%s %d" % (b, totals[b]) for b in ("no-source", "defaults-contradicted",
                                                          "super-not-in-tree")
                       if totals[b]) or "none"))

    if args.report or args.write_doc or args.check_doc:
        block = report_block(per_class, by_package, totals)
        if args.report:
            print(block)
            return 0
        target = args.write_doc or args.check_doc
        return write_doc(target, block, write=bool(args.write_doc))

    path = os.path.join(outdir, "compile_readiness.csv")
    rollup = os.path.join(outdir, "compile_readiness_by_package.csv")
    os.makedirs(outdir, exist_ok=True)
    drift = []
    for target, header, data in (
        (path, ["package", "class", "functions", "native_functions", "properties", "properties_inherited",
                "defaults", "defaults_written", "defaults_state", "defaults_evidence", "blockers"], per_class),
        (rollup, ["package", "classes", "ready", "no_source", "defaults_empty", "defaults_contradicted",
                  "super_not_in_tree"],
         [[pkg, by_package[pkg]["classes"], by_package[pkg]["ready"], by_package[pkg]["no-source"],
           by_package[pkg]["state-empty"], by_package[pkg]["state-contradicted"],
           by_package[pkg]["super-not-in-tree"]] for pkg in sorted(by_package)]),
    ):
        if args.check:
            # --check must never touch the tree: compare against what is committed, in memory.
            committed = os.path.join(ROOT, "inventory", os.path.basename(target))
            if not os.path.isfile(committed):
                drift.append("%s is missing" % os.path.basename(committed))
                continue
            with open(committed, newline="") as fh:
                have = list(csv.reader(fh))
            want = [header] + [[str(c) for c in row] for row in data]
            if have != want:
                changed = sum(1 for a, b in zip(have, want) if a != b) + abs(len(have) - len(want))
                drift.append("%s (%d of %d rows differ)" % (os.path.basename(committed), changed, len(want)))
            continue
        with open(target, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(header)
            w.writerows(data)
        print("wrote %s (%d rows)" % (target, len(data)))
    if args.check:
        if drift:
            print("FAIL compile-readiness: " + "; ".join(drift) + " -- run `make compile-readiness`")
            return 1
        print("ok   compile-readiness: %d classes and %d packages match a fresh computation"
              % (len(per_class), len(by_package)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
