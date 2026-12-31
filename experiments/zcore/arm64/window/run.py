"""PLAN-159 (K-05 D) graphical QEMU runner for Aunix KVM, zCore TCG, and zCore KVM.

All preparation is explicit and outside this runner. Host interacts with the
guest solely through PL011 serial and QMP (input-send-event + screendump).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import struct
import subprocess as sp
import sys
import time

from PIL import Image

from profile159 import (
    AUNIX_RAM, CASES, HEIGHT, HERE, LIMITS, P, ROOT_SHA, TOOLS, WIDTH,
    ZCORE_RAM, ab, fresh, load, plain, read, require, scope, sha, write,
)

sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from probe_arm64_guest import QMP, connect, remaining

# Counter button click offsets relative to client surface origin (x, y).
# Verified against the frozen Aunix ARM64 KVM baseline (T-02).
BTN_PLUS = (167, 72)
BTN_RESET = (124, 72)

FRAME_RE = re.compile(
    r"OS159_DISPLAY frame=(\d+) pid=([1-9]\d*) uid=(\d+) x=(\d+) y=(\d+) "
    r"width=(\d+) height=(\d+) close=(\d+),(\d+)\n"
)


class Monitor(QMP):
    def __init__(self, sock, deadline, record, event_log: Path):
        super().__init__(sock, deadline, record)
        self.event_log = event_log

    def _log(self, cmd, reply):
        with self.event_log.open("a") as f:
            print(json.dumps([time.monotonic(), cmd, reply]), file=f)

    def ask(self, name, **args):
        token = secrets.token_hex(8)
        msg = dict(execute=name, id=token)
        if args:
            msg["arguments"] = args
        self.sock.settimeout(remaining(self.deadline))
        self.sock.sendall(json.dumps(msg).encode() + b"\r\n")
        reply = self.read()
        while "event" in reply:
            reply = self.read()
        self._log(msg, reply)
        require(reply.get("id") == token and "return" in reply, f"{name}: {reply}")
        return reply["return"]

    def start(self, r):
        require("QMP" in self.read(), "QMP greeting")
        self.command("qmp_capabilities")
        self.command("query-name")
        self.command("query-kvm")
        self.command("query-status")
        r["gic"] = self.ask("query-gic-capabilities")
        self._check_handshake(r, paused=True)
        self.command("cont")
        self.command("query-status")
        self._check_handshake(r, paused=False)

    @staticmethod
    def _check_handshake(r, paused: bool):
        by_cmd = {}
        for item in r["qmp"]:
            if "execute" in item:
                by_cmd[item["execute"]] = item
        # Replies follow each execute entry in self.record (QMP base appends both).
        replies = {}
        for i in range(0, len(r["qmp"]) - 1):
            if "execute" in r["qmp"][i] and "return" in r["qmp"][i + 1]:
                replies[r["qmp"][i]["execute"]] = r["qmp"][i + 1]["return"]
        kvm = replies.get("query-kvm", {})
        want_kvm = r["mode"] != "tcg"
        require(kvm.get("present") is True, f"query-kvm present: {kvm}")
        require(kvm.get("enabled") is want_kvm, f"query-kvm enabled: {kvm} want={want_kvm}")
        status = replies.get("query-status", {})
        want_st = "prelaunch" if paused else "running"
        require(status.get("status") == want_st, f"query-status: {status} want={want_st}")


def qemu_argv(m: dict, mode: str, token: str, tools: Path = TOOLS) -> list[str]:
    qemu = str(tools / "usr/bin/qemu-system-aarch64")
    base = [
        qemu, "-L", str(tools / "usr/share/qemu"), "-no-user-config", "-nodefaults",
        "-name", f"os159-{token}",
        "-no-reboot", "-display", "none", "-monitor", "none", "-nic", "none",
        "-qmp", "unix:qmp.sock,server=on,wait=off", "-S", "-serial", "stdio",
    ]
    if mode == "aunix":
        append = (
            f"console=tty1 console=ttyAMA0 vt.global_cursor_default=0 root=fstab init={m['aunix']['init']} "
            f"systemd.mask=greetd.service systemd.mask=os103-password.service "
            f"systemd.mask=serial-getty@ttyAMA0.service os103.round={token} os153={token}"
        )
        return [
            *base, "-machine", "virt", "-accel", "kvm", "-cpu", "host",
            "-smp", "4", "-m", "4096",
            "-kernel", "Image", "-initrd", "initrd", "-append", append,
            "-drive", "file=layer.qcow2,format=qcow2,if=none,id=root",
            "-device", "virtio-blk-pci,drive=root",
            "-drive", "file=payload.ext4,format=raw,if=none,id=payload,readonly=on",
            "-device", "virtio-blk-pci,drive=payload",
            "-device", f"virtio-gpu-pci,xres={WIDTH},yres={HEIGHT}",
            "-device", "virtio-keyboard-pci",
            "-device", "virtio-tablet-pci",
        ]
    if mode == "tcg":
        mach = ["-machine", "virt,gic-version=2", "-accel", "tcg", "-cpu", "cortex-a72"]
    elif mode == "kvm":
        mach = ["-machine", "virt,gic-version=2,kernel-irqchip=off", "-accel", "kvm", "-cpu", "host"]
    else:
        raise ValueError(f"unknown mode {mode}")
    return [
        *base, *mach, "-smp", "1", "-m", ZCORE_RAM,
        "-bios", "QEMU_EFI.fd",
        "-boot", m["zcore"]["boot_menu"],
        "-drive", "if=none,id=boot,file=esp.img,format=raw,readonly=on",
        "-device", "virtio-blk-pci,drive=boot,bootindex=1",
        "-drive", "file=rootfs.sfs,if=none,format=raw,id=x0,readonly=on",
        "-device", "virtio-blk-device,drive=x0,bus=virtio-mmio-bus.0",
        "-device", f"virtio-gpu-device,xres={WIDTH},yres={HEIGHT}",
        "-device", "virtio-tablet-device",
        "-device", "virtio-keyboard-device",
    ]


def copy_media(m: dict, d: Path, r: dict, tools: Path = TOOLS):
    if r["mode"] == "aunix":
        bundle = Path(m["aunix"]["bundle"])
        for name in ("Image", "initrd"):
            src = bundle / name
            dst = d / name
            shutil.copyfile(src, dst)
            dst.chmod(0o400)
            require(sha(dst) == m["aunix"]["sha256"][name], name)
            r["copies"][name] = dst.stat().st_ino
        pay = m["aunix"]["payload"]
        dst = d / "payload.ext4"
        shutil.copyfile(pay["path"], dst)
        dst.chmod(0o400)
        require(sha(dst) == pay["sha256"], "payload.ext4")
        r["copies"]["payload.ext4"] = dst.stat().st_ino
        base = bundle / "root.raw"
        r["base_before"] = sha(base)
        require(r["base_before"] == ROOT_SHA, "changed Aunix root.raw")
        sp.run(
            [tools / "usr/bin/qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw",
             "-b", str(base), "layer.qcow2"],
            cwd=d, env=ab.env(tools), check=True,
        )
        r["overlay"] = json.loads(sp.check_output(
            [tools / "usr/bin/qemu-img", "info", "--output=json", "-f", "qcow2", "layer.qcow2"],
            cwd=d, env=ab.env(tools),
        ))
        r["copies"]["layer.qcow2"] = (d / "layer.qcow2").stat().st_ino
    else:
        for name, item in (
            ("QEMU_EFI.fd", m["zcore"]["firmware"]),
            ("esp.img", m["zcore"]["esp"]),
            ("rootfs.sfs", m["zcore"]["rootfs"]),
        ):
            dst = d / name
            shutil.copyfile(item["path"], dst)
            dst.chmod(0o400)
            require(sha(dst) == item["sha256"], name)
            r["copies"][name] = dst.stat().st_ino


def read_serial_text(d: Path, mode: str) -> str:
    if mode == "aunix":
        p = d / "serial.log"
        return p.read_text(errors="replace") if p.exists() else ""
    p = d / "serial.raw"
    if not p.exists():
        return ""
    raw = p.read_bytes()
    # Extract user UART bytes outside STX(0x02)..ETX(0x03) kernel debug framing.
    out = bytearray()
    in_debug = False
    for b in raw:
        if b == 2:
            in_debug = True
        elif b == 3:
            in_debug = False
        elif not in_debug:
            out.append(b)
    return out.decode("utf-8", errors="replace")


def abs_coords(x: int, y: int) -> tuple[int, int]:
    ax = max(0, min(32767, (x * 32768 + 16384) // WIDTH))
    ay = max(0, min(32767, (y * 32768 + 16384) // HEIGHT))
    return ax, ay


def drive_guest(proc, d: Path, r: dict, mon: Monitor, deadline: float):
    mode = r["mode"]
    case = r["case"]
    mon.deadline = deadline
    captures: list[dict] = []

    def wait_cond(pred, desc: str, timeout: float | None = None):
        until = deadline if timeout is None else min(deadline, time.monotonic() + timeout)
        while True:
            val = pred()
            if val:
                return val
            if proc.poll() is not None:
                raise RuntimeError(f"guest exited early ({proc.returncode}) while waiting for {desc}")
            if time.monotonic() >= until:
                raise TimeoutError(f"timeout waiting for {desc}")
            time.sleep(0.015)

    def screendump(step: str) -> Image.Image:
        ppm = d / f"{step}.ppm"
        png = d / f"{step}.png"
        mon.ask("screendump", filename=str(ppm))
        with Image.open(ppm) as img:
            img.load()
            img.save(png)
            copy = img.copy()
        ppm.unlink(missing_ok=True)
        captures.append(dict(step=step, file=png.name, sha256=sha(png), time=time.monotonic()))
        return copy

    def move_abs(x: int, y: int):
        ax, ay = abs_coords(x, y)
        mon.ask("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": ax}},
            {"type": "abs", "data": {"axis": "y", "value": ay}},
        ])

    def click_abs(x: int, y: int, wait_compositor: bool = True):
        move_abs(x, y)
        time.sleep(0.03)
        for down in (True, False):
            edge = f"OS159_DISPLAY button={int(down)} x={x} y={y}\n"
            before = read_serial_text(d, mode).count(edge) if wait_compositor else 0
            mon.ask("input-send-event", events=[
                {"type": "btn", "data": {"button": "left", "down": down}},
            ])
            if wait_compositor:
                wait_cond(lambda: read_serial_text(d, mode).count(edge) > before, f"button={int(down)}@{x},{y}", 5.0)
            else:
                time.sleep(0.03)

    # 1. zCore challenge-response
    if mode != "aunix":
        wait_cond(lambda: "OS159_READY " in read_serial_text(d, mode), "OS159_READY")
        r["challenge"] = f"{r['token']} {case}\n"
        for ch in r["challenge"].encode():
            proc.stdin.write(bytes([ch]))
            proc.stdin.flush()
            time.sleep(0.001)

        # V-02 hardware probes
        wait_cond(lambda: "OS159_PROBE fb=ok" in read_serial_text(d, mode), "probe fb=ok")
        screendump("probe_fb")
        wait_cond(lambda: "OS159_PROBE input_wait=ready" in read_serial_text(d, mode), "probe input_wait")
        click_abs(200, 150, wait_compositor=False)
        wait_cond(lambda: "OS159_PROBE input=ok" in read_serial_text(d, mode), "probe input=ok")
        if case == "probe":
            wait_cond(lambda: "OS159_END " in read_serial_text(d, mode), "OS159_END")
            proc.wait(timeout=remaining(deadline))
            r["captures"] = captures
            return

    # 2. Standalone window round 1
    def frame1_matches():
        return [m for m in FRAME_RE.finditer(read_serial_text(d, mode)) if m.group(1) == "1"]

    m1 = wait_cond(lambda: frame1_matches()[0] if len(frame1_matches()) >= 1 else None, "round 1 frame=1")
    _, pid1, uid1, x1, y1, w1, h1, cx1, cy1 = (int(v) for v in m1.groups())
    time.sleep(0.15)
    img0 = screendump("frame_0")

    def strip_bytes(img: Image.Image) -> bytes:
        return img.crop((x1 + 8, y1 + 4, x1 + w1 - 8, y1 + 56)).tobytes()

    def click_and_capture(step: str, tx: int, ty: int, prev_strip: bytes):
        click_abs(tx, ty, wait_compositor=True)
        # Wait for a frame committed after button release that actually updates the counter strip.
        until = min(deadline, time.monotonic() + 8.0)
        seen_frames = len(FRAME_RE.findall(read_serial_text(d, mode)))
        while True:
            wait_until = min(until, time.monotonic() + 1.0)
            while time.monotonic() < wait_until:
                now_frames = len(FRAME_RE.findall(read_serial_text(d, mode)))
                if now_frames > seen_frames:
                    seen_frames = now_frames
                    time.sleep(0.05)
                    break
                time.sleep(0.03)
            img = screendump(step)
            if strip_bytes(img) != prev_strip or time.monotonic() >= until:
                return img
            captures.pop()

    if case != "inspect":
        prev = strip_bytes(img0)
        img1 = click_and_capture("frame_1", x1 + BTN_PLUS[0], y1 + BTN_PLUS[1], prev)
        prev = strip_bytes(img1)
        img2 = click_and_capture("frame_2", x1 + BTN_PLUS[0], y1 + BTN_PLUS[1], prev)
        prev = strip_bytes(img2)
        click_and_capture("frame_reset", x1 + BTN_RESET[0], y1 + BTN_RESET[1], prev)

    # Close round 1 via compositor close button
    click_abs(cx1, cy1, wait_compositor=True)
    move_abs(min(WIDTH - 20, cx1 + 64), cy1)
    wait_cond(lambda: read_serial_text(d, mode).count("OS159_DISPLAY unmapped ") >= 1, "round 1 unmapped", 10.0)
    time.sleep(0.1)
    screendump("frame_closed")

    # Round 2: new process PID, initial count 0
    m2 = wait_cond(lambda: frame1_matches()[1] if len(frame1_matches()) >= 2 else None, "round 2 frame=1")
    _, pid2, uid2, x2, y2, w2, h2, cx2, cy2 = (int(v) for v in m2.groups())
    time.sleep(0.15)
    screendump("frame_reopen")
    click_abs(cx2, cy2, wait_compositor=True)
    wait_cond(lambda: read_serial_text(d, mode).count("OS159_DISPLAY unmapped ") >= 2, "round 2 unmapped", 10.0)

    # Wait for clean guest shutdown
    wait_cond(lambda: "OS159_END " in read_serial_text(d, mode), "OS159_END")
    proc.wait(timeout=remaining(deadline))
    r["captures"] = captures
    r["rounds"] = [
        dict(pid=pid1, uid=uid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1]),
        dict(pid=pid2, uid=uid2, x=x2, y=y2, w=w2, h=h2, close=[cx2, cy2]),
    ]


def boot(m: dict, d: Path, label: str, mode: str, case: str, manifest_sha: str,
         tools: Path = TOOLS, *, batch: dict | None = None) -> dict:
    start = time.monotonic()
    token = secrets.token_hex(16) if batch is None else batch["tokens"][label]
    argv = qemu_argv(m, mode, token, tools)
    r = dict(
        plan=159, token=token, label=label, mode=mode, case=case, argv=argv,
        limits=LIMITS, manifest=manifest_sha, uid=os.getuid(),
        qmp=[], copies={}, start=time.monotonic_ns(),
    )
    if batch is not None:
        r["batch_id"] = batch["id"]
    r["console"] = "serial.log" if mode == "aunix" else "serial.raw"
    proc = None
    try:
        copy_media(m, d, r, tools)
        r["setup"] = time.monotonic() - start
        launched = time.monotonic()
        with (d / r["console"]).open("xb") as serial, (d / "qemu.log").open("xb") as log, \
                socket.socket(socket.AF_UNIX) as sock:
            proc = sp.Popen(
                argv, cwd=d, stdin=sp.PIPE, stdout=serial, stderr=log,
                env=dict(ab.env(tools), HOME=str(d), TMPDIR=str(d)),
                start_new_session=True,
            )
            r["pid"] = proc.pid
            qmp_deadline = launched + LIMITS["qmp"]
            connect(sock, d / "qmp.sock", proc, qmp_deadline)
            r["peer"] = list(struct.unpack("iII", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)))
            child = Path("/proc") / str(proc.pid)
            r["actual_argv"] = [os.fsdecode(v) for v in (child / "cmdline").read_bytes().split(b"\0")[:-1]]
            r["exe"] = str((child / "exe").resolve(strict=True))
            r["exe_sha"] = sha(child / "exe")
            r["cwd"] = str((child / "cwd").resolve(strict=True))
            require(
                r["exe"] == argv[0] and r["exe_sha"] == ab.QEMU_SHA
                and r["actual_argv"] == argv and r["cwd"] == str(d),
                "wrong QEMU process",
            )
            mon = Monitor(sock, qmp_deadline, r["qmp"], d / "qmp_events.jsonl")
            mon.start(r)
            r["handshake"] = time.monotonic() - launched
            guest_start = time.monotonic()
            guest_deadline = guest_start + LIMITS[mode]
            try:
                drive_guest(proc, d, r, mon, guest_deadline)
            finally:
                r["guest"] = time.monotonic() - guest_start
    except Exception as exc:
        r["error"] = repr(exc)
        raise
    finally:
        cleanup = time.monotonic()
        if proc:
            if proc.poll() is None:
                r["terminated"] = True
                proc.terminate()
                try:
                    proc.wait(timeout=LIMITS["cleanup"])
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            r["returncode"] = proc.returncode
        r["cleanup"] = time.monotonic() - cleanup
        r["total"] = time.monotonic() - start
        if mode != "aunix" and (d / "serial.raw").exists():
            raw = (d / "serial.raw").read_bytes()
            user, kern = ab.split_uart(raw)
            (d / "serial.log").write_bytes(user)
            (d / "kernel.log").write_bytes(kern)
        if mode == "aunix":
            r["base_after"] = sha(Path(m["aunix"]["bundle"]) / "root.raw")
        r["logs"] = {}
        for name in ("serial.log", "qemu.log", "kernel.log", "serial.raw", "qmp_events.jsonl"):
            p = d / name
            if p.exists():
                r["logs"][name] = sha(p)
        write(d / "record.json", r)
    return r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", choices=["aunix", "tcg", "kvm1", "kvm2", "kvm3", "probe-tcg", "probe-kvm", "inspect-aunix"])
    args = parser.parse_args()
    scope()
    m = load(args.manifest)
    m_sha = sha(args.manifest)
    out = fresh(args.out)

    if args.only == "probe-tcg":
        cases = [("probe-tcg", "tcg", "probe")]
    elif args.only == "probe-kvm":
        cases = [("probe-kvm", "kvm", "probe")]
    elif args.only == "inspect-aunix":
        cases = [("inspect-aunix", "aunix", "inspect")]
    elif args.only:
        cases = [c for c in CASES if c[0] == args.only]
    else:
        cases = list(CASES)

    batch = dict(
        id=secrets.token_hex(16),
        manifest=m_sha,
        tokens={label: secrets.token_hex(16) for label, _, _ in cases},
    )
    write(out / "batch.json", batch)
    results = {}
    for label, mode, case in cases:
        d = fresh(out / label)
        r = boot(m, d, label, mode, case, m_sha, batch=batch)
        results[label] = dict(
            mode=mode, case=case, rc=r["returncode"],
            setup=round(r["setup"], 3), handshake=round(r["handshake"], 3),
            guest=round(r["guest"], 3), cleanup=round(r["cleanup"], 3),
            total=round(r["total"], 3),
        )
        print(label, json.dumps(results[label]), flush=True)
    write(out / "summary.json", dict(batch=batch["id"], manifest=m_sha, results=results))


if __name__ == "__main__":
    main()
