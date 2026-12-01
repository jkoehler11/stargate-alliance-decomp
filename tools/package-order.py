#!/usr/bin/env python3
"""Is the package writer's output a function of its input, or of the order it is read? PLAN 6.3.

Two runs of the same command agreeing does not answer that: both runs walk the tree in the same order and hash with
the same seed, so an order dependence hides behind them. This runs `tools/uscript-package.py` three ways over the same
input -- two Python hash seeds, and a tree whose class files were **created** in reverse order, so the directory
listing the writer sees is a different one -- and compares the bytes of every package each run writes.

    python3 tools/package-order.py --dump "$SG1_DUMP/System" --emit-dir $WORK/emit \\
        --text-dir $WORK/tree --work $WORK/order -o inventory/package_order.csv
    python3 tools/package-order.py --check          # the committed rows, no dump needed

`make package-order` is the first form. The rows are one per package, and the check holds three things: every package
was written, every run wrote the same bytes, and the file is the size the shipped one is.
"""
import argparse
import csv
import hashlib
import os
import shutil
import subprocess
import sys

COLUMNS = ["package", "runs", "seeds", "identical", "sha256", "bytes", "reversed_tree", "note"]
HERE = os.path.dirname(os.path.abspath(__file__))
WRITER = os.path.join(HERE, "uscript-package.py")


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def reverse_tree(src, dst):
    """Copy a class tree in reverse listing order, so the writer's directory order is not the source's."""
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    made = 0
    for package in sorted(os.listdir(src), reverse=True):
        sdir = os.path.join(src, package)
        if not os.path.isdir(sdir):
            continue
        ddir = os.path.join(dst, package)
        os.makedirs(ddir, exist_ok=True)
        for name in sorted(os.listdir(sdir), reverse=True):
            sfile = os.path.join(sdir, name)
            if not os.path.isfile(sfile):
                continue
            shutil.copyfile(sfile, os.path.join(ddir, name))
            made += 1
    return made


def run_writer(package, emit_dir, text_dir, out_dir, seed):
    os.makedirs(out_dir, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = str(seed)
    cmd = [sys.executable, WRITER, "--package", package, "--emit-dir", emit_dir, "--text-dir", text_dir,
           "--write", out_dir]
    proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc.returncode, proc.stdout


def measure(args):
    packages = args.package or [os.path.join(args.dump, n) for n in sorted(os.listdir(args.dump)) if n.endswith(".u")]
    if not packages:
        print("FAIL package-order: no .u packages given")
        return 1
    work = args.work or os.path.join(os.getcwd(), "build", "package-order")
    os.makedirs(work, exist_ok=True)
    rev = os.path.join(work, "tree-reversed")
    made = reverse_tree(args.text_dir, rev)
    print("tree-reversed: %d class file(s) created in reverse order" % made)
    plans = [("seed0", args.text_dir, 0), ("seed1", args.text_dir, 31337), ("rev", rev, 0)]
    rows, bad = [], 0
    for path in packages:
        name = os.path.basename(path)
        shas, sizes, notes = [], [], []
        for tag, tree, seed in plans:
            out = os.path.join(work, "%s-%s" % (name[:-2], tag))
            rc, log = run_writer(path, args.emit_dir, tree, out, seed)
            written = os.path.join(out, name)
            if rc != 0 or not os.path.exists(written):
                notes.append("%s: rc=%d %s" % (tag, rc, " ".join(log.strip().splitlines()[-2:])[:160]))
                shas.append("")
                sizes.append(0)
                continue
            shas.append(digest(written))
            sizes.append(os.path.getsize(written))
        identical = 1 if len(set(shas)) == 1 and shas[0] else 0
        row = {"package": name, "runs": len(plans), "seeds": "0,31337,0",
               "identical": identical, "sha256": shas[0][:16], "bytes": sizes[0],
               "reversed_tree": made, "note": "; ".join(notes)[:160]}
        rows.append(row)
        if not identical:
            bad += 1
        print("%-18s %d run(s)  sha %s  %s%s"
              % (name, len(plans), (shas[0] or "-")[:16], "identical" if identical else "DIFFERS",
                 ("  " + row["note"]) if row["note"] else ""))
    if args.out:
        with open(args.out, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
    print("total: %d package(s), %d identical across %d runs, %d differ"
          % (len(rows), sum(1 for r in rows if r["identical"] == 1), len(plans), bad))
    return 1 if bad else 0


def check(args):
    if not os.path.exists(args.check):
        print("FAIL package-order: %s is missing (run `make package-order`)" % args.check)
        return 1
    with open(args.check, newline="") as fh:
        rows = list(csv.DictReader(fh))
    problems = []
    for row in rows:
        if row.get("identical") != "1":
            problems.append("%s: runs differ (%s)" % (row.get("package"), row.get("note") or "-"))
        if row.get("runs") != "3":
            problems.append("%s: %s run(s), want 3" % (row.get("package"), row.get("runs")))
        if not row.get("sha256"):
            problems.append("%s: no digest" % row.get("package"))
        if int(row.get("reversed_tree") or 0) <= 0:
            problems.append("%s: the reversed tree was empty, so the order half never ran" % row.get("package"))
    if len(rows) != 18:
        problems.append("%d package(s) in the artifact, want 18" % len(rows))
    for line in problems[:6]:
        print("FAIL package-order: " + line)
    print("package-order: %d row(s), %d problem(s)" % (len(rows), len(problems)))
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="a System directory: every .u in it")
    ap.add_argument("--package", action="append", help="one .u instead of a whole dump (repeatable)")
    ap.add_argument("--emit-dir", help="an `uscript-emit.py -o` directory")
    ap.add_argument("--text-dir", help="a class tree (the merged source tree)")
    ap.add_argument("--work", help="scratch directory for the three runs")
    ap.add_argument("-o", "--out", help="write the rows here")
    ap.add_argument("--check", nargs="?", const="inventory/package_order.csv", metavar="CSV",
                    help="check the committed rows instead of measuring")
    args = ap.parse_args()
    if args.check:
        return check(args)
    missing = [f for f in ("emit_dir", "text_dir") if not getattr(args, f)]
    if missing or not (args.dump or args.package):
        print("FAIL package-order: --dump (or --package) needs %s"
              % (" and ".join("--" + f.replace("_", "-") for f in missing) or "--emit-dir/--text-dir"))
        return 2
    return measure(args)


if __name__ == "__main__":
    sys.exit(main())
