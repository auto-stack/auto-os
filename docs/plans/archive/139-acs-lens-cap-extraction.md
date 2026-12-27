---
plan_id: PLAN-139
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-lens-cap-extraction
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-lens-cap]
touched_goals: []

affects: [docs/specs/shell/acs-lens-cap.md, docs/roadmaps/autoos-capability-system.md]
current_step: 5
total_steps: 5
---

# [PLAN-139] ACS-21A 抽取 Lens Cap（`acs.lens/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-21A 抽取 Lens Cap**（合同 `acs.lens/1`）：

1. 提供纯离线、无 UI、无索引写入的结构化提取核心 `acs_lens::extract_lens_context` / `extract_lens_context_pure`，与 `auto-scape/src/autolens.rs`（PLAN-044 / PLAN-048）保持逐项可核对的输出语义（标题、Markdown 链接、围栏代码块、中英双语高频关键词 Top-10、240 字符摘要、真实 SHA-256 `source_hash`、`live_ocr: false` 诚实能力报告），支持浏览器右键菜单、MCP 桥、独立 AutoLens 与 Reader 共用同一实现。
2. 明确将旧 SVG 区域输出归类为派生卡片（`artifact_kind: "derived_svg_card"`，`is_raw_pixel_screenshot: false`），并在任何写盘/建目录之前先执行隐私与敏感 URL 拦截（彻底堵住 AutoScape `8020c14` 先写 SVG 再判隐私的缺陷）。
3. 固化 AutoOS 能力发现与最小权限调用方白名单（`acs.lens/1`），提供无内容审计日志（非法 caller 脱敏为 `<invalid_caller>`）、内核锁与防符号链接/防 TOCTOU/防 FIFO 文件读写；通过 `--acs-lens-op` / `--acs-lens-verify` 与 `scripts/tests/verify_acs_lens.py`（V-01..V-06）在 Spark Linux ARM64 上独立验收通过。

## 验收结果

- Rust 单测：`cargo test -p os-desktop --offline -- acs` — `43 passed; 0 failed`（0 warning in `acs_lens.rs`）。
- E2E 验真：`python3 scripts/tests/verify_acs_lens.py --binary <ui-desktop> --case all` — `6/6 PASS`（V-01..V-06）。
- 独立复审：Round-1 `155ded5` (`needs_fix`, 5 P1 + 4 P2) → Round-2 `41fcece` (**`pass`**, 0 P0 / 0 P1 / 0 P2)，详见 [docs/reviews/plan-139.md](../reviews/plan-139.md) 与 [docs/reports/plan-139.md](../reports/plan-139.md)。

## 执行步骤

- [x] Step 1：编写 `docs/specs/shell/acs-lens-cap.md` 规范。 [✅ 已完成]
- [x] Step 2：实现 `host/desktop/src/acs_lens.rs` 并在 `host/desktop/src/main.rs` 挂载 `--acs-lens-op` 与 `--acs-lens-verify`。 [✅ 已完成 · `155ded5`]
- [x] Step 3：编写 `scripts/tests/verify_acs_lens.py`（V-01..V-06）并执行构建、单测与 E2E。 [✅ 已完成 · `6/6 PASS`]
- [x] Step 4：提交并完成独立只读复审，修复全部 5 P1 + 4 P2 并通过 Round-2 `pass`。 [✅ 已完成 · `41fcece`]
- [x] Step 5：落盘复审记录、结项报告、更新路线图、归档计划并推送 `origin/main`。 [✅ 已完成]
