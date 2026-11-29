#!/usr/bin/env python3
"""The four dwords `UStruct::Serialize` writes after `FriendlyName`, measured payload by payload.

`UStruct::Serialize` (`0x000392b0`) is the reader here: after `Super`, `Children` and `FriendlyName` it writes a
dword behind the `Ar.Ver() >= 0x77` gate, two more dwords, and the script. The build's packages are version **130**
(docs/BYTECODE.md, "The payload's tail"), so the gate fires and a `Function` payload carries a fixed **16-byte run**
between `FriendlyName` and the script -- the offset `--start` measured three ways, without saying what the run holds.

    python3 tools/header-run.py SYSTEM_DIR -o inventory     # writes inventory/header_run.csv
    python3 tools/header-run.py --report                    # the same read, printed
    python3 tools/header-run.py --write-doc docs/BYTECODE.md
    python3 tools/header-run.py --check-doc docs/BYTECODE.md
    python3 tools/header-run.py --check                     # no dump: reconciles with matching_baseline.csv

Four words, four answers (measured 2026-11-28, re-measured 2026-11-29 over all 18 packages, 12,472 `Function`
exports):

* `w0` is **zero in every payload that carries the run** (12,360 of 12,360). It is the version-gated field, not a
  header value the locator can use: nothing about it varies, so a reader would gain nothing from it.
* `w1`/`w2` are a **source line and character offset** pair, and the position is the function's **body**, not its
  declaration: `w2` is the first character after the declaration's `{` (the column histogram peaks at 1 -- the
  first character of the body's first line -- and `w2 - first token` is 0 on 6,269 rows), and the line `w2` falls on
  is `w1` on **11,564 of 11,677** (99.0%). The count starts at the **text start**, not at the first `class `/`//`
  token: 52 classes begin with one or more blank lines before that token (409 rows with one, 60 with two, 12 with
  four), the compiler counted them, and the token strip swallows them -- which is what the 430 rows that looked one
  line early were. Walking the cut back over every leading `\\r\\n` is the rule (`blanks` says what it restored per
  class), and 405 of the 481 restored rows are then exact. The 113 that still disagree sit in 20 classes and are a
  different fact: the pair is **the body's first statement**, so the rule that finds it from the text (skip the
  `{`, blanks, comments and `local` lines) reproduces the payload to the character and the line on **11,224 of the
  11,581** declared rows -- and the 357 it does not are the text differing, measured in `d_char`/`d_line`; the 113
  are the subset where the character delta is not a whole number of lines, so the line word catches them and the
  text this tool reads and the text the compiler read differ *before* the function, not in how lines are counted.
  Two rival counting rules are now measured negatives with their controls: block comments (38 of the 113 carry one
  before the offset, but **4,909** exact rows do too) and `#`/`#exec` directives (1 of the 113, against **1,263**
  exact rows), so neither is what the compiler counted differently. The shift also changes sign inside a single
  class (`TransientAmbientCreature` runs +1..+4 and then -1..-2), which rules out a constant per-class offset.
  The character delta is the wider instrument: **357 rows in 85 classes**, in 27 of which it is one constant for the
  whole class (the head differs) and in 58 of which it changes between declarations, up to 96,153 characters and
  3,503 lines in `Engine.PlayerController` -- that class's shipped text is a shorter revision, not a trimmed head.
* `w3` is the script's size **in memory**, with every compact index operand widened to four bytes -- the field
  `--sizefield` measures exactly (11,687 of 11,687); this tool prints the same word as a control, not as a new claim.
* **All 12,472 `Function` exports carry the run, the 112 operator declarations included.** Their front decodes at
  the same offset (eight bytes) and in the same shape, but its sixth value is the operator's own **symbol** in the
  name table (`-`, `*`, `+=`, ...) rather than the export's name, and the export's name index appears nowhere in the
  payload -- which is the whole of what made `locate()` answer `unaligned` for them. Their body ends on a two-byte
  `0b 47` where a scripted body carries `04 0b 47`, so the run is read here without the name test and the script's
  end is taken from that marker. `front5` records the symbol the sixth value names.

The declaration each row is measured against comes from the tree's own pattern first (`strict`), then from three
looser shapes the tree's pattern cannot spell: a `delegate` declaration, a `function` whose modifiers sit between
`native(` and the keyword (`native(225) static final function float VSize(...)`), and an entry in a class's
`ignores ...;` list. `decl_kind` records which shape found it: **105** of the 106 rows that read "no declaration" are
`ignores` entries (the compiler writes a stub `Function` per ignored event, and its line word points at the name
inside the list on **105 of 105**), and the last one, `BotScarab.DoBury`, is absent from its class's text altogether.

`--check` needs no dump: every row's status is counted per package and compared with `inventory/matching_baseline.csv`'s
`scripted` / `scriptless` / `operator` columns, which is the same corpus counted by a different generator.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "header_run.csv"
DOC_START = "<!-- generated:header-run -->"
DOC_END = "<!-- /generated:header-run -->"
BASELINE = os.path.join("inventory", "matching_baseline.csv")

# `Operator | PreOperator` in the `FunctionFlags` dword a payload's tail ends on: an operator declaration's front
# cannot be aligned by its name (see `operator_run`), so the flags are the only thing that identifies it.
FLAGS_OPERATOR = 0x1000 | 0x2000

ROW = ["package", "class", "function", "status", "w0", "w1", "w2", "w3", "script_bytes",
       "decls", "decl_kind", "decl_line", "decl_off", "line_at_w2", "shift", "w2_in_line", "blanks",
       "front5", "anchored", "body_off", "body_line", "d_char", "d_line"]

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


class Hit:
    """A declaration found without a match of its own: an `ignores` list names its event by bare identifier, so
    the only position it can report is the identifier's."""

    def __init__(self, start):
        self._start = start

    def start(self):
        return self._start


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
    """{class name: (its `ScriptText` cut where the compiler's line count started, blank lines restored)}.

    The rest of the tree cuts the buffer at its first `class ` or `//` token, which is right whenever that token
    opens the buffer's text. It is wrong for the 51 classes whose text begins with blank line(s) before the token:
    the compiler counted those lines, the strip removes them, and every line word in that class then reads one (or
    two, or four) too large. Walking the cut back over every leading `\\r\\n` restores the count -- measured, that is
    the whole of the 430-row "one line early" population -- and `blanks` keeps what each class needed.
    """
    out = {}
    for i, e in enumerate(pkg.exports, 1):
        if pkg.class_name_of(e) != "Class":
            continue
        for kid in pkg.exports:
            if kid["outer"] != i:
                continue
            if pkg.class_name_of(kid) != "TextBuffer" or pkg.name(kid["name"]) != "ScriptText":
                continue
            raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
            starts = [x for x in (raw.find(b"class ", 0, 4096), raw.find(b"//", 0, 4096)) if x >= 0]
            if not starts:
                break
            cut = min(starts)
            blanks = 0
            while cut >= 2 and raw[cut - 2:cut] == b"\r\n":
                cut -= 2
                blanks += 1
            out[pkg.name(e["name"])] = (raw[cut:].rstrip(b"\x00").decode("latin1", "replace"), blanks)
            break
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


def declarations(text, fname):
    """(hits, kind): the declaration matches and which shape found them -- `strict`, `delegate`, `loose`,
    `ignores`, `none`."""
    hits = [m for m in ud()._SRC_FUNC.finditer(text) if m.group(2).lower() == fname.lower()]
    if hits:
        return hits, "strict"
    for kind, pattern in LOOSE:
        hits = list(re.finditer(pattern % re.escape(fname), text, re.I))
        if hits:
            return hits, kind
    hits = []
    for m in re.finditer(IGNORES % re.escape(fname), text, re.I):
        span = text[m.start():m.end()].lower()
        at = span.find(fname.lower())
        if at >= 0:
            hits.append(Hit(m.start() + at))
    if hits:
        return hits, "ignores"
    return [], "none"


# A body's first *statement* is what the pair names, and the lines it skips are the three shapes that carry no
# statement: a blank line, a comment, and a `local` declaration. Measured on the rows whose line word already agrees
# (11,564): `w2` lands on a statement line on 11,260, on the closing brace of an empty body on 303, and on the `;` of
# a declaration that has no body on the rest -- never on a comment, a blank line or a `local`.
LOCAL = re.compile(r"(?i)local\b")


def anchor(text, m):
    """The text offset the payload's `w2` names, or `None` when the declaration has no body to name.

    A `;` before any `{` is a declaration with no body (`delegate OnAdjustVolume( float NewVolume );`), and the pair
    points at that `;`. Otherwise skip whitespace, `//` and `/* */` comments and `local` lines and answer the first
    character left -- which is the closing brace for an empty body.
    """
    i = m.start()
    brace = text.find("{", i)
    semi = text.find(";", i)
    if semi >= 0 and (brace < 0 or semi < brace):
        return semi
    if brace < 0:
        return None
    pos, end = brace + 1, len(text)
    while pos < end:
        while pos < end and text[pos] in " \t\r\n":
            pos += 1
        if pos >= end:
            return None
        if text.startswith("//", pos):
            e = text.find("\n", pos)
            pos = end if e < 0 else e + 1
        elif text.startswith("/*", pos):
            e = text.find("*/", pos)
            if e < 0:
                return None
            pos = e + 2
        elif LOCAL.match(text, pos):
            e = text.find("\n", pos)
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
                    hits, kind = declarations(text, fname)
                    row["decl_kind"] = kind
                    row["decls"] = len(hits)
                    if hits:
                        # The pair is a (line, offset); the candidate whose line is nearest `w1` is the one the
                        # declaration names, and an ambiguous name is flagged rather than dropped.
                        m = min(hits, key=lambda h: abs(text.count("\n", 0, h.start()) + 1 - w[1]))
                        ls = text.rfind("\n", 0, m.start()) + 1
                        le = text.find("\n", ls)
                        le = len(text) if le < 0 else le
                        row["decl_line"] = text.count("\n", 0, m.start()) + 1
                        row["decl_off"] = ls
                        row["line_at_w2"] = text.count("\n", 0, w[2]) + 1 if w[2] < len(text) else ""
                        row["shift"] = (row["line_at_w2"] - w[1]) if row["line_at_w2"] != "" else ""
                        row["w2_in_line"] = int(ls <= w[2] <= le)
                        # An `ignores` entry names an event whose body is the compiler's stub, so the list has no
                        # position to compare; every other declaration shape has one.
                        a = anchor(text, m) if kind != "ignores" else None
                        row["anchored"] = 0 if a is None else 1
                        if a is not None:
                            row["body_off"] = a
                            row["body_line"] = text.count("\n", 0, a) + 1
                            row["d_char"] = w[2] - a
                            row["d_line"] = w[1] - row["body_line"]
            rows.append(row)
    return rows


def totals(rows):
    """The counts the page quotes and `--check` reconciles, all from the CSV."""
    c = collections.Counter()
    blank_keys = set()
    shift_keys = set()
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
                c["dl_nonzero"] += 1 if dl else 0
                c["dc_abs_max"] = max(c["dc_abs_max"], abs(dc))
                c["dl_abs_max"] = max(c["dl_abs_max"], abs(dl))
                prof[(r["package"], r["class"])].append((int(r["w1"]), dc, dl))
            elif kind not in ("none", "ignores"):
                c["anchor_gap"] += 1
                c["anchor_gap:" + kind] += 1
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
    c["shift_classes"] = len(shift_keys)
    return c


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
        a("| the count starts at the text start | **%d** rows in **%d** classes carry a blank line the token strip "
          "swallows, and the restored count is exact on **%d** of them |"
          % (c["blank_rows"], c["blank_classes"], c["blank_exact"]))
    a("| the pair names the body's first statement | the rule below reproduces it to the character and the line "
      "(`d_char` and `d_line` both 0) on **%d** of **%d** declared rows |"
      % (c["anchor_exact"], c["anchor_known"]))
    a("| the rows it cannot place | **%d** rows in **%d** classes carry a delta: up to **%d** characters and **%d** "
      "lines. **%d** of those classes hold one constant offset (the class head differs), **%d** change it between "
      "declarations (**%d** change points) |"
      % (c["dc_nonzero"], c["delta_classes"], c["dc_abs_max"], c["dl_abs_max"], c["head_classes"],
         c["step_classes"], c["delta_steps"]))
    a("| the line word alone under-reports it | `shift` is non-zero on **%d** rows in **%d** classes only, because a "
      "character delta that spans whole lines leaves the line word equal |"
      % (c["shift_pos"] + c["shift_neg"], c["shift_classes"]))
    a("| declaration found in the shipped text | **%d** of %d scripted rows (%d strict, %d `delegate`, %d with the "
      "modifiers the pattern hides, %d an `ignores` entry, %d by none); %d name it more than once |"
      % (c["decls_known"], c["status:scripted"], c["kind:strict"], c["kind:delegate"], c["kind:loose"],
         c["kind:ignores"], c["kind:none"], c["decls_known"] - c["decls_one"]))
    a("| the `ignores` rows are the compiler's stub list | **%d** `Function` exports answer to an `ignores ...;` "
      "entry, and on **%d** of them the run's line word is the line of the **name inside that list** |"
      % (c["kind:ignores"], c["ignores_exact"]))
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
    fails = 0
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
        print("FAIL header-run: %d of %d ignores rows do not land on the name inside the list"
              % (c["kind:ignores"] - c["ignores_exact"], c["kind:ignores"]))
        fails += 1
    if c["anchor_known"] + c["anchor_gap"] + c["kind:ignores"] != c["decls_known"]:
        print("FAIL header-run: %d anchored + %d unanchored rows do not add up to the %d declared rows"
              % (c["anchor_known"], c["anchor_gap"], c["decls_known"]))
        fails += 1
    if c["anchor_gap"]:
        print("FAIL header-run: %d declared rows have a declaration shape with no body to anchor (%s)"
              % (c["anchor_gap"], ", ".join("%s=%d" % (k.split(":")[1], v) for k, v in c.items()
                                            if k.startswith("anchor_gap:"))))
        fails += 1
    if any(str(r.get("anchored")) == "1" for r in rows if r.get("decl_kind") == "ignores"):
        print("FAIL header-run: an `ignores` row carries an anchor -- a name in a list has no body")
        fails += 1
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
        print("  rows whose class text needed a blank line restored: %d in %d classes"
              % (c["blank_rows"], c["blank_classes"]))
        print("  the pair to the body's first statement: exact on %d of %d declared rows; %d rows in %d classes "
              "carry a delta (max %d chars, %d lines; %d classes constant, %d varying over %d change points)"
              % (c["anchor_exact"], c["anchor_known"], c["dc_nonzero"], c["delta_classes"], c["dc_abs_max"],
                 c["dl_abs_max"], c["head_classes"], c["step_classes"], c["delta_steps"]))
        print("  the line word alone catches %d of them, in %d classes"
              % (c["shift_pos"] + c["shift_neg"], c["shift_classes"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("system", nargs="?", help="a System directory (or one package) to measure")
    ap.add_argument("-o", "--out", help="write inventory/header_run.csv into this directory")
    ap.add_argument("--report", action="store_true", help="print the read from the committed artifact")
    ap.add_argument("--write-doc", metavar="PATH")
    ap.add_argument("--check-doc", metavar="PATH")
    ap.add_argument("--check", action="store_true", help="no dump: reconcile with matching_baseline.csv")
    args = ap.parse_args()

    if args.check:
        return check()
    if args.write_doc or args.check_doc:
        rows = read_rows(os.path.join(args.out, OUT) if args.out else None)
        return write_doc(args.write_doc, rows) if args.write_doc else check_doc(args.check_doc, rows)
    if args.report:
        return report(read_rows(os.path.join(args.out, OUT) if args.out else None))
    if not args.system:
        ap.error("a System directory, --report, or --check is required")
    rows = census(args.system)
    if args.out:
        path = write_csv(rows, args.out)
        print("wrote %s (%d rows)" % (path, len(rows)))
    return report(rows)


if __name__ == "__main__":
    sys.exit(main())
