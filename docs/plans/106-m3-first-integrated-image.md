---
plan_id: PLAN-106
status: executing
feature_name: "M3 D04 · 首份 Counter 与 Notes 集成镜像"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-21
plan_revision: 2
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 1
total_steps: 6
---

# PLAN-106 · M3 D04 · 首份 Counter 与 Notes 集成镜像

## 0. 变更摘要

**Windows 主办。** 将 Counter 和真实 Notes、公开桌面入口、宿主与所需服务装入首份集成镜像，向 C02 交两款应用的干净安装机。

## 1. 目标

在专用 UEFI 空白测试盘安装后，移除介质并用普通用户启动两款预编译包。保留开发配置与无编译工具的用户配置。

## 2. 架构方案

本文件为 AutoOS 持有的跨仓联合计划。Windows 发行负责人主写 auto-os-distro，AutoOS 负责应用清单与验收交接，不在 Spark 修改发行配置。开工先核发行仓主线、锁和 OS-100 所用 `6151fbd` 的祖先关系及实质差异，未核实前不复用旧包。

## 3. 技术栈

NixOS、flake、VMware UEFI、COSMIC、Wayland、ELF。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-3) · [状态与执行顺序](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../specs/release/m35-desktop-adoption.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-100](archive/100-m35-aunix-desktop-release-adoption.md) 已交 H1～H3 非图形包装与回退，[OS-102](102-m35-aunix-wayland-acceptance.md) 负责 H4。D01、B05 已验基础，H3 无法替代安装与真实菜单。

**前置和交接。** 先检查发行原料与 [MAN-009 · B07](../../../auto-man/docs/plans/009-m3-public-av-a2r-rq.md) 的公开入口。[NOTES-010 · C03](../../../auto-notes/docs/plans/010-m3-notes-installed-recovery.md) 先交 Notes 候选与服务要求，Counter 来自 UI-277。采用 Spark 桌面包前核 OS-102 H4，交 [OS-107 · C02](../../../auto-os/docs/plans/107-m3-counter-installed-matrix.md) 用于两款应用实测，无需等待安装机验收结果。

## 5. 详细设计

1. 按独立清单核 `flake.nix`、`flake.lock`、`modules/software-baseline.nix`、`software/catalog.nix`、运行库、字体、输入法、RQHost、应用、服务和桌面项。保留 Windows 制备回退。
2. 生成离线包装与真实 ISO，核包装前后 ELF 和外部索引。包目录只读，普通用户数据目录可写，服务按实际配置装配，禁止首次启动现编或访问开发树。
3. 只在登记的专用测试虚拟机和确认空白的测试盘执行安装。保留原机、旧镜像、断介质启动与恢复入口，普通用户核菜单和错误路径。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m35-desktop-adoption.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

在 OS 专树执行 `python3 -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py` 并复用 `scripts/check_m35_h3_matrix.py` 的已验参数。在目标发行检出按锁执行 `nix flake show --offline`，从本次输出确认 ISO 与安装属性后按发行仓 D01 手册构建。用 `sha256sum`、`readelf -h` 和 `findmnt /` 核身份。

- **V-01**　验包清单与实际 ELF、服务一致，旧件、空壳及错架构拒绝。
- **V-02**　ISO 启动、空盘安装、断开 ISO 后启动、普通账户登录，菜单及命令行均选中本机只读包。
- **V-03**　缺服务或坏包用隔离副本验证拒绝和恢复，确认没有回退源码启动或修改有效版本。
- **V-04**　把 ISO、安装代、启动项、工具链、应用及配置的实际身份与 H4 交 OS-107。验证两款应用可在同一代重开。

### 集中验收交接

T-02 采用阶段件并核 Counter 包、releases/counter.release.json、Notes 的 NOTES_DATA_DIR、XDG 数据库、资源进程、动态库及版本。T-03 空盘安装，T-04 交 OS-107 两款同版输入。使用 Spark 桌面包须先核 H4，不等 C03 的安装结果。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| B07-A | [Man-009 · B07](../../../auto-man/docs/plans/009-m3-public-av-a2r-rq.md) | P-02/P-03 的 x86-64 正路径。OS-102 先按 H3 最小包核 AV 工程与 A2R 安装包各两窗。OS-106 核包、菜单与发行记录，OS-107 在安装机复测 Counter 计数、双实例、断连和重开。 |
| C03-A | [Notes-010 · C03](../../../auto-notes/docs/plans/010-m3-notes-installed-recovery.md) | UI-261 核输入与文件服务，OS-106 装 Notes 并核服务、数据根和库。OS-107 核四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复，连同 Counter 交八格。OS-109 核同版回归。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 两款应用和必要服务可从正式入口启动。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 错误不破坏旧代，安装机可供后续独立复验。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-106/auto-os`，分支 `codex/os-106`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-106/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [x] T-01 · work · 核 §4 前置，对齐 H3、H4 与两款输入。 V-01，AC-01。
- [ ] T-02 · work · 接 T-01，组装并核对发行配置与镜像。 V-02，AC-02。同步核本案集中验收交接项。
- [ ] T-03 · work · 接 T-02，执行测试盘安装、坏件拒绝与恢复。 V-02、03，AC-02、03。
- [ ] T-04 · work · 接 T-03 和 §4 现场条件，交安装标识、两种配置及菜单回执。 V-04，AC-03。
- [ ] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-106.md`。AC-04。
- [ ] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-106.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-106 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `c2af5d7019eb903e33f9c2d1230534907be15fb7144c814c961fbb0b0b1bfd5c`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 B07-A、C03-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

### 2026-12-21 · stage: work · PLAN-106 r2 · T-01 · Windows 前置与两款输入核对

- **专树与材料**　`D:/autostack/.wt/os-106/auto-os`（`codex/os-106`，基面 auto-os `389104ba6cef7662556ac4c96cc6bcb69bc5d337`）、`D:/autostack/.wt/os-106/auto-os-distro`（`codex/os-106-distro`，基面 auto-os-distro `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`）。材料根 `D:/autostack/plan-artifacts/plan-106/`，按 `auto-os/`、`auto-os-distro/`、`auto-ui/` 分仓和轮次。主检出仅作计划簿记。
- **主仓与锁**　auto-os-distro main `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee` 是 OS-100 `6151fbd72a5c5162f44d02f5760a7b2a1819c9f6` 的严格祖先（3 提交、7 文件、274 增 0 删：仅 `software/m35-desktop.nix`、`software/install-m35.py`、`scripts/check-m35.py`、`scripts/test-m35.py`、`flake.nix` 两个测试属性、`docs/plans/OS-100.md`、README 一行；未改默认配置/ISO/profile）。故主线在 OS-100 分支之后仅多该测试接线的反向差异，可复用 H2/H3 已核文件。`flake.lock` SHA-256 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`（v7、nixpkgs 26.05.12297.cd4ea8d57de1）与 [OS-100 H1](archive/100-m35-aunix-desktop-release-adoption.md) 一致；`flake.nix` 当前 SHA-256 `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317`。
- **H3/H4 输入**　H2 `os100-h2-r01.tar.zst` `319694224` B、SHA-256 `1af730990aa1ceeeabdd3047d78d3e2a2d7ae470eefa95b989fd57fda151ee5b`；H3 回执 `h3/h3.json` SHA-256 `f72ab585354ab61681f19af8dfe85e9fc4a9ae2942359769db8c728ffe153eac`（A OUT `b487nqvr7j6yw93rq5iwxky8ahwlp3lx-aunix-m35-desktop-A`、B `k5hl418nf8qcgm5nigfv7rykhvii48v1-aunix-m35-desktop-B`，各 30 路径）；OS-102 H4 正式收据[Aunix x86-64](../../../plan-artifacts/plan-102/auto-os/r08/h4-receipt.json) SHA-256 `d3c11c2efb8fe5513d9b2aa67dce133cc761aeb2462df45f2c01d80446e4ba3b`（`signed_h4_minimal_pair`，禁止复用其现场结论代替 D04 安装态）。本机 `python3 -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py`：7/7 通过、2 项 InstalledInputs 因未设 H2 环境跳过；完整实包复验在来宾进行。
- **Counter 输入**　[UI-277](../../../auto-ui/docs/plans/archive/277-m35-spark-counter-four-modes.md) 阶段件与 B07 输入即 H2/H3 代 A：source `c1f155e256dc26a52322994d558421a71bf7d73378aaad137aeaf8d7b1780470`、ELF `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f`、release `8feb40e226c770caa8751d8eee86f79928c483d7eeee4bd6afa29c3e99029ff7`、manifest `f7fcf899ea90826b71a95adc0e2ba76bb185c5743a03763dfe6f0d07c5d2a184`；`ui-desktop` `6aa42b62046e9811f51ef1c997d39e9075f998b6e63e6fe01dcf04bb7bfad7b5`。H2/H3 同一 `ui-desktop` 已验证 `--launch-installed` 对 `notes|015-notes` 注入 `NOTES_DATA_DIR=$XDG_DATA_HOME/autoos/notes`，数据根/库与 [Notes-010](../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md) 合同一致。
- **Notes 输入**　采用 Notes-010 已归档候选：`auto-notes` `380ee2567b08c214a8f1ab25700442587fae67c9`（`src` 树 `afcf38d5ba12cb66ff76d4efc0b9b97ce2eac6e2`，比 H2 旧 Notes source `4bbb821…` 含 sidebar/fp_editor 两项修复）；`workitemsfp` 同级 `auto-todo` `6333ada05566ac695027a28d76051090da1025e6`。Windows 交叉制备 `autonix-notes` x86-64：`auto-ui` 固定 `ac3c05360866e6d8ab20044afc0f137890d9c9e5`，宿主机具 `emit-aunix-a2r-app.exe` 由本提交构建，产物落 `D:/autostack/plan-artifacts/plan-106/auto-ui/r01/`，与 H2 A 的 Counter、宿主和工具共同封入 D04 离线包；采用前核 source/ELF/manifest/release 与动态库。
- **产物**　D04 离线包与 ISO 身份、坏件/恢复与安装态结果在 T-02～T-04 追加。本轮未改动系统默认配置或依赖锁，未建链接。

## 10. 待澄清事项

由发行负责人确认目标盘、现行构建属性和 H4。无可识别的专用空盘或可恢复基线时只做只读核对。
