#!/usr/bin/env bash
set -euo pipefail
src=$GITHUB_WORKSPACE/kernel_src
manifest=$src/ci/platform/manifest.py
mode=${SYNC_MODE:-full}
printf '%s\n' "$mode" > "$REPORT/sync-mode.txt"
python3 "$manifest" generate "$REPORT/platform.xml" "$mode"
cp "$src"/ci/platform/{sources,tools}.json "$REPORT/"
mkdir "$PLATFORM"
cd "$PLATFORM"
export PATH="$RUNNER_TEMP:$PATH"
repo init --standalone-manifest -u "file://$REPORT/platform.xml" --no-tags --depth=1
repo sync -j8 -c --no-tags --no-clone-bundle --retry-fetches=3
repo version > "$REPORT/repo-version.txt"
python3 "$manifest" verify "$PLATFORM" "$mode" | tee "$REPORT/platform-checkout.txt"
test "$(realpath "$COMMON")" = "$GITHUB_WORKSPACE/platform/kernel_platform/common"
test "$(git -C "$src" rev-parse HEAD)" = "$GITHUB_SHA"
if [[ $mode == full ]]; then
  mv -T "$COMMON" "$RUNNER_TEMP/upstream-common"
else
  test ! -e "$COMMON" && test ! -L "$COMMON" || exit 1
fi
mv -T "$src" "$COMMON"
printf 'selected common: %s\n' "$GITHUB_SHA" >> "$REPORT/platform-checkout.txt"
cd "$COMMON"
python3 ci/platform/manifest.py links "$COMMON" "$PLATFORM" | tee "$REPORT/links.txt"
python3 ci/profiles/apply.py prepare
