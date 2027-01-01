"""PLAN-165 offline build-free unit tests for Track 2 Phase 2 DRM/KMS compositor suite."""
import importlib.util
from pathlib import Path
import sys
import tomllib
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMP_P2 = REPO_ROOT / "experiments/compositor/phase2"
if str(COMP_P2) not in sys.path:
    sys.path.insert(0, str(COMP_P2))

import profile165 as p165


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


chk = _load_mod("check165", COMP_P2 / "check.py")
r165 = _load_mod("run165", COMP_P2 / "run.py")


class TestCompositorPhase2(unittest.TestCase):
    def test_profile_pins_and_sources(self):
        self.assertEqual(len(p165.ROOT_SHA), 64)
        self.assertEqual(len(p165.P163_MANIFEST_SHA), 64)
        self.assertEqual(len(p165.STARRY_BIN_SHA), 64)
        srcs = p165.source()
        self.assertEqual(len(srcs), len(p165.PHASE2_SRCS))
        for rel, dig in srcs.items():
            self.assertEqual(len(dig), 64, rel)
            self.assertTrue((REPO_ROOT / rel).is_file(), rel)

    def test_transform_roundtrip_redacts_home_paths(self):
        sample = {
            "a": str(p165.P / "formal01/manifest.json"),
            "b": str(p165.P164 / "formal04-kernel/auto-compositor"),
            "c": [str(p165.P163 / "formal07-kernel/starryos.bin"), "plain"],
        }
        enc = p165.transform(sample, True)
        self.assertEqual(enc["a"], "@plan165/formal01/manifest.json")
        self.assertEqual(enc["b"], "@plan164/formal04-kernel/auto-compositor")
        self.assertEqual(enc["c"][0], "@plan163/formal07-kernel/starryos.bin")
        self.assertNotIn("/home/", str(enc))
        self.assertEqual(p165.transform(enc, False), sample)

    def test_qemu_argv_aunix_and_starry_kvm(self):
        fake_m = {"aunix": {"init": "/nix/store/fake/init"}}
        a_argv = r165.qemu_argv(fake_m, "aunix", "0123456789abcdef0123456789abcdef")
        self.assertIn("kvm", a_argv)
        self.assertIn("virtio-keyboard-pci", a_argv)
        self.assertIn("virtio-tablet-pci", a_argv)
        self.assertNotIn("-icount", a_argv)

        s_argv = r165.qemu_argv(fake_m, "kvm", "tok165", disk_path=Path("/tmp/fake.img"))
        self.assertIn("virt,gic-version=3,its=off", s_argv)
        self.assertIn("virtio-keyboard-pci", s_argv)
        self.assertNotIn("-icount", s_argv)

    def test_phase2_regex_and_summary_parser(self):
        sample = (
            "OS165_PHASE begin=dmabuf_dir force_composite=0\n"
            "OS164_COMP drm_ready dev=/dev/dri/card0 conn=35 crtc=37 plane=36 mode=1024x600 atomic=1\n"
            "OS165_COMP planes primary=36 cursor=0 overlay=0 prime_cap=3\n"
            "OS165_COMP dmabuf_import fb=48 w=1024 h=600 fmt=0x34325258 stride=4096\n"
            "OS164_COMP scanout_change from=composite to=dmabuf_direct fb=48 atomic_test=1\n"
            "OS164_COMP scanout_change from=dmabuf_direct to=composite fb=44 atomic_test=0\n"
            "OS164_COMP scanout_change from=composite to=dmabuf_direct fb=48 atomic_test=1\n"
            "OS164_COMP summary direct_commits=2 composite_commits=3 atomic_tests=2 atomic_fallbacks=0 page_flips=5 idle_wakes=6 idle_commits=0 client_disconnects=0\n"
            "OS165_COMP summary dmabuf_imports=1 dmabuf_direct_commits=2 hw_cursor_commits=0 sw_cursor_fallbacks=1 dpms_sleeps=1 dpms_wakes=1 dpms_sleep_commits=0 translucent_fs_rejects=1 clipboard_transfers=1\n"
            "OS165_PHASE end=dmabuf_dir rc=0\n"
        )
        sl = chk._phase_slice(sample, "dmabuf_dir", "unit")
        planes, s164, s165 = chk._parse_summaries(sl, "unit")
        self.assertEqual(planes["prime_cap"], 3)
        self.assertEqual(s164["direct_commits"], 2)
        self.assertEqual(s165["dmabuf_direct_commits"], 2)
        self.assertEqual(s165["dpms_sleep_commits"], 0)
        self.assertEqual(s165["translucent_fs_rejects"], 1)
        self.assertEqual(s165["clipboard_transfers"], 1)
        self.assertEqual(len(chk.SCANOUT_DMABUF_RE.findall(sl)), 2)
        self.assertIsNotNone(chk.SCANOUT_DMABUF_FALLBACK_RE.search(sl))

    def test_no_implicit_build_in_runtime_scripts(self):
        for rel in (
            "experiments/compositor/phase2/run.py",
            "experiments/compositor/phase2/check.py",
            "experiments/compositor/phase2/controls.py",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for forbidden in ("cargo build", "aarch64-linux-gnu-gcc", "wayland-scanner", "mke2fs"):
                self.assertNotIn(forbidden, text, f"implicit build {forbidden} in {rel}")

    def test_host_compositor_has_zero_forbidden_deps(self):
        data = tomllib.loads((REPO_ROOT / "host/compositor/Cargo.toml").read_text(encoding="utf-8"))
        deps = " ".join(data.get("dependencies", {}).keys()).lower()
        for forbidden in ("iced", "cosmic", "smithay", "libdrm", "wayland-sys", "weston", "xkbcommon"):
            self.assertNotIn(forbidden, deps)

    def test_boot_specs_cover_all_phase2_features(self):
        labels = [b[0] for b in chk.BOOT_SPECS]
        self.assertEqual(
            labels,
            [
                "aunix",
                "starry_xkb_clip",
                "starry_dmabuf_dir",
                "starry_dmabuf_fc",
                "starry_alpha_gate",
                "starry_dpms",
            ],
        )


if __name__ == "__main__":
    unittest.main()
