#!/usr/bin/env python3
"""Test receiver process for PLAN-115 (ACS-16B) V-02 route verification.

Records every validated delivery received from `ui-desktop --acs-route-replay`
into a JSONL log file without executing any business action or shell command.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True)
    args = parser.parse_args()

    record = {
        "outcome": os.environ.get("AUTO_OS_ACS_RECEIVER_OUTCOME", ""),
        "protocol": os.environ.get("AUTO_OS_ACS_RECEIVER_PROTOCOL", ""),
        "app": os.environ.get("AUTO_OS_ACS_RECEIVER_APP", ""),
        "focus_count": int(os.environ.get("AUTO_OS_ACS_RECEIVER_FOCUS_COUNT", "0")),
        "spawn_count": int(os.environ.get("AUTO_OS_ACS_RECEIVER_SPAWN_COUNT", "0")),
        "route_protocol": os.environ.get("AUTO_OS_ACS_ROUTE_PROTOCOL", ""),
        "route_packet": os.environ.get("AUTO_OS_ACS_ROUTE_PACKET", ""),
        "route_key": os.environ.get("AUTO_OS_ACS_ROUTE_KEY", ""),
        "route_view": os.environ.get("AUTO_OS_ACS_ROUTE_VIEW", ""),
        "business_actions": 0,
    }
    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
