---
roadmap_id: K-05
plan_id: PLAN-160
status: archived
feature_name: spark-zcore-arm64-counter-rq
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-159]
created_at: 2026-12-31
updated_at: 2026-12-31
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 9
total_steps: 9
---

# [PLAN-160] Spark ARM64 上的 zCore Counter RQ 窗与 K-05 闭环（K-05 E）

## 0. 变更摘要

承接 [K-05 E](../../roadmaps/autoos-kernel-ports.md#k-05) 与[设计 06 r13](../../design/06-low-power-devices-and-kernel-roadmap.md#spark-counter-rq)，作为 K-05 核心五阶段（A～E）的收官闭环计划。复用已归档的 [PLAN-159](159-spark-zcore-arm64-counter-window.md) 冻结纯 Wayland AArch64 `autonix-counter` 良包/坏包、发行记录、静态 `hello-ac.elf` 原件、ARM64 单窗 Wayland 合成器 `compositor` 及 24 份 zCore ARM64 基线补丁（`0001～0024`），新增同源冻结纯 Wayland `auto-ui-tool`（`rqhost` 守护进程）、`ui-desktop`（`--launch-installed` 与 `AUTO_OS_RQHOST_LAUNCHER` 自动拉起入口）、`adopt` 后代托管器与 `ipc`/`rights` 本地通信探针。对照 [K-02（PLAN-142）](142-zcore-x86-64-native-counter.md) 在 Aunix ARM64 KVM 与独立 ARM64 zCore（TCG 对照 + KVM 连续两轮各 9 例 / 10 次冷启，共 20 次冷启）验收独立窗、自动 RQHost 窗（监听 ≤ 5.000 s、末窗关闭回收）、显式 RQHost `SIGTERM` 断连（`HostLost` 退出）、安装预检正反例、本地 IPC/传 fd 及静态回归，并将 zCore KVM 每例端到端耗时严格收紧至 **≤ 10.000 s**（含准备、QMP、来宾、离线校验与清理）。

## 1. 目标

1. 复用 PLAN-159 逐字节冻结的纯 Wayland `autonix-counter`（`0c54dbdc…`）、单字节篡改 `counter-bad`（`740976b1…`）、`counter.release.json`、`hello-ac.elf`（`83e2380f…`）与 `compositor`；从固定提交构建并冻结纯 Wayland（零 X11 `NEEDED`）AArch64 `auto-ui-tool`（`rqhost`）与 `ui-desktop`（`--launch-installed`），并保持与 Aunix 基盘一致的 Nix 运行库闭包。
2. 在 Aunix ARM64 KVM 基线上以同一冻结制品验证预检正反例（`independent` 与 `rq`）、独立窗两轮交互、自动 RQHost 窗两轮交互（自动拉起监听 ≤ 5 s + 末窗关闭后托管器回收 `rqhost`）以及显式 RQHost 窗（首帧后向宿主发 `SIGTERM`、`exit=143`、客户端报 `HostLost` 并退出），建立跨平台像素与协议对照基线。
3. 在独立 ARM64 zCore（24 份基线补丁 `0001～0024` 之上仅按首错增量补齐，含 PLAN-159 复审记录的边界加固）完成与 K-02 同口径的 **两轮 × 9 例 / 10 次冷启** 正式 KVM 验收矩阵（`native`、`ipc` [2 次冷启：`ipc-dyn` + `rights`]、`verify-independent`、`verify-rq`、`bad-independent`、`bad-rq`、`independent`、`rq`、`explicit`）与 zCore TCG RQ 参照，满足每例端到端 **≤ 10.000 s** 与自动 RQHost 监听 **≤ 5.000 s**。
4. 交付独立离线复算器、隔离变异反例（每条离线命令 ≤ 10.000 s）与离线单测，经独立只读复审、合入归档与主检出复算后，将 K-05 A～E 路线正式闭环并推送 `origin/main`。不改动 `docs/specs/release/linux-app-launch.md` 合同，不改动其他仓工作树 WIP，不宣称多窗口桌面、DRM/硬件加速、SMP、WFI 低功耗或实机驱动。

## 2. 架构方案

```text
复用 P159 冻结 autonix-counter / counter-bad / release / hello-ac.elf / compositor / Nix 闭包
+ 固定源构建 AArch64 纯 Wayland auto-ui-tool (rqhost) & ui-desktop (--launch-installed) + adopt/ipc 助手
  ├─ Aunix KVM    原基盘 root.raw + 独立写层 + 只读 vdb → verify/bad/independent/rq/explicit 基线像素与日志
  └─ zCore ARM64  24 补丁基线 (0001～0024) + 按首错最小增量 → UEFI esp.img + 只读 VirtIO-Blk rootfs.sfs
       ├─ TCG 参照   rq / explicit 功能对照（≤ 60 s）
       └─ KVM 正式   连续 2 轮 × 9 例 / 10 次冷启（共 20 次独立冷启，每例端到端 ≤ 10.000 s）：
            1. native              静态 hello-ac.elf 14 字节回归
            2. ipc (2 冷启)        ipc-dyn (UDS/SO_PEERCRED/flock/shm) + rights (SCM_RIGHTS)
            3. verify-independent  ui-desktop --verify-only（spawns=0）
            4. verify-rq           ui-desktop --verify-only（spawns=0）
            5. bad-independent     篡改坏包拒绝（spawns=0）
            6. bad-rq              篡改坏包拒绝（spawns=0）
            7. independent         独立窗 2 轮（0→1→2→Reset 0→关窗→新 PID 重开 0→关窗）
            8. rq                  adopt 托管 + 自动拉起 auto-ui-tool rqhost（≤5 s 监听）+ 2 轮 RQ 窗 + 末窗回收
            9. explicit            显式 auto-ui-tool rqhost + 首帧 + QMP F8 → SIGTERM host(143) + 客户端 HostLost 退出
```

## 3. 技术栈与固定输入

- 只读基线：`P153=~/autostack/plan-artifacts/plan-153/auto-os`，`P156=~/autostack/plan-artifacts/plan-156/auto-os`，`P159=~/autostack/plan-artifacts/plan-159/auto-os`（持有 `OS-159-HOLD`）。
- 私有产物根：`P=~/autostack/plan-artifacts/plan-160/auto-os`（`0700`，已登记于 `policy.json`）。
- AutoOS 主线基线：`auto-os@157d18e076549d4ab5654aa24dfe73a17e7a3d06`（含 `0001～0024` 全部 24 份补丁与 `host/desktop`）。
- 固定源提交（只读复用 `P159/src/` 隔离干净克隆，严禁修改兄弟目录 WIP）：`auto-ui@5c27078b…`、`auto-lang@7a599529…`、`auto-down@ec81459e…`、`auto-web@f5ea2536…`、`auto-parser@ec94e235…`、`zCore@8de51f4e…`。
- 冻结复用制品：`autonix-counter`（`0c54dbdc…`）、`counter-bad`（`740976b1…`）、`hello-ac.elf`（`83e2380f…`）、Aunix `root.raw`（`99dcd4f7…`）、QEMU 8.2.2（`819ec102…`）。

## 4. 详细设计

### 4.1 制备与载荷（`D=experiments/zcore/arm64/rq`）

1. 仅 `D/prepare.py` 允许编译，所有运行/检查/反例/单测脚本零隐式编译。
2. `prepare.py payload` 校验并逐字节复制 `P159/payload06` 的 `autonix-counter`、`counter-bad`、`counter.release.json`、`hello-ac.elf` 与 `compositor`；从 `P159/src/auto-ui` 构建纯 Wayland release `auto-ui-tool`（复用 `P159/target-ui` 缓存），从隔离克隆的 `auto-os@157d18e` 构建纯 Wayland release `ui-desktop`（`--manifest-path host/desktop/Cargo.toml`，零 `linux-x11`），均执行 `strip --strip-all` + Nix `patchelf`（统一 `PT_INTERP` 与 `DT_RUNPATH`）并校验零 X11 `NEEDED`。
3. 编译 C 来宾工具：`session`（单入口支持 `native`、`ipc`、`rights`、`verify-independent`、`verify-rq`、`bad-independent`、`bad-rq`、`independent`、`rq`、`explicit` 与 Aunix `linux` 全序列；包含 `PR_SET_CHILD_SUBREAPER` 托管自动 `rqhost` 与 `KEY_F8` 触发显式 `SIGTERM`）与 `adopt`（后代托管子进程，确保自动拉起的 `auto-ui-tool rqhost` 在末窗关闭后由真实 `waitpid` 回收并打印状态）。
4. 递归解析全部运行库闭包并与 Aunix `root.raw` 逐字节校验一致，打包只读 `payload.ext4` 与 SFS  staging 树。

### 4.2 RQ 窗交互、自动拉起与显式断连契约

- **`rq` 模式（自动 RQHost）**：来宾设置 `AUTO_OS_RQHOST_LAUNCHER=/run/os153/bin/auto-ui-tool` 与 `XDG_RUNTIME_DIR=/tmp/os160-runtime`（UID/GID 1000、`0700`），通过 `adopt` 启动 `ui-desktop --launch-installed counter --render-mode rq ...`。核对日志 `[auto-os-launch] rqhost session host absent; spawned ... pid=<H> listening after <ms>ms`（要求 `<ms> <= 5000`）、`[rqhost] adopt counter`、`[rqhost] window opened for 'counter'`、`[rqhost] first frame 'counter'`、Counter 两轮完整交互（`0 → 1 → 2 → Reset 0 → 关窗（空白桌面）→ 新 PID 重开 0 → 关窗`）以及两轮末窗关闭后 `adopt` 真实回收 `rqhost`（`waitpid` 返回 `rc=0` 且无残留进程）。
- **`explicit` 模式（显式 RQHost + SIGTERM 断连）**：监督器先直接启动 `auto-ui-tool rqhost` 并等待 `autodesk-rqhost.sock` 就绪，再启动 `ui-desktop --launch-installed counter --render-mode rq ...`（不触发自动拉起）。首帧截屏确认 `Counter: 0` 后，宿主经 QMP `input-send-event` 发送 `F8` 键（经 VirtIO-Keyboard `/dev/input/event1` 送达监督器）；监督器向显式宿主发 `SIGTERM`，核对宿主退出码 `143`（`status=15`）、客户端报告 `[autodesk-client] exit=HostLost` 并退出、窗口消失（`frame_closed` 空白）及全程有序回收。
- **`independent` 模式**：确认零 `[rqhost]` / `autodesk-rqhost` 日志，两轮完整交互与跨平台像素一致。
- **单核冷启 ≤ 10.000 s 预算**：单次冷启仅执行目标用例（如 `rq` 仅跑自动 RQHost 2 轮），配合 `0021` 按需分页、`0023` $O(1)$ SFS 页缓存、`0028` 64 KiB 多扇区 DMA `VirtIoBlk` 与 `LOG=warn`，并对 `run.py --mode kvm-case` 单例总墙钟（含媒体副本准备、QMP、来宾执行、离线断言与临时镜像清理）严格施加 `<= 10.000 s` 硬判据。

### 4.3 内核增量与边界加固

在 24 份基线补丁（`0001～0024`）之上，按需补齐：
1. PLAN-159 复审记录的边界加固（`0025`：`eventfd`/`timerfd` 阻塞路径 `ThreadState::Dying` 检查、`sendmsg`/`recvfrom` 控制/缓冲上限及 `gnu.rs` `checked_add`）。
2. T-03/T-04 在 zCore ARM64 上实测 `auto-ui-tool rqhost`、`ui-desktop --launch-installed`、VirtIO-Keyboard `F8` 及 `HostLost` 过程中触发的任何真实首错（逐项独立补丁、留存改前首错日志）。

## 5. 测试设计与验收标准

<a id="ac"></a>

| ID | 必须同时满足的结果 | 覆盖 |
|---|---|---|
| AC-01 | 复用 PLAN-159 冻结 Counter/hello/compositor，新增冻结纯 Wayland AArch64 `auto-ui-tool` 与 `ui-desktop`，零 X11 `NEEDED`，全部补丁从 `8de51f4` 干净重放一致，零隐式编译 | V-01 |
| AC-02 | Aunix ARM64 KVM 基线完成 `verify`/`bad`（independent & rq）、`independent`、`rq`（自动监听 ≤ 5 s + 末窗回收）与 `explicit`（`SIGTERM` 143 + `HostLost`），冻结基准像素与日志 | V-02 |
| AC-03 | 独立 zCore ARM64 KVM 连续两轮完成全部 9 例 / 10 次冷启（共 20 次冷启：`native`、`ipc`[2]、`verify-independent`、`verify-rq`、`bad-independent`、`bad-rq`、`independent`、`rq`、`explicit`），另含 zCore TCG `rq`/`explicit` 对照；窗口帧与 Aunix 逐像素一致，自动 RQHost 4 次监听均 ≤ 5.000 s，显式断连报告 `HostLost` | V-03～V-06 |
| AC-04 | zCore KVM 连续两轮全部 18 次用例（20 次冷启）**每一例端到端严格 ≤ 10.000 s**（含准备、QMP、来宾、断言与清理），Aunix ≤ 180 s，TCG ≤ 60 s，QMP ≤ 10 s，清理 ≤ 5 s | §10 |
| AC-05 | 离线复算器、≥16 项隔离变异反例（覆盖 `ready_ms > 5000`、缺 `HostLost`、显式宿主非 143、自动宿主未回收、独立窗出现 `rqhost`、像素互换、超 10.000 s 等）与离线单测全部通过且每条命令 ≤ 10.000 s | V-07 |
| AC-06 | 独立只读复审通过，合入归档并清理工作树后主检出离线复算通过，K-05 A～E 路线在设计 06 与 `autoos-kernel-ports.md` 正式闭环并推送 `origin/main` | 全部 |

## 6. 执行步骤

- [x] T-01 冻结 ARM64 `auto-ui-tool`、`ui-desktop` 与 `PLAN-160` 载荷（`prepare.py payload`），逐字节复用 `P159` Counter 良包/坏包与 `hello-ac.elf`，校验零 X11 与 Nix 闭包一致。
- [x] T-02 在 Aunix ARM64 KVM 跑通 `verify`/`bad`、`independent`、`rq`（自动拉起 ≤ 5 s + 末窗回收）与 `explicit`（`SIGTERM` + `HostLost`），冻结像素与协议基线。
- [x] T-03 合入边界加固补丁 `0025` 并打包 zCore ARM64 `rootfs.sfs` + `esp.img`，在 zCore KVM 验证 `native`、`ipc`、`verify-*`、`bad-*` 与 `independent`（均 ≤ 10.000 s）。
- [x] T-04 在 zCore ARM64 KVM（及 TCG 对照）跑通 `rq`（自动 RQHost 监听 ≤ 5 s + 2 轮交互 + 末窗回收）与 `explicit`（VirtIO-Keyboard `F8` → `SIGTERM` 143 → `HostLost`），解决真实首错（`0026`–`0028`）并满足每例 ≤ 10.000 s。
- [x] T-05 实现 `run.py`、`check.py`、`controls.py`（16 项隔离变异反例）与 `tests/test_zcore_arm64_rq.py`（全部离线命令 ≤ 10.000 s）。
- [x] T-06 干净重放全部 28 份补丁，记录门控快照并执行正式验收 `formal02/suite`：Aunix KVM + zCore TCG 对照 + zCore KVM 连续两轮（2 × 9 例 / 20 次冷启，全员 1.524～4.803 s ≤ 10.000 s）+ 离线复算（0.946 s）+ 16/16 反例（2.723 s）+ 单测（0.001 s）。
- [x] T-07 编写复跑说明、补丁说明、`docs/reports/plan-160.md`，更新设计 06、K-05 路线与 `DEBTS.md`，提交至 `plan-160-dev` 转 `execution_done`。
- [x] T-08 派发独立只读复审子代理审计冻结提交 `807338f` 并在新目录 `P160/review160-01/suite` 独立复测完整 23 冷启矩阵与 16/16 反例，终审结论 **PASS**（[reviews/plan-160.md](../../reviews/plan-160.md#review-01)）。
- [x] T-09 复审通过后合入 `main`、归档 `PLAN-160`、标记 K-05 A～E 正式闭环、清理 `.wt/os-160`、主检出复算并推送 `origin/main`。

## 7. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2026-12-31 | new | PLAN-160 | 1 | pass | work（沿用用户 2026-12-31 已批准的 K-05 A～E 闭环授权与 ≤10.000 s / 自动监听 ≤5 s 时限，立即创建 `.wt/os-160` 启动实施） |
| 2026-12-31 | final | PLAN-160 | 1 | pass | merge & archive（独立只读终审子代理复测 `review160-01/suite` 23/23 冷启通过，KVM 18 例 `1.045～4.493 s`，自动监听 `68～84 ms`，`check.py` `0.975 s`，`controls.py` 16/16 `2.768 s`，0 阻断项，K-05 A～E 正式闭环） |

## 10. 专项计时口径（用户 2026-12-31 已批准）

- zCore ARM64 KVM 正式 2 轮 × 9 例 / 10 次冷启：每例端到端 **≤ 10.000 s**（含准备、QMP、来宾、断言与清理），自动 RQHost 监听 **≤ 5.000 s**。
- 分阶段上限：QMP ≤ 10 s、Aunix KVM ≤ 180 s、zCore TCG ≤ 60 s、清理 ≤ 5 s；所有普通离线单测、复算与变异反例包装命令严格 **≤ 10.000 s**。
