---
plan_id: PLAN-146
status: executing              # drafting → executing → execution_done → reviewed → archived
feature_name: acs-notifications-and-tasks
author: [antigravity]
created_at: 2026-12-28
updated_at: 2026-12-28

supersedes_spec_components: []
new_spec_components: [shell/acs-notifications]
touched_goals: []

affects: [docs/specs/shell/acs-notifications.md, docs/roadmaps/autoos-capability-system.md]
current_step: 2
total_steps: 6
---

# [PLAN-146] ACS-07 任务摘要、通知中心与提醒调度宿主服务（`acs.notifications/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-07 任务、通知与提醒**宿主能力服务（合同 `acs.notifications/1`），为 [PLAN-121](121-desktop-ux-05-notifications-acs.md) T-03/T-04 提供明确版本化的摘要合同、动作授权边界与提供方提醒调度交接（不修改并行的 `shell/notification_center.at` / `shell/shell.at`）：

1. **通知管线、防冒充、未读水位与撤销**：宿主强制校验调用方与系统身份（禁止应用冒充系统通知）、面板打开不改未读、`9+` 未读角标、筛选清除 + 撤销（不误删期间新到消息）、重启绝不重播已清通知、`no_persist` 来源零落盘、条数/时间保留上限。
2. **保护态与免打扰**：锁屏、屏幕共享、全屏与分区免打扰下非必处理横幅自动抑制、恒零抢焦（`steals_focus = false`），锁屏与共享态正文脱敏且零敏感泄露至审计。
3. **任务中心摘要（`provider + task_id` 复合键）**：隔离 `auto-get` 与 `auto-man` 同局部 ID 任务；单调 `update_seq` 拒乱序回退；终态仅提醒一次；支持原任务回跳定位；只读摘要绝不升级为控制权（取消须显式提供方授权，清通知/清历史绝不调用提供方取消）。
4. **提供方提醒调度（Clock / Calendar / Todo）**：仅接受三类提供方注册提醒（严禁 Shell 本地定时器冒充）；跨时区 UTC 归一化与睡眠唤醒补偿确保每条有效提醒恰触发一次；支持稍后提醒、改期（版本单调递增失效旧触发点）与删除零误报。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs` 全绿（`acs_notifications.rs` 0 warning）。
2. `python3 scripts/tests/verify_acs_notifications.py --binary <ui-desktop> --case all` 6/6 PASS，且全量 19 套 `ui-desktop` ACS E2E 回归 0 overrun 全过。
3. 独立只读复审通过（`verdict: pass`，0 未解 P0/P1/P2），规范、复审记录、报告与路线图 `ACS-07` 同步归档推送 `origin/main`。

## 执行步骤

- [x] Step 1：创建隔离 worktree `.wt/os-146` 并通过 `scripts/new-plan.sh` 分配 `PLAN-146`。
- [ ] Step 2：编写 `docs/specs/shell/acs-notifications.md`、`host/desktop/src/acs_notifications.rs`、`main.rs` CLI 与 `scripts/tests/verify_acs_notifications.py`。
- [ ] Step 3：构建并运行全量 Rust `acs` 单测与 `verify_acs_notifications.py`（V-01..V-06）。
- [ ] Step 4：提交并完成独立只读复审直至 `pass`（0 P0/P1/P2）。
- [ ] Step 5：运行全量 19 套 `ui-desktop` ACS E2E 回归验证无任何回归。
- [ ] Step 6：落盘复审记录/报告、更新路线图 `ACS-07`、归档、推送 `origin/main` 并清理 worktree。
