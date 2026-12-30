"""PLAN-156: offline counterexamples. No guest launch or implicit build."""
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ARM = Path(__file__).resolve().parents[1] / "experiments/zcore/arm64"
sys.path.insert(0, str(ARM))
import check as native


class Timed(unittest.TestCase):
    def run(self, result=None):
        start = time.monotonic_ns()
        try:
            return super().run(result)
        finally:
            print(self.id(), (time.monotonic_ns() - start) / 1e9, "s", file=sys.stderr)


class Historical(Timed):
    def test_pinned(self):
        with patch.object(Path, "exists", return_value=False):
            native.inventory_input(native.OLD_TOOLS, native.TOOLS_LOCK)

    def test_digest(self):
        with self.assertRaisesRegex(ValueError, "historical tool index"):
            native.inventory_input(native.OLD_TOOLS, "0"*64)

    def test_changed_byte(self):
        data = (ARM / "tools.sha512").read_bytes()
        import hashlib
        altered = hashlib.sha256(bytes([data[0] ^ 1]) + data[1:]).hexdigest()
        with patch.object(Path, "exists", return_value=False), patch.object(native, "sha", return_value=altered):
            with self.assertRaisesRegex(ValueError, "input:"):
                native.inventory_input(native.OLD_TOOLS, native.TOOLS_LOCK)

    def test_no_basename_fallback(self):
        with self.assertRaises(FileNotFoundError):
            native.inventory_input(ARM / "missing/tools.sha512", native.TOOLS_LOCK)
