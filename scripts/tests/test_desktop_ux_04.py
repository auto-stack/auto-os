#!/usr/bin/env python3
"""PLAN-120 (UX-04) end-to-end tests: virtual desktops, window management,
tiling/snap, launcher search, 3-finger swipe gestures, interruptible motion,
and switch latency telemetry audit.

Requires prebuilt `UI_DESKTOP_BIN` (zero implicit builds inside tests).
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


def resolve_ui_desktop_bin() -> Path:
    env_bin = os.environ.get("UI_DESKTOP_BIN", "").strip()
    if not env_bin:
        raise FileNotFoundError(
            "UI_DESKTOP_BIN must point to a prebuilt debug ui-desktop binary"
        )
    p = Path(env_bin)
    if not p.is_file():
        raise FileNotFoundError(f"Prebuilt UI_DESKTOP_BIN not found: {p}")
    return p


def run_ux04(op: str, work_dir: Path) -> dict:
    bin_path = resolve_ui_desktop_bin()
    proc = subprocess.run(
        [str(bin_path), "--ux04-op", op, "--work-dir", str(work_dir)],
        capture_output=True,
        text=True,
        timeout=9.0,
        check=True,
    )
    return json.loads(proc.stdout)


def check_ux04_live_trace(log_text: str) -> dict:
    """Validate `[ux-motion]` & `[ux-state]` lines from a live shared-window run."""
    motion_events = []
    state_events = []
    for line in log_text.splitlines():
        m = re.search(r"\[ux-motion\]\s*(\{.*\})", line)
        if m:
            motion_events.append(json.loads(m.group(1)))
        s = re.search(r"\[ux-state\]\s*(\{.*\})", line)
        if s:
            state_events.append(json.loads(s.group(1)))
    if not motion_events:
        raise AssertionError("No [ux-motion] trace events observed")
    if not state_events:
        raise AssertionError("No [ux-state] trace events observed")
    prev_t = -1.0
    present_latencies = []
    key_ready_latencies = []
    for ev in motion_events:
        if "t_input_ms" in ev and "t_compose_ms" in ev:
            if ev["t_compose_ms"] < ev["t_input_ms"]:
                raise AssertionError(f"Out-of-order motion timestamps: {ev}")
            if ev["t_input_ms"] < prev_t:
                raise AssertionError(f"Non-monotonic t_input_ms: {ev} < {prev_t}")
            prev_t = ev["t_input_ms"]
        if ev.get("action") == "frame_present":
            if ev["t_present_ms"] < ev["t_input_ms"]:
                raise AssertionError(f"Out-of-order present timestamp: {ev}")
            present_latencies.append(round(ev["t_present_ms"] - ev["t_input_ms"], 3))
        if ev.get("action") == "target_key_ready":
            if ev["t_target_key_ready_ms"] < ev["t_input_ms"]:
                raise AssertionError(f"Out-of-order key_ready timestamp: {ev}")
            key_ready_latencies.append(round(ev["t_target_key_ready_ms"] - ev["t_input_ms"], 3))
    return {
        "motion_actions": [e.get("action") for e in motion_events],
        "max_ws_count": max((e.get("count", 1) for e in state_events), default=1),
        "visited_workspaces": sorted({e.get("ws", 1) for e in state_events}),
        "present_latencies_ms": present_latencies,
        "key_ready_latencies_ms": key_ready_latencies,
    }


class DesktopUx04Tests(unittest.TestCase):
    def test_v01_workspaces_lifecycle_duplicate_delete_restore_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = run_ux04("v01_workspaces_lifecycle", Path(tmp))
            self.assertTrue(d["last_blocked"])
            self.assertTrue(d["renamed"])
            self.assertTrue(d["dnd_set"])
            self.assertTrue(d["pins_set"])
            self.assertTrue(d["reordered"])
            self.assertEqual(d["dup_layout"], "master-stack")
            self.assertTrue(d["delete_cancel_ok"])
            self.assertEqual(d["migrated_slots"], [101, 102])
            self.assertEqual(d["approved_windows"], 1)
            self.assertEqual(d["private_excluded"], 1)
            self.assertFalse(d["private_leaked_on_disk"])
            self.assertTrue(d["priv_rejected"])
            self.assertTrue(d["fail_once"])
            self.assertTrue(d["retry_ok"])
            self.assertTrue(d["corrupt_recovered"])

    def test_v02_switcher_multidoc_stale_generation_and_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = run_ux04("v02_switcher_multidoc_guards", Path(tmp))
            self.assertEqual(d["preselect_slot"], 2)
            self.assertTrue(d["unsaved_marked"])
            self.assertTrue(d["thumb_fallback"])
            self.assertTrue(d["zero_preview_commits"])
            self.assertTrue(d["frozen_no_cut_in"])
            self.assertTrue(d["esc_cancelled"])
            self.assertTrue(d["mru_unchanged_after_esc"])
            self.assertTrue(d["unsaved_blocked"])
            self.assertTrue(d["unsaved_closed_on_confirm"])
            self.assertTrue(d["stale_rejected"])
            self.assertGreaterEqual(d["stale_confirm_rejects"], 1)
            self.assertTrue(d["visible_on_ws2"])
            self.assertTrue(d["single_jumps_back"])
            self.assertTrue(d["single_move_here"])
            self.assertTrue(d["multi_opens_new"])
            self.assertTrue(d["taskbar_minimizes_front"])
            self.assertTrue(d["taskbar_order_stable"])
            self.assertGreaterEqual(d["ime_cancel_count"], 1)

    def test_v03_launcher_tiling_snap_grab_restore_and_gestures(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = run_ux04("v03_launcher_tiling_gestures", Path(tmp))
            for k in (
                "zh_hit",
                "en_hit",
                "action_hit",
                "setting_hit",
                "zero_preserves_query",
                "multi_gate",
                "cold_started",
                "cold_coalesced",
                "retry_once",
                "retry_exhausted",
                "master_wider_than_stack",
                "snap_left_detected",
                "grab_dx_centered",
                "slow_cancelled",
                "over_threshold_committed",
                "flick_committed",
                "edge_damped",
            ):
                self.assertTrue(d[k], f"V-03 assertion failed: {k}")
            self.assertEqual(d["grid_count"], 4)
            self.assertEqual(d["snap_left_w"], 640.0)
            self.assertEqual(d["grab_restore_w"], 600.0)

    def test_v04_motion_degrade_and_switch_metrics_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = run_ux04("v04_switch_metrics_and_cull_compare", Path(tmp))
            self.assertTrue(90 <= d["win_switch_ms"] <= 120)
            self.assertTrue(180 <= d["ws_switch_ms"] <= 240)
            self.assertLessEqual(d["reduced_motion_ms"], 80)
            self.assertTrue(d["stale_anim_ignored"])
            self.assertTrue(d["latest_anim_completed"])
            self.assertTrue(d["degrade_ladder_ok"])
            self.assertTrue(d["out_of_order_detected"])
            self.assertTrue(d["missing_sample_detected"])
            vs = d["validator_summary"]
            self.assertEqual(vs["count"], 200)
            self.assertAlmostEqual(vs["input_to_visible_p95_ms"], 10.0, places=3)
            self.assertAlmostEqual(vs["confirm_to_key_ready_p95_ms"], 18.0, places=3)
            self.assertTrue(vs["ac04_warm_60hz_pass"])

    def test_trace_oracle_sensitivity(self):
        good = (
            '[ux-motion] {"action":"workspace_switch","tid":1,"from_ws":1,"to_ws":2,"t_input_ms":10.0,"t_compose_ms":11.5}\n'
            '[ux-state] {"ws":2,"count":2,"focus":null}\n'
        )
        res = check_ux04_live_trace(good)
        self.assertEqual(res["visited_workspaces"], [2])
        # Out-of-order timestamps MUST fail the trace oracle
        bad = (
            '[ux-motion] {"action":"workspace_switch","tid":1,"from_ws":1,"to_ws":2,"t_input_ms":15.0,"t_compose_ms":12.0}\n'
            '[ux-state] {"ws":2,"count":2,"focus":null}\n'
        )
        with self.assertRaises(AssertionError):
            check_ux04_live_trace(bad)


if __name__ == "__main__":
    unittest.main()
