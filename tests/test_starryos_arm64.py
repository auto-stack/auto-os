"""Offline pure-logic unit tests for PLAN-163 Spark ARM64 StarryOS replay (<= 10.000s, zero builds)."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOD_DIR = ROOT / "experiments/starryos/arm64"
if str(MOD_DIR) not in sys.path:
    sys.path.insert(0, str(MOD_DIR))

import check as chk
import profile163 as p163
import run as r163


class TestStarryOSArm64(unittest.TestCase):
    def test_limits_and_pins(self):
        self.assertEqual(p163.LIMITS["qmp"], 10)
        self.assertEqual(p163.LIMITS["rq_listen_ms"], 5000)
        self.assertEqual(p163.LIMITS["cleanup"], 5)
        self.assertLessEqual(p163.LIMITS["kvm_boot"], 60.0)
        self.assertEqual(len(p163.TGOSKITS_COMMIT), 40)
        self.assertEqual(len(p163.HELLO_SHA), 64)
        self.assertEqual(len(p163.ALPINE_TAR_SHA), 64)
        self.assertEqual(len(p163.P162_MANIFEST_SHA), 64)

    def test_abs_coords_bounds(self):
        self.assertEqual(p163.abs_coords(0, 0), (0, 0))
        self.assertEqual(p163.abs_coords(p163.WIDTH - 1, p163.HEIGHT - 1), (32767, 32767))
        mx, my = p163.abs_coords(512, 300)
        self.assertTrue(16000 <= mx <= 16500)
        self.assertTrue(16000 <= my <= 16500)

    def test_transform_roundtrip(self):
        sample = {
            "a": str(p163.P / "formal01/manifest.json"),
            "b": [str(p163.P162 / "formal06-kernel/manifest.json"), "plain"],
        }
        enc = p163.transform(sample, True)
        self.assertEqual(enc["a"], "@plan163/formal01/manifest.json")
        self.assertEqual(enc["b"][0], "@plan162/formal06-kernel/manifest.json")
        self.assertEqual(p163.transform(enc, False), sample)

    def test_qemu_argv_kvm_vs_tcg(self):
        fake_m = {"aunix": {"init": "/nix/store/x/init"}}
        disk = Path("/tmp/fake.img")
        kvm = r163.qemu_argv(fake_m, "kvm", "tok1", disk_path=disk)
        tcg = r163.qemu_argv(fake_m, "tcg", "tok2", disk_path=disk)
        aunix = r163.qemu_argv(fake_m, "aunix", "tok3")

        self.assertIn("virt,gic-version=3,its=off", kvm)
        self.assertIn("kvm", kvm)
        self.assertNotIn("-icount", kvm)
        self.assertNotIn("kernel-irqchip=off", " ".join(kvm))
        self.assertIn("virtio-gpu-pci,xres=1024,yres=600", kvm)
        self.assertIn("virtio-tablet-pci", kvm)
        self.assertIn("nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65", kvm)

        self.assertIn("virt,gic-version=3,its=off", tcg)
        self.assertIn("tcg", tcg)
        self.assertIn("-icount", tcg)
        self.assertIn("shift=auto,sleep=on", tcg)

        self.assertIn("virt", aunix)
        self.assertIn("kvm", aunix)
        self.assertIn("-initrd", aunix)

    def test_regex_parsers(self):
        line = "OS162_WM frame=4 win=2 slot=0 pid=14 uid=1000 x=16 y=36 width=480 height=320 close=483,23\r\n"
        m = r163.WM_FRAME_RE.search(line)
        self.assertIsNotNone(m)
        self.assertEqual(tuple(int(g) for g in m.groups()), (4, 2, 0, 14, 1000, 16, 36, 480, 320, 483, 23))
        # Partial line without trailing newline must NOT match
        self.assertIsNone(r163.WM_FRAME_RE.search(line[:-2]))

        self.assertIsNotNone(chk.UNAME_RE.search("OS163_UNAME sysname=Linux nodename=starry release=10.0.0 machine=aarch64"))
        self.assertIsNone(chk.UNAME_RE.search("OS163_UNAME sysname=Linux nodename=ubuntu release=6.8.0 machine=aarch64"))

        mrq = chk.AUTO_RQ_RE.search("[auto-os-launch] rqhost session host absent; spawned /run/os153/bin/auto-ui-tool pid=6 listening after 88ms")
        self.assertIsNotNone(mrq)
        self.assertEqual(int(mrq.group(2)), 88)

    def test_check_qmp_rejects_forbidden_and_fake_kvm(self):
        good = {
            "label": "kvm_k01",
            "mode": "kvm",
            "pid": 123,
            "peer": [123, 1000, 1000],
            "exe_sha": p163.ab.QEMU_SHA,
            "returncode": 0,
            "terminated": False,
            "qmp": [
                {"QMP": {}},
                {"execute": "qmp_capabilities"}, {"return": {}},
                {"execute": "query-kvm"}, {"return": {"present": True, "enabled": True}},
                {"execute": "query-status"}, {"return": {"status": "running"}},
                {"execute": "cont"}, {"return": {}},
            ],
        }
        chk.check_qmp(good)

        bad_hmp = dict(good, qmp=[*good["qmp"], {"execute": "human-monitor-command"}, {"return": ""}])
        with self.assertRaises(ValueError):
            chk.check_qmp(bad_hmp)

        bad_kvm = dict(good, qmp=[
            {"QMP": {}},
            {"execute": "qmp_capabilities"}, {"return": {}},
            {"execute": "query-kvm"}, {"return": {"present": True, "enabled": False}},
            {"execute": "query-status"}, {"return": {"status": "running"}},
            {"execute": "cont"}, {"return": {}},
        ])
        with self.assertRaises(ValueError):
            chk.check_qmp(bad_kvm)


if __name__ == "__main__":
    unittest.main()
