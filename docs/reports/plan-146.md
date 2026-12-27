# PLAN-146 结项报告：ACS-07 任务、通知与提醒宿主服务（`acs.notifications/1`）

- **状态**：已归档（AutoOS 宿主能力服务完成并验收通过，解阻 `PLAN-121` T-03/T-04）
- **路线项**：`ACS-07`（`docs/roadmaps/autoos-capability-system.md#acs-07`）
- **实现提交**：`93767e3`（初版实现）+ `25f783e`（Round-1 全部 10 项 P0/P1/P2 修复，Round-2 `pass`）
- **平台边界**：Spark Linux ARM64 已对编译后 `ui-desktop` 多进程与全量 19 套 ACS E2E 回归实测验收；`shell/notification_center.at` / `shell/shell.at` 的桌面视觉交互（`PLAN-121` T-01/T-02/T-05）、自有会话真实锁屏（`PLAN-122`）与 Windows x64 共享窗（`PLAN-124`）保持对应桌面 UX 计划边界。

## 交付清单

1. **宿主任务、通知与提醒服务**：[host/desktop/src/acs_notifications.rs](../../host/desktop/src/acs_notifications.rs)
   - **通知管线与按主体隔离**：`principal|event_id` 命名空间与 FIFO 有界水位隔离、严格角色与来源防冒充（`System`/`TaskProvider`/`ReminderProvider`/`app_id`）、面板打开不改未读、`9+` 角标、筛选清除 + 单调 `next_undo_seq` 撤销（保留新到消息、拒时钟倒退）、严格零触盘 `no_persist`、按主体保留条数/时长上限与重启零重播。
   - **保护态与免打扰**：按主体隔离的锁屏、屏幕共享、全屏与全局/分区免打扰，非必处理横幅抑制、恒零抢焦、锁屏与共享正文脱敏（`[Redacted]`）及零正文内容审计。
   - **任务中心摘要（`principal|provider|task_id`）**：隔离 `auto-get`/`auto-man` 同局部 ID 任务、单调 `update_seq` 拒乱序、不可逆终态每主体最多一条有界 `<= 64` 字符终态通知、回跳原任务定位、只读摘要绝不升级为控制权（取消须显式提供方授权，清通知绝不触发取消）。
   - **提供方提醒调度（Clock / Calendar / Todo）**：仅允许三类提供方注册提醒（严禁 Shell 本地定时器）、禁止旧版复活已删/已改期提醒、UTC 跨时区归一化与睡眠唤醒恰触发一次、授权稍后提醒、版本递增改期作废旧触发点、删除零误报。
2. **CLI 入口、规范与验真脚本**：[host/desktop/src/main.rs](../../host/desktop/src/main.rs)（`--acs-notifications-op` / `--acs-notifications-verify`）、[docs/specs/shell/acs-notifications.md](../specs/shell/acs-notifications.md)、[scripts/tests/verify_acs_notifications.py](../../scripts/tests/verify_acs_notifications.py)（V-01..V-06）、[docs/reviews/plan-146.md](../reviews/plan-146.md)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `60 passed; 0 failed`（0 warning） |
| ACS-07 E2E 验真 | `python3 scripts/tests/verify_acs_notifications.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| 独立复审 Round-2 | 独立只读子代理审计 + 8 组对抗探测（`R2-1..R2-8`） | **`pass`**（0 P0 / 0 P1 / 0 P2） |
| 全量 `ui-desktop` ACS 回归 | 全部 19 套 `ui-desktop` `scripts/tests/verify_acs_*.py` | **19/19 套件全过（115/115 用例 PASS，0 overrun）** |
