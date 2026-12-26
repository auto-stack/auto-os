# Shell 规范：ACS-09 贴图、离线动图联想与共享素材（`acs.stickers/1`）

- **状态**：已交付（`PLAN-135`，Spark Linux ARM64 验真通过；Windows/Aunix 实窗输入法浮层与动图播放器待目标主机签收）
- **责任仓**：`auto-os`（`host/desktop/src/acs_stickers.rs`，复用 `host/desktop/src/acs_fileshare.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-09](../../roadmaps/autoos-capability-system.md#acs-07)
- **关联设计**：[Design 09 表情包 Brick](../../design/09-sticker-featurepack.md)、[ACS-06 文件与分享规范](./acs-file-and-share.md)

---

## 1. 文本 Emoji 与共享贴图素材的职责切分

1. **离线文本 Emoji（独立于贴图服务）**：
   - `search_text_emoji` 与 `commit_text_emoji` 使用本地版本化数据（`unicode-15.1-local`），不依赖贴图服务启动，也不访问网络。
   - 支持本地关键词检索（如「晚安」「谢谢」「笑」「家庭」）、个人收藏优先排序与单次完整提交复合 Unicode 字符序列（如 ZWJ `👨‍👩‍👧‍👦`、肤色修饰 `👍🏽`）。
2. **共享贴图与动图素材服务（`StickerService`，`acs.stickers/1`）**：
   - 统一保存静态图（PNG/WebP）与动图（GIF87a/GIF89a）原始字节，校验真实文件头并解析 GIF 帧数（`is_animated = frame_count >= 2`），SHA-256 去重落盘原件，绝不压缩或转静图。
   - 仅允许已授权主体（`auto-input`、`017-chat`、`desktop-host`）访问；默认且首版强制离线（`online_search_enabled == false`，拒绝在线检索请求）。
   - 支持标签、别名、收藏、最近使用，检索与联想按「个人收藏 → 最近使用/频次 → 确定性编号」排序。

---

## 2. 离线动图联想与撤销栅栏

- 仅当聊天宿主显式启用联想（`association_enabled == true`）且用户对**已上屏短语**停顿 `>= 500ms` 后触发本地匹配（不足 500ms 返回 `pending_debounce`）。
- 每次联想签发 CSPRNG `association_id` 并绑定 `(session_id, draft_revision)`。
- 一旦用户**更新草稿**（`draft_revision` 推进）、**切换会话**（`session_id` 变更）或按 **`Esc`**（`cancel_association`），旧联想立即失效；继续选中旧结果一律返回 `association_stale`。

---

## 3. 复用 ACS-06 对象引用、草稿交接与显式导出

1. **同一原件双宿主复用**：`auto-input`（输入法面板）与 `017-chat`（聊天编辑框）通过 `acs_fileshare::FileShareService::pick_files` 对同一本地原件签发最小授权只读引用（`parent_dir_granted == false`，128-bit CSPRNG `grant_id`，`image/gif`）。
2. **先入草稿、禁自确认、可撤销、播原动图**：
   - 选中素材插入聊天草稿走 `FileShareService::create_share_draft`，严格落入 `PendingUserConfirmation`（永不自动发送），正文继续可编辑；
   - 撤销草稿走 `FileShareService::cancel_share_draft` 并清理暂存目录；
   - 仅 `017-chat`（或 `desktop-host`）在 `user_confirmed == true` 时确认发送（`auto-input` 自确认触发 `self_confirm_denied`）；确认后生成独立副本，原引用过期或撤销后接收方仍可读回原字节并校验 `GIF89a` 多帧动画可播放。
3. **目标不支持时显式导出原始 GIF**：走 `FileShareService::save_file` + `write_granted_target` 原子写出原文件；用户取消时零签发、零写入。

---

## 4. 安全、存储与 CLI

- 存储安全：`state_dir` 及子路径 `0o700`/`0o600` 私有权限、内核 `File::try_lock()`、全祖先链符号链接与 `..` 拒绝、`.corrupt.bak` 损坏备份、资源上限（`MAX_ASSETS = 512`、`MAX_ASSET_BYTES = 4 MiB`）与无内容审计日志（不记录路径、短语正文或附件字节）。
- CLI 入口：`ui-desktop --acs-stickers-op --state-dir <dir> --op <...>` 与 `ui-desktop --acs-stickers-verify --state-dir <dir>`。
- 端到端脚本：`scripts/tests/verify_acs_stickers.py`（V-01..V-06）。

---

## 5. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|---|---|---|
| **Spark Linux ARM64** | `cargo test -p os-desktop -- acs` 全量单测；`verify_acs_stickers.py`（V-01..V-06）多进程实测离线文本 Emoji、共享原件导入/检索/收藏、离线短语联想与撤销、复用 `ACS-06` 对象引用/聊天草稿/撤销/确认及接收方 GIF 动画帧校验、显式导出原始 GIF 与安全护栏。 | 无 Windows/Wayland 实窗输入法浮层与聊天动图解码器真机渲染。 |
| **Windows AMD64 / Aunix 原生桌面** | 协议、原件引用、草稿交接与动图原字节保真已对齐 `acs.fileshare/1` 与 Design 09。 | AutoInput 实机浮层交互、AutoChat 窗口动图播放器及第三方 Windows 应用直插/导出实测保持在目标主机签收边界内。 |
