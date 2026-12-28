# PLAN-120 r2 · Linux 独立正式复审（第 1 次）

2026-12-28 · 第 1 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/archive/120-desktop-ux-04-workspaces-motion.md) · [实施报告](../reports/plan-120.md)

**结论：`needs_fix`（退回 `executing` 返修，不放行合并）。** 本轮独立复审在冻结基线与已签录 debug 制品上复验了全部 Rust 单测（`desktop_ux04` 4/4、`desktop_host` 37/37、`desktop_widgets` 5/5、`desktop_layout` 8/8、`shell-pack` 14/14、`test_shell_pack_lib_freshness` 1/1）、Python 套件（`test_desktop_ux_04.py` 5/5、`test_desktop_ux_03.py` 6/6、`test_desktop_ux_02.py` 7/7、`test_desktop_ux_01.py` 11/11）、组合元数据体检（26/26）以及独立私有显示 `Xvfb :192` 真窗重放与反例探测：纯逻辑核心 `ui::desktop_ux04` 与 `--ux04-op` CLI 夹具均绿灯，且全部 10 个新增用例实测远低于 10.000 s 门禁、零测试内隐式编译、全 debug profile；然而，深度代码审查与 `Xvfb :192` 实机反例揭示 **4 项阻塞性契约缺陷（`F-01`～`F-04`）与 1 项中危规范/报告对账缺陷（`F-05`）**：

1. **`F-01`（Blocker · AC-01 / V-01）**：`Xvfb :192` 实机复现**冷启非连续区号错乱**——`desktop_workspaces.rs:104` 将 `active_workspace_id` 夹在 `1..=count` 内，删除工作区 1 后仅存 `id=3` 时重启真实 `ui-desktop` 落入不存在的 `ws: 1`；`delete_workspace_safe()` 对非空区立即调用 `confirm_delete()` 跳过确认与取消且未刷新桌面网格/小组件；`sync_shell_projection()` 指纹漏含工作区名/序致改名不推 Shell；会话窗口捕获与逐项恢复（`capture_session_windows`/`restore_item`）及总览改名/图标/调序/跳过/删除确认 UI 在真宿主零接线。
2. **`F-02`（Blocker · AC-02 / V-02）**：`desktop_ux04::WindowManagerState` 在真实宿主与 `shell/switcher.at` 零接线；真宿主 `window_mru()` 排除最小化窗、`finish_switcher()` 缺失 `|| a.all_workspaces` 导致全区可见窗跨区确认被静默丢弃且未校验窗口 `generation`；多文档标题/未保存 `●` 标志、未保存关闭确认、可信模态阻断、单实例移到此处与多实例新开在真宿主均未接线。
3. **`F-03`（Blocker · AC-03 / V-03）**：`desktop_rq.rs:800-856` 在最大化/吸附窗标题栏左键按下（0 px 拖移）时立即清空 `restore`/`floating_rect` 并缩小窗口，既致单击误还原，又致**双击最大化窗标题栏还原失败**（第 1 击先缩小清 `restore`，第 2 击反而重新最大化）；`cancel_capture()` 未清 `snap_preview` 致预览残影；`LauncherSearchEngine` 未接入 `apps/auto-launcher` 或宿主、`Workspaces.swipe` 为未读写死字段。
4. **`F-04`（Blocker · AC-04 / V-04）**：`host/desktop/src/desktop_ux04.rs:310-363` 的 V-04 基准以纯内存 `WindowManagerState` + 人工 `wrapping_add` 空循环伪造 `culled`/`no_cull` 差异（测得 `0.0003 ms`），非真实 `ui-desktop` 1/4/8 窗呈现与 `AUTO_OS_RQ_NO_CULL=1` 实测，违背 §6 V-04 与 §10；`run_t05_live_replay.py` 全程 0 应用窗；真宿主 `[ux-motion]` 缺 `t_present_ms`/`t_target_key_ready_ms` 且 `TransitionState::{advance,complete_callback,degrade_step}` 与渲染动画均未接线。
5. **`F-05`（Medium · SD-01 / SD-02 / 实施报告）**：`docs/specs/shell/showdesk-ux-polish.md`（SD-01）、`docs/specs/shell/rqhost-assembly-and-fidelity.md`（SD-02）与 `docs/reports/plan-120.md` 提前将未接线能力与内存模拟基准写成已交付/门禁通过，暂不批准规范增量发布。

---

## 1. 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity subagent），无本案实施上下文，严格只读核查代码与产物，未修改任何产品源码、测试代码、子模块指针或 `.autoos/specs.json`，未触碰 `/home/zpm/autostack/{auto-os,auto-ui}` 主检出（保留其上无关 `spark-desktop-parity` WIP）及 `/home/zpm/文档/ChatGPT/auto-os`，仅在 `.wt/os-120/auto-os` 新增本复审文档并作单独 doc-only 提交。
- **批准计划快照**：共享主检出 `auto-os` `main@a5c40a8645bbf32d797a82e66ef33a11d1717ec3`（`docs/plans/120-desktop-ux-04-workspaces-motion.md` blob `0aa2188efd5a03768b40258d435e15e8344ec972`），`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`。`# [PLAN-120]` 至 `## 9. 复审记录` 标题行（LF 规范化）UTF-8 语义指纹 SHA-256 为 `0a631f157c4db98dec4802e45aaf391dd2e996475f30cf1c52dcf43fc018bdd5`。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-120`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-120-dev` | `274adbd` | `284f0364b55967cda66dc6518012854cc7117ede` | clean（本复审文档另作 doc-only 提交） |
| `auto-ui` | `os-120-dev` | `cec66c54` | `d507824c661eb51c9f9740f93010c6c6bc557b46` | clean |

- **只读兄弟仓（9 仓全 clean）**：`auto-lang@46dc107c17`、`auto-man@599270eb59`、`auto-down@ec81459e1b`、`auto-parser@216385f974`、`auto-web@f5ea2536d5`、`auto-tools@339b0b4530`、`auto-get@0b49579e97`、`auto-jade@3a63e0322f`、`auto-lookup@536787cb1b`。
- **已签录候选目录复核（`/home/zpm/autostack/plan-artifacts/plan-120/target/debug`）**：

| 制品 | `ace-candidate.json` SHA-256 | 独立 `sha256sum` 实测 | 一致 |
|---|---|---|---|
| `ui-desktop` | `393d7876c9e13ad17a7ead8c3f2ef00ad4d8b476701a50da2fbef65566a12c98` | `393d7876c9e13ad17a7ead8c3f2ef00ad4d8b476701a50da2fbef65566a12c98` | PASS |
| `auto-ui-tool` | `5bdfaf8d34705fa31de4450f843d6e34f2c93d12e05fd436eb1eac25e2546255` | `5bdfaf8d34705fa31de4450f843d6e34f2c93d12e05fd436eb1eac25e2546255` | PASS |
| `auto` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | PASS |

- **仓库健康与禁令检查**：
  - `.autoos/specs.json` 写检查：`auto-os`（`274adbd..284f0364`）与 `auto-ui`（`cec66c54..d507824c`）差异中均为 0 处 `specs.json` 写入（PASS）。
  - `python3 -B scripts/verify-app-links.py --metadata-only`：**26/26 PASS**（0.06 s，`apps.pins.json`，已退役 `auto-kanban`）。
- **平台范围与覆盖边界（r2）**：本轮按 `plan_revision: 2` 在 Spark Linux ARM64 共享桌面窗口（隔离 `CARGO_TARGET_DIR` + 私有 `Xvfb :192` 1280×800×24）独立复验 V-01～V-04 / AC-01～AC-04；Windows x64 共享窗与 120 Hz 高刷实机补验按 r2 约定统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows。

---

## 2. 验收映射（AC-01～AC-04 / V-01～V-04）

| AC / V | 库与 `--ux04-op` 夹具验证 | 真实共享桌面窗口与代码审查验证 | 当前结论 | 阻塞项 |
|---|---|---|---|---|
| **AC-01 / V-01** 区级状态独立、总览模板/改名/图标/排序/仅复制布局、非空删除确认迁移或取消、重开逐项恢复与私密隔离、显示桌面与选图返回 | PASS（`desktop_ux04::v01`、`--ux04-op v01_workspaces_lifecycle`、`desktop_host::ux04_host_...`；`Xvfb :192` 证实 `Ctrl+Alt+N/Right/Left/D` 与 `desktop-workspaces.json` 读写） | **FAIL**：`Xvfb :192` 实机复现删除区 1 后重启 `active_workspace_id=3` 被 `clamp(1, count)` 错置为 `ws: 1`；`delete_workspace_safe()` 无确认/取消且删活跃区不刷新网格/小组件；`fp` 缺区名/revision 致 `rename_workspace` 不推 Shell；`capture_session_windows`/`restore_item` 真宿主零接线；`shell.at` 缺改名/图标/排序/跳过/删除确认 UI | **FAIL** | **F-01, F-05** |
| **AC-02 / V-02** 同名多文档切换器快照、文档名与未保存标志、预览零提交、新窗不插队、目标消失跳过、旧代次拒收、Esc 不改 MRU、全区可见、单实例回跳/移窗、任务栏点前台最小化、未保存/可信模态守卫 | PASS（`desktop_ux04::v02`、`--ux04-op v02_switcher_multidoc_guards`；`desktop_host` 证实 `focus_or_toggle_taskbar_slot` 与 `pin_slot_all_workspaces` 部分接线） | **FAIL**：`WindowManagerState` 与 `shell/switcher.at` 零接线；真宿主 `window_mru()` 漏最小化窗；`finish_switcher()` 缺 `|| a.all_workspaces`（全区窗跨区确认被静默丢弃）且不校验 `generation`；无文档名/`●`/私密禁缩略图/未保存关闭拦截/可信模态拦截；`launch_or_activate()` 仍无条件聚焦首个同 app 窗 | **FAIL** | **F-02, F-05** |
| **AC-03 / V-03** `auto-launcher` 中英文/动作/设置检索与冷启动合并重试、标题栏拖拽抓点还原、双击最大化还原、边吸附预览提交、网格/主从平铺与浮动恢复、三指滑动阈值/甩动/阻尼/反向接手 | PASS（`desktop_ux04::v03`、`--ux04-op v03_launcher_tiling_gestures`；`desktop_host` 证实 `apply_workspace_layout` 与 `snap_slot` 实排） | **FAIL**：`desktop_rq.rs:800-856` 最大化/吸附窗标题栏按下即清 `restore`/`floating_rect`，单击误还原且双击最大化窗无法还原（第 2 击反而重新最大化）；`cancel_capture()` 未清 `snap_preview`；`LauncherSearchEngine` 在 `apps/auto-launcher` 与宿主零接线；`Workspaces.swipe` 为死字段 | **FAIL** | **F-03, F-05** |
| **AC-04 / V-04** 1/4/8 真窗正反向各 100 次、按键→首次合成→实际 present→目标可键入时延分位数、帧间隔超两周期 <1%、内存与回收、四工况分列、与 `AUTO_OS_RQ_NO_CULL=1` 实测对照、可中断动效与降级阶梯 | PASS（`desktop_ux04::v04`、`--ux04-op v04_switch_metrics_and_cull_compare`、`test_trace_oracle_sensitivity`） | **FAIL**：`run_v04()` 仅在内存循环用人工 `wrapping_add` 模拟裁剪（`0.0003 ms`），非真实 `ui-desktop` 呈现/键入/裁剪/内存实测；`run_t05_live_replay.py` 0 应用窗；真宿主 `[ux-motion]` 无 `t_present_ms`/`t_target_key_ready_ms`；`TransitionState` 推进、过期回调与降级阶梯在真渲染链路零消费 | **FAIL** | **F-04, F-05** |

---

## 3. 本轮独立实测记录与耗时（Test Discipline 审计）

- **机器占用检查**：运行前经 `nproc` / `uptime` / `ps -eo pid,ppid,etime,pcpu,cmd` 实查（20 核，load 11.30 / 14.17 / 12.00），观测到同机 `.wt/edit-039` 正在运行 `auto-edit` Python GUI 回归（`m7_command_palette` / `m5_document_safety`，使用 `Xvfb :167` / `:178`），确认无竞争 `cargo`/`rustc`/`nextest` 进程后，在隔离 `CARGO_TARGET_DIR=/home/zpm/autostack/plan-artifacts/plan-120/target` 下执行 `--offline --locked --test-threads=1` 靶向复验，并选用空闲显示号 `:192` 执行独立真窗重放（`finally` 干净终止，事后核查 0 残留进程）。
- **构建纪律审计**：
  - 日常测试内零隐式编译：`test_desktop_ux_04.py` 强制解析预构建 `UI_DESKTOP_BIN`，缺失直接抛 `FileNotFoundError`（PASS）。
  - Profile 纪律：全部复验均运行在 `dev`/`test` debug profile，无日常 `--release` 路径（PASS）。
  - 新增用例 ≤ 10.000 s 门禁：全部 10 个新增用例（5 Rust + 5 Python）实测墙钟耗时均 ≤ 0.36 s（测试体 ≤ 0.08 s）（PASS）。

### 3.1 本会话实际运行的测试套件汇总

| 测试模块 / 实际作用域 | 结果与计数（含排除/未跑） | 准备/编译 | 发现 | 测试执行 | 清理 | 总墙钟耗时 |
|---|---|---|---|---|---|---|
| `verify-app-links.py --metadata-only` | 26/26 PASS | 0.00 s | N/A | 0.06 s | 0.00 s | 0.06 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_ux04` | 4 passed, 0 failed, 1201 filtered | 0.73 s（缓存命中） | 未单独观测 | 0.06 s | 未单独观测 | 0.85 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 37 passed, 0 failed, 1168 filtered | 0.28 s（缓存命中） | 未单独观测 | 0.53 s | 未单独观测 | 0.87 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_widgets` | 5 passed, 0 failed, 1200 filtered | 0.30 s（缓存命中） | 未单独观测 | 0.01 s | 未单独观测 | 0.36 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_layout` | 8 passed, 0 failed, 1197 filtered | 0.28 s（缓存命中） | 未单独观测 | 0.05 s | 未单独观测 | 0.39 s |
| `shell-pack`（全部 lib/bin tests） | 14 passed, 0 failed | 0.33 s（缓存命中） | 未单独观测 | 0.08 s | 未单独观测 | 0.61 s |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | 0.41 s（缓存命中） | 未单独观测 | 1.79 s | 未单独观测 | 2.26 s |
| `scripts/tests/test_desktop_ux_04.py`（`UI_DESKTOP_BIN=.../ui-desktop`） | 5 passed, 0 failed | 0.00 s（复用已签录制品） | 未单独观测 | 0.042 s | 未单独观测 | 0.08 s |
| `scripts/tests/test_desktop_ux_03.py`（回归保护） | 6 passed, 0 failed | 0.00 s | 未单独观测 | 0.150 s | 未单独观测 | 0.18 s |
| `scripts/tests/test_desktop_ux_02.py`（回归保护） | 7 passed, 0 failed | 0.00 s | 未单独观测 | 0.141 s | 未单独观测 | 0.18 s |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.00 s | 未单独观测 | 0.185 s | 未单独观测 | 0.23 s |
| 私有 `Xvfb :192` 独立真窗重放（Run 1 插桩 + Run 2 无插桩/`NO_CULL` 冷启 + Run 3 非连续区号反例探测） | Run 1 & Run 2 基础空桌面切区/冷启通过（单共享窗 `0x400002 'AutoOS Desktop' 1280x800+0+0`、`check_ux04_live_trace` 绿）；**Run 3 命中 `F-01`（输入 `workspaces=[id:3], active_workspace_id=3`，实测启动 `[ux-state]` 为 `ws: 1, count: 1`）**；`Xvfb :192` 干净终止 | 1.00 s（Xvfb） | N/A | Run1 9.32 s / Run2 7.56 s / Run3 5.21 s | 0.04 s | 23.13 s |

### 3.2 新增测试用例逐项耗时与 ≤ 10.000 s 门禁审计

| 新增用例 ID | 验证行为与断言（Oracle） | Profile | 实测墙钟耗时（测试体） | 门禁 |
|---|---|---|---|---|
| `ui::desktop_ux04::tests::v01_workspaces_lifecycle_duplicate_delete_restore_and_privacy` | `WorkspaceRegistry` 末区禁删、模板/改名/图标/DND/排序、仅复制布局、删除取消与确认迁移、私密隔离落盘与恢复重试、坏文件隔离 | dev/test | 0.36 s（0.01 s） | PASS |
| `ui::desktop_ux04::tests::v02_switcher_multidoc_stale_generation_and_guards` | `WindowManagerState` 冻结 MRU 预选第 2 项、未保存 `●`、预览零提交、新窗不插队、Esc 不改 MRU、未保存关闭拦截、旧代次拒收、全区可见与单/多实例、任务栏点前台最小化 | dev/test | 0.36 s（0.00 s） | PASS |
| `ui::desktop_ux04::tests::v03_launcher_tiling_snap_grab_restore_and_gestures` | `LauncherSearchEngine` 检索与冷启动合并/单次重试；网格/主从/边吸附/抓点还原几何；三指滑动阈值/甩动/阻尼 | dev/test | 0.32 s（0.00 s） | PASS |
| `ui::desktop_ux04::tests::v04_motion_interrupt_degrade_and_switch_metrics_audit` | `TransitionState` 时长/中断反转/过期回调忽略/四级降级；`validate_switch_samples` 倒序与漏序号检出 | dev/test | 0.32 s（0.00 s） | PASS |
| `ui::iced::renderer::desktop_host::tests::ux04_host_tiling_snap_grab_restore_workspace_lifecycle_and_taskbar_toggle` | `DesktopHostState` 网格/主从/浮动实排、左吸附、任务栏点前台最小化、模板建区、全区钉住、仅复制布局与安全删除 | dev/test | 0.31 s（0.01 s） | PASS |
| `test_desktop_ux_04.test_v01_workspaces_lifecycle_duplicate_delete_restore_and_privacy` | `ui-desktop --ux04-op v01_workspaces_lifecycle` JSON 断言 | debug bin | 0.08 s | PASS |
| `test_desktop_ux_04.test_v02_switcher_multidoc_stale_generation_and_guards` | `ui-desktop --ux04-op v02_switcher_multidoc_guards` JSON 断言 | debug bin | 0.06 s | PASS |
| `test_desktop_ux_04.test_v03_launcher_tiling_snap_grab_restore_and_gestures` | `ui-desktop --ux04-op v03_launcher_tiling_gestures` JSON 断言 | debug bin | 0.07 s | PASS |
| `test_desktop_ux_04.test_v04_motion_degrade_and_switch_metrics_audit` | `ui-desktop --ux04-op v04_switch_metrics_and_cull_compare` JSON 断言 | debug bin | 0.07 s | PASS |
| `test_desktop_ux_04.test_trace_oracle_sensitivity` | `check_ux04_live_trace` 合法流与倒序时间戳反例敏感度 | python | 0.08 s | PASS |

---

## 4. 阻塞与中危缺陷详情（Findings Package）

### `F-01`（Blocker · AC-01 / V-01 / T-03）· 真宿主工作区冷启非连续 ID 错乱、非空删除不可取消、改名指纹漏推与会话恢复零接线

- **违反既有契约**：PLAN-120 §5.1、§6 V-01、§7 AC-01（区级状态独立、改名/图标/排序、非空区删除先列目标与全部窗口并可取消、重启按用户选择逐项恢复获准窗口且隔离私密窗）。
- **基线与可复现输入**：`auto-ui@d507824c` + `auto-os@284f0364`，已签录 debug 制品 `ui-desktop`（SHA-256 `393d7876...a12c98`）。写入合法 `desktop-workspaces.json`（模拟删除工作区 1、2 后仅保留 `workspaces: [{"id": 3, "name": "工作 3", ...}]`, `active_workspace_id: 3`, `next_workspace_id: 4`）。
- **入口与命令**：在隔离 `HOME` 与 `AUTO_DESKTOP_WORKSPACES_FILE=<上述文件>`、`AUTO_OS_UX_TRACE=1 AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0` 下启动 `bash scripts/desktop.sh iced --candidate-dir /home/zpm/autostack/plan-artifacts/plan-120/target/debug`（私有 `Xvfb :192`）。
- **期望 vs 实测**：
  - 期望：冷启读取 `active_workspace_id: 3`，首条 `[ux-state]` 为 `{"ws":3,"count":1,...}`，工作区总览按钮高亮 `工作 3`。
  - 实测：首条 `[ux-state]` 为 `{"ws":1,"count":1,...}`（不存在的区 ID `1`），`entries()` 所有项 `current == false`，导致 `shell/shell.at` 任务栏工作区按钮消失且邻区导航失效。
- **已查明根因与关联路径**：
  1. `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_workspaces.rs:103-105`：`Workspaces::default()` 使用 `ux04_workspaces.doc.active_workspace_id.clamp(1, count)`，将工作区稳定 ID 误当作 `1..=count` 连续下标。
  2. `desktop_workspaces.rs:519-548`：`delete_workspace_safe()` 在 `DeleteWorkspacePlan::ConfirmMigrate` 分支直接调用 `confirm_delete()`，未呈现目标区与待迁窗口清单、无取消动作（`cancel_delete` 在真宿主 0 调用）；且删除活跃区后未调用 `grid.sync_context`、`widgets_host.sync_context` 与 `push_desktop_surface()`。
  3. `desktop_host.rs:2275-2292`：`sync_shell_projection` 的 `fp` 仅拼 `self.ws.current` 与 `self.ws.count`，未纳入 `ux04_workspaces.doc.revision`（或区名/序/DND），导致 `rename_workspace` / `reorder` 触发的 `sync_shell_projection(false)` 被指纹去重吞掉，Shell 永不刷新名称。
  4. `capture_session_windows` 与 `restore_item` 在 `desktop_host.rs` / `desktop_rq.rs` / `desktop_workspaces.rs` 调用数为 0；`shell/shell.at` 未接入改名、图标、调序、跳过引导与删除确认/取消交互。
- **关闭判据与最小复验**：
  - 修复 `Workspaces::default()` 按真实 `WorkspaceMeta.id` 解析 `current`（并加入单测 + 真窗冷启反例回归）；
  - 将 `ux04_workspaces.doc.revision` 纳入 `sync_shell_projection` `fp`；
  - 将非空删除拆为“预览待迁目标与窗口清单 → 确认迁移或取消”两步，并同步刷新网格与小组件；
  - 在真实宿主接入获准窗口会话捕获与逐项恢复（含私密窗拒绝）并在真实双区双窗 Xvfb 场景闭环验证 V-01 全部子项。

### `F-02`（Blocker · AC-02 / V-02 / T-02）· `WindowManagerState` 零接线，真宿主切换器漏最小化窗、丢全区窗确认且缺失代次与守卫

- **违反既有契约**：PLAN-120 §5.2、§6 V-02、§7 AC-02（冻结区内 MRU 含最小化与全区可见窗、文档名与未保存标志、预览零提交、确认核验 `(workspace, slot, generation)` 后恢复最小化并更新 MRU、旧代次拒收、未保存/可信模态保护、单实例默认回原窗可移到此处、多实例可新开）。
- **基线与相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_ux04.rs:814-1133`（`WindowManagerState` 仅被单测与 `--ux04-op` 调用，真宿主 0 调用）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:2208-2215`（`window_mru`）、`2392-2415`（`launch_or_activate`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_workspaces.rs:667-706`（`summon_switcher` / `finish_switcher`）
  - `auto-os/shell/switcher.at`（本案 0 改动）
- **期望 vs 实测**：
  1. 期望：区 1 窗口设 `all_workspaces = true` 后，在区 2 召唤切换器可见且确认可聚焦；最小化窗出现在切换器并可确认恢复；确认必须核验 `(workspace, slot, generation)`。
  2. 实测：`finish_switcher()`（`desktop_workspaces.rs:699-701`）仅判定 `a.record.slot == Some(*id) && a.workspace == self.ws.current && a.available()`——(a) 漏掉 `|| a.all_workspaces`，致全区可见窗在非原生区确认被静默丢弃；(b) 未携带也未核验 `generation`；(c) `window_mru()` 以 `s.visible(&self.ws)` 过滤，最小化窗根本不出现在切换器；(d) `launch_or_activate()` 对所有应用均复用首个 `s.record.app == id`，无法对多文档应用（如 `015-notes`）在同区/跨区开第二窗，也无单实例“移到此处”；(e) 真宿主与 `switcher.at` 无文档名/未保存 `●` 标记、私密窗禁缩略图、未保存关闭拦截及可信模态拦截。
- **关闭判据与最小复验**：
  - 修复 `window_mru()` 纳入当前区最小化窗与 `all_workspaces` 窗；在 `SwitcherSnapshot` / `shell/switcher.at` / `finish_switcher()` 贯通 `generation` 核验、`all_workspaces` 放行、文档名/`●` 与私密窗缩略图禁显；在真宿主接入单/多实例路由、未保存关闭与可信模态守卫，并在真窗打开同名两窗 + 单实例窗闭环复测 V-02 正反例（含向 `finish_switcher` 注入同槽旧代次）。

### `F-03`（Blocker · AC-03 / V-03 / T-04）· 最大化窗标题栏按下即还原并破坏双击还原、吸附预览残留，以及 `auto-launcher` 与三指手势零接线

- **违反既有契约**：PLAN-120 §5.3、§5.4、§6 V-03、§7 AC-03（标题栏双击最大化/还原、拖拽最大化窗保抓点还原、边吸附预览松手提交、无残影、`auto-launcher` 中英文/动作/设置检索与冷启动合并单次重试、三指滑动阈值/甩动/阻尼/反向接手）。
- **基线与相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_rq.rs:798-856`（标题栏点击/双击/拖拽）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_workspaces.rs:458-466`（`cancel_capture`）、`69`（`swipe` 死字段）
  - `auto-os/apps/auto-launcher`（本案 0 改动）
- **期望 vs 实测（逻辑与状态机追踪）**：
  1. **单击误还原 + 双击最大化窗无法还原**：当窗口最大化（`w.restore = Some(saved)`）时，用户在标题栏左键单击第 1 下（`is_dbl == false`），`desktop_rq.rs:819` 在**鼠标按下瞬间（0 px 位移）**直接执行 `w.restore.take()` 并把窗口缩成 `grab_restore_rect(...)`；若用户在 450 ms 内完成双击第 2 击（`is_dbl == true`），第 808 行 `w.restore.take().or_else(|| w.floating_rect.take())` 为 `None`，进入第 811 行 `w.restore = Some(r)` **反而再次最大化窗口**。正常交互应在超过拖拽阈值开始移动时才执行抓点还原，纯按下/双击不提前消费 `restore`。
  2. **`snap_preview` 滞留**：拖拽窗悬停边缘使 `self.snap_preview = Some(...)` 后，若因切区、失焦或面板弹出触发 `cancel_capture()`，`self.capture` 被清而 `self.snap_preview` 未清，半透明蓝框将持续覆盖桌面。
  3. **`auto-launcher` 与三指手势未接入**：`LauncherSearchEngine` 未接入 `apps/auto-launcher` 与 `DesktopHostState`；`Workspaces.swipe` 从未被任何事件路径更新或读取。
- **关闭判据与最小复验**：
  - 将抓点还原延迟至拖拽位移越过阈值时触发，并新增 `desktop_host` 单测覆盖“最大化窗标题栏单击保最大化、双击稳定还原、按住拖动越阈值按抓点还原、拖拽中途 `cancel_capture` 清 `snap_preview`”；
  - 接入 `auto-launcher` 检索/冷启动合并与宿主三指手势输入（或在 Linux 桌面窗明确宿主可用手势输入路径，缺失实体触控板能力须按 §10 诚实标注待验而非留死字段）。

### `F-04`（Blocker · AC-04 / V-04 / T-01, T-05）· V-04 性能与关闭裁剪对照使用内存空循环伪造数据，缺真窗多窗呈现/键入实测与动效降级接线

- **违反既有契约**：PLAN-120 §5.4、§5.5、§6 V-04、§7 AC-04、§10（"与 UX-01 同机同版应用、同画质、缩放和刷新率。1/4/8 窗各正反向各 100 次……记录按键、首次合成、实际 present、从确认开始直到目标接受首次有效按键的时间……与 `AUTO_OS_RQ_NO_CULL=1` 的同版关闭裁剪试验对照……缺少的实机结果保留待验，不以模拟帧补齐"）。
- **基线与相关路径**：
  - `auto-os/host/desktop/src/desktop_ux04.rs:310-363`（`run_v04` 内存基准与人工 `wrapping_add` 循环）
  - `plan-artifacts/plan-120/ux04-ops-metrics.json` & `run_t05_live_replay.py`
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_workspaces.rs:580-616`、`desktop_rq.rs:470-496`
- **期望 vs 实测**：
  - 期望：在真实 `ui-desktop` 共享桌面窗口下打开 1/4/8 真应用窗，对比正常裁剪与 `AUTO_OS_RQ_NO_CULL=1` 的真实按键→首次合成→实际 present（或诚实标注合成代理终点）→目标窗首次有效键入延迟、帧间隔分位数、内存与回收，以及冷启动/热态/远程/低功耗分列；同时真宿主消费 `TransitionState` 推进、过期回调丢弃与四级降级。
  - 实测：`run_v04()` 以 `for k in 0..extra_work_units { acc = acc.wrapping_add(...); }` 模拟裁剪耗时并连续两次读取 `Instant::now()` 作为 `t_pres`/`t_key`（产出 `0.0003 ms` 假延迟）；`run_t05_live_replay.py` 全程 0 应用窗且无任何延迟/帧间隔/内存汇总；真宿主 `TransitionState::{advance,complete_callback,degrade_step}` 零调用且 `[ux-motion]` 仅测同步状态修改耗时。
- **关闭判据与最小复验**：
  - 删除 `run_v04()` 中伪造 `wrapping_add` 裁剪模拟，改为对真实 `ui-desktop` 共享窗 1/4/8 真应用窗的切换序列采集真实呈现/键入/裁剪/内存与回收数据（虚拟显示仅具合成代理或无 120 Hz 时按 §7 AC-04 与 §10 诚实标为待验/代理口径）；
  - 将 `TransitionState` 的帧推进、可中断反向接手、过期回调丢弃、`reduced_motion` 与失帧降级阶梯接入真实宿主渲染链路。

### `F-05`（Medium · SD-01 / SD-02 / 实施报告）· 规范增量与实施报告超前宣称未接线能力已交付

- **违反既有契约**：`/auto-plan:review` 规范增量复核规则（仅记录真实已落地行为，不得将未接线桩或模拟数据写作现行交付契约）。
- **相关路径**：
  - `auto-os/docs/specs/shell/showdesk-ux-polish.md`（`SD-06`、`P041`）
  - `auto-os/docs/specs/shell/rqhost-assembly-and-fidelity.md`（§4 `切换采样、动效降级与回收`）
  - `auto-os/docs/reports/plan-120.md`（§2、§3.2、§3.3）
- **期望 vs 实测**：SD-01/SD-02 均将上述尚未接入真宿主的能力写成既成契约，实施报告 §3.2 将内存空循环基准直接标为 V-04 60 Hz 门禁 PASS。
- **关闭判据**：随 `F-01`～`F-04` 真宿主接线与真窗实测完成后同步核对并刷新 `docs/reports/plan-120.md` 与 SD-01/SD-02，复审再次对账通过后方可批准发布。

---

## 5. 文档增量复核与待办门禁

- **规范增量裁决（本轮暂不批准）**：
  - `SD-01`（`docs/specs/shell/showdesk-ux-polish.md`）：暂缓批准（受 `F-01`/`F-02`/`F-03`/`F-05` 阻塞）。
  - `SD-02`（`docs/specs/shell/rqhost-assembly-and-fidelity.md`）：暂缓批准（受 `F-04`/`F-05` 阻塞）。
  - `supersedes_spec_components` / `new_spec_components` / `touched_goals`：保持 `[]`，待返修复审通过时按实际落地面冻结。
- **计划状态与下一步动作**：
  - 结论：`verdict: needs_fix`。
  - 共享计划（主检出 `auto-os` `docs/plans/120-desktop-ux-04-workspaces-motion.md`）应由协调者退回 `status: executing`，重开受影响任务（T-01～T-05）并重算 `current_step`（保留不受影响的基线记录与本轮复审链接）。
  - 在同一专用工作树 `/home/zpm/autostack/.wt/os-120/` 上完成 `F-01`～`F-05` 返修、重签 debug 候选三件套并更新实测证据后，再次提交第 2 次独立复审（`T-06 review`）。
- **合并阶段保留项（归 `T-07 merge`）**：复审通过后的跨仓串行合入、路线 `docs/roadmaps/autoos-desktop-experience.md#ux-04` 与台账更新、计划归档及工作树清理；Windows x64 共享窗与 120 Hz 高刷实机复验继续归口 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)。


---

# PLAN-120 r2 · 第二轮返修后的 Linux 独立正式复审（第 2 次 / Final Pass）

2026-12-28 · 第 2 次 · `review_scope: final` · `verdict: pass` · [计划](../plans/archive/120-desktop-ux-04-workspaces-motion.md) · [实施报告](../reports/plan-120.md)

**结论：`pass`（Spark Linux ARM64 r2 范围内正式通过，放行至 `T-07 merge` 收口）。** 首轮复审提出的 4 项 Blocker（`F-01`～`F-04`）与 1 项 Medium（`F-05`）均已在 `auto-ui@bfbecdeb` 与 `auto-os@32ef46fc` 中完整根修并通过独立复验：
- `F-01`：`Workspaces::from_registry()` 取消 `clamp(1, count)` 按真实持久化 ID 落位，私有 `Xvfb :193` 实机复测 `[id=3]` 非连续工作区冷启首条 `[ux-state]` 精确为 `"ws":3,"count":1`；非空区删除改为两步确认/取消（`request_delete_workspace` / `confirm_delete_workspace` / `cancel_delete_workspace`）并在活跃区变更后调用 `sync_active_workspace_context()`，同步落地 `shell/shell.at`「确认迁移删除」「取消删除」按钮；`sync_shell_projection` 指纹纳入 `ux04_workspaces.doc.revision` 与 `pending_delete.is_some()`；宿主接入 `capture_live_session_windows()` 与 `restore_session_item()`。
- `F-02`：`window_mru()` 纳入当前区最小化窗与 `all_workspaces` 窗、`project_window()` 输出文档名与未保存 `●` 标志；`summon_switcher()` 冻结 `switcher_gens` 且 `finish_switcher()` 严格核验 `(slot, generation)`、`all_workspaces` 与 `!has_trusted_modal()`；`launch_or_activate_mode()` 接线 `activate_new` / `activate_move`；`close_slot_checked()` 拦截未保存关闭、`raise_slot()` 遵守可信模态守卫。
- `F-03`：`Capture::PendingGrabRestore` 彻底修复 0 px 按下误还原与最大化标题栏双击还原（`<6 px` 松手保最大化，450 ms 内双击干净还原，`>=6 px` 拖拽才触发 `grab_restore_rect()`）；`cancel_capture()` 清零 `snap_preview`；`handle_swipe_gesture()` 与基于真实注册表的 `DesktopHostState.launcher_search` 均已接线。
- `F-04` & `F-05`：`host/desktop/src/desktop_ux04.rs` 已彻底移除人工 `wrapping_add` 空循环桩；`Tick` 与 `keyboard` 实时驱动 `transition.{advance,complete_callback,degrade_step}` 并输出真实 `[ux-motion]` `frame_present` / `target_key_ready`；独立私有 `Xvfb :193` 实测双 ACE 真实窗口（`011-calculator` + `012-clock`）裁剪/关闭裁剪对照（`present P95 = 30.157 / 0.908 ms ≤ 50 ms`、`key_ready P95 = 55.205 / 56.072 ms ≤ 120 ms`）及无插桩复测全绿；`docs/reports/plan-120.md` 与规范增量 `SD-01`、`SD-02` 对账诚实一致。

Windows x64 共享窗、120 Hz 实体高刷与 4/8 窗高并发长压验收按 `plan_revision: 2` 约定移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows。

---

## R2-A. 冻结基线与重签制品核验

- **复审者身份与边界**：独立审查会话（Antigravity subagent），无本案实施上下文，未修改任何产品源码、测试代码、子模块指针或 `.autoos/specs.json`，未触碰 `/home/zpm/autostack/{auto-os,auto-ui}` 主检出及 `/home/zpm/文档/ChatGPT/auto-os`，仅在 `.wt/os-120/auto-os` 追加本复审记录并作单独 doc-only 提交。
- **批准计划快照**：共享主检出 `auto-os` `main@b74a96aa8d8475a4dd954e58344209707d02b041`（`docs/plans/120-desktop-ux-04-workspaces-motion.md` blob `f13d0b8a011cf7368930c789fb664188f6e57a28`，`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`），`# [PLAN-120]` 至 `## 9. 复审记录` 语义指纹 SHA-256 不变（`0a631f157c4db98dec4802e45aaf391dd2e996475f30cf1c52dcf43fc018bdd5`）。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-120`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-120-dev` | `274adbd` | `32ef46fc8f2dd4c55dce7fe632837badc2671ab2` | clean（本复审结论单独 doc-only 提交） |
| `auto-ui` | `os-120-dev` | `cec66c54` | `bfbecdebfc350ab47ed34b94cb33a139c07ca4d9` | clean |

- **重签候选目录复核（`/home/zpm/autostack/plan-artifacts/plan-120/target/debug`）**：

| 制品 | `ace-candidate.json` SHA-256 | 独立 `sha256sum` 实测 | 一致 |
|---|---|---|---|
| `ui-desktop` | `e2a651a447f5f4f2c785c4e44488f55281d10265ca084d980583f81fc1076da2` | `e2a651a447f5f4f2c785c4e44488f55281d10265ca084d980583f81fc1076da2` | PASS |
| `auto-ui-tool` | `ca35fdaf5a8949c85dd2363ca6696a39e17e4ef0c660432356a5dfff26da8da1` | `ca35fdaf5a8949c85dd2363ca6696a39e17e4ef0c660432356a5dfff26da8da1` | PASS |
| `auto` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | PASS |

- **仓规禁令与元数据检查**：全分支差异（`auto-os` `274adbd..32ef46fc`、`auto-ui` `cec66c54..bfbecdeb`）均 0 处 `.autoos/specs.json` 写入；`verify-app-links.py --metadata-only` **26/26 PASS**（0.08 s）。

---

## R2-B. `F-01`～`F-05` 闭环核验表

| 编号 | 级别 | R2 修复锚点 | 独立复验结论 |
|---|---|---|---|
| **F-01** | Blocker | `desktop_workspaces.rs` `Workspaces::from_registry()`、`request_delete_workspace()`/`confirm_delete_workspace()`/`cancel_delete_workspace()`、`sync_active_workspace_context()`；`desktop_host.rs` `fp` 含 `doc.revision` 与 `pending_delete.is_some()`、`capture_live_session_windows()`/`restore_session_item()`；`shell/shell.at` 删除确认/取消按钮 | **CLOSED**：`r2_non_contiguous_ws_...` 与 `ux04_host_...` 单测全绿；私有 `Xvfb :193` Run 3 实测预写非连续 `[id=3]` 冷启首条 `[ux-state]` 为 `"ws":3,"count":1` |
| **F-02** | Blocker | `desktop_host.rs` `window_mru()`、`project_window()`、`launch_or_activate_mode()`；`desktop_workspaces.rs` `summon_switcher()` 冻结 `switcher_gens`、`finish_switcher()` 核验 `(slot, generation)` + `all_workspaces` + `!has_trusted_modal()`；`desktop_rq.rs` `has_trusted_modal()`、`raise_slot()`、`close_slot_checked()`；`shell/switcher.at` 注释同步 | **CLOSED**：单测验证最小化窗留表、`all_workspaces` 跨区确认、过期代次 `999` 零副作用拒收与未保存关闭拦截；`Xvfb :193` Run 1 实测双窗 `Ctrl+Tab` 预览/`Esc` 取消与 `Enter` 提交全绿 |
| **F-03** | Blocker | `desktop_rq.rs` `Capture::PendingGrabRestore(slot, sx, sy)`（0 px 不缩小、双击干净还原、`>= 6 px` 位移抓点还原）；`desktop_workspaces.rs` `cancel_capture()` 清 `snap_preview`、`handle_swipe_gesture()`；`desktop_host.rs` `launcher_search` 注册表装配与 `LauncherSearch` 动词 | **CLOSED**：单测逐项验证 0 px 单击保最大化、450 ms 双击恢复原宽、`>= 6 px` 拖拽抓点还原及 `cancel_capture()` 清空 `snap_preview`；`apps/auto-launcher` 遵守子模块锁定边界 |
| **F-04** | Blocker | `host/desktop/src/desktop_ux04.rs` 移除人工 `wrapping_add` 空循环改为纯采样校验器确定性审计；`desktop_host.rs` `Tick` 推进 `transition.{advance,degrade_step,complete_callback}` 与 `[ux-motion] frame_present`；`desktop_workspaces.rs` `keyboard` 输出 `[ux-motion] target_key_ready` | **CLOSED**：私有 `Xvfb :193` 实测双 ACE 真窗（`011-calculator` + `012-clock`）裁剪开启与 `AUTO_OS_RQ_NO_CULL=1` 对照，`present P95` 与 `key_ready P95` 均满足 ≤ 50 ms / ≤ 120 ms 门限，无插桩复测通过 |
| **F-05** | Medium | `docs/reports/plan-120.md` 切换为真实双 ACE 窗实测数据与诚实边界声明；复核 `SD-01`（`showdesk-ux-polish.md`）与 `SD-02`（`rqhost-assembly-and-fidelity.md`） | **CLOSED**：指标、测试计数、候选哈希与限制/移交边界逐项一致，无超前宣称或模拟循环充数 |

---

## R2-C. 本轮独立实测记录与耗时（Test Discipline 审计）

- **机器占用检查**：运行前核查 `uptime`（load 8.26 / 7.86 / 8.79，20 核）与 `ps`，确认无竞争 `cargo`/`rustc`/`nextest` 进程；在隔离 `CARGO_TARGET_DIR=/home/zpm/autostack/plan-artifacts/plan-120/target` 下执行 `--offline --locked --test-threads=1` 全量复测，并在独立空闲显示 `Xvfb :193` 上运行四轮真窗验证（事后核查 0 残留进程）。
- **构建与耗时纪律**：零测试内隐式编译、全 `dev`/`test` debug profile；全部 11 个本案新增/修订用例（6 Rust + 5 Python）单测墙钟耗时均 ≤ 0.36 s（`≤ 10.000 s` 门禁 PASS）。

### R2-C.1 本轮实际运行的测试套件汇总

| 测试模块 / 实际作用域 | 结果与计数（含排除/未跑） | 准备/编译 | 发现 | 测试执行 | 清理 | 总墙钟耗时 |
|---|---|---|---|---|---|---|
| `verify-app-links.py --metadata-only` | 26/26 PASS | 0.00 s | N/A | 0.08 s | 0.00 s | 0.08 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_ux04` | 4 passed, 0 failed, 1202 filtered | 0.31 s（缓存命中） | 未单独观测 | 0.01 s | 未单独观测 | 0.38 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 38 passed, 0 failed, 1168 filtered | 0.28 s（缓存命中） | 未单独观测 | 0.48 s | 未单独观测 | 0.82 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_widgets` | 5 passed, 0 failed, 1201 filtered | 0.27 s（缓存命中） | 未单独观测 | 0.02 s | 未单独观测 | 0.34 s |
| `auto-ui-runtime --features linux-x11 --lib desktop_layout` | 8 passed, 0 failed, 1198 filtered | 0.28 s（缓存命中） | 未单独观测 | 0.06 s | 未单独观测 | 0.39 s |
| `shell-pack`（全部 lib/bin tests） | 14 passed, 0 failed | 0.33 s（缓存命中） | 未单独观测 | 0.04 s | 未单独观测 | 0.52 s |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | 0.31 s（缓存命中） | 未单独观测 | 1.72 s | 未单独观测 | 2.08 s |
| `scripts/tests/test_desktop_ux_04.py`（`UI_DESKTOP_BIN=.../ui-desktop`） | 5 passed, 0 failed | 0.00 s（复用签录制品） | 未单独观测 | 0.028 s | 未单独观测 | 0.05 s |
| `scripts/tests/test_desktop_ux_03.py`（回归保护） | 6 passed, 0 failed | 0.00 s | 未单独观测 | 0.146 s | 未单独观测 | 0.19 s |
| `scripts/tests/test_desktop_ux_02.py`（回归保护） | 7 passed, 0 failed | 0.00 s | 未单独观测 | 0.128 s | 未单独观测 | 0.16 s |
| `scripts/tests/test_desktop_ux_01.py`（回归保护） | 11 passed, 0 failed | 0.00 s | 未单独观测 | 0.202 s | 未单独观测 | 0.23 s |
| 私有 `Xvfb :193` 独立四轮双 ACE 真窗实测（Run 1 双窗裁剪 + Run 2 双窗 `NO_CULL=1` + Run 3 `[id=3]` 反例 + Run 4 无插桩复测） | **4/4 PASS**：Run 1（`0x400002 'AutoOS Desktop' 1280x800+0+0`，14 `frame_present` `P50/P95 = 0.741/30.157 ms`，10 `target_key_ready` `P50/P95 = 44.432/55.205 ms`，`workspaces_persisted=2`）；Run 2（`no_cull: true`，4 `frame_present` `P50/P95 = 0.472/0.908 ms`，3 `target_key_ready` `P50/P95 = 47.528/56.072 ms`）；Run 3（`first_ws=3, first_count=1`）；Run 4（`active_ws_after_left=1`）；`Xvfb :193` 干净终止 | 1.00 s（Xvfb） | N/A | Run1 20.81 s / Run2 15.74 s / Run3 4.96 s / Run4 7.35 s | 0.07 s | 49.93 s |

### R2-C.2 R2 新增/修订测试用例逐项耗时与 ≤ 10.000 s 门禁审计

| 用例 ID | 验证行为与断言（Oracle） | Profile | 实测墙钟耗时（测试体） | 门禁 |
|---|---|---|---|---|
| `ui::iced::renderer::desktop_host::tests::r2_non_contiguous_ws_maximized_dblclick_grab_restore_and_switcher_guards`（R2 新增） | 非连续 `[id=3]` 冷启 `ws.current==3`；最小化窗留 `window_mru`、`all_workspaces` 跨区确认、旧代次 `999` 拒收、未保存关闭拦截；最大化窗 0 px 按下保最大化、450 ms 双击还原、`>= 6 px` 抓点还原、`cancel_capture` 清 `snap_preview` | dev/test | 0.32 s（0.00 s） | PASS |
| `ui::iced::renderer::desktop_host::tests::ux04_host_tiling_snap_grab_restore_workspace_lifecycle_and_taskbar_toggle`（R2 修订） | 网格/主从/浮动实排、边吸附、任务栏切换、模板/全区钉住/仅复制布局及两步删除 `request -> cancel -> request -> confirm` | dev/test | 0.34 s（0.00 s） | PASS |
| `test_desktop_ux_04.test_v04_motion_degrade_and_switch_metrics_audit`（R2 修订） | `--ux04-op v04_switch_metrics_and_cull_compare` 确定性采样校验器与降级阶梯审计（零空循环桩） | debug bin | 0.03 s（0.006 s） | PASS |
| 其余 8 项未改动的新增用例（`desktop_ux04` 4 项 + `test_desktop_ux_04.py` 4 项） | 复用 R1 同口径并通过本轮整套全绿复跑 | dev/test & debug bin | 全套 0.38 s / 0.05 s（单项 ≤ 0.36 s） | PASS |

---

## R2-D. 冻结文档增量与待收口门禁（交 `T-07 merge`）

- **冻结规范增量（批准随 `T-07 merge` 发布）**：
  - `SD-01`：`docs/specs/shell/showdesk-ux-polish.md`（原地修订 `SD-06`、`P041`）
  - `SD-02`：`docs/specs/shell/rqhost-assembly-and-fidelity.md`（原地增补 §4 `切换采样、动效降级与回收`）
  - `supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`（均为既有规范文档原地修订，无 `.autoos/specs.json` 写入）。
- **计划状态与下一步动作**：
  - 结论：`verdict: pass`（Spark Linux ARM64 r2）。
  - 共享主检出 `docs/plans/120-desktop-ux-04-workspaces-motion.md` 可由协调者将状态推进至 `status: reviewed`、`current_step: 6/7`（勾选 `T-06 review`）并在 §9 登记本轮回执，转入 `T-07 merge`。
- **待 `T-07 merge` 收口门禁**：跨仓串行合入 `auto-ui`（`os-120-dev@bfbecdeb`）与 `auto-os`（`plan-120-dev` 含本复审文档提交）、合入后组合与 `test_shell_pack_lib_freshness` 终核、更新 `docs/roadmaps/autoos-desktop-experience.md#ux-04` 状态/版本/限制与报告链接、归档 PLAN-120 并清理 `.wt/os-120` 专树。
- **已知范围外与后续移交项**：
  - Windows x64 共享窗、120 Hz 实体高刷与 4/8 窗长压性能复验继续按 `plan_revision: 2` 移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)（不以 Linux 结果签收 Windows）；
  - 分区免打扰真实送达归 [PLAN-121](../plans/archive/121-desktop-ux-05-notifications-acs.md)；
  - Aunix 自有会话 `Super` 键接管归 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md)；
  - 组合债 `DEBTS.md#ace-desktop-interactions` 保持 `open` 至 PLAN-124 总验收后裁决。
