"""PLAN-165 offline build-free verifier for Track 2 Phase 2 DRM/KMS compositor."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

from PIL import Image

from profile165 import (
    BG_RGB, EXPECTED_TYPED_TEXT, HEIGHT, LIMITS, P163_MANIFEST_SHA, ROOT_SHA,
    STARRY_BIN_SHA, WIDTH, ab, load, plain, read, require, scope, sha, source,
)

DRM_READY_RE = re.compile(
    r"OS164_COMP drm_ready dev=/dev/dri/card0 conn=(\d+) crtc=(\d+) plane=(\d+) mode=1024x600 atomic=1"
)
PLANES_RE = re.compile(
    r"OS165_COMP planes primary=(\d+) cursor=(\d+) overlay=(\d+) prime_cap=(\d+)"
)
COMP164_SUM_RE = re.compile(
    r"OS164_COMP summary direct_commits=(\d+) composite_commits=(\d+) "
    r"atomic_tests=(\d+) atomic_fallbacks=(\d+) page_flips=(\d+) "
    r"idle_wakes=(\d+) idle_commits=(\d+) client_disconnects=(\d+)"
)
COMP165_SUM_RE = re.compile(
    r"OS165_COMP summary dmabuf_imports=(\d+) dmabuf_direct_commits=(\d+) "
    r"hw_cursor_commits=(\d+) sw_cursor_fallbacks=(\d+) dpms_sleeps=(\d+) "
    r"dpms_wakes=(\d+) dpms_sleep_commits=(\d+) translucent_fs_rejects=(\d+) "
    r"clipboard_transfers=(\d+)"
)
SCANOUT_DMABUF_RE = re.compile(
    r"OS164_COMP scanout_change from=(?:none|composite) to=dmabuf_direct fb=(\d+) atomic_test=1"
)
SCANOUT_DMABUF_FALLBACK_RE = re.compile(
    r"OS164_COMP scanout_change from=dmabuf_direct to=composite fb=(\d+) atomic_test=0"
)
SCANOUT_TO_DIRECT_RE = re.compile(
    r"OS164_COMP scanout_change from=(?:none|composite) to=direct fb=(\d+) atomic_test=1"
)
STARRY_UNAME_RE = re.compile(
    r"OS165_UNAME sysname=Linux nodename=starry release=([0-9.]+) machine=aarch64"
)
AUNIX_UNAME_RE = re.compile(
    r"OS165_UNAME sysname=Linux nodename=\S+ release=6\.\d+\S* machine=aarch64"
)

FORBIDDEN_LIBS = (
    "libwayland", "libdrm", "libgbm", "libseat", "libinput", "libxkbcommon", "libcosmic", "weston",
)

BOOT_SPECS = (
    ("aunix", "aunix", "linux"),
    ("starry_xkb_clip", "kvm", "xkb_clip"),
    ("starry_dmabuf_dir", "kvm", "dmabuf_dir"),
    ("starry_dmabuf_fc", "kvm", "dmabuf_fc"),
    ("starry_alpha_gate", "kvm", "alpha_gate"),
    ("starry_dpms", "kvm", "dpms"),
)


def _phase_slice(txt: str, phase: str, label: str) -> str:
    b_tag = f"OS165_PHASE begin={phase} "
    e_tag = f"OS165_PHASE end={phase} rc=0"
    i0 = txt.find(b_tag)
    require(i0 >= 0, f"{label}: missing {b_tag}")
    i1 = txt.find(e_tag, i0)
    require(i1 > i0, f"{label}: missing {e_tag}")
    return txt[i0 : i1 + len(e_tag)]


def _parse_summaries(sl: str, ctx: str) -> tuple[dict, dict, dict]:
    mp = PLANES_RE.search(sl)
    require(mp is not None, f"{ctx}: missing OS165_COMP planes")
    planes = dict(primary=int(mp.group(1)), cursor=int(mp.group(2)), overlay=int(mp.group(3)), prime_cap=int(mp.group(4)))

    m1 = COMP164_SUM_RE.search(sl)
    require(m1 is not None, f"{ctx}: missing OS164_COMP summary")
    s164 = dict(
        direct_commits=int(m1.group(1)),
        composite_commits=int(m1.group(2)),
        atomic_tests=int(m1.group(3)),
        atomic_fallbacks=int(m1.group(4)),
        page_flips=int(m1.group(5)),
        idle_wakes=int(m1.group(6)),
        idle_commits=int(m1.group(7)),
        client_disconnects=int(m1.group(8)),
    )
    m2 = COMP165_SUM_RE.search(sl)
    require(m2 is not None, f"{ctx}: missing OS165_COMP summary")
    s165 = dict(
        dmabuf_imports=int(m2.group(1)),
        dmabuf_direct_commits=int(m2.group(2)),
        hw_cursor_commits=int(m2.group(3)),
        sw_cursor_fallbacks=int(m2.group(4)),
        dpms_sleeps=int(m2.group(5)),
        dpms_wakes=int(m2.group(6)),
        dpms_sleep_commits=int(m2.group(7)),
        translucent_fs_rejects=int(m2.group(8)),
        clipboard_transfers=int(m2.group(9)),
    )
    return planes, s164, s165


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
        crop = rgb.crop((ox + 8, oy + 8, ox + w - 8, oy + h - 8))
        return hashlib.sha256(crop.tobytes()).hexdigest()


def check_manifest(m: dict):
    require(m.get("plan") == "PLAN-165", "plan id")
    require(m.get("source") == source(), "compositor/guest source mismatch")
    require(m.get("p163_manifest", {}).get("sha256") == P163_MANIFEST_SHA, "p163 manifest pin")
    require(m.get("aunix", {}).get("sha256", {}).get("root.raw") == ROOT_SHA, "Aunix root.raw pin")

    comp = m.get("compositor", {})
    needed = comp.get("needed", [])
    require("libc.so.6" in needed, f"missing libc.so.6 in needed={needed}")
    for forb in FORBIDDEN_LIBS:
        require(not any(forb in lib for lib in needed), f"forbidden dynamic dep {forb} in {needed}")

    for k in ("bin", "drm_client", "text_clip_client", "dmabuf_client", "alpha_client", "session165"):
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
    require(r.get("plan") == "PLAN-165" and r.get("label") == label, f"{label}: plan/label")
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
    require(f"OS165_BEGIN nonce={tok} mode={case}" in txt, f"{label}: missing BEGIN")
    require(f"OS165_END nonce={tok} mode={case} rc=0" in txt, f"{label}: missing END")
    require("OS165_SESSION uid=1000 " in txt, f"{label}: not UID 1000")
    require("OS165_ERROR" not in txt and "OS164_COMP failed=" not in txt, f"{label}: guest or compositor error")
    require("cosmic-comp" not in txt and "weston" not in txt and "/dev/fb0" not in txt, f"{label}: forbidden legacy compositor or fb0")

    if mode == "aunix":
        require(r.get("base_before") == ROOT_SHA and r.get("base_after") == ROOT_SHA, "Aunix root.raw")
        require("OS165_RO_DENY ok=1 mode=aunix " in txt, "aunix RO deny")
        require(AUNIX_UNAME_RE.search(txt) is not None, "aunix uname")
    else:
        argv = r.get("argv", [])
        require("virt,gic-version=3,its=off" in argv, f"{label}: missing gic-version=3,its=off")
        require("kernel-irqchip=off" not in " ".join(argv), f"{label}: forbidden kernel-irqchip=off")
        require("-icount" not in argv, f"{label}: forbidden -icount on KVM")
        require("EARLY_UART_SELECTED phys=0x9000000 kind=Pl011" in txt, f"{label}: missing StarryOS early uart")
        require("arch = aarch64" in txt and "target = aarch64-unknown-none-softfloat" in txt, f"{label}: missing StarryOS banner")
        require(STARRY_UNAME_RE.search(txt) is not None, f"{label}: missing StarryOS uname")
        require("OS165_RO_DENY ok=1 mode=starryos " in txt, f"{label}: missing RO deny")
        require("ARCEOS_PANIC" not in txt, f"{label}: kernel panic")
    return r, txt


def _check_xkb_clip(d: Path, r: dict, txt: str, label: str) -> dict:
    sl = _phase_slice(txt, "xkb_clip", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/xkb: missing DRM/KMS atomic=1")
    planes, s164, s165 = _parse_summaries(sl, f"{label}/xkb")
    require(planes["prime_cap"] & 3 == 3, f"{label}/xkb: expected prime_cap IMPORT|EXPORT")
    if planes["cursor"] == 0:
        require(s165["sw_cursor_fallbacks"] >= 1, f"{label}/xkb: expected sw_cursor_fallbacks >= 1 on 1-plane GPU")
    require(s164["idle_commits"] == 0, f"{label}/xkb: idle_commits != 0")

    require("OS165_XKB keymap_ok=1 role=sender " in sl, f"{label}/xkb: sender XKB keymap failed")
    require("OS165_XKB keymap_ok=1 role=receiver " in sl, f"{label}/xkb: receiver XKB keymap failed")
    require(
        f"OS165_XKB typed role=sender len={len(EXPECTED_TYPED_TEXT)} text={EXPECTED_TYPED_TEXT}" in sl,
        f"{label}/xkb: XKB decoded text mismatch",
    )
    require(f"OS165_CLIP published role=sender text={EXPECTED_TYPED_TEXT}" in sl, f"{label}/xkb: clipboard not published")
    require("OS165_COMP clipboard_transfer mime=text/plain;charset=utf-8 " in sl, f"{label}/xkb: missing compositor clipboard transfer")
    require(f"OS165_CLIP sent role=sender mime=text/plain;charset=utf-8 len={len(EXPECTED_TYPED_TEXT)}" in sl, f"{label}/xkb: sender pipe write missing")
    require(
        f"OS165_CLIP received role=receiver mime=text/plain;charset=utf-8 len={len(EXPECTED_TYPED_TEXT)} text={EXPECTED_TYPED_TEXT}" in sl,
        f"{label}/xkb: receiver clipboard text mismatch",
    )
    require(s165["clipboard_transfers"] >= 1, f"{label}/xkb: clipboard_transfers == 0")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    w0 = r["windows"]["xkb_slot0"]
    w1 = r["windows"]["xkb_slot1"]
    a_pre = _crop_digest(cap["xkb_initial"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/xkb_init:a")
    b_pre = _crop_digest(cap["xkb_initial"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/xkb_init:b")
    a_post = _crop_digest(cap["xkb_received"], w0["x"], w0["y"], w0["w"], w0["h"], f"{label}/xkb_recv:a")
    b_post = _crop_digest(cap["xkb_received"], w1["x"], w1["y"], w1["w"], w1["h"], f"{label}/xkb_recv:b")
    require(a_post != a_pre and b_post != b_pre, f"{label}/xkb: sender/receiver windows did not repaint on clipboard completion")
    return dict(planes=planes, s165=s165, b_post=b_post)


def _check_dmabuf_dir(d: Path, r: dict, txt: str, label: str) -> dict:
    sl = _phase_slice(txt, "dmabuf_dir", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/dmabuf_dir: missing DRM/KMS atomic=1")
    planes, s164, s165 = _parse_summaries(sl, f"{label}/dmabuf_dir")
    require(planes["prime_cap"] & 3 == 3, f"{label}/dmabuf_dir: prime_cap != 3")
    require("OS165_COMP dmabuf_import " in sl, f"{label}/dmabuf_dir: missing dmabuf_import")
    require(len(SCANOUT_DMABUF_RE.findall(sl)) >= 2, f"{label}/dmabuf_dir: expected >=2 dmabuf_direct transitions")
    require(SCANOUT_DMABUF_FALLBACK_RE.search(sl) is not None, f"{label}/dmabuf_dir: missing dmabuf_direct->composite fallback")
    require("OS165_STAGE phase=dmabuf_dir stage=idle_done" in sl, f"{label}/dmabuf_dir: missing idle_done")

    require(s165["dmabuf_imports"] >= 1, f"{label}/dmabuf_dir: dmabuf_imports == 0")
    require(s165["dmabuf_direct_commits"] >= 2, f"{label}/dmabuf_dir: dmabuf_direct_commits < 2")
    require(s164["atomic_tests"] >= 2, f"{label}/dmabuf_dir: atomic_tests < 2")
    require(s164["composite_commits"] >= 1, f"{label}/dmabuf_dir: composite_commits < 1")
    require(s164["idle_wakes"] >= 4 and s164["idle_commits"] == 0, f"{label}/dmabuf_dir: idle_commits != 0")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    fs_open = _full_digest(cap["dmabuf_dir_open"], f"{label}/dmabuf_dir_open")
    fs_pop = _full_digest(cap["dmabuf_dir_popup"], f"{label}/dmabuf_dir_popup")
    fs_ret = _full_digest(cap["dmabuf_dir_returned"], f"{label}/dmabuf_dir_returned")
    require(fs_pop != fs_open, f"{label}/dmabuf_dir: popup did not alter framebuffer")
    require(fs_ret == fs_open, f"{label}/dmabuf_dir: returned dmabuf_direct pixel mismatch")
    return dict(fs_open=fs_open, s164=s164, s165=s165)


def _check_dmabuf_fc(d: Path, r: dict, txt: str, label: str, expected_open: str) -> dict:
    sl = _phase_slice(txt, "dmabuf_fc", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/dmabuf_fc: missing DRM/KMS atomic=1")
    require("force_composite=1" in sl, f"{label}/dmabuf_fc: missing force_composite=1")
    _, s164, s165 = _parse_summaries(sl, f"{label}/dmabuf_fc")
    require(s165["dmabuf_imports"] >= 1, f"{label}/dmabuf_fc: dmabuf_imports == 0")
    require(s165["dmabuf_direct_commits"] == 0, f"{label}/dmabuf_fc: dmabuf_direct_commits != 0 on --force-composite")
    require(s164["direct_commits"] == 0 and s164["atomic_tests"] == 0, f"{label}/dmabuf_fc: direct_commits != 0 on --force-composite")
    require(s164["composite_commits"] >= 1 and s164["idle_commits"] == 0, f"{label}/dmabuf_fc: composite/idle invalid")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    fc_open = _full_digest(cap["dmabuf_fc_open"], f"{label}/dmabuf_fc_open")
    require(fc_open == expected_open, f"{label}/dmabuf_fc: dmabuf direct vs force-composite pixel mismatch")
    return dict(fc_open=fc_open, s164=s164, s165=s165)


def _check_alpha_gate(d: Path, r: dict, txt: str, label: str) -> dict:
    sl = _phase_slice(txt, "alpha_gate", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/alpha: missing DRM/KMS atomic=1")
    _, s164, s165 = _parse_summaries(sl, f"{label}/alpha")
    require("OS165_ALPHA stage=translucent " in sl, f"{label}/alpha: missing translucent stage")
    require("OS165_COMP scanout_reject " in sl and "reason=translucent_fullscreen" in sl, f"{label}/alpha: translucent fullscreen was not rejected")
    require("OS165_ALPHA stage=opaque_region_set " in sl, f"{label}/alpha: missing opaque_region_set stage")
    require(SCANOUT_TO_DIRECT_RE.search(sl) is not None, f"{label}/alpha: did not transition to direct after set_opaque_region")
    require(s165["translucent_fs_rejects"] >= 1, f"{label}/alpha: translucent_fs_rejects == 0")
    require(s164["direct_commits"] >= 1 and s164["atomic_tests"] >= 1, f"{label}/alpha: direct_commits == 0 after opaque_region")
    require(s164["idle_commits"] == 0, f"{label}/alpha: idle_commits != 0")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    p_trans = _full_digest(cap["alpha_translucent"], f"{label}/alpha_translucent")
    p_opaque = _full_digest(cap["alpha_opaque"], f"{label}/alpha_opaque")
    require(p_trans != p_opaque, f"{label}/alpha: translucent and opaque framebuffers identical")
    return dict(p_trans=p_trans, p_opaque=p_opaque, s164=s164, s165=s165)


def _check_dpms(d: Path, r: dict, txt: str, label: str, expected_dmabuf: str) -> dict:
    sl = _phase_slice(txt, "dpms", label)
    require(DRM_READY_RE.search(sl) is not None, f"{label}/dpms: missing DRM/KMS atomic=1")
    _, s164, s165 = _parse_summaries(sl, f"{label}/dpms")
    require("OS165_COMP dpms state=off active=0" in sl, f"{label}/dpms: missing atomic DPMS off")
    require("OS165_COMP dpms state=on active=1" in sl, f"{label}/dpms: missing atomic DPMS on")
    require(s165["dpms_sleeps"] >= 1 and s165["dpms_wakes"] >= 1, f"{label}/dpms: sleep/wake counter zero")
    require(s165["dpms_sleep_commits"] == 0, f"{label}/dpms: dpms_sleep_commits != 0 during sleep")
    require(s165["dmabuf_direct_commits"] >= 2, f"{label}/dpms: expected direct scanout before and after wake")
    require(s164["idle_commits"] == 0, f"{label}/dpms: idle_commits != 0")

    ev_txt = (d / "qmp_events.jsonl").read_text("utf-8", "replace")
    require('"f11"' in ev_txt and '"f12"' in ev_txt, f"{label}/dpms: missing QMP F11/F12 hardware key events")

    cap = {c["step"]: d / c["path"] for c in r["captures"]}
    p_before = _full_digest(cap["dpms_before"], f"{label}/dpms_before")
    p_after = _full_digest(cap["dpms_after"], f"{label}/dpms_after")
    require(p_before == expected_dmabuf, f"{label}/dpms: before_sleep mismatch vs dmabuf scene")
    require(p_after == p_before, f"{label}/dpms: wake framebuffer pixel mismatch vs before_sleep")
    return dict(p_before=p_before, p_after=p_after, s165=s165)


def verify_suite(manifest_path: Path, run_dir: Path, *, verify_manifest: bool = True) -> dict:
    m_path = plain(manifest_path)
    m_sha = sha(m_path)
    m = load(m_path)
    if verify_manifest:
        check_manifest(m)

    summary = read(run_dir / "summary.json")
    require(summary.get("plan") == "PLAN-165" and summary.get("manifest") == m_sha, "summary manifest mismatch")
    batch_id = summary["batch_id"]
    require(summary.get("compositor_sha") == m["compositor"]["bin"]["sha256"], "summary compositor_sha mismatch")
    require(summary.get("rootfs_init_sha") == m["starryos"]["rootfs_init"]["sha256"], "summary rootfs_init_sha mismatch")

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

    # 1. Aunix ARM64 KVM ground truth (Linux 6.18 /dev/dri/card0)
    ar, at = recs["aunix"], txts["aunix"]
    a_xkb = _check_xkb_clip(run_dir / "aunix", ar, at, "aunix")
    a_db = _check_dmabuf_dir(run_dir / "aunix", ar, at, "aunix")
    a_fc = _check_dmabuf_fc(run_dir / "aunix", ar, at, "aunix", a_db["fs_open"])
    a_al = _check_alpha_gate(run_dir / "aunix", ar, at, "aunix")
    a_dp = _check_dpms(run_dir / "aunix", ar, at, "aunix", a_db["fs_open"])

    # 2. StarryOS ARM64 KVM (zero-patch tgoskits@79fe5091 /dev/dri/card0) + cross-kernel pixel parity
    s_xkb = _check_xkb_clip(run_dir / "starry_xkb_clip", recs["starry_xkb_clip"], txts["starry_xkb_clip"], "starry_xkb_clip")
    s_db = _check_dmabuf_dir(run_dir / "starry_dmabuf_dir", recs["starry_dmabuf_dir"], txts["starry_dmabuf_dir"], "starry_dmabuf_dir")
    s_fc = _check_dmabuf_fc(run_dir / "starry_dmabuf_fc", recs["starry_dmabuf_fc"], txts["starry_dmabuf_fc"], "starry_dmabuf_fc", s_db["fs_open"])
    s_al = _check_alpha_gate(run_dir / "starry_alpha_gate", recs["starry_alpha_gate"], txts["starry_alpha_gate"], "starry_alpha_gate")
    s_dp = _check_dpms(run_dir / "starry_dpms", recs["starry_dpms"], txts["starry_dpms"], "starry_dpms", s_db["fs_open"])

    require(s_db["fs_open"] == a_db["fs_open"], "starry dmabuf_direct pixel mismatch vs Aunix DRM/KMS")
    require(s_fc["fc_open"] == a_fc["fc_open"], "starry dmabuf_fc pixel mismatch vs Aunix DRM/KMS")
    require(s_al["p_trans"] == a_al["p_trans"], "starry alpha_translucent pixel mismatch vs Aunix")
    require(s_al["p_opaque"] == a_al["p_opaque"], "starry alpha_opaque pixel mismatch vs Aunix")
    require(s_dp["p_after"] == a_dp["p_after"], "starry dpms wake pixel mismatch vs Aunix")

    return dict(
        plan="PLAN-165",
        boots=len(BOOT_SPECS),
        unique_pids=len(pids),
        unique_tokens=len(tokens),
        compositor_sha=m["compositor"]["bin"]["sha256"],
        aunix_planes=a_xkb["planes"],
        starry_planes=s_xkb["planes"],
        aunix_dmabuf=a_db["s165"],
        starry_dmabuf=s_db["s165"],
        aunix_dpms=a_dp["s165"],
        starry_dpms=s_dp["s165"],
        aunix_alpha_rejects=a_al["s165"]["translucent_fs_rejects"],
        starry_alpha_rejects=s_al["s165"]["translucent_fs_rejects"],
        aunix_clip_transfers=a_xkb["s165"]["clipboard_transfers"],
        starry_clip_transfers=s_xkb["s165"]["clipboard_transfers"],
        suite_total_s=summary["total_seconds"],
    )


def main():
    ap = argparse.ArgumentParser(description="PLAN-165 offline build-free verifier")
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
