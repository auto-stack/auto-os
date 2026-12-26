# Shell 规范：ACS-06 文件与分享（`acs.fileshare/1`）

- **状态**：开发中（`PLAN-133`）
- **责任仓**：`auto-os`（`host/desktop/src/acs_fileshare.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-06](../../roadmaps/autoos-capability-system.md#acs-07)
- **关联设计**：[Design 11 ACS 体系设计](../../design/11-autoos-capability-system.md)

---

## 1. 目标与核心不变量

`acs.fileshare/1` 由桌面宿主提供统一的文件选择、另存、打开方式、Explorer 定位与草稿先行分享代理，服务于 Explorer（`027-file-manager`）、Reader（`018-book-reader`）、浏览器（`auto-scape`）、Notes（`015-notes`）与 Chat（`017-chat`）：

1. **仅给选中对象的引用**：选择（`pick_files`）与另存（`save_file`）仅针对用户显式选中的常规文件签发不透明、主体绑定、带 TTL 的 `FileObjectGrant`（`parent_dir_granted == false`），绝不授予父目录或兄弟文件访问权，对外不暴露宿主机完整路径。
2. **显式结果语义**：选择、另存、取消（`cancelled`）、打开方式（`open_with`）、权限过期（`grant_expired`）与主动撤销（`grant_revoked`）均有明确类型化结果；取消不签发任何授权且不改写磁盘文件。
3. **打开方式按目标重签**：`open_with` 校验目标处理程序已安装、已启用且支持该扩展名/MIME 后，为目标应用签发全新的只读交接引用，源应用无法使用目标交接引用。
4. **分享先入草稿、用户确认后发出**：分享至 `017-chat` 或 `015-notes` 必先创建 `pending_user_confirmation` 草稿并将附件快照暂存于私有暂存区；发起方禁止自确认（`self_confirm_denied`），仅目标应用或可信宿主在用户明确确认后方可提交独立持久化副本（后续原引用过期/撤销不破坏已提交附件），重复确认以 `draft_already_finalized` 拒绝；取消或过期立即清理暂存目录且零发送/零提交。

---

## 2. 安全护栏与无内容审计

- **路径与符号链接拒绝**：所有输入路径、状态目录及文件均拒绝 `..`（`Component::ParentDir`）与任意层级的符号链接；对象读写前二次校验真实规范路径仍等于签发目标（防 TOCTOU 符号链接替换），单对象读写上限 16 MiB。
- **持久化隔离与并发锁**：状态文件（`fileshare-state.json`）、暂存与已提交附件目录在 Unix 下采用 `0o700`/`0o600` 权限，通过 `state.lock` 内核独占锁（`File::try_lock`）与 `create_new` + `sync_all` + `rename` 原子替换落盘。
- **无内容审计**：审计条目仅记录 `seq`、`ts_ms`、`op`、`caller`、`target_app`、`outcome_code`、`ref_hash`（`sha256:12`）与 `object_count`，绝不记录文件正文、分享文案或宿主机完整路径。

---

## 3. 宿主 CLI 与验真入口

- 多进程操作 CLI：`ui-desktop --acs-fileshare-op --state-dir <dir> --principal <id> --op <pick|save|read|write|sibling|revoke|reveal|list-handlers|open-with|share-draft|share-confirm|share-cancel|status> [...]`
- 无内容审计自检 CLI：`ui-desktop --acs-fileshare-verify --work-dir <dir>`
- 端到端验真脚本：`scripts/tests/verify_acs_fileshare.py`（V-01..V-07）

---

## 4. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|------|------------|----------|
| **Spark Linux ARM64** | 全量 `cargo test -p os-desktop -- acs` 单元/护栏测试；`verify_acs_fileshare.py`（V-01..V-07）真实多进程 `ui-desktop` 对象授权、另存/取消、打开方式、过期/撤销、Chat/Notes 草稿确认与取消、符号链接/穿越拒绝及无内容审计。 | 无原生 Windows/Wayland 系统文件对话框 UI 弹窗。 |
| **Windows AMD64 / Aunix 原生桌面** | 跨平台授权模型、原子写、锁与草稿提交契约已对齐。 | Windows 原生 `IFileDialog` 与 Aunix Wayland `xdg-desktop-portal` FileChooser 实机对话框弹窗交互保持在目标主机签收边界内。 |
