---
plan_id: PLAN-140
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-lens-text-handoff
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

supersedes_spec_components: []
new_spec_components: [shell/acs-lens-handoff]
touched_goals: []

affects: [docs/specs/shell/acs-lens-handoff.md, docs/roadmaps/autoos-capability-system.md]
current_step: 5
total_steps: 5
---

# [PLAN-140] ACS-21B 跨应用文字交接（`acs.lens-handoff/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-21B 跨应用文字交接**（合同 `acs.lens-handoff/1`）：支持 `autoui_text` 与 `autoscape_web` 两类真实来源一次性交付指定选区至 `auto-lens`（禁止读取上一窗口历史）、完整负例矩阵与焦点双向双射、已交付快照跨源刷新不可变性、复用 `acs.lens/1` 离线无索引预览（无伪造 URI），以及无附件纯文字收存 Notes（诚实 `source_locator_available=false`、`request_id` 幂等防重与重开核对）。

## 验收结果

- Rust 单测：`cargo test -p os-desktop --offline -- acs` — `47 passed; 0 failed`（0 warning in `acs_lens_handoff.rs`）。
- E2E 验真：`python3 scripts/tests/verify_acs_lens_handoff.py --binary <ui-desktop> --case all` — `6/6 PASS`（V-01..V-06）。
- 独立复审：Round-1 `effbad1` (`needs_fix`, 2 P0 + 3 P1 + 2 P2) → Round-2 `06802f8` (**`pass`**, 0 P0 / 0 P1 / 0 P2)，详见 [docs/reviews/plan-140.md](../reviews/plan-140.md) 与 [docs/reports/plan-140.md](../reports/plan-140.md)。

## 执行步骤

- [x] Step 1：编写 `docs/specs/shell/acs-lens-handoff.md`。 [✅ 已完成]
- [x] Step 2：实现 `host/desktop/src/acs_lens_handoff.rs` 并接入 `host/desktop/src/main.rs`。 [✅ 已完成 · `effbad1`]
- [x] Step 3：编写 `scripts/tests/verify_acs_lens_handoff.py`（V-01..V-06）并运行构建、单测与 E2E。 [✅ 已完成 · `6/6 PASS`]
- [x] Step 4：提交并完成独立只读复审，修复全部 2 P0 + 3 P1 + 2 P2 并通过 Round-2 `pass`。 [✅ 已完成 · `06802f8`]
- [x] Step 5：落盘复审记录、报告、更新路线图、归档并推送 `origin/main`。 [✅ 已完成]
