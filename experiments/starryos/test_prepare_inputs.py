"""Exercise V-01 admission without building or executing the ELF fixture."""

from pathlib import Path
import struct
import tempfile
import unittest

import prepare_inputs as inputs


class NativeAdmission(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.native = self.root / "hello-ac.elf"
        self.out = self.root / "result"
        # One file-backed executable PT_LOAD. Only its structure is tested.
        self.data = bytearray(128)
        struct.pack_into("<16sHHIQQQIHHHHHH", self.data, 0, b"\x7fELF\x02\x01\x01",
                         2, 62, 1, 0x400078, 64, 0, 0, 64, 56, 1, 0, 0, 0)
        struct.pack_into("<IIQQQQQQ", self.data, 64, 1, 5, 0, 0x400000, 0, 128, 128, 4096)
        self.native.write_bytes(self.data)
        self.sha = inputs.d06.digest(self.native)
        inputs.check_native(self.native, self.sha)

    def reject(self, reason, *, original_digest=False):
        self.native.write_bytes(self.data)
        digest = self.sha if original_digest else inputs.d06.digest(self.native)
        # A missing pack is deliberate. The native rejection must happen first.
        with self.assertRaisesRegex(ValueError, reason):
            inputs.prepare(self.root / "absent-pack", self.native, digest, self.out)
        self.assertFalse(self.out.exists())

    def test_wrong_architecture(self):
        self.data[18] = 183  # EM_AARCH64
        self.reject("x86_64 ET_EXEC")

    def test_changed_byte(self):
        self.data[-1] ^= 1
        self.reject("native ELF digest mismatch", original_digest=True)

    def test_dynamic(self):
        self.data[64] = 2
        self.reject("PT_DYNAMIC")

    def test_interpreter(self):
        self.data[64] = 3
        self.reject("PT_INTERP")

    def test_non_executable_entry(self):
        self.data[68] = 4
        self.reject("entry outside executable PT_LOAD")

    def test_truncated_table(self):
        del self.data[119:]
        self.reject("invalid native program header table")

    def test_preserves_existing_output(self):
        self.out.write_bytes(b"untouched")
        with self.assertRaisesRegex(ValueError, "output already exists"):
            inputs.prepare(self.root / "absent-pack", self.native, self.sha, self.out)
        self.assertEqual(self.out.read_bytes(), b"untouched")


if __name__ == "__main__":
    unittest.main()
