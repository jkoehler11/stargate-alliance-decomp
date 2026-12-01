#!/usr/bin/env python3
"""The front of an export's payload: five compact values, the name, and the run that follows it.

A `Function` payload begins with six archive-compact values ending on the export's own name
(`tools/uscript-dis.py` `locate`, UNKNOWNS U13), then a 16-byte run, then the script, the epilogue and the
`FunctionFlags` dword. This tool decodes that front for every export the packages spell and resolves each value
against the tables, which is what a writer needs before it can *invent* a record: `tools/uscript-package.py
--add` writes one, and every field it writes is a rule measured here rather than a constant it copied.

    python3 tools/uscript-front.py "$SG1_DUMP/System" -o inventory     # writes inventory/export_front.csv
    python3 tools/uscript-front.py --check                             # no dump: the artifact's own premises

What it measures, per export (`kind` is `Class`, `Function`, `State` or `Struct`):

* **the width** -- five values and the name for a class, five and the name for a function and a state, so a
  class's front is `[Super][0][ScriptText][Children][FriendlyName]` and a function's is
  `[0][Super][Next][0][Children][FriendlyName]`. `v0`/`v3` are zero on every function, which is what makes the
  record five values and not six fields.
* **`Super`** -- resolved the way the linker writes it: `0`, an import (a native's declaration in another
  package), or an **export** that is the same-named function of an ancestor class. The join is by name over the
  class chain, and the count of each is the answer to "what would a new declaration write here".
* **`Next`** -- the sibling link: a member of the **same outer** (a function, state, const or property export),
  and the order is measured: every link to another function of the same outer goes to a **lower text position**,
  i.e. the chain is the class's members in reverse declaration order. `--add` sets the link by that rule.
* **`Children`** -- the head of the function's own parameter list (a child export of the function), zero for a
  function with no parameters.
* **the run** -- four `u32`s after the name: `0`, the declaration's `Line`, its `TextPos` and the script's
  in-memory size. A *class* carries `0, -1, -1, 0`: no body, so no position and no size.

A row that does not settle is written with its `why` rather than dropped, so the artifact is a census: `short`
(a payload too small to hold a front), `unaligned` (no value matched the export's own name), `scriptless`
(native, nothing after the front). Counts only, no payload bytes: the table is names and integers.
"""

import argparse
import collections
import csv
import importlib.util
import os
import struct
import sys

ROOT = os.environ.get("SG1_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package  # noqa: E402

CSV_PATH = os.path.join(ROOT, "inventory", "export_front.csv")
COLUMNS = ["package", "kind", "class", "state", "name", "index", "why", "nfront", "v0", "v1", "v2", "v3", "v4",
           "friendly", "super", "next", "children", "line", "textpos", "size", "payload", "body", "wide",
           "size_rule", "textpos_order"]
KINDS = ("Class", "Function", "State", "Struct")


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_index(data, off):
    """The archive's compact index (sign in bit 7, continuation in bit 6, 6 bits then 7 per byte)."""
    b = data[off]
    sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = data[off]
        off += 1
        cont = b & 0x80
        val |= (b & 0x7F) << shift
        shift += 7
    return (-val if sign else val), off


def front_at(payload, export):
    """`(values, name_end, why)`: the compact values up to and including the export's own name.

    A class's front is five values and a function's is five before the name; the first value equal to the
    export's own name index ends it, and `why` is `unaligned` when eight values pass without a match.
    """
    vals, off = [], 0
    try:
        for _ in range(8):
            v, off = read_index(payload, off)
            vals.append(v)
            if v == export["name"]:
                return vals, off, ""
    except IndexError:
        return vals, off, "short"
    return vals, off, "unaligned"


def runs(payload, name_end):
    if len(payload) < name_end + 16:
        return None
    return [struct.unpack_from("<I", payload, name_end + 4 * k)[0] for k in range(4)]


def census(dump):
    sd = _module("uscript_dis", "uscript-dis.py")
    pwd = _module("pkgwrite", "pkg-write.py")
    table = sd.Table()
    rows, tally = [], collections.Counter()
    for fn in sorted(os.listdir(dump)):
        if not fn.endswith(".u"):
            continue
        pkg = Package(os.path.join(dump, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        kinds = {e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports}
        names = {e["index"] + 1: pkg.name(e["name"]) for e in pkg.exports}
        text_index = {}
        for e in pkg.exports:
            if kinds[e["index"] + 1] == "TextBuffer" and pkg.name(e["name"]) == "ScriptText":
                text_index[e["outer"]] = e["index"] + 1
        pos = {}
        for e in pkg.exports:
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            vals, name_end, why = front_at(pay, e)
            if not why and len(vals) == 6:
                r = runs(pay, name_end)
                if r:
                    pos[e["index"] + 1] = r[2]
        for e in pkg.exports:
            kind = kinds[e["index"] + 1]
            if kind not in KINDS:
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            vals, name_end, why = front_at(pay, e)
            row = {c: "" for c in COLUMNS}
            cls = sd.owner_class(pkg.exports, kinds, names, e["outer"]) if e["outer"] > 0 else ""
            outer = pkg.exports[e["outer"] - 1] if 0 < e["outer"] <= len(pkg.exports) else None
            state = pkg.name(outer["name"]) if outer is not None and pkg.class_name_of(outer) == "State" else ""
            row.update({"package": fn, "kind": kind, "class": cls, "state": state,
                        "name": pkg.name(e["name"]), "index": e["index"] + 1, "payload": len(pay)})
            if why:
                row["why"] = why
                row["nfront"] = len(vals)
                tally["%s %s" % (kind, why)] += 1
                rows.append(row)
                continue
            if len(vals) < 5:
                row["why"] = "front of %d" % len(vals)
                tally["%s front of %d" % (kind, len(vals))] += 1
                rows.append(row)
                continue
            five = vals[:-1]
            row["nfront"] = len(five) + 1
            if len(five) < 4:
                row["why"] = "front of %d" % len(five)
                tally["%s front of %d" % (kind, len(five))] += 1
                rows.append(row)
                continue
            vals = (five + [0, 0, 0, 0])[:5]
            row.update(v0=vals[0], v1=vals[1], v2=vals[2], v3=vals[3], v4=vals[4])
            r = runs(pay, name_end)
            if r:
                row.update(line=r[1], textpos=r[2], size=r[3])
            # Super: 0, an import, or the same-named function of an ancestor class. A class writes it first
            # (`[Super][0][ScriptText][Children]`), a function second (`[0][Super][Next][0][Children]`).
            sup = vals[0] if kind == "Class" else vals[1]
            if sup == 0:
                row["super"] = "none"
            elif sup < 0:
                imp = -sup - 1
                row["super"] = "import:%s" % (pkg.name(pkg.imports[imp]["name"]).lower()
                                              if imp < len(pkg.imports) else "?")
            else:
                tgt = pkg.exports[sup - 1] if sup - 1 < len(pkg.exports) else None
                if tgt is not None and kinds.get(sup) == "Function" and pkg.name(tgt["name"]).lower() == \
                        pkg.name(e["name"]).lower():
                    row["super"] = "function:%s" % pkg.name(e["name"]).lower()
                else:
                    row["super"] = "export:%s" % (kinds.get(sup) or "?")
            # Next: a member of the same outer, and (for a function) in descending text position
            nxt = vals[3] if kind == "Class" else vals[2]
            if kind == "Class":
                tgt = pkg.exports[nxt - 1] if 0 < nxt <= len(pkg.exports) else None
                row["next"] = "none" if nxt == 0 else (
                    "member:%s" % (kinds.get(nxt) or "?") if tgt is not None and tgt["outer"] == e["index"] + 1
                    else "export:%s" % (kinds.get(nxt) or "?"))
            elif kind != "Function":
                row["next"] = "" if nxt == 0 else ("export:%s" % (kinds.get(nxt) or "?"))
            elif nxt == 0:
                row["next"] = "none"
            else:
                tgt = pkg.exports[nxt - 1] if 0 < nxt <= len(pkg.exports) else None
                same = tgt is not None and tgt["outer"] == e["outer"]
                row["next"] = "export:%s" % (kinds.get(nxt) or "?")
                if same:
                    row["next"] = "member:%s" % (kinds.get(nxt) or "?")
                    if kinds.get(nxt) == "Function" and e["index"] + 1 in pos and nxt in pos:
                        row["textpos_order"] = "lower" if pos[nxt] < pos[e["index"] + 1] else "higher"
            # Children: a child export of this one (a parameter, a subobject)
            row["children"] = sum(1 for x in pkg.exports if x["outer"] == e["index"] + 1 and x is not e)
            if kind == "Class" and text_index.get(e["index"] + 1):
                row["friendly"] = "text@%d" % (3 if five[2] == text_index[e["index"] + 1] else 0)
            if kind == "Function":
                status, body, _s, end, ne, _f = sd.locate(e, pkg.data)
                if status == "ok":
                    row["body"] = len(body)
                    try:
                        wide = len(body) + sum(4 - (b - a) for a, b, k in sd.operand_spans(body, table)
                                               if k == "index")
                        row["wide"] = wide
                        row["size_rule"] = "exact" if wide == (r[3] if r else None) else "differs"
                    except (sd.Refused, IndexError):
                        row["size_rule"] = "no-walk"
            rows.append(row)
            tally["%s ok" % kind] += 1
    return rows, tally


def summary(rows):
    """The premises `--add` relies on, each a count rather than an adjective."""
    out = collections.Counter()
    fn = [r for r in rows if r["kind"] == "Function" and not r["why"]]
    cl = [r for r in rows if r["kind"] == "Class" and not r["why"] and str(r["nfront"]) == "5"]
    out["functions"] = len(fn)
    out["classes"] = len(cl)
    out["v0_zero"] = sum(1 for r in fn if str(r["v0"]) == "0")
    out["v3_zero"] = sum(1 for r in fn if str(r["v3"]) == "0")
    out["super_none"] = sum(1 for r in fn if r["super"] == "none")
    out["super_import"] = sum(1 for r in fn if str(r["super"]).startswith("import"))
    out["super_function"] = sum(1 for r in fn if str(r["super"]).startswith("function"))
    out["next_none"] = sum(1 for r in fn if r["next"] == "none")
    out["next_member"] = sum(1 for r in fn if str(r["next"]).startswith("member"))
    out["next_lower"] = sum(1 for r in fn if r["textpos_order"] == "lower")
    out["next_higher"] = sum(1 for r in fn if r["textpos_order"] == "higher")
    out["class_scripttext_at3"] = sum(1 for r in cl if r["friendly"] == "text@3")
    out["class_head_is_child"] = sum(1 for r in cl if str(r["next"]).startswith("member"))
    out["class_head_zero"] = sum(1 for r in cl if str(r["v3"]) == "0")
    out["class_head_member"] = sum(1 for r in cl if str(r["v3"]) != "0")
    out["class_v1_zero"] = sum(1 for r in cl if str(r["v1"]) == "0")
    out["class_super_import"] = sum(1 for r in cl if str(r["super"]).startswith("import"))
    out["class_super_export"] = sum(1 for r in cl if str(r["super"]).startswith("export"))
    out["class_run_m1"] = sum(1 for r in cl if str(r["line"]) == "4294967295"
                              and str(r["textpos"]) == "4294967295" and str(r["size"]) == "0")
    out["fn_run_size0"] = sum(1 for r in fn if str(r["line"]) == "0")
    out["size_exact"] = sum(1 for r in fn if r["size_rule"] == "exact")
    out["size_differs"] = sum(1 for r in fn if r["size_rule"] == "differs")
    return out


def check(_args):
    if not os.path.exists(CSV_PATH):
        print("FAIL uscript-front: %s is missing" % CSV_PATH)
        return 1
    with open(CSV_PATH, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    s = summary(rows)
    bad = 0
    for key in ("v0_zero", "v3_zero"):
        if s[key] != s["functions"]:
            print("FAIL uscript-front: %s is %d of %d functions" % (key, s[key], s["functions"]))
            bad += 1
    if s["next_higher"]:
        print("FAIL uscript-front: %d Next link(s) go to a higher text position" % s["next_higher"])
        bad += 1
    if s["class_scripttext_at3"] != s["classes"]:
        print("FAIL uscript-front: the ScriptText reference is the third class value on %d of %d classes"
              % (s["class_scripttext_at3"], s["classes"]))
        bad += 1
    if not bad:
        print("ok   uscript-front: %d function fronts (v0/v3 zero, Next descending) and %d class fronts "
              "([Super][0][ScriptText][Children])" % (s["functions"], s["classes"]))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("system", nargs="?", help="the dump's System directory")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--check", action="store_true", help="no dump: check inventory/export_front.csv's premises")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not args.system:
        print("FAIL uscript-front: a System directory is required (or --check)")
        return 2
    rows, tally = census(args.system)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "export_front.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    s = summary(rows)
    print("wrote %s (%d rows)" % (path, len(rows)))
    print("  " + ", ".join("%s %d" % (k, s[k]) for k in sorted(s)))
    print("  " + ", ".join("%s %d" % (k, v) for k, v in sorted(tally.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
