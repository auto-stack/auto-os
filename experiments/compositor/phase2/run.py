"""PLAN-165 build-free formal runner for Track 2 Phase 2 DRM/KMS compositor.

Runs 6 cold boots using a single frozen `auto-compositor` binary:
  1. aunix             - Aunix ARM64 KVM ground truth (Linux 6.18 /dev/dri/card0: all 5 Phase 2 cases)
  2. starry_xkb_clip   - StarryOS ARM64 KVM XKB v1 keyboard text input + cross-client pipe clipboard
  3. starry_dmabuf_dir - StarryOS ARM64 KVM PRIME dma-buf zero-copy direct scanout + popup fallback + idle
  4. starry_dmabuf_fc  - StarryOS ARM64 KVM PRIME dma-buf `--force-composite` control (pixel-bit-exact)
  5. starry_alpha_gate - StarryOS ARM64 KVM translucent fullscreen ARGB8888 reject -> opaque_region direct
  6. starry_dpms       - StarryOS ARM64 KVM F11 atomic ACTIVE=0 sleep (zero commits) -> F12 ACTIVE=1 wake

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

from profile165 import (
    AUNIX_RAM, EXPECTED_TYPED_TEXT, HEIGHT, LIMITS, ROOT_SHA, STARRY_RAM,
    TOOLS, WIDTH, ab, abs_coords, fresh, load, plain, require, scope, sha,
    write,
)

COMP_FRAME_RE = re.compile(
    r"OS164_COMP frame=(\d+) win=(\d+) slot=(\d+) fullscreen=([01]) "
    r"scanout=(direct|dmabuf_direct|composite) pid=(\d+) uid=(\d+) "
    r"x=(\d+) y=(\d+) width=(\d+) height=(\d+) close=(\d+),(\d+)\r?\n"
)

# QMP key sequence producing "aUtOS-165" + Enter via real evdev + XKB v1 + libxkbcommon
TYPED_QMP_SEQ = (
    ("a", False),
    ("u", True),
    ("t", False),
    ("o", True),
    ("s", True),
    ("minus", False),
    ("1", False),
    ("6", False),
    ("5", False),
    ("ret", False),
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
        require(kvm.get("present") is True, f"kvm present: {kvm}")
        require(kvm.get("enabled") is True, f"kvm enabled: {kvm}")
        st = replies.get("query-status", {})
        want_st = "prelaunch" if paused else "running"
        require(st.get("status") == want_st, f"status: {st} want={want_st}")


def qemu_argv(m: dict, mode: str, token: str, *, disk_path: Path | None = None, tools: Path = TOOLS) -> list[str]:
    qemu = str(tools / "usr/bin/qemu-system-aarch64")
    base = [
        qemu, "-L", str(tools / "usr/share/qemu"), "-no-user-config", "-nodefaults",
        "-name", f"os165-{token}",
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
    if mode == "kvm":
        require(disk_path is not None, "disk_path required for StarryOS")
        return [
            *base, "-machine", "virt,gic-version=3,its=off", "-accel", "kvm", "-cpu", "host",
            "-smp", "2", "-m", STARRY_RAM,
            "-kernel", "starryos.bin",
            "-device", f"virtio-gpu-pci,xres={WIDTH},yres={HEIGHT}",
            "-device", "virtio-keyboard-pci",
            "-device", "virtio-tablet-pci",
            "-device", "nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65",
            "-drive", f"id=disk0,if=none,format=raw,file={disk_path}",
        ]
    raise ValueError(f"unsupported mode {mode}")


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
            batch_id: str, *, work_disk: Path | None = None) -> dict:
    d = fresh(out_dir / label)
    token = secrets.token_hex(16)

    copies = {}
    base_before = None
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
        argv = qemu_argv(m, mode, token, disk_path=work_disk)

    rec = dict(
        plan="PLAN-165",
        label=label,
        mode=mode,
        case=case,
        batch_id=batch_id,
        manifest=m_sha,
        token=token,
        argv=argv,
        exe_sha=sha(Path(argv[0])),
        copies=copies,
        qmp=[],
        captures=[],
        windows={},
    )
    if base_before is not None:
        rec["base_before"] = base_before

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

        guest_lim = LIMITS["aunix"] if mode == "aunix" else LIMITS["kvm_boot"]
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
            wait_cond(lambda: "OS165_READY " in pump.text(), "OS165_READY")
            proc.stdin.write(f"{case} {token}\n".encode("utf-8"))
            proc.stdin.flush()

        def slice_after(marker: str) -> str:
            txt = pump.text()
            idx = txt.find(marker)
            return txt[idx:] if idx >= 0 else ""

        def press_key(qcode: str, shift: bool = False):
            if shift:
                mon.ask("input-send-event", events=[{"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": "shift"}}}])
                time.sleep(0.015)
            mon.ask("input-send-event", events=[{"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": qcode}}}])
            time.sleep(0.015)
            mon.ask("input-send-event", events=[{"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": qcode}}}])
            if shift:
                time.sleep(0.015)
                mon.ask("input-send-event", events=[{"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": "shift"}}}])
            time.sleep(0.015)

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

        def screendump_settled(step: str, max_s: float = 2.0) -> Path:
            until = min(deadline, time.monotonic() + max_s)
            last_h = None
            while True:
                p_img = screendump(step)
                cur_h = rec["captures"][-1]["sha256"]
                if cur_h == last_h or time.monotonic() >= until:
                    return p_img
                last_h = cur_h
                rec["captures"].pop()
                pump.poll_once(0.04)

        def drive_xkb_clip():
            marker = "OS165_PHASE begin=xkb_clip "
            wait_cond(
                lambda: "OS165_STAGE phase=xkb_clip stage=ready " in slice_after(marker)
                and "OS165_XKB keymap_ok=1 role=sender " in slice_after(marker)
                and "OS165_XKB keymap_ok=1 role=receiver " in slice_after(marker),
                "xkb_clip ready",
            )
            def find_two():
                sl = slice_after(marker)
                s0 = s1 = None
                for mm in COMP_FRAME_RE.finditer(sl):
                    slot = int(mm.group(3))
                    info = (int(mm.group(8)), int(mm.group(9)), int(mm.group(10)), int(mm.group(11)))
                    if slot == 0 and s0 is None:
                        s0 = info
                    elif slot == 1 and s1 is None:
                        s1 = info
                return (s0, s1) if (s0 and s1) else None

            s0, s1 = wait_cond(find_two, "xkb_clip slots 0/1")
            x0, y0, w0, h0 = s0
            x1, y1, w1, h1 = s1
            rec["windows"]["xkb_slot0"] = dict(x=x0, y=y0, w=w0, h=h0)
            rec["windows"]["xkb_slot1"] = dict(x=x1, y=y1, w=w1, h=h1)

            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_settled("xkb_initial")

            # Click Slot 0 (sender), type "aUtOS-165" + Enter via real QMP keys
            click_abs(x0 + w0 // 2, y0 + h0 // 2)
            wait_cond(lambda: "OS165_XKB focus role=sender " in slice_after(marker), "sender focus")
            for qcode, sh in TYPED_QMP_SEQ:
                press_key(qcode, shift=sh)
            wait_cond(
                lambda: f"OS165_CLIP published role=sender text={EXPECTED_TYPED_TEXT}" in slice_after(marker),
                "clipboard published",
            )

            # Click Slot 1 (receiver) to trigger wl_data_device::selection + pipe transfer
            click_abs(x1 + w1 // 2, y1 + h1 // 2)
            wait_cond(
                lambda: f"OS165_CLIP received role=receiver mime=text/plain;charset=utf-8 len={len(EXPECTED_TYPED_TEXT)} text={EXPECTED_TYPED_TEXT}"
                in slice_after(marker),
                "clipboard received",
            )
            move_abs(WIDTH - 20, HEIGHT - 20)
            screendump_settled("xkb_received")
            press_key("f9")
            wait_cond(lambda: "OS165_PHASE end=xkb_clip rc=0" in slice_after(marker), "xkb_clip end")

        def drive_dmabuf(phase: str, force_composite: bool):
            marker = f"OS165_PHASE begin={phase} "
            wait_cond(
                lambda: f"OS165_STAGE phase={phase} stage=fs_ready" in slice_after(marker)
                and any(int(mm.group(4)) == 1 for mm in COMP_FRAME_RE.finditer(slice_after(marker))),
                f"{phase} fs_ready",
            )
            screendump_settled(f"{phase}_open")
            press_key("f9")

            if not force_composite:
                wait_cond(
                    lambda: f"OS165_STAGE phase={phase} stage=popup_ready" in slice_after(marker)
                    and any(int(mm.group(4)) == 0 for mm in COMP_FRAME_RE.finditer(slice_after(marker))),
                    f"{phase} popup_ready",
                )
                screendump_settled(f"{phase}_popup")
                press_key("f9")

                wait_cond(
                    lambda: f"OS165_STAGE phase={phase} stage=returned_direct" in slice_after(marker),
                    f"{phase} returned_direct",
                )
                screendump_settled(f"{phase}_returned")
                press_key("f9")

                wait_cond(
                    lambda: f"OS165_STAGE phase={phase} stage=idle_done" in slice_after(marker),
                    f"{phase} idle_done",
                )
            wait_cond(lambda: f"OS165_PHASE end={phase} rc=0" in slice_after(marker), f"{phase} end")

        def drive_alpha_gate():
            marker = "OS165_PHASE begin=alpha_gate "
            wait_cond(
                lambda: "OS165_STAGE phase=alpha_gate stage=translucent_ready " in slice_after(marker)
                and "OS165_COMP scanout_reject " in slice_after(marker),
                "alpha translucent_ready",
            )
            screendump_settled("alpha_translucent")
            press_key("f9")

            wait_cond(
                lambda: "OS165_STAGE phase=alpha_gate stage=opaque_ready " in slice_after(marker)
                and "OS164_COMP scanout_change from=composite to=direct " in slice_after(marker),
                "alpha opaque direct",
            )
            screendump_settled("alpha_opaque")
            press_key("f9")
            wait_cond(lambda: "OS165_PHASE end=alpha_gate rc=0" in slice_after(marker), "alpha_gate end")

        def drive_dpms():
            marker = "OS165_PHASE begin=dpms "
            wait_cond(
                lambda: "OS165_STAGE phase=dpms stage=before_sleep " in slice_after(marker)
                and any(int(mm.group(4)) == 1 for mm in COMP_FRAME_RE.finditer(slice_after(marker))),
                "dpms before_sleep",
            )
            screendump_settled("dpms_before")

            # F11 -> real DRM atomic ACTIVE=0 sleep
            press_key("f11")
            wait_cond(lambda: "OS165_COMP dpms state=off active=0" in slice_after(marker), "dpms off")
            # Sleep 550 ms while display is off -> zero commits allowed during sleep
            time.sleep(0.55)
            # F12 -> real DRM atomic ACTIVE=1 wake
            press_key("f12")
            wait_cond(lambda: "OS165_COMP dpms state=on active=1" in slice_after(marker), "dpms on")
            time.sleep(0.15)
            screendump_settled("dpms_after")

            press_key("f9")
            wait_cond(lambda: "OS165_PHASE end=dpms rc=0" in slice_after(marker), "dpms end")

        if mode == "aunix":
            wait_cond(lambda: f"OS165_BEGIN nonce={token} mode=linux" in pump.text(), "Aunix BEGIN")
            drive_xkb_clip()
            drive_dmabuf("dmabuf_dir", False)
            drive_dmabuf("dmabuf_fc", True)
            drive_alpha_gate()
            drive_dpms()
            wait_cond(lambda: f"OS165_END nonce={token} mode=linux rc=0" in pump.text(), "Aunix END")
        elif case == "xkb_clip":
            drive_xkb_clip()
            wait_cond(lambda: f"OS165_END nonce={token} mode=xkb_clip rc=0" in pump.text(), "xkb_clip END")
        elif case == "dmabuf_dir":
            drive_dmabuf("dmabuf_dir", False)
            wait_cond(lambda: f"OS165_END nonce={token} mode=dmabuf_dir rc=0" in pump.text(), "dmabuf_dir END")
        elif case == "dmabuf_fc":
            drive_dmabuf("dmabuf_fc", True)
            wait_cond(lambda: f"OS165_END nonce={token} mode=dmabuf_fc rc=0" in pump.text(), "dmabuf_fc END")
        elif case == "alpha_gate":
            drive_alpha_gate()
            wait_cond(lambda: f"OS165_END nonce={token} mode=alpha_gate rc=0" in pump.text(), "alpha_gate END")
        elif case == "dpms":
            drive_dpms()
            wait_cond(lambda: f"OS165_END nonce={token} mode=dpms rc=0" in pump.text(), "dpms END")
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
        rec["total_seconds"] = round(time.monotonic() - t_start, 3)
        write(d / "record.json", rec)
    return rec


def main():
    ap = argparse.ArgumentParser(description="PLAN-165 build-free Track 2 Phase 2 runner")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    m_path = plain(Path(args.manifest))
    m_sha = sha(m_path)
    m = load(m_path)
    require(m.get("plan") == "PLAN-165", "expected PLAN-165 manifest")

    out_dir = fresh(Path(args.out))
    batch_id = f"os165_{secrets.token_hex(6)}"
    rootfs_init = plain(Path(m["starryos"]["rootfs_init"]["path"]))
    rootfs_init_sha = m["starryos"]["rootfs_init"]["sha256"]
    require(sha(rootfs_init) == rootfs_init_sha, "starry-rootfs-init.img sha256 mismatch")

    results = {}

    results["aunix"] = run_one(m, m_sha, out_dir, "aunix", "aunix", "linux", batch_id)
    print(f"aunix: rc={results['aunix']['returncode']} total={results['aunix']['total_seconds']}s")

    for label, case in (
        ("starry_xkb_clip", "xkb_clip"),
        ("starry_dmabuf_dir", "dmabuf_dir"),
        ("starry_dmabuf_fc", "dmabuf_fc"),
        ("starry_alpha_gate", "alpha_gate"),
        ("starry_dpms", "dpms"),
    ):
        wd = out_dir / f"work_{label}.img"
        shutil.copyfile(rootfs_init, wd)
        wd.chmod(0o600)
        try:
            results[label] = run_one(m, m_sha, out_dir, label, "kvm", case, batch_id, work_disk=wd)
            print(f"{label}: rc={results[label]['returncode']} total={results[label]['total_seconds']}s")
        finally:
            if wd.exists():
                wd.unlink()

    summary = dict(
        plan="PLAN-165",
        batch_id=batch_id,
        manifest=m_sha,
        manifest_path=str(m_path),
        compositor_sha=m["compositor"]["bin"]["sha256"],
        rootfs_init_sha=rootfs_init_sha,
        total_seconds=round(time.monotonic() - t0, 3),
        boots={
            k: dict(
                mode=v["mode"],
                case=v["case"],
                pid=v["pid"],
                token=v["token"],
                handshake=v["handshake"],
                guest=v["guest"],
                cleanup=v["cleanup"],
                total_seconds=v["total_seconds"],
            )
            for k, v in results.items()
        },
    )
    write(out_dir / "summary.json", summary)
    print(f"PLAN-165 suite PASS ({len(results)} cold boots) in {summary['total_seconds']}s -> {out_dir}")


if __name__ == "__main__":
    main()
