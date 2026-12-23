#!/usr/bin/env bash
set -euo pipefail
archive=$RUNNER_TEMP/clang.tar.gz
url=https://github.com/ZyCromerZ/Clang/releases/download/12.0.1-20230207-release/Clang-12.0.1-20230207.tar.gz
valid() { printf '%s  %s\n' "$CLANG_SHA" "$archive" | sha256sum -c -; }
if [[ ! -s $archive ]] || ! valid; then
  curl -fsSL --retry 3 -o "$archive" "$url"
  valid
fi
mkdir "$RUNNER_TEMP/clang"
tar -xzf "$archive" -C "$RUNNER_TEMP/clang"
export PATH="$RUNNER_TEMP/clang/bin:$PATH"
export LD_LIBRARY_PATH="$CLANG_RUNTIME_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
echo "$RUNNER_TEMP/clang/bin" >> "$GITHUB_PATH"
{
  printf '%s  %s\n' "$CLANG_SHA" "$url"
  clang --version
  ld.lld --version
  ccache --version
} | tee "$REPORT/toolchain.txt"
