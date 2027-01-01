# PLAN-164 Spark ARM64 Native DRM/KMS Wayland + RQHost Compositor Suite

Standalone, zero-implicit-build verification suite for `host/compositor` (`auto-compositor`), AutoOS's pure-Rust Wayland + Linux DRM/KMS Atomic Modesetting compositor (Track 2 Phase 1, Design 04 §4 & Design 06 §3.1).

## Architecture

- **`host/compositor` (`auto-compositor`)**: Independent Rust crate (`[workspace]`, zero Windows workspace impact, zero COSMIC / Weston / iced / `libdrm.so` / `libwayland-server.so` dynamic dependencies; only `libc.so.6` + `libgcc_s.so.1`).
  - Pure-Rust Wayland server (`wayland-server 0.31.14`, `wayland-protocols 0.32.13`) supporting `wl_compositor` v4, `wl_shm` v1, `wl_seat` v7, `wl_output` v3, `xdg_wm_base` v3, `zxdg_decoration_manager_v1` v1, `SO_PEERCRED` peer tracking, and `ClientData::disconnected` abrupt-disconnect cleanup.
  - Direct Linux DRM/KMS Atomic Modesetting ioctls (`/dev/dri/card0`, `DRM_CLIENT_CAP_UNIVERSAL_PLANES` + `ATOMIC`, `DRM_MODE_ATOMIC_TEST_ONLY` preflight, Direct Scanout primary-plane presentation vs double-buffered Composite fallback).
  - Event-driven `epoll` loop with `/dev/input/event*` `EV_ABS` pointer routing and idle commit suppression (`idle_commits == 0`).
- **Single Frozen Binary Across Two Kernels**: The exact same ARM64 `auto-compositor` binary runs unmodified on both **Aunix ARM64 KVM** (Linux 6.18 `/dev/dri/card0`, `greetd`/`cosmic-comp` masked) and **StarryOS ARM64 KVM** (`tgoskits@79fe5091` `/dev/dri/card0`, zero kernel patches).

## Usage

### 1. Offline Unit Tests (build-free Python + offline Rust, `<= 10.000s` each)

```bash
CARGO_TARGET_DIR=$HOME/autostack/plan-artifacts/plan-164/auto-os/comp-target \
  cargo test --manifest-path host/compositor/Cargo.toml --offline
python3 -B -m unittest -v tests/test_compositor_arm64.py
```

### 2. Explicit Offline Artifact Freeze (`prepare.py`)

```bash
python3 -B experiments/compositor/arm64/prepare.py \
  --out $HOME/autostack/plan-artifacts/plan-164/auto-os/formal04-kernel
```

### 3. Build-Free 7-Cold-Boot Acceptance Run (`run.py`)

```bash
python3 -B experiments/compositor/arm64/run.py \
  --manifest $HOME/autostack/plan-artifacts/plan-164/auto-os/formal04-kernel/manifest.json \
  --out $HOME/autostack/plan-artifacts/plan-164/auto-os/formal03
```

Runs 7 cold QEMU KVM boots (`aunix`, `starry_direct`, `starry_force_comp`, `starry_r1_boot1`, `starry_r1_boot2`, `starry_r2_boot1`, `starry_r2_boot2`) via QMP `input-send-event` + `screendump`.

### 4. Offline Verification & 18 Isolated Mutation Controls (`<= 10.000s` each)

```bash
python3 -B experiments/compositor/arm64/check.py \
  --manifest $HOME/autostack/plan-artifacts/plan-164/auto-os/formal04-kernel/manifest.json \
  --run $HOME/autostack/plan-artifacts/plan-164/auto-os/formal03

python3 -B experiments/compositor/arm64/controls.py \
  --manifest $HOME/autostack/plan-artifacts/plan-164/auto-os/formal04-kernel/manifest.json \
  --run $HOME/autostack/plan-artifacts/plan-164/auto-os/formal03
```
