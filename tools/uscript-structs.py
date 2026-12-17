#!/usr/bin/env python3
"""A class text's `struct` declaration and the `Struct` export records the compiler writes for it.

The compile loop edits a class's source text; a `struct NAME { var ...; }` block changes exports in the
package (its `Struct` export, its modifier word, and one property record per declared member), so the
writer needs the rule that turns the declaration into those records. This tool holds both halves:
`parse_struct_decls()` reads the class text's struct blocks (a top-level block, one written inline on a
`var` line, the `native`/`export`/`init` words that precede the name, an `extends` base, and each
member's declaration parsed by the same `uscript-vars.parse_class_vars` the class-level `var` rule uses)
from the compiler's active arms with comments and strings blanked, and `struct_flags_word()` is the
`StructFlags` dword rule.

The corpus rule was measured over all 178 `Struct` exports of the 18 packages (`--census`,
`inventory/struct_exports.csv`):

* the Struct export's payload is a **six-value front** `[0][Super][Next][0][Children][FriendlyName]` --
  `Children` is a child export on 178 of 178 and `FriendlyName` is the export's own name -- followed by a
  **16-byte tail**: a little-endian `StructFlags` dword and 12 zero bytes;
* `StructFlags` is the OR of the declaration's modifier bits: `native` 0x1, `export` 0x2, `init` 0x8
  (178 of 178 struct exports agree; the corpus spells only `()`, `native`, `native export` and
  `native init`);
* a struct's members are property records whose **outer is the Struct export**, one per declared name,
  and their `PropertyFlags`/Category/editable bit follow the same rule as a class-level `var`
  (`uscript-vars.py`): the declaration's modifiers OR the type's word OR `0x1` exactly when it carries a
  Category, whose name index is the **struct's own name** for `var()` and the spelled name for
  `var(X)` (854 declared members: 0 missing modifier bits, 0 editable-bit disagreements, every declared
  Category agreeing with the record's category index);
* the member's record kind is `property_kind()`'s answer for its declared type (the same function
  `tools/uscript-package.py` writes a parameter/local record from);
* a **`StructProperty` type word** is `0x400000` exactly when the struct's own or nested members
  declare a `string` or an `array<...>`, 0 otherwise, and the rule is scored over the 1,006
  class-level records (`--type-words`, `inventory/struct_type_words.csv`): **1,006 of 1,006** agree,
  inline structs included (`BeaconInfo`, `STest`). The writer reads the same `struct_type_word` in
  `tools/uscript-package.py`, so the census and the record it writes cannot drift.

    python3 tools/uscript-structs.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-structs.py --type-words -o inventory
    python3 tools/uscript-structs.py --check        # dump-free, writes nothing: `make ci`

`--check` drives the parser and the edit rule on synthetic classes and validates the committed CSV's
shape and verdicts.
"""

import argparse
import collections
import csv
import importlib.util
import os
import re
import struct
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


def _uv():
    return _module("uscript_vars", "uscript-vars.py")


# The `StructFlags` bits a struct declaration's modifier words set, fitted over the 178 `Struct` exports.
STRUCT_MOD_BITS = {"native": 0x1, "export": 0x2, "init": 0x8}
STRUCT_MOD_WORDS = set(STRUCT_MOD_BITS)
COLUMNS = ["package", "class", "struct", "export", "decl", "mods", "flags", "flags_rule", "base", "members",
           "records", "member_set", "kind_agree", "cat_agree", "cat_total", "missing_bits", "editable_bad",
           "dim_total", "dim_ok", "verdict"]

# `struct`, the modifier words before the name, the name, an optional `extends <Base>`, then the block's `{`.
# The text is already comment/string-blanked and arm-filtered, so a commented `struct` never matches and a
# comment between the name and `{` (xProcMesh's `struct ProcMeshVertex // struct reordering breaks this`) does not
# hide the block.
_STRUCT_RE = re.compile(r"\bstruct\s+((?:[A-Za-z_]\w*\s+)*?)([A-Za-z_]\w*)\s*(?:extends\s+([A-Za-z_]\w*)\s*)?\{",
                        re.I)


def parse_struct_decls(text):
    """`[{"name", "mods", "base", "start", "end", "members", "problems"}]` for every `struct` block in `text`.

    Positions are in `text`'s own characters: the compiler text blanks comments, strings and inactive `#ifdef`
    arms in place, so every offset is kept. `mods` is the sorted tuple of modifier words before the name
    (`native`, `export`, `init`), `members` are the block's own `var` declarations in declaration order
    (`uscript-vars.parse_class_vars` over the block's body, so a member's modifiers, `var(X)` category, `[n]`
    dimension and inline `enum`/`struct` read exactly as a class-level `var`), and the span covers `struct`
    through the closing `}`.
    """
    uv = _uv()
    masked = uv.active_arms(text)
    masked, _depth = uv._masked_depth(masked, masked=masked)
    out = []
    for m in _STRUCT_RE.finditer(masked):
        mods = tuple(sorted(w.lower() for w in m.group(1).split()))
        i, depth = m.end() - 1, 0
        while i < len(masked):
            c = masked[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if depth != 0:
            out.append({"name": m.group(2), "mods": mods, "base": m.group(3), "start": m.start(),
                        "end": len(masked), "members": [], "problems": ["unterminated struct block"]})
            continue
        body_start, body_end = m.end(), i
        decls, probs = uv.parse_class_vars(masked[body_start:body_end])
        members = []
        for d in decls:
            d = dict(d)
            s, e = d["span"]
            d["span"] = (body_start + s, body_start + e)
            d["raw"] = text[d["span"][0]:d["span"][1]]
            members.append(d)
        out.append({"name": m.group(2), "mods": mods, "base": m.group(3), "start": m.start(),
                    "end": i + 1, "body_start": body_start, "body_end": body_end,
                    "members": members, "problems": list(probs)})
    return out


def struct_spans(text):
    """`[(start, end)]` for every struct block: the region the change loop compiles as a `Struct` export.

    The span ends on the block's closing `}` plus its terminating `;` when one follows: a declaration the
    change loop drops (`--drop PACKAGE/CLASS.struct:NAME`) takes the `;` with the block, so the gate's
    outside-a-body comparison must not see the semicolon left over as a changed token (the rule `enum_spans`
    carries for an `Enum`).
    """
    out = []
    for d in parse_struct_decls(text):
        e = d["end"]
        if text.startswith(";", e):
            e += 1
        out.append((d["start"], e))
    return out


def _drop_inline_structs(decls):
    """`decls` without a nested inline `struct` the parser also lists as a top-level declaration.

    `parse_struct_decls` returns a member's inline `struct N { ... }` as a declaration of its own; it is the
    member's type (an export the member add/remove writes or cuts), not a struct declaration the edit adds.
    A declaration whose `start` lies inside another declaration's member span is dropped.
    """
    out = []
    for d in decls:
        inside = False
        for o in decls:
            if o is d:
                continue
            for m in o.get("members", ()):
                sp = m.get("span")
                il = m.get("inline") or {}
                if sp and il.get("kind") == "struct" and il.get("name", "").lower() == d["name"].lower() \
                        and sp[0] <= d["start"] <= sp[1]:
                    inside = True
                    break
            if inside:
                break
        if not inside:
            out.append(d)
    return out


def struct_flags_word(mods):
    """The `StructFlags` dword a declaration's modifier words set (`native` 0x1, `export` 0x2, `init` 0x8)."""
    out = 0
    for m in mods or ():
        out |= STRUCT_MOD_BITS.get(m, 0)
    return out


def struct_renames(old, new):
    """`{old_name_lower: new_decl}` for struct declarations the edit *renames* at their own position.

    Positional and conservative like `uscript-enums.enum_renames`: the two texts must declare the same number
    of structs, only unmatched names may differ, a new name may not collide with a name the old text used, and
    the member name set must be the same (a rename with member modifier edits is the same rename; a member
    added or removed is not). A struct's name is also the `var()` Category its members carry, so the rename
    rewrites that name index too (`tools/uscript-package.py`).
    """
    olds, news = parse_struct_decls(old), parse_struct_decls(new)
    if len(olds) != len(news):
        return {}
    out = {}
    old_names = {d["name"].lower() for d in olds}
    for a, b in zip(olds, news):
        if a["name"].lower() == b["name"].lower():
            continue
        if b["name"].lower() in old_names:
            return {}
        am = {m["name"].lower() for m in a["members"]}
        bm = {m["name"].lower() for m in b["members"]}
        if am != bm:
            return {}
        out[a["name"].lower()] = b
    unchanged = sum(1 for a, b in zip(olds, news) if a["name"].lower() == b["name"].lower())
    if len(old_names) - len(out) != unchanged:
        return {}
    return out


def struct_edit_problem(old, new, renames=None, allowed=()):
    """`None` when `new` changes only struct modifiers and existing members' modifiers/category; else why.

    The change loop compiles a struct's modifier words into its `StructFlags` dword, an `extends` base change
    into its export's `Super` value (the record's `super` and the front's slot 1, resolved by name against the
    package's `Struct` exports and imports by `tools/uscript-package.py`), and a member's modifiers or
    `var(X)` category into that member's property record. A member the edit **adds or removes** is a record
    of its own (the `Struct` export's `Children` chain holds one property record per member): the writer
    appends one at its declaration position or cuts one through the middle-drop renumber
    (`tools/uscript-package.py`), so the member set compiles too -- a member that declares its own inline
    `enum` is an `Enum` export the writer builds beside the member record or cuts with it, and so is an
    inline `struct` (a `Struct` export with its own member records). The struct's own name is still a rename
    written by the writer's rename rule; a **primitive member type change** (`int` -> `float`,
    `string` -> `name`, ...) compiles through the `uscript-vars.prim_type_edit` rule and any other type
    change is refused by name; and a modifier word whose bit the measured table does not carry is refused by
    name rather than written with a guessed word.
    """
    uv = _uv()
    try:
        olds, news = parse_struct_decls(old), parse_struct_decls(new)
        olds, news = _drop_inline_structs(olds), _drop_inline_structs(news)
        sren = struct_renames(old, new)
    except (ValueError, IndexError, AttributeError) as exc:
        return "the struct declarations cannot be read for the edit check (%s)" % exc
    om = {d["name"].lower(): d for d in olds}
    # Key each new declaration by the old name it pairs with: an unchanged name keeps its key, a renamed one
    # takes the old name's key, so the set and member loops below treat the rename as the same declaration.
    n_by_old = {}
    for d in news:
        key = d["name"].lower()
        if d["name"].lower() not in om:
            hit = next((o for o, nd in sren.items() if nd["name"].lower() == d["name"].lower()), None)
            if hit is not None:
                key = hit
        n_by_old[key] = d
    for d in list(olds) + list(news):
        if d["problems"]:
            return "struct %s: %s" % (d["name"], "; ".join(d["problems"]))
    allow = {str(a).lower() for a in (allowed or ())}
    if set(om) != set(n_by_old):
        add = sorted(set(n_by_old) - set(om))
        gone = sorted(set(om) - set(n_by_old))
        # A struct declaration the run's `--add`/`--drop` names (`struct:NAME`) or one declared inline on a
        # `var` the run names (`var:NAME`) writes or cuts its own `Struct` export in the add/drop pass; the
        # text edit only compiles an existing struct's modifiers and member records.
        if all(x in allow for x in add) and all(x in allow for x in gone):
            for x in add:
                n_by_old.pop(x, None)
            for x in gone:
                om.pop(x, None)
        else:
            return ("the edit adds or removes a struct declaration (%s); a `Struct` export is a record of its own and "
                    "a text edit compiles an existing struct's modifiers and member records, not the set "
                    "(docs/COMPILE.md)"
                    % (", ".join(["+" + x for x in add] + ["-" + x for x in gone]) or "?"))
    tr = dict(renames or {})
    for o, nd in sren.items():
        tr.setdefault(o, nd["name"])
    for k in sorted(om):
        a, b = om[k], n_by_old[k]
        if a["mods"] != b["mods"]:
            changed = sorted(set(a["mods"]) ^ set(b["mods"]))
            bad = [w for w in changed if w not in STRUCT_MOD_BITS]
            if bad:
                return ("the edit changes struct %s's modifier(s) %s whose bit this table does not carry; the "
                        "writer refuses it rather than guessing the `StructFlags` word (docs/COMPILE.md)"
                        % (b["name"], ", ".join(bad)))
        am = {d["name"].lower(): d for d in a["members"]}
        bm = {d["name"].lower(): d for d in b["members"]}
        if set(am) != set(bm):
            for mname in sorted(set(bm) - set(am)):
                if bm[mname].get("inline") and bm[mname]["inline"].get("kind") not in ("enum", "struct"):
                    return ("the edit adds struct %s's member %r with an inline `%s`; an inline type is an "
                            "export of its own and only an inline `enum` or `struct` member is built here "
                            "(docs/COMPILE.md)" % (b["name"], bm[mname]["name"], bm[mname]["inline"].get("kind")))
                badm = uv.unfitted(bm[mname]["modifiers"])
                if badm:
                    return ("the added member %s.%s carries a modifier whose bit is not measured (%s); the "
                            "writer refuses it rather than guessing a `PropertyFlags` word (docs/COMPILE.md)"
                            % (b["name"], bm[mname]["name"], ", ".join(sorted(set(badm)))))
            for mname in sorted(set(am) - set(bm)):
                if am[mname].get("inline") and am[mname]["inline"].get("kind") not in ("enum", "struct"):
                    return ("the edit removes struct %s's member %r that declares an inline `%s`; an inline "
                            "type is an export of its own and only an inline `enum` or `struct` member is "
                            "built here (docs/COMPILE.md)"
                            % (b["name"], am[mname]["name"], am[mname]["inline"].get("kind")))
        for mn in sorted(set(am) & set(bm)):
            da, db = am[mn], bm[mn]
            ia, ib = da.get("inline"), db.get("inline")
            if ia or ib:
                named_same = ia and ib and ia["kind"] == ib["kind"]
                renamed_inline = named_same and ia["name"].lower() != ib["name"].lower() \
                    and tr.get(ia["name"].lower(), "").lower() == ib["name"].lower()
                if not named_same or (ia["name"].lower() != ib["name"].lower() and not renamed_inline):
                    return ("the edit adds, removes or renames the inline `%s` on struct %s's member %r; an inline "
                            "type is an export of its own (docs/COMPILE.md)"
                            % ((ia or ib or {}).get("kind", "type"), b["name"], da["name"]))
                if ia["kind"] == "struct" and ia.get("body_key") != ib.get("body_key"):
                    return ("the edit changes the inline struct on %s.%s; its member records are written only by "
                            "--add/--drop (docs/COMPILE.md)" % (b["name"], db["name"]))
            ta, _da_dim = uv.var_signature(da)
            tb, _db_dim = uv.var_signature(db)
            if ta != tb and not uv.type_renamed(da.get("type"), db.get("type"), tr) \
                    and not uv.type_edit(da, db) and not uv.array_type_edit(da, db) \
                    and not uv.scalar_array_edit(da, db):
                return ("the edit changes the type of struct %s's member %r to a type this writer does not "
                        "compile (%s -> %s); a scalar type change (primitive, named, pointer), an `array<>` "
                        "element change and a scalar <-> `array<>` change compile, any other type change is "
                        "refused by name (docs/COMPILE.md)"
                        % (b["name"], da["name"], "/".join(uv.var_signature(da)),
                           "/".join(uv.var_signature(db))))
            if set(da["modifiers"]) != set(db["modifiers"]) or \
                    (da.get("category") is None) != (db.get("category") is None):
                bad = uv.unfitted(da["modifiers"]) + uv.unfitted(db["modifiers"])
                if bad:
                    return ("the member %s.%s carries a modifier whose bit is not measured (%s); the writer "
                            "refuses it rather than guessing a `PropertyFlags` word (docs/COMPILE.md)"
                            % (b["name"], db["name"], ", ".join(sorted(set(bad)))))
    return None


def _class_owner(pkg, export):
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


def census(system_dir):
    """`(rows, stats)`: every `Struct` export scored against its owning class's text declaration."""
    from ue2pkg import Package, read_compact
    up = _module("uscript_package", "uscript-package.py")
    uv = _uv()
    rows = []
    stats = collections.Counter()
    for fn in sorted(os.listdir(system_dir)):
        if not fn.endswith(".u"):
            continue
        pkg = Package(os.path.join(system_dir, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        kinds = {e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports}
        texts = {}
        varcache = {}
        anc_txt = {}
        for e in pkg.exports:
            if kinds.get(e["index"] + 1) != "Struct":
                continue
            stats["structs"] += 1
            row = {c: "" for c in COLUMNS}
            row.update({"package": fn, "struct": pkg.name(e["name"]), "export": e["index"] + 1})
            owner = _class_owner(pkg, e)
            raw = pkg.data[e["offset"]:e["offset"] + e["size"]]
            vals, off = [], 0
            try:
                for _ in range(6):
                    v, off = read_compact(raw, off)
                    vals.append(v)
            except (IndexError, ValueError) as exc:
                row["verdict"] = "bad-front"
                rows.append(row)
                stats["bad_front"] += 1
                continue
            if levels_out_of_range(pkg, vals):
                row["verdict"] = "bad-front"
                rows.append(row)
                stats["bad_front"] += 1
                continue
            tail = raw[off:]
            if len(tail) != 16:
                row["verdict"] = "bad-tail"
                row["decl"] = "tail=%d" % len(tail)
                rows.append(row)
                stats["bad_tail"] += 1
                continue
            flags = struct.unpack_from("<I", tail, 0)[0]
            if tail[4:] != b"\x00" * 12:
                row["verdict"] = "bad-tail"
                row["decl"] = "nonzero"
                rows.append(row)
                stats["bad_tail"] += 1
                continue
            row["flags"] = str(flags)
            if owner is None:
                row["verdict"] = "no-owner"
                rows.append(row)
                stats["no_owner"] += 1
                continue
            cname = pkg.name(owner["name"])
            row["class"] = cname
            if cname not in texts:
                texts[cname] = pkg.script_text(owner) or ""
                varcache[cname] = uv.parse_class_vars(texts[cname])[0]
                anc_txt[cname] = up.ancestor_texts(pkg, owner, system_dir)
            blocks = parse_struct_decls(texts[cname])
            hit = next((d for d in blocks if d["name"].lower() == pkg.name(e["name"]).lower()), None)
            if hit is None:
                row["verdict"] = "no-decl"
                rows.append(row)
                stats["no_decl"] += 1
                continue
            if hit["problems"]:
                row["verdict"] = "parse-problem"
                row["decl"] = "; ".join(hit["problems"])[:80]
                rows.append(row)
                stats["parse_problem"] += 1
                continue
            inline = any(d.get("inline") and d["inline"]["kind"] == "struct"
                         and d["inline"]["span"][1] == hit["end"] for d in varcache[cname])
            row["decl"] = "inline" if inline else "block"
            row["mods"] = " ".join(hit["mods"])
            row["base"] = hit["base"] or ""
            row["flags_rule"] = str(struct_flags_word(hit["mods"]))
            kids = {}
            records = 0
            for x in pkg.exports:
                if x.get("outer") == e["index"] + 1 and kinds.get(x["index"] + 1) not in ("Enum",):
                    records += 1
                    if kinds.get(x["index"] + 1) in (up.PROPERTY_KINDS | {"PointerProperty"}):
                        kids[pkg.name(x["name"]).lower()] = x
            dn = [d["name"].lower() for d in hit["members"]]
            row["members"] = str(len(dn))
            row["records"] = str(records)
            row["member_set"] = "1" if set(kids) == set(dn) and records == len(dn) else "0"
            kind_agree = cat_agree = cat_total = missing = editable_bad = 0
            dim_total = dim_agree = 0
            for d in hit["members"]:
                x = kids.get(d["name"].lower())
                if x is None:
                    continue
                low_type = (d["type"] or "").strip().lower()
                ik = (d.get("inline") or {}).get("kind")
                if ik == "enum":
                    want_kind = "ByteProperty"
                elif low_type == "pointer":
                    # a struct member's `pointer` is a record of its own (`PointerProperty`), which
                    # `PROPERTY_KINDS` does not list: the class-level census counted class `pointer` vars
                    # as recordless for that reason (docs/UNKNOWNS.md U61).
                    want_kind = "PointerProperty"
                else:
                    want_kind = up.property_kind(d["type"], pkg, kinds)[0]
                if kinds.get(x["index"] + 1) == want_kind:
                    kind_agree += 1
                pay = pkg.data[x["offset"]:x["offset"] + x["size"]]
                fv, fe = up.prop_front(pay)
                tl = up.property_tail(pay, fe)
                if tl is None:
                    stats["bad_record"] += 1
                    continue
                cat, mflags, _refs = tl
                if uv.rule_bits(d["modifiers"]) & ~mflags:
                    missing += 1
                if (mflags & 0x1) != (1 if cat else 0):
                    editable_bad += 1
                have_dim = int.from_bytes(pay[fe:fe + 4], "little", signed=True)
                dim_total += 1
                want_dim = up.resolve_dim(d["dim"], texts[cname], anc_txt[cname]) if d.get("dim") is not None else 1
                if want_dim is not None and have_dim == want_dim:
                    dim_agree += 1
                want_cat = uv.category_name(d, hit["name"])
                if want_cat is not None or cat:
                    cat_total += 1
                    if want_cat is not None and cat and pkg.name(cat).lower() == want_cat.lower():
                        cat_agree += 1
            row.update({"kind_agree": str(kind_agree), "cat_agree": str(cat_agree),
                        "cat_total": str(cat_total), "missing_bits": str(missing),
                        "editable_bad": str(editable_bad),
                        "dim_total": str(dim_total), "dim_ok": str(dim_agree)})
            ok = (flags == struct_flags_word(hit["mods"]) and row["member_set"] == "1"
                  and kind_agree == len(dn) and cat_agree == cat_total and missing == 0 and editable_bad == 0
                  and dim_agree == dim_total and records == len(dn))
            row["verdict"] = "agree" if ok else "differ"
            stats[row["verdict"]] += 1
            rows.append(row)
    return rows, stats


def levels_out_of_range(pkg, vals):
    """True when a front whose `Children` slot (value 4) names neither a child export nor 0."""
    v = vals[4]
    if v == 0:
        return False
    if not (1 <= v <= len(pkg.exports)):
        return True
    return False


def write_csv(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([r.get(c, "") for c in COLUMNS])
    return path


TYPE_WORD_COLUMNS = ["package", "class", "property", "record", "declared_type", "flags",
                     "type_word", "rule_word", "match"]


def type_word_rows():
    """One row per class-level `StructProperty` record: its type word against the struct-closure rule.

    The record's type word is its flags minus the declaration's modifier/editable bits and the two bits the
    replication block owns (`0x20`, `0x80000`), which is the `residual_bits` column's value without those;
    the rule is `tools/uscript-package.py`'s `struct_type_word` (0x400000 iff the struct's own or nested
    members declare a `string` or an `array<...>`). Measured over `inventory/class_var_records.csv`: 1,006 of
    1,006 class-level StructProperty records agree.
    """
    usp = _module("usp_tw", "uscript-package.py")
    path = os.path.join(ROOT, "inventory", "class_var_records.csv")
    if not os.path.exists(path):
        print("FAIL uscript-structs: inventory/class_var_records.csv is missing")
        return None
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("kind") != "StructProperty":
                continue
            flags = int(r["flags"], 16)
            tw = flags & ~(int(r.get("decl_bits") or "0", 16) | int(r.get("editable_bits") or "0", 16)
                           | 0x20 | 0x80000) & 0xFFFFFFFF
            rw = usp.struct_type_word(r.get("declared_type"))
            rows.append({"package": r["package"], "class": r["class"], "property": r["property"],
                         "record": r["record"], "declared_type": r["declared_type"], "flags": r["flags"],
                         "type_word": "0x%x" % tw, "rule_word": "0x%x" % rw,
                         "match": "yes" if tw == rw else "no"})
    return rows


def write_type_words(path):
    rows = type_word_rows()
    if rows is None:
        return None, 1
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=TYPE_WORD_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    bad = sum(1 for r in rows if r["match"] != "yes")
    return rows, bad


def check(path):
    """Drive the parser, the flags rule and the edit rule synthetically, then validate the committed CSV."""
    base = ("class Probe extends Actor;\r\n"
            "struct Plain\r\n"
            "{\r\n"
            "\tvar() float X, Y;\r\n"
            "\tvar config int Count;\r\n"
            "};\r\n"
            "struct native export Special extends Plain\r\n"
            "{\r\n"
            "\tvar() name Tag;\r\n"
            "};\r\n"
            "struct native init Holder\r\n"
            "{\r\n"
            "\tvar() byte B;\r\n"
            "};\r\n"
            "var(Display) struct Inline { var() byte C; } Slot;\r\n")
    decls = parse_struct_decls(base)
    got = {d["name"]: (d["mods"], d["base"], [m["name"] for m in d["members"]]) for d in decls}
    want = {"Plain": ((), None, ["X", "Y", "Count"]),
            "Special": (("export", "native"), "Plain", ["Tag"]),
            "Holder": (("init", "native"), None, ["B"]),
            "Inline": ((), None, ["C"])}
    if got != want:
        print("FAIL uscript-structs: synthetic declarations read %r" % (got,))
        return 1
    if any(d["problems"] for d in decls):
        print("FAIL uscript-structs: synthetic declarations carry a parse problem")
        return 1
    oneline = ("class Probe extends Actor;\r\n"
               "var() struct Outer { var int A; var() struct Inner { var int B; } In; } O;\r\n")
    sods = {d["name"]: d for d in parse_struct_decls(oneline)}
    if sorted(sods) != ["Inner", "Outer"] or any(d["problems"] for d in sods.values()) \
            or [m["name"] for m in sods["Outer"]["members"]] != ["A", "In"] \
            or not sods["Outer"]["members"][1].get("inline") \
            or sods["Outer"]["members"][1]["inline"]["name"] != "Inner" \
            or [m["name"] for m in sods["Inner"]["members"]] != ["B"]:
        print("FAIL uscript-structs: a one-line nested inline struct reads %r" % (sods,))
        return 1
    if len(struct_spans(base)) != 4:
        print("FAIL uscript-structs: synthetic class yields %d struct spans (want 4)" % len(struct_spans(base)))
        return 1
    if (struct_flags_word(("native", "export")), struct_flags_word(("init", "native")),
            struct_flags_word((),)) != (3, 9, 0):
        print("FAIL uscript-structs: the StructFlags rule does not read native|export=3, init|native=9")
        return 1
    for old, new, label in (
            ("\tvar() float X, Y;", "\tvar() editconst float X, Y;", "member modifier"),
            ("\tvar config int Count;", "\tvar(Collision) int Count;", "member category"),
            ("struct Plain\r\n", "struct native Plain\r\n", "struct modifier"),
            ("struct native export Special", "struct native Special", "struct modifier drop"),
            ("struct native export Special extends Plain", "struct native export Special extends Plain2",
             "struct base"),
            ("\tvar() byte B;", "\tvar() config byte B;", "second member modifier"),
            ("\tvar() float X, Y;", "\tvar() float X[4], Y;", "member dimension change"),
            ("\tvar() float X, Y;", "\tvar() byte X, Y;", "primitive member type change"),
            ("\tvar() float X, Y;", "\tvar() actor X, Y;", "named member type change"),
            ("\tvar() float X, Y;", "\tvar() array<actor> X, Y;", "member scalar->array"),
            ("\tvar() array<byte> B;", "\tvar() byte B;", "member array->scalar"),
            ("\tvar() byte B;", "\tvar() byte B;\r\n\tvar() byte E;", "member added"),
            ("\tvar() byte B;\r\n", "", "member removed"),
            ("\tvar() byte B;", "\tvar() byte B;\r\n\tvar() enum ENew { E1 } F;",
             "inline-enum member added"),
            ("\tvar() byte B;", "\tvar() byte B;\r\n\tvar() struct Inner { var int N; } G;",
             "inline-struct member added")):
        why = struct_edit_problem(base, base.replace(old, new, 1))
        if why is not None:
            print("FAIL uscript-structs: a %s edit was refused: %r" % (label, why))
            return 1
    # an inline enum on a struct member is the member's own Enum export (built by the writer); an inline
    # struct member is still refused by name, and a change inside an inline enum is the Enum rule's edit.
    for old, new, label in (
            ("\tvar() byte B;", "\tvar() byte B;\r\n\tvar() repnotify byte E;", "unfitted added member modifier"),
            ("\tvar() byte B;", "\tvar() delegate<OnDone> B;", "delegate member type change"),
            ("\tvar() byte B;", "\tvar() repnotify byte B;", "unfitted member modifier"),
            ("struct Plain\r\n", "struct abstract Plain\r\n", "unfitted struct modifier")):
        why = struct_edit_problem(base, base.replace(old, new, 1))
        if why is None:
            print("FAIL uscript-structs: a %s was not refused" % label)
            return 1
    inl = ("class Probe extends Actor;\r\n"
           "struct WithInline\r\n{\r\n\tvar() byte B;\r\n\tvar() enum EIn { A } F;\r\n};\r\n")
    if struct_edit_problem(inl, inl.replace("\tvar() enum EIn { A } F;\r\n", "")) is not None:
        print("FAIL uscript-structs: removing a member that declares an inline enum was refused")
        return 1
    inl2 = ("class Probe extends Actor;\r\n"
            "struct WithInline\r\n{\r\n\tvar() byte B;\r\n"
            "\tvar() struct In2 { var int N; } G;\r\n};\r\n")
    if struct_edit_problem(inl2, inl2.replace("\tvar() struct In2 { var int N; } G;\r\n", "")) is not None:
        print("FAIL uscript-structs: removing a member that declares an inline struct was refused")
        return 1
    if struct_edit_problem(base, base + "struct Extra\r\n{\r\n\tvar() byte Q;\r\n};\r\n") is None:
        print("FAIL uscript-structs: an added struct declaration was not refused")
        return 1
    extra_s = base + "struct Extra\r\n{\r\n\tvar() byte Q;\r\n};\r\n"
    if struct_edit_problem(base, extra_s, allowed=("Extra",)) is not None:
        print("FAIL uscript-structs: an inline struct add the run names was refused: %r"
              % struct_edit_problem(base, extra_s, allowed=("Extra",)))
        return 1
    if struct_edit_problem(base, extra_s, allowed=("Other",)) is None:
        print("FAIL uscript-structs: an inline struct add the run does not name was admitted")
        return 1
    renamed = base.replace("struct Plain\r\n", "struct Plain2\r\n", 1)
    if struct_edit_problem(base, renamed) is not None:
        print("FAIL uscript-structs: a struct rename was refused: %r" % struct_edit_problem(base, renamed))
        return 1
    sr = struct_renames(base, renamed)
    if list(sr) != ["plain"] or sr["plain"]["name"] != "Plain2":
        print("FAIL uscript-structs: struct_renames read %r" % (sr,))
        return 1
    if struct_renames(base, base.replace("\tvar() byte B;", "\tvar() byte B;\r\n\tvar() byte E;", 1)) != {}:
        print("FAIL uscript-structs: a member-set change was read as a struct rename")
        return 1
    if struct_renames(base, base.replace("struct native init Holder", "struct native init Plain")) != {}:
        print("FAIL uscript-structs: a rename colliding with an existing struct was read as a rename")
        return 1
    if not os.path.exists(path):
        print("FAIL uscript-structs: %s is missing" % path)
        return 1
    n, seen = 0, set()
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        if rd.fieldnames != COLUMNS:
            print("FAIL uscript-structs: the artifact's header is %r" % (rd.fieldnames,))
            return 1
        for row in rd:
            n += 1
            key = (row["package"], row["export"])
            if key in seen:
                print("FAIL uscript-structs: duplicate row for %s export %s" % key)
                return 1
            seen.add(key)
            if row["verdict"] != "agree":
                print("FAIL uscript-structs: %s.%s carries verdict %r" % (row["package"], row["struct"], row["verdict"]))
                return 1
            if row["flags"] != row["flags_rule"] or int(row["flags_rule"] or 0) != struct_flags_word(
                    tuple(row["mods"].split())):
                print("FAIL uscript-structs: %s.%s flags %s against rule %s for mods %r"
                      % (row["package"], row["struct"], row["flags"], row["flags_rule"], row["mods"]))
                return 1
            if row["member_set"] != "1" or row["kind_agree"] != row["members"] or row["records"] != row["members"]:
                print("FAIL uscript-structs: %s.%s member records do not agree (%s/%s/%s)"
                      % (row["package"], row["struct"], row["member_set"], row["kind_agree"], row["records"]))
                return 1
            if row["cat_agree"] != row["cat_total"] or row["missing_bits"] != "0" or row["editable_bad"] != "0":
                print("FAIL uscript-structs: %s.%s member field check disagrees" % (row["package"], row["struct"]))
                return 1
            if row["dim_ok"] != row["dim_total"]:
                print("FAIL uscript-structs: %s.%s member ArrayDim %s of %s records follow their [n]"
                      % (row["package"], row["struct"], row["dim_ok"], row["dim_total"]))
                return 1
    tw_path = os.path.join(ROOT, "inventory", "struct_type_words.csv")
    if not os.path.exists(tw_path):
        print("FAIL uscript-structs: inventory/struct_type_words.csv is missing (run make struct-type-words)")
        return 1
    want_rows = type_word_rows()
    if want_rows is None:
        return 1
    with open(tw_path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        if rd.fieldnames != TYPE_WORD_COLUMNS:
            print("FAIL uscript-structs: struct_type_words.csv header is %r" % (rd.fieldnames,))
            return 1
        got_rows = list(rd)
    if got_rows != want_rows:
        bad = sum(1 for r in want_rows if r.get("match") != "yes")
        print("FAIL uscript-structs: struct_type_words.csv is stale (%d rows vs %d recomputed, %d disagree)"
              % (len(got_rows), len(want_rows), bad))
        return 1
    if any(r["match"] != "yes" for r in got_rows):
        print("FAIL uscript-structs: %d struct type word(s) disagree with the struct-closure rule"
              % sum(1 for r in got_rows if r["match"] != "yes"))
        return 1
    ntw = len(got_rows)
    print("ok   uscript-structs: %d Struct export(s) agree with their class text's declaration; the parser reads "
          "4 synthetic structs (a base, an inline one, native/export/init) and the StructFlags rule reads "
          "native|export=3" % n)
    print("ok   uscript-structs: %d of %d StructProperty type words follow the struct-closure rule"
          % (ntw, ntw))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory to walk")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--type-words", action="store_true",
                    help="write inventory/struct_type_words.csv: the class-level StructProperty type "
                         "word against the struct-closure rule (from committed CSVs, no dump)")
    args = ap.parse_args()
    path = os.path.join(args.out, "struct_exports.csv") if args.out else os.path.join(ROOT, "inventory",
                                                                                      "struct_exports.csv")
    if args.check:
        if not os.path.isabs(path):
            path = os.path.join(ROOT, path)
        return check(path)
    if args.type_words:
        tw_path = os.path.join(args.out, "struct_type_words.csv")
        rows, bad = write_type_words(tw_path)
        if rows is None:
            return 1
        print("%d of %d StructProperty type words match the struct-closure rule; wrote %s"
              % (len(rows) - bad, len(rows), tw_path))
        return 0 if bad == 0 else 1
    if not args.census:
        print("FAIL uscript-structs: --census SYSTEM, --type-words or --check is required")
        return 2
    rows, st = census(args.census)
    write_csv(path, rows)
    print("%d Struct export(s): %s; wrote %s"
          % (len(rows), ", ".join("%s %d" % (k, v) for k, v in sorted(st.items())), path))
    return 0 if st["structs"] == st["agree"] else 1


if __name__ == "__main__":
    sys.exit(main())
