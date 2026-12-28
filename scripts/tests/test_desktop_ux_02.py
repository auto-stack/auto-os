"""PLAN-118 (UX-02): Unified desktop grid geometry, edit transactions,
app/folder showcases, read-only Explorer directory proxy, legacy migration
dry-run, atomic persistence & cross-process concurrency verification.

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


def run_ux02(op: str, work_dir: Path, extra_args=()) -> dict:
    exe = resolve_ui_desktop_bin()
    cmd = [
        str(exe),
        "--ux02-op",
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
            f"ui-desktop --ux02-op {op} failed rc={res.returncode}\n"
            f"stdout={res.stdout}\nstderr={res.stderr}"
        )
    lines = [ln for ln in res.stdout.splitlines() if ln.strip().startswith("{")]
    if not lines:
        raise AssertionError(f"no JSON line from --ux02-op {op}: {res.stdout!r}")
    return json.loads(lines[-1])


def check_layout_trace(lines, *, require_actions=()):
    """Validate `[ux-layout]` trace lines emitted under AUTO_OS_UX_TRACE=1."""
    seen = []
    last_rev = 0
    for line in lines:
        m = re.search(r"\[ux-layout\]\s*(\{.*\})", line)
        if not m:
            continue
        rec = json.loads(m.group(1))
        rev = rec["revision"]
        if rev < last_rev:
            raise AssertionError(f"revision regressed: {rev} < {last_rev}")
        last_rev = rev
        if rec["action"] == "edit_freeze_activate" and not rec["editing"]:
            raise AssertionError("edit_freeze_activate outside edit mode")
        if rec["editing"] and rec["action"] == "business_launched":
            raise AssertionError("business app launched while edit mode frozen")
        seen.append(rec["action"])
    for req in require_actions:
        if req not in seen:
            raise AssertionError(f"missing required layout action {req!r} in {seen}")
    return seen


class DesktopUx02Tests(unittest.TestCase):
    def test_t01_explorer_seam_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux02("seam_probe", Path(tmp))
            self.assertTrue(data["app_at_exists"])
            self.assertTrue(data["file_icon_exists"])
            self.assertTrue(data["fs_util_exists"])
            self.assertFalse(data["seam_a_named_view_box"])
            self.assertTrue(data["seam_b_shared_components_and_ro_proxy"])
            self.assertEqual(data["selected_seam"], "seam_b")

    def test_v01_unified_grid_spans_shared_rounding_and_zero_collapse(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux02("v01_geometry", Path(tmp))
            self.assertGreaterEqual(data["cols"], 16)
            self.assertGreaterEqual(data["rows"], 10)
            spans = data["spans"]
            self.assertEqual(spans["1x1"], [80.0, 72.0])
            self.assertEqual(spans["4x4"], [344.0, 312.0])
            self.assertEqual(spans["8x3"], [696.0, 232.0])
            self.assertEqual(spans["4x2"], [344.0, 152.0])
            self.assertEqual(spans["8x4"], [696.0, 312.0])
            self.assertEqual(spans["3x2"], [256.0, 152.0])
            self.assertEqual(len(data["scale_checks"]), 4)
            for sc in data["scale_checks"]:
                self.assertTrue(sc["corners_ok"], sc)
                self.assertTrue(sc["gap_empty"], sc)
                self.assertTrue(sc["no_overlap"], sc)
                self.assertGreater(sc["gap_px_sc_4x4"], 0, sc)
                self.assertGreater(sc["gap_px_4x4_8x3"], 0, sc)
            self.assertEqual(data["zero_cols"], 0)
            self.assertEqual(data["zero_rows"], 0)
            self.assertEqual(data["collapsed_visible"], 0)
            self.assertEqual(data["collapsed_staged"], 5)
            self.assertGreater(data["narrow_staged"], 0)
            self.assertTrue(data["restored_exact"])

    def test_v02_edit_threshold_locking_undo_redo_keyboard_and_p95_latency(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux02("v02_edit_and_perf", Path(tmp))
            self.assertFalse(data["move_5px_picked"])
            self.assertTrue(data["move_6px_picked"])
            self.assertFalse(data["business_allowed_in_edit"])
            self.assertTrue(data["locked_rejected"])
            self.assertTrue(data["multi_conflict_rejected"])
            self.assertFalse(data["drag_5_active"])
            self.assertTrue(data["drag_6_active"])
            self.assertTrue(data["esc_cancelled_gesture"])
            self.assertTrue(data["esc_discarded_session"])
            self.assertTrue(data["cancel_finished_none"])
            self.assertEqual(data["after_undo_row"], 0)
            self.assertEqual(data["after_redo_row"], 1)
            self.assertEqual(data["resized_w"], 5)
            self.assertEqual(data["saved_revision"], 2)
            self.assertEqual(data["reloaded_revision"], 2)
            self.assertEqual(data["reloaded_shortcut_a_row"], 1)
            self.assertLessEqual(data["drag_feedback_p95_ms"], 50.0)

    def test_v03_folder_showcase_readonly_desktop_reject_unmount_revoke_and_dissolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux02("v03_folder_showcase", Path(tmp))
            self.assertTrue(data["desktop_rejected"])
            self.assertTrue(data["traversal_rejected"])
            self.assertTrue(data["entry_escape_rejected"])
            self.assertIn("report.txt", data["active_entries"])
            self.assertIn("nested/report.txt", data["active_entries"])
            self.assertIn("thumb.png", data["active_entries"])
            self.assertEqual(data["active_thumbnails"], 1)
            self.assertEqual(data["unmounted_status"], "disconnected")
            self.assertEqual(data["unmounted_entries"], 0)
            self.assertEqual(data["unmounted_thumbnails"], 0)
            self.assertEqual(data["remounted_status"], "active")
            self.assertEqual(data["revoked_status"], "revoked")
            self.assertEqual(data["revoked_entries"], 0)
            self.assertEqual(data["revoked_thumbnails"], 0)
            self.assertEqual(data["restored_status"], "active")
            self.assertEqual(data["restored_entries"], len(data["active_entries"]))
            self.assertEqual(data["dissolve_preview_placed"], 4)
            self.assertEqual(data["dissolve_committed_placed"], 4)
            self.assertEqual(data["dissolve_committed_staged"], 0)
            self.assertTrue(data["files_unchanged"])

    def test_v04_legacy_migration_idempotency_wallpaper_isolation_and_spans(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = run_ux02("v04_migration", Path(tmp))
            self.assertGreater(data["preview_items"], 0)
            self.assertTrue(data["first_committed"])
            self.assertFalse(data["second_committed"])
            self.assertEqual(data["migration_count"], 1)
            self.assertEqual(data["dock_pinned"], ["015-notes", "011-calculator"])
            self.assertTrue(data["hidden_excluded"])
            self.assertTrue(data["kanban_migrated"])
            self.assertTrue(data["missing_app_placeholder"])
            self.assertEqual(data["span_clock"], 3)
            self.assertEqual(data["span_todo_from_1"], 2)
            self.assertEqual(data["span_monitor_from_2"], 2)
            self.assertEqual(data["span_invalid_fallback"], 2)
            self.assertEqual(data["empty_enabled_widget_count"], 0)
            self.assertEqual(data["missing_enabled_widget_count"], 4)
            self.assertEqual(data["default_notes_pos"], [3, 1])
            self.assertEqual(data["wp_a_notes_pos_after_edit"], [7, 2])
            self.assertEqual(data["wp_b_notes_pos_preserved"], [1, 3])

    def test_v05_atomic_persistence_conflict_powercut_readonly_recovery_and_cross_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            data = run_ux02("v05_persistence", work)
            self.assertEqual(data["disjoint_merge_rev"], 3)
            self.assertEqual(data["disjoint_k1_col"], 3)
            self.assertEqual(data["disjoint_k2_col"], 4)
            self.assertTrue(data["conflict_rejected"])
            self.assertTrue(data["power_cut_rejected"])
            self.assertTrue(data["power_cut_bytes_exact"])
            self.assertTrue(data["readonly_rejected"])
            self.assertTrue(data["recovered_from_bak"])
            self.assertEqual(data["recovered_rev"], 3)
            self.assertTrue(data["corrupt_bak_exists"])
            self.assertTrue(data["fallback_legacy"])

            # True cross-process parallel writes to disjoint workspace sheets.
            seed_file = work / "xproc-layout.json"
            seed_doc = {
                "schema_version": 2,
                "revision": 1,
                "migrated_from_legacy": True,
                "migration_count": 1,
                "keep_legacy_order_used": False,
                "single_click_open": False,
                "wallpaper_slots": {"dark": "", "light": "", "active": "", "dark_theme": True},
                "dock_pinned": [],
                "hidden_ids": [],
                "objects": {},
                "sheets": {
                    "u|ws:1|out:main|default": {
                        "key": "u|ws:1|out:main|default",
                        "placements": [
                            {"object_id": "shortcut:a", "col": 0, "row": 0, "w": 1, "h": 1, "locked": False, "collapsed": False}
                        ],
                    },
                    "u|ws:2|out:main|default": {
                        "key": "u|ws:2|out:main|default",
                        "placements": [
                            {"object_id": "shortcut:b", "col": 0, "row": 0, "w": 1, "h": 1, "locked": False, "collapsed": False}
                        ],
                    },
                },
                "folder_grants": {},
            }
            seed_file.write_text(json.dumps(seed_doc), encoding="utf-8")
            exe = str(resolve_ui_desktop_bin())
            p1 = subprocess.Popen(
                [exe, "--ux02-op", "concurrent_worker", "--layout-file", str(seed_file), "--ws", "1", "--col", "5"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            p2 = subprocess.Popen(
                [exe, "--ux02-op", "concurrent_worker", "--layout-file", str(seed_file), "--ws", "2", "--col", "6"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            out1, err1 = p1.communicate(timeout=8)
            out2, err2 = p2.communicate(timeout=8)
            self.assertEqual(p1.returncode, 0, f"p1 failed: {out1}\n{err1}")
            self.assertEqual(p2.returncode, 0, f"p2 failed: {out2}\n{err2}")
            final = json.loads(seed_file.read_text(encoding="utf-8"))
            self.assertEqual(final["revision"], 3)
            self.assertEqual(final["sheets"]["u|ws:1|out:main|default"]["placements"][0]["col"], 5)
            self.assertEqual(final["sheets"]["u|ws:2|out:main|default"]["placements"][0]["col"], 6)

    def test_layout_trace_oracle_sensitivity(self):
        good = [
            '[ux-layout] {"action":"edit_enter","ws":1,"wallpaper_key":"default","cols":12,"rows":8,"editing":true,"revision":1,"visible":3,"staged":0,"suppressed_business_clicks":0}',
            '[ux-layout] {"action":"edit_freeze_activate","ws":1,"wallpaper_key":"default","cols":12,"rows":8,"editing":true,"revision":1,"visible":3,"staged":0,"suppressed_business_clicks":1}',
            '[ux-layout] {"action":"edit_commit","ws":1,"wallpaper_key":"default","cols":12,"rows":8,"editing":false,"revision":2,"visible":3,"staged":0,"suppressed_business_clicks":0}',
        ]
        self.assertEqual(
            check_layout_trace(good, require_actions=("edit_enter", "edit_freeze_activate", "edit_commit")),
            ["edit_enter", "edit_freeze_activate", "edit_commit"],
        )
        bad_leak = [
            '[ux-layout] {"action":"business_launched","ws":1,"wallpaper_key":"default","cols":12,"rows":8,"editing":true,"revision":1,"visible":3,"staged":0,"suppressed_business_clicks":0}',
        ]
        with self.assertRaises(AssertionError):
            check_layout_trace(bad_leak)
        bad_rev = [
            '[ux-layout] {"action":"edit_commit","ws":1,"wallpaper_key":"default","cols":12,"rows":8,"editing":false,"revision":2,"visible":3,"staged":0,"suppressed_business_clicks":0}',
            '[ux-layout] {"action":"edit_commit","ws":1,"wallpaper_key":"default","cols":12,"rows":8,"editing":false,"revision":1,"visible":3,"staged":0,"suppressed_business_clicks":0}',
        ]
        with self.assertRaises(AssertionError):
            check_layout_trace(bad_rev)


if __name__ == "__main__":
    unittest.main()
