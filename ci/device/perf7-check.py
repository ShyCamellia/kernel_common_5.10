#!/usr/bin/env python3
"""Test only new temporary files, and reject measurements from a different kernel."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import re
import runpy
import statistics
import subprocess
import tempfile
import threading

HERE = Path(__file__).resolve().parent
PAGE = 4096


def check_kernel(expected, running):
    if not re.fullmatch('[0-9a-f]{12,40}', expected):
        raise ValueError('expected a 12–40 digit lowercase commit prefix')
    match = re.search(r'-g([0-9a-f]{12,40})$', running)
    if not match or not (expected.startswith(match[1]) or match[1].startswith(expected)):
        raise ValueError(f'unexpected kernel {running}; expected {expected}')


def write(fd, offset, data):
    if os.pwrite(fd, data, offset) != len(data):
        raise IOError('short pwrite')


def verify(fd, expected, case):
    os.fsync(fd)
    if os.fstat(fd).st_size != len(expected):
        raise IOError(f'{case}: file size mismatch')
    if os.pread(fd, len(expected), 0) != expected:
        raise IOError(f'{case}: read-back mismatch')
    # A hint, not a guarantee that all pages have been evicted.
    os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    if os.pread(fd, len(expected), 0) != expected:
        raise IOError(f'{case}: second read-back mismatch')


def cases(directory):
    passed = []
    with tempfile.TemporaryFile(dir=directory) as tmp:
        fd = tmp.fileno()
        expected = bytearray()
        for name, start, size in [('small', 0, 31), ('extend', 16, 4 * PAGE),
                                  ('cross-page', PAGE - 7, 17), ('full-page', PAGE, PAGE),
                                  ('end-at-eof', 4 * PAGE, 16), ('cross-eof', 4 * PAGE + 10, 45),
                                  ('sparse', PAGE * 127, 23), ('fill-hole', 32 * PAGE + 12, 257)]:
            data = os.urandom(size)
            write(fd, start, data)
            if start > len(expected):
                expected.extend(bytes(start - len(expected)))
            expected[start:start + size] = data
            verify(fd, expected, name)
            passed.append(name)
        os.ftruncate(fd, PAGE + 17)
        del expected[PAGE + 17:]
        os.ftruncate(fd, 32 * PAGE)
        expected.extend(bytes(32 * PAGE - len(expected)))
        verify(fd, expected, 'truncate-regrow')
        passed.append('truncate-regrow')
        # Concurrent, disjoint 256-byte writes within the same page. Data
        # differs by writer and pass; construct the reference independently.
        workers = 4
        gate = threading.Barrier(workers, timeout=10)

        def overwrite(worker):
            gate.wait()
            for cycle in range(8):
                buf = bytes([1 + worker + cycle * workers]) * 256
                for page in range(32):
                    write(fd, page * PAGE + 256 * worker, buf)

        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            list(pool.map(overwrite, range(workers)))
        for page in range(32):
            for worker in range(workers):
                offset = page * PAGE + 256 * worker
                expected[offset:offset + 256] = bytes([29 + worker]) * 256
        verify(fd, expected, 'concurrent-disjoint')
        passed.append('concurrent-disjoint')
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('expected_commit')
    parser.add_argument('--measure', action='store_true', help='also repeat the buffered write test five times')
    args = parser.parse_args()
    kernel = os.uname().release
    try:
        check_kernel(args.expected_commit, kernel)
    except ValueError as exc:
        parser.error(str(exc))
    directory = Path(tempfile.gettempdir())
    fs = subprocess.check_output(['stat', '-f', '-c', '%T', directory], text=True).strip()
    if fs != 'f2fs' or os.sysconf('SC_PAGE_SIZE') != PAGE:
        parser.error('expected F2FS and 4 KiB pages')
    output = {'kernel': kernel, 'fs': fs, 'passed': cases(directory)}
    if args.measure:
        measure = runpy.run_path(str(HERE / 'perf7-overwrite.py'))['measure']
        runs = [measure(directory)['ns_per_pwrite'] for _ in range(5)]
        output['ns_per_pwrite'] = {}
        for size in (64, 256):
            values = [run[size]['median'] for run in runs]
            output['ns_per_pwrite'][size] = {'medians': values, 'median': statistics.median(values)}
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
