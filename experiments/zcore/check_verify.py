#!/usr/bin/env python3
"""Check a guest installation preflight. This does not assess any window."""
import argparse
from pathlib import Path
import re
import sys

from check_native import RBOOT, check_boot, once, ordered, require

COUNTER = "407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f"
CORRUPT = "68b4ceda480b9db46df3136c67d3732930f413618ccaaf7ecd309b47eceede40"
ROOT = "/opt/autoos"
TARGET = ROOT + "/share/autoos/packages/counter/bin/autonix-counter"


def check(args):
    root = args.run_dir.absolute()
    mode = args.mode
    init = f"/bin/launch?{mode}?verify"
    cmd = f"LOG=info:OS127_RUN={root.name}:ROOTPROC={init}"
    esp = check_boot(root, cmd, args.kernel_sha256, args.image_sha256, args.efi_sha256)
    serial, kernel = [(root / f"{name}.log").read_text(encoding="utf-8")
                      for name in ("serial", "kernel")]
    for text in (serial, kernel):
        once(text, "OS127_RUN=")
        once(text, f'cmdline: "{cmd}",')
        require(not re.search(r"panick|failed to handle|unsupported trap|StarryOS|LibOS|"
                              r"OS125_|OS127_(?:NATIVE|PROBE)|spawned", text, re.I),
                "unexpected launch or fault")
    once(serial, "OS127_LAUNCH argv")
    once(serial, "OS127_LAUNCH env")
    once(serial, f"OS127_LAUNCH argv {ROOT}/bin/ui-desktop --launch-installed counter "
         f"--render-mode {mode} --packages-root {ROOT}/share/autoos/packages "
         f"--release-manifest {ROOT}/share/autoos/releases/counter.release.json --verify-only\n")
    once(serial, f"AUTO_OS_RQHOST_LAUNCHER={ROOT}/libexec/autoos/tools-checked-av/bin/auto-ui-tool ")
    for key in ("Run Linux process:", "execve:", "exit_group:", "exited with code"):
        once(kernel, key)
    require("fork:" not in kernel and "clone: flags=" not in kernel, "child process")
    code = int(args.negative)
    exit_match = re.search(r'zcore::utils\] process "root"\((\d+)\) exited with code (-?\d+)\n',
                           kernel)
    require(exit_match and int(exit_match[2]) == code, "unexpected root exit status")
    ordered(kernel, "zcore] Boot options:", f'root_proc: "{init}",',
            "zcore::fs] Opening the rootfs...",
            f'Run Linux process: args=["/bin/launch", "{mode}", "verify"]',
            f'execve: path: "{ROOT}/bin/ui-desktop",',
            f'path="{ROOT}/share/autoos/releases/counter.release.json"',
            f"exit_group: code={code}\n", exit_match[0], "shutdown...")
    verify = kernel.split("counter.release.json\"", 1)[-1].split("exit_group:", 1)[0]
    require(verify.count(f'openat: dir_fd=FileDesc(-100), path="{TARGET}",') == 2,
            "missing or repeated Counter ELF checks")
    require(kernel.rstrip().endswith("shutdown..."), "unexpected kernel tail")
    if args.negative:
        once(serial, f"elf_sha256 mismatch (expected {COUNTER}, actual {CORRUPT})")
        require("verified launcher_pid=" not in serial, "accepted corrupt image")
    else:
        once(serial, f"[auto-os-launch] verified launcher_pid={exit_match[1]} app_id=counter "
             f"render_mode={mode} target={TARGET} elf_sha256={COUNTER} ")
        require("ERROR" not in kernel and "Error:" not in serial, "unexpected error")
    print(f"OS127_PREFLIGHT_PASS run={root.name} mode={mode} negative={args.negative} "
          f"esp={esp} window=not-tested")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--mode", choices=("independent", "rq"), required=True)
    parser.add_argument("--negative", action="store_true")
    parser.add_argument("--kernel-sha256", required=True)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--efi-sha256", default=RBOOT)
    try:
        check(parser.parse_args())
    except (OSError, ValueError, IndexError) as exc:
        print(f"OS127_PREFLIGHT_FAIL {exc}", file=sys.stderr)
        sys.exit(1)
