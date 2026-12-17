#!/usr/bin/env python3
"""The class record's closing group against the class declaration: `ConfigName`, the categories list, `Within`.

`UClass::Serialize` ends a class record with a closing group -- a names array (the class's dependency
packages), a reference, one name and a second names array (`tools/class-tail-run.py`,
`inventory/class_tail_run.csv`). This tool parses that group and scores three record fields against the
class's own `ScriptText` declaration:

* **`ConfigName`** -- the group's name field against `uscript-package.class_config_expected` (the nearest
  `config(NAME)` in the class chain, else `System`);
* **the categories list** -- the group's second array against the chain rule `uscript-package.class_categories`
  (ancestors root-first: an own `showcategories(...)` removes a name, an own `hidecategories(...)` appends);
* **`Within`** -- the group's reference against a declared `within X`, else the nearest ancestor's
  declaration (`class_within` inheritance, `within_inherited`), else the `Object` import/export;
* **the dependency package array** -- the group's first names array against `uscript-package.class_dependencies`
  (the deduplicated ancestor package chain, own package first; `deps_ok`, added 2026-12-17);

A span comes from four places (`located_by`), and together they place **2,319 of 2,319** classes:

* **`tail-run`** -- the **984** rows of `inventory/class_tail_run.csv` whose verdict is `names-ref-name-list`
  (`last_unit + 8` .. `block_start`);
* **`declaration-rule`** -- the class's own declaration locates the group on a record `class_tail_run.csv`
  calls `no-parse`: scan `[last_unit + 8, block_start)` for the starts whose group ends exactly on
  `block_start`, carries a duplicate-free dependency names array including the class's own package and only
  package names, and whose `ConfigName` and categories list equal the declaration rules above. Measured:
  **673 of the 1,152 no-parse rows** have exactly one such start (479 none, 0 ambiguous); on the 984
  tail-run rows the same scan selects the row's own start on **984 of 984**, and a deliberately wrong
  `ConfigName` expectation matched 0 of 300. The writer's `class_group_tables` reads this artifact's spans.
* **`defaults-start`** -- the remaining classes whose block start `class_defaults_per_class.csv` publishes
  differs from `class_record_bound.csv`'s stop by 3-19 bytes: the group ends on the defaults block start and
  passes all four declaration rules (**324** classes);
* **`payload-terminator`** -- the classes with no defaults buffer (the 331 `empty-block` misses, all 5
  `type-contradiction` rows, `Engine.Armor` `single-property` and `VehicleRemoteTurret` `trailer-over-64`):
  the class record ends on the payload's single `00` tag-block terminator, so the group ends one byte before
  the payload end and passes all four rules (**338** classes; every payload's last byte is checked to be
  that `00`). The 7 contradicted classes `compile-readiness.csv` lists were exactly a defaults start the
  locator had placed on a payload with no block; their group parses 4/4 here.

`inventory/class_group_rule.csv` records one row per located class and the verdict of each field, so the
writer's rule and the census's measurement are the same function (`tools/uscript-package.py`).

    python3 tools/uscript-classgroup.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-classgroup.py --check        # dump-free, writes nothing: `make ci`

`--check` validates the committed artifact's shape and its verdict columns, drives `parse_class_group` /
`class_group_bytes` round trips, `class_config_expected`, the chain rule and the locator on synthetic rows,
and refuses an artifact with a disagreeing row (the writer would then be rewriting on a rule the corpus does
not support).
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
           "hide_decl", "show_decl", "list_record", "list_ok", "within_decl", "ref_name", "within_expected",
           "within_ok", "deps_ok", "within_inherited", "located_by"]
LOCATED_BY = ("tail-run", "declaration-rule", "defaults-start", "payload-terminator")
SCAN_WINDOW = 64                     # longest located group is 21 bytes; the scan is bounded by the rule anyway


def located(rows):
    """`{(package_lower, class_lower): (start, stop)}` of the rows whose closing group parses at its run."""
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


def no_parse_runs(rows):
    """`{(package_lower, class_lower): (start, stop)}` of the rows whose group does not parse at its run."""
    out = {}
    for r in rows:
        if r.get("verdict") != "no-parse":
            continue
        try:
            start = int(r["last_unit"]) + 8
            stop = int(r["block_start"])
        except (TypeError, ValueError):
            continue
        if start < stop:
            out[(r["package"].lower(), r["class"].lower())] = (start, stop)
    return out


def ancestor_keys(pkg, cls, sup, cap=64):
    """The superclass chain of `(pkg, cls)` from `classes.csv`'s super map, nearest first."""
    out, cur, seen = [], (pkg.lower(), cls.lower()), {(pkg.lower(), cls.lower())}
    while len(out) < cap:
        nxt = sup.get(cur)
        if not nxt or not nxt[1] or nxt in seen:
            break
        seen.add(nxt)
        out.append(nxt)
        cur = nxt
    return out


def within_expected(own_within, key, withins, sup):
    """The record's `Within` reference name: own `within X`, else the nearest ancestor's, else `Object`.

    Measured on the 1,657 located class records: 1,656 carry `Object` or their own declared within and
    Engine.XBoxPlayerInput the ancestor `PlayerInput`'s `within PlayerController` (it declares none itself).
    """
    if own_within:
        return own_within
    for a in ancestor_keys(key[0], key[1], sup):
        w = withins.get(a)
        if w:
            return w
    return "Object"


def inherited_within(key, withins, sup):
    """The nearest ancestor's own `within X` declaration, or the empty string when none declares one."""
    for a in ancestor_keys(key[0], key[1], sup):
        w = withins.get(a)
        if w:
            return w
    return ""


def locate_by_declaration(pay, s0, stop, nnames, pkg, exp_cfg, exp_list, own_pkg, all_pkgs, exp_deps=None):
    """The unique offset in `[s0, stop)` whose closing group parses to the declaration rules, or `None`.

    A candidate must end exactly on `stop` (`uscript-package.parse_class_group`), carry a duplicate-free
    dependency names array naming only packages and the class's own package (and equal to `exp_deps`, the
    ancestor package chain rule `class_dependencies`, when given), and match the declaration's `ConfigName`
    (`class_config_expected`) and categories list (`class_categories`). Two such starts are ambiguous and
    refused (`None`).
    """
    usp = _usp()
    hits = []
    for s in range(s0, stop):
        g = usp.parse_class_group(pay, s, stop, nnames)
        if g is None:
            continue
        nm = [pkg.name(v).lower() for v in g["names"]]
        if len(set(nm)) != len(nm) or own_pkg not in nm or any(x not in all_pkgs for x in nm):
            continue
        if exp_deps is not None and nm != [str(x).lower() for x in exp_deps]:
            continue
        if pkg.name(g["cfg"]).lower() != str(exp_cfg).lower():
            continue
        if [pkg.name(v).lower() for v in g["list"]] != [str(x).lower() for x in exp_list]:
            continue
        hits.append(s)
        if len(hits) > 1:
            return None
    return hits[0] if hits else None


def locate_missing_group(pay, run, dstart, nnames, pkg, exp_cfg, exp_list, own_pkg, all_pkgs,
                         exp_deps=None):
    """`((start, stop), located_by)` for a class `class_tail_run.csv` does not locate, or `(None, None)`.

    Three stops are tried in order: the `no-parse` run's own `block_start` (`declaration-rule`), the block
    start `class_defaults_per_class.csv` publishes (`defaults-start`, where the bound's stop fell 3-9 bytes
    short of the block on 324 classes), and the byte before a payload that ends on the single `00` an empty
    tag block leaves (`payload-terminator`, the 338 classes with no defaults buffer). Every candidate must
    pass the class's own dependency/ConfigName/categories declaration rule, so a wrong stop cannot land.
    """
    if run is not None:
        s = locate_by_declaration(pay, run[0], run[1], nnames, pkg, exp_cfg, exp_list, own_pkg, all_pkgs,
                                  exp_deps=exp_deps)
        if s is not None:
            return (s, run[1]), "declaration-rule"
    n = len(pay)
    if dstart is not None and 0 < dstart <= n:
        s = locate_by_declaration(pay, max(0, dstart - SCAN_WINDOW), dstart, nnames, pkg, exp_cfg,
                                  exp_list, own_pkg, all_pkgs, exp_deps=exp_deps)
        if s is not None:
            return (s, dstart), "defaults-start"
    if n >= 2 and pay[-1] == 0:
        stop = n - 1
        s = locate_by_declaration(pay, max(0, stop - SCAN_WINDOW), stop, nnames, pkg, exp_cfg, exp_list,
                                  own_pkg, all_pkgs, exp_deps=exp_deps)
        if s is not None:
            return (s, stop), "payload-terminator"
    return None, None


def defaults_starts():
    """`{(package_lower, class_lower): block_start}` from `inventory/class_defaults_per_class.csv`.

    The defaults locator publishes each located block's payload start. On 324 classes whose
    `class_record_bound.csv` stop sits 3-9 bytes short of the block, the closing group ends on this start
    instead (`located_by=defaults-start`); the 5 contradicted rows carry a located block start that is not a
    block, so their group is found by the payload terminator rule instead.
    """
    out = {}
    path = os.path.join(ROOT, "inventory", "class_defaults_per_class.csv")
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                start = int(r["block_start"])
            except (TypeError, ValueError, KeyError):
                continue
            out[(r["package"].lower(), r["class"].lower())] = start
    return out


def census(system_dir, outdir):
    usp = _usp()
    Package = _pkgmod().Package
    tpath = os.path.join(ROOT, "inventory", "class_tail_run.csv")
    with open(tpath, newline="", encoding="utf-8") as fh:
        trows = list(csv.DictReader(fh))
    loc = located(trows)
    nop = no_parse_runs(trows)
    dstarts = defaults_starts()
    words, _pos = usp.class_flag_tables()
    sup = usp.class_super_map()
    all_pkgs = {f[:-2].lower() for f in os.listdir(system_dir) if f.lower().endswith(".u")}
    withins = {}
    for fn in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg1 = Package(os.path.join(system_dir, fn))
        pkg1.read_names()
        pkg1.read_imports()
        pkg1.read_exports()
        t1 = usp.class_texts(pkg1)
        for e in pkg1.exports:
            if pkg1.class_name_of(e) != "Class":
                continue
            cls1 = pkg1.name(e["name"])
            txt1 = ""
            for k, v in t1.items():
                if k.lower() == cls1.lower():
                    txt1 = v[0] if isinstance(v, tuple) else v
                    break
            cd1 = usp.class_declaration(txt1) if txt1 else None
            if cd1 is not None and cd1[2]:
                withins[(fn[:-2].lower(), cls1.lower())] = cd1[2]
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
            txt = ""
            for k, v in texts.items():
                if k.lower() == cls.lower():
                    txt = v[0] if isinstance(v, tuple) else v
                    break
            cd = usp.class_declaration(txt) if txt else None
            mods = cd[3] if cd is not None else ()
            within = cd[2] if cd is not None else ""
            anc = usp.class_ancestor_words(key[0], key[1], words=words, sup=sup)
            deps = usp.class_dependencies(key[0], key[1], sup=sup)
            inh_within = inherited_within(key, withins, sup)
            pos = loc.get(key)
            by = "tail-run"
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            exp_cfg = usp.class_config_expected(mods, anc)
            exp_list = usp.class_categories(mods, anc)
            if pos is None:
                pos, by = locate_missing_group(pay, nop.get(key), dstarts.get(key), nnames, pkg,
                                               exp_cfg, exp_list, pname.lower(), all_pkgs, exp_deps=deps)
                if pos is None:
                    stats["no_parse"] += 1
                    continue
                stats[{"declaration-rule": "located_declaration",
                       "defaults-start": "located_defaults_start",
                       "payload-terminator": "located_terminator"}[by]] += 1
            start, stop = pos
            g = usp.parse_class_group(pay, start, stop, nnames)
            row = {"package": pname, "class": cls, "start": start, "stop": stop, "names": "", "cfg_decl": "",
                   "cfg_record": "", "cfg_ok": "n/a", "hide_decl": "", "show_decl": "", "list_record": "",
                   "list_ok": "n/a", "within_decl": "", "ref_name": "", "within_expected": "",
                   "within_ok": "n/a", "deps_ok": "n/a", "within_inherited": inh_within,
                   "located_by": by}
            if g is None:
                row["cfg_ok"] = row["list_ok"] = row["within_ok"] = "no-parse"
                row["deps_ok"] = "no-parse"
                rows.append(row)
                stats["not_parsed"] += 1
                continue
            stats["located"] += 1
            cfg, hide, show = usp.class_group_words(mods)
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
            exp_within = within_expected(within, key, withins, sup)
            row.update({
                "names": " ".join(rec_names), "cfg_decl": cfg or "", "cfg_record": rec_cfg,
                "cfg_ok": ("yes" if rec_cfg.lower() == cfg.lower() else "no") if cfg else "n/a",
                "hide_decl": ",".join(hide), "show_decl": ",".join(show),
                "list_record": ",".join(rec_list),
                "list_ok": "yes" if [x.lower() for x in rec_list] == [x.lower() for x in exp_list] else "no",
                "within_decl": within, "ref_name": ref_name, "within_expected": exp_within,
                "within_ok": "yes" if ref_name.lower() == exp_within.lower() else "no",
                "deps_ok": "yes" if [x.lower() for x in rec_names] == deps else "no",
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
            if row["deps_ok"] == "yes":
                stats["deps_yes"] += 1
            else:
                stats["deps_no"] += 1
            rows.append(row)
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, ARTIFACT)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("wrote %s: %d row(s) (%d tail-run, %d declaration-rule, %d defaults-start, %d payload-terminator, "
          "%d no-parse); cfg yes %d no %d; list yes %d no %d; within yes %d no %d; deps yes %d no %d"
          % (path, len(rows), stats["located"] - stats["located_declaration"]
             - stats["located_defaults_start"] - stats["located_terminator"],
             stats["located_declaration"], stats["located_defaults_start"], stats["located_terminator"],
             stats["no_parse"], stats["cfg_yes"], stats["cfg_no"], stats["list_yes"], stats["list_no"],
             stats["within_yes"], stats["within_no"], stats["deps_yes"], stats["deps_no"]))
    return 0 if (stats["cfg_no"] == 0 and stats["list_no"] == 0 and stats["within_no"] == 0
                 and stats["deps_no"] == 0 and stats["no_parse"] == 0) else 1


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
    by_kind = collections.Counter()
    for row in rows:
        if row["located_by"] not in LOCATED_BY:
            print("FAIL uscript-classgroup: %s.%s located_by %r"
                  % (row["package"], row["class"], row["located_by"]))
            return 1
        try:
            if not (0 <= int(row["start"]) < int(row["stop"])):
                raise ValueError
        except (TypeError, ValueError):
            print("FAIL uscript-classgroup: %s.%s span %r..%r"
                  % (row["package"], row["class"], row["start"], row["stop"]))
            return 1
        by_kind[row["located_by"]] += 1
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
        if row["within_ok"] != "no-parse" and \
                row["within_ok"] != ("yes" if row["ref_name"].lower() == row["within_expected"].lower()
                                     else "no"):
            print("FAIL uscript-classgroup: %s.%s within_ok disagrees with ref_name/within_expected"
                  % (row["package"], row["class"]))
            return 1
        if row["deps_ok"] not in ("yes", "no-parse"):
            print("FAIL uscript-classgroup: %s.%s deps_ok %r"
                  % (row["package"], row["class"], row["deps_ok"]))
            return 1
        if row["deps_ok"] == "no":
            print("FAIL uscript-classgroup: %s.%s dependency names array does not follow the chain rule"
                  % (row["package"], row["class"]))
            return 1
        if row["within_ok"] != "no-parse":
            _wexp = row["within_decl"] or row["within_inherited"] or "Object"
            if _wexp.lower() != row["within_expected"].lower():
                print("FAIL uscript-classgroup: %s.%s within_expected %r disagrees with within_decl/"
                      "within_inherited (%r)" % (row["package"], row["class"],
                                                 row["within_expected"], _wexp))
                return 1
    if not all(by_kind[k] for k in LOCATED_BY):
        print("FAIL uscript-classgroup: %s carries %r located_by rows" % (ARTIFACT, dict(by_kind)))
        return 1
    # The writer's group words are the declaration words the census scored.
    assert usp.CLASS_GROUP_WORDS == frozenset(("config", "hidecategories", "showcategories"))
    # Dependency array: the ancestor package chain, deduplicated, own package first.
    _dsup = {("p", "c"): ("q", "b"), ("q", "b"): ("q", "a"), ("q", "a"): ("", ""),
             ("p", "own"): ("p", "c")}
    if (usp.class_dependencies("p", "c", sup=_dsup) != ["p", "q"]
            or usp.class_dependencies("q", "b", sup=_dsup) != ["q"]
            or usp.class_dependencies("p", "own", sup=_dsup) != ["p", "q"]
            or usp.class_dependencies("z", "none", sup=_dsup) != ["z"]):
        print("FAIL uscript-classgroup: class_dependencies does not follow the ancestor package chain")
        return 1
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
    # ConfigName: own declaration wins, else the nearest ancestor, else System.
    cce = usp.class_config_expected
    if (cce({"config(probe)"}, ({"config(ucmenu)"},)) != "probe"
            or cce((), ({"config(ucmenu)"},)) != "ucmenu"
            or cce((), ({"native"},)) != "System"):
        print("FAIL uscript-classgroup: class_config_expected does not follow the chain rule")
        return 1
    # Within inherits: own declaration wins, else the nearest ancestor, else Object.
    _wsup = {("p", "c"): ("p", "b"), ("p", "b"): ("p", "a"), ("p", "a"): ("core", "object")}
    _ws = {("p", "b"): "PlayerController", ("p", "a"): "Controller"}
    if (within_expected("Own", ("p", "c"), _ws, _wsup) != "Own"
            or within_expected("", ("p", "c"), _ws, _wsup) != "PlayerController"
            or within_expected("", ("p", "z"), _ws, _wsup) != "Object"):
        print("FAIL uscript-classgroup: within_expected does not follow the chain rule")
        return 1
    # The locator: a synthetic group at 2 is found; a wrong ConfigName expectation is not; a duplicate name
    # array (or one without the class's own package) is not a candidate.
    class _P:
        def __init__(self, names):
            self.names = names

        def name(self, i):
            return self.names[i]
    pkg = _P(["Engine", "Core", "System", "Probe", "MyPkg", "Other"])
    body = bytearray(b"\xaa" * 6)
    grp = usp.class_group_bytes([4, 0], -2, 2, [0])
    pay = bytes(body) + grp
    if locate_by_declaration(pay, 2, len(pay), len(pkg.names), pkg, "system", ["engine"],
                             "mypkg", {"engine", "core", "mypkg"}, exp_deps=["mypkg", "engine"]) != 6:
        print("FAIL uscript-classgroup: locate_by_declaration did not find the synthetic group at 6")
        return 1
    if locate_by_declaration(pay, 2, len(pay), len(pkg.names), pkg, "system", ["engine"],
                             "mypkg", {"engine", "core", "mypkg"}, exp_deps=["engine", "mypkg"]) is not None:
        print("FAIL uscript-classgroup: locate_by_declaration admitted a dependency order the chain "
              "rule does not give")
        return 1
    if locate_by_declaration(pay, 2, len(pay), len(pkg.names), pkg, "user", ["engine"],
                             "mypkg", {"engine", "core", "mypkg"}) is not None:
        print("FAIL uscript-classgroup: locate_by_declaration admitted a wrong ConfigName expectation")
        return 1
    dup = usp.class_group_bytes([4, 4], -2, 2, [0])
    pay2 = bytes(body) + dup
    if locate_by_declaration(pay2, 2, len(pay2), len(pkg.names), pkg, "system", ["engine"],
                             "mypkg", {"engine", "core", "mypkg"}) is not None:
        print("FAIL uscript-classgroup: locate_by_declaration admitted a duplicated dependency name")
        return 1
    # The two stops a `class_tail_run.csv` miss falls back to: a block start that is 4 bytes past a
    # bounds stop (`defaults-start`), and a payload ending on the empty block's single `00` terminator
    # (`payload-terminator`). A payload whose last byte is not that terminator gets no third try.
    _args = (len(pkg.names), pkg, "system", ["engine"], "mypkg", {"engine", "core", "mypkg"})
    _dpay = bytes(body) + grp + b"\xde\xad\xbe\xef"
    _dstop = 6 + len(grp)
    _hit = locate_missing_group(_dpay, None, _dstop, *_args, exp_deps=["mypkg", "engine"])
    if _hit != ((6, _dstop), "defaults-start"):
        print("FAIL uscript-classgroup: locate_missing_group did not place a defaults-start group (%r)" % (_hit,))
        return 1
    if locate_missing_group(_dpay, (2, _dstop), _dstop, *_args,
                            exp_deps=["mypkg", "engine"]) != ((6, _dstop), "declaration-rule"):
        print("FAIL uscript-classgroup: locate_missing_group did not keep the declaration-rule stop first")
        return 1
    if locate_missing_group(_dpay, (2, len(_dpay)), _dstop, *_args,
                            exp_deps=["mypkg", "engine"]) != ((6, _dstop), "defaults-start"):
        print("FAIL uscript-classgroup: locate_missing_group let a wrong run stop displace defaults-start")
        return 1
    _tpay = bytes(body) + grp + b"\x00"
    _hit = locate_missing_group(_tpay, None, None, *_args, exp_deps=["mypkg", "engine"])
    if _hit != ((6, len(_tpay) - 1), "payload-terminator"):
        print("FAIL uscript-classgroup: locate_missing_group did not place a payload-terminator group (%r)"
              % (_hit,))
        return 1
    _npay = bytes(body) + grp + b"\x01"
    if locate_missing_group(_npay, None, None, *_args, exp_deps=["mypkg", "engine"])[0] is not None:
        print("FAIL uscript-classgroup: locate_missing_group used a non-zero terminator byte")
        return 1
    _badargs = (len(pkg.names), pkg, "user", ["engine"], "mypkg", {"engine", "core", "mypkg"})
    if locate_missing_group(_tpay, None, None, *_badargs, exp_deps=["mypkg", "engine"])[0] is not None:
        print("FAIL uscript-classgroup: locate_missing_group admitted a wrong ConfigName expectation")
        return 1
    n_yes = sum(1 for r in rows if r["cfg_ok"] == "yes")
    print("ok   uscript-classgroup: %d located class record(s) (%d tail-run, %d declaration-rule, "
          "%d defaults-start, %d payload-terminator), cfg agreed %d, list agreed %d, within agreed %d, "
          "deps agreed %d"
          % (len(rows), by_kind["tail-run"], by_kind["declaration-rule"], by_kind["defaults-start"],
             by_kind["payload-terminator"], n_yes,
             sum(1 for r in rows if r["list_ok"] == "yes"),
             sum(1 for r in rows if r["within_ok"] == "yes"),
             sum(1 for r in rows if r["deps_ok"] == "yes")))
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
