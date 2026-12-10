#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Apply to the complete pinned upstream repository, not drivers/kernelsu symlink.
set -euo pipefail
[[ $# == 2 ]] || { echo 'usage: apply.sh UPSTREAM_REPOSITORY KERNEL_SOURCE_ROOT' >&2; exit 2; }
upstream=$(realpath "$1")
kernel_root=$(realpath "$2")
[[ -f "$kernel_root/fs/susfs.c" && -f "$kernel_root/include/linux/susfs.h" ]] || { echo 'SUSFS 2.4 kernel tree not found' >&2; exit 1; }
patch_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
[[ -d "$upstream/.git" && -f "$upstream/kernel/Kbuild" ]] || { echo 'Expected complete KernelSU-Next repository' >&2; exit 1; }
[[ $(git -C "$upstream" rev-parse HEAD) == 4c706b5938665866ebe16944a481a7b91e3396af ]] || { echo 'KernelSU-Next source pin mismatch' >&2; exit 1; }
printf '%s  %s\n' 36fc7beb6ff874596d13f0f0e4488243bc1c048f947867b7bbe2816ca51b76a7 "$patch_dir/0001-susfs-2.4-native.patch" | sha256sum --check -
if git -C "$upstream" apply --reverse --check "$patch_dir/0001-susfs-2.4-native.patch" >/dev/null 2>&1; then
    echo 'KernelSU-Next native SUSFS patch already applied and verified'
else
    git -C "$upstream" apply --check "$patch_dir/0001-susfs-2.4-native.patch"
    git -C "$upstream" apply "$patch_dir/0001-susfs-2.4-native.patch"
fi
