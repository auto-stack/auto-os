#!/usr/bin/env python3
"""Minimal consumer reader example for verified ACS public catalog snapshots (PLAN-114 T-03).

Demonstrates how Website (PLAN-1465), Settings/Desktop (PLAN-115), and ACS Studio (PLAN-001)
verify and project a single versioned public snapshot without hardcoding capability lists.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import build_acs_catalog as acs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Read and project an ACS public catalog snapshot.")
    parser.add_argument(
        "--catalog",
        type=Path,
        default=REPO_ROOT / "scripts/tests/fixtures/acs/snapshots/v0.6.0-rc1/acs-catalog.public.json",
    )
    parser.add_argument(
        "--sha256-file",
        type=Path,
        default=REPO_ROOT / "scripts/tests/fixtures/acs/snapshots/v0.6.0-rc1/acs-catalog.public.sha256",
    )
    parser.add_argument("--expected-version", default=None)
    parser.add_argument("--consumer", choices=("website", "settings", "studio"), default="studio")
    parser.add_argument("--target-os", default="linux")
    parser.add_argument("--target-arch", default="arm64")
    parser.add_argument("--host", default="ace-desktop")
    args = parser.parse_args()

    expected_sha = None
    if args.sha256_file and args.sha256_file.is_file():
        expected_sha = args.sha256_file.read_text(encoding="utf-8").strip().split()[0]

    pub = acs.load_and_verify_public_catalog(
        args.catalog,
        expected_version=args.expected_version,
        expected_file_sha256=expected_sha,
    )
    if args.consumer == "website":
        projected = acs.project_for_website(pub)
    elif args.consumer == "settings":
        projected = acs.project_for_settings(
            pub,
            target_os=args.target_os,
            target_arch=args.target_arch,
            host=args.host,
        )
    else:
        projected = acs.project_for_studio(pub)

    sys.stdout.buffer.write(acs.canonical_bytes(projected))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
