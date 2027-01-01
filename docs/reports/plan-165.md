# PLAN-165 执行报告：Spark ARM64 原生 DRM/KMS 合成器 Phase 2

- **日期**：2027-01-01
- **计划**：[165-spark-compositor-phase2.md](../plans/archive/165-spark-compositor-phase2.md) · **独立复审**：[plan-165.md](../reviews/plan-165.md#review-01)
- **分支 / 工作树**：`plan-165-dev`（`/home/zpm/autostack/.wt/os-165/auto-os`）
- **私有产物根**：`$P165 = ~/autostack/plan-artifacts/plan-165/auto-os`（`0700`）
- **正式冻结清单**：`$P165/formal01-kernel/manifest.json`（`4,628 B`，SHA-256 `f3ce8eb8135b17795f83e52b9bb34b2aba994c2ecb38027bd3d8e8f31e080fb0`，显式冻结构建 `7.345 s`）
- **正式验收批次**：`$P165/formal01`（`batch_id = os165_2ec732ce0fc9`，6 次冷启动总耗时 `46.792 s`）

## 1. 交付产物与构建边界

1. **`host/compositor`（`auto-compositor`）Phase 2 扩展**：
   - 保持独立 `[workspace]` crate（Windows 构建图零影响），`readelf -d` 实测 `NEEDED = ['libgcc_s.so.1', 'libc.so.6']`（零 `libxkbcommon.so` / `libwayland-server.so` / `libdrm.so` / `libgbm.so` / `libseat.so` / COSMIC / Weston / `/dev/fb0`）；
   - 新增 `src/xkb.rs`（纯 Rust US-QWERTY XKB v1 键图生成与修饰态机），扩展 `src/input.rs`（多设备 `evdev` 键盘 + 指针）、`src/drm.rs`（多平面 `PRIMARY`/`CURSOR`/`OVERLAY` 枚举与硬件光标快路径、`DRM_IOCTL_PRIME_FD_TO_HANDLE` + `ADDFB2` 零拷贝导入、原子 DPMS `ACTIVE=0/1`）、`src/planner.rs`（严格半透明全屏拒直出、`wl_region` 覆盖判定、`DmabufDirectScanout`、DPMS 休眠抑制、多平面规划）、`src/wayland.rs`（`wl_keyboard`、`wl_data_device_manager` v3、`zwp_linux_dmabuf_v1` v3、`wl_region` + `set_opaque_region`）与 `src/main.rs`（`F11` 休眠 / `F12` 唤醒）。
2. **Phase 2 测试客户端与零隐式编译验证框架**：
   - `experiments/compositor/phase2/guest/{text_clip_client.c, dmabuf_client.c, alpha_client.c, session165.c}`；
   - `experiments/compositor/phase2/{profile165.py, prepare.py, run.py, check.py, controls.py, README.md}`；
   - `tests/test_compositor_phase2.py`（7 项离线单测）与 `host/compositor` 16 项离线 Rust 单测。

## 2. 冻结输入与摘要表

| 制品 | 字节数 | SHA-256 |
|---|---:|---|
| `formal01-kernel/manifest.json` | 4,628 | `f3ce8eb8135b17795f83e52b9bb34b2aba994c2ecb38027bd3d8e8f31e080fb0` |
| `formal01-kernel/auto-compositor` | 856,928 | `e80f1e0aac7ef7e9863b86dc3ee3c14e156ecf3f8c0daff71d46c27934cf10bb` |
| `formal01-kernel/text_clip_client` | 76,304 | `7bea614d318f2841c54facc1b76a2604aab1a71c7cf90e8f61ea3731f55adc7b` |
| `formal01-kernel/dmabuf_client` | 74,696 | `5e94c1d2ba9508af97ce0f79d68049f19f12eba6f67cebea3b52f89a69476f37` |
| `formal01-kernel/alpha_client` | 73,944 | `b766aea041fde60b91fabfa17549e716935c83615144fbc0a8ebedccf63b595b` |
| `formal01-kernel/drm_client` | 73,888 | `51492e2fd2af1fe0ee5d32345366a88be3e40458212917773c0ded5c4608d64b` |
| `formal01-kernel/session165` | 780,688 | `d1adeab63ac3cb8458451fa65a20053cfc0fdd3c77b410ac0322e7a66e6d106a` |
| `formal01-kernel/aunix-payload.ext4` | 67,108,864 | `ed725087a4869cb782f5ae7d387842c2eeb91c3970bc9dcb377bad3c4fd16b73` |
| `formal01-kernel/starry-rootfs-init.img` | 402,653,184 | `3f74f03f3ef70537973893b51f855e330bb23ce1036f6e0c2432a603282fb17e` |
| 复用 `P163/formal07-kernel/starryos.bin`（0 补丁） | 10,645,504 | `61e4114a5dcbb9d816b170ee2b174ef3db88e467bd5dae36a74a63354092d8e9` |

## 3. 正式 6 次冷启动验收数据（`formal01`）

启动前整机负载快照：`load average: 5.55, 10.39, 7.56`（存在其他并发编译负载；全部 6 次冷启动仍在紧预算内顺利完成）。前置双核能力探测 `$P165/diag-drm-p2` 已保留。

| 冷启动项 | 内核 / 加速 | 场景 | 握手 (s) | Guest (s) | 清理 (s) | 总耗时 (s) | 关键实测指标 |
|---|---|---|---:|---:|---:|---:|---|
| `aunix` | Linux 6.18 / KVM | 5 项全量基准 | 0.436 | 14.877 | 0.035 | 24.388 | `planes primary=33 cursor=0 overlay=0 prime_cap=3`；XKB `aUtOS-165` + 剪贴板 `transfers=1`；`dmabuf_direct=2` + `fc` 像素一致；`translucent_fs_rejects=1` → `opaque_region` 直出；`dpms_sleeps=1/wakes=1/sleep_commits=0` |
| `starry_xkb_clip` | StarryOS / KVM | XKB 键盘 + 跨客户端剪贴板 | 0.080 | 1.609 | 0.003 | 1.692 | `planes primary=36 cursor=0 overlay=0 prime_cap=3`、`sw_cursor_fallbacks >= 1`；双端 `keymap_ok=1`；真实 QMP 按键经 `libxkbcommon-1.13.1` 解码 `aUtOS-165` 并经内核管道 fd 传至 receiver（`clipboard_transfers=1`） |
| `starry_dmabuf_dir` | StarryOS / KVM | PRIME `dma-buf` 零拷贝直出 | 0.081 | 1.795 | 0.003 | 1.879 | `dmabuf_imports=1, dmabuf_direct_commits=2, atomic_tests=2, idle_commits=0`；弹窗回退合成后恢复零拷贝直出，与 Aunix 像素逐位一致 |
| `starry_dmabuf_fc` | StarryOS / KVM | PRIME `dma-buf` `--force-composite` | 0.051 | 0.770 | 0.003 | 0.824 | `dmabuf_imports=1, dmabuf_direct_commits=0, direct_commits=0, idle_commits=0`，与 `starry_dmabuf_dir` 及 Aunix 像素逐位一致 |
| `starry_alpha_gate` | StarryOS / KVM | 透明全屏拒直出 → `opaque_region` 放行 | 0.052 | 0.959 | 0.002 | 1.014 | 未设 `opaque_region` 的 `ARGB8888` 全屏被拒（`translucent_fs_rejects=1`），补设 `set_opaque_region(0,0,1024,600)` 后切入直出（`atomic_test=1`），两阶段画面均与 Aunix 像素逐位一致 |
| `starry_dpms` | StarryOS / KVM | `F11` 原子 `ACTIVE=0` 休眠 → `F12` 唤醒 | 0.060 | 1.596 | 0.002 | 1.659 | `dpms_sleeps=1, dpms_wakes=1, dpms_sleep_commits=0`（550 ms 休眠期零提交），唤醒后画面与休眠前及 Aunix 像素逐位一致 |

**6 次冷启动合计**：`46.792 s`（6 个唯一 QEMU PID、6 个唯一 token、零 `/dev/fb0`、零 `cosmic-comp`/`weston`）。

## 4. 离线核验、18 项变异反例与单测（全部 ≤ `10.000 s`）

| 项目 | 命令 | 结果 | 耗时 (s) |
|---|---|---|---:|
| 离线整套核验 | `check.py --manifest .../formal01-kernel/manifest.json --run .../formal01` | PASS（6/6 冷启、跨模式跨内核全项像素一致） | 0.468 |
| 18 项隔离变异反例 | `controls.py --manifest .../formal01-kernel/manifest.json --run .../formal01` | 18/18 全部按预期拒绝 | 2.857 |
| Python 离线单测 | `python3 -B -m unittest -v tests/test_compositor_phase2.py` | 7/7 PASS | 0.001 |
| Rust 离线单测 | `cargo test --manifest-path host/compositor/Cargo.toml --offline` | 16/16 PASS（零告警） | 0.050 |

## 5. 逐条 AC 对照

- **AC-01**：通过（`host/compositor` `NEEDED=['libgcc_s.so.1', 'libc.so.6']`，16/16 Rust 单测 `0.050 s`）。
- **AC-02**：通过（Aunix 与 StarryOS 均通过 QMP 物理键 → `evdev` → `wl_keyboard` XKB v1 → `libxkbcommon-1.13.1` 解码 `aUtOS-165` 及 `wl_data_device_manager` 管道剪贴板跨进程传输）。
- **AC-03**：通过（两端均通过 `PRIME` + `zwp_linux_dmabuf_v1` 零拷贝直出 `dmabuf_direct_commits=2` + `--force-composite` 像素逐位一致，且 `ARGB8888` 透明全屏未设 `opaque_region` 被拒 `translucent_fs_rejects=1` → 补设后直出）。
- **AC-04**：通过（两端确证 DRM 多平面探测与软件光标回退，并通过 `F11` 原子 `ACTIVE=0` 休眠 `dpms_sleep_commits=0` → `F12` 原子 `ACTIVE=1` 唤醒且画面像素逐位一致）。
- **AC-05**：通过（零隐式编译框架交付，`check.py` `0.468 s`、18/18 `controls.py` `2.857 s`、Python 单测 `0.001 s`）。
- **AC-06**：通过（独立只读终审 `3ca786bd` 基于 `2f94f2b` 给出 `VERDICT: PASS`，独立 6 次冷启 `review165-01` `34.971 s`、离线复算 `0.411 s`、18/18 反例 `2.851 s` 及全部历史单测与 PLAN-163 非回归全过；已合入 `main`、归档清理 `.wt/os-165` 并同步设计 04/06、路线图与 `DEBTS.md#compositor-drm-164`）。
