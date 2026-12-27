# Releases

PLAN 8.4 defines six milestones. Their notes are **generated**, not written: the numbers come out of the
committed artifacts, so two releases can be diffed and a stale figure is a failing check rather than a
stale sentence.

    python3 tools/release-notes.py --milestone a > /tmp/notes.md
    git tag -a v0.1.0 -m "milestone A: inventory and tooling"
    gh release create v0.1.0 -F /tmp/notes.md --title "v0.1.0 — inventory and tooling"

Version scheme: `v0.<milestone index>.0` for the milestone release, patch numbers for fixes after it.
A release is cut from `main` only after its milestone's exit criteria are met — never from a branch.

## The milestones and where they stand

| | milestone | exit criteria | status |
|---|---|---|---|
| A | inventory and tooling | every artifact in the repository can be regenerated from the dump | **met** |
| B | scripts decompiled | all classes decompile to readable source and the tree is complete | partial |
| C | scripts compile | the tree compiles with a UE2 build of the same generation | **met by the project front end** |
| D | bytecode match | recompiled bytecode matches the original function for function | **met by the project front end** |
| E | playable rebuild | a rebuilt package set boots and plays a mission in the emulator | partial |
| F | asset-complete rebuild | rebuilt packages plus original assets reproduce the build | partial |

**Why A is met:** every committed artifact has a target or tool that regenerates it — 13 `make` targets and
20 tools, mapped step by step in `docs/BUILDING.md` — and `make ci` (which never touches the game) verifies
the committed shapes: the symbol map regenerates, the docs' counts match, every symbol address lands inside the
image's sections, and the status table is current. `make inventory`, `make ghidra`, `make
symbols` and the content indexes rebuild the rest from the dump.

**Why B is only partial:** all 2,319 classes are reconstructed at L0 (readable source), but "the tree is
complete" also means the reconstruction is *right*, and the only evidence for that is the 2006 oracle, where
204 of 291 classes agree, 63 drift, 11 diverge and 13 are oracle-only (`inventory/oracle_diff.csv`). Calling that
complete would be claiming something the measurement does not support.

**Why C is met by the project front end:** no stock UE2 `ucc` reads these 130/4 packages (`docs/COMPILER.md`), so
the compiler for this milestone is `tools/uscript-emit.py`: it reproduces **11,689 of 11,689** walked function bodies
and **553 of 553** State scripts, **1,200 of 1,200** body-carrying classes compile to the shipped bytes
(`inventory/uscript_emit.csv`, `inventory/state_code_emit.csv`, `inventory/l1_ready.csv`), and **18 of 18** packages
rebuild byte-identically from the emitter's payloads (`inventory/package_emit.csv`). Edited classes compile too (a
changed length, a declaration added or cut, a struct/enum/state/defaults edit); a boot of a package this tree wrote
is milestone E's experiment, not this one's.

**Why E is partial:** a disc on which all 18 script packages differ from the shipped ones boots, shows three edits on the
screen and loads all 61 campaign maps (`docs/REBUILD.md`, `inventory/rebuild_boot.csv`). The game can be built and played
(`docs/PLAYING.md`), and `M00` has been, but no mission is confirmed to its end on a rebuilt disc.

**Why D is met by the project front end:** the comparator over a build of the unedited source tree reads **11,687 of 11,687**
scripts with the shipped opcode sequence and the shipped bytes (`inventory/rebuild_match.csv`, `docs/MATCHING.md`). The other
785 functions are natives and operators without a script to compare. The packages keep the shipped name, import and export
tables.

**F is partial.** All 399 asset packages build from exported files, and every texture, sound, animation, mesh, model, material,
font, palette, physics shape and brush in them does: 20,078 objects. All 61 campaign maps load on a disc with those packages and 18 rebuilt script packages
(`docs/ASSETS.md`, `inventory/asset_rebuild.csv`, `inventory/asset_boot.csv`). What is missing: rebuilt meshes and models draw the
same triangles but do not have the shipped bytes, and 9,648 objects of scripts inside asset packages are kept as shipped.

## What goes in a release body

The generator emits three things, in this order: the milestone's exit criteria, a table of measured state
with the artifact each number came from, and the checks a reader can run. It also states what the release
is *not*: no game data, and no mission confirmed to its end until E lands. That last paragraph is not boilerplate: a reader
has to know how far the game was played before trusting the word "playable".

## Notes for whoever cuts the next one

* Regenerate first: `make status` (the README table), then `make ci`. A tag whose status table is stale is
  the one failure mode this scheme does not catch on its own.
* Attach nothing. The release points at a commit; artifacts are regenerated by the reader from their own
  dump, which is the only form the licensing allows (`docs/LEGAL.md`).
* If a milestone's exit criteria changed while it was in progress, change them in the PLAN in the same PR
  that cuts the release, so the tag and the criteria never disagree.
