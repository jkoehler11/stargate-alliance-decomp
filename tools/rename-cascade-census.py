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
    that entry would narrow a site's compact encoding in the owner package across a 6-bit boundary. An
    unshared old entry renames in place (same index), and where an old entry is released `prune_names`
    re-encodes the narrowed site one byte shorter (`name_prune_width_shrunk`; `--keep-payload-sizes` keeps
    the entry instead, `name_prune_kept_width`).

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
APPLY_COLUMNS = ["package", "class", "census_mode", "plan_ok", "applied", "packages_touched",
                 "packages_changed", "owner_ok", "importers_ok", "bytes_shipped", "bytes_written",
                 "detail"]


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


def _system_dirs(system):
    """`{lower package name: its own spelling}` for the `.u` files in the System directory."""
    out = {}
    for f in sorted(os.listdir(system)):
        if f.lower().endswith(".u"):
            out[f[:-2].lower()] = f[:-2]
    return out


def _class_text_path(tree, pkg_dir, cls):
    """The class's `.uc` path in a text tree, matched case-insensitively, or None."""
    d = os.path.join(tree, pkg_dir)
    if not os.path.isdir(d):
        alt = next((x for x in os.listdir(tree) if x.lower() == pkg_dir.lower()), None)
        if alt is None:
            return None
        d = os.path.join(tree, alt)
    p = os.path.join(d, cls + ".uc")
    if os.path.isfile(p):
        return p
    low = (cls + ".uc").lower()
    for f in os.listdir(d):
        if f.lower() == low:
            return os.path.join(d, f)
    return None


def _parse_pkg(path):
    from ue2pkg import Package
    p = Package(path)
    p.read_names()
    p.read_imports()
    p.read_exports()
    return p


def _apply_one(up, row, ctx, tree, wd):
    import subprocess
    """Plan and repack one census target on its own copy of the text tree; returns a row dict."""
    res = {"package": row["package"], "class": row["class"], "census_mode": row["mode"],
           "plan_ok": "0", "applied": "0", "packages_touched": "0", "packages_changed": "0",
           "owner_ok": "0", "importers_ok": "0", "bytes_shipped": "0", "bytes_written": "0",
           "detail": ""}
    owner, cls = row["package"], row["class"]
    dirs, system = ctx["dirs"], ctx["system"]
    actual = dirs.get(owner)
    path = _class_text_path(tree, actual or owner, cls)
    orig = None
    try:
        if row["mode"] in MODE_ORDER and (actual is None or path is None):
            res["detail"] = "no class text file for %s/%s in the text tree" % (owner, cls)
            return res
        if path is not None:
            orig = open(path, "rb").read()
            text = orig.decode("latin-1")
            cd = up.class_declaration(text)
            if cd is None:
                res["detail"] = "no class declaration in %s" % os.path.basename(path)
                return res
            old = cd[0]
            ntx = _plan_edit_text(up, text, old, old + "X")
            with open(path, "wb") as fh:
                fh.write(ntx.encode("latin-1"))
            editpath = path
        else:
            editpath = os.path.join(wd, "stub.uc")
            with open(editpath, "w", encoding="utf-8") as fh:
                fh.write("class %sX extends Object;\n" % cls)
        spec = "%s/%s=%s" % (owner, cls, editpath)
        fc, gc, se, rc = [os.path.join(wd, x) for x in ("fc.csv", "gc.csv", "se.csv", "rc.csv")]
        proc = subprocess.run(
            [sys.executable, os.path.join(TOOLS, "uscript-package.py"), "--flag-cascade-plan", spec,
             "--flag-cascade-out", fc, "--group-cascade-out", gc, "--super-edits-out", se,
             "--rename-cascade-out", rc, "--dump", system],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if proc.returncode != 0 or not os.path.exists(rc):
            tail = (proc.stdout or "").strip().splitlines()
            res["detail"] = (tail[-1] if tail else "plan exited %d" % proc.returncode)[:300]
            return res
        res["plan_ok"] = "1"
        plan_pkgs = proc.stdout.split()
        unknown = [t for t in plan_pkgs if t.lower() not in dirs]
        if unknown:
            res["detail"] = "plan named unknown package(s) %r" % unknown
            return res
        if row["mode"] not in MODE_ORDER:
            res["detail"] = "plan admitted a refused target"
            return res
        prows = list(csv.DictReader(open(rc, newline="", encoding="utf-8")))
        imp_low = sorted({(r["package"] or "").lower() for r in prows
                          if (r["package"] or "").lower() != owner})
        touched_low = sorted({owner} | {t.lower() for t in plan_pkgs} | set(imp_low))
        names = [dirs[t] for t in touched_low]
        outdir = os.path.join(wd, "System")
        os.makedirs(outdir, exist_ok=True)
        proc2 = subprocess.run(
            [sys.executable, os.path.join(TOOLS, "uscript-package.py"), "--dump", system,
             "--emit-dir", ctx["emit"], "--only", ",".join(names), "--write", outdir,
             "--text-dir", tree, "--compile-tree", tree, "--csv", os.path.join(wd, "pe.csv"),
             "--flag-cascade", fc, "--group-cascade", gc, "--rename-cascade", rc],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if proc2.returncode != 0:
            tail = (proc2.stdout or "").strip().splitlines()
            res["detail"] = (tail[-1] if tail else "repack exited %d" % proc2.returncode)[:300]
            return res
        res["packages_touched"] = str(len(touched_low))
        new_low = cls + "x"
        changed = 0
        b_shipped = b_written = 0
        owner_ok = 1
        imp_ok = 1
        bad = []
        for t in touched_low:
            wrote = os.path.join(outdir, dirs[t] + ".u")
            shipped = os.path.join(system, dirs[t] + ".u")
            if not os.path.isfile(wrote):
                bad.append("%s not written" % dirs[t])
                continue
            bs, bw = os.path.getsize(shipped), os.path.getsize(wrote)
            b_shipped += bs
            b_written += bw
            if open(wrote, "rb").read() != open(shipped, "rb").read():
                changed += 1
            try:
                w, sh = _parse_pkg(wrote), _parse_pkg(shipped)
            except Exception as exc:  # a written package that does not parse is a refusal
                bad.append("%s does not parse: %s" % (dirs[t], exc))
                continue
            if len(w.exports) != len(sh.exports):
                bad.append("%s exports %d != %d" % (dirs[t], len(w.exports), len(sh.exports)))
            if t == owner:
                hits = [e for e in w.exports if w.class_name_of(e) == "Class"
                        and (w.name(e["name"]) or "").lower() == new_low]
                if not hits:
                    owner_ok = 0
                    bad.append("%s has no Class export named %sX" % (dirs[t], cls))
            else:
                rows = [(im["name"], im["class"]) for im in (w.imports or ())]
                if not any(w.name(cn) == "Class" and (w.name(nm) or "").lower() == new_low
                           for nm, cn in rows):
                    imp_ok = 0
                    bad.append("%s imports no Class named %sX" % (dirs[t], cls))
        res["packages_changed"] = str(changed)
        res["owner_ok"] = str(owner_ok)
        res["importers_ok"] = str(imp_ok)
        res["bytes_shipped"] = str(b_shipped)
        res["bytes_written"] = str(b_written)
        if bad:
            res["detail"] = "; ".join(bad)[:300]
            return res
        if changed == 0:
            res["detail"] = "no package changed"
            return res
        res["applied"] = "1"
        return res
    except Exception as exc:
        res["detail"] = "error: %s" % str(exc)[:240]
        return res
    finally:
        if orig is not None and path is not None:
            with open(path, "wb") as fh:
                fh.write(orig)


def apply_sweep(system, out="inventory", jobs=8, emit_dir=None, limit=None):
    """Apply every census target through the build's own plan and repack steps.

    For each row of `inventory/rename_cascade_census.csv` the sweep writes the class declaration's name
    (`Old` -> `OldX`) into a private copy of the shipped text tree, runs the build's plan step
    (`--flag-cascade-plan ... --rename-cascade-out`) and then its stage-6 writer (`--only` the owner and
    every package the plan names, `--emit-dir` the emitter's output for the shipped tree, `--write` a
    scratch System directory). Every written package is re-read and checked: it parses, it holds the same
    export count as the shipped file, the owner exports a `Class` named `OldX`, every importer carries a
    `Class` import row named `OldX`, and at least one package differs from the shipped bytes. Writable
    targets are the 473 `inplace`/`append`/`mixed` rows; the 30 `refused:no-export` rows go through the
    same plan step (which is expected to raise) and must not apply. Writes
    `inventory/rename_cascade_apply.csv`, one row per census row, in census order.
    """
    import queue
    import shutil
    import subprocess
    import threading

    up = _load_up()
    census_path = os.path.join(ROOT, "inventory", "rename_cascade_census.csv")
    rows = list(csv.DictReader(open(census_path, newline="", encoding="utf-8")))
    if limit:
        rows = rows[:limit]
    dirs = _system_dirs(system)
    tmp = tempfile.mkdtemp(prefix="rename-cascade-apply-")
    base = os.path.join(tmp, "base")
    subprocess.run([sys.executable, os.path.join(TOOLS, "pkg-script-text.py"), system, "--tree",
                    "--write", base], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    merged = os.path.join(tmp, "merged")
    shutil.copytree(base, merged)
    subprocess.run([sys.executable, os.path.join(TOOLS, "defaults-emit.py"), system, "--merge", merged],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    if emit_dir is None:
        emit_dir = os.path.join(tmp, "emit")
        os.makedirs(os.path.join(emit_dir, "res"), exist_ok=True)
        subprocess.run([sys.executable, os.path.join(TOOLS, "uscript-emit.py"), "--tree", merged,
                        "--dump", system, "-o", emit_dir,
                        "--residue-out", os.path.join(emit_dir, "res")],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    ctx = {"system": system, "dirs": dirs, "emit": emit_dir}
    trees = queue.Queue()
    for i in range(max(1, jobs)):
        t = os.path.join(tmp, "tree-%02d" % i)
        shutil.copytree(base, t)
        trees.put(t)
    results = {}
    lock = threading.Lock()
    path = os.path.join(out, "rename_cascade_apply.csv")
    os.makedirs(out, exist_ok=True)
    if os.path.exists(path):
        # resuming from a partial artifact: every row keyed (package, class) already answered is kept
        have = {(r["package"], r["class"]): r for r in csv.DictReader(open(path, newline="", encoding="utf-8"))}
        for idx, row in enumerate(rows):
            got = have.get((row["package"], row["class"]))
            if got is not None:
                results[idx] = {k: got.get(k, "") for k in APPLY_COLUMNS}
        if results:
            print("resuming from %s: %d of %d rows already answered" % (path, len(results), len(rows)), flush=True)
    done = [len(results)]

    def flush():
        with lock:
            out_rows = [results[i] for i in sorted(results)]
        part = path + ".part"
        with open(part, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=APPLY_COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in out_rows:
                w.writerow(r)
        os.replace(part, path)

    def job(arg):
        idx, row = arg
        tree = trees.get()
        wd = tempfile.mkdtemp(prefix="t%03d-" % idx, dir=tmp)
        try:
            res = _apply_one(up, row, ctx, tree, wd)
        finally:
            trees.put(tree)
            shutil.rmtree(wd, ignore_errors=True)
        with lock:
            results[idx] = res
            done[0] += 1
            n = done[0]
            if n % 10 == 0 or n == len(rows):
                print("applied %d/%d: %s/%s %s" % (n, len(rows), row["package"], row["class"],
                                                   res["applied"]), flush=True)
        if n % 10 == 0 or n == len(rows):
            flush()
        return res

    from concurrent.futures import ThreadPoolExecutor
    pending = [(i, r) for i, r in enumerate(rows) if i not in results]
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        list(ex.map(job, pending))
    flush()
    shutil.rmtree(tmp, ignore_errors=True)
    got = list(results.values())
    n_app = sum(1 for r in got if r["applied"] == "1")
    n_plan = sum(1 for r in got if r["plan_ok"] == "1")
    print("wrote %s: %d targets, %d plan_ok, %d applied" % (path, len(got), n_plan, n_app))
    for r in got:
        if r["applied"] != "1" and r["census_mode"] in MODE_ORDER:
            print("  NOT APPLIED %s/%s: %s" % (r["package"], r["class"], r["detail"][:120]))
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


def _apply_check(census_path):
    """Problems tying `inventory/rename_cascade_apply.csv` to the census row for row (dump-free)."""
    import checkcsv
    path = os.path.join(ROOT, "inventory", "rename_cascade_apply.csv")
    problems = checkcsv.shape(path, APPLY_COLUMNS, rows_min=500, key="applied")
    if problems:
        return problems
    have = list(csv.DictReader(open(census_path, newline="", encoding="utf-8")))
    ap = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    by = {(r["package"], r["class"]): r for r in have}
    out = []
    if len(ap) != len(have):
        out.append("apply has %d rows, census %d" % (len(ap), len(have)))
    seen = set()
    for a in ap:
        key = (a["package"], a["class"])
        seen.add(key)
        c = by.get(key)
        if c is None:
            out.append("apply row %s/%s is not a census row" % key)
            continue
        if a["census_mode"] != c["mode"]:
            out.append("%s/%s: census_mode %s != census %s" % (key[0], key[1], a["census_mode"], c["mode"]))
        if a["applied"] not in ("0", "1") or a["plan_ok"] not in ("0", "1"):
            out.append("%s/%s: applied/plan_ok outside 0/1" % key)
        if a["applied"] == "1" and (a["plan_ok"] != "1" or a["owner_ok"] != "1"
                                    or a["importers_ok"] != "1"):
            out.append("%s/%s: applied=1 with plan_ok/owner_ok/importers_ok %s/%s/%s"
                       % (key[0], key[1], a["plan_ok"], a["owner_ok"], a["importers_ok"]))
        if a["applied"] == "0" and not (a["detail"] or "").strip():
            out.append("%s/%s: applied=0 without a detail" % key)
        if c["mode"] not in MODE_ORDER and a["applied"] != "0":
            out.append("%s/%s: a refused census row applied=1" % key)
    if seen != set(by):
        out.append("%d census rows have no apply row" % len(set(by) - seen))
    return out[:5]


def check(system=None):
    import checkcsv
    path = os.path.join(ROOT, "inventory", "rename_cascade_census.csv")
    problems = checkcsv.shape(path, COLUMNS, rows_min=400, key="mode") + _self_check()
    problems += _plan_check(path)
    problems += _apply_check(path)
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
    ap = list(csv.DictReader(open(os.path.join(ROOT, "inventory", "rename_cascade_apply.csv"),
                                  newline="", encoding="utf-8")))
    aapp = sum(1 for r in ap if r.get("applied") == "1")
    apl = sum(1 for r in ap if r.get("plan_ok") == "1")
    return checkcsv.report("rename-cascade-census", [],
                           "%d targets: %d writable (%d inplace, %d append, %d mixed), %d refused "
                           "(%d owner Class import row, %d no declaration); "
                           "%d with a width-crossing old name entry (%d also shared by another owner site); "
                           "%d owner_shared; plan sweep admits %d of %d and agrees %d; "
                           "apply sweep plans %d of %d and applies %d; "
                           "cells (width_cross/owner_shared/mode): %s"
                           % (len(have), writable, inplace, append, mixed, len(have) - writable,
                              oimp, onone, wcross, wshared, oshared, padm, pagree, len(pl),
                              apl, len(ap), aapp, cell_txt))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system", nargs="?", help="the dump's System directory (18 .u packages)")
    ap.add_argument("-o", "--out", default="inventory", help="output directory")
    ap.add_argument("--check", nargs="?", const="", default=None,
                    help="shape-check the committed artifact (no dump); with a SYSTEM path, also recompute")
    ap.add_argument("--plan-sweep", action="store_true",
                    help="run the build's planner over every target and write rename_cascade_plan.csv (dump)")
    ap.add_argument("--apply-sweep", action="store_true",
                    help="run plan and repack for every target and write rename_cascade_apply.csv (dump)")
    ap.add_argument("--emit-dir", help="with --apply-sweep: reuse an emitter output instead of running it")
    ap.add_argument("--jobs", type=int, default=8, help="with --apply-sweep: parallel targets")
    ap.add_argument("--limit", type=int, help="with --apply-sweep: only the first N census rows (a probe)")
    args = ap.parse_args()
    if args.check is not None:
        return check(args.check or None)
    if not args.system:
        ap.print_usage()
        print("FAIL rename-cascade-census: needs the System directory (or --check)")
        return 2
    if args.apply_sweep:
        return apply_sweep(args.system, args.out, jobs=args.jobs, emit_dir=args.emit_dir,
                           limit=args.limit)
    rows = compute(args.system)
    if args.plan_sweep:
        return plan_sweep(args.system, rows, args.out)
    path = write_csv(rows, args.out)
    modes = collections.Counter(r["mode"].split(":")[0] for r in rows)
    print("wrote %s: %d targets, %s" % (path, len(rows), ", ".join("%s %d" % kv for kv in sorted(modes.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
