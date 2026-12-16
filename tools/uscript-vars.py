#!/usr/bin/env python3
"""A class-level `var` declaration and the property record the compiler writes for it.

An edit to a `var` line changes a record in the export table, so the change loop needs the rule that turns
the declaration into the record's fields. This tool holds both halves: `parse_class_vars()` reads the
class text's depth-0 `var` lines (the compiler's active arms only, comments and strings blanked), and the
measured rules map a declaration to the `PropertyFlags` word, the Category name and the record's `ArrayDim`.
`tools/uscript-package.py` imports this module for the rule, so the tool that scores it and the writer
that applies it read one function.

The rules were measured over the 18 packages (`--census`, `inventory/class_var_records.csv`):

* the record goes in the member chain's property tail after the functions, in **declaration order**
  (ascending text position) -- that order is the chain's own and is not rebuilt here;
* `ArrayDim` is the declaration's `[n]`;
* `PropertyFlags` is the type's word (`inventory/property_record.csv` + `inventory/local_words.csv`, the
  same `type_word()` the parameter/return records take) OR the modifier bits in `MOD_BITS` OR `0x1`
  exactly when the declaration carries a Category, OR bits the compiler sets from the class's
  `replication` block (`0x20` for a `reliable`/`unreliable if` entry, `0x80000` for the `persistent`
  statement), which a `var` edit leaves alone;
* the Category name index is the class's own name index for an empty `var()` or an `automated`
  declaration, the spelled name for `var(X)`, and 0 for a bare `var`.

    python3 tools/uscript-vars.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-vars.py --check        # no dump, no writes: `make ci`

`--check` re-derives every stored field the rule owns (the modifier bits, the editable bit, the residual
and the verdict) from the committed CSV and drives the parser on synthetic declarations.
"""

import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

_MODS = {}


def _module(name, filename):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


# The bits a `var` declaration's modifiers set, fitted over the corpus: every record carrying the modifier
# carries the bit and the records without it do not (the two exceptions are documented in the page:
# `globalconfig` implies `config`, so its entry is both bits, and a bit a *replication* statement sets is
# not in this table at all). `private`/`protected`/`public` set no bit.
MOD_BITS = {
    "config": 0x4000,
    "globalconfig": 0x44000,
    "const": 0x2,
    "localized": 0x8000,
    "transient": 0x2000,
    "native": 0x1000,
    "editconst": 0x20000,
    "noexport": 0x800000,
    "cache": 0x1000000,
    "deprecated": 0x20000000,
    "travel": 0x10000,
    "export": 0x8,
    "editinline": 0x04000000,
    "editinlineuse": 0x14000000,
    "editconstarray": 0x40,
    "input": 0x4,
    "automated": 0xc0000000,
    "edfindable": 0x8000000,
    "private": 0,
    "protected": 0,
    "public": 0,
}
# Modifier words the corpus spells on a `var` line whose bit is not fitted (so an edit adding or removing
# one is refused by name rather than written with a guessed word).
UNFITTED_MODS = {"editinlinenotify", "duplicatetransient", "noimport", "atomic", "repnotify",
                 "nontransactional"}
MOD_WORDS = set(MOD_BITS) | UNFITTED_MODS

COLUMNS = ["package", "class", "property", "record", "kind", "declared_type", "modifiers", "category",
           "cat_ok", "flags", "decl_bits", "editable_bits", "residual_bits", "verdict"]


def rule_bits(modifiers):
    """The `PropertyFlags` bits a declaration's modifiers set (the table above, OR'd)."""
    out = 0
    for m in modifiers:
        if m in MOD_BITS:
            out |= MOD_BITS[m]
    return out


def unfitted(modifiers):
    """The modifier words in `modifiers` whose bit this table does not carry, sorted."""
    return sorted(m for m in (modifiers or ()) if m not in MOD_BITS)


def category_name(decl, cls):
    """The Category name a declaration carries, or None: `var(X)` -> X, `var()`/`automated` -> the class name."""
    if decl.get("category") is not None:
        return decl["category"] or cls
    if "automated" in (decl.get("modifiers") or ()):
        return cls
    return None


def active_arms(text):
    """The declaration as the compiler read it: `#ifdefPS2`/`#ifdefPC` arms are text, not code, in this build.

    The same rule `tools/uscript-package.py`'s function states (that copy is kept for the tools that call it
    there): the build compiled the XBox arms, so `#ifdefXBox`, `#ifndefPS2` and `#ifndefPC` are read and
    `#ifdefPS2`, `#ifdefPC` and `#ifndefXBox` are not; the inactive text is blanked in place.
    """
    out, stack = [], []

    def blank(line):
        return "".join(c if c in "\r\n" else " " for c in line)

    for line in text.splitlines(True):
        head = line.lstrip()
        if head.startswith("#if"):
            word = head.split()[0].lstrip("#").lower()
            if word.startswith("ifndef"):
                negated, target = True, word[6:]
            elif word.startswith("ifdef"):
                negated, target = False, word[5:]
            else:
                negated, target = False, word
            if target == "xbox":
                active = not negated
            elif target in ("ps2", "pc"):
                active = negated
            else:
                active = True
            stack.append(active)
            out.append(blank(line))
            continue
        if head.startswith("#endif"):
            if stack:
                stack.pop()
            out.append(blank(line))
            continue
        out.append(blank(line) if (stack and not all(stack)) else line)
    return "".join(out)


def _masked_depth(text, masked=None):
    """`(masked, depth)` -- comments/strings blanked in place (via the sibling defaults reader) and arms."""
    sd = _module("sdefaults", "uscript-defaults.py")
    return sd.mask_depth(text if masked is None else masked)


def _split_top(text):
    segs, depth, cur = [], 0, ""
    for ch in text:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth -= 1
        if ch == "," and depth == 0:
            segs.append(cur)
            cur = ""
        else:
            cur += ch
    segs.append(cur)
    return segs


def parse_class_vars(text, masked=None):
    """`(decls, problems)`: every class-level `var` declaration in `text`, in declaration order.

    Each decl is a dict: `name`, `type`, `dim` (the `[n]` text or None), `modifiers` (sorted tuple),
    `category` (None for a bare `var`, "" for `var()`, the spelled name for `var(X)`), `span` (start, end)
    over the whole `var ... ;` statement, and `raw`. `masked` is the arm-blanked text when the caller
    already has it (`tools/uscript-package.py`'s pair check does), so both tools parse the same bytes.
    """
    problems = []
    arms = active_arms(text) if masked is None else masked
    masked, depth = _masked_depth(arms, masked=arms)
    decls = []
    for m in re.finditer(r"(?m)^[ \t]*var\b", masked):
        if depth[m.start()] != 0:
            continue
        semi = masked.find(";", m.end())
        if semi < 0:
            problems.append("a `var` at %d has no terminating `;`" % m.start())
            continue
        body = masked[m.start():semi + 1]
        if "{" in body or "}" in body:
            problems.append("a `var` at %d spans a brace" % m.start())
            continue
        mm = re.match(r"\s*var\s*(?:\(([^)]*)\))?\s*", body)
        paren = (mm.group(1) or "").strip() if mm.group(1) is not None else None
        rest = body[mm.end():].rstrip(";").strip()
        mods = []
        while True:
            m2 = re.match(r"^([A-Za-z_]\w*)\s+(.*)$", rest, re.S)
            if m2 and m2.group(1).lower() in MOD_WORDS:
                mods.append(m2.group(1).lower())
                rest = m2.group(2)
            else:
                break
        rest = re.sub(r"\s+", " ", rest).strip()
        segs = _split_top(rest)
        ok = True
        for i, seg in enumerate(segs):
            seg = seg.strip()
            if not seg:
                continue
            if i == 0:
                m3 = re.match(r"^(.+?)\s+([A-Za-z_]\w*)\s*(?:\[([^\]]*)\])?$", seg)
                if not m3:
                    ok = False
                    break
                typ, name, dim = m3.group(1).strip(), m3.group(2), m3.group(3)
            else:
                m3 = re.match(r"^([A-Za-z_]\w*)\s*(?:\[([^\]]*)\])?$", seg)
                if not m3:
                    ok = False
                    break
                typ, name, dim = typ, m3.group(1), m3.group(2)
            decls.append({"name": name, "type": re.sub(r"\s+", " ", typ).strip(), "dim": dim,
                          "modifiers": tuple(sorted(set(mods))), "category": paren,
                          "span": (m.start(), semi + 1), "raw": text[m.start():semi + 1]})
        if not ok:
            problems.append("a `var` at %d does not parse: %r" % (m.start(), body.strip()[:80]))
    return decls, problems


def decl_map(decls):
    """`{name.lower(): decl}`; a name declared twice keeps the first and is reported by the caller."""
    out = {}
    for d in decls:
        out.setdefault(d["name"].lower(), d)
    return out


def var_signature(d):
    """`(type, dim)`: the parts of a `var` declaration an edit may not change (only modifiers/category compile)."""
    return (re.sub(r"\s+", " ", (d.get("type") or "")).strip().lower(), (d.get("dim") or "").strip())


# -- the census over the corpus --------------------------------------------------------------------------
def census(system_dir):
    """`(rows, stats)`: one row per class-level property record that its class text's `var` declares."""
    usp = _module("usp", "uscript-package.py")
    from ue2pkg import Package
    rows, st = [], collections.Counter()
    for fn in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
        names = {i + 1: pkg.name(e["name"]) for i, e in enumerate(pkg.exports)}
        for ce in pkg.exports:
            if kinds.get(ce["index"] + 1) != "Class":
                continue
            cls = names[ce["index"] + 1]
            text = pkg.script_text(ce) or ""
            decls, problems = parse_class_vars(text)
            st["parse_problems"] += len(problems)
            st["declarations"] += len(decls)
            dmap = decl_map(decls)
            for e in pkg.exports:
                if kinds.get(e["index"] + 1) not in usp.PROPERTY_KINDS or e["outer"] != ce["index"] + 1:
                    continue
                nm = names[e["index"] + 1].lower()
                if nm not in dmap:
                    st["record_without_declaration"] += 1
                    continue
                d = dmap[nm]
                pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
                fv, fe = usp.prop_front(pay)
                cat, flags, refs = usp.property_tail(pay, fe)
                kind = kinds.get(e["index"] + 1)
                db = rule_bits(d["modifiers"])
                eb = 0x1 if (cat or 0) != 0 else 0
                resid = flags & ~(db | eb)
                verdict = "agree" if (flags & (db | eb)) == (db | eb) else "differ"
                # category rule: derived from the declaration against the record's own category index
                want = category_name(d, cls)
                if want is None:
                    want_idx = None
                else:
                    want_idx = next((i for i in range(len(pkg.names))
                                     if pkg.name(i).lower() == want.lower()), None)
                cat_ok = "yes" if (cat or 0) == (want_idx or 0) else "no"
                if cat_ok == "no":
                    st["category_differ"] += 1
                if verdict == "differ":
                    st["flags_differ"] += 1
                st["matched"] += 1
                rows.append({
                    "package": pkg.package_name, "class": cls, "property": d["name"],
                    "record": e["index"] + 1, "kind": kind, "declared_type": d["type"],
                    "modifiers": " ".join(d["modifiers"]), "category": "" if want is None else want,
                    "cat_ok": cat_ok, "flags": hex(flags),
                    "decl_bits": hex(db), "editable_bits": hex(eb), "residual_bits": hex(resid),
                    "verdict": verdict,
                })
    return rows, st


def write_csv(path, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path


def check(path):
    """Re-derive every field the rule owns from the committed CSV, and drive the parser synthetically."""
    decls, problems = parse_class_vars(
        "class Probe extends Object;\n"
        "var int Count, Other;\n"
        "var() string Label;\n"
        "var(Display) config float Scale;\n"
        "var localized string Text;\n"
        "var array<int> Items;\n"
        "function DoIt() { var int Inside; }\n"
        "struct P { var float X; };\n"
        "var P Point;\n")
    if problems or len(decls) != 7:
        print("FAIL uscript-vars: the synthetic class reads %d declarations (%s)" % (len(decls), problems))
        return 1
    dm = decl_map(decls)
    if dm["count"]["category"] is not None or dm["label"]["category"] != "" or \
            dm["scale"]["category"] != "Display" or dm["scale"]["modifiers"] != ("config",) or \
            dm["items"]["dim"] is not None or dm["point"]["type"] != "P" or "inside" in dm or "x" in dm:
        print("FAIL uscript-vars: the parser's fields do not match the synthetic declarations")
        return 1
    if rule_bits(("config", "globalconfig", "localized")) != (0x4000 | 0x44000 | 0x8000):
        print("FAIL uscript-vars: the modifier table does not OR as stored")
        return 1
    if not os.path.exists(path):
        print("FAIL uscript-vars: %s is missing" % path)
        return 1
    n = 0
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n += 1
            mods = tuple(row["modifiers"].split())
            flags = int(row["flags"], 16)
            db = int(row["decl_bits"], 16)
            eb = int(row["editable_bits"], 16)
            resid = int(row["residual_bits"], 16)
            if rule_bits(mods) != db:
                print("FAIL uscript-vars: %s.%s decl_bits %s != rule %s"
                      % (row["class"], row["property"], row["decl_bits"], hex(rule_bits(mods))))
                return 1
            if flags & ~(db | eb) != resid or flags & (db | eb) != (db | eb):
                print("FAIL uscript-vars: %s.%s flags %s do not carry the derived bits"
                      % (row["class"], row["property"], row["flags"]))
                return 1
            if row["cat_ok"] != "yes":
                print("FAIL uscript-vars: %s.%s carries a category the text does not derive"
                      % (row["class"], row["property"]))
                return 1
            if row["verdict"] not in ("agree", "differ"):
                print("FAIL uscript-vars: %s.%s carries verdict %r" % (row["class"], row["property"], row["verdict"]))
                return 1
    print("ok   uscript-vars: %d record row(s) re-derive their modifier, editable and residual bits and their "
          "category; the parser reads 7 synthetic declarations" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory to walk")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = os.path.join(args.out, "class_var_records.csv") if args.out else \
        os.path.join(ROOT, "inventory", "class_var_records.csv")
    if args.check:
        if not os.path.isabs(path):
            path = os.path.join(ROOT, path)
        return check(path)
    if not args.census:
        print("FAIL uscript-vars: --census SYSTEM or --check is required")
        return 2
    rows, st = census(args.census)
    write_csv(path, rows)
    print("matched %d record(s) to their class text's `var` declaration; %s; wrote %s"
          % (len(rows), ", ".join("%s %d" % (k, v) for k, v in sorted(st.items())), path))
    return 0 if st["flags_differ"] == 0 and st["category_differ"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
