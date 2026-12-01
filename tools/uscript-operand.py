#!/usr/bin/env python3
"""What number an `assert`'s operand is: the source line, the body's own line, or a character position.

`docs/L1_READINESS.md`'s edit-invariance section found 18 bodies that move when a comment line is inserted, and
every one of them spells an `assert` whose bytecode carries a value the compiler writes from the text's position
(`09 <uint16> <expr> 08 28`: the opcode, the operand, the expression). What the operand *counts* was left as the
page's next instrument: the line, a line within the body, or the character position. One edit separates the three,
because they move by different amounts under the three edits below:

| case | characters before the assert | lines before it |
|---|---|---|
| `control` | 0 | 0 |
| `blank-line-in-body` -- `\\n` just after the body's opening brace | +1 | +1 |
| `spaces-before-assert` -- 12 spaces in front of the statement | **+12** | **0** |
| `blank-line-at-head` -- `\\n` before the class declaration | +1 | +1 (absolute), 0 inside the body |

A character position moves by 12 in the second row and an absolute line by 1; a body-relative line moves by 0 there
and by 0 in the third. So the three columns of the artifact read the answer off the bytes instead of asserting it.

Each case is compiled by the project's own emitter (`tools/uscript-emit.py --only <package>`) from a tree with that
one edit, so the operand is the emitter's output, not a hand-assembled guess.

    python3 tools/uscript-operand.py --tree "$WORK/scripts-dedup" --dump "$SG1_DUMP/System" \\\\
        --class IpDrv/UdpGamespyQuery.PreBeginPlay --work "$WORK/operand" -o inventory

`--check` reads a synthetic body and drives the transforms with no dump and no writes.
"""

import argparse
import csv
import importlib.util
import os
import shutil
import subprocess
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

COLUMNS = ["case", "package", "class", "function", "chars", "lines", "operand", "delta", "other_bytes", "verdict"]
SPACES = 12
CASES = ("control", "blank-line-in-body", "spaces-before-assert", "blank-line-at-head")


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sd = _module("uscript_dis", "uscript-dis.py")


def body_span(text, fname):
    """`(brace_pos, end)` of the body of the declaration named `fname`, from the text's own tokens.

    The declaration is found with the cutter's regex (`uscript-dis._SRC_FUNC`), the body opens at the first `{`
    after the parameter list and closes at the matching `}` -- so an edit lands inside *this* body and not in the
    next declaration's.
    """
    want = fname.lower()
    for m in sd._SRC_FUNC.finditer(text):
        head = text[m.start():m.end()]
        name = head.split("(")[0].split()[-1].lstrip("*&").lower()
        if name != want:
            continue
        k = text.find("{", m.end())
        if k < 0:
            return None
        depth = 0
        for j in range(k, len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    return k, j
        return None
    return None


def edit(text, fname, case):
    """`(edited text, characters added, lines added)` for one case; raises when the shape is not there."""
    if case == "control":
        return text, 0, 0
    if case == "blank-line-at-head":
        return "\n" + text, 1, 1
    span = body_span(text, fname)
    if span is None:
        raise ValueError("no body for %s" % fname)
    k, end = span
    if case == "blank-line-in-body":
        return text[:k + 1] + "\n" + text[k + 1:], 1, 1
    if case == "spaces-before-assert":
        m = None
        for cand in sd._SRC_ASSERT.finditer(text, k, end) if hasattr(sd, "_SRC_ASSERT") else []:
            m = cand
            break
        if m is None:
            i = text.lower().find("assert", k, end)
            if i < 0:
                raise ValueError("no assert in the body of %s" % fname)
            line_start = text.rfind("\n", k, i) + 1
            return text[:line_start] + " " * SPACES + text[line_start:], SPACES, 0
        line_start = text.rfind("\n", k, m.start()) + 1
        return text[:line_start] + " " * SPACES + text[line_start:], SPACES, 0
    raise ValueError("unknown case %r" % case)


def operand_of(body):
    """`(offset, value)` of an `assert`'s uint16 operand, or None: `09 <uint16>` at a token-fresh offset."""
    if body is None or len(body) < 3:
        return None
    for i in range(len(body) - 2):
        if body[i] == 0x09:
            v = body[i + 1] | (body[i + 2] << 8)
            if 0 < v <= 0xFFFF:
                return i + 1, v
    return None


def body_of(emit_dir, package, cls, fname):
    """`(hex, verdict)` for one body from an emitter run: the artifact's row, or its residue's."""
    for sub, extra in (("uscript_emit.csv", None), (os.path.join("res", "residue.csv"), "reason")):
        path = os.path.join(emit_dir, sub)
        if not os.path.exists(path):
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if (row.get("package", "").strip().lower().rstrip(".u") == package.lower().rstrip(".u")
                        and row.get("class", "").strip().lower() == cls.lower()
                        and row.get("function", "").strip().lower() == fname.lower()):
                    return ((row.get("ours") or "").strip(),
                            (row.get("verdict") or row.get("reason") or extra or "").strip())
    return "", "no row"


def run_case(base_tree, dump, work, package, cls_file, fname, case):
    """Compile one class file with one edit and answer `(body hex, verdict, chars, lines, log)`."""
    tree = os.path.join(work, "tree-" + case)
    if os.path.isdir(tree):
        shutil.rmtree(tree)
    shutil.copytree(base_tree, tree)
    path = os.path.join(tree, cls_file)
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as fh:
        text = fh.read()
    new, chars, lines = edit(text, fname, case)
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        fh.write(new)
    out = os.path.join(work, "emit-" + case)
    if os.path.isdir(out):
        shutil.rmtree(out)
    cmd = [sys.executable, os.path.join(ROOT, "tools", "uscript-emit.py"), "--tree", tree, "--dump", dump,
           "-o", out, "--residue-out", os.path.join(out, "res"), "--only", package + ".u"]
    got = subprocess.run(cmd, capture_output=True, text=True)
    body, verdict = body_of(out, package, os.path.basename(cls_file)[:-3], fname) if got.returncode == 0 else ("", "")
    return body, verdict, chars, lines, got.stdout + got.stderr


def rows_for(base_tree, dump, work, target, out):
    package = target.split("/")[0]
    cls_name = target.split("/")[1].split(".")[0]
    cls_file = os.path.join(package, cls_name + ".uc")
    fname = target.split(".")[-1]
    rows, control, ctrl_operand = [], None, None
    for case in CASES:
        body, verdict, chars, lines, log = run_case(base_tree, dump, work, package, cls_file, fname, case)
        if not body:
            raise SystemExit("FAIL uscript-operand: %s produced no body for %s\n%s" % (case, target, log[-2000:]))
        b = bytes.fromhex(body)
        ops = operand_of(b)
        if control is None:
            control, ctrl_operand = b, ops
        # A byte that differs **outside** the operand's own two bytes is a second change, and a case that carries
        # one is not evidence about the operand alone -- the column says how many.
        other = 0
        if ctrl_operand is not None and len(b) == len(control):
            lo = ctrl_operand[0]
            other = sum(1 for i, (x, y) in enumerate(zip(control, b)) if x != y and not (lo <= i < lo + 2))
        elif len(b) != len(control):
            other = abs(len(b) - len(control))
        rows.append({"case": case, "package": package, "class": cls_name, "function": fname,
                     "chars": chars, "lines": lines,
                     "operand": "" if ops is None else ops[1],
                     "delta": "" if (ops is None or ctrl_operand is None) else ops[1] - ctrl_operand[1],
                     "other_bytes": other,
                     "verdict": verdict})
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "assert_operand.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    print("%-20s %6s %6s %8s %6s %6s  %s" % ("case", "chars", "lines", "operand", "delta", "other", "verdict"))
    for r in rows:
        print("%-20s %6s %6s %8s %6s %6s  %s" % (r["case"], r["chars"], r["lines"], r["operand"], r["delta"],
                                                 r["other_bytes"], r["verdict"]))
    by = {r["case"]: r for r in rows}

    def d(case):
        v = by[case]["delta"]
        return None if v == "" else int(v)

    still = d("spaces-before-assert") == 0 and d("blank-line-at-head") == 1 and d("blank-line-in-body") == 1
    char_pos = d("spaces-before-assert") == SPACES
    body_line = d("blank-line-at-head") == 0 and d("spaces-before-assert") == 0
    print("read  %s" % ("the class text's absolute source line (uint16)"
                        if still else "a character position" if char_pos else
                        "a line within the body" if body_line else "no candidate fits -- see the table"))
    print("wrote " + path)
    return 0 if still or char_pos or body_line else 1


def check(_args):
    """The operand reader and each transform on a synthetic class, no dump and no writes."""
    text = ("class A extends B;\n\n"
            "function bool F()\n{\n\tif (X)\n\t{\n\t\tassert(false);\n\t}\n\treturn true;\n}\n\n"
            "function bool G()\n{\n\tassert(1 == 2);\n\treturn false;\n}\n")
    span = body_span(text, "F")
    if span is None:
        print("FAIL uscript-operand: the body of F was not found")
        return 1
    head, chars, lines = edit(text, "F", "blank-line-in-body")
    if (chars, lines) != (1, 1) or head[:span[0] + 1] + "\n" != head[:span[0] + 2]:
        print("FAIL uscript-operand: the body-line insert is %r" % ((chars, lines),))
        return 1
    sp, chars, lines = edit(text, "F", "spaces-before-assert")
    if (chars, lines) != (SPACES, 0) or ("\n" + " " * SPACES + "\t") not in sp:
        print("FAIL uscript-operand: the spaces insert is %r" % ((chars, lines),))
        return 1
    if body_span(text, "G") is None or "assert(1 == 2);" not in text[slice(*body_span(text, 'G'))]:
        print("FAIL uscript-operand: the second body's span does not hold its own assert")
        return 1
    if operand_of(b"\x04\x0b\x47") is not None:
        print("FAIL uscript-operand: a body with no assert answered an operand")
        return 1
    got = operand_of(bytes.fromhex("04" "1d" "09" "3b00" "08" "28" "0b47"))
    if got != (3, 0x3B):
        print("FAIL uscript-operand: the operand of an assert body read %r, want (3, 59)" % (got,))
        return 1
    print("ok   uscript-operand: both edits land in the named body, a body with no assert has no operand")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", help="the extracted source corpus")
    ap.add_argument("--dump", help="the dump's System directory")
    ap.add_argument("--class", dest="target", metavar="PKG/Class.Function",
                    help="the assert body to probe (default IpDrv/UdpGamespyQuery.PreBeginPlay)")
    ap.add_argument("--work", help="scratch directory for the edited trees and the emitter runs")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not args.tree or not args.dump:
        print("FAIL uscript-operand: --tree and --dump are required (neither lives in the repo)")
        return 2
    target = args.target or "IpDrv/UdpGamespyQuery.PreBeginPlay"
    work = args.work or os.path.join(os.path.expanduser("~"), "sg1", "work", "operand")
    os.makedirs(work, exist_ok=True)
    return rows_for(args.tree, args.dump, work, target, args.out)


if __name__ == "__main__":
    sys.exit(main())
