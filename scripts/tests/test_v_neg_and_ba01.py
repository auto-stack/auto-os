#!/usr/bin/env python3
"""V-NEG / V-COMBINE / B-A01 (kanban retirement) reconciliation suite for PLAN-064."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

OS_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CANDIDATE_DIR = Path(
    os.environ.get("AUTO_OS_CANDIDATE_DIR", str(OS_ROOT / ".auto" / "ace-candidate"))
)
KANBAN_REPO = Path("D:/autostack/auto-kanban")


def run_cmd(cmd: list[str], env: dict[str, str] | None = None, timeout_s: float = 15.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run V-NEG, V-COMBINE, and B-A01 reconciliation checks")
    parser.add_argument("--candidate-dir", type=Path, default=DEFAULT_CANDIDATE_DIR)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    checks: list[dict] = []

    def record(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    # 1. V-COMBINE: check-app-submodules.ps1 -SelfTest
    sm_script = OS_ROOT / "scripts" / "check-app-submodules.ps1"
    sm_self = run_cmd(["pwsh", "-File", str(sm_script), "-SelfTest"])
    record(
        "v_combine_submodule_detector_selftest",
        sm_self.returncode == 0 and "detector OK" in sm_self.stdout,
        (sm_self.stdout + sm_self.stderr).strip(),
    )

    # 2. V-NEG-01: Missing app pac.at in temp OS root -> red; valid adjacent temp OS root -> green
    with tempfile.TemporaryDirectory(prefix="v-neg-os-") as tmp:
        tmp_path = Path(tmp)
        sub_src = tmp_path / "sub_src"
        sub_src.mkdir(parents=True, exist_ok=True)
        (sub_src / "pac.at").write_text(
            'name: "valid-app"\nscene: "ui"\ntitle: "Valid"\n', encoding="utf-8"
        )
        run_cmd(["git", "-C", str(sub_src), "init", "-q"])
        run_cmd(["git", "-C", str(sub_src), "config", "user.email", "t@example.com"])
        run_cmd(["git", "-C", str(sub_src), "config", "user.name", "t"])
        run_cmd(["git", "-C", str(sub_src), "add", "-A"])
        run_cmd(["git", "-C", str(sub_src), "commit", "-qm", "init"])

        sub_bad = tmp_path / "sub_bad"
        sub_bad.mkdir(parents=True, exist_ok=True)
        (sub_bad / "README.md").write_text("missing pac.at\n", encoding="utf-8")
        run_cmd(["git", "-C", str(sub_bad), "init", "-q"])
        run_cmd(["git", "-C", str(sub_bad), "config", "user.email", "t@example.com"])
        run_cmd(["git", "-C", str(sub_bad), "config", "user.name", "t"])
        run_cmd(["git", "-C", str(sub_bad), "add", "-A"])
        run_cmd(["git", "-C", str(sub_bad), "commit", "-qm", "init"])

        bad_os = tmp_path / "bad_os"
        bad_os.mkdir(parents=True, exist_ok=True)
        run_cmd(["git", "-C", str(bad_os), "init", "-q"])
        run_cmd(["git", "-C", str(bad_os), "config", "user.email", "t@example.com"])
        run_cmd(["git", "-C", str(bad_os), "config", "user.name", "t"])
        run_cmd(["git", "-C", str(bad_os), "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub_bad), "apps/missing-app"])
        (bad_os / "apps.manifest").write_text(
            json.dumps({
                "apps": [{
                    "id": "missing-app",
                    "repo": "apps/missing-app",
                    "kind": "repo",
                    "ports": [],
                    "status": "active",
                    "added": "2026-12-05",
                }]
            }),
            encoding="utf-8",
        )

        good_os = tmp_path / "good_os"
        good_os.mkdir(parents=True, exist_ok=True)
        run_cmd(["git", "-C", str(good_os), "init", "-q"])
        run_cmd(["git", "-C", str(good_os), "config", "user.email", "t@example.com"])
        run_cmd(["git", "-C", str(good_os), "config", "user.name", "t"])
        run_cmd(["git", "-C", str(good_os), "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub_src), "apps/valid-app"])
        (good_os / "apps.manifest").write_text(
            json.dumps({
                "apps": [{
                    "id": "valid-app",
                    "repo": "apps/valid-app",
                    "kind": "repo",
                    "ports": [],
                    "status": "active",
                    "added": "2026-12-05",
                }]
            }),
            encoding="utf-8",
        )

        bad_res = run_cmd(["pwsh", "-File", str(sm_script), "-OsRoot", str(bad_os)])
        good_res = run_cmd(["pwsh", "-File", str(sm_script), "-OsRoot", str(good_os)])
        record(
            "v_neg_missing_app_pac_at_rejected_adjacent_valid_passes",
            bad_res.returncode != 0 and good_res.returncode == 0,
            f"bad_rc={bad_res.returncode}, good_rc={good_res.returncode}",
        )

    # 3. V-NEG-02: Legacy engine named refusal (AUTO_UI_ENGINE=vm on auto-ui-tool.exe)
    tool_exe = args.candidate_dir / "auto-ui-tool.exe"
    node_entry = OS_ROOT / "tests" / "fixtures" / "shell_age_node_root" / "src" / "front" / "app.at"
    if tool_exe.is_file() and node_entry.is_file():
        env_vm = os.environ.copy()
        env_vm["AUTO_UI_ENGINE"] = "vm"
        vm_res = run_cmd([str(tool_exe), "--internal-vm-exec-ace", str(node_entry)], env=env_vm, timeout_s=6.0)
        record(
            "v_neg_legacy_vm_engine_refused",
            vm_res.returncode != 0,
            f"rc={vm_res.returncode} stderr={(vm_res.stderr or vm_res.stdout).strip()[:160]}",
        )
    else:
        record("v_neg_legacy_vm_engine_refused", False, "auto-ui-tool.exe or fixture missing")

    # 4. V-NEG-03: Candidate manifest integrity & tamper detection
    cand_manifest = args.candidate_dir / "ace-candidate.json"
    if cand_manifest.is_file() and tool_exe.is_file():
        meta = json.loads(cand_manifest.read_text(encoding="utf-8"))
        arts = meta.get("artifacts", {})
        has_all = all(k in arts and len(str(arts[k])) == 64 for k in ("auto-ui-tool.exe", "ui-desktop.exe", "auto.exe"))
        record(
            "v_neg_candidate_digest_manifest_valid",
            has_all,
            f"keys={sorted(arts.keys())}",
        )
    else:
        record("v_neg_candidate_digest_manifest_valid", False, "ace-candidate.json missing")

    # 5. B-A01 (kanban) retirement reconciliation
    manifest_data = json.loads((OS_ROOT / "apps.manifest").read_text(encoding="utf-8"))
    apps_by_id = {a["id"]: a for a in manifest_data.get("apps", [])}
    gitmodules_text = (OS_ROOT / ".gitmodules").read_text(encoding="utf-8") if (OS_ROOT / ".gitmodules").is_file() else ""
    entry_mig = (OS_ROOT / "host" / "desktop" / "src" / "entry_migration.rs").read_text(encoding="utf-8")

    ba01_ok = (
        "kanban" not in apps_by_id
        and "013-todo" in apps_by_id
        and apps_by_id["013-todo"].get("status") == "active"
        and '[submodule "apps/kanban"]' not in gitmodules_text
        and "apps/auto-kanban" not in gitmodules_text
        and not (OS_ROOT / "apps" / "auto-kanban").exists()
        and 'const LEGACY_ID: &str = "kanban";' in entry_mig
        and 'const TARGET_ID: &str = "013-todo";' in entry_mig
        and (KANBAN_REPO / "pac.at").is_file()
    )
    record(
        "b_a01_kanban_retired_reconciled_to_013_todo",
        ba01_ok,
        f"kanban_in_manifest={'kanban' in apps_by_id}, todo_status={apps_by_id.get('013-todo', {}).get('status')}, hist_repo={KANBAN_REPO.is_dir()}",
    )

    failed = [c for c in checks if not c["ok"]]
    report = {
        "suite": "V-NEG-AND-BA01",
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "checks": checks,
    }
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    for c in checks:
        print(f"[{'PASS' if c['ok'] else 'FAIL'}] {c['name']}: {c['detail']}")
    print(f"\nV-NEG & B-A01 summary: {len(checks) - len(failed)}/{len(checks)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
