#!/bin/bash
# Does a shipped checkpoint load back into the level that wrote it, and does play resume?
#
# The one attempt on record typed `checkpointload c_m02a_drillsite.sgs` from a loaded **M00** -- a checkpoint of a
# different level -- and the guest fell to the kernel's `Please insert an Xbox disc...` prompt (U5, 2026-11-12).
# That is a foreign-level load, and it also used the wrong route: `PlayerController.CheckpointLoad` issues
# `LoadCheckPoint`, while every path the shipped scripts use -- `RestartCheckpoint`, `SavedGameList` -- issues
# `LoadSaveGame` through `PlayerController.LoadGame`, and `GameInfo.PostLogin` puts that filename back through
# `LoadSaveGame` when `bIsSaveGame` is set. So this boots one map, waits for a gameplay frame, and types **both**
# spellings at the same file. It is the frame that decides: the HUD's top-left corner draws on every gameplay
# frame (0.140-0.986) and is dark on a cutscene, a menu and the BIOS screen (0.000-0.027), measured over 72 frames
# in docs/MAP_FRAMES.md.
#
#     tools/xemu/checkpoint-load.sh OUTDIR INDEX C_<level>_<name>.sgs [C_...sgs]
#
# OUTDIR gets the frames, run.log and one row in `runs.tsv`; the HDD copy and the shader cache are removed at the
# end because a boot is ~1.2 GB and the disk has been filled to 99% by a leaked sweep before. Run it on the desktop
# with DISPLAY=:0 and the xauth of session 1000, launched detached: a foreground ssh is cut at 180 s and the
# sequence is ~8 minutes.
#
# A run can boot a **different disc** (`SG1_ISO`), which is what the rebuild's acceptance needs: the game reads its
# packages and its checkpoints from the disc, so a file the writer produced is only in the engine's hands if the
# image carries it (`tools/xemu/iso-overlay.sh`). And it can carry a **needle** (`SG1_WATCH`), the text a rewritten
# tag now holds: a `watch=` step before the first submit says the value is not in the guest yet, and one after each
# load says whether the engine read it and which object holds it. Both readings come from the same boot, so the
# control is the guest itself rather than a second run.
#
#     SG1_ISO=WORK/accept/sg1-accept.iso SG1_WATCH=ZZRULE17 \
#       tools/xemu/checkpoint-load.sh OUTDIR INDEX C_M02B_Secondsymbol.sgs
#
#     SG1_ISO       the disc to boot (default $HOME/sg1/work/xemu/sg1.iso)
#     SG1_WATCH     UTF-16 text a rewritten tag holds: adds a watch= step before and after each load
#     SG1_GDB       the stub port a watch= step attaches to (default 12941; one port per boot)
#     SG1_BRK       a `brk=` set (label=hex,...) armed *before* the load is typed, kind=exec: a breakpoint on
#                   each refusal site's own instruction answers which branch the route takes, and the typing has
#                   to happen inside the step's wait because a step list is sequential
#     SG1_BRK_FILE  an arm set from a committed file under `tools/xemu/arms/` (label, site, pattern, what), built
#                   into `brk=` by `checkpoint-load.py --arms-file`: the bytes that measure a branch then live in
#                   the tree instead of a run script's environment, and a typo is refused before the boot starts
#     SG1_SEND      the keys that brk= step types, `|`-separated `SECS:TEXT` (`~` Tab, `^` Return), e.g.
#                   `2:~|4:+|5:loadgame+C_M02B_Secondsymbol.sgs|26:^` (a space is `+`, and the TEXT may not
#                   carry a space: the `brk-send=` value is one argv)
#     SG1_BRK_ARM_AT seconds into the brk= step before the set is armed (default: at entry). The step types its
#                   command first, so an entry-armed set is spent by whatever ordinary load the engine runs on the
#                   way -- a level travel -- and the checkpoint's own pass then stops nowhere. Arming after that
#                   pass is the second armed window: `SG1_BRK_ARM_AT=30` with the same schedule and `brk-wait`
#                   counts from the arming.
set -u
cd "$HOME/sg1/agent/sg1clone" || exit 2

[ "$#" -ge 3 ] || { echo "usage: $0 OUTDIR INDEX SGS..." >&2; exit 2; }
D="$1"; INDEX="$2"; shift 2
SGS=("$@")
PORT=12931
ISO=${SG1_ISO:-$HOME/sg1/work/xemu/sg1.iso}
WATCH=${SG1_WATCH:-}
BRK=${SG1_BRK:-}
# An arm set from a committed file: one `label<TAB>site<TAB>pattern<TAB>what` row each, the pattern being the
# instruction's own bytes. The tool builds the `brk=` string and refuses a row that could arm the wrong site.
if [ -n "${SG1_BRK_FILE:-}" ]; then
  BRK=$(python3 tools/xemu/checkpoint-load.py --arms-file "$SG1_BRK_FILE") \
    || { echo "the arm set $SG1_BRK_FILE was refused" >&2; exit 2; }
fi
SEND=${SG1_SEND:-}
GDB=${SG1_GDB:-12941}
[ -f "$ISO" ] || { echo "no disc at $ISO" >&2; exit 2; }

rm -rf "$D"; mkdir -p "$D"
{
  echo "before: apprun=$(pgrep -xc AppRun) pads=$(grep -c 'SG1 virtual pad' /proc/bus/input/devices || true)"
  df -h "$HOME" | tail -1
} > "$D/clean.log" 2>&1
pkill -x AppRun 2>/dev/null
for p in $(pgrep -f 'drive[.]py'); do kill -9 "$p" 2>/dev/null; done
sleep 3
# A stuck emulator ignores the polite signal (its GLib teardown asserts), and a second instance on the same display owns the
# window `drive.py` picks and the gdb port it attaches to: a boot beside one reads `0` differing pixels on every
# shot and reports no arm firing, which looks like a frozen guest rather than the wrong guest. Escalate, then
# refuse the run rather than measure an emulator this boot does not own.
if [ "$(pgrep -xc AppRun)" -gt 0 ]; then pkill -9 -x AppRun 2>/dev/null; sleep 2; fi
[ "$(pgrep -xc AppRun)" -eq 0 ] || { echo "an emulator survived pkill: $(pgrep -xa AppRun)" >&2; exit 3; }
{
  echo "after: apprun=$(pgrep -xc AppRun) pads=$(grep -c 'SG1 virtual pad' /proc/bus/input/devices || true)"
  echo "iso $ISO md5 $(md5sum "$ISO" | cut -d' ' -f1)"
  echo "eeprom md5 $(md5sum "$HOME/sg1/work/xemu/smoke1/eeprom.bin" | cut -d' ' -f1)"
} >> "$D/clean.log"
# The HDD is not the tree the game runs from (the disc is), but the kernel still wants one it accepts: the
# validated local copy when a run has left one, else the dump's own 1 GB image, copied per boot and never written.
HDD=${SG1_HDD:-$HOME/sg1/work/hdd-val.qcow2}
[ -f "$HDD" ] || HDD=$HOME/nfs/sg1-dump/bios/xbox_hdd.qcow2
[ -f "$HDD" ] || { echo "no HDD image: set SG1_HDD" >&2; exit 2; }
cp --reflink=auto "$HDD" "$D/hdd.qcow2" || exit 2
echo "hdd $HDD" >> "$D/clean.log"
cp "$HOME/sg1/work/xemu/smoke1/eeprom.bin" "$D/eeprom.bin" || exit 2
md5sum "$D/eeprom.bin" >> "$D/clean.log"

# Arguments are an **array**, not a string: `brk-send` carries the command it types, and that command has a space
# in it (`5:loadgame C_...`), which an unquoted `$args` splits into a positional argument `drive.py` refuses.
args=( "--iso=$ISO" "--bios=$HOME/nfs/sg1-dump/bios" "--hdd=$D/hdd.qcow2" "--out=$D" )
# A boot whose xemu window is slow to map is a warm-cache problem, not a guest problem: `drive.py` looks for the
# window once the first wait is over and refuses the run when it is not there yet, so the wait is a knob.
args+=( "--eeprom=$D/eeprom.bin" --fuzz=10 "--seconds=${SG1_SECONDS:-75}" --crop=480x520+760+210 --pad-hold=0.35 )
[ -n "$WATCH$BRK" ] && args+=( "--gdb=$GDB" )
# A breakpoint set is armed by the brk= step itself; only its schedule belongs to the command line.
if [ -n "$BRK" ]; then
  args+=( --brk-kind=exec --brk-copies=1 "--brk-wait=${SG1_BRK_WAIT:-90}" )
  # An arm that stays armed records every hit, which is what a pass entered once per object needs: a hot arm
  # is the only way to see the second iteration, and the last stop before the hang names the call it is in.
  [ -n "${SG1_BRK_KEEP:-}" ] && args+=( --brk-keep "--brk-stops=${SG1_BRK_STOPS:-40}" )
  # One stop per arm is the trace: with keep-stops the copy retires on its first hit, so the log is the order
  # the sites were reached and the last line before the hang is the call the checkpoint's load is inside.
  # A kept window needs a per-copy limit, not a step-over.
  [ -n "${SG1_BRK_KEEP_STOPS:-}" ] && args+=( "--brk-keep-stops=${SG1_BRK_KEEP_STOPS}" )
  # The second armed window: arm after the schedule has typed and whatever ordinary load it triggers has passed.
  [ -n "${SG1_BRK_ARM_AT:-}" ] && args+=( "--brk-arm-at=${SG1_BRK_ARM_AT}" )
  IFS='|' read -r -a sends <<< "$SEND"
  for spec in "${sends[@]}"; do
    [ -z "$spec" ] && continue
    args+=( "--brk-send=$spec" )
  done
fi

# Type a string at the console, one key per sendkey. The console keeps no scrollback, so the frame after the
# submit is the receipt: `ret` is the one key that submits (kp_enter and pad=start leave the object byte-identical).
steps=()
type_word() {
  local w="$1" i ch k
  for ((i = 0; i < ${#w}; i++)); do
    ch="${w:i:1}"
    case "$ch" in
      " ") k=spc ;;
      "_") k=shift-minus ;;
      ".") k=dot ;;
      "-") k=minus ;;
      *) k="$ch" ;;
    esac
    steps+=( "--step=gkey=$k" "--step=wait=0.35" )
  done
}

steps+=( "--step=monitor=device_add usb-kbd,port=1.3.2,id=kbd" )
steps+=( "--step=monitor=info usb" )
steps+=( "--step=wait=65" "--step=shot=00-title" "--step=noise=3" "--step=wait=5" )
steps+=( "--step=pad=a" "--step=wait=4" )
i=0
while [ "$i" -lt "$INDEX" ]; do steps+=( "--step=pad=down" "--step=wait=0.5" ); i=$((i + 1)); done
steps+=( "--step=shot=01-highlight" "--step=pad=a" "--step=wait=70" "--step=shot=02-mission" )
# Two `a` presses after the load are the intro card and the tutorial modal: M00 holds input until the modal is
# dismissed, and a run that types into one looks exactly like a run whose keys never arrived.
steps+=( "--step=cpu=6" "--step=wait=6" "--step=pad=a" "--step=wait=10" "--step=pad=a" "--step=wait=45" "--step=shot=03-gameplay" )
steps+=( "--step=cpu=6" )
# The control for a rewritten tag: the value the analysis wrote must not be in the guest before it loads anything.
# A copy here would mean the needle is not distinctive, not that the load applied it.
[ -n "$WATCH" ] && steps+=( "--step=watch=$WATCH" )

# The control comes first, because a load that stops the guest ends the boot: the same console, the same number of
# keystrokes and the same waits, with a command that cannot touch the level. If the frames after THIS submit stop
# moving, the freeze is the mission's own and the load did not cause it.
steps+=( "--step=gkey=tab" "--step=wait=2" "--step=gkey=spc" "--step=wait=0.5" )
type_word "stat fps"
steps+=( "--step=wait=1" "--step=shot=r0a-typed" "--step=gkey=ret" )
steps+=( "--step=wait=30" "--step=shot=r0b-30" )
steps+=( "--step=wait=40" "--step=shot=r0c-70" )
steps+=( "--step=cpu=6" )

n=0
for sgs in "${SGS[@]}"; do
  n=$((n + 1))
  # Round 1 is the route the shipped scripts use (`LoadGame` -> `LoadSaveGame`); round 2 is the exec function the
  # one recorded attempt used (`CheckpointLoad` -> `LoadCheckPoint`), at the same file in the same boot.
  if [ -n "$BRK" ] && [ "$n" -eq 1 ]; then
    # The route is typed from inside the armed wait: the console, the command and the submit are a schedule,
    # and every refusal site the set names reports at the time it ran.
    steps+=( "--step=brk=$BRK" )
  else
    steps+=( "--step=gkey=tab" "--step=wait=2" "--step=gkey=spc" "--step=wait=0.5" )
    type_word "loadgame $sgs"
    steps+=( "--step=wait=1" "--step=shot=r${n}a-typed" "--step=gkey=ret" )
  fi
  steps+=( "--step=wait=30" "--step=shot=r${n}b-30" )
  steps+=( "--step=cpu=6" )
  steps+=( "--step=wait=30" "--step=shot=r${n}c-60" )
  steps+=( "--step=wait=40" "--step=shot=r${n}d-100" )
  steps+=( "--step=gkey=tab" "--step=wait=2" "--step=gkey=spc" "--step=wait=0.5" )
  type_word "checkpointload $sgs"
  steps+=( "--step=wait=1" "--step=shot=r${n}e-cptyped" "--step=gkey=ret" )
  steps+=( "--step=wait=50" "--step=shot=r${n}f-cp50" )
  steps+=( "--step=wait=30" "--step=shot=r${n}g-cp80" )
  steps+=( "--step=cpu=6" )
  # the acceptance reading: is the rewritten value in the guest now, and does an object hold it as a field
  [ -n "$WATCH" ] && steps+=( "--step=watch=$WATCH" )
done

# The picker belongs to the console run too: `Retry` is the pad's own way out of a frozen level, and a press that
# revives the picture after the load says the guest was waiting rather than stopped.
steps+=( "--step=pad=start" "--step=wait=5" "--step=shot=h0-pause" )
steps+=( "--step=pad=a" "--step=wait=20" "--step=shot=h1-after-a" "--step=cpu=6" )

export DISPLAY=:0 APPIMAGE_EXTRACT_AND_RUN=1
export XAUTHORITY="$(ls /run/user/1000/xauth_* | head -1)"
# The run's own provenance goes beside the map index: a disc other than the shipped one is what the
# rebuild's acceptance needs, so the row that says which image was booted is written by the runner.
{ echo -e "index	$INDEX"
  echo -e "disc	$ISO"
  [ -n "$WATCH" ] && echo -e "watch	$WATCH" || true
  # the arm set and the typing schedule are the measurement's provenance: an arm that stayed silent is only
  # readable against the pattern it armed and the command that was typed
  [ -n "$BRK" ] && echo -e "brk	$BRK" || true
  [ -n "${SG1_BRK_FILE:-}" ] && echo -e "brkfile	$SG1_BRK_FILE" || true
  [ -n "$BRK" ] && [ -n "$SEND" ] && echo -e "send	$SEND" || true
  # the window the arms went in at is part of the reading: an entry-armed set and a set armed after the travel's
  # pass are two different measurements of the same labels
  [ -n "$BRK" ] && [ -n "${SG1_BRK_ARM_AT:-}" ] && echo -e "brkarmat	$SG1_BRK_ARM_AT" || true
  for s in "${SGS[@]}"; do echo -e "sgs	$s"; done; } > "$D/runs.tsv"
python3 -u tools/xemu/drive.py "${args[@]}" "${steps[@]}" > "$D/run.log" 2>&1 &
dpid=$!
echo "drive pid $dpid" > "$D/arm.log"
n=0
while [ "$n" -lt 200 ]; do
  [ -f "$D/00-title.png" ] && break
  sleep 3; n=$((n + 1))
done
echo "title shot after $((n * 3))s; apprun=$(pgrep -xc AppRun)" >> "$D/arm.log"
wait "$dpid"
echo "drive_exit=$?" >> "$D/arm.log"
pkill -x AppRun 2>/dev/null
sleep 2
rm -f "$D/hdd.qcow2"
rm -rf "$D/xdg"
ls "$D" >> "$D/arm.log"
echo done >> "$D/arm.log"
