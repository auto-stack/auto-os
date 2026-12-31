"""PLAN-162 offline build-free verifier for manifest, Aunix/TCG/KVM multi-app persistence, and regressions."""
import argparse
import hashlib
from pathlib import Path
import re
import time

from PIL import Image

from profile162 import (
    BG_RGB, HEIGHT, LIMITS, P, P160_MANIFEST_SHA, P161_MANIFEST_SHA, ROOT_SHA,
    WIDTH, ab, load, plain, read, require, scope, sha, source,
)
import kernel as k162

GIC_RE = re.compile(r"OS161_GIC rev=(\d+) driver=(gicv[23]) timer_irq=(\d+)")
IRQ_SUM_RE = re.compile(r"OS161_IRQ_SUMMARY gic=(gicv[23]) timer_irqs=(\d+) uart_irqs=(\d+) wfi_calls=(\d+)")
BLK_IO_RE = re.compile(r"OS162_BLK_IO writes=(\d+) flushes=(\d+)")
DATA_SFS_RE = re.compile(r"OS162_DATA_SFS source=virtio-blk index=(\d+) writable=1 mount=/data")
AUTO_RQ_RE = re.compile(
    r"\[auto-os-launch\] rqhost session host absent; spawned \S+ pid=([1-9]\d*) listening after (\d+)ms"
)
ADOPT_SUM_RE = re.compile(r"OS160_ADOPT done direct_rc=(\d+) descendants=(\d+) bad_desc=(\d+)")
WM_FOCUS_RE = re.compile(r"OS162_WM focus win=(\d+) slot=(\d+) pid=([1-9]\d*)")
WFI_DONE_RE = re.compile(
    r"OS161_WFI_DONE rounds=(\d+) elapsed_ms=([0-9.]+) min_ms=([0-9.]+) max_ms=([0-9.]+) ok=([01])"
)
WFI_TICK_RE = re.compile(r"OS161_WFI_TICK round=(\d+) dt_ms=([0-9.]+) total_ms=([0-9.]+)")


def check_manifest(m: dict):
    require(m.get("plan") == "PLAN-162", "plan id")
    require(m.get("source") == source(), "guest source mismatch")
    require(m.get("p160_manifest", {}).get("sha256") == P160_MANIFEST_SHA, "p160 manifest pin")
    require(m.get("p161_manifest", {}).get("sha256") == P161_MANIFEST_SHA, "p161 manifest pin")
    require(m.get("aunix", {}).get("sha256", {}).get("root.raw") == ROOT_SHA, "Aunix root.raw pin")
    k162.verify(m["zcore"], m["stage"]["files"])


def check_qmp(r: dict):
    qmp = r.get("qmp", [])
    require(len(qmp) >= 8, f"{r['label']}: incomplete QMP")
    replies = {}
    for i, entry in enumerate(qmp):
        cmd = entry.get("execute")
        if cmd is not None:
            require(
                cmd not in ("human-monitor-command", "stop", "system_wakeup", "inject-nmi"),
                f"{r['label']}: forbidden QMP stimulus {cmd}",
            )
            if i + 1 < len(qmp) and "return" in qmp[i + 1]:
                replies[cmd] = qmp[i + 1]["return"]
    kvm = replies.get("query-kvm", {})
    want_kvm = r["mode"] != "tcg"
    require(kvm.get("present") is True, f"{r['label']}: kvm.present")
    require(kvm.get("enabled") is want_kvm, f"{r['label']}: kvm.enabled mismatch")
    require(replies.get("query-status", {}).get("status") == "running", f"{r['label']}: not running")
    require(r.get("exe_sha") == ab.QEMU_SHA, f"{r['label']}: QEMU sha256")
    require(r.get("peer", [None])[0] == r.get("pid"), f"{r['label']}: peer pid")
    require(r.get("returncode") == 0 and not r.get("terminated"), f"{r['label']}: unclean exit")


def _crop_digest(png: Path, ox: int, oy: int, w: int, h: int, step: str) -> str:
    with Image.open(png) as img:
        require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), f"{step}: dimensions")
        rgb = img.convert("RGB")
        crop = rgb.crop((ox + 8, oy + 4, ox + w - 8, oy + min(160, h - 4)))
        cols = crop.getcolors(8192) or []
        bg = sum(n for n, c in cols if c == BG_RGB)
        require(bg < crop.width * crop.height - 64, f"{step}: window rect looks blank")
        return hashlib.sha256(crop.tobytes()).hexdigest()


def _check_rect_blank(png: Path, ox: int, oy: int, w: int, h: int, step: str):
    with Image.open(png) as img:
        require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), f"{step}: dimensions")
        rgb = img.convert("RGB")
        crop = rgb.crop((ox, oy, ox + w, oy + h))
        cols = crop.getcolors(8192) or []
        bg = sum(n for n, c in cols if c == BG_RGB)
        require(bg >= crop.width * crop.height - 128, f"{step}: rect not cleared (bg={bg})")


def _check_full_blank(png: Path, step: str):
    _check_rect_blank(png, 0, 0, WIDTH, HEIGHT, step)


def check_boot_base(d: Path, m_sha: str, label: str, mode: str, case: str, batch_id: str) -> tuple[dict, str, str]:
    r = read(d / "record.json")
    require(r.get("plan") == "PLAN-162" and r.get("label") == label, f"{label}: plan/label")
    require(r.get("mode") == mode and r.get("case") == case, f"{label}: mode/case")
    require(r.get("manifest") == m_sha and r.get("batch_id") == batch_id, f"{label}: manifest/batch")
    check_qmp(r)

    lim = LIMITS["aunix"] if mode == "aunix" else (LIMITS["tcg"] if mode == "tcg" else LIMITS["kvm_boot"])
    require(0 < r["handshake"] <= LIMITS["qmp"], f"{label}: handshake > {LIMITS['qmp']}")
    require(0 < r["guest"] <= lim, f"{label}: guest {r['guest']} > {lim}")
    require(0 <= r["cleanup"] <= LIMITS["cleanup"], f"{label}: cleanup > {LIMITS['cleanup']}")
    if mode == "kvm":
        require(0 < r["total_seconds"] <= LIMITS["kvm_boot"], f"{label}: total {r['total_seconds']} > {LIMITS['kvm_boot']}")

    for fn in ("QEMU_EFI.fd", "esp.img", "rootfs.sfs", "Image", "initrd", "payload.ext4", "layer.qcow2", "qmp.sock"):
        require(not (d / fn).exists(), f"{label}: leftover media {fn}")
    for fn, digest in r["logs"].items():
        require(sha(d / fn) == digest, f"{label}: log digest {fn}")
    for cap in r.get("captures", []):
        require(sha(d / cap["path"]) == cap["sha256"], f"{label}: capture digest {cap['step']}")

    raw = (d / "serial.raw").read_bytes()
    if mode == "aunix":
        require(r.get("base_before") == ROOT_SHA and r.get("base_after") == ROOT_SHA, "Aunix root.raw")
        utxt = raw.decode("utf-8", "replace")
        ktxt = ""
    else:
        ub, kb = ab.split_uart(raw)
        require(ub == (d / "serial.log").read_bytes(), f"{label}: serial split")
        require(kb == (d / "kernel.log").read_bytes(), f"{label}: kernel split")
        utxt = ub.decode("utf-8", "replace")
        ktxt = kb.decode("utf-8", "replace")
        require("virt,gic-version=3" in r.get("argv", []), f"{label}: missing gic-version=3")
        require("kernel-irqchip=off" not in " ".join(r.get("argv", [])), f"{label}: forbidden kernel-irqchip=off")
        if mode == "kvm":
            require("-icount" not in r.get("argv", []), f"{label}: forbidden -icount on KVM")
        mg = GIC_RE.search(ktxt)
        ms = IRQ_SUM_RE.search(ktxt)
        require(mg and mg.group(2) == "gicv3" and int(mg.group(3)) == 27, f"{label}: GICv3 log")
        require(ms and ms.group(1) == "gicv3" and int(ms.group(2)) > 0, f"{label}: IRQ summary")
        if case in ("boot1", "boot2", "wfi"):
            require(int(ms.group(4)) > 0, f"{label}: zero wfi_calls")

    tok = r["token"]
    require(f"OS162_BEGIN nonce={tok} mode={case}" in utxt, f"{label}: missing BEGIN")
    require(f"OS162_END nonce={tok} mode={case} rc=0" in utxt, f"{label}: missing END")
    require("OS162_ERROR" not in utxt, f"{label}: guest error")
    return r, utxt, ktxt


def _check_boot1_evidence(d: Path, r: dict, utxt: str, ktxt: str, label: str, mode: str, pnonce: str) -> dict:
    require(f"OS162_RO_DENY ok=1 mode={'aunix' if mode == 'aunix' else 'zcore'}" in utxt, f"{label}: RO deny")
    m_rq = AUTO_RQ_RE.search(utxt)
    require(m_rq is not None, f"{label}: missing auto-RQHost spawn")
    rq_ms = int(m_rq.group(2))
    require(rq_ms <= LIMITS["rq_listen_ms"], f"{label}: auto-RQHost listen {rq_ms}ms > {LIMITS['rq_listen_ms']}ms")

    m_ad = ADOPT_SUM_RE.search(utxt)
    require(m_ad and int(m_ad.group(1)) == 0 and int(m_ad.group(2)) >= 1 and int(m_ad.group(3)) == 0,
            f"{label}: adopt descendant reap failed")
    require(any(int(sl) == 1 for _, sl, _ in WM_FOCUS_RE.findall(utxt)), f"{label}: missing focus switch to slot 1")
    require("OS162_STAGE stage=counter_closed " in utxt, f"{label}: counter_closed")
    require("OS162_STAGE stage=notes_closed " in utxt, f"{label}: notes_closed")
    require(f"OS162_NOTES saved rev=2 nonce={pnonce} " in utxt, f"{label}: notes saved rev=2")
    require(f"OS162_NOTES saved rev=3 nonce={pnonce} " in utxt, f"{label}: notes saved rev=3")
    require(f"OS162_PERSIST_SAVED rev=3 nonce={pnonce} " in utxt, f"{label}: persist saved rev=3")

    if mode != "aunix":
        require(DATA_SFS_RE.search(ktxt) is not None, f"{label}: missing OS162_DATA_SFS")
        mb = BLK_IO_RE.search(ktxt)
        require(mb and int(mb.group(1)) > 0 and int(mb.group(2)) > 0, f"{label}: zero blk writes or flushes")
        require(r.get("data_before_sha") != r.get("data_after_sha"), f"{label}: data.sfs unchanged")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["b1_slot0"]
    w1 = r["windows"]["b1_slot1"]
    require(w0["x"] < w1["x"] and w0["x"] + w0["w"] <= w1["x"], f"{label}: windows overlap")

    c0 = _crop_digest(cap["b1_both_open"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_both_open:c")
    n0 = _crop_digest(cap["b1_both_open"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_both_open:n")
    c1 = _crop_digest(cap["b1_counter_1"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_counter_1:c")
    c2 = _crop_digest(cap["b1_counter_2"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_counter_2:c")
    require(len({c0, c1, c2}) == 3, f"{label}: Counter 0/1/2 crops not distinct")

    c2_still = _crop_digest(cap["b1_both_interacted"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_inter:c")
    n2 = _crop_digest(cap["b1_both_interacted"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_inter:n")
    require(c2_still == c2, f"{label}: Counter pixels disturbed while interacting with NotesPad")
    require(n2 != n0, f"{label}: NotesPad rev=2 crop did not change from rev=0")

    # After closing Counter, Slot 0 must be blank background while Slot 1 NotesPad remains intact!
    _check_rect_blank(cap["b1_counter_closed"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_closed:c")
    n2_still = _crop_digest(cap["b1_counter_closed"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_closed:n")
    require(n2_still == n2, f"{label}: NotesPad disturbed when Counter closed")

    n3 = _crop_digest(cap["b1_notes_rev3"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_rev3:n")
    require(n3 != n2 and n3 != n0, f"{label}: NotesPad rev=3 crop not distinct")
    _check_full_blank(cap["b1_all_closed"], f"{label}/b1_all_closed")

    return dict(rq_listen_ms=rq_ms, c0=c0, c1=c1, c2=c2, n0=n0, n2=n2, n3=n3)


def _check_boot2_evidence(d: Path, r: dict, utxt: str, ktxt: str, label: str, mode: str,
                          pnonce: str, expected_n3: str) -> dict:
    require(f"OS162_RO_DENY ok=1 mode={'aunix' if mode == 'aunix' else 'zcore'}" in utxt, f"{label}: RO deny")
    require(f"OS162_PERSIST_VERIFY ok=1 rev=3 nonce={pnonce} " in utxt, f"{label}: persist verify")
    require(f"OS162_NOTES loaded rev=3 nonce={pnonce} " in utxt, f"{label}: notes loaded rev=3")
    if mode != "aunix":
        require(DATA_SFS_RE.search(ktxt) is not None, f"{label}: missing OS162_DATA_SFS")
        mb = BLK_IO_RE.search(ktxt)
        require(mb and int(mb.group(1)) > 0 and int(mb.group(2)) > 0, f"{label}: zero blk writes/flushes in boot2")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["b2_slot0"]
    w1 = r["windows"]["b2_slot1"]
    require(w0["x"] < w1["x"] and w0["x"] + w0["w"] <= w1["x"], f"{label}: reboot windows overlap")

    c0 = _crop_digest(cap["b2_reboot_both_open"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b2_open:c")
    n3_reboot = _crop_digest(cap["b2_reboot_both_open"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b2_open:n")
    require(n3_reboot == expected_n3, f"{label}: rebooted NotesPad rev=3 pixels != boot1 rev=3 pixels!")

    c1 = _crop_digest(cap["b2_reboot_counter_1"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b2_c1:c")
    require(c1 != c0, f"{label}: rebooted Counter +1 did not update pixels")
    _check_rect_blank(cap["b2_reboot_counter_closed"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b2_closed:c")
    n3_still = _crop_digest(cap["b2_reboot_counter_closed"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b2_closed:n")
    require(n3_still == expected_n3, f"{label}: rebooted NotesPad disturbed when Counter closed")
    require("OS162_SESSION wait role=notes-pad-reboot " in utxt and " rc=0" in utxt, f"{label}: notes-pad-reboot exit")
    return dict(c0=c0, c1=c1, n3=n3_reboot)


def check_pair(pdir: Path, m_sha: str, name: str, mode: str, batch_id: str, init_sha: str) -> dict:
    p = read(pdir / "pair.json")
    require(p["name"] == name and p["mode"] == mode, f"{name}: pair meta")
    require(p["data_init_sha"] == init_sha, f"{name}: data_init_sha")
    require(p["data_after_boot1_sha"] != init_sha, f"{name}: data.sfs unchanged after boot1")
    pnonce = p["persist_nonce"]

    r1, u1, k1 = check_boot_base(pdir / "boot1", m_sha, f"{name}-boot1", mode, "boot1", batch_id)
    require(r1["data_before_sha"] == init_sha and r1["data_after_sha"] == p["data_after_boot1_sha"],
            f"{name}: boot1 data.sfs chain")
    e1 = _check_boot1_evidence(pdir / "boot1", r1, u1, k1, f"{name}-boot1", mode, pnonce)

    r2, u2, k2 = check_boot_base(pdir / "boot2", m_sha, f"{name}-boot2", mode, "boot2", batch_id)
    require(r2["data_before_sha"] == p["data_after_boot1_sha"] and r2["data_after_sha"] == p["data_after_boot2_sha"],
            f"{name}: boot2 data.sfs chain broken!")
    require(r1["pid"] != r2["pid"] and r1["token"] != r2["token"], f"{name}: boot1/boot2 reused PID or token")
    e2 = _check_boot2_evidence(pdir / "boot2", r2, u2, k2, f"{name}-boot2", mode, pnonce, e1["n3"])
    return dict(r1=r1, r2=r2, e1=e1, e2=e2, pids={r1["pid"], r2["pid"]}, tokens={r1["token"], r2["token"]})


def check_regressions(reg_dir: Path, m_sha: str, batch_id: str) -> dict:
    rn, un, _ = check_boot_base(reg_dir / "native", m_sha, "kvm-native", "kvm", "native", batch_id)
    require("OS162_NATIVE rc=0 stdout_len=14 stdout_hex=48656c6c6f2c20776f726c64210a" in un, "native hello output")

    rw, uw, kw = check_boot_base(reg_dir / "wfi", m_sha, "kvm-wfi", "kvm", "wfi", batch_id)
    ticks = WFI_TICK_RE.findall(uw)
    require([int(t[0]) for t in ticks] == list(range(1, LIMITS["wfi_rounds"] + 1)), "wfi 20 rounds")
    md = WFI_DONE_RE.search(uw)
    require(md and int(md.group(1)) == 20 and float(md.group(2)) >= LIMITS["min_elapsed_ms"] and int(md.group(5)) == 1,
            "wfi done assertion")
    ms = IRQ_SUM_RE.search(kw)
    require(ms and int(ms.group(2)) >= LIMITS["min_timer_irqs"] and int(ms.group(4)) >= LIMITS["min_wfi_calls"],
            "wfi timer_irqs / wfi_calls")
    idle = rw["idle_sample"]
    cpu_r = round((idle["ticks1"] - idle["ticks0"]) / float(rw["clk_tck"]), 4)
    duty_r = round(cpu_r / idle["wall_seconds"] * 100.0, 2)
    require(abs(duty_r - idle["duty_pct"]) <= 0.2 and idle["duty_pct"] <= LIMITS["max_kvm_duty_pct"],
            f"wfi idle CPU duty {idle['duty_pct']}% > {LIMITS['max_kvm_duty_pct']}%")
    return dict(rn=rn, rw=rw, pids={rn["pid"], rw["pid"]}, tokens={rn["token"], rw["token"]})


def check_suite(suite_dir: Path, manifest_path: Path):
    t0 = time.monotonic()
    scope()
    m_path = plain(manifest_path)
    m_sha = sha(m_path)
    m = load(m_path)
    check_manifest(m)

    s = read(suite_dir / "suite.json")
    require(s.get("plan") == "PLAN-162" and s.get("manifest") == m_sha, "suite plan/manifest")
    require(s.get("os_sha256") == m["zcore"]["os_sha256"], "suite os_sha256")
    batch_id = s["batch_id"]
    init_sha = m["zcore"]["data_init"]["sha256"]

    # 1. Aunix ground truth
    ra, ua, ka = check_boot_base(suite_dir / "aunix", m_sha, "aunix", "aunix", "linux", batch_id)
    require("OS162_NATIVE rc=0 stdout_len=14 stdout_hex=48656c6c6f2c20776f726c64210a" in ua, "aunix hello")
    ae1 = _check_boot1_evidence(suite_dir / "aunix", ra, ua, ka, "aunix", "aunix", ra["persist_nonce"])
    ae2 = _check_boot2_evidence(suite_dir / "aunix", ra, ua, ka, "aunix", "aunix", ra["persist_nonce"], ae1["n3"])

    # 2. zCore TCG + KVM Round 1 + KVM Round 2 cold-reboot persistence pairs
    ptcg = check_pair(suite_dir / "tcg", m_sha, "tcg", "tcg", batch_id, init_sha)
    pr1 = check_pair(suite_dir / "round1", m_sha, "round1", "kvm", batch_id, init_sha)
    pr2 = check_pair(suite_dir / "round2", m_sha, "round2", "kvm", batch_id, init_sha)
    reg = check_regressions(suite_dir / "reg", m_sha, batch_id)

    # 3. 9 distinct QEMU PIDs & tokens across the entire suite
    all_pids = {ra["pid"]} | ptcg["pids"] | pr1["pids"] | pr2["pids"] | reg["pids"]
    all_toks = {ra["token"]} | ptcg["tokens"] | pr1["tokens"] | pr2["tokens"] | reg["tokens"]
    require(len(all_pids) == 9, f"expected 9 unique PIDs, got {len(all_pids)}")
    require(len(all_toks) == 9, f"expected 9 unique tokens, got {len(all_toks)}")

    # 4. Cross-platform pixel identity: Aunix KVM == zCore TCG == zCore KVM Round 1 == Round 2
    for pname, pr in (("tcg", ptcg), ("round1", pr1), ("round2", pr2)):
        for k in ("c0", "c1", "c2", "n0", "n2", "n3"):
            require(pr["e1"][k] == ae1[k], f"{pname} boot1 crop {k} differs from Aunix baseline!")
        for k in ("c0", "c1", "n3"):
            require(pr["e2"][k] == ae2[k], f"{pname} boot2 crop {k} differs from Aunix baseline!")

    dt = time.monotonic() - t0
    require(dt <= 10.0, f"verifier exceeded 10.000 s: {dt:.3f}s")
    print(f"PLAN-162 check PASS ({suite_dir}, boots=9) in {dt:.3f}s")
    return dict(aunix=ae1, tcg=ptcg, round1=pr1, round2=pr2, reg=reg, elapsed=dt)


def main():
    ap = argparse.ArgumentParser(description="PLAN-162 build-free offline verifier")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--suite", required=True, type=Path)
    args = ap.parse_args()
    check_suite(args.suite, args.manifest)


if __name__ == "__main__":
    main()
