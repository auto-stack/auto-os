#!/usr/bin/env python3
"""End-to-end verification suite for auto-os PLAN-128 (ACS-13 Screenshot Service).

Usage:
  python3 scripts/tests/verify_acs_screenshot.py --case all
  python3 scripts/tests/verify_acs_screenshot.py --case capture
  python3 scripts/tests/verify_acs_screenshot.py --case exits
  python3 scripts/tests/verify_acs_screenshot.py --case privacy
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def resolve_ui_desktop() -> Path:
    env_bin = os.environ.get("AUTO_OS_DESKTOP_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    candidates = [
        REPO_ROOT / "target" / "debug" / "ui-desktop",
        Path("/home/zpm/autostack/auto-os/target/debug/ui-desktop"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "ui-desktop binary not found; build os-desktop or set AUTO_OS_DESKTOP_BIN"
    )


def run_verify_cli() -> tuple[dict, Path]:
    bin_path = resolve_ui_desktop()
    tmp = Path(tempfile.mkdtemp(prefix="verify-acs13-"))
    proc = subprocess.run(
        [str(bin_path), "--acs-screenshot-verify", "--work-dir", str(tmp)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop --acs-screenshot-verify failed (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(proc.stdout), tmp


class AcsScreenshotCaptureTests(unittest.TestCase):
    def test_v01_v02_v03_mixed_dpi_redaction_and_denied_guards(self) -> None:
        report, tmp = run_verify_cli()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        self.assertEqual(report["contract"], "acs.screenshot/1")

        v01 = report["v01_v03_mixed_dpi_and_redaction"]
        self.assertEqual(v01["output_dimensions"], [40, 20])
        self.assertEqual(v01["output_scale_pct"], 200)
        self.assertEqual(v01["left_top_border_rgba"], [220, 30, 30, 255])
        self.assertEqual(v01["right_interior_rgba"], [240, 180, 40, 255])
        self.assertTrue(v01["redacted_all_opaque_fill"])
        self.assertEqual(v01["chunk_types"], ["IHDR", "IDAT", "IEND"])

        saved_png = tmp / "saved" / "mixed-dpi-redacted.png"
        self.assertTrue(saved_png.is_file())
        self.assertTrue(saved_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        v02 = report["v02_denied_uncapturable_topology"]
        self.assertEqual(v02["protected_window"], "capture_denied")
        self.assertEqual(v02["outside_displays"], "uncapturable")
        self.assertEqual(v02["topology_changed"], "topology_changed")
        self.assertEqual(v02["global_denied"], "capture_denied")
        self.assertEqual(v02["cross_session"], "capture_denied")
        self.assertEqual(v02["denied_dir_files"], 0)
        self.assertEqual(v02["active_previews"], 0)


class AcsScreenshotExitsTests(unittest.TestCase):
    def test_v04_to_v07_exits_cancel_retry_and_acs12_roundtrip(self) -> None:
        report, tmp = run_verify_cli()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        v04 = report["v04_acs12_clipboard_integration"]
        self.assertIsNotNone(v04["copy_clip_revision"])
        self.assertTrue(v04["notes_paint_sha_match"])
        self.assertTrue(v04["reopened_notes_after_clear_matches"])

        v05 = report["v05_v06_v07_exits_cancel_and_retry"]
        self.assertTrue(v05["clipboard_untouched_after_save"])
        self.assertTrue(v05["clipboard_untouched_after_cancel"])
        self.assertTrue(v05["clipboard_untouched_after_notes"])
        self.assertTrue(v05["clipboard_untouched_after_draft"])
        self.assertEqual(v05["cancel_focus_restored"], "win-editor-7")
        self.assertEqual(v05["cancel_temp_removed"], 1)
        self.assertEqual(v05["retry_err_code"], "delivery_failed")
        self.assertTrue(v05["preview_alive_after_target_fail"])
        self.assertTrue(v05["notes_correlation_matches_preview"])
        self.assertTrue(v05["draft_sent_is_false"])
        self.assertEqual(v05["shot_tmp_leftover"], 0)

        # Independently verify on-disk Notes receipt & Chat draft JSON/PNG artifacts
        notes_manifest = tmp / "notes-direct-receipt.json"
        self.assertTrue(notes_manifest.is_file())
        notes_doc = json.loads(notes_manifest.read_text(encoding="utf-8"))
        self.assertTrue(Path(notes_doc["attachment_path"]).is_file())
        self.assertTrue(str(notes_doc["correlation_id"]).startswith("shot-"))

        draft_meta = tmp / "chat-drafts" / "draft-room-42.json"
        self.assertTrue(draft_meta.is_file())
        draft_doc = json.loads(draft_meta.read_text(encoding="utf-8"))
        self.assertFalse(draft_doc["sent"])
        self.assertEqual(draft_doc["status"], "draft_pending_user_confirm")
        self.assertTrue(Path(draft_doc["attachment_path"]).is_file())


class AcsScreenshotPrivacyTests(unittest.TestCase):
    def test_v08_one_shot_grant_and_content_free_audit(self) -> None:
        report, tmp = run_verify_cli()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        v08 = report["v08_grant_and_privacy"]
        grant = v08["grant"]
        self.assertTrue(grant["one_shot_pixels_only"])
        self.assertFalse(grant["continuous_recording"])
        self.assertFalse(grant["window_tree_access"])
        self.assertFalse(grant["background_ocr"])
        self.assertFalse(grant["upload_allowed"])
        self.assertGreater(v08["audit_event_count"], 5)
        self.assertFalse(v08["audit_leaks_sensitive"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify ACS-13 screenshot capability")
    parser.add_argument(
        "--case",
        choices=["all", "capture", "exits", "privacy"],
        default="all",
    )
    args = parser.parse_args()

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    if args.case in ("all", "capture"):
        suite.addTests(loader.loadTestsFromTestCase(AcsScreenshotCaptureTests))
    if args.case in ("all", "exits"):
        suite.addTests(loader.loadTestsFromTestCase(AcsScreenshotExitsTests))
    if args.case in ("all", "privacy"):
        suite.addTests(loader.loadTestsFromTestCase(AcsScreenshotPrivacyTests))

    started = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    elapsed = time.monotonic() - started
    print(f"[verify_acs_screenshot] case={args.case} elapsed={elapsed:.3f}s")
    if elapsed > 10.0:
        print("FAIL: exceeded 10.000s per-case limit", file=sys.stderr)
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
