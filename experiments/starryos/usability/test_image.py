#!/usr/bin/env python3
"""Small preflight failures. No image preparation, compilation, or QEMU."""
from pathlib import Path
import tempfile
import time
import unittest
import image
import registry


class Preflight(unittest.TestCase):
    def test_wrong_source(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'session.img'
            p.write_bytes(b'different')
            with self.assertRaisesRegex(ValueError, 'changed input'):
                image.verify(p, image.BASE)

    def test_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'keep').write_bytes(b'original')
            with self.assertRaisesRegex(ValueError, 'existing output'):
                image.build(p, p, p, p)
            with self.assertRaisesRegex(ValueError, 'existing output'):
                registry.export(p, p)
            self.assertEqual((p / 'keep').read_bytes(), b'original')

    def test_outside(self):
        with self.assertRaisesRegex(ValueError, 'plain absolute'):
            image.plain(Path('/tmp/private/../foreign'))
        with self.assertRaisesRegex(ValueError, 'plain absolute'):
            image.plain(Path('/tmp/image\nnew command'))
        with self.assertRaisesRegex(ValueError, 'plain absolute'):
            image.plain(Path('relative'))

    def test_changed_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'SHA256SUMS').write_text('0' * 64 + '  ../../other\n')
            with self.assertRaisesRegex(ValueError, 'changed input'):
                image.files_for(p, None, None)


class Timed(unittest.TextTestResult):
    def startTest(self, test):
        self.started = time.monotonic()
        super().startTest(test)

    def stopTest(self, test):
        elapsed = time.monotonic() - self.started
        self.stream.writeln(f'{test.id()} {elapsed:.6f}s')
        super().stopTest(test)


if __name__ == '__main__':
    unittest.main(testRunner=unittest.TextTestRunner(resultclass=Timed))
