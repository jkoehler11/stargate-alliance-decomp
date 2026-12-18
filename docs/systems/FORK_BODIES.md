# What Perception changed in the engine's scripts

Status: **measured** (2026-12-18) against the stock build the engine was cut from, UT2004 3236 (`docs/ENGINE_LINEAGE.md` §3).
Artifacts: `inventory/stock_body_classes.csv`, `inventory/stock_body_functions.csv`, `inventory/stock_body_fit.csv`.
Tool: `tools/stock-body-diff.py` (`make stock-body-diff`; `--check` in `make ci`).

`docs/systems/FORK_SURFACE.md` compares declared names, with later UT2004 builds as the baseline. This page compares what the
functions do. A class text is lexed, comments and uncompiled branches are dropped, and each function's tokens are compared
with the stock function of the same class, state and name. Spacing, letter case and comments are not changes.

## The result

In the seven engine packages, 516 classes exist in the game and in 3236. **363 of them have the same text.** Over the 516:

| function | count |
|---|---:|
| same body as 3236 | **3,060** |
| changed | 341 |
| added | 435 |
| taken from another stock build, nearly always UE2 Runtime 2226 | 85 |
| in 3236 and gone from the game | 79 |

So 78% of the functions these classes have in the game are untouched 3236 code, and the edits are concentrated: `PlayerController`,
`Weapon`, `Pawn`, `Controller`, `ScriptedController`, `GameInfo` and `Actor` lead the list below. `Fire` is stock, and
`IpDrv` and `Editor` differ only in declarations. Of the 341 changed functions, 142 keep at least 90% of their tokens.

**The weapon system is not UT2004's.** 3236 splits a weapon into `Weapon` and `WeaponFire`, and the game has no `WeaponFire`.
74 of the 158 functions of the game's `Weapon` have the body UE2 Runtime 2226 has, and 14 have 3236's. 55 functions of 3236's
`Weapon` are gone. Either Perception kept its older weapon code when it moved to the UT2004 drop, or it went back to it. The
text cannot say which.

## The choice of baseline

`fit` tests it: every build is compared with the game in the same way. In the engine packages 3236 reproduces the most classes and
the most functions, and the score falls with every build before and after it. `tools/lineage-build-bracket.py` reached the same
build from the DLLs' strings and the packages' name tables. `--check` fails if another build ever fits better.

`GUI` is the exception. Its classes fit UE2 Runtime 2226 better than any UT2004 build (which carries them in `XInterface`), so that
package is compared with 2226. The fit is poor either way: most of `GUI` is the game's own.

<!-- generated:stock-body-diff -->
| group | build | classes in both | identical classes | identical functions | changed | added | removed |
|---|---|---:|---:|---:|---:|---:|---:|
| engine | 3204 | 516 | 353 | 3023 | 401 | 497 | 77 |
| engine | **3236** | 516 | **363** | **3060** | 373 | 488 | 79 |
| engine | 3270 | 516 | 362 | 3052 | 379 | 490 | 84 |
| engine | 3323 | 516 | 358 | 3043 | 388 | 490 | 101 |
| engine | 3339 | 516 | 357 | 3033 | 398 | 490 | 102 |
| engine | 3355 | 516 | 356 | 3029 | 402 | 490 | 103 |
| engine | 3369 | 516 | 354 | 3023 | 408 | 490 | 103 |
| engine | 126 | 484 | 294 | 1563 | 631 | 1207 | 71 |
| gui | 3204 | 68 | 15 | 77 | 266 | 298 | 351 |
| gui | 3236 | 68 | 15 | 77 | 266 | 298 | 353 |
| gui | 3270 | 68 | 15 | 77 | 266 | 298 | 353 |
| gui | 3323 | 68 | 15 | 77 | 266 | 298 | 356 |
| gui | 3339 | 68 | 15 | 77 | 266 | 298 | 356 |
| gui | 3355 | 68 | 15 | 75 | 268 | 298 | 357 |
| gui | 3369 | 68 | 15 | 75 | 268 | 298 | 357 |
| gui | **126** | 71 | **31** | **112** | 206 | 313 | 73 |

| package | classes | same text | differ | no stock class | functions same | changed | added | removed | equal another build |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Core | 7 | 4 | 1 | 2 | 200 | 0 | 11 | 0 | 0 |
| Editor | 16 | 15 | 1 | 0 | 37 | 0 | 0 | 0 | 0 |
| Engine | 367 | 178 | 101 | 88 | 2593 | 283 | 381 | 65 | 79 |
| Fire | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| GUI | 148 | 31 | 40 | 77 | 112 | 195 | 298 | 73 | 26 |
| GamePlay | 262 | 142 | 45 | 75 | 131 | 58 | 43 | 14 | 6 |
| IpDrv | 14 | 11 | 1 | 2 | 99 | 0 | 0 | 0 | 0 |
| UnrealEd | 12 | 6 | 4 | 2 | 0 | 0 | 0 | 0 | 0 |
| **all** | 833 | 394 | 193 | 246 | 3172 | 536 | 733 | 152 | 111 |

| class | changed | added | removed |
|---|---:|---:|---:|
| `Engine.Weapon` | 25 | 53 | 55 |
| `Engine.PlayerController` | 40 | 78 | 1 |
| `GUI.GUIComponent` | 30 | 64 | 6 |
| `GUI.GUIController` | 14 | 73 | 3 |
| `Engine.Pawn` | 39 | 36 | 1 |
| `Engine.Controller` | 15 | 33 | 0 |
| `GamePlay.ScriptedController` | 16 | 29 | 2 |
| `GUI.GUIMultiComponent` | 12 | 24 | 9 |
| `Engine.GameInfo` | 17 | 22 | 2 |
| `GUI.GUIImageList` | 8 | 31 | 1 |
| `Engine.Actor` | 12 | 24 | 0 |
| `GUI.GUIListBase` | 6 | 27 | 0 |
| `Engine.CheatManager` | 10 | 21 | 0 |
| `GUI.GUIComboBox` | 23 | 2 | 2 |
| `GUI.GUIPage` | 4 | 14 | 8 |
| `Engine.PlayerReplicationInfo` | 4 | 16 | 0 |
| `Engine.Vehicle` | 15 | 3 | 1 |
| `GUI.moComboBox` | 1 | 4 | 13 |
| `GUI.GUISlider` | 1 | 6 | 10 |
| `Engine.HUD` | 7 | 8 | 0 |
| `GUI.GUIHorzList` | 9 | 2 | 4 |
| `Engine.Canvas` | 5 | 9 | 0 |
| `GUI.GUIMenuOption` | 1 | 12 | 0 |
| `GUI.GUIMultiColumnList` | 6 | 6 | 1 |
| `GUI.GUITabControl` | 7 | 3 | 2 |
<!-- /generated:stock-body-diff -->

## How to read the artifacts

- `stock_body_functions.csv` has a row for every function that is not the same. `similarity` is the ratio of shared tokens. `equals`
  names the other stock builds with the same body, or, on a `removed` row, the builds that lack the function too.
- `no stock class` in `stock_body_classes.csv` means no build has the class in that package. 132 engine classes are in that state, and
  37 more exist only in UE2 Runtime 2226. Some may sit in another stock package (`docs/systems/FORK_SURFACE.md`).

## What is not measured

- **Who wrote a difference.** The drop may be an unpublished build after 3236. A change Epic made there would read as Perception's.
- **Default properties.** They are not in the script text (`docs/CLASS_DEFAULTS.md`).
- **Native code.** The same comparison for the C++ bodies is open.

Reproduce (the patches are listed in `docs/ENGINE_LINEAGE.md` §3):

```sh
make stock-body-diff SG1_DUMP=<dump root> UT2004_PATCHES=<folder of w<build>/UT2004-Patch> STOCK_126=<UE2 Runtime 2226 System>
```
