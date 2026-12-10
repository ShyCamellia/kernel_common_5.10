# Compression backport provenance

This tree uses the Linux kernel adaptation of Zstandard, not a copy of the
userspace library. No default compressor or defconfig is changed.

## Zstandard 1.5.2

Source: https://github.com/torvalds/linux/tree/ffc253263a1375a65fa6c9f62a893e9767fbebfa/lib/zstd
(Linux v6.6). The complete lib/zstd directory and include/linux/zstd{,_lib,_errors}.h
are from that fixed commit. Relevant upstream commits:

- cf30f6a5f0c60ec98a637b836bef6915f602c6ab: kernel-specific API and caller migration.
- e0c1b49f5b674cca7b10549c53b3791d0bbc90a8: first generated kernel implementation update.
- 2aa14b1ab2c41a4fe41efae80d58bb77da91f19f: import kernel Zstd 1.5.2.
- 038505c41f0aad26ef101f4f7f6e111531c3914f: in-place decompression fix.
- 637a642f5ca5e850186bb64ac75ebb0f124b458d: mixed built-in/module object fix.

lib/Kconfig gains the upstream ZSTD_COMMON dependency. The initramfs/preboot
adapter lib/decompress_unzstd.c also comes from v6.6, including its single-source
preboot include list. Crypto, Btrfs, F2FS, pstore, Squashfs and Android IncFS use
the kernel wrapper API. F2FS vendor functionality is retained; only compression
API calls/types are adapted. Upstream per-file dual BSD/GPL notices remain.

## LZ4 compression core 1.10.0

Kernel port source:
https://github.com/dormancygrace/NanoKVM-OS/commit/735be4c694ab3d0da2f6bd59ace116e380591dd5
platform/kernel/0052-lz4-update-compressor-1.10.patch.

The port preserves seven kernel compressor entrypoints, public workspace size
and alignment using a private stream layout. It identifies upstream LZ4 1.10.0
commit ebb370c. lib/lz4/lz4_110.h retains its BSD-2-Clause attribution; its wrapper
is installed as lib/lz4/lz4_compress.c so the existing Kbuild interface remains.
The decoder and LZ4HC are deliberately the existing kernel implementations.
Therefore this is a **compressor-core** upgrade, not a claim that all LZ4 code is
1.10.0. Kernel callers must treat compression stream internals as private.
Two subsequent stream correctness fixes from the same kernel-port repository,
commit 56f979f2d3e8da21165111f0eca10309cb2888c2, are included: trim a dictionary
fully overlapped by input, and clamp negative saveDict sizes to zero. Its
additional compression-ratio tuning and zram-specific changes are not included.

The alternative KJ-Network/K-Nel-M1721 commit
 a049f5b4bd86e2779be6dc6fdd7bc43489feb149 was rejected because it removes LZ4HC
and its crypto interface rather than preserving this tree's API.

## lz4kds compatibility assessment

Evidence source, pinned for reproducibility:
https://github.com/tanxue0118/lz4kds/tree/50c22e455249b427045f3f049e590b496ed5e361
Read README.md, docs/sddc-source.md, source-oplus/lz4kd/lz4kd.h and
source-oplus/sddc/crystal_sddc_codec.c at that revision.

The name identifies LZ4KD plus Crystal SDDC (similar-page deduplication and delta
compression), not a standalone stateless compression format. The codec declares
BSD-3-Clause OR GPL-2.0 (Huawei 2022); SDDC is GPL-2.0-or-later. Its delta API
requires an external reference page and contiguous reference/current buffers.
The zram integration needs reference generations, alias/delta accounting, and
store/read/free/reset/writeback lifecycle hooks. It is restricted to 4 KiB pages.
The oplus implementation uses private zcomp backends, not global crypto API
registration. Linux 5.10 crypto comp/scomp provides only source/destination and
per-stream context; it cannot supply and retain reference-page identities.

Consequently lz4kds is not integrated as a selectable crypto algorithm here.
Registering plain LZ4KD under the lz4kds name would misrepresent the functionality;
copying the vendor zram driver would require a separately reviewed zram/zsmalloc
migration. Existing algorithm names and defaults remain unchanged.

## Validation

A native arm64 harness compiles the actual tree's lib/zstd common/compress/
decompress and wrapper sources, existing lib/xxhash.c, and all lib/lz4/*.c with
external kernel-header shims. The shims and executables live outside this source
tree in ../compression-native. Its test.c checks zero/small/page/64KiB/128KiB/
256KiB inputs, random/periodic/mostly-zero data, LZ4 accelerations, destination-size
mode, workspace/output canaries, old decoder and HC interoperability, dictionary
streams, Zstd levels -3/1/3/9, undersized buffers, truncated data, and streaming.
Result: PASS 4134 checks. The port's larger contract harness also passed
3,328,199 checks covering dictionary clone/save, alignment, capacity boundaries,
and a 2 GiB stream. It used this tree's unchanged kernel decoder as the decode
oracle (not an independent userspace liblz4), despite its stock success message
saying "independent decode". This validates algorithm behavior, not kernel ABI,
module loading, mount behavior, or boot.

Full Kbuild configuration was attempted in ../compression-validation with native
Clang 21 and integrated assembler. It is blocked by the baseline missing
kernel/oplus_cpu/sched/Kconfig (and native script interpreter layout). No missing
vendor code or unrelated build infrastructure is changed by this backport.
A complete target kernel build and device crypto/zram/filesystem smoke testing
remain required before deployment.
