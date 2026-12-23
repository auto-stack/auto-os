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
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import time

ARTIFACTS_ROOT = Path.home() / "autostack/plan-artifacts"
DEFAULT_SCOPE = ARTIFACTS_ROOT / "plan-103/auto-os"
QEMU = "qemu-system-aarch64"
START, STOP = 10, 5
DEVICES = ("virtio-blk-pci", "virtio-gpu-pci", "virtio-keyboard-pci", "virtio-tablet-pci")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def resolve_scope(raw=None):
    if raw is None:
        raw = os.environ.get("ARM64_GUEST_SCOPE")
    if not raw:
        return DEFAULT_SCOPE
    candidate = Path(raw)
    require(candidate.is_absolute() and ".." not in candidate.parts, "scope must be absolute")
    require(not any(p.is_symlink() for p in (candidate, *candidate.parents) if p != Path("/")),
            "symlink in scope path")
    root = ARTIFACTS_ROOT.resolve(strict=True)
    require(candidate.resolve(strict=False).is_relative_to(root) and candidate != root,
            "scope outside plan-artifacts")
    return candidate


SCOPE = resolve_scope()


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
            "expected a new direct child of the registered guest scope")
    meta = SCOPE.stat()
    require(meta.st_uid == os.getuid() and stat.S_IMODE(meta.st_mode) == 0o700,
            "scope must be private and owned by this user")
    require(len(os.fsencode(out / "reopen/qmp.sock")) < 108 and "," not in str(out),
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


def launch(directory, record, guest=None):
    name = "os103-" + secrets.token_hex(12)
    sockpath = directory / "qmp.sock"
    require(len(os.fsencode(sockpath)) < 108, "QMP socket path too long")
    require(not os.path.lexists(sockpath), "existing QMP path")
    display = "gtk,gl=off" if guest and guest["desktop"] else "none"
    argv = machine(directory, name, display)
    if guest:
        argv += boot_args(directory, name, guest)
    record.update(argv=argv, qmp=[], start_timeout=START, stop_timeout=STOP)
    start = time.monotonic()
    env = {**os.environ, "HOME": str(directory), "TMPDIR": str(directory),
           "XDG_CACHE_HOME": str(directory / "cache"), "XDG_CONFIG_HOME": str(directory / "config"),
           "GSETTINGS_BACKEND": "memory"}
    with (directory / "qemu.log").open("xb") as log, socket.socket(socket.AF_UNIX) as sock:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=log, cwd=directory, env=env, start_new_session=True)
        record["pid"] = proc.pid
        try:
            connect(sock, sockpath, proc, start + START)
            client = QMP(sock, start + START, record["qmp"])
            client.verify(name)
            require(proc.poll() is None, "QEMU exited during handshake")
            record["kvm_seconds"] = time.monotonic() - start
            exe = Path("/proc", str(proc.pid), "exe")
            record.update(executable=str(exe.resolve(strict=True)), executable_sha256=digest(exe))
            if guest:
                try:
                    observe(client, directory, name, guest, record, start)
                except (OSError, ValueError, KeyboardInterrupt):
                    if proc.poll() is None:
                        record["powerdown_requested"] = True
                        client.deadline = time.monotonic() + STOP
                        try:
                            client.command("system_powerdown")
                            proc.wait(timeout=STOP)
                        except (ValueError, OSError, subprocess.TimeoutExpired):
                            pass  # Preserve the initial failure, then reap this child below.
                    raise
            else:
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


STORE = Path("/nix/store")
DISTRO = "1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee"
LOCK = "aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba"
DESKTOP = "72ffa04ee1f41c405c43a5f33814f69b41b0862e24b1ff1b7b7d1c1c5b353ef8"
BOOT, INTERACTIVE = 180, 1200


def validate_bundle(bundle, profile, expected):
    require(bundle.parent == STORE and bundle.resolve(strict=True) == bundle
            and re.fullmatch(r"[0-9a-z]{32}-os103-" + profile, bundle.name),
            "not the selected Nix store output")
    files = {"Image", "initrd", "root.raw", "manifest.json"}
    require({p.name for p in bundle.iterdir()} == files | {"SHA256SUMS"}, "incomplete bundle")
    for p in [bundle, *bundle.iterdir()]:
        info = p.lstat()
        require(info.st_uid in (0, os.getuid()) and not info.st_mode & 0o222
                and (p == bundle or stat.S_ISREG(info.st_mode) and info.st_size),
                f"unsafe bundle entry: {p.name}")
    sums = (bundle / "SHA256SUMS").read_text().splitlines()
    require(len(sums) == len(files), "incomplete hashes")
    hashes = {}
    for line in sums:
        sha, name = line.split("  ")
        require(name in files and name not in hashes and digest(bundle / name) == sha,
                f"bad hash: {name}")
        hashes[name] = sha
    m = json.loads((bundle / "manifest.json").read_bytes())
    require(isinstance(m, dict) and m.get("system") == "aarch64-linux" and m.get("machine") == "virt"
            and m.get("profile") == profile and m.get("console") == "ttyAMA0"
            and m.get("disk") == "raw" and m.get("root") == "/dev/vda"
            and re.fullmatch(r"/nix/store/[0-9a-z]{32}-nixos-system-[a-zA-Z0-9.+_-]+/init", m["init"])
            and {"virtio_pci", "virtio_blk", "ext4"}.issubset(m["drivers"]),
            "guest configuration mismatch")
    require(all(m[key] is (profile == "cosmic") for key in ("cosmic", "greeter"))
            and (profile == "probe" or m["graphics"] is True), "unexpected desktop")
    source = m["source"]
    encoded = (json.dumps(source, indent=2, sort_keys=True) + "\n").encode()
    require(hashlib.sha256(encoded).hexdigest() == expected and source["distro"] == DISTRO
            and source["sha256"]["flake.lock"] == LOCK
            and source["sha256"]["upstream/modules/desktop-cosmic.nix"] == DESKTOP,
            "source mismatch")
    with (bundle / "Image").open("rb") as kernel:
        require(kernel.read(64)[56:60] == b"ARM\x64", "not a Linux ARM64 Image")
    with (bundle / "root.raw").open("rb") as disk:
        disk.seek(1024)
        header = disk.read(256)
        require(header[56:58] == b"\x53\xef" and header[120:136].rstrip(b"\0") == b"os103",
                "wrong ext4 base")
    return m, hashes


def verify_overlay(layer, base):
    require(layer.resolve(strict=True) == layer and layer.is_file()
            and layer.stat().st_uid == os.getuid() and layer.stat().st_nlink == 1,
            "unsafe overlay")
    info = json.loads(capture("qemu-img", "info", "--output=json", "-f", "qcow2", str(layer)))
    require(info["format"] == "qcow2" and info["backing-filename-format"] == "raw"
            and info["backing-filename"] == info["full-backing-filename"] == str(base)
            and info["virtual-size"] == base.stat().st_size, "wrong backing disk")
    return info


def boot_args(directory, name, guest):
    nonce = name.removeprefix("os103-")
    bundle = guest["bundle"]
    # The systemd initrd already declares /dev/vda. A second device root=
    # creates sysroot.mount twice, even when activation appears to succeed.
    args = ["-kernel", str(bundle / "Image"), "-initrd", str(bundle / "initrd"),
            "-append", f"console=ttyAMA0 root=fstab init={guest['init']} os103.round={nonce}",
            "-serial", "file:" + str(directory / "serial.log"),
            "-drive", f"file={guest['layer']},format=qcow2,if=none,id=os103",
            "-device", "virtio-blk-pci,drive=os103"]
    if guest["desktop"]:
        # Use a separate, same-round control channel for guest keys and
        # screendumps. Never race the lifecycle client's event stream.
        console = directory / "console.sock"
        require(len(os.fsencode(console)) < 108 and not os.path.lexists(console),
                "unavailable private console socket")
        args.extend(["-qmp", f"unix:{console},server=on,wait=off"])
        for device in DEVICES[1:]:
            args.extend(["-device", device])
    return args


def witness(log, nonce, guest):
    lines = [line.split() for line in log.splitlines() if line.startswith("OS103 ")]
    require(len(lines) == 1 and len(lines[0]) == 7, "missing or ambiguous guest witness")
    _, token, arch, system, previous, kernel, boot_id = lines[0]
    require(token == nonce and arch == "aarch64" and system + "/init" == guest["init"]
            and previous == guest["previous"]
            and re.fullmatch("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot_id),
            "guest witness does not match this boot")
    return dict(nonce=token, arch=arch, system=system, previous=previous,
                kernel=kernel, boot_id=boot_id)


def observe(client, directory, name, guest, record, start):
    client.command("cont")
    status = client.command("query-status")
    require(status.get("running") is True and status.get("status") == "running", "guest did not run")
    nonce = name.removeprefix("os103-")
    serial = directory / "serial.log"
    record.update(boot_timeout=BOOT, interactive_timeout=INTERACTIVE if guest["desktop"] else 0)
    client.deadline = start + BOOT
    with serial.open("rb") as stream:
        transcript = bytearray()
        while True:
            try:
                status = Path("/proc", str(record["pid"]), "status").read_text()
                rss = re.search(r"VmHWM:\s*(\d+) kB", status)
                if rss:
                    record["peak_rss_kib"] = int(rss[1])
            except (FileNotFoundError, ProcessLookupError):
                pass  # QMP may already have a final buffered event.
            if "userspace" not in record:
                transcript.extend(stream.read(1024 * 1024))
                require(len(transcript) < 16 * 1024**2, "excessive serial boot log")
                if re.search(rb"(?m)^OS103 [^\n]+\n", transcript):
                    record["userspace"] = witness(transcript.decode(errors="replace"), nonce, guest)
                    record["boot_seconds"] = time.monotonic() - start
                    client.deadline = time.monotonic() + (INTERACTIVE if guest["desktop"] else 30)
            if b"\n" not in client.pending and not select.select(
                    [client.sock], [], [], min(.2, remaining(client.deadline)))[0]:
                continue
            event = client.read()
            if event.get("event") == "SHUTDOWN":
                require(event.get("data", {}).get("guest") is True
                        and event["data"].get("reason") == "guest-shutdown", "host shutdown")
                break
    final = witness(serial.read_text(errors="replace"), nonce, guest)
    # Shutdown may race the last serial read, even on a healthy guest.
    if "userspace" not in record:
        record.update(userspace=final, boot_upper_bound_seconds=time.monotonic() - start)
    require(final == record["userspace"], "serial witness changed")


def run(args, result):
    desktop = args.profile == "cosmic"
    manifest, hashes = validate_bundle(args.bundle, args.profile, args.source_sha256)
    base = args.bundle / "root.raw"
    result.update(profile=args.profile, hashes=hashes, manifest=manifest, boots=[],
                  desktop_interaction="unverified", counter="unverified")
    if desktop:
        require("gtk" in capture(QEMU, "-display", "help").split(), "no GTK frontend")
    try:
        # Only the second boot can reuse a disk, and only within this process.
        for step in (("cold",) if desktop else ("cold", "reopen", "fresh")):
            folder = args.out / step
            folder.mkdir(mode=0o700)
            record = {"step": step}
            result["boots"].append(record)
            previous = "empty"
            if step == "reopen":
                previous = result["boots"][0]["userspace"]["nonce"]
            else:
                layer = folder / "layer.qcow2"
                require(not os.path.lexists(layer), "existing overlay")
                capture("qemu-img", "create", "-f", "qcow2", "-F", "raw", "-b", str(base), str(layer))
            record["image"] = verify_overlay(layer, base)
            guest = dict(desktop=desktop, bundle=args.bundle, init=manifest["init"],
                         layer=layer, previous=previous)
            launch(folder, record, guest)
            record["allocated_bytes"] = layer.stat().st_blocks * 512
            require(record["userspace"]["boot_id"] not in
                    [b["userspace"]["boot_id"] for b in result["boots"][:-1]], "old boot id")
    finally:
        result["base_after"] = digest(base)
    require(result["base_after"] == hashes["root.raw"], "base changed")


def interrupted(signum, frame):
    raise KeyboardInterrupt(f"signal {signum}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "kvm", "run"):
        command = commands.add_parser(action)
        command.add_argument("--out", type=Path, required=True)
        if action == "run":
            command.add_argument("--profile", required=True, choices=("probe", "cosmic"))
            command.add_argument("--bundle", type=Path, required=True)
            command.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    for signum in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(signum, interrupted)
    result = {"action": args.action, "ok": False}
    try:
        new_round(args.out)
        try:
            if args.action == "check":
                check(args.out, result)
            else:
                host()
                if args.action == "run":
                    run(args, result)
                else:
                    launch(args.out, result)
            result["ok"] = True
        except (KeyError, TypeError, OSError, ValueError, subprocess.SubprocessError,
                KeyboardInterrupt) as exc:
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
