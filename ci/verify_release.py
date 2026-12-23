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


def verify(report, archive, commit):
    require(re.fullmatch('[a-f0-9]{40}', commit), 'expected full Git SHA')
    require((report / 'common.sha').read_text().strip() == commit, 'wrong kernel commit')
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
    parser.add_argument('archive', type=Path)
    parser.add_argument('commit')
    args = parser.parse_args()
    try:
        sha = verify(args.report, args.archive, args.commit)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(f'{sha}  {args.archive.name}')
    print('Artifact checks only. Verify ABI, device compatibility and boot separately.')
