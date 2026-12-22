#!/system/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Run from a permitted Android shell: sh wake-trace.sh THREAD_ID [seconds]
# Use a private tracefs instance; never change global tracing or mount tracefs.
set -eu
tid=${1:-0}
duration=${2:-10}
for n in "$tid" "$duration"; do
    case "$n" in ''|*[!0-9]*) exit 2;; esac
    [ "$n" -gt 0 ] || exit 2
done
[ "$duration" -le 30 ] || exit 2
[ -d "/proc/$tid" ] || { echo 'Unknown thread' >&2; exit 1; }
root=/sys/kernel/tracing
[ -d "$root/instances" ] || root=/sys/kernel/debug/tracing
[ -d "$root/events/sched/sched_wakeup_select" ] || {
    echo 'WakeTrace event missing or tracefs inaccessible' >&2; exit 1;
}
dir=$root/instances/shiyi-wake-$$
mkdir "$dir"
cleanup() {
    echo 0 > "$dir/tracing_on" || :
    rmdir "$dir" || echo "Could not release $dir" >&2
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
echo 0 > "$dir/tracing_on"
echo 512 > "$dir/buffer_size_kb"
echo global > "$dir/trace_clock"
for event in sched_wakeup_select sched_wakeup sched_switch; do
    base=$dir/events/sched/$event
    field=pid
    [ "$event" != sched_switch ] || field=next_pid
    echo "$field == $tid" > "$base/filter"
    echo 1 > "$base/enable"
done
echo 1 > "$dir/tracing_on"
sleep "$duration"
echo 0 > "$dir/tracing_on"
cat "$dir/trace"
