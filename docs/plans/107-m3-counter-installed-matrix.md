---
plan_id: PLAN-107
status: drafting
feature_name: "M3 C02 · Counter 公开入口与安装态四格"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-20
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/desktop]
current_step: 0
total_steps: 6
---

# PLAN-107 · M3 C02 · Counter 公开入口与安装态四格

## 0. 变更摘要

**Windows 主办。** 以最小 Counter 对齐正式安装机四条入口，先排除共用宿主、菜单和包的错误。

## 1. 目标

同一套交互在 AV 开发、A2R 安装各自的独立窗和 RQ 下完成。四格有独立事件与回收证据。

## 2. 架构方案

从 [UI-277](../../../auto-ui/docs/guides/spark-counter-matrix.md) 迁移用例和预期。用 OS 的 `host/desktop/src/ace_host.rs` 与 `private_rqhost.rs` 追踪实际窗口所有者。

## 3. 技术栈

COSMIC、Wayland、ui-desktop、RQHost、AV、ELF。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-3) · [状态与执行顺序](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../specs/release/linux-app-launch.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-099](archive/099-m3-linux-launch-and-package-consumption.md) 已验证基础包消费，OS-100 交 H3，UI-277 交 X11。以上均未覆盖本次安装后四格。

**前置和交接。** 先核 [MAN-009 · B07](../../../auto-man/docs/plans/009-m3-public-av-a2r-rq.md) 样本。接 [OS-106 · D04](../../../auto-os/docs/plans/106-m3-first-integrated-image.md) 的实际安装机后跑完整矩阵，向 [NOTES-010 · C03](../../../auto-notes/docs/plans/010-m3-notes-installed-recovery.md) 和 W4 应用交公共入口、端点及恢复基线。

## 5. 详细设计

1. 固定 `002-counter` 的源码、实际安装 ID、构建记录、包内二进制和菜单命令。核安装目录只读且桌面启动未触发编译。
2. AV 在单独开发配置运行。双实例分别计数，切焦点并尝试键盘激活，插入一次宿主丢失。
3. 按同样手势重开，核窗口计数、旧消息隔离、进程树和端点归零。

### 规范增量

SD-01 · 沿用 `docs/specs/release/linux-app-launch.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

在 Counter 项目运行 `auto run -r av` 和 `auto run -r av --av-window rq`，再以安装清单中真实 ID 运行 `ui-desktop --launch-installed <id> --render-mode independent` 与 `--render-mode rq`。对照菜单实启和 `readelf -h`、`sha256sum`。

- **V-01**　确认实际安装 ID、二进制与后端，故意换错摘要的隔离副本应被拒绝。
- **V-02**　四格由键鼠使状态从 0 到 1。双实例分别达到 2、1，缩放与切焦点不得串写。
- **V-03**　终止本案专属 RQHost 后错误可诊断，重启不重放旧事件。退出不残留子进程或端点。
- **V-04**　重启系统后以普通用户从菜单启动同版包。AV 改动后重跑与固定 A2R 的结果可区分。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 四格均实跑并观察到目标实例正确计数。
- AC-03 · work · V-03、04 重连、重开和失效入口的结果可复核。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-107/auto-os`，分支 `codex/os-107`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-107/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [ ] T-01 · work · 核 §4 前置，建立已安装清单和样本对应表。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，校准公开入口和键鼠路径。 V-02，AC-02。
- [ ] T-03 · work · 接 T-02，逐格复核双实例与故障恢复。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03 和 §4 现场条件，用实际安装件复测并交业务仓。 V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-107.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-107.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

## 10. 待澄清事项

若安装 ID 与示例目录名不同，由 OS 负责人按实际清单确定，不能临时修改包名凑齐四格。
