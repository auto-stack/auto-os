---
plan_id: PLAN-147
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-install-entries
author: [antigravity]
created_at: 2026-12-28
updated_at: 2026-12-28

supersedes_spec_components: []
new_spec_components: [shell/acs-install]
touched_goals: []

affects: [docs/specs/shell/acs-install.md, docs/roadmaps/autoos-capability-system.md]
current_step: 6
total_steps: 6
---

# [PLAN-147] ACS-04 软件安装统一入口协调与 `auto.install/1` 跨入口对账（`acs.install/1`）

## 变更摘要

对齐 [AutoMan install-provider](../../../auto-man/docs/specs/software/install-provider.md) / [install-ui](../../../auto-man/docs/specs/software/install-ui.md)（`auto.install/1`）与 [Design 08](../design/08-software-installation.md)，在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-04 安装入口**宿主能力协调服务（合同 `acs.install/1`，透传并严检 `interface_version = "auto.install/1"`）。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs` 全绿（`63 passed; 0 failed`，`acs_install.rs` 0 warning）。
2. `python3 scripts/tests/verify_acs_install.py --binary <ui-desktop> --case all` 6/6 PASS，且全量 20 套 `ui-desktop` ACS E2E 回归 121/121 PASS（0 overrun）。
3. 独立只读复审通过（Round-2 `verdict: pass`，0 未解 P0/P1/P2，详见 [docs/reviews/plan-147.md](../reviews/plan-147.md)），规范、报告（[docs/reports/plan-147.md](../reports/plan-147.md)）与路线图 `ACS-04` 同步归档推送 `origin/main`。

## 执行步骤

- [x] Step 1：创建隔离 worktree `.wt/os-147` 并通过 `scripts/new-plan.sh` 分配 `PLAN-147`。
- [x] Step 2：编写 `docs/specs/shell/acs-install.md`、`host/desktop/src/acs_install.rs`、`main.rs` CLI 与 `scripts/tests/verify_acs_install.py`（commit `7b74669`）。
- [x] Step 3：构建并运行全量 Rust `acs` 单测与 `verify_acs_install.py`（V-01..V-06）。
- [x] Step 4：完成独立只读复审直至 Round-2 `pass`（commit `88bf74e`，0 P0 / 0 P1 / 0 P2）。
- [x] Step 5：运行全量 20 套 `ui-desktop` ACS E2E 回归验证无任何回归（121/121 PASS，0 overrun）。
- [x] Step 6：落盘复审记录/报告、更新路线图 `ACS-04`、归档、推送 `origin/main` 并清理 worktree。
