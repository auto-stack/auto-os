#!/usr/bin/env python3
"""PLAN-141 (ACS-21C): End-to-end verification for `acs.lens-image/1`.

Cases:
  V-01  ACS-13 mixed-DPI capture reuse (150% + negative coords + irreversible redaction) & refusal 0 files/0 grants
  V-02  User-opened local PNG & WebP ingestion; SVG masquerading as pixel image rejected
  V-03  Absent OCR (`live_ocr=false`) returns ocr_unavailable without faking OCR text; image remains usable & saveable
  V-04  Offline OCR enforces offline_only (rejects remote_upload_forbidden), aligned boxes respect redaction, original/edit/annotation separation (default copy = original)
  V-05  Notes nested receipt & staged attachment reconciliation (empty note, stage timeout rollback, request_id idempotency, reopen SHA-256 verification)
  V-06  Content-free audit, tampered state quarantine, FIFO/symlink/'..'/'/' guards, perms, concurrency & self-verify
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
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
    r = run_bin(binary, ["--acs-lens-image-op", *args])
    assert_eq(r.returncode, 0, f"image op failed ({args}): {r.stderr}")
    return json.loads(r.stdout)


def op_err(binary: str, args: list[str], expected_substr: str) -> str:
    r = run_bin(binary, ["--acs-lens-image-op", *args])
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


def case_v01_acs13_capture_and_refusal_zero_files(binary: str, tmp: Path) -> None:
    # 1. Refused / unconfirmed capture on fresh state_dir -> 0 dirs, 0 files, 0 grants
    refuse_dir = tmp / "refuse_state"
    op_err(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(refuse_dir),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--confirmed", "false",
        ],
        "capture refused",
    )
    assert not refuse_dir.exists(), "cancelled capture must write 0 dirs / 0 files"

    deny_dir = tmp / "deny_state"
    op_err(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(deny_dir),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--capture-denied", "true",
        ],
        "platform_capture_denied",
    )
    assert not deny_dir.exists(), "denied capture must write 0 dirs / 0 files"

    # Existing empty state_dir refusal also writes 0 files / 0 locks
    empty_dir = tmp / "empty_refuse_state"
    empty_dir.mkdir()
    op_err(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(empty_dir),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--confirmed", "false",
        ],
        "capture refused",
    )
    assert_eq(list(empty_dir.iterdir()), [], "empty dir refusal must write 0 files/locks")

    # Huge coordinates rejected cleanly (no OOM/panic) without creating state_dir
    huge_dir = tmp / "huge_coord_state"
    op_err(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(huge_dir),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--region", "2000000000,2000000000,80,60",
        ],
        "exceeds",
    )
    assert not huge_dir.exists(), "invalid region must not create state_dir"

    # 2. Confirmed ACS-13 mixed-DPI (150%) + negative coords + irreversible redaction
    sd = tmp / "state_v01"
    sess = op_ok(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--dpr-pct", "150",
            "--region", "-40,10,80,60",
            "--redact-rect", "0,0,65,25",
            "--confirmed", "true",
        ],
    )
    assert_eq(sess["source_kind"], "acs_screenshot_grant", "ACS-13 source_kind")
    assert_eq(sess["screenshot_provider"], "acs.screenshot/1", "ACS-13 provider")
    assert_eq(sess["capture_grant_one_shot"], True, "one-shot grant")
    assert_eq(sess["width"], 120, "150% scaled width (80 * 1.5)")
    assert_eq(sess["height"], 90, "150% scaled height (60 * 1.5)")
    assert_eq(sess["dpr_pct"], 150, "dpr_pct")
    assert_eq(sess["redacted"], True, "redacted")
    img_path = sd / sess["stored_rel_path"]
    assert img_path.is_file(), "captured PNG stored"
    assert_eq(hashlib.sha256(img_path.read_bytes()).hexdigest(), sess["sha256"], "PNG sha256")
    if os.name == "posix":
        assert_eq(stat.S_IMODE(img_path.stat().st_mode), 0o600, "image 0o600")


def case_v02_local_png_webp_and_svg_reject(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v02"
    # Produce a real PNG via ACS-13 first so we also test opening a local PNG file
    cap = op_ok(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--dpr-pct", "100",
            "--region", "0,0,40,30",
        ],
    )
    local_png = tmp / "local_input.png"
    local_png.write_bytes((sd / cap["stored_rel_path"]).read_bytes())

    s_png = op_ok(
        binary,
        [
            "open-local-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(local_png),
            "--dpr-pct", "100",
        ],
    )
    assert_eq(s_png["source_kind"], "local_file", "local_file source")
    assert_eq(s_png["format"], "png", "png format")
    assert_eq([s_png["width"], s_png["height"]], [40, 30], "png dims")

    # Local WebP
    local_webp = tmp / "local_input.webp"
    local_webp.write_bytes(make_minimal_webp_vp8x(256, 144))
    s_webp = op_ok(
        binary,
        [
            "open-local-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(local_webp),
            "--dpr-pct", "200",
        ],
    )
    assert_eq(s_webp["format"], "webp", "webp format")
    assert_eq(s_webp["mime"], "image/webp", "webp mime")
    assert_eq([s_webp["width"], s_webp["height"]], [256, 144], "webp dims")

    # Valid 26-byte VP8L WebP accepted
    vp8l_26 = (
        b"RIFF"
        + struct.pack("<I", 18)
        + b"WEBP"
        + b"VP8L"
        + struct.pack("<I", 5)
        + b"\x2f\x00\x00\x00\x00\x00"
    )
    vp8l_file = tmp / "tiny_1x1.webp"
    vp8l_file.write_bytes(vp8l_26)
    s_vp8l = op_ok(
        binary,
        [
            "open-local-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(vp8l_file),
        ],
    )
    assert_eq([s_vp8l["width"], s_vp8l["height"]], [1, 1], "26-byte VP8L accepted")

    # Corrupt VP8X (bad chunk_size & trailing unframed <svg>) rejected
    bad_vp8x = bytearray(make_minimal_webp_vp8x(16, 16))
    bad_vp8x[16:20] = struct.pack("<I", 0xFFFFFFFF)
    bad_vp8x_file = tmp / "bad_chunk.webp"
    bad_vp8x_file.write_bytes(bad_vp8x)
    op_err(
        binary,
        [
            "open-local-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(bad_vp8x_file),
        ],
        "unsupported image format",
    )
    junk_vp8x = bytearray(make_minimal_webp_vp8x(16, 16)) + b"<svg>junk</svg>"
    junk_vp8x[4:8] = struct.pack("<I", len(junk_vp8x) - 8)
    junk_file = tmp / "junk_trailing.webp"
    junk_file.write_bytes(junk_vp8x)
    op_err(
        binary,
        [
            "open-local-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(junk_file),
        ],
        "unsupported image format",
    )

    # SVG derived card MUST be rejected as pixel image
    fake_svg = tmp / "derived_card.svg"
    fake_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
    op_err(
        binary,
        [
            "open-local-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(fake_svg),
        ],
        "unsupported image format",
    )

    # FIFO passed to --file rejected without creating fresh state_dir
    fifo_img = tmp / "img.fifo"
    os.mkfifo(fifo_img)
    no_sd = tmp / "no_fifo_sd"
    op_err(
        binary,
        [
            "open-local-image",
            "--state-dir", str(no_sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--file", str(fifo_img),
        ],
        "regular",
    )
    assert not no_sd.exists(), "FIFO image input must not create state_dir"


def case_v03_absent_ocr_keeps_image_usable(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v03"
    disc = op_ok(binary, ["discover", "--state-dir", str(sd)])
    assert_eq(disc["live_ocr"], False, "default live_ocr=false")
    assert not sd.exists(), "read-only discover must not create state_dir"

    sess = op_ok(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--region", "0,0,60,40",
        ],
    )
    # Absent OCR fails cleanly with ocr_unavailable (never fakes OCR text)
    op_err(
        binary,
        [
            "run-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
        ],
        "ocr_unavailable",
    )
    # Image remains completely saveable to Notes even with OCR absent & empty note!
    saved = op_ok(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "no-ocr-save-1",
            "--note", "",
        ],
    )
    assert_eq(saved["receipt"]["note"]["ocr_attached"], False, "no fake OCR attached")
    assert_eq(saved["receipt"]["note"]["original_ocr_text"], None, "original_ocr_text is null")
    assert_eq(saved["receipt"]["attachment"]["sha256"], sess["sha256"], "attachment sha256 matches")


def case_v04_offline_ocr_upload_guard_and_separation(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v04"
    # Remote / non-offline OCR rejected with remote_upload_forbidden
    op_err(
        binary,
        [
            "configure-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--model-id", "cloud-vision",
            "--offline-only", "false",
            "--remote-endpoint", "https://cloud.ocr.example/upload",
            "--languages", "zh-Hans,en",
            "--accuracy-ref", "bench-cloud",
        ],
        "remote_upload_forbidden",
    )
    op_err(
        binary,
        [
            "configure-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--model-id", "sneaky-remote",
            "--offline-only", "true",
            "--remote-endpoint", "https://cloud.ocr.example/upload",
            "--languages", "en",
            "--accuracy-ref", "bench-1",
        ],
        "remote_upload_forbidden",
    )

    # Attach valid strictly-offline OCR
    cfg = op_ok(
        binary,
        [
            "configure-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--model-id", "paddle-offline-v4",
            "--offline-only", "true",
            "--languages", "zh-Hans,en",
            "--accuracy-ref", "docs/bench/ocr-zh-en-v1.json",
        ],
    )
    assert_eq(cfg["offline_only"], True, "offline_only=true")

    # Capture with top region redacted -> OCR boxes must stay inside (120, 90) and skip redacted top band
    sess = op_ok(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--dpr-pct", "150",
            "--region", "0,0,80,60",
            "--redact-rect", "0,0,65,25",
        ],
    )
    ocr = op_ok(
        binary,
        [
            "run-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
        ],
    )
    assert_eq(ocr["ocr_status"], "ready", "ocr ready")
    assert_eq(len(ocr["ocr_boxes"]), 1, "redacted top box excluded, bottom box aligned")
    b = ocr["ocr_boxes"][0]
    assert b["x"] + b["width"] <= ocr["width"] and b["y"] + b["height"] <= ocr["height"]
    assert "Bottom Region Text" in b["text"] and "Top Region Text" not in b["text"]

    # Edit text & add annotation -> default copy MUST still return original_ocr_text
    op_ok(
        binary,
        [
            "edit-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--edited-text", "Proofread Edited Version",
        ],
    )
    op_ok(
        binary,
        [
            "add-annotation",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--x", "10",
            "--y", "10",
            "--label", "Important region",
        ],
    )
    c_def = op_ok(
        binary,
        [
            "copy-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--mode", "default",
        ],
    )
    assert_eq(c_def["source"], "original_ocr_text", "default copy returns original")
    assert "Bottom Region Text" in c_def["text"] and "Proofread" not in c_def["text"]

    c_ed = op_ok(
        binary,
        [
            "copy-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--mode", "edited",
        ],
    )
    assert_eq(c_ed["source"], "edited_text", "explicit edited copy")
    assert_eq(c_ed["text"], "Proofread Edited Version", "edited text returned")


def case_v05_notes_nested_receipt_idempotency_and_reopen(binary: str, tmp: Path) -> None:
    sd = tmp / "state_v05"
    sess = op_ok(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--dpr-pct", "150",
            "--region", "0,0,80,60",
        ],
    )

    # 1. Stage timeout rolls back cleanly (0 partial notes, 0 leftover staged tmp files)
    op_err(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "debts-req-1",
            "--note", "",
            "--simulate-timeout", "true",
        ],
        "timed out",
    )
    staged_left = list((sd / "notes-attachments").glob(".staged-*.tmp"))
    assert_eq(staged_left, [], "staged temp file must be cleaned up on timeout")
    pre_reopen = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(sd), "--caller", "015-notes", "--principal", "alice"],
    )
    assert_eq(pre_reopen["count"], 0, "0 partial notes after stage timeout")

    # 2. Retry same request_id succeeds with nested receipt (`receipt.note` + `receipt.attachment`)
    r1 = op_ok(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "debts-req-1",
            "--note", "",
        ],
    )
    assert_eq(r1["deduplicated"], False, "first commit fresh")
    assert_eq(r1["receipt"]["note"]["producer"], "lens", "producer=lens")
    assert_eq(r1["receipt"]["note"]["target_app"], "015-notes", "target=015-notes")
    assert_eq(r1["receipt"]["attachment"]["staged_then_committed"], True, "staged_then_committed")
    assert_eq(r1["receipt"]["attachment"]["sha256"], sess["sha256"], "nested attachment sha256")

    # 3. 4 concurrent retries with same request_id -> all succeed, all deduplicated, 1 record on reopen
    def retry_save(_i: int) -> dict:
        return op_ok(
            binary,
            [
                "save-notes-image",
                "--state-dir", str(sd),
                "--caller", "auto-lens",
                "--principal", "alice",
                "--session-id", sess["session_id"],
                "--request-id", "debts-req-1",
                "--note", "",
            ],
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        retries = list(pool.map(retry_save, range(4)))
    for rr in retries:
        assert_eq(rr["deduplicated"], True, "concurrent retry deduplicated")
        assert_eq(rr["receipt"]["note"]["note_id"], r1["receipt"]["note"]["note_id"], "same note_id")

    # 4. Mismatched payload on same request_id rejected
    op_err(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "debts-req-1",
            "--note", "different note",
        ],
        "different payload",
    )

    # 5. Reopen verifies 1 record + intact disk attachment SHA-256 + principal isolation
    reopened = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(sd), "--caller", "015-notes", "--principal", "alice"],
    )
    assert_eq(reopened["count"], 1, "1 valid record on reopen")
    bob_reopen = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(sd), "--caller", "015-notes", "--principal", "bob"],
    )
    assert_eq(bob_reopen["count"], 0, "bob isolated from alice")

    # 6. Idempotency mismatch when session edited_text changes before retry with include_ocr=true
    op_ok(
        binary,
        [
            "configure-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--model-id", "offline-v1",
            "--offline-only", "true",
            "--languages", "en",
            "--accuracy-ref", "bench-v1",
        ],
    )
    op_ok(
        binary,
        [
            "run-ocr",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
        ],
    )
    op_ok(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "debts-req-ocr",
            "--note", "",
            "--include-ocr", "true",
        ],
    )
    op_ok(
        binary,
        [
            "edit-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--edited-text", "mutated edit",
        ],
    )
    op_err(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "debts-req-ocr",
            "--note", "",
            "--include-ocr", "true",
        ],
        "different payload",
    )

    # 7. Reopen fails on 1-byte tampered disk attachment
    att_rel = r1["receipt"]["attachment"]["stored_rel_path"]
    att_path = sd / att_rel
    orig_bytes = att_path.read_bytes()
    tampered = bytearray(orig_bytes)
    tampered[-1] ^= 0xFF
    att_path.write_bytes(tampered)
    op_err(
        binary,
        ["reopen-notes", "--state-dir", str(sd), "--caller", "015-notes", "--principal", "alice"],
        "integrity",
    )
    att_path.write_bytes(orig_bytes)


def case_v06_audit_quarantine_security_and_self_verify(binary: str, tmp: Path) -> None:
    # 1. Unauthorized caller and read-only ops on non-existent state_dir create zero directories
    never_dir = tmp / "never_dir"
    op_err(
        binary,
        ["reopen-notes", "--state-dir", str(never_dir), "--caller", "rogue", "--principal", "alice"],
        "unauthorized",
    )
    assert not never_dir.exists(), "unauthorized op must not create state_dir"
    empty_ro = op_ok(
        binary,
        ["reopen-notes", "--state-dir", str(never_dir), "--caller", "015-notes", "--principal", "alice"],
    )
    assert_eq(empty_ro["count"], 0, "empty reopen count")
    assert not never_dir.exists(), "read-only reopen-notes must not create state_dir"
    empty_au = op_ok(binary, ["audit-tail", "--state-dir", str(never_dir)])
    assert_eq(empty_au["count"], 0, "empty audit count")
    assert not never_dir.exists(), "read-only audit-tail must not create state_dir"

    # 2. Content-free audit (including copy_text & cross-principal denials) + tampered session quarantine
    sd = tmp / "state_v06"
    sess = op_ok(
        binary,
        [
            "capture-screenshot",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--region", "0,0,40,30",
        ],
    )
    op_err(
        binary,
        [
            "edit-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "bob",
            "--session-id", sess["session_id"],
            "--edited-text", "hack",
        ],
        "cross-principal",
    )
    op_err(
        binary,
        [
            "copy-text",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--mode", "default",
        ],
        "ocr_unavailable",
    )
    op_ok(
        binary,
        [
            "save-notes-image",
            "--state-dir", str(sd),
            "--caller", "auto-lens",
            "--principal", "alice",
            "--session-id", sess["session_id"],
            "--request-id", "sec-1",
            "--note", "SECRET_NOTE_PAYLOAD_7744",
        ],
    )
    audit = op_ok(binary, ["audit-tail", "--state-dir", str(sd), "--limit", "20"])
    ops_seen = [e["operation"] for e in audit["events"]]
    assert "copy_text" in ops_seen and "edit_text" in ops_seen, f"missing audit ops: {ops_seen}"
    raw_audit = json.dumps(audit)
    for leak in ("SECRET_NOTE_PAYLOAD_7744", str(tmp)):
        assert leak not in raw_audit, f"audit leaked {leak!r}"

    state_file = sd / "acs-lens-image-state.json"
    forged = json.loads(state_file.read_text(encoding="utf-8"))
    forged["sessions"][sess["session_id"]]["ocr_status"] = "unavailable"
    forged["sessions"][sess["session_id"]]["live_ocr_used"] = False
    forged["sessions"][sess["session_id"]]["original_ocr_text"] = "FORGED_SUMMARY_AS_OCR"
    state_file.write_text(json.dumps(forged), encoding="utf-8")
    q = op_ok(binary, ["audit-tail", "--state-dir", str(sd)])
    assert_eq(q["quarantined_corrupt_state"], True, "tampered session OCR quarantined")
    assert_eq(len(list(sd.glob("*.corrupt.bak"))), 1, "1 .corrupt.bak")

    # 3. FIFO / symlink / '..' / bare '/' rejected
    fifo_dir = tmp / "fifo_dir"
    fifo_dir.mkdir()
    os.mkfifo(fifo_dir / "acs-lens-image-state.json")
    op_err(binary, ["audit-tail", "--state-dir", str(fifo_dir)], "non-regular")

    real_dir = tmp / "real_dir"
    real_dir.mkdir()
    link_dir = tmp / "link_dir"
    os.symlink(real_dir, link_dir)
    op_err(binary, ["audit-tail", "--state-dir", str(link_dir)], "symlink")
    op_err(binary, ["audit-tail", "--state-dir", f"{tmp}/a/../b"], "'..'")
    op_err(binary, ["audit-tail", "--state-dir", "/"], "root")

    # 4. Built-in --acs-lens-image-verify passes
    r_ver = run_bin(binary, ["--acs-lens-image-verify", "--work-dir", str(tmp / "self_ver")])
    assert_eq(r_ver.returncode, 0, f"self-verify failed: {r_ver.stderr}")
    assert_eq(json.loads(r_ver.stdout)["status"], "pass", "self-verify pass")


CASES = {
    "V-01": case_v01_acs13_capture_and_refusal_zero_files,
    "V-02": case_v02_local_png_webp_and_svg_reject,
    "V-03": case_v03_absent_ocr_keeps_image_usable,
    "V-04": case_v04_offline_ocr_upload_guard_and_separation,
    "V-05": case_v05_notes_nested_receipt_idempotency_and_reopen,
    "V-06": case_v06_audit_quarantine_security_and_self_verify,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify PLAN-141 (ACS-21C) acs.lens-image/1")
    parser.add_argument("--binary", required=True, help="Path to compiled ui-desktop binary")
    parser.add_argument("--case", default="all", help="Case ID (V-01..V-06) or 'all'")
    args = parser.parse_args()

    selected = list(CASES.keys()) if args.case == "all" else [args.case]
    for cid in selected:
        if cid not in CASES:
            print(f"unknown case: {cid}", file=sys.stderr)
            return 2

    with tempfile.TemporaryDirectory(prefix="verify_acs_lens_image_") as td:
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
