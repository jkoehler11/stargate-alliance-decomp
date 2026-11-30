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

## What is not measured

- The native body of `PlayAnim` (token 259), `TweenAnim` (294) and `AnimBlendToAlpha` (0); this page
  reads the declarations and call sites, not the native implementation.
- Whether `AnimEnd` fires for every channel in the image; the script assumes it does, and the channel
  branches are written that way.
- Whether native `Super.StopDriving` restores any of the arrays that `AnimateRiding` overwrites.
- The port's actual replacement code. The Redial report is their description, not this page's
  measurement.

## Reproduce

The counts above come from the extracted 2005 text under `work/scripts-all` (not committed). From
that tree:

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
