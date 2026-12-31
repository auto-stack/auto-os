"""PLAN-162 offline build-free isolated mutation negative controls (12 controls, <= 10.000 s)."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from PIL import Image

from profile162 import P, ab, load, plain, read, require, scope, sha
import check as c162


def _put(path: Path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def _rewrite_serial(bdir: Path, old: bytes, new: bytes):
    raw = (bdir / "serial.raw").read_bytes().replace(b"\x03\x02", b"")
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
    m = load(m_path)
    init_sha = m["zcore"]["data_init"]["sha256"]

    # 0. Confirm clean baseline passes
    c162.check_suite(suite_dir, m_path)
    batch_id = read(suite_dir / "suite.json")["batch_id"]

    def expect_reject(name: str, fn, expect_sub: str = ""):
        try:
            fn()
        except Exception as exc:
            msg = str(exc)
            if expect_sub:
                require(expect_sub in msg, f"{name}: got {msg!r}, want {expect_sub!r}")
            return dict(control=name, rejected=True, error=msg)
        raise AssertionError(f"negative control {name} was NOT rejected!")

    def mutate_pair(name: str, pair_name: str, mode: str, mutator, expect_sub: str):
        def _run():
            with TemporaryDirectory(dir=P / "tmp") as tmp:
                pdir = Path(tmp) / pair_name
                shutil.copytree(suite_dir / pair_name, pdir)
                mutator(pdir)
                c162.check_pair(pdir, m_sha, pair_name, mode, batch_id, init_sha)
        return expect_reject(name, _run, expect_sub)

    results = []

    # 1. Static disassembly missing real wfi instruction
    def m_no_wfi():
        mm = load(m_path)
        mm["zcore"]["disasm"]["wfi_addrs"] = []
        c162.check_manifest(mm)

    results.append(expect_reject("disasm_no_wfi", m_no_wfi, "WFI static disassembly"))

    # 2. data.sfs unchanged after boot1 (fake in-memory RamFS persistence)
    def m_unchanged_data(pdir):
        p = read(pdir / "pair.json")
        p["data_after_boot1_sha"] = p["data_init_sha"]
        _put(pdir / "pair.json", p)

    results.append(mutate_pair("data_sfs_unchanged", "round1", "kvm", m_unchanged_data, "unchanged"))

    # 3. Boot2 mounted different data.sfs than Boot1 produced (broken persistence chain)
    def m_broken_chain(pdir):
        rec = read(pdir / "boot2/record.json")
        rec["data_before_sha"] = "0" * 64
        _put(pdir / "boot2/record.json", rec)

    results.append(mutate_pair("broken_data_chain", "round1", "kvm", m_broken_chain, "chain broken"))

    # 4. Zero VirtIO-Blk flushes in OS162_BLK_IO
    def m_zero_flushes(pdir):
        b = pdir / "boot1"
        ktxt = (b / "kernel.log").read_text("utf-8", "replace")
        mb = c162.BLK_IO_RE.search(ktxt)
        require(mb is not None, "blk_io")
        _rewrite_serial(b, f"flushes={mb.group(2)}".encode(), b"flushes=0")

    results.append(mutate_pair("zero_blk_flushes", "round1", "kvm", m_zero_flushes, "zero blk writes or flushes"))

    # 5. Missing OS162_RO_DENY (read-only rootfs protection missing)
    def m_no_ro_deny(pdir):
        _rewrite_serial(pdir / "boot1", b"OS162_RO_DENY ok=1", b"OS162_RO_DENY ok=0")

    results.append(mutate_pair("missing_ro_deny", "round1", "kvm", m_no_ro_deny, "RO deny"))

    # 6. Missing focus switch to NotesPad (Slot 1)
    def m_no_focus(pdir):
        _rewrite_serial(pdir / "boot1", b"OS162_WM focus win=", b"OS162_WM blur  win=")

    results.append(mutate_pair("missing_focus_switch", "round1", "kvm", m_no_focus, "focus switch"))

    # 7. Closing Counter did not clear Slot 0 pixels (left stale Counter image on screen)
    def m_unclosed_counter(pdir):
        b = pdir / "boot1"
        shutil.copyfile(b / "b1_both_interacted.png", b / "b1_counter_closed.png")
        rec = read(b / "record.json")
        for c in rec["captures"]:
            if c["step"] == "b1_counter_closed":
                c["sha256"] = sha(b / "b1_counter_closed.png")
        _put(b / "record.json", rec)

    results.append(mutate_pair("counter_not_cleared", "round1", "kvm", m_unclosed_counter, "rect not cleared"))

    # 8. Boot2 NotesPad pixels do not match Boot1 rev=3 persisted state
    def m_reboot_pixel_drift(pdir):
        b = pdir / "boot2"
        png = b / "b2_reboot_both_open.png"
        with Image.open(png) as img:
            rgb = img.convert("RGB")
            w1 = read(b / "record.json")["windows"]["b2_slot1"]
            for y in range(w1["y"] + 10, w1["y"] + 40):
                for x in range(w1["x"] + 20, w1["x"] + 80):
                    rgb.putpixel((x, y), (255, 0, 0))
            rgb.save(png, format="PNG")
        rec = read(b / "record.json")
        for c in rec["captures"]:
            if c["step"] == "b2_reboot_both_open":
                c["sha256"] = sha(png)
        _put(b / "record.json", rec)

    results.append(mutate_pair("reboot_notes_pixel_drift", "round2", "kvm", m_reboot_pixel_drift, "!= boot1 rev=3"))

    # 9. KVM cold boot exceeds 10.000 s budget
    def m_kvm_over_10s(pdir):
        rec = read(pdir / "boot1/record.json")
        rec["total_seconds"] = 10.4
        _put(pdir / "boot1/record.json", rec)

    results.append(mutate_pair("kvm_boot_over_10s", "round2", "kvm", m_kvm_over_10s, "total 10.4"))

    # 10. Auto-RQHost listen exceeds 5000 ms budget
    def m_rq_slow(pdir):
        b = pdir / "boot1"
        utxt = (b / "serial.log").read_text("utf-8", "replace")
        mr = c162.AUTO_RQ_RE.search(utxt)
        require(mr is not None, "auto_rq")
        _rewrite_serial(b, f"listening after {mr.group(2)}ms".encode(), b"listening after 5001ms")

    results.append(mutate_pair("rq_listen_over_5000ms", "round2", "kvm", m_rq_slow, "5001ms > 5000ms"))

    # 11. Forbidden kernel-irqchip=off regression (reverted to userspace GICv2)
    def m_irqchip_off(pdir):
        rec = read(pdir / "boot1/record.json")
        idx = rec["argv"].index("virt,gic-version=3")
        rec["argv"][idx] = "virt,gic-version=2,kernel-irqchip=off"
        _put(pdir / "boot1/record.json", rec)

    results.append(mutate_pair("forbidden_irqchip_off", "round2", "kvm", m_irqchip_off, "gic-version=3"))

    # 12. WFI regression high idle CPU duty cycle (> 35%)
    def m_wfi_spin():
        with TemporaryDirectory(dir=P / "tmp") as tmp:
            rdir = Path(tmp) / "reg"
            shutil.copytree(suite_dir / "reg", rdir)
            rec = read(rdir / "wfi/record.json")
            hz = rec["clk_tck"]
            idle = rec["idle_sample"]
            idle["ticks1"] = idle["ticks0"] + int(round(idle["wall_seconds"] * hz * 0.85))
            idle["host_cpu_seconds"] = round((idle["ticks1"] - idle["ticks0"]) / hz, 4)
            idle["duty_pct"] = round(idle["host_cpu_seconds"] / idle["wall_seconds"] * 100.0, 2)
            _put(rdir / "wfi/record.json", rec)
            c162.check_regressions(rdir, m_sha, batch_id)

    results.append(expect_reject("wfi_reg_high_duty", m_wfi_spin, "idle CPU duty"))

    dt = time.monotonic() - t0
    require(dt <= 10.0, f"controls exceeded 10.000 s: {dt:.3f}s")
    print(f"PLAN-162 controls PASS: {len(results)}/{len(results)} rejected in {dt:.3f}s")
    return results


def main():
    ap = argparse.ArgumentParser(description="PLAN-162 isolated mutation negative controls")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--suite", required=True, type=Path)
    args = ap.parse_args()
    run_controls(args.suite, args.manifest)


if __name__ == "__main__":
    main()
