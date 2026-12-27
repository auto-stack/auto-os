---
plan_id: PLAN-145
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-composite-text-surface
author: [antigravity]
created_at: 2026-12-28
updated_at: 2026-12-28

supersedes_spec_components: []
new_spec_components: [shell/acs-text-surface]
touched_goals: []

affects: [docs/specs/shell/acs-text-surface.md, docs/roadmaps/autoos-capability-system.md]
current_step: 6
total_steps: 6
---

# [PLAN-145] ACS-20B 共享桌面复合表面、跨节点选区与专用引擎组合验收（`acs.text-surface/1`）

## 变更摘要

承接已在 `auto-ui` 框架侧归档的 [PLAN-297](../../../auto-ui/docs/plans/archive/297-cross-block-and-pickup-text-selection.md)（Windows AMD64 8/8 通过）与 [PLAN-293](../../../auto-ui/docs/plans/archive/293-default-display-text-selection.md)（ACS-20A），在 AutoOS 桌面宿主（`host/desktop`）与 Spark Linux ARM64 平台完成 **ACS-20B 复合表面与范围**（合同 `acs.text-surface/1`）：

1. **Spark Linux ARM64 框架侧实测对账**：在隔离工作树直接运行 `auto-ui` `PLAN-297` 原生测试套件（`ui::iced::text_surface::tests::` `10/10`、`plan297_cross_block_and_pickup` `5/5`，`--features ace-bridge --test-threads=1`），并如实登记 `plan297_web_checked_parity` 依赖未安装的 Node.js（已于 Windows AMD64 `auto-ui/PLAN-297` 通过）。
2. **共享桌面复合表面宿主服务（`acs.text-surface/1`）**：在 `host/desktop/src/acs_text_surface.rs` 直接复用 `auto_ui_runtime::ui::iced::text_surface` 纯算法引擎与 `crate::acs_clipboard::ClipboardService`（`ACS-12`），落地跨节点阅读顺序、全选区有序 `content_rev` 校验、交互表面零误触取字模式、专用引擎/焦点/IME/受限字段/虚拟化/单活动窗口隔离与无内容审计。
3. **检查矩阵验真与 CLI**：`host/desktop/src/main.rs` 挂载 `--acs-text-surface-op` 与 `--acs-text-surface-verify`，`scripts/tests/verify_acs_text_surface.py`（V-01..V-06）逐类签收全部复合表面矩阵。

## 验收标准

1. Spark Linux ARM64 上 `auto-ui` `PLAN-297` 原生测试全绿（`text_surface` 10/10、`plan297_cross_block_and_pickup` 5/5；`plan297_web_checked_parity` 依赖 `node` 缺失诚实标注）。
2. `cargo test -p os-desktop --offline -- acs` 全绿（`57 passed; 0 failed`，`acs_text_surface.rs` 0 warning）。
3. `python3 scripts/tests/verify_acs_text_surface.py --binary <ui-desktop> --case all` 6/6 PASS，且全量 18 套 `ui-desktop` ACS E2E 回归 109/109 PASS（0 overrun）。
4. 独立只读复审通过（Round-2 `verdict: pass`，0 未解 P0/P1/P2，详见 [docs/reviews/plan-145.md](../reviews/plan-145.md)），规范、报告（[docs/reports/plan-145.md](../reports/plan-145.md)）与路线图 `ACS-20B` 同步归档推送 `origin/main`。

## 执行步骤

- [x] Step 1：创建隔离 worktree，通过 `scripts/new-plan.sh` 取号（合入前随 `origin/main` 顺延至 `PLAN-145`）并运行 `auto-ui` `PLAN-297` 原生测试。
- [x] Step 2：编写 `docs/specs/shell/acs-text-surface.md`、`host/desktop/src/acs_text_surface.rs`、`main.rs` CLI 与 `scripts/tests/verify_acs_text_surface.py`。
- [x] Step 3：构建并运行全量 Rust `acs` 单测与 `verify_acs_text_surface.py`（V-01..V-06）。
- [x] Step 4：完成独立只读复审直至 Round-2 `pass`（0 P0 / 0 P1 / 0 P2）。
- [x] Step 5：运行全量 18 套 `ui-desktop` ACS E2E 回归验证无任何回归（109/109 PASS，0 overrun）。
- [x] Step 6：落盘复审记录/报告、更新路线图 `ACS-20B`、归档、推送 `origin/main` 并清理 worktree。
