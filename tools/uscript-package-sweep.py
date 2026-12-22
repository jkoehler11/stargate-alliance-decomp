#!/usr/bin/env python3
"""Every `const` and `enum` declaration dropped and added back through `tools/uscript-package.py --roundtrip`.

The change loop has closed the const/enum record both ways on individual declarations (`docs/COMPILE.md`,
*An operator front moves with the table...*), but the full population was never swept: one spec cost 75-184 s
in a writer run, so the 311 declarations of `Engine.u` and `StargateGame.u` alone were about 9 hours. After
`tools/header-run.py`'s shape index (one scan of a class text per declaration family, 161 s -> 28 s for one
`Engine.u` round trip) the whole 590 is affordable and this tool runs it in parallel, one `uscript-package.py`
process per chunk of specs, `--only` the package they name.

    python3 tools/uscript-package-sweep.py --dump "$SYSTEM_DIR" --emit-dir "$WORK/emit" \\
        -o inventory/package_roundtrip_all.csv --workers 8
    python3 tools/uscript-package-sweep.py --check                 # no dump, no writes
    python3 tools/uscript-package-sweep.py --write-doc docs/COMPILE.md
    python3 tools/uscript-package-sweep.py --check-doc docs/COMPILE.md

Each row is one declaration: `closed` when drop->add gives the shipped package back byte for byte **and**
add->drop gives the dropped one; `refused` when the writer refused the drop or the add (the note carries its
reason); `differs` when both edits wrote a file but a whole-file comparison did not close. `--check` validates
the committed artifact against the two censuses (`inventory/const_exports.csv`, `inventory/enum_exports.csv`
-- the same set of declarations, the same verdicts from the same rule) with no dump.
"""

import argparse
import concurrent.futures
import csv
import hashlib
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "uscript-package.py")
OUT = os.path.join("inventory", "package_roundtrip_all.csv")
COLUMNS = ["package", "class", "kind", "name", "verdict", "add_identical", "drop_identical",
           "shipped_bytes", "dropped_bytes", "added_bytes", "sha_shipped", "sha_dropped", "sha_added", "note"]
MARKERS = ("<!-- generated:roundtrip-all -->", "<!-- /generated -->")
VERDICTS = ("closed", "refused", "differs")
SHA16 = re.compile(r"^[0-9a-f]{16}$")


def census_specs(root=ROOT):
    """`[(package, class, kind, name, spec)]` from the two committed censuses, in file order then sorted."""
    out = []
    for fname, kind, col in (("const_exports.csv", "const", "const"),
                             ("enum_exports.csv", "enum", "enum")):
        path = os.path.join(root, "inventory", fname)
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        for r in sorted(rows, key=lambda r: (r["package"].lower(), r["class"].lower(), r[col].lower())):
            pkg = r["package"]
            pkgbase = pkg[:-2] if pkg.lower().endswith(".u") else pkg
            spec = "%s/%s.%s:%s" % (pkgbase, r["class"], kind, r[col])
            out.append((pkg, r["class"], kind, r[col], spec))
    return out


def classify(row):
    """The verdict a round-trip row implies: `closed`, `refused` or `differs`."""
    add = (row.get("add_identical") or "").strip()
    drop = (row.get("drop_identical") or "").strip()
    if not (row.get("added_bytes") or "").strip() or not (row.get("dropped_bytes") or "").strip():
        return "refused"
    if add == "yes" and drop == "yes":
        return "closed"
    return "differs"


def run_chunk(dump, emit_dir, pkgbase, specs, workdir, idx):
    """One `uscript-package.py` process for a chunk of one package's specs; `[(key, row)]`."""
    csv_path = os.path.join(workdir, "rows-%03d.csv" % idx)
    cmd = [sys.executable, TOOL, "--dump", dump, "--only", pkgbase, "--emit-dir", emit_dir]
    for _pkg, _cls, _kind, _name, spec in specs:
        cmd += ["--roundtrip", spec]
    cmd += ["--csv", csv_path]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    rows = {}
    if os.path.exists(csv_path):
        with open(csv_path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                fn = row.get("function") or ""
                kind, _, name = fn.partition(":")
                rows[(row.get("package", ""), row.get("class", ""), kind, name)] = row
    out = []
    for pkg, cls, kind, name, spec in specs:
        key = (pkg, cls, kind, name)
        row = rows.get(key)
        if row is None:
            row = {"package": pkg, "class": cls, "function": "%s:%s" % (kind, name),
                   "note": "no row written (rc=%d): %s" % (r.returncode, (r.stderr or r.stdout or "").strip()[-200:])}
        out.append((key, row))
    return out


def sweep(dump, emit_dir, workers, chunk, packets, out_path, kinds=None, packages=None):
    specs = census_specs()
    if kinds:
        specs = [s for s in specs if s[2] in kinds]
    if packages:
        want = {p.lower().removesuffix(".u") for p in packages}
        specs = [s for s in specs if s[0].lower().removesuffix(".u") in want]
    if not specs:
        print("FAIL uscript-package-sweep: no declarations selected")
        return 2
    # Chunks stay inside one package (`--only` names it once) and under `chunk` specs.
    by_pkg = {}
    for s in specs:
        by_pkg.setdefault(s[0].lower().removesuffix(".u"), []).append(s)
    chunks = []
    for pkgbase, lst in sorted(by_pkg.items()):
        for i in range(0, len(lst), chunk):
            chunks.append((pkgbase, lst[i:i + chunk]))
    print("sweeping %d declarations in %d chunks on %d workers"
          % (len(specs), len(chunks), workers), flush=True)
    results = {}
    done = 0
    with tempfile.TemporaryDirectory() as workdir:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(run_chunk, dump, emit_dir, pkgbase, lst, workdir, i)
                    for i, (pkgbase, lst) in enumerate(chunks)]
            for fut in concurrent.futures.as_completed(futs):
                for key, row in fut.result():
                    results[key] = row
                done += 1
                if done % 8 == 0 or done == len(chunks):
                    print("  %d/%d chunks (%d rows)" % (done, len(chunks), len(results)), flush=True)
    rows = []
    for pkg, cls, kind, name, spec in specs:
        row = results.get((pkg, cls, kind, name))
        if row is None:
            row = {"package": pkg, "class": cls, "note": "no row from the sweep"}
        out = {"package": pkg, "class": cls, "kind": kind, "name": name}
        for c in ("add_identical", "drop_identical", "shipped_bytes", "dropped_bytes", "added_bytes",
                  "sha_shipped", "sha_dropped", "sha_added", "note"):
            out[c] = (row.get(c) or "").strip()
        out["verdict"] = classify(out)
        rows.append(out)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICTS}
    print("wrote %s: %d rows (%s)" % (out_path, len(rows),
                                      ", ".join("%s %d" % (v, counts[v]) for v in VERDICTS)))
    return 0


def read_rows(path=None):
    path = path or os.path.join(ROOT, OUT)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def reason_of(row):
    """The refusal's family, not its sentence: the writer names each declaration, so the raw note is 198
    one-off strings. The two measured families are a `ByteProperty` type reference and an inline `var` enum;
    anything else falls through verbatim so a new family shows up as its own row."""
    note = (row.get("note") or "").strip()
    if row["verdict"] == "differs":
        return "round trip does not close"
    note = re.sub(r"^(drop refused|add refused):\s*", "", note)
    if "is declared inline on" in note and "drop the `var` instead" in note:
        return "declared inline on a `var` -- drop the `var` instead"
    if "names it as its type" in note and "a record that names the enum keeps it" in note:
        return "a `ByteProperty` names it as its type (a type-reference cascade)"
    note = re.sub(r"\s+", " ", note)
    return note or "(no reason recorded)"


def block(rows):
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICTS}
    lines = ["**%d of %d `const`/`enum` declarations round-trip through the writer: %d close byte for byte "
             "both ways, %d refused by name, %d differ.**"
             % (counts["closed"], len(rows), counts["closed"], counts["refused"], counts["differs"]), ""]
    pkgs = sorted({r["package"] for r in rows}, key=str.lower)
    lines.append("| package | const closed / of | enum closed / of | refused | differs |")
    lines.append("|---|---:|---:|---:|---:|")
    for p in pkgs:
        pr = [r for r in rows if r["package"] == p]
        cell = []
        for kind in ("const", "enum"):
            kr = [r for r in pr if r["kind"] == kind]
            cell.append("%d / %d" % (sum(1 for r in kr if r["verdict"] == "closed"), len(kr)) if kr else "-")
        lines.append("| `%s` | %s | %s | %d | %d |"
                     % (p, cell[0], cell[1],
                        sum(1 for r in pr if r["verdict"] == "refused"),
                        sum(1 for r in pr if r["verdict"] == "differs")))
    lines.append("| **total** | **%d / %d** | **%d / %d** | **%d** | **%d** |"
                 % (sum(1 for r in rows if r["kind"] == "const" and r["verdict"] == "closed"),
                    sum(1 for r in rows if r["kind"] == "const"),
                    sum(1 for r in rows if r["kind"] == "enum" and r["verdict"] == "closed"),
                    sum(1 for r in rows if r["kind"] == "enum"),
                    counts["refused"], counts["differs"]))
    bad = [r for r in rows if r["verdict"] != "closed"]
    if bad:
        groups = {}
        for r in bad:
            groups.setdefault((r["verdict"], reason_of(r)), []).append(r)
        lines.append("")
        lines.append("| verdict | reason | count | declarations |")
        lines.append("|---|---|---:|---|")
        for (verdict, reason), lst in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            names = ["%s/%s.%s:%s" % (r["package"][:-2] if r["package"].lower().endswith(".u") else r["package"],
                                      r["class"], r["kind"], r["name"]) for r in lst]
            shown = ", ".join("`%s`" % n for n in names[:4])
            if len(names) > 4:
                shown += ", ... (%d more)" % (len(names) - 4)
            lines.append("| %s | %s | %d | %s |" % (verdict, reason, len(lst), shown))
    return "\n".join(lines)


def splice(text, new_block):
    a = text.find(MARKERS[0])
    b = text.find(MARKERS[1], a) if a >= 0 else -1
    if a < 0 or b < 0:
        return None
    return text[:a + len(MARKERS[0])] + "\n" + new_block + "\n" + text[b:]


def write_doc(path, rows):
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-package-sweep: %s carries no generated block" % path)
        return 1
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(new)
    print("wrote the generated block in " + path)
    return 0


def check_doc(path, rows):
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    a = text.find(MARKERS[0])
    b = text.find(MARKERS[1], a) if a >= 0 else -1
    if a < 0 or b < 0:
        print("FAIL uscript-package-sweep: %s carries no generated block" % path)
        return 1
    have = text[a + len(MARKERS[0]):b].strip("\n")
    if have != block(rows):
        print("FAIL uscript-package-sweep: the block in %s is not the artifact's" % path)
        return 1
    print("ok   uscript-package-sweep: the page's block is the artifact's")
    return 0


def check(rows=None):
    """No dump, no writes: the committed artifact against the two censuses it swept, and the rule it uses."""
    fails = 0
    # The classifier on the three shapes a row can take.
    cases = (
        ({"add_identical": "yes", "drop_identical": "yes", "added_bytes": "10", "dropped_bytes": "8"}, "closed"),
        ({"add_identical": "", "drop_identical": "", "added_bytes": "", "dropped_bytes": "", "note": "drop refused: x"}, "refused"),
        ({"add_identical": "**no**", "drop_identical": "yes", "added_bytes": "10", "dropped_bytes": "8"}, "differs"),
    )
    for row, want in cases:
        if classify(row) != want:
            print("FAIL uscript-package-sweep: classify(%r) = %s, want %s" % (row, classify(row), want))
            fails += 1
    path = os.path.join(ROOT, OUT)
    if rows is None:
        if not os.path.exists(path):
            print("FAIL uscript-package-sweep: %s is missing" % OUT)
            return 1
        rows = read_rows(path)
    want_keys = {(p, c, k, n): spec for p, c, k, n, spec in census_specs()}
    got_keys = {(r["package"], r["class"], r["kind"], r["name"]): r for r in rows}
    missing = sorted(set(want_keys) - set(got_keys))
    extra = sorted(set(got_keys) - set(want_keys))
    if missing or extra:
        print("FAIL uscript-package-sweep: the artifact's declarations are not the censuses': %d missing, %d extra%s%s"
              % (len(missing), len(extra),
                 (" missing e.g. " + ", ".join("%s/%s.%s:%s" % k for k in missing[:3])) if missing else "",
                 (" extra e.g. " + ", ".join("%s/%s.%s:%s" % k for k in extra[:3])) if extra else ""))
        fails += 1
    if len(rows) != len(got_keys):
        print("FAIL uscript-package-sweep: %d rows hold %d declarations (duplicates)" % (len(rows), len(got_keys)))
        fails += 1
    for r in rows:
        if r.get("verdict") not in VERDICTS:
            print("FAIL uscript-package-sweep: %s/%s.%s:%s verdict %r" % (r["package"], r["class"], r["kind"], r["name"], r.get("verdict")))
            fails += 1
            continue
        want = classify(r)
        if r["verdict"] != want:
            print("FAIL uscript-package-sweep: %s/%s.%s:%s says %s, row implies %s" % (r["package"], r["class"], r["kind"], r["name"], r["verdict"], want))
            fails += 1
        if r["verdict"] == "closed":
            if r["add_identical"] != "yes" or r["drop_identical"] != "yes":
                print("FAIL uscript-package-sweep: %s/%s.%s:%s closed without both identities" % (r["package"], r["class"], r["kind"], r["name"]))
                fails += 1
        if r["verdict"] == "refused" and not (r.get("note") or "").strip():
            print("FAIL uscript-package-sweep: %s/%s.%s:%s refused with no reason" % (r["package"], r["class"], r["kind"], r["name"]))
            fails += 1
        for c in ("sha_shipped", "sha_dropped", "sha_added"):
            if (r.get(c) or "").strip() and not SHA16.match(r[c]):
                print("FAIL uscript-package-sweep: %s/%s.%s:%s %s is not 16 hex" % (r["package"], r["class"], r["kind"], r["name"], c))
                fails += 1
    if fails == 0:
        counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICTS}
        print("ok   uscript-package-sweep: %d declarations, %d closed, %d refused, %d differ"
              % (len(rows), counts["closed"], counts["refused"], counts["differs"]))
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="System directory (…/System)")
    ap.add_argument("--emit-dir", help="the emitter's output directory")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--chunk", type=int, default=6, help="specs per writer process")
    ap.add_argument("--kinds", help="comma list (const,enum); default both")
    ap.add_argument("--package", action="append", help="limit to a package (repeatable)")
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-doc", metavar="PAGE")
    ap.add_argument("--check-doc", metavar="PAGE")
    args = ap.parse_args(argv)
    if args.check:
        return check()
    rows = read_rows() if (args.write_doc or args.check_doc) and not args.dump else None
    if args.write_doc:
        return write_doc(args.write_doc, rows)
    if args.check_doc:
        return check_doc(args.check_doc, rows)
    if not args.dump or not args.emit_dir:
        ap.error("--dump and --emit-dir are required unless --check/--write-doc/--check-doc")
    kinds = {k.strip() for k in (args.kinds or "const,enum").split(",") if k.strip()}
    return sweep(args.dump, args.emit_dir, args.workers, args.chunk, None, args.out, kinds, args.package)


if __name__ == "__main__":
    sys.exit(main())
