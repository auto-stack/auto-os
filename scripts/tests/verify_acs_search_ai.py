#!/usr/bin/env python3
"""
PLAN-136 (ACS-10) End-to-End Verification: Per-Source Authorized Local Search &
Explicitly Enabled Cancellable AI Assist (`acs.search-ai/1`) — V-01..V-06.

Usage:
  python3 scripts/tests/verify_acs_search_ai.py --case all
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


def case_v01_per_source_acl_and_principal_isolation(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs10-v01-"))
    try:
        st = root / "state"
        run_json_cli(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "index",
                "--caller", "015-notes", "--source", "notes", "--item-id", "n-shared",
                "--owner", "015-notes", "--visibility", "source_shared",
                "--title", "ACS Design", "--snippet", "Per-source local search",
            ],
        )
        run_json_cli(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "index",
                "--caller", "auto-jade", "--source", "jade", "--item-id", "j-private",
                "--owner", "auto-jade", "--visibility", "principal_scoped",
                "--title", "ACS Design Private", "--snippet", "JADE-SECRET-DATA",
            ],
        )
        # P0-1: Unauthorized provider cannot index or overwrite jade/notes items
        run_expect_fail(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "index",
                "--caller", "evil-app", "--source", "jade", "--item-id", "j-private",
                "--owner", "evil-app", "--visibility", "source_shared",
                "--title", "HACKED", "--snippet", "POISONED",
            ],
        )
        run_expect_fail(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "index",
                "--caller", "015-notes", "--source", "notes", "--item-id", "n-spoof",
                "--owner", "auto-jade", "--visibility", "principal_scoped",
                "--title", "Spoof", "--snippet", "Spoofed owner",
            ],
        )

        # Unauthorized explicit source query fails closed
        run_expect_fail(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "query",
                "--caller", "auto-launcher", "--sources", "notes", "--query", "ACS",
            ],
        )
        # Grant notes & jade to auto-launcher -> sees n-shared ONLY, zero leak of j-private!
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "grant", "--caller", "auto-launcher", "--source", "notes"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "grant", "--caller", "auto-launcher", "--source", "jade"],
        )
        res = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "query", "--caller", "auto-launcher", "--query", "ACS"],
        )
        assert res["local_only"] is True and res["remote_upload_bytes"] == 0
        assert [h["item_id"] for h in res["hits"]] == ["n-shared"]

        # Grant jade to auto-jade -> owner sees j-private
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "grant", "--caller", "auto-jade", "--source", "jade"],
        )
        jade_res = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "query", "--caller", "auto-jade", "--sources", "jade", "--query", "ACS"],
        )
        assert [h["item_id"] for h in jade_res["hits"]] == ["j-private"]
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v02_local_zero_upload_and_revoke_purges_cache(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs10-v02-"))
    try:
        st = root / "state"
        run_json_cli(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "index",
                "--caller", "015-notes", "--source", "notes", "--item-id", "n-1",
                "--title", "Budget Plan", "--snippet", "Local confidential draft",
            ],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "grant", "--caller", "auto-launcher", "--source", "notes"],
        )
        # Upload attempt strictly refused AND audited!
        run_expect_fail(
            desktop_bin,
            [
                "--acs-search-ai-op", "--state-dir", str(st), "--op", "query",
                "--caller", "auto-launcher", "--sources", "notes", "--query", "Budget", "--upload", "true",
            ],
        )
        audit_up = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "audit", "--caller", "desktop-host"],
        )
        assert any(e["outcome_code"] == "local_upload_forbidden" for e in audit_up["entries"])

        # Empty --sources / comma segments rejected instead of widening query
        for bad_src in ("", ",,,", "notes,"):
            run_expect_fail(
                desktop_bin,
                [
                    "--acs-search-ai-op", "--state-dir", str(st), "--op", "query",
                    "--caller", "auto-launcher", "--sources", bad_src, "--query", "Budget",
                ],
            )
        # Query populates cache; repeat hits cache
        r1 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "query", "--caller", "auto-launcher", "--sources", "notes", "--query", "Budget"],
        )
        assert r1["from_cache"] is False and len(r1["hits"]) == 1
        r2 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "query", "--caller", "auto-launcher", "--sources", "notes", "--query", "Budget"],
        )
        assert r2["from_cache"] is True

        # Revoke immediately purges cache!
        rev = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "revoke", "--caller", "auto-launcher", "--source", "notes"],
        )
        assert rev["purged_cache_entries"] == 1
        cc = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "cache_count", "--caller", "auto-launcher", "--source", "notes"],
        )
        assert cc["cached_entries"] == 0
        # Subsequent default query returns 0 hits
        r3 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "query", "--caller", "auto-launcher", "--query", "Budget"],
        )
        assert r3["hits"] == []
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v03_ai_explicit_enable_and_cancellable_stream(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs10-v03-"))
    try:
        st = root / "state"
        # Disabled by default
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_start", "--caller", "auto-ai", "--prompt", "hello", "--chunks", "4"],
        )
        q0 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "quota", "--caller", "auto-ai"],
        )
        assert q0["ai_enabled"] is False and q0["used_tokens"] == 0

        # Non-admin cannot enable AI
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_enable", "--admin", "auto-ai", "--enabled", "true"],
        )
        # Admin enables AI, starts 4-chunk stream, polls 1 chunk, cancels -> subsequent poll fails & tokens refunded!
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_enable", "--enabled", "true"],
        )
        stream = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_start", "--caller", "auto-ai", "--prompt", "SECRET-PROMPT", "--chunks", "4"],
        )
        chunk0 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_poll", "--caller", "auto-ai", "--stream-id", stream["stream_id"]],
        )
        assert chunk0["chunk_tokens"] == 25 and chunk0["status"] == "streaming"

        # Cross-caller cannot poll or cancel another caller's stream
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_poll", "--caller", "evil-app", "--stream-id", stream["stream_id"]],
        )
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_cancel", "--caller", "evil-app", "--stream-id", stream["stream_id"]],
        )

        canc = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_cancel", "--caller", "auto-ai", "--stream-id", stream["stream_id"]],
        )
        assert canc["status"] == "cancelled" and canc["tokens_reserved"] == 0
        # Double-cancel and poll after cancel both fail closed
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_cancel", "--caller", "auto-ai", "--stream-id", stream["stream_id"]],
        )
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_poll", "--caller", "auto-ai", "--stream-id", stream["stream_id"]],
        )
        # Completing a 1-chunk stream then calling cancel fails closed!
        s_done = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_start", "--caller", "auto-ai", "--prompt", "quick", "--chunks", "1"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_poll", "--caller", "auto-ai", "--stream-id", s_done["stream_id"]],
        )
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_cancel", "--caller", "auto-ai", "--stream-id", s_done["stream_id"]],
        )
        q1 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "quota", "--caller", "auto-ai"],
        )
        assert q1["used_tokens"] == 50 and q1["reserved_tokens"] == 0
        assert q1["used_tokens"] + q1["remaining_tokens"] == q1["quota_limit_tokens"]
        assert q1["cancelled_streams"] == 1 and q1["completed_streams"] == 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v04_quota_enforcement_and_disable_refunds(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs10-v04-"))
    try:
        st = root / "state"
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_enable", "--enabled", "true"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "set_quota", "--caller", "auto-ai", "--quota", "50"],
        )
        # 3 chunks (75 tokens) exceeds 50 quota
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_start", "--caller", "auto-ai", "--prompt", "big", "--chunks", "3"],
        )
        # 2 chunks (50 tokens) fits; globally disabling AI mid-stream cancels & refunds cleanly!
        s1 = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_start", "--caller", "auto-ai", "--prompt", "ok", "--chunks", "2"],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_poll", "--caller", "auto-ai", "--stream-id", s1["stream_id"]],
        )
        run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "ai_enable", "--enabled", "false"],
        )
        q = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "quota", "--caller", "auto-ai"],
        )
        assert q["ai_enabled"] is False and q["used_tokens"] == 25 and q["reserved_tokens"] == 0 and q["remaining_tokens"] == 25
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v05_verify_cli_and_content_free_audit(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs10-v05-"))
    try:
        st = root / "verify-state"
        rep = run_json_cli(desktop_bin, ["--acs-search-ai-verify", "--state-dir", str(st)])
        assert rep["contract"] == "acs.search-ai/1" and rep["ok"] is True
        assert rep["local_only_zero_upload_ok"] is True
        assert rep["revoke_purged_cache_entries"] >= 1
        assert rep["ai_explicit_enable_cancel_quota_ok"] is True

        # Re-running verify on non-fresh state_dir fails gracefully (no Rust panic!)
        proc2 = subprocess.run(
            [str(desktop_bin), "--acs-search-ai-verify", "--state-dir", str(st)],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        assert proc2.returncode != 0 and "panicked at" not in proc2.stderr

        audit = run_json_cli(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "audit", "--caller", "desktop-host"],
        )
        text = json.dumps(audit, ensure_ascii=False)
        for secret in ("Architecture", "Private Jade Credential", "summarize", str(st)):
            assert secret not in text, f"audit leaked {secret!r}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v06_corrupt_recovery_and_security_guards(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs10-v06-"))
    try:
        st = root / "state"
        st.mkdir()
        (st / "search-ai-state.json").write_text("{corrupt", encoding="utf-8")
        run_expect_fail(
            desktop_bin,
            ["--acs-search-ai-op", "--state-dir", str(st), "--op", "quota", "--caller", "auto-ai"],
        )
        assert (st / "search-ai-state.json.corrupt.bak").is_file()

        sym = root / "sym-state"
        sym.symlink_to(st)
        for bad_args in (
            ["--acs-search-ai-verify", "--state-dir", str(sym)],
            ["--acs-search-ai-verify", "--state-dir", "/tmp/../escape"],
            ["--acs-search-ai-verify", "--state-dir"],
            ["--acs-search-ai-verify", "--state-dir", str(st), "--unknown", "1"],
            ["--acs-search-ai-op", "--state-dir", str(root / "s2"), "--op", "query", "--caller", "..", "--query", "x"],
        ):
            run_expect_fail(desktop_bin, bad_args)
    finally:
        shutil.rmtree(root, ignore_errors=True)


CASES = [
    ("v01_per_source_acl_and_principal_isolation", case_v01_per_source_acl_and_principal_isolation),
    ("v02_local_zero_upload_and_revoke_purges_cache", case_v02_local_zero_upload_and_revoke_purges_cache),
    ("v03_ai_explicit_enable_and_cancellable_stream", case_v03_ai_explicit_enable_and_cancellable_stream),
    ("v04_quota_enforcement_and_disable_refunds", case_v04_quota_enforcement_and_disable_refunds),
    ("v05_verify_cli_and_content_free_audit", case_v05_verify_cli_and_content_free_audit),
    ("v06_corrupt_recovery_and_security_guards", case_v06_corrupt_recovery_and_security_guards),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-136 (ACS-10) AI & Authorized Search Verification")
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
    print(f"OK: {len(selected)}/{len(selected)} ACS-10 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
