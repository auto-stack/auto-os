#!/usr/bin/env python3
"""
PLAN-133 (ACS-06) End-to-End Verification: File Picker, Save-As, Cancel,
Open-With, Grant Expiration/Revocation, Least-Privilege Object Grants &
Draft-First Share to Chat and Notes (`acs.fileshare/1`).

Usage:
  python3 scripts/tests/verify_acs_fileshare.py --case all
  python3 scripts/tests/verify_acs_fileshare.py --case picker_least_privilege

Environment:
  AUTO_OS_DESKTOP_BIN: Optional explicit path to compiled `ui-desktop` binary.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import stat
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


def run_op(
    desktop_bin: Path,
    state_dir: Path,
    principal: str,
    op: str,
    *,
    now_ms: int = 100_000,
    ttl_ms: int | None = None,
    extra: list[str] | None = None,
) -> dict[str, Any]:
    cmd = [
        str(desktop_bin),
        "--acs-fileshare-op",
        "--state-dir",
        str(state_dir),
        "--principal",
        principal,
        "--op",
        op,
        "--now-ms",
        str(now_ms),
    ]
    if ttl_ms is not None:
        cmd.extend(["--ttl-ms", str(ttl_ms)])
    if extra:
        cmd.extend(extra)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0)
    if proc.returncode != 0:
        raise AssertionError(
            f"--acs-fileshare-op failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
        )
    return json.loads(proc.stdout)


# ---------------------------------------------------------------------------
# V-01: Reader & Browser Picker — Object-Only Grant, Sibling Denied, Explorer Reveal
# ---------------------------------------------------------------------------
def case_picker_least_privilege(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs06-v01-"))
    try:
        state_dir = root / "state"
        docs = root / "docs"
        docs.mkdir()
        book = docs / "novel.epub"
        pdf = docs / "paper.pdf"
        sibling = docs / "sibling-secret.txt"
        book.write_text("READER-EPUB-CONTENT", encoding="utf-8")
        pdf.write_text("BROWSER-PDF-CONTENT", encoding="utf-8")
        sibling.write_text("TOP-SECRET-SIBLING", encoding="utf-8")

        # 1. Reader picks novel.epub (filter matches epub)
        r_pick = run_op(
            desktop_bin, state_dir, "018-book-reader", "pick",
            ttl_ms=10_000, extra=["--allow-ext", "epub,pdf", "--paths", str(book)],
        )
        assert r_pick["ok"] is True and r_pick["result"]["outcome"] == "granted"
        r_grant = r_pick["result"]["grants"][0]
        assert r_grant["display_name"] == "novel.epub"
        assert r_grant["parent_dir_granted"] is False
        assert str(docs) not in json.dumps(r_grant)  # No full host path leaked

        # 2. Browser picks paper.pdf
        b_pick = run_op(
            desktop_bin, state_dir, "auto-scape", "pick",
            ttl_ms=10_000, extra=["--allow-ext", "pdf,html", "--paths", str(pdf)],
        )
        assert b_pick["ok"] is True and b_pick["result"]["outcome"] == "granted"
        b_grant = b_pick["result"]["grants"][0]

        # 3. Each app reads its own granted object
        r_read = run_op(desktop_bin, state_dir, "018-book-reader", "read", extra=["--grant-id", r_grant["grant_id"]])
        assert r_read["ok"] is True and r_read["utf8_preview"] == "READER-EPUB-CONTENT"
        b_read = run_op(desktop_bin, state_dir, "auto-scape", "read", extra=["--grant-id", b_grant["grant_id"]])
        assert b_read["ok"] is True and b_read["utf8_preview"] == "BROWSER-PDF-CONTENT"

        # 4. Cross-principal access denied
        cross = run_op(desktop_bin, state_dir, "auto-scape", "read", extra=["--grant-id", r_grant["grant_id"]])
        assert cross["ok"] is False and cross["error"]["code"] == "principal_mismatch"

        # 5. Sibling / parent directory traversal denied
        sib = run_op(
            desktop_bin, state_dir, "018-book-reader", "sibling",
            extra=["--grant-id", r_grant["grant_id"], "--sibling", "sibling-secret.txt"],
        )
        assert sib["ok"] is False and sib["error"]["code"] == "parent_dir_not_granted"

        # 6. Explorer reveal succeeds without granting parent dir to caller
        rev = run_op(desktop_bin, state_dir, "auto-scape", "reveal", extra=["--grant-id", b_grant["grant_id"]])
        assert rev["ok"] is True
        assert rev["action"]["explorer_app_id"] == "027-file-manager"
        assert rev["action"]["display_name"] == "paper.pdf"
        assert rev["action"]["caller_parent_dir_granted"] is False

        # 7. Filter mismatch rejected with zero grant minted
        bad_ext = run_op(
            desktop_bin, state_dir, "018-book-reader", "pick",
            extra=["--allow-ext", "epub", "--paths", str(sibling)],
        )
        assert bad_ext["ok"] is False and bad_ext["error"]["code"] == "filter_mismatch"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-02: Save-As Single Target Atomic Write & Cancel Semantics
# ---------------------------------------------------------------------------
def case_save_and_cancel(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs06-v02-"))
    try:
        state_dir = root / "state"
        out_dir = root / "exports"
        out_dir.mkdir()
        existing = out_dir / "keep.txt"
        existing.write_text("ORIGINAL-SAFE", encoding="utf-8")
        new_target = out_dir / "saved-from-browser.txt"

        # 1. Picker cancel & Save-As cancel mint zero grants & touch zero files
        p_can = run_op(desktop_bin, state_dir, "018-book-reader", "pick", extra=["--cancel", "1"])
        assert p_can["ok"] is True and p_can["result"]["outcome"] == "cancelled"
        s_can = run_op(desktop_bin, state_dir, "auto-scape", "save", extra=["--cancel", "1"])
        assert s_can["ok"] is True and s_can["result"]["outcome"] == "cancelled"
        assert existing.read_text(encoding="utf-8") == "ORIGINAL-SAFE"
        assert not new_target.exists()
        assert run_op(desktop_bin, state_dir, "auto-scape", "status")["status"]["grant_count"] == 0

        # 2. Confirmed Save-As writes atomically to target only; read on WriteSingleTarget denied
        s_ok = run_op(
            desktop_bin, state_dir, "auto-scape", "save",
            ttl_ms=5_000, extra=["--target", str(new_target)],
        )
        assert s_ok["ok"] is True and s_ok["result"]["outcome"] == "granted"
        sgid = s_ok["result"]["grant"]["grant_id"]
        assert s_ok["result"]["grant"]["mode"] == "write_single_target"

        wrong_read = run_op(desktop_bin, state_dir, "auto-scape", "read", extra=["--grant-id", sgid])
        assert wrong_read["ok"] is False and wrong_read["error"]["code"] == "wrong_grant_mode"

        w_ok = run_op(
            desktop_bin, state_dir, "auto-scape", "write",
            extra=["--grant-id", sgid, "--content", "EXPORTED-BY-AUTOSCAPE"],
        )
        assert w_ok["ok"] is True
        assert new_target.read_text(encoding="utf-8") == "EXPORTED-BY-AUTOSCAPE"
        assert existing.read_text(encoding="utf-8") == "ORIGINAL-SAFE"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-03: Open-With Handler Discovery, Target-Scoped Handoff & Cancel
# ---------------------------------------------------------------------------
def case_open_with(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs06-v03-"))
    try:
        state_dir = root / "state"
        docs = root / "docs"
        docs.mkdir()
        pdf = docs / "manual.pdf"
        pdf.write_text("PDF-MANUAL-BODY", encoding="utf-8")

        pick = run_op(
            desktop_bin, state_dir, "027-file-manager", "pick",
            ttl_ms=10_000, extra=["--paths", str(pdf)],
        )
        src_gid = pick["result"]["grants"][0]["grant_id"]

        # 1. List handlers matching .pdf -> includes 018-book-reader & auto-scape, NOT 015-notes
        handlers = run_op(
            desktop_bin, state_dir, "027-file-manager", "list-handlers",
            extra=["--grant-id", src_gid],
        )
        assert handlers["ok"] is True
        ids = {h["app_id"] for h in handlers["handlers"]}
        assert "018-book-reader" in ids and "auto-scape" in ids and "015-notes" not in ids

        # 2. Unsupported handler rejected
        bad_h = run_op(
            desktop_bin, state_dir, "027-file-manager", "open-with",
            extra=["--grant-id", src_gid, "--target-app", "015-notes"],
        )
        assert bad_h["ok"] is False and bad_h["error"]["code"] == "unsupported_handler"

        # 3. Cancel open-with returns cancelled with zero handoff grant
        can = run_op(
            desktop_bin, state_dir, "027-file-manager", "open-with",
            extra=["--grant-id", src_gid, "--cancel", "1"],
        )
        assert can["ok"] is True and can["result"]["outcome"] == "cancelled"

        # 4. Dispatch to 018-book-reader -> fresh grant usable ONLY by 018-book-reader!
        disp = run_op(
            desktop_bin, state_dir, "027-file-manager", "open-with",
            ttl_ms=5_000, extra=["--grant-id", src_gid, "--target-app", "018-book-reader"],
        )
        assert disp["ok"] is True and disp["result"]["outcome"] == "dispatched"
        hgid = disp["result"]["handoff_grant"]["grant_id"]
        assert hgid != src_gid
        assert run_op(desktop_bin, state_dir, "027-file-manager", "read", extra=["--grant-id", hgid])["error"]["code"] == "principal_mismatch"
        reader_read = run_op(desktop_bin, state_dir, "018-book-reader", "read", extra=["--grant-id", hgid])
        assert reader_read["ok"] is True and reader_read["utf8_preview"] == "PDF-MANUAL-BODY"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-04: Grant Expiration & Revocation Fail Closed
# ---------------------------------------------------------------------------
def case_expiry_and_revocation(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs06-v04-"))
    try:
        state_dir = root / "state"
        docs = root / "docs"
        docs.mkdir()
        f1 = docs / "one.epub"
        f2 = docs / "two.epub"
        f1.write_text("ONE", encoding="utf-8")
        f2.write_text("TWO", encoding="utf-8")

        p1 = run_op(
            desktop_bin, state_dir, "018-book-reader", "pick",
            now_ms=10_000, ttl_ms=2_000, extra=["--paths", str(f1)],
        )
        g1 = p1["result"]["grants"][0]["grant_id"]

        # Valid before TTL
        assert run_op(desktop_bin, state_dir, "018-book-reader", "read", now_ms=11_999, extra=["--grant-id", g1])["ok"] is True
        # Expired at & after TTL -> read, open-with, reveal, and share-draft all fail with grant_expired!
        for op_name, extra in (
            ("read", ["--grant-id", g1]),
            ("reveal", ["--grant-id", g1]),
            ("open-with", ["--grant-id", g1, "--target-app", "017-chat"]),
            ("share-draft", ["--target-app", "017-chat", "--destination", "room:1", "--grant-ids", g1]),
        ):
            res = run_op(desktop_bin, state_dir, "018-book-reader", op_name, now_ms=12_000, extra=extra)
            assert res["ok"] is False and res["error"]["code"] == "grant_expired", f"{op_name}: {res}"

        # Explicit revocation fails closed even before TTL
        p2 = run_op(
            desktop_bin, state_dir, "018-book-reader", "pick",
            now_ms=10_000, ttl_ms=60_000, extra=["--paths", str(f2)],
        )
        g2 = p2["result"]["grants"][0]["grant_id"]
        assert run_op(desktop_bin, state_dir, "desktop-host", "revoke", now_ms=10_100, extra=["--grant-id", g2])["ok"] is True
        rev_read = run_op(desktop_bin, state_dir, "018-book-reader", "read", now_ms=10_200, extra=["--grant-id", g2])
        assert rev_read["ok"] is False and rev_read["error"]["code"] == "grant_revoked"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-05: Draft-First Share to Chat & Notes (No Auto-Send, Confirm, Cancel, Expiry)
# ---------------------------------------------------------------------------
def case_draft_share_chat_and_notes(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs06-v05-"))
    try:
        state_dir = root / "state"
        docs = root / "docs"
        docs.mkdir()
        report = docs / "report.pdf"
        excerpt = docs / "excerpt.md"
        report.write_text("REPORT-PDF-DATA", encoding="utf-8")
        excerpt.write_text("# Book Excerpt", encoding="utf-8")

        g_pdf = run_op(
            desktop_bin, state_dir, "auto-scape", "pick",
            now_ms=10_000, ttl_ms=10_000, extra=["--paths", str(report)],
        )["result"]["grants"][0]["grant_id"]
        g_md = run_op(
            desktop_bin, state_dir, "018-book-reader", "pick",
            now_ms=10_000, ttl_ms=10_000, extra=["--paths", str(excerpt)],
        )["result"]["grants"][0]["grant_id"]

        # 1. Browser shares report.pdf to 017-chat -> enters PendingUserConfirmation, ZERO sent!
        chat_draft = run_op(
            desktop_bin, state_dir, "auto-scape", "share-draft",
            now_ms=10_500, ttl_ms=5_000,
            extra=["--target-app", "017-chat", "--destination", "dm:alice", "--caption", "FYI", "--grant-ids", g_pdf],
        )
        assert chat_draft["ok"] is True
        did_chat = chat_draft["draft"]["draft_id"]
        assert chat_draft["draft"]["state"] == "pending_user_confirmation"
        assert run_op(desktop_bin, state_dir, "017-chat", "status")["status"]["committed_chat_count"] == 0

        # Source app CANNOT self-confirm!
        self_conf = run_op(
            desktop_bin, state_dir, "auto-scape", "share-confirm",
            now_ms=10_600, extra=["--draft-id", did_chat, "--user-confirmed", "1"],
        )
        assert self_conf["ok"] is False and self_conf["error"]["code"] == "self_confirm_denied"
        assert run_op(desktop_bin, state_dir, "017-chat", "status")["status"]["committed_chat_count"] == 0

        # User confirms in 017-chat -> committed once; double-confirm rejected; survives source grant revocation!
        conf = run_op(
            desktop_bin, state_dir, "017-chat", "share-confirm",
            now_ms=10_700, extra=["--draft-id", did_chat, "--user-confirmed", "1"],
        )
        assert conf["ok"] is True and conf["receipt"]["attachment_count"] == 1
        assert run_op(desktop_bin, state_dir, "017-chat", "status")["status"]["committed_chat_count"] == 1
        dup = run_op(
            desktop_bin, state_dir, "017-chat", "share-confirm",
            now_ms=10_800, extra=["--draft-id", did_chat, "--user-confirmed", "1"],
        )
        assert dup["ok"] is False and dup["error"]["code"] == "draft_already_finalized"
        assert run_op(desktop_bin, state_dir, "auto-scape", "revoke", now_ms=10_900, extra=["--grant-id", g_pdf])["ok"] is True
        assert (state_dir / "committed" / "017-chat" / did_chat / "att-1.bin").read_text(encoding="utf-8") == "REPORT-PDF-DATA"

        # 2. Reader shares excerpt.md to 015-notes -> pending -> user cancels -> staged cleaned, zero committed!
        notes_draft = run_op(
            desktop_bin, state_dir, "018-book-reader", "share-draft",
            now_ms=11_000, ttl_ms=5_000,
            extra=["--target-app", "015-notes", "--destination", "Reading", "--grant-ids", g_md],
        )
        did_notes = notes_draft["draft"]["draft_id"]
        assert (state_dir / "staged" / did_notes).is_dir()
        can_notes = run_op(
            desktop_bin, state_dir, "015-notes", "share-cancel",
            now_ms=11_100, extra=["--draft-id", did_notes],
        )
        assert can_notes["ok"] is True and can_notes["draft"]["state"] == "cancelled"
        assert not (state_dir / "staged" / did_notes).exists()
        assert run_op(desktop_bin, state_dir, "015-notes", "status")["status"]["committed_notes_count"] == 0

        # 3. Expired Notes draft rejected & staged cleaned
        exp_draft = run_op(
            desktop_bin, state_dir, "018-book-reader", "share-draft",
            now_ms=11_200, ttl_ms=1_000,
            extra=["--target-app", "015-notes", "--destination", "Reading", "--grant-ids", g_md],
        )
        did_exp = exp_draft["draft"]["draft_id"]
        exp_res = run_op(
            desktop_bin, state_dir, "015-notes", "share-confirm",
            now_ms=15_000, extra=["--draft-id", did_exp, "--user-confirmed", "1"],
        )
        assert exp_res["ok"] is False and exp_res["error"]["code"] == "draft_expired"
        assert not (state_dir / "staged" / did_exp).exists()

        # 4. Self-targeting share (017-chat -> 017-chat) still blocked from self-confirm;
        #    repeatable --path handles filenames containing commas; rogue-app status sees ZERO leaks!
        comma_file = docs / "summary,v2.pdf"
        comma_file.write_text("COMMA-PDF", encoding="utf-8")
        g_multi = run_op(
            desktop_bin, state_dir, "017-chat", "pick",
            now_ms=11_300, ttl_ms=10_000,
            extra=["--mode", "multiple", "--path", str(report), "--path", str(comma_file)],
        )
        assert g_multi["ok"] is True and len(g_multi["result"]["grants"]) == 2
        g_ids = ",".join(g["grant_id"] for g in g_multi["result"]["grants"])
        d_self = run_op(
            desktop_bin, state_dir, "017-chat", "share-draft",
            now_ms=11_350, ttl_ms=5_000,
            extra=["--target-app", "017-chat", "--destination", "saved", "--grant-ids", g_ids],
        )["draft"]["draft_id"]
        assert run_op(
            desktop_bin, state_dir, "017-chat", "share-confirm",
            now_ms=11_400, extra=["--draft-id", d_self, "--user-confirmed", "1"],
        )["error"]["code"] == "self_confirm_denied"
        rogue_st = run_op(desktop_bin, state_dir, "rogue-app", "status", now_ms=11_450)["status"]
        assert rogue_st["grant_count"] == 0 and rogue_st["committed_chat_count"] == 0 and rogue_st["audit_count"] == 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-06: Symlink, Traversal, Private Perms & Multi-Process Lock Integrity
# ---------------------------------------------------------------------------
def case_security_and_concurrency(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs06-v06-"))
    try:
        state_dir = root / "state"
        docs = root / "docs"
        docs.mkdir()
        real_file = docs / "real.txt"
        real_file.write_text("REAL", encoding="utf-8")
        sym_file = docs / "sym.txt"
        os.symlink(real_file, sym_file)

        # 1. Symlink file rejected on pick & save
        assert run_op(desktop_bin, state_dir, "018-book-reader", "pick", extra=["--paths", str(sym_file)])["error"]["code"] == "path_violation"
        assert run_op(desktop_bin, state_dir, "auto-scape", "save", extra=["--target", str(sym_file)])["error"]["code"] == "path_violation"

        # 2. Traversal `..` rejected
        trav = str(docs) + "/../docs/real.txt"
        assert run_op(desktop_bin, state_dir, "018-book-reader", "pick", extra=["--paths", trav])["error"]["code"] == "path_violation"

        # 3. 4 concurrent OS processes picking files simultaneously -> all succeed with 4 distinct grants & 0o600 state
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                pool.submit(
                    run_op, desktop_bin, state_dir, "018-book-reader", "pick",
                    now_ms=10_000 + i, extra=["--paths", str(real_file)],
                )
                for i in range(4)
            ]
            results = [f.result(timeout=8.0) for f in futs]
        assert all(r["ok"] for r in results)
        gids = {r["result"]["grants"][0]["grant_id"] for r in results}
        assert len(gids) == 4

        st_mode = stat.S_IMODE(os.lstat(state_dir / "fileshare-state.json").st_mode)
        dir_mode = stat.S_IMODE(os.lstat(state_dir).st_mode)
        assert st_mode == 0o600, f"expected 0o600, got {oct(st_mode)}"
        assert dir_mode == 0o700, f"expected 0o700, got {oct(dir_mode)}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-07: Content-Free Audit Verification CLI
# ---------------------------------------------------------------------------
def case_content_free_audit(desktop_bin: Path) -> None:
    work_dir = Path(tempfile.mkdtemp(prefix="autoos-acs06-v07-"))
    try:
        proc = subprocess.run(
            [str(desktop_bin), "--acs-fileshare-verify", "--work-dir", str(work_dir)],
            capture_output=True,
            text=True,
            timeout=8.0,
        )
        if proc.returncode != 0:
            raise AssertionError(
                f"--acs-fileshare-verify failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
            )
        rep = json.loads(proc.stdout)
        assert rep["contract"] == "acs.fileshare/1"
        assert rep["ok"] is True
        assert rep["content_free_audit"] is True
        assert rep["committed_chat_count"] == 1
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


CASES = [
    ("picker_least_privilege", case_picker_least_privilege),
    ("save_and_cancel", case_save_and_cancel),
    ("open_with", case_open_with),
    ("expiry_and_revocation", case_expiry_and_revocation),
    ("draft_share_chat_and_notes", case_draft_share_chat_and_notes),
    ("security_and_concurrency", case_security_and_concurrency),
    ("content_free_audit", case_content_free_audit),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-133 (ACS-06) File & Share Verification")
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
    print(f"OK: {len(selected)}/{len(selected)} ACS-06 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
