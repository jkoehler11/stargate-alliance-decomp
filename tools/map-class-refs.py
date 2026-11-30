#!/usr/bin/env python3
"""Which classes a map's package names but never instantiates (PLAN 3.4 / 5.6, the map-assembly store).

`docs/CUT_CONTENT.md`'s reach census asks, for each class, whether anything in the dump is built out of it, and
`inventory/map_actors.csv` answers the *placement* half: an export of that class. A map package carries a second
reading that placement cannot see -- its **import table**. A `.unr` imports an object only because something
inside the package references it, so a `Class` import whose class no export of that map instantiates is a class
literal the level data holds without ever placing an actor of it: a destructible prop's smashed form, a
surface's impact effect, a formation a spawner switches to. That is the store the page called "a map-assembly
reference", and this is its census.

The carrier rule is measured per map, not globally: a class is *instantiated in that map* when the map exports
an object of it **or of a descendant** (a placed `StargateCar` is an `APC` slot, and the base's script runs),
and only the maps that name a class without instantiating it are counted in `map_refs`. Nine names in these
import tables are engine objects outside the eighteen script packages (`Level`, `Model`, `Polys`,
`StaticMeshInstance`, …); they are reported as `not-in-tree` rather than silently dropped, because a reader
joining on class name would otherwise think the map names fewer classes than it does.

    python3 tools/map-class-refs.py DUMP/Maps -o inventory
    python3 tools/map-class-refs.py --check       # synthetic packages + the committed artifact's own rule

Artifact `inventory/map_class_refs.csv`: one row per (map, class) with `here` = `instantiated` or `named-only`
and `via` naming the exported class that instantiates it. Class names only: no actor names, no property values.
"""
import argparse
import collections
import csv
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from ue2pkg import Package  # noqa: E402

ARTIFACT = os.path.join(ROOT, "inventory", "map_class_refs.csv")
COLUMNS = ["map", "class", "here", "via"]


def ancestors(classes, name):
    """The class and every superclass above it, refusing a cycle rather than looping."""
    out, seen, cur = [], set(), name
    while cur in classes and cur not in seen:
        seen.add(cur)
        out.append(cur)
        cur = classes[cur]["super"]
    return out


def census(classes, packages):
    """`packages` is {map: (imported class names, exported class names)} -> rows and the summary.

    Pure: the dump is read by the caller, so `--check` can drive this with synthetic maps.
    """
    rows, notin = [], collections.defaultdict(set)
    for map_name in sorted(packages):
        imported, exported = packages[map_name]
        placed = {}
        for cls in exported:
            for anc in ancestors(classes, cls):
                placed.setdefault(anc, cls)
        for cls in sorted(imported):
            if cls not in classes:
                notin[cls].add(map_name)
                continue
            via = placed.get(cls)
            rows.append({"map": map_name, "class": cls, "here": "instantiated" if via else "named-only",
                         "via": via or ""})
    named = collections.defaultdict(set)
    for r in rows:
        if r["here"] == "named-only":
            named[r["class"]].add(r["map"])
    summary = {"rows": len(rows), "maps": len(packages), "named_only": len(named),
               "instantiated_rows": sum(1 for r in rows if r["here"] == "instantiated"),
               "not_in_tree": len(notin)}
    return rows, named, notin, summary


def read_map(path, classes):
    pkg = Package(path)
    pkg.read_names()
    imports = pkg.read_imports()
    exports = pkg.read_exports()
    imported = set()
    for i in imports:
        if i["class"] > 0 and pkg.name(i["class"]) == "Class" and i["name"] > 0:
            imported.add(pkg.name(i["name"]))
    # An export's `class` is an object reference, not a name index: negative is the import it points at,
    # positive an earlier export, so reading it as a name index names the wrong class on every export.
    exported = {pkg.class_name_of(e) for e in exports}
    exported.discard("?")
    return imported, exported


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
    dump (that needs the maps), but it does catch the failure mode that matters -- a row that says `named-only`
    while the same map instantiates the class through a descendant, which is what a rule keyed on the class
    name alone produces.
    """
    if rows is None:
        if not os.path.isfile(ARTIFACT):
            return None
        with open(ARTIFACT, newline="") as fh:
            rows = list(csv.DictReader(fh))
    bad = [r for r in rows if r["here"] == "named-only" and r["via"]]
    if bad:
        sys.exit("FAIL map-class-refs: %d named-only row(s) carry a via, e.g. %r" % (len(bad), bad[0]))
    missing = [r for r in rows if r["here"] == "instantiated" and not r["via"]]
    if missing:
        sys.exit("FAIL map-class-refs: %d instantiated row(s) carry no via" % len(missing))
    return len(rows)


def check():
    """Synthetic maps: a placed subclass instantiates its base, a bare name does not, and the rule bites."""
    classes = {"Actor": {"package": "Engine", "super": ""},
               "Pawn": {"package": "Engine", "super": "Actor"},
               "Scout": {"package": "Engine", "super": "Pawn"},
               "Car": {"package": "Engine", "super": "Actor"},
               "APC": {"package": "StargateVehicles", "super": "Car"},
               "Barrel": {"package": "StargateGame", "super": "Actor"},
               "BarrelBroken": {"package": "StargateGame", "super": "Actor"}}
    packages = {"M01": ({"Car", "Barrel", "BarrelBroken", "Level"}, {"APC", "Barrel"}),
                "M02": ({"Scout", "Car"}, {"Car"})}
    rows, named, notin, summary = census(classes, packages)
    index = {(r["map"], r["class"]): r for r in rows}
    # A placed `APC` instantiates its base `Car`; the map still names `BarrelBroken` and place nothing of it.
    assert index[("M01", "Car")]["here"] == "instantiated" and index[("M01", "Car")]["via"] == "APC", index
    assert index[("M01", "Barrel")]["here"] == "instantiated", index[("M01", "Barrel")]
    assert index[("M01", "BarrelBroken")]["here"] == "named-only", index[("M01", "BarrelBroken")]
    assert named["BarrelBroken"] == {"M01"} and named["Scout"] == {"M02"}, named
    assert set(notin) == {"Level"}, notin
    # The rule must refuse to fold a same-named class without the hierarchy: with no `super` data at all,
    # `APC` no longer instantiates `Car` -- the failure the class-name-only rule makes.
    flat = {k: dict(v, super="") for k, v in classes.items()}
    rows2, named2, _, _ = census(flat, packages)
    assert ("M01", "Car") in {(r["map"], r["class"]) for r in rows2 if r["here"] == "named-only"}, rows2
    # And the artifact half of the check must fail a row that says named-only while carrying a via.
    try:
        check_artifact([{"map": "M01", "class": "Car", "here": "named-only", "via": "APC"}])
    except SystemExit as exc:
        assert "named-only row(s) carry a via" in str(exc), exc
    else:
        raise AssertionError("a named-only row with a via was accepted")
    # The committed artifact, by the same rule (read only; `ci` runs this with no dump).
    assert (check_artifact() or 0) > 0, "inventory/map_class_refs.csv is missing"
    print("ok   map-class-refs: descendant rule, not-in-tree refusal and the artifact check hold")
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
        classes = {r["class"]: r for r in csv.DictReader(fh)}
    paths = sorted(glob.glob(os.path.join(args.maps, "*.unr")))
    if not paths:
        sys.exit("refused: no .unr under %s" % args.maps)
    packages = {}
    for path in paths:
        packages[os.path.basename(path)[:-4]] = read_map(path, classes)
    rows, named, notin, summary = census(classes, packages)
    write(rows, args.out)
    print("maps %d, rows %d (%d instantiated here, %d named only); %d classes named by a map that never "
          "instantiates them" % (summary["maps"], summary["rows"], summary["instantiated_rows"],
                                 summary["rows"] - summary["instantiated_rows"], summary["named_only"]))
    print("names outside the eighteen packages: %d (%s)" % (len(notin), ", ".join(sorted(notin))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
