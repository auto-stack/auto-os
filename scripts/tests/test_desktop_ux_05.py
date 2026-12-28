#!/usr/bin/env python3
"""PLAN-121 (UX-05) Automated Verification Suite: Notification Center, ACS Tasks & Reminders.

Covers V-01..V-05 / AC-01..AC-05 against the real compiled `ui-desktop` binary
(`--ux05-op`) and real repository `apps.manifest` / `shell/notification_center.at`.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def resolve_ui_desktop_bin() -> Path:
    env = os.environ.get("UI_DESKTOP_BIN")
    if env and Path(env).is_file():
        return Path(env)
    cargo_target = os.environ.get("CARGO_TARGET_DIR")
    candidates = []
    if cargo_target:
        candidates.append(Path(cargo_target) / "debug" / "ui-desktop")
        candidates.append(Path(cargo_target) / "release" / "ui-desktop")
    candidates.extend([
        REPO_ROOT / "target" / "debug" / "ui-desktop",
        REPO_ROOT / "target" / "release" / "ui-desktop",
    ])
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "ui-desktop binary not found; build os-desktop first or set UI_DESKTOP_BIN"
    )


def run_ux05_op(op: str, work_dir: Path) -> dict:
    bin_path = resolve_ui_desktop_bin()
    proc = subprocess.run(
        [str(bin_path), "--ux05-op", op, "--work-dir", str(work_dir)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"--ux05-op {op} failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(proc.stdout.strip().splitlines()[-1])


class TestDesktopUx05NotificationsAcs(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="ux05_test_")
        self.work_dir = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_v01_music_notify_and_close_paths(self):
        """V-01 / AC-01: Authenticated music empty-library notify, spoof reject, explicit dismiss."""
        res = run_ux05_op("v01_music_notify_and_close_paths", self.work_dir)
        self.assertGreater(res["music_id"], 0)
        self.assertEqual(res["snap_apps"], ["020-music-player"])
        self.assertTrue(any("本地曲库为空" in m for m in res["snap_msgs"]))
        # Opening panel MUST NOT clear unread!
        self.assertEqual(res["unread_after_open"], 1)
        self.assertEqual(res["badge_after_open"], "1")
        # Dismiss clears item & resets unread/badge
        self.assertTrue(res["dismissed"])
        self.assertEqual(res["unread_after_dismiss"], 0)
        self.assertEqual(res["badge_after_dismiss"], "")
        self.assertTrue(res["unreg_rejected"])
        self.assertTrue(res["disallowed_verb_rejected"])
        self.assertGreaterEqual(res["security_audit_count"], 2)
        self.assertTrue(140 <= res["expand_ms"] <= 200)
        self.assertTrue(res["persisted_exists"])

        # Static verification of shell/notification_center.at unified idempotent close intent
        nc_src = (REPO_ROOT / "shell" / "notification_center.at").read_text(encoding="utf-8")
        self.assertIn('.SendCmd("notes_open\\t" + id)', nc_src)
        self.assertIn(".Close()", nc_src)
        self.assertIn('.SendCmd("notes_close")', nc_src)
        self.assertIn('.SendCmd("notes_undo")', nc_src)

    def test_v02_filtered_clear_undo_and_jump(self):
        """V-02 / AC-02: Explicit read, 9+ badge, snapshot filtered clear, concurrent arrival + undo, jump."""
        res = run_ux05_op("v02_filtered_clear_undo_and_jump", self.work_dir)
        self.assertEqual(res["badge_over_9"], "9+")
        self.assertEqual(res["unread_before_open"], res["unread_after_open"])
        self.assertEqual(res["cleared_count"], 6)
        self.assertLessEqual(res["clear_latency_ms"], 50.0)
        self.assertTrue(res["read_ws1_survived_clear"])
        self.assertTrue(res["ws2_survived_clear"])
        self.assertTrue(res["ongoing_survived"])
        self.assertTrue(res["action_req_survived"])
        self.assertEqual(res["restored_count"], 6)
        self.assertTrue(res["new_arrival_survived_undo"])
        self.assertIsNotNone(res["first_sel"])
        self.assertIsNotNone(res["next_sel"])
        self.assertNotEqual(res["first_sel"], res["next_sel"])

        # Cross-workspace jump restores workspace 2, slot 20, and doc cursor ref
        jump_ws2 = res["jump_ws2"]
        self.assertEqual(jump_ws2["outcome"], "focus_window")
        self.assertEqual(jump_ws2["workspace_id"], 2)
        self.assertEqual(jump_ws2["slot"], 20)
        self.assertIn("#cursor:", jump_ws2["doc_ref"])

        # Legacy no-source item provides explicit explanation rather than silent broken jump
        jump_legacy = res["jump_legacy"]
        self.assertEqual(jump_legacy["outcome"], "missing_source")
        self.assertTrue(len(jump_legacy["explanation"]) > 0)

        # Cleared watermark survives restart (zero replay)
        self.assertFalse(res["legacy_replayed_after_restart"])
        self.assertTrue(140 <= res["expand_ms_normal"] <= 200)
        self.assertLessEqual(res["expand_ms_reduced"], 80)

    def test_v03_acs_tasks_isolation_and_grants(self):
        """V-03 / AC-03: AutoGet & AutoMan identical local IDs, read-only default, lost-receipt requery, 0 cancel on clear."""
        res = run_ux05_op("v03_acs_tasks_isolation_and_grants", self.work_dir)
        self.assertEqual(res["distinct_task_count"], 2)
        self.assertNotEqual(res["get_nid"], res["man_nid"])
        # Reconciled with PLAN-119 Activity Island using identical TaskActivityIdentity
        self.assertEqual(res["island_task_count"], 2)
        # Out-of-order seq=1 did not regress progress from 45% to 10%
        self.assertEqual(res["get_progress_after_ooo"], 45)
        self.assertTrue(res["stale_instance_rejected"])
        self.assertEqual(res["cancel_without_grant"]["outcome"], "denied")
        self.assertEqual(res["cancel_without_grant"]["code"], "permission_denied")
        self.assertEqual(res["cancel_unconfirmed"]["outcome"], "confirmation_required")
        self.assertEqual(res["pause_lost_receipt"]["outcome"], "pending_requery")
        self.assertEqual(res["requery_invocations"], 1)
        # Clearing notification center NEVER invokes task cancel!
        self.assertEqual(res["cancels_after_clear"], 0)
        # Terminal notification emitted once only (duplicate replay produces 0 notifications)
        self.assertEqual(res["get_notifs_after_dup_terminal"], 0)

        # Verify real apps.manifest declares auto-get with strict_identity & consumer_credentials
        manifest = json.loads((REPO_ROOT / "apps.manifest").read_text(encoding="utf-8"))
        apps = {a["id"]: a for a in manifest.get("apps", [])}
        self.assertIn("auto-get", apps)
        self.assertTrue(apps["auto-get"]["daemon"].get("strict_identity", False))
        self.assertIn("013-todo", apps)
        self.assertIn("016-calendar", apps)
        self.assertIn("012-clock", apps)

    def test_v04_reminders_timezone_sleep_delete(self):
        """V-04 / AC-04: External scheduler consumption, pending honesty, tz/wakeup dedupe, snooze forward, 0 false triggers after delete."""
        res = run_ux05_op("v04_reminders_timezone_sleep_delete", self.work_dir)
        # Before scheduler delivery, Shell refuses to fabricate triggers
        self.assertTrue(res["pending_clock_rejected"])
        self.assertIsNotNone(res["clock_first"])
        self.assertIsNone(res["clock_dup"])
        self.assertIsNotNone(res["cal_first"])
        self.assertIsNotNone(res["todo_first"])
        self.assertEqual(res["snooze_fwd"]["provider_id"], "012-clock")
        self.assertEqual(res["snooze_fwd"]["intent"], "snooze")
        self.assertEqual(res["reschedule_fwd"]["provider_id"], "016-calendar")
        self.assertEqual(res["reschedule_fwd"]["intent"], "reschedule")
        # Deleted object produces ZERO false triggers
        self.assertIsNone(res["todo_after_delete"])
        # Restart preserves delivered_reminders watermark
        self.assertIsNone(res["clock_after_restart"])

    def test_v05_privacy_dnd_spoof_and_retention(self):
        """V-05 / AC-05: notes_enabled off, banner hover pause, DND summary, OTP/no_store redaction, lock/share redaction, spoof reject, retention cap + restart watermark."""
        res = run_ux05_op("v05_privacy_dnd_spoof_and_retention", self.work_dir)
        self.assertTrue(res["dropped_when_disabled"])
        self.assertFalse(res["dismissed_while_hovered"])
        self.assertTrue(res["dismissed_after_unhover"])
        self.assertTrue(res["history_kept_after_banner_dismiss"])
        self.assertFalse(res["banner_during_dnd"])
        self.assertIsNotNone(res["dnd_exit_summary"])
        self.assertFalse(res["otp_leaked_on_disk"])
        self.assertTrue(res["locked_all_redacted"])
        self.assertTrue(res["share_all_redacted"])
        self.assertTrue(res["spoof_system_rejected"])
        self.assertTrue(res["spoof_urgent_rejected"])
        self.assertGreaterEqual(res["security_audit_count"], 2)
        self.assertEqual(res["count_after_item_cap"], 5)
        self.assertEqual(res["age_pruned"], 5)
        self.assertEqual(res["count_after_age_cap"], 0)
        self.assertFalse(res["pruned_replayed_after_restart"])


if __name__ == "__main__":
    unittest.main()
