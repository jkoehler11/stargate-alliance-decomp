# Nightly regression

PLAN 7.5 asks for a nightly that rebuilds and boots, failing on any new assert dialog or missing class.
`tools/nightly.sh` does not rebuild anything: a rebuild and its boot are run by hand (`docs/PLAYING.md`, `make rebuild-boot`). It runs
the part nobody remembers to do, on a timer: the checks CI is forbidden to make.

    tools/nightly.sh                                        # the dump-free gate only
    SG1_DUMP=~/sg1/dump tools/nightly.sh                    # + manifest and the dump-side generators
    SG1_DUMP=~/sg1/dump tools/nightly.sh --xemu \
        --iso=$WORK/sg1.iso --bios=$SG1_DUMP/bios --hdd=$WORK/hdd.qcow2    # + the boot test

Each run writes `build/nightly/<UTC timestamp>/` with one log per stage plus `summary.txt`, keeps the last
30 runs, and exits non-zero if any stage failed. `build/` is git-ignored, so a run never dirties the tree.

## Why this exists when there is CI

`AGENTS.md` forbids CI from downloading the game, so `make ci` checks only the committed artifacts: the
symbol map regenerates, the docs' counts match, addresses land inside the image's sections, the status table
is current. Everything that needs the dump — manifest verification, the inventory generators, the Ghidra
run — is a local step, and the emulator boot cannot run in CI at all.

That leaves a real gap: a commit can be green in CI and break the local pipeline, and nobody notices until
someone runs the heavy stages by hand weeks later. The nightly closes it on whatever machine owns the dump.

## What it runs

| stage | command | needs |
|---|---|---|
| `dump-free-gate` | `make ci` | nothing |
| `verify-dump` | `make verify-dump` | `SG1_DUMP` |
| `class-tables` | `make class-tables` | `SG1_DUMP` |
| `libraries` | `make libraries` | `SG1_DUMP` |
| `xemu-boot` | `tools/xemu/smoke.py` | `--iso`, `--bios`, `--hdd`, a display |
| `missions` | `tools/xemu/missions.sh OUTDIR INDEX...` | the same, plus `--missions`; indices rotate by day of year (`SG1_MISSION_COUNT`, default 2), `SG1_MISSION_INDICES` overrides |

Stages that cannot run say `SKIP` and are not failures — an unset `SG1_DUMP` on a laptop is not a regression.

It reports `git status --porcelain` at the end rather than repairing anything: if a dump-side generator
rewrites a tracked CSV, that is drift a human has to see and commit, and the nightly's job is to surface it.

## Scheduling it

Any timer will do; the point is that it is not a person remembering.

```sh
# crontab -e  (04:15 local, weekdays)
15 4 * * 1-5 cd $HOME/Projects/stargate-alliance-decomp && SG1_DUMP=$HOME/sg1/dump tools/nightly.sh >> $HOME/sg1/nightly.log 2>&1

# or a systemd timer, if the machine already has one for the Ghidra box
```

The xemu stage needs a graphical session (`DISPLAY`/`XAUTHORITY`), so it belongs to the desktop timer rather
than a headless one — the same constraint `docs/XEMU.md` records for the boot test itself.

## What it does not do yet

* **No rebuild.** 3.6 does not exist, so the "rebuild then boot then fail on a new assert" loop is still
  the goal rather than the behaviour. When it lands, it slots in as a stage between `verify-dump` and
  `xemu-boot` without changing anything else here.
* **No assert-dialog detection, and there is no assert dialog to detect.** `appAssertFailed` logs and returns
  (`docs/NATIVE_NOTES.md`, U6), so a failed load does not put a dialog up -- it puts the guest back on the BIOS screen.
  That *is* detectable and is now checked: `tools/xemu/guest-halt.py` scores a frame (99.7% black, `p99` 13, against
  15-20% black and `p99` 192+ for a running game) and `missions.sh` fails an index whose mission frame is the BIOS
  screen (`docs/XEMU.md`, 2026-11-04).
* **No notification.** It writes a summary and exits; wiring it to mail or chat is one line the operator
  should own, not something this repository should assume.

## Failure triage

`summary.txt` names the failed stage and its log. In practice the three things that go wrong are: the dump
moved or was re-extracted (`verify-dump` fails on a hash), a generator's output changed because the code
changed (`git status` shows which CSV), or the emulator's environment lost its display (`xemu-boot` reports
`FAIL: xemu never opened its QMP socket` with the tail of `xemu.log`).

## A real run, and the five things it found

`tools/nightly.sh` had never been run on a machine that has the game, and the first run — `SG1_DUMP=~/sg1/dump`
against the full dump — failed five ways. All five were the harness or the tree, not the project:

| failure | cause | fix |
|---|---|---|
| `tools/nightly.sh: Permission denied` | every script under `tools/` was committed mode `100644` | they are `100755` now; the documented `tools/nightly.sh` invocation works |
| `verify-dump` failed after 224 s | the unlisted-file check counted `bios/*.bin` and `bios/xbox_hdd.qcow2` — emulator files kept beside the dump — as part of the dump | `MANIFEST_ROOTS` scopes the check to the dump's own directory; they print `IGNORED` and the stage runs in 19 s |
| `savegame-paths` differed at line 2 | the committed artifact predated the tool's current row order | regenerated (16 rows, same content) |
| `content-census` crashed on `maps.csv` | the stage passed an empty scratch directory; the census reads `maps.csv`, `map_actors.csv` and `classes.csv` *from its output directory* | the stage seeds them from the committed inventory and compares the product — a freshness check, as intended |
| `token-map` killed the run with `ORACLE_DIR: unbound variable` | `set -u` plus an optional variable | defaults declared at the top |
| `rebuild` exited 127 | `stage rebuild SG1_DUMP=… tools/build.sh` ran `SG1_DUMP=…` as a command | `env` introduces the environment |

With those in, the same run is **19 of 19 stages PASS** (`RESULT PASS`), including `rebuild`, which walks the pipeline
in `--dry-run` and reports what each stage would do.

The lesson worth keeping: a harness nobody runs is a harness that does not work. Every one of the five was in the
harness's own plumbing, and each had been documented as working in `PLAN` 7.5 since it was written.

## The boot test in a nightly run

`--xemu` adds the emulator boot, and it works — **20 of 20 stages PASS**, `xemu-boot` in 140 s — but only with two
prerequisites that cost a run each to find:

* **A display.** xemu needs X11 or Wayland; over plain ssh it dies with `Failed to initialize SDL video subsystem:
  wayland,x11 not available` and the smoke test reports that it never opened its QMP socket. Run it from the
  logged-in session:

      DISPLAY=:0 XAUTHORITY=/run/user/1000/xauth_XXXX SG1_DUMP=~/sg1/dump \
          tools/nightly.sh --xemu --iso=$WORK/sg1.iso --bios=$SG1_DUMP/bios --hdd=$WORK/hdd.qcow2

* **A free HDD image.** A second xemu holding the qcow2 makes the boot stage fail with
  `Failed to get "write" lock ... Is another process using the image?` — the guest never starts, so the run reports a
  boot failure that is really a lock conflict. `pkill -f "[x]emu"` (the bracket keeps the pattern from matching the
  pkill's own command line) before a run.

What the boot stage proves is unchanged and now measured in a full run: the guest executes game code — six EIP samples,
100% in user space, six distinct addresses — which is the evidence channel described in `docs/XEMU.md`.

## A full run with the mission stage, measured (2026-11-04)

`tools/nightly.sh --xemu --missions --mission-indices="10 11"`, from the logged-in session, `SG1_DUMP` at the dump
root:

    RESULT PASS
    23 of 23 stages PASS
    rebuild      38 s
    xemu-boot   141 s
    missions   1129 s      index 10 PASS after 2 attempts, index 11 PASS after 1
    tracked files modified by this run: 0

The last line is the property that makes the nightly usable as a gate: the run writes only into `build/nightly/<stamp>/`
and the git-ignored work tree, so a pass means the repository is unchanged as well as correct.

**The mission stage is the expensive one** — 1,129 s for two indices, because each boot waits 135 s for the title and
60 s to settle, and a swallowed press costs a whole second attempt. It therefore stays a deliberate subset, but the
subset now **rotates**: with no `SG1_MISSION_INDICES` the stage asks `tools/xemu/map-index.py --rotate 2` for the day's
pair, which walks the campaign range **10-70** with stride 2 from a day-of-year start. Two indices a night covers all 61
campaign entries in 31 nights, and because 2 is coprime with 61 the wrap skips nothing (checked: 31 nights, 61 unique
indices, 10 through 70). The range stops at 70 because 71 and 72 are `MainMenu` and `SGCTF-AbydosVsSGC` -- list entries,
not missions -- and `map-index.py --verify` refuses a table where those two look like campaign maps. `SG1_MISSION_COUNT`
changes the per-night count and `SG1_MISSION_INDICES` still pins an exact list; `tools/xemu/missions.sh --all` remains
the full 61-index sweep to run by hand (about four hours at the measured ~4 min per index).
Pixel-level assertion now exists in that stage: `tools/xemu/guest-halt.py` fails an index whose mission frame is the
BIOS screen, which is what a failed load looks like in this build (`docs/XEMU.md`, 2026-11-04).

**A load that comes back to the main menu used to pass.** Both existing assertions describe *a load*: a menu repaints
and is not the BIOS screen, and `MainMenu.unr` is one of the page's entries, so an index that lands on it reported PASS
(measured: index 71). The stage now also asks `tools/xemu/frame-diff.py` whether the post-load frame really changed from
the boot frame -- which is the main menu -- and fails the index as `main menu` if it did not. Measured at 1280x960 with
`--fuzz 10%`, differing pixels as a share of the frame: 1.07% for the menu that came back, against 4.94%, 7.70% and
13.04% for a cutscene, a CTF map and a first-person mission. The default threshold is 2.5%, between the two.

## Mission-level acceptance matrix (PLAN 7.4x)

The nightly mission stage proves that a map loads and changes the frame; it does not drive a mission. The Redial
fix list names mission-level script failures with a class/state, so each can be phrased as an acceptance row now,
even where the instrument is still manual. The anchor is the class (and state/function where the behavior lives),
not a claim that the fix is script-only; `engine` marks a native/engine behavior.

| id | map | anchor (class / state) | acceptance | instrument |
|---|---|---|---|---|
| M-01 | M02A, M13A | `Engine.MatActionWaitForEvent` / `ActionPause` | After the intro, control returns and Major Gray walks off; the M13A execution scene does not stall at its last wait. | manual |
| M-02 | M02A | `StargateVehicles.Hummvee` / `Engine.Mover` | The Hummvee stops at a closed stone/camp door; it does not drive through. | manual |
| M-03 | M02A, M13A | `Engine.MissionObjective` / `StargateGame.StargateHUD` / `StargateMenus.ObjectivesPanel` / `StargateMenus.InGameInfoPanel` | A marker stays on a moving target while driving; objectives with empty text are not shown; Mission Info opens on BRIEFING when there is no objective. | script unit |
| M-04 | M12C, M17D | `Engine.Teleporter` / `Actor.PreTeleport` | A teleport whose destination does not exist leaves the pawn at its source, not at world origin; the scene continues. | script unit |
| M-05 | M14A | `Engine.ActionPause` / `MatActionWaitForEvent` / `GamePlay.ACTION_WaitForEvent` | The wait loop yields instead of freezing the game. | script unit |
| M-06 | M10D | `Engine.MissionObjective` / `StargateContent.SuperSoldier` | The SuperSoldier follows Teal'c onto the bait ledge after the dialogue; the objective completes. | manual |
| M-07 | M19D | `StargateGame.IntelligentSpawner` / `SquadAIBasic.Spawner` / `StargateGame.TeamAI` / `StargateGame.StoryModeGame.AddSquadFromSpawner` | The first Jaffa wave after the second wall attacks; the spawner name resolves. | script unit |
| M-08 | M12D | `Engine.SceneManager` / `GameInfo.SceneStarted` / `GameInfo.SceneEnded` | Control returns when the last of two overlapping cutscenes ends; no black screen. | manual |
| M-09 | M17D | `Engine.MissionObjective` / `StargateContent.C4Prop` | A C4 planted before Carter and Teal'c's lines counts; the level can end. | manual |
| M-10 | M13C | `Engine.LevelInfo` (event history) / `StargateContent.Jacob_Selmak` / `GamePlay.ACTION_WaitForEvent` | Jacob recognizes that the last captain is already dead; the end is not blocked; the event history is not capped at 64. | script unit |
| M-11 | M17A | `StargateGame.SquadAIBasic` / `SGOrder` | No crash when the SuperSoldier's body is removed; the charge and its objective complete. | manual |
| M-12 | M13C | `StargateGame.StargatePawn.FootStepping` / `UnrealPawn.PlayFootStep` | The Jaffa blow the crystal wall after Carter's "Incoming"; idle footsteps do not keep them suspicious. | manual |
| M-13 | M02D | `StargateVehicles.Semektet` / `StargateHover` | The Semektet is drivable, its crew is hidden, an empty craft parks, and leaving it brings the squad back. | manual |
| M-14 | M07C | `Engine.Mover` / `SceneManager` | Skipping the intro cutscene early leaves the puzzle wall closed. | manual |
| M-15 | M18D | `StargateGame.StargateHUD` / `Engine.Interactions` | The blast-door prompt reads once, not doubled. | manual |
| M-16 | M07E, M10D, M18D, M19B | `StargateGame.StargatePawn.Talk` / `LevelInfo.DialogueStreamHandle` | A line that cannot start is skipped; a removed speaker frees the channel when its line ends; later lines play. | script unit |
| M-17 | M17B | `StargateGame.SquadAIBasic` / `SGOrder` | The Jaffa squad north of the workshop advances after the Kull disruptors are picked up. | manual |
| M-18 | M00 | `Engine.MissionObjective` / `SGOrder` | Every firing-range target that is hit finishes falling and counts; the final alarm is heard. | manual |
| M-19 | M02B, M02C, M07D, M12C, M12F, M13D, M14B | `StargateGame.AutosaveCheckpoint` / `Engine.Trigger.Reset` | Retrying from a checkpoint does not re-arm the one-time ambush or close M12C's command-centre doors again. | script unit |

The `nightly load` instrument is the existing mission stage; `manual` rows need a played mission. The seven
`script unit` rows are now split in two: `tools/mission-driver.py` settles every clause of them that the shipped
UnrealScript itself decides (below), and what it cannot settle stays `unwitnessed`, `native` or `runtime` until a
driver places the class/state in a test map. Animation, audio, UI, network and tuning fixes are outside this
mission-level matrix.

The matrix's anchors are resolved by `tools/mission-anchors.py` (45 anchors over 19 rows, all resolve), and
`inventory/mission_assertions.csv` carries the script witnesses; both `--check`s are part of `make ci`.

### Script witnesses for the seven `script unit` rows (PLAN 7.4y)

PLAN 7.4y asks for a driver that places each `script unit` row's class/state in a test map and asserts the
transition. There is no test map yet, but most of those acceptance clauses are not runtime facts at all: they are
a construct in a named function -- a guard before the teleport, the wrap of the event ring, the disarm a
checkpoint writes into its trigger. `tools/mission-driver.py` names, per acceptance clause, one class member and
the construct inside it that implements the clause, reads that class's own `ScriptText` out of `System/*.u`, and
records what the build ships. It writes `inventory/mission_assertions.csv` (19 clauses over the 7 rows) and the
block below; `make mission-driver` regenerates both with the dump, and `--check` reconciles them without one.

The verdicts are the finding, not a score:

* **witnessed** (11): the shipped member already implements the clause, so a port has to keep it, and the quoted
  line is what a compile diff should compare.
* **contradicted** (2): the shipped code does the opposite, so the clause is a port *fix* and the quoted line is
  the code to change.
* **unwitnessed** (3): the class has the member, but no construct in it decides the clause.
* **native** (1): the anchor is a native class with no script body at all, so no script test can carry it.
* **runtime** (2): no script carrier; the clause needs a played mission.

<!-- generated:mission-witnesses -->
**M-03**

| clause | verdict | where | evidence |
|---|---|---|---|
| a marker stays on a moving target while driving | `witnessed` | `StargateGame.StargateHUD.DrawOrderTarget:884` | OrderInterfaceMesh.SetLocation(HitLocation + 25*HitNormal); |
| objectives with empty text are not shown | `unwitnessed` | `StargateMenus.ObjectivesPanel.AddObjective:420` | MyCompleteData[j].Description = Obj.ObjectiveName; |
| Mission Info opens on BRIEFING when there is no objective | `contradicted` | `StargateMenus.InGameInfoPanel.Update:48` | TabControl.ActivateTabByIndex(0, true); |

**M-04**

| clause | verdict | where | evidence |
|---|---|---|---|
| a teleport with no matching destination leaves the pawn where it was | `witnessed` | `Engine.Teleporter.PostTouch:276` | if( Dest[i] != None ) |
| a pawn whose PreTeleport vetoes the move is not teleported | `witnessed` | `Engine.Teleporter.Touch:208` | if( Other.bCanTeleport && Other.PreTeleport(Self)==false ) |

**M-05**

| clause | verdict | where | evidence |
|---|---|---|---|
| the pause yields instead of freezing the game | `native` | `Engine.ActionPause.BeginAction:13` | Engine.ActionPause.BeginAction is declared native with no script body |
| a wait for an event that already fired completes instead of waiting | `witnessed` | `GamePlay.ACTION_WaitForEvent.InitActionFor:17` | if(bCheckRecentEvents && ExternalEvent != 'None' && C.Level.FindCachedEvent(ExternalEvent)) |

**M-07**

| clause | verdict | where | evidence |
|---|---|---|---|
| the spawner name resolves to a patrol script | `witnessed` | `StargateGame.TeamAI.PickPatrolScript:106` | ForEach AllActors(class'TeamScriptedSequence',tmpScript, S.SuggestedSquadScript) |
| the spawned squad carries the spawner's suggested script | `witnessed` | `StargateGame.StoryModeGame.AddSquadFromSpawner:848` | NewSquad.SuggestedSquadScript = SuggestedScript; |

**M-10**

| clause | verdict | where | evidence |
|---|---|---|---|
| the event history is not capped at 64 | `contradicted` | `Engine.LevelInfo.AddEventToCache:506` | if(EventCacheIdx >= ArrayCount(EventCache)) |
| the recent-event cache is what the wait action consults | `witnessed` | `GamePlay.ACTION_WaitForEvent.InitActionFor:17` | if(bCheckRecentEvents && ExternalEvent != 'None' && C.Level.FindCachedEvent(ExternalEvent)) |
| the class that recognises the dead captain carries the recognition | `unwitnessed` | `StargateContent.Jacob_Selmak:4` | class Jacob_Selmak extends NPC |
| the level end is not blocked by that recognition | `runtime` | `-` | no script carrier: needs a played mission or a test map |

**M-16**

| clause | verdict | where | evidence |
|---|---|---|---|
| a line that cannot start is skipped | `witnessed` | `StargateGame.StargatePawn.Talk:1702` | if (Level.DialogueStreamHandle != 0) |
| a removed speaker frees the channel when its line ends | `unwitnessed` | `StargateGame.StargatePawn.Destroyed:897` | Influences[i].Destroy(); |
| later lines play once the channel is free | `witnessed` | `StargateGame.StargatePawn.FinishTalking:1786` | if (InStreamHandle == Level.DialogueStreamHandle) |

**M-19**

| clause | verdict | where | evidence |
|---|---|---|---|
| retrying from a checkpoint does not re-arm the one-time trigger | `witnessed` | `StargateGame.AutosaveCheckpoint.TriggerEvent:26` | bSavedInitialActive = false; |
| the disarm survives the level reset | `witnessed` | `Engine.Trigger.Reset:107` | bInitiallyActive = bSavedInitialActive; |
| the doors M12C already opened do not close again | `runtime` | `-` | no script carrier: needs a played mission or a test map |
<!-- /generated:mission-witnesses -->

### Why there is no test-map driver yet

The eleven `witnessed` clauses are static constructs in the shipped script; the `native`, `unwitnessed` and
`runtime` clauses need execution. The repository has no writable 130/4 test map or editor: the packages are the
game's own compiled data, the compiler gate (`docs/COMPILER.md`) does not build a 130/4 package, and a UT2004
editor map is a UT2004 package, not a fork map. The mission stage boots a shipped map and proves that it loads; it
does not place a test actor or read a transition. Until a writable fork map or engine build is available, the
static witness is the executable instrument and the `manual` rows are a playtest matrix; a test-map driver is not
implemented.

The witnesses moved five anchors, which is why the matrix now names `StargateMenus.ObjectivesPanel`,
`StargateMenus.InGameInfoPanel`, `GamePlay.ACTION_WaitForEvent`, `StargateGame.TeamAI` and
`StargateGame.StoryModeGame.AddSquadFromSpawner`: whether an objective is shown is decided by the panel that
builds the list, and that panel copies `Obj.ObjectiveName` with no length test, so `Engine.MissionObjective`
never decides it; the Mission Info tab order is a menu panel; the spawner's name is resolved by
`TeamAI.PickPatrolScript` through `AllActors(..., S.SuggestedSquadScript)`, and only a name that resolves reaches
`SetTeamOrderedScript`; and the wait that can yield is `GamePlay.ACTION_WaitForEvent`, because `Engine.ActionPause`
is `native` and ships no body at all.

Two clauses are **contradicted** by the build, and both are requirements rather than descriptions of it:
`InGameInfoPanel.Update` always activates tab 0, so BRIEFING is never the fallback when there is no objective;
and `LevelInfo` holds `var array<Name> EventCache[64]` written as a ring (`EventCacheIdx >= ArrayCount(EventCache)`
resets it to 0), so the recent-event window the `bCheckRecentEvents` wait consults is 64 events deep: a wait
for anything the mission fired before that window waits for a trigger that has already happened.

The three `unwitnessed` clauses name real gaps rather than missing evidence: `ObjectivesPanel.AddObjective` copies
`Obj.ObjectiveName` into the list with no length test, `StargatePawn.Destroyed` destroys effects but never clears
`Level.DialogueStreamHandle`, and `StargateContent.Jacob_Selmak` is a 248-byte `NPC` config subclass that declares
no function, so the recognition of the dead captain is not in the class the matrix names for it.
