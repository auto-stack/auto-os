# PLAN-165 独立复审记录：Spark ARM64 原生 DRM/KMS 合成器 Phase 2

<a id="review-01"></a>

## 2027-01-01 · 最终独立只读复审（PASS）

- **复审子代理**：`PLAN-165 Independent Reviewer`（只读会话 `3ca786bd-e15b-465d-9b1e-f71942ab5a37`）
- **被审分支 / 提交**：`plan-165-dev` @ `2f94f2b9e8bd2955bc33640667b96a703507dd1e`
- **计划 / 报告**：[PLAN-165 归档计划](../plans/archive/165-spark-compositor-phase2.md) · [执行报告](../reports/plan-165.md)
- **冻结清单**：`$P165/formal01-kernel/manifest.json`（`4,628 B`，SHA-256 `f3ce8eb8135b17795f83e52b9bb34b2aba994c2ecb38027bd3d8e8f31e080fb0`）
- **作者正式批次**：`$P165/formal01`（`os165_2ec732ce0fc9`，`46.792 s`）
- **独立复跑批次**：`$P165/review165-01`（`os165_9e1ceade88fa`，6 次全新冷启动总耗时 `34.971 s`）
- **结论**：**`VERDICT: PASS`**（零阻断发现；AC-01～AC-06 全部通过）

### 1. 源码、卫生与依赖边界审计

- 工作树复审前后均干净（`git status --porcelain` 空），零符号链接、零 `__pycache__`、零仓内 `target/`；`git diff --stat main...HEAD` 覆盖 19 项 PLAN-165 文件，对历史补丁 `0001`–`0031`、已归档计划与 Windows `host/desktop` 零改动。
- `readelf -d` 实测 `$P165/formal01-kernel/auto-compositor` 的 `NEEDED` 仅含 `['libgcc_s.so.1', 'libc.so.6']`（零 `libxkbcommon.so` / `libwayland-server.so` / `libdrm.so` / `libgbm.so` / `libseat.so`），SHA-256 `e80f1e0aac7ef7e9863b86dc3ee3c14e156ecf3f8c0daff71d46c27934cf10bb`（`856,928 B`）与清单及报告逐字节一致。
- 全部 12 份源码摘要、所有冻结二进制摘要与字节数、`formal01/summary.json` 计时数据与 `docs/reports/plan-165.md` 100% 吻合；`run.py`/`check.py`/`controls.py`/`tests/test_compositor_phase2.py` 严格零隐式编译。
- 源码审计确证：纯 Rust XKB v1 键图与 `wl_keyboard` + `wl_data_device_manager` 管道剪贴板、`DRM_IOCTL_PRIME_FD_TO_HANDLE` + `ADDFB2` + `DRM_MODE_ATOMIC_TEST_ONLY` 零拷贝直出（`DmabufDirectScanout` 路径零 CPU 拷贝）、撤除 `|| e.fullscreen` 并以 `wl_region` + `set_opaque_region` 严格门禁透明全屏、多平面枚举与 64×64 硬件光标预检/软件回退、以及 `F11`/`F12` 真实原子 `ACTIVE=0/1` DPMS 休眠零提交与唤醒恢复全部为真实实现。

### 2. 作者证据复算与离线单测（全部 ≤ `10.000 s`）

| 复核项 | 结果 | 耗时 (s) |
|---|---|---:|
| `check.py`（`formal01-kernel` + `formal01`） | PASS（6/6 冷启、跨内核跨模式像素一致） | 0.466 |
| `controls.py`（`formal01-kernel` + `formal01`） | PASS（18/18 变异反例全部拦截） | 1.947 |
| `tests/test_compositor_phase2.py` | PASS（7/7） | 0.001 |
| `cargo test --manifest-path host/compositor/Cargo.toml --offline` | PASS（16/16，零告警） | 0.020 |

### 3. 独立全量 6 次冷启动复跑（`review165-01`）

6 次冷启动全部产生独立新 PID 与新 token（与 `formal01` 零重叠）：

| 冷启动项 | PID | 握手 (s) | Guest (s) | 清理 (s) | 总耗时 (s) | 结果 |
|---|---:|---:|---:|---:|---:|---|
| `aunix` | 2500483 | 0.238 | 14.262 | 0.037 | 20.600 | PASS |
| `starry_xkb_clip` | 2501549 | 0.044 | 1.415 | 0.003 | 1.462 | PASS |
| `starry_dmabuf_dir` | 2501585 | 0.043 | 1.745 | 0.002 | 1.790 | PASS |
| `starry_dmabuf_fc` | 2502157 | 0.072 | 0.731 | 0.003 | 0.806 | PASS |
| `starry_alpha_gate` | 2502164 | 0.060 | 0.970 | 0.003 | 1.032 | PASS |
| `starry_dpms` | 2502368 | 0.049 | 1.561 | 0.002 | 1.612 | PASS |

- `review165-01` 离线复算：`check.py` PASS（`0.411 s`），`controls.py` 18/18 拦截（`2.851 s`）。

### 4. 历史非回归核验（全部离线，≤ `10.000 s`）

- `tests/test_compositor_arm64.py`：8/8 PASS（`0.003 s`）
- `tests/test_starryos_arm64.py`：6/6 PASS（`0.000 s`）
- `tests/test_zcore_arm64_session.py`：7/7 PASS（`0.216 s`）
- `tests/test_zcore_arm64_wfi.py`：9/9 PASS（`0.173 s`）
- `tests/test_zcore_arm64_rq.py`：7/7 PASS（`0.001 s`）
- `tests/test_zcore_arm64_window.py`：5/5 PASS（`0.174 s`）
- `tests/test_zcore_arm64_abi.py`：14/14 PASS（`0.032 s`）
- `experiments/starryos/arm64/check.py`（PLAN-163 `formal07-kernel` + `formal06`）：10/10 冷启 PASS（`0.873 s`）
