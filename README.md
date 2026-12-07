<h1 align="center">OnePlus Ace 2 Android Common Kernel</h1>

<p align="center">面向一加 Ace 2（PHK110）的 Android 5.10 LTS 内核源码</p>

<p align="center">
  <a href="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-check.yml"><img alt="build-check 构建状态" src="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-check.yml/badge.svg?branch=android12-5.10-lts"></a>
  <a href="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml"><img alt="build-platform 构建状态" src="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml/badge.svg?branch=android12-5.10-lts"></a>
</p>

<p align="center">
  <a href="#项目概览">项目概览</a> ·
  <a href="#构建与产物">构建与产物</a> ·
  <a href="#编辑规则">编辑规则</a> ·
  <a href="#提交规则">提交规则</a>
</p>

## 项目概览

本仓库基于 [AOSP Android Common Kernel](https://android.googlesource.com/kernel/common/+/refs/heads/android12-5.10-lts)，保留 OPlus 适配。GitHub 直接上游为 [wswzgdg/kernel_common_5.10](https://github.com/wswzgdg/kernel_common_5.10)。

| 项目 | 配置 |
| :--- | :--- |
| 设备 | OnePlus Ace 2 · `PHK110` · `SM8475` |
| 默认分支 | [`android12-5.10-lts`](https://github.com/ShyCamellia/kernel_common_5.10/tree/android12-5.10-lts) |
| 内核版本 | 以 [Makefile](Makefile) 为准 |
| 构建配置 | ARM64 · Clang 12 · [`gki_defconfig`](arch/arm64/configs/gki_defconfig) |

## 构建与产物

三个构建工作流均先同步 Ace 2 平台清单，再将本仓库作为 `kernel_platform/common` 构建内核。

1. 前往 [GitHub Actions](https://github.com/ShyCamellia/kernel_common_5.10/actions)，选择工作流并点击 **Run workflow**。
2. 构建成功后，打开该次运行的详情页，在 **Artifacts** 下载产物。

| 工作流 | 产物 |
| :--- | :--- |
| [`build-check`](.github/workflows/build-check.yml) | `Image`、`vmlinux`、`System.map` |
| [`build-ak3`](.github/workflows/build-ak3.yml) | 包含 `Image` 的 AnyKernel3 产物 |
| [`build-platform`](.github/workflows/build-platform.yml) | 在同步后的平台目录中编译 `Image`，上传 AnyKernel3 产物 |

> [!NOTE]
> 三个构建工作流目前固定检出 `android12-5.10-lts`。验证测试分支时，请核对实际检出的提交 SHA。CI 覆盖镜像编译和打包，真机启动、厂商模块兼容性及设备树需要单独验证。

> [!WARNING]
> AnyKernel3 产物当前关闭了机型检查。刷入前请确认设备型号和系统版本匹配。

### 同步 AOSP

维护者可手动运行 [`sync-aosp`](.github/workflows/sync-aosp.yml) 合并 AOSP。运行前确认目标分支。该流程会强推目标分支，遇到冲突时也可能推送 WIP 提交。

## 编辑规则

| 改动范围 | 编辑时检查 |
| :--- | :--- |
| 分支与范围 | 从最新的 `android12-5.10-lts` 创建主题分支。按目的拆分内核逻辑、配置、CI 和文档改动，保留实现所需的关联变更。 |
| 内核代码与配置 | 遵循 [Linux 内核编码风格](Documentation/process/coding-style.rst)，沿用文件现有的命名、缩进和结构。修改 ARM64 默认选项时检查 `gki_defconfig` 和 Kconfig 依赖。 |
| 模块与厂商适配 | 改动导出符号、模块接口或厂商适配时，检查 [`android/`](android/) 下相关 ABI/KMI 清单和对应模块，并说明兼容性影响。 |
| CI 与文档 | 修改工作流时核对触发条件、实际检出的提交、权限和产物路径。修改文档时核对命令、相对链接和工作流名称。 |

避免无关的格式化、重命名或重排。构建产物、缓存、本地配置和凭据应留在 Git 之外。

## 提交规则

1. **拆分提交。** 每个提交完成一项可独立审阅的改动。维护类提交可用 `docs:`、`ci:` 等英文前缀，例如 `docs: clarify build artifacts`。内核提交沿用子系统前缀，在正文写清原因、影响和验证结果。
2. **检查差异。** 提交前运行 `git diff --check`，暂存后运行 `git diff --cached --check`。内核补丁按需用 [`scripts/checkpatch.pl`](scripts/checkpatch.pl) 检查，并重新构建受影响的目标。
3. **发起评审。** 常规改动通过 Pull Request 提交到 `android12-5.10-lts`。说明修改目的、测试结果、已知影响和未验证项。合并 AOSP 前核对来源和目标分支，解决并验证冲突后再合入默认分支。

### 向 Linux 或 AOSP 提交补丁

遵循目标项目的签署和补丁格式要求。用 `git commit -s` 添加自己的 `Signed-off-by:`。提交到 AOSP Gerrit 时保留 `Change-Id:`，有对应 Android 缺陷时填写 `Bug:`，并根据补丁来源使用 `UPSTREAM:`、`BACKPORT:`、`FROMGIT:`、`FROMLIST:` 或 `ANDROID:` 等标签。完整格式和示例见 [AOSP 补丁指南](https://android.googlesource.com/kernel/common/+/d5c0b800f887a6b039cdd63a165cfc1806b872fa/README.md)。

## 许可证

许可说明见 [COPYING](COPYING) 和 [LICENSES](LICENSES)。具体文件以其 SPDX 标识或文件头为准。
