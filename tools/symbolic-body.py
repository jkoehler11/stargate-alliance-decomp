#!/usr/bin/env python3
"""A symbolic executor for small compiler-made x86 bodies, and the comparison of two of them (docs/systems/FORK_NATIVE.md).

`Machine.tree()` runs every path of a body over symbols and answers what a caller can see, as a tree:

    ("if", condition, then, else)   ("call", target, this, arguments, stores, next)
    ("end", eax, st0, argument bytes, stores)   ("cut",): a loop's third round

Registers, stack frames, exception frames and the order of independent stores do not appear in it. `Unifier.same(game, stock)`
says whether two trees are one up to what a build may move: field offsets, method slots, addresses, stack offsets.
It proves equality or says nothing; it never shows that two bodies differ.

Simplifications, all the same for both sides: a store through one pointer does not change what another pointer reads until the
next call; a local whose address a call gets is compared by its first word; not-a-number has no path of its own; floats are
not rounded between operations. An instruction outside the table raises `Unsupported`.
"""
import re
import struct

M32 = 0xffffffff
SAVED = ("ebx", "esi", "edi", "ebp")
LOW8 = {"al": "eax", "bl": "ebx", "cl": "ecx", "dl": "edx"}
HIGH8 = {"ah": "eax", "bh": "ebx", "ch": "ecx", "dh": "edx"}
LOW16 = {"ax": "eax", "bx": "ebx", "cx": "ecx", "dx": "edx", "si": "esi", "di": "edi", "bp": "ebp"}
REG32 = ("eax", "ebx", "ecx", "edx", "esi", "edi", "ebp", "esp")
OPERAND = re.compile(r"^(?:(BYTE|WORD|DWORD|QWORD) PTR )?(?:(\w\w):)?(?:\[([^\]]+)\]|(0x[0-9a-f]+))$")
WIDTH = {"BYTE": 1, "WORD": 2, "DWORD": 4, "QWORD": 8, None: 4}
ROUNDS, STEPS = 2, 12000
FLOAT2 = {"fadd": "f+", "fmul": "f*", "fsub": "f-", "fdiv": "f/", "addss": "f+", "mulss": "f*", "subss": "f-", "divss": "f/",
          "maxss": "fmax", "minss": "fmin"}
UNSET = (None, ("this",)) + tuple(("entry", r) for r in REG32)     # a local made by pushing whatever a register held
SOURCE = re.compile(r"\.(h|cpp|inl)$")
COMMUTES = {"+", "*", "and", "or", "xor", "f+", "f*"}


class Unsupported(Exception):
    pass


class Unbalanced(Exception):
    """The stack does not close: a wrong guess about the arguments of an unknown call."""


class Ask(Exception):
    def __init__(self, site, limit):
        super().__init__(site)
        self.site, self.limit = site, limit


# -- expressions -------------------------------------------------------------
def op(name, *args):
    if name == "f-" and args[0] == 0:
        return ("op", "fneg", args[1])
    if name == "f+" and args[0] == args[1]:
        return ("op", "f*", args[0], 0x40000000)
    return ("op", name) + args


def add(a, b):
    if isinstance(a, int):
        a, b = b, a
    if isinstance(a, int):
        return (a + b) & M32
    if isinstance(b, int):
        if a[0] == "sp":
            return ("sp", a[1] + signed(b))
        if a[0] == "sum":
            a, b = a[1], a[2] + b
        b = signed(b & M32)
        if a[0] == "g":
            return ("g", a[1], a[2] + b)
        if b == 1 and a[:2] == ("op", "neg") and a[2][0] == "cond":
            return negate(a[2])
        return a if b == 0 else ("sum", a, b)
    if a[0] == "sum":
        return add(add(a[1], b), a[2])
    if b[0] == "sum":
        return add(add(a, b[1]), b[2])
    if b == neg(a) or a == neg(b):
        return 0
    (x, j), (y, k) = scaled(a), scaled(b)
    if x == y:                                     # x + x*4, the way to an element of 5 words
        return mul(x, j + k & M32)
    return op("+", a, b)


def scaled(a):
    """(x, k) of a product x*k with a number."""
    return (a[2], a[3]) if a[:2] == ("op", "*") and isinstance(a[3], int) else (a, 1)


def signed(x):
    return x - (1 << 32) if x > 0x7fffffff else x


def neg(a):
    if isinstance(a, int):
        return -a & M32
    if a[:2] == ("op", "neg"):
        return a[2]
    return op("neg", a)


def mul(a, b):
    if isinstance(a, int):
        a, b = b, a
    if isinstance(a, int):
        return a * b & M32
    if b == 1:
        return a
    if b == 0:
        return 0
    if isinstance(b, int) and a[0] == "sum":
        return add(mul(a[1], b), a[2] * b)
    if isinstance(b, int) and a[:2] == ("op", "*") and isinstance(a[3], int):
        return op("*", a[2], a[3] * b & M32)
    return op("*", a, b)


def load_parts(x):
    return x[1:] if isinstance(x, tuple) and x[0] == "ld" else None


def byte(x, n=0):
    if isinstance(x, int):
        return x >> 8 * n & 0xff
    if x[0] == "mix":
        return x[2] if n == 0 else byte(x[1], n)
    if x[0] == "ld":
        _t, addr, width, epoch = x
        return ("ld", add(addr, n), 1, epoch) if n < width else 0
    if x[0] == "cond":
        return x if n == 0 else 0
    if x[0] == "bits":
        return x if n == 0 else op("byte", x, n)
    if x[:2] == ("op", "and") and isinstance(x[3], int):
        return both(byte(x[2], n), x[3] >> 8 * n & 0xff)
    if x[:2] == ("op", "byte"):
        return x if n == 0 else 0
    return op("byte", x, n)


def half(x):
    if isinstance(x, int):
        return x & 0xffff
    if x[0] == "mix16":
        return x[2]
    if x[0] == "ld" and x[2] >= 2:
        return ("ld", x[1], 2, x[3])
    return x if x[0] in ("ld", "cond") else op("half", x)


def both(a, b):
    """a & b. A mask over a load is the set of memory bits it reads, whatever width was loaded."""
    if isinstance(a, int):
        a, b = b, a
    if isinstance(a, int):
        return a & b
    if a == b:
        return a
    if isinstance(b, int):
        if b == 0:
            return 0
        if b == M32:
            return a
        if b <= 0xff and a[:2] == ("op", "byte") and a[3] == 0:
            return both(a[2], b)
        if a[0] == "mix" and b <= 0xff:
            return both(a[2], b)
        shift = 0
        inner = a
        if a[:2] == ("op", "shr") and isinstance(a[3], int):
            inner, shift = a[2], a[3]
        if inner[0] == "ld":
            _t, addr, width, epoch = inner
            if b == (1 << 8 * width) - 1 and not shift:
                return inner
            bits = tuple(i + shift for i in range(32) if b >> i & 1 and i + shift < 8 * width)
            if not bits:
                return 0
            first = next(i for i in range(32) if b >> i & 1)
            return ("bits", addr, bits, epoch, 1 << first)
        if a[0] == "cond" and b & 1:
            return a
    return op("and", a, b)


def either(a, b):
    if isinstance(a, int):
        a, b = b, a
    if isinstance(a, int):
        return a | b
    return a if a == b or b == 0 else M32 if b == M32 else op("or", a, b)


def xor(a, b):
    if a == b:
        return 0
    if isinstance(a, int):
        a, b = b, a
    if isinstance(a, int):
        return a ^ b
    return a if b == 0 else op("xor", a, b)


def shift(name, a, b):
    if not isinstance(b, int):
        return op(name, a, b)
    b &= 31
    if b == 0:
        return a
    if name == "shl":
        return mul(a, 1 << b)
    if isinstance(a, int):
        return (a >> b if name == "shr" else signed(a) >> b) & M32
    if name == "shr" and a[0] == "ld":
        _t, addr, width, epoch = a
        if b % 8 == 0 and b // 8 < width and width - b // 8 in (1, 2):
            return ("ld", add(addr, b // 8), width - b // 8, epoch)
        if b >= 8 * width:
            return 0
        if b == 8 * width - 1:
            return ("bits", addr, (b,), epoch, 1)
    return op(name, a, b)


# -- conditions: ("cond", kind, a, b, truth) ----------------------------------
def condition(kind, a, b, truth=True):
    if kind == "eq":
        if isinstance(a, int):
            a, b = b, a
        if isinstance(a, int):
            return int((a == b) == truth)
        if b == 0:
            if a[0] == "cond":
                return a if not truth else negate(a)
            if a[0] == "bits":
                a = a[:4] + (1,)
            elif a[0] in ("sp", "g", "s"):
                return int(not truth)
            elif a[:2] == ("op", "neg"):
                return condition("eq", a[2], 0, truth)
            elif a[:2] == ("op", "+"):              # x - y == 0
                for x, y in (a[2:], a[:1:-1]):
                    if isinstance(y, tuple) and y[:2] == ("op", "neg"):
                        return condition("eq", x, y[2], truth)
        if a == b:
            return int(truth)
        if a[:2] == ("op", "neg") and a[2][0] == "cond" and b == M32:
            return a[2] if truth else negate(a[2])
        if a[0] == "cond" and b == 1:
            return a if truth else negate(a)
    elif kind in ("lts", "ltu"):
        if isinstance(a, int) and isinstance(b, int):
            return int((signed(a) < signed(b) if kind == "lts" else a < b) == truth)
        if a == b:
            return int(not truth)
        if isinstance(a, int):                      # k < x  is  not x < k+1
            if kind == "ltu" and a == 0:
                return condition("eq", b, 0, not truth)
            return condition(kind, b, (a + 1) & M32, not truth)
        if kind == "ltu" and b == 1:
            return condition("eq", a, 0, truth)
        if kind == "ltu" and b == 0:
            return int(not truth)
    return ("cond", kind, a, b, truth)


def negate(c):
    return 1 - c if isinstance(c, int) else c[:4] + (not c[4],)


# -- the machine -------------------------------------------------------------
class State:
    __slots__ = ("regs", "xmm", "fpu", "stack", "stores", "flags", "calls", "escaped", "visits", "known", "pushes", "frames")

    def copy(self):
        n = State()
        n.regs, n.xmm, n.fpu, n.stack, n.stores = dict(self.regs), dict(self.xmm), list(self.fpu), dict(self.stack), dict(self.stores)
        n.flags, n.calls, n.escaped, n.visits = self.flags, self.calls, set(self.escaped), dict(self.visits)
        n.known, n.pushes, n.frames = dict(self.known), list(self.pushes), self.frames
        return n


class Machine:
    """`insns` as stock-native-diff.py's disassemble gives them. `env` answers about the build:
    env.number(n) -> n or ("g", key, offset) or ("s", text)     env.read(g, width) -> value of read-only memory or None
    env.callee(operand, instruction) -> (("f", key), argument bytes or None)     env.function(value) -> ("f", key) or the value
    env.pops(target) -> argument bytes or None     env.own_pops -> the body's own, if it has a ret
    env.short(target) -> the instructions of a callee to run in place, or None     env.enter(target), env.leave(kept): whose addresses
    env.intrinsic(target) -> "f2i" for the compiler's float conversion, "shl64" for its shift of eax and edx
    env.open(target) -> the instructions of a callee to follow branch by branch, or None     env.inside(target or None): whose addresses"""
    def __init__(self, insns, env, rounds=ROUNDS):
        self.insns, self.env, self.rounds = insns, env, rounds
        self.where = {(None, t[2]): i for i, t in enumerate(insns)}
        self.parts, self.copied = {}, {}
        self.sites, self.nodes = {}, 0

    def tree(self, tries=400):
        """Guess the argument bytes of unknown calls until the stack closes on every path."""
        stack, pending = [], None
        for _ in range(tries):
            self.nodes = 0
            self.sites = dict(stack and [(s, n) for s, n in stack] or [])
            try:
                return self.run(self.start(), 0)
            except Ask as ask:
                stack.append((ask.site, ask.limit))
                continue
            except Unbalanced as e:
                pending = e
            while stack and stack[-1][1] == 0:
                stack.pop()
            if not stack:
                raise Unsupported("stack: %s" % pending)
            stack[-1] = (stack[-1][0], stack[-1][1] - 4)
        raise Unsupported("too many guesses")

    @staticmethod
    def start():
        s = State()
        s.regs = {r: ("entry", r) for r in REG32}
        s.regs["ecx"], s.regs["esp"] = ("this",), ("sp", 0)
        s.xmm, s.fpu, s.stack, s.stores, s.flags, s.calls = {}, [], {}, {}, None, 0
        s.escaped, s.visits, s.known, s.pushes, s.frames = set(), {}, {}, [], ()
        return s

    # operands
    def address(self, s, body):
        total = 0
        for sign, term in re.findall(r"([+-]?)([^+-]+)", body):
            if term.startswith("0x"):
                n = int(term, 16)
                part = self.literal(n, total) if sign != "-" else -n & M32
            elif "*" in term:
                r, k = term.split("*")
                part = mul(s.regs[r], int(k))
            else:
                part = s.regs[term]
            total = add(total, part)
        return total

    def literal(self, n, beside):
        """A number, or the address it is, unless it is added to a pointer."""
        pointer = isinstance(beside, tuple) and beside[0] in ("this", "ld", "arg", "ret", "sum", "sp", "g")
        return n if pointer else self.env.number(n)

    def value(self, s, text, width=4):
        if text in REG32:
            return s.regs[text]
        if text in LOW8:
            return byte(s.regs[LOW8[text]])
        if text in HIGH8:
            return byte(s.regs[HIGH8[text]], 1)
        if text in LOW16:
            return half(s.regs[LOW16[text]])
        if text.startswith("xmm"):
            return s.xmm.get(text, ("xmm", text))
        if re.match(r"^0x[0-9a-f]+$", text):
            return self.env.number(int(text, 16))
        if text.isdigit():
            return int(text)
        m = OPERAND.match(text)
        if not m:
            raise Unsupported("operand " + text)
        if m.group(2) == "fs":
            return ("fs",)
        w = WIDTH[m.group(1)] if m.group(1) else width
        return self.load(s, self.address(s, m.group(3) or m.group(4)), w)

    def load(self, s, addr, width):
        if isinstance(addr, int):
            return ("ld", addr, width, s.calls)
        if addr[0] == "sp":
            at = addr[1]
            base = at & ~3
            if width == 8:
                lo, hi = self.load(s, addr, 4), self.load(s, ("sp", at + 4), 4)
                return lo[1] if isinstance(lo, tuple) and lo[0] == "dlo" and hi == ("dhi", lo[1]) else ("pair", lo, hi)
            if base in s.stack:
                v = s.stack[base]
            elif base > 0:
                v = ("arg", base // 4 - 1)
            else:
                v = ("local", base, s.calls)
            return v if width == 4 and at == base else byte(v, at - base) if width == 1 else half(v) if at == base else op("part", v, at - base)
        if (addr, width) in s.stores:
            return s.stores[addr, width]
        for (a, w), v in s.stores.items():
            if a == addr and w > width:
                return byte(v) if width == 1 else half(v)
        fixed = self.env.read(addr, width)
        return fixed if fixed is not None else ("ld", addr, width, s.calls)

    def store(self, s, text, v, width=None):
        if text in REG32:
            s.regs[text] = v
            return
        if text in LOW8:
            r = LOW8[text]
            old = s.regs[r]
            s.regs[r] = v if isinstance(old, int) and old == 0 else (old & ~0xff | v) if isinstance(old, int) and isinstance(v, int) \
                else ("mix", old[1] if isinstance(old, tuple) and old[0] == "mix" else old, v)
            return
        if text in LOW16:
            s.regs[LOW16[text]] = ("mix16", s.regs[LOW16[text]], v)
            return
        if text in HIGH8:
            raise Unsupported("write " + text)
        if text.startswith("xmm"):
            s.xmm[text] = v
            return
        m = OPERAND.match(text)
        if not m:
            raise Unsupported("operand " + text)
        if m.group(2) == "fs":
            return
        self.put(s, self.address(s, m.group(3) or m.group(4)), v, width or WIDTH[m.group(1)])

    def put(self, s, addr, v, width):
        if not isinstance(addr, int) and addr[0] == "sp":
            at = addr[1]
            if width == 8:
                s.stack[at], s.stack[at + 4] = ("dlo", v), ("dhi", v)
                return
            base = at & ~3
            if width < 4:
                old = s.stack.get(base, ("arg", base // 4 - 1) if base > 0 else ("local", base, s.calls))
                v = ("mix" if width == 1 else "mix16", old, v) if at == base else op("patch", old, at - base, v)
            s.stack[base] = v
            return
        s.stores.pop((addr, width), None)
        for a, w in [k for k in s.stores if k[0] == addr and k[1] < width]:
            del s.stores[a, w]
        s.stores[addr, width] = v

    def push(self, s, v):
        s.regs["esp"] = add(s.regs["esp"], -4 & M32)
        at = self.depth(s)
        s.stack[at] = v
        s.pushes.append(at)

    @staticmethod
    def depth(s):
        esp = s.regs["esp"]
        if isinstance(esp, int) or esp[0] != "sp":
            raise Unbalanced("esp lost")
        return esp[1]

    # control
    def part(self, target, body):
        """Where the instructions of an opened callee start; they stand after the body's own."""
        if target not in self.parts:
            self.parts[target] = len(self.insns)
            self.where.update({(target, t[2]): len(self.insns) + k for k, t in enumerate(body)})
            self.insns = self.insns + list(body)
        return self.parts[target]

    def open(self, s, text, i):
        """Step into a callee: the state keeps the way back. Answers its first instruction, or None."""
        if len(s.frames) > 2:
            return None
        if re.match(r"^0x[0-9a-f]+$", text):
            target = self.env.callee(int(text, 16), self.insns[i])[0]
        else:
            target = self.env.function(self.value(s, text))
        body = self.env.open(target) if target[0] == "f" and target not in [f[0] for f in s.frames] else None
        if not body:
            return None
        start = self.part(target, body)
        s.visits = {k: n for k, n in s.visits.items() if not start <= k < start + len(body)}
        self.push(s, ("back", i))
        s.frames += ((target, i, self.depth(s), tuple(s.regs[r] for r in SAVED)),)
        self.env.inside(target)
        return start

    def back(self, s, pops):
        """Return from an opened callee to the instruction after the call."""
        _target, i, at, saved = s.frames[-1]
        if self.depth(s) != at or s.stack.get(at) != ("back", i) or tuple(s.regs[r] for r in SAVED) != saved:
            raise Unbalanced("return from an opened callee")
        s.frames = s.frames[:-1]
        s.regs["esp"] = ("sp", at + 4 + pops)
        s.pushes = [p for p in s.pushes if p >= at + 4 + pops]
        self.env.inside(s.frames[-1][0] if s.frames else None)
        return i + 1

    def run(self, s, i):
        self.env.inside(s.frames[-1][0] if s.frames else None)
        while True:
            self.nodes += 1
            if self.nodes > STEPS:
                raise Unsupported("too many paths")
            if i >= len(self.insns):
                raise Unsupported("runs off the end")
            name, args, at, base = self.insns[i]
            here = s.frames[-1][0] if s.frames else None
            if name in ("ret", "retf"):
                if s.frames:
                    i = self.back(s, int(args or "0", 16))
                    continue
                return self.leave(s, int(args or "0", 16))
            if name == "jmp":
                if not re.match(r"^0x[0-9a-f]+$", args):
                    if OPERAND.match(args):
                        return self.tail(s, self.value(s, args), i)
                    if args in REG32:
                        return self.tail(s, s.regs[args], i)
                    raise Unsupported("jmp " + args)
                j = self.where.get((here, int(args, 16) - base))
                if j is None:
                    return self.tail(s, None, i)
                if j <= i:
                    s.visits[j] = s.visits.get(j, 0) + 1
                    if s.visits[j] > self.rounds:
                        return ("cut",)
                i = j
                continue
            if name[0] == "j":
                target = args.split()[-1]
                j = self.where.get((here, int(target, 16) - base)) if target.startswith("0x") else None
                if j is None:
                    raise Unsupported("branch out of the body")
                c = self.test(s, name[1:])
                if not isinstance(c, int):
                    positive = c if c[4] else negate(c)
                    if positive in s.known:
                        c = int(s.known[positive] == c[4])
                if isinstance(c, int):
                    if c:
                        if j <= i:
                            s.visits[j] = s.visits.get(j, 0) + 1
                            if s.visits[j] > self.rounds:
                                return ("cut",)
                        i = j
                    else:
                        i += 1
                    continue
                positive = c if c[4] else negate(c)
                taken, other = s.copy(), s
                taken.known[positive], other.known[positive] = c[4], not c[4]
                if j <= i:
                    taken.visits[j] = taken.visits.get(j, 0) + 1
                a = ("cut",) if j <= i and taken.visits[j] > self.rounds else self.run(taken, j)
                b = self.run(other, i + 1)
                return ("if", positive) + ((a, b) if c[4] else (b, a))
            if name.startswith("cmov"):
                c = self.test(s, name[4:])
                where, what = args.split(",", 1)
                if isinstance(c, int):
                    if c:
                        self.store(s, where, self.value(s, what))
                    i += 1
                    continue
                other = s.copy()
                self.store(s, where, self.value(s, what))
                a, b = self.run(s, i + 1), self.run(other, i + 1)
                return ("if", c if c[4] else negate(c)) + ((a, b) if c[4] else (b, a))
            if name == "call":
                if self.inline(s, args, i):
                    i += 1
                    continue
                start = self.open(s, args, i)
                if start is not None:
                    i = start
                    continue
                return self.call(s, args, i)
            if name in ("rep", "rep movs", "rep stos") and "es:" in args and not isinstance(s.regs["ecx"], int):
                node = self.bulk(s, name + args, i)
                if node:
                    return node
                i += 1
                continue
            self.step(s, name, args)
            i += 1

    def bulk(self, s, text, i):
        """memcpy or memset of unknown length, in place: n/4 words, then n%4 bytes. Answered as the call it stands for."""
        count, size = s.regs["ecx"], 4 if "DWORD" in text else 1 if "BYTE" in text else 2
        what, to = "memcpy" if "movs" in text else "memset", s.regs["edi"]
        if size == 1 and to == ("after", what, s.calls) and i in self.copied and count == both(self.copied[i], 3):
            s.regs["ecx"] = 0
            return None
        rest = any(n.startswith("rep") and "BYTE" in a or n.startswith("rep") and "BYTE" in n for n, a, _t, _b in self.insns[i + 1:i + 5])
        if size == 4 and rest and count[:2] == ("op", "shr") and count[3] == 2:
            count = count[2]
        else:
            count = mul(count, size)
        self.copied.update({k: count for k in range(i + 1, i + 5)})
        args = (to, s.regs["esi"] if what == "memcpy" else s.regs["eax"], count)
        held, stores, kept = self.contents(s, args + (None,)), self.flush(s), (s.regs["eax"], s.regs["edx"], s.xmm, s.fpu)
        self.after(s, args)
        s.regs["eax"], s.regs["edx"], s.xmm, s.fpu = kept
        s.regs["ecx"], s.regs["edi"] = 0, ("after", what, s.calls)
        if what == "memcpy":
            s.regs["esi"] = ("after", "source", s.calls)
        return ("call", ("f", what), ("lost", s.calls, "ecx"), args, held, stores, 0, self.run(s, i + 1))

    def outgoing(self, s, count):
        at = self.depth(s)
        return tuple(self.load(s, ("sp", at + 4 * k), 4) for k in range(count))

    def flush(self, s):
        out, s.stores = tuple(s.stores.items()), {}
        return out

    def after(self, s, args):
        """What a call does to the machine."""
        for a in args:
            if isinstance(a, tuple) and a[0] == "sp":
                s.escaped.add(a[1])
        marks = sorted(s.escaped)
        for k, at in enumerate(marks):
            end = min([at + 64] + marks[k + 1:k + 2])
            for w in [w for w in s.stack if at <= w < end]:
                v = s.stack[w]
                if not (isinstance(v, tuple) and v[0] in ("entry", "fs")):
                    s.stack[w] = ("local", w, s.calls + 1)
        s.regs["eax"], s.regs["edx"], s.regs["ecx"] = ("ret", s.calls), ("lost", s.calls, "edx"), ("lost", s.calls, "ecx")
        s.calls += 1
        s.xmm, s.fpu, s.flags = {}, [], None

    def contents(self, s, args):
        return tuple(s.stack.get(a[1] & ~3) if isinstance(a, tuple) and a[0] == "sp" else None for a in args)

    def inline(self, s, text, i):
        """Run a short callee without branches or calls in place: one compiler inlines it, the other does not."""
        if re.match(r"^0x[0-9a-f]+$", text):
            target = self.env.callee(int(text, 16), self.insns[i])[0]
        else:
            target = self.env.function(self.value(s, text))
        if target[0] != "f":
            return False
        what = self.env.intrinsic(target)
        if what == "f2i":
            value = s.fpu.pop() if s.fpu else ("fret", s.calls - 1)
            s.regs["eax"], s.regs["edx"] = op("f2i", value), ("lost", s.calls, "edx")
            return True
        if what == "shl64":
            low, high, n = s.regs["eax"], s.regs["edx"], byte(s.regs["ecx"])
            if not all(isinstance(x, int) for x in (low, high, n)):
                return False
            wide = (high << 32 | low) << n if n < 64 else 0
            s.regs["eax"], s.regs["edx"] = wide & M32, wide >> 32 & M32
            return True
        body = self.env.short(target)
        if not body:
            return False
        trial, kept = s.copy(), self.env.enter(target)
        try:
            self.push(trial, ("back",))
            for name, args, _at, _base in body[:-1]:
                self.step(trial, name, args)
            if trial.stack.get(self.depth(trial)) != ("back",) or any(trial.regs[r] != s.regs[r] for r in SAVED):
                return False
            trial.regs["esp"] = add(trial.regs["esp"], 4 + int(body[-1][1] or "0", 16))
            at = self.depth(trial)
            trial.pushes = [p for p in trial.pushes if p >= at]
        except (Unsupported, Unbalanced):
            return False
        finally:
            self.env.leave(kept)
        for field in State.__slots__:
            setattr(s, field, getattr(trial, field))
        return True

    def call(self, s, text, i, given=None):
        if given:
            target, pops = given
        elif re.match(r"^0x[0-9a-f]+$", text):
            target, pops = self.env.callee(int(text, 16), self.insns[i])
        else:
            target = self.env.function(self.value(s, text))
            pops = self.env.pops(target)
        here = self.depth(s)
        live = [p for p in s.pushes if p >= here and not (isinstance(s.stack.get(p), tuple) and s.stack[p][0] == "entry")]
        run = 0
        while here + 4 * run in live:
            run += 1
        if pops is None:
            if i not in self.sites:
                raise Ask(i, 4 * run)
            pops = self.sites[i]
        count, cleans = pops // 4, False
        if pops == 0:
            for n, a, _at, _b in self.insns[i + 1:i + 5]:
                m = re.match(r"^esp,0x([0-9a-f]+)$", a)
                if n == "add" and m:
                    count, cleans = int(m.group(1), 16) // 4, True
                    break
                if n in ("call", "ret") or n[0] == "j" or n in ("push", "pop"):
                    break
            if not cleans:
                count = run
            count = min(count, run) if run else 0
        args = self.outgoing(s, count)
        this = s.regs["ecx"]
        held = self.contents(s, args + (this,))
        stores = self.flush(s)
        if pops:
            s.regs["esp"] = ("sp", here + pops)
        s.pushes = [p for p in s.pushes if p >= here + pops]
        self.after(s, args + (this,))
        return ("call", target, this, args, held, stores, pops, self.run(s, i + 1))

    def tail(self, s, target, i):
        if target is None:
            target, pops = self.env.callee(int(self.insns[i][1], 16), self.insns[i])
        else:
            if isinstance(target, tuple) and target[0] == "ld" and "*" in self.insns[i][1]:
                raise Unsupported("switch")
            target = self.env.function(target)
            pops = self.env.pops(target)
        if s.frames:                                # what the opened callee's caller would call itself
            site = s.frames[-1][1]
            if self.back(s, 0) != site + 1:
                raise Unsupported("tail call in an opened callee")
            return self.call(s, None, site, (target, pops))
        if pops is None:
            pops = self.env.own_pops
        at = self.depth(s)
        if pops is None:
            # nobody knows the arguments, but the target gets them as they came, if none was written to
            if at != 0 or any(p > 0 and p % 4 == 0 and v != ("arg", p // 4 - 1) for p, v in s.stack.items()):
                raise Unsupported("tail call with unknown arguments")
            this, stores = s.regs["ecx"], self.flush(s)
            held = self.contents(s, (this,))
            self.after(s, (this,))
            return ("call", target, this, (), held, stores, "as given", self.leave(s, "as given"))
        body = self.env.short(target) if target[0] == "f" else None
        if body:
            trial, kept = s.copy(), self.env.enter(target)
            try:
                for name, args, _at, _base in body[:-1]:
                    self.step(trial, name, args)
                return self.leave(trial, int(body[-1][1] or "0", 16))
            except (Unsupported, Unbalanced):
                pass
            finally:
                self.env.leave(kept)
        args = tuple(self.load(s, ("sp", at + 4 + 4 * k), 4) for k in range(pops // 4))
        this, stores = s.regs["ecx"], self.flush(s)
        held = self.contents(s, args + (this,))
        self.after(s, args + (this,))
        return ("call", target, this, args, held, stores, pops, self.leave(s, pops))

    def leave(self, s, pops):
        if self.depth(s) != 0:
            raise Unbalanced("esp %d" % self.depth(s))
        for r in SAVED:
            if s.regs[r] != ("entry", r):
                raise Unbalanced(r)
        return ("end", s.regs["eax"], s.fpu[-1] if s.fpu else None, pops, self.flush(s))

    def test(self, s, cc):
        cc = {"z": "e", "nz": "ne", "c": "b", "nc": "ae", "nae": "b", "nb": "ae", "na": "be", "nbe": "a", "nge": "l", "nl": "ge",
              "ng": "le", "nle": "g", "pe": "p", "po": "np"}.get(cc, cc)
        f = s.flags
        if f is None:
            raise Unsupported("flags lost")
        if f[0] == "fcmp":
            _k, a, b = f
            table = {"a": ("flt", b, a, True), "be": ("flt", b, a, False), "b": ("flt", a, b, True), "ae": ("flt", a, b, False),
                     "e": ("feq", a, b, True), "ne": ("feq", a, b, False)}
            if cc not in table:
                raise Unsupported("float j" + cc)
            return self.float_condition(*table[cc])
        if f[0] == "fsw":
            _k, a, b, mask = f
            table = {(0x41, "ne"): ("flt", b, a, False), (0x41, "e"): ("flt", b, a, True), (0x41, "p"): ("flt", b, a, True),
                     (0x41, "np"): ("flt", b, a, False), (5, "p"): ("flt", a, b, False), (5, "np"): ("flt", a, b, True),
                     (5, "ne"): ("flt", a, b, True), (5, "e"): ("flt", a, b, False), (1, "ne"): ("flt", a, b, True),
                     (1, "e"): ("flt", a, b, False), (0x44, "p"): ("feq", a, b, False), (0x44, "np"): ("feq", a, b, True),
                     (0x40, "ne"): ("feq", a, b, True), (0x40, "e"): ("feq", a, b, False)}
            if (mask, cc) not in table:
                raise Unsupported("status 0x%x j%s" % (mask, cc))
            return self.float_condition(*table[mask, cc])
        kind, a, b = f
        if kind == "res" and cc not in ("e", "ne", "s", "ns"):
            raise Unsupported("flags of a result")
        if kind == "neg":
            if cc in ("b", "ae"):
                return condition("eq", a, 0, cc == "ae")
            kind, a = "res", neg(a)
        table = {"e": ("eq", a, b, True), "ne": ("eq", a, b, False), "l": ("lts", a, b, True), "ge": ("lts", a, b, False),
                 "g": ("lts", b, a, True), "le": ("lts", b, a, False), "b": ("ltu", a, b, True), "ae": ("ltu", a, b, False),
                 "a": ("ltu", b, a, True), "be": ("ltu", b, a, False)}
        if cc in ("s", "ns"):
            if b != 0:
                raise Unsupported("sign of a difference")
            return condition("lts", a, 0, cc == "s")
        if cc not in table:
            raise Unsupported("j" + cc)
        return condition(*table[cc])

    @staticmethod
    def float_condition(kind, a, b, truth):
        if isinstance(a, int) and isinstance(b, int):
            x, y = (struct.unpack("<f", struct.pack("<I", v))[0] for v in (a, b))
            return int((x < y if kind == "flt" else x == y) == truth)
        return ("cond", kind, a, b, truth)

    # instructions
    def step(self, s, name, args):
        part = args.split(",") if args else []
        if name.startswith(("rep", "movs", "stos")) and "es:" in args:
            return self.string(s, name, args)
        if name in ("nop", "fldcw", "fnstcw", "wait", "fwait", "xchg") and (name != "xchg" or part[0] == part[1]):
            return None
        if name[0] == "f":
            return self.x87(s, name, part)
        wide = 1 if any(p in LOW8 or p in HIGH8 for p in part) else 2 if any(p in LOW16 for p in part) else 4
        m = OPERAND.match(part[0]) if part else None
        if m and m.group(1):
            wide = WIDTH[m.group(1)]
        low = (1 << 8 * wide) - 1 if wide < 8 else M32
        plain = name in ("and", "or", "xor", "test")            # a mask is a number, whatever address it could be
        get = lambda k: int(part[k], 16) if plain and part[k][:2] == "0x" else self.value(s, part[k], wide)     # noqa: E731
        clip = lambda v: v & low if isinstance(v, int) else v   # noqa: E731
        if name == "mov":
            v = get(1)
            self.store(s, part[0], clip(v) if wide < 4 else v, None if m and m.group(1) else wide)
        elif name == "movzx":
            self.store(s, part[0], self.value(s, part[1], 1))
        elif name == "movsx":
            v = self.value(s, part[1], 1)
            w = 2 if part[1] in LOW16 or part[1].startswith("WORD") else 1
            self.store(s, part[0], ((v ^ 1 << 8 * w - 1) - (1 << 8 * w - 1)) & M32 if isinstance(v, int) else op("sx%d" % w, v))
        elif name == "lea":
            self.store(s, part[0], self.address(s, OPERAND.match(part[1]).group(3)))
        elif name == "push":
            self.push(s, self.value(s, part[0]))
        elif name == "pop":
            at = self.depth(s)
            v = self.load(s, ("sp", at), 4)
            s.regs["esp"] = ("sp", at + 4)
            s.pushes = [p for p in s.pushes if p > at]
            self.store(s, part[0], v)
        elif name == "leave":
            s.regs["esp"] = s.regs["ebp"]
            self.step(s, "pop", "ebp")
        elif name in ("add", "sub"):
            a = get(0)
            b = self.literal(int(part[1], 16), a) if re.match(r"^0x[0-9a-f]+$", part[1]) else get(1)
            v = add(a, b if name == "add" else neg(b))
            s.flags = ("res", v, 0) if name == "add" else ("cmp", a, b)
            self.store(s, part[0], clip(v))
            if part[0] == "esp":
                at = self.depth(s)
                s.pushes = [p for p in s.pushes if p >= at]
        elif name in ("inc", "dec"):
            v = add(get(0), 1 if name == "inc" else M32)
            s.flags = ("res", v, 0)
            self.store(s, part[0], clip(v))
        elif name == "neg":
            a = get(0)
            s.flags = ("neg", a, 0)
            self.store(s, part[0], clip(neg(a)))
        elif name == "not":
            a = get(0)
            self.store(s, part[0], ~a & low if isinstance(a, int) else op("not", a))
        elif name in ("and", "or", "xor"):
            v = {"and": both, "or": either, "xor": xor}[name](get(0), get(1))
            s.flags = ("cmp", v, 0)
            self.store(s, part[0], v)
        elif name in ("shl", "shr", "sar"):
            v = shift(name, get(0), get(1) if len(part) > 1 else 1)
            s.flags = ("res", v, 0)
            self.store(s, part[0], v)
        elif name == "imul" and len(part) > 1:
            v = mul(get(0) if len(part) == 2 else get(1), self.value(s, part[-1]))
            s.flags = None
            self.store(s, part[0], v)
        elif name == "cdq":
            s.regs["edx"] = shift("sar", s.regs["eax"], 31)
        elif name in ("idiv", "div"):
            a, b = s.regs["eax"], get(0)
            s.regs["eax"], s.regs["edx"], s.flags = op(name, a, b), op(name + "%", a, b), None
        elif name == "cmp":
            s.flags = ("cmp", get(0), get(1))
        elif name == "test":
            a, b = get(0), get(1)
            if part[0] == "ah" and isinstance(s.regs["eax"], tuple) and s.regs["eax"][0] == "status":
                s.flags = ("fsw",) + s.regs["eax"][1:] + (b,)
            else:
                s.flags = ("cmp", a if a == b else both(a, b), 0)
        elif name == "lahf":
            if not s.flags or s.flags[0] != "fcmp":
                raise Unsupported("lahf")
            s.regs["eax"] = ("status",) + s.flags[1:]
        elif name == "sbb" and part[0] == part[1]:
            c = self.test(s, "b")
            v = neg(c)
            self.store(s, part[0], v)
            s.flags = ("res", v, 0)
        elif name.startswith("set"):
            self.store(s, part[0], self.test(s, name[3:]), 1)
        elif name == "rdtsc":
            s.regs["eax"], s.regs["edx"] = ("lost", s.calls, "tsc"), ("lost", s.calls, "tsc2")
        elif name == "movsd":
            self.store(s, part[0], self.value(s, part[1]), 8)
        elif name in ("movss", "movaps", "movups", "movd", "cvtss2sd", "cvtsd2ss", "cvtps2pd", "cvtpd2ps"):
            if name in ("movups", "movaps") and (part[0][-1] == "]" or part[1][-1] == "]"):
                raise Unsupported(name + " memory")
            v = self.value(s, part[1])
            self.store(s, part[0], v, 4)
        elif name in ("xorps", "xorpd") and part[0] == part[1]:
            s.xmm[part[0]] = 0
        elif name in FLOAT2:
            self.store(s, part[0], op(FLOAT2[name], self.value(s, part[0]), self.value(s, part[1])))
        elif name == "sqrtss":
            self.store(s, part[0], op("fsqrt", self.value(s, part[1])))
        elif name in ("comiss", "ucomiss"):
            s.flags = ("fcmp", self.value(s, part[0]), self.value(s, part[1]))
        elif name == "cvtsi2ss":
            self.store(s, part[0], op("i2f", self.value(s, part[1])))
        elif name == "cvttss2si":
            self.store(s, part[0], op("f2i", self.value(s, part[1])))
        else:
            raise Unsupported(name)
        return None

    def string(self, s, name, args):
        size = 4 if "DWORD" in args else 1 if "BYTE" in args else 2
        count = s.regs["ecx"] if name.startswith("rep") else 1
        if not isinstance(count, int) or count > 512 or name.startswith(("repz", "repnz")):
            raise Unsupported("string instruction")
        for _ in range(count):
            v = self.load(s, s.regs["esi"], size) if "movs" in name + args else s.regs["eax"]
            self.put(s, s.regs["edi"], v, size)
            s.regs["edi"] = add(s.regs["edi"], size)
            if "movs" in name + args:
                s.regs["esi"] = add(s.regs["esi"], size)
        if name.startswith("rep"):
            s.regs["ecx"] = 0

    def x87(self, s, name, part):
        f = s.fpu

        def top(n=0):
            while len(f) <= n:
                f.insert(0, ("fret", s.calls - 1))
            return f[-1 - n]

        def memory(text, k=4):
            if text.startswith("st"):
                return top(int(text[3]) if "(" in text else 0)
            v = self.value(s, text)
            return self.narrow(v)
        if name == "fld":
            f.append(memory(part[0]))
        elif name in ("fld1", "fldz", "fldpi"):
            f.append({"fld1": 0x3f800000, "fldz": 0, "fldpi": 0x40490fdb}[name])
        elif name == "fild":
            f.append(op("i2f", self.value(s, part[0])))
        elif name in ("fst", "fstp"):
            v = top()
            if part[0].startswith("st"):
                n = int(part[0][3])
                top(n)
                f[-1 - n] = v
            elif "TBYTE" in part[0] or "XWORD" in part[0]:
                raise Unsupported("extended store")
            else:
                self.store(s, part[0], v)
            if name == "fstp":
                f.pop()
        elif name in ("fadd", "fmul", "fsub", "fdiv", "fsubr", "fdivr"):
            plain = name.rstrip("r") if name in ("fsubr", "fdivr") else name
            if len(part) == 2:
                a, b, where = memory(part[0]), memory(part[1]), int(part[0][3]) if "(" in part[0] else 0
            else:
                a, b, where = top(), memory(part[0]), 0
            f[-1 - where] = op(FLOAT2[plain], *((b, a) if name.endswith("r") and name != plain else (a, b)))
        elif name in ("faddp", "fmulp", "fsubp", "fdivp", "fsubrp", "fdivrp"):
            n = int(part[0][3]) if part else 1
            b, a = top(), top(n)
            plain = name[:4]
            f[-1 - n] = op(FLOAT2[plain], *((b, a) if name.endswith("rp") else (a, b)))
            f.pop()
        elif name in ("fldl2e", "fldln2", "fldlg2", "fldl2t"):
            f.append(op(name))
        elif name == "fptan":
            top()
            f[-1] = op(name, f[-1])
            f.append(0x3f800000)
        elif name in ("fpatan", "fyl2x"):
            b, a = top(), top(1)
            f[-2:] = [op(name, a, b)]
        elif name == "fscale":
            b, a = top(), top(1)
            f[-1] = op(name, b, a)
        elif name in ("fchs", "fabs", "fsqrt", "fsin", "fcos", "frndint", "f2xm1"):
            top()
            f[-1] = op({"fchs": "fneg"}.get(name, name), f[-1])
        elif name == "fxch":
            n = int(part[0][3]) if part else 1
            top(n)
            f[-1], f[-1 - n] = f[-1 - n], f[-1]
        elif name in ("fcom", "fcomp", "fcompp", "fucom", "fucomp", "fucompp"):
            b = memory(part[0]) if part else top(1)
            s.flags = ("pending", top(), b)
            for _ in range({"p": 1, "pp": 2}.get(re.search(r"p*$", name).group(0), 0)):
                f.pop()
        elif name in ("fcomi", "fcomip", "fucomi", "fucomip"):
            s.flags = ("fcmp", top(), memory(part[-1]))
            if name.endswith("p"):
                f.pop()
        elif name == "fnstsw":
            if not s.flags or s.flags[0] != "pending":
                raise Unsupported("status word")
            s.regs["eax"] = ("status",) + s.flags[1:]
        else:
            raise Unsupported(name)

    @staticmethod
    def narrow(v):
        return v


# -- comparing ---------------------------------------------------------------
class Unifier:
    """Two trees, one function? `rules` knows the two builds:
    rules.kind(side, expression) -> class key or None      rules.offset(class a, class b, offset a, offset b, width) -> bool,
    or (class,) if its members there are unknown
    rules.bit(class a, class b, bit a, bit b) -> bool       rules.slot(class a, class b, slot a, slot b) -> bool
    rules.target(key a, key b) -> bool                      rules.globals(a, b, bindings) -> bool
    `resized`: an index may be scaled by another element size, and a C++ member may stand elsewhere; `sizes` then has
    {size in the game: size in stock} and {(class, offset in the game): offset in stock}."""
    def __init__(self, rules, returns="word", resized=False):
        self.rules, self.returns, self.resized = rules, returns, resized
        self.sizes, self.unsized, self.tidy = {}, {}, False
        self.locals, self.back, self.globals, self.targets, self.cut = {}, {}, {}, {}, False

    def snapshot(self):
        return tuple(dict(x) for x in (self.locals, self.back, self.globals, self.targets, self.sizes, self.unsized))

    def restore(self, kept):
        self.locals, self.back, self.globals, self.targets, self.sizes, self.unsized = (dict(x) for x in kept)

    def attempt(self, *pairs):
        kept = self.snapshot()
        if all(self.value(a, b) for a, b in pairs):
            return True
        self.restore(kept)
        return False

    def value(self, a, b):
        if isinstance(a, int) or isinstance(b, int) or a is None or b is None:
            if isinstance(a, tuple) and a[0] == "g" and isinstance(b, int):
                return a[2] == b
            return a == b
        ka, kb = a[0], b[0]
        if ka == "g" and kb in ("g", "s") or kb == "g" and ka == "s":
            return ka == kb and self.rules.globals(a, b, self.globals)
        if ka != kb:
            return False
        if ka == "sp":
            return self.local(a[1], b[1])
        if ka == "local":
            return a[2] == b[2] and self.local(a[1], b[1])
        if ka == "ld":
            return a[2:] == b[2:] and self.place(a[1], b[1], a[2])
        if ka == "bits":
            if len(a[2]) != len(b[2]) or a[3:] != b[3:]:
                return False
            return self.bits(a[1], b[1], a[2], b[2])
        if ka == "sum":
            # an address taken, not read: the offset follows the same rule
            return self.place(a, b, 1)
        if ka == "op":
            if a[1] != b[1] or len(a) != len(b):
                return False
            if a[1] == "*" and self.resized and isinstance(a[3], int) and isinstance(b[3], int) and min(a[3], b[3]) >= 8:
                # one size, one partner, both ways; an equal size too
                return self.sizes.setdefault(a[3], b[3]) == b[3] and self.unsized.setdefault(b[3], a[3]) == a[3] and self.value(a[2], b[2])
            if a[1] in COMMUTES:
                ways = (((a[2], b[2]), (a[3], b[3])), ((a[2], b[3]), (a[3], b[2])))
                if self.tidy:
                    return any(self.attempt(*w) for w in ways)
                for self.tidy in (True, False):         # first with the words of a local struct in one order
                    if any(self.attempt(*w) for w in ways):
                        self.tidy = False
                        return True
                return False
            return all(self.value(x, y) for x, y in zip(a[2:], b[2:]))
        if ka == "cond":
            return a[1] == b[1] and a[4] == b[4] and (
                self.attempt((a[2], b[2]), (a[3], b[3])) or a[1] in ("eq", "feq") and self.attempt((a[2], b[3]), (a[3], b[2])))
        if ka in ("mix", "mix16", "pair"):
            return self.value(a[1], b[1]) and self.value(a[2], b[2])
        return a == b

    def local(self, a, b):
        if a > 0 and b > 0 and a == b:
            return True
        if self.tidy and a not in self.locals:
            near = max((x for x in self.locals if a - 48 <= x < a), default=None)
            if near is not None and self.locals[near] - near != b - a:
                return False
        if self.locals.setdefault(a, b) != b or self.back.setdefault(b, a) != a:
            return False
        return True

    @staticmethod
    def split(addr):
        return (addr[1], addr[2]) if isinstance(addr, tuple) and addr[0] == "sum" else (addr, 0)

    def moved(self, got, a, b):
        """A member or slot the tables do not know has one partner, both ways."""
        if not isinstance(got, tuple):
            return got
        return self.resized and self.sizes.setdefault(got + (a,), b) == b and self.unsized.setdefault(got + (b,), a) == a

    def place(self, a, b, width):
        (base_a, at_a), (base_b, at_b) = self.split(a), self.split(b)
        if isinstance(base_a, int) or isinstance(base_b, int):
            return a == b
        if not self.value(base_a, base_b):
            return False
        got = self.rules.offset(self.rules.kind(0, base_a), self.rules.kind(1, base_b), at_a, at_b, width)
        if self.moved(got, at_a, at_b):
            return True
        # a later element by its own offset
        return any(at_a // m == at_b // n > 0 and at_a % m == at_b % n for m, n in self.sizes.items() if m != n and isinstance(m, int))

    def bits(self, a, b, bits_a, bits_b):
        (base_a, at_a), (base_b, at_b) = self.split(a), self.split(b)
        if isinstance(base_a, int) or isinstance(base_b, int) or not self.value(base_a, base_b):
            return False
        ca, cb = self.rules.kind(0, base_a), self.rules.kind(1, base_b)
        left = [8 * at_b + y for y in bits_b]
        for x in bits_a:
            hit = next((y for y in left if self.rules.bit(ca, cb, 8 * at_a + x, y)), None)
            if hit is None:
                return False
            left.remove(hit)
        return True

    def stores(self, a, b):
        if len(a) != len(b):
            return False
        left = list(b)
        for (addr, width), v in a:
            for entry in left:
                (other, w), u = entry
                if w == width:
                    kept = self.snapshot()
                    if self.place(addr, other, width) and self.value(v, u):
                        left.remove(entry)
                        break
                    self.restore(kept)
            else:
                return False
        return True

    def target(self, a, b):
        fa = a if isinstance(a, tuple) and a[0] == "f" else None
        fb = b if isinstance(b, tuple) and b[0] == "f" else None
        if fa or fb:
            if not (fa and fb) or self.targets.setdefault(a, b) != b:
                return False
            return self.rules.target(a, b)
        # a method: ld(ld(object) + slot)
        if a[0] == "ld" == b[0]:
            (ta, at_a), (tb, at_b) = self.split(a[1]), self.split(b[1])
            if isinstance(ta, tuple) and isinstance(tb, tuple) and ta[0] == "ld" == tb[0] and not at_a % 4 and not at_b % 4:
                # the table pointer of an object does not change, whenever it was read
                if self.place(ta[1], tb[1], 4):
                    return self.moved(self.rules.slot(self.rules.kind(0, ta[1]), self.rules.kind(1, tb[1]), at_a // 4, at_b // 4),
                                      at_a // 4, at_b // 4)
        return self.value(a, b)

    def tree(self, a, b):
        while True:
            if a[0] != b[0] and "cut" in (a[0], b[0]):
                # cut at the end of a round on one side, after the next test of the loop on the other
                other = a if b[0] == "cut" else b
                self.cut = other[0] == "if" and ((other[2][0] == "cut") != (other[3][0] == "cut"))
                return self.cut
            if a[0] != b[0]:
                self.why = "%s/%s" % (a[0], b[0])
                return False
            if a[0] == "cut":
                self.cut = True
                return True
            if a[0] == "end":
                if a[3] != b[3] or not self.stores(a[4], b[4]):
                    return False
                if self.returns == "void":
                    return True
                if self.returns == "float":
                    return self.value(a[2], b[2])
                if self.returns == "byte":
                    return self.value(byte(a[1]) if a[1] is not None else None, byte(b[1]))
                return self.value(a[1], b[1])
            if a[0] == "if":
                if not self.value(a[1], b[1]):
                    return False
                if not self.tree(a[2], b[2]):
                    return False
                a, b = a[3], b[3]
                continue
            _c, target_a, this_a, args_a, held_a, stores_a, pops_a, next_a = a
            _c, target_b, this_b, args_b, held_b, stores_b, pops_b, next_b = b
            if len(args_a) != len(args_b) or pops_a != pops_b or not self.target(target_a, target_b):
                return False
            if not self.arguments(args_a, args_b) or not self.stores(stores_a, stores_b):
                return False
            if not self.rules.plain(target_a, target_b) and not self.receiver(this_a, this_b):
                return False
            if not all(self.value(x, y) for x, y in zip(*[[None if x in UNSET else x for x in h[:-1]] for h in (held_a, held_b)])):
                return False
            a, b = next_a, next_b

    def arguments(self, a, b):
        """An assertion gives its source file and line: the file counts by its name, the line not at all."""
        line = False
        for x, y in zip(a, b):
            if isinstance(x, tuple) and isinstance(y, tuple) and x[0] == "s" == y[0]:
                names = [re.split(r"[\\/]", t[1])[-1].lower() for t in (x, y)]
                if names[0] == names[1] and SOURCE.search(names[0]):
                    line = True
                    continue
            if not (line and isinstance(x, int) and isinstance(y, int)) and not self.value(x, y):
                return False
            line = False
        return True

    def receiver(self, a, b):
        stale = [isinstance(x, tuple) and x[0] == "lost" for x in (a, b)]
        return all(stale) or not any(stale) and self.value(a, b)
