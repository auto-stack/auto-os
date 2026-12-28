# Spec: 通知中心、ACS 任务摘要与提醒接入合同（PLAN-121 SD-02）

> Source of truth for `NotificationCenterHost` (`auto-ui/crates/auto-ui-runtime/src/ui/desktop_notifications.rs`), compiled Shell `shell/notification_center.at`, ACS task reconciliation (`auto-get`, `auto-man`), and external reminder inbox consumption (`012-clock`, `016-calendar`, `013-todo`).
> Delivered by PLAN-121 (UX-05); Spark Linux ARM64 shared-window verified first, Windows x64 shared-window acceptance consolidated in PLAN-124 (UX-08).

## 1. 上行核验与安全边界

- **注册实例核验**：所有普通 ACE 应用的 `DesktopBus` 上行经 `rqhost::RqEvent::DesktopBus` 进入 `DesktopHostState`，由宿主绑定存活实例的 `(app_id, slot, generation, workspace_id)`；未知槽位或空 `app_id` 一律拒收并写入 `security_audit`。
- **动词白名单**：普通应用仅允许 `notify` 与 `log` 动词；任何特权动词（`shutdown`、`workspace_delete`、`notes_clear` 等）均 fail-closed 拒绝。
- **身份与紧急提权隔离**：仅 `trusted_surface == true` 的宿主/可信面可发 `Urgent` 或系统身份通知；普通应用试图冒充 `system`/`host` 或发 `urgent` 均拒绝并落审计。

## 2. 通知中心视图、筛选、清除与撤销

- **单源分组**：`Ongoing`（正在进行）→ `ActionRequired`（需要处理）→ `Recent`（最近），每条最多 2 个动作，同 `(source_app, session_id)` 支持线程分组。
- **显式已读与角标**：打开面板不改未读；仅点击正文或显式标记已读更新状态；`> 9` 显示 `"9+"`，`0` 为空串。
- **过滤快照清除与有界撤销**：`notes_clear` 仅清除当前过滤快照内的 `Recent` 可清项，保留 `Ongoing` 与 `ActionRequired` 项及过滤外项；清除后到达的新通知不受撤销影响；短时撤销窗口（默认 8 s）按 `(id, rev)` 合并，复核 `acs_grants` 存在性、有效期、`service_instance_id`、`grant_rev` 与动作权限，绝不复活已终态、授权失效或已删除对象的操作。
- **键盘访问、右上角锚定与关闭**：右上角锚定卡片（`w-80`），面板展开期间支持 `ArrowUp`/`ArrowDown`（即时高亮选中行）、`Tab`（切入选中项有效动作按钮）、`Delete`、`Enter` 与 `Escape`；× 钮、外点 scrim、`Esc`、行点击与铃铛均通过宿主 `close_notes_panel` 幂等关闭、同步复位铃铛高亮并还原关闭前窗口焦点；无来源或失效来源跳转通过非抢焦说明横幅与面板提示条显式告知。
- **动效预算**：热态反馈 P95 ≤ 50 ms；常规展开 140～200 ms（默认 170 ms）；减少动态 ≤ 80 ms（默认 60 ms）。

## 3. 策略、免打扰、隐私脱敏与保留上限

- `notes_enabled == false` 时普通通知不入史、不弹横幅、不计未读。
- 跨区默认静默；本区普通横幅约 5 s，悬停/聚焦/读屏时暂停，连续最多展开 1 张，自动消失不删历史、零抢焦。
- 对接 UX-04 工作区 `dnd_pref`：`Dnd` 严格静默全部非紧急横幅（仅可信面 `Urgent` 放行），`Priority` 放行显式 `dnd_exceptions` 来源；结合时段、全屏与投屏免打扰，退出免打扰通过非抢焦摘要横幅与面板提示条告知汇总。
- **脱敏与禁存**：敏感正文及 4～8 位验证码在入库、日志和投影前脱敏；`no_store` 来源与含敏感验证码条目不落盘；`locked` / `screen_sharing` 投影前将正文替换为 `通知内容已隐藏`。
- **保留上限与原子落盘**：普通历史默认上限 200 条或 7 天（先到先清，支持更严配置），按 `docs/specs/shell/state-files.md` 先写 `.bak.json` 再 `.tmp -> rename` 原子写入 `notifications.json`（坏文件隔离至 `.corrupt.json`），持久化已清/淘汰水位，冷重启不重播已清条目。

## 4. ACS 任务摘要与动作回执（AC-03）

- 以 `(provider_id, task_id)` 命名空间归并任务，确保 `auto-get` 与 `auto-man` 局部 ID 相同亦不碰撞，并通过 `sync_tasks_to_island` 与 UX-03 `ActivityIslandState` 共享同一 `TaskActivityIdentity`。
- 乱序进度按 `event_seq` 单调防回退；旧 `service_instance_id` 重连按实例围栏拒收；终态（`Completed`/`Failed`/`Cancelled`）仅通知一次。
- 默认只读；仅在有效 `(principal, provider_id, service_instance_id, grant_rev, expires_epoch_s)` 授权内展示并执行 `pause`/`resume`/`retry`/`cancel`，破坏性动作须确认；回复丢失/超时转 `PendingRequery` 重查提供方状态，不盲重发。
- 关闭或清除通知中心永不调用提供方 `cancel`（`acs_cancel_invocations == 0`）。

## 5. 外部提醒消费（AC-04）

- 仅消费外部调度提供方（`012-clock`、`016-calendar`、`013-todo`）的触发回执，不在 Shell 内伪造本地定时器；未交付调度的提供方保持 `PendingProvider` 并如实拒收。
- 按 `(provider_id, object_id, trigger_epoch_s, object_rev)` 持久化去重，跨时区、休眠唤醒与冷重启后每条有效提醒恰到一次；对象删除或过期后零误报。
- 稍后/改期/完成意图携带原对象版本转发回调度方执行。
