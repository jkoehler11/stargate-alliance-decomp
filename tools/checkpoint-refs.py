#!/usr/bin/env python3
"""How a checkpoint's object references resolve: an index into the file's own tables, not a name.

`docs/systems/CHECKPOINTS.md` carried an open question (and `docs/UNKNOWNS.md` U5 with it): 40% of a
checkpoint's property rows are `ObjectProperty`, and *how* one of those values names an object -- by
name, by level index, or through a `PackageCheckInfo`-style table -- was not measured. It is measured
here, from the nine shipped files and nothing else:

* the value is a **compact index into the checkpoint's own object list**, the same `IndexToObject`
  space the package tables use: positive is an export (1-based), negative an import, 0 is `None`;
* therefore no reference names anything outside the file, and the loader has to bind the file's
  exports onto objects that exist in the freshly loaded level. That binding is by **name**: every
  checkpoint export whose name occurs in its mission's `.unr` carries the same class there, and the
  residue is the runtime-spawned classes (`*Ammo`, `FragGrenade`, `*Attachment`, `KarmaParams*`).

Two things about the measurement are worth knowing before reading the numbers:

**The block has to be located, and the value test alone does not locate it.** An export's property
stream starts after whatever native prefix its class writes; `prop-stream.find_block` picks the start
whose block ends at the export's last byte *and* whose checkable values consume their declared widths.
On checkpoints that last clause rejects the true start for one family of blocks (a `Region` struct
whose tagged re-encode fails), and the fallback start then loses two thirds of the tags. The locator
here is instead the class's own declared schema -- `inventory/sgs_schema.csv`, read by `Sg1Tool`/
UELib -- so a candidate start is accepted only when every tag it parses is a `(property, size)` pair
that class is known to carry. With that rule every export of all nine files yields the tag count
UELib reads (19,080 tags, per object identical), which is what makes the reference census below the
whole stream rather than a sample of it.

**Names are compared against the maps because the file carries no level name of its own.** The
`mission` column is the `.unr` whose export names overlap this checkpoint's most -- not the file name,
which is only a description the writer composed.

    python3 tools/checkpoint-refs.py --dump DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 -o inventory
    python3 tools/checkpoint-refs.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-refs.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-refs.py --check          # synthetic, no dump, writes nothing

The same walk also answers the *order* question a rebuilt loader has to respect: for every reference whose
target is an export of the same file, it records whether the target sits before its holder in the export
table (`backward`), after it (`forward`) or is the holder itself, per file and split by whether holder and
target are objects the map already has. A file with no forward reference can be constructed in its own
table order, holder after everything it names; a forward reference means one pass over the table is not
enough. `inventory/checkpoint_order.csv`, block `<!-- generated:checkpoint-order -->`.

`--compare-csv DIR` re-reads the dump and checks the locator object by object against UELib's own per-object
CSVs -- `tools/sgs-dump.sh` writes one `<file>.csv` per checkpoint into `$WORK/sgs` and `make formats` runs
it -- so the claim in the page (every located block is the block UELib reads) is reproducible rather than
asserted. It exits 1 on the first file that disagrees.
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

from ue2pkg import Package  # noqa: E402

FILES_CSV = os.path.join("inventory", "checkpoint_files.csv")
REFS_CSV = os.path.join("inventory", "checkpoint_refs.csv")
SCHEMA_CSV = os.path.join("inventory", "sgs_schema.csv")
ORDER_CSV = os.path.join("inventory", "checkpoint_order.csv")
BLOCK_MARK = ("<!-- generated:checkpoint-refs -->", "<!-- /generated:checkpoint-refs -->")
ORDER_MARK = ("<!-- generated:checkpoint-order -->", "<!-- /generated:checkpoint-order -->")

FILES_COLUMNS = ["file", "mission", "map_exports", "bytes", "names", "imports", "exports",
                 "zero_size_exports", "objects_with_tags", "tags", "object_refs", "refs_export",
                 "refs_import", "refs_null", "names_in_map", "names_in_map_same_class"]
REFS_COLUMNS = ["class", "property", "ref_kind", "target_class", "files", "refs"]
ORDER_COLUMNS = ["file", "scope", "refs", "backward", "forward", "self", "max_span_back", "max_span_forward"]

# `prop-stream.py` has a hyphen in its name, so it is loaded rather than imported; it imports this
# package, and both are imported here rather than at module scope so `--check` never touches a stream.
_PS = None


def ps():
    global _PS
    if _PS is None:
        path = os.path.join(TOOLS, "prop-stream.py")
        spec = importlib.util.spec_from_file_location("prop_stream", path)
        _PS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PS)
    return _PS


# ---------------------------------------------------------------- reading

def read_schema(path):
    """`{class: {(property, size)}}` -- the tags each class is known to carry, from the committed schema."""
    out = collections.defaultdict(set)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[row["class"]].add((row["property"], int(row["size"])))
    return out


def read_index(buf, off):
    """The compact index a property value carries: bit 7 sign, bit 6 more, 6 bits then 7 per byte."""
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


def locate(pkg, cls, data, declared, window=96, flags=None):
    """`(count, start, props)` for the export's property block: the longest start whose tags all resolve
    and whose every `(property, size)` pair the class is declared to carry.

    A start is accepted only when the block also ends exactly at the export's last byte, which is what
    rules out a parse that begins inside a value; the schema clause is what rules out a block that is
    real but belongs to a shorter read of the same bytes. With the export's `flags`, the start of an object that
    has a state frame is read from the frame.
    """
    framed = ps().framed_block(data, pkg, flags)
    if framed:
        return framed
    known = declared.get(cls)
    best = None
    for start in range(0, min(len(data), window)):
        try:
            props, end, reason = ps().read_block(data[start:], pkg, True)
        except Exception:                                   # noqa: BLE001 - a bad start is not an error
            continue
        if reason != "None" or start + end != len(data) or not props:
            continue
        if any(p["name"] == "?" for p in props):
            continue
        if known and not all((p["name"], p["size"]) in known for p in props):
            continue
        if best is None or len(props) > len(best[2]):
            best = (len(props), start, props)
    return best


def classify(pkg, ref):
    """`(kind, target class)` for one reference: `export`, `import`, `null`, or `out-of-range`."""
    if ref == 0:
        return "null", "None"
    if ref > 0:
        if ref <= len(pkg.exports):
            return "export", pkg.class_name_of(pkg.exports[ref - 1])
        return "out-of-range", "?"
    if -ref <= len(pkg.imports):
        return "import", pkg.name(pkg.imports[-ref - 1]["class"])
    return "out-of-range", "?"


def map_tables(dump):
    """`{map stem: (export count, {object name: class})}` for every `.unr` beside the checkpoints."""
    out = {}
    for path in sorted(glob.glob(os.path.join(dump, "Maps", "*.unr"))):
        try:
            pkg = Package(path)
            pkg.read_names()
            pkg.read_imports()
            pkg.read_exports()
        except Exception:                                   # noqa: BLE001 - a map that will not read is skipped
            continue
        out[os.path.basename(path)[:-4]] = (
            len(pkg.exports), {pkg.name(e["name"]): pkg.class_name_of(e) for e in pkg.exports})
    return out


def census(dump, schema_path):
    """Walk the nine shipped checkpoints: one row per file, one row per (class, property, kind, target)."""
    declared = read_schema(schema_path)
    maps = map_tables(dump)
    file_rows, refs, order_rows = [], collections.defaultdict(lambda: {"files": set(), "refs": 0}), []
    for path in sorted(glob.glob(os.path.join(dump, "System", "Profiles", "*", "*.sgs"))):
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        label = os.path.basename(path)
        own = {pkg.name(e["name"]): pkg.class_name_of(e) for e in pkg.exports}
        mission, (map_exports, map_cls) = max(
            maps.items(), key=lambda kv: len(set(own) & set(kv[1][1])))
        counts = collections.Counter()
        # Where a reference sits relative to the object that holds it: a holder may only be constructed
        # after everything it names, so "target index < holder index" for every row is what makes the
        # file's own export order a construction order. `span` is how far back (or forward) it reaches.
        spans = collections.defaultdict(lambda: {"refs": 0, "back": 0, "fwd": 0, "self": 0,
                                                 "back_max": 0, "fwd_max": 0})
        tags = objects = 0
        for e_idx, e in enumerate(pkg.exports):
            if not e["size"]:
                continue
            data = pkg.data[e["offset"]:e["offset"] + e["size"]]
            got = locate(pkg, pkg.class_name_of(e), data, declared, flags=e["flags"])
            if not got:
                continue
            count, start, props = got
            objects += 1
            tags += count
            for p in props:
                if p["type"] != "Object":
                    continue
                ref, _used = read_index(data, start + p["value_offset"])
                kind, target = classify(pkg, ref)
                if kind == "export":
                    holder_name = pkg.name(e["name"])
                    target_name = pkg.name(pkg.exports[ref - 1]["name"])
                    holder_res = holder_name not in map_cls
                    target_res = target_name not in map_cls
                    scope = "residue" if (holder_res and target_res) else \
                            ("in map" if (not holder_res and not target_res) else "mixed")
                    delta = (ref - 1) - e_idx
                    slot = spans[scope]
                    slot["refs"] += 1
                    if delta > 0:
                        slot["fwd"] += 1
                        slot["fwd_max"] = max(slot["fwd_max"], delta)
                    elif delta < 0:
                        slot["back"] += 1
                        slot["back_max"] = max(slot["back_max"], -delta)
                    else:
                        slot["self"] += 1
                key = (pkg.class_name_of(e), p["name"], kind, target)
                refs[key]["files"].add(label)
                refs[key]["refs"] += 1
                counts[kind] += 1
                counts["object"] += 1
        in_map = {n: own[n] for n in own if n in map_cls}
        file_rows.append({
            "file": label,
            "mission": mission,
            "map_exports": map_exports,
            "bytes": os.path.getsize(path),
            "names": len(pkg.names),
            "imports": len(pkg.imports),
            "exports": len(pkg.exports),
            "zero_size_exports": sum(1 for e in pkg.exports if not e["size"]),
            "objects_with_tags": objects,
            "tags": tags,
            "object_refs": counts["object"],
            "refs_export": counts["export"],
            "refs_import": counts["import"],
            "refs_null": counts["null"],
            "names_in_map": len(in_map),
            "names_in_map_same_class": sum(1 for n, c in in_map.items() if map_cls[n] == c),
        })
        for scope in ("residue", "in map", "mixed"):
            slot = spans.get(scope)
            if slot and slot["refs"]:
                order_rows.append({"file": label, "scope": scope, "refs": slot["refs"],
                                   "backward": slot["back"], "forward": slot["fwd"],
                                   "self": slot["self"], "max_span_back": slot["back_max"],
                                   "max_span_forward": slot["fwd_max"]})
    ref_rows = [{"class": cls, "property": prop, "ref_kind": kind, "target_class": target,
                 "files": len(d["files"]), "refs": d["refs"]}
                for (cls, prop, kind, target), d in sorted(refs.items())]
    return file_rows, ref_rows, order_rows


def compare_csv(dump, schema_path, csv_dir):
    """Object-by-object comparison against `sgs-dump.sh`'s per-file CSVs (UELib's own read).

    The CSVs carry one row per property tag, so a per-object count is what can be compared, and it is the
    number that says a located block is the whole block. Returns the number of objects that disagree.
    """
    declared = read_schema(schema_path)
    mismatches = objects = 0
    for path in sorted(glob.glob(os.path.join(dump, "System", "Profiles", "*", "*.sgs"))):
        label = os.path.basename(path)[:-4] + ".csv"
        theirs = collections.Counter()
        with open(os.path.join(csv_dir, label), newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                theirs[(row["class"], row["object"])] += 1
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if not e["size"]:
                continue
            data = pkg.data[e["offset"]:e["offset"] + e["size"]]
            got = locate(pkg, pkg.class_name_of(e), data, declared, flags=e["flags"])
            mine = got[0] if got else 0
            objects += 1
            if mine != theirs.get((pkg.class_name_of(e), pkg.name(e["name"])), 0):
                mismatches += 1
                print("  %s %s.%s: %d located, %d in the CSV"
                      % (os.path.basename(path), pkg.class_name_of(e), pkg.name(e["name"]), mine,
                         theirs.get((pkg.class_name_of(e), pkg.name(e["name"])), 0)))
    print("%d objects compared against %s, %d disagree" % (objects, csv_dir, mismatches))
    return mismatches


# ---------------------------------------------------------------- CSV and page

def write_csv(path, columns, rows):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def render(files, refs, top=14):
    """The page's block: what each file holds, and where every kind of reference points."""
    lines = ["**What each checkpoint holds, and which map it belongs to.** `mission` is the `.unr` whose "
             "export names overlap the file's most; `in map` counts exports whose name occurs there, and "
             "`same class` how many of those carry the same class. `refs` splits every `ObjectProperty` "
             "by what its index answers.", ""]
    lines.append("| file | mission | map exports | bytes | exports | in map | same class | tags | refs export | refs import | refs none |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in files:
        lines.append("| `%s` | `%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (row["file"], row["mission"], row["map_exports"], row["bytes"], row["exports"],
                        row["names_in_map"], row["names_in_map_same_class"], row["tags"],
                        row["refs_export"], row["refs_import"], row["refs_null"]))
    total = lambda key: sum(int(r[key]) for r in files)                   # noqa: E731
    lines.append("| **total** | | | %s | %s | %s | %s | %s | %s | %s | %s |"
                 % (total("bytes"), total("exports"), total("names_in_map"),
                    total("names_in_map_same_class"), total("tags"), total("refs_export"),
                    total("refs_import"), total("refs_null")))
    lines.append("")
    by_prop = collections.defaultdict(lambda: collections.Counter())
    for row in refs:
        by_prop[row["property"]][row["ref_kind"] + ":" + row["target_class"]] += int(row["refs"])
    ranked = sorted(by_prop.items(), key=lambda kv: -sum(kv[1].values()))[:top]
    lines.append("**Where the references point, property by property** (the %d busiest of %d; a target "
                 "named `export:<class>` is an object this file holds, `import:<class>` one it imports, "
                 "`null:None` a zero index):" % (len(ranked), len(by_prop)))
    lines.append("")
    lines.append("| property | refs | busiest targets |")
    lines.append("|---|---:|---|")
    for prop, counter in ranked:
        targets = ", ".join("%s x%d" % (k, n) for k, n in counter.most_common(3))
        lines.append("| `%s` | %d | %s |" % (prop, sum(counter.values()), targets))
    kinds = collections.Counter()
    targets_export = collections.Counter()
    for row in refs:
        kinds[row["ref_kind"]] += int(row["refs"])
        if row["ref_kind"] == "export":
            targets_export[row["target_class"]] += int(row["refs"])
    lines.append("")
    lines.append("**Totals.** %d references: %d to an export of the same file, %d to an import, %d zero. "
                 "%d distinct classes are referenced in place; the busiest are %s."
                 % (sum(kinds.values()), kinds["export"], kinds["import"], kinds["null"],
                    len(targets_export),
                    ", ".join("`%s` %d" % (k, n) for k, n in targets_export.most_common(5))))
    return "\n".join(lines) + "\n"


def render_order(order, top=12):
    """The page's second block: whether a file's export order is a valid construction order."""
    lines = ["**Every object reference sits behind the object that holds it, or it does not.** `backward` is a "
             "reference to an export at a lower index than the holder, `forward` one at a higher index, `self` "
             "the holder's own index; `span` is the largest gap in either direction. A file with no forward "
             "reference can be constructed in its own table order, holder after target.", ""]
    lines.append("| file | scope | refs | backward | forward | self | max span back | max span forward |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    totals = collections.defaultdict(lambda: collections.Counter())
    for row in order:
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s |"
                     % (row["file"], row["scope"], row["refs"], row["backward"], row["forward"],
                        row["self"], row["max_span_back"], row["max_span_forward"]))
        t = totals[row["scope"]]
        for key in ("refs", "backward", "forward", "self"):
            t[key] += int(row[key])
        t["max_span_back"] = max(t["max_span_back"], int(row["max_span_back"]))
        t["max_span_forward"] = max(t["max_span_forward"], int(row["max_span_forward"]))
    lines.append("| **total** | | %s | %s | %s | %s | %s | %s |"
                 % (sum(t["refs"] for t in totals.values()),
                    sum(t["backward"] for t in totals.values()),
                    sum(t["forward"] for t in totals.values()),
                    sum(t["self"] for t in totals.values()),
                    max(t["max_span_back"] for t in totals.values()) if totals else 0,
                    max(t["max_span_forward"] for t in totals.values()) if totals else 0))
    residue = totals.get("residue")
    if residue:
        lines.append("")
        lines.append("**The runtime-spawned objects.** %d of the references have a residue holder: %d backward, "
                     "%d forward, %d self, the longest forward span %d."
                     % (residue["refs"], residue["backward"], residue["forward"], residue["self"],
                        residue["max_span_forward"]))
    return "\n".join(lines) + "\n"


def splice(text, block, marks=None):
    start, end = marks or BLOCK_MARK
    head, sep, rest = text.partition(start)
    if not sep:
        sys.exit("no %s in the page" % start)
    _old, sep, tail = rest.partition(end)
    if not sep:
        sys.exit("no %s in the page" % end)
    return head + start + "\n" + block.rstrip("\n") + "\n" + end + tail


def load_order():
    path = os.path.join(ROOT, ORDER_CSV)
    return read_csv(path) if os.path.exists(path) else []


def write_doc(path, files, refs, order=None):
    text = open(path, errors="replace", encoding="utf-8").read()
    body = splice(text, render(files, refs))
    if order:
        body = splice(body, render_order(order), ORDER_MARK)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    print("wrote %s from %d files and %d reference groups" % (path, len(files), len(refs)))


def check_doc(path, files, refs, order=None):
    text = open(path, errors="replace", encoding="utf-8").read()
    body = splice(text, render(files, refs))
    if order:
        body = splice(body, render_order(order), ORDER_MARK)
    if body != text:
        print("FAIL --check-doc: %s does not render from the committed CSVs" % path)
        return 1
    print("ok   checkpoint-refs: %s matches the committed CSVs" % path)
    return 0


# ---------------------------------------------------------------- self-test

def selftest():
    failures = []

    def check(cond, what):
        if not cond:
            failures.append(what)

    # the compact index codec: both widths, both signs
    check(read_index(b"\x05", 0) == (5, 1), "read_index: one-byte positive")
    check(read_index(b"\x85", 0) == (-5, 1), "read_index: one-byte negative")
    check(read_index(b"\x40\x02", 0) == (0x80, 2), "read_index: two-byte continuation")
    check(read_index(b"\xc0\x02", 0) == (-0x80, 2), "read_index: two-byte negative")

    # classification, including the two edges the census must never see on a shipped file
    class P:
        exports = [{"index": 0, "cls": "Mover"}, {"index": 1, "cls": "LevelInfo"}]
        imports = [{"class": 0, "name": 0}]

        def class_name_of(self, export):
            return export["cls"]

        def name(self, i):
            return "Engine"

    pkg = P()
    check(classify(pkg, 0) == ("null", "None"), "classify: zero is None")
    check(classify(pkg, 1) == ("export", "Mover"), "classify: export is 1-based")
    check(classify(pkg, 2) == ("export", "LevelInfo"), "classify: last export")
    check(classify(pkg, 3) == ("out-of-range", "?"), "classify: past the export table")
    check(classify(pkg, -1) == ("import", "Engine"), "classify: import is -1-based")
    check(classify(pkg, -2) == ("out-of-range", "?"), "classify: past the import table")

    # the locator's rule, against a synthetic parse: a wrong start that ends at EOF and a right one
    real = ps().read_block

    def fake(data, pkg_, want_values=False, *_a, **_k):
        if data and data[0] == 0xAA:                       # the "true" block of the synthetic export
            return ([{"name": "Level", "type": "Object", "size": 1, "value_offset": 1},
                     {"name": "PhysicsVolume", "type": "Object", "size": 1, "value_offset": 2}],
                    len(data), "None")
        if data and data[0] == 0xBB:                       # ends at EOF and declares a tag the class lacks
            return ([{"name": "Level", "type": "Object", "size": 9, "value_offset": 1}], len(data), "None")
        return ([], 0, "None")

    try:
        ps().read_block = fake
        data = bytes([0xBB, 0xAA, 0x01, 0x00])
        got = locate(pkg, "Mover", data, {"Mover": {("Level", 1), ("PhysicsVolume", 1)}})
        check(got is not None and got[1] == 1 and got[0] == 2,
              "locate: picks the start whose tags the class declares")
        # with no declared tags the shortest accepted block wins on count, not on position
        got2 = locate(pkg, "Unknown", data, {})
        check(got2 is not None and got2[1] in (0, 1), "locate: an unknown class still locates")
    finally:
        ps().read_block = real

    # rendering and splicing
    files = [{"file": "A.sgs", "mission": "M00", "map_exports": "10", "bytes": "5", "names": "1",
              "imports": "1", "exports": "1", "zero_size_exports": "0", "objects_with_tags": "1",
              "tags": "2", "object_refs": "1", "refs_export": "1", "refs_import": "0", "refs_null": "0",
              "names_in_map": "1", "names_in_map_same_class": "1"}]
    refs = [{"class": "Mover", "property": "Level", "ref_kind": "export", "target_class": "LevelInfo",
             "files": "1", "refs": "1"}]
    block = render(files, refs)
    check("| `A.sgs` | `M00` |" in block, "render: file row")
    check("`Level` | 1 |" in block, "render: property row")
    check("1 to an export of the same file" in block, "render: totals")
    page = BLOCK_MARK[0] + "\nold\n" + BLOCK_MARK[1] + "\n"
    spliced = splice(page, block)
    check(splice(spliced, block) == spliced, "splice: idempotent")

    # the order block: backward, forward and self, and the totals row
    order = [{"file": "A.sgs", "scope": "residue", "refs": "3", "backward": "2", "forward": "1",
              "self": "0", "max_span_back": "4", "max_span_forward": "7"}]
    oblock = render_order(order)
    check("| `A.sgs` | residue | 3 | 2 | 1 | 0 | 4 | 7 |" in oblock, "render_order: file row")
    check("the longest forward span 7" in oblock, "render_order: residue sentence")
    page2 = ORDER_MARK[0] + "\nold\n" + ORDER_MARK[1] + "\n"
    sp2 = splice(page2, oblock, ORDER_MARK)
    check(splice(sp2, oblock, ORDER_MARK) == sp2, "splice: order block idempotent")

    for failure in failures:
        print("FAIL " + failure)
    if failures:
        return 1
    print("ok   checkpoint-refs --check: index codec (4), classifier (6), locator (2), renderer (8)")
    return 0


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="the dump's Stargate_SG-1_-_The_Alliance-2005-12-15 directory")
    ap.add_argument("-o", "--out", help="write checkpoint_files.csv and checkpoint_refs.csv here")
    ap.add_argument("--schema", default=os.path.join(ROOT, SCHEMA_CSV),
                    help="the committed per-class tag schema the locator trusts")
    ap.add_argument("--write-doc", help="render this page's generated block from the committed CSVs")
    ap.add_argument("--check-doc", help="refuse a page whose generated block does not match the CSVs")
    ap.add_argument("--check", action="store_true", help="synthetic self-test, no dump, writes nothing")
    ap.add_argument("--compare-csv", metavar="DIR",
                    help="check the locator object by object against sgs-dump.sh's per-file CSVs")
    args = ap.parse_args()

    if args.check:
        return selftest()
    if args.write_doc or args.check_doc:
        files = read_csv(os.path.join(ROOT, FILES_CSV))
        refs = read_csv(os.path.join(ROOT, REFS_CSV))
        order = load_order()
        if args.write_doc:
            write_doc(args.write_doc, files, refs, order)
            return 0
        return check_doc(args.check_doc, files, refs, order)
    if args.compare_csv:
        if not args.dump:
            ap.error("--compare-csv needs --dump")
        return 1 if compare_csv(args.dump, args.schema, args.compare_csv) else 0
    if not args.dump:
        ap.error("--dump, --write-doc, --check-doc, --compare-csv or --check is required")
    files, refs, order = census(args.dump, args.schema)
    out = args.out or "inventory"
    write_csv(os.path.join(out, os.path.basename(FILES_CSV)), FILES_COLUMNS, files)
    write_csv(os.path.join(out, os.path.basename(REFS_CSV)), REFS_COLUMNS, refs)
    write_csv(os.path.join(out, os.path.basename(ORDER_CSV)), ORDER_COLUMNS, order)
    print("%d checkpoints, %d reference groups -> %s" % (len(files), len(refs), out))
    for row in files:
        print("  %-40s %-6s exports=%3s in-map=%3s tags=%5s refs=%4s/%2s/%3s"
              % (row["file"][:40], row["mission"], row["exports"], row["names_in_map"], row["tags"],
                 row["refs_export"], row["refs_import"], row["refs_null"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
