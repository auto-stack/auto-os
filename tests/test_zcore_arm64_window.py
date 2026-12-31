"""PLAN-159 (K-05 D) offline unit tests (<= 10.000 s, zero implicit builds)."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "experiments/zcore/arm64/window"
sys.path.insert(0, str(WIN))

import check
import profile159 as p159
import run as win_run


class WindowOracleTests(unittest.TestCase):
    def test_abs_coords_exact_roundtrip(self):
        for x in range(p159.WIDTH):
            ax, _ = win_run.abs_coords(x, 0)
            self.assertEqual((ax * p159.WIDTH) // 32768, x)
        for y in range(p159.HEIGHT):
            _, ay = win_run.abs_coords(0, y)
            self.assertEqual((ay * p159.HEIGHT) // 32768, y)

    def test_aunix_service_vt_osc_prefix(self):
        tok = "a" * 32
        serial = (
            f"OS153_AUNIX nonce={tok} root=/dev/vda payload=/dev/vdb ro=1 pid1_machine=183\n"
            "\x1b[!p\x1b]104\x1b\\\x1b]3008;end=0123456789abcdef0123456789abcdef\x1b\\"
            "[\x1b[0;32m  OK  \x1b[0m] Stopped os153-native.service.\n"
        )
        check.check_aunix_service(serial, tok)
        with self.assertRaises(ValueError):
            check.check_aunix_service(f"OS153_AUNIX nonce={tok} root=/dev/vda payload=/dev/vdb ro=1 pid1_machine=183\n", tok)

    def test_probe_fb_quadrants_and_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "probe.png"
            img = Image.new("RGB", (p159.WIDTH, p159.HEIGHT))
            px = img.load()
            for y in range(p159.HEIGHT):
                for x in range(p159.WIDTH):
                    if y < 300 and x < 400:
                        px[x, y] = (0xD0, 0x30, 0x30)
                    elif y < 300:
                        px[x, y] = (0x30, 0xB0, 0x40)
                    elif x < 400:
                        px[x, y] = (0x30, 0x60, 0xD8)
                    else:
                        px[x, y] = (0xE0, 0xC0, 0x20)
            img.save(p)
            check.check_probe_fb(p)
            # Corrupt one quadrant (black screen / unflushed fb0)
            px[200, 150] = (0, 0, 0)
            img.save(p)
            with self.assertRaises(ValueError):
                check.check_probe_fb(p)

    def test_window_pixel_state_machine(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            def make_frame(name: str, color: tuple[int, int, int], blank: bool = False):
                img = Image.new("RGB", (p159.WIDTH, p159.HEIGHT), check.BG_RGB)
                if not blank:
                    px = img.load()
                    for y in range(100, 400):
                        for x in range(160, 640):
                            px[x, y] = (255, 255, 255)
                    for y in range(110, 150):
                        for x in range(200, 300):
                            px[x, y] = color
                out = d / f"{name}.png"
                img.save(out)
                return dict(step=name, file=out.name, sha256=p159.sha(out))

            caps = [
                make_frame("frame_0", (10, 10, 10)),
                make_frame("frame_1", (20, 20, 20)),
                make_frame("frame_2", (30, 30, 30)),
                make_frame("frame_reset", (10, 10, 10)),
                make_frame("frame_closed", (0, 0, 0), blank=True),
                make_frame("frame_reopen", (10, 10, 10)),
            ]
            rec = dict(
                mode="aunix",
                captures=caps,
                rounds=[
                    dict(pid=101, uid=1000, x=160, y=100, w=480, h=300, close=[627, 87]),
                    dict(pid=202, uid=1000, x=160, y=100, w=480, h=300, close=[627, 87]),
                ],
            )
            crops = check.check_window_frames(d, rec)
            self.assertEqual(crops["frame_0"], crops["frame_reset"])
            self.assertEqual(crops["frame_0"], crops["frame_reopen"])
            self.assertNotEqual(crops["frame_0"], crops["frame_1"])
            self.assertNotEqual(crops["frame_1"], crops["frame_2"])

            # Reject duplicate frame_1 == frame_0
            bad_caps = list(caps)
            bad_caps[1] = dict(step="frame_1", file="frame_0.png", sha256=caps[0]["sha256"])
            with self.assertRaisesRegex(ValueError, "frame_0 == frame_1"):
                check.check_window_frames(d, dict(rec, captures=bad_caps))

    def test_limits_contract(self):
        self.assertEqual(p159.LIMITS, dict(qmp=10, aunix=180, tcg=60, kvm=30, cleanup=5))


if __name__ == "__main__":
    unittest.main()
