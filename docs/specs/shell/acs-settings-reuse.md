# Shell 规范：ACS-03 设置复用与作用域模块协调（`acs.settings/1`）

- **状态**：开发中（`PLAN-132`）
- **责任仓**：`auto-os`（`host/desktop/src/acs_settings.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-03](../../roadmaps/autoos-capability-system.md#acs-01)
- **前置契约**：[用户级状态文件写安全（state-files）](state-files.md)、[宿主主题策略与正式包交付](host-theme-policy-and-delivery.md)

---

## 1. 目标与边界

`acs.settings/1` 面向系统设置中心（`os-config`）与各产品应用内设置页（如 `018-book-reader`、`auto-term`、`015-notes`），提供统一的作用域模块读写、字段级主体授权、乐观并发冲突提示、跨界面变更刷新与离线目标维护能力：

1. **同一模块双面复用**：设置中心与应用内设置页读写同一份模块持久化状态与 `~/.config/autoos/` 下的 `.at` 投影，任一方修改后另一方通过变更事件流刷新；
2. **字段级最小授权**：逐字段显式声明 `read_principals` / `write_principals` 与 `restricted` 标记；未授权字段不可读写，私有字段不外泄至明文 `.at` 投影或他方事件流；
3. **冲突语义清晰**：支持 `strict_cas`（任何陈旧 `base_revision` 即提示冲突）与 `merge_disjoint`（仅当修改字段存在修订重叠时提示冲突，不交字段在锁内无损合并），冲突返回逐字段 `base_value` / `current_value` / `proposed_value` / `current_writer`；
4. **离线维护与本地默认**：维护允许的本地设置不以目标应用在线为前提；独立/首次运行应用随时回退模块本地默认值，并通过 `resolve_effective_view` 保留显式本地覆盖。

---

## 2. 内置模块与可共享字段清单

| 模块 ID | 目标产品 | `.at` 投影路径 | 可共享字段（设置中心 + 所属产品可读写 / 跨产品只读） | 受限私有字段（设置中心不可读写） |
|---|---|---|---|---|
| `desktop` | `desktop-host` | `apps/desktop/config.at` | `theme_family`、`theme_mode`（`os-config`/`desktop-host` 写，消费应用只读）；`dock_position`、`transparency`（`os-config`/`desktop-host` 读写） | `host_internal_salt`（仅 `desktop-host`） |
| `reader` | `018-book-reader` | `apps/reader/config.at` | `font_size`（10..48）、`line_height_x10`（10..30）、`reading_theme`、`auto_sync_notes` | `library_private_token`（仅 `018-book-reader`） |
| `autoterm` | `auto-term` | `apps/autoterm/config.at` | `font_size`（8..36）、`scrollback_lines`（200..50000）、`color_scheme`、`bell_visual` | `shell_priv_env_key`（仅 `auto-term`） |
| `notes` | `015-notes` | `apps/notes/config.at` | `editor_font_size`（10..36）、`auto_save_ms`（250..60000）、`default_folder` | `local_encryption_key`（仅 `015-notes`） |

---

## 3. 并发写安全、冲突语义与变更通知

### 3.1 写安全（对齐 `state-files.md` SD-01/SD-02）

- **路径与文件护栏**：`config_root` 与模块路径禁止 `..`（`Component::ParentDir`）与符号链接；控制文件读取均走 `read_regular_file_bounded`（拒绝非普通文件/符号链接，上限 256 KiB）。
- **内核独占锁**：每模块读写及 RMW 全过程持有 `.acs-settings/locks/<module>.lock` 的内核独占锁（`std::fs::File::try_lock`）；事件日志追加持有 `events.lock`。
- **原子替换与 `.bak` 单代备份**：写入采用 `OpenOptions::create_new(true)` + `sync_all()` + `rename`；覆写已有模块状态或 `.at` 投影前先原子写入 `.bak`；私有状态文件在 Unix 上设置 `0o600`。
- **损坏文件留证**：若持久化 JSON 损坏或 `module_id`/`revision` 不变量被破坏，先原子备份为 `.corrupt.bak`，再返回 `corrupt_store` 闭环拒绝。

### 3.2 冲突策略（`ConflictPolicy`）

- **`strict_cas`**：要求 `base_revision == current_revision`；不一致时返回 `revision_conflict`（零磁盘修改），列出受影响字段的 `base_value`、`current_value`、`proposed_value`、`current_writer` 与 `current_field_revision`。
- **`merge_disjoint`**：当 `base_revision < current_revision` 时，在模块锁内逐字段比对 `field_revisions[k] <= base_revision`：
  - 若存在任意被他人改动的重叠字段 → 返回 `revision_conflict`（零磁盘修改）；
  - 若全部补丁字段均未与并发修改重叠 → 锁内无损合并、递增 `revision`、`merged_disjoint = true` 并落盘通知。
- 当 `base_revision > current_revision` 时一律返回 `revision_conflict`。

### 3.3 变更通知与显式覆盖

- 每次成功提交写入按序追加 `SettingsChangeEvent` 至 `.acs-settings/events.jsonl`（有界保留最新 512 条），并向进程内订阅者派发（以 `catch_unwind` 隔离异常订阅者）。
- `poll_changes(principal, since_seq)` 与进程内派发均按 `principal` 的字段读权限过滤 `changed_fields`；若一次提交仅修改某方私有字段，未授权调用方既收不到事件、其 `cursor_seq` 也不递增（零侧信道泄露）。
- `resolve_effective_view(principal, module_id, local_overrides)` 按 `default → shared → local_override` 三层求值：共享变更自动刷新未覆盖字段，显式本地覆盖保持钉死。

---

## 4. 宿主 CLI 与验真入口

- 多进程操作 CLI：`ui-desktop --acs-settings-op --config-root <dir> --principal <id> --op <modules|read|read-fields|write|poll|effective> [...]`
- 进程内观察者隔离与损坏态自检 CLI：`ui-desktop --acs-settings-verify --work-dir <dir>`
- 端到端验真脚本：`scripts/tests/verify_acs_settings.py`（V-01..V-07）

---

## 5. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|------|------------|----------|
| **Spark Linux ARM64** | 全量 `cargo test -p os-desktop -- acs` 单元/护栏测试；`verify_acs_settings.py`（V-01..V-07）真实多进程 `ui-desktop` 双向刷新、冲突提示/合并、ACL 隔离、离线维护、6 进程并发锁完整、显式覆盖与损坏态留证。 | 无 Windows/Wayland GUI 多窗口渲染刷新。 |
| **Windows AMD64 / Aunix 原生桌面** | 跨平台 `File::try_lock`、`apps/<mod>/config.at` 投影与 `.bak` 协议已对齐。 | 真实桌面中同时打开 `os-config` 设置中心窗口与产品内嵌设置页的实时 UI 重绘签收保持在目标主机边界内。 |
