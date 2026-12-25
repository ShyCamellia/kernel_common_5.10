#!/usr/bin/env python3
"""Offline fixtures. No kernel checkout, device, network or privileges needed."""
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

CI = Path(__file__).resolve().parent


class Contracts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.platform = self.root / 'platform'
        self.common = self.platform / 'kernel_platform/common'
        self.report = self.root / 'report'
        self.report.mkdir()
        self.common.mkdir(parents=True)
        self.env = dict(os.environ, REPORT=str(self.report), COMMON=str(self.common),
                        PLATFORM=str(self.platform), BASELINE='', PROFILE='standard')

    def test_manifest(self):
        tree = runpy.run_path(str(CI / 'platform/manifest.py'))['locked']()
        original = ET.parse(CI / 'platform/upstream.xml')
        self.assertEqual(len(tree.findall('project')), 10)
        for p, old in zip(tree.findall('project'), original.findall('project'), strict=True):
            self.assertRegex(p.get('revision'), r'^[a-f0-9]{40}$')
            self.assertEqual(p.get('path'), old.get('path'))
            self.assertEqual([a.attrib for a in p], [a.attrib for a in old])

    def test_image_manifest(self):
        manifest = runpy.run_path(str(CI / 'platform/manifest.py'))
        locked, select, path = (manifest[k] for k in ('locked', 'for_sync', 'path'))
        full = {path(p): p.attrib for p in locked().findall('project')}
        image = select(locked(), 'image')
        self.assertEqual({path(p): p.attrib for p in image.findall('project')},
                         {k: full[k] for k in ('./', 'kernel_platform/msm-kernel')})
        self.assertFalse(image.findall('project/linkfile'))
        with self.assertRaisesRegex(ValueError, 'unknown sync mode'):
            select(locked(), 'unknown')
        missing = locked()
        missing.remove(missing.find("project[@path='./']"))
        with self.assertRaisesRegex(ValueError, 'missing image dependency'):
            select(missing, 'image')

    def test_dependencies(self):
        resolve = runpy.run_path(str(CI / 'profiles/apply.py'))['resolve']
        features = json.loads((CI / 'profiles/features.json').read_text())
        self.assertEqual(resolve(features, ['bbr'])[0], ['congestion-control', 'bbr'])
        features['congestion-control']['requires'] = ['bbr']
        with self.assertRaises(ValueError):
            resolve(features, ['bbr'])
        with self.assertRaises(ValueError):
            resolve({'on': {'config': {'CONFIG_A': 'y'}}, 'off': {'config': {'CONFIG_A': 'n'}}}, ['on', 'off'])

    def test_external_patch_boundary(self):
        app = self.root / 'profiles'
        shutil.copytree(CI / 'profiles', app)
        patches = app / 'patches'
        patches.mkdir(exist_ok=True)
        apply = runpy.run_path(str(app / 'apply.py'))['patch_external']
        git = ['git', '-C', self.platform]
        subprocess.run(git + ['init', '-q'], check=True)
        subprocess.run(git + ['-c', 'user.name=fixture', '-c', 'user.email=test@example.org',
                              'commit', '-qm', 'fixture', '--allow-empty'], check=True)
        base = subprocess.check_output(git + ['rev-parse', 'HEAD'], text=True).strip()

        def patch(path):
            file = patches / 'fixture.patch'
            file.write_text(f'diff --git a/{path} b/{path}\nnew file mode 100644\n'
                            f'--- /dev/null\n+++ b/{path}\n@@ -0,0 +1 @@\n+example\n')
            return dict(target='modules', base=base, file='patches/fixture.patch',
                        sha256=hashlib.sha256(file.read_bytes()).hexdigest())

        with self.assertRaisesRegex(ValueError, 'outside vendor'):
            apply([patch('kernel_platform/common/unwanted')], self.platform)
        self.assertFalse((self.common / 'unwanted').exists())
        change = patch('vendor/oplus/kernel/test.c')
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            apply([dict(change, sha256='0' * 64)], self.platform)
        with self.assertRaisesRegex(ValueError, 'base mismatch'):
            apply([dict(change, base='0' * 40)], self.platform)
        apply([change], self.platform)
        self.assertEqual((self.platform / 'vendor/oplus/kernel/test.c').read_text(), 'example\n')

    def test_relocated_build(self):
        source = self.root / 'kernel_src'
        shutil.copytree(CI, source / 'ci')
        source.rename(self.common / 'checkout')
        ci = self.common / 'checkout/ci'
        profile = ['python3', '-B', str(ci / 'profiles/apply.py')]
        subprocess.run(profile + ['prepare'], env=self.env, check=True)
        self.assertEqual((self.report / 'fragment.config').read_bytes(), b'')
        config = 'CONFIG_ZRAM=m\n# CONFIG_ZSMALLOC is not set\n'
        (self.common / '.config').write_text(config)
        subprocess.run(profile + ['verify'], env=self.env, check=True)
        mismatch = subprocess.run(profile + ['verify'], env=dict(self.env, PROFILE='debug'), capture_output=True)
        self.assertIn(b'CONFIG_DEBUG_INFO', mismatch.stderr)
        (self.report / 'kernel.config').write_text(config)
        (self.common / 'System.map').write_text('ffffff T __ksymtab_example\n')
        old = self.root / 'old'
        old.mkdir()
        (old / 'kernel.config').write_text('CONFIG_ZRAM=y\n')
        (old / 'exports.txt').write_text('old\n')
        subprocess.run(['python3', '-B', ci / 'inspector/inspect.py'],
                       env=dict(self.env, BASELINE=str(old)), check=True)
        rows = json.loads((self.report / 'inspector.json').read_text())['features']
        self.assertEqual(rows['ZRAM']['config'], 'm')
        self.assertEqual(rows['ZRAM']['runtime'], 'unknown')
        self.assertEqual(rows['ZSMALLOC']['config'], 'n')
        self.assertEqual((self.report / 'exports-added.txt').read_text(), 'example\n')
        self.assertIn('+CONFIG_ZRAM=m', (self.report / 'config.diff').read_text())

    def test_link(self):
        git = ['git', '-C', self.common]
        subprocess.run(git + ['init', '-q'], check=True)
        cpu = self.platform / 'vendor/oplus/kernel/cpu'
        link = self.common / 'kernel/oplus_cpu'
        link.parent.mkdir()
        link.symlink_to('../../../vendor/oplus/kernel/cpu')
        subprocess.run(git + ['add', 'kernel/oplus_cpu'], check=True)
        verify = runpy.run_path(str(CI / 'platform/manifest.py'))['verify_links']
        with self.assertRaises(FileNotFoundError):
            verify(self.common, self.platform)
        tune = cpu / 'sched/sched_tune'
        tune.mkdir(parents=True)
        for name in ('Makefile', 'tune.c'):
            (tune / name).touch()
        verify(self.common, self.platform)

    def test_probe(self):
        dev = self.root / 'sys/block/zram0'
        dev.mkdir(parents=True)
        (dev / 'comp_algorithm').write_text('lz4 [lz4k] private_test\n')
        (dev / 'mm_stat').write_text('4096 2048 3072 0\n')
        result = subprocess.check_output(['sh', CI / 'device/probe.sh', '--fixture', self.root], text=True)
        self.assertIn('zram0.algorithm.active=lz4k', result)
        self.assertIn('zram0.mm.allocated_bytes=3072', result)
        self.assertNotIn('private_test', result)

    def test_pipeline(self):
        self.run_pipeline('full')

    def test_image_pipeline(self):
        self.run_pipeline('image')

    def run_pipeline(self, mode):
        work = self.root / 'runner'
        src = work / 'kernel_src'
        shutil.copytree(CI, src / 'ci')
        platform = work / 'platform'
        common = platform / 'kernel_platform/common'
        tools = work / 'bin'
        tools.mkdir()
        env = dict(self.env, SYNC_MODE=mode, GITHUB_WORKSPACE=str(work), RUNNER_TEMP=str(tools),
                   PLATFORM=str(platform), COMMON=str(common), GITHUB_SHA='test-sha',
                   PATH=str(tools) + ':' + os.environ['PATH'], CLANG_RUNTIME_LIB='',
                   GITHUB_ENV=str(work / 'env'), GITHUB_STEP_SUMMARY=str(work / 'summary'))
        commands = {
            'repo': '''if [ "$1" = sync ]; then
                mkdir -p "$PLATFORM/kernel_platform/msm-kernel"
                if [ "$SYNC_MODE" = full ]; then mkdir "$COMMON"; fi
                mkdir -p "$PLATFORM/vendor/oplus/kernel/cpu/sched/sched_tune"
                touch "$PLATFORM/vendor/oplus/kernel/cpu/sched/sched_tune/tune.c"
                touch "$PLATFORM/vendor/oplus/kernel/cpu/sched/sched_tune/Makefile"
                fi''',
            'git': '''case "$*" in
                *--show-toplevel*) python3 - "$2" <<'PY'
import os, sys, xml.etree.ElementTree as ET
from pathlib import Path
for p in ET.parse(Path(os.environ['REPORT'])/'platform.xml').findall('project'):
    path = Path(os.environ['PLATFORM']) / p.get('path', p.get('name'))
    if path == Path(sys.argv[1]):
        print(path, p.get('revision'), sep='\\n')
PY
                ;;
                *rev-parse*) echo test-sha ;;
                *ls-files*) printf '120000 fixture\\tkernel/oplus_cpu\\000' ;;
                *) exit 2 ;;
                esac''',
            'make': '''case "$*" in
                *gki_defconfig) echo CONFIG_DEBUG_INFO=y > .config ;;
                *Image) mkdir -p arch/arm64/boot; echo test > arch/arm64/boot/Image
                   echo test > vmlinux; echo '0 T __ksymtab_example' > System.map ;;
                *kernelversion) echo 5.10.0 ;;
                *) exit 2 ;;
                esac''',
            'ccache': 'echo fixture',
        }
        for name, body in commands.items():
            script = tools / name
            script.write_text('#!/bin/sh\nset -eu\n' + body + '\n')
            script.chmod(0o755)
        (src / 'kernel').mkdir()
        (src / 'kernel/oplus_cpu').symlink_to('../../../vendor/oplus/kernel/cpu')
        for directory, stage in [(src, 'sync'), (common, 'build')]:
            scripts = directory / 'ci/scripts'
            subprocess.run(['bash', scripts / 'stage.sh', stage, 'bash', scripts / (stage + '.sh')],
                           cwd=work, env=env, check=True, stdout=subprocess.DEVNULL)
        self.assertTrue((self.report / 'kernel.sha256').is_file())
        self.assertEqual((self.report / 'sync-mode.txt').read_text().strip(), mode)
        self.assertEqual((tools / 'upstream-common').exists(), mode == 'full')
        projects = ET.parse(self.report / 'platform.xml').findall('project')
        self.assertEqual(len(projects), 2 if mode == 'image' else 10)
        self.assertEqual(len((self.report / 'stages.tsv').read_text().splitlines()), 2)


if __name__ == '__main__':
    unittest.main()
