#!/usr/bin/env python3
"""Three more naming rules beside the class-table alignment (docs/LINEAGE_NAMES.md, PLAN 4.8).

**registration** -- every native's registration record pairs the string `int<Class>exec<Function>` with the body's
address (`inventory/native_targets.csv`). The image states the name, so nothing is inferred, and it also replaces a
`Native_<index>` label, which says only that a dispatch slot is filled.

**destructor** -- slot 3 of every class table is the compiler's deleting destructor, in one of two fixed shapes. The
scalar shape is 12 instructions: call the destructor, test the flag, free, return `this`. So the body in slot 3 of
class C is C's deleting destructor, and the body it calls is C's destructor. The image proves this rule by itself:
where the called body already has a name, it must be `dtor_C`.

**literal** -- a wide string that sits in exactly one body of the image and exactly one function of the UE2 Runtime
DLLs pairs the two. This reaches functions no class table holds. It is refused when a body's literals point at two
functions, when two bodies point at one function, when the function has no exported name, when the instruction
counts differ by more than --max-ratio (a literal that moved with an inlined callee), and when the map already uses
the name. Two controls use names this rule did not produce: the aligned virtual methods and the registered natives.

    lineage-body-names.py --xbe DUMP/default.xbe --runtime UE2RT/System --write-doc [--apply]
    lineage-body-names.py --check | --check-doc          # committed artifact, no dump

The artifact counts literals and never quotes one.
"""
import argparse
import collections
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import source_labels  # noqa: E402
_spec = importlib.util.spec_from_file_location("lineage_vtable_names", os.path.join(HERE, "lineage-vtable-names.py"))
lv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lv)

OUT = os.path.join(ROOT, "inventory", "lineage_function_names.csv")
DOC_MARK = ("<!-- generated:lineage-body-names -->", "<!-- /generated:lineage-body-names -->")
COLUMNS = ["rule", "address", "size", "name", "class", "runtime_symbol", "literals", "ratio", "control", "verdict"]
TARGETS = os.path.join(ROOT, "inventory", "native_targets.csv")
NAMED = lv.NAMED
METHOD = re.compile(r"^\?(\w+)@(\w+)@@[A-Z]")
GLOBAL = re.compile(r"^\?(\w+)@@Y")
CTOR = re.compile(r"^\?\?0(\w+)@@")


def registered_names(targets):
    """{body: `<Class>_exec<Function>`}; the record's own class column says where the class name ends."""
    out = collections.defaultdict(set)
    for r in targets:
        if not r["body"]:
            continue
        cpp, tail = r["name"][3:4] + r["class"], "exec" + r["function"]
        if r["name"] == "int" + cpp + tail:
            out[int(r["body"], 16)].add("%s_%s" % (cpp, tail))
    return out


def registration_rows(registered, names):
    rows = []
    for va, known in sorted(registered.items()):
        if va not in names:
            continue
        was, size = names[va]
        row = {"rule": "registration", "address": "0x%08x" % va, "size": size, "name": sorted(known)[0]}
        row["verdict"] = "refused: two records disagree" if len(known) > 1 else \
            NAMED if was.startswith(lv.PLACEHOLDERS) or was == row["name"] else "already named"
        rows.append(row)
    return rows


def plain(symbol):
    """`Class_method`, `function` or `ctor_Class` for a mangled name; '' for operators and templates."""
    for rx, fmt in ((METHOD, lambda m: "%s_%s" % (m.group(2), m.group(1))), (GLOBAL, lambda m: m.group(1)),
                    (CTOR, lambda m: "ctor_" + m.group(1)[m.group(1)[0] in "AU":])):
        m = rx.match(symbol)
        if m:
            return fmt(m)
    return ""


def scalar_callee(va, blob):
    """The destructor a scalar deleting destructor calls: `push esi; mov esi,ecx; call d; test byte [esp+8],1`."""
    if blob[:4] != b"\x56\x8b\xf1\xe8" or blob[8:13] != b"\xf6\x44\x24\x08\x01" or blob[-3:] != b"\xc2\x04\x00":
        return None
    return va + 8 + struct.unpack_from("<i", blob, 4)[0]


def destructor_rows(slot3, names, read, own=()):
    """`slot3`: {class: body}. One row per scalar body and one per destructor only this rule names.

    `own` holds the bodies an earlier run of this rule named: they are output, so they cannot be a control."""
    rows, owners = [], collections.defaultdict(list)
    for c, va in slot3.items():
        owners[va].append(c)
    for c, va in sorted(slot3.items(), key=lambda kv: kv[1]):
        name, size = names.get(va, ("", 0))
        callee = scalar_callee(va, read(va, size)) if size else None
        row = {"rule": "destructor", "address": "0x%08x" % va, "size": size, "name": "deleting_dtor_" + c, "class": c}
        if callee is None:
            row["verdict"] = "refused: not the scalar shape"
        elif len(owners[va]) > 1:
            row["verdict"] = "refused: two classes share the body"
        else:
            called = names.get(callee, ("", 0))[0]
            row["control"] = "" if callee in own or not called.startswith("dtor_") else \
                "agree" if called == "dtor_" + c else "disagree"
            row["verdict"] = "refused: calls another class's destructor" if row["control"] == "disagree" else \
                NAMED if name.startswith("FUN_") or name == row["name"] else "already named"
            if called.startswith("FUN_") or callee in own:
                rows.append({"rule": "destructor", "address": "0x%08x" % callee, "size": names[callee][1],
                             "name": "dtor_" + c, "class": c, "verdict": NAMED})
        rows.append(row)
    return rows


def literal_rows(left, right, icount, scount, names, aligned, registered, max_ratio):
    """`left`/`right`: {literal id: bodies / symbols}; `aligned`: {body: symbol}; `registered`: {body: names}."""
    votes = collections.defaultdict(collections.Counter)
    for text, bodies in left.items():
        if len(bodies) == 1 and len(right.get(text, ())) == 1:
            votes[next(iter(bodies))][next(iter(right[text]))] += 1
    claims = collections.Counter(s for v in votes.values() for s in v)
    used = {n: a for a, (n, _s) in names.items()}
    rows = []
    for va, vote in sorted(votes.items()):
        if va not in names:
            continue
        symbol, count = vote.most_common(1)[0]
        ratio = icount[va] / max(1, scount[symbol])
        was, size = names[va]
        row = {"rule": "literal", "address": "0x%08x" % va, "size": size, "name": plain(symbol),
               "runtime_symbol": symbol, "literals": count, "ratio": "%.2f" % ratio}
        exported = not symbol.startswith("sub_")
        if len(vote) > 1:
            row["verdict"] = "refused: literals point at two functions"
        elif claims[symbol] > 1:
            row["verdict"] = "refused: two bodies point at the function"
        elif not exported or not row["name"]:
            row["verdict"] = "refused: no exported name"
        elif not 1 / max_ratio <= ratio <= max_ratio:
            row["verdict"] = "refused: instruction counts differ"
        else:
            if va in aligned:
                row["control"] = "agree" if aligned[va] == symbol else "disagree"
            elif va in registered:
                row["control"] = "agree" if row["name"] in registered[va] else "disagree"
            if row.get("control") == "disagree":
                row["verdict"] = "refused: another rule disagrees"
            elif va in registered:
                row["verdict"] = "named by its registration"
            elif was != row["name"] and not was.startswith("FUN_"):
                row["verdict"] = "already named"
            elif used.get(row["name"], va) != va:
                row["verdict"] = "refused: name already used"
            else:
                row["verdict"] = NAMED
        rows.append(row)
    return rows


def settle(rows):
    """No two bodies may take one name, whatever rule gave it."""
    for key, reason in (("name", "refused: name claimed twice"), ("address", "refused: two names for one body")):
        seen = collections.Counter(r[key] for r in rows if r["verdict"] == NAMED)
        for r in rows:
            if r["verdict"] == NAMED and seen[r[key]] > 1:
                r["verdict"] = reason
    return rows


def generate(args):
    from xbe import Xbe  # noqa: PLC0415 - dump reader
    xbe = Xbe(args.xbe)
    names = lv.function_names(args.functions)
    table_va = {r["class"]: int(r["table_va"], 16) for r in lv.read_csv(lv.TABLE_NAMES)}
    slot3 = {c: struct.unpack("<I", xbe.read_va(va + 12, 4))[0] for c, va in table_va.items()}
    registered = registered_names(lv.read_csv(TARGETS))
    own = {int(r["address"], 16) for r in lv.read_csv(args.overrides)
           if r["name"].startswith("dtor_") and r["evidence"].startswith("inferred: slot 3")}
    rows = registration_rows(registered, names) + destructor_rows(slot3, names, xbe.read_va, own)

    ibody = lv.decode({va: xbe.read_va(va, size) for va, (_n, size) in names.items()})
    where, blobs = {}, {}
    for m in lv.MODULES:
        dll = lv.Runtime(os.path.join(args.runtime, m + ".dll"), m)
        for rva, size in dll.size.items():
            key = dll.symbol.get(rva, "sub_%s_%x" % (m, rva))
            where[key], blobs[key] = dll, dll.mem[rva:rva + size]
    sbody = lv.decode(blobs)

    def iread(_key, va):
        try:
            return xbe.read_va(va, 600) or b""
        except KeyError:
            return b""

    def sread(key, va):
        rva = va - where[key].base
        return where[key].mem[rva:rva + 600] if 0 < rva < len(where[key].mem) else b""

    aligned = {int(r["address"], 16): r["runtime_symbol"] for r in lv.read_csv(lv.OUT)
               if r["kind"] == "stock method" and float(r["posterior"]) >= 0.99 and r["runtime_symbol"][0] == "?"}
    rows += literal_rows(lv.literal_index(ibody, iread), lv.literal_index(sbody, sread),
                         {k: b.count for k, b in ibody.items()}, {k: b.count for k, b in sbody.items()},
                         names, aligned, registered, args.max_ratio)
    rows = settle(rows)
    lv.write_csv(args.out, COLUMNS, rows)
    for (rule, verdict), n in sorted(collections.Counter((r["rule"], r["verdict"]) for r in rows).items()):
        print("  %-11s %-44s %5d" % (rule, verdict, n))
    return rows


def evidence(r):
    if r["rule"] == "registration":
        return "registered: the native's registration record names this body (inventory/native_targets.csv)"
    if r["rule"] == "destructor":
        return "inferred: slot 3 of %s's class table is its deleting destructor%s" % (
            r["class"], ", and this is the body it calls" if r["name"].startswith("dtor_") else "")
    return "inferred: %s literal(s) unique on both sides are shared with stock %s" % (r["literals"], r["runtime_symbol"])


def report(rows):
    out = ["| rule | verdict | bodies |", "|---|---|---:|"]
    count = collections.Counter((r["rule"], r["verdict"]) for r in rows)
    out += ["| %s | %s | %d |" % (k + (n,)) for k, n in sorted(count.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1]))]
    ctl = collections.Counter((r["rule"], r["control"]) for r in rows if r["control"])
    out += ["", "| control | agree | disagree |", "|---|---:|---:|"]
    out += ["| %s | %d | %d |" % (k, ctl[k, "agree"], ctl[k, "disagree"]) for k in ("destructor", "literal")]
    return "\n".join(out)


def selftest():
    bad = []
    blob = b"\x56\x8b\xf1\xe8" + struct.pack("<i", 0x100 - 8) + b"\xf6\x44\x24\x08\x01" + b"\x90" * 8 + b"\xc2\x04\x00"
    names = {0: ("FUN_0", len(blob)), 0x100: ("dtor_A", 9), 0x40: ("FUN_40", len(blob)), 0x140: ("FUN_140", 9)}
    rows = destructor_rows({"A": 0, "B": 0x40}, names, lambda _va, _n: blob)
    if {r["name"]: r["verdict"] for r in rows} != {"deleting_dtor_A": NAMED, "deleting_dtor_B": NAMED, "dtor_B": NAMED}:
        bad.append("destructor rows are wrong")
    again = destructor_rows({"A": 0}, names, lambda _va, _n: blob, {0x100})
    if any(r.get("control") for r in again) or len(again) != 2:
        bad.append("a name this rule wrote was counted as its own control")
    if destructor_rows({"B": 0}, names, lambda _va, _n: blob)[0]["verdict"] == NAMED:
        bad.append("a body that calls another class's destructor was named")
    targets = [{"name": "intAFooexecBar", "class": "Foo", "function": "Bar", "body": "0x1"},
               {"name": "intAFooexecBaz", "class": "Other", "function": "Baz", "body": "0x2"}]
    if registered_names(targets) != {1: {"AFoo_execBar"}}:
        bad.append("registration records are misread")
    names = {k: ("FUN_%d" % k, 9) for k in range(1, 6)}
    left = {"a": {1}, "b": {2}, "c": {3}, "d": {4}, "e": {4}, "f": {5}, "g": {1, 2}}
    right = {"a": {"?F@UX@@QAEXXZ"}, "b": {"?G@UX@@QAEXXZ"}, "c": {"?G@UX@@QAEXXZ"}, "d": {"?H@@YAXXZ"},
             "e": {"?I@@YAXXZ"}, "f": {"?J@@YAXXZ"}}
    got = literal_rows(left, right, {k: 100 if k == 5 else 10 for k in names}, collections.defaultdict(lambda: 10),
                       names, {}, {}, 2.5)
    if [r["verdict"] == NAMED for r in got] != [True, False, False, False, False] or got[0]["name"] != "UX_F":
        bad.append("literal rows are wrong: %r" % [r["verdict"] for r in got])
    return bad


def check(args):
    bad, rows = selftest(), lv.read_csv(args.out)
    names = lv.function_names(args.functions)
    have = {r["address"].lower(): r["name"] for r in lv.read_csv(args.overrides)}
    seen = collections.Counter(r["name"] for r in rows if r["verdict"] == NAMED)
    bad += ["%s is claimed %d times" % kv for kv in seen.items() if kv[1] > 1]
    replaced = source_labels.corrected(args.overrides)
    for r in rows:
        if r["verdict"] != NAMED or replaced.get(r["address"]) == r["name"]:
            continue
        if names.get(int(r["address"], 16), ("",))[0] != r["name"] or have.get(r["address"]) != r["name"]:
            bad.append("%s is not %s in the map and the overrides" % (r["address"], r["name"]))
        if r["control"] == "disagree":
            bad.append("%s is named against a control" % r["address"])
    if bad:
        print("FAIL lineage-body-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   lineage-body-names: %d rows, %d named, each in the map and the overrides; synthetic cases pass"
          % (len(rows), sum(seen.values())))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe")
    ap.add_argument("--runtime", help="the UE2 Runtime 2226 System folder")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--max-ratio", type=float, default=2.5)
    ap.add_argument("--write-doc", nargs="?", const=lv.DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=lv.DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        if lv.doc_block(args.check_doc, mark=DOC_MARK) != report(lv.read_csv(args.out)):
            print("FAIL lineage-body-names: %s is stale" % os.path.relpath(args.check_doc, ROOT))
            return 1
        print("ok   lineage-body-names: the page matches the artifact")
        return 0
    if not args.xbe or not args.runtime:
        ap.error("--xbe and --runtime are required to generate")
    rows = generate(args)
    if args.apply:
        lv.apply_names(rows, args.functions, args.overrides, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), DOC_MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
