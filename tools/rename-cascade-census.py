#!/usr/bin/env python3
"""The class-rename cascade census: every foreign class import, its sites and text tokens.

The compile stage renames a class declaration by writing its export record and `Class` payload front. Another
package that imports the class holds the old spelling in its own name table through a `Class` import row, and
`tools/uscript-package.py`'s `plan_rename_cascade` moves it **in place** when every site naming that entry is a
class reference, or **appends** the new spelling and moves only the class references when an unrelated site
(e.g. an imported `ObjectProperty` or an exported member) shares the entry. A package's own class **texts**
spell the class in its class positions too: `class'X'`, `extends`/`within`, a type (`var`/`local`/parameter/
return, `array<X>`/`class<X>`), a one-argument cast, an object literal or `X.default`/`X.static`; those
tokens are rewritten with the class, while a same-spelled member access, variable, function call or quoted
state/name string is left alone.

This tool measures that whole population from the 18 shipped packages -- one row per foreign class-import
target, plus each target's owner-package side:

  * `importers` -- packages importing the class from another package;
  * `mode` -- `inplace` (all class references only), `append` (an unrelated site shares the entry) or
    `mixed` (importers of the target differ), or `refused:<reason>` (`no-export` when the owner package
    exports no `Class` of that name -- a native-only class such as `Core.ArrayProperty` that packages
    import by name but whose package carries no class declaration to rename);
  * `owner_decl` -- `export` when the owner package exports the `Class` (every writable target), `import`
    when it declares the name only in its own `Class` import rows (a native class: `Core`'s 17,
    `Engine`'s 8 -> 25 of the 30 refused), or `none` when the owner names it in neither table (`Core`
    `DelegateProperty`, `Package`, `Property`, `State`; `Engine` `VertMesh` -> 5 of the 30);
  * `unrelated_sites` / `unrelated_families` -- the non-class sites sharing the name entry;
  * `class_tokens` / `other_tokens` -- tokens spelling the class in the importers' class texts, split by
    whether the token is a class reference (rewritten) or an unrelated identifier (left alone);
  * `owner_texts` -- the owner package's other class texts carrying a class reference to the renamed class;
  * `owner_shared` -- 1 when the owner package itself has another name-index site naming the class's old
    name entry -- any table field (another export's name, an import's three names), any payload site
    (`collect_name_sites`: a property Category, a defaults tag, a stored script operand, a front value)
    or a class-closing-group value -- the entry `prune_names` keeps; the renamed `Class` export's own
    name field and its own front Name value are not counted, because the rename moves them;
  * `old_index` -- the index the owner package's name table gives the class; `width_cross` -- 1 when removing
    that entry would change the compact encoding width of a site in the owner package (`prune_names` keeps
    such an entry: `name_prune_kept_width`, the width residue a class rename leaves).

`--check` also prints the 11 non-empty `(width_cross, owner_shared, mode)` cells the writable rows fall in,
and fails a writable row whose `width_cross`/`owner_shared` is outside 0/1.

    python3 tools/rename-cascade-census.py "$SYSTEM_DIR" -o inventory
    python3 tools/rename-cascade-census.py --check          # shape-only, no dump, no writes (make ci)

Entry `inventory/rename_cascade_census.csv` is game-data-free (names and counts only) and is committed.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
COLUMNS = ["package", "class", "importers", "mode", "owner_decl", "unrelated_sites", "unrelated_families",
           "class_tokens", "other_tokens", "owner_texts", "owner_shared", "old_index", "width_cross"]
MODE_ORDER = ("inplace", "append", "mixed")


def _load_up():
    spec = importlib.util.spec_from_file_location("uscript_package", os.path.join(TOOLS, "uscript-package.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _package(path):
    from ue2pkg import Package
    p = Package(path)
    p.read_names()
    p.read_imports()
    p.read_exports()
    return p


def _text_stats(up, texts):
    """`(class_tokens, other_tokens, class_texts)` for one package's class texts.

    `class_tokens[spelling]` counts tokens in a class-reference position (`_class_ref_marks(want=None)`),
    `other_tokens[spelling]` counts same-spelled ident/quoted occurrences outside one, and `class_texts[spelling]`
    is the set of class names whose text carries at least one class-reference token of that spelling.
    """
    ct = collections.Counter()
    ot = collections.Counter()
    ctexts = collections.defaultdict(set)
    for cls, v in texts.items():
        tx = v[0] if isinstance(v, (tuple, list)) else v
        if not tx:
            continue
        toks, bad = up.ulx.lex(tx)
        if bad is not None:
            continue
        code = [(k, a, b) for k, a, b in toks if k not in ("space", "comment")]
        words = [tx[a:b].lower() for k, a, b in code]
        segs = [tx[a:b] for k, a, b in code]
        marks = up._class_ref_marks(code, words, segs, None)
        for i, (k, a, b) in enumerate(code):
            if i in marks:
                if k == "quoted":
                    seg = segs[i]
                    if len(seg) >= 3 and seg[0] == "'" and seg[-1] == "'":
                        sp = seg[1:-1].lower()
                    else:
                        continue
                else:
                    sp = words[i]
                ct[sp] += 1
                ctexts[sp].add(cls.lower())
            elif k == "ident":
                ot[words[i]] += 1
            elif k == "quoted":
                seg = segs[i]
                if len(seg) >= 3 and seg[0] == "'" and seg[-1] == "'":
                    ot[seg[1:-1].lower()] += 1
    return ct, ot, ctexts


def _owner_shared(hit, old, own_sites):
    """1 when another site in the owner package names the class's old name entry (the `prune_names` test).

    Every table field, payload site and class-group value counts except the two sites a class rename itself
    moves: the hit export's `name` field and its own Class-front last value.
    """
    psites, tsites, groups, _unread = own_sites
    hit_idx = hit["index"]
    for rec, fld in tsites:
        if rec.get(fld) == old and not (rec is hit and fld == "name"):
            return 1
    for idx, lst in psites.items():
        for _o, v, k in lst:
            if v == old and not (idx == hit_idx and k == "front"):
                return 1
    for _idx, (_s, _e, g) in groups.items():
        vals = list(g.get("names") or ()) + list(g.get("list") or ()) + [g.get("cfg")]
        if old in vals:
            return 1
    return 0


def _self_check():
    """Fixtures for `_owner_shared` (dump-free, driven by `--check`)."""
    hit = {"index": 0, "name": 5}
    cases = [
        ("own export name and own front alone are not shared", 0,
         ({0: [(8, 5, "front")]}, [(hit, "name")], {}, {})),
        ("another export's name field counts", 1,
         ({0: [(8, 5, "front")]}, [(hit, "name"), ({"index": 1, "name": 5}, "name")], {}, {})),
        ("a payload property Category counts", 1,
         ({0: [(8, 5, "front")], 1: [(12, 5, "property-category")]}, [(hit, "name")], {}, {})),
        ("a class-group value counts", 1,
         ({}, [(hit, "name")], {0: (0, 1, {"cfg": 5})}, {})),
    ]
    out = []
    for name, want, sites in cases:
        got = _owner_shared(hit, 5, sites)
        if got != want:
            out.append("owner_shared fixture failed (%s): got %d expected %d" % (name, got, want))
    return out


def compute(system):
    up = _load_up()
    pkgs = {}
    texts = {}
    stats = {}
    sites = {}
    names = sorted(f for f in os.listdir(system) if f.lower().endswith(".u"))
    for f in names:
        pn = f[:-2].lower()
        p = _package(os.path.join(system, f))
        pkgs[pn] = p
        texts[pn] = up.class_texts(p)
        stats[pn] = _text_stats(up, texts[pn])
    for pn, p in pkgs.items():
        kinds = {i + 1: p.class_name_of(e) for i, e in enumerate(p.exports)}
        blobs = {e["index"]: p.data[e["offset"]:e["offset"] + e["size"]] for e in p.exports}
        sites[pn] = up.collect_name_sites(p, kinds, blobs)
    # `_site_values[package]` -- every name index a site in the package holds (`prune_names`' own set): a
    # removal shifts each later value down by one and a compact index's width changes at its 6-bit bounds
    # (63/64, 8191/8192).
    _site_values = {}
    for pn in pkgs:
        _ps, _ts, _gs, _un = sites[pn]
        _sv = set()
        for _rec, _fld in _ts:
            if _rec.get(_fld):
                _sv.add(_rec[_fld])
        for _lst in _ps.values():
            for _o, _v, _k in _lst:
                if _v:
                    _sv.add(_v)
        for _s0, _e0, _g in _gs.values():
            for _v in list(_g.get("names") or ()) + list(_g.get("list") or ()) + [_g.get("cfg")]:
                if _v:
                    _sv.add(_v)
        _site_values[pn] = _sv
    targets = collections.defaultdict(lambda: collections.defaultdict(list))
    for pn, p in pkgs.items():
        for i, im in enumerate(p.imports or ()):
            if p.name(im["class"]) != "Class":
                continue
            own = (p.owner_of(-(i + 1)) or "").lower()
            if own == pn:
                continue
            targets[(own, p.name(im["name"]).lower())][pn].append(i)
    rows = []
    for (own, cl), impd in sorted(targets.items()):
        modes = []
        refused = []
        unrel = collections.Counter()
        class_tokens = other_tokens = unrelated_sites = 0
        for pn, rows_i in sorted(impd.items()):
            p = pkgs[pn]
            if len(rows_i) != 1:
                refused.append("multi-import-row")
                continue
            k = p.imports[rows_i[0]]["name"]
            psites, tsites, groups, unread = sites[pn]
            if unread:
                refused.append("unread")
                continue
            cr, un = up.split_import_name_sites(p, own, k, rows_i, psites, tsites, groups)
            if cr == 0:
                refused.append("no-class-ref")
                continue
            new_held = any((p.name(i) or "").lower() == (cl + "x") for i in range(len(p.names or [])))
            modes.append("append" if (un or new_held) else "inplace")
            unrel.update(un)
            unrelated_sites += sum(un.values())
            class_tokens += stats[pn][0].get(cl, 0)
            other_tokens += stats[pn][1].get(cl, 0)
        # owner package side
        op = pkgs.get(own)
        owner_texts = 0
        owner_shared = 0
        old_index = 0
        width_cross = 0
        owner_decl = "none"
        hit = None
        if op is not None:
            owner_texts = len(stats[own][2].get(cl, set()) - {cl})
            kinds = {i + 1: op.class_name_of(e) for i, e in enumerate(op.exports)}
            hit = next((e for e in op.exports if kinds.get(e["index"] + 1) == "Class"
                        and (op.name(e["name"]) or "").lower() == cl), None)
            if hit is not None:
                owner_decl = "export"
                old = hit["name"]
                old_index = old
                owner_shared = _owner_shared(hit, old, sites[own])
                wi = up.sd.write_index
                width_cross = int(any(len(wi(v - 1)) != len(wi(v))
                                      for v in _site_values.get(own, ()) if v > old))
            elif any(op.name(im["class"]) == "Class"
                     and (op.name(im["name"]) or "").lower() == cl for im in op.imports or ()):
                owner_decl = "import"
        if refused:
            mode = "refused:" + sorted(set(refused))[0]
        elif not modes:
            mode = "refused:no-importer"
        elif hit is None:
            mode = "refused:no-export"
        elif len(set(modes)) == 1:
            mode = modes[0]
        else:
            mode = "mixed"
        fams = ";".join("%s=%d" % (k, v) for k, v in sorted(unrel.items()))
        rows.append({
            "package": own, "class": cl, "importers": len(impd), "mode": mode,
            "owner_decl": owner_decl,
            "unrelated_sites": unrelated_sites, "unrelated_families": fams,
            "class_tokens": class_tokens, "other_tokens": other_tokens,
            "owner_texts": owner_texts, "owner_shared": owner_shared,
            "old_index": old_index, "width_cross": width_cross,
        })
    return rows


def write_csv(rows, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "rename_cascade_census.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return path


def check(system=None):
    import checkcsv
    path = os.path.join(ROOT, "inventory", "rename_cascade_census.csv")
    problems = checkcsv.shape(path, COLUMNS, rows_min=400, key="mode") + _self_check()
    if system and not problems:
        rows = compute(system)
        have = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
        if len(have) != len(rows):
            problems.append("has %d rows, computed %d" % (len(have), len(rows)))
        else:
            for a, b in zip(have, rows):
                if [a.get(c, "") for c in COLUMNS] != [str(b.get(c, "")) for c in COLUMNS]:
                    problems.append("row %s/%s differs" % (b["package"], b["class"]))
                    break
    if problems:
        return checkcsv.report("rename-cascade-census", problems, "")
    have = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    bad = [r for r in have
           if (r.get("owner_decl") == "export") != (r["mode"] in MODE_ORDER)
           or (r["mode"] not in MODE_ORDER and r.get("owner_decl") not in ("import", "none"))]
    if bad:
        return checkcsv.report("rename-cascade-census",
                               ["%d row(s) have owner_decl disagreeing with mode (e.g. %s/%s)"
                                % (len(bad), bad[0].get("package"), bad[0].get("class"))], "")
    bad_cell = [r for r in have if r["mode"] in MODE_ORDER
                and (r.get("width_cross") not in ("0", "1") or r.get("owner_shared") not in ("0", "1"))]
    if bad_cell:
        return checkcsv.report("rename-cascade-census",
                               ["%d writable row(s) with a width_cross/owner_shared outside 0/1 (e.g. %s/%s)"
                                % (len(bad_cell), bad_cell[0].get("package"), bad_cell[0].get("class"))], "")
    writable = sum(1 for r in have if r["mode"] in MODE_ORDER)
    inplace = sum(1 for r in have if r["mode"] == "inplace")
    append = sum(1 for r in have if r["mode"] == "append")
    mixed = sum(1 for r in have if r["mode"] == "mixed")
    wcross = sum(1 for r in have if str(r.get("width_cross")) == "1")
    wshared = sum(1 for r in have if str(r.get("width_cross")) == "1"
                  and str(r.get("owner_shared")) == "1")
    oshared = sum(1 for r in have if str(r.get("owner_shared")) == "1")
    oimp = sum(1 for r in have if r.get("owner_decl") == "import")
    onone = sum(1 for r in have if r.get("owner_decl") == "none")
    cells = collections.Counter((r["width_cross"], r["owner_shared"], r["mode"])
                                for r in have if r["mode"] in MODE_ORDER)
    cell_txt = ", ".join("%s/%s/%s=%d" % (k[0], k[1], k[2], v) for k, v in sorted(cells.items()))
    return checkcsv.report("rename-cascade-census", [],
                           "%d targets: %d writable (%d inplace, %d append, %d mixed), %d refused "
                           "(%d owner Class import row, %d no declaration); "
                           "%d with a width-crossing old name entry (%d also shared by another owner site); "
                           "%d owner_shared; cells (width_cross/owner_shared/mode): %s"
                           % (len(have), writable, inplace, append, mixed, len(have) - writable,
                              oimp, onone, wcross, wshared, oshared, cell_txt))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system", nargs="?", help="the dump's System directory (18 .u packages)")
    ap.add_argument("-o", "--out", default="inventory", help="output directory")
    ap.add_argument("--check", nargs="?", const="", default=None,
                    help="shape-check the committed artifact (no dump); with a SYSTEM path, also recompute")
    args = ap.parse_args()
    if args.check is not None:
        return check(args.check or None)
    if not args.system:
        ap.print_usage()
        print("FAIL rename-cascade-census: needs the System directory (or --check)")
        return 2
    rows = compute(args.system)
    path = write_csv(rows, args.out)
    modes = collections.Counter(r["mode"].split(":")[0] for r in rows)
    print("wrote %s: %d targets, %s" % (path, len(rows), ", ".join("%s %d" % kv for kv in sorted(modes.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
