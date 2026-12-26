#!/usr/bin/env python3
"""
PLAN-132 (ACS-03) End-to-End Verification: Reusable Scoped Settings Service
(`acs.settings/1`) — Multi-Process Two-Way Refresh, Conflict Prompts & Disjoint
Merge, Field-Level ACL Isolation, Offline Target Maintenance & Concurrency.

Usage:
  python3 scripts/tests/verify_acs_settings.py --case all
  python3 scripts/tests/verify_acs_settings.py --case shared_refresh

Environment:
  AUTO_OS_DESKTOP_BIN: Optional explicit path to compiled `ui-desktop` binary.
"""

from __future__ import annotations

import argparse
import concurrent.futures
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


def run_op(
    desktop_bin: Path,
    config_root: Path,
    principal: str,
    op: str,
    *,
    module: str | None = None,
    fields: list[str] | None = None,
    base_rev: int | None = None,
    policy: str | None = None,
    patch: dict[str, Any] | None = None,
    since: int | None = None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cmd = [
        str(desktop_bin),
        "--acs-settings-op",
        "--config-root",
        str(config_root),
        "--principal",
        principal,
        "--op",
        op,
    ]
    if module is not None:
        cmd.extend(["--module", module])
    if fields is not None:
        cmd.extend(["--fields", ",".join(fields)])
    if base_rev is not None:
        cmd.extend(["--base-rev", str(base_rev)])
    if policy is not None:
        cmd.extend(["--policy", policy])
    if patch is not None:
        cmd.extend(["--patch-json", json.dumps(patch)])
    if since is not None:
        cmd.extend(["--since", str(since)])
    if overrides is not None:
        cmd.extend(["--overrides-json", json.dumps(overrides)])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0)
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop --acs-settings-op failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
        )
    return json.loads(proc.stdout)


# ---------------------------------------------------------------------------
# V-01: Settings Center + Embedded Settings Page Shared Read/Write & Two-Way Refresh
# ---------------------------------------------------------------------------
def case_shared_refresh(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs03-v01-"))
    try:
        # Both surfaces read the exact same module (`reader`) in separate OS processes
        center_s1 = run_op(desktop_bin, root, "os-config", "read", module="reader")
        reader_s1 = run_op(desktop_bin, root, "018-book-reader", "read", module="reader")
        assert center_s1["ok"] is True and reader_s1["ok"] is True
        assert center_s1["snapshot"]["revision"] == 1
        assert reader_s1["snapshot"]["revision"] == 1
        assert center_s1["snapshot"]["values"]["font_size"] == 16
        assert reader_s1["snapshot"]["values"]["font_size"] == 16

        # Settings Center changes font_size -> Embedded Page polls & refreshes
        w1 = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="reader",
            base_rev=1,
            patch={"font_size": 20},
        )
        assert w1["ok"] is True and w1["receipt"]["revision"] == 2
        ev_seq_1 = w1["receipt"]["event_seq"]

        poll_reader = run_op(desktop_bin, root, "018-book-reader", "poll", since=0)
        assert poll_reader["ok"] is True
        assert len(poll_reader["poll"]["events"]) == 1
        assert poll_reader["poll"]["events"][0]["module_id"] == "reader"
        assert poll_reader["poll"]["events"][0]["changed_fields"] == ["font_size"]
        assert poll_reader["poll"]["events"][0]["writer"] == "os-config"

        reader_s2 = run_op(desktop_bin, root, "018-book-reader", "read", module="reader")
        assert reader_s2["snapshot"]["revision"] == 2
        assert reader_s2["snapshot"]["values"]["font_size"] == 20

        # Embedded Page changes reading_theme -> Settings Center polls & refreshes
        w2 = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "write",
            module="reader",
            base_rev=2,
            patch={"reading_theme": "sepia"},
        )
        assert w2["ok"] is True and w2["receipt"]["revision"] == 3
        assert w2["receipt"]["backup_written"] is True

        poll_center = run_op(desktop_bin, root, "os-config", "poll", since=ev_seq_1)
        assert poll_center["ok"] is True
        assert len(poll_center["poll"]["events"]) == 1
        assert poll_center["poll"]["events"][0]["changed_fields"] == ["reading_theme"]
        assert poll_center["poll"]["events"][0]["writer"] == "018-book-reader"

        center_s3 = run_op(desktop_bin, root, "os-config", "read", module="reader")
        assert center_s3["snapshot"]["revision"] == 3
        assert center_s3["snapshot"]["values"]["font_size"] == 20
        assert center_s3["snapshot"]["values"]["reading_theme"] == "sepia"

        # Verify `.at` projection and `.bak` exist on disk
        atom_file = root / "apps" / "reader" / "config.at"
        atom_bak = Path(f"{atom_file}.bak")
        assert atom_file.is_file() and atom_bak.is_file()
        atom_text = atom_file.read_text(encoding="utf-8")
        assert "font_size : 20" in atom_text
        assert 'reading_theme : "sepia"' in atom_text
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-02: Revision Conflict Prompting (Same-Field & StrictCas) + Disjoint Merge
# ---------------------------------------------------------------------------
def case_conflict_and_merge(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs03-v02-"))
    try:
        # Both surfaces read rev 1; Settings Center commits font_size=22 -> rev 2
        w1 = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="reader",
            base_rev=1,
            patch={"font_size": 22},
        )
        assert w1["ok"] is True and w1["receipt"]["revision"] == 2

        # Embedded Page attempts stale same-field write with base_rev=1 -> RevisionConflict prompt!
        conflict = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "write",
            module="reader",
            base_rev=1,
            policy="merge_disjoint",
            patch={"font_size": 12},
        )
        assert conflict["ok"] is False
        err = conflict["error"]
        assert err["code"] == "revision_conflict"
        assert err["base_revision"] == 1 and err["current_revision"] == 2
        assert len(err["conflicts"]) == 1
        c0 = err["conflicts"][0]
        assert c0["field"] == "font_size"
        assert c0["base_value"] == 16
        assert c0["current_value"] == 22
        assert c0["proposed_value"] == 12
        assert c0["current_writer"] == "os-config"

        # Confirm disk stayed untouched at rev 2 / font_size 22
        snap = run_op(desktop_bin, root, "018-book-reader", "read", module="reader")["snapshot"]
        assert snap["revision"] == 2 and snap["values"]["font_size"] == 22

        # StrictCas on disjoint field with stale base_rev=1 -> prompts conflict too
        strict_c = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "write",
            module="reader",
            base_rev=1,
            policy="strict_cas",
            patch={"line_height_x10": 20},
        )
        assert strict_c["ok"] is False and strict_c["error"]["code"] == "revision_conflict"

        # MergeDisjoint on disjoint field with stale base_rev=1 -> lossless merge to rev 3!
        merged = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "write",
            module="reader",
            base_rev=1,
            policy="merge_disjoint",
            patch={"line_height_x10": 20},
        )
        assert merged["ok"] is True
        assert merged["receipt"]["revision"] == 3
        assert merged["receipt"]["merged_disjoint"] is True

        snap3 = run_op(desktop_bin, root, "os-config", "read", module="reader")["snapshot"]
        assert snap3["values"]["font_size"] == 22
        assert snap3["values"]["line_height_x10"] == 20
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-03: Unauthorized Field & Cross-Module Denial + Zero Private Event Leakage
# ---------------------------------------------------------------------------
def case_acl_isolation(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs03-v03-"))
    try:
        # 1. Settings Center cannot read or write product-private fields
        for mod, priv_field in (
            ("reader", "library_private_token"),
            ("autoterm", "shell_priv_env_key"),
            ("desktop", "host_internal_salt"),
            ("notes", "local_encryption_key"),
        ):
            r = run_op(desktop_bin, root, "os-config", "read-fields", module=mod, fields=[priv_field])
            assert r["ok"] is False and r["error"]["code"] == "unauthorized_field"
            w = run_op(
                desktop_bin,
                root,
                "os-config",
                "write",
                module=mod,
                base_rev=1,
                patch={priv_field: "attempt-overwrite"},
            )
            assert w["ok"] is False and w["error"]["code"] == "unauthorized_field"

        # 2. Mixed patch (1 allowed + 1 unauthorized) rejected atomically with ZERO mutation!
        mixed = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="reader",
            base_rev=1,
            patch={"font_size": 25, "library_private_token": "leak"},
        )
        assert mixed["ok"] is False and mixed["error"]["code"] == "unauthorized_field"
        assert run_op(desktop_bin, root, "os-config", "read", module="reader")["snapshot"]["revision"] == 1

        # 3. 018-book-reader writes its own private field -> does NOT touch `.at`, does NOT leak to os-config
        #    revision/meta/poll, and does NOT cause phantom StrictCas conflict for os-config!
        secret_tok = "reader-only-secret-token-777"
        own_w = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "write",
            module="reader",
            base_rev=1,
            patch={"library_private_token": secret_tok},
        )
        assert own_w["ok"] is True
        atom_path = root / "apps" / "reader" / "config.at"
        assert not atom_path.exists(), "private-only write must not create/touch plaintext config.at"
        center_snap = run_op(desktop_bin, root, "os-config", "read", module="reader")["snapshot"]
        assert center_snap["revision"] == 1 and center_snap["updated_by"] == "default"
        poll_center = run_op(desktop_bin, root, "os-config", "poll", since=0)
        assert poll_center["poll"]["events"] == []
        assert poll_center["poll"]["cursor_seq"] == 0
        # Subsequent StrictCas shared write by os-config at base_rev=1 succeeds with zero phantom conflict!
        shared_after_priv = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="reader",
            base_rev=1,
            policy="strict_cas",
            patch={"font_size": 18},
        )
        assert shared_after_priv["ok"] is True and shared_after_priv["receipt"]["event_seq"] == 1
        atom_text = atom_path.read_text(encoding="utf-8")
        assert secret_tok not in atom_text and "library_private_token" not in atom_text

        # 4. Cross-module isolation: reader reads desktop.theme_mode, denied desktop.dock_position & autoterm
        ok_theme = run_op(
            desktop_bin, root, "018-book-reader", "read-fields", module="desktop", fields=["theme_mode"]
        )
        assert ok_theme["ok"] is True and ok_theme["snapshot"]["values"]["theme_mode"] == "system"
        deny_dock = run_op(
            desktop_bin, root, "018-book-reader", "read-fields", module="desktop", fields=["dock_position"]
        )
        assert deny_dock["ok"] is False and deny_dock["error"]["code"] == "unauthorized_field"
        deny_write_desktop = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "write",
            module="desktop",
            base_rev=1,
            patch={"theme_mode": "dark"},
        )
        assert deny_write_desktop["ok"] is False and deny_write_desktop["error"]["code"] == "unauthorized_field"
        deny_term = run_op(desktop_bin, root, "018-book-reader", "read", module="autoterm")
        assert deny_term["ok"] is False and deny_term["error"]["code"] == "unauthorized_field"

        # 5. Rogue principal denied everywhere
        rogue = run_op(desktop_bin, root, "rogue-app", "read", module="reader")
        assert rogue["ok"] is False and rogue["error"]["code"] == "unauthorized_field"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-04: Offline Target Product Maintenance (Zero Running Product Processes)
# ---------------------------------------------------------------------------
def case_offline_maintenance(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs03-v04-"))
    try:
        # Neither 018-book-reader nor auto-term is running; Settings Center maintains both offline
        mods = run_op(desktop_bin, root, "os-config", "modules")
        assert mods["ok"] is True
        by_id = {m["id"]: m for m in mods["modules"]}
        assert by_id["reader"]["offline_maintenance_supported"] is True
        assert by_id["autoterm"]["offline_maintenance_supported"] is True

        w_reader = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="reader",
            base_rev=1,
            patch={"font_size": 19, "auto_sync_notes": False},
        )
        w_term = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="autoterm",
            base_rev=1,
            patch={"scrollback_lines": 12000, "color_scheme": "solarized-dark"},
        )
        assert w_reader["ok"] is True and w_term["ok"] is True

        # Product later starts ("comes online") and reads exact offline-maintained settings!
        r_snap = run_op(desktop_bin, root, "018-book-reader", "read", module="reader")["snapshot"]
        assert r_snap["revision"] == 2
        assert r_snap["values"]["font_size"] == 19
        assert r_snap["values"]["auto_sync_notes"] is False

        t_snap = run_op(desktop_bin, root, "auto-term", "read", module="autoterm")["snapshot"]
        assert t_snap["revision"] == 2
        assert t_snap["values"]["scrollback_lines"] == 12000
        assert t_snap["values"]["color_scheme"] == "solarized-dark"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-05: 6-Process Concurrent Kernel Lock Serialization & Zero Corruption
# ---------------------------------------------------------------------------
def case_concurrent_multiprocess(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs03-v05-"))
    try:
        # 4 distinct fields updated concurrently from 4 independent OS processes using merge_disjoint
        jobs = [
            ("os-config", {"font_size": 24}),
            ("018-book-reader", {"line_height_x10": 22}),
            ("os-config", {"reading_theme": "dark"}),
            ("018-book-reader", {"auto_sync_notes": False}),
            # Plus 2 competing writers on the same field font_size (at least one must conflict!)
            ("018-book-reader", {"font_size": 11}),
            ("os-config", {"font_size": 30}),
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futs = [
                pool.submit(
                    run_op,
                    desktop_bin,
                    root,
                    principal,
                    "write",
                    module="reader",
                    base_rev=1,
                    policy="merge_disjoint",
                    patch=patch,
                )
                for principal, patch in jobs
            ]
            results = [f.result(timeout=8.0) for f in futs]

        # Exactly 4 commits succeed (3 disjoint fields + 1 winner of the 3-way font_size race),
        # and exactly 2 lose with revision_conflict!
        ok_res = [r for r in results if r["ok"]]
        err_res = [r for r in results if not r["ok"]]
        assert len(ok_res) == 4, f"expected 4 successes, got {len(ok_res)}: {results}"
        assert len(err_res) == 2, f"expected 2 conflicts, got {len(err_res)}: {results}"
        for er in err_res:
            assert er["error"]["code"] == "revision_conflict"

        final_snap = run_op(desktop_bin, root, "os-config", "read", module="reader")["snapshot"]
        assert final_snap["revision"] == 5
        assert final_snap["values"]["font_size"] in (24, 11, 30)
        assert final_snap["values"]["line_height_x10"] == 22
        assert final_snap["values"]["reading_theme"] == "dark"
        assert final_snap["values"]["auto_sync_notes"] is False

        # Event log must have strictly monotonic sequences 1..=4
        polled = run_op(desktop_bin, root, "018-book-reader", "poll", since=0)["poll"]
        seqs = [e["seq"] for e in polled["events"]]
        assert seqs == [1, 2, 3, 4], f"non-monotonic event seqs: {seqs}"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-06: Effective View Local Override Preservation & Validation Rejections
# ---------------------------------------------------------------------------
def case_effective_overrides_and_validation(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs03-v06-"))
    try:
        # Defaults before any write
        eff0 = run_op(desktop_bin, root, "018-book-reader", "effective", module="desktop")["effective"]
        assert eff0["fields"]["theme_family"]["source"] == "default"
        assert eff0["fields"]["theme_mode"]["source"] == "default"

        # Settings Center changes shared desktop theme -> reader pins theme_mode="light" locally
        w = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="desktop",
            base_rev=1,
            patch={"theme_family": "Solarized", "theme_mode": "dark"},
        )
        assert w["ok"] is True

        eff1 = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "effective",
            module="desktop",
            overrides={"theme_mode": "light"},
        )["effective"]
        assert eff1["fields"]["theme_family"]["value"] == "Solarized"
        assert eff1["fields"]["theme_family"]["source"] == "shared"
        assert eff1["fields"]["theme_mode"]["value"] == "light"
        assert eff1["fields"]["theme_mode"]["source"] == "local_override"

        # Invalid override value & unauthorized override field rejected
        bad_ov = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "effective",
            module="desktop",
            overrides={"theme_mode": "neon-rainbow"},
        )
        assert bad_ov["ok"] is False and bad_ov["error"]["code"] == "validation_failed"
        unauth_ov = run_op(
            desktop_bin,
            root,
            "018-book-reader",
            "effective",
            module="desktop",
            overrides={"dock_position": "top"},
        )
        assert unauth_ov["ok"] is False and unauth_ov["error"]["code"] == "unauthorized_field"

        # Out-of-range integer write rejected atomically
        bad_int = run_op(
            desktop_bin,
            root,
            "os-config",
            "write",
            module="reader",
            base_rev=1,
            patch={"font_size": 999},
        )
        assert bad_int["ok"] is False and bad_int["error"]["code"] == "validation_failed"
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# V-07: In-Process Observer Fault Isolation, Corrupt Store Backup & Traversal Guard
# ---------------------------------------------------------------------------
def case_observer_isolation_and_corrupt_guard(desktop_bin: Path) -> None:
    work_dir = Path(tempfile.mkdtemp(prefix="autoos-acs03-v07-"))
    try:
        proc = subprocess.run(
            [str(desktop_bin), "--acs-settings-verify", "--work-dir", str(work_dir)],
            capture_output=True,
            text=True,
            timeout=8.0,
        )
        if proc.returncode != 0:
            raise AssertionError(
                f"--acs-settings-verify failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
            )
        rep = json.loads(proc.stdout)
        assert rep["contract"] == "acs.settings/1"
        assert rep["ok"] is True
        assert rep["observer_panic_isolated"] is True
        assert rep["observer_reentrant_read_ok"] is True
        assert rep["center_events"] == 1
        assert rep["reader_events"] == 2
        assert rep["corrupt_store_backed_up"] is True
        assert rep["traversal_rejected"] is True
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


CASES = [
    ("shared_refresh", case_shared_refresh),
    ("conflict_and_merge", case_conflict_and_merge),
    ("acl_isolation", case_acl_isolation),
    ("offline_maintenance", case_offline_maintenance),
    ("concurrent_multiprocess", case_concurrent_multiprocess),
    ("effective_overrides_and_validation", case_effective_overrides_and_validation),
    ("observer_isolation_and_corrupt_guard", case_observer_isolation_and_corrupt_guard),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-132 (ACS-03) Settings Reuse Verification")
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
    print(f"OK: {len(selected)}/{len(selected)} ACS-03 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
