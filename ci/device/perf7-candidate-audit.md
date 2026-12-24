# Perf7 Common-only 候选审计

源码基线：`EXP/Ace2V` 的 `7c76338fa`。设备基线：Build1 开机版本 `5.10.276-o-gdc52a5ff1299`。

## 当前结论

本轮不直接改 ZRAM、HybridSwap、OPlus/MTK 模块或运行时参数。Root 画像显示设备的 `oplus_bsp_hybridswap_zram`、`oplus_bsp_zsmalloc`、`oplus_bsp_zram_opt`、`oplus_bsp_kswapd_opt`、`oplus_bsp_uxmem_opt` 和 `cpufreq_sugov_ext` 正在运行；这些功能不属于可单独替换的 Common-only 范围。

## 候选矩阵

| 候选 | 判断 | 原因 |
|---|---|---|
| `mm/readahead.c` 重新设计窗口 | 暂缓 | 当前树已有 Android/OPlus `android_vh_ra_tuning_max_page` hook，并且 Perf6 已有缓存命中快速路径；盲目调整会改变 F2FS/EROFS 读放大。 |
| `mm/readahead.c` 只读路径微优化 | 暂缓 | `read_pages()` 涉及 `CONFIG_CONT_PTE_HUGEPAGE`、厂商统计 hook 和多个 AOps 入口；需要基准测试后再做。 |
| F2FS checkpoint/GC 补丁 | 已有 | 当前 `f2fs_disable_checkpoint()` 已先检查 unusable，再决定是否跳过 GC。 |
| F2FS 目录/Extent Cache | 暂缓 | Perf4 已修改相邻热路径；需先做重复收益审计和真实目录/应用启动基准。 |
| EROFS 解压路径 | 暂缓 | 当前树已有 LZ4/零填充相关 Perf4 改动；该路径对系统分区启动和内存生命周期敏感。 |
| Common 内存回收 | 下一优先 | 可避开厂商 HybridSwap 模块，围绕无效空列表、批量释放和 reclaim 统计做小补丁。 |
| Binder/Futex | 下一优先 | 适合独立小批次，不能与厂商调度或模块 ABI 混合。 |

## 已核对的上游资料

- [Android Common F2FS checkpoint 改动](https://android.googlesource.com/kernel/common/+/987d4745ed78ca0f958513bab62fa9de303f2676) 不是本轮新收益。
- Android Common 的 readahead tuning hook 已经存在于当前树：`android_vh_ra_tuning_max_page`。设备模块可能通过它调整最大预读窗口。
- 上游文献显示 readahead 变更可能造成 SquashFS/压缩文件系统性能回归，因此 Perf7 不采用全局固定预读窗口。
- 进一步核对发现，当前 `fs/f2fs/super.c:f2fs_disable_checkpoint()` 已包含该补丁的核心逻辑：先调用 `f2fs_get_unusable_blocks()` / `f2fs_disable_cp_again()`，满足条件时跳过 GC。因此不能把它再次计入 Perf7 收益。

## 当前 I/O 批次（待真机验证）

- `fbc8041c1`：参考 [Linux 222bc257a151](https://github.com/torvalds/linux/commit/222bc257a151cc1b01d926199a0d5a7ba61d2e53)。仅在页已就绪、写入完全位于文件内、非整页、非内联、非压缩、非原子且不在 verity 构建期间，才提前查 extent。命中时省去 inode 节点页获取和释放；未命中仍走 dnode 查询和空洞预留，不重复查同一次 extent。
- `59f528e48`：块层 plug/list 合并扫描先判相邻性。非相邻的普通请求可以跳过完整兼容性检查；多段 discard 仍走原判定，带完整性标志的请求保留原顺序，防止改变完整性段计数。能合并的请求仍需经过原有检查。
- `python3 -B ci/test_perf7.py -v` 直接提取当前 C 函数，替换外部依赖后执行 1,024 组 F2FS 和 2,048 组块层条件组合，并验证采样 CSV。只测分支与调用约束，不覆盖真实并发、断电、文件系统损坏或驱动交互。
- `python3 -B ci/device/perf7-overwrite.py` 只操作自己的 1 MiB 临时文件，先预热，每档 9 轮 × 2048 次，按每轮每次耗时取中位数。每轮同步与整文件读回在计时以外。Build1 的 5 次中位数（ns/次）：64 B = 2371, 2214, 2209, 2327, 2245；256 B = 1551, 1425, 1967, 1631, 1629。中位数分别 2245 和 1629。包含用户态及 proot 开销，并非磁盘延迟或整机提速。候选版请在同一环境复测至少 5 次；结果波动内不宣称收益。
- 最少还要验证相机录像、多任务切换、安装与解压、休眠唤醒、文件复制校验和异常日志。遇到数据校验错误、文件系统错误、重启等立即停测，保留 Build1 回退；禁止仅凭编译通过合入。

### 同机复测（不是刷机脚本）

在 DSH Go 的 Ubuntu 仓库根目录执行。用 Actions 实际编译的 SHA，而非后来只改文档或验证工具的分支头。脚本先匹配 `uname -r` 的 Git 后缀和 F2FS/4 KiB 环境，不匹配时不运行写入测试；版本串不能代替镜像校验。只操作自己的临时文件，不操作块设备或用户文件。

```sh
# Build1 对照
python3 -B ci/device/perf7-check.py dc52a5ff1299 --measure
# Perf7 I/O 候选，Actions 51471354471
python3 -B ci/device/perf7-check.py 9b0c62ea510a --measure
```

去掉 `--measure` 仅做读回验证。10 个场景包含小文件、扩展、跨页、整页、刚好写到 EOF、跨 EOF、稀疏文件、填洞、截断再扩展及 4 线程同页不重叠覆写。每步 `fsync` 后检查长度和内容，并在 `POSIX_FADV_DONTNEED` 后再次读回；该提示不保证冷缓存，也不能代替断电或长期压力测试。

Build1 第二组基线：10/10 读回通过。64 B 各轮中位数 1436、1698、3589、2025、2809 ns，组中位数 2025 ns；256 B 为 3349、4206、2035、2686、2615 ns，组中位数 2686 ns。同版两组波动明显，不能挑较慢的一组当对照；本测试也不能单独归因到块层。若差异不清楚，应保留主线并分别测试单项候选。

## 已隔离：swap-in CMA

`4ac729f33` 来源：[Martin Liu / Android Common ac26e9c7](https://android.googlesource.com/kernel/common/+/ac26e9c7b8097d27ee32795957deb7543edd6e35)。原问题是普通可用内存紧张但 CMA 空闲很多。当地采样 CmaTotal 118784 KiB，CmaFree 曾为 0，短采样为 196、0 KiB；这些快照不能代表所有使用场景。本树 `__rmqueue_pcplist()` 可能优先探测空 CMA 队列，补充时 `rmqueue_bulk()` 还会获取 zone 锁。未有收益证据，`6c1804576` 已撤销，`ace2v/experiment/Perf7-CMA` 保留原实验，不属于本次 I/O 验证包。

## Binder/Futex 复核

- 当前 Binder allocator 已使用 `kvcalloc()` 分配页指针数组，不能重复移植 Android Common 的同名 OOM 补丁。
- 当前分支已包含 Binder 请求大小预计算、空闲大小复用、缓存页单遍处理等 Perf1/2 改动。
- Android Common 后续的 `binder_alloc` mutex→spinlock 改动属于高争用锁语义变化；当前手机加载 OPlus Binder/调度模块，且该改动影响睡眠、页回收和 vendor hook 的交互。本轮不在没有 Binder benchmark 和真机回退包的情况下移植。
- Futex 当前已包含延迟初始化 wake queue；继续改 wait/wake 锁路径需要 trace 对照，暂不堆叠微优化。

## 下一批实施标准

下一批只接受满足以下条件的 Common-only 改动：

1. 不改变 KMI、厂商模块目录和启动参数。
2. 能在 5.10.276 当前源码上干净应用并通过 `checkpatch`。
3. 有明确热路径和可解释的收益，不是重复 Perf1–6 的微优化。
4. 能用静态测试或构建期断言验证，且单独可回退。
5. 先在 Perf7 分支构建、开机和做针对性实测，再合入 `EXP/Ace2V`。
