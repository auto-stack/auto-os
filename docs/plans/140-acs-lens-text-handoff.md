---
plan_id: PLAN-140
status: executing              # drafting → executing → execution_done → reviewed → archived
feature_name: acs-lens-text-handoff
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

supersedes_spec_components: []
new_spec_components: [shell/acs-lens-handoff]
touched_goals: []

affects: [docs/specs/shell/acs-lens-handoff.md, docs/roadmaps/autoos-capability-system.md]
current_step: 1
total_steps: 5
---

# [PLAN-140] ACS-21B 跨应用文字交接（`acs.lens-handoff/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-21B 跨应用文字交接**（合同 `acs.lens-handoff/1`）：

1. 支持 `autoui_text`（AutoUI 应用表面，如 `auto-os-config`、`018-book-reader`、`shell-notifications`、`015-notes`）与 `autoscape_web`（`auto-scape` 网页选区）两类真实来源各自仅向 `auto-lens` 交付用户指定的当前选区快照，绝不读取上一窗口历史或全文。
2. 以宿主签发 128-bit CSPRNG 一次性交接令牌（`hoff-<32hex>`）并绑定来源表面、主体（`owner_principal`）、修订号（`surface_revision`）与 TTL，覆盖空选区、TTL 过期、时钟倒退、跨主体、错误接收方、主动撤权、切窗/来源销毁/文档修订刷新失效、无痕会话/敏感 URL/受保护密码字段拒绝等完整负例矩阵。
3. 已交付快照（`DeliveredSnapshot`）与原表面解耦并保持不可变（原页面刷新或关闭不影响已交付正文），同时在交接时复用 `ACS-21A`（`acs_lens::extract_lens_context_pure`）零索引写入结构化预览。
4. 明确与 Notes（`015-notes`）的无附件纯文字收存合同（`save_text_only_to_notes`）：`attachments_count == 0`、无定位器时诚实标记 `source_locator_available == false` 且 `source_locator == null`（绝不伪造回跳链接）、基于 `(owner_principal, request_id)` 幂等防重复（同 ID 不同载荷拒绝），重开核对正文、来源与 0 附件 0 重复。

## 目标

1. 两类真实来源（AutoUI 文字 + AutoScape 网页）各只交付指定选区，单次消费且防重放。
2. 完整负例全部闭环拒绝（空选区、过期、时钟倒退、跨主体、错接收方、撤权、切窗/销毁/修订变化、InPrivate/敏感 URL/密码框）。
3. 已交付快照在源刷新/销毁后内容与 SHA-256 不变；无附件纯文字收存至 Notes 诚实标注定位器可用性，重试幂等且重开可核对。
4. 全链路内核锁、TOCTOU/FIFO/符号链接防护、无内容审计与损坏态 `.corrupt.bak` 隔离。

## 架构方案

- **新增模块**：`host/desktop/src/acs_lens_handoff.rs`（合同 `acs.lens-handoff/1`，复用 `crate::acs_lens` 的 `extract_lens_context_pure` 与 `is_sensitive_url`）。
- **CLI 入口**：`host/desktop/src/main.rs` 挂载 `--acs-lens-handoff-op` 与 `--acs-lens-handoff-verify`。
- **验真脚本**：`scripts/tests/verify_acs_lens_handoff.py`（V-01..V-06）。

## 需求分析与背景调查

- 依据 `docs/design/14-autolens.md`、`docs/roadmaps/autoos-capability-system.md#acs-21` 及已归档的 `ACS-20A`（`auto-ui/PLAN-293`）、`ACS-21A`（`auto-os/PLAN-139`）。
- 明确平台与跨仓边界：本计划完成 AutoOS 宿主侧 `acs.lens-handoff/1` 跨应用文字交接策略、不可变快照、无附件 Notes 收存合同与 Spark Linux ARM64 多进程端到端验真；AutoUI/AutoScape/AutoLens/Notes 实窗前端快捷键与跨仓组合接入随对应产品仓与 Windows/Aunix 目标主机签收。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs_lens_handoff` 及全量 `acs` 单测全绿（0 warning）。
2. `python3 scripts/tests/verify_acs_lens_handoff.py --binary <ui-desktop> --case all` 6/6 PASS（0 overrun）。
3. 独立只读复审通过（`verdict: pass`，0 未解 P0/P1/P2）。
4. 规范、复审记录、结项报告与路线图 `ACS-21B` 同步归档推送 `origin/main`。

## 执行步骤

- [ ] Step 1：编写 `docs/specs/shell/acs-lens-handoff.md`。
- [ ] Step 2：实现 `host/desktop/src/acs_lens_handoff.rs` 并接入 `host/desktop/src/main.rs`。
- [ ] Step 3：编写 `scripts/tests/verify_acs_lens_handoff.py`（V-01..V-06）并运行构建、单测与 E2E。
- [ ] Step 4：提交并完成独立只读复审直至 `pass`。
- [ ] Step 5：落盘复审记录、报告、更新路线图、归档并推送 `origin/main`。
