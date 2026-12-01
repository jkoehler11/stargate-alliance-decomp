# Animation: the 16-channel path in the image, and the layer the port replaces

The Redial report lists five animation behaviours the port had to add or repair: an upper-body
weapon-pose layer, jump/land, walk/run/sprint selection, crouch, and the seated pose after leaving a
vehicle. No system page covered the animation path. This page reads the 2005 text and the native
table and records **what the image actually implements**; it does not implement the port layer.

The short answer: the image already has a channel-based animation model. Four of the five reported
behaviours are present in its script; the seat-exit reset is the one script-visible gap. The port
layer is an adaptation to UT2004's `Pawn`, not a missing subsystem in the 2005 build.

## The native call surface

`Actor` is the animation entry point. These are the declarations and the native table:

| declaration | native token | params | role |
|---|---|---|---|
| `Actor.PlayAnim(name Sequence, optional float Rate, optional float TweenTime, optional int Channel)` | 259 | 5 | play one sequence on one channel |
| `Actor.LoopAnim(...)` | 260 | 5 | the looping form |
| `Actor.TweenAnim(name Sequence, float Time, optional int Channel)` | 294 | 4 | tween a sequence in |
| `Actor.AnimBlendToAlpha(int Channel, float TargetAlpha, float Time)` | 0 | 3 | blend a channel's weight |
| `Actor.PlayLIPSincAnim(...)` | 0 | 4 | facial channel |
| `Actor.SetAnimFrame(float Time, optional int Channel, optional int UnitFlag)` | 0 | 3 | seek a channel |

Source: `Engine/Actor.uc:1025-1057`; rows 254, 257, 262, 555, 556 and 570 of
`inventory/natives.csv`. A token of `0` does not mean "not native": the row still carries the
`0x400:Native` flag. `PlayAnim`, `LoopAnim` and `TweenAnim` are the three with GNatives tokens;
`AnimBlendToAlpha`, `PlayLIPSincAnim` and `SetAnimFrame` are native functions without one. This is
consistent with `docs/systems/UCPP_NATIVES.md`: the vtable is not the native-function table.

`Actor.AnimEnd(int Channel)` is the event that tells the script a channel finished
(`Engine/Actor.uc:1057`); `LIPSincAnimEnd()` is the facial counterpart. The image's animation model
is therefore **native sequence playback plus a script-level channel policy**, not a single
"play anim" call.

## The channel map

`StargatePawn` owns the policy. The constants and the first channel comments are at
`StargateGame/StargatePawn.uc:29-45`:

| channel | constant | role |
|---|---|---|
| 0 | `RESTINGPOSECHANNEL` | the full-body resting pose |
| 1 | `FALLINGCHANNEL` | the falling loop |
| 10 | `TORSOIDLECHANNEL` (declared in `Engine/Pawn.uc:38`) | the upper body at rest |
| 11-13 | (comments only) | "primary upper body movement" and its two secondaries |
| 14 | `AIMCHANNEL` / `TAKEHITCHANNEL` / `COWERCHANNEL` | the shared aim/take-hit/cower channel |
| 15 | `FIRINGCHANNEL` | firing and combat blending, with `FIRINGBLENDBONE = 'bip01 Spine'` |

The counts in `StargateGame/StargatePawn.uc` are **82 `PlayAnim` calls, 6 `LoopAnim`, 4 `TweenAnim`
and 23 `AnimBlend*`**. Of the 82 `PlayAnim` calls, **41 pass an explicit channel**: 21 torso, 11
firing, 9 resting. The other 41 are 37 full-body/default calls and 4 three-argument calls whose last
argument is `TWEEN_TIME`, not a channel. `StargateWeapon.uc` adds 3 `PlayAnim`, 3 `LoopAnim`, 3
`TweenAnim`; `Engine/Pawn.uc` has 6 `PlayAnim` and 4 `LoopAnim`.

That split is the upper-body layer: the resting/full-body animation is on channel 0, the torso runs
on 10, and aiming, taking a hit and firing share 14/15. It is not a single full-body playback.

## Upper-body weapon pose

`StargatePawn.PlayFiringChannelAnim` is the clearest call site
(`StargateGame/StargatePawn.uc:2720-2730`): it calls
`AnimBlendParams(FIRINGCHANNEL, 1.0, 0, 0, FIRINGBLENDBONE, true)` and then either `LoopAnim` or
`PlayAnim` on `FIRINGCHANNEL`. `AnimEnd` treats `FIRINGCHANNEL` as the upper-body branch and blends
it back to zero when the fire/reload ends (`:2180-2197`); `TAKEHITCHANNEL` is also blended back
there (`:2198-2199`).

The weapon side is `StargateWeapon.PlayWeaponAnim`, `LoopWeaponAnim` and `TweenWeaponAnim`
(`StargateGame/StargateWeapon.uc:361-397`); they forward the same `Channel` to the pawn and, in the
PS2 path, to the first-person hands. The weapon declares the matching sequences: `IdleAnim`,
`HolsterAnim`, `LoadAnim`, `ReloadAnim`, `ShootAnim`, `ClubAnim`, the zoom set, and the per-stance
movement arrays (`:33-94`).

**What the image implements:** a torso/firing channel with a named blend bone, a channel-aware
`AnimEnd`, and weapon sequences for each stance. **What the port reports:** a missing upper-body
layer. The port's UT2004 `Pawn` does not have this channel contract; the port has to recreate it.
The image's layer is present in script.

## Jump and land

`Engine/Pawn.uc` has the state hooks (`PlayJump`, `PlayFalling`, `PlayMoving`, `PlayWaiting`,
`PlayLanded` at `:3399-3410`) and `PlayLanded` is deliberately empty because the physics-driven
animation update handles it. `StargatePawn` overrides the landing with sound and surface step, then
plays the landing policy in `PlayLandingAnimation` (`:2708-2718`):

- while `PHYS_Falling`, `CheckLanding` tweens `RegularMovementAnims[6]` for 0.1 s (`:2057-2065`);
- on landing, if the impact is above 0.06 or `FALLINGCHANNEL` is still animating, it calls
  `PlayWaiting()`; otherwise it plays `LandingAnim` with a 0.1 s tween;
- `PlayJump` chooses a dodge animation or `JumpAnims[0/1]`; `FALLINGCHANNEL` is channel 1 and
  `AnimEnd` replays `PlayFalling()` while the pawn is still falling (`:2202-2210`).

**What the image implements:** a dedicated falling channel, jump/dodge sequences, a landing tween
and a landing event. **What the port reports:** the jump take-off, air and landing animations are
not selected. That is a port-level animation-update gap, not a missing declaration here.

## Walk, run and sprint

`Engine/Pawn.uc` carries `bIsWalking` and `bIsSprinting` (`:59-62`) and `SetWalking`/`SetSprinting`
(`:863-890`), both of which call `ChangeAnimation()`. `StargatePawn.PlayMoving` (`:2933-2995`)
selects the family:

- `PHYS_Walking` -> `AnimateCrouchWalking`, `AnimateBurningWalking`, `AnimateFleeing`, or
  `AnimatePhysicsMovement`;
- `PHYS_Swimming`/water falling -> `AnimateSwimming`;
- `PHYS_Ladder` -> `AnimateClimbing`; `PHYS_Flying` -> `AnimateFlying`;
- otherwise crouch -> `AnimateCrouchWalking`; walking -> `AnimateWalking`/`AnimateAggroWalking`;
  running -> `AnimateRunning`/`AnimateAggroRunning`.

`AnimatePhysicsMovement` adds `AnimateSprinting` when `bShouldSprint` is set, and the pawn owns
`RegularMovementAnims[7]`, `CrouchMovementAnims[7]`, `AggroWalkMovementAnims[7]` and
`SprintMovementAnims[9]` (`:247-274`); `StargateWeapon` carries the matching `[2]` sets for each
stance. `SetSprinting` also lowers and raises the weapon (`:2079-2098`).

**What the image implements:** three locomotion flags, four seven/nine-entry movement families and
a selection function. **What the port reports:** the walk animation is never selected. The image's
selection is present; the port's update is what drops the walk branch.

## Crouch

`Engine/Pawn.uc` declares `bWantsToCrouch`, `bMustCrouch`, `bCanCrouch`, the const `bIsCrouched`,
`CrouchHeight`/`CrouchRadius`, `CrouchedPct` and `ForceCrouch` (`:64-70, 193-218, 531`).
`StargatePawn.StartCrouch` and `EndCrouch` (`:2209-2275`) play the stand/crouch transition on the
resting channel and the torso/weapon transition on `TORSOIDLECHANNEL`, gated by
`bPhysicsAnimUpdate` and `Controller.bControlAnimations`. `CrouchMovementAnims[7]` is the movement
family; `PlayWaiting` has a `bWasCrouched != bIsCrouched` guard so an idle does not cut a transition.

**What the image implements:** crouch flags, a transition pair and a torso transition. **What the
port reports:** crouch can stick. The image's transition path exists; the port's state reset is the
missing piece.

## Seat exit

`StargatePawn.AnimateRiding` (`:3653-3675`) is the image's seated-pose path. It overwrites
`MovementAnims[0..5]`, `TurnLeftAnim`, `TurnRightAnim`, `TorsoMovementAnim`, `TorsoIdleRestAnim` and
`IdleRestAnim` with `V.DriveAnim`. `StartDriving`/`StopDriving` are at `:5252` and `:5283`;
`StopDriving` calls `Super.StopDriving(V)` and otherwise only clears the HUD crosshair. It does
**not** restore the movement or torso arrays. The vehicle side is
`StargateVehicle.KDriverLeave` (`:649-668`, which calls `Super.KDriverLeave`) and the scripted
`ACTION_VehicleExit` (`StargateGame/ACTION_VehicleExit.uc:1-15`), which calls `KDriverLeave`.

So the script path leaves the `DriveAnim` values in the pawn's animation arrays after an exit; the
next `PlayWaiting`/`PlayMoving` may replace some of them, but no explicit reset is in `StopDriving`.
**What the image implements:** a seated animation assignment and a vehicle exit. **What the port
reports:** the seated pose remains after the exit. This is the one of the five that is visibly a gap
in the image's script path; whether native `Super.StopDriving` restores the arrays is not measured.

## What the image implements, and what the port replaces

| reported behaviour | image implementation | image verdict | port layer |
|---|---|---|---|
| upper-body weapon pose | channels 10/14/15, `FIRINGBLENDBONE`, `PlayFiringChannelAnim`, weapon channel calls | present | recreated on UT2004's `Pawn` |
| jump/land | `FALLINGCHANNEL`, `PlayJump`, `CheckLanding`, `PlayLandingAnimation`, `LandingAnim` | present | port animation update |
| walk/run/sprint | `bIsWalking`/`bIsSprinting`, `SetWalking`/`SetSprinting`, `PlayMoving`, four movement families | present | port selection fix |
| crouch | `bIsCrouched`/`bWantsToCrouch`, `StartCrouch`/`EndCrouch`, crouch family | present | port state reset |
| seat-exit reset | `AnimateRiding` overwrites the arrays; `StopDriving` does not restore them | **gap in the script path** | port reset |

The animation "fork layer" in the Redial report is therefore not a missing 2005 subsystem. Four of
the five behaviours are implemented in the image's script; the port has to reproduce the channel
model because UT2004's `Pawn` does not provide it. The seat-exit reset is the one script-visible gap,
and it is visible without executing the image: the writer is `AnimateRiding`, and the exit path only
changes the HUD.

## The natives' bodies, read from the image (2026-12-01)

The sections above read the declarations, the native tokens and the call sites. This reads the bodies.
`tools/animation-natives.py` (`make anim-natives`, artifact `inventory/animation_natives.csv`, `--check` in
`make ci`) takes each declaration's binder from `inventory/native_bodies.csv`, the body's extent from
`symbols/xbox_functions.csv`, and reports the calls and `GNatives` parses the bytes carry:

| declaration | token | body | size | parses | reaches |
|---|---:|---|---:|---:|---|
| `Actor.PlayAnim` | 259 | `0x0020cc10` | 230 | 4 | `vtable+0x1b0` |
| `Actor.LoopAnim` | 260 | `0x0020cd00` | 230 | 4 | `vtable+0x1b0` |
| `Actor.TweenAnim` | 294 | `0x0020cdf0` | 187 | 3 | `vtable+0x1b0` |
| `Actor.SetAnimFrame` | 0 | `0x0020d040` | 202 | 3 | mesh instance `+0xa0`, then `+0x148` |
| `Actor.AnimBlendToAlpha` | 0 | `0x0020dcd0` | 279 | 3 | `USkeletalMesh` gate, then `0x00225580` |
| `Actor.PlayLIPSincAnim` | 0 | `0x00211210` | 410 | 4 | `0x00228730 LIPSincPlayAnim` |
| the one playback method | -- | `0x002111b0` | 90 | 0 | mesh instance `+0xbc` |

**There is one playback method and three executors that reach it.** Slot `+0x1b0` is class-table slot 108, and
`inventory/xbe_class_table_slots.csv` has **one target for it over all 165 tables that hold the slot**:
`0x002111b0`, 90 bytes. Its body is the stock `AActor::PlayAnim` shape and nothing besides: `Mesh` at `+0xc0`,
the `bHidden` bit at `+0x78`, a log through `0x00519d34` when there is no mesh, `MeshGetInstance` through
`+0xa0`, `MeshInstance` at `+0xe4`, and a tail call into the mesh instance's own `+0xbc` with the executor's
five arguments. **It validates nothing** — no channel range, no mesh-versus-channel rule — so every channel
rule this page describes is the script's, and the port's `Pawn` has no counter-contract to satisfy here.

**The three executors differ only in the arguments they build.** `PlayAnim` and `LoopAnim` are the same 230
bytes of argument parse; the one byte that separates them is the push before the shared call, `0x0` in
`PlayAnim` and `0x1` in `LoopAnim` — the loop flag. `TweenAnim` parses three parameters and pushes a zero rate,
so in the image it *is* `PlayAnim` with `Rate = 0` and a tween time. That is the whole of the three-way
difference: there is no separate tween or loop path below slot 108.

**The three token-0 natives do not go through that method.** Each one reaches the mesh instance itself:
`SetAnimFrame` calls its `+0x148` with the frame's three parsed arguments; `AnimBlendToAlpha` first resolves
`USkeletalMesh::StaticClass()` (`0x0022d930`) and tests the mesh against it, then calls `0x00225580`; and
`PlayLIPSincAnim` resolves the same class, logs through `0x000574d0` when the mesh is missing, and calls
`LIPSincPlayAnim` (`0x00228730`). The facial channel is therefore the one animation path with a fork-owned
body of its own — the playback path, both executors and the method between them, is stock.

**The completion events are named in the image and never loaded as literals.** The image's own wide-name table
carries `AnimEnd` at `0x004dbcc4` and `LIPSincAnimEnd` at `0x004db840`, but no instruction loads either address:
all five dword occurrences of the two values fall inside other instructions (none follows a `68` or `B8+r`). The
dispatch therefore goes through a name the startup body cached, not through the literal -- and the section below
reads where that name is cached, who reads it, and which channel the dispatch carries.

**`StopDriving` has no native body to restore anything.** The question the port's report raised was whether the
native `Super.StopDriving` puts back the arrays `AnimateRiding` overwrites; there is no such native. None of the
797 rows of `inventory/natives.csv` and none of the 790 of `inventory/native_bodies.csv` names `StopDriving` in
any spelling, so the call the script makes is a script function and the arrays are whatever the script leaves
them — which is the seat-exit reset this page's opening already counts as a script-visible gap.

## The completion pair: two class-table slots and one `ProcessEvent` (2026-12-01)

The bullet this page left open was *which channel a completion is dispatched for*. It is a slot, not a scan:
`AnimEnd` is class-table slot 58 (`+0xe8`) and `LIPSincAnimEnd` is slot 59 (`+0xec`), and each dispatches with
the channel its caller already holds.

**The names are globals, not operands.** The startup body `0x001226a0` builds both `FName`s once and stores
them: `AnimEnd` in `0x007ab274` (literal `0x004dbcc4`, pushed at `0x0012281c`), `LIPSincAnimEnd` in
`0x007ab4e8` (literal `0x004db840`, pushed at `0x00123178`). That is why every dword occurrence of the two
literals sits inside another instruction: the dispatchers read the global, never the literal.
`tools/animation-events.py` (`make anim-events`, `inventory/animation_event_sites.csv`, `--check` in
`make ci`) censuses both halves from the image -- every instruction that touches either global, and every
class-table entry that stores a body doing so.

| event | slot | offset | `Actor` table stores | tables on it | `Pawn` family stores | tables |
|---|---:|---:|---|---:|---|---:|
| `AnimEnd(int Channel)` | 58 | `+0xe8` | `0x000c4b50` (69 B) | 152 | `0x001951e0` (214 B) | 13 |
| `LIPSincAnimEnd()` | 59 | `+0xec` | `0x000c4ba0` (32 B) | 152 | `0x001952c0` (69 B) | 13 |

The thirteen are `Pawn`, `Vehicle`, `KVehicle`, `SVehicle`, `Scout`, the four `Stargate*` vehicles, `Teltak`,
`AlkeshBomber`, `DeathGlider` and `GoauldDrone`. The reader census is four `AnimEnd` sites (the startup store,
the two 69-byte thunks, `0x001951e0`) and three `LIPSincAnimEnd` ones (the 32-byte thunk and the two reads
inside `0x001952c0`).

**The thunk is the whole dispatch.** `0x000c4b50` reads the global, resolves it with `FindFunctionChecked`
(`0x00062ff0`, whose failure text is `Failed to find function %s in %s`) and calls `ProcessEvent` through the
receiver's own vtable `+0x10`, with the channel copied unchanged into the event's one-int parm block. There is
no range test and no per-channel filter in it: the channel is the caller's. `0x000c4ba0` is the same three
steps in 32 bytes with no parm at all -- the facial completion is channel-less. An identical 69-byte copy of
the `AnimEnd` thunk sits at `0x000c3c80`, in no class table, and is what `Pawn`'s override calls.

**The firing site passes that channel per record.** `SkeletalMeshInstance`'s slot 46 (`+0xb8`) body
`0x0022dab0` (1,478 B) walks the channel array -- count at `+0x10c`, records at `+0x108`, stride `0xa0` -- and
for a record whose sequence time is exhausted calls the owning actor's `+0xe8` with **that record's index**
(`(*(this+0xa0))->[+0xe8](channel)`). So `AnimEnd` fires once per completing channel, on 1, 10, 14 and 15 as
much as on 0. The vertex-mesh instance's same slot (`VertMeshInstance` `+0xb8`, `0x0028a970`, 991 B) carries
one channel and fires `AnimEnd(0)` from three sites, all with a constant zero.

**`Pawn`'s two overrides.** `0x001951e0` first clears `+0x5dc` when the mesh instance's channel query
(`[+0x10c]`) no longer matches the handle it cached, then dispatches through the direct thunk copy on the
object at `+0x390`, or inlined on itself when that object is null. `0x001952c0` sends the facial completion to
`+0xe4` -- the mesh-instance pointer `PlayAnim`'s method also reads -- and falls back to itself only when the
pointer is null: the facial event is the one whose receiver changes, and it changes to the object that owns
the face.

**Both events share the checkpoint gate.** The thunks call `ProcessEvent` through receiver vtable `+0x10`, and
`Actor`'s `+0x10` override is the gate `docs/systems/CHECKPOINTS.md` measured (`Level` at `+0xa0`, that level's
`+0x548` bit 3, the `CollectGarbage` latch). An actor whose level has the bit clear, or that is hit while the
collector purges, never sees its completion at all -- the same silent drop that page records for
`PostLoadSavedGame`, reached here from the animation side.

## What is not measured

- The object `Pawn`'s `AnimEnd` override forwards to at `+0x390`. The field is the `Pawn`'s and the body reads
  it as an event receiver; no property census in the repository names that offset.
- Which of the twelve fixed-displacement `[reg+0xe8]` call sites are actor completions. The offset is shared by
  every class's slot 58, and only `0x0022dab0` was read to a channel argument.
- The port's actual replacement code. The Redial report is their description, not this page's measurement.

## Reproduce

The dispatch pair is `python3 tools/animation-events.py --xbe .../default.xbe -o inventory` (`make anim-events`);
its `--check` runs in `make ci` without the dump. The counts below come from the extracted 2005 text under
`work/scripts-all` (not committed). From that tree:

```sh
grep -c 'PlayAnim(' StargateGame/StargatePawn.uc          # 82
grep -c 'LoopAnim(' StargateGame/StargatePawn.uc          # 6
grep -c 'TweenAnim(' StargateGame/StargatePawn.uc         # 4
grep -c 'AnimBlend' StargateGame/StargatePawn.uc          # 23
grep -n 'var name \(Regular\|Crouch\|AggroWalk\|Sprint\)MovementAnims' StargateGame/StargatePawn.uc
```

The 41 explicit channels are 21 `TORSOIDLECHANNEL`, 11 `FIRINGCHANNEL` and 9
`RESTINGPOSECHANNEL`; the remaining 41 calls are 37 without a channel and 4 whose last argument is
`TWEEN_TIME`. The native rows are `inventory/natives.csv` 254, 257, 262, 555, 556 and 570. The
class/function line references are to the extracted text, not to a file in this repository.
