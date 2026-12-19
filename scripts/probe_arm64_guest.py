#!/usr/bin/env python3
"""OS-103: foreground-only, KVM-only ARM64 guest experiment on Spark."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import socket
import stat
import struct
import subprocess
import sys
import time

SCOPE = Path.home() / "autostack/plan-artifacts/plan-103/auto-os"
QEMU = "qemu-system-aarch64"
START, STOP = 10, 5
DEVICES = ("virtio-blk-pci", "virtio-gpu-pci", "virtio-keyboard-pci", "virtio-tablet-pci")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
        stream.write("\n")


def new_round(out):
    require(out.parent == SCOPE and SCOPE.resolve(strict=True) == SCOPE
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", out.name),
            "expected a new direct child of the registered OS-103 scope")
    meta = SCOPE.stat()
    require(meta.st_uid == os.getuid() and stat.S_IMODE(meta.st_mode) == 0o700,
            "scope must be private and owned by this user")
    require(len(os.fsencode(out / "qmp.sock")) < 108 and "," not in str(out),
            "invalid QMP socket path")
    out.mkdir(mode=0o700)


def capture(*args):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          check=True, timeout=10, env={**os.environ, "LC_ALL": "C"}).stdout


def host():
    require(platform.system() == "Linux" and platform.machine() == "aarch64",
            "requires Linux aarch64")
    require(stat.S_ISCHR(os.stat("/dev/kvm").st_mode) and os.access("/dev/kvm", os.R_OK | os.W_OK),
            "requires access to /dev/kvm")


def check(out, result):
    result.update(machine=platform.machine(), kernel=platform.release(),
                  free_bytes=shutil.disk_usage(out).free, tools={})
    for tool in (QEMU, "qemu-img", "nix"):
        path = shutil.which(tool)
        result["tools"][tool] = (dict(path=path, sha256=digest(Path(path)),
                                      version=capture(tool, "--version").splitlines()[0])
                                 if path else None)
    result["firmware"] = [str(p) for p in Path("/usr/share/AAVMF").glob("*.fd")]
    host()
    result["kvm_access"] = True
    if result["tools"][QEMU]:
        helps = {}
        for key in ("accel", "machine", "device", "display"):
            helps[key] = capture(QEMU, "-" + key, "help")
            (out / (key + ".txt")).write_text(helps[key])
        require("kvm" in helps["accel"].split() and "virt" in helps["machine"].split(),
                "QEMU lacks virt or kvm")
        result["devices"] = {d: f'"{d}"' in helps["device"] for d in DEVICES}
        result["gtk"] = "gtk" in helps["display"].split()
    missing = [name for name, tool in result["tools"].items() if tool is None]
    require(not missing, "missing tools: " + ", ".join(missing))


def remaining(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("deadline expired")
    return left


def connect(sock, path, proc, deadline):
    while True:
        require(proc.poll() is None, f"QEMU stopped before QMP: {proc.returncode}")
        sock.settimeout(remaining(deadline))
        try:
            info = path.lstat()
            require(stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid(),
                    "foreign QMP socket")
            sock.connect(str(path))
            break
        except (FileNotFoundError, ConnectionRefusedError):
            time.sleep(min(.025, remaining(deadline)))
    peer = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    pid, uid, _ = struct.unpack("iII", peer)
    require((pid, uid) == (proc.pid, os.getuid()) and proc.poll() is None,
            "QMP peer is not this round's QEMU")


class QMP:
    def __init__(self, sock, deadline, record):
        self.sock = sock
        self.deadline = deadline
        self.record = record
        self.pending = b""

    def read(self):
        while b"\n" not in self.pending:
            self.sock.settimeout(remaining(self.deadline))
            block = self.sock.recv(4096)
            require(block, "QMP closed before reply")
            self.pending += block
            require(len(self.pending) <= 65536, "oversize QMP message")
        line, self.pending = self.pending.split(b"\n", 1)
        message = json.loads(line)
        require(isinstance(message, dict), "invalid QMP message")
        require(len(self.record) < 512, "too many QMP messages")
        self.record.append(message)
        return message

    def command(self, name):
        token = secrets.token_hex(8)
        request = {"execute": name, "id": token}
        self.record.append(request)
        self.sock.settimeout(remaining(self.deadline))
        self.sock.sendall(json.dumps(request).encode() + b"\r\n")
        while True:
            response = self.read()
            if "event" not in response:
                break
            require("id" not in response and "error" not in response
                    and "return" not in response, "invalid QMP event")
        require(response.get("id") == token, f"{name}: wrong QMP id")
        require("error" not in response and isinstance(response.get("return"), dict),
                f"{name}: QMP error")
        return response["return"]

    def verify(self, name):
        hello = self.read().get("QMP")
        require(isinstance(hello, dict) and isinstance(hello.get("version"), dict)
                and isinstance(hello.get("capabilities"), list), "invalid QMP greeting")
        self.command("qmp_capabilities")
        kvm = self.command("query-kvm")
        require(kvm.get("present") is True and kvm.get("enabled") is True, "KVM inactive")
        status = self.command("query-status")
        require(status.get("running") is False and status.get("status") == "prelaunch",
                "unexpected initial QEMU state")
        require(self.command("query-name").get("name") == name, "wrong QEMU round")


def machine(directory, name, display):
    return [QEMU, "-no-user-config", "-nodefaults", "-machine", "virt", "-accel", "kvm",
            "-cpu", "host", "-S", "-smp", "4", "-m", "8192", "-nic", "none",
            "-name", name, "-display", display, "-monitor", "none", "-no-reboot",
            "-qmp", f"unix:{directory}/qmp.sock,server=on,wait=off"]


def launch(directory, record):
    name = "os103-" + secrets.token_hex(12)
    sockpath = directory / "qmp.sock"
    require(not os.path.lexists(sockpath), "existing QMP path")
    argv = machine(directory, name, "none")
    record.update(argv=argv, qmp=[], start_timeout=START, stop_timeout=STOP)
    start = time.monotonic()
    with (directory / "qemu.log").open("xb") as log, socket.socket(socket.AF_UNIX) as sock:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=log, cwd=directory, start_new_session=True)
        record["pid"] = proc.pid
        try:
            connect(sock, sockpath, proc, start + START)
            client = QMP(sock, start + START, record["qmp"])
            client.verify(name)
            require(proc.poll() is None, "QEMU exited during handshake")
            record["kvm_seconds"] = time.monotonic() - start
            client.command("quit")
            require(proc.wait(timeout=STOP) == 0, "QEMU did not exit cleanly")
        finally:
            if proc.poll() is None:
                record["forced_stop"] = True
                proc.terminate()
                try:
                    proc.wait(timeout=STOP)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=STOP)
            record.update(exit=proc.returncode, seconds=time.monotonic() - start)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "kvm"):
        command = commands.add_parser(action)
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    result = {"action": args.action, "ok": False}
    try:
        new_round(args.out)
        try:
            if args.action == "check":
                check(args.out, result)
            else:
                host()
                launch(args.out, result)
            result["ok"] = True
        except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            write_json(args.out / "result.json", result)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
