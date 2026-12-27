"""PLAN-119 (UX-03): Live interactive desktop widgets, Activity Island
arbitration/privacy, shared business state, and generation-safe lifecycle tests.

Requires a prebuilt `ui-desktop` binary (set `UI_DESKTOP_BIN` or place under
`target/debug/ui-desktop`); never performs implicit compilation inside tests.
"""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


def resolve_ui_desktop_bin() -> Path:
    env_bin = os.environ.get("UI_DESKTOP_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    target_dir = os.environ.get("CARGO_TARGET_DIR")
    candidates = []
    if target_dir:
        candidates.append(Path(target_dir) / "debug" / "ui-desktop")
        candidates.append(Path(target_dir) / "debug" / "ui-desktop.exe")
    candidates.extend([
        ROOT / "target" / "debug" / "ui-desktop",
        ROOT / "target" / "debug" / "ui-desktop.exe",
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        "Prebuilt ui-desktop binary not found; set UI_DESKTOP_BIN or CARGO_TARGET_DIR"
    )


def run_ux03(op: str, work_dir: Path, extra_args=()) -> dict:
    exe = resolve_ui_desktop_bin()
    cmd = [
        str(exe),
        "--ux03-op",
        op,
        "--work-dir",
        str(work_dir),
        "--repo-root",
        str(ROOT),
        *extra_args,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
    if res.returncode != 0:
        raise AssertionError(
            f"ui-desktop --ux03-op {op} failed rc={res.returncode}\n"
            f"stdout={res.stdout}\nstderr={res.stderr}"
        )
    lines = [ln for ln in res.stdout.splitlines() if ln.strip().startswith("{")]
    if not lines:
        raise AssertionError(f"no JSON line from --ux03-op {op}: {res.stdout!r}")
    return json.loads(lines[-1])


def check_widget_and_island_trace(lines, *, require_widget_actions=(), require_island_actions=()):
    """Validate `[ux-widget]` and `[ux-island]` traces under AUTO_OS_UX_TRACE=1."""
    w_seen = []
    i_seen = []
    for line in lines:
        mw = re.search(r"\[ux-widget\]\s*(\{.*\})", line)
        if mw:
            rec = json.loads(mw.group(1))
            if rec.get("music_instances", 1) != 1:
                raise AssertionError(f"duplicate music playback instance: {rec}")
            w_seen.append(rec["action"])
        mi = re.search(r"\[ux-island\]\s*(\{.*\})", line)
        if mi:
            rec = json.loads(mi.group(1))
            if rec.get("anim_ms", 0) > 200:
                raise AssertionError(f"island anim_ms out of contract: {rec}")
            i_seen.append(rec["action"])
    for req in require_widget_actions:
        if req not in w_seen:
            raise AssertionError(f"missing required widget action {req!r} in {w_seen}")
    for req in require_island_actions:
        if req not in i_seen:
            raise AssertionError(f"missing required island action {req!r} in {i_seen}")
    return w_seen, i_seen


class DesktopUx03Tests(unittest.TestCase):
    def test_t01_mini_view_source_validation_and_counterexamples(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux03("probe_mini_views", Path(tmp))
            self.assertEqual(data["validated_count"], 4)
            ids = {d["app_id"]: d["span_w"] for d in data["validated"]}
            self.assertEqual(ids["012-clock"], 3)
            self.assertEqual(ids["013-todo"], 3)
            self.assertEqual(ids["020-music-player"], 2)
            self.assertEqual(ids["025-sys-monitor"], 2)
            self.assertTrue(data["unreg_rejected"])
            self.assertTrue(data["fake_rejected"])
            self.assertTrue(data["version_mismatch_rejected"])
            self.assertTrue(data["backend_down_rejected"])

    def test_v01_four_live_sources_update_from_real_origins(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux03("v01_live_sources", Path(tmp))
            self.assertTrue(data["clock_rolled"])
            self.assertEqual(data["clock_before"]["time_hm"], "23:59")
            self.assertEqual(data["clock_after"]["time_hm"], "00:00")
            self.assertNotEqual(data["clock_before"]["date"], data["clock_after"]["date"])
            self.assertEqual(data["monitor_procfs_source"], "procfs")
            self.assertGreaterEqual(data["monitor_procfs_rev"], 1)
            self.assertEqual(data["monitor_trend_tail"], [12, 82])
            self.assertTrue(data["todo_applied"])
            self.assertTrue(data["todo_disk_wi1_done"])
            self.assertTrue(data["music_play_applied"])
            self.assertEqual(data["music_pos_s"], 15)
            self.assertEqual(data["music_instances"], 1)

    def test_v02_shared_state_idempotency_and_three_surface_music_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux03("v02_shared_state", Path(tmp))
            self.assertTrue(data["todo_first_applied"])
            self.assertTrue(data["todo_dup_noop"])
            self.assertTrue(data["todo_stale_rejected"])
            self.assertTrue(data["todo_readonly_rejected"])
            self.assertEqual(data["todo_write_count"], 1)
            self.assertEqual(data["todo_queried_rev"], data["todo_reopened_rev"])
            self.assertTrue(data["todo_reopened_done"])
            self.assertTrue(data["music_paused_from_island"])
            self.assertTrue(data["promote1_windowless"])
            self.assertTrue(data["concurrent_coalesced"])
            self.assertTrue(data["existing_focused"])
            self.assertTrue(data["promote2_windowless"])
            self.assertTrue(data["music_alive_after_close"])
            self.assertTrue(data["music_pos_consistent"])
            self.assertTrue(data["music_track_consistent"])
            self.assertEqual(data["music_instances"], 1)

    def test_v03_activity_island_arbitration_freeze_privacy_and_latency(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux03("v03_island_privacy", Path(tmp))
            self.assertEqual(data["initial_active"], "activity:music")
            self.assertEqual(data["initial_overflow"], 1)
            self.assertTrue(data["frozen_active_unchanged"])
            self.assertEqual(data["frozen_overflow"], 2)
            self.assertTrue(data["keyboard_cycled"])
            self.assertEqual(data["focus_restored_slot"], 12)
            self.assertTrue(data["after_dismiss_timer_won"])
            self.assertTrue(data["share_redacted"])
            self.assertTrue(data["lockscreen_redacted"])
            self.assertTrue(data["fullscreen_tray_folded"])
            self.assertGreaterEqual(data["normal_anim_ms"], 140)
            self.assertLessEqual(data["normal_anim_ms"], 200)
            self.assertLessEqual(data["reduced_anim_ms"], 80)
            self.assertTrue(data["copy_ok"])
            self.assertTrue(data["copy_full_guide"])
            self.assertLessEqual(data["action_p95_ms"], 50.0)

    def test_v04_occlusion_workspace_theme_flip_and_ten_round_churn(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux03("v04_visibility_churn", Path(tmp))
            self.assertEqual(data["occluded_redraw_delta"], 0)
            self.assertEqual(data["music_pos_after_60s_occluded"], 60)
            self.assertEqual(data["music_pos_after_120s_total"], 120)
            self.assertEqual(data["hidden_subs_count"], 0)
            self.assertTrue(data["reshow_dirty"])
            self.assertTrue(data["reshow_rev_fresh"])
            self.assertGreaterEqual(data["stale_callbacks_rejected"], 20)
            self.assertEqual(data["exclusive_surfaces_after_unmount"], 0)
            self.assertEqual(data["active_subs_after_unmount"], 0)

    def test_trace_oracle_sensitivity(self):
        good = [
            '[ux-widget] {"action":"action:toggle_done:Applied","app":"013-todo","ws":1,"music_instances":1}',
            '[ux-island] {"action":"island_expand","ws":1,"anim_ms":170}',
        ]
        w, i = check_widget_and_island_trace(
            good,
            require_widget_actions=("action:toggle_done:Applied",),
            require_island_actions=("island_expand",),
        )
        self.assertEqual(w, ["action:toggle_done:Applied"])
        self.assertEqual(i, ["island_expand"])

        bad_dup = [
            '[ux-widget] {"action":"action:play:Applied","app":"020-music-player","ws":1,"music_instances":2}'
        ]
        with self.assertRaises(AssertionError):
            check_widget_and_island_trace(bad_dup)


if __name__ == "__main__":
    unittest.main()
