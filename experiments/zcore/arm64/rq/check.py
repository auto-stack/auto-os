"""PLAN-160 (K-05 E) offline build-free verifier for manifest, Aunix, TCG, KVM cases, and formal suite."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

from PIL import Image

from profile160 import (
    FORBIDDEN_X11, HEIGHT, HELLO_SHA, HERE, KVM_CASES, LD, LIMITS, LOCK_153,
    P, P159_BAD_COUNTER_SHA, P159_COMPOSITOR_SHA, P159_COUNTER_SHA,
    P159_MANIFEST_SHA, PINNED_SRC, ROOT_SHA, TCG_CASES, WIDTH, ab, load,
    plain, read, require, scope, sha, source,
)
import kernel as k160

FRAME_RE = re.compile(
    r"OS159_DISPLAY frame=(\d+) pid=([1-9]\d*) uid=(\d+) x=(\d+) y=(\d+) "
    r"width=(\d+) height=(\d+) close=(\d+),(\d+)"
)
BUTTON_RE = re.compile(r"OS159_DISPLAY button=([01]) x=(\d+) y=(\d+)")
AUTO_RQ_RE = re.compile(
    r"\[auto-os-launch\] rqhost session host absent; spawned \S+ pid=([1-9]\d*) listening after (\d+)ms"
)
LAUNCH_SPAWN_RE = re.compile(
    r"\[auto-os-launch\] spawned launcher_pid=([1-9]\d*) child_pid=([1-9]\d*) app_id=counter render_mode=(independent|rq)\b"
)
ADOPT_REAP_RE = re.compile(
    r"OS160_ADOPT reap pid=([1-9]\d*) status=(\d+) rc=(\d+) role=(child|descendant)"
)
ADOPT_SUM_RE = re.compile(
    r"OS160_ADOPT done direct_rc=(\d+) descendants=(\d+) bad_desc=(\d+)"
)
OSC_VT_RE = re.compile(r"^(?:\x1b\[[!0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\))*")
SGR_RE = re.compile(r"\x1b\[[0-9;]*m")

BG_RGB = (0x18, 0x25, 0x38)
REQUIRED_ELFS = (
    "adopt", "ipc_probe", "session", "compositor",
    "auto-ui-tool", "ui-desktop", "autonix-counter",
)


def check_manifest(m: dict, *, require_zcore: bool = True, development: bool = False):
    require(m.get("plan") == 160, "plan id")
    require(m.get("prior_153") == LOCK_153, "prior_153 pin")
    require(m.get("prior_159") == P159_MANIFEST_SHA, "prior_159 pin")
    require(m.get("pinned_src") == PINNED_SRC, "pinned source commits")
    require(m.get("limits") == LIMITS, "timing limits")
    require(m.get("hello", {}).get("sha256") == HELLO_SHA, "hello sha256")
    require(m.get("aunix", {}).get("sha256", {}).get("root.raw") == ROOT_SHA, "Aunix root.raw pin")
    m_sources = m.get("sources", {})
    expected_src = source()
    require(set(m_sources.keys()) == set(expected_src.keys()), "guest source keys mismatch")
    for k, want in m_sources.items():
        if k.startswith("guest/"):
            require(want == expected_src[k], f"guest source mismatch {k}")
        else:
            staged = P / "src/desktop-stage" / k
            ok = (want == expected_src[k]) or (staged.is_file() and want == sha(plain(staged)))
            require(ok, f"host source mismatch {k}")

    elfs = m.get("elfs", {})
    for name in REQUIRED_ELFS:
        require(name in elfs, f"missing ELF metadata {name}")
        meta = elfs[name]
        require(meta.get("machine") == "AArch64", f"wrong arch {name}")
        require(meta.get("interp") == LD, f"wrong PT_INTERP {name}")
        for lib in meta.get("needed", []):
            for bad in FORBIDDEN_X11:
                require(bad not in lib, f"forbidden X11 NEEDED {lib} in {name}")

    require(elfs["autonix-counter"]["sha256"] == P159_COUNTER_SHA, "reused counter sha256")
    require(elfs["compositor"]["sha256"] == P159_COMPOSITOR_SHA, "reused compositor sha256")

    tamper = m.get("tamper", {})
    require(
        tamper.get("good_sha256") == P159_COUNTER_SHA
        and tamper.get("bad_sha256") == P159_BAD_COUNTER_SHA
        and isinstance(tamper.get("offset"), int) and tamper["offset"] >= 0,
        "tamper metadata",
    )

    sfs_files = m["stage"]["files"]
    vdb_files = m["stage"]["vdb"]
    for rel in (
        "bin/session", "bin/adopt", "bin/ipc_probe", "bin/compositor",
        "bin/auto-ui-tool", "bin/ui-desktop", "bin/hello-ac.elf",
        "packages/counter/bin/autonix-counter",
        "packages/counter/package-manifest.json",
        "packages-bad/counter/bin/autonix-counter",
        "packages-bad/counter/package-manifest.json",
        "releases/counter.release.json",
    ):
        require(vdb_files.get(rel) == sfs_files.get("run/os153/" + rel), f"dual-end mismatch {rel}")
    require(sfs_files.get("bin/session") == vdb_files["bin/session"], "sfs /bin/session mismatch")
    require(vdb_files.get("bin/supervise") == vdb_files["bin/session"], "vdb /bin/supervise mismatch")
    require(vdb_files["bin/hello-ac.elf"] == HELLO_SHA, "vdb hello sha256")
    require(vdb_files["packages/counter/bin/autonix-counter"] == P159_COUNTER_SHA, "good counter sha")
    require(vdb_files["packages-bad/counter/bin/autonix-counter"] == P159_BAD_COUNTER_SHA, "bad counter sha")

    if require_zcore:
        require("zcore" in m, "missing zcore build in manifest")
        k160.verify(m["zcore"], sfs_files, development=development)


def check_qmp(r: dict):
    qmp = r.get("qmp", [])
    replies = {}
    for i in range(len(qmp) - 1):
        if "execute" in qmp[i] and "return" in qmp[i + 1]:
            replies[qmp[i]["execute"]] = qmp[i + 1]["return"]
    kvm = replies.get("query-kvm", {})
    want_kvm = r["mode"] != "tcg"
    require(kvm.get("present") is True, f"{r['label']}: kvm.present not true")
    require(kvm.get("enabled") is want_kvm, f"{r['label']}: kvm.enabled mismatch")
    require(replies.get("query-status", {}).get("status") == "running", f"{r['label']}: not running")
    require(r.get("exe_sha") == ab.QEMU_SHA, f"{r['label']}: QEMU sha256")
    require(r.get("peer", [None])[0] == r.get("pid"), f"{r['label']}: QMP peer pid")
    require(r.get("returncode") == 0 and not r.get("terminated"), f"{r['label']}: unclean exit")


def check_timings(r: dict):
    mode = r["mode"]
    guest_lim = LIMITS["aunix"] if mode == "aunix" else (LIMITS["tcg"] if mode == "tcg" else LIMITS["kvm_case"])
    require(0 < r["handshake"] <= LIMITS["qmp"], f"{r['label']}: handshake {r['handshake']} > {LIMITS['qmp']}")
    require(0 < r["guest"] <= guest_lim, f"{r['label']}: guest {r['guest']} > {guest_lim}")
    require(0 <= r["cleanup"] <= LIMITS["cleanup"], f"{r['label']}: cleanup {r['cleanup']} > {LIMITS['cleanup']}")


def check_aunix_service(serial: str, token: str):
    require(
        f"OS153_AUNIX nonce={token} root=/dev/vda payload=/dev/vdb ro=1 pid1_machine=183" in serial,
        "missing OS153_AUNIX",
    )
    stopped = False
    for raw_line in serial.splitlines():
        cleaned = SGR_RE.sub("", OSC_VT_RE.sub("", raw_line)).strip()
        if cleaned == "[  OK  ] Stopped os153-native.service." or "Stopped os153-native.service." in cleaned:
            stopped = True
            break
    require(stopped, "Aunix service did not stop cleanly")


def check_boot_common(d: Path, m: dict, m_sha: str, expected_case: str, *,
                      expected_mode: str | None = None, batch_id: str | None = None) -> tuple[dict, str]:
    r = read(d / "record.json")
    require(r.get("plan") == 160 and r.get("manifest") == m_sha, f"{r.get('label')}: manifest mismatch")
    require(r.get("case") == expected_case, f"{r.get('label')}: case {r.get('case')} != {expected_case}")
    if expected_mode is not None:
        require(r.get("mode") == expected_mode, f"{r['label']}: mode {r['mode']} != {expected_mode}")
    if batch_id is not None:
        require(r.get("batch_id") == batch_id, f"{r['label']}: batch_id mismatch")

    check_qmp(r)
    check_timings(r)

    for name, digest in r["logs"].items():
        require(sha(d / name) == digest, f"{r['label']}: log digest {name}")

    mode = r["mode"]
    if mode != "aunix":
        raw = (d / "serial.raw").read_bytes()
        user, kern = ab.split_uart(raw)
        require(user == (d / "serial.log").read_bytes(), f"{r['label']}: PL011 user split")
        require(kern == (d / "kernel.log").read_bytes(), f"{r['label']}: PL011 kernel split")
        ktext = kern.decode("utf-8", errors="replace")
        require(
            "OS159_VIRTIO" in ktext and "kind=gpu" in ktext and "kind=input" in ktext,
            f"{r['label']}: missing VirtIO GPU/Input kernel init",
        )
    else:
        require(r.get("base_before") == ROOT_SHA and r.get("base_after") == ROOT_SHA, "Aunix root.raw modified")

    serial = (d / "serial.log").read_text(encoding="utf-8", errors="replace")
    token = r["token"]
    require(f"OS160_BEGIN nonce={token} mode={expected_case}" in serial, f"{r['label']}: missing BEGIN")
    require(f"OS160_END nonce={token} mode={expected_case} rc=0" in serial, f"{r['label']}: missing END")
    require("OS160_ERROR" not in serial, f"{r['label']}: guest error")
    if mode == "aunix":
        check_aunix_service(serial, token)
    return r, serial


def _check_blank_png(path: Path, step: str):
    with Image.open(path) as img:
        require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), f"{step} dimensions")
        rgb = img.convert("RGB")
        colors = rgb.getcolors(4096) or []
        bg_count = sum(n for n, c in colors if c == BG_RGB)
        require(bg_count >= WIDTH * HEIGHT - 128, f"{step} still visible (bg={bg_count})")


def _strip_digest(path: Path, ox: int, oy: int, w: int, h: int, step: str) -> str:
    with Image.open(path) as img:
        require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), f"{step} dimensions")
        rgb = img.convert("RGB")
        strip = rgb.crop((ox + 8, oy + 4, ox + w - 8, oy + min(56, h - 4)))
        colors = strip.getcolors(4096) or []
        bg_count = sum(n for n, c in colors if c == BG_RGB)
        require(bg_count < strip.width * strip.height - 64, f"{step} strip looks blank")
        return hashlib.sha256(strip.tobytes()).hexdigest()


def check_two_round_frames(d: Path, r: dict, serial: str, section: str, prefix: str,
                           f1_slice: list[re.Match]) -> dict[str, str]:
    cap_map = {c["step"]: c for c in r.get("captures", [])}
    rounds = r.get("rounds", {}).get(section, [])
    require(len(rounds) == 2 and len(f1_slice) == 2, f"{section}: expected 2 rounds")
    r1, r2 = rounds
    for idx, (rm, fm) in enumerate(((r1, f1_slice[0]), (r2, f1_slice[1])), 1):
        _, pid, uid, x, y, w, h, cx, cy = (int(v) for v in fm.groups())
        require(
            rm["pid"] == pid and rm["uid"] == uid == 1000
            and (rm["x"], rm["y"], rm["w"], rm["h"]) == (x, y, w, h)
            and rm["close"] == [cx, cy],
            f"{section} r{idx}: rounds metadata differs from serial.log",
        )
    require(r1["pid"] != r2["pid"], f"{section}: duplicate round PIDs")
    require((r1["w"], r1["h"]) == (r2["w"], r2["h"]) and r1["w"] >= 200 and r1["h"] >= 100,
            f"{section}: window dimensions")

    crops = {}
    for suffix in ("frame_0", "frame_1", "frame_2", "frame_reset", "frame_closed", "frame_reopen"):
        step = f"{prefix}{suffix}"
        require(step in cap_map, f"missing capture {step}")
        path = d / cap_map[step]["file"]
        require(sha(path) == cap_map[step]["sha256"], f"capture sha256 mismatch {step}")
        if suffix == "frame_closed":
            _check_blank_png(path, step)
        else:
            ox, oy = (r2["x"], r2["y"]) if suffix == "frame_reopen" else (r1["x"], r1["y"])
            crops[suffix] = _strip_digest(path, ox, oy, r1["w"], r1["h"], step)

    require(crops["frame_0"] != crops["frame_1"], f"{section}: frame_0 == frame_1")
    require(crops["frame_1"] != crops["frame_2"], f"{section}: frame_1 == frame_2")
    require(crops["frame_0"] != crops["frame_2"], f"{section}: frame_0 == frame_2")
    require(crops["frame_reset"] == crops["frame_0"], f"{section}: frame_reset != frame_0")
    require(crops["frame_reopen"] == crops["frame_0"], f"{section}: frame_reopen != frame_0")
    return crops


def check_explicit_frames(d: Path, r: dict, serial: str, section: str, prefix: str,
                          fm: re.Match) -> str:
    cap_map = {c["step"]: c for c in r.get("captures", [])}
    rounds = r.get("rounds", {}).get(section, [])
    require(len(rounds) == 1, f"{section}: expected 1 round")
    rm = rounds[0]
    _, pid, uid, x, y, w, h, cx, cy = (int(v) for v in fm.groups())
    require(
        rm["pid"] == pid and rm["uid"] == uid == 1000
        and (rm["x"], rm["y"], rm["w"], rm["h"]) == (x, y, w, h)
        and rm["close"] == [cx, cy] and w >= 200 and h >= 100,
        f"{section}: round metadata differs from serial.log",
    )
    for suffix in ("frame_0", "frame_closed"):
        step = f"{prefix}{suffix}"
        require(step in cap_map, f"missing capture {step}")
        path = d / cap_map[step]["file"]
        require(sha(path) == cap_map[step]["sha256"], f"capture sha256 mismatch {step}")
    _check_blank_png(d / cap_map[f"{prefix}frame_closed"]["file"], f"{prefix}frame_closed")
    return _strip_digest(d / cap_map[f"{prefix}frame_0"]["file"], x, y, w, h, f"{prefix}frame_0")


def _assert_native(serial: str, label: str):
    require(
        "OS160_HELLO rc=0 stdout_len=14 stdout_hex=48656c6c6f2c20776f726c64210a stderr_len=0 stderr_hex=" in serial,
        f"{label}: hello regression",
    )


def _assert_ipc_only(serial: str, label: str):
    require(
        re.search(r"OS160_IPC peer_pid=[1-9]\d* uid=1000 gid=1000 flock=ok shm=ok all=ok", serial),
        f"{label}: missing OS160_IPC all=ok",
    )


def _assert_rights_only(serial: str, label: str):
    require(
        re.search(r"OS160_RIGHTS fd_pass=ok mmap=ok all=ok", serial),
        f"{label}: missing OS160_RIGHTS all=ok",
    )


def _assert_verify(serial: str, render_mode: str, bad: bool, label: str):
    if not bad:
        require(
            f"OS160_VERIFY kind=good mode={render_mode} rc=0 spawns=0" in serial,
            f"{label}: verify good {render_mode}",
        )
    else:
        require(
            re.search(rf"OS160_VERIFY kind=bad mode={render_mode} rc=[1-9]\d* spawns=0", serial),
            f"{label}: verify bad {render_mode}",
        )


def _assert_rq_auto_section(serial: str, label: str, rq_f1: list[re.Match]) -> list[int]:
    auto_hits = AUTO_RQ_RE.findall(serial)
    require(len(auto_hits) == 2, f"{label}: expected 2 auto-rqhost spawns, got {len(auto_hits)}")
    rq_pids = [int(p) for p, _ in auto_hits]
    rq_ms = [int(ms) for _, ms in auto_hits]
    require(rq_pids[0] != rq_pids[1], f"{label}: auto-rqhost PIDs not distinct")
    for idx, ms in enumerate(rq_ms, 1):
        require(0 <= ms <= LIMITS["rq_listen_ms"],
                f"{label}: auto-rqhost round {idx} listen {ms}ms > {LIMITS['rq_listen_ms']}ms")

    # Adopt subreaper must reap both launcher (child) and auto-spawned rqhost (descendant) cleanly!
    reaps = ADOPT_REAP_RE.findall(serial)
    child_reaps = [(int(p), int(st), int(rc)) for p, st, rc, role in reaps if role == "child"]
    desc_reaps = [(int(p), int(st), int(rc)) for p, st, rc, role in reaps if role == "descendant"]
    require(len(child_reaps) == 2 and all(st == 0 and rc == 0 for _, st, rc in child_reaps),
            f"{label}: adopt child reaps {child_reaps}")
    require(len(desc_reaps) == 2 and all(st == 0 and rc == 0 for _, st, rc in desc_reaps),
            f"{label}: adopt descendant reaps {desc_reaps}")
    require({p for p, _, _ in desc_reaps} == set(rq_pids),
            f"{label}: reaped descendants {desc_reaps} != auto-rqhost PIDs {rq_pids}")

    sums = ADOPT_SUM_RE.findall(serial)
    require(sums == [("0", "1", "0"), ("0", "1", "0")], f"{label}: adopt summaries {sums}")
    require(len(re.findall(r"OS160_SESSION wait role=adopt pid=\d+ status=0 rc=0", serial)) == 2,
            f"{label}: adopt wait rc=0")

    # Wayland compositor window owner PIDs must match the two auto-spawned rqhost PIDs
    # and must NOT be the autonix-counter client PIDs (rqhost inherits Stdio::null from ui-desktop).
    comp_pids = [int(fm.group(2)) for fm in rq_f1]
    require(comp_pids == rq_pids, f"{label}: compositor PIDs {comp_pids} != rqhost PIDs {rq_pids}")

    rq_launches = [(int(lp), int(cp)) for lp, cp, rm in LAUNCH_SPAWN_RE.findall(serial) if rm == "rq"]
    require(len(rq_launches) >= 2, f"{label}: missing [auto-os-launch] spawned render_mode=rq")
    for (_, client_pid), comp_pid in zip(rq_launches[:2], comp_pids):
        require(client_pid != comp_pid, f"{label}: window pid {comp_pid} == client pid (not rqhost)")
    return rq_ms


def _assert_explicit_section(serial: str, label: str, exp_f1: re.Match, d: Path):
    hm = re.search(r"OS160_EXPLICIT host_ready pid=([1-9]\d*) sock=", serial)
    require(hm is not None, f"{label}: missing OS160_EXPLICIT host_ready")
    host_pid = int(hm.group(1))
    require(int(exp_f1.group(2)) == host_pid, f"{label}: explicit window pid != host pid")
    require(re.search(rf"OS160_EXPLICIT kbd_ready dev=\S+ host={host_pid} client=[1-9]\d*", serial),
            f"{label}: missing kbd_ready")
    require(f"OS160_EXPLICIT f8_kill host={host_pid} sig=15" in serial, f"{label}: missing f8_kill")
    require(f"OS160_SESSION wait role=explicit-host pid={host_pid} status=15 rc=143" in serial,
            f"{label}: explicit host SIGTERM rc=143")
    require("[autodesk-client] exit=HostLost" in serial, f"{label}: missing ClientExit::HostLost")
    require(re.search(r"OS160_EXPLICIT client_done rc=\d+", serial), f"{label}: missing client_done")
    require("[rqhost] adopt counter ->" in serial and "[rqhost] first frame" in serial,
            f"{label}: missing [rqhost] logs in explicit")
    qev = (d / "qmp_events.jsonl").read_text()
    require('"f8"' in qev and '"screendump"' in qev, f"{label}: missing QMP f8/screendump")


def check_aunix_run(d: Path, m: dict, m_sha: str, *, batch_id: str | None = None) -> dict:
    r, serial = check_boot_common(d, m, m_sha, "linux", expected_mode="aunix", batch_id=batch_id)
    lbl = r["label"]
    _assert_native(serial, lbl)
    _assert_ipc_only(serial, lbl)
    _assert_rights_only(serial, lbl)
    _assert_verify(serial, "independent", False, lbl)
    _assert_verify(serial, "rq", False, lbl)
    _assert_verify(serial, "independent", True, lbl)
    _assert_verify(serial, "rq", True, lbl)

    require("OS159_DISPLAY ready socket=wayland-0" in serial, f"{lbl}: compositor ready")
    f1 = [fm for fm in FRAME_RE.finditer(serial) if fm.group(1) == "1"]
    require(len(f1) == 5, f"{lbl}: expected 5 frame=1 (2 ind + 2 rq + 1 exp), got {len(f1)}")
    require(serial.count("OS159_DISPLAY unmapped ") == 5, f"{lbl}: expected 5 unmapped")
    require(len(BUTTON_RE.findall(serial)) == 20, f"{lbl}: expected 20 button edges")
    require(re.search(r"OS160_SESSION wait role=compositor pid=\d+ status=15 rc=143", serial),
            f"{lbl}: compositor SIGTERM")

    ind_crops = check_two_round_frames(d, r, serial, "independent", "ind_", f1[0:2])
    rq_crops = check_two_round_frames(d, r, serial, "rq", "rq_", f1[2:4])
    rq_ms = _assert_rq_auto_section(serial, lbl, f1[2:4])
    exp_crop = check_explicit_frames(d, r, serial, "explicit", "exp_", f1[4])
    _assert_explicit_section(serial, lbl, f1[4], d)

    return dict(
        label=lbl, mode="aunix", pid=r["pid"], token=r["token"],
        ind_crops=ind_crops, rq_crops=rq_crops, exp_crop=exp_crop,
        rq_listen_ms=rq_ms, guest=r["guest"], total=r["total"],
    )


def check_tcg_run(d: Path, m: dict, m_sha: str, case: str, *, batch_id: str | None = None) -> dict:
    require(case in TCG_CASES, f"unexpected tcg case {case}")
    r, serial = check_boot_common(d, m, m_sha, case, expected_mode="tcg", batch_id=batch_id)
    lbl = r["label"]
    require("OS159_DISPLAY ready socket=wayland-0" in serial, f"{lbl}: compositor ready")
    require(re.search(r"OS160_SESSION wait role=compositor pid=\d+ status=15 rc=143", serial),
            f"{lbl}: compositor SIGTERM")
    f1 = [fm for fm in FRAME_RE.finditer(serial) if fm.group(1) == "1"]
    if case == "rq":
        require(len(f1) == 2 and serial.count("OS159_DISPLAY unmapped ") == 2, f"{lbl}: rq frame/unmap count")
        require(len(BUTTON_RE.findall(serial)) == 10, f"{lbl}: rq button edges")
        rq_crops = check_two_round_frames(d, r, serial, "rq", "", f1)
        rq_ms = _assert_rq_auto_section(serial, lbl, f1)
        return dict(label=lbl, mode="tcg", case=case, pid=r["pid"], token=r["token"],
                    rq_crops=rq_crops, rq_listen_ms=rq_ms, guest=r["guest"], total=r["total"])
    require("rqhost session host absent" not in serial, f"{lbl}: explicit auto-spawned rqhost")
    require(len(f1) == 1 and serial.count("OS159_DISPLAY unmapped ") == 1, f"{lbl}: exp frame/unmap count")
    exp_crop = check_explicit_frames(d, r, serial, "explicit", "", f1[0])
    _assert_explicit_section(serial, lbl, f1[0], d)
    return dict(label=lbl, mode="tcg", case=case, pid=r["pid"], token=r["token"],
                exp_crop=exp_crop, guest=r["guest"], total=r["total"])


def check_kvm_case(m: dict, m_sha: str, case: str, case_dir: Path, *,
                   batch_id: str | None = None, check_budget: bool = True) -> dict:
    require(case in KVM_CASES, f"unknown kvm case {case}")
    boots_meta = []
    out: dict = dict(case=case, mode="kvm", pids=[], tokens=[])

    if case == "ipc":
        r1, s1 = check_boot_common(case_dir / "ipc", m, m_sha, "ipc", expected_mode="kvm", batch_id=batch_id)
        r2, s2 = check_boot_common(case_dir / "rights", m, m_sha, "rights", expected_mode="kvm", batch_id=batch_id)
        require(r1["pid"] != r2["pid"] and r1["token"] != r2["token"], "ipc/rights duplicate pid or token")
        _assert_ipc_only(s1, "kvm/ipc")
        _assert_rights_only(s2, "kvm/rights")
        boots_meta = [r1, r2]
    else:
        r, serial = check_boot_common(case_dir, m, m_sha, case, expected_mode="kvm", batch_id=batch_id)
        boots_meta = [r]
        lbl = f"kvm/{case}"
        if case == "native":
            _assert_native(serial, lbl)
        elif case == "verify-independent":
            _assert_verify(serial, "independent", False, lbl)
        elif case == "verify-rq":
            _assert_verify(serial, "rq", False, lbl)
        elif case == "bad-independent":
            _assert_verify(serial, "independent", True, lbl)
        elif case == "bad-rq":
            _assert_verify(serial, "rq", True, lbl)
        elif case == "independent":
            require("[rqhost]" not in serial and "autodesk-rqhost" not in serial
                    and "rqhost session host absent" not in serial, f"{lbl}: unexpected rqhost")
            require("OS159_DISPLAY ready socket=wayland-0" in serial, f"{lbl}: compositor ready")
            f1 = [fm for fm in FRAME_RE.finditer(serial) if fm.group(1) == "1"]
            require(len(f1) == 2 and serial.count("OS159_DISPLAY unmapped ") == 2, f"{lbl}: ind counts")
            require(len(BUTTON_RE.findall(serial)) == 10, f"{lbl}: ind button edges")
            require(len(re.findall(r"OS160_SESSION wait role=launcher pid=\d+ status=0 rc=0", serial)) == 2,
                    f"{lbl}: launcher wait rc=0")
            require(re.search(r"OS160_SESSION wait role=compositor pid=\d+ status=15 rc=143", serial),
                    f"{lbl}: compositor SIGTERM")
            qev = (case_dir / "qmp_events.jsonl").read_text()
            require('"screendump"' in qev and '"input-send-event"' in qev, f"{lbl}: QMP events")
            out["ind_crops"] = check_two_round_frames(case_dir, r, serial, "independent", "", f1)
        elif case == "rq":
            require("OS159_DISPLAY ready socket=wayland-0" in serial, f"{lbl}: compositor ready")
            f1 = [fm for fm in FRAME_RE.finditer(serial) if fm.group(1) == "1"]
            require(len(f1) == 2 and serial.count("OS159_DISPLAY unmapped ") == 2, f"{lbl}: rq counts")
            require(len(BUTTON_RE.findall(serial)) == 10, f"{lbl}: rq button edges")
            require(re.search(r"OS160_SESSION wait role=compositor pid=\d+ status=15 rc=143", serial),
                    f"{lbl}: compositor SIGTERM")
            qev = (case_dir / "qmp_events.jsonl").read_text()
            require('"screendump"' in qev and '"input-send-event"' in qev, f"{lbl}: QMP events")
            out["rq_crops"] = check_two_round_frames(case_dir, r, serial, "rq", "", f1)
            out["rq_listen_ms"] = _assert_rq_auto_section(serial, lbl, f1)
        elif case == "explicit":
            require("rqhost session host absent" not in serial, f"{lbl}: explicit auto-spawned rqhost")
            require("OS159_DISPLAY ready socket=wayland-0" in serial, f"{lbl}: compositor ready")
            f1 = [fm for fm in FRAME_RE.finditer(serial) if fm.group(1) == "1"]
            require(len(f1) == 1 and serial.count("OS159_DISPLAY unmapped ") == 1, f"{lbl}: exp counts")
            require(re.search(r"OS160_SESSION wait role=compositor pid=\d+ status=15 rc=143", serial),
                    f"{lbl}: compositor SIGTERM")
            out["exp_crop"] = check_explicit_frames(case_dir, r, serial, "explicit", "", f1[0])
            _assert_explicit_section(serial, lbl, f1[0], case_dir)

    out["pids"] = [b["pid"] for b in boots_meta]
    out["tokens"] = [b["token"] for b in boots_meta]
    if check_budget:
        summary = read(case_dir / "case_summary.json")
        require(summary.get("plan") == 160 and summary.get("manifest") == m_sha and summary.get("case") == case,
                f"kvm/{case}: case_summary metadata")
        if batch_id is not None:
            require(summary.get("batch_id") == batch_id, f"kvm/{case}: case_summary batch_id mismatch")
        s_boots = summary.get("boots", [])
        require(len(s_boots) == len(boots_meta), f"kvm/{case}: case_summary boots count")
        for sb, rb in zip(s_boots, boots_meta):
            require(sb["pid"] == rb["pid"] and sb["token"] == rb["token"], f"kvm/{case}: boot mismatch")
        ct = summary["case_total"]
        boot_sum = sum(rb["total"] for rb in boots_meta)
        require(ct >= boot_sum - 0.05, f"kvm/{case}: forged case_total {ct} < boot_sum {boot_sum}")
        require(0 < ct <= LIMITS["kvm_case"],
                f"kvm/{case}: case_total {ct:.3f}s > {LIMITS['kvm_case']}s")
        out["case_total"] = ct
    return out


def check_kvm_round(m: dict, m_sha: str, round_dir: Path, *, expected_suite_id: str | None = None) -> dict:
    rd = read(round_dir / "round.json")
    require(rd.get("plan") == 160 and rd.get("manifest") == m_sha, f"{round_dir.name}: round manifest mismatch")
    if expected_suite_id is not None:
        require(rd.get("suite_id") == expected_suite_id, f"{round_dir.name}: suite_id mismatch")
    bid = rd["batch_id"]
    pids = set()
    tokens = set()
    cases_out = {}
    for c in KVM_CASES:
        res = check_kvm_case(m, m_sha, c, round_dir / c, batch_id=bid, check_budget=True)
        for p in res["pids"]:
            require(p not in pids, f"{round_dir.name}: duplicate QEMU pid {p}")
            pids.add(p)
        for t in res["tokens"]:
            require(t not in tokens, f"{round_dir.name}: duplicate token {t}")
            tokens.add(t)
        cases_out[c] = res
    require(len(pids) == 10 and len(tokens) == 10, f"{round_dir.name}: expected 10 cold boots")
    return dict(
        batch_id=bid, pids=pids, tokens=tokens, cases=cases_out,
        ind_crops=cases_out["independent"]["ind_crops"],
        rq_crops=cases_out["rq"]["rq_crops"],
        exp_crop=cases_out["explicit"]["exp_crop"],
        rq_listen_ms=cases_out["rq"]["rq_listen_ms"],
    )


def check_suite(manifest_path: Path, suite_dir: Path, *, development: bool = False,
                verify_manifest: bool = True) -> dict:
    m = load(manifest_path)
    m_sha = sha(manifest_path)
    if verify_manifest:
        check_manifest(m, require_zcore=True, development=development)
    st = read(suite_dir / "suite.json")
    require(st.get("plan") == 160 and st.get("manifest") == m_sha, "suite manifest mismatch")
    sid = st["suite_id"]

    aunix = check_aunix_run(suite_dir / "aunix", m, m_sha, batch_id=sid)
    require(aunix["pid"] == st.get("aunix_pid"), "suite aunix_pid mismatch")

    tcg = {}
    for tc in TCG_CASES:
        tcg[tc] = check_tcg_run(suite_dir / f"tcg-{tc}", m, m_sha, tc, batch_id=sid)

    r1 = check_kvm_round(m, m_sha, suite_dir / "round1", expected_suite_id=sid)
    r2 = check_kvm_round(m, m_sha, suite_dir / "round2", expected_suite_id=sid)
    require(r1["batch_id"] != r2["batch_id"], "round1 and round2 share batch_id")

    all_pids = {aunix["pid"], tcg["rq"]["pid"], tcg["explicit"]["pid"]} | r1["pids"] | r2["pids"]
    all_toks = {aunix["token"], tcg["rq"]["token"], tcg["explicit"]["token"]} | r1["tokens"] | r2["tokens"]
    require(len(all_pids) == 23, f"expected 23 distinct QEMU pids, got {len(all_pids)}")
    require(len(all_toks) == 23, f"expected 23 distinct tokens, got {len(all_toks)}")

    # Cross-platform pixel identity: Aunix KVM == zCore TCG == zCore KVM round1 == round2
    require(r1["ind_crops"] == aunix["ind_crops"] and r2["ind_crops"] == aunix["ind_crops"],
            "independent pixel digests differ from Aunix baseline")
    require(tcg["rq"]["rq_crops"] == aunix["rq_crops"]
            and r1["rq_crops"] == aunix["rq_crops"] and r2["rq_crops"] == aunix["rq_crops"],
            "rq pixel digests differ from Aunix baseline")
    require(tcg["explicit"]["exp_crop"] == aunix["exp_crop"]
            and r1["exp_crop"] == aunix["exp_crop"] and r2["exp_crop"] == aunix["exp_crop"],
            "explicit pixel digests differ from Aunix baseline")

    return dict(aunix=aunix, tcg=tcg, round1=r1, round2=r2, total_boots=len(all_pids))


def main():
    t0 = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--suite", type=Path)
    parser.add_argument("--round", type=Path)
    parser.add_argument("--aunix", type=Path)
    parser.add_argument("--tcg", type=Path)
    parser.add_argument("--kvm-case", type=Path)
    parser.add_argument("--case", default="rq")
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    scope()

    m = load(args.manifest)
    m_sha = sha(args.manifest)
    if args.suite:
        res = check_suite(args.manifest, args.suite, development=args.development)
        print("OK suite", f"boots={res['total_boots']}", f"{time.monotonic() - t0:.3f}s")
    elif args.round:
        check_manifest(m, require_zcore=True, development=args.development)
        res = check_kvm_round(m, m_sha, args.round)
        print("OK round", f"boots={len(res['pids'])}", f"{time.monotonic() - t0:.3f}s")
    elif args.aunix:
        check_manifest(m, require_zcore=False, development=args.development)
        res = check_aunix_run(args.aunix, m, m_sha)
        print("OK aunix", f"rq_ms={res['rq_listen_ms']}", f"{time.monotonic() - t0:.3f}s")
    elif args.tcg:
        check_manifest(m, require_zcore=True, development=args.development)
        res = check_tcg_run(args.tcg, m, m_sha, args.case)
        print("OK tcg", args.case, f"{time.monotonic() - t0:.3f}s")
    elif args.kvm_case:
        check_manifest(m, require_zcore=True, development=args.development)
        res = check_kvm_case(m, m_sha, args.case, args.kvm_case)
        print("OK kvm-case", args.case, f"total={res.get('case_total', 0):.3f}s", f"{time.monotonic() - t0:.3f}s")
    else:
        check_manifest(m, require_zcore=("zcore" in m), development=args.development)
        print("OK manifest", f"{time.monotonic() - t0:.3f}s")


if __name__ == "__main__":
    main()
