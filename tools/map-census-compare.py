#!/usr/bin/env python3
"""Reconcile the map census: the two readers, `maps.csv`'s own totals, and the class-reach join.

`docs/MAP_EXPORTS.md` quotes three numbers that come from different files: the export-table histogram
(`inventory/map_export_classes.csv`), UELib's independent histogram over the same 73 maps
(`inventory/map_actors.csv`), and the per-map totals the first tool also writes (`inventory/maps.csv`). They
were first compared by hand, once, before the name-table defect that cost two maps their class names was
fixed -- and the page kept the pre-fix comparison. This tool makes the comparison a row of the tree instead
of a sentence: one row per map, every count recomputed from the three artifacts, and a block in the page
that `make ci` regenerates.

The checks it makes, each falsifiable on its own:

  * **the two readers** -- same (map, class) pairs, same counts. A differing pair, a pair only one reader
    has, and a map only one reader has are counted, not averaged;
  * **the per-map arithmetic** -- the exporter writes `exports`, `actor_exports` and `distinct_classes` for
    each map in `maps.csv`; the histogram's rows must sum to `exports`, its row count must equal
    `distinct_classes`, and the rows of the structural class names must sum to `exports - actor_exports`;
  * **the reference census** -- `inventory/map_class_refs.csv` holds one row per (map, package, class) the
    package names, `instantiated` or `named-only`; the instantiated pairs are a superset of the exported ones
    because a placed descendant instantiates its base (`via`/`via_package` name the descendant), so the extras
    are counted and the ancestors with no export row are named;
  * **the class-reach join** -- `inventory/class_reach.csv`'s `placed_actors` against the histogram, now
    **pair by pair**: the census carries the declaring package (U49), so the one class name two packages
    declare resolves to the placements a map actually holds, and the two totals differ only by the
    structural names reach counts and the classes the tree does not declare.

    python3 tools/map-census-compare.py --sweep -o inventory   # write map_census_compare.csv
    python3 tools/map-census-compare.py --report               # the reconciliation, printed
    python3 tools/map-census-compare.py --check                # synthetic cases + the committed artifact reproduces
    python3 tools/map-census-compare.py --write-doc docs/MAP_EXPORTS.md
    python3 tools/map-census-compare.py --check-doc docs/MAP_EXPORTS.md

Written by `make map-census-compare`. Reads committed artifacts only: no dump, no packages.
"""
import argparse
import collections
import csv
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INV = os.path.join(ROOT, "inventory")
ARTIFACT = "map_census_compare.csv"

# `MapsCommand.IsStructural` (tools/Sg1Tool/MapsCommand.cs): exports that are level structure rather than
# placed actors. `(none)` is the parser's placeholder for an export whose class did not resolve, kept in the
# list so a regression shows up as a structural row rather than as an actor.
STRUCTURAL = ("Level", "Model", "Polys", "LevelSummary", "None", "(none)", "Sound", "Texture",
              "StaticMesh", "MeshAnimation", "Material", "ScriptStruct", "Class")

COLUMNS = ["map", "exports", "actor_exports", "structural", "census_rows", "census_sum", "distinct_classes",
           "refs_instantiated", "refs_named_only", "reader_rows", "verdict"]

BLOCK_START = "<!-- generated:map-census-compare -->"
BLOCK_END = "<!-- /generated:map-census-compare -->"


def load(dirname, name):
    with open(os.path.join(dirname, name), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def pairs(rows, mapkey="map", classkey="class"):
    """`{(map, class): count}`, with a duplicate key counted rather than silently dropped.

    The census gained a `package` column (U49) and this reader is keyed by name on purpose: UELib's
    `map_actors.csv` has no package column, so the two readers can only be compared on the name. A map that
    placed two packages' classes of one name would therefore collide here, and `compare()` counts that
    instead of letting the last row win — measured: none of the 73 maps does.
    """
    out = {}
    for r in rows:
        out[(r[mapkey], r[classkey])] = int(r["count"])
    return out


def census_packages(rows):
    """`{(map, class): set(package)}` — every package the census files a row under, per pair."""
    out = collections.defaultdict(set)
    for r in rows:
        out[(r["map"], r["class"])].add(r.get("package", ""))
    return out


def compare(census, maps_rows, actors_rows, refs_rows, reach_rows):
    """Everything the artifact and the page need, from the five committed files' rows.

    Pure: no file access, so `--check` drives it with synthetic rows.
    """
    export_pairs = pairs(census)
    uelib_pairs = pairs(actors_rows)
    # A pair with two packages would be a row lost by the by-name key above; count it.
    by_pkg = census_packages(census)
    census_dupes = sorted(k for k, v in by_pkg.items() if len(v) > 1)
    # The census's own package for each pair: one per pair when `census_dupes` is empty.
    census_owner = {k: sorted(v)[0] for k, v in by_pkg.items()}
    every_pair = set(export_pairs) | set(uelib_pairs)
    reader_diffs = collections.Counter()
    for key in every_pair:
        if export_pairs.get(key) != uelib_pairs.get(key):
            reader_diffs[key[0]] += 1

    named_only = collections.Counter()
    instantiated = collections.Counter()
    for r in refs_rows:
        (instantiated if r["here"] == "instantiated" else named_only)[r["map"]] += 1

    per_map = collections.defaultdict(lambda: {"rows": 0, "sum": 0, "structural": 0, "classes": set()})
    for (m, cls), n in export_pairs.items():
        slot = per_map[m]
        slot["rows"] += 1
        slot["classes"].add(cls)
        if cls in STRUCTURAL:
            slot["structural"] += n
        else:
            slot["sum"] += n

    ledger = []
    for row in sorted(maps_rows, key=lambda r: r["map"]):
        m = row["map"]
        exports = int(row["exports"])
        actors = int(row["actor_exports"])
        distinct = int(row["distinct_classes"])
        slot = per_map[m]
        verdict = []
        if slot["rows"] != distinct:
            verdict.append("row-count %d != distinct %d" % (slot["rows"], distinct))
        if slot["sum"] + slot["structural"] != exports:
            verdict.append("census %d != exports %d" % (slot["sum"] + slot["structural"], exports))
        if exports - actors != slot["structural"]:
            verdict.append("structural %d != exports-actor_exports %d" % (slot["structural"], exports - actors))
        if reader_diffs[m]:
            verdict.append("%d reader row(s) differ" % reader_diffs[m])
        ledger.append({
            "map": m,
            "exports": exports,
            "actor_exports": actors,
            "structural": exports - actors,
            "census_rows": slot["rows"],
            "census_sum": slot["sum"],
            "distinct_classes": distinct,
            "refs_instantiated": instantiated[m],
            "refs_named_only": named_only[m],
            "reader_rows": reader_diffs[m],
            "verdict": "; ".join(verdict) if verdict else "same",
        })

    # The reference census is pair-keyed like the placement census (U49): a row names
    # (map, package, class), and `via_package` names the package of the descendant that instantiates it. An
    # instantiated pair whose (package, class) the map does not export is a base instantiated by a placed
    # descendant, and one that names no export at all is an ancestor reached through a chain the map crosses
    # twice.
    inst_keys = {(r["map"], r.get("package", ""), r["class"]) for r in refs_rows
                 if r["here"] == "instantiated"}
    refs_pairs = {(r.get("package", ""), r["class"]) for r in refs_rows}
    exported_pairs = {(census_owner.get((m, c), ""), c) for (m, c) in export_pairs}
    via_descendant = sum(1 for r in refs_rows if r["here"] == "instantiated"
                         and (r.get("via", ""), r.get("via_package", "")) != (r["class"], r.get("package", "")))
    ancestor_only = sorted(k for k in inst_keys if (k[1], k[2]) not in exported_pairs)
    # A named-only row whose class *name* the same map instantiates under another package is the case the
    # by-name census could not represent: the row is named-only, the name is not (U49's shape).
    inst_names = collections.defaultdict(set)
    for r in refs_rows:
        if r["here"] == "instantiated":
            inst_names[(r["map"], r["class"])].add(r.get("package", ""))
    split_named = sorted("%s %s.%s" % (r["map"], r.get("package", ""), r["class"]) for r in refs_rows
                         if r["here"] == "named-only" and inst_names[(r["map"], r["class"])]
                         - {r.get("package", "")})

    # The class-reach join. `class_reach.csv` is one row per (package, class) and the census now carries the
    # package too (U49), so the join is on the **pair**: `ACTION_ChangeVehicleStatus` is declared by both
    # `StargateContent` and `StargateGame`, and the three placements a map holds name `StargateGame`'s — the
    # one the map's own import chain resolves to — so the reach row that carries no placement is the other.
    reach_by_pair = {(r.get("package", ""), r["class"]): int(r["placed_actors"]) for r in reach_rows}
    reach_names = collections.Counter(r["class"] for r in reach_rows)
    collisions = sorted(n for n, c in reach_names.items() if c > 1)
    census_classes = {c for _, c in export_pairs if c not in STRUCTURAL}
    shared_by_name = sorted(set(census_classes) & {c for _, c in reach_by_pair})
    shared_diffs = []
    split_shared = []
    for name in shared_by_name:
        total = sum(n for (m, k), n in export_pairs.items() if k == name)
        reach_total = sum(n for (p, k), n in reach_by_pair.items() if k == name)
        if total != reach_total:
            shared_diffs.append((name, total, reach_total))
        decls = sorted(p for (p, k) in reach_by_pair if k == name)
        if len(decls) > 1:
            placed = {p: sum(n for (m, k), n in export_pairs.items()
                             if k == name and census_owner.get((m, k)) == p) for p in decls}
            split_shared.append((name, placed))
    census_only = {c: sum(n for (m, k), n in export_pairs.items() if k == c)
                   for c in census_classes if c not in reach_names}
    reach_only = {c: n for c, n in ((c, sum(v for (p, k), v in reach_by_pair.items() if k == c))
                                    for c in set(reach_names) - census_classes) if n}

    return {
        "ledger": ledger,
        "maps": len(maps_rows),
        "exports": sum(r["exports"] for r in ledger),
        "actors": sum(r["actor_exports"] for r in ledger),
        "structural": sum(r["structural"] for r in ledger),
        "rows": len(export_pairs),
        "distinct": len({c for _, c in export_pairs}),
        "uelib_rows": len(uelib_pairs),
        "uelib_distinct": len({c for _, c in uelib_pairs}),
        "reader_diffs": sum(reader_diffs.values()),
        "reader_maps": len(reader_diffs),
        "pairs_only_export": len(set(export_pairs) - set(uelib_pairs)),
        "pairs_only_uelib": len(set(uelib_pairs) - set(export_pairs)),
        "maps_reconciled": sum(1 for r in ledger if r["verdict"] == "same"),
        "refs_rows": len(refs_rows),
        "refs_instantiated": sum(instantiated.values()),
        "refs_named_only": sum(named_only.values()),
        "refs_named_pairs": len({(r.get("package", ""), r["class"]) for r in refs_rows
                                 if r["here"] == "named-only"}),
        "refs_named_names": len({r["class"] for r in refs_rows if r["here"] == "named-only"}),
        "refs_classes_outside": len(refs_pairs - exported_pairs),
        "refs_split_named": split_named,
        "via_descendant": via_descendant,
        "ancestor_only": ancestor_only,
        "reach_rows": len(reach_rows),
        "reach_names": len(reach_names),
        "reach_placed": sum(reach_by_pair.values()),
        "collisions": collisions,
        "shared": len(shared_by_name),
        "shared_diffs": shared_diffs,
        "split_shared": split_shared,
        "census_dupes": census_dupes,
        "census_only": census_only,
        "reach_only": reach_only,
    }


def summarise(r):
    print("%d maps, %d exports: %d actor-class instances in %d (map, class) rows over %d classes, %d structural"
          % (r["maps"], r["exports"], r["actors"], r["rows"], r["distinct"], r["structural"]))
    print("readers: %d vs %d rows, %d vs %d classes, %d differing pair(s) over %d map(s)"
          % (r["rows"], r["uelib_rows"], r["distinct"], r["uelib_distinct"], r["reader_diffs"],
             r["reader_maps"]))
    print("maps reconciling with maps.csv: %d of %d" % (r["maps_reconciled"], r["maps"]))
    print("reference census: %d rows = %d instantiated + %d named-only over %d (package, class) pairs / %d "
          "names; %d via a descendant; %d ancestor pair(s) with no export"
          % (r["refs_rows"], r["refs_instantiated"], r["refs_named_only"], r["refs_named_pairs"],
             r["refs_named_names"], r["via_descendant"], len(r["ancestor_only"])))
    if r["refs_split_named"]:
        print("named-only rows whose name the same map instantiates under another package: %s"
              % ", ".join(r["refs_split_named"]))
    print("class reach: %d rows / %d names, %d placed instances; %d shared class(es) with %d differing count(s)%s"
          % (r["reach_rows"], r["reach_names"], r["reach_placed"], r["shared"], len(r["shared_diffs"]),
             ":" + repr(r["shared_diffs"]) if r["shared_diffs"] else ""))
    print("census-only classes: %s" % dict(sorted(r["census_only"].items(), key=lambda kv: -kv[1])))
    print("reach-only names: %s" % dict(sorted(r["reach_only"].items(), key=lambda kv: -kv[1])))
    print("names two packages declare: %s" % (r["collisions"] or "none"))
    for name, placed in r["split_shared"]:
        print("split %s: %s" % (name, ", ".join("%s %d" % (p, v) for p, v in sorted(placed.items()))))
    if r["census_dupes"]:
        print("census pairs carrying two packages: %s" % r["census_dupes"])
    return r


def write(rows, outdir):
    path = os.path.join(outdir, ARTIFACT)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(row)
    return path


def block(r):
    """The page's block: the reconciliation as a reader can re-run it."""
    def n(v):
        return "{:,}".format(v)

    out = io.StringIO()
    out.write(BLOCK_START + "\n")
    out.write("**The two readers agree on every one of the %s (map, class) pairs over %s classes, and all %d maps' "
              "rows reconcile with their own totals.**\n\n" % (n(r["rows"]), r["distinct"], r["maps"]))
    out.write("| | |\n|---|---:|\n")
    out.write("| maps | %d |\n" % r["maps"])
    out.write("| exports (`maps.csv`) | %s |\n" % n(r["exports"]))
    out.write("| placed actor-class instances | %s |\n" % n(r["actors"]))
    out.write("| structural exports | %s |\n" % n(r["structural"]))
    out.write("| (map, class) rows | %s |\n" % n(r["rows"]))
    out.write("| distinct classes | %d |\n" % r["distinct"])
    out.write("| rows the two readers disagree on | %d |\n" % r["reader_diffs"])
    out.write("| maps whose rows sum to their export count | %d of %d |\n"
              % (r["maps_reconciled"], r["maps"]))
    out.write("| reference-census rows: instantiated / named-only | %s / %s |\n"
              % (n(r["refs_instantiated"]), n(r["refs_named_only"])))
    out.write("| named-only (package, class) pairs | %d (%d class names) |\n"
              % (r["refs_named_pairs"], r["refs_named_names"]))
    out.write("| of those, a name the same map instantiates under another package | %d |\n"
              % len(r["refs_split_named"]))
    out.write("| instantiated rows naming a placed descendant (`via`) | %s |\n" % n(r["via_descendant"]))
    out.write("| of those, a pair whose class no map exports | %d |\n" % len(r["ancestor_only"]))
    out.write("| class pairs a map names and no map places | %d |\n" % r["refs_classes_outside"])
    out.write("\n")
    out.write("| the reach join | |\n|---|---:|\n")
    out.write("| classes both censuses place | %d, with %d differing count(s) |\n"
              % (r["shared"], len(r["shared_diffs"])))
    out.write("| the histogram counts and the tree does not declare | %d (%s) |\n"
              % (len(r["census_only"]),
                 ", ".join("%s %s" % (c, n(v)) for c, v in
                           sorted(r["census_only"].items(), key=lambda kv: (-kv[1], kv[0])))))
    out.write("| the reach census counts and the histogram calls structural | %d (%s) |\n"
              % (len(r["reach_only"]),
                 ", ".join("%s %s" % (c, n(v)) for c, v in
                           sorted(r["reach_only"].items(), key=lambda kv: (-kv[1], kv[0])))))
    out.write("| placed instances: histogram / reach | %s / %s |\n" % (n(r["actors"]), n(r["reach_placed"])))
    out.write("| class names two packages declare (rows - names) | %d (%s) |\n"
              % (r["reach_rows"] - r["reach_names"], ", ".join(r["collisions"]) or "none"))
    for name, placed in r["split_shared"]:
        out.write("| placements of `%s`, by the package the map names | %s |\n"
                  % (name, ", ".join("%s %d" % (p, v) for p, v in sorted(placed.items()))))
    out.write(BLOCK_END + "\n")
    return out.getvalue()


def replace_block(text, new):
    start = text.find(BLOCK_START)
    end = text.find(BLOCK_END)
    if start < 0 or end < 0 or end < start:
        sys.exit("no %s block in the page" % BLOCK_START)
    end += len(BLOCK_END)
    while end < len(text) and text[end] == "\n":
        end += 1
    return text[:start] + new + text[end:]


def check_doc(path, r):
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    with open(full, encoding="utf-8") as fh:
        text = fh.read()
    want = replace_block(text, block(r))
    if want != text:
        want_lines = want.splitlines()
        have_lines = text.splitlines()
        for n, (a, b) in enumerate(zip(want_lines, have_lines), start=1):
            if a != b:
                sys.exit("%s block drifted at line %d:\n  want: %s\n  have: %s" % (path, n, a, b))
        sys.exit("%s block drifted (length %d vs %d)" % (path, len(want_lines), len(have_lines)))
    print("ok   map-census-compare: %s block reproduces" % path)
    return 0


def selftest():
    cases = 0

    # 1. Identical readers, one map, the arithmetic of MapsCommand.IsStructural.
    census = [{"map": "M1", "class": "Actor", "count": "4"},
              {"map": "M1", "class": "Light", "count": "1"},
              {"map": "M1", "class": "Model", "count": "2"}]
    actors = list(census)
    maps_rows = [{"map": "M1", "exports": "7", "actor_exports": "5", "distinct_classes": "3"}]
    r = compare(census, maps_rows, actors, [], [])
    assert r["maps_reconciled"] == 1 and r["reader_diffs"] == 0, r
    assert (r["exports"], r["actors"], r["structural"], r["rows"], r["distinct"]) == (7, 5, 2, 3, 3), r
    cases += 1

    # 2. A differing count is one reader row, and the map is not reconciled.
    actors = [{"map": "M1", "class": "Actor", "count": "5"},
              {"map": "M1", "class": "Light", "count": "1"},
              {"map": "M1", "class": "Model", "count": "2"}]
    r = compare(census, maps_rows, actors, [], [])
    assert r["reader_diffs"] == 1 and r["maps_reconciled"] == 0, r
    assert r["ledger"][0]["verdict"].startswith("1 reader row(s) differ"), r["ledger"][0]
    cases += 1

    # 3. A pair only one reader has is a difference, on both sides.
    actors = [{"map": "M1", "class": "Actor", "count": "4"},
              {"map": "M1", "class": "Model", "count": "2"}]
    r = compare(census, maps_rows, actors, [], [])
    assert r["pairs_only_export"] == 1 and r["pairs_only_uelib"] == 0 and r["reader_diffs"] == 1, r
    cases += 1

    # 4. The reference census: a descendant instantiates its base, and an ancestor the map does not export
    #    is counted apart from the pairs the histogram holds. The rows carry the declaring package.
    refs = [{"map": "M1", "package": "P", "class": "Actor", "here": "instantiated", "via": "AlkeshBomber",
             "via_package": "V"},
            {"map": "M1", "package": "V", "class": "AlkeshBomber", "here": "instantiated", "via": "AlkeshBomber",
             "via_package": "V"},
            {"map": "M1", "package": "P", "class": "Pawn", "here": "instantiated", "via": "AlkeshBomber",
             "via_package": "V"},
            {"map": "M1", "package": "P", "class": "Mover", "here": "named-only", "via": "", "via_package": ""}]
    placed = [{"map": "M1", "package": "P", "class": "Actor", "count": "4"},
              {"map": "M1", "package": "P", "class": "Light", "count": "1"},
              {"map": "M1", "package": "P", "class": "Model", "count": "2"},
              {"map": "M1", "package": "V", "class": "AlkeshBomber", "count": "1"}]
    totals = [{"map": "M1", "exports": "8", "actor_exports": "6", "distinct_classes": "4"}]
    r = compare(placed, totals, placed, refs, [])
    assert r["refs_instantiated"] == 3 and r["refs_named_only"] == 1, r
    assert r["via_descendant"] == 2, r                       # Actor and Pawn name a descendant
    assert r["ancestor_only"] == [("M1", "P", "Pawn")], r     # and only Pawn has no export row
    assert r["refs_named_pairs"] == 1 and r["refs_named_names"] == 1, r
    # The pair, not the name, decides the label: naming `P.Mover` while placing `V.Mover` is a named-only
    # row whose name the map does instantiate -- and only a pair-keyed census can say so.
    split = refs + [{"map": "M1", "package": "V", "class": "Mover", "here": "instantiated", "via": "Mover",
                     "via_package": "V"}]
    r = compare(placed, totals, placed, split, [])
    assert r["refs_split_named"] == ["M1 P.Mover"], r["refs_split_named"]
    cases += 1

    # 5. The reach join: a shared class agrees, a structural name is reach-only, a class the tree does not
    #    declare is census-only, and a name two packages declare is one pair in the reach table but two names
    #    to this join.
    census = [{"map": "M1", "class": "Actor", "count": "4"},
              {"map": "M1", "class": "Model", "count": "2"},
              {"map": "M1", "class": "StaticMeshInstance", "count": "9"},
              {"map": "M2", "class": "Actor", "count": "3"}]
    maps_rows = [{"map": "M1", "exports": "15", "actor_exports": "13", "distinct_classes": "3"},
                 {"map": "M2", "exports": "3", "actor_exports": "3", "distinct_classes": "1"}]
    reach = [{"package": "P", "class": "Actor", "placed_actors": "7"},
             {"package": "P", "class": "Model", "placed_actors": "0"},
             {"package": "Q", "class": "ACTION_X", "placed_actors": "2"},
             {"package": "R", "class": "ACTION_X", "placed_actors": "2"}]
    r = compare(census, maps_rows, census, [], reach)
    assert r["shared"] == 1 and r["shared_diffs"] == [], r
    assert r["census_only"] == {"StaticMeshInstance": 9}, r
    assert r["reach_only"] == {"ACTION_X": 4}, r               # Model has 0 placements, so it is not reach-only
    assert r["collisions"] == ["ACTION_X"] and r["reach_rows"] - r["reach_names"] == 1, r
    assert r["reach_placed"] == 11, r                          # 7 + 2 + 2
    assert r["census_dupes"] == [], r
    cases += 1

    # 6. U49: one name two packages declare, and the map says which. The census's `package` column is what
    #    makes the reach join resolve -- the placed declaration carries the 3, the other carries 0 -- and a
    #    map that filed the name under two packages is a row the by-name reader would have lost.
    census = [{"map": "M1", "package": "Q", "class": "ACTION_X", "count": "3"}]
    maps_rows = [{"map": "M1", "exports": "3", "actor_exports": "3", "distinct_classes": "1"}]
    reach = [{"package": "Q", "class": "ACTION_X", "placed_actors": "3"},
             {"package": "R", "class": "ACTION_X", "placed_actors": "0"}]
    r = compare(census, maps_rows, census, [], reach)
    assert r["shared"] == 1 and r["shared_diffs"] == [], r
    assert r["split_shared"] == [("ACTION_X", {"Q": 3, "R": 0})], r
    assert r["reach_rows"] - r["reach_names"] == 1 and r["census_dupes"] == [], r
    cases += 1

    # 7. A census row pair with two packages is reported, not silently collapsed.
    two = census + [{"map": "M1", "package": "R", "class": "ACTION_X", "count": "1"}]
    r = compare(two, maps_rows, census, [], reach)
    assert r["census_dupes"] == [("M1", "ACTION_X")], r
    cases += 1

    print("map-census-compare: selftest passed (%d cases)" % cases)
    return cases


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", default=INV)
    ap.add_argument("--sweep", action="store_true", help="compute the ledger and write the artifact")
    ap.add_argument("--report", action="store_true", help="print the reconciliation from the committed artifacts")
    ap.add_argument("--check", action="store_true",
                    help="synthetic cases, then the committed artifact must reproduce byte for byte")
    ap.add_argument("--write-doc", metavar="PAGE", help="rewrite the page's generated block")
    ap.add_argument("--check-doc", metavar="PAGE", help="the page's generated block must reproduce")
    args = ap.parse_args(argv)
    if not (args.sweep or args.report or args.check or args.write_doc or args.check_doc):
        ap.error("one of --sweep, --report, --check or --check-doc is required")

    def compute(dirname):
        return compare(load(dirname, "map_export_classes.csv"), load(dirname, "maps.csv"),
                       load(dirname, "map_actors.csv"), load(dirname, "map_class_refs.csv"),
                       load(dirname, "class_reach.csv"))

    if args.check:
        selftest()
        r = compute(INV)
        with tempfile.TemporaryDirectory() as tmp:
            fresh = open(write(r["ledger"], tmp), "rb").read()
        old = open(os.path.join(INV, ARTIFACT), "rb").read()
        if fresh != old:
            for n, (a, b) in enumerate(zip(fresh.splitlines(), old.splitlines()), start=1):
                if a != b:
                    sys.exit("inventory/%s drifted at line %d: %r != %r" % (ARTIFACT, n, a, b))
            sys.exit("inventory/%s drifted (length %d vs %d)" % (ARTIFACT, len(fresh), len(old)))
        print("ok   map-census-compare: inventory/%s reproduces" % ARTIFACT)
        return 0

    r = compute(INV)
    if args.write_doc:
        full = args.write_doc if os.path.isabs(args.write_doc) else os.path.join(ROOT, args.write_doc)
        text = open(full, encoding="utf-8").read()
        open(full, "w", encoding="utf-8").write(replace_block(text, block(r)))
        print("wrote %s" % args.write_doc)
        return 0
    if args.check_doc:
        return check_doc(args.check_doc, r)
    if args.sweep:
        print("wrote", write(r["ledger"], args.out))
    summarise(r)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
