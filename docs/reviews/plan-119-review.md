# PLAN-119 r2 · Linux 独立正式复审（第 1 次）

2026-12-27 · 第 1 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/archive/119-desktop-ux-03-widgets-island.md) · [实施报告](../reports/plan-119.md)

**结论：`needs_fix`（退回 `executing` 返修，不放行合并）。** 本轮独立复审在冻结基线与已签录 debug 制品上复验了全部 Rust 单测（`desktop_widgets` 4/4、`desktop_host` 35/35、`desktop_layout` 8/8、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1）、Python 端到端及回归测试（`test_desktop_ux_03.py` 6/6、`test_desktop_ux_02.py` 7/7、`test_desktop_ux_01.py` 11/11）、组合元数据体检（26/26）以及全新私有显示 `Xvfb :179` 真窗重放与反例探测：纯逻辑核心 `ui::desktop_widgets` 与 `--ux03-op` CLI 夹具均绿灯且全部新增用例实测远低于 10 s 门禁；然而，深度代码审查与 `Xvfb :179` 实机反例揭示 **3 项阻塞性契约缺陷（`F-01`～`F-03`）与 1 项中危规范增量缺陷（`F-04`）**：
1. **`F-01`（Blocker）**：四源桌面小组件并非编译 `view mini` 挂载，而是宿主硬编码的 4 张 Rust Iced 卡片，且 `TodoProvider` / `MusicProvider` / `ClockProvider` 各自在宿主内持有第二份待办 JSON / 硬编码双曲目假播放器 / 硬编码 UTC+8 计时器，与真实 `013-todo`（`work-items.fpack/1` / SQLite）、`020-music-player`、`012-clock` 主窗完全不共享业务状态，直接违反 §1、§2、§5.1、§5.2 与 AC-01/AC-02。
2. **`F-02`（Blocker）**：`Xvfb :179` 实机复现**活动岛点击穿透底层小组件**——在 `1280×800` 下展开活动岛并点击岛内 `(760, 62)`，穿透触发底层 `013-todo` 勾选并将 `todo-work-items.json` 由 `rev: 1, write_count: 0` 改写为 `rev: 2, write_count: 1`；此外真窗忽略源内 `// dashboard span: 3` 声明（`012-clock`/`013-todo` 被压成 `2×2`）、缺失双击空白开窗、断线 `[重试]` 死路、编辑态阻断小组件拖移。
3. **`F-03`（Blocker）**：活动岛 `sync_island_from_providers()` 每秒以 `pinned: false` 覆盖计时器钉住态且暂停计时器即删除条目；悬停/拖动冻结、无鼠标轮切、复制到桌面网格、全屏/投屏/锁屏/减少动态标志在真桌面宿主中零接线；切工作区 2 后 `desktop_widgets_view` 未校验 `m.visible` 仍绘制冻结卡片、`on_tick` 返回值被丢弃未唤醒重绘、`pending_launches` 在启动失败时永久泄漏。
4. **`F-04`（Medium）**：`SD-01` 未按 §5 修订 `dashboard.md` 旧 `SD-01～04` 而仅文末追加 `SD-07` 致规范内部矛盾，且 `SD-01`/`SD-02` 提前宣称未接线能力已交付，暂不批准发布。

---

## 1. 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity / Gemini subagent），无本案实施上下文，未修改任何产品源码、测试代码、子模块指针或 `.autoos/specs.json`，未触碰 `/home/zpm/autostack/auto-os` 与 `/home/zpm/autostack/auto-ui` 主检出（保留其上无关 `spark-desktop-parity` WIP），仅在 `.wt/os-119/auto-os` 追加文档专提交记录本复审结论。
- **批准计划快照**：共享主检出 `auto-os` `main@a8dc62890c37144d85f9450be886d861a24b7289`（计划文件 blob `cdd87285875afe8024d2706272b48fc170b418ea`），`plan_revision: 2`，`status: execution_done`，`current_step: 4/6`。`# [PLAN-119]` 至 `## 9. 复审记录` 标题行（LF 规范化）UTF-8 语义指纹 SHA-256 为 `9b5803fd18b63ce4a17bdae7121da2f4dc9efa2bac896bb13fe4fd9fe6a6740c`。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-119`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-119-dev` | `31238dc` | `59eb1f11fa023b938daad6580e20755b34e93e52` | clean（本复审文档单独 doc-only 提交） |
| `auto-ui` | `os-119-dev` | `05c8068f` | `92e2f1ca7ee5a7e4cf476b5e62d4cc6bd054d7f0` | clean |

- **只读兄弟仓（9 仓全 clean）**：`auto-lang@46dc107c17`、`auto-man@599270eb59`、`auto-down@ec81459e1b`、`auto-parser@216385f974`、`auto-web@f5ea2536d5`、`auto-tools@339b0b4530`、`auto-get@0b49579e97`、`auto-jade@3a63e0322f`、`auto-lookup@536787cb1b`。
- **已签录候选目录复核（`/home/zpm/autostack/plan-artifacts/plan-119/target/debug`）**：

| 制品 | `ace-candidate.json` SHA-256 | 独立 `sha256sum` 实测 | 一致 |
|---|---|---|---|
| `ui-desktop` | `34c1fe23409c0fad849139b57cdd6c1f87995b1eeb1a3441709bbf7cb488e3b1` | `34c1fe23409c0fad849139b57cdd6c1f87995b1eeb1a3441709bbf7cb488e3b1` | PASS |
| `auto-ui-tool` | `f3983db294af9c1b9fb7759024387f2e8a86b9430ed351e9347c7d60c37d3e51` | `f3983db294af9c1b9fb7759024387f2e8a86b9430ed351e9347c7d60c37d3e51` | PASS |
| `auto` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | PASS |

- **仓库健康与禁令检查**：
  - `.autoos/specs.json` 写检查：`auto-os`（`31238dc..59eb1f1`）与 `auto-ui`（`05c8068f..92e2f1ca`）提交差异中均无 `specs.json` 变更（PASS）。
  - `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**（`apps.pins.json`，已退役 `auto-kanban`）。
- **平台范围与覆盖边界（r2）**：本轮按 `plan_revision: 2` 在 Spark Linux ARM64 共享桌面窗口（私有 `Xvfb :179` 1280×800×24、XTest、生产 Rust ACE + 编译 Shell、隔离 HOME/XDG/存储/配置/布局/待办路径）执行独立验收；Windows x64 共享窗验收（`scripts/desktop.ps1`）按 r2 约定统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows。

---

## 2. 验收映射（AC-01～AC-04 / V-01～V-04）

| AC / V | 库与 CLI 夹具验证 | 真实共享桌面窗口与代码审查验证 | 当前结论 | 阻塞项 |
|---|---|---|---|---|
| **AC-01 / V-01** 四源编译 `view mini` 真变更、源值对照、拒绝静态启动卡/伪声明 | PASS（`desktop_widgets::v01`、`--ux03-op probe_mini_views` / `v01_live_sources`） | **FAIL**：`validate_mini_view_source` 仅做 `.at` 文本扫描；`desktop_widgets_view` 硬编码 4 张 Rust 卡片而非编译 `view mini` 挂载；`desktop_host.rs:539` 硬编码 `span: "2"` 致 `012-clock`/`013-todo` 在真窗丢失 `span: 3`；旧版窗口上层静态启动卡 `dashboard_cards()` 仍在；`ClockProvider` 硬编码 UTC+8 | **FAIL** | **F-01, F-02** |
| **AC-02 / V-02** 待办单写重开仍在、音乐三面同曲同秒与单播放实例、关窗保活、双击开窗 | PASS（`desktop_widgets::v02`、`--ux03-op v02_shared_state`；Xvfb `:179` 证实桌面点击 Todo `write_count == 1` 且冷启保留） | **FAIL**：宿主 `TodoProvider`（`todo-work-items.json`）与真实 `013-todo`（SQLite / `work-items.fpack/1`）分家；宿主 `MusicProvider`（硬编码 2 曲计数桩）与真实 `020-music-player` 主窗完全分家、无共享播放实例；`Xvfb :179` 证实展开活动岛内点击穿透误写底层 Todo；缺双击空白开窗；`pending_launches` 启动失败永久泄漏 | **FAIL** | **F-01, F-02, F-03** |
| **AC-03 / V-03** 活动岛仲裁、冻结、计数、复制、键盘还焦、全屏/隐私、P95 ≤50 ms | PASS（`desktop_widgets::v03`、`--ux03-op v03_island_privacy`；Xvfb `:179` 证实 `Alt+I` 展开、`Esc` 收起） | **FAIL**：`sync_island_from_providers()` 每秒以 `pinned: false` 冲掉计时器钉住态且暂停即删条目；`hovered`/`dragging` 冻结、`cycle_keyboard`、`copy_active_island_to_grid`（自身亦为纯 `bool` 桩）、`flags.{fullscreen,screen_sharing,locked,reduced_motion}` 在真桌面宿主调用数为 0；点击活动岛内部穿透底层小组件；P95 仅测纯内存循环 | **FAIL** | **F-02, F-03** |
| **AC-04 / V-04** 遮挡/切区降耗零重绘、重显无陈旧帧、过期回调零生效、挂卸释放 | PASS（`desktop_widgets::v04`、`--ux03-op v04_visibility_churn`、`widgets_host_live_views_island_and_occlusion_gating`） | **FAIL**：`DesktopWidgetsHost::boot` 硬编码 4 挂载 `workspace_id = 1`，切工作区 2 时 `m.visible=false` 但 `desktop_widgets_view` 未检查 `m.visible` 仍绘制冻结卡；`desktop_host.rs:1134` 丢弃 `on_tick` 返回值未唤醒 `desktop_redraw`；断线 `[重试]` 不可点击；`unmount_view`/`mark_disconnected` 真宿主零调用 | **FAIL** | **F-02, F-03** |

---

## 3. 本轮独立实测记录与耗时（Test Discipline 审计）

- **机器占用检查**：运行前经 `uptime` / `nproc` / `ps -ef` 实查（20 核，load 4.33 / 3.46 / 3.62），观察到 `.wt/lang-1504/auto-lang` 正在运行 `gen-next` 与 `ac_gen1::tests::gen1_cl_matrix_replay`（不涉及 `auto-ui`/`auto-os` 或 `plan-artifacts/plan-119`）；本轮未启动全量统一回归，仅执行隔离 `CARGO_TARGET_DIR=/home/zpm/autostack/plan-artifacts/plan-119/target` 下的 `--offline --locked --test-threads=1` 靶向复验与已签录二进制重放。
- **构建纪律审计**：
  - 日常测试内零隐式编译：`test_desktop_ux_03.py` 强制解析预构建 `UI_DESKTOP_BIN`，缺失直接抛 `FileNotFoundError`（PASS）。
  - Profile 纪律：全部复验运行在 debug/test profile，无日常 `--release` 路径（PASS）。
  - 新增用例 ≤10.000 s 门禁：全部 11 个新增用例（5 Rust + 6 Python）实测墙钟耗时均 ≤ 0.35 s（PASS）。

### 3.1 本会话实际运行的测试套件汇总

| 测试模块 / 实际作用域 | 结果与计数（含排除/未跑） | 准备/编译 | 测试执行 | 总墙钟耗时 |
|---|---|---|---|---|
| `auto-ui-runtime --features linux-x11 --lib desktop_widgets` | 4 passed, 0 failed, 1194 filtered | 16.77 s（首次 test 目标链接） | 0.01 s | 16.85 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 35 passed, 0 failed, 1163 filtered | 0.25 s（缓存命中） | 0.44 s | 0.74 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_layout` | 8 passed, 0 failed, 1190 filtered | 0.25 s（缓存命中） | 0.06 s | 0.36 s |
| `shell-pack`（全部 lib/bin tests） | 14 passed, 0 failed | 15.16 s（首次 test 链接） | 0.05 s | 15.37 s |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | 28.87 s（首次 test 编译） | 1.58 s | 30.54 s |
| `scripts/tests/test_desktop_ux_03.py`（`UI_DESKTOP_BIN=.../ui-desktop`） | 6 passed, 0 failed | 0.000 s（复用已签录 debug 制品） | 0.045 s | 0.07 s |
| `scripts/tests/test_desktop_ux_02.py`（回归保护） | 7 passed, 0 failed | 0.000 s | 0.131 s | 0.16 s |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.000 s | 0.197 s | 0.23 s |
| 私有 `Xvfb :179` 独立真窗重放（Run 1 活组件/活动岛/编辑冻结/双击反例 + Run 2 冷启持久化） | 进程与主线轨迹通过（单窗 `0x400002 'AutoOS Desktop' 1280x800+0+0`、shell attached、4 源校验、`write_count==1`、`Alt+I`/`Esc`、编辑态 `edit_freeze_activate`、冷启保留）；**同时命中 `F-02`（`012-clock`/`013-todo` 实绘宽 `168` 非 `256`、`clock_blank_dblclick_launched == false`）**；`Xvfb :179` 在 `finally` 干净终止 | 1.0 s（Xvfb） | Run1 14.125 s / Run2 6.314 s | 21.442 s |
| 私有 `Xvfb :179` 独立反例重放（展开活动岛内点击 `(760, 62)`） | **命中 `F-02` 阻塞缺陷**：点击展开活动岛内部穿透触发底层 `013-todo` 勾选（`todo_rev: 1→2, write_count: 0→1, wi1_done: false→true`）；`Xvfb :179` 干净终止 | 0.9 s（Xvfb） | ~5.0 s | ~6.0 s |

### 3.2 新增测试用例逐项耗时与 ≤10.000 s 门禁审计

| 新增用例 ID | 验证行为与断言（Oracle） | Profile | 实测墙钟耗时（测试体） | 门禁 |
|---|---|---|---|---|
| `ui::desktop_widgets::tests::v01_clock_monitor_todo_music_real_source_updates_and_reject_fake` | 伪声明/未注册/版本失配拒绝；跨分跨日时钟、监视器趋势、音乐推进 | dev/test | 0.31 s（0.00 s） | PASS |
| `ui::desktop_widgets::tests::v02_todo_single_write_idempotency_and_music_three_surface_consistency` | 待办单写/重复/过期/只读、重开读盘；音乐三面与关窗保活内存模型 | dev/test | 0.35 s（0.01 s） | PASS |
| `ui::desktop_widgets::tests::v03_island_arbitration_freeze_privacy_focus_and_copy_to_grid` | 岛仲裁、展开冻结、还焦、投屏/锁屏脱敏、全屏折叠、动效与复制桩 | dev/test | 0.33 s（0.00 s） | PASS |
| `ui::desktop_widgets::tests::v04_occlusion_workspace_theme_flip_and_ten_round_generation_churn` | 60 s 遮挡/切区零重绘、主题翻转重显、10 轮换代旧回调拒绝与资源归零 | dev/test | 0.32 s（0.00 s） | PASS |
| `ui::iced::renderer::desktop_host::tests::widgets_host_live_views_island_and_occlusion_gating` | `DesktopWidgetsHost` 活视图、音乐激活岛、展开还焦、全屏遮挡停订与命中 | dev/test | 0.32 s（0.00 s） | PASS |
| `test_desktop_ux_03.test_t01_mini_view_source_validation_and_counterexamples` | `--ux03-op probe_mini_views` 四源 `app.at` 扫描与 4 类反例 | debug bin | 0.0133 s | PASS |
| `test_desktop_ux_03.test_v01_four_live_sources_update_from_real_origins` | `--ux03-op v01_live_sources` | debug bin | 0.0157 s | PASS |
| `test_desktop_ux_03.test_v02_shared_state_idempotency_and_three_surface_music_consistency` | `--ux03-op v02_shared_state` | debug bin | 0.0057 s | PASS |
| `test_desktop_ux_03.test_v03_activity_island_arbitration_freeze_privacy_and_latency` | `--ux03-op v03_island_privacy` | debug bin | 0.0047 s | PASS |
| `test_desktop_ux_03.test_v04_occlusion_workspace_theme_flip_and_ten_round_churn` | `--ux03-op v04_visibility_churn` | debug bin | 0.0057 s | PASS |
| `test_desktop_ux_03.test_trace_oracle_sensitivity` | `[ux-widget]`/`[ux-island]` 轨迹校验器反例敏感度 | python | 0.0003 s | PASS |

---

## 4. 阻塞性及中危发现清单（Findings）

### F-01（Blocker · AC-01 / AC-02 · T-01 / T-02）四源活小组件未走编译 `view mini` 挂载，且宿主自持第二份业务状态与真实应用主窗完全分家

- **违反既有契约**：
  - PLAN-119 §0（「用户在桌面勾待办、在岛上暂停音乐、再开主窗时，看到同一个已提交结果」）、§1 非目标（「不让 Shell 拥有第二个队列、待办库或下载器」）、§2（「应用会话或提供方拥有业务，AutoUI 编译并挂载命名视图」）、§5.1（「AutoUI 先验证编译包中命名视图可枚举、投影、反向收事件、释放……文本扫描仅作候选」）、§5.2（「Todo 用原服务写并回读」）、§7 AC-01/AC-02（「音乐三面同曲同秒（按同一采样时点），播放实例仅一份」）、§8 T-02（「在 `shell/dashboard.at`、`shell/desktop.at` 接四个真实视图和升降格，接入各应用已交付的动作」）。
- **代码证据**：
  1. **无编译 `view mini` 枚举/投影/挂载**：`auto-ui/crates/auto-ui-runtime/src/ui/desktop_widgets.rs:59-121`（`validate_mini_view_source`）仅读取 `.at` 源码并调用文本扫描 `has_view_mini_block` + 硬编码 `match app_id` 动作表；`desktop_widgets_host.rs:489-579`（`desktop_widgets_view`）在宿主侧直接用 Iced `Column`/`Row`/`text` 硬编码绘制 4 张卡片，未编译或挂载四应用的 `view mini` 视图。
  2. **待办双库分家**：`desktop_widgets.rs:363-423`（`TodoProvider`）读写宿主私有 `todo-work-items.json`（种子为硬编码 `wi-1`/`wi-2`/`git:ro-1`），未接入 `013-todo`（`apps/auto-todo/src/back/db.at` SQLite 与 `docs/specs/communication/work-items-featurepack-hosting.md` 定义的 `work-items.fpack/1` 受管服务 17815 端口）。桌面小组件勾选待办后点击 `↗` 打开真实 `013-todo` 主窗，主窗读取自身工作项库，**看不到桌面提交结果**。
  3. **音乐双实例/假播放器分家**：`desktop_widgets.rs:565-610`（`MusicProvider`）持有硬编码 2 首占位曲目（`Tea House Rain` / `Basalt Tide`）和每秒递增 `position_s` 的内存计数器，既无真实播放输出，也未与 `apps/auto-music`（`PlayerStore`）共享队列、进度或播放实例。点击 `↗` 调用 `launch_or_activate("020-music-player")` 后拉起的真实音乐主窗拥有完全独立的播放状态，违反 AC-02「三面同曲同秒、播放实例仅一份」。
  4. **时钟时区硬编码与主窗分家**：`desktop_widgets_host.rs:41` 硬编码 `let tz_offset = 8 * 3600;` 忽略宿主机真实本地时区，且计时器状态与 `012-clock` 主窗不共享。
  5. **旧版上层静态启动卡未退场且 `dashboard.at`/`desktop.at` 未接通**：`desktop_host.rs:1561-1679, 2901-2923` 仍保留窗口之上的静态 `dashboard_cards()` 浮层，`shell/dashboard.at` 与 `shell/desktop.at` 在本案提交中零改动。
- **最小修复与闭环判据**：
  1. 落实真实单源共享业务边界（若某一应用侧原服务/编译 `view mini` 入口存在语言/引擎前置缺口，须先走 `needs_replan` 或按 §4/§5.1 明确边界，不得在宿主侧静默造第二份假待办库与假播放队列）：
     - `013-todo` 桌面小组件与主窗必须读写同一 `work-items.fpack/1` 服务/数据根（并在真窗中验证「小组件勾选 → 开 `013-todo` 主窗回读同一修订与完成态」）；
     - `020-music-player` 桌面小组件、活动岛与主窗必须共享同一播放会话/提供方（同曲同秒、单播放实例、关窗保活、再升格无双播）；
     - `012-clock` 按真实系统本地时区刷新并与主窗共享计时器状态；
     - 清理或统一旧版窗口上层静态启动卡 `dashboard_cards()` 与 `shell/dashboard.at`/`shell/desktop.at` 的衔接。
  2. 补齐覆盖「桌面小组件动作 → 打开真实主窗/回读原服务 → 活动岛动作 → 关窗再开」的端到端验收用例。

### F-02（Blocker · AC-01 / AC-02 / AC-03 · T-02 / T-03）活动岛点击穿透底层小组件（实机复现），且真窗丢弃声明跨度 3、缺双击空白开窗、断线 `[重试]` 不可用、编辑态阻断小组件拖拽

- **违反既有契约**：PLAN-119 §5.2（「卡内按钮优先，双击空白或打开钮才开窗」）、§5.3（「在 `shell/dashboard.at` 和 `shell/desktop.at` 消费跨度、可见性与裁剪……命中顺序与图层一致」）、§5.4（「断线显示上次更新时间和重试」）、§7 AC-01/AC-02/AC-03。
- **代码证据与实机复现**：
  1. **活动岛点击穿透底层小组件（高危 · Xvfb `:179` 实机复现）**：
     - 位置：`auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:930-942` 与 `960-1014`；`desktop_widgets_host.rs:359-375, 620-704`。
     - 根因：`view_desktop()` 将 `island_view()` 置于最上层（2943 行），且 `1280×800` 下展开活动岛占据 `x ∈ [448, 832], y ∈ [8, 124]`（收起态 `x ∈ [540, 740], y ∈ [8, 62]`），直接覆压 `025-sys-monitor`（`380..548`）、`020-music-player`（`556..724`）与 `013-todo`（`732..900`）。但 `PointerPressed` 仅在 `expanded && !island_contains(...)` 时拦截并 `return`；点击**活动岛内部**（无论展开还是收起态）均继续落入 960 行 `hit_widget_button(...)`！
     - **复现输入与实测输出（Xvfb `:179`）**：启动共享窗 → 点击音乐小组件起播激活活动岛 → 按 `Alt+I` 展开活动岛 → 点击展开岛内部 `(760, 62)`（位于岛矩形 `[448..832, 8..124]` 内）→
       - 预期：点击由顶层活动岛独占消费，底层 `013-todo` 保持 `revision: 1, write_count: 0, wi1_done: false`。
       - 实际：点击穿透触发底层 `013-todo` 勾选，日志实录 `[ux-widget] {"action":"action:toggle_done:Applied","app":"013-todo",...,"todo_rev":2}`，`todo-work-items.json` 被误改为 `revision: 2, write_count: 1, wi1_done: true`。
  2. **源内 `// dashboard span: 3` 在真窗丢失（Xvfb `:179` 实机复现）**：
     - `desktop_host.rs:539` 硬编码 `span: "2".to_string()` 传给 `DesktopGridState::boot`；`widgets_host.widget_rects` 直接消费 `grid.adapted.visible` 中已迁移的 `w: 2`。
     - 复现结果：`Xvfb :179` 生成的 `desktop-layout.json` 中 `widget:012-clock` 与 `widget:013-todo` 均为 `w: 2`（实绘宽 `168` 而非声明的 3 列 `256`），与 `--ux03-op probe_mini_views` 断言 `span_w == 3` 自相矛盾。
  3. **缺失双击空白开窗且空白区点击漏透（Xvfb `:179` 实机复现）**：
     - `desktop_widgets_host.rs:278-357` 无双击状态机，仅右上角 `36×34` 返回 `WidgetHit::Open`。`Xvfb :179` 双击 `012-clock` 空白区 `(288, 144)` 未启动/升格任何窗口（`clock_blank_dblclick_launched == false`）；卡片非按钮区域返回 `None` 还会将点击漏透到下层桌面网格。
  4. **断线 `[重试]` 死路与热区错位**：
     - `desktop_widgets_host.rs:476-487` 将断线态 `[重试]` 绘成不可点击纯文本，且 `hit_widget_button` 不判断 `disconnected`，点击 `[重试]` 派发业务动作被 `StaleGeneration` 拒绝，永远无法触发重连。
     - `desktop_widgets_host.rs:307` 将 `012-clock` 整个顶部 `ry <= 44`（含「时钟」标题）判作 `timer_toggle`；`317` 行 `013-todo` 以 `34.0` px 行距切分条目，与 `528` 行实际渲染行高（字号 11 + `padding([4, 6])` + `spacing(4)` ≈ 26 px）不对齐。
  5. **编辑态阻断小组件拖拽**：`desktop_host.rs:970-1012` 在 `is_editing()` 命中 `hit_widget_button` 后直接 `consume_release` + `return`，阻止了编辑态下从组件主体拖拽调整小组件格位。
- **最小修复与闭环判据**：
  1. 在 `PointerPressed` 中凡 `island_contains(x, y, vw)` 为真（无论收起或展开态）必须阻断下层 `hit_widget_button` 与 `send_pointer`（仅允许活动岛自身按钮消费），同时在网格默认排布中按设计 13 §4 避让顶部活动岛区域。
  2. `desktop_host.rs:530-547` 解析真实 `parse_declared_span`（`012-clock`/`013-todo` 为 `3`）再传入 `DesktopGridState::boot`，确保真窗矩形为 `256×152`。
  3. 卡片整体命中归属小组件层（阻断点击漏透），按钮优先、空白区双击触发 `WidgetOpen`、断线态点击 `[重试]` 触发真实重连；编辑态冻结业务动作的同时把指针按下交给 `self.grid` 拖拽会话。
  4. 新增「活动岛内点击零穿透底层小组件」、「span-3 真窗实测」、「空白双击开窗」、「断线点击重试恢复」单测与 Xvfb 回归。

### F-03（Blocker · AC-03 / AC-04 · T-03 / T-04）活动岛定时状态缺陷与真宿主零接线、切工作区渲染/重绘脱节、`pending_launches` 失败泄漏

- **违反既有契约**：PLAN-119 §5.3（「钉住优先……悬停、键盘或拖动时冻结选择。暂停保留入口……拖到网格或用键盘复制视图，满格引导整理」）、§5.4（「遮挡、切区时停无用 Tick、绘制和订阅……重显或主题切换时取新修订……全屏收进系统保留位……锁屏按授权最小化，投屏隐藏私密标题」）、§7 AC-03/AC-04。
- **代码证据**：
  1. **计时器钉住态每秒被清空 & 暂停即被删除**：
     - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_widgets.rs:1387`：`sync_island_from_providers()` 每次刷新 `activity:clock-timer` 硬编码 `pinned: false`（未像 1428 行 `activity:music` 那样继承既有 `pinned`），用户点「钉住」后 1 秒内即被 `on_tick` 清回 `false`。
     - `desktop_widgets.rs:1403-1405`：当计时器暂停（`timer_running == false`）时直接调用 `self.island.remove("activity:clock-timer")`，违反「暂停保留入口」。
  2. **真桌面宿主对 AC-03/AC-04 关键能力零接线**（全仓 grep `crates/auto-ui-runtime/src/ui/iced/renderer/` 实证调用数为 `0`）：
     - `island.hovered`（悬停冻结）、`island.dragging`（拖动冻结）、`island.cycle_keyboard`（无鼠标键盘轮切）、`copy_active_island_to_grid`（`island_view` 无复制按钮/快捷键，且 `desktop_widgets.rs:1581-1590` 本身仅为 `bool -> enum` 空桩未写入 `DesktopGridState`）、`island.flags.{fullscreen,screen_sharing,locked,reduced_motion}`（未从宿主全屏/受保护状态/配置同步）、`unmount_view`/`mark_disconnected`（真宿主无卸载/断连生命周期接入）。
     - `host/desktop/src/desktop_widgets.rs:315-333` 所测 `action_p95_ms` 仅对内存函数 `dispatch_action` + `project` 循环计时，未覆盖真实输入事件到可见 UI 反馈路径。
  3. **切工作区 2 仍绘制冻结卡片 & `on_tick` 变化未唤醒重绘 & `pending_launches` 失败泄漏**：
     - `desktop_widgets_host.rs:64-70` 启动时将 4 个挂载全部绑定 `workspace_id = 1`；切到工作区 2 时 `sync_mount_visibility` 停订并将 `m.visible = false`，但 `desktop_widgets_view`（`380-455` 行）未检查 `m.visible` 且 `grid.sync_context` 会为工作区 2 继承小组件占位，导致工作区 2 屏幕上仍画着 4 张停更的冻结卡片。
     - `desktop_host.rs:1134` 写为 `let _ = self.widgets_host.on_tick(...)`，返回值未并入 1166 行 `_redraw`（`desktop_redraw(_redraw)`），导致 `desktop-rq-present` 下时钟/监视器/音乐每秒更新无法主动请求重绘。
     - `desktop_host.rs:1005` 忽略 `launch_or_activate(&app)` 结果；若启动失败未走到 `on_window_docked`，`app_id` 永久滞留 `WidgetHub.pending_launches`，后续再点打开恒返 `CoalescedPendingLaunch` 彻底卡死。
- **最小修复与闭环判据**：
  1. 修复 `sync_island_from_providers()`：保留 `activity:clock-timer` 的 `pinned` 标志；暂停态保留条目（`paused: true`，提供继续/重置/关闭入口）而非立即 `remove`。
  2. 在 `desktop_widgets_host.rs` / `desktop_host.rs` 接通悬停冻结、无鼠标键盘轮切（如 `Alt+Left/Right` 或 `Tab` 组内切换）、真实的「放到桌面」复制入 `DesktopGridState`（含满格进入/引导整理）、宿主全屏/减少动态/受保护标志同步以及卸载与断连/重连路径；在真实宿主消息/重绘路径上采集热态动作反馈 P95 ≤ 50 ms。
  3. 对齐小组件挂载的 `workspace_id` 与 `grid` 布局页（仅对当前区可见且未卸载的组件绘制），将 `widgets_host.on_tick(...)` 的 `bool` 并入 `_redraw`，并在 `launch_or_activate` 未成功启动时清理 `pending_launches`。

### F-04（Medium · 规范增量 SD-01 / SD-02 与报告对账）`dashboard.md` 未修订旧 `SD-01～04` 致前后矛盾，规范增量提前宣告未闭环能力

- **证据**：
  1. PLAN-119 §5 明确要求 `SD-01`「修改 `docs/specs/shell/dashboard.md` SD-01～04，从固定孵化面板和启动卡到编译活视图、受管无窗会话与独立挂卸」；实际提交（`59eb1f1`）未修改 `SD-01～04`（仍保留旧固定 8×2 面板、`auto-lang` VM 拆借与占位卡规则）而仅追加 `## SD-07`，导致同文规则冲突且未标明取代范围。
  2. `docs/specs/shell/dashboard.md`（`SD-07`）与 `docs/specs/shell/activity-island.md`（`SD-01～04`）均将 `F-01`～`F-03` 中尚未接线或存在缺陷的能力写成现行实现契约，需待代码返修闭环后再行核准发布。
  3. 轻微记录偏差：`docs/reports/plan-119.md:67` 记录 `P95 = 0.0086 ms`，而同次留存产物 `plan-artifacts/plan-119/ux03-ops-metrics.json:121` 为 `0.010608 ms`；返修重跑后应保持报告与实测快照完全一致。

---

## 5. 规范增量与文档状态（本轮不批准发布）

- `supersedes_spec_components`: `[]`（待返修复审通过后在 merge 前最终核定）
- `new_spec_components`: `[]`（同上；若 `SD-02` `docs/specs/shell/activity-island.md` 通过终审，merge 时按仓规据实登记）
- `touched_goals`: `[]`（同上）
- `SD-01`（`docs/specs/shell/dashboard.md`）与 `SD-02`（`docs/specs/shell/activity-island.md`）：依赖 `F-01`～`F-04` 返修闭环，**本轮暂不批准发布**。

---

## 6. 后续流转与待收口门禁

- **共享计划状态更新建议（由协调者在 `auto-os` `main` 登记）**：
  - 将 `PLAN-119` `status` 退回 `executing`，重开受影响任务 `T-01`、`T-02`、`T-03`、`T-04`（`current_step: 0/6`，或按返修拆分保留已核对的 `validate_mini_view_source` 探针后重开 `T-02`～`T-04`），并在 §9 记录本次 `stage: review` `verdict: needs_fix` 回执与本复审文档链接。
- **返修要求**：在同一专树 `/home/zpm/autostack/.wt/os-119/{auto-os,auto-ui}` 逐项关闭 `F-01`～`F-04`（若单源共享/编译 `view mini` 需调整方案边界，应先走 `needs_replan` 修订 §5/§7 契约再实施），重签 `/home/zpm/autostack/plan-artifacts/plan-119/target/debug` 候选目录，补齐所有新增反例单测与 Xvfb 真窗实测，重新提交 `T-05` 独立复审。
- **未关闭的后续门禁**：`T-05` 独立复审通过 → `T-06 merge`（组合与新鲜度终核、规范增量发布、路线更新与归档、专树清理）→ Windows x64 共享窗验收（r2 移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)）→ 组合债 `DEBTS.md#ace-desktop-interactions`（保留 `open` 至 PLAN-124）。


---

# PLAN-119 r2 · 第二轮返修后的 Linux 独立正式复审（第 2 次）

2026-12-28 · 第 2 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/archive/119-desktop-ux-03-widgets-island.md) · [实施报告](../reports/plan-119.md)

**结论：`needs_fix`（首轮 `F-01`～`F-04` 四项发现已全部闭环；但本轮返修在 `desktop_host.rs` 引入 1 项阻塞性快捷键回归 `R2-01` 及 1 项指针松手状态泄漏 `R2-02`）。** 经源码逐行审查、全部 Rust/Python 套件（含 R2 新增编译器 AST / FP HTTP / 曲库 / 计时器钉住单测，全部 ≤ 10 s）以及全新私有 `Xvfb :180` 真窗实测，首轮四项发现（`F-01`～`F-04`）均已落实闭环——包括 `UiParser`+`lower_ui` 真实 AST 校验、本地时区、`work-items.fpack/1` HTTP 与 `AUTO_MEDIA_ROOT` 共享会话、旧顶层静态卡退场、`012-clock`/`013-todo` 实绘 `span 3×2`（`256×152`）、展开活动岛覆压 `013-todo` 精确重叠点 `(825, 68)` 实测零穿透（`write_count` 保持 `0`）、空白双击开窗、编辑态小组件 `edit_freeze_activate` → `edit_drag_ghost` → `edit_drag_move` 及 `dashboard.md` `SD-01`～`SD-04` 原地修订。然而，**`Xvfb :180` 实机复现了 `R2-01` 阻塞回归**：R2 新增的 `Alt+ArrowLeft/Right` 活动岛轮切分支（`desktop_host.rs:810-826`）未排除 `Ctrl`/`Shift` 修饰键，直接劫持了 PLAN-117（UX-01）核心全局工作区切换快捷键 **`Ctrl+Alt+ArrowLeft/Right`** 与移窗快捷键 **`Ctrl+Alt+Shift+ArrowLeft/Right`**（`Ctrl+Alt+N` 新建工作区 2 后按 `Ctrl+Alt+ArrowRight`，实录触发 `island_cycle` 且工作区停留在 `ws: 1`，无法切区）；同时编辑态拖放小组件松手分支（`desktop_host.rs:1117-1135`）提前返回遗漏 `self.ws.take_release(button)`（`R2-02`）。两处修复均极局部，补齐单测与 `Xvfb` 跨区回归后第三轮聚焦复审即可放行至 `T-06 merge`。

---

## R2-A. 冻结基线与重签制品核验

- **批准计划快照**：共享主检出 `auto-os` `main@ad72721df9977f8a50121f590e02b4efa683f5b8`（`plan_revision: 2`，`status: execution_done`，`current_step: 4/6`），只读核验未触碰主检出。
- **实施专树与 `reviewed_commit`（冻结不变）**：
  - `auto-os`（`plan-119-dev`）：`bb9b54d76473a37f3017e0cb7f5c7e082a5d4977`（clean；本复审记录单独 doc-only 追加提交）
  - `auto-ui`（`os-119-dev`）：`5a2088888944cacf83274a3d52546f9299323d50`（clean）
- **重签候选目录核验（`/home/zpm/autostack/plan-artifacts/plan-119/target/debug`）**：
  - `ui-desktop` SHA-256：`5670833920e98719bfc1d5ffcaf760a083c6dcb9d26f2d7ab73f913877fcbc8e`（与 `ace-candidate.json` 一致，PASS）
  - `auto-ui-tool` SHA-256：`aa8abcc126a04c77f50c0a5282afa22398feb1c4ca11babceb8ed81d673e5548`（与 `ace-candidate.json` 一致，PASS）
  - `auto` SHA-256：`5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`（与 `ace-candidate.json` 一致，PASS）
- **仓规与健康检查**：
  - `.autoos/specs.json` 零写入（`auto-os` 与 `auto-ui` 全范围 diff 核验 PASS）。
  - `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**。
  - 平台范围（r2）：本轮仍聚焦 Spark Linux ARM64 共享桌面窗口；Windows x64 共享窗验收按 r2 移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

---

## R2-B. 首轮发现（F-01～F-04）闭环对账

| 发现 | 违反的不变量 | R2 修复锚点与独立复验结果 | 当前结论 |
|---|---|---|---|
| `F-01` | 编译 `view mini` AST 校验、本地时区、单源 FP/媒体接口、退场旧顶层静态卡与诚实边界声明（AC-01/02） | `desktop_widgets.rs` `parse_compiled_mini_view` 接入 `auto_ui_dialect::UiParser::parse_domain(&UiDialect)` + `lower_ui`（拒注释伪 `// view mini`，四源提取真实 `msg` 变体）；`ClockProvider` 改用 `local_tz_offset_secs()`；`TodoProvider` 接入 `work-items.fpack/1` HTTP 客户端（`AUTO_TODO_FP_URL` 环回往返通过）+ `AUTO_TODO_WORK_ITEMS_FILE` 透传；`MusicProvider` 接入 `AUTO_MEDIA_ROOT` 扫描（含 WAV RIFF 时长解析）与 `AUTO_MUSIC_SESSION_FILE`；`view_desktop()` 移除旧上层 `dashboard_cards()`，`shell/dashboard.at` 与 `shell/desktop.at` 对齐，报告 §4 诚实披露多进程 ACE 渲染适配边界 | **已闭环** |
| `F-02` | 活动岛点击零穿透、真窗 `span 3×2`、双击空白开窗、断线 `[重试]`、行高对齐与编辑态小组件拖移（AC-01/02/03） | `desktop_host.rs:985` 在收起/展开态均拦截 `island_contains`——`Xvfb :180` 精确重叠点 `(825, 68)`（同时落入展开岛 `[448..832, 8..124]` 与 `013-todo` 首行 `[820..1076, 54..86]`）实测零穿透（`rev: 1, writes: 0, wi1_done: false`）；`Xvfb :180` 实测 `012-clock`/`013-todo` 均为 `w: 3`（`256×152`）；双击 `012-clock` 空白区实测派发 `[session] launch_app(ace) 012-clock`；编辑态拖拽 `013-todo` 实测触发 `edit_freeze_activate`（`writes: 0`）→ `edit_drag_ghost` → `edit_drag_move`；断线 `WidgetHit::Retry` 与固定行高（28/32/40 px）均已对齐 | **已闭环**（编辑态松手分支引入 `R2-02`） |
| `F-03` | 计时器钉住与暂停保活、活动岛真宿主接线、切工作区显隐、重绘唤醒与失败清理（AC-03/04） | `sync_island_from_providers()` 跨 Tick 保留 `pinned` 且暂停态保留 `activity:clock-timer`（`paused: true`、「继续」/「重置」）；`PointerMoved` 同步 `island.hovered`、`IslandCopyToGrid` 真写入 `self.grid`（满格引导编辑态）、`opts.fullscreen` 与 `IslandPrivacy` / `WidgetUnmount` / `WidgetDisconnect` 接入宿主、`widget_rects()` 按 `m.visible` 过滤、`on_tick` 唤醒 `desktop_redraw(true)`、`on_launch_failed` 清理 `pending_launches` | **已闭环**（`Alt+Arrow` 接线引入 `R2-01` 回归） |
| `F-04` | `dashboard.md` 原地修订 `SD-01`～`SD-04` 及报告指标精确对账 | `docs/specs/shell/dashboard.md` 已原地修订 `SD-01`～`SD-04` 并移除冗余 `SD-07`；`docs/reports/plan-119.md` 的 `P50/P95/Max`（`0.002976 / 0.005152 / 0.016833 ms`）与 `ux03-ops-metrics.json` 逐字一致 | **已闭环**（待 `R2-01`/`R2-02` 关闭后放行发布） |

---

## R2-C. 第二轮独立实测记录与耗时（全部新增用例 ≤ 10.000 s）

### R2-C.1 套件实测汇总

| 测试模块 / 实际作用域 | 结果与计数 | 准备/编译 | 测试执行 | 总墙钟耗时 |
|---|---|---|---|---|
| `auto-ui-runtime --features linux-x11 --lib desktop_widgets` | 5 passed, 0 failed, 1194 filtered | 1.03 s | 0.08 s | 1.18 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 35 passed, 0 failed, 1164 filtered | 0.27 s | 1.03 s | 1.37 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_layout` | 8 passed, 0 failed, 1191 filtered | 0.28 s | 0.05 s | 0.38 s |
| `shell-pack`（`--manifest-path crates/shell-pack/Cargo.toml`） | 14 passed, 0 failed | 0.34 s | 0.07 s | 1.05 s |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | 0.39 s | 1.71 s | 2.18 s |
| `scripts/tests/test_desktop_ux_03.py`（`UI_DESKTOP_BIN`） | 6 passed, 0 failed | 0.000 s | 0.171 s | 0.20 s（最慢用例 `test_t01` 0.1107 s，≤10 s PASS） |
| `scripts/tests/test_desktop_ux_02.py`（回归保护） | 7 passed, 0 failed | 0.000 s | 0.151 s | 0.20 s |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.000 s | 0.200 s | 0.23 s |
| 私有 `Xvfb :180` 真窗重放 #1（span-3 + Todo 单写 + 活动岛 + `Ctrl+Alt+Right` 回归探针 + 双击开窗 + Run 2 冷启） | 单窗 `0x400002 'AutoOS Desktop' 1280x800+0+0`；`012-clock`/`013-todo` 均 `256×152`（`w: 3`）；Todo 单写 `rev: 2, writes: 1`；双击 `012-clock` 空白启动主窗；冷启持久化通过；**但 `Ctrl+Alt+N` → `Ctrl+Alt+ArrowRight` 命中 `R2-01`（`ctrl_alt_right_switched_to_ws2 == false`，被劫持为 `island_cycle`）**；`Xvfb :180` 已干净终止 | 0.9 s | Run1 14.078 s / Run2 6.363 s | 21.343 s |
| 私有 `Xvfb :180` 真窗重放 #2（精确重叠点 `(825, 68)` 零穿透 + 编辑态拖拽 `013-todo`） | **PASS**：`(825, 68)` 零穿透（`rev: 1, writes: 0, wi1_done: false`）；编辑态拖动触发 `edit_freeze_activate` → `edit_drag_ghost` → `edit_drag_move`（`writes: 0`）；`Xvfb :180` 已干净终止 | 0.9 s | ~10.1 s | 11.0 s |

### R2-C.2 R2 新增/变更用例逐项耗时（≤ 10.000 s 门禁）

| 用例 ID | 验证行为与断言（Oracle） | Profile | 实测墙钟耗时 | 门禁 |
|---|---|---|---|---|
| `ui::desktop_widgets::tests::r2_compiler_mini_parser_fp_http_music_media_root_and_timer_pin` | `UiParser`+`lower_ui` 拒注释伪 `// view mini`、计时器钉住跨 Tick 与暂停保留、`AUTO_MEDIA_ROOT` WAV 扫描与会话持久化、环回 `work-items.fpack/1` HTTP 往返 | dev/test | ~0.35 s（测试体 0.01 s） | PASS |
| `test_desktop_ux_03.test_t01_mini_view_source_validation_and_counterexamples` | 经真实 `UiParser`+`lower_ui` 校验 4 应用 `app.at` 及 4 类反例 | debug bin | 0.1107 s | PASS |

---

## R2-D. 第二轮返修引入的新发现（阻塞项）

### R2-01（Blocker · Repair Regression · UX-01 / PLAN-117 跨区快捷键回归）`desktop_host.rs:810` `Alt+ArrowLeft/Right` 未排除 `Ctrl`/`Shift`，直接劫持 `Ctrl+Alt+ArrowLeft/Right` 切工作区与 `Ctrl+Alt+Shift+ArrowLeft/Right` 移窗快捷键

- **违反既有契约**：PLAN-117（UX-01）既有桌面全局快捷键契约（`desktop_workspaces.rs:214`：`Ctrl+Alt+←/→` 切换相邻工作区、`Ctrl+Alt+Shift+←/→` 将当前窗移至相邻工作区，见 `shell/shell.at` 与 `test_desktop_ux_01.py`）；PLAN-119 §5.3（无鼠标活动岛轮切不得破坏既有桌面/应用键位）。
- **代码根因**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:810-826`：
    ```rust
    if modifiers.alt()
        && matches!(
            key,
            iced::keyboard::Key::Named(
                iced::keyboard::key::Named::ArrowRight
                    | iced::keyboard::key::Named::ArrowLeft
            )
        )
    {
        ...
        self.widgets_host.cycle_island(fwd, self.ws.current, self.trace_ux);
        return self.sync_focused_ime();
    }
    ```
  - 该条件仅判断 `modifiers.alt()`，**未检查 `!modifiers.control() && !modifiers.shift() && !modifiers.logo()`**，且在活动岛未展开/未激活或为空时也直接 `return` 短路掉 828 行 `self.keyboard(&kb)`！同段 798 行 `Alt+I` 亦未排除 `modifiers.control()` / `modifiers.logo()`。
- **真窗复现（私有 `Xvfb :180` 实测）**：
  - 输入：启动桌面 → 点播音乐激活活动岛 → 按 `Ctrl+Alt+N`（日志实录 `[ux-state] {"ws":1,"count":2,...}`，成功新建工作区 2）→ 按 `Ctrl+Alt+ArrowRight`。
  - 预期：切至工作区 2（`[ux-state] {"ws":2,"count":2,...}` 并触发 `[ux-widget] visibility_sync` 隐藏工作区 1 小组件）。
  - 实际：被 810 行劫持并输出 `[ux-island] {"action":"island_cycle","ws":1,"presentation":"collapsed","active_id":"activity:music","overflow":0,"frozen":true,"anim_ms":170}`，工作区停在 `ws: 1`（`ctrl_alt_right_switched_to_ws2 == false`）。
- **最小修复与闭环判据**：
  1. 将 `desktop_host.rs:810` 收窄为 `modifiers.alt() && !modifiers.control() && !modifiers.shift() && !modifiers.logo()`，且仅当活动岛展开或处于键控态（`(self.widgets_host.hub.island.expanded || self.widgets_host.hub.island.keyboard_active) && !self.widgets_host.hub.island.items.is_empty()`）时才消费 `Alt+←/→`，避免抢占工作区切换及浏览器/应用后退前进键；798 行 `Alt+I` 同步补充 `!modifiers.control() && !modifiers.logo()`。
  2. 新增单测断言 `Ctrl+Alt+ArrowRight` 与 `Ctrl+Alt+Shift+ArrowRight` 不被活动岛拦截且正常路由至 `ShellKey::Neighbor`，并在私有 `Xvfb` 真窗验证 `Ctrl+Alt+N` → `Ctrl+Alt+ArrowRight` 成功切至 `ws: 2` 且触发 `visibility_sync` 隐藏工作区 1 小组件。

### R2-02（High · Repair Regression · 编辑态拖拽松手状态泄漏）`desktop_host.rs:1117-1135` 小组件拖放松手提前返回遗漏 `self.ws.take_release(button)`

- **违反既有契约**：PLAN-117 / PLAN-118 指针按压-松手配对不变量（一次按下消耗对应的松手，不得跨手势污染下一次点击）。
- **代码根因**：
  - 编辑态左键按下小组件时，`desktop_host.rs:1032` 调用 `self.ws.consume_release(button)` 置位 `pending_releases |= 1 << Left`；
  - 左键松手时，`desktop_host.rs:1117-1135` 命中 `drag_id.starts_with("widget:")` 执行 `drop_at(...)` 后直接 `return Task::none();`，**未调用 `self.ws.take_release(button)`**，导致 `pending_releases` 残留脏位，吞掉用户随后一次正常点击的 `PointerReleased`。
- **一并建议顺手收尾的 2 处细节**（非独立阻塞，可在同一 R3 提交内一并清理）：
  1. `dismiss_island()` 收起后按当前 `self.cursor` 同步重算 `self.widgets_host.hub.island.hovered = self.widgets_host.island_contains(self.cursor.0, self.cursor.1, self.viewport.width)`（消除 `Xvfb :180` 实录 `island_dismiss` 后 `frozen: true` 滞留至下次移动鼠标的小瑕疵）。
  2. `copy_active_island_to_grid_live()`（`desktop_widgets_host.rs:248`）避免连续两次点击「钉到桌面」时向 `sheet.placements` 压入重复 `object_id`（检查已存在或追加唯一递增序号）。

### 二轮连续未通过诊断表（按 `verification-contract.md`）

| 残留 / 新增不变量 | 为何前序检查遗漏 | 受影响路径 / 状态 | 最小修复与校验调整 | 当前状态 |
|---|---|---|---|---|
| 活动岛键盘快捷键不得劫持 `Ctrl+Alt+←/→` / `Ctrl+Alt+Shift+←/→` 工作区全局键 | `test_desktop_ux_01.py` 与 `desktop_workspaces::tests` 直接测 `Workspaces::route_key` 未经 `DesktopHostState::update` 的 `DesktopHostMsg::Keyboard` 前置臂；`run_t04_live_replay.py` 未测试新建并切换工作区 | `desktop_host.rs:798-826`（`DesktopHostMsg::Keyboard`） | 增加 `!modifiers.control() && !modifiers.shift() && !modifiers.logo()` + 岛展开/键控态守卫；新增经过 `DesktopHostState` 路由的回归测试及 Xvfb `Ctrl+Alt+N` → `Ctrl+Alt+Right` 实测 | 阻塞（待 R3 修复） |
| 编辑态拖拽小组件松手必须清除 `pending_releases` 配对位 | R2 仅验证 `drop_at` 移动本身，未在拖放完成后断言 `ws.take_release(Left) == false` | `desktop_host.rs:1117-1135`（`PointerReleased`） | 在 `widget:` 分支返回前调用 `self.ws.take_release(button);` 并补单测断言松手后 `pending_releases` 为空 | 待 R3 修复 |

---

## R2-E. 规范增量与后续流转建议

- **规范增量状态**：`SD-01`（`docs/specs/shell/dashboard.md` `SD-01`～`SD-04` 原地修订）与 `SD-02`（`docs/specs/shell/activity-island.md`）内容本身已与 R2 实现对齐，待 `R2-01`/`R2-02` 修复并在 R3 通过后一并批准随 `T-06 merge` 发布（本轮暂保持未发布状态：`supersedes_spec_components: []`, `new_spec_components: []`, `touched_goals: []`）。
- **共享计划状态更新（由协调者在 `auto-os` `main` 登记）**：维持/退回 `status: executing`，仅针对 `R2-01`、`R2-02` 在 `.wt/os-119/auto-ui` 做局部修复并重签候选二进制，登记本次 `stage: review` `verdict: needs_fix` 回执并指向本文件。
- **第三轮聚焦复审范围（快速收口）**：R3 仅需核验 `R2-01`、`R2-02` 修复 diff、新增跨区键位与指针释放单测、`desktop_host` / `desktop_widgets` / `test_desktop_ux_03.py` / `test_desktop_ux_01.py` 及 `Xvfb` `Ctrl+Alt+N` → `Ctrl+Alt+Right` 切区实测，通过即可直接放行至 `T-06 merge`。


---

# PLAN-119 r2 · 第三轮返修后的 Linux 独立正式复审（第 3 次 / Final Pass）

2026-12-28 · 第 3 次 · `review_scope: final` · `verdict: pass` · [计划](../plans/archive/119-desktop-ux-03-widgets-island.md) · [实施报告](../reports/plan-119.md)

**结论：`pass`（Spark Linux ARM64 r2 范围内正式通过，放行至 `T-06 merge` 收口）。** 第二轮引入的阻塞回归 `R2-01` 与高危状态泄漏 `R2-02`（以及两项伴随清理）已在 `auto-ui@04250f3a` / `auto-os@824ef03d` 中完整根修闭环：抽出 `island_shortcut_action()` 严格收窄纯 `Alt` 轮切与 `Alt+I` 守卫（绝不抢占 `Ctrl+Alt+ArrowLeft/Right` 与 `Ctrl+Alt+Shift+ArrowLeft/Right`），`PointerReleased` `widget:` 拖拽分支补齐 `self.ws.take_release(button)`，3 处 `dismiss_island()` 同步重算 `island.hovered`，`copy_active_island_to_grid_live()` 防止重复插入同 `object_id`；私有 `Xvfb :181` 独立真窗实测确认 `Ctrl+Alt+N` → `Ctrl+Alt+ArrowRight` 正常切至 `ws: 2` 且 `[ux-widget]` 输出 `visibility_sync`（`active_subs: 0`、音乐后台保活、`music_instances: 1`），`Ctrl+Alt+ArrowLeft` 回切 `ws: 1` 恢复 `active_subs: 4`，展开活动岛内精确重叠点 `(825, 68)` 零穿透且纯 `Alt+ArrowRight` 在展开态正常触发 `island_cycle`。全部 AC-01～AC-04 / V-01～V-04 与规范增量 `SD-01`、`SD-02` 均满足批准的 `plan_revision: 2` 契约。Windows x64 共享窗验收按 r2 约定继续移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows。

---

## R3-A. 冻结基线与重签制品核验

- **批准计划快照**：共享主检出 `auto-os` `main@49d689bad8b9c6561c9f5043d722472280c7f34e`（`plan_revision: 2`），只读核验未触碰主检出。
- **实施专树与 `reviewed_commit`（冻结不变）**：
  - `auto-os`（`plan-119-dev`）：`824ef03dcf729978d2eca58760696085b0fa24ce`（clean；本复审结论单独 doc-only 追加提交）
  - `auto-ui`（`os-119-dev`）：`04250f3a76b82fa820a8d3da0ed20c48633ca78c`（clean）
- **重签候选目录核验（`/home/zpm/autostack/plan-artifacts/plan-119/target/debug`）**：
  - `ui-desktop` SHA-256：`5c81f578bde50ad17749d20e84f87ab10d5192b509db3e2abd5b518026d36c1d`（与 `ace-candidate.json` 及 `docs/reports/plan-119.md` 一致，PASS）
  - `auto-ui-tool` SHA-256：`b485fdb7169fe93e16de98b5fd374e9c6fe77c13c0549e5839008b8c933bdd81`（与 `ace-candidate.json` 及报告一致，PASS）
  - `auto` SHA-256：`5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`（与 `ace-candidate.json` 及报告一致，PASS）
- **仓规检查**：R3 差异无 `.autoos/specs.json` 写入；报告 P50/P95/Max（`0.005968 / 0.008528 / 0.048769 ms`）与 `ux03-ops-metrics.json` 逐字一致。

---

## R3-B. `R2-01`、`R2-02` 闭环验证与聚焦复测结果

| 发现 / 清理项 | 修复锚点 | 复验结果 |
|---|---|---|
| `R2-01` | `desktop_host.rs` `island_shortcut_action()`（纯 `Alt` 且仅 `(expanded \|\| keyboard_active) && !items.is_empty()` 消费 `Alt+←/→`；`Alt+I` 排除 `Ctrl`/`Logo`）+ 单测 `r2_island_shortcuts_do_not_hijack_workspace_keys_and_widget_drag_clears_release` | **CLOSED**：单测全绿；`Xvfb :181` 实测展开态纯 `Alt+ArrowRight` 触发 `island_cycle`，`Ctrl+Alt+N` → `Ctrl+Alt+ArrowRight` 切至 `ws: 2` 且 `visibility_sync` 实录 `active_subs: 0, music_playing: true, music_instances: 1`，`Ctrl+Alt+ArrowLeft` 回切 `ws: 1` 恢复 `active_subs: 4` |
| `R2-02` | `desktop_host.rs:1139` `PointerReleased` `widget:` 拖拽分支补 `self.ws.take_release(button);` + 单测配对断言 | **CLOSED**：松手即时清零 `pending_releases` |
| 伴随清理 | `desktop_host.rs:796,923,1001` 3 处 `dismiss_island()` 后重算 `island.hovered`；`desktop_widgets_host.rs:396-409` `copy_active_island_to_grid_live()` 同 `object_id` 原地更新不重复 push | **CLOSED**：diff 逐行确认 |

### R3-B.1 本轮实际运行测试与耗时（全部新增用例 ≤ 10.000 s）

| 测试模块 / 用例 | 结果与计数 | 实测墙钟耗时 | 备注 / 复用未受影响证据 |
|---|---|---|---|
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 36 passed, 0 failed, 1164 filtered | 0.81 s（测试体 0.48 s） | 含新增 `r2_island_shortcuts_do_not_hijack_workspace_keys_and_widget_drag_clears_release`（0.41 s wall / 0.05 s test，≤10 s PASS） |
| `auto-ui-runtime --features linux-x11 --lib desktop_widgets` | 5 passed, 0 failed, 1195 filtered | 0.36 s（测试体 0.02 s） | PASS |
| `scripts/tests/test_desktop_ux_03.py`（`UI_DESKTOP_BIN`） | 6 passed, 0 failed | 0.17 s（测试体 0.144 s） | 零隐式编译，全用例 ≤10 s PASS |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.25 s（测试体 0.207 s） | PASS |
| 私有 `Xvfb :181` 独立真窗重放（精确重叠 `(825, 68)` + 展开态 `Alt+Right` + `Esc` + `Ctrl+Alt+N` → `Ctrl+Alt+Right` 切 `ws: 2` → `Ctrl+Alt+Left` 回 `ws: 1`） | **PASS**：`(825, 68)` 零穿透（`rev: 1, writes: 0, wi1_done: false`）；展开态 `Alt+Right` 触发 `island_cycle`；`Ctrl+Alt+Right` 正常切至 `ws: 2`（`active_subs: 0, music_playing: true, music_instances: 1`）；`Ctrl+Alt+Left` 回 `ws: 1`（`active_subs: 4`）；`Xvfb :181` 在 `finally` 干净终止 | 12.45 s | 彻底闭合 `R2-01` 真窗反例 |
| 复用未受影响的 R2 证据（`desktop_layout` 8/8、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1、`test_desktop_ux_02.py` 7/7、`verify-app-links.py --metadata-only` 26/26） | 已复用（R3 diff 仅触及 `desktop_host.rs`、`desktop_widgets_host.rs` 与 `docs/reports/plan-119.md`，未改动 `desktop_layout.rs`、`shell/*.at` 或子模块） | 复用 R2 冻结结果 | 边界正当 |

---

## R3-C. 冻结规范增量与待收口门禁（交 `T-06 merge`）

- **冻结文档增量（批准随 `T-06 merge` 发布）**：
  - `SD-01`：`docs/specs/shell/dashboard.md`（原地修订 `SD-01`～`SD-04`）
  - `SD-02`：`docs/specs/shell/activity-island.md`（新增活动岛与共享任务身份规范）
  - `supersedes_spec_components: []`、`new_spec_components: []`（或由 `merge` 按仓规登记 `docs/specs/shell/activity-island.md`）、`touched_goals: []`（均无 `.autoos/specs.json` 写入）。
- **待 `T-06 merge` 收口门禁**：合入 `auto-ui`（`os-119-dev@04250f3a`）与 `auto-os`（`plan-119-dev` 含本复审文档提交）、组合与新鲜度终核、更新 `docs/roadmaps/autoos-desktop-experience.md#ux-03` 状态/限制与报告链接、归档 PLAN-119 并清理 `.wt/os-119` 专树。
- **已知范围外移交项**：Windows x64 共享窗验收按 r2 移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)；ACS 真实下载/提醒联调归 [PLAN-121](../plans/archive/121-desktop-ux-05-notifications-acs.md)；Aunix 托盘与可信锁屏复测归 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md)；组合债 `DEBTS.md#ace-desktop-interactions` 保持 `open` 至 PLAN-124 总验收后裁决。
