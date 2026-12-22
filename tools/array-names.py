#!/usr/bin/env python3
"""Methods of `TArray<T>`, named by what the code does when it runs (docs/NATIVE_NOTES.md, PLAN 4.8).

The compiler made one copy of each array method for each element type. Most copies have no name or only the label of the file their
assert names, `Core_UnTemplate`. The element size and the element's destructor are all that differs.

Each function runs in an emulator on arrays filled with random numbers. The allocator, the archive and every other function of the image
are replaced by recorders. A function gets the name of a method only when results, memory and calls are exactly those of the method, on
every array tried. The size is the one the code gives the allocator, and it must also fit the addresses the code uses.

Names are `TArray_<element>_<method>`. The element is `FString` when its destructor is FString's, or the class its destructor is named
after, or a type two clients of UT2004 agree on (inferred). Otherwise it is `Size<bytes>`, and several types of that size share the name: their code does the same.

Generating needs the `unicorn` package; the checks do not.

    array-names.py --xbe DUMP/default.xbe --write-doc [--apply]
    array-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import bisect
import collections
import importlib.util
import multiprocessing
import os
import random
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import source_labels  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn = _load("renderer_names", "renderer-names.py")
lv = rn.lv
OUT = os.path.join(lv.ROOT, "inventory", "array_names.csv")
DOC = os.path.join(lv.ROOT, "docs", "NATIVE_NOTES.md")
MARK = ("<!-- generated:array-names -->", "<!-- /generated:array-names -->")
COLUMNS = ["address", "size", "method", "element_size", "element_call", "name", "verdict"]
TAG = "run in an emulator it does what the method of TArray does"
NAMED, RIGHT, WRONG = "named", "control: right", "control: wrong"
TEMPLATE = re.compile(r"T(?:Array|Map)_\w+?_(Add|AddZeroed|Empty|Remove|dtor|new|AddItem|AddUniqueItem|Serialize|Assign|copy_ctor)$")
FSTRING_DTOR = 0x1B310
CLIENTS = os.path.join(lv.ROOT, "inventory", "linux_names.csv")
CLIENT = re.compile(r"TArray<(\w+\*?)>::(\S+) \(")
DOES = {"Add": "adds N elements", "AddZeroed": "adds N elements of zeros", "FArray_Add": "the same with the size as an argument", "AddItem": "adds a copy of one element",
        "AddUniqueItem": "the same unless the array has it",
        "new": "`operator new` that adds an element", "Empty": "destroys all elements and makes room for N", "Remove": "destroys and removes N elements at I",
        "dtor": "the destructor", "TMap_dtor": "the destructor of a `TMap`: the hash table, then the array of pairs", "Assign": "`operator=`", "copy_ctor": "the copy constructor", "Serialize": "`operator<<`, both ways"}
TEXT = (0x11000, 0x34D000)
REALLOC, REMOVE, ASSERT, INDEX = "FArray_Realloc", "FArray_Remove", "appAssertFailed", 0x637E0  # INDEX: operator<<(FArchive&, FCompactIndex&)
GMALLOC, FREE = 0x5BF510, 8
LONGEST = 700
ARENA, STACK, STUBS = 0x1000000, 0x2000000, 0x3000000
ME, OTHER_ARRAY, AR, ITEM, POOL = ARENA, ARENA + 0x100, ARENA + 0x200, ARENA + 0x400, ARENA + 0x1000
SPAN = 0x20000


class Machine:
    def __init__(self, xbe, functions, pops):
        import unicorn
        from unicorn import x86_const as reg
        self.reg, self.unicorn, self.functions, self.pops = reg, unicorn, functions, pops
        self.uc = uc = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        low, high = 0x10000, 0x800000
        uc.mem_map(0, 0x1000)
        uc.mem_map(low, high - low)
        for s in xbe.sections:
            if s.fsize and low <= s.va < high:
                uc.mem_write(s.va, xbe.read_va(s.va, min(s.fsize, s.vsize, high - s.va)))
        for base in (ARENA, STACK, STUBS):
            uc.mem_map(base, SPAN)
        self.code = {va: bytes(uc.mem_read(va, 3)) for va in functions}
        self.live = set()
        for va in functions:
            self.shut(va)
        # GMalloc and the archive are objects whose methods are recorders: STUBS + 0x100 * object + 0x10 * slot
        for k, pop in {FREE // 4: 4, 1: 8, 5: 8}.items():
            for o in (0, 1):
                uc.mem_write(STUBS + 0x1000 * o + 0x10 * k, b"\xc2" + struct.pack("<H", pop))
        for o, at in ((0, STUBS + 0x8000), (1, STUBS + 0x8800)):
            uc.mem_write(at, struct.pack("<I", at + 0x10) + b"\0" * 12 + b"".join(struct.pack("<I", STUBS + 0x1000 * o + 0x10 * k) for k in range(32)))
        uc.mem_write(GMALLOC, struct.pack("<I", STUBS + 0x8000))
        uc.hook_add(unicorn.UC_HOOK_BLOCK, self.enter)
        for begin, end in ((low, high), (STUBS, STUBS + SPAN), (0x10, 0x1000)):
            uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, self.stray, begin=begin, end=end - 1)
        self.damage, self.length = {}, 12
        self.special = {va: n for va, (n, _s) in functions.items() if n in (REALLOC, REMOVE, ASSERT)}
        self.special[INDEX] = "index"

    def wipe(self):
        """The same memory before every trial, so that no trial depends on the one before."""
        for base in (ARENA, STACK):
            self.uc.mem_write(base, b"\xee" * SPAN)

    def shut(self, va):
        if self.functions[va][1] >= 3 and va in self.pops:
            self.patch(va, b"\xc2" + struct.pack("<H", self.pops[va]))

    def open(self, va):
        self.patch(va, self.code[va])

    def patch(self, va, code):
        self.uc.mem_write(va, code)
        self.uc.ctl_remove_cache(va, va + 16)  # the emulator keeps translated code

    def word(self, at):
        return struct.unpack("<I", bytes(self.uc.mem_read(at, 4)))[0]

    def words(self, at, *values):
        self.uc.mem_write(at, struct.pack("<%dI" % len(values), *(v & 0xFFFFFFFF for v in values)))

    def stray(self, uc, _access, address, _size, _value, _user):
        self.damage.setdefault(address, bytes(uc.mem_read(address, 16)))  # the hook runs before the write
        self.broken = "writes a global"
        uc.emu_stop()

    def enter(self, uc, address, _size, _user):
        if address == self.entry:
            return
        if address in self.live:
            # A method runs for real on the arrays of the trial only. On an element that is an array itself it is one more recorded call.
            sp, this = uc.reg_read(self.reg.UC_X86_REG_ESP), uc.reg_read(self.reg.UC_X86_REG_ECX)
            a = struct.unpack("<2I", bytes(uc.mem_read(sp + 4, 8)))
            if this not in (ME, OTHER_ARRAY) and ME not in a and OTHER_ARRAY not in a:
                self.log.append(("call", address, this, *a))
                self.skip = address
                uc.emu_stop()
            return
        if STUBS <= address < STUBS + 0x2000:
            name = "ar" if address >= STUBS + 0x1000 else "malloc"
            slot = (address & 0xFFF) >> 4
        elif address in self.functions:
            name, slot = self.special.get(address, "call"), address
        else:
            return
        sp = uc.reg_read(self.reg.UC_X86_REG_ESP)
        a = struct.unpack("<3I", bytes(uc.mem_read(sp + 4, 12)))
        this = uc.reg_read(self.reg.UC_X86_REG_ECX)
        if name == ASSERT or (name == "malloc" and slot != FREE // 4) or (name == "call" and address not in self.pops):
            self.broken = "asserts" if name == ASSERT else "calls something else"
            uc.emu_stop()
        elif name == REALLOC:
            self.log.append((name, this, a[0]))
            data, room = self.word(this), self.word(this + 8) * a[0]
            if room > 0x4000 or self.fresh + room > ARENA + SPAN:
                self.broken = "too much memory"
                uc.emu_stop()
                return
            old = bytes(uc.mem_read(data, room)) if ARENA <= data < ARENA + SPAN - room else b""
            uc.mem_write(self.fresh, old or b"\xdd" * room)
            self.words(this, self.fresh if room else 0)
            self.fresh += room + 64
        elif name == REMOVE:
            i, n, size = a
            data, count = self.word(this), self.word(this + 4)
            self.log.append((name, this, i, n, size))
            if i + n > count or count * size > 0x4000 or (count and not ARENA <= data < ARENA + SPAN - count * size):
                self.broken = "removes too much"
                uc.emu_stop()
                return
            if count:
                uc.mem_write(data + i * size, bytes(uc.mem_read(data + (i + n) * size, (count - i - n) * size)))
            self.words(this + 4, count - n)
        elif name == "index":
            self.log.append((name, a[0], a[1]))
            if self.loading is not None:
                self.words(a[1], self.loading)
        elif name == "malloc":
            self.log.append(("free", a[0]))
        elif name == "ar":
            self.log.append(("ar", slot, a[0], a[1]))
        else:
            self.log.append(("call", address, this, a[0], a[1]))
            uc.reg_write(self.reg.UC_X86_REG_EAX, this)

    def run(self, entry, this, *args, loading=None):
        """(eax, bytes the callee popped) or None when the run broke off."""
        reg, uc = self.reg, self.uc
        self.entry, self.log, self.broken, self.loading, self.fresh = entry, [], "", loading, POOL + 0x8000
        sp = STACK + SPAN - 0x400
        behind = [(at, bytes(uc.mem_read(at, 0xF0))) for at in (ME + self.length, OTHER_ARRAY + 12)]
        self.words(sp, STUBS + 0x9F00, *(args + (0x7777777,) * (6 - len(args))))
        uc.reg_write(reg.UC_X86_REG_EFLAGS, 2)
        for r in (reg.UC_X86_REG_EAX, reg.UC_X86_REG_EDX, reg.UC_X86_REG_EBX, reg.UC_X86_REG_ESI, reg.UC_X86_REG_EDI, reg.UC_X86_REG_EBP):
            uc.reg_write(r, 0x66600000)
        uc.reg_write(reg.UC_X86_REG_ESP, sp)
        uc.reg_write(reg.UC_X86_REG_ECX, this)
        try:
            while True:
                self.skip = 0
                uc.emu_start(entry, STUBS + 0x9F00, count=20000)
                if not self.skip:
                    break
                top = uc.reg_read(reg.UC_X86_REG_ESP)
                entry = self.word(top)
                uc.reg_write(reg.UC_X86_REG_ESP, top + 4 + self.pops.get(self.skip, 0))
                uc.reg_write(reg.UC_X86_REG_EAX, uc.reg_read(reg.UC_X86_REG_ECX))
        except self.unicorn.UcError:
            self.broken = "faults"
        for at, was in reversed(self.damage.items()):
            uc.mem_write(at, was)
        self.damage.clear()
        uc.mem_write(0, b"\0" * 16)
        if self.broken or uc.reg_read(reg.UC_X86_REG_EIP) != STUBS + 0x9F00:
            return None
        if any(bytes(uc.mem_read(at, 0xF0)) != was for at, was in behind):  # a larger object that starts with an array
            return None
        return uc.reg_read(reg.UC_X86_REG_EAX), uc.reg_read(reg.UC_X86_REG_ESP) - sp - 4

    def array(self, at, rng, count, room, data=POOL):
        self.uc.mem_write(data, rng.randbytes(0x2000))
        self.words(at, data if room else 0, count, room)

    def state(self, at=ME):
        return tuple(self.word(at + 4 * i) for i in range(3))


# -- the methods ---------------------------------------------------------------
# Each returns (element size, element function or 0) when one run fits the method, else None.
def growth(count):
    return count + 3 * count // 8 + 4


def size_of(log):
    """The one element size the allocator is given in a run."""
    sizes = {e[2] for e in log if e[0] == REALLOC} | {e[4] for e in log if e[0] == REMOVE}
    return sizes.pop() if len(sizes) == 1 else 0


def destroyed(log, data, first, count, size):
    """The function called once on each element in order; 0 if none is called; None if anything else is."""
    calls = [e for e in log if e[0] == "call"]
    if not calls:
        return 0
    if len({e[1] for e in calls}) == 1 and [e[2] for e in calls] == [data + size * (first + i) for i in range(count)]:
        return calls[0][1]
    return None


def add(m, va, rng, count):
    room, n = count + 9 * m.turn, rng.randrange(1, 5)
    m.array(ME, rng, count, room)
    got, size = m.run(va, ME, n), 0
    if got != (count, 4) or m.word(ME + 4) != count + n:
        return None
    grew = count + n > room
    size = size_of(m.log)
    if len(m.log) != grew or (grew and (not size or m.word(ME + 8) != growth(count + n))):
        return None
    zeroed = grew and bytes(m.uc.mem_read(m.word(ME) + size * count, size * n)) == b"\0" * (size * n)
    return (size, 0, "AddZeroed" if zeroed else "Add") if grew else (0, 0, "")


def add_any(m, va, rng, count):
    """FArray's own Add: the size is an argument."""
    room, n, size = count + 9 * m.turn, rng.randrange(1, 5), rng.randrange(1, 60)
    m.array(ME, rng, count, room)
    got = m.run(va, ME, n, size)
    if got != (count, 8) or m.word(ME + 4) != count + n or m.log != ([(REALLOC, ME, size)] if count + n > room else []):
        return None
    return (1, 0, "") if m.word(ME + 8) == (growth(count + n) if m.log else room) else None


def empty(m, va, rng, count):
    slack = rng.randrange(0, 7)
    m.array(ME, rng, count, count + 2)
    got = m.run(va, ME, slack)
    size = got and size_of(m.log)
    if not size or got[1] != 4 or m.state()[1:] != (0, slack) or [e[0] for e in m.log].count(REALLOC) != 1 or m.log[-1][0] != REALLOC:
        return None
    call = destroyed(m.log, POOL, 0, count, size)
    return None if call is None or len(m.log) != 1 + (count if call else 0) else (size, call, "")


def remove(m, va, rng, count):
    first = rng.randrange(0, count + 1)
    n = rng.randrange(0, count - first + 1)
    m.array(ME, rng, count, count + 2)
    got = m.run(va, ME, first, n)
    size = got and size_of(m.log)
    if not size or got[1] != 8 or m.log[-1] != (REMOVE, ME, first, n, size):
        return None
    call = destroyed(m.log, POOL, first, n, size)
    return None if call is None or len(m.log) != 1 + (n if call else 0) else (size, call, "")


def destroy(m, va, rng, count):
    m.array(ME, rng, count, count and count + 2)
    got = m.run(va, ME)
    size = got and size_of(m.log)
    if not size or got[1] != 0 or m.state() != (0, 0, 0):
        return None
    tail = [(REMOVE, ME, 0, count, size)] + ([("free", POOL)] if count else [])
    call = destroyed(m.log, POOL, 0, count, size)
    return None if call is None or m.log[-len(tail):] != tail or len(m.log) != len(tail) + (count if call else 0) else (size, call, "")


def destroy_map(m, va, rng, count):
    """TMap: an array of pairs, then the hash table and its size."""
    table = POOL + 0x2800
    m.array(ME, rng, count, count and count + 2)
    m.words(ME + 12, table, 8)
    m.length = 20
    got = m.run(va, ME)
    m.length = 12
    size = got and size_of(m.log)
    if not size or got[1] != 0 or m.state() != (0, 0, 0) or m.state(ME + 12)[:2] != (0, 0) or m.log[0] != ("free", table):
        return None
    tail = [(REMOVE, ME, 0, count, size)] + ([("free", POOL)] if count else [])
    call = destroyed(m.log, POOL, 0, count, size)
    return None if call is None or m.log[-len(tail):] != tail or len(m.log) != 1 + len(tail) + (count if call else 0) else (size, call, "")


def new(m, va, rng, count):
    room = count + 9 * m.turn
    m.array(ME, rng, count, room)
    got = m.run(va, 0x7777777, 0x7777777, ME)
    if not got or got[1] != 0 or m.word(ME + 4) != count + 1:
        return None
    grew = count + 1 > room
    size = size_of(m.log)
    if len(m.log) != grew:
        return None
    if grew:
        return (size, 0, "") if size and m.word(ME + 8) == growth(count + 1) and got[0] == m.word(ME) + size * count else None
    return (0, 0, "") if (got[0] - POOL) % max(count, 1) == 0 else None


def copies(m, log, target, source, count, size):
    """The function that copies each element, 0 for plain bytes, None for anything else."""
    calls = [e for e in log if e[0] == "call"]
    if calls:
        right = len({e[1] for e in calls}) == 1 and [(e[2], e[3]) for e in calls] == [(target + size * i, source + size * i) for i in range(count)]
        return calls[0][1] if right else None
    return 0 if bytes(m.uc.mem_read(target, size * count)) == bytes(m.uc.mem_read(source, size * count)) else None


def add_item(m, va, rng, count):
    m.array(ME, rng, count, count)
    m.uc.mem_write(ITEM, rng.randbytes(0x400))
    got = m.run(va, ME, ITEM)
    size = got and size_of(m.log)
    if not size or got != (count, 4) or m.state()[1:] != (count + 1, growth(count + 1)) or m.log[0][0] != REALLOC or size > 0x400:
        return None
    call = copies(m, m.log, m.word(ME) + size * count, ITEM, 1, size)
    if call is None or len(m.log) != 1 + bool(call):
        return None
    if not count:
        return size, call, ""
    m.array(ME, rng, count, count)  # the last element once more
    m.uc.mem_write(ITEM, bytes(m.uc.mem_read(POOL + size * (count - 1), size)))
    got = m.run(va, ME, ITEM)
    if got == (count - 1, 4) and m.state() == (POOL, count, count) and not m.log:
        return size, call, "AddUniqueItem"
    return (size, call, "AddItem") if got == (count, 4) and m.word(ME + 4) == count + 1 else None


def serialize(m, va, rng, count):
    """Saving: the byte counts, the number, each element. Then loading as many as the archive says."""
    m.array(ME, rng, count, count + 2)
    m.uc.mem_write(AR, b"\0" * 0x100)
    m.words(AR, m.word(STUBS + 0x8800))
    got = m.run(va, 0x7777777, AR, ME)
    if got != (AR, 0) or len(m.log) < 2 or m.log[0][:2] != ("ar", 5) or m.log[1] != ("index", AR, ME + 4):
        return None
    size = m.log[0][3] // (count + 2)
    if not size or m.log[0][2:] != (count * size, (count + 2) * size):
        return None

    def elements(log, data, n):
        calls = [e for e in log if e[0] == "call" and e[3] == AR]
        raw = [e for e in log if e[0] == "ar" and e[1] == 1]
        if calls and len({e[1] for e in calls}) == 1 and [e[4] for e in calls] == [data + size * i for i in range(n)] and not raw:
            return calls[0][1]
        return 0 if raw and not calls and [e[2:] for e in raw] == [(data + size * i, size) for i in range(n)] else None
    saved = elements(m.log[2:], POOL, count)
    if count and (saved is None or len(m.log) != 2 + count):
        return None
    n = rng.randrange(1, 5)
    m.array(ME, rng, 0, 0)
    m.words(AR + 0x10, 1)
    got = m.run(va, 0x7777777, AR, ME, loading=n)
    if got != (AR, 0) or m.word(ME + 4) != n or size_of(m.log) != size:
        return None
    loaded = [e for e in m.log if (e[0] == "call" and e[3] == AR) or (e[0] == "ar" and e[1] == 1)]
    if len(loaded) != n or (count and {e[1] for e in loaded if e[0] == "call"} - {saved}):
        return None
    if (loaded[-1][4] if loaded[-1][0] == "call" else loaded[-1][2]) != m.word(ME) + size * (n - 1):
        return None
    return size, saved or 0, ""


def assign(m, va, rng, count):
    """`=` empties this array and copies the other one, and leaves an array assigned to itself alone. A copy constructor does neither."""
    mine = rng.randrange(0, 4)
    m.array(ME, rng, mine, mine)
    source = POOL + 0x3000
    m.array(OTHER_ARRAY, rng, count, count, source)
    got = m.run(va, ME, OTHER_ARRAY)
    size = got and size_of(m.log)
    if not size or got != (ME, 4) or m.word(ME + 4) != count or m.word(ME + 8) != count or m.state(OTHER_ARRAY)[1:] != (count, count):
        return None
    head = [e for e in m.log if e[0] == "call" and POOL <= e[2] < POOL + size * mine]
    if head and (len({e[1] for e in head}) > 1 or [e[2] for e in head] != [POOL + size * i for i in range(mine)]):
        return None
    call = copies(m, [e for e in m.log if e not in head], m.word(ME), source, count, size) if count else 0
    if call is None:
        return None
    m.array(ME, rng, count, count)
    again = m.run(va, ME, ME)
    if again == (ME, 4) and m.state() == (POOL if count else 0, count, count) and not m.log:
        return size, head[0][1] if head else 0, "Assign"
    return None if head else (size, 0, "copy_ctor")


METHODS = [("Add", add), ("FArray_Add", add_any), ("Empty", empty), ("Remove", remove), ("dtor", destroy), ("TMap_dtor", destroy_map), ("new", new), ("AddItem", add_item), ("Serialize", serialize),
           ("Assign", assign)]
COUNTS = (3, 1, 0, 5, 2)


def classify(m, va):
    """(method, element size, element function) of the one method the function fits on every array, or None."""
    fits = []
    m.open(va)
    try:
        for name, method in METHODS:
            rng, seen, label = random.Random(va), set(), set()
            for turn, count in enumerate(COUNTS * 2):
                m.turn = turn // len(COUNTS)
                m.wipe()
                got = method(m, va, rng, count)
                if got is None:
                    break
                seen.add(got[:2])
                label.add(got[2])
            else:
                sizes, calls = {s for s, _c in seen} - {0}, {c for _s, c in seen} - {0}
                if len(sizes) == 1 and len(calls) < 2 and len(label - {""}) < 2:
                    fits.append((next(iter(label - {""}), name), sizes.pop(), calls.pop() if calls else 0))
    finally:
        if va not in m.live:
            m.shut(va)
    return fits[0] if len(fits) == 1 else None


def popped(xbe, functions):
    """{va: bytes the function pops}, from its return instructions; none when they differ or it has none."""
    low, high = TEXT
    with tempfile.NamedTemporaryFile() as fh:
        fh.write(xbe.read_va(low, high - low))
        fh.flush()
        text = subprocess.run(["objdump", "-D", "-b", "binary", "-mi386", "--no-show-raw-insn", "-Mintel", "--adjust-vma=%d" % low, fh.name],
                              capture_output=True, text=True, check=True).stdout
    returns = [(int(m[1], 16), int(m[2] or "0", 16)) for m in re.finditer(r"^\s*([0-9a-f]+):\s+ret\s*(?:0x([0-9a-f]+))?\s*$", text, re.M)]
    jumps = {int(m[1], 16): int(m[2], 16) for m in re.finditer(r"^\s*([0-9a-f]+):\s+jmp\s+0x([0-9a-f]+)\s*$", text, re.M)}
    starts, out, ends, k = sorted(functions), {}, {}, 0
    leaves = sorted(jumps)
    for va in starts:
        end, found = va + functions[va][1], set()
        while k < len(returns) and returns[k][0] < end:
            if returns[k][0] >= va:
                found.add(returns[k][1])
            k += 1
        ends[va] = {jumps[a] for a in leaves[bisect.bisect_left(leaves, va):bisect.bisect_left(leaves, end)] if not va <= jumps[a] < end}
        if len(found) == 1:
            out[va] = found.pop()
        elif not found:
            out[va] = None
    for _ in range(4):  # a body without a return ends in a jump to another function, which pops the same
        for va, pop in out.items():
            if pop is None and len(ends[va]) == 1:
                out[va] = out.get(next(iter(ends[va])))
    return {va: pop for va, pop in out.items() if pop is not None}


MACHINE = []


def worker(job):
    """One process's share of a round. The machine is made once per process."""
    path, functions, pops, live, share = job
    if not MACHINE:
        MACHINE.append(Machine(_load("xbe", "xbe.py").Xbe(path), functions, pops))
    m = MACHINE[0]
    for va in live - m.live:
        m.live.add(va)
        m.open(va)
    return [(va, got) for va, got in ((va, classify(m, va)) for va in share) if got]


def generate(args):
    functions = {va: f for va, f in lv.function_names(args.functions).items() if TEXT[0] <= va < TEXT[1]}
    labels, xbe = source_labels.load(), _load("xbe", "xbe.py").Xbe(args.xbe)
    mine = {int(r["address"], 16) for r in lv.read_csv(args.overrides) if TAG in r["evidence"]}
    pops = popped(xbe, functions)
    found, todo, live = {}, sorted(va for va, (_n, size) in functions.items() if 20 <= size <= LONGEST), set()
    count = max(1, min(16, (os.cpu_count() or 2) * 2 // 3))
    with multiprocessing.Pool(count) as pool:
        while True:  # a method that calls another one is run again with that one switched on
            shares = [todo[k::count * 4] for k in range(count * 4)]
            fresh = dict(x for got in pool.imap_unordered(worker, [(args.xbe, functions, pops, live, share) for share in shares]) for x in got)
            if not fresh:
                break
            found.update(fresh)
            live = live | set(fresh)
            todo = [va for va in todo if va not in fresh]
    rows = []
    for va, (method, size, call) in sorted(found.items()):
        old = functions[va][0]
        rows.append({"address": "0x%08x" % va, "size": functions[va][1], "method": method, "element_size": size if method != "FArray_Add" else "",
                     "element_call": "0x%08x" % call if call else "", "name": "", "verdict": "", "known": old, "open": rn.PLACEHOLDER.match(old) or
                     labels.get(va) == old or va in mine})
    # An element whose destructor is FString's is one; a destructor named after a class names its element. The clients name others. All else goes by size.
    def destructor(va):
        seen = set()
        while va and functions.get(va, ("",))[0].startswith("thunk_") and va not in seen:
            seen.add(va)
            code = xbe.read_va(va, 5)
            va = va + 5 + struct.unpack("<i", code[1:])[0] if code[0] == 0xE9 else 0
        return va
    types, sizes = client_types(rows), collections.defaultdict(set)
    for r in rows:
        sizes[r["element_call"]].add(r["element_size"])
    for r in rows:
        call = destructor(int(r["element_call"] or "0", 16)) if r["method"] in ("Remove", "Empty", "dtor", "TMap_dtor", "Assign") else 0
        # a struct that starts with a string is destroyed by the string's destructor too, so a class must have one size, and FString 12 bytes
        named = re.match(r"dtor_(F\w+)$", functions.get(call, ("",))[0]) if call != FSTRING_DTOR and len(sizes[r["element_call"]]) == 1 else None
        r["element"] = "FString" if call == FSTRING_DTOR and r["element_size"] == 12 else types.get(r["address"]) or (named[1] if named else "Size%s" % r["element_size"])
        kind, method = ("TMap", "dtor") if r["method"] == "TMap_dtor" else ("TArray", r["method"])
        r["name"] = method if method == "FArray_Add" else "%s_%s_%s" % (kind, r["element"], method)
        hand = TEMPLATE.match(r["known"])
        r["verdict"] = NAMED if r["open"] else (RIGHT if hand[1] == r["method"] else WRONG) if hand else "keeps its name: " + r["known"]
    return rows


def client_types(rows):
    """{address: element type} two clients of UT2004 agree on. The linker folds methods of equal code, so a type is good only for a function
    that calls the element's own function, or for a destructor, which has an exception handler of its own."""
    said, by_call, out = {r["address"]: r for r in lv.read_csv(CLIENTS)}, collections.defaultdict(set), {}
    for r in rows:
        c = said.get(r["address"])
        found = [CLIENT.match(c["by_" + b]) for b in ("3236", "mac")] if c else [None]
        if all(found) and len({f[1] for f in found}) == 1 and (r["element_call"] or r["method"].endswith("dtor")):
            method = {f[2] for f in found}
            if method <= {r["method"].removeprefix("TMap_"), {"Assign": "operator=", "copy_ctor": "TArray", "dtor": "Remove"}.get(r["method"], "")}:
                out[r["address"]] = found[0][1].replace("*", "Ptr")
                if r["element_call"]:
                    by_call[r["element_call"], r["element_size"], r["method"] == "Serialize"].add(out[r["address"]])
    for r in rows:  # the other methods that call the same function of the element
        found = by_call.get((r["element_call"], r["element_size"], r["method"] == "Serialize"), ())
        if len(found) == 1:
            out.setdefault(r["address"], next(iter(found)))
    return out


def evidence(r):
    return "%s: %s, element of %s bytes; see tools/array-names.py" % (TAG, r["method"], r["element_size"] or "any")


def report(rows):
    done = [r for r in rows if r["verdict"] == NAMED]
    count = collections.Counter(r["method"] for r in done)
    sizes = collections.Counter(int(r["element_size"]) for r in done if r["element_size"])
    out = ["%d functions are array methods, %d of them named here. Elements have %d different sizes; the most common are %s bytes." % (
        len(rows), len(done), len(sizes), ", ".join("%d (%d functions)" % kv for kv in sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0]))[:4])), "",
        "| method | what it does | functions |", "|---|---|---:|"]
    out += ["| `%s` | %s | %d |" % (k, DOES[k], count[k]) for k in DOES if count[k]]
    out += ["", "| control | functions |", "|---|---:|"] + ["| %s | %d |" % kv for kv in sorted(collections.Counter(
        r["verdict"] for r in rows if r["verdict"] != NAMED).items())]
    return "\n".join(out)


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    bad = ["%s does not have its name in the map" % r["address"] for r in rows if r["verdict"] == NAMED and names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += ["%s is named against its behaviour" % r["address"] for r in rows if r["verdict"] == WRONG]
    bad += ["%s has the name of another method" % r["address"] for r in rows if r["method"] not in DOES or not r["name"].endswith(r["method"].removeprefix("TMap_"))]
    if bad or not rows:
        print("FAIL array-names: " + "; ".join(bad[:8]))
        return 1
    n = collections.Counter(r["verdict"].split(":")[0] for r in rows)
    print("ok   array-names: %d of %d array methods named; %d named by hand, all right" % (n[NAMED], len(rows), sum(r["verdict"] == RIGHT for r in rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out))
        print("ok   array-names: the page matches the artifact" if ok else "FAIL array-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe:
        ap.error("--xbe is required to generate")
    rows = generate(args)
    lv.write_csv(args.out, COLUMNS, [{k: r[k] for k in COLUMNS} for r in rows])
    if args.apply:
        done = [r for r in rows if r["verdict"] == NAMED]
        # a name this tool gave before gives way to a better one, such as the element's type for its size
        now = {r["address"]: (r["known"], r["name"]) for r in done if r["known"] != r["name"] and TEMPLATE.match(r["known"])}
        for path, at in ((args.functions, 1), (args.overrides, 1), (rn.lm.BOUNDARIES, 2)):
            def renamed(cells, at=at):
                old, new = now.get(cells[0].lower(), ("", ""))
                return ",".join(cells[:at] + [new] + cells[at + 1:]) if new and cells[at] == old else None
            rn.edit_rows(path, renamed)
        rn.apply([dict(r, verdict=rn.NAMED) for r in done], {}, args, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
