"""PLAN-161 offline build-free verifier for manifest, WFI matrix, and PLAN-160 23-boot RQ regression."""
import argparse
import importlib.util as _ilu
from pathlib import Path
import re
import sys
import time

from profile161 import (
    HERE, KVM_CASES, LIMITS, P, P160_MANIFEST, P160_MANIFEST_SHA, RQ, TCG_CASES,
    WFI_CASES, ab, load, p160, plain, read, require, scope, sha, source,
)
import kernel as k161


def _load_rq_check():
    prev_k = sys.modules.get("kernel")
    sys.modules["kernel"] = k161.k160
    try:
        sc = _ilu.spec_from_file_location("chk160", RQ / "check.py")
        mod = _ilu.module_from_spec(sc)
        sc.loader.exec_module(mod)
        return mod
    finally:
        if prev_k is None:
            sys.modules.pop("kernel", None)
        else:
            sys.modules["kernel"] = prev_k


chk160 = _load_rq_check()

GIC_RE = re.compile(r"OS161_GIC rev=(\d+) driver=(gicv[23]) timer_irq=(\d+)")
BEGIN_RE = re.compile(r"OS161_WFI_BEGIN rounds=(\d+) step_ms=(\d+)")
TICK_RE = re.compile(r"OS161_WFI_TICK round=(\d+) dt_ms=([0-9.]+) total_ms=([0-9.]+)")
DONE_RE = re.compile(
    r"OS161_WFI_DONE rounds=(\d+) elapsed_ms=([0-9.]+) min_ms=([0-9.]+) max_ms=([0-9.]+) ok=([01])"
)
SUMMARY_RE = re.compile(
    r"OS161_IRQ_SUMMARY gic=(gicv[23]) timer_irqs=(\d+) uart_irqs=(\d+) wfi_calls=(\d+)"
)


def check_manifest(m: dict):
    require(m.get("plan") == "PLAN-161", "plan id")
    require(m.get("source") == source(), "guest source digest mismatch")
    require(
        m.get("p160_manifest", {}).get("sha256") == P160_MANIFEST_SHA,
        "frozen PLAN-160 manifest digest",
    )
    k161.verify(m["zcore"])


def check_wfi_qmp(r: dict):
    qmp = r.get("qmp", [])
    require(len(qmp) >= 10, f"{r['label']}: incomplete QMP transcript")
    replies = {}
    for i in range(len(qmp)):
        entry = qmp[i]
        cmd = entry.get("execute")
        if cmd is not None:
            # Strictly forbid any external stimulus or HMP info registers!
            require(
                cmd not in ("human-monitor-command", "stop", "system_wakeup", "inject-nmi"),
                f"{r['label']}: forbidden QMP stimulus {cmd}",
            )
            if i + 1 < len(qmp) and "return" in qmp[i + 1]:
                replies[cmd] = qmp[i + 1]["return"]
    kvm = replies.get("query-kvm", {})
    want_kvm = r["mode"] == "kvm"
    require(kvm.get("present") is True, f"{r['label']}: kvm.present != true")
    require(kvm.get("enabled") is want_kvm, f"{r['label']}: kvm.enabled mismatch")
    require(replies.get("query-status", {}).get("status") == "running", f"{r['label']}: not running")
    if want_kvm:
        caps = replies.get("query-gic-capabilities", [])
        has_kv3 = any(c.get("version") == 3 and c.get("kernel") is True for c in caps)
        require(has_kv3, f"{r['label']}: missing in-kernel GICv3 capability")
    require(r.get("exe_sha") == ab.QEMU_SHA, f"{r['label']}: QEMU sha256")
    require(r.get("peer", [None])[0] == r.get("pid"), f"{r['label']}: QMP peer pid")
    require(r.get("returncode") == 0 and not r.get("terminated"), f"{r['label']}: unclean exit")


def check_wfi_boot(d: Path, m_sha: str, label: str, mode: str, gic_ver: int, batch_id: str) -> dict:
    r = read(d / "record.json")
    require(r.get("plan") == "PLAN-161" and r.get("kind") == "wfi", f"{label}: kind/plan")
    require(r.get("label") == label and r.get("mode") == mode and r.get("gic_ver") == gic_ver, f"{label}: identity")
    require(r.get("manifest") == m_sha and r.get("batch_id") == batch_id, f"{label}: manifest/batch")
    check_wfi_qmp(r)

    argv = r.get("argv", [])
    want_mach = f"virt,gic-version={gic_ver}"
    require(want_mach in argv, f"{label}: missing machine {want_mach} in argv")
    require("kernel-irqchip=off" not in " ".join(argv), f"{label}: unexpected kernel-irqchip=off")

    for fn in ("QEMU_EFI.fd", "esp.img", "rootfs.sfs", "qmp.sock"):
        require(not (d / fn).exists(), f"{label}: media not cleaned: {fn}")
    for fn, digest in r["logs"].items():
        require(sha(d / fn) == digest, f"{label}: log digest {fn}")

    raw = (d / "serial.raw").read_bytes()
    user_b, kern_b = ab.split_uart(raw)
    require(user_b == (d / "serial.log").read_bytes(), f"{label}: serial split")
    require(kern_b == (d / "kernel.log").read_bytes(), f"{label}: kernel split")
    user_txt = user_b.decode("utf-8", "replace")
    kern_txt = kern_b.decode("utf-8", "replace")

    mg = GIC_RE.search(kern_txt)
    ms = SUMMARY_RE.search(kern_txt)
    mb = BEGIN_RE.search(user_txt)
    md = DONE_RE.search(user_txt)
    ticks = TICK_RE.findall(user_txt)
    require(mg and ms and mb and md, f"{label}: missing WFI/GIC markers")

    want_drv = f"gicv{gic_ver}"
    require(mg.group(2) == want_drv and int(mg.group(3)) == 27, f"{label}: GIC log {mg.groups()}")
    require(ms.group(1) == want_drv, f"{label}: summary GIC {ms.groups()}")
    timer_irqs = int(ms.group(2))
    wfi_calls = int(ms.group(4))
    require(timer_irqs >= LIMITS["min_timer_irqs"], f"{label}: timer_irqs {timer_irqs} < {LIMITS['min_timer_irqs']}")
    require(wfi_calls >= LIMITS["min_wfi_calls"], f"{label}: wfi_calls {wfi_calls} < {LIMITS['min_wfi_calls']}")

    require(int(mb.group(1)) == LIMITS["wfi_rounds"] and int(mb.group(2)) == LIMITS["wfi_step_ms"], f"{label}: begin params")
    rounds_seen = [int(t[0]) for t in ticks]
    require(rounds_seen == list(range(1, LIMITS["wfi_rounds"] + 1)), f"{label}: tick rounds {len(rounds_seen)}")
    for rnum, dt_s, _ in ticks:
        require(float(dt_s) >= LIMITS["min_step_ms"], f"{label}: round {rnum} too short ({dt_s}ms)")

    rounds_done = int(md.group(1))
    elapsed_ms = float(md.group(2))
    min_ms = float(md.group(3))
    ok_flag = int(md.group(5))
    require(
        rounds_done == LIMITS["wfi_rounds"]
        and elapsed_ms >= LIMITS["min_elapsed_ms"]
        and min_ms >= LIMITS["min_step_ms"]
        and ok_flag == 1,
        f"{label}: done assertion failed ({md.groups()})",
    )

    # Check timings & CPU duty cycle
    lim_total = LIMITS["wfi_kvm"] if mode == "kvm" else LIMITS["wfi_tcg"]
    lim_duty = LIMITS["max_kvm_duty_pct"] if mode == "kvm" else LIMITS["max_tcg_duty_pct"]
    require(0 < r["handshake"] <= LIMITS["qmp"], f"{label}: handshake > {LIMITS['qmp']}")
    require(0 < r["guest"] <= lim_total, f"{label}: guest > {lim_total}")
    require(0 <= r["cleanup"] <= LIMITS["cleanup"], f"{label}: cleanup > {LIMITS['cleanup']}")
    require(0 < r["total_seconds"] <= lim_total, f"{label}: total {r['total_seconds']} > {lim_total}")

    idle = r["idle_sample"]
    hz = r["clk_tck"]
    cpu_recalc = round((idle["ticks1"] - idle["ticks0"]) / float(hz), 4)
    duty_recalc = round(cpu_recalc / idle["wall_seconds"] * 100.0, 2)
    require(
        idle["wall_seconds"] >= 0.90
        and abs(cpu_recalc - idle["host_cpu_seconds"]) <= 0.002
        and abs(duty_recalc - idle["duty_pct"]) <= 0.2,
        f"{label}: idle CPU sample mismatch",
    )
    require(idle["duty_pct"] <= lim_duty, f"{label}: idle CPU duty {idle['duty_pct']}% > {lim_duty}%")
    return r


def check_rq_gicv3_wfi_invariants(rq_dir: Path):
    """Verify every zCore boot in the PLAN-160 RQ regression ran on GICv3 + real WFI."""
    zcore_dirs = [rq_dir / f"tcg-{c}" for c in TCG_CASES]
    for rname in ("round1", "round2"):
        for c in KVM_CASES:
            cdir = rq_dir / rname / c
            if c == "ipc":
                zcore_dirs.extend([cdir / "ipc", cdir / "rights"])
            else:
                zcore_dirs.append(cdir)
    require(len(zcore_dirs) == 22, f"expected 22 zCore boots in RQ regression, got {len(zcore_dirs)}")

    for bdir in zcore_dirs:
        rec = read(bdir / "record.json")
        argv = rec.get("argv", [])
        require("virt,gic-version=3" in argv, f"{bdir.name}: missing virt,gic-version=3")
        require("kernel-irqchip=off" not in " ".join(argv), f"{bdir.name}: forbidden kernel-irqchip=off")
        for entry in rec.get("qmp", []):
            require(entry.get("execute") != "human-monitor-command", f"{bdir.name}: forbidden HMP stimulus")
        ktxt = (bdir / "kernel.log").read_text("utf-8", "replace")
        mg = GIC_RE.search(ktxt)
        ms = SUMMARY_RE.search(ktxt)
        require(mg is not None and mg.group(2) == "gicv3" and int(mg.group(3)) == 27,
                f"{bdir.name}: missing OS161_GIC gicv3")
        require(ms is not None and ms.group(1) == "gicv3", f"{bdir.name}: missing OS161_IRQ_SUMMARY")
        require(int(ms.group(2)) > 0 and int(ms.group(4)) > 0,
                f"{bdir.name}: zero timer_irqs or wfi_calls ({ms.groups()})")


def check_suite(suite_dir: Path, manifest_path: Path, *, wfi_only: bool = False):
    t0 = time.monotonic()
    scope()
    m_path = plain(manifest_path)
    m_sha = sha(m_path)
    m = load(m_path)
    check_manifest(m)

    s = read(suite_dir / "suite.json")
    require(s.get("plan") == "PLAN-161" and s.get("manifest") == m_sha, "suite plan/manifest")
    require(s.get("os_sha256") == m["zcore"]["os_sha256"], "suite os_sha256")
    batch_id = s["batch_id"]

    wfi_recs = {}
    for label, mode, gic_ver in WFI_CASES:
        wfi_recs[label] = check_wfi_boot(
            suite_dir / "wfi" / label, m_sha, label, mode, gic_ver, batch_id
        )

    rq_info = None
    if not wfi_only:
        rq_dir = suite_dir / "rq"
        require(rq_dir.is_dir(), "missing rq regression dir")
        # Run full PLAN-160 offline verifier on rq/ (pixel equality, auto-RQHost <= 5000ms, KVM <= 10.0s, 23 distinct boots)
        chk160.check_suite(P160_MANIFEST, rq_dir)
        # Plus PLAN-161 GICv3 + real WFI invariants across all 22 zCore boots!
        check_rq_gicv3_wfi_invariants(rq_dir)
        rq_info = read(rq_dir / "suite.json")
        require(rq_info.get("kernel_os_sha256") == m["zcore"]["os_sha256"], "rq kernel os_sha256")

    dt = time.monotonic() - t0
    print(f"PLAN-161 check PASS ({suite_dir}) in {dt:.3f}s")
    return dict(wfi=wfi_recs, rq=rq_info, elapsed=dt)


def main():
    ap = argparse.ArgumentParser(description="PLAN-161 build-free offline verifier")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--suite", required=True, type=Path)
    ap.add_argument("--wfi-only", action="store_true")
    args = ap.parse_args()
    check_suite(args.suite, args.manifest, wfi_only=args.wfi_only)


if __name__ == "__main__":
    main()
