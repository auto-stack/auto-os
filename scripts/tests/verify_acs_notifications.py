#!/usr/bin/env python3
"""
PLAN-146 (ACS-07) End-to-End Verification Script (`acs.notifications/1`).

Verifies on compiled `ui-desktop`:
  V-01: Notification publish, panel open does NOT clear unread, 9+ badge, filtered clear + undo without losing new arrivals, restart zero-replay
  V-02: Anti-spoof system/app identity rejection, lock/screen-share/fullscreen/workspace DND suppression, zero focus steal, redaction, no_persist zero-disk & retention limits
  V-03: Task center composite key (`auto-get` vs `auto-man` colliding local IDs), out-of-order progress ignored, terminal notifies once, return-to-origin & unavailable explanation
  V-04: Read-only summary never upgrades to control (unauthorized cancel blocked with 0 provider calls, clearing notifications never cancels tasks, authorized cancel succeeds)
  V-05: Provider-owned reminders (`012-clock`, `016-calendar`, `013-todo`; Shell local timer rejected), UTC cross-timezone, sleep catch-up once, snooze, reschedule invalidates old time, delete zero-false-fire
  V-06: Security guardrails (cross-principal, symlink path, read-only zero disk pollution, unique `.corrupt.bak.*` quarantine, content-free audit & `--acs-notifications-verify`)
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_cli(binary: str, args: list[str], expect_ok: bool = True):
    proc = subprocess.run([binary, *args], capture_output=True, text=True, timeout=10)
    if expect_ok and proc.returncode != 0:
        raise AssertionError(
            f"CLI failed unexpectedly (rc={proc.returncode})\nargs={args}\nstdout={proc.stdout}\nstderr={proc.stderr}"
        )
    if not expect_ok and proc.returncode == 0:
        raise AssertionError(f"CLI succeeded unexpectedly\nargs={args}\nstdout={proc.stdout}")
    return proc


def op_json(binary: str, state_dir: Path, op: str, extra: list[str], expect_ok: bool = True):
    proc = run_cli(
        binary,
        ["--acs-notifications-op", op, "--state-dir", str(state_dir), *extra],
        expect_ok=expect_ok,
    )
    return json.loads(proc.stdout) if expect_ok else proc


def write_req(tmp: Path, name: str, payload: dict) -> Path:
    p = tmp / name
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return p


def case_v01(binary: str):
    """V-01: Unread preservation on panel open, 9+ badge, filtered clear + undo preserving new arrivals, restart zero-replay."""
    with tempfile.TemporaryDirectory(prefix="acs07-v01-") as td:
        tmp = Path(td)
        state = tmp / "state"
        # Publish 10 notifications across 2 workspaces -> badge must be "9+"
        for i in range(1, 11):
            ws = "ws-1" if i <= 6 else "ws-2"
            req = write_req(tmp, f"pub{i}.json", {
                "caller": "auto-music",
                "principal": "alice",
                "event_id": f"ev-{i}",
                "workspace_id": ws,
                "app_id": "auto-music",
                "source_kind": "app",
                "title": f"Track notice {i}",
                "body": f"PRIVATE_MSG_{i}",
                "mandatory": (i == 10),
                "no_persist": False,
                "created_at_ms": 10_000 + i * 10,
                "return_route": {"workspace_id": ws, "window_id": "win-music", "object_id": f"doc-{i}", "source_available": True},
            })
            r = op_json(binary, state, "publish", ["--request-json", str(req)])
        assert r["unread_count"] == 10 and r["badge_label"] == "9+", r

        # Opening panel does NOT clear unread
        v = op_json(binary, state, "set-panel", ["--caller", "shell-notifications", "--principal", "alice", "--open", "true"])
        assert v["panel_open"] is True and v["unread_count"] == 10 and v["badge_label"] == "9+", v

        # Clear ws-1 only -> 6 cleared, 4 remain (including mandatory ev-10 in ws-2)
        clr = op_json(binary, state, "clear", [
            "--caller", "shell-notifications", "--principal", "alice", "--scope", "workspace", "--workspace", "ws-1", "--now-ms", "20000"
        ])
        assert clr["cleared_count"] == 6 and clr["remaining_count"] == 4 and clr["provider_cancel_calls"] == 0, clr

        # Replay of cleared ev-1 rejected (simulating restart)
        rep = op_json(binary, state, "publish", ["--request-json", str(tmp / "pub1.json")], expect_ok=False)
        assert "event_already_cleared" in rep.stderr, rep.stderr

        # New notification arrives before undo
        new_req = write_req(tmp, "pub_new.json", {
            "caller": "auto-music", "principal": "alice", "event_id": "ev-new", "workspace_id": "ws-1",
            "app_id": "auto-music", "source_kind": "app", "title": "Fresh", "body": "Arrived during undo",
            "mandatory": False, "no_persist": False, "created_at_ms": 21_000, "return_route": None,
        })
        op_json(binary, state, "publish", ["--request-json", str(new_req)])

        # Undo restores all 6 without deleting ev-new -> total 11
        u = op_json(binary, state, "undo-clear", [
            "--caller", "shell-notifications", "--principal", "alice", "--batch-id", clr["batch_id"], "--now-ms", "22000"
        ])
        assert u["restored_count"] == 6 and u["total_count"] == 11, u

        # Mandatory ev-10 survives clear-all
        clr_all = op_json(binary, state, "clear", [
            "--caller", "shell-notifications", "--principal", "alice", "--scope", "all", "--now-ms", "30000"
        ])
        assert clr_all["remaining_count"] == 1, clr_all


def case_v02(binary: str):
    """V-02: Anti-spoof, DND/lock/screen-share suppression & redaction, no_persist zero-disk, retention limits."""
    with tempfile.TemporaryDirectory(prefix="acs07-v02-") as td:
        tmp = Path(td)
        state = tmp / "state"

        # Spoof system identity from app caller rejected
        spoof1 = write_req(tmp, "spoof_sys.json", {
            "caller": "auto-music", "principal": "alice", "event_id": "sp-1", "workspace_id": "ws-1",
            "app_id": "auto-music", "source_kind": "system", "title": "Fake", "body": "Fake",
            "mandatory": False, "no_persist": False, "created_at_ms": 1000, "return_route": None,
        })
        e1 = op_json(binary, state, "publish", ["--request-json", str(spoof1)], expect_ok=False)
        assert "identity_spoof_denied" in e1.stderr, e1.stderr
        assert not state.exists()

        # Spoof another app_id rejected
        spoof2 = write_req(tmp, "spoof_app.json", {
            "caller": "auto-music", "principal": "alice", "event_id": "sp-2", "workspace_id": "ws-1",
            "app_id": "015-notes", "source_kind": "app", "title": "Fake", "body": "Fake",
            "mandatory": False, "no_persist": False, "created_at_ms": 1000, "return_route": None,
        })
        e2 = op_json(binary, state, "publish", ["--request-json", str(spoof2)], expect_ok=False)
        assert "identity_spoof_denied" in e2.stderr, e2.stderr

        # Enable screen_share + ws-dnd + retention max=2, age=5000ms
        op_json(binary, state, "set-protection", [
            "--caller", "desktop-host", "--principal", "alice",
            "--screen-share", "true", "--dnd-workspaces", "ws-dnd",
            "--max-retained", "2", "--max-age-ms", "5000",
        ])

        # no_persist source on a FRESH dir must write ZERO files/locks/dirs!
        fresh_eph = tmp / "fresh_no_persist"
        ephem = write_req(tmp, "ephem.json", {
            "caller": "017-chat", "principal": "alice", "event_id": "ep-1", "workspace_id": "ws-1",
            "app_id": "017-chat", "source_kind": "app", "title": "OTP", "body": "SECRET_OTP_999",
            "mandatory": False, "no_persist": True, "created_at_ms": 10_000, "return_route": None,
        })
        er0 = op_json(binary, fresh_eph, "publish", ["--request-json", str(ephem)])
        assert er0["persisted"] is False and not fresh_eph.exists(), er0

        er = op_json(binary, state, "publish", ["--request-json", str(ephem)])
        assert er["persisted"] is False and er["banner_suppressed"] is True and er["steals_focus"] is False
        assert er["redacted_display_body"] == "[Redacted]"
        raw_disk = (state / "acs-notifications-state.json").read_text(encoding="utf-8")
        assert "SECRET_OTP_999" not in raw_disk and "ep-1" not in raw_disk

        # Retention count & age pruning
        for idx, ts in [(1, 10_000), (2, 11_000), (3, 18_000)]:
            p = write_req(tmp, f"ret{idx}.json", {
                "caller": "017-chat", "principal": "alice", "event_id": f"r-{idx}", "workspace_id": "ws-1",
                "app_id": "017-chat", "source_kind": "app", "title": f"Msg {idx}", "body": f"Body {idx}",
                "mandatory": False, "no_persist": False, "created_at_ms": ts, "return_route": None,
            })
            op_json(binary, state, "publish", ["--request-json", str(p)])
        lv = op_json(binary, state, "list-view", ["--principal", "alice"])
        # At ts=18000 with max_age=5000, r-1 (10000) and r-2 (11000) expired -> only r-3 remains, redacted!
        assert len(lv["items"]) == 1 and lv["items"][0]["event_id"] == "r-3", lv
        assert lv["items"][0]["display_title"] == "[Redacted]" and lv["items"][0]["display_body"] == "[Redacted]"


def case_v03(binary: str):
    """V-03: AutoGet & AutoMan colliding local task IDs, out-of-order ignored, terminal notifies once, return-to-task."""
    with tempfile.TemporaryDirectory(prefix="acs07-v03-") as td:
        tmp = Path(td)
        state = tmp / "state"

        # Same local task_id "job-1" in both auto-get and auto-man
        for prov, title in [("auto-get", "Download ISO"), ("auto-man", "Install Helix")]:
            req = write_req(tmp, f"{prov}_1.json", {
                "caller": prov, "principal": "alice", "provider": prov, "task_id": "job-1",
                "workspace_id": "ws-1", "title": title, "state": "running", "progress_pct": 50,
                "update_seq": 2, "provider_available": True, "cancel_supported": True, "updated_at_ms": 1000,
            })
            r = op_json(binary, state, "upsert-task", ["--request-json", str(req)])
            assert r["ignored_stale"] is False and r["terminal_notification_emitted"] is False

        # Out-of-order progress (seq=1) ignored
        stale_req = write_req(tmp, "stale.json", {
            "caller": "auto-get", "principal": "alice", "provider": "auto-get", "task_id": "job-1",
            "workspace_id": "ws-1", "title": "Download ISO", "state": "running", "progress_pct": 10,
            "update_seq": 1, "provider_available": True, "cancel_supported": True, "updated_at_ms": 900,
        })
        sr = op_json(binary, state, "upsert-task", ["--request-json", str(stale_req)])
        assert sr["ignored_stale"] is True and sr["progress_pct"] == 50, sr

        # Terminal state emits notification ONCE; repeated terminal update emits 0 duplicates
        term1 = write_req(tmp, "term1.json", {
            "caller": "auto-get", "principal": "alice", "provider": "auto-get", "task_id": "job-1",
            "workspace_id": "ws-1", "title": "Download ISO", "state": "succeeded", "progress_pct": 100,
            "update_seq": 3, "provider_available": True, "cancel_supported": True, "updated_at_ms": 2000,
        })
        t1 = op_json(binary, state, "upsert-task", ["--request-json", str(term1)])
        assert t1["terminal_notification_emitted"] is True
        term2 = write_req(tmp, "term2.json", {
            "caller": "auto-get", "principal": "alice", "provider": "auto-get", "task_id": "job-1",
            "workspace_id": "ws-1", "title": "Download ISO", "state": "succeeded", "progress_pct": 100,
            "update_seq": 4, "provider_available": True, "cancel_supported": True, "updated_at_ms": 2100,
        })
        t2 = op_json(binary, state, "upsert-task", ["--request-json", str(term2)])
        assert t2["terminal_notification_emitted"] is False

        # Return-to-task resolves exact provider+task_id; unavailable provider returns target_unavailable
        rt = op_json(binary, state, "return-to-task", [
            "--caller", "shell-notifications", "--principal", "alice", "--provider", "auto-man", "--task-id", "job-1"
        ])
        assert rt["provider"] == "auto-man" and rt["task_id"] == "job-1" and rt["state"] == "running"

        unavail = write_req(tmp, "unavail.json", {
            "caller": "auto-man", "principal": "alice", "provider": "auto-man", "task_id": "job-1",
            "workspace_id": "ws-1", "title": "Install Helix", "state": "running", "progress_pct": 60,
            "update_seq": 3, "provider_available": False, "cancel_supported": True, "updated_at_ms": 2200,
        })
        op_json(binary, state, "upsert-task", ["--request-json", str(unavail)])
        ue = op_json(binary, state, "return-to-task", [
            "--caller", "shell-notifications", "--principal", "alice", "--provider", "auto-man", "--task-id", "job-1"
        ], expect_ok=False)
        assert "target_unavailable" in ue.stderr, ue.stderr


def case_v04(binary: str):
    """V-04: Read-only summary never upgrades to control; clearing notification never cancels task; authorized cancel succeeds."""
    with tempfile.TemporaryDirectory(prefix="acs07-v04-") as td:
        tmp = Path(td)
        state = tmp / "state"
        req = write_req(tmp, "t.json", {
            "caller": "auto-get", "principal": "alice", "provider": "auto-get", "task_id": "dl-9",
            "workspace_id": "ws-1", "title": "Fetch Archive", "state": "running", "progress_pct": 40,
            "update_seq": 1, "provider_available": True, "cancel_supported": True, "updated_at_ms": 1000,
        })
        op_json(binary, state, "upsert-task", ["--request-json", str(req)])

        # Clearing notifications NEVER invokes provider cancel
        clr = op_json(binary, state, "clear", [
            "--caller", "shell-notifications", "--principal", "alice", "--scope", "all", "--now-ms", "1500"
        ])
        assert clr["provider_cancel_calls"] == 0

        # Cancel without explicit provider grant rejected (0 calls)
        unauth = op_json(binary, state, "cancel-task", [
            "--caller", "shell-notifications", "--principal", "alice",
            "--provider", "auto-get", "--task-id", "dl-9", "--grant", "false",
        ], expect_ok=False)
        assert "cancel_unauthorized" in unauth.stderr, unauth.stderr
        assert op_json(binary, state, "status", [])["provider_cancel_calls"] == 0

        # Authorized cancel succeeds
        ok = op_json(binary, state, "cancel-task", [
            "--caller", "shell-notifications", "--principal", "alice",
            "--provider", "auto-get", "--task-id", "dl-9", "--grant", "true",
        ])
        assert ok["state"] == "cancelled" and ok["provider_cancel_calls"] == 1


def case_v05(binary: str):
    """V-05: Clock/Calendar/Todo reminders, Shell timer rejected, cross-TZ UTC, sleep catch-up once, snooze, reschedule, delete."""
    with tempfile.TemporaryDirectory(prefix="acs07-v05-") as td:
        tmp = Path(td)
        state = tmp / "state"

        # Shell cannot fabricate local timer reminders
        fake_r = write_req(tmp, "fake_rem.json", {
            "caller": "shell-notifications", "principal": "alice", "provider": "012-clock",
            "object_id": "sh-1", "workspace_id": "ws-1", "label": "Fake",
            "object_version": 1, "fire_at_utc_ms": 10_000, "tz_offset_minutes": 0,
        })
        fe = op_json(binary, state, "schedule-reminder", ["--request-json", str(fake_r)], expect_ok=False)
        assert "provider_not_allowed" in fe.stderr, fe.stderr

        # Schedule across all 3 real providers: Clock, Calendar, Todo
        for prov, oid, fire in [("012-clock", "clk-1", 10_000), ("016-calendar", "cal-1", 12_000), ("013-todo", "td-1", 15_000)]:
            rr = write_req(tmp, f"{oid}.json", {
                "caller": prov, "principal": "alice", "provider": prov, "object_id": oid,
                "workspace_id": "ws-1", "label": f"Reminder {oid}", "object_version": 1,
                "fire_at_utc_ms": fire, "tz_offset_minutes": 480,
            })
            op_json(binary, state, "schedule-reminder", ["--request-json", str(rr)])

        # Reschedule cal-1 to 25_000 (v2); delete td-1 (v2)
        op_json(binary, state, "reschedule-reminder", [
            "--caller", "016-calendar", "--principal", "alice", "--provider", "016-calendar",
            "--object-id", "cal-1", "--version", "2", "--fire-at-utc-ms", "25000",
        ])
        op_json(binary, state, "delete-reminder", [
            "--caller", "013-todo", "--principal", "alice", "--provider", "013-todo",
            "--object-id", "td-1", "--version", "2",
        ])

        # Sleep wakeup at 18_000 in new timezone (-300): ONLY clk-1 fires once (cal-1 rescheduled, td-1 deleted)
        d1 = op_json(binary, state, "evaluate-due", [
            "--caller", "desktop-host", "--principal", "alice", "--now-utc-ms", "18000", "--tz-offset", "-300"
        ])
        assert len(d1["fired"]) == 1 and d1["fired"][0]["object_id"] == "clk-1", d1
        # Repeat evaluation at 19_000 -> 0 duplicate fires
        d2 = op_json(binary, state, "evaluate-due", [
            "--caller", "desktop-host", "--principal", "alice", "--now-utc-ms", "19000", "--tz-offset", "-300"
        ])
        assert d2["fired"] == [], d2

        # Snooze clk-1 to 30_000 -> trigger_seq increments to 2
        sn = op_json(binary, state, "snooze-reminder", [
            "--caller", "shell-notifications", "--principal", "alice", "--provider", "012-clock",
            "--object-id", "clk-1", "--now-utc-ms", "19500", "--until-utc-ms", "30000",
        ])
        assert sn["trigger_seq"] == 2 and sn["state"] == "snoozed"

        # Wake at 35_000 -> cal-1 (v2) and snoozed clk-1 (seq=2) fire ONCE; deleted td-1 NEVER fires
        d3 = op_json(binary, state, "evaluate-due", [
            "--caller", "desktop-host", "--principal", "alice", "--now-utc-ms", "35000"
        ])
        fired_ids = sorted((x["object_id"], x["object_version"], x["trigger_seq"]) for x in d3["fired"])
        assert fired_ids == [("cal-1", 2, 2), ("clk-1", 1, 2)], fired_ids


def case_v06(binary: str):
    """V-06: Security guardrails (zero disk pollution, symlink, cross-principal, unique `.corrupt.bak.*`, content-free audit, verify CLI)."""
    with tempfile.TemporaryDirectory(prefix="acs07-v06-") as td:
        tmp = Path(td)
        empty = tmp / "empty"
        empty.mkdir()
        st = op_json(binary, empty, "status", [])
        assert st["notification_count"] == 0
        op_json(binary, empty, "list-view", ["--principal", "alice"])
        op_json(binary, empty, "audit-tail", [])
        assert list(empty.iterdir()) == [], f"read-only polluted empty dir: {list(empty.iterdir())}"

        # Symlink state dir rejected
        real_dir = tmp / "real"
        real_dir.mkdir()
        link_dir = tmp / "link"
        os.symlink(real_dir, link_dir)
        se = op_json(binary, link_dir, "status", [], expect_ok=False)
        assert "path_rejected" in se.stderr, se.stderr

        # Cross-principal undo rejected + content-free audit + 2 unique `.corrupt.bak.*`
        state = tmp / "state"
        req = write_req(tmp, "p.json", {
            "caller": "auto-music", "principal": "alice", "event_id": "sec-1", "workspace_id": "ws-1",
            "app_id": "auto-music", "source_kind": "app", "title": "SECRET_TITLE_XYZ", "body": "SECRET_BODY_XYZ",
            "mandatory": False, "no_persist": False, "created_at_ms": 1000, "return_route": None,
        })
        op_json(binary, state, "publish", ["--request-json", str(req)])
        clr = op_json(binary, state, "clear", [
            "--caller", "shell-notifications", "--principal", "alice", "--scope", "all", "--now-ms", "2000"
        ])
        cp = op_json(binary, state, "undo-clear", [
            "--caller", "shell-notifications", "--principal", "bob", "--batch-id", clr["batch_id"], "--now-ms", "2500"
        ], expect_ok=False)
        assert "cross_principal_denied" in cp.stderr, cp.stderr

        audit_raw = json.dumps(op_json(binary, state, "audit-tail", ["--limit", "50"]))
        assert "SECRET_TITLE_XYZ" not in audit_raw and "SECRET_BODY_XYZ" not in audit_raw

        sf = state / "acs-notifications-state.json"
        sf.write_text("{corrupt1", encoding="utf-8")
        assert "corrupt_state" in op_json(binary, state, "status", [], expect_ok=False).stderr
        sf.write_text("{corrupt2", encoding="utf-8")
        assert "corrupt_state" in op_json(binary, state, "status", [], expect_ok=False).stderr
        assert len(list(state.glob("*.corrupt.bak.*"))) == 2

        # Cross-principal shared event_id & 55-char task_id & irreversible terminal state
        long_tid = "t" * 55
        for p in ("alice", "bob"):
            lt = write_req(tmp, f"long_{p}.json", {
                "caller": "auto-get", "principal": p, "provider": "auto-get", "task_id": long_tid,
                "workspace_id": "ws-1", "title": f"Long {p}", "state": "succeeded", "progress_pct": 100,
                "update_seq": 1, "provider_available": True, "cancel_supported": True, "updated_at_ms": 3000,
            })
            ltr = op_json(binary, state, "upsert-task", ["--request-json", str(lt)])
            assert ltr["terminal_notification_emitted"] is True, ltr
        assert len(op_json(binary, state, "list-view", ["--principal", "bob"])["items"]) == 1

        # Built-in verify CLI
        vp = run_cli(binary, ["--acs-notifications-verify", "--work-dir", str(tmp / "vcli")])
        vdoc = json.loads(vp.stdout)
        assert vdoc["contract"] == "acs.notifications/1" and vdoc["status"] == "ok", vdoc


CASES = {
    "V-01": case_v01,
    "V-02": case_v02,
    "V-03": case_v03,
    "V-04": case_v04,
    "V-05": case_v05,
    "V-06": case_v06,
}


def main():
    parser = argparse.ArgumentParser(description="Verify PLAN-146 ACS-07 notifications, tasks & reminders")
    parser.add_argument("--binary", required=True, help="Path to ui-desktop binary")
    parser.add_argument("--case", default="all", help="Case ID (V-01..V-06) or 'all'")
    args = parser.parse_args()
    selected = list(CASES.keys()) if args.case == "all" else [args.case]
    passed = 0
    for cid in selected:
        if cid not in CASES:
            print(f"[FAIL] unknown case {cid}", file=sys.stderr)
            sys.exit(2)
        CASES[cid](args.binary)
        print(f"[PASS] {cid}")
        passed += 1
    print(f"SUMMARY: {passed}/{len(selected)} PASS")


if __name__ == "__main__":
    main()
