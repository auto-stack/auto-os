"""PLAN-161 offline build-free isolated mutation negative controls (12 controls, <= 10.000 s)."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from profile161 import P, P160_MANIFEST, P160_MANIFEST_SHA, ab, load, p160, plain, read, require, scope, sha
import check as c161


def _put(path: Path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n")


def _rewrite_wfi_serial(bdir: Path, old: bytes, new: bytes):
    raw = (bdir / "serial.raw").read_bytes()
    require(old in raw, f"pattern {old!r} not in serial.raw")
    raw2 = raw.replace(old, new, 1)
    (bdir / "serial.raw").write_bytes(raw2)
    u, k = ab.split_uart(raw2)
    (bdir / "serial.log").write_bytes(u)
    (bdir / "kernel.log").write_bytes(k)
    rec = read(bdir / "record.json")
    for fn in ("serial.raw", "serial.log", "kernel.log"):
        rec["logs"][fn] = sha(bdir / fn)
    _put(bdir / "record.json", rec)


def run_controls(suite_dir: Path, manifest_path: Path) -> list[dict]:
    scope()
    t0 = time.monotonic()
    m_path = plain(manifest_path)
    m_sha = sha(m_path)
    # 0. Confirm clean baseline passes full verification
    c161.check_suite(suite_dir, m_path)
    suite_meta = read(suite_dir / "suite.json")
    batch_id = suite_meta["batch_id"]
    m160 = p160.load(P160_MANIFEST)

    def expect_reject(name: str, fn, expect_sub: str = ""):
        try:
            fn()
        except Exception as exc:
            msg = str(exc)
            if expect_sub:
                require(expect_sub in msg, f"{name}: unexpected error {msg!r} (want {expect_sub!r})")
            return dict(control=name, rejected=True, error=msg)
        raise AssertionError(f"negative control {name} was NOT rejected!")

    def mutate_wfi_boot(name: str, label: str, mode: str, gic_ver: int, mutator, expect_sub: str):
        def _run():
            with TemporaryDirectory(dir=P / "tmp") as tmp:
                bdir = Path(tmp) / label
                shutil.copytree(suite_dir / "wfi" / label, bdir)
                mutator(bdir)
                c161.check_wfi_boot(bdir, m_sha, label, mode, gic_ver, batch_id)
        return expect_reject(name, _run, expect_sub)

    results = []

    # 1. Disassembly stripped of real wfi instruction (simulated spin_loop fallback)
    def m_disasm_no_wfi():
        m = load(m_path)
        m["zcore"]["disasm"]["wfi_addrs"] = []
        c161.check_manifest(m)

    results.append(expect_reject("disasm_no_wfi", m_disasm_no_wfi, "WFI static disassembly"))

    # 2. High idle CPU duty cycle (spin_loop ~83% > 35%)
    def m_high_duty(b):
        rec = read(b / "record.json")
        hz = rec["clk_tck"]
        idle = rec["idle_sample"]
        idle["ticks1"] = idle["ticks0"] + int(round(idle["wall_seconds"] * hz * 0.83))
        idle["host_cpu_seconds"] = round((idle["ticks1"] - idle["ticks0"]) / hz, 4)
        idle["duty_pct"] = round(idle["host_cpu_seconds"] / idle["wall_seconds"] * 100.0, 2)
        _put(b / "record.json", rec)

    results.append(mutate_wfi_boot("spin_duty_high", "gic3-kvm-1", "kvm", 3, m_high_duty, "idle CPU duty"))

    # 3. Forbidden QMP human-monitor-command (info registers stimulus)
    def m_qmp_stimulus(b):
        rec = read(b / "record.json")
        rec["qmp"].append({"execute": "human-monitor-command", "arguments": {"command-line": "info registers"}})
        rec["qmp"].append({"return": "PC=ffff0000402b3840"})
        _put(b / "record.json", rec)

    results.append(mutate_wfi_boot("qmp_info_registers", "gic3-kvm-1", "kvm", 3, m_qmp_stimulus, "forbidden QMP stimulus"))

    # 4. Zero wfi_calls in OS161_IRQ_SUMMARY
    def m_zero_wfi(b):
        rec = read(b / "record.json")
        wc = rec["telemetry"]["wfi_calls"]
        _rewrite_wfi_serial(b, f"wfi_calls={wc}".encode(), b"wfi_calls=0")

    results.append(mutate_wfi_boot("zero_wfi_calls", "gic3-kvm-2", "kvm", 3, m_zero_wfi, "wfi_calls"))

    # 5. Zero timer_irqs in OS161_IRQ_SUMMARY
    def m_zero_timer(b):
        rec = read(b / "record.json")
        ti = rec["telemetry"]["timer_irqs"]
        _rewrite_wfi_serial(b, f"timer_irqs={ti}".encode(), b"timer_irqs=0")

    results.append(mutate_wfi_boot("zero_timer_irqs", "gic3-kvm-2", "kvm", 3, m_zero_timer, "timer_irqs"))

    # 6. Missing round 20 tick (short sleep loop)
    def m_short_rounds(b):
        _rewrite_wfi_serial(b, b"OS161_WFI_TICK round=20", b"OS161_WFI_SKIP round=20")

    results.append(mutate_wfi_boot("missing_round_20", "gic3-kvm-3", "kvm", 3, m_short_rounds, "tick rounds"))

    # 7. Forged short elapsed_ms in OS161_WFI_DONE
    def m_short_elapsed(b):
        rec = read(b / "record.json")
        em = f"{rec['telemetry']['elapsed_ms']:.3f}"
        _rewrite_wfi_serial(b, f"elapsed_ms={em}".encode(), b"elapsed_ms=200.000")

    results.append(mutate_wfi_boot("short_elapsed_ms", "gic3-kvm-3", "kvm", 3, m_short_elapsed, "done assertion"))

    # 8. Wrong GIC auto-detect driver on gic2-tcg (claims gicv3 instead of gicv2)
    def m_wrong_gic(b):
        _rewrite_wfi_serial(b, b"gicv2", b"gicv3")

    results.append(mutate_wfi_boot("wrong_gic_driver", "gic2-tcg", "tcg", 2, m_wrong_gic, "GIC log"))

    # 9. KVM WFI cold boot exceeds 10.000 s budget
    def m_wfi_over_10s(b):
        rec = read(b / "record.json")
        rec["total_seconds"] = 10.5
        _put(b / "record.json", rec)

    results.append(mutate_wfi_boot("wfi_kvm_over_10s", "gic3-kvm-1", "kvm", 3, m_wfi_over_10s, "total 10.5"))

    # 10. KVM boot secretly ran TCG (query-kvm enabled=false)
    def m_fake_kvm(b):
        rec = read(b / "record.json")
        for i, e in enumerate(rec["qmp"]):
            if e.get("execute") == "query-kvm":
                rec["qmp"][i + 1]["return"]["enabled"] = False
        _put(b / "record.json", rec)

    results.append(mutate_wfi_boot("wfi_fake_kvm", "gic3-kvm-1", "kvm", 3, m_fake_kvm, "kvm.enabled mismatch"))

    # 11. PLAN-160 RQ regression case exceeds 10.000 s budget
    def m_rq_over_10s():
        with TemporaryDirectory(dir=P / "tmp") as tmp:
            cdir = Path(tmp) / "rq"
            shutil.copytree(suite_dir / "rq/round1/rq", cdir)
            cs = cdir / "case_summary.json"
            d = read(cs)
            d["case_total"] = 10.5
            _put(cs, d)
            c161.chk160.check_kvm_case(m160, P160_MANIFEST_SHA, "rq", cdir)

    results.append(expect_reject("rq_case_over_10s", m_rq_over_10s, "10.0"))

    # 12. PLAN-160 RQ regression ran with kernel-irqchip=off instead of in-kernel GICv3
    def m_rq_irqchip_off():
        with TemporaryDirectory(dir=P / "tmp") as tmp:
            rq_copy = Path(tmp) / "rq"
            shutil.copytree(suite_dir / "rq", rq_copy)
            b = rq_copy / "round1/rq"
            rec = read(b / "record.json")
            idx = rec["argv"].index("virt,gic-version=3")
            rec["argv"][idx] = "virt,gic-version=2,kernel-irqchip=off"
            _put(b / "record.json", rec)
            c161.check_rq_gicv3_wfi_invariants(rq_copy)

    results.append(expect_reject("rq_irqchip_off", m_rq_irqchip_off, "virt,gic-version=3"))

    dt = time.monotonic() - t0
    require(dt <= 10.0, f"controls exceeded 10.000 s: {dt:.3f}s")
    print(f"PLAN-161 controls PASS: {len(results)}/{len(results)} rejected in {dt:.3f}s")
    return results


def main():
    ap = argparse.ArgumentParser(description="PLAN-161 isolated mutation negative controls")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--suite", required=True, type=Path)
    args = ap.parse_args()
    run_controls(args.suite, args.manifest)


if __name__ == "__main__":
    main()
