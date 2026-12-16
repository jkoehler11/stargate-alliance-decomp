#!/usr/bin/env python3
"""A class text's `enum` declaration and the `Enum` export payload the compiler writes for it.

The compile loop edits a class's source text; an `enum NAME { A, B }` block changes an export record in
the package (the `Enum` export its owning class carries), so the writer needs the rule that turns the
declaration into that record's payload. This tool holds both halves: `parse_enum_decls()` reads the
class text's enum blocks (top-level, inline in a `var` line, capital `Enum`, and the ones an inline
`struct` owns) from the compiler's active arms with comments and strings blanked, and `enum_payload()`
encodes the payload the corpus carries.

The payload format was measured over all 222 `Enum` exports of the 18 packages (`--census`,
`inventory/enum_exports.csv`):

    [0] [0] [Next] [count] <count compact name indices>

* `Next` is the third compact value: an export index in the owning class's member chain or 0, the same
  `Next` slot the Function/Struct fronts carry.
* `count` is the number of entries and the entries follow in declaration order as compact name indices.
* An entry's **case is the name table's, not the text's**: `PlayType { PLAY3D, PLAY2D }` ships
  `Play3D`/`PLAY2D` and `AlkeshSubPart` a `Alkesh_cockpit` because the name already existed in the table
  (FName lookup is case-insensitive and keeps the first spelling). The text list therefore matches the
  shipped list case-insensitively on **222 of 222** enums; the `rule` column records whether it is also
  exact.
* The owning class is found by walking the export's Outer chain to the nearest `Class` export: two enums
  (`Core.ESheerAxis`, `Engine.EOutputBlending`) are owned by an inline `Struct`.

    python3 tools/uscript-enums.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-enums.py --check        # dump-free, writes nothing: `make ci`

`--check` drives the parser and the edit rule on synthetic classes and validates the committed CSV's
shape and verdicts.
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


_ENUM_RE = re.compile(r"\benum\s+(\w+)\s*\{", re.IGNORECASE)
_IDENT = re.compile(r"^[A-Za-z_]\w*$")
COLUMNS = ["package", "class", "enum", "export", "owner_kind", "next", "count", "entries", "verdict", "rule"]


def parse_enum_decls(text):
    """`[{"name", "entries", "start", "end", "problems"}]` for every `enum X { ... }` in `text`.

    Positions are in `text`'s own characters: the compiler text blanks comments and inactive `#ifdef`
    arms in place, so every offset is kept. Entries are comma-separated identifiers in declaration
    order; the block's trailing `};` (or a `var` line's declarator) sits outside the span.
    """
    hr = _module("header_run", "header-run.py")
    masked = hr.compiler_text(text)
    out = []
    for m in _ENUM_RE.finditer(masked):
        depth, i, n = 0, m.end() - 1, len(masked)
        while i < n:
            c = masked[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if depth != 0:
            out.append({"name": m.group(1), "entries": [], "start": m.start(), "end": m.end(),
                        "problems": ["unterminated enum block"]})
            continue
        body = masked[m.end():i]
        entries, problems = [], []
        for part in body.split(","):
            p = part.strip()
            if not p:
                continue
            tok = p.split()[0]
            if not _IDENT.match(tok):
                problems.append("entry %r is not an identifier" % p[:20])
                continue
            entries.append(tok)
        out.append({"name": m.group(1), "entries": entries, "start": m.start(), "end": i + 1,
                    "problems": problems})
    return out


def enum_spans(text):
    """`[(start, end)]` for every enum block: the region the change loop compiles as an `Enum` payload.

    The span ends on the block's closing `}` plus its terminating `;` when one follows: a declaration the
    change loop drops (`--drop PACKAGE/CLASS.enum:NAME`) takes the `;` with the block, so the gate's
    outside-a-body comparison must not see the semicolon left over as a changed token.
    """
    out = []
    for d in parse_enum_decls(text):
        e = d["end"]
        if text.startswith(";", e):
            e += 1
        out.append((d["start"], e))
    return out


def enum_renames(old, new):
    """`{old_name_lower: new_decl}` for enum declarations the edit *renames* at their own position.

    A text edit changes an enum's name by rewriting the identifier in its declaration; the `Enum` export
    keeps its slot and the record's `name` moves. Pairing is positional (declaration order) and conservative:
    the two texts must declare the same number of enums, only the unmatched names may differ, a new name may
    not collide with a name the old text already used, and the member list must be the same. Anything else
    (an enum added, removed, swapped or renamed together with a changed member list) is not a rename.
    """
    olds, news = parse_enum_decls(old), parse_enum_decls(new)
    if len(olds) != len(news):
        return {}
    out = {}
    old_names = {d["name"].lower() for d in olds}
    for a, b in zip(olds, news):
        if a["name"].lower() == b["name"].lower():
            continue
        if b["name"].lower() in old_names:
            return {}
        if [e.lower() for e in a["entries"]] != [e.lower() for e in b["entries"]]:
            return {}
        out[a["name"].lower()] = b
    # every position must be either unchanged or a rename; an unseen old name would be a removal
    seen = {d["name"].lower() for d in olds}
    for k in out:
        seen.discard(k)
    if len(seen) != sum(1 for a, b in zip(olds, news) if a["name"].lower() == b["name"].lower()):
        return {}
    return out


def enum_edit_problem(old, new, allowed=()):
    """`None` when `new` changes enum member lists or renames a declaration; else why the edit is refused.

    An enum's name is its export's record name and a rename keeps the record's slot, so a text edit that
    renames one of the class's enums is compiled. Adding or removing an enum declaration is still a record-set
    edit (not written by a text edit) -- except an enum name `allowed` by the run, the inline `enum` a dropped
    `var` declares or the standalone `enum` an `--add ...enum:NAME` writes, whose `Enum` export the drop/add
    takes or writes with the record (`docs/COMPILE.md`) -- and changing the member list of an existing enum is
    compiled.
    """
    try:
        om = {d["name"].lower(): d for d in parse_enum_decls(old)}
        nm = {d["name"].lower(): d for d in parse_enum_decls(new)}
        renames = enum_renames(old, new)
    except (ValueError, IndexError, AttributeError) as exc:
        return "the enum declarations cannot be read for the edit check (%s)" % exc
    for d in list(om.values()) + list(nm.values()):
        if d["problems"]:
            return "enum %s: %s" % (d["name"], "; ".join(d["problems"]))
    allow = {str(a).lower() for a in (allowed or ())}
    gone = sorted(set(om) - set(nm) - set(renames) - allow)
    added = sorted(set(nm) - set(om) - {b["name"].lower() for b in renames.values()} - allow)
    if gone or added:
        return ("the edit adds/removes an enum declaration (%s); an `Enum` export is a record of its own and "
                "a text edit compiles the member list or the name of an existing one only"
                % (", ".join(["-%s" % g for g in gone] + ["+%s" % a for a in added]) or "?"))
    for k in sorted(nm):
        if not nm[k]["entries"]:
            return "enum %s declares no entries" % nm[k]["name"]
    return None


def class_owner(pkg, export):
    """The nearest `Class` export in `export`'s Outer chain, walking plain 1-based export numbers."""
    o = export.get("outer") or 0
    seen = set()
    while 0 < o <= len(pkg.exports) and o not in seen:
        seen.add(o)
        oe = pkg.exports[o - 1]
        if pkg.class_name_of(oe) == "Class":
            return oe
        o = oe.get("outer") or 0
    return None


def enum_payload(next_value, name_indices):
    """The `Enum` export payload: `[0][0][Next][count]` then one compact name index per entry."""
    sd = _module("uscript_dis", "uscript-dis.py")
    out = bytearray()
    out += sd.write_index(0)
    out += sd.write_index(0)
    out += sd.write_index(next_value)
    out += sd.write_index(len(name_indices))
    for idx in name_indices:
        out += sd.write_index(idx)
    return bytes(out)


def census(system_dir):
    """`(rows, stats)`: every `Enum` export scored against its owning class's text declaration."""
    from ue2pkg import Package, read_compact
    rows = []
    stats = collections.Counter()
    for fn in sorted(os.listdir(system_dir)):
        if not fn.endswith(".u"):
            continue
        pkg = Package(os.path.join(system_dir, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        texts = {}
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Enum":
                continue
            stats["enums"] += 1
            owner = class_owner(pkg, e)
            ename = pkg.name(e["name"])
            row = {"package": fn, "class": "", "enum": ename, "export": e["index"] + 1,
                   "owner_kind": "", "next": "", "count": "", "entries": "", "verdict": "", "rule": ""}
            raw = pkg.data[e["offset"]:e["offset"] + e["size"]]
            vals, off = [], 0
            try:
                while off < len(raw):
                    v, off = read_compact(raw, off)
                    vals.append(v)
            except (IndexError, ValueError) as exc:
                row["verdict"] = "bad-payload"
                row["rule"] = str(exc)[:40]
                rows.append(row)
                stats["bad_payload"] += 1
                continue
            if len(vals) < 4 or vals[0] != 0 or vals[1] != 0 or vals[3] != len(vals) - 4:
                row["verdict"] = "bad-header"
                row["rule"] = "vals=%s" % vals[:6]
                rows.append(row)
                stats["bad_header"] += 1
                continue
            shipped = [pkg.name(v) for v in vals[4:]]
            if any(s == "?" for s in shipped):
                row["verdict"] = "bad-entry"
                row["rule"] = "an entry index is out of the name table"
                rows.append(row)
                stats["bad_entry"] += 1
                continue
            row.update({"next": vals[2], "count": len(shipped), "entries": ",".join(shipped)})
            if owner is None:
                row["verdict"] = "no-owner"
                rows.append(row)
                stats["no_owner"] += 1
                continue
            cname = pkg.name(owner["name"])
            row["class"] = cname
            row["owner_kind"] = pkg.class_name_of(pkg.exports[e["outer"] - 1]) if 0 < e["outer"] <= len(pkg.exports) else ""
            if cname not in texts:
                texts[cname] = pkg.script_text(owner) or ""
            decls = parse_enum_decls(texts[cname])
            hit = next((d for d in decls if d["name"].lower() == ename.lower()), None)
            if hit is None:
                row["verdict"] = "no-decl"
                rows.append(row)
                stats["no_decl"] += 1
                continue
            if hit["problems"]:
                row["verdict"] = "parse-problem"
                row["rule"] = "; ".join(hit["problems"])[:80]
                rows.append(row)
                stats["parse_problem"] += 1
                continue
            if hit["entries"] == shipped:
                row["verdict"], row["rule"] = "agree", "exact"
                stats["agree"] += 1
                stats["exact"] += 1
            elif [x.lower() for x in hit["entries"]] == [x.lower() for x in shipped]:
                row["verdict"], row["rule"] = "agree", "case-folded"
                stats["agree"] += 1
                stats["case_folded"] += 1
            elif sorted(x.lower() for x in hit["entries"]) == sorted(x.lower() for x in shipped):
                row["verdict"], row["rule"] = "agree", "reordered"
                stats["agree"] += 1
                stats["reordered"] += 1
            else:
                row["verdict"], row["rule"] = "differ", "entries differ"
                stats["differ"] += 1
            rows.append(row)
    return rows, stats


def write_csv(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([r.get(c, "") for c in COLUMNS])
    return path


def check(path):
    """Drive the parser and the edit rule synthetically, then validate the committed CSV's verdicts."""
    base = ("class Probe extends Object;\r\n"
            "enum EMode\r\n{\r\n\tM_One, // first\r\n\tM_Two /* second */\r\n};\r\n"
            "var(Display) enum EInline { I_A, I_B } Mode;\r\n"
            "struct Holder\r\n{\r\n\tvar() enum EOwned { O_A } V;\r\n};\r\n"
            "Enum ECap { C_A };\r\n")
    decls = parse_enum_decls(base)
    got = {d["name"]: d["entries"] for d in decls}
    if got != {"EMode": ["M_One", "M_Two"], "EInline": ["I_A", "I_B"], "EOwned": ["O_A"], "ECap": ["C_A"]}:
        print("FAIL uscript-enums: synthetic declarations read %r" % (got,))
        return 1
    if any(d["problems"] for d in decls):
        print("FAIL uscript-enums: synthetic declarations carry a parse problem")
        return 1
    if len(enum_spans(base)) != 4:
        print("FAIL uscript-enums: synthetic class yields %d enum spans (want 4)" % len(enum_spans(base)))
        return 1
    edited = base.replace("\tM_Two /* second */", "\tM_Two, /* second */\r\n\tM_Three")
    if enum_edit_problem(base, edited) is not None:
        print("FAIL uscript-enums: an entry added to an existing enum was refused: %r"
              % enum_edit_problem(base, edited))
        return 1
    for bad, label in ((base + "enum ENew { N_A };\r\n", "adding"),
                       (base.replace("enum EMode\r\n{\r\n\tM_One, // first\r\n\tM_Two /* second */\r\n};\r\n", ""),
                        "removing")):
        if enum_edit_problem(base, bad) is None:
            print("FAIL uscript-enums: %s an enum declaration was not refused" % label)
            return 1
    # An inline `enum` a dropped `var` declares is allowed to go with its record; any other name is not.
    inline_gone = base.replace("var(Display) enum EInline { I_A, I_B } Mode;\r\n", "")
    if enum_edit_problem(base, inline_gone, allowed={"einline"}) is not None:
        print("FAIL uscript-enums: an allowed inline enum removal was refused: %r"
              % enum_edit_problem(base, inline_gone, allowed={"einline"}))
        return 1
    if enum_edit_problem(base, inline_gone, allowed={"other"}) is None:
        print("FAIL uscript-enums: an inline enum removal named by another var was allowed")
        return 1
    renamed = base.replace("enum EMode", "enum EModeRenamed")
    if enum_edit_problem(base, renamed) is not None:
        print("FAIL uscript-enums: renaming an enum declaration was refused: %r"
              % enum_edit_problem(base, renamed))
        return 1
    rm = enum_renames(base, renamed)
    if list(rm) != ["emode"] or rm["emode"]["name"] != "EModeRenamed":
        print("FAIL uscript-enums: enum_renames read %r" % (rm,))
        return 1
    if enum_renames(base, base.replace("\tM_One, // first\r\n\tM_Two", "\tM_Two")) != {}:
        print("FAIL uscript-enums: a rename that also changes the member list was read as rename")
        return 1
    if enum_renames(base, base.replace("enum ECap", "enum EMode")) != {}:
        print("FAIL uscript-enums: a rename colliding with an existing name was read as rename")
        return 1
    if enum_payload(7, [3, 4]) != bytes([0, 0, 7, 2, 3, 4]):
        print("FAIL uscript-enums: the payload encoder does not write [0][0][Next][count][entries]")
        return 1
    if not os.path.exists(path):
        print("FAIL uscript-enums: %s is missing" % path)
        return 1
    n, seen = 0, set()
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n += 1
            key = (row["package"], row["export"])
            if key in seen:
                print("FAIL uscript-enums: duplicate row for %s export %s" % key)
                return 1
            seen.add(key)
            ents = [x for x in row["entries"].split(",") if x] if row["entries"] else []
            if int(row["count"] or 0) != len(ents):
                print("FAIL uscript-enums: %s.%s count %s != %d entries"
                      % (row["package"], row["enum"], row["count"], len(ents)))
                return 1
            if row["verdict"] != "agree":
                print("FAIL uscript-enums: %s.%s carries verdict %r (%s)"
                      % (row["package"], row["enum"], row["verdict"], row["rule"]))
                return 1
            if row["rule"] not in ("exact", "case-folded", "reordered"):
                print("FAIL uscript-enums: %s.%s carries rule %r" % (row["package"], row["enum"], row["rule"]))
                return 1
    print("ok   uscript-enums: %d Enum export row(s) agree with their class text's declaration; the parser "
          "reads 4 synthetic declarations and the encoder writes [0][0][Next][count][entries]" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory to walk")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = os.path.join(args.out, "enum_exports.csv") if args.out else os.path.join(ROOT, "inventory", "enum_exports.csv")
    if args.check:
        if not os.path.isabs(path):
            path = os.path.join(ROOT, path)
        return check(path)
    if not args.census:
        print("FAIL uscript-enums: --census SYSTEM or --check is required")
        return 2
    rows, st = census(args.census)
    write_csv(path, rows)
    print("%d Enum export(s): %s; wrote %s"
          % (len(rows), ", ".join("%s %d" % (k, v) for k, v in sorted(st.items())), path))
    return 0 if st["enums"] == st["agree"] and not (st["bad_payload"] or st["bad_header"]
                                                     or st["bad_entry"] or st["no_owner"] or st["no_decl"]
                                                     or st["parse_problem"] or st["differ"]) else 1


if __name__ == "__main__":
    sys.exit(main())
