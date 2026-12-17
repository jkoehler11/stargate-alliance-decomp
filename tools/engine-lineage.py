#!/usr/bin/env python3
"""Which Epic engine this build forked, read from the build itself (docs/ENGINE_LINEAGE.md).

`docs/PATH.md` says Goal B only becomes tractable by reconstructing "from a matching UE2.5 source lineage",
and `docs/FORK.md` says the stock half of the fork diff needs stock sources this project does not hold. Both
need to know *which* stock engine first. This tool answers from the image and the shipped `System/` folder,
without Ghidra and without a boot:

1. **the version stamp** -- the startup log line `Version: %i (%i.%i)` is called with three `push`
   immediates (the engine version, the package version and the licensee version), so the build states its
   own version at a code site rather than in a config file;
2. **the package versions** the 18 shipped `.u` files carry, as the cross-check on (1);
3. **UT2004 markers** -- UT2004's own file names and API strings, and a packed UTF-16 run in `.data` that
   lists the Windows UT2004 distribution's module names (`ImpersonatorLib_rd`, `D3D9Drv`, ...), which
   dates the code drop against the builds UnrealWiki records for those features;
4. **`D:\\uc.xbe`** -- the one code site that pushes it, the function around that site and the literals the
   same function pushes either side, because `docs/FORK.md` read the string as Perception's script compiler;
5. **Epic's setup files** in `System/` and the `[Setup]` fields of the code-drop one;
6. with `--runtime`, the export count and linker version of the UE2 Runtime 2226 `Core.dll`/`Engine.dll`
   (public binaries, not game data), the naming channel `docs/ENGINE_LINEAGE.md` proposes.

    python3 tools/engine-lineage.py --dump "$SG1_DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15" \
        [--runtime <ue2rt>/System] -o inventory/engine_lineage.csv --write-doc
    python3 tools/engine-lineage.py --check-doc     # committed artifact against the page; no dump
    python3 tools/engine-lineage.py --check         # synthetic self-test; no dump, writes nothing

Reads only: the dump is opened read-only and nothing is written outside the paths passed.
"""
import argparse
import csv
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from docblock import emit  # noqa: E402

OUT = os.path.join(ROOT, "inventory", "engine_lineage.csv")
DOC = os.path.join(ROOT, "docs", "ENGINE_LINEAGE.md")
FUNCTIONS = os.path.join(ROOT, "symbols", "xbox_functions.csv")
ATTRIBUTION = os.path.join(ROOT, "inventory", "function_module_attribution.csv")
DOC_START = "<!-- generated:engine-lineage -->"
DOC_END = "<!-- /generated:engine-lineage -->"
HEADER = ["probe", "value", "detail"]

VERSION_FORMAT = "Version: %i (%i.%i)"
PACKAGE_MAGIC = 0x9E2A83C1
# UT2004's own names: config and log files, the 2003/2004 content switch, the team-symbol set, the master server.
UT2004_MARKERS = ["UT2004.ini", "ut2004.log", "UT2K4MOD.ini", "Is2004Content", "Is2003Content",
                  "TeamSymbols_UT2004", "MasterServerUplink"]
# The packed module run is found by its rarest member; every token is then looked up inside the run only.
MODULE_RUN_ANCHOR = "ImpersonatorLib_rd"
MODULE_TOKENS = ["ImpersonatorLib_rd", "D3D9Drv", "PixoDrv", "UTV2004", "MSVCR71", "Onslaught", "XGame",
                 "XInterface", "GUIDesigner", "MasterServer"]
# Absent strings are findings too: SpeedTree is the feature UnrealWiki dates to the 3369 licensee builds.
ABSENT_PROBES = ["SpeedTree"]
UC_XBE = b"D:\\uc.xbe\x00"
CALL_WINDOW = 16  # bytes after the push searched for the call that takes it (the site has one rep movs between)
SETUP_FILE = re.compile(r"^setup.*(warfare|unrealengine2).*\.int$", re.IGNORECASE)
CODEDROP = "setupwarfarecodedrop.int"
CODEDROP_FIELDS = ["LocalProduct", "Developer"]
RUNTIME_DLLS = ["Core.dll", "Engine.dll"]


# -- image reads ----------------------------------------------------------------------------------------------

def find_all(data, needle):
    out, i = [], data.find(needle)
    while i >= 0:
        out.append(i)
        i = data.find(needle, i + 1)
    return out


def count_both(data, text):
    """Occurrences as ASCII plus as UTF-16LE: UE2 keeps TEXT() literals wide and assert paths narrow."""
    return len(find_all(data, text.encode("ascii"))) + len(find_all(data, text.encode("utf-16-le")))


def pushes_before(data, end, want):
    """The `want` push immediates that end exactly at file offset `end`, innermost first.

    Walks back one push at a time (`68 imm32` or `6A imm8`), then re-decodes the run forwards from its
    first byte and keeps it only if every instruction is a push and the last one ends on `end` -- a walk
    back alone could land inside another instruction's operand.
    """
    p, found = end, []
    for _ in range(want):
        if p >= 5 and data[p - 5] == 0x68:
            found.append(struct.unpack_from("<I", data, p - 4)[0])
            p -= 5
        elif p >= 2 and data[p - 2] == 0x6A:
            found.append(struct.unpack_from("<b", data, p - 1)[0])
            p -= 2
        else:
            return None
    q, forward = p, []
    while q < end:
        if data[q] == 0x68:
            forward.append(struct.unpack_from("<I", data, q + 1)[0])
            q += 5
        elif data[q] == 0x6A:
            forward.append(struct.unpack_from("<b", data, q + 1)[0])
            q += 2
        else:
            return None
    if q != end or list(reversed(forward)) != found:
        return None
    return found


def push_sites(xbe, va):
    """File offsets of every `push imm32` of `va` inside an executable section."""
    out = []
    for off in find_all(xbe.data, b"\x68" + struct.pack("<I", va)):
        site = xbe.offset_to_va(off)
        sec = xbe.section_for(site) if site is not None else None
        if sec is not None and sec.executable and sec.name not in (".rdata", ".data"):
            out.append(off)
    return out


def literal_at(xbe, va):
    """The C string at `va` if it is one (narrow or wide), else None."""
    sec = xbe.section_for(va)
    if sec is None or sec.name not in (".rdata", ".data"):
        return None
    off = xbe.va_to_offset(va)
    blob = xbe.data[off:off + 256]
    n = blob.find(b"\x00")
    if n >= 4 and all(32 <= c < 127 for c in blob[:n]):
        return blob[:n].decode("ascii")
    wide = bytearray()
    for i in range(0, len(blob) - 1, 2):
        if blob[i:i + 2] == b"\x00\x00":
            break
        wide += blob[i:i + 2]
    try:
        text = wide.decode("utf-16-le")
    except UnicodeDecodeError:
        return None
    return text if len(text) >= 3 and text.isprintable() else None


def load_functions(path):
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            rows.append((int(r["address"], 16), int(r["size"]), r["name"]))
    rows.sort()
    return rows


def containing(functions, va):
    lo, hi = 0, len(functions) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if functions[mid][0] <= va:
            lo = mid + 1
        else:
            hi = mid - 1
    if hi >= 0 and va < functions[hi][0] + functions[hi][1]:
        return functions[hi]
    return None


def attributed_module(path, address):
    if not os.path.exists(path):
        return "", ""
    key = "0x%08x" % address
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["address"] == key:
                return r.get("module", ""), r.get("method", "")
    return "", ""


# -- the probes -----------------------------------------------------------------------------------------------

def probe_version(xbe, rows):
    fmt = xbe.data.find(VERSION_FORMAT.encode("utf-16-le") + b"\x00\x00")
    if fmt < 0:
        rows.append(("version_log_site", "", "format string %r not in the image" % VERSION_FORMAT))
        return
    fmt_va = xbe.offset_to_va(fmt)
    sites = push_sites(xbe, fmt_va)
    rows.append(("version_log_sites", str(len(sites)), "push sites of %r (string at 0x%08x)" % (VERSION_FORMAT, fmt_va)))
    for off in sites:
        vals = pushes_before(xbe.data, off, 3)
        site = xbe.offset_to_va(off)
        if vals is None:
            rows.append(("version_log_site", "0x%08x" % site, "the three arguments are not plain pushes"))
            continue
        engine, package, licensee = vals[0], vals[1], vals[2]
        rows.append(("version_log_site", "0x%08x" % site, "Version: %d (%d.%d) is what the build logs at start-up"
                     % (engine, package, licensee)))
        rows.append(("engine_version", str(engine), "first format argument (ENGINE_VERSION)"))
        rows.append(("package_version", str(package), "second format argument (package file version)"))
        rows.append(("licensee_version", str(licensee), "third format argument (licensee version)"))


def probe_packages(system, rows):
    counts = {}
    for name in sorted(os.listdir(system)):
        if not name.lower().endswith(".u"):
            continue
        with open(os.path.join(system, name), "rb") as fh:
            head = fh.read(8)
        if len(head) < 8 or struct.unpack_from("<I", head)[0] != PACKAGE_MAGIC:
            continue
        word = struct.unpack_from("<I", head, 4)[0]
        key = (word & 0xFFFF, word >> 16)
        counts.setdefault(key, []).append(name)
    for (ver, lic), names in sorted(counts.items()):
        rows.append(("packages_%d_%d" % (ver, lic), str(len(names)),
                     "System/*.u at version %d / licensee %d: %s" % (ver, lic, ", ".join(names) if len(names) <= 3
                                                                    else "%d packages" % len(names))))


def probe_ut2004(xbe, rows):
    for text in UT2004_MARKERS:
        rows.append(("marker:" + text, str(count_both(xbe.data, text)), "occurrences, narrow plus wide"))
    anchor = xbe.data.find(MODULE_RUN_ANCHOR.encode("utf-16-le"))
    if anchor < 0:
        rows.append(("module_run", "", "no %s in the image" % MODULE_RUN_ANCHOR))
    else:
        # The run is the maximal stretch of printable UTF-16 code units around the anchor.
        lo = anchor
        while lo >= 2 and 32 <= xbe.data[lo - 2] < 127 and xbe.data[lo - 1] == 0:
            lo -= 2
        hi = anchor
        while 32 <= xbe.data[hi] < 127 and xbe.data[hi + 1] == 0:
            hi += 2
        run = xbe.data[lo:hi].decode("utf-16-le")
        va = xbe.offset_to_va(lo)
        sec = xbe.section_for(va)
        rows.append(("module_run", "0x%08x" % va, "%d UTF-16 code units with no separators, in %s"
                     % (len(run), sec.name if sec else "?")))
        for token in MODULE_TOKENS:
            rows.append(("module_run:" + token, "1" if token in run else "0", "present in the run"))
    for text in ABSENT_PROBES:
        hits = len(find_all(xbe.data.lower(), text.lower().encode("ascii"))) + \
            len(find_all(xbe.data.lower(), text.lower().encode("utf-16-le")))
        rows.append(("absent:" + text, str(hits), "case-insensitive occurrences, narrow plus wide"))


def probe_uc_xbe(xbe, functions, attribution, rows):
    off = xbe.data.find(UC_XBE)
    if off < 0:
        rows.append(("uc_xbe", "", "string not in the image"))
        return
    va = xbe.offset_to_va(off)
    sites = push_sites(xbe, va)
    rows.append(("uc_xbe_sites", str(len(sites)), "push sites of D:\\uc.xbe (string at 0x%08x)" % va))
    for site_off in sites:
        site = xbe.offset_to_va(site_off)
        fn = containing(functions, site)
        if fn is None:
            rows.append(("uc_xbe_site", "0x%08x" % site, "no function in the map holds the site"))
            continue
        module, method = attributed_module(attribution, fn[0])
        rows.append(("uc_xbe_site", "0x%08x" % site, "in %s (0x%08x, %d bytes), module %s by %s"
                     % (fn[2], fn[0], fn[1], module or "?", method or "?")))
        # The string is an argument: the first direct call after the push is what consumes it.
        for i in range(site_off + 5, site_off + 5 + CALL_WINDOW):
            if xbe.data[i] != 0xE8:
                continue
            target = xbe.offset_to_va(i) + 5 + struct.unpack_from("<i", xbe.data, i + 1)[0]
            callee = containing(functions, target)
            name = callee[2] if callee is not None and callee[0] == target else "(no map row starts here)"
            rows.append(("uc_xbe_call", "0x%08x" % target, "first call after the push, at 0x%08x: %s"
                         % (xbe.offset_to_va(i), name)))
            break
        # Every literal the same function pushes, in site order, so the neighbours can be read.
        start = xbe.va_to_offset(fn[0])
        pushed = []
        for i in range(start, start + fn[1] - 4):
            if xbe.data[i] != 0x68:
                continue
            text = literal_at(xbe, struct.unpack_from("<I", xbe.data, i + 1)[0])
            if text is not None:
                pushed.append((xbe.offset_to_va(i), text))
        index = [s for s, _ in pushed].index(site)
        rows.append(("uc_xbe_function_literals", str(len(pushed)), "literals pushed by %s" % fn[2]))
        for step in (-2, -1, 1):
            if 0 <= index + step < len(pushed):
                at, text = pushed[index + step]
                rows.append(("uc_xbe_literal%+d" % step, "0x%08x" % at, text))


def probe_setup(system, rows):
    names = sorted(n for n in os.listdir(system) if SETUP_FILE.match(n))
    rows.append(("setup_files", str(len(names)), ", ".join(names)))
    path = os.path.join(system, CODEDROP)
    if not os.path.exists(path):
        return
    section, fields = None, {}
    with open(path, encoding="latin-1") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
            elif section == "Setup" and "=" in line:
                k, v = line.split("=", 1)
                if k in CODEDROP_FIELDS:
                    fields[k] = v
    for k in CODEDROP_FIELDS:
        rows.append(("codedrop:" + k, fields.get(k, ""), "[Setup] %s in %s" % (k, CODEDROP)))


def pe_exports(path):
    """(named export count, linker major.minor) of a PE32 image."""
    with open(path, "rb") as fh:
        d = fh.read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    if d[pe:pe + 4] != b"PE\x00\x00":
        raise ValueError("%s: not a PE image" % path)
    nsec, = struct.unpack_from("<H", d, pe + 6)
    optsize, = struct.unpack_from("<H", d, pe + 20)
    opt = pe + 24
    if struct.unpack_from("<H", d, opt)[0] != 0x10B:
        raise ValueError("%s: not PE32" % path)
    linker = "%d.%02d" % (d[opt + 2], d[opt + 3])
    export_rva, _ = struct.unpack_from("<II", d, opt + 96)
    sections = []
    for i in range(nsec):
        s = opt + optsize + 40 * i
        vsize, va, rsize, raw = struct.unpack_from("<IIII", d, s + 8)
        sections.append((va, max(vsize, rsize), raw))
    for va, size, raw in sections:
        if va <= export_rva < va + size:
            names, = struct.unpack_from("<I", d, raw + export_rva - va + 0x18)
            return names, linker
    return 0, linker


def probe_runtime(runtime, rows):
    if os.path.isdir(os.path.join(runtime, "System")):
        runtime = os.path.join(runtime, "System")
    for dll in RUNTIME_DLLS:
        path = os.path.join(runtime, dll)
        if not os.path.exists(path):
            rows.append(("runtime:" + dll, "", "not found under --runtime"))
            continue
        names, linker = pe_exports(path)
        rows.append(("runtime_exports:" + dll, str(names), "named exports, UE2 Runtime 2226 (public binary)"))
        rows.append(("runtime_linker:" + dll, linker, "PE optional header linker version"))


# -- output ---------------------------------------------------------------------------------------------------

def render(rows):
    lines = ["| probe | value | detail |", "|---|---|---|"]
    for probe, value, detail in rows:
        cell = detail.replace("|", "\\|")
        lines.append("| `%s` | %s | %s |" % (probe, value if value else "--", cell))
    return "\n".join(lines) + "\n"


def load(path):
    with open(path, newline="") as fh:
        reader = csv.reader(fh)
        if next(reader) != HEADER:
            raise SystemExit("%s: unexpected header" % path)
        return [tuple(r) for r in reader]


def selftest():
    # 6A 04 / 68 82 00 00 00 / 68 8C 10 00 00 / [68 <fmt>] -- the shape the start-up log site has.
    blob = bytes([0x90, 0x6A, 0x04, 0x68, 0x82, 0, 0, 0, 0x68, 0x8C, 0x10, 0, 0, 0x68, 1, 2, 3, 4])
    got = pushes_before(blob, 13, 3)
    assert got == [4236, 130, 4], got
    # A walk back that lands inside an operand is refused by the forward re-decode.
    assert pushes_before(bytes([0x68, 0x6A, 0x01, 0x00, 0x00, 0x00]), 6, 2) is None
    assert render([("a", "", "x|y")]).splitlines()[2] == "| `a` | -- | x\\|y |"
    print("engine-lineage: self-test ok")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="the game folder holding default.xbe and System/")
    ap.add_argument("--runtime", help="optional: the unpacked UE2 Runtime 2226 (its root or its System/; public binaries)")
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--functions", default=FUNCTIONS)
    ap.add_argument("--attribution", default=ATTRIBUTION)
    ap.add_argument("--check", action="store_true", help="synthetic self-test; no dump, writes nothing")
    ap.add_argument("--write-doc", nargs="?", const=DOC, default=None,
                    help="render the generated block into this page (%s)" % DOC)
    ap.add_argument("--check-doc", nargs="?", const=DOC, default=None,
                    help="recompute the block from the committed artifact and fail if the page disagrees")
    args = ap.parse_args()
    if args.check:
        return selftest()
    if args.check_doc and not args.dump:
        return emit(args.check_doc, render(load(args.out)), DOC_START, DOC_END, False, "engine-lineage")
    if not args.dump:
        ap.error("--dump is required unless --check or --check-doc")
    from xbe import Xbe
    xbe = Xbe(os.path.join(args.dump, "default.xbe"))
    system = os.path.join(args.dump, "System")
    functions = load_functions(args.functions)
    rows = []
    probe_version(xbe, rows)
    probe_packages(system, rows)
    probe_ut2004(xbe, rows)
    probe_uc_xbe(xbe, functions, args.attribution, rows)
    probe_setup(system, rows)
    if args.runtime:
        probe_runtime(args.runtime, rows)
    with open(args.out, "w", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(rows)
    print("engine-lineage: wrote %s (%d rows)" % (args.out, len(rows)))
    for probe, value, detail in rows:
        print("  %-34s %-12s %s" % (probe, value, detail))
    if args.write_doc:
        return emit(args.write_doc, render(rows), DOC_START, DOC_END, True, "engine-lineage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
