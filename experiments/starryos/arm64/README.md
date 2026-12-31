# Spark ARM64 StarryOS Replay (`PLAN-163` · Track 1b)

End-to-end K-01 → K-03 replay of upstream **StarryOS** (`rcore-os/tgoskits@79fe50912188a2067acfe85d2a0b1c706cb39c96`, **0 kernel patches**) on Spark ARM64 (`aarch64`) under both native KVM (`-machine virt,gic-version=3,its=off -accel kvm -cpu host -smp 2`) and QEMU TCG (`-accel tcg -cpu cortex-a72 -smp 1 -icount shift=auto,sleep=on`), cross-checked pixel-for-pixel against live Aunix ARM64 KVM ground truth.

## Scope & Frozen Inputs

- **Upstream StarryOS**: `rcore-os/tgoskits` pinned at `79fe50912188a2067acfe85d2a0b1c706cb39c96` (`patch_count = 0`), built with isolated `RUSTUP_HOME=$P163/rustup` (`nightly-2026-11-13`, `aarch64-unknown-none-softfloat`) and `BareKernelLinkMode::Pie` flags (`ax-runtime/rtc,ax-runtime/display,ax-driver/serial,ax-driver/nvme,ax-driver/virtio-gpu,ax-driver/virtio-input`).
- **Frozen ARM64 AutoOS ELFs** (copied byte-identically from `P162/formal06-kernel/sfs-root`):
  - `hello-ac.elf` (PLAN-153 static AArch64 Auto ELF, `83e2380f...`)
  - `autonix-counter`, `counter-bad` (1-byte tampered), `ui-desktop`, `auto-ui-tool`, `adopt`, `ipc_probe` (PLAN-160)
  - `wfi_probe` (PLAN-161)
  - `compositor_multi`, `notes_pad` (PLAN-162)
  - Nix glibc 2.42 + Wayland 1.25.0 + fonts + XKB closure coexisting cleanly with Alpine 3.23.8 musl rootfs via absolute `/nix/store/.../ld-linux-aarch64.so.1` `PT_INTERP`.
- **Private Artifact Root**: `P163=/home/zpm/autostack/plan-artifacts/plan-163/auto-os` (`0700`, registered in `plan-artifacts/.retention/policy.json`).

## Strict Build / Runtime Separation

All Rust/C compilation and ext4 rootfs image creation happen **exclusively** in `prepare.py`. `run.py`, `check.py`, `controls.py`, and `tests/test_starryos_arm64.py` are strictly build-free.

```bash
P163=/home/zpm/autostack/plan-artifacts/plan-163/auto-os

# 1. Explicit build & freeze (kernel + session163 + 512 MiB Alpine/AutoOS ext4 rootfs-init.img)
python3 experiments/starryos/arm64/prepare.py --out "$P163/formal07-kernel"

# 2. Build-free 10-cold-boot formal suite (Aunix KVM + StarryOS TCG pair + StarryOS KVM K-01/Ind/Exp/R1/R2)
python3 experiments/starryos/arm64/run.py \
  --manifest "$P163/formal07-kernel/manifest.json" \
  --out "$P163/formal06"

# 3. Offline verifier (<= 10.000s, measured ~0.66s)
python3 experiments/starryos/arm64/check.py \
  --manifest "$P163/formal07-kernel/manifest.json" \
  --run "$P163/formal06"

# 4. 18 isolated mutation controls (<= 10.000s, measured ~2.38s)
python3 experiments/starryos/arm64/controls.py \
  --manifest "$P163/formal07-kernel/manifest.json" \
  --run "$P163/formal06"

# 5. Offline unit tests (<= 10.000s, measured ~0.05s)
python3 -m unittest -v tests/test_starryos_arm64.py
```

## Spark ARM64 KVM Boundary Note

On Spark's host KVM GICv3, enabling QEMU's virtual GICv3 ITS (`its=on`, default) causes `KVM_SET_DEVICE_ATTR failed: Group 4 attr 0x1: Bad address` when NVMe attempts MSI-X interrupt setup. Passing `-machine virt,gic-version=3,its=off` keeps native KVM hardware acceleration and GICv3 SPI routing while allowing NVMe to use legacy INTx interrupts cleanly (cold boot to userspace + shutdown in `~0.215s`). `-icount` is strictly limited to TCG mode and explicitly forbidden on KVM by `check.py`.
