#!/usr/bin/env python3
"""Run V-02 in an already booted minimal guest and close that VM."""
import argparse
import os
from pathlib import Path
import socket
import time

from check_results import NATIVE, check_native, require
from observe import Monitor


def probe(directory):
    log = directory / "serial.log"
    boot = log.read_bytes()
    require(b"Welcome to Starry OS!" in boot and b"target = x86_64-unknown-none" in boot
            and b"root@starry:" in boot, "minimal StarryOS guest not ready")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(2)
        sock.connect(str(directory / "qmp"))
        monitor = Monitor(sock)
        try:
            command = "uname -a; sha256sum /hello-ac.elf; sh /native.sh /hello-ac.elf; echo OS125_RC=$?\r"
            fd = os.open(directory / "console.in", os.O_WRONLY | os.O_NONBLOCK)
            with os.fdopen(fd, "wb") as uart:
                uart.write(command.encode())
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                output = log.read_bytes()[len(boot):].decode(errors="replace")
                if "root@starry:" in output:
                    break
                time.sleep(.02)
            else:
                raise TimeoutError("no shell prompt after native command")
            require(f"{NATIVE}  /hello-ac.elf" in output.splitlines(), "wrong guest ELF")
            check_native(output)
            require("OS125_RC=0" in output.splitlines(), "native script failed")
        finally:
            monitor.request("quit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    probe(parser.parse_args().directory)
    print("Minimal StarryOS native check passed")
