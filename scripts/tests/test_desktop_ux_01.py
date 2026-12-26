"""PLAN-117. Exercise the actual assembly gate and replay desktop records."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class Assembly(unittest.TestCase):
    def test_nested_and_external_entries_cannot_be_masked_by_extra_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'os'
            root.mkdir()
            # A genuine, local submodule without an external fetch.
            def git(*args):
                subprocess.run(['git', '-C', root, *args], check=True, capture_output=True)

            git('init', '-q')
            nested = root / 'apps/term/app'
            nested.mkdir(parents=True)
            (nested / 'pac.at').touch()
            git('-C', 'apps/term', 'init', '-q')
            git('-C', 'apps/term', 'add', 'app/pac.at')
            git('-C', 'apps/term', '-c', 'user.email=test@example.org',
                '-c', 'user.name=Fixture', 'commit', '-qm', 'nested')
            git('config', '-f', '.gitmodules', 'submodule.term.path', 'apps/term')
            git('config', '-f', '.gitmodules', 'submodule.term.url', '../term')
            git('config', 'submodule.term.url', '../term')
            git('add', '.gitmodules', 'apps/term')
            for name in ('other', 'syslog'):
                path = root / 'apps' / name
                path.mkdir()
                (path / 'pac.at').touch()
            manifest = root / 'apps.manifest'
            manifest.write_text(json.dumps({'apps': [
                dict(id='term', repo='apps/term/app', status='active', kind='repo'),
                dict(id='ext', repo='../external', status='active', kind='repo'),
                dict(id='skip', repo='apps/missing', status='retired', kind='repo'),
            ]}))

            def scan():
                return subprocess.run(['bash', ROOT / 'scripts/check-app-submodules.sh'],
                                      env=dict(os.environ, APP_OS_ROOT=str(root)),
                                      capture_output=True, text=True, timeout=2)

            missing = scan()
            self.assertEqual(missing.returncode, 1, missing)
            self.assertIn('missing pac.at for [ext]', missing.stdout)
            external = root.parent / 'external'
            external.mkdir()
            (external / 'pac.at').touch()
            healthy = scan()
            self.assertEqual(healthy.returncode, 0, healthy)
            self.assertIn('manifest_repo_entries=2 missing_pac_at=0', healthy.stdout)
            manifest.write_text('{')
            invalid = scan()
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn('invalid apps.manifest', invalid.stderr)


if __name__ == '__main__':
    unittest.main()
