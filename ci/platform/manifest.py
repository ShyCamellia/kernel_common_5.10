#!/usr/bin/env python3
"""Compile a locked manifest without changing the upstream checkout topology."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent


def locked():
    lock = json.loads((HERE / 'sources.json').read_text())
    raw = (HERE / 'upstream.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest() != lock['sha256']:
        raise ValueError('review upstream.xml and update sources.json')
    tree = ET.fromstring(raw)
    tools = json.loads((HERE / 'tools.json').read_text())
    groups = {'origin': lock['projects'].copy(), 'clo': tools}
    default_remote = tree.find('default').get('remote')
    for p in tree.findall('project'):
        sha = groups[p.get('remote', default_remote)].pop(p.get('name'))
        if not re.fullmatch('[0-9a-f]{40}', sha):
            raise ValueError('not a full SHA: ' + sha)
        if p.get('remote', default_remote) == 'origin':
            p.set('upstream', 'refs/heads/' + p.get('revision'))
        p.set('revision', sha)
    if any(groups.values()):
        raise ValueError('unused lock entries')
    return tree


def path(project):
    return project.get('path', project.get('name'))


def for_sync(tree, mode):
    if mode == 'full':
        return tree
    if mode != 'image':
        raise ValueError('unknown sync mode: ' + mode)
    # The selected Common checkout already tracks the three msm links.
    required = {'./', 'kernel_platform/msm-kernel'}
    for project in tree.findall('project'):
        if path(project) not in required:
            tree.remove(project)
            continue
        for link in project.findall('linkfile'):
            if not link.get('dest', '').startswith('kernel_platform/common/'):
                raise ValueError('unexpected external link destination')
            project.remove(link)
    if {path(p) for p in tree.findall('project')} != required:
        raise ValueError('missing image dependency')
    return tree


def audit(tree):
    # Read-only: report updates on the same branches, never rewrite the locks.
    urls = {r.get('name'): r.get('fetch') for r in tree.findall('remote')}
    targets = [('https://github.com/Numbersf/kernel_manifest', 'refs/heads/oneplus/sm8475',
                json.loads((HERE / 'sources.json').read_text())['manifest'])]
    targets += [(urls[p.get('remote', tree.find('default').get('remote'))] + '/' + p.get('name'), p.get('upstream'),
                 p.get('revision')) for p in tree.findall('project')]
    for url, ref, old in targets:
        try:
            tip = subprocess.check_output(['git', 'ls-remote', '--exit-code', url, ref],
                                          timeout=25, text=True).split()[0]
        except (subprocess.SubprocessError, IndexError):
            tip = 'unknown'
        print(url, ref, old, tip, 'same' if old == tip else 'review', flush=True)


def verify_links(common, platform):
    names = subprocess.check_output(['git', '-C', common, 'ls-files', '-s', '-z'])
    for row in names.split(b'\0'):
        if not row.startswith(b'120000 '):
            continue
        name = row.split(b'\t', 1)[1].decode()
        link = common / name
        target = link.resolve()
        if not link.is_symlink() or not target.is_relative_to(platform):
            raise ValueError('unexpected link: ' + name)
        if not target.is_relative_to(common):
            print(name, '->', target.relative_to(platform))
            if not target.exists():
                raise FileNotFoundError(target)
    for name in ('Makefile', 'tune.c'):
        (common / 'kernel/oplus_cpu/sched/sched_tune' / name).resolve(strict=True)


if __name__ == '__main__':
    tree = locked()
    mode = sys.argv[1]
    if mode in ('generate', 'verify'):
        tree = for_sync(tree, sys.argv[3] if len(sys.argv) > 3 else 'full')
    if mode == 'generate':
        ET.ElementTree(tree).write(sys.argv[2], encoding='utf-8', xml_declaration=True)
    elif mode == 'audit':
        audit(tree)
    elif mode == 'verify':
        for p in tree.findall('project'):
            root = (Path(sys.argv[2]) / path(p)).resolve()
            top, sha = subprocess.check_output(['git', '-C', root, 'rev-parse',
                                                '--show-toplevel', 'HEAD'], text=True).splitlines()
            if Path(top) != root or sha != p.get('revision'):
                raise ValueError(f'wrong checkout {root}: {sha}')
            print(path(p), sha)
    elif mode == 'links':
        verify_links(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    else:
        raise SystemExit('generate XML | audit | verify PLATFORM | links COMMON PLATFORM')
