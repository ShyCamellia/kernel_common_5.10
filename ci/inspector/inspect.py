#!/usr/bin/env python3
"""Report build evidence, not assumptions about the modules loaded on a phone."""
import difflib
import json
import os
import re
from pathlib import Path

FEATURES = {
    'ZRAM': ('drivers/block/zram/zram_drv.c', r'zram_'),
    'ZSMALLOC': ('mm/zsmalloc.c', r'zs_(malloc|free|create_pool)'),
    'CRYPTO_LZ4': ('crypto/lz4.c', r'lz4_(compress_crypto|decompress_crypto|mod_init)'),
    'LZ4K': ('lib/lz4k/lz4k.c', r'(?i).*lz4k'),
    'CRYPTO_LZ4K': ('crypto/lz4k.c', r'(?i).*lz4k'),
    'OPLUS_SCHED_TUNE': ('kernel/oplus_cpu/sched/sched_tune/tune.c', r'.*schedtune'),
    'TCP_CONG_BBR': ('net/ipv4/tcp_bbr.c', r'bbr_'),
}


def compare(report, baseline):
    old = (baseline / 'kernel.config').read_text().splitlines(True)
    new = (report / 'kernel.config').read_text().splitlines(True)
    delta = difflib.unified_diff(old, new, 'baseline', 'current')
    (report / 'config.diff').write_text(''.join(delta))
    before = set((baseline / 'exports.txt').read_text().splitlines())
    after = set((report / 'exports.txt').read_text().splitlines())
    if not before or not after:
        return 'unknown: export list unavailable'
    for key, values in [('removed', before - after), ('added', after - before)]:
        (report / f'exports-{key}.txt').write_text(''.join(s + '\n' for s in sorted(values)))
    return f'{len(before - after)} removed, {len(after - before)} added'


def main():
    common, report = Path(os.environ['COMMON']), Path(os.environ['REPORT'])
    platform = Path(os.environ['PLATFORM'])
    config = {}
    for line in (report / 'kernel.config').read_text().splitlines():
        if line.startswith('CONFIG_'):
            key, value = line[7:].split('=', 1)
            config[key] = value
        elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
            config[line.split()[1][7:]] = 'n'
    symbols = {line.split()[2] for line in (common / 'System.map').read_text().splitlines()
               if len(line.split()) >= 3}
    exports = sorted(s[10:] for s in symbols if s.startswith('__ksymtab_'))
    (report / 'exports.txt').write_text(''.join(s + '\n' for s in exports))
    md = ['### Build evidence', '', '|Option|Config|Object command|Symbol hint|',
          '|---|---|---|---|']
    rows = {}
    for key, (src, pattern) in FEATURES.items():
        source = common / src
        command = source.with_name('.' + source.stem + '.o.cmd')
        matches = sorted(filter(re.compile(pattern).match, symbols))[:5]
        row = dict(config=config.get(key, 'unknown'), runtime='unknown',
                   source=str(source.resolve().relative_to(platform)) if source.is_file() else None,
                   command=command.is_file(), symbols=matches)
        rows[key] = row
        md.append(f"|{key}|{row['config']}|{row['command']}|{bool(matches)}|")
    baseline = os.environ.get('BASELINE')
    diff = compare(report, Path(baseline)) if baseline else 'no baseline selected'
    (report / 'inspector.json').write_text(json.dumps(dict(features=rows, exports=len(exports),
                                                          comparison=diff), indent=2) + '\n')
    md += ['', 'Export names: ' + diff + '. Not a full ABI check.',
           'Image only: m does not prove a .ko was built or loaded. Runtime: unknown.']
    (report / 'inspector.md').write_text('\n'.join(md) + '\n')


if __name__ == '__main__':
    main()
