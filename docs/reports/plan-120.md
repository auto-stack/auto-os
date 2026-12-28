# [PLAN-120] UX-04 · 虚拟桌面、窗口管理与切换动效 — 实施与验收报告（R2 返修）

- **计划版本**：`plan_revision: 2`（r2 平台分工：Spark Linux ARM64 共享桌面窗口全量首验，Windows x64 共享窗与高刷/性能补验统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows）
- **日期**：2026-12-28（R2 闭环首轮独立复审 `F-01`～`F-05`）
- **实施专树**：`/home/zpm/autostack/.wt/os-120/`
  - `auto-os` 分支 `plan-120-dev`（基线 `main@274adbd`）
  - `auto-ui` 分支 `os-120-dev`（基线 `master@cec66c54`）
  - 只读兄弟仓：`auto-lang@46dc107c17`、`auto-man@599270e`、`auto-down@ec81459`、`auto-parser@216385f`、`auto-web@f5ea253`、`auto-tools@339b0b4`、`auto-get@0b49579`、`auto-jade@3a63e03`、`auto-lookup@536787c`
- **隔离产物根**：`/home/zpm/autostack/plan-artifacts/plan-120/`（已在 `.retention/policy.json` 登记）

---

## 1. 候选二进制与组合体检（R2）

### 1.1 已核候选目录（`/home/zpm/autostack/plan-artifacts/plan-120/target/debug`）

经 `ui-desktop --ace-stamp-candidate` 生成 `ace-candidate.json`（格式 v1，PLAN-064/B-HOST-I）：

| 制品 | 宿主/引擎分类 | BLAKE3 | SHA-256 |
| --- | --- | --- | --- |
| `ui-desktop` | AutoOS 宿主 | `74a6315e82ad7bd5c4f6b02ecdef1996a7d9e2d97e4f9d0348e23faa0243cb36` | `e2a651a447f5f4f2c785c4e44488f55281d10265ca084d980583f81fc1076da2` |
| `auto-ui-tool` | AutoUI 引擎 | `69268faaa088db31a3afa4d733531a5c9758a7810a04de748a982e57060795bb` | `ca35fdaf5a8949c85dd2363ca6696a39e17e4ef0c660432356a5dfff26da8da1` |
| `auto` | AutoMan CLI (`599270e`) | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

### 1.2 组合与源码一致性体检

- `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**
- `crates/shell-pack/src/lib.rs` 同步：`regen_shell_pack` 重生成并由 `test_shell_pack_lib_freshness` 验证 **1/1 PASS**。

---

## 2. 首轮独立复审发现（F-01～F-05）返修闭环表

| 编号 | 级别 | R2 修复内容与验证证据 |
| --- | --- | --- |
| **F-01** | Blocker | 1) `Workspaces::from_registry()` 按持久化真实工作区 ID 匹配 `active_workspace_id`（移除 `clamp(1, count)`），单测 `r2_non_contiguous_ws_maximized_dblclick_grab_restore_and_switcher_guards` 与 `Xvfb :182` Run 3 实测预写非连续 `[id=3]` 文件冷启直接落位 `"ws":3,"count":1`；2) 删除非空工作区拆为两步：`request_delete_workspace(id)` 挂起 `pending_delete`（记录目标区与窗口清单），显式调用 `confirm_delete_workspace()` / `cancel_delete_workspace()`，活跃区变化后调用 `sync_active_workspace_context()` 同步网格、小组件与背景面，并在 `shell/shell.at` 新增「确认迁移删除」「取消删除」按钮及 `workspace_icon` / `workspace_reorder` / `workspace_skip_onboarding` 动词；3) `sync_shell_projection` 指纹 `fp` 并入 `ux04_workspaces.doc.revision` 与 `pending_delete.is_some()`，确保改名/调序/删区确认即时推至 Shell；4) 宿主接入 `capture_live_session_windows()`（`cleanup_processes` + `session_save`）与 `restore_session_item()`（`session_restore`）。 |
| **F-02** | Blocker | 1) `window_mru()` 包含当前区及 `all_workspaces` 存活窗（含最小化窗），使切换器可恢复最小化目标；`project_window()` 输出文档名与未保存 `●` 标志；2) `summon_switcher()` 冻结 `(slot -> generation)` 映射表 `switcher_gens` 并禁止私密窗缩略图；`finish_switcher()` 核验 `generation`、`workspace == current || all_workspaces` 及 `!has_trusted_modal()`，过期代次零副作用拒收；3) `launch_or_activate_mode()` 接线 `activate_new`（多实例新开）与 `activate_move`（单实例显式移至此区）；4) 接线 `close_slot_checked()` 未保存关闭拦截与 `has_trusted_modal()` 换焦拦截，并同步更新 `shell/switcher.at`。 |
| **F-03** | Blocker | 1) `desktop_rq.rs` 引入 `Capture::PendingGrabRestore(slot, sx, sy)`：最大化/吸附窗标题栏左键按下 0 px 不缩小，单击松手保持最大化，450 ms 内双击干净切换最大化/还原，拖拽位移 `>= 6 px` 才触发 `grab_restore_rect()` 抓点还原；2) `cancel_capture()` 清空 `self.snap_preview = None`；3) `DesktopHostState` 接线 `handle_swipe_gesture()`（消费 `Workspaces.swipe`）与 `launcher_search: LauncherSearchEngine`（由真实 `self.registry` 中英文元数据装配并响应 `launcher_search` 动词）。 |
| **F-04** | Blocker | 1) 移除 `host/desktop/src/desktop_ux04.rs` 人工 `wrapping_add` 空循环桩，CLI `--ux04-op v04_switch_metrics_and_cull_compare` 仅作 `TransitionState` 与采样校验器确定性合同审计；2) `DesktopHostMsg::Tick` 实时推进 `transition.advance(dt_ms)` / `complete_callback(tid)` / `degrade_step()`，并输出真实 `[ux-motion]` `frame_present`（`t_input_ms`, `t_present_ms`, `frame_interval_ms`）与 `target_key_ready`（`t_input_ms`, `t_target_key_ready_ms`）；3) `run_t05_live_replay.py` 升级为真实双 ACE 窗口（`011-calculator` + `012-clock`）四轮实机重放（含 `AUTO_OS_RQ_NO_CULL=1` 对照、非连续 `[id=3]` 重启与无插桩复测）。 |
| **F-05** | Medium | 同步核实 `showdesk-ux-polish.md`（SD-01）、`rqhost-assembly-and-fidelity.md`（SD-02）与本报告全部指标及边界声明，杜绝将模拟循环宣称为 60 Hz 实机门禁。 |

---

## 3. V-01～V-04 自动化与实机多窗证据（R2）

### 3.1 单元测试与回归套件（全部 `--offline --locked`，零测试内隐式编译）

| 套件 | 命令摘要 | 结果 | 用时 |
| --- | --- | --- | --- |
| AutoUI `desktop_ux04` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_ux04 -- --test-threads=1` | 4/4 PASS | 0.01 s |
| AutoUI `desktop_host` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host -- --test-threads=1` | 38/38 PASS | 0.48 s |
| AutoUI `desktop_widgets` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_widgets -- --test-threads=1` | 5/5 PASS | 0.02 s |
| AutoUI `desktop_layout` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_layout -- --test-threads=1` | 8/8 PASS | 0.06 s |
| AutoUI `shell-pack` | `cargo test --manifest-path crates/shell-pack/Cargo.toml -- --test-threads=1` | 14/14 PASS | 0.05 s |
| AutoUI `shell-pack` 新鲜度 | `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1/1 PASS | 1.68 s |
| UX-04 Python 端到端 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_04.py -v` | 5/5 PASS | 0.035 s |
| UX-03 / 02 / 01 回归保护 | `test_desktop_ux_03/02/01.py -v` | 6/6, 7/7, 11/11 PASS | 0.156 / 0.146 / 0.198 s |

### 3.2 真实双 ACE 窗口私有 `Xvfb :182` 四轮实测（`plan-artifacts/plan-120/live-replay-summary.json`）

在隔离 `HOME` / `XDG_RUNTIME_DIR` / `AUTO_DESKTOP_WORKSPACES_FILE` / `AUTO_DESKTOP_LAYOUT_FILE` 与私有显示 `Xvfb :182`（1280×800×24）上使用已签录 R2 候选启动真实双 ACE 窗口（`011-calculator` + `012-clock`）：

| 实测轮次 | 启动配置与样本 | 单共享窗 | 实测 `input → present` P50 / P95 (ms) | 实测 `confirm → key_ready` P50 / P95 (ms) | 关键验收结论 |
| --- | --- | --- | --- | --- | --- |
| **Run 1（裁剪开启）** | `--ace-launch 011-calculator,012-clock` + `AUTO_OS_RQ_METRICS=1 AUTO_OS_UX_TRACE=1`（14 次 `frame_present` + 10 次 `target_key_ready`） | `0x400002 'AutoOS Desktop' 1280x800+0+0` | `0.477 / 15.841`（≤ 50 ms PASS） | `46.039 / 54.636`（≤ 120 ms PASS） | 双窗首帧接入、切换器 `Esc` 取消与 `Enter` 提交、跨区移窗与显示桌面往返全绿，落盘 2 个工作区 |
| **Run 2（关闭裁剪对照）** | `--ace-launch 011-calculator,012-clock` + `AUTO_OS_RQ_METRICS=1 AUTO_OS_RQ_NO_CULL=1` | `0x400002 'AutoOS Desktop' 1280x800+0+0` | `0.444 / 1.037`（≤ 50 ms PASS） | `48.257 / 50.332`（≤ 120 ms PASS） | 同版关闭裁剪对照稳定，冷启重载 2 个工作区并直切 `ws: 2` |
| **Run 3（F-01 反例）** | 预写非连续工作区 `[id=3, name="专注区"]`、`active_workspace_id: 3` | 单窗启动 | — | — | 首条 `[ux-state]` 实测 `"ws":3,"count":1`（彻底闭环 F-01） |
| **Run 4（无插桩复测）** | `bash scripts/desktop.sh iced --candidate-dir ...`（零 metrics/trace 环境变量） | `0x400002 'AutoOS Desktop' 1280x800+0+0` | — | — | `Ctrl+Alt+Left` 正常回切 `ws: 1` 并落盘 `active_workspace_id: 1` |

---

## 4. 已知限制与后续交接

- **高刷（120 Hz）、4/8 窗长压与 Windows x64 验收**：Spark Linux `Xvfb :182` 虚拟显示无 120 Hz 物理高刷屏，本轮实机数据基于 60 Hz 虚拟呈现与双 ACE 窗口（`011-calculator` + `012-clock`）；120 Hz 实体高刷、4/8 窗高并发压测及 Windows x64 共享窗性能复验按 `plan_revision: 2` 统一标为待验并移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。
- **Launcher 子模块边界**：`apps/auto-launcher` 为 `apps.pins.json` 锁定的独立应用子模块，本案遵循跨仓禁令未修改其子模块指针，已在宿主 `DesktopHostState.launcher_search` 基于真实注册表中英文元数据接线检索/动作/设置项/多实例门控与冷启动合并。
- **分区免打扰送达与自有会话 Super 键**：本案向 [PLAN-121](../plans/archive/121-desktop-ux-05-notifications-acs.md) 交付分区 `dnd_pref` 偏好键；Aunix 独立会话下的 `Super` 键接管由 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md) 组合实测。
- **组合债 `DEBTS.md#ace-desktop-interactions`**：维持 `open` 至 PLAN-124 总验收后裁决。
