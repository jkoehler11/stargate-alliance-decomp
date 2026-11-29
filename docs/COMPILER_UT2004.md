# The UT2004 stock compiler: the staged `Stargateeffects` run

Status: partial, measured 2026-11-29. This page records the first run of the
extracted `Stargateeffects` source against a stock UE2.5 compiler. It is **not** a
clean L1: 30 of the 77 classes compiled before the first missing stock member.

## What was run

- Source: `$WORK/scripts-all/Stargateeffects` — 77 `.uc` files extracted from the
  shipped `ScriptText`. The staging copy has its `#exec` lines commented out: the
  compiler tree has no game content, and content loading is not what this run is
  measuring. The staging copy stays under `$WORK`; no source or compiler tree is
  committed.
- Compiler A: Epic's **UE2 Runtime build 2226** (version 126 / licensee 0), run
  under Wine, with a one-class `DynamicProjector` shim — the 2005 `Engine` class
  that the 126 runtime lacks. The shim extends `Projector`.
- Compiler B: the **UT2004 3374 Linux patch** (`System/UCC`, a native ELF), with
  the patch's stock 3374 script packages. No content packages.
- Method: copy the compiler tree to a scratch directory, put the package under
  `<root>/Stargateeffects/Classes`, set `[Editor.EditorEngine]
  EditPackages=Stargateeffects` in `Default.ini`/`UT2004.ini`, remove the old
  `System/Stargateeffects.u`, and run `UCC make -log`. Nothing is written outside
  the scratch directory.

## Result A: UE2 Runtime 2226

| measure | value |
|---|---:|
| source files | 77 |
| classes parsed (including the shim) | 78 |
| classes compiled before the first error | 30 |
| emitted `Stargateeffects.u` | none |

The first error is:

```
DustStormEmitter.uc(91) : Error, Unrecognized member 'Opacity' in class 'ParticleEmitter'
```

That is a **version gap, not a fork gap**: UT2004's stock `ParticleEmitter.uc`
declares `Opacity`, and UT2004's `DynamicProjector.uc` exists. The 126 runtime is
older than the 2005 fork's base for this part of the API, so the run stops at the
first member the older stock class does not carry. The 30 classes before it
reached `Compiling` with no syntax error, which is the useful part of this run.

## Result B: UT2004 3374

The native `UCC` from the Linux patch runs and loads its stock script packages:
Core, Engine, Fire, Editor, UnrealEd, IpDrv, UWeb, GamePlay. It then stops on
`UnrealGame`, because the patch tree has the script packages but not the content
packages the stock `UnrealGame` class defaults reference:

```
AS_FX_TX, GameSounds, AnnouncerAssault, EpicParticles, InterfaceContent,
AW-2004Particles
```

No `Stargateeffects` class reaches `Parsing`: the compiler fails while loading the
stock package set, before it analyzes the staged package. The patch is a
**script-only** update, not a complete UT2004 install; the missing input is the
stock content tree, not another compiler.

The `-mod=<name>` path was also tried. `Core/Src/UnMisc.cpp` shows it needs
`<mod>/UT2K4MOD.ini` at the mod root, not just `System/<mod>.ini`. With that file
the compiler reaches the `Stargateeffects - Release` banner and then exits at
`Analyzing...` in this content-less tree; the reason is not measured, and the
branch is not a substitute for the full content set.

## What this settles

- The extracted text is parseable by a real UE2.5 compiler. Thirty classes reached
  `Compiling` with no syntax error before the first API gap, and the first gap is
  a known stock-version difference.
- The compiler gate is unchanged. Neither run asks a compiler to read the 130/4
  packages, and neither emits a 130/4 package. This is an L1/type smoke test, not
  a rebuild.
- The next blocker is a **full UT2004 3374 install with its content packages**.
  The 3374 patch alone supplies the compiler and the script packages; it does not
  supply `UnrealGame`'s content.
- The `-mod` route needs `UT2K4MOD.ini`; a `System/<mod>.ini` alone answers
  `BadMod` from `appInit`.

## Not measured

- Whether a full UT2004 tree makes `Stargateeffects` compile clean.
- The error classes after `DustStormEmitter`.
- Any 130/4 bytecode match. The run cannot produce one.
