#!/usr/bin/env python3
"""Where the engine marks an object for the checkpoint: every call of UObject's slot 0x6c.

The method (0x00062520) sets ObjectFlags 0x8000 when the class word has 0x4000000. It takes a property and a force argument. Without
force it does nothing while a map loads, and the property must be `persistent` (PropertyFlags 0x80000). The script function
MarkForSaveGame calls it with no property and force 1. UT2004 3236 does not have the slot.

A call counts when it goes through +0x6c of an object's table with two arguments. "forced" passes 1 as the second argument;
"persistent" tests PropertyFlags 0x80000 on the way to the call.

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


def generate(args):
    functions = lv.function_names(args.functions)
    side = _module("stock_field_diff", "stock-field-diff.py").image_side(args.xbe, args.system, functions)
    rows = [{"address": "0x%08x" % va, "name": functions[va][0], "site": "0x%08x" % (va + at), "kind": kind}
            for va, body in sorted(side.bodies.items()) if va in functions for at, kind in sites(body)]
    lv.write_csv(os.path.join(args.out, NAME), FIELDS, rows)


def load(directory):
    return lv.read_csv(os.path.join(directory, NAME))


def report(rows):
    engine = [r for r in rows if r["name"] != SCRIPT]
    out = ["%d calls in the engine mark an object, besides the script function's own." % len(engine), "", "| site | function | marks |", "|---|---|---|"]
    return "\n".join(out + ["| `%s` | `%s` | %s |" % (r["site"], r["name"], "always" if r["kind"] == "forced" else "for a `persistent` property")
                            for r in engine])


CASES = [([("push", "0x1"), ("push", "0x0"), ("call", "DWORD PTR [eax+0x6c]")], ["forced"]),
         ([("test", "DWORD PTR [ebx+0x3c],0x80000"), ("je", "0x9"), ("push", "0x0"), ("push", "ebx"), ("call", "DWORD PTR [edx+0x6c]")], ["persistent"]),
         ([("push", "0x1"), ("call", "DWORD PTR [edx+0x6c]")], []),
         ([("push", "0x1"), ("push", "0x0"), ("call", "DWORD PTR [edx+0x68]")], [])]


def check(args):
    bad = ["synthetic case %d" % i for i, (body, want) in enumerate(CASES) if [k for _a, k in sites([b + (0, 0) for b in body])] != want]
    rows, functions = load(args.out), lv.function_names(args.functions)
    bad += ["%s is stale" % r["address"] for r in rows if functions.get(int(r["address"], 16), ("",))[0] != r["name"]]
    if functions.get(METHOD[0], ("",))[0] != METHOD[1]:
        bad.append("the method lost its name")
    if [r["kind"] for r in rows if r["name"] == SCRIPT] != ["forced"]:
        bad.append("the script function is not among the callers")
    print("FAIL save-marking: " + "; ".join(bad[:8]) if bad else "ok   save-marking: %d calls; %d synthetic cases pass" % (len(rows), len(CASES)))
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
