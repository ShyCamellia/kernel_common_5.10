#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the 5.10 scalar routines in userspace, not a kernel boot test."""
import ctypes as c
import mmap
import os
from pathlib import Path
import platform
import re
import subprocess as sp
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / 'arch/arm64/lib'
NAMES = 'memchr memcmp memcpy memmove strcmp strlen strncmp strrchr'.split()
PTR, SIZE, INT = c.c_void_p, c.c_size_t, c.c_int


def assemble(out, tagged):
    # Keep the real PI, weak alias and BTI macros. Only stub out the kernel
    # dependencies that need generated headers or a module export section.
    stub = out / 'asm'
    stub.mkdir()
    (stub / 'assembler.h').write_text('''
#define CPU_BE(code...)
#define CPU_LE(code...) code
#define EXPORT_SYMBOL(name)
#define EXPORT_SYMBOL_NOKASAN(name)
#define UL(x) x
''')
    cpp = [os.environ.get('CPP', 'cpp'), '-P', '-nostdinc', '-x', 'assembler-with-cpp',
           '-D__ASSEMBLY__', '-D__KERNEL__', '-I', out, '-I', ROOT / 'include',
           '-I', ROOT / 'arch/arm64/include']
    if tagged:
        cpp += ['-DCONFIG_KASAN_HW_TAGS', '-DCONFIG_ARM64_BTI_KERNEL']
    objects = []
    for name in NAMES:
        src = sp.check_output(cpp + [LIB / (name + '.S')])
        obj = out / (name + '.o')
        sp.run([os.environ.get('AS', 'as'), '-o', obj], input=src, check=True)
        objects.append(obj)
    so = out / 'string.so'
    sp.run([os.environ.get('LD', 'ld'), '-shared', '-Bsymbolic', '-z', 'defs',
            '-z', 'noexecstack', '-o', so, *objects], check=True)
    return c.CDLL(str(so))


@unittest.skipUnless(platform.machine() == 'aarch64' and sys.byteorder == 'little',
                     'requires a native little-endian AArch64 process')
class Strings(unittest.TestCase):
    def test_scalar(self):
        for tagged in (False, True):
            with self.subTest(tagged=tagged), tempfile.TemporaryDirectory() as tmp:
                lib = assemble(Path(tmp), tagged)
                for name in NAMES:
                    f = getattr(lib, name)
                    self.assertEqual(c.cast(f, PTR).value,
                                     c.cast(getattr(lib, '__pi_' + name), PTR).value)
                    if name in ('memcpy', 'memmove'):
                        self.assertEqual(c.cast(f, PTR).value,
                                         c.cast(getattr(lib, '__' + name), PTR).value)
                lib.memchr.restype, lib.memchr.argtypes = PTR, [PTR, INT, SIZE]
                lib.strrchr.restype, lib.strrchr.argtypes = PTR, [PTR, INT]
                lib.strlen.restype, lib.strlen.argtypes = SIZE, [PTR]
                lib.strcmp.argtypes = [PTR, PTR]
                lib.strncmp.argtypes = lib.memcmp.argtypes = [PTR, PTR, SIZE]
                lib.memmove.restype = lib.memcpy.restype = PTR
                lib.memmove.argtypes = lib.memcpy.argtypes = [PTR, PTR, SIZE]
                self.guarded(lib)

    def guarded(self, lib):
        page = mmap.PAGESIZE
        with mmap.mmap(-1, 5 * page) as buf:
            base = c.addressof(c.c_char.from_buffer(buf))
            protect = c.CDLL(None).mprotect
            protect.argtypes = [PTR, SIZE, INT]
            for i in (0, 2, 4):
                self.assertEqual(protect(base + i * page, page, 0), 0)
            end, other = base + 2 * page, base + 4 * page
            for n in [*range(260), 511, 512, 513, 1023, page - 1]:
                a = end - n
                data = (b'\x01abC\x80\xffz' * (n // 7 + 1))[:n]
                c.memmove(a, data, n)
                for ch in (0, 1, 0x180, -1, 122):
                    pos = data.find(ch & 255)
                    self.assertEqual(lib.memchr(a, ch, n), a + pos if pos >= 0 else None)
                for gap in range(min(16, page - n + 1)):
                    b = other - n - gap
                    c.memset(b, 0x55, n + gap)
                    if b > other - page:
                        c.memset(b - 1, 0x55, 1)
                    self.assertEqual(lib.memcpy(b, a, n), b)
                    if b > other - page:
                        self.assertEqual(c.string_at(b - 1, 1), b'U')
                    self.assertEqual(c.string_at(b, n + gap), data + b'U' * gap)
                    self.assertEqual(lib.memcmp(a, b, n), 0)
                    self.assertEqual(lib.strncmp(a, b, n), 0)
                    if n:
                        c.memset(b + n - 1, 0, 1)
                        for cmp in (lib.memcmp, lib.strncmp):
                            self.assertGreater(cmp(a, b, n), 0)
                            self.assertLess(cmp(b, a, n), 0)
                            self.assertEqual(cmp(a, b, n - 1), 0)
                a -= 1
                c.memmove(a, data + b'\0', n + 1)
                self.assertEqual(lib.strlen(a), n)
                for ch in (0, 1, 256, -1, 123):
                    pos = (data + b'\0').rfind(ch & 255)
                    self.assertEqual(lib.strrchr(a, ch), a + pos if pos >= 0 else None)
                for gap in range(min(16, page - n)):
                    b = other - n - gap - 1
                    c.memmove(b, data + b'\0', n + 1)
                    self.assertEqual(lib.strcmp(a, b), 0)
                    self.assertEqual(lib.strncmp(a, b, SIZE(-1)), 0)
                    if n:
                        c.memset(b + n // 2, 0, 1)
                        self.assertLess(lib.strcmp(b, a), 0)
                        self.assertGreater(lib.strcmp(a, b), 0)
                c.memset(a, ord('A'), n)
                self.assertEqual(lib.strlen(a), n)
                if n >= 3:
                    # Equal up to an embedded NUL, then unequal binary data.
                    b = other - n - 1
                    c.memset(a + 1, 0, 1)
                    c.memmove(b, a, n + 1)
                    c.memset(b + n - 1, 255, 1)
                    self.assertEqual(lib.strncmp(a, b, n), 0)
                    self.assertLess(lib.memcmp(a, b, n), 0)
                for distance in (0, 1, 7, 15, 16, 31, 63, 64, 127):
                    if n + distance > page:
                        continue
                    for x, y in ((0, distance), (distance, 0)):
                        raw = bytearray(i % 251 for i in range(n + distance))
                        start = end - len(raw)
                        c.memmove(start, bytes(raw), len(raw))
                        raw[x:x+n] = raw[y:y+n]
                        self.assertEqual(lib.memmove(start + x, start + y, n), start + x)
                        self.assertEqual(c.string_at(start, len(raw)), raw)


class Masks(unittest.TestCase):
    def test_masks(self):
        header = (ROOT / 'include/linux/cpumask.h').read_text()
        header = header[header.index(' * cpumask_first -'):]
        impl = (ROOT / 'lib/cpumask.c').read_text()
        bitmap = (ROOT / 'include/linux/bitmap.h').read_text()
        source = '\n'.join(re.search(r'^#define ' + name + r'\(.*', bitmap, re.M)[0]
                           for name in ('BITMAP_FIRST_WORD_MASK', 'BITMAP_LAST_WORD_MASK'))
        source += '\n' + bitmap[bitmap.index('#define small_const_nbits'):bitmap.index('#define bitmap_size')]
        source += r'''
#define NULL ((void *)0)
#define BITS_PER_LONG 64
#define cpumask_bits(m) ((m)->bits)
#define cpumask_check(n) ((void)(n))
struct cpumask { unsigned long bits[2]; };
static int __ffs(unsigned long v) { int i=0; while (!(v&1)) { i++; v>>=1; } return i; }
static int __fls(unsigned long v) { int i=0; while (v>>=1) i++; return i; }
#define find_first_bit(...) 200
#define find_last_bit(...) 200
#define find_next_bit(...) 200
#define find_next_and_bit(...) 200
'''
        for name in ('cpumask_first', 'cpumask_last', 'next_cpu_in_word', 'cpumask_next', 'cpumask_next_and'):
            source += re.search(r'^[\w ]+\b' + name + r'\([^;{}]*\)\n\{.*?^\}',
                                header + '\n' + impl, re.M | re.S)[0] + '\n'
        source += r'''
int verify(void) {
    unsigned size=nr_cpumask_bits;
    struct cpumask a={{0}}, b={{0}};
    if (size>64) return cpumask_first(&a)!=200 || cpumask_last(&a)!=200 ||
        cpumask_next(-1,&a)!=200 || cpumask_next_and(-1,&a,&b)!=200;
    unsigned long seed=53;
    for (int t=0;t<2048;t++) {
        seed=seed*6364136223846793005UL+1;
        a.bits[0]=t<64 ? 1UL<<t : t==64 ? 0 : seed;
        b.bits[0]=seed^(seed>>9);
        unsigned last=size;
        for (unsigned i=0;i<=size;i++) {
            unsigned j=i, k=i;
            while (j<size && !(a.bits[0]>>j&1)) j++;
            while (k<size && !((a.bits[0]&b.bits[0])>>k&1)) k++;
            if (!i && cpumask_first(&a)!=j) return 1;
            if (j<size) last=j;
            if (cpumask_next((int)i-1,&a)!=j) return 2;
            if (cpumask_next_and((int)i-1,&a,&b)!=k) return 3;
        }
        if (cpumask_last(&a)!=last) return 4;
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            for size in (8, 32, 64, 128):
                so = Path(tmp) / f'mask{size}.so'
                sp.run([os.environ.get('CC', 'cc'), '-O2', '-fPIC', '-shared', '-nostdlib',
                        f'-Dnr_cpumask_bits={size}U', '-x', 'c', '-', '-o', so],
                       input=source, text=True, check=True)
                self.assertEqual(c.CDLL(str(so)).verify(), 0, size)


if __name__ == '__main__':
    unittest.main()
