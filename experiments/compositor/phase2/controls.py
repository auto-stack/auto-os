"""PLAN-165 isolated offline mutation controls (18 negative controls, <= 10.000s total)."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

from check import verify_suite
from profile165 import EXPECTED_TYPED_TEXT, P, plain, read, require, scope, sha, write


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
    ap = argparse.ArgumentParser(description="PLAN-165 isolated mutation controls")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--run", required=True)
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    m_path = plain(Path(args.manifest))
    r_dir = plain(Path(args.run))

    verify_suite(m_path, r_dir)

    results = []

    def run_ctrl(name: str, expect: str, mutator, *, copy_manifest: bool = False):
        with tempfile.TemporaryDirectory(prefix=f"os165_{name}_", dir=P) as td:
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

    # 1. Manifest tampered compositor SHA
    def c01(d, mp):
        _patch_json(mp, lambda m: m["compositor"]["bin"].__setitem__("sha256", "0" * 64))
        _patch_json(d / "summary.json", lambda s: s.__setitem__("manifest", sha(mp)))
    run_ctrl("manifest_bad_comp_sha", "compositor.bin digest", c01, copy_manifest=True)

    # 2. Forbidden libxkbcommon dynamic dep in compositor binary
    def c02(d, mp):
        _patch_json(mp, lambda m: m["compositor"]["needed"].append("libxkbcommon.so.0"))
        _patch_json(d / "summary.json", lambda s: s.__setitem__("manifest", sha(mp)))
    run_ctrl("manifest_forbidden_libxkbcommon", "forbidden dynamic dep libxkbcommon", c02, copy_manifest=True)

    # 3. XKB keymap failed on sender
    run_ctrl(
        "xkb_sender_keymap_failed", "sender XKB keymap failed",
        lambda d, _: _patch_serial(d, "starry_xkb_clip", b"OS165_XKB keymap_ok=1 role=sender ", b"OS165_XKB keymap_ok=0 role=sender "),
    )

    # 4. XKB Shift modifier broken (decoded lowercase instead of aUtOS-165)
    run_ctrl(
        "xkb_shift_modifier_broken", "XKB decoded text mismatch",
        lambda d, _: _patch_serial(d, "starry_xkb_clip", EXPECTED_TYPED_TEXT.encode(), b"autos-165"),
    )

    # 5. Cross-client clipboard transfer zero
    run_ctrl(
        "clip_zero_transfers", "clipboard_transfers == 0",
        lambda d, _: _patch_serial_re(d, "starry_xkb_clip", rb"clipboard_transfers=\d+", b"clipboard_transfers=0"),
    )

    # 6. Receiver clipboard text corrupted
    run_ctrl(
        "clip_receiver_corrupted", "receiver clipboard text mismatch",
        lambda d, _: _patch_serial(
            d, "starry_xkb_clip",
            f"OS165_CLIP received role=receiver mime=text/plain;charset=utf-8 len={len(EXPECTED_TYPED_TEXT)} text={EXPECTED_TYPED_TEXT}".encode(),
            b"OS165_CLIP received role=receiver mime=text/plain;charset=utf-8 len=9 text=WRONG-999",
        ),
    )

    # 7. Software cursor fallback count zero on 1-plane GPU
    run_ctrl(
        "planes_missing_sw_cursor_fallback", "sw_cursor_fallbacks >= 1",
        lambda d, _: _patch_serial_re(d, "starry_xkb_clip", rb"sw_cursor_fallbacks=\d+", b"sw_cursor_fallbacks=0"),
    )

    # 8. Missing PRIME dmabuf import
    run_ctrl(
        "dmabuf_zero_imports", "dmabuf_imports == 0",
        lambda d, _: _patch_serial_re(d, "starry_dmabuf_dir", rb"dmabuf_imports=\d+", b"dmabuf_imports=0"),
    )

    # 9. Zero dmabuf direct scanout commits
    run_ctrl(
        "dmabuf_zero_direct_commits", "dmabuf_direct_commits < 2",
        lambda d, _: _patch_serial_re(d, "starry_dmabuf_dir", rb"dmabuf_direct_commits=\d+", b"dmabuf_direct_commits=0"),
    )

    # 10. dmabuf --force-composite erroneously did direct scanout
    run_ctrl(
        "dmabuf_fc_erroneous_direct", "dmabuf_direct_commits != 0 on --force-composite",
        lambda d, _: _patch_serial(d, "starry_dmabuf_fc", b"dmabuf_direct_commits=0", b"dmabuf_direct_commits=1"),
    )

    # 11. dmabuf direct vs --force-composite pixel mismatch
    run_ctrl(
        "dmabuf_fc_pixel_mismatch", "dmabuf direct vs force-composite pixel mismatch",
        lambda d, _: _swap_png(d, "starry_dmabuf_fc", "dmabuf_fc_open", d / "starry_dmabuf_dir/dmabuf_dir_popup.png"),
    )

    # 12. dmabuf idle_commits non-zero
    run_ctrl(
        "dmabuf_nonzero_idle_commits", "idle_commits != 0",
        lambda d, _: _patch_serial(d, "starry_dmabuf_dir", b"idle_commits=0", b"idle_commits=1"),
    )

    # 13. Translucent fullscreen ARGB8888 NOT rejected (regression to PLAN-164 shortcut)
    run_ctrl(
        "alpha_translucent_not_rejected", "translucent fullscreen was not rejected",
        lambda d, _: _patch_serial(d, "starry_alpha_gate", b"reason=translucent_fullscreen", b"reason=other"),
    )

    # 14. Alpha gate translucent_fs_rejects counter zero
    run_ctrl(
        "alpha_zero_reject_counter", "translucent_fs_rejects == 0",
        lambda d, _: _patch_serial_re(d, "starry_alpha_gate", rb"translucent_fs_rejects=\d+", b"translucent_fs_rejects=0"),
    )

    # 15. Alpha gate failed to enter direct scanout after set_opaque_region
    run_ctrl(
        "alpha_no_direct_after_opaque", "did not transition to direct after set_opaque_region",
        lambda d, _: _patch_serial(d, "starry_alpha_gate", b"to=direct fb=", b"to=composite fb="),
    )

    # 16. DPMS missing atomic ACTIVE=0 sleep
    run_ctrl(
        "dpms_missing_active_off", "missing atomic DPMS off",
        lambda d, _: _patch_serial(d, "starry_dpms", b"OS165_COMP dpms state=off active=0", b"OS165_COMP dpms state=noop active=1"),
    )

    # 17. DPMS spurious commit during sleep (dpms_sleep_commits=1)
    run_ctrl(
        "dpms_spurious_sleep_commit", "dpms_sleep_commits != 0",
        lambda d, _: _patch_serial(d, "starry_dpms", b"dpms_sleep_commits=0", b"dpms_sleep_commits=1"),
    )

    # 18. DPMS wake framebuffer mismatch vs before_sleep
    run_ctrl(
        "dpms_wake_pixel_mismatch", "wake framebuffer pixel mismatch",
        lambda d, _: _swap_png(d, "starry_dpms", "dpms_after", d / "starry_dmabuf_dir/dmabuf_dir_popup.png"),
    )

    elapsed = round(time.monotonic() - t0, 3)
    require(elapsed <= 10.0, f"controls exceeded 10.000s budget: {elapsed}s")
    out = dict(plan="PLAN-165", controls_passed=len(results), elapsed_seconds=elapsed, results=results)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
