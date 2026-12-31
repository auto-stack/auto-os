---
roadmap_id: K-05
plan_id: PLAN-161
status: archived
feature_name: spark-zcore-arm64-wfi-wakeup
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-160]
created_at: 2026-12-31
updated_at: 2026-12-31
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/kernel-ports]
current_step: 9
total_steps: 9
---

# [PLAN-161] Spark ARM64 zCore WFI 空闲唤醒修复与 GICv3 适配（轨道 1a-1 · 关闭 `#zcore-arm64-153`）

## 0. 变更摘要

承接用户 2026-12-31 批准的「轨道 1（现有内核适配深化）」首期任务与 [DEBTS.md#zcore-arm64-153](../DEBTS.md#zcore-arm64-153) 关闭条件。当前 Spark ARM64 zCore（[PLAN-153](153-spark-zcore-arm64-native.md)～[PLAN-160](160-spark-zcore-arm64-counter-rq.md)）在 `0007-arm64-idle-poll.patch` 中用 `core::hint::spin_loop()` 暂代 `cortex_a::asm::wfi()`，规避了 QEMU ARM64 KVM 用户态 GICv2（`gic-version=2,kernel-irqchip=off`）下空闲 `WFI` 卡死问题，但导致来宾空闲时持续满载自旋，无法进入后续多应用桌面与低功耗实板路线。本计划以实测取证定位 `WFI` 停住的根因，撤除 `spin_loop()` 轮询权宜实现、恢复真实 `WFI` 执行，同步评估并实现 ARM64 GICv3 驱动（打通 Spark 硬件加速的内核态 KVM GICv3 `gic-version=3,kernel-irqchip=on`），在重复空闲定时唤醒、TCG/KVM 静态对照与 PLAN-160 完整 RQ 窗回归中全部通过，经独立只读终审后正式关闭 `#zcore-arm64-153`。

## 1. 目标

1. **根因实证定位**：在干净隔离环境复现撤除 `0007` 后的 `WFI` 停滞，通过 QEMU/KVM 追踪与对照实验（`CNTP` IRQ 30 vs `CNTV` IRQ 27、`DAIF`+`ISB`、GICv2 spurious EOI 边界、`kernel-irqchip=off` 用户态 GICv2 vs `kernel-irqchip=on` 内核态 GICv3）确证根因归属，留存改前失败证据。
2. **恢复真实 `WFI` 并消除空闲忙等**：撤除 `vendor/preemptive-scheduler/src/arch/aarch64/mod.rs` 中的 `baremetal-test` `spin_loop()` 权宜分支，确保空闲路径执行真实 `cortex_a::asm::wfi()` 指令；在**无外部寄存器采样或刺激**的前提下，通过连续重复空闲定时唤醒（≥ 20 轮 `nanosleep` 空闲睡眠与定时 IRQ 唤醒）且空等期间宿主机 vCPU CPU 占用较轮询基线显著下降。
3. **ARM64 GICv3 内核态 KVM 路径适配与对照**：补齐 `drivers/src/irq/gic_v3.rs`（基于 ARM64 系统寄存器 `ICC_*_EL1` 与 `GICD`/`GICR` MMIO，自动或配置选择 GICv2/GICv3）并核实 Spark 原生内核态 KVM GICv3（`-machine virt,gic-version=3`，`kernel-irqchip=on`）与用户态 GICv2 两条路径上的真实 `WFI` 行为边界。
4. **全量回归与债务关闭**：以恢复真 `WFI` 后的增量补丁从 `zCore@8de51f4` 干净重放，复跑 TCG + KVM 静态原生对照、重复空闲定时唤醒正反例，以及 PLAN-160 Counter RQ 窗正式套件（连续两轮 KVM × 9 例 / 20 次冷启，保持每例 ≤ `10.000 s`、自动 RQHost 监听 ≤ `5.000 s`），离线复算与反例均 ≤ `10.000 s`，经独立只读终审后合入归档并关闭 `#zcore-arm64-153`。

## 2. 架构方案

```text
zCore@8de51f4 + 28 份基线补丁（0001～0028，撤除 0007 的 spin_loop 权宜，仅增补 0029+）
  ├─ 阶段 1（诊断对照）：复现 WFI 停滞，逐项隔离验证
  │    1) GICv2 spurious EOI + DAIF/ISB + CNTP(30) vs CNTV(27)
  │    2) QEMU ARM64 KVM: kernel-irqchip=off (userspace GICv2) vs kernel-irqchip=on (in-kernel GICv3)
  ├─ 阶段 2（驱动与真 WFI 恢复）：
  │    - 撤除 spin_loop()，恢复真实 cortex_a::asm::wfi()（并校验反汇编/ELF 确含 wfi）
  │    - 修复已确认的定时器/GIC/中断时序缺陷；新增 GICv3 驱动 (GICD + GICR + ICC_*_EL1)
  └─ 阶段 3（正式验收与回归）：
       ├─ WFI 重复空闲唤醒专项（TCG + KVM 连续 3 次冷启，20×50ms 空闲睡眠 + 实时 IRQ 计数 + 宿主机 /proc/<pid>/stat CPU 占空比对照）
       ├─ 既有 GICv2 路线对照（按 DEBTS.md#zcore-arm64-153 口径核验并记录最终结论）
       └─ PLAN-160 全量 23 冷启回归（Aunix + TCG rq/explicit + KVM 2×9 例 ≤ 10.000 s + 16/16 反例）
```

## 3. 技术栈与固定输入

- 私有产物根：`P161=/home/zpm/autostack/plan-artifacts/plan-161/auto-os`（`0700`，登记于 `policy.json`）。
- 只读复用基线：`P153`、`P156`、`P159`、`P160`（复用 `P160/payload10` 冻结载荷、`P156/tools` QEMU 8.2.2、`P156/cargo` 离线依赖、`zCore@8de51f4e81fb38a40eb1146b7cc5bc857df4e49a`）。
- 隔离工作树：`/home/zpm/autostack/.wt/os-161/auto-os`（分支 `plan-161-dev`），严禁触碰 `/home/zpm/autostack/auto-os` 及兄弟目录 WIP。

## 4. 需求分析与背景调查

- **上游与路线依据**：[autoos-kernel-ports.md#k-05](../../roadmaps/autoos-kernel-ports.md#k-05)、[设计 06 §1.2](../../design/06-low-power-devices-and-kernel-roadmap.md#spark-arm64) 与 [DEBTS.md#zcore-arm64-153](../DEBTS.md#zcore-arm64-153)。
- **代码基线核查**（`auto-os@1ea0ba8` / `P160/src/adapted`）：
  1. `vendor/preemptive-scheduler/src/arch/aarch64/mod.rs:29-44`：补丁 `0007` 将 `baremetal-test` 下的 `cortex_a::asm::wfi()` 替换为 `core::hint::spin_loop()`，且 `intr_on()`（`msr daifclr, #2`）后未插入 `isb`。
  2. `kernel-hal/src/bare/arch/aarch64/timer.rs:18-25`：`timer_now()` 读虚拟计数器 `CNTVCT_EL0`，而定时触发器使用 EL1 物理定时器 `CNTP_TVAL_EL0` / `CNTP_CTL_EL0`（IRQ 30），而非 EL1 虚拟定时器 `CNTV_TVAL_EL0` / `CNTV_CTL_EL0`（IRQ 27）。
  3. `drivers/src/irq/gic_400.rs:118-138`：GICv2 `handle_irq` 在 `irq_num == usize::MAX`（spurious IRQ ≥ 1020）时仍错误写入 `GICC_EOIR`；且驱动仅支持 GICv2 MMIO（`0x0800_0000` / `0x0801_0000`），尚无 GICv3（`GICD` `0x0800_0000`、`GICR` `0x080a_0000` + `ICC_*_EL1` 系统寄存器）支持。
  4. Spark 宿主 `query-gic-capabilities` 已实证硬件提供原生内核态 GICv3（`version=3, kernel=true`），而 GICv2 仅软件模拟（`version=2, kernel=false`）。
  5. `P153/irq01/qemu.log` 与 `irq02/irq` 显示：在 `gic-version=2,kernel-irqchip=off` + `CNTP`（IRQ 30）下，最后一条记录停在 `gic_set_irq irq 30 level 1` 而未进入 `gic_acknowledge_irq`，直至 QMP `info registers` 强制踢出 KVM vCPU 后才恢复执行。

## 5. 详细设计

### 5.1 诊断与内核补丁策略（`experiments/zcore/arm64/wfi/`）

1. **禁止篡改历史基线补丁**：不修改已归档的 `0001`–`0028` 补丁文件（保持 PLAN-153/158/159/160 历史离线复算 100% 不受影响）；PLAN-161 全部内核增量以 `0029+` 补丁形式叠加在 `experiments/zcore/arm64/wfi/patches/` 下，通过 `0029+` 撤除 `0007` 引入的 `spin_loop()` 权宜分支并恢复真 `cortex_a::asm::wfi()`。
2. **根因逐项隔离**：
   - 先复现撤除 `spin_loop()` 后的原故障（保留 `diag-wfi01` 失败记录）。
   - 验证在 `gic-version=2,kernel-irqchip=off` 下 `CNTV`（IRQ 27）与 `CNTP`（IRQ 30）、`isb` 屏障、spurious EOI 修正是否即可原生解除 `WFI` 卡死；并同步对比 `gic-version=3`（`kernel-irqchip=on`）路径。
   - 实现干净的 ARM64 GICv3 驱动（`drivers/src/irq/gic_v3.rs`），支持启动期按 `GICD_PIDR2` 架构版本位（`ArchRev == 3` vs `2`）或显式配置自动选择 GICv3 / GICv2，使同一份 zCore 内核二进制无缝支持 QEMU GICv2 与内核态 KVM GICv3（以及后续现代 ARM64 实机）。
3. **非忙等与真 `WFI` 防造假证据**：
   - **静态指令核验**：使用 `llvm-objdump` / `objdump` 对最终冻结内核 `os` 反汇编 `wait_for_interrupt` 符号，确证包含真实 `wfi` 指令且无 `baremetal-test` 轮询退路。
   - **动态重复空闲唤醒**：新增来宾 C 探针 `wfi_probe`（20 轮 × 50 ms `clock_nanosleep` 空闲睡眠，合计 ≥ 1.0 s 纯空闲窗口），记录每轮前后单调时钟增量、内核真实 `TIMER_IRQS` 增量及零超时；同步采集宿主机 QEMU 进程 `/proc/<pid>/stat` CPU 时间（`utime + stime`）对比轮询基线（`spin_loop` 时 1 s 空闲消耗 ~1.0 s 宿主 CPU，真 `WFI` 时应显著低于 0.35 s）。

### 5.2 规范增量

- **SD-161-01（无应用合同改动）**：不修改 `docs/specs/release/linux-app-launch.md` 或任何用户态应用接口合同；本次仅修补 zCore ARM64 内核中断/定时器/WFI 与驱动层，并同步更新 `docs/plans/DEBTS.md#zcore-arm64-153`（满足关闭条件后标记 `closed`）、`docs/design/06-low-power-devices-and-kernel-roadmap.md` 与 `docs/roadmaps/autoos-kernel-ports.md`。

## 6. 测试设计

| 编号 | 测试项 | 平台 / 模式 | 核心观测与判据 |
|---|---|---|---|
| V-01 | 干净补丁重放与 `wfi` 指令静态核验 | 离线构建校验 | `0001`–`0028` + `0029+` 从 `zCore@8de51f4` 干净 `--whitespace=error` 重放；内核反汇编确证 `wait_for_interrupt` 执行 `wfi` |
| V-02 | 改前故障复现对照 | zCore KVM（撤 `spin_loop`、未修前） | 保留改前 `WFI` 停滞日志与超时证据 |
| V-03 | 重复空闲定时唤醒（20×50 ms）与 CPU 占空比 | zCore TCG + zCore KVM（GICv2 & GICv3，各 3 次冷启） | 无任何外部 QMP 刺激；20 轮 `clock_nanosleep(50ms)` 均正常唤醒、单调时间 ≥ 1000 ms、`TIMER_IRQS` 递增、空闲窗口宿主机 QEMU CPU 占用较 `spin_loop` 显著下降（≤ 35%） |
| V-04 | PLAN-153 静态原生对照与反例回归 | zCore TCG + KVM（GICv2 / GICv3） | `hello-ac.elf` 14 字节输出与退出 0 一致，正常关机 |
| V-05 | PLAN-160 完整 RQ 窗套件回归 | Aunix KVM + zCore TCG + 2 轮 × 9 例 / 20 次 KVM 冷启 | 复用 PLAN-160 冻结载荷与核验口径，全部 18 次 KVM 用例端到端 ≤ `10.000 s`，4 次自动 RQHost 监听 ≤ `5000 ms`，跨平台像素一致 |
| V-06 | 离线核验、变异反例与单测 | 离线（每条 ≤ `10.000 s`） | `check.py`、`controls.py`（≥ 10 项针对 WFI/IRQ/CPU 占比/GIC/指令核验的隔离变异反例）与 `tests/test_zcore_arm64_wfi.py` 全部通过 |

## 7. 验收标准

<a id="ac"></a>

| ID | 验收标准 | 覆盖 |
|---|---|---|
| AC-01 | 撤除 `0007` 的 `spin_loop()` 权宜分支，增量补丁 `0029+` 从 `zCore@8de51f4` 干净重放通过，反汇编确证内核空闲路径执行真实 `wfi` 指令；历史 `0001`–`0028` 零改动 | V-01, V-02 |
| AC-02 | 不依赖 `info registers` 或任何外部刺激，在重复空闲定时唤醒测试（20×50 ms）中 TCG 与连续 3 次 KVM 冷启全部通过，真实定时器 IRQ 递增且空闲期宿主机 QEMU CPU 占空比 ≤ 35%（显著低于轮询基线） | V-03 |
| AC-03 | 明确实证 GICv2（`gic-version=2,kernel-irqchip=off`）与内核态 KVM GICv3（`gic-version=3,kernel-irqchip=on`）两条路径的 WFI 唤醒与启动结果（按 `DEBTS.md#zcore-arm64-153` 口径验证 GICv2 原路径并交付 GICv3 驱动） | V-03, V-04 |
| AC-04 | 在真 `WFI` 内核上完整通过 PLAN-160 23 次冷启回归（Aunix + TCG + KVM 2×9 例），全部 KVM 用例端到端 ≤ `10.000 s`，4 次自动 RQHost 监听 ≤ `5000 ms`，跨平台像素一致 | V-05 |
| AC-05 | 离线核验器、≥ 10 项隔离变异反例与离线单测全部通过且每条命令严格 ≤ `10.000 s`；零隐式编译 | V-06 |
| AC-06 | 独立只读终审 PASS，合入归档、清理 `.wt/os-161`、主检出复算通过，关闭 `DEBTS.md#zcore-arm64-153` 并推送 `origin/main` | 全部 |

## 8. 执行步骤

- [x] T-01 创建隔离工作树 `.wt/os-161/auto-os`（`plan-161-dev`）与私有产物根 `P161`，在 `P161/src` 准备干净 `zCore` 克隆并复现撤除 `spin_loop()` 后的原 `WFI` 停滞（留存改前证据及 `spin_loop` 宿主 CPU 占空比基线）。
- [x] T-02 通过对照实验定位 `WFI` 停滞的精确根因（`CNTP` IRQ 30 vs `CNTV` IRQ 27、`DAIF`+`ISB`、spurious EOI、userspace GICv2 vs in-kernel GICv3），形成最小增量补丁 `0029+`（含 `drivers/src/irq/gic_v3.rs` 自动探测 GICv2/GICv3）。
- [x] T-03 实现来宾 `wfi_probe.c`（20×50 ms 重复空闲定时唤醒）及 `experiments/zcore/arm64/wfi/{profile161.py, prepare.py, kernel.py, run.py}`，在 TCG 与 KVM（GICv2 & GICv3）实测真 `WFI` 唤醒与低 CPU 占空比。
- [x] T-04 在真 `WFI` 冻结内核上验证 PLAN-153 静态原生回归与 PLAN-160 完整 23 冷启 RQ 窗套件回归（全部 KVM 例 ≤ `10.000 s`、自动监听 ≤ `5000 ms`）。
- [x] T-05 实现离线核验器 `check.py`、≥ 10 项隔离变异反例 `controls.py` 与离线单测 `tests/test_zcore_arm64_wfi.py`（每条 ≤ `10.000 s`）。
- [x] T-06 干净重放全部补丁，在记录宿主机门控快照后运行正式验收批次（WFI 矩阵 + PLAN-160 全量回归 + 离线复算 + 反例 + 单测）。
- [x] T-07 编写 `experiments/zcore/arm64/wfi/README.md`、`patches/README.md`、`docs/reports/plan-161.md`，更新设计 06、路线图与 `DEBTS.md#zcore-arm64-153`（预备关闭说明），提交至 `plan-161-dev` 转 `execution_done`。
- [x] T-08 派发独立只读复审子代理审计冻结提交并在新目录独立复测 WFI 矩阵、RQ 回归与反例。
- [x] T-09 终审 PASS 后合入 `main`、正式关闭 `DEBTS.md#zcore-arm64-153`、归档 `PLAN-161`、清理 `.wt/os-161`、主检出复算并推送 `origin/main`。

## 9. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2026-12-31 | new | PLAN-161 | 1 | pass | work（依据用户 2026-12-31「按照路线先推进轨道 1 的立项和实施」授权，立即创建 `.wt/os-161` 启动 T-01 根因复现与修复） |
| 2026-12-31 | review | PLAN-161 | 1 | pass | merge（[第一轮独立终审](../../reviews/plan-161.md#review-01)审计 `1c5ca59` 并在 `review161-01` 独立复跑 28 冷启全过：KVM GICv3 WFI 占空比 `1.96%–4.90%`、RQ 18 例 `1.047–4.854 s`、`check.py` `1.621 s`、`controls.py` 12/12 `2.519 s`） |
| 2026-12-31 | merge | PLAN-161 | 1 | pass | done（已合入 `main`、关闭 [DEBTS.md#zcore-arm64-153](../DEBTS.md#zcore-arm64-153)、归档清理 `.wt/os-161`、主检出复算通过并推送 `origin/main`） |

## 10. 待澄清事项与计时口径

- **无阻塞待澄清项**：沿用用户 2026-12-31 已批准的统一计时预算——全部普通离线单测、复算器与变异反例 ≤ `10.000 s`；QMP ≤ `10 s`、Aunix KVM ≤ `180 s`、zCore TCG ≤ `60 s`、清理 ≤ `5 s`；PLAN-160 RQ 窗回归每例 KVM 端到端 ≤ `10.000 s`、自动 RQHost 监听 ≤ `5.000 s`；WFI 20×50 ms 专项冷启 KVM ≤ `10.000 s`。
