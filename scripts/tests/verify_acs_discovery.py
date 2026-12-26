#!/usr/bin/env python3
"""Verification suite for auto-os PLAN-115 (ACS-16B · Local Discovery, Settings & Launcher Routing).

Usage:
  python3 scripts/tests/verify_acs_discovery.py --case states
  python3 scripts/tests/verify_acs_discovery.py --case routes
  python3 scripts/tests/verify_acs_discovery.py --case desktop
  python3 scripts/tests/verify_acs_discovery.py --case all
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SNAPSHOTS_DIR = REPO_ROOT / "scripts" / "tests" / "fixtures" / "acs" / "snapshots"
NAV_SAMPLES_PATH = REPO_ROOT / "scripts" / "tests" / "fixtures" / "acs" / "navigation-samples.json"
RECEIVER_SCRIPT = REPO_ROOT / "scripts" / "tests" / "acs_route_receiver.py"


def resolve_ui_desktop() -> Path:
    env_bin = os.environ.get("AUTO_OS_DESKTOP_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    candidates = [
        REPO_ROOT / "target" / "debug" / "ui-desktop",
        Path("/home/zpm/autostack/auto-os/target/debug/ui-desktop"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError("ui-desktop binary not found; build os-desktop or set AUTO_OS_DESKTOP_BIN")


def resolve_auto_ui_tool() -> Path:
    env_bin = os.environ.get("AUTO_UI_TOOL_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    candidates = [
        Path("/home/zpm/autostack/auto-ui/target/debug/auto-ui-tool"),
        REPO_ROOT.parent / "auto-ui" / "target" / "debug" / "auto-ui-tool",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError("auto-ui-tool not found; set AUTO_UI_TOOL_BIN")


def resolve_sibling_repo(name: str) -> Path:
    candidates = [
        Path("/home/zpm/autostack") / name,
        REPO_ROOT.parent / name,
        REPO_ROOT / "apps" / name,
    ]
    for c in candidates:
        if c.is_dir():
            return c
    raise FileNotFoundError(f"sibling repo {name} not found")


def parse_state_map(ev: dict) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("ACE evidence missing sessions")
    pkg_states = sessions[0].get("package_states") or []
    if not pkg_states:
        raise AssertionError("ACE evidence missing package_states[0]")
    raw = pkg_states[0]
    return dict(raw) if isinstance(raw, dict) else {k: v for k, v in raw}


class WaylandHarness:
    """Shared isolated headless Weston compositor for ACE UI verification."""

    def __init__(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="acs-disc-wl-"))
        os.chmod(self.tmp_dir, 0o700)
        self.socket = f"wayland-acs-disc-{os.getpid()}"
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(self.tmp_dir)
        self.proc = subprocess.Popen(
            ["weston", "--backend=headless", f"--socket={self.socket}", "--no-config"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        sock_path = self.tmp_dir / self.socket
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if sock_path.exists():
                break
            if self.proc.poll() is not None:
                out = self.proc.stdout.read().decode("utf-8", errors="replace") if self.proc.stdout else ""
                raise RuntimeError(f"weston exited early ({self.proc.returncode}): {out}")
            time.sleep(0.02)
        if not sock_path.exists():
            self.close()
            raise RuntimeError("weston headless socket did not appear")

    def run_ace(
        self,
        *,
        app_root: Path,
        entry: Path,
        script: str = "",
        hold_ms: int = 3500,
        min_frames: int = 2,
    ) -> dict:
        tool = resolve_auto_ui_tool()
        ev_dir = Path(tempfile.mkdtemp(prefix="acs-disc-ev-", dir=str(self.tmp_dir)))
        ev_path = ev_dir / "evidence.json"
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(self.tmp_dir)
        env["WAYLAND_DISPLAY"] = self.socket
        env["AUTO_UI_ENGINE"] = "ace"
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_TICK_INTERVAL_MS"] = "50"
        env["ICED_BACKEND"] = "tiny-skia"
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)

        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(entry)],
            cwd=str(app_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0 or not ev_path.is_file():
            raise AssertionError(
                f"ACE run failed for {entry} (rc={proc.returncode})\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        return json.loads(ev_path.read_text(encoding="utf-8"))

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)


_WL: WaylandHarness | None = None


def get_wayland() -> WaylandHarness:
    global _WL
    if _WL is None:
        _WL = WaylandHarness()
    return _WL


def run_eval_status(catalog: Path, state_obj: dict, ctx_obj: dict) -> dict:
    desktop = resolve_ui_desktop()
    with tempfile.TemporaryDirectory(prefix="acs-eval-") as td:
        td_path = Path(td)
        state_p = td_path / "state.json"
        ctx_p = td_path / "ctx.json"
        state_p.write_text(json.dumps(state_obj), encoding="utf-8")
        ctx_p.write_text(json.dumps(ctx_obj), encoding="utf-8")
        proc = subprocess.run(
            [
                str(desktop),
                "--acs-eval-status",
                "--catalog",
                str(catalog),
                "--state",
                str(state_p),
                "--context",
                str(ctx_p),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            raise AssertionError(f"ui-desktop --acs-eval-status failed: {proc.stderr}\n{proc.stdout}")
        return json.loads(proc.stdout)


class TestAcsLocalStates(unittest.TestCase):
    """V-01: Two accounts x two apps across denied, standby, not_installed, fault, stale, unknown, and rollback."""

    def test_v01_principal_version_isolation_and_zero_side_effects(self):
        cat_06 = SNAPSHOTS_DIR / "v0.6.0-rc1" / "acs-catalog.public.json"
        cat_05 = SNAPSHOTS_DIR / "v0.5.0" / "acs-catalog.public.json"

        overlay = {
            "snapshot_epoch_s": 1700000000,
            "max_age_s": 3600,
            "providers": {
                "auto-get": {
                    "installed": True,
                    "installed_version": "0.6.0",
                    "instance_state": "standby_on_demand",
                    "process_alive": True,
                },
                "auto-man": {
                    "installed": False,
                    "process_alive": False,
                },
                "auto-notes": {
                    "installed": True,
                    "installed_version": "0.6.0",
                    "instance_state": "fault",
                    "fault_reason": "notes provider exited with code 7",
                    "process_alive": False,
                },
                "auto-syslog": {
                    "installed": True,
                    "instance_state": "ready",
                    "process_alive": True,
                },
            },
            "policies": [
                {"account_id": "acct-alpha", "app_id": "app-reader", "capability_key": "downloads", "decision": "allowed"},
                {"account_id": "acct-alpha", "app_id": "app-reader", "capability_key": "notes", "decision": "allowed"},
                {"account_id": "acct-alpha", "app_id": "app-reader", "capability_key": "syslog", "decision": "allowed"},
                {
                    "account_id": "acct-alpha",
                    "app_id": "app-untrusted",
                    "capability_key": "downloads",
                    "decision": "denied_for_app",
                    "reason": "app-untrusted lacks downloads grant",
                },
                {"account_id": "acct-beta", "app_id": "app-reader", "capability_key": "syslog", "decision": "allowed"},
            ],
            "approved_logs": {
                "notes": ["[approved] notes-provider health check failed (exit 7)"],
            },
        }

        base_ctx = {
            "target_version": "0.6.0-rc1",
            "target_os": "linux",
            "target_arch": "arm64",
            "host": "ace-desktop",
            "principal_account": "acct-alpha",
            "principal_app": "app-reader",
            "now_epoch_s": 1700000100,
            "receiver_available": True,
        }

        # 1. acct-alpha / app-reader on v0.6.0-rc1
        rep_a1 = run_eval_status(cat_06, overlay, base_ctx)
        self.assertEqual(rep_a1["side_effects"], {"read_only": True, "provider_wakeups": 0, "auth_prompts": 0, "user_data_probes": 0})
        by_key = {row["capability_key"]: row for row in rep_a1["items"]}
        self.assertEqual(len(by_key), 11)
        # Standby on demand is available and NOT fault / NOT not_installed
        self.assertEqual(by_key["downloads"]["install_state"], "installed")
        self.assertEqual(by_key["downloads"]["policy_state"], "allowed")
        self.assertEqual(by_key["downloads"]["instance_state"], "standby_on_demand")
        self.assertEqual(by_key["downloads"]["settings_bucket"], "available")
        # Not installed
        self.assertEqual(by_key["install"]["install_state"], "not_installed")
        self.assertEqual(by_key["install"]["instance_state"], "not_applicable")
        self.assertEqual(by_key["install"]["settings_bucket"], "needs_attention")
        # Fault
        self.assertEqual(by_key["notes"]["install_state"], "installed")
        self.assertEqual(by_key["notes"]["instance_state"], "fault")
        self.assertEqual(by_key["notes"]["settings_bucket"], "needs_attention")
        self.assertEqual(len(by_key["notes"]["approved_logs"]), 1)
        # Missing metadata -> pending_check / unknown (never inferred from process liveness)
        self.assertEqual(by_key["quick-lookup"]["policy_state"], "pending_check")
        self.assertEqual(by_key["quick-lookup"]["install_state"], "unknown")

        # 2. Same account, second app (denied despite process_alive=True)
        ctx_a2 = dict(base_ctx, principal_app="app-untrusted")
        rep_a2 = run_eval_status(cat_06, overlay, ctx_a2)
        by_key_a2 = {row["capability_key"]: row for row in rep_a2["items"]}
        self.assertEqual(by_key_a2["downloads"]["policy_state"], "denied_for_app")
        self.assertEqual(by_key_a2["downloads"]["instance_state"], "standby_on_demand")
        self.assertEqual(by_key_a2["downloads"]["settings_bucket"], "needs_attention")
        self.assertEqual(rep_a2["side_effects"]["provider_wakeups"], 0)

        # 3. Second account (acct-beta) does not inherit acct-alpha grants
        ctx_b1 = dict(base_ctx, principal_account="acct-beta", principal_app="app-reader")
        rep_b1 = run_eval_status(cat_06, overlay, ctx_b1)
        by_key_b1 = {row["capability_key"]: row for row in rep_b1["items"]}
        self.assertEqual(by_key_b1["downloads"]["policy_state"], "pending_check")
        self.assertEqual(by_key_b1["syslog"]["policy_state"], "allowed")

        # 4. Stale snapshot marks freshness=stale and shifts available -> needs_attention
        ctx_stale = dict(base_ctx, now_epoch_s=1700010000)
        rep_stale = run_eval_status(cat_06, overlay, ctx_stale)
        self.assertEqual(rep_stale["freshness"], "stale")
        by_key_stale = {row["capability_key"]: row for row in rep_stale["items"]}
        self.assertEqual(by_key_stale["downloads"]["freshness"], "stale")
        self.assertEqual(by_key_stale["downloads"]["settings_bucket"], "needs_attention")

        # 5. Version rollback to v0.5.0 reads v0.5.0 snapshot cleanly (8 capabilities)
        ctx_v05 = dict(base_ctx, target_version="0.5.0")
        rep_v05 = run_eval_status(cat_05, overlay, ctx_v05)
        self.assertEqual(rep_v05["catalog_version"], "0.5.0")
        self.assertEqual(rep_v05["total"], 8)
        self.assertEqual(rep_v05["side_effects"]["user_data_probes"], 0)


class TestAcsRoutes(unittest.TestCase):
    """V-02: First launch, duplicate seq, switch, unknown key, injection rejection, missing receiver, legacy launch."""

    def test_v02_route_negotiation_dedup_fallback_and_receiver_delivery(self):
        desktop = resolve_ui_desktop()
        cat_06 = SNAPSHOTS_DIR / "v0.6.0-rc1" / "acs-catalog.public.json"
        nav_samples = json.loads(NAV_SAMPLES_PATH.read_text(encoding="utf-8"))
        self.assertEqual(nav_samples["schema"], "acs.navigation-samples/1")

        replay_req = {
            "registered_receivers": ["acs-studio"],
            "registered_legacy_apps": ["011-calculator", "acs-studio"],
            "requests": [
                {"protocol": "acs-route/1", "req_seq": 1, "target_app": "acs-studio", "capability_key": "downloads", "view_tab": "detail", "source": "launcher"},
                {"protocol": "acs-route/1", "req_seq": 1, "target_app": "acs-studio", "capability_key": "syslog", "view_tab": "detail", "source": "settings"},
                {"protocol": "acs-route/1", "req_seq": 2, "target_app": "acs-studio", "capability_key": "notes", "view_tab": "guides", "source": "settings"},
                {"protocol": "acs-route/1", "req_seq": 3, "target_app": "acs-studio", "capability_key": "nonexistent-capability-v99", "view_tab": "detail", "source": "managed-desktop"},
                {"protocol": "acs-route/1", "req_seq": 4, "target_app": "acs-studio", "capability_key": "downloads;rm -rf /", "view_tab": "detail", "source": "launcher"},
                {"protocol": "acs-route/1", "req_seq": 5, "target_app": "missing-studio", "capability_key": "downloads", "view_tab": "detail", "source": "settings"},
                {"protocol": "launch/1", "req_seq": 0, "target_app": "011-calculator", "capability_key": "", "view_tab": "", "source": "legacy-launcher"},
                {"protocol": "launch/1", "req_seq": 0, "target_app": "acs-studio", "capability_key": "downloads", "view_tab": "detail", "source": "legacy-launcher"},
            ],
        }

        with tempfile.TemporaryDirectory(prefix="acs-route-") as td:
            td_path = Path(td)
            req_p = td_path / "requests.json"
            log_p = td_path / "receiver.jsonl"
            req_p.write_text(json.dumps(replay_req), encoding="utf-8")

            proc = subprocess.run(
                [
                    str(desktop),
                    "--acs-route-replay",
                    "--catalog",
                    str(cat_06),
                    "--requests",
                    str(req_p),
                    "--receiver-bin",
                    sys.executable,
                    "--receiver-script",
                    str(RECEIVER_SCRIPT),
                    "--receiver-log",
                    str(log_p),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            out = json.loads(proc.stdout)
            decs = out["decisions"]
            self.assertEqual([d["outcome"] for d in decs], [
                "launched_and_routed",
                "dedup_ignored",
                "focused_and_routed",
                "fallback_catalog",
                "rejected_invalid_params",
                "receiver_missing_settings_fallback",
                "legacy_launch",
                "rejected_legacy_extra_fields",
            ])
            self.assertEqual(decs[0]["spawn_count_total"], 1)
            self.assertEqual(decs[0]["focus_count_total"], 1)
            self.assertEqual(decs[1]["focus_count_total"], 1)
            self.assertEqual(decs[2]["spawn_count_total"], 1)
            self.assertEqual(decs[2]["focus_count_total"], 2)
            self.assertEqual(decs[3]["effective_view"], "gallery")
            self.assertEqual(decs[5]["effective_view"], "settings_explanation")
            self.assertTrue(all(d["business_actions"] == 0 for d in decs))

            # Verify real test receiver captured ONLY the 4 valid deliveries (never dedup/invalid/missing)
            lines = [json.loads(ln) for ln in log_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(lines), 4)
            self.assertEqual(lines[0]["route_packet"], "1|downloads|detail|launcher")
            self.assertEqual(lines[1]["route_packet"], "2|notes|guides|settings")
            self.assertEqual(lines[2]["route_packet"], "3|nonexistent-capability-v99|gallery|managed-desktop")
            self.assertEqual(lines[3]["protocol"], "launch/1")
            self.assertEqual(lines[3]["app"], "011-calculator")
            self.assertTrue(all(rec["business_actions"] == 0 for rec in lines))


class TestAcsDesktopEntries(unittest.TestCase):
    """V-03: Submodule health check + real ACE input on Settings & Launcher (downloads, clipboard, syslog, legacy)."""

    def test_v03a_submodule_health_and_settings_capabilities_panel(self):
        # 1. Submodule detector self-test (and live scan if main checkout apps are populated)
        sub_proc = subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "check-app-submodules.sh"), "--self-test"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(sub_proc.returncode, 0, sub_proc.stdout + sub_proc.stderr)

        # 2. Verify Settings `AcsCapabilitiesPage` real ACE input (filter + search + Studio jump + zero side effects)
        settings_root = resolve_sibling_repo("auto-os-config") / "auto"
        wl = get_wayland()

        ev_filter = wl.run_ace(
            app_root=settings_root,
            entry=settings_root / "src" / "front" / "acs_capabilities.at",
            script=(
                "2:send:0:SetFilter:available,"
                "4:send:0:SetSearch:下载,"
                "6:send:0:OpenInStudio:downloads"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st = parse_state_map(ev_filter)
        self.assertEqual(st["side_effect_count"], 0)
        self.assertEqual(st["filter_bucket"], "available")
        self.assertEqual(st["visible_keys"], "downloads")
        self.assertEqual(st["last_route_target"], "acs-studio")
        self.assertEqual(st["last_route_key"], "downloads")
        self.assertEqual(st["last_route_view"], "detail")
        self.assertTrue(st["acs_route_cmd"].startswith("acs.route/1\t1\tacs-studio\tdownloads\tdetail\tsettings"))

        # Needs Attention filter + missing receiver fallback keeps Settings explanation
        ev_fallback = wl.run_ace(
            app_root=settings_root,
            entry=settings_root / "src" / "front" / "acs_capabilities.at",
            script=(
                "2:send:0:SetFilter:needs_attention,"
                "4:send:0:SetReceiverPresent:absent,"
                "6:send:0:OpenInStudio:notes"
            ),
            hold_ms=3000,
            min_frames=2,
        )
        st_fb = parse_state_map(ev_fallback)
        self.assertEqual(st_fb["side_effect_count"], 0)
        self.assertIn("notes", st_fb["visible_keys"])
        self.assertNotIn("downloads", st_fb["visible_keys"])
        self.assertEqual(st_fb["last_route_view"], "settings_explanation")
        self.assertIn("not installed", st_fb["fallback_notice"])

    def test_v03b_launcher_capability_search_downloads_and_clipboard(self):
        launcher_root = resolve_sibling_repo("auto-launcher")
        wl = get_wayland()

        for query, exp_key in [("下载", "downloads"), ("剪贴板", "clipboard")]:
            with self.subTest(query=query):
                ev = wl.run_ace(
                    app_root=launcher_root,
                    entry=launcher_root / "src" / "front" / "app.at",
                    script=f"2:send:0:Open,4:send:0:SetQ:{query},6:send:0:Pick",
                    hold_ms=2500,
                    min_frames=2,
                )
                st = parse_state_map(ev)
                self.assertEqual(st["last_route_target"], "acs-studio")
                self.assertEqual(st["last_route_key"], exp_key)
                self.assertEqual(st["last_route_view"], "detail")
                self.assertEqual(st["acs_route_cmd"], f"acs.route/1\t1\tacs-studio\t{exp_key}\tdetail\tlauncher")
                self.assertEqual(st["__desktop_cmd"], "")
                self.assertEqual(st["launch_seq"], 0)

    def test_v03c_launcher_syslog_and_legacy_launch_preserved(self):
        launcher_root = resolve_sibling_repo("auto-launcher")
        wl = get_wayland()

        ev_log = wl.run_ace(
            app_root=launcher_root,
            entry=launcher_root / "src" / "front" / "app.at",
            script="2:send:0:Open,4:send:0:SetQ:日志,6:send:0:Pick",
            hold_ms=2500,
            min_frames=2,
        )
        st_log = parse_state_map(ev_log)
        self.assertEqual(st_log["last_route_target"], "acs-studio")
        self.assertEqual(st_log["last_route_key"], "syslog")
        self.assertEqual(st_log["last_route_view"], "detail")
        self.assertEqual(st_log["acs_route_cmd"], "acs.route/1\t1\tacs-studio\tsyslog\tdetail\tlauncher")
        self.assertEqual(st_log["__desktop_cmd"], "")
        self.assertEqual(st_log["launch_seq"], 0)

        ev_leg = wl.run_ace(
            app_root=launcher_root,
            entry=launcher_root / "src" / "front" / "app.at",
            script="2:send:0:Open,4:send:0:SetQ:calculator,6:send:0:Pick",
            hold_ms=2500,
            min_frames=2,
        )
        st_leg = parse_state_map(ev_leg)
        self.assertEqual(st_leg["__desktop_cmd"], "launch\t011-calculator")
        self.assertEqual(st_leg["launch_seq"], 1)
        self.assertEqual(st_leg["acs_route_cmd"], "")


CASE_MAP = {
    "states": [TestAcsLocalStates],
    "routes": [TestAcsRoutes],
    "desktop": [TestAcsDesktopEntries],
    "all": [TestAcsLocalStates, TestAcsRoutes, TestAcsDesktopEntries],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run auto-os PLAN-115 (ACS-16B) verification suite.")
    parser.add_argument("--case", choices=tuple(CASE_MAP.keys()), default="all")
    args = parser.parse_args(argv)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in CASE_MAP[args.case]:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    timings: list[tuple[str, float, str]] = []
    t0 = time.perf_counter()

    class TimedResult(unittest.TextTestResult):
        def startTest(self, test):
            self._t0 = time.perf_counter()
            super().startTest(test)

        def addSuccess(self, test):
            timings.append((test.id(), time.perf_counter() - self._t0, "PASS"))
            super().addSuccess(test)

        def addFailure(self, test, err):
            timings.append((test.id(), time.perf_counter() - self._t0, "FAIL"))
            super().addFailure(test, err)

        def addError(self, test, err):
            timings.append((test.id(), time.perf_counter() - self._t0, "ERROR"))
            super().addError(test, err)

    try:
        runner = unittest.TextTestRunner(verbosity=2, resultclass=TimedResult)
        result = runner.run(suite)
    finally:
        if _WL is not None:
            _WL.close()

    total_dt = time.perf_counter() - t0
    print("\n--- Per-case timing summary (<=10.000s gate) ---")
    overruns = 0
    for cid, dt, status in timings:
        gate = "OK" if dt <= 10.0 else "OVERRUN"
        if dt > 10.0:
            overruns += 1
        print(f"  {status:5s} {dt:7.4f}s [{gate}] {cid}")
    print(f"Total ({args.case}): {total_dt:.4f}s, executed={len(timings)}, overruns={overruns}")

    return 0 if (result.wasSuccessful() and overruns == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
