# [PLAN-118] UX-02 · 统一网格、应用与资料橱窗及旧布局迁移 — 实施与验收报告

- **计划版本**：`plan_revision: 2`（r2 平台分工：Spark Linux ARM64 共享桌面窗口全量首验，Windows x64 共享窗验收统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows）
- **日期**：2026-12-27
- **实施专树**：`/home/zpm/autostack/.wt/os-118/`
  - `auto-os` 分支 `plan-118-dev`（基线 `main@16a45b8`）
  - `auto-ui` 分支 `os-118-dev`（基线 `master@ecf95d0f`）
  - 只读兄弟仓：`auto-lang@02dce20712`、`auto-man@599270e`、`auto-down@ec81459`、`auto-parser@1f0973b`、`auto-web@f5ea253`、`auto-tools@339b0b4`、`auto-get@0b49579`、`auto-jade@3a63e03`、`auto-lookup@536787c`
- **隔离产物根**：`/home/zpm/autostack/plan-artifacts/plan-118/`（已在 `.retention/policy.json` 登记）

---

## 1. 候选二进制与组合体检

### 1.1 已核候选目录（`/home/zpm/autostack/plan-artifacts/plan-118/target/debug`）

经 `ui-desktop --ace-stamp-candidate` 生成 `ace-candidate.json`（格式 v1，PLAN-064/B-HOST-I）：

| 制品 | 宿主/引擎分类 | BLAKE3 | SHA-256 |
| --- | --- | --- | --- |
| `ui-desktop` | AutoOS 宿主 | `4c3afb5bdd8b05e350c9a2df8bfcf7d23f0cafaa9720ac48f9f58c86a604f6e6` | `43b502d3bc6695db88010e4aae697f797f67fb4351de023d2eca6835020f2e35` |
| `auto-ui-tool` | AutoUI 引擎 | `b4cfd39f05c8b6009bd19213cc787d6e1d7448c399b52952cccf35d47705967c` | `35275046c447a255026ca2723035b6de4e9515912e4548a4eb7f17a3ef1cd9ff` |
| `auto` | AutoMan CLI (`599270e`) | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

### 1.2 组合与源码一致性体检

- `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**
- `python3 scripts/verify-app-links.py`（全量）：**26/26 PASS**
- `bash scripts/check-app-submodules.sh`：30/31，仅本机未克隆的 `auto-musk` 报 `missing pac.at for [auto-musk]`（与 PLAN-117 环境一致，不影响 UX-02 范围）。
- `crates/shell-pack/src/lib.rs` 同步：`cargo test -p auto-ui-tools --lib regen_shell_pack -- --ignored` 重生成，并由 `test_shell_pack_lib_freshness` 验证 **1/1 PASS（1.62 s）**。

---

## 2. T-01 探针结论：Explorer 接缝与启动序

1. **Explorer 接缝探测（`--ux02-op seam_probe`，0.007 s）**：
   - `apps/auto-explorer/src/front/app.at`（`62ed98b`）仅声明 `widget App { view { ... } }`，无独立可挂载的命名 `view box` → **Seam A 不可用**（`seam_a_named_view_box: false`）。
   - `apps/auto-explorer/src/front/components/file_icon.at` 与 `fs_util.at` 均存在 → 选定 **Seam B**（复用 Explorer 图标/大小词表 + 宿主只读目录授权代理，`selected_seam: "seam_b"`）。
2. **`entry_migration.rs` 与 `desktop_surface_snapshot` 顺序**：
   - 实机验证启动链先执行 `host/desktop/src/entry_migration.rs`（写入 `entry-migration-receipt.json` 与 `desktop-storage.json.pre-os092.bak`，完成 `kanban → 013-todo`），随后 `DesktopGridState::boot()` 读取迁移后的 `desktop-storage.json` 并一次性写入 `desktop-layout.json`（`migration_count: 1`）。

---

## 3. 核心变更清单

### AutoUI（`os-118-dev`）
- `crates/auto-ui-runtime/src/ui/desktop_layout.rs`：统一网格度量 `GridMetrics`、单次物理边界取整 `PhysicalRect`、对象模型与 `LayoutKey`/`LayoutSheet`/`DesktopLayoutDoc`、无损只读适配与暂存 `adapt_sheet_for_grid`、事务编辑会话 `EditSession`（6px 拾取阈值、点击冻结、多选碰撞、等尺寸交换、缩放、Undo/Redo、两段 Esc、键盘等价、失焦收口）、应用橱窗与拆散、Explorer Seam-B 只读目录授权代理（拒桌面/拒 `..` 与符号链接越界/校验 `(dev, ino)`/卸盘与撤权清条目与缩略图）、旧布局只读预演与 `LayoutStore` 锁内合并/原子替换/回读/损坏隔离恢复。
- `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_grid.rs` & `desktop_host.rs`：接入宿主启动迁移/恢复、`desktop_surface_snapshot()` 统一行高、编辑态点击冻结、键盘路由、悬浮整理条（撤销/重做/取消/完成 + 暂存计数）、`[ux-layout]` 跟踪事件与 `desktop_edit_*` 总线动词。
- `crates/shell-pack/src/lib.rs`、`crates/auto-ui-runtime/src/ui/mod.rs`、`README.md`（互链回指 AutoOS PLAN-118）。

### AutoOS（`plan-118-dev`）
- `shell/desktop.at`（空白与图标右键增「整理桌面」→ `EditDesktopBlank`）、`shell/shell.at`（任务栏右组增笔钮 `DesktopEditToggle`）。
- `host/desktop/src/desktop_layout.rs` & `host/desktop/src/main.rs`：接入 `--ux02-op` 实机/夹具验证入口（`seam_probe`、`v01_geometry`、`v02_edit_and_perf`、`v03_folder_showcase`、`v04_migration`、`v05_persistence`、`concurrent_worker`）。
- `scripts/tests/test_desktop_ux_02.py`：7 项端到端测试（调用已编译 `ui-desktop` 二进制，含真双进程并发行锁测）。
- 规范增量：SD-01 `docs/specs/shell/showdesk-icons.md`、SD-02 `docs/specs/shell/showdesk-wallpaper.md`、SD-03 `docs/specs/shell/dashboard.md`。

---

## 4. V-01～V-05 自动化与真窗重放证据

### 4.1 单元测试与 CLI 夹具（全部 `--offline --locked`，零测试内隐式编译）

| 套件 | 命令摘要 | 结果 | 用时 |
| --- | --- | --- | --- |
| AutoUI `desktop_layout` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_layout -- --test-threads=1` | 8/8 PASS | 0.08 s |
| AutoUI `desktop_host` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host -- --test-threads=1` | 34/34 PASS | 0.47 s |
| AutoUI `desktop_config` | `cargo test -p auto-ui-runtime --lib desktop_config -- --test-threads=1` | 30/30 PASS | 0.27 s |
| AutoUI `shell-pack` | `cargo test -p shell-pack -- --test-threads=1` | 14/14 PASS | 0.04 s |
| AutoUI `shell-pack` 新鲜度 | `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1/1 PASS | 1.64 s |
| UX-02 Python 端到端 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_02.py -v` | 7/7 PASS | 0.145 s |
| UX-01 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_01.py -v` | 11/11 PASS | 0.197 s |

### 4.2 V-01～V-05 关键指标对账（来源：`plan-artifacts/plan-118/ux02-ops-metrics.json`）

- **V-01（AC-01 统一网格、跨度与 0×0 恢复）**：
  - 精确逻辑尺寸：`1×1 = 80×72`、`4×4 = 344×312`、`8×3 = 696×232`、`4×2 = 344×152`、`8×4 = 696×312`、`3×2 = 256×152`。
  - `125% / 150% / 175% / 200%` 物理边界单次取整：四角命中全通过（`corners_ok: true`），间隙空（`gap_empty: true`），物理间隙像素 `10 / 12 / 14 / 16 px` 零重叠（`no_overlap: true`）。
  - 缩屏至 `0×0`：`collapsed_visible = 0`、`collapsed_staged = 5`；窄屏 `narrow_visible = 3`、`narrow_staged = 2`；恢复原屏后 `restored_exact = true`。
- **V-02（AC-02 事务编辑、键盘等价与热态拖动性能）**：
  - `5 px` 不拾起（`move_5px_picked: false`），`6 px` 拾起（`move_6px_picked: true`）；编辑态业务激活被冻结（`business_allowed_in_edit: false`）；锁定项拒移（`locked_rejected: true`）；多选碰撞整体拒绝（`multi_conflict_rejected: true`）。
  - 两段 `Esc` 先取消手势再放弃本轮（`esc_cancelled_gesture: true`, `esc_discarded_session: true`, `cancel_finished_none: true`）；Undo/Redo 往返准确（`0 → 1`）；缩放 `w = 5`；完成仅递增一次修订（`saved_revision = 2`, 重读 `reloaded_revision = 2`）。
  - 100 次热态拖动反馈时延：**P50 = 0.0011 ms，P95 = 0.0011 ms，Max = 0.0041 ms**（远低于 ≤50 ms 门限，零输入线程读盘/缩略图等待）。
- **V-03（AC-03 资料橱窗只读边界与撤权/拆散）**：
  - 桌面目录拒绝（`desktop_rejected: true`）、`..` 路径穿越拒绝（`traversal_rejected: true`）、符号链接越界拒绝（`entry_escape_rejected: true`）。
  - 授权目录枚举 4 项（含嵌套重名 `report.txt` 与 `nested/report.txt` 及 1 缩略图）；卸盘 → `disconnected`（0 条目 / 0 缩略图）；恢复挂盘 → `active`；撤权 → `revoked`（0 条目 / 0 缩略图，即时清缓存）；重选恢复 → `active`（4 项）；应用组预览与提交拆散完整找回 4 项；原目录文件数量与摘要前后 100% 不变（`files_unchanged: true`）。
- **V-04（AC-04 迁移预演对账与幂等）**：
  - 预演项 9 条逐项对账；首次提交 `first_committed: true`，二次执行 `second_committed: false`，`migration_count: 1`。
  - 保留固定栏 `["015-notes", "011-calculator"]`，排除隐藏项（`hidden_excluded: true`），`kanban → 013-todo`（`kanban_migrated: true`），缺失应用生成可修复占位（`missing_app_placeholder: true`）。
  - 旧跨度映射：`3 → 3`、`1 → 2`、`2 → 2`、非法回退 `2`；显式空 `enabled` 迁入 `0` 个小组件，缺键 `enabled` 发现全部 `4` 个。
  - 每壁纸独立布局：`default_notes_pos = [3, 1]`、改壁纸 A 为 `[7, 2]` 后壁纸 B 仍保持 `[1, 3]`。
- **V-05（AC-05 并发、断电与损坏恢复）**：
  - 无关键并发写锁内自动合并（`disjoint_merge_rev: 3`, `k1=3`, `k2=4`）；真双进程并发 `concurrent_worker` 串行落盘零丢写；同修订同键竞争拒绝（`conflict_rejected: true`）；替换前断写故障注入保留原文件逐字节一致（`power_cut_rejected: true`, `power_cut_bytes_exact: true`）；只读盘拒绝（`readonly_rejected: true`）；损坏新版隔离 `.corrupt.bak` 并从 `.bak` 恢复（`recovered_from_bak: true`, `recovered_rev: 3`），备份亦缺时安全回落旧读路（`fallback_legacy: true`）。

### 4.3 Spark Linux ARM64 私有 Xvfb `:176` 真窗重放（`live-replay-summary.json`）

命令：`AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 AUTO_OS_UX_TRACE=1 ICED_BACKEND=wgpu bash scripts/desktop.sh iced --candidate-dir /home/zpm/autostack/plan-artifacts/plan-118/target/debug`（隔离 `HOME` / `XDG_RUNTIME_DIR` / `AUTO_VM_STORAGE_FILE` / `AUTO_DESKTOP_CONFIG` / `AUTO_DESKTOP_LAYOUT_FILE`，取消 `DBUS_SESSION_BUS_ADDRESS`）：

1. **Run 1（旧配置首启迁移 + 真输入进入整理 + 编辑冻结 + Esc 放弃）**：
   - 顶层共享窗恰一：`0x400002 'AutoOS Desktop' 1280x800+0+0`。
   - `entry_migration` 先完成 `kanban → 013-todo`，随后 `DesktopGridState::boot()` 写出 `desktop-layout.json`（`migration_count: 1`, `revision: 1`, 迁入 `['011-calculator', '012-clock', '012-clock', '013-todo', '014-weather']`，排除隐藏项 `015-notes`）。
   - XTest 右键空白桌面点击「整理桌面」→ `[ux-layout]` 输出 `edit_enter`（`editing: true`, `cols: 14`, `rows: 9`）。
   - 编辑态 XTest 双击左上桌面图标 → `[ux-layout]` 输出 `edit_freeze_activate`（`suppressed_business_clicks: 1`，0 子进程误启）。
   - XTest 发送 `Escape` → `[ux-layout]` 输出 `edit_esc_discard`（`editing: false`，盘上 `revision` 维持 `1`，旧 `desktop-storage.json` 摘要未再被改写）。
   - `test_desktop_ux_02.check_layout_trace` 对实机日志全项通过。
2. **Run 2（幂等重启）**：
   - 再次冷启并附着共享窗，确认 `migration_count` 保持 `1`、`revision` 保持 `1`，无二次重复迁移。
3. **Run 3（损坏主文件自愈）**：
   - 将有效布局备份至 `.bak` 并把 `desktop-layout.json` 破坏为 23 字节截断文本 `{corrupt-json-truncated` 后冷启。
   - 宿主日志实录 `[ux-layout] recovered layout from .bak`，盘上生成 23 字节 `desktop-layout.json.corrupt.bak` 隔离文件且桌面正常渲染。

---

## 5. 首轮复审（R1）问题闭环记录（F-01～F-05）

| 编号 | 返修内容 | 验证锚点 |
| --- | --- | --- |
| `F-01` | `desktop_surface_snapshot()` 改由 `self.grid.build_surface_cells(&self.registry)` 单源驱动（不再在活渲染读旧 `desktop-storage.json`），`view_desktop()` 挂载 `desktop_objects_view`（按 `GridMetrics::physical_rect` 渲染多格橱窗与 `col >= 8` 快捷方式）及 `overlay_view`（实时拖影、整理条、暂存与恢复提示横幅）。 | `desktop_host::tests::grid_state_live_surface_drag_ghost_showcases_and_context_sync` + Xvfb `:176` |
| `F-02` | `PointerMoved` 实时驱动 `update_drag_pointer`（6px 门控实拖幽灵与冲突高亮）；`PointerPressed` 对 Dashboard 卡片补齐 `is_editing()` 冻结；`shell/desktop.at` `.EditDesktopBlank` 清 `.menu_id`/`.launching`、`.ActivateApp` 编辑态不置 `.launching`、`.MenuRemove`/`.ResetIconsBlank` 改发 `desktop_icon_remove`/`desktop_icons_reset` 消除对旧 `desktop-storage.json` 双写。 | `desktop_host` 34/34、`shell-pack` 14/14 + freshness 1/1 |
| `F-03` | 接通活态 `AppShowcase` / `FolderShowcase`（Explorer Seam-B）渲染与控制面；修复 `commit_dissolve` 保留 `preview.staged` 溢出成员至确定性槽位（零丢项）；`resolve_folder_entry_readonly` 每次访问强制复核 `(dev, ino)` 身份（`FolderProxyError::IdentityMismatch`）。 | `f03_dissolve_on_crowded_grid_preserves_staged_members`、`f03_resolve_folder_entry_rejects_inode_swap`、`grid_state_live_surface_drag_ghost_showcases_and_context_sync` |
| `F-04` | `select_workspace`、`apply_wallpaper`、`poll_appearance` 均调用 `self.grid.sync_context` + `push_desktop_surface`；`merge_disjoint_or_conflict` 补全 `single_click_open`/`hidden_ids`/`keep_legacy_order_used` 三路合并与冲突拒绝；`FallbackLegacy` 带 `corrupt_backup` 显式设 `notice` 并不静默覆写；`dashboard_faces()` 与 `shell/dashboard.at` 对齐 `2`/`3` 迁移跨度及显式空 `enabled`。 | `f04_merge_disjoint_preserves_and_conflicts_top_level_fields`、`grid_state_live_surface_drag_ghost_showcases_and_context_sync` |
| `F-05` | `showdesk-icons.md` 修正为 `GridMetrics::physical_rect`；`showdesk-wallpaper.md` 将 `SD-06` 移至 `SD-05` 验证行之后；`dashboard.md` 调整节序为 `SD-05 → SD-06`。 | 规范三文件复核 |
| `R2-01` | 新增 `LayoutKey::decode` 严格剥离 `ws:`/`out:` 前缀修复跨输出档 `find_best_fallback_key` 匹配；`enter_edit` 改在克隆草稿上调用 `ensure_sheet`（`EditSession::start_with_draft`），保证 `Esc`/`cancel_edit` 对 `self.doc` 零副作用。 | `r2_01_layout_key_decode_roundtrip`、`desktop_host` 34/34 + Xvfb `:176` `1280×800 → 1100×700` 实测 `visible: 5` 零丢失 |

## 6. 已知限制与后续交接

- **Windows x64 验收**：按 `plan_revision: 2` 约定，本轮在 Spark Linux ARM64 共享桌面窗口完成全部 V-01～V-05 与 AC-01～AC-05 验收；Windows x64 共享窗（125%/175%、`scripts/desktop.ps1`、`--strict-shell`、Narrator）统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本报告不以 Linux 结果签收 Windows。
- **活视图与组件交互**：独立小组件插槽已完成统一网格接入，组件活内容与系统岛交互由后续 [PLAN-119](../plans/archive/119-desktop-ux-03-widgets-island.md) 承接。
- **本机可选子模块**：`auto-musk` 未在当前开发机克隆，已在 `apps.manifest` 启动日志跳过，不影响 UX-02 功能与 26/26 链接校验。
