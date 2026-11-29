#!/usr/bin/env python3
"""What the three to five bytes in front of the class record's array can and cannot be.

The forward walk of the writer's order closes on 1,626 of 2,204 located class payloads, and on 1,482 of them it
steps over a gap of 19 to 21 bytes made of a 3-5 byte front and a sixteen-zero run
(`docs/NATIVE_VM.md`, *The gap's last sixteen bytes are zero*). The zone run is the four dwords `UStruct::Serialize`
writes (`0x370e0` at `+0x5c`, two `0x37110` at `+0x58` and `+0x54`, the script count at `+0x4c`); the front is
written by no body in the chain (`0x38dc0`, `0x392b0`, `0x394c0`, `0x3a800`).

So the front is identified by what it can be, against controls. Four readings are tested on every class, and each
one is also run on three same-length windows that a real field would not be found in:

* **a name** -- every value a valid index into the package's own name table;
* **a property tag** -- the first value resolving to a name the class itself declares as a `Property` export;
* **an object reference** -- every value either a positive export index or a negative import index of the package;
* **a compact index of any width** -- whether any value needed more than one byte, which a name or export index
  above 63 must.

    python3 tools/class-record-front.py --dump $SG1_DUMP --sweep -o inventory
    python3 tools/class-record-front.py --report
    python3 tools/class-record-front.py --dump $SG1_DUMP --class AmbientCreatures.Bird
    python3 tools/class-record-front.py --dump $SG1_DUMP --grammar -o inventory
    python3 tools/class-record-front.py --fields-report
    python3 tools/class-record-front.py --check

`--grammar` is the second half of the question. Four readings are a base rate because a 3-5 byte window of a
zero-rich payload can look like anything; the writer's own field order is falsifiable instead: `UStruct::Serialize`
(`0x000392b0`) writes one compact and the `FriendlyName` it asserts is not `NAME_None`, then `+0x5c`, `+0x58`, `+0x54`
and the script, and `UState::Serialize` (`0x000394c0`) adds 8 + 8 + 2 + 4 bytes before `UClass`'s five dwords
(`0x0003a800`). Walked from the prefix's script reference over the 1,185 anchored fronts, that list has to end exactly
on the array's head, and each field's *value* is then a statement about the build rather than about the payload.

`--lines` names the class front's last two unnamed fields. `UStruct::Serialize` (`0x000392b0`) writes one compact and
the `FriendlyName`; the compact is `Children`, the head of the class's own field chain, and the pair `UStruct` writes
after the version-gated dword is the position the parser was at -- `Line` and `TextPos`. Both are statements about the
build, and both are falsifiable against something outside the record: a `Children` value has to be an export whose
`Outer` is the class itself (and a class whose only class-owned export is its `ScriptText` buffer has none), and a
`TextPos` has to be the character position of `Line` in the class's own `.uc` file. `--lines DIR` reads
`DIR/<Class>.uc` and checks the second; without it the columns stay empty rather than guessed.

`--fields-report` names the record's state header. The 22 bytes between the script and `UClass`'s five dwords are
`UState`'s four fields in `UState::Serialize`'s order -- `ProbeMask` (8), `IgnoreMask` (8), `LabelTableOffset` (2),
`StateFlags` (4) -- which is also the order and width the reader for this package version (130: below 160 for
`FuncMap` and below 691 for the 64-bit masks) decodes. Their values are the class-level ones: `IgnoreMask` all ones,
`LabelTableOffset` `0xffff`, `StateFlags` zero, and `ProbeMask` the only field carrying content. With `--lines` the
report also repeats the mask inside the families that declare the same `extends`, counts the bits that land beyond the
class's own `Function` exports, and reads the `ClassFlags` dword against the class's own declaration -- `abstract`,
`transient`, `noexport`, `editinlinenew`, `collapsecategories`, `exportstructs` and `config(...)` each have a bit.

`--fields-report` also measures **what the mask's bits can index**, over every index space the packages themselves
carry: the class's own `Function` exports in export order, its ancestor chain root-first, that chain in export-table
order, and the chain sorted by name. Each row records the chain's length and the functions its set bits name. The
report prints the highest bit in the corpus and the class's function-list length beside it -- the mask is at most 58
positions wide, which is neither the class's own declarations nor its full inherited list -- and how many distinct
name-sets each repeated mask value takes under each order. That last number is reported *with* its circularity: a
mask inherited down a family resolves to one name-set under any inherited-prefix-first order because the classes
share that prefix, so it cannot name a bit. `FuncMap` is not serialized below version 160, which is why the
remaining route is the code that reads the field, not another ordering of the exports.

The residue the short rows leave (1-3 bytes between the field list's end and the anchor's head) is measured as three
readings: the record array's own head (a compact count plus 9 to 13 bytes per element -- a reference of one to
three bytes and eight bytes of body), a names array (a compact count plus one compact per element), and a run of
whole compact values ending on the head. Each row records
the bytes to the group's start and whether that reading can reach it, so the arm the previous run named -- an anchor
one to three bytes late -- is decided arithmetically rather than by another guess.

Reads the packages, the committed anchor artifact, `inventory/class_reach.csv` and the class text; no boot, no
Ghidra round, no game data written.

`--array-report` reads the record array from the field list's own end and then anchors the record's **closing
group** on that array's end -- `class-defaults-recordend.py`'s free walk, which needs no boundary, so the question
is where the group ends rather than whether a given byte is it. The group starts at the array's end on every one of
the 1,181 walkable fronts and ends exactly on the located block start on 998; where the array ends *at* the
locator's start the group begins there and ends on the payload's terminator, which is what those rows were missing.
`grp_ctl1`/`grp_prev` are the null moved to the anchor: the same four fields aimed one byte later and one byte
earlier, so `grp_ok` and `grp_to_block` cannot be an artefact of a permissive grammar.
"""
import argparse
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402


def _load(name, filename):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ctr = _load("ctr", "class-tail-run")   # `parse_group` is the closing group's grammar, imported not re-guessed
rec = _load("crec", "class-defaults-recordend")   # `walk_group`: the same four fields with no required end

ROOT = os.path.dirname(HERE)
GAP_ARTIFACT = "class_record_gap_front.csv"
ARTIFACT = "class_record_front.csv"
DOC_OFFSET = 42          # UState's 22 bytes and the five dwords: where the walk steps over its gap
TAIL_BYTES = 16          # the four dwords the struct body writes, at the gap's own end
COLUMNS = ["package", "class", "gap_len", "front_len", "front_hex", "values", "value_count",
           "all_single_byte", "names_resolved", "declared_first", "refs_in_tables",
           "refs_nonzero", "refs_nonzero_in_tables",
           "ctl_shift_names", "ctl_shift_declared", "ctl_shift_refs",
           "ctl_before_names", "ctl_before_declared", "ctl_before_refs",
           "ctl_block_names", "ctl_block_declared", "ctl_block_refs"]


def read_index(buf, off):
    """UE2 `FCompactIndex`: bit 7 is the sign, bit 6 means a byte follows, 6 bits then 7 per byte."""
    b = buf[off]
    sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = buf[off]
        off += 1
        cont = b & 0x80
        val |= (b & 0x7F) << shift
        shift += 7
    return (-val if sign else val), off


def parse_front(buf):
    """The window as compact values: `(values, widths)`, or `(None, None)` if a width overruns it."""
    vals, widths, o = [], [], 0
    while o < len(buf):
        try:
            v, e = read_index(buf, o)
        except IndexError:
            return None, None
        if e <= o or e > len(buf):
            return None, None
        vals.append(v)
        widths.append(e - o)
        o = e
    return vals, widths


FIELDS_ARTIFACT = "class_record_front_fields.csv"
ANCHOR_ARTIFACT = "class_record_group_" "anchor.csv"   # split: a name in this file is credited as this tool's output
TAIL_DWORDS = 16         # `+0x4a0`, `+0x4a4`, `+0x4a8`, `+0x4ac` -- `UClass`'s four cleared dwords
FIELDS_COLUMNS = ["package", "class", "payload", "prefix_end", "head", "front_len", "x", "x_len",
                  "name", "name_len", "name_matches", "dword_5c", "dword_58", "dword_54", "script_len",
                  "span_80", "span_88", "span_94", "dword_90", "probe_mask", "ignore_mask", "label_offset",
                  "state_flags", "own_functions", "probe_beyond", "decl_super", "flags", "span_tail", "ends",
                  "status",
                  "child", "child_kind", "child_owner", "owned", "line_src", "residue_len", "residue_hex",
                  "head_byte",
                  "chain_len", "probe_bit_max", "probe_named", "probe_names", "probe_own_names",
                  "res_to_group", "res_array_end", "res_names_end", "res_end", "res_ctl_end",
                  "arr_start", "arr_count", "arr_ref_widths", "arr_ref_max", "arr_ref_ok", "arr_end",
                  "arr_to_block", "arr_group_ok",
                  "ctl_shift", "ctl_shift_name", "ctl_head", "ctl_offsets", "flags_stamp",
                  "arr_payload", "grp_ok", "grp_end", "grp_to_block", "grp_to_payload", "grp_names",
                  "grp_ref", "grp_ref_ok", "grp_ctl1", "grp_prev"]
REACH_ARTIFACT = "class_reach.csv"
ELEMENT_MIN = 9          # a record element at its narrowest: one compact reference and two dwords
_CLASSES = {}


def class_tables(dump):
    """Every class's own `Function` exports, keyed by `(package, class)`, plus the parent edge.

    The mask's bits have to be resolved against lists that cross packages (`StargateGame.X` extends
    `Engine.Actor`), so this loads every package `inventory/class_reach.csv` names once, not the one being walked.
    """
    if dump in _CLASSES:
        return _CLASSES[dump]
    with open(os.path.join(ROOT, "inventory", REACH_ARTIFACT), newline="", encoding="utf-8") as fh:
        reach = list(csv.DictReader(fh))
    sup = {(r["package"], r["class"]): r["super"] for r in reach if r.get("super")}
    pkgs = sorted({r["package"] for r in reach if r["package"]})
    order = {p: i for i, p in enumerate(pkgs)}
    exports, byclass, funcs, imports = {}, {}, {}, {}
    for p in pkgs:
        path = os.path.join(dump, "System", p + ".u")
        if not os.path.exists(path):
            continue
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        imports[p] = {pkg.name(im["name"]) for im in pkg.imports}
        for i, e in enumerate(pkg.exports, 1):
            nm = pkg.name(e["name"])
            if pkg.class_name_of(e) == "Class":
                exports[(p, nm)] = i
                byclass.setdefault(nm, []).append(p)
            if e.get("outer") and pkg.class_name_of(pkg.exports[e["outer"] - 1]) == "Class":
                outer = pkg.name(pkg.exports[e["outer"] - 1]["name"])
                funcs.setdefault((p, outer), []).append((nm, pkg.class_name_of(e), i))
    funcs = {k: [(n, i) for n, kind, i in v if kind == "Function"] for k, v in funcs.items()}
    _CLASSES[dump] = {"super": sup, "exports": exports, "funcs": funcs, "imports": imports,
                      "byclass": byclass, "order": order}
    return _CLASSES[dump]


def resolve_class(tables, name, pkg):
    """`name` as a class of `pkg`, else of the one package that imports it, else the first that carries it."""
    if (pkg, name) in tables["exports"]:
        return (pkg, name)
    cand = [c for c in tables["byclass"].get(name, []) if name in tables["imports"].get(c, set())] \
        or tables["byclass"].get(name, [])
    return (cand[0], name) if cand else None


def ancestor_chain(tables, pkg, cls, limit=12):
    """The class's ancestors root first, the class itself last."""
    out, seen, key = [], set(), (pkg, cls)
    while key and key not in seen and len(out) < limit:
        seen.add(key)
        out.append(key)
        sup = tables["super"].get(key, "")
        key = resolve_class(tables, sup, key[0]) if sup else None
    return list(reversed(out))


def chain_functions(tables, pkg, cls, by_export_table=False):
    """The ancestor chain's `Function` exports as `[(name, package)]`; `by_export_table` orders the whole chain
    by (package, export index) instead of by depth."""
    rows = [(n, k[0], tables["exports"][k]) for k in ancestor_chain(tables, pkg, cls) for n, _ in
            tables["funcs"].get(k, [])]
    if by_export_table:
        rows.sort(key=lambda t: (tables["order"].get(t[1], 99), t[2]))
    return [(n, p) for n, p, _ in rows]


def mask_names(mask, order):
    """The functions a mask's set bits name, and how many bits land past the list."""
    names = [order[b] for b in range(64) if mask >> b & 1 and b < len(order)]
    return names, sum(1 for b in range(64) if mask >> b & 1 and b >= len(order))


def residue_readings(buf, stop, group_start, head):
    """The three readings of the bytes between the field list's end and the anchor's head.

    * `res_array_end` -- the record array's own head: a compact count then that many elements of at least
      `ELEMENT_MIN` bytes. The end is the shortest such array's, so a value **past** the group's start refutes it.
    * `res_names_end` -- a names array: a compact count then one compact (one byte) per element.
    * `res_whole` -- the residue as whole compact values ending exactly on the head.

    `stop` is where the field list stopped, `head` the anchor's head, `group_start` the group's own start.
    """
    out = {"res_to_group": "", "res_array_end": "", "res_names_end": "", "res_end": "", "res_ctl_end": ""}
    if head <= stop:
        return out
    out["res_to_group"] = group_start - head
    try:
        count, after = read_index(buf, stop)
    except IndexError:
        count, after = None, None
    if count is not None and 0 <= count <= 4096 and after <= head:
        out["res_array_end"] = after + count * ELEMENT_MIN
        out["res_names_end"] = after + count
    out["res_end"] = compact_run(buf, stop, head) - head
    out["res_ctl_end"] = compact_run(buf, stop - (head - stop), stop) - stop
    return out


ELEMENT_TAIL = 8       # the two dwords `FUN_0003d900` streams after each reference


def array_at(buf, start, block, nexports, nimports, nnames):
    """The record array at the writer's head: a compact count, then `count` x (compact ref, dword, dword).

    `FUN_0003d900` writes the count through the archive's compact-index codec (`FUN_000637e0`) and one element
    per unit; a reference is 1 to 5 bytes, so an element is **9 to 13** bytes on disk and a bound of nine per
    element is a lower bound, not the span. A row counts only when every reference lands inside the package's own
    tables and `class-tail-run`'s closing group (`names, reference, config name, list`) ends on the block start.

    Returns the columns `arr_*`; an empty dict when the count itself does not read.
    """
    out = {"arr_start": start, "arr_count": "", "arr_ref_widths": "", "arr_ref_max": "", "arr_ref_ok": "",
           "arr_end": "", "arr_to_block": "", "arr_group_ok": 0, "arr_payload": "",
           "grp_ok": 0, "grp_end": "", "grp_to_block": "", "grp_to_payload": "", "grp_names": "",
           "grp_ref": "", "grp_ref_ok": 0, "grp_ctl1": 0, "grp_prev": 0}
    if not 0 <= start < len(buf):
        return out
    try:
        count, o = read_index(buf, start)
    except IndexError:
        return out
    if count < 0 or count > 4096:
        return out
    out["arr_count"] = count
    widths, ok = [], 1
    for _ in range(count):
        if o >= len(buf):
            ok = 0
            break
        try:
            v, e = read_index(buf, o)
        except IndexError:
            ok = 0
            break
        widths.append(e - o)
        if not (0 < v <= nexports or -nimports <= v < 0):
            ok = 0
        o = e + ELEMENT_TAIL
        if o > len(buf):
            ok = 0
            break
    out["arr_ref_widths"] = "+".join(str(w) for w in widths)
    out["arr_ref_max"] = max(widths) if widths else ""
    out["arr_ref_ok"] = ok
    if not ok:
        return out
    out["arr_end"] = o
    out["arr_to_block"] = block - o
    out["arr_payload"] = len(buf) - o
    got = ctr.parse_group(buf, o, block, nnames)
    out["arr_group_ok"] = 1 if got else 0
    # the closing group starts at the array's end: `parse_group` needs a known boundary, `walk_group` does not
    free = rec.walk_group(buf, o, len(buf), nnames)
    if free:
        out["grp_ok"] = 1
        out["grp_end"] = free["end"]
        out["grp_to_block"] = block - free["end"]
        out["grp_to_payload"] = len(buf) - free["end"]
        out["grp_names"] = free["names"]["count"]
        out["grp_ref"] = free["ref"]
        out["grp_ref_ok"] = 1 if -nimports <= free["ref"] < 0 else 0
    # the null shifts the anchor, not the grammar: one byte later and one byte earlier, same four fields
    for key, pos in (("grp_ctl1", o + 1), ("grp_prev", o - 1)):
        other = rec.walk_group(buf, pos, len(buf), nnames) if 0 <= pos < len(buf) else None
        out[key] = 1 if other and other["end"] == block else 0
    return out


def compact_run(buf, start, stop_at):
    """Where the compacts started at `start` end: the first offset at or past `stop_at`.

    A run that lands exactly on `stop_at` fills the window; one that passes it means the last value continues
    through the byte the anchor opened on.
    """
    o = start
    while o < stop_at:
        try:
            _, e = read_index(buf, o)
        except IndexError:
            return o
        if e <= o:
            return o
        o = e
    return o



def score(window, names_n, nexports, nimps, declared, name_of):
    """The four readings on one window, plus the values themselves."""
    vals, widths = parse_front(window)
    out = {"values": "", "value_count": 0, "all_single_byte": 0, "names_resolved": 0,
           "declared_first": 0, "refs_in_tables": 0, "refs_nonzero": 0, "refs_nonzero_in_tables": 0}
    if not vals:
        return out
    out["values"] = " ".join(str(v) for v in vals)
    out["value_count"] = len(vals)
    out["all_single_byte"] = int(all(w == 1 for w in widths))
    out["names_resolved"] = int(all(0 <= v < names_n for v in vals))
    first = vals[0]
    nm = name_of(first) if 0 <= first < names_n else ""
    out["declared_first"] = int(bool(nm) and nm in declared)
    out["refs_in_tables"] = sum(1 for v in vals
                                if (v == 0) or (0 < v <= nexports) or (0 > v >= -nimps))
    out["refs_nonzero"] = sum(1 for v in vals if v != 0)
    out["refs_nonzero_in_tables"] = sum(1 for v in vals
                                        if (0 < v <= nexports) or (0 > v >= -nimps))
    return out


def gap_rows():
    path = os.path.join(ROOT, "inventory", GAP_ARTIFACT)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def property_names(pkg):
    """Per class export index, the names of the `Property` exports whose Outer is that class."""
    props = collections.defaultdict(set)
    for exp in pkg.exports:
        if pkg.class_name_of(exp).endswith("Property"):
            props[exp["outer"]].add(pkg.name(exp["name"]))
    return props


def measure_package(pkgname, rows, dump, out):
    pkg = Package(os.path.join(dump, "System", pkgname + ".u"))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    nnames, nexports, nimps = len(pkg.names), len(pkg.exports), len(pkg.imports)
    name_of = lambda i: pkg.name(i)  # noqa: E731
    props = property_names(pkg)
    index = {}
    for k, exp in enumerate(pkg.exports, start=1):
        index.setdefault(pkg.name(exp["name"]), (k, exp))
    for r in rows:
        row = {"package": pkgname, "class": r["class"], "gap_len": r["gap_len"],
               "front_len": "", "front_hex": "", "values": "", "value_count": 0,
               "all_single_byte": 0, "names_resolved": 0, "declared_first": 0, "refs_in_tables": 0,
               "refs_nonzero": 0, "refs_nonzero_in_tables": 0,
               "ctl_shift_names": 0, "ctl_shift_declared": 0, "ctl_shift_refs": 0,
               "ctl_before_names": 0, "ctl_before_declared": 0, "ctl_before_refs": 0,
               "ctl_block_names": 0, "ctl_block_declared": 0, "ctl_block_refs": 0}
        out.append(row)
        if r["class"] not in index or not r["gap_len"]:
            continue
        flen = int(r["gap_len"]) - TAIL_BYTES
        if flen <= 0:
            continue
        k, exp = index[r["class"]]
        declared = props.get(k, set())
        data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        start = int(r["prefix_end"]) + DOC_OFFSET
        block = int(r["block_start"])
        if start + flen > len(data):
            continue
        row["front_len"] = flen
        row["front_hex"] = data[start:start + flen].hex(" ")
        got = score(data[start:start + flen], nnames, nexports, nimps, declared, name_of)
        row.update(got)
        # controls: the same-length window one byte later inside the same gap, one window earlier, and the
        # bytes immediately before the defaults block
        for prefix, pos in (("ctl_shift", start + 1), ("ctl_before", start - flen), ("ctl_block", block - flen)):
            if not (0 <= pos and pos + flen <= len(data)):
                continue
            c = score(data[pos:pos + flen], nnames, nexports, nimps, declared, name_of)
            row[prefix + "_names"] = c["names_resolved"]
            row[prefix + "_declared"] = c["declared_first"]
            row[prefix + "_refs"] = c["refs_in_tables"]
    return out


def sweep(args):
    rows = gap_rows()
    by_pkg = collections.defaultdict(list)
    for r in rows:
        by_pkg[r["package"]].append(r)
    out = []
    for pkgname in sorted(by_pkg):
        measure_package(pkgname, by_pkg[pkgname], args.dump, out)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, ARTIFACT)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(out)
        print("wrote %s: %d rows" % (path, len(out)))
    report(out)
    return 0


def _pct(n, d):
    return 100.0 * n / d if d else 0.0


def report(rows):
    rows = [r for r in rows if r.get("front_len") not in ("", None)]
    print("gap rows with a front: %d" % len(rows))
    if not rows:
        return
    n = len(rows)
    lens = collections.Counter(int(r["front_len"]) for r in rows)
    print("front lengths: %s" % lens.most_common(6))
    single = sum(int(r["all_single_byte"]) for r in rows)
    vmax = max((int(v) for r in rows for v in r["values"].split()), default=0)
    print("fronts whose every value is one byte: %d (%.1f%%); largest value %d"
          % (single, _pct(single, n), vmax))
    print("fronts whose values are all inside the name table: %d (%.1f%%)" % (sum(int(r["names_resolved"]) for r in rows),
                                                                             _pct(sum(int(r["names_resolved"]) for r in rows), n)))
    print("fronts whose first value names a property the class declares: %d (%.1f%%)"
          % (sum(int(r["declared_first"]) for r in rows), _pct(sum(int(r["declared_first"]) for r in rows), n)))
    refs = sum(int(r["refs_in_tables"]) for r in rows)
    vals = sum(int(r["value_count"]) for r in rows)
    print("front values that are valid object references: %d of %d (%.1f%%)" % (refs, vals, _pct(refs, vals)))
    nz = sum(int(r["refs_nonzero"]) for r in rows)
    nzi = sum(int(r["refs_nonzero_in_tables"]) for r in rows)
    print("of the non-zero values, inside the export/import tables: %d of %d (%.1f%%)" % (nzi, nz, _pct(nzi, nz)))
    for label, key in (("one byte later", "ctl_shift"), ("one window earlier", "ctl_before"),
                       ("before the block", "ctl_block")):
        nm = sum(int(r[key + "_names"]) for r in rows)
        dc = sum(int(r[key + "_declared"]) for r in rows)
        rf = sum(int(r[key + "_refs"]) for r in rows)
        print("  control, %-18s names %d (%.1f%%), declared %d (%.1f%%), references %d of %d (%.1f%%)"
              % (label, nm, _pct(nm, n), dc, _pct(dc, n), rf, vals, _pct(rf, vals)))
    print("most common fronts: %s" % collections.Counter(r["values"] for r in rows).most_common(6))


def one(args):
    if "." in args.cls and not args.package:
        args.package, args.cls = args.cls.split(".", 1)
    if not args.package:
        args.package = "Engine"
    rows = [r for r in gap_rows() if r["package"] == args.package and r["class"] == args.cls]
    if not rows:
        print("no gap row for %s.%s" % (args.package, args.cls))
        return 2
    out = measure_package(args.package, rows, args.dump, [])
    for r in out:
        print("%s.%s gap %s front %s = %s (one byte each %d, names %d, declared %d, refs %d)"
              % (r["package"], r["class"], r["gap_len"], r["front_hex"] or "-", r["values"] or "-",
                 r["all_single_byte"], r["names_resolved"], r["declared_first"], r["refs_in_tables"]))
    return 0


def read_le32(buf, off):
    return int.from_bytes(buf[off:off + 4], "little")


def parse_fields(buf):
    """The front decoded in the order `UClass::Serialize` writes it.

    `UState::Serialize` (`0x000394c0`) calls `UStruct::Serialize` (`0x000392b0`) first, and that body's call sites are
    straight-line, so the fields between the prefix's script reference and the array are known before they are read:
    one compact, one `FName` (the slot that asserts `FriendlyName!=NAME_None`), a dword, two dwords, the script's
    length and bytes, 8 + 8 + 2 + 4 bytes of state, then `UClass`'s five dwords (`0x0003a800`). Nothing here guesses a
    width: the two compacts are decoded, the rest are fixed, and the walk has to end **exactly** on the array's head.

    Returns one dict per front; `status` is `close` or `ends+-N` and `ends` is the signed overshoot.
    """
    out = {"x": "", "x_len": "", "name": "", "name_len": "", "dword_5c": "", "dword_58": "", "dword_54": "",
           "script_len": "", "span_80": "", "span_88": "", "span_94": "", "dword_90": "", "probe_mask": "",
           "ignore_mask": "", "label_offset": "", "state_flags": "", "flags": "",
           "span_tail": "", "ends": "", "status": "", "residue_len": "", "residue_hex": "",
           "flags_stamp": ""}

    def need(p, n):
        if p + n > len(buf):
            raise IndexError(p + n)

    try:
        out["x"], p = read_index(buf, 0)
        out["x_len"] = p
        out["name"], after = read_index(buf, p)
        out["name_len"] = after - p
        p = after
        need(p, 4)
        out["dword_5c"] = read_le32(buf, p)
        p += 4
        need(p, 8)
        out["dword_58"] = read_le32(buf, p)
        out["dword_54"] = read_le32(buf, p + 4)
        p += 8
        need(p, 4)
        out["script_len"] = read_le32(buf, p)
        p += 4
        if not 0 <= out["script_len"] <= len(buf):
            out["status"] = "script overruns the front"
            return out
        p += out["script_len"]
        need(p, 8 + 8 + 2 + 4 + 4 + TAIL_DWORDS)
        out["span_80"] = buf[p:p + 8].hex()
        out["span_88"] = buf[p + 8:p + 16].hex()
        out["span_94"] = buf[p + 16:p + 18].hex()
        out["dword_90"] = read_le32(buf, p + 18)
        out["probe_mask"] = int.from_bytes(buf[p:p + 8], "little")
        out["ignore_mask"] = int.from_bytes(buf[p + 8:p + 16], "little")
        out["label_offset"] = int.from_bytes(buf[p + 16:p + 18], "little")
        out["state_flags"] = out["dword_90"]
        out["flags"] = read_le32(buf, p + 22)
        # both compiler bits are set at registration on every class of this build: the one stamp the front
        # carries that a mid-record shift cannot fake (`tools/class-flag-word.py` measures the or)
        out["flags_stamp"] = 1 if out["flags"] & 0x12 == 0x12 else 0
        out["span_tail"] = buf[p + 26:p + 26 + TAIL_DWORDS].hex()
        p += 26 + TAIL_DWORDS
    except IndexError:
        out["status"] = "overruns the front"
        return out
    out["ends"] = p - len(buf)
    out["status"] = "close" if p == len(buf) else "ends%+d" % (p - len(buf))
    if 0 <= p < len(buf):
        # what the fixed field list leaves in front of the array's head -- a residue the grammar does not explain
        out["residue_len"] = len(buf) - p
        out["residue_hex"] = buf[p:].hex()
    return out


def anchor_rows():
    with open(os.path.join(ROOT, "inventory", ANCHOR_ARTIFACT), newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r["head"] != ""]


FIELD_KINDS = {"Function", "State", "Struct", "Enum", "Const"}


def is_field(kind):
    """`UField`'s subclasses: what `Children` chains. A class also owns its `ScriptText` buffer and, on some
    classes, subobjects whose `Outer` is the class -- neither is a field."""
    return kind in FIELD_KINDS or kind.endswith("Property")


def source_position(tree, cls, line, textpos):
    """`Line`/`TextPos` against the class's own `.uc` file: `1` when the line is the body's `{` and the
    `TextPos` is that line's first character, counted from 1 in a text whose newlines are two bytes."""
    if not tree:
        return ""
    path = os.path.join(tree, cls + ".uc")
    if not os.path.exists(path):
        return ""
    raw = open(path, "rb").read()
    lines = raw.split(b"\n")
    if not 1 <= line <= len(lines):
        return 0
    off = sum(len(x) + 1 for x in lines[:line - 1])
    return int(lines[line - 1].strip() == b"{" and textpos == off + 1)


DECL_WORDS = ("abstract", "native", "config", "transient", "placeable", "noexport", "perobjectconfig",
              "notplaceable", "editinlinenew", "hidedropdown", "collapsecategories", "deprecated",
              "safereplace", "exportstructs", "instanced", "within")


def declaration_of(raw):
    """`class X extends Y <modifiers>;` as `(name, super, keywords)`, or `None` when the text carries none.

    Comments are stripped first: `PSBumpSpecular` carries `// abstract //TODO: abstract all the engine shaders` between
    its modifiers, and a keyword read out of a comment puts that class in the wrong population.
    """
    raw = re.sub(r"/\*.*?\*/", " ", raw, flags=re.S)
    raw = re.sub(r"//[^\n]*", " ", raw)
    m = re.search(r"(?m)^\s*class\s+(\w+)(.*?);", raw, re.S)
    if not m:
        return None
    body = m.group(2)
    sup = re.search(r"extends\s+(\w+)", body)
    words = set(w for w in DECL_WORDS if re.search(r"\b%s\b" % w, body.lower()))
    return (m.group(1), sup.group(1) if sup else "", words)


def declaration(tree, pkgname, cls):
    """The class's own declaration read from the script tree (`$WORK/scripts-all`), by package and flat."""
    if not tree:
        return None
    for path in (os.path.join(tree, pkgname, cls + ".uc"), os.path.join(tree, cls + ".uc")):
        if os.path.exists(path):
            with open(path, "rb") as fh:
                return declaration_of(fh.read().decode("latin-1"))
    return None


def fields_package(pkgname, rows, dump, out, tree=None):
    pkg = Package(os.path.join(dump, "System", pkgname + ".u"))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    classes = {}
    for i, exp in enumerate(pkg.exports, 1):
        exp["_index"] = i
        if pkg.class_name_of(exp) == "Class":
            classes[pkg.name(exp["name"])] = exp
    for r in rows:
        row = {"package": pkgname, "class": r["class"], "payload": r["payload"], "prefix_end": r["prefix_end"],
               "head": r["head"], "front_len": "", "x": "", "x_len": "", "name": "", "name_len": "",
               "name_matches": 0, "dword_5c": "", "dword_58": "", "dword_54": "", "script_len": "",
               "span_80": "", "span_88": "", "span_94": "", "dword_90": "", "probe_mask": "",
               "ignore_mask": "", "label_offset": "", "state_flags": "", "own_functions": "",
               "probe_beyond": "", "decl_super": "", "flags": "", "span_tail": "",
               "ends": "", "status": "", "child": "", "child_kind": "", "child_owner": "", "owned": "",
               "line_src": "", "residue_len": "", "residue_hex": "", "head_byte": "",
               "ctl_shift": 0, "ctl_shift_name": 0, "ctl_head": 0, "ctl_offsets": 0,
               "arr_start": "", "arr_count": "", "arr_ref_widths": "", "arr_ref_max": "", "arr_ref_ok": "",
               "arr_end": "", "arr_to_block": "", "arr_group_ok": "",
               "arr_payload": "", "grp_ok": 0, "grp_end": "", "grp_to_block": "", "grp_to_payload": "",
               "grp_names": "", "grp_ref": "", "grp_ref_ok": 0, "grp_ctl1": 0, "grp_prev": 0}
        out.append(row)
        exp = classes.get(r["class"])
        if exp is None:
            continue
        data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        pe, head = int(r["prefix_end"]), int(r["prefix_end"]) + int(r["head"])
        front = data[pe:head]
        row["front_len"] = len(front)
        row["head_byte"] = data[head:head + 1].hex()      # what the anchor's head opens on
        got = parse_fields(front)
        row.update(got)
        row["name_matches"] = int(got["name"] != "" and got["name"] == exp["name"])
        row["own_functions"] = sum(1 for e in pkg.exports
                                   if e.get("outer") == exp["_index"] and pkg.class_name_of(e) == "Function")
        if got.get("probe_mask", "") != "":
            pm = got["probe_mask"]
            row["probe_beyond"] = sum(1 for b in range(64) if pm >> b & 1 and b >= row["own_functions"])
        declared = declaration(tree, pkgname, r["class"])
        row["decl_super"] = declared[1] if declared else ""
        # `x` is `Children` when it is an export of this package whose Outer is the class itself
        row["owned"] = sum(1 for e in pkg.exports
                           if e.get("outer") == exp["_index"] and is_field(pkg.class_name_of(e)))
        if got.get("x", "") != "":
            xv = got["x"]
            if 0 < xv <= len(pkg.exports):
                target = pkg.exports[xv - 1]
                row["child"] = pkg.name(target["name"])
                row["child_kind"] = pkg.class_name_of(target)
                row["child_owner"] = int(target.get("outer") == exp["_index"]
                                         and is_field(row["child_kind"]))
            elif xv == 0:
                row["child_owner"] = 0
        # `+0x58`/`+0x54` are `Line`/`TextPos`, and the class's own text says where that line is
        if str(row["dword_58"]) not in ("", "4294967295") and str(row["dword_54"]) not in ("", "4294967295"):
            row["line_src"] = source_position(tree, r["class"], int(row["dword_58"]), int(row["dword_54"]))
        # the mask's bits against the index spaces the packages carry, and the residue's three readings
        tables = class_tables(dump)
        chain = chain_functions(tables, pkgname, r["class"])
        row["chain_len"] = len(chain)
        if got.get("probe_mask", "") != "":
            m = int(got["probe_mask"])
            if m:
                names, _ = mask_names(m, [n for n, _ in chain])
                own, _ = mask_names(m, [n for n, _ in tables["funcs"].get((pkgname, r["class"]), [])])
                row["probe_bit_max"] = max(b for b in range(64) if m >> b & 1)
                row["probe_named"] = len(names)
                row["probe_names"] = " ".join(names)
                row["probe_own_names"] = " ".join(own)
        if str(row.get("residue_len", "")) not in ("", None) and r.get("group_start"):
            row.update(residue_readings(data, head - int(row["residue_len"]), int(r["group_start"]), head))
        # the array at the *field list's* end -- the head the writer puts there, independent of the anchor
        walk = head - int(row["residue_len"] or 0) + max(0, int(got.get("ends") or 0))
        if r.get("block_start") and got.get("status", "").startswith(("close", "ends")):
            row.update(array_at(data, walk, int(r["block_start"]), len(pkg.exports), len(pkg.imports),
                                len(pkg.names)))
        # controls: the same grammar one byte later, that walk's name checked against the export table, and the
        # same-length window at the array's own head
        shifted = parse_fields(front[1:])
        row["ctl_shift"] = int(shifted["status"] == "close")
        row["ctl_shift_name"] = int(shifted["status"] == "close" and shifted["name"] == exp["name"])
        row["ctl_head"] = int(parse_fields(data[head:head + max(len(front), 1)])["status"] == "close")
        row["ctl_offsets"] = sum(1 for o in range(1, len(front)) if parse_fields(front[o:])["status"] == "close")
    return out


def grammar_sweep(args):
    rows = anchor_rows()
    by_pkg = collections.defaultdict(list)
    for r in rows:
        by_pkg[r["package"]].append(r)
    out = []
    for pkgname in sorted(by_pkg):
        fields_package(pkgname, by_pkg[pkgname], args.dump, out, getattr(args, "lines", None))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, FIELDS_ARTIFACT)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS_COLUMNS)
            w.writeheader()
            w.writerows(out)
        print("wrote %s: %d rows" % (path, len(out)))
    report_fields(out, getattr(args, "lines", None))
    return 0


def _share(rows, key, pred):
    return sum(1 for r in rows if r[key] not in ("", None) and pred(r[key]))


def report_fields(rows, tree=None):
    rows = [r for r in rows if r.get("status")]
    if not rows:
        print("no front rows")
        return
    n = len(rows)
    status = collections.Counter(r["status"] for r in rows)
    print("fronts read in the writer's order: %d" % n)
    print("the walk ends on the array's head: %d (%.1f%%); statuses %s"
          % (status.get("close", 0), _pct(status.get("close", 0), n), status.most_common(5)))
    print("the decoded name is the class's own export name: %d (%.1f%%)"
          % (_share(rows, "name_matches", lambda v: int(v) == 1),
             _pct(_share(rows, "name_matches", lambda v: int(v) == 1), n)))
    closed = [r for r in rows if r["status"] == "close"]
    print("on the %d closing rows:" % len(closed))
    for label, key, want in (("`+0x5c` = 0", "dword_5c", "0"), ("`+0x58` = -1", "dword_58", "4294967295"),
                             ("`+0x54` = -1", "dword_54", "4294967295"), ("script length = 0", "script_len", "0"),
                             ("`+0x88` = eight `0xff`", "span_88", "ffffffffffffffff"),
                             ("`+0x94` = two `0xff`", "span_94", "ffff"),
                             ("`+0x90` = 0", "dword_90", "0"),
                             ("`+0x4a0`..`+0x4ac` = sixteen zero bytes", "span_tail", "00" * TAIL_DWORDS)):
        got = sum(1 for r in closed if str(r[key]) == want)
        print("  %-34s %d of %d" % (label, got, len(closed)))
    flags = collections.Counter(r["flags"] for r in closed)
    with_bits = sum(c for v, c in flags.items() if int(v) & 0x12 == 0x12)
    print("  the flags dword carries both compiler bits (0x12): %d of %d, %d distinct values"
          % (with_bits, len(closed), len(flags)))
    print("  the commonest flags: %s" % [(hex(int(k)), v) for k, v in flags.most_common(6)])
    xvals = collections.Counter(str(r["x"]) for r in closed)
    xw = collections.Counter(int(r["x_len"]) for r in closed if r["x_len"] != "")
    print("  the leading compact: width %s; null on %d of %d, %d distinct values"
          % (xw.most_common(4), xvals.get("0", 0), len(closed), len(xvals)))
    # the 22 bytes are `UState`'s four fields, in `UState::Serialize`'s order
    masks = [int(r["probe_mask"]) for r in closed if str(r.get("probe_mask", "")) != ""]
    ones = str((1 << 64) - 1)
    print("  the 22 bytes are `UState`'s four fields: `ProbeMask` (%d distinct, zero on %d), `IgnoreMask`"
          " (all ones on %d of %d), `LabelTableOffset` (`0xffff` on %d of %d), `StateFlags` (zero on %d of %d)"
          % (len(set(masks)), sum(1 for m in masks if m == 0),
             sum(1 for r in closed if str(r.get("ignore_mask", "")) == ones), len(closed),
             sum(1 for r in closed if str(r.get("label_offset", "")) == str(0xffff)), len(closed),
             sum(1 for r in closed if str(r.get("state_flags", "")) == "0"), len(closed)))
    print("  `ProbeMask`'s commonest values: %s"
          % [(hex(m), n) for m, n in collections.Counter(masks).most_common(5)])
    fam = collections.defaultdict(list)
    for r in closed:
        if str(r.get("decl_super", "")) != "":
            fam[(r["package"], r["decl_super"])].append(int(r["probe_mask"]))
    multi = [v for v in fam.values() if len(v) > 1]
    same = sum(collections.Counter(v).most_common(1)[0][1] for v in multi)
    print("  the mask is the family's: %d of %d rows in the %d families that declare the same `extends` carry their"
          " family's modal mask (%d distinct masks over %d rows)"
          % (same, sum(len(v) for v in multi), len(multi), len(set(masks)), len(masks)))
    print("  %d set bits land at or beyond the class's own `Function` exports, which is how empty that list is (0 to"
          " %d declarations, %d in all) and not a statement about inheritance; the mask's width is below"
          % (sum(int(r["probe_beyond"]) for r in closed if str(r.get("probe_beyond", "")) != ""),
             max(int(r["own_functions"]) for r in closed if str(r.get("own_functions", "")) != ""),
             sum(int(r["own_functions"]) for r in closed if str(r.get("own_functions", "")) != "")))
    print("controls: the same walk one byte later closes %d (naming the class %d); at the array's head %d;"
          % (sum(int(r["ctl_shift"]) for r in rows), sum(int(r["ctl_shift_name"]) for r in rows),
             sum(int(r["ctl_head"]) for r in rows)))
    print("  rows with no other closing offset in the front: %d of %d (other offsets close on %d rows, max %d)"
          % (sum(1 for r in rows if int(r["ctl_offsets"]) == 0), len(rows),
             sum(1 for r in rows if int(r["ctl_offsets"]) > 0), max(int(r["ctl_offsets"]) for r in rows)))
    namew = collections.Counter(int(r["name_len"]) for r in closed if r["name_len"] != "")
    print("the name compact's width: %s" % namew.most_common(4))
    # the compact is `Children`: a class-owned export, or null where the class owns nothing but its script buffer
    kids = [r for r in closed if str(r.get("child_owner", "")) != ""]
    own = [r for r in kids if str(r["child_owner"]) == "1"]
    kinds = collections.Counter(r["child_kind"] for r in own)
    print("the leading compact is `Children`: %d of %d non-null and every one an export whose Outer is the class;"
          % (len(own), len(closed)))
    print("  its kinds %s; the %d rows that read null own no field export at all on %d"
          % (kinds.most_common(6), sum(1 for r in kids if str(r["child_owner"]) == "0"),
             sum(1 for r in kids if str(r["child_owner"]) == "0" and str(r.get("owned", "1")) == "0")))
    # `+0x58`/`+0x54` are `Line`/`TextPos`
    pairs = [r for r in rows if str(r["dword_58"]) not in ("", "4294967295")
             and str(r["dword_54"]) not in ("", "4294967295")]
    checked = [r for r in pairs if str(r.get("line_src", "")) != ""]
    print("the pair at `+0x58`/`+0x54` is `Line`/`TextPos`: %d of %d rows carry one; against the class text %d of %d"
          " name the body's `{` at exactly that character (%d of %d read `-1`/`-1`)"
          % (len(pairs), len(rows), sum(1 for r in checked if int(r["line_src"]) == 1), len(checked),
             sum(1 for r in rows if str(r["dword_58"]) == "4294967295"), len(rows)))
    # the rows the grammar does not close are two named populations
    nonclose = [r for r in rows if r["status"] != "close"]
    scripts = [r for r in nonclose if str(r["script_len"]) not in ("", "0")]
    residues = collections.Counter(int(r["residue_len"]) for r in nonclose if str(r.get("residue_len", "")) != "")
    print("the %d rows that do not close: %d declare a non-empty script region (the only ones in the corpus) and %d"
          " carry a residue the field list does not name, by length %s"
          % (len(nonclose), len(scripts), len(nonclose) - len(scripts), sorted(residues.items())))
    short = [r for r in nonclose if str(r.get("residue_len", "")) != ""]
    print("  the byte the anchor's head opens on, on the %d short rows: %s"
          % (len(short), collections.Counter(r.get("head_byte", "") for r in short).most_common(4)))
    # which of the record's variable-width values the residue could be in: the two ground truths settle it,
    # because a field wider by one to three bytes *before* the flags carries the flags with it
    named = sum(1 for r in short if str(r.get("name_matches", "")) == "1")
    stamped = sum(1 for r in short if str(r.get("flags_stamp", "")) == "1")
    print("  on those %d rows the FriendlyName is the class's own export index on %d and the flags dword at"
          " the walked offset carries 0x12 on %d, so `Children`, `FriendlyName` and the script are all the"
          " widths the walk reads -- a residue in any of them would move the flags -- and the bytes sit after"
          " `+0x4ac`, where `UClass::Serialize` writes nothing before the array"
          % (len(short), named, stamped))
    over = [int(r["res_array_end"]) - (int(r["head"]) + int(r["res_to_group"]))
            for r in short if str(r.get("res_array_end", "")) != ""]
    print("  read as the record array's own head (a compact count then at least %d bytes per element) the residue"
          " ends %d to %d bytes past the group's start on %d of %d rows%s"
          % (ELEMENT_MIN, min(over) if over else 0, max(over) if over else 0, sum(1 for x in over if x > 0),
             len(short), "" if over else " (no row reads as a count)"))
    ends = [int(r["res_end"]) for r in short if str(r.get("res_end", "")) != ""]
    ctl = [int(r["res_ctl_end"]) for r in short if str(r.get("res_ctl_end", "")) != ""]
    print("  a run of whole compact values from the residue's first byte ends %s away from the anchor's head,"
          " against %s for the same-length window one window earlier"
          % (collections.Counter(ends).most_common(4), collections.Counter(ctl).most_common(4)))
    # the mask's index space
    masks = [r for r in closed if str(r.get("probe_mask", "")) != ""]
    nz = [r for r in masks if int(r["probe_mask"])]
    tops = [int(r["probe_bit_max"]) for r in nz if str(r.get("probe_bit_max", "")) != ""]
    lens = sorted(int(r["chain_len"]) for r in nz if str(r.get("chain_len", "")) != "")
    if tops and lens:
        named = sum(int(r["probe_named"]) for r in nz if str(r.get("probe_named", "")) != "")
        bits = sum(bin(int(r["probe_mask"])).count("1") for r in nz)
        print("`ProbeMask` is at most %d positions wide: no row carries a bit above %d, and its bits name %d of %d"
              " functions in the class's inherited list, which is %d to %d long (own declarations 0 to %d)"
              % (max(tops) + 1, max(tops), named, bits, lens[0], lens[-1],
                 max(int(r["own_functions"]) for r in closed)))
        counts = collections.Counter(int(r["probe_mask"]) for r in nz)
        for key, label in (("probe_names", "root-first ancestor chain"), ("probe_own_names", "own declarations")):
            per = collections.defaultdict(set)
            for r in nz:
                per[int(r["probe_mask"])].add(r.get(key, ""))
            rep = [len(v) for k, v in per.items() if counts[k] > 1]
            print("  one name-set per repeated mask value under the %-24s %d of %d (mean %.2f)"
                  % (label + ":", sum(1 for v in rep if v == 1), len(rep),
                     sum(rep) / max(1, len(rep))))
        print("  that is what an inherited value does under any inherited-prefix-first order, so it cannot name a"
              " bit: `FuncMap` arrives at version 160 and this package is 130, so the map is not in the payload")
    if tree:
        print("`ClassFlags` (%d distinct values) against the class's own declaration:"
              % len(set(int(r["flags"]) for r in closed)))
        decls = {}
        for r in closed:
            decls[(r["package"], r["class"])] = declaration(tree, r["package"], r["class"])
        for kw in ("abstract", "transient", "noexport", "placeable", "editinlinenew", "collapsecategories",
                   "exportstructs", "config", "native", "deprecated", "safereplace"):
            has, no = [], []
            for r in closed:
                d = decls.get((r["package"], r["class"]))
                if d is None:
                    continue
                (has if kw in d[2] else no).append(int(r["flags"]))
            if not has:
                continue
            cells = []
            for b in range(32):
                ph = sum(1 for f in has if f >> b & 1) / len(has)
                pn = sum(1 for f in no if f >> b & 1) / len(no) if no else 0.0
                if (ph > 0.95 and pn < 0.05) or (ph < 0.05 and pn > 0.95) or abs(ph - pn) > 0.5:
                    cells.append("bit %d %.0f%% vs %.0f%%" % (b, 100 * ph, 100 * pn))
            print("  %-18s %4d rows: %s" % (kw, len(has), ", ".join(cells) or "no bit separates"))


def fields_one(args):
    if "." in args.cls and not args.package:
        args.package, args.cls = args.cls.split(".", 1)
    rows = [r for r in anchor_rows() if r["package"] == args.package and r["class"] == args.cls]
    if not rows:
        print("no anchored row for %s.%s" % (args.package, args.cls))
        return 2
    for r in fields_package(args.package, rows, args.dump, [], getattr(args, "lines", None)):
        print("%s.%s front %s: %s" % (r["package"], r["class"], r["front_len"], r["status"]))
        for key in FIELDS_COLUMNS[6:]:
            print("  %-12s %s" % (key, r.get(key)))
    return 0


def report_array(rows):
    """What the array at the field list's end does, over the committed artifact."""
    got = [r for r in rows if r.get("arr_count", "") != ""]
    ok = [r for r in got if r.get("arr_group_ok") == "1"]
    short = [r for r in rows if r.get("residue_len", "") not in ("", "0")]
    widths = collections.Counter(r.get("arr_ref_max", "") for r in got)
    print("%d fronts; the array reads on %d and the record closes from its end on %d (%.1f%%)" % (
        len(rows), len(got), len(ok), 100.0 * len(ok) / len(got) if got else 0.0))
    print("  widest reference per row: %s" % ", ".join(
        "%s byte(s) on %d" % (k, v) for k, v in sorted(widths.items()) if k))
    print("  no walk (the front overruns): %d" % sum(1 for r in rows if r.get("arr_count", "") == ""))
    # the closing group, anchored at the array's end rather than at the locator's start
    walk = [r for r in got if r.get("arr_ref_ok") == "1" and r.get("arr_end", "") != ""]
    grp = [r for r in walk if str(r.get("grp_ok")) == "1"]
    refok = [r for r in grp if str(r.get("grp_ref_ok")) == "1"]
    print("a four-field group parses at the array's end on %d of %d (%.1f%%), carries a negative reference"
          " inside the import table on %d, and ends exactly on the located block start on %d"
          % (len(grp), len(walk), _pct(len(grp), len(walk)), len(refok),
             sum(1 for r in grp if str(r.get("grp_to_block")) == "0")))
    before = [r for r in walk if int(r["arr_to_block"]) > 0]
    at = [r for r in walk if int(r["arr_to_block"]) == 0]
    past = [r for r in walk if int(r["arr_to_block"]) < 0]
    print("  the array ends before the block start on %d rows and the group closes those bytes on %d (%.1f%%)"
          % (len(before), sum(1 for r in before if str(r.get("grp_to_block")) == "0"),
             _pct(sum(1 for r in before if str(r.get("grp_to_block")) == "0"), len(before))))
    print("  at it on %d rows: the group starts there and ends on the payload's terminator (one byte before the"
          " end) on %d, so what those rows miss is the group, which the locator's start sits on"
          % (len(at), sum(1 for r in at if str(r.get("grp_to_payload")) == "1")))
    print("  past it on %d rows (%s): the group starts at the array's end and ends on the payload's terminator"
          " on %d, so the located start is inside the array"
          % (len(past), ", ".join("%s.%s by %s" % (r["package"], r["class"], -int(r["arr_to_block"]))
                                  for r in past),
             sum(1 for r in past if str(r.get("grp_to_payload")) == "1")))
    print("  the null shifts the anchor, not the grammar: the same walk one byte later ends on the block start"
          " on %d rows, one byte before it on %d (of %d)"
          % (sum(1 for r in walk if str(r.get("grp_ctl1")) == "1"),
             sum(1 for r in walk if str(r.get("grp_prev")) == "1"), len(walk)))
    print("  group ends on the payload's terminator on %d rows overall" %
          sum(1 for r in grp if str(r.get("grp_to_payload")) == "1"))
    print("  the %d short fronts: %d close, %d end at the block start, %d elsewhere" % (
        len(short), sum(1 for r in short if r.get("arr_group_ok") == "1"),
        sum(1 for r in short if r.get("arr_group_ok") != "1" and r.get("arr_to_block") in ("0", "1")),
        sum(1 for r in short if r.get("arr_group_ok") != "1" and r.get("arr_to_block") not in ("0", "1"))))
    for r in short:
        print("    %-16s %-24s residue %-3s count %-4s refs %-10s to block %-4s group %s end %s delta %s" % (
            r["package"], r["class"], r["residue_len"], r["arr_count"],
            r["arr_ref_widths"][:10], r["arr_to_block"], r["arr_group_ok"], r.get("grp_end", ""),
            r.get("grp_to_payload", "")))


def self_check():
    """A synthetic payload: a 42-byte prelude, a three-value front, sixteen zeros, then a block."""
    def compact(v):
        assert 0 <= v < 0x40
        return bytes([v])

    prelude = bytes(DOC_OFFSET)
    front = compact(2) + compact(0) + compact(0)
    body = prelude + front + bytes(TAIL_BYTES) + b"\x01\x02\x03"
    names = 8
    got = score(body[DOC_OFFSET:DOC_OFFSET + 3], names, 4, 2, {"Foo"}, lambda i: ["None", "Foo"][i] if i < 2 else "Name%d" % i)
    assert got["values"] == "2 0 0", got
    assert got["all_single_byte"] == 1 and got["names_resolved"] == 1, got
    assert got["declared_first"] == 0, got          # index 2 does not resolve
    assert got["refs_in_tables"] == 3, got          # 2 is an export, 0 is null, 0 is null
    # a window whose first value is the declared property, and one whose value needs two bytes
    got2 = score(b"\x01\x00\x00", names, 4, 2, {"Foo"}, lambda i: ["None", "Foo"][i] if i < 2 else "Name%d" % i)
    assert got2["declared_first"] == 1, got2
    assert score(b"\x40\x01", names, 4, 2, set(), lambda i: "")["all_single_byte"] == 0
    assert score(b"", names, 4, 2, set(), lambda i: "")["values"] == ""
    # a window that runs off the end is refused rather than guessed
    assert score(b"\x40", names, 4, 2, set(), lambda i: "")["values"] == ""
    # the writer-order grammar: one compact, the FriendlyName, then the fields the two bodies name
    tail = bytes(4) + b"\xff" * 8 + bytes(4) + bytes(8) + b"\xff" * 8 + b"\xff\xff" + bytes(4) \
        + (0x12).to_bytes(4, "little") + bytes(TAIL_DWORDS)
    front = compact(0) + compact(1) + tail
    got = parse_fields(front)
    assert got["status"] == "close", got
    assert (got["x"], got["name"], got["flags"]) == (0, 1, 0x12), got
    assert got["span_tail"] == "00" * TAIL_DWORDS and got["span_88"] == "ff" * 8, got
    # one byte long is an overshoot, one byte short is a refusal, and the same walk one byte late never closes
    assert parse_fields(front + b"\x00")["status"] == "ends-1", parse_fields(front + b"\x00")
    assert parse_fields(front[:-1])["status"].startswith("overruns")
    assert parse_fields(front[1:])["status"] != "close"
    # a script length that walks off the front is refused rather than read past it
    bad = compact(0) + compact(1) + bytes(4) + b"\xff" * 8 + (900).to_bytes(4, "little")
    assert "overruns" in parse_fields(bad)["status"], parse_fields(bad)
    # what the fixed field list leaves in front of the head is a residue, reported with its bytes
    extra = parse_fields(front + b"\x06\x44")
    assert extra["status"] == "ends-2", extra
    assert (extra["residue_len"], extra["residue_hex"]) == (2, "0644"), extra
    assert parse_fields(front)["residue_len"] == "", parse_fields(front)
    # the 22 bytes are `UState`'s four fields in the payload's own order
    st = (bytes(4) + bytes(8) + bytes(4) + (0x800040).to_bytes(8, "little") + b"\xff" * 8 + b"\xff\xff"
          + bytes(4) + (0x12).to_bytes(4, "little") + bytes(TAIL_DWORDS))
    got = parse_fields(compact(0) + compact(1) + st)
    assert got["status"] == "close", got
    assert (got["probe_mask"], got["ignore_mask"], got["label_offset"], got["state_flags"]) == \
        (0x800040, 0xffffffffffffffff, 0xffff, 0), got
    assert (got["x"], got["name"], got["flags"]) == (0, 1, 0x12), got
    assert got["flags_stamp"] == 1, got                    # 0x12 is the stamp
    assert parse_fields(compact(0) + compact(1) + bytes(4) + b"\xff" * 8 + bytes(4) + bytes(8)
                       + b"\xff" * 8 + b"\xff\xff" + bytes(4) + bytes(4) + bytes(TAIL_DWORDS))["flags_stamp"] == 0
    # the declaration names the `ClassFlags` bits: `abstract`, `transient`, `noexport`, `config(...)` are keywords,
    # the class name is not, and `extends` names the family the mask repeats in
    assert declaration_of("class Foo extends Bar abstract config(Engine);") == ("Foo", "Bar", {"abstract", "config"})
    assert declaration_of("class Plain extends Object;") == ("Plain", "Object", set())
    text = "class Foo extends Bar" + chr(10) + chr(9) + "native" + chr(10) + chr(9) + "// abstract //TODO"
    assert declaration_of(text + chr(10) + chr(9) + ";") == ("Foo", "Bar", {"native"})
    assert declaration_of("// no declaration here\n") is None
    # `TextPos` is the 1-based character position of `Line` in a text whose newlines are two bytes
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        body = b"class Foo extends Bar\r\n{\r\ntext\r\n}\r\n"
        with open(os.path.join(d, "Foo.uc"), "wb") as fh:
            fh.write(body)
        at = len(b"class Foo extends Bar\r\n") + 1
        assert source_position(d, "Foo", 2, at) == 1, (at,)
        assert source_position(d, "Foo", 2, at - 1) == 0          # one character early is not the line's start
        assert source_position(d, "Foo", 3, at) == 0              # a line that is not the body's `{`
        assert source_position(d, "Nope", 2, at) == ""            # no text: not a zero
        assert source_position("", "Foo", 2, at) == ""
        assert source_position(d, "Foo", 0, at) == 0
    finally:
        shutil.rmtree(d)
    # the mask's bits against a list: a bit past the list is counted, not named
    assert mask_names(0b1010, ["a", "b", "c", "d"]) == (["b", "d"], 0), mask_names(0b1010, ["a", "b", "c", "d"])
    assert mask_names(0b101, ["a"]) == (["a"], 1), mask_names(0b101, ["a"])
    # the ancestor chain is root first and its functions follow it; a package the chain leaves out is not a class
    tab = {"super": {("P", "A"): "O", ("P", "B"): "A", ("P", "O"): ""},
           "exports": {("P", "O"): 1, ("P", "A"): 2, ("P", "B"): 3},
           "funcs": {("P", "O"): [("Of", 1)], ("P", "A"): [("Af", 4)], ("P", "B"): [("Bf", 5), ("Bg", 6)]},
           "imports": {}, "byclass": {"O": ["P"], "A": ["P"], "B": ["P"]}, "order": {"P": 0}}
    assert [k[1] for k in ancestor_chain(tab, "P", "B")] == ["O", "A", "B"], ancestor_chain(tab, "P", "B")
    assert chain_functions(tab, "P", "B") == [("Of", "P"), ("Af", "P"), ("Bf", "P"), ("Bg", "P")]
    assert mask_names(0b1001, [n for n, _ in chain_functions(tab, "P", "B")]) == (["Of", "Bg"], 0)
    assert resolve_class(tab, "Nope", "P") is None
    # the residue's three readings: a count of 3 needs 9 bytes an element, so 18 available refutes the array head;
    # the same bytes do read as whole compacts ending on the head, and a lone continuation byte does not
    got = residue_readings(bytes([3, 0x52, 0x91, 2]) + bytes(18), 0, 21, 3)
    assert (got["res_to_group"], got["res_array_end"], got["res_names_end"]) == (18, 28, 4), got
    assert got["res_end"] == 1, got          # 0x52 0x91 2 is one value, so the run ends one byte past the head
    got = residue_readings(bytes([0x11, 2]) + bytes(18), 0, 19, 1)
    assert got["res_end"] == 0, got          # a one-byte value (bit 6 clear) ends exactly on the head
    got = residue_readings(bytes([0x51, 2]) + bytes(18), 0, 19, 1)
    assert got["res_end"] == 1, got          # bit 6 set: it takes the head's byte as its continuation
    got = residue_readings(bytes([6, 0x44, 2]) + bytes(18), 0, 20, 2)
    assert (got["res_array_end"], got["res_end"]) == (1 + 54, 1), got
    # the record array at the field list's end: a one-byte count, a two-byte count, a three-byte reference,
    # a reference outside the tables, and the closing group (`names, reference, config name, list`)
    def group(ok=True):
        return bytes([0]) + (bytes([1]) if ok else bytes([5])) + bytes([0]) + bytes([0])
    one = bytes([2]) + bytes([1]) + bytes(8) + bytes([2]) + bytes(8) + group()
    got = array_at(one, 0, len(one), 4, 2, 8)
    assert (got["arr_count"], got["arr_ref_widths"], got["arr_end"], got["arr_to_block"]) == \
        (2, "1+1", len(one) - 4, 4), got
    assert got["arr_group_ok"] == 1, got
    two = bytes([0x4f, 0x02]) + bytes([1]) + bytes(8) + group()
    got = array_at(two, 0, len(two), 4, 2, 8)
    assert got["arr_count"] == 143, got        # a count of 64 or more needs two bytes
    assert got["arr_ref_ok"] == 0, got         # and the 143 elements are not there: refused, not guessed
    wide = bytes([1]) + bytes([0x67, 0x8c, 0x02]) + bytes(8) + group()
    got = array_at(wide, 0, len(wide), 40000, 2, 8)   # 0x67 0x8c 0x02 is export 17,490
    assert (got["arr_count"], got["arr_ref_widths"], got["arr_ref_max"], got["arr_ref_ok"]) == (1, "3", 3, 1), got
    outside = bytes([1]) + bytes([0x7f]) + bytes(8) + group()
    got = array_at(outside, 0, len(outside), 4, 2, 8)
    assert (got["arr_ref_ok"], got["arr_group_ok"]) == (0, 0), got
    # a group that does not end on the block is not a close
    got = array_at(one[:-1], 0, len(one) - 1, 4, 2, 8)
    assert got["arr_group_ok"] == 0, got
    # the closing group starts at the array's end: a names array, a negative import reference, a name, an empty
    # list; the free walk finds it without a boundary, the anchored parse agrees where the boundary is known
    def free_group(ref=0x82):
        return bytes([1]) + bytes([2]) + bytes([ref]) + bytes([0]) + bytes([0])
    gap = bytes([1]) + bytes([1]) + bytes(8)              # one element: reference 1, two dwords
    body = gap + free_group()
    got = array_at(body, 0, len(body), 4, 2, 8)
    assert (got["arr_count"], got["arr_end"], got["arr_payload"]) == (1, 10, 5), got
    assert (got["grp_ok"], got["grp_end"], got["grp_to_block"], got["grp_to_payload"]) == (1, 15, 0, 0), got
    assert (got["grp_names"], got["grp_ref"], got["grp_ref_ok"]) == (1, -2, 1), got
    assert got["arr_group_ok"] == 1, got
    assert (got["grp_ctl1"], got["grp_prev"]) == (0, 0), got      # the null moves the anchor, and finds nothing
    # the locator starting *on* the group: the anchored parse refuses, the free walk still ends on the payload
    got = array_at(body, 0, 10, 4, 2, 8)
    assert (got["arr_group_ok"], got["grp_ok"], got["grp_to_block"]) == (0, 1, -5), got
    # a group that runs to the payload's terminator, and a reference the import table cannot hold
    got = array_at(body + b"\x00", 0, len(body) + 1, 4, 2, 8)
    assert got["grp_to_payload"] == 1, got
    got = array_at(gap + free_group(0x83), 0, len(gap) + 5, 4, 2, 8)
    assert (got["grp_ok"], got["grp_ref_ok"]) == (1, 0), got
    print("self-check ok: front values, the declared-name reading, a two-byte value and two refusals;")
    print("               the writer-order walk closes on a synthetic front and refuses a short one;")
    print("               a residue is reported with its bytes, and `Line`/`TextPos` is checked against a text;")
    print("               the mask's bits name positions in the ancestor chain, and a residue read as an array")
    print("               head is refuted by its own count's span; a residue's compact run reports where it ends;")
    print("               the array walk reads a one- and a two-byte count, a three-byte reference and refuses one,")
    print("               and the closing group is found at the array's end with no boundary, with the null moved")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="dump root (the directory holding System/)")
    ap.add_argument("--sweep", action="store_true", help="census every gap row")
    ap.add_argument("-o", "--out", help="artifact directory")
    ap.add_argument("--class", dest="cls", help="one class, `Package.Class` or with --package")
    ap.add_argument("--package", default="", help="package of --class")
    ap.add_argument("--report", action="store_true", help="print the committed artifact's tables")
    ap.add_argument("--grammar", action="store_true", help="read every anchored front in the writer's field order")
    ap.add_argument("--lines", metavar="DIR", help="the class text ($WORK/scripts-all): checks `Line`/`TextPos`")
    ap.add_argument("--fields-report", action="store_true", help="print the committed front-fields artifact")
    ap.add_argument("--array-report", action="store_true", help="print the record array read from the field list's end")
    ap.add_argument("--check", action="store_true", help="self-test, no dump")
    args = ap.parse_args()
    if args.check:
        return self_check()
    if args.report:
        with open(os.path.join(ROOT, "inventory", ARTIFACT), newline="", encoding="utf-8") as fh:
            report(list(csv.DictReader(fh)))
        return 0
    if args.array_report:
        with open(os.path.join(ROOT, "inventory", FIELDS_ARTIFACT), newline="", encoding="utf-8") as fh:
            report_array(list(csv.DictReader(fh)))
        return 0
    if args.fields_report:
        with open(os.path.join(ROOT, "inventory", FIELDS_ARTIFACT), newline="", encoding="utf-8") as fh:
            report_fields(list(csv.DictReader(fh)), args.lines)
        return 0
    if not args.dump:
        ap.error("--dump is required (or --check)")
    if args.grammar:
        return fields_one(args) if args.cls else grammar_sweep(args)
    if args.cls:
        return one(args)
    if args.sweep:
        return sweep(args)
    ap.error("pick --sweep, --class or --report")


if __name__ == "__main__":
    sys.exit(main())
