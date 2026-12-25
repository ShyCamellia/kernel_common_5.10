# ShiYi Build1 构建层

Build1 在保留 OPlus 原始一体式源码布局的前提下，把构建职责拆成可复用的阶段：

1. `ci/platform`：锁定 manifest、同步源码与工具、核对项目 SHA、验证 Common 到 `vendor/oplus` 的链接。
2. `ci/profiles`：标准版不改内核配置。实验版按定义合并片段；调试版要求 DEBUG_INFO，只上传镜像和符号，不打 AK3。
3. `ci/inspector`：从最终 `.config` 生成证据报告。它不会把“源码存在”冒充成“运行时已生效”。
4. `ci/device/probe.sh`：在 Android 上只读采样 ZRAM、压缩算法、内存压力、调度、CPUIdle、频率驻留和模块；输出经过白名单过滤，不能联网、提权或改系统。

## 功能的四种证据

- **source**：仓库、符号链接和源文件存在。
- **config**：最终 `.config` 确实启用 `y` 或 `m`。
- **artifact**：Image 或指定模块实际生成，并记录 SHA256。
- **runtime**：设备探针确认当前驱动、算法或参数正在使用。

缺少任何一层都标为 `unknown/review`。特别是 ZRAM、LZ4K 和厂商模块，不会因 Common 中有同名代码而自动宣称生效。

## 工具版本策略

清单中的编译器、dtc、mkbootimg、预编译工具和 gcc 均视为构建输入，稳定构建固定 SHA；“最新版本”只能进入单独的实验构建。升级要留下旧锁定版本、完整产物校验和 ABI/真机对照结果。

## 维护操作

1. 在仓库根运行 `python3 -B ci/tests.py` 和 `python3 -B ci/test_release.py`。测试用临时数据，不需要联网或连接手机。
2. `python3 ci/platform/manifest.py audit` 只查询清单和各项目原上游分支。`review` 表示不同或无法查询，不代表可安全升级。要测一个工具，只在独立实验分支修改 `ci/platform/tools.json` 对应 SHA；保持其他输入不变。失败时撤销该提交。另行下载的 ZyC Clang 由 `ci/scripts/toolchain.sh` 中的 URL 和工作流 `CLANG_SHA` 共同约束，两者需要一起更新。主机系统包、repo 和 Actions 版本不是完全冻结的。
3. 想测试 BBR，将 `ci/profiles/profiles.json` 中 experimental 的 features 改为 `["bbr"]`，手动构建时选择 experimental。推送构建始终为 standard。定义会引入所需配置，若 Kconfig 未保留则构建失败。未修改默认网络算法。
4. 外部补丁放在 `ci/profiles/patches/`，在实验方案 patches 列表中按顺序添加 `{"target":"modules","file":"patches/change.patch","base":"对应项目的40位提交","sha256":"补丁的64位摘要"}`。target 只允许 modules 或 msm。modules 补丁仅允许 `vendor/oplus/` 子树，不能修改嵌套 Common。基线或校验失败应更新补丁后重建。
5. 用同仓库成功运行编号作 `baseline_run`，需要未过期的 Evidence。检查 `config.diff` 和 `exports-*.txt`，空符号表只会报告 unknown。比较的是导出名，不覆盖 CRC、类型布局或设备模块签名。`cold` 跳过编译对象缓存，Clang 压缩包仍按摘要复用。手动运行表单中的 `acceleration=image` 可选择精简同步和滚动缓存；它只对 standard、无 baseline、无 audit 的非 cold 构建生效，默认仍是 `full`。

## 刷机包核对

从同一次成功的标准构建下载 AK3 原始归档及可信 Evidence，只解压 Evidence。不要重新压缩 AK3。第三个参数是该次构建的完整提交，不能使用后来更新的分支名。

```sh
python3 ci/verify_release.py /path/to/evidence /path/to/AK3.zip "$COMMIT"
```

检查阶段退出码、提交、配置、归档及包内 Image 摘要和打包入口。它不提供独立签名或开机保证。原 AK3 关闭设备检查；兼容性、回退方案、真机启动和功能验证均须单独确认。此脚本不刷机、不发布。

## 设备核验

在已授权的 Android shell 用 `sh probe.sh` 运行 `ci/device/probe.sh`（需要 awk），只打印白名单字段。`unknown` 也可能是权限不足。查看 `zram0.algorithm.active`、`zram0.algorithm.visible` 和 `modules.zram`；加载记录不证明模块由哪份源码编译。不要把未列出的算法或模块视为一定不存在。构建只生成公共 Image，不替换手机的模块分区。

Perf7 做前后对照时，可用 `sh ci/device/perf7-benchmark.sh 30 5 > perf7.csv` 采样 30 秒（每 5 秒一行）。脚本只读 PSI、vmstat、内存、ZRAM、CPU policy 和 HybridSwap 统计。不可访问项显示 unknown。PSI 的 `_us` 是累计总量，比较时按同次启动内首尾差值除以实际间隔，不能直接比较两个版本的累计值。不同于此采样器，`python3 -B ci/device/perf7-overwrite.py` 会写入自己的临时文件，用于小块覆写对照。条件与基线见 `ci/device/perf7-candidate-audit.md`。
