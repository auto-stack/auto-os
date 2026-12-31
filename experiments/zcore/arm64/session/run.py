"""PLAN-162 Spark ARM64 zCore writable VirtIO-Blk & multi-app desktop session runner (build-free).

Executes:
  - Aunix ARM64 KVM ground truth (native + boot1 + boot2 in one boot, 1024x600)
  - zCore TCG GICv3 + real WFI cold-reboot persistence pair (boot1 -> shutdown -> boot2 on same data.sfs)
  - zCore KVM GICv3 + real WFI Round 1 & Round 2 cold-reboot persistence pairs (each boot <= 10.000 s)
  - zCore KVM GICv3 regressions: native (hello-ac.elf) + wfi (20x50 ms idle duty <= 35%)
"""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shutil
import socket
import struct
import subprocess as sp
import sys
import time

from PIL import Image

from profile162 import (
    AUNIX_RAM, BG_RGB, BTN_COUNTER_PLUS, BTN_NOTES_ADD, BTN_NOTES_SAVE, HEIGHT,
    HERE, LIMITS, P, ROOT_SHA, TOOLS, WIDTH, ZCORE_RAM, ab, fresh, load, plain,
    read, ref, require, scope, sha, write,
)
import kernel as k162

sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from probe_arm64_guest import QMP, connect, remaining

WM_FRAME_RE = re.compile(
    r"OS162_WM frame=(\d+) win=(\d+) slot=(\d+) pid=([1-9]\d*) uid=(\d+) "
    r"x=(\d+) y=(\d+) width=(\d+) height=(\d+) close=(\d+),(\d+)\r?\n"
)
WM_UNMAP_RE = re.compile(r"OS162_WM unmapped win=(\d+) slot=(\d+) pid=([1-9]\d*) frames=(\d+) remaining=(\d+)\r?\n")


def read_proc_cpu_ticks(pid: int) -> int:
    st = Path(f"/proc/{pid}/stat").read_text()
    rest = st[st.rfind(")") + 2:].split()
    return int(rest[11]) + int(rest[12])


def abs_coords(x: int, y: int) -> tuple[int, int]:
    ax = max(0, min(32767, int((x * 32768 + WIDTH // 2) // WIDTH)))
    ay = max(0, min(32767, int((y * 32768 + HEIGHT // 2) // HEIGHT)))
    return ax, ay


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

    def start(self, r: dict):
        require("QMP" in self.read(), "QMP greeting")
        self.command("qmp_capabilities")
        self.command("query-name")
        self.command("query-kvm")
        self.command("query-status")
        r["gic"] = self.ask("query-gic-capabilities")
        self._check(r, paused=True)
        self.command("cont")
        self.command("query-status")
        self._check(r, paused=False)

    @staticmethod
    def _check(r: dict, paused: bool):
        replies = {}
        for i in range(len(r["qmp"]) - 1):
            if "execute" in r["qmp"][i] and "return" in r["qmp"][i + 1]:
                replies[r["qmp"][i]["execute"]] = r["qmp"][i + 1]["return"]
        kvm = replies.get("query-kvm", {})
        want_kvm = r["mode"] != "tcg"
        require(kvm.get("present") is True, f"kvm present: {kvm}")
        require(kvm.get("enabled") is want_kvm, f"kvm enabled: {kvm} want={want_kvm}")
        st = replies.get("query-status", {})
        want_st = "prelaunch" if paused else "running"
        require(st.get("status") == want_st, f"status: {st} want={want_st}")


def qemu_argv(m: dict, mode: str, token: str, *, with_data: bool = True, tools: Path = TOOLS) -> list[str]:
    qemu = str(tools / "usr/bin/qemu-system-aarch64")
    base = [
        qemu, "-L", str(tools / "usr/share/qemu"), "-no-user-config", "-nodefaults",
        "-name", f"os162-{token}",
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
        mach = ["-machine", "virt,gic-version=3", "-accel", "tcg", "-cpu", "cortex-a72",
                "-icount", "shift=auto,sleep=on"]
    elif mode == "kvm":
        mach = ["-machine", "virt,gic-version=3", "-accel", "kvm", "-cpu", "host"]
    else:
        raise ValueError(f"unknown mode {mode}")
    argv = [
        *base, *mach, "-smp", "1", "-m", ZCORE_RAM,
        "-bios", "QEMU_EFI.fd",
        "-boot", m["zcore"]["boot_menu"],
        "-drive", "if=none,id=boot,file=esp.img,format=raw,readonly=on",
        "-device", "virtio-blk-pci,drive=boot,bootindex=1",
        "-drive", "file=rootfs.sfs,if=none,format=raw,id=x0,readonly=on",
        "-device", "virtio-blk-device,drive=x0,bus=virtio-mmio-bus.0",
    ]
    if with_data:
        argv.extend([
            "-drive", "file=data.sfs,if=none,format=raw,id=x1,cache=none",
            "-device", "virtio-blk-device,drive=x1,bus=virtio-mmio-bus.1",
        ])
    argv.extend([
        "-device", f"virtio-gpu-device,xres={WIDTH},yres={HEIGHT}",
        "-device", "virtio-keyboard-device",
        "-device", "virtio-tablet-device",
    ])
    return argv


class SerialPump:
    """Non-blocking stdout reader keeping raw & clean text buffers and optional WFI CPU timestamps."""
    def __init__(self, proc: sp.Popen):
        self.proc = proc
        self.fd = proc.stdout.fileno()
        os.set_blocking(self.fd, False)
        self.raw = bytearray()
        self._line_buf = b""
        self._last_user = ""
        self.wfi_ticks0 = None
        self.wfi_t0 = None
        self.wfi_ticks1 = None
        self.wfi_t1 = None

    def poll_once(self, timeout: float = 0.02):
        sel = selectors.DefaultSelector()
        sel.register(self.fd, selectors.EVENT_READ)
        try:
            evs = sel.select(timeout=timeout)
            if evs:
                while True:
                    try:
                        chunk = os.read(self.fd, 8192)
                    except BlockingIOError:
                        break
                    if not chunk:
                        break
                    self.raw.extend(chunk)
                    self._line_buf += chunk
                    while b"\n" in self._line_buf:
                        lb, self._line_buf = self._line_buf.split(b"\n", 1)
                        line = lb.decode("utf-8", "replace")
                        if "OS161_WFI_BEGIN" in line and self.wfi_ticks0 is None:
                            self.wfi_ticks0 = read_proc_cpu_ticks(self.proc.pid)
                            self.wfi_t0 = time.monotonic()
                        elif "OS161_WFI_DONE" in line and self.wfi_ticks1 is None:
                            self.wfi_ticks1 = read_proc_cpu_ticks(self.proc.pid)
                            self.wfi_t1 = time.monotonic()
        finally:
            sel.close()

    def text(self, mode: str) -> str:
        if mode == "aunix":
            return bytes(self.raw).decode("utf-8", "replace")
        try:
            user, _ = ab.split_uart(bytes(self.raw))
            self._last_user = user.decode("utf-8", "replace")
        except ValueError:
            pass
        return self._last_user


def run_boot(
    m: dict, m_sha: str, label: str, mode: str, case: str, out_dir: Path, *,
    batch_id: str, persist_nonce: str, data_disk: Path | None = None,
    discard_media: bool = True,
) -> dict:
    t_total0 = time.monotonic()
    d = fresh(out_dir)
    token = secrets.token_hex(16)
    if mode == "aunix":
        persist_nonce = token
    with_data = (mode != "aunix" and data_disk is not None)
    argv = qemu_argv(m, mode, token, with_data=with_data)
    hz = os.sysconf(os.sysconf_names["SC_CLK_TCK"])

    copies = {}
    base_before = None
    data_before_sha = None
    if mode == "aunix":
        bundle = Path(m["aunix"]["bundle"])
        for fn in ("Image", "initrd"):
            dst = d / fn
            shutil.copyfile(bundle / fn, dst)
            dst.chmod(0o400)
            require(sha(dst) == m["aunix"]["sha256"][fn], fn)
            copies[fn] = dst.stat().st_ino
        pay = m["aunix"]["payload"]
        dst = d / "payload.ext4"
        shutil.copyfile(pay["path"], dst)
        dst.chmod(0o400)
        require(sha(dst) == pay["sha256"], "payload.ext4")
        copies["payload.ext4"] = dst.stat().st_ino
        base = bundle / "root.raw"
        base_before = sha(base)
        require(base_before == ROOT_SHA, "Aunix root.raw changed")
        sp.run(
            [TOOLS / "usr/bin/qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw",
             "-b", str(base), "layer.qcow2"],
            cwd=d, env=ab.env(TOOLS), check=True,
        )
    else:
        for fn, info in (
            ("QEMU_EFI.fd", m["zcore"]["firmware"]),
            ("esp.img", m["zcore"]["esp"]),
            ("rootfs.sfs", m["zcore"]["rootfs"]),
        ):
            dst = d / fn
            shutil.copyfile(info["path"], dst)
            dst.chmod(0o400)
            require(sha(dst) == info["sha256"], fn)
            copies[fn] = dst.stat().st_ino
        if data_disk is not None:
            data_before_sha = sha(plain(data_disk))
            # Point QEMU directly at shared data_disk (absolute path in argv) so boot1 writes persist to boot2!
            idx = argv.index("file=data.sfs,if=none,format=raw,id=x1,cache=none")
            argv[idx] = f"file={data_disk},if=none,format=raw,id=x1,cache=none"

    rec = dict(
        plan="PLAN-162",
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
        clk_tck=hz,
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
    proc = sp.Popen(
        argv, cwd=d, env=qenv,
        stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE,
    )
    rec["pid"] = proc.pid
    qmp_sock = None
    pump = SerialPump(proc)
    try:
        hs_deadline = time.monotonic() + LIMITS["qmp"]
        qmp_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connect(qmp_sock, d / "qmp.sock", proc, hs_deadline)
        cred = qmp_sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        rec["peer"] = list(struct.unpack("3i", cred))
        mon = Monitor(qmp_sock, hs_deadline, rec["qmp"], d / "qmp_events.jsonl")
        mon.start(rec)
        t_run0 = time.monotonic()
        rec["handshake"] = round(t_run0 - t_start, 3)

        guest_lim = LIMITS["aunix"] if mode == "aunix" else (LIMITS["tcg"] if mode == "tcg" else LIMITS["kvm_boot"])
        deadline = t_run0 + guest_lim
        mon.deadline = deadline

        # For pure WFI regression boot, close QMP immediately so ZERO external QMP commands are possible!
        if case == "wfi":
            qmp_sock.close()
            qmp_sock = None
            mon = None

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
            wait_cond(lambda: "OS162_READY " in pump.text(mode), "OS162_READY")
            proc.stdin.write(f"{case} {token} {persist_nonce}\n".encode())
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

        def counter_ready(png: Path, ox: int, oy: int, w: int) -> bool:
            with Image.open(png) as img:
                rgb = img.convert("RGB")
                strip = rgb.crop((ox + 8, oy + 4, ox + w - 8, oy + 56))
                cols = strip.getcolors(4096) or []
                white = sum(n for n, c in cols if c[0] >= 245 and c[1] >= 245 and c[2] >= 245)
                bg = sum(n for n, c in cols if c == BG_RGB)
                total = strip.width * strip.height
                return white < total - 200 and bg < total - 200

        def slot_frames(slot: int) -> int:
            return sum(1 for mm in WM_FRAME_RE.finditer(pump.text(mode)) if int(mm.group(3)) == slot)

        def click_counter_settled(step_name: str, x0: int, y0: int, w0: int, h0: int, prev_c: bytes) -> bytes:
            click_abs(x0 + BTN_COUNTER_PLUS[0], y0 + BTN_COUNTER_PLUS[1])
            until1 = min(deadline, time.monotonic() + (4.0 if mode == "tcg" else 1.5))
            clicked_c = prev_c
            while True:
                pump.poll_once(0.05 if mode == "tcg" else 0.03)
                pi = screendump(step_name)
                cur_c = crop_bytes(pi, x0, y0, w0, h0)
                if cur_c != prev_c or time.monotonic() >= until1:
                    clicked_c = cur_c
                    break
                rec["captures"].pop()
            rec["captures"].pop()
            move_abs(WIDTH - 20, HEIGHT - 20)
            until2 = min(deadline, time.monotonic() + (2.0 if mode == "tcg" else 1.0))
            last_c = None
            while True:
                pump.poll_once(0.08 if mode == "tcg" else 0.05)
                pi = screendump(step_name)
                cur_c = crop_bytes(pi, x0, y0, w0, h0)
                if cur_c != prev_c and cur_c != clicked_c and cur_c == last_c:
                    return cur_c
                if time.monotonic() >= until2:
                    return cur_c
                last_c = cur_c
                rec["captures"].pop()

        def drive_boot1(prefix: str):
            def find_slots():
                txt = pump.text(mode)
                s0 = s1 = None
                for mm in WM_FRAME_RE.finditer(txt):
                    sl = int(mm.group(3))
                    info = tuple(int(g) for g in mm.groups())
                    if sl == 0 and s0 is None:
                        s0 = info
                    elif sl == 1 and s1 is None:
                        s1 = info
                return (s0, s1) if (s0 and s1) else None

            s0, s1 = wait_cond(find_slots, f"{prefix} both windows mapped")
            _, win0, _, pid0, _, x0, y0, w0, h0, cx0, cy0 = s0
            _, win1, _, pid1, _, x1, y1, w1, h1, cx1, cy1 = s1
            rec["windows"][f"{prefix}slot0"] = dict(win=win0, pid=pid0, x=x0, y=y0, w=w0, h=h0, close=[cx0, cy0])
            rec["windows"][f"{prefix}slot1"] = dict(win=win1, pid=pid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1])

            # Wait until Counter RQ window draws real content (not white placeholder)
            wait_end = min(deadline, time.monotonic() + (8.0 if mode == "tcg" else 3.0))
            while True:
                p0 = screendump(f"{prefix}both_open")
                if counter_ready(p0, x0, y0, w0) or time.monotonic() >= wait_end:
                    break
                rec["captures"].pop()
                pump.poll_once(0.05)

            # Click Counter +1 twice (park cursor outside windows for deterministic unhovered crops)
            prev_c = crop_bytes(p0, x0, y0, w0, h0)
            for idx in (1, 2):
                prev_c = click_counter_settled(f"{prefix}counter_{idx}", x0, y0, w0, h0, prev_c)

            # Switch focus to NotesPad (Slot 1): click ADD twice + SAVE -> rev=2
            # Wait for each compositor frame commit explicitly so saved strip is rendered before screendump.
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_ADD[0], y1 + BTN_NOTES_ADD[1])
            wait_cond(lambda: "OS162_NOTES action=add rev=1" in pump.text(mode), f"{prefix} notes add 1")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes rev=1 commit")
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_ADD[0], y1 + BTN_NOTES_ADD[1])
            wait_cond(lambda: "OS162_NOTES action=add rev=2" in pump.text(mode), f"{prefix} notes add 2")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes rev=2 commit")
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_SAVE[0], y1 + BTN_NOTES_SAVE[1])
            wait_cond(lambda: "OS162_NOTES saved rev=2 " in pump.text(mode), f"{prefix} notes save 2")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes save=2 commit")
            move_abs(WIDTH - 20, HEIGHT - 20)
            pump.poll_once(0.15 if mode == "tcg" else 0.08)
            screendump(f"{prefix}both_interacted")

            # Close Counter (Slot 0) independently -> NotesPad (Slot 1) stays alive!
            click_abs(cx0, cy0)
            move_abs(WIDTH - 20, HEIGHT - 20)
            wait_cond(lambda: "OS162_STAGE stage=counter_closed " in pump.text(mode), f"{prefix} counter closed")
            pump.poll_once(0.15 if mode == "tcg" else 0.08)
            screendump(f"{prefix}counter_closed")

            # NotesPad still interactive after Counter closed: ADD -> rev=3, SAVE -> persisted!
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_ADD[0], y1 + BTN_NOTES_ADD[1])
            wait_cond(lambda: "OS162_NOTES action=add rev=3" in pump.text(mode), f"{prefix} notes add 3")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes rev=3 commit")
            f1 = slot_frames(1)
            click_abs(x1 + BTN_NOTES_SAVE[0], y1 + BTN_NOTES_SAVE[1])
            wait_cond(lambda: "OS162_NOTES saved rev=3 " in pump.text(mode), f"{prefix} notes save 3")
            wait_cond(lambda: slot_frames(1) > f1, f"{prefix} notes save=3 commit")
            move_abs(WIDTH - 20, HEIGHT - 20)
            pump.poll_once(0.15 if mode == "tcg" else 0.08)
            screendump(f"{prefix}notes_rev3")

            # Close NotesPad [X]
            click_abs(cx1, cy1)
            move_abs(WIDTH - 20, HEIGHT - 20)
            wait_cond(lambda: "OS162_STAGE stage=notes_closed " in pump.text(mode), f"{prefix} notes closed")
            pump.poll_once(0.05)
            screendump(f"{prefix}all_closed")

        def drive_boot2(prefix: str, prev_frames: int = 0):
            wait_cond(lambda: "OS162_PERSIST_VERIFY ok=1 rev=3 " in pump.text(mode), f"{prefix} persist verify")
            wait_cond(lambda: "OS162_NOTES loaded rev=3 " in pump.text(mode), f"{prefix} notes loaded rev=3")

            def find_b2_slots():
                txt = pump.text(mode)
                matches = list(WM_FRAME_RE.finditer(txt))[prev_frames:]
                s0 = s1 = None
                for mm in matches:
                    sl = int(mm.group(3))
                    info = tuple(int(g) for g in mm.groups())
                    if sl == 0 and s0 is None:
                        s0 = info
                    elif sl == 1 and s1 is None:
                        s1 = info
                return (s0, s1) if (s0 and s1) else None

            s0, s1 = wait_cond(find_b2_slots, f"{prefix} reboot both windows mapped")
            _, win0, _, pid0, _, x0, y0, w0, h0, cx0, cy0 = s0
            _, win1, _, pid1, _, x1, y1, w1, h1, cx1, cy1 = s1
            rec["windows"][f"{prefix}slot0"] = dict(win=win0, pid=pid0, x=x0, y=y0, w=w0, h=h0, close=[cx0, cy0])
            rec["windows"][f"{prefix}slot1"] = dict(win=win1, pid=pid1, x=x1, y=y1, w=w1, h=h1, close=[cx1, cy1])

            wait_end = min(deadline, time.monotonic() + (8.0 if mode == "tcg" else 3.0))
            while True:
                p0 = screendump(f"{prefix}reboot_both_open")
                if counter_ready(p0, x0, y0, w0) or time.monotonic() >= wait_end:
                    break
                rec["captures"].pop()
                pump.poll_once(0.05)

            # Click Counter +1 once to prove live interaction after reboot
            prev_c = crop_bytes(p0, x0, y0, w0, h0)
            click_counter_settled(f"{prefix}reboot_counter_1", x0, y0, w0, h0, prev_c)

            # Close Counter first, wait for it to unmap, capture screenshot proving Slot 0 cleared & NotesPad alive
            base_unmaps = len(WM_UNMAP_RE.findall(pump.text(mode)))
            click_abs(cx0, cy0)
            move_abs(WIDTH - 20, HEIGHT - 20)
            wait_cond(
                lambda: len(WM_UNMAP_RE.findall(pump.text(mode))) >= base_unmaps + 1,
                f"{prefix} counter unmapped",
            )
            pump.poll_once(0.05)
            screendump(f"{prefix}reboot_counter_closed")
            # Now close NotesPad -> both apps exit and boot2 powers off cleanly
            click_abs(cx1, cy1)
            move_abs(WIDTH - 20, HEIGHT - 20)
            if case == "linux":
                wait_cond(
                    lambda: "OS162_SESSION wait role=notes-pad-reboot " in pump.text(mode),
                    f"{prefix} notes-pad-reboot exit",
                )

        if case == "boot1":
            drive_boot1("b1_")
        elif case == "boot2":
            drive_boot2("b2_", 0)
        elif case == "linux":
            drive_boot1("b1_")
            prev_f = len(WM_FRAME_RE.findall(pump.text(mode)))
            drive_boot2("b2_", prev_f)
        elif case in ("native", "wfi"):
            pass
        else:
            raise ValueError(f"unknown case {case}")

        # Wait for guest clean exit
        wait_cond(lambda: proc.poll() is not None, "guest poweroff")
        t_clean0 = time.monotonic()
        proc.wait(timeout=LIMITS["cleanup"])
        pump.poll_once(0.01)
        stderr_bytes = proc.stderr.read()
        t_clean1 = time.monotonic()
        terminated = False
    except Exception:
        terminated = True
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)
        raw_err = bytes(pump.raw)
        (d / "serial.raw").write_bytes(raw_err)
        try:
            u_e, k_e = ab.split_uart(raw_err)
            (d / "serial.log").write_bytes(u_e)
            (d / "kernel.log").write_bytes(k_e)
        except Exception:
            (d / "serial.log").write_bytes(raw_err)
        raise
    finally:
        if qmp_sock is not None:
            qmp_sock.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)

    raw_bytes = bytes(pump.raw)
    (d / "serial.raw").write_bytes(raw_bytes)
    if mode == "aunix":
        (d / "serial.log").write_bytes(raw_bytes)
        (d / "kernel.log").write_bytes(b"")
    else:
        u_b, k_b = ab.split_uart(raw_bytes)
        (d / "serial.log").write_bytes(u_b)
        (d / "kernel.log").write_bytes(k_b)
    (d / "qemu.log").write_bytes(stderr_bytes)

    if mode == "aunix":
        rec["base_after"] = sha(Path(m["aunix"]["bundle"]) / "root.raw")
        require(rec["base_after"] == ROOT_SHA, "Aunix root.raw modified")
    else:
        require(sha(d / "rootfs.sfs") == m["zcore"]["rootfs"]["sha256"], "zCore rootfs.sfs modified!")
        if data_disk is not None:
            rec["data_after_sha"] = sha(plain(data_disk))

    if discard_media:
        for fn in ("QEMU_EFI.fd", "esp.img", "rootfs.sfs", "Image", "initrd", "payload.ext4", "layer.qcow2", "qmp.sock"):
            p = d / fn
            if p.exists():
                p.unlink()

    t_total1 = time.monotonic()
    rec["returncode"] = proc.returncode
    rec["terminated"] = terminated
    rec["guest"] = round(t_clean0 - t_run0, 3)
    rec["cleanup"] = round(t_clean1 - t_clean0, 3)
    rec["total_seconds"] = round(t_total1 - t_total0, 3)
    rec["logs"] = {
        fn: sha(d / fn)
        for fn in ("serial.raw", "serial.log", "kernel.log", "qemu.log")
    }
    if case == "wfi":
        require(pump.wfi_ticks0 is not None and pump.wfi_ticks1 is not None, "missing WFI CPU ticks")
        wall_s = round(pump.wfi_t1 - pump.wfi_t0, 4)
        cpu_s = round((pump.wfi_ticks1 - pump.wfi_ticks0) / float(hz), 4)
        duty = round(cpu_s / wall_s * 100.0, 2)
        rec["idle_sample"] = dict(
            ticks0=pump.wfi_ticks0, ticks1=pump.wfi_ticks1,
            wall_seconds=wall_s, host_cpu_seconds=cpu_s, duty_pct=duty,
        )

    write(d / "record.json", rec)
    extra = f" duty={rec['idle_sample']['duty_pct']}%" if "idle_sample" in rec else ""
    print(f"{label} ({mode}/{case}): rc={rec['returncode']} guest={rec['guest']:.3f}s total={rec['total_seconds']:.3f}s{extra}", flush=True)
    return rec


def host_gate_snapshot() -> dict:
    l1, l5, l15 = os.getloadavg()
    return dict(
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        loadavg=[round(l1, 2), round(l5, 2), round(l15, 2)],
        nproc=os.cpu_count(),
    )


def run_pair(m: dict, m_sha: str, name: str, mode: str, out_dir: Path, *, batch_id: str) -> dict:
    pdir = fresh(out_dir)
    pnonce = secrets.token_hex(12)
    data_disk = pdir / "data.sfs"
    shutil.copyfile(m["zcore"]["data_init"]["path"], data_disk)
    data_disk.chmod(0o600)
    init_sha = sha(data_disk)
    require(init_sha == m["zcore"]["data_init"]["sha256"], "data-init copy")

    r1 = run_boot(m, m_sha, f"{name}-boot1", mode, "boot1", pdir / "boot1",
                  batch_id=batch_id, persist_nonce=pnonce, data_disk=data_disk)
    mid_sha = sha(data_disk)
    require(mid_sha != init_sha, f"{name}: data.sfs did not change after boot1!")

    r2 = run_boot(m, m_sha, f"{name}-boot2", mode, "boot2", pdir / "boot2",
                  batch_id=batch_id, persist_nonce=pnonce, data_disk=data_disk)
    end_sha = sha(data_disk)
    # Remove disposable 8 MiB writable copy after recording hashes
    data_disk.unlink()

    pair = dict(
        name=name, mode=mode, persist_nonce=pnonce,
        data_init_sha=init_sha, data_after_boot1_sha=mid_sha, data_after_boot2_sha=end_sha,
        boot1_total=r1["total_seconds"], boot2_total=r2["total_seconds"],
    )
    write(pdir / "pair.json", pair)
    return pair


def main():
    ap = argparse.ArgumentParser(description="PLAN-162 build-free multi-app persistent session runner")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    scope()
    m_path = plain(args.manifest)
    m_sha = sha(m_path)
    m = load(m_path)
    k162.verify(m["zcore"], m["stage"]["files"])

    out = fresh(args.out)
    batch_id = secrets.token_hex(8)
    t0 = time.monotonic()
    gate_before = host_gate_snapshot()

    aunix_nonce = secrets.token_hex(12)
    r_aunix = run_boot(m, m_sha, "aunix", "aunix", "linux", out / "aunix",
                       batch_id=batch_id, persist_nonce=aunix_nonce)
    p_tcg = run_pair(m, m_sha, "tcg", "tcg", out / "tcg", batch_id=batch_id)
    p_r1 = run_pair(m, m_sha, "round1", "kvm", out / "round1", batch_id=batch_id)
    p_r2 = run_pair(m, m_sha, "round2", "kvm", out / "round2", batch_id=batch_id)

    reg_dir = fresh(out / "reg")
    r_nat = run_boot(m, m_sha, "kvm-native", "kvm", "native", reg_dir / "native",
                     batch_id=batch_id, persist_nonce=secrets.token_hex(8))
    r_wfi = run_boot(m, m_sha, "kvm-wfi", "kvm", "wfi", reg_dir / "wfi",
                     batch_id=batch_id, persist_nonce=secrets.token_hex(8))

    suite = dict(
        plan="PLAN-162",
        batch_id=batch_id,
        manifest=m_sha,
        os_sha256=m["zcore"]["os_sha256"],
        gate_before=gate_before,
        gate_after=host_gate_snapshot(),
        aunix=dict(guest=r_aunix["guest"], total=r_aunix["total_seconds"]),
        tcg=p_tcg,
        round1=p_r1,
        round2=p_r2,
        reg=dict(
            native_total=r_nat["total_seconds"],
            wfi_total=r_wfi["total_seconds"],
            wfi_duty_pct=r_wfi["idle_sample"]["duty_pct"],
        ),
        total_seconds=round(time.monotonic() - t0, 3),
    )
    write(out / "suite.json", suite)
    print(f"PLAN-162 suite complete at {out} in {suite['total_seconds']:.3f}s")


if __name__ == "__main__":
    main()
