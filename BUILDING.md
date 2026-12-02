# kernel_common_5.10 — OnePlus PHK110（Ace 2）内核基线

基于 AOSP Android Common Kernel `android12-5.10-lts`（Linux 5.10.275），
叠加 OPLUS 针对 PHK110 / SM8475 的 vendor 合并。

本目录是 `kernel_platform` 的 `common` 子树，不是可独立编译的 GKI 树。

## 树结构

| 路径 | 作用 |
| :--- | :--- |
| `arch/`、`kernel/`、`mm/`、…… | ACK 5.10.275 主体 |
| `mm/cont_pte_hugepage.c`、`mm/chp_ext.h` | OPLUS 连续 PTE 大页 |
| `fs/f2fs/lz4armv8/`、`fs/f2fs/f2fs_lz4.h` | f2fs 定长压缩的 arm64 LZ4 加速 |
| `kernel/oplus_cpu` | 指向 `vendor/oplus/kernel/cpu` 的符号链接（平台树） |
| `build.config.msm.*` | 指向 `msm-kernel` 构建配置的符号链接 |
| `android/abi_gki_aarch64_oplus_internal` | 指向 OPLUS 内部 KMI 列表的符号链接 |

上面的符号链接只有在完整 `kernel_platform` 中才能解析：

```
kernel_platform/common
kernel_platform/msm-kernel
kernel_platform/vendor/oplus
```

## 构建

仅构建 GKI 镜像：

```sh
BUILD_CONFIG=common/build.config.gki.aarch64 build/build.sh
```

完整设备内核：使用 OnePlusOSS 的 `kernel_manifest`，不要单独编译本树。

## 配置策略

`arch/arm64/configs/gki_defconfig` 保持生产取向，以下调试功能被有意关闭：

| 配置项 | 原因 |
| :--- | :--- |
| `KASAN`、`KFENCE`、`UBSAN` | 运行时插桩 |
| `PAGE_OWNER`、`DEBUG_MEMORY_INIT` | 调试追踪 |
| `DEBUG_INFO` | 只影响构建时间和镜像体积 |

`CONFIG_SCHEDSTATS` 有意保留：它会改变 `struct sched_entity` 的布局，进而影响
GKI ABI。`CONFIG_CFI_CLANG` 与 `CONFIG_INIT_ON_ALLOC_DEFAULT_ON` 作为安全项保留。

确认构建出的内核实际带了哪些配置：

```sh
zcat /proc/config.gz | grep -E 'KASAN|KFENCE|UBSAN|PAGE_OWNER|DEBUG_INFO'
```

如果仍然输出 `=y`，说明是构建参数（而不是这个文件）重新打开了它们。

## 网络

已启用 `CONFIG_TCP_CONG_ADVANCED` 与 `CONFIG_TCP_CONG_BBR`，用户空间可以选择
BBR（`net.ipv4.tcp_congestion_control=bbr`）。`CONFIG_NET_SCH_FQ` 原本已启用。

## GKI ABI

`KMI_ENFORCED=1`、`TRIM_NONLISTED_KMI=1`。不要修改导出符号、结构体布局或
vendor hook 签名，除非同步更新 `android/abi_gki_aarch64*`。

尤其注意不要关闭 `CONFIG_SCHEDSTATS` 或其他会改变结构体布局的配置项。
