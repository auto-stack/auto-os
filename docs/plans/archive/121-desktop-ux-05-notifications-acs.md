---
roadmap_id: UX-05
plan_id: PLAN-121
status: archived
feature_name: desktop-ux-05-notifications-acs
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-28
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-117", "auto-os/PLAN-119", "auto-os/PLAN-120"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/shell, auto-os/communication]
current_step: 7
total_steps: 7
---

# [PLAN-121] UX-05 · 通知中心与 ACS 任务、通知及提醒接入

## 0. 变更摘要

先用音乐应用的空曲库通知修复消息上行、清除和铃铛复位。再让用户在同一中心查看进行中的下载与安装、处理失败、稍后提醒，并准确返回原工作区和任务。

## 1. 目标

**范围**　恢复真实通知管线，重构中心、横幅、未读、免打扰与历史。承接 ACS-07 的 Shell 消费、活动岛对账与提醒展示。接 AutoGet 和 AutoMan 的授权摘要，消费 Clock、Calendar、Todo 的触发结果。

**非目标**　不重做下载、安装、工作项主库、定时调度、授权服务或 ACS Studio。不把只读摘要升级成控制权，不让通知替用户批准操作。

## 2. 架构方案

应用或受管服务发事件 → 宿主核来源和代次 → 按事件版本合并历史与未读水位 → 一份快照驱动中心、横幅、铃铛与岛。用户意图返回原提供方，状态以回执与重查为准，视图的关闭、已读和清除独立于任务状态。

## 3. 技术栈

Auto / AutoUI、ACE 编译通知面、RQ 输入和[ACS 能力合同](../../design/11-autoos-capability-system.md) §5～7。按 r2 约定，以 Spark Linux ARM64 共享桌面窗口首验，COSMIC 与自有会话由 [PLAN-122](../122-desktop-ux-06-tray-aunix-session.md) 复验唯一送达路径，Vue 适用表面复用事件和权限语义；Windows x64 共享窗验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §5、6、8、10](../../design/13-desktop-experience.md)、[UX-05 路线](../../roadmaps/autoos-desktop-experience.md#ux-05)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

- AutoLang `167dd0a4c0` 的 `renderer.rs::push_notification` 有 `notes_enabled` 和尾条去重。[旧跳转合同](../../specs/shell/showdesk-ux-polish.md) SD-04/05 保留来源与 9+ 角标。`shell/notification_center.at` 的 `Escape/Close/OpenSource` 只在本地置隐藏或附发激活，旧注释假定打开即清未读。
- AutoUI `1940ef376b` 的 `desktop_host.rs::push_notes_surface` 使用默认空列表，`sync_shell_projection` 未读为零，`pump_shell` 消费 `notes_toggle` 却无逐条清除。`auto-music@34a1666` 的 `src/front/app.at` 有空库 `notify`。参见 [UI DEBT-025](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/plans/debts.md)与[组合债](../DEBTS.md#ace-desktop-interactions)。
- [ACS-07](../../roadmaps/autoos-capability-system.md#acs-07)为第二批，提供方摘要、动作、提醒调度分别验。按 [ACS-01 存量差异](../DEBTS.md#acs-downloads-contract)核真实策略，保留 [Work Items](../../specs/communication/work-items-featurepack-hosting.md) 文档与日程作用域。PLAN-114～116 的目录、发现与 Studio 交付不代表授权已存在。基础通知只依赖 UX-01。

**交付前置**　[PLAN-117](117-desktop-ux-01-window-regression.md)、[PLAN-119](119-desktop-ux-03-widgets-island.md)、[PLAN-120](120-desktop-ux-04-workspaces-motion.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **修复。** 在 AutoUI `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs` 与应用上行通道核 `DesktopBus` 来源。只信注册实例，限制应用可发的动词。`shell/notification_center.at` 的关闭钮、外点、Esc、跳转统一发幂等关闭意图，宿主更新 `__wm_notes_visible`，`shell/shell.at` 只读高亮。重复关闭不反开。`RebuildNotes` 的 ID、来源和内容同修订，对旧无来源记录显示说明。
2. **中心。** 右上手动关闭面板按正在进行、需要处理、最近分组。按来源、区、时间、未读筛选，同源同会话可展开，最多两个动作。方向键浏览、Tab 进动作、Delete 清除、Esc 还焦。打开不清未读，点正文或显式标记才读。清除只覆盖当前过滤快照的可清项，短时撤销按 ID 和版本合并，不复活已失效操作。进行中和必须处理项保留。
3. **策略。** `notes_enabled` 关闭时普通通知不入史、不弹、不计数。跨区默认静默，本区普通横幅约 5 秒，聚焦、悬停或读屏时暂停，连续只展开一张，消失不删史。分区、时段、分享与全屏免打扰只放行显式例外，结束给摘要。紧急权限限可信面。锁屏与投屏在投影前脱敏，敏感正文和验证码不入普通历史、日志或预览。普通历史先试最多 7 天或 200 条，先到先清，尊重来源禁存及用户更严设置。
4. **ACS 接入。** 复用 `apps.manifest`、[AutoGet 托管](../../specs/communication/downloads-featurepack-hosting.md)及 AutoMan 任务接口，按提供方和任务 ID 归并，在主体作用域内校验实例、修订与动作有效期。先只读，再按确认和实际授权提供暂停、继续、重试、取消。超时重查，回复丢失不盲重发。终态一次。沿 UX-03 同一活动身份和 UX-04 原区回跳，来源消失可查找应用。提醒引用原对象、触发时点与修订，稍后、改期、删除、时区与唤醒补偿交调度方。
5. **风险与回退。** 防错清、重启重播和越权。按[状态写安全](../../specs/shell/state-files.md)原子保存事件版本、已读及清除水位，先备份旧史。单独停用有问题的来源或动作，退到已验基础收件和只读摘要，保留提供方任务及免打扰偏好，重开核无重复。

### 规范增量

- SD-01 · 修改 `docs/specs/shell/showdesk-ux-polish.md` SD-04/05，由旧角标与应用级跳转扩展为宿主持有可见性、显式已读、区与文档定位。AC-01、AC-02。
- SD-02 · 拟新增 `docs/specs/shell/notification-center.md`，补充受权摘要、提醒、过滤撤销、历史和隐私合同。AC-02～AC-05。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-05)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。按 r2 约定，本案在 Spark Linux ARM64 共享桌面窗口完成全部通知、ACS 摘要与提醒验收；Windows x64 共享窗验收（`pwsh -File scripts/desktop.ps1 -Track iced`）统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

T-01 起新增 `python3 -B scripts/tests/test_desktop_ux_05.py -v` 验事件和回执轨迹。隔离 HOME/XDG 数据根与私有 X11 显示上以 `AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 bash scripts/desktop.sh iced --candidate-dir <已核目录>` 真机重放，使用空媒体库、测试下载、可恢复安装样本与独立日程库。

- V-01 · AC-01。空库发一条，实收、打开、逐条清除。分别经按钮、外点、Esc、来源跳转与铃铛关闭，重复旧关闭请求，对照宿主标志、像素、未读与焦点。
- V-02 · AC-02。两区混入同名消息、无来源旧记录、进行中及必处理项。未读筛选后清除，期间来新消息，再撤销、重启。核精确事件集合、9+、键盘访问和回到原文档光标。
- V-03 · AC-03。AutoGet 与 AutoMan 取相同局部 ID 的受控样本，并跑各自真实任务。乱序进度、失联、取消拒绝、丢回执、旧主体重连。核中心与岛、任务库、提供方实效和文件数。清通知后不许有取消调用。
- V-04 · AC-04。Clock、Calendar 和 Todo 各给可复验来源。跨时区和睡眠越过触发点，稍后再改期、删除和重启。用原对象版本和触发流水核到达次数。未获提供方交件的来源仍待验，不用 Shell 本地定时器补齐。
- V-05 · AC-05。锁屏、分享、全屏、分区免打扰与禁存来源，注入冒充系统身份的消息，查看辅助树、截图、落盘及日志。在现有宿主验证保护状态与脱敏输出，自有会话的真实锁屏收发由 UX-06 接续。超过条数和时间各测一次，重启核水位。

## 7. 验收标准

- AC-01　真实消息可收可清，任一关闭路径均同次复位铃铛并还焦，不穿透、不重复开启。
- AC-02　面板打开不改未读，筛选清除与撤销无误删。正文能回原区、原窗、原对象，失效有解释。热态反馈 P95 ≤50 ms，展开 140～200 ms，减少动态 ≤80 ms。
- AC-03　两提供方各自一任务一条、终态只提醒一次。无权限不能控制，动作成功有实效证据。断连重查、关闭中心、清除历史均无重复任务和额外落盘。
- AC-04　每次仍有效的提醒恰到一次，过期或删除后零误报。调度未交付时本项保持待验。
- AC-05　免打扰、超时暂停和保留上限生效，零抢焦、敏感泄露或伪授权。重启后不重播已清消息。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-121/auto-os`，分支 `plan-121-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-05 归 work。后两项分别归 review 和 merge。

- [x] T-01 接 UX-01 路由，跟踪 `auto-music/src/front/app.at` 至 `push_notes_surface`，新增 §6 回归并修复 `shell/notification_center.at` 关闭意图，验 V-01 / AC-01。
- [x] T-02 接 T-01，重构 `shell/notification_center.at` 与 `shell/shell.at` 的分组、操作和水位，验 V-02、V-05 / AC-02、AC-05。
- [x] T-03 接 T-01 与 ACS-07 首批摘要，消费 AutoGet、AutoMan 授权路径，核 `apps.manifest` 与提供方回执，验 V-03 / AC-03。
- [x] T-04 接 T-02 与调度方交件，在 `shell/notification_center.at` 接提醒引用和稍后，验 V-04 / AC-04。
- [x] T-05 接 T-02～T-04、UX-03 活动接口及 UX-04 归属接口，联验全链，拟写 `docs/reports/plan-121.md`，核 V-01～V-05 / AC-01～AC-05，移交 UX-06。
- [x] T-06 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-07 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-121` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/7，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-121` · `plan_revision: 2` · 按用户指示调整平台分工：本案先在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-05 / AC-01～AC-05 验收，Windows x64 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。执行进度 0/7。

- 2026-12-28 · `stage: work` · `PLAN-121` · `plan_revision: 2` · T-01 启动。共享计划在本仓 main，基线 `e9f1325`，实施专树 `/home/zpm/autostack/.wt/os-121/auto-os`（`plan-121-dev`），同组 AutoUI `b14cfdcc`（`os-121-dev`）。临时产物根 `/home/zpm/autostack/plan-artifacts/plan-121/`。按 r2 约定在 Spark Linux ARM64 共享桌面窗口推进，Windows x64 验收统一归 PLAN-124。

- 2026-12-28 · `stage: review` · `PLAN-121` · `plan_revision: 2` · `review_round: 1` · `verdict: needs_fix` · `reviewed_commit: auto-os@f68bc70 / auto-ui@de3b4138` · 独立复审通过 AC-01 真实音乐空库上行与 DEBT-025 幂等关闭，并登记 `F-01`～`F-04`（宿主 ACS/提醒/活动岛实接、横幅渲染与 DND/Priority 区分、键盘高亮/Tab/右上锚定/UTF-8 边界与宿主热态 P95、报告与规范对齐），退回 `executing` 在 `.wt/os-121` 返修。详见 `docs/reviews/plan-121-review.md`。

- 2026-12-28 · `stage: review` · `PLAN-121` · `plan_revision: 2` · `review_round: 2` · `verdict: pass` · `reviewed_commit: auto-os@41faf3f / auto-ui@158a618d` · 独立复审第 2 轮确认 `F-01`～`F-04` 全部闭环，独立 `Xvfb :197` 实机截图验证右上角横幅与通知卡片、21 次热态宿主操作 `P95 = 0.603 ms ≤ 50 ms`，批准 `SD-01`/`SD-02` 发布并放行合并。详见 [plan-121-review.md](../../reviews/plan-121-review.md)。
- 2026-12-28 · `stage: merge` · `PLAN-121` · `plan_revision: 2` · `outcome: archived` · `auto-ui` `master@b08edd81`、`auto-os` `main@645762c` 已串行合入；Windows x64 共享窗验收移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，COSMIC/自有会话与真实锁屏收发移交 [PLAN-122](../122-desktop-ux-06-tray-aunix-session.md)，`DEBTS.md#ace-desktop-interactions` 保持 `open` 至 PLAN-124 闭环。执行进度 7/7。

## 10. 待澄清事项

ACS 负责人在 T-03、T-04 前分别确认摘要版本、动作权限及调度所有者，缺项只阻对应接入。历史上限与撤销窗口由产品和隐私负责人在试用前确认，扩大留存范围须先请用户裁定。
