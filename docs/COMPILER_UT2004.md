# The UT2004 stock compiler: the staged `Stargateeffects` run

Status: partial, measured 2026-11-29. The original source stops at class 35; a
one-line compile-ahead probe shows the other 42 classes are clean. This is **not**
a clean L1: the 3374 compiler cannot compile the 2005 `name(string)` conversion.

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
  outside `$WORK`. `UCC` writes progress with `\r`, so the counts are
  `grep -o 'Parsing ' "$log" | wc -l`, not `grep -c`.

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
resolves `name(Tag$i)` to a **string**, not a name. A capitalised `Name(Tag$i)`
variant does not parse either (0 parsed, 0 compiled), so this is not a
case-sensitivity issue. It is a compiler/API difference from the 2005 build.

## Result C: the compile-ahead probe

To find out whether `GravCranePowerEmitter` is the only source-level gap, the
staged copy of that one line was replaced by a name literal:

```unrealscript
BeamEmitter(Emitters[0]).BeamEndPoints[i].ActorTag = 'GravCrane';
```

This is a **probe**, not a source fix: it drops the dynamic tag. With that one
line in place, the same 3374 run reports:

| measure | value |
|---|---:|
| classes parsed | 77 |
| classes compiled | 77 |
| classes with defaults imported | 77 |
| `.uc(...) : Error` lines | 0 |

The process still exits 1, but not on `Stargateeffects`: after importing the 77
defaults, the stock set reaches `XGame_rc`/`XEffects`, which fail against the
staged `UnrealGame` package (the staging replaced the stock class table). No
`Stargateeffects` source error appears after the `name()` line. The backup
`UnrealGame.u` was restored and the staged `UnrealGame/Classes` was removed after
the run; no generated package is kept.

## Why this is an intrinsic, not a declaration gap

The 2005 and 3374 class texts were read with
`tools/pkg-script-text.py <System>/<Package>.u --class <Name> --print`:

- Both `Core.Object` texts declare the same `Name` property (type `name`) and
  neither declares a `name(...)` function. The 3374 `Object` is not a fork of the
  2005 one in this respect.
- Both `Engine.BeamEmitter` texts declare `ParticleBeamEndPoint.ActorTag` as a
  `name`. The structural row in `inventory/stock_decl_diff.csv` is
  `Engine,BeamEmitter`: 36/36 vars, 0 added, 0 removed, verdict `same`;
  `stock_decl_names.csv` has no `BeamEmitter` rows because there is no
  declaration difference to list.

So `name(expr)` is a **compiler type-conversion intrinsic**, not a global function
and not a stock-versus-fork declaration difference. The 2005 compiler yields a
`Name`; the 3374 compiler yields a `string` for the same expression. The
declaration tables cannot see the difference, and a `same` verdict is not a
semantic agreement.

A de-duplicated walk of the 2005 package tree, with comment lines excluded, finds
**16 real `name(` sites in 15 classes**; `Stargateeffects` has one of them. The
front end's rule is therefore `name(expr)` -> `Name`, with no declaration lookup
and the argument treated as a string. The front end **already encodes it**:
`CAST_TYPES` includes `name`, and `inventory/uscript_emit.csv` has
`GravCranePowerEmitter.SetEndPointTag` identical, so the exact body containing
`name(Tag$i)` is reproduced byte for byte. The 3374 compiler is the side that lacks
the conversion. A source port still cannot express it in stock UnrealScript; it
needs a shim/native helper or a source patch across the 16 sites.

The **type-level** diff agrees with the name-level one: `inventory/stock_type_probes.csv`
(`make stock-type-diff`) reads `BeamEmitter.BeamEndPoints[i].ActorTag` as a `name` in the fork, in 3374, in 3339 and in
the 126 runtime, so all four texts spell the declaration identically and the row is decided by the compiler, not by a
member the fork changed.

## What this settles

- The extracted `Stargateeffects` source is **otherwise clean** under the 3374
  compiler: 77 parsed, 77 compiled, 77 defaults imported once the one
  `name(Tag$i)` line is replaced. The first error in the unmodified run is the
  only source-level 3374 gap in this package.
- The 3374 compiler has **no string-to-`Name` conversion** that matches the 2005
  `name(string)` expression. Both `Object` texts declare the same `Name` property
  and no `name(...)` function, and the `Engine,BeamEmitter` declaration row is
  `same`: this is compiler semantics, not a declaration gap. The 2005 corpus uses
  it at 16 sites (one in this package). The front end already models it
  (`CAST_TYPES` includes `name`; the `SetEndPointTag` body is identical); the 3374
  compiler lacks it. A source port needs a shim or a source patch. Do not rename
  or case-fold the call — the capitalised form does not parse either.
- The compiler gate is unchanged. Neither run asks a compiler to read the 130/4
  packages, and neither emits a 130/4 package. This is an L1/type smoke test, not
  a rebuild.
- The `UnrealGame/Classes` staging trick is a way to reach the parser. It is not a
  claim that the classes belong to `UnrealGame`, and the resulting package is not
  a usable `Stargateeffects.u`.

## Not measured

- A semantic replacement for `name(string)` that preserves the dynamic tag; the
  16-site shim/patch is not built.
- A package-selection route that compiles `Stargateeffects` under its own name
  without the `UnrealGame/Classes` staging trick.
- Any 130/4 bytecode match. The run cannot produce one.

## The declaration-only stub route (3.6x), and why it is not used

3.6x proposed generating `SGEngine` / `SGBase` / `SGGUI` declaration stubs from `inventory/classes.csv` and
`inventory/uscript_decls.csv`, then compiling `Stargateeffects` against them on the 126 runtime. The premise was a
missing stock tree. The 3339 dedicated-server content overlaid with 3374 supplies that tree: `Stargateeffects`
parses **77** and compiles **34** before the measured `name(Tag$i)` type error, and **77/77** once that line is
replaced. A stub tree would invent the declarations it is meant to test and would not exercise the real 3374 API.
3.6x is therefore closed as **superseded**, not as a claim that the compiler gate is solved: 130/4 remains open,
and "What this settles" above is still the boundary.
