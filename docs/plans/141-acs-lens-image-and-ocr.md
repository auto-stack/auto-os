---
plan_id: PLAN-141
status: executing              # drafting → executing → execution_done → reviewed → archived
feature_name: acs-lens-image-and-ocr
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

supersedes_spec_components: []
new_spec_components: [shell/acs-lens-image]
touched_goals: []

affects: [docs/specs/shell/acs-lens-image.md, docs/roadmaps/autoos-capability-system.md, docs/plans/DEBTS.md]
current_step: 1
total_steps: 5
---

# [PLAN-141] ACS-21C 图像与识别（`acs.lens-image/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-21C 图像与识别**（合同 `acs.lens-image/1`）：

1. **复用 `ACS-13`（`crate::acs_screenshot`）一次性确认截图授权**与**用户显式打开本地 `PNG`/`WebP` 原图**两条真实图像入口；验证区域尺寸、双屏混合 DPI（如 `100%`/`150%`）、负坐标与不可逆遮盖（`EditOp::Redact`）像素一致性；拒绝或取消抓屏立即停止，零落盘、零签发、零会话。
2. **可选离线 OCR 挂接**：缺省 `live_ocr: false` 时诚实返回 `ocr_unavailable`，绝不把 `acs.lens/1` 摘要冒充 OCR 文本，且原图仍可完整查看与收存；挂接离线 OCR 时强制 `offline_only == true` 且拒绝任何远端上传端点（`remote_upload_forbidden`），要求记录语言与准确率样本引用，输出与图像 `(width, height, dpr_pct)` 对齐且避开已遮盖像素的识别框；严格分离原始识别文本（`original_ocr_text`）、用户校对修改（`edited_text`）与批注（`annotations`），默认复制永远返回原始识别文本。
3. **Notes 图像与嵌套回执对账（对齐 `DEBTS.md#acs-lens-notes`）**：采用 Notes `4e3d47e` 嵌套回执结构（`receipt.note` + `receipt.attachment`）与先暂存后提交语义，支持空批注、暂存超时回滚清理（零半成品）与同 `(owner_principal, request_id)` 幂等重放（异载荷拒绝）；重开核对 1 条有效记录且磁盘附件字节 SHA-256 完整一致。

## 目标

1. 真实复用 `crate::acs_screenshot::ScreenshotService` 验证混合 DPI、区域裁剪与不可逆遮盖；拒权/取消零落盘零签发；本地 `PNG`/`WebP` 严格校头，拒绝 SVG 冒充像素原图。
2. 无 OCR 时原图完全可用/可收存且不伪造 OCR 文本；附加离线 OCR 强制拒绝远端上传，识别框与图像及遮盖一致，原识别/校对/批注分离且默认复制原文。
3. Notes 嵌套回执与分步附件提交支持空批注、超时清理与 `request_id` 幂等重放，重开验证磁盘附件 SHA-256。
4. 全链路安全加固（内核锁、TOCTOU/FIFO/符号链接/裸 `/` 防护、`0o700`/`0o600` 权限、双向状态不变量校验、无内容审计与 `.corrupt.bak` 隔离）。

## 架构方案

- **新增模块**：`host/desktop/src/acs_lens_image.rs`（合同 `acs.lens-image/1`，直接复用 `crate::acs_screenshot` 与 `crate::acs_clipboard::validate_png_bytes`）。
- **CLI 入口**：`host/desktop/src/main.rs` 挂载 `--acs-lens-image-op` 与 `--acs-lens-image-verify`。
- **验真脚本**：`scripts/tests/verify_acs_lens_image.py`（V-01..V-06）。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs` 全绿（0 warning in `acs_lens_image.rs`）。
2. `python3 scripts/tests/verify_acs_lens_image.py --binary <ui-desktop> --case all` 6/6 PASS，且既有全量 ACS 回归通过。
3. 独立只读复审通过（`verdict: pass`，0 未解 P0/P1/P2）。
4. 规范、复审记录、报告、路线图 `ACS-21C` 与 `DEBTS.md#acs-lens-notes`（诚实记录 Spark 宿主合同验真与真实 AutoScape/Notes 组合 pin 边界）同步归档推送 `origin/main`。

## 执行步骤

- [ ] Step 1：编写 `docs/specs/shell/acs-lens-image.md`。
- [ ] Step 2：实现 `host/desktop/src/acs_lens_image.rs` 并挂载至 `host/desktop/src/main.rs`。
- [ ] Step 3：编写 `scripts/tests/verify_acs_lens_image.py`（V-01..V-06）并运行构建、单测、E2E 与全量 ACS 回归。
- [ ] Step 4：提交并完成独立只读复审直至 `pass`。
- [ ] Step 5：落盘复审记录、报告、更新路线图与 DEBTS、归档并推送 `origin/main`。
