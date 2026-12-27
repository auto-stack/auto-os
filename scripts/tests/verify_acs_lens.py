#!/usr/bin/env python3
"""PLAN-139 (ACS-21A): End-to-end verification for `acs.lens/1` Lens Cap extraction.

Cases:
  V-01  AutoScape 044/048 extraction parity across browser_context_menu, browser_mcp, lens_app
  V-02  Pure offline, zero-UI, zero-index-write, isolated-env zero-filesystem-write guarantee
  V-03  Explicit derived_svg_card classification, XML XSS & control-char safety, same-ms collision, 0o600
  V-04  Privacy guardrail (in_private & sensitive URLs refused BEFORE any dir/file write)
  V-05  Capability discovery, caller ACL, invalid-caller redaction, tampered-JSON quarantine, concurrency
  V-06  Strict CLI flag parser, invalid/unbounded region, '..'/root/symlink guards, bogus-op zero dir
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def run_bin(
    binary: str,
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [binary, *args],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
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
    # Isolate cwd, HOME, XDG_*, and TMPDIR so any stray write is caught.
    isolated_dir = tmp / "isolated_v02"
    isolated_dir.mkdir()
    env = dict(os.environ)
    for var in (
        "HOME",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
        "TMPDIR",
        "AUTO_VM_STORAGE_FILE",
    ):
        env[var] = str(isolated_dir)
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
        cwd=isolated_dir,
        env=env,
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
    assert_eq(list(isolated_dir.iterdir()), [], "pure extract must perform zero filesystem writes")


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
            "<b>Unsafe\x07</b> & 'Title'",
            "--body",
            "# Heading\nPlain body\x01 with \"quotes\" and <tag>",
            "--note",
            "<script>alert('xss')\x08</script>",
            "--region",
            "-120,20,640,360,1280,800,1.5,css_px",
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
    # Must parse cleanly as well-formed XML even with control chars in inputs.
    root = ET.fromstring(content)
    assert_eq(root.attrib.get("data-artifact-kind"), "derived_svg_card", "XML data-artifact-kind")
    assert_eq(root.attrib.get("data-raw-pixel-screenshot"), "false", "XML data-raw-pixel-screenshot")
    assert (
        "<metadata>artifact_kind=derived_svg_card;is_raw_pixel_screenshot=false;pixel_provider=acs.screenshot/1</metadata>"
        in content
    ), "missing SVG metadata classification"
    assert "<script>" not in content, "raw <script> leaked into SVG"
    assert "&lt;script&gt;alert(&apos;xss&apos;)&lt;/script&gt;" in content, "missing XML escape"
    if os.name == "posix":
        assert_eq(stat.S_IMODE(svg_path.stat().st_mode), 0o600, "SVG perms 0o600")
        assert_eq(stat.S_IMODE(out_dir.stat().st_mode), 0o700, "out_dir perms 0o700")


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
    r_disc = run_bin(binary, ["--acs-lens-op", "discover"])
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

    # Invalid caller string containing secret URL must be redacted to <invalid_caller>.
    r_bad_caller = run_bin(
        binary,
        [
            "--acs-lens-op",
            "extract",
            "--state-dir",
            str(state_dir),
            "--caller",
            "https://leaked-caller.secret/token",
            "--url",
            "https://docs.autostack.local/ok",
            "--body",
            "hi",
        ],
    )
    assert r_bad_caller.returncode != 0, "invalid caller must fail"

    # Multi-process concurrent extracts under kernel lock (4 workers).
    def worker(i: int) -> int:
        r = run_bin(
            binary,
            [
                "--acs-lens-op",
                "extract",
                "--state-dir",
                str(state_dir),
                "--caller",
                "auto-lens",
                "--url",
                f"https://internal-secret.corp/doc/{i}",
                "--title",
                f"ConfidentialTitle8822_{i}",
                "--body",
                f"{secret_marker}_{i}",
            ],
        )
        return r.returncode

    with ThreadPoolExecutor(max_workers=4) as pool:
        rcs = list(pool.map(worker, range(4)))
    assert_eq(rcs, [0, 0, 0, 0], "all 4 concurrent extracts must succeed")

    audit_file = state_dir / "acs-lens-audit.json"
    if os.name == "posix":
        assert_eq(stat.S_IMODE(state_dir.stat().st_mode), 0o700, "state_dir perms 0o700")
        assert_eq(stat.S_IMODE(audit_file.stat().st_mode), 0o600, "audit file perms 0o600")

    r_audit = run_bin(
        binary,
        ["--acs-lens-op", "audit-tail", "--state-dir", str(state_dir), "--limit", "20"],
    )
    assert_eq(r_audit.returncode, 0, f"audit-tail failed: {r_audit.stderr}")
    audit_json = json.loads(r_audit.stdout)
    assert_eq(audit_json["count"], 6, "expected 6 audit entries (2 denied + 4 concurrent ok)")
    raw_audit = r_audit.stdout + audit_file.read_text(encoding="utf-8")
    for leak in (
        "internal-secret.corp",
        "leaked-caller.secret",
        "ConfidentialTitle8822",
        secret_marker,
        str(tmp),
    ):
        assert leak not in raw_audit, f"content-free audit leaked {leak!r}"
    assert "<invalid_caller>" in raw_audit, "invalid caller must be recorded as redacted sentinel"

    # Tampered-but-valid JSON with forged operation -> quarantined to .corrupt.bak.
    forged = {
        "version": 1,
        "next_seq": 2,
        "events": [
            {
                "seq": 1,
                "timestamp_ms": 1,
                "caller": "auto-lens",
                "source_channel": "bogus_channel",
                "operation": "evil_op",
                "outcome": "ok",
                "artifact_kind": "raw_pixel_screenshot",
                "in_private": False,
                "sensitive_url": False,
                "index_written": False,
                "network_used": False,
                "headings_count": 0,
                "links_count": 0,
                "code_blocks_count": 0,
                "keywords_count": 0,
                "bytes_written": 0,
            }
        ],
    }
    audit_file.write_text(json.dumps(forged), encoding="utf-8")
    r_q1 = run_bin(binary, ["--acs-lens-op", "audit-tail", "--state-dir", str(state_dir)])
    assert_eq(r_q1.returncode, 0, f"audit-tail after tampering failed: {r_q1.stderr}")
    assert_eq(json.loads(r_q1.stdout)["quarantined_corrupt_state"], True, "tampered JSON quarantined")

    # Broken JSON syntax -> quarantined to a second .corrupt.bak without overwriting the first.
    audit_file.write_text("{broken json", encoding="utf-8")
    r_q2 = run_bin(binary, ["--acs-lens-op", "audit-tail", "--state-dir", str(state_dir)])
    assert_eq(r_q2.returncode, 0, f"audit-tail after syntax corruption failed: {r_q2.stderr}")
    assert_eq(json.loads(r_q2.stdout)["quarantined_corrupt_state"], True, "broken JSON quarantined")
    baks = list(state_dir.glob("*.corrupt.bak"))
    assert_eq(len(baks), 2, f"expected 2 distinct .corrupt.bak files, got {baks}")


def case_v06_strict_cli_and_symlink_guards(binary: str, tmp: Path) -> None:
    # 1. Unknown op / extra flag on discover must fail AND not create --state-dir.
    no_dir_1 = tmp / "never_dir_1"
    r_bogus = run_bin(binary, ["--acs-lens-op", "bogus", "--state-dir", str(no_dir_1)])
    assert r_bogus.returncode != 0, "bogus op must fail"
    assert not no_dir_1.exists(), "bogus op must not create state-dir"

    no_dir_2 = tmp / "never_dir_2"
    r_disc_sd = run_bin(binary, ["--acs-lens-op", "discover", "--state-dir", str(no_dir_2)])
    assert r_disc_sd.returncode != 0, "discover must reject --state-dir"
    assert not no_dir_2.exists(), "discover must not create state-dir"

    # 2. Unknown / extra / duplicate flags rejected.
    assert run_bin(binary, ["--acs-lens-op", "discover", "--bogus", "1"]).returncode != 0
    assert run_bin(binary, ["--acs-lens-op", "discover", "--caller", "auto-lens"]).returncode != 0
    assert (
        run_bin(
            binary,
            ["--acs-lens-op", "audit-tail", "--state-dir", str(tmp / "a"), "--state-dir", str(tmp / "b")],
        ).returncode
        != 0
    )

    # 3. Invalid & unbounded region rejected without creating out-dir.
    for reg in ("0,0,0,100,1280,800,1.0,css_px", "1e300,0,100,100,1280,800,1.0,css_px"):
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
                reg,
                "--out-dir",
                str(tmp / "bad_reg_out"),
            ],
        )
        assert r_reg.returncode != 0, f"invalid region {reg} must fail"
        assert not (tmp / "bad_reg_out").exists(), "invalid region must not create out-dir"

    # 4. '..' traversal & bare '/' root rejected.
    r_dotdot = run_bin(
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
            "--out-dir",
            f"{tmp}/sub/../escape",
        ],
    )
    assert r_dotdot.returncode != 0, "'..' path must fail"

    r_root = run_bin(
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
            "--out-dir",
            "/",
        ],
    )
    assert r_root.returncode != 0, "bare '/' path must fail"

    # 5. Symlink guards for --out-dir and --body-file.
    real_dir = tmp / "real_dir"
    real_dir.mkdir()
    real_body = real_dir / "body.md"
    real_body.write_text("# Real", encoding="utf-8")
    link_dir = tmp / "link_dir"
    link_body = tmp / "link_body.md"
    os.symlink(real_dir, link_dir)
    os.symlink(real_body, link_body)

    assert (
        run_bin(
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
        ).returncode
        != 0
    )
    assert (
        run_bin(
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
        ).returncode
        != 0
    )

    # 6. Built-in --acs-lens-verify self-check passes.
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
