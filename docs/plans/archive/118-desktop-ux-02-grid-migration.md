---
roadmap_id: UX-02
plan_id: PLAN-118
status: archived
feature_name: desktop-ux-02-grid-migration
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-27
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-117"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/shell, auto-os/apps]
current_step: 7
total_steps: 7
---

# [PLAN-118] UX-02 · 统一网格、应用与资料橱窗及旧布局迁移

## 0. 变更摘要

让 1×1 快捷方式、应用橱窗、资料橱窗和独立组件共用一张网格。升级先预演旧布局，用户能看清物品去了哪里，取消整理或降级仍能回到原桌面。

## 1. 目标

**范围**　恢复按壁纸记忆和隐藏项，重构坐标、编辑事务与持久化，新增橱窗、暂存、输出组合记忆与组件插槽。

**非目标**　桌面不放散置文件。资料 v1 只读，不搬移、重命名、删除或自动归类文件，不直接遍历未授权目录。活视图与岛交 [PLAN-119](../119-desktop-ux-03-widgets-island.md)，窗口平铺交 [PLAN-120](../120-desktop-ux-04-workspaces-motion.md)。

## 2. 架构方案

AutoOS 保存对象目录、位置记录和编辑草稿。AutoUI 把安全区、栏与岛的占位换算成统一矩形，交给绘制、命中、拖影和辅助技术。Explorer 负责目录授权与受限读取。工作区与输出只改变视图位置，文件和业务数据仍在原主。

## 3. 技术栈

Auto / AutoUI 编译面，逻辑像素与物理边界统一换算，版本化状态文件、修订检查和同目录原子替换。按 r2 约定，本案先在 Spark Linux ARM64 共享桌面窗口（X11 / Xvfb + 生产 Rust ACE）首验，Vue 适用控件及 Aunix 实际输出另验；Windows x64 共享窗验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §3、4、10](../../design/13-desktop-experience.md)、[UX-02 路线](../../roadmaps/autoos-desktop-experience.md#ux-02)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

- [图标合同](../../specs/shell/showdesk-icons.md)保留列主序、48 px 位图和 6 px 拾取门槛。[壁纸合同](../../specs/shell/showdesk-wallpaper.md) SD-03～05 规定返回归属、指纹和深浅双槽。旧 [Dashboard](../../specs/shell/dashboard.md) 从 8×3 调为右上 8×2，卡高 152，挤不下会缩列并裁切。
- `shell/desktop.at` 的 `IconPress/BlankDrop/MenuRemove` 与 AutoUI `1940ef376b` 的 `desktop_host.rs::desktop_icon_cells/parse_positions_csv/wallpaper_layout_key_for` 可定位旧入口和坐标。`desktop_surface_snapshot` 按固定的 `SHELL_BAND_H`（56）留位，行数限制为 4～24。新橱窗、按真实占位重算和整轮撤销尚待接通。`host/desktop/src/entry_migration.rs` 已处理 `kanban` → `013-todo`，应读取其结果。
- 按[入口与资料裁定 §5](../../design/strategy/desktop-organization-deskbox-reference.md)先比较 Explorer 的命名视图与共享组件。[写安全](../../specs/shell/state-files.md)晚于壁纸页的整文件覆盖风险记录，需在编译宿主实查读写路径。接 UX-01 稳定区 ID，不能等 UX-03 完成才提供网格。

**交付前置**　[PLAN-117](117-desktop-ux-01-window-regression.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **几何。** 在 `shell/desktop.at` 与 AutoUI `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs` 的 `desktop_surface_snapshot` 对齐新结构。可用宽高 W/H 先扣栏、岛、安全区和留白。整格居中，列行数分别为 `floor((W+8)/88)`、`floor((H+8)/80)`，下限 0。零基锚点，跨度 w×h 的内容为 `(88w−8)×(80h−8)`，相邻边共用一次像素取整。组件按声明的最小、首选、最大跨度适配。新户左上时钟和常用项，右侧日程与待办，中间留白，茶舍右侧题字留空。仅首装建议位，允许空桌面。
2. **编辑。** 笔钮、右键、长按进入，冻结业务点击。普通模式单击选中、双击或 Enter 打开，遵守单击偏好。支持锁定、多选、框选建组、把手缩放、方向键移动、Shift 加方向键缩放、Enter 编辑、Delete 移除引用。位移小于 6 不拾起，拖动保留原格并标冲突，只允许显式等尺寸交换或指定投放。整组原子提交，Esc 先退手势再退本轮，Ctrl+Z 与重做可逆，完成才写。
3. **两类橱窗。** 应用支持命名、折叠、排序、从启动器添加、显式移入或复制、滚动余量和预览拆散。资料由 `auto-explorer/src/front/app.at` 及其组件提供经用户选择的非桌面目录列表、缩略与打开方式。先探测编译命名视图能否独立挂载，否则用共享组件与只读授权代理。每次访问复核目录身份与权限，失联保留引用、遮住内容并允许重选。两路均不可用时阻塞资料验收。
4. **迁移。** 对象持稳定 ID、类型、来源、实例、配置及许可引用。位置键含用户、区 ID、稳定输出组合、壁纸键，记录锚点、跨度、锁定及折叠。新壁纸或新工作区只继承一次，显式全区对象才共享。`wallpaper_path_dark/light` 供给活跃 `wallpaper_path`，保留单值播种与用户自选。路径斜线归一、ASCII 小写后沿用 FNV-1a 64 位，先读 `shell.desktop.positions.wp/<fp>` 再读 `shell.desktop.positions`，空、纯色、内置取底稿。`id=c:r` 同 ID 末值胜。保留 `shell.desktop.icons`、`shell.desktop.hidden`、自定义项及固定栏区别，先落已定位图标再列主序补位。
5. **保全。** `shell.dashboard.enabled` 缺键才发现全部，显式空保持空。`shell.dashboard.span.<app>` 的 1/2 取 2，3 取 3，其余读旧声明再回 2。保留 main/system 筛选、旧序和一次保持旧排列选项。缺 App 给可修复占位。换屏、旋转、换栏依次尝试原位、按曼哈顿距离找最近空位（同距按行再按列）、注明原因后暂存，接回原屏恢复，临时适配不覆盖原数据。
6. **风险与回退。** 先只读列出迁入、缺失、暂存、忽略与原因。拟在 `host/desktop/src/desktop_layout.rs` 编排独立版本快照，迁移标记与内容同一提交。锁内重读合并，校验修订、备份、刷新临时文件再替换，重读成功才确认。新布局取锁失败或冲突不覆盖，重新预演。保留旧结构不双写，坏版退上次成功快照或旧读路，显式提示未保存变更。

### 规范增量

- SD-01 · 修改 `docs/specs/shell/showdesk-icons.md` SD-01/04，从单格图标到混排矩形、整理事务、暂存和只读目录。AC-01～AC-03。
- SD-02 · 修改 `docs/specs/shell/showdesk-wallpaper.md` SD-04/05，从每壁纸 CSV 扩到分区分屏继承与独立版本恢复。AC-04、AC-05。
- SD-03 · 修改 `docs/specs/shell/dashboard.md` SD-01/04，从固定框裁切过渡到旧配置映射与独立插槽。AC-01、AC-04。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-02)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。按 r2 约定，本案在 Spark Linux ARM64 共享桌面窗口完成全部业务、几何、迁移与断写验收；Windows x64 共享窗验收（`pwsh -File scripts/desktop.ps1 -Track iced`）统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

T-01 新增 `python3 -B scripts/tests/test_desktop_ux_02.py -v` 跑几何、导入和断写夹具。在隔离 HOME/XDG 数据根与私有 X11 显示上运行 `AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 bash scripts/desktop.sh iced --candidate-dir <已核目录>`，按真实输入复验并从新进程读盘。

- V-01 · AC-01。1×1、4×4、8×3、资料 4×2 至 8×4 和 3×2 组件混排。4×4 为 344×312，8×3 为 696×232。125%～200% 取四角、间隙与共享边像素核命中，缩屏到零可用格再恢复。
- V-02 · AC-02。分别移动 5 和 6 逻辑像素，交错锁定项、多选撞格、撤销重做、Esc、失焦和完成。用键盘完成同一流程，核对象 ID 集、格矩形、重启结果与业务调用数，记录 100 次拖动到首次可见反馈的时差。
- V-03 · AC-03。合成目录含子目录和重名文件。选桌面、越界引用、授权目录、卸盘、撤授权、恢复及解散。对照前后文件名、数量和字节摘要，撤权后旧缩略不可见。
- V-04 · AC-04。旧 A/B 壁纸、纯色、重复坐标、隐藏、自定义、旧看板、失装应用、跨度 1/2/3/非法、空与缺失 enabled。连启两次，改一壁纸、拔插双屏后对照其他键和迁移计数。
- V-05 · AC-05。并发写无关键、同修订竞争、只读盘、替换前断电和损坏新版。分别复开新版与旧版，比对原始字节、备份、事务结果和重试。

## 7. 验收标准

- AC-01　各跨度实图与命中、读屏范围一致，换屏不丢对象、不静默裁切，原位可恢复。
- AC-02　冲突和取消零持久副作用，完成仅一版，编辑时零业务误触，移除入口不卸载。热态拖动到拖影反馈 P95 ≤50 ms，不在输入线程等待读盘或缩略图。
- AC-03　只显示授权且可读的资料，移除橱窗不改原文件，应用组拆散可完整找回。
- AC-04　预演清单逐项对得上，迁移幂等。深浅原图、自选、显式空、布局及邻区配置均可回读。
- AC-05　无撕裂或并发丢写。失败有原因、可重试、可降级，重启后的读取验证恢复有效。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-118/auto-os`，分支 `plan-118-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-05 归 work。后两项分别归 review 和 merge。

- [x] T-01 接 UX-01 区 ID，核 `entry_migration.rs` 与 `desktop_surface_snapshot` 的顺序及 Explorer 两条接缝，新增 §6 夹具，验 V-01、V-03、V-04 / AC-01、AC-03、AC-04。
- [x] T-02 接 T-01，落实 `desktop_layout.rs`、`shell/desktop.at` 和 AutoUI 共用矩形，交付对象、占格与实例接口，验 V-01 / AC-01。
- [x] T-03 接 T-02，在 `shell/desktop.at`、`shell/shell.at` 接整理、橱窗与暂存，消费已验证 Explorer 只读视图，验 V-02、V-03 / AC-02、AC-03。
- [x] T-04 接 T-02，接 `shell/dashboard.at` 的旧跨度与 `desktop_layout.rs` 预演、持久化及恢复，验 V-04、V-05 / AC-04、AC-05。
- [x] T-05 接 T-03、T-04，在真窗重放 V-01～V-05，在拟新增 `docs/reports/plan-118.md` 给出迁移对账与跨屏证据，核 AC-01～AC-05。
- [x] T-06 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-07 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-118` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/7，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-118` · `plan_revision: 2` · 按用户指示调整平台分工：本案先在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-05 / AC-01～AC-05 业务验收，Windows x64 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。执行进度 0/7。

- 2026-12-27 · `stage: work` · `plan_revision: 2` · T-01 启动。共享计划在本仓 main，基线 `1851144`，实施专树 `/home/zpm/autostack/.wt/os-118/auto-os`（`plan-118-dev`），同组 AutoUI `ecf95d0f`（`os-118-dev`）。临时产物根 `/home/zpm/autostack/plan-artifacts/plan-118/`。按 r2 约定在 Spark Linux ARM64 共享桌面窗口推进，Windows x64 验收统一归 PLAN-124。

- 2026-12-27 · `stage: work` · `PLAN-118` · `plan_revision: 2` · `status: execution_done` · T-01～T-05 实施与 Spark Linux ARM64 共享桌面窗真机重放完成（5/7）。提交：`auto-os` `plan-118-dev@57eeb22`、`auto-ui` `os-118-dev@e70bf676`；已核候选目录 `/home/zpm/autostack/plan-artifacts/plan-118/target/debug`（`ui-desktop` SHA-256 `283c5678...`、`auto-ui-tool` `409c92e4...`、`auto` `5bee231a...`）。Explorer 探针选定 Seam B；Rust 单元 `desktop_layout` 4/4、`desktop_host` 33/33、`desktop_config` 30/30、`shell-pack` 14/14、`freshness` 1/1，Python `test_desktop_ux_02.py` 7/7、`test_desktop_ux_01.py` 11/11 全绿；私有 Xvfb `:176` 三轮实机重放（旧布局迁移 + 右键整理/点击冻结/Esc 放弃、幂等重启、损坏主文件 `.bak` 自愈）全通过；热态拖动 P95 = 0.0011 ms（≤50 ms）。报告：`docs/reports/plan-118.md`；规范增量：SD-01～SD-03。Windows x64 验收按 r2 移交 PLAN-124。移交 T-06 独立复审。

- 2026-12-27 · `stage: review` · `PLAN-118` · `plan_revision: 2` · `review_scope: final` · `outcome: needs_fix` · 首轮独立复审（基线 `auto-os@57eeb22` / `auto-ui@e70bf676`，复审仅文档提交 `72a8ed9`，正式记录 [plan-118-review.md](../../reviews/plan-118-review.md)）：单测/夹具/Xvfb `:177` 均通过，但发现 5 项阻断/中级问题：`F-01` 真窗渲染与命中未消费 `self.grid`（仍读旧 storage 且硬编码 `COLS=8`）、`F-02` `PointerMoved` 未驱动实拖幽灵、Dashboard 卡片未受编辑冻结、图标菜单未清 `.menu_id`、双写旧 `desktop-storage.json`、`F-03` 橱窗未接活渲染且 `commit_dissolve` 丢失暂存成员、`resolve_folder_entry_readonly` 漏 `(dev, ino)` 复核、`F-04` 切区/换壁纸未同步 `self.grid`、合并写漏 3 个顶层字段、`FallbackLegacy` 缺提示且 `shell/dashboard.at` 未接入、`F-05` SD-01..03 符号/章节锚点修正。重开 T-02～T-05（进度 1/7），回返 `/auto-plan:work` 返修。

- 2026-12-27 · `stage: work` · `PLAN-118` · `plan_revision: 2` · `status: execution_done` · 第二轮返修闭环 F-01～F-05（5/7）：`auto-os` `plan-118-dev@40d0f2c`、`auto-ui` `os-118-dev@58536c2f`；重签候选 `ui-desktop` SHA-256 `38a662a4...`、`auto-ui-tool` `fe340258...`、`auto` `5bee231a...`。实测：`desktop_layout` 7/7（0.08 s）、`desktop_host` 34/34（0.47 s）、`desktop_config` 30/30（0.27 s）、`shell-pack` 14/14（0.04 s）、`freshness` 1/1（1.64 s）、`test_desktop_ux_02.py` 7/7（0.145 s）、`test_desktop_ux_01.py` 11/11（0.197 s）及 Xvfb `:176` 三轮真窗重放全绿。移交 T-06 第二轮独立复审。

- 2026-12-27 · `stage: review` · `PLAN-118` · `plan_revision: 2` · `review_scope: final` · `outcome: needs_fix` · 第二轮独立复审（基线 `auto-os@40d0f2c` / `auto-ui@58536c2f`，复审仅文档提交 `489f890`，正式记录 [plan-118-review.md](../../reviews/plan-118-review.md)）：首轮 `F-01`～`F-05` 全部闭环；Xvfb `:177` 缩窗反例（`1280×800 → 1100×700` 后进整理态）实测检出唯一阻断回归 `R2-01`：`desktop_grid.rs::find_best_fallback_key` 切分 `LayoutKey` 未去 `ws:`/`out:` 前缀且 `enter_edit()` 提前改写 `self.doc`，导致缩窗进整理与 Esc 后 `visible: 5 → 0`。重开 T-05（进度 4/7），回返 `/auto-plan:work` 精修 R2-01。

- 2026-12-27 · `stage: work` · `PLAN-118` · `plan_revision: 2` · `status: execution_done` · 第三轮返修闭环 R2-01（5/7）：`auto-os` `plan-118-dev@a3657d0`、`auto-ui` `os-118-dev@1308cc1b`；重签候选 `ui-desktop` SHA-256 `43b502d3...`、`auto-ui-tool` `35275046...`、`auto` `5bee231a...`。`desktop_layout` 8/8、`desktop_host` 34/34、`test_desktop_ux_02.py` 7/7、`test_desktop_ux_01.py` 11/11 全绿，Xvfb `:176` `1280×800 → 1100×700` 缩窗后 `edit_enter`/`edit_esc_discard` 均保持 `visible: 5` 零丢失。移交 T-06 第三轮独立复审。

- 2026-12-27 · `stage: review` · `PLAN-118` · `plan_revision: 2` · `review_scope: final` · `outcome: pass` · 第三轮独立复审（基线 `auto-os@a3657d0` / `auto-ui@1308cc1b`，复审仅文档提交 `0980021`，正式记录 [plan-118-review.md](../../reviews/plan-118-review.md)）：`F-01`～`F-05` 与 `R2-01` 全部闭环，Rust/Python 全部测试（8/8、34/34、30/30、14/14、1/1、7/7、11/11）及 Xvfb `:177` 三轮真窗重放（含 `1280×800 → 1100×700` 缩窗后 `edit_enter`/`edit_esc_discard` 保持 `visible: 5`）全通过（6/7）。Windows x64 验收按 r2 仍归 PLAN-124。
- 2026-12-27 · `stage: merge` · `PLAN-118` · `plan_revision: 2` · `status: archived` · 已合入 `auto-ui@master`（`05c8068f`）与 `auto-os@main`（`34f0d29`），发布规范增量 SD-01～SD-03，更新路线图 [autoos-desktop-experience.md](../../roadmaps/autoos-desktop-experience.md#ux-02) 及报告 [plan-118.md](../../reports/plan-118.md)，移交归档（7/7）。

## 10. 待澄清事项

Explorer 与 AutoUI 负责人在 T-01 交付最小只读目录与撤权探针结果，按 §5 选择接缝。首装布局在用户试用前只作为可跳过建议，禁止覆盖旧用户摆放。
