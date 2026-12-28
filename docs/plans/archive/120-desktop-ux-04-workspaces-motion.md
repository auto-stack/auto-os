---
roadmap_id: UX-04
plan_id: PLAN-120
status: archived
feature_name: desktop-ux-04-workspaces-motion
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-28
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-117", "auto-os/PLAN-118"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/shell, auto-os/apps]
current_step: 7
total_steps: 7
---

# [PLAN-120] UX-04 · 虚拟桌面、窗口管理与切换动效

## 0. 变更摘要

将两窗两区的修复扩展到可命名、可恢复的工作现场。总览找空间，任务栏按启动顺序找应用，切换器按最近使用顺序找窗口。以键入正确性和实际呈现时序共同验收。

## 1. 目标

**范围**　工作区生命周期、跨区找回与移窗、多文档、启动器、平铺与浮动、缩略图、焦点、手势、可中断动效和性能优化。

**非目标**　工作区不承担账号隔离，不默认接管系统快捷键。排除独立合成器、AGE 游戏与 WebGPU 接入、替换引擎和应用文档序列化。

## 2. 架构方案

复用 UX-01 的窗口代次、区 ID 和提交点。工作区保存布局引用、固定项差异、窗口秩序与提醒偏好，用户级设备和持续任务共享。预览层只移动选择，确认后由宿主一次性提交输入路由和可见集。动画消费已提交的场景，不能成为收键条件。

## 3. 技术栈

Auto / AutoUI、Iced、RQ 与共享 wgpu，沿用[合成器设计 §3、6](../../design/04-rqhost-platform-and-compositor.md)和[AGE 路线 B1](../../design/10-v0.6-age-autoui-desktop-web-roadmap.md)。按 r2 约定，本案在 Spark Linux ARM64 共享桌面窗口首测，Aunix 与 Vue 依实际可用输入和渲染路径分列；Windows x64 共享窗与高刷/性能补验统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §3、6、10](../../design/13-desktop-experience.md)、[UX-04 路线](../../roadmaps/autoos-desktop-experience.md#ux-04)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

- [旧切换器](../../specs/shell/showdesk-ux-polish.md)召唤时冻结列表、预选第二项。[旧预览](../../specs/shell/dashboard.md) SD-05 在遮挡时冻结末帧。`shell/switcher.at` 已有 `Advance/Back/Pick/Escape`，`shell/shell.at` 另有工作区弹层。现版 AutoUI `1940ef376b` 的 `desktop_host.rs` 以应用名推断焦点，MRU 为空，布局名更新缺少实排证据。需用同应用多窗区分。
- [OS-075](../../reports/plan-075-delivery.md)在 225% 测过 1/4/8 窗启动、遮挡和回收。其内存与首帧结果不能替代切换延迟，保留 `OS075-RQ-LOAD` 首败。UX-01 后可先做窗口与测量，落盘和恢复等 UX-02。

**交付前置**　[PLAN-117](117-desktop-ux-01-window-regression.md)、[PLAN-118](118-desktop-ux-02-grid-migration.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **总览。** `shell/shell.at` 提供工作、休闲、空白模板和跳过、改名、图标、排序、复制、删除。复制只拷布局。移除非空区先列目标与全部窗口，整体迁移或取消，末区不可删。显示桌面独立往返，不计编号且不参与移窗与环切。`shell/desktop.at` 接布局和[壁纸选择归属](../../specs/shell/showdesk-wallpaper.md)。切区不切主题、不批量启动。仅向 UX-05 提供分区偏好键，免打扰送达由 UX-05 验证。按用户选择恢复获准窗口的引用、尺寸、层序、平铺比例与最近焦点，私密窗不存正文和预览，失败逐项重试。
2. **窗口。** `shell/switcher.at` 用区内窗口快照，显示文档名和未保存标志。新窗不插队，目标消失跳过，空表回桌面，缩略缺失先画标题和图标。悬停、方向键只变选择，Esc 还原，确认校验区、窗和代次后恢复最小化并更新 MRU。全区可见只加可见性，单实例默认回原窗，可明确移到此处。任务栏聚焦不重排，点前台项最小化，多窗可键盘展开，右键或长按管理固定项。
3. **启动和布局。** `auto-launcher` 补中英文名、动作、设置项检索及常用、最近、全部，无结果保留查询。仅有多实例能力才可在此新开，冷启动合并请求并反馈，超时仅显式重试一次。AutoUI `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_rq.rs` 接标题拖拽、双击最大化还原、边吸附预览松手提交、网格与主从平铺、浮动恢复。保持抓取点，尊重保存确认。移窗前结束组合输入并撤捕获，可信对话未完成时阻止换焦。
4. **手势与渲染。** 仅处理宿主交付的事件。局部键可重绑，保留 Ctrl+Tab 兼容选项并避开编辑器。自有会话才试 Super+数字、Super+方向、加 Shift 移窗、Super+Tab 与 Alt+Tab。三指滑动超过宽 30% 或达预先冻结的甩动阈值才切区，反向可撤销，边界阻尼，循环可选。连续反向从当前进度接手，只保留最新目标。复用 `visible_changes/window_layers`、有效代次缩略和裁剪，不逐帧 CPU 截图。背景、栏和岛保持稳定。
5. **风险与回退。** 动画结束回调不得恢复旧焦点。失帧先去模糊和视差，再短淡入，必要时关闭动效及预览。坏会话记录逐项隔离，恢复 UX-01 即时切换和上次完整布局。保留原应用实例与未保存数据，不强关窗口。

### 规范增量

- SD-01 · 修改 `docs/specs/shell/showdesk-ux-polish.md` SD-06、P041，由分区 MRU 补全多窗预览、单次提交、工作区生命周期与恢复。AC-01～AC-03。
- SD-02 · 修改 `docs/specs/shell/rqhost-assembly-and-fidelity.md` §4，从静态遮挡扩展到切换采样、降级、可见性与回收要求。AC-03、AC-04。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-04)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。按 r2 约定，本案在 Spark Linux ARM64 共享桌面窗口完成全部工作区、平铺、手势与呈现测点验收；Windows x64 共享窗验收（`pwsh -File scripts/desktop.ps1 -Track iced`）统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

启用 `AUTO_OS_RQ_METRICS=1 AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0` 在隔离数据根与私有 X11 显示上运行 `bash scripts/desktop.sh iced --candidate-dir <同版目录>`。T-01 新增 `python3 -B scripts/tests/test_desktop_ux_04.py -v` 核序列及采样，保留无插桩复测。

- V-01 · AC-01。两区各两窗，改名、调序、复制、移动带选区文档、全区显示、删除取消与确认、重启、私密恢复拒绝。核实例、选区、层序、固定项、提醒偏好和磁盘内容。再测主动显示桌面与选图带入两种返回。
- V-02 · AC-02。真多文档应用同名两窗和单实例各一组。预览时插窗、关闭目标、全部关闭、Esc、连按反向、未保存阻止、中文组合输入与快捷键冲突。反控注入已关闭窗同槽旧代确认，应无副作用。
- V-03 · AC-03。实际用键盘检索并跨区激活、冷启动连点、标题栏抓取还原、半屏、两种平铺及恢复。对照像素边界、窗口矩形与边缘收键。慢滑阈值两侧、甩动与取消分测。减少动态与正常模式比较最终状态。
- V-04 · AC-04。与 UX-01 同机同版应用、同画质、缩放和刷新率。1/4/8 窗各正反向各 100 次，单窗测跨区往返与恢复，不伪造第二窗。记录按键、首次合成、实际 present、从确认开始直到目标接受首次有效按键的时间、帧间隔 P50/P95/P99、超两帧占比、内存与回收。冷启动、热态、远程、低功耗分列。与 `AUTO_OS_RQ_NO_CULL=1` 的同版关闭裁剪试验对照，时间戳错序和漏样必须能检出。

## 7. 验收标准

- AC-01　区级状态独立，已选共享项持续，移窗无克隆，删除可取消，重开能逐项恢复。用户显式主题和双槽不变。
- AC-02　预览期间零焦点提交，确认一次，取消不改 MRU。错投键、残影、漏窗、未授权预览均为零。
- AC-03　标题栏、任务栏、启动器、总览和切换器鼠标与键盘结果一致。实排与命中一致，转场中断和降级后仍可操作。
- AC-04　按设计 §6.3，热态输入到首次可见 P95 ≤50 ms，驻留窗可输入 P95 ≤120 ms。正常模式切窗 90～120 ms、切区 180～240 ms，减少动态立即换焦、淡变 ≤80 ms。60/120 Hz 分别按 16.7/8.3 ms，热态间隔超过两个刷新周期的比例逐组 <1%。缺高刷设备或只有合成代理测点时该格待验。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-120/auto-os`，分支 `plan-120-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-05 归 work。后两项分别归 review 和 merge。

- [x] T-01 接 UX-01，在 `desktop_rq.rs` 事件到呈现路径核测点，冻结设备、甩动阈值及样本，新增 §6 用例并录 V-04 基线 / AC-04。
- [x] T-02 接 T-01，在 `shell/switcher.at`、`shell/shell.at` 接窗口快照和跨区焦点，验 V-02 / AC-02。
- [x] T-03 接 T-02 与 UX-02，在 `shell/desktop.at` 和工作区投影接总览、持久化、恢复与删除。验 V-01 / AC-01。
- [x] T-04 接 T-02，与 AutoUI、Launcher 对接 `desktop_rq.rs` 和 `shell/shell.at` 的窗口菜单、搜索、平铺与动效，验 V-02、V-03 / AC-02、AC-03。
- [x] T-05 接 T-03、T-04，回放 V-01～V-04，拟写 `docs/reports/plan-120.md` 的分组分位数、首败、资源与降级对照，核 AC-01～AC-04。
- [x] T-06 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-07 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-120` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/7，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-120` · `plan_revision: 2` · 按用户指示调整平台分工：本案先在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-04 / AC-01～AC-04 验收，Windows x64 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。执行进度 0/7。

- 2026-12-28 · `stage: work` · `PLAN-120` · `plan_revision: 2` · T-01 启动。共享计划在本仓 main，基线 `274adbd`，实施专树 `/home/zpm/autostack/.wt/os-120/auto-os`（`plan-120-dev`），同组 AutoUI `cec66c54`（`os-120-dev`）。临时产物根 `/home/zpm/autostack/plan-artifacts/plan-120/`。按 r2 约定在 Spark Linux ARM64 共享桌面窗口推进，Windows x64 验收统一归 PLAN-124。

- 2026-12-28 · `stage: work` · `PLAN-120` · `plan_revision: 2` · T-01～T-05 实施完成。候选提交：`auto-ui` `os-120-dev@d507824c`、`auto-os` `plan-120-dev@284f0364`；已签录 `plan-artifacts/plan-120/target/debug`（`ui-desktop` sha256 `393d7876...a12c98`、`auto-ui-tool` sha256 `5bdfaf8d...546255`）。Rust（`desktop_ux04` 4/4、`desktop_host` 37/37、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1）、Python（`ux04` 5/5、`ux03` 6/6、`ux02` 7/7、`ux01` 11/11）、组合体检 26/26 及私有 Xvfb 三轮真窗重放（插桩 / `NO_CULL`+冷启恢复 / 无插桩）全绿，转独立复审（T-06）。

- 2026-12-28 · `stage: review` · `PLAN-120` · `plan_revision: 2` · 第 1 次独立复审 `needs_fix`（doc-only `7f9086c`，复审记录见 `docs/reviews/plan-120-review.md`）。发现 4 项 Blocker（`F-01` 非连续区号冷启 clamp/删除确认取消/指纹漏区名/会话恢复未接线、`F-02` `window_mru` 丢最小化窗/switcher 缺 `all_workspaces` 与代次校验/多实例与守卫未接线、`F-03` 最大化窗标题栏 0px 按下误还原毁双击/`cancel_capture` 漏清 `snap_preview`/手势与搜索未接线、`F-04` V-04 含人工循环桩且真窗重放缺真实多窗呈现/键入采样与动画消费）与 1 项 Medium（`F-05` 规范与报告对账）。退回 `executing` 重开 T-01～T-05 进入 R2 返修。

- 2026-12-28 · `stage: work` · `PLAN-120` · `plan_revision: 2` · R2 返修完成（闭环 `F-01`～`F-05`）。新候选提交：`auto-ui` `os-120-dev@bfbecdeb`、`auto-os` `plan-120-dev@32ef46fc`；已重编并签录 `plan-artifacts/plan-120/target/debug`（`ui-desktop` sha256 `e2a651a4...076da2`、`auto-ui-tool` sha256 `ca35fdaf...da8da1`）。Rust（`desktop_host` 38/38、`desktop_ux04` 4/4、`desktop_widgets` 5/5、`desktop_layout` 8/8、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1）、Python（`ux04` 5/5、`ux03/02/01` 24/24）及真实双 ACE 窗（`011-calculator` + `012-clock`）四轮 Xvfb 重放（`present P95 15.84 ms`、`key_ready P95 54.64 ms`、`NO_CULL` 对照、非连续 `[id=3]` 反例 `ws: 3` 与无插桩复测）全绿，交回独立复审（R2）。

- 2026-12-28 · `stage: review` · `PLAN-120` · `plan_revision: 2` · 第 2 次聚焦独立复审 **`pass`**（Spark Linux ARM64 共享窗范围；Windows x64 与 120 Hz 实体高刷按 r2 移交 PLAN-124）。复审文档 [plan-120-review.md](../../reviews/plan-120-review.md)（doc-only `7350e85`），冻结 `reviewed_commit`: `auto-ui@bfbecdeb` / `auto-os@32ef46f`；首轮 `F-01`～`F-05` 全部闭环。
- 2026-12-28 · `stage: merge` · `PLAN-120` · `plan_revision: 2` · 已合入并归档（7/7）：`auto-ui` `master@b14cfdcc`、`auto-os` `main@fd9a015`；规范增量 SD-01（`showdesk-ux-polish.md`）与 SD-02（`rqhost-assembly-and-fidelity.md`）已随主干发布，实施报告见 [plan-120.md](../../reports/plan-120.md)。组合债 `DEBTS.md#ace-desktop-interactions` 保持 `open` 至 PLAN-124。

## 10. 待澄清事项

产品负责人在试用后请用户裁定首装是否提供工作与休闲双模板。T-01 由平台负责人冻结可交付手势、刷新率和输入采样终点，缺少的实机结果保留待验，不以模拟帧补齐。
