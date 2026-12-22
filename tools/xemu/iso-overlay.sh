#!/bin/sh
# Build a bootable disc from the dump with named files replaced (PLAN 6.4's missing harness step).
#
# The game reads its packages and its checkpoints from the **disc**, not from the HDD: boots run from an XISO of
# the dump (`--iso`), the loader composes `\Profiles\<profile>\<name>` inside the game's `System\` directory, and
# the nine checkpoint files are `System/Profiles/DefaultProfile/*.sgs` on the disc. So a run that has to load a
# file the writer produced needs a *disc* that carries it -- `tools/build.sh`'s `boot` stage has been a SKIP
# saying "needs an HDD image built from these packages" since it was written, and the HDD was never the tree.
#
# This is the join: one tree of the dump with named files replaced, handed to `build-xiso.sh`, and the replacements
# recorded with the size and SHA-256 on both sides so a run can say which bytes the disc carries. A replacement
# whose size differs from the file it replaces is allowed (a package can grow); what is refused is a path the dump
# does not have, because a file placed at a path the engine never reads looks like a load that silently missed.
#
#   tools/xemu/iso-overlay.sh OUT.iso RELPATH=SRCFILE [RELPATH=SRCFILE ...]
#
#     RELPATH is relative to the game directory, e.g. System/Profiles/DefaultProfile/C_M02B_Secondsymbol.sgs
#
#   SG1_DUMP   the game directory (default $HOME/nfs/sg1-dump/Stargate_SG-1_-_The_Alliance-2005-12-15)
#   WORK       scratch parent for the tree (default $HOME/sg1/work)
#   KEEP_TREE=1  keep the overlaid tree beside the ISO (it is ~2.2 GB; removed by default)
#
# The tree is a copy, not a symlink farm: `extract-xiso` follows links inconsistently across versions, and a
# silent half-tree produces an image that boots to the disc dialog -- which reads as a bad rebuild.
set -eu
OUT=${1:?usage: iso-overlay.sh OUT.iso RELPATH=SRCFILE ...}
shift
[ "$#" -ge 1 ] || { echo "no files to replace" >&2; exit 2; }
SG1_DUMP=${SG1_DUMP:-$HOME/nfs/sg1-dump/Stargate_SG-1_-_The_Alliance-2005-12-15}
WORK=${WORK:-$HOME/sg1/work}
HERE=$(cd "$(dirname "$0")/../.." && pwd)
[ -f "$SG1_DUMP/default.xbe" ] || { echo "no default.xbe under $SG1_DUMP" >&2; exit 2; }

free_kb=$(df -Pk "$(dirname "$OUT")" | awk 'NR==2 {print $4}')
# the tree (~2.2 GB) plus the image (~2.2 GB): refuse rather than fill the disk, which has happened here
[ "$free_kb" -gt 5000000 ] || { echo "under 5 GB free next to $OUT ($free_kb KB): a tree plus an image needs ~4.5 GB" >&2; exit 2; }

stamp=$(date -u +%Y%m%dT%H%M%SZ)
tree="$WORK/iso-tree/$stamp"
mkdir -p "$tree" "$(dirname "$OUT")"
echo "tree: $tree"
echo "dump: $SG1_DUMP"

# 1. the tree. `cp -a` keeps the dump's modes; the copy is made readable for extract-xiso in step 2.
cp -a "$SG1_DUMP/." "$tree/" || { echo "copying the dump failed" >&2; exit 3; }
# A pristine dump is read-only and `cp -a` copies that too, so the replacement below could not write into this copy.
chmod -R u+w "$tree"

# 2. the replacements, each proven on both sides
record="$WORK/iso-tree/$stamp.overlay.tsv"
printf 'path\told_bytes\tnew_bytes\told_sha256\tnew_sha256\n' > "$record"
n=0
for pair in "$@"; do
  rel=${pair%%=*}
  src=${pair#*=}
  [ "$rel" != "$pair" ] || { echo "not a RELPATH=SRCFILE pair: $pair" >&2; exit 2; }
  dest="$tree/$rel"
  [ -f "$dest" ] || { echo "the dump has no $rel: a file the engine never reads is not a replacement" >&2; exit 2; }
  [ -f "$src" ] || { echo "no source file $src" >&2; exit 2; }
  old_bytes=$(stat -c %s "$dest")
  old_sha=$(sha256sum "$dest" | cut -d' ' -f1)
  new_sha=$(sha256sum "$src" | cut -d' ' -f1)
  new_bytes=$(stat -c %s "$src")
  if [ "$old_sha" = "$new_sha" ]; then
    echo "refused: $rel is already that file (the disc would not carry anything the analysis produced)" >&2
    exit 4
  fi
  cp "$src" "$dest"
  chmod a+r "$dest"
  printf '%s\t%s\t%s\t%s\t%s\n' "$rel" "$old_bytes" "$new_bytes" "$old_sha" "$new_sha" >> "$record"
  n=$((n + 1))
  echo "replace: $rel  $old_bytes -> $new_bytes byte(s)  ${old_sha%????????????????????????????????????????}.. -> ${new_sha%????????????????????????????????????????}.."
done

# 3. the image, through the tool that prints the XBE's media fields (a debug build needs a debug flash)
sh "$HERE/tools/xemu/build-xiso.sh" "$tree" "$OUT"
[ -s "$OUT" ] || { echo "no image at $OUT" >&2; exit 3; }
echo "iso: $OUT $(stat -c %s "$OUT") byte(s) sha256 $(sha256sum "$OUT" | cut -d' ' -f1)"
echo "overlay: $record ($n replacement(s))"
if [ "${KEEP_TREE:-0}" = 1 ]; then
  echo "tree kept: $tree"
else
  rm -rf "$tree"
fi
