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
* `ArrayDim` (the four bytes after the three-value front) is the declaration's `[n]`, resolved through
  `uscript-package.resolve_dim` (a number, an empty `[]` = 1, or a `const` the class or one of its ancestors
  declares: `StaffWeaponProjectile.NormalSpawnSound`'s `[MAX_SPAWN_SOUNDS]` is `Engine.Projectile`'s) --
  **11,416 of 11,416** rows read `yes` (0 `unresolved`, 0 `no`); the columns are `dim` and `dim_ok`
  (`yes` / `no` / `unresolved`);
* `PropertyFlags` is the type's word (`inventory/property_record.csv` + `inventory/local_words.csv`, the
  same `type_word()` the parameter/return records take) OR the modifier bits in `MOD_BITS` OR `0x1`
  exactly when the declaration carries a Category, OR bits the compiler sets from the class's
  `replication` block (`0x20` for a `reliable`/`unreliable if` entry, `0x80000` for the `persistent`
  statement), which a `var` edit leaves alone;
* the Category name index is the class's own name index for an empty `var()` or an `automated`
  declaration, the spelled name for `var(X)`, and 0 for a bare `var`;
* the record's **kind** is `uscript-package.property_kind()`'s answer for the declared type (the
  `enum`/`struct` keyword in front of a type is stripped, a bare `pointer` is a `PointerProperty`), scored
  into `kind_rule`/`kind_ok`: **11,415 of 11,416** rows agree and the exception is named
  (`Engine.LevelInfo.EventCache`, declared `array<Name> EventCache[64]` but written as a `NameProperty`).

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
    "editinlinenotify": 0x44000000,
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
UNFITTED_MODS = {"duplicatetransient", "noimport", "atomic", "repnotify", "nontransactional"}
MOD_WORDS = set(MOD_BITS) | UNFITTED_MODS

COLUMNS = ["package", "class", "property", "record", "kind", "declared_type", "modifiers", "category",
           "cat_ok", "flags", "decl_bits", "editable_bits", "residual_bits", "dim", "dim_ok", "verdict",
           "kind_rule", "kind_ok"]


# The primitive `var` types: the kind `property_kind()` answers for each, and a type change between them is
# the one type edit the writer compiles (`docs/COMPILE.md`). The record rule for these six is fully measured:
# `kind`, the `PropertyFlags` word (`0x400000` on `StrProperty`, `0` on the other five) and the reference list
# (`[0]` on `ByteProperty`, empty on the rest), on 7,483 of 7,484 class-level records and 598 of 598
# struct-member records.
PRIM_PROPERTY_KINDS = {"byte": "ByteProperty", "int": "IntProperty", "bool": "BoolProperty",
                       "float": "FloatProperty", "string": "StrProperty", "name": "NameProperty"}


def norm_type_text(typ):
    """A declared type normalised for comparison: whitespace collapsed, lower-cased."""
    return re.sub(r"\s+", " ", (typ or "").strip()).lower()


def prim_type_edit(a, b):
    """`(old_kind, new_kind)` when two declarations change between primitive types, else None.

    The kinds are the ones `property_kind()` answers for the six primitive type names; any other type change
    (object, class, struct, enum, array, delegate, pointer) is refused by name rather than written from a
    guessed word or reference.
    """
    ta, tb = norm_type_text(a.get("type")), norm_type_text(b.get("type"))
    if ta == tb:
        return None
    if ta in PRIM_PROPERTY_KINDS and tb in PRIM_PROPERTY_KINDS:
        return PRIM_PROPERTY_KINDS[ta], PRIM_PROPERTY_KINDS[tb]
    return None


# A named type is an object/class/struct/enum (or a dotted `Package.Type` naming one): the kinds whose property
# record carries a type reference and which the writer resolves through `property_kind` / `type_reference`.
_CLASS_TYPE = re.compile(r"^class\s*<\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*>$")
_NAME_TYPE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?$")


def named_type_name(typ):
    """The normalised type name when `typ` spells a named object/class/struct/enum type, else None."""
    t = norm_type_text(typ)
    t = re.sub(r"^(?:enum|struct)\s+", "", t).strip()
    if t in PRIM_PROPERTY_KINDS:
        return None
    if t == "class":
        return "class<object>"
    m = _CLASS_TYPE.match(t)
    if m:
        return "class<%s>" % m.group(1)
    if t.startswith(("array", "delegate")) or t == "pointer":
        return None
    if not _NAME_TYPE.match(t):
        return None
    return t


def ref_type_edit(a, b):
    """`(old_type, new_type)` when both declarations change between named reference types, else None."""
    ta, tb = norm_type_text(a.get("type")), norm_type_text(b.get("type"))
    if ta == tb:
        return None
    na, nb = named_type_name(a.get("type")), named_type_name(b.get("type"))
    if not na or not nb:
        return None
    return na, nb


def array_element_type(typ):
    """The element type text inside `array<...>`, whitespace-collapsed, or None."""
    t = norm_type_text(typ)
    m = re.match(r"^array\s*<\s*(.+)\s*>$", t)
    return m.group(1).strip() if m else None


_DELEGATE_TYPE = re.compile(r"^delegate\s*<\s*([A-Za-z_]\w*)\s*>$")


def delegate_type_name(typ):
    """The delegate name inside `delegate<X>`, or None (a `var` whose type is a delegate property)."""
    t = norm_type_text(typ)
    m = _DELEGATE_TYPE.match(t)
    return m.group(1) if m else None


def delegate_type_edit(a, b):
    """`(old_delegate, new_delegate)` when two declarations change between delegate types, else None.

    A `delegate<X>` property's record is a `DelegateProperty` whose type reference names the delegate's own
    `Function` export, measured on the **80 of 80** shipped `DelegateProperty` records (the
    `__<Name>__Delegate` holders, flags `0x400000`, `ArrayDim` 1, reference the `Function` export named
    `Name`): so a `delegate<X>` -> `delegate<Y>` change is a reference rewrite, not a kind change.
    """
    ta, tb = norm_type_text(a.get("type")), norm_type_text(b.get("type"))
    if ta == tb:
        return None
    da, db = delegate_type_name(a.get("type")), delegate_type_name(b.get("type"))
    if not da or not db or da == db:
        return None
    return da, db


def array_type_edit(a, b):
    """`(old_element, new_element)` when an `array<X>` declaration changes its element type, else None."""
    ta, tb = norm_type_text(a.get("type")), norm_type_text(b.get("type"))
    if ta == tb:
        return None
    ea, eb = array_element_type(a.get("type")), array_element_type(b.get("type"))
    if not ea or not eb or ea == eb:
        return None
    def ok(e):
        return e in PRIM_PROPERTY_KINDS or named_type_name(e) is not None \
            or delegate_type_name(e) is not None
    if not (ok(ea) and ok(eb)):
        return None
    return ea, eb


def simple_type_text(typ):
    """The normalised spelling of a scalar type this writer models (`byte`/`int`/`string`/.../`pointer`/named).

    `array<...>` and `delegate<...>` return None: an array is a pair of records whose `Inner` record is written
    by the array rules, and a delegate property's reference names a `Function` export. `enum E`/`struct S`
    keywords are stripped so the type name compares with the package's own.
    """
    t = norm_type_text(typ)
    t = re.sub(r"^(?:enum|struct)\s+", "", t).strip()
    if t in PRIM_PROPERTY_KINDS or t == "pointer":
        return t
    if t.startswith(("array", "delegate")):
        return None
    if named_type_name(t) is not None:
        return t
    return None


def type_edit(a, b):
    """`(old_type, new_type)` when two scalar declarations change type and both are modelled, else None.

    Covers a primitive <-> primitive, primitive <-> named/pointer and named <-> named/pointer change through
    one rule (the record's kind, type word and reference list); an `array<...>` or `delegate<...>` side is not
    a scalar edit and returns None (arrays go through `array_type_edit`/`scalar_array_edit`).
    """
    ta, tb = norm_type_text(a.get("type")), norm_type_text(b.get("type"))
    if ta == tb:
        return None
    sa, sb = simple_type_text(a.get("type")), simple_type_text(b.get("type"))
    if sa is None or sb is None or sa == sb:
        return None
    return sa, sb


def scalar_array_edit(a, b):
    """`(direction, scalar_type, element_type)` for a scalar <-> `array<X>` change, else None.

    direction is `to_array` when the old declaration is the scalar, `to_scalar` when the old one is the array.
    Both the scalar type and the element type must be a modelled scalar (`simple_type_text`); a delegate or a
    nested array is refused by name.
    """
    ta, tb = norm_type_text(a.get("type")), norm_type_text(b.get("type"))
    if ta == tb:
        return None
    ea, eb = array_element_type(a.get("type")), array_element_type(b.get("type"))
    if (ea is None) == (eb is None):
        return None
    if ea is not None:
        sa, se = simple_type_text(b.get("type")), simple_type_text(ea)
        if sa is None or se is None:
            return None
        return "to_scalar", sa, se
    sb, se = simple_type_text(a.get("type")), simple_type_text(eb)
    if sb is None or se is None:
        return None
    return "to_array", sb, se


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


# A declaration need not start its line: an inline `struct` body written on one line (`var() struct S { var int A; } X;`)
# has its members after a `{` or `;`, and depth 0 is what separates a class-level declaration from a body local.
VAR_START = re.compile(r"(?mi)(?:^[ \t]*|\b)var\b")


def parse_class_vars(text, masked=None):
    """`(decls, problems)`: every class-level `var` declaration in `text`, in declaration order.

    Each decl is a dict: `name`, `type`, `dim` (the `[n]` text or None), `modifiers` (sorted tuple),
    `category` (None for a bare `var`, "" for `var()`, the spelled name for `var(X)`), `inline` (None, or
    `{"kind", "name", "span", "body_key"}` for a declaration that declares its own `enum`/`struct` in a brace
    block -- `var(Display) enum EType { ... } X;`), `span` (start, end) over the whole `var ... ;` statement,
    and `raw`. `masked` is the arm-blanked text when the caller already has it (`tools/uscript-package.py`'s
    pair check does), so both tools parse the same bytes.

    The statement ends at the first `;` outside braces: a UE2 class text may declare its enum (or struct)
    inline -- 56 inline enums and 2 inline structs over the 18 packages -- so the block's braces are not the
    statement's end, and a `var` inside an inline struct is at depth 1 and skipped by the depth test. The
    keyword is case-insensitive (eight declarations over the corpus spell it `Var`), while the type and name
    keep the text's spelling.
    """
    problems = []
    arms = active_arms(text) if masked is None else masked
    masked, depth = _masked_depth(arms, masked=arms)
    decls = []
    for m in VAR_START.finditer(masked):
        if depth[m.start()] != 0:
            continue
        i, nest, semi = m.end(), 0, None
        while i < len(masked):
            c = masked[i]
            if c == "{":
                nest += 1
            elif c == "}":
                nest -= 1
                if nest < 0:
                    break
            elif c == ";" and nest == 0:
                semi = i
                break
            i += 1
        if semi is None:
            problems.append("a `var` at %d has no terminating `;`" % m.start())
            continue
        body = masked[m.start():semi + 1]
        mm = re.match(r"\s*var\s*(?:\(([^)]*)\))?\s*", body, re.I)
        paren = (mm.group(1) or "").strip() if mm.group(1) is not None else None
        brace = body.find("{")
        head = body[mm.end():brace if brace >= 0 else len(body)].rstrip(";").strip()
        mods = []
        while True:
            m2 = re.match(r"^([A-Za-z_]\w*)\s+(.*)$", head, re.S)
            if m2 and m2.group(1).lower() in MOD_WORDS:
                mods.append(m2.group(1).lower())
                head = m2.group(2)
            else:
                break
        head = re.sub(r"\s+", " ", head).strip()
        inline = None
        if brace >= 0:
            mi = re.match(r"^(enum|struct)\s+([A-Za-z_]\w*)$", head, re.I)
            if not mi:
                problems.append("a `var` at %d spans a brace and declares neither an inline `enum` nor an "
                                "inline `struct`: %r" % (m.start(), body.strip()[:80]))
                continue
            k, j = brace, 0
            while k < len(body):
                if body[k] == "{":
                    j += 1
                elif body[k] == "}":
                    j -= 1
                    if j == 0:
                        break
                k += 1
            if j != 0:
                problems.append("a `var` at %d has an unbalanced brace block" % m.start())
                continue
            block = body[brace:k + 1]
            typ = head
            inline = {"kind": mi.group(1).lower(), "name": mi.group(2),
                      "span": (m.start() + brace, m.start() + k + 1),
                      "body_key": re.sub(r"\s+", " ", block).strip()}
            tail = body[k + 1:].rstrip(";").strip()
        else:
            typ, tail = None, head
        segs = _split_top(tail)
        ok = True
        for n, seg in enumerate(segs):
            seg = seg.strip()
            if not seg:
                continue
            if inline is None and n == 0:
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
                name, dim = m3.group(1), m3.group(2)
            decls.append({"name": name, "type": re.sub(r"\s+", " ", typ).strip(), "dim": dim,
                          "modifiers": tuple(sorted(set(mods))), "category": paren,
                          "inline": dict(inline) if inline else None,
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


def type_renamed(old_type, new_type, renames):
    """True when `new_type` is `old_type` with renamed enum/struct identifiers substituted.

    `renames` maps an old type name (lower) to its new spelling; an edit that renames an enum or struct
    declaration also rewrites every `var` line that names it (`var ELinkState State;` ->
    `var ELinkStateX State;`), and that type change is the rename, not an untracked type edit.
    """
    if not renames:
        return False
    out = re.sub(r"[A-Za-z_]\w*", lambda m: renames.get(m.group(0).lower(), m.group(0)), old_type or "")
    norm = lambda x: re.sub(r"\s+", " ", x or "").strip().lower()
    return norm(out) == norm(new_type) and norm(old_type) != norm(new_type)


# -- the census over the corpus --------------------------------------------------------------------------
def census(system_dir):
    """`(rows, stats)`: one row per class-level property record that its class text's `var` declares.

    A record whose class text declares no `var` of its name is not left unexplained: a `delegate` declaration
    (`delegate OnThing();` / `delegate bool OnThing(...) {}` -- the name is the identifier before the parameter
    list, so a return type or `function` keyword may sit in front of it) makes the compiler synthesise a
    `DelegateProperty` export named `__<Name>__Delegate`, and that pair is checked by name here (the bucket
    `delegate_holder`). A `var ... pointer X;` declaration **does** carry a record -- a `PointerProperty`
    export whose outer is the class, 34 of them in the 18 packages -- and it is matched like any other `var`:
    the record filter here is `PROPERTY_KINDS` plus `PointerProperty` by name (an earlier version filtered by
    `PROPERTY_KINDS` alone, which does not list that kind, and reported the 34 as `pointer_declarations` with
    no record; `docs/UNKNOWNS.md` U61 corrected). Anything else a text declares with no record is
    `declaration_without_record`.
    """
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
            anc_txt = usp.ancestor_texts(pkg, ce, system_dir)
            decls, problems = parse_class_vars(text)
            st["parse_problems"] += len(problems)
            st["declarations"] += len(decls)
            dmap = decl_map(decls)
            holders = {"__%s__delegate" % m.group(1).lower() for m in
                       re.finditer(r"(?mi)^[ \t]*delegate\b[^(\r\n]*?(\w+)\s*\(", active_arms(text))}
            recnames = set()
            for e in pkg.exports:
                if kinds.get(e["index"] + 1) not in (usp.PROPERTY_KINDS | {"PointerProperty"}) \
                        or e["outer"] != ce["index"] + 1:
                    continue
                nm = names[e["index"] + 1].lower()
                recnames.add(nm)
                if nm not in dmap:
                    if nm in holders and kinds.get(e["index"] + 1) == "DelegateProperty":
                        st["delegate_holder"] += 1
                    else:
                        st["record_without_declaration"] += 1
                    continue
                d = dmap[nm]
                pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
                fv, fe = usp.prop_front(pay)
                cat, flags, refs = usp.property_tail(pay, fe)
                kind = kinds.get(e["index"] + 1)
                have_dim = int.from_bytes(pay[fe:fe + 4], "little", signed=True)
                want_dim = usp.resolve_dim(d["dim"], text, anc_txt) if d["dim"] is not None else 1
                if want_dim is None:
                    dim_ok = "unresolved"
                else:
                    dim_ok = "yes" if have_dim == want_dim else "no"
                if dim_ok == "no":
                    st["dim_differ"] += 1
                elif dim_ok == "unresolved":
                    st["dim_unresolved"] += 1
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
                try:
                    kk, _kr = usp.property_kind(d["type"], pkg, kinds)
                except (ValueError, IndexError, AttributeError):
                    kk = ""
                kind_ok = "yes" if kk == kind else "no"
                if kind_ok == "no":
                    st["kind_differ"] += 1
                rows.append({
                    "package": pkg.package_name, "class": cls, "property": d["name"],
                    "record": e["index"] + 1, "kind": kind, "declared_type": d["type"],
                    "modifiers": " ".join(d["modifiers"]), "category": "" if want is None else want,
                    "cat_ok": cat_ok, "flags": hex(flags),
                    "decl_bits": hex(db), "editable_bits": hex(eb), "residual_bits": hex(resid),
                    "dim": "" if d["dim"] is None else d["dim"], "dim_ok": dim_ok,
                    "verdict": verdict, "kind_rule": kk, "kind_ok": kind_ok,
                })
            for nm, d in dmap.items():
                if nm in recnames:
                    continue
                if d["type"].strip().lower() == "pointer":
                    st["pointer_declarations"] += 1
                else:
                    st["declaration_without_record"] += 1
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
        "Var config int Capital;\n"
        "var(Display) const enum EShape\n"
        "{\n"
        "\tS_A,\n"
        "\tS_B,\n"
        "} Shape;\n"
        "var struct Pair\n"
        "{\n"
        "\tvar int X;\n"
        "\tvar float Y;\n"
        "} P2;\n"
        "delegate OnThing(int A);\n"
        "var private native const pointer Ptr;\n"
        "function DoIt() { var int Inside; }\n"
        "struct P { var float X; };\n"
        "var P Point;\n")
    if problems or len(decls) != 11:
        print("FAIL uscript-vars: the synthetic class reads %d declarations (%s)" % (len(decls), problems))
        return 1
    dm = decl_map(decls)
    if dm["count"]["category"] is not None or dm["label"]["category"] != "" or \
            dm["scale"]["category"] != "Display" or dm["scale"]["modifiers"] != ("config",) or \
            dm["items"]["dim"] is not None or dm["point"]["type"] != "P" or "inside" in dm or "x" in dm:
        print("FAIL uscript-vars: the parser's fields do not match the synthetic declarations")
        return 1
    if dm["capital"]["modifiers"] != ("config",) or dm["capital"]["type"] != "int" or \
            dm["shape"]["type"].lower() != "enum eshape" or not dm["shape"]["inline"] or \
            dm["shape"]["inline"]["kind"] != "enum" or dm["shape"]["inline"]["name"] != "EShape" or \
            dm["shape"]["modifiers"] != ("const",) or dm["shape"]["category"] != "Display" or \
            dm["p2"]["type"].lower() != "struct pair" or dm["p2"]["inline"]["kind"] != "struct" or \
            dm["ptr"]["type"] != "pointer" or "x" in dm or "y" in dm or "onthing" in dm:
        print("FAIL uscript-vars: the parser does not read the capital-`Var`, inline `enum`/`struct` or "
              "`pointer` shapes")
        return 1
    moved = parse_class_vars(
        "class Probe extends Object;\n"
        "var(Display) const enum EShape\n"
        "{\n"
        "\tS_A,\n"
        "\tS_C,\n"
        "} Shape;\n")[0]
    if not moved or moved[0]["inline"]["body_key"] == dm["shape"]["inline"]["body_key"]:
        print("FAIL uscript-vars: an inline enum's member list does not move its body key")
        return 1
    ol_decls, ol_prob = parse_class_vars("class Probe extends Object;\n"
                                         "var() struct Outer { var int A; var() struct Inner { var int B; } In; } O;\n")
    if ol_prob or len(ol_decls) != 1 or not ol_decls[0].get("inline") \
            or ol_decls[0]["inline"]["name"] != "Outer" \
            or ol_decls[0]["inline"]["body_key"] != "{ var int A; var() struct Inner { var int B; } In; }":
        print("FAIL uscript-vars: a one-line nested inline struct reads %r" % (ol_decls,))
        return 1
    dims = parse_class_vars("class Probe extends Object;\nconst N = 4;\nvar int A[N];\nvar float B[3];\n"
                            "var string C;\n")[0]
    if [d["dim"] for d in dims] != ["N", "3", None]:
        print("FAIL uscript-vars: the parser does not read the `[n]` dimensions: %r" % ([d["dim"] for d in dims],))
        return 1
    if rule_bits(("editinlinenotify",)) != 0x44000000:
        print("FAIL uscript-vars: the editinlinenotify bit is not the fitted 0x44000000")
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
            if row.get("dim_ok") not in ("yes", "no", "unresolved"):
                print("FAIL uscript-vars: %s.%s carries dim_ok %r (regenerate the artifact)"
                      % (row["class"], row["property"], row.get("dim_ok")))
                return 1
            if row.get("kind_ok") not in ("yes", "no"):
                print("FAIL uscript-vars: %s.%s carries kind_ok %r (regenerate the artifact)"
                      % (row["class"], row["property"], row.get("kind_ok")))
                return 1
            if row["kind_ok"] == "no" and not (row["class"] == "LevelInfo" and row["property"] == "EventCache"):
                print("FAIL uscript-vars: %s.%s declares %s and the kind rule reads %s"
                      % (row["class"], row["property"], row["declared_type"], row.get("kind_rule")))
                return 1
            if row["dim_ok"] == "no":
                print("FAIL uscript-vars: %s.%s declares [%s] and its record's ArrayDim disagrees"
                      % (row["class"], row["property"], row.get("dim")))
                return 1
    print("ok   uscript-vars: %d record row(s) re-derive their modifier, editable and residual bits, their "
          "category and their ArrayDim verdict; the parser reads %d synthetic declarations" % (n, len(decls)))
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
    return 0 if not (st["flags_differ"] or st["category_differ"] or st["parse_problems"]
                     or st["record_without_declaration"] or st["declaration_without_record"]) else 1


if __name__ == "__main__":
    sys.exit(main())
