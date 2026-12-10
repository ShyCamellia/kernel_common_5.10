# BakaSU RC3 / Android 12 5.10 SUSFS 2.4 Inline port

Pinned driver: Baka-SU/BakaSU `v4.2.0-rc3`, commit
`239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb`:
https://github.com/Baka-SU/BakaSU/tree/239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb/kernel

Pinned provider: simonpunk/susfs4ksu Android 12 / 5.10 commit
`b171b24ba026cd9e66f7f99b7ea4852d1bf9c916`:
https://gitlab.com/simonpunk/susfs4ksu/-/tree/b171b24ba026cd9e66f7f99b7ea4852d1bf9c916

Reference contract: provider `kernel_patches/KernelSU/10_enable_susfs_for_ksu.patch`
and `50_add_susfs_in_gki-android12-5.10.patch`. The 10 patch is NOT applied as a
whole to Baka; Baka already has an independent SUSFS Inline backend and much of
its integration. Baka retains its upstream ReSukiSU names and its release status
is experimental RC3. These patches do not change that branding or status.

## Gaps and implementations

| Gap at pinned RC3 | Adaptation |
| --- | --- |
| Fina memfd preinit setup/post-exec functions do not exist | Kernel patch excludes only Fina-specific memfd runner for Baka marker and calls Baka's existing exec handler, which invokes `ksu_handle_execveat_ksud` with Baka's `user_arg_ptr` ABI for Android init second-stage, SELinux setup and first zygote/post-fs-data. No Fina filename swap or preinit FD is created, so it has no Fina runner rollback lifetime to emulate. |
| Init/ksud boot handling was beneath optional sucompat switch | Baka exec handler called independently of sucompat enable; its own `do_ksu_handle_execveat_sucompat` retains the switch and UID authorization for su escalation. |
| Shared read hook has Fina one-argument void ABI | Kernel patch declares/calls Baka's real three-argument int ABI. |
| Failed su exec could install a session FD and retain thread mark | Post handler clears mark and returns before FD install on failure. Successful exec retains Baka's session FD behavior. |
| New SUSFS 2.4 UID-filter commands absent | Adds real `SET_SUS_PATH_UID_FILTER` and `SET_PRIORITY_UID_FILTER` dispatch and Kconfig option. All 17 nondeprecated command cases remain. Unknown command returns `-EINVAL`. |
| Package changes did not rebuild new UID filters | Refreshes both priority and sus-path app string mappings in `manager/throne_tracker.c` after tracking and restoring credentials. On 5.10 Inline the real trigger is the LSM rename hook; `pkg_observer.o` is not selected by this backend, so adding calls only there would leave the feature inactive. |
| New SUSFS SELinux type/AVD visibility registration absent | Records original AVTAB_ALLOWED masks before mutation and newly created type values; refreshes cached SIDs after policy publication and batch mutations. Adds zygote labeledfs unmount rule. |
| Missing SID helpers expected across provider versions | Supplies batch, equality, zygote-next and priv-app helpers using pinned Baka SID caches. |
| Hook backend could be mistaken for Tracepoint | Adds hidden `KSU_SUSFS_BAKASU` ABI marker. Select `KSU_SUSFS=y`, `KSU=y`, with Tracepoint, manual hook, native-layer flag and Fina backend symbols disabled. |

Baka Inline keeps actual input, exec, faccessat, stat/fstat, read, setresuid and
reboot entrypoints. It does not register the Tracepoint backend at the same time.
Its setuid and umount code already supplies SUSFS NO_SU/UMOUNTED process flags;
its SELinux hide contract already detects the existing manual SELinux provider
hooks, avoiding automatic duplicate SELinux interception.

This is native Baka boot integration, not a port of Fina's optional preinit script
runner feature. Fina-only preinit scripts are not advertised as supported by Baka.
Baka's init.rc proxy, module rc loading, post-fs-data and ksud startup remain.

## Files and reproducibility

- `driver.patch` is a kernel-tree view (`drivers/kernelsu/...`).
- `upstream-driver.patch` is exactly the same diff with `kernel/...` paths for a
  full pinned upstream clone. It is the patch consumed by `apply.sh`.
- `kernel.patch` changes only the shared exec/read ABI for this manager. Its
  baseline includes the main integration's `KSU_SUSFS_NATIVE` guards; other
  managers' compiled configurations are unchanged.
- `apply.sh <full-upstream-clone> <disposable-kernel-tree>` verifies HEAD, provider
  version, all patch hashes, then preflights both patches before changing either
  tree. It deliberately rejects reruns/mismatched trees rather than fuzzing.

## Validation results

- Real `git apply --check`, apply and reverse checks passed in isolated regular-file
  kernel fixtures and the actual pinned Baka clone. SHA mismatches, source drift
  and repeat application to a modified driver are rejected before mutation.
- `verify.mjs <patched-driver-dir> <patched-kernel-root>` passed the 17 current
  nondeprecated provider commands, UID refresh in the actual 5.10 package tracker,
  type/AVD registration, SID refresh, boot/ksud lifecycle, failed exec cleanup and
  three-argument read ABI source checks.
- Native Clang 21 ARM64 Kbuild of the complete patched Baka driver produced
  `drivers/kernelsu/built-in.a` successfully (exit 0), using a real full clone at
  `239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb`; the resolved driver version was
  35171 and the full string identifies RC3 plus local changes.
- The same isolated build compiled the SUSFS provider, exec/read and the shared
  direct hooks, plus all five modified SELinux compilation units. This exposed
  and fixed the required `<linux/cred.h>` include before `<linux/susfs.h>` in the
  new driver registration code.
- Android host-only adapters used actual generated compile/UAPI headers and a
  wrapper translating two GNU grep whitespace probes to equivalent POSIX
  patterns. Both real `selinux_inode` and `selinux_cred` feature probes then
  matched. No target behavior was stubbed out or test-only target ABI supplied.
  Evidence log is outside the repository: `../susfs-validation/bakasu-objects.log`.

These results establish source application and target object compilation, **not**
a complete `vmlinux`/Image link, device boot, root authorization, SELinux behavior
or every runtime SUSFS feature. Those remain separate release gates.
