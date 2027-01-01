---
roadmap_id: K-05
plan_id: PLAN-164
status: archived
feature_name: spark-native-drm-wayland-compositor
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-162, PLAN-163]
created_at: 2027-01-01
updated_at: 2027-01-01
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/compositor, auto-os/kernel-ports]
current_step: 8
total_steps: 8
---

# [PLAN-164] Spark ARM64 原生 DRM/KMS Wayland＋RQHost 合成器会话（轨道 2 Phase 1）

## 0. 变更摘要

承接已闭环归档的轨道 1（[PLAN-161](161-spark-zcore-arm64-wfi-wakeup.md)、[PLAN-162](162-spark-zcore-arm64-writable-session.md)、[PLAN-163](163-spark-starryos-arm64-replay.md)），依据[设计 04 §4](../../design/04-rqhost-platform-and-compositor.md#4-linux-compositor不是第三种窗口flag)与[设计 06 §3.1](../../design/06-low-power-devices-and-kernel-roadmap.md#31-原生-wayland-合成器与-rqhost)启动**轨道 2（原生 Wayland＋RQHost 合成器会话，去 COSMIC / 去 Weston，走 DRM/KMS 物理输出）**第一阶段交付：

1. 在本仓新建纯 Rust 原生 Wayland + Linux DRM/KMS 合成器 crate `host/compositor`（二进制 `auto-compositor`，零 COSMIC / 零 Weston / 零 iced / 零 libcosmic 依赖，Windows 构建图零影响），基于纯 Rust `wayland-server 0.31` + `wayland-protocols 0.32`（无外部 `libwayland-server.so` / `libdrm.so` 链接耦合）直驱 Linux DRM/KMS Atomic Modesetting（`/dev/dri/card0`）与 `evdev` 输入（`/dev/input/event*`）；
2. 实现设计 06 §3.1 核心输出路径：**`DRM_MODE_ATOMIC_TEST_ONLY` 预检 + 全屏不透明单窗主平面直出（Direct Scanout）+ 多窗/弹窗自动合成回退（Composite Fallback）+ `--force-composite` 同场景对照 + 事件驱动 `epoll` 静止零冗余提交**，并覆盖异常客户端 `SIGKILL` 故障隔离；
3. 将**同一份逐字节冻结的 ARM64 `auto-compositor` 二进制**同时部署至 **Aunix ARM64 KVM（Linux 6.18 `virtio-gpu` DRM/KMS，完全关闭 `greetd`/`cosmic-comp`）**与 **StarryOS ARM64 KVM（`tgoskits@79fe5091` 原生 `/dev/dri/card0` DRM/KMS，零内核补丁）**两个独立内核上端到端实证，覆盖全屏直出切换、强制合成像素逐位一致、标准 Wayland 客户端与 Auto RQ 应用（`ui-desktop` + 自动 `auto-ui-tool rqhost` + `adopt`）并发共存、异常客户端崩溃隔离以及跨全新 QEMU 冷重启 NVMe ext4 持久化。

## 1. 目标

1. **原生 Rust Wayland + DRM/KMS 合成器（`host/compositor`，V-01）**：
   - 完整实现 `wl_compositor`、`wl_shm`、`wl_seat`（pointer + keyboard）、`wl_output`、`xdg_wm_base` / `xdg_surface` / `xdg_toplevel`（`configure`/`ack_configure`、fullscreen/unfullscreen 状态切换、resize、`close`）、`zxdg_decoration_manager_v1`、frame callbacks、buffer release 与 `SO_PEERCRED` 客户端身份跟踪；
   - 直驱 Linux DRM/KMS（`DRM_CLIENT_CAP_UNIVERSAL_PLANES`、`DRM_CLIENT_CAP_ATOMIC`、双缓冲 Dumb Buffer 原子翻页、`DRM_MODE_ATOMIC_TEST_ONLY`、可选硬件 Cursor Plane 与自动回退），不依赖 `cosmic-comp`、`weston` 或 `/dev/fb0`；
   - 内建纯逻辑 Rust 单元测试（平面直出资格判定、强制合成覆盖、`atomic_test` 拒绝回退、多窗层序/焦点/命中、空闲抑制、客户端崩溃清理），`cargo test` 严格 ≤ `10.000 s`。
2. **DRM/KMS 全屏直出 vs 合成回退与空闲零提交实证（V-02）**：
   - 在 Aunix ARM64 KVM 与 StarryOS ARM64 KVM 上以同一份 `auto-compositor` 实测：
     - 单个不透明全屏客户端（`1024×600` XRGB8888）进入主平面直出（`scanout=direct`，`atomic_tests >= 1`，`direct_commits >= 1`）；
     - 弹出第二个并发窗口时无缝回退多窗合成（`scanout=composite`，`composite_commits >= 1`）；
     - 关闭弹窗后自动恢复全屏直出，且静止等待窗口内零冗余提交（`idle_commits == 0`）；
     - 同场景 `--force-composite` 对照（`direct_commits == 0`、`composite_commits > 0`），截图像素与直出路径**逐位一致**。
3. **标准 Wayland 与 Auto RQ 双路应用共存、崩溃隔离与跨冷重启持久化（V-03、V-04）**：
   - 在 Aunix ARM64 KVM 与连续两轮 StarryOS ARM64 KVM 冷重启中，于 `auto-compositor`（DRM/KMS）同一会话内并发运行：
     - **RQ 路径**：冻结 `ui-desktop --launch-installed counter --render-mode rq` + 自动拉起 `auto-ui-tool rqhost`（监听 ≤ `5000 ms`）+ `adopt` 回收（`bad_desc=0`）；
     - **标准 Wayland 客户端**：冻结 `notes_pad`（落盘 `/data/session/note.dat` `rev=3` + 唯一 `persist_nonce`）；
     - **故障隔离客户端**：第三路牺牲客户端 `crash_probe` 上屏后由监管器发 `SIGKILL` 强制终止，验证合成器与双窗不崩溃、脏区彻底清除且双窗继续响应点击与重绘；
     - **跨冷重启持久化**：StarryOS 两轮冷启（Boot 1 → 关机核验 NVMe ext4 摘要变更 → 新 QEMU Boot 2 挂同盘读回渲染 `rev=3`）与 Aunix DRM/KMS 像素逐位一致。
4. **零隐式编译框架、≥ 14 项隔离变异反例与独立只读终审（V-05）**：
   - 交付 `experiments/compositor/arm64/{profile164.py, prepare.py, run.py, check.py, controls.py, README.md}` 与 `tests/test_compositor_arm64.py`；
   - `run.py` / `check.py` / `controls.py` / Python 单测严格零隐式编译；全部离线检查、≥ 14 项变异反例与单测每条严格 ≤ `10.000 s`；经独立只读终审 PASS 后合入归档、清理 `.wt/os-164` 并推送 `origin/main`。

## 2. 架构方案

```text
标准 Wayland 客户端（notes_pad / fullscreen_probe / crash_probe） ──┐
Auto RQ 客户端（autonix-counter → IPC → auto-ui-tool rqhost）     ──┼→ host/compositor (auto-compositor)
                                                                    │    ├─ Pure-Rust wayland-server 0.31 + xdg-shell
                                                                    │    ├─ Multi-window WM (Slot 0/1, Fullscreen, Focus, Crash Cleanup)
                                                                    │    ├─ Output Planner: Direct Scanout (ATOMIC_TEST_ONLY) vs Composite
                                                                    │    └─ DRM/KMS (/dev/dri/card0) + evdev (/dev/input/event*) + epoll
                                                                    ▼
                                              Aunix ARM64 KVM (Linux 6.18 virtio-gpu DRM)
                                              StarryOS ARM64 KVM (tgoskits@79fe5091 DRM, 0 patches)
```

## 3. 技术栈与固定输入

- 私有产物根：`P164=/home/zpm/autostack/plan-artifacts/plan-164/auto-os`（`0700`，登记于 `policy.json`）。
- 隔离工作树：`/home/zpm/autostack/.wt/os-164/auto-os`（分支 `plan-164-dev`），严禁触碰 `/home/zpm/autostack/auto-os` 及兄弟目录 WIP。
- 复用已冻结只读基线（严禁篡改）：
  - `P153` / `P162/formal06-kernel`：固定 QEMU 8.2.2、Aunix ARM64 KVM 内核/initrd/root.raw、冻结 AArch64 AutoOS ELF 闭包（`autonix-counter`、`ui-desktop`、`auto-ui-tool`、`adopt`、`notes_pad`、Nix glibc 2.42 / Wayland 1.25.0）；
  - `P163/formal07-kernel`：零补丁冻结 StarryOS ARM64 内核 `starryos.bin`（`61e4114a...`）与 Alpine 3.23.8 minirootfs；
- 新增源码与离线依赖：
  - `host/compositor/`：独立 Rust crate（不并入 `host/desktop` 的 Windows workspace，零新增 Windows 依赖），仅依赖本地已缓存的纯 Rust `wayland-server 0.31`、`wayland-protocols 0.32`、`drm-fourcc 2.2`、`libc 0.2`，以 Nix glibc 2.42 `PT_INTERP`/`DT_RUNPATH` 链接，确保单份 ARM64 二进制同时兼容 Aunix 与 StarryOS。

## 4. 测试设计

| 编号 | 测试项 | 核心观测与判据 |
|---|---|---|
| V-01 | `host/compositor` 离线 Rust 单测与构建边界 | `cargo test` 全部通过且 ≤ `10.000 s`；零 COSMIC/Weston/iced 依赖；`ldd`/`readelf` 确证仅依赖 `libc`（无 `libwayland-server`/`libdrm` 动态库） |
| V-02 | Aunix & StarryOS DRM/KMS 全屏直出 vs 强制合成对照 | 真实 `/dev/dri/card0` Atomic Modeset（非 `/dev/fb0`）；`atomic_tests >= 1`、`direct_commits >= 1`、弹窗触发 `composite_commits >= 1`、关窗回切直出、500 ms 静止 `idle_commits == 0`；`--force-composite` `direct_commits == 0` 且像素逐位一致 |
| V-03 | Aunix & StarryOS 双路应用共存与异常客户端隔离 | `auto-compositor` 下 `autonix-counter`（RQ，自动监听 ≤ `5000 ms`，`adopt bad_desc=0`）+ `notes_pad` + 牺牲客户端 `SIGKILL` 崩溃隔离全过，崩溃后残窗清除且双窗无损交互 |
| V-04 | StarryOS ARM64 KVM 连续两轮跨冷重启持久化 | 两轮独立 NVMe ext4 盘 + 唯一 `persist_nonce`，Boot 1 写入 `rev=3` → 关机盘摘要变更 → 新 QEMU Boot 2 挂载同盘读回并渲染 `rev=3`，与 Aunix DRM/KMS 像素逐位一致 |
| V-05 | 离线 `check.py`、≥ 14 项变异反例与 Python 单测 | 全部通过且每条严格 ≤ `10.000 s`，零隐式编译 |

## 5. 验收标准

<a id="ac"></a>

| ID | 验收标准 | 覆盖 |
|---|---|---|
| AC-01 | 交付独立 Rust crate `host/compositor`（`auto-compositor`），纯 Rust Wayland 服务端 + Linux DRM/KMS Atomic Modeset + evdev + epoll，零 COSMIC/Weston/fb0 依赖，离线 Rust 单测全过（≤ `10.000 s`） | V-01 |
| AC-02 | 同一份冻结 ARM64 `auto-compositor` 在 Aunix ARM64 KVM（Linux 6.18）与 StarryOS ARM64 KVM（零补丁 `tgoskits@79fe5091`）上均经真实 `/dev/dri/card0` 通过全屏直出、弹窗合成回退、静止 `idle_commits == 0` 及 `--force-composite` 逐像素一致对照 | V-02 |
| AC-03 | 在 Aunix 与 StarryOS 的 `auto-compositor` DRM/KMS 会话中，实证标准 Wayland 客户端（`notes_pad`）、自动 RQHost AutoUI 应用（`autonix-counter`，监听 ≤ `5000 ms`、`adopt bad_desc=0`）并发共存及牺牲客户端 `SIGKILL` 故障隔离 | V-03 |
| AC-04 | 在 StarryOS ARM64 KVM 上连续两轮通过 `auto-compositor` DRM/KMS 跨全新 QEMU 冷重启 NVMe ext4 持久化闭环（盘摘要链闭合、唯一 `persist_nonce`、`rev=3` 重启像素与 Aunix DRM/KMS 逐位一致） | V-04 |
| AC-05 | 交付零隐式编译的 `prepare.py`/`run.py`/`check.py`/`controls.py`（≥ 14 项隔离变异反例）与 `tests/test_compositor_arm64.py`，全部离线校验严格 ≤ `10.000 s` | V-05 |
| AC-06 | 独立只读终审 PASS，合入归档、更新设计 04 / 设计 06 / 路线图 / `DEBTS.md`、清理 `.wt/os-164`、主检出复算通过（含 PLAN-160/161/162/163 零退化）并推送 `origin/main` | 全部 |

## 6. 执行步骤

- [x] T-01 创建隔离工作树 `.wt/os-164/auto-os`（`plan-164-dev`）与私有产物根 `P164`，在 Aunix ARM64 KVM 与 StarryOS ARM64 KVM 实测 `/dev/dri/card0` DRM/KMS Atomic 属性与能力。
- [x] T-02 实现 `host/compositor`（`auto-compositor`：纯 Rust Wayland 服务端、多窗/全屏/崩溃隔离 WM、DRM/KMS Atomic Modeset + Direct Scanout/Composite Planner、evdev + epoll 主循环）并通过离线 Rust 单测。
- [x] T-03 实现轻量化测试客户端（`fullscreen_probe`、`crash_probe`、`session164`）并在 Aunix ARM64 KVM 与 StarryOS ARM64 KVM 端到端验证 DRM/KMS 全屏直出、强制合成对照、双路 RQ 共存、崩溃隔离与跨冷重启持久化。
- [x] T-04 实现 `experiments/compositor/arm64/{profile164.py, prepare.py, run.py, check.py, controls.py}` 与 `tests/test_compositor_arm64.py`（≥ 14 项反例，每条离线命令 ≤ `10.000 s`）。
- [x] T-05 显式冻结构建 `auto-compositor` 与 Aunix/StarryOS 测试镜像，执行正式全量验收套件、离线复算、≥ 14 项变异反例与单测。
- [x] T-06 编写 `experiments/compositor/arm64/README.md` 与 `docs/reports/plan-164.md`，提交至 `plan-164-dev` 转 `execution_done`。
- [x] T-07 派发独立只读复审子代理审计冻结提交并在新目录独立复跑全量套件、反例及历史非回归。
- [x] T-08 终审 PASS 后合入 `main`、记录复审、更新设计 04 / 设计 06 / 路线图 / `DEBTS.md`、归档清理 `.wt/os-164`、主检出复算并推送 `origin/main`。

## 7. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2027-01-01 | new | PLAN-164 | 1 | pass | work（依据用户 2027-01-01「继续推挤轨道2」立即启动轨道 2 Phase 1 实施） |
| 2027-01-01 | review | PLAN-164 | 1 | pass | merge（[独立只读终审 PASS](../../reviews/plan-164.md#review-01)，基于冻结提交 `2a38ac7` 完成 `review164-01` 7/7 冷启复跑、18/18 反例与 PLAN-160/161/162/163 非回归） |

## 8. 计时口径

沿用已批准的统一 §10 计时预算：全部离线 Rust/Python 单测、`check.py` 与 ≥ 14 项隔离变异反例 `controls.py` 每条严格 ≤ `10.000 s`；QMP 握手 ≤ `10 s`、清理 ≤ `5 s`、自动 RQHost 监听 ≤ `5000 ms`、Aunix KVM 冷启 ≤ `180 s`、StarryOS KVM 冷启 ≤ `60 s`（按实测收敛至紧上界）。
