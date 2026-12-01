#!/usr/bin/env python3
"""The map side of the order presets: which preset class every placed override names, and what the
per-placement archetype adds.

    python3 tools/map-presets.py DUMP/Maps -o inventory     # map_presets.csv + map_preset_census.csv
    python3 tools/map-presets.py --check                    # the committed artifacts, no dump
    python3 tools/map-presets.py --report
    python3 tools/map-presets.py --write-doc docs/systems/SQUADS.md
    python3 tools/map-presets.py --check-doc docs/systems/SQUADS.md

`docs/systems/SQUADS.md` closed the preset thread at the class: `tools/order-presets.py` reads what each of the
14 preset classes publishes, and `tools/map-squads.py` counts the per-placement overrides (`EngagementPreset`
571, `MovePreset` 516, `ShootPreset` 412 on the placed rosters) without asking **which** preset each names.
This pass answers that and the layer under it.

Three measurements, one walk of the 73 maps:

* **Which preset a placement names.** A preset tag holds an object reference whose class part is the preset
  class and whose name part is that class plus a serial (`MOVE_ORDER_MaintainCover'MOVE_ORDER_MaintainCover1'`)
  -- an archetype the map itself owns. A reference is counted only when the compact index is a positive export in
  the same package, that export's class is the class the value names, and its name is that class plus a serial,
  so a read that lost a byte lands on some other export and fails all three. **Every archetype is named by one
  carrier** (1,922 references, 1,922 distinct `(map, export)` pairs): the placement owns its copy.
* **What the placement adds.** Most archetypes carry no property block at all -- they exist to name a preset.
  The ones that do carry block properties only: the property names and a count, never a value (those are game
  content).
* **Where a target points.** `MoveOrder` declares `TargetTag`, and a placement that sets it names a tag; the
  join asks whether that tag is on a placed actor of the same map, and answers with the actor's **class**.

Two statuses besides `resolved` exist because the corpus has them, not because the reader failed:
`cleared` is an object reference to `None` (the placement removes a preset its class would otherwise give it),
and `not-object` is a tag of a non-object type, which is a property block that the locator took from the wrong
start (the one case is a `StaticMeshInstance`, whose native prefix this reader does not model).

Nothing here writes a property value. Names, classes, counts and offsets only.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ue2pkg import Package  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTORY = os.path.join(ROOT, "inventory")
PRESETS = os.path.join(INVENTORY, "order_presets.csv")
ROSTERS = os.path.join(INVENTORY, "map_rosters.csv")
CLASSES = os.path.join(INVENTORY, "classes.csv")
PROPERTIES = os.path.join(INVENTORY, "class_properties.csv")

OUT = os.path.join(INVENTORY, "map_presets.csv")
CENSUS = os.path.join(INVENTORY, "map_preset_census.csv")

PROPERTIES_BY_TAG = (("MovePreset", "MoveOrder"), ("ShootPreset", "ShootOrder"),
                     ("EngagementPreset", "EngagementOrder"))
FAMILY = dict(PROPERTIES_BY_TAG)
NAMES = tuple(p for p, _f in PROPERTIES_BY_TAG)

HEADER = ["map", "carrier", "carrier_class", "property", "family", "preset_class", "archetype", "status",
          "detail", "payload_props", "target_class", "target_status"]
CENSUS_HEADER = ["property", "family", "preset_class", "overrides", "cleared", "maps", "payloads",
                 "payload_props", "target_tags", "target_resolved", "carriers"]
STATUSES = ("resolved", "cleared", "not-object", "unresolved")


def load(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def split_ref(value):
    """`MOVE_ORDER_Flee'MOVE_ORDER_Flee3'` -> (`MOVE_ORDER_Flee`, `MOVE_ORDER_Flee3`), or None."""
    if not isinstance(value, str) or value.count("'") != 2:
        return None
    cls, actor = value.split("'")[0], value.split("'")[1]
    if not cls or not actor.startswith(cls) or not actor[len(cls):].isdigit():
        return None
    return cls, actor


def written_props(pkg, ps, index, cache):
    """The block an export carries, read once per export (values on: a target tag is a value)."""
    if index in cache:
        return cache[index]
    exp = pkg.exports[index]
    data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
    best = ps.find_block(data, pkg, record_class=exp["class"])
    props = []
    if best is not None:
        props, _end, _reason = ps.read_block(data[best[1]:], pkg, True)
    cache[index] = props
    return props


def sweep(maps_dir, outdir=None):
    """One walk of the maps. Rows in map, export and tag order; the census is grouped from them."""
    outdir = outdir or INVENTORY
    ps = load("prop_stream", "prop-stream.py")
    rows = []
    stats = collections.Counter()
    for fname in sorted(f for f in os.listdir(maps_dir) if f.lower().endswith(".unr")):
        pkg = Package(os.path.join(maps_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        map_name = fname[:-4]
        cache = {}
        # The map's own `Tag` population first: a target tag is matched against it, not resolved by index.
        tags = {}
        for i, exp in enumerate(pkg.exports):
            for p in written_props(pkg, ps, i, cache):
                if p["name"] != "Tag":
                    continue
                value = p.get("value")
                if isinstance(value, str) and value and value != "None":
                    tags.setdefault(value, pkg.class_name_of(exp))
        stats["maps"] += 1
        for i, exp in enumerate(pkg.exports):
            props = cache.get(i, [])
            for p in props:
                if p["name"] not in NAMES:
                    continue
                property_name = p["name"]
                family = FAMILY[property_name]
                val, ref = p.get("value"), p.get("ref")
                archetype = preset_class = detail = payload = target_class = target_status = ""
                status = "resolved"
                got = split_ref(val)
                if ref == 0 and (val in (None, "None", "'None'")):
                    status = "cleared"
                    detail = "object reference to None"
                elif got is None:
                    status = "not-object"
                    detail = "type=%s" % (p.get("type"),)
                elif not isinstance(ref, int) or not (0 < ref <= len(pkg.exports)):
                    status = "unresolved"
                    detail = "ref %r is not an export" % (ref,)
                else:
                    target = pkg.exports[ref - 1]
                    if pkg.class_name_of(target) != got[0] or pkg.name(target["name"]) != got[1]:
                        status = "unresolved"
                        detail = "ref %d lands on %s/%s" % (ref, pkg.class_name_of(target),
                                                            pkg.name(target["name"]))
                if status == "resolved":
                    preset_class, archetype = got
                    tprops = written_props(pkg, ps, ref - 1, cache)
                    payload = "|".join(sorted({q["name"] for q in tprops}))
                    for q in tprops:
                        if q["name"] != "TargetTag":
                            continue
                        value = q.get("value")
                        if isinstance(value, str) and value in tags:
                            target_status = "resolved"
                            target_class = tags[value]
                        else:
                            target_status = "unresolved"
                        break
                stats["tags"] += 1
                stats["status:" + status] += 1
                if payload:
                    stats["payload"] += 1
                if target_status == "resolved":
                    stats["target_resolved"] += 1
                rows.append([map_name, pkg.name(exp["name"]), pkg.class_name_of(exp), property_name, family,
                             preset_class, archetype, status, detail, payload, target_class, target_status])
        print("%-22s %4d preset tags" % (map_name, sum(1 for r in rows if r[0] == map_name)))
        sys.stdout.flush()
    census = group(rows)
    if outdir:
        write_csv(os.path.join(outdir, "map_presets.csv"), HEADER, rows)
        write_csv(os.path.join(outdir, "map_preset_census.csv"), CENSUS_HEADER, census)
    return rows, census, stats


def group(rows):
    """Per (property, preset class): the counts the page quotes, grouped here so --report and the doc agree."""
    order = {name: i for i, (name, _f) in enumerate(PROPERTIES_BY_TAG)}
    buckets = {}
    for r in rows:
        row = dict(zip(HEADER, r))
        if row["status"] not in ("resolved", "cleared"):
            continue
        key = (row["property"], row["preset_class"])
        b = buckets.setdefault(key, {"overrides": 0, "cleared": 0, "maps": set(), "payloads": 0,
                                     "props": collections.Counter(), "targets": 0, "resolved": 0,
                                     "carriers": collections.Counter(), "family": row["family"]})
        if row["status"] == "resolved":
            b["overrides"] += 1
            b["maps"].add(row["map"])
            b["carriers"][row["carrier_class"]] += 1
            if row["payload_props"]:
                b["payloads"] += 1
                for name in row["payload_props"].split("|"):
                    b["props"][name] += 1
            if row["target_status"]:
                b["targets"] += 1
            if row["target_status"] == "resolved":
                b["resolved"] += 1
        elif row["status"] == "cleared":
            b["cleared"] += 1
            b["carriers"][row["carrier_class"]] += 1
    out = []
    for (property_name, preset_class), b in buckets.items():
        out.append([property_name, b["family"], preset_class, b["overrides"], b["cleared"], len(b["maps"]),
                    b["payloads"], "|".join("%s:%d" % kv for kv in sorted(b["props"].items())),
                    b["targets"], b["resolved"],
                    "|".join("%s:%d" % kv for kv in sorted(b["carriers"].items()))])
    out.sort(key=lambda r: (order.get(r[0], 9), r[2]))
    return out


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print("wrote %s (%d rows)" % (path, len(rows)))


def read_csv(path, header):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return None, "is empty"
    if rows[0] != header:
        return None, "header is %r, not %r" % (rows[0][:3], header[:3])
    return rows[1:], ""


def preset_classes(path=None):
    """`preset class -> family` from the class-side census: which presets exist, and each one's family."""
    out = {}
    try:
        with open(path or PRESETS, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("kind") == "preset":
                    out[row["class"]] = row["family"]
    except FileNotFoundError:
        pass
    return out


def declared_chain():
    """`class -> the property names it and its ancestors declare`, across packages."""
    supers, props = {}, collections.defaultdict(set)
    try:
        with open(CLASSES, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                supers[row["class"]] = row["super"]
    except FileNotFoundError:
        pass
    try:
        with open(PROPERTIES, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                props[row["class"]].add(row["property"])
    except FileNotFoundError:
        pass
    out, memo = props, {}

    def walk(cls, depth=0):
        if cls in memo:
            return memo[cls]
        memo[cls] = set()          # a cycle guard, not an answer: filled below
        names = set(out.get(cls, ()))
        super_name = supers.get(cls, "")
        if super_name and depth < 64:
            names |= walk(super_name, depth + 1)
        memo[cls] = names
        return names

    for cls in set(props) | set(supers):
        walk(cls)
    return memo


def roster_override_counts():
    """How many placed rosters override each preset property, from the committed roster census."""
    out = collections.Counter()
    try:
        with open(ROSTERS, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                for name in (row.get("overrides") or "").split("|"):
                    if name in NAMES:
                        out[name] += 1
    except FileNotFoundError:
        pass
    return out


def check(outdir=None):
    """Everything the two artifacts say about themselves and about the censuses they join. No dump."""
    outdir = outdir or INVENTORY
    fails = []
    rows, why = read_csv(os.path.join(outdir, "map_presets.csv"), HEADER)
    if rows is None:
        return ["map_presets.csv: %s" % why]
    census, why = read_csv(os.path.join(outdir, "map_preset_census.csv"), CENSUS_HEADER)
    if census is None:
        fails.append("map_preset_census.csv: %s" % why)
        census = []
    known = preset_classes()
    declared = declared_chain()
    seen_status = collections.Counter()
    for r in rows:
        row = dict(zip(HEADER, r))
        status = row["status"]
        if status not in STATUSES:
            fails.append("map_presets.csv: %s/%s is %r" % (row["map"], row["carrier"], status))
            continue
        seen_status[status] += 1
        if row["property"] not in NAMES:
            fails.append("map_presets.csv: %s/%s names %r" % (row["map"], row["carrier"], row["property"]))
            continue
        if row["family"] != FAMILY[row["property"]]:
            fails.append("map_presets.csv: %s/%s has family %r" % (row["map"], row["carrier"], row["family"]))
        if status == "resolved" and known and row["preset_class"] not in known:
            fails.append("map_presets.csv: %s/%s names %r, which the preset census does not declare"
                         % (row["map"], row["carrier"], row["preset_class"]))
        if status == "resolved":
            if not row["archetype"].startswith(row["preset_class"]):
                fails.append("map_presets.csv: %s/%s archetype %r is not %s"
                             % (row["map"], row["carrier"], row["archetype"], row["preset_class"]))
            if known and known.get(row["preset_class"]) != row["family"]:
                fails.append("map_presets.csv: %s/%s names %s as a %s preset"
                             % (row["map"], row["carrier"], row["preset_class"], row["family"]))
            for name in [n for n in row["payload_props"].split("|") if n]:
                if name not in declared.get(row["preset_class"], set()):
                    fails.append("map_presets.csv: %s/%s archetype sets %r, which %s does not declare"
                                 % (row["map"], row["carrier"], name, row["preset_class"]))
            if row["payload_props"] and not row["payload_props"].split("|") == sorted(
                    set(row["payload_props"].split("|"))):
                fails.append("map_presets.csv: %s/%s payload names are not sorted and unique"
                             % (row["map"], row["carrier"]))
        else:
            if row["archetype"] or row["payload_props"]:
                fails.append("map_presets.csv: %s/%s is %r and carries an archetype or a payload"
                             % (row["map"], row["carrier"], status))
        if row["target_status"] not in ("", "resolved", "unresolved"):
            fails.append("map_presets.csv: %s/%s has target_status %r"
                         % (row["map"], row["carrier"], row["target_status"]))
        if (row["target_status"] == "resolved") != bool(row["target_class"]):
            fails.append("map_presets.csv: %s/%s target %r carries class %r"
                         % (row["map"], row["carrier"], row["target_status"], row["target_class"]))
        if row["target_status"] and "TargetTag" not in row["payload_props"].split("|"):
            fails.append("map_presets.csv: %s/%s has a target without a TargetTag tag"
                         % (row["map"], row["carrier"]))
    # The census is grouped from the rows, so re-derive it and compare: one read, two artifacts.
    again = {tuple(r[:3]): r for r in group(rows)}
    if len(again) != len(census):
        fails.append("map_preset_census.csv: %d rows, the per-tag artifact groups into %d"
                     % (len(census), len(again)))
    for r in census:
        key = tuple(r[:3])
        if key not in again:
            fails.append("map_preset_census.csv: %s/%s is not a group of the per-tag artifact"
                         % (r[0], r[2]))
            continue
        if [str(x) for x in r[3:]] != [str(x) for x in again[key][3:]]:
            fails.append("map_preset_census.csv: %s/%s counts differ from the per-tag artifact"
                         % (r[0], r[2]))
    # The placed-roster half must be the roster census's own override counts, per property.
    carried = collections.Counter(r[3] for r in rows
                                  if r[7] in ("resolved", "cleared") and r[2].startswith("SQUAD_"))
    for name in NAMES:
        if carried.get(name, 0) != roster_override_counts().get(name, 0):
            fails.append("map_presets.csv: %d placed-roster %s tags, map_rosters.csv has %d"
                         % (carried.get(name, 0), name, roster_override_counts().get(name, 0)))
    return fails


def report(rows=None, census=None, stats=None):
    rows = rows if rows is not None else (read_csv(OUT, HEADER)[0] or [])
    census = census if census is not None else (read_csv(CENSUS, CENSUS_HEADER)[0] or [])
    stats = stats or collections.Counter(r[7] for r in rows)
    print("%d preset tags over %d places: %s"
          % (len(rows), len({(r[0], r[1]) for r in rows}),
             ", ".join("%s %d" % (k, stats[k]) for k in STATUSES if stats[k])))
    print("%d preset classes named (the class side publishes %d)" % (len({r[5] for r in rows if r[5]}),
                                                                     len(preset_classes())))
    payload = collections.Counter()
    for r in census:
        for kv in r[7].split("|"):
            if kv:
                name, n = kv.rsplit(":", 1)
                payload[name] += int(n)
    print("payload properties over %d archetypes: %s"
          % (sum(int(r[6]) for r in census), ", ".join("%s %d" % kv for kv in payload.most_common())))
    print("target tags %d, %d resolve to a placed actor"
          % (sum(int(r[8]) for r in census), sum(int(r[9]) for r in census)))
    carriers = collections.Counter()
    for r in census:
        for kv in r[10].split("|"):
            if kv:
                name, n = kv.rsplit(":", 1)
                carriers[name] += int(n)
    print("carrier classes %d: %s" % (len(carriers), ", ".join("%s %d" % kv for kv in carriers.most_common(8))))
    for r in census:
        print("  %-20s %-26s overrides %4d  cleared %2d  maps %2d  payload %3d  targets %3d/%3d"
              % (r[0], r[2], int(r[3]), int(r[4]), int(r[5]), int(r[6]), int(r[9]), int(r[8])))


def doc_block(census):
    lines = ["| property | preset | overrides | cleared | maps | payload archetypes | targets |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for r in census:
        targets = "%s/%s" % (r[9], r[8]) if int(r[8]) else "-"
        preset = "`%s`" % r[2] if r[2] else "*(none)*"
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s |"
                     % (r[0], preset, r[3], r[4], r[5], r[6], targets))
    return "\n".join(lines)


def doc_target(path, block, check_only=False):
    start, end = "<!-- generated:map-presets -->", "<!-- /generated:map-presets -->"
    if not os.path.exists(path):
        print("FAIL %s: no such page" % path)
        return 1
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if start not in text or end not in text:
        print("FAIL %s: no %s markers" % (path, start))
        return 1
    head, rest = text.split(start, 1)
    _old, tail = rest.split(end, 1)
    new = head + start + "\n" + block + "\n" + end + tail
    if check_only:
        if new != text:
            print("FAIL %s: the generated block is stale (run --write-doc)" % path)
            return 1
        print("ok   %s: the map-presets block is on the artifacts" % path)
        return 0
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)
    print("wrote %s" % path)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", nargs="?", help="the dump's Maps directory (not needed for --check)")
    ap.add_argument("-o", "--out", help="directory for the two artifacts (usually inventory)")
    ap.add_argument("--report", action="store_true", help="the counts the page quotes, from the artifacts")
    ap.add_argument("--write-doc", metavar="PAGE", help="render the page's generated block")
    ap.add_argument("--check-doc", metavar="PAGE", help="check that block instead of writing it")
    ap.add_argument("--check", action="store_true", help="the committed artifacts, no dump")
    args = ap.parse_args()

    if args.check and args.path:
        tmp = tempfile.mkdtemp(prefix="mappresets")
        try:
            sweep(args.path, tmp)
            for name in ("map_presets.csv", "map_preset_census.csv"):
                with open(os.path.join(tmp, name), "rb") as fh:
                    new = fh.read()
                with open(os.path.join(INVENTORY, name), "rb") as fh:
                    old = fh.read()
                if new != old:
                    print("FAIL map-presets: inventory/%s drifted (%d vs %d bytes)"
                          % (name, len(new), len(old)))
                    return 1
        finally:
            for name in os.listdir(tmp):
                os.unlink(os.path.join(tmp, name))
            os.rmdir(tmp)
        print("ok   map-presets: inventory/map_presets.csv and map_preset_census.csv reproduce")
        return 0
    if args.check:
        fails = check()
        for f in fails:
            print("FAIL map-presets: %s" % f)
        if fails:
            return 1
        rows = read_csv(OUT, HEADER)[0] or []
        print("ok   map-presets: %d tags agree with the preset and roster censuses and with each other"
              % len(rows))
        return 0
    if args.write_doc or args.check_doc:
        census = read_csv(CENSUS, CENSUS_HEADER)[0] or []
        return doc_target(args.write_doc or args.check_doc, doc_block(census),
                          check_only=bool(args.check_doc))
    if args.report:
        report()
        return 0
    if not args.path:
        ap.error("a Maps directory is needed unless --check/--report/--write-doc")
    rows, census, stats = sweep(args.path, args.out)
    report(rows, census, stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
