#!/usr/bin/env python3
"""What the positions of `UState`'s masks are called: the `ignores` clause is the label table.

`docs/UNKNOWNS.md` U17 has held one question open since the state header was named: the eight bytes at `+0x80`
are a `ProbeMask` and the eight at `+0x88` an `IgnoreMask`, the code combines them
(`Frame.ProbeMask = (Old->ProbeMask | New->ProbeMask) & New->IgnoreMask`, `FUN_00048e90`) and never tests a bit
with an immediate, so the index space was assigned by the compiler that cooked these packages -- and
`UState::FuncMap`, the map that would name a position, arrives at package version 160 while this build is 130.

The map is not needed. **UnrealScript has a syntax that writes the mask down:** a state may declare
`ignores Trigger, Timer;`, and the compiler clears exactly those positions in that state's `IgnoreMask`. The
shipped class text carries 230 such clauses, and each one is a labelled example of the index space: the clause
names the functions, the record carries the bits.

The table is read off the corpus without a guess. For a bit `b` and a name `n`:

* if any row that clears `b` does *not* ignore `n`, then `b` is not `n` -- the strict rule, and it is what
  eliminates every wrong candidate (`SeePlayer` is not bit 41: the 26 rows that clear 41 never mention it);
* a name whose candidate set is a single bit, that bit's candidate set that name alone, is assigned; both sets
  are then pruned of what the assignment used, and the pass repeats to a fixed point.

What the corpus cannot separate is reported as a **group**, never guessed: `HitWall` and `Falling` are ignored
together in all 15 rows that mention either, so bits 9 and 10 are `{HitWall, Falling}` in some order, and
`NotifyHeadVolumeChange`/`NotifyPhysicsVolumeChange` are the same story for 49/51.

Two controls come out of the same walk. A row is **explained** when the bits it clears are exactly the bits of
the names its clause lists, and the ones it does not explain are counted, not hidden. And the same table reads
the other mask: what a state *declares* (`function`/`event` in its body) should be the bits its `ProbeMask` sets,
so `bit 16 = BeginState` is tested against the states that declare `BeginState` instead of asserted -- with the
state's own paper trail visible, because that side also carries what a state inherits.

**The keyword's case is part of the reader, and reading only the lowercase spelling cost four positions.** The
shipped text spells the declaration both `state Dying` and `State Dying`; the second form is 112 of the tree's
1,108 blocks, and eleven classes (`Bird`, `Pawn`, `UnrealPawn`, `TransientAmbientPawn`, `BotBase`, `BotEnemy`,
`BotLite`, `BotRep`, `Controller`, `KeyPickup`, `Pickup`) write every clause-carrying state that way. A reader that
required the lowercase keyword found no block, so those clauses landed at the class's **top level**, where they read
as a default-state clause that joins only a class-level record -- and the class-level records carry `IgnoreMask`
all ones, so they joined nothing and four names (`AnimEnd`, `BaseChange`, `Landed`, `Touch`) never reached the table.
Folded, the same corpus joins **121 rows over 36 classes** instead of 104 over 30, and the class-scope clause count
falls to **0**: no shipped class declares `ignores` outside a state, so the 22 clauses that used to be reported as
a default-state residue were never class-level at all. What the corrected join moves: `HitWall` and `Falling`
separate (bits 9 and 10, on `UnrealPawn.FeigningDeath` alone, whose clause names `Bump` and `HitWall` and not
`Falling`), `Touch` is named at bit 13 on three rows over two packages, and the two wide groups that held 9/10 and
30 narrow to what the corpus still cannot separate.

**The names that carry no position are two different residues, and the artifact now lists them.** A name's
*candidates* are the positions every row that mentions it clears. When that set is empty the corpus says nothing
about it at all (`takedamage` rides 23 rows over 9 classes and they share no cleared bit); when every candidate is
already held by another name, its carriers are a subset of the coarser name's and the strict rule cannot tell them
apart (`receivewarning`'s 20 rows all clear `SeePlayer`'s position 40). Both are published with their carrier
counts, so the next reader knows which name is one carrier away from a position and which one the corpus has
already answered as far as it can.

    python3 tools/state-mask-labels.py --lines "$WORK/scripts-all" -o inventory --write-doc docs/NATIVE_VM.md
    python3 tools/state-mask-labels.py --report
    python3 tools/state-mask-labels.py --check-doc docs/NATIVE_VM.md   # reads the committed artifact, no dump
    python3 tools/state-mask-labels.py --check                          # synthetic, no dump, writes nothing

Reads the class text and two committed artifacts (`state_code.csv`, `class_record_front_fields.csv`); no package
is re-read, no boot, no Ghidra round. Counts and names only -- the tree already carries both.
"""
import argparse
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

ARTIFACT = "state_mask_labels.csv"
STATE_ARTIFACT = "state_code.csv"
FRONT_ARTIFACT = "class_record_front_fields.csv"
DOC_MARK = ("<!-- generated:state-mask-labels -->", "<!-- /generated:state-mask-labels -->")
COLUMNS = ["side", "bit", "name", "rows", "classes", "packages", "support", "rule", "competes",
           "clauses", "exact", "names", "unmapped", "records", "cleared", "values", "class_rows",
           "class_all_ones", "state_blocks", "state_blocks_capital", "class_scope",
           "bits_named", "bits_grouped", "bits_unreached"]
FULL = (1 << 64) - 1
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# -- the class text: `ignores` clauses and the functions a state declares -----------------------------------

def strip_comments(text):
    """Blank comments, keep quoted literals: a clause inside a comment is not a clause."""
    out = []
    i, n, mode, quote = 0, len(text), 0, ""
    while i < n:
        c = text[i]
        if mode == 0:
            if c == "/" and i + 1 < n and text[i + 1] == "/":
                mode = 1
                i += 2
                continue
            if c == "/" and i + 1 < n and text[i + 1] == "*":
                mode = 2
                i += 2
                continue
            if c in "\"'":
                quote, mode = c, 3
                out.append(c)
                i += 1
                continue
            out.append(c)
            i += 1
        elif mode == 1:
            if c == "\n":
                mode = 0
                out.append(c)
            i += 1
        elif mode == 2:
            if c == "*" and i + 1 < n and text[i + 1] == "/":
                mode = 0
                i += 2
            else:
                i += 1
        else:
            out.append(c)
            if c == quote:
                mode = 0
            i += 1
    return "".join(out)


STATE_KW = (r"(?m)^[ \t]*(?:(?i:simulated|auto|native)[ \t]+)*(?i:(state))(?![A-Za-z0-9_])[ \t]*"
            r"(?:\([^)]*\)[ \t]*)?([A-Za-z_][A-Za-z0-9_]*)[^{;]*\{")
BLOCK = re.compile(STATE_KW)


def state_spans(text):
    """`(state, start, end, body, keyword)` for every `state X { ... }` block, braces balanced.

    The keyword is folded case-insensitively, because the shipped text spells it both ways: `state Dying` and
    `State Dying` are the same declaration to the compiler, and 112 of the tree's blocks use the capital spelling.
    (An earlier reading accepted only the lowercase one, and a capital block's `ignores` clause then landed at the
    class's top level, where it read as a default-state clause that joined no record -- see the docstring.)

    The `state()` spelling (`state() ToggleMotor`) is real -- `KHinge` uses it for every state it has -- and an
    earlier reading that required `state <name>` left those bodies at the class's top level, where their
    `ignores` clauses read as the default state's. The negative lookahead keeps `stateTime = 0.0;` from being
    read as a state called `Time`.
    """
    spans = []
    for m in BLOCK.finditer(text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        spans.append((m.group(2), m.start(), i, text[m.end():i - 1], m.group(1)))
    return spans


def clause_names(clause):
    """The identifiers in an `ignores` list, lowercased: an `FName` is case-insensitive (`trigger` = `Trigger`)."""
    return frozenset(n.strip().lower() for n in re.split(r"[,\s]+", clause) if IDENT.match(n.strip()))


def functions_in(body):
    """The names a state declares itself (`function X(`, `event X(`), lowercased."""
    return frozenset(m.group(1).lower() for m in
                     re.finditer(r"(?m)^[ \t]*(?:(?:simulated|final|native|static|private|protected|public|"
                                 r"iterator|latent)[ \t]+|native[ \t]*\([^)]*\)[ \t]*)*"
                                 r"(?:function|event)[ \t]+(?:[A-Za-z_][A-Za-z0-9_<>\[\]]*[ \t]+)*"
                                 r"([A-Za-z_][A-Za-z0-9_]*)[ \t]*\(", body))


def read_text(path):
    """`(default_state_ignores, [(state, ignores, declared)], [(keyword, has_clause)])` for one class file.

    The third value is the block census `state_spans` now reports: every block's keyword spelling and whether the
    body carries an `ignores` clause, so the reader's own reach is a measured number rather than a claim.
    """
    text = strip_comments(open(path, "r", errors="replace").read())
    spans = state_spans(text)
    flat, last = [], 0
    for _name, start, end, _body, _kw in spans:
        flat.append(text[last:start])
        last = end
    flat.append(text[last:])
    top = set()
    for m in re.finditer(r"\bignores\b([^;]*);", "".join(flat)):
        top |= clause_names(m.group(1))
    states, blocks = [], []
    for name, _s, _e, body, kw in spans:
        got = set()
        for m in re.finditer(r"\bignores\b([^;]*);", body):
            got |= clause_names(m.group(1))
        states.append((name, frozenset(got), functions_in(body)))
        blocks.append((kw, bool(got)))
    return frozenset(top), states, blocks


# -- the records: masks the front table and the state census already hold ------------------------------------

def records():
    """`(package, class, state) -> (probe, ignore)`; `state == ''` for a class's default-state header."""
    out = {}
    with open(os.path.join(ROOT, "inventory", STATE_ARTIFACT), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("kind") != "state" or r.get("probe_mask", "") == "":
                continue
            out[(r["package"].lower(), r["class"].lower(), r["state"].lower())] = (
                int(r["probe_mask"]), int(r["ignore_mask"] or 0))
    with open(os.path.join(ROOT, "inventory", FRONT_ARTIFACT), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("probe_mask", "") == "":
                continue
            out.setdefault((r["package"].lower(), r["class"].lower(), ""),
                           (int(r["probe_mask"]), int(r["ignore_mask"] or 0)))
    return out


def census(recs):
    """The masks as the artifacts carry them: how many records, how many clear a bit, how many values."""
    state = [(k, v) for k, v in recs.items() if k[2]]
    klass = [(k, v) for k, v in recs.items() if not k[2]]
    cleared = [v[1] for _k, v in state if (FULL & ~v[1])]
    return {"records": len(state), "cleared": len(cleared),
            "values": len({v[1] for _k, v in state}),
            "class_rows": len(klass),
            "class_all_ones": sum(1 for _k, v in klass if v[1] == FULL)}


def joined(textdir, recs):
    """One row per (class, state) with a record: its clause's names and the bits it clears, or its declarations.

    Two rows of the *same class* that agree on the state, the names and the mask are counted once -- the text
    ships some classes twice (a package directory and the root), and a duplicated row would read as agreement it
    is not. Two different classes with identical clauses are kept apart: they are separate carriers, and collapsing
    them would understate every count the artifact reports.

    The same walk counts the tree's blocks and their keyword spellings: a block whose keyword is not the lowercase
    `state` is the case that used to escape the reader, so its number belongs in the census beside the clauses.
    """
    by_class = collections.defaultdict(list)
    for (pkg, cls, state) in recs:
        by_class[(cls, state)].append(pkg)
    ignore_rows, probe_rows, seen = [], [], set()
    clauses_n = blocks = blocks_capital = class_scope = 0
    for root, _dirs, files in os.walk(textdir):
        for f in sorted(files):
            if not f.endswith(".uc"):
                continue
            cls = f[:-3].lower()
            top, states, block_list = read_text(os.path.join(root, f))
            clauses_n += (1 if top else 0) + sum(1 for _n, ig, _d in states if ig)
            class_scope += 1 if top else 0
            blocks += len(block_list)
            blocks_capital += sum(1 for kw, _c in block_list if kw != "state")
            for state, names, declared in [("", top, frozenset())] + states:
                key_state = state.lower()
                for pkg in by_class.get((cls, key_state), []):
                    probe, ignore = recs[(pkg, cls, key_state)]
                    cleared = frozenset(i for i in range(64) if (FULL & ~ignore) >> i & 1)
                    sets = frozenset(i for i in range(64) if probe >> i & 1)
                    if names:
                        key = ("ignore", cls, key_state, names, cleared)
                        if key not in seen:
                            seen.add(key)
                            ignore_rows.append({"package": pkg, "class": cls, "state": key_state,
                                                "names": names, "bits": cleared})
                    if declared and key_state:
                        key = ("probe", cls, key_state, declared, sets)
                        if key not in seen:
                            seen.add(key)
                            probe_rows.append({"package": pkg, "class": cls, "state": key_state,
                                               "names": declared, "bits": sets})
    stat = {"clauses": clauses_n, "state_blocks": blocks, "state_blocks_capital": blocks_capital,
            "class_scope": class_scope}
    return ignore_rows, probe_rows, stat


# -- the table ----------------------------------------------------------------------------------------------

def solve(rows):
    """`(assignments, unresolved)` -- strict implication to a fixed point, ambiguity reported not guessed.

    `bits[b]` is the set of names every row that sets `b` names; `names[n]` is the set of bits every row that
    names `n` sets. A pair is assigned only when both sets hold it alone after what is already assigned is
    pruned, so a name two rows disagree about cannot be assigned by majority.
    """
    assigned = {}
    while True:
        bits, names = {}, {}
        used = set(assigned.values())
        for r in rows:
            for b in r["bits"]:
                if b in used:
                    continue
                bits[b] = bits[b] & r["names"] if b in bits else set(r["names"])
            for n in r["names"]:
                if n in assigned:
                    continue
                names[n] = names[n] & set(r["bits"]) if n in names else set(r["bits"])
        pick = None
        for n in sorted(names):
            cand = [b for b in names[n] if n in bits.get(b, ())]
            if len(cand) == 1 and bits.get(cand[0], set()) - set(assigned) == {n}:
                pick = (n, cand[0])
                break
        if pick is None:
            for b in sorted(bits):
                left = sorted(bits[b] - set(assigned))
                if len(left) == 1 and names.get(left[0], set()) - set(assigned.values()) == {b}:
                    pick = (left[0], b)
                    break
        if pick is None:
            unresolved = {}
            for b in sorted(bits):
                if b in assigned.values():
                    continue
                left = sorted(bits[b] - set(assigned))
                if left:
                    unresolved[b] = left
            return assigned, unresolved
        assigned[pick[0]] = pick[1]


def label_rows(rows, assigned, unresolved, side):
    out = []
    for name in sorted(assigned, key=lambda n: assigned[n]):
        b = assigned[name]
        carriers = [r for r in rows if b in r["bits"]]
        support = sum(1 for r in carriers if name in r["names"]) / len(carriers) if carriers else 0.0
        out.append({"side": side, "bit": b, "name": name, "rows": len(carriers),
                    "classes": len({r["class"] for r in carriers}),
                    "packages": len({r["package"] for r in carriers}),
                    "support": "%.4f" % support, "rule": "implication", "competes": ""})
    for b in sorted(unresolved):
        carriers = [r for r in rows if b in r["bits"]]
        out.append({"side": side, "bit": b, "name": "", "rows": len(carriers),
                    "classes": len({r["class"] for r in carriers}),
                    "packages": len({r["package"] for r in carriers}),
                    "support": "", "rule": "group", "competes": " ".join(unresolved[b])})
    out.sort(key=lambda r: (r["rule"] != "implication", r["bit"]))
    return out


def explain(rows, assigned):
    """Rows whose bits are exactly the bits of the names they list, and the bits left over."""
    exact, residue = 0, collections.Counter()
    for r in rows:
        predicted = {assigned[n] for n in r["names"] if n in assigned}
        if predicted == set(r["bits"]):
            exact += 1
        for b in r["bits"] - predicted:
            residue[b] += 1
    return exact, residue


def name_rows(rows, assigned, unresolved):
    """The names that ride a joined row and carry no position, and what the corpus does say about each.

    A name's *candidates* are the positions every row that mentions it clears. Two residues come out of that and
    they are different answers to the same question: `no-common-bit` means its carriers share no cleared position,
    so no row can ever name it, and `held` means every candidate is a position another name already holds -- its
    carriers are a subset of the coarser name's, which is exactly why the strict rule cannot tell them apart.
    """
    grouped = {n for g in unresolved.values() for n in g}
    holders = {b: n for n, b in assigned.items()}
    carriers = collections.defaultdict(list)
    for r in rows:
        for n in r["names"]:
            carriers[n].append(r)
    out = []
    for n in sorted(carriers):
        if n in assigned or n in grouped:
            continue
        rs = carriers[n]
        cand = set(rs[0]["bits"])
        for r in rs[1:]:
            cand &= r["bits"]
        row = {"side": "name", "bit": "", "name": n, "rows": len(rs),
               "classes": len({r["class"] for r in rs}), "packages": len({r["package"] for r in rs}),
               "support": "", "rule": "no-common-bit" if not cand else "held", "competes": ""}
        if cand:
            row["competes"] = " ".join("%d=%s" % (b, holders.get(b, "{group}")) for b in sorted(cand))
        out.append(row)
    return out


def partition(assigned, unresolved):
    """The 64 positions split three ways: named, held by a group, or no clause's carrier reaches them at all."""
    named = len(set(assigned.values()))
    grouped = len(unresolved)
    return {"bits_named": named, "bits_grouped": grouped, "bits_unreached": 64 - named - grouped}


def summary(rows, assigned, unresolved, text_stat, cen):
    ignored = set()
    for r in rows:
        ignored |= r["names"]
    exact, _residue = explain(rows, assigned)
    mapped = set(assigned) | {n for g in unresolved.values() for n in g}
    row = {"side": "summary", "bit": "", "name": "", "rows": len(rows),
           "classes": len({r["class"] for r in rows}), "packages": len({r["package"] for r in rows}),
           "support": "", "rule": "summary", "competes": "",
           "exact": exact, "names": len(ignored), "unmapped": len(ignored - mapped)}
    row.update(partition(assigned, unresolved))
    row.update(text_stat)
    row.update(cen)
    return row


def report(rows_in, side):
    named = [r for r in rows_in if r["side"] == side and r["rule"] == "implication"]
    groups = [r for r in rows_in if r["side"] == side and r["rule"] == "group"]
    print("[%s side] %d bits named, %d groups" % (side, len(named), len(groups)))
    for r in named:
        print("  bit %2d  %-24s  rows %3d  classes %2d  packages %d  support %s"
              % (int(r["bit"]), r["name"], int(r["rows"]), int(r["classes"]), int(r["packages"]),
                 r["support"]))
    for r in groups:
        print("  bit %2d  {%s}  rows %3d -- the corpus cannot separate these"
              % (int(r["bit"]), ", ".join(r["competes"].split()), int(r["rows"])))


def residue_report(rows_in):
    names = [r for r in rows_in if r["side"] == "name"]
    none = [r for r in names if r["rule"] == "no-common-bit"]
    held = [r for r in names if r["rule"] == "held"]
    print("[name side] %d names carry no position: %d share no cleared bit, %d have every candidate held"
          % (len(names), len(none), len(held)))
    for r in top_by_rows(held):
        print("  %-26s rows %3d  classes %2d  held by %s" % (r["name"], int(r["rows"]), int(r["classes"]),
                                                             r["competes"]))
    for r in top_by_rows(none):
        print("  %-26s rows %3d  classes %2d  no bit every carrier clears" % (r["name"], int(r["rows"]),
                                                                             int(r["classes"])))


def top_by_rows(rows):
    """The most-carried rows first: a residue on 23 rows is a different fact from one on a single row."""
    return sorted(rows, key=lambda r: (-int(r["rows"]), r["name"]))


def doc_block(rows_in):
    stat = [r for r in rows_in if r["rule"] == "summary"][0]
    lines = [DOC_MARK[0], "",
             "| measure | value |", "|---|---|",
             "| `State` records the census decoded | %s |" % stat["records"],
             "| records whose `IgnoreMask` clears a bit | %s |" % stat["cleared"],
             "| distinct `IgnoreMask` values | %s |" % stat["values"],
             "| class-level records / with `IgnoreMask` all ones | %s / %s |"
             % (stat["class_rows"], stat["class_all_ones"]),
             "| `state` blocks read / of them spelled `State` | %s / %s |"
             % (stat["state_blocks"], stat["state_blocks_capital"]),
             "| class-scope `ignores` clauses (no `state` block around them) | %s |" % stat["class_scope"],
             "| `ignores` clauses in the class text | %s |" % stat["clauses"],
             "| unique (class, state) rows joined to a record | %s over %s classes in %s packages |"
             % (stat["rows"], stat["classes"], stat["packages"]),
             "| rows whose cleared bits are exactly their named bits | %s |" % stat["exact"],
             "| names the clauses use / that carry a bit / that carry none | %s / %s / %s |"
             % (stat["names"], int(stat["names"]) - int(stat["unmapped"]), stat["unmapped"]),
             "| positions named / held by a group / no clause's carrier reaches | %s / %s / %s |"
             % (stat["bits_named"], stat["bits_grouped"], stat["bits_unreached"]),
             ""]
    for side, title in (("ignore", "`IgnoreMask`: the `ignores` clause"),
                        ("probe", "`ProbeMask`: what the state declares")):
        rows = [r for r in rows_in if r["side"] == side]
        if not rows:
            continue
        lines.append("**%s**" % title)
        lines.append("")
        lines.append("| bit | name | rows | classes | packages | how |")
        lines.append("|---|---|---|---|---|---|")
        for r in rows:
            label = r["name"] or "{%s}" % ", ".join(r["competes"].split())
            lines.append("| %s | `%s` | %s | %s | %s | %s |"
                         % (r["bit"], label, r["rows"], r["classes"], r["packages"],
                            "implication" if r["rule"] == "implication" else "a group, in either order"))
        lines.append("")
    names = [r for r in rows_in if r["side"] == "name"]
    if names:
        lines.append("**The names that carry no position**, and what the corpus says about each")
        lines.append("")
        lines.append("| name | rows | classes | packages | why it has none |")
        lines.append("|---|---|---|---|---|")
        for r in sorted(names, key=lambda r: (r["rule"], -int(r["rows"]), r["name"])):
            why = ("every candidate position is already held: %s" % r["competes"]) if r["rule"] == "held" \
                else "no position every carrier clears"
            lines.append("| `%s` | %s | %s | %s | %s |" % (r["name"], r["rows"], r["classes"], r["packages"], why))
        lines.append("")
    lines.append(DOC_MARK[1])
    return "\n".join(lines)


def write_doc(path, block):
    text = open(path, encoding="utf-8").read()
    if DOC_MARK[0] not in text or DOC_MARK[1] not in text:
        sys.exit("%s has no %s block" % (path, DOC_MARK[0]))
    head, rest = text.split(DOC_MARK[0], 1)
    _old, tail = rest.split(DOC_MARK[1], 1)
    open(path, "w", encoding="utf-8").write(head + block + tail)
    print("wrote %s" % path)


def read_artifact(path=None):
    """The committed artifact as rows -- what `--write-doc`/`--check-doc` render from, so a doc check needs no dump."""
    with open(path or os.path.join(ROOT, "inventory", ARTIFACT), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check_doc(path, block):
    text = open(path, encoding="utf-8").read()
    if DOC_MARK[0] not in text:
        sys.exit("%s has no %s block" % (path, DOC_MARK[0]))
    _head, rest = text.split(DOC_MARK[0], 1)
    have, _tail = rest.split(DOC_MARK[1], 1)
    want = block.split(DOC_MARK[0], 1)[1].split(DOC_MARK[1], 1)[0]
    if have != want:
        sys.exit("%s: the generated block does not match the artifact -- run tools/state-mask-labels.py "
                 "--write-doc" % path)
    print("ok   state-mask-labels: %s matches the artifact" % path)


# -- self test ----------------------------------------------------------------------------------------------

def self_check():
    """Synthetic: a clause that separates, a pair that never separates, case folding, residue, the readers."""
    rows = [{"package": "p", "class": "a", "names": frozenset(["trigger", "timer"]), "bits": frozenset([6, 8])},
            {"package": "p", "class": "b", "names": frozenset(["trigger"]), "bits": frozenset([6])},
            {"package": "q", "class": "c", "names": frozenset(["hitwall", "falling"]), "bits": frozenset([9, 10])}]
    assigned, unresolved = solve(rows)
    assert assigned == {"trigger": 6, "timer": 8}, assigned
    assert unresolved == {9: ["falling", "hitwall"], 10: ["falling", "hitwall"]}, unresolved
    out = label_rows(rows, assigned, unresolved, "ignore")
    assert [r["bit"] for r in out] == [6, 8, 9, 10], out
    exact, residue = explain(rows, assigned)
    assert exact == 2 and residue == {10: 1, 9: 1}, (exact, residue)
    hit = [r for r in out if r["name"] == "trigger"][0]
    assert hit["support"] == "1.0000", hit
    # a bit no name in the clause explains stays residue instead of taking a name
    assigned2, _u2 = solve([rows[0], {"package": "p", "class": "b", "names": frozenset(["trigger"]),
                                      "bits": frozenset([6, 40])}])
    assert assigned2.get("trigger") == 6 and 40 not in assigned2.values(), assigned2
    assert clause_names("Timer, Trigger") == frozenset(["timer", "trigger"])
    assert functions_in("state X {\n\tfunction BeginState()\n\t{\n\t}\n\tevent Tick(float d)\n\t{\n\t}\n}") == \
        frozenset(["beginstate", "tick"])
    # `state() Name` is a state, not a top-level block: the spelling KHinge uses for every state it has
    assert state_spans("state() ToggleMotor\n{\nignores Untrigger;\n}\n")[0][0] == "ToggleMotor"
    # `State Dying` is the same declaration: eleven classes spell the keyword with a capital S, and a reader that
    # required the lowercase spelling left their clauses at the class's top level, where they joined no record
    cap = state_spans("State Dying\n{\n\tignores Trigger, HitWall;\n\tfunction BeginState()\n\t{\n\t}\n}\n")
    assert cap[0][0] == "Dying" and cap[0][4] == "State", cap
    both = state_spans("State Dying\n{\n\tignores Trigger;\n}\nstate Down\n{\n}\n")
    assert [(k, "ignores" in body) for _n, _s, _e, body, k in both] == [("State", True), ("state", False)], both
    # a member called `stateTime` is not a state called `Time`
    assert state_spans("stateTime = 0.0;\nstate Real\n{\n}\n")[0][0] == "Real"
    # the name side: a name whose carriers share no bit, and one whose only candidate is held by a coarser name
    nrows = name_rows(rows + [{"package": "q", "class": "d", "names": frozenset(["takedamage"]),
                              "bits": frozenset([40])},
                             {"package": "q", "class": "e", "names": frozenset(["takedamage"]),
                              "bits": frozenset([42])},
                             {"package": "q", "class": "f", "names": frozenset(["trigger", "fearthisspot"]),
                              "bits": frozenset([6])}], assigned, unresolved)
    got = {r["name"]: (r["rule"], r["competes"]) for r in nrows}
    assert got == {"takedamage": ("no-common-bit", ""), "fearthisspot": ("held", "6=trigger")}, got
    part = partition(assigned, unresolved)
    assert part == {"bits_named": 2, "bits_grouped": 2, "bits_unreached": 60}, part
    assert sum(part.values()) == 64, part
    print("state-mask-labels: 10 assertions ok (implication separates, a co-ignored pair stays a group, case "
          "folds, residue stays unassigned, the two readers read, `state() Name` and `State Name` are states while "
          "`stateTime` is not, and the name side splits a shared bit from a held one)")


def cross(rows_in):
    """Compare each named position with the declaration-side population `inventory/state_mask_population.csv`.

    That artifact asks a different question of the same records -- which classes newly set a bit, and what they
    declare there -- so it is a second witness for a label and not a re-run of this one. Only its `own` space is
    comparable: `chain` includes inherited functions, so its best candidate is a name the class does not declare.
    """
    path = os.path.join(ROOT, "inventory", "state_mask_population.csv")
    if not os.path.exists(path):
        print("no inventory/state_mask_population.csv to compare against")
        return
    best = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("space") != "own" or r.get("kind") != "Function":
                continue
            b = int(r["bit"])
            share = float(r.get("in_new_share") or 0)
            if b not in best or share > best[b][1]:
                best[b] = (r["name"].lower(), share)
    agree = disagree = absent = 0
    for r in sorted((r for r in rows_in if r["side"] == "ignore" and r["rule"] == "implication"),
                    key=lambda r: int(r["bit"])):
        b = int(r["bit"])
        if b not in best:
            absent += 1
            print("  bit %2d  %-22s  no own-space population row" % (b, r["name"]))
        elif best[b][0] == r["name"]:
            agree += 1
            print("  bit %2d  %-22s  population agrees (%s, %.4f of newly-setting)" % (b, r["name"], best[b][0],
                                                                                       best[b][1]))
        else:
            disagree += 1
            print("  bit %2d  %-22s  population's own-space best is %s (%.4f)" % (b, r["name"], best[b][0],
                                                                                  best[b][1]))
    print("[cross] %d of %d named positions have an own-space population row: %d agree, %d differ, %d absent"
          % (agree + disagree, agree + disagree + absent, agree, disagree, absent))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", help="the class text directory ($WORK/scripts-all)")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc")
    ap.add_argument("--check-doc")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--cross", action="store_true", help="compare with the declaration-side population artifact")
    args = ap.parse_args()
    if args.check:
        self_check()
        return 0
    if args.check_doc:
        check_doc(args.check_doc, doc_block(read_artifact()))
        return 0
    if args.cross:
        cross(read_artifact())
        return 0
    if args.report:
        rows = read_artifact()
        for side in ("ignore", "probe"):
            report([r for r in rows if r["side"] == side], side)
        stat = [r for r in rows if r["rule"] == "summary"][0]
        print("\n%s of %s rows explained exactly; %s of %s names carry a bit; %s of %s blocks spell `State`"
              % (stat["exact"], stat["rows"], int(stat["names"]) - int(stat["unmapped"]), stat["names"],
                 stat["state_blocks_capital"], stat["state_blocks"]))
        residue_report(rows)
        cross(rows)
        return 0
    if args.write_doc and not args.lines:
        write_doc(args.write_doc, doc_block(read_artifact()))
        return 0
    if not args.lines or not args.out:
        ap.error("--lines and -o are required to measure")
    if not os.path.isdir(args.lines):
        ap.error("--lines %r is not a directory (the Makefile's $(WORK)/scripts-all)" % args.lines)
    recs = records()
    ignore_rows, probe_rows, text_stat = joined(args.lines, recs)
    if not ignore_rows:
        sys.exit("no clause joined a record: is %s the class text?" % args.lines)
    out = []
    for rows, side in ((ignore_rows, "ignore"), (probe_rows, "probe")):
        if not rows:
            continue
        assigned, unresolved = solve(rows)
        out += label_rows(rows, assigned, unresolved, side)
    assigned, unresolved = solve(ignore_rows)
    out += name_rows(ignore_rows, assigned, unresolved)
    stat = summary(ignore_rows, assigned, unresolved, text_stat, census(recs))
    out = [stat] + sorted(out, key=lambda r: (r["side"], r["rule"] != "implication", r["bit"], r["name"]))
    path = os.path.join(args.out, ARTIFACT)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in out:
            w.writerow({k: r.get(k, "") for k in COLUMNS})
    print("wrote %s (%d rows)" % (path, len(out)))
    report([r for r in out if r["side"] == "ignore"], "ignore")
    report([r for r in out if r["side"] == "probe"], "probe")
    print("\n%s of %s rows explained exactly; %s of %s names carry a bit; %s of %s blocks spell `State`"
          % (stat["exact"], stat["rows"], int(stat["names"]) - int(stat["unmapped"]), stat["names"],
             stat["state_blocks_capital"], stat["state_blocks"]))
    residue_report(out)
    if args.write_doc:
        write_doc(args.write_doc, doc_block(out))
    if args.check_doc:
        check_doc(args.check_doc, doc_block(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
