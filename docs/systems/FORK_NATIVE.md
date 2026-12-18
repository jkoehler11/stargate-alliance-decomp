# What Perception changed in the engine's C++ code

Status: **measured for the bodies that can be paired and compared** (2026-12-18) against UT2004 3236, the build the engine was cut
from (`docs/ENGINE_LINEAGE.md` §3). This is the native counterpart of `docs/systems/FORK_BODIES.md`.
Artifacts: `inventory/stock_native_diff.csv` (one row per pair), `inventory/stock_native_control.csv`.
Tool: `tools/stock-native-diff.py` (`make stock-native-diff`; `--check` in `make ci`).

## The result

2,267 functions of the game have a known counterpart in 3236. 826 of them hold something to compare:

* **137 differ** in a string or a float that the code uses.
* **8 are emptied**: they only return here and have a body in 3236.
* **681 agree** in all strings and floats, or in the integers they pass and compare with.

The other 1,441 hold no evidence either way.

**`agrees` does not mean unchanged.** Between two stock builds the rule sees 11 to 43 functions out of two thousand or more whose
instructions differ, so most changes leave these constants alone. A `differs` is worth reading; an `agrees` is not a licence to
copy the stock body.

## What the differences say

* **Pathfinding reaches further.** Seven functions that build or test paths compare with 6,250,000 where 3236 has
  1,440,000. These are squared distances: 2,500 units instead of 1,200. `APawn_actorReachable` has both values and their halves, and
  `AController_SetRouteCache` has 1,875 for 900, three quarters of each.
  Nothing else in the list is changed so consistently.
* **Navigation markers are placed for a larger body.** Four functions use 30 where 3236 has 26, and `ANavigationPoint_addReachSpecs`
  has 60 for 52, again double. `AFlyingPathNode_addReachSpecs` has 30 and 60 too, with several larger sizes. `AMover_AddMyMarker` has 91 for 26.
* **A block of constants moved.** Four floats that 3236 has in `AController_Tick` are in `APawn_TickSpecial` here.
* **The script interpreter says more.** The call, event, jump, log, warning and `GotoState` bodies of `UObject` carry messages that
  3236 does not have.
* **Most of the rest is diagnostics**: 54 functions have a string only here. Level loading, texture and
  garbage-collection code report memory use and progress.
* **The emptied functions** are particle trails (`UTrailEmitter`, three), mesh authentication keys (two), an editor
  hook, terrain lighting and one menu handler. `UModel_Illuminate` is a message and nothing else.

## The renderer

`D3DDrv` is 3236's renderer, built for the Xbox. 27 of its functions have a counterpart: 10 agree, 8 differ and 9 hold no evidence.

* The material setup for shader, simple, terrain and projector materials agrees, and so do vertex streams and index buffers.
* The interface the engine draws through has 65 slots. 3236's has 33. The 3236 methods keep their order, with new ones between
  them (`docs/LINEAGE_NAMES.md`).
* Every cached render state has a number one higher than in 3236, so the game caches one more state before the first of them.
* The statistics count back-buffer copies and commits, which 3236 does not have.
* The device's console commands can list and launch maps.

## How bodies are compared

The two builds were compiled for different machines, so instructions are not compared. The tool compares what a compiler keeps: the
strings a body addresses, the floats it loads, and the integers it pushes or compares with. It leaves out what differs everywhere:
the exception labels that the Xbox build does not have, source paths above the file name, and constants every function uses. A
constant found in a function the other side calls was inlined and is no difference.

A pair comes from a registration record, from class-table alignment, from a string only one body has on each side, from an
exception label, from a slot of the render interface, or from a name only one body has. A wrong name gives a wrong pair.

## Controls

* **Wrong pairs do not agree.** Against the stock function next to its own in size, 13 bodies agree and 1,032 differ.
* **Unchanged code is never reported.** Stock functions with the same instructions in two builds give no `differs` at all.
* **3236 fits best**, as it does for the scripts. The margin is one function over 3204, so this supports the date and
  does not establish it.
* **Not controlled: the compiler.** No stock build made by the Xbox compiler is at hand. A float on one side only
  can be a constant that one compiler folded. A string or float replaced by another is the strongest kind of row.

<!-- generated:stock-native-diff -->
| verdict | functions |
|---|---:|
| agrees | 681 |
| differs | 137 |
| emptied | 8 |
| filled | 0 |
| no evidence | 1441 |
| **paired** | **2267** |

| compared | agrees | differs | emptied | filled | no evidence |
|---|---:|---:|---:|---:|---:|
| the game against 3204 | 678 | 138 | 8 | 0 | 1439 |
| the game against 3236 | 679 | 137 | 8 | 0 | 1439 |
| the game against 3270 | 677 | 141 | 8 | 0 | 1437 |
| the game against 3323 | 674 | 144 | 8 | 0 | 1437 |
| the game against 3339 | 671 | 147 | 8 | 0 | 1437 |
| the game against 3355 | 670 | 148 | 8 | 0 | 1437 |
| the game against 3369 | 669 | 149 | 8 | 0 | 1437 |
| the game against 3236, the function next in size | 13 | 1032 | 8 | 1 | 1212 |
| stock 3236 against 3204, changed code | 1140 | 13 | 0 | 0 | 1186 |
| stock 3236 against 3204, unchanged code | 460 | 0 | 0 | 0 | 3003 |
| stock 3236 against 3270, changed code | 1090 | 11 | 0 | 0 | 1123 |
| stock 3236 against 3270, unchanged code | 517 | 0 | 0 | 0 | 3067 |
| stock 3236 against 3323, changed code | 1275 | 27 | 0 | 0 | 1658 |
| stock 3236 against 3323, unchanged code | 316 | 0 | 0 | 0 | 2532 |
| stock 3236 against 3339, changed code | 1380 | 35 | 0 | 0 | 2260 |
| stock 3236 against 3339, unchanged code | 180 | 0 | 0 | 0 | 1951 |
| stock 3236 against 3355, changed code | 1384 | 38 | 0 | 0 | 2273 |
| stock 3236 against 3355, unchanged code | 173 | 0 | 0 | 0 | 1937 |
| stock 3236 against 3369, changed code | 1372 | 43 | 0 | 0 | 2263 |
| stock 3236 against 3369, unchanged code | 180 | 0 | 0 | 0 | 1948 |

| `differs` by | on both sides | only in the game | only in 3236 |
|---|---:|---:|---:|
| string | 27 | 54 | 20 |
| float | 22 | 15 | 9 |

| floats in 3236 | floats here | functions |
|---|---|---|
| 1.44e+06 | 6.25e+06 | `ANavigationPoint_ProscribedPathTo`, `APawn_pointReachable`, `APickup_execAddToNavigation`, `ARoadPathNode_ProscribedPathTo`, `FPathBuilder_Pass2From`, `FPathBuilder_createPaths` |
| 26 | 30 | `AAIScript_AddMyMarker`, `ANavigationPoint_FindBase`, `APickup_AddMyMarker`, `ASVehicleFactory_AddMyMarker` |
| 4 | 0.01 | `AAmbientSound_Tick` |
| 900 | 1875 | `AController_SetRouteCache` |
| 29, 52 | 25, 30, 40, 60, 62, 91, 150, 300 | `AFlyingPathNode_addReachSpecs` |
| 26 | 91 | `AMover_AddMyMarker` |
| 52 | 60 | `ANavigationPoint_addReachSpecs` |
| 720000, 1.44e+06 | 3.125e+06, 6.25e+06 | `APawn_actorReachable` |
| 0.51, 200 | 0.6, 300, 999 | `APawn_moveToward` |
| 0.0001, 100 | 1e-06 | `ASceneManager_GetActionPctFromScenePct` |
| 80 | 25 | `FPathBuilder_newPath` |
| 1.5 | 0.0078125 | `UShadowBitmapMaterial_Get` |
| 6 | 0.1 | `USkeletalMeshInstance_GetFrame` |
| 0.35 | 6 | `USkeletalMeshInstance_Render` |

Emptied: `AInterpolationPoint_PostEditMove`, `UGUIComponent_MouseHover`, `USkeletalMesh_CreateAuthenticationKey`, `USkeletalMesh_ValidateAuthenticationKey`, `UTerrainPrimitive_Illuminate`, `UTrailEmitter_SpawnParticle`, `UTrailEmitter_UpdateParticle`, `UTrailEmitter_UpdateParticles`.

Filled: none.
<!-- /generated:stock-native-diff -->

## What is left

* 1,441 pairs need a comparison of their logic, by reading or by matching code.
* Functions without a stock name are not in the table. Perception's own functions are among them.
* Most of the renderer's own functions: `D3DDrv.dll` labels few of the functions below the interface, such as the pixel-shader and
  texture-cache code.
