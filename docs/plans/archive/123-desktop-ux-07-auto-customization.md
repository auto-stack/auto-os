---
roadmap_id: UX-07
plan_id: PLAN-123
status: archived
feature_name: desktop-ux-07-auto-customization
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-28
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-118", "auto-os/PLAN-119", "auto-os/PLAN-120", "auto-os/PLAN-121", "auto-os/PLAN-122"]
supersedes_spec_components: []
new_spec_components: [auto-os/shell/desktop-variants]
touched_goals: ["UX-07"]
affects: [auto-os/shell, auto-os/apps]
current_step: 7
total_steps: 7
---

# [PLAN-123] UX-07 · Auto 桌面变体、隔离预览与安全回滚

## 0. 变更摘要

让用户能用 Auto 改变桌面结构。先让两套内置布局使用同一组件合同，再在受限编译和进程隔离通过后，开放从复制源码、检查和预览到临时应用、保留或自动回退的完整流程。

## 1. 目标

**范围**　壁纸与主题预设、栏位和占位、条件组合、启动器与坞、组件跨度、岛、托盘、切换器呈现、获准快捷动作与应用扩展。以窗口、通知和业务实例原样保留为切换条件。

**非目标**　不引入 HTML 外壳、旧 VM、任意命令、进程内不可信本地库或任意热重载。不让用户包控制焦点裁决、认证、锁屏、隐私指示或救援入口。不上线包市场。

## 2. 架构方案

可信宿主保有 WM、动作授权与上次成功版本。内置和自定义变体消费相同版本化组件接口与只读增量投影。受检构建产物先在隔离进程预览，再临时替换呈现层。宿主仅在确认、健康及持久化回读通过后切换默认版本。

## 3. 技术栈

Auto 源包、AutoUI 编译五面、ACE 工具链、类型化消息与 RQ 受限表面，`auto-os-config` 负责编辑和恢复流程。按 r2 约定，本案先验 Spark Linux ARM64 共享窗及 Aunix 普通与自有会话，Vue 只验适用控件，AACE 按[交接路线](../../design/strategy/aace-m85-delivery.md)另验；Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §3、9、10](../../design/13-desktop-experience.md)、[UX-07 路线](../../roadmaps/autoos-desktop-experience.md#ux-07)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

- `shell/shell.at` 的 `NotificationToggle → SendCmd` 和 `__wm_notes_visible` 展示意图与投影分离。AutoUI `1940ef376b` 的 `crates/auto-ui-tools/src/run_vm.rs::run_desktop_shell` 拒绝解释式 `AUTO_SHELL_PACK`，`rust_ui.rs::collect_shell_face_infos/generate_shell_pack_lib_sources` 生成编译面，`test_shell_pack_lib_freshness` 找不到 OS 根时可跳过。设计 §9 的组件名尚属草图。
- [编译兼容合同](../../specs/shell/ace-desktop-and-app-compatibility.md)只覆盖批准的面与轨道。[主题策略](../../specs/shell/host-theme-policy-and-delivery.md)保留用户覆盖。[ACS 扩展边界](../../design/11-autoos-capability-system.md)没有授予任意桌面源码执行权。`auto-os-config/auto/src/front/desktop_page.at` 与 `desktop_store.at` 已有设置接缝。
- 接 UX-02 几何、UX-03 组件实例、UX-04 窗口、UX-05 通知、UX-06 状态及保留区。接口稳定可做内置试验，最终交付需分项通过，未交隔离能力不得解锁用户源码。

**交付前置**　[PLAN-118](118-desktop-ux-02-grid-migration.md)、[PLAN-119](119-desktop-ux-03-widgets-island.md)、[PLAN-120](120-desktop-ux-04-workspaces-motion.md)、[PLAN-121](121-desktop-ux-05-notifications-acs.md)、[PLAN-122](122-desktop-ux-06-tray-aunix-session.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **A · 内置。** 从 `shell/{shell,desktop,dashboard,switcher,notification_center}.at` 抽出有版本的可组合控件。底栏高 62、距边 12 与顶栏高 46 加独立底坞作为两份受检 Auto 样本。另演示改变方向、按任务状态显示组件、用键盘重排。可用区、绘制、命中和读屏树同一修订发布。小屏先收次要项，始终保留输入、当前区、退出、设置与恢复。主题、字号、密度、材质、动效和栏位独立。保留紫雷、茶舍原图、自选双槽和主题族，悬岩潮汐只供选择。
2. **接口。** 拟以兼容版本、入口、资源清单、所需权限及产物摘要描述包。字段按实例、修订和代次更新。动作限定于明示允许的类型和目标，宿主按当前区、窗口、实例和代次复核。仅已登记应用可提供获准的视图、摘要、跨度和动作。用户包无原始总线、其他窗草稿、原始按键、密码及未授权通知。授权撤回即取消订阅并拒绝旧回调。
3. **B · 用户源码准入。** AutoLang 承接语法、类型和限制检查，AutoUI 承接受限编译、生成物一致性和进程桥。T-03 先冻结编译与运行两端的 CPU、内存、资源、时间及消息预算和观察点，同时明确触发安全桌面的连续失败次数和重置时机。编译、预览与试用均隔离，拒绝未声明依赖、任意文件与网络访问及系统命令。无法证明隔离时仅 A 可用。资源越界、错误版本、缺资源、恢复路径被遮挡在应用前拒绝，给出源码文件、行和原因。单个扩展失败只撤挂该实例。
4. **预览和发布。** 设置中复制内置包、编辑、检查。样本或经授权脱敏快照只产生模拟动作，绝不发真实控制。用相同摘要核对通过检查、预览和试用的包，改变源码或权限即重验。拟在 `host/desktop/src/shell_variant.rs` 管理候选、上次成功与不可覆盖的内置安全包。先记试用态再挂候选，计时由可信宿主持有，暂按 15 秒未确认即撤销。确认后按[写安全](../../specs/shell/state-files.md)原子替换选择记录，重启核实际装载。
5. **风险与回退。** 试用进程无响应、断电、超时、撤权或保存失败均退上次成功版本。连续崩溃进入内置安全桌面，登录器或不可重绑恢复键可停用变体。坏件隔离留诊断，不重试死循环。救援与隐私层独立合成，不捕获用户正文。回退不终止业务进程、不覆盖布局或用户包源文件。

### 规范增量

- SD-01 · 修改 `docs/specs/shell/ace-desktop-and-app-compatibility.md` §2，从固定五面生成扩至同合同内置变体、版本和生成物核验，保留解释入口拒绝。AC-01、AC-02。
- SD-02 · 拟新增 `docs/specs/shell/desktop-variants.md`，定义此前未开放的用户包权限、预览隔离、试用提交和救援。AC-02～AC-05。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-07)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。按 r2 约定，本案在 Spark Linux ARM64 共享桌面窗口及 Aunix 会话完成全部变体、隔离与回退验收；Windows x64 共享窗与 Windows `test_v_shell_age.py --strict-shell` 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

AutoUI 树绑定目标 `AUTO_OS_ROOT`，执行 `cargo test -p auto-ui-tools test_shell_pack_lib_freshness -- --nocapture`，查实际比较的 `crates/shell-pack/src/lib.rs`，零命中或 SKIPPED 均无效。OS 侧在隔离 HOME/XDG 数据根与私有 X11 显示运行 `AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 bash scripts/desktop.sh iced --candidate-dir <已核目录>`，T-01 起补 `python3 -B scripts/tests/test_desktop_ux_07.py -v` 和真实设置走查。

- V-01 · AC-01。相同窗口、布局、铃铛和音乐队列下更换两份内置源码，单独切主题，窄屏和多 DPI 核边界。临时夹具故意使用旧生成物，再恢复同源版本，验证能检出漂移。
- V-02 · AC-02。可编译的方向调整与任务摘要为正控。语法、类型、接口错版、缺图、越界、遮挡恢复键入口、预览后改包、`AUTO_SHELL_PACK` 各自拒绝。核诊断阶段和在运行桌面。
- V-03 · AC-03。用无权限与最小授权包对照，预览点击、越权读写、超预算、撤权、旧代动作和扩展崩溃。分别在预算内、临界值和超限下核隔离进程、服务调用数、资源回收、其他视图与可信覆盖层。
- V-04 · AC-04。复制、编辑、预览、试用后确认，再次登录。另测撤销、超时、启动卡死、写满和选择替换前后强制退出。逐次核磁盘摘要、下一次实际装载及窗口状态。
- V-05 · AC-05。连续启动崩溃、上次成功包损坏和用户重绑冲突，分别从恢复键和登录器进安全桌面，禁用后再登录，确认无重试循环。

## 7. 验收标准

- AC-01　两套真实受检变体可分别重排，几何与输入一致，主题和用户配置独立，陈旧生成物不能通过。
- AC-02　合法 Auto 变体可编译，错误能定位且不干扰当前桌面。未通过准入的包零激活。
- AC-03　预览外部业务写入、敏感数据读取与旧代生效均为零。隔离和资源上限有实测反控，释放无孤儿进程。
- AC-04　只有确认并写入成功的版本跨重启生效。超时恢复由宿主独立触发，失败可回到上次可用包，窗口、队列、草稿和双槽不丢。
- AC-05　连续故障或两个候选均坏时内置桌面仍可操作，锁屏、隐私和救援始终可达。只交 A 不算整案通过。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-123/auto-os`，分支 `plan-123-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-05 归 work。后两项分别归 review 和 merge。

- [x] T-01 接 UX-02～06 稳定接口，盘点 `shell/*.at` 与 AutoUI `rust_ui.rs`，冻结版本、可信保留区与最小样本，补 §6 夹具，验 V-01、V-02 / AC-01、AC-02。
- [x] T-02 接 T-01，抽取五面并编译底栏与分离式内置变体，在 `shell/shell.at` 和设置入口复验 V-01 / AC-01。
- [x] T-03 接 T-01，核 AutoLang、AutoUI 与平台隔离交件，验证 `run_desktop_shell`、编译诊断与试用边界，V-02、V-03 / AC-02、AC-03。未通过时阻止 B。
- [x] T-04 接 T-02、T-03，在 `desktop_page.at` 对接经验证的设置流程及 `shell_variant.rs` 试用、确认与回退，验 V-03、V-04 / AC-03、AC-04。
- [x] T-05 接 T-04 和 UX-06 救援入口，验 V-01～V-05，拟写 `docs/reports/plan-123.md` 的版本、隔离与重启对照，核 AC-01～AC-05。
- [x] T-06 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-07 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-123` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/7，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-123` · `plan_revision: 2` · 按用户指示调整平台分工：本案先在 Spark Linux ARM64 共享桌面窗口与 Aunix 会话完成全部 V-01～V-05 / AC-01～AC-05 验收，Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。执行进度 0/7。
- 2026-12-28 · `stage: review` · `PLAN-123` · `plan_revision: 2` · `review_scope: final` · `outcome: needs_fix` · 基线 `auto-os@plan-123-dev:990b54f` + `auto-ui@os-123-dev:b1433dc2`（独立复审报告见 `plan-123-dev@13b6801` 的 [plan-123-review.md](../../reviews/plan-123-review.md)）。阻塞项 `F-01`（AC-01：`split_top_bar_dock` 顶栏实渲高 `~64px > top_inset 52px` 裁切窗口标题栏与桌面图标/小组件，试用横幅点击穿透误勾 `013-todo`，顶栏态控制中心锚位错位且回归 `__dock_position`）、`F-02`（AC-02/AC-03：准入未接真实 AutoLang/AutoUI 解析与类型检查，反例非法语法/类型/双空格禁导被放行 `admitted:true`；隔离预览子进程无真实编译与超时/内存资源限额反控）、`F-03`（AC-04/AC-05/T-04：`load_or_init` 在 `custom_variants_disabled=true` 时误覆已确认内置 `split_top_bar_dock`；`auto-os-config` `desktop_page.at` 零接线）。重开 `T-02`～`T-05`（进度 `1/7`，保留 `T-01`），`next: work` 返修后二审。
- 2026-12-28 · `stage: review` · `PLAN-123` · `plan_revision: 2` · `review_scope: final` · `outcome: pass` · 基线 `auto-os@plan-123-dev:c2aceb7` + `auto-ui@os-123-dev:559e6a04`（独立复审报告第 2 次见 `plan-123-dev@741a023` 的 [plan-123-review.md](../../reviews/plan-123-review.md)）。`F-01`～`F-03` 全部实测闭环，AC-01～AC-05 全绿（`test_shell_pack_lib_freshness` 1/1 零 SKIPPED、`shell-pack` 19/19、`desktop_variants` 4/4、`shell_projection` 9/9、`desktop_host` 43/43、`test_desktop_ux_07.py` 5/5、回归 `ux-06..01` 40/40、3 组独立 F-02 反例全拒、`Xvfb :199` 5 帧目视零裁切/零穿透/变体工坊 4 步全通/`Ctrl+Alt+Shift+R` 安全恢复）；Windows x64 与 `test_v_shell_age.py --strict-shell` 按 r2 移交 `PLAN-124`，`DEBTS.md#ace-desktop-interactions` 保持 `open`。进度 `6/7`，`next: merge`（T-07）。

## 10. 待澄清事项

AutoUI、AutoLang 与平台负责人在 T-03 以真实隔离试验确定支持子集和预算。产品负责人请用户依据试用裁定底栏默认是否贴边，试用 15 秒为评估值。若安全预览尚不可交付，只保留内置路径并报告 B 受阻。
- 2026-12-28 · `stage: work` · `PLAN-123` · `plan_revision: 2` · T-01～T-05 实施、真实子进程隔离预览与 `Xvfb :198` 实机回放完成（`auto-os@plan-123-dev:990b54f`，`auto-ui@os-123-dev:b1433dc2`）；等待独立复审（T-06）。
- 2026-12-28 · `stage: work` · `PLAN-123` · `plan_revision: 2` · 第 2 轮返修完成（闭环 `F-01` 顶栏 `68px` 工作区/网格与小组件同步、试用横幅防穿透、顶栏控制中心右上锚定与 `shell.dock.position=top` 兼容；`F-02` 真实 AutoUI 解析器 + 全标量类型/空白规范化策略 + 真实子进程超时与 RSS 强杀零孤儿；`F-03` 安全模式确认内置变体跨重启保留 + 宿主内嵌桌面变体工坊闭环；`auto-os@plan-123-dev:c2aceb7`，`auto-ui@os-123-dev:559e6a04`），等待第 2 次独立复审（T-06）。
- 2026-12-28 · `stage: merge` · `PLAN-123` · `plan_revision: 2` · 已合入 `auto-ui@master:559e6a04` 与 `auto-os@main`，完成归档（7/7）；Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 验收按 r2 移交 PLAN-124，`DEBTS.md#ace-desktop-interactions` 保持 `open`。
