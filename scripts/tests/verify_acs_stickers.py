#!/usr/bin/env python3
"""
PLAN-135 (ACS-09) End-to-End Verification: Stickers, Offline Text Emoji,
Offline GIF Phrase Association & ACS-06 Shared Original Asset Handoff
(`acs.stickers/1`) — V-01..V-06.

Usage:
  python3 scripts/tests/verify_acs_stickers.py --case all

Environment:
  AUTO_OS_DESKTOP_BIN: Optional explicit path to compiled `ui-desktop` binary.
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


def make_animated_gif(seed: int = 0x42) -> bytes:
    return bytes([
        ord("G"), ord("I"), ord("F"), ord("8"), ord("9"), ord("a"),
        0x01, 0x00, 0x01, 0x00, 0x80, 0x00, 0x00,
        seed & 0xFF, 0x40, 0x80, 0xFF, 0xEE, 0xCC,
        0x21, 0xFF, 0x0B,
        ord("N"), ord("E"), ord("T"), ord("S"), ord("C"), ord("A"), ord("P"), ord("E"), ord("2"), ord("."), ord("0"),
        0x03, 0x01, 0x00, 0x00, 0x00,
        0x21, 0xF9, 0x04, 0x04, 0x0A, 0x00, 0x00, 0x00,
        0x2C, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
        0x02, 0x02, 0x44, 0x01, 0x00,
        0x21, 0xF9, 0x04, 0x04, 0x0A, 0x00, 0x00, 0x00,
        0x2C, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
        0x02, 0x02, 0x4C, 0x01, 0x00,
        0x3B,
    ])


def make_static_png() -> bytes:
    return bytes([
        0x89, ord("P"), ord("N"), ord("G"), 0x0D, 0x0A, 0x1A, 0x0A,
        0x00, 0x00, 0x00, 0x0D, ord("I"), ord("H"), ord("D"), ord("R"),
        0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
        0x08, 0x02, 0x00, 0x00, 0x00, 0x90, 0x77, 0x53, 0xDE,
        0x00, 0x00, 0x00, 0x00, ord("I"), ord("E"), ord("N"), ord("D"),
        0xAE, 0x42, 0x60, 0x82,
    ])


def case_v01_standalone_offline_emoji(desktop_bin: Path) -> None:
    # Works completely WITHOUT --state-dir or StickerService!
    search = run_json_cli(
        desktop_bin,
        ["--acs-stickers-op", "--op", "emoji_search", "--query", "晚安", "--favorites", "sleeping"],
    )
    assert search["offline"] is True
    assert search["sticker_service_required"] is False
    assert search["results"][0]["id"] == "sleeping"

    zwj = run_json_cli(desktop_bin, ["--acs-stickers-op", "--op", "emoji_commit", "--emoji-id", "family_zwj"])
    assert zwj["committed_text"] == "👨‍👩‍👧‍👦"
    assert zwj["is_composite"] is True
    assert zwj["single_commit_unit"] is True
    assert zwj["offline"] is True

    skin = run_json_cli(desktop_bin, ["--acs-stickers-op", "--op", "emoji_commit", "--emoji-id", "thumbs_up_medium"])
    assert skin["committed_text"] == "👍🏽"
    assert skin["is_composite"] is True


def case_v02_shared_library_import_search_favorites(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs09-v02-"))
    try:
        state_dir = root / "state"
        gif_file = root / "goodnight.gif"
        png_file = root / "goodnight.png"
        bad_file = root / "forged.gif"
        gif_file.write_bytes(make_animated_gif(0x21))
        png_file.write_bytes(make_static_png())
        bad_file.write_bytes(b"NOT-A-VALID-GIF")

        # Unauthorized caller & forged GIF & online search all fail closed
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "evil-app", "--format", "gif", "--media-file", str(gif_file),
                "--title", "Bad", "--tags", "晚安",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", str(bad_file),
                "--title", "Forged", "--tags", "晚安",
            ],
        )

        # Import static PNG first, then favorited animated GIF
        png = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "017-chat", "--format", "png", "--media-file", str(png_file),
                "--title", "Static Goodnight", "--tags", "晚安", "--favorite", "false",
            ],
        )
        gif = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", str(gif_file),
                "--title", "Animated Goodnight", "--tags", "晚安,猫", "--aliases", "goodnight,gn",
                "--favorite", "true",
            ],
        )
        assert gif["is_animated"] is True and gif["frame_count"] == 2
        assert png["is_animated"] is False and png["frame_count"] == 1

        # Online search rejected; offline search returns favorited GIF first for BOTH callers
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "search",
                "--caller", "auto-input", "--query", "晚安", "--allow-online", "true",
            ],
        )
        for caller in ("auto-input", "017-chat"):
            res = run_json_cli(
                desktop_bin,
                [
                    "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "search",
                    "--caller", caller, "--query", "晚安",
                ],
            )
            assert res["offline"] is True and res["online_search_enabled"] is False
            assert res["results"][0]["asset_id"] == gif["asset_id"]
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v03_offline_phrase_association_and_cancel(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs09-v03-"))
    try:
        state_dir = root / "state"
        gif_file = root / "gn.gif"
        gif_file.write_bytes(make_animated_gif(0x55))
        gif = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", str(gif_file),
                "--title", "GN Cat", "--tags", "晚安", "--favorite", "true",
            ],
        )

        # Disabled association or debounce < 500ms rejected
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "associate",
                "--caller", "017-chat", "--session-id", "room-1", "--draft-rev", "1",
                "--phrase", "晚安", "--idle-ms", "500", "--assoc-enabled", "false",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "associate",
                "--caller", "017-chat", "--session-id", "room-1", "--draft-rev", "1",
                "--phrase", "晚安", "--idle-ms", "300",
            ],
        )

        # Mint a fresh active association before EACH cancel reason and verify stale rejection
        for idx, (reason, orig_sid, orig_rev, cancel_sid, cancel_rev) in enumerate(
            (
                ("draft_updated", "room-1", "1", "room-1", "2"),
                ("esc_pressed", "room-1", "2", "room-1", "3"),
                ("session_switched", "room-1", "3", "room-2", "1"),
            ),
            start=1,
        ):
            assoc = run_json_cli(
                desktop_bin,
                [
                    "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "associate",
                    "--caller", "017-chat", "--session-id", orig_sid, "--draft-rev", orig_rev,
                    "--phrase", "晚安", "--idle-ms", "500",
                ],
            )
            assert assoc["offline"] is True and assoc["online_search_enabled"] is False
            assert assoc["candidates"][0]["asset_id"] == gif["asset_id"]
            c_res = run_json_cli(
                desktop_bin,
                [
                    "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "cancel_assoc",
                    "--caller", "017-chat", "--session-id", cancel_sid, "--draft-rev", cancel_rev, "--reason", reason,
                ],
            )
            assert c_res["cancelled"] == 1, f"expected 1 active association cancelled for {reason}"
            run_expect_fail(
                desktop_bin,
                [
                    "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "consume_assoc",
                    "--caller", "017-chat", "--assoc-id", assoc["association_id"],
                    "--session-id", orig_sid, "--draft-rev", orig_rev, "--asset-id", gif["asset_id"],
                ],
            )

        # Valid consume_assoc succeeds once and rejects replay!
        a_live = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "associate",
                "--caller", "017-chat", "--session-id", "room-2", "--draft-rev", "1",
                "--phrase", "晚安", "--idle-ms", "500",
            ],
        )
        consumed = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "consume_assoc",
                "--caller", "017-chat", "--assoc-id", a_live["association_id"],
                "--session-id", "room-2", "--draft-rev", "1", "--asset-id", gif["asset_id"],
            ],
        )
        assert consumed["asset_id"] == gif["asset_id"] and consumed["use_count"] >= 1
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "consume_assoc",
                "--caller", "017-chat", "--assoc-id", a_live["association_id"],
                "--session-id", "room-2", "--draft-rev", "1", "--asset-id", gif["asset_id"],
            ],
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v04_acs06_shared_original_draft_undo_and_playback(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs09-v04-"))
    try:
        state_dir = root / "state"
        gif_bytes = make_animated_gif(0x99)
        expected_sha = hashlib.sha256(gif_bytes).hexdigest()
        gif_file = root / "gn-anim.gif"
        gif_file.write_bytes(gif_bytes)

        gif = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", str(gif_file),
                "--title", "GN Anim", "--tags", "晚安", "--favorite", "true",
            ],
        )

        # Same original asset granted via ACS-06 to BOTH auto-input & 017-chat
        g1 = run_json_cli(
            desktop_bin,
            ["--acs-stickers-op", "--state-dir", str(state_dir), "--op", "mint_grant", "--caller", "auto-input", "--asset-id", gif["asset_id"]],
        )
        g2 = run_json_cli(
            desktop_bin,
            ["--acs-stickers-op", "--state-dir", str(state_dir), "--op", "mint_grant", "--caller", "017-chat", "--asset-id", gif["asset_id"]],
        )
        assert g1["grant"]["parent_dir_granted"] is False
        assert g2["grant"]["parent_dir_granted"] is False
        assert g1["grant"]["mime_type"] == "image/gif"
        assert g1["asset"]["sha256"] == expected_sha == g2["asset"]["sha256"]

        # Insert into 017-chat draft (never auto-sends) -> undo cleans staging
        d1 = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "insert_draft",
                "--caller", "auto-input", "--asset-id", gif["asset_id"],
                "--destination", "room-friends", "--body", "晚安(待撤回)",
            ],
        )
        assert d1["auto_sent"] is False and d1["body_editable"] is True
        assert d1["draft"]["state"] == "pending_user_confirmation"
        u1 = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "undo_draft",
                "--caller", "017-chat", "--draft-id", d1["draft"]["draft_id"],
            ],
        )
        assert u1["state"] == "cancelled"
        assert not (state_dir / "fileshare" / "staged" / d1["draft"]["draft_id"]).exists()

        # Insert second draft -> auto-input self-confirm DENIED -> revoke source ACS-06 grant -> 017-chat confirms -> recipient STILL plays animated GIF!
        d2 = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "insert_draft",
                "--caller", "auto-input", "--asset-id", gif["asset_id"],
                "--destination", "room-friends", "--body", "晚安！",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "confirm_send",
                "--caller", "auto-input", "--draft-id", d2["draft"]["draft_id"], "--user-confirmed", "true",
            ],
        )
        # Explicitly revoke the source ACS-06 grant before confirmation
        run_json_cli(
            desktop_bin,
            [
                "--acs-fileshare-op", "--state-dir", str(state_dir / "fileshare"),
                "--op", "revoke", "--principal", "auto-input", "--grant-id", d2["grant"]["grant_id"],
            ],
        )
        sent = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "confirm_send",
                "--caller", "017-chat", "--draft-id", d2["draft"]["draft_id"], "--user-confirmed", "true",
            ],
        )
        assert sent["playable_animation"] is True
        assert sent["is_animated"] is True and sent["frame_count"] == 2
        assert sent["sha256"] == expected_sha
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v05_explicit_raw_gif_export_and_cancel(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs09-v05-"))
    try:
        state_dir = root / "state"
        gif_bytes = make_animated_gif(0xAB)
        gif_file = root / "src.gif"
        gif_file.write_bytes(gif_bytes)
        gif = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", str(gif_file),
                "--title", "Exportable GIF", "--tags", "晚安",
            ],
        )

        # Cancel export leaves destination untouched
        cancel_out = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "export_raw",
                "--caller", "auto-input", "--asset-id", gif["asset_id"], "--cancel", "true",
            ],
        )
        assert cancel_out["outcome"] == "cancelled"

        # Explicit raw export writes exact animated GIF bytes atomically
        out_path = root / "third-party-attach.gif"
        exp = run_json_cli(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "export_raw",
                "--caller", "auto-input", "--asset-id", gif["asset_id"], "--export-path", str(out_path),
            ],
        )
        assert exp["outcome"] == "exported" and exp["is_animated"] is True
        assert out_path.read_bytes() == gif_bytes

        # Symlink export target rejected fail-closed
        sym = root / "sym-export.gif"
        sym.symlink_to(out_path)
        run_expect_fail(
            desktop_bin,
            [
                "--acs-stickers-op", "--state-dir", str(state_dir), "--op", "export_raw",
                "--caller", "auto-input", "--asset-id", gif["asset_id"], "--export-path", str(sym),
            ],
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v06_verify_cli_corrupt_recovery_and_audit(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs09-v06-"))
    try:
        state_dir = root / "verify-state"
        rep = run_json_cli(desktop_bin, ["--acs-stickers-verify", "--state-dir", str(state_dir)])
        assert rep["contract"] == "acs.stickers/1" and rep["ok"] is True
        assert rep["offline_emoji_zwj_ok"] is True
        assert rep["offline_phrase_association_ok"] is True
        assert rep["acs06_draft_and_recipient_animation_ok"] is True
        assert rep["explicit_raw_gif_export_ok"] is True

        # Content-free audit: zero paths or phrases leaked
        audit = run_json_cli(
            desktop_bin,
            ["--acs-stickers-op", "--state-dir", str(state_dir), "--op", "audit", "--caller", "desktop-host"],
        )
        audit_text = json.dumps(audit, ensure_ascii=False)
        assert "晚安" not in audit_text
        assert str(state_dir) not in audit_text

        # Corrupt state backed up to .corrupt.bak
        (state_dir / "stickers-state.json").write_text("{corrupt", encoding="utf-8")
        run_expect_fail(
            desktop_bin,
            ["--acs-stickers-op", "--state-dir", str(state_dir), "--op", "search", "--caller", "auto-input"],
        )
        assert (state_dir / "stickers-state.json.corrupt.bak").is_file()

        # Negative CLI, --media-file ancestor-symlink / '..' & '.'/'..' ID guards
        real_sub = root / "real_sub"
        real_sub.mkdir()
        src_gif = real_sub / "a.gif"
        src_gif.write_bytes(make_animated_gif(0x11))
        sym_sub = root / "sym_sub"
        sym_sub.symlink_to(real_sub)
        fresh_state = root / "fresh-state"
        sym_dir = root / "sym-state"
        sym_dir.symlink_to(state_dir)
        for bad_args in (
            ["--acs-stickers-verify", "--state-dir", str(sym_dir)],
            ["--acs-stickers-verify", "--state-dir", "/tmp/../escape"],
            ["--acs-stickers-verify", "--state-dir"],
            ["--acs-stickers-verify", "--state-dir", str(state_dir), "--bogus", "1"],
            ["--acs-stickers-op", "--op", "unknown_op"],
            [
                "--acs-stickers-op", "--state-dir", str(fresh_state), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", str(sym_sub / "a.gif"),
                "--title", "SymAncestor", "--tags", "晚安",
            ],
            [
                "--acs-stickers-op", "--state-dir", str(fresh_state), "--op", "import",
                "--caller", "auto-input", "--format", "gif", "--media-file", f"{real_sub}/../real_sub/a.gif",
                "--title", "DotDot", "--tags", "晚安",
            ],
            [
                "--acs-stickers-op", "--state-dir", str(fresh_state), "--op", "associate",
                "--caller", "017-chat", "--session-id", "..", "--draft-rev", "1",
                "--phrase", "晚安", "--idle-ms", "500",
            ],
        ):
            run_expect_fail(desktop_bin, bad_args)

        # Relative --state-dir works cleanly in --acs-stickers-verify!
        rel_proc = subprocess.run(
            [str(desktop_bin), "--acs-stickers-verify", "--state-dir", "rel-verify"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=8.0,
        )
        assert rel_proc.returncode == 0, f"relative --state-dir failed: {rel_proc.stderr!r}"
        assert json.loads(rel_proc.stdout)["ok"] is True
    finally:
        shutil.rmtree(root, ignore_errors=True)


CASES = [
    ("v01_standalone_offline_emoji", case_v01_standalone_offline_emoji),
    ("v02_shared_library_import_search_favorites", case_v02_shared_library_import_search_favorites),
    ("v03_offline_phrase_association_and_cancel", case_v03_offline_phrase_association_and_cancel),
    ("v04_acs06_shared_original_draft_undo_and_playback", case_v04_acs06_shared_original_draft_undo_and_playback),
    ("v05_explicit_raw_gif_export_and_cancel", case_v05_explicit_raw_gif_export_and_cancel),
    ("v06_verify_cli_corrupt_recovery_and_audit", case_v06_verify_cli_corrupt_recovery_and_audit),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-135 (ACS-09) Stickers & Shared Media Verification")
    parser.add_argument("--case", default="all", choices=["all"] + [n for n, _ in CASES])
    args = parser.parse_args()
    desktop_bin = find_desktop_bin()
    selected = CASES if args.case == "all" else [(n, fn) for n, fn in CASES if n == args.case]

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
    print(f"OK: {len(selected)}/{len(selected)} ACS-09 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
