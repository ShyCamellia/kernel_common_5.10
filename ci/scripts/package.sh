#!/usr/bin/env bash
set -euo pipefail
git init -q anykernel3
git -C anykernel3 fetch --depth=1 https://github.com/osm0sis/AnyKernel3.git "$AK3_COMMIT"
git -C anykernel3 checkout --detach FETCH_HEAD
test "$(git -C anykernel3 rev-parse HEAD)" = "$AK3_COMMIT"
cp "$COMMON/arch/arm64/boot/Image" anykernel3/Image
sed -i \
  -e "s|^kernel.string=.*|kernel.string=kernel_common_5.10 (Linux $KERNEL_VERSION)|" \
  -e 's|^do.devicecheck=.*|do.devicecheck=0|' \
  -e 's|^device.name1=.*|device.name1=PHK110|' \
  -e 's|^BLOCK=.*|BLOCK=boot;|' \
  -e 's|^IS_SLOT_DEVICE=.*|IS_SLOT_DEVICE=auto;|' anykernel3/anykernel.sh
bash -n anykernel3/anykernel.sh
for line in 'BLOCK=boot;' 'IS_SLOT_DEVICE=auto;' 'do.devicecheck=0'; do
  grep -Fxq "$line" anykernel3/anykernel.sh
done
cmp "$COMMON/arch/arm64/boot/Image" anykernel3/Image
test -s anykernel3/META-INF/com/google/android/update-binary
printf '%s\n' "$AK3_COMMIT" > "$REPORT/ak3-commit.txt"
printf 'AK3 base: `%s` · Device check **disabled**; verify compatibility before flashing.\n' "$AK3_COMMIT" >> "$GITHUB_STEP_SUMMARY"
