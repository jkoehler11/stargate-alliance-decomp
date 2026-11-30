# Stargate Redial as an external oracle

Status: measured 2026-11-29. This page records what the public Stargate Redial port is,
what was verified against our hash-frozen dump, and which tasks its evidence opens. It
is an external reference, not a dependency: no installer, package, map, asset or
generated file from it enters this repository.

## What the project is

[alliance-redial](https://github.com/Stargate-Redial/alliance-redial) is a **source port
to UT2004**, not a decompilation and not a recompilation. It does not reconstruct the
Xbox executable. It extracts the `ScriptText` exports that the 2005 packages already
carry, stages them for UT2004, recompiles them with UT2004's `UCC`, and converts the
maps and assets. The port is public documentation plus a closed-source installer; the
game data stays on the user's machine and is rebuilt locally.

The distinction matters here. The port is useful as an **oracle** — a second, runnable
implementation of the same script text against a real UE2.5 compiler — but its scripts
are patched for playability and its engine is UT2004, not Perception's fork. It is not a
source of ground truth for this decompilation.

## Verified: the same dump, file for file

The installer carries `app/tools/dump-manifest.sha256`, an independent SHA-256 list of
`README.txt` and the release files, and `app/tools/pins.json`, which records the
archive's size and hash. Compared with `inventory/manifest.sha256` after normalising
the release-folder prefix:

- **4,006 paths in common**
- **4,006 matching SHA-256 values**
- **0 mismatches**
- archive SHA-256 `d70e15d5ceb479bb8443f2c0bcf2d8884f913a02033d7d8a8e33f80e622d47f4`,
  size `1,015,500,550` bytes — the same values as `PLAN.md` §0.

This is an external check, not a committed artifact: the two manifests are the
evidence. It confirms that the 2019 release both projects use is the same one our
freeze records.

## The compile path, and what it is worth

The installer's own stage list is:

```
verify-dump -> extract archive -> build env -> content -> mesh materials -> ragdolls
-> briefings -> emissive -> music -> audio -> speech -> scripts-extract
-> scripts-merge -> ut2004-src -> stock-export -> scripts-patch -> scripts-stage
-> tweaks -> scripts-compile -> content-check -> maps -> install -> config -> splash
-> shortcut -> deploy -> mapcache
```

The stages that matter for us are the script ones. It extracts the embedded
UnrealScript (`script_text.py`), merges the decoded `defaultproperties`
(`merge_defaults.py`), reads UT2004's class declarations as a type database, exports
UT2004's class defaults with `UCC batchexport` (`stockdefaults.py --export`), applies
its own script recipes (`make_patches.py`), stages the packages for UT2004
(`prep_scripts.py`), converts the tuning INIs (`convert_tweaks.py`), and compiles with
UT2004's `UCC` (`make_scripts.py`) before stripping the source text and stamping the
package GUIDs (`stamp_guid.py`).

Its package chain is:

```
SGShim -> SGEngine -> SGGUI -> SGBase -> Stargateeffects -> StargateMenus
-> StargateGame -> Sharpeffects -> StargateContent -> StargateVehicles
-> AmbientCreatures
```

The important part is what it does **not** do: it never asks `UCC` to load the 130/4
packages. It compiles the extracted source text against UT2004's stock 129 packages plus
four compatibility packages (`SGShim`, `SGEngine`, `SGGUI`, `SGBase`). That is why the
`SerializeExpr` token-grammar gap measured in [COMPILER.md](COMPILER.md) does not stop
it.

What that buys us is an **L1/type oracle**, not a 130 compiler:

- It can tell us whether a staged class parses and type-checks under a real UE2.5
  compiler, and which members the stock engine is missing.
- It cannot produce 130/4 bytecode, and the port's staging/rewrite rules are not
  published. It complements `tools/uscript-*.py`; it does not replace the 130 target.
- The four `SG*` package names are a compatibility map for the 2005 `Engine`,
  `GUI`/`UWindow`, and `GamePlay` layers. The names line up with those fork layers and
  give a starting point for a declaration-only shim.

## The stock UE2.5 baseline

UT2004 is free through OldUnreal's full-game installer, and the Linux/macOS patch ships
a working `UCC` with the UnrealScript compiler. The [K-Adam/UT2004
tree](https://github.com/K-Adam/UT2004) publishes 2,507 `.uc` files across the stock
packages (`Core`, `Engine`, `Gameplay`, `GUI2K4`, `XInterface`, `XGame`, `Onslaught`,
`UnrealGame`, and others). Epic's code is not licensed by that repository; read it
locally and never commit it.

A roster-only comparison — class names per package, run once on 2026-11-29, not yet a
committed artifact — gives a first cut:

| our package | classes | same-named in stock | fork-only in the roster |
|---|---:|---:|---:|
| `Engine` | 367 | 279 | 88 |
| `GamePlay` | 262 | 152 | 110 |
| `UWindow` | 78 | 0 | 78 |

The stock tree is UT2004 3369, so this mixes version drift with fork change; it is a
triage list, not a fork delta. The `UWindow` result is the clear one: UT2004 has no
`UWindow` package at all, which is why the port needs `SGGUI`. The next step is a
declaration-level diff against the stock tree, not a count.

## The tuning corpus

`System/tweak/` is **137 `.ini` files** carrying **337 section occurrences over 327
names** (328 byte-distinct spellings: one section is spelled two ways, and names are
case-insensitive). Ten occurrences repeat a name -- `Engine.Vehicle` and `Engine.Pawn`
three times each, six more names twice -- and five of those names disagree with
themselves on a value. The sections are class paths, not file names:
`System/tweak/Misc/BotEnemy.ini` holds `[Stargategame.BotEnemy]`, and
`System/tweak/Pawns/Carter.ini` holds `[Stargatecontent.Carter]`.

Six sections do not name the class they sit under. Four name no class at all --
`StargateMP.SystemLordGame`, `StargateMP.SL_ShieldGenerator` (`StargateMP` is not one
of the 18 shipped `.u` packages), `StargateContent.SGC_Elevator` and
`StargateGame.JaffaKreeHealthRegen` -- and two name a class that exists under another
package (`StargateContent.StargatePawn`, `StargateGame.StargateWeaponPickup`). Both are
the same failure: a section's path is its key, so a wrong prefix is a dead section even
when the class is in the tree.

The port reports that the 2005 engine gave a class the keys of its parent class's
tuning section for every key its own section left out, independent of load order
(UT2004 only did that when the parent happened to load first). The rule itself is still
the loader's question; its population is measured on the corpus -- **1,938 keys across
180 of the 324 classes** are carried only by an ancestor's section -- in
`docs/systems/TUNING.md`, which also reports which sections sit in a file their class
can read and which keys name a property the loader can apply.

## A behavior matrix to test, not to copy

The changelog is the most useful part of the port because it names behaviors our script
tree cannot explain. Everything in this table is **their report**, not an independent
measurement here; it is a list of things to locate in the image, not a specification to
implement.

| reported behavior | layer to look in | our current coverage |
|---|---|---|
| Upper-body weapon-pose layer; jump/land; walk/run/sprint selection; crouch; seat-exit reset | `Pawn` native/ucpp and the animation path | `docs/systems/ANIMATION.md`: the image has the 16-channel path; the seat-exit reset is the script-visible gap |
| A class tuning section inherits omitted keys from its parent class's section | engine config loader / class-config path | `CLASS_DEFAULTS.md` reads the config name; no general inheritance model |
| A 64-entry event history (their M13C soft-lock; they raise it to 1,024) | level/event queue | not named in the system pages |
| Reload forwards to the weapon | engine weapon path | `WEAPONS.md` has no reload section |
| Vehicles ignore moving doors; objects do not rotate on lifts | vehicle/Mover physics | `VEHICLES.md` covers seats/turrets, not these |
| Far-view limit; static-mesh batching; refraction; default texture/editor icon | renderer (mixed fork/UT2004) | `RENDERER.md` covers the module, not these behaviors |
| Destroyed refs at map change; invalid teleport; loop without pause; dialogue-channel hangs | script/VM/GC | some GC/teleport notes; these cases are not collected |

The script fixes also give exact mission-level acceptance tests: M02A/M02B destroyed
references, M12D's double cutscene, M13C's event-history exhaustion, M17D's early C4,
M14A's loop without pause, M10D's tracking flag, M19D's misspelled spawner, and the
dialogue channel in M07E/M10D/M18D/M19B. The goal is bug-compatible reconstruction:
locate the original behavior and reproduce it, not adopt the port's fix.

## Content and asset cross-checks

- The port restores about 150 recorded voice lines that the 2005 build never played;
  its speech/LIPSinc stages (`speech_data.py`, `SGLipSyncData`) are a cross-check for
  the dialogue and voice-pack censuses.
- Its map converter names non-obvious fixups (`mapconv_carriers`, `mapconv_cinematics`,
  `mapconv_gatecolor`, `mapconv_lampfix`, `mapconv_lights`, `mapconv_model`,
  `mapconv_restore`, `mapconv_stockdefaults`).
- Its asset stages decode Xbox ADPCM through ffmpeg's `adpcm_ima_xbox`, smooth the 29
  sky textures, and handle mesh materials, collision and animation retargeting.

These are cross-checks for our asset work, not blockers for the decompilation.

## What not to use

- Its script tree is **patched** and aimed at UT2004; do not diff it blindly or treat
  its behavior as the 2005 behavior.
- Its assets are converted and sometimes lossy (missing textures, sounds and HUD
  icons); they are not an asset oracle.
- The repository has no `LICENSE`, only a restrictive `NOTICE.md`; the installer
  carries game-derived recipes. Read facts and cite the project; do not copy its text,
  code or generated files into this repository.

## Tasks this opens

1. **UT2004 L1 experiment (PLAN 3.6 side track).** Install UT2004 Linux + OldUnreal
   (free), generate declaration-only `SGEngine`/`SGBase`/`SGGUI` stubs from
   `inventory/classes.csv` and `inventory/uscript_decls.csv`, and compile
   `Stargateeffects` first. Record the error classes; do not claim the 130 gate is
   solved.
2. **Stock declaration diff (PLAN 4.8 / FORK_SURFACE).** Build the stock class table
   from the UT2004 source or packages and produce a declaration-level diff per package;
   bucket version drift before calling a difference a fork change.
3. **Tuning inventory (PLAN 2.5 follow-up).** Done: `tools/tweak-census.py` parses all
   137 files, resolves the sections against the class table, measures the inheritance
   surface and compares values with the decoded class defaults without writing a value.
   `inventory/tweak_sections.csv`, `inventory/tweak_keys.csv`,
   `inventory/tweak_summary.csv` and `docs/systems/TUNING.md`.
4. **Regression matrix (PLAN 7.4).** Turn the mission-level fixes into
   `docs/REGRESSION.md` acceptance tests, each with the class/state and the observable
   behavior it would change.

## References

- Port: https://github.com/Stargate-Redial/alliance-redial
- UT2004 full-game installers: https://www.oldunreal.com/downloads/ut2004/full-game-installers/
- UT2004 patches (including the Linux `UCC`): https://github.com/OldUnreal/UT2004Patches/releases
- Stock script tree: https://github.com/K-Adam/UT2004
- Our compiler gate: [COMPILER.md](COMPILER.md)
- Our fork surface: [FORK.md](FORK.md), [systems/FORK_SURFACE.md](systems/FORK_SURFACE.md)
- Our tuning/defaults work: [CLASS_DEFAULTS.md](CLASS_DEFAULTS.md)
