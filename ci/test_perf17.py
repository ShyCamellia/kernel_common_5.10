# SPDX-License-Identifier: GPL-2.0
"""Perf17 focused reclaim and compressed-readahead boundary fixtures."""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def extract(path, start):
    text = (ROOT / path).read_text()
    i = text.index('\n' + start) + 1
    return text[i:text.index('\n}', i) + 2] + '\n'


BASE = '''
#define NULL ((void *)0)
#define bool _Bool
#define true 1
#define false 0
#define CHECK(c) do { if (!(c)) return __LINE__; } while (0)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define BITS_PER_LONG 64
#define PAGE_SIZE 4096
#define PAGE_ALIGN(x) (((x)+PAGE_SIZE-1)&~(PAGE_SIZE-1))
#define PAGE_SHIFT 12
#define ENOMEM 12
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define GFP_KERNEL 4U
#define __GFP_NOFAIL 8U
#define GFP_NOWAIT 1U
#define __GFP_NORETRY 2U
'''


class Perf17(unittest.TestCase):
    def run_c(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'fixture.c'
            lib = Path(tmp) / 'fixture.so'
            src.write_text(BASE + source)
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-shared', '-nostdlib',
                            '-fPIC', '-Werror', '-o', str(lib), str(src)], check=True)
            result = ctypes.CDLL(str(lib)).check()
            self.assertEqual(result, 0, 'C fixture failed at line %d' % result)

    def test_erofs_bounce_page(self):
        self.run_c('''
struct list_head { struct page *first; };
struct page { unsigned refs, marker; };
struct super_block { struct { unsigned max_distance_pages; } lz4; };
typedef unsigned gfp_t;
#define EROFS_SB(p) (p)
#define Z_EROFS_SHORTLIVED_PAGE 12
#define LZ4_MAX_DISTANCE_PAGES 17
#define __set_bit(n,p) (*(p)|=1UL<<(n))
#define __clear_bit(n,p) (*(p)&=~(1UL<<(n)))
#define test_bit(n,p) ((*(p)>>(n))&1UL)
#define get_page(p) (++(p)->refs)
static int invariant_failed;
#define DBG_BUGON(c) do { if(c) invariant_failed=1; } while(0)
#define PageHighMem(p) 0
#define page_address(p) ((void *)(p))
#define list_empty(h) (!(h)->first)
#define lru_to_page(h) ((h)->first)
#define list_del(e) (pool->first=NULL)
#define page_ref_count(p) ((p)->refs)
#define set_page_private(p,v) ((p)->marker=(v))
static struct page allocated[8];
static int allocs, budget;
static unsigned seen;
static struct page *alloc_page(unsigned flags) {
    seen=flags;
    if (allocs>=budget && !(flags & __GFP_NOFAIL)) return NULL;
    allocated[allocs].refs=1;
    return &allocated[allocs++];
}
''' + extract('fs/erofs/compress.h', 'struct z_erofs_decompress_req {') + ';\n' +
                   extract('fs/erofs/utils.c', 'struct page *erofs_allocpage(') +
                   extract('fs/erofs/decompressor.c', 'static int z_erofs_lz4_prepare_destpages(') + '''
int check(void) {
    struct page *out[4]={0}, reused={1,0};
    struct list_head pool={0}; struct super_block sb={{8}};
    struct z_erofs_decompress_req rq={.sb=&sb,.out=out,.outputsize=4*PAGE_SIZE,
                                     .gfp=GFP_NOWAIT|__GFP_NORETRY};
    for (budget=0;budget<4;budget++) {
        allocs=0;
        for(int i=0;i<4;i++) out[i]=NULL;
        CHECK(z_erofs_lz4_prepare_destpages(&rq,&pool)==-ENOMEM);
        CHECK(allocs==budget && seen==3);
        for(int i=0;i<4;i++) {
            if(i<budget) CHECK(out[i]==&allocated[i] && out[i]->marker==12);
            else CHECK(!out[i]);
        }
    }
    budget=allocs=0;
    for(int i=0;i<4;i++) out[i]=NULL;
    rq.gfp=GFP_KERNEL|__GFP_NOFAIL;
    CHECK(z_erofs_lz4_prepare_destpages(&rq,&pool)==0 && allocs==4 && seen==12);
    for(int i=0;i<4;i++) out[i]=NULL;
    sb.lz4.max_distance_pages=2; pool.first=&reused; allocs=0; budget=1; rq.gfp=3;
    CHECK(z_erofs_lz4_prepare_destpages(&rq,&pool)==0 && allocs==1 && !pool.first);
    CHECK(out[0]==&reused && out[2]==out[0] && out[3]==out[1]);
    CHECK(reused.refs==2 && allocated[0].refs==2 && !invariant_failed);
    return 0;
}
''')

    def test_erofs_pcluster_policy(self):
        read = extract('fs/erofs/zdata.c', 'static int z_erofs_do_read_page(')
        decode = extract('fs/erofs/zdata.c', 'static int z_erofs_decompress_pcluster(')
        join = read[read.index('if (!fe->readahead)'):read.index('/* preload all compressed pages')]
        flags = decode.split('.gfp = ', 1)[1].split('}', 1)[0]
        reset = 'pcl->foreground_seen = false;'
        self.assertLess(decode.index('mutex_lock(&cl->lock)'), decode.index('.gfp = '))
        self.assertLess(decode.index('out:\n'), decode.index(reset))
        self.assertLess(decode.index(reset), decode.index('mutex_unlock(&cl->lock)'))
        self.run_c('''
struct cluster { bool foreground_seen; };
struct collector { struct cluster *pcl; };
struct frontend { bool readahead; };
static unsigned join(struct collector *clt, struct frontend *fe) {
    struct cluster *pcl=clt->pcl;
''' + join + 'return ' + flags + ';}\n' + '''
int check(void) {
    struct cluster obj={0}, *pcl=&obj; struct collector c={pcl};
    struct frontend ra={true}, demand={false};
    CHECK(join(&c,&ra)==3); CHECK(join(&c,&demand)==12);
    CHECK(join(&c,&ra)==12);
''' + reset + '''
    CHECK(join(&c,&ra)==3); return 0;
}
''')

    def test_lru_registry(self):
        self.run_c('''
struct list_lru { bool memcg_aware; int list; };
static int depth,locks,items,bad;
#define mutex_lock(m) (locks++,depth++)
#define mutex_unlock(m) (depth--)
#define list_add(a,b) (bad|=depth!=1,items++)
#define list_del(a) (bad|=depth!=1,items--)
''' + extract('mm/list_lru.c', 'static void list_lru_register(') +
                   extract('mm/list_lru.c', 'static void list_lru_unregister(') + '''
int check(void) {
    struct list_lru a={0}, b={.memcg_aware=true};
    list_lru_register(&a); list_lru_unregister(&a); CHECK(!locks && !items);
    list_lru_register(&b); CHECK(items==1 && locks==1 && !depth);
    list_lru_unregister(&b); CHECK(!items && locks==2 && !depth && !bad);
    return 0;
}
''')
        drain = extract('mm/list_lru.c', 'static void memcg_drain_list_lru_node(')
        self.assertLess(drain.index('spin_lock_irq('), drain.index('list_lru_from_memcg_idx('))
        self.assertNotIn('return;', drain.split('spin_lock_irq(')[0])

    def test_damon_init(self):
        init = extract('mm/damon/reclaim.c', 'static int __init damon_reclaim_init(')
        self.assertLess(init.index('damon_add_target('), init.index('damon_reclaim_initialized = true'))
        self.assertIn('schedule_delayed_work(', init)
        self.run_c('''
struct kernel_param { int unused; };
static bool enabled,damon_reclaim_initialized;
static int queued;
#define schedule_delayed_work(w,t) (++queued)
static int param_set_bool(const char *val,const struct kernel_param *kp) {
    if (*val=='?') return -22;
    enabled=*val=='1'; return 0;
}
''' + extract('mm/damon/reclaim.c', 'static int enabled_store(') + '''
int check(void) {
    CHECK(!enabled_store("1",NULL) && enabled && !queued);
    damon_reclaim_initialized=true;
    CHECK(enabled_store("?",NULL)==-22 && !queued);
    CHECK(!enabled_store("0",NULL) && !queued);
    CHECK(!enabled_store("1",NULL) && queued==1); return 0;
}
''')

    def test_madvise_remap(self):
        for fn in ('madvise_cold_or_pageout_pte_range', 'madvise_free_pte_range'):
            body = extract('mm/madvise.c', 'static int ' + fn + '(')
            maps = [line.strip() for line in body.splitlines() if 'pte_offset_map_lock(' in line]
            self.assertEqual(len(maps), 3)
            self.assertTrue(all(line.startswith('orig_pte = ') for line in maps))
            self.assertIn(maps[-1] + '\n\t\t\tpte = orig_pte;\n\t\t\tpte--;', body)
            self.assertEqual(body.count('pte_unmap_unlock(orig_pte, ptl)'), 2)


if __name__ == '__main__':
    unittest.main()
