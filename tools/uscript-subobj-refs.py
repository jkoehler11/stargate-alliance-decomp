#!/usr/bin/env python3
"""A default subobject's payload is a property block, and the object references it carries are record indices.

`tools/uscript-package.py`'s middle removal walks three payload kinds -- every surviving `Function` body, every
property record's type references, and every `Class` export's defaults stream -- and a `Class`'s defaults are not
the only tagged property blocks a package carries. A class's *default subobjects* are exports of their own kind
(a `GUIButton`'s `cPanel`, `StargateContent`'s `RosterEntry`, a `VoiceSet`), their payloads are property blocks,
and an `Object`/`Class` tag or an object-reference array element inside one is a compact record index exactly as
a defaults tag is. A middle removal that skipped them left them naming the record that used to sit at their
number -- `StargateMenus/XBoxLiveFindGameMenu.Timer` moved six `cPanel` blocks (26 references) one export past
their targets, and the tool reported success (`docs/COMPILE.md`, `docs/UNKNOWNS.md` U55).

This tool is the census of that population: per package, the non-standard exports, how many the subobject locator
(`uscript-package.subobject_block`) places, how many it vouches for by the two-tag floor (`clean`) and how many as a
whole-payload one-tag block (`single`), how many carry an empty block (`empty` -- a lone terminator byte), how many
of those blocks carry object references and how many references they carry, and the residues (a parse the locator
does not vouch for; an array tag whose element type the walk cannot read). The `native` column splits `unread`:
those rows whose class closure *does* declare properties, i.e. payloads that are not tag streams at all (a
`Palette`'s 1,027-byte colour table, a `Texture`'s bits, a `Sound`'s samples). The walk is the writer's own
(`uscript-package._walk_defaults_refs`, against the subobject's class and `defaults-emit.prop_meta_for`), so the
census cannot drift from the renumber it describes. `--explain` buckets the unread residue by export kind.

    python3 tools/uscript-subobj-refs.py --dump "$SYSTEM_DIR" -o inventory
    python3 tools/uscript-subobj-refs.py --write-doc docs/COMPILE.md
    python3 tools/uscript-subobj-refs.py --check          # no dump, no writes
    python3 tools/uscript-subobj-refs.py --check-doc docs/COMPILE.md
    python3 tools/uscript-subobj-refs.py --explain "$SYSTEM_DIR"   # the unread residue by export kind

`--check` validates the committed artifact's shape and arithmetic and drives the walker over a synthetic block
(an `Object` tag and an object-reference array), so a walker change fails the gate naming the offset.
"""

import argparse
import collections
import csv
import importlib.util
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

MARKERS = ("<!-- generated:subobject-refs -->", "<!-- /generated -->")
COLUMNS = ["package", "subobjects", "located", "clean", "single", "empty", "with_refs", "refs", "unread", "native",
           "large", "array_unread"]
ARTIFACT = "subobject_refs.csv"
STANDARD = ("Class", "Function", "TextBuffer", "State", "Struct")


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _mods():
    up = _load("uscript_package", "uscript-package.py")
    ue2pkg = _load("ue2pkg", "ue2pkg.py")
    return ue2pkg, up


def census_package(pkg, up, ctx, std, only_class=None):
    """One package's row: the non-standard exports, the located/vouched blocks, and the references they carry."""
    de, supers, declared, props_meta, _classes, _structs = ctx
    row = {"subobjects": 0, "located": 0, "clean": 0, "single": 0, "empty": 0, "with_refs": 0, "refs": 0,
           "unread": 0, "native": 0, "large": 0, "array_unread": 0}
    for e in pkg.exports:
        kind = pkg.class_name_of(e)
        if kind in std or kind in up.PROPERTY_KINDS:
            continue
        row["subobjects"] += 1
        if e["size"] > up.SUBOBJECT_BLOCK_LIMIT:
            row["large"] += 1
            continue
        try:
            got, _why = up.subobject_block(pkg, e, kind, de, supers, declared)
        except Exception:                                      # noqa: BLE001 - an unlocated block is a residue
            got = None
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        if got is None or not got[2]:
            if pay in (b"", b"\x00"):
                row["empty"] += 1
            else:
                row["unread"] += 1
                # An unread export whose class closure *does* declare properties is not a class with nothing to
                # read: its payload is native data (a palette's fixed array, texture mips, a sound's stream
                # bytes), which no tag stream starts in. Counted apart so `unread` splits into "the kind has no
                # property to name" and "the payload is not a property block" (`--explain`).
                if de.class_declared(kind, supers, declared):
                    row["native"] += 1
            if got is not None:
                row["located"] += 1
            continue
        props, start, is_clean = got
        row["located"] += 1
        if len(props) == 1 and start == 0:
            row["single"] += 1
        else:
            row["clean"] += 1
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        hits = []
        st = {"defaults_arrays_unread": 0}
        meta_of = de.prop_meta_for(kind, supers, props_meta)
        try:
            up._walk_defaults_refs(pay, pkg, props, start, hits, ctx, st, meta_of, True)
        except Exception:                                      # noqa: BLE001
            row["unread"] += 1
            continue
        if hits:
            row["with_refs"] += 1
            row["refs"] += len(hits)
        row["array_unread"] += st["defaults_arrays_unread"]
    return row


def census(system_dir):
    """Every `.u` in `system_dir` (sorted), plus the `(census)` totals row."""
    ue2pkg, up = _mods()
    ctx = up.class_defaults_ctx()
    std = set(STANDARD)
    rows = []
    for name in sorted(os.listdir(system_dir)):
        if not name.lower().endswith(".u"):
            continue
        pkg = ue2pkg.Package(os.path.join(system_dir, name))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        row = census_package(pkg, up, ctx, std)
        row["package"] = name
        rows.append(row)
        print("%-22s sub %4d located %4d clean %4d single %3d empty %3d with_refs %3d refs %4d unread %3d "
              "large %2d array_unread %d"
              % (name, row["subobjects"], row["located"], row["clean"], row["single"], row["empty"],
                 row["with_refs"], row["refs"], row["unread"], row["large"], row["array_unread"]), flush=True)
    total = {c: 0 for c in COLUMNS if c != "package"}
    for row in rows:
        for c in total:
            total[c] += row[c]
    total["package"] = "(census)"
    rows.append(total)
    print("census: %d package(s), %d subobject export(s), %d located, %d clean, %d single-tag, %d empty, "
          "%d unread, %d block(s) with %d reference(s)"
          % (len(rows) - 1, total["subobjects"], total["located"], total["clean"], total["single"], total["empty"],
             total["unread"], total["with_refs"], total["refs"]))
    return rows


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, 0) for c in COLUMNS})


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def block(rows):
    """The page block: one sentence of totals and a table of the packages that carry a block with references."""
    body = [r for r in rows if r["package"] != "(census)"]
    tot = next((r for r in rows if r["package"] == "(census)"), None)
    if tot is None:
        return ""
    carry = [r for r in body if _int(r.get("refs"))]
    lines = [
        "Of **%s** default-subobject exports across %s packages, **%s** are placed by the scored locator, **%s** "
        "vouched for by the two-tag floor and **%s** more as whole-payload one-tag blocks (`inventory/%s`); "
        "**%s** of those blocks hold **%s** object reference(s). **%s** carry an empty block (a lone terminator "
        "byte), **%s** are over the %s-byte safety guard and **%s** are unread — **%s** of those a payload whose "
        "class closure declares properties (native data: a palette's fixed array, texture mips, a sound's stream "
        "bytes), which no tag stream starts in."
        % (tot["subobjects"], len(body), tot["located"], tot["clean"], tot["single"], ARTIFACT,
           tot["with_refs"], tot["refs"], tot["empty"], tot["large"],
           format(_mods()[1].SUBOBJECT_BLOCK_LIMIT, ","), tot["unread"], tot["native"]),
        "",
        "| package | blocks with references | references | clean blocks |",
        "|---|---:|---:|---:|",
    ]
    for r in sorted(carry, key=lambda x: (-_int(x["refs"]), x["package"])):
        lines.append("| %s | %s | %s | %s |" % (r["package"], r["with_refs"], r["refs"], r["clean"]))
    lines.append("")
    lines.append("Total references: **%s** in **%s** blocks; array tags the walk could not read: **%s**."
                 % (tot["refs"], tot["with_refs"], tot["array_unread"]))
    return "\n".join(lines)


def splice(text, new_block):
    start = text.find(MARKERS[0])
    if start < 0:
        return None
    end = text.find(MARKERS[1], start)
    if end < 0:
        return None
    return text[:start + len(MARKERS[0])] + "\n" + new_block + "\n" + text[end:]


def write_doc(path, rows):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-subobj-refs: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % path)
    else:
        print("ok   uscript-subobj-refs: %s already current" % path)
    return 0


def check_doc(path):
    rows = read_csv(os.path.join(ROOT, "inventory", ARTIFACT))
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-subobj-refs: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        print("FAIL uscript-subobj-refs: %s is stale against inventory/%s (re-run --write-doc)" % (path, ARTIFACT))
        return 1
    print("ok   uscript-subobj-refs: %s matches inventory/%s" % (path, ARTIFACT))
    return 0


def selftest():
    """The walker on a synthetic block: an `Object` tag and a two-element object-reference array."""
    _ue2pkg, up = _mods()
    ctx = up.class_defaults_ctx()
    de = ctx[0]
    index = up.sd.write_index
    pay = b"\x99" + index(5) + b"\x99" + index(2) + index(5) + index(7)
    plist = [{"name": "A", "type": "Object", "value_offset": 1, "size": 1},
             {"name": "B", "type": "Array", "value_offset": 3, "size": 3}]

    def meta_of(name):
        return (None, "array<object>") if name == "B" else None

    hits = []
    up._walk_defaults_refs(pay, None, plist, 0, hits, ctx, {"defaults_arrays_unread": 0}, meta_of, True)
    want = [(1, 5), (4, 5), (5, 7)]
    if hits != want:
        print("FAIL uscript-subobj-refs: the walk returned %r, want %r" % (hits, want))
        return 1
    # A `Name` tag's value is not an object reference, and a struct-tagged value is walked only when its type
    # says so: an `Name` value at the same offset must add nothing, so the walk cannot claim a name as a record.
    hits2 = []
    up._walk_defaults_refs(pay, None, [{"name": "N", "type": "Name", "value_offset": 1, "size": 1}], 0,
                           hits2, ctx, {"defaults_arrays_unread": 0}, None, True)
    if hits2:
        print("FAIL uscript-subobj-refs: a Name tag was read as an object reference: %r" % (hits2,))
        return 1
    print("ok   uscript-subobj-refs: the walker finds the object tag and both array elements, and no Name value")
    return 0


def check(_args):
    """No dump: the artifact's shape and arithmetic, then the walker's synthetic block."""
    path = os.path.join(ROOT, "inventory", ARTIFACT)
    if not os.path.exists(path):
        print("FAIL uscript-subobj-refs: no artifact at %s" % path)
        return 1
    rows = read_csv(path)
    if not rows or list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-subobj-refs: the artifact's columns are %r" % (list(rows[0].keys()) if rows else [],))
        return 1
    body = [r for r in rows if r["package"] != "(census)"]
    tot = [r for r in rows if r["package"] == "(census)"]
    if len(tot) != 1:
        print("FAIL uscript-subobj-refs: %d census row(s), want one" % len(tot))
        return 1
    sums = {c: 0 for c in COLUMNS if c != "package"}
    for r in body:
        vals = {c: _int(r.get(c)) for c in sums}
        if any(v is None or v < 0 for v in vals.values()):
            print("FAIL uscript-subobj-refs: %s has a non-numeric column" % r.get("package"))
            return 1
        if not (vals["clean"] <= vals["located"] <= vals["subobjects"]):
            print("FAIL uscript-subobj-refs: %s reads clean %d > located %d > subobjects %d"
                  % (r["package"], vals["clean"], vals["located"], vals["subobjects"]))
            return 1
        if not (vals["single"] <= vals["located"] and vals["clean"] + vals["single"] <= vals["located"]):
            print("FAIL uscript-subobj-refs: %s reads single %d and clean %d over located %d"
                  % (r["package"], vals["single"], vals["clean"], vals["located"]))
            return 1
        if not (vals["with_refs"] <= vals["clean"] + vals["single"] and vals["refs"] >= vals["with_refs"]):
            print("FAIL uscript-subobj-refs: %s reads %d block(s) with %d reference(s) over %d vouched block(s)"
                  % (r["package"], vals["with_refs"], vals["refs"], vals["clean"] + vals["single"]))
            return 1
        if vals["unread"] != vals["subobjects"] - vals["clean"] - vals["single"] - vals["empty"] - vals["large"]:
            print("FAIL uscript-subobj-refs: %s's unread %d is not its subobjects %d minus clean %d, single %d, "
                  "empty %d and large %d"
                  % (r["package"], vals["unread"], vals["subobjects"], vals["clean"], vals["single"],
                     vals["empty"], vals["large"]))
            return 1
        if vals["native"] > vals["unread"]:
            print("FAIL uscript-subobj-refs: %s reads native %d over unread %d"
                  % (r["package"], vals["native"], vals["unread"]))
            return 1
        for c in sums:
            sums[c] += vals[c]
    for c, v in sums.items():
        if _int(tot[0].get(c)) != v:
            print("FAIL uscript-subobj-refs: the census row reads %s %r, the rows sum to %d"
                  % (c, tot[0].get(c), v))
            return 1
    print("ok   uscript-subobj-refs: %d package row(s) sum to the census row" % len(body))
    return selftest()


def explain(system_dir):
    """The unread residue by export kind: closure declarations, and what an unvouched candidate parse holds.

    A residue row whose class closure declares no property has nothing to name. One whose closure does declare
    properties is a payload that is not a property block (a palette's fixed array, texture mips, a sound's
    stream bytes) unless the locator placed a candidate it would not vouch for. That candidate is walked with
    the writer's own reference walker: the count printed is what a middle removal would still have to shift if
    the parse were a block, so a residue of 0 references is closed at the loosest reading.
    """
    ue2pkg, up = _mods()
    ctx = up.class_defaults_ctx()
    de, supers, declared, props_meta = ctx[0], ctx[1], ctx[2], ctx[3]
    std = set(STANDARD)
    per = collections.defaultdict(collections.Counter)
    for name in sorted(os.listdir(system_dir)):
        if not name.lower().endswith(".u"):
            continue
        pkg = ue2pkg.Package(os.path.join(system_dir, name))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            kind = pkg.class_name_of(e)
            if kind in std or kind in up.PROPERTY_KINDS:
                continue
            if e["size"] > up.SUBOBJECT_BLOCK_LIMIT:
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            if pay in (b"", b"\x00"):
                continue
            try:
                got, _why = up.subobject_block(pkg, e, kind, de, supers, declared)
            except Exception:                                  # noqa: BLE001
                got = None
            if got is not None and got[2]:
                continue
            c = per[kind]
            c["unread"] += 1
            decl = de.class_declared(kind, supers, declared)
            c["declared"] = len(decl)
            if not decl:
                c["nothing"] += 1
                continue
            if got is None:
                c["noblock"] += 1
                continue
            props, start, _clean = got
            c["cand"] += 1
            c["tags"] = max(c["tags"], len(props))
            c["undeclared"] = max(c["undeclared"], sum(1 for p in props if p["name"] not in decl))
            hits = []
            st = {"defaults_arrays_unread": 0}
            try:
                up._walk_defaults_refs(pay, pkg, props, start, hits, ctx, st,
                                       de.prop_meta_for(kind, supers, props_meta), True)
            except Exception:                                  # noqa: BLE001 - an unwalked candidate is reported
                c["cand_unwalked"] += 1
                continue
            c["cand_refs"] += len(hits)
    total = sum(c["unread"] for c in per.values())
    native = sum(c["unread"] - c["nothing"] for c in per.values())
    print("residue: %d unread export(s) over %d kind(s); %d of them a class closure that declares properties"
          % (total, len(per), native))
    for kind, c in sorted(per.items(), key=lambda kv: (-kv[1]["unread"], kv[0])):
        if not c["declared"]:
            print("  %-24s %4d  class closure declares 0 properties" % (kind, c["unread"]))
            continue
        print("  %-24s %4d  class closure declares %d: %d no block at any offset, %d unvouched candidate(s) "
              "(<=%d tags, <=%d undeclared, %d reference(s) inside, %d unwalked)"
              % (kind, c["unread"], c["declared"], c["noblock"], c["cand"], c["tags"], c["undeclared"],
                 c["cand_refs"], c["cand_unwalked"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="a System directory: every .u in it")
    ap.add_argument("-o", "--out", help="write inventory/subobject_refs.csv here")
    ap.add_argument("--write-doc", metavar="PATH")
    ap.add_argument("--check-doc", metavar="PATH")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--explain", metavar="DUMP", help="bucket the unread residue by export kind")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.explain:
        return explain(args.explain)
    if args.check_doc:
        return check_doc(args.check_doc)
    rows = None
    if args.dump:
        rows = census(args.dump)
    if args.out:
        if rows is None:
            print("FAIL uscript-subobj-refs: -o needs --dump")
            return 2
        path = args.out if args.out.endswith(".csv") else os.path.join(args.out, ARTIFACT)
        write_csv(path, rows)
        print("wrote %s" % path)
    elif args.write_doc:
        rows = read_csv(os.path.join(ROOT, "inventory", ARTIFACT))
    if args.write_doc:
        return write_doc(args.write_doc, rows)
    return 0 if rows is not None else 2


if __name__ == "__main__":
    sys.exit(main())
