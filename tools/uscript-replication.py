#!/usr/bin/env python3
"""A class text's `replication { }` block and the flags words the compiler writes from it.

The compile loop edits a class's source text; a `replication { }` block (and the `persistent` statement
beside it) is a class-level statement that sets bits on two record kinds, so the writer needs the rule
that turns the text into those bits. This tool holds that rule and scores it over the 18 packages
(`--census`, `inventory/replication_blocks.csv`):

* a `Function` record's last four payload bytes are its `FunctionFlags` word, and its **`Net` 0x40 /
  `NetReliable` 0x80** pair is the class's `replication { }` entry that names it -- `reliable` sets both,
  `unreliable` only `Net` -- read from the nearest class on the ancestor chain that names the function,
  across a package boundary when an ancestor's `super` is an import (`tools/function-flags-rule.py`'s
  `replication_bits`, the rule the census here asks for every function);
* a property record's `PropertyFlags` carries **`0x20`** when a `reliable`/`unreliable if` entry names the
  property and **`0x80000`** when the `persistent` statement names it (`inventory/class_var_records.csv`:
  318 records carry `0x20`, 705 carry `0x80000`, and the rule agrees on **11,416 of 11,416**);
* a `replication` entry names functions and properties alike, and the text spells both in one list
  (`Engine.Pawn`'s `reliable if( ... ) bSimulateGravity, ...`); only a declared function takes the pair
  and only a declared property takes the property bits;
* a comment inside the list is not a gap and a name inside a `#ifdefPC`/`#ifdefPS2` arm never compiled
  (`function-flags-rule.py`'s `live_text`), so the text is masked by the lexer and arm-filtered first.

    python3 tools/uscript-replication.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-replication.py --check      # dump-free, writes nothing: `make ci`

`--check` drives the two parsers and the bits rule on synthetic classes and validates the committed
CSV's shape and verdicts.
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


COLUMNS = ["package", "class", "block", "entries", "fn_entries", "prop_entries", "persistent",
           "persistent_names", "functions", "pair_ok", "pair_differ", "props", "p20", "p20_differ",
           "p80", "p80_differ", "verdict"]

NET, NET_RELIABLE = 0x40, 0x80
PROP_NET = 0x20
PROP_PERSISTENT = 0x80000
_IDENT = re.compile(r"^[a-z_]\w*$")


def masked_text(text):
    """`text` with comments and string literals blanked in place (length preserved) by `uscript-lex.py`.

    Every offset still names its own byte, so a scan that cuts on a keyword lands where the compiler's text
    does; a `replication` word inside a comment or a string is not a keyword after this.
    """
    lx = _module("uscript_lex", "uscript-lex.py")
    toks, bad = lx.lex(text or "")
    if bad is not None:
        raise ValueError("the lexer could not classify the byte at %d" % bad)
    out = list(text or "")
    for k, s, e in toks:
        if k in ("comment", "string"):
            for i in range(s, min(e, len(out))):
                if out[i] not in "\r\n":
                    out[i] = " "
    return "".join(out)


def entry_names(live):
    """`{name: bits}` for the class's `replication { }` entries: `reliable` -> 0xC0, `unreliable` -> 0x40."""
    return _module("ffr", "function-flags-rule.py").replication_entries(masked_text(live))


def persistent_names(live):
    """`{name}` for the `persistent` statement's list (`persistent a, b;`, an optional `if (...)` after the word).

    The statement is read from the masked text (a commented-out name, `//Mesh, StaticMesh`, is not in it) and
    the list is a comma list to the `;` that ends the statement.
    """
    s = masked_text(live)
    out = set()
    for m in re.finditer(r"\bpersistent\b", s, re.I):
        j = s.find(";", m.end())
        if j < 0:
            continue
        seg = s[m.end():j]
        mm = re.match(r"\s*if\s*\(", seg, re.I)
        if mm:
            d, k = 0, mm.end() - 1
            while k < len(seg):
                if seg[k] == "(":
                    d += 1
                elif seg[k] == ")":
                    d -= 1
                    if d == 0:
                        break
                k += 1
            seg = seg[k + 1:]
        for name in seg.split(","):
            name = name.strip().lower()
            if _IDENT.match(name or ""):
                out.add(name)
    return out


def property_bits(live):
    """`{name: bits}` for every name the block lists: 0x20 for an entry, 0x80000 for `persistent`.

    A name may be a function (its record takes the pair, not these bits) or a property (its record takes
    these bits); the writer intersects the map with the class's property records.
    """
    out = {}
    for name in entry_names(live):
        out[name] = out.get(name, 0) | PROP_NET
    for name in persistent_names(live):
        out[name] = out.get(name, 0) | PROP_PERSISTENT
    return out


def block_present(live):
    """True when the class text has a `replication { }` block."""
    return re.search(r"\breplication\s*\{", masked_text(live), re.I) is not None


FRONT_TAIL = 8 + 8 + 2 + 4 + 4 + 16      # the class-record front's own tail, 42 bytes (tools/class-script-expand.py)


def block_entries(live):
    """The class's `replication { }` entries in source order, each with its `if` condition and its names.

    One dict per entry: `kind` (`reliable`/`unreliable`), `bits` (`Net`|`NetReliable`), `has_if`, `cond` (the
    parenthesised condition with its whitespace collapsed, blank when the entry has none) and `names` (the
    lower-cased word list before the `;`). The text is the class source after the arm filter (`live`), with
    comments and strings blanked in place by `masked_text`, so a commented-out entry or a `;` inside a comment
    is not an entry. The `if` keyword is a whole word (`ifdef` is not an `if`).
    """
    s = masked_text(live)
    out = []
    for block in re.finditer(r"\breplication\s*\{", s, re.I):
        i, depth = block.end(), 1
        while i < len(s) and depth:
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
            i += 1
        body = s[block.end():i - 1]
        pos = 0
        while pos < len(body):
            m = re.compile(r"\b(reliable|unreliable)\b", re.I).search(body, pos)
            if not m:
                break
            bits = NET | (NET_RELIABLE if m.group(1).lower() == "reliable" else 0)
            k = m.end()
            while k < len(body) and body[k] in " \t\r\n":
                k += 1
            has_if, cond = False, ""
            if body[k:k + 2].lower() == "if" and (k + 2 >= len(body) or not (body[k + 2].isalnum()
                                                                             or body[k + 2] == "_")):
                k += 2
                while k < len(body) and body[k] in " \t\r\n":
                    k += 1
                if k < len(body) and body[k] == "(":
                    depth, j = 1, k + 1
                    while j < len(body) and depth:
                        if body[j] == "(":
                            depth += 1
                        elif body[j] == ")":
                            depth -= 1
                        j += 1
                    has_if, cond, k = True, body[k + 1:j - 1], j
            end = body.find(";", k)
            if end < 0:
                break
            names = [nm.strip().lower() for nm in body[k:end].split(",")]
            names = [nm for nm in names if re.match(r"^[a-z_]\w*$", nm or "")]
            out.append({"kind": m.group(1).lower(), "bits": bits, "has_if": has_if,
                        "cond": re.sub(r"\s+", " ", cond).strip(), "names": names})
            pos = end + 1
    return out


def conditions(live):
    """The `if` conditions of every `replication { }` entry in source order (whitespace collapsed)."""
    return tuple(e["cond"] for e in block_entries(live) if e["has_if"])


def condition_problem(old, new):
    """`None` when the edit leaves the replication condition list unchanged, else why the class script cannot move.

    The class's own `Script` array is the compiled bytecode of these conditions, one expression per `if` entry
    in source order plus the `0x47` marker (`inventory/rep_conditions.csv`). A name added to or removed from an
    entry, or `reliable`/`unreliable` switched, leaves that stream unchanged and compiles through the function
    bits; a changed, added or removed condition would need those expressions recompiled, which no rule here does
    yet -- so refuse it by name rather than write a stale class script (docs/UNKNOWNS.md U67).
    """
    a, b = conditions(old), conditions(new)
    if a == b:
        return None
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return ("the edit changes replication condition %d (%r -> %r); the class's own Script is that "
                    "expression's compiled bytes and this writer does not compile a condition yet "
                    "(docs/UNKNOWNS.md U67)" % (i + 1, _clip(x), _clip(y)))
    return ("the edit adds or removes a replication condition (%d -> %d); the class's own Script is not compiled "
            "here (docs/UNKNOWNS.md U67)" % (len(a), len(b)))


def _clip(text, n=48):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[:n - 1] + "..."


def _node_widths(sd, table, opcode, blob):
    """`(stored_bytes, expanded_bytes)` for one node: a compact index operand widens to a four-byte slot."""
    pattern, _name = table.pattern(opcode)
    pos, ewidth = 0, 1
    for item in (pattern.split(",") if pattern else []):
        if item == "index":
            b = blob[pos]
            w = 1
            cont = b & 0x60
            while cont and pos + w < len(blob):
                b = blob[pos + w]
                w += 1
                cont = b & 0x80
            pos += w
            ewidth += 4
        elif item.startswith("bytes:"):
            k = int(item.split(":", 1)[1])
            pos += k
            ewidth += k
        elif item in ("str", "utf16"):
            k = len(blob)
            pos += k
            ewidth += k
    return 1 + pos, ewidth


def class_condition_starts(stream, table=None):
    """`(starts, expanded_total, roots)` for a class's stored `Script` stream.

    The stream is the concatenated compiled condition expressions plus the `0x47` marker. `sd.parse` returns its
    top-level nodes in stream order; a condition starts at its root's **expanded** offset (each compact index
    operand is a four-byte slot in memory, the same widening `tools/class-script-expand.py` scores). A bare bool
    variable is written `0x2d` then `0x01 <index>`, which the walker returns as two sibling roots, so a root
    `0x01` immediately after a `0x2d` is that condition's operand and not a new start. `starts[k]` is therefore
    the offset of the k-th `if` entry's condition, in source order.
    """
    sd = _module("uscript_dis", "uscript-dis.py")
    if table is None:
        table = sd.Table()
    tree = sd.parse(stream, table)
    ex = [0]
    roots = []

    def walk(node):
        _sw, ew = _node_widths(sd, table, node["opcode"], node["operands"])
        ex[0] += ew
        for child in node.get("children", []):
            walk(child)

    for node in tree:
        start = ex[0]
        walk(node)
        roots.append((node["opcode"], start))
    starts, prev = [], None
    for opcode, off in roots:
        if opcode == 0x47:
            prev = opcode
            continue
        if opcode == 0x01 and prev == 0x2D:
            prev = opcode
            continue
        starts.append(off)
        prev = opcode
    return starts, ex[0], len(tree)


def script_slice(payload, row):
    """The stored class script bytes of one class payload, from a `class_record_chain.csv` row, or `None`."""
    try:
        stored = int(row.get("script_store") or 0)
        head = int(row.get("store_head") or 0) + int(row.get("prefix_end") or 0)
    except ValueError:
        return None
    if stored <= 0:
        return None
    start = head - FRONT_TAIL - stored
    if start < 0 or start + stored > len(payload):
        return None
    return payload[start:start + stored]


EPILOGUE = bytes([0x04, 0x0B, 0x47])


def flags_offset_from_end(pay):
    """How far from a `Function` payload's end its `FunctionFlags` word sits: 4, or 6 for a Net function.

    `tools/function-flags.py` measured the two tails: `[header][size][script]["G"][3][flags]` (7 bytes) and
    the same with a `RepOffset u16` after the flags for a Net function (9 bytes), chosen by where the script's
    `04 0b 47` epilogue sits -- or, with no epilogue (a native relay), by the Net bit at `end-4`. A census that
    read `end-4` for every function read a Net function's `RepOffset` as part of its word (247 rows).
    """
    n = len(pay)
    if n >= 12 and pay[n - 12:n - 9] == EPILOGUE:
        return 6
    if n >= 10 and pay[n - 10:n - 7] == EPILOGUE:
        return 4
    return 6 if struct.unpack_from("<I", pay, n - 6)[0] & 0x40 else 4


def function_flags_word(pay):
    """The `FunctionFlags` dword of a `Function` payload, read where `flags_offset_from_end` says."""
    if len(pay) < 16:
        return None
    return struct.unpack_from("<I", pay, len(pay) - flags_offset_from_end(pay))[0]


def census(system_dir):
    """`(rows, stats)`: one row per class that declares a block/persistent list or carries a replicated function."""
    usp = _module("uscript_package", "uscript-package.py")
    ffr = _module("ffr", "function-flags-rule.py")
    sd = _module("uscript_dis", "uscript-dis.py")
    from ue2pkg import Package
    rows, st = [], collections.Counter()
    propset = usp.PROPERTY_KINDS | {"PointerProperty"}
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
            live = ffr.live_text(text)
            ents = entry_names(live)
            pers = persistent_names(live)
            has_block = block_present(live)
            fns = [e for e in pkg.exports if kinds.get(e["index"] + 1) == "Function"
                   and sd.owner_class(pkg.exports, kinds, names, e["outer"]) == cls]
            # the row population: a class that declares a block or a persistent list, or whose own functions
            # carry a replication pair (inherited from an ancestor's entry)
            shipped_pairs = {}
            for e in fns:
                pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
                fw = function_flags_word(pay)
                if fw is None:
                    continue
                shipped_pairs[e["index"]] = fw
            props = [e for e in pkg.exports if kinds.get(e["index"] + 1) in propset
                     and e["outer"] == ce["index"] + 1]
            any_pair = any(v & (NET | NET_RELIABLE) for v in shipped_pairs.values())
            if not (has_block or pers or any_pair):
                continue
            fn_declared = {names[e["index"] + 1].lower() for e in fns}
            prop_names = {names[e["index"] + 1].lower() for e in props}
            row = {c: "" for c in COLUMNS}
            row.update({"package": pkg.package_name, "class": cls, "block": "1" if has_block else "0",
                        "entries": str(len(ents)), "persistent": "1" if pers else "0",
                        "persistent_names": str(len(pers)), "functions": str(len(fns)),
                        "props": str(len(props))})
            fn_entries = sum(1 for k in ents if k in fn_declared)
            prop_entries = sum(1 for k in ents if k in prop_names)
            row["fn_entries"] = str(fn_entries)
            row["prop_entries"] = str(prop_entries)
            pair_ok = pair_differ = 0
            for e in fns:
                ship = shipped_pairs.get(e["index"], 0) & (NET | NET_RELIABLE)
                bits, basis = ffr.replication_bits(pkg, ce, names[e["index"] + 1], system_dir)
                if bits == ship:
                    pair_ok += 1
                else:
                    pair_differ += 1
                    st["pair_differ_basis:" + (basis or "none")] += 1
            p20 = p20_differ = p80 = p80_differ = 0
            for e in props:
                nm = names[e["index"] + 1].lower()
                pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
                fv, fe = usp.prop_front(pay)
                tl = usp.property_tail(pay, fe)
                if tl is None:
                    st["bad_property_tail"] += 1
                    continue
                _cat, flags, _refs = tl
                seen20 = bool(flags & PROP_NET)
                seen80 = bool(flags & PROP_PERSISTENT)
                if seen20:
                    p20 += 1
                if seen80:
                    p80 += 1
                if seen20 != (nm in ents):
                    p20_differ += 1
                if seen80 != (nm in pers):
                    p80_differ += 1
            row.update({"pair_ok": str(pair_ok), "pair_differ": str(pair_differ),
                        "p20": str(p20), "p20_differ": str(p20_differ),
                        "p80": str(p80), "p80_differ": str(p80_differ)})
            ok = (pair_differ == 0 and p20_differ == 0 and p80_differ == 0
                  and fn_entries + prop_entries == len(ents))
            row["verdict"] = "agree" if ok else "differ"
            st[row["verdict"]] += 1
            st["entries"] += len(ents)
            st["pair_ok"] += pair_ok
            st["p20"] += p20
            st["p80"] += p80
            rows.append(row)
    return rows, st


def write_csv(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([r.get(c, "") for c in COLUMNS])
    return path


def check(path):
    """Drive the two parsers and the property-bits rule synthetically, then validate the committed CSV."""
    base = ("class Probe extends Actor;\r\n"
            "replication\r\n"
            "{\r\n"
            "\t// a comment between entries\r\n"
            "\treliable if( bNetDirty && (Role==ROLE_Authority) )\r\n"
            "\t\tServerFoo, PropA,\r\n"
            "\t\t// ClientOnly,\r\n"
            "\t\tClientBar;\r\n"
            "\tunreliable if ( Role < ROLE_Authority )\r\n"
            "\t\tBaz;\r\n"
            "}\r\n"
            "persistent\r\n"
            "\tPropB, // commented out: PropC\r\n"
            "\tPropA;\r\n")
    ents = entry_names(base)
    if ents != {"serverfoo": 0xC0, "propa": 0xC0, "clientbar": 0xC0, "baz": 0x40}:
        print("FAIL uscript-replication: the block's entries read %r" % (ents,))
        return 1
    pers = persistent_names(base)
    if pers != {"propb", "propa"}:
        print("FAIL uscript-replication: the persistent list read %r" % (pers,))
        return 1
    bits = property_bits(base)
    if bits.get("propa") != 0x80020 or bits.get("propb") != 0x80000 or bits.get("serverfoo") != 0x20 \
            or bits.get("clientbar") != 0x20 or bits.get("baz") != 0x20 or "clientonly" in bits:
        print("FAIL uscript-replication: the property bits rule read %r" % (bits,))
        return 1
    if not block_present(base) or block_present("class A; // replication { } in a comment\r\n"):
        print("FAIL uscript-replication: block_present does not ignore a commented block")
        return 1
    if not os.path.exists(path):
        print("FAIL uscript-replication: %s is missing" % path)
        return 1
    n = 0
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        if rd.fieldnames != COLUMNS:
            print("FAIL uscript-replication: the artifact's header is %r" % (rd.fieldnames,))
            return 1
        for row in rd:
            n += 1
            if row["verdict"] != "agree":
                print("FAIL uscript-replication: %s.%s carries verdict %r"
                      % (row["package"], row["class"], row["verdict"]))
                return 1
            for col in ("pair_differ", "p20_differ", "p80_differ"):
                if row[col] != "0":
                    print("FAIL uscript-replication: %s.%s %s = %s"
                          % (row["package"], row["class"], col, row[col]))
                    return 1
            if int(row["fn_entries"]) + int(row["prop_entries"]) != int(row["entries"]):
                print("FAIL uscript-replication: %s.%s entries do not split into function and property names"
                      % (row["package"], row["class"]))
                return 1
            if row["block"] not in ("0", "1") or row["persistent"] not in ("0", "1"):
                print("FAIL uscript-replication: %s.%s carries a non-boolean block/persistent flag"
                      % (row["package"], row["class"]))
                return 1
            if int(row["p20"]) > int(row["props"]) or int(row["p80"]) > int(row["props"]):
                print("FAIL uscript-replication: %s.%s counts more flagged properties than records"
                      % (row["package"], row["class"]))
                return 1
    print("ok   uscript-replication: %d class(es) with a replication block, persistent list or replicated "
          "function; entries, function pairs and property bits agree; the parsers read a synthetic block" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory to walk")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = os.path.join(args.out, "replication_blocks.csv") if args.out else \
        os.path.join(ROOT, "inventory", "replication_blocks.csv")
    if args.check:
        if not os.path.isabs(path):
            path = os.path.join(ROOT, path)
        return check(path)
    if not args.census:
        print("FAIL uscript-replication: --census SYSTEM or --check is required")
        return 2
    rows, st = census(args.census)
    write_csv(path, rows)
    print("%d class row(s): %s; wrote %s"
          % (len(rows), ", ".join("%s %d" % (k, v) for k, v in sorted(st.items())), path))
    return 0 if st["agree"] == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
