#!/usr/bin/env python3
"""
PLAN-131 (ACS-02) End-to-End Verification: Multi-Dependency Service Discovery,
Real Cold-Start Single-Instance Coordination, Optional Degradation & Guardrails.

Usage:
  python3 scripts/tests/verify_acs_discovery_multidep.py --case all
  python3 scripts/tests/verify_acs_discovery_multidep.py --case cold_start_samples

Environment:
  AUTO_OS_DESKTOP_BIN: Optional explicit path to compiled `ui-desktop` binary.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import textwrap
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
    candidates = [
        REPO_ROOT / "target" / "debug" / "ui-desktop",
        REPO_ROOT / "target" / "release" / "ui-desktop",
        REPO_ROOT / "target" / "debug" / "ui-desktop.exe",
        REPO_ROOT / "target" / "release" / "ui-desktop.exe",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "ui-desktop binary not found; set AUTO_OS_DESKTOP_BIN or build os-desktop first"
    )


def allocate_free_ports(count: int) -> list[int]:
    sockets: list[socket.socket] = []
    ports: list[int] = []
    try:
        for _ in range(count):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", 0))
            ports.append(s.getsockname()[1])
            sockets.append(s)
    finally:
        for s in sockets:
            s.close()
    return ports


def sha256_fp(secret: str) -> str:
    return "sha256:" + hashlib.sha256(secret.encode("utf-8")).hexdigest()[:12]


def write_stub_daemon(
    script_path: Path,
    interface: str,
    env_port: str,
    counter_path: Path,
    startup_delay_ms: int = 0,
    health_status: str = "ok",
) -> Path:
    code = textwrap.dedent(
        f"""\
        #!/usr/bin/env python3
        import json
        import os
        import signal
        import sys
        import threading
        import time
        from http.server import BaseHTTPRequestHandler, HTTPServer

        PORT = int(os.environ.get({env_port!r}, "0"))
        IFACE = {interface!r}
        STATUS = {health_status!r}
        COUNTER = {str(counter_path)!r}
        DELAY_MS = {startup_delay_ms}

        # Record exact OS process spawn count atomically
        fd = os.open(COUNTER, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o644)
        try:
            os.write(fd, f"{{os.getpid()}}\\n".encode("ascii"))
        finally:
            os.close(fd)

        if DELAY_MS > 0:
            time.sleep(DELAY_MS / 1000.0)

        class ReusableHTTPServer(HTTPServer):
            allow_reuse_address = True

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/api/health":
                    body = json.dumps({{
                        "status": STATUS,
                        "interface": IFACE,
                        "pid": os.getpid(),
                    }}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, fmt, *args):
                pass

        srv = ReusableHTTPServer(("127.0.0.1", PORT), Handler)

        def _stop(*_args):
            os._exit(0)

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        # Safety watchdog so no stub process can outlive test harness
        threading.Timer(30.0, _stop).start()
        srv.serve_forever(poll_interval=0.05)
        """
    )
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(code, encoding="utf-8")
    script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return script_path


def write_policy(path: Path, entries: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"entries": entries}, indent=2), encoding="utf-8")
    return path


def kill_pid_safely(pid: int) -> None:
    if pid <= 1:
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        return
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.02)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def read_counter_pids(counter_path: Path) -> list[int]:
    if not counter_path.is_file():
        return []
    out: list[int] = []
    for line in counter_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.isdigit():
            out.append(int(s))
    return out


class HarnessEnv:
    def __init__(self, name: str) -> None:
        self.root = Path(tempfile.mkdtemp(prefix=f"autoos-acs02-{name}-"))
        self.scope_dir = self.root / "scopes"
        self.scope_dir.mkdir(parents=True, exist_ok=True)
        self.counters: list[Path] = []
        self.extra_procs: list[subprocess.Popen[Any]] = []

    def counter_file(self, label: str) -> Path:
        p = self.root / f"spawn-{label}.log"
        self.counters.append(p)
        return p

    def cleanup(self) -> None:
        for proc in self.extra_procs:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        pids: set[int] = set()
        for c in self.counters:
            pids.update(read_counter_pids(c))
        for m in self.scope_dir.glob("port-*.instance.json"):
            try:
                doc = json.loads(m.read_text(encoding="utf-8"))
                if isinstance(doc.get("pid"), int):
                    pids.add(doc["pid"])
            except Exception:
                pass
        for pid in pids:
            kill_pid_safely(pid)
        try:
            import shutil

            shutil.rmtree(self.root, ignore_errors=True)
        except Exception:
            pass


def run_resolve(
    desktop_bin: Path,
    manifest_path: Path,
    scope_dir: Path,
    app_id: str,
    legacy_daemon: str | None = None,
    user: str = "spark-tester",
) -> tuple[dict[str, Any], str]:
    cmd = [
        str(desktop_bin),
        "--acs-discovery-resolve",
        "--manifest",
        str(manifest_path),
        "--scope-dir",
        str(scope_dir),
        "--app",
        app_id,
        "--user",
        user,
    ]
    if legacy_daemon:
        cmd.extend(["--legacy-daemon", legacy_daemon])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0)
    if proc.returncode != 0:
        raise AssertionError(
            f"ui-desktop resolve failed (rc={proc.returncode}): stderr={proc.stderr!r} stdout={proc.stdout!r}"
        )
    return json.loads(proc.stdout), proc.stdout


def build_sample_manifest(
    env: HarnessEnv,
    ports: dict[str, int],
    bins: dict[str, Path],
    policies: dict[str, Path],
) -> Path:
    manifest = {
        "apps": [
            {
                "id": "013-todo",
                "repo": "apps/auto-todo",
                "daemon": {
                    "port": ports["013-todo"],
                    "bin": str(bins["013-todo"]),
                    "env_port": "AUTO_HTTP_PORT",
                    "health_interface": "work-items.fpack/1",
                    "strict_identity": True,
                    "ready_timeout_ms": 4000,
                    "data_root": str(env.root / "data" / "todo"),
                    "host": {
                        "consumer_credentials": {
                            "015-notes": {
                                "env": "WORK_ITEMS_FP_CRED",
                                "path": str(policies["013-todo"]),
                                "principal": "auto-notes",
                                "field": "cred",
                            },
                            "016-calendar": {
                                "env": "WORK_ITEMS_FP_CRED",
                                "path": str(policies["013-todo"]),
                                "principal": "auto-calendar",
                                "field": "cred",
                            },
                        }
                    },
                },
            },
            {
                "id": "015-notes",
                "repo": "apps/auto-notes",
                "daemon": {
                    "port": ports["015-notes"],
                    "bin": str(bins["015-notes"]),
                    "env_port": "AUTO_HTTP_PORT",
                    "health_interface": "notes.fpack/1",
                    "strict_identity": True,
                    "ready_timeout_ms": 4000,
                    "data_root": str(env.root / "data" / "notes"),
                    "host": {
                        "credential": {
                            "env": "NOTES_FP_CRED",
                            "path": str(policies["015-notes"]),
                            "principal": "fp-reader",
                            "field": "cred",
                        }
                    },
                },
                "daemon_deps": [
                    {"daemon": "015-notes", "required": True},
                    {"daemon": "013-todo", "required": False},
                ],
            },
            {
                "id": "016-calendar",
                "repo": "apps/auto-calendar",
                "daemon_deps": [{"daemon": "013-todo", "required": False}],
            },
            {
                "id": "018-book-reader",
                "repo": "apps/auto-reader",
                "daemon_deps": [
                    {"daemon": "015-notes", "required": False},
                    {"daemon": "auto-lookup", "required": False},
                ],
            },
            {
                "id": "auto-lookup",
                "repo": "../auto-lookup",
                "daemon": {
                    "port": ports["auto-lookup"],
                    "bin": str(bins["auto-lookup"]),
                    "env_port": "AUTO_HTTP_PORT",
                    "health_interface": "quick-lookup.fpack/1",
                    "strict_identity": True,
                    "ready_timeout_ms": 4000,
                    "instance_key": "quick-lookup:default",
                    "data_root": str(env.root / "data" / "lookup"),
                    "host": {
                        "consumer_credentials": {
                            "018-book-reader": {
                                "env": "AUTO_LOOKUP_FP_CRED",
                                "path": str(policies["auto-lookup"]),
                                "principal": "auto-reader",
                                "field": "cred",
                            }
                        }
                    },
                },
            },
            {
                "id": "rogue-consumer",
                "daemon_deps": [{"daemon": "013-todo", "required": True}],
            },
            {
                "id": "strict-todo-req",
                "daemon_deps": [{"daemon": "013-todo", "required": True}],
            },
            {
                "id": "strict-lookup-req",
                "daemon_deps": [{"daemon": "auto-lookup", "required": True}],
            },
        ]
    }
    # Add strict-todo-req & strict-lookup-req consumer grants so V-04 tests wrong_interface/scope/unmanaged cleanly
    manifest["apps"][0]["daemon"]["host"]["consumer_credentials"]["strict-todo-req"] = {
        "env": "WORK_ITEMS_FP_CRED",
        "path": str(policies["013-todo"]),
        "principal": "auto-notes",
        "field": "cred",
    }
    manifest["apps"][4]["daemon"]["host"]["consumer_credentials"]["strict-lookup-req"] = {
        "env": "AUTO_LOOKUP_FP_CRED",
        "path": str(policies["auto-lookup"]),
        "principal": "auto-reader",
        "field": "cred",
    }
    p = env.root / "apps.manifest"
    p.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# V-01: Sequential Real Cold Start of Notes, Calendar & Reader (Zero Pre-Start)
# ---------------------------------------------------------------------------
def case_cold_start_samples(desktop_bin: Path) -> None:
    env = HarnessEnv("v01")
    try:
        p_todo, p_notes, p_lookup = allocate_free_ports(3)
        ports = {"013-todo": p_todo, "015-notes": p_notes, "auto-lookup": p_lookup}
        c_todo = env.counter_file("todo")
        c_notes = env.counter_file("notes")
        c_lookup = env.counter_file("lookup")
        bins = {
            "013-todo": write_stub_daemon(env.root / "bin/todo-svc", "work-items.fpack/1", "AUTO_HTTP_PORT", c_todo),
            "015-notes": write_stub_daemon(env.root / "bin/notes-svc", "notes.fpack/1", "AUTO_HTTP_PORT", c_notes),
            "auto-lookup": write_stub_daemon(env.root / "bin/lookup-svc", "quick-lookup.fpack/1", "AUTO_HTTP_PORT", c_lookup),
        }
        cred_notes_todo = "1" * 64
        cred_cal_todo = "2" * 64
        cred_notes_self = "3" * 64
        cred_reader_lookup = "4" * 64
        policies = {
            "013-todo": write_policy(
                env.root / "pol/todo.json",
                [
                    {"principal": "auto-notes", "cred": cred_notes_todo},
                    {"principal": "auto-calendar", "cred": cred_cal_todo},
                ],
            ),
            "015-notes": write_policy(
                env.root / "pol/notes.json",
                [{"principal": "fp-reader", "cred": cred_notes_self}],
            ),
            "auto-lookup": write_policy(
                env.root / "pol/lookup.json",
                [{"principal": "auto-reader", "cred": cred_reader_lookup}],
            ),
        }
        manifest = build_sample_manifest(env, ports, bins, policies)

        # 1. Cold-start 015-notes (zero services running beforehand!)
        notes_plan, notes_raw = run_resolve(desktop_bin, manifest, env.scope_dir, "015-notes")
        assert notes_plan["launched"] is True
        assert notes_plan["mode"] == "multi_dep"
        deps = {d["daemon"]: d for d in notes_plan["dependencies"]}
        assert deps["015-notes"]["state"] == "ready" and deps["015-notes"]["reused"] is False
        assert deps["015-notes"]["generation"] == 1
        assert deps["013-todo"]["state"] == "ready" and deps["013-todo"]["reused"] is False
        assert deps["013-todo"]["generation"] == 1
        assert notes_plan["credential_fingerprints"]["NOTES_FP_CRED"] == sha256_fp(cred_notes_self)
        assert notes_plan["credential_fingerprints"]["WORK_ITEMS_FP_CRED"] == sha256_fp(cred_notes_todo)
        # Raw secrets must never leak to stdout
        for raw_sec in (cred_notes_todo, cred_cal_todo, cred_notes_self, cred_reader_lookup):
            assert raw_sec not in notes_raw

        # 2. Cold-start 016-calendar -> MUST reuse already-live 013-todo (single active instance!)
        cal_plan, cal_raw = run_resolve(desktop_bin, manifest, env.scope_dir, "016-calendar")
        assert cal_plan["launched"] is True
        assert cal_plan["mode"] == "multi_dep"
        cal_todo = cal_plan["dependencies"][0]
        assert cal_todo["daemon"] == "013-todo"
        assert cal_todo["state"] == "ready"
        assert cal_todo["reused"] is True
        assert cal_todo["pid"] == deps["013-todo"]["pid"]
        assert cal_todo["generation"] == 1
        assert cal_plan["credential_fingerprints"]["WORK_ITEMS_FP_CRED"] == sha256_fp(cred_cal_todo)
        assert cred_cal_todo not in cal_raw and cred_notes_todo not in cal_raw

        # 3. Cold-start 018-book-reader -> MUST reuse 015-notes AND cold-start auto-lookup
        reader_plan, reader_raw = run_resolve(desktop_bin, manifest, env.scope_dir, "018-book-reader")
        assert reader_plan["launched"] is True
        assert reader_plan["mode"] == "multi_dep"
        rdeps = {d["daemon"]: d for d in reader_plan["dependencies"]}
        assert rdeps["015-notes"]["state"] == "ready" and rdeps["015-notes"]["reused"] is True
        assert rdeps["015-notes"]["pid"] == deps["015-notes"]["pid"]
        assert rdeps["auto-lookup"]["state"] == "ready" and rdeps["auto-lookup"]["reused"] is False
        assert rdeps["auto-lookup"]["generation"] == 1
        assert reader_plan["credential_fingerprints"]["NOTES_FP_CRED"] == sha256_fp(cred_notes_self)
        assert reader_plan["credential_fingerprints"]["AUTO_LOOKUP_FP_CRED"] == sha256_fp(cred_reader_lookup)
        assert cred_reader_lookup not in reader_raw

        # Verify OS-level exact spawn counts == 1 for every provider!
        assert len(read_counter_pids(c_todo)) == 1, f"013-todo spawned != 1: {read_counter_pids(c_todo)}"
        assert len(read_counter_pids(c_notes)) == 1, f"015-notes spawned != 1: {read_counter_pids(c_notes)}"
        assert len(read_counter_pids(c_lookup)) == 1, f"auto-lookup spawned != 1: {read_counter_pids(c_lookup)}"
    finally:
        env.cleanup()


# ---------------------------------------------------------------------------
# V-02: Concurrent Cold-Start Race -> At Most One Active Instance Per Scope
# ---------------------------------------------------------------------------
def case_concurrent_single_instance(desktop_bin: Path) -> None:
    env = HarnessEnv("v02")
    try:
        p_todo, p_notes, p_lookup = allocate_free_ports(3)
        ports = {"013-todo": p_todo, "015-notes": p_notes, "auto-lookup": p_lookup}
        c_todo = env.counter_file("todo")
        c_notes = env.counter_file("notes")
        c_lookup = env.counter_file("lookup")
        bins = {
            # Deliberate 180ms cold-start delay to force cross-process lock contention on 013-todo
            "013-todo": write_stub_daemon(
                env.root / "bin/todo-svc", "work-items.fpack/1", "AUTO_HTTP_PORT", c_todo, startup_delay_ms=180
            ),
            "015-notes": write_stub_daemon(env.root / "bin/notes-svc", "notes.fpack/1", "AUTO_HTTP_PORT", c_notes),
            "auto-lookup": write_stub_daemon(env.root / "bin/lookup-svc", "quick-lookup.fpack/1", "AUTO_HTTP_PORT", c_lookup),
        }
        policies = {
            "013-todo": write_policy(
                env.root / "pol/todo.json",
                [
                    {"principal": "auto-notes", "cred": "a" * 64},
                    {"principal": "auto-calendar", "cred": "b" * 64},
                ],
            ),
            "015-notes": write_policy(
                env.root / "pol/notes.json",
                [{"principal": "fp-reader", "cred": "c" * 64}],
            ),
            "auto-lookup": write_policy(
                env.root / "pol/lookup.json",
                [{"principal": "auto-reader", "cred": "d" * 64}],
            ),
        }
        manifest = build_sample_manifest(env, ports, bins, policies)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_notes = pool.submit(run_resolve, desktop_bin, manifest, env.scope_dir, "015-notes")
            f_cal = pool.submit(run_resolve, desktop_bin, manifest, env.scope_dir, "016-calendar")
            notes_plan, _ = f_notes.result(timeout=8.0)
            cal_plan, _ = f_cal.result(timeout=8.0)

        assert notes_plan["launched"] is True
        assert cal_plan["launched"] is True
        n_todo = {d["daemon"]: d for d in notes_plan["dependencies"]}["013-todo"]
        c_todo_res = cal_plan["dependencies"][0]
        assert n_todo["state"] == "ready" and c_todo_res["state"] == "ready"
        assert n_todo["pid"] == c_todo_res["pid"], f"PID mismatch across concurrent cold-start: {n_todo} vs {c_todo_res}"
        assert n_todo["generation"] == 1 and c_todo_res["generation"] == 1
        assert {n_todo["reused"], c_todo_res["reused"]} == {False, True}
        assert len(read_counter_pids(c_todo)) == 1, f"Expected exactly 1 spawn under race, got {read_counter_pids(c_todo)}"
    finally:
        env.cleanup()


# ---------------------------------------------------------------------------
# V-03: Optional Dependency Degradation Never Breaks Primary Function;
#       Required Dependency Failure Refuses Launch Fail-Closed
# ---------------------------------------------------------------------------
def case_optional_degradation_and_required_refusal(desktop_bin: Path) -> None:
    env = HarnessEnv("v03")
    try:
        p_todo, p_notes, p_lookup = allocate_free_ports(3)
        ports = {"013-todo": p_todo, "015-notes": p_notes, "auto-lookup": p_lookup}
        c_notes = env.counter_file("notes")
        c_lookup = env.counter_file("lookup")
        missing_bin = env.root / "bin/does-not-exist"
        bins = {
            "013-todo": missing_bin,
            "015-notes": write_stub_daemon(env.root / "bin/notes-svc", "notes.fpack/1", "AUTO_HTTP_PORT", c_notes),
            "auto-lookup": write_stub_daemon(env.root / "bin/lookup-svc", "quick-lookup.fpack/1", "AUTO_HTTP_PORT", c_lookup),
        }
        policies = {
            "013-todo": write_policy(
                env.root / "pol/todo.json",
                [
                    {"principal": "auto-notes", "cred": "a" * 64},
                    {"principal": "auto-calendar", "cred": "b" * 64},
                ],
            ),
            "015-notes": write_policy(
                env.root / "pol/notes.json",
                [{"principal": "fp-reader", "cred": "c" * 64}],
            ),
            "auto-lookup": write_policy(
                env.root / "pol/lookup.json",
                [{"principal": "auto-reader", "cred": "d" * 64}],
            ),
        }
        manifest = build_sample_manifest(env, ports, bins, policies)

        # A: 015-notes with missing optional 013-todo -> primary Notes STILL launches!
        notes_plan, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "015-notes")
        assert notes_plan["launched"] is True
        deps = {d["daemon"]: d for d in notes_plan["dependencies"]}
        assert deps["015-notes"]["state"] == "ready"
        assert deps["013-todo"]["state"] == "optional_degraded"
        assert deps["013-todo"]["error_code"] == "spawn_failed"
        assert "WORK_ITEMS_FP_CRED" in notes_plan["strip_env_keys"]
        assert "013_TODO_DAEMON" in notes_plan["strip_env_keys"]
        assert "WORK_ITEMS_FP_CRED" not in notes_plan["credential_fingerprints"]
        assert "013_TODO_DAEMON" not in notes_plan["public_env"]

        # B: 016-calendar with missing optional 013-todo -> Calendar STILL launches!
        cal_plan, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "016-calendar")
        assert cal_plan["launched"] is True
        assert cal_plan["dependencies"][0]["state"] == "optional_degraded"
        assert "WORK_ITEMS_FP_CRED" in cal_plan["strip_env_keys"]
        assert cal_plan["credential_fingerprints"] == {}

        # C: Required 015-notes missing -> 015-notes REFUSED, while 018-book-reader STILL launches!
        # Kill running notes first and point 015-notes bin to missing path
        for pid in read_counter_pids(c_notes):
            kill_pid_safely(pid)
        bins["015-notes"] = missing_bin
        manifest2 = build_sample_manifest(env, ports, bins, policies)

        refused_notes, _ = run_resolve(desktop_bin, manifest2, env.scope_dir, "015-notes")
        assert refused_notes["launched"] is False
        assert refused_notes["refusal_error_code"] == "spawn_failed"
        assert refused_notes["public_env"] == {}
        assert refused_notes["credential_fingerprints"] == {}
        assert "NOTES_FP_CRED" in refused_notes["strip_env_keys"]

        reader_plan, _ = run_resolve(desktop_bin, manifest2, env.scope_dir, "018-book-reader")
        assert reader_plan["launched"] is True
        rdeps = {d["daemon"]: d for d in reader_plan["dependencies"]}
        assert rdeps["015-notes"]["state"] == "optional_degraded"
        assert rdeps["auto-lookup"]["state"] == "ready"
    finally:
        env.cleanup()


# ---------------------------------------------------------------------------
# V-04: Explicit Rejection of Wrong Version, Wrong Principal, Unmanaged Strict,
#       Scope Mismatch, plus Dead-PID Stale Marker Recovery
# ---------------------------------------------------------------------------
def case_negative_guardrails_and_stale_recovery(desktop_bin: Path) -> None:
    env = HarnessEnv("v04")
    try:
        p_todo, p_notes, p_lookup = allocate_free_ports(3)
        ports = {"013-todo": p_todo, "015-notes": p_notes, "auto-lookup": p_lookup}
        c_todo = env.counter_file("todo")
        c_notes = env.counter_file("notes")
        c_lookup = env.counter_file("lookup")
        c_wrong = env.counter_file("wrong")
        c_unmanaged = env.counter_file("unmanaged")

        bins = {
            "013-todo": write_stub_daemon(env.root / "bin/todo-svc", "work-items.fpack/1", "AUTO_HTTP_PORT", c_todo),
            "015-notes": write_stub_daemon(env.root / "bin/notes-svc", "notes.fpack/1", "AUTO_HTTP_PORT", c_notes),
            "auto-lookup": write_stub_daemon(env.root / "bin/lookup-svc", "quick-lookup.fpack/1", "AUTO_HTTP_PORT", c_lookup),
        }
        policies = {
            "013-todo": write_policy(
                env.root / "pol/todo.json",
                [
                    {"principal": "auto-notes", "cred": "a" * 64},
                    {"principal": "auto-calendar", "cred": "b" * 64},
                ],
            ),
            "015-notes": write_policy(
                env.root / "pol/notes.json",
                [{"principal": "fp-reader", "cred": "c" * 64}],
            ),
            "auto-lookup": write_policy(
                env.root / "pol/lookup.json",
                [{"principal": "auto-reader", "cred": "d" * 64}],
            ),
        }
        manifest = build_sample_manifest(env, ports, bins, policies)

        # A: Wrong interface version on 013-todo port (work-items.fpack/99)
        wrong_bin = write_stub_daemon(env.root / "bin/wrong-ver", "work-items.fpack/99", "AUTO_HTTP_PORT", c_wrong)
        wrong_proc = subprocess.Popen(
            [str(wrong_bin)],
            env={**os.environ, "AUTO_HTTP_PORT": str(p_todo)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        env.extra_procs.append(wrong_proc)
        # Wait briefly for stub listener
        for _ in range(40):
            try:
                with socket.create_connection(("127.0.0.1", p_todo), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.02)

        plan_wrong, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "strict-todo-req")
        assert plan_wrong["launched"] is False
        assert plan_wrong["refusal_error_code"] == "wrong_interface"
        assert len(read_counter_pids(c_todo)) == 0  # Must NOT overwrite/spawn!

        # B: Wrong / ungranted principal (rogue-consumer)
        plan_rogue, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "rogue-consumer")
        assert plan_rogue["launched"] is False
        assert plan_rogue["refusal_error_code"] == "principal_denied"
        assert plan_rogue["credential_fingerprints"] == {}

        # C: Unmanaged listener on strict_identity port (auto-lookup) with NO marker
        unmanaged_bin = write_stub_daemon(
            env.root / "bin/unmanaged-lookup", "quick-lookup.fpack/1", "AUTO_HTTP_PORT", c_unmanaged
        )
        unmanaged_proc = subprocess.Popen(
            [str(unmanaged_bin)],
            env={**os.environ, "AUTO_HTTP_PORT": str(p_lookup)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        env.extra_procs.append(unmanaged_proc)
        for _ in range(40):
            try:
                with socket.create_connection(("127.0.0.1", p_lookup), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.02)

        plan_unmanaged, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "strict-lookup-req")
        assert plan_unmanaged["launched"] is False
        assert plan_unmanaged["refusal_error_code"] == "stale_or_unmanaged_instance"

        # D: Scope mismatch (marker claims different data_root / scope_hash while live)
        marker_file = env.scope_dir / f"port-{p_lookup}.instance.json"
        marker_file.write_text(
            json.dumps(
                {
                    "scope_hash": "deadbeef00000000",
                    "instance_key": "quick-lookup:other",
                    "data_root": "/other/user/data",
                    "port": p_lookup,
                    "pid": unmanaged_proc.pid,
                    "generation": 1,
                    "health_interface": "quick-lookup.fpack/1",
                    "executable_path": str(bins["auto-lookup"]),
                    "updated_at_ms": 1,
                }
            ),
            encoding="utf-8",
        )
        plan_mismatch, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "strict-lookup-req")
        assert plan_mismatch["launched"] is False
        assert plan_mismatch["refusal_error_code"] == "instance_scope_mismatch"

        # Stop unmanaged listener and remove alien marker, then test E: managed cold-start -> kill -> reclaim & gen 2
        unmanaged_proc.terminate()
        unmanaged_proc.wait(timeout=2.0)
        marker_file.unlink(missing_ok=True)

        gen1, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "strict-lookup-req")
        assert gen1["launched"] is True
        pid1 = gen1["dependencies"][0]["pid"]
        assert gen1["dependencies"][0]["generation"] == 1
        assert gen1["dependencies"][0]["reused"] is False

        # Kill managed PID while leaving stale port-<p>.instance.json on disk!
        kill_pid_safely(pid1)
        assert marker_file.is_file()

        gen2, _ = run_resolve(desktop_bin, manifest, env.scope_dir, "strict-lookup-req")
        assert gen2["launched"] is True
        pid2 = gen2["dependencies"][0]["pid"]
        assert pid2 != pid1
        assert gen2["dependencies"][0]["generation"] == 2
        assert gen2["dependencies"][0]["reused"] is False
    finally:
        env.cleanup()


# ---------------------------------------------------------------------------
# V-05: Legacy Single-Dependency Apps Preserved (`027-file-manager` & `auto-get`)
# ---------------------------------------------------------------------------
def case_legacy_single_dep_compat(desktop_bin: Path) -> None:
    env = HarnessEnv("v05")
    try:
        (p_dl,) = allocate_free_ports(1)
        c_dl = env.counter_file("downloads")
        dl_bin = write_stub_daemon(
            env.root / "bin/downloads-service", "downloads.fpack/1", "DOWNLOADS_SERVICE_PORT", c_dl
        )
        cred_center = "5" * 64
        cred_explorer = "6" * 64
        pol_dl = write_policy(
            env.root / "pol/downloads.json",
            [
                {"principal": "auto-get-center", "cred": cred_center},
                {"principal": "auto-explorer", "cred": cred_explorer},
            ],
        )
        manifest_path = env.root / "apps.manifest"
        manifest_path.write_text(
            json.dumps(
                {
                    "apps": [
                        {"id": "027-file-manager", "repo": "apps/auto-explorer"},
                        {
                            "id": "auto-get",
                            "repo": "apps/auto-get",
                            "daemon": {
                                "port": p_dl,
                                "bin": str(dl_bin),
                                "env_port": "DOWNLOADS_SERVICE_PORT",
                                "health_interface": "downloads.fpack/1",
                                "strict_identity": True,
                                "data_root": str(env.root / "data/downloads"),
                                "host": {
                                    "consumer_credentials": {
                                        "auto-get": {
                                            "env": "DOWNLOADS_FP_CRED",
                                            "path": str(pol_dl),
                                            "principal": "auto-get-center",
                                            "field": "cred",
                                        },
                                        "027-file-manager": {
                                            "env": "DOWNLOADS_FP_CRED",
                                            "path": str(pol_dl),
                                            "principal": "auto-explorer",
                                            "field": "cred",
                                        },
                                    }
                                },
                            },
                        },
                    ]
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        # 1. Legacy pac.at consumer (027-file-manager -> --legacy-daemon auto-get)
        fm_plan, _ = run_resolve(
            desktop_bin, manifest_path, env.scope_dir, "027-file-manager", legacy_daemon="auto-get"
        )
        assert fm_plan["launched"] is True
        assert fm_plan["mode"] == "legacy_single_dep"
        assert fm_plan["dependencies"][0]["reused"] is False
        assert fm_plan["credential_fingerprints"]["DOWNLOADS_FP_CRED"] == sha256_fp(cred_explorer)

        # 2. Legacy own-daemon provider (auto-get, no daemon_deps, no --legacy-daemon)
        ag_plan, _ = run_resolve(desktop_bin, manifest_path, env.scope_dir, "auto-get")
        assert ag_plan["launched"] is True
        assert ag_plan["mode"] == "legacy_single_dep"
        assert ag_plan["dependencies"][0]["reused"] is True
        assert ag_plan["dependencies"][0]["pid"] == fm_plan["dependencies"][0]["pid"]
        assert ag_plan["credential_fingerprints"]["DOWNLOADS_FP_CRED"] == sha256_fp(cred_center)
        assert len(read_counter_pids(c_dl)) == 1
    finally:
        env.cleanup()


# ---------------------------------------------------------------------------
# V-06: Real Repository `apps.manifest` Audit & Assembly Script Accounting
# ---------------------------------------------------------------------------
def case_repo_manifest_audit(desktop_bin: Path) -> None:
    manifest_path = REPO_ROOT / "apps.manifest"
    proc = subprocess.run(
        [str(desktop_bin), "--acs-discovery-audit", "--manifest", str(manifest_path)],
        capture_output=True,
        text=True,
        timeout=5.0,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"manifest audit failed (rc={proc.returncode}): stdout={proc.stdout!r} stderr={proc.stderr!r}"
        )
    report = json.loads(proc.stdout)
    assert report["contract"] == "acs.discovery/1"
    assert report["ok"] is True, f"audit errors: {report['errors']}"
    assert report["errors"] == []

    multi = {m["id"]: m["deps"] for m in report["multi_dep_apps"]}
    assert multi["015-notes"] == [
        {"daemon": "015-notes", "required": True},
        {"daemon": "013-todo", "required": False},
    ]
    assert multi["016-calendar"] == [{"daemon": "013-todo", "required": False}]
    assert multi["018-book-reader"] == [
        {"daemon": "015-notes", "required": False},
        {"daemon": "auto-lookup", "required": False},
    ]
    # Existing single-dep apps must remain untouched (no daemon_deps)
    assert "027-file-manager" not in multi
    assert "auto-get" not in multi

    # Verify legacy assembly script is audited & accounted for
    assert (REPO_ROOT / "scripts" / "tests" / "verify_autotodo_assembly.py").is_file()


CASES = [
    ("cold_start_samples", case_cold_start_samples),
    ("concurrent_single_instance", case_concurrent_single_instance),
    ("optional_degradation_and_required_refusal", case_optional_degradation_and_required_refusal),
    ("negative_guardrails_and_stale_recovery", case_negative_guardrails_and_stale_recovery),
    ("legacy_single_dep_compat", case_legacy_single_dep_compat),
    ("repo_manifest_audit", case_repo_manifest_audit),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="PLAN-131 (ACS-02) Multi-Dep Discovery Verification")
    parser.add_argument(
        "--case",
        default="all",
        choices=["all"] + [name for name, _ in CASES],
    )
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
    print(f"OK: {len(selected)}/{len(selected)} ACS-02 cases passed (0 overruns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
