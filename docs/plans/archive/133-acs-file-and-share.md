---
plan_id: PLAN-133
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-file-and-share
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-file-and-share]
touched_goals: [ACS-06]

affects:
  - host/desktop/src/acs_fileshare.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-file-and-share.md
  - scripts/tests/verify_acs_fileshare.py
current_step: 5
total_steps: 5
---

# [PLAN-133] ACS-06 文件与分享（acs-file-and-share）

## 变更摘要

落实 [ACS 路线 §4 ACS-06](../../roadmaps/autoos-capability-system.md#acs-07) 与 [Design 11](../../design/11-autoos-capability-system.md) 对文件选择、另存、打开方式、最小对象授权与草稿分享的目标：

1. **最小权限对象引用授权（`host/desktop/src/acs_fileshare.rs`，`acs.fileshare/1`）**：
   - 选择（`pick_files`）与另存（`save_file`）仅对用户实际选中的单个或一组常规文件签发不透明、主体绑定、带 TTL 的对象引用（`FileObjectGrant`），**绝不授予父目录或兄弟文件访问权**（`parent_dir_granted == false`）；
   - 支持显式取消（`cancelled`，零授权签发、零磁盘写入）、宿主可控时钟下的权限过期（`grant_expired`）、主动撤销（`grant_revoked`）以及跨主体拦截（`principal_mismatch`）；
   - 与 Explorer（`027-file-manager`）协作提供 `reveal_in_explorer`（仅返回针对已授权对象显示名的定位动作，不泄露父目录或兄弟文件读取权），并验证 Reader（`018-book-reader`）与浏览器（`auto-scape`）双消费者路径。
2. **打开方式（`open_with`）与目标域受控交接**：
   - 维护经核验的处理程序注册表（`018-book-reader`、`auto-scape`、`015-notes`、`017-chat`；Explorer `027-file-manager` 通过 `reveal_in_explorer` 专用定位动作协作），支持按扩展名/MIME 枚举可用处理程序（`list_open_with_handlers`）；
   - 用户确认目标应用后，宿主为目标应用签发全新的、仅限该对象的只读交接引用（源应用不可代用目标引用，不支持类型或未安装处理程序以 `unsupported_handler`/`handler_unavailable` 拒绝）；用户取消返回 `cancelled` 且零交接授权。
3. **草稿先行分享（`create_share_draft` → `confirm_share_draft` / `cancel_share_draft`）**：
   - 分享至 `017-chat` 或 `015-notes` 必须先进入目标应用的待确认草稿态（`pending_user_confirmation`），此时已发送消息数 / 已提交笔记数恒为 `0`；
   - **禁止发起方自确认**（`self_confirm_denied`）：仅目标应用或可信宿主在用户确认后方可提交草稿，提交后生成独立持久化附件副本（后续撤销或过期原选择器引用不破坏已确认笔记/消息），重复提交以 `draft_already_finalized` 拒绝防重发；
   - 取消草稿（`cancel_share_draft`）或草稿过期（`draft_expired`）立即清理暂存副本且零发送/零提交。
4. **路径安全、持久化隔离与无内容审计**：
   - 全链路拒绝 `..` 路径穿越与任意层级符号链接，状态与暂存目录/文件采用 Unix `0o700`/`0o600` + 内核独占锁（`File::try_lock`）+ 原子替换；
   - 审计日志仅记录无内容的动作、主体、结果码与哈希标识，严禁记录文件正文、分享文案或宿主机完整路径。
5. **跨进程验真与平台签收边界**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-fileshare-op` 与 `--acs-fileshare-verify`；
   - `scripts/tests/verify_acs_fileshare.py`（V-01..V-07）以多进程 `ui-desktop` 实测 Reader/Browser 选文件与另存、取消、打开方式、权限过期/撤销、Chat/Notes 草稿确认与取消、符号链接/穿越拒绝与无内容审计；
   - Spark Linux ARM64 完成全量 Rust 单测与真实多进程端到端验真；Windows AMD64 原生 `IFileDialog` / Aunix Wayland `xdg-desktop-portal` FileChooser 原生弹窗实机交互保持在目标主机签收边界内。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_fileshare.rs`（`acs.fileshare/1` 对象引用授权、选择/另存/取消、Explorer 定位、打开方式交接、Chat/Notes 草稿分享与确认/取消、TTL 过期/撤销、无内容审计与 CLI 入口）。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_fileshare;` 与 `--acs-fileshare-op` / `--acs-fileshare-verify`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-file-and-share.md` 与端到端验真脚本 `scripts/tests/verify_acs_fileshare.py`（V-01..V-07）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_fileshare.py` 及全部既有 ACS 回归门禁（`verify_acs_settings.py`、`verify_acs_discovery_multidep.py`、`verify_acs_discovery.py`、`verify_acs_clipboard.py`、`verify_acs_screenshot.py`、`verify_acs_syslog.py`、`verify_acs_release.py`）。
- [x] **T-05**: 独立只读 Review（Round 2 `pass`，`b8a599e`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
