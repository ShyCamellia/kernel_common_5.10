# ShiYi · Kernel Forge — 构建工作流

**ShiYi · Kernel Forge（拾壹内核工坊）** 按管理器生成独立内核任务，并组合可选内核功能。
GitHub dispatch has no native multi-select input, so KernelSU, KernelSU-Next,
BakaSU and FinaSU have separate boolean checkboxes. FinaSU is selected by default;
the other three are not. Selecting none fails the lightweight `prepare` job.
The generated build matrix uses `fail-fast: false`; an unsupported combination
fails its own job with the manager preparation script's reason.

SUSFS and NoMount default to enabled; Droidspaces defaults to disabled. The
SUSFS integration uses a separate pinned adapter for each manager. FinaSU uses
its built-in Inline backend; KernelSU and KernelSU-Next retain their native
Tracepoint/runtime backend with a SUSFS feature layer; BakaSU uses its own SUSFS
Inline choice. Adapters verify the exact upstream commit and patch SHA-256 before
applying. They do not replace a selected manager with the FinaSU driver.
BakaSU uses the pinned official experimental RC3 release; it should be treated as
experimental rather than a stable build.
NoMount requires a matching userspace provider for
the chosen manager; compilation alone does not establish provider compatibility.
The workflow retains generated target UAPI headers for FinaSU preinit and the
pinned official v1.8.4 signing certificate checks. FinaSU signing overrides are
exported only for FinaSU. Each manager preparation script emits `manager-build.env`
so incompatible signing environment variables are cleared before compilation.

## Kernel identity inputs

- `build_time` defaults to `S`: current English UTC time, in the format produced
  by `LC_ALL=C date -u '+%a %b %d %H:%M:%S UTC %Y'`. `-1` removes the timestamp
  component from `UTS_VERSION` through `scripts/mkcompile_h`. A custom value must
  be a valid, calendar-consistent English UTC date in that same format, for
  example `Thu Dec 10 15:45:00 UTC 2026`. Quotes, shell syntax, newlines and other
  control characters are rejected. Empty input is invalid.
- `builtin_branch` defaults to `ShiYi`. It is an embedded release label, not a Git
  checkout or branch rename. A nonempty value replaces `CONFIG_LOCALVERSION`
  with `-<label>`. An empty value preserves the existing `CONFIG_LOCALVERSION`
  and any checked-in `localversion*` components.
- `kernel_suffix` defaults to empty: a random eight-character hexadecimal
  `RAND_STR` is generated for that matrix job and appended as `-<RAND_STR>`.
  `-1` disables this additional suffix. Other values append `-<value>`.
  Labels and suffixes permit only ASCII letters, numbers, `.`, `_`, and `-`.

The suffix is supplied through exported `LOCALVERSION`, including an explicitly
empty value when disabled. `CONFIG_LOCALVERSION_AUTO` is disabled so a dirty tree,
Git hash, or automatic `+` cannot unexpectedly alter the release. After
`olddefconfig`, the workflow evaluates the real `make kernelrelease` and rejects
releases exceeding the kernel's 64-byte `UTS_RELEASE` limit. For example, a
`5.10.198` kernel with the defaults might report `5.10.198-ShiYi-1a2b3c4d`.
Resolved settings, including `RAND_STR`, are printed and stored in
`build-customization.json` in the build tree. Image artifacts include that record.

All dispatch values enter scripts through environment variables. The common
Node.js helper treats them as data, validates them before modifying configuration,
and never evaluates shell or Makefile expressions. The `prepare` job validates
inputs and creates the matrix without installing a manager. Each build runs
`gki_defconfig`, prepares its manager/features, customizes identity, then runs
`olddefconfig`, installs target UAPI headers and checks the final feature options.
The manager-specific source/config contract checker runs for enabled and disabled
SUSFS variants; FinaSU also runs its upstream Inline checker. It verifies the
17 non-deprecated provider commands, feature guards, cached SID helpers, policy
registration, process flags and the selected backend. A static contract check is
not a compiler or runtime validator. Each job also runs a read-only manager/feature
preflight immediately after checkout, before installing packages or downloading
Clang. Several managers may be selected with SUSFS enabled; each receives its own
adapter in an independent checkout, then must pass its own full kernel build.

Droidspaces uses the two SHA-256-verified GKI 5.10 padding patches from the pinned
Droidspaces-OSS snapshot `7103b9f8aa9f2b45560b52b696c722d5a6ec1e6e`, then enables
SYSVIPC, POSIX_MQUEUE, IPC_NS, PID_NS, DEVTMPFS and NETFILTER_XT_MATCH_ADDRTYPE.
It preserves CFS_BANDWIDTH and CGROUP_PIDS rather than enabling ABI-changing
container options. This provides kernel prerequisites, not a bundled container
rootfs or Android app. Droidspaces upstream does not support SUSFS; users combining
them must disable its runtime global/non-su mount-hiding setting and validate the
container independently. The build helper never changes a phone's runtime settings.

The retained vendor inputs and AnyKernel device label are **SM8475 / PHK110 (Ace 2)**.
The Git branch name `EXP/Ace2V` does not make those inputs MT6983 / PHP110 (Ace 2V).
Device checks and the existing packaging target have not been retargeted here;
verify the actual device before deploying any resulting Image.

Vendor source commits, Clang 12 runtime setup, the pinned AnyKernel3 commit and the
artifact selection remain fixed. Artifact names follow exactly:

```text
Manager-kernelversion[-SUSFS][-NoMount][-DS]
```

The display names are `KernelSU`, `KernelSU-Next`, `BakaSU` and `FinaSU`.
`kernelversion` is the base version from `make kernelversion`, such as `5.10.276`;
full `kernelrelease`, custom labels and suffixes remain in the summary and build
record. Only enabled features appear, in SUSFS / NoMount / DS order. GitHub's ZIP
download uses this artifact name, for example `FinaSU-5.10.276-SUSFS-NoMount-DS.zip`.

Exactly one artifact is uploaded per manager. `ak3` keeps the AnyKernel3 root
layout; `kernel-image` contains Image, vmlinux, System.map and the build record.
`both` uses one bundle with `AnyKernel3/` and `kernel-image/` directories to avoid
same-name upload conflicts. Repack the contents of `AnyKernel3/` alone before
flashing a combined bundle. Push builds use default features and this combined
bundle. The workflow display name, run title, numbered jobs and Chinese input
labels share the ShiYi identity; the workflow file path is unchanged.
