"""PLAN-160 (K-05 E) QEMU runner for Aunix KVM, zCore TCG, and 2x9 zCore KVM cases.

All preparation is explicit and outside this runner. Host interacts with the
guest solely via PL011 serial and QMP (`input-send-event` + `screendump`).
Each zCore KVM case runs in its own cold boot(s) and enforces <= 10.000 s total
wall-clock budget (setup + QMP + guest + inline verification + media cleanup).
"""
import argparse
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

from profile160 import (
    AUNIX_RAM, HEIGHT, HERE, KVM_CASES, LIMITS, P, ROOT_SHA, TCG_CASES, TOOLS,
    WIDTH, ZCORE_RAM, ab, fresh, load, read, require, scope, sha, write,
)

sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from probe_arm64_guest import QMP, connect, remaining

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
        "-name", f"os160-{token}",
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
            "-smp", "4", "-m", AUNIX_RAM,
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
        "-device", "virtio-keyboard-device",
        "-device", "virtio-tablet-device",
    ]


def copy_media(m: dict, d: Path, r: dict, tools: Path = TOOLS):
    if r["mode"] == "aunix":
        bundle = Path(m["aunix"]["bundle"])
        for name in ("Image", "initrd"):
            dst = d / name
            shutil.copyfile(bundle / name, dst)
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
            require(dst.stat().st_size == item["bytes"], f"{name} size")
            if name != "rootfs.sfs" or r["mode"] != "kvm":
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
    rounds_meta: dict[str, list[dict]] = {}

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
            time.sleep(0.01)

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

    def click_abs(x: int, y: int):
        move_abs(x, y)
        time.sleep(0.015)
        for down in (True, False):
            edge = f"OS159_DISPLAY button={int(down)} x={x} y={y}\n"
            before = read_serial_text(d, mode).count(edge)
            mon.ask("input-send-event", events=[
                {"type": "btn", "data": {"button": "left", "down": down}},
            ])
            wait_cond(lambda: read_serial_text(d, mode).count(edge) > before, f"button={int(down)}@{x},{y}", 5.0)

    def send_qcode(qcode: str):
        for down in (True, False):
            mon.ask("input-send-event", events=[
                {"type": "key", "data": {"key": {"type": "qcode", "data": qcode}, "down": down}},
            ])
            time.sleep(0.015)

    def frame1_matches():
        return [m for m in FRAME_RE.finditer(read_serial_text(d, mode)) if m.group(1) == "1"]

    def screendump_blank(step: str) -> Image.Image:
        until = min(deadline, time.monotonic() + (2.0 if mode == "tcg" else 0.8))
        while True:
            img = screendump(step)
            colors = img.convert("RGB").getcolors(4096) or []
            bg_count = sum(n for n, c in colors if c == (0x18, 0x25, 0x38))
            if bg_count >= WIDTH * HEIGHT - 128 or time.monotonic() >= until:
                return img
            captures.pop()
            time.sleep(0.025)

    def screendump_ready(step: str, ox: int, oy: int, ow: int) -> Image.Image:
        until = min(deadline, time.monotonic() + (4.0 if mode == "tcg" else 2.0))
        while True:
            img = screendump(step)
            strip = img.convert("RGB").crop((ox + 8, oy + 4, ox + ow - 8, oy + 56))
            colors = strip.getcolors(4096) or []
            # Wait past rqhost's centered placeholder frame (where top strip is solid white).
            non_white = sum(n for n, c in colors if c != (255, 255, 255))
            if non_white >= 64 or time.monotonic() >= until:
                return img
            captures.pop()
            time.sleep(0.03)

    def drive_two_rounds(section: str, prefix: str, base_f1: int, base_unmap: int):
        m1 = wait_cond(lambda: frame1_matches()[base_f1] if len(frame1_matches()) > base_f1 else None,
                       f"{section} r1 frame=1")
        _, pid1, uid1, x1, y1, w1, h1, cx1, cy1 = (int(v) for v in m1.groups())
        time.sleep(0.06)
        img0 = screendump_ready(f"{prefix}frame_0", x1, y1, w1)

        def strip_bytes(img: Image.Image) -> bytes:
            return img.crop((x1 + 8, y1 + 4, x1 + w1 - 8, y1 + 56)).tobytes()

        def click_and_capture(step: str, tx: int, ty: int, prev_strip: bytes):
            click_abs(tx, ty)
            until = min(deadline, time.monotonic() + 6.0)
            seen = len(FRAME_RE.findall(read_serial_text(d, mode)))
            while True:
                wait_until = min(until, time.monotonic() + 0.5)
                while time.monotonic() < wait_until:
                    now = len(FRAME_RE.findall(read_serial_text(d, mode)))
                    if now > seen:
                        seen = now
                        time.sleep(0.025)
                        break
                    time.sleep(0.01)
                img = screendump(step)
                if strip_bytes(img) != prev_strip or time.monotonic() >= until:
                    return img
                captures.pop()

        prev = strip_bytes(img0)
        img1 = click_and_capture(f"{prefix}frame_1", x1 + BTN_PLUS[0], y1 + BTN_PLUS[1], prev)
        prev = strip_bytes(img1)
        img2 = click_and_capture(f"{prefix}frame_2", x1 + BTN_PLUS[0], y1 + BTN_PLUS[1], prev)
        prev = strip_bytes(img2)
        click_and_capture(f"{prefix}frame_reset", x1 + BTN_RESET[0], y1 + BTN_RESET[1], prev)

        click_abs(cx1, cy1)
        move_abs(min(WIDTH - 20, cx1 + 64), cy1)
        wait_cond(lambda: read_serial_text(d, mode).count("OS159_DISPLAY unmapped ") > base_unmap,
                  f"{section} r1 unmapped", 8.0)
        time.sleep(0.04)
        screendump_blank(f"{prefix}frame_closed")

        m2 = wait_cond(lambda: frame1_matches()[base_f1 + 1] if len(frame1_matches()) > base_f1 + 1 else None,
                       f"{section} r2 frame=1")
        _, pid2, uid2, x2, y2, w2, h2, cx2, cy2 = (int(v) for v in m2.groups())
        time.sleep(0.06)
        screendump_ready(f"{prefix}frame_reopen", x2, y2, w2)
        click_abs(cx2, cy2)
        wait_cond(lambda: read_serial_text(d, mode).count("OS159_DISPLAY unmapped ") > base_unmap + 1,
                  f"{section} r2 unmapped", 8.0)
        rounds_meta[section] = [
            dict(pid=pid1, uid=uid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1]),
            dict(pid=pid2, uid=uid2, x=x2, y=y2, w=w2, h=h2, close=[cx2, cy2]),
        ]

    def drive_explicit(section: str, prefix: str, base_f1: int, base_unmap: int):
        wait_cond(lambda: "OS160_EXPLICIT kbd_ready " in read_serial_text(d, mode), "kbd_ready")
        m1 = wait_cond(lambda: frame1_matches()[base_f1] if len(frame1_matches()) > base_f1 else None,
                       f"{section} frame=1")
        _, pid1, uid1, x1, y1, w1, h1, cx1, cy1 = (int(v) for v in m1.groups())
        time.sleep(0.06)
        screendump_ready(f"{prefix}frame_0", x1, y1, w1)
        send_qcode("f8")
        wait_cond(lambda: read_serial_text(d, mode).count("OS159_DISPLAY unmapped ") > base_unmap,
                  f"{section} unmapped after f8", 8.0)
        time.sleep(0.04)
        screendump_blank(f"{prefix}frame_closed")
        rounds_meta[section] = [dict(pid=pid1, uid=uid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1])]

    # 1. zCore challenge-response
    if mode != "aunix":
        wait_cond(lambda: "OS160_READY " in read_serial_text(d, mode), "OS160_READY")
        r["challenge"] = f"{r['token']} {case}\n"
        for ch in r["challenge"].encode():
            proc.stdin.write(bytes([ch]))
            proc.stdin.flush()
            time.sleep(0.0005)

    # 2. Drive interactive graphic cases
    if mode == "aunix":
        drive_two_rounds("independent", "ind_", 0, 0)
        drive_two_rounds("rq", "rq_", 2, 2)
        drive_explicit("explicit", "exp_", 4, 4)
    elif case in ("independent", "rq"):
        drive_two_rounds(case, "", 0, 0)
    elif case == "explicit":
        drive_explicit("explicit", "", 0, 0)

    # 3. Wait for clean guest exit
    wait_cond(lambda: "OS160_END " in read_serial_text(d, mode), "OS160_END")
    proc.wait(timeout=remaining(deadline))
    r["captures"] = captures
    r["rounds"] = rounds_meta


def boot(m: dict, d: Path, label: str, mode: str, case: str, manifest_sha: str,
         tools: Path = TOOLS, *, discard_media: bool = False, batch_id: str | None = None,
         token: str | None = None) -> dict:
    start = time.monotonic()
    tok = token or secrets.token_hex(16)
    argv = qemu_argv(m, mode, tok, tools)
    r = dict(
        plan=160, token=tok, label=label, mode=mode, case=case, argv=argv,
        limits=LIMITS, manifest=manifest_sha, uid=os.getuid(),
        copies={}, qmp=[], logs={},
    )
    if batch_id is not None:
        r["batch_id"] = batch_id

    copy_media(m, d, r, tools)
    r["setup"] = time.monotonic() - start
    r["console"] = "serial.log" if mode == "aunix" else "serial.raw"

    err_file = (d / "qemu.log").open("wb")
    ser_file = (d / r["console"]).open("wb")
    proc = None
    sock = None
    try:
        proc = sp.Popen(
            argv, cwd=d, env=ab.env(tools),
            stdin=sp.PIPE, stdout=ser_file, stderr=err_file,
        )
        r["pid"] = proc.pid
        r["exe_sha"] = sha(Path(f"/proc/{proc.pid}/exe"))
        r["actual_argv"] = Path(f"/proc/{proc.pid}/cmdline").read_bytes().rstrip(b"\0").decode().split("\0")

        hs_start = time.monotonic()
        hs_deadline = hs_start + LIMITS["qmp"]
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connect(sock, d / "qmp.sock", proc, hs_deadline)
        creds = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        r["peer"] = list(struct.unpack("3i", creds))
        mon = Monitor(sock, hs_deadline, r["qmp"], d / "qmp_events.jsonl")
        mon.start(r)
        r["handshake"] = time.monotonic() - hs_start

        guest_start = time.monotonic()
        budget = LIMITS["aunix"] if mode == "aunix" else (LIMITS["tcg"] if mode == "tcg" else LIMITS["kvm_case"])
        guest_deadline = guest_start + budget
        drive_guest(proc, d, r, mon, guest_deadline)
        r["guest"] = time.monotonic() - guest_start
        r["returncode"] = proc.returncode
        r["terminated"] = False
    except Exception:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=LIMITS["cleanup"])
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
            r["terminated"] = True
            r["returncode"] = proc.returncode
        raise
    finally:
        clean_start = time.monotonic()
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        ser_file.close()
        err_file.close()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=LIMITS["cleanup"])
        if discard_media and mode != "aunix":
            for name in ("QEMU_EFI.fd", "esp.img", "rootfs.sfs"):
                (d / name).unlink(missing_ok=True)
        r["cleanup"] = time.monotonic() - clean_start
        if mode != "aunix" and (d / "serial.raw").exists():
            user, kern = ab.split_uart((d / "serial.raw").read_bytes())
            (d / "serial.log").write_bytes(user)
            (d / "kernel.log").write_bytes(kern)
            for name in ("serial.raw", "serial.log", "kernel.log", "qemu.log"):
                if (d / name).exists():
                    r["logs"][name] = sha(d / name)
        else:
            for name in ("serial.log", "qemu.log"):
                if (d / name).exists():
                    r["logs"][name] = sha(d / name)
            r["base_after"] = sha(Path(m["aunix"]["bundle"]) / "root.raw")
        r["total"] = time.monotonic() - start
        write(d / "record.json", r)
    return r


def run_kvm_case(m: dict, m_sha: str, case: str, out_dir: Path, *,
                 batch_id: str | None = None, discard_media: bool = True) -> dict:
    import check as chk160
    t0 = time.monotonic()
    require(case in KVM_CASES, f"unknown kvm case {case}")
    d = fresh(out_dir)
    if case == "ipc":
        r_ipc = boot(m, fresh(d / "ipc"), "ipc", "kvm", "ipc", m_sha,
                     discard_media=discard_media, batch_id=batch_id)
        r_rts = boot(m, fresh(d / "rights"), "rights", "kvm", "rights", m_sha,
                     discard_media=discard_media, batch_id=batch_id)
        boots = [r_ipc, r_rts]
    else:
        r_one = boot(m, d, case, "kvm", case, m_sha,
                     discard_media=discard_media, batch_id=batch_id)
        boots = [r_one]
    t_assert0 = time.monotonic()
    chk160.check_kvm_case(m, m_sha, case, d, check_budget=False)
    t_assert = time.monotonic() - t_assert0
    case_total = time.monotonic() - t0
    summary = dict(
        plan=160, case=case, mode="kvm", batch_id=batch_id, manifest=m_sha,
        boots=[dict(label=b["label"], pid=b["pid"], token=b["token"],
                    setup=b["setup"], handshake=b["handshake"], guest=b["guest"],
                    cleanup=b["cleanup"], total=b["total"]) for b in boots],
        assert_seconds=t_assert,
        case_total=case_total,
        limit=LIMITS["kvm_case"],
    )
    write(d / "case_summary.json", summary)
    require(case_total <= LIMITS["kvm_case"], f"kvm case {case} exceeded {LIMITS['kvm_case']}s: {case_total:.3f}s")
    print(f"kvm/{case}", json.dumps(dict(
        boots=len(boots), assert_s=round(t_assert, 3), total=round(case_total, 3),
        guests=[round(b["guest"], 3) for b in boots],
    )), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["aunix", "tcg", "kvm-case", "kvm-round", "formal"], required=True)
    parser.add_argument("--case", default="rq")
    parser.add_argument("--keep-media", action="store_true")
    args = parser.parse_args()
    scope()
    m = load(args.manifest)
    m_sha = sha(args.manifest)

    if args.mode == "aunix":
        out = fresh(args.out)
        r = boot(m, out, "aunix", "aunix", "linux", m_sha)
        print("aunix", json.dumps(dict(
            rc=r["returncode"], setup=round(r["setup"], 3), handshake=round(r["handshake"], 3),
            guest=round(r["guest"], 3), cleanup=round(r["cleanup"], 3), total=round(r["total"], 3),
        )), flush=True)
    elif args.mode == "tcg":
        out = fresh(args.out)
        r = boot(m, out, f"tcg-{args.case}", "tcg", args.case, m_sha, discard_media=not args.keep_media)
        print(f"tcg/{args.case}", json.dumps(dict(
            rc=r["returncode"], setup=round(r["setup"], 3), handshake=round(r["handshake"], 3),
            guest=round(r["guest"], 3), cleanup=round(r["cleanup"], 3), total=round(r["total"], 3),
        )), flush=True)
    elif args.mode == "kvm-case":
        run_kvm_case(m, m_sha, args.case, args.out, discard_media=not args.keep_media)
    elif args.mode == "kvm-round":
        out = fresh(args.out)
        bid = secrets.token_hex(16)
        results = {}
        for c in KVM_CASES:
            results[c] = run_kvm_case(m, m_sha, c, out / c, batch_id=bid, discard_media=not args.keep_media)
        write(out / "round.json", dict(plan=160, batch_id=bid, manifest=m_sha, cases=results))
    elif args.mode == "formal":
        out = fresh(args.out)
        suite_id = secrets.token_hex(16)
        r_aunix = boot(m, fresh(out / "aunix"), "aunix", "aunix", "linux", m_sha, batch_id=suite_id)
        print("aunix", round(r_aunix["guest"], 3), "s total", round(r_aunix["total"], 3), "s", flush=True)
        tcg_res = {}
        for tc in TCG_CASES:
            rt = boot(m, fresh(out / f"tcg-{tc}"), f"tcg-{tc}", "tcg", tc, m_sha,
                      discard_media=not args.keep_media, batch_id=suite_id)
            tcg_res[tc] = rt["total"]
            print(f"tcg/{tc}", round(rt["guest"], 3), "s total", round(rt["total"], 3), "s", flush=True)
        rounds = {}
        for rname in ("round1", "round2"):
            rdir = fresh(out / rname)
            rbid = secrets.token_hex(16)
            rcases = {}
            for c in KVM_CASES:
                rcases[c] = run_kvm_case(m, m_sha, c, rdir / c, batch_id=rbid, discard_media=not args.keep_media)
            write(rdir / "round.json", dict(plan=160, batch_id=rbid, suite_id=suite_id, manifest=m_sha, cases=rcases))
            rounds[rname] = rbid
        write(out / "suite.json", dict(
            plan=160, suite_id=suite_id, manifest=m_sha,
            aunix_pid=r_aunix["pid"], tcg=tcg_res, rounds=rounds,
        ))


if __name__ == "__main__":
    main()
