---
plan_id: PLAN-137
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-media-focus-and-print-output
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-media-and-print]
touched_goals: [ACS-11]

affects:
  - host/desktop/src/acs_media_print.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-media-and-print.md
  - scripts/tests/verify_acs_media_print.py
  - docs/reviews/plan-137.md
  - docs/reports/plan-137.md
  - docs/roadmaps/autoos-capability-system.md
current_step: 5
total_steps: 5
---

# [PLAN-137] ACS-11 媒体焦点与文档打印输出（acs-media-focus-and-print-output）

## 变更摘要

落实 [ACS 路线 §4 ACS-11](../../roadmaps/autoos-capability-system.md#acs-07)（Music、Video 先试媒体焦点；Reader、编辑器另试平台打印队列，图片与文档预览先走库；分两项独立验收）：

1. **独立验收项 A：媒体焦点与会话控制（`acs.media-focus/1`，`MediaFocusService`）**：
   - 支持 `auto-music`、`auto-video` 等播放应用注册受管会话并按需抢占/释放音频焦点（`acquire_focus` / `release_focus`）；焦点切换时自动将原活跃会话置为 `paused_by_focus_loss`，避免多会话同时响应播放键；
   - 宿主媒体按键（`play`/`pause`/`play_pause`/`next`/`prev`/`stop`）仅作用于当前持焦点会话（背景会话零副作用），无活跃焦点时闭环返回 `no_active_focus`；跨主体禁止越权操作他人会话；
   - 仅当当前活跃输出设备拔出/移除（`headphones_unplugged` / `device_removed`）时自动安全暂停（`paused_for_device_change`）并保留精确播放进度（`position_ms`），无关设备移除不中断当前播放；设备恢复或切换目标设备（`device_restored` / `output_switched`）后按原焦点与原进度完整恢复。
2. **独立验收项 B：进程内库预览与平台打印队列（`acs.print-output/1`，`PrintOutputService`）**：
   - **图片与文档预览先走纯库（`render_document_preview`）**：进程内校验文档格式（`pdf`/`markdown`/`plain`/`png`）、页数、纸张与方向，零队列副作用；
   - **明确作业归属、严格假脱机状态机与未知结果禁自动二次打印**：所有打印作业绑定 `owner_principal`、CSPRNG `job_id` 与 `(owner_principal, idempotency_key)`；跨主体查询/取消/重试均以 `principal_mismatch` 拒绝；同 `idempotency_key` 须载荷一致方可幂等去重；一旦作业处于 `outcome_unknown`，重复提交同 `idempotency_key`、非显式重打或非终态状态回退一律闭环拒绝（`unknown_outcome_no_auto_reprint` / `invalid_request`），绝不自动二次打印；仅用户显式确认重打（`explicit_user_reprint == true` 且新 `idempotency_key`）可创建带 `replaces_job_id` 关联的新作业。
3. **安全存储、双轨 CLI 与独立验真**：
   - 两项服务各自拥有独立持久化状态与内核 `File::try_lock()`（`0o700`/`0o600`、Unix `(dev, ino)` TOCTOU、全祖先链防符号链接/`..`、双向全量不变量校验 + `.corrupt.bak`、资源上限与无内容审计日志）；
   - 在 `host/desktop/src/main.rs` 接入 `--acs-media-op`、`--acs-print-op` 与 `--acs-media-print-verify --track media|print|all`；
   - `scripts/tests/verify_acs_media_print.py` 拆分为 `--track media`（M-01..M-04）与 `--track print`（P-01..P-04）两项独立验收。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_media_print.rs`（`acs.media-focus/1` 与 `acs.print-output/1` 两套独立子系统、安全持久化、CLI 与双轨单测）。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_media_print;` 与 `--acs-media-op` / `--acs-print-op` / `--acs-media-print-verify`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-media-and-print.md` 与双轨独立验真脚本 `scripts/tests/verify_acs_media_print.py`（`--track media` M-01..M-04 + `--track print` P-01..P-04）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_media_print.py`（分别运行 `--track media` 与 `--track print`）及全部既有 ACS 回归门禁。
- [x] **T-05**: 独立只读 Review（Round-2 `pass`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
