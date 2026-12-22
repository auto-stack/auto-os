---
plan_id: PLAN-109
status: drafting
feature_name: "M3 J02 · 空盘安装、系统更新与恢复验收"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-22
plan_revision: 2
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

**前置和交接。** 硬前置 [OS-108 · D06](../../../auto-os/docs/plans/archive/108-m3-release-candidate-freeze.md) 冻结。和 [1418](../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 并行，二者均交 [1419](../../../auto-lang/docs/plans/1419-m3-joint-milestone-signoff.md)。缺任何必测结论均不联签。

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

### 集中验收交接

T-02 在 D06 冻结介质上空盘安装重放，T-03 按更新、两类回退和失败恢复复核，T-04 同时核 11 个 I/U/R/F 键与各应用业务键。复核 OS-107 两款八格，Counter 的 B07-A 安装正例和 Notes 的 C03-A 均需同版。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| D05-A | [Man-007 · D05](../../../auto-man/docs/plans/archived/007-install-app-and-featurepack.md) | V-04/05/07/08 在无源码和 SDK 的 COSMIC 普通账户验 Nix 包、菜单与命令同入口、热键不变、真实用户 profile 安装更新卸载、预装只读、同一任务、崩溃重登、重试和旧代数据保护。 |
| C03-A | [Notes-010 · C03](../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md) | UI-261 核输入与文件服务，OS-106 装 Notes 并核服务、数据根和库。OS-107 核四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复，连同 Counter 交八格。OS-109 核同版回归。 |
| C04-A | [Explorer-009 · C04](../../../auto-explorer/docs/plans/archive/009-m3-explorer-a2r-file-flows.md) | Explorer 菜单、文件关联、中文目录、205 项逐个比对、冲突取消、权限与链接保护、受控下载与缺服务、重开和指定目录移交。 |
| C05-A | [Term-031 · C05](../../../auto-term/docs/plans/archived/031-m3-terminal-installed-shell.md) | Launcher → Explorer → AutoTerm 经真实关联传中文和空格目录，核 pwd、stty、写入 proof.txt 及 Explorer 读回，核中断、退出 37、缺库、重开和进程回收。 |
| C06-A | [Launcher-005 · C06](../../../auto-launcher/docs/plans/archive/005-m3-launcher-activation-and-refresh.md) | 安装目录增删刷新、启动与二次聚焦、空目录与冲突 ID、迟到回执、拒绝不入历史、双用户重登和卸载失效。与 C05-A 共享联动场景并分列判据。 |
| C07-A | [Config-018 · C07](../../../auto-os-config/docs/plans/archive/018-m3-settings-persistence-and-pty.md) | 真实配置服务、双根和多 Store 隔离、备份与主写故障、断服、系统生效与重启持久化，验终端尺寸、缺库、关闭和重建。 |
| B08-A | [Term-030 · B08](../../../auto-term/docs/plans/archived/030-m3-shared-linux-pty.md) | 同版 x86-64 libautoterm_core.so 核加载路径、哈希与 22 个导出，跑 linux_pty、pty_lifecycle、autoterm-engine-ffi-tests，AutoTerm 与 Config 实开 PTY、交互、断连、缺库拒绝、回收，父进程核 exit 37。 |
| B09-A | [UI-286 · B09](../../../auto-ui/docs/plans/archive/286-m3-graphics-media-devices.md) | UI-261 核 COSMIC 两档缩放下的真实指针命中与焦点，OS-102 核 Wayland 独立窗及 RQ 的设备与软件回退标识、缩放输入、视频和音频设备、libmpv 实际装载、暂停恢复与退出。缺设备须列明。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 从空盘到同版安装业务有完整过程证据。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 规定的升级、回退、失败恢复和数据回读完成，交 J03 的候选一致。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-109/auto-os`，分支 `codex/os-109`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-109/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [ ] T-01 · work · 核 §4 前置，核介质、测试盘和验收键。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，执行安装、登录及业务。 V-02，AC-02。同步核本案集中验收交接项。
- [ ] T-03 · work · 接 T-02，执行更新、故障和回退重验。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03 和 §4 现场条件，复核键全集并交 1419。 V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-109.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-109.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-109 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `87454d61b07e8919882f45d324f21799f96dc90ea72d8af29784ba9ce60fb72c`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 D05-A、C03-A、C04-A、C05-A、C06-A、C07-A、B08-A、B09-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

**2026-12-22 · [排期同步](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md)**　Win 接 OS-108 正式冻结清单后与 1418 并行，双方向 1419 交同版结果。OS-106、107 已归档。非首发 89 行在 M8 完成后处理。保留 x86-64 安装、平台与回退门槛，ARM64 来宾单交 OS-111。 本次未执行，既有验收要求与进度不变。

## 10. 待澄清事项

由发行负责人在执行前确认隔离虚拟机、空白盘与可恢复快照。没有正式 D06 输入或现场登录时不得签收。
