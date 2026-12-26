#!/usr/bin/env python3
"""Verification suite for AutoOS PLAN-114 (ACS-16A · Release Capability Catalog).

Supports:
  python3 scripts/tests/test_acs_catalog.py --case parity
  python3 scripts/tests/test_acs_catalog.py --case reject
  python3 scripts/tests/test_acs_catalog.py --case consumers
  python3 scripts/tests/test_acs_catalog.py --case all
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
FIXTURES_DIR = SCRIPTS_DIR / "tests" / "fixtures" / "acs"

sys.path.insert(0, str(SCRIPTS_DIR))
import build_acs_catalog as acs  # noqa: E402


def _load_fixture(rel: str) -> dict:
    return acs.load_json_strict(FIXTURES_DIR / rel)


def _reverse_all_lists(doc: dict) -> dict:
    rev = copy.deepcopy(doc)
    rev["release"]["targets"] = list(reversed(rev["release"]["targets"]))
    rev["manifest_apps"] = list(reversed(rev["manifest_apps"]))
    rev["providers"] = list(reversed(rev["providers"]))
    rev["capabilities"] = list(reversed(rev["capabilities"]))
    for cap in rev["capabilities"]:
        cap["legacy_names"] = list(reversed(cap.get("legacy_names", [])))
        cap["studio_search_terms"] = list(reversed(cap.get("studio_search_terms", [])))
        cap["use_cases"] = list(reversed(cap.get("use_cases", [])))
    rev["declarations"] = list(reversed(rev["declarations"]))
    for decl in rev["declarations"]:
        decl["limitations"] = list(reversed(decl.get("limitations", [])))
        decl["examples"] = list(reversed(decl.get("examples", [])))
    rev["acceptance_evidence"] = list(reversed(rev["acceptance_evidence"]))
    return rev


class TestAcsCatalogParity(unittest.TestCase):
    """V-01: Two-version, two-platform parity, deterministic reverse rebuild, capability tiers."""

    def test_v01_two_versions_parity_and_determinism(self):
        for ver_dir, exp_name in (
            ("v0.5.0", "v0.5.0.expected.json"),
            ("v0.6.0-rc1", "v0.6.0-rc1.expected.json"),
        ):
            with self.subTest(version=ver_dir):
                raw = _load_fixture(f"{ver_dir}/release-input.json")
                expected = _load_fixture(f"expected/{exp_name}")

                pub_fwd, int_fwd = acs.build_catalog(raw, allow_fixture=True)
                pub_rev, int_rev = acs.build_catalog(_reverse_all_lists(raw), allow_fixture=True)

                bytes_fwd = acs.canonical_bytes(pub_fwd)
                bytes_rev = acs.canonical_bytes(pub_rev)
                self.assertEqual(bytes_fwd, bytes_rev, f"reverse-order rebuild diverged for {ver_dir}")
                self.assertEqual(
                    int_fwd["public_catalog_file_sha256"],
                    int_rev["public_catalog_file_sha256"],
                )
                acs.verify_public_catalog(
                    pub_fwd,
                    expected_version=expected["version"],
                    expected_file_sha256=int_fwd["public_catalog_file_sha256"],
                    raw_bytes=bytes_fwd,
                )

                # Verify complete capability key set (not just count)
                actual_keys = [c["capability_key"] for c in pub_fwd["capabilities"]]
                self.assertEqual(actual_keys, expected["capability_keys"])

                # Verify every record identity, delivery_model, support_status, app_id, reason
                actual_by_id = {
                    list(acs._record_identity(r)) and tuple(acs._record_identity(r)): r
                    for r in pub_fwd["records"]
                }
                self.assertEqual(len(actual_by_id), len(expected["records"]))
                for exp_rec in expected["records"]:
                    ident = tuple(exp_rec["identity"])
                    self.assertIn(ident, actual_by_id, f"missing expected record {ident}")
                    rec = actual_by_id[ident]
                    self.assertEqual(rec["delivery_model"], exp_rec["delivery_model"])
                    self.assertEqual(rec["support_status"], exp_rec["support_status"])
                    self.assertEqual(rec["entry"]["app_id"], exp_rec["app_id"])
                    if "unsupported_reason" in exp_rec:
                        self.assertEqual(rec["unsupported_reason"], exp_rec["unsupported_reason"])

                # Verify legacy alias & search resolution (including `todo` -> `work-items`)
                studio = acs.project_for_studio(pub_fwd)
                for token, exp_key in expected["alias_resolution"].items():
                    matched = [
                        g["capability_key"]
                        for g in studio["gallery"]
                        if token in g["search_tokens"]
                    ]
                    self.assertIn(
                        exp_key,
                        matched,
                        f"token {token!r} failed to resolve to {exp_key!r} in {ver_dir}",
                    )

        # Verify v0.5.0 and v0.6.0-rc1 snapshots are strictly distinct
        pub_05, int_05 = acs.build_catalog(_load_fixture("v0.5.0/release-input.json"), allow_fixture=True)
        pub_06, int_06 = acs.build_catalog(_load_fixture("v0.6.0-rc1/release-input.json"), allow_fixture=True)
        self.assertNotEqual(int_05["public_catalog_file_sha256"], int_06["public_catalog_file_sha256"])
        self.assertNotEqual(pub_05["release"]["version"], pub_06["release"]["version"])

        # Verify specific capability tiers called out by PLAN-114 V-01
        recs_06 = {(r["capability_key"], r["target_os"], r["access_mode"]): r for r in pub_06["records"]}
        self.assertEqual(recs_06[("screenshot", "linux", "service")]["delivery_model"], "platform_delegated")
        self.assertIsNone(recs_06[("screenshot", "linux", "service")]["entry"]["app_id"])
        self.assertEqual(recs_06[("downloads", "linux", "service")]["delivery_model"], "on_demand_service")
        self.assertIsNone(recs_06[("clipboard", "linux", "service")]["entry"]["app_id"])
        self.assertIsNone(recs_06[("install", "linux", "static_link")]["entry"]["app_id"])
        self.assertEqual(recs_06[("syslog", "linux", "service")]["delivery_model"], "builtin")
        self.assertEqual(recs_06[("syslog", "linux", "service")]["support_status"], "host_only")


class TestAcsCatalogReject(unittest.TestCase):
    """V-02: Reject invalid inputs, preserve prior readable output, allow normal pending_verification."""

    def _run_atomic_reject_check(self, bad_input: dict, expected_error_regex: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            good_in = FIXTURES_DIR / "v0.5.0" / "release-input.json"
            pub_out = tmp_dir / "acs-catalog.public.json"
            int_out = tmp_dir / "acs-catalog.internal.json"

            acs.build_catalog_files(good_in, pub_out, int_out, allow_fixture=True)
            previous_pub_bytes = pub_out.read_bytes()
            previous_int_bytes = int_out.read_bytes()

            bad_in = tmp_dir / "bad-input.json"
            bad_in.write_bytes(acs.canonical_bytes(bad_input))

            with self.assertRaisesRegex(acs.CatalogValidationError, expected_error_regex):
                acs.build_catalog_files(bad_in, pub_out, int_out, allow_fixture=True)

            # Previous readable output MUST remain untouched byte-for-byte
            self.assertEqual(pub_out.read_bytes(), previous_pub_bytes)
            self.assertEqual(int_out.read_bytes(), previous_int_bytes)
            # And remain valid when reloaded
            acs.load_and_verify_public_catalog(pub_out, expected_version="0.5.0")

    def test_v02_reject_duplicate_identity(self):
        bad = _load_fixture("v0.5.0/release-input.json")
        bad["declarations"].append(copy.deepcopy(bad["declarations"][0]))
        self._run_atomic_reject_check(bad, r"duplicate record identity key")

    def test_v02_reject_orphan_entry(self):
        bad = _load_fixture("v0.5.0/release-input.json")
        bad["declarations"][0]["entry"]["app_id"] = "999-ghost-app"
        self._run_atomic_reject_check(bad, r"orphan entry references unregistered app_id")

    def test_v02_reject_cross_version_evidence(self):
        bad = _load_fixture("v0.5.0/release-input.json")
        bad["acceptance_evidence"][0]["version"] = "0.6.0-rc1"
        self._run_atomic_reject_check(bad, r"cross-version evidence rejected")

    def test_v02_reject_forged_support_marker(self):
        bad = _load_fixture("v0.5.0/release-input.json")
        bad["declarations"][0]["support_status"] = "supported"
        self._run_atomic_reject_check(bad, r"forged support marker forbidden")

    def test_v02_reject_private_path_and_private_field(self):
        bad_path = _load_fixture("v0.5.0/release-input.json")
        bad_path["declarations"][0]["limitations"].append("Built from /home/zpm/autostack/auto-os")
        self._run_atomic_reject_check(bad_path, r"private or machine-local path forbidden")

        bad_win_path = _load_fixture("v0.5.0/release-input.json")
        bad_win_path["declarations"][0]["artifact_ref"] = "D:/autostack/secret/downloads.zip"
        self._run_atomic_reject_check(bad_win_path, r"private or machine-local path forbidden")

        bad_field = _load_fixture("v0.5.0/release-input.json")
        bad_field["declarations"][0]["credential"] = "secret-token-value"
        self._run_atomic_reject_check(bad_field, r"private field forbidden")

        # F-02 regression: delimiter-prefixed local paths (=, (, :) must be rejected
        for sample in (
            "path=/home/zpm/autostack",
            "(/Users/alice/work)",
            "dir=D:/secret/out",
            "[C:\\Users\\bob\\cfg]",
        ):
            bad_delim = _load_fixture("v0.5.0/release-input.json")
            bad_delim["declarations"][0]["limitations"].append(sample)
            self._run_atomic_reject_check(bad_delim, r"private or machine-local path forbidden")

    def test_v02_reject_malformed_public_catalog_json_and_utf8(self):
        # F-03 regression: malformed JSON / invalid UTF-8 raise CatalogValidationError and CLI exit 2
        with tempfile.TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "broken.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            with self.assertRaisesRegex(acs.CatalogValidationError, r"invalid JSON in public catalog"):
                acs.load_and_verify_public_catalog(bad_json)
            self.assertEqual(acs.main(["--verify-public", str(bad_json)]), 2)

            bad_utf8 = Path(tmp) / "bad-utf8.json"
            bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
            with self.assertRaisesRegex(acs.CatalogValidationError, r"non-UTF-8 public catalog"):
                acs.load_and_verify_public_catalog(bad_utf8)
            self.assertEqual(acs.main(["--verify-public", str(bad_utf8)]), 2)

    def test_v02_reject_fixture_and_planning_in_official_mode(self):
        raw = _load_fixture("v0.5.0/release-input.json")
        with self.assertRaisesRegex(acs.CatalogValidationError, r"fixture data_class rejected"):
            acs.build_catalog(raw, allow_fixture=False)

        planning = copy.deepcopy(raw)
        planning["data_class"] = "planning"
        with self.assertRaisesRegex(acs.CatalogValidationError, r"forbidden data_class"):
            acs.build_catalog(planning, allow_fixture=True)

    def test_v02_normal_missing_evidence_is_pending_verification(self):
        raw = _load_fixture("v0.5.0/release-input.json")
        # Remove evidence for downloads linux/arm64 -> must succeed with pending_verification
        raw["acceptance_evidence"] = [
            e
            for e in raw["acceptance_evidence"]
            if not (e["capability_key"] == "downloads" and e["target_os"] == "linux")
        ]
        pub, _ = acs.build_catalog(raw, allow_fixture=True)
        matches = [
            r
            for r in pub["records"]
            if r["capability_key"] == "downloads" and r["target_os"] == "linux"
        ]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["support_status"], "pending_verification")
        self.assertIsNone(matches[0]["evidence_digest"])

        # F-01 regression: explicit verdict="pending" must also emit evidence_digest=None
        raw_pending = _load_fixture("v0.6.0-rc1/release-input.json")
        for ev in raw_pending["acceptance_evidence"]:
            if (
                ev["capability_key"] == "downloads"
                and ev["target_os"] == "linux"
                and ev["target_arch"] == "arm64"
                and ev["access_mode"] == "service"
            ):
                ev["verdict"] = "pending"
                break
        pub_p, _ = acs.build_catalog(raw_pending, allow_fixture=True)
        pending_matches = [
            r
            for r in pub_p["records"]
            if r["capability_key"] == "downloads"
            and r["target_os"] == "linux"
            and r["target_arch"] == "arm64"
            and r["access_mode"] == "service"
        ]
        self.assertEqual(len(pending_matches), 1)
        self.assertEqual(pending_matches[0]["support_status"], "pending_verification")
        self.assertIsNone(pending_matches[0]["evidence_digest"])


class TestAcsCatalogConsumers(unittest.TestCase):
    """V-03: Three consumers project same snapshot; adding a capability needs zero consumer edits."""

    def test_v03_consumer_projections_and_extensibility(self):
        raw = _load_fixture("v0.6.0-rc1/release-input.json")
        pub, internal = acs.build_catalog(raw, allow_fixture=True)

        # Verify distributed sample snapshot matches fixture build
        dist_pub = FIXTURES_DIR / "snapshots" / "v0.6.0-rc1" / "acs-catalog.public.json"
        dist_sha = FIXTURES_DIR / "snapshots" / "v0.6.0-rc1" / "acs-catalog.public.sha256"
        self.assertTrue(dist_pub.is_file(), f"missing snapshot fixture: {dist_pub}")
        self.assertTrue(dist_sha.is_file(), f"missing snapshot sha256: {dist_sha}")
        expected_sha = dist_sha.read_text(encoding="utf-8").strip().split()[0]
        loaded = acs.load_and_verify_public_catalog(
            dist_pub,
            expected_version="0.6.0-rc1",
            expected_file_sha256=expected_sha,
        )
        self.assertEqual(loaded["integrity"]["content_sha256"], pub["integrity"]["content_sha256"])

        web = acs.project_for_website(pub)
        settings_linux = acs.project_for_settings(
            pub, target_os="linux", target_arch="arm64", host="ace-desktop"
        )
        settings_win = acs.project_for_settings(
            pub, target_os="windows", target_arch="amd64", host="ace-desktop"
        )
        studio = acs.project_for_studio(pub)

        expected_keys = sorted(c["capability_key"] for c in pub["capabilities"])
        self.assertEqual([i["capability_key"] for i in web["items"]], expected_keys)
        self.assertEqual([e["capability_key"] for e in settings_linux["entries"]], expected_keys)
        self.assertEqual([g["capability_key"] for g in studio["gallery"]], expected_keys)

        # Verify exact shared content_sha256 across all 3 consumers
        digest = pub["integrity"]["content_sha256"]
        self.assertEqual(web["content_sha256"], digest)
        self.assertEqual(settings_linux["content_sha256"], digest)
        self.assertEqual(studio["content_sha256"], digest)

        # Verify install_button_allowed rule: only items with available formal artifact get install button
        web_by_key = {i["capability_key"]: i for i in web["items"]}
        self.assertTrue(web_by_key["downloads"]["install_button_allowed"])
        self.assertFalse(web_by_key["notes"]["install_button_allowed"])
        self.assertFalse(web_by_key["screenshot"]["install_button_allowed"])

        # Verify limitations parity across all 3 projections for linux/arm64 capabilities
        linux_settings_by_key = {e["capability_key"]: e for e in settings_linux["entries"]}
        studio_by_key = {g["capability_key"]: g for g in studio["gallery"]}
        for ckey in expected_keys:
            self.assertEqual(
                web_by_key[ckey]["limitations"],
                studio_by_key[ckey]["limitations"],
                f"limitations mismatch between website and studio for {ckey}",
            )
            self.assertTrue(
                set(linux_settings_by_key[ckey]["limitations"]).issubset(
                    set(studio_by_key[ckey]["limitations"])
                )
            )

        # Verify target-specific projection difference (Windows screenshot is pending_verification in 0.6.0-rc1)
        win_by_key = {e["capability_key"]: e for e in settings_win["entries"]}
        self.assertEqual(linux_settings_by_key["screenshot"]["platform_support"], "supported")
        self.assertEqual(win_by_key["screenshot"]["platform_support"], "pending_verification")

        # Dynamic extensibility: add a brand-new capability without changing any consumer code
        extended = copy.deepcopy(raw)
        extended["capabilities"].append({
            "capability_key": "print-preview",
            "display_name": { "en": "Print Preview", "zh": "打印预览" },
            "summary": { "en": "Single-job print preview delegated to host.", "zh": "宿主代办的单次打印预览。" },
            "category": "output",
            "delivery_model": "platform_delegated",
            "provider": "auto-os-desktop",
            "app_id": None,
            "legacy_names": ["print"],
            "studio_search_terms": ["print", "打印"],
            "use_cases": [{ "en": "Preview a document before printing", "zh": "打印前预览文档" }],
        })
        extended["declarations"].append({
            "target_os": "linux",
            "target_arch": "arm64",
            "host": "ace-desktop",
            "capability_key": "print-preview",
            "operation": "open_preview",
            "contract_version": "autoos.print/1",
            "provider": "auto-os-desktop",
            "access_mode": "service",
            "delivery_model": "platform_delegated",
            "interface_tier": "general",
            "entry": { "app_id": None, "launch_target": None, "studio_route": "capability/print-preview", "install_artifact_ref": None },
            "optional_package": None,
            "limitations": ["Explicit user print confirmation required"],
            "examples": [],
            "params_ref": "contracts/print/v1/preview.params.json",
            "events_ref": "contracts/print/v1/preview.events.json",
            "artifact_ref": None,
        })
        pub_ext, _ = acs.build_catalog(extended, allow_fixture=True)
        self.assertIn("print-preview", [i["capability_key"] for i in acs.project_for_website(pub_ext)["items"]])
        self.assertIn(
            "print-preview",
            [
                e["capability_key"]
                for e in acs.project_for_settings(
                    pub_ext, target_os="linux", target_arch="arm64", host="ace-desktop"
                )["entries"]
            ],
        )
        self.assertIn("print-preview", [g["capability_key"] for g in acs.project_for_studio(pub_ext)["gallery"]])


CASE_MAP = {
    "parity": [TestAcsCatalogParity],
    "reject": [TestAcsCatalogReject],
    "consumers": [TestAcsCatalogConsumers],
    "all": [TestAcsCatalogParity, TestAcsCatalogReject, TestAcsCatalogConsumers],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run PLAN-114 ACS release catalog tests.")
    parser.add_argument("--case", choices=tuple(CASE_MAP.keys()), default="all")
    args = parser.parse_args(argv)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in CASE_MAP[args.case]:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    timings: list[tuple[str, float, str]] = []
    overall_start = time.perf_counter()

    class TimedResult(unittest.TextTestResult):
        def startTest(self, test):
            self._t0 = time.perf_counter()
            super().startTest(test)

        def addSuccess(self, test):
            dt = time.perf_counter() - self._t0
            timings.append((test.id(), dt, "PASS"))
            super().addSuccess(test)

        def addFailure(self, test, err):
            dt = time.perf_counter() - self._t0
            timings.append((test.id(), dt, "FAIL"))
            super().addFailure(test, err)

        def addError(self, test, err):
            dt = time.perf_counter() - self._t0
            timings.append((test.id(), dt, "ERROR"))
            super().addError(test, err)

    runner = unittest.TextTestRunner(verbosity=2, resultclass=TimedResult)
    result = runner.run(suite)
    total_dt = time.perf_counter() - overall_start

    print("\n--- Per-case timing summary (<=10.000s gate) ---")
    overruns = 0
    for cid, dt, status in timings:
        gate = "OK" if dt <= 10.0 else "OVERRUN"
        if dt > 10.0:
            overruns += 1
        print(f"  {status:5s} {dt:7.4f}s [{gate}] {cid}")
    print(f"Total ({args.case}): {total_dt:.4f}s, executed={len(timings)}, overruns={overruns}")

    if not result.wasSuccessful() or overruns > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
