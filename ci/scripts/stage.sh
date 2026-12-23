#!/usr/bin/env bash
set -euo pipefail
stage=$1
shift
mkdir -p "$REPORT"
trap 'printf "%s\t%s\t%s\n" "$stage" "$SECONDS" "$?" >> "$REPORT/stages.tsv"' EXIT
"$@"
