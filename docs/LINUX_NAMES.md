# Names from the Linux and Mac clients of UT2004

The Linux patches of UT2004 contain a client that says it is stripped, but still exports its symbols: 12,178 functions in build 3236, with
name, address and size. That includes what the Windows DLLs never export: Karma with its copy of qhull, zlib, and the ordinary methods of the
engine. Build 3236 is also the build the game's engine was cut from (`docs/ENGINE_LINEAGE.md`).

| file | build | compiler | SHA-256 |
|---|---|---|---|
| `ut2004-lnxpatch3236-1.tar.bz2` | 3236 | | `231cf888fe50eb99ec80b22e5a4dcc23933ef613b4ed4e8d2455e79618d7d3ce` |
| its `System/ut2004-bin` | 3236 | GCC 3.2.3 | `abb6f679778f8ef667ad1aaa6b8397548fade29de6dd03f7472d9ef0b44722a6` |
| `ut2004-lnxpatch3204.tar.bz2` | 3204 | | `b58a732301565824d423005914dbb3927d943b437a3e0c07057515e6af6da9b9` |
| its `System/ut2004-bin` | 3204 | GCC 2.95.3 | `4c901720fcfc63f4f9d4dbeed7c3c21594d9a45b15397c697ea3b17117395eb6` |
| `ut2004-mac-3236-noinstaller.tar.bz2` | 3236 | | `27bb6cbbc49a2aece34a20f6d207b29a49e7ce33ae9ff901c9c6e1c0601e8bf8` |
| its `System/ut2004-bin` | 3236 | Apple GCC, PowerPC | `f740a79900c1a6ad7c24f2afab16e6bfa9ff71eaf05b1f822815a3d63d4d0b40` |

The Mac client is PowerPC code and its symbol table is complete: 13,112 functions, the private ones of each file included, which the Linux
clients do not export.

All were free downloads on `0day.icculus.org/ut2004/` and are gone there. The Internet Archive has them. No file of any of them is in this
repository. The programs are read, never run.

## How a function is matched

The code is GCC's and the game's is Microsoft's, so no bytes agree. `tools/linux-name-match.py` compares what both compilers keep: offsets
into structures, numbers, float constants, strings, and which functions call which. It starts from the names both sides have exactly once and
adds pairs by three rules:

* **global**: each is the other's best partner in the whole program, well ahead of the second best;
* **order**: the same number of functions lies between two paired neighbours on both sides, and nothing speaks against pairing them in turn;
* **local**: each is the other's best partner among the few functions between two paired neighbours.

The three clients are matched separately. They come from different compilers, and one is for another processor, so a wrong pair in one is rarely
repeated in another.

## How far to trust it

The control hides a quarter of the known pairs, four times over, so that each is hidden once, and asks the tool for them. A name is applied if
no client disagrees and one of these holds:

* all three clients have it;
* both Linux clients have it, or 3204 and the Mac;
* at least one client has it by *order*. No such pair was wrong in the control.

3236 and the Mac without 3204 are not enough: 7 of 118 were wrong. Nor is any single client by the other rules.

A name is a match and not a proof. In the control fewer than one in 100 of the accepted pairs is wrong, and a wrong one usually lands on a
similar function of the same file. `symbols/xbe_overrides.csv` marks each of these names with the clients and rules behind it.

A second check comes from the game itself. 364 functions are named `<Class>_GetPrivateStaticClass`, and each of them pushes the name of its
class as a string. All 364 push the class of their name.

Not applied:

* a template, whose copies for other types look the same;
* a name another function has, mostly because C++ allows several `Parse`;
* a class only the Linux build has, such as `USDLClient`. The Xbox has its own class there;
* a name that differs from the map. Most are a missing class (`execNormal`) or the C library function a one-line `app` function calls.

<!-- generated:linux-names -->
| verdict | functions |
|---|---:|
| named: all three clients | 1509 |
| refused: a template or several names | 314 |
| refused: the clients disagree | 198 |
| refused: mac alone, global | 161 |
| refused: 3236 and mac | 137 |
| named: 3236 and 3204 | 106 |
| named: 3204 and mac | 71 |
| refused: 3236 alone, global | 68 |
| known before | 63 |
| differs from the map: all three clients | 61 |
| refused: 3204 alone, global | 57 |
| read in the code | 32 |
| refused: the name is taken | 31 |
| refused: 3236 alone, local | 30 |
| refused: mac alone, local | 27 |
| named: 3236 and mac, order | 20 |
| refused: 3204 alone, local | 16 |
| differs from the map: 3236 and 3204 | 13 |
| differs from the map: mac alone, global | 13 |
| named: 3236 alone, order | 13 |
| refused: a class of the Linux build | 13 |
| differs from the map: 3204 alone, global | 11 |
| differs from the map: 3236 alone, global | 8 |
| differs from the map: 3236 and mac | 8 |
| differs from the map: 3236 and mac, order | 8 |
| named: mac alone, order | 7 |
| differs from the map: 3236 alone, local | 5 |
| named: 3204 and mac, order | 3 |
| named: 3236 and 3204, order | 3 |
| refused: the parameters of an event | 3 |
| differs from the map: 3204 alone, local | 2 |
| differs from the map: 3236 alone, order | 2 |
| differs from the map: 3236 and 3204, order | 2 |
| differs from the map: 3204 and mac | 1 |
| differs from the map: mac alone, local | 1 |
| differs from the map: mac alone, order | 1 |
| named: 3204 alone, order | 1 |

| control: known pairs that were hidden | right | wrong |
|---|---:|---:|
| 3204 alone, global | 119 | 6 |
| 3204 alone, local | 55 | 0 |
| 3204 alone, order | 37 | 0 |
| 3204 and mac | 82 | 0 |
| 3204 and mac, order | 3 | 0 |
| 3236 alone, global | 23 | 6 |
| 3236 alone, local | 40 | 14 |
| 3236 alone, order | 47 | 1 |
| 3236 and 3204 | 52 | 1 |
| 3236 and 3204, order | 34 | 0 |
| 3236 and mac | 145 | 6 |
| 3236 and mac, order | 35 | 0 |
| all three clients | 760 | 5 |
| mac alone, global | 71 | 6 |
| mac alone, local | 15 | 0 |
| mac alone, order | 47 | 0 |
| the clients disagree | 0 | 89 |
<!-- /generated:linux-names -->

## By neighbours

The matcher above follows the order of calls, and needs a caller both builds have. `tools/client-neighbours.py` asks another question: which function of
the client 3236 has the same callers, the same callees and the same strings? A rare neighbour counts more than a common one. The match must be the best
one from both sides, by a clear margin, and the sizes must be in proportion. One shared neighbour is enough only when the matcher above had
seen the same name. Names found this way are neighbours in the next round.

The control hides the name of each function whose name did not come from a client. Most of the wrong ones below are one function under two spellings.

The control is kinder than the real task, because a function that already has a name tends to have named neighbours. So I also read the matches
with little evidence, and six of the first run were wrong. They led to these rules:

* A method must fit the class tables. `APawn_UpdateInAir` was offered for `0x15b280`, which is in the table of every actor.
* Without a second opinion from the matcher above, one kind of evidence is not enough, however often it occurs. `UObject_IsA` was offered for
  `0x19320`, which has 22 of its callers and is the step of an object iterator. `0x67280`, `0x11d460` and `0x2f9020` were wrong with it.
* `0xab1e0` and `0x1e0420` pass every rule and are still wrong. `MISTAKEN` in the tool says why.

All 37 names given on neighbours alone were compared with the client's callers, callees and strings. Of the others, those with one kind of
evidence or at most two shared neighbours were compared too. The rest were not read.

<!-- generated:client-neighbours -->
| rule | named | control right | control wrong |
|---|---:|---:|---:|
| neighbours and strings alone | 37 | 353 | 1 |
| and linux-name-match had the same name | 91 | 124 | 10 |

| control, wrong or another spelling | in the map | this tool |
|---|---|---|
| `0x0004a220` | `execAtEqual_StrStr` | `UObject_execAtEqual_StringString` |
| `0x00058a30` | `appAssertFailed` | `appFailAssert` |
| `0x0007eef0` | `ctor_new` | `ctor_System` |
| `0x00086490` | `ctor_xEmitter` | `ctor_AxEmitter` |
| `0x0008b160` | `ctor_xProcMesh` | `ctor_AxProcMesh` |
| `0x0008d7d0` | `ctor_xWeatherEffect` | `ctor_AxWeatherEffect` |
| `0x00171520` | `Cast_UActionMoveCamera` | `FMatineeTools_GetNextMovementAction` |
| `0x002224e0` | `USkeletalMeshInstance_LinkMeshBonesToMesh` | `LinkMeshBonesToMesh` |
| `0x002dd450` | `_inflateEnd` | `z_inflateEnd` |
| `0x002dd5a0` | `_inflateInit_` | `z_inflateInit_` |
| `0x002dd5c0` | `_inflate` | `z_inflate` |
<!-- /generated:client-neighbours -->

## Names that were wrong

Where the clients agree and the map said something else, the code was read. `CORRECTED` in the tool holds the result with a reason for each:

* Five names from the Linux clients themselves. The engine has private copies of some Karma functions, such as `KBridgeCreate`. The Linux clients
  do not export them, so the library's `MstBridgeCreate` was the best match. The Mac client has both. The game's copies take arguments in
  registers, which the compiler only does for a private function.
* Twelve one-line `app` functions had the name of the C library function they jump to, so the name was in the map twice.
* `UObject_ExecutingBadStateCode` was `UObject_execUndefined`, but it takes one argument and a script function takes two.

## Source file labels

A function that asserts was first named after the file of the assert, such as `Engine_UnChan`. That is no name, so these functions take a name
from here like any other. The label is kept in `inventory/source_labels.csv`, where the module attribution reads it. Pages written before the
renaming call such a function by its label; the address beside it finds the name.

The share of named functions in `docs/STATUS.md` has always counted a source file label as a name. 373 functions still have only a label and 326
only a slot placeholder such as `Factory_vt30`, so 13,721 of 17,738 (77.4%) have a name of their own. That includes 467 array methods named
after the size of the element, such as `TArray_Size24_Empty` (`docs/NATIVE_NOTES.md`); several functions can share such a name.

## More builds do not help

The Internet Archive also has builds 3229 (GCC 2.95.3, as 3204) and 3270 (GCC 3.2.3, as 3236). Their matches are those of the build with the
same compiler: 2,152 of 2,152 functions matched with both 3204 and 3229 get the same name, and 2,323 of 2,323 matched with both 3236 and 3270.
They say nothing a vote could use, so the tool reads one of each.

## Run it

`make linux-names SG1_DUMP=... UT2004_LINUX=...`, with each Linux patch unpacked as `lnx<build>/UT2004-Patch` and the Mac's as `mac3236/ut2004patch`. `APPLY=1` writes the names.
