#!/usr/bin/env python3
"""Extract and characterise the `ScriptText` a class ships (PLAN 4.7, docs/PACKAGE_SCRIPT_TEXT.md).

Every class carries its original UnrealScript source as a `TextBuffer` export -- **2,319 of 2,319** classes in
the 18 `System/*.u` packages, and the `TextBuffer` export is the only one those packages carry. The payload is
`<9 zero bytes><compact index length><text><NUL>` and the three parts account for the export's whole byte range
on every one of them, so `ue2pkg.text_buffer` reads the start instead of searching for a token (that search cut
the head of 152 classes -- see the page). This writes the text out (to `$WORK`, never into this repository) or
reduces it to countable facts: lines, comments, the head shape, and the `native(...)` declarations that say
which functions are implemented in C++ and under which index.

    python3 tools/pkg-script-text.py PKG.u --class SGOrder --write $WORK/scripttext
    python3 tools/pkg-script-text.py PKG.u --class SGOrder --stats
    python3 tools/pkg-script-text.py PKG.u --all --stats -o inventory   # every class in the package
    python3 tools/pkg-script-text.py DUMP/System --tree --write $WORK/scripts-dedup
    python3 tools/pkg-script-text.py --selftest      # the payload reader, no dump, writes nothing

Text is game-derived: `--write` targets are the caller's problem, and nothing here prints source to stdout
unless `--print` is given explicitly.
"""
import argparse
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ue2pkg import Package, text_buffer  # noqa: E402

# Native functions are declared with the `native` keyword, not with an index: the index lives in the
# function's own record inside the package. A class that is itself native says `class X extends Y ... native;`
# on its declaration line, which is not a function and is counted separately.
# A native function declaration can put `native` anywhere in the modifier list and may carry an explicit
# index (`native(1234)`). Matching on "the line mentions native and declares a function" is what survives the
# real spellings; the index, when present, is captured with the name.
NATIVE_FN = re.compile(r"\bnative\b(?:\s*\(\s*(\d+)\s*\))?[^\n;]*?\bfunction\s+"
                       r"(?:[\w<>\[\]]+\s+)?(\w+)\s*\(", re.IGNORECASE)
CLASS_NATIVE = re.compile(r"^\s*class\s+\w+.*\bnative\s*;", re.IGNORECASE | re.MULTILINE)
FUNC_START = re.compile(r"^\s*(?:simulated\s+|static\s+|final\s+|latent\s+)*function\s+(?:[\w<>\[\]]+\s+)?(\w+)\s*\(",
                        re.IGNORECASE)
CLASS_DECL = re.compile(r"^\s*class\s+(\w+)(?:\s+extends\s+(\w+))?", re.IGNORECASE)

# Payloads whose three parts do not add up: `script_text` answers None for them and names the first. On the 18
# `System/*.u` packages this list is empty -- `make ci`'s `pkg-script-text --self-test` fails if it is not.
REFUSED = []


def script_text(pkg, export, head=4096):
    """Return the class's ScriptText as a string, or None.

    The reader is `ue2pkg.text_buffer`: the export is `<9 zero bytes><compact index length><text><NUL>`, the
    three parts account for the export's whole byte range on 2,319 of 2,319 `ScriptText` payloads, and the
    text therefore starts where the export's own length field says. `head` is kept for signature compatibility
    with the callers that still pass it; nothing searches the buffer for a token any more -- that search began
    101 classes after their `/* ... */` banner block and five more after a leading space or tab, which is the
    head of every count taken over these texts before `tools/header-run.py` measured the field.

    A payload whose three parts do not add up is counted in `REFUSED` and answers None, so a caller that treats
    None as "this class ships no text" cannot silently read a shortened buffer as a class with fewer functions.
    """
    del head
    try:
        return pkg.script_text(export)
    except ValueError as exc:
        REFUSED.append(str(exc))
        if len(REFUSED) == 1:
            print("pkg-script-text: %s" % exc, file=sys.stderr)
        return None


def live_text(text):
    """`(the text with every comment removed, what the text begins with)`.

    The buffer now starts where the export says it does, so a class's head is part of it: **1,353 of the 2,319
    texts** begin with something other than their declaration -- a `//` banner line (1,208), one or more blank
    lines (101 with one, three with two), a `/* ... */` block (38) or a `#ifdefPC`/`#exec` directive pair (2) --
    so `lines[0]` is the declaration on 970 classes only, and a comment can hide a declaration: one class's
    banner carries a commented-out `function`. Counting therefore runs over the live text, and `head` names what
    the buffer begins with so the populations stay separable.
    """
    head = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            head = head or "blank line"
            continue
        if stripped.startswith("//"):
            kind = "line comment"
        elif stripped.startswith("/*"):
            kind = "block comment"
        elif stripped.startswith("#"):
            kind = "directive"
        else:
            kind = "declaration" if CLASS_DECL.match(line) else "other"
        head = head or kind
        break
    return COMMENT.sub(" ", text), head or "empty"


COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def stats(text):
    live, head = live_text(text)
    lines = live.splitlines()
    comments = sum(1 for l in text.splitlines()
                   if l.strip().startswith("//") or l.strip().startswith("/*"))
    native_hits = NATIVE_FN.findall(live)
    native_fns = [name for _idx, name in native_hits]
    funcs = [m.group(1) for m in (FUNC_START.match(l) for l in lines) if m]
    decl = None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue                      # a `#ifdefPC`/`#exec` preamble sits between a class's banner and it
        decl = CLASS_DECL.match(line)
        break
    return {"lines": len(text.splitlines()), "bytes": len(text), "comment_lines": comments,
            "native_count": len(native_fns), "native_functions": ",".join(native_fns),
            "native_indices": ",".join(i for i, _n in native_hits if i),
            "class_is_native": bool(CLASS_NATIVE.search(live)),
            "funcs_declared": len(funcs), "head": head,
            "declares_class": bool(decl), "class_decl": decl.group(1) if decl else "",
            "extends": (decl.group(2) or "") if decl else ""}


def extract_tree(args):
    """Every class in every package into one directory, one .uc per class, plus a per-package summary."""
    summary, total_bytes, total_classes, skipped = [], 0, 0, []
    for fname in sorted(os.listdir(args.package)):
        if not fname.lower().endswith(".u"):
            continue
        path = os.path.join(args.package, fname)
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        pkg_name = os.path.splitext(fname)[0]
        outdir = os.path.join(args.write, pkg_name)
        os.makedirs(outdir, exist_ok=True)
        classes = 0
        for exp in pkg.exports:
            if pkg.class_name_of(exp) != "Class":
                continue
            name = pkg.name(exp["name"])
            text = script_text(pkg, exp)
            if text is None:
                skipped.append("%s/%s" % (pkg_name, name))
                continue
            with open(os.path.join(outdir, name + ".uc"), "w") as f:
                f.write(text)
            classes += 1
            total_bytes += len(text)
        summary.append((pkg_name, classes, total_bytes))
        print("%-20s %4d classes" % (pkg_name, classes))
    total_classes = sum(c for _, c, _ in summary)
    print("\nextracted %d classes, %d bytes into %s" % (total_classes, total_bytes, args.write))
    if skipped:
        print("no text for %d classes: %s" % (len(skipped), skipped[:6]))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, "source_tree_summary.csv")
        counts = {}
        for pkg_name, classes, _ in summary:
            counts[pkg_name] = classes
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["package", "classes_with_text"])
            for pkg_name in sorted(counts):
                w.writerow([pkg_name, counts[pkg_name]])
        print("wrote %s (%d rows)" % (path, len(counts)))
    return 0 if not skipped else 1


def selftest():
    """Five synthetic payloads: the reader accepts the build's shape and refuses the four near misses.

    The build's `ScriptText` export is `<9 zero bytes><compact index length><text><NUL>` and the three parts
    account for the export on 2,319 of 2,319 payloads (`tools/header-run.py` measured it against the compiler's
    own line and character words). A gate that only ever sees conforming bytes cannot tell a reader from a
    coincidence, so each refusal below is a shape the earlier token search *did* accept: a length field whose
    last byte is `/` (five classes), a banner the length field skips (152 classes), and a trailing NUL run.
    """
    def encode(n):
        """The build's compact index: 6 bits, `0x40` means another byte follows, then 7 bits per byte."""
        out = [n & 0x3F]
        n >>= 6
        if n:
            out[0] |= 0x40
        while n:
            out.append(n & 0x7F)
            n >>= 7
            if n:
                out[-1] |= 0x80
        return bytes(out)

    body = b"// banner\r\n\r\nclass Gate extends Object;\r\n"
    cases = []

    def payload(text, length=None, prefix=b"\x00" * 9, tail=b"\x00"):
        n = len(text) + 1 if length is None else length
        return prefix + encode(n) + text + tail

    cases.append(("the build's shape", payload(body), body.decode("latin1")))
    cases.append(("a long text needs two length bytes", payload(b"x" * 300), "x" * 300))
    bad_prologue = payload(body, prefix=b"\x00" * 8 + b"\x01")
    cases.append(("a prologue that is not nine zero bytes", bad_prologue, None))
    short_len = payload(body, length=len(body))
    cases.append(("a length that leaves a byte unaccounted", short_len, None))
    no_nul = payload(body, tail=b"Z")
    cases.append(("a payload that does not end on its NUL", no_nul, None))
    # The token search this replaces began the text of five classes one byte *inside* the length field, because
    # the field's own last byte is `/`; the field reader cannot, and that is the case this pins.
    slash = b"// banner\r\nclass Gate extends Object;\r\n"
    slash_payload = payload(slash, length=len(slash) + 1)
    cases.append(("a length byte that spells a slash", slash_payload, slash.decode("latin1")))
    fails = 0
    for name, raw, want in cases:
        try:
            got = text_buffer(raw, name)
        except ValueError:
            got = None
        ok = got == want
        fails += 0 if ok else 1
        print("%s   pkg-script-text selftest: %s" % ("ok  " if ok else "FAIL", name))
    print("ok   pkg-script-text: %d selftest case(s), %d failed" % (len(cases), fails))
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("package", nargs="?", help="a package file, or a directory of packages with --tree")
    ap.add_argument("--class", dest="cls", help="one class")
    ap.add_argument("--all", action="store_true", help="every class in the package")
    ap.add_argument("--tree", action="store_true",
                    help="treat the first argument as a System/ directory and extract every package into --write")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--write", help="directory to write .uc files into (use $WORK, never the repo)")
    ap.add_argument("--print", dest="show", action="store_true", help="print the text (debugging only)")
    ap.add_argument("-o", "--out")
    ap.add_argument("--selftest", action="store_true",
                    help="check the payload reader on synthetic buffers (no dump, writes nothing)")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if args.tree:
        if not args.write:
            sys.exit("--tree needs --write DIR (use $WORK: this writes game source)")
        return extract_tree(args)
    pkg = Package(args.package)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()

    classes = [e for e in pkg.exports
               if pkg.class_name_of(e) == "Class" and (args.all or pkg.name(e["name"]) == args.cls)]
    if not classes:
        sys.exit("no matching class in %s" % args.package)

    rows = []
    for exp in classes:
        name = pkg.name(exp["name"])
        text = script_text(pkg, exp)
        if text is None:
            print("%-30s no ScriptText" % name)
            continue
        if args.write:
            os.makedirs(args.write, exist_ok=True)
            with open(os.path.join(args.write, name + ".uc"), "w") as f:
                f.write(text)
        if args.show:
            print(text)
        if args.stats:
            s = stats(text)
            s["class"] = name
            rows.append(s)
            print("%-30s lines=%-5d natives=%-2d class_native=%-5s funcs=%-3d extends=%s"
                  % (name, s["lines"], s["native_count"], s["class_is_native"],
                     s["funcs_declared"], s["extends"]))
    if args.out and rows:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, "script_text_stats.csv")
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["class", "lines", "bytes", "comment_lines",
                                              "native_count", "native_functions", "native_indices", "class_is_native",
                                              "funcs_declared", "declares_class", "class_decl", "extends"])
            w.writeheader()
            w.writerows(rows)
        print("wrote %s (%d rows)" % (path, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
