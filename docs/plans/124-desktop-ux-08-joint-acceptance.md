---
roadmap_id: UX-08
plan_id: PLAN-124
status: drafting
feature_name: desktop-ux-08-joint-acceptance
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-27
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-117", "auto-os/PLAN-118", "auto-os/PLAN-119", "auto-os/PLAN-120", "auto-os/PLAN-121", "auto-os/PLAN-122", "auto-os/PLAN-123"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/shell, auto-os/release]
current_step: 0
total_steps: 7
---

# [PLAN-124] UX-08 · 跨平台体验、性能、稳定性与无障碍联验

## 0. 变更摘要

用同版候选重放 UX-01 首败和设计中的六项任务，**统一承接并补齐 [PLAN-117](archive/117-desktop-ux-01-window-regression.md)～[PLAN-123](archive/123-desktop-ux-07-auto-customization.md) 全部暂缓的 Windows x64 共享窗验收**，逐平台报告操作成功率、视觉与辅助功能、延迟、资源回收和恢复能力。按实测判定桌面组合债能否关闭。

## 1. 目标

**范围**　统一承接 PLAN-117～123 移交的全部 Windows x64 共享窗实测补验（含 125%/175% 及严格编译壳检查），并覆盖全新与升级账户、真实业务、视觉、性能、稳定性、无障碍、真实用户首试和故障回退。给出四项默认行为的试用建议。

**非目标**　不在验收案补功能、改变发行默认、重签 M3/M3.5、AGE B2/C、AACE 或 v0.6 发布。单平台成功不向其他平台外推。

## 2. 架构方案

七份分项收据 → 冻结组合与平台分母 → 每次动作关联物理输入、宿主决策、业务回执、合成、实际呈现与重启读回 → 独立复验。失败交回责任仓，保留首败，重新冻结后重放受影响的每个场景。

## 3. 技术栈

Windows x64 Iced/RQ 共享窗、已支持的 Vue 表面、Aunix x64 COSMIC Wayland 与自有会话。Spark ARM64、KVM Aunix ARM64 按对应目标分列。使用 Auto / AutoUI、实际生产 ACE、共享 wgpu、真实设备与系统辅助技术。HTML 不计入产品验收。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §1、3、6.3、10](../design/13-desktop-experience.md)、[UX-08 路线](../roadmaps/autoos-desktop-experience.md#ux-08)和[交互原型](../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

[OS-075](../reports/plan-075-delivery.md)提供 1/4/8 窗基线。[OS-102](archive/102-m35-aunix-wayland-acceptance.md)、[OS-109](../reports/plan-109.md)、[OS-112](../reports/plan-112.md)分别覆盖来宾、安装和 ARM64 部分组合。[原有面级验证](../specs/shell/ace-desktop-and-app-compatibility.md)中 `desktop.at` 的历史 `ace` 结果不能扩大为三轨。不同版本证据不可拼成一次签收。

[组合债](DEBTS.md#ace-desktop-interactions)要求同版真窗录像与日志同时证明四活卡、跨区 MRU 和收键、通知收清及全关闭复位。按 2026-12-27 r2 用户裁定，UX-01～07（PLAN-117～123）统一先在 Spark Linux ARM64 共享窗（及对应 Aunix 路径）完成功能与回归验收，**七案全部 Windows x64 验收统一集中到本案收口**，Linux 验收不替代 Windows 签收。沿 [AACE 分站交接](../design/strategy/aace-m85-delivery.md)另测引擎切换，当前生产 RACE 不提前替换。拿到 UX-01 基线可预备，正式采样等全部前置通过。

**交付前置**　[PLAN-117](archive/117-desktop-ux-01-window-regression.md)、[PLAN-118](archive/118-desktop-ux-02-grid-migration.md)、[PLAN-119](archive/119-desktop-ux-03-widgets-island.md)、[PLAN-120](archive/120-desktop-ux-04-workspaces-motion.md)、[PLAN-121](archive/121-desktop-ux-05-notifications-acs.md)、[PLAN-122](archive/122-desktop-ux-06-tray-aunix-session.md)、[PLAN-123](archive/123-desktop-ux-07-auto-customization.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **候选。** 按 `apps.manifest` 独立枚举入口，含嵌套、兄弟和 OS 本仓项。核 `scripts/verify-app-links.py`、`host/desktop/src/ace_host.rs` 与安装清单，绑定各仓 SHA、gitlink、锁、工具摘要、引擎、实际加载路径、镜像与恢复代际。逐格记通过、失败、未验或按合同排除及理由，拒绝错架构、换版与隐式降级。
2. **平台。** 每端走新用户和隔离旧配置副本。**Windows x64 集中收口 UX-01～07 全部暂缓项**（单输出、物理收键、125%/150%/175%/200% 缩放、系统输入与 OS-080 边界、`test_v_shell_age.py --strict-shell` 及全部七案业务回归），Vue 查适用控件、状态与重开，COSMIC 查 Wayland 和宿主转交，自有会话查 seat、双屏、可信登录、救援与实体无线。Live 与安装、实体与虚拟、远程与本地分开。缺必需设备保留未验。
3. **视觉。** 同机同字体、同缩放对照原版和候选，核[发行素材](https://github.com/auto-stack/auto-os-distro/blob/936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77/docs/specs/branding.md)摘要、紫雷与茶舍原图、可选悬岩潮汐、自选双槽。核人物与题字留白、全彩图标不套底、状态形状、空桌面和长标题。按设计 §3.1 逐项量间距、字号、圆角、材质、点击区域与合成后最差背景对比。动态区单独核验。
4. **测量。** 使用统一或校准时钟，留原始序列及漏样。按设备、缩放、刷新率与窗口数独立报 P50/P95/P99 和超两帧比例。输入到可见、真实可输入、动画结束分别计时，只有合成提交时标代理。冷启、热态、低功耗与远程分列。分别跟踪宿主、应用及合计工作集、私有内存、GPU、队列与订阅，共用缓存另列。
5. **风险与回退。** 输入误投、误删、锁屏泄露、无法恢复或版本错配即停用该候选，切回上次已验工具、壳、会话与布局，核登录、重开和业务回读。只用合成资料和授权设备，经试用者同意后脱敏留证。未通过项在 [DEBTS](DEBTS.md) 记责任、影响、复现与关闭条件，修复后重测。

### 规范增量

本案仅验证 UX-01～07 的合同，无新增或改写产品行为，故无独立 SD 项。`docs/reports/plan-124.md`（拟新增）按上游 Plan、AC、候选和场景索引证据。若发现行为需变更，回责任计划评估规范增量。

**文档交接**　交付后按实测更新[本项路线](../roadmaps/autoos-desktop-experience.md#ux-08)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

拟新增 `python3 -B scripts/tests/test_desktop_ux_08.py -v` 验矩阵和统计口径。Windows 侧先运行 `pwsh -File scripts/check-app-submodules.ps1` 与 `python3 -B scripts/tests/test_v_shell_age.py --candidate-dir <冻结目录> --strict-shell`，再以隔离账户运行 `pwsh -File scripts/desktop.ps1 -Track iced -CandidateDir <冻结目录>`；同步跑 `python3 -B scripts/tests/test_vue_desktop_track.py -v` 和[安装入口](../specs/release/linux-app-launch.md)，另以真窗和业务数据判断结果。

- **V-00 · AC-01（Windows x64 集中收口矩阵，承接 PLAN-117～123 全部暂缓项）**：在隔离 Windows x64 账户上用同一冻结候选逐项补齐七案 Windows 共享窗验收，任一缺失不得签收 Windows 或关闭 `DEBTS.md#ace-desktop-interactions`：

| 来源计划 | Windows x64 必验入口与场景 | 验收要点 |
|---|---|---|
| [PLAN-117](archive/117-desktop-ux-01-window-regression.md) | 125%、175% 共享窗两窗两区、`test_v_shell_age.py --strict-shell`、错工具拒启 | 单顶层窗、Notes（“甲中乙”）与 Calc（5）跨区往返、MRU/切换器/露桌/任务栏防穿透/Atom 配置无损保存 |
| [PLAN-118](archive/118-desktop-ux-02-grid-migration.md) | 125%～200% 统一网格、应用与资料橱窗、旧布局迁移与断写恢复 | 跨度像素命中一致、编辑撤消零副作用、只读资料不改原文件、迁移幂等且无撕裂 |
| [PLAN-119](archive/119-desktop-ux-03-widgets-island.md) | 时钟/待办/音乐/监视器四活 mini、活动岛与遮挡降耗 | 四项真实状态对照、待办单次写回、音乐三面同源单实例、挂卸零残留 |
| [PLAN-120](archive/120-desktop-ux-04-workspaces-motion.md) | 多区总览、平铺与浮动、可中断动效与 1/4/8 窗延迟采样 | 预览零焦点提交、实排与命中一致、热态反馈/切窗/切区帧预算达标 |
| [PLAN-121](archive/121-desktop-ux-05-notifications-acs.md) | 音乐空库通知、通知中心筛选撤销、AutoGet/AutoMan 摘要与提醒 | 真实收清与全关闭路径复位铃铛、清通知不取消任务、免打扰与脱敏生效 |
| [PLAN-122](archive/122-desktop-ux-06-tray-aunix-session.md) | Windows 宿主内托盘入口、能力分级与 Windows 系统输入（OS-080 未交付用系统路径） | 退出仅结束 AutoOS、中文候选贴边与密码区零泄露、无权限不假报成功 |
| [PLAN-123](archive/123-desktop-ux-07-auto-customization.md) | `test_shell_pack_lib_freshness`、两套内置变体与用户包隔离预览/超时回退 | 同源生成物校验通过、越权与陈旧件拒启、故障自动回退且保留窗口与数据 |

- V-01 · AC-01。核七案 Linux 已交件、V-00 Windows 补验件与实际运行版本。空采样、漏一格、同数换键、错版工具和无效录像均应拒绝。用 UX-01 同机基线和 UX-02 升级夹具。
- V-02 · AC-02、AC-05。拟请 10 名覆盖鼠标、键盘和中文输入的用户首次无教学完成下表，记录首试成功、误触、退回次数、用时、所需提示和复述。换账户复测迁移差异不重复计首试。

| 任务 | 应观察到的业务结果 |
|---|---|
| 整理四个常用应用，缩小橱窗，单放待办 | 取消、撤销、缩屏与重启均可找回，资料摘要不变 |
| 播放、勾待办、打开主窗 | 时钟和监视值动态，音乐三面同源，工作项只改一次，无重复播放 |
| 中文半句切区，从通知回工作 | 两窗两区、MRU、光标及文档正确，无串键，全程可用键盘 |
| 免打扰下处理失败与普通消息 | 横幅受控，失败可回任务，清除不取消，所有关闭动作复位铃铛 |
| Aunix 新户登录、断网重连、切输入与输出、锁屏唤醒 | 实体无线和音频与服务一致，失败可恢复，锁屏无泄露 |
| 用 Auto 换栏、引入错误并回退 | 错误定位，超时、坏包和连续故障可恢复，窗口与数据保留 |

- V-03 · AC-03。125%、150%、175%、200% 下核两套栏位、深浅原图、减少透明度、高对比、大字与双屏拔插。用键盘与真实读屏（Windows Narrator、Aunix 启用 Orca）核名称、角色、状态、顺序、还焦、隐藏窗不可达及候选避让。
- V-04 · AC-04。同机 1/4/8 窗逐组正反各 100 次，单窗按 UX-04 规则，60/120 Hz 分列。比较正常、减少动态与低功耗，记录最长无进展和丢帧。重应用与轻应用混跑。
- V-05 · AC-05。拟连续 8 小时混合播放、下载、编辑、通知、睡眠唤醒和切换，每小时记录内存与进程。另做 30 轮等负载开关与重连，等待队列回收，逐轮记录专属对象、挂载和孤儿进程。故障后回上版再登录，核服务与旧数据。

## 7. 验收标准

- AC-01　七案必验项、V-00 集中移交的 PLAN-117～123 全部 Windows x64 验收项及适用矩阵逐格有同版证据，零必验缺失、零未解决失败。平台报告明确排除与限制。
- AC-02　六项各至少 9/10 人首试无提示完成，分项计分。误投输入、误删资料、不可恢复桌面任一发生即修正重测。
- AC-03　合成后正文 ≥4.5:1，大字、边界、焦点 ≥3:1，焦点环 2 逻辑像素、图标命中 ≥32、触控 ≥44。无裁切、错位、焦点陷阱或只靠颜色传意，键盘和读屏可完成适用任务。
- AC-04　逐组热态反馈 P95 ≤50 ms，驻留窗可输入 P95 ≤120 ms。60/120 Hz 帧预算 16.7/8.3 ms，超两帧比例 <1%。正常切窗 90～120 ms、切区 180～240 ms、面板 140～200 ms，减少动态无平移、缩放或循环闪烁，淡变 ≤80 ms。错键、残影、漏窗零次。
- AC-05　无崩溃、卡死、泄露或业务丢失。各轮回收后已关实例专属资源及孤儿进程归零。T-02 按 UX-01 同机基线冻结内存容差与预热时长，再以相同空闲时点对照首末五轮中位数，漂移超限须查因并复验。恢复后数据和入口可读，组合债关闭附同版录像与日志。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-124/auto-os`，分支 `plan-124-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-05 归 work。后两项分别归 review 和 merge。

- [ ] T-01 接 UX-01 首败，按 `scripts/tests/test_v_shell_age.py` 与 §6（含 V-00 Windows 集中补验清单）拟定矩阵、统计夹具和拒收反控，新增检查，验 V-00、V-01 / AC-01。
- [ ] T-02 接 T-01 和七案 Linux/Aunix 通过，核 `apps.manifest`、`apps.pins.json`、候选及恢复件，在 `docs/reports/plan-124.md` 冻结设备、样本和矩阵，验 V-00、V-01 / AC-01。
- [ ] T-03 接 T-02，先在 Windows x64 跑全 V-00 补齐 PLAN-117～123 Windows 验收，再跨平台跑 V-02、V-03，报告逐项补验、首试数据、合成图与读屏记录，核 AC-01～AC-03。
- [ ] T-04 接 T-02，独占测量时段跑 V-04、V-05，附原始分位数、长稳与回退回读，核 AC-04、AC-05。
- [ ] T-05 接 T-03、T-04，汇总 `docs/reports/plan-124.md` 和 `docs/plans/DEBTS.md`，核 V-01～V-05 / AC-01～AC-05，签收或退回受影响项。
- [ ] T-06 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [ ] T-07 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-124` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/7，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-124` · `plan_revision: 2` · 按用户指示统一收口 Windows 验收：新增 V-00 集中补验矩阵，完整承接 [PLAN-117](archive/117-desktop-ux-01-window-regression.md)～[PLAN-123](archive/123-desktop-ux-07-auto-customization.md) 全部暂缓的 Windows x64 共享窗、缩放、输入与 `--strict-shell` 验收，作为关闭 `DEBTS.md#ace-desktop-interactions` 的前置条件。执行进度 0/7。

## 10. 待澄清事项

正式测试前由产品和验证负责人冻结参与者、设备和长稳周期。试用后请用户裁定首装双模板、底栏贴边、空闲岛显隐及权限提示密度。现有提案作为可检验目标，调整验收下限须先修订计划。
