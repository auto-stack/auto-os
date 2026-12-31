"""PLAN-161 Spark ARM64 zCore WFI & GICv3 runner (build-free).

Executes:
1. WFI repeated idle wakeup matrix (3x GICv3 KVM + GICv3 TCG + GICv2 TCG),
   sampling /proc/<qemu_pid>/stat CPU time strictly between OS161_WFI_BEGIN and
   OS161_WFI_DONE with zero QMP `info registers` or external stimuli.
2. Full PLAN-160 23-boot Counter RQ window regression (Aunix KVM + TCG rq/explicit
   + 2 rounds x 9 KVM cases = 20 cold boots) on the exact same frozen real-WFI
   GICv3 kernel binary.
"""
import argparse
import importlib.util as _ilu
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shutil
import socket
import subprocess as sp
import sys
import time

from profile161 import (
    HERE, KVM_CASES, LIMITS, P, P160_MANIFEST, P160_MANIFEST_SHA, RQ, TCG_CASES,
    TOOLS, ZCORE_RAM, ab, fresh, load, p160, plain, read, ref, require, scope,
    sha, write,
)
import kernel as k161

sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from probe_arm64_guest import QMP, connect, remaining

def _load_rq_check():
    prev_k = sys.modules.get("kernel")
    sys.modules["kernel"] = k161.k160
    try:
        sc = _ilu.spec_from_file_location("chk160_for_run", RQ / "check.py")
        mod = _ilu.module_from_spec(sc)
        sc.loader.exec_module(mod)
        return mod
    finally:
        if prev_k is None:
            sys.modules.pop("kernel", None)
        else:
            sys.modules["kernel"] = prev_k


chk160 = _load_rq_check()
_sr = _ilu.spec_from_file_location("run160", RQ / "run.py")
run160 = _ilu.module_from_spec(_sr)
_sr.loader.exec_module(run160)

GIC_RE = re.compile(r"OS161_GIC rev=(\d+) driver=(gicv[23]) timer_irq=(\d+)")
BEGIN_RE = re.compile(r"OS161_WFI_BEGIN rounds=(\d+) step_ms=(\d+)")
TICK_RE = re.compile(r"OS161_WFI_TICK round=(\d+) dt_ms=([0-9.]+) total_ms=([0-9.]+)")
DONE_RE = re.compile(
    r"OS161_WFI_DONE rounds=(\d+) elapsed_ms=([0-9.]+) min_ms=([0-9.]+) max_ms=([0-9.]+) ok=([01])"
)
SUMMARY_RE = re.compile(
    r"OS161_IRQ_SUMMARY gic=(gicv[23]) timer_irqs=(\d+) uart_irqs=(\d+) wfi_calls=(\d+)"
)


def read_proc_cpu_ticks(pid: int) -> int:
    st = Path(f"/proc/{pid}/stat").read_text()
    rest = st[st.rfind(")") + 2:].split()
    return int(rest[11]) + int(rest[12])  # utime + stime in CLK_TCK


def compute_duty_pct(ticks0: int, ticks1: int, wall_s: float, hz: int) -> tuple[float, float]:
    require(wall_s > 0 and hz > 0 and ticks1 >= ticks0, "invalid CPU sample window")
    cpu_s = (ticks1 - ticks0) / float(hz)
    return round(cpu_s, 4), round(cpu_s / wall_s * 100.0, 2)


def wfi_qemu_argv(m: dict, mode: str, gic_ver: int, token: str, tools: Path = TOOLS) -> list[str]:
    qemu = str(tools / "usr/bin/qemu-system-aarch64")
    base = [
        qemu, "-L", str(tools / "usr/share/qemu"), "-no-user-config", "-nodefaults",
        "-name", f"os161-{token}",
        "-no-reboot", "-display", "none", "-monitor", "none", "-nic", "none",
        "-qmp", "unix:qmp.sock,server=on,wait=off", "-S", "-serial", "stdio",
    ]
    if mode == "kvm":
        require(gic_ver == 3, "Spark KVM in-kernel VGIC requires gic-version=3")
        mach = ["-machine", "virt,gic-version=3", "-accel", "kvm", "-cpu", "host"]
    elif mode == "tcg":
        require(gic_ver in (2, 3), f"unsupported gic_ver {gic_ver}")
        mach = ["-machine", f"virt,gic-version={gic_ver}", "-accel", "tcg", "-cpu", "cortex-a72"]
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
    ]


class WfiMonitor(QMP):
    def start(self, r: dict):
        require("QMP" in self.read(), "QMP greeting")
        self.command("qmp_capabilities")
        self.command("query-name")
        self.command("query-kvm")
        self.command("query-status")
        r["gic"] = self.ask_gic()
        self._verify(r, paused=True)
        self.command("cont")
        self.command("query-status")
        self._verify(r, paused=False)

    def ask_gic(self):
        token = secrets.token_hex(8)
        msg = dict(execute="query-gic-capabilities", id=token)
        self.sock.settimeout(remaining(self.deadline))
        self.sock.sendall(json.dumps(msg).encode() + b"\r\n")
        reply = self.read()
        while "event" in reply:
            reply = self.read()
        self.record.append(msg)
        self.record.append(reply)
        require(reply.get("id") == token and "return" in reply, f"query-gic-capabilities: {reply}")
        return reply["return"]

    @staticmethod
    def _verify(r: dict, paused: bool):
        replies = {}
        for i in range(len(r["qmp"]) - 1):
            if "execute" in r["qmp"][i] and "return" in r["qmp"][i + 1]:
                replies[r["qmp"][i]["execute"]] = r["qmp"][i + 1]["return"]
        kvm = replies.get("query-kvm", {})
        want_kvm = r["mode"] == "kvm"
        require(kvm.get("present") is True, f"kvm present: {kvm}")
        require(kvm.get("enabled") is want_kvm, f"kvm enabled: {kvm} want={want_kvm}")
        st = replies.get("query-status", {})
        want_st = "prelaunch" if paused else "running"
        require(st.get("status") == want_st, f"status: {st} want={want_st}")


def run_wfi_boot(
    m: dict, m_sha: str, label: str, mode: str, gic_ver: int, out_dir: Path, *,
    batch_id: str, discard_media: bool = True,
) -> dict:
    t_case0 = time.monotonic()
    d = fresh(out_dir)
    token = secrets.token_hex(16)
    argv = wfi_qemu_argv(m, mode, gic_ver, token)
    hz = os.sysconf(os.sysconf_names["SC_CLK_TCK"])

    # Copy read-only media into isolated boot dir
    copies = {}
    for dst_name, info in (
        ("QEMU_EFI.fd", m["zcore"]["firmware"]),
        ("esp.img", m["zcore"]["esp_wfi"]),
        ("rootfs.sfs", m["zcore"]["wfi_rootfs"]),
    ):
        dst = d / dst_name
        shutil.copyfile(info["path"], dst)
        dst.chmod(0o400)
        require(sha(dst) == info["sha256"], f"copy {dst_name}")
        copies[dst_name] = dst.stat().st_ino

    rec = dict(
        plan="PLAN-161",
        kind="wfi",
        label=label,
        mode=mode,
        gic_ver=gic_ver,
        batch_id=batch_id,
        manifest=m_sha,
        token=token,
        argv=argv,
        exe_sha=sha(Path(argv[0])),
        copies=copies,
        clk_tck=hz,
        qmp=[],
    )

    qenv = ab.env(TOOLS)
    t_start = time.monotonic()
    proc = sp.Popen(
        argv, cwd=d, env=qenv,
        stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE,
    )
    rec["pid"] = proc.pid
    qmp_sock = None
    try:
        hs_deadline = time.monotonic() + LIMITS["qmp"]
        qmp_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connect(qmp_sock, d / "qmp.sock", proc, hs_deadline)
        cred = qmp_sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        import struct
        rec["peer"] = list(struct.unpack("3i", cred))
        mon = WfiMonitor(qmp_sock, hs_deadline, rec["qmp"])
        mon.start(rec)
        # Close QMP immediately after cont so ZERO external QMP stimulation is possible!
        qmp_sock.close()
        qmp_sock = None
        t_run0 = time.monotonic()
        rec["handshake"] = round(t_run0 - t_start, 3)

        guest_lim = LIMITS["wfi_kvm"] if mode == "kvm" else LIMITS["wfi_tcg"]
        deadline = t_run0 + guest_lim
        sel = selectors.DefaultSelector()
        sel.register(proc.stdout, selectors.EVENT_READ)
        raw_chunks = []
        pending = b""
        ticks0 = t_begin = ticks1 = t_done = None
        terminated = False

        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                terminated = True
                proc.kill()
                break
            evs = sel.select(timeout=min(0.1, rem))
            if evs:
                chunk = os.read(proc.stdout.fileno(), 4096)
                if not chunk:
                    break
                raw_chunks.append(chunk)
                pending += chunk
                while b"\n" in pending:
                    lb, pending = pending.split(b"\n", 1)
                    line = lb.decode("utf-8", "replace")
                    if "OS161_WFI_BEGIN" in line and ticks0 is None:
                        ticks0 = read_proc_cpu_ticks(proc.pid)
                        t_begin = time.monotonic()
                    elif "OS161_WFI_DONE" in line and ticks1 is None:
                        ticks1 = read_proc_cpu_ticks(proc.pid)
                        t_done = time.monotonic()
            elif proc.poll() is not None:
                # Drain remaining buffered stdout
                while True:
                    chunk = os.read(proc.stdout.fileno(), 4096)
                    if not chunk:
                        break
                    raw_chunks.append(chunk)
                break
        sel.close()
        t_clean0 = time.monotonic()
        proc.wait(timeout=LIMITS["cleanup"])
        stderr_bytes = proc.stderr.read()
        t_clean1 = time.monotonic()
    finally:
        if qmp_sock is not None:
            qmp_sock.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)

    raw_bytes = b"".join(raw_chunks)
    user_bytes, kern_bytes = ab.split_uart(raw_bytes)
    (d / "serial.raw").write_bytes(raw_bytes)
    (d / "serial.log").write_bytes(user_bytes)
    (d / "kernel.log").write_bytes(kern_bytes)
    (d / "qemu.log").write_bytes(stderr_bytes)

    if discard_media:
        for fn in ("QEMU_EFI.fd", "esp.img", "rootfs.sfs", "qmp.sock"):
            p = d / fn
            if p.exists():
                p.unlink()

    t_case1 = time.monotonic()
    rec["returncode"] = proc.returncode
    rec["terminated"] = terminated
    rec["guest"] = round(t_clean0 - t_run0, 3)
    rec["cleanup"] = round(t_clean1 - t_clean0, 3)
    rec["total_seconds"] = round(t_case1 - t_case0, 3)
    rec["logs"] = {
        fn: sha(d / fn)
        for fn in ("serial.raw", "serial.log", "kernel.log", "qemu.log")
    }

    require(not terminated and proc.returncode == 0, f"{label}: failed rc={proc.returncode} term={terminated}")
    require(ticks0 is not None and ticks1 is not None and t_begin is not None and t_done is not None,
            f"{label}: missing OS161_WFI_BEGIN/DONE CPU sample")
    wall_s = round(t_done - t_begin, 4)
    cpu_s, duty_pct = compute_duty_pct(ticks0, ticks1, wall_s, hz)
    rec["idle_sample"] = dict(
        ticks0=ticks0,
        ticks1=ticks1,
        wall_seconds=wall_s,
        host_cpu_seconds=cpu_s,
        duty_pct=duty_pct,
    )

    user_txt = user_bytes.decode("utf-8", "replace")
    kern_txt = kern_bytes.decode("utf-8", "replace")
    mg = GIC_RE.search(kern_txt)
    ms = SUMMARY_RE.search(kern_txt)
    md = DONE_RE.search(user_txt)
    mb = BEGIN_RE.search(user_txt)
    ticks = TICK_RE.findall(user_txt)
    require(mg is not None and ms is not None and md is not None and mb is not None,
            f"{label}: missing telemetry lines")
    want_drv = f"gicv{gic_ver}"
    require(mg.group(2) == want_drv and int(mg.group(3)) == 27, f"{label}: GIC mismatch {mg.groups()}")
    require(ms.group(1) == want_drv, f"{label}: summary GIC mismatch {ms.groups()}")
    rec["telemetry"] = dict(
        gic_rev=int(mg.group(1)),
        gic_driver=mg.group(2),
        timer_irq=int(mg.group(3)),
        timer_irqs=int(ms.group(2)),
        uart_irqs=int(ms.group(3)),
        wfi_calls=int(ms.group(4)),
        rounds=int(md.group(1)),
        tick_lines=len(ticks),
        elapsed_ms=float(md.group(2)),
        min_ms=float(md.group(3)),
        max_ms=float(md.group(4)),
        ok=int(md.group(5)),
    )

    # Enforce strict budgets inline
    lim_total = LIMITS["wfi_kvm"] if mode == "kvm" else LIMITS["wfi_tcg"]
    lim_duty = LIMITS["max_kvm_duty_pct"] if mode == "kvm" else LIMITS["max_tcg_duty_pct"]
    require(rec["total_seconds"] <= lim_total, f"{label}: total {rec['total_seconds']}s > {lim_total}s")
    require(duty_pct <= lim_duty, f"{label}: idle CPU duty {duty_pct}% > {lim_duty}%")
    require(rec["telemetry"]["ok"] == 1 and rec["telemetry"]["rounds"] == LIMITS["wfi_rounds"], f"{label}: rounds/ok")
    require(rec["telemetry"]["tick_lines"] == LIMITS["wfi_rounds"], f"{label}: tick_lines")
    require(rec["telemetry"]["timer_irqs"] >= LIMITS["min_timer_irqs"], f"{label}: low timer_irqs")
    require(rec["telemetry"]["wfi_calls"] >= LIMITS["min_wfi_calls"], f"{label}: low wfi_calls")

    write(d / "record.json", rec)
    print(
        f"wfi/{label}: total={rec['total_seconds']:.3f}s idle={wall_s:.3f}s "
        f"cpu={cpu_s:.3f}s duty={duty_pct:.1f}% driver={want_drv} "
        f"timer_irqs={rec['telemetry']['timer_irqs']} wfi_calls={rec['telemetry']['wfi_calls']}",
        flush=True,
    )
    return rec


def run_rq_regression(m161: dict, rq_dir: Path, *, batch_id: str) -> dict:
    """Run full PLAN-160 23-boot suite using PLAN-161's frozen GICv3+WFI esp-rq.img."""
    require(sha(plain(P160_MANIFEST)) == P160_MANIFEST_SHA, "PLAN-160 manifest digest")
    m160 = p160.load(P160_MANIFEST)
    m160_sha = P160_MANIFEST_SHA
    # Swap ONLY the kernel ESP to PLAN-161's frozen real-WFI GICv3 ESP!
    m160["zcore"]["esp"] = m161["zcore"]["esp_rq"]
    m160["zcore"]["firmware"] = m161["zcore"]["firmware"]
    m160["zcore"]["rootfs"] = m161["zcore"]["rq_rootfs"]

    orig_argv = run160.qemu_argv
    orig_fresh = run160.fresh

    def gic3_argv(manifest, mode, token, tools=TOOLS):
        argv = orig_argv(manifest, mode, token, tools)
        if mode == "kvm":
            idx = argv.index("virt,gic-version=2,kernel-irqchip=off")
            argv[idx] = "virt,gic-version=3"
        elif mode == "tcg":
            idx = argv.index("virt,gic-version=2")
            argv[idx] = "virt,gic-version=3"
        return argv

    run160.qemu_argv = gic3_argv
    run160.fresh = fresh
    prev_check = sys.modules.get("check")
    sys.modules["check"] = chk160
    try:
        out = fresh(rq_dir)
        t0 = time.monotonic()
        suite_id = secrets.token_hex(16)
        r_aunix = run160.boot(
            m160, fresh(out / "aunix"), "aunix", "aunix", "linux", m160_sha,
            batch_id=suite_id,
        )
        print("rq/aunix", round(r_aunix["guest"], 3), "s total", round(r_aunix["total"], 3), "s", flush=True)
        tcg_res = {}
        for tc in TCG_CASES:
            rt = run160.boot(
                m160, fresh(out / f"tcg-{tc}"), f"tcg-{tc}", "tcg", tc, m160_sha,
                discard_media=True, batch_id=suite_id,
            )
            tcg_res[tc] = rt["total"]
            print(f"rq/tcg-{tc}", round(rt["guest"], 3), "s total", round(rt["total"], 3), "s", flush=True)
        rounds = {}
        round_totals = {}
        for rname in ("round1", "round2"):
            rdir = fresh(out / rname)
            rbid = secrets.token_hex(16)
            rcases = {}
            for c in KVM_CASES:
                rcases[c] = run160.run_kvm_case(
                    m160, m160_sha, c, rdir / c, batch_id=rbid, discard_media=True,
                )
            write(rdir / "round.json", dict(
                plan=160, batch_id=rbid, suite_id=suite_id, manifest=m160_sha, cases=rcases,
            ))
            rounds[rname] = rbid
            round_totals[rname] = {c: d["case_total"] for c, d in rcases.items()}
        rq_suite = dict(
            plan=160,
            kernel_plan="PLAN-161",
            kernel_os_sha256=m161["zcore"]["os_sha256"],
            gic_version=3,
            suite_id=suite_id,
            parent_batch_id=batch_id,
            manifest=m160_sha,
            aunix_pid=r_aunix["pid"],
            aunix_guest=r_aunix["guest"],
            aunix_total=r_aunix["total"],
            tcg=tcg_res,
            rounds=rounds,
            round_totals=round_totals,
            total_seconds=round(time.monotonic() - t0, 3),
        )
        write(out / "suite.json", rq_suite)
        return rq_suite
    finally:
        if prev_check is None:
            sys.modules.pop("check", None)
        else:
            sys.modules["check"] = prev_check
        run160.qemu_argv = orig_argv
        run160.fresh = orig_fresh


def host_gate_snapshot() -> dict:
    load1, load5, load15 = os.getloadavg()
    return dict(
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        loadavg=[round(load1, 2), round(load5, 2), round(load15, 2)],
        nproc=os.cpu_count(),
    )


def main():
    ap = argparse.ArgumentParser(description="PLAN-161 build-free WFI & PLAN-160 RQ regression runner")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--wfi-only", action="store_true", help="run only the 5-boot WFI matrix")
    args = ap.parse_args()

    scope()
    m_path = plain(args.manifest)
    m_sha = sha(m_path)
    m = load(m_path)
    k161.verify(m["zcore"])

    out = fresh(args.out)
    batch_id = secrets.token_hex(8)
    t0 = time.monotonic()
    gate_before = host_gate_snapshot()

    wfi_dir = fresh(out / "wfi")
    wfi_results = {}
    for label, mode, gic_ver in (
        ("gic3-kvm-1", "kvm", 3),
        ("gic3-kvm-2", "kvm", 3),
        ("gic3-kvm-3", "kvm", 3),
        ("gic3-tcg", "tcg", 3),
        ("gic2-tcg", "tcg", 2),
    ):
        rec = run_wfi_boot(m, m_sha, label, mode, gic_ver, wfi_dir / label, batch_id=batch_id)
        wfi_results[label] = dict(
            mode=mode,
            gic_ver=gic_ver,
            total_seconds=rec["total_seconds"],
            idle_wall_seconds=rec["idle_sample"]["wall_seconds"],
            host_cpu_seconds=rec["idle_sample"]["host_cpu_seconds"],
            duty_pct=rec["idle_sample"]["duty_pct"],
            timer_irqs=rec["telemetry"]["timer_irqs"],
            wfi_calls=rec["telemetry"]["wfi_calls"],
            elapsed_ms=rec["telemetry"]["elapsed_ms"],
        )

    rq_summary = None
    if not args.wfi_only:
        rq_summary = run_rq_regression(m, out / "rq", batch_id=batch_id)

    suite = dict(
        plan="PLAN-161",
        batch_id=batch_id,
        manifest=m_sha,
        os_sha256=m["zcore"]["os_sha256"],
        gate_before=gate_before,
        gate_after=host_gate_snapshot(),
        wfi=wfi_results,
        rq=rq_summary,
        total_seconds=round(time.monotonic() - t0, 3),
    )
    write(out / "suite.json", suite)
    print(f"PLAN-161 suite complete at {out} in {suite['total_seconds']:.3f}s")


if __name__ == "__main__":
    main()
