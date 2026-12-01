#!/usr/bin/env python3
"""Count what a map package actually contains, from its export table (PLAN 5.2).

A `.unr` is a package, and its level actors are exports. That means the question "which actor classes does
this mission place" does not need a T3D dump or a property reader: it is a histogram over the export table,
with each export's class resolved through the import/export indices.

    python3 tools/map-actors.py DUMP/Maps/CTF-Abydos.unr
    python3 tools/map-actors.py DUMP/Maps -o inventory        # every map: inventory/map_export_classes.csv

**The histogram is keyed by (package, class), not by name** (U49). A map's class reference is an import
whose `ClassPackage`/`ClassName` name `Class` and whose OuterIndex is the **package** import that declares
it, so `ACTION_ChangeVehicleStatus` — declared by both `StargateContent` and `StargateGame` — resolves to the
one a level actually places. The `package` column is where that lands; it is the map's own statement and not
a guess from the two class records, which are identical.

Cross-checks against `inventory/map_actors.csv`, which came from UELib: the two are independent readings of
the same maps, so a disagreement is a finding rather than noise.
"""
import argparse
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ue2pkg import Package  # noqa: E402

COLUMNS = ["map", "package", "class", "count"]


def canonical_packages(maps_dir):
    """`{casefolded name: name-as-the-file-is}`, from the `.u` packages beside the maps.

    **A map's import table and the file system do not have to agree on case.** `GamePlay.u` is imported as
    `Gameplay` in every map (2,077 census rows), and UE2 matches an object name case-insensitively, so both
    spellings address the same package. The census column carries the *file's* spelling — the one
    `inventory/classes.csv` and `class_reach.csv` use — so a join on it is exact, and the difference is
    counted rather than lost.
    """
    out = {}
    system = os.path.join(os.path.dirname(os.path.abspath(maps_dir.rstrip(os.sep))), "System")
    for d in (system, maps_dir):
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(f)
            if ext.lower() in (".u", ".unr", ".uax", ".usx", ".utx", ".ukx"):
                out.setdefault(stem.casefold(), stem)
    return out


RESPELLED = collections.Counter()


def histogram(path, canon=None):
    """`((package, class) -> count)`, plus the classes whose class reference names no package.

    The second return value counts the rows the resolver had to file under the map's **own** package: an
    export whose class index is 0 *is* a `Class`, and one whose chain leaves the table has no readable
    owner. Both are rare and both are counted rather than papered over — the row still exists, so the
    per-map arithmetic still sums to the export count.
    """
    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    hist = collections.Counter()
    unresolved = collections.Counter()
    for e in pkg.exports:
        cls = pkg.class_name_of(e)
        owner = pkg.class_owner_of(e)
        if owner is None:
            unresolved[cls] += 1
            hist[(pkg.package_name, cls)] += 1
            continue
        if canon:
            spelled = owner
            owner = canon.get(owner.casefold(), owner)
            if owner != spelled:
                RESPELLED[(spelled, owner)] += 1
            hist[(owner, cls)] += 1
        else:
            hist[(owner, cls)] += 1
    return pkg, hist, unresolved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", help="a .unr file, or a directory of them")
    ap.add_argument("-o", "--out")
    ap.add_argument("--top", type=int, default=8)
    args = ap.parse_args()

    paths = ([os.path.join(args.path, f) for f in sorted(os.listdir(args.path)) if f.lower().endswith(".unr")]
             if os.path.isdir(args.path) else [args.path])
    canon = canonical_packages(args.path) if os.path.isdir(args.path) else {}
    rows, totals = [], collections.Counter()
    failed, refused = [], collections.Counter()
    for path in paths:
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            pkg, hist, unresolved = histogram(path, canon)
        except Exception as exc:  # a bad map must not abort the sweep
            failed.append((name, str(exc)))
            continue
        refused.update(unresolved)
        actors = sum(v for (p, k), v in hist.items() if k not in ("Model", "Polys", "Level", "Package"))
        print("%-22s exports=%-5d actor-ish=%-5d top=%s"
              % (name, pkg.export_count, actors,
                 [("%s.%s" % (p, c) if p != pkg.package_name else c, n)
                  for (p, c), n in hist.most_common(3)]))
        for (owner, cls), n in hist.items():
            rows.append({"map": name, "package": owner, "class": cls, "count": n})
            totals[cls] += n
    print("\nmaps parsed: %d of %d" % (len(paths) - len(failed), len(paths)))
    if failed:
        print("failed: %s" % failed[:5])
    print("distinct export classes across all maps: %d (over %d (package, class) pairs)"
          % (len(totals), len({(r["package"], r["class"]) for r in rows})))
    if RESPELLED:
        print("packages the maps spell differently from the file: %s"
              % "; ".join("%s -> %s (%d exports)" % (a, b, n) for (a, b), n in sorted(RESPELLED.items())))
    print("rows whose class reference names no package: %d %s"
          % (sum(refused.values()), dict(refused.most_common(5)) if refused else ""))
    print("top classes overall: %s" % totals.most_common(args.top))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, "map_export_classes.csv")
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        print("wrote %s (%d rows)" % (path, len(rows)))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
