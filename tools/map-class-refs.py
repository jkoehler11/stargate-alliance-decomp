#!/usr/bin/env python3
"""Which classes a map's package names but never instantiates (PLAN 3.4 / 5.6, the map-assembly store).

`docs/CUT_CONTENT.md`'s reach census asks, for each class, whether anything in the dump is built out of it, and
`inventory/map_actors.csv` answers the *placement* half: an export of that class. A map package carries a second
reading that placement cannot see -- its **import table**. A `.unr` imports an object only because something
inside the package references it, so a `Class` import whose class no export of that map instantiates is a class
literal the level data holds without ever placing an actor of it: a destructible prop's smashed form, a
surface's impact effect, a formation a spawner switches to. That is the store the page called "a map-assembly
reference", and this is its census.

**A named class is a (package, class) pair, not a name** (U49, the same field read the placement census took).
A class reference is an import whose `ClassPackage`/`ClassName` name `Class` and whose OuterIndex is the
**package** import that declares it, so `ACTION_ChangeVehicleStatus` -- a name both `StargateContent` and
`StargateGame` declare -- resolves to the one this map's own table names. The package column is what lets the
`map-named` label in `inventory/class_reach.csv` say *whose* class a level holds; a name-keyed census could
only say that some package's class of that name is named.

The carrier rule is measured per map, not globally: a class is *instantiated in that map* when the map exports
an object of it **or of a descendant** (a placed `StargateCar` is an `APC` slot, and the base's script runs),
and only the maps that name a class without instantiating it are counted in `map_refs`. Nine names in these
import tables are engine objects outside the eighteen script packages (`Level`, `Model`, `Polys`,
`StaticMeshInstance`, …); they are reported as `not-in-tree`, with the package the map names, rather than
silently dropped, because a reader joining on class name would otherwise think the map names fewer classes
than it does.

    python3 tools/map-class-refs.py DUMP/Maps -o inventory
    python3 tools/map-class-refs.py --check       # synthetic packages + the committed artifact's own rule

Artifact `inventory/map_class_refs.csv`: one row per (map, package, class) with `here` = `instantiated` or
`named-only`, `via` naming the exported class that instantiates it and `via_package` the package that declares
that export's class. Class names only: no actor names, no property values.
"""
import argparse
import collections
import csv
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from ue2pkg import Package, canonical_packages  # noqa: E402

ARTIFACT = os.path.join(ROOT, "inventory", "map_class_refs.csv")
COLUMNS = ["map", "package", "class", "here", "via", "via_package"]


def index(rows):
    """`{(casefolded package, class): row}` from `inventory/classes.csv`'s rows.

    Keyed on the casefolded package because a map spells one package differently from its file
    (`Gameplay` for `GamePlay.u`) and UE2 matches object names case-insensitively; the row keeps the file's
    spelling, which is what every other artifact in `inventory/` uses.
    """
    return {(r["package"].casefold(), r["class"]): r for r in rows}


def ancestors(classes, key):
    """The class and every superclass above it, as `(package, class)` pairs, refusing a cycle.

    The parent is a **pair** too: `StargateContent`'s actions say `package_of_super=Gameplay`,
    `super=ScriptedAction`, and only the casefolded pair finds `GamePlay.ScriptedAction`. Walking the name
    alone would step into the other package's `ScriptedAction` -- which is the failure the flat rule in
    `check()` still demonstrates.
    """
    out, seen, cur = [], set(), key
    while cur in classes and cur not in seen and len(out) < 64:
        seen.add(cur)
        row = classes[cur]
        out.append((row["package"], row["class"]))
        if not row["super"]:
            break
        cur = (row["package_of_super"].casefold(), row["super"])
    return out


def census(classes, packages):
    """`packages` is {map: (imported pairs, exported pairs)} -> rows, the named-only index and the summary.

    Pure: the dump is read by the caller, so `--check` can drive this with synthetic maps.
    """
    rows, notin = [], collections.defaultdict(set)
    named = collections.defaultdict(set)
    for map_name in sorted(packages):
        imported, exported = packages[map_name]
        placed = {}
        # A class the map exports itself is instantiated by its own actor, and that is the answer `via` must
        # give: without this pass the first placed descendant alphabetically would shadow it, and `via` would
        # name a subclass while the map holds an instance of the class (the old artifact chose its `via` in
        # set-iteration order, so its `via` was not a function of the map).
        for pair in sorted(exported):
            key = (pair[0].casefold(), pair[1])
            if key in classes:
                placed[key] = pair
        for pair in sorted(exported):
            for anc in ancestors(classes, (pair[0].casefold(), pair[1])):
                placed.setdefault((anc[0].casefold(), anc[1]), pair)
        for pair in sorted(imported):
            key = (pair[0].casefold(), pair[1])
            if key not in classes:
                notin[pair].add(map_name)
                continue
            via = placed.get(key)
            row = {"map": map_name, "package": classes[key]["package"], "class": classes[key]["class"],
                   "here": "instantiated" if via else "named-only",
                   "via": via[1] if via else "", "via_package": via[0] if via else ""}
            rows.append(row)
            if not via:
                named[(row["package"], row["class"])].add(map_name)
    here = collections.Counter(r["here"] for r in rows)
    # A name this map holds in one package while it instantiates the *other* package's class of that name is
    # the case the by-name artifact could not represent at all (U49): the row is named-only, the name is not.
    instantiated_names = collections.defaultdict(set)
    for r in rows:
        if r["here"] == "instantiated":
            instantiated_names[r["map"]].add(r["class"])
    split = [r for r in rows if r["here"] == "named-only" and r["class"] in instantiated_names[r["map"]]]
    summary = {"rows": len(rows), "maps": len(packages), "instantiated": here["instantiated"],
               "named_only": here["named-only"], "named_pairs": len(named),
               "named_names": len({c for _, c in named}), "split": split,
               "not_in_tree": len(notin),
               "not_in_tree_names": len({c for _, c in notin})}
    return rows, named, notin, summary


def read_map(path, canon=None):
    """One map's class census: the (package, class) pairs it names, the pairs it exports, and the refusals.

    A refusal is a reference whose package the table cannot name -- a class index of 0 (the export *is* a
    `Class`) or a chain that leaves the table. Both are counted per map rather than filed under the map's own
    package, which would invent a declarer.
    """
    pkg = Package(path)
    pkg.read_names()
    imports = pkg.read_imports()
    exports = pkg.read_exports()

    def respell(owner):
        return canon.get(owner.casefold(), owner) if canon else owner

    imported, refused_imports = set(), 0
    for i, imp in enumerate(imports):
        if imp["class"] <= 0 or pkg.name(imp["class"]) != "Class" or imp["name"] <= 0:
            continue
        owner = pkg.owner_of(-i - 1)
        if not owner:
            refused_imports += 1
            continue
        imported.add((respell(owner), pkg.name(imp["name"])))
    # An export's `class` is an object reference, not a name index: negative is the import it points at,
    # positive an earlier export, so reading it as a name index names the wrong class on every export.
    exported, refused_exports = set(), 0
    for e in exports:
        cls, owner = pkg.class_name_of(e), pkg.class_owner_of(e)
        if cls == "?" or not owner:
            refused_exports += 1
            continue
        exported.add((respell(owner), cls))
    return imported, exported, refused_imports, refused_exports


def write(rows, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "map_class_refs.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("wrote %s" % path)
    return path


def check_artifact(rows=None):
    """The committed artifact must satisfy its own rule: no named-only class is instantiated by that map.

    This is the half a structural `--check` can do without the dump. It cannot prove the artifact matches the
    dump (that needs the maps), but it does catch the failure modes that matter -- a row that says
    `named-only` while the same map instantiates the class through a descendant (what a rule keyed on the class
    name alone produces), a row whose `package` is empty (the column the U49 read added), and two rows for
    one (map, package, class) key, which is what a census that keys on the name while filing a package can
    still emit.
    """
    if rows is None:
        if not os.path.isfile(ARTIFACT):
            return None
        with open(ARTIFACT, newline="") as fh:
            rows = list(csv.DictReader(fh))
    bad = [r for r in rows if r["here"] == "named-only" and r["via"]]
    if bad:
        sys.exit("FAIL map-class-refs: %d named-only row(s) carry a via, e.g. %r" % (len(bad), bad[0]))
    missing = [r for r in rows if r["here"] == "instantiated" and not (r["via"] and r["via_package"])]
    if missing:
        sys.exit("FAIL map-class-refs: %d instantiated row(s) carry no via" % len(missing))
    nameless = [r for r in rows if not r.get("package")]
    if nameless:
        sys.exit("FAIL map-class-refs: %d row(s) name no package, e.g. %r" % (len(nameless), nameless[0]))
    seen = collections.Counter((r["map"], r["package"], r["class"]) for r in rows)
    dupes = sorted(k for k, n in seen.items() if n > 1)
    if dupes:
        sys.exit("FAIL map-class-refs: %d duplicate (map, package, class) key(s), e.g. %r"
                 % (len(dupes), dupes[0]))
    return len(rows)


def check():
    """Synthetic maps: a placed subclass instantiates its base, a bare name does not, and the rules bite."""
    classes = index([
        {"package": "Engine", "class": "Actor", "super": "", "package_of_super": ""},
        {"package": "Engine", "class": "Pawn", "super": "Actor", "package_of_super": "Engine"},
        {"package": "Engine", "class": "Scout", "super": "Pawn", "package_of_super": "Engine"},
        {"package": "Engine", "class": "Car", "super": "Actor", "package_of_super": "Engine"},
        {"package": "StargateVehicles", "class": "APC", "super": "Car", "package_of_super": "Engine"},
        {"package": "StargateGame", "class": "Barrel", "super": "Actor", "package_of_super": "Engine"},
        {"package": "StargateGame", "class": "BarrelBroken", "super": "Actor", "package_of_super": "Engine"},
        # One name two packages declare, with the parent spelled the way a map spells it (`Gameplay`).
        {"package": "StargateGame", "class": "ACTION_Vehicle", "super": "ScriptedAction",
         "package_of_super": "Gameplay"},
        {"package": "StargateContent", "class": "ACTION_Vehicle", "super": "ScriptedAction",
         "package_of_super": "Gameplay"},
        {"package": "GamePlay", "class": "ScriptedAction", "super": "Actor", "package_of_super": "Engine"},
    ])
    packages = {"M01": ({("Engine", "Car"), ("StargateGame", "Barrel"), ("StargateGame", "BarrelBroken"),
                         ("Engine", "Level"), ("StargateGame", "ACTION_Vehicle")},
                        {("StargateVehicles", "APC"), ("StargateGame", "Barrel"),
                         ("StargateGame", "ACTION_Vehicle")}),
                "M02": ({("Engine", "Scout"), ("Engine", "Car"), ("StargateContent", "ACTION_Vehicle")},
                        {("Engine", "Car")})}
    rows, named, notin, summary = census(classes, packages)
    at = {(r["map"], r["package"], r["class"]): r for r in rows}
    # A placed `APC` instantiates its base `Car`, whose parent pair is spelled `Engine`; the map still names
    # `BarrelBroken` and places nothing of it.
    assert at[("M01", "Engine", "Car")]["here"] == "instantiated", at[("M01", "Engine", "Car")]
    assert at[("M01", "Engine", "Car")]["via"] == "APC", at[("M01", "Engine", "Car")]
    assert at[("M01", "Engine", "Car")]["via_package"] == "StargateVehicles", at[("M01", "Engine", "Car")]
    assert at[("M01", "StargateGame", "BarrelBroken")]["here"] == "named-only"
    # A class the map exports itself names itself as `via`, even when a descendant is placed too: `via` is the
    # carrier's answer, and it must not be a function of iteration order.
    assert at[("M01", "StargateGame", "Barrel")]["via"] == "Barrel" and \
        at[("M01", "StargateGame", "Barrel")]["via_package"] == "StargateGame", at[("M01", "StargateGame", "Barrel")]
    # The U49 case: M01 places StargateGame's class of the name; the row it files for StargateContent's is
    # named-only, while M02 -- which places neither -- has one named-only row, not two.
    assert at[("M01", "StargateGame", "ACTION_Vehicle")]["here"] == "instantiated"
    named_only_names = {(r["map"], r["class"]) for r in rows if r["here"] == "named-only"}
    assert named_only_names == {("M01", "BarrelBroken"), ("M02", "Scout"), ("M02", "ACTION_Vehicle")}, \
        named_only_names
    assert summary["split"] == [], summary["split"]
    # The ancestor walk crosses into the other package only by the casefolded parent pair: `ScriptedAction`
    # lives in `GamePlay`, so the instantiated `ACTION_Vehicle` pairs are placed under `GamePlay`'s row, which
    # this map does not name.
    assert ("GamePlay", "ScriptedAction") not in {(r["package"], r["class"]) for r in rows}
    assert named[("StargateGame", "BarrelBroken")] == {"M01"} and named[("Engine", "Scout")] == {"M02"}, named
    assert notin == {("Engine", "Level"): {"M01"}}, notin
    # The rule must refuse to fold a same-named class without the hierarchy: with no `super` data at all,
    # `APC` no longer instantiates `Car` -- the failure the class-name-only rule makes.
    flat = {k: dict(v, super="") for k, v in classes.items()}
    rows2, _, _, _ = census(flat, packages)
    assert ("M01", "Engine", "Car") in {(r["map"], r["package"], r["class"]) for r in rows2
                                        if r["here"] == "named-only"}, rows2
    # And the artifact half of the check must fail each of its three rules.
    for bad_rows, needle in (
            ([{"map": "M01", "package": "Engine", "class": "Car", "here": "named-only", "via": "APC",
               "via_package": "StargateVehicles"}], "named-only row(s) carry a via"),
            ([{"map": "M01", "package": "", "class": "Car", "here": "instantiated", "via": "Car",
               "via_package": "Engine"}], "name no package"),
            ([{"map": "M01", "package": "Engine", "class": "Car", "here": "instantiated", "via": "Car",
               "via_package": "Engine"}] * 2, "duplicate (map, package, class) key")):
        try:
            check_artifact(bad_rows)
        except SystemExit as exc:
            assert needle in str(exc), (needle, exc)
        else:
            raise AssertionError("an artifact breaking %r was accepted" % needle)
    # The committed artifact, by the same rules (read only; `ci` runs this with no dump).
    assert (check_artifact() or 0) > 0, "inventory/map_class_refs.csv is missing"
    print("ok   map-class-refs: descendant rule, package column, not-in-tree refusal and the artifact check hold")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("maps", nargs="?", help="the dump's Maps directory")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true", help="synthetic self-test + the committed artifact's rule")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.maps:
        ap.error("the Maps directory is required unless --check is given")
    with open(os.path.join(ROOT, "inventory", "classes.csv"), newline="") as fh:
        classes = index(list(csv.DictReader(fh)))
    paths = sorted(glob.glob(os.path.join(args.maps, "*.unr")))
    if not paths:
        sys.exit("refused: no .unr under %s" % args.maps)
    canon = canonical_packages(args.maps)
    packages, refused = {}, collections.Counter()
    for path in paths:
        name = os.path.basename(path)[:-4]
        imported, exported, ref_import, ref_export = read_map(path, canon)
        packages[name] = (imported, exported)
        refused["imports"] += ref_import
        refused["exports"] += ref_export
    rows, named, notin, summary = census(classes, packages)
    write(rows, args.out)
    print("maps %d, rows %d (%d instantiated here, %d named only over %d (package, class) pairs / %d names); "
          "%d classes named by a map that never instantiates them"
          % (summary["maps"], summary["rows"], summary["instantiated"], summary["named_only"],
             summary["named_pairs"], summary["named_names"], len(named)))
    print("names outside the eighteen packages: %d over %d (package, class) pairs (%s)"
          % (summary["not_in_tree_names"], summary["not_in_tree"],
             ", ".join("%s.%s" % p for p in sorted(notin))))
    if summary["split"]:
        print("named-only rows whose class *name* this map instantiates under another package: %d (%s)"
              % (len(summary["split"]),
                 ", ".join("%s %s.%s" % (r["map"], r["package"], r["class"]) for r in summary["split"])))
    if refused:
        print("references whose package the table cannot name: %d (%s)" % (sum(refused.values()), dict(refused)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
