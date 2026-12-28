# PLAN-121（UX-05）交付报告 · 通知中心与 ACS 任务、通知及提醒接入（R2）

- **Plan**: `PLAN-121` (`UX-05`, `plan_revision: 2`)
- **Lead Repo**: `auto-os` (`plan-121-dev`) + `auto-ui` (`os-121-dev`)
- **Verification Platform**: Spark Linux ARM64 共享桌面窗口（`AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0`）；Windows x64 共享窗验收按 r2 约定统一移交 `PLAN-124`（`UX-08`），本报告不以 Linux 结果签收 Windows；COSMIC/自有会话与真实锁屏收发移交 `PLAN-122`（`UX-06`）。

## 1. 实现与 R2 返修闭环摘要（`F-01`～`F-04`）

1. **真实应用通知上行核验与 UTF-8 边界防护（AC-01 / `F-03`）**：
   - `auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop.rs`：`AceNodeDesktopWindow::drain_desktop_commands` 按每实例字节水位读取 Package/ACE 引擎实时 `__desktop_cmd`（R2 增加 `payload.is_char_boundary(wm)` 多字节 UTF-8 安全守卫），配合 `client_runtime.rs` 首帧 `drain_desktop_bus`，恢复 `020-music-player` 空曲库 `notify` 上行。
   - `rqhost.rs` + `desktop_rq.rs` + `desktop_host.rs`：将普通 ACE 应用的 `ControlMsg::DesktopBus` 转发至宿主 `reconcile_spawned`，按存活注册 `(app_id, slot, generation, workspace_id)` 实名核验，仅放行 `notify`/`log`，拒绝未注册发件方、越权动词与冒充 `system`/`urgent` 并记 `security_audit`。
2. **右上角锚定通知中心、每条最多 2 个动作按钮与键盘导航（AC-01、AC-02 / `F-01`, `F-03`）**：
   - `auto-os/shell/notification_center.at`（同步至 `auto-ui` `assets/notification_center.at` 并重生成 `shell-pack`）：采用 `row(flex) + flex-1 spacer + w-80` 稳妥锚定右上角，分离标题行与筛选/撤销工具行（`全部`/`未读`/`撤销`/`全部清除`），渲染每条最多 2 个有效动作按钮（`notes_action\t<id>\t<act>`）、键盘选中行高亮与 `Tab` 动作焦点高亮，以及顶部 `__panel_notice` 可见说明条。
   - 统一 × 钮、外点 scrim、`Esc`、行点击 `OpenSource`（`notes_open\t<id>` + 幂等 `notes_close`）与铃铛经宿主 `close_notes_panel` 复位 `__wm_notes_visible` 与铃铛高亮并还焦。
   - `desktop_host.rs` 在面板展开期响应 `ArrowUp`/`ArrowDown`（即时 `push_notes_surface()` 刷新高亮）、`Tab`（切入选中项有效动作）、`Enter`（执行焦点动作或打开通知并跳转）与 `Delete`（清除），并记录宿主机热态操作耗时 `host_op_ms`。
3. **横幅渲染、悬停暂停、DND vs Priority 区分、退出摘要与定期淘汰（AC-05 / `F-02`）**：
   - `view_desktop()` 在右上角渲染最多 1 张非抢焦 `active_banner`（锁屏/投屏脱敏，悬停/聚焦/读屏暂停并显示 `已暂停`）；`PointerMoved` 命中 `banner_rect` 实时更新 `banner_hovered`；`Tick` 推进 `tick_banner(dt_ms)`（到期仅收横幅、保留历史）并定期调用 `enforce_retention(now_s)` 持久化已清水位。
   - `PrivacyDndState::allows_banner()` 严格区分工作区 `Dnd`（全静默，仅可信面 `Urgent` 放行）与 `Priority`（放行显式 `dnd_exceptions`）；退出免打扰自动通过 `active_banner` 与 `__panel_notice` 展示汇总摘要；点击无来源/失效来源通知（`MissingSource`）同步展示非抢焦说明横幅与面板提示条。
4. **ACS 任务摘要、活动岛对账、撤销授权核验与外部提醒宿主实接（AC-03、AC-04 / `F-01`）**：
   - `DesktopHostState` 实接 `ingest_acs_task_update`（实时调用 `sync_tasks_to_island(&mut self.widgets_host.hub.island)` 与 UX-03 共享 `TaskActivityIdentity`）、`set_acs_grant`、`consume_external_reminder`、`dispatch_notification_action`（按 `task_key`/`reminder_key` 分别路由至 ACS 授权/二次确认/丢回执 `PendingRequery` 或外部提醒转发，结果写入 `__panel_notice`），并通过特权宿主总线 `acs_task_json` / `acs_grant_json` / `reminder_trigger_json` 可达。
   - `undo_clear()` R2 补齐对 `acs_grants` 存在性、有效期、`service_instance_id`、`grant_rev` 与动作白名单的复核，绝不复活过期/撤权动作。
   - 规范增量：`SD-01`（`docs/specs/shell/showdesk-ux-polish.md` SD-04/05）与 `SD-02`（`docs/specs/shell/notification-center.md`）按实接行为同步更新。

## 2. R2 实测验证证据（Spark Linux ARM64，全 debug profile）

| 验证项 | 命令 / 场景 | 结果 |
|---|---|---|
| Shell Pack 刷新与测试 | `test_shell_pack_lib_freshness` + `cargo test -p shell-pack` | PASS（freshness 1/1；`shell-pack` **17/17**，含右上锚定 `hx>800, hy<80`、`__panel_notice`、动作按钮 `暂停` → `notes_action\t7\tpause`、行点击 `notes_open`+幂等 `notes_close` 及带实时时钟铃铛角标点击） |
| 核心引擎单测 | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_notifications` | PASS（**7/7**，含 `f01_undo_never_revives_expired_or_revoked_grant_actions` 与 `f02_workspace_dnd_silences_exceptions_while_priority_allows_them`） |
| 宿主集成单测 | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host` | PASS（**41/41**，含 3 项新增 UX-05 宿主集成测试：ACS+活动岛对账/授权/重查/清除 0 cancel/提醒转发、横幅悬停暂停/DND 摘要/无来源说明、键盘选中/Tab/快照投影） |
| 产品自动化套件 | `python3 -B scripts/tests/test_desktop_ux_05.py -v` + 回归 `04`/`03`/`02` | PASS（5/5 + 5/5 + 6/6 + 7/7） |
| 真实 Xvfb 共享窗重放 | 私有 `Xvfb :195`（1280×800），`ui-desktop --shared-windows --ace-launch 020-music-player` + 空 `AUTO_MEDIA_ROOT` + X11 XTest 真键鼠 | PASS：`020-music-player` 真实上行 `app_notify`（`unread=1, badge="1", banner_active=true`）；铃铛 `(1026,767)` 打开保未读（`expand_ms=170`）；`Esc`/外点均复位铃铛并还焦 `focus=1`；`ArrowDown`/`Tab`/`Delete` 生效并持久化 `notifications.json`（`items=0, watermarks=1`）；33 次热态宿主采样 **`host_op_p95_ms = 0.492 ms ≤ 50 ms`**（max `0.583 ms`） |

## 3. 限制与上游提供方边界（按 PLAN-121 §10 诚实声明）

- **真实应用端到端已实机验证**：`020-music-player` 空曲库通知经真实 IPC 管道至编译 Shell 与桌面横幅全链已实机闭环。
- **ACS / 提醒上游提供方边界**：`DesktopHostState` 与 `NotificationCenterHost` 已完成 ACS 任务摘要、活动岛对账、授权动作/丢回执重查及外部提醒消费/转发宿主接线与宿主级单测/受控样本验证；真实 `auto-get`（`downloads-service`）/ `auto-man` 守护进程实时推送订阅与 `012-clock` / `016-calendar` / `013-todo` 外部常驻调度器实机交件仍按 PLAN-121 §10 依赖上游提供方交付，未交付前各提醒源维持显式 `PendingProvider` 状态、绝不以 Shell 本地定时器补齐。
- **平台边界**：Windows x64 共享桌面窗验收移交 `PLAN-124`，`DEBTS.md#ace-desktop-interactions` 保持 `open`；真实锁屏收发与 COSMIC/自有会话移交 `PLAN-122`。
