"""ACE acceptance tests for `039-syslog` (`D:/autostack/auto-os/apps/auto-syslog`).

Exercises the real `auto-ui-tool --internal-vm-exec-ace` single-file component lane:
- cold boot mock seed (3 lines) + DemoLine generation & level cycling
- level filtering (ToggleLevel), keyword search (SetQ), pause/resume backlog (TogglePause), row selection (Select)
- multi-instance state isolation and negative `AUTO_UI_ENGINE=vm` refusal
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ENTRY = REPO_ROOT / "src" / "front" / "app.at"
DEFAULT_TOOL = pathlib.Path(
    r"D:\autostack\plan-artifacts\plan-064\auto-os\build\debug\auto-ui-tool.exe"
)


def resolve_tool_bin() -> pathlib.Path:
    env_bin = os.environ.get("AUTO_UI_ACE_BIN") or os.environ.get("AUTO_UI_TOOL_BIN")
    if env_bin:
        p = pathlib.Path(env_bin)
        if not p.is_file():
            raise FileNotFoundError(f"AUTO_UI_TOOL_BIN not found: {p}")
        return p
    if DEFAULT_TOOL.is_file():
        return DEFAULT_TOOL
    raise FileNotFoundError(
        f"auto-ui-tool.exe not found at {DEFAULT_TOOL}; set AUTO_UI_TOOL_BIN"
    )


def component_states(ev: dict, instance: int = 0) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("evidence missing sessions")
    st = sessions[0].get("package_states") or sessions[0].get("states") or []
    if instance >= len(st):
        raise AssertionError(f"missing states[{instance}] (len={len(st)})")
    return dict(st[instance])


def dispatch_messages(ev: dict, instance: int = 0) -> list[str]:
    logs = ev.get("dispatch_log") or []
    return [
        entry.get("msg", "")
        for entry in logs
        if entry.get("instance") == instance
    ]


def run_ace_syslog(
    *,
    script: str = "",
    hold_ms: int = 15000,
    min_frames: int = 4,
    tick_ms: int = 100,
    instances: int = 1,
    engine: str = "ace",
    expect_ok: bool = True,
) -> tuple[subprocess.CompletedProcess[str], dict | None]:
    tool = resolve_tool_bin()
    tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix="auto-syslog-ace-"))
    ev_path = tmp_dir / "evidence.json"
    try:
        env = os.environ.copy()
        env["AUTO_UI_ENGINE"] = engine
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_TICK_INTERVAL_MS"] = str(tick_ms)
        env["AUTO_UI_INSTANCES"] = str(instances)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)

        res = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(APP_ENTRY)],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if expect_ok and res.returncode != 0:
            raise AssertionError(
                f"auto-ui-tool failed (rc={res.returncode})\n"
                f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
            )
        ev = (
            json.loads(ev_path.read_text(encoding="utf-8"))
            if ev_path.is_file()
            else None
        )
        return res, ev
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


class AutoSyslogAceAcceptanceTests(unittest.TestCase):
    def test_host_snapshot_recovers_after_pause_and_retains_tail(self) -> None:
        rows = "\n".join(f"{i}\t12:00:00\tinfo\thost\tline {i}" for i in range(401))
        _, ev = run_ace_syslog(
            script=(
                "2:send:0:HostSnapshot:0\t12:00:00\tinfo\thost\told,"
                "4:send:0:TogglePause,"
                f"6:send:0:HostSnapshot:{rows},8:send:0:TogglePause"
            ),
            hold_ms=29000,
            min_frames=15,
            tick_ms=110,
        )
        state = component_states(ev)
        self.assertEqual(state["hosted"], "1")
        self.assertEqual(state["total"], 401)
        self.assertEqual(state["n"], 400)
        self.assertEqual(state["pending"], 0)
        self.assertEqual(state["paused"], "0")

    def test_01_init_and_demo_line_generation(self) -> None:
        _, ev = run_ace_syslog(
            script="1:send:0:DemoLine,2:send:0:DemoLine,3:send:0:Select:0",
            hold_ms=15000,
            min_frames=6,
            tick_ms=100,
        )
        self.assertIsNotNone(ev)
        msgs = dispatch_messages(ev, 0)
        self.assertIn("DemoLine", msgs)
        self.assertIn("Select", msgs)
        s0 = component_states(ev, 0)
        self.assertEqual(s0.get("total"), 5)
        self.assertEqual(s0.get("n"), 5)
        self.assertEqual(s0.get("demo_n"), 2)
        self.assertEqual(s0.get("sel"), 0)
        self.assertIn("12:00:01", s0.get("sel_text", ""))

    def test_02_level_filter_search_and_pause_resume(self) -> None:
        _, ev = run_ace_syslog(
            script=(
                "1:send:0:ToggleLevel:info,"
                "2:send:0:SetQ:handler,"
                "3:send:0:TogglePause,"
                "4:send:0:DemoLine,"
                "5:send:0:TogglePause"
            ),
            hold_ms=15000,
            min_frames=7,
            tick_ms=100,
        )
        self.assertIsNotNone(ev)
        s0 = component_states(ev, 0)
        self.assertEqual(s0.get("f_info"), "0")
        self.assertEqual(s0.get("q"), "handler")
        self.assertEqual(s0.get("paused"), "0")
        self.assertEqual(s0.get("pending"), 0)
        self.assertEqual(s0.get("total"), 4)
        self.assertEqual(s0.get("n"), 1)

    def test_03_multi_instance_isolation(self) -> None:
        _, ev = run_ace_syslog(
            script="1:send:1:TogglePause,2:send:1:ToggleLevel:error,3:send:1:SetQ:kernel",
            hold_ms=15000,
            min_frames=5,
            tick_ms=100,
            instances=2,
        )
        self.assertIsNotNone(ev)
        s0 = component_states(ev, 0)
        s1 = component_states(ev, 1)
        self.assertEqual(s0.get("paused"), "0")
        self.assertEqual(s0.get("f_error"), "1")
        self.assertEqual(s0.get("q"), "")
        self.assertEqual(s1.get("paused"), "1")
        self.assertEqual(s1.get("f_error"), "0")
        self.assertEqual(s1.get("q"), "kernel")

    def test_04_vm_engine_refusal(self) -> None:
        res, _ = run_ace_syslog(
            hold_ms=2000,
            min_frames=2,
            engine="vm",
            expect_ok=False,
        )
        self.assertNotEqual(res.returncode, 0)


if __name__ == "__main__":
    unittest.main()
