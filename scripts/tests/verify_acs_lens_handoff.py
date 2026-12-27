#!/usr/bin/env python3
"""PLAN-140 (ACS-21B): End-to-end verification for `acs.lens-handoff/1`.

Cases:
  V-01  Dual real sources (autoui_text + autoscape_web) one-shot handoff, designated selection only
  V-02  Negative matrix: empty selection, TTL expiry, clock regression, cross-principal, wrong receiver, revocation
  V-03  Window switch / source destroy / revision bump invalidate pending handoffs; delivered snapshot stays immutable
  V-04  Privacy & protected password field / sensitive URL refusal (zero pending handoffs created)
  V-05  Attachment-free Notes text save, honest source_locator_available=false, request_id idempotency & reopen check
  V-06  Content-free audit, invalid-caller redaction, tampered-state quarantine, perms, strict CLI & symlink guards
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import stat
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
    r = run_bin(binary, ["--acs-lens-handoff-op", *args])
    assert_eq(r.returncode, 0, f"handoff op failed ({args}): {r.stderr}")
    return json.loads(r.stdout)


def op_err(binary: str, args: list[str], expected_substr: str) -> str:
    r = run_bin(binary, ["--acs-lens-handoff-op", *args])
    assert r.returncode != 0, f"expected failure for {args}, got rc=0: {r.stdout}"
    assert expected_substr in r.stderr.lower(), (
        f"expected {expected_substr!r} in stderr for {args}, got {r.stderr!r}"
    )
    return r.stderr


def case_v01_dual_sources_one_shot(binary: str, tmp: Path) -> None:
    sd = str(tmp / "state")
    # 1. AutoUI source (`auto-os-config`)
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "surf-ui-1",
            "--source-kind", "autoui_text",
            "--source-app", "auto-os-config",
            "--focused", "true",
        ],
    )
    ui_text = "网络代理设置：仅本机离线"
    h_ui = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "surf-ui-1",
            "--text", ui_text,
            "--title", "AutoOS 设置",
            "--locator-available", "false",
            "--now-ms", "10000",
        ],
    )
    assert_eq(h_ui["reads_prior_window_history"], False, "designated selection only")
    assert h_ui["handoff_id"].startswith("hoff-") and len(h_ui["handoff_id"]) == 37

    snap_ui = op_ok(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_ui["handoff_id"],
            "--now-ms", "10500",
        ],
    )
    assert_eq(snap_ui["source_kind"], "autoui_text", "autoui_text source_kind")
    assert_eq(snap_ui["selected_text"], ui_text, "exact AutoUI selected text")
    assert_eq(
        snap_ui["selection_sha256"],
        hashlib.sha256(ui_text.encode("utf-8")).hexdigest(),
        "AutoUI sha256",
    )
    assert_eq(snap_ui["reads_prior_window_history"], False, "no prior history")
    assert_eq(snap_ui["structured_preview"]["capabilities"]["live_ocr"], False, "honest live_ocr")

    # Strict one-shot: second redeem fails
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_ui["handoff_id"],
            "--now-ms", "10600",
        ],
        "already redeemed",
    )

    # Prior-window history access explicitly forbidden
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "surf-ui-1",
            "--text", "x",
            "--prior-history", "true",
        ],
        "prior-window history",
    )

    # 2. AutoScape web source (`auto-scape`)
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "surf-web-1",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
    )
    web_text = "# AutoLens\n参考 [规范](https://docs.autostack.local/lens)"
    h_web = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "surf-web-1",
            "--text", web_text,
            "--title", "AutoScape 文档页",
            "--locator-available", "true",
            "--locator", "https://docs.autostack.local/lens#sec-1",
            "--now-ms", "20000",
        ],
    )
    snap_web = op_ok(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_web["handoff_id"],
            "--now-ms", "20200",
        ],
    )
    assert_eq(snap_web["source_kind"], "autoscape_web", "autoscape_web source_kind")
    assert_eq(snap_web["selected_text"], web_text, "exact web selected text")
    assert_eq(snap_web["source_locator_available"], True, "web locator available")
    assert_eq(snap_web["source_locator"], "https://docs.autostack.local/lens#sec-1", "web locator")
    assert_eq(len(snap_web["structured_preview"]["links"]), 1, "ACS-21A link extract reused")


def case_v02_negative_matrix(binary: str, tmp: Path) -> None:
    sd = str(tmp / "state")
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "s1",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
    )

    # Empty / whitespace selection
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "s1",
            "--text", "   \n\t ",
        ],
        "empty",
    )

    # Wrong receiver at create
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "s1",
            "--receiver", "017-chat",
            "--text", "hello",
        ],
        "wrong handoff receiver",
    )

    h = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "s1",
            "--text", "hello",
            "--ttl-ms", "5000",
            "--now-ms", "50000",
        ],
    )
    # Wrong receiver at redeem
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "017-chat",
            "--principal", "alice",
            "--handoff-id", h["handoff_id"],
            "--now-ms", "50100",
        ],
        "wrong handoff receiver",
    )
    # Cross-principal redeem
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "bob",
            "--handoff-id", h["handoff_id"],
            "--now-ms", "50100",
        ],
        "cross-principal",
    )
    # Clock regression
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h["handoff_id"],
            "--now-ms", "49999",
        ],
        "clock regression",
    )
    # TTL expiry
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h["handoff_id"],
            "--now-ms", "55001",
        ],
        "expired",
    )

    # Revocation
    h2 = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "s1",
            "--text", "revoke me",
            "--now-ms", "60000",
        ],
    )
    op_ok(
        binary,
        [
            "revoke-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--handoff-id", h2["handoff_id"],
        ],
    )
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h2["handoff_id"],
            "--now-ms", "60100",
        ],
        "revoked",
    )


def case_v03_invalidation_and_snapshot_immutability(binary: str, tmp: Path) -> None:
    sd = str(tmp / "state")
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
    )
    # Create & deliver snapshot BEFORE refresh/switch/destroy
    h_deliv = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--text", "Immutable delivered paragraph",
            "--title", "Live Doc",
            "--now-ms", "1000",
        ],
    )
    snap = op_ok(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_deliv["handoff_id"],
            "--now-ms", "1100",
        ],
    )

    # 1. Revision bump invalidates undelivered handoff
    h_pend_rev = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--text", "Pending before revision",
            "--now-ms", "2000",
        ],
    )
    ev1 = op_ok(
        binary,
        [
            "source-event",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--event", "bump_revision",
        ],
    )
    assert_eq(ev1["invalidated_pending_handoffs"], 1, "revision bump invalidated 1")
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_pend_rev["handoff_id"],
            "--now-ms", "2100",
        ],
        "revision_changed",
    )

    # 2. Window switch invalidates undelivered handoff
    h_pend_sw = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--text", "Pending before window switch",
            "--now-ms", "3000",
        ],
    )
    ev2 = op_ok(
        binary,
        [
            "source-event",
            "--state-dir", sd,
            "--caller", "desktop-host",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--event", "switch_window",
        ],
    )
    assert_eq(ev2["invalidated_pending_handoffs"], 1, "window switch invalidated 1")
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_pend_sw["handoff_id"],
            "--now-ms", "3100",
        ],
        "window_switched",
    )

    # 3. Source destroy invalidates undelivered handoff
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-b",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
    )
    h_pend_des = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-b",
            "--text", "Pending before destroy",
            "--now-ms", "4000",
        ],
    )
    op_ok(
        binary,
        [
            "source-event",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-b",
            "--event", "destroy_source",
        ],
    )
    op_err(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_pend_des["handoff_id"],
            "--now-ms", "4100",
        ],
        "source_destroyed",
    )

    # Already-delivered snapshot remains completely immutable after source refresh & destroy!
    op_ok(
        binary,
        [
            "source-event",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-a",
            "--event", "destroy_source",
        ],
    )
    inspected = op_ok(
        binary,
        [
            "inspect-snapshot",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--snapshot-id", snap["snapshot_id"],
        ],
    )
    assert_eq(inspected["selected_text"], "Immutable delivered paragraph", "snapshot text immutable")
    assert_eq(inspected["selection_sha256"], snap["selection_sha256"], "snapshot sha256 immutable")
    assert_eq(inspected["immutable"], True, "immutable flag")

    # 4. Regression checks: register_surface(focused=false), self-switch, unfocused->s3 switch, cross-app hijack
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "token-panel",
            "--source-kind", "autoui_text",
            "--source-app", "auto-os-config",
            "--focused", "true",
        ],
    )
    h_tok = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "token-panel",
            "--text", "No synthetic url",
            "--locator-available", "false",
            "--now-ms", "5000",
        ],
    )
    snap_tok = op_ok(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h_tok["handoff_id"],
            "--now-ms", "5100",
        ],
    )
    assert_eq(snap_tok["structured_preview"]["url"], "", "no synthetic autoui:// URL")
    assert_eq(snap_tok["structured_preview"]["privacy"]["sensitive_url"], False, "no false sensitive_url")

    # Re-register focused surface as unfocused must NOT corrupt state
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "token-panel",
            "--source-kind", "autoui_text",
            "--source-app", "auto-os-config",
            "--focused", "false",
        ],
    )
    # Cross-app hijack must fail
    op_err(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "token-panel",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
        "unauthorized source",
    )
    # Self-switch rejected; --next-active-surface on bump_revision rejected
    op_err(
        binary,
        [
            "source-event",
            "--state-dir", sd,
            "--caller", "desktop-host",
            "--principal", "alice",
            "--surface-id", "token-panel",
            "--event", "switch_window",
            "--next-active-surface", "token-panel",
        ],
        "cannot equal",
    )
    op_err(
        binary,
        [
            "source-event",
            "--state-dir", sd,
            "--caller", "auto-os-config",
            "--principal", "alice",
            "--surface-id", "token-panel",
            "--event", "bump_revision",
            "--next-active-surface", "tab-a",
        ],
        "only valid with",
    )


def case_v04_privacy_and_protected_fields(binary: str, tmp: Path) -> None:
    sd = str(tmp / "state")
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-priv",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
    )
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-priv",
            "--text", "private text",
            "--in-private", "true",
        ],
        "in_private_session",
    )
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-priv",
            "--text", "P@ssw0rd!",
            "--protected-field", "true",
        ],
        "protected_password_field",
    )
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "tab-priv",
            "--text", "account number",
            "--locator-available", "true",
            "--locator", "https://bank.example.com/login",
        ],
        "sensitive_url",
    )

    state_json = json.loads((Path(sd) / "acs-lens-handoff-state.json").read_text(encoding="utf-8"))
    assert_eq(len(state_json["handoffs"]), 0, "privacy refusals must create 0 handoffs")


def case_v05_notes_attachment_free_and_idempotency(binary: str, tmp: Path) -> None:
    sd = str(tmp / "state")
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", sd,
            "--caller", "shell-notifications",
            "--principal", "alice",
            "--surface-id", "notif-1",
            "--source-kind", "autoui_text",
            "--source-app", "shell-notifications",
            "--focused", "true",
        ],
    )
    excerpt = "系统更新已就绪，重启后生效。"
    h = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", sd,
            "--caller", "shell-notifications",
            "--principal", "alice",
            "--surface-id", "notif-1",
            "--text", excerpt,
            "--title", "系统通知中心",
            "--locator-available", "false",
            "--now-ms", "1000",
        ],
    )
    snap = op_ok(
        binary,
        [
            "redeem-handoff",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--handoff-id", h["handoff_id"],
            "--now-ms", "1100",
        ],
    )

    # First save
    rec1 = op_ok(
        binary,
        [
            "save-notes-text",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--snapshot-id", snap["snapshot_id"],
            "--request-id", "notes-req-01",
            "--note", "纯文字摘录备注",
        ],
    )
    assert_eq(rec1["deduplicated"], False, "first save not deduplicated")
    assert_eq(rec1["record"]["attachments_count"], 0, "0 attachments")
    assert_eq(rec1["record"]["attachments"], [], "empty attachments list")
    assert_eq(rec1["record"]["source_locator_available"], False, "honest locator false")
    assert_eq(rec1["record"]["source_locator"], None, "no fabricated jump-back link")

    # Retry with identical request_id & payload -> deduplicated
    rec2 = op_ok(
        binary,
        [
            "save-notes-text",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--snapshot-id", snap["snapshot_id"],
            "--request-id", "notes-req-01",
            "--note", "纯文字摘录备注",
        ],
    )
    assert_eq(rec2["deduplicated"], True, "retry deduplicated")
    assert_eq(rec2["record"]["record_id"], rec1["record"]["record_id"], "same record_id")

    # Retry with same request_id & DIFFERENT payload -> rejected
    op_err(
        binary,
        [
            "save-notes-text",
            "--state-dir", sd,
            "--caller", "auto-lens",
            "--principal", "alice",
            "--snapshot-id", snap["snapshot_id"],
            "--request-id", "notes-req-01",
            "--note", "tampered note",
        ],
        "different payload",
    )

    # Reopen Notes in fresh process & verify exact text, source, 0 attachments, 0 duplicates
    reopened = op_ok(
        binary,
        [
            "reopen-notes",
            "--state-dir", sd,
            "--caller", "015-notes",
            "--principal", "alice",
        ],
    )
    assert_eq(reopened["count"], 1, "exactly 1 record on reopen")
    rec = reopened["records"][0]
    assert_eq(rec["selected_text"], excerpt, "exact text on reopen")
    assert_eq(rec["source_app"], "shell-notifications", "source_app on reopen")
    assert_eq(rec["attachments_count"], 0, "0 attachments on reopen")
    assert_eq(rec["source_locator_available"], False, "honest locator on reopen")
    assert_eq(rec["source_locator"], None, "null locator on reopen")

    # Cross-principal reopen sees 0 records
    bob_reopen = op_ok(
        binary,
        [
            "reopen-notes",
            "--state-dir", sd,
            "--caller", "015-notes",
            "--principal", "bob",
        ],
    )
    assert_eq(bob_reopen["count"], 0, "bob cannot see alice's Notes records")


def case_v06_audit_quarantine_cli_and_symlinks(binary: str, tmp: Path) -> None:
    # 1. Discover is read-only & rejects --state-dir without creating directory
    disc = op_ok(binary, ["discover"])
    assert_eq(disc["contract"], "acs.lens-handoff/1", "discover contract")
    assert_eq(disc["one_shot"], True, "one_shot")
    assert_eq(disc["reads_prior_window_history"], False, "no prior history")

    never_dir = tmp / "never_created"
    op_err(binary, ["discover", "--state-dir", str(never_dir)], "not permitted")
    assert not never_dir.exists(), "discover must not create state-dir"
    op_err(binary, ["bogus-op", "--state-dir", str(never_dir)], "unknown")
    assert not never_dir.exists(), "bogus op must not create state-dir"
    op_err(
        binary,
        ["reopen-notes", "--state-dir", str(never_dir), "--caller", "evil-app", "--principal", "alice"],
        "unauthorized",
    )
    assert not never_dir.exists(), "unauthorized reopen-notes must not create state-dir"

    # 2. Content-free audit + invalid caller redaction + permissions + concurrent one-shot race
    sd = tmp / "state_v06"
    op_err(
        binary,
        [
            "create-handoff",
            "--state-dir", str(sd),
            "--caller", "https://secret-caller.corp/token99",
            "--principal", "alice",
            "--surface-id", "missing",
            "--text", "TOP_SECRET_SELECTION_XYZ",
        ],
        "invalid",
    )
    op_ok(
        binary,
        [
            "register-surface",
            "--state-dir", str(sd),
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "race-s1",
            "--source-kind", "autoscape_web",
            "--source-app", "auto-scape",
            "--focused", "true",
        ],
    )
    h_race = op_ok(
        binary,
        [
            "create-handoff",
            "--state-dir", str(sd),
            "--caller", "auto-scape",
            "--principal", "alice",
            "--surface-id", "race-s1",
            "--text", "Concurrent one-shot",
            "--now-ms", "9000",
        ],
    )

    def race_redeem(_i: int) -> int:
        return run_bin(
            binary,
            [
                "--acs-lens-handoff-op",
                "redeem-handoff",
                "--state-dir", str(sd),
                "--caller", "auto-lens",
                "--principal", "alice",
                "--handoff-id", h_race["handoff_id"],
                "--now-ms", "9100",
            ],
        ).returncode

    with ThreadPoolExecutor(max_workers=4) as pool:
        rcs = list(pool.map(race_redeem, range(4)))
    assert_eq(rcs.count(0), 1, f"exactly 1 concurrent redeem must succeed, got {rcs}")
    assert_eq(len([c for c in rcs if c != 0]), 3, "3 concurrent redeems must fail")

    audit = op_ok(binary, ["audit-tail", "--state-dir", str(sd), "--limit", "20"])
    raw_audit = json.dumps(audit)
    for leak in ("secret-caller.corp", "token99", "TOP_SECRET_SELECTION_XYZ", str(tmp)):
        assert leak not in raw_audit, f"audit leaked {leak!r}"
    assert "<invalid_caller>" in raw_audit, "invalid caller must be redacted"

    state_file = sd / "acs-lens-handoff-state.json"
    if os.name == "posix":
        assert_eq(stat.S_IMODE(sd.stat().st_mode), 0o700, "state_dir 0o700")
        assert_eq(stat.S_IMODE(state_file.stat().st_mode), 0o600, "state file 0o600")

    # 3. Tampered valid JSON audit outcome quarantined to .corrupt.bak
    forged = json.loads(state_file.read_text(encoding="utf-8"))
    forged["audit"][0]["outcome"] = "FORGED_OUTCOME_SECRET"
    state_file.write_text(json.dumps(forged), encoding="utf-8")
    q = op_ok(binary, ["audit-tail", "--state-dir", str(sd)])
    assert_eq(q["quarantined_corrupt_state"], True, "tampered audit outcome quarantined")
    assert_eq(len(list(sd.glob("*.corrupt.bak"))), 1, "1 .corrupt.bak file")

    # 4. FIFO at state file rejected immediately without hanging
    fifo_dir = tmp / "fifo_sd"
    fifo_dir.mkdir()
    os.mkfifo(fifo_dir / "acs-lens-handoff-state.json")
    op_err(binary, ["audit-tail", "--state-dir", str(fifo_dir)], "non-regular")

    # 4. Symlink / '..' / bare '/' rejected
    real_dir = tmp / "real_sd"
    real_dir.mkdir()
    link_dir = tmp / "link_sd"
    os.symlink(real_dir, link_dir)
    op_err(binary, ["audit-tail", "--state-dir", str(link_dir)], "symlink")
    op_err(binary, ["audit-tail", "--state-dir", f"{tmp}/a/../b"], "'..'")
    op_err(binary, ["audit-tail", "--state-dir", "/"], "root")

    # 5. Built-in --acs-lens-handoff-verify passes
    r_ver = run_bin(binary, ["--acs-lens-handoff-verify", "--work-dir", str(tmp / "self_ver")])
    assert_eq(r_ver.returncode, 0, f"self-verify failed: {r_ver.stderr}")
    assert_eq(json.loads(r_ver.stdout)["status"], "pass", "self-verify pass")


CASES = {
    "V-01": case_v01_dual_sources_one_shot,
    "V-02": case_v02_negative_matrix,
    "V-03": case_v03_invalidation_and_snapshot_immutability,
    "V-04": case_v04_privacy_and_protected_fields,
    "V-05": case_v05_notes_attachment_free_and_idempotency,
    "V-06": case_v06_audit_quarantine_cli_and_symlinks,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify PLAN-140 (ACS-21B) acs.lens-handoff/1")
    parser.add_argument("--binary", required=True, help="Path to compiled ui-desktop binary")
    parser.add_argument("--case", default="all", help="Case ID (V-01..V-06) or 'all'")
    args = parser.parse_args()

    selected = list(CASES.keys()) if args.case == "all" else [args.case]
    for cid in selected:
        if cid not in CASES:
            print(f"unknown case: {cid}", file=sys.stderr)
            return 2

    with tempfile.TemporaryDirectory(prefix="verify_acs_lens_handoff_") as td:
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
