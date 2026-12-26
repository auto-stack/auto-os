#!/usr/bin/env python3
"""End-to-end verification suite for auto-os PLAN-129 (ACS-14 Syslog + Design 11 §8.4 P0 Joint Acceptance).

Usage:
  python3 scripts/tests/verify_acs_syslog.py --case all
  python3 scripts/tests/verify_acs_syslog.py --case syslog
  python3 scripts/tests/verify_acs_syslog.py --case joint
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


def run_cli(flag: str) -> tuple[dict, Path]:
    bin_path = resolve_ui_desktop()
    tmp = Path(tempfile.mkdtemp(prefix=f"verify-acs14-"))
    proc = subprocess.run(
        [str(bin_path), flag, "--work-dir", str(tmp)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop {flag} failed (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(proc.stdout), tmp


class AcsSyslogTests(unittest.TestCase):
    def test_v01_to_v05_syslog_allowlist_rate_limit_isolation_export_and_rotation(self) -> None:
        report, tmp = run_cli("--acs-syslog-verify")
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        self.assertEqual(report["contract"], "acs.syslog/1")

        v01 = report["v01_allowlist"]
        self.assertTrue(v01["clean_accepted"])
        self.assertTrue(v01["dirty_sanitized"])
        self.assertTrue(v01["autoui_ring_non_empty"])

        v02 = report["v02_rate_limit_and_non_blocking"]
        self.assertGreater(v02["flood_dropped"], 0)
        self.assertEqual(v02["rate_dropped_total"], v02["flood_dropped"])

        v03 = report["v03_principal_isolation"]
        self.assertEqual(v03["cross_read_error"], "permission_denied")
        self.assertGreaterEqual(v03["viewer_count"], 5)

        v04 = report["v04_export_preview_and_privacy"]
        self.assertEqual(v04["unauth_export_error"], "permission_denied")
        self.assertEqual(v04["no_preview_error"], "preview_required")
        self.assertEqual(v04["legacy_excluded_count"], 1)
        self.assertGreaterEqual(v04["exported_count"], 5)
        self.assertFalse(v04["export_leaks"])

        export_file = tmp / "exports" / "syslog-export.ndjson"
        self.assertTrue(export_file.is_file())
        raw = export_file.read_text(encoding="utf-8")
        self.assertNotIn("SUPER_SECRET_CREDENTIAL", raw)
        self.assertNotIn("LEGACY_FREE_TEXT_SECRET_BODY_42", raw)

        v05 = report["v05_rotation"]
        self.assertFalse(v05["default_rotation_enabled"])
        self.assertGreater(v05["seg_count_before_clear"], 0)
        self.assertEqual(v05["cleared_segments"], v05["seg_count_before_clear"])
        self.assertEqual(v05["seg_count_after_clear"], 0)


class AcsP0JointAcceptanceTests(unittest.TestCase):
    def test_v06_v07_v08_design11_section84_joint_acceptance(self) -> None:
        report, tmp = run_cli("--acs-p0-joint-verify")
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)], check=False))

        self.assertEqual(report["contract"], "acs.p0-joint/1")
        self.assertFalse(report["ape_plugins_enabled"])

        pos = report["positive_flow"]
        self.assertTrue(pos["pixel_orientation_ok"])
        self.assertTrue(pos["redaction_ok"])
        self.assertTrue(pos["notes_paint_sha_match"])
        self.assertTrue(pos["reopened_notes_after_clear_ok"])
        self.assertTrue(pos["clipboard_paste_starts_new_corr"])

        neg = report["negative_flow"]
        self.assertTrue(neg["cancel_preserved_clip"])
        self.assertEqual(neg["capture_denied_code"], "capture_denied")
        self.assertEqual(neg["stale_revision_code"], "stale_revision")
        self.assertEqual(neg["target_exit_code"], "delivery_failed")
        self.assertEqual(neg["disk_fail_code"], "delivery_failed")
        self.assertTrue(neg["fail_step_located"])
        self.assertGreater(neg["syslog_ring_evicted"], 0)
        self.assertGreater(neg["syslog_rate_dropped"], 0)
        self.assertTrue(neg["post_full_syslog_ok"])
        self.assertTrue(neg["post_full_copy_ok"])

        priv = report["privacy_export"]
        self.assertGreater(priv["exported_event_count"], 5)
        self.assertFalse(priv["any_canary_leaked"])

        export_file = tmp / "exports" / "p0-joint-syslog.ndjson"
        self.assertTrue(export_file.is_file())
        exported = export_file.read_text(encoding="utf-8")
        for canary in (
            "CANARY_JOINT_CLIP_TEXT_777",
            "CANARY_JOINT_SWITCHED_888",
            "CANARY_JOINT_NOTE_TITLE_999",
            "STILL_WORKS_AFTER_LOG_FULL",
            "notes-fail.json",
            priv["copy_sha256_for_check"],
        ):
            self.assertNotIn(canary, exported)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify ACS-14 syslog and Design 11 §8.4 P0 joint acceptance"
    )
    parser.add_argument(
        "--case",
        choices=["all", "syslog", "joint"],
        default="all",
    )
    args = parser.parse_args()

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    if args.case in ("all", "syslog"):
        suite.addTests(loader.loadTestsFromTestCase(AcsSyslogTests))
    if args.case in ("all", "joint"):
        suite.addTests(loader.loadTestsFromTestCase(AcsP0JointAcceptanceTests))

    started = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    elapsed = time.monotonic() - started
    print(f"[verify_acs_syslog] case={args.case} elapsed={elapsed:.3f}s")
    if elapsed > 10.0:
        print("FAIL: exceeded 10.000s per-case limit", file=sys.stderr)
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
