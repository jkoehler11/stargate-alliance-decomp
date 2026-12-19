#!/usr/bin/env python3
"""What a checkpoint holds: where the engine marks an object, and what a save-game archive leaves out.

The method (0x00062520) sets ObjectFlags 0x8000 when the class word has 0x4000000. It takes a property and a force argument. Without
force it does nothing while a map loads, and the property must be `persistent` (PropertyFlags 0x80000). The script function
MarkForSaveGame calls it with no property and force 1. UT2004 3236 does not have the slot.

A call counts when it goes through +0x6c of an object's table with two arguments. "forced" passes 1 as the second argument;
"persistent" tests PropertyFlags 0x80000 on the way to the call.

The writing side tests the archive's save-game field (+0x3c), and gives three more kinds:
"unmarked objects" also tests bit 0x8000 of ObjectFlags by its sign; "persistent only" also tests PropertyFlags 0x80000; "whole class"
returns without a call when the field is set.

    save-marking.py --xbe default.xbe --system DIR -o inventory --write-doc
    save-marking.py --check          the artifact, the map and synthetic calls (no dump)
    save-marking.py --check-doc
"""
import argparse
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "systems", "CHECKPOINTS.md")
MARK = ("<!-- generated:save-marking -->", "<!-- /generated:save-marking -->")
NAME, FIELDS = "save_marking.csv", ["address", "name", "site", "kind"]
METHOD, SCRIPT = (0x62520, "UObject_MarkForSaveGame"), "UObject_execMarkForSaveGame"
CALL = re.compile(r"^DWORD PTR \[e\w\w\+0x6c\]$")


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lv = _module("lineage_vtable_names", "lineage-vtable-names.py")


def sites(body):
    """(offset, kind) for each marking call of a body given as (op, operands, offset, base)."""
    out = []
    for k, (name, args, at, _base) in enumerate(body):
        if name != "call" or not CALL.match(args):
            continue
        pushed = []
        for n, a, _at, _b in reversed(body[max(0, k - 6):k]):
            if n == "call" or n[0] == "j":
                break
            if n == "push":
                pushed.append(a)
        if len(pushed) < 2:
            continue
        before = body[max(0, k - 9):k]
        if any(n == "test" and a.endswith("+0x3c],0x80000") for n, a, _at, _b in before):
            out.append((at, "persistent"))
        elif pushed[1] == "0x1":
            out.append((at, "forced"))
    return out


ARCHIVE = re.compile(r"^(e\w\w),DWORD PTR \[(e\w\w)\+0x3c\]$")


def filters(body):
    """(offset, kind) for each place where a save-game archive leaves something out."""
    out, where = [], {t[2]: i for i, t in enumerate(body)}
    for k, (name, args, at, _base) in enumerate(body):
        m = ARCHIVE.match(args) if name == "mov" else None
        if not m or k + 2 >= len(body) or body[k + 1][0] not in ("test", "cmp"):
            continue
        near = body[k + 1:k + 12]
        if body[k + 1][1].split(",")[0] != m.group(1):
            continue
        jump = next(((n, a, t, b) for n, a, t, b in body[k + 2:k + 5] if n[0] == "j"), None)
        if jump is None:
            continue
        if jump[0] == "je" and any(n == "test" and a == "ah,ah" for n, a, _t, _b in near):
            out.append((at, "unmarked objects"))
        elif jump[0] == "je" and any(n == "test" and a.endswith("+0x3c],0x80000") for n, a, _t, _b in near):
            out.append((at, "persistent only"))
        elif jump[0] == "jne" and k < 14 and not any(n == "call" for n, _a, _t, _b in body[:k]):
            # the object is the argument, and the way out has no call
            argument = any(n == "mov" and re.match(r"^%s,DWORD PTR \[esp\+0x[0-9a-f]+\]$" % m.group(2), a) for n, a, _t, _b in body[:k])
            i = where.get(int(jump[1], 16) - jump[3]) if jump[1].startswith("0x") else None
            while i is not None and i < len(body) and body[i][0] != "ret":
                i = None if body[i][0] == "call" or body[i][0][0] == "j" else i + 1
            if argument and i is not None and i < len(body):
                out.append((at, "whole class"))
    return out


def generate(args):
    functions = lv.function_names(args.functions)
    side = _module("stock_field_diff", "stock-field-diff.py").image_side(args.xbe, args.system, functions)
    rows = [{"address": "0x%08x" % va, "name": functions[va][0], "site": "0x%08x" % (va + at), "kind": kind}
            for va, body in sorted(side.bodies.items()) if va in functions for at, kind in sites(body) + filters(body)
            if kind != "whole class" or re.search(r"_(Serialize|vt11)$", functions[va][0])]
    lv.write_csv(os.path.join(args.out, NAME), FIELDS, rows)


def load(directory):
    return lv.read_csv(os.path.join(directory, NAME))


def report(rows):
    engine = [r for r in rows if r["name"] != SCRIPT and r["kind"] in ("forced", "persistent")]
    left = [r for r in rows if r["kind"] not in ("forced", "persistent")]
    out = ["%d calls in the engine mark an object, besides the script function's own." % len(engine), "", "| site | function | marks |", "|---|---|---|"]
    return "\n".join(out + ["| `%s` | `%s` | %s |" % (r["site"], r["name"], "always" if r["kind"] == "forced" else "for a `persistent` property")
                            for r in engine] +
                     ["", "| site | function | a save-game archive leaves out |", "|---|---|---|"] +
                     ["| `%s` | `%s` | %s |" % (r["site"], r["name"], {"unmarked objects": "an object without the mark",
                      "persistent only": "a property that is not `persistent`", "whole class": "everything"}[r["kind"]]) for r in left])


CASES = [([("push", "0x1"), ("push", "0x0"), ("call", "DWORD PTR [eax+0x6c]")], ["forced"]),
         ([("test", "DWORD PTR [ebx+0x3c],0x80000"), ("je", "0x9"), ("push", "0x0"), ("push", "ebx"), ("call", "DWORD PTR [edx+0x6c]")], ["persistent"]),
         ([("push", "0x1"), ("call", "DWORD PTR [edx+0x6c]")], []),
         ([("push", "0x1"), ("push", "0x0"), ("call", "DWORD PTR [edx+0x68]")], [])]

ADDRESSED = [  # (name, operands, offset): the archive test of a mesh; the same with a call on the way out
    ([("mov", "eax,DWORD PTR [esp+0x4]"), ("mov", "ecx,DWORD PTR [eax+0x3c]"), ("test", "ecx,ecx"), ("jne", "0x5"), ("call", "0x90"), ("ret", "0x4")], ["whole class"]),
    ([("mov", "eax,DWORD PTR [esp+0x4]"), ("mov", "ecx,DWORD PTR [eax+0x3c]"), ("test", "ecx,ecx"), ("jne", "0x4"), ("call", "0x90"), ("ret", "0x4")], []),
    ([("mov", "eax,DWORD PTR [edi+0x3c]"), ("test", "eax,eax"), ("je", "0x9"), ("mov", "eax,DWORD PTR [esi+0x1c]"), ("test", "ah,ah"), ("jns", "0x9")],
     ["unmarked objects"])]


def check(args):
    bad = ["synthetic case %d" % i for i, (body, want) in enumerate(CASES) if [k for _a, k in sites([b + (0, 0) for b in body])] != want]
    bad += ["synthetic filter %d" % i for i, (body, want) in enumerate(ADDRESSED)
            if [k for _a, k in filters([b + (j, 0) for j, b in enumerate(body)])] != want]
    rows, functions = load(args.out), lv.function_names(args.functions)
    bad += ["%s is stale" % r["address"] for r in rows if functions.get(int(r["address"], 16), ("",))[0] != r["name"]]
    # the shipped checkpoints, against the rule that only persistent properties are written
    written = [r for r in lv.read_csv(os.path.join(ROOT, "inventory", "checkpoint_schema_coverage.csv")) if int(r["instances"] or 0)]
    if not written or not all(any(int(x, 16) & 0x80000 for x in re.findall(r"0x[0-9a-fA-F]+", r["flags"])) for r in written):
        bad.append("a shipped checkpoint holds a property that is not persistent")
    if functions.get(METHOD[0], ("",))[0] != METHOD[1]:
        bad.append("the method lost its name")
    if [r["kind"] for r in rows if r["name"] == SCRIPT] != ["forced"]:
        bad.append("the script function is not among the callers")
    if not {"unmarked objects", "persistent only", "whole class"} <= {r["kind"] for r in rows}:
        bad.append("a part of the writing side is missing")
    print("FAIL save-marking: " + "; ".join(bad[:8]) if bad else "ok   save-marking: %d places; %d synthetic cases pass" % (len(rows), len(CASES) + len(ADDRESSED)))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--system")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, None, MARK) == report(load(args.out))
        print("ok   save-marking: the page matches the artifact" if ok else "FAIL save-marking: the page is stale")
        return not ok
    if not (args.xbe and args.system):
        ap.error("--xbe and --system are required to generate")
    generate(args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(load(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
