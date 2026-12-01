#!/usr/bin/env python3
"""How much of the script tree the shipped content actually reaches (PLAN 5.6, cut-content evidence).

`docs/CUT_CONTENT.md` argues from missions, audio and maps. This answers the same question from the other
end: for every one of the 2,319 classes, is anything in the dump built out of it? Four evidence sources,
all committed:

  * `inventory/map_export_classes.csv` — the class is placed in a `.unr` (and how often, per map kind), keyed by
    **(package, class)**: a map's class import names the declaring package, so the one name two packages declare
    lands on the row that map places and not on both (U49). `inventory/map_actors.csv`, UELib's reading of the
    same maps, is the **control** — the run refuses if the two disagree on any class name.
  * `inventory/squad_scripts.csv`   — a map names it as a squad/encounter script (spawner convention)
  * `inventory/checkpoint_summary.csv` — the class appears in a `.sgs` snapshot, so a running game held one
  * `inventory/classes.csv`         — the class has a subclass that is reached by one of the above
  * `inventory/script_class_refs.csv` — a script names the class in code (a `class'X'` literal or a cast target)
  * `inventory/class_properties.csv` — a script declares a variable, parameter or return of the class's type
  * `inventory/defaults_refs.csv`  — a reached class's `defaultproperties` names the class in a `class'X'` value
  * `inventory/config_class_refs.csv` — a shipped tuning INI names the class in a `config` `Class<...>` value

The last two script-side labels are the script's side of the same question: the content can never place a class
that no script names, and a class some script names is one a rebuild has to carry even when nothing instantiates
it. They are weaker evidence than placement -- a `DynamicCast` target is a test, not a use -- so they are their
own two labels and never upgrade a class past `code-referenced`.

The defaults channel is the one the seven content artifacts cannot see: a pawn's `InventoryClasses`, a
projectile's `ExplosionEmitter` and a spawner's member list are class literals that no map spells, so a class
named only there is instantiated every time the class *carrying* the value is. It is therefore evidence of the
same strength as placement, but only through a class that is itself reached -- hence a closure: the seeds are
the content-reached classes and one hop is one defaults reference (`--defaults_depth`). A class named only
from a class nothing reaches stays `code-referenced`/`unreferenced` and the artifact carries its count in
`defaults_refs`, so the frontier is visible without claiming it.

A class reached by nothing is *not* automatically cut content: it can be an abstract base the content never
instantiates, a native shell, or a class only reachable through a default property of a class the content never
reaches. That is why the report counts the classes and names the mechanism rather than calling each one cut.

The tuning INI is a value store per class, and a `Class<...>` key is a class literal the loader applies when the
class loads: `BulletEmitterClass=class'sharpeffects.WE_BulletHit_Grass'` on a surface's own section names a class
the engine instantiates on a bullet impact. It is `defaults_refs.csv` one file over, so it is a label of its own
(`config-named`) and never content reach: naming is what the artifact proves, and the carrier's own reach decides
whether the value fires -- a class named only from a carrier nothing reaches stays `config-named`, exactly as a
`DynamicCast` target stays `code-referenced`.

Two more naming stores close the "nothing can see it" tier from the two directions `docs/CUT_CONTENT.md` named as
uncensused, and both are read from committed artifacts so this tool stays dump-free:

  * `inventory/class_native_roster.csv` -- the image's own C++ type names (`USGScreenMenuPause`, `intUFooexecBar`).
    A class whose type is in `default.xbe` has its implementation in the build: `native-compiled`, an
    implementation label and not reach.
  * `inventory/map_class_refs.csv` -- a `.unr` import table names the class while no export of that map
    instantiates it or a descendant. A shipped level holds the class literal, so `map-named` outranks a
    `config` value (the carrier is content) and still does not claim instantiation. The census carries the
    **package** the map's own import chain names (U49), so the channel is joined on the (package, class) pair:
    a map holding `StargateContent.ACTION_ChangeVehicleStatus` while placing `StargateGame`'s must not make the
    one it places look merely named.

Precedence after this: content > `defaults-reached` > `code-referenced` > `native-compiled` > `map-named` >
`config-named` > `type-referenced` > `unreferenced`.

    python3 tools/class-reach.py -o inventory     # writes inventory/class_reach.csv
    python3 tools/class-reach.py --check          # what `make ci` runs
"""
import argparse
import collections
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP_PREFIXES = ("DM-", "CTF-", "SGCTF-")
# The labels that mean the content instantiates the class, i.e. the seeds of any closure over references.
CONTENT = ("placed", "squad-script", "checkpoint", "base-of-content")


def rows(name):
    path = os.path.join(ROOT, "inventory", name)
    if not os.path.isfile(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def multiplayer(map_name):
    return any(map_name.startswith(p) for p in MP_PREFIXES)


def build():
    classes = rows("classes.csv")
    children = collections.defaultdict(set)
    for r in classes:
        if r["super"]:
            children[r["super"]].add(r["class"])

    # The placements, keyed by **(package, class)** (U49). `map_export_classes.csv` carries the package a
    # map's own class import names, so the one class name two packages declare lands on the row a map
    # actually places instead of being counted on both -- `ACTION_ChangeVehicleStatus` was 3 placements for
    # `StargateContent` and 3 for `StargateGame`, and only the second is real. `map_actors.csv` (UELib's
    # reader, no package column) stays the control: the two are compared by name below and the run refuses
    # rather than shipping a census whose two readers disagree.
    placed = collections.Counter()
    mission = collections.Counter()
    mp = collections.Counter()
    placed_total = collections.Counter()
    maps_by_class = collections.defaultdict(set)
    for r in rows("map_export_classes.csv"):
        name, cls, pkg = r["map"], r["class"], r["package"]
        count = int(r["count"])
        placed[(pkg, cls)] += count
        placed_total[cls] += count
        maps_by_class[cls].add(name)
        (mp if multiplayer(name) else mission)[(pkg, cls)] += count
    control = collections.Counter()
    for r in rows("map_actors.csv"):
        control[r["class"]] += int(r["count"])
    if placed_total != control:
        differing = sorted(k for k in set(placed_total) | set(control)
                           if placed_total[k] != control[k])
        sys.exit("map_export_classes.csv and map_actors.csv disagree on %d class name(s), first %s"
                 % (len(differing), differing[:5]))

    squads = collections.Counter()
    for r in rows("squad_scripts.csv"):
        squads[r["squad_script"]] += int(r.get("spawners") or 1)

    checkpoints = collections.Counter()
    for r in rows("checkpoint_summary.csv"):
        checkpoints[r["class"]] += int(r.get("instances") or 0)

    # The script side: a class literal or cast target in bytecode, and a declared type in a property table.
    code_refs = collections.Counter()
    for r in rows("script_class_refs.csv"):
        if r["target_class"] == "Class" and r["target"]:
            code_refs[r["target"]] += 1
    known = {r["class"] for r in classes}
    type_refs = collections.Counter()
    for r in rows("class_properties.csv"):
        if r["friendly_type"] in known:
            type_refs[r["friendly_type"]] += 1

    # The defaults channel: a `class'X'` value in a block whose class the sweep rendered clean. The graph is
    # keyed on class names like every other channel (a name declared in two packages is one row here and one
    # target there), and only class literals are edges -- an object value names a resource, not an instance.
    literal_refs = collections.Counter()
    edges = collections.defaultdict(set)
    for r in rows("defaults_refs.csv"):
        if r.get("kind") != "class-literal":
            continue
        literal_refs[r["target_class"]] += int(r.get("refs") or 0)
        edges[r["source_class"]].add(r["target_class"])

    # The config channel: a `config` `Class<...>` key in a shipped tuning INI, already filtered to the values the
    # loader applies (own-file section, config key, declared type) by `tools/config-class-refs.py`. Naming
    # evidence like a code reference, and the carrier has to be reached for the value to fire.
    config_refs = collections.Counter()
    config_edges = collections.defaultdict(set)
    for r in rows("config_class_refs.csv"):
        config_refs[r["target_class"]] += 1
        config_edges[r["class"]].add(r["target_class"])

    # The native roster: a class the image compiles has a C++ type name of its own. Implementation evidence --
    # the build carries the code -- and not instantiation, so it is a label like the two value stores.
    native = {r["class"]: r for r in rows("class_native_roster.csv")}
    # The map channel: per (map, class) whether that map instantiates it. `map_refs` counts the maps whose
    # import table names the class; `map_placed` the maps that export it or a descendant.
    map_refs = collections.Counter()
    map_placed = collections.Counter()
    for r in rows("map_class_refs.csv"):
        pair = (r["package"], r["class"])
        map_refs[pair] += 1
        if r["here"] == "instantiated":
            map_placed[pair] += 1

    out = []
    for r in classes:
        cls = r["class"]
        here = placed[(r["package"], cls)]
        direct = "placed" if here else ("squad-script" if squads[cls] else
                                               ("checkpoint" if checkpoints[cls] else ""))
        reach = direct
        if not reach:
            # A base class is reached through its subclasses: the content instantiates one of them and the
            # base's script is what runs.
            stack, seen, base = [cls], {cls}, False
            while stack and not base:
                cur = stack.pop()
                for kid in children.get(cur, ()):
                    if kid in seen:
                        continue
                    seen.add(kid)
                    if placed_total[kid] or squads[kid] or checkpoints[kid]:
                        base = True
                        break
                    stack.append(kid)
            if base:
                reach = "base-of-content"
            elif code_refs[cls]:
                reach = "code-referenced"
            elif type_refs[cls]:
                reach = "type-referenced"
            else:
                reach = "unreferenced"
        key = (r["package"], cls)
        kind = "mp" if placed[key] and not mission[key] else ("mission" if mission[key] else "")
        out.append({"package": r["package"], "class": cls, "super": r["super"],
                    "native_only": r["native_only"], "subclasses": len(children.get(cls, ())),
                    "placed_actors": here, "mission_actors": mission[key], "mp_actors": mp[key],
                    "maps": len(maps_by_class.get(cls, ())), "squad_refs": squads[cls],
                    "checkpoint_instances": checkpoints[cls], "code_refs": code_refs[cls],
                    "type_refs": type_refs[cls], "placed_kind": kind, "reach": reach})

    # One hop of the closure is one defaults reference, and only a class the content reaches may start a chain:
    # the value is instantiated when the carrying class is, not before. The config channel walks in the same
    # pass and from the same seeds, so `defaults_depth` counts a hop whichever value store carried it.
    depth = {r["class"]: 0 for r in out if r["reach"] in CONTENT}
    frontier = sorted(depth)
    while frontier:
        nxt = []
        for src in frontier:
            for tgt in edges.get(src, ()):
                if tgt in depth:
                    continue
                depth[tgt] = depth[src] + 1
                nxt.append(tgt)
            for tgt in config_edges.get(src, ()):
                if tgt in depth:
                    continue
                depth[tgt] = depth[src] + 1
                nxt.append(tgt)
        frontier = sorted(nxt)
    for r in out:
        d = depth.get(r["class"])
        if d and r["reach"] in ("code-referenced", "type-referenced", "unreferenced"):
            # A class literal a reached class sets is an instantiation, which outranks a cast and is the first
            # evidence an `unreferenced` class has at all; a class the content places keeps its own label.
            r["reach"] = "defaults-reached"
        elif r["reach"] in ("type-referenced", "unreferenced"):
            # The naming ladder, strongest first: a C++ type in the image is an implementation, a map's own
            # class literal is shipped content one step from instantiation, and a tuning value is the same
            # evidence one file weaker. Each outranks a declared type, which says only that a variable exists.
            if r["class"] in native:
                r["reach"] = "native-compiled"
            elif map_refs[(r["package"], r["class"])] and not map_placed[(r["package"], r["class"])]:
                r["reach"] = "map-named"
            elif config_refs[r["class"]]:
                r["reach"] = "config-named"
        r["defaults_refs"] = literal_refs[r["class"]]
        r["defaults_depth"] = d if d is not None else ""
        r["config_refs"] = config_refs[r["class"]]
        r["native_copy"] = 1 if r["class"] in native else 0
        r["exec_thunks"] = int(native[r["class"]]["exec_thunks"]) if r["class"] in native else 0
        r["map_refs"] = map_refs[(r["package"], r["class"])]
        r["map_placed"] = map_placed[(r["package"], r["class"])]
    return out


COLUMNS = ["package", "class", "super", "native_only", "subclasses", "placed_actors", "mission_actors",
           "mp_actors", "maps", "squad_refs", "checkpoint_instances", "code_refs", "type_refs", "placed_kind",
           "reach", "defaults_refs", "defaults_depth", "config_refs", "native_copy", "exec_thunks",
           "map_refs", "map_placed"]


def write(rows_out, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "class_reach.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows_out:
            w.writerow(r)
    print("wrote %s" % path)
    return path


def summarise(rows_out):
    tally = collections.Counter(r["reach"] for r in rows_out)
    total = len(rows_out)
    for key in ("placed", "squad-script", "checkpoint", "base-of-content", "defaults-reached", "code-referenced",
                "native-compiled", "map-named", "config-named", "type-referenced", "unreferenced"):
        print("%-16s %5d  %5.1f%%" % (key, tally[key], 100.0 * tally[key] / total if total else 0.0))
    reached = sum(1 for r in rows_out if r["reach"] in CONTENT + ("defaults-reached",))
    print("reached by content: %d of %d (%.1f%%)" % (reached, total, 100.0 * reached / total if total else 0))
    hops = collections.Counter(r["defaults_depth"] for r in rows_out if r["reach"] == "defaults-reached")
    print("reached through a defaults value: %s (one hop is a placed/checkpoint class's own class literal)"
          % ", ".join("depth %s: %d" % (k, v) for k, v in sorted(hops.items())))
    named_cfg = [r for r in rows_out if r["reach"] == "config-named"]
    print("named by a tuning config value and by nothing else: %d (%d naming rows over %d classes)"
          % (len(named_cfg), sum(int(r["config_refs"]) for r in rows_out), len({r["class"] for r in rows_out
                                                                               if int(r["config_refs"])})))
    script_only = [r for r in rows_out if r["reach"] in ("code-referenced", "type-referenced")]
    print("named by a script but placed by nothing: %d (%d in code, %d as a declared type)"
          % (len(script_only), sum(1 for r in script_only if r["reach"] == "code-referenced"),
             sum(1 for r in script_only if r["reach"] == "type-referenced")))
    native_lab = [r for r in rows_out if r["reach"] == "native-compiled"]
    print("compiled into the image and named by nothing else: %d (%d of them state native exec thunks, %d thunks)"
          % (len(native_lab), sum(1 for r in native_lab if int(r["exec_thunks"])),
             sum(int(r["exec_thunks"]) for r in native_lab)))
    map_lab = [r for r in rows_out if r["reach"] == "map-named"]
    print("named by a map's import table and instantiated by no map: %d (%d naming rows over %d classes)"
          % (len(map_lab), sum(int(r["map_refs"]) for r in map_lab), len({r["class"] for r in map_lab})))
    unref = [r for r in rows_out if r["reach"] == "unreferenced"]
    by_pkg = collections.Counter(r["package"] for r in unref)
    print("unreferenced by package: %s" % by_pkg.most_common(8))
    named = [r for r in unref if r["defaults_refs"]]
    print("unreferenced but named by a class literal whose carrier is not reached: %d "
          "(%d values over %d classes)" % (len(named), sum(r["defaults_refs"] for r in named),
                                           len({r["class"] for r in named})))
    return tally


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true", help="diff a fresh run against the committed CSV")
    args = ap.parse_args()
    rows_out = build()
    if args.check:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            new = open(write(rows_out, tmp), "rb").read()
        old = open(os.path.join(ROOT, "inventory", "class_reach.csv"), "rb").read()
        if new != old:
            for n, (a, b) in enumerate(zip(new.splitlines(), old.splitlines()), start=1):
                if a != b:
                    sys.exit("inventory/class_reach.csv drifted at line %d: %r != %r" % (n, a, b))
            sys.exit("inventory/class_reach.csv drifted (length %d vs %d)" % (len(new), len(old)))
        print("ok   class-reach: inventory/class_reach.csv reproduces")
        return 0
    write(rows_out, args.out)
    summarise(rows_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
