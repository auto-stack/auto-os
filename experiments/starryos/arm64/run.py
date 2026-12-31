"""PLAN-163 build-free formal runner for Spark ARM64 StarryOS K-01 -> K-03 replay.

Runs 10 cold boots:
  1. aunix         - Aunix ARM64 KVM ground truth (frozen P162 payload: native + boot1 + boot2)
  2. tcg_boot1     - StarryOS ARM64 TCG Boot 1 (auto-RQHost Counter + notes_pad -> rev=3 on NVMe ext4)
  3. tcg_boot2     - StarryOS ARM64 TCG Boot 2 (brand-new QEMU same NVMe ext4 -> readback rev=3)
  4. kvm_k01       - StarryOS ARM64 KVM K-01 (hello-ac.elf, ipc, rights, 4x verify-only, wfi_probe)
  5. kvm_ind       - StarryOS ARM64 KVM Counter independent 2 rounds (0->1->2->Reset->close->reopen 0)
  6. kvm_exp       - StarryOS ARM64 KVM Counter explicit (QMP f8 -> SIGTERM -> HostLost + blank)
  7. kvm_r1_boot1  - StarryOS ARM64 KVM Round 1 Boot 1 (concurrent Counter RQ + notes_pad -> rev=3)
  8. kvm_r1_boot2  - StarryOS ARM64 KVM Round 1 Boot 2 (brand-new QEMU same NVMe ext4 -> readback rev=3)
  9. kvm_r2_boot1  - StarryOS ARM64 KVM Round 2 Boot 1 (fresh NVMe ext4, fresh persist_nonce)
 10. kvm_r2_boot2  - StarryOS ARM64 KVM Round 2 Boot 2 (brand-new QEMU same NVMe ext4 -> readback rev=3)

Zero implicit builds. All interactions happen exclusively via QMP (input-send-event + screendump).
"""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import socket
import struct
import subprocess as sp
import time

from PIL import Image

from profile163 import (
    AUNIX_RAM, BG_RGB, BTN_COUNTER_PLUS, BTN_COUNTER_RESET, BTN_NOTES_ADD,
    BTN_NOTES_SAVE, HEIGHT, LIMITS, ROOT_SHA, STARRY_RAM, TOOLS, WIDTH, ab,
    abs_coords, fresh, load, plain, require, scope, sha, write,
)

WM_FRAME_RE = re.compile(
    r"OS162_WM frame=(\d+) win=(\d+) slot=(\d+) pid=(\d+) uid=(\d+) "
    r"x=(\d+) y=(\d+) width=(\d+) height=(\d+) close=(\d+),(\d+)\r?\n"
)
WM_UNMAP_RE = re.compile(
    r"OS162_WM unmapped win=(\d+) slot=(\d+) pid=(\d+) frames=(\d+) remaining=(\d+)\r?\n"
)


class SerialPump:
    def __init__(self, proc: sp.Popen):
        self.proc = proc
        self.raw = bytearray()
        os.set_blocking(proc.stdout.fileno(), False)

    def poll_once(self, wait: float = 0.02):
        fd = self.proc.stdout.fileno()
        ready, _, _ = select.select([fd], [], [], wait)
        if not ready:
            return
        while True:
            try:
                chunk = os.read(fd, 65536)
            except BlockingIOError:
                break
            if not chunk:
                break
            self.raw.extend(chunk)

    def drain(self):
        self.poll_once(0.05)
        try:
            rest = self.proc.stdout.read()
            if rest:
                self.raw.extend(rest)
        except Exception:
            pass

    def text(self) -> str:
        return self.raw.decode("utf-8", "replace")


class Monitor:
    def __init__(self, sock: socket.socket, deadline: float, log: list, evlog: Path):
        self.sock = sock
        self.buf = b""
        self.deadline = deadline
        self.log = log
        self.evlog = evlog

    def _event(self, obj: dict):
        with self.evlog.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, sort_keys=True) + "\n")

    def read_msg(self) -> dict:
        while b"\n" not in self.buf:
            rem = self.deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("QMP timeout")
            self.sock.settimeout(min(rem, 1.0))
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                raise EOFError("QMP EOF")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8"))

    def command(self, name: str, **arguments):
        msg = {"execute": name}
        if arguments:
            msg["arguments"] = arguments
        self.log.append(msg)
        self.sock.sendall((json.dumps(msg) + "\n").encode("utf-8"))
        while True:
            reply = self.read_msg()
            if "event" in reply:
                self._event(reply)
                continue
            self.log.append(reply)
            if "error" in reply:
                raise RuntimeError(f"QMP error {name}: {reply}")
            return reply["return"]

    def ask(self, name: str, **arguments):
        msg = {"execute": name}
        if arguments:
            msg["arguments"] = arguments
        self._event(dict(ts=round(time.monotonic(), 4), **msg))
        self.sock.sendall((json.dumps(msg) + "\n").encode("utf-8"))
        while True:
            reply = self.read_msg()
            if "event" in reply:
                self._event(reply)
                continue
            if "error" in reply:
                raise RuntimeError(f"QMP error {name}: {reply}")
            return reply["return"]

    def start(self, rec: dict):
        self.log.append(self.read_msg())
        self.command("qmp_capabilities")
        self.command("query-name")
        self.command("query-kvm")
        self.command("query-status")
        rec["gic"] = self.ask("query-gic-capabilities")
        self._check(rec, paused=True)
        self.command("cont")
        self.command("query-status")
        self._check(rec, paused=False)

    @staticmethod
    def _check(rec: dict, paused: bool):
        replies = {}
        for i in range(len(rec["qmp"]) - 1):
            if "execute" in rec["qmp"][i] and "return" in rec["qmp"][i + 1]:
                replies[rec["qmp"][i]["execute"]] = rec["qmp"][i + 1]["return"]
        kvm = replies.get("query-kvm", {})
        want_kvm = rec["mode"] != "tcg"
        require(kvm.get("present") is True, f"kvm present: {kvm}")
        require(kvm.get("enabled") is want_kvm, f"kvm enabled: {kvm} want={want_kvm}")
        st = replies.get("query-status", {})
        want_st = "prelaunch" if paused else "running"
        require(st.get("status") == want_st, f"status: {st} want={want_st}")


def qemu_argv(m: dict, mode: str, token: str, *, disk_path: Path | None = None, tools: Path = TOOLS) -> list[str]:
    qemu = str(tools / "usr/bin/qemu-system-aarch64")
    base = [
        qemu, "-L", str(tools / "usr/share/qemu"), "-no-user-config", "-nodefaults",
        "-name", f"os163-{token}",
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
        mach = [
            "-machine", "virt,gic-version=3,its=off", "-accel", "tcg", "-cpu", "cortex-a72",
            "-smp", "1", "-icount", "shift=auto,sleep=on",
        ]
    elif mode == "kvm":
        mach = ["-machine", "virt,gic-version=3,its=off", "-accel", "kvm", "-cpu", "host", "-smp", "2"]
    else:
        raise ValueError(f"unsupported mode {mode}")

    require(disk_path is not None, "disk_path required for StarryOS")
    return [
        *base, *mach, "-m", STARRY_RAM,
        "-kernel", "starryos.bin",
        "-device", f"virtio-gpu-pci,xres={WIDTH},yres={HEIGHT}",
        "-device", "virtio-keyboard-pci",
        "-device", "virtio-tablet-pci",
        "-device", "nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65",
        "-drive", f"id=disk0,if=none,format=raw,file={disk_path}",
    ]


def connect_qmp(sock: socket.socket, path: Path, proc: sp.Popen, deadline: float):
    while True:
        if proc.poll() is not None:
            raise RuntimeError(f"QEMU exited before QMP ({proc.returncode})")
        try:
            sock.connect(str(path))
            return
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() >= deadline:
                raise TimeoutError("QMP connect timeout")
            time.sleep(0.02)


def _prepare_aunix(m: dict, d: Path) -> tuple[dict, str]:
    a = m["aunix"]
    bundle = Path(a["bundle"])
    base_root = plain(bundle / "root.raw")
    base_before = sha(base_root)
    require(base_before == ROOT_SHA, "Aunix root.raw changed")
    copies = {}
    for fn, src, expected in (
        ("Image", bundle / "Image", a["sha256"]["Image"]),
        ("initrd", bundle / "initrd", a["sha256"]["initrd"]),
        ("payload.ext4", Path(a["payload"]["path"]), a["payload"]["sha256"]),
    ):
        dst = d / fn
        shutil.copyfile(plain(src), dst)
        dst.chmod(0o400)
        require(sha(dst) == expected, f"aunix {fn}")
        copies[fn] = dst.stat().st_ino
    qimg = str(TOOLS / "usr/bin/qemu-img")
    r = sp.run(
        [qimg, "create", "-f", "qcow2", "-b", str(base_root), "-F", "raw", str(d / "layer.qcow2")],
        env=ab.env(TOOLS), stdout=sp.PIPE, stderr=sp.STDOUT, text=True,
    )
    require(r.returncode == 0, f"qemu-img failed: {r.stdout}")
    return copies, base_before


def run_one(m: dict, m_sha: str, out_dir: Path, label: str, mode: str, case: str,
            batch_id: str, persist_nonce: str, *, work_disk: Path | None = None) -> dict:
    d = fresh(out_dir / label)
    token = secrets.token_hex(16)
    if mode == "aunix":
        persist_nonce = token

    copies = {}
    base_before = None
    data_before_sha = None
    if mode == "aunix":
        copies, base_before = _prepare_aunix(m, d)
        argv = qemu_argv(m, mode, token)
    else:
        kdst = d / "starryos.bin"
        shutil.copyfile(plain(Path(m["starryos"]["bin"]["path"])), kdst)
        kdst.chmod(0o400)
        require(sha(kdst) == m["starryos"]["bin"]["sha256"], "starryos.bin sha256")
        copies["starryos.bin"] = kdst.stat().st_ino
        require(work_disk is not None, f"{label}: missing work_disk")
        data_before_sha = sha(plain(work_disk))
        argv = qemu_argv(m, mode, token, disk_path=work_disk)

    rec = dict(
        plan="PLAN-163",
        label=label,
        mode=mode,
        case=case,
        batch_id=batch_id,
        manifest=m_sha,
        token=token,
        persist_nonce=persist_nonce,
        argv=argv,
        exe_sha=sha(Path(argv[0])),
        copies=copies,
        qmp=[],
        captures=[],
        windows={},
    )
    if base_before is not None:
        rec["base_before"] = base_before
    if data_before_sha is not None:
        rec["data_before_sha"] = data_before_sha

    qenv = ab.env(TOOLS)
    t_start = time.monotonic()
    proc = sp.Popen(argv, cwd=d, env=qenv, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE)
    rec["pid"] = proc.pid
    qmp_sock = None
    pump = SerialPump(proc)
    try:
        hs_deadline = time.monotonic() + LIMITS["qmp"]
        qmp_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connect_qmp(qmp_sock, d / "qmp.sock", proc, hs_deadline)
        cred = qmp_sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        rec["peer"] = list(struct.unpack("3i", cred))
        mon = Monitor(qmp_sock, hs_deadline, rec["qmp"], d / "qmp_events.jsonl")
        mon.start(rec)
        t_run0 = time.monotonic()
        rec["handshake"] = round(t_run0 - t_start, 3)

        guest_lim = LIMITS["aunix"] if mode == "aunix" else (LIMITS["tcg"] if mode == "tcg" else LIMITS["kvm_boot"])
        deadline = t_run0 + guest_lim
        mon.deadline = deadline

        def wait_cond(pred, desc: str, local_tmo: float | None = None):
            end = min(deadline, time.monotonic() + local_tmo) if local_tmo else deadline
            while time.monotonic() < end:
                pump.poll_once(0.015)
                val = pred()
                if val:
                    return val
                if proc.poll() is not None:
                    pump.poll_once(0.01)
                    val = pred()
                    if val:
                        return val
                    raise RuntimeError(f"{label}: guest exited early while waiting for {desc} (rc={proc.returncode})")
            raise TimeoutError(f"{label}: timeout waiting for {desc}")

        if mode != "aunix":
            wait_cond(lambda: "OS163_READY " in pump.text(), "OS163_READY")
            proc.stdin.write(f"{case} {token} {persist_nonce}\n".encode("utf-8"))
            proc.stdin.flush()

        def move_abs(x: int, y: int):
            ax, ay = abs_coords(x, y)
            mon.ask("input-send-event", events=[
                {"type": "abs", "data": {"axis": "x", "value": ax}},
                {"type": "abs", "data": {"axis": "y", "value": ay}},
            ])

        def click_abs(x: int, y: int):
            move_abs(x, y)
            time.sleep(0.025)
            mon.ask("input-send-event", events=[{"type": "btn", "data": {"down": True, "button": "left"}}])
            time.sleep(0.025)
            mon.ask("input-send-event", events=[{"type": "btn", "data": {"down": False, "button": "left"}}])

        def screendump(step: str) -> Path:
            ppm = d / f"{step}.ppm"
            png = d / f"{step}.png"
            mon.ask("screendump", filename=str(ppm))
            with Image.open(ppm) as img:
                require(img.size == (WIDTH, HEIGHT), f"{step} bad size {img.size}")
                img.save(png, format="PNG")
            ppm.unlink()
            rec["captures"].append(dict(step=step, path=png.name, sha256=sha(png)))
            return png

        def crop_bytes(png: Path, ox: int, oy: int, w: int, h: int) -> bytes:
            with Image.open(png) as img:
                rgb = img.convert("RGB")
                return rgb.crop((ox + 8, oy + 4, ox + w - 8, oy + min(160, h - 4))).tobytes()

        def strip_bytes(png: Path, ox: int, oy: int, w: int) -> bytes:
            with Image.open(png) as img:
                rgb = img.convert("RGB")
                return rgb.crop((ox + 8, oy + 4, ox + w - 8, oy + 56)).tobytes()

        def rect_is_blank(png: Path, ox: int, oy: int, w: int, h: int) -> bool:
            with Image.open(png) as img:
                rgb = img.convert("RGB")
                crop = rgb.crop((ox, oy, ox + w, oy + h))
                cols = crop.getcolors(8192) or []
                bg = sum(n for n, c in cols if c == BG_RGB)
                return bg >= crop.width * crop.height - 128

        def screendump_blank(step: str, ox: int = 0, oy: int = 0, w: int = WIDTH, h: int = HEIGHT) -> Path:
            until = min(deadline, time.monotonic() + (4.0 if mode == "tcg" else 2.0))
            while True:
                p_img = screendump(step)
                if rect_is_blank(p_img, ox, oy, w, h) or time.monotonic() >= until:
                    return p_img
                rec["captures"].pop()
                pump.poll_once(0.04)

        def counter_ready(png: Path, ox: int, oy: int, w: int) -> bool:
            with Image.open(png) as img:
                rgb = img.convert("RGB")
                strip = rgb.crop((ox + 8, oy + 4, ox + w - 8, oy + 56))
                cols = strip.getcolors(4096) or []
                white = sum(n for n, c in cols if c[0] >= 245 and c[1] >= 245 and c[2] >= 245)
                bg = sum(n for n, c in cols if c == BG_RGB)
                total = strip.width * strip.height
                return white < total - 200 and bg < total - 200

        def screendump_counter_ready(step: str, ox: int, oy: int, w: int, h: int) -> Path:
            until = min(deadline, time.monotonic() + (8.0 if mode == "tcg" else 3.0))
            last_c = None
            while True:
                p_img = screendump(step)
                if counter_ready(p_img, ox, oy, w):
                    cur_c = crop_bytes(p_img, ox, oy, w, h)
                    if cur_c == last_c or time.monotonic() >= until:
                        return p_img
                    last_c = cur_c
                elif time.monotonic() >= until:
                    return p_img
                rec["captures"].pop()
                pump.poll_once(0.05)

        def slot_frames(slot: int, *, since: int = 0) -> int:
            return sum(1 for mm in WM_FRAME_RE.finditer(pump.text()[since:]) if int(mm.group(3)) == slot)

        def click_counter_settled(step_name: str, x0: int, y0: int, w0: int, h0: int,
                                  btn: tuple[int, int], prev_strip: bytes) -> bytes:
            click_abs(x0 + btn[0], y0 + btn[1])
            until1 = min(deadline, time.monotonic() + (6.0 if mode == "tcg" else 2.5))
            while True:
                pump.poll_once(0.05 if mode == "tcg" else 0.03)
                pi = screendump(step_name)
                cur_s = strip_bytes(pi, x0, y0, w0)
                if cur_s != prev_strip or time.monotonic() >= until1:
                    break
                rec["captures"].pop()
            rec["captures"].pop()
            move_abs(WIDTH - 20, HEIGHT - 20)
            until2 = min(deadline, time.monotonic() + (3.0 if mode == "tcg" else 1.5))
            last_c = None
            while True:
                pump.poll_once(0.08 if mode == "tcg" else 0.04)
                pi = screendump(step_name)
                cur_s = strip_bytes(pi, x0, y0, w0)
                cur_c = crop_bytes(pi, x0, y0, w0, h0)
                if cur_s != prev_strip and cur_c == last_c:
                    return cur_s
                if time.monotonic() >= until2:
                    return cur_s
                last_c = cur_c
                rec["captures"].pop()

        def drive_independent():
            pos = 0
            for rnd in (1, 2):
                tag = f"r{rnd}_"
                wait_cond(lambda r=rnd: f"OS163_IND round={r}" in pump.text(), f"ind round {rnd}")

                def find_slot0(since=pos):
                    for mm in WM_FRAME_RE.finditer(pump.text()[since:]):
                        g = tuple(int(v) for v in mm.groups())
                        if g[2] == 0:
                            return g
                    return None

                s0 = wait_cond(find_slot0, f"{tag}slot0")
                _, win0, _, pid0, _, x0, y0, w0, h0, cx0, cy0 = s0
                rec["windows"][f"{tag}slot0"] = dict(win=win0, pid=pid0, x=x0, y=y0, w=w0, h=h0, close=[cx0, cy0])
                move_abs(WIDTH - 20, HEIGHT - 20)
                p0 = screendump_counter_ready(f"{tag}frame_0", x0, y0, w0, h0)

                if rnd == 1:
                    prev_s = strip_bytes(p0, x0, y0, w0)
                    prev_s = click_counter_settled(f"{tag}frame_1", x0, y0, w0, h0, BTN_COUNTER_PLUS, prev_s)
                    prev_s = click_counter_settled(f"{tag}frame_2", x0, y0, w0, h0, BTN_COUNTER_PLUS, prev_s)
                    click_counter_settled(f"{tag}frame_reset", x0, y0, w0, h0, BTN_COUNTER_RESET, prev_s)

                click_abs(cx0, cy0)
                wait_cond(
                    lambda w=win0: any(int(mm.group(1)) == w for mm in WM_UNMAP_RE.finditer(pump.text())),
                    f"{tag}unmap",
                )
                move_abs(WIDTH - 20, HEIGHT - 20)
                screendump_blank(f"{tag}closed")
                pos = len(pump.text())

        def drive_explicit():
            wait_cond(lambda: "OS163_EXPLICIT kbd_ready " in pump.text(), "explicit kbd_ready")

            def find_slot0():
                for mm in WM_FRAME_RE.finditer(pump.text()):
                    g = tuple(int(v) for v in mm.groups())
                    if g[2] == 0:
                        return g
                return None

            s0 = wait_cond(find_slot0, "explicit slot0")
            _, win0, _, pid0, _, x0, y0, w0, h0, cx0, cy0 = s0
            rec["windows"]["slot0"] = dict(win=win0, pid=pid0, x=x0, y=y0, w=w0, h=h0, close=[cx0, cy0])
            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_counter_ready("open", x0, y0, w0, h0)

            mon.ask("input-send-event", events=[{"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": "f8"}}}])
            time.sleep(0.03)
            mon.ask("input-send-event", events=[{"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": "f8"}}}])
            wait_cond(
                lambda: any(int(mm.group(1)) == win0 for mm in WM_UNMAP_RE.finditer(pump.text())),
                "explicit unmap",
            )
            screendump_blank("closed")

        def drive_boot1(prefix: str, stage_tag: str):
            def find_slots():
                s0 = s1 = None
                for mm in WM_FRAME_RE.finditer(pump.text()):
                    g = tuple(int(v) for v in mm.groups())
                    if g[2] == 0 and s0 is None:
                        s0 = g
                    elif g[2] == 1 and s1 is None:
                        s1 = g
                return (s0, s1) if (s0 and s1) else None

            s0, s1 = wait_cond(find_slots, f"{prefix} both windows")
            _, win0, _, pid0, _, x0, y0, w0, h0, cx0, cy0 = s0
            _, win1, _, pid1, _, x1, y1, w1, h1, cx1, cy1 = s1
            rec["windows"][f"{prefix}slot0"] = dict(win=win0, pid=pid0, x=x0, y=y0, w=w0, h=h0, close=[cx0, cy0])
            rec["windows"][f"{prefix}slot1"] = dict(win=win1, pid=pid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1])

            move_abs(WIDTH - 20, HEIGHT - 20)
            p0 = screendump_counter_ready(f"{prefix}both_open", x0, y0, w0, h0)

            prev_s = strip_bytes(p0, x0, y0, w0)
            for idx in (1, 2):
                prev_s = click_counter_settled(f"{prefix}counter_{idx}", x0, y0, w0, h0, BTN_COUNTER_PLUS, prev_s)

            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_ADD[0], y1 + BTN_NOTES_ADD[1])
            wait_cond(lambda: "OS162_NOTES action=add rev=1" in pump.text(), f"{prefix} notes add 1")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes rev=1 commit")
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_ADD[0], y1 + BTN_NOTES_ADD[1])
            wait_cond(lambda: "OS162_NOTES action=add rev=2" in pump.text(), f"{prefix} notes add 2")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes rev=2 commit")
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_SAVE[0], y1 + BTN_NOTES_SAVE[1])
            wait_cond(lambda: "OS162_NOTES saved rev=2 " in pump.text(), f"{prefix} notes save 2")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes save=2 commit")
            move_abs(WIDTH - 20, HEIGHT - 20)
            pump.poll_once(0.08)
            screendump(f"{prefix}both_interacted")

            click_abs(cx0, cy0)
            wait_cond(lambda: f"{stage_tag} stage=counter_closed " in pump.text(), f"{prefix} counter closed")
            wait_cond(
                lambda: any(int(mm.group(1)) == win0 for mm in WM_UNMAP_RE.finditer(pump.text())),
                f"{prefix} counter unmapped",
            )
            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_blank(f"{prefix}counter_closed", x0, y0, w0, h0)

            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_ADD[0], y1 + BTN_NOTES_ADD[1])
            wait_cond(lambda: "OS162_NOTES action=add rev=3" in pump.text(), f"{prefix} notes add 3")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes rev=3 commit")
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_SAVE[0], y1 + BTN_NOTES_SAVE[1])
            wait_cond(lambda: "OS162_NOTES saved rev=3 " in pump.text(), f"{prefix} notes save 3")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes save=3 commit")
            move_abs(WIDTH - 20, HEIGHT - 20)
            pump.poll_once(0.08)
            screendump(f"{prefix}notes_rev3")

            click_abs(cx1, cy1)
            wait_cond(lambda: f"{stage_tag} stage=notes_closed " in pump.text(), f"{prefix} notes closed")
            wait_cond(
                lambda: any(int(mm.group(1)) == win1 for mm in WM_UNMAP_RE.finditer(pump.text())),
                f"{prefix} notes unmapped",
            )
            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_blank(f"{prefix}all_closed")

        def drive_boot2(prefix: str, *, since_marker: str | None = None):
            def find_slots():
                txt = pump.text()
                if since_marker:
                    idx = txt.find(since_marker)
                    if idx < 0:
                        return None
                    txt = txt[idx:]
                s0 = s1 = None
                for mm in WM_FRAME_RE.finditer(txt):
                    g = tuple(int(v) for v in mm.groups())
                    if g[2] == 0 and s0 is None:
                        s0 = g
                    elif g[2] == 1 and s1 is None:
                        s1 = g
                return (s0, s1) if (s0 and s1) else None

            s0, s1 = wait_cond(find_slots, f"{prefix} both windows")
            _, win0, _, pid0, _, x0, y0, w0, h0, cx0, cy0 = s0
            _, win1, _, pid1, _, x1, y1, w1, h1, cx1, cy1 = s1
            rec["windows"][f"{prefix}slot0"] = dict(win=win0, pid=pid0, x=x0, y=y0, w=w0, h=h0, close=[cx0, cy0])
            rec["windows"][f"{prefix}slot1"] = dict(win=win1, pid=pid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1])

            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_counter_ready(f"{prefix}both_open", x0, y0, w0, h0)

            click_abs(cx0, cy0)
            wait_cond(
                lambda: any(
                    int(mm.group(1)) == win0 and int(mm.group(3)) == pid0
                    for mm in WM_UNMAP_RE.finditer(pump.text())
                ),
                f"{prefix} counter unmapped",
            )
            click_abs(cx1, cy1)
            wait_cond(
                lambda: any(
                    int(mm.group(1)) == win1 and int(mm.group(3)) == pid1
                    for mm in WM_UNMAP_RE.finditer(pump.text())
                ),
                f"{prefix} notes unmapped",
            )
            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_blank(f"{prefix}all_closed")

        if mode == "aunix":
            wait_cond(lambda: f"OS162_BEGIN nonce={token} mode=linux" in pump.text(), "Aunix BEGIN")
            drive_boot1("b1_", "OS162_STAGE")
            wait_cond(lambda: f"OS162_PERSIST_VERIFY ok=1 rev=3 nonce={token} " in pump.text(), "Aunix persist verify")
            drive_boot2("b2_", since_marker="OS162_PERSIST_VERIFY ok=1")
            wait_cond(lambda: f"OS162_END nonce={token} mode=linux rc=0" in pump.text(), "Aunix END")
        elif case == "k01":
            wait_cond(lambda: f"OS163_END nonce={token} mode=k01 rc=0" in pump.text(), "k01 END")
        elif case == "independent":
            drive_independent()
            wait_cond(lambda: f"OS163_END nonce={token} mode=independent rc=0" in pump.text(), "independent END")
        elif case == "explicit":
            drive_explicit()
            wait_cond(lambda: f"OS163_END nonce={token} mode=explicit rc=0" in pump.text(), "explicit END")
        elif case == "boot1":
            drive_boot1("b1_", "OS163_STAGE")
            wait_cond(lambda: f"OS163_END nonce={token} mode=boot1 rc=0" in pump.text(), "boot1 END")
        elif case == "boot2":
            wait_cond(lambda: f"OS163_PERSIST_VERIFY ok=1 rev=3 nonce={persist_nonce} " in pump.text(), "boot2 persist verify")
            drive_boot2("b2_")
            wait_cond(lambda: f"OS163_END nonce={token} mode=boot2 rc=0" in pump.text(), "boot2 END")
        else:
            raise ValueError(f"unknown case {case}")

        while proc.poll() is None and time.monotonic() < deadline:
            pump.poll_once(0.02)
        if proc.poll() is None:
            raise TimeoutError(f"{label}: shutdown timeout")

        rec["guest"] = round(time.monotonic() - t_run0, 3)
        rec["terminated"] = False
    except Exception:
        rec["terminated"] = True
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        raise
    finally:
        t_clean = time.monotonic()
        if qmp_sock is not None:
            try:
                qmp_sock.close()
            except Exception:
                pass
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
        pump.drain()
        err = proc.stderr.read() or b""
        (d / "serial.raw").write_bytes(bytes(pump.raw))
        (d / "stderr.log").write_bytes(err)
        logs = {"serial.raw": sha(d / "serial.raw"), "stderr.log": sha(d / "stderr.log")}
        if (d / "qmp_events.jsonl").exists():
            logs["qmp_events.jsonl"] = sha(d / "qmp_events.jsonl")
        rec["logs"] = logs
        rec["returncode"] = proc.returncode
        for fn in ("starryos.bin", "Image", "initrd", "payload.ext4", "layer.qcow2", "qmp.sock"):
            p = d / fn
            if p.exists():
                p.unlink()
        rec["cleanup"] = round(time.monotonic() - t_clean, 3)
        if mode == "aunix":
            rec["base_after"] = sha(plain(Path(m["aunix"]["bundle"]) / "root.raw"))
        elif work_disk is not None and work_disk.exists():
            rec["data_after_sha"] = sha(work_disk)
        rec["total_seconds"] = round(time.monotonic() - t_start, 3)
        write(d / "record.json", rec)
    return rec


def main():
    ap = argparse.ArgumentParser(description="PLAN-163 build-free StarryOS ARM64 acceptance runner")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    m_path = plain(Path(args.manifest))
    m_sha = sha(m_path)
    m = load(m_path)
    require(m.get("plan") == "PLAN-163", "expected PLAN-163 manifest")

    out_dir = fresh(Path(args.out))
    batch_id = f"os163_{secrets.token_hex(6)}"
    rootfs_init = plain(Path(m["starryos"]["rootfs_init"]["path"]))
    rootfs_init_sha = m["starryos"]["rootfs_init"]["sha256"]
    require(sha(rootfs_init) == rootfs_init_sha, "rootfs-init.img sha256 mismatch")

    results = {}

    def make_work_disk(name: str) -> Path:
        dst = out_dir / f"{name}.img"
        shutil.copyfile(rootfs_init, dst)
        dst.chmod(0o600)
        return dst

    # 1. Aunix ARM64 KVM ground truth
    results["aunix"] = run_one(m, m_sha, out_dir, "aunix", "aunix", "linux", batch_id, "aunix")
    print(f"aunix: rc={results['aunix']['returncode']} total={results['aunix']['total_seconds']}s")

    # 2. StarryOS ARM64 TCG persistent pair (boot1 -> boot2 on shared NVMe ext4)
    tcg_disk = make_work_disk("work_tcg")
    tcg_nonce = f"p163_tcg_{secrets.token_hex(5)}"
    try:
        results["tcg_boot1"] = run_one(
            m, m_sha, out_dir, "tcg_boot1", "tcg", "boot1", batch_id, tcg_nonce, work_disk=tcg_disk
        )
        print(f"tcg_boot1: rc={results['tcg_boot1']['returncode']} total={results['tcg_boot1']['total_seconds']}s")
        results["tcg_boot2"] = run_one(
            m, m_sha, out_dir, "tcg_boot2", "tcg", "boot2", batch_id, tcg_nonce, work_disk=tcg_disk
        )
        print(f"tcg_boot2: rc={results['tcg_boot2']['returncode']} total={results['tcg_boot2']['total_seconds']}s")
    finally:
        if tcg_disk.exists():
            tcg_disk.unlink()

    # 3. StarryOS ARM64 KVM K-01 + K-02 standalone boots
    for label, case in (("kvm_k01", "k01"), ("kvm_ind", "independent"), ("kvm_exp", "explicit")):
        wd = make_work_disk(f"work_{label}")
        try:
            results[label] = run_one(
                m, m_sha, out_dir, label, "kvm", case, batch_id, f"p163_{label}_{secrets.token_hex(4)}",
                work_disk=wd,
            )
            print(f"{label}: rc={results[label]['returncode']} total={results[label]['total_seconds']}s")
        finally:
            if wd.exists():
                wd.unlink()

    # 4. StarryOS ARM64 KVM K-03 Round 1 & Round 2 persistent pairs
    for rnd in (1, 2):
        wd = make_work_disk(f"work_kvm_r{rnd}")
        pnonce = f"p163_r{rnd}_{secrets.token_hex(5)}"
        try:
            b1 = f"kvm_r{rnd}_boot1"
            b2 = f"kvm_r{rnd}_boot2"
            results[b1] = run_one(m, m_sha, out_dir, b1, "kvm", "boot1", batch_id, pnonce, work_disk=wd)
            print(f"{b1}: rc={results[b1]['returncode']} total={results[b1]['total_seconds']}s")
            results[b2] = run_one(m, m_sha, out_dir, b2, "kvm", "boot2", batch_id, pnonce, work_disk=wd)
            print(f"{b2}: rc={results[b2]['returncode']} total={results[b2]['total_seconds']}s")
        finally:
            if wd.exists():
                wd.unlink()

    summary = dict(
        plan="PLAN-163",
        batch_id=batch_id,
        manifest=m_sha,
        manifest_path=str(m_path),
        rootfs_init_sha=rootfs_init_sha,
        total_seconds=round(time.monotonic() - t0, 3),
        boots={
            k: dict(
                mode=v["mode"],
                case=v["case"],
                pid=v["pid"],
                token=v["token"],
                persist_nonce=v["persist_nonce"],
                handshake=v["handshake"],
                guest=v["guest"],
                cleanup=v["cleanup"],
                total_seconds=v["total_seconds"],
                data_before_sha=v.get("data_before_sha"),
                data_after_sha=v.get("data_after_sha"),
            )
            for k, v in results.items()
        },
    )
    write(out_dir / "summary.json", summary)
    print(f"PLAN-163 suite PASS ({len(results)} cold boots) in {summary['total_seconds']}s -> {out_dir}")


if __name__ == "__main__":
    main()
