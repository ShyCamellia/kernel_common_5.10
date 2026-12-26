# SPDX-License-Identifier: GPL-2.0
"""Perf16: run actual PM, scheduling and CPU idle code with fixed inputs."""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PM = 'drivers/base/power/runtime.c'
FAIR = 'kernel/sched/fair.c'
MENU = 'drivers/cpuidle/governors/menu.c'
TEO = 'drivers/cpuidle/governors/teo.c'


def extract(path, *starts):
    src = (ROOT / path).read_text()
    chunks = []
    for start in starts:
        pos = src.index('\n' + start) + 1
        chunks.append(src[pos:src.index('\n}', pos) + 2])
    return '\n'.join(chunks) + '\n'


BASE = '''
typedef unsigned long long u64;
typedef long long s64, ktime_t;
#define CHECK(c) do { if (!(c)) return __LINE__; } while (0)
#define bool _Bool
#define true 1
#define false 0
#define NULL ((void *)0)
#define unlikely(c) (c)
#define READ_ONCE(x) (x)
#define ULONG_MAX (~0UL)
#define UINT_MAX (~0U)
#define INT_MAX 2147483647
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
'''

MASKS = '''
#define cpumask_test_cpu(i,m) ((m)&(1U<<(i)))
#define for_each_cpu_and(i,a,b) for ((i)=0;(i)<4;(i)++) if (cpumask_test_cpu(i,((a)&(b))))
static unsigned idle_mask;
#define idle_cpu(i) cpumask_test_cpu(i,idle_mask)
'''

IDLE = '''
#define TICK_NSEC 1000000ULL
#define NSEC_PER_USEC 1000UL
#define CPUIDLE_FLAG_POLLING 1
#define INTERVALS 8
#define div64_u64(a,b) ((a)/(b))
#define div_u64(a,b) ((a)/(b))
struct cpuidle_state { u64 target_residency_ns,exit_latency_ns; unsigned flags; };
struct cpuidle_driver { int state_count; struct cpuidle_state states[4]; };
struct cpuidle_device { int cpu,last_state_idx; u64 last_residency_ns;
                        struct { int disable; } states_usage[4]; };
static struct cpuidle_driver drv={4,{{0,1000,0},{200000,20000,0},
                                     {3000000,100000,0},{6000000,200000,0}}};
static struct cpuidle_device dev;
static s64 limit,deadline,programmed;
static bool stopped,stop;
#define tick_nohz_get_sleep_length(p) (*(p)=programmed,deadline)
#define tick_nohz_tick_stopped() stopped
#define cpuidle_governor_latency_req(cpu) limit
'''

MENU_FIXTURE = IDLE + '''
#define BUCKETS 12
#define RESOLUTION 1024
#define DECAY 8
struct menu_device { int needs_update,bucket; u64 next_timer_ns; unsigned correction_factor[12]; };
static struct menu_device menu_devices;
static unsigned typical,waiters;
#define this_cpu_ptr(x) (x)
#define menu_update(d,v) ((void)0)
#define menu_update_intervals(d,x) ((void)0)
#define nr_iowait_cpu(c) waiters
#define get_typical_interval(d,p) typical
'''

TEO_FIXTURE = IDLE + '''
struct teo_cpu { u64 sleep_length_ns,time_span_ns,intervals[8];
                 struct { unsigned hits,misses,early_hits; } states[4]; };
static struct teo_cpu teo_cpus;
#define per_cpu_ptr(p,c) (p)
#define local_clock() 0
#define teo_update(d,v) ((void)0)
'''


class Power(unittest.TestCase):
    def run_c(self, code):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'test.c'
            src.write_text(BASE + code)
            lib = str(Path(tmp) / 'test.so')
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-shared', '-nostdlib',
                            '-fPIC', '-o', lib, str(src)], check=True)
            line = ctypes.CDLL(lib).check()
            self.assertEqual(line, 0, f'C check failed at line {line}')

    def test_suppliers(self):
        self.run_c('''
struct device_link { int flags, supplier, releases; struct device_link *next; };
struct device { struct { struct device_link *suppliers; } links; };
static int locked, calls[4];
#define DL_FLAG_PM_RUNTIME 4
#define list_for_each_entry_rcu(p,h,n,c) for ((p)=*(h); (p); (p)=(p)->next)
#define pm_runtime_release_supplier(l) ((l)->releases++)
#define pm_request_idle(n) (calls[n]++)
#define device_links_read_lock() (++locked)
#define device_links_read_unlock(i) (locked-=(i))
''' + extract(PM, 'static void __rpm_put_suppliers(', 'static void rpm_suspend_suppliers(') + '''
int check(void) {
    struct device_link link[4]; struct device d={0};
    rpm_suspend_suppliers(&d); CHECK(!locked);
    for (int m=0;m<16;m++) {
        d.links.suppliers=link;
        for (int i=0;i<4;i++) {
            link[i].next=i==3?NULL:&link[i+1]; link[i].supplier=i;
            link[i].flags=2|((m>>i)&1)*4; link[i].releases=calls[i]=0;
        }
        __rpm_put_suppliers(&d,false);
        for (int i=0;i<4;i++) CHECK(link[i].releases==((m>>i)&1) && !calls[i]);
        __rpm_put_suppliers(&d,true); rpm_suspend_suppliers(&d);
        for (int i=0;i<4;i++) CHECK(link[i].releases==2*((m>>i)&1) && calls[i]==link[i].releases);
        CHECK(!locked);
    }
    return 0;
}
''')

    def test_autosuspend(self):
        self.run_c('''
struct device { struct { int use_autosuspend, autosuspend_delay; u64 last_busy; } power; };
static struct device d;
static int barriers;
#define NSEC_PER_MSEC 1000000
#define smp_rmb() do { barriers++; d.power.last_busy=100; } while (0)
#define ktime_get_mono_fast_ns() 1000099ULL
''' + extract(PM, 'u64 pm_runtime_autosuspend_expiration(') + '''
int check(void) {
    CHECK(!pm_runtime_autosuspend_expiration(&d) && !barriers);
    d.power.use_autosuspend=1; d.power.autosuspend_delay=-1;
    CHECK(!pm_runtime_autosuspend_expiration(&d) && !barriers);
    d.power.autosuspend_delay=1;
    CHECK(pm_runtime_autosuspend_expiration(&d)==1000100 && barriers==1);
    d.power.autosuspend_delay=0; CHECK(!pm_runtime_autosuspend_expiration(&d)); return 0;
}
''')

    def test_newidle(self):
        self.run_c(MASKS + '''
#define CPU_NEWLY_IDLE 2
struct rq { unsigned nr_running,ttwu_pending; };
struct sched_group { int mask,cpu; };
struct sched_domain { struct sched_group *groups; };
struct lb_env { struct sched_domain *sd; int dst_cpu,cpus,idle; struct rq *dst_rq; };
#define group_balance_mask(s) ((s)->mask)
#define group_balance_cpu(s) ((s)->cpu)
''' + extract(FAIR, 'static int should_we_balance(') + '''
int check(void) {
    struct sched_group g={15,1}; struct sched_domain sd={&g}; struct rq r={0};
    struct lb_env e={&sd,1,0,CPU_NEWLY_IDLE,&r};
    for(int m=0;m<16;m++) for(int busy=0;busy<4;busy++) {
        e.cpus=m; r.nr_running=busy&1; r.ttwu_pending=busy>>1;
        CHECK(should_we_balance(&e)==((m&2) && !busy));
    }
    e.idle=0; idle_mask=3; CHECK(!should_we_balance(&e));
    idle_mask=2; CHECK(should_we_balance(&e)); idle_mask=0; CHECK(should_we_balance(&e)); return 0;
}
''')

    def test_eas(self):
        self.run_c(MASKS + '''
struct task_struct { int cpus_ptr; };
struct perf_domain { unsigned mask; struct perf_domain *next; };
struct root_domain { struct perf_domain *pd; int overutilized; };
struct sched_domain { struct sched_domain *parent; };
struct cpuidle_state { unsigned exit_latency; };
struct rq { struct root_domain *rd; int nr_running; unsigned long hi; };
static struct sched_domain domain, *sd_asym_cpucapacity=&domain;
static struct rq queues[4]; static int locks, vendor, clamp, ls, tested;
static int energy_hook, baselines;
#define trace_android_vh_em_cpu_energy_enabled() energy_hook
static unsigned long util_by_cpu[4], costs[4];
#define cpu_rq(i) (&queues[i])
#define smp_processor_id() 0
#define sync_entity_load_avg(p) ((void)0)
#define trace_android_rvh_find_energy_efficient_cpu(p,prev,sync,n) (*(n)=vendor)
#define rcu_read_lock() (++locks)
#define rcu_read_unlock() (--locks)
#define rcu_dereference(p) (p)
#define this_cpu_ptr(p) (p)
#define sched_domain_span(s) 15
#define perf_domain_span(p) ((p)->mask)
#define task_fits_cpu(p,i) 1
#define task_util_est(p) 100
#define uclamp_latency_sensitive(p) ls
#define uclamp_boosted(p) 0
#define uclamp_is_used() clamp
#define UCLAMP_MIN 0
#define UCLAMP_MAX 1
#define uclamp_eff_value(p,v) ((v)?400UL:0UL)
#define uclamp_rq_is_idle(q) (!(q)->nr_running)
#define uclamp_rq_get(q,v) ((v)?(q)->hi:0UL)
#define idle_get_state(q) NULL
#define SCHED_CAPACITY_SCALE 1024UL
#define fits_capacity(u,c) ((u)*1280<(c)*1024)
#define capacity_of(i) 512UL
#define capacity_orig_of(i) 512UL
#define arch_scale_thermal_pressure(i) 0UL
#define cpu_util_next(i,p,d) util_by_cpu[i]
#define lsub_positive(p,v) (*(p)=*(p)>(v)?*(p)-(v):0)
static unsigned long compute_energy(struct task_struct *p,int cpu,struct perf_domain *pd) {
    if(cpu<0) { baselines++; return 100; }
    tested|=1<<cpu; return costs[cpu];
}
''' + extract(FAIR, 'static inline int util_fits_cpu(', 'static int find_energy_efficient_cpu(') + '''
int check(void) {
    struct perf_domain b={12,NULL},a={3,&b}; struct root_domain rd={&a,0};
    struct task_struct p={13}; queues[0].rd=&rd; vendor=INT_MAX; clamp=1;
    costs[0]=300; costs[2]=120; costs[3]=150;
    util_by_cpu[0]=100; util_by_cpu[2]=700; util_by_cpu[3]=800;
    CHECK(find_energy_efficient_cpu(&p,0,0)==2 && tested==5 && !locks);
    util_by_cpu[3]=200; tested=0;
    CHECK(find_energy_efficient_cpu(&p,0,0)==3 && tested==9);
    util_by_cpu[3]=800; clamp=0; tested=0;
    CHECK(find_energy_efficient_cpu(&p,0,0)==0 && tested==1);
    clamp=1; queues[2].nr_running=1; queues[2].hi=1024;
    CHECK(find_energy_efficient_cpu(&p,0,0)==3);
    costs[3]=90; CHECK(find_energy_efficient_cpu(&p,0,0)==0 && !locks);
    CHECK(baselines>0); baselines=0; ls=1; idle_mask=4;
    CHECK(find_energy_efficient_cpu(&p,0,0)==0);
    queues[2].nr_running=0; CHECK(find_energy_efficient_cpu(&p,0,0)==2);
    CHECK(!baselines && !locks);
    energy_hook=1; CHECK(find_energy_efficient_cpu(&p,0,0)==2 && baselines==2);
    energy_hook=0; idle_mask=0; p.cpus_ptr=12;
    /* A fitting capped CPU beats an excluded or non-fitting previous CPU. */
    CHECK(find_energy_efficient_cpu(&p,0,0)==2);
    CHECK(find_energy_efficient_cpu(&p,3,0)==3);
    queues[3].nr_running=1; queues[3].hi=1024;
    CHECK(find_energy_efficient_cpu(&p,3,0)==2);
    clamp=0; CHECK(find_energy_efficient_cpu(&p,0,0)==-1);
    CHECK(find_energy_efficient_cpu(&p,3,0)==3 && !locks);
    p.cpus_ptr=15;
    vendor=1; tested=0; CHECK(find_energy_efficient_cpu(&p,0,0)==1 && !tested && !locks);
    vendor=INT_MAX; rd.overutilized=1; CHECK(find_energy_efficient_cpu(&p,0,0)==-1 && !locks);
    return 0;
}
''')

    def test_menu_deadlines(self):
        self.run_c(MENU_FIXTURE + extract(MENU, 'static inline int which_bucket(',
                   'static inline int performance_multiplier(', 'static int menu_select(') + '''
int check(void) {
    for(int i=0;i<12;i++) menu_devices.correction_factor[i]=RESOLUTION*DECAY;
    dev.last_residency_ns=1; stopped=stop=true; limit=500000; typical=10;
    deadline=8000000; programmed=50000;
    CHECK(menu_select(&drv,&dev,&stop)==3 && stop);
    deadline=500000; programmed=8000000;
    CHECK(menu_select(&drv,&dev,&stop)==1);
    deadline=8000000; typical=1500; limit=50000;
    CHECK(menu_select(&drv,&dev,&stop)==1);
    limit=100000; CHECK(menu_select(&drv,&dev,&stop)==2);
    deadline=1800000; CHECK(menu_select(&drv,&dev,&stop)==1);
    stopped=false; typical=500; programmed=50000; deadline=8000000;
    CHECK(menu_select(&drv,&dev,&stop)==0 && !stop);
    programmed=500000; waiters=5; CHECK(menu_select(&drv,&dev,&stop)==0);
    drv.state_count=1; drv.states[0].flags=CPUIDLE_FLAG_POLLING; stop=true;
    CHECK(menu_select(&drv,&dev,&stop)==0 && !stop);
    return 0;
}
''')

    def test_teo_deadlines(self):
        self.run_c(TEO_FIXTURE + extract(TEO, 'static bool teo_time_ok(',
                   'static int teo_find_shallower_state(', 'static int teo_select(') + '''
int check(void) {
    dev.last_state_idx=-1; limit=500000;
    for(int i=0;i<8;i++) teo_cpus.intervals[i]=~0ULL;
    programmed=9000000; stopped=true;
    for(deadline=-1;deadline<=1;deadline++) {
        CHECK(teo_select(&drv,&dev,&stop)==0);
        CHECK(teo_cpus.sleep_length_ns==(deadline>0?1:0));
    }
    deadline=500000; programmed=-1; stopped=false; stop=true;
    CHECK(teo_select(&drv,&dev,&stop)==0 && !stop);
    CHECK(teo_cpus.sleep_length_ns==500000); return 0;
}
''')

    def test_teo_latency(self):
        self.run_c(TEO_FIXTURE + extract(TEO, 'static bool teo_time_ok(',
                   'static int teo_find_shallower_state(', 'static int teo_select(') + '''
int check(void) {
    dev.last_state_idx=-1; deadline=programmed=8000000; stopped=true;
    for(int i=0;i<8;i++) teo_cpus.intervals[i]=~0ULL;
    for(int mask=0;mask<16;mask++) {
        for(int i=0;i<4;i++) dev.states_usage[i].disable=!!(mask&(1<<i));
        for(limit=0;limit<=201000;limit+=1000) {
            int first=-1,want=-1;
            for(int i=0;i<4;i++) if(!dev.states_usage[i].disable) {
                if(first<0) first=i;
                if(drv.states[i].exit_latency_ns<=limit) want=i;
            }
            if(want<0) want=first<0?0:first;
            CHECK(teo_select(&drv,&dev,&stop)==want);
        }
    }
    return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
