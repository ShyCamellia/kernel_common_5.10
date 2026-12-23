#!/system/bin/sh
# No writes, network, privilege escalation or Android identifiers. stdout only.
LC_ALL=C
export LC_ALL
root=
source=live
if [ "$#" -ne 0 ]; then
    if [ "$#" -ne 2 ] || [ "$1" != --fixture ] || [ ! -d "$2" ]; then
        echo 'usage: sh probe.sh [--fixture ABSOLUTE_DIRECTORY]' >&2
        exit 2
    fi
    case "$2" in /*[!/]*) root=$2 ;; *) exit 2 ;; esac
    source=fixture
fi
command -v awk >/dev/null 2>&1 || { echo 'awk required' >&2; exit 1; }
printf 'format=shiyi-device-v1\nsource=%s\n' "$source"

# Do not include paths or permission errors in a shared report. Never print raw lines.
sample() {
    key=$1 mode=$2 file=$3
    if [ -r "$file" ] && awk -v k="$key" -v mode="$mode" '
    function num(v) { return v ~ /^[0-9]+$/ && length(v) <= 20 }
    function emit(name,v) { print k name "=" v; seen=1 }
    function algorithm(v) {
        return v ~ /^(lz4|lz4hc|lz4k|lz4kd|lzo|lzo-rle|zstd|842|deflate|lzorle|lzo-rle1)$/
    }
    mode=="number" && NR==1 && NF==1 && num($1) { emit("",$1) }
    mode=="name" && NR==1 && NF==1 && $1 ~ /^(schedutil|sugov_ext|sugov|performance|powersave|ondemand|conservative|userspace|interactive|walt|menu|teo|ladder|haltpoll|bbr|cubic|reno|westwood|vegas)$/ { emit("",$1) }
    mode=="list" && NR==1 && NF==1 && $1 ~ /^[0-9]+(-[0-9]+)?(,[0-9]+(-[0-9]+)?)*$/ { emit("",$1) }
    mode=="alg" && NR==1 {
        for(i=1;i<=NF;i++) {
            a=$i; active=(a ~ /^\[[a-z0-9-]+\]$/); if(active) a=substr(a,2,length(a)-2)
            if(algorithm(a)) {
                names=names (names ? "," : "") a
                if(active) selected=a
            } else if(active) selected="other"
        }
        emit(".active",selected ? selected : "unknown")
        emit(".visible",names ? names : "unknown")
    }
    mode=="mm" && NR==1 && num($1) && num($2) && num($3) {
        emit(".original_bytes",$1); emit(".compressed_bytes",$2); emit(".allocated_bytes",$3)
    }
    mode=="mem" && $1 ~ /^(MemTotal|MemAvailable|SwapTotal|SwapFree|SwapCached|Zswap|Zswapped):$/ && num($2) && $3=="kB" { emit("." substr($1,1,length($1)-1) "_KiB",$2) }
    mode=="vm" && $1 ~ /^(pswpin|pswpout|pgmajfault|pgscan_direct|pgscan_kswapd|pgsteal_direct|pgsteal_kswapd|allocstall_normal|workingset_refault_file|compact_stall)$/ && num($2) { emit("." $1,$2) }
    mode=="psi" && ($1=="some" || $1=="full") {
        for(i=2;i<=NF;i++) {
            split($i,p,"=")
            if(p[1]=="avg10" && p[2] ~ /^[0-9]+\.[0-9]+$/) emit("." $1 ".avg10_pct",p[2])
            if(p[1]=="total" && num(p[2])) emit("." $1 ".total_us",p[2])
        }
    }
    mode=="freq" && NF==2 && num($1) && num($2) { emit("." $1 "kHz_ticks",$2) }
    mode=="modules" && $1 ~ /^(zram|zsmalloc|lz4|lz4k|lz4kd|lz4hc|zstd|oplus_bsp_schedtune|oplus_sched_assist|oplus_bsp_sched_assist|mtk_fpsgo|fpsgo|sugov_ext|oplus_cpu_boost|oplus_f2fslog)$/ { emit("." $1,"loaded") }
    END { if(!seen) exit 1 }
    ' "$file" 2>/dev/null; then :; else printf '%s=unknown\n' "$key"; fi
}

sample memory mem "$root/proc/meminfo"
sample vm vm "$root/proc/vmstat"
for resource in memory cpu io; do
    sample "psi.$resource" psi "$root/proc/pressure/$resource"
done
sample modules modules "$root/proc/modules"
sample tcp.congestion name "$root/proc/sys/net/ipv4/tcp_congestion_control"
for knob in swappiness page-cluster; do
    sample "vm.$knob" number "$root/proc/sys/vm/$knob"
done
zcount=0
for dev in "$root"/sys/block/zram[0-9]*; do
    [ -d "$dev" ] || continue
    id=${dev##*/zram}; case "$id" in *[!0-9]*) continue ;; esac
    zcount=$((zcount+1))
    sample "zram$id.algorithm" alg "$dev/comp_algorithm"
    sample "zram$id.size_bytes" number "$dev/disksize"
    sample "zram$id.mm" mm "$dev/mm_stat"
done
[ "$zcount" -gt 0 ] || echo 'zram=unknown'

cpu=$root/sys/devices/system/cpu
sample cpu.online list "$cpu/online"
sample cpuidle.governor name "$cpu/cpuidle/current_governor_ro"
for policy in "$cpu"/cpufreq/policy[0-9]*; do
    [ -d "$policy" ] || continue
    id=${policy##*/policy}; case "$id" in *[!0-9]*) continue ;; esac
    sample "policy$id.governor" name "$policy/scaling_governor"
    sample "policy$id.current_kHz" number "$policy/scaling_cur_freq"
    sample "policy$id.residency" freq "$policy/stats/time_in_state"
done
for core in "$cpu"/cpu[0-9]*; do
    [ -d "$core" ] || continue
    id=${core##*/cpu}; case "$id" in *[!0-9]*) continue ;; esac
    sample "cpu$id.capacity" number "$core/cpu_capacity"
    for state in "$core"/cpuidle/state[0-9]*; do
        [ -d "$state" ] || continue
        n=${state##*/state}; case "$n" in *[!0-9]*) continue ;; esac
        sample "cpu$id.idle$n.time_us" number "$state/time"
        sample "cpu$id.idle$n.usage" number "$state/usage"
    done
done
sample suspend.success number "$root/sys/power/suspend_stats/success"
sample suspend.fail number "$root/sys/power/suspend_stats/fail"
