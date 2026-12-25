# SPDX-License-Identifier: GPL-2.0
"""Execute the Perf18 decision paths with deterministic kernel API stubs."""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def function(path, signature):
    text = (ROOT / path).read_text()
    start = text.index('\n' + signature) + 1
    return text[start:text.index('\n}', start) + 2] + '\n'


class Perf18(unittest.TestCase):
    def run_c(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'test.c'
            lib = src.with_suffix('.so')
            src.write_text('''
#define bool _Bool
#define true 1
#define false 0
#define NULL ((void *)0)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
typedef long long loff_t;
typedef unsigned long pgoff_t;
''' + body)
            subprocess.run([os.getenv('CC', 'cc'), '-shared', '-nostdlib', '-fPIC', '-O2',
                            '-Werror', '-o', str(lib), str(src)], check=True)
            self.assertEqual(ctypes.CDLL(str(lib)).check(), 0, body)

    def test_writeback(self):
        self.run_c('''
struct bdi_writeback { int unused; };
struct dirty_throttle_control {
    struct bdi_writeback *wb;
    unsigned long avail, dirty, bg_thresh;
};
static unsigned long global, local, approximate, exact, gt, mt;
static int enabled, sums, estimates;
#define GDTC_INIT(w) .wb=(w), .bg_thresh=gt
#define MDTC_INIT(w,g) .wb=(w), .bg_thresh=mt
#define mdtc_valid(m) enabled
#define global_dirtyable_memory() 100
#define global_node_page_state(x) global
#define domain_dirty_limits(d) ((void)0)
#define wb_calc_thresh(w,t) ((t)/2)
#define wb_stat_error() 4
#define wb_stat_sum(w,k) (++sums,exact)
#define wb_stat(w,k) (++estimates,approximate)
#define mem_cgroup_wb_stats(w,f,h,d,b) (*(d)=local)
#define mdtc_calc_avail(m,f,h) ((void)0)
''' + function('mm/page-writeback.c', 'bool wb_over_bg_thresh(') + '''
int check(void) {
    struct bdi_writeback w={0};
    exact=1; CHECK(wb_over_bg_thresh(&w) && sums==1 && !estimates);
    gt=14; exact=7; approximate=99; CHECK(!wb_over_bg_thresh(&w));
    gt=16; approximate=8; exact=99; CHECK(!wb_over_bg_thresh(&w));
    CHECK(sums==2 && estimates==1);
    enabled=1; mt=0; CHECK(wb_over_bg_thresh(&w) && sums==3);
    mt=16; CHECK(!wb_over_bg_thresh(&w) && estimates==4);
    local=17; CHECK(wb_over_bg_thresh(&w) && estimates==5);
    global=17; CHECK(wb_over_bg_thresh(&w) && estimates==5);
    return 0;
}
''')

    def test_eof(self):
        text = (ROOT / 'mm/filemap.c').read_text()
        lookup = text.index('page = find_get_page(mapping, index);', text.index('trace_android_vh_filemap_read('))
        start = text.rindex('find_page:', 0, lookup)
        self.assertIn('isize = i_size_read(inode);', text[lookup:text.index('no_cached_page:', lookup)])
        self.run_c('''
#define PAGE_SHIFT 12
#define unlikely(x) (x)
#define fatal_signal_pending(x) signal
#define EINTR 4
#define i_size_read(i) size
static int fetch(pgoff_t index, unsigned offset, loff_t size, int signal) {
    int error=0;
''' + text[start:lookup] + '''
    return 1;
out: return error;
}
int check(void) {
    for(long long size=0;size<=8193;size++) {
        for(long long pos=size?size-1:0;pos<=size+1;pos++)
            CHECK(fetch(pos>>12,pos&4095,size,0)==(pos<size));
    }
    CHECK(fetch(0,0,0,1)==-4);
    CHECK(fetch(1UL<<25,9,(1LL<<37)+9,0)==0);
    return 0;
}
''')

    def test_precache(self):
        self.run_c('''
struct f2fs_inode_info { int i_gc_rwsem[1]; };
struct inode { struct f2fs_inode_info fi; int disabled; };
struct f2fs_map_blocks { unsigned long m_lblk,m_pblk,m_len,*m_next_pgofs,*m_next_extent;
    int m_seg_type,m_may_create; };
#define F2FS_I(i) (&(i)->fi)
#define is_inode_flag_set(i,f) ((i)->disabled)
#define EOPNOTSUPP 95
#define NO_CHECK_TYPE 0
#define WRITE 0
#define F2FS_GET_BLOCK_PRECACHE 1
#define max_file_blocks(i) 8
#define f2fs_down_write(l) (++*(l))
#define f2fs_up_write(l) (--*(l))
static int calls, hole, failure;
static int f2fs_map_blocks(struct inode *i,struct f2fs_map_blocks *m,int create,int mode) {
    if(i->fi.i_gc_rwsem[0]!=1 || create || mode!=1 || ++calls>8) return -99;
    if(calls==failure) return -5;
    m->m_len=calls==hole?0:2;
    *m->m_next_extent=m->m_lblk+2;
    return 0;
}
''' + function('fs/f2fs/file.c', 'int f2fs_precache_extents(') + '''
int check(void) {
    struct inode i={0};
    CHECK(!f2fs_precache_extents(&i) && calls==4);
    calls=0; hole=1; CHECK(!f2fs_precache_extents(&i) && calls==1);
    calls=0; hole=3; CHECK(!f2fs_precache_extents(&i) && calls==3);
    calls=0; failure=2; CHECK(f2fs_precache_extents(&i)==-5 && calls==2);
    i.disabled=1; CHECK(f2fs_precache_extents(&i)==-95 && calls==2);
    CHECK(!i.fi.i_gc_rwsem[0]); return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
