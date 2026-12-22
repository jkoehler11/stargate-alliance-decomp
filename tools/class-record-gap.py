#!/usr/bin/env python3
"""What the gap after the class record's array is made of: a second array, then the name list.

`tools/class-record-element.py` closes 291 records by restarting the writer's own array grammar at the located
array's tail and then walking `UClass::Serialize`'s remaining fields to the defaults start. `docs/NATIVE_VM.md`
(the section *The reader writes nothing between the last field and the defaults*) reads the same bytes as the
`+0x4dc` name array plus the config `FName`, because the field walk's leftover is 20 bytes on 190 classes and
`first_count` is 2 on every one of them -- and says that split is not measured.

This tool measures it, on every class whose array the reader locates (`inventory/class_record_array.csv`), by
decomposing the gap instead of naming its fields:

* **the second array** -- `FUN_0003d900`'s grammar again, started at the located array's own tail: a compact count
  and, per record, one compact reference plus eight raw bytes. Its count, its byte length (`second_len`), whether
  every reference lands inside the package's object tables, and whether its count matches the first array's;
* **the rest** -- the bytes from that array's end to the defaults start, their length and their leading byte;
  read as the writer's *other* array (`TArray_FName_Serialize`: a count and that many *single* compact fields, one `FName`
  each -- `tools/archive-slots.py` measures the archive's name slot writing exactly one index per element) it is
  `list_count` / `list_len` / `list_exact`, and `rest == 0` is a record that carries no list field at all;
* **the config-name reading, side by side** -- the 8 bytes immediately in front of the list are what the "name
  array + 8-byte config `FName`" reading calls the config: two int32s. The artifact carries them (`cfg_a`, `cfg_b`)
  and `cfg_ok` says whether they are *semantically* an `FName` (the first a name index inside the table, the second
  a duplicate counter of at most 64) -- the test the structural split cannot make;
* **which member it is** -- the two arrays' reference lists side by side (`first_refs`, `second_refs`):
  identical lists mean the writer packed one member twice, disjoint ones two members, and `ref_shared`
  counts the values in common; `first_kinds` / `second_kinds` name the class of each referenced object, so
  "a copy" and "a second class-reference list" are different rows rather than different opinions;
* **the reader's own field order** -- the gap re-read as `+0x4dc` names, the config `FName`, then `+0x4f4`
  names (`docs/NATIVE_VM.md`, *Only one call site writes the record array, and its reader stages the second member
  under that call*): `TArray_FName_Serialize` calls the archive's name slot once per element and that slot writes one compact
  index, so all three are one stream of that shape. `nm_exact` says it closes on the defaults start,
  `nm_ctl_exact` how many shifted starts do, and `nm_fits` records the arithmetic bound a name array cannot cross
  (a count plus at most five bytes per element) so a 20-byte middle is not a name array of two whatever it parses as.
  **Where that start is** is a separate question and the tail artifact answers it negatively: on the overlap with
  `inventory/class_tail_run.csv`, `array_end` sits at or before the record's last unit on most rows, so the `nm_*`
  block measures a unit body there -- `tools/class-tail-run.py --report` prints the join, and its group columns are
  the `+0x4dc` / `+0x4f4` counts to quote;
* **the same four fields read where the writer puts them** -- `gr_*`, the gap re-read at the record's closing group
  (`inventory/class_tail_run.csv`'s `last_unit` plus one element body), with `gr_off` recording how far that start
  sits from the census's own tail and `gr_ref_ok` whether the group's reference is inside the package's object
  tables. On the 373 rows that carry a group this read closes on the defaults start on 332 and names 3 or 4 entries
  on 301 of them, where the `nm_*` block at `array_end` closes on none -- so the `nm_*` columns describe a position
  inside the unit stream and the `gr_*` columns describe the record;
* **the control** -- the same array grammar started at each of the next 8 bytes, counting the starts that parse and
  the ones whose end is exactly the defaults start. A grammar that fits the real position and the shifted ones
  about equally describes the arithmetic, not the record.

    python3 tools/class-record-gap.py --dump $SG1_DUMP --sweep -o inventory
    python3 tools/class-record-gap.py --dump $SG1_DUMP --class GamePlay.LavaZone
    python3 tools/class-record-gap.py --report
    python3 tools/class-record-gap.py --check

Reads the packages and two committed artifacts; no boot, no Ghidra, no value decoded and no name published.
"""
import argparse
import collections
import csv
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402

ROOT = os.path.dirname(HERE)
ARTIFACT = "class_record_gap.csv"
SOURCE = "class_record_array.csv"        # the located array: its tail and the defaults start, per class
STATE_BYTES = 22                         # `UState::Serialize`: 8 + 8 + 2 + 4
CLASS_DWORDS = 5                         # the five dwords `UClass::Serialize` writes after `UState`
DOC_OFFSET = STATE_BYTES + 4 * CLASS_DWORDS
TRAILING = 8                             # the reference is compact, the two dwords after it are raw
MAX_COUNT = 4096
MAX_REF = 5
MAX_NUMBER = 64                          # an `FName` duplicate counter; larger is not a name
WINDOW = 8                               # the control's start offsets, 1..8 past the array's tail
TAIL_ARTIFACT = "class_tail_run.csv"     # the record's closing group, located from the other side
GROUP_BODY = 8                           # an element of the writer's array is a reference plus eight raw bytes
COLUMNS = ["package", "class", "payload", "prefix_end", "block_start", "array_end", "gap", "shape",
           "first_count", "second_count", "second_len", "second_widths", "second_refs_ok", "second_zero",
           "ctl_parsed", "ctl_exact", "rest", "rest_lead", "list_count", "list_len", "list_exact",
           "cfg_a", "cfg_b", "cfg_ok",
           "first_refs", "second_refs", "ref_same", "ref_same_set", "ref_shared", "array_same",
           "first_kinds", "second_kinds",
           "nm_mid_count", "nm_mid_len", "nm_cfg_len", "nm_cfg_name", "nm_list_count", "nm_list_len",
           "nm_exact", "nm_ctl_exact", "nm_shape", "nm_mid_rest", "nm_mid_max", "nm_fits",
           "nm_ref", "nm_name", "nm_name_ok", "nm_ref_ok",
           "gr_start", "gr_off", "gr_mid_count", "gr_mid_len", "gr_cfg_len", "gr_cfg_name", "gr_list_count",
           "gr_list_len", "gr_exact", "gr_ctl_exact", "gr_shape", "gr_mid_rest", "gr_mid_max", "gr_fits",
           "gr_ref", "gr_name", "gr_name_ok", "gr_ref_ok"]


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


def walk_array(buf, p):
    """`FUN_0003d900`'s element stream: a compact count, then count x (compact reference, 8 raw bytes)."""
    if p < 0 or p >= len(buf):
        return None
    try:
        count, o = read_index(buf, p)
    except IndexError:
        return None
    if count < 1 or count > MAX_COUNT:
        return None
    refs, widths = [], []
    for _ in range(count):
        if o >= len(buf):
            return None
        try:
            v, e = read_index(buf, o)
        except IndexError:
            return None
        if e - o > MAX_REF or e + TRAILING > len(buf):
            return None
        refs.append(v)
        widths.append(e - o)
        o = e + TRAILING
    return {"count": count, "refs": refs, "widths": widths, "end": o, "len": o - p}


def walk_names(buf, p):
    """`TArray_FName_Serialize`'s file stream: a compact count, then count x ONE compact field per `FName`.

    The writer reserves `count*4` in memory and calls the archive's name slot once per element; that slot
    (`0x38bf0`, the archive vtable's `+0x1c` entry at `0x4d40d0`) converts the element to one index through its
    proxied name table and writes it with `FUN_000637e0`, the compact encoder -- one field of 1-5 bytes, not the
    `(index, number)` pair the earlier reading of this stream assumed (`tools/archive-slots.py`).
    """
    if p < 0 or p >= len(buf):
        return None
    try:
        count, o = read_index(buf, p)
    except IndexError:
        return None
    if count < 0 or count > MAX_COUNT:
        return None
    widths = []
    for _ in range(count):
        if o >= len(buf):
            return None
        try:
            _, e = read_index(buf, o)
        except IndexError:
            return None
        widths.append(e - o)
        o = e
    return {"count": count, "widths": widths, "end": o, "len": o - p}


def empty_gap(prefix):
    """The gap read's columns, all unset: `prefix` is `nm` at the located array's tail, `gr` at the group."""
    p = prefix + "_"
    return {p + "mid_count": "", p + "mid_len": "", p + "cfg_len": "", p + "cfg_name": "",
            p + "list_count": "", p + "list_len": "", p + "exact": 0, p + "ctl_exact": 0, p + "shape": "",
            p + "mid_rest": "", p + "mid_max": "", p + "fits": "",
            p + "ref": "", p + "name": "", p + "name_ok": 0, p + "ref_ok": ""}


def walk_name_gap(data, start, block, nnames, prefix="nm"):
    """The same gap in the reader's own field order: `+0x4dc` names, the config name, then `+0x4f4` names.

    `UClass::Serialize` writes three things between the record array's tail and the defaults buffer, in this order:
    the `+0x4dc` array through `TArray_FName_Serialize`, the config name through two archive slots on adjacent members
    (`+0x18` on `+0x4b0`, then `+0x1c` on `+0x4b4`), and the `+0x4f4` array through the same writer -- and
    `TArray_FName_Serialize`'s file element is ONE compact index per `FName`, so the whole gap is one stream of that shape.
    Closing exactly on the defaults start is what distinguishes this split from the twelve-byte second array the
    same bytes also parse as; the shifted starts are the control, and `<prefix>_fits` is the arithmetic bound.

    **`start` is the question.** The `nm_*` block starts at the located array's tail, which lands inside the
    record's own unit stream on 402 of the 545 rows `inventory/class_tail_run.csv` also carries; the `gr_*` block
    starts at the closing group (`last_unit + GROUP_BODY`), which is where the writer puts it. Reading both is what
    makes the first a measurement of a position rather than of the record.
    """
    p = prefix + "_"
    out = empty_gap(prefix)

    def run(pos, stop):
        mid = walk_names(data, pos)
        if not mid or mid["end"] + 2 > stop:
            return None
        q = mid["end"]
        try:
            ref, q = read_index(data, q)
            number, q = read_index(data, q)
        except IndexError:
            return None
        lst = walk_names(data, q)
        if not lst or lst["end"] != stop:
            return None
        return mid, q - mid["end"], ref, number, lst

    alone = walk_names(data, start)
    if alone and alone["end"] <= block:
        # A name array is a compact count plus at most five bytes per element: that bound is what says whether
        # the middle could be this stream at all, independently of what it parses to.
        out.update({p + "mid_count": alone["count"], p + "mid_len": alone["len"],
                    p + "mid_max": 1 + MAX_REF * alone["count"],
                    p + "fits": int(1 + MAX_REF * alone["count"] >= block - start),
                    p + "mid_rest": block - alone["end"]})
    got = run(start, block)
    if got is None:
        out[p + "shape"] = "open"
    else:
        mid, cfg_len, ref, number, lst = got
        out.update({p + "cfg_len": cfg_len,
                    p + "cfg_name": int(0 <= ref < nnames), p + "list_count": lst["count"],
                    p + "list_len": lst["len"], p + "exact": 1, p + "shape": "names",
                    p + "ref": ref, p + "name": number, p + "name_ok": int(0 <= number < nnames)})
    for q in range(start + 1, start + 1 + WINDOW):
        if run(q, block):
            out[p + "ctl_exact"] += 1
    return out


def kind_of(pkg, v):
    """What one array reference points at: an export's own class, an import's class name, or null."""
    if v == 0:
        return "null"
    if v > 0:
        return pkg.class_name_of(pkg.exports[v - 1]) if v <= len(pkg.exports) else "out-of-range"
    i = -v - 1
    if i < len(pkg.imports):
        return "import:" + pkg.name(pkg.imports[i]["class"])
    return "out-of-range"


def kinds(pkg, refs):
    return "+".join("%s:%d" % kv for kv in sorted(collections.Counter(kind_of(pkg, v) for v in refs).items()))


def split_refs(text):
    return [int(x) for x in text.split("+")] if text else []


def in_tables(v, nimp, nex):
    return v == 0 or (v > 0 and v <= nex) or (v < 0 and -v <= nimp)


def measure(data, prefix_end, block, array_end, nimp, nex, nnames, group_start=None):
    """One class: the gap from the located array's tail, split into a second array and what follows it.

    `group_start` is the record's closing group (`last_unit + GROUP_BODY`, from `inventory/class_tail_run.csv`)
    when that artifact locates one: the same gap is read there too, and `gr_off` says how far it sits from the
    census's own tail, which is the column that names this tool's start as a position.
    """
    row = {"prefix_end": prefix_end, "block_start": block, "array_end": array_end, "gap": block - array_end,
           "shape": "none", "first_count": "", "second_count": "", "second_len": "",
           "second_widths": "", "second_refs_ok": "", "second_zero": "", "ctl_parsed": 0, "ctl_exact": 0,
           "rest": "", "rest_lead": "", "list_count": "", "list_len": "", "list_exact": "",
           "cfg_a": "", "cfg_b": "", "cfg_ok": "",
           "first_refs": "", "second_refs": "", "ref_same": "", "ref_same_set": "", "ref_shared": "",
           "array_same": "", "gr_start": "", "gr_off": ""}
    row.update(empty_gap("gr"))
    first = walk_array(data, prefix_end + DOC_OFFSET)
    if first:
        row["first_count"] = first["count"]
        row["first_refs"] = "+".join(str(v) for v in first["refs"])
    second = walk_array(data, array_end)
    if second and second["end"] <= block:
        row.update({"shape": "second", "second_count": second["count"], "second_len": second["len"],
                    "second_widths": "+".join(str(w) for w in second["widths"]),
                    "second_refs_ok": int(all(in_tables(v, nimp, nex) for v in second["refs"])),
                    "second_zero": int(not any(second["refs"])),
                    "second_refs": "+".join(str(v) for v in second["refs"])})
        p = second["end"]
        if first:
            # Identical lists mean the writer packed the same member twice; disjoint ones mean two members.
            row["ref_same"] = int(first["refs"] == second["refs"])
            row["ref_same_set"] = int(collections.Counter(first["refs"]) == collections.Counter(second["refs"]))
            row["ref_shared"] = sum((collections.Counter(first["refs"])
                                     & collections.Counter(second["refs"])).values())
            row["array_same"] = int(data[prefix_end + DOC_OFFSET:first["end"]]
                                    == data[array_end:second["end"]])
    else:
        p = array_end
        if walk_array(data, array_end) or walk_names(data, array_end):
            row["shape"] = "list-only"
    rest = block - p
    row["rest"] = rest
    if 0 <= rest and p < len(data):
        row["rest_lead"] = data[p]
    names = walk_names(data, p)
    if names and names["end"] <= block:
        row.update({"list_count": names["count"], "list_len": names["len"],
                    "list_exact": int(names["end"] == block)})
    # The competing reading: the 8 bytes in front of the list are the config FName, two int32s.
    if rest > 0:
        start = block - rest - 8
        if array_end <= start and start + 8 <= len(data):
            a = int.from_bytes(data[start:start + 4], "little", signed=True)
            b = int.from_bytes(data[start + 4:start + 8], "little", signed=True)
            row["cfg_a"], row["cfg_b"] = a, b
            row["cfg_ok"] = int(0 <= a < nnames and 0 <= b <= MAX_NUMBER)
    row.update(walk_name_gap(data, array_end, block, nnames))
    if row["nm_ref"] != "":
        row["nm_ref_ok"] = int(in_tables(row["nm_ref"], nimp, nex))
    if group_start is not None and 0 <= group_start < block:
        row.update(walk_name_gap(data, group_start, block, nnames, "gr"))
        row["gr_start"] = group_start
        row["gr_off"] = group_start - array_end
        if row["gr_ref"] != "":
            row["gr_ref_ok"] = int(in_tables(row["gr_ref"], nimp, nex))
    for q in range(array_end + 1, array_end + 1 + WINDOW):
        got = walk_array(data, q)
        if not got:
            continue
        row["ctl_parsed"] += 1
        if got["end"] == block:
            row["ctl_exact"] += 1
    return row


def payload(pkg, cls):
    for exp in pkg.exports:
        if pkg.class_name_of(exp) == "Class" and pkg.name(exp["name"]) == cls:
            return pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
    return None


def read_source(path=None):
    """The located array's own measurement: (package, class) -> (prefix_end, block_start, array_end)."""
    path = path or os.path.join(ROOT, "inventory", SOURCE)
    prefixes = {}
    with open(os.path.join(ROOT, "inventory", "class_prefixes.csv"), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["prefix_end"] and r["block_start"]:
                prefixes[(r["package"], r["class"])] = (int(r["prefix_end"]), int(r["block_start"]))
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = (r["package"], r["class"])
            if key not in prefixes or not r["array_end"]:
                continue
            prefix_end, block = prefixes[key]
            try:
                out[key] = (prefix_end, block, int(r["array_end"]))
            except ValueError:
                continue
    return out


def read_group_starts(path=None):
    """Where the record's closing group starts, per class: the tail artifact's `last_unit` plus its element body.

    `inventory/class_tail_run.csv` locates the run from the defaults start backwards, so `last_unit` is the last
    element of `FUN_0003d900`'s array and the group `UClass::Serialize` writes after it begins one element body
    later. Rows the artifact does not carry keep no group and their `gr_*` block stays unset.
    """
    path = path or os.path.join(ROOT, "inventory", TAIL_ARTIFACT)
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("last_unit") and r.get("block_start"):
                try:
                    out[(r["package"], r["class"])] = int(r["last_unit"]) + GROUP_BODY
                except ValueError:
                    continue
    return out


def sweep(args):
    located = read_source()
    groups = read_group_starts()
    rows = []
    for fn in sorted(os.listdir(os.path.join(args.dump, "System"))):
        if not fn.endswith(".u"):
            continue
        pkg = Package(os.path.join(args.dump, "System", fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        name = fn[:-2]
        for exp in pkg.exports:
            if pkg.class_name_of(exp) != "Class":
                continue
            key = (name, pkg.name(exp["name"]))
            if key not in located:
                continue
            prefix_end, block, array_end = located[key]
            data = payload(pkg, key[1])
            if data is None:
                continue
            row = {"package": name, "class": key[1], "payload": len(data)}
            row.update(measure(data, prefix_end, block, array_end, len(pkg.imports), len(pkg.exports),
                               len(pkg.names), groups.get(key)))
            if row["first_refs"]:
                row["first_kinds"] = kinds(pkg, split_refs(row["first_refs"]))
            if row["second_refs"]:
                row["second_kinds"] = kinds(pkg, split_refs(row["second_refs"]))
            rows.append(row)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, ARTIFACT)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        print("wrote %s: %d rows" % (path, len(rows)))
    report(rows)
    return 0


def _int(rows, key):
    return [int(r[key]) for r in rows if r[key] not in ("", None)]


def _median(rows, key):
    vals = _int(rows, key)
    return statistics.median(vals) if vals else 0


def report(rows):
    rows = [r for r in rows if r.get("block_start") not in ("", "0", 0)]
    for r in rows:
        for k in ("gap", "array_end", "block_start", "first_count", "second_count", "second_len",
                  "second_refs_ok", "second_zero", "ctl_parsed", "ctl_exact", "rest", "rest_lead",
                  "list_count", "list_len", "list_exact", "cfg_a", "cfg_b", "cfg_ok",
                  "ref_same", "ref_same_set", "ref_shared", "array_same",
                  "nm_exact", "nm_ctl_exact", "nm_fits", "nm_cfg_name", "nm_mid_count", "nm_mid_len",
                  "gr_start", "gr_off", "gr_mid_count", "gr_mid_len", "gr_cfg_name", "gr_list_count",
                  "gr_exact", "gr_ctl_exact", "gr_fits", "gr_ref", "gr_name", "gr_name_ok", "gr_ref_ok",
                  "nm_ref", "nm_name", "nm_name_ok"):
            if r[k] not in ("", None):
                r[k] = int(r[k])
    print("located classes: %d" % len(rows))
    gaps = _int(rows, "gap")
    print("the gap from the array's tail to the defaults start: median %d, mode %s"
          % (statistics.median(gaps), collections.Counter(gaps).most_common(1)))

    second = [r for r in rows if r["shape"] == "second"]
    print("a second array of the writer's grammar at the array's tail: %d of %d (%.1f%%)"
          % (len(second), len(rows), 100.0 * len(second) / len(rows)))
    if second:
        print("  records per array: %s" % collections.Counter(r["second_count"] for r in second).most_common(6))
        print("  byte length: median %d, most common %s"
              % (_median(second, "second_len"),
                 collections.Counter(r["second_len"] for r in second).most_common(4)))
        print("  reference widths (one per record): %s"
              % collections.Counter(r["second_widths"] for r in second).most_common(5))
        both = [r for r in second if r["first_count"] not in ("", None)]
        print("  its count equal to the first array's: %d of %d"
              % (sum(1 for r in both if r["second_count"] == r["first_count"]), len(both)))
        print("  every reference inside the package's object tables: %d of %d"
              % (sum(1 for r in second if r["second_refs_ok"]), len(second)))
        print("  all-null records: %d" % sum(1 for r in second if r["second_zero"]))
        cmp = [r for r in second if r["ref_same"] not in ("", None)]
        print("  its reference list against the first array's: identical %d, same values in another order %d, "
              "sharing one or more values %d, disjoint %d"
              % (sum(1 for r in cmp if r["ref_same"]), sum(1 for r in cmp if r["ref_same_set"]),
                 sum(1 for r in cmp if r["ref_shared"]), sum(1 for r in cmp if r["ref_shared"] == 0)))
        print("  identical bytes over the whole array: %d of %d"
              % (sum(1 for r in cmp if r["array_same"]), len(cmp)))
        for label, key in (("the first array points at", "first_kinds"), ("the second array points at", "second_kinds")):
            total = collections.Counter()
            for r in cmp:
                for part in (r[key] or "").split("+"):
                    if ":" in part:
                        name, n = part.rsplit(":", 1)
                        total[name] += int(n)
            print("  %s: %s" % (label, total.most_common(6)))
    print("no second array parses: %d (a list directly at the tail: %d)"
          % (len(rows) - len(second), sum(1 for r in rows if r["shape"] == "list-only")))
    print("the same grammar started 1..%d bytes later: %d starts parse, %d land on the defaults start"
          % (WINDOW, sum(r["ctl_parsed"] for r in rows if r["ctl_parsed"] not in ("", None)),
             sum(r["ctl_exact"] for r in rows if r["ctl_exact"] not in ("", None))))

    rest = [r for r in rows if r["rest"] not in ("", None)]
    print("the bytes after that array: %s" % collections.Counter(r["rest"] for r in rest).most_common(6))
    print("  no list at all (0 bytes): %d; a single byte: %d (leading byte %s)"
          % (sum(1 for r in rest if r["rest"] == 0), sum(1 for r in rest if r["rest"] == 1),
             collections.Counter(r["rest_lead"] for r in rest if r["rest"] == 1).most_common(4)))
    pairs = [r for r in rest if r["list_exact"] == 1]
    print("  reads as the writer's count-plus-names array and closes exactly: %d of %d (%.1f%%)"
          % (len(pairs), len(rest), 100.0 * len(pairs) / len(rest)))
    if pairs:
        print("  names per list: %s" % collections.Counter(r["list_count"] for r in pairs).most_common(4))

    cfg = [r for r in rest if r["cfg_a"] not in ("", None)]
    if cfg:
        print("the 8 bytes the config-name reading calls a name: first int32 %s"
              % collections.Counter(r["cfg_a"] for r in cfg).most_common(3))
        print("  both int32s an FName (a name index, a counter <= %d): %d of %d"
              % (MAX_NUMBER, sum(1 for r in cfg if r["cfg_ok"]), len(cfg)))
        big = [r["cfg_b"] for r in cfg if not r["cfg_ok"] and r["cfg_b"] not in ("", None)]
        if big:
            print("  the others: median |a| %d, median |b| %d, largest |b| %d"
                  % (statistics.median([abs(r["cfg_a"]) for r in cfg if not r["cfg_ok"]]),
                     statistics.median([abs(b) for b in big]), max(abs(b) for b in big)))
    names = [r for r in rows if r["nm_exact"] not in ("", None)]
    if names:
        exact = sum(1 for r in names if r["nm_exact"] == 1)
        print("the same gap in the reader's field order (+0x4dc names, the config name, +0x4f4 names): "
              "%d of %d close exactly (%.1f%%)"
              % (exact, len(names), 100.0 * exact / len(names)))
        parsed = [r for r in names if r["nm_mid_count"] not in ("", None)]
        print("  the middle alone as a count-plus-names list: %d of %d, count %s, median %d bytes, leaving %s"
              % (len(parsed), len(names),
                 collections.Counter(r["nm_mid_count"] for r in parsed).most_common(4),
                 _median(parsed, "nm_mid_len"), collections.Counter(r["nm_mid_rest"] for r in parsed).most_common(4)))
        print("  a name array of that count can span at most 1 + 5*count bytes; the middle fits on %d of %d"
              % (sum(1 for r in parsed if r["nm_fits"] == 1), len(parsed)))
        two = [r for r in parsed if r["nm_mid_count"] == 2]
        if two:
            print("  middles whose leading count is 2 (the reading this decides): %d, of median %d bytes, and the "
                  "bound allows a name array on %d"
                  % (len(two), _median(two, "gap"), sum(1 for r in two if r["nm_fits"] == 1)))
        print("  the second name array closes on %d; the config's first field is a name index on %d"
              % (sum(1 for r in names if r["nm_list_count"] not in ("", None)),
                 sum(1 for r in names if r["nm_cfg_name"] == 1)))
        print("  the control at 1..%d bytes later closes on %d"
              % (WINDOW, sum(int(r["nm_ctl_exact"] or 0) for r in names)))
        tail = os.path.join(ROOT, "inventory", "class_tail_run.csv")
        if os.path.exists(tail):
            at = {(r["package"], r["class"]): r for r in csv.DictReader(open(tail, newline=""))}
            over = [r for r in names if r["array_end"] and (r["package"], r["class"]) in at
                    and at[(r["package"], r["class"])]["last_unit"]]
            before = [r for r in over
                      if int(r["array_end"]) <= int(at[(r["package"], r["class"])]["last_unit"])]
            print("  where this tool starts: `array_end` is at or before the record's last unit on %d of the %d "
                  "rows the tail artifact also carries -- read class-tail-run.py --report before quoting these"
                  % (len(before), len(over)))

    joined = [r for r in rows if r["gr_mid_count"] not in ("", None)]
    if joined:
        tail = os.path.join(ROOT, "inventory", TAIL_ARTIFACT)
        at = {}
        if os.path.exists(tail):
            with open(tail, newline="", encoding="utf-8") as fh:
                at = {(r["package"], r["class"]): r for r in csv.DictReader(fh)}
        print("read where the writer puts it (`last_unit + %d`, %s): %d of %d rows"
              % (GROUP_BODY, TAIL_ARTIFACT, len(joined), len(rows)))
        print("  the +0x4dc count %s; it closes on the defaults start on %d"
              % (collections.Counter(r["gr_mid_count"] for r in joined).most_common(5),
                 sum(1 for r in joined if r["gr_exact"] == 1)))
        refs = [r for r in joined if r["gr_ref"] != ""]
        print("  the config name (the group's second field) inside the name table on %d; the reference "
              "(its first) inside the object tables on %d of %d parses, negative on %d"
              % (sum(1 for r in joined if r["gr_name_ok"] == 1), sum(1 for r in refs if r["gr_ref_ok"] == 1),
                 len(refs), sum(1 for r in refs if r["gr_ref"] < 0)))
        print("  the +0x4f4 list %s" % (collections.Counter(r["gr_list_count"] for r in joined).most_common(4),))
        print("  the census's own start closes on %d of them and calls the middle %s"
              % (sum(1 for r in joined if r["nm_exact"] == 1),
                 collections.Counter(r["nm_mid_count"] for r in joined).most_common(4)))
        print("  the group starts %s bytes after the census's tail"
              % collections.Counter(r["gr_off"] for r in joined).most_common(5))
        same = [r for r in joined if (r["package"], r["class"]) in at
                and at[(r["package"], r["class"])]["names_count"] not in ("", None)]
        if same:
            print("  the same count as the tail artifact's `names_count`: %d of %d (the join's own control)"
                  % (sum(1 for r in same
                         if int(at[(r["package"], r["class"])]["names_count"]) == r["gr_mid_count"]), len(same)))

    twenty = [r for r in rest if r["gap"] == 27]
    if twenty:
        print("the 27-byte gap rows (the field walk's 20-byte leftover plus its 7-byte list): %d, a second array "
              "of median %d bytes and a list of median %d"
              % (len(twenty), _median(twenty, "second_len"), _median(twenty, "list_len")))


def one(args):
    located = read_source()
    key = (args.package, args.cls)
    pkg = Package(os.path.join(args.dump, "System", args.package + ".u"))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    if key not in located:
        print("%s.%s is not a located class" % key)
        return 1
    prefix_end, block, array_end = located[key]
    data = payload(pkg, key[1])
    if data is None:
        print("%s.%s has no payload" % key)
        return 1
    row = {"package": key[0], "class": key[1], "payload": len(data)}
    row.update(measure(data, prefix_end, block, array_end, len(pkg.imports), len(pkg.exports), len(pkg.names),
                       read_group_starts().get(key)))
    print("prefix_end %d, array_end %d, block_start %d, gap %d" % (prefix_end, array_end, block, row["gap"]))
    print("array at the tail: count %s, %s bytes, refs ok %s, all-null %s"
          % (row["second_count"], row["second_len"], row["second_refs_ok"], row["second_zero"]))
    print("after it: %s bytes (leading %s), list count %s len %s exact %s"
          % (row["rest"], row["rest_lead"], row["list_count"], row["list_len"], row["list_exact"]))
    print("config reading: %s, %s -> an FName %s" % (row["cfg_a"], row["cfg_b"], bool(row["cfg_ok"])))
    if row["gr_start"] != "":
        print("the writer's closing group starts at %s (array_end %+d): names count %s, config in range %s, "
              "list count %s, closes exactly %s"
              % (row["gr_start"], row["gr_off"], row["gr_mid_count"], bool(row["gr_cfg_name"]),
                 row["gr_list_count"], bool(row["gr_exact"])))
    print("gap bytes: %s" % data[array_end:block].hex(" "))
    return 0


def self_check():
    """Synthetic record: a 3-record array, then a 2-record array, then a 3-name list closing on the block."""
    def compact(v):
        """The reader above, inverted: bit 7 is the sign, bit 6 means a byte follows."""
        out = bytearray([(abs(v) & 0x3F) | (0x80 if v < 0 else 0)])
        rest = abs(v) >> 6
        if rest:
            out[0] |= 0x40
            while rest:
                b, rest = rest & 0x7F, rest >> 7
                out.append(b | (0x80 if rest else 0))
        return bytes(out)

    data = bytes(2) + bytes(STATE_BYTES + 4 * CLASS_DWORDS)
    prefix_end = 2
    data += compact(3) + (compact(1) + b"\x01\x00\x00\x00" + b"\x02\x00\x00\x00") * 3
    array_end = len(data)
    data += compact(2) + (compact(1) + b"\x01\x00\x00\x00" + b"\x02\x00\x00\x00")
    data += (compact(-3) + b"\x03\x00\x00\x00" + b"\x04\x00\x00\x00")
    data += compact(3) + compact(1) + compact(2) + compact(3)          # three names, one field each
    block = len(data)
    data += b"\xaa\xbb\xcc\xdd" * 4
    row = measure(data, prefix_end, block, array_end, 40, 4000, 100)
    assert row["first_count"] == 3, row
    assert row["gap"] == block - array_end, row
    assert row["shape"] == "second", row
    assert row["second_count"] == 2 and row["second_len"] == 19, row
    assert row["second_refs_ok"] == 1 and row["second_zero"] == 0, row
    assert row["rest"] == 4, row
    assert row["list_count"] == 3 and row["list_exact"] == 1, row
    assert row["ctl_exact"] == 0, "a shifted start must not land on the block: %r" % row
    assert row["ref_same"] == 0 and row["ref_same_set"] == 0 and row["ref_shared"] == 1, row
    assert row["array_same"] == 0 and row["first_refs"] == "1+1+1", row

    # The same array packed twice: identical values in identical order, byte for byte.
    span = data[prefix_end + DOC_OFFSET:array_end]
    body = data[:array_end] + span
    row = measure(body, prefix_end, len(body), array_end, 40, 4000, 100)
    assert row["second_count"] == 3 and row["second_len"] == len(span), row
    assert row["ref_same"] == 1 and row["ref_same_set"] == 1 and row["array_same"] == 1, row
    assert row["ref_shared"] == 3 and row["rest"] == 0, row

    # An empty list is a zero count byte, and the record still closes on it.
    body = data[:block - 4] + compact(0)
    row = measure(body, prefix_end, len(body), array_end, 40, 4000, 100)
    assert row["rest"] == 1 and row["rest_lead"] == 0, row
    assert row["list_count"] == 0 and row["list_exact"] == 1, row

    # The same gap read in the reader's order: names, the config name, names -- and it closes on the block too.
    # Each name is ONE compact field, so a three-name middle is the count plus three bytes, not plus six.
    body = data[:array_end] + (compact(3) + compact(1) + compact(2) + compact(3)
                               + compact(30) + compact(70)
                               + compact(2) + compact(6) + compact(8))
    row = measure(body, prefix_end, len(body), array_end, 40, 4000, 100)
    assert row["nm_exact"] == 1, row
    assert (row["nm_mid_count"], row["nm_mid_len"], row["nm_cfg_len"], row["nm_list_count"]) == (3, 4, 3, 2), row
    assert row["nm_cfg_len"] == 3 and row["nm_cfg_name"] == 1 and row["nm_ctl_exact"] == 0, row

    # The arithmetic bound: a middle whose leading byte says two names cannot span twenty bytes, and the bound
    # says so without any parse succeeding.
    body = data[:array_end] + compact(2) + bytes(18)
    row = measure(body, prefix_end, len(body), array_end, 40, 4000, 100)
    assert (row["nm_mid_count"], row["nm_mid_max"], row["nm_fits"]) == (2, 11, 0), row
    assert row["nm_exact"] == 0, row

    # A record that carries no list field at all.
    body = data[:block - 4]
    row = measure(body, prefix_end, len(body), array_end, 40, 4000, 100)
    assert row["rest"] == 0 and row["list_count"] == "", row
    # The group read: the census's tail lands inside the record's unit stream, and the writer's group start
    # closes on the block. The same bytes therefore answer "no" at the tail and "names" at the group.
    units = compact(2) + (compact(1) + b"\x01\x00\x00\x00" + b"\x02\x00\x00\x00") * 2
    body = data[:2] + bytes(STATE_BYTES + 4 * CLASS_DWORDS) + units
    array_end = len(body)                                                     # the census's own start
    body += compact(1) + b"\x07\x00\x00\x00" + b"\x08\x00\x00\x00"             # one more unit, read as an array
    group = len(body)
    body += compact(3) + compact(1) + compact(2) + compact(3) + compact(30) + compact(70) + compact(0)
    block = len(body)
    body += b"\xaa\xbb\xcc\xdd" * 4
    row = measure(body, 2, block, array_end, 40, 4000, 100, group)
    assert row["gr_start"] == group and row["gr_off"] == group - array_end, row
    assert row["gr_exact"] == 1 and row["gr_mid_count"] == 3 and row["gr_cfg_name"] == 1, row
    assert row["gr_list_count"] == 0 and row["gr_shape"] == "names", row
    assert (row["gr_ref"], row["gr_name"], row["gr_name_ok"], row["gr_ref_ok"]) == (30, 70, 1, 1), row
    assert row["nm_exact"] == 0, "the tail read must not close on the block: %r" % row
    # And with no group located, every `gr_*` column stays unset rather than reading the tail twice.
    row = measure(body, 2, block, array_end, 40, 4000, 100)
    assert row["gr_start"] == "" and row["gr_mid_count"] == "" and row["gr_exact"] == 0, row

    print("self-check ok: a 2-record array of 19 bytes, a 3-name list, an empty list, and no list")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="dump root (the directory holding System/)")
    ap.add_argument("--class", dest="cls", help="one class, with --package")
    ap.add_argument("--package", default="", help="package of --class")
    ap.add_argument("--sweep", action="store_true", help="measure every located class")
    ap.add_argument("-o", "--out", help="artifact directory")
    ap.add_argument("--report", action="store_true", help="print the committed artifact's tables")
    ap.add_argument("--check", action="store_true", help="self-test, no dump")
    args = ap.parse_args()
    if args.check:
        return self_check()
    if args.report:
        path = os.path.join(ROOT, "inventory", ARTIFACT)
        with open(path, newline="", encoding="utf-8") as fh:
            report(list(csv.DictReader(fh)))
        return 0
    if not args.dump:
        ap.error("--dump is required (or --check)")
    if args.cls:
        if "." in args.cls and not args.package:
            args.package, args.cls = args.cls.split(".", 1)
        return one(args)
    if args.sweep:
        return sweep(args)
    ap.error("pick --sweep, --class or --report")


if __name__ == "__main__":
    sys.exit(main())
