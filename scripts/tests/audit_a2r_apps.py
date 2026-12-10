#!/usr/bin/env python3
"""Cold-cache A2R startup audit for the composed Windows desktop applications."""

import argparse
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ace_candidate import verify_candidate

OS_ROOT = Path(__file__).resolve().parents[2]
HOST_INPUTS = ("Cargo.toml", "Cargo.lock", "host/desktop", "apps.manifest")
RUNTIME = {
    "AUTO_UI_ENGINE": "a2r",
    "AUTO_UI_BACK_TOPOLOGY": "merged",
    "AUTO_UI_INSTANCES": "1",
    "AUTO_UI_HOLD_MS": "2000",
    "AUTO_UI_MIN_FRAMES": "1",
    "AUTO_UI_TICK_INTERVAL_MS": "10",
}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_report(path: Path, report: dict) -> None:
    staging = path.with_suffix(".tmp")
    staging.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    staging.replace(path)


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], encoding="utf-8").strip()


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_host_inputs(base: str) -> None:
    if git(OS_ROOT, "diff", "--name-only", base, "--", *HOST_INPUTS):
        raise ValueError(f"host inputs differ from the candidate source commit {base}")


def verify_repos(pins: dict, host_commit: str) -> dict:
    verify_host_inputs(host_commit)
    for name, commit in pins.items():
        root = OS_ROOT.parent / name
        if git(root, "rev-parse", "HEAD") != commit or git(
            root, "status", "--porcelain", "--untracked-files=no"
        ):
            raise ValueError(f"{name}: expected clean checkout of {commit}")
    return {"auto-os": host_commit, **pins}


def app_inputs(apps: list[dict], app_pins: dict, host_commit: str) -> list[dict]:
    inputs = []
    if {app["id"] for app in apps} != app_pins.keys():
        raise ValueError("app pin IDs differ from the active ACE manifest entries")
    for app in apps:
        app_id, repo = app["id"], app["repo"]
        pin = app_pins[app_id]
        root = (OS_ROOT / repo).resolve()
        git_root = Path(git(root, "rev-parse", "--show-toplevel")).resolve()
        if git_root == OS_ROOT:
            if not repo.startswith("apps/") or git(
                root, "diff", "--name-only", pin, "--", "."
            ):
                raise ValueError(f"{app_id}: app files differ from {pin}")
        elif git(root, "rev-parse", "HEAD") != pin or git(
            root, "status", "--porcelain", "--untracked-files=normal"
        ):
            raise ValueError(f"{app_id}: expected clean checkout of {pin}")
        if repo.startswith("apps/") and git_root != OS_ROOT:
            mount = git_root.relative_to(OS_ROOT).as_posix()
            gitlink = git(OS_ROOT, "ls-tree", host_commit, "--", mount)
            if not gitlink.startswith(f"160000 commit {pin}\t"):
                raise ValueError(f"{app_id}: expected {pin} at gitlink {mount}")
        entry = resolve_entry(root)
        inputs.append({
            "id": app_id,
            "repo": repo,
            "commit": pin,
            "app_root": str(root),
            "entry": str(entry) if entry else None,
            "entry_sha256": digest(entry) if entry else None,
        })
    return inputs


def resolve_entry(root: Path) -> Path | None:
    standard = root / "src/front/app.at"
    if standard.is_file():
        return standard
    pac = root / "pac.at"
    if pac.is_file():
        match = re.search(r"^\s*entry:\s*([^\r\n]+)", pac.read_text(encoding="utf-8-sig"), re.M)
        if match:
            entry = root / match[1].strip().strip("'\"")
            if entry.is_file():
                return entry
    return next(iter(sorted((root / "src/front").glob("*.at"))), None)


def app_env(directory: Path, bin_dir: Path, mpv: Path | None) -> dict:
    env = {
        key: value for key, value in os.environ.items()
        if not key.startswith(("ACE_NODE_DESKTOP_", "AUTO_UI_", "AUTO_VM_", "AUTO_OS_"))
        and not (key.startswith("AUTO_") and key.endswith("_DAEMON"))
        and key not in {"AUTO_BIN", "AUTO_MPV_LIB", "AUTO_PHOTO_ROOT", "AUTO_MEDIA_ROOT"}
    }
    for name in ("appdata", "localappdata", "temp", "media", "photos"):
        (directory / name).mkdir()
    env.update(RUNTIME)
    env.update({
        "AUTO_OS_ROOT": str(OS_ROOT),
        "AUTO_LANG_ROOT": str(OS_ROOT.parent / "auto-lang"),
        "AUTO_MAN_ROOT": str(OS_ROOT.parent / "auto-man"),
        "AUTO_UI_ROOT": str(OS_ROOT.parent / "auto-ui"),
        "AUTO_BIN": str(bin_dir / "auto.exe"),
        "AUTO_UI_TOOL_BIN": str(bin_dir / "auto-ui-tool.exe"),
        "ACE_NODE_DESKTOP_ROOT": str(directory / "cache"),
        "AUTO_UI_EVIDENCE_PATH": str(directory / "evidence.json"),
        "AUTO_VM_STORAGE_FILE": str(directory / "storage.json"),
        "AUTO_MEDIA_ROOT": str(directory / "media"),
        "AUTO_PHOTO_ROOT": str(directory / "photos"),
        "APPDATA": str(directory / "appdata"),
        "LOCALAPPDATA": str(directory / "localappdata"),
        "TEMP": str(directory / "temp"),
        "TMP": str(directory / "temp"),
    })
    if mpv:
        env["AUTO_MPV_LIB"] = str(mpv)
    return env


def classify(timed_out: bool, code: int | None, evidence: dict, stderr: str) -> tuple[str, str]:
    rust_errors = list(dict.fromkeys(re.findall(r"(?m)^error\[(E\d+)\]", stderr)))
    errors = evidence.get("errors")
    if timed_out:
        return "timeout", "startup budget elapsed"
    if code == 0 and evidence.get("engine") == "a2r" and (evidence.get("frames_rendered") or 0) > 0 and not errors:
        return "pass", ""
    fatal = next((line for line in stderr.splitlines() if "VM_SESSION_FATAL:" in line), "")
    if "ACE/AV backend" in fatal:
        diag = re.search(r'code: "([^"]+)", message: "([^"]+)"', fatal)
        return "ace/av-backend", " | ".join(diag.groups()) if diag else fatal
    if rust_errors:
        diag = next(line for line in stderr.splitlines() if re.match(r"^error\[E\d+\]", line))
        return "rustc", f"{', '.join(rust_errors)} | {diag}"
    if "source." in fatal and "a2r.module:" not in fatal:
        return "source", fatal
    if "a2r.module" in fatal:
        return "a2r", fatal
    return "session", fatal or str(errors or "missing a2r first-frame evidence")


def run_app(app: dict, output: Path, bin_dir: Path, timeout: float, mpv: Path | None, script: str | None) -> dict:
    directory = output / app["id"]
    directory.mkdir()
    started = time.monotonic()
    wall_started = time.time()
    if not app["entry"]:
        return {**app, "status": "input", "diagnostic": "missing frontend entry", "elapsed_s": 0}
    env = app_env(directory, bin_dir, mpv)
    if script:
        env["AUTO_UI_SCRIPT"] = script
    command = [str(bin_dir / "auto-ui-tool.exe"), "--internal-vm-exec-ace", app["entry"]]
    evidence = {}
    timed_out = False
    returncode = None
    launch_error = None
    stdout_path, stderr_path = directory / "stdout.log", directory / "stderr.log"
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        try:
            with subprocess.Popen(
                command, cwd=app["app_root"], env=env, stdin=subprocess.DEVNULL,
                stdout=stdout, stderr=stderr,
            ) as process:
                try:
                    returncode = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    subprocess.run(
                        ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                    )
                    if process.poll() is None:
                        process.kill()
                    process.wait()
        except OSError as exc:
            launch_error = str(exc)
    evidence_path = directory / "evidence.json"
    if evidence_path.is_file():
        try:
            evidence = read_json(evidence_path)
            if not isinstance(evidence, dict):
                raise ValueError("expected an object")
        except (OSError, ValueError) as exc:
            evidence = {"errors": [f"invalid evidence: {exc}"]}
    stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
    status, diagnostic = classify(timed_out, returncode, evidence, stderr)
    modules = {}
    for path in sorted((directory / "cache" / "a2rmod").rglob("*.a2rmod.*")):
        if path.is_file():
            info = path.stat()
            modules[path.relative_to(directory).as_posix()] = {
                "bytes": info.st_size, "written_s": round(info.st_mtime - wall_started, 3),
            }
    return {
        **app, "command": command, "status": status, "diagnostic": launch_error or diagnostic,
        "elapsed_s": round(time.monotonic() - started, 3), "returncode": returncode,
        "engine": evidence.get("engine"), "frames": evidence.get("frames_rendered"),
        "errors": evidence.get("errors"), "modules": modules,
        "stdout": str(stdout_path), "stderr": str(stderr_path),
        "evidence": str(evidence_path) if evidence_path.is_file() else None,
        "evidence_written_s": round(evidence_path.stat().st_mtime - wall_started, 3)
        if evidence_path.is_file() else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--repo-pins", type=Path, required=True)
    parser.add_argument("--app-pins", type=Path, required=True)
    parser.add_argument("--host-commit", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=240)
    parser.add_argument("--mpv", type=Path)
    parser.add_argument("--only", action="append", metavar="ID")
    parser.add_argument("--script", help="AUTO_UI_SCRIPT for a single --only app")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0 or os.name != "nt":
        parser.error("Windows and a positive per-app timeout are required")
    if args.script and len(args.only or []) != 1:
        parser.error("--script requires one --only app")
    started = time.monotonic()
    bin_dir = args.candidate_dir.resolve()
    digests = verify_candidate(bin_dir)
    repos = verify_repos(read_json(args.repo_pins), args.host_commit)
    manifest_path = OS_ROOT / "apps.manifest"
    apps = [
        app for app in read_json(manifest_path)["apps"]
        if app.get("status") == "active" and app.get("launch") == "ace"
    ]
    pins = {app["id"]: app["commit"] for app in read_json(args.app_pins)}
    all_inputs = app_inputs(apps, pins, args.host_commit)
    inputs = all_inputs
    if args.only:
        requested = set(args.only)
        if not requested <= pins.keys():
            parser.error(f"unknown app IDs: {', '.join(sorted(requested - pins.keys()))}")
        inputs = [item for item in inputs if item["id"] in requested]
    output = args.output_dir.resolve()
    output.mkdir(parents=True)
    mpv = args.mpv.resolve(strict=True) if args.mpv else None
    report = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "system": platform.platform(), "python": platform.python_version(),
        "rustc": subprocess.check_output(["rustc", "-vV"], text=True).strip(),
        "candidate_dir": str(bin_dir), "sha256": digests,
        "repos": repos, "apps_manifest_sha256": digest(manifest_path),
        "app_inputs": inputs, "runtime": RUNTIME, "cache": "cold per application",
        "timeout_s": args.timeout,
        "script": args.script,
        "mpv": {"path": str(mpv), "sha256": digest(mpv)} if mpv else None,
        "launch_scope": "child session, merged checked backend, first frame",
        "prepare_s": round(time.monotonic() - started, 3),
        "records": [],
    }
    for index, app in enumerate(inputs, 1):
        print(f"[{index:02}/{len(inputs):02}] {app['id']} starting", flush=True)
        record = run_app(app, output, bin_dir, args.timeout, mpv, args.script)
        report["records"].append(record)
        remaining = len(inputs) - index
        report["remaining"] = remaining
        report["counts"] = dict(Counter(item["status"] for item in report["records"]))
        report["elapsed_s"] = round(time.monotonic() - started, 3)
        write_report(output / "report.json", report)
        print(
            f"[{index:02}/{len(inputs):02}] {record['id']} {record['status']} "
            f"{record['elapsed_s']:.3f}s {record['diagnostic'][:180]}",
            flush=True,
        )
    verify_repos(read_json(args.repo_pins), args.host_commit)
    if app_inputs(apps, pins, args.host_commit) != all_inputs:
        raise ValueError("app inputs changed during audit")
    if verify_candidate(bin_dir) != digests:
        raise ValueError("candidate changed during audit")
    report["input_readback"] = "verified"
    report["elapsed_s"] = round(time.monotonic() - started, 3)
    write_report(output / "report.json", report)
    return 0 if all(item["status"] == "pass" for item in report["records"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
