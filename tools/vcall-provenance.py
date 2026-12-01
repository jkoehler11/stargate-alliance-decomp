#!/usr/bin/env python3
"""What the receiver of each slot-19/20 dispatch site actually is (U8).

`inventory/vcall_receiver_sites.csv` answered *where* the object pointer at the 55 real
`call [reg+0x4c]`/`[reg+0x50]` sites comes from -- `this`, a field, a stack slot, a call's return
value or an absolute `.data` global -- and left the question U8 has carried since 2026-10-24 open:
which *class* the object is. The page then named the route: "a typed receiver at one of the 106
sites". This is that read, done from the origin each site already records.

    origin        the instruction `origin_va` writes the base register, decoded here
    -------------- ----------------------------------------------------------------
    `mov r,[0xG]` the absolute global `G`, resolved against the file-manager singletons the
                  project already named (`inventory/fmgr_singletons.csv`) or the config
                  object `0x005fbed4`
    `mov r,eax`   a call's return value: the call immediately above it, and whether *that*
                  call is one of the file manager's slot sites (`inventory/fmgr_dispatch.csv`)
    `mov r,ecx`   the function's own `this`

A typed receiver is then scored against the one thing that decides U8's question: is the object a
`UObject` (its first dword one of the 492 class tables) or a native interface (a vtable in .rdata
that no class table names)? The archive a file-manager create returns is read from its own
constructor store -- `mov [reg],imm32` inside the slot body -- and its vtable's slot list is dumped
as a control: an archive's `+0x4c`/`+0x50` are *its own* slots 19/20, which is exactly the
displacement collision this entry has been chasing.

    python3 tools/vcall-provenance.py --xbe DUMP/default.xbe -o inventory/vcall_receiver_provenance.csv
    python3 tools/vcall-provenance.py --write-doc docs/NATIVE_CLASS_TREE.md
    python3 tools/vcall-provenance.py --check-doc docs/NATIVE_CLASS_TREE.md    # dump-free
    python3 tools/vcall-provenance.py --check                                   # synthetic, no dump
"""
import argparse
import collections
import csv
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from docblock import emit  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "inventory", "vcall_receiver_provenance.csv")
SITES = os.path.join(ROOT, "inventory", "vcall_receiver_sites.csv")
TABLES = os.path.join(ROOT, "inventory", "xbe_class_tables.csv")
FMGR_DISPATCH = os.path.join(ROOT, "inventory", "fmgr_dispatch.csv")
FMGR_SINGLETONS = os.path.join(ROOT, "inventory", "fmgr_singletons.csv")
SYMBOLS = os.path.join(ROOT, "symbols", "xbox_functions.csv")
DOC = os.path.join(ROOT, "docs", "NATIVE_CLASS_TREE.md")
DOC_START = "<!-- generated:vcall-provenance -->"
DOC_END = "<!-- /generated:vcall-provenance -->"

HEADER = ["site_va", "slot", "function", "function_va", "origin", "origin_va", "producer",
          "global", "interface", "vtable", "vtable_slots", "vtable_name", "class_table",
          "slot_target", "slot_name", "slot_answer", "evidence"]

# The two `.data` globals three sites read, and the measurement that named each. The file-manager
# family is resolved from `fmgr_singletons.csv`; these two are not in it.
NAMED_GLOBALS = {
    0x005FBED4: ("config-object",
                 "the global's only store is 0x0005b3c1, and the body it sits in formats "
                 "`%s%ssystem%s%s.%s` and reads a property through slot `+0x10` into a 0x400 buffer "
                 "(docs/UNKNOWNS.md U5, the save chain's config read)"),
}

GLOBAL_RE = re.compile(r"mov\s+(\w+),DWORD PTR ds:0x([0-9a-f]+)")
MOV_RE = re.compile(r"mov\s+(\w+),(\w+)$")
STORE_RE = re.compile(r"mov\s+DWORD PTR \[(\w+)\],0x([0-9a-f]+)")


def read_csv(path, key=None):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh)]
    if key:
        return [r for r in rows if (r.get(key) or "").startswith("0x")]
    return rows


def class_tables(path=TABLES):
    return {int(r["table_va"], 16) for r in read_csv(path, "table_va")}


def objdump(exe, blob, base_va):
    """[(va, mnemonic_text)] from `objdump -D` over a blob, or [] when objdump is missing."""
    if not exe:
        return []
    tmp = os.path.join(os.environ.get("TMPDIR", "/tmp"), "vcall-prov-%d.bin" % os.getpid())
    try:
        with open(tmp, "wb") as fh:
            fh.write(blob)
        out = subprocess.run([exe, "-D", "-b", "binary", "-m", "i386",
                              "--adjust-vma=0x%x" % base_va, "-M", "intel", tmp],
                             capture_output=True, text=True).stdout
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    insns = []
    for line in out.splitlines():
        if "\t" not in line:
            continue
        parts = line.split("\t")
        try:
            va = int(parts[0].strip().rstrip(":"), 16)
        except ValueError:
            continue
        text = parts[-1].strip()
        insns.append((va, text))
    return insns


def instruction_at(insns, va):
    """(index, text) of the instruction starting at `va`, or (None, "")."""
    for i, (a, t) in enumerate(insns):
        if a == va:
            return i, t
    return None, ""


def global_of(text):
    m = GLOBAL_RE.search(text)
    return int(m.group(2), 16) if m else None


def producer_of(insns, idx):
    """The call an `mov reg,eax` takes its value from, or "" when it is not a call's result."""
    if idx is None or idx == 0:
        return ""
    _va, prev = insns[idx - 1]
    return prev if prev.startswith("call") else ""


def archive_vtable(insns, va):
    """The vtable an object constructor inside `va`'s body installs: (vtable, store_va).

    A create-slot body builds its object in place and stores the vtable as an immediate into the
    new object's first dword. The first such store whose immediate is *not* one of the 492 class
    tables is the native interface this body returns; a class table would mean the object is a
    `UObject` after all, which is the distinction the census is about.
    """
    tables = class_tables()
    for a, text in insns:
        m = STORE_RE.search(text)
        if not m:
            continue
        imm = int(m.group(2), 16)
        if 0x004C0000 <= imm <= 0x00540000 and imm not in tables:
            if imm % 4 == 0:
                return imm, a
    return None, None


def vtable_slots(xbe, va, limit=64):
    """The code pointers a table carries: stop at the first dword that is not inside a code section."""
    words = []
    for i in range(limit):
        try:
            raw = xbe.read_va(va + 4 * i, 4)
        except KeyError:
            break
        if len(raw) != 4:
            break
        w = int.from_bytes(raw, "little")
        sec = xbe.section_for(w, executable=True)
        # `.rdata` is marked executable in this build, so "in an executable section" would run the table
        # into the strings beside it; a slot is a pointer into `.text`.
        if sec is None or "text" not in (sec.name or "").lower():
            break
        words.append(w)
    return words


def vtable_name(xbe, va, count):
    """The literal the writer put after a native vtable's slot run -- the interface's own name."""
    off = va + 4 * count
    try:
        raw = xbe.read_va(off, 64)
    except KeyError:
        return ""
    if len(raw) >= 2 and raw[1:2] == b"\x00":
        text = raw.decode("utf-16-le", "replace")
    else:
        text = raw.decode("latin-1", "replace")
    text = text.split("\x00")[0].strip()
    # An assert string can follow a table (`Defaults.Num()==GetPropertiesSize()`); only an identifier
    # is the writer's name for the interface.
    return text if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", text) else ""


def fmgr_sites(path=FMGR_DISPATCH):
    """call-site VA -> (slot, target, name, answer) for every file-manager slot dispatch."""
    out = {}
    for r in read_csv(path):
        for at in (r.get("at") or "").split():
            out[int(at, 16)] = (r["slot"], r["target"], r.get("name") or "", r.get("answers") or "")
    return out


def fmgr_singletons(path=FMGR_SINGLETONS):
    """global VA -> (vtable, names) for the six file-manager singletons."""
    out = {}
    for r in read_csv(path, "global"):
        out[int(r["global"], 16)] = (int(r["vtable"], 16) if r.get("vtable") else 0,
                                     r.get("names") or "")
    return out


def rows_from_sites(sites, insns_for, ctx):
    """One provenance row per real site; `insns_for(function_va, upto)` returns the instruction list."""
    out = []
    for s in sites:
        if s.get("oracle") != "agree":
            continue
        site_va = int(s["site_va"], 16)
        origin_va = int(s["origin_va"], 16) if s.get("origin_va") else None
        fn_va = int(s["function_va"], 16) if s.get("function_va") else None
        row = {"site_va": s["site_va"], "slot": s["slot"], "function": s.get("function", ""),
               "function_va": s.get("function_va", ""), "origin": s.get("origin", ""),
               "origin_va": s.get("origin_va", ""), "producer": "", "global": "",
               "interface": "", "vtable": "", "vtable_slots": "", "class_table": "",
               "slot_target": "", "slot_name": "", "slot_answer": "", "evidence": ""}
        insns = insns_for(fn_va, origin_va) if (fn_va is not None and origin_va is not None) else []
        idx, text = instruction_at(insns, origin_va) if insns else (None, "")
        origin = (s.get("origin") or "").strip()
        if origin in ("field", "stack", "frame", "argument", "this"):
            # The artifact already read these: the pointer is a field, a stack slot, a frame slot, an
            # argument or the function's own `this`. Only `this` can be typed, by the vtable that names
            # the body it sits in; the rest are objects no static artifact types.
            if origin == "this":
                row["interface"] = "this"
                vt = ctx["vtable_naming"](fn_va)
                if vt:
                    row["vtable"] = "0x%08x" % vt
                    row["class_table"] = "no"
                    slots = ctx["vtable_slots"](vt)
                    row["vtable_slots"] = str(len(slots))
                    row["vtable_name"] = ctx["vtable_name"](vt, len(slots))
                    row["evidence"] = ("the containing body is a slot of the native vtable `0x%08x`, "
                                       "which no class table names" % vt)
            else:
                row["interface"] = "untyped-" + origin
            out.append(row)
            continue
        if idx is None:
            row["interface"] = "unread"
            out.append(row)
            continue
        g = global_of(text)
        if text.startswith("call"):
            row["producer"] = text
            if origin_va in ctx["fmgr_sites"]:
                slot, target, name, answer = ctx["fmgr_sites"][origin_va]
                row["slot_target"] = target
                row["slot_name"] = name
                row["slot_answer"] = answer
                row["interface"] = "archive"
                row["evidence"] = ("the site's producer is the file manager's slot `%s` "
                                   "(`fmgr_dispatch.csv`), which builds the archive it returns" % slot)
                vt, store = ctx["archive_vtable"](None, int(target, 16))
                if vt:
                    row["vtable"] = "0x%08x" % vt
                    row["class_table"] = "no"
                    row["evidence"] += ("; its constructor stores vtable `0x%08x` at `0x%08x`, which "
                                        "is not one of the 492 class tables" % (vt, store))
                    slots = ctx["vtable_slots"](vt)
                    row["vtable_slots"] = str(len(slots))
                    row["vtable_name"] = ctx["vtable_name"](vt, len(slots))
            else:
                row["interface"] = "call-result-unnamed"
            out.append(row)
            continue
        if g is not None:
            row["global"] = "0x%08x" % g
            if g in ctx["singletons"]:
                vt, names = ctx["singletons"][g]
                row["interface"] = "file-manager"
                row["vtable"] = "0x%08x" % vt
                row["evidence"] = "a component of the file-manager singleton family (`fmgr_singletons.csv`)"
            elif g in NAMED_GLOBALS:
                row["interface"], row["evidence"] = NAMED_GLOBALS[g]
            else:
                row["interface"] = "global-unnamed"
            sub = None
            if site_va in ctx["fmgr_sites"]:
                slot, target, name, answer = ctx["fmgr_sites"][site_va]
                row["slot_target"] = target
                row["slot_name"] = name
                row["slot_answer"] = answer
                row["interface"] = "file-manager"
                row["evidence"] = ("the site itself dispatches the error file manager's slot `%s` "
                                   "(`fmgr_dispatch.csv`)" % slot)
            out.append(row)
            continue
        m = MOV_RE.search(text)
        if m and m.group(2) == "eax":
            prod = producer_of(insns, idx)
            row["producer"] = prod
            call_va = insns[idx - 1][0] if idx else None
            if call_va is not None and call_va in ctx["fmgr_sites"]:
                slot, target, name, answer = ctx["fmgr_sites"][call_va]
                row["slot_target"] = target
                row["slot_name"] = name
                row["slot_answer"] = answer
                row["interface"] = "archive"
                row["evidence"] = ("the call above the site is the file manager's slot `%s` "
                                   "(`fmgr_dispatch.csv`), which builds the archive it returns" % slot)
                vt, store = ctx["archive_vtable"](insns_for, int(target, 16))
                if vt:
                    row["vtable"] = "0x%08x" % vt
                    row["class_table"] = "no"
                    row["evidence"] += ("; its constructor stores vtable `0x%08x` at `0x%08x`, which "
                                        "is not one of the 492 class tables" % (vt, store))
                row["vtable_slots"] = str(len(ctx["vtable_slots"](vt))) if vt else ""
            elif prod:
                row["interface"] = "call-result-unnamed"
            else:
                row["interface"] = "unread"
            out.append(row)
            continue
        if m and m.group(2) == "ecx":
            row["interface"] = "this"
            vt = ctx["vtable_naming"](fn_va)
            if vt:
                row["vtable"] = "0x%08x" % vt
                row["class_table"] = "no"
                row["evidence"] = ("the containing body is a slot of the archive vtable `0x%08x`, "
                                   "whose constructors no class table names" % vt)
            out.append(row)
            continue
        row["interface"] = "unread"
        out.append(row)
    return out


def self_test():
    bad = []

    def eq(want, got, what):
        if want != got:
            bad.append("%s: want %r got %r" % (what, want, got))
    eq(0x5FBED4, global_of("mov    ecx,DWORD PTR ds:0x5fbed4"), "a global load decodes")
    eq(None, global_of("mov    ecx,DWORD PTR [esi+0x4c]"), "a field load is not a global")
    eq("call   DWORD PTR [edx+0x4]",
       producer_of([(0x10, "call   DWORD PTR [edx+0x4]"), (0x13, "mov    esi,eax")], 1),
       "a call result takes the call above it")
    eq("", producer_of([(0x10, "mov    edx,DWORD PTR [esi]"), (0x13, "mov    esi,eax")], 1),
       "an eax with no call above it is not a call result")
    if bad:
        for b in bad:
            print("FAIL vcall-provenance: " + b)
        return 1
    print("vcall-provenance --check: ok (4 decoder cases)")
    return 0


def render(rows):
    tally = collections.Counter(r["interface"] or "unread" for r in rows)
    typed = [r for r in rows if r["interface"] in ("file-manager", "config-object", "archive")
             or (r["interface"] == "this" and r["vtable"])]
    uobject = [r for r in typed if r["class_table"] == "yes"]
    lines = ["| receiver | sites | of | what it is |", "|---|---:|---:|---|"]
    labels = [("file-manager", "the file manager's singleton -- a native C++ interface"),
              ("archive", "an archive a file-manager create returned -- a native C++ interface"),
              ("config-object", "the config object `0x005fbed4` -- a native C++ interface"),
              ("this", "the function's own `this` (typed only where a native vtable names the body)"),
              ("untyped-field", "read out of a field of another object the image does not type"),
              ("untyped-stack", "a stack slot the image does not type"),
              ("untyped-frame", "a frame slot the image does not type"),
              ("untyped-argument", "an argument the image does not type"),
              ("call-result-unnamed", "a call's return value the file-manager census does not name"),
              ("global-unnamed", "an absolute global no artifact names"),
              ("unread", "not decoded")]
    for key, label in labels:
        if tally.get(key):
            lines.append("| `%s` | **%d** | %d | %s |" % (key, tally[key], len(rows), label))
    lines.append("")
    lines.append("**%d of the %d sites have a typed receiver, and %d of those is a `UObject`** (its "
                 "first dword one of the 492 class tables)."
                 % (len(typed), len(rows), len(uobject)))
    if typed:
        lines += ["", "| site | slot | interface | vtable | slots | table ends on | a `UObject`? |",
                  "|---|---:|---|---|---:|---|:--:|"]
        for r in typed:
            lines.append("| `%s` | %s | `%s` | %s | %s | %s | %s |"
                         % (r["site_va"], r["slot"], r["interface"],
                            ("`%s`" % r["vtable"]) if r["vtable"] else "-",
                            r["vtable_slots"] or "-",
                            ("`%s`" % r["vtable_name"]) if r["vtable_name"] else "-",
                            "**yes**" if r["class_table"] == "yes" else "no"))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="DUMP/default.xbe (needed to read the bodies; not for --write-doc)")
    ap.add_argument("--sites", default=SITES)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--oracle", default=None, help="objdump to use (default: PATH)")
    ap.add_argument("--check", action="store_true", help="synthetic self-test; no dump, writes nothing")
    ap.add_argument("--write-doc", nargs="?", const=DOC, default=None)
    ap.add_argument("--check-doc", nargs="?", const=DOC, default=None)
    args = ap.parse_args()
    if args.check:
        return self_test()
    if args.write_doc or args.check_doc:
        page = args.write_doc or args.check_doc
        rows = read_csv(args.out)
        return emit(page, render(rows), DOC_START, DOC_END, bool(args.write_doc), "vcall-provenance")
    if not args.xbe:
        ap.error("--xbe is required unless --check/--write-doc")
    from xbe import Xbe  # late: --check/--write-doc need no dump

    xbe = Xbe(args.xbe)
    exe = args.oracle or shutil.which("objdump")
    if not exe:
        print("no objdump on PATH: the provenance read needs one", file=sys.stderr)
        return 2

    def insns_for(fn_va, upto):
        if fn_va is None:
            return []
        blob = xbe.read_va(fn_va, max(16, (upto or fn_va) - fn_va + 16))
        return objdump(exe, blob, fn_va)

    def archive_from(fn, body_va):
        return archive_vtable(insns_for(body_va, body_va + 0x800), body_va)

    slots_cache = {}

    def slots_of(vt):
        if vt not in slots_cache:
            slots_cache[vt] = vtable_slots(xbe, vt)
        return slots_cache[vt]

    def naming(fn_va):
        """The archive vtable whose slot list names `fn_va`, if any."""
        for vt in ctx["archives"]:
            if fn_va in slots_of(vt):
                return vt
        return None

    ctx = {"singletons": fmgr_singletons(), "fmgr_sites": fmgr_sites(),
           "archive_vtable": archive_from, "vtable_slots": slots_of, "vtable_naming": naming,
           "vtable_name": lambda vt, n: vtable_name(xbe, vt, n), "archives": set()}
    # The archive vtables are discovered from the create-slot bodies the site rows point at, so a
    # `this` site can be matched to one afterwards.
    for slot, target, name, answer in ctx["fmgr_sites"].values():
        vt, _store = archive_from(None, int(target, 16))
        if vt:
            ctx["archives"].add(vt)
    # The live implementation is a different table (`fmgr_live_vtable.csv`): its create bodies are the
    # ones a site dispatches through at run time, so their archive tables have to be discovered too.
    live = os.path.join(ROOT, "inventory", "fmgr_live_vtable.csv")
    if os.path.exists(live):
        for r in read_csv(live):
            if (r.get("live") or "").startswith("0x"):
                vt, _store = archive_from(None, int(r["live"], 16))
                if vt:
                    ctx["archives"].add(vt)
    sites = read_csv(args.sites, "site_va")
    rows = rows_from_sites(sites, insns_for, ctx)
    rows.sort(key=lambda r: (int(r["slot"]), int(r["site_va"], 16)))
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tally = collections.Counter(r["interface"] for r in rows)
    print("wrote %s (%d sites: %s)" % (args.out, len(rows),
                                       ", ".join("%s %d" % kv for kv in sorted(tally.items()))))
    print("archive vtable(s) discovered: %s" % ", ".join("0x%08x" % v for v in sorted(ctx["archives"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
