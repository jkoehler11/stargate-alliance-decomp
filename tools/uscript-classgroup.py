#!/usr/bin/env python3
"""The class record's closing group against the class declaration: `ConfigName`, the categories list, `Within`.

`UClass::Serialize` ends a class record with a closing group -- a names array, a reference, one name and a
second names array (`tools/class-tail-run.py`, `inventory/class_tail_run.csv`). This tool parses that group on
the **984** classes whose row verdict is `names-ref-name-list` (`last_unit + 8` .. `block_start`) and scores
three record fields against the class's own `ScriptText` declaration:

* **`ConfigName`** -- the group's name field against a declared `config(NAME)` word (case-insensitive);
* **the categories list** -- the group's second array against the chain rule `uscript-package.class_categories`
  (ancestors root-first: an own `showcategories(...)` removes a name, an own `hidecategories(...)` appends);
* **`Within`** -- the group's reference against a declared `within X` (the `Object` import/export otherwise).

`inventory/class_group_rule.csv` records one row per located class and the verdict of each field, so the
writer's rule and the census's measurement are the same function (`tools/uscript-package.py`).

    python3 tools/uscript-classgroup.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-classgroup.py --check        # dump-free, writes nothing: `make ci`

`--check` validates the committed artifact's shape and its verdict columns, drives `parse_class_group` /
`class_group_bytes` round trips and the chain rule on synthetic rows, and refuses an artifact with a
disagreeing row (the writer would then be rewriting on a rule the corpus does not support).
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or os.getcwd()
sys.path.insert(0, os.path.join(ROOT, "tools"))

_MODS = {}


def _module(name, filename):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def _usp():
    return _module("usp", "uscript-package.py")


def _pkgmod():
    return _module("ue2pkg", "ue2pkg.py")


ARTIFACT = "class_group_rule.csv"
COLUMNS = ["package", "class", "start", "stop", "names", "cfg_decl", "cfg_record", "cfg_ok",
           "hide_decl", "show_decl", "list_record", "list_ok", "within_decl", "ref_name", "within_ok"]


def located(rows):
    """`{(package_lower, class_lower): row}` of `class_tail_run.csv` rows whose closing group parses."""
    out = {}
    for r in rows:
        if r.get("verdict") != "names-ref-name-list":
            continue
        try:
            start = int(r["last_unit"]) + 8
            stop = int(r["block_start"])
        except (TypeError, ValueError):
            continue
        out[(r["package"].lower(), r["class"].lower())] = (start, stop)
    return out


def census(system_dir, outdir):
    usp = _usp()
    Package = _pkgmod().Package
    tpath = os.path.join(ROOT, "inventory", "class_tail_run.csv")
    with open(tpath, newline="", encoding="utf-8") as fh:
        loc = located(csv.DictReader(fh))
    words, _pos = usp.class_flag_tables()
    sup = usp.class_super_map()
    rows = []
    stats = collections.Counter()
    for fn in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        pname = fn[:-2]
        nnames = len(pkg.names or ())
        texts = usp.class_texts(pkg)
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            cls = pkg.name(e["name"])
            key = (pname.lower(), cls.lower())
            pos = loc.get(key)
            if pos is None:
                stats["not_located"] += 1
                continue
            start, stop = pos
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            g = usp.parse_class_group(pay, start, stop, nnames)
            row = {"package": pname, "class": cls, "start": start, "stop": stop, "names": "", "cfg_decl": "",
                   "cfg_record": "", "cfg_ok": "n/a", "hide_decl": "", "show_decl": "", "list_record": "",
                   "list_ok": "n/a", "within_decl": "", "ref_name": "", "within_ok": "n/a"}
            if g is None:
                row["cfg_ok"] = row["list_ok"] = row["within_ok"] = "no-parse"
                rows.append(row)
                stats["not_parsed"] += 1
                continue
            stats["located"] += 1
            txt = ""
            for k, v in texts.items():
                if k.lower() == cls.lower():
                    txt = v[0] if isinstance(v, tuple) else v
                    break
            cd = usp.class_declaration(txt) if txt else None
            mods = cd[3] if cd is not None else ()
            within = cd[2] if cd is not None else ""
            cfg, hide, show = usp.class_group_words(mods)
            anc = usp.class_ancestor_words(key[0], key[1], words=words, sup=sup)
            rec_cfg = pkg.name(g["cfg"])
            rec_list = [pkg.name(v) for v in g["list"]]
            rec_names = [pkg.name(v) for v in g["names"]]
            ref = g["ref"]
            if ref < 0 and -ref <= len(pkg.imports):
                ref_name = pkg.name(pkg.imports[-ref - 1]["name"])
            elif ref > 0 and ref <= len(pkg.exports):
                ref_name = pkg.name(pkg.exports[ref - 1]["name"])
            else:
                ref_name = ""
            exp_list = usp.class_categories(mods, anc)
            row.update({
                "names": " ".join(rec_names), "cfg_decl": cfg or "", "cfg_record": rec_cfg,
                "cfg_ok": ("yes" if rec_cfg.lower() == cfg else "no") if cfg else "n/a",
                "hide_decl": ",".join(hide), "show_decl": ",".join(show),
                "list_record": ",".join(rec_list),
                "list_ok": "yes" if [x.lower() for x in rec_list] == [x.lower() for x in exp_list] else "no",
                "within_decl": within, "ref_name": ref_name,
                "within_ok": ("yes" if ref_name.lower() == within.lower() else "no") if within
                             else ("yes" if ref_name.lower() == "object" else "no"),
            })
            if row["cfg_ok"] == "yes":
                stats["cfg_yes"] += 1
            elif row["cfg_ok"] == "no":
                stats["cfg_no"] += 1
            if row["list_ok"] == "yes":
                stats["list_yes"] += 1
            else:
                stats["list_no"] += 1
            if row["within_ok"] == "yes":
                stats["within_yes"] += 1
            else:
                stats["within_no"] += 1
            rows.append(row)
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, ARTIFACT)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("wrote %s: %d row(s) (%d located, %d not located, %d not parsed); cfg yes %d no %d; "
          "list yes %d no %d; within yes %d no %d"
          % (path, len(rows), stats["located"], stats["not_located"], stats["not_parsed"],
             stats["cfg_yes"], stats["cfg_no"], stats["list_yes"], stats["list_no"],
             stats["within_yes"], stats["within_no"]))
    return 0 if stats["cfg_no"] == 0 and stats["list_no"] == 0 and stats["within_no"] == 0 else 1


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check():
    """Dump-free gate: the committed artifact's verdicts and the writer's group codec and chain rule."""
    usp = _usp()
    path = os.path.join(ROOT, "inventory", ARTIFACT)
    if not os.path.exists(path):
        print("FAIL uscript-classgroup: %s is missing" % ARTIFACT)
        return 1
    rows = _read_csv(path)
    if not rows or list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-classgroup: %s shape is %r" % (ARTIFACT, list(rows[0].keys()) if rows else None))
        return 1
    for row in rows:
        if row["cfg_ok"] not in ("yes", "n/a", "no-parse"):
            print("FAIL uscript-classgroup: %s.%s cfg_ok %r" % (row["package"], row["class"], row["cfg_ok"]))
            return 1
        if row["list_ok"] not in ("yes", "no-parse"):
            print("FAIL uscript-classgroup: %s.%s list_ok %r" % (row["package"], row["class"], row["list_ok"]))
            return 1
        if row["within_ok"] not in ("yes", "no-parse"):
            print("FAIL uscript-classgroup: %s.%s within_ok %r"
                  % (row["package"], row["class"], row["within_ok"]))
            return 1
    # The writer's group words are the declaration words the census scored.
    assert usp.CLASS_GROUP_WORDS == frozenset(("config", "hidecategories", "showcategories"))
    # Synthetic probes: the codec round-trips, and the chain rule removes then appends.
    g = usp.parse_class_group(usp.class_group_bytes([1, 2, 3], -7, 4, [5, 6]), 0,
                              len(usp.class_group_bytes([1, 2, 3], -7, 4, [5, 6])), 16)
    if not g or g["names"] != [1, 2, 3] or g["ref"] != -7 or g["cfg"] != 4 or g["list"] != [5, 6]:
        print("FAIL uscript-classgroup: class_group_bytes does not round-trip through parse_class_group")
        return 1
    if usp.parse_class_group(usp.class_group_bytes([1], -3, 4, []) + b"\x00", 0, 7, 16) is not None:
        print("FAIL uscript-classgroup: parse_class_group admitted a group ending short of stop")
        return 1
    cw = usp.class_categories
    if cw({"hidecategories(object,lighting)"}, ({"hidecategories(movement)"},)) != \
            ["movement", "object", "lighting"]:
        print("FAIL uscript-classgroup: the chain rule does not append an own hidecategories after the ancestors")
        return 1
    if cw({"showcategories(movement)"}, ({"hidecategories(movement,lighting)"},)) != ["lighting"]:
        print("FAIL uscript-classgroup: the chain rule does not remove an own showcategories")
        return 1
    if cw({"hidecategories(object)", "showcategories(object)"}, ()) != ["object"]:
        print("FAIL uscript-classgroup: the chain rule does not append an own hidecategories after its showcategories")
        return 1
    n_yes = sum(1 for r in rows if r["cfg_ok"] == "yes")
    print("ok   uscript-classgroup: %d located class record(s), cfg agreed %d, list agreed %d, within agreed %d"
          % (len(rows), n_yes, sum(1 for r in rows if r["list_ok"] == "yes"),
             sum(1 for r in rows if r["within_ok"] == "yes")))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--census", metavar="SYSTEM_DIR", help="the dump's System directory, to measure the rule")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.census:
        if not os.path.isdir(args.census):
            print("FAIL uscript-classgroup: %s is not a directory" % args.census)
            return 2
        return census(args.census, args.out)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
