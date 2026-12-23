#!/system/bin/sh
# Read-only Perf7 before/after sampler. It never writes sysfs/proc or changes policy.
LC_ALL=C
export LC_ALL
duration=${1:-30}
interval=${2:-5}
case "$duration:$interval" in
    *[!0-9:]*|0:*|*:0) echo 'usage: sh perf7-benchmark.sh [duration_seconds] [interval_seconds]' >&2; exit 2 ;;
esac
[ "$duration" -le 600 ] && [ "$interval" -le 60 ] || { echo 'duration <= 600 and interval <= 60' >&2; exit 2; }
command -v awk >/dev/null 2>&1 || { echo 'awk required' >&2; exit 1; }

value() {
    file=$1
    if [ -r "$file" ]; then
        awk 'NR==1 { gsub(/[[:space:]]+/, " "); print; exit }' "$file" 2>/dev/null
    else
        echo unknown
    fi
}

psi() {
    file=$1
    if [ -r "$file" ]; then
        awk '/^some / { a=$2; t=$NF } END { print a "," t }' "$file" 2>/dev/null
    else
        echo unknown,unknown
    fi
}

vm() {
    key=$1
    awk -v k="$key" '$1 == k { print $2; found=1 } END { if (!found) print "unknown" }' /proc/vmstat 2>/dev/null
}

zram() {
    d=/sys/block/zram0
    if [ -d "$d" ]; then
        alg=$(value "$d/comp_algorithm")
        stat=$(value "$d/mm_stat")
        echo "$alg|$stat"
    else
        echo unknown\|unknown
    fi
}

echo 'format=shiyi-perf7-sample-v1'
echo 'timestamp,duration,mem_psi_some,io_psi_some,cpu_psi_some,pgmajfault,pgscan_kswapd,pgsteal_kswapd,pswpin,pswpout,allocstall_normal,zram,policy_governors,current_freqs,hybridswap_meminfo'
start=$(date +%s 2>/dev/null || echo 0)
end=$((start + duration))
while :; do
    now=$(date +%s 2>/dev/null || echo 0)
    mem=$(psi /proc/pressure/memory)
    io=$(psi /proc/pressure/io)
    cpu=$(psi /proc/pressure/cpu)
    governors=$(for f in /sys/devices/system/cpu/cpufreq/policy*/scaling_governor; do [ -r "$f" ] && value "$f"; done | paste -sd: -)
    freqs=$(for f in /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq; do [ -r "$f" ] && value "$f"; done | paste -sd: -)
    hybrid=$(value /sys/devices/virtual/block/zram0/hybridswap_meminfo)
    hybrid=$(printf '%s' "$hybrid" | tr '\n' ';' | tr ',' '.')
    printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"%s","%s","%s","%s"\n' \
        "$now" "$duration" "$mem" "$io" "$cpu" "$(vm pgmajfault)" \
        "$(vm pgscan_kswapd)" "$(vm pgsteal_kswapd)" "$(vm pswpin)" "$(vm pswpout)" \
        "$(vm allocstall_normal)" "$(zram)" "$governors" "$freqs" "$hybrid"
    [ "$now" -ge "$end" ] && break
    sleep "$interval"
done
