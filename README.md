# kernel_common_5.10

OnePlus PHK110（Ace 2，SM8475）的内核基线仓库。

- **基线**：AOSP Android Common Kernel `android12-5.10-lts`，Linux **5.10.275**
- **叠加**：OPLUS 针对 PHK110 的 vendor 合并（ColorOS 16.0.1.300）
- **定位**：`kernel_platform` 的 `common` 子树，不是可独立编译的 GKI 树
- **用途**：先在这里整理、验证内核改动，之后作为 Action-Build 分支的内核源码来源

## 基线内容

| 部分 | 说明 |
| --- | --- |
| `arch/` `kernel/` `mm/` `net/` … | ACK 5.10.275 主体 |
| `mm/cont_pte_hugepage.c`、`mm/chp_ext.h` | OPLUS 连续 PTE 大页（`CONT_PTE_HUGEPAGE`，Kconfig 默认 y） |
| `fs/f2fs/lz4armv8/`、`fs/f2fs/f2fs_lz4.h` | f2fs 定长压缩的 arm64 LZ4 加速 |
| `fs/f2fs/*` | f2fs 定长压缩、dedup、appboost（默认 y） |
| `kernel/sched/*` | `OPLUS_SCHED_TUNE` 调度改动 |
| `drivers/scsi/ufs`、`drivers/android/binder`、`drivers/md` | OPLUS 合并附带的小改动 |

OPLUS 合并相对合并前基线共改动 **137 个文件**。

## 仓库自身的提交

在 ACK 之上，本仓库只有两个自有提交：

1. `arm64: gki_defconfig: switch LTO from FULL to THIN`
2. `f2fs: fix vendor merge build errors`

其余全部来自 ACK 上游和 OPLUS 合并。

## 目录结构注意

本仓库是 `kernel_platform/common`，下面这些链接只有在完整
`kernel_platform` 中才能解析：

| 路径 | 指向 |
| --- | --- |
| `kernel/oplus_cpu` | `vendor/oplus/kernel/cpu` |
| `drivers/soc/oplus/storage` | `vendor/oplus/...` |
| `build.config.msm.*` | `../msm-kernel/build.config.msm.*` |
| `android/abi_gki_aarch64_oplus_internal` | OPLUS 内部 KMI 列表 |

单独 clone 会看到断链，属正常现象。

## 已做的整理

### 2026-12-02：体检 + 生产化配置（PR #1）

- 分支：`perf/5.10-opt`
- PR：<https://github.com/ShyCamellia/kernel_common_5.10/pull/1>
- 对比对象：AOSP 上游 `android12-5.10-lts`、OPLUS 合并前基线
- 改动：
  1. `gki_defconfig` 关闭调试插桩：`KASAN`、`KFENCE`、`UBSAN`、
     `PAGE_OWNER`、`DEBUG_MEMORY_INIT`、`DEBUG_INFO`
  2. `gki_defconfig` 启用 `TCP_CONG_ADVANCED=y`、`TCP_CONG_BBR=y`
  3. 新增 `BUILDING.md`
- 保留：`SCHEDSTATS`（影响 `struct sched_entity`，动了会破坏 GKI ABI）、
  `CFI_CLANG`、`INIT_ON_ALLOC_DEFAULT_ON`（安全项）
- **未做编译验证**：改动在手机端完成，没有 clang/make 环境

验证方法：

```sh
zcat /proc/config.gz | grep -E 'KASAN|KFENCE|UBSAN|PAGE_OWNER|DEBUG_INFO'
```

如果仍然输出 `=y`，说明构建参数重新打开了这些项，需要改构建脚本而不是
defconfig。

### 体检发现、尚未处理

- `gki_defconfig` 里 `CONFIG_KASAN_HW_TAGS=y`，但本树 arm64 未开 MTE，
  该选项无效；`KASAN=y` 会回落到 `KASAN_GENERIC`
- `CONFIG_OPLUS_SCHED_TUNE` 定义在 vendor 树，单独 `make gki_defconfig`
  会被当作未知符号丢弃
- `arch/arm64/configs/consolidate.fragment` 仍带 `PAGE_OWNER`、
  `DEBUG_KMEMLEAK` 等调试项
- `Makefile` 中用 `#ifdef OPLUS_FEATURE_BUILD` 注释掉 UTS_RELEASE 后缀
- `fs/f2fs/Makefile` 末尾缺换行，`f2fs-$(CONFIG_ARM64)` 写法不常见
- 代码级性能项（如 MGLRU 回移）需要能编译验证后再动

## 构建

GKI 镜像：

```sh
BUILD_CONFIG=common/build.config.gki.aarch64 build/build.sh
```

完整设备内核：使用 OnePlusOSS `kernel_manifest` 的 `kernel_platform`
构建。更多细节见 [BUILDING.md](BUILDING.md)。

## GKI ABI

`KMI_ENFORCED=1`、`TRIM_NONLISTED_KMI=1`。不要修改导出符号、结构体布局
或 vendor hook 签名，否则预编译 vendor 模块会加载失败。`SCHEDSTATS`
这类会改变 `struct sched_entity` 的配置项尤其要注意。

## 上游补丁规则

向 ACK 上游提交的补丁仍需遵守 AOSP 规则（`UPSTREAM:` / `BACKPORT:` /
`FROMGIT:` 标签、`Change-Id`、`Signed-off-by` 等），参见
<https://source.android.com/docs/core/architecture/kernel>。
