<h1 align="center">ShiYi Kernel · Next</h1>

<p align="center"><strong>OPlus GKI · Android 12 / Linux 5.10 · ARM64</strong><br>日常少耗电，交互低延迟，游戏看持续帧时间。</p>

<p align="center">
  <a href="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml?query=branch%3AEXP%2FAce2V-Next"><img alt="Next 构建状态" src="https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml/badge.svg?branch=EXP%2FAce2V-Next"></a>
</p>

<p align="center">
  <a href="#实验记录">实验记录</a> · <a href="#开发路线">开发路线</a> ·
  <a href="#构建与产物">构建下载</a> · <a href="#刷入兼容性">刷入前必读</a> ·
  <a href="Documentation/shiyi/baseline.md">实测指南</a>
</p>

## 实验记录

> [!IMPORTANT]
> **Next 是实验线，不是稳定版。** 构建成功只说明产物已生成。是否能开机、功能是否正常、是否值得合入分别记录。

| 编号 | 对照 → 测试提交 | 构建与下载 | Ace 2V 真机 | 决定 |
| :--- | :--- | :--- | :--- | :--- |
| **EXP-010** · SIS_UTIL | [`77f589f` → `a84a54a`](https://github.com/ShyCamellia/kernel_common_5.10/compare/77f589fcee4e...a84a54a) | [构建触发提交 `a84a54a`](https://github.com/ShyCamellia/kernel_common_5.10/commit/a84a54a)（本轮在代码推送后额外提交 README 以触发 AK3） | 待测 | 暂留 Next |
| **EXP-010** · SIS_UTIL | [`77f589f` → `a84a54a`](https://github.com/ShyCamellia/kernel_common_5.10/compare/77f589fcee4e...a84a54a) | 最新实验构建待确认 | 待测 | Next 实验 |
| **EXP-009** · scan budget accounting | [`1249838` → `1dc32e1`](https://github.com/ShyCamellia/kernel_common_5.10/compare/124983871d2e...1dc32e160485) | [Actions #50746857175](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50746857175) | 用户确认开机（其后切换 LZ4K 时已复现 ZRAM reset） | 暂留 Next |
| **EXP-008** · SMT idle search | [`1ead258` → `1249838`](https://github.com/ShyCamellia/kernel_common_5.10/compare/1ead25894d11...124983871d2e) | [构建成功 #50742891916](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50742891916) | 待测 | 暂留 Next |
| **EXP-007** · idle scan EMA | [`1ead258` → `fb28903`](https://github.com/ShyCamellia/kernel_common_5.10/compare/1ead25894d11...fb2890331caa) | [构建成功 #50726710760](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50726710760) | 已开机，后缀 `gfb2890331caa` | 调度效果待测 |
| **EXP-006** · PSI 时钟采样 | [`0a7a0d4` → `1dc41c8`](https://github.com/ShyCamellia/kernel_common_5.10/compare/0a7a0d49be68...1dc41c83d19c) | [构建成功 #50669510326](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50669510326) | 已开机，`/proc/pressure/{cpu,memory,io}` 均正常更新 | 性能待测 |
| **EXP-005** · 唤醒选核 | [`e2a4bcf` → `0a7a0d4`](https://github.com/ShyCamellia/kernel_common_5.10/compare/e2a4bcf15b93...0a7a0d49be68) | [Actions #50591824874](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50591824874) | 开机成功，核对 `g0a7a0d49be68`、`menu`、`Y` | 性能待测 |
| **EXP-004** · MENU | [`0df9a69` → `e2a4bcf`](https://github.com/ShyCamellia/kernel_common_5.10/compare/0df9a695a0e5...e2a4bcf15b93) | [Actions #50589872996](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50589872996) | 已开机，核对 `ge2a4bcf15b93`、`menu` | 能效待测 |
| **EXP-003** · EAS | [`20650e2` → `0df9a69`](https://github.com/ShyCamellia/kernel_common_5.10/compare/20650e2eb8eb...0df9a695a0e5) | [Actions #50587863247](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50587863247) | 开机成功，已核对 `g0df9a695a0e5` | 性能待测 |
| **EXP-002** · UTIL_EST | [`2fbbb15` → `20650e2`](https://github.com/ShyCamellia/kernel_common_5.10/compare/2fbbb1548eb9...20650e2eb8eb) | [Actions #50583399091](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50583399091) | 开机正常，已核对 `g20650e2eb8eb` | 性能待测 |
| **EXP-001** · 能效工作队列 | [`67bde7e` → `2fbbb15`](https://github.com/ShyCamellia/kernel_common_5.10/compare/67bde7e910b1...2fbbb1548eb9) | [构建成功 #50580459303](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50580459303) | 开机成功，开关 `Y` | 能效待测 |
| **EXP-000** · 构建基线 | [`ef9bfbc` → `67bde7e`](https://github.com/ShyCamellia/kernel_common_5.10/compare/ef9bfbcaca6a...67bde7e910b1) | [构建成功 #50529206285](https://github.com/ShyCamellia/kernel_common_5.10/actions/runs/50529206285) | 用户确认开机，测试后已回退 | 仅作对照 |

<details open>
<summary><strong>EXP-010 · SIS_UTIL：基于 LLC 利用率的空闲 CPU 搜索预算</strong></summary>

- [7e5e5c6](https://github.com/ShyCamellia/kernel_common_5.10/commit/7e5e5c6) · 在 Android vendor-reserved 数据之后追加 per-LLC hint，按拓扑容量初始化 scan budget。
- [a84a54a](https://github.com/ShyCamellia/kernel_common_5.10/commit/a84a54a) · 加入 `SIS_UTIL`。常规周期 LLC 负载均衡将各 sched group 的 `group_util` 求和，按上游二次预算公式更新 `nr_idle_scan`；`select_idle_cpu()` 在 hint 可用时用它限制 wakeup 扫描，hint 不可用时仍走原有 `SIS_PROP`。
- **刻意不同于上游默认**：Next 实验版默认打开；从最初到过载经 1,056,768 组模型验证，预算单调且范围是 0 到 LLC CPU 数。`nr_idle_scan` 放在 vendor reserve 后，不覆盖 OPlus Hook 字段。尚未并入新的 `select_idle_capacity()` hook：当前 hook 中存在 utilization 的候选选择，后续按真机 LLC/SMT/Hook 路径决定是否需要。
- **测试重点**：确认内核后缀与本次 SHA 相符；低负载看桌面手感、游戏帧时间和迁核；高负载看调度延迟及卡顿。参考上游记录的限制：启发式预算可能漏掉偏斜负载下的空闲核，忙负载下可能减少扫描但增加误选/抢占；不会预设它一定省电或提速。
- **安全基线**：实验前 ZRAM 已由用户切回 LZ4、10 GiB，swap 已启用；本实验只触及 scheduler，没有更改任何 ZRAM、swap 或 reserve 分区代码。

</details>

<details>
<summary><strong>EXP-009 · 预算截断的空闲扫描纳入成本统计</strong></summary>

- [1dc32e1](https://github.com/ShyCamellia/kernel_common_5.10/commit/1dc32e16048555f0906599271fce36c1edfb54b6) · 当 SIS_PROP 搜索预算耗尽时，不再提前 return；将本次扫描记为失败（`cpu = -1`），统一经过实际耗时测量及 `avg_scan_cost` 更新。扫描次数预算不变。
- 这是 EXP-007 EMA 与 EXP-008 选核的直接配套：高负载下失败搜索变慢，历史成本现也会反映出来。未调整 `SIS_AVG_CPU` 默认值或异构选核策略。
- **验证**：对 1,097,724 组预算、掩码和空闲状态组合检查退出边界；与 EXP-008 的 SMT 补丁同一测试构建。

</details>

<details>
<summary><strong>EXP-008 · SMT 空闲搜索跳过已检查的目标 CPU</strong></summary>

- [1249838](https://github.com/ShyCamellia/kernel_common_5.10/commit/124983871d2ee08a5ff4a02d0321187d7bb2f4f7) · 参考 [b9bae70440d21e106fbc098803b5a190df65f2e0](https://github.com/torvalds/linux/commit/b9bae70440d21e106fbc098803b5a190df65f2e0)。目标逻辑 CPU 在本函数前已查过，SMT fallback 仅看兄弟线程；不改优先级与其他 CPU 扫描。
- **模型**：16,384 组 SMT 掩码、任务亲和和空闲组合确认候选集合等价于“原集合减去目标”。CPU 无 SMT 或 sibling 仅自身时无候选变化。不要把它描述成必然的吞吐/能耗提升。
- **验证条件**：Ace 2V 若 SMT 未启用，此补丁在运行时无效；先核对 CPU topology 的 `thread_siblings_list` 和实际 SMT 状态。高负载可对比唤醒扫描时长及 P99 帧时间。工作树内另有未提交的 idle scan 起点改动，未纳入此构建。

</details>

<details>
<summary><strong>EXP-007 · 校正空闲扫描成本的有符号 EMA</strong></summary>

- [fb28903](https://github.com/ShyCamellia/kernel_common_5.10/commit/fb2890331caa0f9f0cddec0cd89851c7e4d8d9b7) · 对齐 `select_idle_cpu()` 的 `avg_scan_cost` 与 runqueue `avg_idle` 的 EMA 更新方式。负差值用带符号除法，避免 `>> 3` 对负数的实现定义取整让 `SIS_AVG_CPU` 的比较阈值有偏差。不新增共享结构、静态开关或扫描上限。
- **验证**：对 40,401 组平均值/样本验证负差值至多相差 1 个单位，非负差值一致；当前 `SIS_AVG_CPU=false`、`SIS_PROP=true`，故不能预期即时改变选核结果，需通过工作负载确认扫描成本更稳定。
- **验收**：以 PSI 版为对照，固定模块和 LZ4；比较高并发下唤醒延迟、调度迁移及游戏 P99。若调度扫描成本没有可观察作用且无性能改善，保留为正确性修复但不宣称省电或提速。

</details>

<details>
<summary><strong>EXP-006 · PSI 状态更新复用单次时钟采样</strong></summary>

- [1dc41c8](https://github.com/ShyCamellia/kernel_common_5.10/commit/1dc41c83d19cf33836e0ffbc08c92b10ef858787) · 将 `cpu_clock()` 采样移到 `psi_task_change()`、`psi_task_switch()` 和 `psi_memstall_tick()` 的入口，一次任务状态变化只读一次时钟，再传给该任务所属的所有 PSI 组（系统组及各父 cgroup）。参考 [570c8efd5eb7](https://github.com/torvalds/linux/commit/570c8efd5eb7) 的共享时间戳思路，但未搬入其新增的 seqcount 结构。
- **不改语义**：每个 `psi_group_cpu` 仍按自身 `state_start` 累计状态时间，seqcount 读写协议不变；空闲到空闲切换不额外读取时钟。
- **验收**：以 EXP-005 为对照，固定环境与模块。对比高频应用切换、游戏和后台负载时的调度/PSI 开销与流畅度；同时确认 `/proc/pressure/{cpu,memory,io}` 数值持续正常更新、无停滞或异常抖动。

</details>

<details>
<summary><strong>EXP-005 · 减少唤醒选核的重复读取</strong></summary>

- [0a7a0d4](https://github.com/ShyCamellia/kernel_common_5.10/commit/0a7a0d49be6882932410349d60e0f0472885f028) · 非对称空闲搜索复用本次唤醒的任务利用率和 UClamp 快照。先检查最近使用 CPU 的亲和性；仅在空闲但不满足容量要求时读取回退容量。不修改大小核偏好。
- **验证范围**：固定输入的四核模型对照了候选顺序、亲和性、相同容量及无合适核心的回退。模型不覆盖并发变更，且厂商或 EAS 先选定核心时不会走本路径。
- **验收**：以 EXP-004 为对照，固定模块和 LZ4，比较后台负载下滑动、应用切换和游戏 P99。用 Perfetto 对比唤醒到运行的等待和迁核次数，注意前后台切换时钳制变化。

</details>

<details>
<summary><strong>EXP-004 · MENU 计时器边界与短空闲预测</strong></summary>

- `648b378` · 在转换为无符号时间之前，将已过期的定时器间隔归零；同时处理含节拍的负时间差。
- `e2a4bcf` · 参考 [80606f4eb8d7](https://github.com/torvalds/linux/commit/80606f4eb8d7) 和 [e57c2bf2e89d](https://github.com/torvalds/linux/commit/e57c2bf2e89d)。节拍已停、预测不足一个节拍时，只有下一定时器超过两个节拍才用它覆盖预测。保留 5.10 的每次定时器查询、I/O 等待及延迟限制。
- **验收**：EXP-003 上实测 `menu`、`HZ=250`、工作队列开关 `Y`、LZ4。两节拍对应 8 ms，不是固定休眠时长。对比短滑动后首帧、连续熄屏唤醒、音乐播放、等时轻载的各状态驻留及功耗。留意浅睡增加或唤醒变慢。

</details>

<details>
<summary><strong>EXP-003 · EAS 忙时估算与能耗差值保护</strong></summary>

- `fde0cd2` · 适配 [0372e1cf70c2](https://github.com/torvalds/linux/commit/0372e1cf70c2)，在 UTIL_EST 开启时分别估算目标 CPU 忙时和频率需求。频率仍按入队后负载预测。
- `0df9a69` · 适配 [619e090c8e40](https://github.com/torvalds/linux/commit/619e090c8e40)，若两次采样不一致导致能耗增量为负，在无符号减法前退出。亲和性允许则保留原 CPU，否则走常规选核。
- **验收**：以 EXP-002 为对照，固定 LZ4、模块和环境；对比多任务滑动、唤醒等待、跨集群迁移、游戏 P99 和温升。留意额外取样成本。厂商选核 hook 可能提前返回，EAS 已开启不等于通用路径一定被调用。

</details>

<details>
<summary><strong>EXP-002 · 区分 CPU 争用与真实负载下降</strong></summary>

- `97c43fe` · 适配 [Vincent Guittot 的争用保护](https://github.com/torvalds/linux/commit/50181c0cff31281b9f1071575ffba8a102375ece)。可运行时间显著高于实际执行时间时，不降低任务利用率均值。
- `20650e2` · 适配 [Pierre Gondois 的衰减修复](https://github.com/torvalds/linux/commit/f2d650618bc721760199ae0133c73ec32c63817e)。没有明显争用时，即使样本高于当前核心容量也允许均值回落。保留 5.10 关闭 FASTUP 时的上升保护及 Android hook。
- **对照**：保留 EXP-001 工作队列策略。固定镜像处理方式、模块和 ZRAM，比较后台负载下的滑动、游戏后十分钟 P99、温升及退游戏后的功耗。注意争用时估算持续偏高，或回落过快引发掉帧。厂商 hook 可能绕过通用路径；未实测前不宣称收益。

</details>

<details>
<summary><strong>EXP-001 · 减少后台工作对空闲 CPU 的干扰</strong></summary>

- [87b2dac](https://github.com/ShyCamellia/kernel_common_5.10/commit/87b2dac) · 打开 `CONFIG_WQ_POWER_EFFICIENT_DEFAULT`，允许标有 `WQ_POWER_EFFICIENT` 的队列使用非绑定 worker。可能降低缓存局部性；不改调频、空闲策略或温控。
- [2fbbb15](https://github.com/ShyCamellia/kernel_common_5.10/commit/2fbbb15) · 只读采样增加工作队列开关和各 CPU 空闲状态的进入次数、驻留微秒数。
- **实测**：`5.10.276-o-g2fbbb1548eb9`，`/sys/module/workqueue/parameters/power_efficient` 为 `Y`，调频 `sugov_ext`，空闲策略 `menu`。ZRAM 当前 `lz4`，与 5.10.236 的 `lz4k` 不同，原因未定。上次看到 5.10.236 是测试后主动回退，并非启动失败。
- **验收**：用新版脚本在两版分别采样，对比同一 CPU 同一状态在等长轻载窗口的计数增量。进入次数不是系统唤醒次数；另测断 USB 待机耗电、息屏唤醒和游戏 P99 帧时间。出现明显回退则恢复已验证镜像。

</details>

<details>
<summary><strong>EXP-000 · 建立可追溯的对照包</strong></summary>

- [94527e2](https://github.com/ShyCamellia/kernel_common_5.10/commit/94527e2) · 新增[只读采样脚本](tools/shiyi/snapshot.sh)，记录 CPU 策略、ZRAM、I/O、PSI 和回收计数。
- [9b1f1a7](https://github.com/ShyCamellia/kernel_common_5.10/commit/9b1f1a7) · 增加 [A/B 测试规范](Documentation/shiyi/baseline.md)，区分启动验证与性能验收。
- [67bde7e](https://github.com/ShyCamellia/kernel_common_5.10/commit/67bde7e) · Next 自动打包 AK3，按提交归档生效配置、镜像校验值与编译器信息。
- **未改内核运行逻辑。** 原机 5.10.236 采样：三组 CPU 均为 `sugov_ext`，空闲策略 `menu`，ZRAM `lz4k`，sda–sdc `mq-deadline`。这些不是新包实测结果。

</details>

每轮追加编号、对照与候选 SHA、改动、构建链接、启动与功能结果、性能证据和取舍。失败记录保留，修正版用 `-r2` 等后缀关联原实验。

## 开发路线

**一次测试一个完整特性或一组紧密相关的补丁。** 提交独立可撤销，合并推送生成一个 AK3；基础功能通过后再叠加，实测有收益再进入日用线。

| 编号 | 候选方向（未合入） | 重点验证 |
| :--- | :--- | :--- |
| EXP-001 | Workqueue 能效与空闲唤醒 | 等时待机耗电、唤醒次数、交互延迟 |
| EXP-002 | PELT / UTIL_EST 争用与衰减（暂不改 EAS 选核） | 唤醒等待、迁核、游戏后十分钟 P99 帧时间 |
| EXP-003 | EAS 能耗计算与差值保护 | 选核、迁移、温升 |
| EXP-004 | MENU 空闲预测 | 驻留时间、唤醒延迟 |
| EXP-005 | 唤醒选核 | 跨集群迁移、就绪等待 |
| EXP-006 | PSI 单次时钟采样与统计开销 | 切换开销、PSI 输出连续性 |
| EXP-008 | SMT 空闲 sibling 重复扫描 | 扫描耗时、P99 帧时间（需确认 SMT 生效） |
| EXP-009 | UClamp 与调度频率协同 | 频率响应、上限遵守情况 |
| EXP-010 | Direct Reclaim 与内存回收 | 分配延迟、内存 PSI |
| EXP-010 | Binder IPC | 事务延迟、界面漏帧 |
| EXP-011–012 | 块层、预读与 F2FS | 前台响应、数据一致性 |
| EXP-013–015 | ARM64、RCU 基础路径、LLVM（分轮） | 兼容性、能效、性能 |

**SIS_UTIL 实验起点**：Scene 复现后用户已手动切回 LZ4。开始此实验前，本机只读确认 LZ4 选中、zram0 容量 10 GiB、initstate 为初始化值、/proc/swaps 有效，MemAvailable 约 5.64 GiB。不得把无 swap 的故障现场用于评估调度器。

UClamp 评估：5.10.276 ACK 已包含主要上游修正（`util_fits_cpu()`、`task_fits_cpu()` 复用适配判断、任务组限制与 rq 聚合逻辑），暂不强推新的 UClamp 改动，改为 EXP-006 的 PSI 路径优化。

## 项目概览

[上游维护](https://github.com/ShyCamellia/kernel_common_5.10/tree/android12-5.10-lts) → [日用优化](https://github.com/ShyCamellia/kernel_common_5.10/tree/EXP/Ace2V) → [Next 实验](https://github.com/ShyCamellia/kernel_common_5.10/tree/EXP/Ace2V-Next)。只挑选验收通过的改动回到日用线。

主要实测设备为 **OnePlus Ace 2V · MT6983 · ColorOS 17**。不按测试机内存容量、核心编号或频率表写死策略。

本仓库基于 [AOSP Android Common Kernel](https://android.googlesource.com/kernel/common/+/refs/heads/android12-5.10-lts)，保留 OPlus 适配。GitHub 直接上游为 [wswzgdg/kernel_common_5.10](https://github.com/wswzgdg/kernel_common_5.10)。

| 项目 | 配置 |
| :--- | :--- |
| 构建参考设备 | OnePlus Ace 2 · `PHK110` · `SM8475` |
| 默认分支 | [`android12-5.10-lts`](https://github.com/ShyCamellia/kernel_common_5.10/tree/android12-5.10-lts) |
| 内核版本 | 以 [Makefile](Makefile) 为准 |
| 构建配置 | ARM64 · Clang 12 · [`gki_defconfig`](arch/arm64/configs/gki_defconfig) |

## 构建与产物

[`build-platform`](.github/workflows/build-platform.yml) 同步 Ace 2 平台清单，再使用所选分支上触发运行的提交作为 `kernel_platform/common` 构建内核。

Next 的测试推送自动构建 `ak3`；仅更新实验记录时用 `[skip ci]` 跳过重复构建。请按实验表中的提交号匹配 `AK3-…-<SHA>`，不要只看最新提交。`shiyi-baseline-<SHA>` 是分析资料，**不是刷机包**。

1. 如需手动构建，前往 [GitHub Actions](https://github.com/ShyCamellia/kernel_common_5.10/actions/workflows/build-platform.yml)，点击 **Run workflow**，选择分支和 `artifact`。
2. 构建成功后，打开该次运行的详情页，在 **Artifacts** 下载产物。

| `artifact` | 产物 |
| :--- | :--- |
| `ak3`（默认） | 包含 `Image` 的 AnyKernel3 产物 |
| `kernel-image` | `Image`、`vmlinux`、`System.map` |
| `both` | 一次编译，同时上传上述两种产物 |

> [!NOTE]
> CI 覆盖镜像编译和打包，真机启动、厂商模块兼容性及设备树需要单独验证。

### 刷入兼容性

AnyKernel3 产物可在采用相同内核基线、且厂商模块 ABI/KMI 与启动布局兼容的 OPPO、一加和真我设备之间通刷。Ace 2 是当前构建使用的参考设备。

> [!WARNING]
> AnyKernel3 产物当前关闭了机型检查。刷入前请按目标固件核对内核分支与 KMI 代次、厂商模块兼容性及启动分区布局。仅凭 `5.10` 版本号无法确定兼容性。

### 同步 AOSP

维护者可从默认分支手动运行 [`sync-aosp`](.github/workflows/sync-aosp.yml)。有新的 AOSP 提交且合并成功时，工作流会创建 `sync/aosp-<运行 ID>-<尝试次数>` 分支，并在运行摘要中提供评审链接。遇到冲突时，摘要会列出冲突文件，流程随即停止。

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
