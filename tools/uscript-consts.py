#!/usr/bin/env python3
"""A class text's `const` declaration and the `Const` export payload the compiler writes for it.

The compile loop edits a class's source text; a `const NAME = VALUE;` declaration changes an export record
in the package (the `Const` export its owning class carries), so the writer needs the rule that turns the
declaration into that record's payload. A const is also **substituted at its site** by the compiler, which
is what makes a value change move function bodies too (`docs/COMPILE.md`).

The payload format was measured over all 368 `Const` exports of the 18 packages (`--census`,
`inventory/const_exports.csv`):

    [0] [0] [Next] [length] <raw right-hand side text> [NUL]

* `Next` is the third compact value: an export index in the owning class's member chain or 0, the same
  `Next` slot the property/Enum fronts carry.
* `length` is a compact index counting the trailing NUL, and the bytes are the declaration's **raw**
  right-hand side between `=` and `;` -- verbatim, so `const QBTN_Ok=1;` carries `1` and
  `const RF_Public       = 0x00000004;` carries ` 0x00000004` (a leading space).
* The declaration is read the way the compiler read the class text: comments and the inactive
  `#ifdef` arms blanked (`header-run.py`'s `compiler_text`), so `GUI.MenuItemOverlay`'s eight
  commented-out constants and `Engine.PlayerInput`'s `MAX_BUTTONBINDINGS` inside an `#ifdefPC` arm are
  not declarations. The 368 active declarations correspond one-to-one with the 368 exports and the
  payload text equals the declaration's right-hand side on **368 of 368**.

A value the front end cannot substitute as a literal (an expression) is refused by name: the emitter's
own const table (`uscript-emit.py`'s `_consts_of`) reads only a number, a quoted string or a
`vect(...)`/`rot(...)` constructor, so a value it never folds would leave every body using the const
compiled with the old bytes.

    python3 tools/uscript-consts.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-consts.py --check        # dump-free, writes nothing: `make ci`

`--check` drives the parser, the payload encoder and the edit rule on synthetic classes and validates
the committed CSV's shape and verdicts.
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


_CONST_RE = re.compile(r"(?im)^[ \t]*const[ \t]+(\w+)[ \t]*=([^;\r\n]*);")
_VECT_RE = re.compile(r"(?is)^(vect|rot)\s*\(([^()]*)\)$")
COLUMNS = ["package", "class", "const", "export", "owner_kind", "next", "value_len", "payload_len",
           "verdict", "rule"]


def parse_const_decls(text):
    """`[{"name", "value", "start", "end"}]` for every active `const NAME = RHS;` in `text`.

    `compiler_text` blanks comments and the inactive arms in place, so every offset is kept and `value` is
    the declaration's raw right-hand side between `=` and `;` -- the bytes the `Const` export's string
    carries (`368 of 368` over the 18 packages).
    """
    hr = _module("header_run", "header-run.py")
    masked = hr.compiler_text(text)
    out = []
    for m in _CONST_RE.finditer(masked):
        out.append({"name": m.group(1), "value": text[m.start(2):m.end(2)],
                    "start": m.start(), "end": m.end()})
    return out


def const_spans(text):
    """`[(start, end)]` for every const declaration: the region the change loop compiles as a payload."""
    return [(d["start"], d["end"]) for d in parse_const_decls(text)]


def literal_kind(value):
    """`number`, `quoted` or `vector` for a value the emitter substitutes at its site, else None.

    Mirrors `uscript-emit.py`'s `_const_kind` / `_const_expr`: a number (hex, float, `f` suffix, sign), a
    quoted string or a `vect(...)`/`rot(...)` constructor. A const written as any other expression is left
    unresolved by the emitter, so a value edit to one would leave bodies on the old bytes.
    """
    v = (value or "").strip()
    if not v:
        return None
    if len(v) > 1 and v[0] == v[-1] and v[0] in ("'", '"'):
        return "quoted"
    t = v.lower()
    if t[:1] in ("+", "-"):
        t = t[1:]
    if t:
        try:
            if t.startswith("0x"):
                int(t, 16)
            elif "." in t or "e" in t or t.endswith("f"):
                float(t.rstrip("f"))
            else:
                int(t)
            return "number"
        except ValueError:
            pass
    m = _VECT_RE.match(v)
    if m:
        parts = [x.strip() for x in m.group(2).split(",")]
        if len(parts) == 3 and all(literal_kind(x) == "number" for x in parts):
            return "vector"
    return None


def const_payload(next_value, value):
    """The `Const` export payload: `[0][0][Next][length] <raw RHS> [NUL]`."""
    sd = _module("uscript_dis", "uscript-dis.py")
    raw = value.encode("latin1")
    out = bytearray()
    out += sd.write_index(0)
    out += sd.write_index(0)
    out += sd.write_index(next_value)
    out += sd.write_index(len(raw) + 1)
    out += raw
    out += b"\x00"
    return bytes(out)


def const_edit_problem(old, new, allowed=()):
    """`None` when the edit only changes const values (to literals), else why it is refused.

    An added or removed const declaration is a record-set edit (`--add`/`--drop`'s job), not a value edit;
    a changed value must be a literal the emitter substitutes (`literal_kind`). The declarations' text
    spans are masked out of `uncompiled_edit_problem`'s bodyless comparison by the caller, so a change
    that also rewrote the declaration's spacing is judged here and not as "text outside a body".
    """
    o_all = parse_const_decls(old)
    n_all = parse_const_decls(new)
    o_map, n_map = {}, {}
    for d in o_all:
        o_map.setdefault(d["name"].lower(), d)
    for d in n_all:
        n_map.setdefault(d["name"].lower(), d)
    allow = {str(a).lower() for a in (allowed or ())}
    for nm in sorted(set(n_map) - set(o_map)):
        if ("const:" + nm) in allow:
            continue
        return ("the edit adds a const declaration `%s`; a declaration's record is written by --add, not "
                "by a value edit (docs/COMPILE.md)" % n_map[nm]["name"])
    for nm in sorted(set(o_map) - set(n_map)):
        if ("const:" + nm) in allow:
            continue
        return ("the edit removes a const declaration `%s`; a declaration's record is cut by --drop, not "
                "by a value edit (docs/COMPILE.md)" % o_map[nm]["name"])
    for nm in sorted(set(o_map) & set(n_map)):
        if o_map[nm]["value"] == n_map[nm]["value"]:
            continue
        if literal_kind(n_map[nm]["value"]) is None:
            return ("the edit gives `const %s` a value that is not a literal the front end substitutes "
                    "(a number, a quoted string or a vect/rot constructor); refused by name "
                    "(docs/COMPILE.md)" % n_map[nm]["name"])
    return None


def owner_class(pkg, export):
    """The nearest `Class` export on `export`'s Outer chain, or None."""
    o = export["outer"]
    for _ in range(8):
        if o <= 0:
            return None
        ne = pkg.exports[o - 1]
        if pkg.class_name_of(ne) == "Class":
            return ne
        o = ne["outer"]
    return None


def census(system_dir):
    """`(rows, stats)`: every `Const` export scored against its owning class's text declaration."""
    from ue2pkg import Package, read_compact
    hr = _module("header_run", "header-run.py")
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
            if pkg.class_name_of(e) != "Const":
                continue
            stats["consts"] += 1
            owner = owner_class(pkg, e)
            cname = pkg.name(owner["name"]) if owner is not None else ""
            ename = pkg.name(e["name"])
            row = {"package": fn, "class": cname, "const": ename, "export": e["index"] + 1,
                   "owner_kind": "", "next": "", "value_len": "", "payload_len": e["size"],
                   "verdict": "", "rule": ""}
            raw = pkg.data[e["offset"]:e["offset"] + e["size"]]
            try:
                if len(raw) < 5 or raw[0] != 0 or raw[1] != 0:
                    raise ValueError("front is not [0][0]")
                nxt, off = read_compact(raw, 2)
                ln, off2 = read_compact(raw, off)
                if ln < 1 or off2 + ln != len(raw) or raw[-1] != 0:
                    raise ValueError("the string length does not end on the payload's last byte")
                text = raw[off2:off2 + ln - 1].decode("latin1")
            except (IndexError, ValueError) as exc:
                row["verdict"], row["rule"] = "bad-payload", str(exc)[:60]
                rows.append(row)
                stats["bad_payload"] += 1
                continue
            row["next"], row["value_len"] = nxt, len(text)
            if owner is not None:
                outer = e["outer"]
                if 0 < outer <= len(pkg.exports):
                    row["owner_kind"] = pkg.class_name_of(pkg.exports[outer - 1])
            if owner is None:
                row["verdict"], row["rule"] = "no-owner", ""
                rows.append(row)
                stats["no_owner"] += 1
                continue
            if cname not in texts:
                texts[cname] = hr.compiler_text(pkg.script_text(owner) or "")
            decls = {d["name"].lower(): d["value"] for d in parse_const_decls(texts[cname])}
            if ename.lower() not in decls:
                row["verdict"], row["rule"] = "no-decl", ""
                rows.append(row)
                stats["no_decl"] += 1
                continue
            if decls[ename.lower()] == text:
                row["verdict"], row["rule"] = "agree", "exact"
                stats["agree"] += 1
            else:
                row["verdict"], row["rule"] = "differ", "the payload text is not the declared RHS"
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
    """Drive the parser and edit rule synthetically, then validate the committed CSV's verdicts."""
    base = ("class Probe extends Object;\r\n"
            "const A = 5;\r\n"
            "/* const B = 6; */\r\n"
            "#ifdefPS2\r\nconst C = 7;\r\n#endif\r\n"
            "#ifdefXBox\r\nconst D = 0x10;\r\n#endif\r\n"
            "const Q=1;\r\n"
            "var int Count[A];\r\n")
    got = [(d["name"], d["value"]) for d in parse_const_decls(base)]
    if got != [("A", " 5"), ("D", " 0x10"), ("Q", "1")]:
        print("FAIL uscript-consts: synthetic declarations read %r" % (got,))
        return 1
    if len(const_spans(base)) != 3:
        print("FAIL uscript-consts: synthetic class yields %d const spans (want 3)" % len(const_spans(base)))
        return 1
    for val, kind in ((" 300", "number"), (" 0x00080000", "number"), (" -18000.0", "number"),
                      (" 0.05f", "number"), (" 'Searching'", "quoted"), (' "Tim"', "quoted"),
                      (" vect(1,2,3)", "vector"), (" 5 + 1", None), (" Foo", None)):
        if literal_kind(val) != kind:
            print("FAIL uscript-consts: literal_kind(%r) = %r, want %r" % (val, literal_kind(val), kind))
            return 1
    ok_edit = base.replace("const A = 5;", "const A = 300;")
    if const_edit_problem(base, ok_edit) is not None:
        print("FAIL uscript-consts: a const value change was refused: %r" % const_edit_problem(base, ok_edit))
        return 1
    expr_edit = base.replace("const A = 5;", "const A = 5 + 1;")
    if const_edit_problem(base, expr_edit) is None:
        print("FAIL uscript-consts: an expression-valued const edit was allowed")
        return 1
    if const_edit_problem(base, base + "const E = 9;\r\n") is None:
        print("FAIL uscript-consts: adding a const declaration was allowed")
        return 1
    if const_edit_problem(base, base.replace("const A = 5;\r\n", "")) is None:
        print("FAIL uscript-consts: removing a const declaration was allowed")
        return 1
    if const_edit_problem(base, base + "const E = 9;\r\n", allowed=("const:E",)) is not None:
        print("FAIL uscript-consts: an allowed `const:E` add was refused: %r"
              % const_edit_problem(base, base + "const E = 9;\r\n", allowed=("const:E",)))
        return 1
    if const_edit_problem(base, base.replace("const A = 5;\r\n", ""), allowed=("const:A",)) is not None:
        print("FAIL uscript-consts: an allowed `const:A` removal was refused")
        return 1

    if const_payload(5, " 300") != bytes([0, 0, 5, 5]) + b" 300\x00":
        print("FAIL uscript-consts: the payload encoder does not write [0][0][Next][len]text[NUL]")
        return 1
    if not os.path.exists(path):
        print("FAIL uscript-consts: %s is missing" % path)
        return 1
    sd = _module("uscript_dis", "uscript-dis.py")
    n, seen = 0, set()
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n += 1
            key = (row["package"], row["export"])
            if key in seen:
                print("FAIL uscript-consts: duplicate row for %s export %s" % key)
                return 1
            seen.add(key)
            if row["verdict"] != "agree" or row["rule"] != "exact":
                print("FAIL uscript-consts: %s.%s carries verdict %r (%s)"
                      % (row["package"], row["const"], row["verdict"], row["rule"]))
                return 1
            vl, pl, nxt = int(row["value_len"] or 0), int(row["payload_len"] or 0), int(row["next"] or 0)
            want = (len(sd.write_index(0)) * 2 + len(sd.write_index(nxt))
                    + len(sd.write_index(vl + 1)) + vl + 1)
            if pl != want:
                print("FAIL uscript-consts: %s.%s payload_len %d != [0][0][Next][len]text[NUL] %d"
                      % (row["package"], row["const"], pl, want))
                return 1
    print("ok   uscript-consts: %d Const export row(s) agree with their class text's declaration; the "
          "parser reads 3 synthetic declarations and the encoder writes [0][0][Next][len]text[NUL]" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory to walk")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = os.path.join(args.out, "const_exports.csv") if args.out else os.path.join(ROOT, "inventory", "const_exports.csv")
    if args.check:
        if not os.path.isabs(path):
            path = os.path.join(ROOT, path)
        return check(path)
    if not args.census:
        print("FAIL uscript-consts: --census SYSTEM or --check is required")
        return 2
    rows, st = census(args.census)
    write_csv(path, rows)
    print("%d Const export(s): %s; wrote %s"
          % (len(rows), ", ".join("%s %d" % (k, v) for k, v in sorted(st.items())), path))
    return 0 if (st["consts"] == st["agree"] and not (st["bad_payload"] or st["no_owner"]
                                                      or st["no_decl"] or st["differ"])) else 1


if __name__ == "__main__":
    sys.exit(main())
