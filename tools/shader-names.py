#!/usr/bin/env python3
"""Which shader each renderer constructor compiles, by the name the game's own enums give it (docs/systems/RENDERER.md, PLAN 4.8).

`Engine.PixelShaderMaterial` declares two script enums, `EPixelShader` and `EUniqueVertexShader`, and a material carries one value of
each. The renderer's `GetPixelShader` and `GetVertexShader` switch on those values, and every case makes one object whose constructor
compiles one program. So the number of the case names the constructor.

Where a type has more than one constructor, the case first asks for the pixel shader level (`major * 10 + minor`). Each case is
followed twice: at the level this console has, and at a level no Xbox has. A constructor only the second walk reaches never runs.

    shader-names.py --xbe DUMP/default.xbe [--build 3236=SYSTEM] --write-doc [--apply]
    shader-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sn = _load("stock_native_diff", "stock-native-diff.py")
lv = _load("lineage_vtable_names", "lineage-vtable-names.py")
INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT = os.path.join(INVENTORY, "shader_names.csv")
CONTROL = os.path.join(INVENTORY, "shader_names_control.csv")
ENUMS = os.path.join(INVENTORY, "enum_exports.csv")
DOC = os.path.join(lv.ROOT, "docs", "systems", "RENDERER.md")
MARK = ("<!-- generated:shader-names -->", "<!-- /generated:shader-names -->")
COLUMNS = ["stage", "type", "enum_name", "constructor", "name", "program", "version", "runs", "log"]

GET_PIXEL, GET_VERTEX = 0x2AF230, 0x2AE4E0   # UD3DRenderDevice::GetPixelShader / GetVertexShader
COMPILE = {0x2C0910: "pixel", 0x2C01E0: "vertex"}
LEVEL_FIELD = "+0x46c4]"
XBOX_LEVEL, PC_LEVEL = 11, 14                # the caps word is 0xffff0101, version 1.1; 14 is the level the cases ask for
VERSION = re.compile(rb"(x?[vp]s\.1\.[14])[ \t]*\r?\n")
SWITCH = {"pixel": ("EPixelShader", "FD3DPixelShader_%s"), "vertex": ("EUniqueVertexShader", "FD3DVertexShader_%s")}
# The words of the vertex log lines that tell two constructors of one type apart.
LOG = re.compile(r"creating new (.*?)\s*(?:vertex )?shader", re.I)
KIND = re.compile(r"\b(fallback dir|fallback point|\d[DP](?:_\d[DP])?)\b", re.I)


def enum_members(name):
    return next(r["entries"].split(",") for r in lv.read_csv(ENUMS) if r["enum"] == name and r["class"] == "PixelShaderMaterial")


class Image:
    def __init__(self, xbe, functions):
        self.xbe, self.functions = xbe, functions
        self.code = {}

    def body(self, va):
        if va not in self.code:
            size = self.functions[va][1]
            got = sn.disassemble({va: (va, self.xbe.read_va(va, size))})[va]
            self.code[va] = [(op, args, off, base) for op, args, off, base in got]
        return self.code[va]

    def target(self, va, args, base):
        return (int(args, 16) - base + va) & 0xFFFFFFFF if re.fullmatch(r"0x[0-9a-f]+", args) else None

    def text(self, va):
        return self.xbe.read_va(va, 1400).split(b"\0")[0]

    def wide(self, va):
        try:
            raw = self.xbe.read_va(va, 200).decode("utf-16-le", "replace").split("\0")[0]
        except KeyError:
            return ""
        return raw if len(raw) > 4 and raw.isascii() and raw.isprintable() else ""


def walk(body, start, level, target):
    """Calls and log lines reachable from `start` when the pixel shader level is `level`; every other branch goes both ways."""
    index = {off: i for i, (_o, _a, off, _b) in enumerate(body)}
    calls, seen, todo = [], set(), [(index[start], frozenset(), None, ())]
    while todo:
        i, held, compared, pushed = todo.pop()
        if i >= len(body) or (i, held, compared) in seen:
            continue
        seen.add((i, held, compared))
        op, args, _off, base = body[i]
        left, _, right = args.partition(",")
        if op == "cmp":
            compared = int(right, 16) if (left in held or left.endswith(LEVEL_FIELD)) and right.startswith("0x") else None
        elif op in ("test", "sub", "add", "and", "xor"):
            compared = None
        if op == "mov":
            held = held | {left} if right.endswith(LEVEL_FIELD) else held - {left}
        if op == "push" and args.startswith("0x") and int(args, 16) > 0x10000:
            pushed = pushed + (int(args, 16),)
        if op == "call":
            calls.append((target(args, base), pushed))
            held, compared = held - {"eax", "ecx", "edx"}, None
        if op == "ret":
            continue
        if op[0] == "j":
            to = index.get(target(args, base, inside=True))
            if op == "jl" and compared is not None:
                todo.append((to if level < compared else i + 1, held, None, pushed))
                continue
            if to is not None:
                todo.append((to, held, compared, pushed))
            if op == "jmp":
                continue
        todo.append((i + 1, held, compared, pushed))
    return calls


def cases(image, va):
    """{type: offset of its case in the body} from the switch's own instructions."""
    body = image.body(va)
    k = next(i for i, (op, args, _o, _b) in enumerate(body) if op == "jmp" and "*4+" in args)
    table = int(re.search(r"\+(0x[0-9a-f]+)\]", body[k][1]).group(1), 16)
    last = next(int(args.split(",")[1], 16) for op, args, _o, _b in reversed(body[:k]) if op == "cmp" and args.startswith("eax,0x"))
    byte = [re.search(r"\[eax\+(0x[0-9a-f]+)\]", args) for op, args, _o, _b in body[:k] if op == "movzx"]
    which = image.xbe.read_va(int(byte[-1].group(1), 16), last + 1) if byte else bytes(range(last + 1))
    jump = struct.unpack("<%dI" % (max(which) + 1), image.xbe.read_va(table, 4 * (max(which) + 1)))
    return {n + 1: jump[c] - va for n, c in enumerate(which)}


def programs(image, ctor):
    """(stage, [program address]) when `ctor` does nothing but compile shader source, else None."""
    if ctor not in image.functions or image.functions[ctor][1] > 160:
        return None
    body, found, stage = image.body(ctor), [], None
    for op, args, _o, base in body:
        if op == "call":
            stage = COMPILE.get(image.target(ctor, args, base))
        m = re.search(r"(?:^|,)(0x[0-9a-f]{6})$", args)
        if op in ("push", "mov") and m and VERSION.match(image.text(int(m.group(1), 16))):
            found.append(int(m.group(1), 16))
    return (stage, sorted(found)) if stage and found else None


def short(stage, member, ctor, siblings, log, version):
    """The enum member without its prefix, and what tells siblings apart: the log's light count, or the shader version."""
    name = member.split("_", 1)[1]
    if siblings > 1:
        kind = KIND.search(log)
        if stage == "vertex":
            name += "_" + kind.group(1).replace(" ", "_") if kind else "_%06x" % ctor
        elif version == "ps.1.4":
            name += "_ps14"
    return SWITCH[stage][1] % name


def runs(levels, version):
    if XBOX_LEVEL not in levels:
        return "never: needs level 14"
    return "yes" if version != "ps.1.4" else "no level test"


def generate(image):
    rows = []
    for stage, va in (("pixel", GET_PIXEL), ("vertex", GET_VERTEX)):
        members, found = enum_members(SWITCH[stage][0]), collections.OrderedDict()

        def target(args, base, inside=False, va=va):
            t = image.target(va, args, base)
            return t - va if inside and t is not None else t
        for number, at in sorted(cases(image, va).items()):
            reach = {}
            for level in (PC_LEVEL, XBOX_LEVEL):
                for to, pushed in walk(image.body(va), at, level, target):
                    if programs(image, to):
                        logs = [t for t in map(image.wide, pushed) if LOG.search(t)]
                        reach.setdefault(to, [set(), logs[-1] if logs else ""])[0].add(level)
            found[number] = reach
        for number, reach in found.items():
            if not reach:
                rows.append(dict.fromkeys(COLUMNS, "", ) | {"stage": stage, "type": number, "enum_name": members[number], "runs": "no case"})
            for ctor, (levels, log) in sorted(reach.items()):
                _stage, progs = programs(image, ctor)
                version = VERSION.match(image.text(progs[0])).group(1).decode()
                rows.append({"stage": stage, "type": number, "enum_name": members[number], "constructor": "0x%08x" % ctor,
                             "name": short(stage, members[number], ctor, len(reach), log, version),
                             "program": " ".join("0x%08x" % p for p in progs), "version": version,
                             "runs": runs(levels, version),
                             "log": LOG.search(log).group(1) if log else ""})
    return rows


# -- controls: facts the numbering does not use ------------------------------
BLEND = {"PS_ModulatedDistortion": b"mul", "PS_AdditiveDistortion": b"add", "PS_SubtractiveDistortion": b"sub"}
WORDS = {"BUMP": "Bump", "BUMPSPEC": "BumpSpecular", "BSP BUMP": "BumpBSP", "DISTORTION": "Distortion", "REFRACTION": "Refraction",
         "BLUR": "Blur", "SLUM": "Slum"}


def controls(image, rows, system):
    out = []
    text = {(r["enum_name"], r["version"]): image.text(int(r["program"].split()[0], 16)) for r in rows if r["program"]}
    got = [re.search(rb"\n(\w+) r0\.rgb, r1, r3\b", text[m, "ps.1.4"]) for m in BLEND]
    good = sum(g is not None and g.group(1) == op for g, op in zip(got, BLEND.values()))
    out.append({"control": "the three blended distortions blend with the operation their name says", "right": good, "wrong": len(BLEND) - good})
    steps = [len(re.findall(rb"mul_sat r2\.a|mul_sat r4\.rgb, r2\.aaa, r2\.aaa", text["PS_BumpSpecular%d" % n, "ps.1.4"])) for n in (16, 32, 64, 128)]
    out.append({"control": "each step from `PS_BumpSpecular16` to `128` squares the highlight once more",
                "right": sum(b - a == 1 for a, b in zip(steps, steps[1:])), "wrong": sum(b - a != 1 for a, b in zip(steps, steps[1:]))})
    words = {(r["type"], KIND.sub("", r["log"]).strip()) for r in rows if r["log"] and r["stage"] == "vertex"}
    members = enum_members(SWITCH["vertex"][0])
    words = {(t, w) for t, w in words if w in WORDS}
    good = sum(members[t] == "VS_" + WORDS[w] for t, w in words)
    out.append({"control": "the word in the vertex log line is the enum name", "right": good, "wrong": len(words) - good})
    if system:
        with open(os.path.join(system, "D3DDrv.dll"), "rb") as fh:
            data = fh.read()
        stock = {m for m in re.findall(rb"(?<=\0)ps\.1\.[14][ \t]*\r?\n[^\0]+", data)}
        ours = {t for (m, _v), t in text.items() if m.startswith("PS_Terrain")}
        out.append({"control": "the terrain programs are the pixel programs of UT2004's own `D3DDrv.dll`", "right": len(stock & ours),
                    "wrong": len(stock ^ ours)})
    return out


def evidence(r):
    return "inferred: the constructor %s makes for %s (%s %s); see tools/shader-names.py" % (
        "GetPixelShader" if r["stage"] == "pixel" else "GetVertexShader", r["enum_name"], SWITCH[r["stage"]][0], r["type"])


def getters():
    why = "inferred: finds or makes the %s shader of one %s value, as the export %s of UT2004's D3DDrv.dll does; see tools/shader-names.py"
    return [{"address": "0x%08x" % va, "name": "UD3DRenderDevice_" + n, "verdict": lv.NAMED, "why": why % (s, SWITCH[s][0], n)}
            for va, n, s in ((GET_VERTEX, "GetVertexShader", "vertex"), (GET_PIXEL, "GetPixelShader", "pixel"))]


def apply(rows, args):
    named = [{"address": r["constructor"], "name": r["name"], "verdict": lv.NAMED, "why": evidence(r)} for r in rows if r["constructor"]]
    lv.apply_names(named + getters(), args.functions, args.overrides, lambda r: r["why"])


def report(rows, control):
    out = ["| type | enum name | constructors | runs on the Xbox |", "|---:|---|---|---|"]
    for stage in SWITCH:
        groups = collections.OrderedDict()
        for r in rows:
            if r["stage"] == stage and r["constructor"]:
                groups.setdefault((r["type"], r["enum_name"]), []).append(r)
        for (number, member), got in groups.items():
            live = [r for r in got if r["runs"] == "yes"]
            answer = "yes" if len(live) == len(got) else "%d of %d" % (len(live), len(got)) if live else got[0]["runs"].partition(":")[0]
            out.append("| %s | `%s` | %s | %s |" % (number, member, ", ".join(
                "`%s` `%s`" % (r["constructor"], r["version"]) for r in got), answer))
    for stage in SWITCH:
        none = [r["enum_name"] for r in rows if r["stage"] == stage and r["runs"] == "no case"]
        out += ["", "No case in the %s switch (%d): %s." % (stage, len(none), ", ".join("`%s`" % n for n in none))]
    out += ["", "| control | right | wrong |", "|---|---:|---:|"]
    return "\n".join(out + ["| %(control)s | %(right)s | %(wrong)s |" % r for r in control])


def selftest():
    """cmp level,14 / jl low / call 100 / ret / low: call 200 / ret, with the level in a register and a push in between."""
    body = [("mov", "eax,DWORD PTR [esi+0x46c4]", 0, 0), ("cmp", "eax,0xe", 6, 0), ("push", "eax", 9, 0), ("jl", "0x20", 10, 0),
            ("call", "0x100", 12, 0), ("ret", "", 17, 0), ("call", "0x200", 0x20, 0), ("ret", "", 0x25, 0)]

    def target(args, base, inside=False):
        return int(args, 16) - base
    got = {lv_: [c for c, _p in walk(body, 0, lv_, target)] for lv_ in (11, 14)}
    bad = [] if got == {11: [0x200], 14: [0x100]} else ["walk %r" % got]
    if short("vertex", "VS_Bump", 1, 2, "Creating new 1D_3P BUMP vertex shader", "vs.1.1") != "FD3DVertexShader_Bump_1D_3P":
        bad.append("name")
    return bad


def check(args):
    bad, rows, names = selftest(), lv.read_csv(args.out), lv.function_names(args.functions)
    for stage, (enum, _p) in SWITCH.items():
        members = enum_members(enum)
        bad += ["%(stage)s %(type)s is not %(enum_name)s" % r for r in rows if r["stage"] == stage and members[int(r["type"])] != r["enum_name"]]
    bad += ["%(constructor)s is not %(name)s in the map" % r for r in rows
            if r["constructor"] and names.get(int(r["constructor"], 16), ("",))[0] != r["name"]]
    bad += ["%(name)s is used twice" % r for r, n in ((r, sum(q["name"] == r["name"] for q in rows)) for r in rows if r["name"]) if n > 1]
    bad += ["control fails: %(control)s" % r for r in lv.read_csv(args.control) if int(r["wrong"]) or not int(r["right"])]
    if bad:
        print("FAIL shader-names: " + "; ".join(bad[:8]))
        return 1
    ctors = [r for r in rows if r["constructor"]]
    print("ok   shader-names: %d constructors named, %d of them never run; synthetic cases pass"
          % (len(ctors), sum(r["runs"].startswith("never") for r in ctors)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--build", metavar="LABEL=SYSTEM")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--control", default=CONTROL)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out), lv.read_csv(args.control))
        print("ok   shader-names: the page matches the artifact" if ok else "FAIL shader-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe:
        ap.error("--xbe is required to generate")
    bad = selftest()
    if bad:
        sys.exit("selftest: " + "; ".join(bad))
    image = Image(_load("xbe", "xbe.py").Xbe(args.xbe), lv.function_names(args.functions))
    rows = generate(image)
    lv.write_csv(args.out, COLUMNS, rows)
    lv.write_csv(args.control, ["control", "right", "wrong"], controls(image, rows, args.build.partition("=")[2] if args.build else None))
    if args.apply:
        apply(rows, args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
