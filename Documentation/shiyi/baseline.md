# ShiYi：实验线对照测试

起点 `ef9bfbcaca6a`（5.10.276）。`EXP/Ace2V` 是日用对照，
`EXP/Ace2V-Next` 每轮只测试一个变量。ColorOS 17 原机 5.10.236
只作为第三组参考，不把跨版本差异算作单个补丁收益。

1. 分别构建对照与候选，记录工具链、固件、厂商模块和构建输入。
   有 `shiyi-baseline-<SHA>` 时，比较 `kernel.config`、release 和编译器；
   `SHA256SUMS` 路径相对内核构建目录，`kernel.config` 对应 `.config`。
   镜像校验不是 KMI 检查；另核对导出符号、CRC、模块加载及启动布局。
2. 确保能恢复原镜像。先验证重启、相机录像、人脸、指纹、联网、充电和休眠唤醒。
   出现异常立即停止，不合入日用线。
3. 在电脑仓库根目录，用同一次开机的两次快照包围固定场景：

   ```sh
   adb shell sh < tools/shiyi/snapshot.sh > before.txt
   # 固定亮度、刷新率、环境温度、起始电量及充电状态，重复相同操作
   adb shell sh < tools/shiyi/snapshot.sh > after.txt
   ```

   脚本不提权；缺项或 unavailable 不作零值。若 uptime 回退、计数器重置或
   样本跨重启，丢弃该组。PSI `some total` 增量除以经过微秒数得阻塞时间占比；
   vmstat 计数增量按秒归一化。ZRAM `mm_stat` 是状态量，不是累计流量。
4. 交替 A/B 各至少三轮：固定列表滑动、应用切换、同场景游戏 30 分钟。
   另用 Perfetto FrameTimeline 看 P99 帧时间、漏帧率和后十分钟表现；
   不用 PSI 推算帧率。待机单独断开 USB、等时离线测电量与唤醒。
   保存每轮原始数据、温度和中位数，收益小于轮间波动则暂不合入。

## 第一轮定位

- `select_task_rq_fair` 和 `find_energy_efficient_cpu` 存在 Android 选核 hook；
  先跟踪唤醒到运行的等待和迁核，再判断是否需要改通用选核。
- `cpufreq_schedutil.c` 有 `trace_android_vh_map_util_freq`，先核实每个 policy
  的 governor；启用 schedutil 也不代表频率完全由通用实现决定。
- `mm/vmscan.c` 调用 `trace_android_vh_tune_swappiness`。先对照内存 PSI、
  直接扫描与换入量，不按物理内存大小写死 swappiness。
