# SPDX-License-Identifier: GPL-2.0-only
"""Exercise both exported migration boundaries with real clock bookkeeping."""
import unittest

if __package__:
    from . import test_perf10 as harness
else:
    import test_perf10 as harness


PRE = r'''
typedef long long s64;
#define IS_ENABLED(x) (x)
#define unlikely(x) (x)
#define DEQUEUE_SLEEP 1
#define DEQUEUE_NOCLOCK 8
#define ENQUEUE_NOCLOCK 8
#define ENQUEUE_MIGRATED 64
#define TASK_ON_RQ_QUEUED 1
#define TASK_ON_RQ_MIGRATING 2
#define RQCF_ACT_SKIP 2
#define RQCF_UPDATED 4
static int rt_sched_class,other,irq,updates,errors,seen,seen_flags;
struct task_struct { int *sched_class; int on_rq; };
struct rq { unsigned clock_update_flags; u64 clock; struct task_struct *curr; int locked; };
#define lockdep_assert_held(l) do { if(!rq->locked) errors++; } while(0)
#define in_irq() irq
#define task_current(r,p) ((r)->curr==(p))
#define task_on_rq_migrating(p) ((p)->on_rq==TASK_ON_RQ_MIGRATING)
#define sched_feat(x) 1
#define SCHED_WARN_ON(x) do { if(x) errors++; } while(0)
#define sched_clock_cpu(x) 123ULL
#define update_rq_clock_task(r,d) do { if((d)!=23) errors++; updates++; } while(0)
static void observe(struct rq *r,int flags) {
    if(!(flags&8)) update_rq_clock(r);
    seen=r->clock;seen_flags=flags;
}
#define dequeue_task(r,p,f) observe(r,f)
#define enqueue_task(r,p,f) observe(r,f)
'''

CASES = r'''
int verify(void) {
    for(int bits=0;bits<1024;bits++) {
        int enqueue=bits&1, migrating=bits&2, rt=bits&4, current=bits&8;
        int flags=(bits&16)?8:0;
        unsigned state=(bits>>6)&15;
        irq=!!(bits&32);
        struct task_struct p={rt?&rt_sched_class:&other,migrating?2:1};
        struct rq r={state,100,current?&p:NULL,1};
        updates=errors=seen=seen_flags=0;
        int repair=ACTIVE && rt && irq && !current && state<2 && migrating;
        if(enqueue) {
            activate_task(&r,&p,flags);
            CHECK(p.on_rq==1 && seen_flags==(flags|(migrating?64:0)));
        } else {
            p.on_rq=1;
            if(!migrating) flags|=DEQUEUE_SLEEP;
            deactivate_task(&r,&p,flags);
            CHECK(p.on_rq==(migrating?2:0) && seen_flags==flags);
        }
        if(flags&8) {
            CHECK(!errors && updates==!!repair);
            CHECK(seen==(repair?123:100));
            CHECK(r.clock_update_flags==(repair?(state|4):state));
        } else {
            CHECK(updates==!(state&2));
        }
    }
    return 0;
}
'''


class Pull(unittest.TestCase):
    run_c = harness.Scheduler.run_c

    def test_clock_contract(self):
        clock = harness.bodies('core.c', 'update_rq_clock')
        moves = harness.bodies('core.c', 'rt_pull_update_clock', 'activate_task', 'deactivate_task')
        for smp, debug, tune in [(1, 1, 1), (1, 0, 1), (1, 1, 0), (0, 1, 1)]:
            with self.subTest(smp=smp, debug=debug, tune=tune):
                options = f'#define ACTIVE {smp & debug & tune}\n#define CONFIG_OPLUS_SCHED_TUNE {tune}\n'
                if smp:
                    options += '#define CONFIG_SMP 1\n'
                if debug:
                    options += '#define CONFIG_SCHED_DEBUG 1\n'
                prefix, observer = PRE.split('static void observe')
                self.run_c(options + prefix + clock + 'static void observe' + observer + moves + CASES)


if __name__ == '__main__':
    unittest.main()
