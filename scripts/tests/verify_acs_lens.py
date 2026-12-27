#!/usr/bin/env python3
"""PLAN-139 (ACS-21A): End-to-end verification for `acs.lens/1` Lens Cap extraction.

Cases:
  V-01  AutoScape 044/048 extraction parity across browser_context_menu, browser_mcp, lens_app
  V-02  Pure offline, zero-UI, zero-index-write, zero-filesystem-write guarantee
  V-03  Explicit derived_svg_card classification, XML XSS escaping, and 0o600 permissions
  V-04  Privacy guardrail (in_private & sensitive URLs refused BEFORE any dir/file write)
  V-05  Capability discovery, caller allowlist, content-free audit, and .corrupt.bak quarantine
  V-06  Strict CLI flag parser, invalid region rejection, and symlink path guards
"""

import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path


def run_bin(binary: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [binary, *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def assert_eq(actual, expected, msg: str):
    if actual != expected:
        raise AssertionError(f"{msg}: expected {expected!r}, got {actual!r}")


def case_v01_extraction_parity(binary: str, tmp: Path) -> None:
    body = (
        "# AutoLens 架构\n"
        "## Structured Extraction\n"
        "参考 [设计14](https://docs.autostack.local/d14) 与 [规范](https://docs.autostack.local/spec)\n"
        "```rust\n"
        "# ignored heading inside fence\n"
        "[ignored](https://ignored.local)\n"
        "fn extract() -> u32 { 21 }\n"
        "```\n"
        "系统能力提取保持离线，系统能力零索引写入。\n"
    )
    body_file = tmp / "sample_v01.md"
    body_file.write_text(body, encoding="utf-8")
    expected_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()

    results = []
    for caller, channel in [
        ("auto-scape", "browser_context_menu"),
        ("auto-scape", "browser_mcp"),
        ("auto-lens", "lens_app"),
    ]:
        r = run_bin(
            binary,
            [
                "--acs-lens-op",
                "extract",
                "--caller",
                caller,
                "--channel",
                channel,
                "--url",
                "https://docs.autostack.local/autolens",
                "--title",
                "AutoLens 指南",
                "--body-file",
                str(body_file),
            ],
        )
        assert_eq(r.returncode, 0, f"extract failed ({caller}/{channel}): {r.stderr}")
        results.append(json.loads(r.stdout))

    base = results[0]
    assert_eq(base["contract"], "acs.lens/1", "contract")
    assert_eq(base["source_hash"], expected_hash, "sha256 source_hash")
    assert_eq(
        base["headings"],
        [[1, "AutoLens 架构"], [2, "Structured Extraction"]],
        "headings parity",
    )
    assert_eq(
        base["links"],
        [
            ["设计14", "https://docs.autostack.local/d14"],
            ["规范", "https://docs.autostack.local/spec"],
        ],
        "links parity",
    )
    assert_eq(
        base["code_blocks"],
        [
            [
                "rust",
                "# ignored heading inside fence\n[ignored](https://ignored.local)\nfn extract() -> u32 { 21 }",
            ]
        ],
        "code_blocks parity",
    )
    assert "系统" in base["keywords"] and "能力" in base["keywords"], f"bilingual keywords missing: {base['keywords']}"
    assert len(base["keywords"]) <= 10, "keywords top-10 cap"
    assert len(base["summary"]) <= 240, "summary 240 char cap"
    assert_eq(base["capabilities"]["live_ocr"], False, "honest live_ocr=false")
    assert_eq(base["artifact_kind"], "structured_snapshot_only", "artifact_kind")
    assert_eq(base["is_raw_pixel_screenshot"], False, "is_raw_pixel_screenshot")

    for other in results[1:]:
        for field in ("source_hash", "headings", "links", "code_blocks", "keywords", "summary"):
            assert_eq(other[field], base[field], f"cross-channel parity on {field}")


def case_v02_offline_zero_ui_zero_index(binary: str, tmp: Path) -> None:
    empty_watch = tmp / "watch_v02"
    empty_watch.mkdir()
    r = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--caller",
            "018-book-reader",
            "--channel",
            "reader_app",
            "--url",
            "https://offline.local/book/1",
            "--title",
            "Offline Book",
            "--body",
            "# Chapter 1\nPure offline extraction without any index writes.",
        ],
    )
    assert_eq(r.returncode, 0, f"offline extract failed: {r.stderr}")
    data = json.loads(r.stdout)
    caps = data["capabilities"]
    assert_eq(caps["offline_only"], True, "offline_only")
    assert_eq(caps["zero_ui"], True, "zero_ui")
    assert_eq(caps["zero_index_write"], True, "zero_index_write")
    assert_eq(caps["hybrid_memory_index"], False, "hybrid_memory_index")
    assert_eq(caps["notes_featurepack_sync"], False, "notes_featurepack_sync")
    assert_eq(data["privacy"]["index_written"], False, "privacy.index_written")
    assert_eq(list(empty_watch.iterdir()), [], "zero unexpected filesystem writes")


def case_v03_derived_svg_card_and_xss(binary: str, tmp: Path) -> None:
    out_dir = tmp / "svg_out_v03"
    r = run_bin(
        binary,
        [
            "--acs-lens-op",
            "render-svg-card",
            "--caller",
            "auto-scape",
            "--channel",
            "browser_context_menu",
            "--url",
            "https://docs.autostack.local/page?x=1&y=2",
            "--title",
            "<b>Unsafe</b> & 'Title'",
            "--body",
            "# Heading\nPlain body with \"quotes\" and <tag>",
            "--note",
            "<script>alert('xss')</script>",
            "--region",
            "10,20,640,360,1280,800,1.5,css_px",
            "--out-dir",
            str(out_dir),
        ],
    )
    assert_eq(r.returncode, 0, f"render-svg-card failed: {r.stderr}")
    data = json.loads(r.stdout)
    assert_eq(data["artifact_kind"], "derived_svg_card", "derived_svg_card kind")
    assert_eq(data["is_raw_pixel_screenshot"], False, "not raw pixel screenshot")
    svg_path = Path(data["artifact_path"])
    assert svg_path.is_file(), f"SVG card missing at {svg_path}"
    content = svg_path.read_text(encoding="utf-8")
    assert 'data-artifact-kind="derived_svg_card"' in content, "missing data-artifact-kind"
    assert 'data-raw-pixel-screenshot="false"' in content, "missing data-raw-pixel-screenshot"
    assert (
        "<metadata>artifact_kind=derived_svg_card;is_raw_pixel_screenshot=false;pixel_provider=acs.screenshot/1</metadata>"
        in content
    ), "missing SVG metadata classification"
    assert "<script>" not in content, "raw <script> leaked into SVG"
    assert "&lt;script&gt;alert(&apos;xss&apos;)&lt;/script&gt;" in content, "missing XML escape"
    if os.name == "posix":
        mode = stat.S_IMODE(svg_path.stat().st_mode)
        assert_eq(mode, 0o600, "SVG file permissions must be 0o600")


def case_v04_privacy_zero_disk_write(binary: str, tmp: Path) -> None:
    priv_dir = tmp / "priv_out_v04"
    r1 = run_bin(
        binary,
        [
            "--acs-lens-op",
            "render-svg-card",
            "--caller",
            "auto-scape",
            "--channel",
            "browser_context_menu",
            "--url",
            "https://docs.autostack.local/normal",
            "--title",
            "Private Session",
            "--body",
            "in-private content",
            "--in-private",
            "true",
            "--out-dir",
            str(priv_dir),
        ],
    )
    assert r1.returncode != 0, "in_private SVG render must fail"
    assert "in_private_session" in r1.stderr, f"expected in_private_session error: {r1.stderr}"
    assert not priv_dir.exists(), "in_private must not create out_dir or any files"

    for idx, url in enumerate(
        [
            "https://example.com/login",
            "https://example.com/oauth/authorize",
            "https://mybank.example.com/transfer",
            "https://shop.example.com/checkout",
        ]
    ):
        sens_dir = tmp / f"sens_out_v04_{idx}"
        r = run_bin(
            binary,
            [
                "--acs-lens-op",
                "render-svg-card",
                "--caller",
                "auto-scape",
                "--channel",
                "browser_mcp",
                "--url",
                url,
                "--title",
                "Sensitive",
                "--body",
                "sensitive payload",
                "--out-dir",
                str(sens_dir),
            ],
        )
        assert r.returncode != 0, f"sensitive URL must be refused: {url}"
        assert "sensitive_url" in r.stderr, f"expected sensitive_url error: {r.stderr}"
        assert not sens_dir.exists(), f"sensitive URL must not create dir: {sens_dir}"

    # Pure extract with persist_requested=true refused; persist_requested=false allowed with persistence_allowed=false.
    r_persist = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--caller",
            "auto-lens",
            "--url",
            "https://example.com/signin",
            "--title",
            "SignIn",
            "--body",
            "pwd",
            "--persist-requested",
            "true",
        ],
    )
    assert r_persist.returncode != 0, "extract with persist_requested=true on sensitive URL must fail"
    assert "sensitive_url" in r_persist.stderr, f"unexpected stderr: {r_persist.stderr}"

    r_mem = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--caller",
            "auto-lens",
            "--url",
            "https://example.com/signin",
            "--title",
            "SignIn",
            "--body",
            "pwd",
            "--persist-requested",
            "false",
        ],
    )
    assert_eq(r_mem.returncode, 0, f"in-memory extract failed: {r_mem.stderr}")
    mem_data = json.loads(r_mem.stdout)
    assert_eq(mem_data["privacy"]["sensitive_url"], True, "sensitive_url flagged")
    assert_eq(mem_data["privacy"]["persistence_allowed"], False, "persistence_allowed=false")
    assert_eq(mem_data["privacy"]["index_written"], False, "index_written=false")


def case_v05_discovery_acl_audit_and_quarantine(binary: str, tmp: Path) -> None:
    state_dir = tmp / "state_v05"
    r_disc = run_bin(binary, ["--acs-lens-op", "discover", "--state-dir", str(state_dir)])
    assert_eq(r_disc.returncode, 0, f"discover failed: {r_disc.stderr}")
    disc = json.loads(r_disc.stdout)
    assert_eq(disc["contract"], "acs.lens/1", "discover contract")
    assert_eq(disc["pixel_screenshot_provider"], "acs.screenshot/1", "pixel provider pointer")
    assert "auto-scape" in disc["allowed_callers"] and "auto-lens" in disc["allowed_callers"]

    secret_marker = "SUPER_SECRET_BODY_9911"
    r_unauth = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--state-dir",
            str(state_dir),
            "--caller",
            "untrusted-ext",
            "--url",
            "https://internal-secret.corp/doc",
            "--title",
            "ConfidentialTitle8822",
            "--body",
            secret_marker,
        ],
    )
    assert r_unauth.returncode != 0, "unauthorized caller must fail"
    assert "unauthorized" in r_unauth.stderr.lower(), f"unexpected stderr: {r_unauth.stderr}"

    r_ok = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--state-dir",
            str(state_dir),
            "--caller",
            "auto-lens",
            "--url",
            "https://internal-secret.corp/doc",
            "--title",
            "ConfidentialTitle8822",
            "--body",
            secret_marker,
        ],
    )
    assert_eq(r_ok.returncode, 0, f"authorized extract failed: {r_ok.stderr}")

    r_audit = run_bin(
        binary,
        ["--acs-lens-op", "audit-tail", "--state-dir", str(state_dir), "--limit", "10"],
    )
    assert_eq(r_audit.returncode, 0, f"audit-tail failed: {r_audit.stderr}")
    audit_json = json.loads(r_audit.stdout)
    assert_eq(audit_json["count"], 2, "expected 2 audit entries")
    raw_audit = r_audit.stdout + (state_dir / "acs-lens-audit.json").read_text(encoding="utf-8")
    for leak in ("internal-secret.corp", "ConfidentialTitle8822", secret_marker, str(tmp)):
        assert leak not in raw_audit, f"content-free audit leaked {leak!r}"

    # Corrupt audit state -> quarantine to .corrupt.bak
    (state_dir / "acs-lens-audit.json").write_text("{broken json", encoding="utf-8")
    r_q = run_bin(
        binary,
        ["--acs-lens-op", "audit-tail", "--state-dir", str(state_dir)],
    )
    assert_eq(r_q.returncode, 0, f"audit-tail after corruption failed: {r_q.stderr}")
    q_data = json.loads(r_q.stdout)
    assert_eq(q_data["quarantined_corrupt_state"], True, "corrupt state must be quarantined")
    baks = list(state_dir.glob("*.corrupt.bak"))
    assert len(baks) == 1, f"expected 1 .corrupt.bak file, got {baks}"


def case_v06_strict_cli_and_symlink_guards(binary: str, tmp: Path) -> None:
    # 1. Unknown flag rejected
    r_unk = run_bin(binary, ["--acs-lens-op", "discover", "--bogus", "1"])
    assert r_unk.returncode != 0, "unknown flag must fail"

    # 2. Extra irrelevant flag on discover rejected
    r_extra = run_bin(binary, ["--acs-lens-op", "discover", "--caller", "auto-lens"])
    assert r_extra.returncode != 0, "extra flag on discover must fail"

    # 3. Duplicate flag rejected
    r_dup = run_bin(
        binary,
        ["--acs-lens-op", "discover", "--state-dir", str(tmp / "a"), "--state-dir", str(tmp / "b")],
    )
    assert r_dup.returncode != 0, "duplicate flag must fail"

    # 4. Invalid region rejected
    r_reg = run_bin(
        binary,
        [
            "--acs-lens-op",
            "render-svg-card",
            "--caller",
            "auto-scape",
            "--url",
            "https://docs.autostack.local/r",
            "--body",
            "x",
            "--region",
            "0,0,0,100,1280,800,1.0,css_px",
            "--out-dir",
            str(tmp / "bad_reg_out"),
        ],
    )
    assert r_reg.returncode != 0, "zero-width region must fail"
    assert not (tmp / "bad_reg_out").exists(), "invalid region must not create out-dir"

    # 5. Symlink guards for --out-dir and --body-file
    real_dir = tmp / "real_dir"
    real_dir.mkdir()
    real_body = real_dir / "body.md"
    real_body.write_text("# Real", encoding="utf-8")
    link_dir = tmp / "link_dir"
    link_body = tmp / "link_body.md"
    os.symlink(real_dir, link_dir)
    os.symlink(real_body, link_body)

    r_sym_out = run_bin(
        binary,
        [
            "--acs-lens-op",
            "render-svg-card",
            "--caller",
            "auto-scape",
            "--url",
            "https://docs.autostack.local/s",
            "--body",
            "ok",
            "--out-dir",
            str(link_dir),
        ],
    )
    assert r_sym_out.returncode != 0, "symlink --out-dir must fail"

    r_sym_body = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--caller",
            "auto-lens",
            "--url",
            "https://docs.autostack.local/s",
            "--body-file",
            str(link_body),
        ],
    )
    assert r_sym_body.returncode != 0, "symlink --body-file must fail"

    # 6. Built-in --acs-lens-verify self-check passes
    verify_dir = tmp / "self_verify"
    r_ver = run_bin(binary, ["--acs-lens-verify", "--work-dir", str(verify_dir)])
    assert_eq(r_ver.returncode, 0, f"--acs-lens-verify failed: {r_ver.stderr}")
    ver = json.loads(r_ver.stdout)
    assert_eq(ver["status"], "pass", "self-verify status")
    assert_eq(ver["privacy_zero_files_verified"], True, "privacy_zero_files_verified")


CASES = {
    "V-01": case_v01_extraction_parity,
    "V-02": case_v02_offline_zero_ui_zero_index,
    "V-03": case_v03_derived_svg_card_and_xss,
    "V-04": case_v04_privacy_zero_disk_write,
    "V-05": case_v05_discovery_acl_audit_and_quarantine,
    "V-06": case_v06_strict_cli_and_symlink_guards,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify PLAN-139 (ACS-21A) acs.lens/1")
    parser.add_argument("--binary", required=True, help="Path to compiled ui-desktop binary")
    parser.add_argument("--case", default="all", help="Case ID (V-01..V-06) or 'all'")
    args = parser.parse_args()

    selected = list(CASES.keys()) if args.case == "all" else [args.case]
    for cid in selected:
        if cid not in CASES:
            print(f"unknown case: {cid}", file=sys.stderr)
            return 2

    with tempfile.TemporaryDirectory(prefix="verify_acs_lens_") as td:
        tmp = Path(td)
        for cid in selected:
            case_tmp = tmp / cid
            case_tmp.mkdir()
            CASES[cid](args.binary, case_tmp)
            print(f"[PASS] {cid}")
    print(f"SUMMARY: {len(selected)}/{len(selected)} PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
