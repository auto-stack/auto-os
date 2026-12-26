---
plan_id: PLAN-135
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-stickers-and-shared-media
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-stickers]
touched_goals: [ACS-09]

affects:
  - host/desktop/src/acs_stickers.rs
  - host/desktop/src/acs_fileshare.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-stickers.md
  - scripts/tests/verify_acs_stickers.py
  - docs/reviews/plan-135.md
  - docs/reports/plan-135.md
  - docs/roadmaps/autoos-capability-system.md
current_step: 5
total_steps: 5
---

# [PLAN-135] ACS-09 贴图、离线动图联想与共享素材（acs-stickers-and-shared-media）

## 变更摘要

落实 [ACS 路线 §4 ACS-09](../../roadmaps/autoos-capability-system.md#acs-07) 与 [Design 09 表情包 Brick](../../design/09-sticker-featurepack.md)，并复用 [ACS-06 文件与分享](../../specs/shell/acs-file-and-share.md)（`acs.fileshare/1`）对象引用与先入草稿契约：

1. **独立离线文本 Emoji 能力（`acs_stickers::search_text_emoji` / `commit_text_emoji`）**：
   - 与贴图媒体服务及在线网络完全解耦，贴图服务未启用或离线时仍可独立搜索、收藏并一次提交完整 Unicode 组合序列（如 ZWJ `👨‍👩‍👧‍👦`、肤色修饰 `👍🏽`）。
2. **共享本地贴图/动图素材库（`StickerService`，`acs.stickers/1`）**：
   - 统一管理用户导入的静态图片（PNG/WebP）与动图（GIF87a/GIF89a 原文件，校验真实帧头与动画帧数 `frame_count >= 2`），SHA-256 去重保存原件，绝不转码破坏动图；
   - 支持标签、别名、收藏、最近使用与纯本地离线检索（`online_search_enabled == false`，优先个人收藏与常用项）；
   - 按主体白名单鉴权（`auto-input`、`017-chat`、`desktop-host`），未授权主体闭环拒绝；持久化采用 `0o700`/`0o600` 私有权限、Unix `(dev, ino)` TOCTOU 校验、内核 `File::try_lock()`、全链路防符号链接/`..`、`.corrupt.bak` 损坏留证与无内容审计日志。
3. **离线短语联想与撤销栅栏（`associate_phrase` / `cancel_association`）**：
   - 仅聊天宿主显式启用且使用已上屏短语（停顿 `>= 500ms`），输入「晚安」离线本地联想到个人收藏动图；
   - 更新草稿（`draft_revision` 推进）、切换会话（`session_id` 变更）或按 `Esc` 立即撤销旧联想请求，旧结果选择一律以 `association_stale` 拒绝。
4. **复用 ACS-06 对象引用、聊天先入草稿与显式导出原始 GIF**：
   - `auto-input` 面板与 `017-chat` 聊天草稿共用同一原件，通过 `acs_fileshare::FileShareService` 签发最小授权只读引用（`parent_dir_granted == false`、`image/gif`）；
   - 选中后写入 `017-chat` 待确认草稿（`PendingUserConfirmation`，永不自动发送，正文可继续编辑，支持撤销清理暂存），仅用户确认发送后落盘独立副本，源引用撤销后接收方仍回读校验 SHA-256 与动画帧数可播放；
   - 目标宿主不支持直插动图附件时，经 `acs_fileshare::save_file` + `write_granted_target` 显式导出原始 `.gif`（取消零落盘零签发）。
5. **CLI 与端到端验真**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-stickers-op` 与 `--acs-stickers-verify`；
   - `scripts/tests/verify_acs_stickers.py`（V-01..V-06）运行编译后 `ui-desktop` 多进程实测全链路正负例。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_stickers.rs`（`acs.stickers/1` 独立离线文本 Emoji、共享贴图/GIF 原件库、离线短语联想与撤销栅栏、复用 `acs_fileshare` 聊天草稿交接与显式导出、CLI）并在 `acs_fileshare.rs` 补齐 `gif`/`webp` MIME 识别。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_stickers;` 与 `--acs-stickers-op` / `--acs-stickers-verify`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-stickers.md` 与端到端验真脚本 `scripts/tests/verify_acs_stickers.py`（V-01..V-06）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_stickers.py` 及全部既有 ACS 回归门禁。
- [x] **T-05**: 独立只读 Review（Round-2 `pass`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
