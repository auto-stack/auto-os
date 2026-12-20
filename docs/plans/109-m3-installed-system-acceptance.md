---
plan_id: PLAN-109
status: drafting
feature_name: "M3 J02 · 空盘安装、系统更新与恢复验收"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-20
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 0
total_steps: 6
---

# PLAN-109 · M3 J02 · 空盘安装、系统更新与恢复验收

## 0. 变更摘要

**Windows 主办。** 以 D06 冻结版从空盘安装到业务恢复全程复验。与 1418 并行，向 1419 回交同版系统结论。

## 1. 目标

普通用户拔掉安装介质后能登录、使用首发应用、变更软件、升级和回到旧代，数据仍可用。

## 2. 架构方案

本文件为 AutoOS 持有的跨仓联合计划。Windows 发行负责人主写 auto-os-distro，AutoOS 负责应用清单与验收交接，不在 Spark 修改发行配置。开工先核发行仓主线、锁和 OS-100 所用 `6151fbd` 的祖先关系及实质差异，未核实前不复用旧包。

## 3. 技术栈

VMware UEFI、NixOS、COSMIC、输入法、RQHost、安装与系统代管理。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-6) · [状态与执行顺序](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../specs/release/m35-desktop-adoption.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[M3 安装验收约定](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-6) 沿用 D01、D02 的 I01～05、U01、R01～03、F01～02 原始定义。OS-102 的现场材料可按冻结身份复核，不能跳过安装生命周期。

**前置和交接。** 硬前置 [OS-108 · D06](../../../auto-os/docs/plans/108-m3-release-candidate-freeze.md) 冻结。和 [1418](../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 并行，二者均交 [1419](../../../auto-lang/docs/plans/1419-m3-joint-milestone-signoff.md)。缺任何必测结论均不联签。

## 5. 详细设计

1. 从专用空盘、UEFI 引导和实际介质摘要开始。核安装目标，断开 ISO、重启、锁屏解锁及输入法。保留救援和恢复路径。
2. 以普通账户执行 C02～07 原检查、D05 的安装更新卸载、文件关联和两条跨应用流程。建测试用户数据基线，跨重启比对真实内容与权限。
3. 执行发行合同规定的更新、两类回退、故障恢复和再进新代。故障只在隔离副本注入，区分系统代与用户 profile。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m35-desktop-adoption.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

以 D06 提供的 D01/D02 原命令和镜像输入为准，在目标机核 `findmnt /`、`readlink -f /run/current-system`、`bootctl status`、`nix profile list`，按各产品的安装入口验证。逐检查保留身份、过程、结果、失败恢复和证据来源。

- **V-01**　固定 ISO、虚拟磁盘、锁与代际。拒绝错介质、非空或归属不明的盘，不对实际用户设备操作。
- **V-02**　按 I01～I05 完成安装、断介质启动、登录和实际业务。复验 AV 开发配置、纯 A2R 用户配置及两种窗口；核预装项只读。
- **V-03**　按 U01、R01～03、F01～02 核更新、启动项回退、系统恢复和失败保护。对比 Notes、设置、文件及非预装用户软件状态。
- **V-04**　逐项核查 11 个安装与恢复键及所有产品业务键，复算身份。混入旧版结果或缺重启回读时不能交通过。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 从空盘到同版安装业务有完整过程证据。
- AC-03 · work · V-03、04 规定的升级、回退、失败恢复和数据回读完成，交 J03 的候选一致。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-109/auto-os`，分支 `codex/os-109`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-109/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [ ] T-01 · work · 核 §4 前置，核介质、测试盘和验收键。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，执行安装、登录及业务。 V-02，AC-02。
- [ ] T-03 · work · 接 T-02，执行更新、故障和回退重验。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03 和 §4 现场条件，复核键全集并交 1419。 V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-109.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-109.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

## 10. 待澄清事项

由发行负责人在执行前确认隔离虚拟机、空白盘与可恢复快照。没有正式 D06 输入或现场登录时不得签收。
