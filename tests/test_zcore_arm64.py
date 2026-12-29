"""Offline controls exercise the same entry points as the cold-boot checker."""
import hashlib
from pathlib import Path
import struct
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/zcore/arm64"))
from check import check_elf, qmp, supervision, result, HELLO, control


class Timed(unittest.TestCase):
    def run(self, result=None):
        start = time.perf_counter_ns()
        try:
            return super().run(result)
        finally:
            print(self.id(), (time.perf_counter_ns() - start) / 1e9, "s", file=sys.stderr)


class ELF(Timed):
    def setUp(self):
        self.data = bytearray(128)
        self.data[:7] = b"\x7fELF\x02\x01\x01"
        struct.pack_into("<HHIQQ", self.data, 16, 2, 183, 1, 0x200078, 64)
        struct.pack_into("<HHH", self.data, 52, 64, 56, 1)
        struct.pack_into("<IIQQQQQQ", self.data, 64, 1, 5, 0, 0x200000, 0, 128, 144, 4096)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.assertEqual(check_elf(self.data, self.sha), 0x200078)

    def reject(self, offset, value, message):
        self.data[offset] = value
        with self.assertRaisesRegex(ValueError, message):
            check_elf(self.data, self.sha)

    def test_x86(self):
        self.reject(18, 62, "EM_AARCH64")

    def test_bss_entry(self):
        self.reject(24, 128, "executable entry")

    def test_substitution(self):
        self.reject(127, 1, "SHA-256")

    def test_abc(self):
        with self.assertRaisesRegex(ValueError, "ELF64"):
            check_elf(b"ABC" * 50, self.sha)

    def test_interp(self):
        self.reject(64, 3, "dynamic")

    def test_no_execute(self):
        self.reject(68, 4, "executable entry")

    def test_truncated(self):
        self.reject(96, 129, "PT_LOAD")


class Round(Timed):
    def setUp(self):
        token = "c" * 32
        lines = [{"QMP": {"version": {}}}]
        self.r = dict(token=token, pid=102, uid=1000, peer=[102, 1000, 1],
                      mode="kvm", qmp=lines)
        self.kvm = {"present": True, "enabled": True}
        self.running = {"running": True, "status": "running"}
        commands = [
            ("qmp_capabilities", {}),
            ("query-name", {"name": "os153-" + token}),
            ("query-kvm", self.kvm),
            ("query-status", {"running": False, "status": "prelaunch"}),
            ("query-gic-capabilities", [{"version": 2, "emulated": True}]),
            ("cont", {}),
            ("query-status", self.running),
        ]
        for i, (cmd, value) in enumerate(commands, 1):
            uid = f"{i:016x}"
            lines.append({"execute": cmd, "id": uid})
            lines.append({"return": value, "id": uid})
        qmp(self.r)  # Validate the unmodified KVM control before each mutation.

    def reject(self, message):
        with self.assertRaisesRegex(ValueError, message):
            qmp(self.r)

    def test_peer_pid(self):
        self.r["peer"][0] += 1
        self.reject("peer")

    def test_peer_uid(self):
        self.r["peer"][1] += 1
        self.reject("peer")

    def test_replay(self):
        self.r["token"] = "d" * 32
        self.reject("round")

    def test_prelaunch_only(self):
        del self.r["qmp"][-4:]  # No cont or second query-status.
        self.reject("sequence")

    def test_not_running(self):
        self.running.update(running=False, status="paused")
        self.reject("not running")

    def test_kvm_unavailable(self):
        self.kvm["present"] = False
        self.reject("KVM")

    def test_tcg_as_kvm(self):
        self.r["mode"] = "tcg"
        self.kvm["enabled"] = False
        qmp(self.r)
        self.r["mode"] = "kvm"
        self.reject("KVM")

    def test_kvm_as_tcg(self):
        self.r["mode"] = "tcg"
        self.reject("KVM")

    def test_reply_id(self):
        self.r["qmp"][-1]["id"] = "f" * 16
        self.reject("reply ID")

    def test_duplicate_request_id(self):
        lines = self.r["qmp"]
        lines[-2]["id"] = lines[-1]["id"] = lines[1]["id"]
        self.reject("request ID")


class Capture(Timed):
    def setUp(self):
        self.nonce = "a"*32
        self.files = {"bin/hello-ac.elf": "b"*64}
        self.log = (f"OS153_START nonce={self.nonce} case=hello marker=OS153_EMBEDDED pid=1 "
                    f"path=bin/hello-ac.elf sha256={'b'*64}\n"
                    f"OS153_TIMER nonce={self.nonce} sleep_ns=20000000 elapsed_ns=21000000\n"
                    f"OS153_END nonce={self.nonce} child=2 waited=2 status=0 rc=0 signal=0 "
                    f"stdout_hex={HELLO} stdout_eof=1 stderr_hex= stderr_eof=1\n")
        self.s, self.e = self.parse(self.log)
        result(self.s, self.e)

    def parse(self, log):
        return supervision(log, self.nonce, "hello", self.files)

    def test_wrong_wait(self):
        with self.assertRaisesRegex(ValueError, "wrong child"):
            result(self.s, dict(self.e, waited=3))

    def test_missing_eof(self):
        for stream in ("stdout", "stderr"):
            with self.subTest(stream=stream), self.assertRaisesRegex(ValueError, "EOF"):
                result(self.s, dict(self.e, **{stream + "_eof": 0}))

    def test_replay_serial(self):
        self.nonce = "c"*32
        with self.assertRaisesRegex(ValueError, "guest replay"):
            self.parse(self.log)

    def test_double_end(self):
        with self.assertRaisesRegex(ValueError, "expected one"):
            self.parse(self.log + self.log.splitlines()[-1])

    def test_fake_success(self):
        with self.assertRaisesRegex(ValueError, "unexpected negative"):
            control("fault", self.s, self.e)

    def test_early_wake(self):
        with self.assertRaisesRegex(ValueError, "timer/order"):
            self.parse(self.log.replace("21000000", "19999999"))

    def test_wrong_sha(self):
        with self.assertRaisesRegex(ValueError, "guest SHA"):
            self.parse(self.log.replace("b"*64, "a"*64))

    def test_exec_failed(self):
        with self.assertRaisesRegex(ValueError, "supervisor failure"):
            self.parse(self.log + "OS153_ERROR op=execve value=-8\n")
