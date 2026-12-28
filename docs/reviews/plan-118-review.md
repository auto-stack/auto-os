# PLAN-118 r2 · Linux 独立正式复审（第 1 次）

2026-12-27 · 第 1 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/archive/118-desktop-ux-02-grid-migration.md) · [实施报告](../reports/plan-118.md)

**结论：`needs_fix`（退回 `executing` 返修，不放行合并）。** 本轮独立复审在冻结基线与已签录 debug 制品上复验了全部 Rust 单测、Python 端到端测试、组合健康检查与全新私有显示 `Xvfb :177` 实机重放：纯逻辑单源库 `ui::desktop_layout`（几何换算、编辑事务模型、目录授权代理、旧布局预演、锁内合并与原子持久化）及 CLI 夹具 `--ux02-op` 均编译通过、实测绿灯且所有新增用例远低于 10 s 上限；然而，**真实共享桌面宿主面（`desktop_host.rs` / `desktop_grid.rs` / `shell/desktop.at` / `shell/dashboard.at`）尚未真正消费新网格与橱窗引擎**——实时桌面仍直接渲染旧 `desktop-storage.json` 固定 8 列 1×1 图标，编辑提交与 `.bak` 恢复在真窗中零视觉生效；应用/资料橱窗零真窗接入；且核心库内存在两处高危契约缺陷（`commit_dissolve` 永久丢弃 `staged` 成员、`resolve_folder_entry_readonly` 遗漏 `(dev, ino)` 身份复核）及一处并发标量静默丢写（`merge_disjoint_or_conflict`）与三处规范增量锚点/排版错误。

---

## 1. 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity / Gemini subagent），无本案实施上下文，未修改任何产品源码、测试代码、子模块指针或 `.autoos/specs.json`，未触碰 `/home/zpm/autostack/auto-os` 与 `/home/zpm/autostack/auto-ui` 主检出，仅在 `.wt/os-118/auto-os` 追加文档专提交记录本复审结论。
- **批准计划快照**：共享主检出 `auto-os` `main@3856aee`（当前 `main@92891998bd3cbeb848b18df826640424c7e81d65`，两者对本计划文件 blob 一致：`84e6200cccc48814764f6ab0c18530e68e68bb84`），`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`。`# [PLAN-118]` 至 `## 9. 复审记录` 标题行（含换行）UTF-8 语义指纹 SHA-256 为 `50e2dfa6104aded57aad440fdbbe25baac3b3c665be700c6453e237d5bfffefe`。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-118`） | 分支 | Base | `reviewed_commit` | 初核/终核工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-118-dev` | `16a45b8` | `57eeb22202934d8b584b7f8b766eb207341ff327` | clean（本复审文档单独 doc-only 提交） |
| `auto-ui` | `os-118-dev` | `ecf95d0f` | `e70bf6769c7cd91ce5400c6329bc3ea885e60334` | clean |

- **只读兄弟仓（9 仓全 clean）**：`auto-lang@02dce20712`、`auto-man@599270eb59`、`auto-down@ec81459e1b`、`auto-parser@1f0973b43a`、`auto-web@f5ea2536d5`、`auto-tools@339b0b4530`、`auto-get@0b49579e97`、`auto-jade@3a63e0322f`、`auto-lookup@536787cb1b`。
- **已签录候选目录复核（`/home/zpm/autostack/plan-artifacts/plan-118/target/debug`）**：

| 制品 | `ace-candidate.json` SHA-256 | 独立 `sha256sum` 实测 | 一致 |
|---|---|---|---|
| `ui-desktop` | `283c5678796d60fa7db59ff660b44d25d7313dcf2643c820d45dd897716b78d0` | `283c5678796d60fa7db59ff660b44d25d7313dcf2643c820d45dd897716b78d0` | PASS |
| `auto-ui-tool` | `409c92e43d9d4ea20401655df600a15dd7bd84c8713a78b40f579035572ec4c8` | `409c92e43d9d4ea20401655df600a15dd7bd84c8713a78b40f579035572ec4c8` | PASS |
| `auto` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | PASS |

- **仓库健康与禁令检查**：
  - `.autoos/specs.json` 写检查：`auto-os` 与 `auto-ui` 提交差异中均无 `specs.json` 变更（PASS）。
  - `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**（`apps.pins.json`，已退役 `auto-kanban`）。
- **平台范围与覆盖边界（r2）**：本轮按 `plan_revision: 2` 在 Spark Linux ARM64 共享桌面窗口（私有 `Xvfb :177` 1920×1200×24、XTest、生产 Rust ACE + 编译 Shell、隔离 HOME/XDG/存储/配置/布局路径）执行独立验收；Windows x64 共享窗（125%/175%、`scripts/desktop.ps1`、`--strict-shell`、Narrator）按 r2 约定统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows。

---

## 2. 验收映射（AC-01～AC-05 / V-01～V-05）

| AC / V | 库与 CLI 夹具验证 | 真实共享桌面窗口验证 | 当前结论 | 阻塞项 |
|---|---|---|---|---|
| **AC-01 / V-01** 统一网格、跨度、共享取整、无损暂存恢复 | PASS（`desktop_layout::v01`、`--ux02-op v01_geometry`） | **FAIL**：`desktop_surface_snapshot` 仍读旧 `desktop-storage.json` 且硬编码 8 列 1×1（`desktop.at` `w-[696px]`）；无居中计算、无多跨度渲染/命中、无暂存 UI | **FAIL** | **F-01** |
| **AC-02 / V-02** 编辑事务、6px 阈值、业务冻结、键盘等价、P95 ≤50 ms | PASS（`desktop_layout::v02`、`--ux02-op v02_edit_and_perf`） | **PARTIAL/FAIL**：Xvfb `:177` 证实右键进入编辑、`edit_freeze_activate`（0 误启）、`Esc` 放弃；但 `PointerMoved` 未接 `self.grid` 无实时拖影/冲突高亮（P95 仅测内存循环）、编辑态 Dashboard 卡点击未冻结、图标菜单「整理桌面」不关 `.menu_id`、双击仍置 `.launching`、`MenuRemove` 仍双写旧 storage | **FAIL** | **F-01, F-02** |
| **AC-03 / V-03** 应用橱窗与资料橱窗只读边界、撤权、拆散 | PARTIAL（正常路径夹具 PASS，但发现库内两处缺陷） | **FAIL**：全仓 grep 证实 `AppShowcase` / `FolderShowcase` / Explorer Seam-B 在真桌面零调用点；且 `commit_dissolve()` 永久丢弃 `preview.staged` 成员、`resolve_folder_entry_readonly()` 遗漏 `(dev, ino)` 身份复核 | **FAIL** | **F-03** |
| **AC-04 / V-04** 预演对账、幂等迁移、每壁纸/分区独立、Dashboard 跨度 | PASS（`desktop_layout::v04_and_v05`、`--ux02-op v04_migration`） | **PARTIAL/FAIL**：Xvfb `:177` 证实首启 `entry_migration` → `desktop-layout.json` 迁移与二次重启幂等；但切工作区/换壁纸未同步 `self.grid`、`desktop_surface_snapshot` 不消费迁移产物、且 `shell/dashboard.at` 零改动（未闭环 T-04） | **FAIL** | **F-01, F-04** |
| **AC-05 / V-05** 并发合并、断电保护、只读拒写、`.bak` 恢复与降级 | PARTIAL（并发/断电/恢复夹具 PASS，但发现标量合并漏项） | **PARTIAL/FAIL**：Xvfb `:177` 证实主文件损坏隔离 `.corrupt.bak` 并记录 `recovered layout from .bak`；但恢复结果未驱动渲染、`self.grid.notice` 从未被渲染、`FallbackLegacy` 静默覆盖且无提示、`merge_disjoint_or_conflict` 静默丢失并发标量修改 | **FAIL** | **F-01, F-04** |

---

## 3. 本轮独立实测记录与耗时（Test Discipline 审计）

- **机器占用检查**：运行前经 `ps -ef` 与 `uptime`/`nproc` 实查（20 核，load 5.49），观察到 `.wt/lang-1501/auto-lang` 正在执行单线程 `ac_gen1::tests::gen1_cl_matrix_replay`（不涉及 `auto-ui`/`auto-os` 或 `plan-artifacts/plan-118`）；本轮未启动全量统一回归，仅执行隔离 `CARGO_TARGET_DIR=/home/zpm/autostack/plan-artifacts/plan-118/target` 下的 `--offline --locked --test-threads=1` 靶向复验与已签录二进制重放。
- **构建纪律审计**：
  - 日常测试内零隐式编译：`test_desktop_ux_02.py` 强制解析已构建 `UI_DESKTOP_BIN`，缺失直接抛 `FileNotFoundError`（PASS）。
  - Profile 纪律：全部复验运行在 debug/test profile，无日常 `--release` 路径（PASS）。
  - 新增用例 ≤10.000 s 门禁：全部 11 个新增用例（4 Rust + 7 Python）实测均 ≤ 0.391 s（PASS）。

### 3.1 本会话实际运行的测试套件汇总

| 测试模块 / 实际作用域 | 结果与计数（含排除/未跑） | 准备/编译 | 发现 | 测试执行 | 清理 | 总墙钟耗时 |
|---|---|---|---|---|---|---|
| `auto-ui-runtime --lib desktop_layout`（无额外 feature） | 4 passed, 0 failed, 1180 filtered | ~40.78 s（含首次 `test` 目标缓存同步） | 未单拆 | 0.06 s | 未单拆 | 40.840 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 33 passed, 0 failed, 1155 filtered | 缓存命中（前序 `--list` 编译 40.34 s） | 未单拆 | 0.53 s | 未单拆 | 0.890 s |
| `auto-ui-runtime --lib desktop_host`（默认 feature 对照） | 29 passed, 0 failed, 1155 filtered | 缓存命中 | 未单拆 | 0.63 s | 未单拆 | 1.073 s |
| `auto-ui-runtime --lib desktop_config` | 30 passed, 0 failed, 1154 filtered | 缓存命中 | 未单拆 | 0.42 s | 未单拆 | 0.828 s |
| `shell-pack`（全部 lib/bin tests） | 14 passed, 0 failed | 缓存命中 | 未单拆 | 0.07 s | 未单拆 | 0.731 s |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | ~24.08 s（首次 test 编译） | 未单拆 | 1.64 s | 未单拆 | 25.725 s |
| `scripts/tests/test_desktop_ux_02.py`（`UI_DESKTOP_BIN=.../ui-desktop`） | 7 passed, 0 failed | 0.000 s（复用已签录 debug 制品） | 0.001 s | 0.145 s | 含于用例内 | 0.146 s |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.000 s | 0.001 s | 0.215 s | 含于用例内 | 0.216 s |
| 私有 `Xvfb :177` 三轮真窗重放（Run 1 迁移+编辑+冻结+Esc / Run 2 幂等重启 / Run 3 `.bak` 自愈） | 3/3 轮进程与轨迹通过（含唯一窗 `0x400002 'AutoOS Desktop' 1280x800+0+0`、`migration_count=1`、`edit_enter`/`edit_freeze_activate`/`edit_esc_discard`、0 子应用误启、`.corrupt.bak` 19 B；`Xvfb :177` 在 `finally` 干净终止） | 0.800 s（Xvfb 启动） | N/A | Run1 8.799 s / Run2 5.011 s / Run3 5.613 s | <0.1 s | 20.226 s |

### 3.2 新增测试用例逐项耗时与 ≤10.000 s 门禁审计

| 新增用例 ID | 验证行为与断言（Oracle） | Profile | 实测墙钟耗时 | 结果 / ≤10 s 门禁 |
|---|---|---|---|---|
| `auto-ui-runtime::ui::desktop_layout::tests::v01_grid_dimensions_spans_shared_rounding_and_zero_collapse` | 网格公式、6 种跨度逻辑尺寸、125%–200% 物理边界命中/零重叠、0×0 暂存恢复 | dev/test | 0.373 s（测试体 0.00 s） | PASS |
| `auto-ui-runtime::ui::desktop_layout::tests::v02_edit_threshold_locking_conflict_undo_redo_keyboard_and_esc` | 5px/6px 阈值、业务冻结计数、锁定拒移、多选冲突原子性、两段 Esc、键盘 Undo/Redo/等尺寸交换 | dev/test | 0.358 s（测试体 0.00 s） | PASS |
| `auto-ui-runtime::ui::desktop_layout::tests::v03_folder_showcase_readonly_desktop_reject_revoke_and_dissolve` | 拒桌面/`..`/越界读、嵌套重名列举、撤权清条目与缩略图、重选恢复、文件字节不变 | dev/test | 0.373 s（测试体 0.00 s） | PASS |
| `auto-ui-runtime::ui::desktop_layout::tests::v04_and_v05_legacy_migration_idempotency_conflict_powercut_and_recovery` | 旧存储迁移、幂等计数、无关键合并、同键修订冲突、断电模拟字节不变、`.corrupt.bak` + `.bak` 恢复 | dev/test | 0.391 s（测试体 0.03 s） | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_layout_trace_oracle_sensitivity` | `[ux-layout]` 轨迹校验器对编辑态泄漏启动与修订回退的敏感度对照 | debug bin | 0.000 s | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_t01_explorer_seam_probe` | Explorer Seam A/B 探测选定 `seam_b` | debug bin | 0.008 s | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_v01_unified_grid_spans_shared_rounding_and_zero_collapse` | `--ux02-op v01_geometry` 跨度、125%–200% 物理取整、窄屏/0×0 恢复 | debug bin | 0.006 s | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_v02_edit_threshold_locking_undo_redo_keyboard_and_p95_latency` | `--ux02-op v02_edit_and_perf` 事务编辑、重读校验与 100 次内存拖拽计时 | debug bin | 0.018 s | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_v03_folder_showcase_readonly_desktop_reject_unmount_revoke_and_dissolve` | `--ux02-op v03_folder_showcase` 越界拒绝、卸盘/撤权/重选与 4 项应用组拆散 | debug bin | 0.007 s | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_v04_legacy_migration_idempotency_wallpaper_isolation_and_spans` | `--ux02-op v04_migration` 预演、幂等、跨度映射、空/缺键 `enabled`、壁纸隔离 | debug bin | 0.023 s | PASS |
| `test_desktop_ux_02.DesktopUx02Tests.test_v05_atomic_persistence_conflict_powercut_readonly_recovery_and_cross_process` | `--ux02-op v05_persistence` + 真双进程并行 `concurrent_worker` 锁串行合并 | debug bin | 0.084 s | PASS |

---

## 4. 阻塞性发现清单（Findings）

### F-01（Blocker · AC-01 / AC-02 / AC-04 / AC-05 · T-02 / T-03 / T-05）真实桌面渲染与命中未消费 `DesktopGridState`，仍直接渲染旧 `desktop-storage.json` 固定 8 列 1×1 网格

- **违反既有契约**：PLAN-118 §5.1（`shell/desktop.at` 与 `desktop_host.rs::desktop_surface_snapshot` 对齐统一整格居中网格、`cols = floor((W+8)/88)`、多跨度 `(88w-8)×(80h-8)` 与单次物理边界取整）、§7 AC-01（各跨度实图与命中、读屏范围一致，换屏不丢对象且原位可恢复）、§6（按真实输入复验并从新进程读盘）。
- **代码证据**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:1445-1491`：`desktop_surface_snapshot()` 仍从旧 `desktop-storage.json` 读取 `shell.desktop.icons`、`shell.desktop.hidden` 与 `load_desktop_positions_for`，并调用硬编码 `const COLS: usize = 8;` 的 `desktop_icon_cells()`（`desktop_host.rs:2348`）；对 `self.grid` 仅消费了 `let rows = self.grid.metrics.rows.max(1);`（`desktop_host.rs:1469`）。
  - `auto-os/shell/desktop.at:160-161`：仍硬编码左上对齐 `grid (cols: 8, gap: 8) { style: "w-[696px]" }` 与 1×1 格 `w-20 h-[72px]`。
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:2635-2637`：`view_desktop()` 仅挂载顶部悬浮整理条 `edit_bar_view()`；`self.grid.adapted`（多跨度可见项与暂存队列）及 `self.grid.notice`（在 `desktop_grid.rs:51,196,200` 写入但全仓零读出点）均未渲染。
- **可复现影响**：在真共享桌面窗中进入编辑、拖放或方向键移动/删除对象、点击「完成」落盘 `desktop-layout.json` 或由 `.bak` 恢复后，**屏幕上的图标位置与对象集合完全不变化**，重启后仍按未改动的旧 `desktop-storage.json` 显示。
- **最小修复与闭环判据**：
  1. `desktop_surface_snapshot()` 与/或宿主统一网格合成层以 `self.grid.adapted`（编辑态读草稿、常态读已提交 `self.grid.doc`）作为唯一事实源，落实居中 `GridMetrics`（动态列数与 `(origin_x, origin_y)`）、多跨度矩形（`1×1`、`4×4`、`8×3`、`4×2`–`8×4`、`3×2`）、单次 `PhysicalRect` 共享取整及可见的暂存抽屉与 `notice` 提示。
  2. 闭环重放：在私有 Xvfb 真窗中执行「编辑 → 真实鼠标/键盘移动对象 → 完成落盘 → 杀进程冷启」，对比重启前后真窗坐标/截屏与盘上 `desktop-layout.json` 一致，且旧 `desktop-storage.json` 字节保持不变。

### F-02（Blocker · AC-02 / V-02 · T-03）真窗编辑交互不完整：无实时拖拽反馈、Dashboard 卡点击绕过编辑冻结、图标菜单「整理桌面」不收起、右键移除仍双写旧 storage

- **违反既有契约**：PLAN-118 §5.2（编辑冻结业务点击、6px 拾取与拖拽保留原格并标冲突）、§5.6（保留旧结构不双写）、§7 AC-02（编辑时零业务误触；热态拖动到拖影反馈 P95 ≤50 ms）。
- **代码证据**：
  1. **无实时拖拽反馈**：`desktop_host.rs:771-777` 的 `DesktopHostMsg::PointerMoved(x, y)` 未通知 `self.grid`；`EditSession::update_drag()` 仅在松手时由 `desktop_grid.rs:299`（`drop_at`）事后补调，拖动过程中无 6px 越线拖影与冲突高亮。相应地，`host/desktop/src/desktop_layout.rs:321-339` 测得的 `P95 = 0.0011 ms` 仅是纯内存结构体循环计时，未覆盖真实输入事件到可见拖影反馈路径。
  2. **Dashboard 卡点击绕过编辑冻结**：`desktop_host.rs:789-796` 在 `PointerPressed(Left)` 命中 `dashboard_card_at` 时直接调用 `self.launch_or_activate(&id)`，未检查 `self.grid.is_editing()`。
  3. **图标右键菜单残留**：`shell/desktop.at:222-225` 与 `642-645` 复用 `.EditDesktopBlank`，仅清 `.blank_menu = ""` 未清 `.menu_id = ""`，从图标右键点「整理桌面」后图标菜单滞留打开。
  4. **编辑态误置启动灰点**：`shell/desktop.at:501-507` 在 `.ActivateApp(app)` 中无条件置 `.launching = app`，即使宿主编辑态已冻结 `Activate` 也会在图标右上角残留启动指示点。
  5. **双写旧 storage**：`shell/desktop.at:602-616`（`.MenuRemove`）与 `621-626`（`.ResetIconsBlank`）仍直接写 `storage.set("shell.desktop.hidden", ...)` 改写旧 `desktop-storage.json`，与 `desktop-layout.json` 分叉。
- **最小修复与闭环判据**：接入 `PointerMoved` 实时驱动 `update_drag` 与可视化拖影/冲突标记（实测真输入链热态反馈 P95 ≤50 ms）；编辑态阻断 Dashboard 卡启动与图标 `.launching` 置位；`.EditDesktopBlank` 同时清空 `.menu_id`；`MenuRemove`/`ResetIconsBlank` 经宿主命令统一走 `DesktopGridState`/`LayoutStore` 不再双写旧 storage；补齐对应单测与 Xvfb 真窗对照用例。

### F-03（Blocker · AC-03 / V-03 · T-03）应用/资料橱窗未接入真桌面，且 `commit_dissolve()` 永久丢弃暂存成员、`resolve_folder_entry_readonly()` 遗漏 `(dev, ino)` 身份复核

- **违反既有契约**：PLAN-118 §5.3（应用橱窗命名/折叠/排序/移入复制/预览拆散；资料橱窗每次访问复核目录身份与权限、失联保留引用遮内容并允许重选）、§7 AC-03（只显示授权且可读的资料，移除橱窗不改原文件，应用组拆散可完整找回）、§8 T-03（在 `shell/desktop.at`、`shell/shell.at` 接整理、橱窗与暂存，消费已验证 Explorer 只读视图）。
- **代码证据**：
  1. **真窗零接线**：全仓 grep 证实 `ObjectKind::AppShowcase`、`ObjectKind::FolderShowcase`、`create_app_showcase`、`drop_into_showcase`、`preview_dissolve`、`commit_dissolve`、`authorize_folder_grant`、`read_folder_showcase`、`revoke_folder_grant`、`reselect_folder_grant`、`resolve_folder_entry_readonly`、`explorer_icon_for`、`explorer_format_size` 在 `desktop_host.rs`、`desktop_grid.rs`、`shell/desktop.at`、`shell/shell.at` 中**调用数为 0**，仅存在于单测与 `--ux02-op` CLI 夹具中。
  2. **`commit_dissolve()` 数据丢失缺陷**：`auto-ui/crates/auto-ui-runtime/src/ui/desktop_layout.rs:1497-1541` 仅遍历 `&preview.placed` 创建快捷方式对象与落格，**完全忽略 `preview.staged`**。反例：在仅有 2 个空闲格的网格中拆散含 4 个成员的 `AppShowcase`（`preview.placed.len() == 2, preview.staged.len() == 2`），`commit_dissolve()` 删除原橱窗后仅建回 2 个快捷方式，其余 2 个成员在 `self.draft.objects` 与 `sheets` 中**永久消失**，直接违反 AC-03「应用组拆散可完整找回」。
  3. **`resolve_folder_entry_readonly()` 遗漏身份复核**：`desktop_layout.rs:1955-1974` 未调用 `dir_identity(&root)` 比对 `(grant.dev, grant.ino)`。反例：授权目录被卸载或替换为同路径另一目录（inode 改变）后，若直接调用 `resolve_folder_entry_readonly()` 打开条目，将放行未授权替换目录内的文件，违反 §5.3「每次访问复核目录身份与权限」。
- **最小修复与闭环判据**：
  1. 修复 `commit_dissolve()`：对 `preview.staged` 成员同样创建 `DesktopObject` 并在原 sheet 写入越界/暂存占位或持久暂存表，确保扩屏或空出格后 100% 完整找回，新增拥挤网格拆散单测与 CLI 用例。
  2. 修复 `resolve_folder_entry_readonly()`：每次解析前强制校验 `dir_identity(&root)` 与 `(grant.dev, grant.ino)` 一致（不匹配则拒绝），新增目录同路径替换反例单测。
  3. 在共享桌面宿主面接入应用橱窗与 Seam-B 资料橱窗的渲染、交互（命名/折叠/排序/拆散预览确认、授权/断连遮蔽/撤权清缓存/重选与只读打开）并在私有 Xvfb 重放验证。

### F-04（Blocker · AC-04 / AC-05 / V-04 / V-05 · T-04）真窗切换工作区/壁纸未同步 `self.grid`、并发合并静默丢标量、`FallbackLegacy` 无提示覆盖、未改 `shell/dashboard.at`

- **违反既有契约**：PLAN-118 §5.4（新壁纸或新工作区只继承一次、每壁纸独立布局）、§5.6（锁内重读合并、坏版降级显式提示）、§7 AC-04/AC-05、§8 T-04（接 `shell/dashboard.at` 的旧跨度与 `desktop_layout.rs` 预演、持久化及恢复）。
- **代码证据**：
  1. **工作区与壁纸切换未联动**：`desktop_host.rs` 中 `select_workspace`、`apply_wallpaper` 与 `poll_appearance` 均未调用 `self.grid` 的 `ensure_sheet` / `refresh_adapted` 或同步 `wallpaper_slots`。
  2. **并发合并丢标量**：`desktop_layout.rs:2630-2748`（`merge_disjoint_or_conflict`）从 `disk.clone()` 起步，仅合并/检测 `wallpaper_slots`、`dock_pinned`、`objects`、`sheets`、`folder_grants`；若并发写手修改 `single_click_open`、`hidden_ids` 或 `keep_legacy_order_used`，后提交者基于旧 base 合并时会被 `disk` 静默覆盖且不报 `RevisionConflict`。
  3. **双坏降级静默无提示**：`desktop_grid.rs:54-75` 在 `LoadOutcome::FallbackLegacy { corrupt_backup: Some(_), reason }` 分支直接触发 `commit_legacy_migration_once(&inputs)` 且未设置 `notice`（且 `notice` 未渲染），用户看不到损坏降级提示与只读预演清单。
  4. **`shell/dashboard.at` 零变更**：T-04 明确要求接入 `shell/dashboard.at` 的旧跨度与统一插槽过渡，但 `git diff 16a45b8..57eeb22` 未触及 `shell/dashboard.at`。
- **最小修复与闭环判据**：在工作区/壁纸/主题切换钩子联动 `self.grid`；补齐 `merge_disjoint_or_conflict` 全顶层标量/列表字段三路合并与冲突检测（附并发标量单测）；双坏降级与保存失败设置并渲染可见提示条；落实 `shell/dashboard.at` 与独立小组件插槽的过渡衔接。

### F-05（Medium · 规范增量 SD-01～SD-03）符号名错误、节序错位与交付状态超前

- **代码与文档证据**：
  - `auto-os/docs/specs/shell/showdesk-icons.md:91`：引用了不存在的符号 `GridMetrics::item_physical_rect`（实际方法为 `desktop_layout.rs:189` 的 `GridMetrics::physical_rect`）。
  - `auto-os/docs/specs/shell/dashboard.md:121-140`：新增 `## SD-06` 插入在既有 `## SD-05 快照冻结集` **之前**，节号倒置。
  - `auto-os/docs/specs/shell/showdesk-wallpaper.md:132-159`：新增 `## SD-06` 插入在 SD-05 末尾的 `- 验证：desktop_config 作用域 19/19...` 条目之前，导致 SD-05 的历史验证条目被错挂到 SD-06 下。
  - 三份规范增量均将混排网格渲染、两类橱窗真窗交互与独立小组件插槽写为已落地契约，需待 F-01～F-04 返修完成后同步核准。

---

## 5. 规范增量与文档状态（本轮不发布）

- `supersedes_spec_components`: `[]`（待返修复审通过后按 merge 规程最终核定）
- `new_spec_components`: `[]`（同上）
- `touched_goals`: `[]`（同上）
- `SD-01`（`docs/specs/shell/showdesk-icons.md`）、`SD-02`（`docs/specs/shell/showdesk-wallpaper.md`）、`SD-03`（`docs/specs/shell/dashboard.md`）：存在 F-05 缺陷且依赖 F-01～F-04 代码闭环，**暂不批准发布**。

---

## 6. 后续流转与待收口门禁

- **共享计划状态更新建议（由协调者在 `auto-os` `main` 登记）**：
  - 将 `PLAN-118` `status` 退回 `executing`，重开受影响任务 `T-02`、`T-03`、`T-04`、`T-05`（`T-01` 探针与基线夹具可保留已完成，`current_step: 1/7`），并在 §9 记录本次 `stage: review` `verdict: needs_fix` 回执与本复审报告链接。
- **返修要求**：在同一专树 `/home/zpm/autostack/.wt/os-118/{auto-os,auto-ui}` 修复 F-01～F-05，重签 debug 候选目录，按修复清单补齐新增反例单测与真窗实测，再次提交 T-06 独立复审。
- **未关闭的后续门禁**：T-06 复审通过 → T-07 `merge`（组合终检、规范增量发布、路线更新与归档、专树清理）→ Windows x64 共享窗验收（r2 移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)）。


---

# PLAN-118 r2 · 第二轮返修后的 Linux 独立正式复审（第 2 次）

2026-12-27 · 第 2 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/archive/118-desktop-ux-02-grid-migration.md) · [实施报告](../reports/plan-118.md)

**结论：`needs_fix`（发现 1 项第二轮返修引入的高危回归 `R2-01`；首轮 `F-01`～`F-05` 全部已闭环）。** 首轮五项发现（`F-01`～`F-05`）经源码逐行审计、全部 Rust/Python 单测（含 4 项新增回归用例）及私有 `Xvfb :177` 实机重放确认闭环；但独立复审在 `desktop_grid.rs:239-251`（`find_best_fallback_key`）中发现一处字符串解析缺陷，并在 `Xvfb :177` 真窗实测复现：**窗口缩放（`1280×800 → 1100×700`）后点击「整理桌面」，桌面可见对象数直接归零（`visible: 5 → 0, staged: 0`），按 `Esc` 放弃后仍保持 `visible: 0`**，直接违反 AC-01（换屏/缩放不丢对象）与 AC-02（取消零副作用）。修复极局部（`LayoutKey::decode` 去前缀 + `enter_edit` 不预改 `self.doc`），补齐单测与真窗回归即可进入第三轮收口。

---

## R2-A. 冻结基线与制品核验

- **批准计划快照**：共享主检出 `auto-os` `main@7444df4`（`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`），仅只读检查未触碰主检出。
- **实施专树与 `reviewed_commit`（冻结不变）**：
  - `auto-os`（`plan-118-dev`）：`40d0f2c29f8c2652bc151ef640933bfa7bb0f7ab`（clean；本复审记录单独 doc-only 追加提交）
  - `auto-ui`（`os-118-dev`）：`58536c2fdc5108498b6be88e2d07dc53c53c3ba8`（clean）
- **重签候选目录核验（`/home/zpm/autostack/plan-artifacts/plan-118/target/debug`）**：
  - `ui-desktop` SHA-256：`38a662a49728bc3490933bd2915558895eed0fbf229ae6f8bde4ed8b9bb0ae68`（与 `ace-candidate.json` 一致，PASS）
  - `auto-ui-tool` SHA-256：`fe3402580482921742b4fd8326eebfc772859a7f43b81b0bc131db114cdd361f`（与 `ace-candidate.json` 一致，PASS）
  - `auto` SHA-256：`5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`（与 `ace-candidate.json` 一致，PASS）
- **仓规与健康检查**：
  - `.autoos/specs.json` 零写入（`auto-os` 与 `auto-ui` 全范围 diff 核验 PASS）。
  - `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**。
  - 机器占用检查：运行前 `ps -ef` 确认无竞争编译/测试进程（idle）。

---

## R2-B. 首轮发现（F-01～F-05）闭环对账

| 发现 | 违反的不变量 | 适用路径 / 消费者 / 状态 | 本轮修复与永久用例 | 当前结论 / 残留缺口 |
|---|---|---|---|---|
| `F-01` | 真桌面渲染与命中须消费 `DesktopGridState` 单源（AC-01/04/05） | `desktop_host.rs::desktop_surface_snapshot`、`view_desktop`、`desktop_grid.rs::build_surface_cells` / `desktop_objects_view` / `overlay_view` | `desktop_surface_snapshot()` 改为单源消费 `self.grid.build_surface_cells(&self.registry)`（零活渲染旧 storage 读）；`view_desktop()` 挂载多跨度 `desktop_objects_view`（基于 `GridMetrics::physical_rect`）与 `overlay_view`（拖影/整理条/暂存/提示横幅）；新增 `desktop_host::tests::grid_state_live_surface_drag_ghost_showcases_and_context_sync` | **已闭环**（但 `find_best_fallback_key` 引入 `R2-01` 回归） |
| `F-02` | 编辑态实时 6px 拖影、冻结完备、菜单清理、禁双写旧 storage（AC-02） | `desktop_host.rs`（`PointerMoved`、`PointerPressed` Dashboard 分支、`DesktopIconRemove`/`DesktopIconsReset`）、`shell/desktop.at` | `PointerMoved` 实时驱动 `update_drag_pointer` 与拖影/冲突高亮；Dashboard 卡点击补齐 `is_editing()` 冻结；`.EditDesktopBlank` 清 `.menu_id`/`.launching`；`.ActivateApp` 凭 `__editing__` 标志免置 `.launching`；`.MenuRemove`/`.ResetIconsBlank` 改走宿主动词单写 `desktop-layout.json` | **已闭环** |
| `F-03` | 应用/资料橱窗活态接入；拆散不丢暂存成员；只读打开每次复核 `(dev, ino)`（AC-03） | `desktop_layout.rs`（`commit_dissolve`、`resolve_folder_entry_readonly`）、`desktop_grid.rs`（`desktop_objects_view`、`*_live` 方法） | `commit_dissolve()` 将 `preview.staged` 物化至溢出槽位零丢项（单测 `f03_dissolve_on_crowded_grid_preserves_staged_members`）；`resolve_folder_entry_readonly()` 每次复核 `dir_identity(&root)` 拒绝替换目录（`FolderProxyError::IdentityMismatch`，单测 `f03_resolve_folder_entry_rejects_inode_swap`）；活态渲染与 Seam-B 接入 `desktop_objects_view` | **已闭环** |
| `F-04` | 切区/换壁纸联动、并发标量不丢写、双坏降级显式提示、`dashboard.at` 衔接（AC-04/05） | `desktop_workspaces.rs`、`desktop_wallpaper.rs`、`desktop_host.rs`（`poll_appearance`、`dashboard_faces`）、`desktop_layout.rs::merge_disjoint_or_conflict`、`shell/dashboard.at` | 切区/换壁纸/轮询均调用 `sync_context` + `push_desktop_surface`；三路合并补齐 `single_click_open`/`hidden_ids`/`keep_legacy_order_used`（单测 `f04_merge_disjoint_preserves_and_conflicts_top_level_fields`）；`FallbackLegacy` 带 `corrupt_backup` 仅保留只读预演并显示横幅提示；`dashboard_faces` 与 `shell/dashboard.at` 消费迁移跨度 `2`/`3` 及显式空 `enabled` | **已闭环**（`sync_context` 跨输出继承受 `R2-01` 影响） |
| `F-05` | 规范增量符号名、节序与段落归属正确（SD-01～SD-03） | `showdesk-icons.md`、`showdesk-wallpaper.md`、`dashboard.md` | 修正为 `GridMetrics::physical_rect`；`showdesk-wallpaper.md` 归位 SD-05 验证条目；`dashboard.md` 调整为 `SD-05` → `SD-06` | **已闭环**（待 `R2-01` 关闭后同案放行发布） |

---

## R2-C. 第二轮独立实测记录与耗时（全部 ≤10.000 s）

### R2-C.1 套件实测汇总

| 测试模块 / 实际作用域 | 结果与计数 | 准备/编译 | 测试执行 | 总墙钟耗时 |
|---|---|---|---|---|
| `auto-ui-runtime --features linux-x11 --lib desktop_layout` | 7 passed, 0 failed, 1185 filtered | 缓存命中 | 0.08 s | 0.458 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 34 passed, 0 failed, 1158 filtered | 缓存命中 | 0.44 s | 0.799 s |
| `auto-ui-runtime --lib desktop_config` | 30 passed, 0 failed, 1158 filtered | 缓存命中 | 0.28 s | 0.643 s |
| `shell-pack` | 14 passed, 0 failed | 缓存命中 | 0.03 s | 0.480 s |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | ~21.40 s（增量重编） | 1.62 s | 23.018 s |
| `scripts/tests/test_desktop_ux_02.py`（`UI_DESKTOP_BIN`） | 7 passed, 0 failed | 0.000 s | 0.137 s | 0.137 s（最慢用例 `test_v05` 0.079 s） |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.000 s | 0.189 s | 0.189 s（最慢用例 `Assembly` 0.186 s） |
| 私有 `Xvfb :177` 真窗重放（Run 1 基线 / Run 2 幂等+缩放反例 / Run 3 `.bak` 恢复） | Run 1 PASS（`visible=5`、`edit_enter`→`edit_freeze_activate`→`edit_esc_discard`、0 误启）；**Run 2 缩放反例命中 `R2-01`（`1100×700` 下 `edit_enter` 与 `edit_esc_discard` 均 `visible=0, staged=0`）**；Run 3 PASS（`.corrupt.bak` 22 B + `recovered layout from .bak`）；`Xvfb :177` 已干净终止 | 0.800 s | Run1 8.052 s / Run2 8.613 s / Run3 5.009 s | 22.477 s |

### R2-C.2 第二轮新增用例逐项耗时（≤10.000 s 门禁）

| 新增用例 ID | 验证行为与断言（Oracle） | Profile | 实测墙钟耗时 | 门禁 |
|---|---|---|---|---|
| `ui::desktop_layout::tests::f03_dissolve_on_crowded_grid_preserves_staged_members` | 2×2 拥挤网格拆散 6 成员应用橱窗（4 可见 + 2 溢出暂存），扩至 10×4 全找回 6 项 | dev/test | 0.355 s（测试体 0.00 s） | PASS |
| `ui::desktop_layout::tests::f03_resolve_folder_entry_rejects_inode_swap` | 授权目录被同路径新目录替换（inode 变更）后 `resolve_folder_entry_readonly` 返回 `IdentityMismatch` | dev/test | 0.329 s（测试体 0.00 s） | PASS |
| `ui::desktop_layout::tests::f04_merge_disjoint_preserves_and_conflicts_top_level_fields` | 并发无冲突合并 `single_click_open`/`hidden_ids`/`keep_legacy_order_used`，同键并发报 `RevisionConflict` | dev/test | 0.362 s（测试体 0.03 s） | PASS |
| `ui::iced::renderer::desktop_host::tests::grid_state_live_surface_drag_ghost_showcases_and_context_sync` | `build_surface_cells`、5px/6px `update_drag_pointer` 拖影、`remove`/`reset`、活态应用/资料橱窗及 `sync_context` | dev/test | 0.410 s（测试体 0.06 s） | PASS |

---

## R2-D. 第二轮新发现（唯一阻塞项）

### R2-01（Blocker · Repair Regression · AC-01 / AC-02 / AC-04 · T-02 / T-04 / T-05）`find_best_fallback_key` 未剥离 `ws:`/`out:` 前缀且 `enter_edit` 预写 `self.doc`，导致窗口缩放或换屏后进入整理/切区时桌面对象全部消失

- **违反既有契约**：PLAN-118 §5.1 / §5.4 / §7 AC-01（换屏/缩放不丢对象）、AC-02（取消整理零持久副作用）、AC-04（新壁纸或新工作区只继承一次底稿）。
- **代码根因**：
  1. `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_grid.rs:239-251`（`find_best_fallback_key` 第 4 分支）：`LayoutKey::encode()` 格式为 `"{user}|ws:{ws_id}|out:{profile}|{wp_key}"`（`desktop_layout.rs:458-461`），但 `find_best_fallback_key` 分割 `'|'` 后直接执行 `workspace_id: parts[1].parse().unwrap_or(1)`（未剥离 `"ws:"`，`ws >= 2` 恒错回 `1`）与 `output_profile: parts[2].to_string()`（未剥离 `"out:"`）。当 `DesktopLayoutDoc::ensure_sheet()` 再次对返回值调用 `fb.encode()` 时，拼出双重前缀 `"{user}|ws:1|out:out:1280x800@1.00|default"`，在 `self.doc.sheets` 中必然查找失败（`None`），导致插入一张**空布局页**（`placements: []`）。
  2. `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_grid.rs:315-317`（`enter_edit`）：在启动 `EditSession` 之前直接对 `self.doc` 调用 `self.doc.ensure_sheet(&key, fallback.as_ref())`。因此即使用户按 `Esc` 或「取消」放弃本轮整理，该空布局页仍残留在 `self.doc.sheets` 中。
- **真窗复现（私有 `Xvfb :177` Run 2 实测）**：
  - 启动 `1280×800`（`migration_count=1`，`visible=5`）→ X11 `XResizeWindow(wid, 1100, 700)`（日志确认 `shell faces resized to 1100x700`）→ 空白右键点击「整理桌面」→ `[ux-layout]` 实录：
    - `{"action":"edit_enter","ws":1,"wallpaper_key":"default","cols":12,"rows":7,"editing":true,"revision":1,"visible":0,"staged":0,...}`
    - 按 `Esc` 后仍为 `{"action":"edit_esc_discard","ws":1,"wallpaper_key":"default","cols":12,"rows":7,"editing":false,"revision":1,"visible":0,"staged":0,...}`
  - 预期：`visible + staged == 5`（完整继承原 5 个迁移对象），且 `Esc` 后 `self.doc.sheets` 无副作用残留。
- **二轮连续未通过诊断（按 verification-contract.md）**：

| 残留不变量 | 为何前序检查遗漏 | 受影响路径 / 状态 | 最小修复与校验调整 | 当前状态 |
|---|---|---|---|---|
| 跨输出配置（缩放/换屏/改 DPI）首次命中新 `output_profile` 时的单次继承与 `Esc` 零副作用 | 既有单测 `grid_state_live_surface_drag_ghost_showcases_and_context_sync` 与 `run_t05_live_replay.py` 均在固定 `1280×800@1.00` 下执行，仅命中 `find_best_fallback_key` 前 3 分支，未触及第 4 分支（跨 `output_profile` 解析） | `desktop_grid.rs`：`find_best_fallback_key`、`enter_edit`、`sync_context`、`reset_hidden_shortcuts`、`attach_folder_showcase_live` | 1) 在 `desktop_layout.rs` 新增 `LayoutKey::decode(&str) -> Option<LayoutKey>`（严格剥离 `"ws:"` 与 `"out:"`）供 `find_best_fallback_key` 复用，并优先匹配同 `ws_id`/`wallpaper_key`；2) `enter_edit()` 仅在克隆草稿上 `ensure_sheet`，不预先修改 `self.doc`；3) 新增跨输出尺寸缩放后 `enter_edit` / `cancel_edit` / `sync_context` 单测与 Xvfb 缩放对照重放 | 阻塞（待返修） |

---

## R2-E. 后续流转建议

- **共享计划状态更新（由协调者在 `auto-os` `main` 登记）**：维持/退回 `status: executing`，仅重开受 `R2-01` 影响的 `T-02`（或 `T-04`/`T-05`，`T-01`/`T-03` 可保持完成，或仅重开 `T-05` + 受影响项），在 §9 登记本轮 `stage: review` `verdict: needs_fix` 回执并指向本文件。
- **第三轮聚焦复审范围**：修复 `R2-01` 并重签候选二进制后，第三轮仅需复验 `R2-01` 代码修复、新增 `LayoutKey::decode` 与缩放继承单测、`desktop_host` / `desktop_layout` 套件及 `Xvfb :177` 含缩放反例重放即可直接放行进入 `T-07 merge`。


---

# PLAN-118 r2 · 第三轮返修后的 Linux 独立正式复审（第 3 次 / Final Pass）

2026-12-27 · 第 3 次 · `review_scope: final` · `verdict: pass` · [计划](../plans/archive/118-desktop-ux-02-grid-migration.md) · [实施报告](../reports/plan-118.md)

**结论：`pass`（Spark Linux ARM64 r2 范围内正式通过，放行至 `T-07 merge` 收口）。** 第二轮唯一阻塞项 `R2-01` 已在 `auto-ui@1308cc1b` / `auto-os@a3657d0` 中根修闭环：新增 `LayoutKey::decode` 严格剥离 `ws:`/`out:` 前缀并供 `find_best_fallback_key` 复用，同时将 `enter_edit` 改为在克隆草稿上调用 `ensure_sheet`（`EditSession::start_with_draft`）确保取消整理零副作用；私有 `Xvfb :177` 原反例（`1280×800 → 1100×700` 缩放后右键「整理桌面」→ `Esc`）复测确认 `visible=5, staged=0` 全程保持（从第二轮的 `0` 恢复至预期 `5`），全部 AC-01～AC-05 / V-01～V-05 与 SD-01～SD-03 满足批准的 `plan_revision: 2` 契约。Windows x64 共享窗验收按 r2 约定继续移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows。

---

## R3-A. 冻结基线与重签制品核验

- **批准计划快照**：共享主检出 `auto-os` `main@8cca3af`（`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`），只读核验未修改主检出。
- **实施专树与 `reviewed_commit`（冻结不变）**：
  - `auto-os`（`plan-118-dev`）：`a3657d0bc7987826adeb0e6ee7574274238835b1`（clean；本复审结论单独 doc-only 追加提交）
  - `auto-ui`（`os-118-dev`）：`1308cc1b676489d5d6053b8781b68be4df033997`（clean）
- **重签候选目录核验（`/home/zpm/autostack/plan-artifacts/plan-118/target/debug`）**：
  - `ui-desktop` SHA-256：`43b502d3bc6695db88010e4aae697f797f67fb4351de023d2eca6835020f2e35`（与 `ace-candidate.json` 一致，PASS）
  - `auto-ui-tool` SHA-256：`35275046c447a255026ca2723035b6de4e9515912e4548a4eb7f17a3ef1cd9ff`（与 `ace-candidate.json` 一致，PASS）
  - `auto` SHA-256：`5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`（与 `ace-candidate.json` 一致，PASS）

---

## R3-B. `R2-01` 闭环验证与聚焦复测结果

| 发现 | 修复锚点 | 复验结果 |
|---|---|---|
| `R2-01` | `desktop_layout.rs::LayoutKey::decode` + `EditSession::start_with_draft`、`desktop_grid.rs::find_best_fallback_key` + `enter_edit`、单测 `r2_01_layout_key_decode_roundtrip` 与 `grid_state_live_surface_drag_ghost_showcases_and_context_sync` 扩展 | **CLOSED**：`1280×800 → 1100×700` 真窗缩放后 `edit_enter` 与 `edit_esc_discard` 均实录 `cols:12, rows:7, visible:5, staged:0`；`cancel_edit` 后 `doc.sheets` 零变更 |

### R3-B.1 本轮实际运行测试与耗时（全部 ≤10.000 s）

| 测试模块 / 用例 | 结果与计数 | 实测墙钟耗时 | 备注 / 复用未受影响证据 |
|---|---|---|---|
| `auto-ui-runtime --features linux-x11 --lib desktop_layout` | 8 passed, 0 failed, 1185 filtered | 0.365 s（测试体 0.05 s） | 含新增 `r2_01_layout_key_decode_roundtrip`（0.320 s wall / 0.00 s test，≤10 s PASS） |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 34 passed, 0 failed, 1159 filtered | 0.741 s（测试体 0.42 s） | 含扩展 `grid_state_live_surface_drag_ghost_showcases_and_context_sync`（0.328 s wall / 0.06 s test，≤10 s PASS） |
| `scripts/tests/test_desktop_ux_02.py`（`UI_DESKTOP_BIN`） | 7 passed, 0 failed | 0.137 s（最慢用例 0.081 s） | 无隐式编译，全用例 ≤10 s PASS |
| `scripts/tests/test_desktop_ux_01.py` | 11 passed, 0 failed | 0.176 s（最慢用例 0.173 s） | 回归保护 PASS |
| 私有 `Xvfb :177` 三轮真窗重放（含 `1100×700` 缩放反例） | **3/3 全通过**（Run1 8.655 s `visible=5`；Run2 7.408 s 幂等 `migration_count=1` + 缩放 `1100×700` 后 `edit_enter` / `edit_esc_discard` 均 `visible=5, staged=0`；Run3 5.616 s `.bak` 自愈 + `.corrupt.bak` 22 B；`Xvfb :177` 干净终止） | 22.482 s | 全程单一顶层共享窗 `0x400002 'AutoOS Desktop'`，0 业务误启 |
| 复用未受影响的第二轮证据（`desktop_config` 30/30、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1、`verify-app-links.py --metadata-only` 26/26） | 已复用（第三轮 diff 仅触及 `desktop_layout.rs`、`desktop_grid.rs`、`desktop_host.rs` 测试与 `docs/reports/plan-118.md`，未改 `shell/*.at`、`desktop_config` 或子模块） | 复用 R2 冻结结果 | 边界正当 |

---

## R3-C. 规范增量与待收口门禁（交 `T-07 merge`）

- **冻结文档增量（批准随 `T-07 merge` 发布）**：
  - `SD-01`：`docs/specs/shell/showdesk-icons.md`（`## SD-05`，已修正 `GridMetrics::physical_rect`）
  - `SD-02`：`docs/specs/shell/showdesk-wallpaper.md`（`## SD-06`，已归位 SD-05 验证条目）
  - `SD-03`：`docs/specs/shell/dashboard.md`（`## SD-06`，已调整为 `SD-05` → `SD-06`）
  - `supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`（均无 `.autoos/specs.json` 写入）。
- **待 `T-07 merge` 收口门禁**：合入 `auto-ui` (`os-118-dev@1308cc1b`) 与 `auto-os` (`plan-118-dev` 含本复审文档提交)、组合与新鲜度终核、更新 `docs/roadmaps/autoos-desktop-experience.md#ux-02` 状态/限制与报告链接、归档 PLAN-118 并清理 `.wt/os-118` 专树。
- **已知范围外移交项**：Windows x64 共享窗（125%/175%、`scripts/desktop.ps1`、`--strict-shell`、Narrator）按 r2 移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)；组件活视图与系统岛移交 [PLAN-119](../plans/archive/119-desktop-ux-03-widgets-island.md)。
