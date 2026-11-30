#!/usr/bin/env python3
"""What the load's object call asks the file table for, and what that search can answer (U5, PLAN 6.4)

`0x134f64` is the loader's one deciding call: it enters `0x00073660`, and that wrapper is the body whose null
return is the load's FAILED branch. The resolver behind it (`0x00072b70`, `tools/loadgame-resolver.py`) asks
`FUN_0005a020` twice: once for the **package** (its zero answer is `PackageNotFound`) and once for the **file**
(its zero answer is `FileNotFound`). This census reads both bodies, so the acceptance boot's markers have an
account of what they can and cannot report.

* **The wrapper forces three load flags and inherits the rest.** `0x736c8` ORs `0x1088` into the caller's flag
  word -- `LOAD_NoFail` `0x80`, `LOAD_NoRedirects` `0x800`, `LOAD_NoStub` `0x1000` -- and the resolver's
  `PackageNotFound` log is gated on `[flags] & 0x20` being **clear** (`0x72c83`). `LOAD_NoWarn` `0x20` is the
  caller's to set, so the arm can be taken and stay silent: a boot must arm the site, not wait for the line.
* **The file body searches `System\\` and nothing below it.** `0x5a1f2` appends `System`, `0x5a201` its
  separator, and the candidate is the name with `.dll` (`0x5a053`), a `%08X%08X%08X%08X` key
  (`0x5a305`), `-`/`_` variants (`0x5a325`, `0x5a3c8`) and a `*` wildcard (`0x5a249`) folded in, tested
  through the file manager's `+0xc` virtual (`0x5a113`) and a `+0x30` enumeration (`0x5a6ed`) whose match is
  logged as `Case-insensitive search: %s -> %s` (`0x5a905`). Two answers: `1` at `0x5a129`/`0x5a981`, `0` at
  `0x5a8db`.
* **The second pass needs a prefix nothing in the image sets.** `0x5a144` reads the first wide character of
  `0x5fdef0` and makes the outer loop run twice when it is not empty; `0x5a1e3` copies that buffer in front of
  `System`. The buffer is not in any section of the image (it reads empty), so at rest the body makes one pass.

The census at the end is the check on all of that: the eighteen package names answer their own `.u` in
`System\\`, and none of the nine shipped checkpoints does, because a checkpoint lives two directories down in
`System/Profiles/<profile>/`.
"""

import argparse
import csv
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

FILETABLE_VA = 0x0005A020
FILETABLE_SIZE = 2411
WRAPPER_VA = 0x00073660
WRAPPER_SIZE = 197
PREFIX_GLOBAL = 0x5FDEF0

# Every literal the two bodies push, by the address they push. A `push` whose immediate is not in here is not an
# arm; the table is what the page quotes, so a body that moves a literal fails the gate below it.
LITERALS = {
    0x4DB068: ".dll",
    0x4DADC0: "int",
    0x4CFB98: ".",
    0x4D0E90: "System",
    0x4C8B94: "\\",
    0x4CFB8C: "*",
    0x4DACDC: "%08X%08X%08X%08X",
    0x4DB064: "-",
    0x4C7018: "_",
    0x4DB020: "Case-insensitive search: %s -> %s",
}

# (body, site, name, kind, expectation). `literal` is an address in LITERALS, `call` an E8 target, `text` a
# substring of the instruction at the site -- which is how the flag word and the two return values are pinned.
ARMS = [
    ("filetable", 0x5A04E, "name-copy", "call", 0x36C60),
    ("filetable", 0x5A053, "dll-probe", "literal", 0x4DB068),
    ("filetable", 0x5A0A6, "dll-test", "text", "test eax,eax"),
    ("filetable", 0x5A0C2, "type-parse", "literal", 0x4DADC0),
    ("filetable", 0x5A0F1, "dot-split", "literal", 0x4CFB98),
    ("filetable", 0x5A113, "exists-virtual", "text", "[eax+0xc]"),
    ("filetable", 0x5A144, "prefix-test", "text", "0x5fdef0"),
    ("filetable", 0x5A1E3, "prefix-copy", "text", "0x5fdef0"),
    ("filetable", 0x5A1F2, "system-dir", "literal", 0x4D0E90),
    ("filetable", 0x5A201, "system-sep", "literal", 0x4C8B94),
    ("filetable", 0x5A249, "wildcard", "literal", 0x4CFB8C),
    ("filetable", 0x5A305, "file-key", "literal", 0x4DACDC),
    ("filetable", 0x5A325, "key-dash", "literal", 0x4DB064),
    ("filetable", 0x5A3A6, "dot-join", "literal", 0x4CFB98),
    ("filetable", 0x5A3C8, "index-underscore", "literal", 0x4C7018),
    ("filetable", 0x5A527, "second-prefix", "text", "0x5fdef0"),
    ("filetable", 0x5A536, "second-system", "literal", 0x4D0E90),
    ("filetable", 0x5A6ED, "enumerate", "text", "[edx+0x30]"),
    ("filetable", 0x5A905, "match-log", "literal", 0x4DB020),
    ("filetable", 0x5A981, "match-return-1", "text", "mov eax,0x1"),
    ("filetable", 0x5A8DB, "no-match-return-0", "text", "xor eax,eax"),
    ("wrapper", 0x73685, "name-length", "call", 0x36CB0),
    ("wrapper", 0x7368F, "empty-name", "text", "je 0x736eb"),
    ("wrapper", 0x736A5, "name-fallback", "text", "[ebp+0x8]"),
    ("wrapper", 0x736C8, "flags-or", "text", "0x1088"),
    ("wrapper", 0x736D4, "resolver-call", "call", 0x72B70),
    ("wrapper", 0x736DD, "post-call", "call", 0x77300),
    ("wrapper", 0x736E7, "post-test", "text", "test esi,esi"),
    ("wrapper", 0x736EB, "null-return", "text", "xor eax,eax"),
    ("wrapper", 0x7370A, "object-return", "text", "[esi+0x28]"),
]

BODIES = {"filetable": (FILETABLE_VA, FILETABLE_SIZE), "wrapper": (WRAPPER_VA, WRAPPER_SIZE)}
ARTIFACT = "loadgame_filetable_blocks.csv"
FIELDS = ["body", "block", "start", "end", "insns", "terminator", "target", "arm", "calls", "literals"]
SEARCH_ARTIFACT = "loadgame_file_search.csv"
SEARCH_FIELDS = ["kind", "name", "search", "answers"]
GAME_DIR = "Stargate_SG-1_-_The_Alliance-2005-12-15"
GAME_SUBDIR = "System"
BLOCK_BEGIN = "<!-- generated:loadgame-filetable -->"
BLOCK_END = "<!-- /generated:loadgame-filetable -->"


def reader():
    """The dump-side helpers, from the resolver's own tool: one XBE reader, one objdump call, one block walk."""
    spec = importlib.util.spec_from_file_location("loadgame_resolver", os.path.join(HERE, "loadgame-resolver.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LR = reader()


def verify_arms(insns, body):
    """Every arm is the instruction it claims to be, or the table is stale about the body it names."""
    problems = []
    sites = {site: (name, kind, expect) for named, site, name, kind, expect in ARMS if named == body}
    by_va = dict(insns)
    for site, (name, kind, expect) in sites.items():
        text = by_va.get(site)
        if text is None:
            problems.append("%s at 0x%06x: no instruction" % (name, site))
            continue
        if kind == "literal":
            if LR.instruction_immediate(text) != expect:
                problems.append("%s at 0x%06x: expected push 0x%x, found %r" % (name, site, expect, text))
        elif kind == "call":
            if not text.startswith("call") or LR.operand_target(text) != expect:
                problems.append("%s at 0x%06x: expected call 0x%x, found %r" % (name, site, expect, text))
        elif expect not in text:
            problems.append("%s at 0x%06x: expected %r in the operand, found %r" % (name, site, expect, text))
    return problems


def census(xbe_path):
    xbe = LR.load_xbe(xbe_path)
    sections = LR.sections_of(xbe)
    data = open(xbe_path, "rb").read()
    problems = []
    rows = []
    for body, (va, size) in sorted(BODIES.items()):
        insns = LR.objdump(LR.read_va(sections, data, va, size), va)
        problems += verify_arms(insns, body)
        by_site = {site: name for named, site, name, _kind, _expect in ARMS if named == body}
        for block in LR.blocks_of(insns):
            start, end = block[0][0], block[-1][0]
            terminator = block[-1][1].split()[0]
            target = LR.operand_target(block[-1][1]) if terminator.startswith("j") else None
            calls, literals, arms = [], [], []
            for text_va, text in block:
                if text.startswith("call"):
                    called = LR.operand_target(text)
                    calls.append("%s->%s" % ("0x%06x" % text_va, "0x%x" % called if called else text.split(None, 1)[1]))
                immediate = LR.instruction_immediate(text)
                if immediate is not None and immediate in LITERALS:
                    literals.append("%s=%s" % ("0x%06x" % text_va, LITERALS[immediate]))
                if text_va in by_site:
                    arms.append("%s:0x%06x" % (by_site[text_va], text_va))
            rows.append({
                "body": body,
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
    return rows, problems


def search_rows(dump):
    """The search the body makes, tested against the disc: `System\\<name>*`, top level only."""
    sysdir = os.path.join(dump, GAME_DIR, GAME_SUBDIR)
    if not os.path.isdir(sysdir):
        raise SystemExit("no %s under %s" % (GAME_SUBDIR, dump))
    entries = sorted(os.listdir(sysdir))
    rows = []
    packages = sorted(entry for entry in entries if entry.lower().endswith(".u"))
    for entry in packages:
        stem = entry[:-2]
        rows.append({"kind": "package", "name": stem, "search": "%s\\%s*" % (GAME_SUBDIR, stem),
                     "answers": entry})
    with open(os.path.join(REPO, "inventory", "checkpoint_files.csv"), newline="") as handle:
        for record in csv.DictReader(handle):
            stem = record["file"].rsplit(".", 1)[0]
            hits = [entry for entry in entries if entry.lower().startswith(stem.lower())]
            rows.append({"kind": "checkpoint", "name": stem, "search": "%s\\%s*" % (GAME_SUBDIR, stem),
                         "answers": ";".join(hits)})
    return rows


def doc_block(rows, search):
    arm_count = len([arm for row in rows for arm in row["arm"].split(";") if arm])
    lines = [BLOCK_BEGIN,
             "**The file search is `%d` instructions in `%d` blocks with `%d` named arms; the wrapper in front of it "
             "is `%d` instructions with `%d`.**"
             % (sum(int(r["insns"]) for r in rows if r["body"] == "filetable"),
                len([r for r in rows if r["body"] == "filetable"]),
                len([a for r in rows if r["body"] == "filetable" for a in r["arm"].split(";") if a]),
                sum(int(r["insns"]) for r in rows if r["body"] == "wrapper"),
                len([a for r in rows if r["body"] == "wrapper" for a in r["arm"].split(";") if a])),
             "",
             "| arm | body | site | what the instruction is |",
             "|---|---|---:|---|"]
    for body, site, name, kind, expect in sorted(ARMS, key=lambda arm: (arm[0] != "wrapper", arm[1])):
        if kind == "literal":
            what = "pushes `%s`" % LITERALS[expect].replace("|", "\\|")
        elif kind == "call":
            what = "calls `%s`" % LR.callee_name(expect)
        else:
            what = "reads `%s`" % expect.replace("|", "\\|")
        lines.append("| `%s` | %s | `0x%06x` | %s |" % (name, body, site, what))
    packages = [row for row in search if row["kind"] == "package"]
    checkpoints = [row for row in search if row["kind"] == "checkpoint"]
    found_packages = [row for row in packages if row["answers"]]
    found_checkpoints = [row for row in checkpoints if row["answers"]]
    lines.append("")
    lines.append("**The same search against the disc: %d of %d package names answer a file in `%s\\`; %d of %d "
                 "checkpoint names do.**"
                 % (len(found_packages), len(packages), GAME_SUBDIR,
                    len(found_checkpoints), len(checkpoints)))
    lines.append("")
    lines.append("| kind | name | search | what it answers |")
    lines.append("|---|---|---|---|")
    for row in search:
        lines.append("| %s | `%s` | `%s` | %s |"
                     % (row["kind"], row["name"], row["search"], "`%s`" % row["answers"] if row["answers"] else "**nothing**"))
    lines.append(BLOCK_END)
    return "\n".join(lines)


def replace_block(path, block):
    """The page's own markers. `loadgame-resolver.py`'s `replace_block` is hard-wired to *its* markers, so a tool
    that borrowed it rewrote the resolver's table with its own -- this one names its own pair."""
    text = open(path).read()
    if BLOCK_BEGIN not in text or BLOCK_END not in text:
        raise SystemExit("%s has no %s block" % (path, BLOCK_BEGIN))
    head, rest = text.split(BLOCK_BEGIN, 1)
    _old, tail = rest.split(BLOCK_END, 1)
    open(path, "w").write(head + block + tail)


def check_shape(rows, search):
    problems = []
    if not rows:
        problems.append("the block artifact is empty")
    previous = {}
    for row in rows:
        body = row.get("body")
        if body not in BODIES:
            problems.append("%r: no such body" % body)
            continue
        va, size = BODIES[body]
        try:
            start = int(row["start"], 16)
            insns = int(row["insns"])
        except (KeyError, ValueError):
            problems.append("%r: bounds are not numbers" % row.get("block"))
            continue
        if not va <= start < va + size:
            problems.append("%s: outside %s's span" % (row["block"], body))
        if previous.get(body, -1) >= start:
            problems.append("%s: blocks are not in address order" % row["block"])
        if insns < 1:
            problems.append("%s: no instructions" % row["block"])
        previous[body] = start
    seen = {arm.split(":", 1)[0] for row in rows for arm in row["arm"].split(";") if arm}
    missing = [name for _body, _site, name, _kind, _expect in ARMS if name not in seen]
    if missing:
        problems.append("the artifact is missing arm(s): %s" % ", ".join(missing))
    if not search:
        problems.append("the search artifact is empty")
    for row in search:
        if row["kind"] not in ("package", "checkpoint"):
            problems.append("%r: kind is neither package nor checkpoint" % row["kind"])
        expected = "%s\\%s*" % (GAME_SUBDIR, row["name"])
        if row["search"] != expected:
            problems.append("%s: search is %r, not %r" % (row["name"], row["search"], expected))
    if not [row for row in search if row["kind"] == "package"]:
        problems.append("the search artifact has no package row")
    if not [row for row in search if row["kind"] == "checkpoint"]:
        problems.append("the search artifact has no checkpoint row")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe to read")
    ap.add_argument("--dump", help="the dump root, for the disc census")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--write-doc", metavar="PAGE", help="replace the generated block in this page")
    ap.add_argument("--check-doc", metavar="PAGE", help="fail if this page's block is stale")
    ap.add_argument("--check", action="store_true", help="validate both artifacts; no dump, no writes")
    args = ap.parse_args()

    rows_path = os.path.join(args.out, ARTIFACT)
    search_path = os.path.join(args.out, SEARCH_ARTIFACT)

    if args.check:
        rows = LR.read_rows(rows_path)
        search = LR.read_rows(search_path)
        problems = check_shape(rows, search)
        for problem in problems:
            print("FAIL loadgame-filetable: %s" % problem)
        if problems:
            return 1
        print("ok loadgame-filetable: %d block(s), %d arm(s), %d search row(s)"
              % (len(rows), len({arm.split(":")[0] for row in rows for arm in row["arm"].split(";") if arm}),
                 len(search)))
        return 0

    rows = LR.read_rows(rows_path) if os.path.exists(rows_path) else []
    search = LR.read_rows(search_path) if os.path.exists(search_path) else []

    if args.check_doc:
        page = open(args.check_doc).read()
        if doc_block(rows, search) not in page:
            print("FAIL loadgame-filetable: %s's generated block is stale" % args.check_doc)
            return 1
        print("ok loadgame-filetable: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
        return 0

    if args.write_doc and not args.xbe:
        replace_block(args.write_doc, doc_block(rows, search))
        print("wrote the generated block in %s from %d committed row(s)" % (args.write_doc, len(rows)))
        return 0

    if not args.xbe:
        raise SystemExit("--xbe is required to measure (or --check for the committed artifact)")
    rows, problems = census(args.xbe)
    for problem in problems:
        print("FAIL loadgame-filetable: %s" % problem)
    if problems:
        return 1
    if args.dump:
        search = search_rows(args.dump)
    LR.write_rows(rows, args.out, ARTIFACT, FIELDS)
    print("wrote %s (%d row(s))" % (rows_path, len(rows)))
    if search:
        LR.write_rows(search, args.out, SEARCH_ARTIFACT, SEARCH_FIELDS)
        print("wrote %s (%d row(s))" % (search_path, len(search)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows, search))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
