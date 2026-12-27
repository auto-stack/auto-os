# AutoOS 任务、通知与提醒宿主能力契约（`acs.notifications/1`）

- **状态**：active（as-built @ PLAN-146 / ACS-07，为 `PLAN-121` T-03/T-04 提供宿主服务契约）
- **接口**：`acs.notifications/1`（`schema_version: 1`）
- **实现**：`host/desktop/src/acs_notifications.rs`、`host/desktop/src/main.rs`（`--acs-notifications-op` / `--acs-notifications-verify`）
- **验真脚本**：`scripts/tests/verify_acs_notifications.py`（V-01..V-06）

## 1. 通知上行、身份防冒充与水位

1. **宿主身份核验**：仅白名单调用方可调用本服务。`source_kind = system` 仅允许 `caller = "desktop-host"` 发布；普通应用不得冒充系统身份或伪造他人 `app_id`（返回 `identity_spoof_denied`）。
2. **未读水位与角标**：`open-panel` / `close-panel` 为幂等状态更新，打开面板绝不自动清除未读数；`badge_label` 在未读数 `> 9` 时返回 `"9+"`。
3. **筛选清除、撤销与重启零重播**：
   - `clear` 仅清除匹配的非必处理通知，并将 `event_id` 记入持久化 `cleared_watermark_ids`；重启后重复投递同 `event_id` 直接拒重播（`event_already_cleared`）。
   - `undo-clear` 仅在撤销窗口内（默认 `5000 ms`，拒绝时钟倒退）恢复该批次通知，不误删期间新到达的通知（`event_seq > batch.max_seq`）。
4. **禁存来源与保留上限**：`no_persist = true` 的通知绝不写入磁盘持久化文件；超出最大保留条数或保留时长时优先淘汰最旧非必处理项并记录水位。

## 2. 保护态与免打扰

1. 锁屏（`lock_screen`）、屏幕共享（`screen_share`）、全屏（`fullscreen`）、全局免打扰（`dnd_global`）及分区免打扰（`dnd_workspaces`）下，非必处理通知横幅自动抑制（`banner_suppressed = true`），且恒零抢焦（`steals_focus = false`）。
2. 锁屏或屏幕共享态下，`list-view` 输出的 `display_title` / `display_body` 脱敏为 `"[Redacted]"`；审计日志严格零正文/零标题泄露。

## 3. 任务中心摘要与授权取消（`provider + task_id`）

1. **复合键隔离**：任务按 `(owner_principal, provider, task_id)` 唯一定位，`auto-get` 与 `auto-man` 出现相同局部 `task_id` 互不冲突。
2. **单调进度与终态去重**：乱序进度（`update_seq <= current.update_seq`）被忽略（`ignored_stale = true`）；终态（`succeeded` / `failed` / `cancelled`）最多产生一条终态通知（`terminal_notified = true`），断连重查与重复上报零重复通知。
3. **回跳与取消边界**：`return-to-task` 返回原提供方、任务 ID、工作区与应用标识（来源不可用时返回 `target_unavailable`）；`cancel-task` 必须持有显式 `provider_cancel_grant = true` 方可调用提供方取消，未授权返回 `cancel_unauthorized`（`provider_cancel_calls` 零增长）；清除通知或历史绝不触发提供方取消。

## 4. 提供方提醒调度（Clock / Calendar / Todo）

1. 仅 `012-clock`、`016-calendar`、`013-todo`（或受托 `desktop-host`）可注册与变更提醒；`shell-notifications` 或未授权调用方禁止以 Shell 本地定时器伪造提醒（`provider_not_allowed`）。
2. 所有触发点以 UTC 毫秒（`fire_at_utc_ms`）归一化求值，跨时区切换不重报、不漏报；睡眠唤醒越过触发点时经 `evaluate-due` 对每条仍有效提醒恰触发一次并记录 `(object_version, trigger_seq)` 回执。
3. 稍后提醒（`snooze`）、改期（`reschedule`，要求 `new_object_version > object_version` 并作废旧触发点）与删除（`delete`）后，过期或已删提醒恒零误报。

## 5. 平台验证边界

- **Spark Linux ARM64**：已对编译后 `ui-desktop` 多进程通过 Rust `acs` 单测、`verify_acs_notifications.py`（V-01..V-06）及全量 19 套 `ui-desktop` ACS E2E 回归。
- **未签收边界**：`shell/notification_center.at` / `shell/shell.at` 的桌面视觉与键盘动画交互（`PLAN-121` T-01/T-02/T-05）、自有会话真实锁屏（`PLAN-122`）及 Windows x64 共享窗（`PLAN-124`）保持对应桌面 UX 计划边界。
