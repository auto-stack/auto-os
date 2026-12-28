#!/usr/bin/env python3
"""PLAN-122 (UX-06) Automated Verification Suite: System Tray, Device Controls, IME & Session Policy.

Covers V-01..V-05 / AC-01..AC-05 against the real compiled `ui-desktop` binary (`--ux06-op`)
plus real local Spark Linux host device probes (`nmcli`, `wpctl`, `/sys/class/power_supply`, `fcitx5-remote`).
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


def run_ux06_op(op: str, work_dir: Path) -> dict:
    bin_path = resolve_ui_desktop_bin()
    proc = subprocess.run(
        [str(bin_path), "--ux06-op", op, "--work-dir", str(work_dir)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"--ux06-op {op} failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(proc.stdout.strip().splitlines()[-1])


class TestDesktopUx06TraySession(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="ux06_test_")
        self.work_dir = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_v01_tray_ownership_dedup_and_narrow(self):
        """V-01 / AC-01: Capability ownership matrix, battery hide when absent, narrow collapse, service down, host-only exit."""
        res = run_ux06_op("v01_tray_ownership_dedup_and_narrow", self.work_dir)
        self.assertTrue(res["tray_dedup_active"])
        self.assertEqual(res["pinned_count"], 4)
        self.assertEqual(res["overflow_count"], 1)
        self.assertEqual(res["narrow_summary"], "≡")
        if not res["has_battery"]:
            self.assertEqual(res["battery_ownership"], "unavailable")
        self.assertEqual(res["net_after_down"], "unavailable")
        self.assertEqual(res["fake_receipt"]["outcome"], "service_unavailable")
        self.assertEqual(res["exit_check"]["exit_scope"], "autoos_host_only")
        self.assertIn("os-config:", res["settings_deep_link"])

        # Static check that shell/shell.at wires real tray entries & clickable clock
        shell_src = (REPO_ROOT / "shell" / "shell.at").read_text(encoding="utf-8")
        self.assertIn("tray_toggle", shell_src)
        self.assertIn("tray_input_cycle", shell_src)
        self.assertIn("tray_clock_toggle", shell_src)

    def test_v02_ime_edge_focus_disconnect_password(self):
        """V-02 / AC-02: IME schemes, DPI edge flip, commit once, focus cancel, password zero leak, disconnect no-replay."""
        res = run_ux06_op("v02_ime_edge_focus_disconnect_password", self.work_dir)
        self.assertEqual(res["scheme_zh"], "拼")
        self.assertEqual(res["composing"]["outcome"], "composing")
        self.assertTrue(res["cand_rect"]["flipped_above"])
        self.assertTrue(res["cand_rect"]["flipped_left"])
        self.assertLessEqual(res["cand_rect"]["x"] + res["cand_rect"]["w"], 1280.0)
        self.assertLessEqual(res["cand_rect"]["y"] + res["cand_rect"]["h"], 800.0)
        self.assertEqual(res["commit_num"]["outcome"], "committed")
        self.assertEqual(res["commit_num"]["text"], "你好")
        self.assertGreaterEqual(res["cancelled_on_focus"], 1)
        self.assertEqual(res["preedit_after_focus"], "")
        self.assertEqual(res["pwd_outcome"]["outcome"], "password_bypass")
        self.assertFalse(res["pwd_leaked_to_history"])
        self.assertEqual(res["disc_pass"]["outcome"], "pass_through")
        self.assertEqual(res["replay_dropped"]["outcome"], "dropped_unknown_consumed")

    def test_v03_devices_unplug_stale_display_inhibitor(self):
        """V-03 / AC-03: Network states, stale receipt drop, headphone unplug mute, privacy stop, USB eject, display auto-revert, sleep inhibitor."""
        res = run_ux06_op("v03_devices_unplug_stale_display_inhibitor", self.work_dir)
        self.assertEqual(res["r_portal"]["outcome"], "applied")
        self.assertEqual(res["r_online"]["outcome"], "applied")
        self.assertEqual(res["r_stale"]["outcome"], "stale_receipt_dropped")
        self.assertEqual(res["final_net_state"], "online")
        self.assertTrue(res["credential_prompt_trusted_only"])
        self.assertTrue(res["auto_muted_on_unplug"])
        self.assertTrue(res["audio_muted"])
        self.assertEqual(res["privacy_active_before"], 1)
        self.assertEqual(res["privacy_stopped"], 1)
        self.assertTrue(res["eject_busy_err"])
        self.assertTrue(res["eject_idle_ok"])
        self.assertTrue(res["display_reverted"])
        self.assertEqual(res["scale_after_revert"], res["orig_scale"])
        self.assertTrue(res["sleep_blocked"])
        self.assertEqual(res["wakeup_reenum_count"], 1)

    def test_v04_staged_session_gate(self):
        """V-04 / AC-04: Design 04 §4 staged gate strictly blocks Stage N+1; nested never signs off isolated seat."""
        res = run_ux06_op("v04_staged_session_gate", self.work_dir)
        self.assertTrue(res["s2_before_s1_blocked"])
        self.assertTrue(res["s2_after_s1_eligible"])
        self.assertTrue(res["s3_blocked_by_s2"])
        self.assertFalse(res["standalone_allowed_with_only_nested"])

    def test_v05_onboarding_power_and_recovery(self):
        """V-05 / AC-05: New vs existing onboarding, unsaved doc shutdown block, lockscreen crash stays locked + COSMIC fallback."""
        res = run_ux06_op("v05_onboarding_power_and_recovery", self.work_dir)
        self.assertTrue(res["new_user"]["run_first_boot_wizard"])
        self.assertFalse(res["existing_user"]["run_first_boot_wizard"])
        self.assertTrue(res["existing_user"]["preserve_theme_and_wallpaper"])
        self.assertTrue(res["existing_user"]["preserve_input_config"])
        self.assertFalse(res["standalone_power_blocked"]["allowed_immediately"])
        self.assertTrue(res["lock_crash_recovery"]["desktop_remained_locked"])
        self.assertIn("cosmic", res["lock_crash_recovery"]["fallback_target"])
        self.assertTrue(res["boot_fail_recovery"]["user_data_preserved"])

    def test_real_host_probe_honesty(self):
        """Real local Linux environment probe returns honest non-fabricated readback."""
        res = run_ux06_op("probe_host_env", self.work_dir)
        self.assertIn("probe", res)
        self.assertIn("capabilities", res)
        self.assertIn("network", res["capabilities"])
        self.assertIn("audio", res["capabilities"])
        self.assertIn("battery", res["capabilities"])


if __name__ == "__main__":
    unittest.main()
