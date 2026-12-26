#!/usr/bin/env python3
"""
PLAN-134 (ACS-08) End-to-End Verification: APE Read-Only Download Status Item
Sample (`acs.ape-readonly/1`) — V-01..V-06:
  V-01: permission_intersection_and_zero_leak
  V-02: builtin_and_plugin_count_consistency
  V-03: lifecycle_hot_update_approval_rollback_revoke
  V-04: fault_isolation_and_service_restart_fence
  V-05: all_plugins_disabled_and_workdir_guard
  V-06: benchmark_plugins_off_vs_on (two isolated OS processes!)

Usage:
  python3 scripts/tests/verify_acs_ape_sample.py --case all

Environment:
  AUTO_OS_DESKTOP_BIN: Optional explicit path to compiled `ui-desktop` binary.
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


def run_json_cli(desktop_bin: Path, cli_args: list[str]) -> tuple[dict[str, Any], float]:
    t0 = time.monotonic()
    proc = subprocess.run([str(desktop_bin), *cli_args], capture_output=True, text=True, timeout=8.0)
    wall_ms = (time.monotonic() - t0) * 1000.0
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop {cli_args} failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
        )
    return json.loads(proc.stdout), wall_ms


def case_v01_permissions_and_zero_leak(desktop_bin: Path) -> None:
    rep, _ = run_json_cli(desktop_bin, ["--acs-ape-sample-verify", "--scenario", "permissions"])
    assert rep["contract"] == "acs.ape-readonly/1"
    assert rep["ok"] is True
    assert rep["zero_secret_leak_verified"] is True
    assert rep["write_proxy_denied"] is True
    assert rep["narrow_scope_denied"] is True


def case_v02_count_consistency(desktop_bin: Path) -> None:
    rep, _ = run_json_cli(desktop_bin, ["--acs-ape-sample-verify", "--scenario", "consistency"])
    assert rep["ok"] is True
    assert rep["initial_active_count"] == 2
    assert rep["after_complete_active_count"] == 1
    assert rep["plugin_badge_count"] == 1
    assert rep["other_principal_isolated"] is True


def case_v03_lifecycle_stale_callbacks(desktop_bin: Path) -> None:
    rep, _ = run_json_cli(desktop_bin, ["--acs-ape-sample-verify", "--scenario", "lifecycle"])
    assert rep["ok"] is True
    assert rep["stale_callbacks_dropped"] >= 3
    assert rep["revoked_rollback_denied"] is True


def case_v04_fault_isolation_and_restart(desktop_bin: Path) -> None:
    rep, _ = run_json_cli(desktop_bin, ["--acs-ape-sample-verify", "--scenario", "faults"])
    assert rep["ok"] is True
    assert rep["stale_callbacks_dropped"] >= 3
    assert rep["builtin_active_count_after_faults"] == 1


def case_v05_all_disabled_and_workdir_guard(desktop_bin: Path) -> None:
    work_dir = Path(tempfile.mkdtemp(prefix="autoos-acs08-v05-"))
    try:
        rep, _ = run_json_cli(
            desktop_bin, ["--acs-ape-sample-verify", "--work-dir", str(work_dir), "--scenario", "all"]
        )
        assert rep["ok"] is True
        assert rep["count_consistency_verified"] is True
        assert rep["zero_secret_leak_verified"] is True
        assert rep["all_plugins_disabled_downloads_ok"] is True

        # Reject '..' traversal
        proc = subprocess.run(
            [str(desktop_bin), "--acs-ape-sample-verify", "--work-dir", "/tmp/../escape"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        assert proc.returncode != 0, "expected --work-dir '..' traversal to fail"

        # Reject symlink --work-dir
        sym = work_dir / "link-dir"
        target = work_dir / "real-dir"
        target.mkdir()
        sym.symlink_to(target)
        proc_sym = subprocess.run(
            [str(desktop_bin), "--acs-ape-sample-verify", "--work-dir", str(sym)],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        assert proc_sym.returncode != 0, "expected symlink --work-dir to fail"

        # Reject non-directory --work-dir, unknown --scenario, and dangling/flag-as-value CLI flags
        regular_file = work_dir / "not-a-dir.txt"
        regular_file.write_text("hi", encoding="utf-8")
        for bad_args in (
            ["--acs-ape-sample-verify", "--work-dir", str(regular_file)],
            ["--acs-ape-sample-verify", "--scenario", "bogus"],
            ["--acs-ape-sample-verify", "--scenario"],
            ["--acs-ape-sample-verify", "--work-dir", "--scenario", "permissions"],
            ["--acs-ape-sample-bench", "--iterations", "0", "--mode", "off"],
            ["--acs-ape-sample-bench", "--mode"],
        ):
            bad_proc = subprocess.run(
                [str(desktop_bin), *bad_args],
                capture_output=True,
                text=True,
                timeout=5.0,
            )
            assert bad_proc.returncode != 0, f"expected CLI failure for {bad_args!r}"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def case_v06_benchmark_off_vs_on(desktop_bin: Path) -> None:
    # Run TWO isolated OS processes for clean, uncontaminated RSS & cold-start comparison!
    rep_off, wall_off_ms = run_json_cli(
        desktop_bin, ["--acs-ape-sample-bench", "--mode", "off", "--iterations", "500"]
    )
    rep_on, wall_on_ms = run_json_cli(
        desktop_bin, ["--acs-ape-sample-bench", "--mode", "on", "--iterations", "500"]
    )
    assert rep_off["contract"] == "acs.ape-readonly/1" and rep_off["ok"] is True
    assert rep_on["contract"] == "acs.ape-readonly/1" and rep_on["ok"] is True
    off = rep_off["plugins_off"]
    on = rep_on["plugins_on"]
    for side in (off, on):
        assert isinstance(side["cold_start_us"], int) and side["cold_start_us"] >= 0
        assert isinstance(side["avg_call_ns"], int) and side["avg_call_ns"] >= 0
        assert isinstance(side["p95_call_ns"], int) and side["p95_call_ns"] >= 0
        if sys.platform.startswith("linux"):
            assert isinstance(side["rss_kib"], int) and side["rss_kib"] > 0
    print(
        f"  [bench] OFF: proc_wall={wall_off_ms:.1f}ms cold={off['cold_start_us']}us "
        f"avg={off['avg_call_ns']}ns p95={off['p95_call_ns']}ns rss={off['rss_kib']}KiB | "
        f"ON: proc_wall={wall_on_ms:.1f}ms cold={on['cold_start_us']}us "
        f"avg={on['avg_call_ns']}ns p95={on['p95_call_ns']}ns rss={on['rss_kib']}KiB"
    )


CASES = [
    ("v01_permissions_and_zero_leak", case_v01_permissions_and_zero_leak),
    ("v02_count_consistency", case_v02_count_consistency),
    ("v03_lifecycle_stale_callbacks", case_v03_lifecycle_stale_callbacks),
    ("v04_fault_isolation_and_restart", case_v04_fault_isolation_and_restart),
    ("v05_all_disabled_and_workdir_guard", case_v05_all_disabled_and_workdir_guard),
    ("v06_benchmark_off_vs_on", case_v06_benchmark_off_vs_on),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-134 (ACS-08) APE Read-Only Sample Verification")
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
    print(f"OK: {len(selected)}/{len(selected)} ACS-08 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
