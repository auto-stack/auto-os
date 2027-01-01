"""PLAN-164 offline build-free verifier for Spark ARM64 native DRM/KMS Wayland compositor."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

from PIL import Image

from profile164 import (
    BG_RGB, HEIGHT, LIMITS, P163_MANIFEST_SHA, ROOT_SHA, STARRY_BIN_SHA,
    WIDTH, ab, load, plain, read, require, scope, sha, source,
)

DRM_READY_RE = re.compile(
    r"OS164_COMP drm_ready dev=/dev/dri/card0 conn=(\d+) crtc=(\d+) plane=(\d+) mode=1024x600 atomic=1"
)
COMP_SUM_RE = re.compile(
    r"OS164_COMP summary direct_commits=(\d+) composite_commits=(\d+) "
    r"atomic_tests=(\d+) atomic_fallbacks=(\d+) page_flips=(\d+) "
    r"idle_wakes=(\d+) idle_commits=(\d+) client_disconnects=(\d+)"
)
SCANOUT_TO_DIRECT_RE = re.compile(
    r"OS164_COMP scanout_change from=(?:none|composite) to=direct fb=(\d+) atomic_test=1"
)
SCANOUT_TO_COMP_RE = re.compile(
    r"OS164_COMP scanout_change from=direct to=composite fb=(\d+) atomic_test=0"
)
UNMAP_DISCONN_RE = re.compile(
    r"OS164_COMP unmapped win=(\d+) slot=2 pid=([1-9]\d*) reason=disconnect frames=(\d+) remaining=2"
)
COMP_FOCUS_RE = re.compile(r"OS164_COMP focus win=(\d+) slot=(\d+) pid=([1-9]\d*)")
AUTO_RQ_RE = re.compile(
    r"\[auto-os-launch\] rqhost session host absent; spawned \S+ pid=([1-9]\d*) listening after (\d+)ms"
)
ADOPT_SUM_RE = re.compile(r"OS160_ADOPT done direct_rc=(\d+) descendants=(\d+) bad_desc=(\d+)")
STARRY_UNAME_RE = re.compile(
    r"OS164_UNAME sysname=Linux nodename=starry release=([0-9.]+) machine=aarch64"
)
AUNIX_UNAME_RE = re.compile(
    r"OS164_UNAME sysname=Linux nodename=\S+ release=6\.\d+\S* machine=aarch64"
)

FORBIDDEN_LIBS = ("libwayland", "libdrm", "libgbm", "libseat", "libinput", "libcosmic", "weston")

BOOT_SPECS = (
    ("aunix", "aunix", "linux"),
    ("starry_direct", "kvm", "direct"),
    ("starry_force_comp", "kvm", "force-composite"),
    ("starry_r1_boot1", "kvm", "boot1"),
    ("starry_r1_boot2", "kvm", "boot2"),
    ("starry_r2_boot1", "kvm", "boot1"),
    ("starry_r2_boot2", "kvm", "boot2"),
)


def _phase_slice(txt: str, phase: str, label: str) -> str:
    b_tag = f"OS164_PHASE begin={phase} "
    e_tag = f"OS164_PHASE end={phase} rc=0"
    i0 = txt.find(b_tag)
    require(i0 >= 0, f"{label}: missing {b_tag}")
    i1 = txt.find(e_tag, i0)
    require(i1 > i0, f"{label}: missing {e_tag}")
    return txt[i0 : i1 + len(e_tag)]


def _parse_summary(sl: str, ctx: str) -> dict:
    m = COMP_SUM_RE.search(sl)
    require(m is not None, f"{ctx}: missing OS164_COMP summary")
    return dict(
        direct_commits=int(m.group(1)),
        composite_commits=int(m.group(2)),
        atomic_tests=int(m.group(3)),
        atomic_fallbacks=int(m.group(4)),
        page_flips=int(m.group(5)),
        idle_wakes=int(m.group(6)),
        idle_commits=int(m.group(7)),
        client_disconnects=int(m.group(8)),
    )


def _full_digest(png: Path, step: str) -> str:
    with Image.open(png) as img:
        require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), f"{step}: dimensions")
        rgb = img.convert("RGB")
        cols = rgb.getcolors(65536) or []
        bg = sum(n for n, c in cols if c == BG_RGB)
        require(bg < WIDTH * HEIGHT - 1024, f"{step}: screen unexpectedly blank")
        return hashlib.sha256(rgb.tobytes()).hexdigest()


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


def check_manifest(m: dict):
    require(m.get("plan") == "PLAN-164", "plan id")
    require(m.get("source") == source(), "compositor/guest source mismatch")
    require(m.get("p163_manifest", {}).get("sha256") == P163_MANIFEST_SHA, "p163 manifest pin")
    require(m.get("aunix", {}).get("sha256", {}).get("root.raw") == ROOT_SHA, "Aunix root.raw pin")

    comp = m.get("compositor", {})
    needed = comp.get("needed", [])
    require("libc.so.6" in needed, f"missing libc.so.6 in needed={needed}")
    for forb in FORBIDDEN_LIBS:
        require(not any(forb in lib for lib in needed), f"forbidden dynamic dep {forb} in {needed}")

    for k in ("bin", "drm_client", "session164"):
        info = comp.get(k, {})
        p = plain(Path(info["path"]))
        require(sha(p) == info["sha256"] and p.stat().st_size == info["bytes"], f"compositor.{k} digest")

    ap = m.get("aunix", {}).get("payload", {})
    p_ap = plain(Path(ap["path"]))
    require(sha(p_ap) == ap["sha256"] and p_ap.stat().st_size == ap["bytes"], "aunix.payload digest")

    st = m.get("starryos", {})
    require(st.get("tgoskits_patch_count") == 0, "expected 0 upstream patches on StarryOS")
    require(st.get("bin", {}).get("sha256") == STARRY_BIN_SHA, "StarryOS bin pin")
    for k in ("bin", "rootfs_init"):
        info = st.get(k, {})
        p = plain(Path(info["path"]))
        require(sha(p) == info["sha256"] and p.stat().st_size == info["bytes"], f"starryos.{k} digest")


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
    require(kvm.get("present") is True, f"{r['label']}: kvm.present")
    require(kvm.get("enabled") is True, f"{r['label']}: kvm.enabled mismatch")
    require(replies.get("query-status", {}).get("status") == "running", f"{r['label']}: status not running")
    require(r.get("exe_sha") == ab.QEMU_SHA, f"{r['label']}: QEMU sha256")
    require(r.get("peer", [None])[0] == r.get("pid"), f"{r['label']}: peer pid")
    require(r.get("returncode") == 0 and not r.get("terminated"), f"{r['label']}: unclean exit")


def check_boot_base(d: Path, m_sha: str, label: str, mode: str, case: str, batch_id: str) -> tuple[dict, str]:
    r = read(d / "record.json")
    require(r.get("plan") == "PLAN-164" and r.get("label") == label, f"{label}: plan/label")
    require(r.get("mode") == mode and r.get("case") == case, f"{label}: mode/case")
    require(r.get("manifest") == m_sha and r.get("batch_id") == batch_id, f"{label}: manifest/batch")
    check_qmp(r)

    lim = LIMITS["aunix"] if mode == "aunix" else LIMITS["kvm_boot"]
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
    require(f"OS164_BEGIN nonce={tok} mode={case}" in txt, f"{label}: missing BEGIN")
    require(f"OS164_END nonce={tok} mode={case} rc=0" in txt, f"{label}: missing END")
    require("OS164_SESSION uid=1000 " in txt, f"{label}: not UID 1000")
    require("OS164_ERROR" not in txt and "OS164_COMP failed=" not in txt, f"{label}: guest or compositor error")
    require("cosmic-comp" not in txt and "weston" not in txt and "/dev/fb0" not in txt, f"{label}: forbidden legacy compositor or fb0")

    if mode == "aunix":
        require(r.get("base_before") == ROOT_SHA and r.get("base_after") == ROOT_SHA, "Aunix root.raw")
        require("OS164_RO_DENY ok=1 mode=aunix " in txt, "aunix RO deny")
        require(AUNIX_UNAME_RE.search(txt) is not None, "aunix uname")
    else:
        argv = r.get("argv", [])
        require("virt,gic-version=3,its=off" in argv, f"{label}: missing gic-version=3,its=off")
        require("kernel-irqchip=off" not in " ".join(argv), f"{label}: forbidden kernel-irqchip=off")
        require("-icount" not in argv, f"{label}: forbidden -icount on KVM")
        require("EARLY_UART_SELECTED phys=0x9000000 kind=Pl011" in txt, f"{label}: missing StarryOS early uart")
        require("arch = aarch64" in txt and "target = aarch64-unknown-none-softfloat" in txt, f"{label}: missing StarryOS banner")
        require(STARRY_UNAME_RE.search(txt) is not None, f"{label}: missing StarryOS uname")
        require("OS164_RO_DENY ok=1 mode=starryos " in txt, f"{label}: missing RO deny")
        require("ARCEOS_PANIC" not in txt, f"{label}: kernel panic")
    return r, txt


def _check_direct_phase(d: Path, r: dict, txt: str, label: str) -> dict:
    sl = _phase_slice(txt, "dir", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/dir: missing DRM/KMS atomic=1 ready")
    require(len(SCANOUT_TO_DIRECT_RE.findall(sl)) >= 2, f"{label}/dir: expected >=2 direct scanout transitions (initial + return)")
    require(SCANOUT_TO_COMP_RE.search(sl) is not None, f"{label}/dir: missing direct->composite popup fallback")
    require("OS164_STAGE phase=dir stage=idle_done" in sl, f"{label}/dir: missing idle_done")

    summ = _parse_summary(sl, f"{label}/dir")
    require(summ["direct_commits"] >= 2, f"{label}/dir: direct_commits={summ['direct_commits']} < 2")
    require(summ["atomic_tests"] >= 2, f"{label}/dir: atomic_tests={summ['atomic_tests']} < 2")
    require(summ["composite_commits"] >= 1, f"{label}/dir: composite_commits < 1")
    require(summ["idle_wakes"] >= 4, f"{label}/dir: idle_wakes={summ['idle_wakes']} < 4")
    require(summ["idle_commits"] == 0, f"{label}/dir: idle_commits={summ['idle_commits']} != 0")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    fs_open = _full_digest(cap["dir_fs_open"], f"{label}/dir_fs_open")
    fs_popup = _full_digest(cap["dir_fs_popup"], f"{label}/dir_fs_popup")
    fs_ret = _full_digest(cap["dir_fs_returned"], f"{label}/dir_fs_returned")
    require(fs_popup != fs_open, f"{label}/dir: popup did not alter framebuffer")
    require(fs_ret == fs_open, f"{label}/dir: returned direct scanout pixel mismatch")
    return dict(fs_open=fs_open, fs_popup=fs_popup, summary=summ)


def _check_fc_phase(d: Path, r: dict, txt: str, label: str, expected_fs_open: str) -> dict:
    sl = _phase_slice(txt, "fc", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/fc: missing DRM/KMS atomic=1 ready")
    require("force_composite=1" in sl, f"{label}/fc: missing force_composite=1")
    summ = _parse_summary(sl, f"{label}/fc")
    require(summ["direct_commits"] == 0, f"{label}/fc: direct_commits={summ['direct_commits']} != 0 on --force-composite")
    require(summ["atomic_tests"] == 0, f"{label}/fc: atomic_tests={summ['atomic_tests']} != 0 on --force-composite")
    require(summ["composite_commits"] >= 1, f"{label}/fc: composite_commits < 1")
    require(summ["idle_commits"] == 0, f"{label}/fc: idle_commits != 0")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    fc_open = _full_digest(cap["fc_fs_open"], f"{label}/fc_fs_open")
    require(fc_open == expected_fs_open, f"{label}/fc: direct vs force-composite pixel mismatch")
    return dict(fc_open=fc_open, summary=summ)


def _check_boot1_phase(d: Path, r: dict, txt: str, label: str, mode: str, pnonce: str, rootfs_init_sha: str) -> dict:
    sl = _phase_slice(txt, "boot1", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/b1: missing DRM/KMS atomic=1 ready")

    m_rq = AUTO_RQ_RE.search(sl)
    require(m_rq is not None, f"{label}/b1: missing auto-RQHost spawn")
    rq_ms = int(m_rq.group(2))
    require(rq_ms <= LIMITS["rq_listen_ms"], f"{label}/b1: auto-RQHost listen {rq_ms}ms > {LIMITS['rq_listen_ms']}ms")

    m_ad = ADOPT_SUM_RE.search(sl)
    require(
        m_ad and int(m_ad.group(1)) == 0 and int(m_ad.group(2)) >= 1 and int(m_ad.group(3)) == 0,
        f"{label}/b1: adopt descendant reap failed",
    )

    # Fault isolation: SIGKILL of Slot 2 sacrificial client cleanly disconnects and leaves 2 windows intact
    require("OS164_CRASH stage=killed " in sl and "sig=9" in sl, f"{label}/b1: missing SIGKILL crash marker")
    require(UNMAP_DISCONN_RE.search(sl) is not None, f"{label}/b1: missing slot=2 reason=disconnect remaining=2")
    summ = _parse_summary(sl, f"{label}/b1")
    require(summ["client_disconnects"] >= 1, f"{label}/b1: client_disconnects == 0")
    require(summ["idle_commits"] == 0, f"{label}/b1: idle_commits != 0")

    require(any(int(s) == 1 for _, s, _ in COMP_FOCUS_RE.findall(sl)), f"{label}/b1: missing focus switch to slot 1")
    require("OS164_STAGE phase=boot1 stage=counter_closed " in sl, f"{label}/b1: missing counter_closed")
    require("OS164_STAGE phase=boot1 stage=notes_closed " in sl, f"{label}/b1: missing notes_closed")
    require(f"OS162_NOTES saved rev=2 nonce={pnonce} " in sl, f"{label}/b1: missing notes saved rev=2")
    require(f"OS162_NOTES saved rev=3 nonce={pnonce} " in sl, f"{label}/b1: missing notes saved rev=3")
    require(f"OS164_PERSIST_SAVED rev=3 nonce={pnonce} " in sl, f"{label}/b1: missing persist saved rev=3")

    if mode != "aunix":
        require(r.get("data_before_sha") == rootfs_init_sha, f"{label}/b1: did not start from rootfs-init.img")
        require(r.get("data_after_sha") and r["data_after_sha"] != r["data_before_sha"], f"{label}/b1: NVMe ext4 disk unchanged")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["b1_slot0"]
    w1 = r["windows"]["b1_slot1"]
    w2 = r["windows"]["b1_slot2"]
    require(w0["x"] + w0["w"] <= w1["x"], f"{label}/b1: slot0/slot1 overlap")
    require(w2["y"] - 26 >= w0["y"] + w0["h"] and w2["y"] - 26 >= w1["y"] + w1["h"], f"{label}/b1: slot2 overlaps top row")

    # Before & after SIGKILL: Slot 2 rendered then erased; Counter & NotesPad pixels undisturbed!
    c0_pre = _crop_digest(cap["b1_crash_mapped"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_pre:c")
    n0_pre = _crop_digest(cap["b1_crash_mapped"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_pre:n")
    _crop_digest(cap["b1_crash_mapped"], w2["x"], w2["y"], w2["w"], w2["h"], f"{label}/b1_pre:crash")

    _check_rect_blank(cap["b1_after_crash"], w2["x"], max(0, w2["y"] - 26), w2["w"], w2["h"] + 26, f"{label}/b1_post:crash")
    c0 = _crop_digest(cap["b1_after_crash"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_post:c")
    n0 = _crop_digest(cap["b1_after_crash"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_post:n")
    require(c0 == c0_pre and n0 == n0_pre, f"{label}/b1: surviving windows disturbed by SIGKILL crash")

    c1 = _crop_digest(cap["b1_counter_1"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_c1")
    c2 = _crop_digest(cap["b1_counter_2"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_c2")
    require(len({c0, c1, c2}) == 3, f"{label}/b1: Counter 0/1/2 not distinct")

    c2_still = _crop_digest(cap["b1_both_interacted"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b1_inter:c")
    n2 = _crop_digest(cap["b1_both_interacted"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_inter:n")
    require(c2_still == c2, f"{label}/b1: Counter disturbed during NotesPad interaction")
    require(n2 != n0, f"{label}/b1: NotesPad rev=2 == rev=0")

    _check_rect_blank(cap["b1_counter_closed"], w0["x"], max(0, w0["y"] - 26), w0["w"], w0["h"] + 26, f"{label}/b1_closed:c")
    n2_still = _crop_digest(cap["b1_counter_closed"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_closed:n")
    require(n2_still == n2, f"{label}/b1: NotesPad disturbed on Counter close")

    n3 = _crop_digest(cap["b1_notes_rev3"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b1_rev3:n")
    require(n3 != n2 and n3 != n0, f"{label}/b1: NotesPad rev=3 not distinct")
    _check_full_blank(cap["b1_all_closed"], f"{label}/b1_all_closed")
    return dict(rq_listen_ms=rq_ms, c0=c0, c1=c1, c2=c2, n0=n0, n2=n2, n3=n3, summary=summ)


def _check_boot2_phase(d: Path, r: dict, txt: str, label: str, pnonce: str, expected_n3: str) -> dict:
    sl = _phase_slice(txt, "boot2", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/b2: missing DRM/KMS atomic=1 ready")
    require(f"OS164_PERSIST_VERIFY ok=1 rev=3 nonce={pnonce} " in sl, f"{label}/b2: missing persist verify")
    require(f"OS162_NOTES loaded rev=3 nonce={pnonce} " in sl, f"{label}/b2: missing notes loaded rev=3")
    summ = _parse_summary(sl, f"{label}/b2")
    require(summ["idle_commits"] == 0, f"{label}/b2: idle_commits != 0")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["b2_slot0"]
    w1 = r["windows"]["b2_slot1"]
    require(w0["x"] + w0["w"] <= w1["x"], f"{label}/b2: windows overlap")

    c0 = _crop_digest(cap["b2_both_open"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/b2_open:c")
    n3_reb = _crop_digest(cap["b2_both_open"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/b2_open:n")
    require(n3_reb == expected_n3, f"{label}/b2: reboot NotesPad rev=3 pixel mismatch vs Boot 1")
    _check_full_blank(cap["b2_all_closed"], f"{label}/b2_all_closed")
    return dict(c0=c0, n3=n3_reb, summary=summ)


def verify_suite(manifest_path: Path, run_dir: Path, *, verify_manifest: bool = True) -> dict:
    m_path = plain(manifest_path)
    m_sha = sha(m_path)
    m = load(m_path)
    if verify_manifest:
        check_manifest(m)

    summary = read(run_dir / "summary.json")
    require(summary.get("plan") == "PLAN-164" and summary.get("manifest") == m_sha, "summary manifest mismatch")
    batch_id = summary["batch_id"]
    rootfs_init_sha = m["starryos"]["rootfs_init"]["sha256"]
    require(summary.get("rootfs_init_sha") == rootfs_init_sha, "summary rootfs_init_sha mismatch")
    require(summary.get("compositor_sha") == m["compositor"]["bin"]["sha256"], "summary compositor_sha mismatch")

    pids, tokens = set(), set()
    recs, txts = {}, {}
    for label, mode, case in BOOT_SPECS:
        r, txt = check_boot_base(run_dir / label, m_sha, label, mode, case, batch_id)
        require(r["pid"] not in pids, f"{label}: duplicate QEMU pid {r['pid']}")
        require(r["token"] not in tokens, f"{label}: duplicate token {r['token']}")
        pids.add(r["pid"])
        tokens.add(r["token"])
        recs[label] = r
        txts[label] = txt

    # 1. Aunix ARM64 KVM ground truth (all 4 phases on Linux 6.18 /dev/dri/card0)
    a_r, a_txt = recs["aunix"], txts["aunix"]
    a_dir = _check_direct_phase(run_dir / "aunix", a_r, a_txt, "aunix")
    a_fc = _check_fc_phase(run_dir / "aunix", a_r, a_txt, "aunix", a_dir["fs_open"])
    a_b1 = _check_boot1_phase(run_dir / "aunix", a_r, a_txt, "aunix", "aunix", a_r["persist_nonce"], rootfs_init_sha)
    a_b2 = _check_boot2_phase(run_dir / "aunix", a_r, a_txt, "aunix", a_r["persist_nonce"], a_b1["n3"])

    # 2. StarryOS ARM64 KVM Direct Scanout & Force-Composite control (pixel-exact vs Aunix!)
    s_dir = _check_direct_phase(run_dir / "starry_direct", recs["starry_direct"], txts["starry_direct"], "starry_direct")
    s_fc = _check_fc_phase(run_dir / "starry_force_comp", recs["starry_force_comp"], txts["starry_force_comp"], "starry_force_comp", s_dir["fs_open"])
    require(s_dir["fs_open"] == a_dir["fs_open"], "starry_direct fs_open pixel mismatch vs Aunix DRM/KMS")
    require(s_fc["fc_open"] == a_fc["fc_open"], "starry_force_comp pixel mismatch vs Aunix DRM/KMS")

    # 3. StarryOS ARM64 KVM Round 1 & Round 2 persistent + SIGKILL fault-isolation pairs
    pair_metrics = {}
    pnonces = {a_r["persist_nonce"]}
    for pname, b1_lbl, b2_lbl in (
        ("starry_r1", "starry_r1_boot1", "starry_r1_boot2"),
        ("starry_r2", "starry_r2_boot1", "starry_r2_boot2"),
    ):
        r1, t1 = recs[b1_lbl], txts[b1_lbl]
        r2, t2 = recs[b2_lbl], txts[b2_lbl]
        pn = r1["persist_nonce"]
        require(pn == r2["persist_nonce"], f"{pname}: persist_nonce mismatch between boot1 and boot2")
        require(pn not in pnonces, f"{pname}: duplicate persist_nonce {pn}")
        pnonces.add(pn)

        require(
            r2["data_before_sha"] == r1["data_after_sha"],
            f"{pname}: boot2 did not mount boot1 persisted NVMe disk",
        )

        m1 = _check_boot1_phase(run_dir / b1_lbl, r1, t1, b1_lbl, "kvm", pn, rootfs_init_sha)
        m2 = _check_boot2_phase(run_dir / b2_lbl, r2, t2, b2_lbl, pn, m1["n3"])
        require(m1["n3"] == a_b1["n3"], f"{pname}: NotesPad rev=3 pixel mismatch vs Aunix ground truth")
        require(m2["n3"] == a_b2["n3"], f"{pname}: reboot NotesPad rev=3 pixel mismatch vs Aunix")
        require(m2["c0"] == a_b2["c0"], f"{pname}: reboot Counter 0 pixel mismatch vs Aunix")
        pair_metrics[pname] = dict(
            rq_listen_ms=m1["rq_listen_ms"],
            b1_total_s=r1["total_seconds"],
            b2_total_s=r2["total_seconds"],
            client_disconnects=m1["summary"]["client_disconnects"],
        )

    return dict(
        plan="PLAN-164",
        boots=len(BOOT_SPECS),
        unique_pids=len(pids),
        unique_tokens=len(tokens),
        compositor_sha=m["compositor"]["bin"]["sha256"],
        aunix_direct=a_dir["summary"],
        aunix_fc=a_fc["summary"],
        aunix_rq_ms=a_b1["rq_listen_ms"],
        starry_direct=s_dir["summary"],
        starry_fc=s_fc["summary"],
        pairs=pair_metrics,
        suite_total_s=summary["total_seconds"],
    )


def main():
    ap = argparse.ArgumentParser(description="PLAN-164 offline build-free verifier")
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
