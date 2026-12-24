#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run storage helpers against deterministic, in-memory kernel API stubs."""
import ctypes
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def body(path, name):
    pattern = rf'^[\w *]+\b{name}\([^;{{}}]*\)\n\{{.*?^\}}'
    return re.search(pattern, (ROOT / path).read_text(), re.M | re.S)[0] + '\n'


def section(path, start, end):
    src = (ROOT / path).read_text()
    pos = src.index(start)
    return src[pos:src.index(end, pos)]


COMMON = r'''
typedef _Bool bool;
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long size_t, pgoff_t, sector_t;
#define NULL ((void *)0)
#define true 1
#define false 0
#define PAGE_SIZE 4096U
#define CHECK(cond) do { if (!(cond)) return __LINE__; } while (0)
#define unlikely(x) (x)
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define le16_to_cpu(a) (a)
#define le32_to_cpu(a) (a)
#define ENOMEM 12
#define EINVAL 22
#define EFSCORRUPTED 117
#define WARN_ONCE(x,...) (x)
'''


class Storage(unittest.TestCase):
    def run_c(self, code):
        src = COMMON + code
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'test.so'
            subprocess.run([os.getenv('CC', 'cc'), '-O2', '-fPIC', '-shared', '-nostdlib',
                            '-x', 'c', '-', '-o', lib], input=src, text=True, check=True)
            line = ctypes.CDLL(str(lib)).verify()
            if line:
                self.fail(f'line {line}: {src.splitlines()[line - 1]}')

    def test_bio(self):
        bio = 'include/linux/bio.h'
        self.run_c(r'''
struct page { u8 data[PAGE_SIZE]; } pages[12];
enum { READ, REQ_OP_DISCARD, REQ_OP_SECURE_ERASE, REQ_OP_WRITE_SAME, REQ_OP_WRITE_ZEROES };
#define bio_op(b) ((b)->op)
#define kmap_atomic(p) ((void *)(p)->data)
#define kunmap_atomic(p) ((void)0)
#define flush_dcache_page(p) ((void)0)
static void copy(void *d, const void *s, unsigned n) {
    for (unsigned i=0;i<n;i++) ((u8 *)d)[i]=((const u8 *)s)[i];
}
#define memcpy copy
''' + section('include/linux/bvec.h', 'struct bio_vec {', '/* for iterating one bio') + r'''
struct bio { struct bio_vec *bi_io_vec; struct bvec_iter bi_iter; unsigned op; };
''' + section(bio, '#define bio_iter_iovec', '#define bio_iter_page') +
                    body(bio, 'bio_no_advance_iter') +
                    section(bio, 'static inline void bio_advance_iter(', '/*\n * Iterate over all multi-page') +
                    body('block/bio.c', 'bio_copy_data_iter') + r'''
static unsigned seed=17;
static unsigned draw(void) { seed=seed*1664525U+1013904223U; return seed; }
int verify(void) {
    struct bio_vec v[5]; struct bio b={.bi_io_vec=v};
    struct bvec_iter it, ref; struct bio_vec part;
    for (int k=0;k<10000;k++) {
        unsigned size=0;
        for (int j=0;j<5;j++) {
            v[j]=(struct bio_vec){pages,1+draw()%12000,draw()%4096};
            size+=v[j].bv_len;
        }
        unsigned skip=draw()%v[0].bv_len;
        b.bi_iter=(struct bvec_iter){13,1+draw()%(size-skip),0,skip};
        ref=b.bi_iter;
        bio_for_each_segment(part,&b,it) {
            CHECK(part.bv_len && part.bv_offset+part.bv_len<=PAGE_SIZE);
            CHECK(ref.bi_idx==it.bi_idx && ref.bi_bvec_done==it.bi_bvec_done);
            CHECK(ref.bi_sector==it.bi_sector && ref.bi_size==it.bi_size);
            bio_advance_iter(&b,&ref,part.bv_len);
        }
        CHECK(!ref.bi_size && it.bi_sector==ref.bi_sector);
        ref=b.bi_iter;
        bio_for_each_bvec(part,&b,it) {
            CHECK(part.bv_len && ref.bi_idx==it.bi_idx && it.bi_sector==ref.bi_sector);
            bio_advance_iter(&b,&ref,part.bv_len);
        }
        CHECK(!ref.bi_size && ref.bi_idx==it.bi_idx && ref.bi_bvec_done==it.bi_bvec_done);
    }
    v[0]=(struct bio_vec){pages,0,0}; v[1]=(struct bio_vec){pages,8192,0};
    b.bi_iter=(struct bvec_iter){0,8192,0,0}; int steps=0;
    for_each_bvec(part,v,it,b.bi_iter) CHECK(++steps<=3);
    CHECK(steps==3 && it.bi_idx==2 && !it.bi_size);
    for (b.op=1;b.op<=4;b.op++) {
        it=b.bi_iter; bio_advance_iter_single(&b,&it,512);
        CHECK(it.bi_sector==1 && it.bi_size==7680 && !it.bi_idx && !it.bi_bvec_done);
    }
    b.op=READ;
    struct bio_vec out[2]={{pages+4,1536,512},{pages+6,5632,1024}};
    struct bio d={out,{0,7168,0,0},READ};
    for (int j=0;j<8192;j++) pages[j/4096].data[j%4096]=(j%251)+1;
    it=b.bi_iter; ref=d.bi_iter; bio_copy_data_iter(&d,&ref,&b,&it);
    CHECK(!ref.bi_size && it.bi_size==1024 && it.bi_sector==14 && ref.bi_sector==14);
    for(int j=0;j<7168;j++) {
        int ofs=j<1536 ? 4*4096+512+j : 6*4096+1024+j-1536;
        CHECK(pages[ofs/4096].data[ofs%4096]==(j%251)+1);
    }
    CHECK(!pages[4].data[511] && !pages[7].data[2560]);
    return 0;
}
''')

    def test_directory_slots(self):
        self.run_c(r'''
typedef unsigned nid_t, umode_t;
struct inode { int unused; } dir;
struct f2fs_dir_entry { unsigned name_len, ino, hash_code; } entries[16];
struct f2fs_filename { struct { u8 *name; unsigned len; } disk_name; unsigned hash; };
struct f2fs_dentry_ptr { unsigned max; void *bitmap; struct f2fs_dir_entry *dentry;
                         u8 filename[16][8]; };
static unsigned visited, searches, rollbacks;
#define test_bit_le(i,m) ((*(const unsigned *)(m)>>(i))&1U)
static unsigned scan(const void *m, unsigned n, unsigned i, unsigned bit) {
    while (i<n && test_bit_le(i,m)!=bit) ++i;
    return i;
}
#define find_next_bit_le(m,n,i) (++searches,scan(m,n,i,1))
#define find_next_zero_bit_le(m,n,i) scan(m,n,i,0)
#define GET_DENTRY_SLOTS(x) (((x)+7)/8)
#define F2FS_NAME_LEN 255
#define make_dentry_ptr_inline(dir,p,m) do { (p)->max=16; (p)->bitmap=m; (p)->dentry=entries; } while(0)
#define memset(p,c,n) ((void)0)
#define f2fs_get_de_type(d) 0
#define S_SHIFT 1
#define f2fs_add_regular_entry(d,f,p,ino,mode) (visited|=1U<<(ino),0)
#define truncate_inode_pages(...) (++rollbacks)
#define f2fs_truncate_blocks(...) ((void)0)
#define f2fs_remove_dirty_inode(...) ((void)0)
''' + body('fs/f2fs/dir.c', 'f2fs_room_for_filename') +
                    body('fs/f2fs/inline.c', 'f2fs_add_inline_entries') + r'''
int verify(void) {
    for (unsigned i=0;i<16;i++) { entries[i].ino=i; entries[i].name_len=8; }
    for (unsigned m=0;m<65536;m++) {
        for (int slots=1;slots<=17;slots++) {
            int expected=16;
            for (int i=0;i+slots<=16;i++)
                if (!((m>>i)&((1U<<slots)-1))) { expected=i; break; }
            searches=0;
            CHECK(f2fs_room_for_filename(&m,slots,16)==expected);
            CHECK(slots!=1 || !searches);
        }
        visited=0; CHECK(!f2fs_add_inline_entries(&dir,&m) && visited==m);
    }
    unsigned m=0x8007; entries[0].name_len=9; entries[2].name_len=0;
    visited=0; CHECK(!f2fs_add_inline_entries(&dir,&m) && visited==0x8001);
    entries[15].name_len=9;
    CHECK(f2fs_add_inline_entries(&dir,&m)==-EFSCORRUPTED && rollbacks==1);
    return 0;
}
''')

    def test_casefold(self):
        self.run_c(r'''
struct qstr { const u8 *name; unsigned len; };
struct fscrypt_str { u8 *name; unsigned len; };
struct super_block { const struct unicode_map *s_encoding; int strict; } sb;
struct inode { struct super_block *i_sb; int encrypted; } dir;
static int key=1, fail, freed, folds, folded_result;
static u8 plaintext[]="Test";
#define FSTR_INIT(p,n) {p,n}
#define QSTR_INIT(p,n) {p,n}
#define IS_ENCRYPTED(d) ((d)->encrypted)
#define WARN_ON_ONCE(x) (x)
#define fscrypt_has_encryption_key(d) key
#define kmalloc(n,f) (fail==1 ? NULL : plaintext)
#define kfree(p) (freed+=!!(p))
#define fscrypt_fname_disk_to_usr(d,a,b,in,out) ((out)->len=4,fail==2?-22:0)
#define utf8_strncasecmp_folded(u,n,e) (++folds,folded_result)
#define sb_has_strict_encoding(s) ((s)->strict)
static int compare(const u8 *a,const u8 *b,unsigned n) {
    for(unsigned i=0;i<n;i++) if(a[i]!=b[i]) return 1;
    return 0;
}
#define memcmp compare
''' + body('fs/f2fs/dir.c', 'f2fs_match_ci_name') + r'''
int verify(void) {
    struct qstr orig={plaintext,4}, folded={(const u8 *)"test",4};
    dir.i_sb=&sb;
    CHECK(f2fs_match_ci_name(&dir,&folded,&orig,plaintext,4)==1 && !folds);
    CHECK(f2fs_match_ci_name(&dir,&folded,&orig,folded.name,4)==1 && folds==1);
    folded_result=1; CHECK(!f2fs_match_ci_name(&dir,&folded,&orig,plaintext,3));
    folded_result=-22; sb.strict=1;
    CHECK(!f2fs_match_ci_name(&dir,&folded,NULL,folded.name,4));
    sb.strict=0; CHECK(f2fs_match_ci_name(&dir,&folded,NULL,folded.name,4)==1);
    dir.encrypted=1; key=0; folds=0;
    CHECK(f2fs_match_ci_name(&dir,&folded,&orig,plaintext,4)==-EINVAL);
    key=1; fail=1; CHECK(f2fs_match_ci_name(&dir,&folded,&orig,plaintext,4)==-ENOMEM);
    fail=2; CHECK(f2fs_match_ci_name(&dir,&folded,&orig,plaintext,4)==-EINVAL && freed==1);
    fail=0; CHECK(f2fs_match_ci_name(&dir,&folded,&orig,folded.name,4)==1 && freed==2 && !folds);
    return 0;
}
''')

    def test_cluster_check(self):
        self.run_c(r'''
#define CONFIG_F2FS_CHECK_FS 1
typedef unsigned block_t;
struct inode { unsigned i_cluster_size, i_log_cluster_size; } file;
struct dnode_of_data { unsigned data_blkaddr; };
static int bugs, released, puts_count, lookup;
static unsigned start, blocks[4];
#define COMPRESS_ADDR 99
#define NULL_ADDR 0
#define ENOENT 2
#define F2FS_I(i) (i)
#define set_new_dnode(...) ((void)0)
#define f2fs_get_dnode_of_data(d,s,f) (start=(s),(d)->data_blkaddr=blocks[0],lookup)
#define data_blkaddr(a,b,c) blocks[i]
#define is_inode_flag_set(i,f) released
#define f2fs_bug_on(s,x) (bugs+=!!(x))
#define f2fs_put_dnode(p) (++puts_count)
''' + body('fs/f2fs/compress.c', 'f2fs_is_compressed_cluster') + r'''
int verify(void) {
    file.i_cluster_size=4; file.i_log_cluster_size=2;
    CHECK(!f2fs_is_compressed_cluster(&file,7) && start==4);
    blocks[0]=COMPRESS_ADDR; blocks[1]=blocks[2]=blocks[3]=1;
    CHECK(f2fs_is_compressed_cluster(&file,8)==4 && !bugs && start==8);
    blocks[1]=0; released=1; CHECK(f2fs_is_compressed_cluster(&file,10)==3 && !bugs);
    released=0; CHECK(f2fs_is_compressed_cluster(&file,10)==3 && bugs==1);
    lookup=-ENOENT; CHECK(!f2fs_is_compressed_cluster(&file,0));
    lookup=-5; CHECK(f2fs_is_compressed_cluster(&file,0)==-5 && puts_count==6);
    return 0;
}
''')

    def test_readahead(self):
        self.run_c(r'''
#define CONFIG_F2FS_FS_COMPRESSION 1
#define CONFIG_F2FS_FS_DEDUP 1
#define NULL_CLUSTER (~0U)
#define NO_CHECK_TYPE 0
struct inode { unsigned i_cluster_size, i_log_cluster_size; } file;
struct page { unsigned index; } pages[12];
struct readahead_control { unsigned nr, pos; } ra;
struct compress_ctx { struct inode *inode; unsigned log_cluster_size,cluster_size,
    cluster_idx,nr_rpages,nr_cpages; void *rpages,*cpages; };
struct f2fs_map_blocks { int m_pblk,m_lblk,m_len,m_flags,m_seg_type,m_may_create;
    void *m_next_pgofs,*m_next_extent; };
static unsigned probes, inits, queued, single, submits, errors, refs, drops, dedup;
static int bad=-1, alloc_fail;
#define F2FS_I(i) (i)
#define readahead_count(r) ((r)->nr)
#define readahead_page(r) (&pages[(r)->pos++])
#define prefetchw(p) ((void)0)
#define f2fs_compressed_file(i) 1
#define f2fs_cluster_is_empty(c) (!(c)->nr_rpages)
#define f2fs_cluster_can_merge_page(c,n) (!(c)->nr_rpages || (c)->cluster_idx==((n)>>2))
#define f2fs_read_multi_pages(...) (++submits,0)
#define f2fs_destroy_compress_ctx(c,reuse) do { (c)->nr_rpages=0; (c)->cluster_idx=NULL_CLUSTER; } while(0)
#define f2fs_is_compressed_cluster(i,n) (++probes,(int)(n)==bad ? -5 : (int)((n)>>2)!=1)
#define f2fs_init_compress_ctx(c) (++inits,alloc_fail ? -ENOMEM : 0)
#define f2fs_compress_ctx_add_page(c,p) do { (c)->cluster_idx=(p)->index>>2; \
    (c)->nr_rpages++; queued|=1U<<(p)->index; } while(0)
#define inode_inc_read_io(i) (++refs)
#define inode_dec_read_io(i) (--refs)
#define get_inner_inode(i) (++dedup,NULL)
#define put_inner_inode(i) ((void)0)
#define trace_f2fs_dedup_map_readpage(...) ((void)0)
#define memset(...) ((void)0)
#define f2fs_read_single_page(i,p,...) (single|=1U<<(p)->index,0)
#define SetPageError(p) (errors|=1U<<(p)->index)
#define zero_user_segment(...) ((void)0)
#define unlock_page(p) ((void)0)
#define put_page(p) (++drops)
#define __submit_bio(...) ((void)0)
#define f2fs_update_atime(...) ((void)0)
''' + body('fs/f2fs/data.c', 'f2fs_mpage_readpages') + r'''
int verify(void) {
    file.i_cluster_size=4; file.i_log_cluster_size=2;
    for (int i=0;i<12;i++) pages[i].index=i;
    ra.pos=1; ra.nr=10;
    CHECK(!f2fs_mpage_readpages(&file,&ra,NULL));
    CHECK(probes==6 && inits==2 && submits==2 && queued==0x70e && single==0xf0);
    CHECK(!errors && !refs && drops==10 && dedup==4);
    bad=0; CHECK(f2fs_mpage_readpages(&file,NULL,pages)==-5 && errors==1);
    alloc_fail=1; CHECK(f2fs_mpage_readpages(&file,NULL,pages+1)==-ENOMEM && errors==3);
    return 0;
}
''')

    def test_erofs_seek(self):
        self.run_c(r'''
typedef unsigned long long erofs_off_t;
struct inode { struct address_space *i_mapping; erofs_off_t size; } inode_obj;
struct file { struct inode *inode; } file;
struct dir_context { erofs_off_t pos; } ctx;
struct erofs_dirent { unsigned nameoff, padding[2]; };
struct page { struct erofs_dirent first; } page;
static unsigned reads, fills, last_size, stop;
#define EROFS_BLKSIZ PAGE_SIZE
#define file_inode(f) ((f)->inode)
#define i_size_read(d) ((d)->size)
#define read_mapping_page(m,i,f) (++reads,(i)*4096ULL<inode_obj.size ? &page : NULL)
#define IS_ERR(p) (!(p))
#define ERR_PTR(e) ((struct page *)-1)
#define kmap(p) (&(p)->first)
#define kunmap(p) ((void)0)
#define put_page(p) ((void)0)
#define erofs_err(...) ((void)0)
#define blknr_to_addr(i) ((erofs_off_t)(i)*4096)
#define roundup(x,y) (((x)+(y)-1)/(y)*(y))
static int erofs_fill_dentries(struct inode *d, struct dir_context *ctx,
    struct erofs_dirent *de, unsigned *ofs, unsigned nameoff, unsigned maxsize) {
    ++fills; last_size=maxsize; if (stop) return 1; *ofs=maxsize; return 0;
}
''' + body('fs/erofs/dir.c', 'erofs_readdir') + r'''
int verify(void) {
    file.inode=&inode_obj; page.first.nameoff=36; inode_obj.size=200; ctx.pos=40;
    CHECK(!erofs_readdir(&file,&ctx) && ctx.pos==200 && reads==1 && !fills);
    inode_obj.size=4096+150; ctx.pos=4095; reads=0;
    CHECK(!erofs_readdir(&file,&ctx) && ctx.pos==inode_obj.size && reads==2 && last_size==150);
    ctx.pos=13; stop=1; CHECK(!erofs_readdir(&file,&ctx) && ctx.pos==24);
    page.first.nameoff=7; CHECK(erofs_readdir(&file,&ctx)==-EFSCORRUPTED);
    return 0;
}
''')

    def test_erofs_xattr(self):
        self.run_c(r'''
typedef unsigned int uint, __le32;
struct erofs_inode { unsigned xattr_isize, flags, xattr_shared_count; unsigned *xattr_shared_xattrs; } vi;
struct inode { struct super_block *i_sb; } file;
struct erofs_xattr_ibody_header { unsigned h_shared_count; } header;
struct xattr_iter { unsigned blkaddr,ofs; void *page,*kaddr; };
static unsigned locks, wakes, data;
#define ENOATTR 61
#define EOPNOTSUPP 95
#define ERESTARTSYS 512
#define EROFS_I(i) (&vi_storage)
#define EROFS_SB(sb) NULL
#define EROFS_BLKSIZ PAGE_SIZE
#define test_bit(b,p) (*(p))
#define set_bit(b,p) (*(p)=1)
#define smp_mb() ((void)0)
#define wait_on_bit_lock(...) (++locks,0)
#define clear_and_wake_up_bit(...) (++wakes)
#define erofs_err(...) ((void)0)
#define DBG_BUGON(x) ((void)0)
#define erofs_blknr(x) 0
#define erofs_blkoff(x) 0
#define erofs_get_meta_page(s,b) (&header)
#define kmap(p) (p)
#define kmap_atomic(p) (p)
#define IS_ERR(p) 0
#define PTR_ERR(p) (-5)
#define kmalloc_array(...) (&data)
#define kfree(p) ((void)0)
#define xattr_iter_end(...) ((void)0)
static struct erofs_inode vi_storage;
''' + body('fs/erofs/xattr.c', 'init_inode_xattrs') + r'''
int verify(void) {
    CHECK(init_inode_xattrs(&file)==-ENOATTR && !locks && !wakes);
    vi_storage.xattr_isize=1; CHECK(init_inode_xattrs(&file)==-EFSCORRUPTED);
    vi_storage.xattr_isize=sizeof(header); CHECK(init_inode_xattrs(&file)==-EOPNOTSUPP);
    vi_storage.xattr_isize+=4; CHECK(!init_inode_xattrs(&file) && vi_storage.flags);
    CHECK(!init_inode_xattrs(&file) && locks==3 && wakes==3);
    return 0;
}
''')


if __name__ == '__main__':
    unittest.main()
