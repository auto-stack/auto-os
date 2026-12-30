#!/usr/bin/env python3
"""
PLAN-138 (ACS-15) End-to-End Verification: Brick Naming Migration Registry,
Dual-Name Alias Resolution, Forwarding Script Parity & AutoOS Repo Residual
Audit (`acs.brick-migration/1`) — V-01..V-06.

Usage:
  python3 scripts/tests/verify_acs_brick_migration.py --case all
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


def case_v01_catalog_and_dual_name_aliases(desktop_bin: Path) -> None:
    cat = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "catalog"])
    assert cat["contract"] == "acs.brick-migration/1" and cat["ok"] is True
    assert len(cat["bricks"]) == 6

    for brick_name, legacy_name, proto in (
        ("notes-brick", "notesfp", "notes.fpack/1"),
        ("download-brick", "downloadsfp", "downloads.fpack/1"),
        ("todo-brick", "workitemsfp", "work-items.fpack/1"),
        ("install-brick", "installfp", "auto.install/1"),
        ("lookup-brick", "lookupfp", "quick-lookup.fpack/1"),
    ):
        r_new = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", brick_name])
        r_old = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", legacy_name])
        assert r_new["resolved_via_legacy_alias"] is False
        assert r_old["resolved_via_legacy_alias"] is True
        assert r_new["brick"] == r_old["brick"]
        assert r_new["brick"]["wire_protocol"] == proto

    r_notes = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", "notes-brick"])
    assert r_notes["brick"]["cross_repo_status"] == "product_repo_migrated"
    r_dl = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", "download-brick"])
    assert r_dl["brick"]["cross_repo_status"] == "product_repo_migrated"
    r_todo = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", "todo-brick"])
    assert r_todo["brick"]["cross_repo_status"] == "product_repo_migrated"

    r_stk = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", "sticker-brick"])
    assert r_stk["brick"]["legacy_package"] is None
    assert r_stk["brick"]["cross_repo_status"] == "unified_pre_release"
    run_expect_fail(desktop_bin, ["--acs-brick-audit", "--op", "resolve", "--name", "unknown-brick"])


def case_v02_wire_protocol_compat_no_brick_v1(desktop_bin: Path) -> None:
    for ok_proto in (
        "notes.fpack/1",
        "downloads.fpack/1",
        "work-items.fpack/1",
        "quick-lookup.fpack/1",
        "auto.install/1",
        "acs.stickers/1",
    ):
        rep = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "check_protocol", "--protocol", ok_proto])
        assert rep["ok"] is True

    for bad_proto in ("notes.brick/1", "downloads.brick/1", "quick-lookup.brick/1"):
        run_expect_fail(desktop_bin, ["--acs-brick-audit", "--op", "check_protocol", "--protocol", bad_proto])


def case_v03_live_autoos_repo_audit(desktop_bin: Path) -> None:
    rep = run_json_cli(
        desktop_bin, ["--acs-brick-audit", "--op", "audit", "--repo-root", str(REPO_ROOT)]
    )
    assert rep["contract"] == "acs.brick-migration/1" and rep["ok"] is True
    assert len(rep["legacy_scripts_preserved"]) == 6
    assert rep["legacy_scripts_missing"] == []
    assert "scripts/brick_provision_downloads_policy.py" in rep["brick_wrappers_present"]
    assert len(rep["compat_comm_specs_present"]) == 4
    assert rep["forbidden_brick_v1_violations"] == []
    assert rep["migrated_product_repos"] == ["auto-notes", "auto-get", "auto-todo"]
    assert set(rep["pending_external_product_repos"]) == {
        "auto-man", "auto-lookup"
    }


def case_v04_negative_mutations_fail_closed(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs15-v04-"))
    try:
        # Build minimal compliant repo tree
        for rel in (
            "scripts/fp_provision_downloads_policy.py",
            "scripts/fp_provision_downloads_policy.ps1",
            "scripts/fp_provision_policy.sh",
            "scripts/fp_provision_policy.ps1",
            "scripts/fp_provision_work_items_policy.sh",
            "scripts/fp_provision_work_items_policy.ps1",
            "scripts/brick_provision_downloads_policy.py",
            "docs/specs/communication/featurepack-v0.md",
            "docs/specs/communication/downloads-featurepack-hosting.md",
            "docs/specs/communication/quick-lookup-featurepack.md",
            "docs/specs/communication/work-items-featurepack-hosting.md",
        ):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("# downloads.fpack/1\n", encoding="utf-8")

        ok_rep = run_json_cli(desktop_bin, ["--acs-brick-audit", "--op", "audit", "--repo-root", str(root)])
        assert ok_rep["ok"] is True

        # Mutation 1a: same-line bare prose + concrete `.brick/1` -> MUST fail closed
        bad_proto = root / "scripts" / "rogue.py"
        bad_proto.write_text('# forbid .brick/1; WIRE = "downloads.brick/1"\n', encoding="utf-8")
        run_expect_fail(desktop_bin, ["--acs-brick-audit", "--op", "audit", "--repo-root", str(root)])
        # Mutation 1b: non-v1 `.brick/2` -> MUST fail closed
        bad_proto.write_text('WIRE = "downloads.brick/2"\n', encoding="utf-8")
        run_expect_fail(desktop_bin, ["--acs-brick-audit", "--op", "audit", "--repo-root", str(root)])
        bad_proto.unlink()

        # Mutation 1c: root `apps.manifest`, `host/`, and `shell/` violations -> MUST fail closed
        for rel_bad, content in (
            ("apps.manifest", '{"health_interface": "downloads.brick/1"}\n'),
            ("host/quick-lookup/src/http.rs", 'const P: &str = "quick-lookup.brick/1";\n'),
            ("shell/shell.at", 'let p = "notes.brick/1"\n'),
        ):
            fp = root / rel_bad
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(content, encoding="utf-8")
            run_expect_fail(desktop_bin, ["--acs-brick-audit", "--op", "audit", "--repo-root", str(root)])
            fp.unlink()

        # Mutation 2: legacy script deleted -> MUST fail closed
        (root / "scripts" / "fp_provision_policy.sh").unlink()
        run_expect_fail(desktop_bin, ["--acs-brick-audit", "--op", "audit", "--repo-root", str(root)])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v05_brick_wrapper_forwarding_parity(desktop_bin: Path) -> None:
    _ = desktop_bin
    legacy = REPO_ROOT / "scripts" / "fp_provision_downloads_policy.py"
    wrapper = REPO_ROOT / "scripts" / "brick_provision_downloads_policy.py"
    p_old = subprocess.run([sys.executable, str(legacy), "--help"], capture_output=True, text=True, timeout=5.0)
    p_new = subprocess.run([sys.executable, str(wrapper), "--help"], capture_output=True, text=True, timeout=5.0)
    assert p_old.returncode == 0 and p_new.returncode == 0
    assert "downloads" in p_new.stdout.lower()

    # Run BOTH against isolated policy paths with REAL fp_provision_downloads_policy.py flags and assert rc==0 + identical schema!
    root = Path(tempfile.mkdtemp(prefix="autoos-acs15-v05-"))
    try:
        out_old = root / "old-policy.json"
        out_new = root / "new-policy.json"
        exp_root = root / "explorer"
        ctr_root = root / "center"
        scp_root = root / "scape"
        for d in (exp_root, ctr_root, scp_root):
            d.mkdir()
        common_args = [
            "--explorer-root", str(exp_root),
            "--center-root", str(ctr_root),
            "--scape-root", str(scp_root),
        ]
        r1 = subprocess.run(
            [sys.executable, str(legacy), "--policy-path", str(out_old), *common_args],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        r2 = subprocess.run(
            [sys.executable, str(wrapper), "--policy-path", str(out_new), *common_args],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        assert r1.returncode == 0, f"legacy provisioning failed: rc={r1.returncode} stderr={r1.stderr!r}"
        assert r2.returncode == 0, f"brick wrapper provisioning failed: rc={r2.returncode} stderr={r2.stderr!r}"
        assert out_old.is_file() and out_new.is_file()

        j_old = json.loads(out_old.read_text(encoding="utf-8"))
        j_new = json.loads(out_new.read_text(encoding="utf-8"))
        assert set(j_old.keys()) == set(j_new.keys())
        by_old = {e["principal"]: e for e in j_old["entries"]}
        by_new = {e["principal"]: e for e in j_new["entries"]}
        assert set(by_old.keys()) == set(by_new.keys()) and len(by_old) >= 3
        for pname in by_old:
            p1, p2 = by_old[pname], by_new[pname]
            assert p1.get("source_app_id") == p2.get("source_app_id")
            assert p1["operations"] == p2["operations"]
            assert p1.get("global_operations") == p2.get("global_operations")
            assert p1["dir_scopes"] == p2["dir_scopes"]
            assert len(p1["cred"]) == 64 and len(p2["cred"]) == 64

        # Verify --check parity on the newly provisioned file
        c1 = subprocess.run(
            [sys.executable, str(legacy), "--policy-path", str(out_new), "--check"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        c2 = subprocess.run(
            [sys.executable, str(wrapper), "--policy-path", str(out_new), "--check"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        assert c1.returncode == 0 and c2.returncode == 0
        assert json.loads(c1.stdout)["status"] == json.loads(c2.stdout)["status"] == "unified_direct_submit"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def case_v06_cli_and_path_security_guards(desktop_bin: Path) -> None:
    root = Path(tempfile.mkdtemp(prefix="autoos-acs15-v06-"))
    try:
        sym = root / "sym-repo"
        sym.symlink_to(REPO_ROOT)
        reg = root / "file.txt"
        reg.write_text("hi", encoding="utf-8")
        for bad in (
            ["--acs-brick-audit", "--op", "audit", "--repo-root", str(sym)],
            ["--acs-brick-audit", "--op", "audit", "--repo-root", "/tmp/../escape"],
            ["--acs-brick-audit", "--op", "audit", "--repo-root", str(reg)],
            ["--acs-brick-audit", "--op", "resolve", "--name", ".."],
            ["--acs-brick-audit", "--op", "bogus"],
            ["--acs-brick-audit", "--op"],
            ["--acs-brick-audit", "--op", "catalog", "--unknown", "1"],
            ["--acs-brick-audit", "--op", "catalog", "--name", "notes-brick"],
            ["--acs-brick-audit", "--op", "check_protocol", "--protocol", "  notes.fpack/1  "],
        ):
            run_expect_fail(desktop_bin, bad)
    finally:
        shutil.rmtree(root, ignore_errors=True)


CASES = [
    ("v01_catalog_and_dual_name_aliases", case_v01_catalog_and_dual_name_aliases),
    ("v02_wire_protocol_compat_no_brick_v1", case_v02_wire_protocol_compat_no_brick_v1),
    ("v03_live_autoos_repo_audit", case_v03_live_autoos_repo_audit),
    ("v04_negative_mutations_fail_closed", case_v04_negative_mutations_fail_closed),
    ("v05_brick_wrapper_forwarding_parity", case_v05_brick_wrapper_forwarding_parity),
    ("v06_cli_and_path_security_guards", case_v06_cli_and_path_security_guards),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-138 (ACS-15) Brick Migration Verification")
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
    print(f"OK: {len(selected)}/{len(selected)} ACS-15 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
