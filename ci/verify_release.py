#!/usr/bin/env python3
"""Check an original AK3 artifact against a trusted, extracted Evidence report."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path


def digest(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(chunk)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_build6_config(report):
    # Use the expected profile in this trusted checkout, not a patch list
    # supplied by the archive or its accompanying report.
    directory = Path(__file__).resolve().parent / 'profiles'
    spec = json.loads((directory / 'profiles.json').read_text())['experimental']
    patches = spec['patches']
    require(not spec['features'] and [p['file'] for p in patches] == [
        'patches/oem1-stune-clock.patch', 'patches/ST02-fair-rt-v2.patch'],
        'unexpected Build6 patch selection')
    for patch in patches:
        with (directory / patch['file']).open('rb') as stream:
            require(digest(stream) == patch['sha256'], 'local patch digest mismatch')
    expected = dict(name='experimental', features=[], config={}, patches=patches)
    require(json.loads((report / 'profile.json').read_text()) == expected,
            'Build6 profile mismatch')
    config = set((report / 'kernel.config').read_text().splitlines())
    for key in ('SMP', 'SCHED_DEBUG', 'OPLUS_SCHED_TUNE', 'CPU_FREQ'):
        require(f'CONFIG_{key}=y' in config, f'Build6 missing CONFIG_{key}')


def verify(report, archive, commit, *, build6=False):
    require(re.fullmatch('[a-f0-9]{40}', commit), 'expected full Git SHA')
    require((report / 'common.sha').read_text().strip() == commit, 'wrong kernel commit')
    if build6:
        check_build6_config(report)
    else:
        profile = json.loads((report / 'profile.json').read_text())
        require(profile['name'] == 'standard' and not profile['features'] and not profile['patches'],
                'not a standard build')
    stages = [row.split('\t') for row in (report / 'stages.tsv').read_text().splitlines()]
    require([s[0] for s in stages] == ['sync', 'toolchain', 'build', 'package'] and
            all(len(s) == 3 and s[2] == '0' for s in stages), 'incomplete build stages')
    expected = (report / 'ak3-artifact.sha256').read_text().strip().removeprefix('sha256:')
    with archive.open('rb') as stream:
        require(digest(stream) == expected, 'AK3 archive mismatch')
    hashes = {}
    for row in (report / 'kernel.sha256').read_text().splitlines():
        sha, name = row.split()
        hashes[name] = sha
    with (report / 'kernel.config').open('rb') as stream:
        require(digest(stream) == hashes['.config'], 'kernel config mismatch')
    with zipfile.ZipFile(archive) as package:
        for name in ['Image', 'anykernel.sh', 'META-INF/com/google/android/update-binary']:
            require(package.namelist().count(name) == 1 and package.getinfo(name).file_size > 0,
                    f'missing, empty or duplicate: {name}')
        with package.open('Image') as stream:
            require(digest(stream) == hashes['arch/arm64/boot/Image'], 'Image mismatch')
    return expected


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('archive', type=Path, nargs='?')
    parser.add_argument('commit', nargs='?')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--build6', action='store_true', help='verify Build6 experimental AK3')
    mode.add_argument('--check-build6-config', action='store_true', help='CI pre-package check only')
    args = parser.parse_args()
    try:
        if args.check_build6_config:
            if args.archive or args.commit:
                parser.error('config-only mode expects just the report')
            check_build6_config(args.report)
            print('Build6 configuration only; no archive checked.')
            raise SystemExit(0)
        if not args.archive or not args.commit:
            parser.error('archive and commit are required')
        sha = verify(args.report, args.archive, args.commit, build6=args.build6)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(f'{sha}  {args.archive.name}')
    print('Artifact checks only. Verify ABI, device compatibility and boot separately.')
