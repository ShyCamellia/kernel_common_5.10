#!/usr/bin/env python3
"""Compile the changed functions with deterministic stubs, not a kernel or a timing benchmark."""
import csv
import ctypes
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SAMPLER = ROOT / 'ci/device/perf7-benchmark.sh'


def function(path, signature):
    source = (ROOT / path).read_text()
    start = source.index(signature)
    return source[start:source.index('\n}', start) + 2]


# Exact reference behavior of 7c76338fa0b4:block/blk-merge.c. Keeping the
# reference in the test makes it work in the CI depth-one checkout without
# fetching a moving branch or depending on a local EXP/Ace2V ref.
BASELINE_MERGE = r'''
static enum bio_merge_status baseline(struct request_queue *q,
                                       struct request *rq,
                                       struct bio *bio,
                                       unsigned int nr_segs,
                                       bool sched_allow_merge)
{
    if (!blk_rq_merge_ok(rq, bio))
        return BIO_MERGE_NONE;
    switch (blk_try_merge(rq, bio)) {
    case ELEVATOR_BACK_MERGE:
        if (!sched_allow_merge || blk_mq_sched_allow_merge(q, rq, bio))
            return bio_attempt_back_merge(rq, bio, nr_segs);
        break;
    case ELEVATOR_FRONT_MERGE:
        if (!sched_allow_merge || blk_mq_sched_allow_merge(q, rq, bio))
            return bio_attempt_front_merge(rq, bio, nr_segs);
        break;
    case ELEVATOR_DISCARD_MERGE:
        return bio_attempt_discard_merge(q, rq, bio);
    default:
        return BIO_MERGE_NONE;
    }
    return BIO_MERGE_FAILED;
}
'''


PRELUDE = '''
typedef _Bool bool;
#define false 0
#define true 1
#define NULL ((void *)0)
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
'''

BLOCK = '''
enum elv_merge { ELEVATOR_NO_MERGE, ELEVATOR_FRONT_MERGE, ELEVATOR_BACK_MERGE, ELEVATOR_DISCARD_MERGE };
enum bio_merge_status { BIO_MERGE_OK, BIO_MERGE_NONE, BIO_MERGE_FAILED };
struct request_queue { int unused; };
struct request { unsigned long sector, length; };
struct bio { struct { unsigned long bi_sector; } bi_iter; };
static int mode, checks, scheduler, called;
#define blk_rq_pos(r) ((r)->sector)
#define blk_rq_sectors(r) ((r)->length)
#define bio_sectors(b) 4UL
#define blk_discard_mergable(r) (mode & 1)
#define blk_integrity_rq(r) (mode & 2)
#define blk_rq_merge_ok(r,b) (++checks, (mode & 4))
#define blk_mq_sched_allow_merge(q,r,b) (++scheduler, (mode & 8))
#define RESULT(n) (called = n, (mode & 16) ? BIO_MERGE_OK : BIO_MERGE_FAILED)
#define bio_attempt_back_merge(r,b,s) RESULT(1)
#define bio_attempt_front_merge(r,b,s) RESULT(2)
#define bio_attempt_discard_merge(q,r,b) RESULT(3)
'''
BLOCK_TEST = '''
int verify(void) {
    struct request r = { 8, 8 };
    struct bio b;
    for (mode=0; mode<64; mode++) {
        for (unsigned long s=0; s<32; s++) {
            b.bi_iter.bi_sector = s;
            checks = scheduler = called = 0;
            int status = blk_attempt_bio_merge(NULL, &r, &b, 1, !!(mode & 32));
            int kind = (mode & 1) ? 3 : s==16 ? 1 : s==4 ? 2 : 0;
            int compatible = kind && (mode & 4);
            int ask = compatible && kind!=3 && (mode & 32);
            int allowed = compatible && (!ask || (mode & 8));
            CHECK(status == (!compatible ? BIO_MERGE_NONE : allowed && (mode & 16) ? BIO_MERGE_OK : BIO_MERGE_FAILED));
            CHECK(called == (allowed ? kind : 0));
            CHECK(scheduler == ask);
            CHECK(checks == !!(kind || (mode & 2)));
        }
    }
    return 0;
}
'''

F2FS = '''
typedef long long loff_t;
typedef unsigned long pgoff_t;
typedef unsigned int block_t;
struct inode { int i_ino, i_nlink; };
struct mapping { struct inode *host; };
struct page { struct mapping *mapping; pgoff_t index; };
struct extent_info { block_t blk; pgoff_t fofs; };
struct dnode_of_data { block_t data_blkaddr; bool node_changed; };
struct f2fs_sb_info { int unused; };
static int mode, nodes, lookups, locks, releases, reservations;
#define PAGE_SIZE 4096
#define PAGE_MASK (~4095UL)
#define NULL_ADDR 0
#define FI_NO_PREALLOC 1
#define FI_DATA_EXIST 2
#define MAX_INLINE_DATA(i) 64
#define F2FS_GET_BLOCK_DEFAULT 3
#define F2FS_GET_BLOCK_PRE_AIO 4
#define f2fs_has_inline_data(i) (mode & 1)
#define f2fs_compressed_file(i) (mode & 2)
#define f2fs_is_atomic_file(i) (mode & 4)
#define f2fs_verity_in_progress(i) (mode & 8)
#define PageUptodate(p) (mode & 16)
#define i_size_read(i) ((mode & 32) ? 8200 : 12288)
#define is_inode_flag_set(i,f) (mode & 128)
#define f2fs_do_map_lock(s,f,l) (locks += (l) ? 1 : -1)
#define f2fs_get_node_page(s,i) (++nodes,page)
#define IS_ERR(p) 0
#define PTR_ERR(p) (-1)
#define set_new_dnode(d,i,p,n,z) do { (d)->data_blkaddr=0; (d)->node_changed=false; } while (0)
#define f2fs_do_read_inline_data(p,i) ((void)0)
#define set_inode_flag(i,f) ((void)0)
#define set_page_private_inline(p) ((void)0)
#define f2fs_convert_inline_page(d,p) (-1)
#define f2fs_get_block(d,i) (++reservations, (d)->data_blkaddr=101,0)
#define f2fs_lookup_read_extent_cache(i,x,e) (++lookups,(e)->blk=100,(e)->fofs=1,(mode & 64))
#define f2fs_get_dnode_of_data(d,i,l) ((d)->data_blkaddr=(mode & 256) ? 0 : 101,0)
#define f2fs_put_dnode(d) (++releases)
#define WARN_ON(b) ((void)0)
'''
F2FS_TEST = '''
int verify(void) {
    struct inode inode = {1,1};
    struct mapping mapping = {&inode};
    struct page page = {&mapping,2};
    for (mode=0; mode<1024; mode++) {
        int len = (mode & 512) ? 4096 : 64;
        block_t address = 0;
        bool changed = false;
        nodes = lookups = locks = releases = reservations = 0;
        int ret = prepare_write_begin(NULL, &page, 8192, len, &address, &changed);
        int prealloc = !(mode & (1|8|128)) && len==4096;
        int fast = !(mode & (1|2|4|8|32|512)) && (mode & 16) && (mode & 64);
        CHECK(!locks && nodes==releases);
        CHECK((nodes==0) == (prealloc || fast));
        CHECK(ret == ((mode & 1) ? -1 : 0));
        CHECK(!changed);
        if (prealloc || (mode & 1)) CHECK(!lookups && !reservations);
        else {
            CHECK(lookups==1);
            CHECK(address==101);
            CHECK(reservations==(!(mode & 64) && (mode & 256)));
        }
    }
    return 0;
}
'''


class Perf7(unittest.TestCase):
    def compile_test(self, code):
        cc = os.getenv('CC', 'cc')
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'verify.so'
            cmd = [cc, '-shared', '-nostdlib', '-o', str(lib)]
            if Path(cc).name != 'tcc':
                cmd += ['-fPIC', '-O2', '-x', 'c']
            subprocess.run(cmd + ['-'], input=PRELUDE + code, text=True, check=True)
            self.assertEqual(ctypes.CDLL(str(lib)).verify(), 0, 'failed C harness line')

    def test_merge(self):
        path = 'block/blk-merge.c'
        self.compile_test(BLOCK + function(path, 'enum elv_merge blk_try_merge(') + '\n' +
                          function(path, 'static enum bio_merge_status blk_attempt_bio_merge(') + BLOCK_TEST)

    def test_merge_equivalence_and_filtering(self):
        path = 'block/blk-merge.c'
        candidate = function(path, 'static enum bio_merge_status blk_attempt_bio_merge(')
        self.compile_test(BLOCK.replace('#define bio_sectors(b) 4UL',
                                       'static unsigned long sectors;\n#define bio_sectors(b) sectors') +
                          function(path, 'enum elv_merge blk_try_merge(') + '\n' +
                          BASELINE_MERGE + '\n' + candidate + r'''
int verify(void) {
    unsigned long values[] = {0, 1, 4, 8, 16, 32, ~0UL - 16, ~0UL - 1, ~0UL};
    unsigned long cases = 0, original_checks = 0, candidate_checks = 0;
    for (mode=0; mode<64; mode++) for (int i=0; i<9; i++)
    for (int k=0; k<9; k++) for (int l=0; l<9; l++) for (int s=0; s<9; s++) {
        struct request r = {values[i], values[k]};
        struct bio b;
        b.bi_iter.bi_sector = values[s];
        sectors = values[l];
        checks = scheduler = called = 0;
        int before = baseline(NULL, &r, &b, 1, !!(mode & 32));
        int old_checks = checks, old_scheduler = scheduler, old_called = called;
        checks = scheduler = called = 0;
        int after = blk_attempt_bio_merge(NULL, &r, &b, 1, !!(mode & 32));
        CHECK(before == after && old_scheduler == scheduler && old_called == called);
        CHECK(checks <= old_checks);
        if ((mode & 3) || called)
            CHECK(checks == old_checks);
        cases++;
        original_checks += old_checks;
        candidate_checks += checks;
    }
    CHECK(cases == 419904);
    CHECK(candidate_checks < original_checks);
    return 0;
}
''')

    def test_overwrite(self):
        code = function('fs/f2fs/data.c', 'static int prepare_write_begin(')
        self.compile_test(F2FS + code + F2FS_TEST)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, PERF7_FIXTURE=root)
            for path, value in {'proc/pressure/memory': 'some avg10=0.10 total=77\nfull total=1',
                                'proc/meminfo': 'CmaFree: 0 kB', 'proc/vmstat': 'pswpin 123',
                                'sys/block/zram0/hybridswap_meminfo': 'EST: 8 KB\nZSU_O: 67 KB',
                                'sys/block/zram0/comp_algorithm': 'lzo [lz4] zstd',
                                'sys/devices/system/cpu/cpufreq/policy4/scaling_governor': 'sugov_ext'}.items():
                file = Path(root) / path
                file.parent.mkdir(exist_ok=True, parents=True)
                file.write_text(value+'\n')
            data = subprocess.check_output(['sh', SAMPLER, '1', '5'], env=env, text=True, timeout=10)
            rows = list(csv.DictReader(io.StringIO(data)))
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertNotIn(None, row)
                self.assertNotIn(None, row.values())
                self.assertEqual(row['memory_some_us'], '77')
                self.assertEqual(row['io_some_us'], 'unknown')
                self.assertEqual(row['cma_free_kib'], '0')
                self.assertEqual(row['pswpin'], '123')
                self.assertEqual(row['hybrid_zsu_o_kib'], '67')
                self.assertEqual(row['zram_active'], 'lz4')
                self.assertEqual(row['policy4_governor'], 'sugov_ext')
            for arg in ['0','00','08','1:1','-1','601']:
                bad = subprocess.run(['sh', SAMPLER, arg], env=env, capture_output=True, timeout=3)
                self.assertEqual(bad.returncode, 2)


if __name__ == '__main__':
    unittest.main()
