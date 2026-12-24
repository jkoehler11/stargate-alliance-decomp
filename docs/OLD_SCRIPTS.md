# Older scripts inside the asset packages

Status: measured 2026-12-24. Table: `inventory/old_scripts.csv`. Tool: `tools/old-scripts.py`.

Nine texture, mesh and animation packages of the December 2005 build were saved with script classes in them, source text included. These are
not the shipped scripts. Most are older, and they show the game at an earlier stage.

| package | version | classes | same as shipped | changed | no class of that name | latest date in a comment |
|---|---:|---:|---:|---:|---:|---|
| `StargateGame.utx` | 126 | 126 | 50 | 70 | 6 | 2004-02-27 |
| `StargateContent.utx` | 126 | 61 | 22 | 28 | 11 | 2004-02-23 |
| `StargateContent.ukx` | 127 | 81 | 30 | 40 | 11 | 2004-03-01 |
| `skin_test.usx`, `M20_tex.utx`, `m19_tex.utx`, `Wep_Minigun_Tex.utx` | 128 | 27 each, the same texts | 17 | 1 | 9 | none |
| `Editor.usx` | 128 | 16 | 15 | 1 | 0 | none |
| `temp_flag_tex.utx` | 128 | 1 | 0 | 0 | 1 | none |

The date is a lower bound: a text is at least as young as its latest comment. The two `StargateContent` packages are two steps of the same
scripts: 60 classes are in both, and 42 of them have the same text.

## What they show

- **The game grew after them.** `BotEnemy` has 4,565 lines there and `StargatePawn` 1,406. On the way to the shipped classes 6,911 and 4,745 lines
  came in. `SquadAISG` was a stub of 12 lines and gained 1,168.
- **Players could build things.** `Constructions` is described as items a player buys, or an engineer builds, and it places a stationary weapon.
  `StargatePawn` kept a list of them and switched between them with `NextSkill` and `PrevSkill`. No shipped script declares those two functions.
- **The weapons came from other code.** `ZatGun`, `P90Prototype` and `WeapSGRadio` go back to a rifle named `CogAssaultRifle` and still had its functions
  for a scope and a silencer. `WeapDGPlasma` names the model `geistpistol`. Neither name is in the shipped scripts.

## Classes that are gone

A missing name can be a new name. Each old class was compared with all shipped ones by the lines of code they share.

| old class | what became of it |
|---|---|
| `TeamGame`, `StargateTeamGame`, `StargateTeamGameReps` | `TeamDeathMatch`, which has 94 to 96% of their lines |
| `SimpleTeamGame` | `StoryModeGame` most likely, which has 74% |
| `Oneil`, `ONeil_Lite` | `ONeill` and `ONeill_Lite`, by the name |
| `C4Prototype` | shares almost nothing with the shipped `C4Weapon` and `C4Prop`; its comment calls it quick work for a demo |
| `Bug`, `CrawlingBug`, `FlyingBug`, `StandinBug`, `Bugs`, `CrawlingBugs`, `FlyingBugs`, `EscortBugs`, `BugSpawner` | gone. The birds and fish of the same system shipped |
| `WeapSGRadio`, `RadioAmmo_Commanding` | gone. A radio held like a weapon |
| `AsgaardHeavyGun`, `SGGattlingGun`, `WeapDGPlasma` and two attachments | gone. No shipped class has half of their lines |
| `AssaultRifleAmmo`, `RifleAmmoPickup`, `SpawnerData`, `SG_Flag` | no shipped class like them |

## Does the game load them?

`StargateGame.utx`, `StargateContent.utx`, `StargateContent.ukx` and `Editor.usx` cannot be found by name. They share it with a script package, and
`appFindPackageFile` (`0x0005a020`) walks the `Paths` of `System/Default.ini` upwards and returns at the first file that exists. `System\*.u` is the first
entry, so `StargateGame` is always `StargateGame.u`. These four hold 284 of the
393 classes. Another 54 are in the two packages nothing refers to, and 55 in the three that are used for their textures.

No other package needs what is in them. `--refs` reads the imports of 489 packages: none refers to a class that only the old copies have, and
`StargateGame.u` and `StargateContent.u` have every name asked of them. `M01A_sounds.uax` is not read, its tables have another form.

| package | who refers to it |
|---|---|
| `m19_tex.utx`, `temp_flag_tex.utx`, `Wep_Minigun_Tex.utx` | 2, 2 and 1 packages, for textures and shaders only |
| `M20_tex.utx`, `skin_test.usx` | none |

By text, `UDebugMenu.u` still names `StargateTeamGame` and `StargateTeamGameReps`, in lines that are commented out.

The textures and materials of `m19_tex`, `temp_flag_tex` and `Wep_Minigun_Tex` do not lead there either: the property blocks of all their objects that are
not script were read, and they point at textures, materials and a palette only.

So the old classes are left over, and the game has no route to them that was found. This was read from the files, not seen in a running game.

## What this does not say

- Not when a package was saved. The packages of version 128 have no dates.
- Not that a class was finished, or meant to ship. `CrawlingBug` and `BugSpawner` are one line of code each.

## Reproducing

```
python3 tools/old-scripts.py --dump GAME_DIR --out DIR -o inventory
python3 tools/old-scripts.py --dump GAME_DIR --refs
```

`--out` writes the texts. They are the game's, so they stay out of this repository (`docs/LEGAL.md`).
