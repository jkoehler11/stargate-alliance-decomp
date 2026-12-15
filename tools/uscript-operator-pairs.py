#!/usr/bin/env python3
"""The operator type pairs the declaration table holds and the pairs it does not (PLAN 6.1 / U52's residue).

`tools/uscript-operator-rows.py` asked the front end about the **rows** `Core.Object` declares: 107 token-bearing
declarations, each composing a node whose head is its own token. That census is keyed on declared rows, so it
cannot see the other half of U52's question -- a *pair of operand types the table lacks*: `byte != byte` is not a
declaration, `(byte, byte)` is not a key of `inventory/native_operators.csv`, and the compiler still writes
`EqualEqual_IntInt` with both sides promoted. `tools/uscript-emit.py --op-pairs PATH` records every resolution the
walk makes on its **emitting** path (`rule, symbol, typed_a, typed_b, row_a, row_b, token, sites, bodies`): the
pair the walk typed, the row the table answered, and which branch matched. This tool is that census's writer,
gate and page renderer.

Two sources are joined into one artifact:

* **corpus** -- the nodes the emitter resolved over the 11,689 walked bodies (`--from-emit`), counted per
  `(rule, symbol, typed pair, row)` with the bodies that carry them.
* **probe** -- a synthetic `Probe` class (one property per type, struct-typed ones through `friendly` like a real
  class) asked `_operator_types` for every `(symbol, pair)` over the ten types it declares, at a neutral site. A
  cell with no row and no rule is counted (`(census)` rows), not listed, so the artifact holds the answers.

    python3 tools/uscript-emit.py --tree "$WORK/scripts-dedup" --dump "$SYSTEM_DIR" -o "$WORK/emit" \\
        --op-pairs "$WORK/op_pairs.csv"
    python3 tools/uscript-operator-pairs.py --from-emit "$WORK/op_pairs.csv" -o inventory
    python3 tools/uscript-operator-pairs.py --write-doc docs/COMPILE.md

`--check` reads no dump and writes nothing: it validates the committed artifact against
`inventory/native_operators.csv` (declared column, row token) and **recomputes the whole probe half live**, so a
rule change in the emitter fails the gate naming the cell; `--check-doc` regenerates the page block from the
artifact alone.
"""

import argparse
import csv
import importlib.util
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

MARKERS = ("<!-- generated:operator-pairs -->", "<!-- /generated -->")
COLUMNS = ["source", "symbol", "typed_a", "typed_b", "typed_declared", "row_a", "row_b", "token", "rule",
           "sites", "bodies"]
ARTIFACT = "uscript_operator_pairs.csv"
EMIT_FIELDS = ["rule", "symbol", "typed_a", "typed_b", "row_a", "row_b", "token", "sites", "bodies"]

# The probe's types: the same ten `uscript-operator-rows.py` declares, so the two probes ask the same vocabulary.
TYPES = ("int", "byte", "bool", "float", "string", "vector", "rotator", "color", "object", "name")
STRUCT_WORD = {"vector": "Vector", "rotator": "Rotator", "color": "Color"}
PROP_OF = {(t, side): "p%s%d" % (t, side) for t in TYPES for side in (1, 2)}

# What each branch of `_operator_types` is, in one line: the page's table is these rows and the counts beside them.
RULES = (
    ("exact", "the typed pair is a row of the declaration table"),
    ("numeric", "`byte` promoted to `int` (or a class name to `object`), then the promoted pair's row"),
    ("int-promoted", "an `int` side promoted to `float` and the `(float, float)` row used (right side, then left, then both)"),
    ("compound-target", "a compound assignment's row chosen by the target's declared type"),
    ("byte-compound", "a compound assignment on a `byte` keeps the `(byte, byte)` row"),
    ("float-site", "a `float` site retypes an all-`int` pair to the `(float, float)` row"),
    ("promote-both", "a promoted subtree takes the `(float, float)` row of a both-`int` pair"),
    ("string-cast", "the `(string, string)` row with the non-string side cast by the image's cast table"),
    ("sole-row-bool", "a side the walk cannot type under a symbol the table declares once (`&&`, `||`, `^^`)"),
    ("no-index", "a declaration with no `native(N)` token: a `FinalFunction` on the operator's own record"),
    ("untyped", "no operator row: a struct comparison (the struct path) in the corpus, or a pair the table declines"),
)
RULE_TEXT = dict(RULES)


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _emitter():
    return _module("uscript_emit", "uscript-emit.py")


def declared_pairs(em=None):
    """`{(symbol, a, b): token}` for every binary row the declaration table holds (token '' for a tokenless row)."""
    em = em or _emitter()
    out = {}
    for (sym, a, b), (token, _ret) in em._operators().items():
        out[(sym, a, b)] = str(token)
    for (sym, a, b) in em._operator_fn():
        out.setdefault((sym, a, b), "")
    return out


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


def probe_matrix(em=None):
    """`(rows, probed, untyped, missed)` -- the front end's answer for every (symbol, pair) of `TYPES`."""
    em = em or _emitter()
    env = probe_env(em)
    syms = sorted({k[0] for k in em._operators()} | {k[0] for k in em._operator_fn()})
    rows, probed, untyped, missed = [], 0, 0, []
    for sym in syms:
        for a in TYPES:
            for b in TYPES:
                text = "p%s1 %s p%s2" % (a, sym, b)
                toks = em.tokens_of(text)
                if toks is None:
                    missed.append((sym, a, b, "no tokens"))
                    continue
                probed += 1
                res = em._operator_types(toks, env)
                rec = em.OP_RESULT[0]
                if res is None or rec is None:
                    missed.append((sym, a, b, "no resolution"))
                    continue
                rule, s, ta, tb, ra, rb, tok = rec
                if rule == "untyped":
                    untyped += 1
                    continue
                rows.append({"source": "probe", "symbol": s, "typed_a": ta, "typed_b": tb, "typed_declared": "",
                             "row_a": ra, "row_b": rb, "token": "" if tok is None else str(tok), "rule": rule, "sites": "", "bodies": ""})
    return rows, probed, untyped, missed


def read_emit(path):
    """The corpus rows of the artifact from the emitter's own `--op-pairs` CSV."""
    with open(path, newline="", encoding="utf-8") as fh:
        raw = list(csv.DictReader(fh))
    for r in raw:
        if list(r.keys()) != EMIT_FIELDS:
            raise ValueError("emit census columns are %r" % (list(r.keys()),))
    return raw


def sort_rows(rows):
    return sorted(rows, key=lambda r: (r["source"], r["symbol"], r["typed_a"], r["typed_b"], r["rule"],
                                       r["row_a"], r["row_b"]))


def build(emit_path, em=None):
    """The artifact rows: the corpus census marked against the table, then the live probe matrix."""
    em = em or _emitter()
    decl = declared_pairs(em)
    rows = []
    for r in read_emit(emit_path):
        key = (r["symbol"], r["typed_a"], r["typed_b"])
        rows.append({"source": "corpus", "symbol": r["symbol"], "typed_a": r["typed_a"], "typed_b": r["typed_b"],
                     "typed_declared": "yes" if key in decl else "no", "row_a": r["row_a"], "row_b": r["row_b"],
                     "token": r["token"], "rule": r["rule"], "sites": r["sites"], "bodies": r["bodies"]})
    probe, probed, untyped, missed = probe_matrix(em)
    if missed:
        raise ValueError("the probe recorded %d cell(s) as nothing or as more than one resolution: %r"
                         % (len(missed), missed[:5]))
    decl_probe = []
    for r in probe:
        key = (r["symbol"], r["typed_a"], r["typed_b"])
        decl_probe.append(dict(r, typed_declared="yes" if key in decl else "no"))
    rows.extend(decl_probe)
    rows.append({"source": "probe", "symbol": "(census)", "typed_a": "", "typed_b": "", "typed_declared": "",
                 "row_a": "", "row_b": "", "token": "", "rule": "probed", "sites": str(probed), "bodies": ""})
    rows.append({"source": "probe", "symbol": "(census)", "typed_a": "", "typed_b": "", "typed_declared": "",
                 "row_a": "", "row_b": "", "token": "", "rule": "untyped", "sites": str(untyped), "bodies": ""})
    return sort_rows(rows)


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _int(s):
    return int(s) if str(s).strip().isdigit() else None


def token_sites():
    """`{token: sites}` from `inventory/native_opcodes.csv` (the disassembler's own site census)."""
    path = os.path.join(ROOT, "inventory", "native_opcodes.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            i = (r.get("index") or "").strip()
            if i.isdigit():
                out[int(i)] = out.get(int(i), 0) + int(r.get("sites") or 0)
    return out


def block(rows):
    """The page block: totals by rule, the join to the token census, then the pairs the table lacks."""
    corpus = [r for r in rows if r["source"] == "corpus"]
    probe = [r for r in rows if r["source"] == "probe" and r["symbol"] != "(census)"]
    cens = {r["rule"]: _int(r["sites"]) for r in rows if r["source"] == "probe" and r["symbol"] == "(census)"}
    probed, untyped = cens.get("probed") or 0, cens.get("untyped") or 0
    sites = sum(_int(r["sites"]) or 0 for r in corpus)
    declared_sites = sum(_int(r["sites"]) or 0 for r in corpus if r["typed_declared"] == "yes")
    pairs = {(r["symbol"], r["typed_a"], r["typed_b"]) for r in corpus}
    lines = []
    lines.append("**%d operator node(s) resolved over the corpus's 11,689 bodies** across %d distinct typed pair(s) -- "
                 "**%d** on a pair the declaration table holds and **%d** on one it does not, each through a named "
                 "rule. The neutral-site probe asks the same question of every `(symbol, pair)` over the probe's "
                 "%d types: **%d** cells, %d resolve and **%d** have neither a row nor a rule."
                 % (sites, len(pairs), declared_sites, sites - declared_sites, len(TYPES), probed, len(probe),
                    untyped))
    lines.append("")
    lines.append("| rule | what it is | corpus nodes | pairs | pairs the table lacks | probe cells |")
    lines.append("|---|---|---:|---:|---:|---:|")
    order = [name for name, _t in RULES] + sorted({r["rule"] for r in rows if r["rule"] not in RULE_TEXT})
    for rule in order:
        cr = [r for r in corpus if r["rule"] == rule]
        pr = [r for r in probe if r["rule"] == rule]
        if not cr and not pr:
            continue
        cs = sum(_int(r["sites"]) or 0 for r in cr)
        cp = {(r["symbol"], r["typed_a"], r["typed_b"]) for r in cr}
        lacks = sum(1 for (sym, a, b) in cp if any(r["symbol"] == sym and r["typed_a"] == a and r["typed_b"] == b
                                                   and r["typed_declared"] == "no" for r in cr))
        lines.append("| `%s` | %s | %d | %d | %d | %d |"
                     % (rule, RULE_TEXT.get(rule, "a branch this table does not describe"), cs, len(cp), lacks,
                        len(pr)))
    lines.append("")
    decl = declared_pairs()
    used = {(r["symbol"], r["row_a"], r["row_b"]) for r in corpus if r["row_a"]}
    used_decl = used & set(decl)
    tsites = token_sites()
    with_site = {k for k, t in decl.items() if t and tsites.get(int(t), 0) > 0}
    extra = sorted(used_decl - with_site)
    never = set(decl) - used_decl
    lines.append("**Closed against the other census.** The declaration table holds **%d** binary rows and "
                 "`inventory/native_opcodes.csv` gives a site to **%d** of them; the corpus census selects **%d** "
                 "declared rows -- those %d%s -- and never selects the other **%d** (%d token-bearing row(s) with no "
                 "site, %d tokenless declaration(s))."
                 % (len(decl), len(with_site), len(used_decl), len(with_site),
                    (" and " + ", ".join("`%s`" % "/".join(k) for k in extra)) if extra else "",
                    len(never), len(never - {k for k, t in decl.items() if not t}),
                    len({k for k in never if not decl[k]})))
    lines.append("")
    unt = [r for r in corpus if r["rule"] == "untyped"]
    if unt:
        by = {}
        for r in unt:
            by.setdefault(r["symbol"], []).append((r["typed_a"], r["typed_b"], r["sites"]))
        parts = []
        for sym in sorted(by):
            items = sorted(by[sym], key=lambda t: -(_int(t[2]) or 0))
            parts.append("`%s` over %s" % (sym, ", ".join("`%s`" % (a if a == b else "%s/%s" % (a, b))
                                                          for a, b, _s in items)))
        lines.append("The `untyped` corpus rows are the struct comparisons -- %s (%d node(s)) -- which "
                     "`_emit_operator` compiles through its struct path (`StructCmpEq` or a class-declared "
                     "operator record) rather than an operator row."
                     % ("; ".join(parts), sum(_int(r["sites"]) or 0 for r in unt)))
        lines.append("")
    out_of_table = sorted((r for r in corpus if r["typed_declared"] == "no"), key=lambda r: -(_int(r["sites"]) or 0))
    if out_of_table:
        seen, picks = set(), []
        for r in out_of_table:
            key = (r["symbol"], r["typed_a"], r["typed_b"])
            if key in seen:
                continue
            seen.add(key)
            picks.append(r)
        lines.append("The pairs the declaration table lacks, by the nodes that use them:")
        lines.append("")
        lines.append("| symbol | typed pair | row the table answered | rule | nodes | bodies |")
        lines.append("|---|---|---|---|---:|---:|")
        for r in picks[:15]:
            lines.append("| `%s` | `(%s, %s)` | `(%s, %s)` | `%s` | %s | %s |"
                         % (r["symbol"], r["typed_a"], r["typed_b"], r["row_a"], r["row_b"], r["rule"],
                            r["sites"], r["bodies"]))
        if len(picks) > 15:
            lines.append("")
            lines.append("*`%d` more such pair(s) in `inventory/%s`.*" % (len(picks) - 15, ARTIFACT))
    else:
        lines.append("Every typed pair the corpus uses is a row of the declaration table.")
    return "\n".join(lines)


def write_doc(path, rows):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    start = text.find(MARKERS[0])
    end = text.find(MARKERS[1], start) if start >= 0 else -1
    if start < 0 or end < 0:
        print("FAIL uscript-operator-pairs: %s carries no generated block" % path)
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
        print("FAIL uscript-operator-pairs: %s carries no generated block" % path)
        return 1
    have = text[start + len(MARKERS[0]):end].strip("\n")
    if have != block(rows):
        print("FAIL uscript-operator-pairs: the block in %s is not the artifact's" % path)
        return 1
    print("ok   uscript-operator-pairs: the page's block is the artifact's")
    return 0


def check(_args):
    """The artifact against the table and a live recomputation of the probe half: no dump, no writes."""
    em = _emitter()
    path = os.path.join(ROOT, "inventory", ARTIFACT)
    if not os.path.exists(path):
        print("FAIL uscript-operator-pairs: no artifact at %s" % path)
        return 1
    rows = read_csv(path)
    if not rows or list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-operator-pairs: the artifact's columns are %r" % (list(rows[0].keys()) if rows else [],))
        return 1
    decl = declared_pairs(em)
    for r in rows:
        if r["symbol"] == "(census)":
            if _int(r["sites"]) is None or r["rule"] not in ("probed", "untyped"):
                print("FAIL uscript-operator-pairs: the census row %r carries %r" % (r["rule"], r["sites"]))
                return 1
            continue
        if r["rule"] not in RULE_TEXT:
            print("FAIL uscript-operator-pairs: %s/%s rule %r is not a branch this tool describes"
                  % (r["source"], r["symbol"], r["rule"]))
            return 1
        key = (r["symbol"], r["typed_a"], r["typed_b"])
        want = "yes" if key in decl else "no"
        if r["typed_declared"] != want:
            print("FAIL uscript-operator-pairs: %s %s (%s, %s) is declared=%r, the table says %r"
                  % (r["source"], r["symbol"], r["typed_a"], r["typed_b"], r["typed_declared"], want))
            return 1
        if r["rule"] in ("exact", "numeric", "int-promoted", "compound-target", "byte-compound", "float-site",
                         "promote-both", "string-cast", "sole-row-bool"):
            rk = (r["symbol"], r["row_a"], r["row_b"])
            if rk not in decl:
                print("FAIL uscript-operator-pairs: %s %s answered by row (%s, %s), which the table does not hold"
                      % (r["source"], r["symbol"], r["row_a"], r["row_b"]))
                return 1
            if decl[rk] and r["token"] != decl[rk]:
                print("FAIL uscript-operator-pairs: %s %s row (%s, %s) writes token %r, the table says %r"
                      % (r["source"], r["symbol"], r["row_a"], r["row_b"], r["token"], decl[rk]))
                return 1
        if r["source"] == "corpus":
            s, b = _int(r["sites"]), _int(r["bodies"])
            if not s or not b or b > s:
                print("FAIL uscript-operator-pairs: corpus %s (%s, %s) has sites=%r bodies=%r"
                      % (r["symbol"], r["typed_a"], r["typed_b"], r["sites"], r["bodies"]))
                return 1
    # the probe half, recomputed live
    live, probed, untyped, missed = probe_matrix(em)
    if missed:
        print("FAIL uscript-operator-pairs: the probe missed %d cell(s): %r" % (len(missed), missed[:3]))
        return 1
    live_rows = []
    for r in live:
        key = (r["symbol"], r["typed_a"], r["typed_b"])
        live_rows.append(dict(r, typed_declared="yes" if key in decl else "no"))
    live_rows.append({"source": "probe", "symbol": "(census)", "typed_a": "", "typed_b": "", "typed_declared": "",
                      "row_a": "", "row_b": "", "token": "", "rule": "probed", "sites": str(probed), "bodies": ""})
    live_rows.append({"source": "probe", "symbol": "(census)", "typed_a": "", "typed_b": "", "typed_declared": "",
                      "row_a": "", "row_b": "", "token": "", "rule": "untyped", "sites": str(untyped), "bodies": ""})
    have = [r for r in rows if r["source"] == "probe"]
    if have != sort_rows(live_rows):
        miss = [k for k in ({(r["symbol"], r["typed_a"], r["typed_b"], r["rule"]) for r in live_rows}
                            ^ {(r["symbol"], r["typed_a"], r["typed_b"], r["rule"]) for r in have})]
        print("FAIL uscript-operator-pairs: the committed probe rows are not what the emitter answers today "
              "(%d cell(s) differ, first %r)" % (len(miss), sorted(miss)[:3]))
        return 1
    corpus = [r for r in rows if r["source"] == "corpus"]
    sites = sum(_int(r["sites"]) or 0 for r in corpus)
    pairs = {(r["symbol"], r["typed_a"], r["typed_b"]) for r in corpus}
    # the two censuses agree: every declared row with a token site is selected, and every selected token-bearing
    # row has a site (the tokenless ones compile as a `FinalFunction`, which is why they are the only exception)
    tsites = token_sites()
    used = {(r["symbol"], r["row_a"], r["row_b"]) for r in corpus if r["row_a"]}
    with_site = {k for k, t in decl.items() if t and tsites.get(int(t), 0) > 0}
    missing = sorted(with_site - used)
    if missing:
        print("FAIL uscript-operator-pairs: %d declared row(s) with a site in native_opcodes.csv are never selected "
              "by the census: %r" % (len(missing), missing[:3]))
        return 1
    stray = sorted(k for k in (used & set(decl)) - with_site if decl[k])
    if stray:
        print("FAIL uscript-operator-pairs: %d selected token-bearing row(s) have no site in native_opcodes.csv: %r"
              % (len(stray), stray[:3]))
        return 1
    print("ok   uscript-operator-pairs: %d corpus resolution(s) over %d typed pair(s); probe %d cells, %d resolve, "
          "%d untyped" % (sites, len(pairs), probed, len(live), untyped))
    return 0


def report(rows):
    corpus = [r for r in rows if r["source"] == "corpus"]
    probe = [r for r in rows if r["source"] == "probe" and r["symbol"] != "(census)"]
    print("%-16s %8s %7s %7s %7s" % ("rule", "nodes", "pairs", "lacks", "probe"))
    for name, _t in RULES:
        cr = [r for r in corpus if r["rule"] == name]
        pr = [r for r in probe if r["rule"] == name]
        if not cr and not pr:
            continue
        print("%-16s %8d %7d %7d %7d" % (name, sum(_int(r["sites"]) or 0 for r in cr),
                                         len({(r["symbol"], r["typed_a"], r["typed_b"]) for r in cr}),
                                         len({(r["symbol"], r["typed_a"], r["typed_b"]) for r in cr
                                              if r["typed_declared"] == "no"}),
                                         len(pr)))
    print("%d corpus row(s), %d probe row(s)" % (len(corpus), len(probe)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from-emit", metavar="CSV", help="the emitter's --op-pairs CSV (the corpus half)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", metavar="PAGE")
    ap.add_argument("--check-doc", metavar="PAGE")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    artifact = os.path.join(args.out, ARTIFACT)
    if args.check_doc:
        if not os.path.exists(artifact):
            print("FAIL uscript-operator-pairs: no artifact at %s" % artifact)
            return 1
        return check_doc(args.check_doc, read_csv(artifact))
    if args.write_doc and not args.from_emit:
        if not os.path.exists(artifact):
            print("FAIL uscript-operator-pairs: no artifact at %s" % artifact)
            return 1
        return write_doc(args.write_doc, read_csv(artifact))
    if args.report and not args.from_emit:
        report(read_csv(artifact))
        return 0
    if not args.from_emit:
        print("FAIL uscript-operator-pairs: --from-emit is required (the corpus does not live in the repo)")
        return 2
    if not os.path.exists(args.from_emit):
        print("FAIL uscript-operator-pairs: no emit census at %s" % args.from_emit)
        return 2
    rows = build(args.from_emit)
    os.makedirs(args.out, exist_ok=True)
    write_csv(artifact, rows)
    report(rows)
    print("wrote " + artifact)
    if args.write_doc:
        return write_doc(args.write_doc, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
