#!/usr/bin/env python3
"""The constructs the shipped corpus never spells, and what the front end does with each (PLAN 6.1's last item).

`docs/PATH.md` puts one item of the compile stage at the head of the critical path: *ask the front end for a
construct it has never seen*. Every body `tools/uscript-emit.py` compiles is a body the shipped corpus already
contains, so its rules were all measured against a witness. A construct with **no witness** is the next class of
failure, and the answer is not another parser rule: it is what the front end *answers* when the text uses one --
a refusal that names the construct, a node it emits with no shipped bytes to compare against, or a traceback.

This tool measures the witness population from the source tree (`--tree`, the deduplicated `.uc` tree over the
2,319 classes) and then asks `tools/uscript-emit.py` about every construct whose witness is **absent**: the
lexer's own token tables decide what is a construct (`uscript-lex.py`'s `KEYWORDS` and `OPERATORS`), plus the
one statement *shape* the language has and the corpus never writes -- a bare nested block (`{ ... }` where a
statement starts) -- plus the four declaration modifiers the keyword table carries and the corpus never spells
(`public`, `expands`, `repnotify`, `returns`), which are probed on `functions_of`, the declaration scan the
emitter itself uses. The constructs the corpus *does* spell are carried in the same table as controls: a census
that reports zeroes everywhere would agree with a counter that finds nothing.

    python3 tools/uscript-constructs.py --tree "$WORK/scripts-dedup" -o inventory
    python3 tools/uscript-constructs.py --write-doc docs/COMPILE.md

What the outcome column means (the probe is one synthetic class, `Probe`, with one function per body construct):

* `emits <hex> (<model>)` -- the emitter produced bytes. With no shipped body to compare against this is a rule's
  output, not a verified encoding; it says the rule exists and is reachable.
* `refused: <reason>` -- the emitter refused; `named` records whether the reason's text carries the construct's
  own spelling. A refusal that does not name it is a diagnostic defect (the operator is declined as "a call the
  statement walk cannot bound"), and the gate holds that no body construct refuses anonymously.
* `crash: <Type>: <message>` -- an exception escaped; there are none.
* `declared` / `missed` -- for a declaration modifier, whether `functions_of` reads the declaration at all.

`--check` runs the counter and the probe on synthetic text with no tree, and holds the committed artifact's
shapes; `--check-doc` regenerates the page's block from the artifact. Neither reads the dump nor writes.
"""

import argparse
import csv
import importlib.util
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

MARKERS = ("<!-- generated:uscript-constructs -->", "<!-- /generated -->")
COLUMNS = ["construct", "kind", "witness", "corpus_count", "sample", "outcome", "detail", "engine_rows"]
# `space`, `comment`, `directive` and `macro` are the lexer's non-code kinds; everything else is a token the
# compiler sees. `decls.unbuilt_removed` is the emitter's own filter and is applied by its `tokens_of`, not here:
# the census counts the source as spelled, so an inactive arm is still text the corpus **wrote**.
SKIP = {"space", "comment", "directive", "macro"}
HEAD = ("class Probe extends Object;\n"
        "var int Health;\n"
        "var float F;\n"
        "var bool B;\n"
        "var string S;\n")
PROBE_CLASS = "probe"

# `tok` is the lexer kind whose tokens are counted (`keyword` or `op`); `shape` rows carry a counter instead.
# Every absent construct carries a `sample` and `ret`: the body of one synthetic function, and what the emitter
# does with it is read back (see `probe_construct`).
CONSTRUCTS = [
    # the compound-assignment operators this build installs no function for (`COMPOUND`'s absent six + `**=`)
    {"name": "%=", "kind": "operator", "tok": "op", "witness": "%=", "ret": "", "sample": "Health %= 3;"},
    {"name": "&=", "kind": "operator", "tok": "op", "witness": "&=", "ret": "", "sample": "Health &= 3;"},
    {"name": "|=", "kind": "operator", "tok": "op", "witness": "|=", "ret": "", "sample": "Health |= 3;"},
    {"name": "^=", "kind": "operator", "tok": "op", "witness": "^=", "ret": "", "sample": "Health ^= 3;"},
    {"name": "<<=", "kind": "operator", "tok": "op", "witness": "<<=", "ret": "", "sample": "Health <<= 1;"},
    {"name": ">>=", "kind": "operator", "tok": "op", "witness": ">>=", "ret": "", "sample": "Health >>= 1;"},
    {"name": "**=", "kind": "operator", "tok": "op", "witness": "**=", "ret": "", "sample": "Health **= 2;"},
    {"name": "~~", "kind": "operator", "tok": "op", "witness": "~~", "ret": "int", "sample": "return ~~Health;"},
    {"name": "?", "kind": "operator", "tok": "op", "witness": "?", "ret": "int", "sample": "return B ? 1 : 2;"},
    {"name": "#", "kind": "operator", "tok": "op", "witness": "#", "ret": "int", "sample": "return Health # 3;"},
    {"name": "->", "kind": "operator", "tok": "op", "witness": "->", "ret": "int", "sample": "return Health -> 1;"},
    {"name": "...", "kind": "operator", "tok": "op", "witness": "...", "ret": "int", "sample": "return Health ...;"},
    {"name": "not", "kind": "keyword", "tok": "keyword", "witness": "not", "ret": "bool", "sample": "return not B;"},
    {"name": "nested-block", "kind": "shape", "witness": "{ after ; { }", "ret": "",
     "sample": "{ Health = 1; }"},
    {"name": "public", "kind": "modifier", "tok": "keyword", "witness": "public", "ret": "int",
     "sample": "function public int ModFn() { return 1; }"},
    {"name": "expands", "kind": "modifier", "tok": "keyword", "witness": "expands", "ret": "int",
     "sample": "function expands int ModFn() { return 1; }"},
    {"name": "repnotify", "kind": "modifier", "tok": "keyword", "witness": "repnotify", "ret": "int",
     "sample": "function repnotify int ModFn() { return 1; }"},
    {"name": "returns", "kind": "modifier", "tok": "keyword", "witness": "returns", "ret": "int",
     "sample": "function returns int ModFn() { return 1; }"},
    # controls: constructs the corpus does spell, counted by the same pass (a zero everywhere means a broken counter)
    {"name": "+=", "kind": "control", "tok": "op", "witness": "+="},
    {"name": "$=", "kind": "control", "tok": "op", "witness": "$="},
    {"name": "<<", "kind": "control", "tok": "op", "witness": "<<"},
    {"name": ">>>", "kind": "control", "tok": "op", "witness": ">>>"},
    {"name": "~=", "kind": "control", "tok": "op", "witness": "~="},
    {"name": "**", "kind": "control", "tok": "op", "witness": "**"},
    {"name": "switch", "kind": "control", "tok": "keyword", "witness": "switch"},
    {"name": "do", "kind": "control", "tok": "keyword", "witness": "do"},
    {"name": "until", "kind": "control", "tok": "keyword", "witness": "until"},
    {"name": "foreach", "kind": "control", "tok": "keyword", "witness": "foreach"},
    {"name": "goto", "kind": "control", "tok": "keyword", "witness": "goto"},
    {"name": "assert", "kind": "control", "tok": "keyword", "witness": "assert"},
]
# The set the artifact must report absent: the census's answer, so an artifact that silently widens or narrows it
# fails the gate. 17 tokens + the bare block.
ABSENT = sorted(r["name"] for r in CONSTRUCTS if r["kind"] != "control")


def engine_symbols():
    """`{spelling: rows}` over `inventory/native_operators.csv`: how many operator declarations the engine writes.

    A spelling with **0** here is not an operator of this build at all: `Core.Object` declares no row for it, so
    the compiler has no function to call and the front end's refusal is the language's limit rather than a gap.
    The controls (`+=`, `$=`, `<<`, `>>>`, `~=`, `**`) are in the same table, so a zero elsewhere is a reading.
    """
    path = os.path.join(ROOT, "inventory", "native_operators.csv")
    counts = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                sym = (r.get("symbol") or "").strip().lower()
                counts[sym] = counts.get(sym, 0) + 1
    except OSError:
        return {}
    return counts


def engine_rows_for(row, counts):
    """The table's rows for a construct row's spelling, blank for a shape or a declaration modifier."""
    if not row.get("tok"):
        return ""
    return str(counts.get(row["witness"].lower(), 0))


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _lexer():
    return _module("uscript_lex", "uscript-lex.py")


def _emitter():
    return _module("uscript_emit", "uscript-emit.py")


def code_tokens(lexer, text):
    """`(kind, value)` for every token the compiler reads: the lexer's non-skip kinds, in order."""
    toks, _bad = lexer.lex(text)
    return [(k, text[s:e]) for k, s, e in toks if k not in SKIP]


def count_nested_block(vals):
    """A bare block where a statement starts: a `{` whose previous token is `;`, `{` or `}`.

    That is the one *shape* in this table: the tokens are common, the sequence is not. `if (X) {` has `)` before
    its brace, `else {` has a keyword, a function body has `)`, a `state F {` has an identifier.
    """
    n = 0
    for i, (k, v) in enumerate(vals):
        if k == "op" and v == "{" and i > 0 and vals[i - 1][1] in (";", "{", "}"):
            n += 1
    return n


def count_stream(vals, row):
    if row["kind"] == "shape":
        return count_nested_block(vals)
    w = row["witness"].lower()
    return sum(1 for k, v in vals if k == row["tok"] and v.lower() == w)


def census(tree, constructs=None):
    """`{name: count}` over every `.uc` file under `tree`, by the lexer's own token classes."""
    lexer = _lexer()
    rows = constructs if constructs is not None else CONSTRUCTS
    counts = {r["name"]: 0 for r in rows}
    files = 0
    for dirpath, _dirs, names in os.walk(tree):
        for name in sorted(names):
            if not name.lower().endswith(".uc"):
                continue
            files += 1
            path = os.path.join(dirpath, name)
            with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as fh:
                vals = code_tokens(lexer, fh.read())
            for r in rows:
                counts[r["name"]] += count_stream(vals, r)
    return counts, files


def probe_construct(em, row):
    """`(outcome, detail)` for one absent construct: one synthetic function, emitted or refused or crashed.

    The class text is split so a modifier probe is the declaration itself (there is no body construct to ask about)
    and a body probe wraps the sample in `function <ret> ProbeFn() { <sample> }`. `functions_of` is the emitter's
    own declaration scan, so a declaration it misses is reported as missed rather than compiled from a guess.
    """
    if row["kind"] == "modifier":
        text = HEAD + row["sample"] + "\n"
        decls = {f[1].lower(): (f[2], f[3], f[4]) for f in em.functions_of(text)}
        if "modfn" not in decls:
            return "missed", "functions_of reads no declaration"
        ret = decls["modfn"][0]
        return ("declared" if ret == row["ret"] else "misread"), "functions_of: rettype %r" % ret
    text = HEAD + "function %s ProbeFn() { %s }\n" % (row["ret"], row["sample"])
    decls = {f[1].lower(): (f[2], f[3], f[4]) for f in em.functions_of(text)}
    if "probefn" not in decls:
        return "not-declared", "functions_of reads no declaration"
    rettype, body, is_native = decls["probefn"]
    env = dict(em.ENV)
    try:
        out, model, _shape = em.emit_body(body, rettype, env, is_native)
    except em.Refused as exc:
        return "refused", str(exc)
    except Exception as exc:                                        # noqa: BLE001 - a crash is an outcome here
        return "crash", "%s: %s" % (type(exc).__name__, exc)
    return "emits", "%s (%s)" % (out.hex(), model)


def names_construct(row, detail):
    """True when a refusal's text carries the construct's own spelling -- the diagnostic names what it declined."""
    if row["kind"] == "shape":
        return False
    return row["witness"].lower() in (detail or "").lower()


def measure(tree, constructs=None):
    """The artifact rows: census count for every construct, and the emitter's answer for every absent one."""
    em = _emitter()
    rows_in = constructs if constructs is not None else CONSTRUCTS
    counts, files = census(tree, rows_in)
    engine = engine_symbols()
    out = []
    for r in rows_in:
        row = {"construct": r["name"], "kind": r["kind"], "witness": r["witness"], "corpus_count": str(counts[r["name"]]),
               "sample": r.get("sample", ""), "outcome": "", "detail": "",
               "engine_rows": engine_rows_for(r, engine)}
        if r["kind"] == "control":
            row["outcome"] = "control"
        elif counts[r["name"]] == 0:
            outcome, detail = probe_construct(em, r)
            row["outcome"] = outcome
            row["detail"] = detail
        else:
            row["outcome"] = "spelled"
            row["detail"] = "%d token(s) in the tree" % counts[r["name"]]
        out.append(row)
    return out, files


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def block(rows):
    """The page block: a sentence of totals, then one row per construct the corpus never spells."""
    absent = [r for r in rows if r["kind"] != "control" and r["corpus_count"] == "0"]
    controls = [r for r in rows if r["kind"] == "control"]
    refused = [r for r in absent if r["outcome"] == "refused"]
    named = [r for r in refused if r["detail"] and r["witness"].lower() in r["detail"].lower()]
    emitted = [r for r in absent if r["outcome"] == "emits"]
    declared = [r for r in absent if r["outcome"] in ("declared", "misread", "missed")]
    lines = []
    lines.append("**%d constructs the corpus never spells** — %d refuse (%d of them naming their own spelling in the"
                 " reason), %d emit bytes, and %d are declaration modifiers the declaration scan reads; %d spelled"
                 " controls count through the same pass."
                 % (len(absent), len(refused), len(named), len(emitted), len(declared), len(controls)))
    refused_rows = sum(int(r.get("engine_rows") or 0) for r in refused)
    shown = ", ".join("`%s` %s" % (r["construct"], r["engine_rows"]) for r in controls
                      if (r.get("engine_rows") or "") not in ("", "0"))
    lines.append("**The refusals are the build's own limit.** The %d refused spellings are %d rows of the engine's "
                 "operator table between them (`inventory/native_operators.csv`, counted per spelling): `Core.Object` "
                 "declares no function for any of them, while the same count reads %s for the spelled controls."
                 % (len(refused), refused_rows, shown))
    lines.append("")
    lines.append("| construct | kind | witness | corpus | sample | engine rows | the emitter's answer |")
    lines.append("|---|---|---|---:|---|---:|---|")
    for r in absent:
        answer = r["outcome"]
        if answer == "refused":
            answer = "refused: %s" % r["detail"].replace("`", "'").replace("|", "\\|")
        elif answer == "emits":
            answer = "emits %s" % r["detail"]
        elif answer in ("declared", "missed", "misread"):
            answer = "%s (%s)" % (answer, r["detail"])
        lines.append("| `%s` | %s | `%s` | %s | `%s` | %s | %s |"
                     % (r["construct"], r["kind"], r["witness"], r["corpus_count"],
                        (r["sample"] or r["witness"]).replace("|", "\\|"),
                        r.get("engine_rows") or "-", answer))
    return "\n".join(lines)


def write_doc(path, rows):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    start = text.find(MARKERS[0])
    end = text.find(MARKERS[1], start) if start >= 0 else -1
    if start < 0 or end < 0:
        print("FAIL uscript-constructs: %s carries no generated block" % path)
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
        print("FAIL uscript-constructs: %s carries no generated block" % path)
        return 1
    have = text[start + len(MARKERS[0]):end].strip("\n")
    if have != block(rows):
        print("FAIL uscript-constructs: the block in %s is not the artifact's" % path)
        return 1
    print("ok   uscript-constructs: the page's block is the artifact's")
    return 0


def check(args):
    """Synthetic corpus and synthetic class probes: no tree, no dump, no writes."""
    lexer = _lexer()
    em = _emitter()
    body = ("class A extends Object;\n"
            "var int Health;\n"
            "var bool B;\n"
            "function int F() { if (B) { Health %= 3; } return Health; }\n"
            "function int G() { { Health = 1; } return Health; }\n")
    vals = code_tokens(lexer, body)
    pct = {"name": "%=", "kind": "operator", "tok": "op", "witness": "%="}
    if count_stream(vals, pct) != 1:
        print("FAIL uscript-constructs: the synthetic `%%=` count is %d, want 1" % count_stream(vals, pct))
        return 1
    block_row = {"name": "nested-block", "kind": "shape", "witness": ""}
    got = count_stream(vals, block_row)
    if got != 1:
        print("FAIL uscript-constructs: the synthetic nested block counts %d, want 1 (the `if (B) {` is not one)"
              % got)
        return 1
    absent_row = {"name": "**=", "kind": "operator", "tok": "op", "witness": "**=", "ret": "",
                  "sample": "Health **= 2;"}
    if count_stream(vals, absent_row) != 0:
        print("FAIL uscript-constructs: a construct absent from the synthetic text counted a witness")
        return 1
    outcome, detail = probe_construct(em, absent_row)
    if outcome != "refused" or not names_construct(absent_row, detail):
        print("FAIL uscript-constructs: a `**=` probe answered %s: %s" % (outcome, detail))
        return 1
    shape_row = {"name": "nested-block", "kind": "shape", "witness": "", "ret": "", "sample": "{ Health = 1; }"}
    outcome, detail = probe_construct(em, shape_row)
    if outcome != "emits":
        print("FAIL uscript-constructs: a bare nested block probe answered %s: %s" % (outcome, detail))
        return 1
    for mod in ("public", "repnotify", "expands", "returns"):
        mod_row = {"name": mod, "kind": "modifier", "tok": "keyword", "witness": mod, "ret": "int",
                   "sample": "function %s int ModFn() { return 1; }" % mod}
        outcome, detail = probe_construct(em, mod_row)
        if outcome != "declared":
            print("FAIL uscript-constructs: the `%s` modifier probe answered %s: %s" % (mod, outcome, detail))
            return 1
    # the counter on a corpus that is a file, through the same walk the tree takes
    path = os.path.join(ROOT, "inventory", "uscript_constructs.csv")
    if not os.path.exists(path):
        print("FAIL uscript-constructs: no artifact at %s" % path)
        return 1
    rows = read_csv(path)
    if list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-constructs: the artifact's columns are %r" % (list(rows[0].keys()),))
        return 1
    have = sorted(r["construct"] for r in rows if r["kind"] != "control" and r["corpus_count"] == "0")
    if have != ABSENT:
        print("FAIL uscript-constructs: the artifact's absent set is %r, the table's is %r" % (have, ABSENT))
        return 1
    bad = [r["construct"] for r in rows if r["kind"] != "control" and r["corpus_count"] == "0"
           and r["outcome"] not in ("refused", "emits", "declared", "misread", "missed", "crash")]
    if bad:
        print("FAIL uscript-constructs: %d absent row(s) carry no outcome: %r" % (len(bad), bad[:6]))
        return 1
    anonymous = [r["construct"] for r in rows
                 if r["kind"] in ("operator", "keyword") and r["outcome"] == "refused"
                 and r["witness"].lower() not in r["detail"].lower()]
    if anonymous:
        print("FAIL uscript-constructs: %d refusal(s) do not name the construct: %r" % (len(anonymous), anonymous))
        return 1
    if not any(int(r["corpus_count"]) > 0 for r in rows if r["kind"] == "control"):
        print("FAIL uscript-constructs: no control counted a witness -- the counter is not reading the tree")
        return 1
    # the engine's own operator table is the second reading: rejections with rows are front-end gaps, not limits
    engine = engine_symbols()
    if not engine:
        print("FAIL uscript-constructs: no operator table at inventory/native_operators.csv")
        return 1
    if engine_rows_for({"tok": "op", "witness": "+="}, {"+=": 5}) != "5" or engine_rows_for({"witness": "x"}, {}) != "":
        print("FAIL uscript-constructs: engine_rows_for misreads a token row or a shape")
        return 1
    spec = {r["name"]: r for r in CONSTRUCTS}
    for r in rows:
        want = engine_rows_for(spec[r["construct"]], engine)
        if r["engine_rows"] != want:
            print("FAIL uscript-constructs: %s engine_rows %r, the table says %r"
                  % (r["construct"], r["engine_rows"], want))
            return 1
    # the emitter is asked again for every absent row: a rule change that moves an answer fails here
    for r in rows:
        if r["kind"] == "control" or r["corpus_count"] != "0":
            continue
        outcome, detail = probe_construct(em, spec[r["construct"]])
        if outcome != r["outcome"] or detail != r["detail"]:
            print("FAIL uscript-constructs: %s re-probes as %s (%s), the artifact holds %s (%s)"
                  % (r["construct"], outcome, detail, r["outcome"], r["detail"]))
            return 1
    print("ok   uscript-constructs: %d absent constructs, %d rows, the probe answers each and names what it refuses"
          % (len(ABSENT), len(rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", help="the deduplicated .uc tree (2,319 classes)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", metavar="PAGE")
    ap.add_argument("--check-doc", metavar="PAGE")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    artifact = os.path.join(args.out, "uscript_constructs.csv")
    if args.check_doc:
        if not os.path.exists(artifact):
            print("FAIL uscript-constructs: no artifact at %s" % artifact)
            return 1
        return check_doc(args.check_doc, read_csv(artifact))
    if args.write_doc and not args.tree:
        if not os.path.exists(artifact):
            print("FAIL uscript-constructs: no artifact at %s" % artifact)
            return 1
        return write_doc(args.write_doc, read_csv(artifact))
    if not args.tree:
        print("FAIL uscript-constructs: --tree is required (the corpus does not live in the repo)")
        return 2
    if not os.path.isdir(args.tree):
        print("FAIL uscript-constructs: no tree at %s" % args.tree)
        return 2
    rows, files = measure(args.tree)
    os.makedirs(args.out, exist_ok=True)
    write_csv(artifact, rows)
    print("%-14s %-9s %6s  %s" % ("construct", "kind", "count", "outcome"))
    for r in rows:
        print("%-14s %-9s %6s  %s %s" % (r["construct"], r["kind"], r["corpus_count"], r["outcome"],
                                         r["detail"][:64]))
    absent = [r for r in rows if r["kind"] != "control" and r["corpus_count"] == "0"]
    anonymous = [r["construct"] for r in absent if r["kind"] in ("operator", "keyword")
                 and r["outcome"] == "refused" and r["witness"].lower() not in r["detail"].lower()]
    crashers = [r["construct"] for r in absent if r["outcome"] == "crash"]
    print("%d file(s), %d constructs, %d never spelled, %d refusal(s) unnamed, %d crash(es)"
          % (files, len(rows), len(absent), len(anonymous), len(crashers)))
    print("wrote " + artifact)
    if args.write_doc:
        write_doc(args.write_doc, rows)
    return 0 if not anonymous and not crashers else 1


if __name__ == "__main__":
    sys.exit(main())
