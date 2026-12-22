---
plan_id: PLAN-108
status: drafting
feature_name: "M3 D06 · 首发应用与两代发行候选冻结"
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

# PLAN-108 · M3 D06 · 首发应用与两代发行候选冻结

## 0. 变更摘要

**Windows 主办。** 冻结可重建的首代发行候选，给 J01 语言和 J02 安装签收提供同一份输入。

## 1. 目标

从候选标识能逐项定位 ISO、系统代、仓库版本、依赖锁、包和服务，能从旧代恢复。

## 2. 架构方案

本文件为 AutoOS 持有的跨仓联合计划。Windows 发行负责人主写 auto-os-distro，AutoOS 负责应用清单与验收交接，不在 Spark 修改发行配置。开工先核发行仓主线、锁和 OS-100 所用 `6151fbd` 的祖先关系及实质差异，未核实前不复用旧包。

## 3. 技术栈

Git、NixOS、离线包索引、ELF、SHA-256、启动和恢复项。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-5) · [状态与执行顺序](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../specs/release/m3-release-app-scope.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-098](archive/098-m3-release-scope-freeze.md) 固定五款首发，Counter 是平台样本。C08～10 只在采用决定同步到 C01 及候选后进入分母。S5b 的其他产品不自动进入 D06。

**前置和交接。** 接 D02、D03、[OS-106 · D04](../../../auto-os/docs/plans/archive/106-m3-first-integrated-image.md)、[D05](../../../auto-man/docs/plans/archived/007-install-app-and-featurepack.md)、B06～09、A09 的采用版本及 C02 安装机八格、C03～07 和 D05 的 Spark 交付。先验候选的安装业务，齐备后冻结。交 [J01](../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 和 [OS-109 · J02](../../../auto-os/docs/plans/109-m3-installed-system-acceptance.md) 并行。

## 5. 详细设计

1. 逐仓记录真实提交、锁、宿主、目标、工具、包 ID、运行时、服务、安装位置、菜单、关联、旧代和回退输入。核 `apps.manifest`、`git ls-tree` 与包内来源。
2. 对 Nix 包装前后做独立摘要和装载检查，列保留的 COSMIC 软件及替代方案。实际发行以包装后安装字节为准。
3. 冻结后任何输入变化都须列影响集。仅等价输入可复用；更换包、工具链、库、ABI、服务或配置要重冻并通知 J01 与 J02，旧结果不覆盖新版本。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m3-release-app-scope.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

运行 `git ls-tree HEAD apps/`，按 `scripts/m35_release_candidate.py --help` 和 [OS-100](archive/100-m35-aunix-desktop-release-adoption.md) 的实际发行流程复核包记录。在专树运行 `python3 -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py`，在 Aunix 以 `nix flake metadata --offline`、`sha256sum` 和 `readelf -h` 核独立输入。

- **V-01**　比对 C01 清单与实际应用、宿主、安装项和两代输入，人工复核任何范围变化。
- **V-02**　从干净源复建并核选中产物、依赖、清单、启动与用户数据路径，独立核对两代身份。
- **V-03**　在隔离副本换一份旧包、漏一个服务、错架构、改锁或缺回退项，均须阻止冻结且原候选可用。
- **V-04**　向 J01 和 J02 交同一候选及哈希集合，双方独立比对。故意混用两代报告必须拒绝。

### 集中验收交接

T-01 预审来源，T-02 在 D04 基础上装配待冻结候选，先验证下列安装业务，T-03 验失败、恢复与缺件，T-04 通过后再冻结。不得以尚未冻结为由等待本案终态。核 OS-107 八格和 UI-261 输入差额。Nix 自动验证只用准备好的闭包，禁止隐式构建、下载。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| D05-A | [Man-007 · D05](../../../auto-man/docs/plans/archived/007-install-app-and-featurepack.md) | V-04/05/07/08 在无源码和 SDK 的 COSMIC 普通账户验 Nix 包、菜单与命令同入口、热键不变、真实用户 profile 安装更新卸载、预装只读、同一任务、崩溃重登、重试和旧代数据保护。 |
| C04-A | [Explorer-009 · C04](../../../auto-explorer/docs/plans/archive/009-m3-explorer-a2r-file-flows.md) | Explorer 菜单、文件关联、中文目录、205 项逐个比对、冲突取消、权限与链接保护、受控下载与缺服务、重开和指定目录移交。 |
| C05-A | [Term-031 · C05](../../../auto-term/docs/plans/archived/031-m3-terminal-installed-shell.md) | Launcher → Explorer → AutoTerm 经真实关联传中文和空格目录，核 pwd、stty、写入 proof.txt 及 Explorer 读回，核中断、退出 37、缺库、重开和进程回收。 |
| C06-A | [Launcher-005 · C06](../../../auto-launcher/docs/plans/archive/005-m3-launcher-activation-and-refresh.md) | 安装目录增删刷新、启动与二次聚焦、空目录与冲突 ID、迟到回执、拒绝不入历史、双用户重登和卸载失效。与 C05-A 共享联动场景并分列判据。 |
| C07-A | [Config-018 · C07](../../../auto-os-config/docs/plans/archive/018-m3-settings-persistence-and-pty.md) | 真实配置服务、双根和多 Store 隔离、备份与主写故障、断服、系统生效与重启持久化，验终端尺寸、缺库、关闭和重建。 |
| B08-A | [Term-030 · B08](../../../auto-term/docs/plans/archived/030-m3-shared-linux-pty.md) | 同版 x86-64 libautoterm_core.so 核加载路径、哈希与 22 个导出，跑 linux_pty、pty_lifecycle、autoterm-engine-ffi-tests，AutoTerm 与 Config 实开 PTY、交互、断连、缺库拒绝、回收，父进程核 exit 37。 |
| B09-A | [UI-286 · B09](../../../auto-ui/docs/plans/archive/286-m3-graphics-media-devices.md) | UI-261 核 COSMIC 两档缩放下的真实指针命中与焦点，OS-102 核 Wayland 独立窗及 RQ 的设备与软件回退标识、缩放输入、视频和音频设备、libmpv 实际装载、暂停恢复与退出。缺设备须列明。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 候选逐项可重建、可追踪，旧代恢复输入齐备。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 错件不能进入已冻清单，两条签收线接收完全相同的身份。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-108/auto-os`，分支 `codex/os-108`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-108/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [ ] T-01 · work · 核 §4 前置，核入选范围和依赖。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，核两代构建与包装后身份。 V-02，AC-02。同步核本案集中验收交接项。
- [ ] T-03 · work · 接 T-02，执行缺件、变更与旧代恢复反控。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03 和 §4 现场条件，冻结并分别交 J01、J02。 V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-108.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-108.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-108 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `c2b3d11f8a7b03b68b46a844283b06d2ec98528b8cc37283c183588ab9494df5`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 D05-A、C04-A、C05-A、C06-A、C07-A、B08-A、B09-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

**2026-12-22 · [排期同步](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md)**　Win 先核 UI-261 归档提交（OS-102 记 7/7，责任仓仍显示 4/7）和已归档 OS-106 的发行仓输入（655f416 的远端映射待核）。OS-107 已归档。仅冻结 C01 五款，非首发 89 行在 M8 完成后处理。采用 Spark 新版本时重核受影响的 C03～07，不等待 ARM64 来宾。冻结后交 1418 和 OS-109 并行。 本次未执行，既有验收要求与进度不变。

## 10. 待澄清事项

由发行与 C01 负责人核定选配清单、两代起止版本、候选命名与未关闭问题。未完成冻结前不发布或改默认入口。
