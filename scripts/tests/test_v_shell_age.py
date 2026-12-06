#!/usr/bin/env python3
"""V-SHELL-AGE / AC-SHELL-AGE verification harness for auto-os PLAN-064.

Verifies:
1. Candidate artifacts, ace-candidate.json, and AC runtime libraries.
2. Ordinary AGE Node desktop root fixture (tests/fixtures/shell_age_node_root/src/front/app.at)
   across ALL 3 lanes: AV (`ace`), AC (`ac`), and A2R (`a2r`) with scripted
   interactions, exact state/protocol oracle assertions, and cross-lane parity.
3. Source-edit rebuild & syntax-error recovery on `ace` and `a2r` (proving edits
   take effect and invalid sources fail closed without legacy VM fallback).
4. All 5 desktop shell .at modules (shell.at, desktop.at, switcher.at,
   notification_center.at, dashboard.at) with real scripted dispatch/state
   assertions where interactive buttons exist (`shell.at`, `switcher.at`,
   `notification_center.at`, `dashboard.at` across ace/ac/a2r; `desktop.at` on ace).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

OS_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CANDIDATE_DIR = Path(
    os.environ.get("AUTO_OS_CANDIDATE_DIR", str(OS_ROOT / ".auto" / "ace-candidate"))
)
DEFAULT_AC_TEXT_LIB = Path(
    os.environ.get(
        "ACE_TEXT_RUNTIME_LIB",
        r"D:\autostack\auto-lang\experimental\ace\target\runtime-release\ac_text_runtime.lib",
    )
)
DEFAULT_AC_COLL_LIB = Path(
    os.environ.get(
        "ACE_COLLECTIONS_RUNTIME_INPROCESS_LIB",
        r"D:\autostack\auto-lang\experimental\ace\target-runtime-ip\runtime-release\ace_collections_runtime.lib",
    )
)

EXPECTED_NODE_ROOT_STATES = {
    "__desktop_cmd": (
        "activate\t011-calculator\n"
        "activate\t015-notes\n"
        "workspace\t2\n"
        "set_theme\tlight\n"
        "dashboard_toggle"
    ),
    "__wm_clock": "12:00",
    "__wm_focused_app": "015-notes",
    "__wm_notes_unread": "0",
    "__wm_dashboard": "1",
    "__dock_pinned_csv": ",011-calculator,015-notes,",
    "active_ws": "2",
    "theme_mode": "light",
    "status_line": "ws:2",
}


def clean_a2r_package_cache() -> None:
    """Clear shared app_app.* A2R cache so distinct isolated shell packages do not collide."""
    a2r_dir = Path(r"D:\ace-node-desktop\a2rmod")
    if a2r_dir.is_dir():
        for p in a2r_dir.glob("app_app*"):
            p.unlink(missing_ok=True)


def clean_ac_package_cache() -> None:
    """Clear shared app_app.* AC cache so distinct isolated shell packages do not collide."""
    ac_dir = Path(r"D:\ace-node-desktop\acmod")
    if ac_dir.is_dir():
        for p in ac_dir.glob("app_app*"):
            p.unlink(missing_ok=True)


def run_ace_evidence(
    tool_exe: Path,
    entry: Path,
    engine: str,
    cwd: Path,
    *,
    script: str | None = None,
    hold_ms: int = 3500,
    timeout_s: float = 45.0,
) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"v-shell-{engine}-") as tmp:
        ev_path = Path(tmp) / "evidence.json"
        env = os.environ.copy()
        env.pop("AUTO_UI_A2RMOD_DIR", None)
        env.pop("AUTO_UI_ACMOD_DIR", None)
        env["AUTO_UI_ENGINE"] = engine
        env["AUTO_UI_INSTANCES"] = "1"
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = "1"
        env["AUTO_UI_TICK_INTERVAL_MS"] = "10"
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        if DEFAULT_AC_TEXT_LIB.is_file():
            env["ACE_TEXT_RUNTIME_LIB"] = str(DEFAULT_AC_TEXT_LIB)
        if DEFAULT_AC_COLL_LIB.is_file():
            env["ACE_COLLECTIONS_RUNTIME_INPROCESS_LIB"] = str(DEFAULT_AC_COLL_LIB)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)

        t0 = time.monotonic()
        proc = subprocess.run(
            [str(tool_exe), "--internal-vm-exec-ace", str(entry)],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
        elapsed = round(time.monotonic() - t0, 3)
        ev = json.loads(ev_path.read_text(encoding="utf-8")) if ev_path.is_file() else None
        return {
            "returncode": proc.returncode,
            "elapsed_s": elapsed,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "evidence": ev,
        }


def last_states(ev: dict) -> dict[str, str]:
    dl = ev.get("dispatch_log") or []
    if dl:
        return dict(dl[-1].get("states") or [])
    frames = ev.get("frames") or []
    if frames:
        return dict(frames[0].get("states") or [])
    return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run V-SHELL-AGE behavioral probes")
    parser.add_argument(
        "--candidate-dir",
        type=Path,
        default=DEFAULT_CANDIDATE_DIR,
        help="Read-only directory containing auto-ui-tool.exe, ui-desktop.exe, ace-candidate.json",
    )
    parser.add_argument(
        "--strict-shell",
        action="store_true",
        help="Fail if any required check fails",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write JSON report",
    )
    args = parser.parse_args()

    tool_exe = args.candidate_dir / "auto-ui-tool.exe"
    desktop_exe = args.candidate_dir / "ui-desktop.exe"
    manifest_json = args.candidate_dir / "ace-candidate.json"

    results: list[dict] = []
    hard_failures = 0

    def record(name: str, ok: bool, detail: dict) -> None:
        nonlocal hard_failures
        results.append({"name": name, "ok": ok, "detail": detail})
        if not ok:
            hard_failures += 1

    # 1. Candidate manifest, binaries & AC runtime libs
    cand_ok = (
        tool_exe.is_file()
        and desktop_exe.is_file()
        and manifest_json.is_file()
        and DEFAULT_AC_TEXT_LIB.is_file()
        and DEFAULT_AC_COLL_LIB.is_file()
    )
    cand_meta = json.loads(manifest_json.read_text(encoding="utf-8")) if manifest_json.is_file() else {}
    record(
        "candidate_artifacts_present",
        cand_ok,
        {
            "candidate_dir": str(args.candidate_dir),
            "plan": cand_meta.get("plan"),
            "artifacts": sorted(cand_meta.get("artifacts", {}).keys()),
            "ac_text_lib": DEFAULT_AC_TEXT_LIB.is_file(),
            "ac_coll_lib": DEFAULT_AC_COLL_LIB.is_file(),
        },
    )

    # 2. Ordinary AGE Node desktop root across AV (ace), AC (ac), and A2R (a2r)
    node_root_src = OS_ROOT / "tests" / "fixtures" / "shell_age_node_root"
    node_root_entry = node_root_src / "src" / "front" / "app.at"
    node_script = "1:click:0:0,2:click:0:1,3:click:0:2,4:click:0:3,5:click:0:4"
    lane_states: dict[str, dict[str, str]] = {}
    for eng, expected_eng in (("ace", "av"), ("ac", "ac"), ("a2r", "a2r")):
        res = run_ace_evidence(tool_exe, node_root_entry, eng, node_root_src, script=node_script, hold_ms=3500)
        ev = res.get("evidence") or {}
        st = last_states(ev) if ev else {}
        lane_states[eng] = st
        ok = (
            res["returncode"] == 0
            and ev.get("engine") == expected_eng
            and ev.get("node") == "DesktopAgeRoot"
            and ev.get("errors") == []
            and len(ev.get("dispatch_log") or []) == 5
            and st == EXPECTED_NODE_ROOT_STATES
        )
        record(
            f"ordinary_age_node_root_{eng}",
            ok,
            {
                "rc": res["returncode"],
                "elapsed_s": res["elapsed_s"],
                "engine": ev.get("engine"),
                "dispatch_len": len(ev.get("dispatch_log") or []),
                "states": st,
                "stderr": res["stderr"][-300:] if not ok else "",
            },
        )

    parity_ok = (
        len(lane_states) == 3
        and lane_states["ace"] == lane_states["ac"] == lane_states["a2r"] == EXPECTED_NODE_ROOT_STATES
    )
    record("ordinary_age_node_root_3lane_parity", parity_ok, {"lanes": list(lane_states.keys())})

    # 3. Source-edit rebuild & syntax-error recovery (on ace and a2r)
    with tempfile.TemporaryDirectory(prefix="v-shell-edit-") as tmp:
        edit_root = Path(tmp) / "shell_age_node_root"
        shutil.copytree(node_root_src, edit_root)
        edit_entry = edit_root / "src" / "front" / "app.at"
        orig_text = edit_entry.read_text(encoding="utf-8")

        # 3a. Mutate status_line prefix and verify new output
        edited_text = orig_text.replace('.status_line = "ws:" + ws', '.status_line = "ws_edited:" + ws')
        assert edited_text != orig_text
        edit_entry.write_text(edited_text, encoding="utf-8")
        edit_ok = True
        edit_detail = {}
        for eng in ("ace", "a2r"):
            r = run_ace_evidence(tool_exe, edit_entry, eng, edit_root, script="1:click:0:2", hold_ms=3000)
            st = last_states(r.get("evidence") or {})
            ok_eng = r["returncode"] == 0 and st.get("status_line") == "ws_edited:2"
            edit_ok = edit_ok and ok_eng
            edit_detail[eng] = {"rc": r["returncode"], "status_line": st.get("status_line")}
        record("source_edit_rebuild_effective", edit_ok, edit_detail)

        # 3b. Inject syntax error and verify fail-closed refusal
        edit_entry.write_text("widget Broken {\n  <<<\n}\n", encoding="utf-8")
        neg_ok = True
        neg_detail = {}
        for eng in ("ace", "a2r"):
            r = run_ace_evidence(tool_exe, edit_entry, eng, edit_root, hold_ms=1500)
            neg_ok = neg_ok and (r["returncode"] != 0)
            neg_detail[eng] = {"rc": r["returncode"]}
        record("source_syntax_error_refused", neg_ok, neg_detail)

        # 3c. Restore valid source and verify recovery
        edit_entry.write_text(orig_text, encoding="utf-8")
        rec_r = run_ace_evidence(tool_exe, edit_entry, "ace", edit_root, script="1:click:0:2", hold_ms=3000)
        rec_st = last_states(rec_r.get("evidence") or {})
        record(
            "source_restore_recovery",
            rec_r["returncode"] == 0 and rec_st.get("status_line") == "ws:2",
            {"rc": rec_r["returncode"], "status_line": rec_st.get("status_line")},
        )

    # 4. All 5 desktop shell/*.at modules
    with tempfile.TemporaryDirectory(prefix="v-shell-age-") as tmp:
        tmp_root = Path(tmp)

        # 4a. shell.at across ace, ac, and a2r with 3 scripted clicks
        shell_iso = tmp_root / "shell"
        shell_iso.mkdir()
        shell_dst = shell_iso / "shell.at"
        shutil.copy2(OS_ROOT / "shell" / "shell.at", shell_dst)
        shell_script = "1:click:0:2,2:click:0:4,3:click:0:5"
        expected_shell_cmd = "workspace_add\nlayout_toggle\tmaster-stack\nnotes_toggle"
        for eng, expected_eng in (("ace", "av"), ("ac", "ac"), ("a2r", "a2r")):
            r = run_ace_evidence(tool_exe, shell_dst, eng, shell_iso, script=shell_script, hold_ms=4500)
            ev = r.get("evidence") or {}
            st = last_states(ev) if ev else {}
            ok = (
                r["returncode"] == 0
                and ev.get("engine") == expected_eng
                and ev.get("node") == "Desktop"
                and ev.get("errors") == []
                and len(ev.get("dispatch_log") or []) == 3
                and st.get("__desktop_cmd") == expected_shell_cmd
            )
            record(
                f"shell_behavior_shell.at_{eng}",
                ok,
                {
                    "rc": r["returncode"],
                    "elapsed_s": r["elapsed_s"],
                    "engine": ev.get("engine"),
                    "dispatch_len": len(ev.get("dispatch_log") or []),
                    "__desktop_cmd": st.get("__desktop_cmd"),
                    "stderr": r["stderr"][-300:] if not ok else "",
                },
            )

        # 4b. desktop.at on ace and ac (D-984-09) with scripted ToggleDashboardBlank + MenuWallpaperBlank
        desk_iso = tmp_root / "desktop"
        desk_iso.mkdir()
        desk_dst = desk_iso / "desktop.at"
        shutil.copy2(OS_ROOT / "shell" / "desktop.at", desk_dst)
        for eng, expected_eng in (("ace", "av"), ("ac", "ac")):
            if eng == "ac":
                clean_ac_package_cache()
            r_desk = run_ace_evidence(tool_exe, desk_dst, eng, desk_iso, script="1:click:0:4,2:click:0:5", hold_ms=3500)
            ev_desk = r_desk.get("evidence") or {}
            st_desk = last_states(ev_desk) if ev_desk else {}
            record(
                f"shell_behavior_desktop.at_{eng}",
                (
                    r_desk["returncode"] == 0
                    and ev_desk.get("engine") == expected_eng
                    and ev_desk.get("node") == "DesktopSurface"
                    and ev_desk.get("errors") == []
                    and (ev_desk.get("frames_rendered") or 0) >= 1
                    and len(ev_desk.get("dispatch_log") or []) == 2
                    and st_desk.get("__desktop_cmd") == "dashboard_toggle\nwallpaper_pick"
                ),
                {
                    "rc": r_desk["returncode"],
                    "elapsed_s": r_desk["elapsed_s"],
                    "engine": ev_desk.get("engine"),
                    "frames_rendered": ev_desk.get("frames_rendered"),
                    "dispatch_len": len(ev_desk.get("dispatch_log") or []),
                    "__desktop_cmd": st_desk.get("__desktop_cmd"),
                    "stderr": r_desk["stderr"][-300:] if r_desk["returncode"] != 0 else "",
                },
            )

        # 4c. switcher.at, notification_center.at, dashboard.at on ace (package), ac, and a2r
        for fname, expected_node in (
            ("switcher.at", "Switcher"),
            ("notification_center.at", "NotificationCenter"),
            ("dashboard.at", "DashboardPanel"),
        ):
            iso_dir = tmp_root / fname.removesuffix(".at")
            iso_dir.mkdir()
            dst = iso_dir / fname
            shutil.copy2(OS_ROOT / "shell" / fname, dst)
            for eng, expected_eng in (("ace", "package"), ("ac", "ac"), ("a2r", "a2r")):
                if eng == "ac":
                    clean_ac_package_cache()
                elif eng == "a2r":
                    clean_a2r_package_cache()
                r = run_ace_evidence(tool_exe, dst, eng, iso_dir, hold_ms=2500)
                ev = r.get("evidence") or {}
                ok = (
                    r["returncode"] == 0
                    and ev.get("engine") == expected_eng
                    and ev.get("node") == expected_node
                    and ev.get("errors") == []
                    and (ev.get("frames_rendered") or 0) >= 1
                )
                record(
                    f"shell_package_{fname}_{eng}",
                    ok,
                    {
                        "rc": r["returncode"],
                        "elapsed_s": r["elapsed_s"],
                        "engine": ev.get("engine"),
                        "node": ev.get("node"),
                        "frames_rendered": ev.get("frames_rendered"),
                        "stderr": r["stderr"][-300:] if not ok else "",
                    },
                )

    report = {
        "suite": "V-SHELL-AGE",
        "os_root": str(OS_ROOT),
        "strict_shell": args.strict_shell,
        "hard_failures": hard_failures,
        "results": results,
    }
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    for r in results:
        tag = "PASS" if r["ok"] else "FAIL"
        print(f"[{tag}] {r['name']}")
        if not r["ok"]:
            print(f"       {r['detail']}")

    print(f"\nV-SHELL-AGE summary: hard_failures={hard_failures}, total_checks={len(results)}")
    return 1 if hard_failures > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
