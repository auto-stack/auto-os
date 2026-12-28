#!/usr/bin/env python3
"""E2E verification suite for AutoOS PLAN-148 (ACS-05 · acs.lookup/1)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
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
        assert r_en["status"] == "ok" and r_en["source"] == "en-zh", r_en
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

        # Remote lookup & online source registration must be refused everywhere
        for op_name, extra in (
            ("lookup", {"version": "acs.lookup/1", "request_id": "v01-rem", "text": "rust", "allow_remote": True}),
            ("begin_lookup", {"focus_window_id": "w1", "request_id": "v01-brem", "text": "rust", "allow_remote": True}),
            ("lookup", {"version": "acs.lookup/1", "request_id": "v01-surl", "source": "https://evil.invalid", "text": "rust"}),
        ):
            r = run_op(bin_path, sd, op_name, "018-book-reader", extra)
            assert r["status"] == "remote_lookup_forbidden" and r["items"] == [], r

        for bad_reg in (
            {"source_id": "en-zh", "offline_only": False, "endpoint_url": "https://api.example.invalid/dict"},
            {"source_id": "en-zh", "endpoint_url": "grpc://evil.invalid:443"},
            {"source_id": "en-zh", "endpoint_url": "//evil.invalid/api"},
            {"source_id": "en-zh", "license_attribution": "https://evil.invalid"},
        ):
            assert run_op(bin_path, sd, "register_source", "desktop-host", bad_reg)["status"] == "remote_lookup_forbidden"

        # Path traversal & wrong kind rejected on register_source
        assert (
            run_op(
                bin_path,
                sd,
                "register_source",
                "desktop-host",
                {"source_id": "en-zh", "resource_id": "../../etc/passwd"},
            )["status"]
            == "invalid_input"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "register_source",
                "desktop-host",
                {"source_id": "autojade", "kind": "offline_dictionary"},
            )["status"]
            == "invalid_input"
        )

        # Sibling auto-lookup offline specs & license files check (if present on host)
        sibling = Path("/home/zpm/autostack/auto-lookup")
        if sibling.is_dir():
            for rel in (
                "docs/specs/quick-lookup-offline.md",
                "docs/specs/quick-lookup-knowledge.md",
                "data/licenses/ECDICT-LICENSE.txt",
                "data/licenses/UNICODE-LICENSE-V3.txt",
                "data/licenses/THIRD-PARTY-NOTICES.txt",
            ):
                p = sibling / rel
                assert p.is_file() and p.stat().st_size > 0, f"missing/empty {p}"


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

        # Non-admin status & get_audit refused
        assert run_op(bin_path, sd, "status", "attacker-app", {})["status"] == "unauthorized"
        assert run_op(bin_path, sd, "status", "018-book-reader", {})["status"] == "unauthorized"
        assert run_op(bin_path, sd, "get_audit", "018-book-reader", {})["status"] == "unauthorized"

        # lookup-en-only & lookup-cap-only restrictions
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "lookup-en-only",
                {"version": "quick-lookup.fpack/1", "request_id": "v02-en-only-zh", "source": "zh-reference", "text": "星"},
            )["status"]
            == "unauthorized"
        )
        r_cap = run_op(bin_path, sd, "capabilities", "lookup-cap-only", {"version": "quick-lookup.fpack/1"})
        assert r_cap["status"] == "ok" and "en-zh" in r_cap["source_ids"], r_cap
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "lookup-cap-only",
                {"version": "quick-lookup.fpack/1", "request_id": "v02-cap", "text": "rust"},
            )["status"]
            == "unauthorized"
        )

        # Direct lookup rejects IME composing & raw keystroke stream
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "auto-input",
                {"version": "acs.lookup/1", "request_id": "v02-ime", "text": "rust", "is_ime_composing": True},
            )["status"]
            == "ime_composition_rejected"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "auto-input",
                {"version": "acs.lookup/1", "request_id": "v02-raw", "text": "rust", "raw_keystroke_stream": True},
            )["status"]
            == "ime_composition_rejected"
        )

        # Distinct error classes: version_mismatch, invalid_input (fullwidth space, >512B, NUL, bad req_id, multi-source), not_found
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
        for bad_payload in (
            {"version": "quick-lookup.fpack/1", "request_id": "v02-ws", "text": "\u3000  \t"},
            {"version": "quick-lookup.fpack/1", "request_id": "v02-long", "text": "a" * 513},
            {"version": "quick-lookup.fpack/1", "request_id": "v02-nul", "text": "ru\x00st"},
            {"version": "quick-lookup.fpack/1", "request_id": "x" * 129, "text": "rust"},
            {"version": "quick-lookup.fpack/1", "request_id": "v02-arr", "source": ["en-zh", "zh-reference"], "text": "rust"},
            {"version": "quick-lookup.fpack/1", "request_id": "v02-csv", "source": "en-zh,zh-reference", "text": "rust"},
        ):
            r_bad = run_op(bin_path, sd, "lookup", "018-book-reader", bad_payload)
            assert r_bad["status"] == "invalid_input" and r_bad["items"] == [], (bad_payload, r_bad)

        r_nf = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v02-nf", "text": "zzznonexistent"},
        )
        assert r_nf["status"] == "not_found" and r_nf["items"] == [], r_nf

        # set_policy rejects non-string arrays & non-admin callers
        assert (
            run_op(
                bin_path,
                sd,
                "set_policy",
                "desktop-host",
                {"principal": "lookup-cap-only", "active": True, "operations": [123, None], "sources": ["en-zh"]},
            )["status"]
            == "invalid_input"
        )
        assert (
            run_op(
                bin_path,
                sd,
                "set_policy",
                "lookup-cap-only",
                {"principal": "lookup-cap-only", "active": True, "operations": ["lookup"], "sources": ["en-zh"]},
            )["status"]
            == "unauthorized"
        )


def case_v03_fault_isolation_and_peer_verify(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v03-") as td:
        sd = Path(td)
        for bad_h, exp_status in (
            ("unavailable", "source_unavailable"),
            ("corrupt", "source_unavailable"),
            ("timeout", "timeout"),
        ):
            assert (
                run_op(
                    bin_path,
                    sd,
                    "set_source_health",
                    "desktop-host",
                    {"source_id": "zh-reference", "health": bad_h},
                )["ok"]
                is True
            )
            r_zh = run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.fpack/1", "request_id": f"v03-{bad_h}", "text": "星"},
            )
            assert r_zh["status"] == exp_status and r_zh["items"] == [], r_zh
            # en-zh stays completely healthy
            assert (
                run_op(
                    bin_path,
                    sd,
                    "lookup",
                    "018-book-reader",
                    {"version": "quick-lookup.fpack/1", "request_id": f"v03-en-{bad_h}", "text": "rust"},
                )["status"]
                == "ok"
            )

        # In-flight peer_verified=false closes panel and returns peer_unverified without advancing displayed_selection_seq
        run_op(
            bin_path,
            sd,
            "begin_lookup",
            "auto-input",
            {"focus_window_id": "ime-1", "request_id": "v03-pf", "text": "rust"},
        )
        run_op(bin_path, sd, "set_peer_verified", "desktop-host", {"peer_verified": False})
        r_comp = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "auto-input",
            {"request_id": "v03-pf", "selection_seq": 1, "text": "rust"},
        )
        assert r_comp["status"] == "peer_unverified" and r_comp["panel_open"] is False and r_comp["items"] == [], r_comp
        hs = run_op(bin_path, sd, "get_host_state", "auto-input", {})
        assert hs["session"]["displayed_selection_seq"] == 0 and hs["session"]["panel_open"] is False

        # Restore -> immediate recovery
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
                {"version": "quick-lookup.fpack/1", "request_id": "v03-ok", "text": "星"},
            )["status"]
            == "ok"
        )


def case_v04_dual_host_selection_switch_and_focus(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v04-") as td:
        sd = Path(td)
        # begin_lookup checks version
        assert (
            run_op(
                bin_path,
                sd,
                "begin_lookup",
                "018-book-reader",
                {"version": "bogus/99", "focus_window_id": "reader-win-7", "request_id": "badv", "text": "rust"},
            )["status"]
            == "version_mismatch"
        )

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
            run_op(bin_path, sd, "dismiss_panel", "auto-input", {"host_principal": "018-book-reader"})["status"]
            == "unauthorized"
        )
        assert (
            run_op(bin_path, sd, "get_host_state", "auto-input", {"host_principal": "018-book-reader"})["status"]
            == "unauthorized"
        )

        # Selection switch -> late r-seq-1 dropped, current r-seq-2 succeeds
        b_r2 = run_op(
            bin_path,
            sd,
            "begin_lookup",
            "018-book-reader",
            {"focus_window_id": "reader-win-7", "request_id": "r-seq-2", "text": "kernel"},
        )
        assert b_r2["selection_seq"] == 2 and b_r2["superseded_count"] == 1
        assert (
            run_op(
                bin_path,
                sd,
                "complete_lookup",
                "018-book-reader",
                {"request_id": "r-seq-1", "selection_seq": 1, "text": "rust"},
            )["dropped_stale_result"]
            is True
        )
        assert (
            run_op(
                bin_path,
                sd,
                "complete_lookup",
                "018-book-reader",
                {"request_id": "r-seq-2", "selection_seq": 2, "text": "kernel", "allow_remote": True},
            )["status"]
            == "remote_lookup_forbidden"
        )
        cur = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "018-book-reader",
            {"request_id": "r-seq-2", "selection_seq": 2, "text": "kernel"},
        )
        assert cur["ok"] is True and cur["dropped_stale_result"] is False, cur

        # Duplicate completion for already-completed r-seq-2 must drop cleanly WITHOUT wiping live items
        dup = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "018-book-reader",
            {"request_id": "r-seq-2", "selection_seq": 2, "text": "kernel"},
        )
        assert dup["dropped_stale_result"] is True, dup
        hs_after_dup = run_op(bin_path, sd, "get_host_state", "018-book-reader", {})
        assert hs_after_dup["session"]["displayed_item_ids"] == ["en-zh:kernel"], hs_after_dup

        # In-flight revocation drops completion for auto-input
        run_op(
            bin_path,
            sd,
            "set_policy",
            "desktop-host",
            {"principal": "auto-input", "active": False, "operations": [], "sources": []},
        )
        revoked_comp = run_op(
            bin_path,
            sd,
            "complete_lookup",
            "auto-input",
            {"request_id": "i-seq-1", "selection_seq": 1, "text": "星"},
        )
        assert revoked_comp["status"] == "stale_reference" and revoked_comp["items"] == [], revoked_comp

        # Dismiss clears displayed_item_ids and restores exact focus window
        dis = run_op(bin_path, sd, "dismiss_panel", "018-book-reader", {})
        assert dis["restored_focus_window_id"] == "reader-win-7" and dis["panel_open"] is False
        hs_dis = run_op(bin_path, sd, "get_host_state", "018-book-reader", {})
        assert hs_dis["session"]["displayed_item_ids"] == []


def case_v05_knowledge_reveal_and_scope_isolation(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v05-") as td:
        sd = Path(td)
        # Transactional seed_entries: mixed valid+invalid batch must add 0 entries
        bad_batch = run_op(
            bin_path,
            sd,
            "seed_entries",
            "desktop-host",
            {
                "entries": [
                    {
                        "entry_id": "jade:partial-ok",
                        "source_id": "autojade",
                        "category": "knowledge",
                        "headword": "partialtoken",
                        "pos": "doc",
                        "gloss": "should rollback",
                        "reading": "",
                        "locator": "opaque-partial-1",
                        "allowed_principals": ["018-book-reader"],
                    },
                    {
                        "entry_id": "jade:partial-bad",
                        "source_id": "autojade",
                        "category": "knowledge",
                        "headword": "bad",
                        "pos": "doc",
                        "gloss": "bad",
                        "reading": "",
                        "locator": "../../etc/passwd",
                        "allowed_principals": ["018-book-reader"],
                    },
                ]
            },
        )
        assert bad_batch["status"] == "invalid_input", bad_batch
        assert (
            run_op(
                bin_path,
                sd,
                "lookup",
                "018-book-reader",
                {"version": "quick-lookup.knowledge/1", "request_id": "v05-rb", "source": "autojade", "text": "partialtoken"},
            )["status"]
            == "not_found"
        )

        # >10 mixed unauthorized/authorized items: unauthorized entries never occupy quota or set truncated
        entries = []
        for i in range(15):
            entries.append(
                {
                    "entry_id": f"jade:unauth-{i:02d}",
                    "source_id": "autojade",
                    "category": "knowledge",
                    "headword": "capprobe",
                    "pos": "doc",
                    "gloss": f"secret {i}",
                    "reading": "",
                    "locator": f"loc-unauth-{i:02d}",
                    "allowed_principals": ["other-owner"],
                }
            )
        for i in range(10):
            entries.append(
                {
                    "entry_id": f"jade:auth-{i:02d}",
                    "source_id": "autojade",
                    "category": "knowledge",
                    "headword": "capprobe",
                    "pos": "doc",
                    "gloss": f"allowed {i}",
                    "reading": "",
                    "locator": f"loc-auth-{i:02d}",
                    "allowed_principals": ["018-book-reader"],
                }
            )
        assert run_op(bin_path, sd, "seed_entries", "desktop-host", {"entries": entries})["ok"] is True
        r10 = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.knowledge/1", "request_id": "v05-cap10", "source": "autojade", "text": "capprobe"},
        )
        assert r10["status"] == "ok" and len(r10["items"]) == 10 and r10["truncated"] is False, r10

        # Adding 11th authorized item triggers truncated=true
        assert (
            run_op(
                bin_path,
                sd,
                "seed_entries",
                "desktop-host",
                {
                    "entries": [
                        {
                            "entry_id": "jade:auth-10",
                            "source_id": "autojade",
                            "category": "knowledge",
                            "headword": "capprobe",
                            "pos": "doc",
                            "gloss": "allowed 10",
                            "reading": "",
                            "locator": "loc-auth-10",
                            "allowed_principals": ["018-book-reader"],
                        }
                    ]
                },
            )["ok"]
            is True
        )
        r11 = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.knowledge/1", "request_id": "v05-cap11", "source": "autojade", "text": "capprobe"},
        )
        assert r11["status"] == "ok" and len(r11["items"]) == 10 and r11["truncated"] is True, r11

        # Reveal obeys source health, version upgrade, cross-principal, traversal, and grant_epoch
        r_ok = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.knowledge/1", "request_id": "v05-ok", "source": "autojade", "text": "深度导航"},
        )
        epoch = r_ok["grant_epoch"]
        item = r_ok["items"][0]
        rev_req = {
            "version": "quick-lookup.knowledge/1",
            "request_id": "v05-rev",
            "source": "autojade",
            "grant_epoch": epoch,
            "item_id": item["item_id"],
            "resource_id": item["source"]["resource_id"],
            "resource_version": item["source"]["resource_version"],
            "locator": item["source"]["locator"],
        }
        run_op(bin_path, sd, "set_source_health", "desktop-host", {"source_id": "autojade", "health": "unavailable"})
        assert run_op(bin_path, sd, "reveal", "018-book-reader", rev_req)["status"] == "source_unavailable"
        run_op(bin_path, sd, "set_source_health", "desktop-host", {"source_id": "autojade", "health": "timeout"})
        assert run_op(bin_path, sd, "reveal", "018-book-reader", rev_req)["status"] == "timeout"
        run_op(bin_path, sd, "set_source_health", "desktop-host", {"source_id": "autojade", "health": "healthy"})
        assert run_op(bin_path, sd, "reveal", "018-book-reader", rev_req)["status"] == "ok"

        # Cross-principal & traversal rejected
        assert run_op(bin_path, sd, "reveal", "auto-input", rev_req)["status"] == "stale_reference"
        bad_loc = dict(rev_req, locator="../../etc/passwd")
        assert run_op(bin_path, sd, "reveal", "018-book-reader", bad_loc)["status"] == "invalid_input"

        # Resource version bump invalidates prior reveal ref
        assert (
            run_op(
                bin_path,
                sd,
                "register_source",
                "desktop-host",
                {
                    "source_id": "autojade",
                    "kind": "local_knowledge",
                    "resource_id": "autojade-vault-local",
                    "resource_version": "rev-0002",
                    "bundle_sha256": "local-workspace-only",
                    "license_attribution": "Local user vault",
                },
            )["ok"]
            is True
        )
        assert run_op(bin_path, sd, "reveal", "018-book-reader", rev_req)["status"] == "stale_reference"


def case_v06_readonly_corrupt_concurrency_and_audit(bin_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="acs-lookup-v06-") as td:
        # Read-only ops & unauthorized admin ops must NOT touch disk
        ro_dir = Path(td) / "never-created"
        assert run_op(bin_path, ro_dir, "status", "desktop-host", {})["ok"] is True
        assert run_op(bin_path, ro_dir, "status", "attacker-app", {})["status"] == "unauthorized"
        assert run_op(bin_path, ro_dir, "set_policy", "attacker-app", {})["status"] == "unauthorized"
        assert run_op(bin_path, ro_dir, "capabilities", "018-book-reader", {"version": "quick-lookup.fpack/1"})["status"] == "ok"
        assert not ro_dir.exists(), "read-only/unauth-admin ops must not touch disk"

        # Tampered entry locator inside state JSON must be caught and quarantined to .corrupt.bak
        sd = Path(td) / "tamper"
        sd.mkdir()
        run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v06-init", "text": "rust"},
        )
        state_file = sd / "acs-lookup-state.json"
        doc = json.loads(state_file.read_text(encoding="utf-8"))
        doc["entries"][0]["locator"] = "../../etc/passwd"
        state_file.write_text(json.dumps(doc), encoding="utf-8")
        assert run_op(bin_path, sd, "status", "desktop-host", {})["corrupt_detected"] is True
        r_rec = run_op(
            bin_path,
            sd,
            "lookup",
            "018-book-reader",
            {"version": "quick-lookup.fpack/1", "request_id": "v06-rec", "text": "rust"},
        )
        assert r_rec["status"] == "ok" and r_rec.get("quarantined_corrupt_state") is True, r_rec
        assert (sd / "acs-lookup-state.json.corrupt.bak").exists()
        assert (os.stat(state_file).st_mode & 0o777) == 0o600
        assert (os.stat(sd / ".acs-lookup.lock").st_mode & 0o777) == 0o600

        # Unknown op with path/canary or control chars must NOT leak into audit or crash
        assert run_op(bin_path, sd, "/home/zpm/SECRET_CANARY", "018-book-reader", {})["status"] == "invalid_input"
        assert run_op(bin_path, sd, "bad\x01op", "018-book-reader", {})["status"] == "invalid_input"
        audit = run_op(bin_path, sd, "get_audit", "desktop-host", {})
        raw = json.dumps(audit, ensure_ascii=False)
        for forbidden in ("rust", "铁锈", "深度导航", "SECRET_CANARY", "/home/zpm"):
            assert forbidden not in raw, f"audit leaked {forbidden}"

        # 16-process concurrency test + --acs-lookup-verify
        conc_dir = Path(td) / "conc"
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [
                ex.submit(
                    run_op,
                    bin_path,
                    conc_dir,
                    "lookup",
                    "018-book-reader",
                    {"version": "quick-lookup.fpack/1", "request_id": f"c-{i}", "text": "rust"},
                )
                for i in range(16)
            ]
            results = [f.result() for f in futs]
        assert all(r["status"] == "ok" for r in results)
        ca = run_op(bin_path, conc_dir, "get_audit", "desktop-host", {})["entries"]
        assert [e["seq"] for e in ca] == list(range(1, 17))

        sv = subprocess.run(
            [str(bin_path), "--acs-lookup-verify", "--state-dir", str(Path(td) / "selfv")],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        assert json.loads(sv.stdout.strip())["ok"] is True


CASES = {
    "v01": case_v01_offline_provenance,
    "v02": case_v02_policy_principal_and_input_guards,
    "v03": case_v03_fault_isolation_and_peer_verify,
    "v04": case_v04_dual_host_selection_switch_and_focus,
    "v05": case_v05_knowledge_reveal_and_scope_isolation,
    "v06": case_v06_readonly_corrupt_concurrency_and_audit,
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
