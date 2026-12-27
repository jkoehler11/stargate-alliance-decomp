# Building and playing the game

The game can be built with the tools in this repository and played in an emulator. This page is the whole way, from your own
dump to the first mission.

What is built: all 18 script packages, compiled from their source, and all 399 asset packages, built from exported files.
What is not: the engine. `default.xbe` is the shipped file from your dump, and so are the maps, the speech and the music.
This is not a port: the result is an Xbox disc image, and it runs in xemu.

## What you need

| what | notes |
|---|---|
| your own copy of the dump | unpacked; its SHA-256 is in `README.md`. Below, `$SG1_DUMP` is the directory that holds `Stargate_SG-1_-_The_Alliance-2005-12-15/` |
| firmware from your own console | one directory with `mcpx_1.0.bin`, a **debug** flash with `debug` in its name, and `xbox_hdd.qcow2`. A retail flash refuses this disc, and a newly made, empty hard disk image can leave the console hanging at the start (`docs/XEMU.md`) |
| [xemu](https://xemu.app) | checked with 0.8.141 on Linux. `play.sh` looks for `~/tools/xemu.AppImage`; set `XEMU` for another place |
| Python 3.11 or newer, `git`, `cmake`, a C compiler | the last three build `extract-xiso`, if it is not installed |
| a gamepad | xemu binds it to the first port |
| about 6 GB of disk, besides the dump | the copy of the game, the packages and the image |

This repository has none of the first two and cannot help you get them (`docs/LEGAL.md`).

## Build it

```sh
export SG1_DUMP=~/sg1/dump
export GAME="$SG1_DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15"
export OUT=~/sg1-game                               # outside the repository

make verify-dump                                    # is it the right dump?
tools/build.sh --target hybrid --emit               # the 18 script packages, about 10 minutes
python3 tools/asset-rebuild.py --dump "$GAME" --out "$OUT/assets"     # the 399 asset packages, 1 to 3 minutes

BUILD=$(ls -d build/rebuild/*/ | tail -1)           # the run you just made
mkdir -p "$OUT" && cp -r "$GAME" "$OUT/disc"        # a copy: the dump itself stays as it is
cp "$BUILD"workdir/System/*.u "$OUT/disc/System/"
cp -r "$OUT/assets/." "$OUT/disc/"
tools/xemu/build-xiso.sh "$OUT/disc" "$OUT/sg1-rebuilt.iso"
```

- **Only the scripts.** Leave out the `asset-rebuild.py` line and the copy of `assets`. The game then runs with the shipped assets.
- **Memory.** `asset-rebuild.py` needs up to 700 MB for each worker. `--jobs 1` is the safe choice on a small machine.
- **With your own change.** `tools/build.sh` takes an edited class with `--edit PACKAGE/CLASS=FILE.uc` (`docs/REBUILD.md`), and
  `docs/ASSETS.md` shows how an edited texture, sound, animation, mesh or model goes back in.
- **Without a change** the script packages are the shipped files, byte for byte. That is the check that the compiler is right.

## Play it

```sh
WORK="$OUT/xemu" tools/xemu/play.sh "$GAME" /path/to/firmware "$OUT/sg1-rebuilt.iso"
```

`WORK` is where the settings, the hard disk image and so your saved games go.

1. The main menu shows after about a minute. Pick **`Continue`** with A. It opens `QUICK SELECT MAP`.
2. Go down to **`M00`**, the first mission, and press A. The other campaign maps follow it in order.
3. If `Continue` opens `SELECT PROFILE` instead, press Y there to get to the list (`docs/XEMU.md`).

**Do not create a profile under `Single Player`.** Confirming the name stops the game with "Please insert an Xbox disc". The shipped
disc does the same (`docs/UNKNOWNS.md` U86).

The buttons are the game's own, from its `System/DefUser.ini`:

| button | does |
|---|---|
| A | jump |
| B | cloak on and off; it cloaks the whole team |
| X | use, reload, skip a cutscene |
| Y | last weapon |

## What works, and what does not

- **All 61 campaign maps load**, with rebuilt scripts (`inventory/rebuild_boot.csv`) and with rebuilt scripts and assets
  (`inventory/asset_boot.csv`). A map counts there when its first frame draws and its level is in memory.
- **The steps on this page were run from start to end on 2026-12-26.** The disc they made starts, and `M00` loads from the menu without a profile.
- **`M00` has been played by hand** on a disc with rebuilt scripts.
- **`M00` can run out of memory.** In the one run that was recorded, the game stopped after about 7 minutes and
  showed "Please insert an Xbox disc", which is what the console shows whenever the game stops. The recording speaks against a leak and against the rebuild as the cause, but the shipped disc has not
  been played that far to compare (`docs/REBUILD.md`, `docs/UNKNOWNS.md` U83).
- **No mission is confirmed to its end** on a rebuilt disc, so milestone E in `docs/RELEASES.md` is still partial. The change from `M00` to
  `M02A` works when a test edit puts O'Neill at the end of the map.
- **It is a prototype.** Bugs of the 2005 build are still there: this repository reproduces the game and does not fix it.
- **Real hardware** has not been tried.

What you build is made from your copy of the game. Do not share it (`docs/LEGAL.md`).
