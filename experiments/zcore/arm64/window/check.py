"""PLAN-159 (K-05 D) offline build-free verifier (V-01..V-07, AC-01..AC-06)."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

from PIL import Image

from profile159 import (
    CASES, FORBIDDEN_X11, HEIGHT, HELLO_SHA, LD, LIMITS, P, PINNED_SRC,
    ROOT_SHA, WIDTH, ab, load, plain, read, require, scope, sha, source,
)
import kernel

FRAME_RE = re.compile(
    r"OS159_DISPLAY frame=(\d+) pid=([1-9]\d*) uid=(\d+) x=(\d+) y=(\d+) "
    r"width=(\d+) height=(\d+) close=(\d+),(\d+)"
)
BUTTON_RE = re.compile(r"OS159_DISPLAY button=([01]) x=(\d+) y=(\d+)")
OSC_VT_RE = re.compile(r"^(?:\x1b\[[!0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\))*")
SGR_RE = re.compile(r"\x1b\[[0-9;]*m")

PROBE_COLORS = {
    (200, 150): (0xD0, 0x30, 0x30),
    (600, 150): (0x30, 0xB0, 0x40),
    (200, 450): (0x30, 0x60, 0xD8),
    (600, 450): (0xE0, 0xC0, 0x20),
}
BG_RGB = (0x18, 0x25, 0x38)


def check_manifest(m: dict, *, require_zcore: bool = True, development: bool = False):
    require(m.get("plan") == 159, "plan id")
    require(m.get("pinned_src") == PINNED_SRC, "pinned source commits")
    require(m.get("limits") == LIMITS, "timing limits")
    require(m.get("hello", {}).get("sha256") == HELLO_SHA, "hello sha256")
    require(m.get("aunix", {}).get("sha256", {}).get("root.raw") == ROOT_SHA, "Aunix root.raw pin")
    require(m.get("sources") == source(), "guest source mismatch")

    elfs = m.get("elfs", {})
    for name in ("compositor", "probe_dev", "supervise", "emit-aunix-a2r-app", "autonix-counter"):
        require(name in elfs, f"missing ELF metadata {name}")
        meta = elfs[name]
        require(meta.get("machine") == "AArch64", f"wrong arch {name}")
        require(meta.get("interp") == LD, f"wrong PT_INTERP {name}")
        for lib in meta.get("needed", []):
            for bad in FORBIDDEN_X11:
                require(bad not in lib, f"forbidden X11 NEEDED {lib} in {name}")

    tamper = m.get("tamper", {})
    require(
        tamper.get("good_sha256") == elfs["autonix-counter"]["sha256"]
        and tamper.get("bad_sha256") != tamper.get("good_sha256")
        and isinstance(tamper.get("offset"), int) and tamper["offset"] >= 0,
        "tamper metadata",
    )

    sfs_files = m["stage"]["files"]
    vdb_files = m["stage"]["vdb"]
    for rel in (
        "bin/supervise", "bin/compositor", "bin/probe_dev",
        "bin/emit-aunix-a2r-app", "bin/hello-ac.elf",
        "packages/counter/bin/autonix-counter",
        "packages/counter/package-manifest.json",
        "packages/counter-bad/bin/autonix-counter",
        "releases/counter.release.json",
    ):
        require(vdb_files.get(rel) == sfs_files.get("run/os153/" + rel), f"dual-end mismatch {rel}")
    require(vdb_files["bin/hello-ac.elf"] == HELLO_SHA, "vdb hello sha256")
    require(vdb_files["packages/counter/bin/autonix-counter"] == tamper["good_sha256"], "good counter sha")
    require(vdb_files["packages/counter-bad/bin/autonix-counter"] == tamper["bad_sha256"], "bad counter sha")
    if require_zcore:
        require("zcore" in m, "missing zcore build in manifest")
        kernel.verify(m["zcore"], sfs_files, development=development)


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
    require(0 < r["handshake"] <= LIMITS["qmp"], f"{r['label']}: handshake {r['handshake']}")
    require(0 < r["guest"] <= LIMITS[mode], f"{r['label']}: guest {r['guest']} > {LIMITS[mode]}")
    require(0 <= r["cleanup"] <= LIMITS["cleanup"], f"{r['label']}: cleanup {r['cleanup']}")


def check_aunix_service(serial: str, token: str):
    require(f"OS153_AUNIX nonce={token} root=/dev/vda payload=/dev/vdb ro=1 pid1_machine=183" in serial,
            "missing OS153_AUNIX")
    stopped = False
    for raw_line in serial.splitlines():
        cleaned = SGR_RE.sub("", OSC_VT_RE.sub("", raw_line)).strip()
        if cleaned == "[  OK  ] Stopped os153-native.service." or "Stopped os153-native.service." in cleaned:
            stopped = True
            break
    require(stopped, "Aunix service did not stop cleanly")


def check_probe_fb(png_path: Path):
    with Image.open(png_path) as img:
        require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), "probe_fb size")
        rgb = img.convert("RGB")
        for (x, y), want in PROBE_COLORS.items():
            got = rgb.getpixel((x, y))
            require(got == want, f"probe_fb pixel ({x},{y}) got={got} want={want}")


def check_window_frames(d: Path, r: dict):
    cap_map = {c["step"]: c for c in r.get("captures", [])}
    steps = ["frame_0", "frame_1", "frame_2", "frame_reset", "frame_closed", "frame_reopen"]
    if r["mode"] != "aunix":
        require("probe_fb" in cap_map, "missing probe_fb capture")
        p_fb = d / cap_map["probe_fb"]["file"]
        require(sha(p_fb) == cap_map["probe_fb"]["sha256"], "probe_fb sha256")
        check_probe_fb(p_fb)

    rounds = r.get("rounds", [])
    require(len(rounds) == 2, "expected 2 rounds")
    r1, r2 = rounds
    require(r1["pid"] != r2["pid"] and r1["uid"] == 1000 and r2["uid"] == 1000, "round PIDs/UID")
    x1, y1, w1, h1 = r1["x"], r1["y"], r1["w"], r1["h"]
    x2, y2, w2, h2 = r2["x"], r2["y"], r2["w"], r2["h"]
    require((w1, h1) == (w2, h2) and w1 >= 200 and h1 >= 100, "window dimensions")

    crops = {}
    for step in steps:
        require(step in cap_map, f"missing capture {step}")
        path = d / cap_map[step]["file"]
        require(sha(path) == cap_map[step]["sha256"], f"capture sha256 mismatch {step}")
        with Image.open(path) as img:
            require(img.format == "PNG" and img.size == (WIDTH, HEIGHT), f"{step} dimensions")
            rgb = img.convert("RGB")
            if step == "frame_closed":
                # Entire 800x600 must be compositor blank background except tiny cursor (<= 64 px).
                colors = rgb.getcolors(4096) or []
                bg_count = sum(n for n, c in colors if c == BG_RGB)
                require(bg_count >= WIDTH * HEIGHT - 128, f"frame_closed still visible (bg={bg_count})")
            else:
                ox, oy = (x2, y2) if step == "frame_reopen" else (x1, y1)
                # Crop interior client area (avoiding cursor tip near bottom-right of clicks).
                # Top title/counter strip covers y+4..y+56 where "Counter: N" is rendered.
                strip = rgb.crop((ox + 8, oy + 4, ox + w1 - 8, oy + 56))
                crops[step] = hashlib.sha256(strip.tobytes()).hexdigest()

    # Pixel state-machine assertions: 0 != 1 != 2, Reset == 0 == Reopen
    require(crops["frame_0"] != crops["frame_1"], "frame_0 == frame_1 (click + had no effect)")
    require(crops["frame_1"] != crops["frame_2"], "frame_1 == frame_2 (second click + had no effect)")
    require(crops["frame_0"] != crops["frame_2"], "frame_0 == frame_2")
    require(crops["frame_reset"] == crops["frame_0"], "frame_reset != frame_0 (Reset failed)")
    require(crops["frame_reopen"] == crops["frame_0"], "frame_reopen != frame_0 (reopen state mismatch)")
    return crops


def check_run(d: Path, m: dict, m_sha: str, batch_id: str | None = None, expected_token: str | None = None) -> dict:
    r = read(d / "record.json")
    require(r.get("plan") == 159 and r.get("manifest") == m_sha, f"{r.get('label')}: manifest mismatch")
    if batch_id is not None:
        require(r.get("batch_id") == batch_id, f"{r['label']}: batch_id mismatch")
    if expected_token is not None:
        require(r.get("token") == expected_token, f"{r['label']}: token mismatch")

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
        require("OS159_VIRTIO" in ktext and "kind=gpu" in ktext and "kind=input" in ktext,
                f"{r['label']}: missing VirtIO GPU/Input kernel init")
    else:
        require(r.get("base_before") == ROOT_SHA and r.get("base_after") == ROOT_SHA,
                "Aunix root.raw modified")

    serial = (d / "serial.log").read_text(encoding="utf-8", errors="replace")
    token = r["token"]
    want_mode = "linux" if mode == "aunix" else "full"
    require(f"OS159_BEGIN nonce={token} mode={want_mode}" in serial, f"{r['label']}: missing BEGIN")
    require(f"OS159_END nonce={token} mode={want_mode} rc=0" in serial, f"{r['label']}: missing END")
    require("OS159_ERROR" not in serial, f"{r['label']}: guest error")
    require("[rqhost]" not in serial and "autodesk-rqhost" not in serial, f"{r['label']}: unexpected RQHost")

    # V-06: static hello-ac.elf regression
    require("OS159_HELLO rc=0 stdout_len=14 stdout_hex=48656c6c6f2c20776f726c64210a stderr_len=0 stderr_hex=" in serial,
            f"{r['label']}: hello regression")

    # V-03: preflight good + bad (spawns=0)
    require("OS159_VERIFY kind=good_verify rc=0" in serial, f"{r['label']}: good_verify")
    require("OS159_VERIFY kind=good_dryrun rc=0 spawned=0 ok=1" in serial, f"{r['label']}: good_dryrun")
    require(re.search(r"OS159_VERIFY kind=bad_reject rc=[1-9]\d* spawns=0 rejected=1", serial),
            f"{r['label']}: bad_reject")

    if mode != "aunix":
        require("OS159_PROBE abi=ok" in serial, f"{r['label']}: probe abi")
        require("OS159_PROBE fb=ok w=800 h=600 bpp=32" in serial, f"{r['label']}: probe fb")
        require("OS159_PROBE input=ok" in serial and "OS159_PROBE all=ok" in serial, f"{r['label']}: probe input")
    else:
        check_aunix_service(serial, token)
        maps = re.findall(r"OS159_MAPS round=[12] launcher=\d+ pid=([1-9]\d*) nix=([1-9]\d*) wayland=([1-9]\d*) x11=0", serial)
        require(len(maps) == 2 and maps[0][0] != maps[1][0], f"Aunix maps check failed: {maps}")

    # V-04 / V-05: compositor ready, two rounds with distinct PIDs, clicks, unmaps, clean waits
    require("OS159_DISPLAY ready socket=wayland-0" in serial, f"{r['label']}: compositor ready")
    f1 = [m_ for m_ in FRAME_RE.finditer(serial) if m_.group(1) == "1"]
    require(len(f1) == 2, f"{r['label']}: expected 2 round-1/2 frame=1 events, got {len(f1)}")
    pid1, pid2 = int(f1[0].group(2)), int(f1[1].group(2))
    require(pid1 != pid2 and int(f1[0].group(3)) == 1000 and int(f1[1].group(3)) == 1000,
            f"{r['label']}: distinct round PIDs / UID 1000")
    require(serial.count("OS159_DISPLAY close ") == 2, f"{r['label']}: expected 2 close events")
    require(serial.count("OS159_DISPLAY unmapped ") == 2, f"{r['label']}: expected 2 unmapped events")
    # 5 clicks total: +, +, Reset, close1, close2 -> 10 button edges (down/up)
    buttons = BUTTON_RE.findall(serial)
    require(len(buttons) == 10, f"{r['label']}: expected 10 button edges, got {len(buttons)}")
    require(len(re.findall(r"OS159_SESSION wait role=launcher pid=\d+ status=0 rc=0", serial)) == 2,
            f"{r['label']}: launcher wait rc=0")
    require(re.search(r"OS159_SESSION wait role=compositor pid=\d+ status=15 rc=143", serial),
            f"{r['label']}: compositor SIGTERM wait")

    # Verify QMP event log exists and contains screendump + input-send-event
    qev = (d / "qmp_events.jsonl").read_text()
    require('"screendump"' in qev and '"input-send-event"' in qev, f"{r['label']}: missing QMP events")

    crops = check_window_frames(d, r)
    return dict(
        label=r["label"], mode=mode, pid=r["pid"],
        round_pids=[pid1, pid2], crops=crops,
        handshake=r["handshake"], guest=r["guest"], cleanup=r["cleanup"], total=r["total"],
    )


def check_batch(manifest_path: Path, batch_dir: Path, *, development: bool = False, verify_manifest: bool = True) -> dict:
    m = load(manifest_path)
    m_sha = sha(manifest_path)
    if verify_manifest:
        check_manifest(m, require_zcore=True, development=development)
    batch = read(batch_dir / "batch.json")
    require(batch["manifest"] == m_sha, "batch manifest mismatch")
    pids = set()
    tokens = set()
    out = {}
    for label, mode, _ in CASES:
        tok = batch["tokens"][label]
        require(tok not in tokens, f"duplicate token {label}")
        tokens.add(tok)
        res = check_run(batch_dir / label, m, m_sha, batch_id=batch["id"], expected_token=tok)
        require(res["mode"] == mode, f"wrong mode for {label}")
        require(res["pid"] not in pids, f"duplicate QEMU pid {res['pid']}")
        pids.add(res["pid"])
        out[label] = res
    # Cross-check pixel consistency between Aunix KVM baseline and all zCore runs!
    ref_crops = out["aunix"]["crops"]
    for label in ("tcg", "kvm1", "kvm2", "kvm3"):
        require(out[label]["crops"] == ref_crops, f"{label} pixel digests differ from Aunix baseline")
    return out


def main():
    t0 = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--batch", type=Path)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    scope()
    if args.run:
        m = load(args.manifest)
        m_sha = sha(args.manifest)
        check_manifest(m, require_zcore=(args.run.name != "aunix"), development=args.development)
        res = check_run(args.run, m, m_sha)
        print("OK", res["label"], f"{time.monotonic() - t0:.3f}s")
    else:
        require(args.batch is not None, "specify --batch or --run")
        res = check_batch(args.manifest, args.batch, development=args.development)
        print("OK batch", len(res), f"{time.monotonic() - t0:.3f}s")


if __name__ == "__main__":
    main()
