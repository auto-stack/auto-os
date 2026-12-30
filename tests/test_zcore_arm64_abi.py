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


    def test_original_link(self):
        # Model both live and dangling aliases, never create a link on disk.
        for exists in (True, False):
            with patch.object(Path, "is_symlink", lambda p: p == native.OLD_TOOLS), \
                 patch.object(Path, "exists", return_value=exists), \
                 patch.object(native, "sha", return_value=native.TOOLS_LOCK):
                with self.assertRaisesRegex(ValueError, "linked inventory input"):
                    native.inventory_input(native.OLD_TOOLS, native.TOOLS_LOCK)

    def test_missing_under_link(self):
        with patch.object(Path, "is_symlink", lambda p: p == native.OLD_TOOLS.parent):
            with self.assertRaisesRegex(ValueError, "linked inventory parent"):
                native.inventory_input(native.OLD_TOOLS, native.TOOLS_LOCK)

    def test_relocation_link(self):
        with patch.object(Path, "exists", return_value=False), \
             patch.object(Path, "is_symlink", lambda p: p == ARM/"tools.sha512"):
            with self.assertRaisesRegex(ValueError, "non-regular inventory input"):
                native.inventory_input(native.OLD_TOOLS, native.TOOLS_LOCK)

    def test_noncanonical(self):
        for p in (ARM/"abi"/".."/"tools.sha512", str(ARM)+"//tools.sha512", "tools.sha512"):
            with self.assertRaisesRegex(ValueError, "noncanonical inventory path"):
                native.inventory_input(p, native.TOOLS_LOCK)

    def test_only_packaged_musl_target(self):
        with patch.object(Path, "is_symlink", lambda p: p == native.MUSL_ALIAS), \
             patch.object(native.os, "readlink", return_value="../bin/aarch64-linux-musl-gcc"):
            with self.assertRaisesRegex(ValueError, "historical musl alias"):
                native.inventory_input(native.MUSL_ALIAS, native.TOOLS_LOCK)


class Capture(Timed):
    def test_uart_fragments(self):
        # Do not let coalescing 03 02 hide either an orphan or a nested frame.
        import itertools
        for size in range(7):
            for row in itertools.product((2, 3, 65, 66), repeat=size):
                raw = bytes(row)
                payload = [bytearray(), bytearray()]
                active = 0
                for b in raw:
                    if b in (2, 3):
                        if b != 2+active:
                            break
                        active = 1-active
                    else:
                        payload[active].append(b)
                else:
                    if not active:
                        self.assertEqual(native.split_uart(raw), tuple(payload))
                        continue
                with self.assertRaises(ValueError):
                    native.split_uart(raw)

    def test_uart_binary(self):
        body = bytes(i for i in range(256) if i not in (2,3))
        self.assertEqual(native.split_uart(body+b"\x02"+body+b"\x03\x02\x03"+body),
                         (body+body,body))

    def test_runtime_fault(self):
        # The narrow name exception must not exempt real LibOS or panic logs.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            serial = " ".join(("Current EL: 1", "Detect QEMU device", "loading kernel to memory",
                               "kernel entry: 0xffff000040080000", native.CMDLINE, "uart_base: 0x9000000",
                               "gic_base: 0x8000000", "exit boot services", "jump to kernel", "OS153_READY"))
            for fault in ("panic", "LibOS", "LibOS156probeX", "libOS156xxxxx.so.1x"):
                (d/"kernel.log").write_text("libos156probe.so.1 "+fault)
                with self.assertRaisesRegex(ValueError, "kernel fault"):
                    native.boot_log({"zcore":{}}, d, serial)


class AbiOracle(Timed):
    @classmethod
    def setUpClass(cls):
        sys.path.append(str(ARM/"abi"))
        import events
        cls.events = events

    def test_interleaved_calls(self):
        raw = ("[log] OS156_CALL pid=7 thread=9 nr=98 args=[1000, 80, 0, 0, 0, 0]\n"
               "[log] OS156_CALL pid=7 thread=8 nr=98 args=[1000, 81, 1, 0, 0, 0]\n"
               "[log] OS156_RET pid=7 thread=8 nr=98 result=Ok(1)\n"
               "[log] OS156_RET pid=7 thread=9 nr=98 result=Ok(0)\n")
        self.assertEqual([s for _,_,s,_ in self.events.trace(raw)[7]], ["Ok(1)", "Ok(0)"])
        for bad in (raw.replace("thread=8","thread=9"), raw.replace("RET pid=7","RET pid=8"),
                    raw.rsplit("[log]",1)[0]):
            with self.assertRaises(ValueError):
                self.events.trace(bad)
