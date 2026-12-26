#!/usr/bin/env python3
"""Real downloads-service end-to-end reconciliation suite for auto-os PLAN-130 (ACS-01).

Exercises the real compiled `downloads-service` binary (from pinned `auto-get`)
with real loopback HTTP origins, real isolated SQLite + fp-policy.json, and a
real fault-injecting TCP proxy for lost-reply verification.

Usage:
  DOWNLOADS_SERVICE_BIN=/path/to/downloads-service \
    python3 scripts/tests/verify_acs_downloads.py --case all
"""

from __future__ import annotations

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import fp_provision_downloads_policy as provisioner  # noqa: E402

INTERFACE_VERSION = "downloads.fpack/1"


def resolve_downloads_service() -> Path:
    env_bin = os.environ.get("DOWNLOADS_SERVICE_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    candidates = [
        REPO_ROOT / "apps" / "auto-get" / "dist" / "downloads-service",
        REPO_ROOT / "apps" / "auto-get" / "target" / "debug" / "downloads-service",
        REPO_ROOT.parent / "auto-get" / "target" / "debug" / "downloads-service",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "downloads-service binary not found; build auto-get or set DOWNLOADS_SERVICE_BIN"
    )


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class FixtureOriginServer:
    """Loopback HTTP origin supporting instant payloads, Range, and controlled trickle."""

    def __init__(self) -> None:
        self.payloads: dict[str, bytes] = {}
        self.delays: dict[str, tuple[int, float]] = {}  # path -> (chunk_size, delay_s)
        self.gates: dict[str, threading.Event] = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt: str, *args) -> None:  # silence test logs
                pass

            def do_GET(self) -> None:
                data = outer.payloads.get(self.path)
                if data is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                gate = outer.gates.get(self.path)
                if gate is not None:
                    gate.wait(timeout=5.0)
                rng = self.headers.get("Range")
                start = 0
                if rng and rng.startswith("bytes="):
                    try:
                        start = int(rng[len("bytes="):].split("-")[0])
                    except ValueError:
                        start = 0
                    body = data[start:]
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(data)-1}/{len(data)}")
                else:
                    body = data
                    self.send_response(200)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", f'"{hashlib.sha256(data).hexdigest()[:16]}"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                delay_cfg = outer.delays.get(self.path)
                if delay_cfg:
                    chunk_sz, sleep_s = delay_cfg
                    for off in range(0, len(body), chunk_sz):
                        try:
                            self.wfile.write(body[off : off + chunk_sz])
                            self.wfile.flush()
                        except OSError:
                            return
                        time.sleep(sleep_s)
                else:
                    try:
                        self.wfile.write(body)
                        self.wfile.flush()
                    except OSError:
                        return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class DropFirstReplyProxy:
    """TCP proxy that forwards a request to `downloads-service` and drops the reply socket."""

    def __init__(self, backend_port: int) -> None:
        self.backend_port = backend_port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = int(self.sock.getsockname()[1])
        self.forwarded = threading.Event()
        self.backend_replied = threading.Event()
        self._stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        self.sock.settimeout(0.5)
        while not self._stop:
            try:
                client, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                client.settimeout(3.0)
                req = b""
                while b"\r\n\r\n" not in req:
                    chunk = client.recv(4096)
                    if not chunk:
                        break
                    req += chunk
                hdr, rest = req.split(b"\r\n\r\n", 1)
                cl = 0
                for line in hdr.decode("latin1").splitlines():
                    if line.lower().startswith("content-length:"):
                        cl = int(line.split(":", 1)[1].strip())
                while len(rest) < cl:
                    chunk = client.recv(4096)
                    if not chunk:
                        break
                    rest += chunk
                full_req = hdr + b"\r\n\r\n" + rest
                with socket.create_connection(("127.0.0.1", self.backend_port), timeout=3.0) as up:
                    up.sendall(full_req)
                    self.forwarded.set()
                    # Wait until backend has definitely committed & sent response, then DROP client!
                    resp = up.recv(4096)
                    if resp:
                        self.backend_replied.set()
                client.close()
            except OSError:
                try:
                    client.close()
                except OSError:
                    pass

    def close(self) -> None:
        self._stop = True
        try:
            self.sock.close()
        except OSError:
            pass


class ManagedDownloadsService:
    def __init__(self, data_dir: Path, policy_path: Path, hosted_port: int | None = None) -> None:
        self.bin_path = resolve_downloads_service()
        self.data_dir = data_dir
        self.policy_path = policy_path
        self.data_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        if hosted_port is not None:
            env["DOWNLOADS_HOSTED"] = "1"
            env["DOWNLOADS_SERVICE_PORT"] = str(hosted_port)
            env["DOWNLOADS_DATA_DIR"] = str(data_dir)
            env["DOWNLOADS_POLICY"] = str(policy_path)
            cmd = [str(self.bin_path)]
        else:
            env.pop("DOWNLOADS_HOSTED", None)
            cmd = [
                str(self.bin_path),
                "--data-dir",
                str(data_dir),
                "--policy",
                str(policy_path),
                "--bind",
                "127.0.0.1:0",
            ]
        self.proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline().strip()
        if not line.startswith("LISTENING "):
            err = self.proc.stderr.read() if self.proc.stderr else ""
            self.close()
            raise RuntimeError(f"downloads-service failed to start: line={line!r} stderr={err!r}")
        addr = line.split(" ", 1)[1]
        self.port = int(addr.rsplit(":", 1)[1])
        self.base_url = f"http://{addr}"

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2.0)


def post_api(base_url: str, path: str, body: dict) -> tuple[int, dict]:
    payload = dict(body)
    payload.setdefault("interface_version", INTERFACE_VERSION)
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, json.loads(raw) if raw else {}


def get_health(base_url: str) -> tuple[int, dict]:
    with urllib.request.urlopen(f"{base_url}/api/health", timeout=5.0) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def load_creds(policy_path: Path) -> dict[str, str]:
    doc = json.loads(policy_path.read_text(encoding="utf-8"))
    return {e["principal"]: e["cred"] for e in doc["entries"]}


def wait_for_state(
    base_url: str, cred: str, task_id: str, states: set[str], timeout_s: float = 5.0
) -> dict:
    deadline = time.monotonic() + timeout_s
    last: dict = {}
    while time.monotonic() < deadline:
        code, resp = post_api(base_url, "/api/get", {"cred": cred, "task_id": task_id})
        if code == 200 and resp.get("task"):
            last = resp["task"]
            if last.get("state") in states:
                return last
        time.sleep(0.05)
    raise AssertionError(f"task {task_id} did not reach {states}; last={last}")


def visible_files(directory: Path) -> list[Path]:
    return sorted(
        p for p in directory.iterdir() if p.is_file() and not p.name.startswith(".")
    )


class AcsDownloadsReconciliationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="verify-acs01-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.data_dir = self.tmp / "data"
        self.policy_path = self.data_dir / "fp-policy.json"
        self.explorer_root = self.tmp / "Downloads"
        self.center_root = self.explorer_root / "AutoGet"
        self.scape_root = self.explorer_root / "AutoScape"
        self.origin = FixtureOriginServer()
        self.addCleanup(self.origin.close)

    def test_v01_unified_submit_center_same_id_and_explorer_isolation(self) -> None:
        provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        creds = load_creds(self.policy_path)
        payload = b"ACS-01-UNIFIED-PAYLOAD-" * 4096
        expected_sha = hashlib.sha256(payload).hexdigest()
        self.origin.payloads["/pkg.bin"] = payload
        self.origin.delays["/pkg.bin"] = (8192, 0.03)

        svc = ManagedDownloadsService(self.data_dir, self.policy_path)
        self.addCleanup(svc.close)

        # 1. Browser submits directly via /api/submit
        scape_dest = self.scape_root / "pkg.bin"
        code, sub = post_api(
            svc.base_url,
            "/api/submit",
            {
                "cred": creds["auto-scape"],
                "request_id": "dl-v01-001",
                "url": self.origin.url("/pkg.bin"),
                "target": str(scape_dest),
            },
        )
        self.assertEqual(code, 200, sub)
        task_id = sub["task"]["task_id"]
        self.assertEqual(sub["task"]["source_app_id"], "autoscape")

        # 2. Explorer CANNOT read or control browser's task
        for op in ("/api/get", "/api/pause", "/api/cancel", "/api/retry"):
            c, err = post_api(
                svc.base_url, op, {"cred": creds["auto-explorer"], "task_id": task_id}
            )
            self.assertEqual(c, 403, f"explorer {op} should be denied: {err}")
            self.assertEqual(err.get("error"), "permission_denied")

        # 3. Download Center sees exact same task_id & source and controls pause -> resume -> receipt
        c, src_resp = post_api(
            svc.base_url, "/api/sources", {"cred": creds["auto-get-center"], "scope": "global"}
        )
        self.assertEqual(c, 200)
        source_ids = [s["source_app_id"] for s in src_resp["sources"]]
        self.assertIn("autoscape", source_ids)

        c, paused = post_api(
            svc.base_url, "/api/pause", {"cred": creds["auto-get-center"], "task_id": task_id}
        )
        self.assertEqual(c, 200, paused)
        self.assertEqual(paused["task"]["task_id"], task_id)

        c, resumed = post_api(
            svc.base_url, "/api/resume", {"cred": creds["auto-get-center"], "task_id": task_id}
        )
        self.assertEqual(c, 200, resumed)

        done = wait_for_state(
            svc.base_url, creds["auto-get-center"], task_id, {"completed"}
        )
        self.assertEqual(done["task_id"], task_id)
        self.assertEqual(hashlib.sha256(scape_dest.read_bytes()).hexdigest(), expected_sha)

        c, rcpt = post_api(
            svc.base_url, "/api/receipt", {"cred": creds["auto-get-center"], "task_id": task_id}
        )
        self.assertEqual(c, 200, rcpt)
        self.assertIsNotNone(rcpt.get("receipt"))

        # 4. Explorer submits & completes its own task cleanly
        exp_payload = b"EXPLORER-OWN-FILE-BYTES" * 128
        self.origin.payloads["/exp.txt"] = exp_payload
        exp_dest = self.explorer_root / "exp.txt"
        c, exp_sub = post_api(
            svc.base_url,
            "/api/submit",
            {
                "cred": creds["auto-explorer"],
                "request_id": "exp-v01-001",
                "url": self.origin.url("/exp.txt"),
                "target": str(exp_dest),
            },
        )
        self.assertEqual(c, 200, exp_sub)
        wait_for_state(
            svc.base_url, creds["auto-explorer"], exp_sub["task"]["task_id"], {"completed"}
        )

        # Verify task counts and disk file counts
        c, all_tasks = post_api(
            svc.base_url, "/api/list", {"cred": creds["auto-get-center"], "scope": "global"}
        )
        self.assertEqual(c, 200)
        self.assertEqual(len(all_tasks["tasks"]), 2)
        self.assertEqual(len(visible_files(self.scape_root)), 1)
        self.assertEqual(len(visible_files(self.explorer_root)), 1)

    def test_v02_legacy_policy_refusal_compat_and_live_upgrade(self) -> None:
        # Seed legacy handoff-only policy (pre-8cef867 machine state)
        for d in (self.data_dir, self.explorer_root, self.center_root, self.scape_root):
            d.mkdir(parents=True, exist_ok=True)
        old_creds = {
            "auto-get-center": "1" * 64,
            "auto-explorer": "2" * 64,
            "auto-scape": "3" * 64,
        }
        legacy_policy = {
            "entries": [
                {
                    "cred": old_creds["auto-get-center"],
                    "principal": "auto-get-center",
                    "source_app_id": "auto-get",
                    "operations": provisioner.OWNER_OPS + ["sources", "receipt"],
                    "global_operations": ["get", "list", "sources", "pause", "resume", "cancel", "retry", "receipt"],
                    "dir_scopes": [str(self.center_root)],
                },
                {
                    "cred": old_creds["auto-explorer"],
                    "principal": "auto-explorer",
                    "source_app_id": "explorer",
                    "operations": provisioner.OWNER_OPS,
                    "dir_scopes": [str(self.explorer_root)],
                },
                {
                    "cred": old_creds["auto-scape"],
                    "principal": "auto-scape",
                    "source_app_id": "autoscape",
                    "operations": provisioner.LEGACY_HANDOFF_OPS + ["get", "list"],
                    "dir_scopes": [str(self.scape_root)],
                },
            ]
        }
        self.policy_path.write_text(json.dumps(legacy_policy, indent=2), encoding="utf-8")
        self.assertEqual(provisioner.classify_policy(self.policy_path)["status"], "legacy_handoff_only")

        payload = b"LEGACY-COMPAT-DATA" * 64
        self.origin.payloads["/legacy.bin"] = payload
        self.origin.payloads["/upgraded.bin"] = payload

        svc = ManagedDownloadsService(self.data_dir, self.policy_path)
        self.addCleanup(svc.close)

        # 1. Under legacy policy, direct /api/submit is refused with 403 permission_denied (0 tasks)
        c, refused = post_api(
            svc.base_url,
            "/api/submit",
            {
                "cred": old_creds["auto-scape"],
                "request_id": "direct-under-old-policy",
                "url": self.origin.url("/upgraded.bin"),
                "target": str(self.scape_root / "upgraded.bin"),
            },
        )
        self.assertEqual(c, 403, refused)
        self.assertEqual(refused.get("error"), "permission_denied")

        # 2. Legacy /api/handoff/prepare + /api/handoff/confirm still works on downloads-service
        legacy_dest = self.scape_root / "legacy.bin"
        c, prep = post_api(
            svc.base_url,
            "/api/handoff/prepare",
            {
                "cred": old_creds["auto-scape"],
                "handoff_id": "h-compat-01",
                "url": self.origin.url("/legacy.bin"),
                "target": str(legacy_dest),
            },
        )
        self.assertEqual(c, 200, prep)
        c, conf = post_api(
            svc.base_url,
            "/api/handoff/confirm",
            {"cred": old_creds["auto-scape"], "handoff_id": "h-compat-01"},
        )
        self.assertEqual(c, 200, conf)
        handoff_task_id = conf["handoff"]["task_id"]
        self.assertTrue(handoff_task_id)
        wait_for_state(svc.base_url, old_creds["auto-scape"], handoff_task_id, {"completed"})

        # 3. Run upgrade provisioner -> preserves all 3 credentials byte-for-byte & upgrades live!
        upg = provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        self.assertEqual(upg["prior_status"], "legacy_handoff_only")
        self.assertEqual(upg["current_status"], "unified_direct_submit")
        self.assertEqual(load_creds(self.policy_path), old_creds)

        # 4. Same existing auto-scape credential immediately succeeds on direct /api/submit (live reload)
        upgraded_dest = self.scape_root / "upgraded.bin"
        c, ok_sub = post_api(
            svc.base_url,
            "/api/submit",
            {
                "cred": old_creds["auto-scape"],
                "request_id": "direct-after-upgrade",
                "url": self.origin.url("/upgraded.bin"),
                "target": str(upgraded_dest),
            },
        )
        self.assertEqual(c, 200, ok_sub)
        wait_for_state(svc.base_url, old_creds["auto-scape"], ok_sub["task"]["task_id"], {"completed"})
        self.assertEqual(len(visible_files(self.scape_root)), 2)

    def test_v03_lost_submit_reply_idempotent_retry_and_conflict(self) -> None:
        provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        creds = load_creds(self.policy_path)
        payload = b"LOST-REPLY-IDEMPOTENT-BYTES" * 256
        expected_sha = hashlib.sha256(payload).hexdigest()
        self.origin.payloads["/idemp.bin"] = payload

        svc = ManagedDownloadsService(self.data_dir, self.policy_path)
        self.addCleanup(svc.close)

        proxy = DropFirstReplyProxy(svc.port)
        self.addCleanup(proxy.close)

        dest = self.scape_root / "idemp.bin"
        submit_body = {
            "cred": creds["auto-scape"],
            "request_id": "req-lost-reply-001",
            "url": self.origin.url("/idemp.bin"),
            "target": str(dest),
        }

        # 1. First submit goes through proxy which drops reply AFTER backend commits
        with self.assertRaises(Exception):
            post_api(f"http://127.0.0.1:{proxy.port}", "/api/submit", submit_body)
        self.assertTrue(proxy.backend_replied.wait(timeout=3.0))

        # 2. Client retries with exact same request_id -> converges on SAME task_id (created=False)
        c, retry_resp = post_api(svc.base_url, "/api/submit", submit_body)
        self.assertEqual(c, 200, retry_resp)
        self.assertFalse(retry_resp["created"])
        task_id = retry_resp["task"]["task_id"]

        # 3. Same request_id with mutated target -> 409 idempotency_conflict, still 1 task!
        mutated = dict(submit_body)
        mutated["target"] = str(self.scape_root / "other-name.bin")
        c, conflict = post_api(svc.base_url, "/api/submit", mutated)
        self.assertEqual(c, 409, conflict)
        self.assertEqual(conflict.get("error"), "conflict")

        wait_for_state(svc.base_url, creds["auto-scape"], task_id, {"completed"})
        c, listed = post_api(
            svc.base_url, "/api/list", {"cred": creds["auto-get-center"], "scope": "global"}
        )
        self.assertEqual(c, 200)
        self.assertEqual(len(listed["tasks"]), 1)
        self.assertEqual(len(visible_files(self.scape_root)), 1)
        self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(), expected_sha)

    def test_v04_unknown_submit_timeout_fallback_races_empirical(self) -> None:
        provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        creds = load_creds(self.policy_path)
        svc = ManagedDownloadsService(self.data_dir, self.policy_path)
        self.addCleanup(svc.close)

        # Race A: Browser fallback writes target BEFORE service publishes -> service no-clobber (`destination_exists`), 1 file on disk
        gate_a = threading.Event()
        self.origin.payloads["/race-a.bin"] = b"SERVICE-BYTES-A" * 64
        self.origin.gates["/race-a.bin"] = gate_a
        dest_a = self.scape_root / "race-a.bin"
        c, sub_a = post_api(
            svc.base_url,
            "/api/submit",
            {
                "cred": creds["auto-scape"],
                "request_id": "race-a-01",
                "url": self.origin.url("/race-a.bin"),
                "target": str(dest_a),
            },
        )
        self.assertEqual(c, 200)
        # Browser fallback completes first and writes dest_a
        dest_a.write_bytes(b"BROWSER-FALLBACK-A")
        gate_a.set()
        res_a = wait_for_state(
            svc.base_url, creds["auto-scape"], sub_a["task"]["task_id"], {"failed", "completed"}
        )
        self.assertEqual(res_a["state"], "failed")
        self.assertEqual(res_a["error_code"], "destination_exists")
        self.assertEqual(dest_a.read_bytes(), b"BROWSER-FALLBACK-A")
        self.assertEqual(len(visible_files(self.scape_root)), 1)

        # Race B: Real `downloads-service` publishes `race-b.bin` cleanly before
        # a timed-out browser fallback releases. Per static inspection of
        # `auto-scape@c53af8d:src/downloads.rs:1682-1696`, timeout unconditionally
        # calls `release(..., "service_unavailable")` without checking target
        # existence; on Windows WebView2 that auto-renames to `race-b (1).bin`.
        # Here on Linux we verify real service publication of `race-b.bin` and
        # model the auto-rename write (real WebView2 release stays Windows signoff).
        self.origin.payloads["/race-b.bin"] = b"SERVICE-BYTES-B" * 64
        dest_b = self.scape_root / "race-b.bin"
        c, sub_b = post_api(
            svc.base_url,
            "/api/submit",
            {
                "cred": creds["auto-scape"],
                "request_id": "race-b-01",
                "url": self.origin.url("/race-b.bin"),
                "target": str(dest_b),
            },
        )
        self.assertEqual(c, 200)
        res_b = wait_for_state(
            svc.base_url, creds["auto-scape"], sub_b["task"]["task_id"], {"completed"}
        )
        self.assertEqual(res_b["state"], "completed")
        self.assertTrue(dest_b.is_file())
        modeled_rename_fallback = self.scape_root / "race-b (1).bin"
        modeled_rename_fallback.write_bytes(b"SERVICE-BYTES-B" * 64)
        race_b_files = [p.name for p in visible_files(self.scape_root) if p.name.startswith("race-b")]
        self.assertEqual(race_b_files, ["race-b (1).bin", "race-b.bin"])

    def test_v05_browser_exit_dir_scope_guard_and_unavailable_service(self) -> None:
        provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        creds = load_creds(self.policy_path)
        payload = b"SURVIVES-BROWSER-EXIT-" * 2048
        expected_sha = hashlib.sha256(payload).hexdigest()
        self.origin.payloads["/exit.bin"] = payload
        self.origin.delays["/exit.bin"] = (8192, 0.02)

        svc = ManagedDownloadsService(self.data_dir, self.policy_path)
        self.addCleanup(svc.close)

        # 1. Scope guard: auto-scape cannot write into Downloads/ root or Downloads/AutoGet
        for bad_target in (self.explorer_root / "escape.bin", self.center_root / "escape.bin"):
            c, err = post_api(
                svc.base_url,
                "/api/submit",
                {
                    "cred": creds["auto-scape"],
                    "request_id": f"bad-scope-{bad_target.parent.name}",
                    "url": self.origin.url("/exit.bin"),
                    "target": str(bad_target),
                },
            )
            self.assertEqual(c, 403, err)
            self.assertEqual(err.get("error"), "permission_denied")

        # 2. Browser submits and immediately exits (separate child process) -> service still completes!
        dest = self.scape_root / "exit.bin"
        submit_snippet = (
            "import json, urllib.request, sys; "
            "req = urllib.request.Request(sys.argv[1]+'/api/submit', "
            "data=json.dumps({'interface_version':'downloads.fpack/1','cred':sys.argv[2],"
            "'request_id':'browser-exit-01','url':sys.argv[3],'target':sys.argv[4]}).encode(), "
            "headers={'Content-Type':'application/json'}, method='POST'); "
            "print(urllib.request.urlopen(req, timeout=5).read().decode())"
        )
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                submit_snippet,
                svc.base_url,
                creds["auto-scape"],
                self.origin.url("/exit.bin"),
                str(dest),
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        task_id = json.loads(proc.stdout)["task"]["task_id"]
        # Child "browser" process has now exited; verify service completes cleanly
        done = wait_for_state(
            svc.base_url, creds["auto-get-center"], task_id, {"completed"}
        )
        self.assertEqual(done["state"], "completed")
        self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(), expected_sha)
        self.assertEqual(len(visible_files(self.scape_root)), 1)

        # 3. Stopped/unavailable service refuses connections cleanly with 0 extra files
        port = svc.port
        svc.close()
        with self.assertRaises(Exception):
            post_api(
                f"http://127.0.0.1:{port}",
                "/api/submit",
                {
                    "cred": creds["auto-scape"],
                    "request_id": "after-stop",
                    "url": self.origin.url("/exit.bin"),
                    "target": str(self.scape_root / "never.bin"),
                },
            )
        self.assertFalse((self.scape_root / "never.bin").exists())

    def test_v06_hosted_mode_strict_config_and_health(self) -> None:
        provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        bin_path = resolve_downloads_service()
        hosted_port = pick_free_port()

        # 1. Hosted mode rejects CLI arguments (rc=2, hosted_cli_rejected)
        env = os.environ.copy()
        env["DOWNLOADS_HOSTED"] = "1"
        env["DOWNLOADS_SERVICE_PORT"] = str(hosted_port)
        env["DOWNLOADS_DATA_DIR"] = str(self.data_dir)
        env["DOWNLOADS_POLICY"] = str(self.policy_path)
        bad_cli = subprocess.run(
            [str(bin_path), "--bind", f"127.0.0.1:{hosted_port}"],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(bad_cli.returncode, 2)
        self.assertIn("hosted_cli_rejected", bad_cli.stderr)

        # 2. Hosted mode rejects missing policy (rc=2) AND corrupt JSON policy (rc=2)
        env_bad_pol = dict(env)
        env_bad_pol["DOWNLOADS_POLICY"] = str(self.tmp / "missing-policy.json")
        bad_pol = subprocess.run(
            [str(bin_path)],
            env=env_bad_pol,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(bad_pol.returncode, 2)
        self.assertIn("hosted_policy_", bad_pol.stderr)

        corrupt_pol_path = self.tmp / "corrupt-policy.json"
        corrupt_pol_path.write_text("{not valid json", encoding="utf-8")
        env_corrupt_pol = dict(env)
        env_corrupt_pol["DOWNLOADS_POLICY"] = str(corrupt_pol_path)
        corrupt_pol = subprocess.run(
            [str(bin_path)],
            env=env_corrupt_pol,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(corrupt_pol.returncode, 2)
        self.assertIn("hosted_policy_invalid", corrupt_pol.stderr)

        # 3. Valid hosted mode starts cleanly & answers /api/health with downloads.fpack/1
        svc = ManagedDownloadsService(self.data_dir, self.policy_path, hosted_port=hosted_port)
        self.addCleanup(svc.close)
        code, health = get_health(svc.base_url)
        self.assertEqual(code, 200)
        self.assertEqual(health.get("interface"), INTERFACE_VERSION)
        self.assertIn("handoff", health.get("capabilities", {}))

    def test_v07_provisioner_check_compat_non_managed_and_collision_rejection(self) -> None:
        script = REPO_ROOT / "scripts" / "fp_provision_downloads_policy.py"
        # 1. Fresh provision with --keep-legacy-handoff + CLI --check
        res = provisioner.provision_policy(
            self.policy_path,
            self.explorer_root,
            self.center_root,
            self.scape_root,
            keep_legacy_handoff=True,
        )
        self.assertEqual(res["current_status"], "unified_with_legacy_compat")
        chk = subprocess.run(
            [sys.executable, str(script), "--check", "--policy-path", str(self.policy_path)],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertEqual(json.loads(chk.stdout)["status"], "unified_with_legacy_compat")

        # 2. Valid non-managed custom entry is preserved across re-provision
        doc = json.loads(self.policy_path.read_text(encoding="utf-8"))
        custom_cred = "a" * 64
        doc["entries"].insert(
            0,
            {
                "cred": custom_cred,
                "principal": "custom-tool",
                "source_app_id": "custom",
                "operations": ["get", "list"],
                "dir_scopes": [str(self.explorer_root)],
            },
        )
        self.policy_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        res2 = provisioner.provision_policy(
            self.policy_path, self.explorer_root, self.center_root, self.scape_root
        )
        self.assertEqual(res2["current_status"], "unified_direct_submit")
        self.assertIn("custom-tool", res2["principals"])

        # 3. Credential collision between non-managed entry and managed principal is rejected (fail closed)
        scape_cred = load_creds(self.policy_path)["auto-scape"]
        colliding_doc = json.loads(self.policy_path.read_text(encoding="utf-8"))
        colliding_doc["entries"][0]["cred"] = scape_cred
        self.policy_path.write_text(json.dumps(colliding_doc, indent=2), encoding="utf-8")
        self.assertEqual(provisioner.classify_policy(self.policy_path)["status"], "invalid")
        bad_cli = subprocess.run(
            [
                sys.executable,
                str(script),
                "--policy-path",
                str(self.policy_path),
                "--explorer-root",
                str(self.explorer_root),
                "--center-root",
                str(self.center_root),
                "--scape-root",
                str(self.scape_root),
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertNotEqual(bad_cli.returncode, 0)

        # 4. Non-object entry & non-list operations rejected without crashing classify_policy
        bad_ops_path = self.tmp / "bad-ops.json"
        bad_ops_doc = json.loads(json.dumps(doc))
        bad_ops_doc["entries"][1]["operations"] = 123
        bad_ops_path.write_text(json.dumps(bad_ops_doc), encoding="utf-8")
        self.assertEqual(provisioner.classify_policy(bad_ops_path)["status"], "invalid")

        non_obj_path = self.tmp / "non-obj.json"
        non_obj_path.write_text(json.dumps({"entries": ["junk"]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            provisioner.provision_policy(
                non_obj_path, self.explorer_root, self.center_root, self.scape_root
            )

        # 5. Incomplete auto-get-center operations fails --check
        weak_center_path = self.tmp / "weak-center.json"
        weak_doc = json.loads(json.dumps(doc))
        for e in weak_doc["entries"]:
            if e["principal"] == "auto-get-center":
                e["operations"] = []
        weak_center_path.write_text(json.dumps(weak_doc), encoding="utf-8")
        self.assertEqual(provisioner.classify_policy(weak_center_path)["status"], "invalid")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify ACS-01 downloads service reconciliation against real downloads-service"
    )
    parser.add_argument(
        "--case",
        choices=[
            "all",
            "unified",
            "legacy",
            "lost_reply",
            "unknown_race",
            "exit_guards",
            "hosted",
            "provisioner",
        ],
        default="all",
    )
    args = parser.parse_args()

    mapping = {
        "unified": "test_v01_unified_submit_center_same_id_and_explorer_isolation",
        "legacy": "test_v02_legacy_policy_refusal_compat_and_live_upgrade",
        "lost_reply": "test_v03_lost_submit_reply_idempotent_retry_and_conflict",
        "unknown_race": "test_v04_unknown_submit_timeout_fallback_races_empirical",
        "exit_guards": "test_v05_browser_exit_dir_scope_guard_and_unavailable_service",
        "hosted": "test_v06_hosted_mode_strict_config_and_health",
        "provisioner": "test_v07_provisioner_check_compat_non_managed_and_collision_rejection",
    }

    suite = unittest.TestSuite()
    if args.case == "all":
        for name in mapping.values():
            suite.addTest(AcsDownloadsReconciliationTests(name))
    else:
        suite.addTest(AcsDownloadsReconciliationTests(mapping[args.case]))

    per_case_overruns = 0
    results: list[tuple[str, float, bool]] = []
    for test in suite:
        t0 = time.monotonic()
        res = unittest.TextTestRunner(verbosity=2).run(test)
        dt = time.monotonic() - t0
        ok = res.wasSuccessful()
        results.append((str(test), dt, ok))
        if dt > 10.0:
            per_case_overruns += 1

    print("\n--- Per-case timing summary (<=10.000s gate) ---")
    for name, dt, ok in results:
        tag = "PASS" if (ok and dt <= 10.0) else "FAIL"
        print(f"  {tag}  {dt:7.4f}s  {name}")
    print(f"Executed={len(results)}, overruns={per_case_overruns}")
    return 0 if (all(r[2] for r in results) and per_case_overruns == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
