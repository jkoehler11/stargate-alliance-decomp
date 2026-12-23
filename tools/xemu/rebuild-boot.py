#!/usr/bin/env python3
"""Boot a disc that carries this project's own packages and load maps from it (PLAN 6.4).

`tools/build.sh` ends with a `System/` directory. This tool puts those packages on a copy of the shipped disc image,
boots it once for each map, walks the in-game map list to the map and loads it. Each boot has its own headless display
(`gamescope`), its own virtual pad and its own overlay of the HDD image, so several can run at once and nothing appears
on the desktop. The base image, the HDD image and the EEPROM are only read.

    python3 tools/xemu/rebuild-boot.py --iso sg1.iso --system build/rebuild/<UTC>/workdir/System --bios DIR \\
        --hdd hdd.qcow2 --eeprom eeprom.bin --work DIR [--maps 10-70] [--jobs 3] [-o inventory]
    python3 tools/xemu/rebuild-boot.py --check      # the committed rows and the image patcher, no dump

A map passes when the list and the map repaint, the map's frame is neither the BIOS screen nor the main menu, the guest
runs code outside the kernel's idle loop, and the guest's memory holds the level of **that** map (`loaded-map.py`). A dead
guest keeps its last frame, so the samples of `EIP` matter. The list sometimes takes one press for two, so a repaint
says that a map loaded and not which one.
"""
import argparse
import csv
import importlib.util
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CSV = os.path.join(ROOT, "inventory", "rebuild_boot.csv")
LOADS = os.path.join(ROOT, "inventory", "map_loads.csv")
FIELDS = ["index", "name", "result", "attempts", "detail"]
SECTOR = 2048
PAD_HOLD = 0.2              # seconds; the list repeats a held button, and 0.35 s moved it twice on a busy machine
MAGIC = b"MICROSOFT*XBOX*MEDIA"
IDLE = "0x8001d1ea"         # where a guest that faulted stays (docs/L1_READINESS.md)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


loaded_map = load("loaded_map", os.path.join(HERE, "loaded-map.py"))


def find_entry(fh, path):
    """`(position of the directory entry, sector, size)` of a file in an XISO."""
    fh.seek(32 * SECTOR)
    volume = fh.read(SECTOR)
    if volume[:20] != MAGIC:
        raise ValueError("not an XISO")
    sector, size = struct.unpack_from("<2I", volume, 20)
    where = None
    for part in path.split("/"):
        table = sector * SECTOR
        fh.seek(table)
        data = fh.read(size)
        at = 0
        while True:
            left, right, sector, size, _attr, n = struct.unpack_from("<HHIIBB", data, at)
            name = data[at + 14:at + 14 + n].decode("latin-1").upper()
            if name == part.upper():
                where = table + at
                break
            step = left if part.upper() < name else right
            if step in (0, 0xFFFF):
                raise ValueError("the image has no %s" % path)
            at = step * 4
    return where, sector, size


def read_file(fh, path):
    _where, sector, size = find_entry(fh, path)
    fh.seek(sector * SECTOR)
    return fh.read(size)


def replace(fh, path, data):
    """Put `data` in the image as `path`; a file that needs more sectors than it had goes to the end."""
    where, sector, size = find_entry(fh, path)
    need, have = -(-len(data) // SECTOR), -(-size // SECTOR)
    if need > have:
        end = fh.seek(0, os.SEEK_END)
        sector = -(-end // SECTOR)
    fh.seek(sector * SECTOR)
    fh.write(data + bytes(-len(data) % SECTOR))
    fh.seek(where + 4)
    fh.write(struct.pack("<2I", sector, len(data)))
    if read_file(fh, path) != data:
        raise ValueError("%s does not read back from the image" % path)


def build_disc(base, system, out, assets=None):
    """Copy `base` and swap in every package that differs: the `.u` files of `system`, and every file under `assets`, which
    has the game's directories (`texture-import.py --out`). Returns the names swapped."""
    files = []
    if system:
        files += [("System/" + n, os.path.join(system, n)) for n in sorted(os.listdir(system)) if n.lower().endswith(".u")]
    for root, _dirs, names in os.walk(assets or ""):
        files += [(os.path.relpath(os.path.join(root, n), assets), os.path.join(root, n)) for n in sorted(names)]
    shutil.copyfile(base, out)
    changed = []
    with open(out, "r+b") as fh:
        for name, path in files:
            with open(path, "rb") as src:
                data = src.read()
            if read_file(fh, name) != data:
                replace(fh, name, data)
                changed.append(os.path.basename(name))
    return changed


def steps(index, ram):
    out = ["shot=00-title", "pad=a", "wait=8", "shot=01-list"]
    out += ["pad=down", "wait=1"] * index + ["shot=01b-pick"]
    out += ["pad=a", "wait=60", "shot=02-map", "cpu=8", "ram=" + ram]
    return ["--step=" + s for s in out]


def judge(log, out, name):
    """`""` when the map `name` loaded, else what is wrong with the run."""
    if re.search(r"shot 01-list .* FAIL", log):
        return "the map list did not open"
    if "shot 02-map" not in log:
        lines = [x for x in log.splitlines() if x.startswith("FAIL")]
        return lines[0][:80] if lines else "the run stopped early"
    dead = re.findall(r"shot (\S+) differing pixels: \d+ \(threshold \d+\) FAIL", log)
    if dead:
        return "no repaint at " + "+".join(dead)
    samples = re.findall(r"eip samples, \d+ in kernel: (.*)", log)
    if not samples or set(samples[-1].split()) == {IDLE}:
        return "the guest is halted"
    title, frame = os.path.join(out, "00-title.png"), os.path.join(out, "02-map.png")
    halt = subprocess.run([sys.executable, os.path.join(HERE, "guest-halt.py"), frame], capture_output=True)
    if halt.returncode != 2:
        return "BIOS screen" if halt.returncode == 0 else "the frame could not be read"
    same = subprocess.run([sys.executable, os.path.join(HERE, "frame-diff.py"), title, frame], capture_output=True)
    if same.returncode:
        return "main menu" if same.returncode == 2 else "the frame could not be compared"
    try:
        found = loaded_map.loaded(os.path.join(out, "ram.bin"))
    except (OSError, struct.error) as why:
        return "the loaded map could not be read (%s)" % str(why)[:40]
    return "" if name in found else "another map: " + "+".join(found or ["none"])


def kill_tree(root):
    """End a boot that hangs: the process and everything it started, and nothing else."""
    parents = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/stat" % pid) as fh:
                parents[int(pid)] = int(fh.read().rpartition(")")[2].split()[1])
        except OSError:
            continue
    tree = [root]
    for pid in tree:
        tree += [child for child, parent in parents.items() if parent == pid]
    for pid in reversed(tree):
        try:
            os.kill(pid, 9)
        except OSError:
            continue


def boot(args, disc, index, pad, name):
    out = os.path.join(args.work, "map-%02d" % index)
    why = ""
    for attempt in range(1, args.retries + 1):
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        hdd = os.path.join(out, "hdd.qcow2")
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-b", os.path.abspath(args.hdd), "-F", "qcow2", hdd],
                       check=True)
        cmd = ["gamescope", "--backend", "headless", "-W", "1280", "-H", "960", "--",
               sys.executable, os.path.join(HERE, "drive.py"), "--iso=" + disc, "--bios=" + args.bios, "--hdd=" + hdd,
               "--eeprom=" + args.eeprom, "--out=" + out, "--seconds=%d" % args.boot, "--vpad", "--pad-hold=%s" % PAD_HOLD,
               "--soft-shots"] + steps(index, os.path.join(out, "ram.bin"))
        with open(os.path.join(out, "run.log"), "w") as log:
            proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, SG1_VPAD=str(pad)))
            limit = time.time() + args.boot + 4 * index + 300
            while proc.poll() is None:
                time.sleep(2)
                with open(log.name, errors="replace") as fh:
                    unopened = re.search(r"shot 01-list .* FAIL", fh.read())
                if unopened or time.time() > limit:         # no list, no map: the next attempt is worth more
                    kill_tree(proc.pid)
                    proc.wait()
        with open(os.path.join(out, "run.log"), errors="replace") as log:
            why = judge(log.read(), out, name)
        for path in (hdd, os.path.join(out, "ram.bin")):
            if os.path.exists(path):
                os.unlink(path)
        shutil.rmtree(os.path.join(out, "xdg"), ignore_errors=True)
        if not why:
            return "PASS", attempt, ""
        print("   map %d, attempt %d: %s" % (index, attempt, why), flush=True)
        shutil.rmtree("%s-failed%d" % (out, attempt), ignore_errors=True)
        shutil.copytree(out, "%s-failed%d" % (out, attempt), ignore=shutil.ignore_patterns("*.sock"))
    return "FAIL", args.retries, why


def check():
    """A tiny image of our own, patched in place and at the end; then the committed rows."""
    def entry(left, right, sector, size, name):
        raw = struct.pack("<HHIIBB", left, right, sector, size, 0, len(name)) + name
        return raw + b"\xff" * (-len(raw) % 4)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "x.iso")
        image = bytearray(40 * SECTOR)
        image[32 * SECTOR:32 * SECTOR + 28] = MAGIC + struct.pack("<2I", 33, SECTOR)
        root = entry(0, 0, 34, SECTOR, b"System")
        image[33 * SECTOR:33 * SECTOR + len(root)] = root
        first = entry(0, 0, 35, 5, b"B.u")
        first = entry(len(first) // 4, 0, 35, 5, b"B.u")
        table = first + entry(0, 0, 36, 3, b"A.u")
        image[34 * SECTOR:34 * SECTOR + len(table)] = table
        image[35 * SECTOR:35 * SECTOR + 5] = b"bbbbb"
        image[36 * SECTOR:36 * SECTOR + 3] = b"aaa"
        with open(path, "wb") as fh:
            fh.write(image)
        with open(path, "r+b") as fh:
            replace(fh, "System/a.u", b"A" * 9)
            replace(fh, "System/B.u", b"B" * (SECTOR + 1))
        edits = os.path.join(tmp, "edits", "System")
        os.makedirs(edits)
        with open(os.path.join(edits, "A.u"), "wb") as fh:
            fh.write(b"A" * 9)
        again = path + ".2"
        if build_disc(path, None, again, os.path.dirname(edits)) != []:
            print("FAIL rebuild-boot: an unchanged package was swapped")
            return 1
        with open(path, "rb") as fh:
            got = read_file(fh, "System/A.u"), read_file(fh, "System/B.u"), find_entry(fh, "System/B.u")[1]
        if got != (b"A" * 9, b"B" * (SECTOR + 1), 40):
            print("FAIL rebuild-boot: the patched image does not read back")
            return 1
    print("ok   rebuild-boot: a file is replaced in place, a grown one moves to the end of the image")
    with open(CSV, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    with open(LOADS, newline="", encoding="utf-8") as fh:
        names = {r["index"]: r["name"] for r in csv.DictReader(fh)}
    bad = [r for r in rows if names.get(r["index"]) != r["name"] or r["result"] not in ("PASS", "FAIL")
           or (r["result"] == "PASS") == bool(r["detail"])]
    if bad or not rows:
        print("FAIL rebuild-boot: %s" % (bad[:2] or "no rows"))
        return 1
    print("ok   rebuild-boot: %d of %d maps loaded from a disc with rebuilt packages"
          % (sum(r["result"] == "PASS" for r in rows), len(rows)))
    return 0


def merge(path, row):
    """Write one row, and keep the rows of the other maps: a run that is stopped goes on where it was."""
    rows = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as fh:
            rows = {int(r["index"]): r for r in csv.DictReader(fh)}
    rows[int(row["index"])] = row
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[i] for i in sorted(rows))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name, text in (("iso", "the image of the shipped disc"), ("system", "the rebuilt System directory"),
                       ("assets", "a directory of edited asset packages, laid out like the game"),
                       ("bios", "directory with mcpx*.bin and a debug flash"), ("hdd", "HDD image (qcow2)"),
                       ("eeprom", "EEPROM with a profile, so Continue opens the map list"), ("work", "scratch directory")):
        ap.add_argument("--" + name, help=text)
    ap.add_argument("--maps", default="10", help="map list indices, e.g. 10 or 10-70 or 10,31 (inventory/map_loads.csv)")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--boot", type=int, default=90, help="seconds to the title")
    ap.add_argument("--retries", type=int, default=4)
    ap.add_argument("-o", "--out", default=None, help="directory for rebuild_boot.csv; rows of other maps stay")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    missing = [n for n in ("iso", "bios", "hdd", "eeprom", "work") if not getattr(args, n)]
    if missing:
        ap.error("missing --" + ", --".join(missing))
    if not (args.system or args.assets):
        ap.error("--system, --assets or both")
    maps = []
    for part in args.maps.split(","):
        low, _dash, high = part.partition("-")
        maps += range(int(low), int(high or low) + 1)
    with open(LOADS, newline="", encoding="utf-8") as fh:
        names = {int(r["index"]): r["name"] for r in csv.DictReader(fh)}
    args.work = os.path.abspath(args.work)
    os.makedirs(args.work, exist_ok=True)
    disc = os.path.join(args.work, "rebuilt.iso")
    changed = build_disc(args.iso, args.system, disc, args.assets)
    print("disc: %d package(s) differ from the shipped ones: %s" % (len(changed), ", ".join(changed)), flush=True)
    pads = list(range(2, 2 + args.jobs))        # 1 is drive.py's own default

    def one(index):
        pad = pads.pop()
        try:
            result, attempts, why = boot(args, disc, index, pad, names[index])
        finally:
            pads.append(pad)
        print("%2d %-14s %s after %d attempt(s) %s" % (index, names[index], result, attempts, why), flush=True)
        row = dict(zip(FIELDS, (index, names[index], result, attempts, why)))
        if args.out:
            with lock:
                merge(os.path.join(args.out, "rebuild_boot.csv"), row)
        return row

    lock = threading.Lock()
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(one, maps))
    os.unlink(disc)
    passed = sum(r["result"] == "PASS" for r in rows)
    print("%d of %d maps loaded" % (passed, len(rows)))
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
