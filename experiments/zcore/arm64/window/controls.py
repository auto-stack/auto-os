"""PLAN-159 (K-05 D) isolated mutation negative controls (V-07, AC-06).

Copies a passing formal batch into a temporary directory, applies one targeted
corruption at a time, confirms the mutation changed the bytes, and verifies
check.check_batch() rejects every single one with the target assertion.
"""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from profile159 import P, read, require, scope, sha, write
import check


def run_controls(manifest_path: Path, batch_dir: Path) -> list[dict]:
    # Verify baseline passes first
    check.check_batch(manifest_path, batch_dir)
    cases = []

    MEDIA_IGNORE = shutil.ignore_patterns(
        "esp.img", "rootfs.sfs", "QEMU_EFI.fd", "Image", "initrd", "payload.ext4", "layer.qcow2",
    )

    def mutate_case(name: str, expect_sub: str, mutator):
        with TemporaryDirectory(dir=P / "tmp") as tmp:
            copy_dir = Path(tmp) / "batch"
            shutil.copytree(batch_dir, copy_dir, ignore=MEDIA_IGNORE)
            mutator(copy_dir)
            try:
                check.check_batch(manifest_path, copy_dir, verify_manifest=False)
            except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
                msg = str(exc)
                require(expect_sub in msg, f"control {name}: unexpected error '{msg}' (want '{expect_sub}')")
                cases.append(dict(name=name, rejected=True, error=msg))
                return
            raise AssertionError(f"control {name} was NOT rejected!")

    def patch_json(path: Path, fn):
        before = path.read_bytes()
        obj = json.loads(before)
        fn(obj)
        after = (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()
        require(before != after, f"mutation no-op on {path}")
        path.write_bytes(after)

    # 1. Wrong manifest hash in batch.json
    mutate_case("wrong_manifest", "batch manifest mismatch",
                lambda d: patch_json(d / "batch.json", lambda o: o.__setitem__("manifest", "0" * 64)))

    # 2. Cross-batch splice (different batch_id in kvm2)
    mutate_case("cross_batch_splice", "batch_id mismatch",
                lambda d: patch_json(d / "kvm2/record.json", lambda o: o.__setitem__("batch_id", "f" * 32)))

    # 3. Duplicate QEMU PID across kvm1 and kvm2
    def dup_pid(d: Path):
        p1 = read(d / "kvm1/record.json")["pid"]
        patch_json(d / "kvm2/record.json", lambda o: (o.__setitem__("pid", p1), o["peer"].__setitem__(0, p1)))
    mutate_case("duplicate_pid", "duplicate QEMU pid", dup_pid)

    # 4. KVM enabled=false in kvm1
    def kvm_disabled(d: Path):
        def fn(o):
            for i in range(len(o["qmp"]) - 1):
                if o["qmp"][i].get("execute") == "query-kvm":
                    o["qmp"][i + 1]["return"]["enabled"] = False
        patch_json(d / "kvm1/record.json", fn)
    mutate_case("kvm_disabled", "kvm.enabled mismatch", kvm_disabled)

    # 5. Swap frame_1 with frame_0 in kvm1 (pretend + click did nothing)
    def swap_frame1(d: Path):
        shutil.copyfile(d / "kvm1/frame_0.png", d / "kvm1/frame_1.png")
        new_sha = sha(d / "kvm1/frame_1.png")
        def fn(o):
            for c in o["captures"]:
                if c["step"] == "frame_1":
                    c["sha256"] = new_sha
        patch_json(d / "kvm1/record.json", fn)
    mutate_case("swap_frame1_with_frame0", "frame_0 == frame_1", swap_frame1)

    # 6. Swap frame_reset with frame_2 in kvm1 (Reset failed)
    def swap_reset(d: Path):
        shutil.copyfile(d / "kvm1/frame_2.png", d / "kvm1/frame_reset.png")
        new_sha = sha(d / "kvm1/frame_reset.png")
        def fn(o):
            for c in o["captures"]:
                if c["step"] == "frame_reset":
                    c["sha256"] = new_sha
        patch_json(d / "kvm1/record.json", fn)
    mutate_case("swap_reset_with_frame2", "frame_reset != frame_0", swap_reset)

    # 7. Delete frame_closed in kvm1
    mutate_case("missing_frame_closed", "frame_closed",
                lambda d: (d / "kvm1/frame_closed.png").unlink())

    # 8. Replace frame_closed with frame_0 (window still visible after close)
    def visible_after_close(d: Path):
        shutil.copyfile(d / "kvm1/frame_0.png", d / "kvm1/frame_closed.png")
        new_sha = sha(d / "kvm1/frame_closed.png")
        def fn(o):
            for c in o["captures"]:
                if c["step"] == "frame_closed":
                    c["sha256"] = new_sha
        patch_json(d / "kvm1/record.json", fn)
    mutate_case("visible_after_close", "still visible", visible_after_close)

    # 9. Duplicate PID on reopen in kvm1
    def same_reopen_pid(d: Path):
        p = read(d / "kvm1/record.json")["rounds"][0]["pid"]
        patch_json(d / "kvm1/record.json", lambda o: o["rounds"][1].__setitem__("pid", p))
    mutate_case("same_reopen_pid", "round PIDs", same_reopen_pid)

    # 10. Remove bad_reject verification from serial.raw/serial.log in aunix
    def drop_bad_reject(d: Path):
        s = (d / "aunix/serial.log").read_text()
        s2 = s.replace("OS159_VERIFY kind=bad_reject", "OS159_VERIFY kind=removed")
        require(s != s2, "bad_reject not found")
        (d / "aunix/serial.log").write_text(s2)
        new_sha = sha(d / "aunix/serial.log")
        patch_json(d / "aunix/record.json", lambda o: o["logs"].__setitem__("serial.log", new_sha))
    mutate_case("drop_bad_reject", "bad_reject", drop_bad_reject)

    # 11. Exceed KVM 30s timing budget
    mutate_case("kvm_over_budget", "guest 30.001 > 30",
                lambda d: patch_json(d / "kvm1/record.json", lambda o: o.__setitem__("guest", 30.001)))

    # 12. Exceed QMP 10s handshake budget
    mutate_case("qmp_over_budget", "handshake 10.001",
                lambda d: patch_json(d / "tcg/record.json", lambda o: o.__setitem__("handshake", 10.001)))

    # 13. Tamper Aunix root.raw base_after digest
    mutate_case("aunix_root_mutated", "root.raw modified",
                lambda d: patch_json(d / "aunix/record.json", lambda o: o.__setitem__("base_after", "1" * 64)))

    # 14. Corrupt PL011 serial.log vs serial.raw split
    def bad_pl011(d: Path):
        (d / "kvm1/serial.log").write_bytes((d / "kvm1/serial.log").read_bytes() + b"X")
        new_sha = sha(d / "kvm1/serial.log")
        patch_json(d / "kvm1/record.json", lambda o: o["logs"].__setitem__("serial.log", new_sha))
    mutate_case("bad_pl011_split", "PL011 user split", bad_pl011)

    return cases


def main():
    t0 = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--batch", type=Path, required=True)
    args = parser.parse_args()
    scope()
    cases = run_controls(args.manifest, args.batch)
    print(f"OK controls {len(cases)}/{len(cases)} {time.monotonic() - t0:.3f}s")
    for c in cases:
        print(f"  - {c['name']}: {c['error']}")


if __name__ == "__main__":
    main()
