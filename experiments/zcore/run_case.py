#!/usr/bin/env python3
"""Time one complete PLAN-127 case against artifacts pinned at preparation."""
import time

START = time.monotonic_ns()

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from check_native import CONFIG, EFI, IMAGE, KERNEL, RBOOT, require

HERE = Path(__file__).resolve().parent
MODES = ("independent", "rq", "explicit")
CASES = ("native", "ipc", "verify-independent", "verify-rq", "bad-independent", "bad-rq", *MODES)


def report(phase, start):
    print(f"{phase}_ns={time.monotonic_ns() - start}", flush=True)


def boot(root, command, *, ps2=False, mode=None):
    start = time.monotonic_ns()
    env = dict(os.environ, KVM="1", RAM="3G", GRAPHIC="on", INPUT="ps2" if ps2 else "virtio",
               LOG="warn" if mode else "info")
    with subprocess.Popen(["bash", HERE / "boot.sh", root, "/bin/" + command], env=env) as guest:
        if mode:
            # One driver per new socket. Always reap boot.sh (and its bounded
            # QEMU child) before checking the ESP or returning a failure.
            driver = subprocess.Popen([sys.executable, "-B", HERE / "drive_session.py", root, mode])
            status = guest.wait()
            if status and driver.poll() is None:
                driver.terminate()
            require(driver.wait() == 0, "QMP driver failed")
        require(guest.wait() == 0, "guest boot failed")
    report(root.name + "_boot", start)
    require(hashlib.sha256((root / "kernel.patch").read_bytes()).hexdigest()
            == os.environ["PATCH_SHA256"], "kernel source differs from prepared tree")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--discard-esp", action="store_true",
                        help="remove only this run's private boot copies after full verification")
    args = parser.parse_args()
    case, root = args.case, args.directory.absolute()
    for key in ("KERNEL", "KERNEL_SHA256", "IMAGE", "IMAGE_SHA256", "PATCH_SHA256", "Z"):
        require(os.environ.get(key), "missing preparation pin " + key)
    require(not root.exists() and not root.is_symlink(), "use a fresh run directory")
    options = ["--kernel-sha256", os.environ["KERNEL_SHA256"],
               "--image-sha256", os.environ["IMAGE_SHA256"],
               "--efi-sha256", os.environ.get("EFI_SHA256", RBOOT)]
    if case == "native":
        boot(root, "supervise")
        checker = "native"
    elif case == "ipc":
        rights = root.with_name(root.name + "-rights")
        boot(root, "ipc-dyn", ps2=True)
        boot(rights, "probe?rights", ps2=True)
        checker = "ipc"
        options.extend(["--rights-dir", rights, "--rights-image-sha256", os.environ["IMAGE_SHA256"]])
    elif case in MODES:
        boot(root, "session?" + case, mode=case, ps2=True)
        checker = "session"
        options.extend(["--mode", case])
    else:
        kind, mode = case.split("-")
        boot(root, "launch?" + mode + "?verify")
        checker = "verify"
        options.extend(["--mode", mode])
        if kind == "bad":
            options.append("--negative")
    start = time.monotonic_ns()
    subprocess.run([sys.executable, "-B", HERE / f"check_{checker}.py", root, *options], check=True)
    report("assert", start)
    if args.discard_esp:
        # Unlink only the four generated files in each newly created ESP.
        # Keep the preparation inputs, manifests, logs and screenshots.
        start = time.monotonic_ns()
        for run_dir in ([root, rights] if case == "ipc" else [root]):
            for name in (CONFIG, EFI, KERNEL, IMAGE):
                (run_dir / name).unlink()
            for directory in ("esp/EFI/Boot", "esp/EFI/zCore", "esp/EFI", "esp"):
                (run_dir / directory).rmdir()
        report("cleanup", start)
    require(time.monotonic_ns() - START <= 10_000_000_000, "case exceeded 10 seconds")


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"OS127_CASE_FAIL {error}")
    finally:
        report("case", START)
