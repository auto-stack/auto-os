# PLAN-164 执行报告：Spark ARM64 原生 DRM/KMS Wayland＋RQHost 合成器会话（轨道 2 Phase 1）

- **日期**：2027-01-01
- **计划**：[164-spark-native-drm-wayland-compositor.md](../plans/archive/164-spark-native-drm-wayland-compositor.md) · **独立复审**：[plan-164.md](../reviews/plan-164.md#review-01)
- **分支 / 工作树**：`plan-164-dev`（`/home/zpm/autostack/.wt/os-164/auto-os`）
- **私有产物根**：`$P164 = ~/autostack/plan-artifacts/plan-164/auto-os`（`0700`）
- **正式冻结清单**：`$P164/formal04-kernel/manifest.json`（SHA-256 `094f83f2e2f52fb7fe1cb01084234dae2fde88b7a1b902ae4a7a7a8bcc8faa00`，显式冻结构建耗时 `2.278 s`）
- **正式验收批次**：`$P164/formal03`（`batch_id = os164_b9bc289b6c7a`，7 次冷启动总耗时 `57.616 s`）

## 1. 交付产物与构建边界

1. **纯 Rust 原生 DRM/KMS Wayland 合成器 `host/compositor`（`auto-compositor`）**：
   - 独立 `[workspace]` crate，对 Windows `host/desktop` 构建图零影响；
   - 仅依赖离线缓存的纯 Rust `wayland-server 0.31.14`、`wayland-protocols 0.32.13` 与 `libc 0.2.192`（零 COSMIC / Weston / iced / `libwayland-server.so` / `libdrm.so` / `libgbm.so` / `libseat.so` 依赖）；
   - `readelf -d` 实测 `NEEDED = ['libgcc_s.so.1', 'libc.so.6']`，剥离后体积 `725,856 B`（SHA-256 `6b7afcdcd8140c43ddc914b4b88ee31282820f768bdbf5a90e485a30f896a24e`）；
   - 同一份冻结 ARM64 二进制未经修改直接运行在 **Aunix ARM64 KVM（Linux 6.18 `/dev/dri/card0`，屏蔽 `greetd`/`cosmic-comp`）** 与 **StarryOS ARM64 KVM（零补丁 `tgoskits@79fe5091` `/dev/dri/card0`）** 两个独立内核上。
2. **测试客户端与零隐式编译验证框架**：
   - `experiments/compositor/arm64/guest/{drm_client.c, session164.c}`；
   - `experiments/compositor/arm64/{profile164.py, prepare.py, run.py, check.py, controls.py, README.md}`；
   - `tests/test_compositor_arm64.py`（8 项离线单测）与 `host/compositor/src/planner.rs`（7 项离线 Rust 单测）。

## 2. 冻结输入与摘要表

| 制品 | 字节数 | SHA-256 |
|---|---:|---|
| `formal04-kernel/manifest.json` | 3,566 | `094f83f2e2f52fb7fe1cb01084234dae2fde88b7a1b902ae4a7a7a8bcc8faa00` |
| `formal04-kernel/auto-compositor` | 725,856 | `6b7afcdcd8140c43ddc914b4b88ee31282820f768bdbf5a90e485a30f896a24e` |
| `formal04-kernel/drm_client` | 73,888 | `51492e2fd2af1fe0ee5d32345366a88be3e40458212917773c0ded5c4608d64b` |
| `formal04-kernel/session164` | 781,248 | `8d66bcf16a0ec4494ebfd23e01fee2a19ef7ef876afeed2be3a336616ab229a2` |
| `formal04-kernel/aunix-payload.ext4` | 301,989,888 | `ab44d5cd78cd4b60b9e3a0cc8d9eee0e72e0c5f809ac83f008ae3303d46e8d4b` |
| `formal04-kernel/starry-rootfs-init.img` | 536,870,912 | `adc8f9965fd893e5bda38e7651d36c7b67b0e0d5247afdb9816844a0cc3fb812` |
| 复用 `P163/formal07-kernel/starryos.bin`（0 补丁） | 10,645,504 | `61e4114a5dcbb9d816b170ee2b174ef3db88e467bd5dae36a74a63354092d8e9` |

## 3. 正式 7 次冷启动验收数据（`formal03`）

启动前整机负载快照：`load average: 4.53, 4.81, 4.47`（存在其他并发编译负载；全部 7 次冷启动仍在紧预算内顺利完成）。

| 冷启动项 | 内核 / 加速 | 场景 | 握手 (s) | Guest (s) | 清理 (s) | 总耗时 (s) | 关键实测指标 |
|---|---|---|---:|---:|---:|---:|---|
| `aunix` | Linux 6.18 / KVM | `dir`+`fc`+`boot1`+`boot2` | 0.169 | 17.549 | 0.066 | 23.790 | `dir`: direct=2/atomic_test=2/idle_commits=0；`fc`: direct=0 且像素一致；RQ 监听 `147 ms`；`SIGKILL` 隔离通过 |
| `starry_direct` | StarryOS / KVM | Direct Scanout → Popup → Direct → Idle | 0.055 | 1.801 | 0.003 | 2.161 | `direct_commits=2, composite_commits=3, atomic_tests=2, atomic_fallbacks=0, idle_wakes=12, idle_commits=0`，与 Aunix 逐像素一致 |
| `starry_force_comp` | StarryOS / KVM | `--force-composite` 对照 | 0.051 | 0.805 | 0.003 | 1.166 | `direct_commits=0, composite_commits=3, atomic_tests=0, idle_commits=0`，与 `starry_direct` 及 Aunix 逐像素一致 |
| `starry_r1_boot1` | StarryOS / KVM | R1 Dual-Path RQ + `SIGKILL` + NVMe 持久化 | 0.098 | 7.449 | 0.003 | 7.941 | 自动 RQHost `183 ms`，`adopt bad_desc=0`，`client_disconnects=1`（Slot 2 清除、双窗零扰动），NVMe 盘落盘变更 |
| `starry_r1_boot2` | StarryOS / KVM | R1 新 QEMU 跨冷重启读回 `rev=3` | 0.067 | 1.112 | 0.004 | 1.574 | 挂载 Boot 1 盘摘要完全闭合（`4c0893d0...`），`rev=3` 重启像素与 Boot 1 及 Aunix 逐位一致 |
| `starry_r2_boot1` | StarryOS / KVM | R2 独立盘 + 新 `persist_nonce` | 0.074 | 8.025 | 0.003 | 8.499 | 自动 RQHost `277 ms`，`adopt bad_desc=0`，`client_disconnects=1`，NVMe 盘落盘变更 |
| `starry_r2_boot2` | StarryOS / KVM | R2 新 QEMU 跨冷重启读回 `rev=3` | 0.084 | 1.747 | 0.003 | 2.217 | 挂载 Boot 1 盘摘要完全闭合（`f0c7782b...`），`rev=3` 重启像素与 Boot 1 及 Aunix 逐位一致 |

**7 次冷启动合计**：`57.616 s`（唯一 QEMU PID 7 个、唯一 token 7 个、两轮 StarryOS `persist_nonce` 互异、零 `/dev/fb0`、零 `cosmic-comp`/`weston`）。

## 4. 离线核验、变异反例与单测（全部 ≤ `10.000 s`）

| 项目 | 命令 | 结果 | 耗时 (s) |
|---|---|---|---:|
| 离线整套核验 | `check.py --manifest .../formal04-kernel/manifest.json --run .../formal03` | PASS（7/7 冷启、全项像素与盘链闭合） | 1.012 |
| 18 项隔离变异反例 | `controls.py --manifest .../formal04-kernel/manifest.json --run .../formal03` | 18/18 全部按预期拒绝 | 3.175 |
| Python 离线单测 | `python3 -B -m unittest -v tests/test_compositor_arm64.py` | 8/8 PASS | 0.002 |
| Rust 离线单测 | `cargo test --manifest-path host/compositor/Cargo.toml --offline` | 7/7 PASS | 0.010 |

## 5. 失败/诊断记录保留说明

私有产物目录 `$P164` 中保留了开发期诊断与失败记录（均未删除）：
- `diag-drm01`、`diag-starry-drm02` ～ `diag-starry-drm05`：StarryOS `/dev/dri/card0` Atomic Modeset、`auto-compositor` 与 `winit`/`auto-ui-tool rqhost` 协议握手的实证诊断；
- `formal01-kernel`：`session164.c` 两处 `-Werror=format-extra-args` 编译失败记录（已修正于 `formal02-kernel`）；
- `formal01`：Aunix Linux 6.18 下 `/dev/input/event0` 为 `gpio-keys` 导致 `wait-f9-timeout`（已改为轮询全部非 `EV_ABS` 键盘事件节点于 `formal03-kernel`）；
- `formal02`：`auto-compositor` `eprintln!` 多系统调用与 `session164` 串口日志并发交错导致 `OS164_COMP unmapped` 截断（已改为单次原子 `write(2)` 系统调用于 `formal04-kernel`）。

## 6. 逐条 AC 对照

- **AC-01**：通过（`host/compositor` 独立纯 Rust crate，7/7 Rust 单测 `0.010 s`，`needed=['libgcc_s.so.1', 'libc.so.6']`）。
- **AC-02**：通过（Aunix 与 StarryOS 同用 `6b7afcdc...` 冻结二进制，`/dev/dri/card0` `atomic=1`，Direct Scanout `direct_commits=2` → Popup Composite → Direct Return → `idle_commits=0`，`--force-composite` `direct_commits=0` 且跨模式、跨内核像素逐位一致）。
- **AC-03**：通过（Aunix 与两轮 StarryOS 会话内 `autonix-counter` RQ 自动监听 `147–277 ms <= 5000 ms`、`adopt bad_desc=0`、`notes_pad` 共存，牺牲客户端 `SIGKILL` 干净断开 `reason=disconnect`、`client_disconnects=1`、Slot 2 清空且双窗零扰动）。
- **AC-04**：通过（StarryOS 两轮跨冷重启 NVMe ext4 盘摘要链闭合、唯一 `persist_nonce`、重启 `rev=3` 与 Aunix DRM/KMS 逐像素一致）。
- **AC-05**：通过（`prepare.py` 显式构建，`run.py`/`check.py`/`controls.py`/单测零隐式编译，`check.py` `1.012 s`、18/18 `controls.py` `3.175 s`、Python 单测 `0.002 s`）。
- **AC-06**：通过（独立只读终审 `7d77c09e` 基于 `2a38ac7` 给出 `VERDICT: PASS`，独立 7 次冷启 `review164-01` `62.770 s`、离线复算 `0.815 s`、18/18 反例 `2.710 s` 及历史单测与 PLAN-163 非回归全过；已合入 `main`、归档清理 `.wt/os-164` 并同步设计 04/06、路线图与 `DEBTS.md#compositor-drm-164`）。
