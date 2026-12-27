# PLAN-146 独立复审记录（ACS-07 任务、通知与提醒宿主服务）

- **计划编号**：`PLAN-146`（`ACS-07`）
- **合同**：`acs.notifications/1`
- **复审轮次**：2 轮（Round-1 `93767e3` → `needs_fix`；Round-2 `25f783e` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `verify_acs_notifications.py` + 8 组 `/tmp` 实机对抗探测

## Round-1 发现与闭环（`93767e3` → `25f783e`）

| 级别 | 编号 | 问题摘要 | 修复提交与验证 |
|---|---|---|---|
| P0 | #1 | `event_id`、`cleared_watermark_ids` 与 `prune_retention` 全局共享导致跨主体命名碰撞与跨主体淘汰擦除 | `25f783e`：按 `principal\|event_id` 复合隔离、FIFO 有界 `VecDeque` 水位与严格按主体淘汰（`R2-1 PASS`） |
| P0 | #2 | 任务终态通知 `event_id` 跨主体碰撞且 >45 字符 `task_id` 触发 `corrupt_state` | `25f783e`：按主体隔离并用确定性 FNV-1a 64-bit 十六进制后缀约束 `<= 64` 字符，按实际留存返回 `terminal_notification_emitted`（`R2-2 PASS`） |
| P0 | #3 | `clear`/`undo`/`set-panel`/`snooze`/`evaluate-due` 与 `publish` `source_kind` 缺少角色与所有权校验 | `25f783e`：限制面板/清除/撤销仅归 `desktop-host`/`shell-notifications`，严格防冒充 `System`/`TaskProvider`/`ReminderProvider`，提供方仅可评估自身提醒（`R2-3 PASS`） |
| P1 | #4 | `schedule_reminder` 覆盖已删/已改期/已触发提醒，旧版重放可复活已删提醒 | `25f783e`：已删返 `ReminderDeleted`，旧/同版本返 `VersionRegression`，保留单调 `trigger_seq` 与 `fire_count`（`R2-4 PASS`） |
| P1 | #5 | 跨进程同毫秒 `undo-clear` `batch_id` 冲突、字典序淘汰与满额撤销误删水位 | `25f783e`：持久化单调 `next_undo_seq`，按 `(created_at_ms, batch_id)` 淘汰最旧批次，仅在实际恢复时移除水位（`R2-5 PASS`） |
| P1 | #6 | `validate_state` 漏检 `fired_receipts`、水位格式、`undo_batches` 不变量、重复 `event_seq` 与 `dnd_workspaces` 上限 | `25f783e`：补全全部元素级校验与上限；6 类篡改全量隔离至唯一 `.corrupt.bak.*`（`R2-6 PASS`） |
| P1 | #7 | `no_persist: true` 仍写锁/状态/审计文件落盘 | `25f783e`：严格只读零触盘路径，新目录零文件、既有状态逐字节不变（`R2-7 PASS`） |
| P2 | #8 | 终态任务可通过更高 `update_seq` 回退至 `Running`/`Queued` | `25f783e`：终态不可逆，任何偏离终态的上报返 `ignored_stale: true`（`R2-2 PASS`） |
| P2 | #9 | `protection_mode`/`panel_open`/`provider_cancel_calls` 全局共享存在跨主体干扰 | `25f783e`：按主体收口至 `principals: BTreeMap<String, PrincipalState>`（`R2-8 PASS`） |
| P2 | #10 | 立即被保留策略淘汰的通知仍返回 `persisted: true` | `25f783e`：按淘汰后实际留存计算 `persisted`（`R2-8 PASS`） |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`60 passed; 0 failed`（`acs_notifications.rs` 0 warning）。
  - `python3 scripts/tests/verify_acs_notifications.py --binary <ui-desktop> --case all`：`6/6 PASS`（V-01..V-06）。
  - 独立对抗探测 `R2-1..R2-8` 8/8 全过。
