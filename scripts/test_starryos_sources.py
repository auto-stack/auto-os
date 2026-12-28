"""K-03B source admission controls. Use a private TMPDIR, no pack or VM needed."""
from pathlib import Path
import tempfile
import time
import unittest

import starryos_sources as sources


class Sources(unittest.TestCase):
    def setUp(self):
        started = time.monotonic()
        self.addCleanup(self.check_elapsed, started)
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.file = self.root / 'sample'
        self.file.write_bytes(b'input')

    def check_elapsed(self, started):
        elapsed = time.monotonic() - started
        print(f'{self.id()} {elapsed:.6f}s')
        self.assertLessEqual(elapsed, 10)

    def test_changed_runtime_manifest(self):
        src = self.root / 'target/os125/a8.deps.sha256'
        src.parent.mkdir(parents=True)
        src.write_text('0' * 64 + '  usr/extra\n')
        with self.assertRaisesRegex(ValueError, 'changed input'):
            sources._runtime({}, self.root, self.root)

    def test_changed_file(self):
        original = sources.session.digest(self.file)
        self.file.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed input'):
            sources._add({}, 'usr/input', self.file, original)

    def test_duplicate_guest_path(self):
        files = {}
        sources._add(files, 'test_runner.sh', self.file)
        with self.assertRaisesRegex(ValueError, 'duplicate guest path'):
            sources._add(files, 'test_runner.sh', self.file)
        self.assertEqual(files, {'test_runner.sh': (self.file, '0555')})

    def test_traversal_and_aliases(self):
        for name in ('/usr/file', '../file', 'usr//file', 'usr/./file', 'usr/file\n'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'invalid guest path'):
                sources._add({}, name, self.file)

    def test_existing_linux_link(self):
        # Use an existing procfs link. No test creates filesystem links.
        with self.assertRaisesRegex(ValueError, 'plain absolute path'):
            sources._add({}, 'opt/k03b/k03b-desktop', Path('/proc/self/exe'))

    def test_extra_source(self):
        sources._check_tree(self.root, 1)
        (self.root / 'unlisted').touch()
        with self.assertRaisesRegex(ValueError, 'expected 1 files'):
            sources._check_tree(self.root, 1)

    def test_reused_work(self):
        work = self.root / 'work'
        work.mkdir()
        prior = work / 'overlay.sha256'
        prior.write_bytes(b'prior')
        inputs = self.root / 'inputs'
        inputs.mkdir()
        with self.assertRaisesRegex(ValueError, 'empty work'):
            sources.collect(inputs, inputs, inputs, inputs, self.file, work)
        self.assertEqual(prior.read_bytes(), b'prior')

    def test_installed_modes(self):
        files = {}
        for name, mode in (
            ('lib64/ld-linux-x86-64.so.2', '0555'),
            ('opt/autoos-tests/fc-match', '0555'),
            ('opt/autoos-tests/title-fonts.conf', '0444'),
            ('opt/k03/sw/bin/ui-desktop', '0555'),
            ('opt/k03/sw/share/autoos/packages/term/lib/libautoterm_core.so', '0555'),
            ('opt/k03b/user-session.sh', '0555'),
            ('opt/k03b/k03b-desktop', '0555'),
            ('opt/k03b/icons/dark/notes.png', '0444'),
        ):
            sources._add(files, name, self.file)
            self.assertEqual(files[name], (self.file, mode))


if __name__ == '__main__':
    unittest.main()
