#!/usr/bin/env python3
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from verify_release import verify


class ReleaseCheck(unittest.TestCase):
    def test_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp)
            archive = report / 'artifact.zip'
            with zipfile.ZipFile(archive, 'w') as package:
                for entry in ('Image', 'anykernel.sh', 'META-INF/com/google/android/update-binary'):
                    package.writestr(entry, b'test')
            sha = hashlib.sha256(archive.read_bytes()).hexdigest()
            content = hashlib.sha256(b'test').hexdigest()
            commit = 'a' * 40
            (report / 'common.sha').write_text(commit)
            (report / 'profile.json').write_text(json.dumps(dict(name='standard', features=[], patches=[])))
            (report / 'stages.tsv').write_text(''.join(f'{s}\t2\t0\n' for s in ('sync','toolchain','build','package')))
            (report / 'ak3-artifact.sha256').write_text('sha256:' + sha)
            (report / 'kernel.config').write_bytes(b'test')
            (report / 'kernel.sha256').write_text(f'{content}  arch/arm64/boot/Image\n{content}  .config\n')
            self.assertEqual(verify(report, archive, commit), sha)
            with self.assertRaisesRegex(ValueError, 'commit'):
                verify(report, archive, 'b' * 40)
            (report / 'kernel.sha256').write_text(f'{"0" * 64}  arch/arm64/boot/Image\n{content}  .config\n')
            with self.assertRaisesRegex(ValueError, 'Image mismatch'):
                verify(report, archive, commit)
            with self.assertRaisesRegex(ValueError, 'archive mismatch'):
                verify(report, report / 'kernel.config', commit)

            spec = json.loads((Path(__file__).parent / 'profiles/profiles.json').read_text())
            profile = dict(name='experimental', config={}, **spec['experimental'])
            (report / 'profile.json').write_text(json.dumps(profile))
            with self.assertRaisesRegex(ValueError, 'not a standard'):
                verify(report, archive, commit)
            config = b'CONFIG_SMP=y\nCONFIG_CPU_FREQ=y\nCONFIG_OPLUS_SCHED_TUNE=y\n'
            (report / 'kernel.config').write_bytes(config)
            with self.assertRaisesRegex(ValueError, 'SCHED_DEBUG'):
                verify(report, archive, commit, build6=True)
            config += b'CONFIG_SCHED_DEBUG=y\n'
            (report / 'kernel.config').write_bytes(config)
            (report / 'kernel.sha256').write_text(
                f'{content}  arch/arm64/boot/Image\n{hashlib.sha256(config).hexdigest()}  .config\n')
            self.assertEqual(verify(report, archive, commit, build6=True), sha)
            profile['patches'].reverse()
            (report / 'profile.json').write_text(json.dumps(profile))
            with self.assertRaisesRegex(ValueError, 'profile mismatch'):
                verify(report, archive, commit, build6=True)


if __name__ == '__main__':
    unittest.main()
