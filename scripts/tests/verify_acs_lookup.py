#!/usr/bin/env python3
"""E2E verification suite for AutoOS PLAN-148 (ACS-05 · acs.lookup/1)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any


def run_op(
    bin_path: Path, state_dir: Path, op: str, caller: str, payload: dict[str, Any]
) -> dict[str, Any]:
    proc = subprocess.run(
        [
            str(bin_path),
            "--acs-lookup-op",
            op,
            "--state-dir",
            str(state_dir),
            "--caller",
            caller,
            "--payload",
            json.dumps(payload, ensure_ascii=False),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    return json.loads(proc.stdout.strip())


def case_v01_offline_provenance(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v01-") as td:
        sd = Path(td)
        # Auto-select en-zh & zh-reference with explicit provenance and offline_only=true
        r_en = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v01-en", "text": "rust"},
        )
        assert r_en["status"] == "ok", r_en
        assert r_en["source"] == "en-zh", r_en
        src_en = r_en["items"][0]["source"]
        assert src_en["offline_only"] is True
        assert src_en["resource_version"] == "2026.11.02-39cfb96"
        assert "ECDICT" in src_en["license_attribution"]

        r_zh = run_op(
            bin_path,
            sd,
            "lookup",
            "auto-input",
            {"version": "quick-lookup.fpack/1", "request_id": "v01-zh", "text": "快查"},
        )
        assert r_zh["status"] == "ok" and r_zh["source"] == "zh-reference", r_zh
        assert r_zh["items"][0]["source"]["offline_only"] is True

        # Remote lookup and online source registration must be refused
        r_rem = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {
                "version": "acs.lookup/1",
                "request_id": "v01-rem",
                "text": "rust",
                "allow_remote": True,
            },
        )
        assert r_rem["status"] == "remote_lookup_forbidden", r_rem
        assert r_rem["items"] == []

        r_reg = run_op(
            bin_path,
            sd,
            "register_source",
            "desktop-host",
            {
                "source_id": "en-zh",
                "offline_only": False,
                "endpoint_url": "https://api.example.invalid/dict",
            },
        )
        assert r_reg["status"] == "remote_lookup_forbidden", r_reg


def case_v02_policy_principal_and_input_guards(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v02-") as td:
        sd = Path(td)
        # Spoofed claimed_principal ignored; real principal bound
        r = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {
                "version": "quick-lookup.fpack/1",
                "request_id": "v02-spoof",
                "text": "kernel",
                "claimed_principal": "auto-input",
            },
        )
        assert r["status"] == "ok" and r["principal"] == "018-book-reader", r

        # lookup-en-only denied on zh-reference, allowed on en-zh
        r_deny = run_op(
            bin_path,
            sd,
            "lookup",
            "lookup-en-only",
            {
                "version": "quick-lookup.fpack/1",
                "request_id": "v02-en-only-zh",
                "source": "zh-reference",
                "text": "星",
            },
        )
        assert r_deny["status"] == "unauthorized" and r_deny["items"] == [], r_deny

        # lookup-cap-only allowed on capabilities, denied on lookup
        r_cap = run_op(
            bin_path,
            sd,
            "capabilities",
            "lookup-cap-only",
            {"version": "quick-lookup.fpack/1"},
        )
        assert r_cap["status"] == "ok" and "en-zh" in r_cap["source_ids"], r_cap
        r_cap_lk = run_op(
            bin_path,
            sd,
            "lookup",
            "lookup-cap-only",
            {"version": "quick-lookup.fpack/1", "request_id": "v02-cap", "text": "rust"},
        )
        assert r_cap_lk["status"] == "unauthorized" and r_cap_lk["items"] == [], r_cap_lk

        # Distinct error classes: version_mismatch, invalid_input (fullwidth space / >512B), not_found
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.fpack/99", "request_id": "v02-ver", "text": "rust"},
            )["status"]
            == "version_mismatch"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.fpack/1", "request_id": "v02-ws", "text": "\u3000  \t"},
            )["status"]
            == "invalid_input"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.fpack/1", "request_id": "v02-long", "text": "a" * 513},
            )["status"]
            == "invalid_input"
        )
        r_nf = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v02-nf", "text": "zzznonexistent"},
        )
        assert r_nf["status"] == "not_found" and r_nf["items"] == [], r_nf

        # Unauthorized caller cannot mutate policy
        assert (
            run_op(
                bin_path,
                sd,
                "set_policy",
                "lookup-cap-only",
                {
                    "principal": "lookup-cap-only",
                    "active": True,
                    "operations": ["capabilities", "lookup"],
                    "sources": ["en-zh"],
                },
            )["status"]
            == "unauthorized"
        )


def case_v03_fault_isolation_and_peer_verify(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v03-") as td:
        sd = Path(td)
        # Degrade zh-reference -> unavailable; en-zh remains healthy
        assert (
            run_op(
                bin_path,
                sd,
                "set_source_health",
                "desktop-host",
                {"source_id": "zh-reference", "health": "unavailable"},
            )["ok"]
            is True
        )
        r_zh = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v03-1", "text": "星"},
        )
        assert r_zh["status"] == "source_unavailable" and r_zh["items"] == [], r_zh
        r_en = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v03-2", "text": "rust"},
        )
        assert r_en["status"] == "ok", r_en

        # Timeout status distinct from source_unavailable
        run_op(
            bin_path,
            sd,
            "set_source_health",
            "desktop-host",
            {"source_id": "zh-reference", "health": "timeout"},
        )
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.fpack/1", "request_id": "v03-3", "text": "星"},
            )["status"]
            == "timeout"
        )

        # Peer unverified blocks lookup and panel start without corrupting host
        run_op(bin_path, sd, "set_peer_verified", "desktop-host", {"peer_verified": False})
        r_peer = run_op(
            bin_path,
            sd,
            "begin_lookup",
            "auto-input",
            {"focus_window_id": "ime-1", "request_id": "v03-p", "text": "rust"},
        )
        assert r_peer["status"] == "peer_unverified" and r_peer["panel_open"] is False, r_peer

        # Restore peer + zh-reference health -> immediate recovery
        run_op(bin_path, sd, "set_peer_verified", "desktop-host", {"peer_verified": True})
        run_op(
            bin_path,
            sd,
            "set_source_health",
            "desktop-host",
            {"source_id": "zh-reference", "health": "healthy"},
        )
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.fpack/1", "request_id": "v03-4", "text": "星"},
            )["status"]
            == "ok"
        )


def case_v04_dual_host_selection_switch_and_focus(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v04-") as td:
        sd = Path(td)
        # Dual hosts open independent panels without stealing focus
        b_r1 = run_op(
            bin_path,
            sd,
            "begin_lookup",
            "018-book-reader",
            {"focus_window_id": "reader-win-7", "request_id": "r-seq-1", "text": "rust"},
        )
        b_i1 = run_op(
            bin_path,
            sd,
            "begin_lookup",
            "auto-input",
            {"focus_window_id": "ime-win-9", "request_id": "i-seq-1", "text": "星"},
        )
        assert b_r1["selection_seq"] == 1 and b_r1["steals_focus"] is False
        assert b_i1["selection_seq"] == 1 and b_i1["steals_focus"] is False

        # Cross-host interference refused
        assert (
            run_op(
                bin_path,
                sd,
                "dismiss_panel",
                "auto-input",
                {"host_principal": "018-book-reader"},
            )["status"]
            == "unauthorized"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "get_host_state",
                "auto-input",
                {"host_principal": "018-book-reader"},
            )["status"]
            == "unauthorized"
        )

        # IME composing & raw keystroke stream rejected
        assert (
            run_op(
                bin_path,
                sd,
                "begin_lookup",
                "auto-input",
                {
                    "focus_window_id": "ime-win-9",
                    "request_id": "i-ime",
                    "text": "zh",
                    "is_ime_composing": True,
                },
            )["status"]
            == "ime_composition_rejected"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "begin_lookup",
                "auto-input",
                {
                    "focus_window_id": "ime-win-9",
                    "request_id": "i-raw",
                    "text": "a",
                    "raw_keystroke_stream": True,
                },
            )["status"]
            == "ime_composition_rejected"
        )

        # Reader switches selection -> stale r-seq-1 completion dropped
        b_r2 = run_op(
            bin_path,
            sd,
            "begin_lookup",
            "018-book-reader",
            {"focus_window_id": "reader-win-7", "request_id": "r-seq-2", "text": "kernel"},
        )
        assert b_r2["selection_seq"] == 2 and b_r2["superseded_count"] == 1

        late = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "018-book-reader",
            {"request_id": "r-seq-1", "selection_seq": 1, "text": "rust"},
        )
        assert late["dropped_stale_result"] is True, late

        cur = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "018-book-reader",
            {"request_id": "r-seq-2", "selection_seq": 2, "text": "kernel"},
        )
        assert cur["ok"] is True and cur["dropped_stale_result"] is False, cur

        # In-flight revocation drops completion for auto-input
        run_op(
            bin_path,
            sd,
            "set_policy",
            "desktop-host",
            {
                "principal": "auto-input",
                "active": False,
                "operations": [],
                "sources": [],
            },
        )
        revoked_comp = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "auto-input",
            {"request_id": "i-seq-1", "selection_seq": 1, "text": "星"},
        )
        assert revoked_comp["status"] == "stale_reference" and revoked_comp["items"] == [], revoked_comp

        # Dismiss restores exact focus window
        dis = run_op(bin_path, sd, "dismiss_panel", "018-book-reader", {})
        assert dis["restored_focus_window_id"] == "reader-win-7", dis
        assert dis["panel_open"] is False


def case_v05_knowledge_reveal_and_scope_isolation(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v05-") as td:
        sd = Path(td)
        # Unauthorized knowledge entry invisible (not_found, does not leak existence)
        r_secret = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {
                "version": "quick-lookup.knowledge/1",
                "request_id": "v05-sec",
                "source": "autojade",
                "text": "私有草稿代号",
            },
        )
        assert r_secret["status"] == "not_found" and r_secret["items"] == [], r_secret

        # Authorized entry returns opaque ref and grant_epoch
        r_ok = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {
                "version": "quick-lookup.knowledge/1",
                "request_id": "v05-ok",
                "source": "autojade",
                "text": "深度导航",
            },
        )
        assert r_ok["status"] == "ok", r_ok
        epoch = r_ok["grant_epoch"]
        item = r_ok["items"][0]

        # Valid reveal succeeds
        rev = run_op(
            bin_path,
            sd,
            "reveal",
            "018-book-reader",
            {
                "version": "quick-lookup.knowledge/1",
                "request_id": "v05-rev1",
                "source": "autojade",
                "grant_epoch": epoch,
                "item_id": item["item_id"],
                "resource_id": item["source"]["resource_id"],
                "resource_version": item["source"]["resource_version"],
                "locator": item["source"]["locator"],
            },
        )
        assert rev["status"] == "ok" and rev["viewport_visible"] is True, rev

        # Cross-principal replay & path-traversal locator rejected
        assert (
            run_op(
                bin_path,
                sd,
                "reveal",
                "auto-input",
                {
                    "version": "quick-lookup.knowledge/1",
                    "request_id": "v05-cross",
                    "source": "autojade",
                    "grant_epoch": epoch,
                    "item_id": item["item_id"],
                    "resource_id": item["source"]["resource_id"],
                    "resource_version": item["source"]["resource_version"],
                    "locator": item["source"]["locator"],
                },
            )["status"]
            == "stale_reference"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "reveal",
                "018-book-reader",
                {
                    "version": "quick-lookup.knowledge/1",
                    "request_id": "v05-trav",
                    "source": "autojade",
                    "grant_epoch": epoch,
                    "item_id": item["item_id"],
                    "resource_id": item["source"]["resource_id"],
                    "resource_version": item["source"]["resource_version"],
                    "locator": "../../etc/passwd",
                },
            )["status"]
            == "invalid_input"
        )

        # Policy bump invalidates old epoch even after re-grant
        run_op(
            bin_path,
            sd,
            "set_policy",
            "desktop-host",
            {
                "principal": "018-book-reader",
                "active": True,
                "operations": ["capabilities", "lookup", "reveal"],
                "sources": ["en-zh", "zh-reference", "autojade"],
            },
        )
        assert (
            run_op(
                bin_path,
                sd,
                "reveal",
                "018-book-reader",
                {
                    "version": "quick-lookup.knowledge/1",
                    "request_id": "v05-stale",
                    "source": "autojade",
                    "grant_epoch": epoch,
                    "item_id": item["item_id"],
                    "resource_id": item["source"]["resource_id"],
                    "resource_version": item["source"]["resource_version"],
                    "locator": item["source"]["locator"],
                },
            )["status"]
            == "stale_reference"
        )


def case_v06_readonly_corrupt_and_zero_content_audit(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v06-") as td:
        ro_dir = Path(td) / "never-created"
        st = run_op(bin_path, ro_dir, "status", "desktop-host", {})
        assert st["ok"] is True
        cap = run_op(
            bin_path,
            ro_dir,
            "capabilities",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1"},
        )
        assert cap["status"] == "ok"
        assert not ro_dir.exists(), "read-only ops must not touch disk"

        # Corrupt state quarantined to .corrupt.bak
        sd = Path(td) / "corrupt"
        sd.mkdir()
        (sd / "acs-lookup-state.json").write_text("{broken json", encoding="utf-8")
        r = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v06-q", "text": "rust"},
        )
        assert r["status"] == "ok" and r.get("quarantined_corrupt_state") is True, r
        assert (sd / "acs-lookup-state.json.corrupt.bak").exists()
        mode = os.stat(sd / "acs-lookup-state.json").st_mode & 0o777
        assert mode == 0o600, f"expected 0600 got {oct(mode)}"

        # Zero-content audit check
        audit = run_op(bin_path, sd, "get_audit", "desktop-host", {})
        raw = json.dumps(audit, ensure_ascii=False)
        for forbidden in ("rust", "铁锈", "深度导航", "私有草稿代号"):
            assert forbidden not in raw, f"audit leaked {forbidden}"


CASES = {
    "v01": case_v01_offline_provenance,
    "v02": case_v02_policy_principal_and_input_guards,
    "v03": case_v03_fault_isolation_and_peer_verify,
    "v04": case_v04_dual_host_selection_switch_and_focus,
    "v05": case_v05_knowledge_reveal_and_scope_isolation,
    "v06": case_v06_readonly_corrupt_and_zero_content_audit,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--case", default="all")
    args = ap.parse_args()
    bin_path = Path(args.bin)
    targets = list(CASES.keys()) if args.case == "all" else [args.case]
    for name in targets:
        t0 = time.monotonic()
        CASES[name](bin_path)
        print(f"PASS {name} ({time.monotonic() - t0:.2f}s)")
    print(f"ALL PASS ({len(targets)}/{len(targets)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
