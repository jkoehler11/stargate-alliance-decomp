#!/usr/bin/env python3
"""An edit that must not move a bytecode: a text-only change recompiled over the whole corpus.

Every score this project has of the front end compares a body compiled from **the shipped text** against the
shipped bytes, so a tool that echoed the package's own payload would pass all of them. This is the first census
whose edit is *not* in the corpus: it inserts a comment at the start of every function body in the extracted
tree, recompiles the corpus from that text, and requires

  * every body byte-identical to the shipped one -- a comment is not a statement, so the compiler must not see
    it, and the corpus run's 11,689 rows are the control; and
  * the package writer to carry the edited class's *text* payload at its new length while every body's stays put,
    which is the cheapest real edit a compile loop makes.

What it is not: a boot. Nothing here runs a package; the boot at package scale is the runtime stream's instrument.

    python3 tools/uscript-invariance.py --tree "$WORK/tree" --dump "$SG1_DUMP/System" -o inventory \\
        --work "$WORK/invariance"

`--check` runs the transform and its inverse on synthetic text with no dump and writes nothing, which is what
`make ci` holds (`make edit-invariance` regenerates the artifact).
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import shutil
import subprocess
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

COLUMNS = ["transform", "package", "bodies", "identical", "differ", "refused", "classes",
           "package_shipped", "package_written", "payloads_resized", "pairs_exact", "pairs_differ",
           "pair_position_exact", "pair_position_other", "note"]

# The one edit: a comment on its own line, immediately after the body's opening brace. It is the cheapest thing a
# source tree can gain that no compiler may see, and it moves every following character -- so a tool that echoes
# the shipped payload cannot produce the pair the same edit implies.
TRANSFORMS = {"comment-line": "\t// invariance\n"}


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def body_braces(text):
    """Every position just past a `function`/`event` declaration's opening brace, in text order.

    The same regex the cutter and the pair rule use (`uscript-dis._SRC_FUNC`), so the edit lands in the bodies
    those two tools read rather than in a second parser's idea of them. A brace inside a string or a comment is
    not skipped here: the insertion sits immediately after the first `{` that follows the declaration's
    parameter list, and a `{` inside a literal before the body would be a body that does not parse.
    """
    dis = _module("uscript_dis", "uscript-dis.py")
    out = []
    for m in dis._SRC_FUNC.finditer(text):
        k = text.find("{", m.end())
        if k >= 0:
            out.append(k + 1)
    return out


def transform(text, kind):
    """`text` with the transform's insertion after every body brace, plus the inserted byte count."""
    ins = TRANSFORMS[kind]
    spots = body_braces(text)
    out, last = [], 0
    for p in spots:
        out.append(text[last:p])
        out.append(ins)
        last = p
    out.append(text[last:])
    return "".join(out), len(spots), len(spots) * len(ins)


def write_tree(tree, dest, kind):
    """Copy `tree` to `dest` with the transform applied to every `.uc`; returns `(files, insertions, bytes)`."""
    files = spots = added = 0
    for dirpath, _dirs, names in os.walk(tree):
        for name in sorted(names):
            if not name.endswith(".uc"):
                continue
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, tree)
            dst = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            # `newline=""`: universal-newline reading would turn every CRLF into LF and shrink the text
            # payload by one byte a line -- an edit that looks like a comment and is really a reflow.
            with open(src, encoding="utf-8", errors="surrogateescape", newline="") as fh:
                text = fh.read()
            new, n, a = transform(text, kind)
            with open(dst, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
                fh.write(new)
            files += 1
            spots += n
            added += a
    return files, spots, added


def class_key(texts, cls):
    """The class's own text: an exact key first, then a case-insensitive exact, then a unique suffix.

    `pair_positions` resolved the class with `endswith(cls)` over the dict, so `MainMenu` took `VSMainMenu`'s text
    and `MapFileList` took `MultiplayerMapFileList`'s -- five of 334 rows were compared against another class's
    text and read as a pair that moved by the wrong amount (measured 2026-12-15).
    """
    if cls in texts:
        return cls
    low = cls.lower()
    for k in texts:
        if k.lower() == low:
            return k
    hits = [k for k in texts if k.lower().endswith(low)]
    return hits[0] if len(hits) == 1 else None


def pair_positions(shipped, written, ins=15):
    """`(exact, other)`: does each written pair equal the shipped one plus the insertions in front of it?

    The pair is a declaration's first statement *position* in the class text (UNKNOWNS U46). The edit puts `ins`
    bytes (and one line) after every body's opening brace, so a declaration's pair must move by exactly the
    insertions that precede its first statement and by nothing else -- which is a different number for every
    declaration in a class, and the reason the writer's own counter ("moved by the class text's whole length")
    only matches the last few. This is the rule measured on the edited class rather than on a prepended string.
    """
    import struct as _struct
    from ue2pkg import Package as _P
    hr = _module("header_run", "header-run.py")
    a, b = _P(shipped), _P(written)
    for p in (a, b):
        p.read_names()
        p.read_imports()
        p.read_exports()
    kinds = {e["index"] + 1: a.class_name_of(e) for e in a.exports}
    texts = hr.class_texts(a)
    exact = other = 0
    for ea, eb in zip(a.exports, b.exports):
        if kinds.get(ea["index"] + 1) != "Function" or ea["size"] != eb["size"]:
            continue
        cls = a.name(a.exports[ea["outer"] - 1]["name"]) if ea["outer"] > 0 else ""
        owner = hr.outer_class(a, ea)
        if owner is not None:
            # A state declaration's outer is the state, not the class (2,137 of the corpus's Function exports).
            cls = a.name(owner["name"])
        key = class_key(texts, cls)
        if not key:
            other += 1
            continue
        text = texts[key][0]
        fname = a.name(ea["name"])
        cands = hr.candidates(text, fname)
        if not cands:
            other += 1
            continue
        pos = cands[0][1]
        n = sum(1 for br in body_braces(text) if br <= pos)
        pay_a = a.data[ea["offset"]:ea["offset"] + ea["size"]]
        pay_b = b.data[eb["offset"]:eb["offset"] + eb["size"]]
        try:
            pa = up_pair(pay_a, ea["name"])
            pb = up_pair(pay_b, eb["name"])
        except Exception:                             # noqa: BLE001
            other += 1
            continue
        want = (pa[0] + n, pa[1] + ins * n)
        if pb == want:
            exact += 1
        else:
            other += 1
    return exact, other


def up_pair(payload, name_index):
    """`(line, position)` from a `Function` payload: the two dwords after the front's name (U46)."""
    import struct as _struct
    vals, end = [], 0
    dis = _module("uscript_dis", "uscript-dis.py")
    while True:
        v, end = dis.read_index(payload, end)
        vals.append(v)
        if v == name_index:
            break
        if len(vals) > 8:
            raise ValueError("front")
    return _struct.unpack_from("<I", payload, end + 4)[0], _struct.unpack_from("<I", payload, end + 8)[0]


def count_tree(tree, kind):
    """`(files, bodies, bytes)` the edit would write, without writing it -- what a `--from` report needs."""
    files = spots = added = 0
    for dirpath, _dirs, names in os.walk(tree):
        for name in sorted(names):
            if not name.endswith(".uc"):
                continue
            with open(os.path.join(dirpath, name), encoding="utf-8", errors="surrogateescape", newline="") as fh:
                text = fh.read()
            n = len(body_braces(text))
            files += 1
            spots += n
            added += n * len(TRANSFORMS[kind])
    return files, spots, added


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def collect(outdir, only=None):
    """`{package: Counter}` from an emitter run's artifact plus its residue directory."""
    rows = []
    art = os.path.join(outdir, "uscript_emit.csv")
    if os.path.exists(art):
        rows += read_rows(art)
    res = os.path.join(outdir, "res", "residue.csv")
    if os.path.exists(res):
        rows += read_rows(res)
    per = collections.defaultdict(collections.Counter)
    for row in rows:
        if only and row["package"].strip().lower() not in only:
            continue
        p = row["package"].strip()
        if not p.lower().endswith(".u"):
            # The emitter's own artifact ends with a `(census)` footer row; it is the run's total, not a package.
            continue
        per[p]["rows"] += 1
        dev = (row.get("differ") or "").strip().lower()
        if dev in ("1", "true", "yes"):
            per[p]["differ"] += 1
        elif not (row.get("ours") or "").strip():
            per[p]["refused"] += 1
        elif "reason" in row:
            # A row from `res/residue.csv` is a body the run *did* model and whose bytes differ from the
            # shipped ones -- the emitter files it there rather than in the artifact, which is a filing
            # convention, not a refusal. Counting it as identical was the first version's bug: 18 differing
            # bodies read as a perfect score.
            per[p]["differ"] += 1
        else:
            per[p]["identical"] += 1
    return per


def check(_args):
    """The transform on synthetic text: one insertion per body, the braces found by the shared regex, and the
    inverse (cut the inserted text) restoring the input -- no dump, no writes."""
    text = ("class A extends B;\n\n"
            "function int One()\n{\n\treturn 1;\n}\n\n"
            "state Idle\n{\nBegin:\n\tfunction int Two()\n\t{\n\t\treturn 2;\n\t}\n}\n\n"
            "event Touched(Actor Other)\n{\n\tif (Other != None)\n\t{\n\t\tOther.Destroy();\n\t}\n}\n")
    once, n, added = transform(text, "comment-line")
    if n != 3 or added != 3 * len(TRANSFORMS["comment-line"]):
        print("FAIL uscript-invariance: %d bodies inserted (want 3), %d bytes (want %d)"
              % (n, added, 3 * len(TRANSFORMS["comment-line"])))
        return 1
    back = once.replace(TRANSFORMS["comment-line"], "")
    if back != text:
        print("FAIL uscript-invariance: the insertion is not the inverse of cutting it back out")
        return 1
    if body_braces("function int F()\n{\n\treturn 0;\n}\n") != [18]:
        print("FAIL uscript-invariance: the brace of a one-statement body is at %r, want 18"
              % (body_braces("function int F()\n{\n\treturn 0;\n}\n"),))
        return 1
    # A declaration the regex does not read (a `native` stub has no body) must not be edited.
    if body_braces("native function int F();\n") != []:
        print("FAIL uscript-invariance: a body-less native declaration was edited")
        return 1
    # The class-key resolution: `MainMenu` must not take `VSMainMenu`'s text, `MapFileList` not
    # `MultiplayerMapFileList`'s, and a class the package does not carry must answer None rather than a stranger.
    synth_texts = {"VSMainMenu": ("vs", 0), "MainMenu": ("mm", 0),
                   "MultiplayerMapFileList": ("mp", 0), "MapFileList": ("mf", 0)}
    if class_key(synth_texts, "MainMenu") != "MainMenu" \
            or class_key(synth_texts, "MapFileList") != "MapFileList" \
            or class_key(synth_texts, "mainmenu") != "MainMenu" \
            or class_key(synth_texts, "NotAClass") is not None:
        print("FAIL uscript-invariance: the class key resolves a suffix match as the class's own text")
        return 1
    print("ok   uscript-invariance: 3 bodies edited, the cut is the inverse, a native stub is left alone")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", help="the extracted source corpus ($WORK/tree)")
    ap.add_argument("--dump", help="the dump's System directory")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--work", help="scratch directory for the edited tree and the emitter run")
    ap.add_argument("--transform", default="comment-line", choices=sorted(TRANSFORMS))
    ap.add_argument("--package", action="append", default=[],
                    help="also write this package from the edited tree and report its diff (default StargateMenus)")
    ap.add_argument("--from", dest="from_dir", metavar="DIR",
                    help="report an existing emit run instead of recompiling the corpus (the tree edit is skipped too)")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not args.tree or not args.dump:
        print("FAIL uscript-invariance: --tree and --dump are required (neither lives in the repo)")
        return 2
    work = args.work or os.path.join(os.path.expanduser("~"), "sg1", "work", "invariance")
    edited = os.path.join(work, "tree-" + args.transform)
    outdir = os.path.join(work, "emit-" + args.transform)
    if args.from_dir:
        # Reporting a run that already happened: the corpus walk is ~10-20 minutes and the edit beside it is the
        # same edit, so the artifact must be re-derivable without paying for it twice.
        edited = os.path.join(work, "tree-" + args.transform)
        outdir = args.from_dir
        if not os.path.isdir(outdir):
            print("FAIL uscript-invariance: --from names no directory (%s)" % outdir)
            return 1
        files, spots, added = count_tree(args.tree, args.transform)
        print("report %s (no walk; the tree edit is %d bodies over %d files, %d bytes)"
              % (outdir, spots, files, added))
    else:
        if os.path.isdir(edited):
            shutil.rmtree(edited)
        os.makedirs(edited, exist_ok=True)
        files, spots, added = write_tree(args.tree, edited, args.transform)
        print("edit   %s: %d files, %d bodies, %d bytes inserted" % (args.transform, files, spots, added))
        if os.path.isdir(outdir):
            shutil.rmtree(outdir)
        os.makedirs(outdir, exist_ok=True)
        cmd = [sys.executable, os.path.join(ROOT, "tools", "uscript-emit.py"), "--tree", edited,
               "--dump", args.dump, "-o", outdir, "--residue-out", os.path.join(outdir, "res")]
        print("run    " + " ".join(cmd))
        rc = subprocess.call(cmd)
        if rc != 0:
            print("FAIL uscript-invariance: the emitter run answered %d" % rc)
            return 1
    per = collect(outdir)

    # The package writer carries the edited *text*: one payload resized, every body unchanged, the pairs
    # recomputed against the longer text. It is the compile loop's cheapest edit, and the two gates above are
    # what say it changed nothing else.
    pw_rows = {}
    for want in (args.package or ["StargateMenus"]):
        src = os.path.join(args.dump, want if want.endswith(".u") else want + ".u")
        if not os.path.exists(src):
            print("FAIL uscript-invariance: no package %s" % src)
            return 1
        dst = os.path.join(work, "written", os.path.basename(src))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        wcmd = [sys.executable, os.path.join(ROOT, "tools", "uscript-package.py"), "--package", src,
                "--emit-dir", outdir, "-o", dst, "--text-dir", edited, "--refresh-pairs"]
        print("write  " + " ".join(wcmd))
        got = subprocess.run(wcmd, capture_output=True, text=True)
        sys.stdout.write(got.stdout)
        sys.stderr.write(got.stderr)
        if got.returncode != 0:
            print("FAIL uscript-invariance: the writer answered %d" % got.returncode)
            return 1
        pw_rows[want] = (src, dst, got.stdout)

    rows = []
    pos_exact = pos_other = None
    if spots:
        rows.append({"transform": args.transform, "package": "(edit)", "bodies": spots, "identical": "", "differ": "",
                     "refused": "", "classes": files, "package_shipped": "", "package_written": "",
                     "payloads_resized": "", "pairs_exact": "", "pairs_differ": "",
                     "pair_position_exact": "" if pos_exact is None else pos_exact,
                     "pair_position_other": "" if pos_other is None else pos_other,
                     "note": "%d bytes inserted, %d class files edited"
                     % (added, files)})
    for pkg in sorted(per):
        c = per[pkg]
        rows.append({"transform": args.transform, "package": pkg, "bodies": c["rows"],
                     "identical": c["identical"], "differ": c["differ"], "refused": c["refused"],
                     "classes": "", "package_shipped": "", "package_written": "", "payloads_resized": "",
                     "pairs_exact": "", "pairs_differ": "", "pair_position_exact": "", "pair_position_other": "",
                     "note": ""})
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "edit_invariance.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    tot = collections.Counter()
    for pkg in per:
        for k, v in per[pkg].items():
            tot[k] += v
    print("score  %d bodies, %d identical, %d differ, %d refused -> %s"
          % (tot["rows"], tot["identical"], tot["differ"], tot["refused"], path))
    for want, (src, dst, log) in pw_rows.items():
        a = os.path.getsize(src)
        b = os.path.getsize(dst)
        print("package %s %d -> %d (%+d)" % (want, a, b, b - a))
        pos_exact = pos_other = None
        try:
            pos_exact, pos_other = pair_positions(src, dst, ins=len(TRANSFORMS[args.transform]))
        except Exception as exc:                     # noqa: BLE001 - a report, never a silent pass
            print("note   the pair-position check did not run (%s)" % exc)
        pairs = re.search(r"pairs shifted: (\d+) \(unmoved (\d+), moved by exactly the text's length (\d+), "
                          r"otherwise (\d+)\)", log)
        texts = re.search(r"text payloads: (\d+) written, (\d+) changed, (\d+) resized", log)
        rows.append({"transform": args.transform, "package": want + " (writer)", "bodies": "",
                     "identical": "", "differ": "", "refused": "", "classes": "",
                     "package_shipped": a, "package_written": b,
                     "payloads_resized": texts.group(3) if texts else "",
                     "pairs_exact": pairs.group(3) if pairs else "",
                     "pairs_differ": pairs.group(4) if pairs else "",
                     "pair_position_exact": "" if pos_exact is None else pos_exact,
                     "pair_position_other": "" if pos_other is None else pos_other,
                     "note": "pairs unmoved %s, text payloads written %s, changed %s"
                     % (pairs.group(2) if pairs else "?", texts.group(1) if texts else "?",
                        texts.group(2) if texts else "?")})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    # A differing body is expected where it carries an `assert`: the operand is the class text's absolute source
    # line (`docs/L1_READINESS.md`), this edit inserts a line in every body, and `inventory/assert_operand.csv`
    # lists the carriers (18: Engine 12, IpDrv 1, UWindow 5). A run is judged on the residue being exactly them --
    # nothing refused and every differing body an assert carrier. The old criterion (`differ == 0`) made every
    # correct run exit 1 once the assert rule landed.
    differ_bodies = set()
    for art, whole in ((os.path.join(outdir, "uscript_emit.csv"), False),
                       (os.path.join(outdir, "res", "residue.csv"), True)):
        if not os.path.exists(art):
            continue
        for row in read_rows(art):
            dev = (row.get("differ") or "").strip().lower()
            if not whole and dev not in ("1", "true", "yes"):
                continue
            pkg_n = (row.get("package") or "").strip().lower()
            if pkg_n.endswith(".u"):
                pkg_n = pkg_n[:-2]
            differ_bodies.add((pkg_n, (row.get("class") or "").strip().lower(),
                               (row.get("function") or "").strip().lower()))
    carriers = set()
    ao = os.path.join(ROOT, "inventory", "assert_operand.csv")
    if os.path.exists(ao):
        for row in read_rows(ao):
            carriers.add(((row.get("package") or "").strip().lower(),
                          (row.get("class") or "").strip().lower(),
                          (row.get("function") or "").strip().lower()))
    stray = sorted(differ_bodies - carriers)
    if tot["refused"] or stray or (tot["differ"] and not carriers):
        print("FAIL uscript-invariance: %d refused, %d differing body(ies) are not assert carriers%s"
              % (tot["refused"], len(stray),
                 (": " + ", ".join("%s.%s.%s" % x for x in stray[:4])) if stray else ""))
        return 1
    print("ok   uscript-invariance: %d differing bod(ies) are the %d assert carrier(s) the operand rule expects"
          % (tot["differ"], len(carriers)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
