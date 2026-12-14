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
  value names, and the class this declaration's own class extends). Class-level declarations score 3,633 of 3,633;
  declarations nested in a state walk the state chain first and score 1,999 of 1,999 (100%), with two text rules:
  a same-class declaration later in the class text is not visible, and a state `ignores` entry is skipped.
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
import re
import struct
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package, read_compact                        # noqa: E402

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

def state_package_of_import(pkg, imp):
    """The package a State/Class import names: walk its `Outer` through the class import to the package import.

    A `State` import's Outer is a class import, whose own Outer is the package (`State.Dying` -> `Class.Pawn` ->
    `Engine class Package`), so the one-hop reader `package_of_import` cannot name it.
    """
    cur = imp
    for _ in range(6):
        outer = cur["outer"]
        if outer >= 0 or -outer > len(pkg.imports):
            return ""
        o = pkg.imports[-outer - 1]
        if pkg.name(o["class"]) == "Package":
            return pkg.name(o["name"])
        cur = o
    return ""


def import_outer_name(pkg, imp):
    """The class or state a State/Class import sits in, by name."""
    outer = imp["outer"]
    if 0 > outer >= -len(pkg.imports):
        o = pkg.imports[-outer - 1]
        if pkg.name(o["class"]) in ("Class", "State"):
            return pkg.name(o["name"])
    return ""


def class_named(p, name):
    """The `Class` export named `name`, or None."""
    return next((e for e in p.exports if p.class_name_of(e) == "Class"
                 and p.name(e["name"]).lower() == name.lower()), None)


def state_named(p, name, cls_name):
    """The `State` export `name` sitting in class `cls_name`, disambiguated by its Outer -- names repeat."""
    cls = class_named(p, cls_name)
    if cls is None:
        return None
    return next((e for e in p.exports if p.class_name_of(e) == "State"
                 and p.name(e["name"]).lower() == name.lower() and e["outer"] == cls["index"] + 1), None)


def import_state(pkg, name, cls_name):
    """The (negative) import of the `State` `name` sitting in class import `cls_name`, or None."""
    for i, imp in enumerate(pkg.imports):
        if pkg.name(imp["class"]) != "State":
            continue
        if pkg.name(imp["name"]).lower() != name.lower():
            continue
        if import_outer_name(pkg, imp).lower() == cls_name.lower():
            return -(i + 1)
    return None


def class_chain_levels(owner_pkg, cur_pkg, cur, chain, include_self):
    """`((kind, arg), name, package)` for a class and its ancestors -- descriptors in `owner_pkg`'s tables."""
    first = True
    for _hop in range(MAX_HOPS):
        if cur is None:
            return
        here = cur_pkg.package_name
        same = here.lower() == owner_pkg.package_name.lower()
        cname = cur_pkg.name(cur["name"])
        if include_self and first:
            if same:
                yield ("export", cur["index"] + 1), cname, here
            else:
                lvl = class_import(owner_pkg, cname)
                if lvl is not None:
                    yield ("import", lvl), cname, here
        first = False
        sup = cur.get("super") or 0
        if sup == 0:
            return
        if sup > 0:
            if sup > len(cur_pkg.exports):
                return
            nxt = cur_pkg.exports[sup - 1]
            nname = cur_pkg.name(nxt["name"])
            if same:
                yield ("export", sup), nname, here
            else:
                lvl = class_import(owner_pkg, nname)
                if lvl is not None:
                    yield ("import", lvl), nname, here
            cur = nxt
        else:
            if -sup > len(cur_pkg.imports):
                return
            imp = cur_pkg.imports[-sup - 1]
            name = cur_pkg.name(imp["name"])
            pname = state_package_of_import(cur_pkg, imp)
            if same:
                yield ("import", sup), name, pname
            else:
                lvl = class_import(owner_pkg, name)
                if lvl is not None:
                    yield ("import", lvl), name, pname
            if not pname:
                return
            np = chain.pkg(pname)
            if np is None:
                return
            cur = class_named(np, name)
            if cur is None:
                return
            cur_pkg = np


def state_ancestry(owner_pkg, owner, chain):
    """`((kind, arg), name, package)` for a declaration nested in a state, nearest first.

    A state function's `Super` walks the **state chain** first (a state's `Super` names the state it extends --
    an export here or an import whose Outer is a class import), resolving a repeated state name by its owning
    class; when the chain ends, the class the state sits in and its ancestors follow *including that class*,
    because a state function may override a class-level declaration of the same class. Every descriptor is in
    `owner_pkg`'s own tables: an export index here, an import index whose `Outer` is the same level.
    """
    cur, cur_pkg = owner, owner_pkg
    for _hop in range(MAX_HOPS):
        if cur_pkg.class_name_of(cur) != "State":
            break
        sup = cur.get("super") or 0
        same = cur_pkg.package_name.lower() == owner_pkg.package_name.lower()
        if sup == 0:
            break
        if sup > 0:
            if sup > len(cur_pkg.exports):
                break
            nxt = cur_pkg.exports[sup - 1]
            if cur_pkg.class_name_of(nxt) != "State":
                break
            nname = cur_pkg.name(nxt["name"])
            if same:
                yield ("export", sup), nname, cur_pkg.package_name
            else:
                cls = cur_pkg.exports[nxt["outer"] - 1] if 0 < nxt["outer"] <= len(cur_pkg.exports) else None
                cname = cur_pkg.name(cls["name"]) if cls else ""
                lvl = import_state(owner_pkg, nname, cname)
                if lvl is not None:
                    yield ("import", lvl), nname, cur_pkg.package_name
            cur = nxt
        else:
            if -sup > len(cur_pkg.imports):
                break
            imp = cur_pkg.imports[-sup - 1]
            if cur_pkg.name(imp["class"]) != "State":
                break
            name = cur_pkg.name(imp["name"])
            cname = import_outer_name(cur_pkg, imp)
            pname = state_package_of_import(cur_pkg, imp)
            if same:
                yield ("import", sup), name, pname
            else:
                lvl = import_state(owner_pkg, name, cname)
                if lvl is not None:
                    yield ("import", lvl), name, pname
            if not pname:
                break
            np = chain.pkg(pname)
            if np is None:
                break
            cur = state_named(np, name, cname) if cname else None
            cur_pkg = np
    outer = owner["outer"]
    if outer <= 0 or outer > len(owner_pkg.exports):
        return
    for d in class_chain_levels(owner_pkg, owner_pkg, owner_pkg.exports[outer - 1], chain, True):
        yield d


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

    A declaration nested in a **state** has its own chain (`state_ancestry`): the state's `Super` is the state it
    extends or the class it sits in, and the class the state sits in is a declaration level itself. A class-level
    declaration keeps the walk below.
    """
    if pkg.class_name_of(owner) == "State":
        for d in state_ancestry(pkg, owner, chain):
            yield d
        return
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


_STATE_START = re.compile(r"(?mi)^[ \t]*(?:auto[ \t]+|simulated[ \t]+)*state[ \t]+(\w+)")
_IGNORES = re.compile(r"\bignores\b([^;]*);", re.S)
_IGNORES_CACHE = {}


def textpos_of(pkg, export):
    """The declaration's character position in its class text: the third word of the 16-byte run at `name_end`.

    `L1`/`U13`: a `Function` payload is six compact values ending on its own name, then `(0, Line, TextPos,
    ScriptStorageSize)`. The position is the body's first compiled statement (or the character after the name for
    an `ignores` entry), so two declarations of one class text order by it.
    """
    key = id(pkg)
    if key not in _POS_CACHE:
        _POS_CACHE[key] = (pkg, {})
    store = _POS_CACHE[key][1]
    idx = export["index"] + 1
    if idx in store:
        return store[idx]
    pay = pkg.data[export["offset"]:export["offset"] + export["size"]]
    off, last = 0, None
    try:
        for _ in range(6):
            last, off = read_compact(pay, off)
    except (IndexError, struct.error):
        store[idx] = None
        return None
    if last != export["name"] or off + 16 > len(pay):
        store[idx] = None
        return None
    pos = struct.unpack_from("<4I", pay, off)[2]
    store[idx] = pos
    return pos


_POS_CACHE = {}


def ignores_by_state(text):
    """`{state name lowercased: set(names lowercased)}` for the `ignores A, B;` clauses a class text carries."""
    out = {}
    for m in _STATE_START.finditer(text):
        brace = text.find("{", m.end())
        if brace < 0:
            continue
        depth, j = 0, brace
        while j < len(text):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        names = out.setdefault(m.group(1).lower(), set())
        for im in _IGNORES.finditer(text[brace:j + 1]):
            for tok in im.group(1).replace("\n", ",").split(","):
                tok = tok.strip().split()[0] if tok.strip() else ""
                if tok.isidentifier():
                    names.add(tok.lower())
    return out


def state_ignores(pkg, class_export, state_name):
    """The names a state's `ignores` clause clears, read from its class's own `ScriptText` (cached per package)."""
    key = id(pkg)
    if key not in _IGNORES_CACHE:
        table = {}
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            try:
                text = pkg.script_text(e)
            except (ValueError, AttributeError):
                text = None
            if text:
                table[e["index"]] = ignores_by_state(text)
        _IGNORES_CACHE[key] = (pkg, table)
    table = _IGNORES_CACHE[key][1].get(class_export["index"], {})
    return table.get(state_name.lower(), set())


def resolve_super(pkg, owner, fname, chain, textpos=None):
    """`(value, kind)`: the `Super` a declaration of `fname` in `owner` writes, and what the value names.

    The first ancestor that declares the name answers, whether it is an export here or an import from another
    package, so a declaration overriding its parent and one overriding a grandparent in another file are one walk.
    `(0, "none")` when no ancestor names it -- the caller's refusal, because writing 0 over an override would be a
    lie about the declaration.

    **A state declaration is resolved as the compiler saw the class text, two rules (measured 2026-12-14,
    1,999 of 1,999 state-nested `Super` values):**

    * a same-class declaration that sits **after** this one in the class text is not visible -- the compiler
      answers with the declarations it has parsed so far (`Pawn`'s state `Dying` declares `event AnimEnd` above the
      class's `simulated event AnimEnd`, so the state function's `Super` is `Actor.AnimEnd`);
    * a state **`ignores`** entry is skipped -- the export the compiler writes for it is a no-op stub, not an
      implementation (`Bird.Dying` ignores `BreathTimer` and its stub's `Super` is `Pawn.BreathTimer`, past the
      parent state's own stub).
    """
    want = fname.lower()
    own_class = None
    if pkg.class_name_of(owner) == "State":
        o_outer = owner.get("outer") or 0
        if 0 < o_outer <= len(pkg.exports) and pkg.class_name_of(pkg.exports[o_outer - 1]) == "Class":
            own_class = pkg.exports[o_outer - 1]
    for desc, _name, _pkg_name in ancestry(pkg, owner, chain):
        hit = declare_of(pkg, desc, want)
        if hit is None:
            continue
        if own_class is not None and hit > 0 and hit <= len(pkg.exports):
            he = pkg.exports[hit - 1]
            h_outer = he.get("outer") or 0
            ho = pkg.exports[h_outer - 1] if 0 < h_outer <= len(pkg.exports) else None
            if ho is not None:
                if pkg.class_name_of(ho) == "State":
                    hcls_outer = ho.get("outer") or 0
                    hcls = pkg.exports[hcls_outer - 1] if 0 < hcls_outer <= len(pkg.exports) else None
                    if hcls is not None and hcls["index"] == own_class["index"] and textpos is not None:
                        hp = textpos_of(pkg, he)
                        if hp is not None and hp > textpos:
                            continue
                    if hcls is not None and want in state_ignores(pkg, hcls, pkg.name(ho["name"])):
                        continue
                elif pkg.class_name_of(ho) == "Class":
                    if ho["index"] == own_class["index"] and textpos is not None:
                        hp = textpos_of(pkg, he)
                        if hp is not None and hp > textpos:
                            continue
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
            value, kind = resolve_super(p, owner, p.name(e["name"]), ch, textpos=textpos_of(p, e))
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
    st_ok = [r for r in st if r["match"] == "yes"]
    st_bad = [r for r in st if r["match"] != "yes"]
    print("state decls %d write a Super; the walk reproduces %d (%.1f%%), %d differ"
          % (len(st), len(st_ok), 100.0 * len(st_ok) / max(1, len(st)), len(st_bad)))
    for r in bad[:12]:
        print("   %-20s %-20s %-24s shipped %-7s rule %-6s base %-14s parent %s"
              % (r["package"], r["class"], r["function"], r["shipped"], r["rule"],
                 r["base_class"] or "-", r["parent_class"] or "-"))
    for r in st_bad[:12]:
        print("   state %-16s %-20s %-20s shipped %-7s rule %-6s kind %s"
              % (r["package"], r["class"], r["function"], r["shipped"], r["rule"], r["kind"]))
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


def _state_fixture():
    """A synthetic state chain: state->state, state->own class, and a state imported from another package."""
    names = ["Package", "Class", "State", "Function", "Core", "RemoteBase", "SRemote", "RemoteFoo",
             "Base", "Child", "S1", "S2", "S3", "S4", "Foo", "Bar"]
    ix = {n: i for i, n in enumerate(names)}
    imports = [
        {"name": ix["Core"], "class": ix["Package"], "outer": 0},
        {"name": ix["RemoteBase"], "class": ix["Class"], "outer": -1},
        {"name": ix["SRemote"], "class": ix["State"], "outer": -2},
        {"name": ix["RemoteFoo"], "class": ix["Function"], "outer": -3},
    ]
    exports = [
        {"index": 0, "name": ix["Base"], "class": ix["Class"], "super": 0, "outer": 0},
        {"index": 1, "name": ix["Child"], "class": ix["Class"], "super": 1, "outer": 0},
        {"index": 2, "name": ix["S1"], "class": ix["State"], "super": 0, "outer": 1},
        {"index": 3, "name": ix["Foo"], "class": ix["Function"], "super": 0, "outer": 3},
        {"index": 4, "name": ix["S2"], "class": ix["State"], "super": 3, "outer": 2},
        {"index": 5, "name": ix["Foo"], "class": ix["Function"], "super": 3, "outer": 5},
        {"index": 6, "name": ix["Bar"], "class": ix["Function"], "super": 0, "outer": 2},
        {"index": 7, "name": ix["S3"], "class": ix["State"], "super": 0, "outer": 2},
        {"index": 8, "name": ix["Bar"], "class": ix["Function"], "super": 6, "outer": 8},
        {"index": 9, "name": ix["S4"], "class": ix["State"], "super": -3, "outer": 2},
        {"index": 10, "name": ix["RemoteFoo"], "class": ix["Function"], "super": -4, "outer": 10},
    ]

    class _Pkg:
        package_name = "PkgP"

        def __init__(self):
            self.imports, self.exports = imports, exports

        def name(self, i):
            return names[i]

        def class_name_of(self, e):
            return names[e["class"]]

    qnames = ["Package", "Class", "State", "Function", "Core", "RemoteBase", "SRemote", "RemoteFoo"]
    qi = {n: i for i, n in enumerate(qnames)}
    qexports = [
        {"index": 0, "name": qi["RemoteBase"], "class": qi["Class"], "super": 0, "outer": 0},
        {"index": 1, "name": qi["SRemote"], "class": qi["State"], "super": 0, "outer": 1},
        {"index": 2, "name": qi["RemoteFoo"], "class": qi["Function"], "super": 0, "outer": 2},
    ]

    class _Q:
        package_name = "Core"
        imports = []

        def __init__(self):
            self.exports = qexports

        def name(self, i):
            return qnames[i]

        def class_name_of(self, e):
            return qnames[e["class"]]

    class _Chain:
        def pkg(self, package):
            return _Q() if package.lower() == "core" else None

    return _Pkg(), _Chain()


def _text_fixture():
    """A synthetic class text with two text rules: a later declaration is invisible, an `ignores` stub skipped."""
    names = ["Package", "Class", "State", "Function", "Base", "Child", "PState", "S", "Bar", "Baz"]
    ix = {n: i for i, n in enumerate(names)}
    # (1-based export number, name, kind, super, outer)
    rows = [
        ("Base", "Class", 0, 0),
        ("Child", "Class", 1, 0),
        ("Bar", "Function", 0, 1),
        ("Bar", "Function", 3, 2),          # 4 Child's class-level Bar, text position 50
        ("PState", "State", 0, 1),
        ("Bar", "Function", 4, 5),          # 6 PState's Bar, the `ignores` stub
        ("S", "State", 5, 2),               # 7 state S extends PState, in Child
        ("Baz", "Function", 0, 3),          # 8 Child's class-level Baz, text position 300
        ("Baz", "Function", 0, 1),          # 9 Base's class-level Baz
        ("Baz", "Function", 0, 7),          # 10 S's Baz, text position 100
    ]
    textpos_by = {4: 50, 8: 300, 10: 100}
    data = bytearray()
    exports = []

    def compact(v):
        return bytes([v]) if v < 64 else bytes([(v & 0x3f) | 0x40, v >> 6])

    for i, (nm, kind, sup, outer) in enumerate(rows):
        pay = (b"".join(compact(v) for v in (0, 0, 0, 0, 0, ix[nm]))
               + struct.pack("<4I", 0, 1, textpos_by.get(i + 1, 0), 3)
               + b"\x04\x0b\x47\x00\x00\x00" + struct.pack("<I", 0x20002))
        exports.append({"index": i, "name": ix[nm], "class": ix[kind], "super": sup, "outer": outer,
                        "offset": len(data), "size": len(pay)})
        data.extend(pay)

    child_text = "class Child extends Base;\r\n\r\nstate S extends PState\r\n{\r\n\tfunction Bar()\r\n\t{\r\n\t}\r\n}\r\n"
    base_text = "class Base;\r\n\r\nstate PState\r\n{\r\n\tignores Bar;\r\n}\r\n"

    class _Pkg:
        package_name = "PkgT"
        imports = []

        def __init__(self):
            self.exports = exports
            self.data = bytes(data)

        def name(self, i):
            return names[i]

        def class_name_of(self, e):
            return names[e["class"]]

        def script_text(self, e):
            if e["index"] == 0:
                return base_text
            if e["index"] == 1:
                return child_text
            return None

    class _Chain:
        def pkg(self, package):
            return None

    return _Pkg(), _Chain(), exports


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
    sp, schain = _state_fixture()
    cases = [
        (sp.exports[4], "Foo", (4, "export"), "a state function extending the parent state's function"),
        (sp.exports[7], "Bar", (7, "export"), "a state function overriding its own class's declaration"),
        (sp.exports[9], "RemoteFoo", (-4, "import"), "a state imported from another package"),
    ]
    for owner, fname, want, what in cases:
        got = resolve_super(sp, owner, fname, schain)
        if got != want:
            print("FAIL class-chain: %s resolved to %r, want %r" % (what, got, want))
            return 1
    # The parent state's function is what the state chain yields first, not the own class's declaration.
    got = resolve_super(sp, sp.exports[5], "Foo", schain)
    if got != (4, "export"):
        print("FAIL class-chain: a child state function answered %r, want its parent state function 4" % (got,))
        return 1
    print("ok   class-chain: two-level, immediate and in-package bases resolve; an unnameable one falls to the next"
          " ancestor this file imports; state chains are walked through the state's own Super")
    tp, tchain, _texp = _text_fixture()
    got = resolve_super(tp, tp.exports[6], "Bar", tchain, textpos=100)
    if got != (4, "export"):
        print("FAIL class-chain: an `ignores` stub resolved to %r, want the own class's declaration 4" % (got,))
        return 1
    got = resolve_super(tp, tp.exports[6], "Baz", tchain, textpos=100)
    if got != (9, "export"):
        print("FAIL class-chain: a class-level declaration later in the text resolved to %r, want the ancestor 9"
              % (got,))
        return 1
    print("ok   class-chain: a state declaration ignores a same-class declaration later in the class text and a"
          " state `ignores` stub")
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
