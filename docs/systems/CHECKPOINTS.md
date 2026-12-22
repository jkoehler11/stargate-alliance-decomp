# Checkpoints: what the game persists

The nine shipped `.sgs` files hold **1,739 property rows over 96 classes**, and their shape answers a
question the format documents do not: a checkpoint is not a small progress record, it is a snapshot of
the live level's actors.

    python3 tools/checkpoint-report.py            # tables, from the committed schema
    python3 tools/checkpoint-report.py -o inventory  # + inventory/checkpoint_summary.csv

Source: `inventory/sgs_schema.csv` (one row per class+property across all nine files, with the number of
files that contain it and the instance count). The format these rows were parsed from is measured in
`docs/NATIVE_PROPERTIES.md` §6–7.

## What is in there

`ObjectProperty` dominates — 693 of 1,739 rows (39.9%) are references to other objects, which is what a
snapshot of a live level looks like:

| type | rows | share |
|---|---:|---:|
| ObjectProperty | 693 | 39.9% |
| StructProperty | 424 | 24.4% |
| FloatProperty | 198 | 11.4% |
| BoolProperty | 112 | 6.4% |
| NameProperty | 110 | 6.3% |
| ArrayProperty | 64 | 3.7% |
| IntProperty | 61 | 3.5% |
| StrProperty | 56 | 3.2% |
| ByteProperty | 21 | 1.2% |

Only 26 rows carry an array index, and they are structural rather than gameplay-sized: `Teams` on
`GameReplicationInfo`, `KInertiaTensor` on `KarmaParamsRBFull`, `Occupant` on a formation, `Rosters` on
`SGLevelGamePlay`. Nothing here looks like an inventory list of arbitrary length.

## What dominates by instance count

| class | instances | properties | in every file |
|---|---:|---:|---:|
| `Mover` | 2,227 | 59 | 15 |
| `IntelligentSpawner` | 1,860 | 20 | 8 |
| `SVehicleTrigger` | 1,115 | 16 | 12 |
| `BotSG` | 890 | 57 | 26 |
| `TeamPlayerReplicationInfo` | 597 | 28 | 16 |
| `Trigger` | 581 | 21 | 12 |
| `FragGrenade` | 447 | 19 | 14 |
| `P90Prototype` | 432 | 23 | 15 |
| `ShieldBeltAttach` | 360 | 9 | 9 |
| `Jackson` | 338 | 64 | 24 |

Movers, spawners and triggers outnumber characters by an order of magnitude, and `FragGrenade` and the
dropped-weapon classes (`P90Prototype`, `PistolPrototype`) are objects that only exist mid-firefight.
That is not a save of "progress" — that is the level's actor list written out.

## What the characters carry

The SG-1 pawns are the property-rich classes: `Oneill` 65 properties, `Jackson` 64, `Carter` 62,
`Tealc` 53, and `StargatePlayer` 45. Equipment, animation and AI state for the squad is persisted per
pawn, which is consistent with 338 `Jackson` instances across nine files: the squad exists in most
checkpoints, not as one object.

## The baseline every actor carries

415 rows appear in **all nine files**, but only 105 distinct property names — because every persisted
actor carries the same engine header:

| property | classes carrying it |
|---|---:|
| `Level` | 36 |
| `PhysicsVolume` | 36 |
| `Region` | 36 |
| `Tag` | 35 |
| `Location` | 27 |
| `Rotation` | 27 |
| `Owner` | 24 |
| `Instigator` | 21 |

That is `UObject`/`AActor` baseline state, not game design. The interesting split is the other end:
**533 rows appear in exactly one file**, which is where mission-specific state lives — the part a
checkpoint actually differs by.

## What this implies for the rebuild (6.x)

1. The save format *is* the property system, so a rebuilt package needs actor serialization to match,
   not a bespoke save writer. `docs/NATIVE_PROPERTIES.md` §6–7 already measures the tag layout from both
   reader and writer.
2. **40% of the rows are object references**, so load-time reference resolution is the hard part: a
   checkpoint names objects that must be found again in a freshly loaded level. It is measured now
   (2026-11-30, *How a checkpoint's references resolve*): the value is an index into the file's own
   export table, so the level's objects are found by name, and the runtime-spawned residue is built.
3. Physics state is persisted (`KarmaParamsRBFull`, inertia tensors), so a load cannot simply respawn
   rigid bodies and let them settle; the state is restored.

## The load half, measured (2026-11-14)

`tools/xemu/checkpoint-load.sh` boots a map, waits for a gameplay frame, and types console commands at a shipped
checkpoint; `tools/xemu/checkpoint-load.py` reads the frames back into `inventory/checkpoint_loads.csv`. The witness
is `map-frame.py`'s HUD corner, unchanged: 0.140-0.986 on the 65 frames that are play and 0.000-0.027 on the 7 that
are not.

Both runs boot `12` `M02B` and name `C_M02B_Secondsymbol.sgs` -- a checkpoint **of the level it was loaded in**, the
case the one recorded attempt never covered (that one typed an `M02A` checkpoint from `M00`). Each run carries a
**control** too: `stat fps`, in the same console, with the same keystroke count and the same waits, and a command
that cannot touch the level.

**The control keeps playing; the load does not.** After `stat fps` the picture repaints 294 px and then 326 px at
+30 s and +70 s of a 1280x960 frame, the HUD corner reads `0.1852`, and six EIP samples are six distinct user-space
addresses. So the console, the typing and the waits are not what moves anything.

`loadgame c_m02b_secondsymbol.sgs` -- the route `RestartCheckpoint` and `SavedGameList` use, via `LoadSaveGame` --
then reads, frame by frame:

| when | picture | HUD corner | EIP samples |
|---|---|---:|---|
| before the submit | gameplay | 0.1753 | 6 distinct, 0 in kernel |
| +30 s | changed 14,184 px, no HUD | 0.0000 | 3 of 6 in kernel (`0x80024aab`, `0x80024a97` x2) |
| +60 s | changed 3 px | 0.0000 | -- |
| +100 s | unchanged (0 px) | 0.0000 | -- |
| +180 s, after the second spelling was typed at the stalled guest | changed, HUD drawn | 0.1708 | 5 of 6 in kernel |
| +260 s | unchanged (0 px) | 0.1708 | 5 distinct, 5 in kernel |

**No resumed play in the window, and the reason is a stalled guest rather than a lost one.** The kernel idle
addresses (`0x80024a97`, `0x80024a98` -- the pair `docs/XEMU.md` records for the BIOS prompt) turn up in five of six
samples two minutes after the submit, and every frame after the one the HUD appears in is byte-identical to it: a
playable level animates. The pad still reaches the guest -- `pad=start` moved 32,177 px into the pause menu and
`pad=a` moved another 32,177 -- so the input path is alive while the game loop is not, and "the load left the guest
in kernel idle" is the reading the two witnesses agree on.

The spelling is not the difference: in `ckpt1` the same file went through `loadgame` and then through
`checkpointload` (`CheckpointLoad` -> `LoadCheckPoint`, the route the recorded attempt used), and both rounds sit on
one stopped picture -- the second command was typed at a guest that had already stopped, which is why that round
reads one picture and no HUD instead of a separate verdict.

What this does **not** say: that the nine files are unreadable. `docs/formats/sgs-checkpoint.md` reads all nine and
the loader at `0x00134d40` is whole. What it says is that the shipped build does not give back a playable level from
one inside three minutes, through either console route -- and the console is the only route this dump offers, because
`GameInfo.SavePackage` is a stub (so no profile save is ever written beside them) and the profile index has no row
for any of the nine.

<!-- generated:checkpoint-load -->
| run | round | frames after the submit | of those, pictures | drawing the HUD |
|---|---|---:|---:|---:|
| `ckpt1` | `r1` | 6 | 2 | 0 |
| `ckpt2` | `r0` | 2 | 2 | 2 |
| `ckpt2` | `r1` | 6 | 5 | 2 |
| `acc1` | `r0` | 2 | 2 | 2 |
| `acc1` | `r1` | 6 | 5 | 0 |
| `acc2` | `r0` | 2 | 2 | 2 |
| `acc2` | `r1` | 6 | 6 | 0 |
| `accD` | `r0` | 2 | 2 | 2 |
| `accD` | `r1` | 6 | 5 | 4 |
| `accE` | `r0` | 2 | 2 | 2 |
| `accE` | `r1` | 6 | 1 | 0 |
| `accF` | `r0` | 2 | 2 | 2 |
| `accF` | `r1` | 6 | 1 | 0 |
| `accG` | `r0` | 2 | 2 | 2 |
| `accG` | `r1` | 6 | 1 | 0 |
| `accH` | `r0` | 2 | 2 | 2 |
| `accH` | `r1` | 6 | 1 | 0 |
| `accI` | `r0` | 2 | 2 | 2 |
| `accI` | `r1` | 6 | 1 | 0 |
| `accJ` | `r0` | 2 | 2 | 2 |
| `accJ` | `r1` | 6 | 1 | 0 |
| `accK` | `r0` | 2 | 1 | 0 |
| `accK` | `r1` | 6 | 4 | 2 |
| `accL` | `r0` | 2 | 2 | 2 |
| `accL` | `r1` | 6 | 1 | 0 |

| run | shot | corner | prompt | read | note |
|---|---|---:|---:|---|---|
| `ckpt1` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `ckpt1` | `01-highlight` | 0.0049 | 0.0668 | no-hud | repaint 77 px |
| `ckpt1` | `02-mission` | 0.2267 | 0.0000 | hud | repaint 7578 px |
| `ckpt1` | `03-gameplay` | 0.2161 | 0.0000 | hud | repaint 595 px |
| `ckpt1` | `r1a-typed` | 0.2171 | 0.0000 | hud | repaint 27 px |
| `ckpt1` | `r1b-30` | 0.0000 | 0.0000 | no-hud | repaint 3204 px |
| `ckpt1` | `r1c-60` | 0.0000 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `ckpt1` | `r1d-100` | 0.0000 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `ckpt1` | `r1e-cptyped` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `ckpt1` | `r1f-cp50` | 0.0000 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `ckpt1` | `r1g-cp80` | 0.0000 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `ckpt2` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `ckpt2` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 19070 px |
| `ckpt2` | `02-mission` | 0.1823 | 0.1028 | hud | repaint 24815 px |
| `ckpt2` | `03-gameplay` | 0.1838 | 0.1175 | hud | repaint 455 px |
| `ckpt2` | `r0a-typed` | 0.1882 | 0.1104 | hud | repaint 154 px |
| `ckpt2` | `r0b-30` | 0.1852 | 0.1128 | hud | repaint 294 px |
| `ckpt2` | `r0c-70` | 0.1874 | 0.1090 | hud | repaint 326 px |
| `ckpt2` | `r1a-typed` | 0.1753 | 0.1075 | hud | repaint 13 px |
| `ckpt2` | `r1b-30` | 0.0000 | 0.9767 | no-hud | repaint 14184 px |
| `ckpt2` | `r1c-60` | 0.0000 | 0.9767 | no-hud | repaint 3 px |
| `ckpt2` | `r1d-100` | 0.0000 | 0.9767 | no-hud | same bytes as `r1c-60` |
| `ckpt2` | `r1e-cptyped` | 0.0000 | 0.9767 | no-hud | repaint 0 px |
| `ckpt2` | `r1f-cp50` | 0.1708 | 0.0000 | hud | repaint 14348 px |
| `ckpt2` | `r1g-cp80` | 0.1708 | 0.0000 | hud | repaint 0 px |
| `ckpt2` | `h0-pause` | 0.0049 | 0.0005 | no-hud | repaint 32177 px |
| `ckpt2` | `h1-after-a` | 0.1708 | 0.0000 | hud | repaint 32177 px |
| `acc1` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `acc1` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 21339 px |
| `acc1` | `02-mission` | 0.2071 | 0.0000 | hud | repaint 26093 px |
| `acc1` | `03-gameplay` | 0.2120 | 0.0000 | hud | repaint 45 px |
| `acc1` | `r0a-typed` | 0.2097 | 0.0000 | hud | repaint 28 px |
| `acc1` | `r0b-30` | 0.1926 | 0.0000 | hud | repaint 9 px |
| `acc1` | `r0c-70` | 0.2386 | 0.0000 | hud | repaint 580 px |
| `acc1` | `r1a-typed` | 0.2107 | 0.0000 | hud | repaint 584 px |
| `acc1` | `r1b-30` | 0.0000 | 0.0000 | no-hud | repaint 9591 px |
| `acc1` | `r1c-60` | 0.0000 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `acc1` | `r1d-100` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc1` | `r1e-cptyped` | 0.0000 | 0.1519 | no-hud | repaint 0 px |
| `acc1` | `r1f-cp50` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc1` | `r1g-cp80` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc1` | `h0-pause` | 0.0049 | 0.0005 | no-hud | repaint 3095 px |
| `acc1` | `h1-after-a` | 0.0000 | 0.0000 | no-hud | repaint 3095 px |
| `acc2` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `acc2` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 21216 px |
| `acc2` | `02-mission` | 0.2146 | 0.0000 | hud | repaint 21594 px |
| `acc2` | `03-gameplay` | 0.2173 | 0.0000 | hud | repaint 322 px |
| `acc2` | `r0a-typed` | 0.2181 | 0.0000 | hud | repaint 29 px |
| `acc2` | `r0b-30` | 0.2268 | 0.0000 | hud | repaint 18 px |
| `acc2` | `r0c-70` | 0.2181 | 0.0000 | hud | repaint 12 px |
| `acc2` | `r1a-typed` | 0.2240 | 0.0698 | hud | repaint 44 px |
| `acc2` | `r1b-30` | 0.0000 | 0.0000 | no-hud | repaint 3241 px |
| `acc2` | `r1c-60` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc2` | `r1d-100` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc2` | `r1e-cptyped` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc2` | `r1f-cp50` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc2` | `r1g-cp80` | 0.0000 | 0.0000 | no-hud | repaint 0 px |
| `acc2` | `h0-pause` | 0.0049 | 0.0005 | no-hud | repaint 3300 px |
| `acc2` | `h1-after-a` | 0.0000 | 0.0000 | no-hud | repaint 3300 px |
| `accD` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accD` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 23282 px |
| `accD` | `02-mission` | 0.2272 | 0.0000 | hud | repaint 23846 px |
| `accD` | `03-gameplay` | 0.2170 | 0.0000 | hud | repaint 330 px |
| `accD` | `r0a-typed` | 0.2182 | 0.0000 | hud | repaint 71 px |
| `accD` | `r0b-30` | 0.2262 | 0.0000 | hud | repaint 48 px |
| `accD` | `r0c-70` | 0.2186 | 0.0000 | hud | repaint 534 px |
| `accD` | `r1b-30` | 0.2160 | 0.0000 | hud | repaint 4042 px |
| `accD` | `r1c-60` | 0.2221 | 0.0000 | hud | repaint 38 px |
| `accD` | `r1d-100` | 0.2125 | 0.0000 | hud | repaint 63 px |
| `accD` | `r1e-cptyped` | 0.2210 | 0.0693 | hud | repaint 62 px |
| `accD` | `r1f-cp50` | 0.0063 | 0.1172 | no-hud | repaint 17084 px |
| `accD` | `r1g-cp80` | 0.0063 | 0.1172 | no-hud | same bytes as `r1f-cp50` |
| `accD` | `h0-pause` | 0.0063 | 0.1172 | no-hud | same bytes as `r1f-cp50` |
| `accD` | `h1-after-a` | 0.0063 | 0.1172 | no-hud | same bytes as `r1f-cp50` |
| `accE` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accE` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 23202 px |
| `accE` | `02-mission` | 0.2080 | 0.0000 | hud | repaint 22611 px |
| `accE` | `03-gameplay` | 0.2325 | 0.0000 | hud | repaint 8 px |
| `accE` | `r0a-typed` | 0.2372 | 0.0000 | hud | repaint 57 px |
| `accE` | `r0b-30` | 0.2323 | 0.0000 | hud | repaint 68 px |
| `accE` | `r0c-70` | 0.2290 | 0.0000 | hud | repaint 75 px |
| `accE` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 6832 px |
| `accE` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accE` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accE` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accE` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accE` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accE` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accE` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accF` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 20191 px |
| `accF` | `02-mission` | 0.2233 | 0.0000 | hud | repaint 20918 px |
| `accF` | `03-gameplay` | 0.2159 | 0.0000 | hud | repaint 1044 px |
| `accF` | `r0a-typed` | 0.2165 | 0.0000 | hud | repaint 627 px |
| `accF` | `r0b-30` | 0.2234 | 0.0000 | hud | repaint 5 px |
| `accF` | `r0c-70` | 0.2168 | 0.0000 | hud | repaint 30 px |
| `accF` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 7092 px |
| `accF` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accF` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accG` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 22957 px |
| `accG` | `02-mission` | 0.2122 | 0.0000 | hud | repaint 27787 px |
| `accG` | `03-gameplay` | 0.2112 | 0.0000 | hud | repaint 542 px |
| `accG` | `r0a-typed` | 0.2105 | 0.0000 | hud | repaint 27 px |
| `accG` | `r0b-30` | 0.1927 | 0.0000 | hud | repaint 24 px |
| `accG` | `r0c-70` | 0.2376 | 0.0000 | hud | repaint 159 px |
| `accG` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 9355 px |
| `accG` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accG` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accH` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 20420 px |
| `accH` | `02-mission` | 0.2128 | 0.0000 | hud | repaint 20881 px |
| `accH` | `03-gameplay` | 0.2214 | 0.0000 | hud | repaint 879 px |
| `accH` | `r0a-typed` | 0.2267 | 0.0000 | hud | repaint 492 px |
| `accH` | `r0b-30` | 0.2179 | 0.0000 | hud | repaint 26 px |
| `accH` | `r0c-70` | 0.1804 | 0.0000 | hud | repaint 5 px |
| `accH` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 7034 px |
| `accH` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accH` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accI` | `01-highlight` | 0.0272 | 0.1055 | no-hud | repaint 20685 px |
| `accI` | `02-mission` | 0.2125 | 0.0000 | hud | repaint 20862 px |
| `accI` | `03-gameplay` | 0.2195 | 0.0000 | hud | repaint 569 px |
| `accI` | `r0a-typed` | 0.2240 | 0.0000 | hud | repaint 304 px |
| `accI` | `r0b-30` | 0.2250 | 0.0000 | hud | repaint 215 px |
| `accI` | `r0c-70` | 0.2233 | 0.0000 | hud | repaint 35 px |
| `accI` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 7223 px |
| `accI` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accI` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accJ` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 21104 px |
| `accJ` | `02-mission` | 0.2138 | 0.0000 | hud | repaint 21612 px |
| `accJ` | `03-gameplay` | 0.1946 | 0.0000 | hud | repaint 2202 px |
| `accJ` | `r0a-typed` | 0.2265 | 0.0000 | hud | repaint 452 px |
| `accJ` | `r0b-30` | 0.2204 | 0.0000 | hud | repaint 492 px |
| `accJ` | `r0c-70` | 0.2235 | 0.0000 | hud | repaint 801 px |
| `accJ` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 7221 px |
| `accJ` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accJ` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accK` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accK` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 21145 px |
| `accK` | `02-mission` | 0.2144 | 0.0000 | hud | repaint 25616 px |
| `accK` | `03-gameplay` | 0.0049 | 0.0005 | no-hud | repaint 7780 px |
| `accK` | `r0a-typed` | 0.0049 | 0.0005 | no-hud | repaint 1302 px |
| `accK` | `r0b-30` | 0.0049 | 0.0005 | no-hud | repaint 3290 px |
| `accK` | `r0c-70` | 0.0049 | 0.0005 | no-hud | same bytes as `r0b-30` |
| `accK` | `r1b-30` | 0.0049 | 0.0005 | no-hud | same bytes as `r0a-typed` |
| `accK` | `r1c-60` | 0.0049 | 0.0005 | no-hud | same bytes as `r0a-typed` |
| `accK` | `r1d-100` | 0.0049 | 0.0005 | no-hud | same bytes as `r0a-typed` |
| `accK` | `r1e-cptyped` | 0.0049 | 0.0005 | no-hud | same bytes as `03-gameplay` |
| `accK` | `r1f-cp50` | 0.2069 | 0.0000 | hud | repaint 7951 px |
| `accK` | `r1g-cp80` | 0.2042 | 0.0000 | hud | repaint 2282 px |
| `accK` | `h0-pause` | 0.0049 | 0.0005 | no-hud | repaint 7298 px |
| `accK` | `h1-after-a` | 0.2166 | 0.0000 | hud | repaint 7039 px |
| `accL` | `00-title` | 0.0049 | 0.0668 | no-hud | first frame |
| `accL` | `01-highlight` | 0.0049 | 0.1055 | no-hud | repaint 20438 px |
| `accL` | `02-mission` | 0.2226 | 0.0000 | hud | repaint 20776 px |
| `accL` | `03-gameplay` | 0.2175 | 0.0000 | hud | repaint 369 px |
| `accL` | `r0a-typed` | 0.2181 | 0.0000 | hud | repaint 34 px |
| `accL` | `r0b-30` | 0.2273 | 0.0000 | hud | repaint 657 px |
| `accL` | `r0c-70` | 0.2193 | 0.0000 | hud | repaint 641 px |
| `accL` | `r1b-30` | 0.0363 | 0.0000 | no-hud | repaint 6955 px |
| `accL` | `r1c-60` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accL` | `r1d-100` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accL` | `r1e-cptyped` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accL` | `r1f-cp50` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accL` | `r1g-cp80` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accL` | `h0-pause` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |
| `accL` | `h1-after-a` | 0.0363 | 0.0000 | no-hud | same bytes as `r1b-30` |

| run | disc booted | md5 | the rewritten value the run watches for |
|---|---|---|---|
| `acc1` | `sg1-accept.iso` | `f6cf46383dfb06214fc947eb7f989e9e` | `ZZRULE17` |
| `acc2` | `sg1.iso` | `c6aa0a8cdcc11c975c12f40a9bbfe871` | none (the shipped disc) |
| `accD` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accE` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accF` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accG` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accH` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accI` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accJ` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accK` | `sg1-accept.iso` | `-` | none (the shipped disc) |
| `accL` | `sg1-accept.iso` | `-` | none (the shipped disc) |

| run | step | the rewritten text | copies in the guest | reading |
|---|---:|---|---:|---|
| `acc1` | 45 | `ZZRULE17` | absent | 0 copies of the text |
| `acc1` | 240 | `ZZRULE17` | absent | 0 copies of the text |

| run | step | vCPU | samples | distinct | in kernel |
|---|---:|---|---:|---:|---:|
| `ckpt2` | 37 | running | 6 | 6 | 0 |
| `ckpt2` | 44 | running | 6 | 6 | 0 |
| `ckpt2` | 72 | running | 6 | 6 | 0 |
| `ckpt2` | 146 | running | 6 | 5 | 3 |
| `ckpt2` | 238 | running | 6 | 3 | 5 |
| `ckpt2` | 245 | running | 6 | 5 | 2 |
| `acc1` | 37 | running | 6 | 6 | 0 |
| `acc1` | 44 | running | 6 | 5 | 0 |
| `acc1` | 73 | running | 6 | 6 | 0 |
| `acc1` | 147 | running | 6 | 6 | 0 |
| `acc1` | 239 | running | 6 | 6 | 1 |
| `acc1` | 247 | running | 6 | 6 | 0 |
| `acc2` | 37 | running | 6 | 6 | 1 |
| `acc2` | 44 | running | 6 | 6 | 0 |
| `acc2` | 72 | running | 6 | 6 | 0 |
| `acc2` | 146 | running | 6 | 6 | 0 |
| `acc2` | 238 | running | 6 | 6 | 2 |
| `acc2` | 245 | running | 6 | 5 | 0 |
| `accD` | 37 | running | 6 | 6 | 0 |
| `accD` | 44 | running | 6 | 6 | 1 |
| `accD` | 72 | running | 6 | 6 | 0 |
| `accD` | 76 | running | 6 | 6 | 1 |
| `accD` | 168 | debug | 6 | 1 | 0 |
| `accD` | 175 | debug | 6 | 1 | 0 |
| `accE` | 37 | running | 6 | 6 | 0 |
| `accE` | 44 | running | 6 | 5 | 0 |
| `accE` | 72 | running | 6 | 6 | 0 |
| `accE` | 76 | running | 6 | 2 | 6 |
| `accE` | 168 | running | 6 | 2 | 6 |
| `accE` | 175 | running | 6 | 2 | 6 |
| `accF` | 37 | running | 6 | 5 | 0 |
| `accF` | 44 | running | 6 | 6 | 0 |
| `accF` | 72 | running | 6 | 6 | 0 |
| `accF` | 76 | running | 6 | 2 | 6 |
| `accF` | 168 | running | 6 | 2 | 6 |
| `accF` | 175 | running | 6 | 3 | 6 |
| `accG` | 37 | running | 6 | 6 | 0 |
| `accG` | 44 | running | 6 | 6 | 0 |
| `accG` | 72 | running | 6 | 6 | 0 |
| `accG` | 76 | running | 6 | 2 | 6 |
| `accG` | 168 | running | 6 | 2 | 6 |
| `accG` | 175 | running | 6 | 2 | 6 |
| `accH` | 37 | running | 6 | 6 | 0 |
| `accH` | 44 | running | 6 | 6 | 0 |
| `accH` | 72 | running | 6 | 6 | 0 |
| `accH` | 76 | running | 6 | 2 | 6 |
| `accH` | 168 | running | 6 | 2 | 6 |
| `accH` | 175 | running | 6 | 3 | 6 |
| `accI` | 37 | running | 6 | 6 | 1 |
| `accI` | 44 | running | 6 | 6 | 0 |
| `accI` | 72 | running | 6 | 6 | 0 |
| `accI` | 76 | running | 6 | 2 | 6 |
| `accI` | 168 | running | 6 | 2 | 6 |
| `accI` | 175 | running | 6 | 2 | 6 |
| `accJ` | 37 | running | 6 | 6 | 2 |
| `accJ` | 44 | running | 6 | 6 | 2 |
| `accJ` | 72 | running | 6 | 5 | 0 |
| `accJ` | 76 | running | 6 | 2 | 6 |
| `accJ` | 168 | running | 6 | 2 | 6 |
| `accJ` | 175 | running | 6 | 2 | 6 |
| `accK` | 37 | running | 6 | 6 | 0 |
| `accK` | 44 | running | 6 | 6 | 0 |
| `accK` | 72 | running | 6 | 6 | 0 |
| `accK` | 76 | running | 6 | 6 | 0 |
| `accK` | 168 | running | 6 | 6 | 0 |
| `accK` | 175 | running | 6 | 6 | 1 |
| `accL` | 37 | running | 6 | 6 | 0 |
| `accL` | 44 | running | 6 | 6 | 0 |
| `accL` | 72 | running | 6 | 5 | 0 |
| `accL` | 76 | running | 6 | 2 | 6 |
| `accL` | 168 | running | 6 | 3 | 6 |
| `accL` | 175 | running | 6 | 2 | 6 |
<!-- /generated:checkpoint-load -->

## Where the loader looks (2026-11-14)

The open question this page left was whether the nine shipped files resolve at all: a console command types a bare
name, so the path has to be built by the loader. It is built, and the build is readable in `0x00134d40` with no boot.
`tools/save-path-compose.py` (`make save-path-compose`, `inventory/save_path_compose.csv`) reads the same chain back at
every address it quotes and holds this page to it.

**The path is three joins.** `FUN_0001b260(L"defaultdevice")` makes the device segment (sites `0x00134dc5` and
`0x00134e2b`), `FUN_001be450(out, <device>, <profile>)` joins the device to a profile, and `FUN_00036c90(buf, L"%s%s",
<prefix>, name)` appends the name the console typed. The profile is the literal `L"Auto"` (`0x004dc798`) when the name
starts with `TRAVEL_` (`wcsnicmp` at `0x00134dab`), otherwise the `FString` at `+0x4c` of the object at `+0xf4c` --
the active profile.

**The device segment contributes no characters.** `FUN_001be350` compares its argument against the literal at
`0x00508cd4` (`wcsicmp` `FUN_00036d00`, site `0x001be389`) and, on a match, asks the file manager -- the singleton at
`[0x005bf514]`, its vtable's slot `+0x38` -- for the device path, then appends `\`, `L"Profiles"` (`0x00515650`) and
another `\`. That slot is `0x00034210`: **33 bytes, whose whole body constructs the empty string from the literal at
`0x004c85ac`** and returns its argument. Every other device name takes the helper's else arm and yields an empty
prefix outright. So the prefix the loader composes is `\Profiles\<profile>\` -- rootless, and the device name itself
never reaches the string.

**That is the whole save module's root, not the loader's quirk.** The table below lists all **26** sites in the image
that push or store the `defaultdevice` literal: the loader, the deleter beside it, the writer's region, and the whole
profile family at `0x001be7xx`-`0x001bfdxx` (`FUN_001be720`, `FUN_001be520` and their neighbours). One getter that
answers `""` therefore puts every save and profile path in the build one segment short of the disc's tree.

**The disc's tree is the same tail, one directory deeper.** All twelve save/profile files sit under
`System/Profiles/<profile>/` -- `DefaultProfile`, `sean` and `lbcddnyzq` -- and the loader composes
`\Profiles\<profile>\<name>`: identical in the profile and the file name, one `System\` short. Neither the image nor
the ini supplies that segment. `DefaultProfile` appears in **no** wide literal at all, `Profiles` in two (one of them
the helper's own), the only save-directory literal in the build is `..\Saves\` (`0x00523374`, one reference), and the
three shipped inis say `[Core.System] SavePath=..\Save` -- a directory that exists in the dump under neither spelling.

**What that does and does not settle.** If the file manager's base directory is the game's `System\` directory, the
composed path lands on the shipped file exactly and the load gets far enough to fail inside the level -- which is what
a guest that ends on the kernel's `Please insert an Xbox disc...` prompt rather than in a menu looks like. If the base
is the device root, no file has ever existed at the composed path and the loader takes its own `FAILED` branch
(`0x00508d88`) without touching a level. The two are distinguishable only by the path the loader logs
(`[VL:LOADGAME]: Loading save game: %s`, `0x00508f10`), which no frame carries. The cheap next read is the base
directory itself: the `System\` literal at `0x004c9790` is stored at `0x00149603`, inside no committed function -- the
setter that would answer this is the one piece of the chain still unread.

<!-- generated:save-path -->
**The chain, read out of the image.** `0x001be350` is the helper the loader calls with the device name; the device it asks for is the file manager's, and that getter answers the empty string.

| step | address | what it is |
|---|---|---|
| singleton | `0x005c1a0c` | file manager, `[0x005bf514]` -> vtable `0x004d2fd0`, slot `+0x38` |
| device_getter | `0x00034210` | 33 bytes; constructs the empty literal at `0x004c85ac` |
| helper | `0x001be350` | device name -> `<device>\Profiles\`; compares at `0x00036d00` |
| join | `0x001be450` | `<helper> + profile + \`, called twice from the loader `0x00134d40` |

**The literals the composition is made of**, each read back at its address:

| literal | address | read back |
|---|---|---|
| `defaultdevice` | `0x00508cd4` | ok "defaultdevice" |
| `Profiles` | `0x00515650` | ok "Profiles" |
| `separator` | `0x004c8b94` | ok "\\" |
| `Auto` | `0x004dc798` | ok "Auto" |
| `TRAVEL_` | `0x00508f5c` | ok "TRAVEL_" |
| `join` | `0x004d491c` | ok "%s%s" |
| `empty` | `0x004c85ac` | ok "" |

**The device name**, at every site that pushes or stores it:

| site | kind | where |
|---|---|---|
| `0x0013482d` | push | `FUN_001347d0` |
| `0x00134dc6` | push | `FUN_00134d40` |
| `0x00134e2c` | push | `FUN_00134d40` |
| `0x001363d4` | push | `FUN_001363a0` |
| `0x0013640d` | mov | `FUN_001363a0` |
| `0x00136770` | push | `FUN_00136740` |
| `0x001367ab` | mov | `FUN_00136740` |
| `0x0013874b` | push | no committed function spans it |
| `0x001387b1` | push | no committed function spans it |
| `0x00139c40` | push | `Engine_UnGame` |
| `0x001be384` | push | `FUN_001be350` |
| `0x001be75c` | push | `FUN_001be720` |
| `0x001be80c` | push | `FUN_001be7d0` |
| `0x001beaab` | push | `FUN_001bea60` |
| `0x001beae6` | mov | `FUN_001bea60` |
| `0x001bec9d` | push | `FUN_001bebb0` |
| `0x001befbd` | push | `FUN_001bef40` |
| `0x001beff8` | mov | `FUN_001bef40` |
| `0x001bf131` | push | `FUN_001bf0b0` |
| `0x001bf16c` | mov | `FUN_001bf0b0` |
| `0x001bf67c` | push | `FUN_001bf660` |
| `0x001bf6ba` | mov | `FUN_001bf660` |
| `0x001bfbce` | push | `FUN_001bf7b0` |
| `0x001bfc0b` | mov | `FUN_001bf7b0` |
| `0x001bfd4f` | push | `FUN_001bfd00` |
| `0x001bfd8a` | mov | `FUN_001bfd00` |

**What the loader composes against what the disc holds** (`\Profiles\<profile>\<name>`):

| file | on the disc | bytes | loader composes |
|---|---|---|---|
| `lbcddnyzq.sgp` | `System/Profiles/lbcddnyzq/lbcddnyzq.sgp` | 347 | `\Profiles\lbcddnyzq\lbcddnyzq.sgp` |
| `sean.sgp` | `System/Profiles/sean/sean.sgp` | 347 | `\Profiles\sean\sean.sgp` |
| `C_M02A_Drillsite.sgs` | `System/Profiles/DefaultProfile/C_M02A_Drillsite.sgs` | 44927 | `\Profiles\DefaultProfile\C_M02A_Drillsite.sgs` |
| `C_M02A_Firstsymbol.sgs` | `System/Profiles/DefaultProfile/C_M02A_Firstsymbol.sgs` | 42291 | `\Profiles\DefaultProfile\C_M02A_Firstsymbol.sgs` |
| `C_M02B_Secondpositioningdevice.sgs` | `System/Profiles/DefaultProfile/C_M02B_Secondpositioningdevice.sgs` | 38643 | `\Profiles\DefaultProfile\C_M02B_Secondpositioningdevice.sgs` |
| `C_M02B_Secondsymbol.sgs` | `System/Profiles/DefaultProfile/C_M02B_Secondsymbol.sgs` | 39247 | `\Profiles\DefaultProfile\C_M02B_Secondsymbol.sgs` |
| `C_M02C_TeopalPyramid.sgs` | `System/Profiles/DefaultProfile/C_M02C_TeopalPyramid.sgs` | 47410 | `\Profiles\DefaultProfile\C_M02C_TeopalPyramid.sgs` |
| `C_M04a_VanatagePoint2.sgs` | `System/Profiles/DefaultProfile/C_M04a_VanatagePoint2.sgs` | 42256 | `\Profiles\DefaultProfile\C_M04a_VanatagePoint2.sgs` |
| `C_M04b_Ruins approach.sgs` | `System/Profiles/DefaultProfile/C_M04b_Ruins approach.sgs` | 30965 | `\Profiles\DefaultProfile\C_M04b_Ruins approach.sgs` |
| `C_M10B_EnteringtheDepot..sgs` | `System/Profiles/DefaultProfile/C_M10B_EnteringtheDepot..sgs` | 47813 | `\Profiles\DefaultProfile\C_M10B_EnteringtheDepot..sgs` |
| `C_M12A_Mission 12 - Checkpoint 1.sgs` | `System/Profiles/DefaultProfile/C_M12A_Mission 12 - Checkpoint 1.sgs` | 57154 | `\Profiles\DefaultProfile\C_M12A_Mission 12 - Checkpoint 1.sgs` |
| `DefaultProfile.sgp` | `System/Profiles/DefaultProfile/DefaultProfile.sgp` | 8902 | `\Profiles\DefaultProfile\DefaultProfile.sgp` |

**The profiles the disc carries** -- the loader's middle segment:

| profile | on the disc | loader composes |
|---|---|---|
| `DefaultProfile` | `System/Profiles/DefaultProfile` | `\Profiles\DefaultProfile\` |
| `lbcddnyzq` | `System/Profiles/lbcddnyzq` | `\Profiles\lbcddnyzq\` |
| `sean` | `System/Profiles/sean` | `\Profiles\sean\` |

**Save-directory vocabulary.** The ini's configured save directory, the directories that exist, and how often each word appears in the image's wide strings:

| ini | SavePath | resolves to |
|---|---|---|
| `Default.ini` | `..\Save` | `[Core.System] SavePath` -> `Save`: not on the disc |
| `UW.ini` | `../Save` | `[Core.System] SavePath` -> `Save`: not on the disc |
| `UnrealEngine2.ini` | `..\Save` | `[Core.System] SavePath` -> `Save`: not on the disc |
| question | count | detail |
|---|---|---|
| save | 0 | directories named Save/Saves: none |
| word | wide literals | where |
|---|---|---|
| `Profiles` | 2 | wide literals containing it: 0x004ffef0, 0x00515650 |
| `DefaultProfile` | 0 | wide literals containing it: none |
| `Saves` | 1 | wide literals containing it: 0x00523374 |
| `System\` | 4 | wide literals containing it: 0x004c9790, 0x004d0ff8, 0x004eab18, 0x004eab98 |
| `\System` | 4 | wide literals containing it: 0x004c8ccc, 0x004d0ff8, 0x004eab18, 0x004eab98 |
| `backslash` | 45 | of 5920 wide literals of 4+ characters carry a `\` |
<!-- /generated:save-path -->

## What the build's own path strings name (2026-11-14)

The section above ends by naming one address as the next read -- the `System\\` literal at `0x004c9790`, "stored at
`0x00149603`, inside no committed function". That address is a byte late, the isolation is not there, and the question
it was meant to answer has no answer of that shape: the file manager the save chain asks has no base directory at all.

**`0x004c9790` is pushed from eight sites, and every one is inside a mapped function** -- `0x0001d221`
(`FUN_0001d090`), `0x00027382` (`FFileManagerArc_FromArchivePath`), `0x000c09c0` (`Engine_UExportCacheCommandlet`), `0x000f22e8` and
`0x000f247e` (`Core_UnClass`), `0x00149602` (`execGetMapName`, `0x00149460` plus 2,223 bytes), `0x00149ec6`
(`FUN_00149d20`) and `0x002fe75e` (`FUN_002fe5f0`). It is the prefix a map or package name takes when the file has to
be found under the game's `System\\` directory: a caller-side convention, not a directory the loader inherits.

**The object the save chain asks is an error file manager.** The slot census
(`inventory/file_manager_vtable.csv`) reads `[0x005bf514]` -> `0x005c1a0c` -> vtable `0x004d2fd0`: **25 slots**, the
run ending at the zero dword at `+0x64`, where the class's own wide-string pool begins. Sixteen of the 25 bodies are
eight bytes or shorter -- `ret 4`, `xor eax,eax; ret N`, `mov eax,1; ret` -- and two of the three that do work are
named by the map itself: `FFileManagerError_CreateFileReader` (`+0x04`) and `FFileManagerError_CreateFileWriter`
(`+0x08`), whose bodies log `Called FFileManagerError::CreateFileReader` and answer 0. Slot `+0x0c` is six bytes
answering `-1`, and the config loader takes that negative branch: `0x0028a13` calls `[edx+0x0c]` on the same singleton
and `0x0028a18` jumps away on it, which is why a `Tweak_` ini is never found.

**No slot answers a directory, and the one path-shaped slot returns its argument unchanged.** `+0x38`
(`0x00034210`, 33 bytes) constructs the empty string (#514). `+0x3c` (`0x00034240`, 531 bytes) tests its argument for
`L':'` and for a leading `L'\'` or `L'/'` and, on a hit, constructs the FString as it stands through `FUN_0001b260`
-- which is an FString constructor and nothing else. The `+0x38` getter is consulted only on the else arm, for a path
that is *not* rooted, and there it strips a `..\\`, `../`, `.\\`, `./` prefix. The loader composes
`\\Profiles\\<profile>\\<name>`, which starts with a separator, so it takes the verbatim arm: the composed string
reaches the package loader (`0x00073660` -> `Core_UnObj` with flags `0x1088`) exactly as composed, and there is no
base directory anywhere in that chain.

**The one absolute directory the build hard-codes is `D:\\System\\`** (`0x004d0ff8`, one site, `0x00288fb` inside
`0x00287d0`): a `Tweak_<name>` ini becomes `D:\\System\\<name>` with the underscores rewritten as separators (`0x5f`
-> `0x5c`), and `D:\\default.xbe` (`0x004d1144`) sits beside it. Every *relative* path the build composes
(`..\\System\\LIPSincData\\Controllers\\`, `..\\Saves\\`, `..\\Movies\\`) assumes the process runs with `System\\` as
its working directory -- precisely the segment the composed `\\Profiles\\` lacks.

**Two literals qualify the picture rather than contradict it.** The bare word `System` (`0x004d0e90`) is the
FName the class table is full of and carries 496 sites, so it is vocabulary rather than a path. And `Z:\\System`
(`0x004c8ccc`, four sites, all inside `0x0001a3b0`) belongs to the *other* file-manager class: `0x0001a3b0` is the
constructor that installs vtable `0x004c8db8` -- the table whose `+0x04` is a 1,082-byte `CreateFileReader` rather
than a stub. So the build does carry a real file manager; the save chain simply does not ask it.

**What that settles, and the next read.** The base-directory branch of the question closes negative: nothing prepends
`System\\`, so "the base is the game's `System\\`" is refuted and the loader's path is rootless wherever it goes. What
remains is whether the package loader itself resolves a root-relative name; that answer lives in the reader behind
`0x00073660`, one read away, and it is the next measurement rather than another boot.

    python3 tools/path-literals.py --xbe $DUMP/default.xbe -o inventory/path_literals.csv
    python3 tools/path-literals.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/path-literals.py --check       # 27 assertions, no dump

<!-- generated:path-literals -->
**The sweep.** 137 path-shaped wide literals in the image's data sections, 117 of them named by at least one instruction -- 801 sites in all, plus the 20 no instruction names.

**Every literal that names a save, profile or system directory**, with the instructions that carry it (at most six addresses per literal, at most four containing functions):

| literal | address | sites | at | in |
|---|---|---|---|---|
| `Z:\System` | `0x004c8ccc` | 4 | 0x0001a6d1 0x0001a6e6 0x0001a708 0x0001a713 | FUN_0001a3b0 |
| `System\` | `0x004c9790` | 8 | 0x0001d221 0x00027382 0x000c09c0 0x000f22e8 0x000f247e 0x00149602 | FUN_0001d090 FFileManagerArc_FromArchivePath UExportCacheCommandlet_Main UCacheManager_ScanDirectories |
| `System` | `0x004d0e90` | 496 | 0x00026efe 0x00029f9c 0x000313d0 0x00033d70 0x000349c0 0x000356d0 | FFileManagerArc_ToArchivePath no committed function XboxAudio_XboxAudioSubsystem XboxAudio_XHVVoiceSubsystem |
| `System/` | `0x004d0ea0` | 1 | 0x000273c3 | FFileManagerArc_FromArchivePath |
| `D:\System\` | `0x004d0ff8` | 1 | 0x000288fb | FConfigCacheIni_Find |
| `..\System\LIPSincData\Controllers\` | `0x004eab18` | 4 | 0x000ba371 0x000ba3af 0x000ba880 0x000ba8b9 | LIPSincInitGame LIPSincInitLevel |
| `..\System\LIPSincData\Controllers\*.lad` | `0x004eab98` | 1 | 0x000ba2ef | LIPSincInitGame |
| `../System/` | `0x004f8298` | 1 | 0x000ed2ed | FCacheFileManager_GetCacheDirectory |
| `defaultdevice` | `0x00508cd4` | 26 | 0x0013482c 0x00134dc5 0x00134e2b 0x001363d3 0x0013640c 0x0013676f | FUN_001347d0 FUN_00134d40 FUN_001363a0 FUN_00136740 |
| `Profiles` | `0x00515650` | 1 | 0x001be3bf | FUN_001be350 |
| `..\Saves\` | `0x00523374` | 1 | 0x002989f9 | AGameInfo_execDeletePackage |

**The file-manager table the save module's singleton carries** (`[0x005bf514]` -> `0x005c1a0c` -> table `0x004d2fd0`): every slot, and the wide literals its body names.

| slot | target | name | size | literals |
|---|---|---|---|---|
| `0x00` | `0x00031e70` | FUN_00031e70 | 3 | - |
| `0x04` | `0x000341a0` | FFileManagerError_CreateFileReader | 24 | `Called FFileManagerError::CreateFileReader` |
| `0x08` | `0x000341c0` | FFileManagerError_CreateFileWriter | 24 | `Called FFileManagerError::CreateFileWriter` |
| `0x0c` | `0x000341e0` | UMeshInstance_MatchRefBone | 6 | - |
| `0x10` | `0x00018bc0` | FUN_00018bc0 | 5 | - |
| `0x14` | `0x00018b70` | FUN_00018b70 | 5 | - |
| `0x18` | `0x000341f0` | FUN_000341f0 | 8 | - |
| `0x1c` | `0x00167f40` | FUN_00167f40 | 5 | - |
| `0x20` | `0x00034200` | NullRenderDevice_member_0xb8_vt24 | 7 | - |
| `0x24` | `0x00018b70` | FUN_00018b70 | 5 | - |
| `0x28` | `0x00018bb0` | FUN_00018bb0 | 5 | - |
| `0x2c` | `0x00018bc0` | FUN_00018bc0 | 5 | - |
| `0x30` | `0x00034570` | FUN_00034570 | 22 | - |
| `0x34` | `0x00018b70` | FUN_00018b70 | 5 | - |
| `0x38` | `0x00034210` | FUN_00034210 | 33 | - |
| `0x3c` | `0x00034240` | FFileManager_ExpandPath | 531 | `..\`, `../` |
| `0x40` | `0x00018bb0` | FUN_00018bb0 | 5 | - |
| `0x44` | `0x00018b60` | FFileManager_CalcHomeDir | 5 | - |
| `0x48` | `0x00018b70` | FUN_00018b70 | 5 | - |
| `0x4c` | `0x002783d0` | FUN_002783d0 | 6 | - |
| `0x50` | `0x00018b80` | FFileManager_GetFileLastModTime | 5 | - |
| `0x54` | `0x00018b90` | FUN_00018b90 | 22 | - |
| `0x58` | `0x00018bb0` | FUN_00018bb0 | 5 | - |
| `0x5c` | `0x00018bc0` | FUN_00018bc0 | 5 | - |
| `0x60` | `0x00018bd0` | FUN_00018bd0 | 5 | - |
<!-- /generated:path-literals -->

## What the file-manager table is asked for (2026-11-14)

The census above answers what the table *says*. This one answers what the image *asks it for*: `tools/fmgr-dispatch.py`
walks every `call DWORD PTR [reg+disp]` in the image and keeps the sites whose receiver is that object -- one link
back for `mov edx,[ecx]` immediately followed by the call, two for the `mov ecx,ds:0x5bf514; mov edx,[ecx]` pair --
and stops a walk at any call, jump or return between the two ends rather than guessing through it.

**157 sites reach the object, and they spread over 17 of the 25 slots.** Eight slots are called from nowhere at all
(`+0x20`, `+0x24`, `+0x40`, `+0x44`, `+0x50`, `+0x58`, `+0x5c`, `+0x60`). The busiest are `+0x0c` (28 sites, a body
that answers `-1`), `+0x30` (28, the only 22-byte body that does work), `+0x04` (**20 sites, the `CreateFileReader`
stub**) and `+0x10` (19, a body answering 0).

**120 of the 157 sites land on a body that answers a constant.** Summed over the slots whose whole body is one of
`ret N`, `xor eax,eax; ret N`, `or eax,-1; ret 4` or `mov eax,1; ret`: the reader (20) and writer (10) stubs that log
and answer 0, `+0x0c` (28) answering `-1`, `+0x10` (19) answering 0, `+0x28` (15), `+0x1c` (8), `+0x14` (7), `+0x18`
(4), `+0x34` (4), `+0x2c` (2) and one each at `+0x00`, `+0x48` and `+0x4c`. The 37 that reach real code are `+0x30`
(28), `+0x54` (5), `+0x38` (3, the device getter) and `+0x3c` (1).

**The save module is one of the 20.** `0x0013499b`, inside `UGameEngine_InitSpecial` of the `0x00134xxx` save/profile family,
dispatches slot `+0x04` -- the body that logs `Called FFileManagerError::CreateFileReader` and answers 0. So the
module does ask for a reader, and what it gets back is NULL whenever this object is the live one.

**The resolver slot is called exactly once, and not by the save chain.** `+0x3c` (`0x00034240`) has one site,
`0x002931dd` in `FUN_00293100`; the loader's composed path never passes through it -- it goes to `Core_UnObj`
(`0x00073660`), whose own sites are `+0x10` and `+0x1c`. So #515's statement that a root-relative path is returned
verbatim by that slot is true of the slot and irrelevant to this chain: nothing normalises the loader's path.

**Which object is live is the question this leaves.** The `.data` initializer at `[0x005bf514]` is `0x005c1a0c`, an
object whose first dword is the error table. The only store into that global in the whole `.text` is at `0x00169e3`
-- four instructions before the same function logs `Starting Engine` (`0x004d1124`, pushed at `0x00169f1`) -- and it
writes `ecx`, which came from `lea ecx,[ebp-0xb0]` at `0x00169d2`. That is an address in the calling function's own
frame, not a heap object, so what the build installs there is decided by that local's constructor; no instruction in
the image stores the error table's address as an immediate. Which file manager the engine actually holds is therefore
the next read, and it is a store census of one local, not another boot.

    python3 tools/fmgr-dispatch.py --xbe $DUMP/default.xbe -o inventory/fmgr_dispatch.csv
    python3 tools/fmgr-dispatch.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/fmgr-dispatch.py --check       # 16 assertions, no dump

<!-- generated:fmgr-dispatch -->
**The dispatch census.** 157 virtual calls reach the file-manager object through its own vtable (`ds:0x005bf514`), spread over 17 of the table's 25 slots. The busiest are `+0x0c` (28 sites), `+0x30` (28 sites), `+0x04` (20 sites), `+0x10` (19 sites).

**Per slot: what the entry answers, and how many sites call it.**

| slot | target | name | size | answers | sites | at | in |
|---|---|---|---|---|---|---|---|
| `0x00` | `0x00031e70` | FUN_00031e70 | 3 | `ret    0x4` | 1 | 0x0005aa87 | Core_UnMisc |
| `0x04` | `0x000341a0` | FFileManagerError_CreateFileReader | 24 | `logs "Called FFileManagerError::CreateFileReader"` | 20 | 0x000121df 0x000167e1 0x0001c01b 0x00051ff5 0x00052965 0x0005967f | FUN_00012110 Core_UnObjBas no committed function LinkerLoadGame_vt31 |
| `0x08` | `0x000341c0` | FFileManagerError_CreateFileWriter | 24 | `logs "Called FFileManagerError::CreateFileWriter"` | 10 | 0x00053298 0x00057106 0x0005a49d 0x0005a938 0x00072ac6 0x0008070e | FUN_00053190 no committed function appFindPackageFile UObject_StaticExec |
| `0x0c` | `0x000341e0` | UMeshInstance_MatchRefBone | 6 | `or     eax,0xffffffff ret    0x4` | 28 | 0x00028a13 0x0002e2db 0x0004e099 0x000572a6 0x0005a113 0x0005a38a | FConfigCacheIni_Find XboxAudio_XboxAudioSubsystem UObject_execGetPerObjectNames appCreateTempFilename |
| `0x10` | `0x00018bc0` | FUN_00018bc0 | 5 | `xor    eax,eax ret    0xc` | 19 | 0x00029eae 0x0005abce 0x0006f36f 0x0006f45e 0x0007095f 0x00070a4f | no committed function Core_UnMisc Core_UnObj Core_UnObjBas |
| `0x14` | `0x00018b70` | FUN_00018b70 | 5 | `xor    eax,eax ret    0x4` | 7 | 0x0003529d 0x000352ed 0x00035555 0x000355c2 0x000c0d55 0x000ee343 | Core_UExporter Engine_UExportCacheCommandlet FCacheFile_SaveData UStreamInterface_CreateStream |
| `0x18` | `0x000341f0` | FUN_000341f0 | 8 | `mov    eax,0x1 ret    0x1c` | 4 | 0x0011d28d 0x0011f38f 0x002d6615 0x002d6ab6 | UDemoRecDriver_TickDispatch UDownload_DownloadDone UDecompressCommandlet_Main UCompressCommandlet_Main |
| `0x1c` | `0x00167f40` | FUN_00167f40 | 5 | `xor    eax,eax ret    0x14` | 8 | 0x0006f446 0x00070a35 0x00080232 0x000806eb 0x0011f352 0x0011f4bf | Core_UnObj Core_UnObjBas AFileLog_FinishLog AFileLog_execOpenLog |
| `0x20` | `0x00034200` | NullRenderDevice_member_0xb8_vt24 | 7 | `xor    eax,eax xor    edx,edx ret    0x4` | 0 | - | - |
| `0x24` | `0x00018b70` | FUN_00018b70 | 5 | `xor    eax,eax ret    0x4` | 0 | - | - |
| `0x28` | `0x00018bb0` | FUN_00018bb0 | 5 | `xor    eax,eax ret    0x8` | 15 | 0x000803bf 0x000fa64e 0x0011eab7 0x00138a5c 0x0015efda 0x0015fc5a | AFileLog_execOpenLog Engine_UnCamera UDownload_ReceiveData FUN_00138680 |
| `0x2c` | `0x00018bc0` | FUN_00018bc0 | 5 | `xor    eax,eax ret    0xc` | 2 | 0x001be975 0x002932a5 | FUN_001be920 UStreamInterface_execRemoveDirectory |
| `0x30` | `0x00034570` | FUN_00034570 | 22 | `push   ecx mov    eax,DWORD PTR [esp+0x8] xor    ecx,ecx` | 28 | 0x0005a6ed 0x00068c23 0x00068fe4 0x0007f32d 0x0007f34b 0x000b1268 | appFindPackageFile UObject_CacheDrivers USystem_Exec KCreateAssetDB |
| `0x34` | `0x00018b70` | FUN_00018b70 | 5 | `xor    eax,eax ret    0x4` | 4 | 0x0029304d 0x002930b6 0x002933de 0x00293401 | UStreamInterface_execGetBaseDirectory UStreamInterface_execValidDirectory |
| `0x38` | `0x00034210` | FUN_00034210 | 33 | `push   ecx push   esi mov    esi,DWORD PTR [esp+0xc]` | 3 | 0x001be3a7 0x00293039 0x00293061 | FUN_001be350 UStreamInterface_execGetBaseDirectory |
| `0x3c` | `0x00034240` | FFileManager_ExpandPath | 531 | `push   0xffffffff push   0x3f4bb9 mov    eax,fs:0x0` | 1 | 0x002931dd | UStreamInterface_execCreateDirectory |
| `0x40` | `0x00018bb0` | FUN_00018bb0 | 5 | `xor    eax,eax ret    0x8` | 0 | - | - |
| `0x44` | `0x00018b60` | - | - | `jmp    0x7e800` | 0 | - | - |
| `0x48` | `0x00018b70` | FUN_00018b70 | 5 | `xor    eax,eax ret    0x4` | 1 | 0x00294810 | UStreamInterface_execGetDriveLetters |
| `0x4c` | `0x002783d0` | FUN_002783d0 | 6 | `mov    eax,0x1 ret` | 1 | 0x0029270c | UStreamBase_execIsCaseSensitive |
| `0x50` | `0x00018b80` | - | - | `xor    eax,eax ret    0x1c` | 0 | - | - |
| `0x54` | `0x00018b90` | FUN_00018b90 | 22 | `mov    edx,DWORD PTR [esp+0x4] mov    eax,DWORD PTR [ecx] push   edx` | 5 | 0x001be306 0x001be318 0x001bea11 0x001bf889 0x001bfaf2 | no committed function FUN_001be9c0 FUN_001bf7b0 |
| `0x58` | `0x00018bb0` | FUN_00018bb0 | 5 | `xor    eax,eax ret    0x8` | 0 | - | - |
| `0x5c` | `0x00018bc0` | FUN_00018bc0 | 5 | `xor    eax,eax ret    0xc` | 0 | - | - |
| `0x60` | `0x00018bd0` | FUN_00018bd0 | 5 | `xor    eax,eax ret    0x10` | 0 | - | - |
<!-- /generated:fmgr-dispatch -->

## Which object the file manager's global actually holds (2026-11-14)

The table above is `FFileManagerError`'s, and the question both earlier censuses leave is whether the build ever runs a
different file manager. `tools/fmgr-live-object.py` answers it from the identity of the singleton and from the
instructions that write the pointer, not from the `.data` initializer.

**The global is one of six.** `0x005bf500`..`0x005bf514` hold pointers into a single run of statics at
`0x005c1a08`..`0x005c1a1c`, four bytes apart: each object is one dword, its vtable, so none of them carries state. The
file manager's object is `0x005c1a0c`; the neighbour at `-4` is the allocator's, whose table's first slot is
`FMallocError_Malloc`. A row of memberless statics is a row of *fallback* implementations, not of subsystems the engine
built.

**Nothing in the image constructs one of them.** No instruction names any of the six tables as an immediate (the
`table .text` column is 0 on every row), so all six exist only as statics: a class whose constructor ran would store its
own table's address in code.

**The pointer is named by 194 reads and two writes, and only the first of them installs nothing.** This counts accesses,
not calls: the dispatch census above counts 157 virtual calls through the object. One write is `0x00169e3` in `Core_UnObjBas`,
four instructions before the same function logs `Starting Engine`: it stores `lea ecx,[ebp-0xb0]`, a frame dword whose
only other reference inside that 18,359-byte function is a zero store at `0x0012927`, so the pointer's target has no
table and cannot answer a dispatch. The other is `0x0005a9b2` in `Core_UnMisc` (`0x0005a990`), which stores
`[esp+0x28]` -- its own incoming argument -- so there the value is whatever that function's caller passed.

**What the two writers mean, corrected by the caller census below.** `0x00169e3`'s value is a frame dword whose only
other reference inside its function is a zero store, so it installs no built object. `0x0005a9b2`'s value comes from
`Core_UnMisc`'s caller, and there is exactly one: `0x00012b7d` in `Core_UnObjBas`. The argument is the caller's own
local -- `[ebp-0x954]`, pushed at `0x12b4c` -- and the same call re-points three of the neighbouring globals from its
other arguments, so the initialiser installs a *set* of pointers and the file manager's is the one that lives on the
stack. The `origin` column in the generated table follows that step row by row. Which class the frame object is, is the
next read.

    python3 tools/fmgr-live-object.py --xbe $DUMP/default.xbe -o inventory/fmgr_singletons.csv
    python3 tools/fmgr-live-object.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/fmgr-live-object.py --check       # 25 assertions, no dump

<!-- generated:fmgr-live-object -->
**The file-manager pointer is one of 6 consecutive globals.** `0x005bf500`..`0x005bf514` hold pointers into the same run of statics, 4 bytes apart -- one dword per object, the vtable, so none of them carries state and none of them is a subsystem object the engine built. The table behind `[0x005bf514]` names `FUN_00031e70 FFileManagerError_CreateFileReader FFileManagerError_CreateFileWriter`; the global beside it at -4 names `FMallocError_Malloc FMallocError_Realloc FMallocError_Free`.

**No instruction in the image names any of these 6 tables as an immediate** (the `table .text` column is 0 on every row), so nothing constructs one of these objects: they exist only as statics, and the dispatch census that reads this table describes the fallback implementation rather than a file layer the build assembled.

**Per global: the object it holds, its vtable, and every instruction that names it.**

| global | object | gap | vtable | names | table .text | table other | sites | reads | writes | value | source | slot | origin |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `0x005bf500` | `0x005c1a14` | 4 | `0x004d2e3c` | FUN_000ea7f0 UNullRenderDevice_StaticConstructor | 0 | 1 | 0x0001136d 0x000113a3 0x00011d80 0x00012410 0x00012420 0x00012431 | 1518 | 1 | `0x0005aa58 ecx` | `0x0005aa58 incoming` | - | 0x0005aa58 arg4 0x005bf3ec in appInit @0x00012b7d |
| `0x005bf504` | `0x005c1a10` | 4 | `0x004d30e8` | FUN_000ea7f0 UNullRenderDevice_StaticConstructor GUIPage_vt55 | 0 | 1 | 0x00012a36 0x000166dd 0x000181f0 0x00018330 0x00018c60 0x00018d2f | 336 | 1 | `0x0005aa65 edx` | `0x0005aa65 incoming` | - | 0x0005aa65 arg5 0x005bf3f0 in appInit @0x00012b7d |
| `0x005bf508` | `0x005c1a1c` | - | `0x004d2e4c` | FUN_000ea7f0 UNullRenderDevice_StaticConstructor FUN_000357a0 | 0 | 1 | 0x000121ca 0x000167c8 0x0001c012 0x0001c056 0x000275cf 0x0003bea9 | 60 | 0 | - | - | - | - |
| `0x005bf50c` | `0x005c1a18` | 4 | `0x004d2e44` | UNullRenderDevice_StaticConstructor FUN_000ea7f0 FUN_000357a0 | 0 | 1 | 0x0005327f | 1 | 0 | - | - | - | - |
| `0x005bf510` | `0x005c1a08` | 4 | `0x004d2eb0` | FMallocError_Malloc FMallocError_Realloc FMallocError_Free | 0 | 1 | 0x00012746 0x00016d85 0x00016dca 0x00016e80 0x00016ea0 0x00016fd0 | 2445 | 2 | `0x00012746 0x59ed68 ; 0x0005aa70 ecx` | `0x00012746 immediate ; 0x0005aa70 incoming` | - | 0x0005aa70 arg3 0x0059ed68 in appInit @0x00012b7d |
| `0x005bf514` | `0x005c1a0c` | 4 | `0x004d2fd0` | FUN_00031e70 FFileManagerError_CreateFileReader FFileManagerError_CreateFileWriter | 0 | 1 | 0x000121cf 0x000167cd 0x000169e3 0x0001c009 0x0001c04d 0x000284f5 | 194 | 2 | `0x000169e3 ecx ; 0x0005a9b2 eax` | `0x000169e3 frame ebp-b0 ; 0x0005a9b2 incoming` | 0x000169e3: 0x00012927 write 0x000169d2 read | 0x0005a9b2 arg7 [ebp-0x954] in appInit @0x00012b7d |

**The access census.** `[0x005bf514]` is named by 194 read(s) and 2 write(s) in the image: `0x000169e3 frame ebp-b0`; `0x0005a9b2 incoming`. A value whose last writer is a frame slot is followed into that slot's own references inside the containing function -- `0x000169e3: 0x00012927 write 0x000169d2 read` -- because a slot that is never given a table cannot answer a dispatch, and then the write installs no second file manager.

**The value is followed out of the callee, and it is the caller's own frame.** `origin` takes the `incoming` source one step further: the slot `[esp+N]` the callee reads is argument `N/4` less every push and `sub esp` made since its entry, and each `E8` site that calls the callee is decoded back to its push run, so the argument is named by the value the caller actually hands over. `0x0005a9b2 arg7 [ebp-0x954] in appInit @0x00012b7d` -- a pointer into a caller frame, pushed there and stored before the callee does anything else, so the global is live from that instruction on and answers a dispatch as an object.

<!-- /generated:fmgr-live-object -->

**Which class the initialiser builds there.** Following the frame local one step further answers it: the first
instruction that takes `[ebp-0x954]` as a receiver is `0x128ff` (`lea ecx` then `call 0x1a3b0`), and that constructor
writes its table into the object at `0x1a3c2` -- `mov DWORD PTR [edi],0x4c8db8`. So the file manager the game hands
itself is an object with table `0x4c8db8`, a table the class census does not carry (its only dword reference in the image
is that one store, so it is a native C++ object rather than one of the 492 script class tables), and the constructor
also builds a string `Z:\Cache` beside it at `+0x4`.

Compared against the static error object's table (`0x4d2fd0`) slot by slot, `0x4c8db8` overrides **13 of 25** slots and
keeps 12 (mostly the trivially-short ones). The two the save chain asks about are among the overrides: `+0x04`
(`CreateFileReader`) is `0x0001d290` and `+0x08` (`CreateFileWriter`) `0x0001d6d0`, against the error manager's
log-and-return-0 stubs -- so the earlier "asks for a reader and gets NULL" describes the fallback, not this object. The
device-path resolver `+0x38` is also overridden (`0x0001c4f0` against the empty-string body `0x00034210`), so the
rootless `\Profiles\<profile>\` path above is a statement about the *static* object only.

    python3 tools/fmgr-live-object.py --live $DUMP/default.xbe --live-out inventory/fmgr_live_vtable.csv
    # -> live table 0x004c8db8 built by 0x0001a3b0, static 0x004d2fd0 -- 12 same, 13 differ

**Which object the engine phase runs with, and why the frame is not the problem.** #519's open question -- is the
frame object still live when the loader runs -- is answered by the containing function rather than by another table.
`0x0012620` is `main`: it has one direct caller (`0x33f2ff`, in the CRT start-up and outside every mapped function) and
one `ret` (`0x16cfe`), and its body prints `Startup time %f`, `MEMORY: %d KByte of physical memory in use`,
`Map linearization complete`, `Starting Engine`, `Launching map [%s]`, `Entering Loop` and `Engine->Init: %f`. The frame
it builds in its prologue is therefore the session's frame, and a pointer into it is not a dangling object; the `.data`
initializer (`0x005c1a0c`, table `0x004d2fd0`) describes only the state before `main` runs.

It also installs **twice**. `0x0005a9b2` (in `Core_UnMisc`, reached from `main`'s call at `0x12b7d`) installs the
`[ebp-0x954]` object of #519 -- table `0x004c8db8` -- and `0x169e3` re-points the global at `[ebp-0xb0]`, a second frame
slot, zeroed at `0x12927` and handed to `call 0x6c750` with `ecx` still holding it, with `Starting Engine` as the next
literal printed.

**That call is not a constructor, so the second slot is never built.** `0x6c750` writes nothing through `ecx` at all
(`builder stores` is `none` on its row) and reads the object array at `0x006c2188` with its count at `0x006c218c`: it is
a purge over the loaded objects (326 bytes, ending `ret` at `0x6c895`), not a build. The only write `[ebp-0xb0]` ever
receives is the zero at `0x12927`, so `0x169e3` points the global at an object that does not exist -- which reads as a
teardown of the file layer where the phase column puts it next to `Starting Engine`, not as the engine's install.
The order is not a decoding artifact: the region is fall-through code (`0x1670b` and `0x16739` branch into it at
`0x16742`, and no branch jumps over it), so the sequence stands and the *reading* is what stays open. What is certain is
that the object #519 measured is not the one installed last.

The next instrument for it is the object array itself: `0x77210` is the lookup the purge calls per element, and the
class of the object a reload leaves behind is in the `[+0x24]`/`[+0x498]` fields this body tests rather than in the
vtable of either file-manager table.

What this does settle is the direction of the global: **the load path's own bodies never read it.** `0x00134d40` (the
loader) and `0x00149370` (`GameInfo.LoadSaveGame`) name `[0x005bf514]` zero times; two functions in the loader's own
neighbourhood (`0x001347d0`, `0x00134960`) do, so the reader is one call deeper. The writer `0x00138680` reads it once
and the serializer `0x0006f4b0` three times; `main` itself reads it once, at `0x167cd`, and dispatches `+0x04`
(`CreateFileReader`) through it -- the live object answers a reader call inside `main`'s own body.

    python3 tools/fmgr-installs.py --xbe $DUMP/default.xbe -o inventory/fmgr_installs.csv
    python3 tools/fmgr-installs.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/fmgr-installs.py --check       # 24 assertions, no dump

<!-- generated:fmgr-installs -->
**The file-manager global has 2 store(s) in the image, and they are not the same kind of object.** The rows below are the image's own initializer and every store, in the order the build performs them, with the frame slot each value points at, the call that builds that slot, the table that call stores at `[this]`, and the literal the build prints next -- the phase the store belongs to. `at` orders them: an install inside a callee is placed at the call site that enters it, one inside the function the CRT calls at its own address. The static row's `reads` cell is the count of instructions in the image that name the global.

| store | at | in | fn size | rets | callers | kind | value | slot | builder | table | builder stores | builder globals | phase | slot refs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `image` | image | - | - | - | - | data-initializer | `0x005c1a0c` | - | - | 0x004d2fd0 | - | - | pre-main | - |
| `0x0005a9b2` | 0x00012b7d call | appInit | 3190 | 0x0005b605 | 0x00012b7d | incoming | `eax` | - | - | - | - | - | - | - |
| `0x000169e3` | 0x000169e3 own body | main | 18384 | 0x00016cfe 0x00016def | 0x0033f2ff | frame | `ecx` | ebp-b0 | 0x000169d2 -> call 0x0006c750 | none | none | 0x006c218c 0x006c2188 | 0x169f1 Starting Engine | 0x00012927 write 0x000169d2 read |

**What the columns decide.** A `frame` value means the object lives in the containing function's own frame, so whether it can be dispatched through depends on that frame outliving the reader: the `rets` column is the function's whole exit set, and a store that precedes every one of them leaves the frame alive only as long as the function does. The `callers` column says how that function is entered -- one site outside every mapped function is the CRT's call into `main`. `table` is `none` when the call the slot is handed to stores no immediate at `[this]`, which is the difference between an install and a pointer to scratch, and `builder stores` is the `[ecx]`-relative write census of the call the slot was handed to: a constructor writes its table there, a function that only walks a global array (`builder globals`) does not. A `-` in `rets` is a body whose decoded sweep has no `ret` at all -- it leaves through a jump, so its exit set is not this column's to state.
<!-- /generated:fmgr-installs -->


## What the array at `0x006c2188` holds, and why the purge cannot pick a different element (U5)

`#521` read `main`'s call at `0x169e9` into `0x6c750` and found a 326-byte body that walks an array at `0x006c2188`,
calls `0x77210` on each element, and dispatches on the result. The question left open was *which element the file
layer gets* -- with the suspicion that a reload could leave a different object in that slot than the one the vtable
census found. Two measurements close it, and both are in the image alone:

**The per-element call is an identity.** `0x77210` (239 bytes) takes one object and returns that same object on every
path: one `ret`, and the instruction that writes `eax` before it is `mov eax,edi`, where `edi` is loaded once from
`[esp+0xc]` and never rewritten. It does other work on the way -- it walks the object's `[+0x24]` chain looking for a
cached object it resolves from the literal at `0x4c793c` (`Core`), and when the walk fails it builds a string and logs
the literal at `0x4d43dc` (`Cast of %s to %s failed`) -- but the failure arm answers the argument too. So no element
can be substituted by that call, and "which element does the file layer get" has no second answer to find.

**The array is a container registry, and its elements are containers.** The three dwords at `0x006c2188`,
`0x006c218c` and `0x006c2190` are one `TArray` -- data, count, capacity -- named by 48 instructions in the image, and
the body that clears it zeroes the count and the capacity together (`0x00069c38`, `0x00069c3e`) rather than only the
count. Two sites push into it through the capacity check (`0x0005283e` and `0x0005311e`, each preceded by a grow at
`0x00052805`/`0x000530e5`), and both are in the same unnamed function pair that also resets the array. The purge's own
field map says what the elements are for: a filter field at `+0x28` compared to the caller's second argument, a record
array at `+0x7c`/`+0x80` walked by `0x1c`, a second at `+0x88`/`+0x8c` walked by `0x24`, an object pointer inside each
`0x24` record at `+0x1c`, that object's class at `+0x24`, and one byte of the class at `+0x498` tested for its sign.
Those are import and export tables with a linker root, i.e. the loader objects a package is loaded through -- not a
slot that holds a file manager.

**The `[+0x498]` byte is a class flag, not object data.** It is read off the *class* of an exported object, one byte
wide (`mov cl,BYTE PTR [eax+0x498]; test cl,cl; js`), so the sign test reads bit 7 of the first byte of the class's
flag dword. That is why the earlier reading could not find the object a reload leaves behind in either file-manager
table: the field belongs to the class, and the object is whatever the record names.

<!-- generated:linker-purge -->
**The array at `0x006c2188` is one `TArray` -- data, count, capacity -- and 48 instructions name one of its three dwords:** 34 read(s), 6 write(s), 8 address(es) taken. Every write in this census is the array's own bookkeeping (the count at `0x00052815`/`0x000530f5`, the capacity at `0x00052834`/`0x00053114`, both zeroed together at `0x00069c38`): an element goes in through the data pointer after that capacity check, so this census sees the registry, not what is registered.

| at | in | what | instruction |
|---|---|---|---|
| `0x00051b48` | ULinkerLoad_Verify | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x00051ec2` | ULinkerLoad_Destroy | read 0x006c2188 | `mov edx,ds:0x006c2188` |
| `0x00051f2a` | ULinkerLoad_Destroy | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x0005282e` | LinkerLoadGame_vt31 | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x0005283e` | LinkerLoadGame_vt31 | read 0x006c2188 | `mov eax,ds:0x006c2188` |
| `0x0005310e` | LinkerLoad_vt31 | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x0005311e` | LinkerLoad_vt31 | read 0x006c2188 | `mov eax,ds:0x006c2188` |
| `0x000635a6` | UObject_GetLoader | read 0x006c2188 | `mov ecx,ds:0x006c2188` |
| `0x00066431` | UObject_BeginLoad | read 0x006c2188 | `mov eax,ds:0x006c2188` |
| `0x00066612` | UObject_EndLoad | read 0x006c2188 | `mov ecx,ds:0x006c2188` |
| `0x00069c32` | UObject_StaticExit | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x0006c772` | UObject_ResetLoaders | read 0x006c2188 | `mov ecx,ds:0x006c2188` |
| `0x0006c862` | UObject_ResetLoaders | read 0x006c2188 | `mov ecx,ds:0x006c2188` |
| `0x00072272` | UObject_StaticExec | read 0x006c2188 | `mov ecx,ds:0x006c2188` |
| `0x00072bce` | UObject_GetPackageLinker | read 0x006c2188 | `mov edx,ds:0x006c2188` |
| `0x00072e50` | UObject_GetPackageLinker | read 0x006c2188 | `mov edx,ds:0x006c2188` |
| `0x00148257` | FUN_00148250 | address 0x006c2188 | `push 0x006c2188` |
| `0x00413cf1` | - | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x00418d51` | FUN_00418d50 | address 0x006c2188 | `mov ecx,0x006c2188` |
| `0x0003e45f` | UPackageMap_AddLinker | read 0x006c218c | `mov ecx,ds:0x006c218c` |
| `0x0003e4bd` | UPackageMap_AddLinker | read 0x006c218c | `mov ecx,ds:0x006c218c` |
| `0x00051ea5` | ULinkerLoad_Destroy | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x00051ee8` | ULinkerLoad_Destroy | read 0x006c218c | `cmp esi,ds:0x006c218c` |
| `0x00051f07` | ULinkerLoad_Destroy | read 0x006c218c | `cmp edi,ds:0x006c218c` |
| `0x00051f36` | ULinkerLoad_Destroy | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x0005201c` | LinkerLoadGame_vt31 | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x00052067` | LinkerLoadGame_vt31 | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x00052805` | LinkerLoadGame_vt31 | read 0x006c218c | `mov ecx,ds:0x006c218c` |
| `0x00052815` | LinkerLoadGame_vt31 | write 0x006c218c | `mov ds:0x006c218c,ecx` |
| `0x0005298c` | LinkerLoad_vt31 | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x000529d7` | LinkerLoad_vt31 | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x000530e5` | LinkerLoad_vt31 | read 0x006c218c | `mov ecx,ds:0x006c218c` |
| `0x000530f5` | LinkerLoad_vt31 | write 0x006c218c | `mov ds:0x006c218c,ecx` |
| `0x00066421` | UObject_BeginLoad | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x0006645a` | UObject_BeginLoad | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x00066602` | UObject_EndLoad | read 0x006c218c | `cmp esi,ds:0x006c218c` |
| `0x00069c38` | UObject_StaticExit | write 0x006c218c | `mov ds:0x006c218c,esi` |
| `0x0006c752` | UObject_ResetLoaders | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x0006c850` | UObject_ResetLoaders | read 0x006c218c | `mov esi,ds:0x006c218c` |
| `0x0007224d` | UObject_StaticExec | read 0x006c218c | `mov eax,ds:0x006c218c` |
| `0x0007234a` | UObject_StaticExec | read 0x006c218c | `mov ecx,ds:0x006c218c` |
| `0x00072bc2` | UObject_GetPackageLinker | read 0x006c218c | `mov esi,ds:0x006c218c` |
| `0x00072e4a` | UObject_GetPackageLinker | read 0x006c218c | `mov esi,ds:0x006c218c` |
| `0x0005280a` | LinkerLoadGame_vt31 | read 0x006c2190 | `mov eax,ds:0x006c2190` |
| `0x00052834` | LinkerLoadGame_vt31 | write 0x006c2190 | `mov ds:0x006c2190,edx` |
| `0x000530ea` | LinkerLoad_vt31 | read 0x006c2190 | `mov eax,ds:0x006c2190` |
| `0x00053114` | LinkerLoad_vt31 | write 0x006c2190 | `mov ds:0x006c2190,edx` |
| `0x00069c3e` | UObject_StaticExit | write 0x006c2190 | `mov ds:0x006c2190,esi` |

**The per-element call cannot substitute an object.** `0x77210` answers its own argument on every path -- 1 ret; before it: mov    eax,edi. So the question the last reading left open (which element the file layer gets) has no second answer to find: the purge can only ever see the element it took out of the array, and the only thing that call changes is whether it logs the literal at `0x4d43dc` first.

| at | in | what | evidence |
|---|---|---|---|
| `0x000772fe` | FUN_00077210 | returns its argument | `1 ret; before it: mov    eax,edi` |
| `0x00077212` | FUN_00077210 | argument | `1 write(s) to edi: mov    edi,DWORD PTR [esp+0xc]` |

**What the purge reads.** The elements are containers with two record arrays, not a slot that holds a file manager: the body walks `+0x7c`/`+0x80` by 0x1c and `+0x88`/`+0x8c` by 0x24, takes each export record's object at `+0x1c`, and reads one byte at `+0x498` of that object's class -- a signed byte, so the last gate is a bit in the class's flags, not data on the object.

| offset | in | role | width | instruction |
|---|---|---|---|---|
| `0x00c` | FUN_0006c750 | dispatch | dword | `call   DWORD PTR [edx+0xc] -- vtable slot called with 1 when the record's object is dropped` |
| `0x014` | FUN_0006c750 | first-record-object | dword | `mov    ecx,DWORD PTR [ecx+eax*1+0x14] -- object pointer inside a 0x1c record` |
| `0x018` | FUN_0006c750 | first-record-index | dword | `mov    DWORD PTR [ecx+eax*1+0x18],0xffffffff -- index field set to -1 when the record is dropped` |
| `0x01c` | FUN_0006c750 | second-record-object | dword | `lea    eax,[edx+edi*1+0x1c] -- object pointer inside a 0x24 record` |
| `0x024` | FUN_0006c750 | record-object-class | dword | `mov    eax,DWORD PTR [eax+0x24] -- class of the object that record names` |
| `0x028` | FUN_0006c750 | filter | dword | `cmp    DWORD PTR [esi+0x28],edi -- compared to the caller's second argument on both walks` |
| `0x07c` | FUN_0006c750 | first-record-array | dword | `mov    ecx,DWORD PTR [esi+0x7c] -- data pointer of the 0x1c-stride walk` |
| `0x080` | FUN_0006c750 | first-record-count | dword | `mov    eax,DWORD PTR [esi+0x80] -- count of the 0x1c-stride walk` |
| `0x088` | FUN_0006c750 | second-record-array | dword | `mov    edx,DWORD PTR [esi+0x88] -- data pointer of the 0x24-stride walk` |
| `0x08c` | FUN_0006c750 | second-record-count | dword | `mov    eax,DWORD PTR [esi+0x8c] -- count of the 0x24-stride walk` |
| `0x498` | FUN_0006c750 | class-flag-byte | byte | `mov    cl,BYTE PTR [eax+0x498] -- one byte of that class, tested for its sign` |

**`+0x498` is a class displacement the image uses 93 times, and only 4 of them are byte reads.** The purge's is one of the byte ones, so the flag it tests is the top bit of the first byte of the class's flag dword -- the same dword other bodies test whole (`test dword [class+0x498],0x...`).

<!-- /generated:linker-purge -->

    python3 tools/linker-purge.py --xbe $DUMP/default.xbe -o inventory/linker_purge.csv
    python3 tools/linker-purge.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/linker-purge.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/linker-purge.py --check        # 20 assertions, synthetic instructions, no dump

**What this leaves.** The `+0x498` bit was measured as a *format* (one byte of the class's flag dword, tested
for its sign) and not yet *named*; the next section names it -- the word is `UClass`'s class flags, the gate's
bit is `0x80`, and the dword's top bit is not reachable from that byte. That is a different question from the
array, and it does not block the save chain: the purge is a teardown that runs before `Starting Engine`, and the
file-manager global it was suspected of selecting from is set by the store at `0x169e3` from `main`'s own frame
slot, not from an element of this array.


## What the class flag word at `+0x498` holds

The purge's last gate reads one byte off a class, so the question `#522` left open is what that word is and which
bit its sign test sees. It is `UClass`'s class-flag dword: the class constructor inherits a masked subset of its
super's word into it, the registration overload sets the two compiler bits on every script class built from the
registration's data, and the rest of the image only ever reads single bits out of it. The mask is this build's own
constant, and the shipped packages let it be *tested* rather than assumed -- a bit the constructor inherits is
almost never lost between a class and its super, while the bits it leaves out are lost by the hundred.

<!-- generated:class-flag-word -->
**The word at `+0x498` is `UClass`'s class-flag dword, and the constructor names the bits it inherits: `0x0e0f86ec`.** `Core_UnClass` (`0x00039520`) reads the super's word through `[this+0x28]`, `and`s it with that immediate and `or`s it into its own -- so a class starts with every inheritable bit its parent had, and with none of the others. `FUN_0003af60`, the registration overload every script class is built from, then `or`s `0x12` (bits 1 and 4) into the same word; both of those are *outside* the mask, which is what a compiler/loader pair of bits looks like.

| at | in | what | instruction |
|---|---|---|---|
| `0x00039641` | Core_UnClass | inherit mask 0x0e0f86ec | `mov eax,[esi+0x28]; mov eax,[eax+0x498]; and eax,0x0e0f86ec; or ecx,eax; mov [esi+0x498],ecx` |
| `0x0003af96` | FUN_0003af60 | registration sets 0x12 | `or ecx,0x12; mov [esi+0x498],ecx` |
| `0x0006c803` | FUN_0006c750 | purge byte gates 0x80 | `mov cl,[eax+0x498]; test cl,cl; js -- byte 0 of the dword, sign bit` |

**The shipped packages agree with the mask, and the disagreement is per bit.** Across 2319 classes and 2318 class/super pairs, the bits the constructor leaves out are dropped between a class and its super by the hundred (`0x1` 827 times, `0x800` 160 times, `0x100` 101 times), while the in-mask bits are dropped only on 28 class(es): `0x200` 25, `0x4` 1, `0x2000000` 1, `0x4000000` 1. `0x200` is the value the reader itself spells twice, `NoUserCreate` and `Placeable`, which is why it is the one that moves most.

**The purge's byte is `0x80`, not the dword's top bit.** A byte load at `+0x498` addresses the least-significant byte of the word, and `test cl,cl; js` tests that byte's sign, so the only bit the gate can see is bit 7 -- `0x80`. `0x80000000` is not reachable from this instruction at all, whatever the earlier reading assumed about "the top bit of the first byte".

| bit | name | in the inherit mask | classes | added by a class | dropped by a class | exemplar |
|---:|---|---:|---:|---:|---:|---|
| 0x01 | Abstract |  | 121 | 46 | 827 | `Actor` |
| 0x02 | Compiled |  | 2316 | 1 | 3 | `ACTION_ActivateAstralSight` |
| 0x04 | Config | yes | 1575 | 52 | 1 | `AIController` |
| 0x08 | Transient | yes | 42 | 15 | 0 | `BufferedTCPLink` |
| 0x10 | Parsed |  | 2316 | 1 | 3 | `ACTION_ActivateAstralSight` |
| 0x20 | Localized | yes | 1049 | 71 | 0 | `ACTION_ActivateAstralSight` |
| 0x40 | SafeReplace | yes | 13 | 2 | 0 | `BackBufferTexture` |
| **`0x80`** | RuntimeStatic | yes | 1 | 1 | 0 | `UPreviewMapListClient` |
| 0x100 | NoExport |  | 45 | 5 | 101 | `BackBufferTexture` |
| 0x200 | NoUserCreate/Placeable | yes | 607 | 90 | 25 | `AIScript` |
| 0x400 | PerObjectConfig | yes | 3 | 3 | 0 | `MaplistRecord` |
| 0x800 | NativeReplication |  | 21 | 8 | 160 | `Actor` |
| 0x1000 | EditInlineNew |  | 707 | 44 | 3 | `ACTION_ActivateAstralSight` |
| 0x2000 | CollapseCategories |  | 355 | 23 | 1 | `ACTION_ActivateAstralSight` |
| 0x4000 | ExportStructs |  | 8 | 8 | 24 | `AmbientSound` |
| 0x8000 | unnamed | yes | 1 | 1 | 0 | `UPreviewMapListClient` |
| 0x10000 | unnamed | yes | 3 | 3 | 0 | `UPreviewMapListClient` |
| 0x20000 | unnamed | yes | 2 | 2 | 0 | `UPreviewMapListClient` |
| 0x40000 | unnamed | yes | 2 | 2 | 0 | `UPreviewMapListClient` |
| 0x80000 | unnamed | yes | 0 | 0 | 0 |  |
| 0x100000 | unnamed |  | 1 | 1 | 0 | `UPreviewRootWindow` |
| 0x200000 | Instanced |  | 237 | 2 | 0 | `ChapterList` |
| 0x400000 | HideDropDown |  | 2 | 2 | 1 | `GameInfo` |
| 0x800000 | CacheExempt |  | 5 | 5 | 2 | `CrosshairPack` |
| 0x1000000 | ParseConfig |  | 1 | 1 | 1 | `UPreviewSkinnedDialogClientWindow` |
| 0x2000000 | Cacheable | yes | 218 | 8 | 1 | `APC` |
| 0x4000000 | Exported | yes | 591 | 28 | 1 | `AIController` |
| 0x8000000 | unnamed | yes | 13 | 3 | 0 | `AIMSG_Cloak` |
| 0x10000000 | Intrinsic |  | 1 | 1 | 0 | `UPreviewSkinnedButton` |
| 0x20000000 | NativeOnly |  | 0 | 0 | 0 |  |
| 0x40000000 | PerObjectLocalized |  | 3 | 3 | 1 | `UPreviewRootWindow` |
| 0x80000000 | HasCrossLevelRefs |  | 3 | 2 | 0 | `UPreviewMapListClient` |

**The image names the displacement 109 times: 107 sit inside a mapped function and 107 of those are instruction boundaries; 2 are outside the symbol map.** 11 are byte-wide, and 31 carry one immediate -- the readers. A reader's immediate is the clearest evidence for what a bit means: `Core_UnTemplate` tests `0x20` (a localised template), `Core_UnObj` tests `0x4` and `0x8`, `Engine_UnLevAct` tests `0x1`.

| mask | name | at | in |
|---:|---|---|---|
| `0x1` | Abstract | `0x0015975f` | ULevel_SpawnActor |
| `0x1` | Abstract | `0x0006c96b` | UObject_StaticAllocateObject |
| `0x1` | Abstract | `0x002840a6` | UTrailEmitter_SetInitialPointColor |
| `0x4` | Config | `0x0006a293` | FUN_0006a260 |
| `0x4` | Config | `0x0006a2dd` | UObject_LoadConfig |
| `0x8` | Transient | `0x0006cd5f` | UObject_StaticAllocateObject |
| `0x20` | Localized | `0x000c6add` | AActor_PostLoad |
| `0x20` | Localized | `0x00064f04` | UObject_LoadLocalized |
| `0x8000` | unnamed | `0x00067641` | FUN_00067450 |
| `0x10000` | unnamed | `0x0010b553` | UActorChannel_ReplicateActor |
| `0x10000` | unnamed | `0x00047033` | UObject_execInstanceVariable |
| `0x10000` | unnamed | `0x00046fb8` | UObject_execLocalVariable |
| `0x20000` | unnamed | `0x0010ae4b` | UActorChannel_ReceivedBunch |
| `0x20000` | unnamed | `0x0010a5ef` | UActorChannel_SetChannelActor |
| `0x40000` | unnamed | `0x000630e2` | FUN_000630b0 |
| `0x80000` | unnamed | `0x0010ac92` | UActorChannel_ReceivedBunch |
| `0x80000` | unnamed | `0x00062fd6` | UObject_FindFunction |
| `0x80000` | unnamed | `0x0006301c` | UObject_FindFunctionChecked |
| `0x80000` | unnamed | `0x0006482c` | UObject_ScriptConsoleExec |
| `0x80000` | unnamed | `0x00212b82` | execPlaySound |
| `0x200000` | Instanced | `0x00078742` | UClassProperty_Serialize |
| `0x200000` | Instanced | `0x000786b2` | UObjectProperty_Serialize |
| `0x400000` | HideDropDown | `0x0020c3f0` | AActor_execShouldBeHidden |
| `0x1000000` | ParseConfig | `0x0003aaba` | UClass_Serialize |
| `0x4000000` | Exported | `0x00073d3a` | FUN_00073cf0 |
| `0x4000000` | Exported | `0x00076660` | FUN_000765c0 |
| `0x4000000` | Exported | `0x001598ad` | ULevel_SpawnActor |
| `0x4000000` | Exported | `0x000490a1` | UObject_GotoState |
| `0x4000000` | Exported | `0x00062535` | UObject_MarkForSaveGame |
| `0x4000000` | Exported | `0x0006ca8b` | UObject_StaticAllocateObject |
| `0x8000000` | unnamed | `0x0006ce14` | UObject_StaticAllocateObject |

<!-- /generated:class-flag-word -->

**What this leaves.** The gate's bit is `0x80` and exactly one shipped class carries it, so over the 18 packages
the purge's last test can select only that class's objects -- which is consistent with a teardown that has nothing
per-package to do here. Whether that class is loaded when the purge runs is a runtime question, and the two bits
the mask and the readers cannot name (`0x8000`, `0x10000`..`0x80000`) are the lowest-cost next read: the registration
data of a class that carries one of them names it from the package side.


## What each class-flag bit's readers do with the answer (U5)

The word at `+0x498` is `UClass`'s class flags and its inherit mask is `0x0e0f86ec`, but five of the bits the
mask passes down have no name in the pinned reader's table. The readers cannot supply a name; they do say what
the answer is *used for*, which is the part a rebuilt package has to reproduce. `tools/class-flag-readers.py`
decodes every masked test of `[x+0x498]` in the image, the branch that consumes the flags, and what each edge of
that branch does -- so each bit gets the answers its readers take.

* **`0x8000` is the object walk's skip bit.** Its one reader is the recursive collector at `0x00067641`
  inside `0x00067450`: the set edge jumps past the object *and* past everything it would have collected, the
  clear edge re-enters the collector. One shipped class carries it (`UPreviewMapListClient`), so over the 18
  packages the walk skips that class's objects and no others.
* **`0x10000` and `0x20000` are read on a property element's class**, in the two native frames
  (`0x00046fb8`, `0x00047033`) and in `Engine_UnChan` (`0x0010b553`, `0x0010a5ef`, `0x0010ae4b`). The edges
  differ in whether the element is handed to a virtual (`+0x94`/`+0xa4` on the property, `+0xb8` on the frame)
  or passed over, and in the replication body at `0x0010a3e0` the difference is literal: the clear edge
  zero-fills the element, the set edge keeps it and `and`s out the property's own mask (`& ~piVar[0x1b]`).
* **`0x40000` is a resolver's answer bit.** The name-hash walk at `0x000630b0` returns the object it found only
  when the bit is set (`0x000630e2`: set edge `returns`, clear edge `zeroes`), so a class without it is
  invisible to that lookup even while its name is in the table.
* **`0x80000` is required by five readers and set by no shipped class.** The two FindObject-shaped bodies
  (`0x00062fd6` needs it and answers 0 otherwise, `0x0006301c` accepts only a hit that carries it), the hash
  walk at `0x0006482c`, `Engine_UnChan` at `0x0010ac92` and `execPlaySound` at `0x00212b82` all test it, and
  none of the 2,319 shipped classes has it -- the constructor's inherit is the only composer of a mask and the
  registration adds `0x12`, so over the shipped corpus those five lookups answer "nothing" every time. That is
  a constant, not a behaviour, and it is the cheapest thing for a rebuild to get wrong: a file written with a
  word the loader can compose would make them answer differently.
* **`0x8000000` is the one unnamed bit the packages answer for.** Its single reader is `Core_UnObj` at
  `0x0006ce14`, and its 13 carriers are the AI message classes and the `MOVE_ORDER_*` family -- all scripted
  subclasses of `AIMessage`/`MoveOrder`, which is what a modifier the *script* compiler owns looks like rather
  than a serializer flag.

**What this buys.** A rebuilt class's word is not cosmetic: it selects which arm of the package serialiser and
the channel's replication loop runs, whether the object walk sees the object, and whether four resolvers answer
at all. The bits that matter are carried by three UPreview windows and thirteen AI/move-order classes, so the
rebuild has to reproduce them from those classes' own declarations rather than from a default.

<!-- generated:class-flag-readers -->
**14 of the 32 bits are read somewhere in the image; 17 are carried by a shipped class and read nowhere, and 1 is read and carried by no class.** Every masked test of `[x+0x498]` in the code sections is in `inventory/class_flag_readers.csv` -- one row per site with the operand width, the branch that consumes the flags and what each edge does (`zeroes` = it clears `eax`, `returns` = it leaves the function, `calls` = it calls out); this table aggregates them per bit. The `set`/`clear` columns say which edge the bit's value selects, so a reader whose set edge `zeroes` is a reader that needs the bit **clear**.

| bit | name in the reader | in mask | classes carrying | readers | set edge | clear edge |
|---:|---|---:|---:|---:|---|---|
| `0x1` | Abstract |  | 121 class(es), e.g. Actor | 3 | continues 2, returns 1 | branches 1, calls 2 |
| `0x4` | Config | yes | 1575 class(es), e.g. AIController | 2 | branches 1, continues 1 | branches 2 |
| `0x8` | Transient | yes | 42 class(es), e.g. BufferedTCPLink | 1 | continues 1 | continues 1 |
| `0x20` | Localized | yes | 1049 class(es), e.g. ACTION_ActivateAstralSight | 2 | branches 1, calls 1 | branches 1, returns 1 |
| `0x8000` | unnamed | yes | 1 class(es), e.g. UPreviewMapListClient | 1 | branches 1 | branches 1 |
| `0x10000` | unnamed | yes | 3 class(es), e.g. UPreviewMapListClient | 3 | branches 3 | branches 1, calls 2 |
| `0x20000` | unnamed | yes | 2 class(es), e.g. UPreviewMapListClient | 2 | continues 2 | calls 1, continues 1 |
| `0x40000` | unnamed | yes | 2 class(es), e.g. UPreviewMapListClient | 1 | returns 1 | zeroes 1 |
| `0x80000` | unnamed | yes | 0 class(es) | 5 | branches 2, calls 1, returns 2 | branches 1, calls 2, zeroes 2 |
| `0x200000` | Instanced |  | 237 class(es), e.g. ChapterList | 2 | calls 2 | calls 2 |
| `0x400000` | HideDropDown |  | 2 class(es), e.g. GameInfo | 1 | returns 1 | returns 1 |
| `0x1000000` | ParseConfig |  | 1 class(es), e.g. UPreviewSkinnedDialogClientWindow | 1 | continues 1 | branches 1 |
| `0x4000000` | Exported | yes | 591 class(es), e.g. AIController | 6 | branches 4, calls 1, continues 1 | branches 2, continues 1, returns 3 |
| `0x8000000` | unnamed | yes | 13 class(es), e.g. AIMSG_Cloak | 1 | calls 1 | branches 1 |

**A bit the image reads and no packaged class carries has a constant answer.** `0x80000` has 5 reader(s) and no carrier among the 2319 shipped classes: the constructor copies the super's word under a mask and the registration adds `0x12`, so a bit outside both can only arrive with a class the packages do not hold, and every shipped object reads as clear.

**3 store(s) to `+0x498` sit inside a mapped function and 1 outside the symbol map.** The constructor composes a mask (`and` with `0x0e0f86ec`) and the registration `or`s `0x12`; every other store writes a whole word the constructor already built, so no reader can observe a bit that the constructor does not inherit.<!-- /generated:class-flag-readers -->

## How a bit can reach the class flag word, and where `0x80000` comes from (U5)

`#523`/`#525` left this open: five readers test `0x80000`, no shipped class carries it, and the next
measurement was *"the one store to `+0x498` outside the symbol map"*. The census below replaced that one
store with **every** instruction in the code sections whose displacement is `0x498` -- and answers the
question the other way round: the store named there is dead code, and the bit arrives at a class through the
registration, which does not filter the flags word its caller hands it.

<!-- generated:class-flag-stores -->
**138 instructions in the code sections name the word at a `0x498` displacement, and 13 of them write it.** The scan is by displacement, so it also covers the forms a `modrm`-only pattern misses (a `[reg+index*4+0x498]` operand, a two-byte `0f` opcode, a read-modify-write `or [x+0x498],imm`); each row in `inventory/class_flag_stores.csv` carries the instruction text and the proof that an instruction starts there. 3 of the writes compose a word -- a mask over the super's own word, or an immediate `or`ed into an argument -- 1 copy a word unchanged, 2 are read-modify-writes of the same field, 7 store a constant and 0 leave the source unresolved. The displacement alone does not make a field the class flag word, so the census keeps every one of them and the table says which body installs a class table.

| at | body | boundary | class table | what the write stores | introduced |
|---|---|---|---|---|---:|
| `0x0003965b` | `UClass_Register` | map | - | inherit-load (super's own word) | `0xe0f86ec` |
| `0x0003af99` | `FUN_0003af60` | map | `0x004d4870` | argument (slot 0x14) | `0x12` |
| `0x0003c49d` | unmapped | pad | `0x004d4870` | argument (slot 0x14) | `0x12` |
| `0x0006ce62` | `UObject_StaticAllocateObject` | map | - | argument (slot 0xc) | `0x0` |
| `0x000e69e7` | `UBeamEmitter_Scale` | map | - | read-modify-write | `0x0` |
| `0x001b721f` | `APawn_physFalling` | map | - | read-modify-write | `0x0` |
| `0x002345b1` | `USkeletalMeshInstance_Render` | map | - | immediate | `0x3` |
| `0x002348a8` | `USkeletalMeshInstance_Render` | map | - | immediate | `0x4` |
| `0x00235e06` | `USkeletalMeshInstance_Render` | map | - | immediate | `0x7` |
| `0x0023694a` | `USkeletalMeshInstance_Render` | map | - | immediate | `0xc` |
| `0x00236adb` | `USkeletalMeshInstance_Render` | map | - | immediate | `0xd` |
| `0x00236c4f` | `USkeletalMeshInstance_Render` | map | - | immediate | `0xf` |
| `0x00236e24` | `USkeletalMeshInstance_Render` | map | - | immediate | `0x10` |

**The only write that filters is the constructor's inherit.** It `and`s the super's word with `0x0e0f86ec` before the store, so it can drop a bit and never add one; every bit of a class's word is either one of the two compiler bits `0x12` or a bit some caller handed the composition.

**The writes that add a bit add only `0x12` and pass the caller's word through.** `0x0003af99`, `0x0003c49d` stores `argument | 0x12`: the rest of the word is not this code's choice, so a bit outside `0x0e0f86ec | 0x12` is reachable exactly when some caller carries it -- the composition does not close the bit, the shipped data does.

**The composing body outside the symbol map has no reference anywhere in the image.** Its start is found by the image's own padding -- a run of `int3` immediately behind `0x0003c430`, which no function table has -- and it is a twin of the registration: the same class table `0x004d4870`, the same `+0x49c` zero, the same `or 0x12` into an argument, and a different base constructor. It has **0 direct `E8` call sites over every code section and 0 dword references over every section**, so nothing in this image can enter it: the store the open question nominated as the route for `0x80000` is dead code, not a route.

| body | boundary | direct calls | dword references |
|---|---|---:|---:|
| `0x00039520` | map | 0 | 1 |
| `0x0003af60` | map | 493 | 0 |
| `0x0003c430` | pad | 0 | 0 |
| `0x0006c8a0` | map | 52 | 0 |
| `0x000e6940` | map | 0 | 1 |
| `0x001b6f90` | map | 0 | 13 |
| `0x00231a10` | map | 0 | 1 |

**What the reachable composition is handed for its flags argument.** 317 of its 545 call sites push a word this decoder resolves -- the fourth argument, which is the one the registration `or`s `0x12` into -- and the words are: `0x4` x189, `0x8` x28, `0xc` x23, `0x804` x21, `0x1` x15, `0x8000` x11, `0x40` x10, `0xd` x5, `0x9` x4, `0x5` x2, `0x29` x1, `0x80` x1, `0x2040` x1, `0x8001` x1. The set covers the bits the pinned reader cannot name (`0x8000`, `0x18000`, `0x28000`, `0x40000`, `0x80000`), so a class built by this code carries far more than the script corpus declares.

**`0x80000` is set by the image itself, at `0x0003b0fc` (`FUN_0003af60`).** Those call sites pass `0x80000` as the flags word, so the class object built there carries `0x80012` -- and the class is not one of the 2,319 the packages ship, which is why the corpus reports no carrier: this build's `Core.u` carries 7 script classes and the rest of the engine's are native. The bit the five readers test is therefore live, and reachable exactly the way this census says -- by a caller's word passing through the registration.

**So `0x80000` reaches a class at runtime, and the store the open question nominated is not how.** The word is the caller's: the inherit can only drop a bit, the registration only adds `0x12`, and the out-of-map store is dead code -- but 1 registration site(s) pass `0x80000` itself, so a class built at runtime carries `0x80012`. A class's flags are a property of the code that registers it, not of the loader.
<!-- /generated:class-flag-stores -->

**What this settles for the rebuild.** A class's flag word is `(caller's word | 0x12)` at registration or
`(super's word & 0x0e0f86ec)` at construction -- nothing else writes it. So a rebuilt package's classes carry
exactly what their own `ClassFlags` declare plus the two compiler bits, and the engine classes the image
registers itself (which the shipped packages do not list) are where the unnamed bits live. That is also why
the corpus could report `0x80000` with no carrier without the bit being unreachable.

## How a checkpoint's references resolve (2026-11-30)

The open question at the end of this page was the one that blocked both halves of a checkpoint: 40% of the
rows are `ObjectProperty`, a checkpoint names objects that only exist once a level is loaded, and *how* a
value names one — by name, by level index, or through a `PackageCheckInfo`-style table — was not measured.
`tools/checkpoint-refs.py` (`make checkpoint-refs`) reads every `ObjectProperty` tag in the nine shipped files
and answers it: **the value is a compact index into the checkpoint's own object list.**

**The index space is the package's.** Positive is an export (1-based, the arithmetic the import and export
tables already use), negative an import (`-1` is the first), zero is `None`. Across the nine files the 7,272
object tags hold **5,427 references to an export of the same file, 106 to an import, 1,739 zeros, and none out
of range** — and every value is one or two bytes (6,448 and 824), never a four-byte index and never a string,
because the tables it addresses are 93–113 imports and 114–245 exports. Nothing in a checkpoint names an object
by name on the wire; the names are in the export table, and a reference is a position in it.

**The targets are semantically checkable, which is what makes this a census and not a parse.** `Level` is the
commonest object property (1,407 references) and *every one* of them resolves to the file's own `LevelInfo`
export; `PhysicsVolume` is the second (1,407) and every one of them is a zero index, because the level's default
volume is not among the objects a checkpoint writes. The rest agree with their names: `KParams` → `KarmaParams*`,
`Team` → `UnrealTeamInfo`/`SGTeamRoster`, `Squad` → `SQUAD_*`, `Leader` → `Mover`, `KParams` on a `Mover` →
`KarmaParamsCollision`, and `Owner`/`Base`/`Instigator` → pawns, vehicles and weapons. The 106 import references
are all class-valued properties — `PawnClass` 41, `HealthRegenClass` 23, `ShieldClass` 23, `FavoriteWeapon` 18,
`SGFormationClass` 1 — pointing at a `Class` import, which is the one kind of object a save cannot export.

**So a load has to bind two tables, and the bind is the name.** A file's exports are 114–245 objects; the map it
belongs to holds 1,210–4,783, so a checkpoint is not the level and a load cannot be a wholesale restore of one:
the level is built from its `.unr` and the snapshot is applied to it. What makes that possible is that the
checkpoint's export names *are* the level's object names. Of the 1,776 exports across the nine files, **664
carry a name that occurs in their mission's map and all 664 carry the same class there** — 0 exceptions in 9 of
9 files. The residue, 1,112 exports, is the classes a level does not place and gameplay creates: `*Ammo`,
`FragGrenade`, `*Attachment`, `KarmaParams*`, `TeamPlayerReplicationInfo`, `TriggeredCondition`,
`SVehicleTrigger`. Those have no map object to be found again, so a load must construct them.

**Which mission each file is falls out of the same comparison, without trusting the file name.** Each `.sgs` is
matched against all 73 `.unr` maps by sets of export names, and the winner is never close: `C_M02A_Drillsite` and
`C_M02A_Firstsymbol` share 82 names with `M02A` against 52 with the runner-up; `C_M04b_Ruins approach` 40 with
`M04B` against 34 with `M04a`; `C_M12A_Mission 12 - Checkpoint 1` 86 with `M12A` against 41 with `M12D`. The
nine files name seven maps, with `M02A` and `M02B` carrying two checkpoints each, and the per-file table below
is that answer rather than an aggregation across files.

**Why the census is the whole stream and not a sample.** An export's property block starts after whatever
native prefix its class writes, and `prop-stream.find_block` locates it by requiring the block to end at the
export's last byte *and* its checkable values to consume their declared widths. On checkpoints that second
clause rejects the true start: a `Region` struct's tagged re-encode fails, so the fallback start loses two
thirds of the tags — 2,480 of 3,217 on `C_M12A_Mission 12 - Checkpoint 1`. The locator here is instead the
class's own **declared schema**: `inventory/sgs_schema.csv` is what `Sg1Tool`/UELib reads, so a candidate start
is accepted only when every tag it parses is a `(property, size)` pair that class is known to carry. With that
rule every export that carries a block -- 1,460 of the 1,776, the rest are zero-size -- yields exactly the tag
count UELib reads for that object (**19,080 tags**; `--compare-csv` against `sgs-dump.sh`'s per-file CSVs finds
0 differences over 1,460 objects), and the reference totals above are the totals of the whole corpus rather
than of the two thirds a value test would have reached.

    python3 tools/checkpoint-refs.py --dump $DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 -o inventory
    python3 tools/checkpoint-refs.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-refs.py --compare-csv $WORK/sgs   # object by object against UELib's own CSVs
    python3 tools/checkpoint-refs.py --check       # synthetic: index codec, classifier, locator, renderer

<!-- generated:checkpoint-refs -->
**What each checkpoint holds, and which map it belongs to.** `mission` is the `.unr` whose export names overlap the file's most; `in map` counts exports whose name occurs there, and `same class` how many of those carry the same class. `refs` splits every `ObjectProperty` by what its index answers.

| file | mission | map exports | bytes | exports | in map | same class | tags | refs export | refs import | refs none |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `C_M02A_Drillsite.sgs` | `M02A` | 3758 | 44927 | 210 | 82 | 82 | 2130 | 618 | 13 | 186 |
| `C_M02A_Firstsymbol.sgs` | `M02A` | 3758 | 42291 | 208 | 82 | 82 | 1983 | 576 | 13 | 187 |
| `C_M02B_Secondpositioningdevice.sgs` | `M02B` | 2793 | 38643 | 198 | 83 | 83 | 1879 | 563 | 13 | 160 |
| `C_M02B_Secondsymbol.sgs` | `M02B` | 2793 | 39247 | 198 | 83 | 83 | 1864 | 549 | 13 | 169 |
| `C_M02C_TeopalPyramid.sgs` | `M02C` | 2877 | 47410 | 212 | 66 | 66 | 2386 | 673 | 15 | 222 |
| `C_M04a_VanatagePoint2.sgs` | `M04a` | 1715 | 42256 | 178 | 69 | 69 | 2026 | 579 | 6 | 182 |
| `C_M04b_Ruins approach.sgs` | `M04B` | 1210 | 30965 | 114 | 40 | 40 | 1238 | 336 | 4 | 107 |
| `C_M10B_EnteringtheDepot..sgs` | `M10B` | 4783 | 47813 | 213 | 73 | 73 | 2357 | 684 | 13 | 205 |
| `C_M12A_Mission 12 - Checkpoint 1.sgs` | `M12A` | 3127 | 57154 | 245 | 86 | 86 | 3217 | 849 | 16 | 321 |
| **total** | | | 390706 | 1776 | 664 | 664 | 19080 | 5427 | 106 | 1739 |

**Where the references point, property by property** (the 14 busiest of 86; a target named `export:<class>` is an object this file holds, `import:<class>` one it imports, `null:None` a zero index):

| property | refs | busiest targets |
|---|---:|---|
| `Level` | 1407 | export:LevelInfo x1407 |
| `PhysicsVolume` | 1407 | null:None x1407 |
| `Owner` | 787 | export:Oneill x138, export:Jackson x125, export:Carter x102 |
| `Instigator` | 763 | export:Oneill x153, export:Jackson x132, export:Tealc x112 |
| `Inventory` | 339 | export:FragGrenadeAmmo x32, export:P90MeleeAmmo x32, export:FragGrenade x32 |
| `Base` | 326 | export:Hummvee x101, null:None x29, export:Oneill x28 |
| `Squad` | 256 | export:SQUAD_JaffaSerpentL_Single x138, export:SquadAISG x55, export:SQUAD_Jaffa_Patrol x19 |
| `AmmoType` | 129 | export:FragGrenadeAmmo x32, export:P90Ammo x25, export:PistolAmmo x23 |
| `Clip` | 129 | export:FragGrenadeAmmo x32, export:P90Ammo x25, export:PistolAmmo x23 |
| `ThirdPersonActor` | 120 | export:ShieldBeltAttach x40, export:InventoryAttachment x32, export:AttachmentP90Weap x22 |
| `KParams` | 110 | export:KarmaParamsCollision x57, export:KarmaParamsSkel x45, export:KarmaParamsRBFull x8 |
| `MeleeClip` | 99 | export:P90MeleeAmmo x57, export:PistolMeleeAmmo x23, export:StaffWeaponMeleeAmmo x16 |
| `MeleeAmmoType` | 98 | export:P90MeleeAmmo x56, export:PistolMeleeAmmo x23, export:StaffWeaponMeleeAmmo x16 |
| `Team` | 98 | export:UnrealTeamInfo x72, export:SGTeamRoster x20, export:DemoSGTeamRoster x6 |

**Totals.** 7272 references: 5427 to an export of the same file, 106 to an import, 1739 zero. 92 distinct classes are referenced in place; the busiest are `LevelInfo` 1417, `Oneill` 329, `Jackson` 291, `Tealc` 247, `Carter` 241.
<!-- /generated:checkpoint-refs -->

**What a rebuilt checkpoint has to reproduce.** Not the container (that round-trips, above) and not the export
order — references are positions, so an exporter may write the objects in any order as long as its own indices
follow it. What it must reproduce is the *names*: an export whose name does not occur in the level will not be
bound, and one whose class differs from the level's object of that name will be bound to the wrong object. The
664 matched exports are therefore a name-and-class contract with the `.unr`, and the 1,112 residue exports are a
contract with the classes that spawn them.

**Answered 2026-11-30, in the section below.** The loader `0x00134d40` is the binder: it rebuilds the level's
actor array and then raises `PostLoadSavedGame` per actor, so the event is a callee of the load and not its
binder. The construction order is not the file's export order either — 1,222 of the 5,427 export references
point forward.

## Where the bind happens, and why the file's order is not a construction order (2026-11-30)

The reference section above ends on two code questions: which body binds a file's export table onto the
loaded level, and in what order the runtime-spawned objects are constructed. The first is a read of the load
path's own bodies; the second is a property of the files and is decidable from them. `tools/load-binding.py`
answers the first without Ghidra — it decodes a body straight from the image and lists every `E8` call, every
`call [reg+disp]`, every absolute global and every pushed literal — and `tools/checkpoint-refs.py` now records
for each reference whether its target sits before or after its holder in the export table.

**A load parses no map: the level is already resident when the file is opened.** The loader `0x00134d40`
walks the level's actor array at `0x00134ebc` — `[[this+0x1c0]+0x2c]`, count at `+0x30` — *before* the one
package open it makes, `FUN_00073660` at `0x00134f64` (the 197-byte wrapper over three `Core_UnObj` bodies
U5 already tied to `LoadPackage`). The pointer that open returns is tested and then dropped: the loader keeps
no handle on it. None of the loader's 13 literals is a map name — the only path it composes is the profile one
(`\Profiles\<profile>\<name>`) — so what a checkpoint load parses is the `.sgs` itself, and everything else
is applied to the level that is already there. A load therefore takes **no map-parser path at all**.

**Both load events are raised by the loader, so `PostLoadSavedGame` is a callee and never the binder.** The
startup name table gives each engine name its own global; rebuilt from the body rather than typed
(`--fname-table`) it pairs all **290** names and reproduces the three rows `PLAN.md` already states —
`LoadSaveGameInfo` row 118, `PostLoadSavedGame` row 176, `PreSaveGame` row 189 — which is the check that the
store-to-name pairing is right. The loader reads `LoadSaveGameInfo`'s global (`0x007ab180`) at `0x00135064`
and `PostLoadSavedGame`'s (`0x007aafd8`) at `0x001350df`; each is resolved on the object by `FUN_00062ff0`
(its own literal is `Failed to find function %s in %s`) and called through the receiver's table at **`+0x10`**
— the two-argument `ProcessEvent`, not the four-argument one at `+0x54`, and for an actor that is a slot
`Actor` overrides (see *the slot the load dispatches through*, below). The script `function PostLoadSavedGame`
the SG-1 pawns override into `ResetToPlayer` is dispatched *by* the load, after it.

**The bind is the loader's own pass over the level's actor array.** Between the two dispatches the loader
does three things, all at the level it already holds:

* it collects the non-null actors whose `byte [actor+0x78] & 1` is clear, starting at index 2
  (`0x001352b9`–`0x0013531b`), so the array's first two entries are not actors;
* it validates each collected pointer with `FUN_00063cb0` — the body whose own literals are
  `Invalid object index %i`, `This is: %s`, `Empty slot`, `Other object in slot`, `Other is: %s` — and logs
  `[VL:LOADSAVE]: Invalid reference to actor: %d` (literal `0x00508e38`, site `0x00135347`) for each failure,
  printing the loop index rather than the object's;
* it writes the survivors back into `[level+0x2c]` (`0x00135410`) and rebuilds the array at `[level+0x114c]`
  (`0x0013542c`).

**`FUN_00063cb0` is the object-index check, and the arity that hid it was the sweep's, not the body's.**
`tools/argc-pass.py` now bounds the read with the span `symbols/xbox_functions.csv` gives the target (359
bytes here) instead of a fixed 0x1800-byte sweep, and the difference is the whole answer: bounded, the
body ends in **five plain `ret`s** and reads **no stack argument** (`this` in `ecx`, the answer in `eax`);
the two `ret imm16` the old sweep attributed to it (`0x0006481a`, `0x00064a27`) are its neighbours'
epilogues, which is what "MIXED: both plain ret and ret imm16" was reporting. With the body alone read,
it is one function: it takes `this`, reads the object's own index at `this+4`, rejects an index outside
the object array (**count at `0x006c21b4`**, base `0x006c21b0`), rejects an empty slot, and answers **1
only when `objects[this->Index] == this`** — the object-index validity test, naming the class through
`[this+0x24]+0x20` in its `This is: %s` lines. So the loader's per-actor validation is exactly "is this
pointer still the object its index slot names", and `[VL:LOADSAVE]: Invalid reference to actor: %d` is
this function answering 0 for one of its four reasons. The 20 direct `E8` sites range over `Core_UnObj`,
`Core_UnProp`, `Core_UnLinker`, `Engine_UnChan`, `Engine_UnLevAct` and `Engine_UnAudio`, so it is an
engine-wide assertion rather than a loader helper.

`PostLoadSavedGame` is then dispatched per surviving actor — the loop at `0x001350a6`–`0x0013510a`, gated on
`byte [actor+0x3c] == 2` and a non-null `[actor+0xc0]`, with `FUN_000c4a50` (an `Engine` body) called on it
first. So a save is bound by a pass over the **level**, not by a walk of the file, and the actor array is
rebuilt from objects the package reader created.

**The file's export order cannot be the construction order.** The order census walks the same
`ObjectProperty` rows and records where each target sits relative to its holder: of the **5,427** export
references, **4,091 point backward**, **1,222 point forward** and **114 are the holder's own index**, and the
longest forward jump is **232 exports**. Split by what the two objects are, the residue — holder and target
both classes the map does not place — carries **3,168** references, **984** of them forward. A single pass
over the export table in its own order would therefore name objects that do not exist yet in a fifth of its
rows: construction is reference-driven, the on-demand creation a linker's index-to-object path performs, and
that is why the 1,112 residue objects cannot be ordered by walking the file.

<!-- generated:checkpoint-order -->
**Every object reference sits behind the object that holds it, or it does not.** `backward` is a reference to an export at a lower index than the holder, `forward` one at a higher index, `self` the holder's own index; `span` is the largest gap in either direction. A file with no forward reference can be constructed in its own table order, holder after target.

| file | scope | refs | backward | forward | self | max span back | max span forward |
|---|---|---:|---:|---:|---:|---:|---:|
| `C_M02A_Drillsite.sgs` | residue | 346 | 235 | 104 | 7 | 158 | 206 |
| `C_M02A_Drillsite.sgs` | in map | 96 | 70 | 19 | 7 | 196 | 128 |
| `C_M02A_Drillsite.sgs` | mixed | 176 | 153 | 23 | 0 | 193 | 165 |
| `C_M02A_Firstsymbol.sgs` | residue | 337 | 234 | 96 | 7 | 154 | 202 |
| `C_M02A_Firstsymbol.sgs` | in map | 89 | 76 | 6 | 7 | 194 | 118 |
| `C_M02A_Firstsymbol.sgs` | mixed | 150 | 137 | 13 | 0 | 190 | 171 |
| `C_M02B_Secondpositioningdevice.sgs` | residue | 338 | 224 | 107 | 7 | 135 | 137 |
| `C_M02B_Secondpositioningdevice.sgs` | in map | 76 | 50 | 24 | 2 | 191 | 192 |
| `C_M02B_Secondpositioningdevice.sgs` | mixed | 149 | 133 | 16 | 0 | 140 | 84 |
| `C_M02B_Secondsymbol.sgs` | residue | 335 | 233 | 95 | 7 | 154 | 156 |
| `C_M02B_Secondsymbol.sgs` | in map | 76 | 73 | 1 | 2 | 196 | 106 |
| `C_M02B_Secondsymbol.sgs` | mixed | 138 | 129 | 9 | 0 | 155 | 85 |
| `C_M02C_TeopalPyramid.sgs` | residue | 417 | 276 | 132 | 9 | 160 | 206 |
| `C_M02C_TeopalPyramid.sgs` | in map | 71 | 54 | 15 | 2 | 201 | 141 |
| `C_M02C_TeopalPyramid.sgs` | mixed | 185 | 177 | 8 | 0 | 203 | 125 |
| `C_M04a_VanatagePoint2.sgs` | residue | 316 | 212 | 97 | 7 | 168 | 170 |
| `C_M04a_VanatagePoint2.sgs` | in map | 90 | 59 | 20 | 11 | 175 | 128 |
| `C_M04a_VanatagePoint2.sgs` | mixed | 173 | 165 | 8 | 0 | 176 | 87 |
| `C_M04b_Ruins approach.sgs` | residue | 194 | 136 | 49 | 9 | 70 | 106 |
| `C_M04b_Ruins approach.sgs` | in map | 42 | 33 | 5 | 4 | 103 | 82 |
| `C_M04b_Ruins approach.sgs` | mixed | 100 | 97 | 3 | 0 | 112 | 63 |
| `C_M10B_EnteringtheDepot..sgs` | residue | 374 | 245 | 124 | 5 | 183 | 176 |
| `C_M10B_EnteringtheDepot..sgs` | in map | 74 | 57 | 11 | 6 | 210 | 166 |
| `C_M10B_EnteringtheDepot..sgs` | mixed | 236 | 214 | 22 | 0 | 209 | 145 |
| `C_M12A_Mission 12 - Checkpoint 1.sgs` | residue | 511 | 322 | 180 | 9 | 194 | 232 |
| `C_M12A_Mission 12 - Checkpoint 1.sgs` | in map | 106 | 77 | 23 | 6 | 239 | 123 |
| `C_M12A_Mission 12 - Checkpoint 1.sgs` | mixed | 232 | 220 | 12 | 0 | 228 | 138 |
| **total** | | 5427 | 4091 | 1222 | 114 | 239 | 232 |

**The runtime-spawned objects.** 3168 of the references have a residue holder: 2117 backward, 984 forward, 67 self, the longest forward span 232.
<!-- /generated:checkpoint-order -->

**What the load path asks for, body by body.** The table and the lists behind it are rendered from
`inventory/load_binding_calls.csv` and `inventory/fname_globals.csv` (`make load-binding`); a body whose
name is `FUN_*` has no name in the image, and the module column the artifact carries says which package its
asserts belong to where the map does.

<!-- generated:load-binding -->
**What each body of the load path asks for, read from the image.** a `call` is an `E8` into a named body (a target inside the body itself is a local label and is not counted); a `slot` is a `call [reg+disp]`; a `global` named from the FName table is one of the engine's 290 startup names, which is what a `ProcessEvent`-by-name site reads as; a `literal` is a `push` of a string.

| body | call | slot | global | literal |
|---|---:|---:|---:|---:|
| `0x00134d40` `FUN_00134d40` | 46 | 16 | 22 | 13 |
| `0x00149370` `AGameInfo_execLoadSaveGame` | 4 | 2 | 3 | 0 |
| `0x001347d0` `FUN_001347d0` | 11 | 1 | 6 | 3 |
| `0x00134960` `UGameEngine_InitSpecial` | 11 | 11 | 7 | 0 |
| `0x00073660` `FUN_00073660` | 6 | 0 | 5 | 0 |
| `0x00062ff0` `UObject_FindFunctionChecked` | 7 | 0 | 4 | 2 |
| `0x00063cb0` `UObject_IsValid` | 15 | 0 | 11 | 8 |

`FUN_00134d40` (`0x00134d40`)

* calls (46): `appStrnicmp`, `FUN_0001b260`, `FUN_0001b260`, `FUN_001be450`, `TArray_Size2_Assign`, `dtor_FString`, `FUN_0001b260`, `FUN_001be450`, `TArray_Size2_Assign`, `dtor_FString`, `dtor_FString`, `appSprintf`, `FOutputDevice_Logf`, `KTermActorKarma`, `KTermLevelKarma`, `FUN_00073660`, `FOutputDevice_Logf`, `KInitLevelKarma`, `KInitActorKarma`, `AGameInfo_GetPrivateStaticClass`, `AGameInfo_InitializePrivateStaticClass`, `UObject_FindFunctionChecked`, `FUN_000c4a50`, `UObject_FindFunctionChecked`, `FArray_Realloc`, `FArray_Realloc`, `FArray_Realloc`, `FArray_Realloc`, `FArray_Realloc`, `UObject_IsValid`, `FOutputDevice_Logf`, `FArray_Realloc`, `FArray_Realloc`, `FArray_Realloc`, `AAntiPortalActor_GetPrivateStaticClass`, `AAntiPortalActor_InitializePrivateStaticClass`, `FArray_Realloc`, `FUN_00067280`, `FOutputDevice_Logf`, `UObject_ResetLoaders`, `TArray_Size4_dtor`, `FArray_Realloc`, `TArray_Size2_dtor`, `FOutputDevice_Logf`, `dtor_FString`, `FOutputDevice_Logf`
* globals: `LoadSaveGameInfo` at `0x00135064`, `PostLoadSavedGame` at `0x001350df`
* literals (13): `TRAVEL_`, `Auto`, `defaultdevice`, `defaultdevice`, `%s%s`, `[VL:LOADGAME]: Loading save game: %s`, `[VL:LOADGAME]: Loading save game: POST LOAD INIT`, `[VL:LOADSAVE]: Invalid reference to actor: %d`, `[VL:LOADGAME]: Loading save game: COMPLETE`, `[VL:LOADGAME]: Loading save game: FAILED`, `Disconnect`, `[VL:LOADGAME]: Loading save game: FAILED because` (+1 more)
* slots (16): `[ebx+0x10]` x2, `[edx+0x4]` x2, `[edx]` x2, `[edx+0xc]` x1, `[eax+0xb8]` x1, `[edx+0xe8]` x1, `[edx+0x3c]` x1, `[edx+0x8]` x1

`AGameInfo_execLoadSaveGame` (`0x00149370`)

* calls (4): `CastChecked_UGameEngine`, `FUN_00134d40`, `FArray_Realloc`, `TArray_Size2_dtor`
* slots (2): `[ebp+0x6313e8]` x1, `[0x006314f0]` x1

`FUN_001347d0` (`0x001347d0`)

* calls (11): `FUN_0001b260`, `FUN_0001b260`, `FUN_001be450`, `dtor_FString`, `dtor_FString`, `appSprintf`, `FOutputDevice_Logf`, `FUN_0001b260`, `FUN_001be7d0`, `dtor_FString`, `dtor_FString`
* literals (3): `defaultdevice`, `%s%s`, `[VL:DELGAME]: Deleting save game: %s`
* slots (1): `[edx+0x10]` x1

`UGameEngine_InitSpecial` (`0x00134960`)

* calls (11): `FUN_0001b260`, `appMD5Init`, `FUN_00058a80`, `FUN_00058b40`, `FString_Printf`, `FUN_000192a0`, `FArray_Realloc`, `TArray_Size2_dtor`, `FArray_Realloc`, `FArray_Realloc`, `TArray_Size2_dtor`
* slots (11): `[edx+0x2c]` x3, `[eax+0x28]` x3, `[eax]` x2, `[eax+0x4]` x1, `[edx+0x4]` x1, `[edx+0x8]` x1

`FUN_00073660` (`0x00073660`)

* calls (6): `thunk__wcslen`, `UObject_BeginLoad`, `UObject_GetPackageLinker`, `Cast_ULinkerLoadGame`, `ULinkerLoad_LoadAllObjects`, `UObject_EndLoad`

`UObject_FindFunctionChecked` (`0x00062ff0`)

* calls (7): `UObject_FindObjectField`, `appStaticString1024`, `appSprintf`, `thunk__wcslen`, `UObject_GetPathName`, `thunk__wcscpy`, `FOutputDevice_Logf`
* literals (2): `None`, `Failed to find function %s in %s`

`UObject_IsValid` (`0x00063cb0`)

* calls (15): `FUN_00057440`, `FUN_00057440`, `appStaticString1024`, `appSprintf`, `thunk__wcslen`, `UObject_GetPathName`, `FUN_00057440`, `FUN_00057440`, `UObject_GetFullName`, `FUN_00057440`, `FUN_00057440`, `UObject_GetFullName`, `FUN_00057440`, `UObject_GetFullName`, `FUN_00057440`
* literals (8): `NULL object`, `Invalid object index %i`, `This is: %s`, `Empty slot`, `This is: %s`, `Other object in slot`, `Other is: %s`, `This is: %s`

**The name table.** 290 startup names are paired to their store, and the three `PLAN.md` already stated come back at their own rows: `LoadSaveGameInfo` row 118 -> `0x007ab180`, `PostLoadSavedGame` row 176 -> `0x007aafd8`, `PreSaveGame` row 189 -> `0x007ab408`.
<!-- /generated:load-binding -->

## The slot the load dispatches through: `+0x10` is the two-argument `ProcessEvent`, and `Actor` overrides it

`inventory/class_event_slot.csv` (`make class-slot-census`) reads the dword at a chosen offset of every
one of the 492 tables `inventory/xbe_class_tables.csv` bounds, joins each row to the class that owns the
table and to its parent, and groups the classes by body. At `+0x10` (slot 4) the 492 tables hold **two**
bodies and nothing else:

| body | bytes | tables | classes |
|---|---:|---:|---|
| `0x0004c4a0` `Core` | 847 | 327 | every class **not** under `Actor` |
| `0x000c4f30` `Engine` | 36 | 165 | `Actor` and every class below it |

**`0x0004c4a0` is `ProcessEvent(Function, Parms)`, the two-argument dispatcher.** The frame it is entered
with is `this` in `ecx`, `UFunction*` at `[ebp+8]`, `void* Parms` at `[ebp+0xc]` — the shape `0x000c4f30`
inherits when it does not tail-jump. It starts from the same `GIsRunning` global `0x0004bf20` reads
(`0x005fe104`, "skip the whole dispatch when the engine is not running"), and it special-cases a native
whose index (`Function+0x20`) is in `0x12c..0x16b` by testing one bit of a 64-bit mask held one object out.
For a script function (`iNative == 0` at `Function+0x84`) it builds the frame the script body expects
(vtable `0x004d9618`, `Node = Function`, `Locals` sized from `Function+0x40` and zeroed, the parm block
copied in), calls `Function->Func` (`Function+0x90`), copies the return value back into `Parms`, and then
walks the out-parameter chain at `Function+0x6c` calling `+0xc0` on each — `CopyCompleteValue`'s shape. A
native (`FunctionFlags & 0x400`) goes through the receiver's own `+0x1c` slot instead. Around all of it it
keeps a recursion counter (`0x005fe13c`), reads `rdtsc` at depth 1, and logs `BEGIN %s %s` / `END   %s %s`
at line 900 when the profiling global is set, which is why the body carries five calls to the log wrapper
`0x00057440`.

So both slots are `ProcessEvent`, and they are different functions: `+0x54` is `0x0004bf20`, the
four-argument form (`Function`, `Parms`, `Result`) that `docs/NATIVE_VM.md` §4.3 already documents, holds
in **492 of 492** tables and is overridden by nobody; `+0x10` is the two-argument form and has exactly one
override.

**The override is `Actor`'s, and it is a gate, not a behaviour.** `0x000c4f30` reads a pointer at
`this+0xa0`; if that pointer is null, or the byte at its `+0x548` has bit 3 clear, or the global at
`0x005fe12c` is non-zero, it returns at once — `ret 0xc`, three dwords, `this` and the two arguments it
never passed on. Otherwise it tail-jumps `0x0004c4a0` with the arguments untouched. The class set is what
makes this a measurement rather than a guess: **all 165** tables carrying it are `Actor` or below it, and
no non-actor class carries it. `GameInfo` is the one actor-class row whose parent edge is `no-edge` in
`inventory/class_table_parent_edges.csv`; its `script_super` is `Info`, which is why the census takes the
`extends` header as the fallback.

**What that settles for a load.** The loader raises `LoadSaveGameInfo` (on the level's `GameInfo`) and
then `PostLoadSavedGame` (per surviving actor) through `+0x10`, so it is calling the ordinary two-argument
event dispatcher and not an engine private path. And because the receiver of `PostLoadSavedGame` is an
actor, every one of those dispatches passes through `Actor`'s gate: an actor whose `+0xa0` object is
missing, whose `+0x548` byte has bit 3 clear, or which is raised while `0x005fe12c` is non-zero, **receives
nothing and reports nothing** — the gate returns normally, so the loader's loop counts a success. The
file's property stream still positions the object; only the script event that would follow it is dropped.
That is the shape to look for when a load restores the world and leaves the pawns where the file put them.

## The gate's three operands (2026-11-30)

`inventory/actor_gate_operands.csv` (`make gate-operands`, tool `tools/gate-operands.py`) reads the gate's own
body from its first byte, then censuses each operand where the image touches it: the **stores** to `+0xa0`
(a displacement alone is not a field — 38 unrelated bodies store to `+0xa0`), every form that touches
`+0x548` — byte or dword, `test`, `cmp`, `inc`, `or`, `mov`, and the `test [reg+0x548],imm` the shared
decoder reports with its operands left opaque, whose width and immediate the tool re-reads from the bytes —
and every absolute reference to `0x005fe12c` with its store's immediate. 16,909 symboled bodies, 17 the
decoder cannot finish.

**`Actor+0xa0` is `Level`, the `LevelInfo` actor.** Three measurements agree. The script declaration says so:
`inventory/class_properties.csv` carries `Actor.Level` as a `UObjectProperty` of type `LevelInfo`, flagged
`Const`. The store census shows only one body storing an actor's `+0xa0` from a level: `0x00159a1b` inside
`Engine_UnLevAct` (`ULevel::SpawnActor`, `0x00159720`, 1,579 bytes), whose assignments match stock UT2004
`Engine/Src/UnLevAct.cpp` line for line — `Tag = Class->GetFName()`, `Region = FPointRegion(GetLevelInfo())`,
then `Level = GetLevelInfo()` (= `Actors(0)`) at `[esi+0xa0]` and `XLevel = this` at `[esi+0xa4]` six bytes
later. And `Const` is why: one writer in the whole image, in the body that makes the actor.

**`0x005fe12c` is the garbage collector's purge latch, not a per-load counter.** It has four references. Two
are stores inside `FUN_00066750` (624 bytes): `1` at `0x0006679d`, `0` at `0x0006693e`, and the same body
carries the literals `Purging garbage` (`0x004ddf28`) and `Not purging garbage` (`0x004ddf48`) — it is
`CollectGarbage`, setting the flag for the object walk and clearing it after. The two readers are the gate
(`0x000c4f43`) and `SkeletalMesh_vt10` (`0x00226030`). So the gate's third refusal is "an event raised while
the collector is purging".

**`+0x548` is not a level-side bool, and the census refutes it rather than naming it.** Eighteen sites touch
it: five writers, eight tests, four loads and one SSE load. No site anywhere stores a **byte** there. The
writers are `or dword [eax+0x548],0x8` in `Core_UnClass` (`0x001472e1`), `mov [esi+0x548],0` twice
(`0x00082f58`, `0x000853df`) and `inc dword` twice (`0x00082b9d`, `0x000854b3`), and one reader compares the
whole dword against `0xa` (`0x000852b0`) — a counted field with flag bits, not a script `bool`. Five bit
reads: bit 3 at the gate (`0x000c4f3a`), at `0x00085612`, in `Core_UnClass` (`0x00146ff0`) and in
`Engine_UnOctree` (`0x00186eb5`); bit 4 at `0x00166ed1`; bit 5 at `0x0008f644`. One site is a 16-byte SSE
load (`0x000e7e47`, `BeamEmitter_vt36`) — a different class's field at the same displacement, which is the
caveat the `+0xa0` census makes concrete: a displacement is not a field until a body names its receiver. What
the gate reads is **bit 3 of that dword**; the field has no name in any shipped package.

What the three together say: the gate refuses when there is no level to belong to, while the collector is
purging, or when the level object's `+0x548` bit 3 is clear. The first two are engine state, so a load that
runs normally passes both; the third is the one a load can change, and it is a bit on the `LevelInfo` —
the very class whose own `PostLoadSavedGame` this page measures below.

<!-- generated:gate-operands -->
**The gate's body, decoded from its own start.** Every decision names one of the three operands; the
tail jump at `0x000c4f4c` lands on the two-argument `ProcessEvent` `0x0004c4a0`.

**`field +0x0a0` — 38 site(s): store 38.**

| site | function | module | form | width | immediate | instruction |
|---|---|---|---|---:|---|---|
| `0x0004c2f4` | UObject_CallFunction | Core | store | 4 | - | `mov [ebx+0xa0],esi` |
| `0x000672af` | FUN_00067280 | (unnamed) | store | 4 | - | `mov [edx+0xa0],esi` |
| `0x0007604c` | ctor_Linker | Core | store | 4 | - | `mov [esi+0xa0],edi` |
| `0x000c6bfd` | AActor_ScriptInit | Engine | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x000f9548` | Engine_UnCamera | Engine | store | 4 | - | `inc [esi+0xa0]` |
| `0x00109acc` | ctor_ActorChannel | Engine | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x00127933` | FUN_001278a0 | (unnamed) | store | 4 | - | `mov [eax+0xa0],ecx` |
| `0x00159a1b` | ULevel_SpawnActor | Engine | store | 4 | - | `mov [esi+0xa0],edx` |
| `0x0016929b` | ctor_LodMesh | Engine | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x0017a7a8` | FUN_0017a780 | (unnamed) | store | 4 | - | `mov [eax+0xa0],ecx` |
| `0x001f6cae` | Engine_UnRenderUtil | Engine | store | 4 | - | `mov [edx+0xa0],ecx` |
| `0x00216065` | AActor_execCopyObjectToClipboard | Engine | store | 4 | - | `mov [esi+0xa0],ebx` |
| `0x00216122` | AActor_execCopyObjectToClipboard | Engine | store | 4 | - | `mov [esi+0xa0],edx` |
| `0x00253faf` | FEngineStats_Init | (other named) | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x0025fabf` | FUN_0025fa20 | (unnamed) | store | 4 | - | `mov [esi+0xa0],edi` |
| `0x0028bc54` | UVertMeshInstance_GetFrame | Engine | store | 4 | - | `mov [ebx+0xa0],eax` |
| `0x0028f121` | ctor_VertMeshInstance | Engine | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x00297d4c` | ctor_StreamTag | Engine | store | 4 | - | `mov [esi+0xa0],ebx` |
| `0x002b116b` | FD3DStats_Init | (other named) | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x002e58e6` | UFractalTexture_Prime | Fire | store | 1 | - | `mov byte [esi+0xa0],eax` |
| `0x0031b2bd` | USGScreenDOF_PostRender | stargategame | store | 4 | - | `mov [ecx+0xa0],edx` |
| `0x00349a13` | ?OutputProcess@CNetworkQueue@XHVNamespace@@QAEJPAEPAK@Z | (other named) | store | 4 | 0x1 | `mov [ebx+0xa0],imm` |
| `0x00349a6b` | ?OutputProcess@CNetworkQueue@XHVNamespace@@QAEJPAEPAK@Z | (other named) | store | 4 | 0x0 | `and [ebx+0xa0],imm` |
| `0x0034e129` | _prvDecodePacketHeader | (other named) | store | 4 | - | `mov [esi+0xa0],ecx` |
| `0x003547b4` | _prvShiftEncodeStatus | (other named) | store | 4 | - | `mov [edi+0xa0],eax` |
| `0x00354a5e` | _load_encode_memory | (other named) | store | 4 | - | `mov [esi+0xa0],eax` |
| `0x00381616` | MdtBodyReset | (other named) | store | 4 | - | `mov [ecx+0xa0],eax` |
| `0x00384a4a` | MdtUnpackForces | (other named) | store | 4 | - | `mov [edx+0xa0],ecx` |
| `0x00384b9f` | MdtUnpackForces | (other named) | store | 4 | - | `mov [ecx+0xa0],ebp` |
| `0x00384f4c` | FUN_00384ee0 | (unnamed) | store | 4 | - | `mov [ecx+0xa0],eax` |
| `0x00384fa9` | FUN_00384ee0 | (unnamed) | store | 4 | - | `mov [ecx+0xa0],eax` |
| `0x00385005` | FUN_00384ee0 | (unnamed) | store | 4 | - | `mov [ecx+0xa0],eax` |
| `0x0038506d` | FUN_00384ee0 | (unnamed) | store | 4 | - | `mov [ecx+0xa0],eax` |
| `0x003850df` | FUN_00384ee0 | (unnamed) | store | 4 | - | `mov [ecx+0xa0],eax` |
| `0x003dd644` | FUN_003dd5e0 | (unnamed) | store | 4 | - | `mov [eax+0xa0],ecx` |
| `0x003dd6bd` | FUN_003dd5e0 | (unnamed) | store | 4 | - | `mov [eax+0xa0],edx` |
| `0x003dd704` | FUN_003dd5e0 | (unnamed) | store | 4 | - | `mov [eax+0xa0],edx` |
| `0x003dd755` | FUN_003dd5e0 | (unnamed) | store | 4 | - | `mov [eax+0xa0],edx` |

**`field +0x548` — 18 site(s): load 4, other 1, store 5, test 8.**

| site | function | module | form | width | immediate | instruction |
|---|---|---|---|---:|---|---|
| `0x00082b9d` | AxEmitter_Render | Engine | store | 4 | - | `inc [edi+0x548]` |
| `0x00082f58` | FUN_00082f40 | (unnamed) | store | 4 | - | `mov [esi+0x548],ebx` |
| `0x000852b0` | AxEmitter_Tick | Engine | test | 4 | 0xa | `cmp [esi+0x548],imm` |
| `0x000853c3` | AxEmitter_Tick | Engine | load | 4 | - | `mov eax,[esi+0x548]` |
| `0x000853df` | AxEmitter_Tick | Engine | store | 4 | - | `mov [esi+0x548],ebx` |
| `0x000854b3` | AxEmitter_Tick | Engine | store | 4 | - | `inc [esi+0x548]` |
| `0x00085612` | AxEmitter_PostBeginPlay | Engine | test | 1 | 0x8 | `test [eax+0x548]` |
| `0x0008f644` | KTickLevelKarma | (other named) | test | 1 | 0x20 | `test [edx+0x548]` |
| `0x000c4f3a` | AActor_ProcessEvent | Engine | test | 1 | 0x8 | `test [eax+0x548]` |
| `0x000dad1d` | AGameReplicationInfo_GetOptimizedRepList | Engine | load | 4 | - | `mov edx,[ecx+0x548]` |
| `0x000dad27` | AGameReplicationInfo_GetOptimizedRepList | Engine | test | 4 | - | `cmp edx,[ecx+0x548]` |
| `0x000e7e47` | UBeamEmitter_SpawnParticle | Engine | other | - | - | `0f 10 [esi+0x548]` |
| `0x00146ff0` | Core_UnClass | Core | test | 1 | 0x8 | `test [edi+0x548]` |
| `0x001472e1` | Core_UnClass | Core | store | 4 | 0x8 | `or [eax+0x548],imm` |
| `0x0015d969` | ULevel_WelcomePlayer | Engine | load | 4 | - | `mov ecx,[edx+0x548]` |
| `0x0015d9d5` | ULevel_WelcomePlayer | Engine | load | 4 | - | `mov ecx,[edx+0x548]` |
| `0x00166ed1` | ULevel_Tick | Engine | test | 1 | 0x10 | `test [esi+0x548]` |
| `0x00186eb5` | FCollisionOctree_AddActor | Engine | test | 1 | 0x8 | `test [eax+0x548]` |

**`global 0x005fe12c` — 4 site(s): load 2, store 2.**

| site | function | module | form | width | immediate | instruction |
|---|---|---|---|---:|---|---|
| `0x0006679d` | UObject_PurgeGarbage | Core | store | 4 | 0x1 | `mov [0x005fe12c],imm` |
| `0x0006693e` | UObject_PurgeGarbage | Core | store | 4 | 0x0 | `mov [0x005fe12c],imm` |
| `0x000c4f43` | AActor_ProcessEvent | Engine | load | - | - | `mov eax,[0x005fe12c]` |
| `0x00226030` | USkeletalMesh_Destroy | Engine | load | - | - | `mov eax,[0x005fe12c]` |
<!-- /generated:gate-operands -->

## Who the load's two events reach (2026-11-30)

The loader raises `LoadSaveGameInfo` once on the level's `GameInfo` and `PostLoadSavedGame` on every surviving
actor. Both are `event`s, so a class only reacts if its own chain declares one; `inventory/savegame_events.csv`
(`make savegame-events`, tool `tools/savegame-events.py`) reads every declaration out of the `ScriptText` the
packages ship (2,319 classes, `$WORK/scripts-dedup`), resolves each class's script parent, and separates a
first declaration from an override. Comments are stripped first: `Controller.uc` carries an earlier revision
of its body inside `/* */`, and counting it would report two bodies where the compiler saw one.

**Two declarations, eighteen overrides, and every row is an actor class.** `Actor` declares
`PostLoadSavedGame` with an empty body, so the base is a no-op: an actor that does not override it gets nothing
either way. Seventeen classes override it — fifteen chain `Super`, and two do **not**: `GravCraneLifter` and
`KarmaTowActor` therefore drop the parent's work as well as adding their own. `LoadSaveGameInfo` has one
declaration (`GameInfo`, empty — it is a hook, not a behaviour) and one override (`StoryModeGame`), which also
does not chain `Super`.

**That closes the gate question from both ends.** Because every declaring class is under `Actor`, every one
of these dispatches travels the gated `+0x10` slot: a class whose gate refuses loses its only post-load
callback, silently, and the loader counts a success. And the `LevelInfo` is one of the eighteen — the level
itself has a post-load body, running through a slot that consults a bit on the level object.

<!-- generated:savegame-events -->
**Every declaration of the loader's two events, and whether it chains `Super`.** `form` is
`override` when a class in the declaring class's own script chain declares the same event, so the
loader's dispatch reaches a body only at the leaves that declare it; `actor` marks the rows the
gated `Actor` `+0x10` slot stands in front of.

**`LoadSaveGameInfo` — 2 class(es), 2 under `Actor`, 0 chain `Super`.**

| class | package | form | actor | Super | line |
|---|---|---|---|---|---:|
| `GameInfo` | Engine | declare | yes | no | 277 |
| `StoryModeGame` | StargateGame | override | yes | no | 47 |

**`PostLoadSavedGame` — 18 class(es), 18 under `Actor`, 15 chain `Super`.**

| class | package | form | actor | Super | line |
|---|---|---|---|---|---:|
| `Actor` | Engine | declare | yes | no | 1417 |
| `BotBase` | StargateGame | override | yes | yes | 167 |
| `Carter` | StargateContent | override | yes | yes | 18 |
| `Controller` | Engine | override | yes | yes | 631 |
| `ExplosiveMeshActor` | StargateGame | override | yes | yes | 23 |
| `GoaAutoTurretController` | StargateContent | override | yes | yes | 22 |
| `GravCraneConsole` | StargateGame | override | yes | yes | 28 |
| `GravCraneLifter` | StargateGame | override | yes | no | 45 |
| `Jackson` | StargateContent | override | yes | yes | 20 |
| `KActor` | Engine | override | yes | yes | 46 |
| `KarmaTowActor` | StargateGame | override | yes | no | 29 |
| `LevelInfo` | Engine | override | yes | yes | 342 |
| `ONeill` | StargateContent | override | yes | yes | 21 |
| `Pawn` | Engine | override | yes | yes | 2464 |
| `PlayerReplicationInfo` | Engine | override | yes | yes | 140 |
| `StargatePlayer` | StargateGame | override | yes | yes | 153 |
| `StargateWeapon` | StargateGame | override | yes | yes | 271 |
| `Tealc` | StargateContent | override | yes | yes | 16 |
<!-- /generated:savegame-events -->

## Whose `+0x548` the gate reads (2026-11-30)

The gate section above ends on a displacement with no name. `inventory/actor_gate_operands.csv` counts the
sites; it cannot say whose object each one is reading, because a displacement is not a field.
`tools/gate-field-owners.py` (`make gate-field-owners`, artifact `inventory/gate_field_owners.csv`) asks the
class tables instead: `inventory/class_virtual_overrides.csv` names the class that installs each body, so a
body with a row is a virtual method of those classes, its receiver is an instance of one of them, and the
deepest common ancestor of those classes is an upper bound on where the field can be declared.

The eighteen sites split six ways (`verdict` in the artifact):

| verdict | sites | reading |
|---|---:|---|
| `single-class` `xEmitter` | 5 | `FUN_000850e0` is `xEmitter`'s override of `Actor` slot 35 (`Actor`'s own body is `0x00164470`) and `FUN_00085600` is its slot 76; both read `this+0x548`. |
| `single-class` `GameReplicationInfo` | 2 | `FUN_000d92f0`, `GameReplicationInfo`'s override of `ReplicationInfo` slot 30. |
| `single-class` `BeamEmitter` | 1 | `BeamEmitter_vt36`, the 16-byte SSE load. |
| `single-class` `Actor` | 1 | the gate itself (`0x000c4f3a`) — the only site that reaches the field through **another object** (`[this+0xa0]`). |
| `common-ancestor` `Object` | 2 | `Core_UnClass`'s two sites: that body is the parent row of slots 64/110 for `Actor` and its subclasses **and** the child of `GameEngine` slot 57, so its receiver may be either and the tables do not decide. |
| `no-table-row` | 7 | internal helpers `FUN_00082a20`, `FUN_00082f40`, `FUN_0008f610`, `FUN_0015d910` (x2), `FUN_00166d10` and `Engine_UnOctree` are not slot bodies, so the tables name no receiver for them. |

So **nine of the eighteen sites are methods of an `Actor` subclass** (`Actor`, `xEmitter`,
`GameReplicationInfo`, `BeamEmitter`), and their deepest common ancestor is `Actor`: the dword is an
`Actor`-side displacement that every actor carries, and the gate is testing **the level actor's copy** of it,
not a level-only field. That is why the reading kept sliding — the one site that goes through `Actor+0xa0` and
the eight that read their own `this` are the same field, and only the gate's receiver happens to be the
`LevelInfo`. It also explains the census's mixed forms: the dword is a counter to the emitter (`inc`, then
`cmp …,0xa`, `… < 0xb`, and zeroed) and a flag word to the bodies that test bits 3, 4 and 5 of it.

The *name* is still not ours to read. `Actor` is native, its members are declared in the header the build was
compiled against rather than in the package, and the packages carry no property offsets, so nothing shipped
places a named property at that displacement. A name has to come from that header or from a guest read of the
class's property list — not from another body of the load path.

## What a checkpoint writes, against what its class declares (2026-11-30)

PLAN 6.4 needs the writer's rule and the reader side cannot supply it: `inventory/sgs_schema.csv` says which
tags the nine files carry, `inventory/class_properties.csv` says what each class declares, and nothing joined
them — the schema names inherited properties (`APCM60GunAmmo,Level` is `Actor.Level`), so a join has to walk
the class chain. `tools/checkpoint-schema-coverage.py` (`make checkpoint-schema`, artifact
`inventory/checkpoint_schema_coverage.csv`) does that walk dump-free and classifies every declared property of
every class that appears in a checkpoint.

**A checkpoint writes 4.1% of what its objects declare, and the property flags explain less than a third of the
omissions.** The 96 classes the nine files export have **38,235** (class, property) pairs on their chains and
**1,576** of them carry a tag in at least one file. Of the 36,659 that do not, **1,987** are `Transient`,
**2,658** `Config`, **5,707** `Const`, and **26,307** carry none of those three flags. Three controls hold in
the same run: every written tag's property is declared somewhere on its class chain (0 exceptions), no
`Transient` property is written (0), and the instances the walk places are the corpus's own **19,080** to the
unit — so the population is all of it, not a sample.

**The written set has the shape of a delta, not of a filter.** Per declared pair the share written falls with
the kind's size: `UObjectProperty` 601 of 3,988 (15.1%), `UStructProperty` 412 of 3,409 (12.1%),
`UFloatProperty` 196 of 6,317 (3.1%), `UIntProperty` 61 of 1,327 (4.6%), `UNameProperty` 104 of 2,113 (4.9%),
`UBoolProperty` 112 of 16,215 (0.7%), `UByteProperty` 21 of 2,477 (0.8%), and `UDelegateProperty` /
`UPointerProperty` 0 of 109. A writer that emitted every non-transient property would carry ~34,000 tags;
the nine files carry 19,080 in all and the largest (`C_M12A_Mission 12 - Checkpoint 1.sgs`) 3,217 over 218
objects-with-tags, about fifteen per object. The rule that fits that shape is "write the property whose value
differs from the class default": a `false` bool, a zero float or a `None` reference *is* the default and needs
no tag, which is exactly the order the kinds come in.

That was a hypothesis with a stated test; it is measured in *The delta, measured per tag* below, and the
measurement corrects one clause of it. An "unwritten sample as control" cannot be a control: the file carries
no value for a property it does not tag, so what is testable is the *other* direction — a written tag whose
value equals its class default, which the rule forbids. The discipline a rebuilt *reader* needs stands: start
from the class default and apply only the tags the file carries.

## The delta, measured per tag (2026-11-30)

The section above left the write rule as a hypothesis with a join for its test. `tools/checkpoint-defaults-join.py`
(`make checkpoint-defaults`) makes that join: for each of the 18,967 property tags the nine files carry it walks
the export's class chain to the nearest class whose own defaults block tags the same property, and compares the
two values canonically — names as strings, an object reference as the class and object it names, a struct field
by field — because the two sides sit in different packages and the same value has a different index in each. Where
no ancestor tags the property the default is the **type's zero**, and that is a measurement rather than a gap: a
serializer omits a zero tag, so absence *is* the value.

The rule survives where it was falsifiable. No bool, byte, name, number, string, struct or array tag in any of
the nine files carries its type's zero against a non-zero default, and the 25 tags that repeat a non-zero default
(`AccelRate` nine, `MinPlayers` nine, `KParams` seven) are the whole counterexample population — 0.13% of the
stream, not a pattern. But 1,744 tags (9.2%) equal their class default, and **1,719 of those are object
references written as `None`**: `PhysicsVolume` on all 1,407 actors that carry it, then `HeadVolume` 83,
`InitialRoster` 41, `Base` 29. That is not the rule failing; it is what the rule looks like when the value it
must write is a reference the file cannot name — the target is a level object that the checkpoint does not
export, so the tag is written with index 0 rather than dropped. A rebuilt *writer* therefore has to reproduce a
null reference tag, which the "omit what equals the default" reading would lose.

Two candidate baselines fit that residue and this artifact cannot separate them: the class default with an
unnameable reference, or the **map's placed value** for the same actor (a checkpoint snapshots a level, so an
actor's baseline may be where the editor left it, not where its class ships it). The join's own numbers do not
decide between them — both predict the nulls — and the discriminator is the `.unr`'s block for the same actor,
which is read in *The map's block for the same actor* below: the placed baseline is excluded, and most of the
nulls are a property the serialiser tags whatever its value.

The tag order is measured on the same parse, and it is a property of the class rather than of the instance:
**36,993 of 37,009 pairs** of blocks that instantiate the same class and share two or more tags put those tags in
the same relative order (16 pairs disagree), so the 1,460 blocks are not 1,460 orderings. Against a reference the
ordering is *closer to* the class's defaults-block order than to its declaration list, and neither reproduces it:
263 of the 431 blocks with two orderable tags are an increasing subsequence of the chain's defaults-block order,
and 0 of those 431 (45 of all 1,460 on its own wider matched set) of the declaration order. Only 2,803 of the
19,080 block tags are orderable this way, because a tag naming a property no block tags has the type's zero for a
default and so has no position in either reference — which is also why this column cannot be pushed further
without a second witness — the maps' own blocks for the same class, scored below, reproduce the order on every
block.

<!-- generated:checkpoint-defaults-join -->

**1,744 of the 18,967 property tags a checkpoint writes are the class's own default; 17,223 differ from it.**

`tools/checkpoint-defaults-join.py` (`make checkpoint-defaults`) joins the two sides per tag: each written value is compared, canonically -- names as strings, object references as the class and object they name, structs field by field, because the two sides sit in different packages and the same value has a different index in each -- with the value its class would carry with no tag. That default is the nearest ancestor's defaults-block tag (`chain`), or the type's zero when no ancestor tags the property (`absent`: a serializer omits a zero, so absence *is* the zero). A class no block can be located for is `no_block`, not a zero.

| default source | tags | equal to the default | differs | unknown |
|---|---:|---:|---:|---:|
| `chain` | 1,744 | 25 | 1,719 | 0 |
| `absent` | 17,223 | 1,719 | 15,504 | 0 |
| `no_block` | 0 | 0 | 0 | 0 |

| kind | written | equal | differs | unknown | writes the type's zero |
|---|---:|---:|---:|---:|---:|
| `Array` | 264 | 0 | 264 | 0 | 0 |
| `Bool` | 1,041 | 0 | 1,041 | 0 | 163 |
| `Byte` | 168 | 0 | 168 | 0 | 32 |
| `Float` | 2,060 | 9 | 2,051 | 0 | 45 |
| `Int` | 542 | 9 | 533 | 0 | 20 |
| `Name` | 1,508 | 0 | 1,508 | 0 | 0 |
| `Object` | 7,179 | 1,726 | 5,453 | 0 | 1,719 |
| `Str` | 316 | 0 | 316 | 0 | 0 |
| `Struct` | 5,889 | 0 | 5,889 | 0 | 4 |

The equal population is not a scatter of repeated defaults. **1,719 of the 1,744 equal tags are object references written as `None`**, and 18 are numbers that repeat a non-zero default (`AccelRate` 9, `MinPlayers` 9). The null references are dominated by `PhysicsVolume` 1,407, `HeadVolume` 83, `InitialRoster` 41, `Base` 29, `SavedTrigger` 20, `MoveTarget` 18.

**The rule fails on 25 tags, not on the zero population it was named for.** A written tag that carries its type's zero is not a counterexample when the class default is non-zero -- and that is every one of the **1,983** zero-valued tags here: 1,719 of them are object references written as `None`, and the rest are a `false` bool, a `0` number or a zero struct against a non-zero default, which is the delta rule working. The true counterexamples are the 25 tags that repeat a non-zero default: `AccelRate` 9, `MinPlayers` 9, `KParams` 7.

**The tag order is one order per class, and it is closer to the defaults block than to the declaration list but is neither.** Of the 37,009 pairs of blocks that instantiate the same class and share two or more tags, **36,993 (100.0%) put those tags in the same relative order** -- so a class has one serialisation order and the file's 1,460 blocks are not 1,460 orderings.

Against the candidate references it is 263 of the 431 blocks with two orderable tags on the chain's defaults-block order and 0 (0.0%) on the chain's declaration order (45 of all 1,460 blocks score that way on its own, wider, matched set). Both columns score the same blocks against the same sequence: the writer walks the object's property list and the defaults block was serialised by that same walk, so the default's own order is the witness the declaration order -- which the section above had already tested and rejected in four variants -- cannot be. Only 2,803 of the 19,080 block tags are orderable this way, because a tag naming a property no block tags has the type's zero for a default and therefore no position in either reference; both matched counts are columns in `inventory/checkpoint_tag_order.csv`, and the maps' own blocks for the same class are the next reference to try.

The blocks the join reads are the committed ones: 37 classes supply a `chain` default and every one carries the tag count `inventory/class_defaults_per_class.csv` records for it (37 agree), while the walk sees **19,080 tags**, the corpus total the independent parser reads.

<!-- /generated:checkpoint-defaults-join -->

**Next.** The writer's baseline is the one open question this measurement sharpens rather than settles: the
map's block for the same actor decides between "class default" and "as placed", and it is a `.unr` read this
repository already has a locator for. The tag order then needs the same witness to go past 263 of 431. Both are
made in the section below, from the map's own block.

## The map's block for the same actor: the baseline, the zero references and the order (2026-11-30)

The delta join above measures every written tag against its **class default** and cannot tell that baseline from
the actor's **placed value**: a checkpoint snapshots a level, so "unchanged since the editor placed it" is the
other rule that would leave the tags the join cannot explain. The `.unr` the checkpoint belongs to holds that
second witness — the same engine serialising the same class through the same property walk, written at placement
time — and the reference census above already matches a checkpoint's exports to it by name and class.

`tools/checkpoint-map-baseline.py` (`make checkpoint-map-baseline`, five artifacts) reads that block for every
matched actor and compares the two tag by tag. The locators are the ones the corpus owns rather than a new reader:
the checkpoint side is `checkpoint-refs.py`'s schema clause and the map side is `prop-stream.find_block`, which
takes the placed actor's native prefix into account (`record_class`, the `2*w + 13` prefix record). `find_block`
answers the *locator's* parse — names, types and widths, no value — so the comparison re-reads the located block
with its values (`decoded_block`). That step is the difference between this section and its first version: with
the values off, every reference on the map side canonised as `None`, and a 1,712-tag artefact read as a
population of default-valued writes. All 407 blocks here, and all 121,884 of the corpus's, decode.

**What the map settles.** It excludes the placed baseline outright: **3,153 tags are byte-for-byte what the level
placed and differ from the class default**, so a writer that suppressed unchanged values would have dropped every
one of them. It settles the order too: **407 of 407 blocks order their shared tags exactly as the map's block for
the same actor does**, against 263 of 431 on the defaults block, so the order is the class's property-list order
and it is readable from any map instance rather than derivable from the defaults alone. And the equal-to-default
population turns out to be one thing: **443 written tags carry index 0**, and the map's block says what the value
was — 418 place the level's own `DefaultPhysicsVolume4` (56 bytes, not an export of the save file) and 25 are
properties a class assigns at run time (`Mover.SavedTrigger`, `Mover.Base`, `StaffCannon.Base`,
`AlkeshBomber.TransportRings`). The tag is written because the runtime value differs from the class default; a
package can only carry an index into its own tables, so an unexported target and a cleared field both land on 0,
and the file cannot tell a reader which it was. A rebuilt writer must reproduce the zero tag either way.

**The residue is one property and one comparison.** Seven `KParams` tags on the `Hummvee` (one per mission) are
the only rows where the checkpoint's own object, the map's placed object and the class default all resolve to
`KarmaParamsRBFull'KarmaParamsRBFull0'` — the engine names a Karma params object after its class with a counter —
while serialising to 121, 91 and 92 bytes. The `(class, name)` key is the loader's binding rule and not an
identity, so the census reports those rows as `ambiguous-name` instead of deciding them; the sizes prove the
objects differ. Every other row decides, and `both-default` is 0: there is no tag left whose value equals both
the class default and the placed value.

**The binder's name is a check, not a search.** All 664 names a checkpoint takes from its map occur there exactly
once, so a load can bind an export to a level object by name and verify the class; the 12 maps that do carry
duplicate export names never duplicate one on an object a checkpoint names. That is the name-and-class contract
PLAN 6.4 asks for, and it holds for the 257 matched exports that hold no serialised data as well as for the 407
whose two blocks were compared here.

<!-- generated:checkpoint-map-baseline -->

**The writer's baseline is the class default. Of the 5,579 tags on the 407 actors whose map block can be read, 3,153 carry exactly the value the level placed and a different value from the class default -- a writer measuring against placement would have dropped every one of them.**

`tools/checkpoint-map-baseline.py` (`make checkpoint-map-baseline`) reads the `.unr` block for every checkpoint export the reference census already matched by name and class, locates it with the map-side locator (`prop-stream.find_block`, which knows a placed actor's native prefix), and **re-reads the located block with its values decoded**: `find_block` answers the locator's name/type/width parse and no value, so comparing that parse canonised every reference on the map side as `None` and turned a 1,712-tag artefact into a population. All 407 of 407 map blocks decode, and the two blocks are then compared tag by tag in the class-default join's canonical form -- names as strings, references as the class and object they name, structs field by field. Of the nine files' 1,776 exports, 664 name an object their map also holds and 407 hold serialised data on both sides -- the actors whose two blocks can be compared; 257 of the matched names are of the zero-size exports that carry no block at all, and the other 1,112 exports are the runtime residue with no map object to read.

Each tag gets two readings -- is it its class default, and is it what the map placed -- and the pair is the verdict:

| verdict | tags | what it says about the writer |
|---|---:|---|
| `unchanged-default` | 3,153 | unchanged since placement, yet written -- the placed baseline is excluded |
| `both-default` | 0 | equal to the class default and to the placed value -- no residue left |
| `ambiguous-name` | 7 | an object reference whose name the class's own package gives to a *different* object -- the name binds a load but cannot decide a delta |
| `changed` | 549 | differs from the placed value and from the class default -- a real delta |
| `reset-to-default` | 418 | written 0 where the map placed a real object -- a reference the file cannot name |
| `default-no-placed-tag` | 25 | written 0 where the map tags nothing -- the class assigns the property at run time, and the target is either cleared or outside the export set |
| `no-placed-tag` | 1,427 | the map does not tag this property, so placement equals the class default and nothing about the baseline is decided |
| `unknown-default` | 0 | no defaults block on the class chain -- not counted either way |

**A zero reference means the file cannot name its target, and the map's block says which.** 443 written tags carry a zero reference: 418 where the map placed a real object, 25 where it tagged nothing. In the first group the map's value is the level's own object -- `PhysicsVolume` on every placed actor is `DefaultPhysicsVolume'DefaultPhysicsVolume4'`, 56 bytes, which the checkpoint does not export -- so the runtime value differs from the class default and the file can only write index 0. The busiest pairs are `IntelligentSpawner.PhysicsVolume` 183, `Mover.PhysicsVolume` 105, `Trigger.PhysicsVolume` 46, `SGUseTrigger.PhysicsVolume` 20, `AutosaveCheckpoint.PhysicsVolume` 11. The second group is the properties a class assigns at run time: `Mover.SavedTrigger` (`SavedTrigger = Other;` and `SavedTrigger = None;` are both in `Engine.u`'s own `Mover` text), `Mover.Base` and `StaffCannon.Base`, and `AlkeshBomber.TransportRings` (`= Spawn(class'TransportRings', self, ...)`). There a 0 cannot be told from a field the script cleared or a target outside the export set, and that ambiguity is the file's, not the writer's.

**The 7 `KParams` tags are the one comparison the name cannot make.** Three packages export an object of class `KarmaParamsRBFull` named `KarmaParamsRBFull0` -- the engine names a Karma params object after its class with a counter -- so the cross-package key `(class, name)` calls them equal although they are different objects: 121 bytes in the checkpoint, 91 in the map, 92 in `StargateVehicles.u`. A reference is reported `ambiguous-name` when the class's own package gives the same `(name, class)` to an object of a different size, and these seven are that whole population. The same-key objects are why a rebuilt writer cannot copy the class default's reference and be done: it must export the instance's own object and point the tag at it.

**The tag order is the class's property-list order, and the map's block reproduces it on 407 of 407 blocks.** The previous measurement could only say the checkpoint's order was *closer* to the defaults block (263 of 431 blocks) than to the declaration list (0); scored against the map's own block for the same actor -- the same instance, serialised by the engine at placement -- every block with two or more shared tags is in order. So a rebuilt writer does not have to derive the order: it is readable from any map block of the class, and the defaults block was a *shorter* witness rather than a different rule.

**The binder's name is unique, so the class is a check and not a disambiguator.** None of the 664 names a checkpoint takes from its map is duplicated in that map's export table, although 12 of the 73 maps do carry duplicate export names overall -- none of them on an object a checkpoint names. A load can therefore bind by name and verify the class, and the 257 matched exports that hold no serialised data carry that same name-and-class contract with no block to compare.

**The control: the same rule on the maps, where the editor wrote the file.** Over the 121,884 blocks of all 73 maps (121,884 of them decoded), 184,237 tags take their default from an ancestor's own block and 43 of them equal it, 0.023% of that population, against 25 of 1,744 on the nine checkpoints by the same reading (1.4%): 7 of those are the `ambiguous-name` collision and the other 18 sit on exports no map block can be read for, so where a comparison exists the checkpoint's rule holds without exception. The 776,720 tags whose default is the type's zero (no ancestor tags the property) are the inferred half, and 1,375 of them equal it.

<!-- /generated:checkpoint-map-baseline -->

## A rewritten checkpoint, and a disc that carries it (2026-11-30)

6.4's open half is the acceptance run: a checkpoint the engine loads. The nine shipped files cannot be its subject
-- `tools/sgs-write.py` rebuilds every one of them byte-identically, so "the shipped file loads" says nothing about
the writer. The subject has to be a file only the writer could have produced, and the harness has to be given a
disc that carries it.

**The minimal file that is not the shipped one is one tag's value.** `tools/checkpoint-set.py` (`make
checkpoint-set`) locates the export's block by the rule the corpus already reads it by -- the class's declared
`(property, size)` schema from `inventory/sgs_schema.csv`, the start whose walk ends exactly at the export's last
byte -- patches that value in place, rewrites the file through `pkg-write.rebuild`, and refuses unless the length is
unchanged, **every differing byte lies inside the value's own span**, and the rebuilt file reads back with the new
value and its neighbours unchanged. Measured on `C_M02B_Secondsymbol.sgs` (39,247 bytes):

| export | tag | region | old -> new | bytes that differ |
|---|---|---:|---|---:|
| `Tealc'Tealc2'` | `InitialHealth` | 4 | 650 -> 233,811,181 | 4 |
| `TeamPlayerReplicationInfo'...33'` | `PlayerName` | 16 | `DefaultProfile` -> `ZZRULE17` | 15 |

The second differs in 15 of the region's 16 bytes only because the shorter string's zero padding meets the old
text's own NUL at the same offset -- the containment rule is the one that holds, not equality.

**The tree a rebuild has to reach is the disc, not the HDD.** `tools/build.sh`'s `boot` stage has said since it was
written that it "needs an HDD image built from these packages"; every boot in this project mounts an XISO, the
loader composes `\Profiles\<profile>\<name>` inside the game's own `System\`, and the nine checkpoint files are
`System/Profiles/DefaultProfile/*.sgs` **on the disc**. So `tools/xemu/iso-overlay.sh OUT.iso PATH=FILE` builds the
disc from the dump with named files replaced, recording the size and SHA-256 on both sides and refusing a path the
dump does not have (a file the engine never reads is not a replacement). Measured: a disc built with the rewritten
`PlayerName` in place, 2,258,370,560 bytes, one replacement recorded; the stage's `SKIP` sentence now names this
tool instead of an HDD.

**The reading the run is built for.** `tools/xemu/checkpoint-load.sh` takes `SG1_ISO` (the disc to boot),
`SG1_WATCH` (the text the rewritten tag now holds) and `SG1_GDB` (the stub port), and inserts a `watch=` step
**before the first submit** -- where the text cannot be in the guest, because the disc holds it as ANSI bytes and
only the engine's own `FString` is UTF-16 -- and one after each load. `tools/xemu/checkpoint-load.py` reads those
steps into `inventory/checkpoint_loads.csv` as `watch` rows (copies, FString fields, the owning object's class) and
the run's disc as a `disc` row, so the page's generated block carries the provenance a rewritten file needs.

**The boot is measured, and it does not reach a load.** The disc builds and the harness runs; see *The first
acceptance boot: the route stalls before the file is opened*, below, for the reading and for why the console route
cannot carry the acceptance for any file.

## Where the residue is constructed (2026-11-30)

The load left one question about the objects a file names rather than binds: where the **1,112 exports that
name no map object** are created. The loader builds none of them — it rebuilds the level's actor array from
objects the package reader made and then raises `PostLoadSavedGame` per actor — so a rebuilt engine that has to
restore one has to know what creates it. `tools/checkpoint-residue.py` (`make checkpoint-residue`, artifacts
`inventory/checkpoint_residue.csv` and `inventory/checkpoint_residue_classes.csv`) answers it class by class, and
the answer is that **little of the residue is spawned by name: 720 of the 1,112 objects are named by a
class-valued property in another class's `defaultproperties` block, and created by that class's generic spawn.**

The census reads the nine files twice: once for the split (name and class in the mission's `.unr` is a level
object, otherwise residue — the reference census's rule, 1,112 to the object) and once for the tag that points at
each residue object, because a load applies that tag whether or not it builds the object. Against each residue
class it then asks the shipped tree for a *name*, in five forms: a `class'X'` literal inside a function body, a
`"Package.X"` string, a class-valued property in a defaults block, a declared property *type*, and an `.ini`
section. The two trees are ones the repository already writes and never commits —
`pkg-script-text.py --all --write` (2,319 class texts) and `defaults-emit.py --emit` (1,986 blocks).

| what names the class | classes | objects | example |
|---|---:|---:|---|
| a class-valued property in a defaults block | 61 | 720 | `Controller.PlayerReplicationInfoClass` names `TeamPlayerReplicationInfo` |
| `class'X'` in a function body | 15 | 196 | `Vehicle.PostBeginPlay` spawns `SVehicleTrigger` |
| a `"Package.X"` string | 1 | 24 | `CheatManager.AllWeapons` names `Binoculars` |
| a declared property type | 1 | 59 | `Actor.KParams`, `EditInline`, is a `KarmaParamsCollision` |
| a cast or a comparison only | 3 | 55 | `BotSG.Possess` compares against `SG1ShieldBelt` |
| named nowhere in the shipped tree | 5 | 58 | `KarmaParamsSkel` 45, `FORMATION_*` 10, `StaffCannon` 3 |

**The defaults route has a construction site two times in three.** 55 of the 86 classes are built by a
`Spawn(<property>)` (or a `new`) in the class whose defaults name the class, or in one of its ancestors:
`Controller.PostBeginPlay:663` spawns `PlayerReplicationInfoClass`, `Inventory.AttachToPawn:84` spawns
`AttachmentClass`, `Weapon.GiveAmmo:1067` spawns `AmmoClass`, `StargateWeapon.GiveAmmo:1218` the clip,
`Pawn.PostBeginPlay:2445` spawns `ControllerClass`, and `Pickup.SpawnCopy:188` spawns `InventoryType`. A load
that lets the level's own `PostBeginPlay`/`GiveAmmo`/`AttachToPawn` path run therefore gets those 720 objects
without a special path, and the file's tags then bind them by name. The indirection is also why the class
literal is absent from every function body: `GrenadeAttackClass` is a `class<Weapon>` field on `StargatePawn`
that the attack code reads, never a `class'FragGrenade'` in the caller.

**What is left is the part script does not name.** 58 objects over 5 classes are named nowhere in the packages:
`KarmaParamsSkel` (45, held through `Actor.KParams` on the player pawns and the `Jaffa*` bots), the three
`FORMATION_*` classes (10, held by `SquadAIBasic`) and `StaffCannon` (3, held by emplacements). Their
constructors are not in shipped script — Karma's per-actor ragdoll params and the emplacement's weapon are made
by the native side — so those are the residue a rebuilt load cannot rebuild from the tree; it must synthesize
them or leave the tag unbound.

**214 of the 1,112 objects are named by no tag in their own file** — 77 of the 78 `SVehicleTrigger`, all 47
`TriggeredCondition`, 13 `JaffaHelmetAttachment`, 9 `SceneReplicationInfo` — so the file exports their data and
nothing points at it. For those, the export's own name is the only thing a load can bind on. (The count is of
object-valued tags; an object stored inside an array tag is not counted separately.)

<!-- generated:checkpoint-residue -->
**1112 residue objects over 86 classes; 78 of the classes are named by a construct form, and 5 by nothing the packages carry.**

| verdict | classes | objects |
|---|---:|---:|
| `defaults` | 61 | 720 |
| `script-literal` | 15 | 196 |
| `script-string` | 1 | 24 |
| `property-type` | 1 | 59 |
| `script-cast` | 3 | 55 |
| `unnamed` | 5 | 58 |

| class | objects | tags | held by | verdict | named or constructed at |
|---|---:|---:|---|---|---|
| `SVehicleTrigger` | 78 | 1115 | BotSG.Focus | `script-literal` | Vehicle.PostBeginPlay |
| `KarmaParamsCollision` | 59 | 0 | Mover.KParams | `property-type` | Actor.KParams |
| `TriggeredCondition` | 47 | 319 | - | `script-literal` | ACTION_Talk.CreateTriggeredConditionsForActionTalks |
| `KarmaParamsSkel` | 45 | 139 | Jackson.KParams | `unnamed` | - |
| `TeamPlayerReplicationInfo` | 41 | 597 | BotSG.PlayerReplicationInfo | `defaults` | Controller.PostBeginPlay:663 |
| `ShieldBeltAttach` | 40 | 360 | SG1ShieldBelt.ThirdPersonActor | `defaults` | Inventory.AttachToPawn:84 |
| `FragGrenade` | 32 | 447 | PistolMeleeAmmo.Inventory | `defaults` | Pickup.SpawnCopy:188 |
| `FragGrenadeAmmo` | 32 | 284 | FragGrenade.AmmoType | `defaults` | StargateWeapon.GiveAmmo:1218 |
| `InventoryAttachment` | 32 | 288 | SG1HealthRegenerator.ThirdPersonActor | `defaults` | Inventory.AttachToPawn:84 |
| `P90MeleeAmmo` | 32 | 287 | FragGrenade.MeleeClip | `defaults` | StargateWeapon.GiveAmmo:1275 |
| `P90Ammo` | 25 | 228 | P90Prototype.AmmoType | `defaults` | StargateWeapon.GiveAmmo:1218 |
| `P90Prototype` | 25 | 432 | AttachmentP90Weap.MyWeapon | `defaults` | Pickup.SpawnCopy:188 |
| `Binoculars` | 24 | 218 | FragGrenadeAmmo.Inventory | `script-string` | CheatManager.AllWeapons |
| `BotSG` | 23 | 890 | TeamPlayerReplicationInfo.Owner | `defaults` | Pawn.PostBeginPlay:2445 |
<!-- /generated:checkpoint-residue -->

## The first acceptance boot: the route stalls before the file is opened (2026-11-30)

The acceptance the section above prepares needs a boot on a disc that carries a file only the writer could have
produced. The first one is measured, and it **does not reach a load**: the console route stalls the guest before
any checkpoint file is opened, on the shipped disc exactly as on the rewritten one.

The run boots map index 12 (`M02B`), waits for a gameplay frame, types a `stat fps` control, then
`loadgame C_M02B_Secondsymbol.sgs` — the spelling the shipped scripts issue (`PlayerController.LoadGame` →
`LoadSaveGame`) — then `checkpointload …` at the same file, with a `watch` on the rewritten text before the first
submit and one after the load. The disc is the dump with `System/Profiles/DefaultProfile/C_M02B_Secondsymbol.sgs`
replaced by `tools/checkpoint-set.py`'s rebuild (`PlayerName` `DefaultProfile` → `ZZRULE17`, 15 differing bytes),
2,258,370,560 bytes, md5 `f6cf4638…`; the control run boots the shipped disc, md5 `c6aa0a8c…`, at the same file.

* **The control holds.** The needle is absent before the load (0 copies of `ZZRULE17` in the 128 MB dump the
  `watch` step takes), so a copy afterwards would have meant the load applied it.
* **Gameplay is reached.** `03-gameplay` carries the HUD at `0.2120`, and the `stat fps` control repaints 580 px
  at +70 s with six distinct user-space EIPs: the console is open and the guest is running the level.
* **`loadgame` takes the world away and stops it.** +30 s: 9,591 px into a HUD-less frame whose `stat fps`
  overlay still updates (43 current / 45 average) while the 3-D picture is byte-identical at +60 s and +100 s.
  The pad still reaches the guest in that state (3,095 px of change), so the input path is alive and the game loop
  is not — the reading the 2026-11-14 run made, reproduced here with the rebuilt file.
* **The file is never opened.** After the load, `ZZRULE17` is still absent from the guest, and so is the file
  name: the 128 MB dump holds **0 copies of `ZZRULE17`** (ASCII or UTF-16LE), **0 copies of `Secondsymbol`**,
  5 of `DefaultProfile` and 1 of `loadgame`. The engine composes that path from the level and checkpoint names, so a
  file it had opened would leave the name in memory; the one copy is the command's, and nothing of the checkpoint
  is resident.
* **The second submit cannot be typed.** `checkpointload` is typed into the stalled frame and changes 0 px: the
  console does not come back, which is why the run's last two rounds carry no reading at all.
* **The stall is the route's, not the rewrite's.** The control run on the shipped disc with the shipped file
  ends the same way: 3,241 px into a HUD-less frame, then 0 px at +60 s and +100 s, and no console afterwards.
  The stalled picture differs between runs (`ckpt2`, this instrument's shipped-disc run, ended on a bright
  prompt frame; this one on a dark frame), which
  is exactly why the CPU and the needle are the witnesses rather than the picture.

So the console route does not carry the acceptance, for any file. **Corrected in the section below:** the route
does carry the boot all the way to the loader, and the 128 MB search that "the file is never opened" rests on is a
negative about a name the loader composes and frees, not about a file it never opened -- the armed trace is the
reading (*The route reaches the loader, and the loader does not return*). The next instrument is the point where
`LoadSaveGame` composes the path — the composed name is not in RAM after the stall, so the stall is before the
package open: a `watch` on the composed `C_<level>_<name>.sgs` string's address, or a breakpoint on the loader's
first instruction, would say which refusal the route takes. `docs/systems/CHECKPOINTS.md`'s `+0x10` gate section
already names the two engine-state refusals a load can meet (no level, or a purge in progress).

<!-- generated:checkpoint-load -->
<!-- /generated:checkpoint-load -->

## The console route's stages, and the literal that marks each (2026-11-30)

The acceptance boot's last reading was a negative: `loadgame c_m02b_secondsymbol.sgs` typed at the console tears
the world down, the frame stops moving, and the checkpoint file is never opened (*The first acceptance boot*,
above). What it could not say is **which refusal the route takes**, because the console keeps no scrollback and
the composed name is not in RAM afterwards. The route answers it in its own code: every stage logs a line, and
every one of those lines is pushed by one instruction in one of three bodies.
`tools/loadgame-refusals.py` (`make loadgame-refusals`, `inventory/loadgame_refusals.csv`) reads all three out of
the image and lists every `push imm32` whose target is a printable string -- **68 literals in 2,472 + 4,829 + 237
bytes of body, 15 of them markers of a stage** -- with the call that consumes each, so a breakpoint on a marker is
a statement about a named stage rather than an address.

**The route is a travel, not a load.** The console body is not a loader that opens a file: it composes the name,
reads the *current level's* name out of `[GameInfo+0xf4c]`, builds

    %s?Game=StargateGame.StoryModeGame?loadgame=%s?Name=%s        (0x005096b0, pushed at 0x136d6d)

and calls the engine's vtable slot `[edx+0xb0]` with it (`0x136dd1`, four arguments). The checkpoint name travels
**as a URL option**. The loader `0x00134d40` is then reached in the level that travel reaches -- it is the body
that logs `Loading save game: %s` and opens `\Profiles\<profile>\<name>`, which is why the file name was in
the URL and not in a call. So "the file is never opened" and "the world was taken away" are the same reading seen
from two sides: this route always destroys the level first, and a boot that stalls after the submit is a travel
that did not arrive -- the loader, its COMPLETE and its FAILED are all downstream of it.

Two refusals come before the travel and one kind of refusal comes from it:

* **the argument itself** (`0x136ad7`): the FString's count is 0 or 1 -- no name, or a one-character name --
  logs `Can't Load - no file found!, %s, backup=%d` and returns 0.
* **no client** (`0x136b26`, `0x136b31`): `[GameEngine+0x30]` or `[[GameEngine+0x30]+0x30]` is null logs
  `Can't Load: %s` with the argument.
* **the URL handler**, in the same body from `0x136e5d`: `Browse: %s`, `InvalidUrl`, `Networking Failed`,
  `Obsolete UT2k4 style load - no longer supported: Use loadgame=%s`, and the shipping `UnGame.cpp` assert
  `Client && Client->Viewports.Num()` whose file/line strings sit at `0x137607`/`0x13760c`. A travel that is
  refused here has already had its world torn down.

The prefix rule is in the same block and it is why the console spelling matters: the argument is compared against
`Q_` and `C_` (`0x136bc5`, `0x136c2e`) and `C_` is prepended when it carries neither, and a travel save is built
as `TRAVEL_%s.sgs` (`0x136cc6`) instead.

<!-- generated:loadgame-refusals -->
**15 of the 68 literals the three bodies push are stage markers; the rest are the same body's other work (the artifact carries every row).**

| stage | body | site | literal | consumed by |
|---|---|---:|---|---|
| `refuse-empty-argument` | `composer` | `0x136b13` | `[VL:LOADGAME]: Can't Load - no file found!, %s, backup=%d` | `0x574d0` |
| `file-composed` | `composer` | `0x136b71` | `[VL:LOADGAME]: File=%s, %s, backup=%d` | `0x574d0` |
| `travel-save-name` | `composer` | `0x136cc6` | `TRAVEL_%s.sgs` | `0x59180` |
| `level-name` | `composer` | `0x136d18` | `[VL:LOADGAME]: LevelName: %s %d` | `0x574d0` |
| `travel-url` | `composer` | `0x136d96` | `[VL:LOADGAME]: URL: %s` | `0x574d0` |
| `refuse-no-client` | `composer` | `0x136e28` | `[VL:LOADGAME]: Can't Load: %s` | `0x574d0` |
| `browse` | `composer` | `0x137085` | `Browse: %s` | `0x574d0` |
| `refuse-invalid-url` | `composer` | `0x1370de` | `InvalidUrl` | `0x58480` |
| `refuse-obsolete-load` | `composer` | `0x1372d6` | `Obsolete UT2k4 style load - no longer supported: Use loadgame=%s` | `0x574d0` |
| `refuse-networking-failed` | `composer` | `0x137439` | `Networking Failed` | `[edx+0xbc]` |
| `loader-open` | `loader` | `0x134eb1` | `[VL:LOADGAME]: Loading save game: %s` | `0x574d0` |
| `load-initialised` | `loader` | `0x134f7a` | `[VL:LOADGAME]: Loading save game: POST LOAD INITIALISATION` | `0x574d0` |
| `load-complete` | `loader` | `0x13560e` | `[VL:LOADGAME]: Loading save game: COMPLETE` | `0x574d0` |
| `load-failed` | `loader` | `0x13567d` | `[VL:LOADGAME]: Loading save game: FAILED` | `0x574d0` |
| `refuse-no-viewports` | `loader` | `0x1356ba` | `[VL:LOADGAME]: Loading save game: FAILED because no viewports!` | `0x574d0` |
<!-- /generated:loadgame-refusals -->

## The route reaches the loader, and the loader does not return (2026-11-30)

The section above ended on a route that "stalls before it opens the file". That reading came from a 128 MB dump's
absence of the composed name, and the name is exactly what the loader *uses and frees*: it is not evidence about
a file. The route has to be read where its branches are, so `tools/xemu/checkpoint-load.sh` gained `SG1_BRK` /
`SG1_SEND` -- an **exec breakpoint on each stage's own instruction**, armed before the command is typed, with the
typing done from inside the armed wait (`drive.py`'s `--brk-send`, one scheduled `sendkey` every 0.25 s). The set is
the census's stage markers (*The console route's stages*): 13 arms, one per literal, `--brk-kind=exec`,
`--brk-copies=1`, a 140 s wait.

Measured (`acc4`, the rebuilt disc md5 `a017b6a5…`, map index 12, `loadgame c_m02b_secondsymbol.sgs` typed at
`t+5 s` and submitted at `t+28 s`):

| t | stage that fired | site | what it read |
|---:|---|---|---|
| +28.2 s | `compose` | `0x136a40` | the console command entered the body |
| +28.3 s | `file-composed` | `0x136b71` | the `File=%s, %s, backup=%d` log: the name the console typed, after the `Q_`/`C_` rule |
| +28.5 s | `travel-url` | `0x136d96` | the `URL: %s` log, after the URL is built over the **current** level's name |
| +28.7 s | `browse` | `0x137085` | the URL handler, in the same body |
| +36.0 s | `loader` | `0x134d40` | the loader, from `GameInfo.LoadSaveGame`'s call at `0x00149402` |
| +36.2 s | `loader-open` | `0x134eb1` | `Loading save game: C_M02B_Secondsymbol.sgs` |
| -- | `load-complete`, `load-failed`, `refuse-no-viewports`, `refuse-invalid-url`, `refuse-obsolete-load`, `refuse-networking-failed`, `refuse-empty-argument`, `refuse-no-client` | | **did not fire in 140 s** |

So the route is not where it stops. The composed name reaches the loader **eight seconds after the submit**, in the
level the travel reaches, which is the chain the earlier page predicted from the code and could not observe. What
does not happen is the loader's return: no COMPLETE, no FAILED, no "no viewports" -- and 30 s after the submit the
CPU is **6 of 6 samples in the kernel** (`0x80024a96`-`0x80024a98`), where the unarmed runs of the same file
(`acc1`, `acc2`) still sample user-space EIPs. The frames agree: `+30 s` repaints 7,169 px, and `+60 s` and `+100 s`
are byte-identical, with the console gone for the rest of the boot.

**The caveat is the one that matters.** This run had thirteen software breakpoints patched into the image, and a
control that isolates them is not in this boot: `acc1`/`acc2` typed the same command without breakpoints and stayed
in user space, so "the loader takes the guest down" and "the breakpoint set did" are both consistent with what was
seen. The instrument that decides it is one boot with a single arm (`compose` only) and the same typing, read by
the same `cpu=` samples -- and the instrument after that is inside the loader: the name is logged at `0x134eb1`,
so the next markers are the file-manager read (`0x00134960`, asked from `0x0013499b`) and the COMPLETE / FAILED
branches at `0x13560e` / `0x13567d`, which bound *where* between them the loader stops.

**What it settles regardless of the caveat.** The console route is a travel whose payload is a URL option, the
loader is reached in the level that travel reaches, and the loader logs the composed name -- so 6.4's acceptance
has a working route and a failing load, and the load, not the route, is the subject now.

## The loader's interior: one epilogue, three outcomes, one deciding call (2026-11-30)

The trace above ends where the loader stops logging. Where the loader *stops* can be read from the image without
a boot: the body is 745 instructions, and `tools/loadgame-loader.py` (`make loadgame-loader`,
`inventory/loadgame_loader_blocks.csv`) walks it as 122 basic blocks, recording each block's terminator and
target, every call, and every pushed literal -- the same reading `tools/loadgame-refusals.py` makes of the three
bodies, at block resolution for the one body the load dies in.

**All three outcomes share one epilogue.** The body has a single `ret 0x4` (`0x1356f5`); the no-viewports refusal
(`0x1356b4`), the FAILED log (`0x135678`) and the COMPLETE path (`0x1355ee`) each jump or fall into the same
`0x1356db`. So a boot that sees neither COMPLETE nor FAILED is *inside* the body, not past its return -- which is
what the 140 s of silence in `acc4` says, and it is why the next instrument has to be an interior marker.

**The head of the body is the viewport gate, not the file.** `0x134d60` reads `[esi+0x30]` (the client) and
`[client+0x30]` (its viewport count), and either being null jumps straight to the no-viewports refusal at
`0x1356b4`. `acc4` did not see that literal, so the client and its viewport list were both live when the loader
was entered: a refusal the page carried as a candidate for the stall is excluded by the trace itself.

**One call decides, and it is an object load.** Exactly one call in the body has its return value branched on to
an outcome: `0x134f64`, four instructions after `Loading save game: %s` is logged. It enters `0x00073660`, a
`LoadObject` wrapper -- the composed name is its string argument, a zero-length name returns null before anything
is opened, and the name is resolved through the object system. A null return jumps to `0x135678`, the FAILED log;
a non-null return falls into `0x134f74`, which logs `Loading save game: POST LOAD INITIALISATION` and begins the
fixup sequence.

That is the marker the next boot wants. COMPLETE (`0x13560e`) waits for the whole post-load initialisation --
three loops over the viewports, the reference scan that logs `Invalid reference to actor: %d` (`0x135347`), an
append to `[level+0x114c]`, a per-actor `[level vtable+0xb4]` call with the actor's location, and the per-viewport
notifies. `0x134f74` fires the moment the load itself returns, so the pair `0x134f64` -> `0x134f74` bounds the read
to the four instructions between them. A boot that arms `loader-open` (`0x134eb1`), the call site (`0x134f64`) and
`load-initialised` (`0x134f74`) answers "did the object system come back, and with what" without arming thirteen
markers at once.

**The name is tested for `TRAVEL_` before it is composed** (`0x134d9e`, a `__wcsnicmp` of 7 characters). A name
that carries the prefix takes the other arm of the composition (`0x134dbb`), which builds its prefix from the
literals `Auto` and `defaultdevice`; a name that does not takes the level arm (`0x134e35`), which reads the level's
name reference at `[level+0xf4c]` plus `0x4c`. The two arms join at `0x134e9c` (`%s%s`) and are logged once, by
`Loading save game: %s`. So the `TRAVEL_%s.sgs` spelling the console body can produce (`0x136cc6`) has a reader:
the same loader, with a device prefix instead of the level's own path.

**The loader never calls the file manager.** `0x00134960` -- the 541-byte body that opens a file through the file
manager's vtable at `0x13499b` and reads it in 0xffff-byte chunks -- is not in the loader's call list; the loader's
only route to a file is the object load at `0x134f64`. The sentence that named `0x00134960` as the loader's read
call was a guess about which body reads the file, and the block census replaces it: what the loader asks for is an
object by name, and the read is the object system's.

The loader's own stages, as the block census carries them (`--check` and `--check-doc` run in `make ci` without the
dump):

<!-- generated:loadgame-loader -->
**The loader is 745 instructions in 122 basic blocks: 62 calls, 15 literals, one epilogue and three outcomes. One call's failure leads to the FAILED log.**

| stage | block | site | what it means |
|---:|---:|---:|---|
| `name-prefix-test` | `0x134d77` | `0x134d9e` | compares the argument against `TRAVEL_` (7 characters) |
| `travel-prefix` | `0x134dbb` | `0x134dbb` | builds the prefix from `Auto` + `defaultdevice`, not from the level |
| `path-composed` | `0x134e96` | `0x134e9c` | joins the prefix and the argument with `%s%s` |
| `loader-open` | `0x134e96` | `0x134eb1` | logs the composed name |
| `load-initialised` | `0x134f74` | `0x134f7a` | the object load returned an object; post-load initialisation begins |
| `invalid-reference` | `0x135340` | `0x135347` | an index in the loaded package names no object |
| `load-complete` | `0x1355ee` | `0x13560e` | logs COMPLETE and returns 1 |
| `load-failed` | `0x135678` | `0x13567d` | logs FAILED and returns 0 |
| `refuse-no-viewports` | `0x1356b4` | `0x1356ba` | logs the no-viewports refusal and returns 0 |

| the call that decides | block | site | call | on a null return |
|---|---:|---:|---:|---|
| `object-load` | `0x134f35` | `0x134f64` | `0x73660` | `je 0x135678` |
<!-- /generated:loadgame-loader -->

## The load's read path: a name, two bodies deep, and no file reader (2026-11-30)

The section above ends on one call: `0x134f64` enters `0x00073660`, and whether it returns is the load. That body
had been read only as far as its first line. `tools/loadgame-readpath.py` (`make loadgame-readpath`,
`inventory/loadgame_readpath.csv`) puts the edges under it: one scan of the image for every `E8 rel32` call site
whose site *and* target both land inside a symboled body, then a breadth-first walk from the loader, four steps,
**321 bodies**. Per body it records the edge it was first entered by, its size, how many `E8` sites the whole image
gives it, how many dwords anywhere in the file equal its address (the only way a virtual body is referenced at all),
and any file-or-package literal the body itself pushes.

**The wrapper is this call's alone.** `0x00073660` is 197 bytes, has **one** `E8` site in the whole image -- the
loader's `0x134f64` -- and **no** stored dword, so it is not a virtual method and not an engine entry point that
other code reaches: whatever it does, it does for this load. It measures the wide-string argument it is handed
(`wcslen`, `0x36cb0`, called at `0x73685`) and returns null in exactly two places: a zero-length name (`0x7368f`,
`je 0x736eb`) and, after the read, the pair at `0x736d4` / `0x736dd` coming back null (`0x736e7` `test esi,esi`,
`0x736e9` `jne`, falling through to `0x736eb` when the object did not arrive). Both nulls land on the loader's `je
0x135678`, the FAILED log. **So FAILED can only fire after the object system has returned**, which is what makes
140 s of silence with no COMPLETE and no FAILED a statement that the guest is inside the read rather than at the
loader's branches.

**The read is two bodies deep, and it is a name resolution.** `0x73660`'s heavy call at `0x736d4` enters
`0x00072b70` (1,529 bytes), and that body is the only one of the 321 in the loader's reach that pushes a
file-or-package literal: `PackageResolveFailed` (`0x72c3e`), `PackageNotFound` (`0x72cec`), `FileNotFound`
(`0x72d39`), `FilenameToPackage` (`0x72e31`) and `New File, Existing Package (%s, %s)` (`0x72f9e`). The same body
carries the separators a name is split on -- `\` (`0x72d70`), `/` (`0x72da4`), `:` (`0x72dc9`), `.` (`0x72dee`) --
and the literals `None` (`0x72f06`) and `Sandbox` (`0x72fe0`). So the composed checkpoint name is not a file name
handed to a reader: it is text that is split into a package part and an object part, and the arms that can refuse
it are named on the body's own instructions. The `.` matters here -- the composed name carries the file's own
extension -- and it is the resolver, not the loader, that decides what the dot means.

**The body the page used to call the reader is referenced by nothing.** `0x00134960` -- the 541-byte body that opens
through the file manager's vtable and reads in `0xffff`-byte chunks -- has **0** `E8` call sites and **0** dword
references anywhere in the file (a raw scan over every offset, not just aligned ones), and is not reachable from the
loader at any depth up to four. Not a direct call, not a vtable slot, not a stored pointer: in this build it is
dead code, and it was never the loader's reader. The vocabulary is not missing from the image -- `0x00073250`
(694 bytes) pushes `FailedLoadPackage` and `LIPSincReadAnimFile` pushes its own file error -- but neither is in the
loader's reach either, so `0x72b70` is the only body on the path that can open anything.

**The control is the population, not a sample.** The walk keeps only edges whose ends are symboled bodies and stops
at four steps, so the 321 are an upper bound on what the loader can enter directly: 24 at depth 1, 88 at 2, 108 at
3 and 100 at 4. The loader's own row reports one `E8` caller, which is `GameInfo.LoadSaveGame`'s call at
`0x00149402` (*The route reaches the loader*).

The census, as committed (`--check` and `--check-doc` run in `make ci` without the dump):

<!-- generated:loadgame-readpath -->
**The loader reaches 321 bodies by direct call within 4 steps, and the only one that names a file or a package is `0x00072b70` (name-resolver) at depth 2.**

| body | role | depth | entered at | from | size | e8 callers | dword refs |
|---|---|---:|---:|---:|---:|---:|---:|
| `0x00134d40` | - | 0 | - | - | 2488 | 1 | 0 |
| `0x00073660` | `object-load-wrapper` | 1 | `0x134f64` | `0x00134d40` | 197 | 1 | 0 |
| `0x00072b70` | `name-resolver` | 2 | `0x736d4` | `0x00073660` | 1529 | 8 | 0 |
| `0x00134960` | `file-manager-reader` | unreached | - | - | 541 | 0 | 0 |

| body | literal | site |
|---|---|---:|
| `0x00072b70` | `FileNotFound` | `0x72d39` |
| `0x00072b70` | `FilenameToPackage` | `0x72e31` |
| `0x00072b70` | `New File, Existing Package (%s, %s)` | `0x72f9e` |
| `0x00072b70` | `PackageNotFound` | `0x72cec` |
| `0x00072b70` | `PackageResolveFailed` | `0x72c3e` |

`inventory/loadgame_readpath.csv` carries every one of the 321 reached bodies with its entry edge; the rows above are the bodies this page names.
<!-- /generated:loadgame-readpath -->

**The resolver is read now, so the boot's markers are named arms rather than addresses.**
`tools/loadgame-resolver.py` walks the body as 86 basic blocks and verifies a table of 31 arms against the
instruction at each site (*The name behind the object load*, below): the boot arms `PackageNotFound` `0x72cec`,
`FileNotFound` `0x72d39`, the two allocation calls `0x7305d` / `0x730bd` and the wrapper's post-read test
`0x736e7`, and the set of them that fires says whether the guest is inside the name resolution and which way it
took. That replaces the earlier list of raw addresses, which came from the literal scan rather than from the arms.

## The name behind the object load: four separators, one extension, one allocator (2026-11-30)

The read path ends on `0x00072b70`, and the one question U5 had left open about it was whether a *root-relative*
name can be resolved at all. The loader's prefix is `\Profiles\<profile>\`; every path literal on the module is
caller-side; the file manager answers an empty device (*What the build's own path strings name*, above). `tools/loadgame-resolver.py` (`make loadgame-resolver`,
`inventory/loadgame_resolver_blocks.csv`, `inventory/checkpoint_names.csv`) reads the body as basic blocks and
holds a fixed table of arms, each verified against the instruction at its site, so a body that moves fails the gate
instead of leaving a stale arm in this page.

**The root never reaches the object system.** The name argument is copied into a 256-wide-character buffer
(`FUN_00036c60`, bound `0x100`) and shaped in place: `_wcsstr` finds `\`, `/` or `:`, the pointer moves past the
separator and the test restarts from `\`, so the last path segment is what survives; then `_wcsstr` finds `.` and
truncates there. So `\Profiles\DefaultProfile\C_M02B_Secondsymbol.sgs` and a bare `C_M02B_Secondsymbol.sgs`
derive the **same** package name, for all nine shipped files — including `C_M10B_EnteringtheDepot..sgs`, whose
second dot the truncation removes with the first. A rebuilt checkpoint therefore keeps its file stem as its
package name, and where a save file lives is a question for the file manager, not for the object load.

**What the shaped name reaches is a lookup, then an allocation.** The body scans the loaded-package array
(`0x006c2188`, count `0x006c218c`) comparing each entry's `+0x28` against the name before it does anything else,
and when the name survives that scan it runs `Core_UnObj`'s object allocator `0x0006c8a0` — whose own literals are
`Unregistered class for %s`, `Empty class for object %s`, `Abstract`, `NotPackaged`, `NotWithin`,
`CONFLICT: %s - %s`, `Replacing %s` and `NoReplace` — with the class taken from one of two lazily resolved
globals (`0x6c2168`, `0x6c2164`, both looked up under the literal `Core`). The two allocation arms are chosen by
whether a package was already found and by the seventh argument, which the loader's own call (`0x73660`) passes as
`1`.

**The four refusals are logs, and the tail is a diagnostic.** `PackageResolveFailed` fires when there is no outer
package to resolve against, `PackageNotFound` when the file-name body `FUN_0005a020` (its own literals: `System`,
`.dll`, `%08X%08X%08X%08X`) answers zero for the package's name, `FileNotFound` when the caller's file-name
argument does not match, and `Sandbox` when the fourth argument is non-null and the virtual at its `+0x9c` answers
zero for the outer package (the loader passes zero there, so its own call cannot take this arm). The tail compares four words
of the objects it built against a caller-supplied 16-byte value and logs `PackageVersion` when they differ — a
diagnostic, not a refusal: both outcomes fall to the one epilogue.

<!-- generated:loadgame-resolver -->
**The resolver is 501 instructions in 86 basic blocks, 56 calls and 32 literals: 31 named arms, four refusals which are logs and one allocator.**

| arm | site | what the instruction is |
|---|---:|---|
| `load-counter` | `0x072b8e` | reads `ds:0x6c20f8` |
| `package-scan` | `0x072bd9` | reads `[eax+0x28],edi` |
| `outer-name-copy` | `0x072c19` | calls `thunk__wcscpy` |
| `resolve-failed` | `0x072c3e` | pushes `PackageResolveFailed` |
| `nowarn-gate` | `0x072c83` | reads `[ebp+0x10],0x20` |
| `package-not-found` | `0x072cec` | pushes `PackageNotFound` |
| `file-not-found` | `0x072d39` | pushes `FileNotFound` |
| `name-copy` | `0x072d5f` | calls `appStrncpy` |
| `sep-backslash` | `0x072d70` | pushes `\` |
| `sep-backslash-scan` | `0x072d76` | calls `appStrstr` |
| `sep-backslash-skip` | `0x072d9f` | reads `esi,[esi+eax*2]` |
| `sep-slash` | `0x072da4` | pushes `/` |
| `sep-slash-scan` | `0x072daa` | calls `appStrstr` |
| `sep-slash-skip` | `0x072dc4` | reads `[eax+0x2]` |
| `sep-colon` | `0x072dc9` | pushes `:` |
| `sep-colon-scan` | `0x072dcf` | calls `appStrstr` |
| `sep-colon-skip` | `0x072de9` | reads `[eax+0x2]` |
| `ext-dot` | `0x072dee` | pushes `.` |
| `ext-dot-scan` | `0x072df4` | calls `appStrstr` |
| `ext-dot-cut` | `0x072e0e` | reads `WORD PTR [eax],0x0` |
| `filename-to-package` | `0x072e16` | calls `UObject_CreatePackage` |
| `filename-log` | `0x072e31` | pushes `FilenameToPackage` |
| `none-name` | `0x072f06` | pushes `None` |
| `new-file-log` | `0x072f9e` | pushes `New File, Existing Package (%s, %s)` |
| `collect` | `0x072fb4` | calls `UObject_ResetLoaders` |
| `sandbox-log` | `0x072fe0` | pushes `Sandbox` |
| `allocate-with-package` | `0x07305d` | calls `UObject_StaticAllocateObject` |
| `post-load-with-package` | `0x073077` | calls `FUN_000533b0` |
| `allocate-without-package` | `0x0730bd` | calls `UObject_StaticAllocateObject` |
| `post-load-without-package` | `0x0730d7` | calls `FUN_00052870` |
| `package-version-log` | `0x07312c` | pushes `PackageVersion` |

The separators, in the order the body tests them, and what consuming the match does:

| separator | site | action |
|---|---:|---|
| `\` | `0x72d70` | advance past it |
| `/` | `0x72da4` | advance past it |
| `:` | `0x72dc9` | advance past it |
| `.` | `0x72dee` | truncate here |

**The nine shipped checkpoints through the same rule: 9 of 9 derive the same package name in both forms.**

| file | mission | the loader's composed name | package name asked for |
|---|---|---|---|
| `C_M02A_Drillsite.sgs` | `M02A` | `\Profiles\DefaultProfile\C_M02A_Drillsite.sgs` | `C_M02A_Drillsite` |
| `C_M02A_Firstsymbol.sgs` | `M02A` | `\Profiles\DefaultProfile\C_M02A_Firstsymbol.sgs` | `C_M02A_Firstsymbol` |
| `C_M02B_Secondpositioningdevice.sgs` | `M02B` | `\Profiles\DefaultProfile\C_M02B_Secondpositioningdevice.sgs` | `C_M02B_Secondpositioningdevice` |
| `C_M02B_Secondsymbol.sgs` | `M02B` | `\Profiles\DefaultProfile\C_M02B_Secondsymbol.sgs` | `C_M02B_Secondsymbol` |
| `C_M02C_TeopalPyramid.sgs` | `M02C` | `\Profiles\DefaultProfile\C_M02C_TeopalPyramid.sgs` | `C_M02C_TeopalPyramid` |
| `C_M04a_VanatagePoint2.sgs` | `M04a` | `\Profiles\DefaultProfile\C_M04a_VanatagePoint2.sgs` | `C_M04a_VanatagePoint2` |
| `C_M04b_Ruins approach.sgs` | `M04B` | `\Profiles\DefaultProfile\C_M04b_Ruins approach.sgs` | `C_M04b_Ruins approach` |
| `C_M10B_EnteringtheDepot..sgs` | `M10B` | `\Profiles\DefaultProfile\C_M10B_EnteringtheDepot..sgs` | `C_M10B_EnteringtheDepot` |
| `C_M12A_Mission 12 - Checkpoint 1.sgs` | `M12A` | `\Profiles\DefaultProfile\C_M12A_Mission 12 - Checkpoint 1.sgs` | `C_M12A_Mission 12 - Checkpoint 1` |
<!-- /generated:loadgame-resolver -->

**What this settles for the acceptance boot.** The five literals a boot can arm inside the resolver are the three
refusals' log sites and the two allocation calls: if the guest is inside the name resolution when it goes silent,
`PackageNotFound` (`0x72cec`) and `FileNotFound` (`0x72d39`) tell the two ways a name can fail apart, and
`0x7305d` / `0x730bd` say the name resolved and the allocator was entered. The `[VL:LOADGAME]` trace's 140 s of
silence sits between `loader-open` (`0x134eb1`) and the FAILED branch (`0x135678`), so these are the markers that
separate "the name failed" from "the package did not".

## What the object load asks the file table for, and what that search can answer (2026-11-30)

The resolver's two refusals are answered by one body, `FUN_0005a020`, and the wrapper in front of the resolver
(`0x00073660`) decides which of the caller's load flags that body ever sees. `tools/loadgame-filetable.py`
(`make loadgame-filetable`) reads both as basic blocks with a fixed arm table, each arm verified against the
instruction at its site, and tests the search it describes against the disc.

**The wrapper forces three flags and inherits the rest.** `0x736c8` ORs `0x1088` into the caller's word -- `NoFail`
`0x80`, `NoRedirects` `0x800`, `NoStub` `0x1000` -- and passes the result to the resolver. The `PackageNotFound`
log is gated on the *caller's* bit `0x20` being clear (`0x72c83`, `test BYTE PTR [ebp+0x10],0x20`, which falls to
the log at `0x72ce5` only when the bit is clear), so a load that passes `LOAD_NoWarn` can take that arm and log
nothing. That is why the acceptance boot arms `0x72cec` itself instead of waiting for the line: silence there is
not evidence that the lookup succeeded.

**The file body searches `System\`, and it never opens anything.** The name is copied (`0x5a04e`), framed against
`.dll` (`0x5a053`, twice more at `0x5a073`/`0x5a078`, with an early zero return at `0x5a0ab`), given a
`%08X%08X%08X%08X` cache key (`0x5a305`), `-` and `_` variants (`0x5a325`, `0x5a3c8`) and a `*` (`0x5a249`), and
tested through the file manager's existence virtual (`0x5a113`, a `[...+0xc]` call) and its enumeration
(`0x5a6ed`, a `[...+0x30]` call) whose case-insensitive match is logged as `Case-insensitive search: %s -> %s`
(`0x5a905`). It answers `1` at `0x5a129` and `0x5a981`, `0` at `0x5a8db`: three returns, all of them a verdict on
whether a file exists. The read is the caller's.

**The root is `System\`, and the second pass needs a prefix nothing in the image sets.** `0x5a1f2` and `0x5a201`
append `System` and its separator; `0x5a144` reads the first wide character of `0x5fdef0` and makes the outer loop
run twice when it is not zero, with `0x5a1e3` copying that buffer in front of `System`. The buffer is in no section
of the image, so at rest the body makes one pass over `System\`, and the only name that can answer is a file whose
name *begins* with the package name and sits directly in that directory.

**The census: the eighteen package names answer, and the nine checkpoints cannot.** Tested against the disc with
the same rule, every shipped package answers its own `System\<name>.u`, and no checkpoint answers anything: the
nine files live in `System/Profiles/<profile>/`, two directories below the root this search enumerates. So the
loader's composed name -- `\Profiles\DefaultProfile\C_M02B_Secondsymbol.sgs`, shaped to the stem
`C_M02B_Secondsymbol` (*The name behind the object load*) -- asks for a file at a path the file table does not
look in, and `PackageNotFound` is the arm that says so. Whatever loads a checkpoint in the shipped game reaches the
file by a route that is not this object load, and the acceptance boot's `pkgmissing` / `filemissing` arms are what
separate the two answers on the guest.

<!-- generated:loadgame-filetable -->
**The file search is `722` instructions in `113` blocks with `21` named arms; the wrapper in front of it is `74` instructions with `9`.**

| arm | body | site | what the instruction is |
|---|---|---:|---|
| `name-length` | wrapper | `0x073685` | calls `thunk__wcslen` |
| `empty-name` | wrapper | `0x07368f` | reads `je 0x736eb` |
| `name-fallback` | wrapper | `0x0736a5` | reads `[ebp+0x8]` |
| `flags-or` | wrapper | `0x0736c8` | reads `0x1088` |
| `resolver-call` | wrapper | `0x0736d4` | calls `UObject_GetPackageLinker` |
| `post-call` | wrapper | `0x0736dd` | calls `Cast_ULinkerLoadGame` |
| `post-test` | wrapper | `0x0736e7` | reads `test esi,esi` |
| `null-return` | wrapper | `0x0736eb` | reads `xor eax,eax` |
| `object-return` | wrapper | `0x07370a` | reads `[esi+0x28]` |
| `name-copy` | filetable | `0x05a04e` | calls `appStrncpy` |
| `dll-probe` | filetable | `0x05a053` | pushes `.dll` |
| `dll-test` | filetable | `0x05a0a6` | reads `test eax,eax` |
| `type-parse` | filetable | `0x05a0c2` | pushes `int` |
| `dot-split` | filetable | `0x05a0f1` | pushes `.` |
| `exists-virtual` | filetable | `0x05a113` | reads `[eax+0xc]` |
| `prefix-test` | filetable | `0x05a144` | reads `0x5fdef0` |
| `prefix-copy` | filetable | `0x05a1e3` | reads `0x5fdef0` |
| `system-dir` | filetable | `0x05a1f2` | pushes `System` |
| `system-sep` | filetable | `0x05a201` | pushes `\` |
| `wildcard` | filetable | `0x05a249` | pushes `*` |
| `file-key` | filetable | `0x05a305` | pushes `%08X%08X%08X%08X` |
| `key-dash` | filetable | `0x05a325` | pushes `-` |
| `dot-join` | filetable | `0x05a3a6` | pushes `.` |
| `index-underscore` | filetable | `0x05a3c8` | pushes `_` |
| `second-prefix` | filetable | `0x05a527` | reads `0x5fdef0` |
| `second-system` | filetable | `0x05a536` | pushes `System` |
| `enumerate` | filetable | `0x05a6ed` | reads `[edx+0x30]` |
| `no-match-return-0` | filetable | `0x05a8db` | reads `xor eax,eax` |
| `match-log` | filetable | `0x05a905` | pushes `Case-insensitive search: %s -> %s` |
| `match-return-1` | filetable | `0x05a981` | reads `mov eax,0x1` |

**The same search against the disc: 18 of 18 package names answer a file in `System\`; 0 of 9 checkpoint names do.**

| kind | name | search | what it answers |
|---|---|---|---|
| package | `AmbientCreatures` | `System\AmbientCreatures*` | `AmbientCreatures.u` |
| package | `Core` | `System\Core*` | `Core.u` |
| package | `Editor` | `System\Editor*` | `Editor.u` |
| package | `Engine` | `System\Engine*` | `Engine.u` |
| package | `Fire` | `System\Fire*` | `Fire.u` |
| package | `GUI` | `System\GUI*` | `GUI.u` |
| package | `GamePlay` | `System\GamePlay*` | `GamePlay.u` |
| package | `IpDrv` | `System\IpDrv*` | `IpDrv.u` |
| package | `Sharpeffects` | `System\Sharpeffects*` | `Sharpeffects.u` |
| package | `StargateContent` | `System\StargateContent*` | `StargateContent.u` |
| package | `StargateGame` | `System\StargateGame*` | `StargateGame.u` |
| package | `StargateMenus` | `System\StargateMenus*` | `StargateMenus.u` |
| package | `StargateVehicles` | `System\StargateVehicles*` | `StargateVehicles.u` |
| package | `Stargateeffects` | `System\Stargateeffects*` | `Stargateeffects.u` |
| package | `UDebugMenu` | `System\UDebugMenu*` | `UDebugMenu.u` |
| package | `UPreview` | `System\UPreview*` | `UPreview.u` |
| package | `UWindow` | `System\UWindow*` | `UWindow.u` |
| package | `UnrealEd` | `System\UnrealEd*` | `UnrealEd.u` |
| checkpoint | `C_M02A_Drillsite` | `System\C_M02A_Drillsite*` | **nothing** |
| checkpoint | `C_M02A_Firstsymbol` | `System\C_M02A_Firstsymbol*` | **nothing** |
| checkpoint | `C_M02B_Secondpositioningdevice` | `System\C_M02B_Secondpositioningdevice*` | **nothing** |
| checkpoint | `C_M02B_Secondsymbol` | `System\C_M02B_Secondsymbol*` | **nothing** |
| checkpoint | `C_M02C_TeopalPyramid` | `System\C_M02C_TeopalPyramid*` | **nothing** |
| checkpoint | `C_M04a_VanatagePoint2` | `System\C_M04a_VanatagePoint2*` | **nothing** |
| checkpoint | `C_M04b_Ruins approach` | `System\C_M04b_Ruins approach*` | **nothing** |
| checkpoint | `C_M10B_EnteringtheDepot.` | `System\C_M10B_EnteringtheDepot.*` | **nothing** |
| checkpoint | `C_M12A_Mission 12 - Checkpoint 1` | `System\C_M12A_Mission 12 - Checkpoint 1*` | **nothing** |
<!-- /generated:loadgame-filetable -->

## The acceptance boot's arms: the engine reads the writer's file, and the object call does not return (2026-11-30, corrected: it does return -- see *The load's interior*)

The seven markers the read path named (*The name behind the object load*) were armed on the overlaid disc --
`sg1-accept.iso`, sha256 `168f0d0f…`, the rewritten `PlayerName`, map index 12 -- with the console route typed
from inside the armed wait (`accC`, a 150 s window). Each of the seven found **one** copy in the 128 MB dump and
one linear address before arming, so the set sat where it says it does. **That run's directory did not survive the
boot it owned**, so the set it armed is now a committed file (`tools/xemu/arms/load-acceptance.tsv`) and the
reading below is one boot's, not a table the artifact can regenerate; the reproducible half of this page is the
`accD`/`accE` pair under *The load's interior*.

| marker | site | fired |
|---|---|---:|
| `open` (`[VL:LOADGAME]: Loading save game: %s`) | `0x134eb1` | **yes** |
| `init` (`POST LOAD INITIALISATION`) | `0x134f74` | no |
| `failed` | `0x135678` | no |
| `pkgmissing` (`PackageNotFound`) | `0x72cec` | no |
| `filemissing` (`FileNotFound`) | `0x72d39` | no |
| `alloc` (allocate with package) | `0x7305d` | **yes** |
| `alloc0` (allocate without package) | `0x730bd` | **yes** |

- **The file the writer produced is in the guest.** The needle watch is the control: 0 copies of `ZZRULE17` in
  the 128 MB dump before the route is typed (step 45), and **1 copy after both loads** (step 170, at
  `0x05d1c7c8`). Nothing else on the disc carries that string -- it is the tag `make checkpoint-set` moved into
  `System/Profiles/DefaultProfile/C_M02B_Secondsymbol.sgs` and `iso-overlay.sh` put on the image -- so the engine
  read the rebuilt file. The copy has no FString field naming it and no linear address (it reads as a raw buffer,
  which is what a disc-sector buffer looks like); naming the object that holds it is a different instrument.
- **The load is not refused.** Neither refusal arm fired, so the shaped name did not end on `PackageNotFound` or
  `FileNotFound` -- and `Core_UnObj`'s own allocator was entered, from both of its arms.
- **The object call does not return.** The marker four instructions after `0x134f64` and the null branch it jumps
  to are *both* silent, so in 150 s the call neither produced an object nor answered zero. The two small bodies
  after the resolver -- the cast check at `0x77300` (85 bytes) and the wrapper's own tail -- cannot block, so what
  the arms leave is `Core_UnObj`'s allocator `0x6c8a0` (1,505 bytes) or the package scan in front of it. The
  discriminating set for the next boot is `0x736dd` (the wrapper's post-call) with `0x6c8a0`'s entry: the first
  says the resolver returned, the second says which side of it the load is stuck on. **Answered 2026-11-30 by
  `accE`** (*The load's interior*): both fire, and the post-call lands 0.2 s after `loader-open`, so the resolver
  does return and the stall is on the wrapper's far side, not inside the read.
- **The guest stays alive through the window and falls afterwards.** The frame 30 s after the submit repaints
  6,942 px, and the samples at the end of the boot are 6 of 6 in the kernel (`0x80024a97`-`0x80024a98`). The
  comparison this bullet first drew -- "the same fall the unarmed runs take" -- is wrong: `acc1` and `acc2` sample
  user space at the end (`0 of 6` and `1 of 6` in kernel), and the armed boot that loads a *missing* name (`accD`)
  stays in user space too. The fall belongs to the load (*The load's interior*). The second route
  (`checkpointload`, the exec function) still cannot be typed in an acceptance boot -- its
  line draws 0 px -- because the console does not come back after the load.
- **The control boot did not run.** `accB` armed the same set with the same schedule, but a stuck emulator it did
  not own was holding the display: every shot read 0 pixels different, `arm.log` said `apprun=2`, and no arm
  fired, which is what a boot beside another instance looks like rather than a frozen guest. The harness now
  escalates to `kill -9` and refuses the run when an `AppRun` survives, so that state cannot be measured again.
  **Answered 2026-11-30: `accD` is that control** -- the same disc, the same map, the same four-arm instrument and
  the same typing schedule, on a name no file answers: every shot repaints, the CPU stays in user space and the
  console still takes a line afterwards, so "every shot 0 px and no arm fired" cannot be the instrument's default.

## The load's interior: the resolver returns, and a name no file answers never reaches the loader (2026-11-30)

Two boots on the overlaid disc, map index 12, the same schedule and the same waits -- only the name typed at the
console differs, and the arm count does not. Both arm sets are committed files (`tools/xemu/arms/`, read with
`SG1_BRK_FILE`), so the bytes that measure a branch outlive the run that used them: every pattern is the
instruction's own bytes, and each occurs exactly once in `default.xbe` at the site its row names.

- **A name no file answers reaches no loader arm** (`accD`). `loadgame nothere.sgs` for 110 s: four arms
  (`open` `0x134eb1`, `pkgmissing` `0x72cec`, `filemissing` `0x72d39`, `alloc` `0x7305d`) are all armed -- the stub
  reports four of four -- and **all four stay silent**. The boot is not a dead guest and not a lost keystroke: the
  frame after the submit repaints 4,042 px, the CPU samples stay in user space (1 of 6 in kernel), and the
  `checkpointload` line typed later in the same boot draws (62 px) and its submit repaints 17,084 px into a
  HUD-less frame. So the console took the text and ran the command, and the route declined the name *before*
  entering the loader. **The refusal arms are therefore unreachable by typing a name that does not exist** --
  `PackageNotFound` and `FileNotFound` are the resolver's own branches, and the console route filters the name
  ahead of them, which is why their silence in the acceptance boot says nothing about the resolver.
- **The object call returns** (`accE`). The acceptance load, four arms: `resolver` `0x72b70` fires at **+26.2 s**,
  `allocator` `0x6c8a0` at **+26.4 s**, `open` `0x134eb1` at **+35.1 s** and `postcall` `0x736dd` at **+35.3 s**.
  `0x736dd` is the wrapper's call *after* the resolver returns and before it tests the result, and the wrapper has
  one call site in the image (the loader's `0x134f64`), so the name resolution the load was thought to be stuck in
  **completes**: the loader logs the composed name at +35.1 s, the wrapper enters the resolver, and the resolver's
  value is in the wrapper's hand 0.2 s later. What it does with it is measured by `accF`
  (*The wrapper returns the object, and the load stops inside `EndLoad`*): it returns the object and enters
  `EndLoad`, and neither `init` (`0x134f74`) nor `failed` (`0x135678`) follows.
- **The resolver's first hit is the travel's, not the checkpoint's.** `0x72b70` is `Core_UnObj`, the engine's
  general object loader, and the console route loads a level first: the arm fires 8.9 s before the checkpoint's
  `Loading save game` log, so that hit is the travel's own load. With `--brk-copies=1` a label fires once and is
  removed, so a body shared by the travel and the checkpoint reports the **earliest** hit and answers nothing about
  the later one -- which is why `accE`'s reading of the checkpoint's own resolve rests on the wrapper's `postcall`
  site, not on the resolver's entry.
- **The kernel fall is the load's, not the instrument's.** `accD` and `accE` arm the same number of breakpoints on
  the same disc with the same typing schedule; `accE` ends **6 of 6 samples in the kernel** 30 s after the submit
  and its console never comes back (0 px on the `checkpointload` line and on both pad presses), while `accD` stays
  in user space with a live console and a working pad. The set is not what costs the guest -- the load is.
- **The artifact carries the arms.** `tools/xemu/checkpoint-load.py` reads the armed set out of `drive.py`'s own
  lines into `arm` rows (`inventory/checkpoint_loads.csv`), so a silent arm and a fired one are rows rather than
  prose, and this page's marker table is generated from them.

<!-- generated:checkpoint-arms -->
| run | step | arm | armed at | reading | detail |
|---|---:|---|---|---|---|
| `accD` | 73 | `open` | `0x134eb1` | silent | armed at 0x134eb1; no stop in 110s; 1 copy of 11 byte(s) in the dump |
| `accD` | 73 | `pkgmissing` | `0x72cec` | silent | armed at 0x72cec; no stop in 110s; 1 copy of 12 byte(s) in the dump |
| `accD` | 73 | `filemissing` | `0x72d39` | silent | armed at 0x72d39; no stop in 110s; 1 copy of 12 byte(s) in the dump |
| `accD` | 73 | `alloc` | `0x7305d` | silent | armed at 0x7305d; no stop in 110s; 1 copy of 12 byte(s) in the dump |
| `accE` | 73 | `open` | `0x134eb1` | fired | armed at 0x134eb1; eip 0x00134eb1, t+35.1s; 1 copy of 11 byte(s) in the dump |
| `accE` | 73 | `resolver` | `0x72b70` | fired | armed at 0x72b70; eip 0x00072b70, t+26.2s; 1 copy of 16 byte(s) in the dump |
| `accE` | 73 | `allocator` | `0x6c8a0` | fired | armed at 0x6c8a0; eip 0x0006c8a0, t+26.4s; 1 copy of 18 byte(s) in the dump |
| `accE` | 73 | `postcall` | `0x736dd` | fired | armed at 0x736dd; eip 0x000736dd, t+35.3s; 1 copy of 14 byte(s) in the dump |
| `accF` | 73 | `open` | `0x134eb1` | fired | armed at 0x134eb1; eip 0x00134eb1, t+33.1s; 1 copy of 11 byte(s) in the dump |
| `accF` | 73 | `object-return` | `0x7370a` | fired | armed at 0x7370a; eip 0x0007370a, t+33.3s; 1 copy of 10 byte(s) in the dump |
| `accF` | 73 | `init` | `0x134f74` | silent | armed at 0x134f74; no stop in 150s; 1 copy of 12 byte(s) in the dump |
| `accF` | 73 | `failed` | `0x135678` | silent | armed at 0x135678; no stop in 150s; 1 copy of 16 byte(s) in the dump |
| `accG` | 73 | `open` | `0x134eb1` | fired | armed at 0x134eb1; eip 0x00134eb1, t+35.5s; 1 copy of 11 byte(s) in the dump |
| `accG` | 73 | `endload-zero` | `0x664bf` | fired | armed at 0x664bf; eip 0x000664bf, t+0.2s; 1 copy of 14 byte(s) in the dump |
| `accG` | 73 | `loop` | `0x66560` | fired | armed at 0x66560; eip 0x00066560, t+26.3s; 1 copy of 10 byte(s) in the dump |
| `accG` | 73 | `preload-call` | `0x6659e` | fired | armed at 0x6659e; eip 0x0006659e, t+26.5s; 1 copy of 12 byte(s) in the dump |
| `accG` | 73 | `preload-post` | `0x665a1` | fired | armed at 0x665a1; eip 0x000665a1, t+26.7s; 1 copy of 11 byte(s) in the dump |
| `accG` | 73 | `postload` | `0x665e1` | fired | armed at 0x665e1; eip 0x000665e1, t+26.8s; 1 copy of 13 byte(s) in the dump |
| `accG` | 73 | `post-endload` | `0x73712` | silent | armed at 0x73712; no stop in 150s; 1 copy of 24 byte(s) in the dump |
| `accH` | 73 | `open` | `-` | unread | the step printed no reading for this label |
| `accH` | 73 | `endload-zero` | `-` | unread | the step printed no reading for this label |
| `accH` | 73 | `loop` | `-` | unread | the step printed no reading for this label |
| `accH` | 73 | `preload-call` | `-` | unread | the step printed no reading for this label |
| `accH` | 73 | `preload-post` | `-` | unread | the step printed no reading for this label |
| `accH` | 73 | `postload` | `-` | unread | the step printed no reading for this label |
| `accH` | 73 | `post-endload` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `list-copy` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `list-drain` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `list-sort` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `loading-log` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `need-load-test` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `linker-assert` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `postload-gate` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `postload-first` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `postload-second` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `open` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `preload-call` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `preload-post` | `-` | unread | the step printed no reading for this label |
| `accI` | 73 | `post-pass` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `open` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `postload-first` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `postload-second` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `second-loop` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `conditional-postload` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `package-head` | `-` | unread | the step printed no reading for this label |
| `accJ` | 73 | `package-slot-clear` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `open` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `postload-first` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `postload-second` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `second-loop` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `conditional-postload` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `package-head` | `-` | unread | the step printed no reading for this label |
| `accK` | 73 | `package-slot-clear` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `open` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `postload-first` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `postload-second` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `second-loop` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `conditional-postload` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `package-head` | `-` | unread | the step printed no reading for this label |
| `accL` | 73 | `package-slot-clear` | `-` | unread | the step printed no reading for this label |
<!-- /generated:checkpoint-arms -->

The next instrument was the wrapper's other side: `object-return` `0x7370a`, `init` `0x134f74`, `failed`
`0x135678` and the cast body `0x77300`. **Answered by `accF`** (*The wrapper returns the object, and the load
stops inside `EndLoad`*): the object return fires 0.2 s after `open` and **neither log follows it in 150 s**, and
the cast body is not an arm -- it is the `postcall` site already measured, entered by the wrapper's class check.

## The wrapper returns the object, and the load stops inside `EndLoad` (2026-11-30)

One boot (`accF`) on the overlaid disc at map index 12, the same schedule as `accD`/`accE`, and the set
`tools/xemu/arms/load-far-side.tsv`: `open` `0x134eb1` carried in as the reach control, `object-return` `0x7370a`
for the wrapper's success return, and the loader's two logs -- `init` `0x134f74` and `failed` `0x135678`. All four
patterns sit once in the image at the sites their rows name, and the stub reported four of four armed.

- **The wrapper returns an object, and the class check is passed.** `open` fires at **+33.1 s** (`eip 0x134eb1`,
  the `Loading save game` log) and `object-return` **0.2 s later at +33.3 s**. `0x7370a` is the *success* path of the
  typed wrapper `0x73660`: it is reached only when the resolver's value is non-null and the class check at `0x77300`
  has returned it (`test esi,esi` / `jne 0x736fe` / `test bl,0x10` / `jne 0x7370a`), so the name resolution and the
  class test both complete and the wrapper is returning `[obj+0x28]` to its only caller. The stop's own stack window
  agrees: the top of the frame holds `0x00134f69`, the loader's return address.
- **Neither loader log follows it.** `init` and `failed` stay silent for the rest of the 150 s window -- 116 s after
  the return -- so the loader's `test eax,eax` at `0x134f6c` never reached either side of its branch. The load is
  therefore **not** blocked in the resolver (measured by `accE`) and **not** in the loader's return test: the block
  is between the wrapper's return path and the loader's next instruction.
- **What runs there is `EndLoad()`.** The success path is four instructions -- `mov esi,[esi+0x28]`, `call 0x66470`,
  `mov eax,esi`, `ret` -- and `0x66470` is `Core_UnObj` (496 bytes) whose own asserts name it: `GObjBeginLoadCount>0`
  (`0x6649c`) and `Obj->GetLinker()` (`0x66577`), both naming
  `\alienbrainWork\Stargate-sg1\Game\GameXBOX\Core\Src\UnObj.cpp`, with the count decremented at `0x664b3` and
  the "reached zero" branch at `0x664b9`. That is `UObject::EndLoad()`: it walks every object the load began loading
  (`0x6655c`-`0x665a1`), and calls each one's linker preload virtual (`call *0x10(%edx)` at `0x6659e`). So the
  checkpoint's object resolves, passes the class check, the engine enters the preload pass -- and the loader never
  comes back to test the value.
- **The guest falls there.** The shot 30 s after the submit repaints 7,092 px into a HUD-less frame; the picture is
  then byte-identical at +60 s, +100 s and every later shot, and the CPU is **6 of 6 samples in the kernel**
  (`0x80024a97`/`0x80024a98`) from +30 s on. The control `accD` -- same disc, same schedule, a name no file answers
  -- stays in user space with a live console and pad, so the fall belongs to the load, and this boot places it after
  the object return, inside `EndLoad`'s preload loop rather than in the resolver or the loader's test.

The next instrument is that loop: `endload` `0x66470`, the loop head `0x66560`, the per-object preload
`call *0x10(%edx)` at `0x6659e`, and `post-endload` `0x73712` -- four arms, one boot, this disc. If the loop head
fires and `0x73712` does not, the block is one object's preload and the stop's registers name the object being
preloaded; if the loop head is silent, `EndLoad`'s walk never started and `0x664b9`'s count is the thing to read.

## What the preload pass walks, block by block (2026-11-30)

The far side's answer raised the next question in the body it points at: `0x66470` is 496 bytes, and the loader
never gets its value back. `tools/loadgame-endload.py` (`make loadgame-endload`) reads that body as basic blocks
-- **156 instructions in 32 blocks** -- with a verified arm at every site the measurement below leans on, and the
committed census is `inventory/loadgame_endload_blocks.csv`. Its literals name it: `GObjBeginLoadCount>0`
(asserted at `0x664a6`), `Obj->GetLinker()` (`0x66581`) and the pass's own `Loading objects...` (`0x66544`), all
out of `\\alienbrainWork\\Stargate-sg1\\Game\\GameXBOX\\Core\\Src\\UnObj.cpp` -- `UObject::EndLoad`.

- **Only the last load of a batch does the work.** The body asserts the counter, decrements `0x6c20f8` at
  `0x664b3` and jumps straight to its epilogue (`jne 0x6664f`) while the count is still non-zero. Every load but
  the last returns immediately, so the checkpoint's own load is the one that reaches the pass -- and if a stop is
  ever taken at `0x664b9` with the branch taken, an earlier load in the same batch is still outstanding and the
  checkpoint is not what is being walked.
- **The pending objects are copied out and ordered before they are touched.** It builds a stack list from
  `0x6c2194` (data) / `0x6c2198` (count), zeroes the global's count and max (`0x66520`, `0x66526`), calls
  `FUN_00074a20` -- a quicksort on the midpoint pivot, an insertion sort under 8 -- and logs `Loading objects...` before the walk. The log is the pass's own
  announcement: it fires before the first object is preloaded, so its absence in a run means the pass was never
  entered, not that the walk was silent.
- **The walk preloads what still needs its data.** Per object it tests flag bit `0x200` at `+0x1c`
  (`test ah,0x2`); a set bit means the object still needs loading, so it takes the object's linker at `+0x10`
  (asserted non-null -- `Obj->GetLinker()`), reads the linker's vtable out of the field at
  `+0xb8`, and calls that vtable's slot `+0x10` with the object as its only argument (`0x6659e`). That is the
  preload; it is the one call in the body that can read a package off the disc, and so the one place a load of
  this size can block without a log.
- **Two more virtuals follow it, gated on the linker.** When the linker's `+0xf4` word is non-zero the body calls
  the *object's* own vtable slot `0x3c` with `(0)` and slot `0x6c` with `(0,1)`; a zero word skips both. Which
  two virtuals those slots are is not named by anything in this body -- it is a residue, not a guess
  (`Not measured`).
- **A second pass runs after the walk, and then the tail clears package slots.** Once the pending list is empty
  the body calls `FUN_00062f40` once per object of the copied array -- an unconditional post-load sweep, not
  gated on the flag test. The tail then walks the loaded-package array (`0x6c2188` data / `0x6c218c` count),
  each package's own entry array at `+0x7c` with count `+0x80`, and zeroes an entry's `+0x10` pointer when the
  object it names does not carry flag `0x4000000`, before the local list's destructor-shaped tail (`Core_UnTemplate` `0x1c750`, entered with `ecx` = the list).

<!-- generated:loadgame-endload -->
**`UObject::EndLoad` is 156 instructions in 32 basic blocks, 11 calls and 5 literals: 24 named arms, one batch counter, one pending list, one preload walk, one post-load dispatch and the export-map tail.**

| arm | site | what the instruction is |
|---|---:|---|
| `load-counter` | `0x06648b` | reads the batch counter `GObjBeginLoadCount` before the assert |
| `count-assert` | `0x0664a6` | asserts `GObjBeginLoadCount>0` (line 0x1066 of `UnObj.cpp`) |
| `count-dec` | `0x0664b3` | decrements the batch counter |
| `count-test` | `0x0664b9` | `jne` to the epilogue: every load but the batch's last returns here |
| `pending-count` | `0x0664cd` | reads the pending list's count; zero skips the whole pass |
| `list-copy` | `0x06650e` | takes the pending list's data pointer for the copy into the local array |
| `list-drain` | `0x066520` | zeroes the global list's count (and `0x6c219c`, its max) after the copy |
| `list-sort` | `0x066539` | orders the copied list before any object is touched |
| `loading-log` | `0x066544` | logs `Loading objects...`, the pass's own announcement |
| `walk-head` | `0x066560` | the walk's head: the index against the copied list's count |
| `need-load-test` | `0x06656d` | tests flag bit `0x200` at `+0x1c` -- the object still needs its data |
| `linker-assert` | `0x066581` | asserts `Obj->GetLinker()` (line 0x1093) before the preload |
| `preload-virtual` | `0x06659e` | calls the linker's vtable slot `+0x10` with the object -- the preload |
| `postload-gate` | `0x0665a4` | tests the linker's `+0xf4` word, which gates the two calls after the preload |
| `postload-first` | `0x0665b1` | the object's own vtable slot `0x3c`, called with `(0)` |
| `postload-second` | `0x0665bb` | the object's own vtable slot `0x6c`, called with `(0,1)` |
| `post-pass` | `0x0665e1` | the second pass: one call per copied object, unconditional on the flag test |
| `tail-gate` | `0x0665f1` | the counter whose zero skips the whole tail; the body clears it at `0x66641` |
| `package-head` | `0x066610` | the tail's loop head: one element is a loaded package |
| `package-count` | `0x066619` | the package's entry count, against the entry index in `edx` |
| `package-stride` | `0x066623` | the entry stride: 28-byte records, the size `Core_UnLinker` walks at `0x50af1` |
| `package-slot-clear` | `0x066635` | zeroes an entry's object pointer when the object lacks flag `0x4000000` |
| `tail-reset` | `0x066641` | clears the counter the tail was gated on, before the local list's destructor |
| `epilogue` | `0x06664f` | the epilogue the count test and the fall-through both reach |

The globals it touches, in the order it first touches them:

| global | what the code does with it |
|---|---|
| `0x6c20f8` GObjBeginLoadCount | asserted >0, decremented, and tested for zero -- the batch counter |
| `0x6c2194` pending objects, data | the array pointer copied into the local list |
| `0x6c2198` pending objects, count | zero skips the pass; drained before the list is copied |
| `0x6c219c` pending objects, max | cleared with the count when the list is emptied |
| `0x6c2100` the tail's counter | a zero skips the import-map sweep; incremented by the 28-byte record constructor `ctor_FObjectImport` and cleared by the tail |
| `0x6c2188` loaded packages, data | the array the tail walks, one loaded package per element |
| `0x6c218c` loaded packages, count | the tail's outer loop bound |
| `0x5bf508` the log handle | the first argument of the `Loading objects...` log |
<!-- /generated:loadgame-endload -->

The next instrument is therefore the walk itself, and it needed **seven** arms rather than the four the previous
section proposed: `endload-zero` `0x664bf` (the body only the last EndLoad of a batch reaches), `loop` `0x66560`
(the head, so it fires only if the list is non-empty), `preload-call` `0x6659e` and `preload-post` `0x665a1`
(the virtual and the instruction after it -- a stop at the first with no stop at the second names the virtual that
never returned), `postload` `0x665e1` (the second pass), `post-endload` `0x73712` (the wrapper resumes) and
`open` carried in as the reach control. The set is `tools/xemu/arms/load-preload.tsv`.

## The tail is an import-map sweep, and the second loop is the post-load dispatch (2026-11-30)

The residue list named three calls the checkpoint's `EndLoad` could be inside and two post-load virtuals nothing had
named. One read of the body's back half -- now six more arms in `inventory/loadgame_endload_blocks.csv` -- and one
dword scan of the three slots answer both without a boot.

- **The second loop is the post-load dispatch, not a sweep.** `FUN_00062f40` (`0x665e1`'s only callee, 117 bytes in
  `Core`) tests `ObjectFlags` bit `0x01000000`, clears it (`and eax,0xdeffffff`), calls the object's vtable slot
  `0x24` with `this` (`call DWORD PTR [eax+0x24]`, `0x62f57`), and then tests bit `0x20000000`: when the callee did
  not set it, it formats the class name into a buffer (`%s ` at `0x4dd744`, the name entry at `[class+0x20]`
  through `0x6be0d8`), appends the object's own name (`0x62d90` at `0x62f99`), and warns
  `%s failed to route PostLoad` (`0x4dd7a0`). The slot it calls is `0x00066de0`, whose first instruction ORs
  `0x20000000` into `ObjectFlags` -- so the pair agrees: the callee is the object's `PostLoad`, and `0x62f40` is the
  conditional dispatch around it. `UObject::EndLoad`'s second loop is therefore one `ConditionalPostLoad` per loaded
  object.
- **The tail is gated on a counter, and it clears import-map object pointers.** The body only enters the tail when
  the dword at **`0x6c2100`** is non-zero, and it clears that word at `0x66641`. The same word is incremented by
  `ctor_FObjectImport`, a 61-byte constructor of a 28-byte record (the names of its class's package and
  of its class at `+0`/`+0x4`, zero at `+0x8`, its own name at `+0xc`, the object itself at `+0x10`, zero at `+0x14`, `-1` at `+0x18`),
  so the counter counts those records alive. The sweep walks the loaded-package array (`0x6c2188` data / `0x6c218c` count), each package's entry array
  at `+0x7c` with count `+0x80`, at a 28-byte stride (`imul eax,eax,0x1c` at `0x66623`), and zeroes an entry's
  object pointer at `+0x10` when that object does not carry flag `0x4000000`. `Core_UnLinker` walks the same array
  at the same stride (`imul edi,edi,0x1c` over `[ecx+0x7c]` at `0x50af1`), so the entries are the linker's import
  records and the tail makes the import maps let go of every object without that flag. (Until 2026-12-22 this page said export records. The
  constructor's name, from the Linux client, and its fields settle it: an import holds two class names and no serial offset.)
- **Both post-load virtuals resolve by table, and neither is named by a string.** Read out of every class table
  (`inventory/xbe_class_tables.csv`, 492 of them): slot `0x6c` holds one body everywhere -- `0x00062520`, 70 bytes,
  `ret 8`, which sets `ObjectFlags` bit `0x8000` when the class word `+0x498` carries `0x4000000` and the flags lack
  `0x8000`/`0x0200` (what the script function `MarkForSaveGame` calls, see *What a checkpoint holds*); slot `0x3c` holds `0x00031e70` (a one-instruction `ret 4`) in 327 tables and `0x000c6bf0` in the
  other 165; slot `0x24`, the dispatch's callee, holds `0x00066de0` in 270 and `Core_UnTemplate` (`0x000c6ad0`) in
  153. The *share* is the evidence: a slot with a single implementation across all 492 tables is a base-class
  virtual, and no assert or log string in the image names it. `0x6c` has its name from the script function since 2026-12-18.
- **The six new arms.** `tail-gate` `0x665f1` (reads `0x6c2100`), `package-head` `0x66610` (reads the package array),
  `package-count` `0x66619` (`[ecx+0x80]`), `package-stride` `0x66623` (`imul ...,0x1c`), `package-slot-clear`
  `0x66635` (the `+0x10` store) and `tail-reset` `0x66641` (clears the counter). Each is verified against the
  instruction at its site, so the body that moves fails `make loadgame-endload` instead of leaving a stale row.

## What a checkpoint holds: marked objects, persistent properties (2026-12-18)

`UObject_MarkForSaveGame` (`0x00062520`, slot `0x6c` of every class table) sets `ObjectFlags` `0x8000` when the class word `+0x498` has
`0x4000000`. The script function `MarkForSaveGame` does nothing else than call it. It takes a property and a force argument:

* **Forced**, it marks the object, also while a map loads.
* **With a property**, it marks the object when that property is `persistent` (`PropertyFlags` `0x80000`), and not while a map loads
  (`0x5fe14c` is 1 then).

So a script does not have to ask for it. The engine marks an object that is spawned, changes its state, gets a new value in a
`persistent` variable, or is moved, turned, scaled or attached by a script. UT2004 3236 does not have this method, which is why several
of these functions come out unequal in `FORK_NATIVE.md`.

**The writing side.** The writer calls the serializer `0x0006f4b0` with no object flags, so it starts from the level and follows
references to objects of classes with `0x4000000`. The constructors of the save-game linkers set the archive field `+0x3c` (`0x00053394`
for the saver, `0x000533d9` for the loader). The field has these effects:

* `UObject::Serialize` (`0x00063f70`) returns at once for an object without the mark. The object is still in the export table, with size 0.
  The loader skips `Serialize` for an export of size 0 (`0x0004fd6c`).
* The property writer (`0x0003bdc0`) leaves out every property that is not `persistent`.
* Some classes write nothing at all: sounds, meshes, palettes, primitives, players.

**Against the nine shipped files.** 1,576 pairs of a class and a property occur in them, and every one is `persistent`; `--check` tests this.
316 of the 1,776 exports have size 0. That fits the rule but does not prove it, because the stored flags do not include the mark.

The bit `0x8000` has a second use: the linker sets it on an object while it loads its data, and clears it after (`0x0004fd7c`,
`0x0004fd92`).

`inventory/save_marking.csv`, `tools/save-marking.py` (`make save-marking`).

<!-- generated:save-marking -->
25 calls in the engine mark an object, besides the script function's own.

| site | function | marks |
|---|---|---|
| `0x00020f16` | `AActor_Spawned` | always |
| `0x0004089d` | `UObject_execLetBool` | for a `persistent` property |
| `0x00047999` | `UObject_execLet` | for a `persistent` property |
| `0x000490b4` | `UObject_GotoState` | always |
| `0x0004c1fc` | `UObject_CallFunction` | for a `persistent` property |
| `0x000665bb` | `UObject_EndLoad` | always |
| `0x00084e1d` | `AxEmitter_Spawned` | always |
| `0x0008a7f9` | `AxProcMesh_Spawned` | always |
| `0x0008c5f1` | `AxWeatherEffect_Spawned` | always |
| `0x00090d41` | `KInitActorKarma` | always |
| `0x001118d9` | `AController_Spawned` | always |
| `0x0012c369` | `AFluidSurfaceInfo_Spawned` | always |
| `0x0017b4b9` | `AMover_Spawned` | always |
| `0x0018da19` | `AEmitter_Spawned` | always |
| `0x0020e76c` | `execSetCollision` | always |
| `0x0020e8b5` | `execSetCollisionSize` | always |
| `0x0020e96a` | `execSetBase` | always |
| `0x0020ea62` | `AActor_execSetDrawScale` | always |
| `0x0020eb8b` | `AActor_execSetDrawScale3D` | always |
| `0x0020f23b` | `execSetLocation` | always |
| `0x0020f2cb` | `AActor_execSetLocationNoCollision` | always |
| `0x0020f382` | `AActor_execSetRelativeLocation` | always |
| `0x0020f63e` | `execSetRotation` | always |
| `0x0020f8c1` | `execSetOwner` | always |
| `0x002130f5` | `AActor_execSetRelativeRotation` | always |

| site | function | a save-game archive leaves out |
|---|---|---|
| `0x0003be7c` | `UStruct_SerializeTaggedProperties` | a property that is not `persistent` |
| `0x0003c34a` | `UStruct_SerializeTaggedProperties` | a property that is not `persistent` |
| `0x00063f76` | `UObject_Serialize` | an object without the mark |
| `0x000a73f6` | `UKMeshProps_Serialize` | everything |
| `0x000e1d75` | `UProceduralSound_Serialize` | everything |
| `0x000e3da5` | `USound_Serialize` | everything |
| `0x000e4e65` | `USoundGroup_Serialize` | everything |
| `0x000f91e6` | `UViewport_Serialize` | everything |
| `0x00131908` | `UPolys_Serialize` | everything |
| `0x00172ae5` | `UMesh_Serialize` | everything |
| `0x001bdcd4` | `UPlayer_Serialize` | everything |
| `0x001ca686` | `UPrimitive_Serialize` | everything |
| `0x002711ad` | `UTerrainSector_Serialize` | everything |
| `0x0027bf85` | `UPalette_Serialize` | everything |
| `0x0028d025` | `UVertMeshInstance_Serialize` | everything |
| `0x0028ed66` | `UVertMesh_Serialize` | everything |
<!-- /generated:save-marking -->

## The arm sets are checked against the image before a boot spends them (2026-11-30)

Every set in this section is a committed file under `tools/xemu/arms/`, and each row's pattern is the
instruction's own bytes, so the bytes that measure a branch outlive the run that armed them. That is only a
measurement if the pattern is **unique**. `--brk-copies=1` reports the first hit and spends the label, so a pattern
that also sits in another body stops *there*: the site the row names never stops, and the run comes back with a
silent arm that is indistinguishable from a branch not taken -- which is how `accB`'s lost boot read.

`tools/xemu/checkpoint-arms.py` (`make checkpoint-arms`) answers that from `default.xbe` alone: one copy in the
image, at the VA the row names. `make ci` holds the CSV to the sets and to this block on a machine with no dump,
and rebuilds the CSV where the image is present, so a pattern that stops being unique is a red gate rather than a
future silent arm.

<!-- generated:checkpoint-armsets -->
**58 arm(s) in 7 committed set(s); every pattern occurs once in the image, at the site its row names.**

| set | arms | all at their site | all one copy |
|---|---:|---|---|
| `load-acceptance` | 7 | yes | yes |
| `load-endload-tail` | 7 | yes | yes |
| `load-far-side` | 4 | yes | yes |
| `load-interior` | 4 | yes | yes |
| `load-preload-deep` | 13 | yes | yes |
| `load-preload` | 7 | yes | yes |
| `load-second-window` | 16 | yes | yes |

| set | label | site | bytes | copies | at site |
|---|---|---:|---|---:|---|
| `load-acceptance` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-acceptance` | `init` | `0x134f74` | `8b1500f55b0068988e500052` | 1 | yes |
| `load-acceptance` | `failed` | `0x135678` | `a1d0be5f0068888d500050e8` | 1 | yes |
| `load-acceptance` | `pkgmissing` | `0x72cec` | `68b8054e00e88a57feff8b4e` | 1 | yes |
| `load-acceptance` | `filemissing` | `0x72d39` | `689c054e00e83d57feff83c4` | 1 | yes |
| `load-acceptance` | `alloc` | `0x7305d` | `e83e98ffff83c42085c07475` | 1 | yes |
| `load-acceptance` | `alloc0` | `0x730bd` | `e8de97ffff83c42085c07415` | 1 | yes |
| `load-endload-tail` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-endload-tail` | `postload-first` | `0x665b1` | `ff503c8b166a01538bceff52` | 1 | yes |
| `load-endload-tail` | `postload-second` | `0x665bb` | `ff526c8b4de447eb9ca19821` | 1 | yes |
| `load-endload-tail` | `second-loop` | `0x665e1` | `e85ac9ffff8b4de4a198216c00` | 1 | yes |
| `load-endload-tail` | `conditional-postload` | `0x62f40` | `568bf18b461ca9000000` | 1 | yes |
| `load-endload-tail` | `package-head` | `0x66610` | `8b0d88216c008b0cb13b9180` | 1 | yes |
| `load-endload-tail` | `package-slot-clear` | `0x66635` | `89581042ebd546ebc28d4de0` | 1 | yes |
| `load-far-side` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-far-side` | `object-return` | `0x7370a` | `8b7628e85e2dffff8bc6` | 1 | yes |
| `load-far-side` | `init` | `0x134f74` | `8b1500f55b0068988e500052` | 1 | yes |
| `load-far-side` | `failed` | `0x135678` | `a1d0be5f0068888d500050e8481ef2ff` | 1 | yes |
| `load-interior` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-interior` | `resolver` | `0x72b70` | `558bec6aff68366d3f0064a100000000` | 1 | yes |
| `load-interior` | `allocator` | `0x6c8a0` | `83ec0c568b74242885f657751768c1150000` | 1 | yes |
| `load-interior` | `postcall` | `0x736dd` | `e81e3c00008bf083c40485f67513` | 1 | yes |
| `load-preload-deep` | `list-copy` | `0x6650e` | `8b3594216c008d3cbaf3a56a` | 1 | yes |
| `load-preload-deep` | `list-drain` | `0x66520` | `891d98216c00891d9c216c00` | 1 | yes |
| `load-preload-deep` | `list-sort` | `0x66539` | `e8e2e400008b1508f55b0068` | 1 | yes |
| `load-preload-deep` | `loading-log` | `0x66544` | `68d4dd4d00680803000052e8` | 1 | yes |
| `load-preload-deep` | `need-load-test` | `0x6656d` | `f6c402744f395e1075176893` | 1 | yes |
| `load-preload-deep` | `linker-assert` | `0x66581` | `68c0dd4d00e8a524ffff83c4` | 1 | yes |
| `load-preload-deep` | `postload-gate` | `0x665a4` | `3998f400000074128b06538b` | 1 | yes |
| `load-preload-deep` | `postload-first` | `0x665b1` | `ff503c8b166a01538bceff52` | 1 | yes |
| `load-preload-deep` | `postload-second` | `0x665bb` | `ff526c8b4de447eb9ca19821` | 1 | yes |
| `load-preload-deep` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-preload-deep` | `preload-call` | `0x6659e` | `ff52108b46103998f4000000` | 1 | yes |
| `load-preload-deep` | `preload-post` | `0x665a1` | `8b46103998f40000007412` | 1 | yes |
| `load-preload-deep` | `post-pass` | `0x665e1` | `e85ac9ffff8b4de4a198216c00` | 1 | yes |
| `load-preload` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-preload` | `endload-zero` | `0x664bf` | `33c9895dfc895de0894de4895de8` | 1 | yes |
| `load-preload` | `loop` | `0x66560` | `3bf97d608b45e08b34b8` | 1 | yes |
| `load-preload` | `preload-call` | `0x6659e` | `ff52108b46103998f4000000` | 1 | yes |
| `load-preload` | `preload-post` | `0x665a1` | `8b46103998f40000007412` | 1 | yes |
| `load-preload` | `postload` | `0x665e1` | `e85ac9ffff8b4de4a198216c00` | 1 | yes |
| `load-preload` | `post-endload` | `0x73712` | `8bc68b4df464890d000000005f5e5b8be55dc3e8462dffff` | 1 | yes |
| `load-second-window` | `open` | `0x134eb1` | `68108f500050e81426f2ff` | 1 | yes |
| `load-second-window` | `walk-head` | `0x66560` | `3bf97d608b45e08b34b8` | 1 | yes |
| `load-second-window` | `need-load-test` | `0x6656d` | `f6c402744f395e1075176893` | 1 | yes |
| `load-second-window` | `preload-call` | `0x6659e` | `ff52108b46103998f4000000` | 1 | yes |
| `load-second-window` | `preload-post` | `0x665a1` | `8b46103998f40000007412` | 1 | yes |
| `load-second-window` | `postload-gate` | `0x665a4` | `3998f400000074128b06538b` | 1 | yes |
| `load-second-window` | `postload-first` | `0x665b1` | `ff503c8b166a01538bceff52` | 1 | yes |
| `load-second-window` | `postload-second` | `0x665bb` | `ff526c8b4de447eb9ca19821` | 1 | yes |
| `load-second-window` | `second-loop` | `0x665e1` | `e85ac9ffff8b4de4a198216c00` | 1 | yes |
| `load-second-window` | `conditional-postload` | `0x62f40` | `568bf18b461ca9000000` | 1 | yes |
| `load-second-window` | `tail-gate` | `0x665f1` | `391d00216c00744533f6bf00` | 1 | yes |
| `load-second-window` | `package-head` | `0x66610` | `8b0d88216c008b0cb13b9180` | 1 | yes |
| `load-second-window` | `package-count` | `0x66619` | `3b91800000007d1a8bc26bc0` | 1 | yes |
| `load-second-window` | `package-stride` | `0x66623` | `6bc01c03417c8b48103bcb74` | 1 | yes |
| `load-second-window` | `package-slot-clear` | `0x66635` | `89581042ebd546ebc28d4de0` | 1 | yes |
| `load-second-window` | `tail-reset` | `0x66641` | `891d00216c00885dfce80161` | 1 | yes |
<!-- /generated:checkpoint-armsets -->

## The pass completes on an ordinary load; the checkpoint's never leaves it (2026-11-30)

One boot (`accG`) on the overlaid disc at map index 12, the same schedule as `accF`, and the seven-arm set
`tools/xemu/arms/load-preload.tsv` -- `open` as the reach control, then the pass's own arms. All seven patterns
sit once in the image at their sites and once in guest RAM; the stub reported seven of seven armed.

- **A pass that is entered and finishes.** `endload-zero` fires **0.2 s** after the arming, and no `loop` follows
  it: that early call takes the count to zero with an **empty** pending list, so it reaches the body and leaves
  through the tail. The populated pass then fires `loop` at **+26.3 s**, `preload-call` at **+26.5 s**,
  `preload-post` at **+26.7 s** and `postload` at **+26.8 s** -- head, linker preload, its return and the second
  pass, all inside **0.5 s**. So the pass is not inherently blocking: on an ordinary object load it walks, calls
  one linker's preload virtual (the stop at `0x6659e` carries the pushed object `0x08d00600` at the top of the
  stack), gets it back and sweeps the copied list, all before the load returns.
- **Both completions came through the *untyped* wrapper.** The `endload-zero` and `loop` stops carry the return
  address `0x73409` -- the instruction after `call 0x66470` at `0x73404`, inside `Core_UnObj` `0x73250` (694
  bytes), a sibling of the typed wrapper `0x73660` that calls `EndLoad` without a class check. The typed wrapper's own call site is
  `0x7370d`, and its resume `0x73712` is what stays silent.
- **The checkpoint's load never returns from `EndLoad`.** `open` (the `Loading save game` log) fires at
  **+35.5 s** -- 9.2 s after that completed pass -- and `post-endload` `0x73712` is silent for the whole 150 s
  window. `EndLoad` has exactly two exits and both land on `0x6664f` and return to that instruction: the early
  return the count test takes (`jne 0x6664f`, `0x664b9`) and the epilogue after the pass. Neither happened, so
  the checkpoint's `EndLoad` did enter the zero-body and did not leave it. The block is one of the three calls
  inside the pass -- the copy/sort, the preload virtual at `0x6659e`, or the second pass's `FUN_00062f40` -- and
  not the resolver, not the loader, and not the wrapper.
- **The picture and the CPU agree with `accF`.** The shot 30 s after the submit repaints 9,355 px into a
  HUD-less frame, and the CPU is **6 of 6 samples in the kernel** from +30 s on. The body's only read of the
  disc is the preload virtual, so a read that never completes is the shape both readings have: the pass runs,
  the preload is called for an object whose data is not in the file it is asking for, and the guest waits in the
  kernel for an answer that does not come.

**Narrowed by the boot after it, and the preload hypothesis is withdrawn.** That window is built below and
`accI`'s ordered trace replaces the bracket with a reading: the checkpoint's pass reaches the per-object
post-load calls at +35.2 s and +35.4 s, which can only follow a preload that **returned**, and then stops
(*The trace through the loader*). So "a disc read that never completes" is not the shape; the block is after
the post-load calls.

## The trace through the loader: the checkpoint's pass gets past the preload and stops after the post-load calls (2026-11-30)

Two boots. `accH` built the kept window and measured a property of it; `accI` added the one knob that turns a kept
window into an ordered trace, and the trace reads the checkpoint's pass.

- **A kept arm without a per-copy limit re-traps on its own address.** `SG1_BRK_KEEP=1` alone (`accH`, the seven arms
  of `load-preload.tsv`) recorded **forty stops on `0x664bf`** between **+26.2 s and +29.5 s** and nothing else: a Z0
  breakpoint is still planted on the instruction a stop reported, and `drive.py` resumes from that eip, so the CPU
  traps again before it can retire. A kept window needs a per-copy limit, not a step-over.
- **`SG1_BRK_KEEP_STOPS=1` makes it a trace.** With `--brk-keep-stops` the copy retires on its first hit, the wait
  ends when every arm has fired, and the log is the **order** the sites were reached.
- **The thirteen arms and what each reads.** `tools/xemu/arms/load-preload-deep.tsv` arms the pass's copy
  (`0x6650e`), the drain that empties the global list (`0x66520`), the sort (`0x66539`), the `Loading objects...` log
  (`0x66544`), the per-object flag test (`0x6656d`), the linker assert (`0x66581`), the preload virtual (`0x6659e`),
  its return (`0x665a1`), the gate that decides the two calls after it (`0x665a4`), the object's own slots
  (`0x665b1`, `0x665bb`), the second loop (`0x665e1`) and `open` (`0x134eb1`) as the reach control -- thirteen arms,
  one copy each in guest RAM (*The arm sets are checked against the image*).
- **The ordinary pass, in order, one object, 1.1 s.** `accI` armed all thirteen, typed the same schedule, and the
  submit at +26.0 s starts: copy **+26.2**, drain **+26.4**, sort **+26.5**, `Loading objects...` **+26.6**, flag
  test **+26.7**, preload call **+26.9**, its return **+27.0**, the gate **+27.1**, the second loop **+27.3**. One
  flag test and one preload: the ordinary pass's copied list held **one** object.
- **The checkpoint's pass gets past the preload and stops after the post-load calls.** `open` fires at **+35.0 s**
  (the loader's own `Loading save game`), then the object's own slots at **+35.2 s** (`+0x3c`, called with `0`) and
  **+35.4 s** (`+0x6c`, called with `(0,1)`), and then **nothing for the remaining 114 s** of the window, with
  `post-endload` `0x73712` silent as in `accG`. The gate at `0x665a4` sits **after** the preload call, so reaching
  those two stops means a preload **returned** for that object.
- **That withdraws the page's earlier reading.** The block is not the copy/sort and not the preload virtual: the
  checkpoint's `EndLoad` walks its list, gets the preload back, and stops **after** both per-object post-load calls.
  What is left is the second loop's `FUN_00062f40` for a later object (`0x665e1`, whose own first hit the ordinary
  pass spent at +27.3) or the tail's package-slot sweep (`0x6c2188`/`0x6c218c`, the `+0x10` store it zeroes).
- **The linker assert is a refusal site, and its silence is a reading.** `0x66581` sits inside the assert's
  *failure* block (asserting `Obj->GetLinker()`, `UnObj.cpp` line 0x1093), so it can only fire when an object has no
  linker; it stayed silent through both passes, which says every object the walk touched had one.
- **The control is still inconclusive, and the CPU reading is not.** The `stat fps` control's own shots stop
  repainting in this boot too (`r0b-30` 215 px, `r0c-70` 35 px) while the CPU runs 6/6 **outside** the kernel, so the
  post-load freeze is not attributable from these shots alone; the samples after the load are 6/6 **in the kernel**
  (`0x80024a97`/`0x80024a98`) in `accG`, `accH` and `accI` alike, which is the load's own signature.

**Next instrument.** The same trace with `--brk-keep-stops=2` on a focused set -- the second loop (`0x665e1`), both
post-load slots and the tail's package-loop head with the `+0x10` store it zeroes -- so the checkpoint's second
pass is separated from the ordinary pass's first and the last stop before the hang names the call. **Measured by
`accJ`/`accK`** (*Two kept budgets*): the set is built and the tail does fire on an ordinary load, but a two-stop
budget is spent by that load before the checkpoint is typed, and the boot that raised it was void -- the
checkpoint's second pass is still unread.

## Two kept budgets: the tail fires on an ordinary load, and a kept Z0 arm measures one visit (2026-11-30)

The focused set the previous section asked for is `tools/xemu/arms/load-endload-tail.tsv`: `open` as the reach
control, both per-object post-load slots, the second loop's call site and its callee, and the tail's package-loop
head and the `+0x10` store it zeroes -- **seven arms, every pattern once in the image at its site** (the arm
census above: 42 arms in 6 sets). Two boots ran it with `SG1_BRK_KEEP=1` and differ only in the per-copy budget.

- **The tail fires on an ordinary load.** `accJ` (two stops per arm): submit at +26.0 s, then `package-head`
  **+26.3 s**, `second-loop` **+26.5 s**, `conditional-postload` **+26.7 s**, `package-slot-clear` **+26.9 s**.
  `accL` (six stops per arm) reaches the same four in the same order at +26.2, +26.8, +27.4 and +27.9 s. So the
  import-map sweep is not dead code: the loop head, the per-object post-load dispatch and the entry clear all run
  before that load returns.
- **A kept Z0 arm re-traps on the instruction it stopped at, so its budget counts resumes, not evaluations.**
  `accL` spends each arm's six stops **at one site, in half a second, at ~0.1 s spacing** (`package-head` stops 1-6
  at +26.2..26.7 s, then `second-loop` 7-12, then `conditional-postload` 13-18, then `package-slot-clear` 19-24,
  every stop at the same eip). The spacing is the stub's round trip: `drive.py` resumes from the stopped eip with
  the breakpoint still planted, so the instruction is never retired until the copy is removed at its budget.
  `--brk-keep-stops=N` therefore reads **one occurrence**; it is a way to silence an arm, not a way to reach a
  later one, and `accH`'s forty stops on `0x664bf` were this effect at the default budget. A two-stop budget is one
  visit as well, which retracts the reading that `accJ`'s paired stops were two objects.
- **The checkpoint's pass reaches the two post-load virtuals and has no armed label left.** `accJ`: `open` at
  **+34.2 s**, then `postload-first` **+34.6 s** and `postload-second` **+34.8 s**, then the wait ended with
  *every armed copy reached*. `accL`: `open` at **+35.6 s**, `postload-first` at **+36.3 s**, `postload-second` at
  **+36.8 s**, and the 40-stop cap ended the wait at +37.1 s. In both boots the four tail labels had already been
  spent by the travel's own pass nine seconds earlier, so the checkpoint's second pass is still unread -- and one
  object at most passes the per-object gate before the guest falls.
- **The fall is unchanged.** `accJ`'s shot 30 s after the submit repaints 7,221 px into a HUD-less frame, is
  byte-identical at +60 s and +100 s, and the CPU is 6 of 6 in the kernel.
- **`accK` (six stops, same set) is a void boot, and its silence is a reading of the guest.** All seven patterns
  armed, every key accepted, and **no arm fired in the 90 s window, `open` included** -- no load began. The frame
  before the arm step (`r0c-70`, the `stat fps` control) was byte-identical to the one shot 70 s earlier and the CPU
  sampled 0 of 6 in the kernel: the picture had already stopped before the load was typed. This boot's pad `start`
  press then redrew 7,298 px with the CPU back out of the kernel, so a frozen-then-revived picture is not the
  load's signature on its own. Kept as the control it is; it says nothing about `EndLoad`.

**Next instrument.** A **second armed window placed after the travel's pass**, not a bigger budget: the same seven
arms, one stop each, armed by a `--step=brk=` that sits between the travel's `EndLoad` (+26 s) and the checkpoint's
`open` (+35 s), so the tail's sites stop for the checkpoint's second pass rather than the one before it. That boot
names the last call; the HUD frame follows it. **Built and censused 2026-12-01, and neither boot that flew it
reached the arming** (*The second window is built, and its first two boots never reached the guest*).

## The second window is built, and its first two boots never reached the guest (2026-12-01)

The instrument *Two kept budgets* asked for is `tools/xemu/arms/load-second-window.tsv`: **sixteen arms** against
that set's seven, laid over the whole back half of `UObject::EndLoad` in the body's own order -- the walk's head
(`0x66560`), the flag test that decides a preload (`0x6656d`), the preload virtual (`0x6659e`) and its return
(`0x665a1`), the linker gate after it (`0x665a4`), both per-object post-load slots (`0x665b1`, `0x665bb`), the
second loop (`0x665e1`) and its callee (`0x62f40`), the tail's gate (`0x665f1`), the package loop's head, entry
count and 28-byte stride (`0x66610`, `0x66619`, `0x66623`), the `+0x10` slot clear (`0x66635`) and the counter reset
that ends the tail (`0x66641`) -- plus `open` as the reach control. `make checkpoint-arms`: **58 arms over 7 sets,
every pattern once in the image at the site its row names.**

The set is flown with **`SG1_BRK_ARM_AT=30`**, the second armed window as a knob rather than a second step: the
`brk=` step types the schedule from inside its own window and defers the dump and the arming to t+30 s, which is
after the level travel's pass (submit +26 s, its `EndLoad` done by +27.3 s) and before the checkpoint's `open`
(+35 s). Every stop after the arming is therefore the checkpoint's pass, and `--brk-wait` counts from the arming
rather than from the step. The pre-arm window sleeps on the schedule and types it (`brk-send` at 2, 4, 5 and 26 s),
so a deferred arming is still a load boot: `drive.py --selftest` covers the two pure pieces of it, `due_now` and
`next_sleep`, in six cases (41 of 41 pass).

**Both boots that flew it are void, and the void is the host's, not the guest's.** `accM` and `accN` each started
the emulator, mapped its window, and stopped before the QMP socket existed: `drive.py`'s **first** step (the
`device_add usb-kbd` that precedes any typing) answered `FAIL: no QMP socket at .../qmp.sock`, the process sat with
`utime` unchanged across 8 s and 0 CPU-seconds after 44 minutes, and `xemu.log` never printed the `CPU:`/`GL_*`
lines a healthy boot prints. The kernel logged an **amdgpu `MODE1 reset` on `0000:0c:00.0` at 23:52:37**, i.e.
between the last boot that measured anything (`accL`, its tail stops at 23:23) and the first of these. The GPU is
not otherwise broken -- `glxgears` renders at 59 fps, `vulkaninfo --summary` and `eglinfo -B` both answer, and
`glxinfo -B` reports the RX 6600 -- but the same boot stops in the same place on stock GL, with
`LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe`, and with `SDL_VIDEO_X11_FORCE_EGL=0`: the process holds its
render node and polls, and no socket appears.

**So nothing here is a reading about `EndLoad`.** The sixteen arms are unread and the last call before the hang is
still open; what this section records is the instrument, its census, and the shape of a boot that dies before the
first `sendkey` -- so the next run does not spend its window rediscovering it.

**Next instrument.** The same command on a host whose emulator starts (`reboot` the desktop if a boot again answers
`no QMP socket` in its first step, and check `pgrep -xc AppRun` before spending a second one):

    SG1_BRK_FILE=tools/xemu/arms/load-second-window.tsv SG1_BRK_ARM_AT=30 \
      SG1_BRK_KEEP=1 SG1_BRK_KEEP_STOPS=1 tools/xemu/checkpoint-load.sh OUTDIR 12 C_M02B_Secondsymbol.sgs

One stop per arm, in order; the last line before the fall names the call the checkpoint's `EndLoad` is inside, and
the HUD frame follows the same boot's `r1b-30` shot.

## Not measured
* The name of the `Actor`-side dword at `+0x548`: its owner is now bounded (*Whose `+0x548` the gate reads*),
  but the header the build compiled against, or a guest read of the class's property list, is what names it.
* **Which of the pass's last two calls the checkpoint's `EndLoad` is inside**, and **whether play ever resumes**: the
  pass itself is measured to run and finish (0.5 s, `accG`), and `post-endload` `0x73712` staying silent while both of
  `EndLoad`'s exits land on `0x6664f` places the block inside the pass rather than in the resolver, the loader or the
  wrapper (*The pass completes on an ordinary load; the checkpoint's never leaves it*). The ordered traces narrow it
  to two calls: the checkpoint's walk gets its preload back and reaches both per-object post-load calls
  (`0x665b1` at +35.2 s in `accI`, +34.6 s in `accJ` and +36.3 s in `accL`, `0x665bb` after it in each -- one
  occurrence per boot, since a kept arm's second stop is a re-trap and not a second object), then stops. Both remaining calls are named now
  (*The tail is an import-map sweep, and the second loop is the post-load dispatch*): the second loop is
  `UObject::ConditionalPostLoad` (`0x62f40` -- clears `ObjectFlags` bit `0x01000000`, calls the object's `PostLoad`
  in slot `0x24`, warns `%s failed to route PostLoad` when the callee did not set `0x20000000`) and the tail is the
  loaded packages' import-map sweep, gated on the counter at `0x6c2100`. Which of the two the checkpoint's pass
  reaches is still unread -- the travel's own pass spends those labels nine seconds before the checkpoint is typed,
  a six-stop budget only buys more re-traps at the same visit, and `accK` was void -- so the next boot arms a second
  window after the travel's pass (*Two kept budgets*) -- that window is now built and censused, and its first two
  boots are void for a host reason (*The second window is built, and the two boots that flew it never reached the
  guest*), so the last call is still unread. After that, the acceptance question the page was built for, a HUD frame
  after a load. The file search behind the refusals is read
  (*What the object load asks the file table for*): it enumerates `System\<name>*` and no checkpoint name can answer
  there, and the refusal arms cannot be reached by typing a missing name at all -- the console route declines it
  before the loader.

**Answered since this list was written, and kept out of it.** The dispatch slot is named in *The slot the load
dispatches through*: `+0x10` is the two-argument `ProcessEvent` and `Actor` overrides it with a gate. The 32
unexplained tags are settled in *The map's block for the same actor*: 25 are zero references and 7 are the
`ambiguous-name` collision. The residue's construction is settled in *Where the residue is constructed*: 720
of the 1,112 objects are named by a defaults property and spawned generically, 334 by a literal, a string or a cast,
and 58 by nothing in the packages.
