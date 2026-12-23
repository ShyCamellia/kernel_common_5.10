# ShiYi Build1 构建层

Build1 在保留 OPlus 原始一体式源码布局的前提下，把构建职责拆成可复用的阶段：

1. `ci/platform`：锁定 manifest、同步源码与工具、核对项目 SHA、验证 Common 到 `vendor/oplus` 的链接。
2. `ci/profiles`：选择构建方案并记录配置片段；三个默认方案目前都不改内核配置。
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
