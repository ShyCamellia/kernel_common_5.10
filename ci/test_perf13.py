# SPDX-License-Identifier: GPL-2.0
"""Exercise Perf13 kernel functions with deterministic, single-threaded mocks."""
import ctypes
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def functions(path, *names):
    text = (ROOT / 'kernel' / path).read_text()
    out = []
    for name in names:
        start = re.search(r'^(?:static |void |int )[^;{}\n]*?\b' + name + r'\([^;{}]*?\n\{', text, re.M)
        if not start:
            start = re.search(r'^static [^;{}\n]+\n' + name + r'\([^;{}]*?\n\{', text, re.M)
        if not start:
            raise ValueError(name)
        out.append(text[start.start():text.index('\n}', start.end()) + 2])
    return '\n'.join(out) + '\n'


COMMON = '''
#define NULL ((void *)0)
#define bool _Bool
#define true 1
#define false 0
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define WRITE_ONCE(x,v) ((x)=(v))
'''
LIST = '''
struct list_head { struct list_head *next; };
#define READ_ONCE(x) (x)
#define list_entry(p,t,m) ((t *)((char *)(p) - __builtin_offsetof(t,m)))
#define list_first_entry(p,t,m) list_entry((p)->next,t,m)
#define list_empty(p) ((p)->next == (p))
''' + re.search(r'^#define list_first_entry_or_null\(.*?^\}\)',
                (ROOT / 'include/linux/list.h').read_text(), re.M | re.S)[0] + '\n'


class Concurrency(unittest.TestCase):
    def run_c(self, code):
        with tempfile.TemporaryDirectory() as d:
            obj = str(Path(d) / 'check.so')
            src = Path(d) / 'check.c'
            src.write_text(COMMON + code)
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-shared', '-nostdlib',
                            '-fPIC', '-o', obj, str(src)], check=True)
            line = ctypes.CDLL(obj).check()
            self.assertEqual(line, 0, f'C check failed on line {line}')

    def test_rcu_batch(self):
        self.run_c('''
/* Model channel pointers as integer ownership tokens. */
#undef NULL
#define NULL 0
#define KFREE_N_BATCHES 2
#define FREE_N_CHANNELS 2
struct kfree_rcu_cpu_work { int bkvhead_free[2], head_free, rcu_work; };
struct kfree_rcu_cpu { int bkvhead[2], head, count; struct kfree_rcu_cpu_work krw_arr[2]; };
#define lockdep_assert_held(p) ((void)0)
static int calls, slot;
#define queue_rcu_work(w,p) (calls++, slot=*(p))
''' + functions('rcu/tree.c', 'need_offload_krc', 'need_wait_for_krwp_work',
                'queue_kfree_rcu_work') + '''
int check(void) {
    for (int mask=0; mask<512; mask++) {
        struct kfree_rcu_cpu c;
        int src=mask&7, a=(mask>>3)&7, b=mask>>6;
        int want=!src ? -1 : !a ? 0 : !b ? 1 : -1;
        c.bkvhead[0]=src&1; c.bkvhead[1]=src&2; c.head=src&4; c.count=src;
        for (int i=0;i<2;i++) {
            struct kfree_rcu_cpu_work *w=&c.krw_arr[i]; int busy=i?b:a;
            w->bkvhead_free[0]=busy&1; w->bkvhead_free[1]=busy&2;
            w->head_free=busy&4; w->rcu_work=i;
        }
        calls=0; slot=-1;
        CHECK(queue_kfree_rcu_work(&c)==(!src || want>=0));
        CHECK(calls==(want>=0) && slot==want);
        int left=want>=0?0:src;
        CHECK(c.count==left && c.bkvhead[0]==(left&1) && c.bkvhead[1]==(left&2) && c.head==(left&4));
        for (int i=0;i<2;i++) {
            struct kfree_rcu_cpu_work *w=&c.krw_arr[i]; int value=i==want?src:i?b:a;
            CHECK(w->bkvhead_free[0]==(value&1) && w->bkvhead_free[1]==(value&2) && w->head_free==(value&4));
        }
        queue_kfree_rcu_work(&c); CHECK(calls==(want>=0));
    }
    return 0;
}
''')

    def test_hrtimer_order(self):
        self.run_c('''
struct hrtimer_clock_base { int n; };
struct hrtimer_cpu_base { struct hrtimer_clock_base clock_base[32]; };
static unsigned __ffs(unsigned x) { unsigned n=0; while (!(x&1)) { x>>=1; n++; } return n; }
''' + functions('time/hrtimer.c', '__next_base') + '''
int check(void) {
    struct hrtimer_cpu_base cpu;
    for (unsigned m=0;m<65536;m++) {
        unsigned bits=m | (m<<16);
        for (int i=0;i<32;i++) if (bits & (1U<<i)) {
            unsigned before=bits;
            CHECK(__next_base(&cpu,&bits)==&cpu.clock_base[i]);
            CHECK(bits==(before^(1U<<i)));
        }
        CHECK(!bits && !__next_base(&cpu,&bits));
    }
    return 0;
}
''')

    def test_wheel_migration(self):
        self.run_c('''
#define NR_BASES 2
#define WHEEL_SIZE 576
struct timer_base { int running_timer, vectors[WHEEL_SIZE]; unsigned long pending_map[9]; };
static struct timer_base timer_bases[2], dst[2];
static int locks, moved, last, bad;
#define per_cpu_ptr(p,c) (p)
#define get_cpu_ptr(p) (dst+b)
#define put_cpu_ptr(p) ((void)0)
#define BUG_ON(x) do { if (x) bad=1; } while(0)
#define cpu_online(c) 0
#define raw_spin_lock_irq(p) (locks++)
#define raw_spin_lock_nested(p,n) (locks++)
#define raw_spin_unlock(p) (locks--)
#define raw_spin_unlock_irq(p) (locks--)
#define forward_timer_base(p) (last=-1)
#define for_each_set_bit(i,m,n) for ((i)=0;(i)<(n);(i)++) if ((m)[(i)/64]&(1UL<<((i)%64)))
#define bitmap_zero(m,n) do { for(int k=0;k<9;k++) (m)[k]=0; } while(0)
static void migrate_timer_list(struct timer_base *d, int *src) {
    int idx=*src-1;
    if (locks!=2 || idx<=last || idx<0 || idx>=WHEEL_SIZE) { bad=1; return; }
    d->vectors[idx]=*src; *src=0; last=idx; moved++;
}
''' + functions('time/timer.c', 'timers_dead_cpu') + '''
int check(void) {
    for (int step=0;step<=65;step++) {
        int count=0; moved=0;
        for (int b=0;b<2;b++) for (int i=0;i<WHEEL_SIZE;i++) {
            dst[b].vectors[i]=0;
            if (step && ((i+b)%step==0 || i==575)) {
                timer_bases[b].pending_map[i/64]|=1UL<<(i%64);
                timer_bases[b].vectors[i]=i+1; count++;
            }
        }
        CHECK(!timers_dead_cpu(3) && !bad && !locks && moved==count);
        for (int b=0;b<2;b++) for (int i=0;i<WHEEL_SIZE;i++) {
            CHECK(!timer_bases[b].vectors[i] && !timer_bases[b].pending_map[i/64]);
            CHECK(dst[b].vectors[i]==(step && ((i+b)%step==0 || i==575)?i+1:0));
        }
    }
    return 0;
}
''')

    def test_scheduled(self):
        self.run_c(LIST + '''
struct work_struct { int id; struct list_head entry; };
struct worker { struct list_head scheduled; };
static struct work_struct extra;
static int order;
static void process_one_work(struct worker *w, struct work_struct *job) {
    order=order*10+job->id; w->scheduled.next=job->entry.next;
    if (job->id==1) { extra.entry.next=w->scheduled.next; w->scheduled.next=&extra.entry; }
}
''' + functions('workqueue.c', 'process_scheduled_works') + '''
int check(void) {
    struct worker w; struct work_struct a,b;
    w.scheduled.next=&w.scheduled; process_scheduled_works(&w); CHECK(!order);
    a.id=1; b.id=2; extra.id=3; w.scheduled.next=&a.entry;
    a.entry.next=&b.entry; b.entry.next=&w.scheduled;
    process_scheduled_works(&w); CHECK(order==132 && list_empty(&w.scheduled)); return 0;
}
''')

    def test_activation(self):
        self.run_c(LIST + '''
struct work_struct { int data; struct list_head entry; };
struct worker_pool { int watchdog_ts; struct list_head worklist; };
struct pool_workqueue { struct worker_pool *pool; int nr_active; struct list_head delayed_works; };
static int traced;
#define jiffies 123
#define trace_workqueue_activate_work(w) (traced++)
#define move_linked_works(w,h,n) ((h)->next=&(w)->entry)
#define work_data_bits(w) (&(w)->data)
#define __clear_bit(bit,p) (*(p)&=~1)
''' + functions('workqueue.c', 'pwq_activate_delayed_work', 'pwq_activate_first_delayed') + '''
int check(void) {
    struct worker_pool p; struct pool_workqueue q; struct work_struct a,b;
    q.pool=&p; q.nr_active=0; q.delayed_works.next=&a.entry;
    p.worklist.next=&p.worklist; a.data=b.data=3;
    pwq_activate_first_delayed(&q);
    CHECK(a.data==2 && p.watchdog_ts==123 && p.worklist.next==&a.entry);
    p.watchdog_ts=9; pwq_activate_delayed_work(&q,&b);
    CHECK(b.data==2 && p.watchdog_ts==9 && traced==2 && q.nr_active==2); return 0;
}
''')

    def test_swake(self):
        self.run_c(LIST + '''
struct swait_queue { int task; struct list_head task_list; };
struct swait_queue_head { struct list_head task_list; };
static int order;
static struct list_head *head;
static int wake_up_process(int t) { order=order*10+t; return t&1; }
static void list_del_init(struct list_head *e) { head->next=e->next; e->next=e; }
''' + functions('sched/swait.c', 'swake_up_first', 'swake_up_locked', 'swake_up_all_locked') + '''
int check(void) {
    struct swait_queue_head q; struct swait_queue w[3];
    head=&q.task_list; head->next=head; swake_up_locked(&q); CHECK(!order);
    for (int i=2;i>=0;i--) {
        w[i].task=i+1; w[i].task_list.next=head->next; head->next=&w[i].task_list;
    }
    swake_up_locked(&q); CHECK(order==1 && head->next==&w[1].task_list);
    swake_up_all_locked(&q); CHECK(order==123 && list_empty(head));
    for (int i=0;i<3;i++) CHECK(list_empty(&w[i].task_list)); return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
