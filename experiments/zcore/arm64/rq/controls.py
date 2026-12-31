"""PLAN-160 (K-05 E) isolated mutation negative controls (16 targeted corruptions).

Copies a passing formal suite (excluding heavy VM images) into a temporary
directory, applies one targeted mutation per case, confirms the file bytes
changed, and verifies check.check_suite() rejects every mutation with the
expected assertion. Runs strictly <= 10.000 s.
"""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from profile160 import P, read, require, scope, sha
import check as chk160

MEDIA_IGNORE = shutil.ignore_patterns(
    "esp.img", "rootfs.sfs", "QEMU_EFI.fd", "Image", "initrd", "payload.ext4", "layer.qcow2",
)


def run_controls(manifest_path: Path, suite_dir: Path) -> list[dict]:
    # Verify unmodified formal suite (including full manifest & 25-patch replay) passes once.
    chk160.check_suite(manifest_path, suite_dir)
    cases = []

    def mutate_case(name: str, expect_sub: str, mutator):
        with TemporaryDirectory(dir=P / "tmp") as tmp:
            copy_dir = Path(tmp) / "suite"
            shutil.copytree(suite_dir, copy_dir, ignore=MEDIA_IGNORE)
            mutator(copy_dir)
            try:
                chk160.check_suite(manifest_path, copy_dir, verify_manifest=False)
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

    def patch_serial_aunix(d: Path, old: str, new: str):
        p = d / "aunix/serial.log"
        s = p.read_text()
        s2 = s.replace(old, new, 1)
        require(s != s2, f"pattern not found: {old}")
        p.write_text(s2)
        h = sha(p)
        patch_json(d / "aunix/record.json", lambda o: o["logs"].__setitem__("serial.log", h))

    def patch_serial_zcore(d: Path, rel_dir: str, old: bytes, new: bytes):
        raw_p = d / rel_dir / "serial.raw"
        raw = raw_p.read_bytes()
        idx = raw.find(old)
        require(idx >= 0, f"bytes not found in {raw_p}: {old!r}")
        raw2 = raw[:idx] + new + raw[idx + len(old):]
        require(raw2 != raw, "raw mutation no-op")
        raw_p.write_bytes(raw2)
        user, kern = chk160.ab.split_uart(raw2)
        (d / rel_dir / "serial.log").write_bytes(user)
        (d / rel_dir / "kernel.log").write_bytes(kern)
        hs = {n: sha(d / rel_dir / n) for n in ("serial.raw", "serial.log", "kernel.log")}
        patch_json(d / rel_dir / "record.json", lambda o: o["logs"].update(hs))

    # 1. Wrong manifest hash in suite.json
    mutate_case("wrong_manifest", "suite manifest mismatch",
                lambda d: patch_json(d / "suite.json", lambda o: o.__setitem__("manifest", "0" * 64)))

    # 2. Cross-round splice (round2/rq has wrong batch_id)
    mutate_case("cross_round_splice", "batch_id mismatch",
                lambda d: patch_json(d / "round2/rq/record.json", lambda o: o.__setitem__("batch_id", "f" * 32)))

    # 3. Duplicate QEMU PID between round1/rq and round2/rq
    def dup_pid(d: Path):
        p1 = read(d / "round1/rq/record.json")["pid"]
        patch_json(d / "round2/rq/record.json", lambda o: (o.__setitem__("pid", p1), o["peer"].__setitem__(0, p1)))
        patch_json(d / "round2/rq/case_summary.json", lambda o: o["boots"][0].__setitem__("pid", p1))
    mutate_case("duplicate_pid", "expected 23 distinct QEMU pids", dup_pid)

    # 4. KVM enabled=false in round1/rq
    def kvm_disabled(d: Path):
        def fn(o):
            for i in range(len(o["qmp"]) - 1):
                if o["qmp"][i].get("execute") == "query-kvm":
                    o["qmp"][i + 1]["return"]["enabled"] = False
        patch_json(d / "round1/rq/record.json", fn)
    mutate_case("kvm_disabled", "kvm.enabled mismatch", kvm_disabled)

    # 5. KVM case_total exceeds 10.000 s budget
    mutate_case("kvm_case_over_10s", "case_total 10.001s > 10.0s",
                lambda d: patch_json(d / "round1/rq/case_summary.json", lambda o: o.__setitem__("case_total", 10.001)))

    # 6. Forged case_total smaller than sum of boot totals
    mutate_case("forged_case_total", "forged case_total",
                lambda d: patch_json(d / "round1/rq/case_summary.json", lambda o: o.__setitem__("case_total", 0.01)))

    # 7. Auto-RQHost listen readiness > 5000 ms
    def slow_rqhost(d: Path):
        import re
        raw_p = d / "round1/rq/serial.raw"
        raw = raw_p.read_bytes()
        m = re.search(rb"listening after (\d+)ms", raw)
        require(m is not None, "listening after not found")
        patch_serial_zcore(d, "round1/rq", m.group(0), b"listening after 5001ms")
    mutate_case("rqhost_over_5000ms", "5001ms > 5000ms", slow_rqhost)

    # 8. Orphaned/unreaped auto-RQHost descendant (bad_desc=1)
    mutate_case("adopt_bad_descendant", "adopt summaries",
                lambda d: patch_serial_zcore(d, "round1/rq",
                                             b"direct_rc=0 descendants=1 bad_desc=0",
                                             b"direct_rc=0 descendants=1 bad_desc=1"))

    # 9. Explicit mode misses HostLost
    mutate_case("explicit_missing_hostlost", "ClientExit::HostLost",
                lambda d: patch_serial_zcore(d, "round1/explicit",
                                             b"[autodesk-client] exit=HostLost",
                                             b"[autodesk-client] exit=NormalOK"))

    # 10. Explicit mode missing QMP F8 event
    def drop_f8(d: Path):
        p = d / "round1/explicit/qmp_events.jsonl"
        s = p.read_text()
        s2 = s.replace('"f8"', '"f9"')
        require(s != s2, "f8 not found")
        p.write_text(s2)
    mutate_case("explicit_missing_f8", "missing QMP f8", drop_f8)

    # 11. Explicit mode illegally auto-spawns rqhost
    mutate_case("explicit_auto_spawned", "explicit auto-spawned rqhost",
                lambda d: patch_serial_zcore(d, "round1/explicit",
                                             b"OS160_EXPLICIT host_ready",
                                             b"rqhost session host absent OS160_EXPLICIT host_ready"))

    # 12. Independent mode unexpectedly touches rqhost
    mutate_case("independent_touched_rqhost", "unexpected rqhost",
                lambda d: patch_serial_zcore(d, "round1/independent",
                                             b"OS160_SESSION mode_done=independent",
                                             b"[rqhost] leak OS160_SESSION mode_done=independent"))

    # 13. Swap frame_1 with frame_0 in round1/rq (+ click no-op)
    def swap_rq_frame1(d: Path):
        shutil.copyfile(d / "round1/rq/frame_0.png", d / "round1/rq/frame_1.png")
        h = sha(d / "round1/rq/frame_1.png")
        def fn(o):
            for c in o["captures"]:
                if c["step"] == "frame_1":
                    c["sha256"] = h
        patch_json(d / "round1/rq/record.json", fn)
    mutate_case("swap_rq_frame1", "frame_0 == frame_1", swap_rq_frame1)

    # 14. Window still visible after F8 HostLost close
    def exp_still_visible(d: Path):
        shutil.copyfile(d / "round1/explicit/frame_0.png", d / "round1/explicit/frame_closed.png")
        h = sha(d / "round1/explicit/frame_closed.png")
        def fn(o):
            for c in o["captures"]:
                if c["step"] == "frame_closed":
                    c["sha256"] = h
        patch_json(d / "round1/explicit/record.json", fn)
    mutate_case("explicit_visible_after_f8", "still visible", exp_still_visible)

    # 15. Tampered bad-rq accepted (rc=0)
    mutate_case("bad_rq_accepted", "verify bad rq",
                lambda d: patch_serial_aunix(d, "OS160_VERIFY kind=bad mode=rq rc=", "OS160_VERIFY kind=bad mode=rq rc=0 x="))

    # 16. Corrupt PL011 serial.log vs serial.raw split
    def bad_pl011(d: Path):
        p = d / "round1/native/serial.log"
        p.write_bytes(p.read_bytes() + b"X")
        h = sha(p)
        patch_json(d / "round1/native/record.json", lambda o: o["logs"].__setitem__("serial.log", h))
    mutate_case("bad_pl011_split", "PL011 user split", bad_pl011)

    return cases


def main():
    t0 = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--suite", type=Path, required=True)
    args = parser.parse_args()
    scope()
    cases = run_controls(args.manifest, args.suite)
    print(f"OK controls {len(cases)}/{len(cases)} {time.monotonic() - t0:.3f}s")
    for c in cases:
        print(f"  - {c['name']}: {c['error']}")


if __name__ == "__main__":
    main()
