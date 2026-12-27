---
plan_id: PLAN-141
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-lens-image-and-ocr
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

supersedes_spec_components: []
new_spec_components: [shell/acs-lens-image]
touched_goals: []

affects: [docs/specs/shell/acs-lens-image.md, docs/roadmaps/autoos-capability-system.md, docs/plans/DEBTS.md]
current_step: 5
total_steps: 5
---

# [PLAN-141] ACS-21C 图像与识别（`acs.lens-image/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-21C 图像与识别**（合同 `acs.lens-image/1`）：直接复用 `ACS-13`（`crate::acs_screenshot`）一次性确认截图授权（双屏混合 DPI、负坐标、全矩形不可逆遮盖像素校验、拒权/取消零文件零锁），支持用户本地打开严格校验的 `PNG`/`WebP` 原图（拒 SVG 冒充），实现缺省 `live_ocr=false` 保图可用与强制纯离线 OCR（拒 `remote_upload_forbidden`、框坐标与遮盖区对齐、原文/校对/批注分离且默认复制原文），并按 Notes `4e3d47e` 嵌套回执与先暂存后提交契约对账图像附件与幂等重开校验。

## 验收结果

- Rust 单测：`cargo test -p os-desktop --offline -- acs` — `51 passed; 0 failed`（0 warning in `acs_lens_image.rs`）。
- E2E 验真：`python3 scripts/tests/verify_acs_lens_image.py --binary <ui-desktop> --case all` — `6/6 PASS`（V-01..V-06）。
- 独立复审：Round-1 `6c92db7` (`needs_fix`, 1 P0 + 4 P1 + 3 P2) → Round-2 `47cd97c` (**`pass`**, 0 P0 / 0 P1 / 0 P2)，详见 [docs/reviews/plan-141.md](../reviews/plan-141.md) 与 [docs/reports/plan-141.md](../reports/plan-141.md)。

## 执行步骤

- [x] Step 1：编写 `docs/specs/shell/acs-lens-image.md`。 [✅ 已完成]
- [x] Step 2：实现 `host/desktop/src/acs_lens_image.rs` 并挂载至 `host/desktop/src/main.rs`。 [✅ 已完成 · `6c92db7`]
- [x] Step 3：编写 `scripts/tests/verify_acs_lens_image.py`（V-01..V-06）并运行构建、单测与 E2E。 [✅ 已完成 · `6/6 PASS`]
- [x] Step 4：提交并完成独立只读复审，修复全部 1 P0 + 4 P1 + 3 P2 并通过 Round-2 `pass`。 [✅ 已完成 · `47cd97c`]
- [x] Step 5：运行全量 ACS 回归、落盘复审记录/报告、更新路线图与 `DEBTS.md#acs-lens-notes`、归档并推送 `origin/main`。 [✅ 已完成]
