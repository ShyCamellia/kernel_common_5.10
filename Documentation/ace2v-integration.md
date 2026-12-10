# EXP/Ace2V FinaSU / SUSFS / compression integration

Base: `1c6d94ab776d7225f9d638a2d0abd239da86fe67`, Linux 5.10.276.

## Reproducible sources

| Component | Fixed source | Integration |
| --- | --- | --- |
| FinaSU v1.8.4 | https://github.com/LyraVoid/FinaSU/commit/28e15fd48fda067b72a35bdfea3db0b0b2c0dd5d | Vendored kernel sources in `drivers/kernelsu`, version 33261; no build-time clone or dependency on enclosing Git history |
| SUSFS v2.4.0, Android 12 / 5.10 | https://gitlab.com/simonpunk/susfs4ksu/-/commit/b171b24ba026cd9e66f7f99b7ea4852d1bf9c916 | Per-KMI 50 patch and implementation; existing namespace/stat changes retained and adapted |
| NoMount v2.3.1, protocol 23 | https://github.com/maxsteeel/nomount/commit/dcd77d03e9912f397a586d7da81694d1628f170e | Built-in `fs/nomount`, matching the provider shipped by the pinned FinaSU Manager |
| Zstd 1.5.2 kernel implementation | https://github.com/torvalds/linux/commit/ffc253263a1375a65fa6c9f62a893e9767fbebfa | Linux v6.6 snapshot with kernel wrapper API and all local callers migrated |
| LZ4 1.10 compression core | https://github.com/dormancygrace/NanoKVM-OS/commit/735be4c694ab3d0da2f6bd59ace116e380591dd5 | Existing exported API/workspace sizes retained, plus dictionary correctness fixes from `56f979f2d3e8da21165111f0eca10309cb2888c2`; decoder and HC remain unchanged |

The default GKI config selects built-in FinaSU, SUSFS Inline, the SUSFS feature
options, and NoMount. The mutually exclusive Tracepoint backend is disabled.
Existing compression algorithm names/defaults are unchanged.

## Build and Manager identity

Use the existing `build-platform` CI layout, including its fixed Oplus CPU/storage
vendor source commit. Build target UAPI headers in the same object tree **before**
building the Image. Inline builds now reject missing preinit headers rather than
producing unresolved preinit calls. CI checks the final configuration and the
upstream Inline entrypoint contract before compiling.

CI sets `KSU_REQUIRE_PREINIT=1`. It recognizes the signing certificate of the
[official FinaSU v1.8.4 Manager APK](https://github.com/LyraVoid/FinaSU/releases/tag/v1.8.4):

- Asset: `FinaSU_v1.8.4_33261-release.apk`.
- APK SHA-256 from the release asset metadata, independently checked after download:
  `d7b369057c2a15f1f3024492acea2d8325b4e7ff9c4c417890ce3defcf173388`.
- APK v2 signer DER certificate length: 716 bytes (`0x2cc`).
- DER certificate SHA-256:
  `2d89b50aaf1db013c2b6738f973f48b62ea21a3a8d7216bfec3521065d448458`.
- Subject/issuer: `CN=FolkSU` (this is what the release certificate contains).

The DER certificate size/hash, **not** the APK size/hash, are passed in slot 2 with
`KSU_SECOND_SIGNATURE_RELEASE=1`. A self-signed Manager must use its own DER
certificate values. Command-line builds should pass the same make variables as
CI; upstream slot-1 defaults are not a substitute for selecting the intended
Manager certificate.

NoMount is built in with protocol 23; FinaSU's provider can use this native driver.
Do not independently run two rule managers against that interface. Changes to
native NoMount require replacing the kernel, not loading an unrelated newer `.ko`.

## lz4kds assessment

The reviewed project is https://github.com/tanxue0118/lz4kds/tree/50c22e455249b427045f3f049e590b496ed5e361.
It combines LZ4KD with Crystal SDDC similar-page deduplication/delta compression.
It needs reference-page identities/generations and zram store/read/free/reset/
writeback integration, and assumes 4 KiB pages. It cannot be provided through
Linux 5.10's stateless crypto compression interface alone. It is not enabled or
registered under a misleading algorithm name. A future integration needs a
separate zram/zsmalloc lifecycle port and memory-pressure/writeback tests.
Compression provenance and detailed algorithm tests are recorded in
`lib/zstd/BACKPORT.md`.

## Validation and release gate

The final target `.config` has been generated with real Kconfig, the pinned vendor
inputs, and native Clang 21. All requested built-in/backend options resolve as
intended. Host-only interpreter/header-tool adaptations are outside the source
tree and do not change the Linux CI scripts.

The actual compression sources passed 4,134 native ARM64 checks and 3,328,199
LZ4 contract checks using the existing kernel decoder. Inline entrypoint checks,
all 17 current SUSFS command dispatch checks, and kallsyms filter compilation/
smoke checks passed. Real ARM64 object builds now also pass for the FinaSU
driver (including its preinit runner/blob), SUSFS provider, NoMount, the exec/open/
stat/read/reboot/setuid/input hook objects and five SELinux objects. The build uses
native Clang 21, the real generated kernel headers and target API, with external
host-only bionic compatibility fixes. No target API stubs or warning suppressions
were added for these checks. This does not prove Clang 12 CI equivalence, a fully
linked Image/vmlinux, or a bootable kernel.

The workflow also carries independent SUSFS adapters for KernelSU, KernelSU-Next
and BakaSU; their source and validation details live under `scripts/ci/susfs/`.
KernelSU/Next retain their native syscall backend with a separate SUSFS feature
layer, while BakaSU retains its own Inline ABI. Manager APK identities and signing
defaults are not replaced with FinaSU's. FinaSU-only memfd preinit scripts are not
advertised as features of the other managers.

KernelSU, KernelSU-Next and BakaSU SUSFS variants have each passed real ARM64
object builds in independent source/output trees: the SU driver archive, SUSFS
provider, exec/open/stat/read/reboot/setuid/input hooks and the five modified
SELinux compilation units. All use real Kconfig dependency resolution and target
headers. The BakaSU build uses its fixed full upstream checkout and reports
version 35171 / v4.2.0-rc3 with local adapter changes. Native Android host tool
compatibility is handled outside the source tree. These results cover Clang 21
object compilation, not complete Clang 12 CI linking or runtime verification.

Before flashing/releasing, require a complete target Image/vmlinux build, then
verify Manager detection, root grant, SELinux state, preinit, NoMount injection
and exception UIDs, SUSFS app/root views, compression consumers, reboot and safe
mode on the actual target. FinaSU upstream's documented built-in boot validation
is on 6.6 and is not certification of this 5.10 combination.
