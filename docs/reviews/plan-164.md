# PLAN-164 独立复审记录：Spark ARM64 原生 DRM/KMS Wayland＋RQHost 合成器会话

<a id="review-01"></a>

## 2027-01-01 · 最终独立只读复审（PASS）

- **复审子代理**：`PLAN-164 Independent Reviewer`（只读会话 `7d77c09e-2d4d-450d-9a34-5bd88ed91258`）
- **被审分支 / 提交**：`plan-164-dev` @ `2a38ac719a172c799740073120019aad2d0fc9fb`
- **计划 / 报告**：[PLAN-164 归档计划](../plans/archive/164-spark-native-drm-wayland-compositor.md) · [执行报告](../reports/plan-164.md)
- **冻结清单**：`$P164/formal04-kernel/manifest.json`（SHA-256 `094f83f2e2f52fb7fe1cb01084234dae2fde88b7a1b902ae4a7a7a8bcc8faa00`）
- **作者正式批次**：`$P164/formal03`（`os164_b9bc289b6c7a`）
- **独立复跑批次**：`$P164/review164-01`（`os164_f85add179c28`，7 次全新冷启动总耗时 `62.770 s`）
- **结论**：**`VERDICT: PASS`**（零阻断发现；AC-01～AC-06 全部通过）

### 1. 源码、卫生与依赖边界审计

- 工作树复审前后均干净（`git status --porcelain` 空），零符号链接、零 `__pycache__`、零仓内 `target/`；`git diff --stat main...HEAD` 仅覆盖 18 项 PLAN-164 交付文件，对历史补丁 `0001`–`0031`、已归档计划及 Windows `host/desktop` 零改动。
- `host/compositor/Cargo.toml` 为独立 `[workspace]`，仅依赖离线纯 Rust `wayland-server 0.31.14`、`wayland-protocols 0.32.13` 与 `libc 0.2.192`；`readelf -d` 实测 `$P164/formal04-kernel/auto-compositor` 的 `NEEDED` 仅含 `['libgcc_s.so.1', 'libc.so.6']`（零 `libwayland-server.so` / `libdrm.so` / `libgbm.so` / `libseat.so` / `weston` / `cosmic-comp` / `/dev/fb0`），SHA-256 `6b7afcdcd8140c43ddc914b4b88ee31282820f768bdbf5a90e485a30f896a24e`（`725,856 B`）与清单及报告逐字节吻合。
- `drm.rs` 确证直接走 `/dev/dri/card0` Atomic Modesetting（`DRM_CLIENT_CAP_UNIVERSAL_PLANES`、`DRM_CLIENT_CAP_ATOMIC`、`DRM_MODE_ATOMIC_TEST_ONLY` 预检、主平面直出与双缓冲合成回退），`main.rs`/`wayland.rs` 确证 `epoll` 空闲抑制、`SO_PEERCRED` + `ClientData::disconnected` 崩溃清理及单次原子 `write(2)` 日志；`run.py`/`check.py`/`controls.py`/`tests/test_compositor_arm64.py` 严格零隐式编译。
- 面向 Phase 2 的非阻断备注（已记入 [DEBTS.md#compositor-drm-164](../plans/DEBTS.md#compositor-drm-164)）：`wayland.rs:653` 当前为 `opaque: pkind.is_opaque_scanout() || e.fullscreen`，Phase 1 全屏客户端固定提交 `WL_SHM_FORMAT_XRGB8888` 不受影响，Phase 2 引入半透明全屏 ARGB 表面时应收紧为严格依据格式或 `wl_surface::set_opaque_region`。

### 2. 作者证据复算与离线单测（全部 ≤ `10.000 s`）

| 复核项 | 结果 | 耗时 (s) |
|---|---|---:|
| `check.py`（`formal04-kernel` + `formal03`） | PASS（7/7 冷启、全项像素与盘链闭合） | 1.066 |
| `controls.py`（`formal04-kernel` + `formal03`） | PASS（18/18 变异反例全部拦截） | 2.963 |
| `tests/test_compositor_arm64.py` | PASS（8/8） | 0.002 |
| `cargo test --manifest-path host/compositor/Cargo.toml --offline` | PASS（7/7） | 0.010 |

### 3. 独立全量 7 次冷启动复跑（`review164-01`）

7 次冷启动全部产生独立新 PID 与新 token（与 `formal03` 零重叠），两轮 StarryOS `persist_nonce` 互异（`p164_r1_7f21cb06c5` / `p164_r2_743d72a72b`）：

| 冷启动项 | PID | 握手 (s) | Guest (s) | 清理 (s) | 总耗时 (s) | 核验要点 |
|---|---:|---:|---:|---:|---:|---|
| `aunix` | 1905120 | 0.537 | 19.887 | 0.080 | 27.021 | `dir` direct=2/atomic_test=2/idle_commits=0；`fc` direct=0；RQ `173 ms`；`SIGKILL` 隔离通过 |
| `starry_direct` | 1908170 | 0.061 | 2.161 | 0.003 | 2.597 | direct=2/comp=3/atomic_test=2/idle_wakes=11/idle_commits=0；与 Aunix 像素逐位一致 |
| `starry_force_comp` | 1908202 | 0.058 | 0.965 | 0.003 | 1.401 | direct=0/comp=3/atomic_test=0/idle_commits=0；与直出及 Aunix 像素逐位一致 |
| `starry_r1_boot1` | 1908229 | 0.056 | 7.808 | 0.002 | 8.252 | RQ `267 ms`，`adopt bad_desc=0`，`client_disconnects=1`，NVMe 盘变更为 `b96541ab...` |
| `starry_r1_boot2` | 1908326 | 0.091 | 1.745 | 0.004 | 2.227 | 挂载 `b96541ab...`，`rev=3` 重启像素与 Boot 1 及 Aunix 逐位一致 |
| `starry_r2_boot1` | 1908429 | 0.052 | 7.784 | 0.003 | 8.220 | RQ `213 ms`，`adopt bad_desc=0`，`client_disconnects=1`，NVMe 盘变更为 `7bc5be9a...` |
| `starry_r2_boot2` | 1908486 | 0.053 | 1.378 | 0.002 | 1.755 | 挂载 `7bc5be9a...`，`rev=3` 重启像素与 Boot 1 及 Aunix 逐位一致 |

- `review164-01` 离线复算：`check.py` PASS（`0.815 s`），`controls.py` 18/18 拦截（`2.710 s`）。

### 4. 历史非回归核验（全部离线，≤ `10.000 s`）

- `tests/test_zcore_arm64_abi.py`：14/14 PASS（`0.041 s`）
- `tests/test_zcore_arm64_window.py`：5/5 PASS（`0.306 s`）
- `tests/test_zcore_arm64_rq.py`：7/7 PASS（`0.001 s`）
- `tests/test_zcore_arm64_wfi.py`：9/9 PASS（`0.119 s`）
- `tests/test_zcore_arm64_session.py`：7/7 PASS（`0.211 s`）
- `tests/test_starryos_arm64.py`：6/6 PASS（`0.001 s`）
- `experiments/starryos/arm64/check.py`（PLAN-163 `formal07-kernel` + `formal06`）：10/10 冷启 PASS（`1.083 s`）
