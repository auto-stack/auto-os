#!/usr/bin/env python3
"""Ensure a legacy or mixed-boot capture cannot stand in for a distro boot."""
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest

import verify_restart


class Candidate(unittest.TestCase):
    def run(self, result=None):
        start = time.monotonic()
        try:
            return super().run(result)
        finally:
            print(self.id(), f'{time.monotonic()-start:.6f}s')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        overlay = b'fixture'
        entries = [
            {'path': 'boot/' + key, 'sha256': str(i) * 64}
            for i, key in enumerate(['kernel.efi', 'firmware/x64/code.fd', 'firmware/x64/vars.fd'])
        ]
        boot = ''.join(e['sha256'] + '  ' + e['path'] + '\n' for e in entries)
        entries.extend([
            {'path': 'rootfs/opt/k03b/k03b-desktop', 'sha256': 'a' * 64},
            {'path': 'rootfs/opt/k03b/overlay.sha256', 'sha256': hashlib.sha256(overlay).hexdigest()},
        ])
        manifest = json.dumps({'entries': entries}).encode()
        self.pin = {'files': len(entries), 'desktop_sha256': 'a' * 64,
                    'manifest_sha256': hashlib.sha256(manifest).hexdigest()}
        (self.root / 'candidate.json').write_text(json.dumps(self.pin))
        (self.root / 'manifest.json').write_bytes(manifest)
        (self.root / 'overlay.sha256').write_bytes(overlay)
        (self.root / 'boot.sha256').write_text(boot)
        (self.root / 'serial.log').write_text('K03B_INSTALLED source=bundle\nK03B_DESKTOP_MODE=installed\n')

    def test_capture(self):
        verify_restart.candidate(self.root, self.pin)

    def reject(self, name, why):
        (self.root / name).write_text('{}')
        with self.assertRaisesRegex(ValueError, why):
            verify_restart.candidate(self.root, self.pin)

    def test_self_report(self):
        self.reject('candidate.json', 'candidate lock')

    def test_manifest(self):
        self.reject('manifest.json', 'manifest')

    def test_overlay(self):
        self.reject('overlay.sha256', 'overlay')

    def test_firmware(self):
        self.reject('boot.sha256', 'kernel.efi')

    def test_control(self):
        self.reject('serial.log', 'source=bundle')


if __name__ == '__main__':
    unittest.main()
