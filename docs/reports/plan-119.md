# [PLAN-119] UX-03 · 可交互小组件、活动岛与共享业务状态 — 实施与验收报告

- **计划版本**：`plan_revision: 2`（r2 平台分工：Spark Linux ARM64 共享桌面窗口全量首验，Windows x64 共享窗验收统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows）
- **日期**：2026-12-27
- **实施专树**：`/home/zpm/autostack/.wt/os-119/`
  - `auto-os` 分支 `plan-119-dev`（基线 `main@31238dc`）
  - `auto-ui` 分支 `os-119-dev`（基线 `master@05c8068f`）
  - 只读兄弟仓：`auto-lang@46dc107c17`、`auto-man@599270e`、`auto-down@ec81459`、`auto-parser@216385f`、`auto-web@f5ea253`、`auto-tools@339b0b4`、`auto-get@0b49579`、`auto-jade@3a63e03`、`auto-lookup@536787c`
- **隔离产物根**：`/home/zpm/autostack/plan-artifacts/plan-119/`（已在 `.retention/policy.json` 登记）

---

## 1. 候选二进制与组合体检

### 1.1 已核候选目录（`/home/zpm/autostack/plan-artifacts/plan-119/target/debug`）

经 `ui-desktop --ace-stamp-candidate` 生成 `ace-candidate.json`（格式 v1，PLAN-064/B-HOST-I）：

| 制品 | 宿主/引擎分类 | BLAKE3 | SHA-256 |
| --- | --- | --- | --- |
| `ui-desktop` | AutoOS 宿主 | `092d5ef8c7e31e2611ad4f3400c95d798b0cffc8ae83cfcdbd5c48adc9a1edf1` | `34c1fe23409c0fad849139b57cdd6c1f87995b1eeb1a3441709bbf7cb488e3b1` |
| `auto-ui-tool` | AutoUI 引擎 | `06d8766f7bbf7ddf2adff0fc9f4181a85a4b6a3ea6e0d8e95adf80f971f2c1e0` | `f3983db294af9c1b9fb7759024387f2e8a86b9430ed351e9347c7d60c37d3e51` |
| `auto` | AutoMan CLI (`599270e`) | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

### 1.2 组合与源码一致性体检

- `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**
- `crates/shell-pack/src/lib.rs` 同步：`regen_shell_pack` 重生成并由 `test_shell_pack_lib_freshness` 验证 **1/1 PASS**。

---

## 2. 核心变更清单

### AutoUI（`os-119-dev`）
- `crates/auto-ui-runtime/src/ui/desktop_widgets.rs`：四源 `view mini` 声明与版本/后端校验（`validate_mini_view_source` + `resolve_mini_source_path`）、`ClockProvider` / `TodoProvider`（原子文件单源存储）/ `MusicProvider`（严格单播放实例 `playback_instance_count == 1`）/ `MonitorProvider`（真实 `/proc/stat` + `/proc/meminfo` 采样）、`ActionReceipt` 幂等账本与修订/代次拦截、`ActivityIslandState`（仲裁/冻结/键盘/隐私/全屏托盘折叠/动效门限）、`WidgetHub` 遮挡降耗与 10 轮挂卸代次寿命追踪。
- `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_widgets_host.rs`、`desktop_host.rs`、`desktop_workspaces.rs`、`desktop_rq.rs`：在 `view_desktop()` 将独立活小组件置于壁纸与桌面图标之上、应用窗之下（`window_layers` 之前），以单源 z-order 路由 `hit_widget_button` 杜绝双触冒泡与穿窗误触；接入活动岛渲染、`Alt+I` / `Esc` / 外点还焦、任务栏 `island_toggle` 总线动词、窗口停靠/关闭会话通知与 `[ux-widget]` / `[ux-island]` 跟踪日志。
- `crates/shell-pack/src/lib.rs`、`crates/auto-ui-runtime/src/ui/mod.rs`、`README.md`（互链回指 AutoOS PLAN-119）。

### AutoOS（`plan-119-dev`）
- `shell/shell.at`：任务栏系统区新增活动岛切换入口 `IslandToggle` → `island_toggle`。
- `host/desktop/src/desktop_widgets.rs` & `host/desktop/src/main.rs`：接入 `--ux03-op` CLI 验证入口（`probe_mini_views`、`v01_live_sources`、`v02_shared_state`、`v03_island_privacy`、`v04_visibility_churn`）。
- `scripts/tests/test_desktop_ux_03.py`：6 项端到端测试与 `[ux-widget]`/`[ux-island]` 轨迹断言。
- 规范增量：SD-01 `docs/specs/shell/dashboard.md`（SD-07）、SD-02 新增 `docs/specs/shell/activity-island.md`。

---

## 3. V-01～V-04 自动化与真窗重放证据

### 3.1 单元测试与 CLI 夹具（全部 `--offline --locked`，零测试内隐式编译）

| 套件 | 命令摘要 | 结果 | 用时 |
| --- | --- | --- | --- |
| AutoUI `desktop_widgets` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_widgets -- --test-threads=1` | 4/4 PASS | 0.02 s |
| AutoUI `desktop_host` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host -- --test-threads=1` | 35/35 PASS | 0.54 s |
| AutoUI `desktop_layout` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_layout -- --test-threads=1` | 8/8 PASS | 0.07 s |
| AutoUI `shell-pack` | `cargo test -p shell-pack -- --test-threads=1` | 14/14 PASS | 0.06 s |
| AutoUI `shell-pack` 新鲜度 | `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1/1 PASS | 1.62 s |
| UX-03 Python 端到端 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_03.py -v` | 6/6 PASS | 0.037 s |
| UX-02 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_02.py -v` | 7/7 PASS | 0.136 s |
| UX-01 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_01.py -v` | 11/11 PASS | 0.194 s |

### 3.2 V-01～V-04 关键指标对账（来源：`plan-artifacts/plan-119/ux03-ops-metrics.json`）

- **T-01 声明探针（0.014 s）**：4/4 真源校验通过（`012-clock` 宽 3、`013-todo` 宽 3、`020-music-player` 宽 2、`025-sys-monitor` 宽 2）；未注册、缺 `view mini` 伪声明、协议版本失配、后端不可用 4/4 具名拒绝。
- **V-01（AC-01 四源真变更，0.006 s）**：时钟跨越 `23:59 → 00:00` 且日期由 `2026年12月27日` 滚至 `2026年12月28日`；监视器真实 `procfs` 采样 + 可控负载升降轨迹 `[12, 82]`；待办真写盘回读 `todo_disk_wi1_done: true`（`rev: 2`）；音乐播放推进至 `15 s`（`music_instances: 1`）。
- **V-02（AC-02 共享业务与幂等，0.006 s）**：无窗勾选待办写入恰一次（`todo_write_count: 1`），重复 `request_id`（`DuplicateNoOp`）、过期修订（`StaleRevision`）、只读 `git:` 项（`Rejected`）均零额外写入，重开回读一致；音乐经桌面小组件起播 → 活动岛暂停 → 原地升格主窗继续（并发启动合并、已有窗聚焦）→ 关窗后台保活 → 二次升格同曲同秒（`32 s`），`playback_instance_count == 1`。
- **V-03（AC-03 活动岛仲裁、隐私与时延，0.006 s）**：多活动争用与计数准确；展开期间新来高优先计时器不偷换当前按钮（`frozen_active_unchanged: true`, `overflow: 2`）；无鼠标键盘轮切可用，收起还焦至原槽位 `12`；投屏隐藏私密标题（`share_redacted: true`）、锁屏屏蔽未授权媒体（`lockscreen_redacted: true`）、全屏收进托盘（`fullscreen_tray_folded: true`）；常规动效 `170 ms`（140～200 ms）、减少动态 `60 ms`（≤ 80 ms）；满格复制引导整理（`copy_full_guide: true`）；100 次热态动作反馈 **P50 = 0.0054 ms、P95 = 0.0086 ms、Max = 0.0298 ms**（远优于 ≤ 50 ms）。
- **V-04（AC-04 遮挡降耗、主题翻转与 10 轮代次释放，0.006 s）**：完全遮挡 60 s 零多余重绘（`occluded_redraw_delta: 0`），音乐后台推进至 `60 s`；切至工作区 2 保持 60 s 订阅归零（`hidden_subs_count: 0`），翻转主题重显立即拉取最新修订（`reshow_dirty: true`, `reshow_rev_fresh: true`）；10 轮断线/换代/挂卸注入 20 条旧回调全部拒绝（`stale_callbacks_rejected: 20`），末视图退出后专属表面与活跃订阅均为 `0`。

### 3.3 Spark Linux ARM64 私有 Xvfb `:178` 真窗重放（`live-replay-summary.json`）

命令：`AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 AUTO_OS_UX_TRACE=1 ICED_BACKEND=wgpu bash scripts/desktop.sh iced --candidate-dir /home/zpm/autostack/plan-artifacts/plan-119/target/debug`（隔离 `HOME` / `XDG_RUNTIME_DIR` / `AUTO_VM_STORAGE_FILE` / `AUTO_DESKTOP_CONFIG` / `AUTO_DESKTOP_LAYOUT_FILE` / `AUTO_TODO_WORK_ITEMS_FILE`，取消 `DBUS_SESSION_BUS_ADDRESS`）：

1. **Run 1（活组件真实点击 + 活动岛键控）**：
   - 顶层共享窗恰一：`0x400002 'AutoOS Desktop' 1280x800+0+0`，启动日志校验通过全部 4 个真实 `view mini` 应用。
   - XTest 点击 `desktop-layout.json` 实际排布坐标内的 `013-todo` 首项勾选区 → `[ux-widget]` 输出 `action:toggle_done:Applied`，盘上 `todo-work-items.json` 原子提交 `wi1_done: true`、`write_count: 1`、`revision: 2`（单次点击恰一次写入，无双触冒泡）。
   - XTest 点击 `020-music-player` 播放区 → `[ux-widget]` 输出 `action:play_pause:Applied`（`music_instances: 1`），`[ux-island]` 同步输出 `provider_action`。
   - XTest `Alt+I` → `[ux-island]` 输出 `island_expand`；`Escape` → `[ux-island]` 输出 `island_dismiss`。
   - `test_desktop_ux_03.check_widget_and_island_trace` 实机轨迹全项通过。
2. **Run 2（冷启持久化验证）**：
   - 再次冷启并附着共享窗，核验 `todo-work-items.json` 保持 `revision: 2`、`write_count: 1`、`wi1_done: true`，无重复写入。

---

## 4. 已知限制与后续交接

- **Windows x64 验收**：按 `plan_revision: 2` 约定，本轮在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-04 与 AC-01～AC-04 验收；Windows x64 共享窗补验统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。
- **ACS 真实下载与 Aunix 可信锁屏/托盘**：本案交付共享 `TaskActivityIdentity` 与 `TrayFolded` 接口，真实 ACS 下载/提醒联调归 [PLAN-121](../plans/121-desktop-ux-05-notifications-acs.md)，真实 Aunix 托盘与可信锁屏组合复测归 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md)。
- **组合债 `DEBTS.md#ace-desktop-interactions`**：维持 `open` 至 PLAN-124 总验收后裁决。
