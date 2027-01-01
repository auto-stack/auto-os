"""PLAN-164 offline build-free unit tests for Spark ARM64 native DRM/KMS Wayland compositor."""
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMP_ARM = REPO_ROOT / "experiments/compositor/arm64"
if str(COMP_ARM) not in sys.path:
    sys.path.insert(0, str(COMP_ARM))

import check as chk
import profile164 as p164
import run as r164


class TestCompositorArm64(unittest.TestCase):
    def test_profile_pins_and_sources(self):
        self.assertEqual(len(p164.ROOT_SHA), 64)
        self.assertEqual(len(p164.P163_MANIFEST_SHA), 64)
        self.assertEqual(len(p164.STARRY_BIN_SHA), 64)
        srcs = p164.source()
        self.assertEqual(len(srcs), len(p164.COMPOSITOR_SRCS))
        for rel, dig in srcs.items():
            self.assertEqual(len(dig), 64, rel)
            self.assertTrue((REPO_ROOT / rel).is_file(), rel)

    def test_transform_roundtrip_redacts_home_paths(self):
        sample = {
            "a": str(p164.P / "formal01/manifest.json"),
            "b": str(p164.P163 / "formal07-kernel/starryos.bin"),
            "c": [str(p164.P162 / "x"), "plain"],
        }
        enc = p164.transform(sample, True)
        self.assertEqual(enc["a"], "@plan164/formal01/manifest.json")
        self.assertEqual(enc["b"], "@plan163/formal07-kernel/starryos.bin")
        self.assertEqual(enc["c"][0], "@plan162/x")
        self.assertNotIn("/home/", str(enc))
        self.assertEqual(p164.transform(enc, False), sample)

    def test_abs_coords_bounds(self):
        self.assertEqual(p164.abs_coords(0, 0), (0, 0))
        self.assertEqual(p164.abs_coords(p164.WIDTH - 1, p164.HEIGHT - 1), (32767, 32767))
        ax, ay = p164.abs_coords(512, 300)
        self.assertTrue(16000 <= ax <= 17000)
        self.assertTrue(16000 <= ay <= 17000)

    def test_qemu_argv_aunix_and_starry_kvm(self):
        fake_m = {"aunix": {"init": "/nix/store/fake/init"}}
        a_argv = r164.qemu_argv(fake_m, "aunix", "0123456789abcdef0123456789abcdef")
        self.assertIn("-accel", a_argv)
        self.assertIn("kvm", a_argv)
        self.assertIn("virtio-gpu-pci,xres=1024,yres=600", a_argv)
        self.assertNotIn("-icount", a_argv)
        append = a_argv[a_argv.index("-append") + 1]
        self.assertIn("systemd.mask=greetd.service", append)
        self.assertIn("os153=0123456789abcdef0123456789abcdef", append)

        s_argv = r164.qemu_argv(fake_m, "kvm", "tok123", disk_path=Path("/tmp/fake.img"))
        self.assertIn("virt,gic-version=3,its=off", s_argv)
        self.assertIn("kvm", s_argv)
        self.assertNotIn("-icount", s_argv)
        self.assertNotIn("kernel-irqchip=off", " ".join(s_argv))
        self.assertTrue(any("nvme,drive=disk0" in x for x in s_argv))
        self.assertIn("virtio-gpu-pci,xres=1024,yres=600", s_argv)

    def test_regex_and_phase_slice(self):
        sample = (
            "OS164_PHASE begin=dir force_composite=0\n"
            "OS164_COMP drm_ready dev=/dev/dri/card0 conn=34 crtc=36 plane=31 mode=1024x600 atomic=1\n"
            "OS164_COMP scanout_change from=none to=direct fb=45 atomic_test=1\n"
            "OS164_COMP frame=1 win=1 slot=0 fullscreen=1 scanout=direct pid=12 uid=1000 x=0 y=0 width=1024 height=600 close=1011,13\n"
            "OS164_COMP scanout_change from=direct to=composite fb=44 atomic_test=0\n"
            "OS164_COMP scanout_change from=composite to=direct fb=45 atomic_test=1\n"
            "OS164_COMP unmapped win=3 slot=2 pid=55 reason=disconnect frames=1 remaining=2\n"
            "OS164_COMP summary direct_commits=2 composite_commits=3 atomic_tests=2 atomic_fallbacks=0 page_flips=5 idle_wakes=6 idle_commits=0 client_disconnects=1\n"
            "OS164_PHASE end=dir rc=0\n"
        )
        sl = chk._phase_slice(sample, "dir", "unit")
        self.assertIsNotNone(chk.DRM_READY_RE.search(sl))
        self.assertEqual(len(chk.SCANOUT_TO_DIRECT_RE.findall(sl)), 2)
        self.assertIsNotNone(chk.SCANOUT_TO_COMP_RE.search(sl))
        self.assertIsNotNone(chk.UNMAP_DISCONN_RE.search(sl))
        self.assertIsNotNone(r164.COMP_FRAME_RE.search(sl))
        self.assertIsNotNone(r164.COMP_UNMAP_RE.search(sl))
        summ = chk._parse_summary(sl, "unit")
        self.assertEqual(summ["direct_commits"], 2)
        self.assertEqual(summ["idle_commits"], 0)
        self.assertEqual(summ["client_disconnects"], 1)

    def test_no_implicit_build_in_runtime_scripts(self):
        for rel in (
            "experiments/compositor/arm64/run.py",
            "experiments/compositor/arm64/check.py",
            "experiments/compositor/arm64/controls.py",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for forbidden in ("cargo build", "aarch64-linux-gnu-gcc", "wayland-scanner", "mke2fs"):
                self.assertNotIn(forbidden, text, f"implicit build {forbidden} in {rel}")

    def test_host_compositor_has_zero_forbidden_deps(self):
        import tomllib
        data = tomllib.loads((REPO_ROOT / "host/compositor/Cargo.toml").read_text(encoding="utf-8"))
        deps = " ".join(data.get("dependencies", {}).keys()).lower()
        for forbidden in ("iced", "cosmic", "smithay", "libdrm", "wayland-sys", "weston"):
            self.assertNotIn(forbidden, deps)

    def test_boot_specs_cover_aunix_direct_fc_and_two_persistent_rounds(self):
        labels = [b[0] for b in chk.BOOT_SPECS]
        self.assertEqual(
            labels,
            [
                "aunix",
                "starry_direct",
                "starry_force_comp",
                "starry_r1_boot1",
                "starry_r1_boot2",
                "starry_r2_boot1",
                "starry_r2_boot2",
            ],
        )


if __name__ == "__main__":
    unittest.main()
