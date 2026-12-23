#!/usr/bin/env python3
"""Validate OS-111 S5b-K multi-app Aunix/ARM64 acceptance matrix receipts."""

import argparse
import json
from pathlib import Path
import re
import sys

SCHEMA = "auto-os/s5bk-matrix/1"
APPS = ("015-notes", "027-file-manager", "auto-term", "028-launcher", "os-config")
MODES = ("av-independent", "av-rq", "a2r-independent", "a2r-rq")
VALID_STATUSES = ("pass", "fail", "blocked", "unverified", "excluded")
FORBIDDEN_TOKENS = ("x86_64", "x86-64", "amd64", "windows", "x11", "xvfb", "weston", "ssh")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def validate_matrix(data, expected_tools=None):
    require(isinstance(data, dict) and data.get("schema") == SCHEMA, "invalid schema")
    require(data.get("platform") == "aunix-arm64-kvm", "wrong platform")
    require(data.get("arch") == "aarch64", "wrong arch")
    require(data.get("session") == "cosmic-wayland", "wrong session")
    require(data.get("accel") == "kvm", "wrong accel")
    require(data.get("distro_commit") == "1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee", "wrong distro")

    tools = data.get("tool_sha256")
    require(isinstance(tools, dict) and tools, "missing tool_sha256")
    for k, v in tools.items():
        require(isinstance(v, str) and SHA_RE.fullmatch(v), f"invalid tool digest: {k}")
    if expected_tools is not None:
        require(tools == expected_tools, "tool_sha256 mismatch")

    cells = data.get("cells")
    require(isinstance(cells, list), "cells must be a list")
    expected_keys = {(a, m) for a in APPS for m in MODES}
    seen = set()
    for cell in cells:
        require(isinstance(cell, dict), "cell must be dict")
        app, mode = cell.get("app_id"), cell.get("mode")
        key = (app, mode)
        require(key in expected_keys, f"unexpected cell: {key}")
        require(key not in seen, f"duplicate cell: {key}")
        seen.add(key)

        status = cell.get("status")
        require(status in VALID_STATUSES, f"invalid status for {key}: {status}")
        evidence_text = json.dumps(cell.get("evidence", {}), ensure_ascii=False).lower()
        for bad in FORBIDDEN_TOKENS:
            if cell.get("platform_override"):
                raise ValueError(f"platform_override forbidden for {key}")
        plat = str(cell.get("platform", "aunix-arm64-kvm")).lower()
        arch = str(cell.get("arch", "aarch64")).lower()
        sess = str(cell.get("session", "cosmic-wayland")).lower()
        require(plat == "aunix-arm64-kvm" and arch == "aarch64" and sess == "cosmic-wayland",
                f"substituted platform receipt for {key}: {plat}/{arch}/{sess}")
        if status == "pass":
            ev = cell.get("evidence")
            require(isinstance(ev, dict), f"missing evidence for passing {key}")
            require(ev.get("wayland_verified") is True, f"missing Wayland proof for {key}")
            require(isinstance(ev.get("guest_pid"), int) and ev["guest_pid"] > 0,
                    f"missing guest_pid for {key}")
            require(isinstance(ev.get("business_summary"), str) and ev["business_summary"].strip(),
                    f"missing business_summary for {key}")
            pkg_sha = ev.get("elf_sha256")
            require(isinstance(pkg_sha, str) and SHA_RE.fullmatch(pkg_sha),
                    f"missing elf_sha256 for {key}")
            for bad in ("x86_64", "x86-64", "windows-x64"):
                require(bad not in evidence_text, f"foreign evidence marker {bad} in {key}")
            if ev.get("source_kind") in ("x11", "xvfb", "weston", "ssh", "x86_64", "windows"):
                raise ValueError(f"forbidden evidence source_kind for {key}: {ev.get('source_kind')}")
        elif status == "excluded":
            require(isinstance(cell.get("reason"), str) and cell["reason"].strip(),
                    f"missing exclusion reason for {key}")
        else:
            require(isinstance(cell.get("reason"), str) and cell["reason"].strip(),
                    f"missing reason for {status} {key}")

    missing = expected_keys - seen
    require(not missing, f"missing cells: {sorted(missing)}")
    counts = {s: sum(1 for c in cells if c["status"] == s) for s in VALID_STATUSES}
    return {"ok": True, "total_cells": len(cells), "counts": counts}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matrix", type=Path, required=True)
    p.add_argument("--expected-tools", type=Path)
    args = p.parse_args()
    data = json.loads(args.matrix.read_text())
    expected = json.loads(args.expected_tools.read_text()) if args.expected_tools else None
    summary = validate_matrix(data, expected)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
