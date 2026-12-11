<h1 align="center">ShiYi · Kernel Forge</h1>

<p align="center">
  <b>拾壹内核工坊</b><br>
  Android Common Kernel 5.10 · 一个分支，四种管理器，按需组合
</p>

<p align="center">
  <a href="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml"><img alt="Kernel Forge 构建状态" src="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml/badge.svg?branch=EXP%2FAce2V"></a>
  <img alt="Linux 5.10" src="https://img.shields.io/badge/Linux-5.10-334155?logo=linux&logoColor=white">
  <img alt="ARM64" src="https://img.shields.io/badge/Arch-ARM64-2563eb">
  <img alt="Clang 12" src="https://img.shields.io/badge/Clang-12-7c3aed?logo=llvm&logoColor=white">
  <img alt="Managers" src="https://img.shields.io/badge/Managers-KernelSU%20%7C%20Next%20%7C%20BakaSU%20%7C%20FinaSU-0f766e">
</p>

<p align="center">
  <a href="#项目概览">概览</a> ·
  <a href="#构建你的内核">构建</a> ·
  <a href="#构建流水线">流水线</a> ·
  <a href="#产物与命名">产物</a> ·
  <a href="#功能矩阵">功能</a> ·
  <a href="#刷入前检查">刷入</a> ·
  <a href="#常见问题">FAQ</a>
</p>

## 项目概览

基于 [AOSP Android Common Kernel](https://android.googlesource.com/kernel/common/+/refs/heads/android12-5.10-lts)，保留 OPlus 适配，GitHub 直接上游为 [wswzgdg/kernel_common_5.10](https://github.com/wswzgdg/kernel_common_5.10)。

`EXP/Ace2V` 是实验分支：同一份内核源码，按「管理器 × 功能」组合展开为互不干扰的独立构建，产物名直接写明它包含什么。

| 项目 | 当前配置 |
| :--- | :--- |
| 实验分支 | [`EXP/Ace2V`](https://github.com/ShyCamellia/kernel_common_5.10/tree/EXP/Ace2V) |
| 内核基线 | Linux 5.10 LTS，精确版本以 [Makefile](<Makefile>) 为准 |
| 参考设备 | **OnePlus Ace 2** · `PHK110` · `SM8475` |
| 工具链 / 配置 | Clang 12 · ARM64 · [gki_defconfig](<arch/arm64/configs/gki_defconfig>) |
| 工作流 | [ShiYi · Kernel Forge](<.github/workflows/build-platform.yml>) · [构建说明](<Documentation/build-workflow.md>) |

> [!IMPORTANT]
> 分支名 `EXP/Ace2V` 不代表目标是 Ace 2V。CI 的 vendor 输入与 AnyKernel 机型标签都是 **Ace 2 / SM8475 / PHK110**，不是 MT6983 / PHP110；分支名和 `5.10` 版本号都不能证明设备兼容。

## 构建你的内核

1. 打开 [GitHub Actions → ShiYi · Kernel Forge](https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml)，点击 **Run workflow**，分支选 `EXP/Ace2V`。
2. 勾选一种或多种管理器，再按需开关 SUSFS、NoMount、Droidspaces，并设置内核标识。
3. 构建完成后，在该次运行的 **Artifacts** 下载对应管理器的产物，例如 `FinaSU-5.10.276-SUSFS-NoMount.zip`。

| 选项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| 管理器 | `FinaSU` | KernelSU、KernelSU-Next、BakaSU、FinaSU 可多选，每种管理器各用一个任务 |
| SUSFS / NoMount | 开启 | 未启用的功能不会出现在产物名中 |
| Droidspaces | 关闭 | 追加容器所需内核配置与固定 GKI ABI 补丁，产物名记为 `DS` |
| `build_time` | `S` | `S` 为当前 UTC 时间；`-1` 不写入时间；也可填 `Thu Dec 10 15:45:00 UTC 2026` |
| `builtin_branch` | `ShiYi` | 内嵌版本标签，只改 `CONFIG_LOCALVERSION`，不重命名 Git 分支；留空保留原值 |
| `kernel_suffix` | 留空 | 留空生成随机 `RAND_STR`；`-1` 不追加后缀；其他值追加 `-<value>` |
| 产物类型 | `ak3` | `ak3` 刷机包、`kernel-image` 镜像与符号、`both` 两者合集 |

> [!NOTE]
> 向 `EXP/Ace2V` 推送提交会用默认配置（FinaSU · SUSFS · NoMount）自动构建一次，产物为 `both` 合集。

## 构建流水线

```mermaid
flowchart TD
  A["Run workflow<br/>管理器 × 功能 × 产物类型"] --> B["01 · 规划构建<br/>校验输入 · 生成矩阵"]
  B --> C["02 · 独立构建<br/>每种管理器一个任务"]
  C --> D["检出内核提交"]
  D --> E["检出固定 Ace 2 vendor 输入"]
  E --> F["gki_defconfig + 管理器 / SUSFS 适配"]
  F --> G["olddefconfig · UAPI 头文件 · 配置契约校验"]
  G --> H["ccache + Clang 12 · 构建 ARM64 Image"]
  H --> I["产物<br/>ak3 / kernel-image / both"]
```

- 每个矩阵任务使用**独立源码树**，互不共享构建产物。
- 矩阵使用 `fail-fast: false`：某个组合失败不会取消其他任务，失败原因留在各自的任务日志里。
- 编译前会校验管理器后端与功能开关的组合是否自洽，避免产出「名字写着 SUSFS，配置却没开」的镜像。

## 产物与命名

```text
管理器-内核版本[-SUSFS][-NoMount][-DS].zip
```

标签顺序固定，未启用就直接省略，不写 `true/false`，也不留空分隔符。内核版本取 `make kernelversion` 的基础版本；自定义标签、随机后缀和完整 `kernelrelease` 记入构建摘要与 `build-customization.json`。

| 配置示例 | 下载名称 |
| :--- | :--- |
| FinaSU，全部功能 | `FinaSU-5.10.276-SUSFS-NoMount-DS.zip` |
| KernelSU-Next，仅 SUSFS | `KernelSU-Next-5.10.276-SUSFS.zip` |
| BakaSU，仅 NoMount | `BakaSU-5.10.276-NoMount.zip` |
| KernelSU，无附加功能 | `KernelSU-5.10.276.zip` |

| 产物类型 | 内容 |
| :--- | :--- |
| `ak3` | AnyKernel3 文件与 `Image`，保留刷机包根目录布局 |
| `kernel-image` | `Image`、`vmlinux`、`System.map`、构建记录 |
| `both` / push 自动构建 | 一个同名合集：`AnyKernel3/`、`kernel-image/`、构建记录；刷机前单独重新打包 `AnyKernel3/` 目录内容 |

完整参数语义见[构建工作流说明](<Documentation/build-workflow.md>)。

## 功能矩阵

### 管理器

| 管理器 | 版本 | SUSFS 接入方式 | 备注 |
| :--- | :--- | :--- | :--- |
| KernelSU | v3.3.1 | 原生后端 + SUSFS 功能层 | 保留上游 syscall 后端 |
| KernelSU-Next | v3.4.2 | 原生后端 + SUSFS 功能层 | 独立源码与适配 |
| BakaSU | **v4.2.0-rc3** | 自带 SUSFS Inline 接口 | 实验版，不承诺稳定性 |
| FinaSU | v1.8.4 | 内建驱动 + SUSFS Inline | memfd preinit，固定官方签名证书 |

### 内核功能组件

| 组件 | 版本 / 接入方式 |
| :--- | :--- |
| SUSFS | v2.4.0，Android 12 / 5.10 固定补丁 |
| NoMount | v2.3.1，protocol 23，需要对应用户态 provider |
| Droidspaces | 可选内核前置支持，不含 Android 应用或容器 rootfs |
| Zstd | 1.5.2 内核实现，wrapper API 与调用方同步迁移 |
| LZ4 | 1.10 压缩核心，解压器与 HC 保留原实现 |

来源、固定提交与验证范围见[集成记录](<Documentation/ace2v-integration.md>)和[压缩移植说明](<lib/zstd/BACKPORT.md>)。lz4kds 涉及 zram 跨页引用与生命周期管理，本分支尚未集成。

## 刷入前检查

- [ ] 确认设备是 **Ace 2（PHK110 / SM8475）**，或与目标固件 ABI/KMI、厂商模块和启动布局一致的同基线机型。
- [ ] 确认厂商模块与目标 `5.10` KMI 代次匹配，避免开机后模块加载失败。
- [ ] 已备份可回滚的 boot 镜像，并具备 fastboot 恢复条件。
- [ ] 管理器用户态版本与内核驱动匹配；启用 NoMount 时，provider 支持 protocol 23。
- [ ] 组合 Droidspaces 与 SUSFS 时，关闭运行时全局 / 非 su 挂载隐藏选项，并单独验证容器。

> [!WARNING]
> AnyKernel3 产物当前关闭了机型检查（`do.devicecheck=0`），刷机包不会替你拦截错误机型。仅凭 `5.10` 版本号无法确定兼容性。

## 兼容与验证

四种管理器的 SUSFS 驱动、provider、相关 hook 与 SELinux 对象已通过本机 Clang 21 ARM64 对象编译及静态接口检查。**对象编译不等于完整 `Image`/`vmlinux` 链接、Clang 12 CI 或真机启动已经通过**，完整构建以每次 Actions 运行的结果为准。

- NoMount 内核驱动可单独编入，但管理器仍需匹配 protocol 23 的用户态 provider。
- Droidspaces 上游不支持 SUSFS；自行搭配时需关闭运行时挂载隐藏选项并独立验证。
- FinaSU 专属的 memfd preinit 脚本支持不承诺适用于其他管理器。

## 常见问题

<details>
<summary><b>产物名里为什么少了几个标签？</b></summary>

产物名只列出本次实际启用的功能，顺序固定为 SUSFS → NoMount → DS。名称里没有的标签就是没有编译进去，不是被隐藏。
</details>

<details>
<summary><b>分支叫 <code>EXP/Ace2V</code>，能直接刷 Ace 2V 吗？</b></summary>

不能凭分支名判断。当前 CI 的 vendor 输入、AnyKernel 机型标签和构建参考设备都是 Ace 2（SM8475 / PHK110）；Ace 2V 是 MT6983 / PHP110，设备树与厂商模块都不在这里的验证范围内。
</details>

<details>
<summary><b>为什么一次构建只包含一种管理器？</b></summary>

四种管理器的内核驱动、签名校验与 hook 方式互斥，无法编译进同一个内核。工作流按选择展开为独立任务，因此想比较多种管理器时，一次运行就能拿到各自的产物。
</details>

<details>
<summary><b>构建失败了从哪里看？</b></summary>

先看 `01 · 规划构建`：输入非法或一个管理器都没选时，它会直接失败。矩阵任务失败时看对应任务里第一个报错的步骤，常见原因是配置契约校验未通过（功能组合不自洽）或编译错误。
</details>

## 维护与同步

维护者可从默认分支手动运行 [sync-aosp](<.github/workflows/sync-aosp.yml>)。有新 AOSP 提交且合并成功时，会创建 `sync/aosp-<运行 ID>-<尝试次数>` 评审分支，并在运行摘要中给出评审链接；遇到冲突时摘要会列出冲突文件，流程随即停止。

遵循 [Linux 内核编码风格](<Documentation/process/coding-style.rst>)。按目的拆分改动，保留必要的关联文件；修改 ABI/KMI 或厂商接口时说明兼容性影响。提交前检查差异并测试受影响的目标，构建产物、缓存与凭据不要加入版本库。

向 Linux / AOSP 提交补丁时，遵守目标项目的 `Signed-off-by`、`Change-Id` 与来源标签要求，参阅 [AOSP 补丁指南](https://android.googlesource.com/kernel/common/+/d5c0b800f887a6b039cdd63a165cfc1806b872fa/README.md)。

## 许可证

见 [COPYING](<COPYING>) 与 [LICENSES](<LICENSES>)，具体文件以其 SPDX 标识或文件头为准。感谢 Linux、AOSP、OPlus 以及各管理器与相关上游项目的贡献者。
