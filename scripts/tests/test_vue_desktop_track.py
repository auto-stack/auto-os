#!/usr/bin/env python3
"""PLAN-064 V-HOST / B-ASSEMBLY: Permanent verification suite for desktop Vue track.

Covers:
1. `scripts/desktop.ps1 -Track vue -DryRun -CandidateDir <CANDIDATE_DIR>`:
   verifies candidate binary binding (`auto.exe`, `auto-ui-tool.exe`), `AUTO_LANG_ROOT`,
   and `examples/desktop-host` entry resolution.
2. `scripts/desktop.ps1 -Track vue -CandidateDir <CANDIDATE_DIR>` live launch:
   verifies HTTP 200 serving of the Vite desktop shell, freshly generated
   `apps-registry.ts` containing migrated active AutoOS apps and excluding retired
   `kanban`, and clean process-tree teardown.
3. `AUTO_UI_ACE_VUE=1` SFC generation & typecheck (`auto.exe build -r vue`):
   verifies `examples/desktop-host`, multi-file product app `apps/auto-minesweeper`
   (including zero `,,` in `App.vue`), and fail-closed refusal on invalid `.at` source.
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

OS_ROOT = Path(__file__).resolve().parents[2]
APPS_ROOT = Path(os.environ.get("AUTO_OS_APPS_ROOT", str(OS_ROOT)))
CANDIDATE_DIR = Path(
    os.environ.get(
        "AUTO_OS_CANDIDATE_DIR",
        str(OS_ROOT / ".auto" / "ace-candidate"),
    )
)
AUTO_LANG_ROOT = Path(os.environ.get("AUTO_LANG_ROOT", str(OS_ROOT.parent / "auto-lang")))
AUTO_EXE = CANDIDATE_DIR / "auto.exe"
TOOL_EXE = CANDIDATE_DIR / "auto-ui-tool.exe"


def kill_tree(pid: int) -> None:
    subprocess.run(
        ["taskkill", "/T", "/F", "/PID", str(pid)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )


def port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


class VueDesktopTrackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not AUTO_EXE.is_file() or not TOOL_EXE.is_file():
            raise RuntimeError(f"Missing candidate binaries in {CANDIDATE_DIR}")
        if not (AUTO_LANG_ROOT / "examples" / "desktop-host").is_dir():
            raise RuntimeError(f"Missing desktop-host under {AUTO_LANG_ROOT}")

    def test_01_desktop_ps1_vue_dryrun(self) -> None:
        proc = subprocess.run(
            [
                "pwsh",
                "-NoProfile",
                "-File",
                str(OS_ROOT / "scripts" / "desktop.ps1"),
                "-Track",
                "vue",
                "-DryRun",
                "-CandidateDir",
                str(CANDIDATE_DIR),
            ],
            cwd=str(OS_ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        out = proc.stdout
        self.assertIn("mode=candidate track=vue", out)
        self.assertIn(f"auto={AUTO_EXE}", out)
        self.assertIn(f"tool={TOOL_EXE}", out)
        self.assertIn("desktop-host run=", out)
        self.assertIn("run --desktop", out)

    def test_02_desktop_ps1_vue_live_host_and_registry(self) -> None:
        import json as _json

        desktop_host_vue = AUTO_LANG_ROOT / "examples" / "desktop-host" / "gen" / "front" / "vue"
        registry_ts = desktop_host_vue / "src" / "apps-registry.ts"
        selected_apps = {
            "038-minesweeper": "auto-minesweeper",
        }
        full_manifest = _json.loads((OS_ROOT / "apps.manifest").read_text(encoding="utf-8"))
        filtered_manifest = {
            "apps": [a for a in full_manifest["apps"] if a["id"] in selected_apps]
        }

        last_err = ""
        for attempt in range(2):
            if registry_ts.is_file():
                registry_ts.unlink()
            with tempfile.TemporaryDirectory(prefix="p064-vue-live-") as tmp:
                tmp_path = Path(tmp)
                temp_os = tmp_path / "os"
                (temp_os / "apps").mkdir(parents=True)
                (temp_os / "scripts").mkdir(parents=True)
                shutil.copy2(OS_ROOT / "scripts" / "desktop.ps1", temp_os / "scripts" / "desktop.ps1")
                (temp_os / "apps.manifest").write_text(
                    _json.dumps(filtered_manifest, indent=2), encoding="utf-8"
                )
                for repo_dir in selected_apps.values():
                    shutil.copytree(
                        APPS_ROOT / "apps" / repo_dir,
                        temp_os / "apps" / repo_dir,
                        ignore=shutil.ignore_patterns(".git", "gen", "node_modules", "target"),
                    )

                out_log = tmp_path / "stdout.log"
                err_log = tmp_path / "stderr.log"
                env = os.environ.copy()
                env["DESKTOP_OS_ROOT"] = str(temp_os)
                env["AUTO_DESKTOP_APPS_EXTRA"] = ""

                with out_log.open("w", encoding="utf-8") as fout, err_log.open("w", encoding="utf-8") as ferr:
                    proc = subprocess.Popen(
                        [
                            "pwsh",
                            "-NoProfile",
                            "-File",
                            str(OS_ROOT / "scripts" / "desktop.ps1"),
                            "-Track",
                            "vue",
                            "-CandidateDir",
                            str(CANDIDATE_DIR),
                        ],
                        cwd=str(OS_ROOT),
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=fout,
                        stderr=ferr,
                    )
                    detected_port = 3000
                    html_body = ""
                    try:
                        deadline = time.monotonic() + 60.0
                        ansi_re = re.compile(r"\x1b\[[0-9;]*m")
                        while time.monotonic() < deadline:
                            if proc.poll() is not None:
                                break
                            txt = (
                                out_log.read_text(encoding="utf-8", errors="replace")
                                + "\n"
                                + err_log.read_text(encoding="utf-8", errors="replace")
                            )
                            txt = ansi_re.sub("", txt)
                            m = re.search(r"http://(?:localhost|127\.0\.0\.1):(\d+)", txt)
                            if m:
                                detected_port = int(m.group(1))
                            if port_open("127.0.0.1", detected_port):
                                try:
                                    with urllib.request.urlopen(
                                        f"http://127.0.0.1:{detected_port}/", timeout=2.0
                                    ) as resp:
                                        if resp.status == 200:
                                            html_body = resp.read().decode("utf-8", errors="replace")
                                            break
                                except (urllib.error.URLError, OSError):
                                    pass
                            time.sleep(0.5)
                    finally:
                        kill_tree(proc.pid)
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.kill()

                    for _ in range(20):
                        if not port_open("127.0.0.1", detected_port):
                            break
                        time.sleep(0.25)

                stdout_txt = out_log.read_text(encoding="utf-8", errors="replace")
                stderr_txt = err_log.read_text(encoding="utf-8", errors="replace")
                if '<div id="app">' in html_body:
                    break
                last_err = f"STDOUT:\n{stdout_txt[-800:]}\nSTDERR:\n{stderr_txt[-800:]}"
                if "tool host closed the control stream" in stderr_txt and attempt == 0:
                    continue
                self.fail(f"Vue desktop host did not serve HTTP 200 HTML:\n{last_err}")

        self.assertIn('<div id="app">', html_body, last_err)
        self.assertFalse(
            port_open("127.0.0.1", detected_port),
            f"Port {detected_port} remained open after teardown",
        )
        self.assertTrue(registry_ts.is_file(), "apps-registry.ts was not generated")
        reg_src = registry_ts.read_text(encoding="utf-8")
        for app_id in selected_apps:
            self.assertIn(f'"{app_id}"', reg_src, f"missing {app_id} in apps-registry.ts")
        self.assertNotIn('"kanban"', reg_src, "retired kanban must not be in apps-registry.ts")
        if os.name == "nt":
            ms_app_vue = desktop_host_vue / "src" / "apps" / "038-minesweeper" / "App.vue"
            self.assertTrue(ms_app_vue.is_file(), f"missing {ms_app_vue}")
            self.assertIn("a2x_rt", ms_app_vue.read_text(encoding="utf-8"))

    def test_03_ace_vue_sfc_generation_and_negative_control(self) -> None:
        env = os.environ.copy()
        env["AUTO_BIN"] = str(AUTO_EXE)
        env["AUTO_UI_TOOL_BIN"] = str(TOOL_EXE)
        env["AUTO_UI_ACE_VUE"] = "1"

        def run_build_with_retry(cwd: Path, timeout_s: int) -> subprocess.CompletedProcess:
            for attempt in range(2):
                p = subprocess.run(
                    [str(AUTO_EXE), "build", "-r", "vue"],
                    cwd=str(cwd),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_s,
                )
                if p.returncode == 0:
                    return p
                if "tool host closed the control stream" in (p.stderr or "") and attempt == 0:
                    continue
                return p
            return p

        # 3a. examples/desktop-host ACE-Vue build
        with tempfile.TemporaryDirectory(prefix="p064-ace-vue-dh-") as tmp:
            dst = Path(tmp) / "desktop-host"
            shutil.copytree(
                AUTO_LANG_ROOT / "examples" / "desktop-host",
                dst,
                ignore=shutil.ignore_patterns("gen", "node_modules", "target", "*.png"),
            )
            p1 = run_build_with_retry(dst, 60)
            self.assertEqual(p1.returncode, 0, p1.stderr + p1.stdout)

        # 3b. Multi-file product app (apps/auto-minesweeper) ACE-Vue build + vue-tsc + vite build
        with tempfile.TemporaryDirectory(prefix="p064-ace-vue-ms-") as tmp:
            dst = Path(tmp) / "auto-minesweeper"
            shutil.copytree(
                APPS_ROOT / "apps" / "auto-minesweeper",
                dst,
                ignore=shutil.ignore_patterns(".git", "gen", "node_modules", "target"),
            )
            p2 = run_build_with_retry(dst, 90)
            self.assertEqual(p2.returncode, 0, p2.stderr + p2.stdout)
            app_vue = dst / "gen" / "front" / "vue" / "src" / "App.vue"
            self.assertTrue(app_vue.is_file())
            self.assertNotIn(",,", app_vue.read_text(encoding="utf-8"))

            # 3c. Negative control: invalid .at syntax under AUTO_UI_ACE_VUE=1 must fail closed
            (dst / "src" / "front" / "app.at").write_text("widget Broken {\n  <<<\n}\n", encoding="utf-8")
            p_neg = subprocess.run(
                [str(AUTO_EXE), "build", "-r", "vue"],
                cwd=str(dst),
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            self.assertNotEqual(p_neg.returncode, 0, "invalid .at must fail closed under AUTO_UI_ACE_VUE=1")

    def test_04_windows_default_ace_vue_and_retired_knob(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows-only default ACE Vue retirement check")
        with tempfile.TemporaryDirectory(prefix="p1275-default-vue-") as tmp:
            dst = Path(tmp) / "auto-minesweeper"
            shutil.copytree(
                APPS_ROOT / "apps" / "auto-minesweeper",
                dst,
                ignore=shutil.ignore_patterns(".git", "gen", "node_modules", "target"),
            )
            env_default = os.environ.copy()
            env_default.pop("AUTO_UI_ACE_VUE", None)
            env_default.pop("AUTO_ACE_CANDIDATE", None)
            env_default["AUTO_BIN"] = str(AUTO_EXE)
            env_default["AUTO_UI_TOOL_BIN"] = str(TOOL_EXE)
            p_def = subprocess.run(
                [str(AUTO_EXE), "build", "-r", "vue"],
                cwd=str(dst),
                env=env_default,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            self.assertEqual(p_def.returncode, 0, p_def.stderr + p_def.stdout)
            rt_mjs = dst / "gen" / "front" / "vue" / "src" / "a2x_rt.mjs"
            self.assertTrue(rt_mjs.is_file(), "Windows default vue build must emit a2x_rt.mjs")

            env_retired = env_default.copy()
            env_retired["AUTO_UI_ACE_VUE"] = "0"
            p_ret = subprocess.run(
                [str(AUTO_EXE), "build", "-r", "vue"],
                cwd=str(dst),
                env=env_retired,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            self.assertNotEqual(p_ret.returncode, 0)
            self.assertIn("ace.vue/legacy-retired", p_ret.stderr + p_ret.stdout)


if __name__ == "__main__":
    unittest.main()
