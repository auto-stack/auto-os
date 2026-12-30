#!/usr/bin/env python3
"""
PLAN-147 (ACS-04) End-to-End Verification Script (`acs.install/1` bridging `auto.install/1`).

Verifies on compiled `ui-desktop`:
  V-01: CLI, Manager Window (`auto-store`), and Embedded Entry (`installfp`/`auto-os-config`) share identical catalog, plans, tasks & inventory
  V-02: Target-bound SHA-256 user confirmation (`confirmation_mismatch` on wrong digest), idempotency replay (`existing` vs `idempotency_conflict`), expiry & catalog/state drift (`state_changed`)
  V-03: Window close NEVER cancels submitted tasks (`can_exit=false` while active), reopening any entry queries authoritative task & inventory state
  V-04: Failed, cancelled, and interrupted tasks NEVER show as installed; retry returns new Plan without submitting/activating; succeeded updates inventory
  V-05: Ownership::System & External read-only (`not_managed`), Unsupported platform/environment blocked, SystemInstaller strictly separated (`system_installer_separated`), wrong interface/readonly caller rejected with 0 backend calls
  V-06: Security guardrails (per-principal isolation, symlink rejection, read-only zero disk pollution, unique `.corrupt.bak.*` quarantine & `--acs-install-verify`)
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
        ["--acs-install-op", op, "--state-dir", str(state_dir), *extra],
        expect_ok=expect_ok,
    )
    return json.loads(proc.stdout) if expect_ok else proc


def write_req(tmp: Path, name: str, payload: dict) -> Path:
    p = tmp / name
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return p


def seed_catalog(binary: str, tmp: Path, state: Path, rev: str = "rev-1", scape_ver: str = "0.2.0"):
    req = write_req(tmp, f"cat_{rev}.json", {
        "caller": "desktop-host",
        "interface_version": "auto.install/1",
        "catalog_schema": "auto-install-catalog/1",
        "catalog_revision": rev,
        "items": [
            {
                "id": "auto-scape",
                "title": "AutoScape",
                "summary": "Auto browser",
                "item_kind": "application",
                "availability": "supported",
                "provider": "auto-pacs",
                "package_id": "auto-scape",
                "scope": "user",
                "version": scape_ver,
                "support_install": True,
                "support_update": True,
                "support_uninstall": True,
                "estimated_download_bytes": 55000000,
            },
            {
                "id": "auto-edit",
                "title": "AutoEdit",
                "summary": "Editor",
                "item_kind": "application",
                "availability": "supported",
                "provider": "auto-pacs",
                "package_id": "auto-edit",
                "scope": "user",
                "version": "0.5.1",
                "support_install": True,
                "support_update": True,
                "support_uninstall": True,
                "estimated_download_bytes": 12000000,
            },
            {
                "id": "firefox-sys",
                "title": "Firefox",
                "summary": "Preinstalled browser",
                "item_kind": "application",
                "availability": "supported",
                "provider": "nix",
                "package_id": "firefox",
                "scope": "user",
                "version": "128.0",
                "support_install": False,
                "support_update": False,
                "support_uninstall": True,
                "estimated_download_bytes": None,
            },
            {
                "id": "win-only-tool",
                "title": "WinTool",
                "summary": "Unsupported here",
                "item_kind": "application",
                "availability": "unsupported",
                "provider": "winget",
                "package_id": "WinTool.App",
                "scope": "user",
                "version": "1.0.0",
                "support_install": True,
                "support_update": True,
                "support_uninstall": True,
                "estimated_download_bytes": None,
            },
            {
                "id": "autonix-live-installer",
                "title": "Install AutoOS",
                "summary": "Live OS installer",
                "item_kind": "system_installer",
                "availability": "supported",
                "provider": "nix",
                "package_id": "autonix-live-installer",
                "scope": "user",
                "version": "1.0.0",
                "support_install": True,
                "support_update": False,
                "support_uninstall": False,
                "estimated_download_bytes": None,
            },
        ],
    })
    return op_json(binary, state, "set-catalog", ["--request-json", str(req)])


def case_v01(binary: str):
    """V-01: CLI, Manager Window, and Embedded Entry share identical catalog, plans, tasks & inventory."""
    with tempfile.TemporaryDirectory(prefix="acs04-v01-") as td:
        tmp = Path(td)
        state = tmp / "state"
        seed_catalog(binary, tmp, state)

        # CLI plans auto-scape
        plan = op_json(binary, state, "plan", [
            "--caller", "auto-cli", "--principal", "alice", "--op", "install", "--id", "auto-scape", "--now-ms", "10000"
        ])
        assert plan["interface"] == "auto.install/1" and plan["created_by_entry"] == "cli"

        # Manager window (auto-store) & Embedded entry (install-brick + legacy installfp) read the EXACT same plan
        p_store = op_json(binary, state, "get-plan", ["--caller", "auto-store", "--principal", "alice", "--plan-id", plan["plan_id"]])
        p_emb = op_json(binary, state, "get-plan", ["--caller", "installfp", "--principal", "alice", "--plan-id", plan["plan_id"]])
        p_brick = op_json(binary, state, "get-plan", ["--caller", "install-brick", "--principal", "alice", "--plan-id", plan["plan_id"]])
        assert p_store == plan and p_emb == plan and p_brick == plan

        # Manager window submits -> Embedded entry & CLI read back identical task_id
        sub = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", plan["plan_id"],
            "--confirm-digest", plan["confirmation_digest"], "--key", "shared-k1", "--now-ms", "10100"
        ])
        t_cli = op_json(binary, state, "get-task", ["--caller", "auto-cli", "--principal", "alice", "--task-id", sub["task_id"]])
        t_emb = op_json(binary, state, "get-task", ["--caller", "auto-os-config", "--principal", "alice", "--task-id", sub["task_id"]])
        assert t_cli["task_id"] == sub["task_id"] and t_emb["plan_id"] == plan["plan_id"]


def case_v02(binary: str):
    """V-02: Target-bound SHA-256 confirmation, idempotency replay/conflict, plan expiry & catalog drift."""
    with tempfile.TemporaryDirectory(prefix="acs04-v02-") as td:
        tmp = Path(td)
        state = tmp / "state"
        seed_catalog(binary, tmp, state, rev="rev-1")

        p1 = op_json(binary, state, "plan", [
            "--caller", "auto-store", "--principal", "alice", "--op", "install", "--id", "auto-scape", "--now-ms", "10000"
        ])
        p2 = op_json(binary, state, "plan", [
            "--caller", "auto-store", "--principal", "alice", "--op", "install", "--id", "auto-edit", "--now-ms", "10010"
        ])

        # Wrong confirmation digest rejected
        bad = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", p1["plan_id"],
            "--confirm-digest", p2["confirmation_digest"], "--key", "k-idem", "--now-ms", "10100"
        ], expect_ok=False)
        assert "confirmation_mismatch" in bad.stderr, bad.stderr

        # Expired plan rejected (10 min + 1 ms)
        exp = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", p1["plan_id"],
            "--confirm-digest", p1["confirmation_digest"], "--key", "k-exp", "--now-ms", str(10000 + 600_001)
        ], expect_ok=False)
        assert "plan_expired" in exp.stderr, exp.stderr

        # Valid submit + idempotent replay returns existing; different target with same key returns idempotency_conflict
        s1 = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", p1["plan_id"],
            "--confirm-digest", p1["confirmation_digest"], "--key", "k-idem", "--now-ms", "10200"
        ])
        s1_rep = op_json(binary, state, "submit", [
            "--caller", "auto-cli", "--principal", "alice", "--plan-id", p1["plan_id"],
            "--confirm-digest", p1["confirmation_digest"], "--key", "k-idem", "--now-ms", "10250"
        ])
        assert s1_rep["status"] == "existing" and s1_rep["task_id"] == s1["task_id"]
        conf = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", p2["plan_id"],
            "--confirm-digest", p2["confirmation_digest"], "--key", "k-idem", "--now-ms", "10300"
        ], expect_ok=False)
        assert "idempotency_conflict" in conf.stderr, conf.stderr

        # Catalog drift (including same-revision mutation!) invalidates unsubmitted p2 with state_changed
        calls_before_reject = op_json(binary, state, "status", [])["backend_call_count"]
        seed_catalog(binary, tmp, state, rev="rev-1", scape_ver="0.9.9")
        calls_after_seed = op_json(binary, state, "status", [])["backend_call_count"]
        drift = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", p2["plan_id"],
            "--confirm-digest", p2["confirmation_digest"], "--key", "k-drift", "--now-ms", "10400"
        ], expect_ok=False)
        assert "state_changed" in drift.stderr, drift.stderr
        assert op_json(binary, state, "status", [])["backend_call_count"] == calls_after_seed, "rejected submit must not bump backend_call_count"


def case_v03(binary: str):
    """V-03: Closing window never cancels tasks; reopen reads authoritative task & inventory."""
    with tempfile.TemporaryDirectory(prefix="acs04-v03-") as td:
        tmp = Path(td)
        state = tmp / "state"
        seed_catalog(binary, tmp, state)

        op_json(binary, state, "open-window", ["--caller", "auto-store", "--principal", "alice", "--window-id", "win-store-1"])
        p = op_json(binary, state, "plan", [
            "--caller", "auto-store", "--principal", "alice", "--op", "install", "--id", "auto-edit", "--now-ms", "10000"
        ])
        sub = op_json(binary, state, "submit", [
            "--caller", "auto-store", "--principal", "alice", "--plan-id", p["plan_id"],
            "--confirm-digest", p["confirmation_digest"], "--key", "k-win", "--now-ms", "10100"
        ])

        # Close window while task queued -> can_exit=false, active_tasks=1, task still queued!
        cls = op_json(binary, state, "close-window", ["--caller", "auto-store", "--principal", "alice", "--window-id", "win-store-1"])
        assert cls["open_windows"] == 0 and cls["active_tasks"] == 1 and cls["can_exit"] is False, cls

        # UI callers (install-brick + legacy installfp) CANNOT drive tasks directly (P0-1)
        for ui_caller in ("install-brick", "installfp"):
            ui_drv = op_json(binary, state, "drive", [
                "--caller", ui_caller, "--principal", "alice", "--task-id", sub["task_id"],
                "--outcome", "succeed", "--now-ms", "10400"
            ], expect_ok=False)
            assert "permission_denied" in ui_drv.stderr, ui_drv.stderr

        # Background worker finishes task while window closed
        op_json(binary, state, "drive", [
            "--caller", "auto-man", "--principal", "alice", "--task-id", sub["task_id"],
            "--outcome", "succeed", "--now-ms", "10500"
        ])

        # Reopen and query -> authoritative succeeded task + installed inventory; now close -> can_exit=true
        op_json(binary, state, "open-window", ["--caller", "auto-store", "--principal", "alice", "--window-id", "win-store-2"])
        t = op_json(binary, state, "get-task", ["--caller", "auto-store", "--principal", "alice", "--task-id", sub["task_id"]])
        inv = op_json(binary, state, "inventory", ["--caller", "auto-store", "--principal", "alice"])
        assert t["state"] == "succeeded" and len(inv["entries"]) == 1 and inv["entries"][0]["id"] == "auto-edit"
        cls2 = op_json(binary, state, "close-window", ["--caller", "auto-store", "--principal", "alice", "--window-id", "win-store-2"])
        assert cls2["can_exit"] is True and cls2["active_tasks"] == 0


def case_v04(binary: str):
    """V-04: Failed, cancelled, interrupted tasks NEVER show as installed; retry returns new Plan only."""
    with tempfile.TemporaryDirectory(prefix="acs04-v04-") as td:
        tmp = Path(td)
        state = tmp / "state"
        seed_catalog(binary, tmp, state)

        for idx, outcome in enumerate(["fail_retryable", "cancel", "interrupt"], start=1):
            p = op_json(binary, state, "plan", [
                "--caller", "auto-cli", "--principal", "alice", "--op", "install", "--id", "auto-scape", "--now-ms", str(10000 + idx * 100)
            ])
            s = op_json(binary, state, "submit", [
                "--caller", "auto-cli", "--principal", "alice", "--plan-id", p["plan_id"],
                "--confirm-digest", p["confirmation_digest"], "--key", f"k-{idx}", "--now-ms", str(10010 + idx * 100)
            ])
            d = op_json(binary, state, "drive", [
                "--caller", "auto-man", "--principal", "alice", "--task-id", s["task_id"],
                "--outcome", outcome, "--now-ms", str(10050 + idx * 100)
            ])
            inv = op_json(binary, state, "inventory", ["--caller", "auto-cli", "--principal", "alice"])
            assert inv["entries"] == [], f"non-succeeded outcome `{outcome}` must never show installed: {inv}"
            if outcome == "cancel":
                # Cancelled task cannot be retried
                re = op_json(binary, state, "retry", [
                    "--caller", "auto-store", "--principal", "alice", "--task-id", d["task_id"], "--now-ms", "20000"
                ], expect_ok=False)
                assert "unsupported_action" in re.stderr, re.stderr
            elif outcome == "interrupt":
                # Retryable interrupted task returns NEW Plan without creating a task
                before_n = len(op_json(binary, state, "list-tasks", ["--caller", "auto-cli", "--principal", "alice"]))
                rp = op_json(binary, state, "retry", [
                    "--caller", "auto-store", "--principal", "alice", "--task-id", d["task_id"], "--now-ms", "20000"
                ])
                after_n = len(op_json(binary, state, "list-tasks", ["--caller", "auto-cli", "--principal", "alice"]))
                assert rp["id"] == "auto-scape" and before_n == after_n


def case_v05(binary: str):
    """V-05: Ownership::System/External read-only, Unsupported blocked, SystemInstaller separated, 0 backend calls on auth/interface reject."""
    with tempfile.TemporaryDirectory(prefix="acs04-v05-") as td:
        tmp = Path(td)
        state = tmp / "state"
        seed_catalog(binary, tmp, state)
        seed_inv = write_req(tmp, "seed_inv.json", {
            "caller": "desktop-host", "principal": "alice", "interface_version": "auto.install/1",
            "records": [{
                "id": "firefox-sys", "provider": "nix", "package_id": "firefox", "scope": "user",
                "version": "128.0", "ownership": "system",
            }],
        })
        op_json(binary, state, "seed-inventory", ["--request-json", str(seed_inv)])

        # Preinstalled system package cannot be uninstalled via user install
        nm = op_json(binary, state, "plan", [
            "--caller", "auto-store", "--principal", "alice", "--op", "uninstall", "--id", "firefox-sys", "--now-ms", "10000"
        ], expect_ok=False)
        assert "not_managed" in nm.stderr, nm.stderr

        # Unsupported platform item rejected
        pu = op_json(binary, state, "plan", [
            "--caller", "auto-store", "--principal", "alice", "--op", "install", "--id", "win-only-tool", "--now-ms", "10000"
        ], expect_ok=False)
        assert "platform_unsupported" in pu.stderr, pu.stderr

        # System installer item AND system installer caller both rejected
        si1 = op_json(binary, state, "plan", [
            "--caller", "auto-store", "--principal", "alice", "--op", "install", "--id", "autonix-live-installer", "--now-ms", "10000"
        ], expect_ok=False)
        assert "system_installer_separated" in si1.stderr, si1.stderr
        si2 = op_json(binary, state, "search", [
            "--caller", "autonix-installer", "--principal", "alice"
        ], expect_ok=False)
        assert "system_installer_separated" in si2.stderr, si2.stderr

        # Wrong interface & readonly caller rejected BEFORE touching backend (backend_call_count unchanged!)
        calls_before = op_json(binary, state, "status", [])["backend_call_count"]
        wi = op_json(binary, state, "plan", [
            "--caller", "auto-cli", "--principal", "alice", "--interface", "auto.install/99",
            "--op", "install", "--id", "auto-scape", "--now-ms", "10000"
        ], expect_ok=False)
        assert "invalid_schema" in wi.stderr, wi.stderr
        ro = op_json(binary, state, "plan", [
            "--caller", "readonly-viewer", "--principal", "alice",
            "--op", "install", "--id", "auto-scape", "--now-ms", "10000"
        ], expect_ok=False)
        assert "permission_denied" in ro.stderr, ro.stderr
        ro_w = op_json(binary, state, "open-window", [
            "--caller", "readonly-viewer", "--principal", "alice", "--window-id", "w-ro"
        ], expect_ok=False)
        assert "permission_denied" in ro_w.stderr, ro_w.stderr
        assert op_json(binary, state, "status", [])["backend_call_count"] == calls_before


def case_v06(binary: str):
    """V-06: Security guardrails (zero disk pollution, symlink, principal isolation, unique `.corrupt.bak.*`, verify CLI)."""
    with tempfile.TemporaryDirectory(prefix="acs04-v06-") as td:
        tmp = Path(td)
        empty = tmp / "empty"
        empty.mkdir()
        assert op_json(binary, empty, "status", [])["catalog_count"] == 0
        op_json(binary, empty, "search", ["--caller", "auto-cli", "--principal", "alice"])
        op_json(binary, empty, "inventory", ["--caller", "auto-cli", "--principal", "alice"])
        op_json(binary, empty, "audit-tail", [])
        assert list(empty.iterdir()) == [], f"read-only polluted empty dir: {list(empty.iterdir())}"

        # Symlink state dir rejected
        real_dir = tmp / "real"
        real_dir.mkdir()
        link_dir = tmp / "link"
        os.symlink(real_dir, link_dir)
        assert "path_rejected" in op_json(binary, link_dir, "status", [], expect_ok=False).stderr

        # Principal isolation + tampered confirmation digest triggers `.corrupt.bak.*` quarantine
        state = tmp / "state"
        seed_catalog(binary, tmp, state)
        p_a = op_json(binary, state, "plan", [
            "--caller", "auto-cli", "--principal", "alice", "--op", "install", "--id", "auto-scape", "--now-ms", "10000"
        ])
        assert "plan_unknown" in op_json(binary, state, "get-plan", [
            "--caller", "auto-cli", "--principal", "bob", "--plan-id", p_a["plan_id"]
        ], expect_ok=False).stderr

        sf = state / "acs-install-state.json"
        doc = json.loads(sf.read_text(encoding="utf-8"))
        doc["principals"]["alice"]["plans"][p_a["plan_id"]]["confirmation_digest"] = "0" * 64
        sf.write_text(json.dumps(doc), encoding="utf-8")
        assert "corrupt_state" in op_json(binary, state, "status", [], expect_ok=False).stderr
        sf.write_text("{corrupt2", encoding="utf-8")
        assert "corrupt_state" in op_json(binary, state, "status", [], expect_ok=False).stderr
        assert len(list(state.glob("*.corrupt.bak.*"))) == 2

        # Built-in verify CLI
        vp = run_cli(binary, ["--acs-install-verify", "--work-dir", str(tmp / "vcli")])
        vdoc = json.loads(vp.stdout)
        assert vdoc["contract"] == "acs.install/1" and vdoc["status"] == "ok", vdoc


CASES = {
    "V-01": case_v01,
    "V-02": case_v02,
    "V-03": case_v03,
    "V-04": case_v04,
    "V-05": case_v05,
    "V-06": case_v06,
}


def main():
    parser = argparse.ArgumentParser(description="Verify PLAN-147 ACS-04 software install entries")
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
