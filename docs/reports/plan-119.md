# [PLAN-119] UX-03 · 可交互小组件、活动岛与共享业务状态 — 实施与验收报告（R3 终版）

- **计划版本**：`plan_revision: 2`（r2 平台分工：Spark Linux ARM64 共享桌面窗口全量首验，Windows x64 共享窗验收统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows）
- **日期**：2026-12-28（R2 闭环 `F-01`～`F-04`，R3 闭环 `R2-01`～`R2-02`）
- **实施专树**：`/home/zpm/autostack/.wt/os-119/`
  - `auto-os` 分支 `plan-119-dev`（基线 `main@31238dc`）
  - `auto-ui` 分支 `os-119-dev`（基线 `master@05c8068f`）
  - 只读兄弟仓：`auto-lang@46dc107c17`、`auto-man@599270e`、`auto-down@ec81459`、`auto-parser@216385f`、`auto-web@f5ea253`、`auto-tools@339b0b4`、`auto-get@0b49579`、`auto-jade@3a63e03`、`auto-lookup@536787c`
- **隔离产物根**：`/home/zpm/autostack/plan-artifacts/plan-119/`（已在 `.retention/policy.json` 登记）

---

## 1. 候选二进制与组合体检（R3）

### 1.1 已核候选目录（`/home/zpm/autostack/plan-artifacts/plan-119/target/debug`）

经 `ui-desktop --ace-stamp-candidate` 生成 `ace-candidate.json`（格式 v1，PLAN-064/B-HOST-I）：

| 制品 | 宿主/引擎分类 | BLAKE3 | SHA-256 |
| --- | --- | --- | --- |
| `ui-desktop` | AutoOS 宿主 | `ad9f85361b28550e90e8b97c709822563c923c0fd915b6b1f6ca5c443fcbf41d` | `5c81f578bde50ad17749d20e84f87ab10d5192b509db3e2abd5b518026d36c1d` |
| `auto-ui-tool` | AutoUI 引擎 | `586cfedf67904ca157a32bc6d8c73ef9f2c080f7ff6ddf09702d1bce4d6ffc03` | `b485fdb7169fe93e16de98b5fd374e9c6fe77c13c0549e5839008b8c933bdd81` |
| `auto` | AutoMan CLI (`599270e`) | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

### 1.2 组合与源码一致性体检

- `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**
- `crates/shell-pack/src/lib.rs` 同步：`regen_shell_pack` 重生成并由 `test_shell_pack_lib_freshness` 验证 **1/1 PASS**。

---

## 2. 首轮复审发现（F-01～F-04）返修闭环表

| 编号 | 级别 | R2 修复内容与验证证据 |
| --- | --- | --- |
| **F-01** | Blocker | 1) `validate_mini_view_source` 改用真实 AutoUI 编译器前端 `auto_ui_dialect::UiParser::parse_domain(&UiDialect)` + `auto_ui_compiler::ui_ast::lower_ui` 解析 `UiStmt::WidgetDecl.named_views` 中的 `"mini"` 视图与 `messages` 变体（拒绝注释伪 `// view mini` 与语法错误）；2) `ClockProvider` 接入真实系统本地时区 `local_tz_offset_secs()`（`chrono::Local::now().offset().local_minus_utc()`），取消硬编码 UTC+8；3) `TodoProvider` 接入真实 `work-items.fpack/1` HTTP 客户端（`AUTO_TODO_FP_URL` → `POST /api/fp/v1/query` & `POST /api/fp/v1/set-done`，本地环回实测闭环），离线/无服务时回落共享原子文件并经 `AUTO_TODO_WORK_ITEMS_FILE` 透传子进程；4) `MusicProvider` 接入 `AUTO_MEDIA_ROOT` 真实本地音频目录扫描（含 WAV RIFF 时长解析）与 `AUTO_MUSIC_SESSION_FILE` 共享单实例会话落盘；5) `view_desktop()` 退场旧版窗口上层静态启动卡 `dashboard_cards()`，`DashboardToggle`/`DashboardClose` 统一控制桌面层独立小组件显隐，并同步更新 `shell/dashboard.at` 与 `shell/desktop.at`。 |
| **F-02** | Blocker | 1) `desktop_host.rs` `PointerPressed` 在收起态与展开态均优先检测 `island_contains(x, y, vw)` 并立即阻断下层 `hit_widget_button` 与 `BG_WID`，`Xvfb :178` 实机反例点击展开活动岛内部 `(760, 62)`（正覆压 `013-todo`）实测 `todo-work-items.json` `write_count` 恒为 `1`、零穿透；2) 启动构建 `widgets` 解析真实 `resolve_mini_source_path` + `parse_declared_span`，`Xvfb :178` 实测 `012-clock`/`013-todo` 以 `w: 3`（`256×152`）落位；3) `WidgetHit` 新增 `Retry` 与 `BlankConsumed`，整卡拦截漏透、450 ms 双击空白开窗、断线态点击 `[重试]` 触发重连；4) 统一卡片头 28 px、Todo 行 32 px、音乐控制行 40 px 与命中区严格对齐；5) 编辑态点击小组件冻结业务动作的同时启动 `self.grid.begin_drag("widget:<app>", ...)`，松手调用 `grid.drop_at(...)` 完成拖移。 |
| **F-03** | Blocker | 1) `ClockProvider` 新增 `timer_active`，`sync_island_from_providers()` 跨 Tick 保留 `activity:clock-timer` 的 `pinned` 标志并在暂停态保留条目（显示「继续」/「重置」）直至重置或归零；2) 真桌面宿主全量接线：`PointerMoved` 更新 `island.hovered` 悬停冻结、`Alt+ArrowLeft/Right` 键盘轮切、`IslandCopyToGrid` + 活动岛「钉到桌面」按钮真实写入 `self.grid`（满格写提示并引导进入编辑态）、`opts.fullscreen` 与 `IslandPrivacy` 同步全屏/投屏/锁屏/减少动态、`WidgetUnmount` / `WidgetDisconnect` 接入挂卸与断连重连；3) `widget_rects()` 按 `m.visible` 过滤，切至工作区 2 时隐藏区 1 小组件不再绘制冻结卡；4) `widgets_host.on_tick(...)` 返回值并入 `desktop_redraw(_redraw)` 主动唤醒重绘；5) `launch_or_activate` 失败时调用 `hub.on_launch_failed(&app)` 回收 `pending_launches`。 |
| **F-04** | Medium | 按 PLAN-119 §5 直接原地修订 `docs/specs/shell/dashboard.md` `SD-01`～`SD-04`（移除旧固定 8×2 孵化面板与冗余 `SD-07` 内部矛盾），并使 `docs/specs/shell/activity-island.md` 与本报告指标同 R2/R3 实测严格逐项对账。 |
| **R2-01** | Blocker | 抽取 `island_shortcut_action()` 严格收窄活动岛快捷键：`Alt+I` 排除 `Ctrl`/`Logo`，`Alt+ArrowLeft/Right` 要求纯 `Alt`（`!ctrl && !shift && !logo`）且仅在活动岛展开或键盘聚焦且非空时生效，绝不抢占 PLAN-117 `Ctrl+Alt+ArrowLeft/Right` 切区键与 `Ctrl+Alt+Shift+ArrowLeft/Right` 跨区移窗键；新增单测 `r2_island_shortcuts_do_not_hijack_workspace_keys_and_widget_drag_clears_release` 与 `Xvfb :178` 实机 `Ctrl+Alt+N` → `Ctrl+Alt+Right` 切换至 `ws: 2`（`visibility_sync`、`active_subs: 0`、音乐后台保活）验证。 |
| **R2-02** | High | `desktop_host.rs` `PointerReleased` 的 `widget:` 拖拽分支在返回前调用 `self.ws.take_release(button)` 回收 `pending_releases`；同步在 `dismiss_island()` 全部 3 处调用点重算 `island.hovered` 并在 `copy_active_island_to_grid_live()` 防止重复插入同 `object_id` 占位。 |

---

## 3. V-01～V-04 自动化与真窗重放证据（R2）

### 3.1 单元测试与 CLI 夹具（全部 `--offline --locked`，零测试内隐式编译）

| 套件 | 命令摘要 | 结果 | 用时 |
| --- | --- | --- | --- |
| AutoUI `desktop_widgets` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_widgets -- --test-threads=1` | 5/5 PASS | 0.02 s |
| AutoUI `desktop_host` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host -- --test-threads=1` | 36/36 PASS | 0.44 s |
| AutoUI `desktop_layout` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_layout -- --test-threads=1` | 8/8 PASS | 0.07 s |
| AutoUI `shell-pack` | `cargo test --manifest-path crates/shell-pack/Cargo.toml -- --test-threads=1` | 14/14 PASS | 0.05 s |
| AutoUI `shell-pack` 新鲜度 | `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1/1 PASS | 1.58 s |
| UX-03 Python 端到端 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_03.py -v` | 6/6 PASS | 0.152 s |
| UX-02 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_02.py -v` | 7/7 PASS | 0.142 s |
| UX-01 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_01.py -v` | 11/11 PASS | 0.191 s |

### 3.2 V-01～V-04 关键指标对账（来源：`plan-artifacts/plan-119/ux03-ops-metrics.json`）

- **T-01 编译器 `view mini` 探针（0.097 s）**：经 `UiParser` + `lower_ui` 校验 4/4 真源通过（`012-clock` 宽 3、`013-todo` 宽 3、`020-music-player` 宽 2、`025-sys-monitor` 宽 2，枚举各应用真实 `msg` 变体）；未注册、缺 `view mini` 伪声明（含注释伪声明）、协议版本失配、后端不可用 4/4 具名拒绝。
- **V-01（AC-01 四源真变更，0.005 s）**：时钟跨越 `23:59 → 00:00` 且日期由 `2026年12月27日` 滚至 `2026年12月28日`；监视器真实 `procfs` 采样 + 可控负载升降轨迹 `[12, 82]`；待办真写盘回读 `todo_disk_wi1_done: true`（`rev: 2`）；音乐播放推进至 `15 s`（`music_instances: 1`）。
- **V-02（AC-02 共享业务与幂等，0.009 s）**：无窗勾选待办写入恰一次（`todo_write_count: 1`），重复 `request_id`（`DuplicateNoOp`）、过期修订（`StaleRevision`）、只读 `git:` 项（`Rejected`）均零额外写入，重开回读一致；另在 `r2_compiler_mini_parser_fp_http_music_media_root_and_timer_pin` 验证环回 `work-items.fpack/1` HTTP `POST /api/fp/v1/query` + `POST /api/fp/v1/set-done` 往返与 `AUTO_MEDIA_ROOT` 本地 WAV 曲库扫描及共享会话重开一致；音乐经桌面小组件起播 → 活动岛暂停 → 原地升格主窗继续（并发启动合并、已有窗聚焦）→ 关窗后台保活 → 二次升格同曲同秒，`playback_instance_count == 1`。
- **V-03（AC-03 活动岛仲裁、隐私与时延，0.004 s）**：多活动争用与计数准确；展开期间新来高优先计时器不偷换当前按钮（`frozen_active_unchanged: true`, `overflow: 2`）；无鼠标键盘轮切可用，收起还焦至原槽位 `12`；投屏隐藏私密标题（`share_redacted: true`）、锁屏屏蔽未授权媒体（`lockscreen_redacted: true`）、全屏收进托盘（`fullscreen_tray_folded: true`）；常规动效 `170 ms`（140～200 ms）、减少动态 `60 ms`（≤ 80 ms）；满格复制引导整理（`copy_full_guide: true`）；100 次热态动作反馈 **P50 = 0.0060 ms（0.005968 ms）、P95 = 0.0085 ms（0.008528 ms）、Max = 0.0488 ms（0.048769 ms）**（远优于 ≤ 50 ms）。
- **V-04（AC-04 遮挡降耗、主题翻转与 10 轮代次释放，0.007 s）**：完全遮挡 60 s 零多余重绘（`occluded_redraw_delta: 0`），音乐后台推进至 `60 s`；切至工作区 2 保持 60 s 订阅归零（`hidden_subs_count: 0`），翻转主题重显立即拉取最新修订（`reshow_dirty: true`, `reshow_rev_fresh: true`）；10 轮断线/换代/挂卸注入 20 条旧回调全部拒绝（`stale_callbacks_rejected: 20`），末视图退出后专属表面与活跃订阅均为 `0`。

### 3.3 Spark Linux ARM64 私有 Xvfb `:178` 真窗重放（`live-replay-summary.json`）

命令：`AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 AUTO_OS_UX_TRACE=1 ICED_BACKEND=wgpu bash scripts/desktop.sh iced --candidate-dir /home/zpm/autostack/plan-artifacts/plan-119/target/debug`（隔离 `HOME` / `XDG_RUNTIME_DIR` / `AUTO_VM_STORAGE_FILE` / `AUTO_DESKTOP_CONFIG` / `AUTO_DESKTOP_LAYOUT_FILE` / `AUTO_TODO_WORK_ITEMS_FILE`，取消 `DBUS_SESSION_BUS_ADDRESS`）：

1. **Run 1（活组件真实点击 + span-3 落位 + 活动岛键控 + F-02 点击零穿透反例）**：
   - 顶层共享窗恰一：`0x400002 'AutoOS Desktop' 1280x800+0+0`，启动日志校验通过全部 4 个真实 `view mini` 应用；实测 `desktop-layout.json` 中 `widget:012-clock` 与 `widget:013-todo` 跨度均为 `w: 3`（实绘 `256×152`）。
   - XTest 点击 `013-todo` 首项勾选区 → `[ux-widget]` 输出 `action:toggle_done:Applied`，盘上 `todo-work-items.json` 原子提交 `wi1_done: true`、`write_count: 1`、`revision: 2`。
   - XTest 点击 `020-music-player` 播放区 → `[ux-widget]` 输出 `action:play_pause:Applied`（`music_instances: 1`），`[ux-island]` 同步输出 `provider_action`。
   - XTest `Alt+I` 展开活动岛（`island_expand`）后，刻意点击岛内正覆压底层 `013-todo` 的 `(760, 62)` → **零穿透**，`todo-work-items.json` 保持 `revision: 2`、`write_count: 1`、`wi1_done: true`；`Escape` 收起还焦（`island_dismiss`）。
   - XTest `Ctrl+Alt+N` 新建工作区 2 后按 `Ctrl+Alt+Right` → `[ux-state]` 切至 `ws: 2`，`[ux-widget]` 输出 `visibility_sync`（`active_subs: 0`、`music_playing: true`、`music_instances: 1`），确认 `R2-01` 切区键零抢占。
   - 编辑态（`F2`）下点击小组件触发 `edit_freeze_activate` 冻结业务动作且不误改状态。
2. **Run 2（冷启持久化验证）**：
   - 再次冷启并附着共享窗，核验 `todo-work-items.json` 保持 `revision: 2`、`write_count: 1`、`wi1_done: true`，无重复写入。

---

## 4. 已知限制与后续交接

- **Windows x64 验收**：按 `plan_revision: 2` 约定，本轮在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-04 与 AC-01～AC-04 验收；Windows x64 共享窗补验统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。
- **跨进程 ACE 子应用与离线默认模式**：当前 `ui-desktop` 以独立子进程运行 ACE 主窗应用（`auto-ui-tool --internal-vm-exec-ace`），桌面活小组件在宿主侧经真实 `UiParser`/`lower_ui` 校验 `view mini` 契约后由桌面层渲染并绑定单源提供方（当 `AUTO_TODO_FP_URL` 指向运行中的 `013-todo` `work-items.fpack/1` 服务时直接走 HTTP 读写其 SQLite 库，离线隔离环境走共享原子文件；音乐通过 `AUTO_MEDIA_ROOT` 与 `AUTO_MUSIC_SESSION_FILE` 共享曲库与单实例会话）。后续若引擎在多进程间开放同进程共享 ACE `view mini` 直接投影通道，可平滑替换宿主绘制适配层而不改协议与单源契约。
- **ACS 真实下载与 Aunix 可信锁屏/托盘**：本案交付共享 `TaskActivityIdentity` 与 `TrayFolded` 接口，真实 ACS 下载/提醒联调归 [PLAN-121](../plans/archive/121-desktop-ux-05-notifications-acs.md)，真实 Aunix 托盘与可信锁屏组合复测归 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md)。
- **组合债 `DEBTS.md#ace-desktop-interactions`**：维持 `open` 至 PLAN-124 总验收后裁决。
