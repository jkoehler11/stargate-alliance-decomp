#!/usr/bin/env python3
"""The four dwords `UStruct::Serialize` writes after `FriendlyName`, measured payload by payload.

`UStruct::Serialize` (`0x000392b0`) is the reader here: after `Super`, `Children` and `FriendlyName` it writes a
dword behind the `Ar.Ver() >= 0x77` gate, two more dwords, and the script. The build's packages are version **130**
(docs/BYTECODE.md, "The payload's tail"), so the gate fires and a `Function` payload carries a fixed **16-byte run**
between `FriendlyName` and the script -- the offset `--start` measured three ways, without saying what the run holds.

    python3 tools/header-run.py SYSTEM_DIR -o inventory     # writes inventory/header_run.csv
    python3 tools/header-run.py --profile -o inventory      # writes inventory/header_run_profile.csv
    python3 tools/header-run.py --residue -o inventory      # writes inventory/header_run_residue.csv
    python3 tools/header-run.py --report                    # the same read, printed
    python3 tools/header-run.py --write-doc docs/BYTECODE.md
    python3 tools/header-run.py --check-doc docs/BYTECODE.md
    python3 tools/header-run.py --check                     # no dump: the CSV against matching_baseline.csv

Four words, four answers (measured 2026-11-28, re-measured 2026-11-29 over all 18 packages, 12,472 `Function`
exports):

* `w0` is **zero in every payload that carries the run** (12,360 of 12,360). It is the version-gated field, not a
  header value the locator can use: nothing about it varies, so a reader would gain nothing from it.
* `w1`/`w2` are a **source line and character offset** pair, and the position is the function's **body**, not its
  declaration: `w2` is the first character after the declaration's `{` (the column histogram peaks at 1 -- the
  first character of the body's first line -- and `w2 - first token` is 0 on 6,269 rows), and the line `w2` falls on
  is `w1` on **11,564 of 11,677** (99.0%). The count starts at the **text start**, and the `TextBuffer` export says
  where that is: every one of the 2,319 `ScriptText` exports in the 18 packages is `<9 zero bytes><compact index
  length><text><NUL>` with `prefix + length + 1 == size` on all 2,319, so `text_buffer()` reads the start instead of
  searching for a token -- the reader now lives in `ue2pkg` and every consumer of the text uses it. The token search
  it replaces cut the head of **152 classes**: 101 open on blank lines, 38 on a `/* ... */` banner, 2 on an
  `#ifdefPC`/`#exec` pair, 6 on a `//` line the search still cut (five because the length field's last byte is `/`,
  one behind a tab), and 5 on their declaration (four behind whitespace, and `BotScarab`, which spells the keyword
  `Class` in capitals). What a class loses at its head reads as a constant `d_char` on every row of that class:
  that was the whole `head` population, not a revision of those sources.
* `w3` is the script's size **in memory**, with every compact index operand widened to four bytes -- the field
  `--sizefield` measures exactly (11,687 of 11,687); this tool prints the same word as a control, not as a new claim.

**The pair picks the declaration; shape precedence does not.** The text offers more than one **shape** for 10,658 of
the 11,687 rows it can place -- two patterns for one declaration is the usual case -- and more than one **position**
for 1,984 of them (a class declares an event *and* a state curates it out; a name is overridden in three states), so
a row whose kind was decided by trying `strict` before `delegate` before `ignores` was measuring
whichever shape happened to match first. `candidates()` collects every shape's position and `pick()` takes the one
the (line, offset) pair names -- nearest line, then nearest character. It moves **88 rows** and every other row
stays where the old order put it; the change is the finding, because those 88 were a real `strict` declaration of
the same name elsewhere in the class while the position the pair names is an **`ignores` entry inside a state**, and
the compiler's stub for such an entry points at the character **after the name** (193 of 193 ignores rows, exact,
once that is the rule).
The head of this file's old residue -- deltas of 96,153 characters in `Engine.PlayerController` and 92,706 in
`StargateGame.BotSG`, which read as a shorter revision of the class -- was those 88 rows, and it disappears under
the pick.

**Nothing is left: the pair is exact on 11,687 of 11,687 anchored rows (2026-12-01).** What stood as a
text difference -- 269 rows in 72 classes, then 19 rows in 17 -- was the *definition of a body's first statement*.
The compiler names the first statement it **compiled**, and three things that look like a statement are not one:
an `#ifdef` arm this build did not compile (the build compiled the XBox arms, so `#ifdefPS2` / `#ifdefPC` bodies
are text), a `local` declaration that spans more than one line (the anchor used to land on a continuation), and a
`const` declaration inside a body. Skipping those three gives `d_char`/`d_line` 0 on every anchored row, so on
the shipped text nothing moved between the source and the compiled position anywhere in the corpus.

**A name the text spells twice is separated by its state, and the pair needs no shipped value to be derived.**
`derive()` takes the positions the class text names and returns the one the export's pair holds, and the
separations are what a class text has: one position (`only`, **9,703** rows), the export's own state body
(`state`, **1,983** -- a state written `state Foo { .. }` and one written `state Foo` without braces are both
bodies), and a scripted export beside an `ignores` stub (`scripted`, **1**). There is **no `hint` row left**:
the text derives **11,687 of 11,687 anchored rows** with no shipped value at all, and
`header_run_ties.csv` names every row whose name has more than one position -- **1,984** -- with the states and
shapes at each, so the page's residue is a list, not a number. A declaration is matched only on the text the
compiler parsed: `compiler_text()` blanks `//` and `/* */` (`code_text()`) **and** an arm this build did not
compile (`blanked()`), because four rows pointed at a `// function Init` in a banner and the last four ties
(`Engine.Weapon.GetErrorVec`/`GetFireStart`, `HitEffectManager.SetupFade`/`Update`) each had a `native` declaration
inside an `#ifdefPS2` arm whose phantom anchor landed in the next function's body. A bodyless declaration (a `;`
before any `{`) is never the pair of a scripted export either, which is the same rule stated on the shape.

The shapes, measured one at a time: `#ifdefPS2`/`#ifdefPC` arms at a body's head (`STAFFWEAPON.PlaySelect`,
295 characters / 10 lines), a two-line `local` list (`PlayerController.DualServerMove`, 52 / 2), and a `const`
(`ObjectivesPanel.MyOnDrawItem`, 32 / 2). `--profile` still renders the per-class change points
(`inventory/header_run_profile.csv`, dump-free), which is how each of these was localized before the rule covered
it: the samples in text order with the characters between two that agree (`exact_chars`), two that disagree by a
constant (`const_chars`) or across a change point (`step_chars`). With the rule in place there is no change point
left to profile -- every class is `clean` and `const_chars`/`step_chars` are 0 -- so the artifact keeps the walk
as the control that would show one if a new shape appeared.

The declaration each row is measured against comes from the tree's own pattern first (`strict`), then from three
looser shapes the tree's pattern cannot spell: a `delegate` declaration, a `function` whose modifiers sit between
`native(` and the keyword (`native(225) static final function float VSize(...)`), and an entry in a class's
`ignores ...;` list. An **operator declaration** is a fifth shape: the class text spells it by its symbol
(`operator(24) bool == ( Map A, Map B )`) while the export carries the compiler's composed record name
(`EqualEqual_MapMap`), which `native-operators.py`'s `compose()` names -- the writer places the 112 operator
pairs by it (`docs/UNKNOWNS.md` U56). `decls` is how many positions those shapes offer and `decl_kind` which one the pair picked:
**193** rows answer to an `ignores` entry, and the one row that names none, `BotScarab.DoBury`, is absent from its
class's text altogether.

`--check` needs no dump: every row's status is counted per package and compared with `inventory/matching_baseline.csv`'s
`scripted` / `scriptless` / `operator` columns, the ignores rows are required to land on the character after the
name, and the profile artifact is regenerated from this one and compared byte for byte.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from ue2pkg import Package, read_compact, text_buffer  # noqa: E402

OUT = "header_run.csv"
PROFILE = "header_run_profile.csv"
RESIDUE = "header_run_residue.csv"
DOC_START = "<!-- generated:header-run -->"
DOC_END = "<!-- /generated:header-run -->"
BASELINE = os.path.join("inventory", "matching_baseline.csv")

# `Operator | PreOperator` in the `FunctionFlags` dword a payload's tail ends on: an operator declaration's front
# cannot be aligned by its name (see `operator_run`), so the flags are the only thing that identifies it.
FLAGS_OPERATOR = 0x1000 | 0x2000

ROW = ["package", "class", "function", "status", "w0", "w1", "w2", "w3", "script_bytes",
       "decls", "decl_kind", "decl_line", "decl_off", "line_at_w2", "shift", "w2_in_line", "blanks",
       "front5", "anchored", "body_off", "body_line", "d_char", "d_line",
       "positions", "owner", "rule", "derived", "derive_ok", "pos_states", "pos_kinds"]

# One row per `Function` whose name its class text spells at more than one position -- the population the pair's
# derivation has to separate -- with the state each position sits in and the shape that offered it.
TIES = "header_run_ties.csv"
TIES_ROW = ["package", "class", "function", "owner", "positions", "states", "kinds", "rule", "derived",
            "w1", "w2", "exact"]

# One row per class: the samples in text order, the change points between them, and the characters that sit in each
# kind of span. Everything here comes from `header_run.csv` -- the spans are differences of `body_off` -- so the
# profile is a second read of one artifact, not a second measurement of the dump.
PROFILE_ROW = ["package", "class", "samples", "first_off", "last_off", "head_dc", "head_dl", "last_dc", "last_dl",
               "min_dc", "max_dc", "min_dl", "max_dl", "steps", "steps_up", "steps_down", "max_step",
               "max_step_after", "span_chars", "exact_chars", "const_chars", "step_chars", "trend"]

# One row per place a class's delta moves -- the same read as the profile, one change point per row instead of one
# class. `header_run.csv` carries a delta per sample and the profile names only the biggest step; a reader who wants
# to look at the text a difference sits in needs every step and the two spans on either side of it.
RESIDUE_ROW = ["package", "class", "order", "kind", "from_function", "from_dc", "from_dl", "to_function",
               "to_dc", "to_dl", "step_chars", "step_lines", "before_chars", "before_lines",
               "after_chars", "after_lines"]

# `_SRC_FUNC` is `uscript-dis.py`'s own declaration pattern; the position of a declaration is the property this tool
# measures, so it reads the same pattern the rest of the project keys declarations with rather than a second copy.
UD = None

# The tree's pattern lists its modifiers in one order on one line, so two real spellings are invisible to it. The
# header's question is where a declaration sits, not how the rest of the tree keys one, so a strict miss falls back
# to these shapes and the row records which one found it. The strict census is unchanged by this, which is why the
# fallback is local to this tool instead of an edit to the shared pattern. `IGNORES` is a third shape: a class's
# `ignores A, B, C;` list names events it overrides with a stub, and the compiler writes a `Function` export for
# each -- its line word points at the name inside that list (measured 105 of 105).
LOOSE = (("delegate", r"\bdelegate\b[^\n;{}]*?\b%s\s*\("),
         ("loose", r"\bfunction\b[^\n;{}]*?\b%s\s*\("))
IGNORES = r"\bignores\b[^;]*?\b%s\b[^;]*;"

# An operator declaration is spelled by its **symbol** in the class text (`operator(24) bool == ( Map A, Map B )`)
# while its export carries the compiler's composed record name (`EqualEqual_MapMap`); `tools/native-operators.py` is
# the one rule that composes it -- the native census and the body walk both read it -- so the shape reuses that rule
# rather than a second spelling. A declaration sits at the head of its line with its modifiers (the optional
# `native(NNN)` group stepped over), and its anchor is `anchor()`'s answer: the `;` of a native declaration, the
# body's first statement of a scripted one.
OPDECL = re.compile(r"^[ \t]*(?:native(?:[ \t]*\([ \t]*\d+[ \t]*\))?[ \t]+|"
                    r"(?:static|final|simulated|exec|private|protected|public|const|latent)[ \t]+)*"
                    r"(?P<form>pre|post)?operator[ \t]*(?:\([ \t]*[\d,]+[ \t]*\))?[ \t]+"
                    r"(?:[\w<>\[\].]+[ \t]+)?(?P<symbol>[A-Za-z_]\w*|[+\-*/%<>=!&|^@~$]{1,3})[ \t]*\(",
                    re.M | re.I)
_OPDECL_CACHE = {}
_NOPS = None


def _nops():
    """`tools/native-operators.py` as a module: `compose()` is the compiler's record-name rule."""
    global _NOPS
    if _NOPS is None:
        spec = importlib.util.spec_from_file_location("sg1_native_operators",
                                                      os.path.join(ROOT, "tools", "native-operators.py"))
        _NOPS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_NOPS)
    return _NOPS


def operator_decls(text):
    """`{lower-case composed record name: [(position, has_body)]}` for the operator declarations in `text`.

    The composed name is `native-operators.py`'s `compose(symbol, param_types)` -- the same rule that names the 110
    `native` operator rows -- so the census, the emitter's index and this position rule cannot spell a record
    differently. A declaration the rule cannot compose is skipped rather than guessed. Cached per string, because
    `shapes()` is called once per export and the scan is over the whole class text.
    """
    hit = _OPDECL_CACHE.get(id(text))
    if hit is not None and hit[0] is text:
        return hit[1]
    out = collections.defaultdict(list)
    nops = _nops()
    for m in OPDECL.finditer(text):
        pm = re.match(r"\(([^()]*)\)", text[m.end() - 1:], re.S)
        if pm is None:
            continue
        nm = nops.compose(m.group("symbol"), nops.param_types(pm.group(1)), m.group("form") or "")
        if not nm:
            continue
        a = anchor(text, m)
        if a is not None:
            out[nm.lower()].append((a, _has_body(text, m)))
    if len(_OPDECL_CACHE) > 64:
        _OPDECL_CACHE.clear()
    _OPDECL_CACHE[id(text)] = (text, out)
    return out


# A class text's state bodies, and the text as the compiler read it. Both blank in place, so every position the
# payload's pair carries still names the same character.
STATE_HEAD = re.compile(r"^[ \t]*(?:\w+[ \t]+)*state\b[ \t]*(?:\([^)]*\)[ \t]*)?([A-Za-z_]\w*)", re.I | re.M)
_CODE_CACHE = {}


def code_text(text):
    """The class text with every comment blanked in place -- the text the compiler parses.

    `blanked()` handles the preprocessor arms; a `//` or a `/* */` is not text a compiler reads, and the
    declaration patterns below match the raw string. Three rows of the pair census were a `// function Init` in a
    banner and one was a `function` keyword inside a comment, so the derivation matches this instead.
    """
    hit = _CODE_CACHE.get(id(text))
    if hit is not None and hit[0] is text:
        return hit[1]
    out = list(text)
    n = len(text)
    i = 0
    while i < n:
        c = text[i]
        if c in "\"'":
            q = c
            i += 1
            while i < n and text[i] not in "\r\n":
                if text[i] == q:
                    i += 1
                    break
                i += 1
            continue
        if text.startswith("//", i):
            j = i
            while j < n and text[j] not in "\r\n":
                out[j] = " "
                j += 1
            i = j
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] not in "\r\n":
                    out[k] = " "
            i = j
            continue
        i += 1
    got = "".join(out)
    if len(_CODE_CACHE) > 64:
        _CODE_CACHE.clear()
    _CODE_CACHE[id(text)] = (text, got)
    return got


def compiler_text(text):
    """The class text as the compiler parsed it: comments blanked and an arm this build did not compile blanked.

    Both keep every offset, so a position measured on this string still names the same character of the class's
    `ScriptText`. Matching declarations on the raw text let an `#ifdefPS2` arm offer a position the build never
    declared -- `HitEffectManager.SetupFade`/`Update` ship a `native` declaration inside one, and its phantom anchor
    landed in the next function's body (`Init`), turning a one-position row into a two-position tie.
    """
    return code_text(blanked(text))


_SPAN_CACHE = {}


def state_spans(text):
    """`[(name, start, end)]` for every state body the class text spells, braced or not.

    A state's body is a `{ .. }` block when one follows its header, and otherwise a run of declarations that ends
    at the next state header -- `state OpenTimedMover` in `Engine/Mover.uc` is written that way, and reading only
    the braced form put three of its `Reset` declarations at class level. Cached per text: `derive()` asks for
    the same class text once per tied export.
    """
    hit = _SPAN_CACHE.get(id(text))
    if hit is not None and hit[0] is text:
        return hit[1]
    src = code_text(text)
    heads = [(m.start(), m.end(), m.group(1)) for m in STATE_HEAD.finditer(src)]
    out = []
    for i, (hstart, hend, name) in enumerate(heads):
        j = hend
        while j < len(src) and src[j] in " \t\r\n":
            j += 1
        if j < len(src) and src[j] == "{":
            depth, k = 0, j
            while k < len(src):
                if src[k] == "{":
                    depth += 1
                elif src[k] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            out.append((name, hstart, k))
        else:
            out.append((name, hstart, heads[i + 1][0] if i + 1 < len(heads) else len(src)))
    if len(_SPAN_CACHE) > 64:
        _SPAN_CACHE.clear()
    _SPAN_CACHE[id(text)] = (text, out)
    return out


def state_of(spans, pos):
    """The innermost state body that contains `pos`, or `""` at class level."""
    best = None
    for name, start, end in spans:
        if start <= pos <= end and (best is None or start > best[1]):
            best = (name, start)
    return best[0] if best else ""


def derive(text, fname, state, w1=None, w2=None, scripted=True, cands=None):
    """`(position, rule)`: the pair a `Function` of `state` is written with, from the class text.

    The class text names a declaration's position, and a name the text spells more than once is separated by the
    three things that are not a position of *this* export:

    * `only` -- the text names one position, and it is the pair (9,703 rows);
    * `state` -- the export's owner is a state (or the class), and exactly one position sits in that state's body
      (1,983 rows, braced and brace-less bodies both);
    * `scripted` -- a scripted export's pair cannot name an `ignores` stub or a bodyless declaration, which are
      list entries and declarations with no body (1 row of the tied population);
    * `hint` -- the shipped pair picks among what is left, and no anchored row in the corpus is left.

    `None` means the text names no position at all.
    """
    if cands is None:
        cands = candidates(compiler_text(text), fname)
    if not cands:
        return None, "none"
    spots = sorted({pos for _kind, pos in cands})
    if len(spots) == 1:
        return spots[0], "only"
    spans = state_spans(text)
    here = [p for p in spots if state_of(spans, p).lower() == (state or "").lower()]
    if len(here) == 1:
        return here[0], "state"
    pool, rule = (here, "state") if here else (spots, "hint")
    if scripted:
        # A scripted export's pair names the body's first compiled statement, so it cannot name an `ignores`
        # list entry or a declaration with no body (a `native`/`delegate` declaration beside the scripted one).
        body_spots = {p for k, p, body in shapes(compiler_text(text), fname) if k != "ignores" and body}
        no_stub = [p for p in pool if p in body_spots]
        if len(no_stub) == 1:
            return no_stub[0], "scripted"
        if no_stub:
            pool = no_stub
    if len(pool) == 1:
        return pool[0], rule
    if w1 is None or w2 is None:
        return None, "ambiguous"
    pick = min(pool, key=lambda p: (abs(line_of(text, p) - w1), abs(p - w2)))
    return pick, "hint"



# --------------------------------------------------------------------------------------------------------------
# A `State` payload's own pair (the state analogue of `derive`, `docs/UNKNOWNS.md` U59).

_STATE_DECL = {"function", "event", "delegate", "operator", "preoperator", "postoperator", "ignores", "var"}
_STATE_MODS = {"simulated", "exec", "native", "final", "static", "private", "protected", "public", "const",
               "latent", "singular", "abstract", "iterator", "reliable", "unreliable", "replication",
               "caching", "cached", "edithide", "editinline", "editconst", "edittext", "noexport", "transient",
               "deprecated", "special", "gui", "auto"}
_STATE_WORD = re.compile(r"[A-Za-z_]\w*")


def _state_ws(text, i, end):
    while i < end:
        if text[i] in " \t\r\n":
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = end if j < 0 or j > end else j + 1
        elif text.startswith("/*", i):
            j = text.find("*/", i)
            i = end if j < 0 else j + 2
        else:
            break
    return i


def _state_skip_decl(text, i, end):
    """Skip one declaration (or `ignores` list) starting at `i`: through its `{ .. }` block or its `;`."""
    j, depth = i, 0
    while j < end:
        c = text[j]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "{" and depth == 0:
            d = 0
            while j < end:
                if text[j] == "{":
                    d += 1
                elif text[j] == "}":
                    d -= 1
                    if d == 0:
                        break
                j += 1
            return min(j + 1, end)
        elif c == ";" and depth <= 0:
            return j + 1
        j += 1
    return end


def _state_code_start(src, bstart, end):
    """The first token of a state's own code: past every declaration at the state's own scope."""
    i, last = bstart, bstart
    while True:
        i = _state_ws(src, i, end)
        if i >= end:
            return _state_ws(src, last, end)
        m = _STATE_WORD.match(src, i)
        if not m:
            return i
        w = m.group(0).lower()
        if w in _STATE_MODS:
            k = m.end()
            while True:
                k = _state_ws(src, k, end)
                mm = _STATE_WORD.match(src, k)
                if not mm:
                    return last
                if mm.group(0).lower() in _STATE_MODS:
                    k = mm.end()
                    continue
                i = _state_skip_decl(src, k, end)
                last = i
                break
            continue
        if w in _STATE_DECL:
            i = _state_skip_decl(src, i, end)
            last = i
            continue
        return i


_STATE_CACHE = {}
_STATE_SPANS = {}


def state_derive(text, state):
    """`(position, rule)` for a `State` payload's own `(Line, TextPos)` pair -- the State analogue of `derive`.

    A `State` export's payload carries `(0, Line, TextPos, ScriptStorageSize)` after its six-value front, the
    layout a `Function` payload has (`tools/uscript-package.py` `pair_at`: `name_end + 4` is the line and
    `name_end + 8` the character). The position is where the state's own label code begins: the first label or
    statement after the declarations at the state's own scope, or the closing brace when the state declares
    nothing there. Measured over the 18 packages: **553 of 553** payloads derive their shipped pair this way
    (`docs/UNKNOWNS.md` U59; the synthetic cases are in `_state_derive_selftest`).
    """
    key = (id(text), state.lower())
    hit = _STATE_CACHE.get(key)
    if hit is not None and hit[0] is text:
        return hit[1], hit[2]
    src = compiler_text(text)
    hit = _STATE_SPANS.get(id(src))
    if hit is not None and hit[0] is src:
        spans_all = hit[1]
    else:
        spans_all = state_spans(src)
        if len(_STATE_SPANS) > 64:
            _STATE_SPANS.clear()
        _STATE_SPANS[id(src)] = (src, spans_all)
    hits = [m for m in STATE_HEAD.finditer(src) if (m.group(1) or "").lower() == state.lower()]
    if len(hits) != 1:
        got = (None, "states=%d" % len(hits))
        if len(_STATE_CACHE) > 512:
            _STATE_CACHE.clear()
        _STATE_CACHE[key] = (text, got[0], got[1])
        return got
    spans = [(n, s, en) for n, s, en in spans_all if n.lower() == state.lower()]
    end = spans[0][2] if len(spans) == 1 else len(src)
    i = _state_ws(src, hits[0].end(), end)
    # a state header may carry `extends ParentState` between its name and its brace (`auto State Swimming
    # extends Wandering`, FishBase): step over it before looking for the body.
    mm = _STATE_WORD.match(src, i) if i < end else None
    if mm is not None and mm.group(0).lower() == "extends":
        k = _state_ws(src, mm.end(), end)
        mm2 = _STATE_WORD.match(src, k) if k < end else None
        i = _state_ws(src, mm2.end() if mm2 else mm.end(), end)
    if i < end and src[i] == "{":
        i += 1
    pos = _state_code_start(src, i, end)
    if len(_STATE_CACHE) > 512:
        _STATE_CACHE.clear()
    _STATE_CACHE[key] = (text, pos, "code")
    return pos, "code"


def candidates(text, fname):
    """`[(kind, position)]`: every position the class text names for `fname`, whichever shape spells it.

    A declaration shape's position is its body's first statement (`anchor`); an `ignores` entry's is the character
    **after** the name -- the compiler visits the identifier and records the position it reached, measured on all
    193 ignores rows as exact once that is the rule, and on none of them at the name's start.
    """
    return [(kind, pos) for kind, pos, _body in shapes(text, fname)]


_SHAPES_CACHE = {}
# The same two fallback shapes as `LOOSE`, with the name captured instead of substituted: the index runs each
# pattern once over the class text and keys the matches by name.
_LOOSE_ALL = (("delegate", re.compile(r"\bdelegate\b[^\n;{}]*?\b([A-Za-z_]\w*)\s*\(", re.I)),
              ("loose", re.compile(r"\bfunction\b[^\n;{}]*?\b([A-Za-z_]\w*)\s*\(", re.I)))
_IGNORES_ALL = re.compile(r"\bignores\b([^;]*);", re.I)
_IDENT = re.compile(r"[A-Za-z_]\w*")


def _shape_index(text):
    """`{lower-case name: [(kind, position, has_body)]}` for every declaration shape in the class text, one scan.

    `shapes()` is asked once per export of a class, so running each shape's pattern over the whole class text
    for every name it declares is O(declarations x text): one `tools/uscript-package.py --roundtrip` of
    `Engine/Projectile.const:MAX_SPAWN_SOUNDS` spent **140 s of 190 s** in those scans (`cProfile`, 2026-12-22,
    20,376 calls of 6.9 ms). Each pattern runs once here and the matches are keyed by name in the order the
    per-name filter appended them -- `strict`, `delegate`, `loose`, `ignores`, `operator` -- and deduped by
    `(kind, position)` per name, which is the list `shapes()` returns.
    """
    hit = _SHAPES_CACHE.get(id(text))
    if hit is not None and hit[0] is text:
        return hit[1]
    idx = collections.defaultdict(list)

    def add(name, cand):
        lst = idx[name.lower()]
        if all(c[:2] != cand[:2] for c in lst):
            lst.append(cand)

    for m in ud()._SRC_FUNC.finditer(text):
        a = anchor(text, m)
        if a is not None:
            add(m.group(2), ("strict", a, _has_body(text, m)))
    for kind, rx in _LOOSE_ALL:
        for m in rx.finditer(text):
            a = anchor(text, m)
            if a is not None:
                add(m.group(1), (kind, a, _has_body(text, m)))
    for m in _IGNORES_ALL.finditer(text):
        span = text[m.start():m.end()].lower()
        # `\b<name>\b` over the whole `ignores ... ;` span selects the name, and its position is the name's
        # first lowercase occurrence in that span (measured: the character after the name).
        for wm in _IDENT.finditer(text[m.start():m.end()]):
            name = wm.group(0).lower()
            at = span.find(name)
            if at >= 0:
                add(name, ("ignores", m.start() + at + len(name), False))
    for name, lst in operator_decls(text).items():
        for a, has_body in lst:
            add(name, ("operator", a, has_body))
    if len(_SHAPES_CACHE) > 64:
        _SHAPES_CACHE.clear()
    _SHAPES_CACHE[id(text)] = (text, idx)
    return idx


def shapes(text, fname):
    """`[(kind, position, has_body)]`: the candidates, and whether the declaration carries a `{ .. }` body.

    A declaration whose `;` comes before any `{` is bodyless (`native`/`delegate`/stub); a scripted export's pair
    cannot name one, which is what separates the four class-level `native function X(...);` + `function X(...)`
    rows the derivation used to leave to the shipped pair. The patterns are scanned once per class text
    (`_shape_index`), not once per exported name.
    """
    return list(_shape_index(text).get(fname.lower(), ()))


def _has_body(text, m):
    """True when the declaration matched at `m` opens a body before its closing `;` -- `anchor()`'s own test."""
    src = blanked(text)
    brace = src.find("{", m.start())
    semi = src.find(";", m.start())
    return brace >= 0 and (semi < 0 or brace < semi)


def pick(text, cands, w1, w2):
    """The candidate the payload's (line, offset) pair names: nearest line, then nearest character.

    Both words are needed. The line alone cannot separate two declarations of one name sitting in different states,
    and the character alone would let a long line elsewhere win; the two orderings pick the same candidate on all
    11,686 rows, which is why the pair can be trusted as one position rather than two tests.
    """
    return min(cands, key=lambda c: (abs(text.count("\n", 0, c[1]) + 1 - w1), abs(c[1] - w2)))


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def ud():
    """`tools/uscript-dis.py` as a module: `locate()` and the declaration pattern are its answers, not ours."""
    global UD
    if UD is None:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        spec = importlib.util.spec_from_file_location("sg1_uscript_dis",
                                                      os.path.join(ROOT, "tools", "uscript-dis.py"))
        UD = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(UD)
    return UD


def packages(path):
    """Every `*.u` under a System directory, or the one package named."""
    if os.path.isdir(path):
        return [os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
    return [path]


def class_texts(pkg):
    """{class name: (its `ScriptText`, the blank lines it begins with)}.

    The reader is `ue2pkg.text_buffer`, shared with `tools/pkg-script-text.py` and every consumer of the extracted
    tree: the text starts where the export's own length field says, so a class's leading banner comment and its
    leading blank lines are part of the count the compiler wrote (`blanks` is measured, not restored).
    """
    out = {}
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Class":
            continue
        try:
            text = pkg.script_text(e)
        except ValueError as exc:
            raise SystemExit("header-run: %s" % exc)
        if text is None:
            continue
        blanks, probe = 0, 0
        while text.startswith("\r\n", probe) or text.startswith("\n", probe):
            probe += 2 if text.startswith("\r\n", probe) else 1
            blanks += 1
        out[pkg.name(e["name"])] = (text, blanks)
    return out


def outer_class(pkg, e):
    """The `Class` export a function reaches through its outers: a state declaration's outer is a state."""
    byidx = {i + 1: x for i, x in enumerate(pkg.exports)}
    cur, hops = e, 0
    while cur is not None and hops < 5:
        if pkg.class_name_of(cur) == "Class":
            return cur
        o = cur.get("outer", 0)
        cur = byidx.get(o) if o > 0 else None
        hops += 1
    return None


# `unaligned` in `locate()`'s vocabulary is the operator declaration, and that is what `matching_baseline.csv` calls
# `operator`; the mapping is one name per population, so a count in one artifact can be checked against the other.
STATUS = {"ok": "scripted", "scriptless": "scriptless", "unaligned": "operator", "short": "short",
          "empty": "empty"}


# A body's first *statement* is what the pair names, and the lines it skips are the three shapes that carry no
# statement: a blank line, a comment, and a `local` declaration. Measured on the rows whose line word already agrees
# (11,564): `w2` lands on a statement line on 11,260, on the closing brace of an empty body on 303, and on the `;` of
# a declaration that has no body on the rest -- never on a comment, a blank line or a `local`.
DECL = re.compile(r"(?:local|const)[ \t]+", re.I)          # a declaration, not a statement
LOCAL = DECL                                                          # kept for the callers that name it


_BLANK_CACHE = {}


def blanked(text):
    """The class text as the compiler read it: an arm this build did not compile is blanked **in place**.

    The build compiled the XBox arms, so `#ifdefXBox`, `#ifndefPS2` and `#ifndefPC` are code and `#ifdefPS2`,
    `#ifdefPC` and `#ifndefXBox` are text. Blanking rather than deleting keeps every position, so the pair a
    payload carries still names the same character -- and `anchor()` then looks *past* an arm instead of into it.
    `#else` is not modelled and a directive whose name the rule does not know is read as active, the same
    reading `tools/uscript-package.py`'s `active_arms` (now this function) applies to a declaration.
    """
    hit = _BLANK_CACHE.get(id(text))
    if hit is not None and hit[0] is text:
        return hit[1]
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
    got = "".join(out)
    if len(_BLANK_CACHE) > 64:
        _BLANK_CACHE.clear()
    _BLANK_CACHE[id(text)] = (text, got)
    return got


def anchor(text, m):
    """The text offset the payload's `w2` names, or `None` when the declaration has no body to name.

    A `;` before any `{` is a declaration with no body (`delegate OnAdjustVolume( float NewVolume );`), and the pair
    points at that `;`. Otherwise the anchor is the body's first **compiled statement**: whitespace, `//` and
    `/* */` comments, preprocessor lines, an arm this build did not compile, and a `local` or `const` declaration
    are all skipped, and the first character left is the answer -- the closing brace for an empty body.

    **What is not a statement is not the anchor (2026-12-01).** Three shapes used to be read as one, and each read
    as a text difference on the corpus: an `#ifdefPS2`/`#ifdefPC` arm at a body's head (its own statements are
    text in this build, not code), a `local` declaration split over two lines (the anchor landed on the
    continuation, so `local bool bRun, bDuck,` / `bJump;` anchored at `bJump`), and a `const` inside a body
    (`const COLUMN_INDENT = 0.03;`). Skipping the three gives `d_char`/`d_line` 0 on 11,687 of 11,687 anchored
    rows; before it, 11,668 of 11,687, with the 19 named on `docs/L1_READINESS.md`.
    """
    src = blanked(text)
    i = m.start()
    brace = src.find("{", i)
    semi = src.find(";", i)
    if semi >= 0 and (brace < 0 or semi < brace):
        return semi
    if brace < 0:
        return None
    pos, end = brace + 1, len(src)
    while pos < end:
        while pos < end and src[pos] in " \t\r\n":
            pos += 1
        if pos >= end:
            return None
        if src.startswith("//", pos):
            e = src.find("\n", pos)
            pos = end if e < 0 else e + 1
        elif src.startswith("/*", pos):
            e = src.find("*/", pos)
            if e < 0:
                return None
            pos = e + 2
        elif DECL.match(src, pos):
            e = src.find(";", pos)
            pos = end if e < 0 else e + 1
        elif src[pos] == "#":
            e = src.find("\n", pos)
            pos = end if e < 0 else e + 1
        else:
            return pos
    return None


def operator_run(pay):
    """`(w0..w3, start, end, front5)` for an operator payload `locate()` refuses, or `None`.

    An operator declaration's payload decodes its front at the same eight bytes and in the same shape as every other
    `Function`, but the sixth value is the operator's **symbol** in the name table (not the export's name), so the
    name test is the only thing that fails. Its body ends on a two-byte `0b 47` where a scripted body carries a third
    byte (`04`) in front of it, and the 7-byte tail behind that still holds the native token, the precedence and the
    flags -- the flags are what say this is an operator and not a desynced front.
    """
    import struct                                                 # noqa: PLC0415 - stdlib, kept local to the matcher
    n = len(pay)
    if n < 6 + 16 + 7:
        return None
    flags = struct.unpack_from("<I", pay, n - 4)[0]
    if not flags & FLAGS_OPERATOR:
        return None
    front, off = [], 0
    for _ in range(6):
        try:
            v, off = ud().read_index(pay, off)
        except IndexError:
            return None
        front.append(v)
    if not 6 <= off <= 12:
        return None                                   # the six-value front's width: 8 on 12,360 rows, 9 where the
                                                      # sixth value is a two-byte compact (`Dot`, `Cross`, ...)
    if pay[n - 10:n - 7] == ud().EPILOGUE:
        end = n - 7
    elif pay[n - 9:n - 7] == b"\x0b\x47":
        end = n - 9
    else:
        return None
    start = off + 16
    if start >= end:
        return None
    return struct.unpack_from("<4I", pay, off), start, end, front[5]


def census(path):
    """One row per `Function` export: the four words of its run and the declaration they point at."""
    import struct                                                 # noqa: PLC0415 - stdlib, kept local to the matcher
    from ue2pkg import Package                                    # noqa: PLC0415
    rows = []
    for one in packages(path):
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        pname = os.path.basename(one)
        texts = class_texts(pkg)
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function" or e.get("outer", 0) <= 0:
                continue
            status, body, start, end, name_end, _front = ud().locate(e, pkg.data)
            cls = outer_class(pkg, e)
            cname = pkg.name(cls["name"]) if cls else ""
            fname = pkg.name(e["name"])
            row = {"package": pname, "class": cname, "function": fname,
                   "status": STATUS.get(status, status), "script_bytes": end - start}
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            op = operator_run(pay) if status == "unaligned" else None
            if op:
                w, start, end, front5 = op
                row["status"] = "operator"
                row["script_bytes"] = end - start
                row["front5"] = pkg.name(front5) if 0 < front5 < len(pkg.names) else ""
            elif name_end and name_end + 16 <= len(pay) and status in ("ok", "scriptless"):
                w = struct.unpack_from("<4I", pay, name_end)
            else:
                w = (None, None, None, None)
            row.update({"w0": w[0], "w1": w[1], "w2": w[2], "w3": w[3]})
            if status == "ok" and cname:
                text, blanks = texts.get(cname, ("", 0))
                row["blanks"] = blanks
                if text:
                    cands = candidates(text, fname)
                    row["decls"] = len(cands)
                    # The derivation the writer uses: positions from the text the compiler parses, separated by
                    # the declaration's state and by the shape that offered them. `positions` counts distinct
                    # positions (not shapes) -- 10,650 rows carry two shapes for one declaration, and only 2,048
                    # name more than one position.
                    owner_state = ""
                    if e["outer"] > 0:
                        outer = pkg.exports[e["outer"] - 1]
                        if pkg.class_name_of(outer) == "State":
                            owner_state = pkg.name(outer["name"])
                    ccands = candidates(compiler_text(text), fname)
                    spots = sorted({pos for _kind, pos in ccands})
                    pos, rule = derive(text, fname, owner_state, w[1], w[2], scripted=True, cands=ccands)
                    row["positions"] = len(spots)
                    row["owner"] = owner_state
                    row["rule"] = rule
                    row["derived"] = "" if pos is None else pos
                    row["derive_ok"] = "" if pos is None else (1 if pos == w[2] else 0)
                    if len(spots) > 1:
                        spans = state_spans(text)
                        along = {p: sorted({k for k, q in ccands if q == p}) for p in spots}
                        row["pos_states"] = "|".join(state_of(spans, p) for p in spots)
                        row["pos_kinds"] = "|".join("+".join(along[p]) for p in spots)
                    if cands:
                        # The pair is one (line, offset) position; the candidate it names is picked on both words,
                        # and the shape that offered it is recorded rather than the shape that matched first.
                        kind, a = pick(text, cands, w[1], w[2])
                        row["decl_kind"] = kind
                        ls = text.rfind("\n", 0, a) + 1
                        le = text.find("\n", a)
                        le = len(text) if le < 0 else le
                        row["body_line"] = line_of(text, a)
                        row["decl_line"] = row["body_line"]
                        row["decl_off"] = ls
                        row["line_at_w2"] = text.count("\n", 0, w[2]) + 1 if w[2] < len(text) else ""
                        row["shift"] = (row["line_at_w2"] - w[1]) if row["line_at_w2"] != "" else ""
                        row["w2_in_line"] = int(ls <= w[2] <= le)
                        row["anchored"] = 1
                        row["body_off"] = a
                        row["d_char"] = w[2] - a
                        row["d_line"] = w[1] - row["body_line"]
                    else:
                        row["decl_kind"] = "none"
            rows.append(row)
    return rows


def totals(rows):
    """The counts the page quotes and `--check` reconciles, all from the CSV."""
    c = collections.Counter()
    blank_keys = set()
    shift_keys = set()
    tie_keys = set()
    prof = collections.defaultdict(list)
    for r in rows:
        c["rows"] += 1
        c["status:" + r["status"]] += 1
        if r.get("w0") not in ("", None):
            c["run"] += 1
            c["w0_zero"] += 1 if int(r["w0"]) == 0 else 0
        if r["status"] == "scripted":
            kind = r.get("decl_kind") or "none"
            c["kind:" + kind] += 1
            c["decls_known"] += 1 if kind != "none" else 0
            c["decls_one"] += 1 if str(r.get("decls")) == "1" else 0
            if kind == "ignores":
                c["ignores_exact"] += 1 if str(r.get("shift")) == "0" else 0
            c["no_decl"] += 1 if kind == "none" else 0
            c["blank_rows"] += 1 if str(r.get("blanks") or "0") != "0" else 0
            if str(r.get("blanks") or "0") != "0":
                blank_keys.add((r["package"], r["class"]))
                c["blank_exact"] += 1 if str(r.get("shift")) == "0" else 0
            if r.get("shift") not in ("", None):
                s = int(r["shift"])
                if s:
                    shift_keys.add((r["package"], r["class"]))
                c["shift_known"] += 1
                c["shift_zero"] += 1 if s == 0 else 0
                c["shift_two"] += 1 if abs(s) <= 2 else 0
                c["shift_neg"] += 1 if s < 0 else 0
                c["shift_pos"] += 1 if s > 0 else 0
            c["in_line"] += int(r.get("w2_in_line") or 0)
            if str(r.get("anchored")) == "1":
                c["anchor_known"] += 1
                dc, dl = int(r["d_char"]), int(r["d_line"])
                c["anchor_exact"] += 1 if dc == 0 and dl == 0 else 0
                c["dc_nonzero"] += 1 if dc else 0
                c["dc_small"] += 1 if dc and abs(dc) <= 4 else 0
                c["dl_nonzero"] += 1 if dl else 0
                c["dc_abs_max"] = max(c["dc_abs_max"], abs(dc))
                c["dl_abs_max"] = max(c["dl_abs_max"], abs(dl))
                prof[(r["package"], r["class"])].append((int(r["w1"]), dc, dl))
            elif kind not in ("none", "ignores"):
                c["anchor_gap"] += 1
                c["anchor_gap:" + kind] += 1
        if r.get("rule"):
            c["derive_rows"] += 1
            c["derive:" + r["rule"]] += 1
            c["derive_ok"] += int(r.get("derive_ok") or 0)
            if str(r.get("positions") or "") not in ("", "1"):
                c["tie_rows"] += 1
                tie_keys.add((r["package"], r["class"]))
        if r.get("w3") not in ("", None) and r.get("script_bytes") not in ("", None):
            c["w3_ge"] += 1 if int(r["w3"]) >= int(r["script_bytes"]) else 0
            c["w3_eq"] += 1 if int(r["w3"]) == int(r["script_bytes"]) else 0
        if r["status"] == "operator":
            c["op_run"] += 1 if r.get("w3") not in ("", None) else 0
            c["op_symbol"] += 1 if r.get("front5") else 0
            c["op_extra"] += 1 if r.get("front5") and r["front5"] != r["function"] else 0
    for _key, v in prof.items():
        bad = [x for x in v if x[1] or x[2]]
        if not bad:
            continue
        c["delta_classes"] += 1
        c["delta_rows"] += len(bad)
        c["delta_all"] += 1 if len(bad) == len(v) else 0
        pairs = {(x[1], x[2]) for x in v}
        c["head_classes"] += 1 if len(pairs) == 1 else 0
        c["step_classes"] += 1 if len(pairs) > 1 else 0
        if len(pairs) > 1:
            srt = sorted(v)
            c["delta_steps"] += sum(1 for i in range(len(srt) - 1)
                                    if (srt[i + 1][1], srt[i + 1][2]) != (srt[i][1], srt[i][2]))
    c["blank_classes"] = len(blank_keys)
    c["tie_classes"] = len(tie_keys)
    c["shift_classes"] = len(shift_keys)
    res = residue(rows)
    c["res_rows"] = len(res)
    c["res_classes"] = len({(r["package"], r["class"]) for r in res})
    c["res_head"] = sum(1 for r in res if r["kind"] == "head")
    c["res_steps"] = sum(1 for r in res if r["kind"] == "step")
    c["res_max"] = max([abs(int(r["step_chars"])) for r in res] or [0])
    c["res_max_after"] = next(("%s.%s" % (r["class"], r["to_function"]) for r in res
                               if abs(int(r["step_chars"])) == c["res_max"]), "")
    c["res_small"] = sum(1 for r in res if abs(int(r["step_lines"])) <= 4)
    for p in profile(rows):
        c["prof_classes"] += 1
        c["prof_" + p["trend"]] += 1
        c["prof_exact_chars"] += p["exact_chars"]
        c["prof_const_chars"] += p["const_chars"]
        c["prof_step_chars"] += p["step_chars"]
        c["prof_samples"] += p["samples"]
        if p["trend"] != "clean":
            c["prof_residue_classes"] += 1
    return c


def profile(rows):
    """One row per class: its samples in text order, the change points, and the characters in each kind of span.

    Three spans, and the names say what each proves. `exact_chars` sit between two samples whose delta is (0, 0), so
    the shipped text and the compiler's agree on their length across that stretch; `const_chars` sit between two
    samples carrying the *same* non-zero delta, so the stretch is the same length on both sides at a constant
    offset; `step_chars` sit across a change point, where the difference is inside the span and the span is only an
    upper bound. `trend` names the class shapes: `clean` (no sample off), `head` (every sample off by one constant,
    so the difference is in the class head and nothing after it), `tail` (only the last sample is off, so the text
    ends early) and `interior` (the delta comes and goes, so the text carries the difference in the middle).
    """
    by = collections.defaultdict(list)
    for r in rows:
        if str(r.get("anchored")) != "1":
            continue
        by[(r["package"], r["class"])].append((int(r["body_off"]), r["function"], int(r["d_line"]),
                                              int(r["d_char"])))
    out = []
    for key in sorted(by):
        v = sorted(by[key])
        exact = const = step = 0
        steps = up = down = 0
        max_step, max_after = 0, ""
        for i in range(1, len(v)):
            span = v[i][0] - v[i - 1][0]
            d0, d1 = (v[i - 1][2], v[i - 1][3]), (v[i][2], v[i][3])
            if d0 == d1:
                if d0 == (0, 0):
                    exact += span
                else:
                    const += span
            else:
                step += span
                steps += 1
                delta = d1[1] - d0[1]
                up += 1 if delta > 0 else 0
                down += 1 if delta < 0 else 0
                if abs(delta) > abs(max_step):
                    max_step, max_after = delta, v[i][1]
        pairs = {(x[2], x[3]) for x in v}
        if len(pairs) == 1:
            trend = "clean" if pairs == {(0, 0)} else "head"
        elif steps == 1 and (v[-1][2], v[-1][3]) != (0, 0) and all(x[2] == 0 and x[3] == 0 for x in v[:-1]):
            trend = "tail"
        else:
            trend = "interior"
        out.append({"package": key[0], "class": key[1], "samples": len(v), "first_off": v[0][0],
                    "last_off": v[-1][0], "head_dc": v[0][3], "head_dl": v[0][2], "last_dc": v[-1][3],
                    "last_dl": v[-1][2], "min_dc": min(x[3] for x in v), "max_dc": max(x[3] for x in v),
                    "min_dl": min(x[2] for x in v), "max_dl": max(x[2] for x in v), "steps": steps,
                    "steps_up": up, "steps_down": down, "max_step": max_step, "max_step_after": max_after,
                    "span_chars": v[-1][0] - v[0][0], "exact_chars": exact, "const_chars": const,
                    "step_chars": step, "trend": trend})
    return out


def write_profile(out, rows):
    path = os.path.join(out, PROFILE)
    os.makedirs(out, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=PROFILE_ROW, lineterminator="\n")
        wr.writeheader()
        for r in profile(rows):
            wr.writerow(r)
    return path


def read_profile(path=None):
    path = path or os.path.join(ROOT, "inventory", PROFILE)
    if not os.path.exists(path):
        raise SystemExit("header-run: %s is missing (run `make header-run`)" % path)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def residue(rows):
    """One row per place a class's delta moves: the head, and every change point after it.

    `header_run.csv` carries one delta per sample, and a reader who wants to look at the text where the difference
    sits needs the *span*: which declaration the delta moves after, by how much, and how many characters and lines
    of the class's text sit between that sample and the next one. That is the span the difference has to be inside,
    because both ends of it are measured positions.

    `kind` is `head` when the class's first sample is already off -- the difference is in its head and never comes
    back -- and `step` at every change point after it. A class with two samples can only show a `head`.
    """
    by = collections.defaultdict(list)
    for r in rows:
        if str(r.get("anchored")) != "1":
            continue
        by[(r["package"], r["class"])].append((int(r["body_off"]), r["function"], int(r["d_line"]),
                                               int(r["d_char"]), int(r["body_line"])))
    out = []
    for key in sorted(by):
        v = sorted(by[key])
        first = (v[0][2], v[0][3])
        if first != (0, 0):
            out.append({"package": key[0], "class": key[1], "order": 0, "kind": "head",
                        "from_function": "", "from_dc": "", "from_dl": "",
                        "to_function": v[0][1], "to_dc": v[0][3], "to_dl": v[0][2],
                        "step_chars": v[0][3], "step_lines": v[0][2],
                        "before_chars": 0, "before_lines": 0,
                        "after_chars": (v[1][0] - v[0][0]) if len(v) > 1 else 0,
                        "after_lines": (v[1][4] - v[0][4]) if len(v) > 1 else 0})
        for i in range(1, len(v)):
            d0, d1 = (v[i - 1][2], v[i - 1][3]), (v[i][2], v[i][3])
            if d0 == d1:
                continue
            out.append({"package": key[0], "class": key[1], "order": i, "kind": "step",
                        "from_function": v[i - 1][1], "from_dc": d0[1], "from_dl": d0[0],
                        "to_function": v[i][1], "to_dc": d1[1], "to_dl": d1[0],
                        "step_chars": d1[1] - d0[1], "step_lines": d1[0] - d0[0],
                        "before_chars": v[i][0] - v[i - 1][0],
                        "before_lines": v[i][4] - v[i - 1][4],
                        "after_chars": (v[i + 1][0] - v[i][0]) if i + 1 < len(v) else 0,
                        "after_lines": (v[i + 1][4] - v[i][4]) if i + 1 < len(v) else 0})
    return out


def write_residue(out, rows):
    path = os.path.join(out, RESIDUE)
    os.makedirs(out, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=RESIDUE_ROW, lineterminator="\n")
        wr.writeheader()
        for r in residue(rows):
            wr.writerow(r)
    return path


def read_residue(path=None):
    path = path or os.path.join(ROOT, "inventory", RESIDUE)
    if not os.path.exists(path):
        raise SystemExit("header-run: %s is missing (run `make header-run`)" % path)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def ties(rows):
    """One row per `Function` whose class text names its name at more than one position.

    A projection of `header_run.csv`: the positions, the state each sits in, the shape that offered it and the rule
    the pair was derived by. It is a read of the artifact, so `--check` rebuilds it and compares row for row.
    """
    out = []
    for r in rows:
        if str(r.get("positions") or "") in ("", "1"):
            continue
        out.append({"package": r["package"], "class": r["class"], "function": r["function"],
                    "owner": r.get("owner") or "", "positions": r["positions"],
                    "states": r.get("pos_states") or "", "kinds": r.get("pos_kinds") or "",
                    "rule": r.get("rule") or "", "derived": r.get("derived") or "",
                    "w1": r.get("w1") or "", "w2": r.get("w2") or "",
                    "exact": "" if r.get("derive_ok") in ("", None) else int(r["derive_ok"])})
    return out


def write_ties(out, rows):
    path = os.path.join(out, TIES)
    os.makedirs(out, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=TIES_ROW, lineterminator="\n")
        wr.writeheader()
        for r in ties(rows):
            wr.writerow(r)
    return path


def read_ties(path=None):
    path = path or os.path.join(ROOT, "inventory", TIES)
    if not os.path.exists(path):
        raise SystemExit("header-run: %s is missing (run `make header-run`)" % path)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def read_rows(path=None):
    path = path or os.path.join(ROOT, "inventory", OUT)
    if not os.path.exists(path):
        raise SystemExit("header-run: %s is missing (run `make header-run`)" % path)
    with open(path, newline="", encoding="utf-8") as fh:
        rdr = csv.DictReader(fh)
        missing = [c for c in ROW if c not in (rdr.fieldnames or [])]
        if missing:
            raise SystemExit("header-run: %s has no %s column" % (path, ", ".join(missing)))
        return list(rdr)


def write_csv(rows, out):
    path = os.path.join(out, OUT)
    os.makedirs(out, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=ROW, extrasaction="ignore")
        wr.writeheader()
        for r in rows:
            wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in ROW})
    return path


def block(rows):
    """The page's block, built from the CSV alone so `--check-doc` and `--write-doc` cannot disagree."""
    c = totals(rows)
    n = c["run"]
    lines = []
    a = lines.append
    a("| measure | answer |")
    a("|---|---|")
    a("| `Function` payloads carrying the run | **%d** of %d exports (%d scripted, %d scriptless; the %d operator "
      "declarations carry it too, read without the name test) |"
      % (n, c["rows"], c["status:scripted"], c["status:scriptless"], c["status:operator"]))
    a("| `w0` == 0 | **%d of %d** -- the dword behind `Ar.Ver() >= 0x77`, live at version 130 and always zero |"
      % (c["w0_zero"], n))
    a("| `w3` >= the stored script | **%d of %d**; equal on %d, larger wherever the script carries a compact index "
      "operand (`w3` is the in-memory size `--sizefield` measures) |"
      % (c["w3_ge"], c["run"], c["w3_eq"]))
    if c["shift_known"]:
        a("| `w1`/`w2` are a (line, offset) pair | the line `w2` falls on is `w1` on **%d** of %d, within two lines "
          "on **%d**; %d above and %d below |"
          % (c["shift_zero"], c["shift_known"], c["shift_two"], c["shift_pos"], c["shift_neg"]))
        a("| the count starts at the text start | the text begins where the `TextBuffer` export's length field says "
          "it does, so **%d** rows in **%d** classes open with a blank line, and the count is exact on **%d** of them |"
          % (c["blank_rows"], c["blank_classes"], c["blank_exact"]))
    a("| the pair names a position the text spells | a declaration's is its body's first statement (`anchor`), an "
      "`ignores` entry's is the character after the name; both are exact (`d_char` and `d_line` 0) on **%d** of "
      "**%d** anchored rows |"
      % (c["anchor_exact"], c["anchor_known"]))
    a("| how many positions the text offers | **%d** of %d rows place the declaration, **%d** of them at more than "
      "one position; the pair picks the one it names (nearest line, then nearest character) |"
      % (c["decls_known"], c["status:scripted"], c["decls_known"] - c["decls_one"]))
    a("| the `ignores` rows are the compiler's stub list | **%d** `Function` exports answer to an `ignores ...;` "
      "entry, and on **%d** of them the run points at the character **after** the name in that list |"
      % (c["kind:ignores"], c["ignores_exact"]))
    if c["dc_nonzero"]:
        a("| the rows it cannot place | **%d** rows in **%d** classes carry a delta: up to **%d** characters and "
          "**%d** lines, and **%d** of the rows are within four characters |"
          % (c["dc_nonzero"], c["delta_classes"], c["dc_abs_max"], c["dl_abs_max"], c["dc_small"]))
    else:
        a("| the rows it cannot place | **none** -- every anchored row's pair is the character the text names |")
    a("| what the pair confirms | over **%d** classes and %d samples, **%d** characters of the class text sit between "
      "two exact samples, %d at a constant offset and %d across a change point |"
      % (c["prof_classes"], c["prof_samples"], c["prof_exact_chars"], c["prof_const_chars"],
         c["prof_step_chars"]))
    a("| the residue by class shape | **%d** classes are `clean`, **%d** `head` (one constant delta: the text "
      "reproduces after the head), **%d** `tail` (only the last sample is off) and **%d** `interior` (the delta comes "
      "and goes) |"
      % (c["prof_clean"], c["prof_head"], c["prof_tail"], c["prof_interior"]))
    if c["res_rows"]:
        a("| where the delta moves | **%d** rows in **%d** classes (`inventory/header_run_residue.csv`): **%d** off from "
          "the class's first sample and **%d** change points, each with the declaration it moves after and the text span "
          "on either side; the largest is **%d** characters (`%s`), and **%d** of the rows move by four lines or less |"
          % (c["res_rows"], c["res_classes"], c["res_head"], c["res_steps"], c["res_max"], c["res_max_after"],
             c["res_small"]))
    else:
        a("| where the delta moves | **nowhere**: no row's pair disagrees with the position the text spells once an "
          "arm this build did not compile, a `local` and a `const` are read as declarations and not statements "
          "(`inventory/header_run_residue.csv` is empty) |")
    if c["shift_pos"] + c["shift_neg"]:
        a("| the line word alone under-reports it | `shift` is non-zero on **%d** rows in **%d** classes only, because a "
          "character delta that spans whole lines leaves the line word equal |"
          % (c["shift_pos"] + c["shift_neg"], c["shift_classes"]))
    else:
        a("| the two words agree | `w2` falls on `w1`'s line on **every** row (%d of %d) once the text starts where "
          "the export says it does: the head this reader used to cut was the only thing that separated them |"
          % (c["shift_zero"], c["shift_known"]))
    a("| the declaration the pair picked | **%d** of %d scripted rows: %d strict, %d `delegate`, %d with the "
      "modifiers the pattern hides, %d an `ignores` entry, %d by none |"
      % (c["decls_known"], c["status:scripted"], c["kind:strict"], c["kind:delegate"], c["kind:loose"],
         c["kind:ignores"], c["kind:none"]))
    a("| the operator payloads' front | **%d** of %d operator payloads decode the same six-value front; the sixth "
      "value names an operator symbol (`front5`) on **%d** and the export's own name on %d |"
      % (c["op_run"], c["status:operator"], c["op_symbol"], c["op_run"] - c["op_symbol"]))
    return "\n".join(lines)


def write_doc(path, rows):
    text = open(path, encoding="utf-8").read()
    if DOC_START not in text or DOC_END not in text:
        raise SystemExit("header-run: %s has no %s marker" % (path, DOC_START))
    head, rest = text.split(DOC_START, 1)
    _old, tail = rest.split(DOC_END, 1)
    out = head + DOC_START + "\n" + block(rows) + "\n" + DOC_END + tail
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(out)
    return 0


def check_doc(path, rows):
    text = open(path, encoding="utf-8").read()
    if DOC_START not in text or DOC_END not in text:
        print("FAIL header-run: %s has no %s marker" % (path, DOC_START))
        return 1
    got = text.split(DOC_START, 1)[1].split(DOC_END, 1)[0].strip("\n")
    want = block(rows)
    if got != want:
        got_lines, want_lines = got.split("\n"), want.split("\n")
        for i, (g, w) in enumerate(zip(got_lines, want_lines)):
            if g != w:
                print("FAIL header-run: %s row %d is stale:\n  have: %s\n  want: %s" % (path, i + 1, g, w))
                break
        else:
            print("FAIL header-run: %s block has %d rows, the artifact gives %d"
                  % (path, len(got_lines), len(want_lines)))
        return 1
    print("ok   header-run: %s's block matches the artifact (%d rows)" % (path, len(rows)))
    return 0


def _anchor_selftest():
    """Three synthetic bodies, one per shape the anchor now crosses; the old rule fails all three.

    An `#ifdefPS2` arm at the body's head, a `local` declaration split over two lines, and a `const` inside a
    body. Each was a row of the corpus's 19-row residue, so a gate that only re-reads the CSV cannot see the rule
    regress -- `--check` runs without a dump, and these cases need none either.
    """
    cases = [
        ("function Foo()\r\n{\r\n#ifdefPS2\t\r\n\tif (A != None)\r\n\t\tPlay(A);\r\n#endif\r\n\r\n"
         "\tSuper.Foo();\r\n}\r\n", "Super.Foo();"),
        ("function Bar()\r\n{\r\n\tlocal bool bRun, bDuck,\r\n\t\tbJump;\r\n\r\n\tbRun = true;\r\n}\r\n",
         "bRun = true;"),
        ("function Baz()\r\n{\r\n\tlocal int i;\r\n\r\n\tconst K = 3;\r\n\r\n\ti = K;\r\n}\r\n",
         "i = K;"),
    ]
    fails = 0
    for body, want in cases:
        m = ud()._SRC_FUNC.search(body)
        a = anchor(body, m) if m is not None else None
        if a is None or not body.startswith(want, a):
            print("FAIL header-run: the anchor on a synthetic body names %r, not %r"
                  % (body[a:a + 16] if a is not None else None, want))
            fails += 1
    return fails


def _derive_selftest():
    """A synthetic class whose name is declared twice, in three body shapes, and once in a comment.

    `--check` runs without a dump, so the rule's four separations need cases the artifact cannot supply: a braced
    state, a brace-less state (a run of declarations that ends at the next header), an `ignores` stub beside a
    body, and a declaration inside a comment.
    """
    text = ("class A extends B;\r\n\r\n"
            "function Foo()\r\n{\r\n\tif (A != None)\r\n\t\tPlay(A);\r\n}\r\n\r\n"
            "state S1\r\n{\r\n\tfunction Foo()\r\n\t{\r\n\t\tStop();\r\n\t}\r\n}\r\n\r\n"
            "state S2\r\n\r\nfunction Foo()\r\n{\r\n\tGotoState('S1');\r\n}\r\n\r\n"
            "state S3\r\n\r\nignores Bar;\r\n\r\n"
            "function Bar()\r\n{\r\n\tif (B) Stop();\r\n}\r\n\r\n"
            "// function Commented()\r\n// {\r\n//\tCommented();\r\n// }\r\n")
    fails = 0
    want = (("S1", "Stop();"), ("S2", "GotoState('S1');"), ("", "if (A != None)"))
    for state, body in want:
        pos, rule = derive(text, "Foo", state)
        if pos is None or not text.startswith(body, pos):
            print("FAIL header-run: the pair of Foo in state %r derived %r (%s), want %r"
                  % (state or "class", text[pos:pos + 16] if pos is not None else None, rule, body))
            fails += 1
    pos, rule = derive(text, "Bar", "")
    if pos is None or rule != "scripted" or not text.startswith("if (B) Stop();", pos):
        print("FAIL header-run: a scripted export beside an ignores stub derived %r (%s), want the body at `if (B)`"
              % (text[pos:pos + 16] if pos is not None else None, rule))
        fails += 1
    # A bodyless declaration beside the scripted one (`native function X(...);` + `function X(...)`) -- four
    # class-level rows in the corpus (Weapon.GetErrorVec/GetFireStart, HitEffectManager.SetupFade/Update).
    two = ("class A extends B;\r\n\r\n"
           "native function Barmy(float accuracy);\r\n"
           "function Barmy(float accuracy)\r\n{\r\n\tif (A != None)\r\n\t\tPlay(A);\r\n}\r\n")
    pos, rule = derive(two, "Barmy", "")
    if pos is None or rule != "scripted" or not two.startswith("if (A != None)", pos):
        print("FAIL header-run: a native declaration beside the scripted function derived %r (%s), want the body"
              % (two[pos:pos + 16] if pos is not None else None, rule))
        fails += 1
    spots = sorted({p for _k, p in candidates(code_text(text), "Commented")})
    if spots:
        print("FAIL header-run: a declaration inside a comment names %d positions" % len(spots))
        fails += 1
    # An operator declaration is spelled by its symbol while the export carries the composed record name
    # (`EqualEqual_IntInt`): the shape composes it through native-operators.py and anchors on the `;` (native) or the
    # body's first statement (scripted).
    ops = ("class A extends B;\r\n\r\n"
           "native(242) static final operator(24) bool == ( int A, int B );\r\n"
           "static final operator(24) bool == ( Map A, Map B )\r\n{\r\n\treturn A.K ~= B.K;\r\n}\r\n")
    pos, rule = derive(ops, "EqualEqual_IntInt", "")
    if pos is None or rule != "only" or ops[pos] != ";":
        print("FAIL header-run: a native operator declaration derived %r (%s), want the `;`"
              % (ops[pos:pos + 16] if pos is not None else None, rule))
        fails += 1
    pos, rule = derive(ops, "EqualEqual_MapMap", "")
    if pos is None or rule != "only" or not ops.startswith("return A.K", pos):
        print("FAIL header-run: a scripted operator declaration derived %r (%s), want the body"
              % (ops[pos:pos + 16] if pos is not None else None, rule))
        fails += 1
    return fails


def _state_derive_selftest():
    """Synthetic states for the State pair rule: labelled code, statement code, no code, a brace-less body,
    an inactive `#ifdefPS2` arm, and a `simulated function` before the code."""
    text = ("class A extends B;\r\n\r\n"
            "state S1\r\n{\r\n\tfunction Landed(vector V)\r\n\t{\r\n\t\tSetPhysics(PHYS_None);\r\n\t}\r\n\r\n"
            "Dead:\r\n\tSleep(5);\r\n}\r\n\r\n"
            "state S2 { Stop(); }\r\n\r\n"
            "state S3\r\n{\r\n\tfunction Foo() { Stop(); }\r\n}\r\n\r\n"
            "state S4\r\n\tsimulated function Bar() { Stop(); }\r\n\r\n"
            "Begin:\r\n\tSleep(1);\r\n\r\n"
            "state S5\r\n{\r\n#ifdefPS2\r\n\tDead:\r\n\t\tSleep(9);\r\n#endif\r\n\tSleep(2);\r\n}\r\n\r\n"
            "state S6\r\n{\r\n\tStop();\r\n}\r\n")
    src = compiler_text(text)
    fails = 0
    wants = [("S1", "Dead:"), ("S2", "Stop();"), ("S4", "Begin:"), ("S5", "Sleep(2);"), ("S6", "Stop();")]
    for state, want in wants:
        pos, rule = state_derive(text, state)
        at = src.find(want, src.find("state " + state))
        if pos is None or pos != at:
            print("FAIL header-run: state %s derived %d (%s), want %d (%r)"
                  % (state, pos if pos is not None else -1, rule, at, want))
            fails += 1
    # a state whose body declares nothing at its own scope: its pair is its closing brace
    pos, rule = state_derive(text, "S3")
    close = [en for n, _s, en in state_spans(src) if n == "S3"][0]
    if pos is None or pos != close:
        print("FAIL header-run: a state with declarations and no code derived %r (%s), want its closing brace"
              % (src[pos:pos + 8] if pos is not None else None, rule))
        fails += 1
    return fails


def _shapes_selftest():
    """`shapes()` (the per-text index) against the per-name scan it replaced, on one synthetic class.

    Every shape in one text: a strict declaration declared twice (class level and a state), a `delegate`, the
    loose `native(N) ... function` spelling, an `ignores` list, a composed operator declaration and a
    declaration inside a comment. The reference loop is the old per-name filter; the index must return the
    same candidates for every name in the text and none for a name it does not declare.
    """
    text = ("class A extends B;\r\n\r\n"
            "var int Health;\r\n"
            "native function NativeFn(int A);\r\n"
            "function Foo()\r\n{\r\n\tif (A != None)\r\n\t\tPlay(A);\r\n}\r\n\r\n"
            "state S1\r\n{\r\n\tfunction Foo()\r\n\t{\r\n\t\tStop();\r\n\t}\r\n}\r\n\r\n"
            "delegate OnAdjustVolume(float NewVolume);\r\n"
            "native(225) static final function float VSize(vector V);\r\n"
            "ignores Bar, Baz;\r\n"
            "function Bar()\r\n{\r\n\tif (B) Stop();\r\n}\r\n\r\n"
            "native(242) static final operator(24) bool == ( int A, int B );\r\n"
            "// function Commented()\r\n// {\r\n//\tCommented();\r\n// }\r\n")
    src = compiler_text(text)

    def reference(t, fname):
        out = []
        low = fname.lower()
        for m in ud()._SRC_FUNC.finditer(t):
            if m.group(2).lower() == low:
                a = anchor(t, m)
                if a is not None:
                    out.append(("strict", a, _has_body(t, m)))
        for kind, pattern in LOOSE:
            for m in re.finditer(pattern % re.escape(fname), t, re.I):
                a = anchor(t, m)
                if a is not None:
                    out.append((kind, a, _has_body(t, m)))
        for m in re.finditer(IGNORES % re.escape(fname), t, re.I):
            span = t[m.start():m.end()].lower()
            at = span.find(low)
            if at >= 0:
                out.append(("ignores", m.start() + at + len(fname), False))
        for a, has_body in operator_decls(t).get(low, []):
            out.append(("operator", a, has_body))
        seen, uniq = set(), []
        for c in out:
            if c[:2] not in seen:
                seen.add(c[:2])
                uniq.append(c)
        return uniq

    fails = 0
    for name in ("Foo", "Bar", "Baz", "VSize", "OnAdjustVolume", "EqualEqual_IntInt",
                 "Commented", "NoSuch"):
        want = reference(src, name)
        got = shapes(src, name)
        if got != want:
            print("FAIL header-run: the shape index of %s is %r, the per-name scan gives %r"
                  % (name, got, want))
            fails += 1
    if not any(k == "ignores" for k, _p, _b in shapes(src, "Bar")):
        print("FAIL header-run: an `ignores` list offers no candidate for Bar")
        fails += 1
    if not any(k == "operator" for k, _p, _b in shapes(src, "EqualEqual_IntInt")):
        print("FAIL header-run: an operator declaration offers no candidate for EqualEqual_IntInt")
        fails += 1
    return fails


def check():
    """No dump: the artifact's own counts against the other generator that counts the same corpus."""
    rows = read_rows()
    c = totals(rows)
    if not os.path.exists(os.path.join(ROOT, BASELINE)):
        print("FAIL header-run: %s is missing" % BASELINE)
        return 1
    base = {}
    with open(os.path.join(ROOT, BASELINE), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            base[r["package"]] = r
    mine = collections.Counter()
    for r in rows:
        mine[(r["package"], r["status"])] += 1
    fails = _anchor_selftest() + _derive_selftest() + _state_derive_selftest() + _shapes_selftest()
    for pkg, b in sorted(base.items()):
        for status, column in (("scripted", "scripted"), ("scriptless", "scriptless"), ("operator", "operator")):
            want, got = int(b[column] or 0), mine[(pkg, status)]
            if want != got:
                print("FAIL header-run: %s has %d %s rows, matching_baseline.csv says %d"
                      % (pkg, got, status, want))
                fails += 1
    if c["w0_zero"] != c["run"]:
        print("FAIL header-run: %d of %d rows carry a non-zero w0" % (c["run"] - c["w0_zero"], c["run"]))
        fails += 1
    if c["kind:strict"] + c["kind:delegate"] + c["kind:loose"] + c["kind:ignores"] + c["kind:none"] \
            != c["status:scripted"]:
        print("FAIL header-run: the declaration kinds do not add up to the scripted rows")
        fails += 1
    if c["op_run"] != c["status:operator"]:
        print("FAIL header-run: %d of %d operator rows carry no run (%s)"
              % (c["status:operator"] - c["op_run"], c["status:operator"],
                 ", ".join("%s.%s" % (r["class"], r["function"]) for r in rows
                           if r["status"] == "operator" and r.get("w3") in ("", None))[:400]))
        fails += 1
    for r in rows:
        if r["status"] == "operator" and r.get("front5") in ("", None):
            print("FAIL header-run: operator row %s.%s names no symbol (%s)"
                  % (r["class"], r["function"], r["status"]))
            fails += 1
            break
    if c["kind:ignores"] and c["ignores_exact"] != c["kind:ignores"]:
        print("FAIL header-run: %d of %d ignores rows do not land on the character after the name in the list"
              % (c["kind:ignores"] - c["ignores_exact"], c["kind:ignores"]))
        fails += 1
    if c["anchor_known"] + c["anchor_gap"] != c["decls_known"]:
        print("FAIL header-run: %d anchored + %d unanchored rows do not add up to the %d declared rows"
              % (c["anchor_known"], c["anchor_gap"], c["decls_known"]))
        fails += 1
    if c["anchor_gap"]:
        print("FAIL header-run: %d declared rows have a declaration shape with no body to anchor (%s)"
              % (c["anchor_gap"], ", ".join("%s=%d" % (k.split(":")[1], v) for k, v in c.items()
                                            if k.startswith("anchor_gap:"))))
        fails += 1
    if any(not r.get("body_off") for r in rows if r.get("decl_kind") not in ("", None, "none")):
        print("FAIL header-run: a row the pair placed carries no text position")
        fails += 1
    if c["delta_classes"] != c["prof_classes"] - c["prof_clean"]:
        print("FAIL header-run: %d classes carry a delta but %d are not `clean`"
              % (c["delta_classes"], c["prof_classes"] - c["prof_clean"]))
        fails += 1
    for p in profile(rows):
        if int(p["exact_chars"]) + int(p["const_chars"]) + int(p["step_chars"]) != int(p["span_chars"]):
            print("FAIL header-run: %s.%s's spans do not add up to its text span"
                  % (p["package"], p["class"]))
            fails += 1
            break
    want = profile(rows)
    got = read_profile()
    if len(got) != len(want):
        print("FAIL header-run: %s has %d rows, the artifact gives %d" % (PROFILE, len(got), len(want)))
        fails += 1
    else:
        for g, w in zip(got, want):
            if any(str(g.get(k, "")) != str(w[k]) for k in PROFILE_ROW):
                print("FAIL header-run: %s row %s.%s is stale: %r vs %r"
                      % (PROFILE, w["package"], w["class"],
                         {k: g.get(k) for k in PROFILE_ROW}, w))
                fails += 1
                break
    resid = residue(rows)
    got = read_residue()
    if len(got) != len(resid):
        print("FAIL header-run: %s has %d rows, the artifact gives %d" % (RESIDUE, len(got), len(resid)))
        fails += 1
    else:
        for g, w in zip(got, resid):
            if any(str(g.get(k, "")) != str(w[k]) for k in RESIDUE_ROW):
                print("FAIL header-run: %s row %s.%s order %s is stale: %r vs %r"
                      % (RESIDUE, w["package"], w["class"], w["order"],
                         {k: g.get(k) for k in RESIDUE_ROW}, w))
                fails += 1
                break
    want = ties(rows)
    got = read_ties()
    if len(got) != len(want):
        print("FAIL header-run: %s has %d rows, the artifact gives %d" % (TIES, len(got), len(want)))
        fails += 1
    else:
        for g, w in zip(got, want):
            if any(str(g.get(k, "")) != str(w[k]) for k in TIES_ROW):
                print("FAIL header-run: %s row %s.%s is stale: %r vs %r"
                      % (TIES, w["class"], w["function"], {k: g.get(k) for k in TIES_ROW}, w))
                fails += 1
                break
    # The rule's own claim: a pair derived from the text -- `only`, `state` or `scripted` -- is the shipped pair.
    # A row that needed the shipped pair to pick is `hint`, and it is the residue the ties artifact names.
    loose = [r for r in rows if r.get("rule") in ("only", "state", "scripted") and str(r.get("derive_ok")) != "1"]
    if loose:
        print("FAIL header-run: %d rows derived by the text are not the shipped pair (%s)"
              % (len(loose), ", ".join("%s.%s=%s/%s" % (r["class"], r["function"], r.get("rule"),
                                                        r.get("derive_ok")) for r in loose[:6])))
        fails += 1
    if c["derive_rows"] and c["derive_ok"] == c["derive_rows"]:
        print("note header-run: the text derives every anchored row -- no `hint` row is left")
    # The two artifacts read the same change points: a class's steps plus its head is how many rows the residue
    # must carry, and a disagreement means one of the two readings lost a change point rather than found one.
    prof = {(p["package"], p["class"]): p for p in profile(rows)}
    counts = collections.Counter((r["package"], r["class"]) for r in resid)
    for key, p in prof.items():
        head = 1 if (int(p["head_dc"]), int(p["head_dl"])) != (0, 0) else 0
        if counts[key] != int(p["steps"]) + head:
            print("FAIL header-run: %s.%s has %d residue rows but %d change points and head %d"
                  % (key[0], key[1], counts[key], int(p["steps"]), head))
            fails += 1
            break
    if c["delta_rows"] != c["dc_nonzero"] or c["dc_nonzero"] < c["dl_nonzero"]:
        print("FAIL header-run: the delta columns disagree (dc %d, dl %d, rows %d): a row with a line delta and no "
              "character delta is impossible in one text" % (c["dc_nonzero"], c["dl_nonzero"], c["delta_rows"]))
        fails += 1
    if c["delta_classes"] != c["head_classes"] + c["step_classes"]:
        print("FAIL header-run: %d classes carry a delta but %d + %d are counted"
              % (c["delta_classes"], c["head_classes"], c["step_classes"]))
        fails += 1
    if not fails:
        print("ok   header-run: %d rows, %d carry the run (operator included), w0 zero on all, per-package counts "
              "equal to matching_baseline.csv" % (c["rows"], c["run"]))
    return 1 if fails else 0


def report(rows):
    c = totals(rows)
    print("header-run: %d Function exports, %d carry the 16-byte run (%d scripted, %d scriptless, %d operator); "
          "%d ignored events answer to an ignores list, %d rows name no declaration at all"
          % (c["rows"], c["run"], c["status:scripted"], c["status:scriptless"], c["status:operator"],
             c["kind:ignores"], c["kind:none"]))
    print("  w0 == 0: %d of %d" % (c["w0_zero"], c["run"]))
    print("  w3 >= the stored script: %d, equal on %d" % (c["w3_ge"], c["w3_eq"]))
    print("  declarations: %d strict, %d delegate, %d loose, %d ignores, %d none of %d scripted"
          % (c["kind:strict"], c["kind:delegate"], c["kind:loose"], c["kind:ignores"], c["kind:none"],
             c["status:scripted"]))
    print("  operator payloads: %d of %d decoded without the name test, %d name a symbol in front5"
          % (c["op_run"], c["status:operator"], c["op_symbol"]))
    if c["shift_known"]:
        print("  line(w2) - w1: exact %d, within two lines %d, above %d, below %d, of %d"
              % (c["shift_zero"], c["shift_two"], c["shift_pos"], c["shift_neg"], c["shift_known"]))
        print("  rows whose class text opens with a blank line: %d in %d classes"
              % (c["blank_rows"], c["blank_classes"]))
        print("  the pair to the body's first statement: exact on %d of %d declared rows; %d rows in %d classes "
              "carry a delta (max %d chars, %d lines; %d classes constant, %d varying over %d change points)"
              % (c["anchor_exact"], c["anchor_known"], c["dc_nonzero"], c["delta_classes"], c["dc_abs_max"],
                 c["dl_abs_max"], c["head_classes"], c["step_classes"], c["delta_steps"]))
        print("  the line word alone catches %d of them, in %d classes"
              % (c["shift_pos"] + c["shift_neg"], c["shift_classes"]))
        print("  profile: %d classes, exact %d chars, constant-offset %d, at a change point %d "
              "(clean %d, head %d, tail %d, interior %d)"
              % (c["prof_classes"], c["prof_exact_chars"], c["prof_const_chars"], c["prof_step_chars"],
                 c["prof_clean"], c["prof_head"], c["prof_tail"], c["prof_interior"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("system", nargs="?", help="a System directory (or one package) to measure")
    ap.add_argument("-o", "--out", help="write inventory/header_run.csv into this directory")
    ap.add_argument("--report", action="store_true", help="print the read from the committed artifact")
    ap.add_argument("--write-doc", metavar="PATH")
    ap.add_argument("--check-doc", metavar="PATH")
    ap.add_argument("--check", action="store_true", help="no dump: reconcile with matching_baseline.csv")
    ap.add_argument("--profile", action="store_true",
                    help="write inventory/header_run_profile.csv from the committed artifact (no dump)")
    ap.add_argument("--residue", action="store_true",
                    help="write inventory/header_run_residue.csv from the committed artifact (no dump)")
    ap.add_argument("--ties", action="store_true",
                    help="write inventory/header_run_ties.csv from the committed artifact (no dump)")
    args = ap.parse_args()

    if args.check:
        return check()
    if args.write_doc or args.check_doc:
        rows = read_rows(os.path.join(args.out, OUT) if args.out else None)
        return write_doc(args.write_doc, rows) if args.write_doc else check_doc(args.check_doc, rows)
    if args.profile:
        rows = read_rows(os.path.join(args.out, OUT) if args.out else None)
        print("wrote %s (%d classes)" % (write_profile(args.out or os.path.join(ROOT, "inventory"), rows),
                                         len(profile(rows))))
        return 0
    if args.residue:
        rows = read_rows(os.path.join(args.out, OUT) if args.out else None)
        print("wrote %s (%d change points)" % (write_residue(args.out or os.path.join(ROOT, "inventory"), rows),
                                               len(residue(rows))))
        return 0
    if args.ties:
        rows = read_rows(os.path.join(args.out, OUT) if args.out else None)
        print("wrote %s (%d tied rows)" % (write_ties(args.out or os.path.join(ROOT, "inventory"), rows),
                                          len(ties(rows))))
        return 0
    if args.report:
        return report(read_rows(os.path.join(args.out, OUT) if args.out else None))
    if not args.system:
        ap.error("a System directory, --report, or --check is required")
    rows = census(args.system)
    if args.out:
        path = write_csv(rows, args.out)
        print("wrote %s (%d rows)" % (path, len(rows)))
        print("wrote %s (%d tied rows)" % (write_ties(args.out, rows), len(ties(rows))))
    return report(rows)


if __name__ == "__main__":
    sys.exit(main())
