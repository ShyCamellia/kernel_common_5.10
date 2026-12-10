# KernelSU-Next v3.4.2 / SUSFS 2.4 native integration

- Manager source: https://github.com/KernelSU-Next/KernelSU-Next/commit/4c706b5938665866ebe16944a481a7b91e3396af
- Exact driver base: v3.4.2, commit `4c706b5938665866ebe16944a481a7b91e3396af`.
- Provider/kernel patch base: https://gitlab.com/simonpunk/susfs4ksu/-/commit/b171b24ba026cd9e66f7f99b7ea4852d1bf9c916
- Compatibility reference: official `kernel_patches/KernelSU/10_enable_susfs_for_ksu.patch` at that SUSFS commit.
- Selected compatible SID wrappers and command dispatch adapted from FinaSU v1.8.4 `28e15fd48fda067b72a35bdfea3db0b0b2c0dd5d`, whose GPL-2.0 driver ancestry is retained. This is not a driver replacement: original Next identity, signatures, UAPI, version calculation, syscall dispatcher, native runtime, sucompat, fd-install and module behavior remain upstream.

## Why the official 10-patch is not applied wholesale

Its target has a newer KernelSU source layout and preinit runner that v3.4.2
does not contain. `git apply --check` fails for core/init, selinux_hide, sucompat,
setuid, runtime/ksud_integration, SELinux rules, dispatch, and the absent preinit
files. It also removes the native dispatcher/LSM objects and rewrites syscall
entrypoints. Combining that rewrite with the existing native backend would double
intercept syscalls. This port instead preserves the native backend.

## Implemented contract

`CONFIG_KSU_SUSFS=y` requires built-in ARM64, `KALLSYMS_ALL=y`, and selects the
hidden `KSU_SUSFS_NATIVE=y`. All eleven feature suboptions are exposed. The shared
5.10 kernel keeps SUSFS filesystem, mount, proc, SELinux policy primitives and
xattr hooks, while excluding FinaSU-only syscall/preinit/read/stat/input direct
calls under native mode. There are no fake preinit wrappers: upstream's native
ksud/init.rc/input hooks continue to supply its existing boot behavior.

- `extension/susfs.c`: all 17 non-deprecated provider commands, feature guards,
  root UID plus both magic checks. Dedicated `ksu_susfs_handle_reboot` is called
  only in reboot syscall context by the shared kernel (0 handled, -EINVAL
  unhandled); it never runs sleeping provider operations inside the native reboot
  kprobe. Existing install-fd magic is unchanged.
- `core/init.c`: initializes provider after symbol resolver setup.
- `hook/setuid_hook.c`: retains upstream after-successful-setresuid behavior,
  manager fd installation, trace flags and umount; adds zygote/zygote_next
  no-su/umounted marks, isolated-process handling and provider deferred work.
- `hook/syscall_event_bridge.c`: adds no-su mark alongside native init-child
  tracepoint unmarking. Native sucompat refuses no-su processes.
- `manager/pkg_observer.c`: refreshes SUS_PATH and priority UID filters whenever
  packages.list tracking is refreshed, including the inline fallback.
- `runtime/boot_event.c`: starts sdcard monitor at module-mounted event.
- `selinux/selinux.c`: SID helpers and cached zygote/zygote_next/ksu/init/priv_app
  identities; zero cached SID never matches a current domain.
- `selinux/sepolicy.c`: registers new injected types and records original AVD
  allowed bits before allow-rule modifications, including later policy batches.
- `selinux/rules.c`: grants zygote labeledfs unmount and refreshes provider SID
  cache after initial policy publication. Upstream reset_avc_cache(0) already
  matches the current official SUSFS 2.4 policy-generation contract.
- `feature/selinux_hide.c`: preserves native dynamic write-op/setprocattr hooks;
  exports hide-running state for the shared kernel xattr hooks, and uses the
  actual SUSFS context-to-SID and filtered AVD primitives instead of an unrelated
  backup-policy implementation when SUSFS is enabled.

## Application and validation

Run `bash apply.sh /complete/pinned/KernelSU-Next/repository /kernel/source/root`; it verifies exact
HEAD and patch SHA-256 and refuses conflicting or partially applied changes. The
patch paths are relative to the upstream repository root (`kernel/...`). The
KernelSU-Next license, APK identity/signature defaults, and upstream Kbuild
version calculation are not edited.

Generated in an isolated snapshot and validated by forward/reverse git-apply
checks and diff whitespace check. The static source/config contract check passes
all 17 current command cases and provider bodies, native backend selection,
SID/type/AVD registration, app flags and shared syscall exclusion checks. Manager
identity/signature and original reboot fd-install sources were compared byte for
byte against the baseline and are unchanged.

Actual ARM64 object compilation of the common port exposed and fixed two issues:
SUSFS helper headers need `linux/cred.h` before `current_uid()` inline use, and the
native setprocattr fallback's `tmp_sid` declaration is now limited to the
non-SUSFS branch instead of suppressing compiler warnings. The original umount
executes before queuing provider extra work to avoid racing mount namespace
changes. The actual configured ARM64 Next native driver directory, shared SUSFS
filesystem/syscall objects, and five SELinux objects compiled successfully with
Clang 21; `drivers/kernelsu/built-in.a` was produced. The fixture used incomplete
upstream Git metadata and therefore emitted an upstream version fallback warning;
production CI retains the full pinned upstream checkout. This compilation checks
real kernel headers and C interfaces. Complete Image/vmlinux link and device
boot/runtime validation remain required; object compilation does not prove hiding.
