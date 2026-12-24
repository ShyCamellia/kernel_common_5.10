#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise selected 5.10 IPC bodies with deterministic, hosted API stubs."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ALLOC = 'drivers/android/binder_alloc.c'


def body(path, name):
    src = (ROOT / path).read_text()
    pattern = rf'^[A-Za-z_][\w *]*\n?\b{name}\([^;{{}}]*\)\n\{{.*?^\}}'
    return re.search(pattern, src, re.M | re.S)[0] + '\n'


COMMON = r'''
typedef _Bool bool;
typedef unsigned long size_t, uintptr_t, u64;
typedef unsigned char u8;
#define true 1
#define false 0
#define NULL ((void *)0)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define unlikely(x) (x)
#define likely(x) (x)
#define READ_ONCE(x) (x)
#define max(a,b) ((a)>(b)?(a):(b))
#define ALIGN(x,a) (((x)+(a)-1)&~((a)-1))
#define current NULL
#define __user
#define PAGE_SIZE 4096UL
#define ENOMEM 12
#define EINVAL 22
'''


class IPC(unittest.TestCase):
    def run_c(self, code):
        src = COMMON + code
        with tempfile.TemporaryDirectory() as tmp:
            so = Path(tmp) / 'test.so'
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-fPIC', '-shared', '-nostdlib',
                            '-x', 'c', '-', '-o', so], input=src, text=True, check=True)
            result = subprocess.check_output([sys.executable, '-B', '-c',
                'import ctypes,sys; print(ctypes.CDLL(sys.argv[1]).verify())', so],
                text=True, timeout=15)
            line = int(result)
            if line:
                self.fail(f'line {line}: {src.splitlines()[line - 1]}')

    def test_pipe_tail(self):
        for watch in (False, True):
            self.run_c(('#define CONFIG_WATCH_QUEUE\n' if watch else '') + r'''
struct pipe_inode_info { unsigned tail; void *watch_queue; int note_loss; };
struct pipe_buffer { unsigned flags; };
static unsigned releases, locks, unlocks;
#define PIPE_BUF_FLAG_LOSS 1
#define pipe_buf_release(p,b) (++releases)
#define spin_lock_irq(l) (++locks)
#define spin_unlock_irq(l) (++unlocks)
''' + body('include/linux/pipe_fs_i.h', 'pipe_has_watch_queue') +
                       body('fs/pipe.c', 'pipe_update_tail') + r'''
int verify(void) {
    struct pipe_inode_info q={0}; struct pipe_buffer b={PIPE_BUF_FLAG_LOSS};
    CHECK(pipe_update_tail(&q,&b,4)==5 && q.tail==5 && releases==1);
    CHECK(!locks && !unlocks && !q.note_loss);
#ifdef CONFIG_WATCH_QUEUE
    q.watch_queue=&q; q.tail=~0U;
    CHECK(pipe_update_tail(&q,&b,q.tail)==0 && q.tail==0);
    CHECK(locks==1 && unlocks==1 && q.note_loss && releases==2);
#endif
    return 0;
}
''')

    def test_pipe_write(self):
        self.run_c(r'''
typedef long ssize_t;
struct page { int unused; };
struct pipe_buffer { struct page *page; int offset,len,flags; const int *ops; };
struct pipe_inode_info { unsigned head,tail,max_usage,ring_size,readers;
    struct pipe_buffer bufs[2]; struct page *tmp_page; void *watch_queue; };
struct file { struct pipe_inode_info *private_data; int f_flags; };
struct kiocb { struct file *ki_filp; };
struct iov_iter { size_t left; };
static int held, locks, wakes, sigs, fail, anon_pipe_buf_ops;
static struct page storage;
#define CONFIG_WATCH_QUEUE
#define O_NONBLOCK 1
#define EXDEV 18
#define EPIPE 32
#define EFAULT 14
#define EAGAIN 11
#define ERESTARTSYS 512
#define PIPE_BUF_FLAG_CAN_MERGE 1
#define PIPE_BUF_FLAG_PACKET 2
#define __pipe_lock(p) (++held,++locks)
#define __pipe_unlock(p) (--held)
#define iov_iter_count(i) ((i)->left)
#define send_sig(...) (++sigs)
#define pipe_buf_confirm(...) 0
#define is_packetized(f) 1
#define alloc_page(x) (&storage)
#define signal_pending(x) 0
#define wake_up_interruptible_sync_poll(...) (++wakes)
#define wait_event_interruptible_exclusive(...) ((void)0)
#define kill_fasync(...) ((void)0)
#define sb_start_write_trylock(x) 0
#define file_update_time(x) 0
#define sb_end_write(x) ((void)0)
static int copy_page_from_iter(struct page *p, int off, size_t len, struct iov_iter *it) {
    if (fail) return 0;
    if (len>it->left) len=it->left;
    it->left-=len; return len;
}
''' + ''.join(body('include/linux/pipe_fs_i.h', n) for n in (
            'pipe_has_watch_queue', 'pipe_empty', 'pipe_occupancy', 'pipe_full')) +
                    body('fs/pipe.c', 'pipe_write') + r'''
int verify(void) {
    struct pipe_inode_info q={0}; struct file f={&q,O_NONBLOCK};
    struct kiocb io={&f}; struct iov_iter it={0};
    q.watch_queue=&q; q.max_usage=q.ring_size=2;
    CHECK(pipe_write(&io,&it)==0 && !locks);
    it.left=12; CHECK(pipe_write(&io,&it)==-EXDEV && !locks && !sigs);
    q.watch_queue=NULL; CHECK(pipe_write(&io,&it)==-EPIPE && sigs==1 && !held);
    q.readers=1; CHECK(pipe_write(&io,&it)==12 && q.head==1 && q.bufs[0].len==12);
    CHECK(wakes==1 && q.bufs[0].flags==PIPE_BUF_FLAG_PACKET);
    it.left=5; fail=1; CHECK(pipe_write(&io,&it)==-EFAULT && q.head==2 && !q.bufs[1].len);
    CHECK(pipe_write(&io,&it)==-EAGAIN && !held && locks==4);
    return 0;
}
''')

    def test_signal(self):
        self.run_c(r'''
static int pending, frozen, klp, clears, recalc;
#define test_thread_flag(x) (pending)
#define clear_thread_flag(x) (++clears,pending=0)
#define freezing(x) (frozen)
#define klp_patch_pending(x) (klp)
#define recalc_sigpending_tsk(p) (recalc)
''' + body('kernel/signal.c', 'recalc_sigpending') + r'''
int verify(void) {
    for (int i=0;i<16;i++) {
        pending=i&1; frozen=i&2; klp=i&4; recalc=i&8; clears=0;
        recalc_sigpending(); CHECK(clears==(i==1) && pending==((i&1) && i!=1));
    }
    return 0;
}
''')

    def test_select(self):
        src = (ROOT / 'fs/select.c').read_text()
        self.run_c(r'''
static unsigned calls, seen, order[192], ready[192];
static unsigned fls_long(unsigned long v) { unsigned n=0; while(v) { v>>=1; ++n; } return n; }
static unsigned __ffs(unsigned long x) { unsigned n=0; while (!(x&1)) {x>>=1;n++;} return n; }
#define BITS_PER_LONG 64
#define BIT(n) (1UL<<(n))
#define EBADF 9
#define noinline_for_stack
struct fd { unsigned file; };
static struct fd fdget(unsigned i) { order[calls++]=i; return (struct fd){i+1}; }
#define fdput(x) (++seen)
typedef unsigned __poll_t;
typedef struct { void *_qproc; unsigned _key; } poll_table;
struct poll_wqueues { poll_table pt; int error; };
struct fdtable { unsigned long open_fds[3]; };
static struct fdtable table_obj;
#define files_fdtable(x) (&table_obj)
struct timespec64 { int tv_sec,tv_nsec; };
typedef long ktime_t;
typedef struct { unsigned long in[3],out[3],ex[3],res_in[3],res_out[3],res_ex[3]; } fd_set_bits;
#define net_busy_loop_on() 0
#define poll_initwait(t) ((t)->error=0)
#define poll_freewait(x) ((void)0)
#define select_estimate_accuracy(x) 0
#define signal_pending(x) 0
#define poll_schedule_timeout(...) 0
#define cond_resched() ((void)0)
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define need_resched() 0
#define busy_loop_current_time() 1
#define busy_loop_timeout(t) 1
#define timespec64_to_ktime(t) 0
#define EPOLLNVAL 1
#define EPOLLIN 2
#define EPOLLOUT 4
#define EPOLLPRI 8
#define POLL_BUSY_LOOP 16
#define EPOLLRDNORM 32
#define EPOLLWRNORM 64
#define EPOLLHUP 128
#define EPOLLERR 256
#define EPOLLRDBAND 512
#define EPOLLWRBAND 1024
#define vfs_poll(f,w) ready[(f)-1]
''' + src[src.index('#define FDS_IN('):src.index('/*\n * We can actually return')] + r'''
int verify(void) {
    struct timespec64 end={0}; unsigned long seed=7;
    for(int i=0;i<3;i++) table_obj.open_fds[i]=~0UL;
    for (int n=0;n<=192;n++) for(int dense=0;dense<2;dense++) {
        fd_set_bits f={0}; int count=0, last=0; unsigned requested=0;
        for(int i=0;i<192;i++) {
            seed=seed*6364136223846793005UL+1;
            unsigned mask=(seed>>32)&7;
            if(!dense && i%31) mask=0;
            unsigned long bit=BIT(i%64);
            if(mask&1) f.in[i/64]|=bit;
            if(mask&2) f.out[i/64]|=bit;
            if(mask&4) f.ex[i/64]|=bit;
            ready[i]=(seed>>17)&14;
            if(mask && i<n) {last=i+1; requested++;}
        }
        calls=seen=0; CHECK(max_select_fd(n,&f)==last);
        int result=do_select(n,&f,&end);
        CHECK(calls==requested && calls==seen);
        for(unsigned j=1;j<calls;j++) CHECK(order[j]>order[j-1]);
        for(int i=0;i<192;i++) {
            unsigned long bit=BIT(i%64); int k=i/64;
            bool a=i<n && (f.in[k]&bit) && (ready[i]&2);
            bool b=i<n && (f.out[k]&bit) && (ready[i]&4);
            bool c=i<n && (f.ex[k]&bit) && (ready[i]&8);
            CHECK(!!(f.res_in[k]&bit)==a && !!(f.res_out[k]&bit)==b && !!(f.res_ex[k]&bit)==c);
            count+=a+b+c;
        }
        CHECK(result==count);
    }
    fd_set_bits f={0}; f.in[0]=1; f.out[2]=BIT(1); table_obj.open_fds[0]=0;
    CHECK(do_select(130,&f,&end)==-EBADF);
    return 0;
}
''')

    def test_binder_copy_guards(self):
        src = body('drivers/android/binder.c', 'binder_transaction')
        offsets = src[src.index('off_start_offset = ALIGN(tr->data_size'):src.index('if (!IS_ALIGNED(tr->offsets_size')]
        tail = src[src.index('/* Done processing objects'):src.index('ret = binder_do_deferred_txn_copies')]
        self.run_c(r'''
struct request { size_t data_size, offsets_size; };
static int copies, fail;
static size_t where[2], lengths[2];
#define binder_user_error(...) ((void)0)
#define BR_FAILED_REPLY 1
#define EFAULT 14
#define binder_alloc_copy_user_to_buffer(a,b,off,ptr,n) \
    (where[copies]=(off), lengths[copies]=(n), ++copies==fail)
static int exercise(struct request *tr, size_t user_offset) {
    size_t off_start_offset;
    int return_error, return_error_param, return_error_line;
    copies=0;
''' + offsets + tail + r'''
    return 0;
err_copy_data_failed:
    return return_error_param;
}
int verify(void) {
    struct request req={0};
    CHECK(!exercise(&req,0) && !copies);
    req.data_size=13;
    CHECK(!exercise(&req,0) && copies==1 && !where[0] && lengths[0]==13);
    req.offsets_size=8;
    CHECK(!exercise(&req,13) && copies==1 && where[0]==16 && lengths[0]==8);
    CHECK(!exercise(&req,8) && copies==2 && where[1]==8 && lengths[1]==5);
    for (fail=1;fail<=2;fail++) CHECK(exercise(&req,8)==-EFAULT && copies==fail);
    return 0;
}
''')

    def test_binder_buffer(self):
        self.run_c(r'''
struct rb_node { struct rb_node *rb_left,*rb_right; };
struct rb_root { struct rb_node *rb_node; };
struct binder_buffer {
    struct rb_node rb_node; void *user_data; int free, pid, allow_user_free;
    size_t data_size,offsets_size,extra_buffers_size; int async_transaction,oneway_spam_suspect;
};
struct binder_alloc { void *buffer; size_t buffer_size,free_async_space;
    struct rb_root free_buffers,allocated_buffers; int oneway_spam_detected; };
static struct binder_buffer spare_obj, block;
static int success, allocations, frees, inserts, pages, held, calls, invalid, walks;
static int binder_alloc_debug_mask, mapping=1, map_error;
#define PAGE_MASK (~(PAGE_SIZE-1))
#define PAGE_ALIGN(x) ALIGN(x,PAGE_SIZE)
#define ENOSPC 28
#define ESRCH 3
#define BINDER_DEBUG_USER_ERROR 1
#define ERR_PTR(x) ((struct binder_buffer *)(long)(x))
#define kzalloc(n,g) (invalid+=held,allocations++,success ? &spare_obj : NULL)
#define kfree(p) do { if(p) { invalid+=held || (p)!=&spare_obj; frees++; } } while(0)
#define mutex_lock(x) (++held)
#define mutex_unlock(x) (--held)
#define binder_alloc_get_vma(a) mapping
#define binder_alloc_buffer_size(a,b) ((a)->buffer_size)
#define binder_insert_free_buffer(a,b,s) do { ++inserts; invalid+=!held || (b)!=&spare_obj || (s)!=8; } while(0)
#define binder_insert_allocated_buffer_locked(a,b) ((void)0)
#define rb_erase(x,y) ((void)0)
#define rb_entry(n,t,m) ((t *)(n))
#define rb_first(r) (++walks,(r)->rb_node)
#define rb_next(n) NULL
#define list_add(a,b) ((void)0)
#define binder_alloc_debug(...) ((void)0)
#define binder_update_page_range(a,add,start,end) (pages+=((add)?1:-1),map_error)
#define trace_android_vh_binder_alloc_new_buf_locked(...) (++calls,invalid+=!held)
#define debug_low_async_space_locked(...) 0
#define WARN_ON(x) (invalid+=!!(x))
#define BUG_ON(x) WARN_ON(x)
#define pr_err(...) ((void)0)
''' + ''.join(body(ALLOC, name) for name in (
            'binder_request_size', 'binder_alloc_new_buf_locked', 'binder_alloc_new_buf')) + r'''
int verify(void) {
    static u8 storage[8192]; struct binder_alloc a={0};
    a.buffer=storage; a.buffer_size=4096; a.free_async_space=4096;
    block.free=1; block.user_data=storage; a.free_buffers.rb_node=&block.rb_node;
    CHECK(binder_alloc_new_buf(&a,~0UL,0,0,0,1)==ERR_PTR(-EINVAL) && !allocations);
    CHECK(binder_alloc_new_buf(&a,4088,0,0,0,1)==ERR_PTR(-ENOMEM));
    CHECK(!pages && !inserts && !frees && block.free);
    CHECK(binder_alloc_new_buf(&a,4096,0,0,0,1)==&block && !frees);
    success=1; block.free=1; mapping=0;
    CHECK(binder_alloc_new_buf(&a,16,0,0,0,1)==ERR_PTR(-ESRCH) && frees==1);
    mapping=1; CHECK(binder_alloc_new_buf(&a,4096,0,0,1,1)==ERR_PTR(-ENOSPC) && frees==2);
    CHECK(binder_alloc_new_buf(&a,8192,0,0,0,1)==ERR_PTR(-ENOSPC) && frees==3 && !walks);
    binder_alloc_debug_mask=1;
    CHECK(binder_alloc_new_buf(&a,8192,0,0,0,1)==ERR_PTR(-ENOSPC) && frees==4 && walks==2);
    map_error=-5; CHECK(binder_alloc_new_buf(&a,16,0,0,0,1)==ERR_PTR(-5) && frees==5);
    map_error=0; CHECK(binder_alloc_new_buf(&a,4096,0,0,0,1)==&block && frees==6);
    block.free=1; CHECK(binder_alloc_new_buf(&a,4088,0,0,0,1)==&block);
    CHECK(inserts==1 && spare_obj.user_data==storage+4088 && spare_obj.free);
    CHECK(frees==6 && calls==8 && allocations==9 && !invalid && !held);
    return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
