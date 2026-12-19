# What Perception changed in the engine's C++ code

Status: **measured for the bodies that can be paired and compared** (2026-12-18) against UT2004 3236, the build the engine was cut
from (`docs/ENGINE_LINEAGE.md` §3). This is the native counterpart of `docs/systems/FORK_BODIES.md`.
Artifacts: `inventory/stock_native_diff.csv` (one row per pair), `inventory/stock_native_control.csv`.
Tool: `tools/stock-native-diff.py` (`make stock-native-diff`; `--check` in `make ci`).
A second comparison, of the object fields each body uses, is in [its own section](#which-fields-a-body-uses):
`inventory/stock_field_diff.csv`, `inventory/stock_field_control.csv`, `tools/stock-field-diff.py` (`make stock-field-diff`).

## The result

2,267 functions of the game have a known counterpart in 3236. 826 of them hold something to compare:

* **137 differ** in a string or a float that the code uses.
* **8 are emptied**: they only return here and have a body in 3236.
* **681 agree** in all strings and floats, or in the integers they pass and compare with.

The other 1,441 hold no constants to compare. The fields they use settle 516 of them: 425 agree and 91 differ. 925 stay open.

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

## Which fields a body uses

Most bodies have no constant of their own, but nearly all touch their object. `tools/stock-field-diff.py` follows `this` through a body
and names every offset it reads or writes (`docs/CLASS_LAYOUT.md`), in each build with that build's own layout. A field that moved
keeps its name. 1,581 of the pairs are methods of a class both builds lay out: **714 use the same fields, 198 do not, 669 show none.**

What it adds to the list above:

* **Movement knows new states.** `APawn_performPhysics` uses sprinting, sniping, stealth, passive, forced crouch, forced walk and
  super-jump fields that 3236 does not declare. `AController_execMoveToward` and `APawn_moveToward` have an offset to the move target and a notice
  for getting close to it. `APawn_SetBase` and `APawn_physFalling` keep the velocity of the last base.
* **The menus are a different branch of the GUI.** The game's GUI has no drag and drop, context menu, font scale or required style; 3236
  uses them all over. It has its own colour and motion animation, a controller that can be unplugged, and an idle timer that starts an
  attract mode. This does not say who removed what: 3236's GUI features may be younger than the copy the game started from.
* **Ambient sounds fade out** in `AAmbientSound_Tick`, with four fields of their own.
* **Cutscenes can be skipped**: `ASceneManager_Tick` reads a skip flag of the level.
* **The save-game manifest is gone** from the five `GameInfo` data-object functions.

Limits: the trace loses an object that comes from an argument, a global or a call, or that is parked on the stack in a body
without a frame pointer. `agrees` means the same fields, not the same logic. Differences in a `noexport` class are not counted, because its offsets
are unsure.

Controls: the next function of the same class agrees on three fields or more in 18 cases, the right one in 292. Stock code
that is the same in two builds almost never differs. This comparison cannot tell the neighbouring builds apart.

<!-- generated:stock-field-diff -->
| by constants | fields agree | fields differ | no field evidence |
|---|---:|---:|---:|
| agrees | 257 | 63 | 102 |
| differs | 32 | 40 | 22 |
| emptied | 0 | 4 | 1 |
| no evidence | 425 | 91 | 544 |
| **all** | **714** | **198** | **669** |

| compared | agrees | of them on 3 fields or more | differs | no evidence |
|---|---:|---:|---:|---:|
| the game against 3204 | 713 | 292 | 199 | 667 |
| the game against 3236 | 714 | 292 | 198 | 667 |
| the game against 3270 | 714 | 292 | 198 | 667 |
| the game against 3369 | 711 | 289 | 201 | 667 |
| the game against 3236, the next function of the class | 176 | 18 | 611 | 609 |
| stock 3236 against 3204, changed code | 44 | 33 | 18 | 7 |
| stock 3236 against 3204, unchanged code | 1432 | 691 | 2 | 1828 |
| stock 3236 against 3270, changed code | 32 | 22 | 7 | 6 |
| stock 3236 against 3270, unchanged code | 1457 | 714 | 0 | 1833 |
| stock 3236 against 3369, changed code | 86 | 68 | 38 | 27 |
| stock 3236 against 3369, unchanged code | 1372 | 637 | 0 | 1810 |

Fields only the game declares, in functions 3236 has: 67 fields, 38 functions.

| class | fields | used in |
|---|---|---|
| `Actor` | `AffectType`, `bNewFall`, `bReplicateKarma` | `AActor_GetOptimizedRepList`, `AActor_PostEditChange`, `AActor_setPhysics`, `APawn_physFalling` |
| `AmbientSound` | `FadeOutLifeTime`, `FadeOutSpentTime`, `FadeOutStartVolume`, `bFadintOutNow` | `AAmbientSound_Tick` |
| `BaseGUIController` | `bControllerUnplugged` | `UGUIController_NativeKeyEvent`, `UGUIController_NativePostRender`, `UGUIController_NativePreRender`, `UGUIController_NativeTick` |
| `Controller` | `AIMsgManager`, `MoveTargetOffset`, `NotifyApproachingDestinationDist` | `AController_execMoveToward`, `APawn_moveToward`, `APlayerController_CleanupSubObjects` |
| `Emitter` | `GlobalScale` | `UParticleEmitter_SpawnParticle`, `UParticleEmitter_UpdateParticles` |
| `GUIButton` | `TextAlignment` | `UGUIButton_Draw` |
| `GUIComponent` | `ColorFrame`, `ComponentColor`, `LoopAnimation`, `SavedCanvasStateDepth`, `bOverrideStyle`, `echoColorFrame`, `echoMotionFrame`, `echoSizeFrame` | `UGUIButton_Draw`, `UGUIComponent_PreDraw`, `UGUIController_NativePostRender`, `UGUIImage_Draw`, `UGUILabel_Draw`, `UGUIMultiComponent_Draw`, `UGUIPanel_Draw` |
| `GUIController` | `ControllerId`, `ControllerMask`, `DeleteStack`, `IdleSeconds`, `JoyDeadZone`, `MaxIdleSeconds`, `NumRepeats`, `OverlayFadePercent`, `RestartSeconds`, `TopControl`, `bAttractEnabled`, `bHideMouseCursor` | `UGUIController_DesignKeyEvent`, `UGUIController_NativeKeyEvent`, `UGUIController_NativePostRender`, `UGUIController_NativePreRender`, `UGUIController_NativeTick` |
| `GUIHorzList` | `bCenterVisibleElements` | `UGUIHorzList_Draw` |
| `GUIImage` | `U`, `UL`, `V`, `VL` | `UGUIImage_Draw` |
| `GUILabel` | `ActualTextFont`, `ScaleX`, `ScaleY`, `TextLinesOffset` | `UGUILabel_Draw` |
| `GUIListBase` | `ItemStyle`, `interItemGutter` | `UGUIHorzList_Draw`, `UGUIVertList_Draw`, `UGUIVertList_PreDraw` |
| `GUIMultiColumnList` | `Columns`, `bNeedsSorting`, `bSortDescending` | `UGUIMultiColumnListHeader_Draw`, `UGUIMultiColumnListHeader_MousePressed`, `UGUIMultiColumnList_execSortList` |
| `GUIStyles` | `ScaleX`, `ScaleY` | `UGUIScrollText_PreDraw`, `UGUIScrollText_execGetWordUnderCursor` |
| `LevelInfo` | `bMatineeSkipActive` | `ASceneManager_Tick` |
| `ParticleEmitter` | `DeferredParticleLocations` | `UParticleEmitter_UpdateParticles`, `UParticleEmitter_execSpawnParticle` |
| `Pawn` | `AnimationSetID`, `ForceCrouchTime`, `LastBaseVelocity`, `OldCurrPathVec`, `bCanSuperJump`, `bForceRotateToDesired`, `bIsPassive`, `bIsSniping`, `bIsSprinting`, `bMustCrouch`, `bMustWalk`, `bSpecificReachedDestCheck`, `bWantsToStealth` | `AController_execMoveToward`, `APawn_GetOptimizedRepList`, `APawn_SetBase`, `APawn_TickSpecial`, `APawn_moveToward`, `APawn_performPhysics`, `APawn_physFalling`, `APawn_processHitWall` |
| `PlayerController` | `SceneReplicationInfo` | `APlayerController_GetOptimizedRepList` |
| `PlayerReplicationInfo` | `PawnName` | `APlayerReplicationInfo_GetOptimizedRepList` |
| `SceneManager` | `bTickOneMore` | `ASceneManager_Tick` |

Fields only 3236 declares, gone from functions the game has: 81 fields, 54 functions.

| class | fields | used in |
|---|---|---|
| `GUIButton` | `CaptionEffectStyle`, `bAutoSize`, `bWrapCaption` | `UGUIButton_Draw` |
| `GUICheckBoxButton` | `CheckedOverlay`, `bAllOverlay` | `UGUICheckBoxButton_Draw` |
| `GUIComponent` | `ContextMenu`, `DropState`, `FontScale`, `LastMenuState`, `MouseOffset`, `__OnDragOver__Delegate`, `__OnEndDrag__Delegate`, `__OnHover__Delegate`, `__OnRendered__Delegate`, `bBoundToParent`, `bDropSource`, `bDropTarget`, `bNeverScale`, `bRequiresStyle`, `bScaleToParent` | `UGUIButton_Draw`, `UGUICheckBoxButton_Draw`, `UGUIComponent_Draw`, `UGUIComponent_MouseHover`, `UGUIComponent_MouseMove`, `UGUIComponent_MousePressed`, `UGUIComponent_MouseReleased`, `UGUIComponent_PreDraw`, `UGUIComponent_SetAdjustedDims`, `UGUIController_DesignKeyEvent`, `UGUIController_LookUnderCursor`, `UGUIController_MousePressed`, `UGUIController_MouseReleased`, `UGUIController_NativeKeyEvent`, `UGUIEditBox_Draw`, `UGUIHorzList_Draw`, `UGUIImage_Draw`, `UGUILabel_Draw`, `UGUIMultiColumnListHeader_Draw`, `UGUIMultiColumnListHeader_PreDraw`, `UGUIMultiComponent_PreDraw`, `UGUIPanel_Draw`, `UGUIProgressBar_Draw`, `UGUIScrollText_Draw`, `UGUIScrollText_PreDraw`, `UGUIScrollText_execGetWordUnderCursor`, `UGUITabButton_Draw`, `UGUITabControl_Draw`, `UGUITabControl_PreDraw`, `UGUITitleBar_PreDraw`, `UGUIVertList_Draw`, `UGUIVertList_PreDraw` |
| `GUIContextMenu` | `ItemIndex`, `SelectionStyle` | `UGUIController_NativeKeyEvent` |
| `GUIController` | `ContextMenu`, `DesignerMenu`, `DropSource`, `DropTarget`, `MouseCursorBounds`, `MouseOver`, `bFixedMouseSize`, `bModulateStackedMenus` | `UGUIComponent_MouseReleased`, `UGUIController_CreatePropertyWindow`, `UGUIController_DesignKeyEvent`, `UGUIController_LookUnderCursor`, `UGUIController_MouseReleased`, `UGUIController_NativeKeyEvent`, `UGUIController_NativePostRender`, `UGUIController_NativePreRender`, `UGUIController_NativeTick`, `UGUIPage_NativeKeyEvent` |
| `GUIFont` | `FallBackRes`, `NormalXRes`, `bScaled` | `UGUIFont_execGetFont` |
| `GUIImage` | `DropShadow`, `DropShadowX`, `DropShadowY`, `ImageColor`, `X1`, `X2`, `X3`, `Y1`, `Y2`, `Y3` | `UGUIImage_Draw` |
| `GUILabel` | `FocusedTextColor`, `HilightColor`, `HilightOffsetX`, `HilightOffsetY`, `ShadowColor`, `ShadowOffsetX`, `ShadowOffsetY` | `UGUILabel_Draw` |
| `GUIListBase` | `DropIndex`, `ItemCount`, `OutlineStyle`, `SelectedBKColor`, `SelectedImage`, `SelectedItems`, `SelectedStyle`, `__OnTrack__Delegate`, `bHotTrackSound` | `UGUIHorzList_Draw`, `UGUIMultiColumnList_execAddedItem`, `UGUIMultiColumnList_execRemovedItem`, `UGUIScrollText_Draw`, `UGUIScrollText_PreDraw`, `UGUIVertList_Draw` |
| `GUIMultiColumnList` | `ColumnHeadingHints`, `ColumnHeadings`, `NeedsSorting`, `SortDescending` | `UGUIMultiColumnListHeader_Draw`, `UGUIMultiColumnListHeader_MouseHover`, `UGUIMultiColumnListHeader_MousePressed`, `UGUIMultiColumnList_execSortList` |
| `GUIMultiColumnListHeader` | `BarStyle` | `UGUIMultiColumnListHeader_Draw` |
| `GUIPage` | `InactiveFadeColor`, `bCaptureInput` | `UGUIController_MousePressed`, `UGUIController_MouseReleased`, `UGUIController_NativeKeyEvent`, `UGUIController_NativeKeyType`, `UGUIController_NativePostRender`, `UGUIPage_MousePressed`, `UGUIPage_MouseReleased` |
| `GUIPanel` | `__OnPostDraw__Delegate` | `UGUIPanel_Draw` |
| `GUIProgressBar` | `BarDirection` | `UGUIProgressBar_Draw` |
| `GUIScrollText` | `StringElements`, `bReceivedNewContent` | `UGUIScrollText_Draw`, `UGUIScrollText_PreDraw`, `UGUIScrollText_execGetWordUnderCursor` |
| `GUIStyles` | `FontBKColors` | `UGUIVertList_Draw` |
| `GUITabControl` | `MyFooter`, `PendingTab`, `bDrawTabAbove` | `UGUITabControl_Draw`, `UGUITabControl_PreDraw` |
| `GUITitleBar` | `DockAlign` | `UGUITitleBar_PreDraw` |
| `GUIToolTip` | `bTrackInput` | `UGUIController_NativeKeyEvent` |
| `GUIVertList` | `__GetItemHeight__Delegate` | `UGUIVertList_PreDraw` |
| `GameInfo` | `SaveGameManifest` | `AGameInfo_execAllDataObjects`, `AGameInfo_execCreateDataObject`, `AGameInfo_execDeleteDataObject`, `AGameInfo_execLoadDataObject`, `AGameInfo_execSavePackage` |
| `ParticleEmitter` | `MeshVertsAndNormals` | `UParticleEmitter_SpawnParticle`, `UParticleEmitter_UpdateParticles` |
| `WeaponAttachment` | `SpawnHitCount`, `mHitLocation` | `AWeaponAttachment_GetOptimizedRepList` |
<!-- /generated:stock-field-diff -->

## What is left

* 925 pairs have neither constants nor fields to compare, and need a comparison of their logic, by reading or by matching code.
* Functions without a stock name are not in the table. Perception's own functions are among them.
* Most of the renderer's own functions: `D3DDrv.dll` labels few of the functions below the interface, such as the pixel-shader and
  texture-cache code.
