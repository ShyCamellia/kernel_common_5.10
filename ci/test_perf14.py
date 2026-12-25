# SPDX-License-Identifier: GPL-2.0
"""Perf14 single-threaded ownership tests for actual DMA-BUF C helpers."""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'drivers/dma-buf'


def extract(path, *starts):
    text = (ROOT / (path + '.c')).read_text()
    result = []
    for start in starts:
        i = text.index('\n' + start) + 1
        result.append(text[i:text.index('\n}', i) + 2])
    return '\n'.join(result) + '\n'


BASE = '''
#define bool _Bool
#define true 1
#define false 0
#define NULL ((void *)0)
#define GFP_KERNEL 0
#define ENOMEM 12
#define EINVAL 22
#define EFAULT 14
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
typedef unsigned long size_t;
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
static long pool[256];
static int allocs, frees, bad, fail;
static void *alloc(size_t n, int zero) {
    allocs++;
    if (fail || n>sizeof(pool)) return NULL;
    return memset(pool, zero?0:0xa5, n);
}
#define kmalloc_array(n,s,g) alloc((n)*(s),0)
#define kcalloc(n,s,g) alloc((n)*(s),1)
static void kfree(void *p) { if (p) { if (p!=pool) bad++; frees++; } }
struct dma_fence { int context, seq, refs, status, polls; unsigned long flags; long timestamp; };
struct dma_fence_array { struct dma_fence base; unsigned num_fences; struct dma_fence **fences; };
struct dma_fence_unwrap { struct dma_fence *chain, *array; unsigned index; };
'''


class Graphics(unittest.TestCase):
    def run_c(self, code):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'check.c'
            src.write_text(BASE + code)
            lib = str(Path(d) / 'test.so')
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-shared', '-nostdlib',
                            '-fPIC', '-o', lib, str(src)], check=True)
            line = ctypes.CDLL(lib).check()
            self.assertEqual(line, 0, 'failed C line %d' % line)

    def test_info(self):
        self.run_c('''
struct sync_file { struct dma_fence *fence; };
struct sync_fence_info { int status; char rest[76]; };
struct sync_file_info { int flags,pad,status; unsigned num_fences; char name[32]; void *sync_fence_info; };
static int chain, passes, fault;
static struct dma_fence_array arr;
static struct dma_fence leaf[4];
#define __user
#define u64_to_user_ptr(p) (p)
#define copy_from_user(d,s,n) (memcpy(d,s,n),0)
#define copy_to_user(d,s,n) (fault?1:(memcpy(d,s,n),0))
#define to_dma_fence_array(f) ((f)==&arr.base && !chain?&arr:NULL)
#define to_dma_fence_chain(f) (chain)
#define dma_fence_get_status(f) ((f)->status)
#define sync_file_get_name(s,n,l) ((n)[0]=0)
#define sync_fill_fence_info(f,p) ((p)->status=(f)->status)
#define dma_fence_unwrap_for_each(f,it,h) for (passes++,(it)->index=0; (it)->index<arr.num_fences && ((f)=&leaf[(it)->index]); (it)->index++)
''' + extract('sync_file', 'static long sync_file_ioctl_fence_info(') + '''
int check(void) {
    struct sync_file s={&arr.base}; struct sync_file_info info={0};
    struct sync_fence_info out[4]; info.sync_fence_info=out;
    arr.base.status=1; leaf[0].status=1; leaf[1].status=-7; leaf[2].status=0;
    for (int n=1;n<=3;n++) {
        arr.num_fences=n; info.num_fences=0; passes=allocs=frees=0;
        CHECK(!sync_file_ioctl_fence_info(&s,(unsigned long)&info));
        CHECK(info.num_fences==n && info.status==1 && !passes && !allocs);
        memset(out,0xcc,sizeof(out));
        CHECK(!sync_file_ioctl_fence_info(&s,(unsigned long)&info));
        CHECK(info.status==(n==1?1:-7) && passes==1 && allocs==(n>2) && frees==allocs);
        for(int i=0;i<n;i++) { CHECK(out[i].status==leaf[i].status);
            for(int j=0;j<76;j++) CHECK(!out[i].rest[j]); }
    }
    info.num_fences=2; CHECK(sync_file_ioctl_fence_info(&s,(unsigned long)&info)==-EINVAL);
    info.num_fences=3; fail=1; CHECK(sync_file_ioctl_fence_info(&s,(unsigned long)&info)==-ENOMEM);
    fail=0; fault=1; frees=0; CHECK(sync_file_ioctl_fence_info(&s,(unsigned long)&info)==-EFAULT && frees==1);
    fault=0; chain=1; passes=0; arr.num_fences=2;
    CHECK(!sync_file_ioctl_fence_info(&s,(unsigned long)&info) && passes==2 && frees==2);
    chain=0; s.fence=leaf; passes=0; CHECK(!sync_file_ioctl_fence_info(&s,(unsigned long)&info));
    CHECK(!passes && info.num_fences==1 && !bad); return 0;
}
''')

    def test_merge_and_unwrap(self):
        self.run_c('''
typedef long ktime_t;
static struct dma_fence stub;
static struct dma_fence_array result_obj;
static int builds, reject, first_calls;
static struct dma_fence *dma_fence_get(struct dma_fence *f) { f->refs++; return f; }
#define dma_fence_put(f) ((f)->refs--)
#define dma_fence_chain_contained(f) (f)
#define dma_fence_array_first(f) (first_calls++,(f))
#define dma_fence_array_next(f,i) NULL
static struct dma_fence *dma_fence_chain_walk(struct dma_fence *f) { f->refs--; return NULL; }
#define dma_fence_unwrap_for_each(f,it,h) for((f)=dma_fence_unwrap_first(h,it);f;(f)=dma_fence_unwrap_next(it))
#define dma_fence_is_signaled(f) ((f)->status==1 || ((f)->status==2 && ++(f)->polls>1))
#define test_bit(b,p) (*(p)&1)
#define ns_to_ktime(n) (n)
#define ktime_after(a,b) ((a)>(b))
#define ktime_get() 77
#define dma_fence_allocate_private_stub(t) (stub.timestamp=(t),&stub)
#define dma_fence_is_later(a,b) ((a)->seq>(b)->seq)
#define dma_fence_array_create(n,a,c,s,b) (builds++,result_obj.num_fences=(n),result_obj.fences=(a),reject?NULL:&result_obj)
''' + extract('dma-fence-unwrap', 'static struct dma_fence *\n__dma_fence_unwrap_array(',
              'struct dma_fence *dma_fence_unwrap_first(', 'struct dma_fence *dma_fence_unwrap_next(',
              'struct dma_fence *__dma_fence_unwrap_merge(') + '''
int check(void) {
    for(int mode=0;mode<7;mode++) {
        struct dma_fence a={0},b={0},*v[2]={&a,&b},*r;
        struct dma_fence_unwrap it[2]; a.context=2; b.context=mode==4?2:1; a.seq=9;
        a.refs=b.refs=1; a.status=mode==0?1:mode==2?2:0; b.status=mode<3;
        a.timestamp=11; b.timestamp=12; a.flags=b.flags=1;
        reject=mode==5; fail=mode==6; allocs=frees=builds=first_calls=0;
        r=__dma_fence_unwrap_merge(2,v,it);
        CHECK(!it[0].chain && !it[1].chain && !it[0].array && !it[1].index);
        CHECK(first_calls==(mode==0 || mode==6?2:4));
        if(mode==0 || mode==2) CHECK(r==&stub && r->timestamp==(mode==0?12:77));
        if(mode==1 || mode==4) { CHECK(r==&a); dma_fence_put(r); }
        if(mode==3) { CHECK(r==&result_obj.base && result_obj.num_fences==2);
            CHECK(result_obj.fences[0]==&b && result_obj.fences[1]==&a);
            dma_fence_put(&a); dma_fence_put(&b); kfree(result_obj.fences); }
        if(mode>=5) CHECK(!r);
        CHECK(a.refs==1 && b.refs==1 && !bad && allocs==(mode>=3) && frees==(mode>=3 && mode!=6));
    }
    return 0;
}
''')

    def test_wait_any(self):
        self.run_c('''
typedef unsigned uint32_t;
struct default_wait_cb { int base,task; };
static int stop, added, removed;
#define current 8
#define WARN_ON(c) (c)
#define dma_fence_is_signaled(f) ((f)->status)
#define dma_fence_add_callback(f,p,fn) ((f)->context==stop?1:(added++,*(p)=(f)->context,0))
#define dma_fence_remove_callback(f,p) do { if (*(p)!=(f)->context || *(p)!=added-1-removed) bad++; removed++; } while(0)
#define set_current_state(x) ((void)0)
#define __set_current_state(x) ((void)0)
#define dma_fence_test_signaled_any(a,n,i) 0
#define schedule_timeout(t) 0
#define signal_pending(t) 0
#define ERESTARTSYS 512
''' + extract('dma-fence', 'signed long\ndma_fence_wait_any_timeout(') + '''
int check(void) {
    struct dma_fence f[5]={0},*p[5]; unsigned idx;
    for(int i=0;i<5;i++) { p[i]=&f[i]; f[i].context=i; }
    for(int n=1;n<=5;n++) for(stop=0;stop<=n;stop++) {
        idx=99; added=removed=allocs=frees=0;
        CHECK(dma_fence_wait_any_timeout(p,n,0,4,&idx)==(stop<n?4:0));
        CHECK(idx==(stop<n?stop:99) && added==stop && removed==added);
        CHECK(!bad && allocs==(n>2) && frees==allocs);
    }
    fail=1; CHECK(dma_fence_wait_any_timeout(p,3,1,3,NULL)==-ENOMEM);
    f[2].status=1; CHECK(dma_fence_wait_any_timeout(p,5,1,0,&idx)==1 && idx==2); return 0;
}
''')

    def test_attach(self):
        self.run_c('''
struct list_head { int n; };
struct scatterlist { int page,length,offset; };
struct sg_table { struct scatterlist *sgl; int orig_nents; };
struct system_heap_buffer { struct sg_table sg_table; int uncached; };
struct dma_buf { struct system_heap_buffer *priv; };
struct dma_buf_attachment { void *priv; struct device *dev; };
static struct scatterlist dup[3]; static int sgfail, released, linked;
#define kzalloc(s,g) alloc(s,1)
#define sg_alloc_table(t,n,g) (sgfail?1:((t)->sgl=dup,0))
#define sg_free_table(t) (released++)
#define for_each_sgtable_sg(t,s,i) for(i=0,s=(t)->sgl;i<(t)->orig_nents;i++,s++)
#define sg_page(s) ((s)->page)
#define sg_next(s) ((s)+1)
#define sg_set_page(s,p,l,o) ((s)->page=(p),(s)->length=(l),(s)->offset=(o))
#define mutex_lock(l) ((void)0)
#define mutex_unlock(l) ((void)0)
#define INIT_LIST_HEAD(l) ((void)0)
#define list_add(l,h) (linked++)
#define list_del(l) (linked--)
''' + extract('heaps/system_heap', 'struct dma_heap_attachment {') + ';\n' +
                   extract('heaps/system_heap', 'static int dup_sg_table(',
                           'static int system_heap_attach(', 'static void system_heap_detach(') + '''
int check(void) {
    struct scatterlist orig[3]={{1,2,3},{4,5,6},{7,8,9}};
    struct system_heap_buffer b={{orig,3},1}; struct dma_buf d={&b}; struct dma_buf_attachment a={0};
    fail=1; CHECK(system_heap_attach(&d,&a)==-ENOMEM && !frees);
    fail=0; sgfail=1; CHECK(system_heap_attach(&d,&a)==-ENOMEM && frees==1 && !linked);
    sgfail=0; allocs=frees=0; CHECK(!system_heap_attach(&d,&a) && linked==1 && allocs==1);
    struct dma_heap_attachment *p=a.priv;
    CHECK(p->table==&p->table_storage && p->uncached && !p->mapped);
    for(int i=0;i<3;i++) CHECK(dup[i].page==orig[i].page && dup[i].length==orig[i].length && dup[i].offset==orig[i].offset);
    system_heap_detach(&d,&a); CHECK(!linked && released==1 && frees==1 && !bad); return 0;
}
''')

    def test_vmap(self):
        self.run_c('''
struct page { int n; };
struct sg_table { int n; };
struct sg_page_iter { int i; };
struct system_heap_buffer { struct sg_table sg_table; int len,uncached; };
typedef int pgprot_t;
static struct page pageset[3]; static int reject, prot;
#define PAGE_ALIGN(n) (n)
#define PAGE_SIZE 4096
#define PAGE_KERNEL 1
#define pgprot_writecombine(p) 2
#define kvmalloc_array(n,s,g) alloc((n)*(s),0)
#define kvfree(p) kfree(p)
#define ERR_PTR(n) ((void *)(long)(n))
#define for_each_sgtable_page(t,p,o) for((p)->i=0;(p)->i<(t)->n;(p)->i++)
#define WARN_ON(x) do { if(x) bad++; } while(0)
#define sg_page_iter_page(p) (&pageset[(p)->i])
static void *vmap(struct page **v,int n,int flags,int attr) {
    prot=attr; for(int i=0;i<n;i++) if(v[i]!=&pageset[i]) bad++;
    return reject?NULL:pageset;
}
#define VM_MAP 1
''' + extract('heaps/system_heap', 'static void *system_heap_do_vmap(') + '''
int check(void) {
    struct system_heap_buffer b={{3},12288,0};
    fail=1; CHECK(system_heap_do_vmap(&b)==ERR_PTR(-ENOMEM) && !frees);
    fail=0; reject=1; CHECK(system_heap_do_vmap(&b)==ERR_PTR(-ENOMEM) && frees==1);
    reject=0; CHECK(system_heap_do_vmap(&b)==pageset && prot==1);
    b.uncached=1; CHECK(system_heap_do_vmap(&b)==pageset && prot==2 && frees==3 && !bad); return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
