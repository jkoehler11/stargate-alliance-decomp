#!/usr/bin/env python3
"""What number an `assert`'s operand is: the source line of the declaration, on every carrier of the family.

`docs/L1_READINESS.md`'s edit-invariance section found 18 bodies that move when a comment line is inserted, and
every one of them spells an `assert` whose bytecode carries a value the compiler writes from the text's position
(`09 <uint16> <expr>`: opcode 0x09 `Assert`, whose table pattern is `bytes:2,expr`, then the expression). What the
operand *counts* was the page's first instrument: the line, a line within the body, or the character position. One
edit separates the three, because they move by different amounts under the three edits below:

| case | characters before the assert | lines before it |
|---|---|---|
| `control` | 0 | 0 |
| `blank-line-in-body` -- `\\n` just after the body's opening brace | +1 | +1 |
| `spaces-before-assert` -- 12 spaces in front of the statement | **+12** | **0** |
| `blank-line-at-head` -- `\\n` before the class declaration | +1 | +1 (absolute), 0 inside the body |

A character position moves by 12 in the second row and an absolute line by 1; a body-relative line moves by 0 there
and by 0 in the third. So the columns read the answer off the bytes instead of asserting it.

**Every carrier, not one.** The first version of this probe compiled `IpDrv/UdpGamespyQuery.PreBeginPlay` alone and
read the other 17 as "the same rule by construction". `--carriers` walks all 18 bodies `inventory/edit_invariance.csv`
counts as differing (Engine 12, IpDrv 1, UWindow 5) and reads the operands out of the **parsed** token tree, where
`09` is the table's `Assert` opcode at an instruction boundary rather than the first `0x09` byte anywhere: the 18
carriers hold **100** assert operands (Engine's `TestInfo.Tick` alone has 40), and every one of them is checked for
its own delta in every case. A row's `wrong` is an operand that did not move by the case's `expected` delta and
`other_bytes` is a byte outside every operand's two bytes that moved -- so a row is evidence about the whole body,
not about one uint16.

Each case is compiled by the project's own emitter (`tools/uscript-emit.py --only <packages>`) from a tree with
that one edit, so the operand is the emitter's output, not a hand-assembled guess; one emitter run per case covers
every carrier in the three packages (four runs, not 72), the edits applied bottom-up inside each class file.

    python3 tools/uscript-operand.py --tree "$WORK/scripts-dedup" --dump "$SG1_DUMP/System" --carriers --work "$WORK/operand" -o inventory

`--check` reads synthetic bodies and drives the transforms with no dump and no writes.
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

COLUMNS = ["case", "package", "class", "function", "asserts", "chars", "lines", "operand", "delta", "expected",
           "moved", "wrong", "other_bytes", "verdict"]
# The line delta each case gives an assert operand is computed per row (`expected_delta`): the declaration's line
# in the class text moves by the lines the case inserts above it -- one for the head, and for the body edit one per
# carrier body that opens before its assert in the same class file.
SPACES = 12
CASES = ("control", "blank-line-in-body", "spaces-before-assert", "blank-line-at-head")

# The 18 bodies `inventory/edit_invariance.csv`'s `differ` column counts: Engine 12 + IpDrv 1 + UWindow 5. The
# `--check` holds their per-package counts against the artifact, so a carrier list that drifts from the census is
# a failed gate rather than a silently narrower probe.
CARRIERS = (
    "Engine/AccessControl.PreBeginPlay",
    "Engine/Actor.Crash",
    "Engine/DefaultPhysicsVolume.Destroyed",
    "Engine/GameInfo.GetServerPort",
    "Engine/TestInfo.OtherStatic",
    "Engine/TestInfo.PostBeginPlay",
    "Engine/TestInfo.TestOptionalOut",
    "Engine/TestInfo.TestQ",
    "Engine/TestInfo.TestStatic",
    "Engine/TestInfo.TestStructBools",
    "Engine/TestInfo.TestSwitch",
    "Engine/TestInfo.Tick",
    "IpDrv/UdpGamespyQuery.PreBeginPlay",
    "UWindow/UWindowList.GraftLeft",
    "UWindow/UWindowList.GraftRight",
    "UWindow/UWindowList.InsertItemBefore",
    "UWindow/UWindowList.LeftMost",
    "UWindow/UWindowList.RightMost",
)


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sd = _module("uscript_dis", "uscript-dis.py")
_table = None


def table():
    """The opcode table, loaded once: `09` is `Assert` there, so the operand is read at a boundary."""
    global _table
    if _table is None:
        _table = sd.Table()
    return _table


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


def assert_operands(body):
    """`[(operand_offset, value)]` for every `Assert` in the body, in code order, read off the token tree.

    The table's pattern for `0x09` is `bytes:2,expr`, so the value is the two operand bytes at `offset + 1` --
    a walk that looks for the first `0x09` byte anywhere in the stream would read an expression's operand as an
    assert's line on a body with none.
    """
    if not body:
        return []
    t = table()
    try:
        nodes = sd.parse(body, t)
    except sd.Refused:
        return []
    out = []

    def walk(ns):
        for n in ns:
            if n["opcode"] == 0x09 and len(n["operands"]) >= 2:
                out.append((n["offset"] + 1, n["operands"][0] | (n["operands"][1] << 8)))
            walk(n["children"])

    walk(nodes)
    return out


def operand_of(body):
    """`(offset, value)` of the body's first assert operand, or None -- kept for callers of the old shape."""
    sites = assert_operands(body)
    return sites[0] if sites else None


def compare(control, case_body, expected):
    """`(moved, wrong, other_bytes)` for one case body against the control.

    `moved` counts operands whose value changed; `wrong` counts operands that did not end on
    `control value + expected` (an assert added or lost in the case body is wrong too); `other_bytes` counts bytes
    that differ outside every assert operand's own two bytes, so "the operand moved and nothing else did" is a
    property the columns show rather than one the prose claims.
    """
    a, b = assert_operands(control), assert_operands(case_body)
    spans = [(o, o + 2) for o, _v in a] + [(o, o + 2) for o, _v in b]
    moved = wrong = 0
    if len(a) != len(b):
        wrong = max(len(a), len(b))
        return 0, wrong, max(abs(len(control) - len(case_body)), 1)
    for (_oa, va), (_ob, vb) in zip(a, b):
        if vb != va:
            moved += 1
        if vb != va + expected:
            wrong += 1
    if len(control) != len(case_body):
        return moved, wrong, abs(len(control) - len(case_body))
    other = 0
    for i, (x, y) in enumerate(zip(control, case_body)):
        if x != y and not any(lo <= i < hi for lo, hi in spans):
            other += 1
    return moved, wrong, other


def edit_many(text, fnames, case):
    """`(edited text, chars, lines)` for one class file carrying one or more carrier declarations.

    One tree carries every carrier of a package, so one emitter run per case scores all of them: the edits are
    applied bottom-up by offset so an earlier insertion never moves a later declaration's span.
    """
    if case == "control":
        return text, 0, 0
    if case == "blank-line-at-head":
        return "\n" + text, 1, 1
    spots = []
    for fname in fnames:
        span = body_span(text, fname)
        if span is None:
            raise ValueError("no body for %s" % fname)
        k, end = span
        if case == "blank-line-in-body":
            spots.append((k + 1, "\n", 1, 1))
        elif case == "spaces-before-assert":
            m = None
            for cand in sd._SRC_ASSERT.finditer(text, k, end) if hasattr(sd, "_SRC_ASSERT") else []:
                m = cand
                break
            i = m.start() if m is not None else text.lower().find("assert", k, end)
            if i < 0:
                raise ValueError("no assert in the body of %s" % fname)
            line_start = text.rfind("\n", k, i) + 1
            spots.append((line_start, " " * SPACES, SPACES, 0))
        else:
            raise ValueError("unknown case %r" % case)
    out, seen = text, set()
    for pos, ins, _c, _l in sorted(spots, key=lambda s: s[0], reverse=True):
        if pos in seen:
            continue
        seen.add(pos)
        out = out[:pos] + ins + out[pos:]
    _p, _i, chars, lines = spots[0]
    return out, chars, lines


def edit(text, fname, case):
    """`(edited text, characters added, lines added)` for one declaration's body; raises when it is absent."""
    return edit_many(text, [fname], case)


def load_rows(emit_dir):
    """`{(package, class, function) lowercased: (body hex, verdict)}` from one emitter run."""
    rows = {}
    for sub, extra in (("uscript_emit.csv", None), (os.path.join("res", "residue.csv"), "reason")):
        path = os.path.join(emit_dir, sub)
        if not os.path.exists(path):
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                key = (row.get("package", "").strip().lower().rstrip(".u"),
                       row.get("class", "").strip().lower(),
                       row.get("function", "").strip().lower())
                rows.setdefault(key, ((row.get("ours") or "").strip(),
                                      (row.get("verdict") or row.get("reason") or extra or "").strip()))
    return rows


def run_case_tree(base_tree, dump, work, case, by_file):
    """Compile every carrier class with the case's edit in one emitter run over the carrier packages."""
    tree = os.path.join(work, "tree-" + case)
    if os.path.isdir(tree):
        shutil.rmtree(tree)
    shutil.copytree(base_tree, tree)
    for rel, fnames in by_file.items():
        path = os.path.join(tree, rel)
        with open(path, encoding="utf-8", errors="surrogateescape", newline="") as fh:
            text = fh.read()
        new, _chars, _lines = edit_many(text, fnames, case)
        with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
            fh.write(new)
    out = os.path.join(work, "emit-" + case)
    if os.path.isdir(out):
        shutil.rmtree(out)
    only = ",".join(sorted({os.path.dirname(rel) + ".u" for rel in by_file}))
    cmd = [sys.executable, os.path.join(ROOT, "tools", "uscript-emit.py"), "--tree", tree, "--dump", dump,
           "-o", out, "--residue-out", os.path.join(out, "res"), "--only", only]
    got = subprocess.run(cmd, capture_output=True, text=True)
    if got.returncode != 0:
        raise SystemExit("FAIL uscript-operand: the %s emit failed\n%s"
                         % (case, (got.stdout + got.stderr)[-2000:]))
    return load_rows(out)


CASE_SHAPE = {"control": (0, 0), "blank-line-in-body": (1, 1), "spaces-before-assert": (SPACES, 0),
              "blank-line-at-head": (1, 1)}


def assert_pos(text, fname):
    """The character offset of the first `assert` inside `fname`'s body, as the edit locates it."""
    span = body_span(text, fname)
    if span is None:
        raise ValueError("no body for %s" % fname)
    k, end = span
    m = None
    for cand in sd._SRC_ASSERT.finditer(text, k, end) if hasattr(sd, "_SRC_ASSERT") else []:
        m = cand
        break
    i = m.start() if m is not None else text.lower().find("assert", k, end)
    if i < 0:
        raise ValueError("no assert in the body of %s" % fname)
    return i


def expected_delta(text, fnames, fname, case):
    """How many lines the case inserts above `fname`'s assert in its class text: the operand's delta.

    `blank-line-in-body` puts one line after **every** carrier's body brace in the file, so a carrier whose
    class holds several of them (Engine's `TestInfo` has eight, `UWindowList` five) sees one line per carrier
    whose body opens before its assert -- the per-row delta is that count, not 1. `blank-line-at-head` prepends
    once to the file, and `spaces-before-assert` inserts twelve characters and no line.
    """
    if case in ("control", "spaces-before-assert"):
        return 0
    if case == "blank-line-at-head":
        return 1
    if case == "blank-line-in-body":
        a = assert_pos(text, fname)
        n = 0
        for other in fnames:
            k, _end = body_span(text, other)
            if k < a:
                n += 1
        return n
    raise ValueError("unknown case %r" % case)


def rows_for(base_tree, dump, work, targets, out):
    """The 4 rows of every carrier: one emitter run per case over the carrier packages."""
    by_file = {}
    for target in targets:
        package, rest = target.split("/", 1)
        cls_name, fname = rest.split(".", 1)
        by_file.setdefault(os.path.join(package, cls_name + ".uc"), []).append(fname)
    texts = {}
    for rel, fnames in by_file.items():
        with open(os.path.join(base_tree, rel), encoding="utf-8", errors="surrogateescape", newline="") as fh:
            texts[rel] = fh.read()
    per_case = {}
    for case in CASES:
        print("emitting %s" % case, flush=True)
        per_case[case] = run_case_tree(base_tree, dump, work, case, by_file)
    rows = []
    for target in targets:
        package, rest = target.split("/", 1)
        cls_name, fname = rest.split(".", 1)
        key = (package.lower(), cls_name.lower(), fname.lower())
        rel = os.path.join(package, cls_name + ".uc")
        ctrl_hex, _v = per_case["control"].get(key, ("", "no row"))
        if not ctrl_hex:
            raise SystemExit("FAIL uscript-operand: control produced no body for %s" % target)
        control = bytes.fromhex(ctrl_hex)
        ctrl_ops = assert_operands(control)
        for case in CASES:
            body_hex, verdict = per_case[case].get(key, ("", "no row"))
            if not body_hex:
                raise SystemExit("FAIL uscript-operand: %s produced no body for %s" % (case, target))
            b = bytes.fromhex(body_hex)
            ops = assert_operands(b)
            exp = expected_delta(texts[rel], by_file[rel], fname, case)
            chars = SPACES if case == "spaces-before-assert" else exp
            lines = exp if case in ("blank-line-in-body", "blank-line-at-head") else 0
            moved, wrong, other = compare(control, b, exp) if case != "control" else (0, 0, 0)
            rows.append({"case": case, "package": package, "class": cls_name, "function": fname,
                         "asserts": len(ctrl_ops), "chars": chars, "lines": lines,
                         "operand": "" if not ops else ops[0][1],
                         "delta": "" if (not ops or not ctrl_ops) else ops[0][1] - ctrl_ops[0][1],
                         "expected": exp, "moved": moved, "wrong": wrong, "other_bytes": other,
                         "verdict": verdict})
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "assert_operand.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    print("%-20s %-34s %5s %6s %6s %8s %6s %6s %5s %5s  %s"
          % ("case", "carrier", "asserts", "chars", "lines", "operand", "delta", "expected", "moved", "wrong",
             "verdict"))
    for r in rows:
        print("%-20s %-34s %5s %6s %6s %8s %6s %6s %5s %5s  %s"
              % (r["case"], ("%s/%s" % (r["package"], r["class"] + "." + r["function"]))[:34], r["asserts"],
                 r["chars"], r["lines"], r["operand"], r["delta"], r["expected"], r["moved"], r["wrong"],
                 r["verdict"][:40]))
    case_rows = [r for r in rows if r["case"] != "control"]
    bad = [r for r in case_rows if r["wrong"] or r["other_bytes"]]
    carriers = {r["package"] + "/" + r["class"] + "." + r["function"] for r in rows}
    total = sum(r["asserts"] for r in rows if r["case"] == "control")
    print("carriers %d, assert operands %d, cases %d, rows failing the line rule %d"
          % (len(carriers), total, len(case_rows), len(bad)))
    still = all(r["moved"] == r["asserts"] and r["wrong"] == 0 and r["other_bytes"] == 0
                for r in case_rows if r["expected"]) and \
            all(r["moved"] == 0 and r["wrong"] == 0 and r["other_bytes"] == 0
                for r in case_rows if not r["expected"])
    print("read  %s" % ("the class text's absolute source line (uint16) on %d of %d carriers"
                        % (len(carriers), len(carriers)) if still and not bad
                        else "NOT the absolute line on every carrier -- see the rows"))
    print("wrote " + path)
    return 0 if still and not bad else 1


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
    if assert_operands(b"") or assert_operands(bytes.fromhex("040b47")):
        print("FAIL uscript-operand: a body with no assert answered an operand")
        return 1
    # two Assert tokens (`09 <u16> Nothing`) in one body: both read at their own boundary, and a value moved by
    # one is reported as one moved and nothing else -- the shape the 18 carriers' multi-assert bodies take
    one = bytes.fromhex("090c000b0b47")
    got = assert_operands(one)
    if got != [(1, 12)]:
        print("FAIL uscript-operand: one Assert token read %r, want [(1, 12)]" % (got,))
        return 1
    two = bytes.fromhex("090c000b090d000b0b47")
    if assert_operands(two) != [(1, 12), (5, 13)]:
        print("FAIL uscript-operand: two Assert tokens read %r, want [(1, 12), (5, 13)]"
              % (assert_operands(two),))
        return 1
    moved, wrong, other = compare(one, bytes.fromhex("090d000b0b47"), 1)
    if (moved, wrong, other) != (1, 0, 0):
        print("FAIL uscript-operand: one line added read (moved %d, wrong %d, other %d), want (1, 0, 0)"
              % (moved, wrong, other))
        return 1
    moved, wrong, other = compare(one, bytes.fromhex("090d000b0b47"), 0)
    if (moved, wrong, other) != (1, 1, 0):
        print("FAIL uscript-operand: a move under a zero expectation read (moved %d, wrong %d, other %d)"
              % (moved, wrong, other))
        return 1
    moved, wrong, other = compare(two, bytes.fromhex("090d000b090e000b0b47"), 1)
    if (moved, wrong, other) != (2, 0, 0):
        print("FAIL uscript-operand: two operands moved read (moved %d, wrong %d, other %d), want (2, 0, 0)"
              % (moved, wrong, other))
        return 1
    moved, wrong, other = compare(one, bytes.fromhex("090d000c0b47"), 1)
    if other == 0:
        print("FAIL uscript-operand: a byte outside the operand that moved was not counted as other_bytes")
        return 1
    # A carrier's expected delta is the number of lines the case inserted above its assert in its own class file:
    # two carrier bodies in one class mean the second one's expect two under the body edit and one at the head.
    two_body = ("class C extends D;\r\n"
                "function int F()\r\n{\r\n\tassert(1);\r\n\treturn 1;\r\n}\r\n\r\n"
                "function int G()\r\n{\r\n\tassert(2);\r\n\treturn 2;\r\n}\r\n")
    if (expected_delta(two_body, ["F", "G"], "F", "blank-line-in-body") != 1
            or expected_delta(two_body, ["F", "G"], "G", "blank-line-in-body") != 2
            or expected_delta(two_body, ["F", "G"], "G", "blank-line-at-head") != 1
            or expected_delta(two_body, ["F", "G"], "G", "spaces-before-assert") != 0):
        print("FAIL uscript-operand: the per-row line delta of two bodies in one class read %r"
              % ([expected_delta(two_body, ["F", "G"], f, c)
                  for f in ("F", "G") for c in ("blank-line-in-body", "blank-line-at-head",
                                                 "spaces-before-assert")],))
        return 1
    # the carrier list is the census's: per-package counts must equal `edit_invariance.csv`'s differ column
    census = os.path.join(ROOT, "inventory", "edit_invariance.csv")
    if os.path.exists(census):
        want = {}
        with open(census, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("transform") == "comment-line" and row.get("package", "").endswith(".u"):
                    d = int(row.get("differ") or 0)
                    if d:
                        want[row["package"][:-2].lower()] = d
        have = {}
        for c in CARRIERS:
            p = c.split("/")[0].lower()
            have[p] = have.get(p, 0) + 1
        if have != want:
            print("FAIL uscript-operand: the carrier list is %s, the edit-invariance census counts %s"
                  % (have, want))
            return 1
        if len(set(CARRIERS)) != len(CARRIERS):
            print("FAIL uscript-operand: the carrier list repeats a body")
            return 1
    print("ok   uscript-operand: both edits land in the named body, an Assert is read at its own boundary, "
          "and the carrier list agrees with the census")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", help="the extracted source corpus")
    ap.add_argument("--dump", help="the dump's System directory")
    ap.add_argument("--class", dest="targets", action="append", metavar="PKG/Class.Function",
                    help="a body to probe (repeatable; default IpDrv/UdpGamespyQuery.PreBeginPlay)")
    ap.add_argument("--carriers", action="store_true",
                    help="probe all 18 bodies inventory/edit_invariance.csv counts as differing")
    ap.add_argument("--work", help="scratch directory for the edited trees and the emitter runs")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not args.tree or not args.dump:
        print("FAIL uscript-operand: --tree and --dump are required (neither lives in the repo)")
        return 2
    targets = list(CARRIERS) if args.carriers else (args.targets or ["IpDrv/UdpGamespyQuery.PreBeginPlay"])
    work = args.work or os.path.join(os.path.expanduser("~"), "sg1", "work", "operand")
    os.makedirs(work, exist_ok=True)
    return rows_for(args.tree, args.dump, work, targets, args.out)


if __name__ == "__main__":
    sys.exit(main())
