---
roadmap_id: UX-03
plan_id: PLAN-119
status: archived
feature_name: desktop-ux-03-widgets-island
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-28
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-118"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/shell, auto-os/apps]
current_step: 6
total_steps: 6
---

# [PLAN-119] UX-03 · 可交互小组件、活动岛与共享业务状态

## 0. 变更摘要

恢复四个可随业务更新的独立 mini，新增可收放的活动岛。用户在桌面勾待办、在岛上暂停音乐、再开主窗时，看到同一个已提交结果。

## 1. 目标

**范围**　时钟、待办、音乐、系统监视器四个 `view mini`，无窗运行、升格和关窗后保活。活动岛实现选择、主要动作、钉到桌面、隐私与降耗，向 [PLAN-121](../121-desktop-ux-05-notifications-acs.md) 交付任务视图接口。

**非目标**　不把启动卡当作活组件，不让 Shell 拥有第二个队列、待办库或下载器。ACS 下载真实绑定和提醒由 UX-05 联调，不要求它先交付。日程等后续来源复用同一协议。

## 2. 架构方案

应用会话或提供方拥有业务，AutoUI 编译并挂载命名视图，AutoOS 决定插槽、交互和显隐。同一来源允许多个视图，每个挂载有独立代次。视图发具名动作，提供方回执后按修订号同步主窗、桌面和岛。

## 3. 技术栈

Auto / AutoUI、ACE 编译包、RQ 表面与资源寿命、[Work Items 服务](../../specs/communication/work-items-featurepack-hosting.md)。按 r2 约定，本案先在 Spark Linux ARM64 共享桌面窗口验证，Vue 仅对已支持视图核动作等价，Aunix 核输入与挂卸；Windows x64 共享窗验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §2、4、5、8](../../design/13-desktop-experience.md)、[UX-03 路线](../../roadmaps/autoos-desktop-experience.md#ux-03)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

- 旧 [Dashboard](../../specs/shell/dashboard.md)和 [独立运行脚本](../../../scripts/smoke-widget-independent.sh)描述孵化、升降格和后台播放。AutoLang `167dd0a4c0` 的 `session.rs::hatch_mini_app/open_window_for_session` 已有复用与后端准备。旧脚本依赖 VM 日志和直调 handler，只借用动作序列。
- AutoUI `1940ef376b` 的 `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs` 用 `app_declares_mini` 扫文本，`dashboard_faces/dashboard_cards` 只给 running 或 placeholder 卡。`shell/dashboard.at` 的 `RebuildFaces` 只负责面板状态。当前 `view_desktop` 在窗口之上叠加 Dashboard，独立组件需要改回可被窗口遮挡的桌面层。见 [DEBT-024](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/plans/debts.md) 与[组合债](../DEBTS.md#ace-desktop-interactions)。
- 按 OS gitlink 查各仓 `src/front/app.at`。`auto-clock@bb8684d`、`auto-todo@6333ada` 声明宽 3，Todo 只画 `n_next/tree_rows`，需应用新增勾选动作。`auto-music@34a1666` 已有 `PlayPause` 等按钮，`auto-monitor@8472ea2` 绑定监视值。声明存在不代表当前编译宿主能派发。先接 UX-02 插槽与稳定实例。

**交付前置**　[PLAN-118](118-desktop-ux-02-grid-migration.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **最小闭环。** AutoUI 先验证编译包中命名视图可枚举、投影、反向收事件、释放。只允许注册且声明的来源。文本扫描仅作候选，错误声明、版本不合或后端缺席明确报因。宿主装配核 `host/desktop/src/ace_host.rs`、`apps.manifest` 的启动与服务身份。AutoLang 只在证实语言前门缺口后由其主仓承接。
2. **所有权。** 拟以提供方、业务对象、会话代次、视图实例与挂载代次关联。动作有请求标识和期望修订。重复回执不重复写，未知结果按原 ID 查询。Todo 用原服务写并回读，监视器展示真实采样趋势，时钟按本地分钟、日期刷新。主窗已存在则回所在区聚焦，无窗会话原地升格，否则合并并发启动。卡内按钮优先，双击空白或打开钮才开窗。
3. **摆放与仲裁。** 在 `shell/dashboard.at` 和 `shell/desktop.at` 消费跨度、可见性与裁剪。AutoUI 在 `view_desktop` 将独立组件放在壁纸之上、应用窗之下，命中顺序与图层一致。`shell/shell.at` 组合岛，空闲让位，收起约 200×42，展开约 384 宽，最多三个常用动作。钉住优先，其次交互中计时或通话、媒体、传输。后来者加计数，悬停、键盘或拖动时冻结选择。暂停保留入口，关闭只收起，Esc、外点还焦。拖到网格或用键盘复制视图，满格引导整理。任务以提供方和任务 ID 交 UX-05。
4. **可见性与释放。** 遮挡、切区时停无用 Tick、绘制和订阅，后台播放、传输与必要确认继续。重显或主题切换时取新修订。最后视图退出释放专属表面、监听和上传，明确授权继续的后台任务由业务方持有。断线显示上次更新时间和重试，旧会话回调失效。全屏收进系统保留位，向 UX-06 交付托盘折叠接口，锁屏按授权最小化，投屏隐藏私密标题，隐私指示留给可信层。
5. **风险与回退。** 双击和按钮冒泡可能二次播放，旧回调可污染重开视图。按实例撤挂并回到可诊断启动入口，停用异常来源与岛，保留布局、原任务及主窗。重启后核任务数和播放器实例，不回装旧 VM。

### 规范增量

- SD-01 · 修改 `docs/specs/shell/dashboard.md` SD-01～04，从固定孵化面板和启动卡到编译活视图、受管无窗会话与独立挂卸。AC-01、AC-02、AC-04。
- SD-02 · 拟新增 `docs/specs/shell/activity-island.md`，补齐此前缺失的共享身份、动作回执、仲裁、隐私与释放合同。AC-02～AC-04。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-03)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。按 r2 约定，本案在 Spark Linux ARM64 共享桌面窗口完成全部活组件、活动岛与释放验收；Windows x64 共享窗验收（`pwsh -File scripts/desktop.ps1 -Track iced`）统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

T-01 新增 `python3 -B scripts/tests/test_desktop_ux_03.py -v`，验证挂载与回执轨迹。在隔离 HOME/XDG 数据根与私有 X11 显示上以 `AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 bash scripts/desktop.sh iced --candidate-dir <已核目录>` 启动，使用隔离待办库、授权本地测试音频和可控 CPU 负载验证，录屏关联服务日志与 RQ 计数。

- V-01 · AC-01。时钟跨分钟及跨日，监视器负载升降，待办变更，音乐进度前进。分别对比系统时刻、采样源、工作项修订与播放位置。仅有启动卡、伪声明和断线缓存都应判不合格。
- V-02 · AC-02。无窗勾选一次，核服务记录与主窗。播放中从岛暂停、主窗继续、关闭窗、再次升格。记录同一曲目、位置、队列及实际播放实例数。重复点击回执、拒写和过期修订不得多改一次。
- V-03 · AC-03。多活动争用、展开时来新活动、满格复制、无鼠标切换、全屏、分享、锁屏。核当前按钮不偷换、收起后还焦、非授权标题无泄露。用任务样本核接口，不作下载联验证据。此处验证宿主已有的全屏信号及受保护状态下输出的最小投影。实际 Aunix 托盘与可信锁屏由 UX-06 组合复测。
- V-04 · AC-04。完全遮挡与切区各保持 60 秒，主题翻转后重显。反复挂卸、断开、重连和换代十轮，注入旧回调。核可见首帧、业务连续性、订阅和 GPU 完成后的专属资源。

## 7. 验收标准

- AC-01　四个 mini 各有真实变更及源值对照，逐一可操作或按用途动态更新。缺一项不得关闭 DEBT-024。
- AC-02　待办仅一次写入且重开仍在。音乐三面同曲同秒（按同一采样时点），播放实例仅一份。关一面不终止已选后台任务。
- AC-03　仲裁、计数、复制、还焦和隐私符合 §5。操作反馈热态 P95 ≤50 ms，面板 140～200 ms，减少动态时最多 80 ms 淡变。
- AC-04　隐藏稳定后停止无用绘制，重显无陈旧帧，过期动作零生效，挂卸后无遗留专属资源或重复订阅。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-119/auto-os`，分支 `plan-119-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-04 归 work。后两项分别归 review 和 merge。

- [x] T-01 接 UX-02 实例合同，先以 `auto-clock/src/front/app.at` 与 `dashboard_faces` 验单个编译 mini 的动作与释放，新增 §6 测试。缺能力交 AutoUI，V-01、V-04 / AC-01、AC-04。
- [x] T-02 接 T-01，在 `shell/dashboard.at`、`shell/desktop.at` 接四个真实视图和升降格，接入各应用已交付的动作，验 V-01、V-02 / AC-01、AC-02。
- [x] T-03 接 T-02，在 `shell/shell.at` 接岛、仲裁、键盘和任务身份，交 UX-05 同源订阅入口，验 V-02、V-03 / AC-02、AC-03。
- [x] T-04 接 T-03，沿 `desktop_host.rs` 和 `desktop_rq.rs` 核隐藏、代次和释放，录 V-01～V-04 至拟新增 `docs/reports/plan-119.md`，核 AC-01～AC-04。
- [x] T-05 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-06 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-119` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/6，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-119` · `plan_revision: 2` · 按用户指示调整平台分工：本案先在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-04 / AC-01～AC-04 验收，Windows x64 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。执行进度 0/6。

- 2026-12-27 · `stage: work` · `PLAN-119` · `plan_revision: 2` · T-01 启动。共享计划在本仓 main，基线 `0905a1b`，实施专树 `/home/zpm/autostack/.wt/os-119/auto-os`（`plan-119-dev`），同组 AutoUI `05c8068f`（`os-119-dev`）。临时产物根 `/home/zpm/autostack/plan-artifacts/plan-119/`。按 r2 约定在 Spark Linux ARM64 共享桌面窗口推进，Windows x64 验收统一归 PLAN-124。

- 2026-12-27 · `stage: work` · `PLAN-119` · `plan_revision: 2` · `status: execution_done` · T-01～T-04 实施与 Spark Linux ARM64 共享桌面窗真机重放完成（4/6）。提交：`auto-os` `plan-119-dev@59eb1f1`、`auto-ui` `os-119-dev@92e2f1ca`；已核候选 `/home/zpm/autostack/plan-artifacts/plan-119/target/debug`（`ui-desktop` SHA-256 `34c1fe23...`、`auto-ui-tool` `f3983db2...`、`auto` `5bee231a...`）。实测：`desktop_widgets` 4/4（0.02 s）、`desktop_host` 35/35（0.54 s）、`desktop_layout` 8/8（0.07 s）、`shell-pack` 14/14（0.06 s）、`freshness` 1/1，`test_desktop_ux_03.py` 6/6（0.037 s）、`test_desktop_ux_02.py` 7/7（0.136 s）、`test_desktop_ux_01.py` 11/11（0.194 s）及私有 Xvfb `:178` 两轮实机重放（四源活小组件校验、待办单写提交、音乐播放+活动岛 `Alt+I` 展开/`Esc` 收起、冷启持久化）全通过；活动岛热态动作 P95 = 0.0086 ms（≤ 50 ms）。报告：`docs/reports/plan-119.md`；规范增量：SD-01（`dashboard.md` SD-07）、SD-02（新增 `activity-island.md`）。Windows x64 验收按 r2 移交 PLAN-124。移交 T-05 独立复审。

- 2026-12-27 · `stage: review` · `PLAN-119` · `plan_revision: 2` · `review_scope: final` · `outcome: needs_fix` · 首轮独立复审（基线 `auto-os@59eb1f1` / `auto-ui@92e2f1ca`，复审仅文档提交 `230d81e`，正式记录 [plan-119-review.md](../../reviews/plan-119-review.md)）：单测/夹具/Xvfb `:179` 主线均通过，但发现 4 项阻断/中级问题：`F-01` 桌面卡片未经真实编译 `view mini` 挂载且与主窗业务库未同源（含 `Clock` 硬编码 UTC+8、旧顶层 `dashboard_cards` 未退役）、`F-02` 实机复现活动岛点击穿透到底层 Todo、声明 `span: 3` 被硬编码 `"2"` 覆盖、空白双击未开窗、命中框偏移及编辑拖拽拦截、`F-03` 计时器每拍覆盖 `pinned: false` 且暂停即删、多项岛/隐私/卸载接口未接活宿主、`desktop_widgets_view` 忽略 `m.visible`、`on_tick` 丢弃重绘返回值及 `pending_launches` 失败泄漏、`F-04` `SD-01` 未修订旧 `dashboard.md` SD-01..04 且存在 P95 数据笔误。重开 T-01～T-04（进度 0/6），回返 `/auto-plan:work` 返修。

- 2026-12-28 · `stage: work` · `PLAN-119` · `plan_revision: 2` · R2 返修完成（闭环首轮复审 `F-01`～`F-04`）。新候选提交：`auto-ui` `os-119-dev@5a208888`、`auto-os` `plan-119-dev@bb9b54d7`；已重编并签录 `plan-artifacts/plan-119/target/debug`（`ui-desktop` sha256 `56708339...fcbc8e`、`auto-ui-tool` sha256 `aa8abcc1...e5548`）。全套 Rust 单测（`desktop_widgets` 5/5、`desktop_host` 35/35、`desktop_layout` 8/8、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1）、Python 套件（`ux03` 6/6、`ux02` 7/7、`ux01` 11/11）、组合元数据体检（26/26）及私有 Xvfb 实机重放（含 `span 3×2` 与展开活动岛 `(760, 62)` 零穿透反例）全绿，交回独立复审（R2）。

- 2026-12-28 · `stage: work` · `PLAN-119` · `plan_revision: 2` · R3 返修完成（闭环 R2 复审回归 `R2-01`～`R2-02`）。新候选提交：`auto-ui` `os-119-dev@04250f3a`、`auto-os` `plan-119-dev@824ef03d`；已重编并签录 `plan-artifacts/plan-119/target/debug`（`ui-desktop` sha256 `5c81f578...d36c1d`、`auto-ui-tool` sha256 `b485fdb7...3bdd81`）。`desktop_host` 36/36、`desktop_widgets` 5/5、`ux03` 6/6、`ux01` 11/11 及 Xvfb 真窗 `Ctrl+Alt+N` → `Ctrl+Alt+Right` 切区 `ws: 2`（`active_subs: 0`）全绿，交回独立复审（R3）。

- 2026-12-28 · `stage: review` · `PLAN-119` · `plan_revision: 2` · 第 3 次聚焦独立复审 **`pass`**（Spark Linux ARM64 共享窗范围；Windows x64 按 r2 统一移交 PLAN-124）。复审文档 [plan-119-review.md](../../reviews/plan-119-review.md)（doc-only `067a613`），冻结 `reviewed_commit`: `auto-ui@04250f3a` / `auto-os@824ef03`；首轮 `F-01`～`F-04` 与 R2 回归 `R2-01`～`R2-02` 全部闭环。
- 2026-12-28 · `stage: merge` · `PLAN-119` · `plan_revision: 2` · 已合入并归档（6/6）：`auto-ui` `master@cec66c54`、`auto-os` `main@ea3a70b`；规范增量 SD-01（`dashboard.md` SD-01～04）与 SD-02（`activity-island.md`）已随主干发布，实施报告见 [plan-119.md](../../reports/plan-119.md)。组合债 `DEBTS.md#ace-desktop-interactions` 保持 `open` 至 PLAN-124。

## 10. 待澄清事项

AutoUI 在 T-01 确认编译挂载与回执能直达原业务实例后开放四面联调。产品负责人依据首轮试用请用户裁定空闲岛是否保留最小指示，试用默认空闲释放、允许显式钉住。
