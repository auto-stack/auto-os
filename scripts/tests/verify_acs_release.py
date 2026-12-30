#!/usr/bin/env python3
"""Joint release verification suite for auto-os PLAN-116 (ACS-RC · v0.6 ACS Studio Delivery).

Usage:
  python3 scripts/tests/verify_acs_release.py --case assembly
  python3 scripts/tests/verify_acs_release.py --case installed
  python3 scripts/tests/verify_acs_release.py --case parity
  python3 scripts/tests/verify_acs_release.py --case recovery
  python3 scripts/tests/verify_acs_release.py --case all
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import socketserver
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
RELEASE_DIR = REPO_ROOT / "release" / "acs" / "v0.6.0-rc1"
FREEZE_PATH = RELEASE_DIR / "rc-freeze.json"
RC_PUBLIC_PATH = RELEASE_DIR / "acs-catalog.public.json"
RC_INTERNAL_PATH = RELEASE_DIR / "acs-catalog.internal.json"
RC_SHA256_PATH = RELEASE_DIR / "acs-catalog.public.sha256"
FIXTURES_DIR = SCRIPTS_DIR / "tests" / "fixtures" / "acs"
V05_SNAPSHOT = FIXTURES_DIR / "snapshots" / "v0.5.0" / "acs-catalog.public.json"
RECEIVER_SCRIPT = SCRIPTS_DIR / "tests" / "acs_route_receiver.py"

sys.path.insert(0, str(SCRIPTS_DIR))
import build_acs_catalog as acs  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_sibling_repo(name: str) -> Path:
    if name == "auto-lang" and os.environ.get("AUTO_LANG_REPO"):
        p = Path(os.environ["AUTO_LANG_REPO"])
        if p.is_dir():
            return p
    candidates = [
        Path("/home/zpm/autostack") / name,
        REPO_ROOT.parent / name,
        REPO_ROOT / "apps" / name,
    ]
    for c in candidates:
        if c.is_dir():
            return c
    raise FileNotFoundError(f"sibling repo `{name}` not found")


def resolve_ui_desktop() -> Path:
    env_bin = os.environ.get("AUTO_OS_DESKTOP_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    candidates = [
        REPO_ROOT / "target" / "debug" / "ui-desktop",
        Path("/home/zpm/autostack/plan-artifacts/plan-116/target/debug/ui-desktop"),
        Path("/home/zpm/autostack/auto-os/target/debug/ui-desktop"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "ui-desktop binary not found; build os-desktop or set AUTO_OS_DESKTOP_BIN"
    )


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
    raise FileNotFoundError("auto-ui-tool binary not found; set AUTO_UI_TOOL_BIN")


def resolve_node() -> Path:
    env_bin = os.environ.get("AUTO_NODE_BIN")
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)
    found = shutil.which("node")
    if found:
        return Path(found)
    for c in (
        Path("/usr/lib/chatgpt/resources/node"),
        Path("/home/zpm/.zcode/cli/node-fallback/v1/node"),
        Path("/home/zpm/autostack/plan-artifacts/plan-041/toolbin/node"),
        Path("/usr/local/bin/node"),
        Path("/usr/bin/node"),
    ):
        if c.is_file():
            return c
    raise FileNotFoundError("node binary not found; set AUTO_NODE_BIN")


def parse_state_map(ev: dict) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("ACE evidence missing sessions")
    pkg_states = sessions[0].get("package_states") or []
    if not pkg_states:
        raise AssertionError("ACE evidence missing package_states[0]")
    raw = pkg_states[0]
    return dict(raw) if isinstance(raw, dict) else {k: v for k, v in raw}


def make_minimal_x86_64_elf() -> bytes:
    """Create a valid minimal 64-byte little-endian ELF64 x86_64 ET_DYN header for pre-spawn gate tests."""
    e_ident = bytes([
        0x7F, ord("E"), ord("L"), ord("F"),
        2,  # ELFCLASS64
        1,  # ELFDATA2LSB
        1,  # EV_CURRENT
        0, 0, 0, 0, 0, 0, 0, 0, 0,
    ])
    # e_type=3 (ET_DYN), e_machine=0x3e (EM_X86_64), e_version=1
    rest = struct.pack("<HHIQQQIHHHHHH", 3, 0x003E, 1, 0, 0, 0, 0, 64, 0, 0, 0, 0, 0)
    data = e_ident + rest
    assert len(data) == 64
    return data


def chmod_tree_readonly(root: Path) -> None:
    for p in sorted(root.rglob("*"), reverse=True):
        mode = p.stat().st_mode
        p.chmod(mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    root_mode = root.stat().st_mode
    root.chmod(root_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def chmod_tree_writable(root: Path) -> None:
    if not root.exists():
        return
    try:
        root.chmod(root.stat().st_mode | stat.S_IWUSR | stat.S_IXUSR)
    except OSError:
        pass
    for p in sorted(root.rglob("*")):
        try:
            extra = stat.S_IWUSR | (stat.S_IXUSR if p.is_dir() else 0)
            p.chmod(p.stat().st_mode | extra)
        except OSError:
            pass


def build_clean_installed_studio_bundle(
    parent_dir: Path,
    *,
    readonly: bool = True,
) -> Path:
    """Assemble a clean installed ACS Studio tree with zero docs/, dev paths, or symlinks."""
    studio_src = REPO_ROOT / "apps" / "auto-acs-studio"
    if not (studio_src / "pac.at").is_file():
        studio_src = resolve_sibling_repo("auto-acs-studio")

    dst = parent_dir / "acs-studio"
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(studio_src / "pac.at", dst / "pac.at")
    for rel in ("src", "resources", "vendor"):
        shutil.copytree(studio_src / rel, dst / rel)

    for sib in ("auto-get", "auto-lookup"):
        sib_repo = resolve_sibling_repo(sib)
        src_comp = sib_repo / "src" / "front" / "components"
        dst_comp = parent_dir / sib / "src" / "front" / "components"
        if not dst_comp.exists():
            shutil.copytree(src_comp, dst_comp)

    if readonly:
        chmod_tree_readonly(dst)
    return dst


def build_a2r_linux_pkg_fixture(
    root: Path,
    *,
    app_id: str = "acs-studio",
    render_modes: list[str] | None = None,
    services: list[str] | None = None,
) -> tuple[Path, Path, Path]:
    """Create a read-only A2R package tree + independent release manifest matching linux_pkg.rs."""
    if render_modes is None:
        render_modes = ["independent", "rq"]
    if services is None:
        services = []

    packages_root = root / "packages"
    pkg_dir = packages_root / app_id
    bin_dir = pkg_dir / "bin"
    apps_dir = pkg_dir / "share" / "applications"
    bin_dir.mkdir(parents=True, exist_ok=True)
    apps_dir.mkdir(parents=True, exist_ok=True)

    elf_name = f"autonix-{app_id}"
    elf_path = bin_dir / elf_name
    elf_bytes = make_minimal_x86_64_elf()
    elf_path.write_bytes(elf_bytes)
    elf_path.chmod(0o755)
    elf_sha = hashlib.sha256(elf_bytes).hexdigest()

    desktop_path = apps_dir / f"{elf_name}.desktop"
    desktop_path.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ACS Studio\n"
        f"Exec={elf_name}\n"
        f"X-AutoOS-AppId={app_id}\n"
        "X-AutoOS-Engine=a2r\n",
        encoding="utf-8",
    )

    source_sha = sha256_file(RC_PUBLIC_PATH)
    manifest_obj = {
        "schema": "auto.app/1",
        "app_id": app_id,
        "engine": "a2r",
        "entry": f"bin/{elf_name}",
        "arch": "x86_64",
        "abi": "x86_64-unknown-linux-gnu.2.42",
        "render_modes": render_modes,
        "services": services,
        "source_sha256": source_sha,
        "elf_sha256": elf_sha,
    }
    manifest_bytes = (json.dumps(manifest_obj, indent=2) + "\n").encode("utf-8")
    manifest_path = pkg_dir / "package-manifest.json"
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

    release_obj = {
        "schema": "auto.release/1",
        "app_id": app_id,
        "manifest_sha256": manifest_sha,
        "source_sha256": source_sha,
        "elf_sha256": elf_sha,
        "entry": f"bin/{elf_name}",
        "arch": "x86_64",
        "abi": "x86_64-unknown-linux-gnu.2.42",
        "render_modes": render_modes,
        "services": services,
        "signature_status": "digest-only-unsigned-m3-w2",
    }
    release_path = root / f"{app_id}.release.json"
    release_path.write_text(json.dumps(release_obj, indent=2) + "\n", encoding="utf-8")
    return packages_root, pkg_dir, release_path


class WaylandHarness:
    """Shared isolated headless Weston compositor for fast native ACE checks."""

    def __init__(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="acs-rc-wl-"))
        os.chmod(self.tmp_dir, 0o700)
        self.socket = f"wayland-acs-rc-{os.getpid()}"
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
                out = (
                    self.proc.stdout.read().decode("utf-8", errors="replace")
                    if self.proc.stdout
                    else ""
                )
                raise RuntimeError(f"weston exited early ({self.proc.returncode}): {out}")
            time.sleep(0.02)
        if not sock_path.exists():
            self.close()
            raise RuntimeError("weston headless socket did not appear")

    def run_studio(
        self,
        *,
        app_root: Path,
        script: str = "",
        env_extra: dict[str, str] | None = None,
        hold_ms: int = 3000,
        min_frames: int = 2,
    ) -> dict:
        tool = resolve_auto_ui_tool()
        ev_dir = Path(tempfile.mkdtemp(prefix="acs-rc-ev-", dir=str(self.tmp_dir)))
        ev_path = ev_dir / "evidence.json"
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(self.tmp_dir)
        env["WAYLAND_DISPLAY"] = self.socket
        env["AUTO_UI_ENGINE"] = "ace"
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_TICK_INTERVAL_MS"] = "20"
        env["ICED_BACKEND"] = "tiny-skia"
        # Strict offline isolation: clear proxy & daemon endpoints
        for k in (
            "AUTO_GET_DAEMON",
            "NOTES_DAEMON",
            "WORK_ITEMS_DAEMON",
            "http_proxy",
            "https_proxy",
            "HTTP_PROXY",
            "HTTPS_PROXY",
        ):
            env.pop(k, None)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)
        if env_extra:
            env.update(env_extra)

        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(app_root / "src" / "front" / "app.at")],
            cwd=str(app_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0 or not ev_path.is_file():
            raise AssertionError(
                f"ACE run failed for {app_root} (rc={proc.returncode})\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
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
    with tempfile.TemporaryDirectory(prefix="acs-rc-eval-") as td:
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
            raise AssertionError(
                f"ui-desktop --acs-eval-status failed: {proc.stderr}\n{proc.stdout}"
            )
        return json.loads(proc.stdout)


def check_assembly_workspace(ws_root: Path) -> list[str]:
    """Gate checking manifest, pins, pac.at, and declared Brick deps before candidate entry."""
    errors: list[str] = []
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "verify-app-links.py"), "--root", str(ws_root)],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode != 0:
        errors.append(f"verify-app-links failed: {(proc.stderr + proc.stdout).strip()}")

    manifest = json.loads((ws_root / "apps.manifest").read_text(encoding="utf-8"))["apps"]
    studio = next((a for a in manifest if a.get("id") == "acs-studio"), None)
    if studio is None:
        errors.append("missing acs-studio in apps.manifest")
        return errors
    if studio.get("daemon") is not None:
        errors.append("acs-studio must not declare business daemon")
    app_dir = ws_root / studio["repo"]
    pac_path = app_dir / "pac.at"
    if not pac_path.is_file():
        errors.append(f"missing pac.at in {app_dir}")
        return errors
    pac_txt = pac_path.read_text(encoding="utf-8")
    for rel in re.findall(r'^\s*path:\s*"([^"]+)"', pac_txt, re.M):
        dep_dir = (app_dir / rel).resolve()
        if not dep_dir.is_dir():
            errors.append(f"unresolved dep in pac.at: {rel}")
    return errors


class TestAssembly(unittest.TestCase):
    """V-01 / AC-01: Registration, pins, submodule health, RC freeze, and negative assembly gates."""

    def test_v01a_real_registration_pins_submodules_and_distro_freeze(self):
        # 1. verify-app-links --metadata-only on real AutoOS repo
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "verify-app-links.py"), "--metadata-only"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["result"], "pass")
        self.assertGreaterEqual(payload["submodulesVerified"], 26)

        rc1_freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
        rc2_freeze_path = REPO_ROOT / "release" / "acs" / "v0.6.0-rc2" / "rc-freeze.json"
        active_freeze = json.loads(rc2_freeze_path.read_text(encoding="utf-8")) if rc2_freeze_path.is_file() else rc1_freeze
        studio_commit = active_freeze["repositories"]["auto-acs-studio"]["commit"]
        rc1_studio_commit = rc1_freeze["repositories"]["auto-acs-studio"]["commit"]
        freeze = rc1_freeze
        app_map = {a["id"]: a for a in payload["apps"]}
        self.assertIn("acs-studio", app_map)
        self.assertEqual(app_map["acs-studio"]["path"], "apps/auto-acs-studio")
        self.assertEqual(app_map["acs-studio"]["commit"], studio_commit)

        # 2. Check apps.manifest entry for acs-studio (no daemon, stable ports, ace launch)
        manifest = json.loads((REPO_ROOT / "apps.manifest").read_text(encoding="utf-8"))["apps"]
        studio_entry = next(a for a in manifest if a["id"] == "acs-studio")
        self.assertEqual(studio_entry["kind"], "repo")
        self.assertEqual(studio_entry["repo"], "apps/auto-acs-studio")
        self.assertEqual(studio_entry["launch"], "ace")
        self.assertEqual(studio_entry["ports"], [17860, 17861])
        self.assertEqual(studio_entry["status"], "active")
        self.assertNotIn("daemon", studio_entry)

        # 3. Display title sourced strictly from pac.at, README table updated, historical report preserved
        pac_path = REPO_ROOT / "apps" / "auto-acs-studio" / "pac.at"
        if not pac_path.is_file():
            pac_path = resolve_sibling_repo("auto-acs-studio") / "pac.at"
        pac_text = pac_path.read_text(encoding="utf-8")
        self.assertIn('name: "acs-studio"', pac_text)
        self.assertIn('title: "ACS Studio"', pac_text)
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("auto-acs-studio", readme)
        self.assertIn("17860 / 17861", readme)
        self.assertTrue((REPO_ROOT / "docs" / "reports" / "v0.6-app-import.json").is_file())

        # 4. Submodule detector self-test & apps/auto-acs-studio detached commit check if initialized
        sub_proc = subprocess.run(
            ["bash", str(SCRIPTS_DIR / "check-app-submodules.sh"), "--self-test"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(sub_proc.returncode, 0, sub_proc.stdout + sub_proc.stderr)
        sub_checkout = REPO_ROOT / "apps" / "auto-acs-studio"
        if (sub_checkout / ".git").exists():
            head = subprocess.check_output(
                ["git", "-C", str(sub_checkout), "rev-parse", "HEAD"], text=True
            ).strip()
            self.assertEqual(head, studio_commit)
            dirty = subprocess.check_output(
                ["git", "-C", str(sub_checkout), "status", "--porcelain"], text=True
            ).strip()
            self.assertEqual(dirty, "")

        # 5. Cross-check auto-os-distro v0.6 RC manifest matches rc-freeze.json
        distro = resolve_sibling_repo("auto-os-distro")
        d_proc = subprocess.run(
            [sys.executable, str(distro / "scripts" / "check-acs-studio-v06.py")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(d_proc.returncode, 0, d_proc.stdout + d_proc.stderr)
        distro_doc = json.loads(
            (distro / "software" / "acs-studio-v06.json").read_text(encoding="utf-8")
        )
        self.assertIn(distro_doc["app"]["source_commit"], (studio_commit, rc1_studio_commit))
        self.assertEqual(
            distro_doc["bundled_resources"]["catalog_v06"]["file_sha256"],
            freeze["catalog"]["public_file_sha256"],
        )

    def test_v01b_isolated_assembly_positive_and_four_negative_mutations(self):
        rc1_freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
        rc2_freeze_path = REPO_ROOT / "release" / "acs" / "v0.6.0-rc2" / "rc-freeze.json"
        active_freeze = json.loads(rc2_freeze_path.read_text(encoding="utf-8")) if rc2_freeze_path.is_file() else rc1_freeze
        studio_commit = active_freeze["repositories"]["auto-acs-studio"]["commit"]
        rc1_studio_commit = rc1_freeze["repositories"]["auto-acs-studio"]["commit"]
        freeze = rc1_freeze
        studio_repo = resolve_sibling_repo("auto-acs-studio")

        with tempfile.TemporaryDirectory(prefix="acs-asm-iso-") as td:
            ws = Path(td) / "auto-os-mini"
            ws.mkdir()
            subprocess.run(["git", "-C", str(ws), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(ws), "config", "user.email", "rc@autoos.local"], check=True)
            subprocess.run(["git", "-C", str(ws), "config", "user.name", "RC Test"], check=True)

            # Minimal valid historical report + syslog + single real acs-studio submodule
            (ws / "docs" / "reports").mkdir(parents=True)
            (ws / "docs" / "reports" / "v0.6-app-import.json").write_text(
                json.dumps({"apps": [], "existingSubmodules": []}), encoding="utf-8"
            )
            (ws / "apps" / "auto-syslog").mkdir(parents=True)
            (ws / "apps" / "auto-syslog" / "pac.at").write_text('name: "syslog"\n', encoding="utf-8")

            # Clone studio at pinned commit + mirror sibling Brick packages for pac.at dep check
            sub_dst = ws / "apps" / "auto-acs-studio"
            subprocess.run(
                ["git", "clone", "-q", "--no-hardlinks", str(studio_repo), str(sub_dst)],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(sub_dst), "checkout", "-q", "--detach", studio_commit],
                check=True,
            )
            subprocess.run(
                [
                    "git", "-C", str(sub_dst), "remote", "set-url", "origin",
                    "https://github.com/auto-stack/auto-acs-studio.git",
                ],
                check=True,
            )
            for sib in ("auto-get", "auto-lookup"):
                shutil.copytree(
                    resolve_sibling_repo(sib) / "src" / "front" / "components",
                    ws / "apps" / sib / "src" / "front" / "components",
                )

            (ws / ".gitmodules").write_text(
                '[submodule "apps/auto-acs-studio"]\n'
                "\tpath = apps/auto-acs-studio\n"
                "\turl = https://github.com/auto-stack/auto-acs-studio.git\n"
                "\tbranch = main\n",
                encoding="utf-8",
            )
            manifest_base = {
                "apps": [
                    {
                        "id": "039-syslog",
                        "repo": "apps/auto-syslog",
                        "kind": "local",
                        "ports": [17800],
                        "status": "active",
                        "launch": "ace",
                    },
                    {
                        "id": "acs-studio",
                        "repo": "apps/auto-acs-studio",
                        "kind": "repo",
                        "ports": [17860, 17861],
                        "status": "active",
                        "launch": "ace",
                    },
                ]
            }
            pins_base = {
                "schema": "autoos-app-pins/1",
                "historical_import_report": "docs/reports/v0.6-app-import.json",
                "retired": [],
                "submodules": [
                    {
                        "name": "auto-acs-studio",
                        "id": "acs-studio",
                        "path": "apps/auto-acs-studio",
                        "repo": "apps/auto-acs-studio",
                        "url": "https://github.com/auto-stack/auto-acs-studio.git",
                        "commit": studio_commit,
                    }
                ],
            }
            (ws / "apps.manifest").write_text(json.dumps(manifest_base, indent=2), encoding="utf-8")
            (ws / "apps.pins.json").write_text(json.dumps(pins_base, indent=2), encoding="utf-8")
            subprocess.run(
                [
                    "git", "-C", str(ws), "update-index", "--add", "--cacheinfo",
                    f"160000,{studio_commit},apps/auto-acs-studio",
                ],
                check=True,
            )

            # Positive full assembly check (without --metadata-only!)
            self.assertEqual(check_assembly_workspace(ws), [])

            # Negative 1: Port collision (17860)
            bad_port = copy.deepcopy(manifest_base)
            bad_port["apps"][0]["ports"] = [17860]
            (ws / "apps.manifest").write_text(json.dumps(bad_port, indent=2), encoding="utf-8")
            errs_port = check_assembly_workspace(ws)
            self.assertTrue(any("Port collision 17860" in e for e in errs_port), errs_port)
            (ws / "apps.manifest").write_text(json.dumps(manifest_base, indent=2), encoding="utf-8")

            # Negative 2: Wrong pin SHA
            bad_pin = copy.deepcopy(pins_base)
            bad_pin["submodules"][0]["commit"] = "0" * 40
            (ws / "apps.pins.json").write_text(json.dumps(bad_pin, indent=2), encoding="utf-8")
            errs_pin = check_assembly_workspace(ws)
            self.assertTrue(any("Incorrect gitlink" in e for e in errs_pin), errs_pin)
            (ws / "apps.pins.json").write_text(json.dumps(pins_base, indent=2), encoding="utf-8")

            # Negative 3: Missing pac.at
            pac_backup = (sub_dst / "pac.at").read_bytes()
            (sub_dst / "pac.at").unlink()
            errs_pac = check_assembly_workspace(ws)
            self.assertTrue(any("missing pac.at" in e for e in errs_pac), errs_pac)
            (sub_dst / "pac.at").write_bytes(pac_backup)

            # Negative 4: Missing Brick dependency (lookup_brick)
            shutil.rmtree(ws / "apps" / "auto-lookup")
            errs_dep = check_assembly_workspace(ws)
            self.assertTrue(any("unresolved dep" in e and "auto-lookup" in e for e in errs_dep), errs_dep)


class TestInstalledLaunch(unittest.TestCase):
    """V-02 / AC-02: Real linux_pkg gates, desktop routing, installed Studio flows, and download isolation."""

    def test_v02a_linux_pkg_verify_only_independent_rq_and_tamper_rejection(self):
        desktop = resolve_ui_desktop()
        with tempfile.TemporaryDirectory(prefix="acs-lpkg-") as td:
            td_path = Path(td)
            pkg_roots, pkg_dir, rel_path = build_a2r_linux_pkg_fixture(td_path)
            xdg_cfg = td_path / "xdg-cfg"
            xdg_data = td_path / "xdg-data"
            env = os.environ.copy()
            env["XDG_CONFIG_HOME"] = str(xdg_cfg)
            env["XDG_DATA_HOME"] = str(xdg_data)

            # 1. Both render modes (`independent` and `rq`) pass real ui-desktop pre-spawn verifier
            for mode in ("independent", "rq"):
                with self.subTest(render_mode=mode):
                    proc = subprocess.run(
                        [
                            str(desktop),
                            "--launch-installed",
                            "acs-studio",
                            "--render-mode",
                            mode,
                            "--packages-root",
                            str(pkg_roots),
                            "--release-manifest",
                            str(rel_path),
                            "--verify-only",
                        ],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=10,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertIn(f"app_id=acs-studio render_mode={mode}", proc.stderr)
                    self.assertIn(str(xdg_cfg / "autoos" / "acs-studio"), proc.stderr)
                    self.assertIn(str(xdg_data / "autoos" / "acs-studio"), proc.stderr)

                    # Also verify --render-desktop-entry binds exact flags
                    menu = subprocess.run(
                        [
                            str(desktop),
                            "--launch-installed",
                            "acs-studio",
                            "--render-mode",
                            mode,
                            "--packages-root",
                            str(pkg_roots),
                            "--release-manifest",
                            str(rel_path),
                            "--render-desktop-entry",
                        ],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=10,
                    )
                    self.assertEqual(menu.returncode, 0, menu.stdout + menu.stderr)
                    self.assertIn(f"--launch-installed acs-studio --render-mode {mode}", menu.stdout)

            # 2. Unsupported render mode is rejected before spawn
            bad_mode = subprocess.run(
                [
                    str(desktop),
                    "--launch-installed",
                    "acs-studio",
                    "--render-mode",
                    "unknown",
                    "--packages-root",
                    str(pkg_roots),
                    "--release-manifest",
                    str(rel_path),
                    "--verify-only",
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(bad_mode.returncode, 0)
            self.assertIn("unsupported render_mode", bad_mode.stderr + bad_mode.stdout)

            # 3. Tampering ELF bytes is rejected before spawn
            (pkg_dir / "bin" / "autonix-acs-studio").write_bytes(make_minimal_x86_64_elf() + b"\x00")
            bad_elf = subprocess.run(
                [
                    str(desktop),
                    "--launch-installed",
                    "acs-studio",
                    "--render-mode",
                    "independent",
                    "--packages-root",
                    str(pkg_roots),
                    "--release-manifest",
                    str(rel_path),
                    "--verify-only",
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(bad_elf.returncode, 0)
            self.assertIn("elf_sha256 mismatch", bad_elf.stderr + bad_elf.stdout)

    def test_v02b_desktop_route_replay_for_acs_studio(self):
        desktop = resolve_ui_desktop()
        replay_req = {
            "registered_receivers": ["acs-studio"],
            "registered_legacy_apps": ["011-calculator", "acs-studio"],
            "requests": [
                {"protocol": "acs-route/1", "req_seq": 1, "target_app": "acs-studio", "capability_key": "downloads", "view_tab": "detail", "source": "launcher"},
                {"protocol": "acs-route/1", "req_seq": 1, "target_app": "acs-studio", "capability_key": "syslog", "view_tab": "detail", "source": "settings"},
                {"protocol": "acs-route/1", "req_seq": 2, "target_app": "acs-studio", "capability_key": "notes", "view_tab": "guides", "source": "settings"},
                {"protocol": "acs-route/1", "req_seq": 3, "target_app": "acs-studio", "capability_key": "unknown-rc-key", "view_tab": "detail", "source": "settings"},
                {"protocol": "acs-route/1", "req_seq": 4, "target_app": "acs-studio", "capability_key": "downloads;id", "view_tab": "detail", "source": "launcher"},
                {"protocol": "launch/1", "req_seq": 0, "target_app": "011-calculator", "capability_key": "", "view_tab": "", "source": "legacy-launcher"},
                {"protocol": "launch/1", "req_seq": 0, "target_app": "acs-studio", "capability_key": "downloads", "view_tab": "detail", "source": "legacy-launcher"},
            ],
        }
        with tempfile.TemporaryDirectory(prefix="acs-rc-route-") as td:
            req_p = Path(td) / "req.json"
            log_p = Path(td) / "recv.jsonl"
            req_p.write_text(json.dumps(replay_req), encoding="utf-8")
            proc = subprocess.run(
                [
                    str(desktop),
                    "--acs-route-replay",
                    "--catalog",
                    str(RC_PUBLIC_PATH),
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
            decs = json.loads(proc.stdout)["decisions"]
            self.assertEqual(
                [d["outcome"] for d in decs],
                [
                    "launched_and_routed",
                    "dedup_ignored",
                    "focused_and_routed",
                    "fallback_catalog",
                    "rejected_invalid_params",
                    "legacy_launch",
                    "rejected_legacy_extra_fields",
                ],
            )
            self.assertEqual(decs[2]["spawn_count_total"], 1)
            self.assertEqual(decs[2]["focus_count_total"], 2)
            self.assertEqual(decs[3]["effective_view"], "gallery")
            self.assertTrue(all(d["business_actions"] == 0 for d in decs))

    def test_v02c_installed_readonly_routes_and_draft_preservation(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-inst-nav-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            self.assertFalse((bundle / "docs").exists())

            # Launcher first launch -> edit unsaved draft -> Settings re-activate -> duplicate seq -> unknown key fallback
            ev_nav = wl.run_studio(
                app_root=bundle,
                script=(
                    "4:send:0:HandleNavPacket:1|downloads|detail|launcher,"
                    "6:send:0:HandleDraft:unsaved-rc-layout-v1,"
                    "8:send:0:HandleNavPacket:2|notes|guides|settings,"
                    "16:send:0:HandleNavPacket:2|syslog|detail|settings,"
                    "18:send:0:HandleNavPacket:3|unknown-capability-rc|detail|settings"
                ),
                hold_ms=4500,
                min_frames=2,
            )
            st_nav = parse_state_map(ev_nav)
            self.assertEqual(st_nav["st_catalog_status"], "ok")
            self.assertIn(st_nav["st_catalog_version"], ("0.6.0-rc1", "0.6.0-rc2"))
            exp_total = 21 if st_nav["st_catalog_version"] == "0.6.0-rc2" else 11
            self.assertEqual(st_nav["st_total_count"], exp_total)
            self.assertEqual(st_nav["st_selected_key"], "notes")
            self.assertEqual(st_nav["st_last_req_seq"], 3)
            self.assertEqual(st_nav["st_nav_notice"], "Duplicate request ignored (seq=2)")
            self.assertEqual(st_nav["st_active_view"], "gallery")
            self.assertIn("unknown-capability-rc", st_nav["st_unknown_key_banner"])
            self.assertIs(st_nav["st_draft_dirty"], True)
            self.assertEqual(st_nav["st_draft_summary"], "unsaved-rc-layout-v1")
            self.assertEqual(st_nav["st_user_open_count"], 0)
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)

    def test_v02d_installed_readonly_offline_five_guides_and_copy(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-inst-guides-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            # Verify all 5 integration modes exist in the bundled read-only guides catalog
            gdoc = json.loads(
                (bundle / "resources" / "guides" / "guides-catalog.json").read_text(encoding="utf-8")
            )
            dl_guide = next(g for g in gdoc["guides"] if g["capability_key"] == "downloads")
            self.assertEqual(
                set(dl_guide["modes"].keys()),
                {"service", "static_link", "dynamic_link", "ape", "ui_brick"},
            )
            ev_g = wl.run_studio(
                app_root=bundle,
                script=(
                    "3:send:0:HandlePick:downloads,"
                    "4:send:0:HandleTab:guides,"
                    "9:send:0:HandleGuideMode:ui_brick,"
                    "14:send:0:HandleCopyGuide"
                ),
                hold_ms=5500,
                min_frames=2,
            )
            st_g = parse_state_map(ev_g)
            self.assertEqual(st_g["st_guide_status"], "ok")
            self.assertEqual(st_g["st_active_guide_mode"], "ui_brick")
            self.assertIs(st_g["st_guide_runnable"], True)
            self.assertEqual(st_g["st_copy_count"], 1)
            self.assertIn("DownloadButton", st_g["st_isolated_clipboard"])
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)

    def test_v02e_installed_readonly_bricks_keyboard_reorder_and_flow_one(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-inst-brk-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            ev1 = wl.run_studio(
                app_root=bundle,
                script=(
                    "3:send:0:HandleTab:bricks,"
                    "4:send:0:HandleComposerAdd:DownloadButton,"
                    "5:send:0:HandleComposerAdd:LookupPanel,"
                    "6:send:0:HandleComposerSelect:inst-1,"
                    "7:send:0:HandleComposerMoveDown,"
                    "8:send:0:HandleFlowTemplate:screenshot_to_notify,"
                    "9:send:0:HandleFlowRunSim"
                ),
                hold_ms=6000,
                min_frames=2,
            )
            st1 = parse_state_map(ev1)
            self.assertEqual(st1["st_brick_lock_status"], "ok")
            self.assertIn("download_brick(download-brick@0.2.0/ns:downloads)", st1["st_brick_verified_packages"])
            self.assertIn("lookup_brick(lookup-brick@0.2.0/ns:lookup)", st1["st_brick_verified_packages"])
            self.assertEqual(st1["st_brick_layout_order"], "inst-2@sidebar,inst-1@toolbar")
            self.assertEqual(st1["st_sim_status"], "completed")
            self.assertEqual(st1["st_sim_steps_executed"], 4)
            self.assertEqual(st1["st_real_side_effects"], 0)
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)

    def test_v02f_installed_readonly_flows_two_and_three(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-inst-flw-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            ev2 = wl.run_studio(
                app_root=bundle,
                script=(
                    "3:send:0:HandleTab:bricks,"
                    "4:send:0:HandleFlowTemplate:lookup_to_notes,"
                    "5:send:0:HandleFlowRunSim,"
                    "6:send:0:HandleFlowTemplate:download_to_reveal,"
                    "7:send:0:HandleFlowRunSim"
                ),
                hold_ms=6000,
                min_frames=2,
            )
            st2 = parse_state_map(ev2)
            self.assertEqual(st2["st_flow_template_id"], "download_to_reveal")
            self.assertEqual(st2["st_sim_status"], "completed")
            self.assertEqual(st2["st_sim_steps_executed"], 2)
            self.assertEqual(st2["st_sim_run_count"], 2)
            self.assertEqual(st2["st_real_side_effects"], 0)
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)

    def test_v02g_installed_draft_roundtrip_and_independent_download_survives_studio_close(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-inst-dl-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            user_data = td / "xdg-data" / "autoos" / "acs-studio"
            user_data.mkdir(parents=True)
            draft_file = user_data / "rc-mixed-draft.json"

            # Spin up an isolated local loopback HTTP server with barrier events so the
            # independent download stays genuinely in-flight across BOTH Studio closes.
            payload = (b"ACS-RC-INDEPENDENT-DOWNLOAD-PAYLOAD-0123456789ABCDEF" * 2560)
            expected_dl_sha = hashlib.sha256(payload).hexdigest()
            dl_out = td / "independent-download.bin"
            dl_started = threading.Event()
            allow_finish = threading.Event()

            class BarrierDownloadHandler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    split_at = 16384
                    self.wfile.write(payload[:split_at])
                    self.wfile.flush()
                    dl_started.set()
                    allow_finish.wait(timeout=15.0)
                    self.wfile.write(payload[split_at:])
                    self.wfile.flush()

                def log_message(self, fmt, *args):
                    pass

            httpd = socketserver.TCPServer(("127.0.0.1", 0), BarrierDownloadHandler)
            port = httpd.server_address[1]
            srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            srv_thread.start()

            # Start independent download worker in a separate session before launching Studio
            dl_worker_code = (
                "import urllib.request, pathlib, sys; "
                "data = urllib.request.urlopen(sys.argv[1], timeout=18).read(); "
                "pathlib.Path(sys.argv[2]).write_bytes(data)"
            )
            dl_proc = subprocess.Popen(
                [sys.executable, "-c", dl_worker_code, f"http://127.0.0.1:{port}/blob", str(dl_out)],
                start_new_session=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            try:
                self.assertTrue(
                    dl_started.wait(timeout=5.0),
                    "independent download did not start streaming before Studio launch",
                )
                self.assertIsNone(dl_proc.poll(), "download must be active before Studio opens")

                # Session 1: Export mixed draft from read-only installed Studio and close Studio
                ev_exp = wl.run_studio(
                    app_root=bundle,
                    script=(
                        "2:send:0:HandleTab:bricks,"
                        "3:send:0:HandleComposerAdd:FpDownloadButton,"
                        "4:send:0:HandleFlowTemplate:lookup_to_notes,"
                        f"6:send:0:HandleDraftExport:{draft_file}"
                    ),
                    hold_ms=3000,
                    min_frames=8,
                )
                self.assertEqual(parse_state_map(ev_exp)["st_draft_status"], "exported")
                self.assertTrue(draft_file.is_file())
                exported = json.loads(draft_file.read_text(encoding="utf-8"))
                self.assertEqual(exported["schema"], "acs.studio.draft/1")
                self.assertEqual(exported["draft_kind"], "mixed")
                self.assertIsNone(
                    dl_proc.poll(),
                    "independent download must still be running after Studio Session 1 closed",
                )

                # Session 2: Restart installed Studio, import draft, close Studio again
                ev_imp = wl.run_studio(
                    app_root=bundle,
                    script=f"2:send:0:HandleTab:bricks,3:send:0:HandleDraftImport:{draft_file}",
                    hold_ms=2500,
                    min_frames=2,
                )
                st_imp = parse_state_map(ev_imp)
                self.assertEqual(st_imp["st_draft_status"], "imported")
                self.assertEqual(st_imp["st_brick_layout_order"], "inst-1@toolbar")
                self.assertEqual(st_imp["st_sim_run_count"], 0)
                self.assertIsNone(
                    dl_proc.poll(),
                    "independent download must still be running after Studio Session 2 closed",
                )

                # Release the remaining payload chunks after both Studio sessions exited
                allow_finish.set()
                out, err = dl_proc.communicate(timeout=5)
                self.assertEqual(dl_proc.returncode, 0, f"independent download failed: {err}")
                self.assertTrue(dl_out.is_file())
                self.assertEqual(sha256_file(dl_out), expected_dl_sha)
            finally:
                allow_finish.set()
                if dl_proc.poll() is None:
                    dl_proc.kill()
                httpd.shutdown()
                httpd.server_close()
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)


class TestParity(unittest.TestCase):
    """V-03 / AC-03: Deterministic independent rebuild & 4-consumer public field parity."""

    def test_v03a_independent_rebuild_matches_frozen_digest_and_release_gate(self):
        freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
        input_path = REPO_ROOT / freeze["catalog"]["input_path"]
        self.assertEqual(sha256_file(input_path), freeze["catalog"]["input_sha256"])

        with tempfile.TemporaryDirectory(prefix="acs-rc-rebuild-") as td:
            td_p = Path(td)
            pub_out = td_p / "acs-catalog.public.json"
            int_out = td_p / "acs-catalog.internal.json"
            sha_out = td_p / "acs-catalog.public.sha256"

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "build_acs_catalog.py"),
                    "--input",
                    str(input_path),
                    "--public-out",
                    str(pub_out),
                    "--internal-out",
                    str(int_out),
                    "--sha256-out",
                    str(sha_out),
                    "--allow-fixture",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(pub_out.read_bytes(), RC_PUBLIC_PATH.read_bytes())
            self.assertEqual(int_out.read_bytes(), RC_INTERNAL_PATH.read_bytes())
            self.assertEqual(sha256_file(pub_out), freeze["catalog"]["public_file_sha256"])

            # Verify strict release gate without --allow-fixture rejects fixture data_class
            proc_strict = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "build_acs_catalog.py"),
                    "--input",
                    str(input_path),
                    "--public-out",
                    str(td_p / "strict.json"),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(proc_strict.returncode, 0)
            self.assertIn("fixture data_class rejected", proc_strict.stderr)

            # Verify a real data_class="release" input builds cleanly without --allow-fixture
            rel_raw = json.loads(input_path.read_text(encoding="utf-8"))
            rel_raw["data_class"] = "release"
            rel_in = td_p / "release-class-input.json"
            rel_in.write_text(json.dumps(rel_raw, indent=2), encoding="utf-8")
            proc_rel = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "build_acs_catalog.py"),
                    "--input",
                    str(rel_in),
                    "--public-out",
                    str(td_p / "release-class.public.json"),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc_rel.returncode, 0, proc_rel.stdout + proc_rel.stderr)

    def test_v03b_four_consumer_public_field_parity(self):
        freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
        want_file_sha = freeze["catalog"]["public_file_sha256"]
        want_content_sha = freeze["catalog"]["public_content_sha256"]

        # Consumer 1: Official AutoOS RC snapshot
        os_pub = acs.load_and_verify_public_catalog(
            RC_PUBLIC_PATH,
            expected_version="0.6.0-rc1",
            expected_file_sha256=want_file_sha,
        )
        self.assertEqual(os_pub["integrity"]["content_sha256"], want_content_sha)

        # Consumer 2: AutoLang EN/ZH Website pinned catalog + real website loader projection
        lang_repo = resolve_sibling_repo("auto-lang")
        web_root = lang_repo / "website"
        web_snap = web_root / "content" / "acs-catalog" / "v0.6.0-rc1" / "acs-catalog.public.json"
        self.assertEqual(sha256_file(web_snap), want_file_sha)
        self.assertTrue((web_root / "os" / "capabilities.md").is_file())
        self.assertTrue((web_root / "zh" / "os" / "capabilities.md").is_file())

        node_code = (
            "import { loadPinnedCatalogBundle } from './scripts/acs-catalog.mjs'; "
            "const b = loadPinnedCatalogBundle('./content/acs-catalog'); "
            "const v = b.versions.find(x => x.version === '0.6.0-rc1'); "
            "console.log(JSON.stringify(v));"
        )
        node_proc = subprocess.run(
            [str(resolve_node()), "--input-type=module", "-e", node_code],
            cwd=str(web_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(node_proc.returncode, 0, node_proc.stdout + node_proc.stderr)
        web_proj = json.loads(node_proc.stdout)
        self.assertEqual(web_proj["file_sha256"], want_file_sha)
        self.assertEqual(web_proj["content_sha256"], want_content_sha)

        # Compare website projected items against AutoOS project_for_website item-by-item
        os_web_proj = acs.project_for_website(os_pub)
        self.assertEqual(len(web_proj["items"]), len(os_web_proj["items"]))
        for w_item, o_item in zip(web_proj["items"], os_web_proj["items"]):
            for field in (
                "capability_key",
                "display_name",
                "summary",
                "category",
                "delivery_model",
                "provider",
                "app_id",
                "legacy_names",
                "limitations",
                "install_button_allowed",
            ):
                self.assertEqual(w_item[field], o_item[field], f"website drift on {o_item['capability_key']}.{field}")
            self.assertEqual(len(w_item["matrix"]), len(o_item["matrix"]))
            for wm, om in zip(w_item["matrix"], o_item["matrix"]):
                for mf in (
                    "target_os", "target_arch", "host", "operation", "contract_version",
                    "provider", "access_mode", "delivery_model", "interface_tier",
                    "support_status", "unsupported_reason", "limitations",
                ):
                    self.assertEqual(wm[mf], om[mf])

        # Consumer 3: AutoOS Settings / Desktop (`ui-desktop --acs-eval-status` across all 3 targets)
        empty_overlay = {"snapshot_epoch_s": 1700000000, "max_age_s": 3600, "providers": {}, "policies": [], "approved_logs": {}}
        for tgt in os_pub["release"]["targets"]:
            ctx = {
                "target_version": "0.6.0-rc1",
                "target_os": tgt["target_os"],
                "target_arch": tgt["target_arch"],
                "host": tgt["host"],
                "principal_account": "acct-rc",
                "principal_app": "acs-studio",
                "now_epoch_s": 1700000100,
                "receiver_available": True,
            }
            rep = run_eval_status(RC_PUBLIC_PATH, empty_overlay, ctx)
            self.assertEqual(rep["catalog_version"], "0.6.0-rc1")
            self.assertEqual(rep["side_effects"]["read_only"], True)
            self.assertEqual(rep["side_effects"]["provider_wakeups"], 0)
            os_set_proj = acs.project_for_settings(
                os_pub,
                target_os=tgt["target_os"],
                target_arch=tgt["target_arch"],
                host=tgt["host"],
            )
            rep_by_key = {row["capability_key"]: row for row in rep["items"]}
            self.assertEqual(len(rep_by_key), len(os_set_proj["entries"]))
            for entry in os_set_proj["entries"]:
                row = rep_by_key[entry["capability_key"]]
                if entry["operations"]:
                    self.assertEqual(row["platform_support"], entry["platform_support"])
                else:
                    # Per PLAN-115 spec §1: missing record for target resolves to pending_verification
                    self.assertEqual(row["platform_support"], "pending_verification")
                self.assertEqual(row["provider"], entry["provider"])
                self.assertEqual(row["delivery_model"], entry["delivery_model"])

        # Consumer 4: Installed ACS Studio snapshot + distro manifest parity
        studio_root = REPO_ROOT / "apps" / "auto-acs-studio"
        if not (studio_root / "pac.at").is_file():
            studio_root = resolve_sibling_repo("auto-acs-studio")
        studio_snap = studio_root / "resources" / "catalog" / "v0.6.0-rc1" / "acs-catalog.public.json"
        self.assertEqual(sha256_file(studio_snap), want_file_sha)
        studio_pub = acs.load_and_verify_public_catalog(
            studio_snap,
            expected_version="0.6.0-rc1",
            expected_file_sha256=want_file_sha,
        )
        self.assertEqual(acs.project_for_studio(studio_pub), acs.project_for_studio(os_pub))

    def test_v03c_stale_snapshot_substitution_detected_everywhere(self):
        # 1. Website loader rejects v0.5.0 substituted into v0.6.0-rc1 slot even if sha256 re-pinned
        lang_repo = resolve_sibling_repo("auto-lang")
        web_root = lang_repo / "website"
        with tempfile.TemporaryDirectory(prefix="acs-rc-stale-web-") as td:
            tmp_cat = Path(td) / "acs-catalog"
            shutil.copytree(web_root / "content" / "acs-catalog", tmp_cat)
            v05_bytes = V05_SNAPSHOT.read_bytes()
            (tmp_cat / "v0.6.0-rc1" / "acs-catalog.public.json").write_bytes(v05_bytes)
            m_path = tmp_cat / "manifest.json"
            m_doc = json.loads(m_path.read_text(encoding="utf-8"))
            rc1_entry = next(v for v in m_doc["versions"] if v["version"] == "0.6.0-rc1")
            rc1_entry["sha256"] = hashlib.sha256(v05_bytes).hexdigest()
            m_path.write_text(json.dumps(m_doc, indent=2) + "\n", encoding="utf-8")

            node_code = (
                "import { loadPinnedCatalogBundle } from './scripts/acs-catalog.mjs'; "
                f"loadPinnedCatalogBundle({json.dumps(str(tmp_cat))});"
            )
            proc = subprocess.run(
                [str(resolve_node()), "--input-type=module", "-e", node_code],
                cwd=str(web_root),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("version mismatch", proc.stderr + proc.stdout)

        # 2. Desktop Settings evaluator rejects v0.5.0 catalog when context expects 0.6.0-rc1
        desktop = resolve_ui_desktop()
        with tempfile.TemporaryDirectory(prefix="acs-rc-stale-desk-") as td:
            st_p = Path(td) / "state.json"
            cx_p = Path(td) / "ctx.json"
            st_p.write_text(json.dumps({"snapshot_epoch_s": 1700000000, "max_age_s": 3600, "providers": {}, "policies": [], "approved_logs": {}}))
            cx_p.write_text(json.dumps({
                "target_version": "0.6.0-rc1",
                "target_os": "linux",
                "target_arch": "arm64",
                "host": "ace-desktop",
                "principal_account": "acct-rc",
                "principal_app": "acs-studio",
                "now_epoch_s": 1700000100,
                "receiver_available": True,
            }))
            d_proc = subprocess.run(
                [str(desktop), "--acs-eval-status", "--catalog", str(V05_SNAPSHOT), "--state", str(st_p), "--context", str(cx_p)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(d_proc.returncode, 0)
            self.assertIn("version", (d_proc.stderr + d_proc.stdout).lower())

        # 3. Installed ACS Studio rejects v0.5.0 substituted into v0.6.0-rc1 slot
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-rc-stale-stu-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            ev = wl.run_studio(
                app_root=bundle,
                env_extra={"ACS_STUDIO_CATALOG_PATH": str(V05_SNAPSHOT)},
                hold_ms=2500,
                min_frames=2,
            )
            st = parse_state_map(ev)
            self.assertEqual(st["st_catalog_status"], "version_mismatch")
            self.assertEqual(st["st_catalog_error_code"], "CATALOG_VERSION_MISMATCH")
            self.assertEqual(st["st_total_count"], 0)
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)


class TestRecovery(unittest.TestCase):
    """V-04 / AC-04: Pre-Studio v0.5.0 upgrade, offline reopen, incompatible resources, and lossless rollback."""

    def test_v04a_upgrade_offline_reopen_and_rollback_preserves_user_draft(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-rc-rec-"))
        try:
            env_root = td / "sys"
            v05_root = env_root / "generations" / "v0.5.0"
            v06_root = env_root / "generations" / "v0.6.0-rc1"
            user_data = td / "user" / "acs-studio"
            user_data.mkdir(parents=True)

            # 1. Pre-Studio v0.5.0 generation (NO acs-studio, v0.5.0 catalog)
            v05_root.mkdir(parents=True)
            shutil.copy2(V05_SNAPSHOT, v05_root / "acs-catalog.public.json")
            v05_apps = ["011-calculator", "015-notes", "027-file-manager", "028-launcher", "os-config"]
            (v05_root / "apps-set.json").write_text(json.dumps({"version": "0.5.0", "apps": v05_apps}), encoding="utf-8")

            # Verify v0.5.0 baseline via ui-desktop --acs-eval-status
            base_overlay = {"snapshot_epoch_s": 1700000000, "max_age_s": 3600, "providers": {}, "policies": [], "approved_logs": {}}
            rep_v05_pre = run_eval_status(
                v05_root / "acs-catalog.public.json",
                base_overlay,
                {
                    "target_version": "0.5.0",
                    "target_os": "linux",
                    "target_arch": "arm64",
                    "host": "ace-desktop",
                    "principal_account": "acct-rc",
                    "principal_app": "028-launcher",
                    "now_epoch_s": 1700000100,
                    "receiver_available": False,
                },
            )
            self.assertEqual(rep_v05_pre["catalog_version"], "0.5.0")
            self.assertEqual(rep_v05_pre["total"], 8)

            # 2. Upgrade to v0.6.0-rc1 (installs read-only acs-studio + v0.6.0-rc1 catalog)
            v06_root.mkdir(parents=True)
            shutil.copy2(RC_PUBLIC_PATH, v06_root / "acs-catalog.public.json")
            v06_apps = v05_apps + ["acs-studio"]
            (v06_root / "apps-set.json").write_text(json.dumps({"version": "0.6.0-rc1", "apps": v06_apps}), encoding="utf-8")
            installed_studio = build_clean_installed_studio_bundle(v06_root / "apps", readonly=True)

            # Offline reopen after upgrade & user saves a formal draft
            user_draft = user_data / "my-v06-draft.json"
            ev_up = wl.run_studio(
                app_root=installed_studio,
                script=(
                    "4:send:0:HandleTab:bricks,"
                    "6:send:0:HandleFlowTemplate:download_to_reveal,"
                    f"10:send:0:HandleDraftExport:{user_draft}"
                ),
                hold_ms=4000,
                min_frames=2,
            )
            st_up = parse_state_map(ev_up)
            self.assertIn(st_up["st_catalog_version"], ("0.6.0-rc1", "0.6.0-rc2"))
            self.assertEqual(st_up["st_draft_status"], "exported")
            self.assertTrue(user_draft.is_file())
            draft_bytes_before = user_draft.read_bytes()
            draft_sha_before = hashlib.sha256(draft_bytes_before).hexdigest()

            # 3. Rollback: actually uninstall/remove the v0.6.0-rc1 generation (including acs-studio),
            # restore pre-Studio v0.5.0 catalog & legacy links, and prove user draft survives byte-for-byte.
            chmod_tree_writable(v06_root)
            shutil.rmtree(v06_root)
            self.assertFalse(v06_root.exists(), "v0.6.0-rc1 generation must be removed on rollback")
            self.assertFalse((v06_root / "apps" / "acs-studio").exists())
            self.assertTrue(user_draft.is_file(), "user draft must survive rollback")
            self.assertEqual(user_draft.read_bytes(), draft_bytes_before)
            self.assertEqual(sha256_file(user_draft), draft_sha_before)

            restored_apps = json.loads((v05_root / "apps-set.json").read_text(encoding="utf-8"))["apps"]
            self.assertEqual(restored_apps, v05_apps)
            self.assertNotIn("acs-studio", restored_apps)

            # Verify rolled-back v0.5.0 catalog via ui-desktop --acs-eval-status
            rep_v05_post = run_eval_status(
                v05_root / "acs-catalog.public.json",
                base_overlay,
                {
                    "target_version": "0.5.0",
                    "target_os": "linux",
                    "target_arch": "arm64",
                    "host": "ace-desktop",
                    "principal_account": "acct-rc",
                    "principal_app": "028-launcher",
                    "now_epoch_s": 1700000100,
                    "receiver_available": False,
                },
            )
            self.assertEqual(rep_v05_post["catalog_version"], "0.5.0")
            self.assertEqual(rep_v05_post["total"], 8)

            # Verify post-rollback routing & legacy links via ui-desktop --acs-route-replay:
            # acs-studio receiver is absent -> Settings fallback; legacy launch/1 still works!
            desktop = resolve_ui_desktop()
            rb_req = {
                "registered_receivers": [],
                "registered_legacy_apps": restored_apps,
                "requests": [
                    {
                        "protocol": "acs-route/1",
                        "req_seq": 1,
                        "target_app": "acs-studio",
                        "capability_key": "downloads",
                        "view_tab": "detail",
                        "source": "settings",
                    },
                    {
                        "protocol": "launch/1",
                        "req_seq": 0,
                        "target_app": "011-calculator",
                        "capability_key": "",
                        "view_tab": "",
                        "source": "legacy-launcher",
                    },
                ],
            }
            req_p = td / "rollback-route-req.json"
            log_p = td / "rollback-route-log.jsonl"
            req_p.write_text(json.dumps(rb_req), encoding="utf-8")
            rb_proc = subprocess.run(
                [
                    str(desktop),
                    "--acs-route-replay",
                    "--catalog",
                    str(v05_root / "acs-catalog.public.json"),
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
            self.assertEqual(rb_proc.returncode, 0, rb_proc.stderr + rb_proc.stdout)
            rb_decs = json.loads(rb_proc.stdout)["decisions"]
            self.assertEqual(
                [d["outcome"] for d in rb_decs],
                ["receiver_missing_settings_fallback", "legacy_launch"],
            )
            self.assertEqual(rb_decs[0]["effective_view"], "settings_explanation")
            self.assertTrue(all(d["business_actions"] == 0 for d in rb_decs))
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)

    def test_v04b_incompatible_catalog_guide_and_prototype_draft_fail_closed(self):
        wl = get_wayland()
        td = Path(tempfile.mkdtemp(prefix="acs-rc-incompat-"))
        try:
            bundle = build_clean_installed_studio_bundle(td, readonly=True)
            fault_dir = td / "faults"
            fault_dir.mkdir()

            # 1. Corrupted catalog JSON -> fail-closed (zero fallback)
            bad_cat = fault_dir / "corrupt-catalog.json"
            bad_cat.write_text("{corrupt", encoding="utf-8")
            ev_cat = wl.run_studio(
                app_root=bundle,
                env_extra={"ACS_STUDIO_CATALOG_PATH": str(bad_cat)},
                hold_ms=2500,
                min_frames=2,
            )
            st_cat = parse_state_map(ev_cat)
            self.assertEqual(st_cat["st_catalog_status"], "corrupted")
            self.assertEqual(st_cat["st_catalog_error_code"], "CATALOG_CORRUPTED")
            self.assertEqual(st_cat["st_total_count"], 0)

            # 2. Tampered guide snippet digest -> fail-closed
            gdoc = json.loads((bundle / "resources" / "guides" / "guides-catalog.json").read_text(encoding="utf-8"))
            gdoc["guides"][0]["modes"]["service"]["snippets"]["backend_call"] += " # tampered"
            bad_guide = fault_dir / "tampered-guides.json"
            bad_guide.write_text(json.dumps(gdoc), encoding="utf-8")
            ev_g = wl.run_studio(
                app_root=bundle,
                env_extra={"ACS_STUDIO_GUIDES_PATH": str(bad_guide)},
                hold_ms=2500,
                min_frames=2,
            )
            st_g = parse_state_map(ev_g)
            self.assertNotEqual(st_g["st_guide_status"], "ok")
            self.assertIn("GUIDES_DIGEST_MISMATCH", st_g["st_guide_error"])
            self.assertIs(st_g["st_guide_runnable"], False)

            # 3. Incompatible prototype draft (`acs-design-sample/1`) rejected, original file & live flow preserved
            proto_draft = fault_dir / "proto-draft.json"
            proto_bytes = json.dumps({"schema": "acs-design-sample/1", "nodes": []}).encode("utf-8")
            proto_draft.write_bytes(proto_bytes)
            ev_d = wl.run_studio(
                app_root=bundle,
                script=(
                    "2:send:0:HandleTab:bricks,"
                    "3:send:0:HandleFlowTemplate:download_to_reveal,"
                    f"4:send:0:HandleDraftImport:{proto_draft}"
                ),
                hold_ms=2500,
                min_frames=2,
            )
            st_d = parse_state_map(ev_d)
            self.assertIn("DRAFT_PROTOTYPE_UNSUPPORTED", st_d["st_draft_error"])
            self.assertEqual(
                st_d["st_flow_nodes_summary"],
                "n1:downloads.submit_download,n2:file-reveal.reveal_file",
            )
            self.assertEqual(st_d["st_sim_run_count"], 0)
            self.assertEqual(proto_draft.read_bytes(), proto_bytes)
        finally:
            chmod_tree_writable(td)
            shutil.rmtree(td, ignore_errors=True)


CASE_MAP = {
    "assembly": [TestAssembly],
    "installed": [TestInstalledLaunch],
    "parity": [TestParity],
    "recovery": [TestRecovery],
    "all": [TestAssembly, TestInstalledLaunch, TestParity, TestRecovery],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run auto-os PLAN-116 (ACS-RC) joint release verification suite."
    )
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
    print(
        f"Total ({args.case}): {total_dt:.4f}s, executed={len(timings)}, overruns={overruns}"
    )
    return 0 if (result.wasSuccessful() and overruns == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
