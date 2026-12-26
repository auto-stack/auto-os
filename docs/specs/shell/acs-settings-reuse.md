# Shell 规范：ACS-03 设置复用与作用域模块协调（`acs.settings/1`）

- **状态**：已交付（`PLAN-132`，已归档）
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

- **路径与文件护栏**：`config_root` 及从 `config_root` 至目标文件的**每一级中间目录与叶节点**均逐段走 `symlink_metadata` 校验，禁止 `..`（`Component::ParentDir`）与任意层级的符号链接；控制文件读取均走 `read_regular_file_bounded`（拒绝非普通文件/符号链接，上限 256 KiB）。
- **内核独占锁与 SD-02 协同边界**：每模块读写及 RMW 全过程持有 `.acs-settings/locks/<module>.lock` 的内核独占锁（`std::fs::File::try_lock`）；事件日志追加持有 `events.lock`。与 `state-files.md` SD-02 的分工约定：采用 `acs.settings/1` 的 `config_root` 由本协调器统一投影 `apps/<mod>/config.at`，旧式直接写 `.at`（`<config.at>.lock`）的遗留入口不应与本协调器并发写同一 `config_root`，后续统一经 `acs.settings/1` 收口。
- **原子替换、权限隔离、`.bak` 单代备份与失败回滚**：写入采用 `OpenOptions::create_new(true)`（Unix 私有状态/事件文件创建时即以 `OpenOptionsExt::mode(0o600)` 建文件、目录以 `0o700` 创建，消除 `fchmod` 竞态）+ `sync_all()` + `rename`；覆写已有模块状态或 `.at` 投影前先原子写入 `.bak`；仅修改受限私有字段时不触碰 `config.at`/`.at.bak`；若 `.at` 投影或 `events.jsonl` 追加失败，自动将 `<module>.json` 与 `.at` 回滚至写前状态（写入失败保留原值）。
- **损坏文件留证**：若持久化 `<module>.json` 损坏、字段值/修订号越界或 `events.jsonl` 出现非法行，均先原子备份为 `.corrupt.bak`（`0o600`），再返回 `corrupt_store` 闭环拒绝（绝不静默丢弃或回退事件序号）。

### 3.2 冲突策略与双轨修订（`ConflictPolicy`）

- **共享/私有修订双轨隔离**：`shared_revision` 仅在非受限共享字段变更时递增；`private_revision` 仅在受限私有字段变更时递增；对无权读取受限字段的调用方（如 `os-config` 访问 `reader`），其可见 `revision`、`updated_by` 与 `updated_at_ms` 严格绑定共享轨，杜绝私有写侧信道泄露与虚假 `strict_cas` 冲突。
- **精确多修订历史与敏感脱敏**：逐字段维护有界历史 `field_history`（上限 32 条）以精确回溯任意 `base_revision` 的 `base_value`（`base_revision == 0` 或超出历史窗口时返回 `None`）；若受限字段发生冲突，`FieldConflict` 与 `Display` 一律将敏感值脱敏为 `"<redacted>"`。
- **`strict_cas`**：要求 `base_revision == caller_current_revision`；不一致时返回 `revision_conflict`（零磁盘修改），列出受影响字段的 `base_value`、`current_value`、`proposed_value`、`current_writer` 与 `current_field_revision`。
- **`merge_disjoint`**：当 `base_revision < caller_current_revision` 时，在模块锁内按字段所属轨道逐字段比对 `field_revisions[k] <= base_lane_rev`：
  - 若存在任意被他人改动的重叠字段 → 返回 `revision_conflict`（零磁盘修改）；
  - 若全部补丁字段均未与并发修改重叠 → 锁内无损合并、递增修订、`merged_disjoint = true` 并落盘通知。
- 当 `base_revision > caller_current_revision` 时一律返回 `revision_conflict`。

### 3.3 变更通知与显式覆盖

- 共享字段提交按序追加 `SettingsChangeEvent` 至 `.acs-settings/events.jsonl`（有界保留最新 512 条，仅记录共享字段变更，私有单写不产生共享流序号空洞）；`write_patch` 在释放模块独占锁且 `notify_observers` 在释放 `observers` 互斥锁**之后**再以 `catch_unwind` 派发进程内回调，确保观察者回调内可直接重入调用 `read_module`/`subscribe` 而零死锁、零锁超时。
- `poll_changes(principal, since_seq)` 与进程内派发均按 `principal` 的字段读权限过滤 `changed_fields`；未授权调用方既收不到私有写事件、其 `cursor_seq` 也不递增。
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
