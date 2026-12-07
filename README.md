# OnePlus Ace 2 Android Common Kernel

本仓库维护面向一加 Ace 2（PHK110，SM8475）的 ARM64 Android Common Kernel 源码。默认分支为 `android12-5.10-lts`，在 AOSP 同名分支的基础上保留 OPlus 适配。当前内核版本以根目录的 [Makefile](Makefile) 为准。GitHub 直接上游为 [wswzgdg/kernel_common_5.10](https://github.com/wswzgdg/kernel_common_5.10)。

## 构建与产物

在仓库的 [Actions](https://github.com/ShyCamellia/kernel_common_5.10/actions) 中选择工作流，再点击 **Run workflow**。三个构建工作流都会同步 Ace 2 平台清单，将本仓库作为 `kernel_platform/common`，用 Clang 12 和 ARM64 [`gki_defconfig`](arch/arm64/configs/gki_defconfig) 构建内核。

| 工作流 | 产物或用途 |
| --- | --- |
| [`build-check`](.github/workflows/build-check.yml) | 编译检查，上传 `Image`、`vmlinux` 和 `System.map`。 |
| [`build-ak3`](.github/workflows/build-ak3.yml) | 将 `Image` 打包为 AnyKernel3 产物。 |
| [`build-platform`](.github/workflows/build-platform.yml) | 在同步后的平台目录中编译 `Image`，并上传 AnyKernel3 产物。 |
| [`sync-aosp`](.github/workflows/sync-aosp.yml) | 维护者手动合并 AOSP。运行前确认目标分支，当前流程会强推目标分支，遇到冲突时也可能推送 WIP 提交。 |

在成功的运行详情页下载 **Artifacts**。三个构建工作流目前固定检出默认分支。验证测试分支时，应核对构建实际检出的提交 SHA。CI 验证内核镜像编译和打包，真机启动、厂商模块兼容性及设备树需要单独验证。AnyKernel3 产物当前关闭了机型检查，刷入前请自行确认设备和系统版本匹配。

## 编辑规则

1. 常规改动从最新的 `android12-5.10-lts` 创建主题分支。把内核逻辑、配置、CI 和文档改动按目的拆分，同一次修改保留实现所需的关联变更。
2. 内核代码遵循 [Linux 内核编码风格](Documentation/process/coding-style.rst)。沿用文件现有的命名、缩进和结构，避免无关的格式化、重命名或重排。改动 ARM64 默认选项时，同步检查 `gki_defconfig` 与受影响的 Kconfig 依赖。
3. 涉及导出符号、模块接口或厂商适配时，检查 [`android/`](android/) 下相关 ABI/KMI 清单及对应模块，说明兼容性影响。构建产物、缓存、本地配置和凭据应留在 Git 之外。
4. 修改工作流时，检查触发条件、实际检出的提交、权限和产物路径。修改文档时，核对命令、相对链接和工作流名称。

## 提交规则

1. 每个提交说明一个可独立审阅的改动。仓库维护类提交可用 `docs:`、`ci:` 等英文前缀，例如 `docs: document kernel build and contribution rules`。内核提交优先沿用子系统前缀，在正文说明改动原因、影响和验证结果。
2. 提交前运行 `git diff --check`，暂存后运行 `git diff --cached --check`。内核补丁按需用 [`scripts/checkpatch.pl`](scripts/checkpatch.pl) 检查，并重新构建受影响的目标。记录测试覆盖范围和未验证项，尤其是真机启动与厂商模块兼容性。
3. 把内核补丁提交到 Linux 上游或 AOSP 时，遵循相应项目的签署和补丁格式要求。使用 `git commit -s` 添加自己的 `Signed-off-by:`。提交到 AOSP Gerrit 时，保留 `Change-Id:`，有对应 Android 缺陷时填写 `Bug:`，并根据补丁来源使用 `UPSTREAM:`、`BACKPORT:`、`FROMGIT:`、`FROMLIST:` 或 `ANDROID:` 等标签。完整格式和示例见 [AOSP Android Common Kernel 补丁指南](https://android.googlesource.com/kernel/common/+/d5c0b800f887a6b039cdd63a165cfc1806b872fa/README.md)。
4. 常规改动通过 Pull Request 提交到 `android12-5.10-lts`。在说明里写清修改目的、测试结果及已知影响。合并 AOSP 前先核对来源和目标分支，解决并验证冲突后再合入默认分支。

## 许可证

内核的许可说明见 [COPYING](COPYING) 和 [LICENSES](LICENSES)。具体文件的许可证以其 SPDX 标识或文件头为准。
