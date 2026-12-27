---
plan_id: PLAN-143
status: archived               # drafting → executing → execution_done → reviewed → archived
feature_name: acs-standalone-autolens
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

supersedes_spec_components: []
new_spec_components: [shell/acs-lens-app]
touched_goals: []

affects: [docs/specs/shell/acs-lens-app.md, docs/roadmaps/autoos-capability-system.md]
current_step: 6
total_steps: 6
---

# [PLAN-143] ACS-22 独立 AutoLens 宿主编排、Launcher 注册与生命周期（`acs.lens-app/1`）

## 变更摘要

在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-22 独立 AutoLens**（合同 `acs.lens-app/1`），完整串联已归档的 **ACS-21A（`acs.lens/1`）**、**ACS-21B（`acs.lens-handoff/1`）**、**ACS-21C（`acs.lens-image/1`）**、**ACS-13（`acs.screenshot/1`）** 与 **ACS-12（`acs.clipboard/1`）**：

1. **Launcher 独立注册与零浏览器依赖启动**：提供 `acs.lens-app/1` 能力/Launcher 注册描述（`app_id = "auto-lens"`、`requires_autoscape = false`、`global_capture_history = false`），在明确 `autoscape_running = false`（AutoScape 完全关闭）的情况下独立拉起工作区会话。
2. **三大入口统一编排（Design 14 §1）**：
   - `select_text`：真实复用 `ACS-21B`（`LensHandoffService`）与 `ACS-21A`（`extract_lens_context_pure`）从 AutoUI 表面交接选区；
   - `capture_region`：真实复用 `ACS-21C`（`LensImageService` → `ACS-13` `ScreenshotService`）执行双屏混合 DPI 裁剪、不可逆遮盖与可选离线 OCR；
   - `open_image`：真实复用 `ACS-21C` 打开并校头本地 `PNG`/`WebP` 原图。
3. **预览、校对、标注、撤销、复制、另存与 Notes 收存**：
   - 原文/原始 OCR、结构摘要、用户校对稿与批注严格分离；支持可撤销编辑栈（`undo_workspace`，与 `LensImageService` 同步且绝不改写原文或已提交 Notes）；
   - 复制真实接入 `ACS-12`（`ClipboardService`），默认永远复制原文；
   - 另存原子写出 `0o600` 文件（取消另存 0 文件落盘）；
   - 收存 Notes 分别委托 `ACS-21B`（纯文字 0 附件）与 `ACS-21C`（嵌套图像回执与磁盘附件 SHA-256），同 `request_id` 重试幂等零重复，重开核对完整。
4. **退出清理与升级回滚生命周期**：
   - 替换工作项与关闭会话立即释放未保存草稿、临时图像与上游 `handoff-svc`/`image-svc` 临时记录（首版不保留全局采集历史），同时完整保留已提交 Notes 记录；
   - 支持严格 SemVer 升级（`1.0.0 -> 1.1.0`）、不兼容清单/失败升级闭环拒绝与无损回滚（`1.1.0 -> 1.0.0`），升级与回滚后已存 Notes 与用户偏好完好且可继续独立启动与采集。

## 目标

1. Launcher 可在 AutoScape 关闭时独立启动 `auto-lens`，走通选字、框选、开图、预览、校对、标注、撤销、复制、另存与收存全链路。
2. Notes 重开可核对文字与图像两类记录的来源、正文与附件 SHA-256，同 `request_id` 重试零重复。
3. 关闭窗口彻底清理未保存草稿与临时文件（零全局历史残留）；升级与回滚原子安全且保留既有数据。
4. 全链路安全加固并通过独立只读复审与全量 17 套 `ui-desktop` ACS E2E 回归（0 overrun）。

## 架构方案

- **新增模块**：`host/desktop/src/acs_lens_app.rs`（合同 `acs.lens-app/1`），组合调用 `crate::acs_lens_handoff::LensHandoffService`、`crate::acs_lens_image::LensImageService` 与 `crate::acs_clipboard::ClipboardService`。
- **上游同步与清理扩展**：`acs_lens_image.rs` 新增 `set_ocr_edit(..., Option<String>)`、`remove_annotation`、`release_session`；`acs_lens_handoff.rs` 新增 `release_ephemeral_snapshot`。
- **CLI 入口**：`host/desktop/src/main.rs` 挂载 `--acs-lens-app-op` 与 `--acs-lens-app-verify`。
- **验真脚本**：`scripts/tests/verify_acs_lens_app.py`（V-01..V-06）。
- **边界声明**：本计划完成 AutoOS 宿主侧 `acs.lens-app/1` 独立编排、Launcher 注册契约与 Spark Linux ARM64 端到端验收；独立 `auto-lens` 产品仓 GUI 窗口渲染、真实第三方离线 OCR 模型精度样与 Windows/Aunix 实机窗口交互保持产品仓与目标主机签收边界。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs` 全绿（`54 passed; 0 failed`，`acs_lens*.rs` 0 warning）。
2. `python3 scripts/tests/verify_acs_lens_app.py --binary <ui-desktop> --case all` 6/6 PASS，且全量 17 套 `ui-desktop` ACS E2E 回归 103/103 PASS（0 overrun）。
3. 独立只读复审通过（Round-2 `verdict: pass`，0 未解 P0/P1/P2，详见 [docs/reviews/plan-143.md](../reviews/plan-143.md)）。
4. 规范、复审记录、报告（[docs/reports/plan-143.md](../reports/plan-143.md)）与路线图 `ACS-22` 同步归档推送 `origin/main`。

## 执行步骤

- [x] Step 1：创建隔离 worktree 并通过 `scripts/new-plan.sh` 分配 `PLAN-143`。
- [x] Step 2：编写 `docs/specs/shell/acs-lens-app.md`、`host/desktop/src/acs_lens_app.rs`、`main.rs` CLI 与 `scripts/tests/verify_acs_lens_app.py`（commit `26854cd`）。
- [x] Step 3：构建并运行全量 Rust `acs` 单测与 `verify_acs_lens_app.py`（V-01..V-06）。
- [x] Step 4：提交并完成独立只读复审直至 Round-2 `pass`（commit `c94a631`，0 P0 / 0 P1 / 0 P2）。
- [x] Step 5：运行全量 17 套 `ui-desktop` ACS E2E 回归验证无任何回归（103/103 PASS，0 overrun）。
- [x] Step 6：落盘复审记录/报告、更新路线图 `ACS-22`、归档、推送 `origin/main` 并清理 worktree。
