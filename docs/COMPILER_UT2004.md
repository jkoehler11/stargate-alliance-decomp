# The UT2004 stock compiler: the staged `Stargateeffects` run

Status: partial, measured 2026-11-29. This page records the extracted
`Stargateeffects` source against two stock UE2.5 compilers. It is **not** a clean
L1: the 3374 run parses all 77 classes and compiles 34 before the first type
error.

## What was run

- Source: `$WORK/scripts-all/Stargateeffects` — 77 `.uc` files extracted from the
  shipped `ScriptText`. The staging copy has its `#exec` lines commented out: the
  compiler tree has no game content of its own, and content loading is not what
  this run is measuring. The staging copy stays under `$WORK`; no source or
  compiler tree is committed.
- Compiler A: Epic's **UE2 Runtime build 2226** (version 126 / licensee 0), run
  under Wine, with a one-class `DynamicProjector` shim — the 2005 `Engine` class
  that the 126 runtime lacks. The shim extends `Projector`.
- Compiler B: the **UT2004 3374 Linux patch** (`System/UCC`, a native ELF), over a
  full **UT2004 dedicated-server 3339 + bonus pack** content tree. The content
  packages (`AS_FX_TX`, `AW-2004Particles`, `EpicParticles`,
  `InterfaceContent`, `GameSounds`, `AnnouncerAssault`) are present.
- Method: stage the source under `<root>/Stargateeffects/Classes`, then run
  `UCC make -log` and count `Parsing`/`Compiling` occurrences. Nothing is written
  outside `$WORK`.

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
older than the 2005 fork's base for this part of the API. Thirty classes reached
`Compiling` with no syntax error, which is the useful part of this run.

## Result B: UT2004 3374 with the full stock content

The 3374 `UCC` loads Core, Engine, Fire, Editor, UnrealEd, IpDrv, UWeb, GamePlay
and `UnrealGame` from the full content tree. Two package-selection routes were
measured:

- **Default route.** `UCC make` builds the compiler's own stock `EditPackages`
  list (Core through AssaultBP) and reports `Success`; changing
  `[Editor.EditorEngine] EditPackages` in `Default.ini`/`UT2004.ini` does not add
  the staged package. The route is useful for confirming that the content tree is
  complete, not for compiling a new package.
- **`-mod=<name>` route.** The compiler reads the mod's `EditPackages` and prints
  the `Stargateeffects - Release` banner, then exits at `Analyzing...` with no
  error line. A one-class `MiniPkg` mod fails the same way, so this is a
  package-selection limit of the compiler, not a property of the source.

To get a real parse, the 77 sources were staged as `UnrealGame/Classes`, the
stock `UnrealGame.u` was backed up and removed, and `UCC make` was run with the
stock list. The compiler then parsed and compiled the staged source as the
`UnrealGame` package:

| measure | value |
|---|---:|
| source files | 77 |
| classes parsed | 77 |
| classes compiled before the first error | 34 |
| emitted `Stargateeffects.u` | none |

The first error is:

```
GravCranePowerEmitter.uc(12) : Error, Can't convert 'StrProperty' to 'NameProperty'
```

The line is:

```unrealscript
BeamEmitter(Emitters[0]).BeamEndPoints[i].ActorTag = name(Tag$i);
```

`ActorTag` is a `Name` property in the 3374 `BeamEmitter`; the 3374 compiler
resolves `name(Tag$i)` to a **string**, not a name. That is a **compiler/API
difference from the 2005 build**, not a missing file or a syntax error. The
backup `UnrealGame.u` was restored and the staged `UnrealGame/Classes` was
removed after the run; no generated package is kept. This staging trick is a way
to feed the source to the compiler, not a claim that the classes belong to
`UnrealGame`.

## What this settles

- The extracted text is parseable by a real UE2.5 compiler. The 3374 compiler
  parses **all 77** classes and compiles **34** before the first type error; the
  126 runtime compiles 30 before its `Opacity` gap.
- The content tree is no longer the blocker. The 3339 server + 3374 patch supplies
  the stock content packages; the remaining failures are compiler/API
  differences in the source.
- The first 3374 error is a concrete type-conversion case: `name(Tag$i)` is a
  `string` to the 3374 compiler and a `Name` to the 2005 compiler. That is a
  front-end rule to encode, not a reason to change the source.
- The compiler gate is unchanged. Neither run asks a compiler to read the 130/4
  packages, and neither emits a 130/4 package. This is an L1/type smoke test, not
  a rebuild.

## Not measured

- The error classes after `GravCranePowerEmitter`.
- Whether the 3374 compiler can be made to compile a package with a name other
  than a stock `EditPackages` entry without the `UnrealGame` staging trick.
- Any 130/4 bytecode match. The run cannot produce one.
