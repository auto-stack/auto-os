#!/usr/bin/env python3
"""
PLAN-137 (ACS-11) Dual-Track Independent End-to-End Verification:
  --track media (M-01..M-04): Media Focus, Key Isolation & Device Recovery (`acs.media-focus/1`)
  --track print (P-01..P-04): Library Preview, Job Ownership & Zero Auto-Reprint (`acs.print-output/1`)
  --track all: Runs both independent tracks.

Usage:
  python3 scripts/tests/verify_acs_media_print.py --track media
  python3 scripts/tests/verify_acs_media_print.py --track print
  python3 scripts/tests/verify_acs_media_print.py --track all
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
MAX_CASE_SECONDS = 10.0


def find_desktop_bin() -> Path:
    env_bin = os.environ.get("AUTO_OS_DESKTOP_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
        raise FileNotFoundError(f"AUTO_OS_DESKTOP_BIN not found: {p}")
    for c in (
        REPO_ROOT / "target" / "debug" / "ui-desktop",
        REPO_ROOT / "target" / "release" / "ui-desktop",
        REPO_ROOT / "target" / "debug" / "ui-desktop.exe",
        REPO_ROOT / "target" / "release" / "ui-desktop.exe",
    ):
        if c.is_file():
            return c
    raise FileNotFoundError("ui-desktop binary not found; set AUTO_OS_DESKTOP_BIN")


def run_json_cli(desktop_bin: Path, cli_args: list[str]) -> dict[str, Any]:
    proc = subprocess.run([str(desktop_bin), *cli_args], capture_output=True, text=True, timeout=8.0)
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop {cli_args} failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
        )
    return json.loads(proc.stdout)


def run_expect_fail(desktop_bin: Path, cli_args: list[str]) -> str:
    proc = subprocess.run([str(desktop_bin), *cli_args], capture_output=True, text=True, timeout=8.0)
    if proc.returncode == 0:
        raise AssertionError(f"expected failure for {cli_args}, got rc=0 stdout={proc.stdout!r}")
    return proc.stderr + proc.stdout


# ---------------- TRACK A: MEDIA FOCUS (M-01..M-04) ----------------


def case_m01_focus_arbitration_and_key_isolation(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-m01-"))
    try:
        st = root / "media"
        # No active focus -> media_key fails closed
        run_expect_fail(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "media_key", "--caller", "desktop-host", "--key", "play_pause"],
        )
        m = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "register", "--caller", "auto-music", "--kind", "music"],
        )
        v = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "register", "--caller", "auto-video", "--kind", "video"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "focus", "--caller", "auto-music", "--session-id", m["session_id"], "--play", "true", "--position-ms", "11000"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "focus", "--caller", "auto-video", "--session-id", v["session_id"], "--play", "true", "--position-ms", "22000"],
        )
        m_lost = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "inspect", "--caller", "auto-music", "--session-id", m["session_id"]],
        )
        assert m_lost["state"] == "paused_by_focus_loss" and m_lost["has_focus"] is False

        # Media key controls ONLY video; music receives 0 key events
        v_key = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "media_key", "--caller", "desktop-host", "--key", "next"],
        )
        assert v_key["session_id"] == v["session_id"] and v_key["track_index"] == 2
        m_after = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "inspect", "--caller", "auto-music", "--session-id", m["session_id"]],
        )
        assert m_after["track_index"] == 1 and m_after["media_key_events_received"] == 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_m02_device_unplug_and_switch_recovery(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-m02-"))
    try:
        st = root / "media"
        m = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "register", "--caller", "auto-music", "--kind", "music"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "focus", "--caller", "auto-music", "--session-id", m["session_id"], "--play", "true", "--position-ms", "64200"],
        )
        # Switch active output to bt-headset first
        run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "device_change", "--caller", "desktop-host", "--event", "output_switched", "--device-id", "bt-headset"],
        )
        # Unrelated device removal does NOT pause playback on bt-headset!
        still_on = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "device_change", "--caller", "desktop-host", "--event", "device_removed", "--device-id", "unrelated-hdmi"],
        )
        assert still_on["state"] == "playing" and still_on["output_device"] == "bt-headset"

        # Unplugging the active bt-headset safely pauses preserving position_ms
        paused = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "device_change", "--caller", "desktop-host", "--event", "headphones_unplugged", "--device-id", "bt-headset"],
        )
        assert paused["state"] == "paused_for_device_change" and paused["position_ms"] == 64200

        recovered = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "device_change", "--caller", "desktop-host", "--event", "output_switched", "--device-id", "usb-dac"],
        )
        assert recovered["state"] == "playing" and recovered["output_device"] == "usb-dac" and recovered["position_ms"] == 64200

        # release_focus pauses and clears focus while keeping session registered
        rel = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "release_focus", "--caller", "auto-music", "--session-id", m["session_id"]],
        )
        assert rel["has_focus"] is False and rel["state"] == "paused"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_m03_principal_isolation_and_acl(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-m03-"))
    try:
        st = root / "media"
        m = run_json_cli(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st), "--op", "register", "--caller", "auto-music", "--kind", "music"],
        )
        # Non-host cannot dispatch hardware media keys or device changes; another app cannot inspect/close music session
        for bad in (
            ["--acs-media-op", "--state-dir", str(st), "--op", "media_key", "--caller", "auto-music", "--key", "play"],
            ["--acs-media-op", "--state-dir", str(st), "--op", "device_change", "--caller", "auto-music", "--event", "device_removed", "--device-id", "bt-1"],
            ["--acs-media-op", "--state-dir", str(st), "--op", "inspect", "--caller", "auto-video", "--session-id", m["session_id"]],
            ["--acs-media-op", "--state-dir", str(st), "--op", "close", "--caller", "auto-video", "--session-id", m["session_id"]],
        ):
            run_expect_fail(desktop_bin, bad)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_m04_media_verify_cli_and_corrupt_guard(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-m04-"))
    try:
        st = root / "verify"
        rep = run_json_cli(desktop_bin, ["--acs-media-print-verify", "--state-dir", str(st), "--track", "media"])
        assert rep["ok"] is True and rep["media_track_ok"] is True and rep["print_track_ok"] is False

        (st / "media" / "media-focus-state.json").write_text("{corrupt", encoding="utf-8")
        run_expect_fail(
            desktop_bin,
            ["--acs-media-op", "--state-dir", str(st / "media"), "--op", "register", "--caller", "auto-music"],
        )
        assert (st / "media" / "media-focus-state.json.corrupt.bak").is_file()
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------- TRACK B: PRINT OUTPUT (P-01..P-04) ----------------


def case_p01_pure_library_preview_zero_queue(desktop_bin: Path) -> None:
    # Works completely WITHOUT --state-dir!
    sha = hashlib.sha256(b"reader-book-pdf").hexdigest()
    prev = run_json_cli(
        desktop_bin,
        [
            "--acs-print-op", "--op", "preview", "--format", "pdf", "--sha256", sha,
            "--pages", "20", "--page-from", "3", "--page-to", "6", "--copies", "2", "--paper", "A4", "--orientation", "portrait",
        ],
    )
    assert prev["pure_library_preview"] is True and prev["queue_side_effects"] == 0
    assert prev["selected_pages"] == 4 and prev["total_sheets"] == 8


def case_p02_job_ownership_and_idempotent_submit(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-p02-"))
    try:
        st = root / "print"
        sha = hashlib.sha256(b"editor-doc").hexdigest()
        j1 = run_json_cli(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "submit",
                "--caller", "auto-editor", "--printer-id", "laser-a", "--idempotency-key", "k1",
                "--format", "markdown", "--sha256", sha, "--pages", "4", "--copies", "1",
            ],
        )
        assert j1["owner_principal"] == "auto-editor" and j1["duplicate_prevented"] is False
        # Idempotent repeat returns same job_id with duplicate_prevented=True
        j1_rep = run_json_cli(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "submit",
                "--caller", "auto-editor", "--printer-id", "laser-a", "--idempotency-key", "k1",
                "--format", "markdown", "--sha256", sha, "--pages", "4", "--copies", "1",
            ],
        )
        assert j1_rep["job_id"] == j1["job_id"] and j1_rep["duplicate_prevented"] is True

        # Reusing same idempotency_key with different payload fails closed!
        other_sha = hashlib.sha256(b"different-doc").hexdigest()
        run_expect_fail(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "submit",
                "--caller", "auto-editor", "--printer-id", "laser-a", "--idempotency-key", "k1",
                "--format", "pdf", "--sha256", other_sha, "--pages", "9", "--copies", "2",
            ],
        )

        # Cross-principal inspect / cancel / status-report denied
        for bad in (
            ["--acs-print-op", "--state-dir", str(st), "--op", "inspect", "--caller", "018-book-reader", "--job-id", j1["job_id"]],
            ["--acs-print-op", "--state-dir", str(st), "--op", "cancel", "--caller", "018-book-reader", "--job-id", j1["job_id"]],
            ["--acs-print-op", "--state-dir", str(st), "--op", "report_status", "--caller", "auto-editor", "--job-id", j1["job_id"], "--status", "completed"],
        ):
            run_expect_fail(desktop_bin, bad)

        canc = run_json_cli(
            desktop_bin,
            ["--acs-print-op", "--state-dir", str(st), "--op", "cancel", "--caller", "auto-editor", "--job-id", j1["job_id"]],
        )
        assert canc["status"] == "cancelled"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_p03_unknown_outcome_never_auto_reprints(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-p03-"))
    try:
        st = root / "print"
        sha = hashlib.sha256(b"reader-contract-pdf").hexdigest()
        j1 = run_json_cli(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "submit",
                "--caller", "018-book-reader", "--printer-id", "usb-printer", "--idempotency-key", "bk-1",
                "--format", "pdf", "--sha256", sha, "--pages", "10", "--copies", "1",
            ],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-print-op", "--state-dir", str(st), "--op", "report_status", "--caller", "desktop-host", "--job-id", j1["job_id"], "--status", "outcome_unknown"],
        )
        # Re-submitting same idempotency_key, non-explicit retry, AND invalid transitions out of OutcomeUnknown MUST fail closed!
        run_expect_fail(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "report_status",
                "--caller", "desktop-host", "--job-id", j1["job_id"], "--status", "queued",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "report_status",
                "--caller", "desktop-host", "--job-id", j1["job_id"], "--status", "cancelled",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "submit",
                "--caller", "018-book-reader", "--printer-id", "usb-printer", "--idempotency-key", "bk-1",
                "--format", "pdf", "--sha256", sha, "--pages", "10", "--copies", "1",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "retry",
                "--caller", "018-book-reader", "--job-id", j1["job_id"], "--explicit-reprint", "false", "--idempotency-key", "bk-2",
            ],
        )
        d1 = run_json_cli(
            desktop_bin,
            ["--acs-print-op", "--state-dir", str(st), "--op", "dispatches", "--caller", "018-book-reader"],
        )
        assert d1["total_physical_dispatches"] == 1

        # Explicit user-confirmed reprint creates linked replacement job
        j2 = run_json_cli(
            desktop_bin,
            [
                "--acs-print-op", "--state-dir", str(st), "--op", "retry",
                "--caller", "018-book-reader", "--job-id", j1["job_id"], "--explicit-reprint", "true", "--idempotency-key", "bk-2",
            ],
        )
        assert j2["replaces_job_id"] == j1["job_id"]
        d2 = run_json_cli(
            desktop_bin,
            ["--acs-print-op", "--state-dir", str(st), "--op", "dispatches", "--caller", "018-book-reader"],
        )
        assert d2["total_physical_dispatches"] == 2
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_p04_print_verify_cli_and_security_guards(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs11-p04-"))
    try:
        st = root / "verify"
        rep = run_json_cli(desktop_bin, ["--acs-media-print-verify", "--state-dir", str(st), "--track", "print"])
        assert rep["ok"] is True and rep["print_track_ok"] is True and rep["media_track_ok"] is False

        (st / "print" / "print-output-state.json").write_text("{corrupt", encoding="utf-8")
        run_expect_fail(
            desktop_bin,
            ["--acs-print-op", "--state-dir", str(st / "print"), "--op", "dispatches", "--caller", "018-book-reader"],
        )
        assert (st / "print" / "print-output-state.json.corrupt.bak").is_file()

        sym = root / "sym-st"
        sym.symlink_to(st)
        for bad in (
            ["--acs-media-print-verify", "--state-dir", str(sym), "--track", "all"],
            ["--acs-media-print-verify", "--state-dir", "/tmp/../escape", "--track", "all"],
            ["--acs-media-print-verify", "--state-dir", str(st), "--track", "bogus"],
        ):
            run_expect_fail(desktop_bin, bad)
    finally:
        shutil.rmtree(root, ignore_errors=True)


MEDIA_CASES = [
    ("m01_focus_arbitration_and_key_isolation", case_m01_focus_arbitration_and_key_isolation),
    ("m02_device_unplug_and_switch_recovery", case_m02_device_unplug_and_switch_recovery),
    ("m03_principal_isolation_and_acl", case_m03_principal_isolation_and_acl),
    ("m04_media_verify_cli_and_corrupt_guard", case_m04_media_verify_cli_and_corrupt_guard),
]

PRINT_CASES = [
    ("p01_pure_library_preview_zero_queue", case_p01_pure_library_preview_zero_queue),
    ("p02_job_ownership_and_idempotent_submit", case_p02_job_ownership_and_idempotent_submit),
    ("p03_unknown_outcome_never_auto_reprints", case_p03_unknown_outcome_never_auto_reprints),
    ("p04_print_verify_cli_and_security_guards", case_p04_print_verify_cli_and_security_guards),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-137 (ACS-11) Media Focus & Print Output Verification")
    parser.add_argument("--track", default="all", choices=["media", "print", "all"])
    args = parser.parse_args()
    desktop_bin = find_desktop_bin()
    if args.track == "media":
        selected = MEDIA_CASES
    elif args.track == "print":
        selected = PRINT_CASES
    else:
        selected = MEDIA_CASES + PRINT_CASES

    overruns = 0
    for name, fn in selected:
        t0 = time.monotonic()
        fn(desktop_bin)
        elapsed = time.monotonic() - t0
        tag = "PASS"
        if elapsed > MAX_CASE_SECONDS:
            overruns += 1
            tag = "PASS (OVERRUN)"
        print(f"[{tag}] {name} ({elapsed:.3f}s)")

    if overruns > 0:
        print(f"FAIL: {overruns} case(s) exceeded {MAX_CASE_SECONDS:.1f}s budget", file=sys.stderr)
        return 1
    print(f"OK: {len(selected)}/{len(selected)} ACS-11 ({args.track}) cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
