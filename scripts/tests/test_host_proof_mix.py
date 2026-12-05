#!/usr/bin/env python3
"""PLAN-064 B-HOST + B-PROOF (V-OS-A-MIN) + V-MIX acceptance suite for auto-os.

Exercises the stamped candidate `ui-desktop.exe` in
`D:/autostack/plan-artifacts/plan-064/auto-os/build/debug/`:
  1. `test_01_v_os_a_min_proof`:
     - `ui-desktop.exe --ace-min ace.hello.min --ace-evidence ...`
     - `ui-desktop.exe --ace-min ace.counter.min --ace-evidence ...`
     - `ui-desktop.exe --ace-min ace.counter.min --ace-window --hold-ms 9000 --ace-evidence ...`
     - Negative: `ui-desktop.exe --ace-min ace.unknown.min` (named refusal)
  2. `test_02_v_host_dual_app_and_negative_gates`:
     - `ui-desktop.exe --apps-dir ... --ace-launch 011-calculator,012-clock --ace-probe-activate 011-calculator --ace-probe-close 011-calculator --ace-probe-reopen --ace-evidence ...`
     - Negative engine check: `--apps-dir ... --ace-launch 012-clock --ace-engine vm`
     - Negative tampered digest check: `AUTO_OS_ACE_CANDIDATE_MANIFEST=<tampered>`
  3. `test_03_v_mix_heterogeneous_apps`:
     - `ui-desktop.exe --apps-dir ... --ace-launch 012-clock,011-calculator,auto-term --ace-probe-close 011-calculator --ace-evidence ...`
  4. `test_04_candidate_script_rqhost`:
     - `pwsh -File scripts/desktop.ps1 -Track iced -CandidateDir <CANDIDATE_DIR> -ExtraArgs ...` with `AUTO_DESKTOP_RQHOST=1`
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

OS_ROOT = pathlib.Path(__file__).resolve().parents[2]
CANDIDATE_DIR = pathlib.Path(
    os.environ.get(
        "AUTO_OS_CANDIDATE_DIR",
        r"D:\autostack\plan-artifacts\plan-064\auto-os\build\debug",
    )
)
DEFAULT_AUTO_UI_ROOT = pathlib.Path(
    os.environ.get("AUTO_UI_ROOT", r"D:\autostack\.wt\os-064\auto-ui")
)
DEFAULT_AUTO_LANG_ROOT = pathlib.Path(
    os.environ.get("AUTO_LANG_ROOT", r"D:\autostack\.wt\os-064\auto-lang")
)


def base_env(tmp_dir: pathlib.Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    for key in (
        "AUTO_DESKTOP_RQHOST",
        "AUTO_DESKTOP_HOLE",
        "AUTO_OS_ACE_ENGINE",
        "AUTO_OS_ACE_CANDIDATE_MANIFEST",
    ):
        env.pop(key, None)
    env["AUTO_OS_ROOT"] = str(OS_ROOT)
    env["AUTO_UI_ROOT"] = str(DEFAULT_AUTO_UI_ROOT)
    env["AUTO_LANG_ROOT"] = str(DEFAULT_AUTO_LANG_ROOT)
    env["AUTO_BIN"] = str(CANDIDATE_DIR / "auto.exe")
    env["AUTO_UI_TOOL_BIN"] = str(CANDIDATE_DIR / "auto-ui-tool.exe")
    env["AUTO_OUTPROC_STDERR"] = "1"
    env["AUTO_VM_STORAGE_FILE"] = str(tmp_dir / "storage.json")
    env["AUTOOS_DESKTOP_CONFIG"] = str(tmp_dir / "desktop-config.at")
    if extra:
        env.update(extra)
    return env


def run_desktop(
    exe: pathlib.Path,
    args: list[str],
    *,
    env: dict[str, str],
    cwd: pathlib.Path = OS_ROOT,
    timeout: int = 90,
) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as out_f, tempfile.TemporaryFile(
        "w+", encoding="utf-8", errors="replace"
    ) as err_f:
        proc = subprocess.run(
            [str(exe), *args],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
            timeout=timeout,
        )
        out_f.seek(0)
        err_f.seek(0)
        return subprocess.CompletedProcess(
            proc.args, proc.returncode, out_f.read(), err_f.read()
        )


class HostProofMixTests(unittest.TestCase):
    desktop_exe: pathlib.Path
    tool_exe: pathlib.Path
    tmp_dir: pathlib.Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.desktop_exe = CANDIDATE_DIR / "ui-desktop.exe"
        cls.tool_exe = CANDIDATE_DIR / "auto-ui-tool.exe"
        if not cls.desktop_exe.is_file():
            raise FileNotFoundError(f"ui-desktop.exe not found: {cls.desktop_exe}")
        if not cls.tool_exe.is_file():
            raise FileNotFoundError(f"auto-ui-tool.exe not found: {cls.tool_exe}")
        cls.tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix="os-064-host-proof-"))

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "tmp_dir", None) and cls.tmp_dir.exists():
            shutil.rmtree(cls.tmp_dir, ignore_errors=True)

    def test_01_v_os_a_min_proof(self) -> None:
        env = base_env(self.tmp_dir)

        hello_ev = self.tmp_dir / "hello.json"
        r_hello = run_desktop(
            self.desktop_exe,
            ["--ace-min", "ace.hello.min", "--ace-evidence", str(hello_ev)],
            env=env,
        )
        self.assertEqual(
            r_hello.returncode,
            0,
            f"ace.hello.min failed:\nstdout={r_hello.stdout}\nstderr={r_hello.stderr}",
        )
        self.assertTrue(hello_ev.is_file(), "hello.json evidence not written")
        hello_data = json.loads(hello_ev.read_text(encoding="utf-8"))
        self.assertEqual(hello_data["candidate"]["id"], "ace.hello.min")
        self.assertEqual(hello_data["candidate"]["engine"], "av")
        self.assertEqual(len(hello_data["candidate"]["blake3"]), 64)
        self.assertEqual(len(hello_data["probes"]), 3)
        self.assertEqual(hello_data["headless"]["host_close"]["poll_after_close"], -2)
        self.assertEqual(hello_data["frames_rendered_total"], 0)

        counter_ev = self.tmp_dir / "counter.json"
        r_counter = run_desktop(
            self.desktop_exe,
            ["--ace-min", "ace.counter.min", "--ace-evidence", str(counter_ev)],
            env=env,
        )
        self.assertEqual(
            r_counter.returncode,
            0,
            f"ace.counter.min failed:\nstdout={r_counter.stdout}\nstderr={r_counter.stderr}",
        )
        self.assertTrue(counter_ev.is_file(), "counter.json evidence not written")
        counter_data = json.loads(counter_ev.read_text(encoding="utf-8"))
        self.assertEqual(counter_data["candidate"]["id"], "ace.counter.min")
        self.assertIs(counter_data["headless"]["engine_face"], True)
        self.assertEqual(
            counter_data["headless"]["final_states"],
            [["i0", [["count", "Int(2)"]]], ["i1", [["count", "Int(1)"]]]],
        )
        self.assertEqual(counter_data["headless"]["host_close"]["poll_after_close"], -2)
        self.assertGreaterEqual(counter_data["headless"]["reopen_last"]["generation"], 2)

        win_ev = self.tmp_dir / "counter_win.json"
        r_win = run_desktop(
            self.desktop_exe,
            [
                "--ace-min",
                "ace.counter.min",
                "--ace-window",
                "--hold-ms",
                "9000",
                "--ace-evidence",
                str(win_ev),
            ],
            env=env,
        )
        self.assertEqual(
            r_win.returncode,
            0,
            f"ace.counter.min --ace-window failed:\nstdout={r_win.stdout}\nstderr={r_win.stderr}",
        )
        self.assertTrue(win_ev.is_file(), "counter_win.json evidence not written")
        win_data = json.loads(win_ev.read_text(encoding="utf-8"))
        self.assertGreaterEqual(win_data["window"]["frames_rendered"], 4)
        applied_values = [
            a.get("value", "")
            for s in win_data["window"]["sessions"]
            for a in s.get("applied", [])
        ]
        self.assertIn("2", applied_values)

        r_bad = run_desktop(
            self.desktop_exe,
            ["--ace-min", "ace.unknown.min"],
            env=env,
        )
        self.assertNotEqual(r_bad.returncode, 0)
        self.assertIn("ace-min", r_bad.stderr)

    def test_02_v_host_dual_app_and_negative_gates(self) -> None:
        host_ev = self.tmp_dir / "host_dual.json"
        env = base_env(self.tmp_dir)

        r_dual = run_desktop(
            self.desktop_exe,
            [
                "--apps-dir",
                str(OS_ROOT / "apps"),
                "--ace-launch",
                "011-calculator,012-clock",
                "--ace-probe-activate",
                "011-calculator",
                "--ace-probe-close",
                "011-calculator",
                "--ace-probe-reopen",
                "--ace-evidence",
                str(host_ev),
                "--ace-probe-timeout-ms",
                "45000",
            ],
            env=env,
            timeout=90,
        )
        self.assertEqual(
            r_dual.returncode,
            0,
            f"dual ace-launch failed:\nstdout={r_dual.stdout}\nstderr={r_dual.stderr}",
        )
        self.assertTrue(host_ev.is_file(), "host_dual.json evidence not written")
        ev = json.loads(host_ev.read_text(encoding="utf-8"))
        self.assertIs(ev["pass"], True, ev)
        self.assertEqual(ev["engine"], "ace", ev)
        self.assertIs(ev["all_docked"], True, ev)
        self.assertIs(ev["isolated_processes_windows_slots"], True, ev)
        self.assertIs(ev["activate_ok"], True, ev)
        self.assertIs(ev["close_reclaim_ok"], True, ev)
        self.assertIs(ev["reopen_ok"], True, ev)
        self.assertEqual(len(ev["docked"]), 2, ev)

        # Negative engine check: no legacy VM fallback
        vm_ev = self.tmp_dir / "vm_refuse.json"
        r_vm = run_desktop(
            self.desktop_exe,
            [
                "--apps-dir",
                str(OS_ROOT / "apps"),
                "--ace-launch",
                "012-clock",
                "--ace-engine",
                "vm",
                "--ace-evidence",
                str(vm_ev),
                "--ace-probe-timeout-ms",
                "3000",
            ],
            env=env,
            timeout=30,
        )
        self.assertNotEqual(r_vm.returncode, 0)
        self.assertIn("ace-dispatch:", r_vm.stderr)
        self.assertIn("非 ACE 车道", r_vm.stderr)
        self.assertNotIn("ace dispatched app=", r_vm.stderr)
        self.assertNotIn("launch_app(inproc)", r_vm.stderr)

        # Negative tampered digest check
        manifest = json.loads((CANDIDATE_DIR / "ace-candidate.json").read_text(encoding="utf-8"))
        manifest["artifacts"]["auto-ui-tool.exe"] = "0" * 64
        bad_manifest = self.tmp_dir / "bad-candidate.json"
        bad_manifest.write_text(json.dumps(manifest), encoding="utf-8")
        tamper_env = base_env(
            self.tmp_dir, {"AUTO_OS_ACE_CANDIDATE_MANIFEST": str(bad_manifest)}
        )
        tamper_ev = self.tmp_dir / "tamper_refuse.json"
        r_tamper = run_desktop(
            self.desktop_exe,
            [
                "--apps-dir",
                str(OS_ROOT / "apps"),
                "--ace-launch",
                "012-clock",
                "--ace-evidence",
                str(tamper_ev),
                "--ace-probe-timeout-ms",
                "3000",
            ],
            env=tamper_env,
            timeout=30,
        )
        self.assertNotEqual(r_tamper.returncode, 0)
        self.assertIn("身份失配", r_tamper.stderr)
        self.assertIn("ace-dispatch:", r_tamper.stderr)
        self.assertNotIn("ace dispatched app=", r_tamper.stderr)

    def test_03_v_mix_heterogeneous_apps(self) -> None:
        mix_ev = self.tmp_dir / "mix.json"
        env = base_env(self.tmp_dir)
        r_mix = run_desktop(
            self.desktop_exe,
            [
                "--apps-dir",
                str(OS_ROOT / "apps"),
                "--ace-launch",
                "012-clock,011-calculator,auto-term",
                "--ace-probe-close",
                "011-calculator",
                "--ace-evidence",
                str(mix_ev),
                "--ace-probe-timeout-ms",
                "45000",
            ],
            env=env,
            timeout=90,
        )
        self.assertEqual(
            r_mix.returncode,
            0,
            f"V-MIX ace-launch failed:\nstdout={r_mix.stdout}\nstderr={r_mix.stderr}",
        )
        self.assertTrue(mix_ev.is_file(), "mix.json evidence not written")
        ev = json.loads(mix_ev.read_text(encoding="utf-8"))
        self.assertIs(ev["pass"], True, ev)
        self.assertIs(ev["all_docked"], True, ev)
        self.assertIs(ev["isolated_processes_windows_slots"], True, ev)
        self.assertIs(ev["close_reclaim_ok"], True, ev)
        self.assertEqual(len(ev["docked"]), 3, ev)

    def test_04_candidate_script_rqhost(self) -> None:
        rq_ev = self.tmp_dir / "rqhost.json"
        env = base_env(
            self.tmp_dir,
            {
                "DESKTOP_OS_ROOT": str(OS_ROOT),
                "AUTO_DESKTOP_RQHOST": "1",
            },
        )
        script = OS_ROOT / "scripts" / "desktop.ps1"
        ps_cmd = (
            f"& '{str(script).replace(chr(39), chr(39)*2)}' "
            f"-Track iced -CandidateDir '{str(CANDIDATE_DIR).replace(chr(39), chr(39)*2)}' "
            f"-ExtraArgs @('--ace-launch','012-clock,011-calculator','--ace-probe-close','012-clock',"
            f"'--ace-probe-reopen','--ace-evidence','{str(rq_ev).replace(chr(39), chr(39)*2)}',"
            f"'--ace-probe-timeout-ms','45000')"
        )
        r_rq = subprocess.run(
            ["pwsh", "-NoProfile", "-Command", ps_cmd],
            cwd=str(OS_ROOT),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        self.assertEqual(
            r_rq.returncode,
            0,
            f"desktop.ps1 -CandidateDir failed:\nstdout={r_rq.stdout}\nstderr={r_rq.stderr}",
        )
        self.assertIn("[desktop] mode=candidate track=iced", r_rq.stdout)
        self.assertIn("[private-rqhost]", r_rq.stderr)
        self.assertIn("ready=true", r_rq.stderr)
        self.assertNotIn("private rqhost teardown failed", r_rq.stderr)
        self.assertTrue(rq_ev.is_file(), "rqhost.json evidence not written")
        ev = json.loads(rq_ev.read_text(encoding="utf-8"))
        self.assertIs(ev["pass"], True, ev)
        self.assertIs(ev["all_docked"], True, ev)
        self.assertIs(ev["close_reclaim_ok"], True, ev)
        self.assertIs(ev["reopen_ok"], True, ev)


if __name__ == "__main__":
    unittest.main()
