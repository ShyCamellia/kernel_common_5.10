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
sample "$cpu/cpuidle/current_governor_ro"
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
