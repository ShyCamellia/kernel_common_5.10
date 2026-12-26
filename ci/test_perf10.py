#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Hosted tests of scheduler function bodies with deterministic callbacks."""
import ctypes
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

SCHED = Path(__file__).resolve().parents[1] / 'kernel/sched'


def bodies(file, *names):
    src = (SCHED / file).read_text()
    return '\n'.join(re.search(r'^[\w ]+\b' + name + r'\([^;{}]*\)\n\{.*?^\}',
                               src, re.M | re.S)[0] for name in names) + '\n'


COMMON = r'''
typedef unsigned long long u64;
typedef unsigned int u32;
typedef _Bool bool;
#define true 1
#define false 0
#define NULL ((void *)0)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define static_branch_unlikely(p) (*(p))
#define static_branch_likely(p) (*(p))
#define WRITE_ONCE(x,v) ((x)=(v))
'''

PSI = r'''
enum psi_res { PSI_IO, PSI_MEM, PSI_CPU };
enum psi_states { PSI_IO_SOME, PSI_IO_FULL, PSI_MEM_SOME, PSI_MEM_FULL,
                  PSI_CPU_SOME, PSI_NONIDLE, NR_PSI_STATES };
enum psi_aggregators { PSI_AVGS, PSI_POLL };
struct psi_group_cpu {
    unsigned int seq, tasks[4]; u32 state_mask, times[6], times_prev[2][6]; u64 state_start;
};
struct psi_group {
    struct psi_group_cpu pcpu[2]; u64 total[2][5], avg_next_update;
    unsigned long avg[5][3]; unsigned poll_states;
} g;
static int clocks, retry, divisions;
#define per_cpu_ptr(p,c) (&(p)[c])
#define for_each_possible_cpu(i) for ((i)=0;(i)<2;(i)++)
#define read_seqcount_begin(p) (*(p))
#define read_seqcount_retry(p,s) (retry ? (retry=0, g.pcpu[0].state_mask=33, 1) : 0)
#define cpu_clock(c) (++clocks,100ULL)
#define nsecs_to_jiffies(n) ((n)/10)
#define div_u64(n,d) (++divisions,(n)/(d))
static void copy(void *d, const void *s, unsigned n) {
    for(unsigned i=0;i<n;i++) ((unsigned char *)d)[i]=((const unsigned char *)s)[i];
}
#define memcpy copy
'''


class Scheduler(unittest.TestCase):
    def run_c(self, body):
        src = COMMON + body
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'test.so'
            subprocess.run([os.environ.get('CC', 'cc'), '-O2', '-shared', '-fPIC', '-nostdlib',
                            '-x', 'c', '-', '-o', lib], text=True, input=src, check=True)
            line = ctypes.CDLL(str(lib)).verify()
            if line:
                self.fail(f'line {line}: {src.splitlines()[line - 1]}')

    def test_psi_changes(self):
        self.run_c(PSI + r'''
static int psi_bug, polls, wakes;
static int __ffs(unsigned x) { int i=0; while (!(x&1)) { i++; x>>=1; } return i; }
#define write_seqcount_begin(p) (++*(p))
#define write_seqcount_end(p) (++*(p))
#define record_times(...) ((void)0)
#define printk_deferred(...) ((void)0)
#define test_states(a) ((a)[3] ? 1 : 0)
#define psi_schedule_poll_work(...) (++polls)
#define delayed_work_pending(p) 0
#define schedule_delayed_work(...) (++wakes)
''' + bodies('psi.c', 'psi_group_change') + r'''
int verify(void) {
    g.poll_states=1;
    for(unsigned a=0;a<16;a++) for(unsigned b=0;b<16;b++) {
        for(int i=0;i<4;i++) g.pcpu[0].tasks[i]=1;
        polls=wakes=0;
        psi_group_change(&g,0,a,b,true);
        for(int i=0;i<4;i++) CHECK(g.pcpu[0].tasks[i]==1-((a>>i)&1)+((b>>i)&1));
        CHECK(!psi_bug && polls==!!g.pcpu[0].tasks[3] && wakes==1);
    }
    psi_group_change(&g,1,8,0,false);
    CHECK(psi_bug && !g.pcpu[1].tasks[3] && g.pcpu[1].seq==2 && wakes==1);
    return 0;
}
''')

    def test_psi_sample(self):
        self.run_c(PSI + bodies('psi.c', 'get_recent_times', 'collect_percpu_times') + r'''
int verify(void) {
    u32 changed=0;
    g.pcpu[0].times[0]=3; g.pcpu[0].times[5]=7;
    collect_percpu_times(&g,PSI_AVGS,&changed);
    CHECK(changed==33 && !clocks && !divisions && !g.total[0][0]);
    CHECK(g.pcpu[0].times_prev[0][0]==3);
    g.pcpu[0].state_start=80; retry=1;
    g.pcpu[1].times[0]=5; g.pcpu[1].times[5]=10;
    collect_percpu_times(&g,PSI_AVGS,&changed);
    CHECK(clocks==1 && changed==33 && g.total[0][0]==15);
    collect_percpu_times(&g,PSI_POLL,NULL);
    CHECK(g.total[1][0]==17 && g.total[0][0]==15);
    return 0;
}
''')

    def test_psi_report(self):
        self.run_c(PSI + r'''
struct seq_file { int n; unsigned long avg[2]; u64 total[2]; };
static int psi_disabled, locked;
#define EOPNOTSUPP 95
#define mutex_lock(x) (locked=1)
#define mutex_unlock(x) do { locked=0; g.avg[0][0]=999; g.total[0][1]=0; } while (0)
#define sched_clock() 1
#define collect_percpu_times(...) ((void)0)
#define update_averages(...) 2
#define NSEC_PER_USEC 1000
#define LOAD_INT(x) (x)
#define LOAD_FRAC(x) 0
#define seq_printf(m,f,label,a,b,c,d,e,h,t) do { (m)->avg[(m)->n]=(a)+locked; \
    (m)->total[(m)->n++]=(t); } while (0)
''' + bodies('psi.c', 'psi_show') + r'''
int verify(void) {
    struct seq_file out={0}; g.avg[0][0]=42; g.total[0][1]=37000;
    CHECK(!psi_show(&out,&g,PSI_IO));
    CHECK(out.n==2 && out.avg[0]==42 && out.total[1]==37);
    out.n=0; CHECK(!psi_show(&out,&g,PSI_CPU) && out.n==1);
    psi_disabled=1; CHECK(psi_show(&out,&g,PSI_MEM)==-95);
    return 0;
}
''')

    def test_util_est(self):
        self.run_c(r'''
struct util_est { unsigned int enqueued, ewma; };
struct task_struct {
    struct { struct { struct util_est util_est; unsigned long runnable_avg; } avg; } se;
} p;
struct cfs_rq { int unused; } rq;
static int UTIL_EST=1, UTIL_EST_FASTUP=1, override, reads, traces;
static unsigned sample;
#define UTIL_AVG_UNCHANGED 0x80000000U
#define UTIL_EST_MARGIN 10
#define UTIL_EST_WEIGHT_SHIFT 2
#define sched_feat(f) (f)
#define task_util(p) (++reads,sample)
#define capacity_orig_of(c) 512
#define READ_ONCE(x) (x)
#define trace_android_rvh_util_est_update(c,p,s,r) (*(r)=override)
#define trace_sched_util_est_se_tp(x) (++traces)
''' + bodies('fair.c', 'within_margin', 'util_est_update') + r'''
int verify(void) {
    struct util_est *u=&p.se.avg.util_est;
    u->ewma=800; sample=500; override=1;
    util_est_update(&rq,&p,true); override=0; util_est_update(&rq,&p,false);
    CHECK(!reads && !traces);

    /* A downward sample above capacity is still valid and must decay EWMA. */
    sample=513; p.se.avg.runnable_avg=0;
    util_est_update(&rq,&p,true);
    CHECK(reads==1 && traces==1 && u->ewma==728 &&
          u->enqueued==(513|UTIL_AVG_UNCHANGED));

    /* Unchanged activations remain a no-op. */
    util_est_update(&rq,&p,true); CHECK(reads==1 && traces==1);

    /* Demand still covers the estimate: preserve contention protection. */
    u->enqueued=500; u->ewma=800; p.se.avg.runnable_avg=810; sample=500;
    util_est_update(&rq,&p,true);
    CHECK(reads==2 && traces==2 && u->ewma==800 &&
          u->enqueued==(500|UTIL_AVG_UNCHANGED));

    /* FASTUP publishes growth before the slow-path capacity guard. */
    u->enqueued=400; u->ewma=300; p.se.avg.runnable_avg=0; sample=900;
    util_est_update(&rq,&p,true);
    CHECK(reads==3 && traces==3 && u->ewma==900 &&
          u->enqueued==(900|UTIL_AVG_UNCHANGED));

    /* Without FASTUP, reject above-capacity growth without a write. */
    UTIL_EST_FASTUP=0; u->enqueued=400; u->ewma=300;
    util_est_update(&rq,&p,true);
    CHECK(reads==4 && traces==3 && u->ewma==300 && u->enqueued==400);
    sample=512; util_est_update(&rq,&p,true);
    CHECK(reads==5 && traces==4 && u->ewma==353 &&
          u->enqueued==(512|UTIL_AVG_UNCHANGED));
    UTIL_EST=0; u->enqueued=512; sample=200;
    util_est_update(&rq,&p,true);
    CHECK(reads==5 && traces==4 && u->ewma==353 && u->enqueued==512);

    /* A former burst must not survive recurring light contention. */
    UTIL_EST=UTIL_EST_FASTUP=1;
    u->ewma=800; sample=500; p.se.avg.runnable_avg=600;
    for (int i=0; i<32; i++) {
        unsigned prev=u->ewma;
        u->enqueued=sample;
        util_est_update(&rq,&p,true);
        CHECK(u->ewma==(3*prev+600)/4 && u->ewma>=600);
        CHECK(u->enqueued==(sample|UTIL_AVG_UNCHANGED));
        CHECK(reads==6+i && traces==5+i);
    }
    CHECK(u->ewma==600);
    /* Exercise both sides of the margin and the previous estimate. */
    for (unsigned run=0; run<=1024; run++) {
        u->ewma=800; u->enqueued=500; p.se.avg.runnable_avg=run;
        util_est_update(&rq,&p,true);
        unsigned target=run<=510 ? 500 : (run<800 ? run : 800);
        CHECK(u->ewma==(2400+target)/4);
        CHECK(u->enqueued==(500|UTIL_AVG_UNCHANGED));
    }
    /* A new burst still gets the immediate FASTUP response. */
    sample=950; u->enqueued=500;
    util_est_update(&rq,&p,true);
    CHECK(u->ewma==950 && u->enqueued==(950|UTIL_AVG_UNCHANGED));
    return 0;
}
''')

    def test_deadline(self):
        self.run_c(r'''
struct cpumask { unsigned long bits[2]; } span, active_cpus, allowed, free_mask, dst;
struct root_domain { struct cpumask *span; } domain;
struct rq { struct root_domain *rd; } rq;
struct task_struct { struct sched_dl_entity { int deadline; } dl; struct cpumask *cpus_ptr; } p;
struct cpudl { struct cpumask *free_cpus; struct { int cpu, dl; } elements[1]; } cp;
static int sched_asym_cpucapacity=1, fit, width=32;
#define cpu_rq(i) (&rq)
#define cpu_active_mask (&active_cpus)
#define RCU_LOCKDEP_WARN(...) ((void)0)
#define nr_cpumask_bits width
#define small_const_nbits(n) ((n)<=64)
#define cpumask_bits(m) ((m)->bits)
#define V(m) ((m)->bits[0])
#define cpumask_subset(a,b) (!(V(a)&~V(b)))
static int weight(unsigned x) { int n=0; while(x) { x&=x-1; n++; } return n; }
#define cpumask_weight(m) weight(V(m))
#define bitmap_weight(x,w) weight(*(x))
#define for_each_cpu(i,m) for((i)=0;(i)<8;(i)++) if ((V(m)>>(i))&1)
#define for_each_cpu_and(i,a,b) for_each_cpu(i,a) if ((V(b)>>(i))&1)
#define cpumask_and(d,a,b) (V(d)=V(a)&V(b))
#define dl_task_fits_capacity(p,c) (fit&(1<<(c)))
#define __cpumask_clear_cpu(c,m) (V(m)&=~(1UL<<(c)))
#define __cpumask_set_cpu(c,m) (V(m)|=1UL<<(c))
#define cpumask_empty(m) (!V(m))
#define cpumask_test_cpu(c,m) (V(m)&(1UL<<(c)))
#define capacity_orig_of(c) (1U+(c)/4)
#define task_cpu(p) 5
#define WARN_ON(x) ((void)0)
#define dl_time_before(a,b) ((a)<(b))
#define dl_cpuset_cpumask_can_shrink(a,b) 0
''' + bodies('core.c', 'cpuset_cpumask_can_shrink') + bodies('deadline.c', 'dl_bw_cpus') +
                    bodies('cpudeadline.c', 'cpudl_maximum', 'cpudl_find') + r'''
int verify(void) {
    rq.rd=&domain; domain.span=&span;
    for(width=32;width<=128;width*=4) for(unsigned a=0;a<256;a++) {
        V(&span)=a;
        CHECK(cpuset_cpumask_can_shrink(&span,cpu_active_mask)==!a);
        for(unsigned b=0;b<256;b++) {
            V(cpu_active_mask)=b; CHECK(dl_bw_cpus(0)==weight(a&b));
        }
    }
    cp.free_cpus=&free_mask; p.cpus_ptr=&allowed; V(&allowed)=255;
    V(&free_mask)=0xf3; fit=0x13;
    CHECK(cpudl_find(&cp,&p,&dst) && V(&dst)==0x13);
    fit=0; CHECK(cpudl_find(&cp,&p,&dst) && V(&dst)==32);
    V(&free_mask)=0; cp.elements[0].cpu=2; cp.elements[0].dl=10;
    CHECK(cpudl_find(&cp,&p,&dst) && V(&dst)==4);
    CHECK(cpudl_find(&cp,&p,NULL));
    p.dl.deadline=10; CHECK(!cpudl_find(&cp,&p,&dst) && !V(&dst));
    return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
