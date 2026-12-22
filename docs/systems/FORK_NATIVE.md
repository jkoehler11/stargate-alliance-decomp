# What Perception changed in the engine's C++ code

Status: **measured for the bodies that can be paired and compared** (2026-12-18) against UT2004 3236, the build the engine was cut
from (`docs/ENGINE_LINEAGE.md` §3). This is the native counterpart of `docs/systems/FORK_BODIES.md`.
Artifacts: `inventory/stock_native_diff.csv` (one row per pair), `inventory/stock_native_control.csv`.
Tool: `tools/stock-native-diff.py` (`make stock-native-diff`; `--check` in `make ci`).
A second comparison, of the object fields each body uses, is in [its own section](#which-fields-a-body-uses):
`inventory/stock_field_diff.csv`, `inventory/stock_field_control.csv`, `tools/stock-field-diff.py` (`make stock-field-diff`).
A third, of what the bodies do, is in [the section after it](#which-bodies-do-the-same): `inventory/stock_logic_match.csv`,
`inventory/stock_logic_links.csv`, `inventory/stock_logic_control.csv`, `tools/stock-logic-match.py` (`make stock-logic-match`).

## The result

3,633 functions of the game have a known counterpart in 3236. Three comparisons look at them, each at what the one before cannot see:

* **Constants.** 1,157 hold something to compare. 187 differ in a string or a float, 11 are emptied (they only return here and
  have a body in 3236), 959 agree.
* **Fields.** Of the 2,476 without a constant, 504 use the same object fields and 98 do not.
* **Logic.** 1,978 functions do the same as in 3236 on every path that was followed, many of them made by the class macros. That settles 1,483 of the 1,874 that neither constants nor
  fields could decide.

**391 stay open.** They have no constants, no fields and no proof.

**`agrees` does not mean unchanged; only `same` in the logic comparison says that.** Between two stock builds the rule sees 11 to 43 functions out of two thousand or more whose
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

`D3DDrv` is 3236's renderer, built for the Xbox. 30 of its functions have a counterpart: 10 agree, 9 differ and 11 hold no evidence.

* The material setup for shader, simple, terrain and projector materials agrees, and so do vertex streams and index buffers.
* The interface the engine draws through has 65 slots. 3236's has 33. The 3236 methods keep their order, with new ones between
  them (`docs/LINEAGE_NAMES.md`).
* Every cached render state has a number one higher than in 3236, so the game caches one more state before the first of them.
* The statistics count back-buffer copies and commits, which 3236 does not have.
* The device's console commands can list and launch maps.

**Perception added two settings to the renderer.** `UD3DRenderDevice_StaticConstructor` (`0x002b0050`) registers the options of the render device.
It has the 21 of 3236 and two more:

* `UseXBoxFSAA` is edge smoothing. The device is then created with multisample type `0x1121` in place of `0x11`. The shipped `Default.ini` turns it off.
* `UseMiniCommit` gives a draw a shorter update of the render state (`0x002bd6f0`) when two counters of the renderer are equal and not zero.
  No shipped `.ini` file turns it on.

## How bodies are compared

The two builds were compiled for different machines, so instructions are not compared. The tool compares what a compiler keeps: the
strings a body addresses, the floats it loads, and the integers it pushes or compares with. It leaves out what differs everywhere:
the exception labels that the Xbox build does not have, source paths above the file name, and constants every function uses. A
constant found in a function the other side calls was inlined and is no difference.

A pair comes from a registration record, from class-table alignment, from a string only one body has on each side, from an
exception label, from a slot of the render interface, from a call in a proven body, or from a name only one body has. A wrong name gives a wrong pair.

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
| agrees | 959 |
| differs | 187 |
| emptied | 11 |
| filled | 0 |
| no evidence | 2476 |
| **paired** | **3633** |

| compared | agrees | differs | emptied | filled | no evidence |
|---|---:|---:|---:|---:|---:|
| the game against 3204 | 954 | 190 | 11 | 0 | 2473 |
| the game against 3236 | 957 | 186 | 11 | 0 | 2474 |
| the game against 3270 | 954 | 191 | 11 | 0 | 2472 |
| the game against 3323 | 949 | 195 | 11 | 0 | 2473 |
| the game against 3339 | 945 | 198 | 11 | 0 | 2474 |
| the game against 3355 | 944 | 199 | 11 | 0 | 2474 |
| the game against 3369 | 940 | 203 | 11 | 0 | 2474 |
| the game against 3236, the function next in size | 14 | 1427 | 11 | 2 | 2178 |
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
| string | 32 | 73 | 31 |
| float | 27 | 24 | 12 |

| floats in 3236 | floats here | functions |
|---|---|---|
| 1.44e+06 | 6.25e+06 | `ANavigationPoint_ProscribedPathTo`, `APawn_pointReachable`, `APickup_execAddToNavigation`, `ARoadPathNode_ProscribedPathTo`, `FPathBuilder_Pass2From`, `FPathBuilder_createPaths` |
| 26 | 30 | `AAIScript_AddMyMarker`, `ANavigationPoint_FindBase`, `APickup_AddMyMarker`, `ASVehicleFactory_AddMyMarker` |
| 4 | 0.01 | `AAmbientSound_Tick` |
| 900 | 1875 | `AController_SetRouteCache` |
| 29, 52 | 25, 30, 40, 60, 62, 91, 150, 300 | `AFlyingPathNode_addReachSpecs` |
| 26 | 91 | `AMover_AddMyMarker` |
| 52 | 60 | `ANavigationPoint_addReachSpecs` |
| 2400 | 5000 | `APawn_CheckDetour` |
| 72, 100 | 40, 120 | `APawn_ReachedDestination` |
| 720000, 1.44e+06 | 3.125e+06, 6.25e+06 | `APawn_actorReachable` |
| 1e-08, 0.9, 720000, 1.44e+06 | 3.125e+06, 6.25e+06, 1.25e+07 | `APawn_findPathToward` |
| 0.51, 200 | 0.6, 300, 999 | `APawn_moveToward` |
| 44 | 91 | `APawn_swimReachable` |
| 0.0001, 100 | 1e-06 | `ASceneManager_GetActionPctFromScenePct` |
| 80 | 25 | `FPathBuilder_newPath` |
| 16384, 32768, 65535 | 64.5, 128, 255 | `UD3DRenderDevice_UpdateGamma` |
| 1.5 | 0.0078125 | `UShadowBitmapMaterial_Get` |
| 6 | 0.1 | `USkeletalMeshInstance_GetFrame` |
| 0.35 | 6 | `USkeletalMeshInstance_Render` |

Emptied: `AInterpolationPoint_PostEditMove`, `FRawIndexBuffer_Stripify`, `UGUIComponent_MouseHover`, `USkeletalMesh_CreateAuthenticationKey`, `USkeletalMesh_ValidateAuthenticationKey`, `UTerrainPrimitive_Illuminate`, `UTrailEmitter_SpawnParticle`, `UTrailEmitter_UpdateParticle`, `UTrailEmitter_UpdateParticles`, `appBaseDir`, `appClipboardCopy`.

Filled: none.
<!-- /generated:stock-native-diff -->

## Which fields a body uses

Most bodies have no constant of their own, but nearly all touch their object. `tools/stock-field-diff.py` follows `this` through a body
and names every offset it reads or writes (`docs/CLASS_LAYOUT.md`), in each build with that build's own layout. A field that moved
keeps its name. 2,279 of the pairs are methods of a class both builds lay out: **863 use the same fields, 220 do not, 1,196 show none.**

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

Controls: the next function of the same class agrees on three fields or more in 26 cases, the right one in 336. Stock code
that is the same in two builds almost never differs. This comparison cannot tell the neighbouring builds apart.

<!-- generated:stock-field-diff -->
| by constants | fields agree | fields differ | no field evidence |
|---|---:|---:|---:|
| agrees | 319 | 73 | 126 |
| differs | 40 | 45 | 30 |
| emptied | 0 | 4 | 1 |
| no evidence | 504 | 98 | 1039 |
| **all** | **863** | **220** | **1196** |

| compared | agrees | of them on 3 fields or more | differs | no evidence |
|---|---:|---:|---:|---:|
| the game against 3204 | 862 | 381 | 221 | 1193 |
| the game against 3236 | 863 | 380 | 220 | 1193 |
| the game against 3270 | 861 | 379 | 222 | 1193 |
| the game against 3369 | 858 | 375 | 225 | 1193 |
| the game against 3236, the next function of the class | 203 | 25 | 906 | 914 |
| stock 3236 against 3204, changed code | 43 | 32 | 19 | 7 |
| stock 3236 against 3204, unchanged code | 1435 | 699 | 2 | 1825 |
| stock 3236 against 3270, changed code | 32 | 22 | 7 | 6 |
| stock 3236 against 3270, unchanged code | 1460 | 722 | 0 | 1830 |
| stock 3236 against 3369, changed code | 85 | 67 | 39 | 27 |
| stock 3236 against 3369, unchanged code | 1375 | 645 | 0 | 1807 |

Fields only the game declares, in functions 3236 has: 73 fields, 45 functions.

| class | fields | used in |
|---|---|---|
| `Actor` | `AffectType`, `bNewFall`, `bReplicateKarma` | `AActor_GetOptimizedRepList`, `AActor_PostEditChange`, `AActor_setPhysics`, `APawn_physFalling` |
| `AmbientSound` | `FadeOutLifeTime`, `FadeOutSpentTime`, `FadeOutStartVolume`, `bFadintOutNow` | `AAmbientSound_Tick` |
| `BaseGUIController` | `bControllerUnplugged` | `UGUIController_NativeKeyEvent`, `UGUIController_NativePostRender`, `UGUIController_NativePreRender`, `UGUIController_NativeTick` |
| `Controller` | `AIMsgManager`, `EnemyReacquiredTime`, `MoveTargetOffset`, `NotifyApproachingDestinationDist` | `AController_LineOfSightTo`, `AController_execMoveToward`, `APawn_moveToward`, `APlayerController_CleanupSubObjects` |
| `Emitter` | `GlobalScale` | `UParticleEmitter_SpawnParticle`, `UParticleEmitter_UpdateParticles` |
| `GUIButton` | `TextAlignment` | `UGUIButton_Draw` |
| `GUIComponent` | `ColorFrame`, `ComponentColor`, `LoopAnimation`, `SavedCanvasStateDepth`, `bOverrideStyle`, `echoColorFrame`, `echoMotionFrame`, `echoSizeFrame` | `UGUIButton_Draw`, `UGUIComponent_PreDraw`, `UGUIController_NativePostRender`, `UGUIImage_Draw`, `UGUILabel_Draw`, `UGUIMultiComponent_Draw`, `UGUIPanel_Draw` |
| `GUIController` | `ControllerId`, `ControllerMask`, `DeleteStack`, `IdleSeconds`, `JoyDeadZone`, `MaxIdleSeconds`, `NumRepeats`, `OverlayFadePercent`, `RestartSeconds`, `TopControl`, `bAttractEnabled`, `bHideMouseCursor` | `UGUIController_DesignKeyEvent`, `UGUIController_NativeKeyEvent`, `UGUIController_NativePostRender`, `UGUIController_NativePreRender`, `UGUIController_NativeTick`, `UGUIController_ShowProperties` |
| `GUIHorzList` | `bCenterVisibleElements` | `UGUIHorzList_Draw` |
| `GUIImage` | `U`, `UL`, `V`, `VL` | `UGUIImage_Draw` |
| `GUILabel` | `ActualTextFont`, `ScaleX`, `ScaleY`, `TextLinesOffset` | `UGUILabel_Draw` |
| `GUIListBase` | `ItemStyle`, `interItemGutter` | `UGUIHorzList_Draw`, `UGUIVertList_Draw`, `UGUIVertList_PreDraw` |
| `GUIMultiColumnList` | `Columns`, `bNeedsSorting`, `bSortDescending` | `UGUIMultiColumnListHeader_Draw`, `UGUIMultiColumnListHeader_MousePressed`, `UGUIMultiColumnList_execSortList` |
| `GUIStyles` | `ScaleX`, `ScaleY` | `UGUIScrollText_PreDraw`, `UGUIScrollText_execGetWordUnderCursor`, `UGUIStyles_TextSize` |
| `LevelInfo` | `bMatineeSkipActive` | `ASceneManager_Tick` |
| `ParticleEmitter` | `DeferredParticleLocations` | `UParticleEmitter_UpdateParticles`, `UParticleEmitter_execSpawnParticle` |
| `Pawn` | `AnimationSetID`, `ForceCrouchTime`, `LastBaseVelocity`, `OldCurrPathVec`, `ReachedDestCheckRadius`, `SprintPct`, `SuperJumpZ`, `bCanSuperJump`, `bForceRotateToDesired`, `bIsPassive`, `bIsSniping`, `bIsSprinting`, `bMustCrouch`, `bMustWalk`, `bSpecificReachedDestCheck`, `bStrictReachedDest`, `bWantsToStealth` | `AController_execMoveToward`, `APawn_GetOptimizedRepList`, `APawn_ReachedDestination`, `APawn_SetBase`, `APawn_SuggestJumpVelocity`, `APawn_TickSpecial`, `APawn_calcVelocity`, `APawn_moveToward`, `APawn_performPhysics`, `APawn_physFalling`, `APawn_processHitWall` |
| `PlayerController` | `SceneReplicationInfo` | `APlayerController_GetOptimizedRepList` |
| `PlayerReplicationInfo` | `PawnName` | `APlayerReplicationInfo_GetOptimizedRepList` |
| `SceneManager` | `bTickOneMore` | `ASceneManager_Tick` |
| `Vehicle` | `OversteerDotFactor` | `AVehicle_SteerVehicle` |

Fields only 3236 declares, gone from functions the game has: 83 fields, 56 functions.

| class | fields | used in |
|---|---|---|
| `GUIButton` | `CaptionEffectStyle`, `bAutoSize`, `bWrapCaption` | `UGUIButton_Draw` |
| `GUICheckBoxButton` | `CheckedOverlay`, `bAllOverlay` | `UGUICheckBoxButton_Draw` |
| `GUIComponent` | `ContextMenu`, `DropState`, `FontScale`, `LastMenuState`, `MouseOffset`, `__OnDragOver__Delegate`, `__OnEndDrag__Delegate`, `__OnHover__Delegate`, `__OnRendered__Delegate`, `bBoundToParent`, `bDropSource`, `bDropTarget`, `bNeverScale`, `bRequiresStyle`, `bScaleToParent` | `UGUIButton_Draw`, `UGUICheckBoxButton_Draw`, `UGUIComponent_Draw`, `UGUIComponent_MouseHover`, `UGUIComponent_MouseMove`, `UGUIComponent_MousePressed`, `UGUIComponent_MouseReleased`, `UGUIComponent_PreDraw`, `UGUIComponent_SetAdjustedDims`, `UGUIController_DesignKeyEvent`, `UGUIController_LookUnderCursor`, `UGUIController_MousePressed`, `UGUIController_MouseReleased`, `UGUIController_NativeKeyEvent`, `UGUIEditBox_Draw`, `UGUIHorzList_Draw`, `UGUIImage_Draw`, `UGUILabel_Draw`, `UGUIMultiColumnListHeader_Draw`, `UGUIMultiColumnListHeader_PreDraw`, `UGUIMultiComponent_PreDraw`, `UGUIPanel_Draw`, `UGUIProgressBar_Draw`, `UGUIScrollText_Draw`, `UGUIScrollText_PreDraw`, `UGUIScrollText_execGetWordUnderCursor`, `UGUITabButton_Draw`, `UGUITabControl_Draw`, `UGUITabControl_PreDraw`, `UGUITitleBar_PreDraw`, `UGUIVertList_Draw`, `UGUIVertList_PreDraw` |
| `GUIContextMenu` | `ItemIndex`, `SelectionStyle` | `UGUIController_NativeKeyEvent` |
| `GUIController` | `ContextMenu`, `DesignerMenu`, `DropSource`, `DropTarget`, `MouseCursorBounds`, `MouseOver`, `bFixedMouseSize`, `bModulateStackedMenus` | `UGUIComponent_MouseReleased`, `UGUIController_CreatePropertyWindow`, `UGUIController_DesignKeyEvent`, `UGUIController_LookUnderCursor`, `UGUIController_MouseReleased`, `UGUIController_NativeKeyEvent`, `UGUIController_NativePostRender`, `UGUIController_NativePreRender`, `UGUIController_NativeTick`, `UGUIController_ShowProperties`, `UGUIPage_NativeKeyEvent` |
| `GUIFont` | `FallBackRes`, `NormalXRes`, `bScaled` | `UGUIFont_execGetFont` |
| `GUIImage` | `DropShadow`, `DropShadowX`, `DropShadowY`, `ImageColor`, `X1`, `X2`, `X3`, `Y1`, `Y2`, `Y3` | `UGUIImage_Draw` |
| `GUILabel` | `FocusedTextColor`, `HilightColor`, `HilightOffsetX`, `HilightOffsetY`, `ShadowColor`, `ShadowOffsetX`, `ShadowOffsetY` | `UGUILabel_Draw` |
| `GUIListBase` | `DropIndex`, `ItemCount`, `OutlineStyle`, `SelectedBKColor`, `SelectedImage`, `SelectedItems`, `SelectedStyle`, `__OnTrack__Delegate`, `bHotTrackSound` | `UGUIHorzList_Draw`, `UGUIMultiColumnList_execAddedItem`, `UGUIMultiColumnList_execRemovedItem`, `UGUIScrollText_Draw`, `UGUIScrollText_PreDraw`, `UGUIVertList_Draw` |
| `GUIMultiColumnList` | `ColumnHeadingHints`, `ColumnHeadings`, `NeedsSorting`, `SortDescending` | `UGUIMultiColumnListHeader_Draw`, `UGUIMultiColumnListHeader_MouseHover`, `UGUIMultiColumnListHeader_MousePressed`, `UGUIMultiColumnList_execSortList` |
| `GUIMultiColumnListHeader` | `BarStyle` | `UGUIMultiColumnListHeader_Draw` |
| `GUIMultiComponent` | `bAlwaysAutomate`, `bOldStyleMenus` | `UGUIMultiComponent_InitializeControls` |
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

## Which bodies do the same

`tools/stock-logic-match.py` runs both bodies over symbols instead of numbers (`tools/symbolic-body.py`) and compares what a caller can
see on each path: the conditions, the calls with their arguments, the stores, the result. It translates what a build may move. A field
goes by its property name, a method slot by the aligned class tables, and an address or a called function has one partner that it must
keep. Registers, exception frames, SSE against x87 and the order of independent stores drop out. Short callees run in place, because
one compiler inlines them and the other does not. A pair that comes out unequal is compared again with the callees opened that only one
of the two bodies calls.

**`not shown` is no evidence of a change.** The two compilers inline differently, and large bodies have too many paths. Bodies that came out
unequal still show real changes when read:

* **Arrays grow in smaller steps.** Both builds add three eighths when an array is full. 3236 then adds 32 elements more, the game 4.
  The inlined growth code stands at 818 places in the game, always with 4, and at 173 places in 3236, always with 32.
* **Every archive read is counted**, for a loading bar (next section).
* **`Controller.CanSee` takes any actor.** A pawn goes through the sight check as in 3236, anything else through a line-of-sight check.
* `UStructProperty_SerializeItem` stores a struct property by property from package version 118 on. 3236 asks for licensee version 28.
* `UObject_execLetBool` marks the object for the checkpoint when the variable is `persistent` (`CHECKPOINTS.md`).
* `UMatAction`, `UMatSubAction` and `AInterpolationPoint` do not call `ASceneManager_PreparePath` after an edit, as 3236 does.
* `UPlayer_Serialize` and `UMesh_Serialize` write nothing to a save-game archive, which 3236 does not have (`CHECKPOINTS.md`).
* `UVertexStreamUV_Serialize` cannot read the format of packages older than version 75 any more.
* `AActor_Spawned` is empty in 3236. Here it marks the object for the checkpoint.

**`same, other layout`** means equal once an array element has another size, or a C++ member or method slot that the scripts do not
declare stands elsewhere. Every such move has one partner in all bodies of its class; a body that contradicts the others counts as `not shown`.
So the proofs measure layouts that no script shows: an animation channel takes 160 bytes for 112, the movement data of a
sequence 100 for 88, and `UNetConnection` is about 4 KB larger. The table below has them all.

**It names functions.** A body that does the same calls the same functions, so a call to a function without a partner gives it one.
638 functions were linked this way and 501 of them have their name confirmed or given by it, among them `FOutputDevice_Log`, `UObject_FindFunction`,
`AController_LineOfSightTo` and `APawn_PickWallAdjust`. 131 have no plain name in 3236: operators, destructors and internal functions.

Limits: loops are compared for two rounds. A store through one pointer is taken not to change what another reads before the next call.
A local that is passed by address is compared by its first word.

Controls:

* With every known partner hidden, the links find 66 of them and get none wrong.
* 15 linked functions belong to the C library, which the map identified by signatures. All 15 agree.
* The next function of the class comes out the same 41 times in 1,941. Those seen are functions with one body, such as
  `execIntConst` and `execFloatConst`, and mirror images that call different helpers without a name.
* Of 145 pairs with different constants one comes out the same, `UIceTexture_Destroy`. There the constants were wrong: the reader ran on into
  the next function of the DLL.

<!-- generated:stock-logic-match -->
| before this | same | same, loops for two rounds | same, other layout | not shown |
|---|---:|---:|---:|---:|
| constants agree | 155 | 31 | 10 | 763 |
| constants differ | 2 | 0 | 0 | 196 |
| no constants, fields agree | 235 | 54 | 5 | 210 |
| no constants, fields differ | 1 | 1 | 1 | 95 |
| neither | 1365 | 79 | 39 | 391 |
| **all** | 1758 | 165 | 55 | 1655 |

| not shown because | pairs |
|---|---:|
| unequal | 888 |
| too many paths | 412 |
| stack not followed | 247 |
| instruction not modelled | 70 |
| switch | 38 |

| control | right | wrong | not shown |
|---|---:|---:|---:|
| links with the known partners hidden | 107 | 0 |  |
| the next function of the class, over three steps |  | 10 |  |
| the next function of the class, three steps or fewer |  | 50 | 2901 |
| of these two, only with another layout |  | 4 |  |
| pairs whose constants differ |  | 1 | 191 |
| linked C library functions, against their signature | 16 | 0 |  |

| functions linked by a call from a proven body | 638 |
|---|---:|
| named | 494 |
| no stock name | 131 |
| keeps its label | 7 |
| refused: name taken | 6 |

| what | class | the game | 3236 | bodies |
|---|---|---:|---:|---:|
| element size |  | 80 | 68 | 1 |
| element size |  | 100 | 88 | 1 |
| element size |  | 160 | 112 | 14 |
| element size |  | 176 | 164 | 1 |
| member | `DemoRecConnection` | 108 | 112 | 1 |
| member | `Level` | 268 | 260 | 1 |
| member | `Linker` | 136 | 132 | 1 |
| member | `Linker` | 140 | 136 | 1 |
| member | `Linker` | 144 | 140 | 1 |
| member | `Linker` | 168 | 164 | 1 |
| member | `Linker` | 169 | 165 | 1 |
| member | `Linker` | 170 | 166 | 1 |
| member | `LinkerLoad` | 136 | 132 | 1 |
| member | `LinkerLoad` | 1104 | 1100 | 1 |
| member | `LinkerLoad` | 1116 | 1112 | 3 |
| member | `LinkerSave` | 256 | 248 | 1 |
| member | `NetConnection` | 108 | 112 | 3 |
| member | `NetConnection` | 112 | 116 | 1 |
| member | `NetConnection` | 192 | 188 | 1 |
| member | `NetConnection` | 196 | 192 | 1 |
| member | `NetConnection` | 200 | 196 | 1 |
| member | `NetConnection` | 216 | 212 | 5 |
| member | `NetConnection` | 20216 | 16092 | 1 |
| member | `NetConnection` | 20220 | 16096 | 1 |
| member | `NetConnection` | 20224 | 16100 | 1 |
| member | `NetConnection` | 20228 | 16104 | 1 |
| member | `NetConnection` | 20232 | 16108 | 1 |
| member | `NetConnection` | 20252 | 16128 | 1 |
| member | `NetConnection` | 20272 | 16148 | 1 |
| member | `NetConnection` | 20276 | 16152 | 1 |
| member | `SkeletalMeshInstance` | 460 | 444 | 1 |
| member | `StaticMesh` | 276 | 248 | 1 |
| member | `StaticMesh` | 280 | 252 | 1 |
| member | `StaticMesh` | 288 | 260 | 2 |
| member | `StaticMesh` | 292 | 264 | 1 |
| member | `StaticMesh` | 296 | 268 | 1 |
| member | `TcpipConnection` | 20370 | 16246 | 1 |
| member | `TcpipConnection` | 20372 | 16248 | 1 |
| member | `Viewport` | 108 | 112 | 1 |
| member | `Viewport` | 112 | 116 | 1 |
| member | `Viewport` | 116 | 120 | 1 |
| slot | `actor` | 118 | 109 | 2 |
| slot | `actor` | 119 | 110 | 2 |
| slot | `controller` | 118 | 109 | 2 |
| slot | `guicontroller` | 38 | 35 | 1 |
| slot | `guimulticomponent` | 62 | 55 | 1 |
<!-- /generated:stock-logic-match -->

## The boot loading bar

The game draws a loading bar from inside the code that reads packages. 3236 has nothing like it.

The nine functions that read a number from an archive add its size to a counter (`0x5fbe00`). 198 functions call them, and three more bodies have
the counter in place. After adding, they call `0x122e0` unless the low 16 bits of the counter are zero. That test looks inverted:
it was probably meant to call once every 64 KB, and it calls almost every time.

`0x122e0` counts its own calls and does nothing 4,095 times out of 4,096. The other time it

1. creates a Direct3D device of 640 x 480, locks the back buffer and moves the bar's length on by one, starting over at 300,
2. fills that many pixels in two rows, from column 93 and row 155, in dark blue,
3. swaps, asks the console to keep the picture and releases the device.

It stops for good when the byte at `0x5d65e4` is set. `LoadMap` sets it when the map `Entry` has loaded, and so does the engine's exit. So the bar
belongs to the boot, before the engine has a renderer. Column and row come from the write address with a line of 2,560 bytes.

The logic comparison leaves the counter out, because it would hide everything behind the first read of each `Serialize`.

## What is left

* 391 pairs have no constants, no fields and no proof. 289 came out unequal. Many are string functions, where one compiler has the
  string's own helpers in place.
* Functions without a stock name are not in the table. Perception's own functions are among them.
* Most of the renderer's own functions: `D3DDrv.dll` labels few of the functions below the interface, such as the pixel-shader and
  texture-cache code.
