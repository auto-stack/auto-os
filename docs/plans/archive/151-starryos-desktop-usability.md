---
roadmap_id: K-03B
plan_id: PLAN-151
status: archived
feature_name: starryos-desktop-usability
author: [Codex]
created_at: 2026-12-28
updated_at: 2026-12-28
plan_revision: 2
lead_repo: auto-os
depends_on: [PLAN-144]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release, auto-os-distro/starryos]
current_step: 9
total_steps: 9
---

# [PLAN-151] StarryOS 上的日常桌面操作与跨重启保存

## 0. 变更摘要

2026-12-28，T-09 同步时发现远端已用 147 归档 [ACS-04](147-acs-install-entries.md)。在主检出用 `scripts/new-plan.sh` 取号 150。等候期间远端又归档 [ACS RC2](150-acs-v06-rc2-four-end-sync.md)，同步后按同一脚本登记为 **PLAN-151**。本计划 K-03B 的旧号 145、147 和 OS-147 只用于追溯原实验、复审与提交。r2 验收、实现、复审结论及既有工作树不变。

2026-12-28，K-03B 初次取号 145。执行期间远端已归档 [ACS-20B](145-acs-composite-text-surface.md) 和 ACS-07，重新按脚本登记为 PLAN-147。测试文本、原始产物、历史回执及代码头部注释中的 145 指本实验原编号。验收和任务不变。

用户授权在原 PLAN-143（现 PLAN-144）归档推送后推进 K-03B。先在独立实验盘跑通自动启动、普通用户桌面和真实菜单，再核对窗口操作、落盘和装配。此计划独立登记、实施和复审。

## 1. 目标

从冷启动进入可操作的桌面。点开 Launcher，写一篇笔记，切到 Explorer，再用 AutoTerm 执行命令，改一项桌面设置。正常关闭后再次启动，原用户还能看到笔记和设置。

## 2. 架构方案

继续使用 K-01 StarryOS 与 Weston，复用上一轮冻结的应用和 RQHost，隔离系统启动与用户进程。以持久写层代替临时快照。Shell 通过已安装入口请求真实应用。分开核验宿主、启动器、实际 ELF 与可见窗口。先保留开发构建对照，再验证可重复装配的会话包。

## 3. 技术栈

Windows、WSL Ubuntu-22.04、QEMU/KVM q35、x86_64 UEFI、VirtIO GPU、Alpine OpenRC、Weston DRM/pixman、Wayland、AutoUI、D06 r05、Python 3、Rust stable 离线增量开发构建、debugfs 和 QMP。

## 4. 需求分析与背景调查

- [设计 06](../../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)和[路线](../../roadmaps/autoos-kernel-ports.md#k-03b)将 StarryOS 桌面和自有合成器输出拆开验收。zCore 桌面、完整 Aunix 启动登录与跨架构另行安排。
- [前序归档](144-starryos-desktop-session.md)与[报告](../../reports/plan-144.md)证明 root 会话内的操作和服务重启。[已知限制](../DEBTS.md#starryos-session-143)包括缺少内置 Shell 入口、图标占位、默认窗口超出输出、标题继承和用户所有权未验证。
- [原始会话入口](../../../experiments/starryos/session/README.md)使用一次性镜像。来宾 OpenRC 的 starry-autorun 可执行 /test_runner.sh。冻结桌面宿主提供 DesktopOptions.ace_launcher，安装态 Launcher 读取独立菜单并直接派生子程序。两条入口的父子关系不同。
- 用户授权 auto-os 与 auto-os-distro 在 os-147 组内共同实施，两个分支均为 plan-147-dev，只做本地提交，不推送。主检出有其他开发者的未跟踪文件。只读使用 K-01、[冻结索引](../../reports/plan-109-freeze.json)、原实验目录 os143 和源码快照。不得覆盖上游、重签发行源或改写其他仓正在使用的产物。

- [发行仓](../../../../auto-os-distro/README.md) 基面 `936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77`。原 D06 校验器限定 35 件，未列入新增宿主及会话菜单。新增独立 StarryOS x86_64 装配目标，仅使用冻结 r05 为上游依赖，现有 Aunix、D04、D06、NixOS 及 ISO 入口保持原样。两个仓的实施树分别位于 `D:/autostack/.wt/os-147/auto-os` 和 `D:/autostack/.wt/os-147/auto-os-distro`。

## 5. 详细设计

1. 在 experiments/starryos/usability/ 增加制备、启动与取证入口。核对来源、磁盘及组件摘要，私有复制后装入会话。每个实验独立目录，保留启动失败。两次启动共用同一可写盘，新建 QEMU 进程和运行目录，不重复写入用户内容。
2. 系统负责设备、Weston 与权限初始化。用户 auto 拥有 HOME 和权限 0700 的运行时目录。以非零 UID 运行 Shell、RQHost、业务应用和设置服务。核实进程、socket、持久文件属主。串口仅诊断、取证与安全关机。保留隔离网络，实验自动登录不等于正式身份认证。
3. 使用已有发行菜单、工具和校验，禁止按外部字符串拼 shell 命令。显示已安装入口，补齐主题资源，按实际扫描输出检查标题和视口。保留独立窗与 RQ 窗差异，逐个记录启动、关闭与失败回收。
4. 以进程树、屏幕变化、可读数据、退出状态共同判断。真实关机前同步文件系统。首次捕获与重启回读之间不得用脚本重建笔记或设置。记录冷启动全程与各动作耗时，失败保留最早异常和对照。
5. 汇集可重复装配的入口、清单和依赖。若仍需额外实验工具，或正式发行变更依赖跨仓授权，保留缺口及证据，AC-05 不得判通过。

6. auto-os 负责来源核对、K-01 干净 Alpine 底盘及离线运行时、桌面和 QEMU 引导。发行仓负责独立的 StarryOS 会话包、外部锁定摘要、校验安装和空目标重建。统一索引覆盖底盘、EFI、固件、运行时、桌面、原 RQHost、六应用、菜单、图标与启动服务。拒绝额外或缺失的组件、链接、重复路径、错误权限和篡改。部署不读取 os143 会话盘，不从手补目录加载 Shell。独立目标为本地离线候选，不发布或声明签名。
7. 对 Dock 冷启动读值、应用高亮和屏幕实际位置分别取证。能在两个授权仓修复的部分在本轮处理。若需重编第三仓产品，记录证据，保留未结项。

### 规范增量

SD-01 · `auto-os-distro/README.md` 的 StarryOS 目标和 `auto-os-distro/scripts/starryos-session.py`。原先没有独立交付入口，新增受摘要约束的离线包、校验及私有安装目标。对应 AC-05。现有 D06 发行协议、用户登录契约均不变。按实测更新设计 06、K-03B 状态和会话债务，不改旧规范索引。

## 6. 测试设计

下列检查登记时均未执行。work 负责制备、实测和记录，review 独立复核，merge 核对受影响回归、子模块体检与交付。

| 编号 | 操作和预期 |
|---|---|
| V-01 | 在新实验目录以 python3 -B 运行制备检查，分别拒绝错误摘要、重复目标、越界输入及不在安装清单的应用。核对原盘不变。 |
| V-02 | 用 boot.sh 冷启动；登录前不发串口命令。取桌面截图，核实用户、XDG 权限、服务、显示与监听；观察启动失败及重入时有无多套会话。 |
| V-03 | QMP 点击真实 Shell 入口，Launcher 再开 Notes 和 Explorer。验证启动链、标题、图标和初始视口，核对两种窗口的聚焦、切换、移动、调整大小、最小化、恢复、最大化与关闭。 |
| V-04 | 在 Notes 键入本轮唯一标题和正文并保存，切至 Explorer 筛选。通过 AutoTerm 运行真实 PTY 命令并核对输出。通过设置服务保存非默认值并验证回读。 |
| V-05 | 逐窗退出并核对残留，sync 后关机。以同盘新进程冷启动，确认用户、Notes 可见内容、设置值和文件属主，保留启动及退出日志。 |
| V-06 | 从清单在空目标重建可交付会话，核对 Shell 与 RQHost 自带入口并重复 V-02～05，拒绝未登记补件。从干净源制包两次核对同一摘要，安装只给冻结候选、K-01 主机工具和空目标。记录完整耗时和原件不变。 |

单个新增自动化用例含准备、子进程和清理至多 10 秒。构建和制盘单列，手动来宾会话按完整经过时间记录，不以拆分规避限时。复用 [K-03A 制备测试](../../../experiments/starryos/session/test_prepare.py)，测试体不构建。统一验收与其制备前检查整机占用。

## 7. 验收标准

- AC-01 · 来源可追溯、原盘不变。系统自动拉起一套可交互的非 root 用户桌面，权限、失败及清理可核对。V-01、02、05。
- AC-02 · 桌面实际入口与安装清单一致，能点击启动 Launcher 及应用。图标可辨、标题正确、默认窗口不被输出裁切。V-03。
- AC-03 · 两种窗口的焦点与窗口管理均有画面、输入与进程证据。关闭一个窗口后另一窗口可继续，末窗无孤儿进程。V-03～05。
- AC-04 · 同一用户完成业务链，第二次冷启动可读回笔记与设置，未重放写入。V-04、05。
- AC-05 · 同一正式装配和校验覆盖 Shell、RQHost、菜单与应用，新盘复现实测无需手补。报告明确失败边界及未验证项。V-01、06。

## 8. 执行步骤

- [x] T-01 work · 固定来源、制盘和隔离启动路径，验证拒绝错误输入。AC-01。
- [x] T-02 work · 接 T-01，验证 OpenRC 自启、非 root 会话、权限及失败回收。AC-01。
- [x] T-03 work · 接 T-01，接通 Launcher 与安装应用入口、资源、标题、输出。AC-02。
- [x] T-04 work · 接 T-02、03，实测独立与 RQ 窗口操作、应用退出、会话清理。AC-03。
- [x] T-05 work · 接 T-02、03，完成业务链及同盘二次冷启动，回读笔记和设置。AC-04。
- [x] T-06 work · 接 T-01～05，以正式装配重建并复验，核对清单及未登记补件。AC-05。
- [x] T-07 work · 接 T-06，汇总复跑说明、实测报告、债务及路线影响。AC-01～05。
- [x] T-08 review · 接 T-07，独立终审并逐项判定。AC-01～05。
- [x] T-09 merge · 接 T-08 通过与交付授权，核对闸门、合入、归档及清理。AC-01～05。

## 9. 复审记录

- 2026-12-28 · `stage: merge` · **PLAN-151 r2 · 9/9** · `archived` → `cleaned` · `outcome: pass`。归档提交 `d5aabb8cc502502f048979ee3734c9752cd6ba7e` 和发行仓 `99b075d4aa540b60b8dc219141125db6d74b2afe` 已分别推送并以远端 main 核对。归档后复核 144 条链接、34 个锚点、任务数、21 个实现及测试文件和 105 份原有未跟踪文件通过（1.434701 秒）。保留上游 ACS 的历史编号与两次归档。
  - 先核对两树状态和本地、远端祖先，分别执行 Bash 与 PowerShell 的 wt-guard，清理两棵实施树、已合入分支及空组 os-147（1.692076 秒）。逐字节比对 r01、r02 两份候选分别耗时 5.109884、7.494488 秒。保留每版 B 包、实测盘及收据，清除重复 A 包和未启动的复审用盘，共 12,398,854,200 字节。保留登记 `os-151` 绑定 Windows 的 plan-145 和 WSL 的 os145，由 AutoOS 装配与 AutoUI 维护，待 Dock 高亮和动态更新、末窗退出分类及矛盾回执校验通过后解除。登记复核 0.096097 秒。

- 2026-12-28 · `stage: merge` · **PLAN-151 r2（终审时为 147）· 9/9** · `prepared` → `landed` → `canonical_verified`。用户授权同步、合入、归档与推送。保留上游两次 ACS 归档并按脚本重新取号。auto-os `61e5ce3bdec64994ec04e65812f0ab1fe0a993a4` 和 auto-os-distro `99b075d4aa540b60b8dc219141125db6d74b2afe` 均快进至 main。AC-01～05、SD-01 通过。[交付与实测](../../reports/plan-151.md#t-09-合入记录)含提交映射、核账计时和边界，另见[终审](../../reviews/plan-151.md)和[装配](../../../../auto-os-distro/docs/plans/OS-151.md)。
  - 子模块终检 4.102876 秒通过。整机占用观察 5780.598 秒，未并行启动测试。21 个文件、冻结输入和日志与终审相符，复用空闲时实测的 Python 58/58、Rust 10/10（联合 7.412952271 秒）、两次冷启动与实盘安装，本轮未重跑。落地核对 0.720634 秒。未签名发布镜像。归档及清理另记回执。

- 2026-12-28 · `stage: review` · `review_scope: final` · **PLAN-147 r2 · 8/9** · `outcome: pass` · `next: merge T-09 待交付授权`。独立复审人 Codex `/root/independent147`，批准稿 `f049c0c`、交接 `0e5a35a`。AC-01～05、V-01～06 与 SD-01 通过。[独立终审](../../reviews/plan-151.md)绑定 auto-os `4d6d85bb3d58104312f7fd4eabf47c07f474cdb1` 及 auto-os-distro `37dc93d28643cff37882d75851a325ef19a50265`。实施分支另有纯文档提交，终审 `be0a16ff4e9f`，验证缺口[台账](../DEBTS.md#starryos-usability-151) `af2e3d2419aa`。
  - 整机等待 1885.713 秒，八组 Python 58/58、Rust 10/10 统一重放 7.412952 秒，无跳过。启动记录复核 0.388 秒，发行校验 12.399 秒、独立空目录安装 23.360 秒另计。复用 r8、r9 的 46 帧及原始会话，未重启 QEMU。退出校验会放过三类矛盾记录，人工核对原始 PID、信号及关闭回执后确认实测日志一致。Dock 高亮、即时切换和末窗 HostLost 仍待处理。未合入、归档或推送。

- 2026-12-28 · `stage: work` · **PLAN-147 r2 · 7/9** · `outcome: pass` · `next: review T-08`。T-06、T-07 完成，V-01～06、AC-01～05 的工作阶段证据齐全。主计划基面 `f049c0c`。实施树为 `D:/autostack/.wt/os-147/{auto-os,auto-os-distro}`，均为 `plan-147-dev`。auto-os 代码 `51774c4`、`ace957a`、`3cf387f`，报告与交接 `4d6d85bb3d58104312f7fd4eabf47c07f474cdb1`。发行仓原候选 `771925c`，最终锁定 `37dc93d28643cff37882d75851a325ef19a50265`。K-01、冻结 AutoUI `9263a5d`、D06 r05 输入与版本见实施树的 `docs/reports/plan-151.md`、`experiments/starryos/usability/README-desktop.md` 和发行仓 `docs/plans/OS-151.md`。两个实施树均为本地提交，未合入或发布。
  - r01 的同盘核对通过，r7 画面仍有两枚首行图标被遮挡。补充真实绘制与命中区反例，r02 保留自定义布局，默认图标全部可见。保留 r01 故障对照。固定宿主复装两份 r02 归档，cmp 相同，SHA-256 `5b5d672d7f7d5dd01064cb0b711be6d665a2e983aefcdb5ebce96381e9360df3`。制包 21.521、25.066 秒，比较 3.001 秒，校验 6.169 秒，安装 17.429 秒。563 项归档、559 件盘内回读。Windows 原始证据及离线包在 `D:/autostack/plan-artifacts/plan-145/{r02,r8,r9}`，WSL 原件在 Ubuntu-22.04 `~/os145`。
  - r02 全部八组 Python 58/58 通过，外层共 5.194153 秒。依次为 test_prepare 0.229、test_image 0.198、test_guest 3.203、test_input 0.684、test_candidate 0.274、test_starryos_sources 0.248、test_starryos_disk 0.174、test-starryos-session 0.173 秒。Rust dev 增量 2.279540 秒，最终测试制备 2.172813 秒，枚举 0.001618 秒，执行 0.079722 秒，含调度 0.081370 秒，10/10 通过。新增用例均在 10.000 秒内。两个版本的逐例断言、耗时、定向测试及环境见上述报告和宿主说明。两仓变更格式、67 条文档链接和 r6～r9 证据复核 0.165510 秒。
  - 用户选择等待整机空闲。等待与运行分开记录。r8、r9 依次运行 154.921、58.478 秒，含手动操作，另有约 57 分钟等待重启准入。两轮均自启，UID 1000，双窗口路径、六应用和同一 QCOW2 的 46 帧已核对。跨重启审计 0.181 秒，原笔记、终端文件、设置摘要和属主相同，Dock 实际置顶且不遮挡。设置页初始高亮仍为底部，运行中不即时移动，末窗 HostLost、登录和布局边界保留在实施树 DEBTS。T-08 独立复审和 T-09 交付闸门未执行，不推送。

- 2026-12-28 · `stage: new` · PLAN-147 r2 · **5/9** · `outcome: pass` · `next: work T-06`。用户在本轮明确授权扩到 auto-os-distro、新增独立 StarryOS 目标。保留 r1 既有验收，新增 SD-01、V-06 重建约束和跨仓职责。原 T-01～05 证据仅属原实验轮，T-06 仍须在新装配完整复验。继续本地实施，未授权合入推送。

- 2026-12-28 · `stage: work` · **PLAN-147 r1（原 145）· 5/9** · `outcome: blocked` · `next: T-06`。远端 `360b1ed` 已含前序交付回执 `8def036` 与两个 ACS 归档。脚本重新取号 147，保留 ACS 两套原件。当前共享计划基面 `943a55785396c03a9830a9bc462d52ab3d1d8801`，§1～8 除进度勾选外与原批准方案相同。当前实施树 `D:/autostack/.wt/os-147/auto-os`，分支 `plan-147-dev`，提交 `99df6f16eab54c45cefe8429d50d70ddc52ea82b`。后续以此为准。报告为该分支的 `docs/reports/plan-151.md`，债务锚点 `starryos-usability-147`。下方保留原实验回执。
- 变基和移动前后双重守卫通过。19 个实施文件对齐，所有非文档文件逐字节一致，56 个本地链接和 11 个锚点通过。Windows 留底 r4/r5 用新路径复核 0.224 秒。登记 `os-147` 仍使用原目录 `D:/autostack/plan-artifacts/plan-145`、WSL `~/os145`。原提交、制备输入及日志均保留。未提交工作 145 份再次逐项核验，未暂存或推送。

- 2026-12-28 · `stage: work` · PLAN-145 r1 · **5/9** · `outcome: blocked` · `next: T-06`。实施树 `D:/autostack/.wt/os-145/auto-os`，分支 `plan-145-dev`，实施基面 `d3f273fa464fcd2422a2b7eb74f712c12ff1adc1`，当前 `50fb7689400f661fdc09ea11988dd2bcbb2b66a6`。实测、复跑和台账见实施树的 `docs/reports/plan-151.md`、`experiments/starryos/usability/README.md`、`docs/plans/DEBTS.md#starryos-usability-151`。尚未合入或推送本计划。
- **T-02～03 / AC-01～02**　d2 r3 同盘回读成功，83.067 秒。d3 采用修复版用户脚本 `83292c61` 和宿主 `b9a4ee5f`，制盘 36.388 秒，底盘摘要 `65a1c0a1227945d048b24a9bc19e3f0dd1eaa8c3c90e6b806e790ba8eb38d261`。开发构建依赖来自 PLAN-144 的私有离线导出，源清单 `cdb74928`。增量构建 25.642 秒、测试制备 3.222 秒。脚本拒绝错误权限和重复启动。Weston 保持设备权限，UID 1000 运行桌面、业务与服务。启动器 267/269 依次执行 286/288、380/381、418/420，校验器 PID 与适配层 exec 一致，分别显示备忘录、文件管理器、终端。六快捷方式均可见，Counter 及设置改排第二列。原始安装菜单和包不变。
- **T-04～05 / AC-03～04**　手动来宾 r4 全程 332.743 秒，r5 为 91.679 秒。r4 的独立窗与 RQ 窗都验证聚焦、切换、移动、拖放缩放、最小化、恢复、最大化与关闭。Notes 关闭后 Explorer 刷新并筛到 proof.txt。自动进入真实 PTY 的用户会话，设置页点击 bottom 再 top 后 API 和文件一致。r5 先查摘要与服务，再双击读到 starry145b、secondboot。两轮笔记库、设置、终端文件均为 1000:1000、0600，摘要分别为 `626747d2`、`58ff5c56`、`e9828408`，重启前后一致。**只确认设置持久值**，重开 GUI 仍选底部，任务栏未上移。r4 活跃 RQHost 自然退出 0，末窗客户端 HostLost 另记。r5 空闲 RQHost 仅有一行监听记录，受控 TERM 143，命中 K03B_RQ_IDLE_STOP，两次 K03B_CLOSED 均 0。r4 首个合并点击未建笔记，以 persist.png 为准，r5 首次截图早于应用首帧，以 readnote.png 为准。
- **定向复核**　制盘 `test_image.py` 4/4 最终 0.239 秒，监督 `test_guest.py` 6/6 外层 3.445 秒（duplicate 0.019、unsafe_runtime 0.014、session 0.674、rq_exit 0.430、idle 0.868、stuck 1.281）。QMP `test_input.py` 9/9 外层 0.559 秒，逐项 0.001～0.064 秒。宿主 8/8 共 0.035 秒，最长 0.016 秒，逐项见实施树 README-desktop.md。重启复核工具初版将保存前空库和保存后的摘要要求相同，r2 失败 0.353 秒。改为写入轮取最后一次、只读轮要求每次都一致，r2/3 和 r4/5 分别通过 0.061、0.555 秒。四个反例换盘、换库、错误回收、关闭失败均拒绝，各 0.058、0.016、0.012、0.012 秒。五轮的 99 帧和原始记录共 159 件已复制到本机登记目录，SHA256SUMS 复核含复制 1.671 秒。运行均已关闭。
- **T-06 / AC-05 预检未满足**　现有 `scripts/check_d06_candidate.py` 只读验证冻结 r05 的 35 件、6 应用通过（旧脚本 WSL 跨盘 11.423 秒，Windows 原生 0.962 秒）。0.271 秒清单比对证实 d3 所用的额外宿主和六份会话菜单均未列入正式候选。前序 r1 的原发行工具缺内部 Shell 入口。需在 auto-os-distro 装配流程中生成包含桌面、菜单、资源和依赖的新候选，然后在干净目标验证 V-01、02～06，保留原 r05。当前授权范围内未修改来源仓或另立发行冻结版本。Windows 观察到其他仓测试和构建，仅做定向工作，未启动统一验收。T-06～09、独立复审及合入闸门均保留。

- 2026-12-28 · `stage: work` · PLAN-145 r1 · **1/9** · T-01 通过。实施基面 `d3f273f`，提交 `825fcf3`、`b73703e`、`119eab8`。只读来源 PLAN-144 的 `~/os143/d2/session.img`，制盘后重算 23.032 秒，SHA-256 仍为 `2b797df9aeb354765bd9365b2f178e4c7d03885fe28aa5bf29f377f5c97f4ba4`。冻结 r05 的六份 pac、前端入口、主题及位图共 40 项，按 Git 对象导出 0.759 秒。隔离目录 Windows `D:/autostack/plan-artifacts/plan-145`、WSL Ubuntu-22.04 `~/os145`。V-01 `test_image.py` 4/4（摘要、输出重用、越界、清单 0.021732、0.005807、0.000204、0.005792 秒，外层 1.780 秒），宿主 5/5 含未知 id 和菜单篡改，合计 0.037541 秒。QMP 离线 `test_input.py` 9/9 共 0.211 秒，最大 0.140 秒，初版文件打开参数错误已修正。
- T-02～05 进行中。d1/d2 制盘单调钟 32.703/30.045 秒。首次对照 r1 手动会话 127.794 秒，自动启动 UID 1000，拒绝重入，旧入口 11 图标。未开 RQ 窗的空闲宿主受控终止 143 触发 `K03B_CLOSED rc=1`。不抹除失败。d2 使用中间版用户脚本 `def94717`，原菜单及新宿主 `4678553f`，r2 手动会话 293.576 秒。六图标，Shell 220 → RQ Launcher 258/261 → Notes 331/333、Explorer 419/420。经桌面直接打开 AutoTerm 461/462，PTY 463。记录 `~/os145/r2/{serial.log,events.jsonl,actions.jsonl}`。设置 PUT 在真实 PTY 交互执行，桌面、RQHost、Weston 收回均 0，配置服务由监督进程 TERM 收回 143。已发现 Launcher 派生标题继承和末项图标遮挡，另盘验证。

- 2026-12-28 · `stage: work` · PLAN-145 r1 · **0/9** · 开始 T-01。批准基线 §0～8、10 为 `fe9f07c58c7515260fa590ef81d858b563eba52a`，全文 SHA-256 `5919ef149da8132bd6f1a1bfbb4db6b208b211c2b5c939839bb013d105f90def`。共享计划在主检出，实施树 `D:/autostack/.wt/os-145/auto-os`，分支 `plan-145-dev`。

- 2026-12-28 · `stage: new` · PLAN-145 r1 · **0/9** · `outcome: pass` · `next: work`。用户授权推进 K-03B。前序归档清理回执 8def036。工作范围为本仓，未授权本计划合入推送。

## 10. 待澄清事项

本轮已确认新增独立装配目标，保留原有发行包。正式发布及改动其他产品来源仓另议。
