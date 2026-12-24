#!/system/bin/sh
# Read-only snapshots. Numeric deltas are meaningful only within one boot.
export LC_ALL=C
duration=${1-30}
interval=${2-5}
usage() {
    echo 'usage: sh perf7-benchmark.sh [seconds:1..600] [interval:1..60]' >&2
    exit 2
}
[ "$#" -le 2 ] || usage
for arg in "$duration" "$interval"; do
    case "$arg" in ''|0*|*[!0-9]*|????*) usage ;; esac
done
[ "$duration" -le 600 ] && [ "$interval" -le 60 ] || usage
command -v awk >/dev/null 2>&1 || { echo 'awk required' >&2; exit 1; }
root=${PERF7_FIXTURE:-}
if [ -n "$root" ]; then
    case "$root" in /*) [ -d "$root" ] || usage ;; *) usage ;; esac
fi

# One awk process per snapshot. Missing and inaccessible counters are unknown,
# never zero. Restrict strings to known algorithms or simple policy names.
sample() {
    awk -v root="$root" -v elapsed="$1" -v header="$2" '
    function add(name, value) {
        names = names sep name
        values = values sep (length(value) ? value : "unknown")
        sep = ","
    }
    function number(x) { return x ~ /^[0-9]+$/ ? x : "unknown" }
    function first(file,    line) {
        if ((getline line < file) <= 0) line = ""
        close(file)
        return line
    }
    function pressure(kind,    f,i,v) {
        f=root "/proc/pressure/" kind
        while ((getline < f) > 0) {
            if ($1 != "some" && $1 != "full") continue
            for (i=2; i<=NF; i++) {
                split($i,v,"=")
                if (v[1]=="total") p[kind,$1]=number(v[2])
            }
        }
        close(f)
        add(kind "_some_us",p[kind,"some"])
        if (kind!="cpu") add(kind "_full_us",p[kind,"full"])
    }
    BEGIN {
        add("elapsed_s",elapsed)
        split(first(root "/proc/uptime"),up," ")
        add("uptime_s",up[1] ~ /^[0-9]+\.[0-9]+$/ ? up[1] : "unknown")
        pressure("memory"); pressure("io"); pressure("cpu")
        f=root "/proc/vmstat"
        while ((getline < f)>0) vm[$1]=number($2)
        close(f)
        n=split("pgmajfault pgscan_kswapd pgsteal_kswapd pswpin pswpout allocstall_normal pgpgin pgpgout",k," ")
        for (i=1; i<=n; i++) add(k[i],vm[k[i]])
        f=root "/proc/meminfo"
        while ((getline < f)>0) if ($3=="kB") mem[$1]=number($2)
        close(f)
        add("cma_free_kib",mem["CmaFree:"]); add("available_kib",mem["MemAvailable:"])
        d=root "/sys/block/zram0/"
        n=split(first(d "comp_algorithm"),a," ")
        for (i=1; i<=n; i++) if (a[i] ~ /^\[[a-z0-9_-]+\]$/) alg=substr(a[i],2,length(a[i])-2)
        add("zram_active",alg)
        split(first(d "mm_stat"),z," ")
        add("zram_original_bytes",number(z[1])); add("zram_compressed_bytes",number(z[2])); add("zram_allocated_bytes",number(z[3]))
        f=d "hybridswap_meminfo"
        while ((getline < f)>0) if ($3=="KB") hybrid[$1]=number($2)
        close(f)
        add("hybrid_zsu_o_kib",hybrid["ZSU_O:"]); add("hybrid_zsu_c_kib",hybrid["ZSU_C:"])
        for (i=3;i<ARGC;i++) {
            dir=ARGV[i]; id=dir; sub(/^.*policy/,"",id)
            if (id !~ /^[0-9]+$/) continue
            gov=first(dir "/scaling_governor")
            add("policy" id "_governor",gov ~ /^[a-zA-Z0-9_-]+$/ ? gov : "unknown")
            add("policy" id "_khz",number(first(dir "/scaling_cur_freq")))
        }
        if (header==1) print names
        print values
        exit
    }' "$@"
}

set -- "$root"/sys/devices/system/cpu/cpufreq/policy[0-9]*
start=$(date +%s) || exit 1
elapsed=0
header=1
while :; do
    sample "$elapsed" "$header" "$@" || exit 1
    header=0
    [ "$elapsed" -lt "$duration" ] || break
    delay=$((duration - elapsed))
    [ "$delay" -le "$interval" ] || delay=$interval
    sleep "$delay" || exit 1
    now=$(date +%s) || exit 1
    [ "$now" -gt "$((start + elapsed))" ] || exit 1
    elapsed=$((now - start))
done
