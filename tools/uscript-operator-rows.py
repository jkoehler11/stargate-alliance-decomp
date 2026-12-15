#!/usr/bin/env python3
"""The operator rows the engine declares and the corpus never exercises (PLAN 6.1 / U52's next question).

`tools/uscript-constructs.py` answered what the front end does with a *spelling* the corpus never writes: the 13
absent operators and the `not` keyword are refused by name because `Core.Object` declares no operator row for
them. That leaves the other half of the question: an operator the engine **does** declare -- `native(133) static
final operator(34) byte *= ( out byte A, byte B )` -- whose *typing* the shipped 1,200 classes never instantiate.
Its row is in `inventory/native_operators.csv` (110 declarations, 107 of them carrying a `native(N)` token) and its
token is an opcode the VM dispatches, so `inventory/native_opcodes.csv` (the disassembler's site census over the
placed bodies) says whether any shipped body writes it.

This tool joins the two, counts the spellings in the source tree as a second witness (a symbol can be spelled on
another type row), and asks `tools/uscript-emit.py` each token-bearing row a synthetic witness *typed by the row's
own declaration* -- a binary pair `return A <sym> B;`, a compound `A <sym> B;` whose first parameter is `out`, a
one-operand `return <sym>A;` (pre) or `return A<sym>;` (post). Struct-typed operands go through the `friendly`
table the way a real class resolves them (`struct` plus the declared word `Vector`/`Rotator`/`Color`), so the probe
drives the same path a class does. The answer recorded per row is the emitted bytes and where the declared token's
own encoding sits in them (a byte `0x70..0xff`, above that `0x60 + (token >> 8), token & 0xff`).

    python3 tools/uscript-operator-rows.py --tree "$WORK/scripts-dedup" -o inventory
    python3 tools/uscript-operator-rows.py --write-doc docs/COMPILE.md

`--check` re-probes every committed row (a rule change in the emitter moves it, so the gate catches drift), checks
the site column against `inventory/native_opcodes.csv` and drives the parser/witness/encoding helpers on synthetic
rows; it reads no dump and writes nothing. `--check-doc` regenerates the page block from the committed artifact.
"""

import argparse
import csv
import importlib.util
import os
import re
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

MARKERS = ("<!-- generated:operator-rows -->", "<!-- /generated -->")
COLUMNS = ["symbol", "composed", "token", "head", "sites", "witnessed", "text_uses", "witness", "emitted",
           "token_at", "outcome", "detail"]
ARTIFACT = "uscript_operator_rows.csv"

# A synthetic class's properties, one per (type, side). Struct-typed operands are `struct` on the record and
# resolved through `friendly` exactly as `inventory/class_properties.csv` resolves a real class's property.
TYPES = ("int", "byte", "bool", "float", "string", "vector", "rotator", "color", "object", "name")
STRUCT_WORD = {"vector": "Vector", "rotator": "Rotator", "color": "Color"}
PROP_OF = {(t, side): "p%s%d" % (t, side) for t in TYPES for side in (1, 2)}

# Words the source spells in its own case (`Cross`, `Dot`, `ClockwiseFrom`); the probe writes them lower-case.
WORD_SPELLING = {"dot": "dot", "cross": "cross", "clockwisefrom": "clockwisefrom"}

DECL_RE = re.compile(r"(?:(pre|post)operator|operator(?:\s*\(\d+\))?)\s+([A-Za-z<>]+)\s+(\S+)\s*\(([^)]*)\)")
MODS = ("out", "skip", "coerce", "optional", "const")


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _emitter():
    return _module("uscript_emit", "uscript-emit.py")


def _lexer():
    return _module("uscript_lex", "uscript-lex.py")


def token_head(token):
    """The bytes an operator node opens with for `token`: one byte 0x70..0xff, else `0x60+hi, lo`."""
    if 0x70 <= token <= 0xFF:
        return bytes([token])
    if token >= 0x100:
        return bytes([0x60 + (token >> 8), token & 0xFF])
    return b""


def parse_declaration(decl):
    """`(form, ret, sym, [(mods, type, name), ...])` from a declaration, or None for a shape this tool does not type.

    `form` is `pre`, `post` or `bin`. The modifiers are kept per parameter because `out` is what separates a
    compound assignment from a binary node.
    """
    m = DECL_RE.search(decl or "")
    if not m:
        return None
    form, ret, sym, args = m.group(1) or "bin", m.group(2).lower(), m.group(3), m.group(4)
    params = []
    for part in args.split(","):
        words = part.replace(",", " ").split()
        if len(words) < 2:
            return None
        mods = []
        while words and words[0].lower() in MODS:
            mods.append(words.pop(0).lower())
        if not words:
            return None
        params.append((mods, words[0].lower(), words[1]))
    if not params or len(params) > 2:
        return None
    return form, ret, sym, params


def witness_for(row):
    """`(rettype, body_text)` for one row: a synthetic witness typed by the row's own declaration, or None."""
    parsed = parse_declaration(row.get("declaration") or "")
    if not parsed:
        return None
    form, ret, sym, params = parsed
    spell = WORD_SPELLING.get(sym.lower(), sym)
    if len(params) == 1:
        ptype = params[0][1]
        name = PROP_OF.get((ptype, 1))
        if not name:
            return None
        if form == "post":
            return ret, "return %s%s;" % (name, spell)
        return ret, "return %s%s;" % (spell, name)
    t1, t2 = params[0][1], params[1][1]
    a, b = PROP_OF.get((t1, 1)), PROP_OF.get((t2, 2))
    if not a or not b:
        return None
    if "out" in params[0][0]:
        return ret, "%s %s %s;" % (a, spell, b)
    return ret, "return %s %s %s;" % (a, spell, b)


def probe_env(em):
    """A `Probe` class scope: one property per type, struct-typed ones resolved through `friendly`."""
    props, friendly = {}, {}
    for i, t in enumerate(TYPES):
        for side in (1, 2):
            nm = PROP_OF[(t, side)]
            if t in STRUCT_WORD:
                props[nm] = (0x01, 501 + i * 4 + side, "struct")
                friendly[("probe", "probe", nm)] = STRUCT_WORD[t]
            else:
                props[nm] = (0x01, 501 + i * 4 + side, t)
    scope = dict(em.SCOPE, props=props, locals={}, consts={}, friendly=friendly,
                 chain={("probe", "probe"): ("", "")}, pack="probe", cls="probe")
    return dict(em.ENV, scope=scope)


def probe_head(rettype=None):
    lines = ["class Probe extends Object;"]
    for t in TYPES:
        for side in (1, 2):
            lines.append("var %s %s;" % (t, PROP_OF[(t, side)]))
    return "\n".join(lines) + "\n"


def probe_row(em, env, row):
    """`(outcome, emitted_hex, token_at, detail)` for one row: what the emitter writes for its own witness.

    `row` is the declaration record (`declaration`, `native_token`), the shape `inventory/native_operators.csv`
    carries.
    """
    tok = (row.get("native_token") or "").strip()
    head = token_head(int(tok)) if tok.isdigit() else b""
    w = witness_for(row)
    if not w:
        return "untyped", "", "", "the declaration's parameter types do not form a synthetic witness"
    rettype, body = w
    text = probe_head(rettype) + "function %s ProbeFn() { %s }\n" % (rettype, body)
    decls = {f[1].lower(): (f[2], f[3], f[4]) for f in em.functions_of(text)}
    if "probefn" not in decls:
        return "not-declared", "", "", "functions_of reads no declaration"
    rt, b, is_native = decls["probefn"]
    use = env
    if not head:
        # A declaration with no `native(N)` index compiles to a `FinalFunction` on the operator's own record, and
        # the record is an **import** when the declaring class lives in another package -- so the witness is asked
        # with the record imported (the corpus's witness of that shape is `ClockwiseFrom`, `1c c5 04`).
        imports = dict(env.get("imports") or {})
        imports[(row.get("composed") or "").lower()] = [(-2, "Function")]
        use = dict(env, imports=imports)
    try:
        out, model, _shape = em.emit_body(b, rt, use, is_native)
    except em.Refused as exc:
        return "refused", "", "", str(exc)
    except Exception as exc:                                        # noqa: BLE001 - a crash is an outcome here
        return "crash", "", "", "%s: %s" % (type(exc).__name__, exc)
    if not head:
        return ("finalfunction", out.hex(), "",
                "no `native(N)` token: the compiler writes a `FinalFunction` on the operator's record (`1c` + index) "
                "once the record is imported, and no import without it")
    at = out.find(head)
    return "emits", out.hex(), str(at), model


def sites_by_token(path):
    """`{token: sites}` from `inventory/native_opcodes.csv`'s `index` column (the token a site dispatches)."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            idx = (r.get("index") or "").strip()
            if idx.isdigit():
                out[int(idx)] = out.get(int(idx), 0) + int(r.get("sites") or 0)
    return out


def text_counts(tree):
    """`{lower-case spelling: tokens}` over the deduplicated `.uc` tree.

    Operator tokens and word spellings (`Dot`, `Cross`, `ClockwiseFrom` are identifiers to the lexer) both count,
    so a word operator is read by the same column as a symbol one.
    """
    lexer = _lexer()
    counts = {}
    for dirpath, _dirs, names in os.walk(tree):
        for name in sorted(names):
            if not name.lower().endswith(".uc"):
                continue
            with open(os.path.join(dirpath, name), "r", encoding="utf-8", errors="surrogateescape",
                      newline="") as fh:
                text = fh.read()
            toks, _bad = lexer.lex(text)
            for kind, s, e in toks:
                if kind in ("op", "ident", "keyword"):
                    v = text[s:e].lower()
                    counts[v] = counts.get(v, 0) + 1
    return counts


def load_rows(path=None):
    """The 110 operator declarations, deduplicated by (symbol, composed, token) with the first declaration kept."""
    path = path or os.path.join(ROOT, "inventory", "native_operators.csv")
    seen, rows = set(), []
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = (r["symbol"], r["composed"], r.get("native_token", ""))
            if key in seen:
                continue
            seen.add(key)
            rows.append(r)
    return rows


def measure(tree):
    """The artifact rows: one per operator declaration, with its site count, text count and the emitter's answer."""
    em = _emitter()
    env = probe_env(em)
    sites = sites_by_token(os.path.join(ROOT, "inventory", "native_opcodes.csv"))
    counts = text_counts(tree)
    out = []
    for r in load_rows():
        token = (r.get("native_token") or "").strip()
        tok = int(token) if token.isdigit() else ""
        head = token_head(tok).hex() if tok != "" else ""
        row = {
            "symbol": r["symbol"],
            "composed": r["composed"],
            "token": str(tok),
            "head": head,
            "sites": str(sites.get(tok, 0)) if tok != "" else "",
            "witnessed": ("yes" if sites.get(tok, 0) > 0 else "no") if tok != "" else "",
            "text_uses": str(counts.get(r["symbol"].lower(), 0)),
            "witness": "",
            "emitted": "",
            "token_at": "",
            "outcome": "",
            "detail": "",
        }
        w = witness_for(r)
        if w:
            row["witness"] = w[1]
        outcome, emitted, at, detail = probe_row(em, env, r)
        row["outcome"], row["emitted"], row["token_at"], row["detail"] = outcome, emitted, at, detail
        out.append(row)
    return out


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def block(rows):
    """The page block: totals, then one row per operator declaration the corpus never dispatches."""
    indexed = [r for r in rows if r["token"]]
    unwitnessed = [r for r in indexed if r["witnessed"] == "no"]
    emits = [r for r in indexed if r["outcome"] == "emits"]
    matched = [r for r in emits if r["token_at"] in ("0", "1")]
    lines = []
    lines.append("**%d operator declarations the engine's `Core.Object` writes, %d carrying a `native(N)` token** — "
                 "%d have a site in the shipped bodies and %d have none. The front end composes a node for every one "
                 "of the %d indexed rows and writes the row's own token at its head on **%d of %d** (the %d witnessed "
                 "rows are the rule's control group); the %d tokenless rows write the `FinalFunction` on the "
                 "operator's own record once it is imported."
                 % (len(rows), len(indexed), len(indexed) - len(unwitnessed), len(unwitnessed),
                    len(indexed), len(matched), len(emits), len(emits) - len(unwitnessed), len(rows) - len(indexed)))
    lines.append("")
    lines.append("| symbol | composed | token | head | sites | text | witness | emitted | token at |")
    lines.append("|---|---|---:|---|---:|---:|---|---|---:|")
    for r in unwitnessed:
        lines.append("| `%s` | `%s` | %s | `%s` | %s | %s | `%s` | `%s` | %s |"
                     % (r["symbol"], r["composed"], r["token"], r["head"], r["sites"], r["text_uses"],
                        r["witness"].replace("|", "\\|"), r["emitted"], r["token_at"]))
    return "\n".join(lines)


def write_doc(path, rows):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    start = text.find(MARKERS[0])
    end = text.find(MARKERS[1], start) if start >= 0 else -1
    if start < 0 or end < 0:
        print("FAIL uscript-operator-rows: %s carries no generated block" % path)
        return 1
    new = text[:start + len(MARKERS[0])] + "\n" + block(rows) + "\n" + text[end:]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(new)
    print("wrote the generated block in " + path)
    return 0


def check_doc(path, rows):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    start = text.find(MARKERS[0])
    end = text.find(MARKERS[1], start) if start >= 0 else -1
    if start < 0 or end < 0:
        print("FAIL uscript-operator-rows: %s carries no generated block" % path)
        return 1
    have = text[start + len(MARKERS[0]):end].strip("\n")
    if have != block(rows):
        print("FAIL uscript-operator-rows: the block in %s is not the artifact's" % path)
        return 1
    print("ok   uscript-operator-rows: the page's block is the artifact's")
    return 0


def check(args):
    """Synthetic helpers and a re-probe of every committed row: no tree, no dump, no writes."""
    em = _emitter()
    env = probe_env(em)
    if token_head(0x85) != b"\x85" or token_head(142) != b"\x8e":
        print("FAIL uscript-operator-rows: a token under 0x100 is not one byte")
        return 1
    if token_head(297) != b"\x61\x29" or token_head(550) != b"\x62\x26":
        print("FAIL uscript-operator-rows: a token above 0xff is not 0x60+hi, lo")
        return 1
    if token_head(0x6f) != b"":
        print("FAIL uscript-operator-rows: a token below 0x70 has no encoding and the helper invented one")
        return 1
    rows_in = load_rows()
    by_name = {r["composed"]: r for r in rows_in}
    # the three witness shapes, from the declaration text
    cases = (("MultiplyEqual_ByteByte", "pbyte1 *= pbyte2;"),
             ("Add_IntInt", "return pint1 + pint2;"),
             ("AddAdd_PreByte", "return ++pbyte1;"),
             ("SubtractSubtract_Int", "return pint1--;"),
             ("Multiply_ColorFloat", "return pcolor1 * pfloat2;"))
    for composed, want in cases:
        w = witness_for(by_name[composed])
        if not w or w[1] != want:
            print("FAIL uscript-operator-rows: %s witness is %r, want %r" % (composed, w and w[1], want))
            return 1
    # an unwitnessed real row emits its own token, and a declaration whose type the probe cannot name is `untyped`
    prow = by_name["EqualEqual_RotatorRotator"]
    outcome, emitted, at, detail = probe_row(em, env, prow)
    if outcome != "emits" or at not in ("0", "1") or token_head(142).hex() not in emitted:
        print("FAIL uscript-operator-rows: an unwitnessed row answered %s (%s)" % (outcome, detail))
        return 1
    bad_row = {"symbol": "%%", "composed": "Percent_Fake", "native_token": "998",
               "declaration": "native(998) static final operator(20) quux %% ( quux A, quux B )"}
    if probe_row(em, env, bad_row)[0] != "untyped":
        print("FAIL uscript-operator-rows: a row with an unknown operand type was not refused as untyped")
        return 1
    # the committed artifact, against the table it was measured from
    path = os.path.join(ROOT, "inventory", ARTIFACT)
    if not os.path.exists(path):
        print("FAIL uscript-operator-rows: no artifact at %s" % path)
        return 1
    rows = read_csv(path)
    if not rows or list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-operator-rows: the artifact's columns are %r" % (list(rows[0].keys()) if rows else [],))
        return 1
    if sorted(r["composed"] for r in rows) != sorted(r["composed"] for r in rows_in):
        print("FAIL uscript-operator-rows: the artifact's rows are not the operator table's")
        return 1
    sites = sites_by_token(os.path.join(ROOT, "inventory", "native_opcodes.csv"))
    for r, src in zip(rows, rows_in):
        if r["symbol"] != src["symbol"] or r["composed"] != src["composed"]:
            print("FAIL uscript-operator-rows: row order disagrees at %s" % r["composed"])
            return 1
        if r["token"]:
            tok = int(r["token"])
            if r["sites"] != str(sites.get(tok, 0)):
                print("FAIL uscript-operator-rows: %s sites %s, the site census says %d"
                      % (r["composed"], r["sites"], sites.get(tok, 0)))
                return 1
            if r["head"] != token_head(tok).hex():
                print("FAIL uscript-operator-rows: %s head %s is not token %d's encoding" % (r["composed"], r["head"], tok))
                return 1
            outcome, emitted, at, detail = probe_row(em, env, src)
            if (outcome, emitted, at) != (r["outcome"], r["emitted"], r["token_at"]):
                print("FAIL uscript-operator-rows: %s re-probes as %s %s at %s, the artifact holds %s %s at %s"
                      % (r["composed"], outcome, emitted, at, r["outcome"], r["emitted"], r["token_at"]))
                return 1
        else:
            out2, em2, at2, detail2 = probe_row(em, env, src)
            if r["outcome"] != "finalfunction" or (out2, em2, at2) != (r["outcome"], r["emitted"], r["token_at"]):
                print("FAIL uscript-operator-rows: %s carries no token but re-probes as %s %s at %s, the artifact "
                      "holds %s %s at %s" % (r["composed"], out2, em2, at2, r["outcome"], r["emitted"], r["token_at"]))
                return 1
    unw = [r for r in rows if r["token"] and r["witnessed"] == "no"]
    bad = [r["composed"] for r in rows if r["token"] and r["outcome"] != "emits"]
    if bad:
        print("FAIL uscript-operator-rows: %d indexed row(s) do not emit: %s" % (len(bad), ", ".join(bad[:5])))
        return 1
    print("ok   uscript-operator-rows: %d declarations, %d unwitnessed rows, every indexed row re-probes to its "
          "declared token" % (len(rows), len(unw)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", help="the deduplicated .uc tree (2,319 classes), for the text-uses column")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", metavar="PAGE")
    ap.add_argument("--check-doc", metavar="PAGE")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    artifact = os.path.join(args.out, ARTIFACT)
    if args.check_doc:
        if not os.path.exists(artifact):
            print("FAIL uscript-operator-rows: no artifact at %s" % artifact)
            return 1
        return check_doc(args.check_doc, read_csv(artifact))
    if args.write_doc and not args.tree:
        if not os.path.exists(artifact):
            print("FAIL uscript-operator-rows: no artifact at %s" % artifact)
            return 1
        return write_doc(args.write_doc, read_csv(artifact))
    if not args.tree:
        print("FAIL uscript-operator-rows: --tree is required (the corpus does not live in the repo)")
        return 2
    if not os.path.isdir(args.tree):
        print("FAIL uscript-operator-rows: no tree at %s" % args.tree)
        return 2
    rows = measure(args.tree)
    os.makedirs(args.out, exist_ok=True)
    write_csv(artifact, rows)
    print("%-34s %6s %6s %5s  %s" % ("composed", "token", "sites", "text", "outcome"))
    for r in rows:
        print("%-34s %6s %6s %5s  %s %s" % (r["composed"], r["token"], r["sites"], r["text_uses"],
                                            r["outcome"], r["detail"][:48]))
    unw = [r for r in rows if r["token"] and r["witnessed"] == "no"]
    print("%d declarations, %d indexed, %d with no site in the shipped bodies, %d indexed rows refused"
          % (len(rows), len([r for r in rows if r["token"]]), len(unw),
             len([r for r in rows if r["token"] and r["outcome"] != "emits"])))
    print("wrote " + artifact)
    if args.write_doc:
        write_doc(args.write_doc, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
