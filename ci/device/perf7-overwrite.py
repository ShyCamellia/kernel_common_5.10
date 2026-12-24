#!/usr/bin/env python3
"""Small buffered overwrite baseline; operates only on its own temporary file."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

SIZE = 1 << 20
OPS = 2048
ROUNDS = 9


def measure(directory):
    fs = subprocess.check_output(['stat', '-f', '-c', '%T', directory], text=True).strip()
    if fs != 'f2fs':
        raise SystemExit('Use an F2FS temporary directory, not a shared storage mount')
    if os.sysconf('SC_PAGE_SIZE') != 4096:
        raise SystemExit('This comparison requires 4 KiB pages')
    result = {'kernel': os.uname().release, 'fs': fs, 'ops_per_round': OPS,
              'rounds': ROUNDS, 'ns_per_pwrite': {}}
    with tempfile.TemporaryFile(dir=directory) as file:
        fd = file.fileno()
        shadow = bytearray(os.urandom(SIZE))
        if os.pwrite(fd, shadow, 0) != SIZE:
            raise IOError('short initial write')
        os.fsync(fd)
        offsets = [(i * 7919 % (SIZE // 256)) * 256 for i in range(OPS)]
        for size in (64, 256):
            samples = []
            for iteration in range(ROUNDS + 1):
                block = bytes([size // 64 + iteration]) * size
                start = time.perf_counter_ns()
                for offset in offsets:
                    if os.pwrite(fd, block, offset) != size:
                        raise IOError('short overwrite')
                end = time.perf_counter_ns()
                if iteration:
                    samples.append(round((end - start) / OPS))
                for offset in offsets:
                    shadow[offset:offset + size] = block
                os.fsync(fd)
                if os.pread(fd, SIZE, 0) != shadow:
                    raise IOError('read-back mismatch')
            result['ns_per_pwrite'][size] = {'median': statistics.median(samples), 'samples': samples}
    return result


if __name__ == '__main__':
    print(json.dumps(measure(Path(tempfile.gettempdir())), indent=2))
