---
roadmap_id: UX-01
plan_id: PLAN-117
status: archived
feature_name: desktop-ux-01-window-regression
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-26
plan_revision: 2
lead_repo: auto-os
depends_on: []
supersedes_spec_components: [docs/specs/shell/rqhost-assembly-and-fidelity.md, docs/specs/shell/showdesk-ux-polish.md]
new_spec_components: []
touched_goals: []
affects: [auto-os/shell]
current_step: 6
total_steps: 6
---

# [PLAN-117] UX-01 · 两窗两区与桌面交互回归修复

## 0. 变更摘要

按用户后续指示，先在 Spark Linux ARM64 的一个共享窗口内，让便笺与计算器可靠往返两个工作区。用真实键入和应用回读建立基线，给后续网格、通知与托盘提供可信的窗口身份、焦点和面板路由。

## 1. 目标

**范围**　恢复新建、移窗、切区、最近窗口顺序（MRU）、最小化再激活和临时显示桌面。复核图标、任务栏、主题、壁纸、启动器、平铺及重开，记录现版四张卡和空通知的实况。

**非目标**　不在这里实现完整总览、布局算法与动效（[PLAN-120](../120-desktop-ux-04-workspaces-motion.md)）、活卡（[PLAN-119](../119-desktop-ux-03-widgets-island.md)）或通知存储（[PLAN-121](../121-desktop-ux-05-notifications-acs.md)）。不接管 Windows 自身的虚拟桌面，不恢复 AutoVM。

## 2. 架构方案

物理指针或键盘 → 五个编译面的意图 → 宿主解析与身份检查 → 一次提交可见集、层序、输入归属与每区 MRU → 同版投影及 RQ 合成 → 目标应用实际收到事件。区 ID 不随排序变，窗口用槽位和代次标识，应用 ID 只用于发现。保留 Shell 与应用进程边界。

## 3. 技术栈

Auto、AutoUI 编译 Shell、生产 Rust ACE（RACE）、Iced、RenderQueue、共享 wgpu。沿用 [OS-075 设备和回收合同](../../specs/shell/rqhost-assembly-and-fidelity.md)与[候选校验](../../specs/shell/ace-desktop-and-app-compatibility.md)。不增加 AGE 混合视口或 AACE 切换。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §2、3、6、10](../../design/13-desktop-experience.md)、[UX-01 路线](../../roadmaps/autoos-desktop-experience.md#ux-01)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。立项后用户单独授权本案 work，先修复组合，再做两窗两区实现、回归与实机验证。仅限本案必需的跨仓改动。

- AutoLang `167dd0a4c0` 的 `crates/auto-ui-runtime/src/ui/session.rs` 有 `set_workspace`、`mru_in_workspace`、`show_desktop` 与 `showdesk_return`。旧 [P041](../../specs/shell/showdesk-ux-polish.md)要求立即重投影。[OS-075 实测](../../reports/plan-075-delivery.md)证明单窗合成、遮挡与回收，未证明两区收键。
- `shell/shell.at` 会发 `workspace_add`、`workspace`。`shell/switcher.at` 的 `RebuildMru` 消费平行表。AutoUI `1940ef376b` 的 `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs` 中 `parse_desktop_bus_cmd` 未接这些分区动词，`pump_shell` 忽略 `Other`。`sync_shell_projection` 固定区 1、空 MRU、`showdesk: false`，按 app 判焦点。`LayoutToggle` 更新布局名，不能据此判定矩形已变化。`desktop_rq.rs` 的 `workspace(view)` 是可用矩形。`attach_shell_incubation` 分配了 `SWITCHER_WID`，但 `view_desktop` 未绘制该层，`shell_routes` 也未路由到它。
- [组合债](../DEBTS.md#ace-desktop-interactions)的 UI-278 T-11 有 175% 实测。`scripts/tests/test_v_shell_age.py` 检查发出的命令及首帧，缺真实消费端。立项检出有[来源缺口](../DEBTS.md#ux-composition-inputs)，先由装配负责人核清，不能按开发目录代跑。

**交付前置**　系列起点，无其他 UX 前置。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **首败与装配。** 从 `scripts/desktop.ps1`、`host/desktop/src/main.rs`、`ace_host.rs` 核 `ace-candidate.json`、`auto-ui-tool` 同源和注册 ID。记录 `015-notes`、`011-calculator` 的进程、窗口、槽位、代次和提交。区分候选拒绝、控件未发、宿主漏收、投影未变、呈现或焦点错位。未复现时保留当次轨迹，用受控旧投影验证检查是否灵敏。
2. **恢复交互。** 在 `shell/shell.at` 提供可见且键盘可达的移窗入口，接 `send_to`。`shell/desktop.at` 继续单击选择、双击打开。AutoUI 负责上述解析、`pump_shell`、`sync_shell_projection` 与 `desktop_rq.rs` 中 `focus_slot/raise_slot/minimize_slot` 等通用行为。移动保留进程与编辑实例，原区选下一有效窗或清空焦点，进入目标区恢复前台。任务栏顺序按启动稳定，窗口项与固定入口分别派生。
3. **同一提交。** 接通切换器的投影、绘制、指针与键盘路由。将区、窗、代次、可见性和 MRU 修订纳入投影变化判定，即使窗口总数未变也推送。`live/pointer/hit_window/window_layers` 与 IME、拖放、辅助焦点使用同一可见集。切换前取消捕获和组合，失焦窗不收键。外点仅收最上层面板，Esc 退一层并还焦。显示桌面保留返回区及焦点，不入常规区列表，打开应用先返回。壁纸选择遵守[谁进入谁带回](../../specs/shell/showdesk-wallpaper.md)。
4. **风险与回退。** 旧代回调、重入与焦点双写可造成串键。拒绝过期目标，保留上个完整投影，失去宿主明确报错。回退整组已验 Shell、工具与宿主，复开原配置核双槽、固定项和文档。禁用跨区入口时保留单区启动与重开，禁止悄悄拉起独立窗。

### 规范增量

- SD-01 · 修改 `docs/specs/shell/rqhost-assembly-and-fidelity.md` §4，从单窗内遮挡与槽位管理扩到工作区归属、移窗、输入与可见集的一致提交。AC-01、AC-02、AC-03。
- SD-02 · 修改 `docs/specs/shell/showdesk-ux-polish.md` P041，把旧 VM 刷新约定落实为编译宿主的分区、MRU、面板还焦与显示桌面往返。AC-02、AC-03、AC-04。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-01)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

r2 先在 Linux 上执行。Windows x64 两档缩放保留为暂缓项，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

Linux 使用同组 debug X11 制品、独立数据根和本机隔离 X11 显示。先跑同源 Shell 生成一致性、宿主和输入回归，再以 `AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 bash scripts/desktop.sh iced --candidate-dir <已核目录>` 进入共享窗。保留独立窗可选。核实 X11 窗口、PID、合成、真实输入和应用状态，记录实际缩放和显示类型。首次失败分开记录平台入口、命令接收和产品结果，保留同源旧版对照。原 Linux 入口强制独立窗，须先打通共享入口才可录同路业务基线。

Windows 恢复后先运行 `python3 -B scripts/tests/test_v_shell_age.py --candidate-dir <已核目录> --strict-shell`，再在隔离 Windows 账户运行 `pwsh -File scripts/desktop.ps1 -Track iced -CandidateDir <已核目录>`。T-02 起补 `python3 -B scripts/tests/test_desktop_ux_01.py -v`（拟新增，解析真实轨迹并用夹具反控）。

- V-01 · AC-01。125%、175% 各录修前与修后。图标双击开便笺输入“甲乙”并置光标于中间，开计算器算 2+3，点栏回便笺插入“中”。同时核顶层窗、子 PID、键事件与“甲中乙”、5。错工具摘要应在孵化前拒绝。
- V-02 · AC-02。先以两窗同区召唤切换器，核第二项预选、Enter 切到前一窗、Esc 取消与实际收键。建二区，移计算器，一区→二区→一区两轮。每步记录窗口矩形、可见帧、栏、MRU、前台与实际收键对象。最小化后点栏恢复，临时露桌两次。空区按键不落回隐藏窗。关闭再开，旧槽事件不得命中新代。
- V-03 · AC-03。按住鼠标或拼音预编辑中换区，取消后向新窗输入。外点收板不能点击穿透。故意保持窗口数相同而换区，回放旧投影、双焦点与旧回调，检查器必须判失败。
- V-04 · AC-04。缩放、重开、深浅热切与自选图，打开启动器、设置、网格及主从平铺，记真实矩形。按债务步骤记录四个 mini 与空曲库通知。失败分别移交 [PLAN-118](../118-desktop-ux-02-grid-migration.md)、[PLAN-119](../119-desktop-ux-03-widgets-island.md)、[PLAN-120](../120-desktop-ux-04-workspaces-motion.md)、[PLAN-121](../121-desktop-ux-05-notifications-acs.md)，关联原始记录。图标、双击开窗、壁纸或任务栏若较 UI-278 退化，在本案修复并同版重放。

## 7. 验收标准

- AC-01　同一合格候选仅一个可见桌面顶层窗，两个应用各有真实业务结果。重激活不增进程，错候选拒绝。
- AC-02　两轮逐步核对全相符，文档、光标、计算结果和窗口身份保留。显示桌面不产生可切入的额外区。
- AC-03　错投键、旧代误激活、残影、点击穿透和双重焦点均为零。空区、关闭与恢复均有明确归属。
- AC-04　已工作的图标、壁纸、双主题、任务栏和缩放重开无回归。按设计 §6.3 留存同机热态与冷态数据供 [PLAN-120](../120-desktop-ux-04-workspaces-motion.md) 比较。既有未恢复项逐条有首次失败、责任和复验入口，组合债保持 open。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-117/auto-os`，分支 `plan-117-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-04 归 work。后两项分别归 review 和 merge。

- [x] T-01 先核 `apps.manifest`、`apps.pins.json`、gitlink 和 `ace_host.rs`，绑定工具、版本与隔离配置，录 V-01～V-04 现状及响应基线。来源不符时停在装配核对，AC-01、AC-04。
- [x] T-02 接 T-01，在 `shell/shell.at` 补移窗操作，与 AutoUI 对齐 `parse_desktop_bus_cmd` 及目标身份，新增 §6 轨迹测试，验 V-01、V-02 / AC-01、AC-02。
- [x] T-03 接 T-02，消费 AutoUI 可见集与投影修订，在 `shell/switcher.at`、`shell/desktop.at` 联调 MRU、还焦与返回，验 V-02、V-03 / AC-02、AC-03。
- [x] T-04 接 T-03，在 Linux 重放 V-01～V-04，Windows 单列暂缓，拟写 `docs/reports/plan-117.md`，将受影响路径、首败及回放清单交后续计划，核 AC-01～AC-04。
- [x] T-05 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-06 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-117` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/6，无产品验收或独立复审结论。
- 2026-12-26 · `stage: work` · `plan_revision: 1` · T-01 启动。共享计划在本仓 main，基线 `117a1b1`，实施专树 `/home/zpm/autostack/.wt/os-117/auto-os`（`plan-117-dev`），同组 AutoUI `054fe4b4`（`os-117-dev`）、AutoLang `9f5d791fd3`、AutoMan `599270e`。临时记录在 `/home/zpm/autostack/plan-artifacts/plan-117/`。本机为 Spark Linux ARM64，Windows x64 实测单列。

- 2026-12-26 · r2 用户指示暂时跳过 Windows 实测，集中 Linux 端。本轮只执行 PLAN-117。采用 Spark 共享桌面，保留 V-01～V-04 全部业务判据，其他 UX 计划不启动。

- 2026-12-26 · `stage: work` · `plan_revision: 2` · `outcome: execution_done` · `next: review`。本轮仅 PLAN-117，完成 T-01～T-04（4/6）。按 r2 覆盖 Linux AC-01～04，Windows x64 125% 与 175% 暂缓。T-05 独立复审、T-06 合入未启动，未推送。权威执行报告在 AutoOS `236d649:docs/reports/plan-117.md`，主检出合入前可用 `git show 236d649:docs/reports/plan-117.md` 查看，含命令、逐例耗时、首败、制品摘要和复验步骤。
  - 工作组 `/home/zpm/autostack/.wt/os-117`。AutoOS `plan-117-dev` 基线 `117a1b1`，组合 `1fa8b0b`、入口 `bef924c`、交互 `e703b3d`、任务栏 `682ce79`、交付记录 `236d649`。AutoUI `os-117-dev` 基线 `054fe4b4`，宿主与投影 `eb176965`、编译包及间距测试 `49c1407e`，见同组 `auto-ui/README.md` 的 AutoOS PLAN-117 反链。AutoLang `9f5d791fd3`、AutoMan `599270e`、AutoParser `1f0973b`、AutoWeb `f5ea253`、AutoGet `0b49579`。复审复用原树并冻结上述版本。
  - T-01 / AC-01、04。按已交付 gitlink 校正 Explorer `62ed98b`、Calculator `98f1233` 的旧登记，无应用源码或 gitlink 改动。体检 29/29，来源全验 25/25，含 Notes 嵌套模块递归 26 项干净。复现旧版收不到加区和 Ctrl+Tab，修复版错工具摘要在孵化前拒绝。
  - T-02、03 / AC-01～03。单个 X11 顶层窗、两子进程。真实编译面按唯一槽位移窗，投影含区、层序、MRU、代次和可见性。E 轮宿主 2517179，Notes 2517562、Calculator 2520845，往返两轮后读回“甲中乙”和 5。最小化、任务栏、露桌、空区、拖动中切区、外点和重开均有记录。重开 2521639 为槽 3 代 2。37 次状态及 18 次输入回放通过 0.032 s。中文用隔离剪贴板，真实拼音预编辑未单测，迟到提交有反控。
  - T-04 / AC-04。Spark ARM64、GB10 Vulkan、独立 Xvfb，Linux scale 1 和 1.25。200 次双窗切区按键至目标像素变化 P50/P95/P99 为 27.560/32.650/34.927 ms。Notes、Calc 调试制品双击至首帧 66.450/3.513 s。F 深浅主题和分槽壁纸往返、键盘移窗、退出码 0。早先 C、D 两轮退出 143 原因未定位，已登记待独立复核。物理屏、长稳与 1/4/8 窗完整性能矩阵未验。保留平铺只改布局名、四张静态卡及空通知的关联债务。SD-01、SD-02 及路线变更已在实施树准备，未发布规范。
  - 最终联合 5.603403 s，计进程 5.632 s，等待 0 s。156 个不同 Linux 测试 ID 无失败。AutoUI desktop_host、shell_projection、desktop_config、shell_client、native_projector 合计 95 个唯一名称 2.034765 s（原有同名重复一项），shell-pack 10 项 0.082161 s，OS p064/p113/p117 18 项 0.072822 s，Python 轨迹 4、应用 12、Bash 启动 16 及体检自测 1 项分别 0.376862/1.240462/1.763359/0.030797 s。缺 pwsh，含 PowerShell 的 15 项跳过相关子例。16 个新增用例均 ≤10 s，最长 0.240639 s。最终 UI 预编译 9.794 s、OS 复用 16.768 s、生成及对拍 1.546/1.537 s。计时器两次语法错误、间距反例首败、早期构建、等待、集成及分项发现和清理见上述报告。文档与用例、摘要核验 0.046 s，OS/UI diff 检查 0.074/0.010 s，递归干净状态 0.227 s。

- 2026-12-26 · `stage: review` · `review_scope: final` · `plan_revision: 2` · 第 1 次 · `outcome: needs_fix` · `next: work`。冻结计划 `dfa6474`，AutoOS `236d649`、AutoUI `49c1407e`。[正式复审与重放清单](../../reviews/plan-117-review.md)列出 F-01～08 和逐例耗时。Linux AC-01 通过，AC-02～04 未通过。保留 T-01，重开 T-02～04，进度 1/6。T-05 待返修复审，T-06 未启动。历史 C、D 的 143 未定位到发送者，另有重开 101。Windows 仍暂缓。

- 2026-12-26 · `stage: work` · `plan_revision: 2` · 第 1 轮返修。用户授权按 F-01～08 继续 T-02～04。沿用 `/home/zpm/autostack/.wt/os-117/` 下 `auto-os` 的 `plan-117-dev@236d649` 和 `auto-ui` 的 `os-117-dev@49c1407e`。其余九个依赖和 26 个递归 gitlink 与复审一致。保留原始首败和冻结候选，新增证据在 `/home/zpm/autostack/plan-artifacts/plan-117/repair-01/`。Windows 暂缓，不开展 T-05、T-06。

- 2026-12-26 · `stage: work` · `plan_revision: 2` · 第 1 轮返修 · `outcome: execution_done` · `next: review`。T-02～04 完成本轮 Linux 返修，4/6。沿用上条原组，AutoOS `plan-117-dev@acf9c43`（代码 `96e0bf2`），AutoUI `os-117-dev@fdd54c16`（含 `92f2414c`、`69276db6`）。九个依赖版本、制品摘要、命令、逐例断言和计时见 `git show acf9c43:docs/reports/plan-117-repair-01.md`。26 个递归 gitlink 与复审完全一致且清洁。未改应用、其他计划或组合指针。
  - T-02、03 / AC-01～03。修复 F-02～05 的菜单输入、按放归属、修饰键先松和露桌激活。补真实轨迹正反例。最终 A3 单宿主两应用，保存“甲中乙”、计算结果 5，关窗再开换代。297 个状态、536 次输入、106 次往返，回读 0.052 s。1.25 倍 B 为 22 状态、9 次输入，0.031 s。Xvfb + GB10 Vulkan，未测实体显示和拼音预编辑。
  - T-03、04 / AC-04。F-01、06、07 已复验损坏文件保留、冷迁移与热恢复、双向空槽、选择面两种返回及图标选择。F-08 阻断配置失败后取帧导致的 panic 101。1 倍 R3 两次 InvalidSurface 后明确退出 1，R4 断显退出 1，显示会话外层报 143，均保留为失败。两个新显示同版正常尺寸重开 6+4 次成功，另有两组创建和调整超限按预期退出 1。限内首错触发、断显和 C/D 两次 143 的发送者仍待定位。未改动的启动器等 V-04 仅沿用 `236d649` 历史记录。热切 P50/P95/P99 为 29.212/39.246/45.660 ms，较原 C 偏高。组合债保持 open。
  - 首轮 192 个 ID 含启停 7.466 s。A2 实机发现壁纸面板随松手误关，修复并增加 Iced 实际控件回归。最终 193 个 ID，178 完整通过、15 个 Bash 通过但缺 pwsh 跳过 PowerShell 子例，失败 0。AutoUI runtime 119 / 4.055781 s、shell-pack 14 / 0.115085 s、ui-desktop 18 / 0.077590 s、输出 4 / 0.007222 s、轨迹 9 / 0.668196 s、链接 12 / 1.388934 s、启动 16 / 1.630806 s、体检自测 1 / 0.034464 s。最终联合 7.980766 s，含进程 8.025 s。全案新增 41 项最长 0.582482 s，其中返修 25 项最长 0.105934 s。最终 UI 与编译包共用预编译 31.169 s、OS 7.890 s、输出 0.210 s。资源等待另计 249.279、42.802、4.096 s。版本、清洁度与差异检查 0.740 s，报告、逐例、摘要、配置和回放自检 0.427 s。
  - T-05 须在原树独立复核 F-01～08、两份规范增量及失败路径，T-06 仍待复审结论。Windows x64 125%/175% 继续暂缓，未合入或推送。

- 2026-12-26 · `stage: review` · `review_scope: final` · `plan_revision: 2` · 第 2 次（首轮返修） · `outcome: needs_fix` · `next: work`。计划 `ae5e181`，原树 AutoOS `acf9c43`、AutoUI `fdd54c16`。[正式复审、逐项重放及计时](../../reviews/plan-117-review-02.md)列出 R2-01～05。AC-01 通过，AC-02～04 未通过。两区业务回读成立，配置丢项与错误采纳、长按回焦串键、双层面板误提交和任务栏上沿穿透仍可复现。原 101 路径已防护，限内首错及历史 143 继续跟踪。更正前条返修 25 项最长为 0.582482 s，本轮复验最长 0.719603 s。保留 T-01，重开 T-02～04，进度 1/6。T-05 待再次复审，T-06 未启动。Windows 暂缓。

- 2026-12-26 · `stage: work` · `plan_revision: 2` · 第 2 轮返修启动。复用 `os-117` 原组，AutoOS `plan-117-dev@acf9c43`、AutoUI `os-117-dev@fdd54c16`，9 个依赖与 26 个递归子模块复核一致。保留旧制品和二审反例。上轮按行判断配置、按宿主序号判断按压、分开测面板和栏中心，漏掉了合法同行语法、跨焦点物理按压和绘制边缘。此次以原文字节、外部按放区间、双窗焦点与业务读数共同校验。T-02～04 继续执行。

- 2026-12-26 · `stage: work` · `plan_revision: 2` · 第 2 轮返修 · `outcome: execution_done` · `next: review`。T-02～04 完成，进度 4/6。原组 `/home/zpm/autostack/.wt/os-117` 的 AutoOS `plan-117-dev` 从 `acf9c43` 到 `5b8f012`（轨迹和依赖锁）、`53f1813`（报告、SD-01/02、路线与组合债），AutoUI `os-117-dev` 从 `fdd54c16` 到 `ec6ad1e1`、`5696537b`。详见 `git show 53f1813:docs/reports/plan-117-repair-02.md`，含 9 仓 SHA、两版制品摘要、重建命令、逐例计时和首次失败。26 个递归子模块与二审固定版本一致，未写入应用仓。原始记录在 `/home/zpm/autostack/plan-artifacts/plan-117/repair-02`。
  - R2-01、02 / AC-04。完整静态解析，锁内只替换目标值并复核。B、B2 四种同行和分行布局逐字节保持邻项、转义、未知键和注释。坏数组、非法 UTF-8 不覆盖，损坏或缺失不替换当前画面。深浅主题、空槽、旧值、图标和缩放重开保留。B2 重放 49 状态、11 输入，0.067 s。
  - R2-03 / AC-01～03。外部按放区间回灌二审反例能拒绝重编号。首版 A2 发现窗外松开 F6 后回焦立刻重按被吞，补失焦期按需核实。最终 F 单顶层窗，便笺落库“甲中乙”，计算器保持 5，同区、跨区重激活无新增进程，关窗重开换代。三段回焦 59 次重复无串键或快捷键重触发，窗外松开后等 320 ms 回焦，立即重按 5/5 成对。若松开再按全部落在采样间隙或查询失败，仍可能抑制到下一次释放。
  - R2-04、05 / AC-02～04。双窗预选时外部请求壁纸，Enter 不提交预选，Esc 或外点后恢复原窗和顺序。栏底板统一限位和命中。F 底板 y=727～781，S 在 1.25 倍 y=909～977，图标边缘和中心可用，栏外阳性对照可到应用。S 重放 18 状态、15 输入，0.187 s。F 共 337 状态、725 输入、104 次往返，重放 0.279 s。100 对热切从按键到像素 P50/P95/P99/max 为 28.298/34.659/37.424/42.955 ms。Spark Linux ARM64、Xvfb X11、GB10 Vulkan、真实 ACE 进程，未覆盖实体屏刷新、真实输入法预编辑或 Wayland。
  - 首版 207 项含启停 9.075 s。最终 208 项，193 完整通过、15 项 Bash 通过但缺 pwsh 跳过 PowerShell 子例，失败 0。新增 15 项最长 0.048679 s。最终 AutoUI runtime 132 / 4.397729 s、shell-pack 14 / 0.101290 s、ui-desktop 18 / 0.068913 s、输出 4 / 0.006521 s、轨迹 11 / 0.673489 s、链接 12 / 1.284106 s、启动 16 / 1.610189 s、子模块自测 1 / 0.027080 s。联合 8.171723 s，含进程 8.215 s。制备等候 44.875 s，UI 与 Shell 预编译 37.340 s、OS 8.503 s、输出 0.207 s。提交前组合复核 1.106 s，报告、链接、用例和原始记录校验 0.076 s。
  - 主动向本次宿主发 SIGTERM，捕获发送方、信号 15 和上层等待后退出 143。仅断开显示返回 1。超限失败返回 1，无 101。两版共 12 次重开、60 次调整，72 次交换链创建均成功。历史两次 143 发送方与限内 InvalidSurface 原始返回码仍未知，保留组合债。T-05 在原组独立复验，T-06 未启动。Windows x64 125%/175% 按指示暂缓，未合入或推送。

- 2026-12-26 · `stage: review` · `review_scope: final` · `plan_revision: 2` · 第 3 次（第二轮返修） · `outcome: pass` · `next: merge`。冻结计划 `01ad53e`（语义指纹 `965ca9dd...` 未变），原树 AutoOS `plan-117-dev@53f1813`、AutoUI `os-117-dev@5696537b`。[正式复审、逐项复验与追查报告](../../reviews/plan-117-review-03.md)确认 Linux AC-01～04 及 R2-01～05 全部通过，SD-01（`e51fba05`）/ SD-02（`e99895f4`）批准随合入发布。208 项独立回归 193 全过、15 缺 pwsh 跳 PS 子例、0 败（8.755129 s），全案 56 项新增用例最长 1.005368 s（二返 15 项最长 0.053626 s），二审 3 条失败日志反控全拒。143 信号对照将历史日志形态收敛至整进程组 SIGTERM（无 bash `Terminated`），`InvalidSurface` 现场复现验证 F-08 无 101 退出 1 且捕获 `libGLX_nvidia.so.0 vkCreateDevice` 偶发失败解释静默软件回退，后续 22/22 连续 WGPU 启动正常；两项与暂缓的 Windows x64 125%/175% 继续留在组合债 `open`。完成 T-05（5/6），T-06 merge 待执行。

- 2026-12-26 · `stage: merge` · `plan_revision: 2` · `outcome: pass` · `status: archived`（6/6）。详见[交付报告](../../reports/plan-117-delivery.md)。
  - `prepared`：复核第 3 次独立复审 `pass`（`0caaf67` / `9e9e8f1`）、批准 r2 语义指纹及 `auto-ui@5696537b` / `auto-os@53f1813` 与 SD-01/SD-02 规范增量。
  - `landed`：串行变基并快进合入。**AutoUI** `os-117-dev` 变基至 `master@7628a783`（`7/7` `range-diff` 全 `=`：`eb176965→c7a0a2b2`、`49c1407e→d41659b2`、`92f2414c→fc66d60f`、`69276db6→c46a1f8c`、`fdd54c16→47794d54`、`ec6ad1e1→ca4fee94`、`5696537b→5757db65`），`--ff-only` 落地 `master@5757db65c142b8e14a629b9466d0c84cad3a742c`；**AutoOS** `plan-117-dev` 变基至 `origin/main@ecffc20`（`5d6f25f` → 摘入三审 `9e9e8f1` → 1 行 `Cargo.lock` 对齐 `auto-lang@f660cce03c` 为 `f143688` → 本归档提交），严格快进落地 `auto-os` `main`（保留 `/home/zpm/autostack/{auto-os,auto-ui}` 的 `spark-desktop-parity` WIP 与 `/home/zpm/文档/ChatGPT/auto-os` 本地 `main` 的 PLAN-126 提交，未改写、未推送）。变基后重跑离线 `--locked` 制品签录（`auto-ui-tool` BLAKE3 `ae53ab31...`、`ui-desktop` `c0e312e2...`、`auto` `7101ee57...`）、组合健康门（`31/31` `0.352 s`，全验 `26/26` `0.177 s`）、208 项联合回归（193 全过、15 缺 `pwsh` 跳 PS、0 败，`8.267186 s`，全集最长 `0.819517 s`，新增 56 项最长 `0.512593 s`，占用等待 `0.016 s`）与 `:175` 实窗冒烟（错工具反控退出 `1`，共享窗冷启 `5.980 s` `LIVE_BOOT_OK`、`0x400002`、`first wgpu present`）。
  - `canonical_verified`：确认 `docs/specs/shell/rqhost-assembly-and-fidelity.md`（blob `e51fba05eb5674546bbc8311ea914859aba70091`）与 `docs/specs/shell/showdesk-ux-polish.md`（blob `e99895f430e6e4297adda8b4d6e5d4e38d4edb35`）与复审通过版逐字节一致；未写 `specs.json`。
  - `archived`：发布 `docs/reports/plan-117-delivery.md`，同步 `docs/roadmaps/autoos-desktop-experience.md`、`docs/plans/DEBTS.md`（保持 `ace-desktop-interactions` 与 `ux-composition-inputs` `open`）、`docs/reviews/plan-117-review-03.md` 及后续计划引用，归档正文并核对双向链接与 6/6 任务计数。
  - `cleaned`：本提交落地 `main` 后立即执行受护专树 `/home/zpm/autostack/.wt/os-117` 清理（零软链检查、`submodule deinit`、移除专树及已合入临时分支）并在 `/home/zpm/autostack/plan-artifacts/.retention/policy.json` 登记 `plan-artifacts/plan-117` 压缩保留与 `DEBTS.md#ace-desktop-interactions` 命名 hold（清理可重建构建缓存，保留历史 143 / Vulkan / 复审 / 合入日志证据）。

## 10. 待澄清事项

本轮无新增用户裁定项。继续追踪历史 143 和 InvalidSurface 首错。Windows 实测按用户指示暂缓。
