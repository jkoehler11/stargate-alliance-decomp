#!/usr/bin/env python3
"""The checkpoint loader's name resolver: four separators, one extension, and the arms behind them (U5, PLAN 6.4)

The loader's one deciding call is an **object load** (`0x134f64` enters `FUN_00073660`, the `LoadObject`
wrapper), and that wrapper's read enters `Core_UnObj` `0x00072b70` -- the body `docs/systems/CHECKPOINTS.md`
names as the next instrument (*The load's read path*). Its own literals say what kind of body it is:
`PackageResolveFailed`, `PackageNotFound`, `FileNotFound`, `FilenameToPackage`,
`New File, Existing Package (%s, %s)`, `Sandbox`, `PackageVersion`, and the four separators `\\`, `/`, `:`, `.`.

This census walks that body as basic blocks and records, per block, every call, every `push imm32` that names a
printable string, and the arm each of a fixed table of sites belongs to. Each arm in the table is **verified**
against the instruction at its site -- the literal it pushes, the callee it names, or the operand it reads -- so a
body that moves fails loudly instead of leaving a stale arm in the page.

What the arms add up to:

* **The name is shaped, not opened.** The argument is copied into a 256-wchar buffer (`FUN_00036c60`), path
  segments are skipped (`_wcsstr` for `\\`, `/`, `:` then advance the pointer past the separator), and the first
  `.` truncates the rest. So the loader's `\\Profiles\\<profile>\\c_m02b_secondsymbol.sgs` becomes the bare
  package name `c_m02b_secondsymbol` before anything looks for a package -- the root-relative name is not a
  question the object system can fail on, because the root never reaches it.
* **The package is looked up, then allocated.** A scan of the loaded-package array (`0x006c2188`, count
  `0x006c218c`) compares each entry's `+0x28` against the name; a miss runs `Core_UnObj`'s
  `StaticAllocateObject` (`0x0006c8a0`, whose own literals are `Unregistered class for %s`, `Empty class for
  object %s`, `Abstract`, `NotPackaged`, `NotWithin`, `CONFLICT: %s - %s`, `Replacing %s`, `NoReplace`).
* **The refusals are four logs, and one tail is a diagnostic.** `PackageResolveFailed` fires when there is no
  outer to resolve against, `PackageNotFound` when the shaped name names no package, `FileNotFound` when the
  caller's file-name argument does not match, and `Sandbox` when the object's `+0x9c` virtual answers zero.
  The tail compares four words of the objects it built against a caller-supplied 16-byte value and logs
  `PackageVersion` when they differ -- a diagnostic, because both outcomes fall to the one epilogue.

The nine shipped checkpoints go through the same rule: a file name and the loader's composed `\\Profiles\\<profile>\\`
form derive the **same** package name, which is the contract a rebuilt checkpoint has to keep.

    python3 tools/loadgame-resolver.py --xbe $DUMP/default.xbe -o inventory
    python3 tools/loadgame-resolver.py --names -o inventory
    python3 tools/loadgame-resolver.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-resolver.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-resolver.py --check           # both artifacts, no dump, no writes

Addresses, block shapes and the engine's own log text only: no game data, no decompiled output.
"""

import argparse
import csv
import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# The body and its size, from `symbols/xbox_functions.csv` (`Core_UnObj`, 1,529 bytes). The census re-reads the
# size from that map when it is present, so a body that moves is a mismatch rather than a silent re-read.
BODY_VA = 0x00072B70
BODY_SIZE = 1529

# The arms, by the address of the instruction that carries them. `kind` is what the site must be:
#   literal  -- a `push imm32` of this string address (the engine's own log text, or a separator)
#   call     -- a direct call of this target
#   read     -- an instruction whose text contains this operand
# The four separators also carry the arm that consumes `_wcsstr`'s answer: a skip for the three separators that
# advance the pointer, a truncation for the dot.
# The literal text each `literal` arm pushes, by address, so the renderer needs no image: the census compares the
# image's own text against this table when it measures, and `--check-doc` renders from it with no dump present.
LITERALS = {
    0x4E05D8: "PackageResolveFailed",
    0x4E05B8: "PackageNotFound",
    0x4E059C: "FileNotFound",
    0x4E0578: "FilenameToPackage",
    0x4E0530: "New File, Existing Package (%s, %s)",
    0x4E051C: "Sandbox",
    0x4E04FC: "PackageVersion",
    0x4C8B94: "\\",
    0x4D141C: "/",
    0x4DAC8C: ":",
    0x4CFB98: ".",
    0x4D9BF8: "None",
}

ARMS = [
    (0x72B8E, "load-counter", "read", "ds:0x6c20f8"),
    (0x72BD9, "package-scan", "read", "[eax+0x28],edi"),
    (0x72C3E, "resolve-failed", "literal", 0x4E05D8),
    # The refusal is a log only when the caller left `LOAD_NoWarn` 0x20 clear: `tools/loadgame-filetable.py` reads
    # the wrapper that ORs 0x1088 in and inherits this bit, so the arm can be taken silently.
    (0x72C83, "nowarn-gate", "read", "[ebp+0x10],0x20"),
    (0x72CEC, "package-not-found", "literal", 0x4E05B8),
    (0x72D39, "file-not-found", "literal", 0x4E059C),
    (0x72C19, "outer-name-copy", "call", 0x36D10),
    (0x72D5F, "name-copy", "call", 0x36C60),
    (0x72D70, "sep-backslash", "literal", 0x4C8B94),
    (0x72D76, "sep-backslash-scan", "call", 0x36CC0),
    (0x72D9F, "sep-backslash-skip", "read", "esi,[esi+eax*2]"),
    (0x72DA4, "sep-slash", "literal", 0x4D141C),
    (0x72DAA, "sep-slash-scan", "call", 0x36CC0),
    (0x72DC4, "sep-slash-skip", "read", "[eax+0x2]"),
    (0x72DC9, "sep-colon", "literal", 0x4DAC8C),
    (0x72DCF, "sep-colon-scan", "call", 0x36CC0),
    (0x72DE9, "sep-colon-skip", "read", "[eax+0x2]"),
    (0x72DEE, "ext-dot", "literal", 0x4CFB98),
    (0x72DF4, "ext-dot-scan", "call", 0x36CC0),
    (0x72E0E, "ext-dot-cut", "read", "WORD PTR [eax],0x0"),
    (0x72E16, "filename-to-package", "call", 0x6DB70),
    (0x72E31, "filename-log", "literal", 0x4E0578),
    (0x72F06, "none-name", "literal", 0x4D9BF8),
    (0x72F9E, "new-file-log", "literal", 0x4E0530),
    (0x72FB4, "collect", "call", 0x6C750),
    (0x72FE0, "sandbox-log", "literal", 0x4E051C),
    (0x7305D, "allocate-with-package", "call", 0x6C8A0),
    (0x73077, "post-load-with-package", "call", 0x533B0),
    (0x730BD, "allocate-without-package", "call", 0x6C8A0),
    (0x730D7, "post-load-without-package", "call", 0x52870),
    (0x7312C, "package-version-log", "literal", 0x4E04FC),
]

# The separators, in the order the body tests them, with the literal's address and what consuming the match does.
# The rule this table encodes is what `--names` applies; the arm sites above are its proof in the code.
SEPARATORS = [("\\", 0x4C8B94, "skip"), ("/", 0x4D141C, "skip"), (":", 0x4DAC8C, "skip"), (".", 0x4CFB98, "cut")]

# The copy bound: `push 0x100` before the copy call, i.e. 256 wide characters.
COPY_BOUND = 0x100

ARTIFACT = "loadgame_resolver_blocks.csv"
FIELDS = ["block", "start", "end", "insns", "terminator", "target", "arm", "calls", "literals"]
NAMES_ARTIFACT = "checkpoint_names.csv"
NAMES_FIELDS = ["file", "mission", "typed", "typed_derived", "composed", "composed_derived", "same"]
PROFILE = "DefaultProfile"


def load_xbe(path):
    """The image's sections, through the same reader every other dump-side tool uses."""
    spec = importlib.util.spec_from_file_location("xbe", os.path.join(HERE, "xbe.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Xbe(path)


def sections_of(xbe):
    return [(sec.va, sec.foff, sec.fsize) for sec in xbe.sections]


def read_va(sections, data, va, count):
    for sva, foff, fsize in sections:
        if sva <= va < sva + fsize:
            off = foff + (va - sva)
            return data[off:off + max(0, min(count, sva + fsize - va))]
    return b""


def body_size():
    """The body's size from the committed symbol map, or the module constant when the map is not there."""
    try:
        with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
            for row in csv.reader(handle):
                if row and row[0].strip().lower() == "0x%08x" % BODY_VA:
                    return int(row[2])
    except (OSError, ValueError):
        pass
    return BODY_SIZE


def as_wide(raw):
    out = []
    for i in range(0, len(raw) - 1, 2):
        code = raw[i] | (raw[i + 1] << 8)
        if code == 0:
            break
        if code < 0x20 or code > 0x7E:
            return None
        out.append(chr(code))
    return "".join(out)


def as_ascii(raw):
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    if len(raw) < 4:
        return None
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        return None
    return text if all(0x20 <= ord(c) <= 0x7E for c in text) else None


def literal_at(sections, data, va):
    raw = read_va(sections, data, va, 240)
    return as_wide(raw) or as_ascii(raw)


def objdump(blob, base):
    """Binutils answers `'-': No such file` for stdin, so the window goes to a real file."""
    with tempfile.NamedTemporaryFile(prefix="sg1-resolver-", suffix=".bin", delete=False) as handle:
        handle.write(blob)
        path = handle.name
    try:
        out = subprocess.run(["objdump", "-D", "-b", "binary", "-mi386", "-Mintel",
                              "--adjust-vma=0x%x" % base, path],
                             capture_output=True, text=True, check=True).stdout
    finally:
        os.unlink(path)
    rows = []
    for line in out.splitlines():
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        try:
            va = int(cols[0].strip().rstrip(":"), 16)
        except ValueError:
            continue
        rows.append((va, " ".join(cols[2].split())))
    return rows


def operand_target(text):
    if "PTR" in text:
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1].split(",")[0].rstrip(","), 16)
    except ValueError:
        return None


def instruction_immediate(text):
    if not text.startswith("push") or "PTR" in text:
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1], 16)
    except ValueError:
        return None


def blocks_of(insns):
    """Basic blocks: the body's first instruction, every branch target that is an instruction, and every
    instruction after a branch or a return."""
    starts = set(va for va, _text in insns)
    leaders = {insns[0][0]}
    for i, (va, text) in enumerate(insns):
        op = text.split()[0]
        if op.startswith("j") or op == "ret":
            if i + 1 < len(insns):
                leaders.add(insns[i + 1][0])
        if op.startswith("j"):
            target = operand_target(text)
            if target is not None and target in starts:
                leaders.add(target)
    ordered = sorted(leaders)
    blocks = []
    for index, start in enumerate(ordered):
        stop = ordered[index + 1] if index + 1 < len(ordered) else insns[-1][0] + 1
        members = [(va, text) for va, text in insns if start <= va < stop]
        if members:
            blocks.append(members)
    return blocks


LITERAL_SITES = {}


def verify_arms(insns):
    """Every arm must be the instruction it claims to be, or the table is stale about this body."""
    by_va = dict(insns)
    problems = []
    for site, name, kind, expect in ARMS:
        text = by_va.get(site)
        if text is None:
            problems.append("%s at 0x%06x: no instruction" % (name, site))
            continue
        if kind == "literal":
            if instruction_immediate(text) != expect:
                problems.append("%s at 0x%06x: expected push 0x%x, found %r" % (name, site, expect, text))
            elif site in LITERAL_SITES:
                found = LITERAL_SITES[site]
                if found != LITERALS[expect]:
                    problems.append("%s at 0x%06x: the literal reads %r, not %r"
                                    % (name, site, found, LITERALS[expect]))
        elif kind == "call":
            if not text.startswith("call") or operand_target(text) != expect:
                problems.append("%s at 0x%06x: expected call 0x%x, found %r" % (name, site, expect, text))
        else:
            if expect not in text:
                problems.append("%s at 0x%06x: expected %r in the operand, found %r" % (name, site, expect, text))
    return problems


def census(xbe_path):
    xbe = load_xbe(xbe_path)
    sections = sections_of(xbe)
    data = open(xbe_path, "rb").read()
    size = body_size()
    insns = objdump(read_va(sections, data, BODY_VA, size), BODY_VA)
    LITERAL_SITES.clear()
    for site, _name, kind, expect in ARMS:
        if kind == "literal":
            LITERAL_SITES[site] = literal_at(sections, data, expect)
    problems = verify_arms(insns)
    if problems:
        for problem in problems:
            print("FAIL loadgame-resolver: %s" % problem)
        raise SystemExit("the arm table does not match the body")
    by_site = {site: name for site, name, _kind, _expect in ARMS}
    rows = []
    for block in blocks_of(insns):
        start, end = block[0][0], block[-1][0]
        terminator = block[-1][1].split()[0]
        target = operand_target(block[-1][1]) if terminator.startswith("j") else None
        calls, literals, arms = [], [], []
        for i, (va, text) in enumerate(block):
            if text.startswith("call"):
                called = operand_target(text)
                calls.append("%s->%s" % ("0x%06x" % va, "0x%x" % called if called else text.split(None, 1)[1]))
            immediate = instruction_immediate(text)
            if immediate is not None and immediate > 0x10000:
                literal = literal_at(sections, data, immediate)
                if literal is None:
                    continue
                literals.append("%s=%s" % ("0x%06x" % va, literal))
            if va in by_site:
                arms.append("%s:0x%06x" % (by_site[va], va))
        rows.append({
            "block": "0x%06x" % start,
            "start": "0x%06x" % start,
            "end": "0x%06x" % end,
            "insns": len(block),
            "terminator": terminator,
            "target": "0x%06x" % target if target is not None else "",
            "arm": ";".join(arms),
            "calls": ";".join(calls),
            "literals": ";".join(literals),
        })
    return rows, insns


def split_name(name):
    """The rule the four separator arms implement: skip path segments, then cut at the first dot.

    `_wcsstr` for `\\`, `/` and `:` advances the pointer past the separator and re-tests from the top; the dot's
    `_wcsstr` truncates the string in place. The copy is bounded at 256 wide characters, so only the first 256
    are shaped -- a name longer than that is a name this body truncates.
    """
    name = name[:COPY_BOUND]
    while True:
        for sep in ("\\", "/", ":"):
            at = name.find(sep)
            if at >= 0:
                name = name[at + 1:]
                break
        else:
            break
    at = name.find(".")
    if at >= 0:
        name = name[:at]
    return name


def name_rows():
    """The nine shipped checkpoints through the rule, in both forms a load can carry."""
    path = os.path.join(REPO, "inventory", "checkpoint_files.csv")
    rows = []
    with open(path, newline="") as handle:
        for record in csv.DictReader(handle):
            typed = record["file"]
            composed = "\\Profiles\\%s\\%s" % (PROFILE, typed)
            typed_derived = split_name(typed)
            composed_derived = split_name(composed)
            rows.append({
                "file": typed,
                "mission": record.get("mission", ""),
                "typed": typed,
                "typed_derived": typed_derived,
                "composed": composed,
                "composed_derived": composed_derived,
                "same": "yes" if typed_derived == composed_derived else "no",
            })
    return rows


def write_rows(rows, outdir, artifact, fields):
    path = os.path.join(outdir, artifact)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def callee_name(va):
    try:
        with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
            for row in csv.reader(handle):
                if row and row[0].strip().lower() == "0x%08x" % va:
                    return row[1]
    except OSError:
        pass
    return "0x%06x" % va


def doc_block(rows, names):
    arms = 0
    calls = 0
    literals = 0
    for row in rows:
        arms += len([a for a in row["arm"].split(";") if a])
        calls += len([c for c in row["calls"].split(";") if c])
        literals += len([l for l in row["literals"].split(";") if l])
    lines = ["<!-- generated:loadgame-resolver -->",
             "**The resolver is %d instructions in %d basic blocks, %d calls and %d literals: %d named arms, four "
             "refusals which are logs and one allocator.**"
             % (sum(int(r["insns"]) for r in rows), len(rows), calls, literals, arms), "",
             "| arm | site | what the instruction is |",
             "|---|---:|---|"]
    by_site = {}
    for row in rows:
        for entry in row["arm"].split(";"):
            if entry:
                name, site = entry.split(":", 1)
                by_site[site] = (name, row["block"])
    evidence = {site: (kind, expect) for site, _name, kind, expect in ARMS}
    for site in sorted(by_site, key=lambda s: int(s, 16)):
        name, block = by_site[site]
        kind, expect = evidence[int(site, 16)]
        if kind == "literal":
            what = "pushes `%s`" % LITERALS[expect].replace("|", "\\|")
        elif kind == "call":
            what = "calls `%s`" % callee_name(expect)
        else:
            what = "reads `%s`" % expect
        lines.append("| `%s` | `%s` | %s |" % (name, site, what))
    lines.append("")
    lines.append("The separators, in the order the body tests them, and what consuming the match does:")
    lines.append("")
    lines.append("| separator | site | action |")
    lines.append("|---|---:|---|")
    for sep, address, action in SEPARATORS:
        site = {0x4C8B94: "0x72d70", 0x4D141C: "0x72da4", 0x4DAC8C: "0x72dc9", 0x4CFB98: "0x72dee"}[address]
        lines.append("| `%s` | `%s` | %s |" % (sep, site, "advance past it" if action == "skip" else "truncate here"))
    lines.append("")
    lines.append("**The nine shipped checkpoints through the same rule: %d of %d derive the same package name in "
                 "both forms.**" % (len([r for r in names if r["same"] == "yes"]), len(names)))
    lines.append("")
    lines.append("| file | mission | the loader's composed name | package name asked for |")
    lines.append("|---|---|---|---|")
    for row in names:
        lines.append("| `%s` | `%s` | `%s` | `%s` |"
                     % (row["file"], row["mission"], row["composed"], row["composed_derived"]))
    lines.append("<!-- /generated:loadgame-resolver -->")
    return "\n".join(lines)


def replace_block(path, block):
    begin, end = "<!-- generated:loadgame-resolver -->", "<!-- /generated:loadgame-resolver -->"
    text = open(path).read()
    if begin not in text or end not in text:
        raise SystemExit("%s has no %s block" % (path, begin))
    head, rest = text.split(begin, 1)
    _old, tail = rest.split(end, 1)
    open(path, "w").write(head + block + tail)


def check_shape(rows, names):
    problems = []
    if not rows:
        problems.append("the block artifact is empty")
    previous = -1
    for row in rows:
        try:
            start, end = int(row["start"], 16), int(row["end"], 16)
            insns = int(row["insns"])
        except (KeyError, ValueError):
            problems.append("%r: block bounds or count is not a number" % row.get("block"))
            continue
        if not BODY_VA <= start <= end < BODY_VA + BODY_SIZE:
            problems.append("%s: outside the resolver's span" % row["block"])
        if start <= previous:
            problems.append("%s: blocks are not in address order" % row["block"])
        if insns < 1:
            problems.append("%s: no instructions" % row["block"])
        previous = start
    seen = set()
    for row in rows:
        for entry in row["arm"].split(";"):
            if entry:
                seen.add(entry.split(":", 1)[0])
    missing = [name for _site, name, _kind, _expect in ARMS if name not in seen]
    if missing:
        problems.append("the artifact is missing arm(s): %s" % ", ".join(missing))
    if not names:
        problems.append("the name artifact is empty")
    for row in names:
        recomputed = split_name(row["composed"])
        if row["composed_derived"] != recomputed:
            problems.append("%s: the composed name derives %r, not %r"
                            % (row["file"], recomputed, row["composed_derived"]))
        if row["same"] not in ("yes", "no"):
            problems.append("%s: `same` is neither yes nor no" % row["file"])
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe to read")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--names", action="store_true", help="write the nine checkpoints' derived package names")
    ap.add_argument("--write-doc", metavar="PAGE", help="replace the generated block in this page")
    ap.add_argument("--check-doc", metavar="PAGE", help="fail if this page's block is stale")
    ap.add_argument("--check", action="store_true", help="validate both artifacts; no dump, no writes")
    ap.add_argument("--report", action="store_true", help="print the block census")
    args = ap.parse_args()

    if args.check:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        names = read_rows(os.path.join(args.out, NAMES_ARTIFACT))
        problems = check_shape(rows, names)
        for problem in problems:
            print("FAIL loadgame-resolver: %s" % problem)
        if problems:
            return 1
        print("ok loadgame-resolver: %d block(s), %d arm(s), %d name(s)"
              % (len(rows), len({e.split(":")[0] for r in rows for e in r["arm"].split(";") if e}), len(names)))
        return 0

    names = name_rows()
    if args.check_doc:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        page = open(args.check_doc).read()
        if doc_block(rows, names) not in page:
            print("FAIL loadgame-resolver: %s's generated block is stale" % args.check_doc)
            return 1
        print("ok loadgame-resolver: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
        return 0

    if args.write_doc and not args.xbe:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        replace_block(args.write_doc, doc_block(rows, names))
        print("wrote the generated block in %s from %d committed row(s)" % (args.write_doc, len(rows)))
        return 0

    if args.names:
        path = write_rows(names, args.out, NAMES_ARTIFACT, NAMES_FIELDS)
        print("wrote %s (%d row(s))" % (path, len(names)))
        return 0

    if not args.xbe:
        raise SystemExit("--xbe is required to measure (or --check for the committed artifact)")

    rows, insns = census(args.xbe)
    print("%d instruction(s) in %d block(s)" % (len(insns), len(rows)))
    if args.report:
        for row in rows:
            print("%-10s %3s %-8s %-10s %-24s %s"
                  % (row["block"], row["insns"], row["terminator"], row["target"],
                     row["arm"] or "-", row["literals"] or row["calls"]))
    if args.out:
        path = write_rows(rows, args.out, ARTIFACT, FIELDS)
        print("wrote %s (%d row(s))" % (path, len(rows)))
        path = write_rows(names, args.out, NAMES_ARTIFACT, NAMES_FIELDS)
        print("wrote %s (%d row(s))" % (path, len(names)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows, names))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())