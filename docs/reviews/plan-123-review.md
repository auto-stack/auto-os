# PLAN-123 (UX-07) r2 · Linux 独立正式复审（第 2 次 · Final Pass）

2026-12-28 · 第 2 次 · `review_scope: final` · `verdict: pass` · [计划](../plans/archive/123-desktop-ux-07-auto-customization.md) · [实施报告](../reports/plan-123.md)

**结论：`pass`（`status: reviewed`，放行进入 `T-07 merge` 收口）。** 本轮独立复审在 R2 冻结基线与重新签录的 debug 制品上完整复验了第 1 次复审（`13b6801`）提出的全部 3 项阻塞性缺陷（`F-01`、`F-02`、`F-03`），并完整复跑了全部 Rust 单测（`test_shell_pack_lib_freshness` 1/1 零 SKIPPED、`shell-pack` 19/19、`desktop_variants` 4/4、`shell_projection` 9/9、`desktop_host` 43/43）、Python 套件（`test_desktop_ux_07.py` 5/5 与前序回归 `ux-06..01` 40/40）、3 组独立 F-02 语法/类型/空白绕过反例，以及独立私有显示 `Xvfb :199`（1280×800×24）真窗全链路 X11 输入重放与 5 张新鲜截图目视审计：

- **`F-01` 已闭环（AC-01 / §5.1）**：`split_top_bar_dock` 将 `top_inset`/`bottom_inset` 提升至 `68.0px`（与 `variant.json` 的 `64px` 一致），变体切换与启动时 `sync_variant_layout()` 同步更新 `DesktopGridState`（`bar_top=68`）、`push_desktop_surface()` 与 `fit_windows()`；`Xvfb :199` 新鲜截图实证 `011-calculator` 标题栏（`rect=[52.0, 68.0, 392.0, 530.0]`）与 4 个实时小组件完整位于顶栏下方零裁切；`variant_banner_contains()` + `variant_studio_contains()` 命中护栏使点击试用横幅 `[保留]`（`833, 93`）时底层小组件误触事件为 **`widget_leak_events_on_confirm = 0`**；顶栏模式下控制中心正确锚定于右上角顶栏正下方（`Vertical::Top, top=72`）；`shell.at` `Init` 兼容映射 `shell.dock.position=top` 至 `split_top_bar_dock`。
- **`F-02` 已闭环（AC-02 / AC-03 / §5.3）**：`validate_variant_package()` 已接入真实 AutoUI 解析器（`UiParser::parse_domain(&UiDialect)` + `lower_ui`）、空白规范化受禁导入/原始总线策略与全标量类型检查（`int`/`float`/`str`/`bool`）；3 组独立反例（含 R1 原反例 `import   std.fs` + `var x str = 456` + `var b bool = "nope"` + `@@@ TOTALLY_INVALID_AUTO_SYNTAX !!!`、新增 `use   std.net` + `var f float = "nan"`、新增 `SendCmd( "shutdown" )`）在真实 `ui-desktop --internal-variant-preview` 上全部返回 **`admitted: false`** 并输出准确诊断码；`spawn_isolated_preview_child()` 实装父进程超时看门狗与 Linux `/proc/<pid>/status` `VmRSS` 内存上限强杀回收，`test_v03` 实证真实超时强杀与内存超限强杀且 `/proc/<pid>` 零孤儿。
- **`F-03` 已闭环（AC-04 / AC-05 / T-04）**：`VariantTrialManager::load_or_init()` 修复为在 `custom_variants_disabled == true` 时仍保留用户显式确认的受检内置 `split_top_bar_dock`（同时继续阻止未解禁自定义变体），Rust 单测与 `test_v05` 实证通过；控制中心内嵌受信任 **Auto 桌面变体工坊（Variant Studio）** 在 `Xvfb :199` 真窗实测跑通「打开工坊 → `1. 复制内置源码` → `2. 检查源码`（真实 AutoUI 解析通过）→ `3. 隔离预览`（真实子进程 `real_calls=0`）→ `4. 试用 15s`（同 SHA-256 摘要锁）→ `Ctrl+Alt+Shift+R` 安全桌面恢复」，不污染 `apps.pins.json` 锁定的 `apps/auto-os-config` 子模块，边界已在 `SD-02`（`docs/specs/shell/desktop-variants.md`）与 `docs/reports/plan-123.md` 诚实登记。
- **诚实边界与仓规**：零 `.autoos/specs.json` 修改、`shell.at` 双仓逐字节一致、`DEBTS.md#ace-desktop-interactions` 保持 `open`；Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 按 `plan_revision: 2` 诚实移交 `PLAN-124 (UX-08)`，不以 Linux 结果签收 Windows；全部新增用例远低于 `<= 10.000s` 门禁且全为 debug profile。

---

## 1. 冻结基线与独立性（Review #2）

- **复审者身份与边界**：独立审查会话（Antigravity subagent），严格只读审计代码与构建产物，未修改任何源码（`*.rs`、`*.at`、`*.py`、`*.json`）、未触碰 `/home/zpm/autostack/{auto-os,auto-ui}` 主检出（`spark-desktop-parity` WIP）及 `/home/zpm/文档/ChatGPT/auto-os`，未修改 `docs/plans/DEBTS.md#ace-desktop-interactions`（保持 `open`），未执行远端推送；仅在 `.wt/os-123/auto-os` 更新本复审文档作独立 doc-only 提交，并经短命临时 worktree 更新 `auto-os` `main` 共享计划状态。
- **批准计划快照**：`auto-os` `main@405be1fbaaa560943d481da700ea0c7c9d740c08`（`docs/plans/123-desktop-ux-07-auto-customization.md`，`plan_revision: 2`，原 `status: execution_done`，`current_step: 5/7`）。`# [PLAN-123]` 至 `## 9. 复审记录`（LF 规范化）UTF-8 语义指纹 SHA-256 为 `3b6230ca529e4ef8333120c37ac4ce57af632d385595d1596f760afde6581056`（与 R1 批准合同完全一致，无合同漂移）。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-123`） | 分支 | Base | `reviewed_commit` (R2) | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-123-dev` | `ccdf24554679c3dcb89a22581f17814cb558ddfa` | `c2aceb72d05c955f51710325e709f20ecbe5815f` | clean（`apps/auto-notes` 既有子模块脏标非本案改动；本复审文档另作 doc-only 提交） |
| `auto-ui` | `os-123-dev` | `5d435023869c245713a6d2a5d9649904228fedde` | `559e6a047846b052552be1e4cd58752ad2a7f9f5` | clean |

- **复核候选制品（`/home/zpm/autostack/plan-artifacts/plan-123/target/debug`）**：
  - `ui-desktop`: `580185d1de56d16b64cdf8b36b7e0621220b8c9ac652d1e04c22f12025030e5b`
  - `auto-ui-tool`: `ed0780ec3e90c279d6dd96d8ed484214175a652d7aa438c01a8bf33e78349c18`
  - `auto`: `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`
- **仓规与一致性检查**：
  - `.autoos/specs.json` 写检查：`auto-os`（`ccdf245..c2aceb7`）与 `auto-ui`（`5d435023..559e6a04`）均 0 处修改（PASS）。
  - `auto-os/shell/shell.at` 与 `auto-ui/crates/auto-ui-runtime/assets/shell.at` 逐字节一致（`diff -u` 空），`test_shell_pack_lib_freshness` 1/1 PASS 且零 SKIPPED（PASS）。
  - `docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open`（PASS）。

---

## 2. 验收映射（AC-01～AC-05 / V-01～V-05）

| AC / V | R2 验证证据与关键断言 | 结论 |
|---|---|---|
| **AC-01 / V-01** 两套真实受检变体重排、几何/输入一致、主题与用户配置独立、陈旧生成物拒绝 | `test_shell_pack_lib_freshness` 1/1 PASS（`1.82s`，全 5 面解析，零 SKIPPED）；`shell-pack` 19/19 PASS；`desktop_variants::ac01` + `test_v01` 实证 `top_inset=68`/`bottom_inset=68` 与 `stale_generated_artifact` 拒绝；`Xvfb :199` 目视确认 `split_top_bar_dock` 下 `011-calculator` 标题栏（`y=68`、`h=530`）与 4 个小组件零裁切、独立底坞居中、顶栏态控制中心右上锚定、`[保留]` 零穿透（`widget_leak_events=0`）、深色主题不变。 | **PASS** |
| **AC-02 / V-02** 合法 Auto 变体可编译，错误精确定位不扰桌面，未过准入零激活，拒绝 `AUTO_SHELL_PACK` | `desktop_variants::ac02` + `test_v02` + 3 组独立反例实证真实 `UiParser::parse_domain(&UiDialect)` + `lower_ui` 拒绝非法语法、全标量类型错配、空白绕过受禁导入（`import   std.fs` / `use   std.net`）及空格绕过原始总线（`SendCmd( "shutdown" )`），并带 `file`/`line`/`code`；真实 `auto-ui-tool --internal-desktop-shell` 拒绝 `AUTO_SHELL_PACK`（`ace.ui/vm-retired`）。 | **PASS** |
| **AC-03 / V-03** 预览零真实业务写/敏感读/旧代生效，真实隔离与资源上限反控，零孤儿进程 | `test_v03` + `desktop_variants::ac03` 实证：真实剥离环境子进程（`env_clear()`）`real_service_calls=0`、`sensitive_reads_blocked>=1`、退出后 `/proc/<pid>` 不存在；真实父进程超时看门狗（`timeout`）与 Linux `VmRSS` 内存上限（`memory_rss`）强杀超限子进程并实证 `/proc/<pid>` 零孤儿；撤权递增代次拒收旧回调与单扩展故障隔离全绿。 | **PASS** |
| **AC-04 / V-04** 仅确认写入跨重启生效，15s 超时/写满/断电回退，窗口与用户配置不丢 | `desktop_variants::ac04_ac05` + `test_v04` 实证篡改摘要拒试、15s 超时自动回退、写满原子回滚、确认后跨重启加载、未确认断电自动回退；`Xvfb :199` 实证 `[保留]` 原子落盘 `desktop-variant.json` 与桌面变体工坊全流程（复制→检查→隔离预览→15s 试用）全程保窗（`windows_count=1`, `focus=1`）。 | **PASS** |
| **AC-05 / V-05** 连续故障/双坏进安全桌面、不可重绑恢复键可达、无重试死循环、不只交 A | `desktop_variants::ac04_ac05` + `test_v05` + `desktop_host::ux07_*` 实证 3 崩溃隔离、双坏进安全桌面、安全恢复后确认内置 `split_top_bar_dock` 跨重启保留且仍阻断自定义变体；`Xvfb :199` 实按 `Ctrl+Alt+Shift+R` 即时切回 `bottom_dock_bar` 安全模式并保持 `011-calculator` 聚焦；已交付内置 A 与受限用户包 B（真实解析 + 隔离预算子进程 + 变体工坊）。 | **PASS** |
| **Windows x64 / Aunix 裸机多会话** | 按 `plan_revision: 2`，Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 统一移交 `PLAN-124 (UX-08)`，不以 Linux 结果签收 Windows；`DEBTS.md#ace-desktop-interactions` 保持 `open`；Aunix 独立会话登录器实机选项依赖发行侧 Stage 4 前置（与 PLAN-122 一致）。 | **DEFERRED (per r2)** |

---

## 3. R2 独立实测记录与测试纪律核验

- **机器占用检查**：启动 Python 套件前观测到其他代理正在 `.wt/lang-1490/auto-lang` 执行 `cargo build --release`；先执行零编译的预构二进制 Python 套件与独立 `Xvfb :199` 真窗回放，复查确认 `CARGO IDLE` 后再执行本案隔离 `CARGO_TARGET_DIR` 下的全部 Rust 单测。

### 3.1 本轮实际执行的模块与套件汇总

| 测试模块 / 实际范围 | 结果（执行/跳过/排除） | 编译准备 | 发现 | 测试耗时 | 清理 | 总墙钟 |
|---|---|---|---|---|---|---|
| `AUTO_OS_ROOT=.wt/os-123/auto-os cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness -- --nocapture` | **1 passed / 0 failed / 0 skipped**（289 filtered out） | 19.76s（debug incremental） | 未单列 | 1.82s | 含在总计 | 21.649s |
| `cargo test -p shell-pack` | **19 passed / 0 failed / 0 ignored**（+0 doctest） | 11.03s（debug incremental） | 未单列 | 0.02s | 含在总计 | 11.218s |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_variants` | **4 passed / 0 failed / 0 ignored**（1221 filtered out） | 14.99s（debug incremental） | 未单列 | 0.05s | 含在总计 | 15.140s |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib shell_projection` | **9 passed / 0 failed / 0 ignored**（1216 filtered out） | 0.24s（热缓存） | 未单列 | 0.00s | 含在总计 | 0.297s |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host` | **43 passed / 0 failed / 0 ignored**（1182 filtered out） | 0.28s（热缓存） | 未单列 | 0.39s | 含在总计 | 0.748s |
| `python3 -B scripts/tests/test_desktop_ux_07.py -v`（预构 debug 二进制） | **5 passed / 0 failed / 0 skipped** | 0s（预构） | 含在总计 | 0.324s | 含在总计 | 0.324s |
| 前序回归 `test_desktop_ux_{06,05,04,03,02,01}.py`（预构 debug 二进制） | **40 passed / 0 failed**（6+5+5+6+7+11） | 0s（预构） | 含在总计 | 0.692s | 含在总计 | 0.692s |
| 独立 F-02 3 组反例：`ui-desktop --internal-variant-preview` | **3/3 全部拒绝（`admitted: false`，准确诊断码）** | 0s（预构） | — | <0.05s | 含在总计 | <0.05s |
| 独立真窗重放：`Xvfb :199`（切变体 + `[保留]` 零穿透 + 顶栏右上控制中心 + 变体工坊 4 步全通 + `Ctrl+Alt+Shift+R` 安全恢复） | **PASS**（5 张新鲜截图目视零裁切、`widget_leak_events=0`、`min_calc_h=530.0`） | 0s（预构） | — | 19.224s（人工实机交互回放，非日常单测） | 含在 `finally:`（`:199` 已干净回收） | 19.224s |

### 3.2 新增测试用例耗时与 `<= 10.000s` 门禁核验

| 新增 Case ID | 测试行为与 Oracle | Profile | 实测耗时 | `<= 10s` 门禁 |
|---|---|---|---|---|
| `shell-pack::desktop_interactions::shell_variant_split_top_bar_dock_moves_bar_to_top_and_renders_bottom_dock` | 投影切换 `bottom_dock_bar`→`split_top_bar_dock`，验顶栏 `y<60` 与底坞 `Calc` `y>700` | debug | <= 0.02s（19 项合计 0.02s） | **PASS** |
| `desktop_variants::tests::ac01_builtin_variants_work_area_and_stale_artifact_rejection` | 双内置规格、`top_inset=68`/`bottom_inset=68` 与陈旧生成物拒绝 | debug | <= 0.05s（4 项合计 0.05s） | **PASS** |
| `desktop_variants::tests::ac02_admission_rejects_syntax_type_version_asset_bounds_occlusion_and_vm_env` | 真实 AutoUI 解析器 + F-02 反例 + 11 类负控精确定位 | debug | <= 0.05s | **PASS** |
| `desktop_variants::tests::ac03_isolated_preview_zero_real_writes_revocation_stale_gen_and_budget` | 预览零写、敏感拒读、撤权递增代次、预算超限与扩展隔离 | debug | <= 0.05s | **PASS** |
| `desktop_variants::tests::ac04_ac05_trial_timeout_disk_full_powercut_and_crash_loop_safe_mode` | 篡改拒试、15s 超时、写满回滚、重启恢复、断电回退、3 崩溃隔离、安全后内置确认跨重启保留 | debug | <= 0.05s | **PASS** |
| `desktop_host::tests::ux07_variant_trial_confirm_timeout_safe_hotkey_preserves_windows_and_theme` | 宿主切变体、`window_area.y=68`、`grid.insets.bar_top=68`、横幅防穿透、顶栏右上控制中心与 `Ctrl+Alt+Shift+R` | debug | <= 0.39s（43 项合计 0.39s） | **PASS** |
| `test_desktop_ux_07::test_v01_builtin_variants_work_area_and_stale_artifact_gate` | CLI `--ux07-op v01` 与双 `variant.json` 校验 | debug | 0.0074s | **PASS** |
| `test_desktop_ux_07::test_v02_admission_diagnostics_and_real_auto_shell_pack_refusal` | CLI `--ux07-op v02` + F-02 真实子进程反例 + `auto-ui-tool` 拒收 `AUTO_SHELL_PACK` | debug | 0.0216s | **PASS** |
| `test_desktop_ux_07::test_v03_isolated_child_preview_budget_revocation_and_zero_orphans` | 真实剥离环境子进程预览 + 真实 OS 超时与 RSS 内存强杀零孤儿 | debug | 0.2284s | **PASS** |
| `test_desktop_ux_07::test_v04_trial_confirm_timeout_disk_full_powercut_and_restart` | CLI `--ux07-op v04` 试用/超时/写满/重启/断电 | debug | 0.0441s | **PASS** |
| `test_desktop_ux_07::test_v05_crash_loop_quarantine_safe_mode_and_recovery` | CLI `--ux07-op v05` 3 崩溃/安全后内置确认重启保留/双坏/恢复键 | debug | 0.0225s | **PASS** |

- 日常测试中无隐式 Cargo/rustc 编译调用，全部采用预构 debug 制品（PASS）。

---

## 4. 冻结规范增量与待定收口门禁（归 `T-07 merge`）

- **`SD-01`（`docs/specs/shell/ace-desktop-and-app-compatibility.md` §2）**：与实现一致（PASS），由 `merge` 发布。
- **`SD-02`（`docs/specs/shell/desktop-variants.md`）**：已准确反映 R2 实装的 `top_inset=68`/`bottom_inset=68`、真实 `UiParser::parse_domain(&UiDialect)` + `lower_ui` 准入、父进程超时/RSS 强杀看门狗、横幅防穿透、安全模式后保留已确认内置变体及宿主内嵌 Variant Studio 边界（PASS），由 `merge` 发布。
- **规范组件字段（供 `merge` 消费）**：
  - `supersedes_spec_components`: `[]`
  - `new_spec_components`: `["docs/specs/shell/desktop-variants.md"]`
  - `touched_goals`: `["UX-07"]`
  - 严禁写入 `.autoos/specs.json`。
- **遗留限制（诚实交接 `merge` / `PLAN-124`）**：
  - Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 按 `plan_revision: 2` 移交 `PLAN-124 (UX-08)`；
  - `docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open` 至 `PLAN-124` 联合验证关闭；
  - Aunix 独立会话登录器实机选项继续依赖发行侧 Stage 4 硬件/镜像前置。
- **待 `T-07 merge` 负责的收口门禁**：合入 `auto-ui@559e6a04` 与 `auto-os@c2aceb7`（+ 本复审 doc-only 提交）、更新 `docs/roadmaps/autoos-desktop-experience.md#ux-07` 与归档 `PLAN-123`（`7/7`）、清理 `.wt/os-123` 专树与 `plan-artifacts/plan-123`。

---

## 5. 历史复审记录

- **第 1 次复审（2026-12-28 · `plan-123-dev@13b6801` · `verdict: needs_fix`）**：针对 `auto-os@990b54f` + `auto-ui@b1433dc2` 提出 `F-01`（顶栏高度裁切标题栏/网格/小组件、试用横幅点击穿透、顶栏控制中心右下锚位与 `__dock_position` 回归）、`F-02`（手写子串准入被反例绕过、子进程无真实超时/内存限额反控）、`F-03`（安全模式后内置确认重启被覆回、`desktop_page.at` 零接线）。全部 3 项已于本轮 R2（`auto-os@c2aceb7` + `auto-ui@559e6a04`）实测闭环。
