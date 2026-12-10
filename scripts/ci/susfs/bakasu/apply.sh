#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Apply only inside a disposable build tree. Never execute an upstream setup script.
set -euo pipefail
fail() { printf 'bakasu-susfs: %s\n' "$*" >&2; exit 1; }
[[ $# == 2 ]] || fail 'usage: apply.sh <pinned BakaSU repository> <kernel source>'
upstream=$(cd -- "$1" && pwd -P)
kernel=$(cd -- "$2" && pwd -P)
patches=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
[[ $(git -C "$upstream" rev-parse HEAD) == 239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb ]] || fail 'BakaSU RC3 pin mismatch'
[[ -d $upstream/.git && -f $upstream/kernel/Kbuild && -f $kernel/include/linux/susfs.h && -f $kernel/Makefile ]] || fail 'missing full Baka clone or SUSFS kernel source'
[[ -z $(git -C "$upstream" status --porcelain=v1 --untracked-files=no) ]] || fail 'requires an unmodified pinned Baka checkout'
grep -Eq '^#define SUSFS_VERSION "v2\.4\.0"$' "$kernel/include/linux/susfs.h" || fail 'requires SUSFS 2.4.0'
grep -Eq '^VERSION[[:space:]]*=[[:space:]]*5$' "$kernel/Makefile" &&
    grep -Eq '^PATCHLEVEL[[:space:]]*=[[:space:]]*10$' "$kernel/Makefile" || fail 'requires Linux 5.10'
(
 cd -- "$patches"
 printf '%s  %s\n' \
  573b956e25810e5a2dc8e313040f5e14cfbbb9213c7d7349e163f4537862b3d8 upstream-driver.patch \
  0a1bf47c8216035faf2f04ac4792b9c178ab64402541c2864db6a4d24ab7a770 kernel.patch \
  391614a152b4008022f91c901167763ba54ba3d609f670c5cad6c1834dc65228 driver.patch | sha256sum --check -
) || fail 'patch checksum mismatch'
# All preflights precede either mutation, so a wrong kernel cannot leave a
# partially adapted driver. No --reject, --3way or whitespace/fuzz repair.
git -C "$upstream" apply --check "$patches/upstream-driver.patch" || fail 'driver patch does not match pinned source'
git -C "$kernel" apply --check "$patches/kernel.patch" || fail 'kernel patch does not match reviewed 5.10 hook baseline'
git -C "$upstream" apply "$patches/upstream-driver.patch"
git -C "$kernel" apply "$patches/kernel.patch"
printf 'bakasu-susfs: applied pinned RC3 driver and 5.10 SUSFS 2.4 Inline adaptation\n'
