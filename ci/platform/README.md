# ShiYi 平台依赖层

这里**不替换** OPlus 的一体式平台布局，只把它拆成可审计的几个阶段：清单锁定、平台同步、Common 替换、外部链接检查和构建。

## 版本策略

- `upstream.xml` 是上游目录布局的审计快照，保留 `path`、`linkfile` 以及根目录 modules 仓库。
- `sources.json` 锁定 manifest、三个 OnePlusOSS 源码仓库的完整 commit SHA。
- `tools.json` 锁定清单中的 7 个工具项目。它们不是“自动最新”：工具链、dtc、mkbootimg 和预编译文件都可能影响产物，稳定构建必须锁定。
- `manifest.py audit` 可以检查上游分支是否有新提交，但只报告，不自动升级。升级应复制新的 SHA，单独构建并做 ABI/真机验证。

这样可以同时得到可复现的 Stable 环境和可控的 Latest 实验环境，而不是让每次构建被上游漂移影响。

## 目录约束

modules 仓库仍然位于平台根目录（manifest 的 `path="./"`），`common` 仍位于 `platform/kernel_platform/common`。这两个位置不可随意改动：Common 中的 `kernel/oplus_cpu`、`drivers/soc/oplus/storage` 和 ABI 文件存在跨仓库符号链接。

## 本地命令

```sh
python3 ci/platform/manifest.py generate /tmp/shiyi-locked.xml
python3 ci/platform/manifest.py audit
python3 ci/platform/manifest.py verify /absolute/platform
python3 ci/platform/manifest.py links /absolute/platform/kernel_platform/common /absolute/platform
```

`manifest.py` 不会下载、改写或推送任何源码；它只生成锁定清单、检查 checkout SHA 和验证链接。

完整模式先验证全部项目 SHA，再将锁定平台中的 upstream common 移到 runner 临时目录，
把本次选择的 ShiYi checkout 放回 `kernel_platform/common`。modules、平台源码和工具项目保持原位并继续按锁定 SHA 验证。

## 滚动构建

仅推送正式优化主线 `EXP/Ace2V` 时启用 `image` 模式。它从同一锁定清单选出 modules 和 msm-kernel，
不下载即将被替换的 Common 和不用的预编译工具。三个 msm 配置链接已经由所选 Common 跟踪，
不再由 repo 重建。同步后仍验证两个项目的 SHA、Common 提交和外部链接。实际清单及模式随 Evidence 保存。

主线推送独立恢复 ccache 和 ThinLTO 缓存，按工具链、架构、清单、配置和 SHA 区分。
第一次主线构建需填充新缓存，不能直接复用 Next 分支的缓存。命中情况以构建摘要和 Evidence 为准。
编号实验分支及手动运行仍同步十个项目。手动运行 `cold` 可跳过编译缓存并作对照。
手动运行默认使用 `full` 模式；在工作流表单选择 `acceleration=image` 才启用精简同步和滚动缓存。
该选项仅对 standard、无 baseline、无 upstream audit、非 cold 构建生效；其他组合自动回到 full。
