<h1 align="center">ShiYi · Kernel Forge</h1>
<p align="center"><b>拾壹内核工坊</b><br>Android Common Kernel 5.10 · 独立管理器构建 · 按需组合功能</p>

<p align="center">
  <a href="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml"><img alt="Kernel Forge 构建状态" src="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml/badge.svg?branch=EXP%2FAce2V"></a>
  <img alt="Linux 5.10" src="https://img.shields.io/badge/Linux-5.10-334155?logo=linux&logoColor=white">
  <img alt="ARM64" src="https://img.shields.io/badge/Architecture-ARM64-2563eb">
  <img alt="Clang 12" src="https://img.shields.io/badge/Toolchain-Clang%2012-7c3aed?logo=llvm&logoColor=white">
</p>

<p align="center">
  <a href="#构建你的内核">开始构建</a> ·
  <a href="#产物命名">产物命名</a> ·
  <a href="#功能与来源">功能与来源</a> ·
  <a href="#兼容与验证">兼容与验证</a>
</p>

## 项目概览

基于 [AOSP Android Common Kernel](https://android.googlesource.com/kernel/common/+/refs/heads/android12-5.10-lts)，保留 OPlus 适配，GitHub 直接上游为 [wswzgdg/kernel_common_5.10](https://github.com/wswzgdg/kernel_common_5.10)。当前实验分支提供四种管理器的独立构建与 SUSFS、NoMount、Droidspaces 组合。

| 项目 | 当前配置 |
| :--- | :--- |
| 实验分支 | [`EXP/Ace2V`](https://github.com/ShyCamellia/kernel_common_5.10/tree/EXP/Ace2V) |
| 内核基线 | Linux 5.10 LTS，准确版本以 [Makefile](<Makefile>) 为准 |
| 构建参考设备 | **OnePlus Ace 2 · PHK110 · SM8475** |
| 工具链 / 配置 | Clang 12 · ARM64 · [gki_defconfig](<arch/arm64/configs/gki_defconfig>) |
| 工作流 | [ShiYi · Kernel Forge](<.github/workflows/build-platform.yml>) |

> [!IMPORTANT]
> 分支名 `EXP/Ace2V` 与当前平台输入不同：工作流沿用 **Ace 2 / SM8475 / PHK110**，不是 Ace 2V 的 MT6983 / PHP110。分支名及 `5.10` 版本号都不能证明设备兼容。

## 构建你的内核

1. 打开 [GitHub Actions → ShiYi · Kernel Forge](https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml)，点击 **Run workflow**，选择 `EXP/Ace2V`。
2. 勾选一种或多种管理器，再选择功能与内核标识参数。
3. 构建成功后，在该次运行的 **Artifacts** 下载对应管理器产物；每个任务使用独立源码树。

| 选项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| 管理器 | FinaSU | KernelSU、KernelSU-Next、BakaSU、FinaSU 可多选，每种分别构建 |
| SUSFS / NoMount | 开启 | 未启用的功能不出现在产物名称中 |
| Droidspaces | 关闭 | 添加容器内核配置及固定 GKI ABI 补丁，名称中记为 `DS` |
| 构建时间 | `S` | 当前 UTC 时间；`-1` 移除时间字段；也可输入规范 UTC 日期 |
| 内置分支名称 | `ShiYi` | 内嵌版本标签，留空保留原值，不改 Git 分支 |
| 内核后缀 | 留空 | 生成随机 `RAND_STR`；`-1` 不追加后缀 |
| 产物类型 | `ak3` | `ak3` 刷机包、`kernel-image` 镜像与符号、`both` 全部 |

### 产物命名

```text
管理器名称-内核版本[-SUSFS][-NoMount][-DS].zip
```

标签顺序固定，未启用则直接省略，没有 `true/false` 或多余分隔符。内核版本使用 `make kernelversion` 的基础版本；自定义分支名、随机后缀和完整 `kernelrelease` 记入构建摘要及构建记录。

| 配置示例 | 下载名称示例 |
| :--- | :--- |
| FinaSU，所有功能开启 | `FinaSU-5.10.276-SUSFS-NoMount-DS.zip` |
| KernelSU-Next，仅 SUSFS | `KernelSU-Next-5.10.276-SUSFS.zip` |
| BakaSU，仅 NoMount | `BakaSU-5.10.276-NoMount.zip` |
| KernelSU，不启用附加功能 | `KernelSU-5.10.276.zip` |

| 产物类型 | ZIP 内容 |
| :--- | :--- |
| `ak3` | AnyKernel3 文件及 `Image`，保留刷机包根目录布局 |
| `kernel-image` | `Image`、`vmlinux`、`System.map`、构建记录 |
| `both` / push 自动构建 | 一个同名合集：`AnyKernel3/`、`kernel-image/`、构建记录；刷机前单独重新打包 `AnyKernel3/` 目录内容 |

完整参数语义见[构建工作流说明](<Documentation/build-workflow.md>)。

## 功能与来源

| 组件 | 版本 / 接入方式 |
| :--- | :--- |
| KernelSU | v3.3.1，保留原生后端并适配 SUSFS 功能层 |
| KernelSU-Next | v3.4.2，独立源码与 SUSFS 适配 |
| BakaSU | **v4.2.0-rc3 实验版**，使用自身 SUSFS Inline 接口 |
| FinaSU | v1.8.4，内建驱动与 SUSFS Inline |
| SUSFS | v2.4.0，Android 12 / 5.10 固定补丁 |
| NoMount | v2.3.1，protocol 23，需要对应用户态 provider |
| Droidspaces | 可选内核前置支持，不包含 Android 应用或容器 rootfs |
| 压缩库 | Zstd 1.5.2；LZ4 1.10 压缩核心，解压器与 HC 保留原实现 |

来源、固定提交与验证范围见[集成记录](<Documentation/ace2v-integration.md>)和[压缩移植说明](<lib/zstd/BACKPORT.md>)。lz4kds 涉及 zram 跨页引用及生命周期管理，本分支尚未集成。

## 兼容与验证

四种管理器的 SUSFS 驱动、provider、相关 hook 与 SELinux 对象已通过本机 Clang 21 ARM64 对象编译及静态接口检查。**对象编译不代表完整 Image/vmlinux 链接、Clang 12 CI 或真机启动已经通过**，完整构建以每次 Actions 运行结果为准。

> [!WARNING]
> AnyKernel3 当前关闭机型检查。刷入前必须确认目标固件的 ABI/KMI、厂商模块和启动分区布局，并保留可用的恢复方案。不要把其他管理器的对象编译结果当作真机授权与隐藏行为验证。

- NoMount 内核驱动可单独编入，但管理器仍需匹配 protocol 23 的用户态 provider。
- Droidspaces 上游不支持 SUSFS；自行搭配时需关闭运行时全局/非 su 挂载隐藏选项并独立验证。
- FinaSU 专属 memfd preinit 脚本支持不承诺适用于其他管理器。

<details>
<summary><b>维护、同步与贡献</b></summary>

维护者可从默认维护分支运行 [sync-aosp](<.github/workflows/sync-aosp.yml>)。有新 AOSP 提交且合并成功时，会创建评审分支；冲突由运行摘要列出。

遵循 [Linux 内核编码风格](<Documentation/process/coding-style.rst>)。按目的拆分改动，保留必要关联文件；修改 ABI/KMI 或厂商接口时说明兼容性影响。提交前检查差异并测试受影响目标，构建产物、缓存及凭据不要加入版本库。

向 Linux / AOSP 提交补丁时遵守目标项目的 Signed-off-by、Change-Id 和来源标签要求，参阅 [AOSP 补丁指南](https://android.googlesource.com/kernel/common/+/d5c0b800f887a6b039cdd63a165cfc1806b872fa/README.md)。

</details>

## 许可证

见 [COPYING](<COPYING>) 与 [LICENSES](<LICENSES>)，具体文件以 SPDX 标识或文件头为准。感谢 Linux、AOSP、OPlus、各管理器与相关上游项目的贡献者。
