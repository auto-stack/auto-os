# PLAN-165 Spark ARM64 Native DRM/KMS Compositor Phase 2 Suite

Build-free acceptance & mutation-control suite for `host/compositor` (`auto-compositor`) Track 2 Phase 2 capabilities across **Aunix ARM64 KVM** (Linux 6.18 `/dev/dri/card0`) and **StarryOS ARM64 KVM** (`tgoskits@79fe5091` `/dev/dri/card0`, 0 kernel patches):

1. **Keyboard XKB v1 Text Input & Cross-Client Clipboard**: pure-Rust US-QWERTY XKB v1 keymap (`xkb.rs`, zero `libxkbcommon.so` link on compositor) + multi-keyboard `evdev` routing + `wl_data_device_manager` v3 kernel pipe fd transfer (`text_clip_client` linked with frozen Nix `libxkbcommon-1.13.1`).
2. **`linux-dmabuf` Zero-Copy Direct Scanout**: real `DRM_IOCTL_PRIME_HANDLE_TO_FD` → `zwp_linux_dmabuf_v1` → `DRM_IOCTL_PRIME_FD_TO_HANDLE` + `DRM_IOCTL_MODE_ADDFB2` + `DRM_MODE_ATOMIC_TEST_ONLY` zero-copy primary-plane scanout (`dmabuf_direct_commits >= 2`), popup Composite Fallback, direct return, idle suppression, and pixel-exact `--force-composite` control.
3. **Tightened Translucent Fullscreen Direct-Scanout Gate**: `wl_region` + `wl_surface::set_opaque_region`; fullscreen `ARGB8888` without covering opaque region is rejected (`reason=translucent_fullscreen`) and enters Direct Scanout only after setting a covering `opaque_region`.
4. **Hardware Cursor / Multi-Plane Preflight**: full `PRIMARY` / `CURSOR` / `OVERLAY` DRM plane enumeration + 64×64 hardware cursor fast-path + safe software fallback on 1-plane `virtio-gpu-pci`, plus offline Rust unit tests covering multi-plane `PRIMARY + CURSOR + OVERLAY` planning.
5. **DPMS Sleep & Wake**: real `F11` atomic `ACTIVE=0` sleep (`dpms_sleep_commits == 0`) → `F12` atomic `ACTIVE=1` wake with bit-exact framebuffer restoration.

## Commands

```bash
# 1. Offline unit tests (<= 10.000s each)
CARGO_TARGET_DIR=$HOME/autostack/plan-artifacts/plan-165/auto-os/comp-target \
  cargo test --manifest-path host/compositor/Cargo.toml --offline
python3 -B -m unittest -v tests/test_compositor_phase2.py

# 2. Explicit offline freeze build
python3 -B experiments/compositor/phase2/prepare.py \
  --out $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01-kernel

# 3. Build-free 6-cold-boot acceptance run
python3 -B experiments/compositor/phase2/run.py \
  --manifest $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01-kernel/manifest.json \
  --out $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01

# 4. Offline verifier & 18 isolated mutation controls (<= 10.000s each)
python3 -B experiments/compositor/phase2/check.py \
  --manifest $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01-kernel/manifest.json \
  --run $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01
python3 -B experiments/compositor/phase2/controls.py \
  --manifest $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01-kernel/manifest.json \
  --run $HOME/autostack/plan-artifacts/plan-165/auto-os/formal01
```
