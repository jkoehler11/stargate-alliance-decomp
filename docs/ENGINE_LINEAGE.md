# Which engine this build forked (PLAN 4.8, `docs/PATH.md` Goal B)

Status: **measured** (2026-12-16) from the image and the shipped `System/` folder; no Ghidra round, no boot.
Artifact: `inventory/engine_lineage.csv`. Tool: `tools/engine-lineage.py` (`make engine-lineage`; `--check-doc` in
`make ci`). The dump was verified first: `make verify-dump` reports `checked 4006 files: 0 mismatched/unlisted, 0 missing`.

`docs/PATH.md` says Goal B becomes tractable only by reconstructing "from a matching UE2.5 source lineage", and
`docs/FORK.md` says the stock half of the fork diff needs a stock reference. Both need to know which stock engine
comes first. The build answers that itself:

**The engine is Epic's UE2.5 licensee code drop, which is the UT2004 code base, cut no earlier than build 3323.
Its Xbox support descends from Epic's own Xbox line. The image stamps itself `Version: 4236 (130.4)`, and 4236 is
not a build Epic published.** No source for this line has ever been public. The public stand-in is the line's
Windows binaries, whose DLLs export their C++ names (§6).

<!-- generated:engine-lineage -->
| probe | value | detail |
|---|---|---|
| `version_log_sites` | 1 | push sites of 'Version: %i (%i.%i)' (string at 0x004db528) |
| `version_log_site` | 0x0005ac42 | Version: 4236 (130.4) is what the build logs at start-up |
| `engine_version` | 4236 | first format argument (ENGINE_VERSION) |
| `package_version` | 130 | second format argument (package file version) |
| `licensee_version` | 4 | third format argument (licensee version) |
| `packages_128_4` | 1 | System/*.u at version 128 / licensee 4: UPreview.u |
| `packages_130_4` | 17 | System/*.u at version 130 / licensee 4: 17 packages |
| `marker:UT2004.ini` | 5 | occurrences, narrow plus wide |
| `marker:ut2004.log` | 1 | occurrences, narrow plus wide |
| `marker:UT2K4MOD.ini` | 1 | occurrences, narrow plus wide |
| `marker:Is2004Content` | 1 | occurrences, narrow plus wide |
| `marker:Is2003Content` | 1 | occurrences, narrow plus wide |
| `marker:TeamSymbols_UT2004` | 1 | occurrences, narrow plus wide |
| `marker:MasterServerUplink` | 11 | occurrences, narrow plus wide |
| `module_run` | 0x005c17d8 | 223 UTF-16 code units with no separators, in .data |
| `module_run:ImpersonatorLib_rd` | 1 | present in the run |
| `module_run:D3D9Drv` | 1 | present in the run |
| `module_run:PixoDrv` | 1 | present in the run |
| `module_run:UTV2004` | 1 | present in the run |
| `module_run:MSVCR71` | 1 | present in the run |
| `module_run:Onslaught` | 1 | present in the run |
| `module_run:XGame` | 1 | present in the run |
| `module_run:XInterface` | 1 | present in the run |
| `module_run:GUIDesigner` | 1 | present in the run |
| `module_run:MasterServer` | 1 | present in the run |
| `absent:SpeedTree` | 0 | case-insensitive occurrences, narrow plus wide |
| `uc_xbe_sites` | 1 | push sites of D:\uc.xbe (string at 0x004e1ec8) |
| `uc_xbe_site` | 0x0007f133 | in USystem_Exec (0x0007ef20, 1459 bytes), module Core by propagated |
| `uc_xbe_call` | 0x0033dc3d | first call after the push, at 0x0007f13a: _XLaunchNewImageA@8 |
| `uc_xbe_function_literals` | 24 | literals pushed by USystem_Exec |
| `uc_xbe_literal-2` | 0x0007f0b9 | RELAUNCH |
| `uc_xbe_literal-1` | 0x0007f0d8 | Relaunch: %s |
| `uc_xbe_literal+1` | 0x0007f147 | appRequestExit(%i) |
| `setup_files` | 13 | SetupUnrealEngine2Xbox.int, SetupUnrealEngine2XboxShip.int, SetupWarfareGCN.int, SetupWarfareGCNTpl.int, SetupWarfarePSX2.int, SetupWarfarePSX2Lins.int, SetupWarfarePSX2Ship.int, SetupWarfareUMOD.int, SetupWarfareXbox.int, SetupWarfareXboxShip.int, setupwarfare-ihv.int, setupwarfare.int, setupwarfarecodedrop.int |
| `codedrop:LocalProduct` | Unreal Engine | [Setup] LocalProduct in setupwarfarecodedrop.int |
| `codedrop:Developer` | Epic Games, Inc. | [Setup] Developer in setupwarfarecodedrop.int |
| `runtime_exports:Core.dll` | 2365 | named exports, UE2 Runtime 2226 (public binary) |
| `runtime_linker:Core.dll` | 7.10 | PE optional header linker version |
| `runtime_exports:Engine.dll` | 6052 | named exports, UE2 Runtime 2226 (public binary) |
| `runtime_linker:Engine.dll` | 7.10 | PE optional header linker version |
<!-- /generated:engine-lineage -->

## 1. The version stamp is a code site, not a config value

UT2004 logs `Version: <ENGINE_VERSION> (<package version>.<licensee version>)` at start-up. The image keeps that
format string (UTF-16, at `0x004db528`), and exactly one site pushes it: `0x0005ac42`. The three pushes in
front of it are the format's arguments, `0x108c`, `0x82` and `4`. So the build logs **`Version: 4236 (130.4)`**.
The tool checks this by walking back three pushes and decoding them forwards again; a walk back that lands inside
an operand is refused.

The package versions agree: 17 of the 18 `.u` files are 130 / licensee 4, and `UPreview.u` is 128 / licensee 4.
No package is 129, although `README.md` and `PLAN.md` §0 used to say 128/129/130.

Epic's published UE2 and UE2.5 builds end at **3369**: UT2004 is 2500–3369 and Unreal Championship 2 is
3357–3363 ([UnrealWiki](https://beyondunrealwiki.github.io/pages/unreal-engine-versions-2.html),
[UE2.5](https://beyondunrealwiki.github.io/pages/unreal-engine-versions-2-5.html)). So 4236 does not identify an
Epic build, and what it counts is open (`docs/UNKNOWNS.md` U76). Licensee 4 is Perception's own number. The 128/4
`UPreview.u` shows that their toolchain once wrote 128 under that number, which suggests the step from 128 to 130
happened in Perception's tree rather than in Epic's. That is an inference, not a measurement. UEViewer's
game-detection table puts UT2003 and UT2004 packages at versions 121–128 with licensee 29
([`GameDatabase.cpp`](https://github.com/gildor2/UEViewer/blob/master/Unreal/GameDatabase.cpp)). Version 130
appears there only for licensee titles such as Tribes: Vengeance.

## 2. It is the UT2004 code base

The image carries UT2004's own names: `UT2004.ini` (5 occurrences), `ut2004.log`, `UT2K4MOD.ini`,
`Is2003Content`/`Is2004Content` (UT2004's content switch in `CacheManager`), `TeamSymbols_UT2004`, and 11
`MasterServerUplink` strings. Four error messages still tell the player to check or delete `UT2004.ini`.

At `0x005c17d8` in `.data` there is a 223-unit UTF-16 run with no separators. It lists the Windows UT2004
distribution's modules: `oggvorbis`, `UTV2004`, `DefOpenAL32`, `ImpersonatorLib_rd`, `MSVCR71`, `XGame`,
`XInterface`, `MasterServer`, `PixoDrv`, `Onslaught`, `D3D9Drv`, `GUIDesigner` and the rest. None of those
modules exist on an Xbox. The list was carried over with the code, which makes it a dating mark.

## 3. Dating the drop

UnrealWiki records the build at which each of these features entered the engine. The run in §2 names three of
them, and the image is silent on a fourth:

| feature | first build (UnrealWiki) | in this image |
|---|---:|---|
| Pixomatic software renderer (`PixoDrv`) | 3186 | named in the module run, and `GIsPixomatic` is in an assert |
| Direct3D 9 (`D3D9Drv`) | 3236 | named in the module run |
| Impersonator lip-sync (`ImpersonatorLib_rd`) | 3323 | named in the module run |
| SpeedTreeRT | 3369 | **0** occurrences, case-insensitive, narrow or wide |

So the drop is **3323 or later**. The bracket rests on UnrealWiki's feature table, which is community-maintained.

**The missing SpeedTree does not date the drop.** An earlier version of this page read it as a weak sign of a drop before
3369. Epic's own 3369 Windows patch does not contain the string either, in any of its 243 files (2026-12-18).

**The class tables put the drop close to 3369.** `tools/lineage-ut2004-names.py --compare` aligns the image's class tables with
both stock builds over the 245 classes all three have:

| stock build | its declared methods with a slot in the image | image slots the build has nothing for |
|---|---:|---:|
| UE2 Runtime 2226 | 329 of 332 | 93 of 439 |
| UT2004 3369 | 391 of 394 | **28 of 439** |

Of the three 3369 methods without a slot, two (`UCanvas::DrawIcon`, `UCanvas::DrawPattern`) are there after all: 2226
declares them too, its alignment places them, and the image has two unplaced slots at that point. The third,
**`AActor::DoCleanup`**, is the only virtual method of 3369 this comparison finds no slot for. 2226 does not have it. So
either the drop predates that method or Perception removed it, and the tables cannot say which.

`MSVCR71` in the run also says what UT2004's Windows build linked against: the Visual C++ 7.1 runtime. The image
was built against XDK 1.0.5849 (`docs/IMPORTS.md`). The UE2 Runtime 2226 DLLs report linker **7.10**. The
public binaries of this line therefore come from the same compiler generation as the image (§6).

## 4. "Warfare" is Epic's name, not Perception's

`System/` ships 13 Epic setup files: `SetupWarfareXbox.int`, `SetupWarfareXboxShip.int`, `SetupWarfareGCN.int`,
`SetupWarfareGCNTpl.int`, three `SetupWarfarePSX2*.int`, `SetupWarfareUMOD.int`, `setupwarfare.int`,
`setupwarfare-ihv.int`, `setupwarfarecodedrop.int`, `SetupUnrealEngine2Xbox.int` and
`SetupUnrealEngine2XboxShip.int`. The `[Setup]` section of the code-drop file reads `LocalProduct=Unreal Engine`
and `Developer=Epic Games, Inc.`.

*Unreal Warfare* was Epic's name for the engine before UT2003: builds 500–927, with Xbox, PlayStation 2 and
GameCube ports. The licensee "UE2 CodeDrop" followed from build 1077 (UnrealWiki). The GameCube and PlayStation 2
setup files have no Stargate counterpart. They travel with Epic's code drop, so they are not evidence of a
Perception codename. Perception's own tree name is in the assert paths, `\alienbrainWork\Stargate-sg1\Game\GameXBOX\`,
and contains no "Warfare".

## 5. `D:\uc.xbe` is a relaunch target, not a compiler

`docs/FORK.md` §1, `docs/PROVENANCE.md` and `PLAN.md` §0 took this string as the path of Perception's script
compiler, run as an Xbox executable. The code that uses it says otherwise:

- The string (`0x004e1ec8`) has **one** push site, `0x0007f133`. The site is in `FUN_0007ef20` (1,459 bytes), which
  `inventory/function_module_attribution.csv` places in `Core`.
- `FUN_0007ef20` is a console-command handler. Its 24 pushed literals include `MEMSTAT`, `MEMINFO`, `CONFIGHASH`,
  `RELAUNCH`, `CRASH`, `GPF`, `RECURSE`, `EATMEM` and `DIR`.
- The push sits in the `RELAUNCH` branch, between `Relaunch: %s` and `appRequestExit(%i)`. The first call after
  it is **`_XLaunchNewImageA@8`** (`0x0033dc3d`, named from the XDK library match).

So `RELAUNCH` reboots the console into an image called `uc.xbe`, passing the command's argument as launch data.
The likely reading is that the name was inherited from Epic's Xbox port. Epic's Xbox line ran through Unreal
Championship (builds 927–2110) into the Xbox code drop (2110–2227), and "uc" reads as Unreal Championship. That
part is an inference. The measured part is narrower: this string is the `RELAUNCH` command's argument to
`XLaunchNewImageA`, and nothing in the image ties it to a script compiler.

The `ucpp` pipeline itself is unaffected. Its evidence in `docs/FORK.md` §1 is the 493 registration sites and the
492 per-class vtables, not this string.

## 6. What source exists for this line

- **Engine C++: none public.** Epic gave UE2.5 source to licensees only, and there has been no public release at
  any build of this line. This project uses no leaked engine source, and `AGENTS.md` excludes it.
- **UnrealScript: public.** UT2004's 3339 and 3374 script trees, with the UE2 Runtime's 126 tree, are already the
  stock references for `make stock-decl-diff` (`docs/COMPILER_UT2004.md`).
- **Binaries with symbols: public.** The UE2 Runtime pair is used for naming since 2026-12-18 (`docs/LINEAGE_NAMES.md`). Epic's Windows DLLs export their C++ methods
  (`CORE_API`/`ENGINE_API`) under their mangled names. The UE2 Runtime 2226 build (`docs/COMPILER.md`) exports
  **2,365** names from `Core.dll` and **6,052** from `Engine.dll`, linked with 7.10. It is the older 126 line from
  2003. UT2004 3369 for Windows (OldUnreal's installers, `docs/EXTERNAL_REDIAL.md`) is this build's own line;
  its export counts are not measured here. The repository's one 3369 binary is the Linux `ucc-bin`. It is
  stripped (172 `.dynsym` entries, `docs/systems/UCPP_NATIVES.md`) and built with GCC, so it cannot name anything.

## What follows

`docs/NAMING.md` finds no naming evidence in 2,129 of `Core`'s and 1,325 of `Engine`'s unnamed bodies. Function
matching of those bodies against the exported symbols in §6 is the channel this page opens: Ghidra Version
Tracking or BSim, first against the UE2 Runtime DLLs already on disk, then against UT2004 3369. Every name such a
run produces is tool-inferred and has to be marked as such (`AGENTS.md`). **No match rate is claimed here.** The
first run took neither tool: it aligns class tables instead of bodies, and `docs/LINEAGE_NAMES.md` has its numbers.
Body matching is still open for the functions no class table holds.

## What is not measured

- **Which Epic build the drop was cut from**, beyond the ≥3323 bracket, and what 4236 counts (U76).
- **Stock UT2004's own package version** is measured now: the 28 `.u` files of Epic's 3369 Windows patch are all
  **128 / licensee 29**, as UEViewer says.
- **Whether any particular engine function is stock.** That is a per-body comparison
  (`docs/systems/NATIVE_BODY.md` has one: `AActor::PlayAnim`, stock). This page only identifies what to compare
  against.

Reproduce:

```sh
make verify-dump SG1_DUMP=<dump root>
make engine-lineage SG1_DUMP=<dump root> UE2RT=<unpacked UE2 Runtime 2226>   # rewrites the artifact and the block above
python3 tools/engine-lineage.py --check-doc                                   # no dump: the page against the artifact
```
