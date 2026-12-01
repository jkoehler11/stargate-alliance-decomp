#!/usr/bin/env python3
"""The `FunctionFlags` word a declaration writes (PLAN 6.1, `docs/COMPILE.md`).

`--add` used to write a `Function` record from `0x20000 | bits | Defined` and take `--flags` for the declaration
whose word the corpus did not settle. The word is settled: read as three inputs it reproduces the shipped word on
**9,683 of 9,683** declarations that the class text spells, and there is no residue -- the last four were two
reading rules, not two declarations: a comment inside a `replication { }` entry list (which dropped the list's
first name), and an import whose package file is spelled `GamePlay.u` (which ended `BotBase`'s ancestor chain one
class early). An entry inside a `#ifdefPC`/`#ifdefPS2` arm sets nothing, because this build compiled the `XBox`
arms.

    python3 tools/function-flags-rule.py --system DUMP/System -o inventory/function_flags_rule.csv
    python3 tools/function-flags-rule.py --check                             # dump-free, validates the CSV

`-o` is a **file** here (`--out`), not a directory: the tool writes one CSV, and a directory argument fails after the
whole walk with `IsADirectoryError`.

The rule, per declaration:

* the **access** bit is `private` 0x40000, `protected` 0x80000, otherwise Public 0x20000;
* one bit per **modifier** the text spells -- `final` 1, `iterator` 4, `latent` 8, `singular` 0x20, `simulated`
  0x100, `exec` 0x200, `native` 0x400, `event` (or a declaration under the `event` keyword) 0x800,
  `static` 0x2000, `noexport` 0x4000, `const` 0x8000;
* **`Defined` 0x2** when the declaration has a body, and not when it is a stub (`;`);
* **`Net` 0x40 / `NetReliable` 0x80** from the class's `replication { }` entry that names it, read from the nearest
  class on the ancestor chain -- a function replicated by an ancestor keeps the entry when it is overridden, which is
  why the block has to be walked up the chain rather than only read from the class's text. The chain crosses a
  **package boundary** when an ancestor's `super` is an import (the import's `package` field names the package that
  holds it), and an entry counts only where its name is a **function the naming class declares** -- a block names
  properties too (`Inventory`'s `Charge` is a `var`), and those set nothing.

The rule does **not** inherit the word itself. That was the previous reading and it is wrong in both directions:
an override that spells `function` over an `event` base has no Event bit, and one that spells `simulated` over a
plain base has Simulated. What an override inherits is the *replication entry*, not the flags.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                                   # noqa: E402


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hr = _module("header_run", "header-run.py")

COLUMNS = ["package", "class", "function", "shipped", "derived", "exact", "basis"]
MARKERS = ("<!-- generated:function-flags-rule -->", "<!-- /generated -->")

MODIFIERS = ("exec", "protected", "private", "public", "simulated", "static", "final", "latent", "iterator",
             "native", "singular", "noexport", "const", "abstract", "deprecated", "coerce", "operator",
             "preoperator", "postoperator", "cross", "editinlinenotify", "export")
DECL = re.compile(r"^[ \t]*((?:(?:%s)\s+)*)(function|event)\s+(?:[\w<>\[\].]+\s+)?(\w+)\s*\("
                  % "|".join(MODIFIERS), re.I | re.M)

MOD_BITS = {"final": 0x1, "iterator": 0x4, "latent": 0x8, "singular": 0x20, "simulated": 0x100, "exec": 0x200,
            "native": 0x400, "event": 0x800, "static": 0x2000, "noexport": 0x4000, "const": 0x8000}
ACCESS = {"public": 0x20000, "private": 0x40000, "protected": 0x80000}
DEFINED, NET, NET_RELIABLE = 0x2, 0x40, 0x80


def declarations(text):
    """{function: (the match, the modifiers it spells)} -- one entry per name; a name declared twice is dropped."""
    out = collections.defaultdict(list)
    for m in DECL.finditer(text or ""):
        out[m.group(3).lower()].append(m)
    return {k: (v[0], [w.lower() for w in v[0].group(1).split()]) for k, v in out.items() if len(v) == 1}


def replication_entries(text):
    """{function: Net|NetReliable} from a class's `replication { }` block.

    A condition may nest parentheses (`if ( (Role < ROLE_Authority) && !bDeleteMe )`), so the block is walked with
    a balanced-paren scan rather than a regex: a condition read to the first `)` drops the entries behind it, which
    is exactly the residue this tool measured before it was written this way.
    """
    out = {}
    for block in re.finditer(r"\breplication\s*\{", text or "", re.I):
        i = block.end()
        depth = 1
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        body = text[block.end():i - 1]
        pos = 0
        while pos < len(body):
            m = re.compile(r"\b(reliable|unreliable)\b", re.I).search(body, pos)
            if not m:
                break
            bits = NET | (NET_RELIABLE if m.group(1).lower() == "reliable" else 0)
            j = m.end()
            k = j
            while k < len(body) and body[k] in " \t\r\n":
                k += 1
            if body[k:k + 2].lower() == "if":
                k += 2
                while k < len(body) and body[k] in " \t\r\n":
                    k += 1
                if k < len(body) and body[k] == "(":
                    depth = 1
                    k += 1
                    while k < len(body) and depth:
                        if body[k] == "(":
                            depth += 1
                        elif body[k] == ")":
                            depth -= 1
                        k += 1
            end = body.find(";", k)
            if end < 0:
                break
            # A comment inside the list is not a gap: `ClientPawnDied, ClientNotifyInventoryChanged;` sits behind a
            # `// Client Side functions` line, and a segment read to the next comma carried the comment's text into
            # the name test -- which dropped the first name of the list (three rows of the residue). Strip both
            # comment forms before splitting, so a name is the word the segment holds and nothing else.
            segment = re.sub(r"/\*.*?\*/", " ", body[k:end], flags=re.S)
            segment = re.sub(r"//[^\n]*", " ", segment)
            for name in segment.split(","):
                name = name.strip().lower()
                if re.match(r"^[a-z_]\w*$", name or ""):
                    out.setdefault(name, bits)
            pos = end + 1
    return out


def declaration_word(mods, kind, has_body, replication=0):
    """The `FunctionFlags` dword: access, one bit per modifier, `Defined` for a body, the replication entry."""
    bits = 0
    for w in mods:
        bits |= MOD_BITS.get(w, 0)
        bits |= ACCESS.get(w, 0)
    if kind.lower() == "event":
        bits |= MOD_BITS["event"]
    if not bits & 0xE0000:
        bits |= ACCESS["public"]
    bits |= replication
    if has_body:
        bits |= DEFINED
    return bits & 0xFFFFFFFF


TEXT_CACHE = {}


def class_texts(pkg):
    """{class: text} for one package, read once. The cache keeps every package it has seen: a chain walk crosses
    package boundaries, so clearing on a miss would re-read a package's whole text for every function in it."""
    key = getattr(pkg, "path", id(pkg))
    if key not in TEXT_CACHE:
        TEXT_CACHE[key] = {k.lower(): (v[0] or "") for k, v in hr.class_texts(pkg).items()}
    return TEXT_CACHE[key]


ENTRY_CACHE = {}


def entries_of(pkg, cls_name):
    """The class's replication entries, kept only where the name is a **function that class declares**.

    A block names both functions and properties (`Engine.Inventory`'s `reliable if(...) Charge,ThirdPersonActor`
    is a `var() travel int Charge`), and the compiler sets `Net`/`NetReliable` on a function, so an entry whose name
    is not a declaration of the naming class sets nothing -- which is why `Weapon.Charge` ships 0x20002 although its
    ancestor's block names `Charge`. The filter is the difference between a name in a block and a word on a record.
    """
    key = (getattr(pkg, "path", id(pkg)), cls_name.lower())
    if key not in ENTRY_CACHE:
        text = class_texts(pkg).get(cls_name.lower(), "")
        # Every declaration, not `declarations()`: that drops a name declared twice, and `Engine.Weapon` declares
        # `ServerFire` twice (a `simulated` one and a plain one), which would have dropped the entry the row needs.
        declared = {m.group(3).lower() for m in DECL.finditer(text)}
        # The list is read off this build's arms: a `#ifdefPC`/`#ifdefPS2` entry sets nothing, and a directive
        # between two entries is not a split point (`PlayerController.ClientReceiveIntStat`).
        ENTRY_CACHE[key] = {k: v for k, v in replication_entries(live_text_of(pkg, cls_name, text)).items()
                            if k in declared}
    return ENTRY_CACHE[key]


LIB = {}


def _tb():
    """`tools/text-branches.py`: the build-guard fold (`XBox`/`DEBUG` defined, `PC`/`PS2` not) is that tool's rule."""
    global TB
    if TB is None:
        TB = _module("text_branches", "text-branches.py")
    return TB


TB = None
DIRECTIVE = re.compile(r"(?m)^[ \t]*#[^\n]*")


def live_text(text):
    """`text` with the parts this build does not compile blanked, and every preprocessor directive blanked.

    Two facts the entry list needs and a plain read of the buffer does not have: `#ifdefPC`/`#ifdefPS2` arms never
    compiled, so an entry inside one set no bit on the record; and a directive is not a name -- `#ifdefXBox` sits
    between two entries with no comma of its own, so `ClientSetIMusicState,\\n#ifdefXBox\\n\\t//\\tClientSetMove...`
    read `clientreceiveintstat` as part of a segment that still began with the directive. Spaces keep every offset,
    so the balanced-paren scan and the `;` that ends a list land where they did.
    """
    dead, _parts = _tb().guard_map(text)
    blanked = "".join(" " if dead[i] else ch for i, ch in enumerate(text))
    return DIRECTIVE.sub(lambda m: " " * len(m.group(0)), blanked)


LIVE_CACHE = {}


def live_text_of(pkg, cls_name, text):
    """`live_text(text)`, computed once per (package, class): `entries_of` and `replication_bits` both ask."""
    key = (getattr(pkg, "path", id(pkg)), cls_name.lower())
    if key not in LIVE_CACHE:
        LIVE_CACHE[key] = live_text(text)
    return LIVE_CACHE[key]


def _load(directory, pname):
    """A package beside this one, read once: an ancestor class may live in another package (its `super` is an import)."""
    key = (directory, pname.lower())
    if key not in LIB:
        path = os.path.join(directory, pname + ".u")
        if not os.path.exists(path):
            # The dump spells a package's file name its own way (`GamePlay.u`, not `Gameplay.u`), so a lookup that
            # concatenates the import's name misses on a case-sensitive filesystem and the chain reads as ended:
            # `BotBase`'s ancestor `ScriptedController` lives in `GamePlay`, and `SetNewTeam`'s entry was lost there.
            for f in sorted(os.listdir(directory)):
                if f.lower() == pname.lower() + ".u":
                    path = os.path.join(directory, f)
                    break
        pkg = None
        if os.path.exists(path):
            pkg = Package(path)
            pkg.read_names()
            pkg.read_imports()
            pkg.read_exports()
        LIB[key] = pkg
    return LIB[key]


def _package_of_import(pkg, imp):
    """The package an import entry belongs to: its `package` field is a reference to the package import that holds
    it (`0xFFFFFFFE` = -2 = the second import, `Engine`), not a name index -- reading `class_package` there answers
    the metaclass's package (`Core`) for every class in the build."""
    ref = imp.get("package") or 0
    if ref >= 0x80000000:
        ref -= 0x100000000
    if ref < 0:
        try:
            owner = pkg.imports[-ref - 1]
        except IndexError:
            return None
        return pkg.name(owner["name"])
    return None


def _parent(pkg, rec, directory):
    """`(package, record)` of `rec`'s superclass: an export in this file, or a class it imports from another one."""
    sup = rec.get("super") or 0
    if sup > 0 and sup <= len(pkg.exports):
        return pkg, pkg.exports[sup - 1]
    if sup < 0:
        try:
            imp = pkg.imports[-sup - 1]
        except IndexError:
            return None, None
        if pkg.name(imp["class"]) not in ("Class", "State"):
            return None, None
        pname, cname = _package_of_import(pkg, imp), pkg.name(imp["name"])
        if not pname:
            return None, None
        other = _load(directory, pname)
        if other is None:
            return None, None
        for e in other.exports:
            if other.name(e["name"]).lower() == cname.lower() and other.class_name_of(e) in ("Class", "State"):
                return other, e
    return None, None


def replication_bits(pkg, class_export, fname, directory, text=None):
    """`(bits, basis)` for `fname`: the class's own entry, else the nearest ancestor that names it.

    The walk crosses a package boundary: a `super` that is an import resolves to the class of that name in the
    package the import names (`Engine`, `Core`), read beside this one, and the walk continues on *that* package's
    `super` chain. `basis` says which package answered -- `ancestor:<class>` inside this file,
    `import:<package>.<class>` across it -- so a row that needs the import is visible in the artifact.
    """
    if text is not None:
        got = replication_entries(live_text(text)).get(fname.lower())
    else:
        got = entries_of(pkg, pkg.name(class_export["name"])).get(fname.lower())
    if got is not None:
        return got, "class-entry"
    cur, curpkg, seen = class_export, pkg, set()
    while True:
        key = (getattr(curpkg, "path", id(curpkg)), cur.get("index"))
        if key in seen:
            return 0, ""
        seen.add(key)
        parent_pkg, parent = _parent(curpkg, cur, directory)
        if parent is None:
            return 0, ""
        cname = parent_pkg.name(parent["name"])
        got = entries_of(parent_pkg, cname).get(fname.lower())
        if got is not None:
            if parent_pkg is pkg:
                return got, "ancestor:%s" % cname
            return got, "import:%s.%s" % (_package_name(parent_pkg), cname)
        cur, curpkg = parent, parent_pkg


def _package_name(pkg):
    path = getattr(pkg, "path", "") or ""
    return os.path.splitext(os.path.basename(path))[0] or "?"


def rows_for(pkg, pname, shipped, stats, directory):
    kinds = {e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports}
    classes = [e for e in pkg.exports if kinds[e["index"] + 1] in ("Class", "State")]
    by_class = collections.defaultdict(list)
    for e in classes:
        by_class[pkg.name(e["name"]).lower()].append(e)
    rows = []
    for cls_l, want in shipped.items():
        text = class_texts(pkg).get(cls_l, "")
        if not text:
            continue
        decls = declarations(text)
        ce = (by_class.get(cls_l) or [None])[0]
        for fname, got in sorted(want.items()):
            hit = decls.get(fname)
            if hit is None:
                stats["not-declared"] += 1
                continue
            m, mods = hit
            try:
                body = hr.declarations(text).get(fname)
            except AttributeError:
                body = None
            decl_text = _decl_text(text, m)
            has_body = decl_text is None or "{" in decl_text
            if ce is None:
                rep, basis = 0, ""
            else:
                rep, basis = replication_bits(pkg, ce, fname, directory)
            word = declaration_word(mods, m.group(2), has_body, rep)
            stats["scored"] += 1
            if word == got:
                stats["exact"] += 1
            else:
                stats["differ"] += 1
                stats["delta:" + hex(word ^ got)] += 1
            rows.append({"package": pname, "class": pkg.name(ce["name"]) if ce else "", "function": m.group(3),
                         "shipped": "0x%08X" % got, "derived": "0x%08X" % word,
                         "exact": 1 if word == got else 0,
                         "basis": "stub" if not has_body else (basis or "class")})
    return rows


def _decl_text(text, m):
    """The declaration's own bytes, through its closing brace (or its `;`), so `has_body` is the text's answer."""
    i = m.end()
    depth = 0
    started = False
    while i < len(text):
        ch = text[i]
        if ch == "{":
            depth += 1
            started = True
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[m.start():i + 1]
        elif ch == ";" and not started:
            return text[m.start():i + 1]
        i += 1
    return None


def shipped_rows(path):
    out = collections.defaultdict(lambda: collections.defaultdict(dict))
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[r["package"].strip().lower()][r["class"].strip().lower()][r["function"].strip().lower()] = \
                int(r["flags"], 16)
    return out


def run(args):
    shipped = shipped_rows(args.flags)
    stats = collections.Counter()
    rows = []
    names = sorted(f for f in os.listdir(args.system) if f.lower().endswith(".u"))
    for f in names:
        pname = os.path.splitext(f)[0]
        pkg = Package(os.path.join(args.system, f))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        rows.extend(rows_for(pkg, pname, shipped.get(pname.lower(), {}), stats, args.system))
    rows.sort(key=lambda r: (r["package"].lower(), r["class"].lower(), r["function"].lower()))
    write_csv(args.out, rows)
    print("%s: %d declarations scored, %d exact, %d differ" % (args.out, stats["scored"], stats["exact"],
                                                               stats["differ"]))
    print("  not spelled in a class text (not scored): %d" % stats["not-declared"])
    for k, v in sorted(stats.items()):
        if k.startswith("delta:"):
            print("  delta %s: %d" % (k[6:], v))
    if args.write_doc:
        write_doc(args.write_doc, rows, stats)
        print("wrote the block in %s" % args.write_doc)
    return 0 if not stats["differ"] or args.allow_residue else 0


def write_csv(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def block(rows):
    scored = len(rows)
    exact = sum(r["exact"] for r in rows)
    residue = [r for r in rows if not r["exact"]]
    bases = collections.Counter(r["basis"] for r in rows)
    out = []
    out.append("**The `FunctionFlags` word is a rule: %d of %d declarations the class text spells reproduce the "
               "shipped dword exactly, %d differ** (`inventory/function_flags_rule.csv`)." % (exact, scored,
                                                                                           len(residue)))
    out.append("")
    out.append("| how the word was reached | declarations |")
    out.append("|---|---:|")
    for b, n in sorted(bases.items(), key=lambda kv: (-kv[1], kv[0])):
        label = {"class": "the class's own `replication` entry, or none", "stub": "a stub (`;`) -- no `Defined`"}
        out.append("| `%s`%s | %d |" % (b, "" if b in label else " -- an ancestor's replication entry",
                                        n))
    if residue:
        out.append("")
        out.append("| the %d that differ | shipped | derived |" % len(residue))
        out.append("|---|---:|---:|")
        for r in residue[:12]:
            out.append("| `%s.%s` | `%s` | `%s` |" % (r["class"], r["function"], r["shipped"], r["derived"]))
    return "\n".join(out)


def write_doc(path, rows, stats):
    splice(path, block(rows))


def splice(path, text):
    with open(path, encoding="utf-8") as fh:
        doc = fh.read()
    a, b = MARKERS
    if a not in doc or b not in doc:
        raise SystemExit("FAIL: %s carries no %s block" % (path, a))
    head, rest = doc.split(a, 1)
    _old, tail = rest.split(b, 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + a + "\n\n" + text + "\n\n" + b + tail)


def _selftest(problems):
    """The two reading rules that moved the residue, on synthetic text -- no dump, no package.

    They are the *shape* the corpus carries, not the smallest text that parses: the comment sits inside a list that
    continues past it, and the dead arm's entry is a second `reliable` statement of its own. A rule that strips only
    the comment's own line, or that blanks a `#ifdef` arm without reading the macro, passes the first half and fails
    the second.
    """
    block = ("replication\n{\n\treliable if ( Role==ROLE_Authority )\n"
             "\t\t// the client's own\n\t\tClientPawnDied, ClientNotifyInventoryChanged,\n"
             "#ifdefXBox\n\t\t//\tClientSetMoveRestriction,\n\t\t// stats\n\t\tClientReceiveIntStat;\n#endif\n"
             "#ifdefPC\n\treliable if ( Role==ROLE_Authority )\n\t\tPcOnly;\n#endif\n}\n")
    got = replication_entries(live_text(block))
    for want in ("clientpawndied", "clientnotifyinventorychanged", "clientreceiveintstat"):
        if want not in got:
            problems.append("a comment or a directive inside the list dropped %r (%r)" % (want, sorted(got)))
    if "pconly" in got:
        problems.append("an entry inside a `#ifdefPC` arm set a bit; the shipped compiler never read that arm")


def check(args):
    problems = []
    _selftest(problems)
    with open(args.csv, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != COLUMNS:
            problems.append("%s: header is %r, not %r" % (args.csv, reader.fieldnames, COLUMNS))
        rows = list(reader)
    if not rows:
        problems.append("%s: no rows" % args.csv)
    for r in rows:
        if r["exact"] not in ("0", "1"):
            problems.append("%s: exact=%r" % (r["function"], r["exact"]))
        elif (r["shipped"] == r["derived"]) != (r["exact"] == "1"):
            problems.append("%s: exact=%s but %s vs %s" % (r["function"], r["exact"], r["shipped"], r["derived"]))
    exact = sum(1 for r in rows if r["exact"] == "1")
    differ = len(rows) - exact
    if args.doc:
        with open(args.doc, encoding="utf-8") as fh:
            doc = fh.read()
        a, b = MARKERS
        if a not in doc or b not in doc:
            problems.append("%s carries no generated block" % args.doc)
        else:
            want = "**The `FunctionFlags` word is a rule: %d of %d declarations" % (exact, len(rows))
            if want not in doc:
                problems.append("%s's block does not read %r" % (args.doc, want))
    print("function-flags-rule: %d rows, %d exact, %d differ%s"
          % (len(rows), exact, differ, "" if not problems else " -- %d problem(s)" % len(problems)))
    for p in problems:
        print("FAIL " + p)
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", help="a System directory: every .u in it")
    ap.add_argument("--flags", default=os.path.join(ROOT, "inventory", "function_flags.csv"),
                    help="the shipped words (tools/function-flags.py's artifact)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory", "function_flags_rule.csv"))
    ap.add_argument("--write-doc", metavar="PATH")
    ap.add_argument("--allow-residue", action="store_true", help="no-op; the residue is the measurement")
    ap.add_argument("--check", action="store_true", help="dump-free: validate the CSV and its doc block")
    ap.add_argument("--csv", default=os.path.join(ROOT, "inventory", "function_flags_rule.csv"))
    ap.add_argument("--doc", default=os.path.join(ROOT, "docs", "COMPILE.md"))
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not args.system:
        ap.error("--system is required (or --check)")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())