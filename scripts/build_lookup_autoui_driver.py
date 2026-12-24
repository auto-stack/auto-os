#!/usr/bin/env python3
"""Explicit PRE-TEST build stage for the AutoUI manifest daemon verification driver.

Links host/quick-lookup/tools/autoui_daemon_driver.rs against the prebuilt debug
`libauto_ui_runtime` rlib in AutoUI's target dir (zero rebuild of auto-ui crates).
Prints the exact driver binary path and sha256. Never run from inside a test case.
"""
from __future__ import annotations

import argparse
import hashlib
import glob
import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="output driver exe path")
    ap.add_argument("--auto-ui", default=os.environ.get("AUTO_UI_ROOT", "D:/autostack/auto-ui"))
    args = ap.parse_args()

    deps = Path(args.auto_ui).resolve() / "target" / "debug" / "deps"
    candidates = sorted(deps.glob("libauto_ui_runtime-*.rlib"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        print(json.dumps({"ok": False, "error": "prebuilt libauto_ui_runtime rlib missing; build auto-ui debug first"}))
        return 2
    rlib = candidates[0]
    native_dirs = []
    for pat in ("windows_x86_64_msvc-0.52.6/lib", "windows_x86_64_msvc-0.53.1/lib"):
        native_dirs.extend(glob.glob(f"C:/Users/zhaop/.cargo/registry/src/*/{pat}"))
    native_dirs.extend(d for d in glob.glob(str(Path(args.auto_ui).resolve() / "target/debug/build/*/out")) if os.path.isdir(d))

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    src = Path(__file__).resolve().parents[1] / "host" / "quick-lookup" / "tools" / "autoui_daemon_driver.rs"
    cmd = ["rustc", "--edition=2021", "-C", "debuginfo=0", str(src),
           "--extern", f"auto_ui_runtime={rlib}", "-L", f"dependency={deps}"]
    for d in native_dirs:
        cmd += ["-L", f"native={d}"]
    cmd += ["-o", str(out)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        print(res.stdout)
        print(res.stderr, file=sys.stderr)
        print(json.dumps({"ok": False, "error": "rustc driver link failed"}))
        return 1
    h = hashlib.sha256(out.read_bytes()).hexdigest()
    print(json.dumps({"ok": True, "driver": str(out), "rlib": str(rlib), "sha256": h}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
