# Shell 规范：ACS-06 文件与分享（`acs.fileshare/1`）

- **状态**：已交付（`PLAN-133`，已归档）
- **责任仓**：`auto-os`（`host/desktop/src/acs_fileshare.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-06](../../roadmaps/autoos-capability-system.md#acs-07)
- **关联设计**：[Design 11 ACS 体系设计](../../design/11-autoos-capability-system.md)

---

## 1. 目标与核心不变量

`acs.fileshare/1` 由桌面宿主提供统一的文件选择、另存、打开方式、Explorer 定位与草稿先行分享代理，服务于 Explorer（`027-file-manager`）、Reader（`018-book-reader`）、浏览器（`auto-scape`）、Notes（`015-notes`）与 Chat（`017-chat`）：

1. **仅给选中对象的引用**：选择（`pick_files`）与另存（`save_file`）仅针对用户显式选中的常规文件签发带 128-bit CSPRNG 随机熵（不哈希宿主机路径）、主体绑定、带 TTL 的 `FileObjectGrant`（`parent_dir_granted == false`），绝不授予父目录或兄弟文件访问权，对外不暴露宿主机完整路径。
2. **显式结果语义**：选择、另存、取消（`cancelled`）、打开方式（`open_with`）、权限过期（`grant_expired`，含时钟倒退 `now_ms < created_at_ms` 闭环拒绝）与主动撤销（`grant_revoked`）均有明确类型化结果；取消不签发任何授权且不改写磁盘文件。
3. **打开方式按目标重签**：`open_with` 校验目标处理程序（`018-book-reader`、`auto-scape`、`015-notes`、`017-chat`；Explorer `027-file-manager` 走 `reveal_in_explorer` 定位动作）已安装、已启用且支持该扩展名/MIME 后，为目标应用签发全新的只读交接引用，源应用无法使用目标交接引用。
4. **分享先入草稿、用户确认后发出**：分享至 `017-chat` 或 `015-notes` 必先创建 `pending_user_confirmation` 草稿并将附件快照暂存于私有暂存区；发起方禁止自确认（`self_confirm_denied`，即使 `source_app == target_app` 亦仅可由 `desktop-host` 代表用户手势确认），无关第三方返回 `principal_mismatch` 不泄露草稿元信息；确认时校验暂存附件字节长与 SHA-256、先原子提交持久化状态再清理暂存目录（任一步失败自动回滚）、终态后清除正文文案，且重复确认以 `draft_already_finalized` 拒绝；取消或过期先写状态再安全清理暂存目录且零发送/零提交。

---

## 2. 安全护栏、状态有界性与无内容审计

- **全链路路径与符号链接拒绝**：所有输入路径（禁止裸 `/` 与前后空白隐式裁剪）、`state_dir` 全部祖先目录与子路径均拒绝 `..`（`Component::ParentDir`）与任意层级符号链接；读写与锁文件打开后在 Unix 上通过 `inode/dev` 一致性核验封闭 `stat→open` TOCTOU 窗口，单对象读写上限 16 MiB。
- **持久化隔离、有界回收与损坏留证**：状态文件（`fileshare-state.json`）、`state.lock`、暂存与已提交附件目录在 Unix 下逐级强制 `0o700`/`0o600` 权限，通过内核独占锁（`File::try_lock`）与 `create_new` + `sync_all` + `rename` 原子落盘；写盘前自动回收超限的过期/已撤销授权与终态草稿防止状态触达 2 MiB 上限；损坏或违反不变量的状态文件先原子备份为 `fileshare-state.json.corrupt.bak`（`0o600`）再返回 `corrupt_store`。
- **主体隔离状态查询与无内容审计**：`inspect_status` 严格校验主体——仅 `desktop-host` 可见全局视图，非宿主主体仅见自身授权、草稿、已提交目标与审计条目；审计条目仅记录 `seq`、`ts_ms`、`op`、`caller`、`target_app`、`outcome_code`、`ref_hash`（`sha256:12`）与 `object_count`，覆盖所有放行与安全拒绝路径，绝不记录文件正文、分享文案或宿主机完整路径。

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
