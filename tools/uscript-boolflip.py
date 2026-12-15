#!/usr/bin/env python3
"""A body that differs from the shipped bytes, predicted exactly: flip every bool literal inside a function body.

Every score the front end has compares a body compiled from the shipped text with the shipped bytes, so the
corpus has never carried a body whose source differs from what the package was built from. This is that run,
made with an edit whose result is computable in advance. A bool literal is one opcode byte -- `true` is `0x27`
and `false` `0x28` (`uscript-emit.py`'s bool-literal path) -- so flipping every `true`/`false` keyword inside
every function body has to leave each body the shipped length and move exactly the flipped bytes, in source
order. A body with no bool literal is the control: it must stay byte-identical to the shipped body.

    python3 tools/uscript-boolflip.py --tree $WORK/tree --dump SYSTEM --work $WORK/boolflip -o inventory
    python3 tools/uscript-boolflip.py --report $WORK/boolflip/emit --tree $WORK/tree -o inventory
    python3 tools/uscript-boolflip.py --check          # no dump, no writes

`--tree` is the extracted source tree (the class text the emitter compiles). The edit touches only bool-literal
keyword tokens between a function/event body's braces, found with the shared `uscript-dis._SRC_FUNC` regex and
the lexer's own brace tokens: a `true` inside a string, a comment or a `defaultproperties` block is not a token
there and is left alone. The emitter compiles the whole corpus from the edited tree; a body whose bytes differ
lands in `res/residue.csv` with both byte strings (`theirs` shipped, `ours` emitted) and the body's source, and
this tool scores the prediction on every one of them. The artifact's per-package `flips` (tokens the transform
changed) is the exact expectation for its `changed_bytes` (differing byte positions the emitter wrote), and every
differing byte has to be a `0x27`/`0x28` swap whose emitted value is the literal the edited source spells.
"""

import argparse
import collections
import csv
import importlib.util
import os
import shutil
import subprocess
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

COLUMNS = ["package", "files", "bodies", "flips", "identical", "differ", "refused", "changed_bytes",
           "unmoved", "inactive", "unexplained", "swap_only", "mismatch", "note"]
TRUE_OP, FALSE_OP = 0x27, 0x28
DIFFERS = "an emitted body that differs"


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def body_spans(text):
    """`[(brace_start, body_end)]` for every function/event body, from `_SRC_FUNC` and the lexer's brace tokens.

    `brace_start` is the offset of the body's opening `{` itself (inclusive) and `body_end` the offset just past
    its matching `}`. A declaration the regex reads whose `;` comes before any `{` is a bodyless native and is
    skipped -- without that test its brace search lands on the next body (or a `state` block) and the span
    swallows code the emitter does not compile as a function body (42 bool literals in state code, measured).
    A brace the lexer has no token for (it classifies every byte, so a `{` inside a comment is not one) is skipped
    as well rather than guessed. A declaration whose line `uscript-package.active_arms` blanks is an arm this build
    did not compile (`#ifdefPC`/`#ifdefPS2`), so it is skipped too: the class text can declare one function twice
    and only the active arm's body becomes a `Function` export.
    """
    lx = _module("uscript_lex", "uscript-lex.py")
    dis = _module("uscript_dis", "uscript-dis.py")
    toks, bad = lx.lex(text)
    if bad is not None:
        raise ValueError("the lexer could not classify the byte at %d" % bad)
    bystart = {}
    for i, (_k, s, _e) in enumerate(toks):
        bystart[s] = i
    up = _module("uscript_package", "uscript-package.py")
    active = up.active_arms(text)
    out = []
    for m in dis._SRC_FUNC.finditer(text):
        # A declaration this build did not compile (`#ifdefPC`/`#ifdefPS2`) is text: its body is still lexed
        # (the tokens are there) but the emitter never compiles it, so a flip inside moves no byte.
        if active[m.start():m.start() + 8].strip() == "":
            continue
        k = text.find("{", m.end())
        semi = text.find(";", m.end())
        if k < 0 or (0 <= semi < k):
            continue
        i = bystart.get(k)
        if i is None:
            continue
        depth, end = 0, None
        for j in range(i, len(toks)):
            kind, s, e = toks[j]
            if kind != "op":
                continue
            if text[s:e] == "{":
                depth += 1
            elif text[s:e] == "}":
                depth -= 1
                if depth == 0:
                    end = e
                    break
        if end is not None:
            out.append((k, end))
    return out, toks


def bool_tokens(toks, text, spans=None, lo=0, hi=None):
    """The `(start, 'true'|'false')` bool-literal keyword tokens, in text order, inside `spans` when given."""
    out = []
    for kind, s, e in toks:
        if kind != "keyword":
            continue
        word = text[s:e].lower()
        if word not in ("true", "false"):
            continue
        if not (lo <= s < (hi if hi is not None else len(text))):
            continue
        if spans is not None and not any(a <= s < b for a, b in spans):
            continue
        out.append((s, word))
    return out


def flip_text_detail(text):
    """`(new_text, flips, bodies, inactive)`: the flipped text, and how many of those literals are in an inactive arm.

    A `#ifdefPC`/`#ifdefPS2`/`#ifndefXBox` arm inside an *active* declaration is text this build did not compile
    (`uscript-package.active_arms` blanks it in place), so a literal inside one is flipped in the edited tree and
    moves no byte in the emitter's output -- the `inactive` count is the explanation, not an error.
    """
    spans, toks = body_spans(text)
    hits = bool_tokens(toks, text, spans)
    if not hits:
        return text, 0, len(spans), 0
    up = _module("uscript_package", "uscript-package.py")
    active = up.active_arms(text)
    inactive = sum(1 for s, _w in hits if active[s] == " ")
    out, last = [], 0
    for s, word in hits:
        out.append(text[last:s])
        out.append("false" if word == "true" else "true")
        last = s + len(word)
    out.append(text[last:])
    return "".join(out), len(hits), len(spans), inactive


def flip_text(text):
    """`(new_text, flips, spans)`: every bool literal inside a function body flipped, and the count."""
    new, flips, bodies, _inactive = flip_text_detail(text)
    return new, flips, bodies


def source_bools(source):
    """The bool keywords of a residue row's `source` snippet (space-joined tokens, cut at 300 characters)."""
    lx = _module("uscript_lex", "uscript-lex.py")
    toks, bad = lx.lex(source)
    return [word for _s, word in bool_tokens(toks, source)]


def score_row(theirs_hex, ours_hex, source):
    """`(ok, changed_bytes, why)` for one differing row against the bool-flip prediction.

    Every differing byte must be a swap between the two bool opcodes and the emitted value of the n-th difference
    must be the n-th bool literal of the body's source (the snippet may be cut at 300 characters, so it has to
    agree on the prefix it does carry -- the package-level `flips` total is the exact count). A literal inside an inactive
`#ifdef` arm of an active declaration is flipped in the tree and compiled out, so it moves no byte: `inactive`
counts those and `unexplained` (unmoved minus inactive) is 0 on every row. The row's `source`
    is the **edited** body's text, so the literal it spells is the value the emitter wrote, not the shipped one.
    """
    a = bytes.fromhex(theirs_hex)
    b = bytes.fromhex(ours_hex)
    if len(a) != len(b):
        return False, 0, "length %d -> %d" % (len(a), len(b))
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    if not diff:
        return False, 0, "no byte differs"
    want = [TRUE_OP if w == "true" else FALSE_OP for w in source_bools(source)]
    for n, pos in enumerate(diff):
        x, y = a[pos], b[pos]
        if not ((x == TRUE_OP and y == FALSE_OP) or (x == FALSE_OP and y == TRUE_OP)):
            return False, len(diff), "byte %d is %02x -> %02x, not a bool swap" % (pos, x, y)
        # The row's `source` is the **edited** body's text (the emitter reads the flipped tree), so the literal it
        # spells is the value the emitter wrote (`ours`), and the shipped byte is its opposite.
        if n < len(want) and y != want[n]:
            return False, len(diff), "difference %d is ours %02x, the source's literal %d is %02x" % (
                n, y, n, want[n])
    return True, len(diff), ""


def transform_tree(tree, dest):
    """Copy `tree` to `dest` with every body's bool literals flipped; `{package: [files, flips, bodies, inactive]}`."""
    per = collections.defaultdict(lambda: [0, 0, 0, 0])
    for dirpath, _dirs, names in os.walk(tree):
        for name in sorted(names):
            if not name.endswith(".uc"):
                continue
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, tree)
            dst = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(src, encoding="utf-8", errors="surrogateescape", newline="") as fh:
                text = fh.read()
            new, flips, bodies, inactive = flip_text_detail(text)
            with open(dst, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
                fh.write(new)
            pkg = rel.split(os.sep)[0]
            per[pkg][0] += 1
            per[pkg][1] += flips
            per[pkg][2] += bodies
            per[pkg][3] += inactive
    return per


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def report(emit_dir, tree_per, out_dir, out_csv=True):
    """Score the emitter run against the transform's expectation and write the artifact."""
    art = os.path.join(emit_dir, "uscript_emit.csv")
    res = os.path.join(emit_dir, "res", "residue.csv")
    rows = []
    if os.path.exists(art):
        rows += read_rows(art)
    residue = read_rows(res) if os.path.exists(res) else []
    per = collections.defaultdict(collections.Counter)
    problems = []
    for row in rows:
        p = (row.get("package") or "").strip()
        if not p.lower().endswith(".u"):
            continue
        per[p[:-2]]["bodies"] += 1
        dev = (row.get("differ") or "").strip().lower()
        if dev in ("1", "true", "yes"):
            per[p[:-2]]["differ"] += 1
        else:
            per[p[:-2]]["identical"] += 1
    for row in residue:
        p = (row.get("package") or "").strip()
        if not p.lower().endswith(".u"):
            continue
        reason = row.get("reason") or ""
        if reason.startswith(DIFFERS):
            per[p[:-2]]["bodies"] += 1
            per[p[:-2]]["differ"] += 1
            ok, changed, why = score_row(row.get("theirs") or "", row.get("ours") or "", row.get("source") or "")
            per[p[:-2]]["changed_bytes"] += changed
            if ok:
                per[p[:-2]]["swap_only"] += 1
            else:
                per[p[:-2]]["mismatch"] += 1
                problems.append("%s %s.%s: %s" % (p, row.get("class"), row.get("function"), why))
        else:
            per[p[:-2]]["bodies"] += 1
            per[p[:-2]]["refused"] += 1
    out_rows = []
    tot = collections.Counter()
    for pkg in sorted(set(per) | set(tree_per)):
        c = per.get(pkg, collections.Counter())
        t = tree_per.get(pkg, [0, 0, 0, 0])
        unmoved = t[1] - c["changed_bytes"]
        unexplained = unmoved - t[3]
        row = {"package": pkg, "files": t[0], "bodies": c["bodies"], "flips": t[1],
               "identical": c["identical"], "differ": c["differ"], "refused": c["refused"],
               "changed_bytes": c["changed_bytes"], "unmoved": unmoved, "inactive": t[3],
               "unexplained": unexplained,
               "swap_only": c["swap_only"], "mismatch": c["mismatch"], "note": ""}
        if c["changed_bytes"] > t[1]:
            # More bytes moved than the transform flipped: the emitter wrote a difference no literal accounts
            # for, which is a failure rather than a literal it did not compile.
            problems.append("%s: the emitter moved %d byte(s) for the transform's %d bool literal(s)"
                            % (pkg, c["changed_bytes"], t[1]))
            row["note"] = "changed_bytes > flips"
        elif c["changed_bytes"] < t[1]:
            row["note"] = "%d flipped literal(s) in an inactive arm (not compiled)" % row["unmoved"]
        if row["unexplained"] > 0:
            problems.append("%s: %d flipped literal(s) moved no byte and are not in an inactive arm"
                            % (pkg, row["unexplained"]))
        out_rows.append(row)
        for k in ("files", "bodies", "flips", "identical", "differ", "refused", "changed_bytes", "unmoved",
                  "inactive", "unexplained", "swap_only", "mismatch"):
            tot[k] += row[k]
    census = {"package": "(census)", "note": "bool literals flipped inside function bodies"}
    census.update({k: tot[k] for k in ("files", "bodies", "flips", "identical", "differ", "refused",
                                       "changed_bytes", "unmoved", "inactive", "unexplained", "swap_only",
                                       "mismatch")})
    out_rows.append(census)
    if out_csv:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "uscript_boolflip.csv")
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, COLUMNS, lineterminator="\n")
            w.writeheader()
            w.writerows(out_rows)
        print("wrote %s" % path)
    print("score  %d bodies, %d identical, %d differ (%d changed byte(s) for %d flipped literal(s), %d unmoved, "
          "%d swap-only, %d mismatch), %d refused"
          % (census["bodies"], census["identical"], census["differ"], census["changed_bytes"],
             census["flips"], census["unmoved"], census["swap_only"], census["mismatch"], census["refused"]))
    for p in problems[:12]:
        print("MISMATCH " + p)
    return out_rows, problems


def check(_args):
    """No dump: the transform on synthetic text, the prediction on synthetic bytes, and the artifact's shape."""
    text = ("class A extends B;\n\n"
            "native function bool Bare();\n"
            "function bool One()\n{\n\tif (true)\n\t{\n\t\treturn false;\n\t}\n\treturn true;\n}\n\n"
            "state Idle\n{\nBegin:\n\tfunction bool Two()\n\t{\n\t\tlocal string S;\n"
            "\t\tS = \"true false\"; // true\n\t\treturn not true;\n\t}\n}\n\n"
            "defaultproperties\n{\n\tbHidden=True\n}\n")
    new, flips, bodies = flip_text(text)
    if bodies != 2:
        print("FAIL uscript-boolflip: %d bodies found, want 2" % bodies)
        return 1
    if flips != 4:
        print("FAIL uscript-boolflip: %d literals flipped, want 4" % flips)
        return 1
    if "bHidden=True" not in new or "S = \"true false\"" not in new or "// true" not in new:
        print("FAIL uscript-boolflip: a defaultproperties value, a string or a comment was edited")
        return 1
    if "if (false)" not in new or "return not false;" not in new:
        print("FAIL uscript-boolflip: a body literal did not flip")
        return 1
    back, n, _b = flip_text(new)
    if back != text or n != 4:
        print("FAIL uscript-boolflip: flipping twice is not the identity")
        return 1
    ok, changed, why = score_row("aa2800bb2700", "aa2700bb2800", "if ( true ) return false ;")
    if not ok or changed != 2:
        print("FAIL uscript-boolflip: a predicted swap was refused (%s, %d)" % (why, changed))
        return 1
    ok, _c, _w = score_row("aa2800", "aa2700", "if ( true )")
    ok2, _c2, _w2 = score_row("aa2800", "aa2700", "if ( false )")
    ok3, _c3, _w3 = score_row("aa2800", "aa2700", "")
    if not ok or ok2 or not ok3:
        print("FAIL uscript-boolflip: the source prefix check does not discriminate")
        return 1
    ok4, _c4, _w4 = score_row("aa2700", "aa29bb00", "if ( true )")
    if ok4:
        print("FAIL uscript-boolflip: a non-bool byte change was accepted")
        return 1
    # A bodyless `native` before a `state` block must not take the state's brace as its body: the `Begin:` code
    # holds a bool literal the emitter does not compile, and counting it would put the expectation over the bytes.
    st_text = ("class C extends B;\n\tnative function bool Bare();\n"
               "state Idle\n{\nBegin:\n\tif (true)\n\t\tSleep(0.1);\n}\n")
    _new, n_flip, n_bodies = flip_text(st_text)
    if n_flip != 0 or n_bodies != 0:
        print("FAIL uscript-boolflip: a bodyless native took a state block as its body (%d flip(s), %d bod(ies))"
              % (n_flip, n_bodies))
        return 1
    inner = ("class E extends B;\nfunction bool F()\n{\n#ifdefPC\n\tif (true) return false;\n#endif\n"
             "\treturn true;\n}\n")
    _new, n_flip, n_bodies, n_inactive = flip_text_detail(inner)
    if n_flip != 3 or n_bodies != 1 or n_inactive != 2:
        print("FAIL uscript-boolflip: an inactive arm inside an active body was not counted (%d flip(s), %d)"
              % (n_flip, n_inactive))
        return 1
    arm_text = ("class D extends B;\n#ifdefPC\nfunction bool F()\n{\n\treturn true;\n}\n#endif\n"
                "#ifdefXBox\nfunction bool F()\n{\n\treturn false;\n}\n#endif\n")
    _new, n_flip, n_bodies = flip_text(arm_text)
    if n_flip != 1 or n_bodies != 1:
        print("FAIL uscript-boolflip: an inactive #ifdef duplicate was flipped (%d flip(s), %d bod(ies))"
              % (n_flip, n_bodies))
        return 1
    path = os.path.join(ROOT, "inventory", "uscript_boolflip.csv")
    if not os.path.exists(path):
        print("FAIL uscript-boolflip: no artifact at %s" % path)
        return 1
    rows = read_rows(path)
    if not rows or list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-boolflip: the artifact's columns are %r" % (list(rows[0].keys()) if rows else None,))
        return 1
    body, census = rows[:-1], rows[-1]
    if census["package"] != "(census)":
        print("FAIL uscript-boolflip: the last row is %r, not the census" % census["package"])
        return 1
    for c in COLUMNS:
        if c in ("package", "note"):
            continue
        if int(census[c]) != sum(int(r[c]) for r in body):
            print("FAIL uscript-boolflip: the census reads %s %s, the rows sum to %d"
                  % (c, census[c], sum(int(r[c]) for r in body)))
            return 1
    for r in body:
        if "changed_bytes > flips" in (r.get("note") or ""):
            print("FAIL uscript-boolflip: %s moved %s byte(s) for %s flipped literal(s)"
                  % (r["package"], r["changed_bytes"], r["flips"]))
            return 1
        if int(r["unmoved"]) != int(r["flips"]) - int(r["changed_bytes"]):
            print("FAIL uscript-boolflip: %s's unmoved %s is not flips %s minus changed %s"
                  % (r["package"], r["unmoved"], r["flips"], r["changed_bytes"]))
            return 1
        if int(r["unexplained"]) != int(r["unmoved"]) - int(r["inactive"]) or int(r["unexplained"]):
            print("FAIL uscript-boolflip: %s's %s unmoved literal(s) are not all in an inactive arm (%s inactive)"
                  % (r["package"], r["unmoved"], r["inactive"]))
            return 1
        if int(r["mismatch"]):
            print("FAIL uscript-boolflip: %s has %s unpredicted differing body(ies)" % (r["package"], r["mismatch"]))
            return 1
    print("ok   uscript-boolflip: %d package row(s), %s flipped literal(s) over %s differing bodies, "
          "%s changed byte(s), %s unmoved, 0 mismatch"
          % (len(body), census["flips"], census["differ"], census["changed_bytes"], census["unmoved"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", help="the extracted source tree ($WORK/tree)")
    ap.add_argument("--dump", help="the dump's System directory")
    ap.add_argument("--work", help="scratch directory for the edited tree and the emitter run")
    ap.add_argument("--report", metavar="EMITDIR", help="score an existing emitter run instead of compiling")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not args.tree:
        print("FAIL uscript-boolflip: --tree is required (it does not live in the repo)")
        return 2
    work = args.work or os.path.join(os.path.expanduser("~"), "sg1", "work", "boolflip")
    edited = os.path.join(work, "tree-flip")
    emit = args.report or os.path.join(work, "emit")
    if args.report:
        # The tree edit is only a count for the report: recompute it in memory, write nothing.
        tree_per = collections.defaultdict(lambda: [0, 0, 0, 0])
        for dirpath, _dirs, names in os.walk(args.tree):
            for name in sorted(names):
                if not name.lower().endswith(".uc"):
                    continue
                src = os.path.join(dirpath, name)
                with open(src, encoding="utf-8", errors="surrogateescape", newline="") as fh:
                    text = fh.read()
                _new, flips, bodies, inactive = flip_text_detail(text)
                pkg = os.path.relpath(src, args.tree).split(os.sep)[0]
                tree_per[pkg][0] += 1
                tree_per[pkg][1] += flips
                tree_per[pkg][2] += bodies
                tree_per[pkg][3] += inactive
    else:
        if not args.dump:
            print("FAIL uscript-boolflip: --dump is required unless --report is given")
            return 2
        if os.path.isdir(edited):
            shutil.rmtree(edited)
        os.makedirs(edited, exist_ok=True)
        tree_per = transform_tree(args.tree, edited)
        flips = sum(v[1] for v in tree_per.values())
        print("edit   %d file(s), %d body(ies), %d bool literal(s) flipped"
              % (sum(v[0] for v in tree_per.values()), sum(v[2] for v in tree_per.values()), flips), flush=True)
        if os.path.isdir(emit):
            shutil.rmtree(emit)
        os.makedirs(emit, exist_ok=True)
        cmd = [sys.executable, os.path.join(ROOT, "tools", "uscript-emit.py"), "--tree", edited,
               "--dump", args.dump, "-o", emit, "--residue-out", os.path.join(emit, "res")]
        print("run    " + " ".join(cmd), flush=True)
        rc = subprocess.call(cmd)
        if rc != 0:
            print("FAIL uscript-boolflip: the emitter run answered %d" % rc)
            return 1
    _rows, problems = report(emit, tree_per, args.out)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
