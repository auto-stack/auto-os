"""Offline unit tests for PLAN-162 Spark ARM64 zCore writable block & multi-app desktop session."""
import hashlib
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
SESS_DIR = REPO / "experiments/zcore/arm64/session"
if str(SESS_DIR) not in sys.path:
    sys.path.insert(0, str(SESS_DIR))

import profile162 as p162
import kernel as k162
import run as r162
import check as c162


class TestZcoreArm64Session(unittest.TestCase):
    def test_patch_series_31_and_names(self):
        paths = k162.series()
        self.assertEqual(len(paths), 31)
        names = [p.name for p in paths]
        self.assertEqual(names[29], "0030-arm64-real-wfi-and-telemetry.patch")
        self.assertEqual(names[30], "0031-arm64-writable-data-sfs.patch")

    def test_guest_sources_exist_and_invariants(self):
        comp = (SESS_DIR / "guest/compositor_multi.c").read_text()
        self.assertIn("WIDTH = 1024", comp)
        self.assertIn("OS162_WM", comp)
        self.assertIn("raise_and_focus", comp)
        notes = (SESS_DIR / "guest/notes_pad.c").read_text()
        self.assertIn("fsync(fd)", notes)
        self.assertIn("rename(tmp_path, g_data_path)", notes)
        self.assertIn("sync()", notes)
        sess = (SESS_DIR / "guest/session162.c").read_text()
        self.assertIn("OS162_RO_DENY", sess)
        self.assertIn("OS162_PERSIST_VERIFY", sess)

    def test_abs_coords_bounds_1024x600(self):
        ax, ay = r162.abs_coords(0, 0)
        self.assertEqual((ax, ay), (0, 0))
        ax, ay = r162.abs_coords(1024, 600)
        self.assertEqual((ax, ay), (32767, 32767))
        ax, ay = r162.abs_coords(512, 300)
        self.assertAlmostEqual(ax, 16384, delta=2)
        self.assertAlmostEqual(ay, 16384, delta=2)

    def test_qemu_argv_dual_virtio_blk_and_gicv3(self):
        dummy_m = {
            "aunix": {"init": "/sbin/init"},
            "zcore": {"boot_menu": "menu=on,splash-time=0"},
        }
        kvm_argv = r162.qemu_argv(dummy_m, "kvm", "tok1", with_data=True)
        joined = " ".join(kvm_argv)
        self.assertIn("virt,gic-version=3", joined)
        self.assertNotIn("kernel-irqchip=off", joined)
        self.assertIn("bus=virtio-mmio-bus.0", joined)
        self.assertIn("bus=virtio-mmio-bus.1", joined)
        self.assertIn("xres=1024,yres=600", joined)

        aunix_argv = r162.qemu_argv(dummy_m, "aunix", "tok2")
        self.assertIn("virtio-gpu-pci,xres=1024,yres=600", " ".join(aunix_argv))

    def test_qmp_forbids_external_stimulus(self):
        bad = dict(
            label="round1-boot1",
            mode="kvm",
            pid=42,
            peer=[42, 1000, 1000],
            exe_sha=p162.ab.QEMU_SHA,
            returncode=0,
            terminated=False,
            qmp=[
                {"execute": "qmp_capabilities"}, {"return": {}},
                {"execute": "query-kvm"}, {"return": {"present": True, "enabled": True}},
                {"execute": "query-status"}, {"return": {"status": "running"}},
                {"execute": "cont"}, {"return": {}},
                {"execute": "human-monitor-command"}, {"return": "ok"},
            ],
        )
        with self.assertRaises(ValueError):
            c162.check_qmp(bad)

    def test_regex_parsers(self):
        self.assertIsNotNone(c162.DATA_SFS_RE.search("OS162_DATA_SFS source=virtio-blk index=1 writable=1 mount=/data"))
        self.assertIsNotNone(c162.BLK_IO_RE.search("OS162_BLK_IO writes=60 flushes=5"))
        self.assertIsNotNone(c162.WM_FOCUS_RE.search("OS162_WM focus win=2 slot=1 pid=1035"))

    def test_patch_31_clean_replay_if_upstream_present(self):
        if k162.UP.is_dir():
            diff = k162.replay(k162.series())
            self.assertEqual(hashlib.sha256(diff).hexdigest(), p162.SESSION_DIFF_31)


if __name__ == "__main__":
    unittest.main()
