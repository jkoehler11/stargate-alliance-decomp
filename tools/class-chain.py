#!/usr/bin/env python3
"""The `Super` a declaration writes, as a rule the corpus can score: the class chain crosses packages.

A `Function` payload's `Super` field is the function it overrides. When the base is in this package the value is an
**export** index; when it is in another package it is an **import** index whose entry's `Outer` is the class import
that declares the base (`SGPageBase.InitComponent` is -86, `Function.InitComponent` whose outer is the `GUIPage`
import). So the value follows the class's ancestry, and that ancestry leaves the file at the first imported parent:
`SGPageBase extends GUIPage`, and `GUIPage extends GUIPanel` -- a link that lives in `GUI.u`, not in
`StargateMenus.u`. A writer that walks only the package's own export table stops at the first hop, which is what
refused `SGPageBase.ChangeHint` (`docs/COMPILE.md`).

This tool writes the rule and its score:

* `inventory/super_rule.csv` -- one row per declaration whose `Super` is not 0: the shipped value, the value the
  walk gives, whether they agree, and the two class names that make a disagreement legible (the base the shipped
  value names, and the class this declaration's own class extends).
* `inventory/class_chain.csv` -- one row per `Class`/`State` export: its parent (an export here, an import from
  another package, or none) and the **depth** of its ancestry, the number of packages the walk visits.

`resolve_super()` is the writer's half: `tools/uscript-package.py --add` uses it for the `Super` field, so the two
measure one rule. `Chain` is the reader both halves use.

    python3 tools/class-chain.py --dump "$SG1_DUMP/System" -o inventory
    python3 tools/class-chain.py --report inventory/super_rule.csv inventory/class_chain.csv
    python3 tools/class-chain.py --check            # no dump, no writes: `make ci`
"""

import argparse
import csv
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                        # noqa: E402

RULE_COLUMNS = ["package", "class", "owner_kind", "function", "shipped", "rule", "kind", "match", "base_class",
                "parent_class"]
CHAIN_COLUMNS = ["package", "class", "super_kind", "super_name", "super_package", "depth"]
MAX_HOPS = 16


def load(path):
    p = Package(path)
    p.read_names()
    p.read_imports()
    p.read_exports()
    return p


def package_of_import(pkg, imp):
    """The package a **class** import names: its `Outer` is the package import, whose `ObjectName` is the package.

    `GUIPage`'s is -25, whose outer -1 is `GUI class Package`. A class import with a positive outer, or an outer
    whose class is not `Package`, answers `""` rather than a guess.
    """
    outer = imp["outer"]
    if outer < 0 and -outer <= len(pkg.imports):
        o = pkg.imports[-outer - 1]
        if pkg.name(o["class"]) == "Package":
            return pkg.name(o["name"])
    return ""


def super_row(p, e):
    """`(kind, name, package)` for one class record's parent: an export here, an import elsewhere, or none."""
    sup = e.get("super") or 0
    if sup == 0:
        return "none", "", ""
    if sup > 0:
        return "export", p.name(p.exports[sup - 1]["name"]), p.package_name
    if -sup <= len(p.imports):
        imp = p.imports[-sup - 1]
        return "import", p.name(imp["name"]), package_of_import(p, imp)
    return "none", "", ""


def class_record(p, name):
    """The `Class`/`State` export named `name`, or None."""
    return next((e for e in p.exports
                 if p.class_name_of(e) in ("Class", "State") and p.name(e["name"]).lower() == name.lower()), None)


def class_import(pkg, name):
    """The (negative) class import of `pkg` named `name`, or None."""
    return next((-i - 1 for i, imp in enumerate(pkg.imports)
                 if pkg.name(imp["class"]) in ("Class", "State") and pkg.name(imp["name"]).lower() == name.lower()),
                None)


class Chain:
    """Lazy reader of the corpus's packages, keyed by package name; the writer's and the census's one walk."""

    def __init__(self, system_dir):
        self.dir = system_dir
        self._pkgs = {}
        # An import spells a package as the cook wrote it (`Gameplay`), and the file is `GamePlay.u`: a lookup by
        # name is case-sensitive on this filesystem, so the directory is indexed once, lowercased.
        self._paths = {n[:-2].lower(): os.path.join(system_dir, n)
                       for n in os.listdir(system_dir) if n.lower().endswith(".u")}

    def pkg(self, name):
        key = name.lower()
        if key in self._pkgs:
            return self._pkgs[key]
        base = key[:-2] if key.endswith(".u") else key
        path = self._paths.get(base)
        self._pkgs[key] = load(path) if path else None
        return self._pkgs[key]

    def parent(self, package, cls):
        """`(name, package)` of `cls`'s parent in `package`, or None when the chain ends there or the file is absent."""
        p = self.pkg(package)
        if p is None:
            return None
        e = class_record(p, cls)
        if e is None:
            return None
        kind, name, pkg_name = super_row(p, e)
        if kind == "none" or not name:
            return None
        return name, (pkg_name if kind == "import" else package)

    def depth(self, package, cls):
        """The number of packages `cls`'s ancestry visits, itself included: 1 is a chain inside one file."""
        seen_pkgs = {package.lower()}
        seen = set()
        cur = (package, cls)
        for _hop in range(MAX_HOPS):
            nxt = self.parent(*cur)
            if nxt is None:
                break
            seen_pkgs.add(nxt[1].lower() or "?")
            if nxt in seen:
                break
            seen.add(nxt)
            cur = nxt
        return len(seen_pkgs)


def ancestry(pkg, owner, chain):
    """Yield `((kind, arg), class name, package)` for `owner`'s ancestry, nearest first, inside and across files.

    `kind` is `export` (arg is the export index in **this** package) or `import` (arg is the negative class import
    index here). A level whose class this package does not import is walked **through** without being yielded: `Volume`
    is an `Engine` class that `GamePlay` never imports, yet `Actor` is two levels above it and *is* imported, so
    stopping at the un-imported class would leave `PressureVolume.Tick` unanswerable -- 18 of the 3,633 class-level
    overrides read that way before the step existed.

    A declaration inside a **state** is reached through the state's own chain first (a state's `Super` is the class
    it sits in, or the state before it), and a first-state record whose `Super` is 0 steps into its `Outer` class:
    without that step every state-nested override in the corpus reads as "no ancestor declares it".
    """
    seen = set()
    cur = owner
    here = pkg.package_name
    for _hop in range(MAX_HOPS):
        sup = cur.get("super") or 0
        if sup == 0:
            outer = cur.get("outer") or 0
            if here.lower() == pkg.package_name.lower() and outer > 0 and pkg.class_name_of(cur) == "State" \
                    and outer <= len(pkg.exports):
                cur = pkg.exports[outer - 1]
                continue
            return
        mine = here.lower() == pkg.package_name.lower()
        tab = pkg if mine else chain.pkg(here) if chain is not None else None
        if tab is None:
            return
        if sup > 0:
            if sup > len(tab.exports):
                return
            name = tab.name(tab.exports[sup - 1]["name"])
            pkg_name = here
        else:
            if -sup > len(tab.imports):
                return
            cimp = tab.imports[-sup - 1]
            name = tab.name(cimp["name"])
            pkg_name = package_of_import(tab, cimp)
        key = (pkg_name.lower(), name.lower())
        if not pkg_name or key in seen:
            return
        seen.add(key)
        if mine:
            yield ("export" if sup > 0 else "import", sup), name, pkg_name
        elif pkg_name.lower() == pkg.package_name.lower():
            e = class_record(pkg, name)
            if e is None:
                return
            yield ("export", e["index"] + 1), name, pkg_name
        else:
            lvl = class_import(pkg, name)
            if lvl is not None:
                yield ("import", lvl), name, pkg_name
        nxt = chain.pkg(pkg_name) if chain is not None else None
        rec = class_record(nxt, name) if nxt is not None else None
        if rec is None:
            return
        cur, here = rec, pkg_name
    return


def declare_of(pkg, desc, want):
    """The value a class declares `want` with: an export index, an import index, or None."""
    kind, arg = desc
    if kind == "export":
        return next((e["index"] + 1 for e in pkg.exports
                     if e["outer"] == arg and pkg.class_name_of(e) == "Function"
                     and pkg.name(e["name"]).lower() == want), None)
    return next((-(i + 1) for i, imp in enumerate(pkg.imports)
                 if imp["outer"] == arg and pkg.name(imp["class"]) == "Function"
                 and pkg.name(imp["name"]).lower() == want), None)


def resolve_super(pkg, owner, fname, chain):
    """`(value, kind)`: the `Super` a declaration of `fname` in `owner` writes, and what the value names.

    The first ancestor that declares the name answers, whether it is an export here or an import from another
    package, so a declaration overriding its parent and one overriding a grandparent in another file are one walk.
    `(0, "none")` when no ancestor names it -- the caller's refusal, because writing 0 over an override would be a
    lie about the declaration.
    """
    want = fname.lower()
    for desc, _name, _pkg_name in ancestry(pkg, owner, chain):
        hit = declare_of(pkg, desc, want)
        if hit is not None:
            return hit, desc[0]
    return 0, "none"


def census(system_dir):
    """`(rule_rows, chain_rows)` over every `.u` in `system_dir`."""
    ch = Chain(system_dir)
    rule_rows, chain_rows = [], []
    for name in sorted(os.listdir(system_dir)):
        if not name.lower().endswith(".u"):
            continue
        p = load(os.path.join(system_dir, name))
        for e in p.exports:
            if p.class_name_of(e) not in ("Class", "State"):
                continue
            kind, sname, spkg = super_row(p, e)
            cls = p.name(e["name"])
            chain_rows.append({"package": name, "class": cls, "super_kind": kind, "super_name": sname,
                               "super_package": spkg, "depth": ch.depth(name, cls) if sname else 0})
        for e in p.exports:
            if p.class_name_of(e) != "Function":
                continue
            shipped = e.get("super") or 0
            if shipped == 0:
                continue
            owner = p.exports[e["outer"] - 1] if 0 < e["outer"] <= len(p.exports) else None
            if owner is None:
                continue
            value, kind = resolve_super(p, owner, p.name(e["name"]), ch)
            base_cls = ""
            if shipped < 0 and -shipped <= len(p.imports):
                b = p.imports[-shipped - 1]
                outer = b["outer"]
                base_cls = p.name(p.imports[-outer - 1]["name"]) if 0 > outer >= -len(p.imports) else ""
            psup = owner.get("super") or 0
            parent_cls = p.name(p.imports[-psup - 1]["name"]) if 0 > psup >= -len(p.imports) else ""
            rule_rows.append({"package": name, "class": p.name(owner["name"]),
                              "owner_kind": p.class_name_of(owner),
                              "function": p.name(e["name"]), "shipped": shipped, "rule": value, "kind": kind,
                              "match": "yes" if value == shipped else "no",
                              "base_class": base_cls, "parent_class": parent_cls})
    return rule_rows, chain_rows


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, columns, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)


def report(rule_path, chain_path):
    """The rule's score and the ancestry census, from the artifacts alone -- what the page quotes."""
    with open(rule_path, newline="", encoding="utf-8") as fh:
        rule = list(csv.DictReader(fh))
    with open(chain_path, newline="", encoding="utf-8") as fh:
        chain = list(csv.DictReader(fh))
    cls = [r for r in rule if r["owner_kind"] == "Class"]
    st = [r for r in rule if r["owner_kind"] != "Class"]
    ok = [r for r in cls if r["match"] == "yes"]
    bad = [r for r in cls if r["match"] != "yes"]
    kinds, depths = {}, {}
    for r in rule:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    for r in chain:
        depths[r["depth"]] = depths.get(r["depth"], 0) + 1
    print("classes    %d; ancestry %s" % (len(chain), ", ".join("depth %s: %d" % kv for kv in sorted(depths.items()))))
    print("class decls %d write a Super; the walk reproduces %d (%.1f%%), %d differ"
          % (len(cls), len(ok), 100.0 * len(ok) / max(1, len(cls)), len(bad)))
    print("state decls %d write a Super (a state's own chain, not scored by this rule)" % len(st))
    for r in bad[:12]:
        print("   %-20s %-20s %-24s shipped %-7s rule %-6s base %-14s parent %s"
              % (r["package"], r["class"], r["function"], r["shipped"], r["rule"],
                 r["base_class"] or "-", r["parent_class"] or "-"))
    return 0


def _fixture(with_panel=True):
    """A synthetic corpus with the three shapes: a two-level base, an immediate-parent base, an in-package base.

    The imports are named and then numbered, so dropping `GUIPanel` (the case where this file cannot name the
    base's class at all) rebuilds the table instead of leaving every later `Outer` pointing at a shifted index.
    """
    names = ["Package", "Class", "State", "Function", "GUI", "UWindow", "GUIPage", "GUIPanel", "GUIComponent",
             "SuperBase", "SGPageBase", "ChangeHint", "Frobnicate", "FarBase", "DoThing", "Local"]
    ix = {n: i for i, n in enumerate(names)}
    spec = [("GUI", "Package", None), ("UWindow", "Package", None),
            ("GUIPage", "Class", "GUI"), ("GUIComponent", "Class", "GUI"),
            ("ChangeHint", "Function", "GUIComponent"), ("Frobnicate", "Function", "GUIPage"),
            ("FarBase", "Class", "UWindow"), ("DoThing", "Function", "FarBase")]
    if with_panel:
        spec.insert(3, ("GUIPanel", "Class", "GUI"))
        spec.insert(5, ("ChangeHint", "Function", "GUIPanel"))
    idx, imports = {}, []
    for i, (n, k, outer) in enumerate(spec):
        imports.append({"name": ix[n], "class": ix[k], "outer": idx[outer] if outer else 0})
        idx[n if n not in idx else n + "#2"] = -(i + 1)
        idx.setdefault(n, -(i + 1))
    exports = [
        {"index": 0, "name": ix["SuperBase"], "class": ix["Class"], "super": 0, "outer": 0},
        {"index": 1, "name": ix["SGPageBase"], "class": ix["Class"], "super": idx["GUIPage"], "outer": 0},
        {"index": 2, "name": ix["Local"], "class": ix["Class"], "super": 1, "outer": 0},
        {"index": 3, "name": ix["ChangeHint"], "class": ix["Function"], "super": 0, "outer": 1},
        {"index": 4, "name": ix["Frobnicate"], "class": ix["Function"], "super": 0, "outer": 1},
    ]

    class _Pkg:
        package_name = "StargateMenus"

        def __init__(self):
            self.imports = imports
            self.exports = exports

        def name(self, i):
            return names[i]

        def class_name_of(self, e):
            return names[e["class"]]

    gui_names = ["Package", "Class", "State", "Function", "GUI", "GUIPage", "GUIPanel", "GUIComponent"]
    gui_ix = {n: i for i, n in enumerate(gui_names)}
    gui_exports = [
        {"index": 0, "name": gui_ix["GUIComponent"], "class": gui_ix["Class"], "super": 0, "outer": 0},
        {"index": 1, "name": gui_ix["GUIPanel"], "class": gui_ix["Class"], "super": 1, "outer": 0},
        {"index": 2, "name": gui_ix["GUIPage"], "class": gui_ix["Class"], "super": 2, "outer": 0},
    ]

    class _Gui:
        package_name = "GUI"

        def __init__(self):
            self.imports = []
            self.exports = gui_exports

        def name(self, i):
            return gui_names[i]

        def class_name_of(self, e):
            return gui_names[e["class"]]

    class _Chain:
        def pkg(self, package):
            return _Gui() if package.lower() == "gui" else None

    return _Pkg(), _Chain(), names, idx


def check(_args):
    """The walk on a synthetic corpus: each base shape resolves, and a base this file cannot name refuses."""
    pkg, chain, names, idx = _fixture()
    owner = pkg.exports[1]                                     # SGPageBase
    cases = [
        ("ChangeHint", (idx["ChangeHint"], "import"), "a base two levels up in another package"),
        ("Frobnicate", (idx["Frobnicate"], "import"), "an immediate parent's member in another package"),
        ("Gone", (0, "none"), "a name no ancestor declares"),
    ]
    for fname, want, what in cases:
        got = resolve_super(pkg, owner, fname, chain)
        if got != want:
            print("FAIL class-chain: %s resolved to %r, want %r" % (what, got, want))
            return 1
    got = resolve_super(pkg, pkg.exports[2], "ChangeHint", chain)      # Local -> SuperBase (in this package)
    if got != (4, "export"):
        print("FAIL class-chain: an in-package base resolved to %r, want (4, export)" % (got,))
        return 1
    # Without the class import for the grandparent there is no index here to name it by. The walk keeps going up
    # the ancestor's own chain and answers the next ancestor this file *can* name -- measured behaviour: on the
    # corpus, nearest-importable-ancestor reproduces all 3,633 shipped class-level `Super` values. It must not
    # answer 0 while an ancestor's member is importable, and it must not name a class the ancestry never reaches.
    pkg2, chain2, names2, _ = _fixture(with_panel=False)

    def imp(p, label, outer=None):
        for i, e in enumerate(p.imports):
            if names2[e["name"]] != label:
                continue
            if outer is None:
                return -(i + 1)
            o = e["outer"]
            if o < 0 and names2[p.imports[-o - 1]["name"]] == outer:
                return -(i + 1)
        return None

    got = resolve_super(pkg2, pkg2.exports[1], "ChangeHint", chain2)
    if got != (imp(pkg2, "ChangeHint", "GUIComponent"), "import"):
        print("FAIL class-chain: without the GUIPanel import the walk answered %r, want the GUIComponent member %r"
              % (got, imp(pkg2, "ChangeHint", "GUIComponent")))
        return 1
    print("ok   class-chain: two-level, immediate and in-package bases resolve; an unnameable one falls to the next"
          " ancestor this file imports")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the dump's System directory")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--report", nargs=2, metavar=("RULE", "CHAIN"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.report:
        return report(*args.report)
    if not args.dump:
        print("FAIL class-chain: --dump is required (the packages are the corpus)")
        return 2
    rule_rows, chain_rows = census(args.dump)
    os.makedirs(args.out, exist_ok=True)
    rpath = os.path.join(args.out, "super_rule.csv")
    cpath = os.path.join(args.out, "class_chain.csv")
    write_csv(rpath, RULE_COLUMNS, rule_rows)
    write_csv(cpath, CHAIN_COLUMNS, chain_rows)
    print("wrote %s (%d rows), %s (%d rows)" % (rpath, len(rule_rows), cpath, len(chain_rows)))
    return report(rpath, cpath)


if __name__ == "__main__":
    sys.exit(main())
