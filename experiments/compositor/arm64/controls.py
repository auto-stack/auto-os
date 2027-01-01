"""PLAN-164 isolated offline mutation controls (18 negative controls, <= 10.000s total)."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

from check import verify_suite
from profile164 import P, plain, read, require, scope, sha, write


def _patch_json(path: Path, fn):
    data = read(path)
    fn(data)
    if path.exists():
        path.unlink()
    write(path, data)


def _patch_serial(run_dir: Path, label: str, old: bytes, new: bytes):
    d = run_dir / label
    p = d / "serial.raw"
    raw = p.read_bytes()
    require(old in raw, f"pattern {old!r} not found in {label}/serial.raw")
    raw = raw.replace(old, new, 1)
    p.unlink()
    p.write_bytes(raw)
    _patch_json(d / "record.json", lambda r: r["logs"].__setitem__("serial.raw", sha(p)))


def _patch_serial_re(run_dir: Path, label: str, pat: bytes, repl: bytes):
    d = run_dir / label
    p = d / "serial.raw"
    raw = p.read_bytes()
    m = re.search(pat, raw)
    require(m is not None, f"regex {pat!r} not found in {label}/serial.raw")
    raw = raw[: m.start()] + repl + raw[m.end() :]
    p.unlink()
    p.write_bytes(raw)
    _patch_json(d / "record.json", lambda r: r["logs"].__setitem__("serial.raw", sha(p)))


def _swap_png(run_dir: Path, label: str, dst_step: str, src_path: Path):
    d = run_dir / label
    dst = d / f"{dst_step}.png"
    src_bytes = src_path.read_bytes()
    dst.unlink()
    dst.write_bytes(src_bytes)
    h = sha(dst)

    def upd(r):
        for c in r["captures"]:
            if c["step"] == dst_step:
                c["sha256"] = h

    _patch_json(d / "record.json", upd)


def main():
    ap = argparse.ArgumentParser(description="PLAN-164 isolated mutation controls")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--run", required=True)
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    m_path = plain(Path(args.manifest))
    r_dir = plain(Path(args.run))

    # Sanity check: unmodified formal suite must pass first
    verify_suite(m_path, r_dir)

    results = []

    def run_ctrl(name: str, expect: str, mutator, *, copy_manifest: bool = False):
        with tempfile.TemporaryDirectory(prefix=f"os164_{name}_", dir=P) as td:
            tmp = Path(td)
            run_copy = tmp / "run"
            shutil.copytree(r_dir, run_copy, copy_function=os.link)
            mp = m_path
            if copy_manifest:
                mp = tmp / "manifest.json"
                shutil.copyfile(m_path, mp)
            mutator(run_copy, mp)
            try:
                verify_suite(mp, run_copy, verify_manifest=copy_manifest)
            except ValueError as exc:
                msg = str(exc)
                require(expect in msg, f"{name}: unexpected rejection {msg!r} (want {expect!r})")
                results.append(dict(control=name, status="rejected", reason=msg))
                return
            raise AssertionError(f"{name}: verifier failed to reject mutated input!")

    # 1. Manifest tampered compositor binary SHA-256
    def c01(d, mp):
        _patch_json(mp, lambda m: m["compositor"]["bin"].__setitem__("sha256", "0" * 64))
        _patch_json(d / "summary.json", lambda s: s.__setitem__("manifest", sha(mp)))
    run_ctrl("manifest_bad_comp_sha", "compositor.bin digest", c01, copy_manifest=True)

    # 2. Forbidden dynamic library dependency (libwayland-server.so) in manifest
    def c02(d, mp):
        _patch_json(mp, lambda m: m["compositor"]["needed"].append("libwayland-server.so.0"))
        _patch_json(d / "summary.json", lambda s: s.__setitem__("manifest", sha(mp)))
    run_ctrl("manifest_forbidden_libwayland", "forbidden dynamic dep libwayland", c02, copy_manifest=True)

    # 3. Missing DRM/KMS atomic=1 readiness
    run_ctrl(
        "drm_missing_atomic", "missing DRM/KMS atomic=1",
        lambda d, _: _patch_serial(d, "starry_direct", b"mode=1024x600 atomic=1", b"mode=1024x600 atomic=0"),
    )

    # 4. Forbidden /dev/fb0 fallback leaked in serial output
    run_ctrl(
        "forbidden_fb0_fallback", "forbidden legacy compositor or fb0",
        lambda d, _: _patch_serial(d, "starry_direct", b"dev=/dev/dri/card0", b"dev=/dev/fb0"),
    )

    # 5. Direct scanout never actually committed (direct_commits=0)
    run_ctrl(
        "direct_zero_commits", "direct_commits=0 < 2",
        lambda d, _: _patch_serial_re(d, "starry_direct", rb"direct_commits=\d+", b"direct_commits=0"),
    )

    # 6. Idle commits non-zero (spurious commit during 550ms idle)
    run_ctrl(
        "direct_nonzero_idle_commits", "idle_commits=1 != 0",
        lambda d, _: _patch_serial(d, "starry_direct", b"idle_commits=0", b"idle_commits=1"),
    )

    # 7. --force-composite erroneously performed direct scanout
    run_ctrl(
        "fc_erroneous_direct", "direct_commits=1 != 0 on --force-composite",
        lambda d, _: _patch_serial(d, "starry_force_comp", b"direct_commits=0", b"direct_commits=1"),
    )

    # 8. Direct vs --force-composite pixel mismatch
    run_ctrl(
        "fc_pixel_mismatch", "direct vs force-composite pixel mismatch",
        lambda d, _: _swap_png(d, "starry_force_comp", "fc_fs_open", d / "starry_direct/dir_fs_popup.png"),
    )

    # 9. Direct scanout return pixel mismatch vs initial fullscreen
    run_ctrl(
        "dir_return_pixel_mismatch", "returned direct scanout pixel mismatch",
        lambda d, _: _swap_png(d, "starry_direct", "dir_fs_returned", d / "starry_direct/dir_fs_popup.png"),
    )

    # 10. Missing SIGKILL crash disconnect reason on Slot 2
    run_ctrl(
        "b1_missing_crash_disconnect", "missing slot=2 reason=disconnect",
        lambda d, _: _patch_serial(d, "starry_r1_boot1", b"reason=disconnect", b"reason=normal"),
    )

    # 11. Compositor client_disconnects counter zero
    run_ctrl(
        "b1_zero_client_disconnects", "client_disconnects == 0",
        lambda d, _: _patch_serial_re(d, "starry_r1_boot1", rb"client_disconnects=\d+", b"client_disconnects=0"),
    )

    # 12. Crash slot pixels not cleared after SIGKILL
    run_ctrl(
        "b1_crash_rect_not_cleared", "rect not cleared",
        lambda d, _: _swap_png(d, "starry_r1_boot1", "b1_after_crash", d / "starry_r1_boot1/b1_crash_mapped.png"),
    )

    # 13. auto-RQHost listen time exceeds 5000ms budget
    run_ctrl(
        "b1_rq_listen_over_budget", "> 5000ms",
        lambda d, _: _patch_serial_re(d, "starry_r1_boot1", rb"listening after \d+ms", b"listening after 5400ms"),
    )

    # 14. adopt left leaked descendant (bad_desc=1)
    run_ctrl(
        "b1_adopt_bad_desc", "adopt descendant reap failed",
        lambda d, _: _patch_serial(d, "starry_r1_boot1", b"bad_desc=0", b"bad_desc=1"),
    )

    # 15. Boot 1 NVMe ext4 disk unchanged
    def c15(d, _):
        b0 = read(d / "starry_r1_boot1/record.json")["data_before_sha"]
        _patch_json(d / "starry_r1_boot1/record.json", lambda r: r.__setitem__("data_after_sha", b0))
        _patch_json(d / "starry_r1_boot2/record.json", lambda r: r.__setitem__("data_before_sha", b0))
    run_ctrl("b1_disk_unchanged", "NVMe ext4 disk unchanged", c15)

    # 16. Boot 2 persistence chain broken
    run_ctrl(
        "b2_persist_chain_broken", "did not mount boot1 persisted NVMe disk",
        lambda d, _: _patch_json(
            d / "starry_r1_boot2/record.json", lambda r: r.__setitem__("data_before_sha", "f" * 64)
        ),
    )

    # 17. Boot 2 reboot pixel mismatch (rendered rev=0 instead of rev=3)
    run_ctrl(
        "b2_reboot_pixel_mismatch", "reboot NotesPad rev=3 pixel mismatch",
        lambda d, _: _swap_png(d, "starry_r1_boot2", "b2_both_open", d / "starry_r1_boot1/b1_after_crash.png"),
    )

    # 18. Fake KVM accelerator (query-kvm enabled=false)
    def c18(d, _):
        def fn(r):
            for entry in r["qmp"]:
                if isinstance(entry, dict) and "return" in entry and isinstance(entry["return"], dict) and "enabled" in entry["return"]:
                    entry["return"]["enabled"] = False
        _patch_json(d / "starry_direct/record.json", fn)
    run_ctrl("kvm_fake_accel", "kvm.enabled mismatch", c18)

    elapsed = round(time.monotonic() - t0, 3)
    require(elapsed <= 10.0, f"controls exceeded 10.000s budget: {elapsed}s")
    out = dict(plan="PLAN-164", controls_passed=len(results), elapsed_seconds=elapsed, results=results)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
