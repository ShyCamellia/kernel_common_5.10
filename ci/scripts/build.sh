#!/usr/bin/env bash
set -euo pipefail
cd "$COMMON"
export LD_LIBRARY_PATH="$CLANG_RUNTIME_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
args=(ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
      'CC=ccache clang' 'HOSTCC=ccache clang' 'HOSTCXX=ccache clang++')
make "${args[@]}" gki_defconfig
if [[ -s $REPORT/fragment.config ]]; then
  sh scripts/kconfig/merge_config.sh -m .config "$REPORT/fragment.config"
  make "${args[@]}" olddefconfig
fi
cp .config "$REPORT/kernel.config"
python3 ci/profiles/apply.py verify
ccache --zero-stats
if [[ ${SYNC_MODE:-full} == image ]]; then
  {
    printf 'Rolling ccache restored: %s (true=exact, false=prefix, miss=no restore)\n' \
      "${CCACHE_RESTORED:-miss}"
    printf 'Rolling ThinLTO restored: %s (true=exact, false=prefix, miss=no restore)\n' \
      "${THINLTO_RESTORED:-miss}"
  } | tee "$REPORT/rolling-cache.txt" >> "$GITHUB_STEP_SUMMARY"
fi
make "${args[@]}" -j"$(nproc)" Image
for file in arch/arm64/boot/Image vmlinux System.map; do test -s "$file"; done
cmp .config "$REPORT/kernel.config"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
version=$(make -s kernelversion)
printf 'KERNEL_VERSION=%s\n' "$version" >> "$GITHUB_ENV"
sha256sum arch/arm64/boot/Image .config > "$REPORT/kernel.sha256"
ccache --show-stats > "$REPORT/ccache.txt"
python3 ci/inspector/inspect.py
{
  printf '### ShiYi · Linux %s · %s\n\n' "$version" "$PROFILE"
  printf 'Commit: `%s`\n\n' "$GITHUB_SHA"
  cat "$REPORT/inspector.md"
  printf '\n```text\n'
  cat "$REPORT/kernel.sha256" "$REPORT/ccache.txt"
  printf '```\n'
} >> "$GITHUB_STEP_SUMMARY"
