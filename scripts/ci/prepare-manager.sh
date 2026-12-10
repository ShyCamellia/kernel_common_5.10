#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Run AFTER defconfig, BEFORE olddefconfig, in a disposable CI checkout.
# Never source or execute a remote setup script.
set -euo pipefail

fail() { printf 'prepare-manager: %s\n' "$*" >&2; exit 1; }
check_only=false
if [[ ${1:-} == --check ]]; then check_only=true; shift; fi
[[ $# == 3 ]] || fail 'usage: prepare-manager.sh [--check] {kernelsu|kernelsu-next|bakasu|finasu} {true|false SUSFS} {true|false NOMOUNT}'
manager=$1 susfs=$2 nomount=$3
case "$manager" in kernelsu|kernelsu-next|bakasu|finasu) ;; *) fail "unknown manager: $manager" ;; esac
[[ $susfs == true || $susfs == false ]] || fail 'SUSFS must be true or false'
[[ $nomount == true || $nomount == false ]] || fail 'NOMOUNT must be true or false'
# Enable a new manager/SUSFS contract only after its pinned patch set and
# source/config checker have been installed and reviewed.
if [[ $susfs == true && $manager != finasu ]]; then
    helper_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
    [[ -f "$helper_dir/susfs/$manager/apply.sh" ]] || fail "E_SUSFS_CONTRACT: reviewed SUSFS adapter missing for $manager"
fi
if [[ $check_only == true ]]; then
    printf 'prepare-manager: supported selection %s SUSFS=%s NOMOUNT=%s\n' "$manager" "$susfs" "$nomount"
    exit 0
fi
[[ ${CI:-} == true ]] || fail 'CI=true is required; do not replace drivers in a local worktree'

root=$(pwd -P)
[[ $root != / && -f Makefile && -f drivers/Kconfig && -f drivers/Makefile && -x scripts/config ]] || fail 'cwd must be the kernel source root (Makefile, drivers/Kconfig, scripts/config)'
[[ ! -L drivers && $(realpath drivers) == "$root/drivers" ]] || fail 'drivers must be a real directory inside the source root'
if [[ -n ${GITHUB_WORKSPACE:-} ]]; then
    workspace=$(realpath "$GITHUB_WORKSPACE")
    [[ $root == "$workspace" || $root == "$workspace/"* ]] || fail 'cwd must be inside GITHUB_WORKSPACE'
fi
config=${KCONFIG_CONFIG:-.config}
[[ -f $config && ! -L $config && $(realpath "$config") == "$root/"* ]] || fail 'run defconfig first; config must be a regular file inside the source root'
[[ ! -L manager-build.env ]] || fail 'manager-build.env must not be a symlink'
target="$root/drivers/kernelsu"
[[ -d $target && ! -L $target && $(realpath "$target") == "$root/drivers/kernelsu" ]] || fail 'expected original vendor directory at exactly drivers/kernelsu (fresh checkout required)'
[[ -f $target/Kconfig && -f $target/Kbuild ]] || fail 'vendor KernelSU is missing Kconfig or Kbuild'

case "$manager" in
    kernelsu)
        repository=tiann/KernelSU tag=v3.3.1 revision=0c0fdb960178fa12d80d6cbcfdcb6ad8be6a865d ;;
    kernelsu-next)
        repository=KernelSU-Next/KernelSU-Next tag=v3.4.2 revision=4c706b5938665866ebe16944a481a7b91e3396af ;;
    bakasu)
        repository=Baka-SU/BakaSU tag=v4.2.0-rc3 revision=239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb
        printf 'prepare-manager: BakaSU v4.2.0-rc3 is an experimental prerelease (upstream identifies as ReSukiSU)\n' ;;
    finasu)
        repository=vendor/FinaSU tag=v1.8.4 revision=28e15fd48fda067b72a35bdfea3db0b0b2c0dd5d ;;
esac

if [[ $manager != finasu ]]; then
    [[ -n ${RUNNER_TEMP:-} && -d $RUNNER_TEMP ]] || fail 'RUNNER_TEMP must be an existing directory outside the source tree'
    temp_root=$(realpath "$RUNNER_TEMP")
    [[ $temp_root != "$root" && $temp_root != "$root/"* && $root != "$temp_root/"* ]] || fail 'RUNNER_TEMP must be separate from the source tree'
    # Full history is intentional: upstream uses rev-list --count HEAD and may
    # fetch --unshallow at make time. Keep its own .git and relative dependencies.
    staging=$(mktemp -d "$temp_root/manager-$manager.XXXXXXXX")
    upstream="$staging/repo"
    git clone --branch "$tag" --single-branch --no-checkout "https://github.com/$repository.git" "$upstream"
    [[ $(git -C "$upstream" rev-parse "refs/tags/$tag^{commit}") == "$revision" ]] || fail 'pinned tag does not resolve to the reviewed commit'
    git -C "$upstream" checkout --detach "$revision"
    [[ $(git -C "$upstream" rev-parse HEAD) == "$revision" ]] || fail 'unexpected upstream HEAD'
    [[ $(git -C "$upstream" rev-parse --is-shallow-repository) == false ]] || fail 'complete history is required for upstream version calculation'
    [[ -f $upstream/kernel/Kconfig && -f $upstream/kernel/Kbuild && -d $upstream/.git ]] || fail 'upstream kernel or Git metadata is missing'
    # Kbuild takes precedence over the upstream standalone/LKM Makefile. Do not
    # run that Makefile as a setup script or overwrite Kbuild with it.
    count=$(git -C "$upstream" rev-list --count HEAD)
    [[ $count =~ ^[0-9]+$ && $count -gt 0 ]] || fail 'cannot calculate pinned upstream version'
    version_offset=30000
    [[ $manager != bakasu ]] || version_offset=30700
    printf 'prepare-manager: %s %s (%s), KSU_VERSION=%s\n' "$manager" "$tag" "$revision" "$((version_offset + count))"
    if [[ $susfs == true ]]; then
        # Apply only the reviewed patch for this exact upstream commit. The
        # adapter validates its patch digest before changing the isolated clone.
        bash "$root/scripts/ci/susfs/$manager/apply.sh" "$upstream" "$root"
    fi
    # Validate the exact deletion target again immediately before deleting it.
    [[ $target == "$root/drivers/kernelsu" && ! -L $target && $(realpath "$target") == "$root/drivers/kernelsu" ]] || fail 'refusing ambiguous replacement path'
    rm -rf -- "$target"
    ln -s -- "$upstream/kernel" "$target"
fi

cfg() { scripts/config --file "$config" "$@"; }
cfg --enable KSU
# Clear every existing SUSFS suboption, including future/vendor-only entries.
# Include Kconfig declarations as well as config remnants so false is complete.
while IFS= read -r symbol; do
    [[ -z $symbol ]] || cfg --disable "$symbol"
done < <(awk '/^(# )?CONFIG_KSU_SUSFS/ { s=$0; sub(/^# /,"",s); sub(/^CONFIG_/,"",s); sub(/[ =].*$/,"",s); print s } /^config KSU_SUSFS/ { print $2 }' "$config" "$target/Kconfig" | sort -u)
cfg --disable KSU_SUSFS
if [[ $manager == finasu ]]; then
    if [[ $susfs == true ]]; then
        cfg --enable KSU_SUSFS --enable KSU_HOOK_SUSFS_INLINE --disable KSU_HOOK_TRACEPOINT
        while IFS= read -r symbol; do cfg --enable "$symbol"; done < <(awk '/^config KSU_SUSFS_/ {print $2}' "$target/Kconfig")
    else
        cfg --disable KSU_HOOK_SUSFS_INLINE --enable KSU_HOOK_TRACEPOINT
    fi
else
    # These are FinaSU/vendor controls, not upstream native hook selections.
    while IFS= read -r symbol; do cfg --disable "$symbol"; done < <(awk '/^(# )?CONFIG_KSU_HOOK_/ {s=$0; sub(/^# /,"",s); sub(/^CONFIG_/,"",s); sub(/[ =].*$/,"",s); print s}' "$config")
    cfg --disable KSU_DYNAMIC_MANAGER --disable KSU_DISABLE_MANAGER --disable KSU_DISABLE_POLICY \
        --disable KSU_MANUAL_HOOK --disable KSU_MANUAL_SU --disable KPM
    cfg --disable KSU_TRACEPOINT_HOOK
    if [[ $susfs == true ]]; then
        cfg --enable KSU_SUSFS --enable KALLSYMS_ALL
        while IFS= read -r symbol; do cfg --enable "$symbol"; done < <(awk '/^config KSU_SUSFS_/ {print $2}' "$target/Kconfig")
        if [[ $manager == bakasu ]]; then
            cfg --enable KSU_SUSFS_BAKASU --disable KSU_SUSFS_NATIVE
        else
            cfg --enable KSU_SUSFS_NATIVE
        fi
    elif [[ $manager == bakasu ]]; then
        cfg --enable KSU_TRACEPOINT_HOOK --enable KALLSYMS_ALL
    fi
fi
# Native backends need these capabilities on this 5.10 tree. FTRACE_SYSCALLS is
# the real 5.10 symbol (there is no CONFIG_SYSCALL_TRACER here).
cfg --enable KPROBES --enable KRETPROBES --enable EXT4_FS --enable FTRACE --enable FTRACE_SYSCALLS
if [[ $nomount == true ]]; then
    cfg --enable NOMOUNT
    printf 'prepare-manager: NoMount enabled; control requires a matching protocol-23 userspace provider (not supplied by every Manager APK)\n'
else
    cfg --disable NOMOUNT
fi

# Source this in the build shell. A subprocess cannot clear its parent's env.
# Do not re-add FinaSU signature slots as make command-line assignments later.
{
    printf '# Generated by prepare-manager.sh; source before make.\n'
    if [[ $manager != finasu ]]; then
        printf 'unset KSU_EXPECTED_SIZE KSU_EXPECTED_HASH KSU_EXPECTED_SIZE2 KSU_EXPECTED_HASH2 KSU_SECOND_SIGNATURE_RELEASE\n'
        printf 'unset KSU_NEXT_MANAGER_SIZE KSU_NEXT_MANAGER_HASH KSU_MANAGER_PACKAGE KSU_PACKAGE_NAME KSU_IS_PR_BUILD\n'
        printf 'unset FINASU_TRUSTED_SIZE FINASU_TRUSTED_HASH KSU_PRESET_MANAGER_MASK KSU_REQUIRE_PREINIT\n'
    fi
    printf 'export CI_MANAGER=%q CI_MANAGER_TAG=%q CI_MANAGER_REVISION=%q\n' "$manager" "$tag" "$revision"
} > manager-build.env
printf 'prepare-manager: configured %s SUSFS=%s NOMOUNT=%s; run olddefconfig and source manager-build.env before make\n' "$manager" "$susfs" "$nomount"
