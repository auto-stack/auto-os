"""Offline unit tests for PLAN-161 Spark ARM64 zCore WFI wakeup and GICv3 harness."""
import hashlib
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
WFI_DIR = REPO / "experiments/zcore/arm64/wfi"
if str(WFI_DIR) not in sys.path:
    sys.path.insert(0, str(WFI_DIR))

import profile161 as p161
import kernel as k161
import run as r161
import check as c161


SAMPLE_GOOD_DISASM = """\
ffff0000402b37fc <executor::arch::wait_for_interrupt>:
ffff0000402b37fc:\td10083ff \tsub\tsp, sp, #0x20
ffff0000402b3838:\t97fff8a6 \tbl\tffff0000402b1ad0 <fetch_add>
ffff0000402b3840:\td503207f \twfi
ffff0000402b385c:\td65f03c0 \tret
"""

SAMPLE_SPIN_DISASM = """\
ffff0000402b37fc <executor::arch::wait_for_interrupt>:
ffff0000402b37fc:\td10083ff \tsub\tsp, sp, #0x20
ffff0000402b3840:\td503203f \tyield
ffff0000402b385c:\td65f03c0 \tret
"""


class TestZcoreArm64Wfi(unittest.TestCase):
    def test_patch_series_count_and_names(self):
        paths = k161.series()
        self.assertEqual(len(paths), 30)
        names = [p.name for p in paths]
        self.assertEqual(names[27], "0028-virtio-blk-multiblock.patch")
        self.assertEqual(names[28], "0029-arm64-gicv3-and-cntv.patch")
        self.assertEqual(names[29], "0030-arm64-real-wfi-and-telemetry.patch")

    def test_wfi_probe_source_invariants(self):
        src = (WFI_DIR / "guest/wfi_probe.c").read_text()
        self.assertIn("clock_nanosleep(CLOCK_MONOTONIC", src)
        self.assertIn("OS161_WFI_BEGIN", src)
        self.assertIn("OS161_WFI_TICK", src)
        self.assertIn("OS161_WFI_DONE", src)
        self.assertIn("const int rounds = 20;", src)
        self.assertIn("const long step_ms = 50;", src)

    def test_disasm_parser_accepts_real_wfi(self):
        res = k161.parse_wait_for_interrupt_disasm(SAMPLE_GOOD_DISASM)
        self.assertEqual(res["symbol"], "executor::arch::wait_for_interrupt")
        self.assertEqual(res["wfi_addrs"], ["0xffff0000402b3840"])
        self.assertEqual(res["yield_addrs"], [])

    def test_disasm_parser_rejects_spin_loop_yield(self):
        with self.assertRaises(ValueError):
            k161.parse_wait_for_interrupt_disasm(SAMPLE_SPIN_DISASM)

    def test_disasm_parser_rejects_missing_symbol(self):
        with self.assertRaises(ValueError):
            k161.parse_wait_for_interrupt_disasm("ffff000040000000 <other>:\n  d503207f wfi\n")

    def test_compute_duty_pct(self):
        cpu_s, duty = r161.compute_duty_pct(100, 103, 1.0, 100)
        self.assertAlmostEqual(cpu_s, 0.03)
        self.assertAlmostEqual(duty, 3.0)
        with self.assertRaises(ValueError):
            r161.compute_duty_pct(105, 100, 1.0, 100)

    def test_wfi_qemu_argv_modes(self):
        dummy_m = {"zcore": {"boot_menu": "menu=on,splash-time=0"}}
        kvm_argv = r161.wfi_qemu_argv(dummy_m, "kvm", 3, "tok1")
        self.assertIn("virt,gic-version=3", kvm_argv)
        self.assertIn("kvm", kvm_argv)
        self.assertNotIn("kernel-irqchip=off", " ".join(kvm_argv))

        with self.assertRaises(ValueError):
            r161.wfi_qemu_argv(dummy_m, "kvm", 2, "tok2")

        tcg2_argv = r161.wfi_qemu_argv(dummy_m, "tcg", 2, "tok3")
        self.assertIn("virt,gic-version=2", tcg2_argv)
        self.assertIn("tcg", tcg2_argv)

        tcg3_argv = r161.wfi_qemu_argv(dummy_m, "tcg", 3, "tok4")
        self.assertIn("virt,gic-version=3", tcg3_argv)

    def test_qmp_forbids_info_registers(self):
        bad_rec = dict(
            label="gic3-kvm-1",
            mode="kvm",
            pid=1234,
            peer=[1234, 1000, 1000],
            exe_sha=p161.ab.QEMU_SHA,
            returncode=0,
            terminated=False,
            qmp=[
                {"execute": "qmp_capabilities"}, {"return": {}},
                {"execute": "query-kvm"}, {"return": {"present": True, "enabled": True}},
                {"execute": "query-gic-capabilities"}, {"return": [{"version": 3, "kernel": True}]},
                {"execute": "query-status"}, {"return": {"status": "running"}},
                {"execute": "cont"}, {"return": {}},
                {"execute": "human-monitor-command"}, {"return": "PC=0"},
            ],
        )
        with self.assertRaises(ValueError):
            c161.check_wfi_qmp(bad_rec)

    def test_patch_30_clean_replay_if_upstream_present(self):
        if k161.UP.is_dir():
            diff = k161.replay(k161.series())
            self.assertEqual(hashlib.sha256(diff).hexdigest(), p161.WFI_DIFF_30)


if __name__ == "__main__":
    unittest.main()
