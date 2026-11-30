#!/usr/bin/env python3
"""Which script classes the image compiles into native code, from the image's own class strings (PLAN 3.4 / 5.6).

`docs/CUT_CONTENT.md` ends its reach census with 1,000 classes that no content, no script name, no defaults
carrier and no tuning value reaches, and calls the residue "abstract bases, native shells, classes the engine
names in C++" -- a hypothesis, because nothing had censused the native side. This reads it.

The image carries a run of wide strings that are the *C++ type names* of the classes compiled into
`default.xbe`: `UObject`, `UClass`, `UTexture`, and the game's own `AScout`, `USGScreenMenuPause`,
`AxProcMesh`, alongside `intUPlayInfoexecClear`-shaped native exec-thunk names. The UE2 macro convention
prefixes a class's C++ type by its position in the hierarchy -- `A` under `Actor`, `U` everywhere else -- and
that is what makes the pool testable rather than a word list: the prefix is a second, independent claim about
each name, so a name that matches only with the *wrong* prefix is evidence the match is a coincidence. On this
image the rule names 371 classes and **0** classes match only with the wrong prefix.

What it means, and what it does not: a class whose C++ type is in the image has its implementation in the
build -- that is a reason not to call it cut, and it says nothing about whether anything instantiates it. It is
a naming/implementation label, the same tier as a `config` value, and never content reach.

    python3 tools/class-native-roster.py --xbe DUMP/default.xbe -o inventory
    python3 tools/class-native-roster.py --check      # synthetic strings, no dump, no writes

Artifact `inventory/class_native_roster.csv`: one row per class the image names -- package, class, super, the
hierarchy root it is measured against, the expected prefix, the literal's file-offset address and encoding, and
how many native exec thunks the image states for it. Addresses, strings that are already class names in this
repository, and counts only: no game data.
"""
import argparse
import collections
import csv
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from xbe import Xbe  # noqa: E402

COLUMNS = ["package", "class", "super", "root", "prefix", "address", "width", "exec_thunks", "exec_methods"]

ASCII_STRING = re.compile(rb"[\x20-\x7e]{4,}\x00")
WIDE_STRING = re.compile(rb"(?:[\x20-\x7e]\x00){3,}\x00\x00")
THUNK = re.compile(r"^int([AU])([A-Za-z_][A-Za-z0-9_]*)exec([A-Za-z_][A-Za-z0-9_]*)$")


def strings(data):
    """Every NUL-terminated ASCII and UTF-16 string, keyed by the file offset of its first character.

    The pool is read in both encodings because this build stores its assert expressions wide and some of its
    literals narrow; a class named in one and not the other is the same claim either way.
    """
    out = {}
    for m in ASCII_STRING.finditer(data):
        out.setdefault(m.group(0)[:-1].decode("ascii"), []).append((m.start(), "ascii"))
    for m in WIDE_STRING.finditer(data):
        out.setdefault(m.group(0)[:-2].decode("utf-16-le"), []).append((m.start(), "wide"))
    return out


def hierarchy(classes):
    """class -> (super, root, chain), refusing a cycle rather than looping."""
    out = {}
    for name in classes:
        seen, cur, chain = set(), name, []
        while cur in classes and cur not in seen:
            seen.add(cur)
            chain.append(cur)
            cur = classes[cur]["super"]
        out[name] = (classes[name]["super"], chain[-1] if chain else "", chain)
    return out


def expected_prefix(chain):
    """`A` under `Actor` at *any* depth, `U` elsewhere -- `AActor` itself extends `Object` in script."""
    return "A" if "Actor" in chain else "U"


def roster(pool, classes, tree):
    """The census: one record per class the image names, plus the control counts.

    A hit is an *exact* string equal to `<prefix><class>`; a class whose name merely appears inside a longer
    literal (`ScoutClass`, `UScoutSubsystem`) is not named by the image, which is the difference between this
    and a substring grep over the dump that matches 118 of the residue classes on words like `Impact`/`Pawn`.
    """
    rows, hits, wrong_only, thunks = [], set(), 0, collections.defaultdict(set)
    for s in pool:
        m = THUNK.match(s)
        if m:
            thunks[(m.group(1), m.group(2))].add(m.group(3))
    for name in sorted(classes):
        super_name, root, chain = tree[name]
        prefix = expected_prefix(chain)
        other = "U" if prefix == "A" else "A"
        hit = pool.get(prefix + name)
        if not hit:
            if pool.get(other + name):
                wrong_only += 1
            continue
        addr, width = min(hit)
        methods = thunks.get((prefix, name), set())
        rows.append({"package": classes[name]["package"], "class": name, "super": super_name, "root": root,
                     "prefix": prefix, "address": "0x%08x" % addr, "width": width,
                     "exec_thunks": len(methods), "exec_methods": ";".join(sorted(methods))})
        hits.add(name)
    return rows, {"named": len(hits), "wrong_prefix_only": wrong_only,
                  "with_exec_thunks": sum(1 for r in rows if r["exec_thunks"]),
                  "thunk_strings": sum(len(v) for v in thunks.values())}


def write(rows, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "class_native_roster.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("wrote %s" % path)
    return path


def tables_cross_check(rows):
    """How the roster lines up with the class tables the project named from constructor evidence.

    Two independent readings of the same image: a table exists for every class with a native vtable (492, of
    which 474 are named), the roster for every class whose C++ type string the image carries. A named table
    whose class the roster also names is agreement; the ones only a table names are classes whose C++ symbol
    this scan's pool does not carry, and saying so is cheaper than implying the roster is a superset.
    """
    path = os.path.join(ROOT, "inventory", "xbe_class_table_names.csv")
    if not os.path.isfile(path):
        return None
    with open(path, newline="") as fh:
        names = {r["class"].lower() for r in csv.DictReader(fh) if r.get("class")}
    roster = {r["class"].lower() for r in rows}
    return {"tables_named": len(names), "both": len(names & roster), "table_only": len(names - roster),
            "roster_only": len(roster - names)}


def check_artifact():
    """The committed roster against `classes.csv`: the prefix must be the hierarchy the tree states.

    Dump-free, so `ci` runs it. It cannot prove the literal exists in the image (that needs the image), but it
    does catch the failure that matters -- a row whose prefix disagrees with the class's own super chain, which
    is what a roster keyed on a substring or on a hand-written list produces.
    """
    path = os.path.join(ROOT, "inventory", "class_native_roster.csv")
    if not os.path.isfile(path):
        return 0
    with open(os.path.join(ROOT, "inventory", "classes.csv"), newline="") as fh:
        classes = {r["class"]: r for r in csv.DictReader(fh)}
    tree = hierarchy(classes)
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        assert r["class"] in classes, "roster names %s, which classes.csv does not" % r["class"]
        super_name, root, chain = tree[r["class"]]
        if r["prefix"] != expected_prefix(chain):
            sys.exit("FAIL class-native-roster: %s carries prefix %s but its chain roots at %s"
                     % (r["class"], r["prefix"], root))
        if r["width"] not in ("ascii", "wide") or not r["address"].startswith("0x"):
            sys.exit("FAIL class-native-roster: %s has a malformed literal %r/%r"
                     % (r["class"], r["address"], r["width"]))
        if r["exec_thunks"] != str(len([m for m in r["exec_methods"].split(";") if m])):
            sys.exit("FAIL class-native-roster: %s states %s thunks but lists %r"
                     % (r["class"], r["exec_thunks"], r["exec_methods"]))
    return len(rows)


def check():
    """The rule, driven on synthetic strings: the old grep shape must fail it."""
    classes = {"Actor": {"package": "Engine", "super": "Object"},
               "Pawn": {"package": "Engine", "super": "Actor"},
               "Scout": {"package": "Engine", "super": "Pawn"},
               "Object": {"package": "Core", "super": ""},
               "Texture": {"package": "Engine", "super": "Object"},
               "FireTexture": {"package": "Fire", "super": "Texture"}}
    tree = hierarchy(classes)
    assert tree["Scout"][:2] == ("Pawn", "Object") and tree["FireTexture"][1] == "Object", tree
    assert tree["Scout"][2] == ["Scout", "Pawn", "Actor", "Object"], tree["Scout"]
    # `Actor` itself extends `Object`, so the rule is membership in the chain and not the root: `AActor` is
    # a class whose own super is `UObject`, and keying on the root would call every actor a `U`.
    assert expected_prefix(tree["Scout"][2]) == "A" and expected_prefix(tree["FireTexture"][2]) == "U"
    pool = {"AScout": [(0x100, "wide")], "UFireTexture": [(0x200, "ascii")],
            "intAScoutexecProcPling": [(0x300, "wide")], "intAScoutexecFoo": [(0x340, "wide")],
            "UScout": [(0x400, "wide")],           # the wrong prefix: must not name Scout
            "ScoutClass": [(0x500, "ascii")]}      # a substring: must not name Scout
    rows, census = roster(pool, classes, tree)
    named = {r["class"]: r for r in rows}
    assert set(named) == {"Scout", "FireTexture"}, sorted(named)
    assert named["Scout"]["exec_thunks"] == 2 and named["FireTexture"]["exec_thunks"] == 0
    assert census["wrong_prefix_only"] == 0, census
    # A pool with only the wrong prefix must count as a refusal, not as a name.
    rows2, census2 = roster({"UScout": [(0x400, "wide")]}, classes, tree)
    assert not rows2 and census2["wrong_prefix_only"] == 1, census2
    # The committed artifact, by the same rule (read only; `ci` runs this with no dump).
    assert (check_artifact() or 0) > 0, "inventory/class_native_roster.csv is missing"
    print("ok   class-native-roster: prefix rule, exact-string rule and the wrong-prefix control hold")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="path to the dump's default.xbe")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true", help="synthetic self-test, no dump, no writes")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.xbe:
        ap.error("--xbe is required unless --check is given")
    xbe = Xbe(args.xbe)
    with open(os.path.join(ROOT, "inventory", "classes.csv"), newline="") as fh:
        classes = {r["class"]: r for r in csv.DictReader(fh)}
    pool = strings(xbe.data)
    rows, census = roster(pool, classes, hierarchy(classes))
    # Store the VA of each literal's start, not the file offset: the artifact's addresses are meant to be
    # checkable against the image like every other address in this repository.
    for r in rows:
        va = xbe.offset_to_va(int(r["address"], 16))
        r["address"] = "0x%08x" % va if va is not None else r["address"]
    write(rows, args.out)
    print("classes the image compiles: %d of %d; %d state native exec thunks (%d thunk strings); "
          "%d match only with the wrong prefix" % (census["named"], len(classes), census["with_exec_thunks"],
                                                   census["thunk_strings"], census["wrong_prefix_only"]))
    shaped = sum(1 for s in pool if re.match(r"^[AU][A-Z][A-Za-z0-9_]+$", s))
    print("A/U-shaped strings in the pool: %d, of which %d are a class in this tree"
          % (shaped, census["named"]))
    cross = tables_cross_check(rows)
    if cross:
        print("class tables: %d named, %d also in the roster, %d table-only, %d roster-only"
              % (cross["tables_named"], cross["both"], cross["table_only"], cross["roster_only"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
