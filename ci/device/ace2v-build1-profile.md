# Ace 2V Build1 Root 运行画像

采集方式：DSH Go 原生 Root，只读查询。采集时内核为 `5.10.276-o-gdc52a5ff1299`，与 Build1 开机标签 `ace2v/boot/Build1` 对应。

## ZRAM / HybridSwap

- `/sys/block/zram0/comp_algorithm`: `lzo lzo-rle [lz4] zstd zstdn lz4k`
- 当前算法：`lz4`；LZ4K 已注册且可见，但未选中。
- disksize：10,200,547,328 bytes（约 9.50 GiB）。
- swap：`/dev/block/zram0`，约 9.50 GiB，优先级 32758。
- `backing_dev=/dev/block/loop46`，存在 HybridSwap backing device。
- `hybridswap_enable`: `hybridswap enable reclaim_in enable swapd enable`。
- `hybridswap_core_enable`: `hybridswap enable reclaim_in enable`。
- `hybridswap_loop_device=/dev/block/loop46`。
- HybridSwap meminfo：ZST 8,912,896 KiB；ZSU_C 约 0.69–0.72 GiB；ZSU_O 约 2.20–2.29 GiB。
- `zram_chp_stored_pages=0`、`zram_chp_stored_size=0`：本次采样没有 CHP 已存页面证据；不能仅凭此排除 CHP 配置或其他时刻的使用。
- `hybridswap_report`: `fail_record_num: 0`。
- `hybridswap_stat_snap`: fault_cnt 约 1.86M；当前 reclaimin/batchout 均为 0；`zram_stored_pages` 约 2.2 GiB，`zram_stored_size` 约 0.69–0.72 GiB。

## 启动策略证据

`/vendor/etc/init/hw/init.mt6983.rc` 明确写入：

```text
write /sys/block/zram0/comp_algorithm lz4
write /proc/sys/vm/swappiness 100
write /sys/kernel/mm/swap/vma_ra_enabled false
```

`/vendor/bin/swap_enable.sh` 也明确使用 `lz4`，并在 OPlus ZRAM Opt/HybridSwap 启用时设置相关 swappiness 参数。当前 LZ4 是启动策略的直接结果，不是算法缺失的结果。

## 厂商模块

已加载并在 `/vendor_dlkm/lib/modules` 找到对应文件：

- `oplus_bsp_hybridswap_zram.ko`
- `oplus_bsp_zsmalloc.ko`
- `oplus_bsp_zram_opt.ko`
- `oplus_bsp_kswapd_opt.ko`
- `oplus_bsp_uxmem_opt.ko`
- `oplus_bsp_qos_sched.ko`
- `oplus_bsp_sched_assist.ko`
- `oplus_bsp_task_cpustats.ko`
- `oplus_bsp_task_sched.ko`
- `oplus_schedinfo.ko`
- `cpufreq_sugov_ext.ko`
- `fpsgo.ko` / `mtk_fpsgo.ko`

关键运行参数：

- `oplus_bsp_zram_opt`: `vm_swappiness=160`、`direct_vm_swappiness=60`、`hybridswapd_swappiness=200`。
- `oplus_bsp_uxmem_opt`: `enable=Y`。
- `oplus_bsp_sched_assist`: `boost_kill=1`、`locking_wakeup_preepmt_enable=1`。

模块字符串显示其原厂 `vermagic` 为 `5.10.236-android12-9-o-g3559d3436326`，编译器为 Android Clang 12.0.5；当前运行 Common Image 为 `5.10.276-o-gdc52a5ff1299`。模块能工作说明当前 KMI/模块加载链兼容，但**不代表源码版本完全相同，也不代表可以重编后直接替换**。

## 配置和调度

运行时 `/proc/config.gz` 关键结果：

- `CONFIG_OPLUS_SCHED_TUNE=y`
- `CONFIG_CONT_PTE_HUGEPAGE_64K_ZRAM=y`
- `CONFIG_ZSMALLOC` 未在 Common 配置中启用；实际由 `oplus_bsp_zsmalloc.ko` 提供。
- `CONFIG_CRYPTO_LZ4=y`
- `CONFIG_PSI=y`
- `CONFIG_F2FS_FS=y`
- `CONFIG_EROFS_FS=y`
- `CONFIG_WIREGUARD=y`
- `CONFIG_OPLUS_FEATURE_SCHED_ASSIST` 未在 Common 配置中启用；实际存在 `oplus_bsp_sched_assist.ko`。

CPU policy 0/4/7 均使用 `sugov_ext`。TCP 当前为 `cubic`，可用列表只有 `reno cubic`。`vm.swappiness=100`。本次 PSI：memory some avg10 约 0.05，IO some avg10 约 0.30，CPU some avg10 约 32.29；这些是采样瞬间数据，不能当作长期性能结论。

## 结论与路线

1. **不移植或强制默认启用 LZ4K。** 它已经注册，但启动脚本明确选择 LZ4；厂商 MT6983 HybridSwap ZRAM 还包含 CHP/大页相关的 LZ4K 保护，需先确认设备模式和版本。
2. **不修改 `/vendor` 启动脚本和运行参数。** 这些属于设备运行策略，不是当前 Common Image 的安全改动范围。
3. **不把 MT6983 `.ko` 直接放进当前构建。** 原厂模块 ABI/版本与当前 Image 存在版本差异，必须有匹配源码、模块构建和真机回退验证才可实验。
4. 下一步优先做 `Perf7` 的 Common-only 优化：内存回收/I/O/Page Cache/F2FS/EROFS，并把现有 OPlus 模块作为边界和运行时观测对象。
5. 另开 `Lab-MTK` 时只先做源码审计与模块构建可行性检查，不进入主线；首个候选是 HybridSwap/ZRAM 的配置和 KMI 对照，而不是改默认算法。
