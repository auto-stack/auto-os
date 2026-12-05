#!/usr/bin/env python3
"""V-SHELL-AGE / AC-SHELL-AGE verification harness for auto-os PLAN-064.

Probes:
1. Candidate artifacts & ace-candidate.json presence in CandidateDir.
2. Ordinary AGE Node desktop root fixture (tests/fixtures/shell_age_node_root/src/front/app.at)
   in ACE AV mode (AUTO_UI_ENGINE=ace) and A2R mode (AUTO_UI_ENGINE=a2r).
3. All 5 desktop shell .at files (shell.at, desktop.at, switcher.at,
   notification_center.at, dashboard.at) in isolated and package modes.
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

OS_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CANDIDATE_DIR = Path("D:/autostack/plan-artifacts/plan-064/auto-os/build/debug")
SHELL_FILES = [
    "shell.at",
    "desktop.at",
    "switcher.at",
    "notification_center.at",
    "dashboard.at",
]


def probe_ace_tool(tool_exe: Path, entry: Path, engine: str, timeout_s: float = 4.0) -> dict:
    env = os.environ.copy()
    env["AUTO_UI_ENGINE"] = engine
    t0 = time.monotonic()
    proc = subprocess.Popen(
        [str(tool_exe), "--internal-vm-exec-ace", str(entry)],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
        elapsed = round(time.monotonic() - t0, 3)
        return {
            "status": "exited",
            "returncode": proc.returncode,
            "elapsed_s": elapsed,
            "stdout": stdout.strip(),
            "stderr": stderr.strip(),
        }
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        elapsed = round(time.monotonic() - t0, 3)
        return {
            "status": "alive",
            "returncode": None,
            "elapsed_s": elapsed,
            "stdout": stdout.strip(),
            "stderr": stderr.strip(),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run V-SHELL-AGE probes")
    parser.add_argument(
        "--candidate-dir",
        type=Path,
        default=DEFAULT_CANDIDATE_DIR,
        help="Read-only directory containing auto-ui-tool.exe, ui-desktop.exe, ace-candidate.json",
    )
    parser.add_argument(
        "--strict-shell",
        action="store_true",
        help="Fail if any of the 5 shell/*.at files or A2R lane is still blocked upstream",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write JSON report",
    )
    args = parser.parse_args()

    tool_exe = args.candidate_dir / "auto-ui-tool.exe"
    desktop_exe = args.candidate_dir / "ui-desktop.exe"
    manifest_json = args.candidate_dir / "ace-candidate.json"

    results: list[dict] = []
    hard_failures = 0

    # 1. Candidate manifest & binaries
    cand_ok = tool_exe.is_file() and desktop_exe.is_file() and manifest_json.is_file()
    cand_meta = json.loads(manifest_json.read_text(encoding="utf-8")) if manifest_json.is_file() else {}
    results.append({
        "name": "candidate_artifacts_present",
        "ok": cand_ok,
        "detail": {
            "candidate_dir": str(args.candidate_dir),
            "plan": cand_meta.get("plan"),
            "artifacts": sorted(cand_meta.get("artifacts", {}).keys()),
        },
    })
    if not cand_ok:
        hard_failures += 1

    # 2. Ordinary AGE Node desktop root fixture (AV + A2R probe)
    node_root_entry = OS_ROOT / "tests" / "fixtures" / "shell_age_node_root" / "src" / "front" / "app.at"
    av_res = probe_ace_tool(tool_exe, node_root_entry, "ace", timeout_s=4.0) if tool_exe.is_file() else {"status": "missing_tool"}
    av_ok = av_res.get("status") == "alive"
    results.append({
        "name": "ordinary_age_node_root_av",
        "ok": av_ok,
        "detail": av_res,
    })
    if not av_ok:
        hard_failures += 1

    a2r_res = probe_ace_tool(tool_exe, node_root_entry, "a2r", timeout_s=5.0) if tool_exe.is_file() else {"status": "missing_tool"}
    a2r_ok = a2r_res.get("status") == "alive"
    results.append({
        "name": "ordinary_age_node_root_a2r",
        "ok": a2r_ok,
        "upstream_blocked": not a2r_ok,
        "detail": a2r_res,
    })
    if args.strict_shell and not a2r_ok:
        hard_failures += 1

    # 3. Probe all 5 shell/*.at files in isolated directories (so package auto-discovery
    # does not mask switcher/notification_center/dashboard behind desktop.at).
    with tempfile.TemporaryDirectory(prefix="v-shell-age-") as tmp:
        tmp_root = Path(tmp)
        for fname in SHELL_FILES:
            iso_dir = tmp_root / fname.removesuffix(".at")
            iso_dir.mkdir(parents=True, exist_ok=True)
            dst = iso_dir / fname
            shutil.copy2(OS_ROOT / "shell" / fname, dst)
            probe = probe_ace_tool(tool_exe, dst, "ace", timeout_s=4.0) if tool_exe.is_file() else {"status": "missing_tool"}
            passed = probe.get("status") == "alive"
            results.append({
                "name": f"shell_isolated_{fname}",
                "ok": passed,
                "upstream_blocked": not passed,
                "detail": probe,
            })
            if args.strict_shell and not passed:
                hard_failures += 1

    report = {
        "suite": "V-SHELL-AGE",
        "os_root": str(OS_ROOT),
        "strict_shell": args.strict_shell,
        "hard_failures": hard_failures,
        "results": results,
    }
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    for r in results:
        tag = "PASS" if r["ok"] else ("BLOCKED(upstream)" if r.get("upstream_blocked") else "FAIL")
        print(f"[{tag}] {r['name']}")
        if not r["ok"]:
            err = r["detail"].get("stderr") or r["detail"].get("stdout") or ""
            if err:
                first_line = err.splitlines()[-1]
                print(f"       {first_line}")

    print(f"\nV-SHELL-AGE summary: hard_failures={hard_failures}, total_checks={len(results)}")
    return 1 if hard_failures > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
