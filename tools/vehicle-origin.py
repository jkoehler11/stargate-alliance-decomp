#!/usr/bin/env python3
"""Where the native vehicle code comes from: every vehicle body against UT2004 3236's Onslaught (docs/systems/VEHICLES.md).

The game's four vehicle classes are native, and Epic's vehicles of UT2004 are in Onslaught.dll. Two measures that do not know
each other: the property names a class declares in its script, and the object fields its C++ bodies use
(tools/stock-field-diff.py). Names of functions play no part in either.

**Origin.** For each game class, the Onslaught vehicle class with the most property names in common, and the one whose
`UpdateVehicle` shares the most fields. The runner-up is listed, because all these classes have similar parts.

**Functions.** Inside a game class, a body and a stock method of the origin class or its parents belong together when each is
the other's best match (shared fields over all fields of both), with three shared fields at least. What is matched is taken out
and the rest is matched again, until nothing is left to match. The bodies whose name
the method tables already establish are matched blind with the rest, which scores the rule. A body without a name takes the
stock one when both take the same number of argument bytes, which the match does not look at, and the method tables do not
already give that name to another body of the class.

    vehicle-origin.py --xbe DUMP/default.xbe --system DUMP/System --build DIR -o inventory --write-doc [--apply]
    vehicle-origin.py --check | --check-doc

`--apply` writes the new names into symbols/xbox_functions.csv; a placeholder `<Class>_vt<slot>` stays, as in the rest of the map.
"""
import argparse
import collections
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
_spec = importlib.util.spec_from_file_location("stock_field_diff", os.path.join(HERE, "stock-field-diff.py"))
fd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fd)
lv = fd.lv

DOC = os.path.join(ROOT, "docs", "systems", "VEHICLES.md")
MARK = ("<!-- generated:vehicle-origin -->", "<!-- /generated:vehicle-origin -->")
TABLE = os.path.join(ROOT, "inventory", "lineage_ut2004_names.csv")
# The code of one source file is contiguous; the bounds lie between the functions the method tables give to neighbouring classes.
FILES = {"DeathGlider": (0x30D000, 0x3100A0), "StargateCar": (0x310B00, 0x312A00), "StargateCopter": (0x312D00, 0x314100),
         "StargateHover": (0x314100, 0x315500)}
STOCK = ("ONSWheeledCraft", "ONSTreadCraft", "ONSChopperCraft", "ONSHoverCraft", "ONSPlaneCraft")
MODULES = ("Core", "Engine", "Onslaught")
CLASS_FIELDS = ["class", "measure", "own", "best", "best_shared", "best_own", "second", "second_shared"]
FUNC_FIELDS = ["address", "class", "name", "known_as", "fields", "stock", "stock_fields", "shared", "only_here", "only_stock", "verdict"]


def ranked(mine, theirs):
    """[(shared, size, name)] best first; a tie goes to the smaller set."""
    return sorted(((len(mine & s), -len(s), n) for n, s in theirs.items()), key=lambda t: (-t[0], -t[1], t[2]))


def mutual(here, there):
    """{here: there} where each is the other's best by shared/union, three shared at least, no tie."""
    def best(key, own, others):
        score = sorted(((len(own[key] & s) / len(own[key] | s), k) for k, s in others.items() if len(own[key] & s) >= 3), reverse=True)
        return score[0][1] if score and (len(score) == 1 or score[0][0] > score[1][0]) else None
    out, here, there = {}, dict(here), dict(there)
    while True:
        found = {k: n for k, n in ((k, best(k, here, there)) for k in here) if n is not None and best(n, there, here) == k}
        if not found:
            return out
        out.update(found)
        for k, n in found.items():
            del here[k], there[n]


def popped(insns):
    """The argument bytes a method removes: the operand of its `ret`s."""
    return {int(args or "0", 16) for op, args, _at, _base in insns if op == "ret"}


def names_of(fields):
    return {f.lower() for _c, f in fields}


def generate(args):
    functions = lv.function_names(args.functions)
    inside = {va: n for va, n in functions.items() if any(lo <= va < hi for lo, hi in FILES.values())}
    game = fd.image_side(args.xbe, args.system, inside)
    fd.sn.MODULES = MODULES
    stock, places = fd.stock_side(args.build)
    known = {int(r["address"], 16): r["name"].split("_", 1)[1] for r in lv.read_csv(TABLE)
             if r["kind"] == "fork-class override" and r["name"] and float(r["posterior"]) >= 0.99
             and not r["verdict"].startswith("refused")}
    declared = {side: {c: {f.name.lower() for f in s.tree.layout(s.tree.classes[c.lower()])[1]} for c in names}
                for side, s, names in (("game", game, FILES), ("stock", stock, STOCK))}
    uses = {n: names_of(stock.fields(at, fd.class_of(n, stock.tree))) for n, at in places.items() if fd.class_of(n, stock.tree)}
    classes, rows, new = [], [], {}
    for cls, (lo, hi) in FILES.items():
        key = game.tree.classes[cls.lower()]
        bodies = {va: names_of(game.fields(va, key)) for va in game.bodies if lo <= va < hi}
        update = next(va for va in bodies if known.get(va) == "UpdateVehicle")
        origin = None
        for measure, mine, theirs in (
                ("properties declared", declared["game"][cls], declared["stock"]),
                ("fields in UpdateVehicle", bodies[update], {c: uses["A%s_UpdateVehicle" % c] for c in STOCK})):
            first, second = ranked(mine, theirs)[:2]
            classes.append(dict(zip(CLASS_FIELDS, (cls, measure, len(mine), first[2], first[0], -first[1], second[2], second[0]))))
            origin = origin or first[2]
        line, at = set(), stock.tree.classes[origin.lower()]
        while at:
            p = stock.tree.packages[at[0]]
            line.add(p.name(p.exports[at[1]]["name"]))
            at = stock.tree.layout(at)[2]
        line -= {"Pawn", "Actor", "Object"}
        theirs = {n: s for n, s in uses.items() if n.split("_")[0][1:] in line and len(s) >= 3
                  and not n.endswith("_GetOptimizedRepList")}
        found = mutual({va: s for va, s in bodies.items() if len(s) >= 3}, theirs)
        for va, name in sorted(found.items()):
            method, has = name.split("_", 1)[1], known.get(va)
            taken = method in (known.get(x) for x in bodies)
            verdict = ("right" if has == method else "wrong") if has else "refused: name taken" if taken else \
                "new" if popped(game.bodies[va]) == popped(stock.bodies[places[name]]) else "refused: arguments"
            if verdict == "new":
                new[va] = "A%s_%s" % (cls, method)
            rows.append({"address": "0x%08x" % va, "class": cls, "name": "A%s_%s" % (cls, method), "known_as": has or "",
                         "fields": len(bodies[va]), "stock": name, "stock_fields": len(theirs[name]),
                         "shared": len(bodies[va] & theirs[name]), "only_here": ";".join(sorted(bodies[va] - theirs[name])),
                         "only_stock": ";".join(sorted(theirs[name] - bodies[va])), "verdict": verdict})
    lv.write_csv(os.path.join(args.out, "vehicle_native_origin.csv"), CLASS_FIELDS, classes)
    lv.write_csv(os.path.join(args.out, "vehicle_native_functions.csv"), FUNC_FIELDS, rows)
    if args.apply:
        apply(args.functions, {va: n for va, n in new.items() if not re.search(r"_vt\d+$", functions[va][0])})


def apply(path, names):
    with open(path, encoding="utf-8", newline="") as fh:
        lines = fh.read().split("\n")
    done = 0
    for i, line in enumerate(lines):
        cells = line.split(",")
        va = int(cells[0], 16) if cells[0].startswith("0x") else None
        if va in names and cells[1] != names[va]:
            cells[1] = names[va]
            lines[i] = ",".join(cells)
            done += 1
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(lines))
    print("named %d functions" % done)


def load(directory):
    return [lv.read_csv(os.path.join(directory, n)) for n in ("vehicle_native_origin.csv", "vehicle_native_functions.csv")]


def report(classes, rows):
    out = ["| class | compared | closest | shared | of own | of its | next | shared |", "|---|---|---|---:|---:|---:|---|---:|"]
    out += ["| `%s` | %s | `%s` | %s | %s | %s | `%s` | %s |" % tuple(r[k] for k in (
        "class", "measure", "best", "best_shared", "own", "best_own", "second", "second_shared")) for r in classes]
    count = collections.Counter(r["verdict"].split(":")[0] for r in rows)
    out += ["", "The rule for single functions finds %d pairs. On the functions with an established name it is right %d times and wrong "
            "%d times; %d are new and %d refused." % (len(rows), count["right"], count["wrong"], count["new"], count["refused"]), "",
            "| address | function | 3236 | shared | of own | of its | verdict |", "|---|---|---|---:|---:|---:|---|"]
    out += ["| `%s` | `%s` | `%s` | %s | %s | %s | %s |" % tuple(r[k] for k in (
        "address", "name", "stock", "shared", "fields", "stock_fields", "verdict")) for r in rows]
    return "\n".join(out)


def check(args):
    bad = []
    here = {1: set("abcd"), 2: set("xyz"), 3: set("ab")}
    there = {"P": set("abcde"), "Q": set("abcdefgh"), "R": set("wxyz")}
    if mutual(here, there) != {1: "P", 2: "R"}:
        bad.append("synthetic match gives %s" % mutual(here, there))
    if mutual({1: set("abcd"), 2: set("abcx")}, {"P": set("abcd"), "Q": set("abcdefgh")}) != {1: "P", 2: "Q"}:
        bad.append("the second round finds nothing")
    if mutual({1: set("abc")}, {"P": set("abc"), "Q": set("abc")}):
        bad.append("a tie is a match")
    if ranked(set("abc"), {"P": set("ab"), "Q": set("abz"), "R": set("c")})[0][2] != "P":
        bad.append("a tie does not go to the smaller set")
    if popped([("ret", "0xc", 0, 0), ("ret", "0xc", 9, 0)]) != {12} or popped([("ret", "", 0, 0)]) != {0}:
        bad.append("argument bytes are misread")
    classes, rows = load(args.out)
    for cls in FILES:
        if len({r["best"] for r in classes if r["class"] == cls}) != 1:
            bad.append("the two measures disagree about %s" % cls)
    count = collections.Counter(r["verdict"] for r in rows)
    if count["wrong"] * 4 > count["right"]:
        bad.append("the rule is wrong %d times of %d" % (count["wrong"], count["wrong"] + count["right"]))
    functions = lv.function_names(args.functions)
    for r in rows:
        if int(r["address"], 16) not in functions:
            bad.append("%s is not in the function map" % r["address"])
    print("FAIL vehicle-origin: " + "; ".join(bad[:8]) if bad else
          "ok   vehicle-origin: 4 classes, both measures agree; %d functions, %d right and %d wrong of the known" % (
              len(rows), count["right"], count["wrong"]))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--system")
    ap.add_argument("--build", help="System folder of UT2004 3236")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, None, MARK) == report(*load(args.out))
        print("ok   vehicle-origin: the page matches the artifacts" if ok else "FAIL vehicle-origin: the page is stale")
        return not ok
    if not (args.xbe and args.system and args.build):
        ap.error("--xbe, --system and --build are required to generate")
    generate(args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(*load(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
