#!/usr/bin/env python3
"""
PLAN-138 (ACS-15): Brick-named forwarding entrypoint for downloads policy
provisioning (`download-brick` / `downloads.fpack/1`).

Per Roadmap ACS-15 §3 ("脚本更名先保留旧调用入口"), this thin wrapper delegates
all CLI arguments unchanged to `scripts/fp_provision_downloads_policy.py` so both
the new Brick name and legacy `fp_provision_*` invocations stay 100% identical.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def main() -> int:
    legacy = Path(__file__).resolve().with_name("fp_provision_downloads_policy.py")
    if not legacy.is_file():
        print(f"error: legacy provisioning script missing: {legacy}", file=sys.stderr)
        return 1
    os.execv(sys.executable, [sys.executable, str(legacy), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
