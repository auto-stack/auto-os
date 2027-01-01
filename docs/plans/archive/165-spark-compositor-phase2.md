---
roadmap_id: K-05
plan_id: PLAN-165
status: archived
feature_name: spark-compositor-phase2
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-164]
created_at: 2027-01-01
updated_at: 2027-01-01
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/compositor, auto-os/kernel-ports]
current_step: 8
total_steps: 8
---

# [PLAN-165] Spark ARM64 原生 DRM/KMS 合成器 Phase 2（XKB 文本输入、剪贴板、多平面预检、linux-dmabuf 零拷贝与 DPMS 休眠唤醒）

## 0. 变更摘要

承接已终审归档的轨道 2 Phase 1（[PLAN-164](164-spark-native-drm-wayland-compositor.md)）并依据[设计 04 §4](../../design/04-rqhost-platform-and-compositor.md#4-linux-compositor不是第三种窗口flag)、[设计 06 §3.1](../../design/06-low-power-devices-and-kernel-roadmap.md#31-原生-wayland-合成器与-rqhost)与 [DEBTS.md#compositor-drm-164](../DEBTS.md#compositor-drm-164)，在纯 Rust 原生 Wayland + DRM/KMS 合成器 `host/compositor`（`auto-compositor`）上完成 **轨道 2 Phase 2** 五大能力扩展，并在 **Aunix ARM64 KVM（Linux 6.18 `/dev/dri/card0`）** 与 **StarryOS ARM64 KVM（零补丁 `tgoskits@79fe5091` `/dev/dri/card0`）** 上以**同一份冻结 ARM64 二进制**端到端实证：

1. **键盘 XKB 文本输入与跨客户端剪贴板**：
   - 合成器内建标准 XKB v1 键图生成（零外部 `libxkbcommon.so` 链接依赖，保持 `NEEDED` 仅 `libc.so.6` + `libgcc_s.so.1`），实现 `wl_keyboard`（`keymap(XkbV1)`、`repeat_info`、`enter`/`leave`、`key`、`modifiers`）与真实多设备 `evdev` 键盘监听（自动过滤 `gpio-keys`、路由 `virtio-keyboard-pci` `EV_KEY` 与 Shift/Ctrl/Alt/CapsLock 修饰态）；
   - 实现 `wl_data_device_manager` v3（`wl_data_source`、`wl_data_offer`、`wl_data_device`），经真实内核管道 fd 传递（`SCM_RIGHTS`）完成跨进程剪贴板复制粘贴（客户端 A 经真实 `libxkbcommon-1.13.1` 解码 QMP 键入文本 → 写入剪贴板 → 焦点切换至客户端 B → 客户端 B 读回逐字节一致）；
2. **`linux-dmabuf` 零拷贝路径（`zwp_linux_dmabuf_v1`）**：
   - 前置实证探测（`$P165/diag-drm-p2`）已确证 **Aunix Linux 6.18** 与 **StarryOS（0 补丁）** 均原生支持 `DRM_CAP_PRIME=3`（`IMPORT | EXPORT`）、`DRM_IOCTL_PRIME_HANDLE_TO_FD`、`DRM_IOCTL_PRIME_FD_TO_HANDLE` 与 `DRM_IOCTL_MODE_ADDFB2`；
   - 在 `host/compositor` 实现 `zwp_linux_dmabuf_v1` + `zwp_linux_buffer_params_v1`（广告 `XRGB8888`/`ARGB8888` + `DRM_FORMAT_MOD_LINEAR`），接收客户端经 `PRIME_HANDLE_TO_FD` 导出的真实 `dma-buf` fd，经 `PRIME_FD_TO_HANDLE` + `ADDFB2` + `DRM_MODE_ATOMIC_TEST_ONLY` 预检直接提交主平面**零拷贝直出（`scanout=dmabuf_direct`，0 字节 CPU 像素拷贝）**，弹窗出现时自动安全回退多窗合成、关闭后恢复零拷贝直出，并与 `--force-composite` 像素逐位一致；
3. **透明全屏直出判定收紧（关闭 PLAN-164 复审备注）**：
   - 实现 `wl_compositor::create_region` / `wl_region::{add, subtract}` 与 `wl_surface::set_opaque_region`；
   - 撤除 `wayland.rs` 中 `|| e.fullscreen` 捷径，严格要求不透明格式（`XRGB8888`）或显式覆盖全窗的 `opaque_region` 才允许进入直出；
   - 在 Aunix 与 StarryOS 上实证反例：未设 `opaque_region` 的全屏 `ARGB8888` 客户端被拒绝直出（`scanout=composite`，`direct_commits == 0`），同一客户端提交 `set_opaque_region(0,0,1024,600)` 后立即通过 `ATOMIC_TEST_ONLY` 进入主平面直出；
4. **硬件光标 / 多平面预检与安全软件回退**：
   - 扩展 `drm.rs` 枚举全部 `PRIMARY` / `CURSOR` / `OVERLAY` 平面与像素格式，实现 64×64 `ARGB8888` 硬件光标平面、多平面 `DRM_MODE_ATOMIC_TEST_ONLY` 预检（`PRIMARY + CURSOR` / `PRIMARY + OVERLAY`）与光标单独原子更新快路径；
   - 在 `virtio-gpu-pci`（Aunix Linux 6.18 与 StarryOS 实测 `count_planes=1`，仅主平面）上实证精确探测（`cursor_plane=0, overlay_planes=0`）与零异常软件光标回退（`sw_cursor_fallbacks >= 1`），同时通过 `host/compositor` 离线 Rust 单测覆盖完整多平面（`PRIMARY + CURSOR + OVERLAY`）原子预检通过/拒绝回退及光标免重绘快路径；
5. **DPMS 休眠与唤醒（`ACTIVE=0` → 休眠零提交 → `ACTIVE=1` 恢复）**：
   - 前置实证探测已确证 Aunix 与 StarryOS 均支持 `DRM_MODE_ATOMIC_ALLOW_MODESET` 下 `CRTC ACTIVE=0`；
   - 实现物理键触发（`F11` 进入 DPMS 休眠、`F12` 唤醒）的真实 DRM/KMS 原子 `ACTIVE=0` 熄屏与 `ACTIVE=1` 亮屏恢复：休眠期间彻底抑制全部 DRM 提交（`dpms_sleep_commits == 0`，即便有后台提交与定时器唤醒），唤醒后完整重建 CRTC/Mode/Primary Plane 并恢复与休眠前**像素逐位一致**的画面。

## 1. 目标

1. **V-01 · `host/compositor` Phase 2 纯 Rust 实现与离线单测**：保持独立 `[workspace]`、零 Windows 依赖影响、`NEEDED = ['libgcc_s.so.1', 'libc.so.6']`，覆盖 XKB 键图、多平面（PRIMARY+CURSOR+OVERLAY）规划、半透明全屏直出拒绝与 `opaque_region` 放行、DPMS 休眠抑制及剪贴板状态机离线 Rust 单测（≥ 15 项，≤ `10.000 s`）。
2. **V-02 · Aunix & StarryOS XKB 键盘文本输入与跨客户端剪贴板实证**：同一冻结 `auto-compositor` + `text_clip_client`（链接冻结 `libxkbcommon-1.13.1`）在两端经 QMP 真实物理按键输入混合大小写/符号/数字字符串（含 Shift 修饰态），客户端 A 经 XKB v1 解码后设为剪贴板，切焦点至客户端 B 经 `wl_data_offer::receive` 管道读回逐字节一致。
3. **V-03 · Aunix & StarryOS `linux-dmabuf` 零拷贝直出与透明全屏判定收紧实证**：
   - 真实 `PRIME_HANDLE_TO_FD` → `zwp_linux_dmabuf_v1` → `PRIME_FD_TO_HANDLE` → `ADDFB2` → `ATOMIC_TEST_ONLY` 零拷贝主平面直出（`dmabuf_direct_commits >= 2`、`dmabuf_imports >= 1`），弹窗回退合成、关闭恢复直出，与 `--force-composite` 逐像素一致；
   - 全屏 `ARGB8888` 无 `opaque_region` 被拒绝直出（`scanout=composite`），补发 `set_opaque_region(0,0,1024,600)` 后切入直出（`scanout=direct`）。
4. **V-04 · Aunix & StarryOS DPMS 休眠零提交与按键唤醒恢复实证**：`F11` 触发真实原子 `ACTIVE=0`（`dpms=off`），500 ms 休眠期内（含后台帧刷新）`dpms_sleep_commits == 0`，`F12` 唤醒执行真实原子 `ACTIVE=1`（`dpms=on`），恢复画面与休眠前像素逐位一致。
5. **V-05 · PLAN-164 Phase 1 零退化 + 零隐式编译框架 + ≥ 18 项隔离变异反例**：保持 PLAN-164 双路 RQHost + `SIGKILL` 隔离 + 跨冷重启链路 100% 兼容，交付 `experiments/compositor/phase2/` 与 `tests/test_compositor_phase2.py`，全部离线检查、≥ 18 项反例与单测严格 ≤ `10.000 s`，经独立只读终审 PASS 后合入归档并推送。

## 2. 固定输入与工作边界

- 私有产物根：`P165=/home/zpm/autostack/plan-artifacts/plan-165/auto-os`（`0700`，登记于 `policy.json`）。
- 隔离工作树：`/home/zpm/autostack/.wt/os-165/auto-os`（分支 `plan-165-dev`）；严禁触碰 `/home/zpm/autostack/auto-os`、历史补丁 `0001`–`0031`、已归档计划或 `/dev/kvm` ACL。
- 复用只读基线：`P153`/`P162/formal06-kernel`（QEMU 8.2.2、Aunix ARM64 内核/initrd/root.raw、冻结 Nix glibc 2.42 / Wayland 1.25.0 / `libxkbcommon-1.13.1` / AutoOS 应用闭包）、`P163/formal07-kernel`（零补丁 `starryos.bin` `61e4114a...` 与 Alpine 3.23.8）。

## 3. 验收标准

<a id="ac"></a>

| ID | 验收标准 | 覆盖 |
|---|---|---|
| AC-01 | `host/compositor` 保持独立纯 Rust crate（`NEEDED` 仅 `libc.so.6` + `libgcc_s.so.1`，零 Windows 影响），离线 Rust 单测 ≥ 15 项（覆盖 XKB、多平面预检、半透明全屏、`opaque_region`、DPMS 休眠抑制）全部通过且 ≤ `10.000 s` | V-01 |
| AC-02 | 同一冻结 ARM64 `auto-compositor` 在 Aunix ARM64 KVM 与 StarryOS ARM64 KVM（0 补丁）上通过真实 QMP 物理键 → `evdev` → `wl_keyboard`（XKB v1）→ `libxkbcommon` UTF-8 解码与 `wl_data_device_manager` 跨客户端管道剪贴板传输 | V-02 |
| AC-03 | 两端均通过真实 `PRIME` + `zwp_linux_dmabuf_v1` 零拷贝主平面直出（`dmabuf_imports >= 1`、`dmabuf_direct_commits >= 2`、弹窗回退、回切直出、`--force-composite` 像素逐位一致）及透明全屏 `ARGB8888` 拒直出 → `set_opaque_region` 后放行直出实证 | V-03 |
| AC-04 | 两端均完成 DRM 多平面枚举与软件光标安全回退日志验证，并实证 `F11` 真实原子 `ACTIVE=0` 休眠（`dpms_sleep_commits == 0`）→ `F12` 原子 `ACTIVE=1` 唤醒且唤醒前后画面像素逐位一致 | V-04 |
| AC-05 | 交付零隐式编译的 `experiments/compositor/phase2/{profile165.py, prepare.py, run.py, check.py, controls.py, README.md}` 与 `tests/test_compositor_phase2.py`；离线 `check.py`、≥ 18 项隔离变异反例与单测每条严格 ≤ `10.000 s` | V-05 |
| AC-06 | 独立只读终审 PASS，合入归档、更新设计 04 / 设计 06 / 路线图 / `DEBTS.md`、清理 `.wt/os-165`、主检出复算通过（含 PLAN-164/163/162/161/160 零退化）并推送 `origin/main` | 全部 |

## 4. 执行步骤

- [x] T-01 在 Aunix ARM64 KVM 与 StarryOS ARM64 KVM 实测 `/dev/dri/card0` 多平面清单、`DRM_CAP_PRIME`（`PRIME_HANDLE_TO_FD`/`FD_TO_HANDLE`/`ADDFB2`）及原子 `ACTIVE=0` DPMS 能力（`diag-drm-p2`）。
- [x] T-02 创建 `PLAN-165` 计划、隔离工作树 `.wt/os-165/auto-os`（`plan-165-dev`）并登记 `policy.json`。
- [x] T-03 扩展 `host/compositor`：`xkb.rs`（XKB v1 键图与修饰态）、`input.rs`（多键盘 + 指针 `evdev`）、`drm.rs`（多平面枚举/硬件光标/Overlay 预检、`PRIME_FD_TO_HANDLE` + `ADDFB2` 零拷贝导入、原子 DPMS `ACTIVE=0/1`）、`planner.rs`（多平面规划、半透明全屏判定、`opaque_region`、DPMS 休眠抑制）、`wayland.rs`（`wl_keyboard`、`wl_data_device_manager` v3、`zwp_linux_dmabuf_v1`、`wl_region` + `set_opaque_region`）及 ≥ 15 项离线 Rust 单测。
- [x] T-04 实现 Phase 2 轻量化测试客户端（`text_clip_client.c`、`dmabuf_client.c`、`alpha_client.c`、`session165.c`）与零隐式编译套件 `experiments/compositor/phase2/{profile165.py, prepare.py, run.py, check.py, controls.py, README.md}` 及 `tests/test_compositor_phase2.py`（≥ 18 项变异反例）。
- [x] T-05 显式冻结构建并运行 Aunix + StarryOS 正式全量冷启动验收套件、离线核验、≥ 18 项变异反例及全部 Rust/Python 离线单测（同时回归 PLAN-164 兼容性）。
- [x] T-06 编写 `docs/reports/plan-165.md` 并在 `plan-165-dev` 冻结干净提交，转 `execution_done`。
- [x] T-07 派发独立只读终审子代理审计冻结提交并在全新目录独立复跑全量套件、变异反例及历史非回归。
- [x] T-08 终审 PASS 后合入 `main`、记录复审、更新设计 04 / 设计 06 / 路线图 / `DEBTS.md`、归档清理 `.wt/os-165`、主检出复算并推送 `origin/main`。

## 5. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2027-01-01 | new | PLAN-165 | 1 | pass | work（用户明确授权继续推进轨道 2 Phase 2，且前置双核实测 `diag-drm-p2` 已确认 PRIME=3 与原子 DPMS 可用） |
| 2027-01-01 | review | PLAN-165 | 1 | pass | merge（[独立只读终审 PASS](../../reviews/plan-165.md#review-01)，基于冻结提交 `2f94f2b` 完成 `review165-01` 6/6 冷启复跑、18/18 反例与 PLAN-158～164 非回归） |
