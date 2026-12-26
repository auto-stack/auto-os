#!/usr/bin/env python3
"""End-to-end verification suite for auto-os PLAN-127 (ACS-12 Clipboard Service).

Usage:
  python3 scripts/tests/verify_acs_clipboard.py --case all
  python3 scripts/tests/verify_acs_clipboard.py --case core
  python3 scripts/tests/verify_acs_clipboard.py --case history
  python3 scripts/tests/verify_acs_clipboard.py --case privacy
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
        Path("/home/zpm/autostack/plan-artifacts/plan-127/target/debug/ui-desktop"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "ui-desktop binary not found; build os-desktop or set AUTO_OS_DESKTOP_BIN"
    )


def run_verify_cli() -> tuple[dict, Path]:
    bin_path = resolve_ui_desktop()
    tmp = Path(tempfile.mkdtemp(prefix="verify-acs12-"))
    proc = subprocess.run(
        [str(bin_path), "--acs-clipboard-verify", "--work-dir", str(tmp)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop --acs-clipboard-verify failed (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(proc.stdout), tmp


class AcsClipboardCoreTests(unittest.TestCase):
    def test_v01_to_v05_core_roundtrip_takeover_files_and_revision(self) -> None:
        report, tmp = run_verify_cli()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        self.assertEqual(report["contract"], "acs.clipboard/1")

        v01 = report["v01_typed_errors"]
        self.assertEqual(v01["empty"], "empty")
        self.assertEqual(v01["permission_denied"], "permission_denied")
        self.assertEqual(v01["platform_unavailable"], "platform_unavailable")
        self.assertTrue(v01["legacy_empty_is_none"])

        v02 = report["v02_v03_multiformat_and_takeover"]
        self.assertTrue(v02["plain_text_matches"])
        self.assertEqual(v02["notes_dimensions"], [16, 12])
        self.assertEqual(v02["paint_dimensions"], [16, 12])
        self.assertTrue(v02["notes_paint_sha_match"])
        self.assertTrue(v02["staged_existed_before_clear"])
        self.assertFalse(v02["staged_exists_after_clear"])
        self.assertTrue(v02["reopened_notes_sha_matches"])

        # Independently verify Notes manifest & saved attachment on disk survive clear
        manifest_path = tmp / "notes-saved.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        att_path = Path(manifest["attachment"])
        self.assertTrue(att_path.is_file())
        raw = att_path.read_bytes()
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))

        v04 = report["v04_file_refs_least_privilege"]
        self.assertEqual(v04["unsupported_image_error"], "unsupported_format")
        self.assertTrue(v04["selected_ok"])
        self.assertTrue(v04["parent_denied"])
        self.assertTrue(v04["sibling_denied"])
        self.assertTrue(v04["traversal_denied"])

        v05 = report["v05_revision_pinning"]
        self.assertGreater(v05["rev_b"], v05["rev_a"])
        self.assertEqual(v05["stale_error"], "stale_revision")


class AcsClipboardHistoryTests(unittest.TestCase):
    def test_v06_v07_history_default_off_isolation_limits_and_cleanup(self) -> None:
        report, tmp = run_verify_cli()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        v06 = report["v06_v07_history_policy"]
        self.assertFalse(v06["default_history_enabled"])
        self.assertTrue(v06["history_denied_normal_app"])
        self.assertTrue(v06["history_denied_other_session"])
        self.assertTrue(v06["secret_immediate_paste_ok"])
        self.assertTrue(v06["secret_excluded_from_history"])
        self.assertTrue(v06["paused_excluded_from_history"])
        self.assertTrue(v06["oldest_evicted_by_max_items"])
        self.assertTrue(v06["newest_present"])
        self.assertEqual(v06["history_len"], 2)
        self.assertEqual(v06["staging_leftover_after_end_session"], 0)


class AcsClipboardPrivacyTests(unittest.TestCase):
    def test_v08_panel_fault_isolation_and_content_free_audit(self) -> None:
        report, tmp = run_verify_cli()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        v08 = report["v08_panel_fault_and_privacy"]
        self.assertTrue(v08["paste_succeeded_under_panel_fault"])
        self.assertGreaterEqual(v08["panel_fault_count"], 1)
        self.assertGreater(v08["audit_event_count"], 5)
        self.assertFalse(v08["audit_leaks_secret_text"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify ACS-12 clipboard capability")
    parser.add_argument(
        "--case",
        choices=["all", "core", "history", "privacy"],
        default="all",
    )
    args = parser.parse_args()

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    if args.case in ("all", "core"):
        suite.addTests(loader.loadTestsFromTestCase(AcsClipboardCoreTests))
    if args.case in ("all", "history"):
        suite.addTests(loader.loadTestsFromTestCase(AcsClipboardHistoryTests))
    if args.case in ("all", "privacy"):
        suite.addTests(loader.loadTestsFromTestCase(AcsClipboardPrivacyTests))

    started = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    elapsed = time.monotonic() - started
    print(f"[verify_acs_clipboard] case={args.case} elapsed={elapsed:.3f}s")
    if elapsed > 10.0:
        print("FAIL: exceeded 10.000s per-case limit", file=sys.stderr)
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
