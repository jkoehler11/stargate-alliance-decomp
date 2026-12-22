#!/usr/bin/env python3
"""Names for the last unnamed functions of the game modules, each with facts the code must show (docs/NATIVE_NOTES.md, PLAN 4.6).

PLAN 4 asks for no unnamed function in `stargategame` and `stargatevehicles`. `inventory/function_modules.csv` files every unnamed
function under `(unnamed)`, so the count was always zero. By address, 52 of them lie inside the runs of the two modules. They were read by hand,
and NAMES holds the result, as `tools/renderer-names.py` does for the renderer. The origin says where the name is from:

* `stock`   a client of UT2004 3236 names it, or the base class's method in the same slot;
* `script`  the script declares the native function, and its `exec` wrapper calls this body;
* `ours`    nothing names it, so the name says what the body does.

A run checks every fact against the image. A wrong address or a moved body fails.

    game-names.py --xbe DUMP/default.xbe --write-doc [--apply]
    game-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import collections
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn = _load("renderer_names", "renderer-names.py")
lm, lv = rn.lm, rn.lv
OUT = os.path.join(lv.ROOT, "inventory", "game_names.csv")
DOC = os.path.join(lv.ROOT, "docs", "NATIVE_NOTES.md")
MARK = ("<!-- generated:game-names -->", "<!-- /generated:game-names -->")
COLUMNS = ["address", "size", "name", "origin", "facts", "does"]
TAG = "a game function read by hand"
# The runs of the two modules in the image: every function in one is theirs, or a copy of a header's function made for them.
RUNS = [(0x18390, 0x18950), (0x22B30, 0x246D0), (0x25B90, 0x25D50), (0x26930, 0x27850), (0x30BE20, 0x323470)]

ARC, READER, HUD = "FFileManagerArc_", "FFileManagerArc_FFileReaderArc_", "StargateHUD_"
# address, name, origin, facts, what it does. `in T N` is slot N of the table at T; `calls`, `from` and `uses` as in the renderer's.
NAMES = [
    # Epic's file manager for .arc archives, compiled into this module from Core\Inc\FFileManagerArc.h
    (0x275C0, ARC + "Init", "stock", "in 0x4d0d80 0; calls 0x27670; calls 0x276c0", "opens the archive and reads its header and file list"),
    (0x26B50, ARC + "CreateFileReader", "stock", "in 0x4d0d80 1; calls 0x26cf0; uses 0x4d0de8", "a reader for a file in the archive, or the real file"),
    (0x27040, ARC + "FindFiles", "stock", "in 0x4d0d80 12; calls WildcardMatch", "adds the archive's matching files to the real ones"),
    (0x26CF0, ARC + "FindItem", "ours", "calls 0x26ea0; calls WildcardMatch; from 0x26b50", "the entry of a file name in the archive"),
    (0x26EA0, ARC + "ToArchivePath", "ours", "uses 0x4d0e90; from 0x26cf0; from 0x27040", "`..\\X` becomes `X`, anything else `System\\...`"),
    (0x27320, ARC + "FromArchivePath", "ours", "uses 0x4c9790; uses 0x4d0ea0; from 0x27040", "the way back from an archive path"),
    (0x26CA0, "deleting_dtor_FFileManagerArc_FFileReaderArc", "stock", "in 0x4d0de8 0; calls 0x26cd0", "deletes a reader"),
    (0x26CD0, "dtor_FFileManagerArc_FFileReaderArc", "stock", "uses 0x4d0de8; from 0x26ca0", "forgets the reader the archive was last used by"),
    (0x26C30, READER + "Serialize", "stock", "in 0x4d0de8 1; uses 0x4d0e7c", "reads from the file's place in the archive"),
    (0x27670, "FArchiveHeader_Serialize", "ours", "from 0x275c0; calls 0x37110", "`operator<<` of the archive's header, five numbers"),
    (0x276C0, "TArray_FArchiveItem_Serialize", "stock", "from 0x275c0; calls 0x277a0; calls 0x277e0", "`operator<<` of the archive's file list"),
    (0x277A0, "FArchiveItem_Serialize", "ours", "from 0x276c0; calls 0x370e0", "`operator<<` of one entry, a name and three numbers"),
    (0x277E0, "TArray_FArchiveItem_Empty", "stock", "from 0x276c0; calls FArray_Realloc", "empties the file list"),
    (0x272D0, "FString_Equals", "ours", "calls appStricmp; from 0x27040; from UMovie_execPlay", "`==` of two strings, case ignored"),
    # vehicles
    (0x30C440, "AAlkeshLandingZone_DrawGroundLine", "ours", "in 0x4ce3e8 123; calls FLineBatcher_DrawLine", "traces down and draws a line to the ground"),
    (0x30D680, "ADeathGlider_SteerVehicle", "stock", "in 0x4cf0f8 135; calls FVector_Rotation; uses +0xda0",
     "turns towards a direction at the throttle the AI wants; `moveToward` calls the slot"),
    (0x30D3D0, "DeathGlider_HeadingAngle", "ours", "from DeathGlider_vt140; from ADeathGlider_UpdateVehicle", "the angle of a direction"),
    (0x30D410, "DeathGlider_FindDeltaAngle", "ours", "from DeathGlider_vt140; from ADeathGlider_UpdateVehicle", "the shorter way between two angles"),
    (0x30D460, "DeathGlider_UnwindHeading", "ours", "from DeathGlider_vt140; from ADeathGlider_UpdateVehicle", "an angle brought within half a turn"),
    (0x312EE0, "StargateCopter_FindDeltaAngle", "ours", "from AStargateCopter_UpdateVehicle", "the copter's copy"),
    (0x312F30, "StargateCopter_UnwindHeading", "ours", "from AStargateCopter_UpdateVehicle", "the copter's copy"),
    (0x30D810, "ADeathGlider_UpdateKValuesFromActor", "script",
     "from ADeathGlider_execUpdateKValuesFromActor; calls MdtBodySetTransform; calls MdtBodySetLinearVelocity",
     "gives the Karma body the actor's place and speed and stops its spin"),
    (0x3131A0, "AStargateCopter_UpdateKValuesFromActor", "script",
     "from AStargateCopter_execUpdateKValuesFromActor; calls MdtBodySetTransform; calls MdtBodySetLinearVelocity", "the copter's copy"),
    (0x313170, "AStargateCopter_DisableKarmaBody", "ours", "from AAlkeshBomber_Tick; from ATeltak_Tick; calls MdtBodyDisable", "puts the Karma body to sleep"),
    (0x314510, "AStargateHover_PackState", "stock", "in 0x4cec80 140; calls AActor_KGetRigidBodyState; uses +0xdf0",
     "copies the body's state to `CraftState` for the network"),
    (0x3142A0, "AStargateHover_BlendAnimChannels", "ours", "in 0x4cec80 141; calls USkeletalMeshInstance_BlendToAlpha", "blends channels 1 and 2 of the mesh"),
    (0x3152E0, "DeathGlider_InitMoveNames", "ours", "from ADeathGlider_moveToward; uses 0x53b5f0; uses 0x53b5c8",
     "registers the names of the two events `moveToward` sends"),
    (0x310010, "StargateHUD_lookup_11", "ours", "uses 0x599ea8; calls appStrcmp", "one more copy of the native lookup of `StargateHUD`; no caller"),
    # camera effects
    (0x316B70, "USGScreenDOF_FocusOnActor", "ours", "from USGScreenDOF_PostRender; uses +0x50; uses +0x58", "sets the focus range around `FocusActor`"),
    (0x316CB0, "USGScreenDOF_FocusAtDistance", "ours", "from USGScreenDOF_PostRender; uses +0x54; uses +0x58", "sets the focus range at `FocusDistance`"),
    (0x316F30, "USGScreenMotionBlur_FreeTargets", "ours", "in 0x4c7fa0 32", "frees the render targets"),
    (0x317090, "USGScreenEmissiveWithBloom_FreeTargets", "ours", "in 0x4c80a8 32; uses +0x80", "calls slot 32 of its two effects"),
    (0x317790, "USGScreenBloom_FreeTargets", "ours", "in 0x4ce360 32; uses +0x70", "frees the render targets"),
    (0x317AD0, "USGScreenEmissive_FreeTargets", "ours", "in 0x4ce2d8 32", "frees the render targets"),
    (0x3176F0, "USGScreenBloom_SelectFilter", "script", "from USGScreenBloom_execSelectFilter; uses 0x53b77c; uses +0x70",
     "goes to the next `FilterType`; the filter the script asks for is ignored"),
    (0x319970, "ctor_SGScreenBloom", "ours", "uses 0x4ce360; calls ctor_Object", "the constructor with a filter type; no caller"),
    (0x319300, "USGScreenSniperOverlay_SetLuminanceMaterials", "ours", "from USGScreenSniperOverlay_PostRender; calls 0x1f2100",
     "makes and sets the materials that index a texture by brightness"),
    (0x318C90, "SGCameraEffects_SetLuminanceMaterials", "ours", "calls 0x1f2100; uses 0x7b97b0", "the same with materials of its own; no caller"),
    # orders
    (0x31D0A0, HUD + "DrawOrderIcon", "ours", "from USGOrder_execDrawIcon; from 0x31fa80", "draws icon N of the ring around the crosshair"),
    (0x31FA80, HUD + "DrawOrderIcons", "ours", "calls 0x31d0a0; from 0x31fb10; uses +0x334", "draws the icon of each entry of `Orders`"),
    (0x31DAF0, HUD + "OrderAtMouse", "ours", "from 0x31fb10; from 0x320000", "the icon the mouse is on, or -1"),
    (0x31E1E0, HUD + "DrawOrderText", "ours", "from USGOrder_execDrawDesc; calls FArray_Realloc", "a text in the middle of the screen"),
    (0x31FB10, HUD + "DrawOrdersForBot", "ours", "calls 0x31fa80; calls UOrder_eventissueOrder; uses 0x53bcb8", "the menu `Order <name> to:`; no caller"),
    (0x320000, HUD + "DrawOrdersForSquad", "ours", "calls 0x31fa80; calls UOrder_eventissueOrder; uses 0x53bcc8", "the menu `Order SG1 to:`; no caller"),
    (0x3202D0, HUD + "DrawOrdersForSquad_2", "ours", "calls 0x31fa80; calls UOrder_eventissueOrder; uses 0x53bcc8", "the same function again; no caller"),
    # the Zat's arcs
    (0x31D1B0, "Electrocutor_GetNumBones", "ours", "from AElectrocutor_execStartArcing; uses +0x1e0", "the number of bones of an actor's mesh"),
    (0x31D780, "Electrocutor_FindClosestBone", "ours", "from AElectrocutor_execStartArcing; calls USkeletalMeshInstance_GetBoneCoords",
     "the bone next to the point that was hit"),
    (0x31D910, "AElectrocutor_FindNextBone", "ours", "from 0x31f720; uses +0x424", "a child or the parent of a bone that has no arc yet"),
    (0x31F720, "AElectrocutor_SpawnKids", "ours", "from 0x31f930; calls 0x31d910; calls AActor_AttachToBone", "a `BeamArc` on every free bone next to an arc's"),
    (0x31F930, "AElectrocutor_WankTick", "script", "from AElectrocutor_execWankTick; calls 0x31f720", "ages the arcs and ends the effect after the last one"),
    # the rest
    (0x31E3C0, "AShadowManager_GetShadowLights", "script", "from AShadowManager_execGetShadowLights; from AShadowManager_Tick; calls AActor_GetLightRenderData",
     "the lights that reach an actor, up to a number"),
    (0x3209A0, "ABotEnemy_CalcBestCoverLoc", "script", "from ABotEnemy_execCalcBestCoverLoc; from ABotEnemy_execFindBestHideNode; uses 0x53bce8",
     "the best place behind a cover object"),
]


def in_runs(va):
    return any(a <= va < b for a, b in RUNS)


def generate(args):
    functions = lv.function_names(args.functions)
    image = rn.Image(_load("xbe", "xbe.py").Xbe(args.xbe), functions, {})
    bad = ["%#x %s: %s" % (va, name, f) for va, name, _o, facts, _d in NAMES for f in facts.split("; ") if not image.holds(va, f)]
    taken = {n: va for va, (n, _s) in functions.items() if not n.startswith("ctor_")}  # all constructors of a class share a name
    bad += ["%s is the name of %#x" % (name, taken[name]) for va, name, *_r in NAMES if taken.get(name, va) != va]
    bad += ["two rows for %s" % n for n, k in collections.Counter(r[1] for r in NAMES).items() if k > 1]
    bad += ["%#x is %s already" % (va, functions[va][0]) for va, name, *_r in NAMES
            if functions[va][0] != name and not rn.PLACEHOLDER.match(functions[va][0])]
    if bad:
        sys.exit("game-names: facts that do not hold:\n  " + "\n  ".join(bad))
    return [{"address": "0x%08x" % va, "size": functions[va][1], "name": name, "origin": origin, "facts": facts, "does": does}
            for va, name, origin, facts, does in sorted(NAMES)]


def evidence(r):
    source = {"stock": "a stock name", "script": "the script's name", "ours": "the name is descriptive"}[r["origin"]]
    return "%s: %s; %s; see tools/game-names.py" % (TAG, source, r["facts"])


def report(rows):
    n = collections.Counter(r["origin"] for r in rows)
    out = ["%d functions: %s." % (len(rows), ", ".join("%d %s" % (n[o], o) for o in ("stock", "script", "ours"))), "",
           "| address | bytes | name | origin | what it does |", "|---|---:|---|---|---|"]
    return "\n".join(out + ["| `%(address)s` | %(size)s | `%(name)s` | %(origin)s | %(does)s |" % r for r in rows])


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    want = {"0x%08x" % va: (name, origin, facts, does) for va, name, origin, facts, does in NAMES}
    bad = [] if {r["address"]: (r["name"], r["origin"], r["facts"], r["does"]) for r in rows} == want else ["the artifact is not the table in the tool"]
    bad += ["%(address)s is not %(name)s in the map" % r for r in rows if names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += ["0x%08x in a game module has no name" % va for va, (n, _s) in sorted(names.items()) if in_runs(va) and n.startswith("FUN_")]
    if bad:
        print("FAIL game-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   game-names: %d functions named, none left without a name in %d runs of the game modules" % (len(rows), len(RUNS)))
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
        print("ok   game-names: the page matches the artifact" if ok else "FAIL game-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe:
        ap.error("--xbe is required to generate")
    rows = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        rn.apply([dict(r, verdict=rn.NAMED) for r in rows], {}, args, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
