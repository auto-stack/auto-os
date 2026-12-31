"""Offline unit tests for PLAN-160 (K-05 E) ARM64 Counter RQ window runner and verifier."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
RQ_DIR = ROOT / "experiments/zcore/arm64/rq"
if str(RQ_DIR) not in sys.path:
    sys.path.insert(0, str(RQ_DIR))

import check as chk160
import profile160 as p160
import run as run160


class TestPlan160Offline(unittest.TestCase):
    def test_limits_and_case_matrix(self):
        self.assertEqual(p160.LIMITS["kvm_case"], 10.0)
        self.assertEqual(p160.LIMITS["rq_listen_ms"], 5000)
        self.assertEqual(p160.LIMITS["qmp"], 10)
        self.assertEqual(p160.LIMITS["aunix"], 180)
        self.assertEqual(p160.LIMITS["tcg"], 60)
        self.assertEqual(p160.LIMITS["cleanup"], 5)
        self.assertEqual(len(p160.KVM_CASES), 9)
        self.assertEqual(p160.TCG_CASES, ("rq", "explicit"))

    def test_qemu_argv_modes(self):
        m = {
            "aunix": {"init": "/nix/store/test-init"},
            "zcore": {"boot_menu": "strict=on"},
        }
        a_argv = run160.qemu_argv(m, "aunix", "tok1")
        self.assertIn("kvm", a_argv)
        self.assertIn("virtio-keyboard-pci", a_argv)
        self.assertIn("virtio-tablet-pci", a_argv)
        self.assertIn("virtio-gpu-pci,xres=800,yres=600", a_argv)

        k_argv = run160.qemu_argv(m, "kvm", "tok2")
        self.assertIn("virt,gic-version=2,kernel-irqchip=off", k_argv)
        self.assertIn("virtio-keyboard-device", k_argv)
        self.assertIn("virtio-tablet-device", k_argv)
        self.assertIn("virtio-gpu-device,xres=800,yres=600", k_argv)

        t_argv = run160.qemu_argv(m, "tcg", "tok3")
        self.assertIn("tcg", t_argv)
        self.assertIn("cortex-a72", t_argv)

    def test_abs_coords_bounds(self):
        self.assertEqual(run160.abs_coords(0, 0), (20, 27))
        ax, ay = run160.abs_coords(799, 599)
        self.assertLessEqual(ax, 32767)
        self.assertLessEqual(ay, 32767)
        self.assertGreater(ax, 32700)
        self.assertGreater(ay, 32700)

    def test_transform_roundtrip(self):
        sample = {
            "a": f"{p160.P}/x/manifest.json",
            "b": f"{p160.P159}/y/file",
            "c": [f"{p160.P153}/z", "plain"],
        }
        enc = p160.transform(sample, True)
        self.assertEqual(enc["a"], "@plan160/x/manifest.json")
        self.assertEqual(enc["b"], "@plan159/y/file")
        self.assertEqual(enc["c"][0], "@plan153/z")
        self.assertEqual(p160.transform(enc, False), sample)

    def test_auto_rq_regex(self):
        line = (
            "[auto-os-launch] rqhost session host absent; spawned "
            "/run/os153/bin/auto-ui-tool pid=42 listening after 315ms"
        )
        hits = chk160.AUTO_RQ_RE.findall(line)
        self.assertEqual(hits, [("42", "315")])

    def test_adopt_regexes(self):
        log = (
            "OS160_ADOPT reap pid=10 status=0 rc=0 role=child\n"
            "OS160_ADOPT reap pid=11 status=0 rc=0 role=descendant\n"
            "OS160_ADOPT done direct_rc=0 descendants=1 bad_desc=0\n"
        )
        self.assertEqual(chk160.ADOPT_REAP_RE.findall(log), [
            ("10", "0", "0", "child"),
            ("11", "0", "0", "descendant"),
        ])
        self.assertEqual(chk160.ADOPT_SUM_RE.findall(log), [("0", "1", "0")])

    def test_check_manifest_rejects_x11_needed(self):
        bad = {
            "plan": 160,
            "prior_153": p160.LOCK_153,
            "prior_159": p160.P159_MANIFEST_SHA,
            "pinned_src": p160.PINNED_SRC,
            "limits": p160.LIMITS,
            "hello": {"sha256": p160.HELLO_SHA},
            "aunix": {"sha256": {"root.raw": p160.ROOT_SHA}},
            "sources": p160.source(),
            "elfs": {
                name: {
                    "machine": "AArch64",
                    "interp": p160.LD,
                    "needed": ["libX11.so.6"] if name == "ui-desktop" else ["libc.so.6"],
                    "sha256": p160.P159_COUNTER_SHA,
                }
                for name in chk160.REQUIRED_ELFS
            },
        }
        with self.assertRaisesRegex(ValueError, "forbidden X11"):
            chk160.check_manifest(bad, require_zcore=False)


if __name__ == "__main__":
    unittest.main()
