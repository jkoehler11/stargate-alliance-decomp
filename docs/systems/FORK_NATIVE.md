# What Perception changed in the engine's C++ code

Status: **measured for the bodies that can be paired and compared** (2026-12-18) against UT2004 3236, the build the engine was cut
from (`docs/ENGINE_LINEAGE.md` §3). This is the native counterpart of `docs/systems/FORK_BODIES.md`.
Artifacts: `inventory/stock_native_diff.csv` (one row per pair), `inventory/stock_native_control.csv`.
Tool: `tools/stock-native-diff.py` (`make stock-native-diff`; `--check` in `make ci`).

## The result

2,037 functions of the game have a known counterpart in 3236. 689 of them hold something to compare:

* **102 differ** in a string or a float that the code uses.
* **8 are emptied**: they only return here and have a body in 3236.
* **579 agree** in all strings and floats, or in the integers they pass and compare with.

The other 1,348 hold no evidence either way.

**`agrees` does not mean unchanged.** Between two stock builds the rule sees 11 to 37 functions out of a thousand or more whose
instructions differ, so most changes leave these constants alone. A `differs` is worth reading; an `agrees` is not a licence to
copy the stock body.

## What the differences say

* **Pathfinding reaches further.** Seven functions that build or test paths compare with 6,250,000 where 3236 has
  1,440,000. These are squared distances: 2,500 units instead of 1,200. `APawn_actorReachable` has both values and their halves.
  Nothing else in the list is changed so consistently.
* **Navigation markers are placed for a larger body.** Four functions use 30 where 3236 has 26, and `ANavigationPoint_addReachSpecs`
  has 60 for 52, again double. `AMover_AddMyMarker` has 91 for 26.
* **A block of constants moved.** Four floats that 3236 has in `AController_Tick` are in `APawn_TickSpecial` here.
* **The script interpreter says more.** The call, event, jump, log, warning and `GotoState` bodies of `UObject` carry messages that
  3236 does not have.
* **Most of the rest is diagnostics**: 43 functions have a string only here. Level loading, texture and
  garbage-collection code report memory use and progress.
* **The emptied functions** are particle trails (`UTrailEmitter`, three), mesh authentication keys (two), an editor
  hook, terrain lighting and one menu handler. `UModel_Illuminate` is a message and nothing else.

## How bodies are compared

The two builds were compiled for different machines, so instructions are not compared. The tool compares what a compiler keeps: the
strings a body addresses, the floats it loads, and the integers it pushes or compares with. It leaves out what differs everywhere:
the exception labels that the Xbox build does not have, source paths above the file name, and constants every function uses. A
constant found in a function the other side calls was inlined and is no difference.

A pair comes from a registration record, from class-table alignment, or from a name only one body has. A wrong name
gives a wrong pair.

## Controls

* **Wrong pairs do not agree.** Against the stock function next to its own in size, 13 bodies agree and 877 differ.
* **Unchanged code is never reported.** Stock functions with the same instructions in two builds give no `differs` at all.
* **3236 fits best**, as it does for the scripts. The margin is one function over 3204, so this supports the date and
  does not establish it.
* **Not controlled: the compiler.** No stock build made by the Xbox compiler is at hand. A float on one side only
  can be a constant that one compiler folded. A string or float replaced by another is the strongest kind of row.

<!-- generated:stock-native-diff -->
| verdict | functions |
|---|---:|
| agrees | 579 |
| differs | 102 |
| emptied | 8 |
| filled | 0 |
| no evidence | 1348 |
| **paired** | **2037** |

| compared | agrees | differs | emptied | filled | no evidence |
|---|---:|---:|---:|---:|---:|
| the game against 3204 | 578 | 103 | 8 | 0 | 1346 |
| the game against 3236 | 579 | 102 | 8 | 0 | 1346 |
| the game against 3270 | 577 | 106 | 8 | 0 | 1344 |
| the game against 3323 | 576 | 107 | 8 | 0 | 1344 |
| the game against 3339 | 575 | 108 | 8 | 0 | 1344 |
| the game against 3355 | 574 | 109 | 8 | 0 | 1344 |
| the game against 3369 | 574 | 109 | 8 | 0 | 1344 |
| the game against 3236, the function next in size | 13 | 877 | 8 | 1 | 1137 |
| stock 3236 against 3204, changed code | 1040 | 13 | 0 | 0 | 1127 |
| stock 3236 against 3204, unchanged code | 405 | 0 | 0 | 0 | 2978 |
| stock 3236 against 3270, changed code | 996 | 11 | 0 | 0 | 1073 |
| stock 3236 against 3270, unchanged code | 453 | 0 | 0 | 0 | 3034 |
| stock 3236 against 3323, changed code | 1169 | 25 | 0 | 0 | 1600 |
| stock 3236 against 3323, unchanged code | 266 | 0 | 0 | 0 | 2507 |
| stock 3236 against 3339, changed code | 1237 | 32 | 0 | 0 | 2185 |
| stock 3236 against 3339, unchanged code | 174 | 0 | 0 | 0 | 1937 |
| stock 3236 against 3355, changed code | 1236 | 34 | 0 | 0 | 2196 |
| stock 3236 against 3355, unchanged code | 173 | 0 | 0 | 0 | 1925 |
| stock 3236 against 3369, changed code | 1232 | 37 | 0 | 0 | 2188 |
| stock 3236 against 3369, unchanged code | 174 | 0 | 0 | 0 | 1934 |

| `differs` by | on both sides | only in the game | only in 3236 |
|---|---:|---:|---:|
| string | 16 | 43 | 13 |
| float | 20 | 11 | 8 |

| floats in 3236 | floats here | functions |
|---|---|---|
| 1.44e+06 | 6.25e+06 | `ANavigationPoint_ProscribedPathTo`, `APawn_pointReachable`, `APickup_execAddToNavigation`, `ARoadPathNode_ProscribedPathTo`, `FPathBuilder_Pass2From`, `FPathBuilder_createPaths` |
| 26 | 30 | `AAIScript_AddMyMarker`, `ANavigationPoint_FindBase`, `APickup_AddMyMarker`, `ASVehicleFactory_AddMyMarker` |
| 4 | 0.01 | `AAmbientSound_Tick` |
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

* 1,348 pairs need a comparison of their logic, by reading or by matching code.
* Functions without a stock name are not in the table. Perception's own functions are among them.
* The renderer is not compared. 3236 has a Direct3D 8 renderer too (`D3DDrv.dll`), but it exports only 24 usable names, and one of them
  (the constructor of `UD3DRenderDevice`) is in the game's map. Its bodies have to be paired by their strings first.
