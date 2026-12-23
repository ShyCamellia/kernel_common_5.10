#!/usr/bin/env python3
"""Resolve opted-in features and enforce requested Kconfig values after olddefconfig."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def resolve(features, selected):
    values, ordered = {}, []

    def add(name, path):
        if name in path:
            raise ValueError(f'feature cycle: {path} -> {name}')
        if name in ordered:
            return
        spec = features[name]
        for dep in spec.get('requires', []):
            add(dep, path + [name])
        for key, value in spec['config'].items():
            if not re.fullmatch(r'CONFIG_[A-Za-z0-9_]+', key) or not re.fullmatch(r'y|m|n|[0-9]+', value):
                raise ValueError(f'invalid option: {key}={value}')
            if values.setdefault(key, value) != value:
                raise ValueError(f'conflicting values: {key}')
        ordered.append(name)

    for feature in selected:
        add(feature, [])
    return ordered, values


def patch_external(patches, platform):
    roots = {'modules': platform, 'msm': platform / 'kernel_platform/msm-kernel'}
    for patch in patches:
        directory = roots[patch['target']]
        file = (HERE / patch['file']).resolve(strict=True)
        if not file.is_relative_to(HERE / 'patches'):
            raise ValueError('patch must live under profiles/patches')
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != patch['sha256']:
            raise ValueError(f'patch digest mismatch: {file.name}')
        # --numstat can omit the source of a rename/copy. Require ordinary
        # file changes, expressed as separate deletions and additions instead.
        if re.search(rb'^(?:rename |copy |(?:new file |new |old |deleted file )mode (?:120000|160000))', raw, re.M):
            raise ValueError('unsupported rename, copy, link or submodule patch')
        git = ['git', '-C', str(directory)]
        if subprocess.check_output(git + ['rev-parse', 'HEAD'], text=True).strip() != patch['base']:
            raise ValueError(f'patch base mismatch: {file.name}')
        # The modules project is the platform root. --index alone would allow
        # adding a new file inside a nested Common or tools checkout.
        stats = subprocess.check_output(git + ['apply', '--numstat', '-z', str(file)])
        for record in stats.rstrip(b'\0').split(b'\0'):
            name = record.split(b'\t', 2)[-1].decode()
            relative = Path(name)
            if not name or relative.is_absolute() or '..' in relative.parts:
                raise ValueError(f'invalid patch path: {name!r}')
            if patch['target'] == 'modules' and not relative.is_relative_to('vendor/oplus'):
                raise ValueError(f'outside vendor/oplus: {name}')
            if (directory / relative).resolve() != directory / relative:
                raise ValueError(f'patch follows a symlink: {name}')
        subprocess.run(git + ['apply', '--check', '--index', str(file)], check=True)
        subprocess.run(git + ['apply', '--index', str(file)], check=True)


def main(mode):
    profile = os.environ.get('PROFILE', 'standard')
    report = Path(os.environ['REPORT'])
    spec = json.loads((HERE / 'profiles.json').read_text())[profile]
    if profile == 'standard' and (spec['features'] or spec['patches']):
        raise ValueError('standard must retain the unmodified upstream configuration')
    features, values = resolve(json.loads((HERE / 'features.json').read_text()), spec['features'])
    lines = [f'# {k} is not set' if v == 'n' else f'{k}={v}' for k, v in values.items()]
    if mode == 'prepare':
        report.mkdir(exist_ok=True, parents=True)
        info = dict(name=profile, features=features, config=values, patches=spec['patches'])
        (report / 'profile.json').write_text(json.dumps(info, indent=2) + '\n')
        (report / 'fragment.config').write_text(''.join(line + '\n' for line in lines))
        if spec['patches']:
            patch_external(spec['patches'], Path(os.environ['PLATFORM']))
    elif mode == 'verify':
        config = (Path(os.environ['COMMON']) / '.config').read_text().splitlines()
        missing = sorted(set(lines) - set(config))
        if missing:
            raise SystemExit(f'Kconfig did not retain: {missing}')
        (report / 'profile.verify').write_text(f'{profile}: verified {len(lines)} explicit overrides\n')
    else:
        raise SystemExit('expected prepare or verify')


if __name__ == '__main__':
    main(sys.argv[1])
