---
plan_id: PLAN-108
status: archived
feature_name: "M3 D06 · 首发应用与两代发行候选冻结"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-22
plan_revision: 2
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 9
total_steps: 9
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

[联合排期](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-5) · [状态与执行顺序](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../../specs/release/m3-release-app-scope.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-098](archive/098-m3-release-scope-freeze.md) 固定五款首发，Counter 是平台样本。C08～10 只在采用决定同步到 C01 及候选后进入分母。S5b 的其他产品不自动进入 D06。

**前置和交接。** 接 D02、D03、[OS-106 · D04](../../../../auto-os/docs/plans/archive/106-m3-first-integrated-image.md)、[D05](../../../../auto-man/docs/plans/archived/007-install-app-and-featurepack.md)、B06～09、A09 的采用版本及 C02 安装机八格、C03～07 和 D05 的 Spark 交付。先验候选的安装业务，齐备后冻结。交 [J01](../../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 和 [OS-109 · J02](../../../../auto-os/docs/plans/109-m3-installed-system-acceptance.md) 并行。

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
| D05-A | [Man-007 · D05](../../../../auto-man/docs/plans/archived/007-install-app-and-featurepack.md) | V-04/05/07/08 在无源码和 SDK 的 COSMIC 普通账户验 Nix 包、菜单与命令同入口、热键不变、真实用户 profile 安装更新卸载、预装只读、同一任务、崩溃重登、重试和旧代数据保护。 |
| C04-A | [Explorer-009 · C04](../../../../auto-explorer/docs/plans/archive/009-m3-explorer-a2r-file-flows.md) | Explorer 菜单、文件关联、中文目录、205 项逐个比对、冲突取消、权限与链接保护、受控下载与缺服务、重开和指定目录移交。 |
| C05-A | [Term-031 · C05](../../../../auto-term/docs/plans/archived/031-m3-terminal-installed-shell.md) | Launcher → Explorer → AutoTerm 经真实关联传中文和空格目录，核 pwd、stty、写入 proof.txt 及 Explorer 读回，核中断、退出 37、缺库、重开和进程回收。 |
| C06-A | [Launcher-005 · C06](../../../../auto-launcher/docs/plans/archive/005-m3-launcher-activation-and-refresh.md) | 安装目录增删刷新、启动与二次聚焦、空目录与冲突 ID、迟到回执、拒绝不入历史、双用户重登和卸载失效。与 C05-A 共享联动场景并分列判据。 |
| C07-A | [Config-018 · C07](../../../../auto-os-config/docs/plans/archive/018-m3-settings-persistence-and-pty.md) | 真实配置服务、双根和多 Store 隔离、备份与主写故障、断服、系统生效与重启持久化，验终端尺寸、缺库、关闭和重建。 |
| B08-A | [Term-030 · B08](../../../../auto-term/docs/plans/archived/030-m3-shared-linux-pty.md) | 同版 x86-64 libautoterm_core.so 核加载路径、哈希与 22 个导出，跑 linux_pty、pty_lifecycle、autoterm-engine-ffi-tests，AutoTerm 与 Config 实开 PTY、交互、断连、缺库拒绝、回收，父进程核 exit 37。 |
| B09-A | [UI-286 · B09](../../../../auto-ui/docs/plans/archive/286-m3-graphics-media-devices.md) | UI-261 核 COSMIC 两档缩放下的真实指针命中与焦点，OS-102 核 Wayland 独立窗及 RQ 的设备与软件回退标识、缩放输入、视频和音频设备、libmpv 实际装载、暂停恢复与退出。缺设备须列明。 |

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

- [x] T-01 · work · 核 §4 前置，核入选范围和依赖。 V-01，AC-01。
- [x] T-02 · work · 接 T-01，核两代构建与包装后身份。 V-02，AC-02。同步核本案集中验收交接项。（2026-12-22：r02 候选装配、首败两项修复、ISO r02 与安装机复验，见 §9）
- [x] T-03 · work · 接 T-02，执行缺件、变更与旧代恢复反控。 V-02、03，AC-02、03。（2026-12-22：冻结门禁 + 7 项隔离反控 + 3 项混用拒绝，见 §9）
- [x] T-04 · work · 接 T-03 和 §4 现场条件，冻结并分别交 J01、J02。 V-04，AC-03。（2026-12-22：冻结记录 `d0096ac`，同一份交 J01/J02，见 §9）
- [x] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-108.md`。AC-04。（2026-12-22：初审 pass with notes；**归档前核对路线图 W4 退出判断后修正为 conditional / blocked**，见 `docs/reviews/plan-108.md`「复审补充」；T-06 不得归档，待用户裁定）
- [x] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-108.md`，更新排期引用，归档和守卫清理。AC-05。

**Phase 2（2026-12-22 用户裁定：不另开新计划，在本计划内补齐路线图 W4 退出判断的两条跨应用流程后重走冻结）**

- [x] T-07 · work · Phase 2 流程 1：Explorer 增加"在终端打开/指定目录移交"，经 `ui-desktop --launch-installed term … -- --cwd <dir>` 在所选目录拉起 AutoTerm（复用 AutoTerm 既有 `--cwd`/`AUTOTERM_CWD` 优先序）；重出 Explorer 包；在安装机用普通用户完成「Launcher → Explorer → 在所选目录打开 AutoTerm → 核对 pwd/文件结果」。V-02，AC-02。
- [x] T-08 · work · Phase 2 流程 2：制备 Aunix x86-64 软件管理入口（auto-man-install-ui 的 `auto-install-ui-host` ELF 与 CLI/包装、桌面菜单同入口、用户状态目录与策略），接入 D06 包与发行件；在安装机普通用户完成「经软件管理安装、更新并卸载未预装的用户范围 Nix 软件，预装项保持只读」，并核 D05-A V-04/05/07/08 中本机可执行项（同一任务、崩溃/重登对账、重试、旧代数据保护、菜单与命令同入口、缺后台/错 schema 拒绝）。V-02，AC-02。
- [x] T-09 · work/review/merge · Phase 2 收口：重打包 D06（r03）、更新发行仓提交与冻结记录、重建 ISO（r03）、重装安装机、复验身份/12+格/六款/两条流程、重走冻结门禁与反控、独立复审、合并、报告、归档与守卫清理。V-02～04，AC-02～05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-108 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `c2b3d11f8a7b03b68b46a844283b06d2ec98528b8cc37283c183588ab9494df5`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 D05-A、C04-A、C05-A、C06-A、C07-A、B08-A、B09-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

**2026-12-22 · [排期同步](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md)**　Win 先核 UI-261 归档提交（OS-102 记 7/7，责任仓仍显示 4/7）和已归档 OS-106 的发行仓输入（655f416 的远端映射待核）。OS-107 已归档。仅冻结 C01 五款，非首发 89 行在 M8 完成后处理。采用 Spark 新版本时重核受影响的 C03～07，不等待 ARM64 来宾。冻结后交 1418 和 OS-109 并行。 本次未执行，既有验收要求与进度不变。

### 2026-12-22 · stage: work · PLAN-108 r2 · T-01 · 前置、入选范围与依赖核对（V-01）

- **专树与材料**　`D:/autostack/.wt/os-108/auto-os`（`codex/os-108`，基面 auto-os `2170bb77e837ce2bf221a1b6adbc5342425c3ac1`）。材料根 `D:/autostack/plan-artifacts/plan-108/auto-os/`。主检出仅作计划簿记。未建链接。
- **发行仓主线与锁**　auto-os-distro `main` `655f416313e456169d027e2c4c492c47a5e18ea8`，是 OS-100 所用 `6151fbd` 的严格后代（`merge-base --is-ancestor` 成立，`rev-list --count` = 6）。实质差异 18 文件 +756/−276，全部为 OS-106 集成件（`software/m35-integrated.nix`、`modules/m35-integrated.nix`、`profiles/{target,dev}.nix`、`flake.nix`、`scripts/{check,test}-config.py`、`check-m35-integrated.py`、`test-m35-integrated.py`、`install-m35-integrated.py`、文档）；`flake.lock` 未动，SHA-256 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba` 与 OS-100 H1 一致；`flake.nix` 现为 `d1dd39df1cf0e01015744c422fe53c89ed1364bd9c649841f8fbde17904aff9f`。主线工作树干净，较 `origin/main` 领先 6 提交（即上述 OS-106 提交，未推送）。OS-106 已在此基面冻结并复审（`84f0add`），故 D04 旧代包可复用；复用前仍逐件重核摘要（见下）。
- **旧代恢复输入（在位且摘要一致）**　`plan-106/hold/`（22 文件，`SHA256SUMS` 复核 22/22 OK）：ISO `aunix-26.05-x86_64-linux.iso` 4,304,627,712 B `b0549a80…`；D04 离线包 `os106-d04-r01.tar.zst` 94,589,853 B `c0ae7ebd…`、索引 `d04.json` `1a1e7039…`（`auto.os-d04/1`：Counter ELF `40786096…`、Notes ELF `af43b87e…`、`ui-desktop` `6aa42b62…`、`auto-ui-tool` `d5a2dc02…`、两包 `services=[]`）。D04 安装机 `E:/AutoOS/vms/PLAN-106/Aunix-D04.vmx` 在位。
- **工具链与环境**　WSL `Ubuntu-22.04` 内 Nix 2.35.3（与 OS-106 构建一致），Nix store 21,015 项，WSL 盘可用 746 GB。Windows 宿主 Zig 0.15.1、sysroot `plan-153/sysroot-openssl` 在位；`auto-ui` 主检出 `target/debug/emit-aunix-a2r-app.exe`（`master@9263a5d1f`，2026-12-21 构建）可用，上游各计划采用的工具与产品提交均已在本地对象库（auto-ui `d613af87`/`fc1a1622`/`b77bc55c`/`3d8df5e4`/`dacbe4d7`/`7dafbb88`，auto-lang `094222159`/`0d6835774`/`6fa63e21`，auto-web `10db1317`，auto-down `48cd962f`，auto-get `0b49579`）。**E: 盘仅余 17 GB（98%）**，新建虚拟机前须先腾空间或改用他盘。`python -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py`：7 通过 / 2 跳过（`InstalledInputs` 未设 H2 环境），与 OS-106 T-01 相同。
- **入选范围（C01 对账）**　`git ls-tree HEAD apps/` 27 个 gitlink；`apps.manifest`（blob `49d2c144`，SHA-256 `4c0dcbd4…`）29 条对象、28 个独立产品，自 C01 冻结以来唯一改动是 `939037a`（2026-12-21，`d5bb255` 将清单基线改指改名后的提交），**条目集合无变化**。C08～C10 无入选裁定，不进入分母。故候选分母 = Counter（样本）+ Notes、Explorer、AutoTerm、Launcher、os-config。
- **gitlink 与实际采用版本不一致（如实登记，不在本案改 pin）**　auto-os `HEAD` 对首发五款的 gitlink 仍是 C01 §3.1 所记旧值（Notes `78d2b4a7`、Explorer `47d26b49`、AutoTerm `a6a554bb`、Launcher `7d20c1e8`、os-config `1afc7198`），主检出子模块未初始化。实际采用以上游归档提交为准：Notes `auto-notes@380ee25`（D04 旧代已封）、Explorer `auto-explorer@28935d1`（合入 `b88dcdd`）、AutoTerm `auto-term@6d964c2`（含 `485e7fa` 默认 shell 修复）、Launcher `auto-launcher@8dd81e0c`（复审提交，合入 `a75bb87`）、os-config `auto-os-config@d5523a6`（含 `58340ce5`、`2761e2c5`）。包内来源以各包 `source_sha256` 为准，gitlink 差额交 C01 负责人。
- **关键发现：四款 Wave 4 应用没有 Aunix x86-64 包**　Explorer-009、Term-031、Launcher-005、Config-018 均按其 §4 分工只在 Spark Linux/ARM64 产出 `spark-arm64-dev` 开发包（Launcher ELF `8e8120a7…`、os-config ELF `9ce3b1a0…`；Explorer r5 ELF `d0bbd61b…`；Term-031 未记包摘要，仅 `libautoterm_core.so` `09e998f6…`），材料已在各自归档时删除，本地 `plan-artifacts` 无副本。`spark-arm64-dev` 包被 Aunix x86-64 验证器拒收（UI-251）。首发五款中仅 Notes 有 x86-64 包（OS-106 在 Windows 交叉制备）。**T-02 须在 Windows 以 `scripts/build_aunix_a2r_package.py` 逐一交叉制备 Explorer、AutoTerm、Launcher、os-config 的 x86-64 包**，采用各自上游已归档的产品与工具提交。
- **上游已知差额（随包带入，T-02 逐项核）**　① Explorer：主线工具 `a084f296` 编译 Explorer 报 11 错（上游改用 `fc1a1622`）；需 auto-get `downloads-service`（`0b49579`）；真实文件关联与"指定目录移交"约定未落地。② AutoTerm：需同版 x86-64 `libautoterm_core.so`（22 个导出）随包部署；Term-030 已在 Aunix x86-64 以 `auto-term@485e7fa` + `auto-ui@dacbe4d7` 验过 stock e2e。③ Launcher：A2R 二进制未接 `surface_client`（`host_receipt_wired=False`），真宿主回执与卸载刷新只在 AV 轨覆盖；"Launcher → Explorer → 终端"目录参数链明确交本案。④ os-config：需 `auto-os-config-back-server` 与 `libauto_os_config_back.so` 的 x86-64 版；网络/音频/电源/IME 不在承诺范围。⑤ D05-A：Man-007 交付的是 `auto-man-install-ui` 与 `packaging/nix/auto-install-ui.nix`（Spark），Aunix x86-64 实机安装/更新/卸载原属 D05-A，本案为首个执行方。
- **V-01 结论**　来源、入口与依赖核清；旧代输入齐备且可复建；候选分母未变；四款应用的 x86-64 包为真实缺件，属本案 T-02 的制备范围而非阻断。T-02 从 Explorer 起逐一制备，首败即记。

### 2026-12-22 · stage: work · PLAN-108 r2 · T-02（进行中）· 四款 x86-64 包、原生件与 D06 离线包

- **探针轮（r01-probe）**　以 `auto-ui` 主检出 `master@9263a5d1f` 的发射器对 Explorer、AutoTerm、Launcher、os-config 各做 `emit`，四款均生成 x86-64 工程（`rust-ui` 发射器）；完整 `scripts/build_aunix_a2r_package.py` 流程四款 rc=0。首次对配置后端交叉构建时宿主 `sccache` 包装器崩溃（`0xc000026b`），去掉 `RUSTC_WRAPPER` 后通过，与源码无关。
- **正式轮（r01）**　钉定专树 `D:/autostack/.wt/os-108/`：`auto-ui@9263a5d1f`、`auto-lang@6766cd82`、`auto-web@41f490c`、`auto-down@48cd962f`、`auto-explorer@b88dcdd`、`auto-get@0b49579`、`auto-term@485e7fa`、`auto-launcher@a75bb87`、`auto-os-config@d5523a6`（均 detached，只读源）。Zig 0.15.1 `x86_64-linux-gnu.2.42`，sysroot `plan-153/sysroot-openssl`，同一宿主工具 `emit-aunix-a2r-app.exe`（`0d2987e0…`，自钉定 `auto-ui` 构建）与同一 Cargo target 目录服务四包，耗时 1857.7 s。产物与摘要：

| 包 | 源 | ELF | `package-manifest.json` | `*.release.json` |
|---|---|---|---|---|
| `explorer` | `90b670249855ac2755192ffc68a3f564027ab52cea54adc32ab95ea02c585df0` | `6f4b335d7517cebd92aea7c588b70f1e92a271b6a889e73f29f73fbe2b027b35` | `b5a44bc82a08999f7d2ccd28b290d76e4dfd35982a432ead29b93b9d4bbf34ad` | `c34830bf31355adfcc8f4a441bf2c0a216a4bd9675424a3556a3eaddd43ab9d4` |
| `term` | `629ffe73cd1dd653906ff55b0365d4d1c66a269020ff617c38225c324f9a8c1e` | `f538369d089d0532534164c85edf0201d04a0b9425b90bec0a62af73dcf08a72` | `c558292d213c04785d43e475199043088261f3f580c91c1308d91f6724b66ef7` | `e1e8315d2c7555fc8f39712886627280a9c2bec8cfe1fe7a6a4cddac35d88588` |
| `launcher` | `2232bd3b7abc0bff40d365eef3b33e768edaf958411d05236272165253305f10` | `1e76c7e5fb9930fc0408e74bc11d832256e20f298b3289c15841dd8774bfddac` | `c5129887b7451e91c778c3b6d9b35b47cd8fb377307e2d6dcd521d6f82c59b80` | `d9bcd748beecc97ae8177d48c0df0863aabfa167c0ed829fd44a6742fab3f035` |
| `config` | `b96e290165a1ef65da35563ad61e1f7d86fb92f0f4f34f43ae6e51f729544469` | `5b55ccbccad4cbec12f229f5e066bd6351c7bb9253fbfd938cb09183d7878666` | `be1e616ea63e89fd290ef1446ba6d62b0438f4c92f38aaf34cdffab3855d8432` | `42b2280ec7abbf0064a7b2d643dcf6847f832f5dc168143488e4187e08e5eded` |

　Explorer 源 `90b67024…`、Launcher 源 `2232bd3b…`、os-config 源 `b96e2901…` 与各自上游归档计划所记源摘要一致。四包 `services=[]`、`render_modes=[independent, rq]`、`signature_status=digest-only-unsigned-m3-w2`；`readelf -d` 仅依赖 `libssl.so.3`、`libcrypto.so.3`、`libm.so.6`、`libc.so.6`、`ld-linux-x86-64.so.2`，与 D04 的 Notes 相同。
- **原生件（r01，同一交叉环境）**　`libautoterm_core.so` 1,365,744 B、SHA-256 `75aa2f18d18953e060624651573344e0d1871bdbd50479332a56ef9089f2939b`（`auto-term@485e7fa` 的 `autoterm-core` cdylib，探针轮与正式轮逐字节相同；导出 `autoterm_engine_*` 22 个）；`auto-os-config-back-server` 3,929,712 B、`770aeabb47b189af704799f9c2893d2f05322942cdd5136d0fe896efdf1b537d`，`libauto_os_config_back.so` 2,163,016 B、`78685e36…`（`auto-os-config@d5523a6`；前者前端经 HTTP 访问、不装载该库，故 `.so` 不随包）。
- **D06 离线包（r01）**　`os108-d06-r01.tar.zst` 138,686,805 B、SHA-256 `8038088df30c6642989b577f27dbaa3af2425770855ccf34f7cc11d1e883b039`；索引 `d06.json`（`auto.os-d06/1`）`8f5c1de0bb2d2bc71199b221294cbd159cf42904442d3ed10868614421e89b67`；31 个载荷文件、12 份菜单、2 条自启动。装配前复核 D04 载荷 13 个文件摘要全部一致；Counter、Notes、`ui-desktop`、`auto-ui-tool` 与旧代逐字节相同。os-config 后端以 `env AUTOOS_BACK_PORT=17701` 随会话启动（前端默认访问 `127.0.0.1:17701`，后端默认监听 17901）。
- **发行仓接入**　auto-os-distro `codex/os-108-distro`（基面 `655f416`），提交 `3ad9074e`→`81f600642ab6798a6a914f346d3ae02743b811b3`：`software/m35-release.nix`、`software/install-m35-release.py`、`modules/m35-release.nix`、`profiles/target.nix` 改导入 `m35-release`（`m35-integrated` 原样保留供旧代复建）、`flake.nix`（包属性、payload 副本、`isoImage.storeContents`、`m35Release`/`m35ConfigBackAutostart` 摘要字段）、`check-config.py`（target 装发行件且不混入 D04 件、两条自启动；Live 与 dev 分列）、`test-config.py`（+6 负控）、`check-m35-release.py`、`test-m35-release.py`、`docs/plans/OS-108.md`、README 与 `iso-build.md`。
- **打包测试抓到的真实缺陷**　安装脚本最初把配置后端 ELF 与其 PATH 包装脚本写到同一路径 `bin/auto-os-config-back-server`，包装脚本会覆盖 ELF。改为 ELF 置于 `libexec/autoos/bin/`、包装脚本置 `bin/`，并加断言防回归。
- **WSL 门禁（快照 `81f60064`）**　`nix-store --add-fixed` 得 `ad1my210z0xz9fd2k7w6xcwda5077nnc-os108-d06-r01.tar.zst`；`check-config.sh` PASS；`test-config.py` 首跑因一条负控的期望文案写错而失败，修正后复跑；`test-m35-release.py` 14/14（含 POSIX 执行位）；`test-m35-integrated.py` 6/6；`nix flake check --offline --no-build` 通过；`flake.lock` 仍为 `aef717f9…`。
- **安装机**　新建虚拟机放 `D:/autostack/plan-artifacts/plan-108/vm/PLAN-108/`（UEFI、8 GB、4 vCPU、60 GB 空白 VMDK、VNC 5990）。未沿用 `E:/AutoOS/vms`：E: 仅余 55 GB，且 WSL 虚拟盘在 E: 上会随 ISO 构建继续增长。
- **磁盘清理（用户裁定 2026-12-22）**　`E:/AutoOS/vms` 下 `PLAN-001/verify-1336`（15.5 GB）、`PLAN-088`（12 GB）、`M3-W2-desktop`（12 GB）经用户勾选后删除，ISO 未动；`PLAN-106` D04 安装机保留；`PLAN-001/AutoOS-COSMIC`（语言级 Aunix 测试机）用户未选删，保留。

### 2026-12-22 · stage: work · PLAN-108 r2 · T-02（续）· r01 镜像安装态实测与两项首败修复

- **r01 ISO**　源提交 `81f600642ab6798a6a914f346d3ae02743b811b3`，`aunix-26.05-x86_64-linux.iso` 4,421,910,528 B，SHA-256 `93f4490c6ae7fa40608f1abfaadc24fab48a64dec0d5544a0527c633f3de6912`，`flake.lock` `aef717f9…`，Nix 2.35.3，nixpkgs `26.05.12297.cd4ea8d57de1`。
- **空盘安装（r01）**　VMware Workstation `Aunix-D06.vmx`（UEFI、6 GB、4 vCPU、60 GB VMDK、VNC 5990，放 `D:/autostack/plan-artifacts/plan-108/vm/PLAN-108/`）。Calamares：Erase disk → EFI 1 GiB + ext4 59 GiB；账户 `d06test`（`wheel`，密码 `d06testplan108ok`）；断开 ISO 后从硬盘启动，systemd-boot 进入安装代 `/nix/store/di4knh5h5pzwck1q4h4lp2k38hy8rv3x-nixos-system-nixos-26.05.19800101.dirty`（Linux 6.18.57），`/` ext4 rw，`/nix/store` ro。NAT `192.168.29.145`，SSH 密码登录可用。
- **安装态身份（r01）**　发行输出 `xlzibp0mbv9jrilm6wzqqmhy2qdrncw6-autonix-m35-release`：`d06.json` 摘要与 r01 索引一致；31 个载荷文件摘要 31/31 吻合；12 份菜单、2 条自启动、2 个 PATH 包装脚本与模板一致；包目录与原生件 `0555 root:root`；用户 PATH 无 `rustc/cargo/zig/gcc/node/auto`；`share/autoos/d06/` 保留密封归档的 store 引用。**12 格 `--verify-only` 全部 rc=0**，六款 ELF 摘要逐格与索引一致。
- **安装态启动（r01）**　独立窗：Explorer（标题"文件管理器"，列出主目录 9 项）、AutoTerm（真实 shell 提示符，`[term-engine] loaded …/packages/term/lib/libautoterm_core.so`）、os-config（"系统设置"完整界面）均出窗且进程存活；子进程映射 `nix-ld`、`libwayland-client`，注入 `AUTO_OS_ELF_SHA256`。登录会话内 RQHost 与 os-config 配置后端由自启动拉起，后端监听 `127.0.0.1:17701`。
- **首败 1 · 宿主缺 OS-107 修复（`OS108-HOST-RQHOST-NOT-RESTARTED`）**　r01 包沿用 D04 的 `ui-desktop`（`6aa42b62…`），不含 OS-107 `208ffeb` 的会话 RQHost 回位修复：Explorer RQ 模式首窗成功后，RQ 宿主按合同随末窗退出，其后 Term/Launcher/os-config 的 RQ 启动均报 `connect autodesk-rqhost: Connection refused`。OS-107 报告第 9 条已写明"安装镜像未重建"。**修复**：自 auto-os 专树 `2170bb77`（含 `208ffeb`）以同一交叉环境构建 `os-desktop` 的 `ui-desktop`，42,933,280 B、`30b7ed1c315c31c8707554dc35e54bad5b5fa1c5b64a148ba2e82a723c7015bb`；在 r01 安装机上以用户目录副本验证——宿主缺席时依次启动 Term/Launcher/os-config 的 RQ 模式，三次均 `rqhost session host absent; spawned … listening after 50ms` 后成功启动并被采纳。
- **首败 2 · Launcher 只列开发用 mock 清单（`OS108-LAUNCHER-MOCK-REGISTRY`）**　上游归档的 Launcher 包在安装态显示"dev fixture · standalone mock registry"，清单来自源码内嵌的 12 个示例项，回车只写无人消费的上行总线。Launcher-005 T-04 余项已把"installed catalog generation"交本案。**修复**（auto-launcher 分支 `codex/os-108-launcher`，基面 `a75bb87`，提交 `1e379d9d3a38ccf4fad87bf0ad92dfe40c0b56a3`）：新增 `src/back/api.at` 契约 `launcher_installed_catalog`（读 `/run/current-system/sw/share/applications/autonix-*-independent.desktop`，可由 `LAUNCHER_APP_DIR` 覆盖，返回 `id\tmode\tlauncher\tpackages_root\trelease` 行），`pac.at` 加 `api: "vm"`；前端 `.Init` 装载该清单替换 mock 并直接显示，`.Launch` 以同一菜单参数 `process.spawn`。无菜单目录时保持 mock，开发态不变。**验证**（r01 安装机，用户目录副本）：启动器列出 config、counter、explorer、launcher、notes、term 六项；对 config 按回车后 `ui-desktop --launch-installed config …` 与 `autonix-config` 进程出现，"系统设置"窗口在前台。
- **实现中踩到的发射器约束（记入复审）**　① 后端契约路径无 `process` 模块，`process.spawn` 只能写在处理器里，且成功返回 0、失败 -1（与 Auto 的"返回 PID"合同不同）；② `File.read_text_range` 返回 `{"text":…,"total":…}` 的 JSON 文本，须取 `text` 字段；③ 后端 `obj["k"]` 下标访问不生成合法代码，须用属性访问；④ 处理器局部变量 `cat` 与模型状态 `cat` 同名时生成代码读成状态变量；⑤ 按下标取列表元素得 JSON 值，直接 `.to_string()` 带引号，须 `"" + x` 转纯文本；⑥ `.split("\t")` 须先绑定到局部再调用。新包源 `ab7ea70d6b0a…`、ELF `0aad83c995b716daa8b2e8605b10d0a62a5b527f1f9210201188e70ceb6dbf21`、清单 `ad5e3e4037fe…`、release `529d01b195c2…`。
- **D06 r02 离线包**　`os108-d06-r02.tar.zst` 138,640,828 B、SHA-256 `c71302b6a60f6633dc7b9b2969172614d9b7beb2bf5fcc9187504f253d77ae3f`；索引 `a7dc0b6d6056c8e5223d8dfe90b0eb4d89d4545465131b5884102c8bd34aedd4`。相对 r01 仅换宿主 `ui-desktop` 与 Launcher 包；Counter、Notes、Explorer、AutoTerm、os-config、RQHost 工具与两个原生件身份不变。发行仓 `codex/os-108-distro` 提交 `21aab26c0f20d0b51e171ae8326bfef6ef3af8a9`（固定摘要、`docs/plans/OS-108.md`）。
- **现场操作注记**　① 虚拟机以 `nogui` 启动时桌面空闲后自动熄屏，VNC 画面尺寸变 0×0 而超时；已改为带界面运行并在会话内加 `systemd-inhibit --what=idle --mode=block`。② VNC 逐键输入偶发丢字/重复，表单以截图计数与指示灯为准。③ 经 SSH 起后台进程须用 `systemd-run --user`，否则会话不返回。

### 2026-12-22 · stage: work · PLAN-108 r2 · T-02（续）· r02 镜像空盘重装与安装态复验

- **r02 ISO**　源提交 `21aab26c0f20d0b51e171ae8326bfef6ef3af8a9`；`aunix-26.05-x86_64-linux.iso` 4,421,910,528 B，SHA-256 `b9b987f59f5dd2428b42a542e80667c3f7a8aca1470262e941373ad33c09a979`（构建后本地重算一致），`flake.lock` `aef717f9…`，Nix 2.35.3。
- **空盘重装**　首次以 r02 ISO 接线重启仍从硬盘进入 r01 安装代（UEFI 优先硬盘，Live 未运行）；在 r01 内擦除 `/dev/sda` 分区表与头部 16 MiB 后重启，Calamares 从 r02 Live 自动启动，Erase disk → EFI 1 GiB + ext4 59 GiB，同一账户与密码，约 10 分钟完成；断开 ISO 后从硬盘启动，进入 r02 安装代 `/nix/store/xv14x850fpmrwcnsj50kq7bc6yv014ap-autonix-m35-release`，NAT `192.168.29.145`，SSH 可用。
- **安装态身份（r02）**　`/run/current-system/sw/bin/ui-desktop` → `/nix/store/xv14x850fpmrwcnsj50kq7bc6yv014ap-autonix-m35-release/bin/ui-desktop`（`30b7ed1c…`，含 OS-107 回位修复）。相对 r02 离线包 `stage/`（31 载荷 + 索引）：**32/32 摘要一致**（含 `bin/ui-desktop 30b7ed1c…`、`libexec/autoos/bin/auto-os-config-back-server 770aeabb…`、`libexec/autoos/tools-checked-av/bin/auto-ui-tool d5a2dc02…`、`share/autoos/d06/d06.json a7dc0b6d…`、六款包的 ELF/`package-manifest.json`/`.desktop`/`.release.json`、六份 `autonix-*-{independent,rq}.desktop`、两条自启动）。探测脚本首次经 sudo 包装时外层 shell 先展开了 `$(…)` 导致 0/32，改为普通用户重跑得 32/32（文件全局可读）。工具链缺席检查：`rustc/cargo/zig/gcc/node/auto/python3` 均 ABSENT。
- **12 格 `--verify-only`（r02）**　counter/notes/explorer/term/launcher/config × independent/rq 全部 rc=0，六款 ELF 摘要与 r02 索引逐格一致（launcher `0aad83c9…`）。
- **独立窗六款（r02）**　`ui-desktop --launch-installed <id> --render-mode independent` 逐款启动并截图：计数器与备忘录（`r2-app-01`）、文件管理器（`r2-app-02`，主目录 9 项）、AutoTerm（`r2-app-03`，真实 shell 提示符，`[term-engine] loaded …/packages/term/lib/libautoterm_core.so`）、启动器（`r2-app-04`，列出安装目录 config/counter/explorer/launcher/notes/term）、在启动器界面点选 config 后 `ui-desktop --launch-installed config …` 与 `autonix-config --render-mode independent` 进程出现且"系统设置"在前台（`r2-app-05`）。子进程映射 `nix-ld`、`libautoterm_core.so`，注入 `AUTO_OS_ELF_SHA256` 与索引一致。
- **会话自启动与配置服务（r02）**　登录后 `app-autoos\x2dconfig\x2dback@autostart.service` 与 `app-autoos\x2drqhost@autostart.service` 均 active；前者监听 `127.0.0.1:17701`，`GET /api/modules` 返回 200 与模块清单（1888 B）；`auto-os-config-back-server` 进程为 `libexec/autoos/bin/` ELF（PID 1364）。
- **RQ 三款与回位（r02）**　① 自启宿主在位（PID 1365）：term/launcher/config 的 RQ 启动均存活并被采纳。② 停掉自启单元、确认无宿主后：term/launcher/config 依次 RQ 启动，每款日志 `[auto-os-launch] rqhost session host absent; spawned /nix/store/…-autonix-m35-release/bin/auto-ui-tool … listening after 5…` 后成功；关闭窗口后宿主随末窗退出，下一款再次拉起，验证 OS-107 回位修复在 r02 安装态生效。③ 验证后重新启动自启单元为 active。
- **用户数据路径**　`~/.config/autoos/{counter,notes,explorer,term,launcher,config}` 与 `~/.local/share/autoos/{counter,notes,explorer,term,launcher,config}` 均按包内约定生成。
- **探针表**　`auto-os/r02/probe-{identity,verify,launch,alive,rqcycle}.json`；截图 `vm/shots/r2-app-01..05.png`、`r2-cal-*.png`。
- **集中验收交接项核对（适用范围与现状，T-02）**　按 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 与本候选 r02 安装态：
  - **D05-A**　部分核：无源码/SDK 普通账户、预装只读包、菜单与 `ui-desktop --launch-installed` 同入口、`services=[]` 已验（T-01/T-02）；`auto-man-install-ui` 与 `packaging/nix/auto-install-ui.nix` 不在 D06 候选分母；用户 profile 安装/更新/卸载、热键、崩溃重登、重试与旧代数据保护待 OS-109（J02）。
  - **C04-A**　部分核：Explorer 独立窗安装态出窗并列出主目录 9 项；文件关联、中文目录、205 项逐项比对、冲突取消、权限与链接保护、受控下载与缺服务、重开与指定目录移交待 OS-109（Explorer 上游"真实文件关联与指定目录移交"未落地，T-01 已记）。
  - **C05-A**　未落地/待核：Explorer 无"在终端打开/指定目录移交"实现（`auto-explorer@b88dcdd` 源码无 terminal 关联，T-01 已记），Launcher → Explorer → AutoTerm 中文/空格目录参数链在本候选无法实测；AutoTerm 独立窗在本机加载同版 `libautoterm_core.so` 并出真实 shell 提示符。缺口登记债务，交 OS-109/后续，不充通过。
  - **C06-A**　部分核：Launcher 安装目录列出 6 项、点选后按菜单 `Exec` 拉起 config（r02，`r2-app-04/05`）；目录增删刷新、二次聚焦、空目录与冲突 ID、迟到回执、拒绝不入历史、双用户重登与卸载失效待 OS-109。
  - **C07-A**　部分核：真实配置后端自启（`/api/modules` 200，`127.0.0.1:17701`）、配置应用独立窗出窗；双根与多 Store 隔离、备份与主写故障、断服、系统生效与重启持久化、终端尺寸/缺库/关闭/重建待 OS-109。
  - **B08-A**　同版证据复用：`OS-102` r2 已通过（`auto-term@485e7fa` + `auto-ui@dacbe4d7d`，stock e2e、Rust + `exit 37`）；D06 复用 `auto-term@485e7fa` 构建的 `libautoterm_core.so`（`75aa2f18…`）并在 r02 安装机核加载（`[term-engine] loaded`），未在 D06 重跑 stock e2e 全套，`linux_pty`/`pty_lifecycle`/`autoterm-engine-ffi-tests` 分母不并入本案。
  - **B09-A**　部分核：`UI-261`/`OS-102` r10 已闭合 150%/100% 两档缩放真实点击；余 RQ 媒体窗、`libmpv` H3 闭包与 Video 端到端未在本案执行（待 OS-109/UI 负责人）。本案 r02 安装态未执行媒体设备与缩放用例。
- **交接现状汇总**　本案适用项中，安装态五款新包 + 宿主/工具/引擎身份、12 格、六款独立窗、RQ 回位、Launcher 目录与启动、config 后端已有同版实测；交接表中用户级业务留 OS-109（J02），C05-A 目录链为未落地缺口（记债务），B08-A 按同版证据复用并单列分母。

### 2026-12-22 · stage: work · PLAN-108 r2 · T-03 · 冻结门禁与隔离反控（V-02、V-03）

- **冻结门禁（auto-os 专树 `scripts/check_d06_candidate.py`，提交 `d0096ac`）**　只读校验 `freeze.json`（`auto.os-d06-freeze/1`）并逐项比对输入：域 `check_shape`（候选/平台/六款应用身份/宿主/原生件/安装代/旧代、D06 与 D04 两代分离：索引、ISO、宿主 `ui-desktop`、发行提交、离线包逐项不得相同，Counter/Notes 沿代一致的 ELF 须一致，新四款 ELF 不得等于任何 D04 二进制）；`check_stage`（`d06.json` 摘要、31 文件集与摘要、六款 source/ELF/manifest/release 与冻结记录一致、x86-64 ELF64 头、12 菜单、2 自启动、`services=[]`）；`check_distro`（14 个发行文件摘要、`flake.lock` 摘要与 nixpkgs pin、`profiles/target.nix` 导入 `m35-release` 且不混入 `m35-integrated`）；`check_rollback`（D04 `hold/SHA256SUMS` 摘要、22 个非自指条目逐件摘要与大小、4 个必需回退输入、D04 ISO/pack/索引身份与冻结记录一致）。
- **冻结记录（`auto-os/docs/reports/plan-108-freeze.json`，提交 `d0096ac`，blob 11,814 B LF，SHA-256 `053325cec2b0409eabf583693635ae595b3179eec02b67b6bb266b28d37c3f8c`；门禁脚本 blob SHA-256 `7f13c594…`）**　`candidate: d06-r02`、`generation: D06`、`platform: x86_64-linux`，`frozen_at: 2026-12-22`；字段：发行仓（`auto-os-distro@21aab26c…`，基面 `655f416…`，`flake.lock aef717f9…`，nixpkgs `26.05.12297.cd4ea8d57de1`，Nix 2.35.3，14 个文件摘要）、十仓源提交、工具（Zig 0.15.1、`x86_64-linux-gnu.2.42`、sysroot、发射器）、ISO（`b9b987f5…`，4,421,910,528 B）、离线包（`c71302b6…`，138,640,828 B）、索引（`a7dc0b6d…`，31 文件/12 菜单/2 自启动）、宿主（`ui-desktop 30b7ed1c…`、RQHost 工具 `d5a2dc02…`）、原生件（`libautoterm_core.so 75aa2f18…` 22 导出、`auto-os-config-back-server 770aeabb…`，`AUTOOS_BACK_PORT=17701`）、六款应用身份、安装代（store 名 `xv14x850fpmrwcnsj50qk7bc6yv014ap-autonix-m35-release`、安装态宿主/索引摘要、配置与数据目录、12 菜单位置、2 自启动）、旧代 D04（提交 `84f0adde…`、ISO `b0549a80…`、包 `c0ae7ebd…`、索引 `1a1e7039…`、宿主 `6aa42b62…`、Counter/Notes ELF、回退清单 23 行 22 项）。
- **原件全量核对（rc=0）**　`python -B scripts/check_d06_candidate.py docs/reports/plan-108-freeze.json --stage <r02 stage> --iso <r02 ISO> --pack <r02 归档> --distro <发行专树> --rollback <plan-106>` → `rollback: 22 D04 inputs match SHA256SUMS`，输出 `apps:6, payload_files:31, index_sha256 a7dc0b6d…, checked:[stage,pack,iso,distro,rollback]`。
- **隔离反控（7/7 拒绝 + 3/3 混用拒绝；收据 `auto-os/r02/t03-controls.json`）**　所有变异在 `auto-os/r02/t03-work` 的隔离副本（stage 拷贝、发行树拷贝、回退硬链接树）内执行，原件未写，结束删除工作副本：

| 反控 | 隔离副本变异 | 结果 |
|---|---|---|
| 换一份旧包（原样） | 以 D04 `ui-desktop`（`6aa42b62…`）替换 `payload/bin/ui-desktop` | 门禁 rc=1 `stage size mismatch: bin/ui-desktop` |
| 换一份旧包（自洽重索引） | D04 `ui-desktop` + 重算 `d06.json` 宿主与文件摘要 | 门禁 rc=1 `stage d06 index digest differs from the freeze record` |
| 漏一个服务（自启动） | 从 `d06.json` autostart 去掉 `autoos-config-back.desktop` 并重索引 | 门禁 rc=1 索引摘要不符；安装器 rc=1 `unexpected autostart count` |
| 漏一个服务（声明服务） | `explorer.services=["downloads-service"]` 并重索引 | 门禁 rc=1 索引摘要不符；安装器 rc=1 `explorer: unexpected services` |
| 错架构 | launcher ELF e_machine 改 AArch64 并自洽更新 manifest/release/索引 | 门禁 rc=1 索引摘要不符；安装器 rc=1 `launcher: entry is not a little-endian x86-64 ELF64` |
| 改锁 | 发行树隔离拷贝的 `flake.lock` 追加 1 字节 | 门禁 rc=1 `distro file digest mismatch: flake.lock` |
| 缺回退项 | 硬链接回退树删 `hold/d04-pack/d04.json` | 门禁 rc=1 `missing rollback input: hold/d04-pack/d04.json` |
| 混用两代（3 例，V-04） | 冻结记录分别填入 D04 ISO 摘要 / D04 宿主 / D04 发行提交 | 门禁均 rc=1：`D06 ISO digest equals the D04 ISO`、`D06 host ui-desktop equals the D04 host`、`D06 distro commit equals the D04 distro commit` |

- **原候选可用**　隔离清洁拷贝：门禁 rc=0；发行安装器 `install-m35-release.py` rc=0（`31 payload files, 12 menus, 2 autostart entries`）；静态检查 `check-m35-release.py` rc=0（PASS）。全部反控结束后对原件重跑门禁 rc=0。

### 2026-12-22 · stage: work · PLAN-108 r2 · T-04 · 冻结与交接（V-04、AC-03）

- **冻结候选**　`candidate: d06-r02`，`generation: D06`，`platform: x86_64-linux`，冻结日期 2026-12-22；冻结记录 `auto-os/docs/reports/plan-108-freeze.json`，auto-os 提交 `d0096ac5c7c3a996ca8ea468441ed71c0811d373`（`codex/os-108`），blob 11,814 B，SHA-256 `053325cec2b0409eabf583693635ae595b3179eec02b67b6bb266b28d37c3f8c`；冻结门禁 `scripts/check_d06_candidate.py` 同提交（blob SHA-256 `7f13c594902e07ebfc89c54ac4e3380f30d7c2f9f9a34467ed48ac1c196cea90`）。
- **冻结哈希集合（交 J01、J02 同一份）**

| 项 | 身份 |
|---|---|
| ISO | `aunix-26.05-x86_64-linux.iso`，4,421,910,528 B，SHA-256 `b9b987f59f5dd2428b42a542e80667c3f7a8aca1470262e941373ad33c09a979` |
| 系统代 / 安装输出 | `/run/current-system` → `/nix/store/xv14x850fpmrwcnsj50qk7bc6yv014ap-autonix-m35-release`；安装态 `d06.json` `a7dc0b6d…` |
| 发行仓 | `auto-os-distro` `21aab26c0f20d0b51e171ae8326bfef6ef3af8a9`（基面 `655f416313e456169d027e2c4c492c47a5e18ea8`）；14 个发行文件摘要见 freeze `distro.files` |
| 依赖锁 | `flake.lock` SHA-256 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`；nixpkgs `26.05.12297.cd4ea8d57de1`（narHash `sha256-OtQ9jaQ9aXZDm61TqykPLZdXJa2NMykYG3d0tbT683U=`）；Nix 2.35.3 |
| D06 离线包 / 索引 | `os108-d06-r02.tar.zst` 138,640,828 B `c71302b6a60f6633dc7b9b2969172614d9b7beb2bf5fcc9187504f253d77ae3f`；索引 `d06.json`（`auto.os-d06/1`，31 文件/12 菜单/2 自启动）`a7dc0b6d6056c8e5223d8dfe90b0eb4d89d4545465131b5884102c8bd34aedd4` |
| 宿主 / 工具 | `ui-desktop` `30b7ed1c315c31c8707554dc35e54bad5b5fa1c5b64a148ba2e82a723c7015bb`；`auto-ui-tool`（RQHost）`d5a2dc0250438a44920fc59509088862b09661e4a9eebdf9684fba32d5036853`；`auto-os-config-back-server` `770aeabb47b189af704799f9c2893d2f05322942cdd5136d0fe896efdf1b537d` |
| 原生件 | `libautoterm_core.so` 1,365,744 B `75aa2f18d18953e060624651573344e0d1871bdbd50479332a56ef9089f2939b`（22 个 `autoterm_engine_*` 导出）；配置后端 `AUTOOS_BACK_PORT=17701` |
| 六款应用（源 / ELF / 清单 / release） | counter `c1f155e2…` / `40786096…` / `f7fcf899…` / `8feb40e2…`；notes `330c26a2…` / `af43b87e…` / `e73f8d20…` / `61f299f2…`；explorer `90b67024…` / `6f4b335d…` / `b5a44bc8…` / `c34830bf…`；term `629ffe73…` / `f538369d…` / `c558292d…` / `e1e8315d…`；launcher `ab7ea70d…` / `0aad83c9…` / `ad5e3e40…` / `529d01b1…`；config `b96e2901…` / `5b55ccbc…` / `be1e616e…` / `42b2280e…`（全值见 freeze `apps`） |
| 服务 | 六包 `services=[]`；会话自启动 `autoos-rqhost.desktop`（`auto-ui-tool rqhost`）与 `autoos-config-back.desktop`（`env AUTOOS_BACK_PORT=17701 …`） |
| 安装位置与数据路径 | 包 `/run/current-system/sw/share/autoos/packages/<id>`；release `/run/current-system/sw/share/autoos/releases/<id>.release.json`；菜单 `/run/current-system/sw/share/applications/autonix-<id>-{independent,rq}.desktop`；配置 `~/.config/autoos/<id>`，数据 `~/.local/share/autoos/<id>` |
| 源提交（十仓） | auto-os `2170bb77…`、auto-ui `9263a5d1…`、auto-lang `6766cd82…`、auto-web `41f490cd…`、auto-down `48cd962f…`、auto-explorer `b88dcdd1…`、auto-get `0b49579e…`、auto-term `485e7fa3…`、auto-launcher `1e379d9d…`、auto-os-config `d5523a69…`（全值见 freeze `sources`） |
| 旧代 D04（回退输入） | 提交 `84f0adde0cc4a585a8ee2c85936989a094289488`；ISO 4,304,627,712 B `b0549a80…`；包 `os106-d04-r01.tar.zst` 94,589,853 B `c0ae7ebd…`；索引 `d04.json` `1a1e7039…`；宿主 `6aa42b62…`；回退清单 `hold/SHA256SUMS` 23 行（自指行外 22 项；4 项必需：ISO、包、`d04.json`、`manifest.json`），门禁实测 22 项全符 |

- **交接**　同一份冻结记录（同一 `freeze.json`、同一哈希集合、同一候选标识 `d06-r02`）分别交 **J01 · [PLAN-1418](../../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md)**（Windows 与 Aunix x64 语言候选签收）与 **J02 · [OS-109](../109-m3-installed-system-acceptance.md)**（空盘安装、系统更新与恢复验收）。两方均以该记录为硬输入独立比对；门禁已证 D04 ISO/宿主/提交混入 D06 记录均被拒（3 例），故意混用两代报告不得签收。接收方若只拿到部分输入，按冻结条目补齐后再比对；任何输入变化须按 §5 列影响集并重冻。
- **V-04 结论**　同一候选及哈希集合已分别交两条签收线，混用两代记录被门禁拒绝。

### 2026-12-22 · stage: review · PLAN-108 r2 · T-05 · 独立复审（AC-04）

- **记录**　`docs/reviews/plan-108.md`，结论 **通过，附范围注记（pass with notes）**。
- **复审重做的独立校验**　冻结门禁对原件全量重跑 rc=0（stage/pack/iso/distro/rollback）；`auto-os-distro` 提交态 `scripts/test-m35-release.py` 实跑 14/14（1 skip POSIX 位）；r02 WSL 门禁日志计数 `check-config` PASS、`test-config.py` 40/40、`build-iso` rc=0；`test-config.py` Windows 复跑遇临时目录清理 `WinError 32`（环境性，WSL 为据）；逐行读冻结门禁、Launcher 分支 diff 与探针收据/截图。
- **发现与处置**　F-1（中）交接项用户级业务与 C05-A 目录链未执行/未落地 → 债务 `OS108-C05-EXPLORER-TERM-HANDOFF`、`OS108-HANDOFF-OS109-OPEN-ITEMS`，报告须明列不得充通过；F-2（低）Launcher `api.at` 首屏注释列数陈旧（不改，免改包身份）→ `OS108-LAUNCHER-API-COMMENT`；F-3（低）D04 `hold/SHA256SUMS` 自指行陈旧摘要 → 门禁跳过自指行、冻结记录另钉 `SHA256SUMS` 实际摘要 `c9a6a874…`，旧代 hold 保留原样；F-4（低）`test-config.py` Windows 临时目录清理 `WinError 32`（WSL 40/40 为据）；F-5/F-6 口径与环境决策注记 → `OS108-ISO-BUILD-ENV-WSL`（用户待定）。
- **合并前置**　DEBTS 追加 4 条 OS-108 债务（已在本节前完成）；报告 `docs/reports/plan-108.md` 明列未执行交接项与注记；三棵专树合并；归档与守卫清理；路线排期引用更新。
- **T-06 归档前阻塞（路线图 W4 退出判断，2026-12-22 发现）**　[路线图](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-4) W4 退出判断要求「OS-108 在冻结前用普通用户完成两条跨应用流程，OS-109 在冻结介质上复验……第一条从 Launcher 启动 Explorer，在所选目录打开 AutoTerm 并核对文件结果。第二条经软件管理安装、更新并卸载未预装的用户范围 Nix 软件，预装项保持只读……清单调整时先明确替代场景和审批依据」。r02 候选核对：流程 1 的 Launcher→Explorer 可通，但 `auto-explorer@b88dcdd` 无终端打开/指定目录移交实现、AutoTerm 无起始目录参数；流程 2 镜像仅有只读 `autonix-software`（`list`/`show`，`writable_install_supported=false`），无 `auto`/`auto-man-install-ui`，Man-007 交付的 `auto-man-install-ui` 仅 Spark ARM64 包，D05-A V-04/05/07/08 未执行。两条均未完成且无审批的范围调整记录 → **AC-02 未满足，T-05 复审修正为 conditional / blocked，T-06 不执行归档**：三棵专树已合并（auto-os `a6f0467`、auto-os-distro `21aab26c`、auto-launcher `1e379d9d`），报告、归档、排期引用更新、守卫清理与材料删除均暂停，待用户裁定（按路线图补应用能力/软件管理客户端并重走冻结，或给出替代场景与审批依据做范围调整）。
- **用户裁定（2026-12-22）**　选「按路线图补齐后重走冻结」：保留 r02 冻结候选、合并后的代码与 `plan-artifacts/plan-108`（stage/ISO/VM/收据），不归档、不清理专树与材料。后续在 Spark 按本仓取号簿开新计划（不在此分配编号），补齐：① Explorer"在终端打开/指定目录移交"与 AutoTerm 起始目录参数，完成「Launcher → Explorer → 在所选目录打开 AutoTerm 并核对文件结果」；② Aunix x86-64 软件管理客户端（`auto-man-install-ui`/`auto` 安装链路的 x86-64 制备与接入）并完成 D05-A V-04/05/07/08；完成后重打包、重建 ISO、重装复验两条流程、重走冻结与复审（输入变化按 §5 列影响集，旧结果不覆盖新版本）。债务 `OS108-D06-EXIT-FLOWS-BLOCKED` 关闭条件按此路径持有。

由发行与 C01 负责人核定选配清单、两代起止版本、候选命名与未关闭问题。未完成冻结前不发布或改默认入口。

### 2026-12-22 · stage: work · PLAN-108 r2 · Phase 2 · T-07/T-08 · 两条跨应用流程的补齐（r03 探针轮）

- **T-07 流程 1 · 产品改动**　① Explorer（`auto-explorer` 分支 `codex/os-108-explorer`，提交 `dc4605ad80efd36c5c5aa7662d4ec24be30627b8`）：右键菜单新增「在终端打开」（`CtxTerminal`），目录取所选项（文件取父目录，空取当前目录），安装态经 `process.spawn(["/run/current-system/sw/bin/ui-desktop","--launch-installed","term","--render-mode","independent",…,"--","--cwd",<dir>])` 拉起 AutoTerm；非安装态只提示。② AutoTerm（`auto-term` 分支 `codex/os-108-term`，提交 `e9f63d0e7e5a8a5debc27f095f0e427deb2f3d84`）：`app/src/back/db.at` 的缺省 shell 分支原以空 cwd 调 `engine_spawn_ex("", [], "")`，`--cwd`/`AUTOTERM_CWD` 在缺省 profile 路径被丢弃（首败：`autonix-term … --cwd <dir>` 启动后 shell 的 cwd 仍是用户主目录）；改为同样取 `config_spawn_cwd(profile)`。新包（同一交叉环境，宿主工具 `emit-aunix-a2r-app.exe` `b1dd1ea6…`）：Explorer 源 `612ef58d5c39…`、ELF `fa4f8266b371…`（331.7 s）；AutoTerm 源 `1e662030ea2e…`、ELF `f348fa363fdd…`（324.5 s）。
- **T-07 探针验证（r02 安装机，`~/d06probe` 包副本）**　Explorer 新包：右键「文档 空格」目录出现「在终端打开」菜单项（`r3-exp-ctx`）；点击后 `ui-desktop --launch-installed term … --cwd /home/d06test/d06probe/testdir/文档 空格` 拉起 AutoTerm，argv 逐字保留中文与空格。AutoTerm 新包以同一命令启动后：`autonix-term` 子进程 `/run/current-system/sw/bin/bash` 的 `cwd=/home/d06test/d06probe/testdir/文档 空格`（`/proc/<pid>/cwd`）。探针轮另见一次与改动无关的失败：探针包目录漏拷 `lib/libautoterm_core.so`（`cannot open shared object file`），补上即正常。**流程 1 的安装态完整取证（Launcher 点选→Explorer→AutoTerm 内 `pwd`/`ls`/`cat proof.txt`）待 r03 重装后执行**：探针期间 VNC 画面再次冻结（`captureScreen` 持续超时，`cosmic_idle` 两次尝试挂起被策略拒绝），无法经键盘在 AutoTerm 内取证。
- **T-08 流程 2 · 产品改动**　`auto-man` 分支 `codex/os-108-man`（基面 `f990b4c`，提交 `b7e8b80387d06cb5f48f04705d413aefb1996e86`）：① 新增命令行入口 `crates/auto-man-install-ui/src/bin/autonix-install.rs`（与 `auto install` 同一 `InstallService`、同一状态目录与任务；`catalog/inventory/plan/submit/run/task/tasks` 与 `install|update|uninstall <item> [--key]`）。镜像内原无任何可写软件管理入口：`auto` 与 `auto-man-install-ui` 都不在包内，`autonix-software` 只有只读 `list/show`。② `crates/auto-man-install/src/provider/nix.rs`：`nix profile add --profile <path>` 要求 profile 的父目录存在，首次安装报 `cannot read directory …/autonix/auto-install: No such file or directory`（首败，`provider_failed`）；`execute()` 现先创建 profile 父目录。交叉构建（Zig `x86_64-linux-gnu`，UI-251 交叉环境，`cargo build --locked --release`）：`auto-install-ui-host` 1,810,328 B `ec1af3031fc9…`、`autonix-install` 1,300,992 B `9382ef83582f…`。
- **T-08 探针验证（r02 安装机普通账户 `d06test`，`~/swprobe`）**　目录 `catalog.json`（`auto-install-catalog/1`，revision `os108-d06-software-1`：`hello` → `nixpkgs#hello`，user 范围，install/update/uninstall；`neovim-vim` → system 范围只读）。真实 Nix 2.34.9：`autonix-install install hello --key probe-hello-2` → `nix profile add --profile ~/.local/state/autonix/auto-install/profile nixpkgs#hello` exit 0，从 `cache.nixos.org` 取 `hello-2.12.3`，任务 `job_48e671a2…` `succeeded`，回读 `ownership=managed`、`version 2.12.3`；`profile/bin/hello` 输出 `Hello, world!`；`plan --op install --id neovim-vim` → `not_managed`「system-managed; this core writes the user scope only」；`update hello` → `nix profile upgrade … hello` exit 0 `succeeded`；`uninstall hello` → `nix profile remove … <store path>` exit 0「removed 1 packages, kept 0 packages」`succeeded`；`inventory` 回空。同一状态目录下 `auto-install-ui-host`（HTTP `127.0.0.1:17851`）`GET /api/health` 200、`/api/tasks` 读到上述同一批 `task_id`（CLI 与宿主桥共享任务身份），`POST /api/plan` 对 `hello` 返回新 `plan_id`。未使用 sudo、未触碰 `~/.nix-profile` 与 `/run/current-system`。
- **T-08 口径（如实）**　`apps/install-ui` 的界面目前只是静态视图（按钮仅改状态文本，不调用宿主桥，Man-007 归档时仅做过 `Xvfb` 渲染冒烟）；因此「经软件管理」在本候选由命令行入口 `autonix-install` 与同源的 HTTP 宿主桥完成，图形界面点选安装未实现，登记债务。镜像目录 `/etc/autonix/software-catalog.json` 为只读（`writable_install_supported=false`），本案随包提供独立的 `auto-install-catalog/1` 目录。D05-A 的 V-05（关窗后任务继续、崩溃重登对账）、V-07（热键不变）、V-08（只读主体零后台调用）在 r03 安装态按可执行项记录，未执行项不充通过。
- **D06 r03 离线包**　`os108-d06-r03.tar.zst` 139,114,203 B、SHA-256 `810068eb8c693e441b9ac92a1c3b487d35840adf862d5ed22400a7adf13b0f96`；索引 `d06.json` `473ca797476ec85ec9f825fe6c850c1825a0f88713bbd0786eab794b39f2d715`；35 个载荷文件（r02 的 31 + 软件管理 4 件，Explorer/Term 原位替换）、12 菜单、2 自启动；Counter、Notes、Launcher、os-config、宿主与工具身份不变。发行仓 `codex/os-108-distro` 提交 `70bc845ec7328b89aeee55a910b119200d80a37c`：`install-m35-release.py` 新增 `software_manager` 段校验（两枚 x86-64 ELF、目录与策略摘要、目录 schema/revision、菜单模板）并生成 PATH 包装 `bin/auto-install-ui-host`、`bin/autonix-install`（注入 `AUTO_INSTALL_CATALOG`/`AUTO_INSTALL_POLICY`）与菜单 `autonix-install.desktop`（`Exec=<out>/bin/autonix-install catalog`）；`check-m35-release.py` 同步；`test-m35-release.py` 16 项（+2：布局、漂移拒绝；1 skip）与 `test-m35-integrated.py` 通过；`m35-release.nix` 固定 r03 摘要。对真实 r03 stage 以发行安装器落盘并经 `check-m35-release.py` PASS（35 文件、12 菜单、2 自启动）。

### 2026-12-22 · stage: work · PLAN-108 r2 · Phase 2 · T-09 · r03 重装、两条流程、冻结重走与反控（V-01～V-05、AC-02、AC-05）

- **发行仓 r03**（auto-os-distro 分支 `codex/os-108-distro`，提交 `70bc845ec7328b89aeee55a910b119200d80a37c`）：`software/m35-release.nix` 改钉 r03 包 `810068eb…`/索引 `473ca797…`；`install-m35-release.py` 新增软件管理段（宿主与 CLI 写入 `libexec/autoos/bin/`，包装 `bin/auto-install-ui-host`、`bin/autonix-install`，目录与策略写入 `share/autoos/software/`，菜单 `autonix-install.desktop` 的 `Exec=<out>/bin/autonix-install catalog`、`Terminal=true`，安装后静态校验 `software_manager` 段）；`check-m35-release.py` 同段校验；`test-m35-release.py` 16 例（新增包布局与摘要漂移两例），本地 16 OK/1 skip，`test-m35-integrated` OK。WSL 门禁：`check-config` PASS、`test-config.py` 40/40、`build-iso` rc=0；ISO `aunix-26.05-x86_64-linux.iso` 4,426,297,344 B，SHA-256 `c9e0ed0f69d259f09a676f0c9a39520b675c8cd709d070fee4f0e0f35a19d0b8`。
- **空盘重装**（D06 VM，`d06test` 普通账户；抹盘后从 r03 ISO 经 Calamares 安装）：系统闭包 `/nix/store/cz2g3lkh611v0q01mcczaajdwqgybgv0-nixos-system-nixos-26.05.19800101.dirty`，发行输出 `/nix/store/jpbw72q9pl9d3f6md8zj6ki0ps5pkdim-autonix-m35-release`。**身份**（`r03_probe.py identity`，不用 sudo）：宿主与工具、35 个载荷文件、六款 source/ELF/manifest/release、软件管理四件、12 菜单、2 自启动、包装器与模式全部与 r03 索引一致（36/36 项）；**12 格**（`verify`，菜单 Exec 原样执行）rc=0 全 12；**自启动**两项 active；截图 `vm/shots/r3-boot-*`、`r3-cal-*`。
- **流程 1（Launcher → Explorer → AutoTerm，GUI 取证，截图 `r3-f1-01..08`）**：从应用菜单的已安装 Launcher 启动，键入 `exp` 回车启动 Explorer（`ppid` = launcher 进程）；在 `/home/d06test/测试 目录` 行的右键菜单点「在终端打开」，实际拉起 `ui-desktop --launch-installed term --render-mode independent … -- --cwd /home/d06test/测试 目录`（`ppid` = Explorer）；AutoTerm 子 shell 的 `/proc/<pid>/cwd` = `/home/d06test/测试 目录`。终端内键入 `pwd` → `/home/d06test/测试 目录`，`cat proof.txt` → `flow1 proof 中文`，`cp proof.txt out.txt` 后经 SSH 核对 `out.txt` 存在且内容一致。**AC-02/C05-A 目录链在安装态闭合。**
- **流程 2（经软件管理安装、更新并卸载用户范围 Nix 软件，普通用户、不用 sudo；收据 `auto-os/r03/flow2.txt`、`flow2-ro.txt`）**：入口与菜单同一包装 `/run/current-system/sw/bin/autonix-install`。目录 `hello`（`nixpkgs#hello`，user 可写）、`neovim-vim`（system 只读）。预装项：`plan --op install|uninstall --id neovim-vim` → `not_managed`（"system-managed; this core writes the user scope only"）。`install hello --key flow2-install` → `nix profile add --profile ~/.local/state/autonix/auto-install/profile nixpkgs#hello` exit 0，任务 `job_0fb5857c…` `succeeded`，`profile/bin/hello` 输出 `Hello, world!`；`update hello` → `nix profile upgrade` exit 0（`job_048c4bae…`）；`submit --detach` 后 `run` 卸载 → `nix profile remove` exit 0（`job_19eb866b…`），profile `bin/` 为空、inventory 回空。HTTP 宿主桥 `auto-install-ui-host`（:17851）读到同一批 `task_id`（CLI 与桥共享任务身份）。**拒绝**：只读策略主体（cred `ro`，仅 `search`）对 `POST /api/plan … uninstall` → denied；错误 `interface_version=auto.install/9` → `invalid_schema`；未知 cred → denied。
- **六款与 RQ 回位**（`probe-launch.json`、`probe-rqcycle.json`）：counter/notes/config/launcher 的 independent 与 rq 模式 rc=0、进程存活；RQ 循环：AutoTerm rq 接管自启动宿主（`host=1357`），关闭全部 rq 窗口后宿主自行退出，launcher 与 config 的 rq 各自拉回一个新宿主、关窗后退出（rc=0，48.26 s）。桌面截图 `r3-apps`。
- **冻结记录 r03 与门禁**：`docs/reports/plan-108-freeze.json` 重生成为 `candidate: d06-r03`（生成器 `tools/make_freeze_r03.py`，新增 `software_manager` 段；Explorer/Term/Auto-Man 源提交更新为全值）。门禁 `scripts/check_d06_candidate.py` 补软件管理段（载荷 ≥31、`software_manager` 形状、阶段内软件管理校验、x86-64 ELF 头按字节比较、软件菜单 Exec 为目录包装）。原件全量核对 rc=0：`rollback: 22 D04 inputs match SHA256SUMS`，`apps 6, payload_files 35, index_sha256 473ca797…, checked [stage, pack, iso, distro, rollback]`（`auto-os/r03/gate-r03.txt`）。首次误传系统闭包名被门禁以 `unexpected installed output name` 拒绝（门禁按设计工作），改传发行输出名后通过。
- **反控（`tools/t03_controls_r03.py`，隔离副本，原件不写）**：10/10 拒绝——原 7 例（缺自启动、声明服务、旧代包文件、旧代包自洽索引、错误架构、改锁、缺回退输入）在 r03 上重放，新增 3 例：删除 `autonix-install`（`stage file set differs` / 安装器 `file set differs`）、`auto-install-ui-host` 改 AArch64 并自洽重索引（`software manager binary is not x86-64 ELF64`）、软件菜单 Exec 改为桥宿主（门禁以索引摘要不符拒绝）。原件在反控后仍 rc=0。收据 `auto-os/r03/t03-controls-r03.json`、`controls-r03.log`。
- **观察（如实记录，未充通过）**：① 流程 2 的"经软件管理"由命令行入口 + HTTP 宿主桥完成；`apps/install-ui` 的图形界面仍是静态视图（按钮不调宿主桥），图形点选安装/卸载未实现，登记债务。② 流程 1 中 AutoTerm 窗口标题显示「启动器」（经 Launcher→Explorer 链拉起时继承 Launcher 标题），仅标题、功能正常，登记债务。③ D05-A 的 V-05（关窗后任务继续、缺源重登对账）与 V-07（热键不变）在 r03 安装态**未执行**，V-08 的只读主体零后台调用已执行并拒绝。④ ISO 仍在本机 WSL 构建（`OS108-ISO-BUILD-ENV-WSL`）。

### 2026-12-22 · stage: review · PLAN-108 r2 · Phase 2 独立复审（T-09，AC-02～AC-05）

- **记录**　`docs/reviews/plan-108.md` 文末「Phase 2 独立复审」，结论 **通过（附注记）**；T-05 的 conditional / blocked 解除。
- **现场复核**　门禁对 r03 原件全量重跑 rc=0（两次：冻结记录改指 auto-man `fab61ef` 前后）；反控 10/10；发行仓 `test-m35-release.py` 16 OK/1 skip；安装机 35 个载荷摘要 + 软件管理四件对 r03 索引逐项一致，安装态索引与包内字节相等；auto-man rustfmt 提交后重建的 ELF 与包内逐字节相同（包与 ISO 不变）。既有问题如实列出：`auto-man-install-ui` lib 的 `unused imports` 警告与 `plan008_windows_winget` 3 例失败在基面 `f990b4c` 即存在，非本案引入。
- **发现**　F-4（中）`auto-explorer` 主线同期并入 PLAN-013 双窗格改动，`dc4605a` rebase 在右键菜单段冲突，已中止、未改动任何一方——Explorer 提交**留在分支 `codex/os-108-explorer`，未并入主线**，债务 `OS108-EXPLORER-HANDOFF-MERGE`；F-5（中）`OS108-INSTALL-UI-STATIC-GUI`；F-6（低）`OS108-TERM-TITLE-LAUNCHER`。
- **债务**　关闭 `OS108-D06-EXIT-FLOWS-BLOCKED`、`OS108-C05-EXPLORER-TERM-HANDOFF`；保留 `OS108-HANDOFF-OS109-OPEN-ITEMS`（候选改 `d06-r03`，V-05/V-07 未执行具名）、`OS108-LAUNCHER-API-COMMENT`、`OS108-ISO-BUILD-ENV-WSL`；新增上述三条。

### 2026-12-22 · stage: review · PLAN-108 r2 · T-06（部分：报告与合并；归档待 Explorer 并入主线）

- **已合并到主线**　auto-os-distro `70bc845`；auto-term `e9f63d0`；auto-man `fab61ef`（`b7e8b80` + rustfmt，ELF 与 r03 包内逐字节相同）；auto-os `4bc8ea2`（门禁 + 冻结记录 `d06-r03`）与 `4865737`（簿记）。
- **未合并**　auto-explorer `dc4605a` 留在分支 `codex/os-108-explorer`（主线已含 PLAN-013 双窗格改动，rebase 冲突后中止）；债务 `OS108-EXPLORER-HANDOFF-MERGE`。
- **报告**　`docs/reports/plan-108.md`。
- **归档决定**　`archived` 为终态，在一处产品提交未入主线时不归档：计划置 `reviewed`，保留 auto-explorer 专树与分支，其余专树按守卫流程移除。并入主线并复验流程 1 后再归档并关闭 T-06。
- **清理对账（2026-12-22）**　11 个专树逐个 `wt-guard` clean 后移除（auto-os、auto-os-distro、auto-launcher、auto-ui、auto-web、auto-get、auto-os-config、auto-down、auto-term、auto-man、auto-lang），5 个已合并分支删除；保留 `.wt/os-108/auto-explorer`（guard clean）。本计划命令与日志实际用到的输出目录对账：`plan-artifacts/plan-108/`（唯一暂存区）、WSL 内 r03 构建树、VM 目录（位于同一暂存区）；未发现其他盘符的散落目录。已删除 r01/r02 两轮构建树（auto-ui r01/r01-probe/r02-launcher、auto-os/r01、auto-term/r01、r01-probe、auto-os-config r01/r01-probe、auto-os-distro r01/r02）、r01/r02 ISO 与反控工作副本，目录由约 130 GB 降至约 50 GB。**具名持有**（已登记 `.retention/policy.json` scope `plan-108`）：① r03 ISO 与 r03 离线包（待 OS-109 与 PLAN-1418 签收）；② r03 安装 VM、`auto-ui/r03` 交叉构建环境、`auto-man/r03`、r03 收据与 `tools/`（待 Explorer 提交并入主线后重出包复验流程 1）。VM 已正常关机保留。

### 2026-12-22 · stage: merge · PLAN-108 r2 · T-06 · 归档（用户裁定）

- **裁定后的合并尝试**　用户告知 PLAN-013 已归档后，把 `dc4605a` rebase 到 `auto-explorer` 主线 `0b3152a`（`9601bfe`：三处窗格右键菜单各加「在终端打开」，逻辑不变）。从主线打 Aunix 包失败：PLAN-013 的源码使用了 rust-ui 发射器与 A2R 运行时不支持的写法——探针应用留在 `src/front/`（并入入口 crate，183 错）、`json.stringify`、`json.parse` 结果的动态字段直接作数值、窗格 `col` 的 `onfocus`、输入框事件绑定。源码内绕写（方案 A）做到第四类时已开始改产品行为（删除 `onfocus` 即丢窗格焦点跟随），停止。
- **用户裁定**　先归档 OS-108；Explorer 以 r03 的源提交 `dc4605ad80efd36c5c5aa7662d4ec24be30627b8` 为准（标签 `os-108-explorer-r03-source`）；发射器缺口登记债务并**在 auto-ui 立计划**（不在 auto-lang）。
- **处置**　债务 `OS108-EXPLORER-HANDOFF-MERGE` 改写为 `OS108-EXPLORER-A2R-EMITTER-GAPS`（owner auto-ui，含复现、现场与关闭条件）。`auto-explorer` 分支 `codex/os-108-explorer` 保留不并入：`9601bfe`（已 rebase 的「在终端打开」）、`981ea23`（探针应用挪到 `tests/probes/` 并改测试路径）、`886dabe`（未完成的迁就性改写，仅供参考，不得直接合并）。
- **清理**　全部 OS-108 专树（含为本次构建临时重建的 7 个只读兄弟与 `auto-explorer`）`wt-guard` clean 后移除，`.wt/os-108` 组目录删除；已合并分支删除。`plan-artifacts/plan-108`：删除安装 VM（约 28 GB）。**失误如实记录**：前次 `systemctl poweroff` 未带 sudo 未生效，VM 实际仍在运行，本次先删了它的多数文件才发现；随后经 sudo 关机（VM 正常退出）再删除余下文件，VM 已不可用也未再需要、`auto-ui/r03` 交叉构建环境与 `auto-man/r03`（原先为 Explorer 并入后重出包持有，裁定后不再需要），保留具名持有 r03 ISO 与 r03 离线包（待 OS-109 与 PLAN-1418 签收）、r03 收据与 `tools/`；`.retention/policy.json` 已刷新。
- **结论**　AC-01～AC-05 闭合；候选 `d06-r03` 为 D06 终版冻结候选；计划归档。
