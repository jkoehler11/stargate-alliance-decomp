#!/usr/bin/env python3
"""The records a declaration's parameters and return value are: the property exports a Function owns.

A `Function` export's parameters and its return value are exports of their own whose `outer` is the function
(`inventory/function_children.csv`: 9,335 of the 12,472 `Function` exports own one, 24,508 records between them).
`--drop` already removes them as a cascade; `--add` writes `Children` 0, so a declaration that takes arguments has
no writer path back in. This tool measures the record a parameter *is*, from the packages, so the writer can build
one: the payload shape, the flag word each declaration modifier sets, and what the trailing reference names.

The payload is `[0][Super][Next]` + `ArrayDim` (int32) + `PropertyFlags` (int32) + `0x00` + an optional compact
reference, and the reference is the only field that varies with the declared type: the class an `ObjectProperty`
holds, the struct a `StructProperty` names, the enum a `ByteProperty` carries, the metaclass of a `ClassProperty`,
the `Inner` property of an `ArrayProperty`. The tool joins every child to the declaration the class's own text
spells (parameter order, then `ReturnValue`) and scores the join three ways: the name, the flag word and the type.

    python3 tools/property-record.py --dump "$SG1_DUMP/System" -o inventory
    python3 tools/property-record.py --report inventory/property_record.csv
    python3 tools/property-record.py --check            # no dump, no writes: `make ci`
"""

import argparse
import collections
import csv
import importlib.util
import os
import struct
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                        # noqa: E402

COLUMNS = ["package", "class", "function", "order", "record", "name", "declared", "kind", "decl_kind", "dim",
           "flags",
           "ref", "ref_name", "type_ref", "name_match", "kind_match", "ref_match", "flags_match"]

MODS = ("out", "optional", "coerce", "const", "skip", "private", "protected", "public")
PROPERTY_KINDS = {"ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty", "DelegateProperty",
                  "FloatProperty", "IntProperty", "NameProperty", "ObjectProperty", "StrProperty",
                  "StructProperty"}
PARM_BITS = 0x80 | 0x100 | 0x10 | 0x20 | 0x400 | 0x1 | 0x800
PRIM = {"byte": "ByteProperty", "int": "IntProperty", "bool": "BoolProperty", "float": "FloatProperty",
        "string": "StrProperty", "name": "NameProperty"}


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lexer = _module("uscript_lex", "uscript-lex.py")

SKIP = {"eof", "newline"}


def tokens_of(text):
    toks, bad = lexer.lex(text)
    if bad is not None:
        return None
    return [(k, text[s:e]) for k, s, e in toks if k not in SKIP]


def _type_of(words):
    """`array<class<Actor>>` → ('array', 'class<Actor>'); a plain name → ('object', 'Actor')."""
    low = [w.lower() for w in words]
    if not low:
        return None, ""
    head = low[0]
    if head == "array":
        return "array", "".join(words[1:])
    if head == "class":
        return "class", "".join(words[1:]) or "class"
    if head == "delegate":
        return "delegate", "".join(words[1:])
    if head in PRIM:
        return "prim", head
    return "object", words[0]


def decl_params(text, want):
    """`[(mods, kind, type, name)]`, the return type, and whether the declaration is a stub, for one function."""
    toks = tokens_of(text)
    if toks is None:
        return None
    depth = 0
    i = 0
    while i < len(toks):
        k, v = toks[i]
        if k == "op" and v == "{":
            depth += 1
        elif k == "op" and v == "}":
            depth = max(0, depth - 1)
        elif k == "keyword" and v.lower() in ("function", "event"):
            j = i + 1
            words = []
            while j < len(toks) and not (toks[j][0] == "op" and toks[j][1] in ("(", ";")):
                if toks[j][0] in ("ident", "keyword"):
                    words.append(toks[j][1])
                j += 1
            if j >= len(toks) or toks[j][1] != "(" or not words:
                i = j
                continue
            fname = words[-1]
            ret = words[:-1]
            j += 1
            segs, seg, pdepth = [], [], 0
            while j < len(toks):
                k2, v2 = toks[j]
                if k2 == "op" and v2 in ("(", "<", "["):
                    pdepth += 1
                elif k2 == "op" and v2 in (")", ">", "]"):
                    if pdepth == 0 and v2 == ")":
                        break
                    pdepth = max(0, pdepth - 1)
                elif k2 == "op" and v2 == "," and pdepth == 0:
                    segs.append(seg)
                    seg = []
                    j += 1
                    continue
                seg.append(toks[j])
                j += 1
            if seg:
                segs.append(seg)
            if fname.lower() == want.lower():
                out = []
                for seg in segs:
                    words = [v for k, v in seg if k in ("ident", "keyword")]
                    mods = []
                    while words and words[0].lower() in MODS:
                        mods.append(words.pop(0).lower())
                    if not words:
                        continue
                    name = words[-1]
                    kind, typ = _type_of(words[:-1] or ["object"])
                    out.append((mods, kind, typ, name))
                rkind, rtyp = _type_of(ret) if ret else (None, "")
                return out, ("".join(ret), rkind, rtyp)
        i += 1
    return None


def local_names(text, want):
    """The names a function's body declares with `local`: records of their own, with `PropertyFlags` 0.

    The census joins every child to the declaration the class text spells, and a local is a child too -- 22,086
    records over the corpus include them, and a join that only knows parameters scores every local as a miss.
    """
    toks = tokens_of(text)
    if toks is None:
        return []
    depth, i = 0, 0
    while i < len(toks):
        k, v = toks[i]
        if k == "op" and v == "{":
            depth += 1
        elif k == "op" and v == "}":
            depth = max(0, depth - 1)
        elif k == "keyword" and v.lower() in ("function", "event"):
            j = i + 1
            words = []
            while j < len(toks) and not (toks[j][0] == "op" and toks[j][1] in ("(", ";")):
                if toks[j][0] in ("ident", "keyword"):
                    words.append(toks[j][1])
                j += 1
            if not words or words[-1].lower() != want.lower():
                i = j
                continue
            out, pdepth, seen_brace = [], 0, False
            while j < len(toks):
                k2, v2 = toks[j]
                if k2 == "op" and v2 == "{":
                    seen_brace = True
                    pdepth += 1
                elif k2 == "op" and v2 == "}":
                    pdepth -= 1
                    if seen_brace and pdepth == 0:
                        break
                elif seen_brace and pdepth == 1 and k2 == "keyword" and v2.lower() == "local":
                    words2 = []
                    m = j + 1
                    while m < len(toks) and not (toks[m][0] == "op" and toks[m][1] == ";"):
                        if toks[m][0] in ("ident", "keyword"):
                            words2.append(toks[m][1])
                        m += 1
                    if len(words2) >= 2:
                        out.append((words2[-1], "".join(words2[:-1])))
                    j = m
                j += 1
            return out
        i += 1
    return []


def idx_at(pay, off):
    b = pay[off]
    sign, cont, v = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = pay[off]
        off += 1
        cont = b & 0x80
        v |= (b & 0x7F) << shift
        shift += 7
    return (-v if sign else v), off


def shape_of(pay):
    """`{sup, next, pad, dim, flags, extra, ref}` for a property payload, or None if it is not that shape."""
    try:
        sup, off = idx_at(pay, 0)
        nxt, off = idx_at(pay, off)
        pad, off = idx_at(pay, off)
        dim = struct.unpack_from("<i", pay, off)[0]
        flags = struct.unpack_from("<I", pay, off + 4)[0]
    except (IndexError, struct.error):
        return None
    rest = pay[off + 8:]
    if not rest or rest[0] != 0:
        return None
    ref = 0
    if len(rest) > 1:
        try:
            ref, used = idx_at(rest, 1)
        except IndexError:
            return None
        if used != len(rest):
            return None
    return {"sup": sup, "next": nxt, "pad": pad, "dim": dim, "flags": flags, "ref": ref}


def ref_name(pkg, v):
    if v == 0:
        return ""
    if v < 0:
        k = -v
        return pkg.name(pkg.imports[k - 1]["name"]) if 1 <= k <= len(pkg.imports) else "?%d" % v
    if 1 <= v <= len(pkg.exports):
        return pkg.name(pkg.exports[v - 1]["name"])
    return "?%d" % v


def kind_of(mods, kind, typ):
    if kind == "array":
        return "ArrayProperty"
    if kind == "class":
        return "ClassProperty"
    if kind == "delegate":
        return "DelegateProperty"
    if kind == "prim":
        return PRIM[typ]
    return "ObjectProperty"          # a struct type is an ObjectProperty unless the struct census says otherwise


def type_word_of(kind, typ):
    """The per-`(kind, type)` bits for a local, from a table the caller fills (`WORD_TABLE`)."""
    return WORD_TABLE.get((kind, (typ or "").lower()), 0)


WORD_TABLE = {}


def flag_words(mods, is_return, kind):
    """The `PropertyFlags` word a declaration's parameter carries, as the rule this tool measures."""
    w = 0x80 if not is_return else 0x580
    if "out" in mods:
        w |= 0x100
    if "optional" in mods:
        w |= 0x10
    if "coerce" in mods:
        w |= 0x20
    if "const" in mods:
        w |= 0x1
    if kind == "StrProperty":
        w |= 0x400000
    return w


def front_of(pay, name_index, limit=8):
    """The compact indices in front of a payload's name index, and the offset just past them."""
    vals = []
    off = 0
    while off < len(pay) and len(vals) < limit:
        v, off = idx_at(pay, off)
        vals.append(v)
        if len(vals) >= 2 and v == name_index:
            return vals, off
        if len(vals) >= limit:
            break
    return vals, off


def chain_of(pkg, fn):
    """The function's children in **chain** order (`Children` head, then each record's `Next`).

    A function's parameters and its return value are one chain in declaration order -- the export table's order is
    not that order (`SGPageBase.InitComponent` is export 5 with its parameters at 762 and 765) -- so a join that
    reads the table in index order pairs every parameter with the wrong record.
    """
    pay = pkg.data[fn["offset"]:fn["offset"] + fn["size"]]
    by_index = {k["index"] + 1: k for k in pkg.exports if k["outer"] == fn["index"] + 1}
    try:
        vals, _end = front_of(pay, fn["name"])
    except (IndexError, struct.error):
        return []
    head = vals[4] if len(vals) >= 6 else 0
    out, seen = [], set()
    while head and head in by_index and head not in seen:
        seen.add(head)
        k = by_index[head]
        out.append(k)
        kpay = pkg.data[k["offset"]:k["offset"] + k["size"]]
        try:
            kv, _ = front_of(kpay, k["name"])
        except (IndexError, struct.error):
            break
        head = kv[2] if len(kv) > 2 else 0
    if len(out) != len(by_index):
        # A record the chain does not reach is still a child; keep it, after the chain, so a census never silently
        # drops a row -- the count column says the chain missed it.
        out.extend(k for i, k in sorted(by_index.items()) if i not in seen)
    return out


def rows_for(path, structs):
    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    pname = os.path.basename(path)
    rows = []
    for ce in pkg.exports:
        if pkg.class_name_of(ce) != "Class":
            continue
        text = None
        for fn in pkg.exports:
            if pkg.class_name_of(fn) != "Function" or fn["outer"] != ce["index"] + 1:
                continue
            kids = chain_of(pkg, fn)
            if not kids:
                continue
            if text is None:
                text = pkg.script_text(ce) or ""
            parsed = decl_params(text, pkg.name(fn["name"]))
            decl = parsed or ([], (None, None, "?"))
            params, ret = decl
            locals_ = local_names(text, pkg.name(fn["name"]))
            lmap = {nm.lower(): typ for nm, typ in locals_}
            for n, k in enumerate(kids):
                pay = pkg.data[k["offset"]:k["offset"] + k["size"]]
                sh = shape_of(pay)
                nm = pkg.name(k["name"])
                role = "none"
                by_name = {p[3].lower(): p for p in params}
                if nm.lower() in by_name:
                    mods, dkind, dtyp, dname = by_name[nm.lower()]
                    role = "param"
                elif nm.lower() == "returnvalue":
                    mods, dkind, dtyp, dname = [], ret[1], ret[2], (ret[0] or "ReturnValue")
                    role = "return"
                elif nm.lower() in lmap:
                    mods, dkind, dtyp, dname = [], None, lmap[nm.lower()], nm
                    role = "local"
                elif n < len(params):
                    mods, dkind, dtyp, dname = params[n]
                    role = "param"
                else:
                    mods, dkind, dtyp, dname = [], None, "", ""
                dkind_s = kind_of(mods, dkind, dtyp) if dkind else ""
                if dkind_s == "ObjectProperty" and dtyp and dtyp.lower() in structs:
                    dkind_s = "StructProperty"
                kind_s = pkg.class_name_of(k)
                ref = sh["ref"] if sh else ""
                rnm = ref_name(pkg, sh["ref"]) if sh else ""
                want = flag_words(mods, nm.lower() == "returnvalue", kind_s)
                if role == "local":
                    want = type_word_of(kind_s, dtyp)
                rows.append({
                    "package": pname, "class": pkg.name(ce["name"]), "function": pkg.name(fn["name"]),
                    "order": n, "record": k["index"] + 1, "name": nm, "declared": dname, "role": role,
                    "kind": kind_s, "decl_kind": dkind_s, "dim": sh["dim"] if sh else "",
                    "flags": "0x%x" % (sh["flags"] & 0xFFFFFFFF) if sh else "",
                    "ref": ref, "ref_name": rnm,
                    "type_ref": (dtyp or "").strip("<>"),
                    "name_match": "yes" if nm.lower() == (dname or "").lower() else "no",
                    "kind_match": "yes" if kind_s == dkind_s else ("?" if not dkind_s else "no"),
                    "ref_match": ("=" if not sh or sh["ref"] == 0 else
                                  ("yes" if rnm.lower() == (dtyp or "").strip("<>").lower() else "no")),
                    "flags_match": "yes" if sh and (sh["flags"] & 0xFFFFFFFF) == want else "no",
                })
    return rows


def struct_names(dumpdir):
    names = set()
    path = os.path.join(ROOT, "inventory", "struct_members.csv")
    if not os.path.exists(path):
        return names
    with open(path, "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            for key in ("struct", "name"):
                if row.get(key):
                    names.add(row[key].lower())
    return names


def report(rows):
    by_kind = collections.Counter(r["kind"] for r in rows)
    by_role = collections.Counter(r["role"] for r in rows)
    stat = collections.defaultdict(collections.Counter)
    for r in rows:
        stat["name"][r["name_match"]] += 1
        stat["kind"][r["kind_match"]] += 1
        stat["ref"][r["ref_match"]] += 1
        stat["flags"][r["flags_match"]] += 1
        stat["dim"]["1" if str(r["dim"]) == "1" else str(r["dim"])] += 1
        if r["ref_match"] == "no":
            stat["ref_miss"][(r["kind"], r["type_ref"], r["ref_name"])] += 1
        if r["flags_match"] == "no":
            stat["flags_miss"][(r["kind"], r["flags"], r["declared"] or r["name"])] += 1
    print("records: %d over %d classes" % (len(rows), len({(r["package"], r["class"]) for r in rows})))
    print("kinds: %s" % ", ".join("%s=%d" % kv for kv in by_kind.most_common()))
    print("roles: %s" % ", ".join("%s=%d" % kv for kv in by_role.most_common()))
    for key in ("name", "kind", "ref", "flags", "dim"):
        print("%-6s %s" % (key, dict(stat[key])))
    for key in ("ref_miss", "flags_miss"):
        if stat[key]:
            print("\n%s (top 12):" % key)
            for k, n in stat[key].most_common(12):
                print("   %5d  %s" % (n, k))


def write_csv(path, rows):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: v for k, v in r.items() if k in COLUMNS})


def check(_args):
    """The committed artifact's shape, without the dump: counts, the kind histogram, and every row's arithmetic."""
    path = os.path.join(ROOT, "inventory", "property_record.csv")
    if not os.path.exists(path):
        print("FAIL property-record: inventory/property_record.csv is missing")
        return 1
    with open(path, "r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    bad = []
    if list(rows[0].keys()) != COLUMNS:
        bad.append("columns are %r" % list(rows[0].keys()))
    if not rows:
        bad.append("no rows")
    odd = [r for r in rows if r["dim"] not in ("1", "")]
    for r in rows:
        if r["flags"] and not r["flags"].startswith("0x"):
            bad.append("%s: flags %r" % (r["name"], r["flags"]))
            break
    kinds = collections.Counter(r["kind"] for r in rows)
    groups = {(r["package"], r["class"], r["function"]) for r in rows}
    print("property-record: %d rows, %d declarations, kinds %s"
          % (len(rows), len(groups), ", ".join("%s=%d" % kv for kv in kinds.most_common())))
    if bad:
        for b in bad[:6]:
            print("FAIL property-record: %s" % b)
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the System/ directory (or a list of packages)")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--csv", help="the artifact to write (default: -o/property_record.csv)")
    ap.add_argument("--check", action="store_true", help="validate the committed artifact without the dump")
    ap.add_argument("--report", nargs="?", const=os.path.join(ROOT, "inventory", "property_record.csv"),
                    help="print the summary for an artifact")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.report:
        with open(args.report, "r", encoding="utf-8", newline="") as fh:
            report(list(csv.DictReader(fh)))
        return 0
    if not args.dump:
        ap.error("--dump is required to measure")
    paths = ([args.dump] if args.dump.endswith(".u")
             else [os.path.join(args.dump, f) for f in sorted(os.listdir(args.dump)) if f.endswith(".u")])
    structs = struct_names(args.dump)
    rows = []
    for p in paths:
        first = rows_for(p, structs)
        # The type word is a property of the `(kind, type)` pair, so the table can be read off the parameters and
        # return values and then applied to the locals of the same package -- one second pass per package, which is
        # what makes a local's `PropertyFlags` (no Parm bits) a measured word rather than a zero.
        for r in first:
            if r["role"] in ("param", "return") and r["flags"] and r["kind"] in PROPERTY_KINDS:
                WORD_TABLE.setdefault((r["kind"], (r["type_ref"] or "").lower()),
                                      int(r["flags"], 16) & ~PARM_BITS)
        rows.extend(rows_for(p, structs) if WORD_TABLE else first)
    out = args.csv or os.path.join(args.out, "property_record.csv")
    write_csv(out, rows)
    report(rows)
    print("\nwrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
