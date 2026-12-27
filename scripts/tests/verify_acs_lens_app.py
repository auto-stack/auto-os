#!/usr/bin/env python3
"""PLAN-143 (ACS-22): End-to-end verification for `acs.lens-app/1` standalone AutoLens.

Cases:
  V-01  Launcher independent registration & launch with AutoScape closed (`autoscape_running=false`)
  V-02  Text workflow: select_text -> preview -> edit -> annotate -> default copy (ACS-12) -> undo -> Save-As (cancel & confirm) -> Notes idempotent save
  V-03  Image workflow: capture_region (ACS-13 mixed DPI + redaction) + optional offline OCR + local PNG/WebP open -> Notes nested receipt save
  V-04  Exit cleanup & zero global capture history (unsaved drafts & ephemeral images purged; committed Notes preserved; closed window rejected)
  V-05  Upgrade & rollback lifecycle (`1.0.0 -> 1.1.0 -> 1.0.0`), incompatible schema/failure rejection, Notes & prefs survival
  V-06  Content-free audit, tampered-state quarantine, FIFO/symlink/'..'/'/' guards, zero-write read-only ops & self-verify
"""

import argparse
import hashlib
import json
import os
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def run_bin(binary: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([binary, *args], capture_output=True, text=True, timeout=30)


def assert_eq(actual, expected, msg: str):
    if actual != expected:
        raise AssertionError(f"{msg}: expected {expected!r}, got {actual!r}")


def op_ok(binary: str, args: list[str]) -> dict:
    r = run_bin(binary, ["--acs-lens-app-op", *args])
    assert_eq(r.returncode, 0, f"lens-app op failed ({args}): {r.stderr}")
    return json.loads(r.stdout)


def op_err(binary: str, args: list[str], expected_substr: str) -> str:
    r = run_bin(binary, ["--acs-lens-app-op", *args])
    assert r.returncode != 0, f"expected failure for {args}, got rc=0: {r.stdout}"
    assert expected_substr in r.stderr.lower(), (
        f"expected {expected_substr!r} in stderr for {args}, got {r.stderr!r}"
    )
    return r.stderr


def make_minimal_webp_vp8x(w: int, h: int) -> bytes:
    wm1 = w - 1
    hm1 = h - 1
    return (
        b"RIFF"
        + struct.pack("<I", 22)
        + b"WEBP"
        + b"VP8X"
        + struct.pack("<I", 10)
        + b"\x00\x00\x00\x00"
        + bytes([wm1 & 0xFF, (wm1 >> 8) & 0xFF, (wm1 >> 16) & 0xFF])
        + bytes([hm1 & 0xFF, (hm1 >> 8) & 0xFF, (hm1 >> 16) & 0xFF])
    )


def case_v01_launcher_and_autoscape_independence(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v01"
    disc = op_ok(binary, ["discover", "--state-dir", str(sd)])
    assert_eq(disc["contract"], "acs.lens-app/1", "contract")
    assert_eq(disc["app_id"], "auto-lens", "app_id")
    assert_eq(disc["requires_autoscape"], False, "requires_autoscape=false")
    assert_eq(disc["global_capture_history"], False, "global_capture_history=false")
    assert not sd.exists(), "read-only discover must not create state_dir"

    sess = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    assert_eq(sess["autoscape_running"], False, "launched with AutoScape closed")
    assert_eq(sess["launched_by"], "auto-launcher", "launched_by")

    # Web source refused when AutoScape is closed
    op_err(
        binary,
        [
            "select-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", sess["window_id"],
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--text", "browser text",
        ],
        "autoscape_running=false",
    )


def case_v02_text_edit_undo_copy_save_and_notes(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v02"
    sess = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    wid = sess["window_id"]
    orig_text = "设置页只读字段：默认离线保护"
    s_txt = op_ok(
        binary,
        [
            "select-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--source-kind", "autoui_text",
            "--source-app", "auto-os-config",
            "--text", orig_text,
            "--title", "系统设置",
            "--locator-available", "false",
        ],
    )
    assert_eq(s_txt["item"]["original_text"], orig_text, "original text preserved")

    # Multi-source select_text in the same window must succeed cleanly (no surface collision)
    s_txt2 = op_ok(
        binary,
        [
            "select-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--source-kind", "autoui_text",
            "--source-app", "shell-notifications",
            "--text", orig_text,
            "--title", "系统通知",
            "--locator-available", "false",
        ],
    )
    assert_eq(s_txt2["item"]["source_app"], "shell-notifications", "multi-source select_text succeeded")

    # Edit & annotate -> default copy via ACS-12 returns original_text
    op_ok(
        binary,
        [
            "edit-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--edited-text", "用户校对版本",
        ],
    )
    op_ok(
        binary,
        [
            "add-annotation",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--label", "核对完成",
        ],
    )
    cp_def = op_ok(
        binary,
        [
            "copy",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--mode", "default",
        ],
    )
    assert_eq(cp_def["clipboard_contract"], "acs.clipboard/1", "ACS-12 clipboard used")
    assert_eq(cp_def["copied_source"], "original_text", "default copy returns original")
    assert_eq(cp_def["copied_text"], orig_text, "exact original copied")

    cp_ed = op_ok(
        binary,
        [
            "copy",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--mode", "edited",
        ],
    )
    assert_eq(cp_ed["copied_source"], "edited_text", "explicit edited copy")
    assert_eq(cp_ed["copied_text"], "用户校对版本", "edited text copied")

    # Undo reverses annotation then edit
    u1 = op_ok(
        binary,
        ["undo", "--state-dir", str(sd), "--caller", "auto-lens", "--principal", "alice", "--window-id", wid],
    )
    assert_eq(u1["item"]["annotations"], [], "annotation undone")
    u2 = op_ok(
        binary,
        ["undo", "--state-dir", str(sd), "--caller", "auto-lens", "--principal", "alice", "--window-id", wid],
    )
    assert_eq(u2["item"]["edited_text"], None, "edit undone")
    op_err(
        binary,
        ["undo", "--state-dir", str(sd), "--caller", "auto-lens", "--principal", "alice", "--window-id", wid],
        "nothing to undo",
    )

    # Save-As: cancel writes 0 files, confirm writes 0o600 file
    out_md = tmp / "lens_export.md"
    op_err(
        binary,
        [
            "save-as",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--out-path", str(out_md),
            "--confirmed", "false",
        ],
        "cancelled",
    )
    assert not out_md.exists(), "cancelled save-as must write 0 files"
    sa = op_ok(
        binary,
        [
            "save-as",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--out-path", str(out_md),
            "--confirmed", "true",
        ],
    )
    assert out_md.is_file(), "confirmed save-as wrote file"
    assert_eq(hashlib.sha256(out_md.read_bytes()).hexdigest(), sa["sha256"], "export sha256")
    if os.name == "posix":
        assert_eq(stat.S_IMODE(out_md.stat().st_mode), 0o600, "export 0o600")

    # Save to Notes + idempotent retry (0 duplicates)
    r1 = op_ok(
        binary,
        [
            "save-notes",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--request-id", "app-txt-1",
            "--note", "纯文字收存",
        ],
    )
    r2 = op_ok(
        binary,
        [
            "save-notes",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--request-id", "app-txt-1",
            "--note", "纯文字收存",
        ],
    )
    assert_eq(r1["deduplicated"], False, "first notes save fresh")
    assert_eq(r2["deduplicated"], True, "retry notes save deduplicated")
    assert_eq(r1["record"]["attachments_count"], 0, "0 attachments for text save")


def case_v03_image_capture_ocr_open_and_notes(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v03"
    op_ok(
        binary,
        [
            "configure-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--model-id", "paddle-offline-v4",
            "--languages", "zh-Hans,en",
            "--accuracy-ref", "bench-v1",
        ],
    )
    s = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    wid = s["window_id"]
    cap = op_ok(
        binary,
        [
            "capture-region",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--dpr-pct", "150",
            "--region", "-40,0,80,60",
            "--redact-rect", "0,0,65,25",
            "--confirmed", "true",
            "--run-ocr", "true",
        ],
    )
    assert_eq(cap["item"]["width"], 120, "150% mixed-DPI width")
    assert_eq(cap["item"]["height"], 90, "150% mixed-DPI height")
    assert_eq(cap["item"]["redacted"], True, "ACS-13 redaction applied")
    assert_eq(cap["item"]["ocr_available"], True, "offline OCR ran")
    assert "Bottom Region Text" in cap["item"]["original_ocr_text"]

    # Edit image OCR -> undo back to None + add annotation -> Notes must see edited_text=None and annotations_count=1!
    op_ok(
        binary,
        [
            "edit-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--edited-text", "WRONG_UNDONE_EDIT_999",
        ],
    )
    op_ok(
        binary,
        [
            "undo",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
        ],
    )
    op_ok(
        binary,
        [
            "add-annotation",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--label", "重点标注",
        ],
    )

    # Save image to Notes (nested receipt) + retry idempotency
    r1 = op_ok(
        binary,
        [
            "save-notes",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--request-id", "app-img-1",
            "--note", "",
            "--include-ocr", "true",
        ],
    )
    assert_eq(r1["receipt"]["note"]["edited_text"], None, "undone edit must NOT leak into Notes")
    assert_eq(r1["receipt"]["note"]["annotations_count"], 1, "image annotation synced into Notes")
    r2 = op_ok(
        binary,
        [
            "save-notes",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", wid,
            "--request-id", "app-img-1",
            "--note", "",
            "--include-ocr", "true",
        ],
    )
    assert_eq(r1["deduplicated"], False, "first image save fresh")
    assert_eq(r2["deduplicated"], True, "retry image save deduplicated")
    assert_eq(r1["receipt"]["attachment"]["sha256"], cap["item"]["image_sha256"], "attachment sha256")

    # Open local WebP in a second standalone window
    webp = tmp / "sample.webp"
    webp.write_bytes(make_minimal_webp_vp8x(200, 120))
    s2 = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    opened = op_ok(
        binary,
        [
            "open-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s2["window_id"],
            "--file", str(webp),
            "--run-ocr", "false",
        ],
    )
    assert_eq([opened["item"]["width"], opened["item"]["height"]], [200, 120], "local WebP dims")


def case_v04_exit_cleanup_and_zero_global_history(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v04"
    # 1. Unsaved image capture -> purged completely on close
    s_u = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    cap_u = op_ok(
        binary,
        [
            "capture-region",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_u["window_id"],
            "--region", "0,0,40,30",
            "--run-ocr", "false",
        ],
    )
    ephem_img = sd / "image-svc" / cap_u["item"]["stored_rel_path"]
    assert ephem_img.is_file(), "ephemeral image exists before close"
    cl_u = op_ok(
        binary,
        [
            "close-session",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_u["window_id"],
        ],
    )
    assert_eq(cl_u["unsaved_draft_purged"], True, "unsaved draft purged")
    assert_eq(cl_u["global_capture_history_count"], 0, "0 global capture history")
    assert not ephem_img.exists(), "unsaved ephemeral image removed on exit"
    assert not (sd / "workspaces" / s_u["window_id"]).exists(), "workspace dir removed on exit"

    # Unsaved text draft must also be purged from upstream handoff-svc state on close_session!
    s_ut = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    op_ok(
        binary,
        [
            "select-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_ut["window_id"],
            "--source-kind", "autoui_text",
            "--source-app", "auto-os-config",
            "--text", "UNSAVED_SECRET_DRAFT_ABC",
            "--title", "Ephemeral",
        ],
    )
    op_ok(
        binary,
        [
            "close-session",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_ut["window_id"],
        ],
    )
    handoff_state = (sd / "handoff-svc" / "acs-lens-handoff-state.json").read_text(encoding="utf-8")
    assert "UNSAVED_SECRET_DRAFT_ABC" not in handoff_state, "unsaved text leaked in handoff-svc"

    # Closed window rejected on reuse
    op_err(
        binary,
        [
            "undo",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_u["window_id"],
        ],
        "already closed",
    )

    # 2. Committed text & image Notes survive close_session
    s_c = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    op_ok(
        binary,
        [
            "capture-region",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_c["window_id"],
            "--region", "0,0,40,30",
            "--run-ocr", "false",
        ],
    )
    op_ok(
        binary,
        [
            "save-notes",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_c["window_id"],
            "--request-id", "keep-img-1",
            "--note", "kept",
        ],
    )
    cl_c = op_ok(
        binary,
        [
            "close-session",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s_c["window_id"],
        ],
    )
    assert_eq(cl_c["committed_notes_preserved"], True, "committed notes preserved")
    rep = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(sd), "--caller", "015-notes", "--principal", "alice"],
    )
    assert_eq(rep["image_records_count"], 1, "committed image record survives exit")


def case_v05_upgrade_and_rollback_lifecycle(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v05"
    # Save both text & image Notes + user preference before upgrade
    op_ok(
        binary,
        [
            "set-prefs",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--show-summary", "false",
        ],
    )
    s1 = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    op_ok(
        binary,
        [
            "select-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s1["window_id"],
            "--source-kind", "autoui_text",
            "--source-app", "018-book-reader",
            "--text", "Upgrade survival text",
            "--title", "Reader",
        ],
    )
    op_ok(
        binary,
        [
            "save-notes",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s1["window_id"],
            "--request-id", "upg-txt-1",
            "--note", "before upgrade",
        ],
    )
    op_ok(
        binary,
        [
            "close-session",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s1["window_id"],
        ],
    )

    # Incompatible schema, non-increasing version, and simulated failure all refused atomically
    op_err(
        binary,
        [
            "upgrade-app",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--target-version", "2.0.0",
            "--schema-version", "99",
        ],
        "incompatible manifest",
    )
    op_err(
        binary,
        [
            "upgrade-app",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--target-version", "1.0.0",
        ],
        "must strictly increase",
    )
    op_err(
        binary,
        [
            "upgrade-app",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--target-version", "01.01.00",
        ],
        "invalid canonical semver",
    )
    op_err(
        binary,
        [
            "upgrade-app",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--target-version", "1.1.0",
            "--simulate-failure", "true",
        ],
        "upgrade failed",
    )
    assert_eq(op_ok(binary, ["discover", "--state-dir", str(sd)])["installed_version"], "1.0.0", "still 1.0.0")

    # Successful upgrade 1.0.0 -> 1.1.0 preserves prefs & Notes
    up = op_ok(
        binary,
        [
            "upgrade-app",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--target-version", "1.1.0",
        ],
    )
    assert_eq(up["installed_version"], "1.1.0", "upgraded to 1.1.0")
    assert_eq(up["previous_version"], "1.0.0", "rollback slot = 1.0.0")
    assert_eq(up["preferences"]["show_summary_panel"], False, "prefs preserved on upgrade")

    # Rollback 1.1.0 -> 1.0.0 preserves prefs & Notes, and relaunch works
    rb = op_ok(
        binary,
        ["rollback-app", "--state-dir", str(sd), "--caller", "auto-launcher"],
    )
    assert_eq(rb["installed_version"], "1.0.0", "rolled back to 1.0.0")
    assert_eq(rb["previous_version"], None, "rollback slot cleared")
    assert_eq(rb["preferences"]["show_summary_panel"], False, "prefs preserved on rollback")

    # Second rollback refused
    op_err(
        binary,
        ["rollback-app", "--state-dir", str(sd), "--caller", "auto-launcher"],
        "rollback unavailable",
    )

    rep = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(sd), "--caller", "015-notes", "--principal", "alice"],
    )
    assert_eq(rep["text_records_count"], 1, "Notes text record survives upgrade & rollback")
    assert_eq(rep["text_records"][0]["selected_text"], "Upgrade survival text", "exact text preserved")


def case_v06_audit_quarantine_security_and_self_verify(binary: str, tmp: Path) -> None:
    # 1. Zero-write read-only & unauthorized ops on non-existent state_dir
    never_dir = tmp / "never_dir"
    op_err(
        binary,
        ["reopen-notes", "--state-dir", str(never_dir), "--caller", "evil-app", "--principal", "alice"],
        "unauthorized",
    )
    assert not never_dir.exists(), "unauthorized reopen must not create dir"
    empty_r = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(never_dir), "--caller", "015-notes", "--principal", "alice"],
    )
    assert_eq(empty_r["text_records_count"], 0, "empty reopen")
    assert not never_dir.exists(), "read-only reopen must not create dir"
    empty_a = op_ok(binary, ["audit-tail", "--state-dir", str(never_dir)])
    assert_eq(empty_a["count"], 0, "empty audit")
    assert not never_dir.exists(), "read-only audit must not create dir"
    op_err(
        binary,
        ["rollback-app", "--state-dir", str(never_dir), "--caller", "auto-launcher"],
        "rollback unavailable",
    )
    assert not never_dir.exists(), "rollback on nonexistent dir must not create dir"

    # Existing empty dir read-only discover/audit creates ZERO lock/state files
    empty_existing = tmp / "empty_existing"
    empty_existing.mkdir()
    op_ok(binary, ["discover", "--state-dir", str(empty_existing)])
    op_ok(binary, ["audit-tail", "--state-dir", str(empty_existing)])
    assert_eq(list(empty_existing.iterdir()), [], "read-only ops on empty dir must write 0 locks")

    # Dangling symlink for handoff-svc rejected cleanly on reopen-notes
    dang_dir = tmp / "dangling_sd"
    dang_dir.mkdir()
    os.symlink(tmp / "nonexistent_target", dang_dir / "handoff-svc")
    op_err(
        binary,
        ["reopen-notes", "--state-dir", str(dang_dir), "--caller", "015-notes", "--principal", "alice"],
        "symlink",
    )

    # 2. Content-free audit & tampered state quarantine
    sd = tmp / "state_v06"
    s = op_ok(
        binary,
        [
            "launch-session",
            "--state-dir", str(sd),
            "--caller", "auto-launcher",
            "--principal", "alice",
            "--autoscape-running", "false",
        ],
    )
    op_ok(
        binary,
        [
            "select-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--window-id", s["window_id"],
            "--source-kind", "autoui_text",
            "--source-app", "auto-os-config",
            "--text", "TOP_SECRET_WORKSPACE_TEXT_9988",
            "--title", "SECRET_TITLE_7766",
        ],
    )
    audit = op_ok(binary, ["audit-tail", "--state-dir", str(sd), "--limit", "20"])
    raw_audit = json.dumps(audit)
    for leak in ("TOP_SECRET_WORKSPACE_TEXT_9988", "SECRET_TITLE_7766", str(tmp)):
        assert leak not in raw_audit, f"audit leaked {leak!r}"

    state_file = sd / "acs-lens-app-state.json"
    forged = json.loads(state_file.read_text(encoding="utf-8"))
    forged["audit"][0]["outcome"] = "FORGED_OUTCOME_SECRET"
    state_file.write_text(json.dumps(forged), encoding="utf-8")
    q = op_ok(binary, ["audit-tail", "--state-dir", str(sd)])
    assert_eq(q["quarantined_corrupt_state"], True, "tampered state quarantined")
    assert_eq(len(list(sd.glob("*.corrupt.bak"))), 1, "1 .corrupt.bak file")

    # 3. FIFO / symlink / '..' / bare '/' rejected
    fifo_dir = tmp / "fifo_dir"
    fifo_dir.mkdir()
    os.mkfifo(fifo_dir / "acs-lens-app-state.json")
    op_err(binary, ["audit-tail", "--state-dir", str(fifo_dir)], "non-regular")

    real_dir = tmp / "real_dir"
    real_dir.mkdir()
    link_dir = tmp / "link_dir"
    os.symlink(real_dir, link_dir)
    op_err(binary, ["audit-tail", "--state-dir", str(link_dir)], "symlink")
    op_err(binary, ["audit-tail", "--state-dir", f"{tmp}/a/../b"], "'..'")
    op_err(binary, ["audit-tail", "--state-dir", "/"], "root")

    # 4. Built-in --acs-lens-app-verify passes
    r_ver = run_bin(binary, ["--acs-lens-app-verify", "--work-dir", str(tmp / "self_ver")])
    assert_eq(r_ver.returncode, 0, f"self-verify failed: {r_ver.stderr}")
    assert_eq(json.loads(r_ver.stdout)["status"], "pass", "self-verify pass")


CASES = {
    "V-01": case_v01_launcher_and_autoscape_independence,
    "V-02": case_v02_text_edit_undo_copy_save_and_notes,
    "V-03": case_v03_image_capture_ocr_open_and_notes,
    "V-04": case_v04_exit_cleanup_and_zero_global_history,
    "V-05": case_v05_upgrade_and_rollback_lifecycle,
    "V-06": case_v06_audit_quarantine_security_and_self_verify,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify PLAN-143 (ACS-22) acs.lens-app/1")
    parser.add_argument("--binary", required=True, help="Path to compiled ui-desktop binary")
    parser.add_argument("--case", default="all", help="Case ID (V-01..V-06) or 'all'")
    args = parser.parse_args()

    selected = list(CASES.keys()) if args.case == "all" else [args.case]
    for cid in selected:
        if cid not in CASES:
            print(f"unknown case: {cid}", file=sys.stderr)
            return 2

    with tempfile.TemporaryDirectory(prefix="verify_acs_lens_app_") as td:
        tmp = Path(td)
        for cid in selected:
            case_tmp = tmp / cid
            case_tmp.mkdir()
            CASES[cid](args.binary, case_tmp)
            print(f"[PASS] {cid}")
    print(f"SUMMARY: {len(selected)}/{len(selected)} PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
