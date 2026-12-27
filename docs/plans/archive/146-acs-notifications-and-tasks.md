---
plan_id: PLAN-146
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-notifications-and-tasks
author: [antigravity]
created_at: 2026-12-28
updated_at: 2026-12-28

supersedes_spec_components: []
new_spec_components: [shell/acs-notifications]
touched_goals: []

affects: [docs/specs/shell/acs-notifications.md, docs/roadmaps/autoos-capability-system.md]
current_step: 6
total_steps: 6
---

# [PLAN-146] ACS-07 任务摘要、通知中心与提醒调度宿主服务（`acs.notifications/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-07 任务、通知与提醒**宿主能力服务（合同 `acs.notifications/1`），为 [PLAN-121](../121-desktop-ux-05-notifications-acs.md) T-03/T-04 提供明确版本化的摘要合同、动作授权边界与提供方提醒调度交接（不修改并行的 `shell/notification_center.at` / `shell/shell.at`）。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs` 全绿（`60 passed; 0 failed`，`acs_notifications.rs` 0 warning）。
2. `python3 scripts/tests/verify_acs_notifications.py --binary <ui-desktop> --case all` 6/6 PASS，且全量 19 套 `ui-desktop` ACS E2E 回归 115/115 PASS（0 overrun）。
3. 独立只读复审通过（Round-2 `verdict: pass`，0 未解 P0/P1/P2，详见 [docs/reviews/plan-146.md](../reviews/plan-146.md)），规范、报告（[docs/reports/plan-146.md](../reports/plan-146.md)）与路线图 `ACS-07` 同步归档推送 `origin/main`。

## 执行步骤

- [x] Step 1：创建隔离 worktree `.wt/os-146` 并通过 `scripts/new-plan.sh` 分配 `PLAN-146`。
- [x] Step 2：编写 `docs/specs/shell/acs-notifications.md`、`host/desktop/src/acs_notifications.rs`、`main.rs` CLI 与 `scripts/tests/verify_acs_notifications.py`（commit `93767e3`）。
- [x] Step 3：构建并运行全量 Rust `acs` 单测与 `verify_acs_notifications.py`（V-01..V-06）。
- [x] Step 4：完成独立只读复审直至 Round-2 `pass`（commit `25f783e`，0 P0 / 0 P1 / 0 P2）。
- [x] Step 5：运行全量 19 套 `ui-desktop` ACS E2E 回归验证无任何回归（115/115 PASS，0 overrun）。
- [x] Step 6：落盘复审记录/报告、更新路线图 `ACS-07`、归档、推送 `origin/main` 并清理 worktree。
