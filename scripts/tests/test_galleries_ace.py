#!/usr/bin/env python3
"""PLAN-064 B-ASSEMBLY: Permanent verification suite for both gallery containers.

Covers:
1. `widgets-gallery` (`render: "vm"`): ACE AV package execution (`AUTO_UI_ENGINE=ace`),
   verifying `engine=package`, `node=App`, `errors=[]`, `frames_rendered >= 1`, and
   real rendered widget catalog entries in `frames[0]["texts"]`.
2. `widgets-gallery` negative control: `AUTO_UI_ENGINE=vm` must fail closed.
3. `ui-gallery` (`render: "vue"`): registry consistency (`pac.at`, `registry.at`,
   `demos-registry.ts`) and real Vue production build (`vite build` -> `dist/index.html`).
4. `ui-gallery` negative control: `AUTO_UI_ENGINE=vm` must fail closed.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

OS_ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_DIR = Path(
    os.environ.get(
        "AUTO_OS_CANDIDATE_DIR",
        r"D:\autostack\plan-artifacts\plan-064\auto-os\build\debug",
    )
)
TOOL_EXE = CANDIDATE_DIR / "auto-ui-tool.exe"


class GalleryContainerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not TOOL_EXE.is_file():
            raise RuntimeError(f"Missing prepared candidate tool: {TOOL_EXE}")

    def test_01_widgets_gallery_ace_av_renders_catalog(self) -> None:
        wg_root = OS_ROOT / "widgets-gallery"
        entry = wg_root / "src" / "front" / "app.at"
        self.assertTrue(entry.is_file())

        with tempfile.TemporaryDirectory(prefix="p064-wg-ace-") as tmp:
            ev_path = Path(tmp) / "evidence.json"
            env = os.environ.copy()
            env["AUTO_UI_ENGINE"] = "ace"
            env["AUTO_UI_INSTANCES"] = "1"
            env["AUTO_UI_HOLD_MS"] = "45000"
            env["AUTO_UI_MIN_FRAMES"] = "1"
            env["AUTO_UI_TICK_INTERVAL_MS"] = "10"
            env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
            env.pop("AUTO_UI_SCRIPT", None)

            proc = subprocess.run(
                [str(TOOL_EXE), "--internal-vm-exec-ace", str(entry)],
                cwd=str(wg_root),
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"widgets-gallery ACE AV failed:\n{proc.stderr}\n{proc.stdout}",
            )
            self.assertTrue(ev_path.is_file(), "missing evidence.json")
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
            self.assertEqual(ev.get("engine"), "package")
            self.assertEqual(ev.get("node"), "App")
            self.assertEqual(ev.get("errors"), [])
            self.assertGreaterEqual(ev.get("frames_rendered", 0), 1)
            texts = set((ev.get("frames") or [{}])[0].get("texts") or [])
            for expected_label in (
                "Accordion",
                "Dialog",
                "Tabs",
                "DataTable",
                "LineChart",
                "Navigation",
                "Overlay",
                "Charts",
            ):
                self.assertIn(expected_label, texts, f"missing catalog label {expected_label!r}")

    def test_02_widgets_gallery_vm_refused(self) -> None:
        wg_root = OS_ROOT / "widgets-gallery"
        entry = wg_root / "src" / "front" / "app.at"
        env = os.environ.copy()
        env["AUTO_UI_ENGINE"] = "vm"
        proc = subprocess.run(
            [str(TOOL_EXE), "--internal-vm-exec-ace", str(entry)],
            cwd=str(wg_root),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        self.assertNotEqual(proc.returncode, 0, "legacy vm engine must be refused")

    def test_03_ui_gallery_vue_production_build_and_registry(self) -> None:
        ug_root = OS_ROOT / "ui-gallery"
        pac = (ug_root / "pac.at").read_text(encoding="utf-8")
        self.assertIn('render: "vue"', pac)

        reg_at = (ug_root / "src" / "front" / "registry.at").read_text(encoding="utf-8")
        demos_ts = (ug_root / "src" / "demos-registry.ts").read_text(encoding="utf-8")
        for demo_id in ("002-counter", "011-calculator", "015-notes"):
            self.assertIn(demo_id, reg_at)
        for demo_id in ("001-helloworld", "002-counter"):
            self.assertIn(demo_id, demos_ts)

        vue_dir = ug_root / "gen" / "front" / "vue"
        self.assertTrue((vue_dir / "node_modules").is_dir(), "ui-gallery node_modules missing")
        dist_index = vue_dir / "dist" / "index.html"
        if dist_index.is_file():
            dist_index.unlink()

        proc = subprocess.run(
            ["pnpm", "--dir", str(vue_dir), "run", "build"],
            cwd=str(OS_ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=True,
            timeout=180,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"ui-gallery vue build failed:\n{proc.stderr}\n{proc.stdout}",
        )
        self.assertTrue(dist_index.is_file(), "ui-gallery dist/index.html not produced")
        html = dist_index.read_text(encoding="utf-8")
        self.assertIn('<div id="app"></div>', html)

    def test_04_ui_gallery_vm_refused(self) -> None:
        ug_root = OS_ROOT / "ui-gallery"
        entry = ug_root / "src" / "front" / "app.at"
        env = os.environ.copy()
        env["AUTO_UI_ENGINE"] = "vm"
        proc = subprocess.run(
            [str(TOOL_EXE), "--internal-vm-exec-ace", str(entry)],
            cwd=str(ug_root),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        self.assertNotEqual(proc.returncode, 0, "legacy vm engine must be refused")


if __name__ == "__main__":
    unittest.main()
