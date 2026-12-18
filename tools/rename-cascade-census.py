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

`--plan-sweep` takes the census one step further than a row: it runs **the planner the build calls**
(`tools/uscript-package.py`'s `plan_class_edits` and then `plan_rename_cascade`) over every target and writes
`inventory/rename_cascade_plan.csv` -- one row per census target with whether the plan step admits the rename,
the importer rows' own mode, importer count and owner-text count against the census, and whether each agrees;
a refused target records the raise from `plan_class_edits`. A census row is then an admission the planner
actually makes rather than the census's own prediction.

    python3 tools/rename-cascade-census.py --plan-sweep "$SYSTEM_DIR" -o inventory
    python3 tools/rename-cascade-census.py --check          # shape-only, no dump, no writes (make ci)

Entries `inventory/rename_cascade_census.csv` and `inventory/rename_cascade_plan.csv` are game-data-free
(names and counts only) and are committed.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys
import tempfile

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
COLUMNS = ["package", "class", "importers", "mode", "owner_decl", "unrelated_sites", "unrelated_families",
           "class_tokens", "other_tokens", "owner_texts", "owner_shared", "old_index", "width_cross"]
MODE_ORDER = ("inplace", "append", "mixed")
PLAN_COLUMNS = ["package", "class", "census_mode", "admitted", "plan_mode", "plan_importers",
                "plan_owner_texts", "agree", "detail"]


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


def _plan_edit_text(up, text, old, new):
    """`text` with its class declaration's own name token renamed (never a leading `// class Old` banner)."""
    cd = up.class_declaration(text)
    if cd is None:
        raise ValueError("no class declaration in the class text")
    s, e = cd[4]
    decl = text[s:e]
    decl2, n = re.subn(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(old), new, decl, count=1,
                       flags=re.IGNORECASE)
    if n != 1:
        raise ValueError("the declaration span carries no %s token" % old)
    return text[:s] + decl2 + text[e:]


def _plan_accepts(up, specs):
    """`{spec: error}` for specs the build's `plan_class_edits` refuses; `{}` when it admits every one."""
    try:
        up.plan_class_edits(specs)
        return {}
    except (ValueError, OSError):
        bad = {}
        for sp in specs:
            try:
                up.plan_class_edits([sp])
            except (ValueError, OSError) as exc:
                bad[sp] = str(exc)
        return bad


def _plan_rename_rows(up, specs, system, chunk=100):
    """`({spec: rows}, {spec: error})`: `plan_rename_cascade` per spec, split to isolate a refusal."""
    rows, errs = {}, {}
    for ci in range(0, len(specs), chunk):
        part = specs[ci:ci + chunk]
        try:
            _pk, rr = up.plan_rename_cascade(part, system)
            for sp in part:
                rows[sp] = rr
            print("plan sweep chunk %d/%d ok (%d specs)" % (ci // chunk + 1,
                  (len(specs) + chunk - 1) // chunk, len(part)), flush=True)
        except (ValueError, OSError) as exc:
            for sp in part:
                try:
                    _pk, rr = up.plan_rename_cascade([sp], system)
                    rows[sp] = rr
                except (ValueError, OSError) as exc2:
                    errs[sp] = str(exc2)
            print("plan sweep chunk %d/%d split (%s)" % (ci // chunk + 1,
                  (len(specs) + chunk - 1) // chunk, str(exc)[:120]), flush=True)
    return rows, errs


def plan_sweep(system, census_rows=None, out="inventory"):
    """Run the build's planner over every census target and write `rename_cascade_plan.csv`."""
    up = _load_up()
    rows = census_rows if census_rows is not None else compute(system)
    files = {f[:-2].lower(): f for f in os.listdir(system) if f.lower().endswith(".u")}
    pkgs = {}

    def pkg(n):
        n = n.lower()
        if n not in pkgs:
            pkgs[n] = _package(os.path.join(system, files[n]))
        return pkgs[n]

    tmp = tempfile.mkdtemp(prefix="rename-cascade-plan-")
    specs, spec_key, make_err = {}, {}, {}
    for r in rows:
        key = (r["package"], r["class"])
        if r["mode"] not in MODE_ORDER:
            stub = os.path.join(tmp, "stub__%s__%s.uc" % key)
            with open(stub, "w", encoding="utf-8") as fh:
                fh.write("class %sX extends Object;\n" % r["class"])
            specs[key] = "%s/%s=%s" % (r["package"], r["class"], stub)
            continue
        p = pkg(r["package"])
        texts = up.class_texts(p)
        hit = next((c for c in texts if c.lower() == r["class"]), None)
        if hit is None:
            make_err[key] = "the owner package has no class text for %s" % r["class"]
            continue
        v = texts[hit]
        tx = v[0] if isinstance(v, (tuple, list)) else v
        new = hit + "X"
        try:
            ntx = _plan_edit_text(up, tx, hit, new)
        except ValueError as exc:
            make_err[key] = str(exc)
            continue
        path = os.path.join(tmp, "%s__%s.uc" % (r["package"], hit))
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(ntx)
        sp = "%s/%s=%s" % (r["package"], hit, path)
        specs[key] = sp
        spec_key[sp] = key

    writable_keys = [k for k in ((r["package"], r["class"]) for r in rows if r["mode"] in MODE_ORDER)]
    w_specs = [specs[k] for k in writable_keys if k in specs]
    bad_cls = _plan_accepts(up, w_specs) if w_specs else {}
    ok_specs = [sp for sp in w_specs if sp not in bad_cls]
    rowmap, rename_err = _plan_rename_rows(up, ok_specs, system)
    # The 30 refused targets: the plan step raises before the rename planner is reached.
    ref_keys = [(r["package"], r["class"]) for r in rows if r["mode"] not in MODE_ORDER]
    ref_bad = {}
    for k in ref_keys:
        sp = specs.get(k)
        if sp is None:
            ref_bad[k] = "no stub spec"
            continue
        try:
            up.plan_class_edits([sp])
            ref_bad[k] = ""
        except (ValueError, OSError) as exc:
            ref_bad[k] = str(exc)

    out_rows = []
    n_admit = n_agree = 0
    for r in rows:
        key = (r["package"], r["class"])
        base = {"package": r["package"], "class": r["class"], "census_mode": r["mode"],
                "admitted": "0", "plan_mode": "", "plan_importers": "0", "plan_owner_texts": "0",
                "agree": "0", "detail": ""}
        if r["mode"] in MODE_ORDER:
            sp = specs.get(key)
            if key in make_err:
                base["detail"] = make_err[key]
            elif sp in bad_cls:
                base["detail"] = bad_cls[sp]
            elif sp in rename_err:
                base["detail"] = rename_err[sp]
            elif sp in rowmap:
                rr = rowmap[sp]
                imp = [x for x in rr if (x[1] or "").lower() == key[0] and (x[2] or "").lower() == key[1]
                       and (x[0] or "").lower() != key[0]]
                own = [x for x in rr if (x[0] or "").lower() == key[0] and (x[1] or "").lower() == key[0]
                       and (x[2] or "").lower() == key[1]]
                modes = sorted(set((x[5] or "").lower() for x in imp))
                pmode = modes[0] if len(modes) == 1 else ("mixed" if len(modes) > 1 else "")
                own_texts = own[0][4] if own else 0
                base.update({"admitted": "1", "plan_mode": pmode, "plan_importers": str(len(imp)),
                             "plan_owner_texts": str(own_texts)})
                why = []
                if pmode != r["mode"]:
                    why.append("mode %s != %s" % (pmode, r["mode"]))
                if str(len(imp)) != str(r["importers"]):
                    why.append("importers %d != %s" % (len(imp), r["importers"]))
                if str(own_texts) != str(r["owner_texts"]):
                    why.append("owner_texts %d != %s" % (own_texts, r["owner_texts"]))
                base["agree"] = "0" if why else "1"
                base["detail"] = "; ".join(why)
            else:
                base["detail"] = "the planner returned no rows"
        else:
            err = ref_bad.get(key, "")
            base["admitted"] = "1" if not err else "0"
            base["agree"] = "1" if err else "0"
            base["detail"] = err or "plan_class_edits admitted a no-export target"
        if base["admitted"] == "1":
            n_admit += 1
        if base["agree"] == "1":
            n_agree += 1
        out_rows.append(base)

    path = os.path.join(out, "rename_cascade_plan.csv")
    os.makedirs(out, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=PLAN_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in out_rows:
            w.writerow(r)
    bad = [r for r in out_rows if r["agree"] != "1"]
    print("wrote %s: %d targets, %d admitted, %d agree" % (path, len(out_rows), n_admit, n_agree))
    for r in bad[:10]:
        print("  DISAGREE %s/%s: %s (census %s, %s) %s" % (
            r["package"], r["class"], r["detail"], r["census_mode"], r["plan_mode"], r["admitted"]))
    return 0


def _plan_check(census_path):
    """Problems tying `inventory/rename_cascade_plan.csv` to the census row for row (dump-free)."""
    import checkcsv
    path = os.path.join(ROOT, "inventory", "rename_cascade_plan.csv")
    problems = checkcsv.shape(path, PLAN_COLUMNS, rows_min=500, key="agree")
    if problems:
        return problems
    have = list(csv.DictReader(open(census_path, newline="", encoding="utf-8")))
    plan = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    by = {(r["package"], r["class"]): r for r in have}
    out = []
    if len(plan) != len(have):
        out.append("plan has %d rows, census %d" % (len(plan), len(have)))
    seen = set()
    for p in plan:
        key = (p["package"], p["class"])
        seen.add(key)
        c = by.get(key)
        if c is None:
            out.append("plan row %s/%s is not a census row" % key)
            continue
        if p["census_mode"] != c["mode"]:
            out.append("%s/%s: census_mode %s != census %s" % (key[0], key[1], p["census_mode"], c["mode"]))
        elif c["mode"] in MODE_ORDER:
            want = (p["admitted"], p["agree"], p["plan_mode"], p["plan_importers"], p["plan_owner_texts"])
            got = ("1", "1", c["mode"], c["importers"], c["owner_texts"])
            if want != got:
                out.append("%s/%s: admitted/agree/mode/importers/owner_texts %r != %r" % (key[0], key[1], want, got))
        elif p["admitted"] != "0" or p["agree"] != "1":
            out.append("%s/%s: refused row admitted=%s agree=%s" % (key[0], key[1], p["admitted"], p["agree"]))
    if seen != set(by):
        out.append("%d census rows have no plan row" % len(set(by) - seen))
    return out[:5]


def check(system=None):
    import checkcsv
    path = os.path.join(ROOT, "inventory", "rename_cascade_census.csv")
    problems = checkcsv.shape(path, COLUMNS, rows_min=400, key="mode") + _self_check()
    problems += _plan_check(path)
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
    pl = list(csv.DictReader(open(os.path.join(ROOT, "inventory", "rename_cascade_plan.csv"),
                                  newline="", encoding="utf-8")))
    padm = sum(1 for r in pl if r.get("admitted") == "1")
    pagree = sum(1 for r in pl if r.get("agree") == "1")
    return checkcsv.report("rename-cascade-census", [],
                           "%d targets: %d writable (%d inplace, %d append, %d mixed), %d refused "
                           "(%d owner Class import row, %d no declaration); "
                           "%d with a width-crossing old name entry (%d also shared by another owner site); "
                           "%d owner_shared; plan sweep admits %d of %d and agrees %d; "
                           "cells (width_cross/owner_shared/mode): %s"
                           % (len(have), writable, inplace, append, mixed, len(have) - writable,
                              oimp, onone, wcross, wshared, oshared, padm, pagree, len(pl), cell_txt))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system", nargs="?", help="the dump's System directory (18 .u packages)")
    ap.add_argument("-o", "--out", default="inventory", help="output directory")
    ap.add_argument("--check", nargs="?", const="", default=None,
                    help="shape-check the committed artifact (no dump); with a SYSTEM path, also recompute")
    ap.add_argument("--plan-sweep", action="store_true",
                    help="run the build's planner over every target and write rename_cascade_plan.csv (dump)")
    args = ap.parse_args()
    if args.check is not None:
        return check(args.check or None)
    if not args.system:
        ap.print_usage()
        print("FAIL rename-cascade-census: needs the System directory (or --check)")
        return 2
    rows = compute(args.system)
    if args.plan_sweep:
        return plan_sweep(args.system, rows, args.out)
    path = write_csv(rows, args.out)
    modes = collections.Counter(r["mode"].split(":")[0] for r in rows)
    print("wrote %s: %d targets, %s" % (path, len(rows), ", ".join("%s %d" % kv for kv in sorted(modes.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
