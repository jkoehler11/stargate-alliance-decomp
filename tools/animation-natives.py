#!/usr/bin/env python3
"""The animation natives' bodies, read out of the image (docs/systems/ANIMATION.md).

The page could read the declarations, the native tokens and the call sites; what it could not say is what the
image does with them. This reads the body of each of `Actor`'s six animation natives and of the one method the
three playback executors share, and records the calls each body makes:

* `PlayAnim` (token 259), `LoopAnim` (260) and `TweenAnim` (294) each parse their own arguments through
  `GNatives` and end in the same indirect call, `[reg+0x1b0]` -- vtable slot 108, whose one target over the
  165 class tables that hold the slot is `0x002111b0` (`inventory/xbe_class_table_slots.csv`).
* That method is the stock `AActor::PlayAnim` shape: `Mesh` at `+0xc0`, the `bHidden` bit at `+0x78`, the
  `MeshInstance` at `+0xe4`, and a tail call into the mesh instance's own `+0xbc`. It validates nothing --
  the channel is passed through -- which is why the page's channel policy can only be a script one.
* `LoopAnim` is the only one of the three that pushes a non-zero last argument, and `TweenAnim` pushes a
  zero rate; that push is the whole of the differences the image carries between them.
* `AnimBlendToAlpha`, `SetAnimFrame` and `PlayLIPSincAnim` carry token 0 and reach the mesh instance
  directly: a channel seek at `+0x148` for `SetAnimFrame`, and the resolved `LIPSincPlayAnim`
  (`0x00228730`) for the facial channel.

    python3 tools/animation-natives.py --xbe DUMP/.../default.xbe -o inventory
    python3 tools/animation-natives.py --report
    python3 tools/animation-natives.py --check        # dump-free (tool-check-contract, `make ci`)

`--check` re-reads the committed artifact against the two tables it was joined from -- the symbol map for a
body's extent and `inventory/native_bodies.csv` for its binder -- and against the slot row it names, so a
renamed or resized body fails without the dump. Body bytes are never committed.
"""
import argparse
import csv
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

ARTIFACT = os.path.join(ROOT, "inventory", "animation_natives.csv")
FIELDS = ["function", "native_token", "binder_va", "body_va", "body_size", "gnatives_calls", "calls"]

# The six declarations the page carries, in the order it lists them. The token is read from
# `inventory/native_bodies.csv`; the name here is the (class, function) key it is looked up by.
DECLARATIONS = [("Actor", "PlayAnim"), ("Actor", "LoopAnim"), ("Actor", "TweenAnim"),
                ("Actor", "AnimBlendToAlpha"), ("Actor", "SetAnimFrame"), ("Actor", "PlayLIPSincAnim")]
# The method the three playback executors share, as the class-table slot they reach.
METHOD_SLOT = 108
METHOD_BYTE = 0x1b0
GNATIVES_CALL = "vtable+0x6313e8"


def rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def symbols():
    """`{va: (size, name)}` from the committed symbol map."""
    out = {}
    for r in rows(os.path.join(ROOT, "symbols", "xbox_functions.csv")):
        out[int(r["address"], 16)] = (int(r["size"]), r["name"])
    return out


def scan(data, base):
    """Calls and `GNatives` parses in a body, as `(gnatives_count, [call description, ...])`."""
    gnat = 0
    calls = []
    i = 0
    while i < len(data) - 5:
        b = data[i]
        if b == 0xFF and data[i + 1] == 0x14 and data[i + 2] == 0x95 and \
                struct.unpack_from("<I", data, i + 3)[0] == 0x006313E8:
            gnat += 1
            i += 7
            continue
        if b == 0xE8:
            calls.append("0x%08x" % (base + i + 5 + struct.unpack_from("<i", data, i + 1)[0]))
            i += 5
            continue
        if b == 0xFF and data[i + 1] in (0x90, 0x92):
            calls.append("vtable+0x%x" % struct.unpack_from("<I", data, i + 2)[0])
            i += 6
            continue
        if b == 0xFF and data[i + 1] == 0x15:
            calls.append("[0x%08x]" % struct.unpack_from("<I", data, i + 2)[0])
            i += 6
            continue
        if b == 0xFF and data[i + 1] == 0x25:
            calls.append("[0x%08x]" % struct.unpack_from("<I", data, i + 2)[0])
            i += 6
            continue
        i += 1
    # A call resolves through the symbol map when the map names its start; keep the resolved name, since an
    # unnamed target reads as a scan artefact and would be one.
    return gnat, calls


def resolved(calls, syms):
    out = []
    for c in calls:
        if c.startswith("0x") and len(c) == 10:
            va = int(c, 16)
            name = syms.get(va, (0, ""))[1]
            out.append("%s %s" % (c, name) if name and not name.startswith("FUN_") else c)
        elif c not in out:
            out.append(c)
    seen = []
    for c in out:
        if c not in seen:
            seen.append(c)
    return "; ".join(seen)


def measure(xbe_path):
    from xbe import Xbe
    xbe = Xbe(xbe_path)
    syms = symbols()
    bodies = {}
    for r in rows(os.path.join(ROOT, "inventory", "native_bodies.csv")):
        if r["class"] == "Actor" and r["function"] in [f for _, f in DECLARATIONS]:
            bodies[r["function"]] = r
    out = []
    for cls, fn in DECLARATIONS:
        r = bodies.get(fn)
        if r is None:
            sys.exit("inventory/native_bodies.csv has no %s.%s" % (cls, fn))
        body = int(r["body_va"], 16)
        size = syms[body][0]
        gnat, calls = scan(xbe.read_va(body, size), body)
        out.append({"function": "%s.%s" % (cls, fn), "native_token": r["native_token"],
                    "binder_va": r["binder_va"], "body_va": r["body_va"], "body_size": str(size),
                    "gnatives_calls": str(gnat), "calls": resolved(calls, syms)})
    slot = [r for r in rows(os.path.join(ROOT, "inventory", "xbe_class_table_slots.csv"))
            if r["slot"] == str(METHOD_SLOT)]
    if len(slot) != 1 or int(slot[0]["distinct"]) != 1:
        sys.exit("class-table slot %d is not one target; the shared-method rule does not hold" % METHOD_SLOT)
    body = int(slot[0]["most_common"], 16)
    size = syms[body][0]
    gnat, calls = scan(xbe.read_va(body, size), body)
    out.append({"function": "Actor.PlayAnim (method)", "native_token": "", "binder_va": "vtable+0x%x" % METHOD_BYTE,
                "body_va": "0x%08x" % body, "body_size": str(size), "gnatives_calls": str(gnat),
                "calls": resolved(calls, syms)})
    out.sort(key=lambda r: int(r["body_va"], 16))
    return out


def check(path=ARTIFACT):
    """Dump-free: the artifact against the symbol map, the binder table and the slot row it names."""
    syms = symbols()
    have = rows(path)
    if not have:
        sys.exit("FAIL animation-natives: %s is empty" % os.path.relpath(path, ROOT))
    if [f for f in FIELDS] != list(have[0].keys()):
        sys.exit("FAIL animation-natives: columns are %s" % (list(have[0].keys()),))
    binders = {(r["class"], r["function"]): r for r in rows(os.path.join(ROOT, "inventory", "native_bodies.csv"))}
    slot = [r for r in rows(os.path.join(ROOT, "inventory", "xbe_class_table_slots.csv"))
            if r["slot"] == str(METHOD_SLOT)]
    if len(slot) != 1 or int(slot[0]["distinct"]) != 1:
        sys.exit("FAIL animation-natives: class-table slot %d is not one target" % METHOD_SLOT)
    shared = int(slot[0]["most_common"], 16)
    seen_shared = 0
    for r in have:
        va = int(r["body_va"], 16)
        if va not in syms:
            sys.exit("FAIL animation-natives: %s is not a body in symbols/xbox_functions.csv" % r["body_va"])
        if str(syms[va][0]) != r["body_size"]:
            sys.exit("FAIL animation-natives: %s records %s B, the map says %d" % (r["body_va"], r["body_size"], syms[va][0]))
        if r["function"] == "Actor.PlayAnim (method)":
            seen_shared += 1
            if va != shared:
                sys.exit("FAIL animation-natives: the method row names %s, slot %d names 0x%08x"
                         % (r["body_va"], METHOD_SLOT, shared))
            continue
        cls, fn = r["function"].split(".")
        b = binders.get((cls, fn))
        if b is None:
            sys.exit("FAIL animation-natives: %s has no binder row in native_bodies.csv" % r["function"])
        if b["binder_va"] != r["binder_va"] or b["body_va"] != r["body_va"]:
            sys.exit("FAIL animation-natives: %s records %s/%s, native_bodies.csv says %s/%s"
                     % (r["function"], r["binder_va"], r["body_va"], b["binder_va"], b["body_va"]))
        if r["native_token"] != b["native_token"]:
            sys.exit("FAIL animation-natives: %s records token %s, native_bodies.csv says %s"
                     % (r["function"], r["native_token"], b["native_token"]))
    if seen_shared != 1:
        sys.exit("FAIL animation-natives: %d method rows, one expected" % seen_shared)
    playback = [r for r in have if r["native_token"] in ("259", "260", "294")]
    if len(playback) != 3:
        sys.exit("FAIL animation-natives: %d token-carrying executors, three expected" % len(playback))
    for r in playback:
        if "vtable+0x%x" % METHOD_BYTE not in r["calls"]:
            sys.exit("FAIL animation-natives: %s does not reach vtable+0x%x" % (r["function"], METHOD_BYTE))
    print("animation-natives: %d bodies, 3 executors reach vtable+0x%x, one method at 0x%08x"
          % (len(have), METHOD_BYTE, shared))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out-dir")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report:
        check(ARTIFACT)
        for r in rows(ARTIFACT):
            print("%-28s %4s %-12s %-10s %5s %3s %s" % (r["function"], r["native_token"] or "-",
                                                        r["binder_va"], r["body_va"], r["body_size"],
                                                        r["gnatives_calls"], r["calls"]))
        return 0
    if not args.xbe:
        ap.error("--xbe is required to measure (or --check / --report)")
    out = measure(args.xbe)
    target = os.path.join(args.out_dir, "animation_natives.csv") if args.out_dir else ARTIFACT
    with open(target, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print("wrote %s: %d bodies" % (os.path.relpath(target, ROOT), len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())