#!/system/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Read aggregate counters only. Never change governors, tracing or VM policy.
set -u

sample() {
	if value=$(cat "$1" 2>/dev/null); then
		printf '[%s]\n%s\n' "$1" "$value"
	else
		printf '[%s]\nunavailable\n' "$1"
	fi
}

sample /proc/uptime
sample /proc/sys/kernel/osrelease
cpu=/sys/devices/system/cpu
sample /sys/module/workqueue/parameters/power_efficient
sample "$cpu/cpuidle/current_governor_ro"
# Use shell builtins for the per-CPU loop to limit observer wakeups.
printf '[cpuidle: path name usage time_us]\n'
for state in "$cpu"/cpu[0-9]*/cpuidle/state[0-9]*; do
	[ -d "$state" ] || continue
	if { read -r name < "$state/name" &&
		read -r usage < "$state/usage" &&
		read -r time_us < "$state/time"; } 2>/dev/null; then
		printf '%s %s %s %s\n' "${state#"$cpu"/}" "$name" "$usage" "$time_us"
	else
		printf '%s unavailable\n' "${state#"$cpu"/}"
	fi
done
for path in "$cpu"/cpufreq/policy*/scaling_governor \
	/sys/block/zram*/comp_algorithm /sys/block/zram*/mm_stat \
	/sys/block/sd*/queue/scheduler /sys/block/mmcblk*/queue/scheduler; do
	case "$path" in
		*'*'*) continue ;;
	esac
	sample "$path"
done
for resource in cpu memory io; do
	sample "/proc/pressure/$resource"
done
printf '[vmstat]\n'
if ! grep -E '^(pgscan_direct|pgsteal_direct|pgmajfault|pswpin|pswpout|compact_stall|allocstall_[a-z0-9_]+) ' /proc/vmstat 2>/dev/null; then
	printf 'unavailable\n'
fi
