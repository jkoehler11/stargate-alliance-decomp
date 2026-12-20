# Names from the Linux clients of UT2004

The Linux patches of UT2004 contain a client that says it is stripped, but still exports its symbols: 12,178 functions in build 3236, with
name, address and size. That includes what the Windows DLLs never export: Karma with its copy of qhull, zlib, and the ordinary methods of the
engine. Build 3236 is also the build the game's engine was cut from (`docs/ENGINE_LINEAGE.md`).

| file | build | compiler | SHA-256 |
|---|---|---|---|
| `ut2004-lnxpatch3236-1.tar.bz2` | 3236 | | `231cf888fe50eb99ec80b22e5a4dcc23933ef613b4ed4e8d2455e79618d7d3ce` |
| its `System/ut2004-bin` | 3236 | GCC 3.2.3 | `abb6f679778f8ef667ad1aaa6b8397548fade29de6dd03f7472d9ef0b44722a6` |
| `ut2004-lnxpatch3204.tar.bz2` | 3204 | | `b58a732301565824d423005914dbb3927d943b437a3e0c07057515e6af6da9b9` |
| its `System/ut2004-bin` | 3204 | GCC 2.95.3 | `4c901720fcfc63f4f9d4dbeed7c3c21594d9a45b15397c697ea3b17117395eb6` |

Both were free downloads on `0day.icculus.org/ut2004/` and are gone there. The Internet Archive has them. No file of either patch is in this
repository. The programs are read, never run.

## How a function is matched

The code is GCC's and the game's is Microsoft's, so no bytes agree. `tools/linux-name-match.py` compares what both compilers keep: offsets
into structures, numbers, float constants, strings, and which functions call which. It starts from the names both sides have exactly once and
adds pairs by three rules:

* **global**: each is the other's best partner in the whole program, well ahead of the second best;
* **order**: the same number of functions lies between two paired neighbours on both sides, and nothing speaks against pairing them in turn;
* **local**: each is the other's best partner among the few functions between two paired neighbours.

The two builds are matched separately. They come from different compilers, so a wrong pair in one is rarely repeated in the other.

## How far to trust it

The control hides a quarter of the known pairs, four times over, so that each is hidden once, and asks the tool for them. A name is applied if
both builds agree, or if one build has it by *order* and the other has no match. The other matches of a single build are wrong too often.

A name is a match and not a proof. In the control fewer than one in 100 of the pairs both builds agree on is wrong. A wrong one usually lands on
a similar function of the same file. `symbols/xbe_overrides.csv` marks each of these names with the builds and rules behind it.

A second check comes from the game itself. 355 functions are named `<Class>_GetPrivateStaticClass`, and each of them pushes the name of its
class as a string. All 355 push the class of their name.

Not applied:

* a template, whose copies for other types look the same;
* a name another function has, mostly because C++ allows several `Parse`;
* a class only the Linux build has, such as `USDLClient`. The Xbox has its own class there;
* a name that differs from the map. Most are a missing class (`execNormal`) or the C library function a one-line `app` function calls.

<!-- generated:linux-names -->
| verdict | functions |
|---|---:|
| named: both builds | 1592 |
| refused: a template or several names | 298 |
| refused: 3236 alone, global | 178 |
| refused: 3204 alone, global | 142 |
| refused: the builds disagree | 123 |
| differs from the map: both builds | 89 |
| refused: 3236 alone, local | 64 |
| known before | 27 |
| named: 3236 alone, order | 27 |
| refused: 3204 alone, local | 26 |
| refused: the name is taken | 23 |
| differs from the map: 3204 alone, global | 11 |
| differs from the map: 3236 alone, global | 11 |
| differs from the map: 3236 alone, local | 9 |
| differs from the map: 3236 alone, order | 9 |
| refused: a class of the Linux build | 8 |
| refused: the parameters of an event | 3 |
| named: 3204 alone, order | 2 |
| differs from the map: 3204 alone, local | 1 |

| control: known pairs that were hidden | right | wrong |
|---|---:|---:|
| 3204 alone, global | 185 | 8 |
| 3204 alone, local | 78 | 4 |
| 3204 alone, order | 36 | 0 |
| 3236 alone, global | 118 | 17 |
| 3236 alone, local | 72 | 11 |
| 3236 alone, order | 60 | 1 |
| both builds | 802 | 5 |
| the builds disagree | 0 | 20 |
<!-- /generated:linux-names -->

## Source file labels

A function that asserts was first named after the file of the assert, such as `Engine_UnChan`. That is no name, so these functions take a name
from here like any other. The label is kept in `inventory/source_labels.csv`, where the module attribution reads it. Pages written before the
renaming call such a function by its label; the address beside it finds the name.

The share of named functions in `docs/STATUS.md` has always counted a source file label as a name. 727 functions still have only a label, so
12,758 of 17,553 (72.7%) have a name of their own.

## More builds do not help

The Internet Archive also has builds 3229 (GCC 2.95.3, as 3204) and 3270 (GCC 3.2.3, as 3236). Their matches are those of the build with the
same compiler: 2,152 of 2,152 functions matched with both 3204 and 3229 get the same name, and 2,323 of 2,323 matched with both 3236 and 3270.
They say nothing a vote could use, so the tool reads two builds.

## Run it

`make linux-names SG1_DUMP=... UT2004_LINUX=...`, with each patch unpacked as `lnx<build>/UT2004-Patch`. `APPLY=1` writes the names.
