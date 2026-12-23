# Perf7 Common-only 候选审计

审计基线：`EXP/Ace2V` / Build1 开机版本 `5.10.276-o-gdc52a5ff1299`。

## 当前结论

本轮不直接改 ZRAM、HybridSwap、OPlus/MTK 模块或运行时参数。Root 画像显示设备的 `oplus_bsp_hybridswap_zram`、`oplus_bsp_zsmalloc`、`oplus_bsp_zram_opt`、`oplus_bsp_kswapd_opt`、`oplus_bsp_uxmem_opt` 和 `cpufreq_sugov_ext` 正在运行；这些功能不属于可单独替换的 Common-only 范围。

## 候选矩阵

| 候选 | 判断 | 原因 |
|---|---|---|
| `mm/readahead.c` 重新设计窗口 | 暂缓 | 当前树已有 Android/OPlus `android_vh_ra_tuning_max_page` hook，并且 Perf6 已有缓存命中快速路径；盲目调整会改变 F2FS/EROFS 读放大。 |
| `mm/readahead.c` 只读路径微优化 | 暂缓 | `read_pages()` 涉及 `CONFIG_CONT_PTE_HUGEPAGE`、厂商统计 hook 和多个 AOps 入口；需要基准测试后再做。 |
| F2FS checkpoint/GC 补丁 | 暂缓 | Android Common 版本补丁上下文与当前 5.10.276/OPlus 树不匹配，`git apply --check` 失败；不能手工拼接猜测。 |
| F2FS 目录/Extent Cache | 暂缓 | Perf4 已修改相邻热路径；需先做重复收益审计和真实目录/应用启动基准。 |
| EROFS 解压路径 | 暂缓 | 当前树已有 LZ4/零填充相关 Perf4 改动；该路径对系统分区启动和内存生命周期敏感。 |
| Common 内存回收 | 下一优先 | 可避开厂商 HybridSwap 模块，围绕无效空列表、批量释放和 reclaim 统计做小补丁。 |
| Binder/Futex | 下一优先 | 适合独立小批次，不能与厂商调度或模块 ABI 混合。 |

## 已核对的上游资料

- Android Common 的 F2FS `skip GC if possible when checkpoint disabling` 补丁在当前树上无法直接应用，已保留为“待适配”而不是硬合入。
- Android Common 的 readahead tuning hook 已经存在于当前树：`android_vh_ra_tuning_max_page`。设备模块可能通过它调整最大预读窗口。
- 上游文献显示 readahead 变更可能造成 SquashFS/压缩文件系统性能回归，因此 Perf7 不采用全局固定预读窗口。
- 进一步核对发现，当前 `fs/f2fs/super.c:f2fs_disable_checkpoint()` 已包含该补丁的核心逻辑：先调用 `f2fs_get_unusable_blocks()` / `f2fs_disable_cp_again()`，满足条件时跳过 GC。因此不能把它再次计入 Perf7 收益。

## 本轮决定

本轮**不强行提交内核代码**。可直接应用的 F2FS 补丁已经存在，readahead 和 reclaim 热路径也已有专门改动；再添加一个没有基准数据的条件判断，只会增加回归面而不会提高质量。Perf7 下一批转向有独立观测指标的 Common-only Binder/Futex 或内存分配路径，并保持单个主题、单个可回退提交。

## 首个代码候选：swap-in CMA

在完成上述审计后，本分支加入了一个独立的两行实验：`mm/memory.c` 的 swap-in 分配和 swap-in readahead 都增加 `__GFP_CMA`。该改动来自 Android Common 的同类补丁，目标是设备内存压力下仍允许从 CMA 区域取得可移动 swap-in 页面；它不改 ZRAM 算法、HybridSwap 模块、启动脚本或 KMI 接口。

该改动仅存在于 `EXP/Ace2V-Perf7`，已通过 checkpatch、7 项离线构建测试、发布检查和工作流静态检查。必须完成 Actions 编译、真机开机以及前后 `perf7-benchmark.sh` 对照后，才可能合入 `EXP/Ace2V`。如果出现开机、内存压力、图形或长期稳定性回归，直接丢弃该单独提交。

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
