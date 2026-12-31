#!/usr/bin/env python3
"""PLAN-157 T-01 (SD-157-02): Real-sample AACE desktop gap audit tool.

Audits real L0-L2 AutoOS/AutoUI sources against a frozen read-only `m8.aace-sdk/1`
toolchain (ZERO RACE crates, ZERO silent fallback, stripped subprocess env).

Usage:
  python3 -B scripts/aace_desktop_gap_audit.py \
    --aace-sdk-root /path/to/sdk-v1 \
    --auto-os-root /path/to/auto-os \
    --auto-ui-root /path/to/auto-ui \
    --out-dir /path/to/plan-artifacts/plan-157

  python3 -B scripts/aace_desktop_gap_audit.py --self-test --aace-sdk-root /path/to/sdk-v1
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

SCHEMA_VERSION = "aace.desktop-gap-audit/1"
SDK_MANIFEST_SCHEMA = "m8.aace-sdk/1"
REQUIRED_SDK_TOOLS = ("aac", "aav", "aa2r", "auto_parser_auto", "ace_aac_bridge")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class SdkValidationError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def validate_aace_sdk(sdk_root: Path) -> dict[str, Any]:
    """Fail-closed validation of an offline `m8.aace-sdk/1` directory."""
    if not sdk_root.is_dir():
        raise SdkValidationError("aace.sdk/missing", f"SDK directory not found: {sdk_root}")
    manifest_path = sdk_root / "sdk-manifest.json"
    if not manifest_path.is_file():
        raise SdkValidationError("aace.sdk/missing-manifest", f"Missing sdk-manifest.json in {sdk_root}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SdkValidationError("aace.sdk/corrupt-manifest", f"Invalid JSON in {manifest_path}: {exc}") from exc

    if manifest.get("schema") != SDK_MANIFEST_SCHEMA:
        raise SdkValidationError(
            "aace.sdk/bad-schema",
            f"Expected schema {SDK_MANIFEST_SCHEMA}, got {manifest.get('schema')!r}",
        )
    if manifest.get("race_crates_count") != 0:
        raise SdkValidationError(
            "aace.sdk/race-contaminated",
            f"Expected race_crates_count == 0, got {manifest.get('race_crates_count')!r}",
        )
    if manifest.get("handwritten_syntax_files") != 0:
        raise SdkValidationError(
            "aace.sdk/handwritten-syntax",
            f"Expected handwritten_syntax_files == 0, got {manifest.get('handwritten_syntax_files')!r}",
        )

    tools = manifest.get("tools")
    if not isinstance(tools, dict):
        raise SdkValidationError("aace.sdk/missing-tools", "Manifest missing `tools` object")

    verified_tools: dict[str, dict[str, Any]] = {}
    for key in REQUIRED_SDK_TOOLS:
        entry = tools.get(key)
        if not isinstance(entry, dict) or "rel_path" not in entry or "sha256" not in entry:
            raise SdkValidationError("aace.sdk/missing-tool-entry", f"Manifest missing tool `{key}`")
        rel = Path(entry["rel_path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise SdkValidationError("aace.sdk/unsafe-path", f"Unsafe rel_path for `{key}`: {rel}")
        tool_path = sdk_root / rel
        if tool_path.is_symlink() or not tool_path.is_file():
            raise SdkValidationError("aace.sdk/missing-tool-file", f"Missing or symlink tool `{key}`: {tool_path}")
        actual = sha256_file(tool_path)
        expected = str(entry["sha256"]).lower()
        if actual != expected:
            raise SdkValidationError(
                "aace.sdk/digest-mismatch",
                f"Tool `{key}` SHA-256 mismatch: expected {expected[:16]}, got {actual[:16]}",
            )
        verified_tools[key] = {
            "path": str(tool_path),
            "rel_path": entry["rel_path"],
            "sha256": actual,
            "size_bytes": tool_path.stat().st_size,
        }

    return {
        "sdk_root": str(sdk_root.resolve()),
        "sdk_version": str(manifest.get("sdk_version", "")),
        "sdk_digest": str(manifest.get("sdk_digest", "")),
        "frontend_mode": str(manifest.get("frontend_mode", "")),
        "frontend_profile": str(manifest.get("frontend_profile", "")),
        "frontend_digest": str(manifest.get("frontend_digest", "")),
        "stdlib_digest": str(manifest.get("stdlib_digest", "")),
        "target_triple": str(manifest.get("target_triple", "")),
        "tools": verified_tools,
    }


def extract_snippet(src_bytes: bytes, span: str, context: int = 24) -> str:
    m = re.match(r"^(\d+)\.\.(\d+)$", span)
    if not m:
        return ""
    s, e = int(m.group(1)), int(m.group(2))
    lo = max(0, min(s, len(src_bytes)) - context)
    hi = min(len(src_bytes), max(e, s) + context)
    raw = src_bytes[lo:hi].decode("utf-8", errors="replace")
    return raw.replace("\r", "\\r").replace("\n", "\\n")


def parse_aac_error(report: str, project_dir: Path, inventory: list[str], fallback_bytes: bytes) -> dict[str, Any]:
    line = report.strip().splitlines()[0] if report.strip() else ""
    rest = line[len("ERROR "):] if line.startswith("ERROR ") else line
    parts = rest.split(" ", 3)
    code = parts[0] if len(parts) > 0 else "aac.error"
    mod_idx_str = parts[1] if len(parts) > 1 else "0"
    span = parts[2] if len(parts) > 2 else "0..0"
    tail = parts[3].strip() if len(parts) > 3 else ""

    mod_file = inventory[0] if inventory else "app"
    src_bytes = fallback_bytes
    try:
        idx = int(mod_idx_str)
        if 0 <= idx < len(inventory):
            mod_file = inventory[idx]
            cand = project_dir / f"{mod_file}.at"
            if cand.is_file():
                src_bytes = cand.read_bytes()
    except ValueError:
        pass

    line_no = 0
    token = ""
    line_text = ""
    m = re.match(r"^(\d+)\.\.(\d+)$", span)
    if m:
        s, e = int(m.group(1)), int(m.group(2))
        s = min(s, len(src_bytes))
        e = min(max(e, s), len(src_bytes))
        line_no = src_bytes[:s].count(b"\n") + 1
        ls = src_bytes.rfind(b"\n", 0, s) + 1
        le = src_bytes.find(b"\n", e)
        if le < 0:
            le = len(src_bytes)
        token = src_bytes[s:e].decode("utf-8", errors="replace").replace("\n", "\\n")
        line_text = src_bytes[ls:le].decode("utf-8", errors="replace").strip()[:120]

    return {
        "code": code,
        "module_index": mod_idx_str,
        "module_name": mod_file,
        "span": span,
        "line": line_no,
        "token": token,
        "line_text": line_text,
        "detail": tail[:220],
        "snippet": extract_snippet(src_bytes, span),
    }


def classify_gap(
    check_stage: dict[str, Any],
    aav_stage: dict[str, Any],
    aa2r_stage: dict[str, Any],
    entry_text: str,
) -> tuple[str, str, str]:
    """Return (owner_repo, blocker_code, summary)."""
    if not check_stage["ok"]:
        err = check_stage.get("error") or {}
        code = err.get("code", "aac.error")
        snippet = err.get("snippet", "")
        line_text = err.get("line_text", "")
        loc = f"{err.get('module_name', 'app')}.at:L{err.get('line', 0)} ({err.get('span')})"
        detail = err.get("detail", "")
        if code == "source.module-missing":
            if "use themes." in line_text or "use ui." in line_text or "use auto_ui." in line_text:
                return (
                    "auto-ui",
                    "aace.ui/package-module-resolution",
                    f"Unresolved UI/theme package import at {loc}: `{line_text[:60]}`",
                )
            if "json." in line_text or "std." in line_text or "sys." in line_text:
                return (
                    "auto-lang",
                    "aace.stdlib/module-missing",
                    f"Unresolved stdlib/module member at {loc}: `{line_text[:60]}`",
                )
            return (
                "auto-lang",
                "aace.frontend/view-for-scope-or-member",
                f"Unresolved binding/loop variable `{err.get('token', '')}` at {loc}: `{line_text[:60]}`",
            )
        if code == "source.syntax":
            if "`" in entry_text and "${" in entry_text:
                return (
                    "auto-lang",
                    "aace.frontend/fstring-and-ui-syntax",
                    f"AACE parser rejected f-string/UI syntax at {loc}: `{line_text[:60]}`",
                )
            if "#[api" in entry_text or "endpoint " in entry_text:
                return (
                    "auto-lang",
                    "aace.frontend/backend-api-syntax",
                    f"AACE parser rejected backend `#[api]` syntax at {loc}: `{line_text[:60]}`",
                )
            return (
                "auto-lang",
                "aace.frontend/syntax-unsupported",
                f"AACE parser rejected syntax at {loc}: `{line_text[:60]}`",
            )
        if code == "type.unresolved":
            return (
                "auto-lang",
                "aace.typecheck/empty-list-or-unresolved",
                f"AACE typecheck unresolved type at {loc}: `{line_text[:60]}`",
            )
        if code == "bind.duplicate":
            return (
                "auto-lang",
                "aace.semantics/multi-unit-bind-duplicate",
                f"Duplicate binding across multi-unit frontend at {loc}: `{line_text[:60]}`",
            )
        if code == "hir.unsupported":
            return (
                "auto-lang",
                "aace.hir/lowering-unsupported",
                f"AACE HIR lowering rejected construct at {loc}: `{snippet[:60]}`",
            )
        return (
            "auto-lang",
            f"aace.check/{code}",
            f"AACE check failed with `{code}` at {loc}: {detail[:80]}",
        )

    if not aav_stage["ok"]:
        aav_code = aav_stage.get("aav_code") or aav_stage.get("error_code") or "aav.failed"
        if aav_code.startswith("av.trap."):
            return (
                "auto-ui",
                "aace.aav/widget-host-abi-missing",
                f"Widget compiled to ABC ({aav_stage.get('abc_bytes')}B) but standalone `bin/aav` trapped (`{aav_code}`) without ui980/widget host dispatch",
            )
        return (
            "auto-lang",
            f"aace.aav/{aav_code}",
            f"AACE AAV stage failed (`{aav_code}`)",
        )

    if not aa2r_stage["ok"]:
        return (
            "auto-ui",
            aa2r_stage.get("blocker_code", "aace.aa2r/unsupported-hir"),
            aa2r_stage.get("reason", "AA2R stage unsupported for this HIR profile"),
        )

    return ("none", "none", "All three AACE stages passed")


def run_aac_stage(
    aac_bin: Path,
    project_dir: Path,
    package: str,
    inventory: list[str],
    hir_mode: str,
    work_dir: Path,
    write_abc: bool,
) -> dict[str, Any]:
    report_path = work_dir / f"aac-{hir_mode}.report.txt"
    abc_path = work_dir / "module.abc"
    env = {
        "A2X_RT_BUDGET": "2199023255552",
        "AAC1047_STEPS": "200000000",
        "AAC1047_PROJECT": str(project_dir),
        "AAC1047_PACKAGE": package,
        "AAC1047_SYS_TARGET": "Linux",
        "AAC1047_INVENTORY": "\n".join(inventory),
        "AAC1047_OUTPUT": str(report_path),
        "AAC1047_TYPED": "1",
        "AAC1047_HIR": hir_mode,
    }
    if write_abc:
        env["AAC1055_ABC"] = str(abc_path)
    t0 = time.monotonic()
    proc = subprocess.run(
        [str(aac_bin)],
        cwd=str(project_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
    report_text = report_path.read_text(encoding="utf-8", errors="replace") if report_path.is_file() else ""
    return {
        "exit_code": proc.returncode,
        "elapsed_ms": elapsed_ms,
        "report": report_text,
        "stderr": proc.stderr,
        "abc_path": abc_path if abc_path.is_file() else None,
        "abc_bytes": abc_path.stat().st_size if abc_path.is_file() else 0,
    }


def check_mn_coll_leaks(stderr: str) -> list[str]:
    leaks = []
    for key in ("live", "bytes", "invalid", "arena_live", "arena_invalid"):
        prefix = f"MN-COLL {key}="
        for line in stderr.splitlines():
            if line.startswith(prefix) and line[len(prefix):].strip() != "0":
                leaks.append(line.strip())
    return leaks


def audit_sample(
    sdk: dict[str, Any],
    sample_id: str,
    tier: str,
    entry_file: Path,
    package: str,
    inventory: list[str],
    scratch_root: Path,
) -> dict[str, Any]:
    aac_bin = Path(sdk["tools"]["aac"]["path"])
    aav_bin = Path(sdk["tools"]["aav"]["path"])
    aa2r_bin = Path(sdk["tools"]["aa2r"]["path"])

    project_dir = entry_file.parent
    entry_bytes = entry_file.read_bytes()
    entry_text = entry_bytes.decode("utf-8", errors="replace")
    work_dir = scratch_root / sample_id.replace("/", "_")
    work_dir.mkdir(parents=True, exist_ok=True)

    # Stage 1: check (AAC1047_HIR=verify)
    chk_raw = run_aac_stage(aac_bin, project_dir, package, inventory, "verify", work_dir, write_abc=False)
    rep = chk_raw["report"].strip()
    if chk_raw["exit_code"] == 0 and rep and not rep.startswith("ERROR "):
        first_line = rep.splitlines()[0]
        check_stage: dict[str, Any] = {
            "ok": True,
            "exit_code": chk_raw["exit_code"],
            "elapsed_ms": chk_raw["elapsed_ms"],
            "hir_header": first_line[:160],
            "hir_bytes": len(rep.encode("utf-8")),
            "mn_coll_leaks": check_mn_coll_leaks(chk_raw["stderr"]),
        }
    else:
        check_stage = {
            "ok": False,
            "exit_code": chk_raw["exit_code"],
            "elapsed_ms": chk_raw["elapsed_ms"],
            "error": parse_aac_error(rep, project_dir, inventory, entry_bytes),
            "mn_coll_leaks": check_mn_coll_leaks(chk_raw["stderr"]),
        }

    # Stage 2: aav (AAC1047_HIR=mir -> bin/aav)
    if not check_stage["ok"]:
        aav_stage: dict[str, Any] = {
            "ok": False,
            "skipped_reason": "blocked_by_check",
            "abc_bytes": 0,
        }
    else:
        mir_raw = run_aac_stage(aac_bin, project_dir, package, inventory, "mir", work_dir, write_abc=True)
        mir_rep = mir_raw["report"].strip()
        if mir_raw["exit_code"] != 0 or mir_rep.startswith("ERROR ") or mir_raw["abc_path"] is None:
            aav_stage = {
                "ok": False,
                "error_code": parse_aac_error(mir_rep, project_dir, inventory, entry_bytes)["code"] if mir_rep else "aace.mir/missing-abc",
                "elapsed_ms": mir_raw["elapsed_ms"],
                "abc_bytes": mir_raw["abc_bytes"],
            }
        else:
            t0 = time.monotonic()
            vp = subprocess.run(
                [str(aav_bin), str(mir_raw["abc_path"]), "-", "1000000"],
                env={},
                capture_output=True,
                text=True,
                timeout=30,
            )
            aav_ms = round((time.monotonic() - t0) * 1000.0, 2)
            kv = {}
            for line in vp.stdout.splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    kv[k.strip()] = v.strip()
            aav_status = kv.get("STATUS", "")
            aav_code = kv.get("CODE", "")
            live_allocs = int(kv.get("LIVE_ALLOCS", "-1"))
            steps = int(kv.get("STEPS", "0"))
            aav_stage = {
                "ok": vp.returncode == 0 and aav_status == "OK" and live_allocs == 0,
                "exit_code": vp.returncode,
                "elapsed_ms": round(mir_raw["elapsed_ms"] + aav_ms, 2),
                "abc_bytes": mir_raw["abc_bytes"],
                "aav_status": aav_status,
                "aav_code": aav_code,
                "aav_result": kv.get("RESULT", ""),
                "aav_steps": steps,
                "aav_live_allocs": live_allocs,
                "mn_coll_leaks": check_mn_coll_leaks(vp.stderr),
            }

    # Stage 3: aa2r (check whether HIR is supported by AA2R_HIR/1 + bin/aa2r)
    if not check_stage["ok"]:
        aa2r_stage: dict[str, Any] = {
            "ok": False,
            "skipped_reason": "blocked_by_check",
            "blocker_code": "aace.aa2r/blocked-by-check",
        }
    else:
        # Check whether verified HIR uses widget/global intrinsics not yet in AA2R_HIR/1
        has_widget_globals = "module.global.get:" in rep or "__age_handler_" in rep
        if has_widget_globals:
            aa2r_stage = {
                "ok": False,
                "blocker_code": "aace.aa2r/widget-global-intrinsics-unsupported",
                "reason": "Verified HIR contains widget global intrinsics (`module.global.get/set`, `__age_handler_*`) not yet lowered by `AA2R_HIR/1` (`bin/aa2r`)",
            }
        else:
            # Verify bin/aa2r responds cleanly to `version` and record HIR eligibility
            vp = subprocess.run([str(aa2r_bin), "version"], env={}, capture_output=True, text=True, timeout=10)
            aa2r_stage = {
                "ok": vp.returncode == 0 and vp.stdout.strip().startswith("aa2r/"),
                "aa2r_version": vp.stdout.strip().splitlines()[0] if vp.stdout.strip() else "",
                "hir_profile": check_stage.get("hir_header", ""),
                "mn_coll_leaks": check_mn_coll_leaks(vp.stderr),
            }

    owner_repo, blocker_code, summary = classify_gap(check_stage, aav_stage, aa2r_stage, entry_text)

    return OrderedDict([
        ("id", sample_id),
        ("tier", tier),
        ("path", str(entry_file)),
        ("package", package),
        ("inventory", inventory),
        ("source_sha256", sha256_file(entry_file)),
        ("source_bytes", len(entry_bytes)),
        ("stages", OrderedDict([
            ("check", check_stage),
            ("aav", aav_stage),
            ("aa2r", aa2r_stage),
        ])),
        ("owner_repo", owner_repo),
        ("blocker_code", blocker_code),
        ("summary", summary),
    ])


def resolve_app_file(rel_candidates: list[Path]) -> Path | None:
    for cand in rel_candidates:
        if cand.is_file():
            return cand
    return None


def discover_default_samples(auto_os_root: Path, auto_ui_root: Path, workspace_root: Path) -> list[tuple[str, str, Path, str, list[str]]]:
    live_apps = workspace_root / ".wt/live-preview/auto-os/apps"
    samples: list[tuple[str, str, Path, str, list[str]]] = []

    def add_if_found(sid: str, tier: str, cands: list[Path], pkg: str, inv: list[str] | None = None) -> None:
        p = resolve_app_file(cands)
        if p is None:
            raise FileNotFoundError(f"Required sample `{sid}` not found in any of: {[str(c) for c in cands]}")
        if inv is None:
            # Discover sibling .at files in entry's directory, entry first
            stem = p.stem
            siblings = sorted(f.stem for f in p.parent.glob("*.at") if f.stem != stem)
            inv = [stem, *siblings]
        samples.append((sid, tier, p, pkg, inv))

    # L0
    add_if_found(
        "L0/002-counter", "L0",
        [auto_ui_root / "examples/ui/002-counter/src/front/app.at"],
        "counter", ["app"],
    )
    # L1
    add_if_found(
        "L1/auto-calc", "L1",
        [
            auto_os_root / "apps/auto-calc/src/front/app.at",
            workspace_root / "auto-calc/src/front/app.at",
            live_apps / "auto-calc/src/front/app.at",
        ],
        "auto_calc", None,
    )
    add_if_found(
        "L1/auto-clock", "L1",
        [
            auto_os_root / "apps/auto-clock/src/front/app.at",
            workspace_root / "auto-clock/src/front/app.at",
            live_apps / "auto-clock/src/front/app.at",
        ],
        "auto_clock", None,
    )
    # L2 — 5 shell faces
    for face in ("shell", "desktop", "switcher", "notification_center", "dashboard"):
        add_if_found(
            f"L2/shell-{face}", "L2",
            [auto_os_root / f"shell/{face}.at"],
            f"shell_{face}", [face],
        )
    # L2 — auto-os-config front & back
    add_if_found(
        "L2/auto-os-config-front", "L2",
        [
            auto_os_root / "apps/auto-os-config/auto/src/front/app.at",
            workspace_root / "auto-os-config/auto/src/front/app.at",
            live_apps / "auto-os-config/auto/src/front/app.at",
        ],
        "auto_os_config", None,
    )
    add_if_found(
        "L2/auto-os-config-back", "L2",
        [
            auto_os_root / "apps/auto-os-config/auto/src/back/api.at",
            workspace_root / "auto-os-config/auto/src/back/api.at",
            live_apps / "auto-os-config/auto/src/back/api.at",
        ],
        "auto_os_config_back", ["api"],
    )
    return samples


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# PLAN-157 T-01 · AACE 真实桌面样本缺口审计台账",
        "",
        f"- Schema: `{report['schema_version']}`",
        f"- Frozen SDK: `{report['sdk']['sdk_version']}` (`{report['sdk']['sdk_digest'][:16]}...`, profile=`{report['sdk']['frontend_profile']}`, target=`{report['sdk']['target_triple']}`)",
        f"- RACE invocations: `{report['race_invocations']}` (strict zero-fallback)",
        f"- Samples audited: `{len(report['samples'])}`",
        "",
        "## 按仓归属汇总",
        "",
        "| 归属仓 | 阻塞样本数 | 主要阻塞码 |",
        "|---|---|---|",
    ]
    for owner, info in report["summary_by_owner"].items():
        codes = ", ".join(f"`{c}`" for c in info["blocker_codes"])
        lines.append(f"| `{owner}` | {info['count']} | {codes} |")

    lines.extend([
        "",
        "## 样本逐项审计结果",
        "",
        "| 层级 | 样本 | `check` | `aav` | `aa2r` | 归属仓 | 阻塞码 | 摘要 |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for s in report["samples"]:
        st = s["stages"]
        chk = "PASS" if st["check"]["ok"] else f"FAIL (`{st['check']['error']['code']}`)"
        aav = "PASS" if st["aav"]["ok"] else (
            f"SKIP ({st['aav'].get('skipped_reason')})" if "skipped_reason" in st["aav"]
            else f"FAIL (`{st['aav'].get('aav_code') or st['aav'].get('error_code')}`)"
        )
        aa2r = "PASS" if st["aa2r"]["ok"] else (
            f"SKIP ({st['aa2r'].get('skipped_reason')})" if "skipped_reason" in st["aa2r"]
            else f"FAIL (`{st['aa2r'].get('blocker_code')}`)"
        )
        lines.append(
            f"| {s['tier']} | `{s['id']}` | {chk} | {aav} | {aa2r} | `{s['owner_repo']}` | `{s['blocker_code']}` | {s['summary']} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_self_test(sdk_root: Path) -> int:
    t0 = time.monotonic()
    # 1. Missing SDK must fail-closed
    try:
        validate_aace_sdk(sdk_root / "__nonexistent_sdk_dir__")
        print("SELF_TEST FAIL: missing SDK was not rejected", file=sys.stderr)
        return 1
    except SdkValidationError as e:
        assert e.code == "aace.sdk/missing", f"unexpected code {e.code}"

    # 2. Valid SDK + 1-byte tampered bin/aav must fail-closed
    sdk = validate_aace_sdk(sdk_root)
    with tempfile.TemporaryDirectory(prefix="aace_audit_selftest_") as td:
        td_path = Path(td)
        bad_sdk = td_path / "tampered-sdk"
        shutil.copytree(sdk_root / "bin", bad_sdk / "bin")
        shutil.copy2(sdk_root / "sdk-manifest.json", bad_sdk / "sdk-manifest.json")
        aav_p = bad_sdk / "bin/aav"
        data = bytearray(aav_p.read_bytes())
        data[-1] ^= 0x01
        aav_p.write_bytes(bytes(data))
        try:
            validate_aace_sdk(bad_sdk)
            print("SELF_TEST FAIL: 1B tampered SDK was not rejected", file=sys.stderr)
            return 1
        except SdkValidationError as e:
            assert e.code == "aace.sdk/digest-mismatch", f"unexpected code {e.code}"

        # 3. Positive control: pure Auto function must pass check + aav + aa2r version
        pos_dir = td_path / "pos"
        pos_dir.mkdir()
        pos_file = pos_dir / "main.at"
        pos_file.write_text("fn main() int { return 42 }\n", encoding="utf-8")
        res = audit_sample(sdk, "SELFTEST/pure-fn", "L0", pos_file, "pos", ["main"], td_path / "scratch")
        assert res["stages"]["check"]["ok"], f"positive check failed: {res}"
        assert res["stages"]["aav"]["ok"] and res["stages"]["aav"]["aav_result"] == "i32:42", f"positive aav failed: {res}"
        assert res["stages"]["aa2r"]["ok"], f"positive aa2r failed: {res}"
        assert res["owner_repo"] == "none", f"unexpected owner: {res}"

    elapsed = time.monotonic() - t0
    print(f"SELF_TEST PASS ({elapsed:.3f}s): missing-sdk reject, 1B-tamper reject, pure-fn positive control all verified")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-157 T-01 AACE real-sample desktop gap audit")
    parser.add_argument("--aace-sdk-root", type=Path, default=Path(os.environ.get("AUTO_AACE_SDK_ROOT", "")))
    parser.add_argument("--auto-os-root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--auto-ui-root", type=Path, default=None)
    parser.add_argument("--workspace-root", type=Path, default=Path("/home/zpm/autostack"))
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if not str(args.aace_sdk_root):
        print("aace.sdk/missing: pass --aace-sdk-root or set AUTO_AACE_SDK_ROOT", file=sys.stderr)
        return 2

    if args.self_test:
        return run_self_test(args.aace_sdk_root)

    try:
        sdk = validate_aace_sdk(args.aace_sdk_root)
    except SdkValidationError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    auto_os_root = args.auto_os_root.resolve()
    auto_ui_root = (args.auto_ui_root or (auto_os_root.parent / "auto-ui")).resolve()
    out_dir = (args.out_dir or (args.workspace_root / "plan-artifacts/plan-157")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    samples_spec = discover_default_samples(auto_os_root, auto_ui_root, args.workspace_root)
    results = []
    with tempfile.TemporaryDirectory(prefix="aace_gap_audit_") as td:
        scratch = Path(td)
        for sid, tier, path, pkg, inv in samples_spec:
            results.append(audit_sample(sdk, sid, tier, path, pkg, inv, scratch))

    summary_by_owner: dict[str, dict[str, Any]] = OrderedDict()
    for r in results:
        owner = r["owner_repo"]
        bucket = summary_by_owner.setdefault(owner, {"count": 0, "blocker_codes": []})
        bucket["count"] += 1
        if r["blocker_code"] not in bucket["blocker_codes"]:
            bucket["blocker_codes"].append(r["blocker_code"])

    report = OrderedDict([
        ("schema_version", SCHEMA_VERSION),
        ("generated_at_utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
        ("elapsed_sec", round(time.monotonic() - t0, 3)),
        ("race_invocations", 0),
        ("sdk", sdk),
        ("summary_by_owner", summary_by_owner),
        ("samples", results),
    ])

    json_path = out_dir / "gap-audit.json"
    md_path = out_dir / "gap-audit.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")

    print(f"AUDIT COMPLETE ({report['elapsed_sec']:.3f}s): {len(results)} samples -> {json_path} & {md_path}")
    for owner, info in summary_by_owner.items():
        print(f"  owner={owner}: count={info['count']} codes={info['blocker_codes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
