"""Offline controls exercise the same entry points as the cold-boot checker."""
import hashlib
from pathlib import Path
import struct
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/zcore/arm64"))
from check import check_elf, qmp, supervision, result, HELLO, control
from check import termination, wake, wrong_disk, distinct, linux_serial, suite
from common import CASES, EMBEDDED, SWAPPED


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


class Kernel(Timed):
    def setUp(self):
        self.s = dict(pid=11, path="bin/hello-ac.elf", case="hello")
        self.e = dict(child=22, status=0, rc=0, signal=0)
        self.log = """[info] fork: 11 -> 22
[info] wait4: target=Pid(22), wstatus=0x1000, options=(empty)
[info] execve: path: "bin/hello-ac.elf"
[info] OS153_LOAD pid=22 path=bin/hello-ac.elf entry=0x210248 sp=0x4000
[info] write: fd=FileDesc(1)
[info] exit_group: code=0
[info] OS153_EXIT pid=22 code=0
[info] OS153_WAIT parent=11 pid=22 status=0
[info] <= Ok(22)
[info] exit_group: code=0
[info] OS153_EXIT pid=11 code=0
[info] process "root"(11) exited with code 0
[info] shutdown...
"""
        self.verify(self.log)

    def verify(self, log):
        termination(log, self.s, self.e, 0x210248)

    def reject(self, old, new, why):
        with self.assertRaisesRegex(ValueError, why):
            self.verify(self.log.replace(old, new))

    def test_fault_after_output_fake_zero(self):
        self.reject("EXIT pid=22 code=0", "FATAL pid=22 signal=4 esr=0x2000000", "exit mismatch")

    def test_conflicting_kernel_exit(self):
        self.reject("EXIT pid=22 code=0", "EXIT pid=22 code=7", "exit mismatch")

    def test_missing_load(self):
        self.reject("OS153_LOAD", "OTHER_LOAD", "missing")

    def test_duplicate_exit(self):
        self.reject("OS153_WAIT", "OS153_EXIT pid=22 code=0\n[info] OS153_WAIT", "conflicting")

    def test_wrong_child(self):
        self.reject("WAIT parent=11 pid=22", "WAIT parent=11 pid=23", "wait mismatch")

    def test_raw_pid_or_wait_conflict(self):
        self.reject("-> 22", "-> 220", "fork PID")
        self.reject("Pid(22)", "Pid(23)", "wait4 target")
        self.reject("wait4:", "other:", "wait4 target")
        self.reject("<= Ok(22)", "<= Ok(23)", "missing or unordered")

    def test_wait_after_exit_is_valid(self):
        lines = self.log.splitlines()
        wait = lines.pop(1)
        lines.insert(lines.index("[info] OS153_WAIT parent=11 pid=22 status=0"), wait)
        self.verify("\n".join(lines))

    def test_conflicting_or_missing_exit_call(self):
        call = "[info] exit_group: code=0"
        for i in (self.log.index(call), self.log.rindex(call)):
            for replacement in ("", call[:-1]+"7", call+"\n"+call):
                with self.subTest(i=i, replacement=replacement), self.assertRaisesRegex(
                        ValueError, "exit syscall"):
                    self.verify(self.log[:i]+replacement+self.log[i+len(call):])

    def test_last_thread_exit_and_fatal_paths(self):
        parent = self.log.replace("pid=11 code=0", "pid=11 code=1").replace(
            "exited with code 0", "exited with code 1").replace(
            "[info] process", "[x ERROR x] process").replace(
            "Ok(22)\n[info] exit_group: code=0", "Ok(22)\n[info] exit_group: code=1")
        before = "[info] exit_group: code=0\n[info] OS153_EXIT pid=22 code=0"
        for case, rc, sig, status, calls in [
            ("exit7", 7, 0, 1792, "[info] exit: code=7\n[info] exit_group: code=7\n"
                                  "[info] OS153_EXIT pid=22 code=7"),
            ("fault", -1, 4, 4, "[info] OS153_FATAL pid=22 signal=4 esr=0x2000000"),
        ]:
            with self.subTest(case=case):
                self.s["case"] = case
                self.s["path"] = "bin/"+case
                self.e.update(rc=rc, signal=sig, status=status)
                log = parent.replace("hello-ac.elf", case).replace(before, calls).replace(
                    "status=0", f"status={status}")
                self.verify(log)
                bad = (log.replace("exit: code=7", "exit: code=0") if not sig else
                       log.replace(calls, "[info] exit_group: code=0\n"+calls))
                with self.assertRaisesRegex(ValueError, "exit syscall"):
                    self.verify(bad)

    def test_wrong_pc_or_stack(self):
        self.reject("0x210248", "0x410248", "entry")
        self.reject("0x4000", "0x4008", "SP")

    def test_no_timer_ticks(self):
        log = ("OS153_SLEEP ready=false now=1 deadline=20 irq30=50 irq33=4\n"
               "OS153_SLEEP ready=true now=21 deadline=20 irq30=54 irq33=4")
        wake(log)
        with self.assertRaisesRegex(ValueError, "timer IRQ"):
            wake(log.replace("=54", "=50"))

    def test_wrong_disk(self):
        wrong_disk(dict(marker=EMBEDDED))
        with self.assertRaisesRegex(ValueError, "root marker"):
            wrong_disk(dict(marker=SWAPPED))


class Matrix(Timed):
    def test_production_matrix_requires_kvm(self):
        self.assertEqual(CASES[:5], [("linux", "aunix", "hello"), ("reference", "tcg", "hello"),
                                    *((f"cold{i}", "kvm", "hello") for i in (1, 2, 3))])
        self.assertEqual([label for label, _, _ in CASES[5:]],
                         ["wrong-disk", "extra", "stderr", "exit7", "fault"])
        self.assertTrue(all(mode == "kvm" for _, mode, _ in CASES[5:]))

    def test_reuse(self):
        r = dict(pid=6, token="a", start=1, stop=2, copies={"esp.img": 10, "external.img": 11})
        seen = set()
        last = distinct(seen, 0, r)
        for diff, why in [({"start": 2}, "order"), ({"pid": 6}, "pid"),
                          ({"token": "a"}, "nonce"), ({"copies": {"esp.img": 11}}, "inode")]:
            next_run = dict(pid=7, token="b", start=3, stop=4, copies={"esp.img": 12})
            with self.subTest(diff=diff), self.assertRaisesRegex(ValueError, why):
                distinct(seen.copy(), last, dict(next_run, **diff))

    def test_linux_vt_prefix_only(self):
        esc = "\x1b[!p\x1b]104\x1b\\\x1b[0m\x1b[?7h\x1b7\x1b[6n\x1b8"
        row = "OS153_MEDIA hello_sha256="
        self.assertEqual(linux_serial(esc + row), row)
        self.assertEqual(linux_serial("X" + esc + row), "X" + esc + row)
        self.assertEqual(linux_serial(row + esc + "1"), row + esc + "1")

    def test_incomplete_set(self):
        with self.assertRaisesRegex(ValueError, "incomplete matrix"):
            suite({"zcore": {}}, "digest", Path("not-used"))

    def test_snapshot_or_mixed_manifest(self):
        from unittest.mock import patch
        import check
        d = Path("/diagnostic/cold1")
        r = dict(pid=1, uid=check.os.getuid(), token="a"*32, label="cold1", mode="kvm",
                 case="hello", cwd=str(d), exe=str(check.QEMU), exe_sha=check.QEMU_SHA,
                 manifest="digest", limits=check.LIMITS)
        m = {"zcore": {"firmware": {"path": "QEMU_EFI.fd"}}}
        r["argv"] = check.command(m, "kvm", r["token"])
        r["actual_argv"] = r["argv"] + ["-loadvm", "old"]
        with patch.object(check, "read", return_value=r):
            with self.assertRaisesRegex(ValueError, "argv"):
                check.one(m, "digest", d, "cold1", "kvm", "hello")
            with self.assertRaisesRegex(ValueError, "wrong run"):
                check.one(m, "other", d, "cold1", "kvm", "hello")
            r["actual_argv"] = r["argv"]
            r.update(terminated=True, returncode=0)
            with self.assertRaisesRegex(ValueError, "failed boot"):
                check.one(m, "digest", d, "cold1", "kvm", "hello")

    def test_heterogeneous_inputs(self):
        from unittest.mock import patch, MagicMock
        import check
        root = MagicMock(spec=Path)
        m = {"aunix": {}, "zcore": {}}
        stamp = dict(manifest="digest", suite="native", cases=list(map(list, CASES)),
                     limits=check.LIMITS)
        names = [Path(c[0]) for c in CASES] + [Path("suite.json")]
        with patch.object(check, "read", return_value=stamp):
            for paths in (names[1:], names + [Path("cold1-failed")]):
                root.iterdir.return_value = paths
                with self.assertRaisesRegex(ValueError, "missing or extra"):
                    suite(m, "digest", root)
            stamp.update(suite="tcg")
            with self.assertRaisesRegex(ValueError, "wrong suite"):
                suite(m, "digest", root)


class PL011(Timed):
    def test_interleaved_fragments(self):
        from common import split_uart
        raw = b"UEFI\r\n\x02[0] \x03\x02init\n\x03OS153_READY\n\x02read\n\x03"
        self.assertEqual(split_uart(raw), (b"UEFI\r\nOS153_READY\n", b"[0] init\nread\n"))

    def test_damaged_frame(self):
        from common import split_uart
        for bad in (b"\x02unclosed", b"\x03", b"\x02one\x02two\x03\x03"):
            with self.subTest(raw=bad), self.assertRaisesRegex(ValueError, "PL011"):
                split_uart(bad)

    def test_diagnostics_are_not_user_output(self):
        from common import split_uart
        serial, kernel = split_uart(b"\x02OS153_END fake\n\x03OS153_ERROR op=read\n")
        self.assertEqual(serial, b"OS153_ERROR op=read\n")
        self.assertEqual(kernel, b"OS153_END fake\n")

    def test_no_hlt_backend_for_pl011(self):
        from common import command
        zcore = dict(firmware={"path": "QEMU_EFI.fd"}, patches={"0006-pl011.patch": "test"})
        for mode in ("tcg", "kvm"):
            cmd = command({"zcore": zcore}, mode, "1"*32)
            self.assertNotIn("-semihosting-config", cmd)
            self.assertEqual(cmd[cmd.index("-accel")+1], mode)
            self.assertIn("-serial", cmd)
        zcore["patches"] = {}
        self.assertIn("-semihosting-config", command({"zcore": zcore}, "tcg", "2"*32))

    def test_pinned_uefi_menu(self):
        from common import command, BOOT_MENU
        zcore = dict(firmware={"path": "QEMU_EFI.fd"}, boot_menu=BOOT_MENU)
        for mode in ("tcg", "kvm"):
            cmd = command({"zcore": zcore}, mode, "3"*32)
            self.assertEqual(cmd[cmd.index("-boot")+1], "menu=on,splash-time=0")
        zcore["boot_menu"] = "menu=off"
        with self.assertRaisesRegex(ValueError, "firmware menu"):
            command({"zcore": zcore}, "kvm", "4"*32)

    def test_replay_even_if_split_log_hashes_match(self):
        from tempfile import TemporaryDirectory
        from check import verify_capture
        from common import sha
        m = {"zcore": {"patches": {"0006-pl011.patch": "test"}}}
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "serial.raw").write_bytes(b"UEFI\n\x02init\n\x03OS153_READY\n")
            (d / "serial.log").write_bytes(b"UEFI\nOS153_READY\n")
            (d / "kernel.log").write_bytes(b"init\n")
            (d / "qemu.log").write_bytes(b"")
            r = dict(console="serial.raw", logs={p.name: sha(p) for p in d.iterdir()})
            verify_capture(m, "kvm", d, r)
            for target in ("kernel.log", "serial.log", "serial.raw"):
                with self.subTest(target=target):
                    p = d / target
                    original = p.read_bytes()
                    row = dict(r, logs=r["logs"].copy())
                    # Alter one side of the evidence and refresh its digest.
                    p.write_bytes(original.replace(b"\n", b"!\n", 1))
                    row["logs"][target] = sha(p)
                    with self.assertRaisesRegex(ValueError, "PL011 replay"):
                        verify_capture(m, "kvm", d, row)
                    p.write_bytes(original)


class Completion(Timed):
    def test_cleanup_limits_and_total(self):
        from check import timing
        row = dict(setup=0.5, handshake=0.5, guest=1, cleanup=5,
                   elapsed=7, start=1, stop=7_000_000_001)
        timing(row, "kvm")
        for n in (None, True, -1, float("nan"), float("inf"), 5.001):
            with self.subTest(cleanup=n), self.assertRaisesRegex(ValueError, "cleanup"):
                timing(dict(row, cleanup=n), "kvm")
        with self.assertRaisesRegex(ValueError, "duration"):
            timing(dict(row, elapsed=6.99, stop=6_990_000_001), "kvm")
        row.pop("cleanup")
        with self.assertRaisesRegex(ValueError, "cleanup"):
            timing(row, "kvm")

    def test_guest_reaches_power_down(self):
        from check import power_down
        end = "OS153_END nonce=...\n"
        power = "System Power Off\n[97.2] reboot: Power down\n"
        power_down(end+power)
        for bad in (end, power+end, end+"System Power Off\n"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "missing or unordered"):
                power_down(bad)
