# kernel_common_5.10 — OnePlus PHK110 (Ace 2) base

Android Common Kernel `android12-5.10-lts` (Linux 5.10.256) with the
OPLUS vendor merge for PHK110 / SM8475. This directory is the `common`
component of a `kernel_platform` checkout; it is not a standalone GKI
tree.

## Tree layout

| Path | Role |
| --- | --- |
| `arch/`, `kernel/`, `mm/`, ... | ACK 5.10.256 |
| `mm/cont_pte_hugepage.c`, `mm/chp_ext.h` | OPLUS contiguous-PTE hugepage |
| `fs/f2fs/lz4armv8/`, `fs/f2fs/f2fs_lz4.h` | arm64 LZ4 acceleration for f2fs compression |
| `kernel/oplus_cpu` | symlink to `vendor/oplus/kernel/cpu` (platform tree) |
| `build.config.msm.*` | symlinks to `msm-kernel` build configs |
| `android/abi_gki_aarch64_oplus_internal` | symlink to the OPLUS internal KMI list |

The symlinks above only resolve inside a full `kernel_platform`
checkout (`kernel_platform/common`, `kernel_platform/msm-kernel`,
`kernel_platform/vendor/oplus`).

## Building

GKI image only:

```sh
BUILD_CONFIG=common/build.config.gki.aarch64 build/build.sh
```

Full device kernel: use the OnePlusOSS `kernel_manifest`, not this
tree on its own.

## Configuration policy

`arch/arm64/configs/gki_defconfig` is kept production-oriented. The
following debug features are deliberately disabled:

- `KASAN`, `KFENCE`, `UBSAN` — runtime instrumentation
- `PAGE_OWNER`, `DEBUG_MEMORY_INIT` — debug tracking
- `DEBUG_INFO` — build time and image size only

`CONFIG_SCHEDSTATS` stays enabled on purpose: it changes
`struct sched_entity` and therefore the GKI ABI. `CONFIG_CFI_CLANG`
and `CONFIG_INIT_ON_ALLOC_DEFAULT_ON` stay on as security features.

Verify what a built kernel really contains:

```sh
zcat /proc/config.gz | grep -E 'KASAN|KFENCE|UBSAN|PAGE_OWNER|DEBUG_INFO'
```

If they still show `=y`, the build flags (not this file) are
re-enabling them.

## Network

`CONFIG_TCP_CONG_ADVANCED` and `CONFIG_TCP_CONG_BBR` are enabled, so
userspace can select BBR (`net.ipv4.tcp_congestion_control=bbr`).
`CONFIG_NET_SCH_FQ` is already enabled.

## GKI ABI

`KMI_ENFORCED=1` and `TRIM_NONLISTED_KMI=1`. Do not change exported
symbols, struct layouts or vendor hook signatures without updating
`android/abi_gki_aarch64*`. In particular, do not disable
`CONFIG_SCHEDSTATS` or other options that change struct layouts.
