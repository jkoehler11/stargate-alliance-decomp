#!/usr/bin/env python3
"""Sample EIP over a live boot and say which *named functions* the guest executes (PLAN 7.x).

`smoke.py` answers "is the guest running game code" with ten samples and a yes/no. This answers the next
question — *which* code — by sampling densely and mapping every EIP into `symbols/xbox_functions.csv`. It is
the cheap end of runtime pairing: no breakpoints, no debugger, just the monitor's register read.

    python3 tools/xemu/eip-functions.py --iso <disc image> \\
        --bios ~/nfs/sg1-dump/bios --hdd ~/nfs/sg1-dump/bios/xbox_hdd.qcow2 \\
        --out ~/sg1/work/eip-run --seconds 150 --samples 200 --interval 0.25

Prints the hit distribution by function and flags named targets that were reached. Nothing is committed:
the samples describe one boot on one machine.

**A run records the disc it booted, because that is the one column two runs have to share.** The sampler and the
driver disagreed for two sessions about one build; the sampler's idle sets had all booted a *different image*
(measured 2026-11-28: 1,600 samples at one address, all from `sg1-dead2.iso`/`sg1-ins.iso`, while the three runs on
the image that plays read 1,740 samples of user code). `out/run.json` now carries the disc's size and sha256, the HDD,
the EEPROM, the base path xemu actually used and the TOML digest, so a reader can ask whether two runs measured the
same thing.
"""

import argparse
import collections
import csv
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "xemu"))

_spec = importlib.util.spec_from_file_location("smoke", os.path.join(ROOT, "tools", "xemu", "smoke.py"))
smoke = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(smoke)

EIP_RE = re.compile(r"EIP=([0-9a-fA-F]{8})")


def load_functions():
    rows = [(int(r["address"], 16), int(r["size"]), r["name"])
            for r in csv.DictReader(open(os.path.join(ROOT, "symbols", "xbox_functions.csv")))]
    rows.sort()
    return rows


def load_vpad():
    spec = importlib.util.spec_from_file_location("vpad", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                      "vpad.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def containing(rows, va):
    best = None
    for addr, size, name in rows:
        if addr > va:
            break
        if addr <= va < addr + size and (best is None or size < best[1]):
            best = (addr, size, name)
    return best


def identity(path):
    """Size and sha256 of a file -- for a disc, the identity two runs have to agree on before their numbers compare."""
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return {"path": path, "size": size, "sha256": h.hexdigest()}


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def prepare(out, iso, hdd, mcpx, flash, pad_guid=None, pad_mapping=None, eeprom=None):
    """Write the run's own TOML plus the environment that makes it the only configuration in force.

    xemu merges `$XDG_DATA_HOME/xemu/xemu/xemu.toml` *over* `-config_path` (drive.py measured the consequence: the
    run's TOML asked for the virtual pad on port 1 and xemu came back with the desktop's physical pad there instead).
    Without a private base path, `--vpad`'s binding is overridden, every tap this tool sends is a no-op, and the
    samples describe a configuration the command line does not name. SDL's mapping has to be handed in for the same
    reason drive.py hands it in: an unmapped device is a pad nobody can press.
    """
    os.makedirs(out, exist_ok=True)
    toml = os.path.join(out, "xemu.toml")
    xdg = os.path.join(out, "xdg")
    os.makedirs(os.path.join(xdg, "xemu", "xemu"), exist_ok=True)
    with open(toml, "w") as f:
        f.write("[general]\nshow_welcome = false\n[sys]\nmem_limit = '128'\n")
        f.write("[input]\nbackground_input_capture = true\n")
        if pad_guid:
            f.write("auto_bind = false\ngamepad_mappings = [\n    { gamepad_id = '%s'}\n    ]\n" % pad_guid)
            f.write("[input.bindings]\nport1_driver = 'usb-xbox-gamepad'\nport1 = '%s'\n" % pad_guid)
        f.write("[sys.files]\n")
        f.write("bootrom_path = '%s'\nflashrom_path = '%s'\n" % (mcpx, flash))
        if eeprom:
            f.write("eeprom_path = '%s'\n" % eeprom)
        f.write("hdd_path = '%s'\ndvd_path = '%s'\n" % (hdd, iso))
    with open(toml) as fh:
        text = fh.read()
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1", XDG_DATA_HOME=xdg)
    if pad_mapping:
        env["SDL_GAMECONTROLLERCONFIG"] = pad_mapping
        env["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
    record = {
        "disc": identity(iso),
        "hdd": identity(hdd),
        "eeprom_md5": md5(eeprom) if eeprom else None,
        "base_path": os.path.join(xdg, "xemu", "xemu"),
        "toml": toml,
        "toml_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "pad_guid": pad_guid,
        "xdg_data_home": env["XDG_DATA_HOME"],
    }
    return toml, env, record


def check():
    """Dump-free self-test: the isolation, the rendering and the identity record, on a throwaway tree."""
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="eipcheck-")
    try:
        probe = os.path.join(tmp, "probe.bin")
        with open(probe, "wb") as fh:
            fh.write(b"test")
        got = identity(probe)
        problems = []
        if got["size"] != 4 or got["sha256"] != hashlib.sha256(b"test").hexdigest():
            problems.append("identity() on a 4-byte file answered %r" % (got,))
        iso = os.path.join(tmp, "game.iso")
        hdd = os.path.join(tmp, "hdd.qcow2")
        for path in (iso, hdd):
            with open(path, "wb") as fh:
                fh.write(b"\0" * 8)
        out = os.path.join(tmp, "run")
        toml, env, record = prepare(out, iso, hdd, "/bios/mcpx_1.0.bin",
                                    "/bios/bios_debug.bin", pad_guid="00ff", pad_mapping="00ff,SG1 virtual pad,a:b0",
                                    eeprom=probe)
        if not env["XDG_DATA_HOME"].startswith(out + os.sep):
            problems.append("XDG_DATA_HOME is %r, not under the run's out dir" % env["XDG_DATA_HOME"])
        if not os.path.isdir(record["base_path"]):
            problems.append("the private base path %r was not created" % record["base_path"])
        with open(toml) as fh:
            text = fh.read()
        for want in ("dvd_path = '%s'" % iso, "hdd_path = '%s'" % hdd, "port1 = '00ff'",
                     "eeprom_path = '%s'" % probe):
            if want not in text:
                problems.append("the TOML does not carry %r" % want)
        if env.get("SDL_GAMECONTROLLERCONFIG") != "00ff,SG1 virtual pad,a:b0":
            problems.append("the pad mapping is not in the child's environment")
        json.dumps(record)                      # the record has to be writable as JSON
        if problems:
            for p in problems:
                print("FAIL eip-functions: %s" % p)
            return 1
        print("ok: private base path, TOML and identity record (disc size+sha256) render without a dump")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="run the dump-free self-test (isolation, TOML, identity record) and exit")
    ap.add_argument("--tap-at", action="append", default=[], metavar="SECS:BUTTON",
                    help="press a pad button this many seconds into sampling (implies --vpad); the game idles at the "
                         "title until something presses it, so a sample with no tap measures the wait")
    ap.add_argument("--vpad", action="store_true",
                    help="create the virtual pad before xemu starts; without a controller this game never leaves idle")
    ap.add_argument("--iso")
    ap.add_argument("--dvd-dir", action="store_true")
    ap.add_argument("--bios")
    ap.add_argument("--hdd")
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=int, default=150)
    ap.add_argument("--samples", type=int, default=200)
    ap.add_argument("--interval", type=float, default=0.25)
    ap.add_argument("--eeprom", default=None,
                    help="EEPROM image to copy into the run (default: the shared profile image when it exists); "
                         "drive.py copies one for the same reason -- the run's own copy is what it booted")
    ap.add_argument("--watch", action="append", default=[],
                    help="symbol name to report explicitly (repeatable)")
    ap.add_argument("--xemu", default=os.environ.get("XEMU", smoke.DEFAULT_XEMU))
    args = ap.parse_args()
    if args.check:
        return check()
    missing = [n for n in ("iso", "bios", "hdd", "out") if not getattr(args, n)]
    if missing:
        raise SystemExit("need --%s (or --check for the dump-free self-test)" % ", --".join(missing))

    mcpx = next((os.path.join(args.bios, f) for f in sorted(os.listdir(args.bios))
                 if f.lower().startswith("mcpx")), None)
    flash = next((os.path.join(args.bios, f) for f in sorted(os.listdir(args.bios))
                  if f.lower().endswith(".bin") and "debug" in f.lower()), None)
    if not mcpx or not flash or not os.path.isfile(args.hdd):
        raise SystemExit("need mcpx*.bin, a debug flash and an HDD image in %s" % args.bios)

    os.makedirs(args.out, exist_ok=True)
    sock_path = os.path.join(args.out, "qmp.sock")
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    # A controller is not optional for this game: without one it sits in the kernel's idle loop, and every sample comes
    # back as `0x8001d1ea` with `HLT=1` -- which reads exactly like a crashed guest. drive.py creates the pad for the
    # same reason; the sampler has to as well or its numbers cannot be compared with a driver run.
    taps = []
    for spec in args.tap_at:
        secs, _, button = spec.partition(":")
        try:
            taps.append((float(secs), button))
        except ValueError:
            raise SystemExit("--tap-at wants SECS:BUTTON, got %r" % spec)
    taps.sort()
    if taps:
        args.vpad = True          # a tap without a pad is a no-op, and a no-op tap is how a run measures the wait

    pad = None
    pad_guid = None
    pad_mapping = None
    if args.vpad:
        module = load_vpad()
        pad = module.Pad(settle=1.5)
        pad_guid = module.GUID
        pad_mapping = getattr(module, "SDL_MAPPING", None)
        print("pad: created before the emulator starts, so SDL sees it at init")

    eeprom = args.eeprom
    if eeprom is None:
        shared = os.path.join(os.path.expanduser("~/.local/share/xemu/xemu"), "eeprom.bin")
        eeprom = shared if os.path.exists(shared) else None
    if eeprom:
        local = os.path.join(args.out, "eeprom.bin")
        if os.path.abspath(eeprom) != os.path.abspath(local):
            with open(eeprom, "rb") as src, open(local, "wb") as dst:
                dst.write(src.read())
        eeprom = local

    toml, env, record = prepare(args.out, args.iso, args.hdd, mcpx, flash,
                                pad_guid=pad_guid, pad_mapping=pad_mapping, eeprom=eeprom)
    argv = [args.xemu, "-config_path", toml,
            "-serial", "file:" + os.path.join(args.out, "serial.log"),
            "-qmp", "unix:%s,server,nowait" % sock_path]
    record["argv"] = argv
    record["base_path_inherited"] = os.environ.get("XDG_DATA_HOME")
    with open(os.path.join(args.out, "run.json"), "w") as fh:
        json.dump(record, fh, indent=1)
    print("disc: %s (%d bytes, sha256 %s)" % (os.path.basename(args.iso), record["disc"]["size"],
                                              record["disc"]["sha256"][:12]))
    print("config: private base path %s (inherited %r)" % (record["base_path"], record["base_path_inherited"]))
    with open(os.path.join(args.out, "launch.txt"), "w") as fh:
        fh.write(" ".join(argv) + "\n")
        fh.write("XDG_DATA_HOME=%s\n" % env["XDG_DATA_HOME"])
        if "SDL_GAMECONTROLLERCONFIG" in env:
            fh.write("SDL_GAMECONTROLLERCONFIG=%s\n" % env["SDL_GAMECONTROLLERCONFIG"])

    log = open(os.path.join(args.out, "xemu.log"), "wb")
    print("booting: %s (sampling %d x %.2fs after %ds)" % (args.iso, args.samples, args.interval, args.seconds))
    proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env,
                            start_new_session=True)
    eips = []
    try:
        sock = smoke.qmp_connect(sock_path, time.time() + 60)
        if not sock:
            print("FAIL: no QMP socket")
            return 3
        cmd = smoke.qmp_session(sock)
        time.sleep(args.seconds)
        started = time.time()
        for _ in range(args.samples):
            now = time.time() - started
            while taps and now >= taps[0][0]:
                _when, button = taps.pop(0)
                if pad is not None:
                    pad.tap(button, 0.15)
                print("   tap %s at %.1fs into sampling" % (button, now))
            regs = cmd("human-monitor-command", {"command-line": "info registers"}).get("return", "")
            m = EIP_RE.search(regs)
            if m:
                eips.append(int(m.group(1), 16))
            time.sleep(args.interval)
    finally:
        # The AppImage spawns AppRun -> qemu-system as children; terminating only the wrapper leaks a
        # qemu that keeps the HDD image locked and makes every later boot fail "Failed to get write lock".
        if pad is not None:
            pad.close()
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(os.getpgid(proc.pid), sig)
            except ProcessLookupError:
                break
            try:
                proc.wait(10)
                break
            except subprocess.TimeoutExpired:
                continue
        log.close()

    rows = load_functions()
    named = collections.Counter()
    unknown = 0
    for e in eips:
        hit = containing(rows, e)
        if hit:
            named[hit[2]] += 1
        else:
            unknown += 1
    print("samples: %d (%d distinct EIP), inside a named function: %d, outside any: %d"
          % (len(eips), len(set(eips)), len(eips) - unknown, unknown))
    for name, n in named.most_common(12):
        print("   %-46s %3d (%4.1f%%)" % (name, n, 100.0 * n / max(1, len(eips))))
    for want in args.watch:
        got = named.get(want, 0)
        print("%s %s: %d sample(s)" % ("HIT " if got else "MISS", want, got))
    open(os.path.join(args.out, "eips.txt"), "w").write("\n".join("%#010x" % e for e in eips) + "\n")
    record["samples"] = len(eips)
    record["distinct"] = len(set(eips))
    record["in_kernel"] = sum(1 for e in eips if e >= 0x80000000)
    record["named"] = dict(named)
    with open(os.path.join(args.out, "run.json"), "w") as fh:
        json.dump(record, fh, indent=1)
    return 0 if named else 2


if __name__ == "__main__":
    sys.exit(main())
