# Native bodies: the first stock match (PLAN 4.8x)

The 4.8x declaration surface is done. The next question is what changed **inside** a stock engine function. The
stock binaries are now on disk (hashes in `docs/systems/UCPP_NATIVES.md`), and the first function can be read
without decompiling a whole engine: `AActor::PlayAnim`, native token 259.

## Method

1. `tools/gnatives-body.py --slot 259` reads the interpreter's executor for the native token: the body at
   `0x0020cc10` is 230 bytes and parses the five UnrealScript arguments through four `GNatives` calls.
2. The executor's last call is virtual: `call [edx+0x1b0]`. `inventory/xbe_class_table_slots.csv` slot **108**
   (`0x1b0`) resolves to `0x002111b0`; `symbols/xbox_functions.csv` gives that body **90 bytes**. The slot is
   shared by **165** classes, which fits a `final` `Actor` method.
3. `tools/gnatives-body.py --va 0x002111b0` prints the body. Compare it with the stock implementation in
   `Engine/Src/UnScript.cpp:748` (`AActor::PlayAnim`).

## What the fork body does

| fork instruction | stock source |
|---|---|
| `mov eax,[esi+0xc0]` / `test eax,eax` | `if (!Mesh)` |
| `test [esi+0x78],2` / log `0x1000574d0` | `if (!bHidden) debugf("%s playanim with no mesh!")` |
| `xor eax,eax` / `ret` | `return 0` |
| `[esi+0xc0]->[vtable+0xa0]` | `Mesh->MeshGetInstance(this)` |
| `[esi+0xe4]` -> `[vtable+0xbc]` tail call | `MeshInstance->PlayAnim(Channel, SequenceName, PlayAnimRate, TweenTime, Loop)` |

The field offsets line up with the source: `0xc0` is `Mesh`, `0x78` carries `bHidden`, `0xe4` is the `MeshInstance`
set by `MeshGetInstance`, and the tail call is the `MeshInstance` animation method. The executor's four
`GNatives` reads are the `P_GET_NAME`, `P_GET_FLOAT_OPTX`, `P_GET_FLOAT_OPTX` and `P_GET_INT_OPTX` macros around
the same stock `execPlayAnim` in `UnScript.cpp`.

## Result

**`Actor.PlayAnim` is stock.** This is a negative result for the fork surface, but it is the first native body
matched end to end: the executor is argument marshalling and the virtual body is the stock `Mesh`/`MeshInstance`
path. No fork-specific branch or call appears in the 90 bytes. The method now exists to repeat the read for the
native bodies where the Redial report suggests engine divergence (animation, movement, vehicles), instead of
inferring from declarations.

## What is not measured

- The other ~16,900 image functions. This page matches one native; it is not a native-body diff.
- The stock 3369 `ucc-bin` binary itself. The match above is against the stock UT2004 source tree under `$WORK`;
  the binary is acquired for a later signature pass, not used here.
- A byte-for-byte equality. The source is the modernized UT2004 tree; the instruction mapping is exact for the
  five source lines, but the page does not claim the two binaries are identical.

Reproduce: `SG1_DUMP=$WORK/dump-local python3 tools/gnatives-body.py --slot 259`; then
`--va 0x002111b0`. Both read the dump; nothing is written.
