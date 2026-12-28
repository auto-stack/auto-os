#!/usr/bin/env python3
"""StarryOS disk preflight. No image creation, QEMU, or guest build."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import starryos_disk as disk


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.name = 'opt/k03b/k03b-desktop'
        self.src = self.root / self.name
        self.src.parent.mkdir(parents=True)
        self.src.write_bytes(b'fixture')
        self.entry = dict(path=self.name, mode='0555', size=7, sha256=disk.sha(self.src))

    def test_source_pins(self):
        for digest in (disk.BASE, disk.QEMU_IMG):
            with self.assertRaisesRegex(ValueError, 'changed input'):
                disk.verify(self.src, digest)

    def test_existing_disk_untouched(self):
        with self.assertRaisesRegex(ValueError, 'existing output'):
            disk.assemble(self.root, [], self.src, self.root, self.root)
        self.assertEqual(self.src.read_bytes(), b'fixture')

    def test_duplicates_and_conflicts(self):
        for name in (self.name, self.name + '/file', 'opt/k03b'):
            with self.assertRaisesRegex(ValueError, 'conflicting target'):
                disk.commands(self.root, [self.entry, dict(self.entry, path=name)])

    def test_invalid_target(self):
        for name in ('/outside', '../other', 'opt//other', 'opt/k03/bin/k03-shell',
                     'opt/k03/session.sh', 'other\nquit', 'other file'):
            with self.assertRaisesRegex(ValueError, 'invalid guest path|plain absolute'):
                disk.commands(self.root, [dict(self.entry, path=name)])
        with self.assertRaisesRegex(ValueError, 'invalid guest mode'):
            disk.commands(self.root, [dict(self.entry, mode='0555\nquit')])

    def test_linked_input(self):
        with self.assertRaisesRegex(ValueError, 'plain absolute'):
            disk.regular(Path('/proc/self/status'))

    def test_readback_checks_mode_length_and_bytes(self):
        (self.root / '0').write_bytes(self.src.read_bytes())
        stat = 'Inode: 42   Type: regular    Mode:  0555   Flags: 0x80000\n'
        with patch.object(disk, 'debugfs', return_value=stat):
            disk.check_disk(self.src, [self.entry], self.root)
            for changed in (dict(mode='0444'), dict(size=6), dict(sha256='0' * 64)):
                with self.assertRaisesRegex(ValueError, 'readback mismatch'):
                    disk.check_disk(self.src, [dict(self.entry, **changed)], self.root)


class Timed(unittest.TextTestResult):
    def startTest(self, test):
        self.started = time.monotonic()
        super().startTest(test)

    def stopTest(self, test):
        self.stream.writeln(f'{test.id()} {time.monotonic() - self.started:.6f}s')
        super().stopTest(test)


if __name__ == '__main__':
    unittest.main(testRunner=unittest.TextTestRunner(resultclass=Timed))
