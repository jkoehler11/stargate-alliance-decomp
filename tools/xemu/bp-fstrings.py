#!/usr/bin/env python3
"""Read the arguments of a `UObject::LoadConfig` config read as strings, at run time (PLAN 2.5x).

`UObject::LoadConfig` (`FUN_0006a260`) reads one key through the cache's slot 3 at `0x6b622`:
`call [edx+0x0c]` with four `TCHAR*` arguments pushed just before it -- the section, the key, the out buffer and
the filename. The static census says every entry into the loader names the object's *own* class file; this tool is
the runtime half -- it arms an execution breakpoint on that call site in a running xemu, lets the guest load a
level, and decodes the four arguments of every stop as UTF-16 strings. The question it settles is whether a level
asks for a `(section, filename)` pair whose file is not the one the section's class composes to, i.e. whether any
caller supplies a filename the loader's own body did not.

    python3 tools/xemu/bp-fstrings.py --port 12360 --break 0x6b622 --window 300 --stops 200 \\
        --out "$WORK/tune-rt/index-10/loadconfig.csv"

Three things the shape of this site imposes, each of which reads as a broken tool otherwise:

* **The arguments are plain `TCHAR*`, not `FString*`.** `FUN_00027f20` pushes `[ebp+8..0x14]` straight into the
  five-argument query `FUN_00029800`, whose first act is `FUN_000287d0(name, 0)` -- the reader takes a string
  pointer. So a stop decodes `[esp+4]`, `[esp+8]`, `[esp+0xc]`, `[esp+0x10]` as narrow pointers and reads
  16-bit units from each; the out buffer (arg 3) reads empty, which is the decoder's own control.
* **A captured argument can live on the caller's stack.** The section is a local buffer (`lea [esp+0x118]`), so
  the guest stack range `0xC0000000-0xD0400000` is as valid as the heap or `.rdata`; a validity test of
  `addr < 0x80000000` rejects most real reads.
* **Arm late, and only from an in-image sample.** `Z0` patches through the current MMU context; armed while the
  guest idles in the kernel the breakpoint never fires, so the patience loop samples `EIP` until it is inside
  the XBE (`--wait-user`) exactly as `bp-args.py` does. Arming after the title screen keeps the boot's own config
  pass out of the record and leaves the window for the level load under test.

A stop at this site is expensive (a step-over packet each), so a stop is deduplicated by its decoded argument
tuple: a repeat of a pair already recorded is stepped over without the string reads. Both numbers -- stops taken
and pairs recorded -- are printed, because the stop budget is not a window (`references/xemu-runtime.md`).
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mem import Gdb  # noqa: E402

IMAGE_LO, IMAGE_HI = 0x10000, 0x7D9000
GUEST_STACK = (0xC0000000, 0xD0400000)


def decode_tchar(blob):
    """UTF-16LE bytes -> text up to the first NUL character, or None when the bytes are not a string."""
    if len(blob) < 2:
        return None
    chars = []
    for i in range(0, len(blob) - 1, 2):
        unit = blob[i] | (blob[i + 1] << 8)
        if unit == 0:
            break
        if unit < 0x20 or unit == 0x7F:
            return None
        chars.append(chr(unit))
    text = "".join(chars)
    return text if text and text.isprintable() else None


def plausible(ptr):
    return bool(ptr) and (ptr < 0x80000000 or GUEST_STACK[0] <= ptr < GUEST_STACK[1])


def read_tchar(gdb, ptr, cap=0x200):
    if not plausible(ptr):
        return None
    try:
        blob = gdb.read(ptr, cap)
    except (IOError, OSError):
        return None
    return decode_tchar(blob)


def step(gdb, timeout=10.0):
    gdb.sock.sendall(b"$s#73")
    return gdb.wait_stop(timeout)


def sample(gdb):
    try:
        gdb.stop(3.0)
    except (IOError, OSError):
        pass
    return gdb.registers()


def self_test():
    ok = True

    def want(got, expected, what):
        nonlocal ok
        if got != expected:
            ok = False
            print("FAIL --check: %s: got %r, expected %r" % (what, got, expected))

    want(decode_tchar("Engine.Pawn".encode("utf-16-le") + b"\x00\x00"), "Engine.Pawn", "a wide name")
    want(decode_tchar("Tweak\\Pawns\\Thor.ini".encode("utf-16-le") + b"\x00\x00"),
         "Tweak\\Pawns\\Thor.ini", "a wide path")
    want(decode_tchar(b"\x00\x00" + "ignored".encode("utf-16-le")), None, "an empty string is not a name")
    want(decode_tchar(bytes([0x01, 0x00]) + "x".encode("utf-16-le")), None, "a control unit refuses the read")
    want(decode_tchar(b"A\x00"), "A", "a one-character string survives the truncation")
    want(plausible(0xD0166D4C), True, "a guest-stack pointer is plausible")
    want(plausible(0x004C85AC), True, "an .rdata pointer is plausible")
    want(plausible(0x80000000), False, "a kernel pointer is not")
    print("ok --check: %d assertions" % 8 if ok else "FAIL --check")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=12345)
    ap.add_argument("--break", dest="breaks", action="append", default=[], metavar="VA",
                    help="the call site to arm (repeatable; default 0x6b622)")
    ap.add_argument("--args", type=int, default=4, help="how many stack dwords to decode as strings")
    ap.add_argument("--stack-base", type=int, default=0, metavar="OFF",
                    help="bytes above ESP where the first argument sits; this stub reports ESP past the "
                         "return address, so the first argument is at [esp] (offset 0), not [esp+4]")
    ap.add_argument("--stops", type=int, default=200, help="stop budget")
    ap.add_argument("--window", type=float, default=0.0, help="keep the loop open this long")
    ap.add_argument("--timeout", type=float, default=45.0, help="seconds to wait for one stop")
    ap.add_argument("--wait-user", type=float, default=0.0,
                    help="patience loop: sample until EIP is inside the image, then arm")
    ap.add_argument("--sample-interval", type=float, default=0.5)
    ap.add_argument("--control-self", action="store_true", help="also arm the sampled EIP as a control")
    ap.add_argument("--force", action="store_true", help="arm even outside the image")
    ap.add_argument("--out", help="CSV of the decoded stops")
    ap.add_argument("--json", help="JSON of every stop")
    ap.add_argument("--check", action="store_true", help="synthetic decoder self-test, no dump and no guest")
    args = ap.parse_args()
    if args.check:
        return self_test()

    breaks = [int(b, 0) for b in (args.breaks or ["0x6b622"])]
    gdb = Gdb(args.host, args.port)
    try:
        gdb.phys_mode(False)
    except IOError:
        pass
    started = time.time()

    # Patience loop on the image's address range: ring is not a usable discriminator on this build.
    regs = sample(gdb)
    context = {"samples": 1, "in_image": IMAGE_LO <= regs["eip"] < IMAGE_HI}
    deadline = started + args.wait_user if args.wait_user else 0.0
    while not (IMAGE_LO <= regs["eip"] < IMAGE_HI):
        if args.force:
            print("forcing the arm at EIP=0x%08x (--force)" % regs["eip"])
            break
        if not args.wait_user or time.time() >= deadline:
            print("refusing to arm: EIP=0x%08x is outside the image after %d sample(s)"
                  % (regs["eip"], context["samples"]))
            return 3
        gdb.resume()
        time.sleep(args.sample_interval)
        regs = sample(gdb)
        context["samples"] += 1
    control = regs["eip"] if args.control_self else None
    print("armed from context %d: EIP=0x%08x after %.1fs" % (context["samples"], regs["eip"],
                                                             time.time() - started))

    armed = []
    for va in breaks + ([control] if control is not None else []):
        reply = gdb.watch(va, 1, kind="exec")
        print("break 0x%08x: stub answered %r" % (va, reply))
        if reply in (b"OK", b""):
            armed.append(va)
    if not armed:
        print("no breakpoint could be armed")
        return 3
    gdb.resume()

    rows = []
    seen = set()
    last_hit = None
    total = 0
    end = (time.time() + args.window) if args.window else None
    while True:
        wait = args.timeout
        if end is not None and end - time.time() < wait:
            wait = max(1.0, end - time.time())
        try:
            stop = gdb.wait_stop(wait)
        except (IOError, OSError) as exc:
            if end is not None and time.time() < end:
                print("no stop in %.0fs after %d (%s); window open, %.0fs left"
                      % (wait, total, exc, end - time.time()))
                continue
            print("no stop in %.0fs after %d (%s)" % (wait, total, exc))
            break
        try:
            regs = gdb.registers()
        except (IOError, OSError) as exc:
            print("the stub went away after %d stop(s) (%s); keeping what was read" % (total, exc))
            break
        total += 1
        mine = regs["eip"] in armed and regs["eip"] != control
        rec = {"elapsed": round(time.time() - started, 2), "eip": regs["eip"], "mine": mine,
               "control": regs["eip"] == control, "args": []}
        key = None
        if mine:
            try:
                raw = gdb.read(regs["esp"] + args.stack_base, args.args * 4)
            except IOError as exc:
                rec["error"] = str(exc)
                raw = b""
            ptrs = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw) - 3, 4)]
            rec["ptrs"] = ["0x%08x" % p for p in ptrs]
            rec["args"] = [read_tchar(gdb, p) for p in ptrs]
            key = tuple(rec["args"])
            if key in seen:
                rec["duplicate"] = True
            else:
                seen.add(key)
                rows.append(rec)
        if mine and rec.get("duplicate"):
            print("stop %d: repeat %r" % (total, rec["args"][0]))
        elif mine:
            print("stop %d @%.1fs: %s" % (total, rec["elapsed"], " | ".join(a or "-" for a in rec["args"])))
        if rec["control"]:
            try:
                gdb.unwatch(control, 1, kind="exec")
                if control in armed:
                    armed.remove(control)
                step(gdb)
            except (IOError, OSError):
                pass
            gdb.resume()
            continue
        if len(rows) >= args.stops:
            print("stop budget (%d pairs) reached" % args.stops)
            break
        # Step over the breakpoint: this stub re-reports the same EIP on a plain continue.
        if regs["eip"] == last_hit:
            va = regs["eip"]
            try:
                gdb.unwatch(va, 1, kind="exec")
                step(gdb)
                gdb.watch(va, 1, kind="exec")
            except (IOError, OSError) as exc:
                print("   (step over 0x%08x failed: %s)" % (va, exc))
        last_hit = regs["eip"] if mine else last_hit
        gdb.resume()

    for va in armed:
        try:
            gdb.unwatch(va, 1, kind="exec")
        except (IOError, OSError):
            pass
    if args.out:
        import csv
        with open(args.out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["elapsed", "section", "key", "out", "filename"] + ["arg%d" % (i + 1) for i in range(args.args)])
            for r in rows:
                a = list(r["args"]) + [""] * (args.args - len(r["args"]))
                w.writerow([r["elapsed"], a[0] or "", a[1] or "", a[2] or "", a[3] or ""] + [x or "" for x in a])
        print("wrote %s" % args.out)
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"break": ["0x%08x" % b for b in breaks], "context": context,
                       "stops": total, "pairs": len(rows), "rows": rows}, fh, indent=1)
    print("%d stop(s), %d distinct argument tuple(s), control %s"
          % (total, len(rows), "fired" if control is not None and control not in armed else "not armed"))
    gdb.close()
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main())
