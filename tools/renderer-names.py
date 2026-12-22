#!/usr/bin/env python3
"""Names for the renderer's own functions, each with facts the code must show (docs/systems/RENDERER.md, PLAN 4.8).

`D3DDrv` exports little, so `tools/lineage-label-names.py` could name only bodies with literals of their own. The rest was read by
hand, and NAMES holds the result. Two kinds of name are kept apart:

* `epic`   UT2004 3236 has the name, as an export or as the label of an exception handler;
* `ours`   no stock build names it, so the name says what the body does.

Every row carries facts: what the body calls, who calls it, the slot of a method table that holds it, a constant it uses. A run
checks all of them against the image, and an `epic` name against the DLL. A wrong address or a moved body fails.

    renderer-names.py --xbe DUMP/default.xbe --build 3236=SYSTEM --write-doc [--apply]
    renderer-names.py --check | --check-doc             # committed artifact, no dump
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


lm = _load("lineage_map_adds", "lineage-map-adds.py")
lv, sn = lm.lv, lm.sn
OUT = os.path.join(lv.ROOT, "inventory", "renderer_names.csv")
DOC = os.path.join(lv.ROOT, "docs", "systems", "RENDERER.md")
MARK = ("<!-- generated:renderer-names -->", "<!-- /generated:renderer-names -->")
COLUMNS = ["address", "size", "name", "origin", "facts", "verdict"]
ADDED, NAMED, LABEL = "added", "named", "keeps its label"
TAG = "a renderer function read by hand"
PLACEHOLDER = re.compile(r"^(FUN_|\w+_vt\d+$)")
LABELLED = re.compile(r"^(D3DDrv|Core|Engine)_[DU]\w+$")

INTERFACE, DEVICE = 0x52BBF8, 0x52B460  # the method tables of FD3DRenderInterface and UD3DRenderDevice
RI, DEV, STATE = "FD3DRenderInterface_", "UD3DRenderDevice_", "FD3DDeferredState_"

# address, name, origin, facts. `ri N` and `dev N` are slots; `calls`, `from` and `uses` take an address, a symbol or a constant.
NAMES = [
    # the device's methods: 3236's table, two slots further on
    (0x2B1970, DEV + "Init", "epic", "dev 31; calls _Direct3D_GetAdapterIdentifier@12"),
    (0x2B27F0, DEV + "SetRes", "epic", "dev 32; calls UD3DRenderDevice_UnSetRes"),
    (0x2AE340, DEV + "Exit", "epic", "dev 33; calls _D3DDevice_PersistDisplay@0"),
    (0x2B3940, DEV + "Flush", "epic", "dev 34; calls 0x2be040"),
    (0x2AE320, DEV + "FlushResource", "epic", "dev 35; calls 0x2ae2d0"),
    (0x2AEE40, DEV + "ResourceCached", "epic", "dev 36; calls 0x2ae2d0"),
    (0x2AEE80, DEV + "UpdateGamma", "epic", "dev 37; calls _D3DDevice_SetGammaRamp@8"),
    (0x2AE350, DEV + "RestoreGamma", "epic", "dev 38; calls _D3DDevice_SetGammaRamp@8"),
    (0x2B05F0, DEV + "Lock", "epic", "dev 39; calls 0x2b5250"),
    (0x2AEFB0, DEV + "Unlock", "epic", "dev 40; calls 0x2b5330"),
    (0x2AF170, DEV + "Present", "epic", "dev 41; calls 0x451b20"),
    (0x2B06E0, DEV + "ReadPixels", "epic", "dev 42; calls _D3DDevice_GetBackBuffer2@4"),
    (0x2B3810, DEV + "SetEmulationMode", "epic", "dev 43; calls _Direct3D_GetDeviceCaps@12"),
    (0x2AE460, DEV + "GetRenderCaps", "epic", "dev 44; uses +0x46c4"),
    (0x2AE3E0, DEV + "SupportsTextureFormat", "epic", "dev 49"),
    (0x2AEE30, DEV + "InitRenderState", "ours", "dev 47; calls 0x2bbb60"),
    (0x2AE2D0, DEV + "GetCachedResource", "epic", "from 0x2ae320; from 0x2aee40; from 0x2b98a0"),
    # the render interface's methods
    (0x2B81E0, RI + "PopRenderTarget", "ours", "ri 3; uses +0x4e7b8"),
    (0x2BB120, RI + "GetRenderTarget", "ours", "ri 4; uses +0x4e7b8"),
    (0x2B53B0, RI + "SetViewport", "epic", "ri 6; calls _D3DDevice_SetViewport@4"),
    (0x2B62B0, RI + "Clear", "epic", "ri 7; calls _D3DDevice_Clear@24"),
    (0x2B5A80, RI + "SetRenderStateNow", "ours", "ri 9; calls 0x2bb8c0"),
    (0x2B5A90, RI + "SetVertexShaderConstant", "ours", "ri 10; calls @D3DDevice_SetVertexShaderConstant1Fast@8"),
    (0x2B84E0, RI + "PushHit", "epic", "ri 11; calls FArray_Realloc"),
    (0x2B5580, RI + "SetTransform", "epic", "ri 22; calls 0x2bb7f0"),
    (0x2B9D70, RI + "SetMaterial", "epic", "ri 23; calls FD3DRenderInterface_SetShaderMaterial; calls FD3DRenderInterface_SetTerrainMaterial"),
    (0x2B5390, RI + "IsTargetBackBuffer", "ours", "ri 25; uses +0x40d0"),
    (0x2B5620, RI + "EnableStencil", "ours", "ri 26; calls 0x2bb740; uses 0x10"),
    (0x2B5650, RI + "EnableZ", "ours", "ri 27; calls 0x2bb740; uses 0x2"),
    (0x2B57B0, RI + "GetPrecacheMode", "ours", "ri 28; uses +0x4edc8"),
    (0x2B57A0, RI + "SetPrecacheMode", "ours", "ri 30; uses +0x4edc8"),
    (0x2BB190, RI + "CreateCopyTarget", "ours", "ri 46; calls 0x2b98a0; uses +0x4eee8"),
    (0x2B57C0, RI + "GetStagesUsed", "ours", "ri 45; uses +0x48"),
    (0x2BB150, RI + "GetCopyTarget", "ours", "ri 48; uses +0x4eee8"),
    (0x2BB160, RI + "SetCopyTarget", "ours", "ri 49; uses +0x4eee8"),
    (0x2BB170, RI + "RequestBackBufferCopy", "ours", "ri 51; uses +0x4eee4"),
    (0x2BB180, RI + "IsBackBufferCopyRequested", "ours", "ri 52; uses +0x4eee4"),
    (0x2B9750, RI + "GetBackBufferMaterial", "ours", "ri 53; uses +0x40d0"),
    (0x2B57F0, RI + "AddVertexShaderFlags", "ours", "ri 62; uses +0x54158"),
    (0x2B9A60, RI + "CopyBackBuffer", "ours", "ri 50; calls _D3DDevice_CopyRects@20; uses +0x4eee8"),
    (0x2B5250, RI + "Locked", "epic", "from 0x2b05f0"),
    (0x2B5330, RI + "Unlocked", "epic", "from 0x2aefb0"),
    (0x2B5C20, RI + "SetMaterialBlending", "epic", "from 0x2b7560; calls UD3DRenderDevice_GetPixelShader"),
    (0x2B98A0, RI + "CacheTexture", "epic", "calls 0x2be490; calls 0x2be570; from FD3DRenderInterface_EnableLighting"),
    (0x2A8DD0, RI + "SetParticleMaterial", "epic", "from 0x2b9d70; calls 0x2b98a0"),
    (0x2A9960, RI + "ApplyFinalBlend", "epic", "from FD3DRenderInterface_SetShaderMaterial; from FD3DRenderInterface_SetSimpleMaterial; uses +0x48"),
    (0x2ACB90, RI + "HandleCombinedMaterial", "epic", "calls 0x2acb90; calls 0x2abaa0; from FD3DRenderInterface_SetSimpleMaterial"),
    (0x2A76D0, RI + "SetPixelShaderMaterial", "ours", "from 0x2b9d70; calls Cast_UPSBump; calls Cast_UPSSimple"),
    (0x2A25F0, RI + "SetMaterialVertexShader", "ours", "from 0x2a76d0; calls UD3DRenderDevice_GetVertexShader; uses +0x51"),
    (0x2A9890, RI + "SetStageTexture", "ours", "calls 0x2b98a0; from FD3DRenderInterface_SetTerrainMaterial"),
    (0x2B9BB0, "ctor_FD3DRenderInterface", "ours", "uses 0x52bbf8; from ctor_D3DRenderDevice"),
    (0x2B4DB0, "dtor_FD3DRenderInterface", "ours", "from dtor_D3DRenderDevice; calls ??_M@YGXPAXIHP6EX0@Z@Z"),
    # the render state that is written first and sent to the hardware on the next draw
    (0x2BBB60, STATE + "Init", "epic", "calls _D3DDevice_SetRenderState_ZEnable@4; calls _D3DDevice_SetIndices@8"),
    (0x2BC350, "FD3DInternalState_Commit", "epic", "from 0x2b7560; calls _D3DDevice_SetPixelShader@4"),
    (0x2BD6F0, "FD3DInternalState_MiniCommit", "ours", "from 0x2b7560; calls 0x2bc2f0"),
    (0x2BC2F0, "FD3DInternalState_CommitStreams", "ours", "calls _D3DDevice_SetStreamSource@12"),
    (0x2BB740, STATE + "SetRenderState", "ours", "from FD3DRenderInterface_SetCullMode; uses +0x4"),
    (0x2BB750, STATE + "SetTextureStageState", "ours", "from 0x2b5c20; uses +0x80"),
    (0x2BB770, STATE + "SetVertexShader", "ours", "from FD3DRenderInterface_SetVertexStreams; uses +0xafc"),
    (0x2BB780, STATE + "SetPixelShader", "ours", "from 0x2b5c20; uses +0xb00"),
    (0x2BB790, STATE + "SetStreamSource", "ours", "from FD3DRenderInterface_SetVertexStreams; uses +0xb14"),
    (0x2BB7B0, STATE + "SetIndices", "ours", "from FD3DRenderInterface_SetIndexBuffer; uses +0xb94"),
    (0x2BB7D0, STATE + "SetTexture", "ours", "from 0x2b5c20; uses +0xb9c"),
    (0x2BB7F0, STATE + "SetTransform", "ours", "from 0x2b5c20; uses +0x3a0"),
    (0x2BB860, STATE + "EnableLight", "ours", "from FD3DRenderInterface_SetLight; uses +0xbbc"),
    (0x2BB890, STATE + "DisableLights", "ours", "calls _D3DDevice_LightEnable@8; uses +0xbbc"),
    (0x2BB8C0, STATE + "SetRenderStateNow", "ours", "calls _D3DDevice_SetRenderState_PSTextureModes@4"),
    (0x2BD9C0, STATE + "ReleaseStream", "ours", "calls _D3DDevice_SetStreamSource@12; from 0x2bfaf0"),
    (0x2BDCD0, STATE + "DeleteVertexShader", "ours", "calls _D3DDevice_DeleteVertexShader@4; from 0x2c0400"),
    (0x2BDD10, STATE + "DeletePixelShader", "ours", "calls _D3DDevice_DeletePixelShader@4; from 0x2be040"),
    # the resource classes
    (0x2BE330, "ctor_FD3DResource", "epic", "uses 0x52be68; from 0x2be490; from 0x2bf900; from 0x2c04d0"),
    (0x2BE3F0, "dtor_FD3DResource", "ours", "uses 0x52be68; from 0x2be4d0"),
    (0x2C12E0, "deleting_dtor_FD3DResource", "ours", "in 0x52be68; calls 0x2be3f0"),
    (0x2BE490, "ctor_FD3DTexture", "ours", "uses 0x52be7c; calls 0x2be330"),
    (0x2BE4D0, "dtor_FD3DTexture", "ours", "uses 0x52be7c; calls 0x2be3f0"),
    (0x2C1310, "deleting_dtor_FD3DTexture", "ours", "in 0x52be7c; calls 0x2be4d0"),
    (0x2BE570, "FD3DTexture_Cache", "epic", "from 0x2b98a0; from FD3DRenderInterface_SetRenderTarget"),
    (0x2BDE60, "FD3DTexture_GetSize", "ours", "in 0x52be7c 4; calls 0x2bdda0"),
    (0x2BDE20, "FD3DTexture_ReleaseTexture", "ours", "from 0x2be570; uses +0x38"),
    (0x2BDE40, "FD3DTexture_ReleaseCubeTexture", "ours", "from 0x2be570; uses +0x3c"),
    (0x2BF900, "ctor_FD3DVertexStream", "ours", "uses 0x52c2b8; from FD3DRenderInterface_SetVertexStreams"),
    (0x2BF930, "dtor_FD3DVertexStream", "ours", "uses 0x52c2b8; calls 0x2be3f0"),
    (0x2C1340, "deleting_dtor_FD3DVertexStream", "ours", "in 0x52c2b8; calls 0x2bf930"),
    (0x2BF960, "FD3DVertexStream_Cache", "epic", "from FD3DRenderInterface_SetVertexStreams; calls _D3DDevice_CreateVertexBuffer2@4"),
    (0x2BE000, "FD3DVertexStream_GetSize", "ours", "in 0x52c2b8 4; in 0x52c76c 4; uses +0x34"),
    (0x2C04D0, "ctor_FD3DIndexBuffer", "ours", "uses 0x52c498; from FD3DRenderInterface_SetIndexBuffer"),
    (0x2C0500, "dtor_FD3DIndexBuffer", "ours", "uses 0x52c498; calls 0x2be3f0"),
    (0x2C13D0, "deleting_dtor_FD3DIndexBuffer", "ours", "in 0x52c498; calls 0x2c0500"),
    (0x2C0530, "FD3DIndexBuffer_Cache", "epic", "from FD3DRenderInterface_SetIndexBuffer; calls _D3DDevice_CreateIndexBuffer2@4"),
    (0x2BE010, "FD3DIndexBuffer_GetSize", "ours", "in 0x52c498 4; in 0x52c780 4; uses +0x34"),
    (0x2C1090, "ctor_FD3DDynamicVertexStream", "epic", "uses 0x52c76c; calls 0x2bfaf0; from FD3DRenderInterface_SetDynamicStream"),
    (0x2C13A0, "dtor_FD3DDynamicVertexStream", "ours", "calls 0x2be3f0; from 0x2c1370"),
    (0x2C1370, "deleting_dtor_FD3DDynamicVertexStream", "ours", "in 0x52c76c; calls 0x2c13a0"),
    (0x2BFAF0, "FD3DDynamicVertexStream_Reallocate", "epic", "calls _D3DDevice_CreateVertexBuffer2@4; from 0x2bfbc0"),
    (0x2BFBC0, "FD3DDynamicVertexStream_AddVertices", "epic", "from FD3DRenderInterface_SetDynamicStream; calls _D3DVertexBuffer_Lock2@8"),
    (0x2C1100, "ctor_FD3DDynamicIndexBuffer", "epic", "uses 0x52c780; calls 0x2c0650; from FD3DRenderInterface_SetDynamicIndexBuffer"),
    (0x2C1430, "dtor_FD3DDynamicIndexBuffer", "ours", "calls 0x2be3f0; from 0x2c1400"),
    (0x2C1400, "deleting_dtor_FD3DDynamicIndexBuffer", "ours", "in 0x52c780; calls 0x2c1430"),
    (0x2C0650, "FD3DDynamicIndexBuffer_Reallocate", "epic", "calls _D3DDevice_CreateIndexBuffer2@4; from 0x2c0740"),
    (0x2C0740, "FD3DDynamicIndexBuffer_AddIndices", "epic", "from FD3DRenderInterface_SetDynamicIndexBuffer"),
    (0x2C0400, "dtor_FD3DVertexShader", "epic", "from 0x2b3940; calls 0x2bdcd0; uses +0x40c0"),
    (0x2BE040, "dtor_FD3DPixelShader", "epic", "from 0x2b3940; calls 0x2bdd10"),
    # helpers each source file has its own copy of
    (0x2AE130, "D3DRenderDevice_GetFormatBits", "ours", "from 0x2b27f0"),
    (0x2BDDA0, "D3DResource_GetFormatBits", "ours", "from 0x2c0c50; from 0x2bde60"),
    (0x2AFDA0, "D3DRenderDevice_D3DError", "ours", "calls FString_Printf; from 0x2b1970"),
    (0x2B7AA0, "D3DRenderInterface_D3DError", "ours", "calls FString_Printf"),
    (0x2BE080, "D3DResource_D3DError", "ours", "calls FString_Printf; from 0x2be570"),
    (0x2B8AD0, "D3DRenderInterface_DescribeStageArg", "ours", "calls 0x2b8c20"),
    (0x2B8C20, "D3DRenderInterface_DescribeStageOp", "ours", "calls 0x2b8ad0"),
]
# The template that walks down a chain of modifiers to the first material of one class; the cast says which.
NAMES += [(va, "FindBaseMaterial_" + c, "ours", "calls Cast_UModifier; calls Cast_UTexModifier; calls Cast_" + c) for va, c in (
    (0x2AAFF0, "UVertexColor"), (0x2AB380, "UConstantMaterial"), (0x2AB710, "UBitmapMaterial"), (0x2ABAA0, "UCombiner"),
    (0x2ABE30, "UPixelShaderMaterial"), (0x2AC1C0, "UTexture"), (0x2AC550, "UShader"), (0x2BA670, "UTerrainMaterial"),
    (0x2BAA00, "UParticleMaterial"), (0x2BAD90, "UProjectorMaterial"))]


class Image:
    """Bodies by address, with the calls in and out of each."""

    def __init__(self, xbe, functions, sizes):
        self.xbe, self.names = xbe, {va: n for va, (n, _s) in functions.items()}
        every = {va: n for va, (_n, n) in functions.items() if n > 0} | sizes
        self.code = sn.disassemble({va: (va, xbe.read_va(va, n)) for va, n in every.items()})
        self.calls, self.callers = collections.defaultdict(set), collections.defaultdict(set)
        for va, body in self.code.items():
            for op, args, _off, base in body:
                if (op == "call" or op == "jmp") and re.fullmatch(r"0x[0-9a-f]+", args):
                    to = (int(args, 16) - base + va) & 0xFFFFFFFF
                    self.calls[va].add(to)
                    self.callers[to].add(va)

    def holds(self, va, fact):
        kind, _, rest = fact.partition(" ")
        if kind in ("calls", "from"):
            got = (self.calls if kind == "calls" else self.callers)[va]
            return int(rest, 16) in got if rest.startswith("0x") else rest in {self.names.get(t) for t in got}
        if kind in ("ri", "dev", "in"):
            table, slot = {"ri": INTERFACE, "dev": DEVICE}.get(kind), rest
            if kind == "in":
                table, _, slot = rest.partition(" ")
                table = int(table, 16)
            return struct.unpack("<I", self.xbe.read_va(table + 4 * int(slot or 0), 4))[0] == va
        if kind == "uses":
            want = re.compile(re.escape(rest) + r"\]" if rest[0] == "+" else r"(?:^|,)%s$" % rest)
            return any(want.search(args) for _op, args, _o, _b in self.code[va])
        raise ValueError(fact)


def stock_names(directory):
    """Every Class_Method 3236's D3DDrv names, by export or label. A constructor's label repeats its class."""
    with open(os.path.join(directory, "D3DDrv.dll"), "rb") as fh:
        data = fh.read()
    text = " ".join(m.decode("utf-16-le") for m in re.findall(rb"(?:[\x20-\x7e]\0){6,}", data))
    out = {("F" + c if c.startswith("3D") else c, m) for c, m in re.findall(r"([FU]?\w?3D\w+)::(~?\w+)", text)}
    out |= {(c.decode(), m.decode()) for m, c in re.findall(rb"\?(\w+)@(UD3DRenderDevice)@@", data)}
    names = set()
    for c, m in out:
        names.add("ctor_" + c if m == c else "dtor_" + c if m == "~" + c else "%s_%s" % (c, m))
    return names


def generate(args):
    # What an earlier run of this tool added must not stand in its way.
    own = {int(r["address"], 16) for r in lv.read_csv(lm.BOUNDARIES) if r["action"] == "add" and TAG in r["evidence"]}
    functions = {va: f for va, f in lv.function_names(args.functions).items() if va not in own}
    xbe = _load("xbe", "xbe.py").Xbe(args.xbe)
    new = [va for va, *_r in NAMES if va not in functions]
    inside = {va: next((h for h, (_n, n) in functions.items() if h < va < h + n), None) for va in new}
    if any(inside.values()):
        sys.exit("inside another body: %s" % [hex(v) for v, h in inside.items() if h])
    # A body whose head the map lacks ends inside a fragment the map has: the fragment's own start is no limit for it.
    tails = {0x2B84E0: 0x2B8505, 0x2B9D70: 0x2B9E70}
    sizes = lm.measure(new, xbe.read_va, lm.limits(new, {va: f for va, f in functions.items() if va not in tails.values()}))
    missing = [hex(va) for va in new if not sizes.get(va)]
    if missing:
        sys.exit("no certain end: %s" % missing)
    image = Image(xbe, functions, sizes)
    stock = stock_names(args.build.partition("=")[2])
    rows, bad = [], []
    for va, name, origin, facts in sorted(NAMES):
        bad += ["%#x %s: %s" % (va, name, f) for f in facts.split("; ") if not image.holds(va, f)]
        bare = name.replace("FD3DRenderInterface_PushHit", "UD3DRenderDevice_PushHit")  # Epic's label has the wrong class
        if (origin == "epic") != (bare in stock):
            bad.append("%s is %sa stock name" % (name, "" if bare in stock else "not "))
        old = functions.get(va, ("", 0))[0]
        verdict = ADDED if va in new else LABEL if LABELLED.match(old) else NAMED if PLACEHOLDER.match(old) or old == name else "refused: " + old
        rows.append({"address": "0x%08x" % va, "size": functions[va][1] if va in functions else sizes[va], "name": name, "origin": origin,
                     "facts": facts, "verdict": verdict})
    bad += ["two rows for %s" % n for n, k in collections.Counter(r["name"] for r in rows).items() if k > 1]
    if bad:
        sys.exit("renderer-names: facts that do not hold:\n  " + "\n  ".join(bad))
    return rows, {t: h for h, t in tails.items() if t in functions}


def evidence(r):
    return "%s: %s%s; see tools/renderer-names.py" % (TAG, "3236 has this name; " if r["origin"] == "epic" else "the name is descriptive; ",
                                                     r["facts"].replace("ri ", "render interface slot ").replace("dev ", "render device slot "))


def edit_rows(path, edit):
    """Rewrite the lines whose first cell `edit` has an answer for; every other byte stays."""
    with open(path, newline="") as fh:
        lines = fh.readlines()
    for k, line in enumerate(lines):
        cells = line.split(",", 3)
        new = edit(cells)
        if new is not None:
            lines[k] = new
    with open(path, "w", newline="") as fh:
        fh.writelines(lines)


def apply(rows, tails, args, evidence=evidence, tool="renderer-names.py"):
    """The map takes one repair per address. So a placeholder that a repair put there is renamed in that repair's own row, and a
    repair of a fragment gives way to the row that drops the fragment."""
    actions = {r["address"]: r["action"] for r in lv.read_csv(lm.BOUNDARIES)}
    names = lv.function_names(args.functions)
    todo = {r["address"]: r for r in rows if r["verdict"] == NAMED and names.get(int(r["address"], 16), ("",))[0] != r["name"]}
    placed = {a: (names[int(a, 16)][0], r["name"]) for a, r in todo.items() if actions.get(a) == "add"}
    lv.apply_names([dict(r, verdict=lv.NAMED) for a, r in todo.items() if a not in placed or placed[a][0].startswith("FUN_")],
                   args.functions, args.overrides, lambda r: "inferred: " + evidence(r))
    drops = {"0x%08x" % t: "0x%08x,drop,0x%08x,,the middle of the body at 0x%08x; see tools/%s\n" % (t, h, h, tool) for t, h in tails.items()}

    def boundary(cells):
        a = cells[0]
        if a in drops:
            return drops.pop(a)
        return ",".join([a, "add", placed[a][1], cells[3]]) if a in placed else None

    def override(cells):
        old, new = placed.get(cells[0].lower(), ("", ""))
        if not new or cells[1] != old:
            return None
        lead, rest = "inferred: " + evidence(todo[cells[0].lower()]), ",".join(cells[2:])
        quote = '"' if rest.startswith('"') else ""
        return "%s,%s,%s%s; %s" % (cells[0], new, quote, lead, rest[len(quote):])
    edit_rows(lm.BOUNDARIES, boundary)
    edit_rows(args.overrides, override)
    edit_rows(args.functions, lambda c: ",".join([c[0], placed[c[0]][1]] + c[2:]) if c[1:2] == list(placed.get(c[0], ("",))[:1]) else None)
    overrides = {r["address"].lower() for r in lv.read_csv(args.overrides)}
    with open(lm.BOUNDARIES, "a", newline="") as b, open(args.overrides, "a", newline="") as o:
        b.writelines(drops.values())
        bw, ow = csv.writer(b, lineterminator="\n"), csv.writer(o, lineterminator="\r\n")
        for r in rows:
            if r["verdict"] == ADDED and r["address"] not in actions:
                why = "%s; %s bytes to the return or jump no branch passes" % (evidence(r), r["size"])
                bw.writerow([r["address"], "add", r["name"], r["size"], why])
                if r["address"] not in overrides:
                    ow.writerow([r["address"], r["name"], "added to the map by symbols/xbe_boundaries.csv: " + why] + [""] * 6 + [r["size"]])
            elif r["address"] in todo and r["address"] not in actions and PLACEHOLDER.match(names[int(r["address"], 16)][0]) \
                    and not names[int(r["address"], 16)][0].startswith("FUN_"):
                bw.writerow([r["address"], "rename", r["name"], "", evidence(r)])


def report(rows):
    out = ["| address | name | origin | in the map |", "|---|---|---|---|"]
    out += ["| `%(address)s` | `%(name)s` | %(origin)s | %(verdict)s |" % r for r in rows]
    n = collections.Counter((r["origin"], r["verdict"]) for r in rows)
    out += ["", "| origin | named | added | keeps its label |", "|---|---:|---:|---:|"]
    return "\n".join(out + ["| %s | %d | %d | %d |" % (o, n[o, NAMED], n[o, ADDED], n[o, LABEL]) for o in ("epic", "ours")])


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    want = {"0x%08x" % va: (name, origin, facts) for va, name, origin, facts in NAMES}
    bad = [] if {r["address"]: (r["name"], r["origin"], r["facts"]) for r in rows} == want else ["the artifact is not the table in the tool"]
    for r in rows:
        name, size = names.get(int(r["address"], 16), ("", 0))
        if size != int(r["size"]) or (name != r["name"] if r["verdict"] != LABEL else not LABELLED.match(name)):
            bad.append("%(address)s is not %(name)s in the map" % r)
    if bad:
        print("FAIL renderer-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   renderer-names: %d functions, %d with a name of 3236" % (len(rows), sum(r["origin"] == "epic" for r in rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--build", metavar="LABEL=SYSTEM")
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
        print("ok   renderer-names: the page matches the artifact" if ok else "FAIL renderer-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.build:
        ap.error("--xbe and --build are required to generate")
    rows, tails = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        apply(rows, tails, args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
