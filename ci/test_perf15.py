# SPDX-License-Identifier: GPL-2.0
"""Perf15: compile network helpers with deterministic packet and queue mocks."""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

NET = Path(__file__).resolve().parents[1] / 'net'


def function(path, start):
    src = (NET / path).read_text()
    i = src.index('\n' + start) + 1
    return src[i:src.index('\n}', i) + 2] + '\n'


BASE = '''
#define NULL ((void *)0)
#define bool _Bool
#define true 1
#define false 0
#define likely(x) (x)
#define unlikely(x) (x)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define MSG_PEEK 2
#define MSG_DONTWAIT 64
#define EAGAIN 11
#define WRITE_ONCE(x,v) ((x)=(v))
typedef unsigned int u32;
struct sk_buff { struct sk_buff *next; int len,peeked,users,seq,tcp_flags; };
struct sk_buff_head { struct sk_buff *next,*prev; int lock; };
struct udp_sock { struct sk_buff_head reader_queue; int forward_deficit; };
struct sock { struct sk_buff_head sk_receive_queue; struct udp_sock up;
              int sk_rcvbuf,sk_forward_alloc,sk_rmem_alloc; };
#define udp_sk(s) (&(s)->up)
#define skb_queue_walk(q,p) for ((p)=(q)->next;(p);(p)=(p)->next)
#define skb_queue_empty(q) (!(q)->next)
#define skb_queue_empty_lockless(q) skb_queue_empty(q)
#define spin_lock(p) (++*(p))
#define spin_unlock(p) (--*(p))
#define spin_lock_bh(p) spin_lock(p)
#define spin_unlock_bh(p) spin_unlock(p)
static int splices;
static void skb_queue_splice_tail_init(struct sk_buff_head *a,struct sk_buff_head *b) {
    splices++;
    if(!a->next) return;
    if(b->prev) b->prev->next=a->next; else b->next=a->next;
    b->prev=a->prev; a->next=a->prev=NULL;
}
'''
QUEUE = '''
static int calls, fail;
static struct sk_buff *__skb_dequeue(struct sk_buff_head *q) {
    struct sk_buff *p=q->next; calls++;
    if(p) { q->next=p->next; p->next=NULL; if(!q->next) q->prev=NULL; }
    return p;
}
#define skb_set_peeked(p) (fail?NULL:((p)->peeked=1,(p)))
#define IS_ERR(p) (!(p))
#define PTR_ERR(p) (-12)
#define refcount_inc(p) (++*(p))
''' + function('core/datagram.c', 'struct sk_buff *__skb_try_recv_from_queue(')

COPY = '''
#define NULL ((void *)0)
#define bool _Bool
#define false 0
#define true 1
#define unlikely(x) (x)
#define WARN_ON_ONCE(x) (x)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
typedef int gfp_t;
extern void *memcpy(void *, const void *, unsigned long);
extern void *memset(void *, int, unsigned long);
extern int memcmp(const void *,const void *,unsigned long);
struct skb_shared_info { int gso_type; };
struct sk_buff { unsigned char *head,*data; int len,data_len,tail,cloned; struct skb_shared_info sh; };
static unsigned char dest[512]; static struct sk_buff out;
static int fail, freed, slow, headers;
#define skb_is_nonlinear(s) ((s)->data_len)
#define skb_shinfo(s) (&(s)->sh)
#define SKB_GSO_FRAGLIST 1
#define skb_headroom(s) ((s)->data-(s)->head)
#define skb_end_offset(s) 256
#define skb_cloned(s) ((s)->cloned)
#define skb_tailroom(s) (512-(s)->tail)
#define skb_tail_pointer(s) ((s)->head+(s)->tail)
#define skb_copy_from_linear_data_offset(s,o,d,n) memcpy(d,(s)->data+(o),n)
#define __alloc_skb(n,g,f,c) alloc(n)
#define skb_reserve(s,h) ((s)->data+=(h),(s)->tail+=(h))
#define skb_put(s,n) ((s)->tail+=(n),(s)->len+=(n))
#define skb_copy_header(n,s) (headers++)
#define skb_headers_offset_update(n,d) ((void)0)
#define kfree_skb(s) (freed++)
static struct sk_buff *alloc(int n) {
    if(n>512) return NULL;
    memset(dest,0xcc,sizeof(dest)); memset(&out,0,sizeof(out)); out.data=out.head=dest; return &out;
}
static int skb_copy_bits(const struct sk_buff *s,int off,void *d,int len) {
    slow++; memcpy(d,s->data+off,fail?len/2:len); return fail?-14:0;
}
''' + ''.join(function('core/skbuff.c', s) for s in (
    'static inline int skb_copy_full_data(', 'struct sk_buff *skb_copy(',
    'struct sk_buff *skb_copy_expand('))


class Network(unittest.TestCase):
    def run_c(self, src):
        with tempfile.TemporaryDirectory() as d:
            code = Path(d) / 'net.c'
            code.write_text(src)
            lib = str(Path(d) / 'net.so')
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-shared', '-nostdlib',
                            '-fPIC', '-o', lib, str(code)], check=True)
            line = ctypes.CDLL(lib).check()
            self.assertEqual(line, 0, 'C case failed on line %d' % line)

    def test_copy(self):
        self.run_c(COPY + '''
int check(void) {
    unsigned char buf[256]; struct sk_buff s={0}; s.head=buf;
    for(int i=0;i<256;i++) buf[i]=(i*13+7)&255;
    for(int h=0;h<=32;h++) for(int n=0;n<130;n++) for(int frag=0;frag<2;frag++) {
        s.data=buf+h; s.len=n; s.data_len=frag && n; slow=0;
        CHECK(skb_copy(&s,0)==&out && !memcmp(dest,buf,h+n) && out.tail==h+n);
        CHECK(slow==s.data_len);
        for(int newh=0;newh<=48;newh+=8) {
            int copy=h<newh?h:newh;
            CHECK(skb_copy_expand(&s,newh,5,0)==&out && out.tail==newh+n);
            CHECK(!memcmp(dest+newh-copy,buf+h-copy,n+copy));
            CHECK(dest[newh+n]==0xcc && (newh==copy || dest[newh-copy-1]==0xcc));
        }
    }
    fail=1; headers=0; CHECK(!skb_copy(&s,0) && !skb_copy_expand(&s,16,0,0));
    CHECK(freed==2 && !headers); return 0;
}
''')

    def test_coalesce(self):
        # Only the tailroom case is changed; stop before page ownership transfer.
        part = function('core/skbuff.c', 'bool skb_try_coalesce(').split('to_shinfo =')[0]
        self.run_c(COPY + part + 'return false;\n}\n' + '''
int check(void) {
    unsigned char src[12]={1,2,3,4}; struct sk_buff s={0}; int delta=9; bool stolen;
    s.data=src; s.len=12; alloc(40); out.tail=out.len=3;
    CHECK(skb_try_coalesce(&out,&s,&stolen,&delta) && !stolen && !delta);
    CHECK(!slow && out.tail==15 && !memcmp(dest+3,src,12));
    s.data_len=4; fail=1; delta=7;
    CHECK(!skb_try_coalesce(&out,&s,&stolen,&delta) && out.tail==15 && out.len==15 && delta==7);
    fail=0; CHECK(skb_try_coalesce(&out,&s,&stolen,&delta) && slow==2 && out.tail==27);
    out.cloned=1; CHECK(!skb_try_coalesce(&out,&s,&stolen,&delta) && out.tail==27); return 0;
}
''')

    def test_queue(self):
        self.run_c(BASE + QUEUE + '''
int check(void) {
    struct sock s={0}; struct sk_buff_head q={0}; struct sk_buff a={0},b={0},*last;
    int off=8,err=0; CHECK(!__skb_try_recv_from_queue(&s,&q,0,&off,&err,&last) && off==8);
    q.next=&a; q.prev=a.next=&b; b.len=7; off=0; fail=1;
    CHECK(!__skb_try_recv_from_queue(&s,&q,2,&off,&err,&last) && err==-12 && !a.users);
    fail=0; CHECK(__skb_try_recv_from_queue(&s,&q,2,&off,&err,&last)==&a && a.peeked && a.users==1);
    CHECK(__skb_try_recv_from_queue(&s,&q,2,&off,&err,&last)==&b && b.users==1 && last==&b);
    off=7; CHECK(!__skb_try_recv_from_queue(&s,&q,2,&off,&err,&last) && off==7);
    off=-1; CHECK(__skb_try_recv_from_queue(&s,&q,2,&off,&err,&last)==&a && off==0);
    off=9; CHECK(__skb_try_recv_from_queue(&s,&q,0,&off,&err,&last)==&a && q.next==&b && !off && last==&b);
    CHECK(__skb_try_recv_from_queue(&s,&q,0,&off,&err,&last)==&b && !q.next && last==&b); return 0;
}
''')

    def test_udp_receive(self):
        self.run_c(BASE + QUEUE + '''
#define sock_rcvtimeo(s,x) 0
#define sock_error(s) 0
#define sk_can_busy_loop(s) 0
#define sk_busy_loop(s,f) ((void)0)
#define __skb_wait_for_more_packets(s,q,e,t,l) 1
static int direct,locked;
#define udp_skb_destructor(s,p) (direct++)
#define udp_skb_dtor_locked(s,p) (locked+=(s)->sk_receive_queue.lock)
''' + function('ipv4/udp.c', 'struct sk_buff *__skb_recv_udp(') + '''
int check(void) {
    struct sock s={0}; struct sk_buff a={0},b={0}; int off=0,err=0;
    CHECK(!__skb_recv_udp(&s,0,1,&off,&err) && err==-EAGAIN && !calls);
    s.sk_receive_queue.next=&a; a.next=s.sk_receive_queue.prev=&b; a.len=b.len=4;
    CHECK(__skb_recv_udp(&s,0,1,&off,&err)==&a && locked==1 && calls==1 && splices==1);
    CHECK(__skb_recv_udp(&s,2,1,&off,&err)==&b && !direct && b.users==1);
    CHECK(__skb_recv_udp(&s,0,1,&off,&err)==&b && direct==1 && calls==2);
    CHECK(!s.sk_receive_queue.lock && !s.up.reader_queue.lock); return 0;
}
''')

    def test_rmem(self):
        self.run_c(BASE + '''
#define PAGE_SIZE 4096
#define SK_MEM_QUANTUM_SHIFT 12
static int released;
#define __sk_mem_reduce_allocated(s,n) (released+=(n))
#define atomic_sub(n,p) (*(p)-=(n))
''' + function('ipv4/udp.c', 'static void udp_rmem_release(') + '''
int check(void) {
    for(int mode=0;mode<8;mode++) for(int n=1;n<=8192;n++) {
        struct sock s={0}; struct sk_buff a={0}; int partial=mode&1,held=!!(mode&2);
        int total=n+127, defer=partial && total<4096 && (mode&4);
        int amt=defer?0:((total+128-partial)&~4095);
        if(mode&4) s.up.reader_queue.next=s.up.reader_queue.prev=&a;
        s.sk_receive_queue.lock=held; s.sk_rcvbuf=16384; s.sk_forward_alloc=128;
        s.sk_rmem_alloc=20000; s.up.forward_deficit=127; splices=released=0;
        udp_rmem_release(&s,n,partial,held);
        CHECK(s.up.forward_deficit==(defer?total:0) && s.sk_receive_queue.lock==held);
        CHECK(released==amt/4096 && splices==!defer && s.sk_rmem_alloc==20000-(defer?0:total));
        CHECK(s.sk_forward_alloc==128+(defer?0:total-amt));
    }
    return 0;
}
''')

    def test_tcp_walk(self):
        walk = function('ipv4/tcp.c', 'int tcp_recvmsg(').split('/* Next get a buffer. */')[1]
        walk = walk.split('/* Well, if we have backlog')[0]
        self.run_c(BASE + '''
#define TCP_SKB_CB(p) (p)
#define TCPHDR_SYN 2
#define TCPHDR_FIN 1
#define before(x,y) ((int)((x)-(y))<0)
#define WARN(x,...) (x)
#define pr_err_once(...) ((void)0)
static struct sk_buff *visit(struct sock *sk,u32 *seq,int flags) {
    struct sk_buff *last,*skb; u32 offset;
''' + walk + '''
found_fin_ok:
found_ok_skb:
    return last;
}
int check(void) {
    struct sock s={0}; struct sk_buff a={0},b={0}; u32 seq=0;
    CHECK(!visit(&s,&seq,2)); s.sk_receive_queue.next=&a; a.next=s.sk_receive_queue.prev=&b;
    a.len=4; b.seq=4; b.len=4; CHECK(visit(&s,&seq,0)==&a);
    seq=4; CHECK(visit(&s,&seq,2)==&b); seq=8; CHECK(visit(&s,&seq,2)==&b);
    a.tcp_flags=1; seq=4; CHECK(visit(&s,&seq,2)==&a); return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
