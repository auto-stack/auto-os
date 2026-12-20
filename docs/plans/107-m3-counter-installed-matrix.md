---
plan_id: PLAN-107
status: drafting
feature_name: "M3 C02 · Counter 与 Notes 安装机八格"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-21
plan_revision: 2
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/desktop]
current_step: 0
total_steps: 6
---

# PLAN-107 · M3 C02 · Counter 与 Notes 安装机八格

## 0. 变更摘要

**Windows 主办。** 先用 Counter 校准四条入口，再复验 Notes 四格，先排除共用宿主、菜单和包的错误。

## 1. 目标

同一套交互在 AV 开发、A2R 安装各自的独立窗和 RQ 下完成。两款共八格逐格核事件与回收。

## 2. 架构方案

从 [UI-277](../../../auto-ui/docs/guides/spark-counter-matrix.md) 迁移用例和预期。用 OS 的 `host/desktop/src/ace_host.rs` 与 `private_rqhost.rs` 追踪实际窗口所有者。

## 3. 技术栈

COSMIC、Wayland、ui-desktop、RQHost、AV、ELF。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-3) · [状态与执行顺序](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../specs/release/linux-app-launch.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-099](archive/099-m3-linux-launch-and-package-consumption.md) 已验证基础包消费，OS-100 交 H3，UI-277 交 X11。以上均未覆盖本次安装机八格。

**前置和交接。** 接 Man-009 的入口与 Notes-010 的数据和服务合同。OS-106 提供安装机后实跑，中文和文件服务采用 UI-261 的现场基线。交 OS-108 后续联验。

## 5. 详细设计

1. 固定 `002-counter` 的源码、实际安装 ID、构建记录、包内二进制和菜单命令。核安装目录只读且桌面启动未触发编译。
2. AV 在单独开发配置运行。双实例分别计数，切焦点并尝试键盘激活，插入一次宿主丢失。
3. 按同样手势重开，核窗口计数、旧消息隔离、进程树和端点归零。

### 规范增量

SD-01 · 沿用 `docs/specs/release/linux-app-launch.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

按[W3 八格及判据](../../../auto-lang/docs/design/strategy/v06-m3-wave3.md#acceptance)执行。Notes 使用 015-notes，核显式覆盖与 XDG 默认目录、真实存储进程和资源服务。中文预编辑取消或切窗不串字，拒写及过期 revision 不覆盖旧值，重试后核搜索、草稿、附件哈希与端口清退。

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

在 Counter 项目运行 `auto run -r av` 和 `auto run -r av --av-window rq`，再以安装清单中真实 ID 运行 `ui-desktop --launch-installed <id> --render-mode independent` 与 `--render-mode rq`。对照菜单实启和 `readelf -h`、`sha256sum`。

- **V-01**　确认实际安装 ID、二进制与后端，故意换错摘要的隔离副本应被拒绝。
- **V-02**　Counter 四格由键鼠使状态从 0 到 1。双实例分别达到 2、1，缩放与切焦点不得串写。
- **V-03**　终止本案专属 RQHost 后错误可诊断，重启不重放旧事件。退出不残留子进程或端点。
- **V-04**　重启系统后以普通用户从菜单启动同版包。AV 改动后重跑与固定 A2R 的结果可区分。

### 集中验收交接

T-02 核 Counter 与 Notes 的入口和键鼠，T-03 核隔离、故障、拒写与附件，T-04 重启回读。交 OS-108 两款各四格共八格，逐格标明实例、进程、数据和端点。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| B07-A | [Man-009 · B07](../../../auto-man/docs/plans/009-m3-public-av-a2r-rq.md) | P-02/P-03 的 x86-64 正路径。OS-102 先按 H3 最小包核 AV 工程与 A2R 安装包各两窗。OS-106 核包、菜单与发行记录，OS-107 在安装机复测 Counter 计数、双实例、断连和重开。 |
| C03-A | [Notes-010 · C03](../../../auto-notes/docs/plans/010-m3-notes-installed-recovery.md) | UI-261 核输入与文件服务，OS-106 装 Notes 并核服务、数据根和库。OS-107 核四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复，连同 Counter 交八格。OS-109 核同版回归。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 和 §6 交接表两款八格实跑，Counter 计数及 Notes 正文、搜索与附件读回正确。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 重连、重开和失效入口的结果可复核。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-107/auto-os`，分支 `codex/os-107`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-107/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [ ] T-01 · work · 核 §4 前置，建立已安装清单和样本对应表。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，校准公开入口和键鼠路径。 V-02，AC-02。同步核本案集中验收交接项。
- [ ] T-03 · work · 接 T-02，逐格复核双实例与故障恢复。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03，完成两款重启回读、交接八格与全部负控。V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-107.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-107.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-107 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `24945895be68705a91a820100fe8095fe021e17c8c7fce1e2fc5f153e9f30d8b`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 B07-A、C03-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

## 10. 待澄清事项

若安装 ID 与示例目录名不同，由 OS 负责人按实际清单确定，不能临时修改包名凑齐四格。
