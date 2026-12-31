# zCore ARM64 Counter Standalone Window (`PLAN-159` / K-05 D)

This directory holds the self-contained ARM64 Linux ABI / graphical standalone window
harness for K-05 stage D (`PLAN-159`).

## Architecture

- **Explicit preparation only**: [prepare.py](prepare.py) builds the pure-Wayland ARM64
  `autonix-counter` package (stripping `linux-x11` from the temporary emitted crate),
  `emit-aunix-a2r-app`, C guest tools (`compositor`, `probe_dev`, `supervise`), the
  recursively resolved Nix `.so` + `DejaVuSans.ttf` closure (byte-verified against
  Aunix `root.raw`), `payload.ext4`, and the clean 24-patch zCore ARM64 UEFI +
  read-only VirtIO-Blk `rootfs.sfs` image ([kernel.py](kernel.py)).
- **No implicit builds**: [run.py](run.py), [check.py](check.py), [controls.py](controls.py),
  and [tests/test_zcore_arm64_window.py](../../../../tests/test_zcore_arm64_window.py)
  strictly consume frozen manifests and never invoke `cargo`, `gcc`, or `make`.
- **Host/guest boundary**: [run.py](run.py) drives QEMU strictly via PL011 serial and
  QMP (`input-send-event` + `screendump`), capturing `probe_fb.png` and
  `frame_0`/`frame_1`/`frame_2`/`frame_reset`/`frame_closed`/`frame_reopen` PNGs across
  Aunix ARM64 KVM, zCore ARM64 TCG, and 3× zCore ARM64 KVM cold boots.
- **Offline verification**: [check.py](check.py) re-validates the manifest, clean 24-patch
  replay, EFI + SFS contents, QMP acceleration booleans, §10 stage budgets, PL011 split,
  V-02/V-03/V-06 logs, distinct reopen PIDs, pixel state machine (`0 != 1 != 2`,
  `Reset == 0 == Reopen`, blank `frame_closed`), and cross-platform pixel identity
  between Aunix KVM and zCore TCG/KVM. [controls.py](controls.py) verifies 14 isolated
  corruption controls.

## Commands

```bash
P=/home/zpm/autostack/plan-artifacts/plan-159/auto-os

# 1. Explicit payload & kernel build
python3 experiments/zcore/arm64/window/prepare.py payload --out "$P/payload06" --jobs 4
python3 experiments/zcore/arm64/window/prepare.py kernel --payload "$P/payload06/manifest.json" --out "$P/formal01-kernel"

# 2. Full 5-boot acceptance matrix (aunix, tcg, kvm1, kvm2, kvm3)
python3 experiments/zcore/arm64/window/run.py --manifest "$P/formal01-kernel/manifest.json" --out "$P/formal01/batch"

# 3. Offline verification, negative controls, and unit tests (each <= 10.000 s)
python3 experiments/zcore/arm64/window/check.py --manifest "$P/formal01-kernel/manifest.json" --batch "$P/formal01/batch"
python3 experiments/zcore/arm64/window/controls.py --manifest "$P/formal01-kernel/manifest.json" --batch "$P/formal01/batch"
python3 -m unittest tests/test_zcore_arm64_window.py -v
```
