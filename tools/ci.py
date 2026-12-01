#!/usr/bin/env python3
"""The checks CI can run without the game.

This project's value is that its claims are checkable, and most of the checks need the dump -- which
may never be committed or downloaded by CI (`AGENTS.md`). What is left is still worth a job per commit,
because it is what goes stale silently:

  1. every committed CSV parses, and every row has as many fields as its header;
  2. the function map is sorted, has no duplicate address, and every size is positive;
  3. the published symbol map agrees with the function map and the class tables it was built from;
  4. regenerating the symbol map reproduces the committed one byte for byte;
  5. regenerating `docs/NATIVE.md` and `inventory/xbe_functions_by_module.csv` reproduces them;
  5b. the opcode table is the table `tools/opcode-table.py` defines, and the disassembler splits the
     streams `docs/BYTECODE.md` documents;
  6. when a dump is present (`SG1_DUMP`), every symbol address is inside one of the image's sections.

Checks 1-5 are pure stdlib and run anywhere. Check 6 skips with a printed reason, because a CI runner
has no dump by design.

    python3 tools/ci.py            # or: make ci
"""
import csv
import io
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = []
SKIPS = []


def fail(check, detail):
    FAILURES.append(f"{check}: {detail}")
    print(f"FAIL {check}: {detail}")


def skip(check, reason):
    SKIPS.append(f"{check}: {reason}")
    print(f"SKIP {check}: {reason}")


def ok(check, detail=""):
    print(f"ok   {check}{': ' + detail if detail else ''}")


def repo(*parts):
    return os.path.join(ROOT, *parts)


def tracked_csvs():
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "*.csv"],
                         capture_output=True, text=True, check=True).stdout.split()
    return out


def check_csvs():
    """Every tracked CSV parses and is rectangular."""
    name = "csv-shape"
    bad = 0
    files = tracked_csvs()
    for rel in files:
        path = repo(rel)
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
        except Exception as exc:                        # noqa: BLE001 - report, never raise
            fail(name, f"{rel}: {exc}")
            bad += 1
            continue
        if not rows:
            fail(name, f"{rel}: empty file")
            bad += 1
            continue
        width = len(rows[0])
        if width == 0:
            fail(name, f"{rel}: empty header")
            bad += 1
            continue
        if len(set(rows[0])) != width:
            fail(name, f"{rel}: duplicate column name in header")
            bad += 1
            continue
        for n, row in enumerate(rows[1:], start=2):
            # A trailing CRLF-only line is not a row; csv yields [] for it.
            if row and len(row) != width:
                fail(name, f"{rel}: line {n} has {len(row)} fields, header has {width}")
                bad += 1
                break
    if not bad:
        ok(name, f"{len(files)} files")


def read_functions():
    rows = []
    with open(repo("symbols", "xbox_functions.csv"), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append((int(row["address"], 16), row["name"], int(row["size"])))
    return rows


def read_class_tables():
    out = []
    with open(repo("inventory", "xbe_class_table_names.csv"), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out.append((int(row["table_va"], 16), row["class"]))
    return out


def check_function_map():
    """Sorted, unique, positive sizes."""
    name = "function-map"
    rows = read_functions()
    prev = -1
    for addr, fname, size in rows:
        if addr <= prev:
            fail(name, f"addresses not strictly increasing at {addr:#010x}")
            return
        prev = addr
        if size <= 0:
            fail(name, f"{fname} ({addr:#010x}) has size {size}")
            return
        if not fname:
            fail(name, f"{addr:#010x} has no name")
            return
    ok(name, f"{len(rows)} functions")


def read_symbol_map():
    rows = []
    with open(repo("symbols", "xbox.map"), encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.split()
            rows.append((int(parts[0], 16), parts[1], int(parts[2]), "class table" in line))
    return rows


def check_symbol_map():
    """The published map agrees with the maps it is built from."""
    name = "symbol-map"
    functions = {a: (n, s) for a, n, s in read_functions()}
    tables = dict(read_class_tables())
    rows = read_symbol_map()
    prev = -1
    seen = set()
    for addr, sname, size, is_table in rows:
        if addr <= prev:
            fail(name, f"not sorted at {addr:#010x}")
            return
        prev = addr
        if addr in seen:
            fail(name, f"duplicate address {addr:#010x}")
            return
        seen.add(addr)
        if is_table:
            if tables.get(addr) is None:
                fail(name, f"{addr:#010x} is marked a class table but no table has that address")
                return
            continue
        if addr not in functions:
            fail(name, f"{addr:#010x} {sname} is not in symbols/xbox_functions.csv")
            return
        if functions[addr] != (sname, size):
            fail(name, f"{addr:#010x}: map says {sname}/{size}, csv says {functions[addr][0]}/{functions[addr][1]}")
            return
    missing = set(functions) - seen
    if missing:
        fail(name, f"{len(missing)} functions missing from the map, first {min(missing):#010x}")
        return
    ok(name, f"{len(rows)} symbols ({len(functions)} functions + {len(rows) - len(functions)} class tables)")


def run_generator(name, argv, cwd):
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        fail(name, f"generator failed: {proc.stderr.strip().splitlines()[-1:] or proc.returncode}")
        return False
    return True


def diff_against_committed(check, generated, committed):
    with open(generated, "rb") as fh:
        new = fh.read()
    with open(repo(*committed.split("/")), "rb") as fh:
        old = fh.read()
    if new != old:
        # First differing line, so the message is actionable.
        for n, (a, b) in enumerate(zip(new.splitlines(), old.splitlines()), start=1):
            if a != b:
                fail(check, f"{committed} drifted at line {n}: {a!r} != {b!r}")
                return
        fail(check, f"{committed} drifted (length {len(new)} vs {len(old)})")
        return
    ok(check, committed)


def check_campaign_matrix():
    """The mission matrix is dump-free, so CI can insist it reproduces from the committed CSVs."""
    name = "campaign-matrix"
    with tempfile.TemporaryDirectory() as tmp:
        if not run_generator(name, [sys.executable, repo("tools", "campaign-matrix.py"), "-o", tmp], ROOT):
            return
        diff_against_committed(name, os.path.join(tmp, "campaign_matrix.csv"),
                               "inventory/campaign_matrix.csv")


def check_map_regenerates():
    """make symbols must reproduce the committed map byte for byte."""
    name = "symbol-map-regenerates"
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        if not run_generator(name, [sys.executable, repo("tools", "make-symbols.py"),
                                    "--symbols", repo("symbols", "xbox_functions.csv"),
                                    "--tables", repo("inventory", "xbe_class_table_names.csv"),
                                    "-o", tmp], ROOT):
            return
        diff_against_committed(name, os.path.join(tmp, "xbox.map"), "symbols/xbox.map")


def check_docs_regenerate():
    """The generated docs and per-module table must match a fresh run."""
    name = "docs-counts"
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "docs"))
        os.makedirs(os.path.join(tmp, "symbols"))
        os.makedirs(os.path.join(tmp, "inventory"))
        for f in ("xbox_functions.csv", "xbe_overrides.csv"):
            shutil.copy(repo("symbols", f), os.path.join(tmp, "symbols", f))
        for f in ("xbe_class_table_names.csv", "classes.csv", "native_class_packages.csv"):
            shutil.copy(repo("inventory", f), os.path.join(tmp, "inventory", f))
        if not run_generator(name, [sys.executable, repo("tools", "native-summary.py"),
                                    "--symbols", os.path.join(tmp, "symbols", "xbox_functions.csv"),
                                    "--overrides", os.path.join(tmp, "symbols", "xbe_overrides.csv"),
                                    "-o", os.path.join(tmp, "inventory")], tmp):
            return
        diff_against_committed(name, os.path.join(tmp, "docs", "NATIVE.md"), "docs/NATIVE.md")
        diff_against_committed(name, os.path.join(tmp, "inventory", "xbe_functions_by_module.csv"),
                               "inventory/xbe_functions_by_module.csv")


def check_opcode_table():
    """The opcode table must be internally consistent and the disassembler must split the known streams."""
    name = "opcode-table"
    for argv in ([sys.executable, repo("tools", "opcode-table.py"), "--check"],
                 [sys.executable, repo("tools", "uscript-dis.py"), "--selftest"]):
        r = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT)
        line = (r.stdout or r.stderr).strip().splitlines()
        if r.returncode != 0:
            fail(name, line[-1] if line else "exit %d" % r.returncode)
            return
    ok(name, "256 opcodes, 31 groups, 11 streams split, 4 refusals honoured")


def check_function_no_script_doc():
    """docs/BYTECODE.md's scriptless-population block must match the committed artifact."""
    name = "function-no-script-doc"
    r = subprocess.run([sys.executable, repo("tools", "function-no-script.py"), "--check-doc", "docs/BYTECODE.md"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   function-no-script: ", "") if out else "")


def check_checkpoint_refs_doc():
    """docs/systems/CHECKPOINTS.md's reference census must render from the committed CSVs."""
    name = "checkpoint-refs-doc"
    r = subprocess.run([sys.executable, repo("tools", "checkpoint-refs.py"), "--check-doc",
                        "docs/systems/CHECKPOINTS.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   checkpoint-refs: ", "") if out else "")


def check_native_opcodes_census():
    """The native-call census must agree with the opcode census, opcode by opcode."""
    name = "native-opcodes-census"
    r = subprocess.run([sys.executable, repo("tools", "native-opcodes-census.py")],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fails = [line for line in out if line.startswith("FAIL")]
        fail(name, "%s%s" % (out[0] + "; " if out else "", "; ".join(fails[:3]) or "exit %d" % r.returncode))
    else:
        ok(name, out[-1].replace("ok   native-opcodes-census: ", "") if out else "")


def check_opcode_band_doc():
    """docs/BYTECODE.md's direct-band block must match the committed artifact."""
    name = "opcode-band-doc"
    r = subprocess.run([sys.executable, repo("tools", "opcode-band.py"), "--check-doc", "docs/BYTECODE.md"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   opcode-band: ", "") if out else "")


def check_map_script_doc():
    """docs/MAP_SCRIPTS.md's block must match the committed artifact."""
    name = "map-script-doc"
    r = subprocess.run([sys.executable, repo("tools", "map-script.py"), "--check-doc", "docs/MAP_SCRIPTS.md"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   map-script: ", "") if out else "")


def check_map_census_doc():
    """docs/MAP_EXPORTS.md's reconciliation block must match the committed artifacts."""
    name = "map-census-compare-doc"
    r = subprocess.run([sys.executable, repo("tools", "map-census-compare.py"), "--check-doc",
                        "docs/MAP_EXPORTS.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   map-census-compare: ", "") if out else "")


def check_action_wiring_doc():
    """docs/MAP_ACTION_WIRING.md's block must match the committed artifact."""
    name = "action-wiring-doc"
    r = subprocess.run([sys.executable, repo("tools", "action-wiring.py"), "--check-doc",
                        "docs/MAP_ACTION_WIRING.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   action-wiring: ", "") if out else "")


def check_t3d_values_doc():
    """docs/T3D.md's array/struct census block must match the two committed artifacts."""
    name = "t3d-values-doc"
    r = subprocess.run([sys.executable, repo("tools", "map-to-t3d.py"), "--check-doc"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   ", "") if out else "")


def check_map_name_values_doc():
    """docs/MAP_NAME_VALUES.md's block must match the committed artifact."""
    name = "map-name-values-doc"
    r = subprocess.run([sys.executable, repo("tools", "map-name-values.py"), "--check-doc",
                        "docs/MAP_NAME_VALUES.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   map-name-values: ", "") if out else "")


def check_value_layouts_doc():
    """docs/NATIVE_PROPERTIES.md's value-layout block must match the committed artifact."""
    name = "value-layouts-doc"
    r = subprocess.run([sys.executable, repo("tools", "value-layouts.py"), "--check-doc",
                        "docs/NATIVE_PROPERTIES.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   value-layouts: ", "") if out else "")


def check_tag_encodings_doc():
    """The tag-encoding block above it is gated the same way -- it shipped without this check."""
    name = "tag-encodings-doc"
    r = subprocess.run([sys.executable, repo("tools", "tag-encode.py"), "--check-doc",
                        "docs/NATIVE_PROPERTIES.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   ", "") if out else "")


def check_class_text_comments_doc():
    """docs/PACKAGE_SCRIPT_TEXT.md's commented-out-revision block must match the committed artifact."""
    name = "class-text-comments-doc"
    r = subprocess.run([sys.executable, repo("tools", "class-text-comments.py"), "--check-doc",
                        "docs/PACKAGE_SCRIPT_TEXT.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   class-text-comments: ", "") if out else "")


def check_native_count_closure_doc():
    """docs/PACKAGE_SCRIPT_TEXT.md's per-package closure block must match the committed artifact."""
    name = "native-count-closure-doc"
    r = subprocess.run([sys.executable, repo("tools", "native-count-closure.py"), "--check-doc",
                        "docs/PACKAGE_SCRIPT_TEXT.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   native-count-closure: ", "") if out else "")


def check_lipsinc_index():
    """The committed LIPSinc index must be consistent with itself (target indices, record size, trailer names)."""
    name = "lipsinc-index"
    r = subprocess.run([sys.executable, repo("tools", "lipsinc-index.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    line = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, line[-1] if line else "exit %d" % r.returncode)
    else:
        ok(name, line[-1].replace("ok   lipsinc-index: ", "") if line else "")


def check_function_flags():
    """Every committed flags row must decode to its own name list, and a Net tail must carry the Net bit."""
    name = "function-flags"
    r = subprocess.run([sys.executable, repo("tools", "function-flags.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    line = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, line[-1] if line else "exit %d" % r.returncode)
    else:
        ok(name, line[-1].replace("ok   function-flags: ", "") if line else "")


def check_tool_contract():
    """Every tool that answers `--check` must answer it without the dump, and must not write to the tree.

    This is the check that would have caught `compile-readiness.py --check`, which ignored its flag and rewrote two
    artifacts every time it ran. It discovers the tools from their own source, so a new one joins the contract by
    having the flag rather than by being added to a list here.
    """
    name = "tool-check-contract"
    tools = sorted(p for p in os.listdir(os.path.join(ROOT, "tools"))
                   if p.endswith(".py") and p != "ci.py"        # ci.py is this runner: invoking it would recurse
                   and '"--check"' in open(os.path.join(ROOT, "tools", p), encoding="utf-8", errors="replace").read())
    before = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"], capture_output=True, text=True).stdout
    compliant, needs_dump, wrote, broke = [], [], [], []
    for tool in tools:
        try:
            r = subprocess.run([sys.executable, os.path.join("tools", tool), "--check"], cwd=ROOT,
                               capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            broke.append(tool + " (timeout)")
            continue
        out = (r.stdout or "") + (r.stderr or "")
        if r.returncode == 2 and "required" in out:
            needs_dump.append(tool)
        elif r.returncode != 0:
            broke.append(tool)
        else:
            compliant.append(tool)
    after = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"], capture_output=True, text=True).stdout
    if after != before:
        added = [l for l in after.splitlines() if l not in before.splitlines()]
        wrote = [l.strip() for l in added][:3]
    if broke:
        fail(name, "%d tool(s) fail their own --check: %s" % (len(broke), ", ".join(broke)))
        return
    if wrote:
        fail(name, "--check wrote to the tree: %s" % ", ".join(wrote))
        return
    detail = "%d tools answer --check without the dump and write nothing" % len(compliant)
    if needs_dump:
        detail += "; %d still require dump arguments (%s)" % (len(needs_dump), ", ".join(needs_dump))
    ok(name, detail)


def check_defaults_withheld_doc():
    """docs/CLASS_DEFAULTS.md's withheld block is rendered from inventory/class_defaults_withheld.csv."""
    name = "defaults-withheld-doc"
    r = subprocess.run([sys.executable, repo("tools", "defaults-emit.py"), "--explain-doc", "--check-doc"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   defaults-emit: ", "") if out else "")


def check_defaults_misses():
    """The miss reasons must reconcile with the per-class defaults artifact."""
    name = "defaults-misses"
    r = subprocess.run([sys.executable, repo("tools", "class-defaults.py"), "--check-misses"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   class-defaults: ", "") if out else "")


def check_compile_doc():
    """docs/COMPILE.md's tables are generated; they must match a fresh computation."""
    name = "compile-doc"
    r = subprocess.run([sys.executable, repo("tools", "compile-readiness.py"), "--check-doc", "docs/COMPILE.md"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   compile-readiness: ", "") if out else "")


def check_defaults_write_doc():
    """docs/COMPILE.md's defaults-writer block is rendered from inventory/defaults_write.csv and must not drift."""
    name = "defaults-write-doc"
    r = subprocess.run([sys.executable, repo("tools", "uscript-defaults.py"), "--csv",
                        "inventory/defaults_write.csv", "--check-doc", "docs/COMPILE.md"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("uscript-defaults --check-doc: ", "") if out else "")


def check_matching_doc():
    """docs/MATCHING.md's scoreboard is generated from inventory/matching_baseline.csv."""
    name = "matching-doc"
    r = subprocess.run([sys.executable, repo("tools", "uscript-dis.py"), "--check-doc", "docs/MATCHING.md"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   matching-baseline: ", "") if out else "")


def check_calls_doc():
    """docs/BYTECODE.md's call census block is rendered from inventory/script_call_census.csv."""
    name = "calls-doc"
    r = subprocess.run([sys.executable, repo("tools", "uscript-dis.py"), "--calls-doc", "--check-doc",
                        "docs/BYTECODE.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   calls-census: ", "") if out else "")


def check_switch_doc():
    """docs/BYTECODE.md's switch-widths block is rendered from inventory/switch_operands.csv."""
    name = "switch-doc"
    r = subprocess.run([sys.executable, repo("tools", "uscript-dis.py"), "--switches-doc", "--check-doc",
                        "docs/BYTECODE.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   switch-widths: ", "") if out else "")


def check_switch_join():
    """The two switch censuses join arm by arm, and the page's block is rendered from the join (U20)."""
    name = "switch-join"
    for argv, tail in ((["--check"], "switch-join: "),
                       (["--check-doc", "docs/BYTECODE.md"], "switch-join: ")):
        r = subprocess.run([sys.executable, repo("tools", "switch-join.py")] + argv,
                           capture_output=True, text=True, cwd=ROOT)
        out = (r.stdout or r.stderr).strip().splitlines()
        if r.returncode != 0:
            fail(name, out[-1] if out else "exit %d" % r.returncode)
            return
    ok(name, "the join reproduces and docs/BYTECODE.md matches it")


def check_switch_arms():
    """An arm's body extent: the walk's self-test, its dump-free cross-checks and the page's block (PLAN 3.7)."""
    name = "switch-arms"
    for argv, tail in ((["--check"], "switch-arms: "),
                       (["--check-doc", "docs/BYTECODE.md"], "switch-arms: ")):
        r = subprocess.run([sys.executable, repo("tools", "switch-arms.py")] + argv,
                           capture_output=True, text=True, cwd=ROOT)
        out = (r.stdout or r.stderr).strip().splitlines()
        if r.returncode != 0:
            fail(name, out[-1] if out else "exit %d" % r.returncode)
            return
    ok(name, "the arm census matches the join and jump_branches, and docs/BYTECODE.md matches it")


def check_body_name_doc():
    """docs/NAMING.md's tables are generated from inventory/body_names.csv."""
    name = "body-name-doc"
    r = subprocess.run([sys.executable, repo("tools", "body-name.py"),
                        "--check-doc", "docs/NAMING.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("body-name: ", "") if out else "")


def check_library_doc():
    """docs/LIBRARIES.md's tables are generated; they must match the committed artifact."""
    name = "library-doc"
    r = subprocess.run([sys.executable, repo("tools", "library-bodies.py"),
                        "--check-doc", "docs/LIBRARIES.md"], capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("library-bodies: ", "") if out else "")


def check_module_split():
    """The per-function module split must reconcile with the committed per-module rollup."""
    name = "module-split"
    r = subprocess.run([sys.executable, repo("tools", "module-split.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   module-split: ", "") if out else "")


def check_image_strings():
    """Every topic's artifact must still name the strings that put its functions there."""
    name = "image-strings"
    r = subprocess.run([sys.executable, repo("tools", "image-strings.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    for line in out:
        if line.startswith("ok   image-strings"):
            ok(name, line.replace("ok   image-strings [", "").replace("]: ", ": "))
    if r.returncode != 0:
        bad = [l for l in out if l.startswith("FAIL")] or out[-1:]
        fail(name, bad[-1] if bad else "exit %d" % r.returncode)


def check_savegame_paths():
    """The save/load rows must still say which class and routine each call sits in."""
    name = "savegame-paths"
    r = subprocess.run([sys.executable, repo("tools", "savegame-paths.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   savegame-paths: ", "") if out else "")


def check_gate_operands():
    """The gate's operand census must still parse, and its page block must match the artifact."""
    name = "gate-operands"
    r = subprocess.run([sys.executable, repo("tools", "gate-operands.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
        return
    d = subprocess.run([sys.executable, repo("tools", "gate-operands.py"), "--check-doc",
                        repo("docs", "systems", "CHECKPOINTS.md")],
                       capture_output=True, text=True, cwd=ROOT)
    out = (d.stdout or d.stderr).strip().splitlines()
    if d.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % d.returncode)
    else:
        ok(name, out[-1].replace("gate-operands --check-doc: ", "") if out else "")


def check_savegame_events():
    """The two loader events must still be read out of the shipped scripts, and the page must agree."""
    name = "savegame-events"
    r = subprocess.run([sys.executable, repo("tools", "savegame-events.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
        return
    d = subprocess.run([sys.executable, repo("tools", "savegame-events.py"), "--check-doc",
                        repo("docs", "systems", "CHECKPOINTS.md")],
                       capture_output=True, text=True, cwd=ROOT)
    out = (d.stdout or d.stderr).strip().splitlines()
    if d.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % d.returncode)
    else:
        ok(name, out[-1].replace("ok   savegame-events: ", "") if out else "")


def check_interaction_setup():
    """The interaction rows must still name a class, a field, and who installs them."""
    name = "interaction-setup"
    r = subprocess.run([sys.executable, repo("tools", "interaction-setup.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   interaction-setup: ", "") if out else "")


def check_versions_lock():
    """tools/versions.lock must still parse, pin what it claims, and explain what it does not pin."""
    name = "versions-lock"
    r = subprocess.run([sys.executable, repo("tools", "versions-check.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   versions-lock: ", "") if out else "")


def check_artifact_hashes():
    """Every committed artifact must match the expected hash recorded beside it.

    The check, then that check's own selftest: the manifest covers committed files, and the one way that is easy to
    get wrong is to count whatever happens to be in the directory. The selftest builds a throwaway repository with a
    git-ignored build product in it and asserts the four verdicts, which takes a git binary and no game data.
    """
    name = "artifact-hashes"
    r = subprocess.run([sys.executable, repo("tools", "artifact-hashes.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
    else:
        ok(name, out[-1].replace("ok   artifact-hashes: ", "") if out else "")
    s = subprocess.run([sys.executable, repo("tools", "artifact-hashes.py"), "--selftest"],
                       capture_output=True, text=True, cwd=ROOT)
    lines = (s.stdout or s.stderr).strip().splitlines()
    if s.returncode != 0:
        fail(name + "-selftest", lines[-1] if lines else "exit %d" % s.returncode)
    else:
        ok(name + "-selftest", "%d cases (ignored build product, untracked file, unrecorded artifact, gone artifact)"
           % len(lines))


def check_checkpoint_arms():
    """Every committed breakpoint set: its syntax and sites without the dump, and its bytes where there is one.

    The dump-free half is the tool's own `--check` (a CSV that has lost a set, or a row not at its site). The image
    half rebuilds the CSV from `default.xbe` and compares it byte for byte, which is what catches a pattern that
    stopped being unique -- the failure mode that turns an armed arm into a silent one.
    """
    name = "checkpoint-arms"
    r = subprocess.run([sys.executable, repo("tools", "xemu", "checkpoint-arms.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    out = (r.stdout or r.stderr).strip().splitlines()
    if r.returncode != 0:
        fail(name, out[-1] if out else "exit %d" % r.returncode)
        return
    ok(name, out[-1].replace("ok   checkpoint-arms: ", "") if out else "")
    dump = os.environ.get("SG1_DUMP", os.path.join(os.path.expanduser("~"), "sg1", "dump"))
    xbe = os.path.join(dump, "Stargate_SG-1_-_The_Alliance-2005-12-15", "default.xbe")
    if not os.path.isfile(xbe):
        skip(name + "-image", "no dump at %s (CI never has one: AGENTS.md)" % xbe)
        return
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([sys.executable, repo("tools", "xemu", "checkpoint-arms.py"), "--dump", dump,
                            "-o", tmp], capture_output=True, text=True, cwd=ROOT)
        if r.returncode != 0:
            fail(name + "-image", (r.stdout or r.stderr).strip().splitlines()[-1])
            return
        built = open(os.path.join(tmp, "checkpoint_arms.csv"), "rb").read()
    committed = open(repo("inventory", "checkpoint_arms.csv"), "rb").read()
    if built != committed:
        fail(name + "-image", "the committed CSV is not what the image answers -- run `make checkpoint-arms`")
        return
    ok(name + "-image", "%d arm(s) reproducible from the image"
       % (len(committed.splitlines()) - 1))


def check_addresses_in_image():
    """Every symbol inside a section of the image, when there is an image."""
    name = "addresses-in-image"
    dump = os.environ.get("SG1_DUMP", os.path.join(os.path.expanduser("~"), "sg1", "dump"))
    xbe = os.path.join(dump, "Stargate_SG-1_-_The_Alliance-2005-12-15", "default.xbe")
    if not os.path.isfile(xbe):
        skip(name, f"no dump at {xbe} (CI never has one: AGENTS.md)")
        return
    sys.path.insert(0, repo("tools"))
    from xbe import Xbe                                        # noqa: PLC0415 - only when a dump exists
    image = Xbe(xbe)
    outside = [a for a, _n, _s, _t in read_symbol_map()
               if image.section_for(a) is None]
    if outside:
        fail(name, f"{len(outside)} symbols outside every section, first {outside[0]:#010x}")
        return
    ok(name, f"{len(read_symbol_map())} symbols inside the image's sections")


def main():
    print(f"ci: {ROOT}")
    check_csvs()
    check_function_map()
    check_symbol_map()
    check_map_regenerates()
    check_docs_regenerate()
    check_campaign_matrix()
    check_artifact_hashes()
    check_versions_lock()
    check_image_strings()
    check_module_split()
    check_compile_doc()
    check_defaults_write_doc()
    check_library_doc()
    check_body_name_doc()
    check_matching_doc()
    check_calls_doc()
    check_switch_doc()
    check_switch_join()
    check_switch_arms()
    check_defaults_misses()
    check_defaults_withheld_doc()
    check_tool_contract()
    check_savegame_paths()
    check_gate_operands()
    check_savegame_events()
    check_interaction_setup()
    check_opcode_table()
    check_function_flags()
    check_function_no_script_doc()
    check_checkpoint_refs_doc()
    check_opcode_band_doc()
    check_native_opcodes_census()
    check_map_script_doc()
    check_map_census_doc()
    check_action_wiring_doc()
    check_t3d_values_doc()
    check_map_name_values_doc()
    check_class_text_comments_doc()
    check_tag_encodings_doc()
    check_value_layouts_doc()
    check_native_count_closure_doc()
    check_lipsinc_index()
    check_checkpoint_arms()
    check_addresses_in_image()
    print()
    if SKIPS:
        print(f"skipped {len(SKIPS)}: " + "; ".join(s.split(':')[0] for s in SKIPS))
    if FAILURES:
        print(f"FAILED {len(FAILURES)} check(s)")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
