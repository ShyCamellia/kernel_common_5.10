# kernel_common_5.10

[![Kernel](https://img.shields.io/badge/kernel-5.10.275-2ea44f?style=flat-square)](Makefile)
[![Base](https://img.shields.io/badge/base-AOSP%20android12--5.10--lts-0078d4?style=flat-square)](https://android.googlesource.com/kernel/common)
[![Device](https://img.shields.io/badge/device-OnePlus%20PHK110-EB0029?style=flat-square)](https://github.com/OnePlusOSS/kernel_manifest)
[![License](https://img.shields.io/badge/license-GPL--2.0-blue?style=flat-square)](COPYING)

OnePlus PHK110（Ace 2 / SM8475）的内核基线：AOSP Android Common Kernel
`android12-5.10-lts` 叠加 OPLUS vendor 合并。用于整理、验证内核改动，后续作为
Action-Build 分支的内核源码来源。

> [!NOTE]
> 本仓库是 `kernel_platform` 的 `common` 子树，不是可独立编译的完整 GKI 仓库。
> 单独 clone 时 `kernel/oplus_cpu`、`build.config.msm.*` 等链接是断的，属正常现象。

## 目录

- [概览](#概览)
- [核心特性](#核心特性)
- [仓库结构](#仓库结构)
- [构建与验证](#构建与验证)
- [同步上游](#同步上游)
- [变更记录](#变更记录)
- [已知问题](#已知问题)
- [GKI ABI 约束](#gki-abi-约束)
- [相关链接](#相关链接)

## 概览

| 项 | 值 |
| :--- | :--- |
| 内核版本 | **5.10.275** |
| 基线分支 | `android12-5.10-lts` |
| 目标设备 | OnePlus PHK110（Ace 2，SM8475） |
| Vendor | OPLUS / ColorOS 16.0.1.300 |
| 自有提交 | 2 个：LTO FULL→THIN、f2fs 编译修复 |
| 编译验证 | ✅ common 编译通过（run 46854798296）；vendor / 真机未验证 |

## 核心特性

OPLUS 合并相对合并前基线改动 **137 个文件**，主要带来：

| 特性 | 位置 | 说明 |
| :--- | :--- | :--- |
| 连续 PTE 大页 | `mm/cont_pte_hugepage.c`、`mm/chp_ext.h` | `CONT_PTE_HUGEPAGE`，Kconfig 默认 `y`，覆盖 ext4 / erofs / f2fs / dax |
| f2fs 定长压缩 | `fs/f2fs/compress.c` | `F2FS_FS_COMPRESSION_FIXED_OUTPUT`，默认 `y` |
| LZ4 汇编加速 | `fs/f2fs/lz4armv8/` | arm64 专用，配合定长压缩 |
| f2fs dedup / appboost | `fs/f2fs/*` | `F2FS_FS_DEDUP`、`F2FS_APPBOOST`，默认 `y` |
| 调度调优 | `kernel/sched/*` | `OPLUS_SCHED_TUNE` |
| 杂项 | UFS / binder / dm / workqueue | 随 OPLUS 合并带入 |

## 仓库结构

| 路径 | 指向 |
| :--- | :--- |
| `kernel/oplus_cpu` | `vendor/oplus/kernel/cpu` |
| `drivers/soc/oplus/storage` | `vendor/oplus/...` |
| `build.config.msm.*` | `../msm-kernel/build.config.msm.*` |
| `android/abi_gki_aarch64_oplus_internal` | OPLUS 内部 KMI 列表 |

这些链接只有在完整 `kernel_platform`（`common` + `msm-kernel` +
`vendor/oplus`）中才能解析。

## 构建与验证

GKI 镜像：

```sh
BUILD_CONFIG=common/build.config.gki.aarch64 build/build.sh
```

完整设备内核走 OnePlusOSS `kernel_manifest` 的 `kernel_platform` 构建。更细的
构建与配置说明见 [BUILDING.md](BUILDING.md)。

刷机后核对配置，预期全部 `not set`：

```sh
zcat /proc/config.gz | grep -E 'KASAN|KFENCE|UBSAN|PAGE_OWNER|DEBUG_INFO'
```

如果仍是 `=y`，说明构建参数重新打开了这些项，需要改构建脚本而不是 defconfig。

## 同步上游

仓库自带手动触发的 workflow：`.github/workflows/sync-aosp.yml`。

- 触发：**Actions → sync-aosp → Run workflow**
- 输入：`upstream_repo`、`upstream_ref`、`branch`（默认合到 `sync/aosp`）
- 默认拉取 AOSP `android12-5.10-lts`，合并到目标分支，不碰默认分支
- 合并干净：直接推送 merge commit
- 有冲突：推送一个带冲突标记的 WIP 提交，并写入 `sync-report.txt` / `conflicts.txt`
- 版本号从上游 `Makefile` 的 `SUBLEVEL` 自动读取

冲突解决后，再把同步分支 fast-forward 到默认分支。

## 变更记录

> 日志式记录，按时间倒序追加。新条目请遵循下方「记录规则」。

### 2026-12-02 · AnyKernel3 打包

<details>
<summary>展开：build-ak3 工作流、产物与限制</summary>

| 项 | 内容 |
| :--- | :--- |
| 类型 | ci |
| 范围 | `.github/workflows/build-ak3.yml` |
| 动机 | 在本仓库内直接产出可刷机包，暂不接 Action-Build |
| 方式 | 编译 `Image` 后套 osm0sis/AnyKernel3 模板 |
| 结果 | AK3 artifact 18.8MB（run 46861951143） |

**写入的配置**

```
BLOCK          = /dev/block/bootdevice/by-name/boot
IS_SLOT_DEVICE = 1
do.devicecheck = 0
kernel.string  = kernel_common_5.10 (Linux 5.10.275)
```

**限制**

- 只含 GKI common 镜像，不含 vendor 模块
- `CONFIG_OPLUS_SCHED_TUNE` 在独立构建中被丢弃
- KMI / 开机未验证，仅作测试包

</details>

### 2026-12-02 · 编译检查 CI

<details>
<summary>展开：5 次迭代、4 个环境问题、最终编出 Image</summary>

| 项 | 内容 |
| :--- | :--- |
| 类型 | ci |
| 范围 | `.github/workflows/build-check.yml` |
| 动机 | 验证 5.10.275 合并后能否编译 |
| 方式 | GitHub Actions + Ubuntu runner + AOSP prebuilt clang 12（r416183b），`make gki_defconfig` + `make Image` |
| 结果 | 通过，`Image` 37M，约 13 分钟；clang 12 下无 kgdb/sp 报错 |

**迭代过程**

| # | 失败原因 | 处理 |
| :--- | :--- | :--- |
| 1 | `oplus_cpu/sched/Kconfig` 断链 | 空 Kconfig 桩 |
| 2 | 实际按 x86_64 编译 | 加 `CROSS_COMPILE=aarch64-linux-gnu-` |
| 3 | 找不到 `aarch64-linux-gnu-as` | 加 `LLVM_IAS=1` |
| 4 | `oplus/storage` 缺 Makefile | 补空 Makefile |
| 5 | 通过 | — |

**验证边界**

- 只覆盖 ACK + OPLUS common 部分
- 不含 vendor 模块，未跑真机
- `CONFIG_OPLUS_SCHED_TUNE` 在单独构建中被丢弃，`oplus_cpu` 未参与编译

</details>

### 2026-12-02 · 同步 AOSP 5.10.275

<details>
<summary>展开：19 个 stable 版本合并、5 处冲突处理、遗留项</summary>

| 项 | 内容 |
| :--- | :--- |
| 类型 | sync |
| 范围 | 全树，`5.10.257 → 5.10.275` |
| 动机 | 补齐 19 个 stable 版本的安全与稳定性修复 |
| 方式 | 临时 Actions workflow 在 runner 上 `git fetch` AOSP 后三方合并，冲突本地手工解决 |
| 结果 | merge commit `ace504be`，父提交：`73b7030b` + AOSP `3c6d522` |

**冲突处理**

| 文件 | 处理 |
| :--- | :--- |
| `mm/Kconfig` | 保留 OPLUS `CONT_PTE_HUGEPAGE` 配置组，同时加入上游 `KMAP_LOCAL` |
| `kernel/fork.c` | 上游 `uprobe_start_dup_mmap()` + 写锁，与 OPLUS 的 `rsv1` 保存合并 |
| `fs/inode.c` | 采用上游 `xa_destroy()`，保留 CHP 下对 `nrexceptional` 的放宽 |
| `mm/memory.c` | 保留 OPLUS cont-pte COW 路径，采用上游 `cow_user_page()` 的 int 返回值和 `-EFAULT` → SIGBUS |
| `fs/f2fs/compress.c` | 整文件保留 OPLUS 版本 |

**额外修复**

- `cow_cont_pte_user_page()` 返回 `bool`，合并后调用方改用 `int` 语义，已适配为
  `? 0 : -EFAULT`，否则成功会被当成错误码

**遗留**

- `fs/f2fs/compress.c` 未吸收 257→275 的 f2fs 压缩修复（OPLUS 重写与上游重构冲突过深）
- 已通过 common 编译检查（run 46854798296）；vendor / 真机未验证

**回滚**

```sh
git revert -m 1 ace504be
```

</details>

### 2026-12-02 · 生产化配置与文档

<details>
<summary>展开：defconfig、BUILDING、README、workflow</summary>

| 项 | 内容 |
| :--- | :--- |
| 类型 | config / docs / ci |
| 范围 | `arch/arm64/configs/gki_defconfig`、`BUILDING.md`、`README.md`、`.github/workflows/sync-aosp.yml` |
| 动机 | 去掉发布内核不该带的调试插桩；补齐构建说明；把上游同步流程固化 |

**配置改动**

- 删除：`KASAN`、`KASAN_HW_TAGS`、`KFENCE`、`UBSAN`、`PAGE_OWNER`、
  `DEBUG_MEMORY_INIT`、`DEBUG_INFO`
- 新增：`TCP_CONG_ADVANCED`、`TCP_CONG_BBR`
- 保留：`SCHEDSTATS`（GKI ABI）、`CFI_CLANG`、`INIT_ON_ALLOC_DEFAULT_ON`（安全）

**其他**

- 新增 `BUILDING.md`，README 重写
- 修正 `gki_defconfig`、`Makefile` 的可执行位（100755 → 100644）
- 恢复并通用化 `sync-aosp` workflow
- README/BUILDING 版本号更新到 5.10.275

**验证**

common 已验证可编译（见「编译检查 CI」条目）；刷机后核对：

```sh
zcat /proc/config.gz | grep -E 'KASAN|KFENCE|UBSAN|PAGE_OWNER|DEBUG_INFO'
```

**回滚**

```sh
git revert 3f777ac1 949fcc68
```

文档与清理改动见下方「提交索引」。

</details>

### 提交索引

本轮 13 个提交（按时间倒序，不含后续文档修订）：

| 提交 | 说明 |
| :--- | :--- |
| `657353d5` | docs：提交信息规范 |
| `49755b6e` | docs：翻译 BUILDING、细化记录 |
| `68ad1529` | docs：README 版式重排 |
| `43f36c75` | docs：workflow 使用说明 |
| `522db2ed` | ci：workflow 通用化 |
| `59d207d0` | docs：记录同步过程 |
| `a81789f4` | ci：合并后清理、文件权限修正 |
| `ace504be` | sync：合并 AOSP 5.10.275 |
| `73b7030b` | ci：临时 AOSP 同步 workflow |
| `ae2ad081` | docs：重写 README |
| `bae92cd9` | docs：新增 BUILDING.md |
| `949fcc68` | config：启用 BBR |
| `3f777ac1` | config：关闭 gki_defconfig 调试插桩 |

### 记录规则

每次改动追加一条，按时间倒序。模板：

```markdown
### YYYY-MM-DD · 一句话标题

<details>
<summary>展开：影响范围与细节</summary>

| 项 | 内容 |
| :--- | :--- |
| 类型 | sync / config / code / docs / ci / fix |
| 范围 | 涉及的文件或目录 |
| 动机 | 为什么做 |
| 改动 | 做了什么 |
| 风险 | 冲突、ABI、未验证项 |
| 验证 | 命令与结果；未验证就写「未验证」及原因 |
| 回滚 | `git revert <sha>` 或恢复步骤 |

</details>
```

约定：

- **一次独立改动一条**，不把无关内容混在一起
- **必须写验证状态**，不允许默认「应该没问题」
- 冲突要列出文件和解决方式
- 涉及 GKI ABI 的改动单独标注
- 条目末尾附提交 SHA，方便回滚和追溯
- 只记录已经落到仓库的改动；计划中的内容放「已知问题」

#### 提交信息

README 里的记录只做索引，**详细过程写进提交信息正文**。格式：

```
<类型>: <一句话标题>

背景
  当前状态、为什么要改。

改动
  - <文件/模块>：<具体改了什么>

冲突与风险
  - <与上游 / OPLUS 的冲突点>
  - <GKI ABI 影响>
  - <未验证项>

验证
  - <执行的命令 / 结果>；未验证写明原因。

回滚
  git revert HEAD
```

类型：`sync` / `config` / `code` / `docs` / `ci` / `fix`。约定：

- 标题不超过 72 字符，动词开头
- 正文用中文，命令和配置项保持原文
- 不得省略「验证」；没有验证就写「未验证」+ 原因
- 涉及 GKI ABI 的改动必须在「冲突与风险」里单独一行

## 已知问题

- `CONFIG_OPLUS_SCHED_TUNE` 定义在 vendor 树，单独 `make gki_defconfig` 会被当作未知符号丢弃
- `arch/arm64/configs/consolidate.fragment` 仍带 `PAGE_OWNER`、`DEBUG_KMEMLEAK` 等调试项
- `Makefile` 中用 `#ifdef OPLUS_FEATURE_BUILD` 注释掉 UTS_RELEASE 后缀
- `fs/f2fs/Makefile` 末尾缺换行，`f2fs-$(CONFIG_ARM64)` 写法不常见
- 代码级性能项（如 MGLRU 回移）需要完整构建和真机验证后再动

## GKI ABI 约束

`KMI_ENFORCED=1`、`TRIM_NONLISTED_KMI=1`。不要修改导出符号、结构体布局或
vendor hook 签名，否则预编译 vendor 模块会加载失败。`SCHEDSTATS` 这类会改变
`struct sched_entity` 的配置项尤其要注意。

## 相关链接

- [BUILDING.md](BUILDING.md) — 构建、配置策略、ABI 说明
- [AOSP Common Kernel](https://android.googlesource.com/kernel/common) — 上游
- [OnePlusOSS kernel_manifest](https://github.com/OnePlusOSS/kernel_manifest) — 设备清单
- [Android 内核文档](https://source.android.com/docs/core/architecture/kernel) — 补丁与 ABI 规则
