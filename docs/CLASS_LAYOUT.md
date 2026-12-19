# Where a class property lives in memory

Status: **measured** (2026-12-18). Native code reads `[esi+0x36c]`; this page says which property that is.
Artifacts: `inventory/class_field_offsets.csv` (one row per property: offset, bytes, the bit of a `bool`),
`inventory/class_layout_control.csv`. Tool: `tools/class-layout.py` (`make class-layout`; `--check` in `make ci`).

A compiled class lists its properties in declaration order, and the C++ object has the same order. The offset follows from five rules:
the parent comes first; a `byte` sits at any address and everything else at a multiple of four; a run of `bool` shares one 32-bit
word, lowest bit first; a struct takes its own size; a class ends at a multiple of four.

## Control

The image registers each native class with its size in bytes, which the packages do not contain. Every class whose header the compiler
wrote comes out exact. Three offsets that `docs/systems/NATIVE_BODY.md` read from code by hand are the same here: `Actor.Mesh` 0xc0,
`Actor.MeshInstance` 0xe4 and `Actor.bHidden` 0x78 with mask 2.

<!-- generated:class-layout -->
**11493 fields in 1103 classes.** The image registers the size of 374 of the classes:

| header | classes | size exact | size off |
|---|---:|---:|---|
| written by the compiler | 340 | 340 | none |
| written by hand (`noexport`) | 34 | 31 | `SGScreenDOF` (112, computed 116), `SGScreenBloom` (144, computed 148), `UIXInteraction` (128, computed 116) |

| property kind | fields |
|---|---:|
| Float | 2402 |
| Bool | 2151 |
| Object | 2017 |
| Str | 1158 |
| Int | 1038 |
| Struct | 1006 |
| Name | 541 |
| Byte | 418 |
| Array | 410 |
| Class | 238 |
| Delegate | 80 |
| Pointer | 34 |
<!-- /generated:class-layout -->

## Limits

* **A `noexport` class can lie.** Somebody wrote its C++ header by hand, and a different order has the same size. The game's `Sound` is
  one: its `GetRadius` reads 0x88 as a float, which the script gives to the integer `DataSize`. 44 classes are `noexport`; treat their
  offsets as the script's claim.
* C++ members a class has beyond its script properties are not listed. The exact sizes say that generated headers have none.
* A property of a non-native class has an offset too, but no C++ code was compiled against it.
