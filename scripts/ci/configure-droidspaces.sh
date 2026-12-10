#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Usage (from the assembled kernel source/build root, after gki_defconfig):
#   bash scripts/ci/configure-droidspaces.sh "$DROIDSPACES"
# Operates on this root's .config, not arch/arm64/configs/gki_defconfig.
# Run before make Image; callers using O= must invoke in the source root with
# its generated .config (this helper intentionally does not infer an output dir).
#
# Official ravindu644/Droidspaces-OSS, pinned documentation/patch snapshot:
# https://github.com/ravindu644/Droidspaces-OSS/tree/7103b9f8aa9f2b45560b52b696c722d5a6ec1e6e
# Documentation/Kernel-Configuration.md requires both kABI patches on 5.10 GKI.
# 001 origin: 769a5cfdc17b98d8e0bd491d45f5651180e42196 (SYSVIPC slots 6/7/8).
# 002 origin: a0aa446ca326b5d26ac1dec057efd8c07d2bcbff (POSIX_MQUEUE slot 1).
# CFS_BANDWIDTH and CGROUP_PIDS break vendor kABI: never enable them here.
# Documentation/Installation-Android.md says SuSFS is unsupported; users who
# combine them must disable runtime "Hide sus mounts for all processes".
# CONFIG_KSU_SUSFS_SUS_MOUNT=y only compiles a feature; it does not prove the
# runtime setting is enabled. Do not rewrite build-generated KernelSU settings.
set -euo pipefail

log() { printf '[droidspaces] %s\n' "$*"; }
die() { printf '[droidspaces] ERROR: %s\n' "$*" >&2; exit 1; }

[[ $# -eq 1 ]] || die 'Expected exactly one argument: true or false.'
case "$1" in
    false) exit 0 ;;
    true) ;;
    *) die 'DROIDSPACES must be true or false.' ;;
esac

# Resolve the caller's root, not the directory containing a possibly copied helper.
source_root=$(pwd -P)
[[ -f Makefile && -f scripts/config && -f include/linux/sched.h &&
   -f include/linux/sched/user.h ]] || die 'Invoke from the assembled kernel source root.'
grep -Eq '^VERSION[[:space:]]*=[[:space:]]*5[[:space:]]*$' Makefile &&
    grep -Eq '^PATCHLEVEL[[:space:]]*=[[:space:]]*10[[:space:]]*$' Makefile ||
    die 'This helper only supports the pinned 5.10 GKI patches.'
[[ -f .config && ! -L .config ]] || die 'Generate a regular .config with gki_defconfig first.'
[[ ${KCONFIG_CONFIG:-.config} == .config ]] || die 'Only the source root .config is supported.'
for command_name in git curl sha256sum mktemp; do
    command -v "$command_name" >/dev/null || die "Required command missing: $command_name"
done

readonly upstream_sha=7103b9f8aa9f2b45560b52b696c722d5a6ec1e6e
readonly patch_base="https://raw.githubusercontent.com/ravindu644/Droidspaces-OSS/${upstream_sha}/Documentation/resources/kernel-patches/GKI/below-kernel-6.12"
readonly patch_001=001.GKI-below-6.12-fix_sysvipc_kabi_6_7_8.patch
readonly patch_002=002.5.10_or_lower_use_android_abi_padding_for_posix_mqueue.patch
readonly hash_001=47fc945b2d73d9737d56c0f1c3a74cda0a95c30f9dc1b1abe546fa48940c4460
readonly hash_002=31982c85f4a65ca3ec71d27903626fb0234a39c4d3e99667bc849918e42693b7

temp_root=$(cd -- "${RUNNER_TEMP:-${TMPDIR:-/tmp}}" && pwd -P)
patch_dir=$(mktemp -d "$temp_root/droidspaces.XXXXXXXX")
# Verify the absolute deletion target once; cleanup never uses an unchecked path.
[[ $patch_dir == "$temp_root"/droidspaces.* && -d $patch_dir ]] || die 'Unexpected temporary directory.'
cleanup() { rm -rf -- "${patch_dir:?}"; }
trap cleanup EXIT

for patch_name in "$patch_001" "$patch_002"; do
    curl --fail --location --silent --show-error --retry 3 --connect-timeout 15 \
        --max-time 120 "$patch_base/$patch_name" -o "$patch_dir/$patch_name"
done
printf '%s  %s\n%s  %s\n' "$hash_001" "$patch_001" "$hash_002" "$patch_002" > "$patch_dir/SHA256SUMS"
(cd -- "$patch_dir" && sha256sum --check SHA256SUMS) || die 'Pinned patch SHA-256 verification failed.'
log "Patch snapshot: ravindu644/Droidspaces-OSS@$upstream_sha"
log "001 origin 769a5cfdc17b98d8e0bd491d45f5651180e42196; sha256=$hash_001"
log "002 origin a0aa446ca326b5d26ac1dec057efd8c07d2bcbff; sha256=$hash_002"

# Semantic markers detect partially applied/alternative padding changes. A marker
# alone never proves success: reverse --check must validate EVERY pinned hunk,
# and the old live members must be absent. No stamp or commit ancestry is trusted.
has_marker() {
    case "$1" in
        "$patch_001") grep -Eq 'ANDROID_KABI_(USE|REPLACE).*sysv(sem|shm)|_ANDROID_KABI_REPLACE.*sysvshm|//[[:space:]]*struct sysv_(sem|shm)' include/linux/sched.h ;;
        "$patch_002") grep -Eq 'ANDROID_KABI_USE.*mq_bytes|//[[:space:]]*unsigned long mq_bytes' include/linux/sched/user.h ;;
    esac
}
fully_applied() {
    local patch_name=$1
    git -C "$source_root" apply --reverse --check "$patch_dir/$patch_name" >/dev/null 2>&1 || return 1
    case "$patch_name" in
        "$patch_001")
            grep -Fq 'ANDROID_KABI_USE(6, struct sysv_sem sysvsem);' include/linux/sched.h &&
                grep -Fq '_ANDROID_KABI_REPLACE(ANDROID_KABI_RESERVE(7); ANDROID_KABI_RESERVE(8), struct sysv_shm sysvshm);' include/linux/sched.h &&
                ! grep -Eq '^[[:space:]]*struct sysv_(sem|shm)[[:space:]]+sysv(sem|shm)[[:space:]]*;' include/linux/sched.h
            ;;
        "$patch_002")
            grep -Fq 'ANDROID_KABI_USE(1, unsigned long mq_bytes);' include/linux/sched/user.h &&
                ! grep -Eq '^[[:space:]]*unsigned long[[:space:]]+mq_bytes[[:space:]]*;' include/linux/sched/user.h
            ;;
    esac
}

pending=()
for patch_name in "$patch_001" "$patch_002"; do
    if fully_applied "$patch_name"; then
        log "Already applied and verified: $patch_name"
    elif has_marker "$patch_name"; then
        die "Partial or mismatched kABI padding detected for $patch_name; inspect source before retrying."
    elif git -C "$source_root" apply --check "$patch_dir/$patch_name"; then
        pending+=("$patch_dir/$patch_name")
    else
        die "Pinned patch does not match this build source: $patch_name"
    fi
done
# Preflight the entire set before changing any source file. git apply without
# --reject is atomic for this set; no index, commits or generated KSU sources change.
if ((${#pending[@]})); then
    git -C "$source_root" apply --check "${pending[@]}" || die 'Combined patch preflight failed.'
    git -C "$source_root" apply "${pending[@]}" || die 'Patch application failed.'
fi
for patch_name in "$patch_001" "$patch_002"; do
    fully_applied "$patch_name" || die "Post-apply semantic verification failed: $patch_name"
done

CONFIG_=CONFIG_ bash scripts/config --file .config \
    --enable SYSVIPC --enable POSIX_MQUEUE --enable IPC_NS --enable PID_NS \
    --enable DEVTMPFS --enable NETFILTER_XT_MATCH_ADDRTYPE
for symbol in SYSVIPC POSIX_MQUEUE IPC_NS PID_NS DEVTMPFS NETFILTER_XT_MATCH_ADDRTYPE; do
    [[ $(grep -Fxc "CONFIG_${symbol}=y" .config) == 1 ]] || die "CONFIG_${symbol}=y was not set exactly once."
done
log 'Verified six required options in .config; CFS_BANDWIDTH/CGROUP_PIDS were not changed.'
log 'SuSFS is unsupported upstream: disable runtime "Hide sus mounts for all processes" if combining them.'
log 'Run the normal Kconfig dependency resolution before Image and retain the final .config for verification.'
