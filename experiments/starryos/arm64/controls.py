"""PLAN-163 isolated offline mutation controls (>= 16 negative controls, <= 10.000s total)."""
import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

from check import verify_suite
from profile163 import P, plain, read, require, scope, sha, write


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
    ap = argparse.ArgumentParser(description="PLAN-163 isolated mutation controls")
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
        with tempfile.TemporaryDirectory(prefix=f"os163_{name}_", dir=P) as td:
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

    # 1. Manifest tampered kernel SHA-256
    def c01(d, mp):
        _patch_json(mp, lambda m: m["starryos"]["bin"].__setitem__("sha256", "0" * 64))
        _patch_json(d / "summary.json", lambda s: s.__setitem__("manifest", sha(mp)))
    run_ctrl("manifest_bad_kernel_sha", "starryos.bin digest", c01, copy_manifest=True)

    # 2. K-01 hello-ac.elf stdout corrupted
    run_ctrl(
        "k01_bad_hello_hex", "hello-ac.elf mismatch",
        lambda d, _: _patch_serial(d, "kvm_k01", b"48656c6c6f2c20776f726c64210a", b"48656c6c6f2c20776f726c642100"),
    )

    # 3. K-01 tampered package erroneously accepted (rc=0)
    run_ctrl(
        "k01_bad_pkg_allowed", "verify bad rq failed",
        lambda d, _: _patch_serial(d, "kvm_k01", b"OS163_VERIFY kind=bad mode=rq rc=1 spawns=0", b"OS163_VERIFY kind=bad mode=rq rc=0 spawns=0"),
    )

    # 4. K-01 IPC probe failed
    run_ctrl(
        "k01_bad_ipc", "ipc_probe ipc failed",
        lambda d, _: _patch_serial(d, "kvm_k01", b"flock=ok shm=ok all=ok", b"flock=ok shm=ok all=fail"),
    )

    # 5. Fake StarryOS uname (pretending Linux/Aunix)
    run_ctrl(
        "k01_fake_starry_uname", "StarryOS aarch64 uname",
        lambda d, _: _patch_serial(d, "kvm_k01", b"nodename=starry", b"nodename=spark"),
    )

    # 6. K-02 independent Reset did not return to 0
    run_ctrl(
        "ind_reset_not_zero", "independent reset != 0",
        lambda d, _: _swap_png(d, "kvm_ind", "r1_frame_reset", d / "kvm_ind/r1_frame_2.png"),
    )

    # 7. K-02 independent reopen did not start at 0
    run_ctrl(
        "ind_reopen_stale", "independent reopen != 0",
        lambda d, _: _swap_png(d, "kvm_ind", "r2_frame_0", d / "kvm_ind/r1_frame_1.png"),
    )

    # 8. K-02 explicit missing HostLost exit
    run_ctrl(
        "exp_missing_hostlost", "ClientExit::HostLost",
        lambda d, _: _patch_serial(d, "kvm_exp", b"[autodesk-client] exit=HostLost", b"[autodesk-client] exit=WindowClosed"),
    )

    # 9. K-02 explicit erroneously auto-spawned rqhost
    run_ctrl(
        "exp_auto_spawned", "explicit auto-spawned rqhost",
        lambda d, _: _patch_serial(
            d, "kvm_exp", b"OS163_EXPLICIT host_ready ",
            b"[auto-os-launch] rqhost session host absent; spawned /run/os153/bin/auto-ui-tool pid=99 listening after 90ms\nOS163_EXPLICIT host_ready ",
        ),
    )

    # 10. K-02 explicit window still visible after F8 SIGTERM
    run_ctrl(
        "exp_not_blank", "rect not cleared",
        lambda d, _: _swap_png(d, "kvm_exp", "closed", d / "kvm_exp/open.png"),
    )

    # 11. K-03 auto-RQHost listen time exceeds 5000ms budget
    def c11(d, _):
        raw = (d / "kvm_r1_boot1/serial.raw").read_bytes()
        import re
        m = re.search(rb"listening after \d+ms", raw)
        require(m is not None, "listening after not found")
        _patch_serial(d, "kvm_r1_boot1", m.group(0), b"listening after 5500ms")
    run_ctrl("b1_rq_listen_over_budget", "> 5000ms", c11)

    # 12. K-03 adopt left leaked descendant (bad_desc=1)
    run_ctrl(
        "b1_adopt_bad_desc", "adopt descendant reap failed",
        lambda d, _: _patch_serial(d, "kvm_r1_boot1", b"bad_desc=0", b"bad_desc=1"),
    )

    # 13. K-03 Boot 1 NVMe ext4 disk unchanged (even when Boot 2 mounts the same unchanged sha)
    def c13(d, _):
        b0 = read(d / "kvm_r1_boot1/record.json")["data_before_sha"]
        _patch_json(d / "kvm_r1_boot1/record.json", lambda r: r.__setitem__("data_after_sha", b0))
        _patch_json(d / "kvm_r1_boot2/record.json", lambda r: r.__setitem__("data_before_sha", b0))
    run_ctrl("b1_disk_unchanged", "NVMe ext4 disk unchanged", c13)

    # 14. K-03 Boot 2 persistence chain broken (wrong disk mounted)
    run_ctrl(
        "b2_persist_chain_broken", "did not mount boot1 persisted NVMe disk",
        lambda d, _: _patch_json(
            d / "kvm_r1_boot2/record.json", lambda r: r.__setitem__("data_before_sha", "f" * 64)
        ),
    )

    # 15. K-03 Boot 2 wrong persist_nonce readback
    def c15(d, _):
        pn = read(d / "kvm_r1_boot2/record.json")["persist_nonce"].encode()
        _patch_serial(d, "kvm_r1_boot2", b"OS162_NOTES loaded rev=3 nonce=" + pn, b"OS162_NOTES loaded rev=3 nonce=wrong_nonce")
    run_ctrl("b2_wrong_persist_nonce", "missing notes loaded rev=3", c15)

    # 16. K-03 Boot 2 reboot pixel mismatch (rendered rev=0 instead of rev=3)
    run_ctrl(
        "b2_reboot_pixel_mismatch", "reboot NotesPad rev=3 pixel mismatch",
        lambda d, _: _swap_png(d, "kvm_r1_boot2", "b2_both_open", d / "kvm_r1_boot1/b1_both_open.png"),
    )

    # 17. Fake KVM accelerator (query-kvm enabled=false on KVM boot)
    def c17(d, _):
        def fn(r):
            for entry in r["qmp"]:
                if isinstance(entry, dict) and "return" in entry and isinstance(entry["return"], dict) and "enabled" in entry["return"]:
                    entry["return"]["enabled"] = False
        _patch_json(d / "kvm_r1_boot1/record.json", fn)
    run_ctrl("kvm_fake_accel", "kvm.enabled mismatch", c17)

    # 18. Forbidden -icount flag on KVM boot
    run_ctrl(
        "kvm_forbidden_icount", "forbidden -icount on KVM",
        lambda d, _: _patch_json(d / "kvm_r1_boot1/record.json", lambda r: r["argv"].append("-icount")),
    )

    elapsed = round(time.monotonic() - t0, 3)
    require(elapsed <= 10.0, f"controls exceeded 10.000s budget: {elapsed}s")
    out = dict(plan="PLAN-163", controls_passed=len(results), elapsed_seconds=elapsed, results=results)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
