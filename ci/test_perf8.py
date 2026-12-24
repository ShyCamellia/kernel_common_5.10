#!/usr/bin/env python3
"""Run actual 5.10 functions with deterministic mocks, not a concurrency test."""
import ctypes
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

MM = Path(__file__).resolve().parents[1] / 'mm'


def functions(filename, *names):
    source = (MM / filename).read_text()
    parts = []
    for name in names:
        pattern = rf'^[\w *]+\b{name}\([^;{{}}]*\)\n\{{\n.*?^\}}'
        parts.append(re.findall(pattern, source, re.M | re.S)[-1])
    return '\n'.join(parts)


COMMON = r'''
typedef _Bool bool;
#define true 1
#define false 0
#define NULL ((void *)0)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define data_race(x) (x)
#define unlikely(x) (x)
#define likely(x) (x)
#define mutex_trylock(x) 1
#define mutex_lock(x) ((void)0)
#define mutex_unlock(x) ((void)0)
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
'''


class Memory(unittest.TestCase):
    def check_c(self, code):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'test.so'
            src = COMMON + code
            subprocess.run([os.getenv('CC', 'cc'), '-shared', '-nostdlib', '-fPIC',
                            '-x', 'c', '-', '-o', lib], input=src, text=True, check=True)
            line = ctypes.CDLL(str(lib)).verify()
            if line:
                self.fail(f'line {line}: {src.splitlines()[line - 1]}')

    def test_charge(self):
        self.check_c(r'''
struct page_counter {
    long usage, min_usage, low_usage, children_min_usage, children_low_usage;
    unsigned long min, low, max, watermark, failcnt;
    struct page_counter *parent;
};
#define min(a,b) ((a)<(b)?(a):(b))
#define atomic_long_read(p) (*(p))
#define atomic_long_add(n,p) (*(p)+=(n))
#define atomic_long_add_return(n,p) atomic_long_add(n,p)
#define atomic_long_sub(n,p) (*(p)-=(n))
#define atomic_long_sub_return(n,p) atomic_long_sub(n,p)
#define WARN_ON_ONCE(x) ((void)(x))
static long atomic_long_xchg(long *p,long v) { long old=*p; *p=v; return old; }
''' + functions('page_counter.c', 'propagate_protected_usage', 'page_counter_cancel',
                'page_counter_try_charge', 'page_counter_uncharge') + r'''
int verify(void) {
    for (int limit=0; limit<=3; ++limit) {
        struct page_counter c[3]={0}, *failed=NULL;
        for (int i=0;i<3;i++) {
            c[i].max = i==limit ? 3 : 100;
            c[i].min=2; c[i].low=7;
            if (i<2) c[i].parent=&c[i+1];
        }
        CHECK(page_counter_try_charge(c, 1, &failed));
        CHECK(page_counter_try_charge(c, 4, &failed)==(limit==3));
        if (limit<3) CHECK(failed==c+limit && failed->failcnt==1);
        long n=limit==3 ? 5 : 1;
        for (int i=0;i<3;i++) {
            CHECK(c[i].usage==n);
            if (i) CHECK(c[i].children_min_usage==min(n,2) && c[i].children_low_usage==n);
        }
        page_counter_uncharge(c,n);
        for (int i=0;i<3;i++)
            CHECK(!c[i].usage && !c[i].children_min_usage && !c[i].children_low_usage);
    }
    return 0;
}
''')

    def test_stock(self):
        self.check_c(r'''
#define PAGE_SIZE 4096
#define PAGE_SHIFT 12
struct mem_cgroup { int css; } root, other;
struct obj_cgroup { int refs, nr_charged_bytes; struct mem_cgroup *group; };
struct memcg_stock_pcp {
    struct obj_cgroup *cached_objcg;
    struct mem_cgroup *cached;
    unsigned int nr_bytes, nr_pages;
} local;
static int adds, swaps, pages, drains, lookups, invalid;
#define local_irq_save(x) ((x)=0)
#define local_irq_restore(x) ((void)(x))
#define this_cpu_ptr(x) (&local)
#define obj_cgroup_get(o) ((o)->refs++)
#define obj_cgroup_put(o) do { invalid += !!local.cached_objcg; (o)->refs--; } while (0)
#define obj_cgroup_memcg(o) (++lookups,(o)->group)
#define css_tryget(x) 1
#define css_put(x) ((void)0)
#define __memcg_kmem_uncharge(m,n) (pages+=(n))
#define atomic_add(n,p) (++adds,*(p)+=(n))
#define atomic_read(p) (*(p))
static int atomic_xchg(int *p,int v) { int old=*p; *p=v; swaps++; return old; }
#define mem_cgroup_is_descendant(a,b) ((a)==(b))
#define get_cpu() 0
#define put_cpu() ((void)0)
#define for_each_online_cpu(i) for ((i)=0;(i)<1;(i)++)
#define per_cpu(s,i) local
#define test_and_set_bit(b,f) 0
#define drain_local_stock(w) (++drains)
#define schedule_work_on(i,w) (++drains)
''' + functions('memcontrol.c', 'consume_obj_stock', 'drain_obj_stock',
                'obj_stock_flush_required', 'refill_obj_stock', 'drain_all_stock') + r'''
int verify(void) {
    struct obj_cgroup obj={0,0,&root};
    for (int i=0;i<16;i++) {
        local.cached=i&1 ? &root : &other;
        local.nr_pages=!!(i&2);
        local.cached_objcg=i&4 ? &obj : NULL;
        obj.group=i&8 ? &root : &other;
        drains=lookups=0;
        drain_all_stock(&root);
        CHECK(drains==((i&3)==3 || (i&12)==12));
        CHECK(lookups==((i&3)!=3 && (i&4)!=0));
    }
    local.cached_objcg=NULL;
    for (int n=0;n<=8193;n++) {
        adds=swaps=pages=0;
        obj.nr_charged_bytes=n%17;
        refill_obj_stock(&obj,n-n%17);
        CHECK(swaps==!!(n%17));
        if (n<=4096) {
            CHECK(local.cached_objcg==&obj && local.nr_bytes==n);
            CHECK(!consume_obj_stock(&obj,n+1));
            CHECK(consume_obj_stock(&obj,0));
        }
        drain_obj_stock(&local);
        CHECK(pages==n/4096 && adds==!!(n%4096));
        CHECK(obj.nr_charged_bytes==n%4096 && !obj.refs && !invalid);
        CHECK(!local.cached_objcg && !local.nr_bytes);
    }
    return 0;
}
''')

    def test_cluster(self):
        self.check_c(r'''
typedef unsigned long swp_entry_t, gfp_t;
struct page { int unused; } target;
struct blk_plug { int unused; };
struct vm_fault { struct vm_area_struct *vma; unsigned long address; };
struct inode { int unused; };
struct file { struct mapping { struct inode *host; } *f_mapping; };
struct swap_info_struct { int flags; struct file *swap_file; unsigned long max; } device;
static int width, queries, plugged, congested, poll, reads, drains;
#define swp_offset(e) (e)
#define swapin_nr_pages(o) width
#define swp_swap_info(e) (++queries,&device)
#define SWP_BLKDEV 1
#define SWP_FS_OPS 2
#define inode_read_congested(i) congested
#define blk_start_plug(p) (++plugged)
#define blk_finish_plug(p) (--plugged)
#define __read_swap_cache_async(e,g,v,a,b) (++reads,*(b)=false,&target)
#define put_page(p) ((void)0)
#define swap_readpage(p,b) ((void)0)
#define SetPageReadahead(p) ((void)0)
#define count_vm_event(x) ((void)0)
#define lru_add_drain() (++drains)
#define read_swap_cache_async(e,g,v,a,b) (poll=(b),&target)
''' + functions('swap_state.c', 'swap_cluster_readahead') + r'''
int verify(void) {
    struct vm_fault vmf={0}; struct mapping m={0}; struct file f={&m};
    device.max=11; device.flags=1; device.swap_file=&f;
    for (width=1;width<=8;width*=2) for (congested=0;congested<2;congested++) {
        for (int e=1;e<11;e++) {
            queries=reads=drains=0;
            CHECK(swap_cluster_readahead(e,0,&vmf)==&target);
            CHECK(queries==(width>1) && !plugged && poll==(width==1 || congested));
            int count=0;
            for (int i=1;i<11;i++) if (i/width==e/width) count++;
            CHECK(reads==(poll ? 0 : count) && drains==!poll);
        }
    }
    return 0;
}
''')

    def test_drains(self):
        self.check_c(r'''
typedef struct cpumask { unsigned bits; } cpumask_t;
struct work_struct { int cpu; };
struct pcpu_drain { struct work_struct work; struct zone *zone; } pcpu_drain[4];
struct per_cpu_pageset { struct { int count; } pcp; } sets[2][4];
struct zone { struct per_cpu_pageset (*pageset)[4]; } zones[2];
static struct work_struct lru_add_drain_work[4];
static unsigned online, pending, queued, flushed, local_calls, buffers;
#define WARN_ON_ONCE(x) 0
#define WARN_ON(x) 0
#define cpumask_clear(m) ((m)->bits=0)
#define __cpumask_set_cpu(i,m) ((m)->bits|=1u<<(i))
#define for_each_cpu(i,m) for((i)=0;(i)<4;(i)++) if ((m)->bits & (1u<<(i)))
#define for_each_online_cpu(i) for((i)=0;(i)<4;(i)++) if (online & (1u<<(i)))
#define for_each_populated_zone(z) for ((z)=zones;(z)<zones+2;(z)++)
#define per_cpu_ptr(v,i) (&(*(v))[i])
#define per_cpu(v,i) ((v)[i])
#define INIT_WORK(w,f) ((void)0)
#define queue_work_on(i,q,w) ((w)->cpu=(i),queued|=1u<<(i))
#define flush_work(w) (flushed|=1u<<(w)->cpu)
#define DEFINE_MUTEX(x) int x
#define smp_mb() ((void)0)
#define smp_load_acquire(p) (*(p))
#define pagevec_count(p) (pending & (1u<<cpu))
#define need_activate_page_drain(i) 0
#define has_bh_in_lru(i,x) (buffers & (1u<<(i)))
#define lru_add_drain() (++local_calls,pending &= ~1u)
''' + functions('page_alloc.c', 'drain_all_pages') + '\nstatic ' +
                     functions('swap.c', '__lru_add_drain_all') + r'''
int verify(void) {
    zones[0].pageset=&sets[0];
    zones[1].pageset=&sets[1];
    for (int present=15;present>=0;--present) for (online=15;online;online--) {
        for (int i=0;i<4;i++) {
            sets[0][i].pcp.count=present&(1<<i);
            sets[1][i].pcp.count=(i==2);
        }
        queued=flushed=0; drain_all_pages(NULL);
        CHECK(queued==(online&(present|4)) && flushed==queued);
        queued=flushed=0; drain_all_pages(zones);
        CHECK(queued==(online&present) && flushed==queued);
        if (!(online&1)) continue;
        for (int force=0;force<2;force++) for (buffers=0;buffers<2;buffers++) {
            queued=flushed=local_calls=0; pending=present;
            __lru_add_drain_all(force);
            CHECK(local_calls==!force && queued==flushed);
            CHECK(queued==(force ? online : online&((present&~1u)|buffers)));
        }
    }
    return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
