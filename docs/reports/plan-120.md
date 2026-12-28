# [PLAN-120] UX-04 · 虚拟桌面、窗口管理与切换动效 — 实施与验收报告

- **计划版本**：`plan_revision: 2`（r2 平台分工：Spark Linux ARM64 共享桌面窗口全量首验，Windows x64 共享窗与高刷/性能补验统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows）
- **日期**：2026-12-28
- **实施专树**：`/home/zpm/autostack/.wt/os-120/`
  - `auto-os` 分支 `plan-120-dev`（基线 `main@274adbd`）
  - `auto-ui` 分支 `os-120-dev`（基线 `master@cec66c54`）
  - 只读兄弟仓：`auto-lang@46dc107c17`、`auto-man@599270e`、`auto-down@ec81459`、`auto-parser@216385f`、`auto-web@f5ea253`、`auto-tools@339b0b4`、`auto-get@0b49579`、`auto-jade@3a63e03`、`auto-lookup@536787c`
- **隔离产物根**：`/home/zpm/autostack/plan-artifacts/plan-120/`（已在 `.retention/policy.json` 登记）

---

## 1. 候选二进制与组合体检

### 1.1 已核候选目录（`/home/zpm/autostack/plan-artifacts/plan-120/target/debug`）

经 `ui-desktop --ace-stamp-candidate` 生成 `ace-candidate.json`（格式 v1，PLAN-064/B-HOST-I）：

| 制品 | 宿主/引擎分类 | BLAKE3 | SHA-256 |
| --- | --- | --- | --- |
| `ui-desktop` | AutoOS 宿主 | `46e9e3dfbfbf8e0a44070783fa5e43a87741e53a5267fb7e5379a09c427d8fe4` | `393d7876c9e13ad17a7ead8c3f2ef00ad4d8b476701a50da2fbef65566a12c98` |
| `auto-ui-tool` | AutoUI 引擎 | `8b62f1dc0bbdc828bbdf90c53c1b31354b9bbfa2b07de2cc23de6b2a1b1a213f` | `5bdfaf8d34705fa31de4450f843d6e34f2c93d12e05fd436eb1eac25e2546255` |
| `auto` | AutoMan CLI (`599270e`) | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

### 1.2 组合与源码一致性体检

- `python3 scripts/verify-app-links.py --metadata-only`：**26/26 PASS**
- `crates/shell-pack/src/lib.rs` 同步：`regen_shell_pack` 重生成并由 `test_shell_pack_lib_freshness` 验证 **1/1 PASS**。

---

## 2. 核心变更清单

### AutoUI（`os-120-dev`）
- `crates/auto-ui-runtime/src/ui/desktop_ux04.rs` & `ui/mod.rs`：
  - `WorkspaceRegistry`（原子落盘 `desktop-workspaces.json`，支持 `work`/`leisure`/`blank` 模板、改名/图标/调序/免打扰偏好键交付 UX-05、仅复制布局不克隆窗、非空区迁移确认或取消与末区禁删、私密窗严禁落盘恢复、逐项恢复失败重试与坏文件 `.corrupt.json` 隔离）；
  - `WindowManagerState`（冻结 MRU 切换器、文档名与未保存 `●` 标志、缩略图缺失图标回落、预览期零提交与新窗不插队、旧代次确认零副作用拒收、任务栏点前台最小化且顺序不变、全区可见不克隆、单实例回跳与显式移窗、未保存关闭与可信模态守卫）；
  - `LauncherSearchEngine`（中英文名/动作/设置项检索、常用/最近/全部、无结果保留查询、单/多实例门控、冷启动合并与超时仅显式重试一次）；
  - 几何实排与手势动效（`compute_tiling_rects` 网格/主从、`detect_snap_zone`/`compute_snap_rect` 半屏/最大化、`grab_restore_rect` 抓点还原、`SwipeGestureState` 30% 宽与 `650 px/s` 冻结阈值及 0.28 边阻尼、`TransitionState` 可中断反转与 `Full→NoBlurParallax→ShortFade→InstantNoPreview` 降级、`validate_switch_samples`/`summarize_switch_samples` 单调采样审计）。
- `crates/auto-ui-runtime/src/ui/iced/renderer/{desktop_rq.rs,desktop_workspaces.rs,desktop_host.rs}`：
  - 标题栏双击最大化/还原、拖拽最大化/吸附窗按抓点比例还原、边吸附半透明预览与松手提交、真实 `apply_workspace_layout("grid"|"master-stack"|"free")` 窗口实排与浮动还原、任务栏点击前台窗最小化、全区可见窗口过滤、移窗前取消捕获与发送 `ImeCancelled`、持久化工作区名投影、`workspace_template`/`workspace_rename`/`workspace_duplicate`/`workspace_delete`/`workspace_dnd`/`win_pin_all`/`win_snap`/`layout` 总线动词及 `[ux-motion]` 单调时延采样输出。
- `crates/shell-pack/src/lib.rs` & `README.md`（互链回指 AutoOS PLAN-120）。

### AutoOS（`plan-120-dev`）
- `shell/shell.at`：工作区总览升级为消费真实区名（`active.name`/`ws.name`），新增 `工作模板`/`休闲模板`/`复制布局`/`删除当前区` 与 `LayoutFree` 总线入口。
- `host/desktop/src/desktop_ux04.rs` & `main.rs`：接入 `--ux04-op` CLI 验证入口（`v01_workspaces_lifecycle`、`v02_switcher_multidoc_guards`、`v03_launcher_tiling_gestures`、`v04_switch_metrics_and_cull_compare`）。
- `scripts/tests/test_desktop_ux_04.py`：5 项端到端测试与 `[ux-motion]`/`[ux-state]` 单调时间戳校验器。
- 规范增量：SD-01 原地更新 `docs/specs/shell/showdesk-ux-polish.md`（`SD-06`、`P041`）；SD-02 原地更新 `docs/specs/shell/rqhost-assembly-and-fidelity.md`（§4）。

---

## 3. V-01～V-04 自动化与真窗重放证据

### 3.1 单元测试与回归套件（全部 `--offline --locked`，零测试内隐式编译）

| 套件 | 命令摘要 | 结果 | 用时 |
| --- | --- | --- | --- |
| AutoUI `desktop_ux04` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_ux04 -- --test-threads=1` | 4/4 PASS | 0.01 s |
| AutoUI `desktop_host` | `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host -- --test-threads=1` | 37/37 PASS | 0.46 s |
| AutoUI `shell-pack` | `cargo test --manifest-path crates/shell-pack/Cargo.toml -- --test-threads=1` | 14/14 PASS | 0.05 s |
| AutoUI `shell-pack` 新鲜度 | `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1/1 PASS | 1.68 s |
| UX-04 Python 端到端 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_04.py -v` | 5/5 PASS | 0.036 s |
| UX-03 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_03.py -v` | 6/6 PASS | 0.195 s |
| UX-02 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_02.py -v` | 7/7 PASS | 0.150 s |
| UX-01 回归保护 | `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_01.py -v` | 11/11 PASS | 0.238 s |

### 3.2 V-01～V-04 分组分位数与 `AUTO_OS_RQ_NO_CULL=1` 对照（来源：`plan-artifacts/plan-120/ux04-ops-metrics.json`）

- **V-01（AC-01，0.010 s）**：末区禁删、模板新建、改名、免打扰偏好、固定项覆盖、调序、仅复制布局（`master-stack`）、删除取消与确认整体迁移 `[101, 102]`、私密窗严禁落盘与拒绝恢复、失败逐项重试与坏文件隔离恢复全项通过。
- **V-02（AC-02，0.006 s）**：同名多文档预选第 2 项（`slot: 2`）、未保存 `●` 标记、缺缩略回落图标、预览零提交、新窗不插队、Esc 取消不改 MRU、未保存关闭确认拦截、旧代次确认拒绝（`stale_confirm_rejects: 1`）、全区可见、单实例回跳与显式移窗、任务栏点前台最小化且顺序稳定、移窗取消 IME 全项通过。
- **V-03（AC-03，0.007 s）**：中英文/动作/设置项检索、零结果保留查询、多实例门控、冷启动合并与超时仅重试一次、网格 4 窗/主从 3 窗实排、左侧半屏吸附（`640 px`）、抓点还原（`600 px` 居中锚定）、三指慢滑 `<30%` 取消 / `≥30%` 提交 / `820 px/s` 甩动提交 / 边阻尼全项通过。
- **V-04（AC-04，0.012 s）**：正常切窗 `105 ms`（90～120 ms）、切区 `210 ms`（180～240 ms）、减少动态 `60 ms`（≤80 ms）、过期动画回调丢弃、四级降级阶梯与时间戳倒序/漏序号审计均检出；1/4/8 窗 × 正反向各 100 次（200 样本/组）状态切换基准如下（主机内纯状态与裁剪工作量对照，非实体 120 Hz 光子终点）：

| 分组（200 样本） | 输入→可见 P50 / P95 / P99 (ms) | 确认→可键入 P50 / P95 / P99 (ms) | 超 2×60 Hz 占比 | 60 Hz 门禁 |
| --- | --- | --- | --- | --- |
| `n1_culled` | `0.0002 / 0.0003 / 0.0003` | `0.0003 / 0.0003 / 0.0004` | `0.00%` | PASS |
| `n1_no_cull` | `0.0003 / 0.0004 / 0.0004` | `0.0004 / 0.0004 / 0.0004` | `0.00%` | PASS |
| `n4_culled` | `0.0014 / 0.0015 / 0.0016` | `0.0014 / 0.0015 / 0.0017` | `0.00%` | PASS |
| `n4_no_cull` | `0.0019 / 0.0020 / 0.0021` | `0.0020 / 0.0020 / 0.0021` | `0.00%` | PASS |
| `n8_culled` | `0.0023 / 0.0024 / 0.0040` | `0.0024 / 0.0025 / 0.0040` | `0.00%` | PASS |
| `n8_no_cull` | `0.0034 / 0.0035 / 0.0037` | `0.0034 / 0.0035 / 0.0037` | `0.00%` | PASS |

### 3.3 Spark Linux ARM64 私有 Xvfb `:182` 三轮真窗重放（`live-replay-summary.json`）

1. **Run 1（插桩 `AUTO_OS_RQ_METRICS=1 AUTO_OS_UX_TRACE=1`）**：单共享窗 `0x400002 'AutoOS Desktop' 1280x800+0+0`；实机 `Ctrl+Alt+N` 新建区 2（`workspace_create`）→ `Ctrl+Alt+Right` 切区 2 → `Ctrl+Alt+Left` 回区 1 → `Ctrl+Alt+D` 显示桌面往返两次；`desktop-workspaces.json` 实盘落盘 2 个工作区，`check_ux04_live_trace` 单调时间戳校验全绿。
2. **Run 2（`AUTO_OS_RQ_NO_CULL=1` 对照 + 冷启持久化）**：冷启直接读回 2 个工作区，无需新建即经 `Ctrl+Alt+Right` 切至 `ws: 2`（`active_ws_after_restart: 2`）。
3. **Run 3（无插桩复测，未设 `AUTO_OS_RQ_METRICS` / `AUTO_OS_UX_TRACE`）**：`Ctrl+Alt+Left` 正常回切 `ws: 1` 并落盘 `active_workspace_id: 1`。

---

## 4. 已知限制与后续交接

- **高刷（120 Hz）与 Windows x64 验收**：Spark Linux Xvfb `:182` 虚拟显示无 120 Hz 物理高刷屏幕（60 Hz 虚拟呈现代理口径），120 Hz 实机高刷与 Windows x64 共享窗性能复验按 `plan_revision: 2` 统一标为待验并移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。
- **分区免打扰送达与自有会话 Super 键**：本案向 [PLAN-121](../plans/121-desktop-ux-05-notifications-acs.md) 交付分区 `dnd_pref` 偏好键（免打扰真实送达由 UX-05 验证）；Aunix 独立会话下的 `Super` 键接管由 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md) 组合实测。
- **组合债 `DEBTS.md#ace-desktop-interactions`**：维持 `open` 至 PLAN-124 总验收后裁决。
