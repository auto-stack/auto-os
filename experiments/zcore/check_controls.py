#!/usr/bin/env python3
"""V-06 negative controls. Mutate one small copy, never an ESP or the source run."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from check_native import RBOOT

CASES = {
    "explicit": [("active.png", None), ("serial.log", "stop host="),
                 ("serial.log", "exit=HostLost"), ("qmp.jsonl", "f8")],
    "rq": [("serial.log", "role=adopted"), ("serial.log", "child_pid="),
           ("serial.log", "5001ms"), ("serial.log", "timeout"), ("kernel.log", "probe-only"),
           ("kernel.log", "autodesk-rqhost-app-"), ("kernel.log", "autodesk-rqhost.sock"),
           ("two.png", None), ("reopened.png", None)],
    "independent": [("serial.log", "close x="), ("one.png", None),
                    ("qmp.jsonl", "input-send-event")],
    "ipc": [("serial.log", "flock=reacquired"), ("serial.log", "flock=contended"),
            ("serial.log", "peer_pid="), ("kernel.log", "sys_connect:")],
}


def run(args):
    started = time.monotonic()
    checker = "ipc" if args.mode == "ipc" else "session"
    runner = Path(__file__).with_name(f"check_{checker}.py")
    options = ["--kernel-sha256", args.kernel_sha256, "--image-sha256", args.image_sha256,
               "--efi-sha256", args.efi_sha256]
    if checker == "session":
        options.extend(["--mode", args.mode])
    with TemporaryDirectory(prefix="zcore-evidence-") as tmp:
        root = Path(tmp) / args.run.resolve().name
        root.mkdir()
        for path in args.run.iterdir():
            if path.is_file() and path.name not in {"kernel.patch", "live.ppm"}:
                shutil.copyfile(path, root / path.name)

        def check(label, good=False):
            result = subprocess.run([sys.executable, "-B", runner, root, *options],
                                    capture_output=True, text=True, timeout=5)
            if good:
                if result.returncode or "esp=manifest-only" not in result.stdout:
                    raise ValueError(f"control failed {result.stdout} {result.stderr}")
            elif result.returncode != 1 or not result.stderr.startswith(f"OS127_{checker.upper()}_FAIL "):
                raise ValueError(f"wrong verdict for {label} {result.stdout} {result.stderr}")
            print(label, (result.stdout or result.stderr).strip())

        original = time.monotonic_ns()
        check("original", good=True)
        print(f"control_ns original {time.monotonic_ns() - original}")
        for name, token in CASES[args.mode] + [
                ("serial.log", "OS127_RUN="), ("serial.log", "StarryOS"), ("serial.log", "smoke")]:
            start = time.monotonic_ns()
            path = root / name
            data = path.read_bytes()
            if token is None:
                path.unlink()
            elif token == "StarryOS":
                path.write_bytes(data + b"\nStarryOS\n")
            elif token == "smoke":
                path.write_bytes(b"zCore upstream smoke PASS\n")
            elif token == "5001ms":
                path.write_bytes(re.sub(rb"listening after \d+ms", b"listening after 5001ms",
                                        data, count=1))
            elif token == "timeout":
                path.write_bytes(data + b"\n[auto-os-launch] did not listen within 5000ms\n")
            elif token == "probe-only":
                # Drop just the launcher's ping. Preserve client control and app connections.
                launcher = re.search(rb"spawned launcher_pid=(\d+)", (root / "serial.log").read_bytes())
                ping = b'autodesk-rqhost.sock" client=[' + launcher[1] + b','
                path.write_bytes(data.replace(ping, b"MISSING"))
            else:
                # A launcher readiness ping and client handshake share the
                # control socket. Remove its path everywhere for this case.
                limit = -1 if token == "autodesk-rqhost.sock" else 1
                changed = data.replace(token.encode(), b"MISSING", limit)
                if changed == data:
                    raise ValueError(f"no mutation for {token}")
                path.write_bytes(changed)
            check(token or name)
            path.write_bytes(data)
            print(f"control_ns {token or name} {time.monotonic_ns() - start}")
    print(f"OS127_CONTROLS_PASS {args.mode} elapsed={time.monotonic() - started:.6f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--mode", choices=CASES, required=True)
    parser.add_argument("--kernel-sha256", required=True)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--efi-sha256", default=RBOOT)
    run(parser.parse_args())
