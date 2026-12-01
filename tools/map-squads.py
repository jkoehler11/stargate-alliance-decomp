#!/usr/bin/env python3
"""The map-side squad join: which placed roster actor every spawner names, and which start takes which slot.

    python3 tools/map-squads.py DUMP/Maps -o inventory
    python3 tools/map-squads.py --check                    # the committed artifacts, no dump
    python3 tools/map-squads.py --check-doc docs/systems/SQUADS.md

`docs/systems/SQUADS.md` ends at the roster class: a `SquadRoster` subclass says which pawns a squad is made
of, but nothing said which roster a *placed* spawner asks for, because `SuggestedSquadScript` (the `TSS_*`
name) resolves to nothing in any package. The property that joins them is `IntelligentSpawner.Squad`, an
`export editinline SquadRoster` object reference -- and in a map it names a placed actor of the roster class
itself (`Squad=SQUAD_SGC'SQUAD_SGC1'`). This pass reads that reference on every export of the 73 maps.

Three artifacts, one pass:

* `map_squads.csv` — per `(map, actor)`: the actor's class, the placed roster actor it names and that actor's
  class, plus the roster's member count and pawn classes joined from `squad_rosters.csv`/`squad_members.csv`
  so a spawner reaches its pawns without a second read.
* `map_squad_residue.csv` — every export of a `*Spawner` class whose payload names no roster, with the reason.
  `IntelligentSpawner.SpawnNewSquad` warns and commits suicide on `Squad == none`, so this is the set of
  spawners the game cannot use as authored.
* `map_player_starts.csv` — every placed `PlayerStart` with its `RosterNumber` (the tag when the payload
  carries it, the class default `-1` otherwise): `GameInfo.FindPlayerStart` picks the start whose
  `RosterNumber` equals the player's, so this is the placement half of the roster-slot rule.

A reference is only counted when it *resolves*: the compact index must be a positive export in the same
package, the export's class must be the roster the reference's class part names, and the export's name must
be that class name plus a serial (`SQUAD_SGC1`). A read that lost a byte lands on some other export and fails
all three, so the count is a measurement rather than a parse that consumed the bytes.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

_sys = sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checkcsv  # noqa: E402
from ue2pkg import Package  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTORY = os.path.join(ROOT, "inventory")

SQUADS_HEADER = ["map", "actor", "class", "squad_actor", "roster", "members", "pawn_classes"]
RESIDUE_HEADER = ["map", "actor", "class", "reason"]
STARTS_HEADER = ["map", "player_start", "roster_number", "source"]


def load(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def roster_columns(path=None):
    """`roster -> (members, pawn_classes)` from the committed roster census."""
    path = path or os.path.join(INVENTORY, "squad_rosters.csv")
    out = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                out[row["class"]] = (row["members"], row["pawn_classes"])
    except FileNotFoundError:
        pass
    return out


def split_ref(value):
    """`SQUAD_SGC'SQUAD_SGC1'` -> (`SQUAD_SGC`, `SQUAD_SGC1`), or None when the shape is not that."""
    if not isinstance(value, str) or value.count("'") != 2:
        return None
    roster, actor = value.split("'")[0], value.split("'")[1]
    if not roster or not actor or not actor.startswith(roster):
        return None
    if not actor[len(roster):].isdigit():
        return None
    return roster, actor


def read_maps(maps_dir, rosters):
    squad_rows, residue_rows, start_rows = [], [], []
    stats = collections.Counter()
    ps = load("prop_stream", "prop-stream.py")
    for fname in sorted(f for f in os.listdir(maps_dir) if f.lower().endswith(".unr")):
        pkg = Package(os.path.join(maps_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        map_name = fname[:-4]
        stats["maps"] += 1
        for exp in pkg.exports:
            cls = pkg.class_name_of(exp)
            is_spawner = "Spawner" in cls
            is_start = cls == "PlayerStart"
            data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
            best = ps.find_block(data, pkg, record_class=exp["class"])
            props = []
            if best is not None:
                reread, _end, _reason = ps.read_block(data[best[1]:], pkg, True)
                props = reread
            actor = pkg.name(exp["name"])
            if is_start:
                stats["starts"] += 1
                rn = next((p for p in props if p["name"] == "RosterNumber"), None)
                if rn is None:
                    start_rows.append([map_name, actor, -1, "default"])
                    continue
                start_rows.append([map_name, actor, rn.get("value"), "tag"])
                stats["starts_tagged"] += 1
                continue
            tag = next((p for p in props if p["name"] == "Squad"), None)
            if tag is None:
                # A spawner with no roster is the case the class body warns about ("Can't spawn anything so
                # commiting suicide"); any other class simply does not name one, which is not a residue.
                if is_spawner:
                    stats["spawners"] += 1
                    residue_rows.append([map_name, actor, cls, "no-block" if best is None else "no-squad"])
                    stats["residue"] += 1
                continue
            if is_spawner:
                stats["spawners"] += 1
            got = split_ref(tag.get("value"))
            if got is None:
                residue_rows.append([map_name, actor, cls, "unresolved:%s" % (tag.get("value"),)])
                stats["residue"] += 1
                continue
            roster, squad_actor = got
            ref = tag.get("ref")
            if not isinstance(ref, int) or ref <= 0 or ref > len(pkg.exports):
                residue_rows.append([map_name, actor, cls, "ref-not-export:%s" % (ref,)])
                stats["residue"] += 1
                continue
            target = pkg.exports[ref - 1]
            if pkg.class_name_of(target) != roster or pkg.name(target["name"]) != squad_actor:
                residue_rows.append([map_name, actor, cls, "ref-target:%s/%s"
                                     % (pkg.class_name_of(target), pkg.name(target["name"]))])
                stats["residue"] += 1
                continue
            members, pawns = rosters.get(roster, ("", ""))
            stats["refs"] += 1
            stats["class_" + cls] += 1
            squad_rows.append([map_name, actor, cls, squad_actor, roster, members, pawns])
        _sys.stdout.write("%-20s squad rows so far %4d\n" % (map_name, len(squad_rows)))
        _sys.stdout.flush()
    return squad_rows, residue_rows, start_rows, stats


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print("wrote %s (%d rows)" % (path, len(rows)))


def rows_of(path, header):
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        got = next(reader)
        if got != header:
            return None, "header is %r, not %r" % (got[:4], header[:4])
        return list(reader), ""


def check(outdir=None):
    """The three artifacts against each other and against the roster census. No dump."""
    outdir = outdir or INVENTORY
    fails = []
    squads, why = read_rows(os.path.join(outdir, "map_squads.csv"), SQUADS_HEADER)
    if squads is None:
        fails.append("map_squads.csv: %s" % why)
        squads = []
    residue, why = read_rows(os.path.join(outdir, "map_squad_residue.csv"), RESIDUE_HEADER)
    if residue is None:
        fails.append("map_squad_residue.csv: %s" % why)
        residue = []
    starts, why = read_rows(os.path.join(outdir, "map_player_starts.csv"), STARTS_HEADER)
    if starts is None:
        fails.append("map_player_starts.csv: %s" % why)
        starts = []
    rosters = roster_columns()
    seen = set()
    for map_name, actor, cls, squad_actor, roster, members, pawns in squads:
        if (map_name, actor) in seen:
            fails.append("map_squads.csv: %s/%s appears twice" % (map_name, actor))
        seen.add((map_name, actor))
        if not squad_actor.startswith(roster):
            fails.append("map_squads.csv: %s/%s names %s for %s" % (map_name, actor, squad_actor, roster))
        if roster not in rosters:
            fails.append("map_squads.csv: %s/%s names %s, which the roster census does not declare"
                         % (map_name, actor, roster))
            continue
        if (members, pawns) != rosters[roster]:
            fails.append("map_squads.csv: %s/%s carries stale member columns for %s"
                         % (map_name, actor, roster))
    map_res = {(r[0], r[1]) for r in residue}
    for map_name, actor in seen:
        if (map_name, actor) in map_res:
            fails.append("map_squads.csv: %s/%s is also a residue row" % (map_name, actor))
    for map_name, actor, cls, reason in residue:
        if not reason:
            fails.append("map_squad_residue.csv: %s/%s has no reason" % (map_name, actor))
        if (map_name, actor) in seen:
            fails.append("map_squad_residue.csv: %s/%s is also a squad row" % (map_name, actor))
    seen_starts = set()
    for map_name, actor, number, source in starts:
        if (map_name, actor) in seen_starts:
            fails.append("map_player_starts.csv: %s/%s appears twice" % (map_name, actor))
        seen_starts.add((map_name, actor))
        try:
            value = int(number)
        except ValueError:
            fails.append("map_player_starts.csv: %s/%s has roster_number %r" % (map_name, actor, number))
            continue
        if source == "default" and value != -1:
            fails.append("map_player_starts.csv: %s/%s is a default row reading %d" % (map_name, actor, value))
        if source == "tag" and value < 0:
            fails.append("map_player_starts.csv: %s/%s carries a tag reading %d" % (map_name, actor, value))
        if source not in ("tag", "default"):
            fails.append("map_player_starts.csv: %s/%s has source %r" % (map_name, actor, source))
    if fails:
        for f in fails:
            print("FAIL map-squads: %s" % f)
        return 1
    tagged = sum(1 for s in starts if s[3] == "tag")
    print("ok   map-squads: %d references over %d maps, %d residue rows, %d player starts (%d tagged)"
          % (len(squads), len({r[0] for r in squads}), len(residue), len(starts), tagged))
    return 0


def read_rows(path, header):
    if not os.path.isfile(path):
        return None, "is missing"
    return rows_of(path, header)


def render_from(outdir):
    """The page's block, rendered from the committed artifacts alone."""
    squads, _ = rows_of(os.path.join(outdir, "map_squads.csv"), SQUADS_HEADER)
    residue, _ = rows_of(os.path.join(outdir, "map_squad_residue.csv"), RESIDUE_HEADER)
    starts, _ = rows_of(os.path.join(outdir, "map_player_starts.csv"), STARTS_HEADER)
    return render_doc(squads, residue, starts)


def render_doc(squads, residue, starts):
    by_class = collections.Counter(r[2] for r in squads)
    by_roster = collections.Counter(r[4] for r in squads)
    actors = {(r[0], r[3]) for r in squads}
    rosters_used = {r[4] for r in squads}
    census = roster_columns()
    tagged = [s for s in starts if s[3] == "tag"]
    numbers = collections.Counter(s[2] for s in tagged)
    lines = [
        "| | |",
        "|---|---:|",
        "| maps with a roster reference | %d |" % len({r[0] for r in squads}),
        "| references (one placed actor each) | **%d** |" % len(squads),
        "| `IntelligentSpawner` | %d |" % by_class.get("IntelligentSpawner", 0),
        "| other carrier classes | %d |" % sum(n for c, n in by_class.items() if c != "IntelligentSpawner"),
        "| roster classes named | %d of %d |" % (len(rosters_used), len(census)),
        "| most-named roster | %s |" % ("`%s` %d" % by_roster.most_common(1)[0] if by_roster else "-"),
        "| spawner exports naming no roster | %d |" % len(residue),
        "| placed `PlayerStart`s | %d |" % len(starts),
        "| with a `RosterNumber` tag | %d |" % len(tagged),
        "",
        "`RosterNumber` values among the tagged starts: "
        + ", ".join("%s %d" % (n, c) for n, c in sorted(numbers.items())) + ".",
    ]
    return "\n".join(lines)


def write_doc(doc, block, check_only=False):
    start = "<!-- generated:map-squads -->"
    end = "<!-- /generated:map-squads -->"
    if not os.path.exists(doc):
        print("FAIL %s: no such page" % doc)
        return 1
    with open(doc, encoding="utf-8") as fh:
        text = fh.read()
    if start not in text or end not in text:
        print("FAIL %s: no %s markers" % (doc, start))
        return 1
    head, rest = text.split(start, 1)
    _old, tail = rest.split(end, 1)
    new = head + start + "\n" + block + "\n" + end + tail
    if check_only:
        if new != text:
            print("FAIL %s: the generated block is stale (run --write-doc)" % doc)
            return 1
        print("ok   %s: the map-squads block is on the artifacts" % doc)
        return 0
    with open(doc, "w", encoding="utf-8") as fh:
        fh.write(new)
    print("wrote %s" % doc)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("maps_dir", nargs="?", help="the dump's Maps directory (not needed for --check)")
    ap.add_argument("-o", "--out", help="directory for the CSVs (default: inventory/)")
    ap.add_argument("--check", action="store_true", help="the committed artifacts, no dump")
    ap.add_argument("--write-doc", metavar="PAGE")
    ap.add_argument("--check-doc", metavar="PAGE")
    args = ap.parse_args()
    outdir = args.out or INVENTORY
    if args.check or args.check_doc:
        rc = check(outdir)
        if rc:
            return rc
        if args.check_doc:
            return write_doc(args.check_doc, render_from(outdir), check_only=True)
        return 0
    if args.maps_dir is None:
        if not args.write_doc:
            ap.error("maps_dir is required unless --check/--check-doc/--write-doc")
        return write_doc(args.write_doc, render_from(outdir))
    rosters = roster_columns()
    squads, residue, starts, stats = read_maps(args.maps_dir, rosters)
    write_csv(os.path.join(outdir, "map_squads.csv"), SQUADS_HEADER, squads)
    write_csv(os.path.join(outdir, "map_squad_residue.csv"), RESIDUE_HEADER, residue)
    write_csv(os.path.join(outdir, "map_player_starts.csv"), STARTS_HEADER, starts)
    print("maps %d, spawner exports %d, references %d, residue %d, player starts %d (%d tagged)"
          % (stats["maps"], stats["spawners"], stats["refs"], len(residue), stats["starts"],
             stats["starts_tagged"]))
    if args.write_doc:
        write_doc(args.write_doc, render_doc(squads, residue, starts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
