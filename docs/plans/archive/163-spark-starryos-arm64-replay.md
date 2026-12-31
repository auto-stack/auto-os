---
roadmap_id: K-05
plan_id: PLAN-163
status: archived
feature_name: spark-starryos-arm64-replay
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-125, PLAN-162]
created_at: 2026-12-31
updated_at: 2026-12-31
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/kernel-ports]
current_step: 9
total_steps: 9
---

# [PLAN-163] Spark ARM64 StarryOS 复验（轨道 1b · K-01 → K-03 对标）

## 0. 变更摘要

承接已归档的 x86_64 [PLAN-125（StarryOS K-01）](archive/125-starryos-x86-64-native-counter.md)、[PLAN-151（StarryOS K-03B）](archive/151-starryos-desktop-usability.md) 与 Spark ARM64 zCore 轨道 1a（[PLAN-161](archive/161-spark-zcore-arm64-wfi-wakeup.md)、[PLAN-162](archive/162-spark-zcore-arm64-writable-session.md)），完成「轨道 1（现有内核适配深化）」的最后一块拼图：**在 Spark ARM64 上独立引导 StarryOS（基于 `rcore-os/tgoskits`）**，逐字节复用 K-05 冻结的 AArch64 Auto 原生 ELF（`hello-ac.elf`）、纯 Wayland AutoUI Counter（`autonix-counter`、`counter-bad`、`ui-desktop`、`auto-ui-tool`）以及多应用持久化面板（`notes_pad`），沿 `K-01（原生 + 双模式 Counter）→ K-03（多应用并发会话 + 跨冷重启 NVMe ext4 持久化）` 完成端到端复验，并与既有 Aunix ARM64 KVM / zCore ARM64 KVM 基线横向对照。

## 1. 目标

1. **StarryOS ARM64 独立内核构建与引导实证（V-01）**：
   - 在私有产物根 `P163` 中独立配置 `RUSTUP_HOME`（`nightly-2026-11-13` + `aarch64-unknown-none-softfloat` + `rust-src` + `llvm-tools`）与 `CARGO_HOME`，拉取并锁定上游 `rcore-os/tgoskits`（首检 `79fe50912188a2067acfe85d2a0b1c706cb39c96`，与 PLAN-125 同基线；若 ARM64 实测存在已修复的上游缺陷，留存改前复现后记录最小补丁或精确锁定修订），构建含 `virtio-gpu`、`virtio-input`、`nvme`、`serial`、`rtc` 的 ARM64 StarryOS 内核镜像与 Alpine ARM64 rootfs。
   - 实测 Spark 原生 KVM 与 QEMU TCG 两种加速模式下的 StarryOS ARM64 引导与中断路径，实录实际加速器能力及边界（不假冒 KVM，QMP 强制核对 `query-kvm`）。
2. **K-01 原生静态 Auto ELF 与包校验/IPC 复验（V-02、V-03）**：
   - 在 StarryOS ARM64 来宾内直接执行逐字节复用的 PLAN-153 静态 AArch64 `hello-ac.elf`，校验原始 stdout 为 14 字节 `Hello, world!\n`、stderr 为空、退出码 `0`。
   - 验证安装态包预检（好包通过、1 字节篡改 `counter-bad` 拒绝且零启动），以及非零 UID（UID 1000）进程间的 `SO_PEERCRED`、共享映射与 `flock` 互斥行为。
3. **K-01 / K-02 AutoUI Counter 独立窗与 RQ 窗复验（V-04）**：
   - 在 StarryOS ARM64 来宾图形会话（优先复用上游 DRM/pixman Weston，或按实测记录 Wayland 合成器栈）中，以 UID 1000 运行逐字节复用的 `ui-desktop --launch-installed counter`：
     - **独立窗（`independent`）**：点击 `+` 两次（`0 → 1 → 2`）→ Reset（`0`）→ 关窗退出 → 新进程重开初值 `0`；
     - **RQ 窗（`rq`）**：自动拉起 `auto-ui-tool rqhost`（监听 ≤ `5000 ms`）→ 点击递增 → 关窗后 `adopt` 完整回收后代（`bad_desc=0`）；
     - **显式断连（`explicit`）**：显式 `rqhost` 收到 `SIGTERM` 后，客户端干净退出并记录 `HostLost`，无独立窗回退。
4. **K-03 多应用并发桌面会话与跨冷重启 NVMe ext4 持久化（V-05）**：
   - 在 StarryOS ARM64 同一图形会话中并发运行 `autonix-counter`（RQ 窗）与 `notes_pad`（写盘至可写 NVMe ext4 `/data/session/note.dat`）：验证双窗并发渲染、焦点切换、关闭 Counter 后 `notes_pad` 保持活跃并经 `.tmp → fsync → rename → sync` 写入本轮唯一 `persist_nonce` 与 `rev=3` → 正常关机 → 核验宿主机 NVMe 磁盘镜像 SHA-256 变化 → 全新 QEMU 进程冷重启挂载同盘 → `notes_pad` 自动读回并渲染 `rev=3` 且 `persist_nonce` 一致（同步验证 `ftruncate` / `fsync` / `unlink` / `sync`），并与 Aunix ARM64 KVM / zCore ARM64 KVM 双窗像素基线核对。
5. **零隐式编译框架、≥ 12 项隔离变异反例与独立终审（V-06）**：
   - 交付 `experiments/starryos/arm64/{profile163.py, prepare.py, run.py, check.py, controls.py, README.md}` 与 `tests/test_starryos_arm64.py`；
   - `run.py` / `check.py` / `controls.py` / 单测严格零隐式编译；全部离线单测、复算器与 ≥ 12 项变异反例每条严格 ≤ `10.000 s`；经独立只读终审 PASS 后合入归档、清理 `.wt/os-163` 并推送 `origin/main`。

## 2. 架构方案

```text
rcore-os/tgoskits (ARM64 StarryOS, aarch64-unknown-none-softfloat)
  ├─ 内核驱动: ax-driver/{serial, nvme, virtio-gpu, virtio-input} + ax-runtime/{rtc, display}
  ├─ 可写根盘: NVMe ext4 (rootfs-aarch64-alpine.img，含 /opt/autoos 与 /nix/store 只读载荷副本 + 可写 /data)
  └─ 图形与会话栈: StarryOS DRM / fb0 + Wayland 合成器（实测 Weston DRM/pixman 或多窗 Wayland 合成器）

冷启动验证序列（独立 QEMU 实例，独立 PID 与随机 challenge token）：
  1. 原生 + 包预检 + IPC + 独立窗 + 显式断连（K-01 / K-02 闭环）
  2. 多应用持久化会话（Boot 1：自动 RQHost Counter + notes_pad 写 rev=3 + nonce → 关机
                      → Boot 2：全新 QEMU 挂载同一 NVMe ext4 盘读回校验并渲染 rev=3 + 独立 Counter）
  3. 连续两轮冷启验收（KVM / TCG 依实测能力分列）+ Aunix ARM64 KVM 基线交叉核验
```

## 3. 技术栈与固定输入

- 私有产物根：`P163=/home/zpm/autostack/plan-artifacts/plan-163/auto-os`（`0700`，登记于 `policy.json`）。
- 隔离构建工具链：`RUSTUP_HOME=$P163/rustup`（`nightly-2026-11-13` + `aarch64-unknown-none-softfloat`）、`CARGO_HOME=$P163/cargo`、宿主机 `e2fsprogs`（`debugfs`/`mke2fs`/`e2fsck`）、固定 QEMU 8.2.2（`P156/tools/usr/bin/qemu-system-aarch64`）。
- 只读复用基线（严禁篡改）：
  - `P153` / `P160/payload10`：冻结 AArch64 `hello-ac.elf`、`autonix-counter`、`counter-bad`、`ui-desktop`、`auto-ui-tool`、`adopt`、Nix glibc 2.42 / Wayland 1.25.0 运行库；
  - `P162/formal06-kernel`：冻结 AArch64 `compositor_multi`、`notes_pad`（及 `formal08/aunix` 像素对照基线）。
- 隔离工作树：`/home/zpm/autostack/.wt/os-163/auto-os`（分支 `plan-163-dev`），严禁触碰 `/home/zpm/autostack/auto-os` 及兄弟目录 WIP。

## 4. 需求分析与背景调查

- **上游现状核实**（2026-12-31 预探）：
  - `rcore-os/tgoskits@79fe5091`（PLAN-125 同提交）与最新 `dev`（`f72996e4`）在 `apps/starry/wayland/` 中均原生提供 `build-aarch64-unknown-none-softfloat.toml` 与 `qemu-aarch64.toml`（`uefi = false`、`to_bin = true`、`nvme`、`virtio-gpu-pci`、`virtio-keyboard-pci`、`virtio-mouse-pci`），`prebuild.sh` 已支持 `aarch64` Alpine Weston APK 预取。
  - 需在 T-01/T-02 实测确认：① `79fe5091` 在 Spark ARM64 上的 `cargo xtask starry` 编译与引导；② Spark KVM（`-accel kvm -cpu host -machine virt,gic-version=3` 或 `gic-version=2`）与 TCG 下 StarryOS ARM64 的中断控制器、NVMe 与 VirtIO-GPU/Input 行为；③ 来宾内 Alpine musl 环境与隔离 Nix `/nix/store` glibc 2.42 动态装载器并存（`PT_INTERP` 绝对路径 `/nix/store/.../ld-linux-aarch64.so.1` 天然与 Alpine `/lib/ld-musl-aarch64.so.1` 零冲突！）。

## 5. 详细设计

### 5.1 显式构建与离线镜像制备（`experiments/starryos/arm64/prepare.py`）

1. 显式构建步骤（仅在 `prepare.py` 中执行，其他脚本严禁触发编译）：
   - 核对上游 `tgoskits` 锁定提交与增量补丁（若有，以 `git apply --cached --whitespace=error` 从干净上游重放并记录 diff SHA-256）；
   - 构建 ARM64 StarryOS 内核镜像（`starry.bin`），记录 ELF/BIN SHA-256；
   - 以 Alpine ARM64 rootfs 为基盘，注入只读 `/run/os153`（复用 `P160/payload10` 冻结 `hello-ac.elf`、`autonix-counter`、`counter-bad`、`ui-desktop`、`auto-ui-tool`、`adopt` 及 `P162` 冻结 `notes_pad`/`compositor_multi`）、`/nix/store` 最小运行库闭包、UID 1000 普通用户与只读/可写校验脚本，产出冻结基准磁盘 `rootfs-init.img` 与 `manifest.json`。

### 5.2 来宾会话与宿主机运行器（`experiments/starryos/arm64/run.py`）

1. 每次冷启从 `rootfs-init.img` 创建独立磁盘副本（双冷启持久化对共享同一 `work.img` 实现真跨冷重启读写）；
2. 通过 QMP 核验 QEMU 可执行文件 SHA-256、加速器状态（`query-kvm`）、`query-status`，通过 `input-send-event` 与 `screendump` 驱动交互并留存完整串口与截图证据；禁止任何伪造屏幕或外部中断刺激。
3. 执行全量冷启矩阵：
   - **原生 + 校验 + IPC + 独立窗 + 显式断连**（K-01 / K-02）；
   - **双冷启持久化多应用会话（Boot 1 → 关机 → 摘要校验 → Boot 2 冷重启读回渲染）**（K-03），连续两轮（Round 1 & Round 2），如实记录 KVM 与 TCG 实测结果。

### 5.3 离线核验、≥ 12 项变异反例与单测

- `check.py`：离线校验 `manifest.json`、冻结输入 SHA-256、QMP 加速与 PID/token 唯一性、原生 14 B 输出、包校验正反例、独立窗与 RQ 窗像素跃迁、`adopt` 后代回收、`HostLost` 退出、双冷启 `work.img` 磁盘哈希链与 `rev=3` + `persist_nonce` 读回、重启像素一致，运行严格 ≤ `10.000 s`。
- `controls.py`：在隔离临时副本上注入 ≥ 12 项真实变异（删原生输出、篡改好包/错包结果、磁盘未变、持久化链断裂、错 `persist_nonce`、缺 `HostLost`、缺自动 RQHost、监听超时、关窗未清屏、重启像素不匹配、假 KVM / 错加速器、超预算等），逐项断言被 `check.py` 精确拦截，总耗时 ≤ `10.000 s`。
- `tests/test_starryos_arm64.py`：离线纯逻辑单测（参数构造、坐标换算、正则解析、输入摘要、QMP 禁令等），≤ `10.000 s`。

### 5.4 规范增量

- 无公共应用合同变更；合入时同步更新 `docs/design/06-low-power-devices-and-kernel-roadmap.md`、`docs/roadmaps/autoos-kernel-ports.md` 与 `docs/plans/DEBTS.md`（登记 StarryOS ARM64 实测兼容边界）。

## 6. 测试设计

| 编号 | 测试项 | 核心观测与判据 |
|---|---|---|
| V-01 | StarryOS ARM64 干净构建与引导实证 | 锁定 `tgoskits` 提交与内核 SHA-256，实测 KVM / TCG 引导与内核识别（`uname -a` 含 `Starry` + `aarch64`） |
| V-02 | K-01 原生静态 `hello-ac.elf` | 逐字节复用 PLAN-153 ELF；stdout 14 B `Hello, world!\n`、stderr 空、`rc=0` |
| V-03 | K-01 包预检正反例与 IPC | `ui-desktop --verify-only` 好包通过、1 字节篡改 `counter-bad` 拒绝零启动；UID 1000 `SO_PEERCRED`、共享映射与 `flock` 互斥通过 |
| V-04 | K-01/K-02 Counter 独立窗、自动 RQ 窗与显式断连 | 独立窗 `0→1→2→Reset 0→关窗→重开 0`；RQ 窗自动 `rqhost` 监听 ≤ 5000 ms、交互递增、关窗后代全回收；显式 `SIGTERM` 触发 `HostLost` 无回退 |
| V-05 | K-03 多应用并发会话与跨冷重启 NVMe ext4 持久化 | Boot 1 双窗并发（Counter + `notes_pad`）→ 关 Counter 后 `notes_pad` 写 `rev=3` + `persist_nonce` 落盘 → 关机核验磁盘 SHA-256 变更 → 新 QEMU Boot 2 挂载同盘读回并渲染 `rev=3` + `ftruncate`/`unlink` 通过（连续两轮） |
| V-06 | 离线复算、≥ 12 项变异反例与单测 | `check.py`、`controls.py`（≥ 12 项）与 `tests/test_starryos_arm64.py` 全部通过且每条严格 ≤ `10.000 s`，零隐式编译 |

## 7. 验收标准

<a id="ac"></a>

| ID | 验收标准 | 覆盖 |
|---|---|---|
| AC-01 | 锁定 `tgoskits` 源码与构建清单，无隐式编译产出可复现 ARM64 StarryOS 内核与基准盘；来宾实证为真实 `aarch64` StarryOS 内核（非 Linux/Aunix 冒充） | V-01 |
| AC-02 | 逐字节复用冻结 `hello-ac.elf` 输出 14 B `Hello, world!\n` 退出 0；包预检正反例与 UID 1000 IPC/锁/共享映射全部通过 | V-02, V-03 |
| AC-03 | 逐字节复用冻结纯 Wayland AArch64 `autonix-counter`、`ui-desktop`、`auto-ui-tool`，实证独立窗、自动 RQHost 窗（监听 ≤ 5000 ms、后代全回收）与显式 `SIGTERM` `HostLost` 全部通过 | V-04 |
| AC-04 | 连续两轮完成双应用并发会话与跨全新 QEMU 冷重启 NVMe ext4 持久化闭环（Boot 1 写入 `rev=3` + `persist_nonce` 关机后磁盘摘要变化，Boot 2 挂载同盘读回并渲染 `rev=3`，像素一致） | V-05 |
| AC-05 | 离线 `check.py`、≥ 12 项隔离变异反例 `controls.py` 与 `tests/test_starryos_arm64.py` 全部通过且每条严格 ≤ `10.000 s` | V-06 |
| AC-06 | 独立只读终审 PASS，合入归档、更新设计 06 / 路线图 / `DEBTS.md`、清理 `.wt/os-163`、主检出复算通过（含 PLAN-160/161/162 零退化）并推送 `origin/main` | 全部 |

## 8. 执行步骤

- [x] T-01 创建隔离工作树 `.wt/os-163/auto-os`（`plan-163-dev`）与私有产物根 `P163`，拉取锁定 `tgoskits` 并安装隔离 `nightly-2026-11-13` 工具链。
- [x] T-02 在 Spark ARM64 上编译并实测引导 StarryOS ARM64 内核与 Alpine rootfs（实测 KVM 与 TCG、NVMe、VirtIO-GPU/Input 及 DRM/fb0 路径）。
- [x] T-03 装配只读冻结 ARM64 载荷（`hello-ac.elf`、`autonix-counter`、`ui-desktop`、`auto-ui-tool`、`notes_pad`、Nix glibc/Wayland 闭包），实测 K-01（原生 + 包预检 + IPC + 独立窗/RQ 窗/显式断连）。
- [x] T-04 实测 K-03 多应用并发桌面会话与跨全新 QEMU 冷重启 NVMe ext4 持久化闭环（Boot 1 → 关机 → Boot 2）。
- [x] T-05 实现 `experiments/starryos/arm64/{profile163.py, prepare.py, run.py, check.py, controls.py}` 与 `tests/test_starryos_arm64.py`（≥ 12 项反例，每条离线命令 ≤ `10.000 s`）。
- [x] T-06 显式构建冻结制品，记录宿主机门控快照并执行正式全量验收批次、离线复算、反例与单测。
- [x] T-07 编写 `experiments/starryos/arm64/README.md` 与 `docs/reports/plan-163.md`，提交至 `plan-163-dev` 转 `execution_done`。
- [x] T-08 派发独立只读复审子代理审计冻结提交并在新目录独立复跑正式套件与反例。
- [x] T-09 终审 PASS 后合入 `main`、记录复审、更新设计 06 / 路线图 / `DEBTS.md`、归档清理 `.wt/os-163`、主检出复算并推送 `origin/main`。

## 9. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2026-12-31 | new | PLAN-163 | 1 | pass | work（依据用户 2026-12-31「继续」推进轨道 1 最后一项，立即创建 `.wt/os-163` 启动 T-01 实施） |
| 2026-12-31 | final-review | PLAN-163 | 1 | pass | merge（独立复审 `review163-01` 10/10 冷启 `81.545s`、`check.py` `0.685s`、18/18 反例 `2.382s`，`VERDICT: PASS`，见 [plan-163.md](../../reviews/plan-163.md#review-01)） |

## 10. 待澄清事项与计时口径

- **无阻塞待澄清项**：沿用用户 2026-12-31 已批准的统一计时预算——全部普通离线单测、复算器与变异反例 ≤ `10.000 s`；QMP 握手 ≤ `10 s`、单次 StarryOS KVM 冷启按实测基线设严格上界（目标 ≤ `60 s`）、TCG ≤ `180 s`、清理 ≤ `5 s`；自动 RQHost 监听 ≤ `5000 ms`。
