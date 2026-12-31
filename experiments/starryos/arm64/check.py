"""PLAN-163 offline build-free verifier for StarryOS ARM64 K-01 -> K-03 replay."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

from PIL import Image

from profile163 import (
    ALPINE_TAR_SHA, BG_RGB, FROZEN_ELF_RELS, HEIGHT, HELLO_SHA, LIMITS, P,
    P162_MANIFEST_SHA, ROOT_SHA, STARRY_NIGHTLY, STARRY_TARGET,
    TGOSKITS_COMMIT, WIDTH, ab, load, plain, read, require, scope, sha,
    source,
)

AUTO_RQ_RE = re.compile(
    r"\[auto-os-launch\] rqhost session host absent; spawned \S+ pid=([1-9]\d*) listening after (\d+)ms"
)
ADOPT_SUM_RE = re.compile(r"OS160_ADOPT done direct_rc=(\d+) descendants=(\d+) bad_desc=(\d+)")
WM_FOCUS_RE = re.compile(r"OS162_WM focus win=(\d+) slot=(\d+) pid=([1-9]\d*)")
WFI_DONE_RE = re.compile(
    r"OS161_WFI_DONE rounds=(\d+) elapsed_ms=([0-9.]+) min_ms=([0-9.]+) max_ms=([0-9.]+) ok=([01])"
)
UNAME_RE = re.compile(
    r"OS163_UNAME sysname=Linux nodename=starry release=([0-9.]+) machine=aarch64"
)
VERIFY_RE = re.compile(
    r"OS163_VERIFY kind=(good|bad) mode=(independent|rq) rc=(\d+) spawns=(\d+)"
)
IPC_RE = re.compile(r"OS160_IPC peer_pid=([1-9]\d*) uid=1000 gid=1000 flock=ok shm=ok all=ok")
RIGHTS_RE = re.compile(r"OS160_RIGHTS fd_pass=ok mmap=ok all=ok rfd=(\d+)")

BOOT_SPECS = (
    ("aunix", "aunix", "linux"),
    ("tcg_boot1", "tcg", "boot1"),
    ("tcg_boot2", "tcg", "boot2"),
    ("kvm_k01", "kvm", "k01"),
    ("kvm_ind", "kvm", "independent"),
    ("kvm_exp", "kvm", "explicit"),
    ("kvm_r1_boot1", "kvm", "boot1"),
    ("kvm_r1_boot2", "kvm", "boot2"),
    ("kvm_r2_boot1", "kvm", "boot1"),
    ("kvm_r2_boot2", "kvm", "boot2"),
)


def check_manifest(m: dict):
    require(m.get("plan") == "PLAN-163", "plan id")
    require(m.get("source") == source(), "guest source mismatch")
    require(m.get("p162_manifest", {}).get("sha256") == P162_MANIFEST_SHA, "p162 manifest pin")
    require(m.get("aunix", {}).get("sha256", {}).get("root.raw") == ROOT_SHA, "Aunix root.raw pin")

    tg = m.get("tgoskits", {})
    require(tg.get("commit") == TGOSKITS_COMMIT, "tgoskits commit pin")
    require(tg.get("patch_count") == 0, "expected 0 upstream patches")
    require(tg.get("nightly") == STARRY_NIGHTLY and tg.get("target") == STARRY_TARGET, "toolchain pin")

    st = m.get("starryos", {})
    require(st.get("alpine", {}).get("sha256") == ALPINE_TAR_SHA, "alpine tar pin")
    for k in ("elf", "bin", "rootfs_init", "session163"):
        info = st.get(k, {})
        p = plain(Path(info["path"]))
        require(sha(p) == info["sha256"] and p.stat().st_size == info["bytes"], f"starryos.{k} digest")
    hdr = Path(st["bin"]["path"]).read_bytes()[:64]
    require(len(hdr) == 64 and hdr[0x38:0x3C] == b"ARMd", "starryos.bin ARMd magic")

    felfs = st.get("frozen_elfs", {})
    for rel in FROZEN_ELF_RELS:
        require(rel in felfs and len(felfs[rel]) == 64, f"missing frozen elf {rel}")
    require(felfs["bin/hello-ac.elf"] == HELLO_SHA, "hello-ac.elf pin")
    require(felfs.get("bin/session163") == st["session163"]["sha256"], "session163 digest")


def check_qmp(r: dict):
    qmp = r.get("qmp", [])
    require(len(qmp) >= 8, f"{r['label']}: incomplete QMP")
    replies = {}
    for i, entry in enumerate(qmp):
        cmd = entry.get("execute")
        if cmd is not None:
            require(
                cmd not in ("human-monitor-command", "stop", "system_wakeup", "inject-nmi"),
                f"{r['label']}: forbidden QMP command {cmd}",
            )
            if i + 1 < len(qmp) and "return" in qmp[i + 1]:
                replies[cmd] = qmp[i + 1]["return"]
    kvm = replies.get("query-kvm", {})
    want_kvm = r["mode"] != "tcg"
    require(kvm.get("present") is True, f"{r['label']}: kvm.present")
    require(kvm.get("enabled") is want_kvm, f"{r['label']}: kvm.enabled mismatch")
    require(replies.get("query-status", {}).get("status") == "running", f"{r['label']}: status not running")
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
        require(bg < crop.width * crop.height - 64, f"{step}: window rect blank")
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


def check_boot_base(d: Path, m_sha: str, label: str, mode: str, case: str, batch_id: str) -> tuple[dict, str]:
    r = read(d / "record.json")
    require(r.get("plan") == "PLAN-163" and r.get("label") == label, f"{label}: plan/label")
    require(r.get("mode") == mode and r.get("case") == case, f"{label}: mode/case")
    require(r.get("manifest") == m_sha and r.get("batch_id") == batch_id, f"{label}: manifest/batch")
    check_qmp(r)

    lim = LIMITS["aunix"] if mode == "aunix" else (LIMITS["tcg"] if mode == "tcg" else LIMITS["kvm_boot"])
    require(0 < r["handshake"] <= LIMITS["qmp"], f"{label}: handshake > {LIMITS['qmp']}")
    require(0 < r["guest"] <= lim, f"{label}: guest {r['guest']} > {lim}")
    require(0 <= r["cleanup"] <= LIMITS["cleanup"], f"{label}: cleanup > {LIMITS['cleanup']}")
    if mode == "kvm":
        require(0 < r["total_seconds"] <= LIMITS["kvm_boot"], f"{label}: total {r['total_seconds']} > {LIMITS['kvm_boot']}")

    for fn in ("starryos.bin", "Image", "initrd", "payload.ext4", "layer.qcow2", "qmp.sock"):
        require(not (d / fn).exists(), f"{label}: leftover media {fn}")
    for fn, digest in r["logs"].items():
        require(sha(d / fn) == digest, f"{label}: log digest {fn}")
    for cap in r.get("captures", []):
        require(sha(d / cap["path"]) == cap["sha256"], f"{label}: capture digest {cap['step']}")

    txt = (d / "serial.raw").read_bytes().decode("utf-8", "replace")
    tok = r["token"]
    if mode == "aunix":
        require(r.get("base_before") == ROOT_SHA and r.get("base_after") == ROOT_SHA, "Aunix root.raw")
        require(f"OS162_BEGIN nonce={tok} mode=linux" in txt, "aunix BEGIN")
        require(f"OS162_END nonce={tok} mode=linux rc=0" in txt, "aunix END")
        require("OS162_ERROR" not in txt, "aunix guest error")
    else:
        argv = r.get("argv", [])
        require("virt,gic-version=3,its=off" in argv, f"{label}: missing gic-version=3,its=off")
        require("kernel-irqchip=off" not in " ".join(argv), f"{label}: forbidden kernel-irqchip=off")
        if mode == "kvm":
            require("-icount" not in argv, f"{label}: forbidden -icount on KVM")
        # Real StarryOS ARM64 kernel identity (non-Linux / non-Aunix)
        require("EARLY_UART_SELECTED phys=0x9000000 kind=Pl011" in txt, f"{label}: missing StarryOS early uart")
        require("arch = aarch64" in txt and "target = aarch64-unknown-none-softfloat" in txt, f"{label}: missing StarryOS banner")
        require(UNAME_RE.search(txt) is not None, f"{label}: missing StarryOS aarch64 uname")
        require(f"OS163_BEGIN nonce={tok} mode={case}" in txt, f"{label}: missing BEGIN")
        require(f"OS163_END nonce={tok} mode={case} rc=0" in txt, f"{label}: missing END")
        require("OS163_RO_DENY ok=1 mode=starryos " in txt, f"{label}: missing RO deny")
        require("OS163_SESSION uid=1000 " in txt, f"{label}: not UID 1000")
        require("OS163_ERROR" not in txt and "ARCEOS_PANIC" not in txt, f"{label}: guest error or panic")
    return r, txt


def _check_k01(txt: str, label: str) -> dict:
    require(
        "OS163_NATIVE rc=0 stdout_len=14 stdout_hex=48656c6c6f2c20776f726c64210a stderr_len=0 stderr_hex=" in txt,
        f"{label}: hello-ac.elf mismatch",
    )
    require(IPC_RE.search(txt) is not None, f"{label}: ipc_probe ipc failed")
    require(RIGHTS_RE.search(txt) is not None, f"{label}: ipc_probe rights failed")

    seen = {}
    for kind, vmode, rc_s, sp_s in VERIFY_RE.findall(txt):
        seen[(kind, vmode)] = (int(rc_s), int(sp_s))
    for vmode in ("independent", "rq"):
        require(seen.get(("good", vmode)) == (0, 0), f"{label}: verify good {vmode} failed: {seen.get(('good', vmode))}")
        bad = seen.get(("bad", vmode))
        require(bad is not None and bad[0] != 0 and bad[1] == 0, f"{label}: verify bad {vmode} failed: {bad}")

    mw = WFI_DONE_RE.search(txt)
    require(mw is not None, f"{label}: missing WFI_DONE")
    rounds, elapsed, min_ms, max_ms, ok = int(mw.group(1)), float(mw.group(2)), float(mw.group(3)), float(mw.group(4)), int(mw.group(5))
    require(
        rounds == LIMITS["wfi_rounds"] and ok == 1 and elapsed >= LIMITS["min_elapsed_ms"] and min_ms >= LIMITS["min_step_ms"],
        f"{label}: WFI bounds failed ({rounds}, {elapsed}, {min_ms}, {ok})",
    )
    return dict(wfi_elapsed_ms=elapsed, wfi_min_ms=min_ms, wfi_max_ms=max_ms)


def _check_independent(d: Path, r: dict, txt: str, label: str) -> dict:
    require("OS163_IND round=1" in txt and "OS163_IND round=2" in txt, f"{label}: missing 2 independent rounds")
    require(AUTO_RQ_RE.search(txt) is None, f"{label}: unexpected auto-RQHost in independent mode")
    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w1 = r["windows"]["r1_slot0"]
    w2 = r["windows"]["r2_slot0"]

    c0 = _crop_digest(cap["r1_frame_0"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/r1_0")
    c1 = _crop_digest(cap["r1_frame_1"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/r1_1")
    c2 = _crop_digest(cap["r1_frame_2"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/r1_2")
    cr = _crop_digest(cap["r1_frame_reset"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/r1_reset")
    require(len({c0, c1, c2}) == 3, f"{label}: independent 0/1/2 not distinct")
    require(cr == c0, f"{label}: independent reset != 0")
    _check_full_blank(cap["r1_closed"], f"{label}/r1_closed")

    r2_0 = _crop_digest(cap["r2_frame_0"], w2["x"], w2["y"], w2["w"], w2["h"], f"{label}/r2_0")
    require(r2_0 == c0, f"{label}: independent reopen != 0")
    _check_full_blank(cap["r2_closed"], f"{label}/r2_closed")
    return dict(c0=c0, c1=c1, c2=c2)


def _check_explicit(d: Path, r: dict, txt: str, label: str):
    require("OS163_EXPLICIT host_ready " in txt, f"{label}: missing explicit host_ready")
    require("OS163_EXPLICIT kbd_ready " in txt, f"{label}: missing explicit kbd_ready")
    require("OS163_EXPLICIT f8_kill " in txt, f"{label}: missing f8_kill")
    require("OS163_EXPLICIT client_done " in txt, f"{label}: missing client_done")
    require(AUTO_RQ_RE.search(txt) is None, f"{label}: explicit auto-spawned rqhost")
    require("[autodesk-client] exit=HostLost" in txt, f"{label}: missing ClientExit::HostLost")

    ev_path = d / "qmp_events.jsonl"
    require(ev_path.is_file(), f"{label}: missing qmp_events.jsonl")
    ev_txt = ev_path.read_text("utf-8", "replace")
    has_f8 = any(
        '"input-send-event"' in ln and '"f8"' in ln
        for ln in ev_txt.splitlines()
    )
    require(has_f8, f"{label}: missing QMP f8 key event")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["slot0"]
    _crop_digest(cap["open"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/open")
    _check_full_blank(cap["closed"], f"{label}/closed")


def _check_boot1(d: Path, r: dict, txt: str, label: str, mode: str, pnonce: str, rootfs_init_sha: str) -> dict:
    stage_tag = "OS162_STAGE" if mode == "aunix" else "OS163_STAGE"
    saved_tag = "OS162_PERSIST_SAVED" if mode == "aunix" else "OS163_PERSIST_SAVED"

    m_rq = AUTO_RQ_RE.search(txt)
    require(m_rq is not None, f"{label}: missing auto-RQHost spawn")
    rq_ms = int(m_rq.group(2))
    require(rq_ms <= LIMITS["rq_listen_ms"], f"{label}: auto-RQHost listen {rq_ms}ms > {LIMITS['rq_listen_ms']}ms")

    m_ad = ADOPT_SUM_RE.search(txt)
    require(
        m_ad and int(m_ad.group(1)) == 0 and int(m_ad.group(2)) >= 1 and int(m_ad.group(3)) == 0,
        f"{label}: adopt descendant reap failed",
    )
    require(any(int(sl) == 1 for _, sl, _ in WM_FOCUS_RE.findall(txt)), f"{label}: missing focus switch to slot 1")
    require(f"{stage_tag} stage=counter_closed " in txt, f"{label}: missing counter_closed")
    require(f"{stage_tag} stage=notes_closed " in txt, f"{label}: missing notes_closed")
    require(f"OS162_NOTES saved rev=2 nonce={pnonce} " in txt, f"{label}: missing notes saved rev=2")
    require(f"OS162_NOTES saved rev=3 nonce={pnonce} " in txt, f"{label}: missing notes saved rev=3")
    require(f"{saved_tag} rev=3 nonce={pnonce} " in txt, f"{label}: missing persist saved rev=3")

    if mode != "aunix":
        require(r.get("data_before_sha") == rootfs_init_sha, f"{label}: boot1 did not start from rootfs-init.img")
        require(r.get("data_after_sha") and r["data_after_sha"] != r["data_before_sha"], f"{label}: NVMe ext4 disk unchanged")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["b1_slot0"]
    w1 = r["windows"]["b1_slot1"]
    require(w0["x"] < w1["x"] and w0["x"] + w0["w"] <= w1["x"], f"{label}: windows overlap")

    c0 = _crop_digest(cap["b1_both_open"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_both_open:c")
    n0 = _crop_digest(cap["b1_both_open"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_both_open:n")
    c1 = _crop_digest(cap["b1_counter_1"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_counter_1:c")
    c2 = _crop_digest(cap["b1_counter_2"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_counter_2:c")
    require(len({c0, c1, c2}) == 3, f"{label}: Counter 0/1/2 not distinct")

    c2_still = _crop_digest(cap["b1_both_interacted"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_inter:c")
    n2 = _crop_digest(cap["b1_both_interacted"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_inter:n")
    require(c2_still == c2, f"{label}: Counter disturbed during NotesPad interaction")
    require(n2 != n0, f"{label}: NotesPad rev=2 == rev=0")

    _check_rect_blank(cap["b1_counter_closed"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_closed:c")
    n2_still = _crop_digest(cap["b1_counter_closed"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_closed:n")
    require(n2_still == n2, f"{label}: NotesPad disturbed on Counter close")

    n3 = _crop_digest(cap["b1_notes_rev3"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_rev3:n")
    require(n3 != n2 and n3 != n0, f"{label}: NotesPad rev=3 not distinct")
    _check_full_blank(cap["b1_all_closed"], f"{label}/b1_all_closed")
    return dict(rq_listen_ms=rq_ms, c0=c0, c1=c1, c2=c2, n0=n0, n2=n2, n3=n3)


def _check_boot2(d: Path, r: dict, txt: str, label: str, mode: str, pnonce: str, expected_n3: str) -> dict:
    ver_tag = "OS162_PERSIST_VERIFY" if mode == "aunix" else "OS163_PERSIST_VERIFY"
    require(f"{ver_tag} ok=1 rev=3 nonce={pnonce} " in txt, f"{label}: missing persist verify")
    require(f"OS162_NOTES loaded rev=3 nonce={pnonce} " in txt, f"{label}: missing notes loaded rev=3")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["b2_slot0"]
    w1 = r["windows"]["b2_slot1"]
    require(w0["x"] < w1["x"] and w0["x"] + w0["w"] <= w1["x"], f"{label}: boot2 windows overlap")

    c0 = _crop_digest(cap["b2_both_open"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b2_open:c")
    n3_reb = _crop_digest(cap["b2_both_open"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b2_open:n")
    require(n3_reb == expected_n3, f"{label}: reboot NotesPad rev=3 pixel mismatch vs Boot 1")
    _check_full_blank(cap["b2_all_closed"], f"{label}/b2_all_closed")
    return dict(c0=c0, n3=n3_reb)


def verify_suite(manifest_path: Path, run_dir: Path, *, verify_manifest: bool = True) -> dict:
    m_path = plain(manifest_path)
    m_sha = sha(m_path)
    m = load(m_path)
    if verify_manifest:
        check_manifest(m)

    summary = read(run_dir / "summary.json")
    require(summary.get("plan") == "PLAN-163" and summary.get("manifest") == m_sha, "summary manifest mismatch")
    batch_id = summary["batch_id"]
    rootfs_init_sha = m["starryos"]["rootfs_init"]["sha256"]
    require(summary.get("rootfs_init_sha") == rootfs_init_sha, "summary rootfs_init_sha mismatch")

    pids, tokens = set(), set()
    recs = {}
    txts = {}
    for label, mode, case in BOOT_SPECS:
        r, txt = check_boot_base(run_dir / label, m_sha, label, mode, case, batch_id)
        require(r["pid"] not in pids, f"{label}: duplicate QEMU pid {r['pid']}")
        require(r["token"] not in tokens, f"{label}: duplicate token {r['token']}")
        pids.add(r["pid"])
        tokens.add(r["token"])
        recs[label] = r
        txts[label] = txt

    # 1. Aunix ARM64 KVM ground truth
    a_r, a_txt = recs["aunix"], txts["aunix"]
    require("OS162_NATIVE rc=0 stdout_len=14 stdout_hex=48656c6c6f2c20776f726c64210a" in a_txt, "aunix hello-ac.elf")
    a_b1 = _check_boot1(run_dir / "aunix", a_r, a_txt, "aunix", "aunix", a_r["persist_nonce"], rootfs_init_sha)
    a_b2 = _check_boot2(run_dir / "aunix", a_r, a_txt, "aunix", "aunix", a_r["persist_nonce"], a_b1["n3"])

    # 2. StarryOS K-01 + K-02
    k01_m = _check_k01(txts["kvm_k01"], "kvm_k01")
    ind_m = _check_independent(run_dir / "kvm_ind", recs["kvm_ind"], txts["kvm_ind"], "kvm_ind")
    require(ind_m["c0"] == a_b2["c0"], "kvm_ind Counter 0 pixel mismatch vs Aunix")
    _check_explicit(run_dir / "kvm_exp", recs["kvm_exp"], txts["kvm_exp"], "kvm_exp")

    # 3. StarryOS K-03 persistent pairs (TCG + KVM R1 + KVM R2)
    pair_metrics = {}
    pnonces = {a_r["persist_nonce"]}
    for pname, b1_lbl, b2_lbl, mode in (
        ("tcg", "tcg_boot1", "tcg_boot2", "tcg"),
        ("kvm_r1", "kvm_r1_boot1", "kvm_r1_boot2", "kvm"),
        ("kvm_r2", "kvm_r2_boot1", "kvm_r2_boot2", "kvm"),
    ):
        r1, t1 = recs[b1_lbl], txts[b1_lbl]
        r2, t2 = recs[b2_lbl], txts[b2_lbl]
        pn = r1["persist_nonce"]
        require(pn == r2["persist_nonce"], f"{pname}: persist_nonce mismatch between boot1 and boot2")
        require(pn not in pnonces, f"{pname}: duplicate persist_nonce {pn}")
        pnonces.add(pn)

        # True cross-cold-reboot NVMe ext4 persistence chain
        require(
            r2["data_before_sha"] == r1["data_after_sha"],
            f"{pname}: boot2 did not mount boot1 persisted NVMe disk",
        )

        m1 = _check_boot1(run_dir / b1_lbl, r1, t1, b1_lbl, mode, pn, rootfs_init_sha)
        m2 = _check_boot2(run_dir / b2_lbl, r2, t2, b2_lbl, mode, pn, m1["n3"])
        require(m1["n3"] == a_b1["n3"], f"{pname}: NotesPad rev=3 pixel mismatch vs Aunix ground truth")
        require(m2["n3"] == a_b2["n3"], f"{pname}: reboot NotesPad rev=3 pixel mismatch vs Aunix")
        require(m2["c0"] == a_b2["c0"], f"{pname}: reboot Counter 0 pixel mismatch vs Aunix")
        pair_metrics[pname] = dict(
            rq_listen_ms=m1["rq_listen_ms"],
            b1_total_s=r1["total_seconds"],
            b2_total_s=r2["total_seconds"],
        )

    return dict(
        plan="PLAN-163",
        boots=len(BOOT_SPECS),
        unique_pids=len(pids),
        unique_tokens=len(tokens),
        aunix_rq_ms=a_b1["rq_listen_ms"],
        k01=k01_m,
        pairs=pair_metrics,
        suite_total_s=summary["total_seconds"],
    )


def main():
    ap = argparse.ArgumentParser(description="PLAN-163 offline build-free verifier")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--run", required=True)
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    res = verify_suite(Path(args.manifest), Path(args.run))
    res["check_seconds"] = round(time.monotonic() - t0, 3)
    print(json.dumps(res, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
