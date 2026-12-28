#!/usr/bin/env python3
"""PLAN-123 (UX-07) Automated Verification Suite (V-01 .. V-05 + real AUTO_SHELL_PACK refusal).

Uses pre-built debug binaries (`UI_DESKTOP_BIN`, `AUTO_UI_TOOL_BIN`) with zero implicit
compilation inside tests and isolated temporary work dirs.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def resolve_ui_desktop() -> Path:
    env_bin = os.environ.get("UI_DESKTOP_BIN")
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)
    cand = ROOT / "target" / "debug" / "ui-desktop"
    if cand.is_file():
        return cand
    raise RuntimeError("UI_DESKTOP_BIN not set and target/debug/ui-desktop not found")


def resolve_auto_ui_tool() -> Path | None:
    env_bin = os.environ.get("AUTO_UI_TOOL_BIN")
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)
    ui_desk = resolve_ui_desktop()
    sib = ui_desk.parent / "auto-ui-tool"
    return sib if sib.is_file() else None


def run_ux07(op: str, work_dir: Path) -> dict:
    bin_path = resolve_ui_desktop()
    out = subprocess.check_output(
        [str(bin_path), "--ux07-op", op, "--work-dir", str(work_dir)],
        text=True,
        timeout=10,
    )
    return json.loads(out.strip())


class TestDesktopUx07Variants(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ux07_test_")
        self.work_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_v01_builtin_variants_work_area_and_stale_artifact_gate(self):
        """V-01 / AC-01: Two checked built-in Auto variants, work-area insets, and stale drift refusal."""
        res = run_ux07("v01_builtin_variants_and_freshness", self.work_dir)
        ids = [b["id"] for b in res["builtins"]]
        self.assertEqual(ids, ["bottom_dock_bar", "split_top_bar_dock"])
        self.assertTrue(res["builtins"][0]["immutable_safe"])
        self.assertTrue(res["builtins"][1]["split_bottom_dock"])
        self.assertEqual(res["work_area_bottom"]["top_inset"], 0.0)
        self.assertEqual(res["work_area_split"]["top_inset"], 52.0)
        self.assertEqual(res["work_area_split"]["bottom_inset"], 64.0)
        self.assertFalse(res["stale_admitted"])
        self.assertIn("stale_generated_artifact", res["stale_codes"])
        self.assertTrue(res["fresh_admitted"])

        # Checked manifest files exist in auto-os/shell/variants/
        for name in ("bottom-dock-bar", "split-top-bar-dock"):
            m_path = ROOT / "shell" / "variants" / name / "variant.json"
            self.assertTrue(m_path.is_file(), f"missing {m_path}")
            m = json.loads(m_path.read_text(encoding="utf-8"))
            self.assertEqual(m["contract_version"], 1)

    def test_v02_admission_diagnostics_and_real_auto_shell_pack_refusal(self):
        """V-02 / AC-02: Valid Auto variant admitted; invalid syntax/type/version/asset/occlusion/VM rejected."""
        res = run_ux07("v02_admission_and_diagnostics", self.work_dir)
        self.assertTrue(res["good_admitted"])
        self.assertTrue(res["tampered_digest_changed"])
        self.assertFalse(res["bad_admitted"])
        codes = {d["code"] for d in res["bad_diagnostics"]}
        for expected in (
            "ace.ui/vm-retired",
            "contract_version_mismatch",
            "asset_missing",
            "recovery_shortcut_conflict",
            "geometry_out_of_bounds",
            "reserved_zone_occluded",
            "forbidden_fs",
            "forbidden_net",
            "forbidden_raw_bus",
            "type_mismatch",
            "syntax_unclosed_brace",
        ):
            self.assertIn(expected, codes, f"missing diagnostic {expected} in {codes}")
        for d in res["bad_diagnostics"]:
            self.assertTrue(d["file"])
            self.assertGreaterEqual(d["line"], 1)

        # Real auto-ui-tool refuses AUTO_SHELL_PACK interpreted entry!
        tool = resolve_auto_ui_tool()
        if tool is not None:
            env = os.environ.copy()
            env["AUTO_SHELL_PACK"] = str(ROOT / "shell")
            proc = subprocess.run(
                [str(tool), "--internal-desktop-shell", "--autodesk-broker=/tmp/nonexistent.pipe"],
                env=env,
                capture_output=True,
                text=True,
                timeout=8,
            )
            self.assertNotEqual(proc.returncode, 0)
            combined = (proc.stdout + proc.stderr).lower()
            self.assertIn("vm-retired", combined)

    def test_v03_isolated_child_preview_budget_revocation_and_zero_orphans(self):
        """V-03 / AC-03: Real stripped child-process preview, zero real calls, revocation, budget & extension isolation."""
        res = run_ux07("v03_isolated_preview_budget_and_revocation", self.work_dir)
        child = res["child_receipt"]
        self.assertTrue(child["isolated"])
        self.assertTrue(child["admitted"])
        self.assertEqual(child["real_service_calls"], 0)
        self.assertGreaterEqual(child["sensitive_reads_blocked"], 1)
        # Verify child PID is completely gone (zero orphan process!)
        child_pid = child["pid"]
        self.assertFalse(Path(f"/proc/{child_pid}").exists(), f"orphan preview pid {child_pid}")

        self.assertTrue(res["within_budget_ok"])
        self.assertTrue(res["boundary_budget_ok"])
        self.assertEqual(res["simulated_action"]["outcome"], "simulated")
        self.assertTrue(res["undeclared_perm_denied"])
        self.assertEqual(res["stale_after_revoke"]["outcome"], "stale_generation_dropped")
        self.assertEqual(res["denied_after_revoke"]["outcome"], "permission_denied")
        self.assertEqual(res["extension_isolated"]["outcome"], "extension_isolated")
        self.assertEqual(res["over_budget_outcome"]["outcome"], "budget_exceeded")
        self.assertTrue(res["terminated_by_budget"])
        self.assertEqual(res["real_service_calls"], 0)

    def test_v04_trial_confirm_timeout_disk_full_powercut_and_restart(self):
        """V-04 / AC-04: Tamper refusal, 15s timeout revert, disk-full rollback, confirmed restart & power-cut revert."""
        res = run_ux07("v04_trial_confirm_timeout_powercut_and_restart", self.work_dir)
        self.assertEqual(res["tamper_err"], "digest_mismatch_after_preview")
        self.assertTrue(res["timed_out"])
        self.assertEqual(res["after_timeout"], "bottom_dock_bar")
        self.assertEqual(res["disk_full_err"], "disk_full_write_failed")
        self.assertEqual(res["after_disk_full"], "bottom_dock_bar")
        self.assertEqual(res["after_restart_confirmed"], "split_top_bar_dock")
        self.assertEqual(res["after_powercut"], "split_top_bar_dock")

    def test_v05_crash_loop_quarantine_safe_mode_and_hotkey_recovery(self):
        """V-05 / AC-05: 3-crash quarantine, zero retry loop on reboot, dual-corrupt & recovery hotkey safe mode."""
        res = run_ux07("v05_crash_loop_safe_mode_and_recovery", self.work_dir)
        self.assertEqual(res["crash_safe_steps"], [False, False, True])
        self.assertEqual(res["rebooted_active"], "bottom_dock_bar")
        self.assertTrue(res["rebooted_safe_mode"])
        self.assertTrue(res["rebooted_custom_disabled"])
        self.assertEqual(res["quarantined_retry_err"], "variant_quarantined")
        self.assertTrue(res["dual_corrupt_safe_mode"])
        self.assertEqual(res["hotkey_recovery_active"], "bottom_dock_bar")
        self.assertTrue(res["hotkey_recovery_safe_mode"])


if __name__ == "__main__":
    unittest.main()
