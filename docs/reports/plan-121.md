# PLAN-121（UX-05）交付报告 · 通知中心与 ACS 任务、通知及提醒接入

- **Plan**: `PLAN-121` (`UX-05`, `plan_revision: 2`)
- **Lead Repo**: `auto-os` (`plan-121-dev`) + `auto-ui` (`os-121-dev`)
- **Verification Platform**: Spark Linux ARM64 共享桌面窗口（`AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0`）；Windows x64 共享窗验收按 r2 约定统一移交 `PLAN-124`（`UX-08`），本报告不以 Linux 结果签收 Windows。

## 1. 实现摘要

1. **真实应用通知上行与核验（AC-01）**：
   - `auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop.rs`：`AceNodeDesktopWindow::drain_desktop_commands` 按每实例字节水位读取 Package/ACE 引擎实时 `__desktop_cmd`，配合 `client_runtime.rs` 首帧 `drain_desktop_bus`，恢复 `020-music-player` 空曲库 `notify` 上行。
   - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/rqhost.rs` + `desktop_rq.rs`：`HostAction::DesktopBus` 转发 `RqEvent::DesktopBus` 至宿主 `DesktopHostState::reconcile_spawned`，按注册存活 `(app_id, slot, generation, workspace_id)` 核验发件方并限制普通应用仅可发 `notify`/`log`，拒绝未注册发件方、越权动词与冒充 `system`/`urgent` 并落 `security_audit`。
2. **单源通知中心引擎、显式已读与幂等关闭（AC-01、AC-02、AC-05）**：
   - 新增 `auto-ui/crates/auto-ui-runtime/src/ui/desktop_notifications.rs`（`NotificationCenterHost`）：实现 `Ongoing` / `ActionRequired` / `Recent` 分组、筛选、线程聚合、显式已读（打开面板不清未读、`>9` → `"9+"`）、过滤快照清除、有界撤销（按 `(id, rev)` 合并、不复活失效动作）、原区/原窗/原文档定位与无来源说明、敏感/验证码脱敏、`no_store` 禁存、锁屏/投屏/全屏/工作区 `dnd_pref` 免打扰投影、上限保留（200 条或 7 天先到先清）与原子落盘（`.bak.json` + `.tmp -> rename` + `.corrupt.json` 隔离 + 已清水位持久化）。
   - `auto-os/shell/notification_center.at` 与 `shell-pack`：修复 `OpenSource` 仅本地置隐藏的 DEBT-025 缺陷，统一 × 钮、外点 scrim、`Esc`、来源跳转与铃铛走宿主 `close_notes_panel` 幂等关闭、同步复位铃铛高亮并还焦，补充 `全部`/`未读`/`撤销` 控件；`desktop_host.rs` 支持展开期 `ArrowUp/Down`、`Delete`、`Enter`、`Escape` 键盘导航并输出 `[ux-notify]` 观测。
3. **ACS 任务摘要、命名空间隔离与活动岛对账（AC-03）**：
   - 按 `(provider_id, task_id)` 隔离 `auto-get` 与 `auto-man` 局部同 ID 任务，经 `sync_tasks_to_island` 复用 UX-03 `TaskActivityIdentity`；实现乱序 `event_seq` 单调保护、旧 `service_instance_id` 实例围栏、默认只读与显式授权动作（`pause`/`resume`/`retry`/`cancel`）、破坏性动作确认、丢失回执转 `PendingRequery`（不盲重发）、终态仅提醒一次，且关闭/清除中心绝不调用提供方 `cancel`（`acs_cancel_invocations == 0`）。
4. **外部提醒消费（AC-04）**：
   - 仅消费外部调度提供方（`012-clock`、`016-calendar`、`013-todo`）触发回执，未交付调度方保持 `PendingProvider` 如实拒收、绝不以 Shell 本地定时器伪造；按 `(provider_id, object_id, trigger_epoch_s, object_rev)` 持久化去重覆盖跨时区、休眠唤醒与冷重启，删除/过期对象零误报，稍后/改期意图转发原调度方。
5. **规范增量**：
   - `SD-01`：更新 `docs/specs/shell/showdesk-ux-polish.md` SD-04/05。
   - `SD-02`：新增 `docs/specs/shell/notification-center.md`。

## 2. 验证证据（Spark Linux ARM64）

| 验证项 | 命令 / 场景 | 结果 |
|---|---|---|
| Shell Pack 刷新与测试 | `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` + `cargo test -p shell-pack` | PASS（freshness 1/1；`shell-pack` 16/16，含 `notification_row_click_emits_notes_open_and_idempotent_notes_close` 与 `shell_bell_button_toggles_notes_and_displays_badge`） |
| 核心引擎单测 | `cargo test -p auto-ui-runtime --lib desktop_notifications` | PASS（5/5：AC-01～AC-05） |
| 产品自动化套件 | `python3 -B scripts/tests/test_desktop_ux_05.py -v` | PASS（5/5：V-01～V-05） |
| 跨计划回归 | `test_desktop_ux_04.py` / `03.py` / `02.py` | PASS（5/5 + 6/6 + 7/7） |
| 真实 Xvfb 共享窗重放 | 私密 `Xvfb :195`（1280×800），`ui-desktop --shared-windows --ace-launch 020-music-player` + 空 `AUTO_MEDIA_ROOT` + X11 XTest 真键鼠 | PASS：真实 `020-music-player` 上行 `app_notify`（`unread=1, badge="1"`）；点铃铛 `(1026,767)` 打开后未读仍为 `1`（`expand_ms=170`）；`Esc` 与外点 scrim `(120,300)` 均复位 `visible=false, bell_highlighted=false` 并还焦 `focus=1`；键盘 `Delete` 清除后 `unread=0, badge=""` 且 `notifications.json` 持久化 `items=0, watermarks=1` |

## 3. 限制与移交

- Windows x64 共享桌面窗口验收（`pwsh -File scripts/desktop.ps1 -Track iced`）按 r2 约定移交 `PLAN-124`；`DEBTS.md#ace-desktop-interactions` 维持 `open` 至 `PLAN-124` 闭环。
- 真实锁屏收发与 COSMIC/自有会话唯一送达路径按计划移交 `PLAN-122`（UX-06）。
- 未获外部调度器实机交件的提醒提供方继续维持 `PendingProvider` 显式状态，等待对应提供方交付后实机接入。
