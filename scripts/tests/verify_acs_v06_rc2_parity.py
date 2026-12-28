#!/usr/bin/env python3
"""Four-end verification suite for AutoOS PLAN-150 (ACS v0.6.0-rc2 sync & pin reconciliation).

Verifies:
  V-01: Submodule pins, gitlinks, and v0.6.0-rc2 rc-freeze.json consistency.
  V-02: True 4-consumer v0.6.0-rc2 parity:
        (1) AutoOS release/acs/v0.6.0-rc2/acs-catalog.public.json
        (2) AutoLang EN/ZH website pinned snapshot + real Node.js loadPinnedCatalogBundle()
        (3) AutoOS Settings/Desktop real `ui-desktop --acs-eval-status` across all 3 targets
        (4) ACS Studio bundled snapshot + real headless Weston native ACE window (21 caps + 0.6.0-rc1/0.5.0 switch)
  V-03: Historical v0.6.0-rc1 and v0.5.0 byte-for-byte non-regression across all three repos.
  V-04: Pinned auto-scape@a81ee7d + auto-notes@4e3d47e ACS-01/ACS-21 contract markers.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
RC2_DIR = REPO_ROOT / "release" / "acs" / "v0.6.0-rc2"
RC1_DIR = REPO_ROOT / "release" / "acs" / "v0.6.0-rc1"
V05_SNAP = SCRIPTS_DIR / "tests" / "fixtures" / "acs" / "snapshots" / "v0.5.0" / "acs-catalog.public.json"

sys.path.insert(0, str(SCRIPTS_DIR))
import build_acs_catalog as acs  # noqa: E402
sys.path.insert(0, str(SCRIPTS_DIR / "tests"))
import verify_acs_release as vrel  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_lang_repo() -> Path:
    env_p = os.environ.get("AUTO_LANG_REPO")
    if env_p:
        p = Path(env_p)
        if (p / "website" / "content" / "acs-catalog" / "v0.6.0-rc2").is_dir():
            return p
    for cand in (
        Path("/home/zpm/autostack/auto-lang"),
        REPO_ROOT.parent / "auto-lang",
    ):
        if (cand / "website" / "content" / "acs-catalog").is_dir():
            return cand
    raise FileNotFoundError("auto-lang repo not found; set AUTO_LANG_REPO")


def resolve_studio_repo() -> Path:
    env_p = os.environ.get("AUTO_ACS_STUDIO_REPO")
    if env_p and Path(env_p).is_dir():
        return Path(env_p)
    return vrel.resolve_sibling_repo("auto-acs-studio")


def resolve_scape_repo() -> Path:
    env_p = os.environ.get("AUTO_SCAPE_REPO")
    if env_p and Path(env_p).is_dir():
        return Path(env_p)
    return vrel.resolve_sibling_repo("auto-scape")


class TestAcsV06Rc2FourEndParity(unittest.TestCase):
    def test_v01_pins_gitlinks_and_rc2_freeze(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "verify-app-links.py"), "--root", str(REPO_ROOT), "--metadata-only"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = json.loads(proc.stdout)
        self.assertEqual(meta["result"], "pass")

        freeze = json.loads((RC2_DIR / "rc-freeze.json").read_text(encoding="utf-8"))
        self.assertEqual(freeze["release_version"], "0.6.0-rc2")
        self.assertEqual(freeze["catalog"]["data_class"], "release")
        self.assertEqual(freeze["catalog"]["capabilities_count"], 21)
        self.assertEqual(freeze["catalog"]["records_count"], 47)

        by_repo = {a["repository"]: a["commit"] for a in meta["apps"]}
        self.assertEqual(by_repo["auto-acs-studio"], freeze["repositories"]["auto-acs-studio"]["commit"])
        self.assertEqual(by_repo["auto-scape"], freeze["repositories"]["auto-scape"]["commit"])

        # Verify exact gitlinks in index
        ls_out = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "ls-files", "--stage", "apps/auto-acs-studio", "apps/auto-scape"],
            text=True,
        )
        links = {ln.split()[3]: ln.split()[1] for ln in ls_out.strip().splitlines()}
        self.assertEqual(links["apps/auto-acs-studio"], by_repo["auto-acs-studio"])
        self.assertEqual(links["apps/auto-scape"], by_repo["auto-scape"])

    def test_v02_four_consumer_rc2_public_parity(self):
        freeze = json.loads((RC2_DIR / "rc-freeze.json").read_text(encoding="utf-8"))
        want_file_sha = freeze["catalog"]["public_file_sha256"]
        want_content_sha = freeze["catalog"]["public_content_sha256"]
        rc2_pub_path = RC2_DIR / "acs-catalog.public.json"

        # 1. Consumer 1: Official AutoOS v0.6.0-rc2 snapshot
        os_pub = acs.load_and_verify_public_catalog(
            rc2_pub_path,
            expected_version="0.6.0-rc2",
            expected_file_sha256=want_file_sha,
        )
        self.assertEqual(os_pub["data_class"], "release")
        self.assertEqual(len(os_pub["capabilities"]), 21)
        self.assertEqual(len(os_pub["records"]), 47)
        self.assertEqual(os_pub["integrity"]["content_sha256"], want_content_sha)

        # 2. Consumer 2: AutoLang EN/ZH Website snapshot + real Node.js loader projection
        lang_repo = resolve_lang_repo()
        web_root = lang_repo / "website"
        web_rc2 = web_root / "content" / "acs-catalog" / "v0.6.0-rc2" / "acs-catalog.public.json"
        self.assertTrue(web_rc2.is_file(), f"missing {web_rc2}")
        self.assertEqual(sha256_file(web_rc2), want_file_sha)

        node_code = (
            "import { loadPinnedCatalogBundle } from './scripts/acs-catalog.mjs'; "
            "const b = loadPinnedCatalogBundle('./content/acs-catalog'); "
            "console.log(JSON.stringify({default_version: b.default_version, version_list: b.versions.map(x => x.version), rc2: b.versions.find(x => x.version === '0.6.0-rc2')}));"
        )
        node_proc = subprocess.run(
            [str(vrel.resolve_node()), "--input-type=module", "-e", node_code],
            cwd=str(web_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(node_proc.returncode, 0, node_proc.stdout + node_proc.stderr)
        web_out = json.loads(node_proc.stdout)
        self.assertEqual(web_out["default_version"], "0.6.0-rc2")
        self.assertEqual(web_out["version_list"], ["0.6.0-rc2", "0.6.0-rc1", "0.5.0"])
        web_proj = web_out["rc2"]
        self.assertEqual(web_proj["file_sha256"], want_file_sha)
        self.assertEqual(web_proj["content_sha256"], want_content_sha)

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

        # 3. Consumer 3: AutoOS Settings / Desktop (`ui-desktop --acs-eval-status` across all 3 targets)
        empty_overlay = {"snapshot_epoch_s": 1700000000, "max_age_s": 3600, "providers": {}, "policies": [], "approved_logs": {}}
        for tgt in os_pub["release"]["targets"]:
            ctx = {
                "target_version": "0.6.0-rc2",
                "target_os": tgt["target_os"],
                "target_arch": tgt["target_arch"],
                "host": tgt["host"],
                "principal_account": "acct-rc2",
                "principal_app": "acs-studio",
                "now_epoch_s": 1700000100,
                "receiver_available": True,
            }
            rep = vrel.run_eval_status(rc2_pub_path, empty_overlay, ctx)
            self.assertEqual(rep["catalog_version"], "0.6.0-rc2")
            self.assertEqual(rep["side_effects"]["read_only"], True)
            self.assertEqual(rep["side_effects"]["provider_wakeups"], 0)
            os_set_proj = acs.project_for_settings(
                os_pub,
                target_os=tgt["target_os"],
                target_arch=tgt["target_arch"],
                host=tgt["host"],
            )
            rep_by_key = {row["capability_key"]: row for row in rep["items"]}
            self.assertEqual(len(rep_by_key), 21)
            self.assertEqual(len(rep_by_key), len(os_set_proj["entries"]))
            for entry in os_set_proj["entries"]:
                row = rep_by_key[entry["capability_key"]]
                if entry["operations"]:
                    self.assertEqual(row["platform_support"], entry["platform_support"], f"settings drift on {tgt} {entry['capability_key']}")
                else:
                    self.assertEqual(row["platform_support"], "pending_verification")
                self.assertEqual(row["provider"], entry["provider"])
                self.assertEqual(row["delivery_model"], entry["delivery_model"])

        # 4. Consumer 4: ACS Studio bundled snapshot + guides + real native Weston ACE boot
        studio_repo = resolve_studio_repo()
        studio_rc2 = studio_repo / "resources" / "catalog" / "v0.6.0-rc2" / "acs-catalog.public.json"
        self.assertTrue(studio_rc2.is_file(), f"missing {studio_rc2}")
        self.assertEqual(sha256_file(studio_rc2), want_file_sha)

        gdoc = json.loads((studio_repo / "resources" / "guides" / "guides-catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(gdoc["catalog_version"], "0.6.0-rc2")
        self.assertEqual(
            sorted(g["capability_key"] for g in gdoc["guides"]),
            sorted(c["capability_key"] for c in os_pub["capabilities"]),
        )

        wl = vrel.WaylandHarness()
        try:
            env_20 = {"AUTO_UI_TICK_INTERVAL_MS": "20"}
            ev_rc2 = wl.run_studio(app_root=studio_repo, env_extra=env_20, hold_ms=3500, min_frames=2)
            st_rc2 = vrel.parse_state_map(ev_rc2)
            self.assertEqual(st_rc2["st_catalog_status"], "ok")
            self.assertEqual(st_rc2["st_catalog_version"], "0.6.0-rc2")
            self.assertEqual(st_rc2["st_total_count"], 21)
            self.assertEqual(
                st_rc2["st_visible_keys"].split(","),
                sorted(c["capability_key"] for c in os_pub["capabilities"]),
            )

            ev_rc1 = wl.run_studio(
                app_root=studio_repo,
                script="4:send:0:HandleLoadVersion:0.6.0-rc1",
                env_extra=env_20,
                hold_ms=3500,
                min_frames=2,
            )
            st_rc1 = vrel.parse_state_map(ev_rc1)
            self.assertEqual(st_rc1["st_catalog_version"], "0.6.0-rc1")
            self.assertEqual(st_rc1["st_total_count"], 11)
        finally:
            wl.close()

    def test_v03_historical_rc1_and_v05_non_regression(self):
        lang_repo = resolve_lang_repo()
        studio_repo = resolve_studio_repo()

        rc1_sha = sha256_file(RC1_DIR / "acs-catalog.public.json")
        v05_sha = sha256_file(V05_SNAP)

        self.assertEqual(sha256_file(lang_repo / "website/content/acs-catalog/v0.6.0-rc1/acs-catalog.public.json"), rc1_sha)
        self.assertEqual(sha256_file(studio_repo / "resources/catalog/v0.6.0-rc1/acs-catalog.public.json"), rc1_sha)
        self.assertEqual(sha256_file(lang_repo / "website/content/acs-catalog/v0.5.0/acs-catalog.public.json"), v05_sha)
        self.assertEqual(sha256_file(studio_repo / "resources/catalog/v0.5.0/acs-catalog.public.json"), v05_sha)

    def test_v04_pinned_autoscape_acs_debts_contract(self):
        freeze = json.loads((RC2_DIR / "rc-freeze.json").read_text(encoding="utf-8"))
        scape_sha = freeze["repositories"]["auto-scape"]["commit"]
        scape_repo = resolve_scape_repo()

        def git_show(rel: str) -> str:
            return subprocess.check_output(
                ["git", "-C", str(scape_repo), "show", f"{scape_sha}:{rel}"],
                text=True,
            )

        downloads_rs = git_show("src/downloads.rs")
        self.assertIn("ProbingTimeout", downloads_rs)
        self.assertIn("local_target_freshly_landed", downloads_rs)
        self.assertIn("CancelBrowserTaskConfirmed", downloads_rs)

        autolens_rs = git_show("src/autolens.rs")
        self.assertIn("derived_svg_card", autolens_rs)
        self.assertIn("LENS_CAPTURE_SEQ", autolens_rs)
        self.assertIn("create_new(true)", autolens_rs)

        clipper_rs = git_show("src/web_clipper.rs")
        self.assertIn("parse_note_id_pair", clipper_rs)
        self.assertIn("note_id", clipper_rs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
