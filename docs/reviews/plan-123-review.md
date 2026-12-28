# PLAN-123 (UX-07) r2 · Linux 独立正式复审（第 1 次）

2026-12-28 · 第 1 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/123-desktop-ux-07-auto-customization.md) · [实施报告](../reports/plan-123.md)

**结论：`needs_fix`（退回 `executing` 返修，不放行合并）。** 本轮独立复审在冻结基线与已签录 debug 制品上完整复跑了全部 Rust 单测（`test_shell_pack_lib_freshness` 1/1 零 SKIPPED、`shell-pack` 19/19、`desktop_variants` 4/4、`shell_projection` 9/9、`desktop_host` 43/43）、Python 套件（`test_desktop_ux_07.py` 5/5 与前序回归 `ux-06` 6/6、`ux-05` 5/5、`ux-04` 5/5、`ux-03` 6/6、`ux-02` 7/7、`ux-01` 11/11）、针对 AC-02 准入检查的独立反例验证，以及独立私有显示 `Xvfb :199`（1280×800×24）真窗 X11 输入重放（覆盖控制中心切换 `split_top_bar_dock`、试用横幅 `[保留]` 落盘、顶栏再开控制中心试切底栏并点击 `[回退]`、不可重绑 `Ctrl+Alt+Shift+R` 安全桌面恢复）与 5 张新鲜截图目视审计：

- **已实证有效且诚实的部分**：
  - `AUTO_OS_ROOT=/home/zpm/autostack/.wt/os-123/auto-os cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness -- --nocapture` **1/1 PASS**（测试耗时 `1.80s`，实证解析 `shell.at`/`desktop.at`/`switcher.at`/`notification_center.at`/`dashboard.at` 全部 5 面且与 `crates/shell-pack/src/lib.rs` 字节一致，零 SKIPPED）；`auto-os/shell/shell.at` 与 `auto-ui/crates/auto-ui-runtime/assets/shell.at` 逐字节一致。
  - `auto-ui-tool --internal-desktop-shell` 在设置 `AUTO_SHELL_PACK` 时实测非零退出并拒绝（`ace.ui/vm-retired`）。
  - 独立 `Xvfb :199` 真窗重放证实：切至 `split_top_bar_dock`、点击 `[保留]`（原子落盘 `desktop-variant.json`）、点击 `[回退]` 及按不可重绑快捷键 `Ctrl+Alt+Shift+R` 进安全桌面模式全程保留 `011-calculator` 窗口（`windows_count=1`、`focus=1`、最小高度 `530.0px >= 400.0px`）与深色主题（`dark_theme=true`），独立底坞居中可见，私有 `Xvfb :199` 已干净回收。
  - 全部新增测试耗时均远低于 10.000 s 门禁、全 debug profile、零 `.autoos/specs.json` 写入、`docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open` 未触碰；Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 按 `plan_revision: 2` 诚实移交 `PLAN-124`。
- **阻塞性缺陷（`F-01`～`F-03`）**：真窗目视审计、事件日志与反例测试揭露三组直接违背 AC-01～AC-05 的阻塞性缺陷：
  1. **`F-01`（Blocker · AC-01 / §5.1）**：`split_top_bar_dock` 顶栏实渲底缘达 `~64px` 超出 `top_inset=52.0`（且与 `variant.json` 的 `top_bar_height=46` 失配），导致 `011-calculator` 标题栏上半部被顶栏裁切；`DesktopGridState` 与 `widgets_host` 未接入变体 `top_inset`，顶部图标与全部 4 个小组件上半部被顶栏遮挡；点击受信任试用横幅 `[保留]`/`[回退]` 会穿透触发底层 `013-todo` 小组件勾选（`action:toggle_done:Applied`）；顶栏模式下控制中心弹层仍锚定在右下角；`shell.at` 删除 `.__dock_position == "top"` 致旧设置项静默回归。
  2. **`F-02`（Blocker · AC-02 / AC-03 / §5.3）**：`validate_variant_package()` 未接入真实 AutoLang/AutoUI 解析器与类型检查器，仅为大括号计数与硬编码子串扫描——独立反例向真实 `ui-desktop --internal-variant-preview` 投喂含非法语法（`@@@ TOTALLY_INVALID_AUTO_SYNTAX !!!`）、类型错误（`var x str = 456` / `var b bool = "nope"`）与双空格绕过（`import   std.fs`）的包，竟返回 **`admitted: true`**；且 `run_internal_variant_preview()` 未编译/实例化用户包、`spawn_isolated_preview_child()` 未施加真实超时/内存资源限制（预算上限仅靠内存方法传入硬编码常量自测）。
  3. **`F-03`（Blocker · AC-04 / AC-05 / T-04）**：`VariantTrialManager::load_or_init()` 在 `custom_variants_disabled == true` 时无条件重置为 `bottom_dock_bar` + `safe_mode=true`，导致安全恢复后用户再次试用并确认内置 `split_top_bar_dock` 在重启后被强制覆回安全桌面；同时计划 §8 已勾完的 `T-04`（`在 desktop_page.at 对接经验证的设置流程及 shell_variant.rs 试用、确认与回退`）在 `apps/auto-os-config`（`desktop_page.at` / `desktop_store.at`）**零改动**，用户侧无复制源码/编辑/诊断/预览/恢复设置闭环（违背 AC-05「只交 A 不算整案通过」）。

---

## 1. 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity subagent），严格只读审计代码与构建产物，未修改任何源码（`*.rs`、`*.at`、`*.py`、`*.json`）、未触碰 `/home/zpm/autostack/{auto-os,auto-ui}` 主检出（`spark-desktop-parity` WIP）及 `/home/zpm/文档/ChatGPT/auto-os`，未修改 `docs/plans/DEBTS.md#ace-desktop-interactions`（保持 `open`），未执行远端推送；仅在 `.wt/os-123/auto-os` 新增本复审文档作独立 doc-only 提交，并经短命临时 worktree 更新 `auto-os` `main` 共享计划状态。
- **批准计划快照**：`auto-os` `main@297f673edb520ccf3e2aa29ebb759b852e545de9`（`docs/plans/123-desktop-ux-07-auto-customization.md`，`plan_revision: 2`，原 `status: execution_done`，`current_step: 5/7`）。`# [PLAN-123]` 至 `## 9. 复审记录`（LF 规范化）UTF-8 语义指纹 SHA-256 为 `3b6230ca529e4ef8333120c37ac4ce57af632d385595d1596f760afde6581056`。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-123`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-123-dev` | `ccdf24554679c3dcb89a22581f17814cb558ddfa` | `990b54f415e7b101ac35bc75a815d16430451b9c` | clean（`apps/auto-notes` 存在既有子模块脏标，非本案改动；本复审文档另作 doc-only 提交） |
| `auto-ui` | `os-123-dev` | `5d435023869c245713a6d2a5d9649904228fedde` | `b1433dc25a0f51ccdba70421b447d47e0144a02f` | clean |

- **复核候选制品（`/home/zpm/autostack/plan-artifacts/plan-123/target/debug`）**：
  - `ui-desktop`: `d80230d189df534ca7d36b1db0ff2428361e612669b4ace5225ce40fc562171b`
  - `auto-ui-tool`: `2cc32c83028472c25f8133b26e3024c795c6a7360b80117e70fcc2c52d942f84`
  - `auto`: `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`
- **仓规与一致性检查**：
  - `.autoos/specs.json` 写检查：`auto-os`（`ccdf245..990b54f`）与 `auto-ui`（`5d435023..b1433dc2`）均 0 处修改（PASS）。
  - `auto-os/shell/shell.at` 与 `auto-ui/crates/auto-ui-runtime/assets/shell.at` 逐字节一致（`diff -u` 空），`test_shell_pack_lib_freshness` 1/1 PASS 且零 SKIPPED（PASS）。
  - `docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open`（PASS）。

---

## 2. 验收映射（AC-01～AC-05 / V-01～V-05）

| AC / V | 单测 / `--ux07-op` 验证 | 真宿主代码审计 + 反例 + `Xvfb :199` 实机验证 | 当前结论 | 阻塞项 |
|---|---|---|---|---|
| **AC-01 / V-01** 两套真实受检变体可分别重排，几何与输入一致，主题和用户配置独立，陈旧生成物不能通过 | PASS（`freshness` 1/1、`shell-pack` 19/19、`desktop_variants::ac01`、`test_desktop_ux_07::test_v01`） | **FAIL**：`split_top_bar_dock` 顶栏实渲高 `~64px > top_inset 52px`，`011-calculator` 标题栏与顶部桌面图标/4 个小组件均被顶栏裁切；试用横幅点击穿透误勾选 `013-todo`；顶栏态控制中心锚定错位在右下角；`shell.at` 破坏旧 `.__dock_position == "top"` | **FAIL** | **F-01** |
| **AC-02 / V-02** 合法 Auto 变体可编译，错误能定位且不干扰当前桌面，未通过准入的包零激活 | PASS（`desktop_variants::ac02`、`test_desktop_ux_07::test_v02`；真实 `auto-ui-tool` 拒收 `AUTO_SHELL_PACK`） | **FAIL**：反例测试向 `ui-desktop --internal-variant-preview` 注入非法语法 `@@@ TOTALLY_INVALID_AUTO_SYNTAX !!!`、类型错误 `var x str = 456` / `var b bool = "nope"` 与 `import   std.fs`，竟返回 `admitted: true`；准入未接入真实 AutoLang/AutoUI 解析与类型检查 | **FAIL** | **F-02** |
| **AC-03 / V-03** 预览外部业务写入、敏感读取与旧代生效为零；隔离和资源上限有实测反控，释放无孤儿进程 | PASS（`desktop_variants::ac03`、`test_desktop_ux_07::test_v03`；剥离环境子进程退出后 `/proc/<pid>` 不存在） | **FAIL**：`run_internal_variant_preview()` 未编译/渲染用户包，仅在内存执行硬编码模拟调用；`spawn_isolated_preview_child()` 未施加真实编译/运行超时（`5000ms`）或内存上限（`128MB`）进程级反控，超预算行为仅由内存单测传入硬编码数字模拟 | **FAIL** | **F-02** |
| **AC-04 / V-04** 只有确认并写入成功的版本跨重启生效；超时恢复由宿主独立触发；失败可回退且窗口/队列/草稿/双槽不丢 | PASS（`desktop_variants::ac04_ac05`、`test_desktop_ux_07::test_v04`；`Xvfb :199` 实证 `[保留]` 落盘、`[回退]` 与 `011-calculator` 保留） | **FAIL**：安全模式触发 `custom_variants_disabled=true` 后，即使用户随后确认内置 `split_top_bar_dock`，下次启动 `load_or_init()` 仍因 `custom_variants_disabled` 无条件重置为 `bottom_dock_bar` 安全模式；且设置中心 `desktop_page.at` 零改动，无从复制到确认/回退的真实设置流程 | **FAIL** | **F-03** |
| **AC-05 / V-05** 连续故障或双候选均坏时内置桌面仍可操作，锁屏/隐私/救援可达；只交 A 不算整案通过 | PASS（`desktop_variants::ac04_ac05`、`desktop_host::ux07_*`、`test_desktop_ux_07::test_v05`；`Xvfb :199` 实按 `Ctrl+Alt+Shift+R` 进安全模式） | **FAIL**：内置 A 尚存 `F-01` 几何/穿透缺陷，且用户源码路径 B 仅停留在启发式字符串检查与内存模拟，无真实编译器准入、无真实资源限额子进程反控、无 `desktop_page.at` 设置闭环，直接触碰 AC-05「只交 A 不算整案通过」红线 | **FAIL** | **F-02, F-03** |
| **Windows x64 / Aunix 裸机多会话** | 按 `plan_revision: 2` 移交 `PLAN-124` / 保持诚实说明 | PASS（未以 Linux 结果签收 Windows；`DEBTS.md#ace-desktop-interactions` 保持 `open`） | **DEFERRED (per r2)** | — |

---

## 3. 阻塞性缺陷清单（Actionable Findings）

### `F-01`（Blocker · AC-01 / §5.1）`split_top_bar_dock` 顶栏高度与工作区/桌面网格/小组件安全区失配导致裁切，试用横幅点击穿透底层小组件，顶栏态控制中心锚位错误且回归 `__dock_position`

- **违背准则**：AC-01（几何与输入一致）、§5.1（可用区、绘制、命中和读屏树同一修订发布）。
- **复现输入与实测结果（`Xvfb :199` 独立重放）**：
  1. 启动 `ui-desktop --apps-dir <auto-os/apps> --shared-windows --ace-launch 011-calculator`，打开控制中心并点击 `顶栏+底坞`（`split_top_bar_dock`）。
  2. **期望**：顶栏完全不遮挡应用标题栏、桌面图标与 4 个桌面小组件；点击试用横幅 `[保留]`/`[回退]` 仅触发变体动作而不影响底层小组件；在顶栏模式点击顶部 `VPN · 100%` 后控制中心锚定在顶栏右下方。
  3. **实测**：
     - 实机截图（`02_split_trial.png`、`03_split_confirmed.png`、`04_top_bar_control_center.png`）显示：`shell.at:205` 顶栏外层为 `h-12`，但内部窗口/固定项为 `w-12 h-14` + `pt-1.5` + `border-b` + 投影边距，实渲顶栏下缘延伸至 `~64px`，超过 `compute_variant_work_area()` 的 `top_inset=52.0`（且与 `shell/variants/split-top-bar-dock/variant.json` 的 `top_bar_height=46` 不一致），导致 `011-calculator`（`rect=[52.0, 52.0, 392.0, 530.0]`）标题栏上半部被顶栏直接裁切；
     - `DesktopGridState`（`desktop_grid.rs:55-58, 161-164, 267`）硬编码 `bar_top = 0.0` 且切换变体时未向网格与 `widgets_host` 同步 `top_inset`，导致 `Calc` 桌面图标及顶部全部 4 个实时小组件（`时钟 计时`、`系统监视器`、`Tea House Rain`、`待办`）上半部均被顶栏遮挡；
     - `live-replay-199/desktop.log` 实证：点击试用横幅 `[保留]`（`833, 75`）与 `[回退]`（`885, 75`）时，同一次鼠标按下穿透到底层 `013-todo` 小组件，两次都触发了 `[ux-widget] {"action":"action:toggle_done:Applied","app":"013-todo",...}`（截图 `03_split_confirmed.png` 可见首条待办被误勾选）；
     - 顶栏态点击右上角 `VPN · 100%`（`1130, 28`）打开的控制中心仍硬编码在屏幕右下角（`desktop_host.rs:4793-4799`, `Vertical::Bottom, bottom: 80.0`）；
     - `shell/shell.at:193` 删除 `.__dock_position == "top"` 条件，导致旧设置项「Dock 位置：顶部」静默失效。
- **相关路径**：
  - `auto-os/shell/shell.at:193-209, 735-768` & `auto-ui/crates/auto-ui-runtime/assets/shell.at` & `auto-ui/crates/shell-pack/src/lib.rs`
  - `auto-os/shell/variants/split-top-bar-dock/variant.json`
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_variants.rs:112-131`
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_grid.rs:48-60, 260-280`
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:1360-1410, 2555-2590, 4788-4890`
- **最小返修与复核**：收紧顶栏子项高度或以实测顶栏底缘同步 `top_inset` 与 `variant.json` 使 `window_area().y >= rendered_top_bar_bottom`；变体切换与启动时同步 `GridInsets.bar_top`/`bar_bottom` 至 `DesktopGridState` 和 `widgets_host`；在 `on_press()` 阻断落在试用/安全横幅矩形内的鼠标事件使其不穿透到底层窗口/小组件；顶栏态控制中心与时钟弹层锚定到顶栏下方；恢复 `__dock_position == "top"` 兼容；重跑 `Xvfb` 实机回放并目视确认零裁切、零穿透。

### `F-02`（Blocker · AC-02 / AC-03 / §5.3）用户源码准入仅为手写子串启发式检查，真实语法/类型错误与空格绕过被放行；隔离预览未真正解析/编译用户包且无真实进程级资源预算反控

- **违背准则**：AC-02（合法 Auto 变体可编译，错误能定位且不干扰当前桌面；未通过准入的包零激活）、AC-03（隔离和资源上限有实测反控）、§5.3（AutoLang 承接语法、类型和限制检查，AutoUI 承接受限编译与进程桥）。
- **复现输入与实测结果**：
  1. 在临时目录写入合法 `variant.json` 与如下 `shell.at`：
     ```auto
     import   std.fs
     widget Bad {
         var x str = 456
         var b bool = "nope"
         @@@ TOTALLY_INVALID_AUTO_SYNTAX !!!
         view { row { text "hi" } }
     }
     ```
  2. 执行 `ui-desktop --internal-variant-preview <pkg_dir>`。
  3. **期望**：解析/类型/策略阶段拒绝（`admitted: false`）并给出精确 `file`、`line` 与诊断码。
  4. **实测**：返回 `{"pid":2265097,"isolated":true,"admitted":true,"package_digest":"81416e2b...","real_service_calls":0,"sensitive_reads_blocked":1}`——完全非法的 Auto 语法、两种类型错误以及多空格 `import   std.fs` 全部被准入放行！
- **根因路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_variants.rs:305-316, 455-542`：`validate_variant_package()` 从未调用真实 AutoLang / `auto-ui-dialect` 解析与类型检查器，仅靠 `{}` 计数、`trimmed.contains(" int = \"") || trimmed.contains(" str = 123")` 及精确子串 `"import std.fs"` 检查。
  - `auto-os/host/desktop/src/shell_variant.rs:28-111`：`run_internal_variant_preview()` 不编译也不实例化用户 `.at` 视图；`spawn_isolated_preview_child()` 直接 `cmd.output()` 等待子进程退出，未施加真实编译/运行超时强杀（`5000ms`）或进程内存上限（`128MB`），`run_v03` 的预算测试仅在内存中向 `sess.enforce_budget(80, 256, 200)` 传入硬编码常量。
- **最小返修与复核**：将用户 `.at` 准入接入真实 AutoLang / AutoUI 解析与受限校验（拒绝上述非法语法、任意类型不匹配、规范化空白/别名后的受禁导入与原始总线调用，给出真实 `file`/`line` 诊断）；在 `spawn_isolated_preview_child()` 侧施加真实的超时强杀与内存限额（如 Linux `setrlimit` / watchdog + `kill()`），并在 `test_desktop_ux_07.py` 中新增真实非法语法/空白绕过反例及真实超时/超限子进程被强杀且零孤儿（`/proc/<pid>` 不存在）的测试。

### `F-03`（Blocker · AC-04 / AC-05 / T-04）安全模式后确认内置 `split_top_bar_dock` 重启被错误覆回安全桌面；`auto-os-config` `desktop_page.at` 零接线

- **违背准则**：AC-04（只有确认并写入成功的版本跨重启生效）、AC-05（只交 A 不算整案通过）、§5.4 / §8 T-04（`在 desktop_page.at 对接经验证的设置流程及 shell_variant.rs 试用、确认与回退`）。
- **复现与代码定位**：
  1. **状态机重启覆写缺陷（`auto-ui/crates/auto-ui-runtime/src/ui/desktop_variants.rs:874-881, 953-975`）**：
     - 触发 `enter_safe_mode("recovery_hotkey", true)` 后，`state.custom_variants_disabled = true`。
     - 随后调用 `start_trial("split_top_bar_dock", ...)` + `confirm_trial()`（`start_trial` 明确放行内置 `split_top_bar_dock` 并将 `safe_mode` 设为 `false`，持久化 `active_variant_id = "split_top_bar_dock"`、`last_good_variant_id = "split_top_bar_dock"`、`safe_mode = false`、`custom_variants_disabled = true`）。
     - 下次启动调用 `VariantTrialManager::load_or_init()` 时，第 874 行 `if mgr.state.safe_mode || mgr.state.custom_variants_disabled || mgr.state.consecutive_failures >= CONSECUTIVE_CRASH_LIMIT` 无条件把 `active_variant_id` 重置为 `bottom_dock_bar` 且置回 `safe_mode = true`，覆盖了用户已确认的内置受检变体。
  2. **`desktop_page.at` 设置流程完全缺失（T-04 勾选与实际实现不符）**：
     - `git diff` 证实 `apps/auto-os-config/auto/src/front/desktop_page.at` 与 `desktop_store.at` 0 行变更（`apps/auto-os-config` 为独立子模块 `apps/os-config`）。当前没有任何设置中心流程供用户复制内置包、编辑/检查（展示文件与行号诊断）、启动隔离预览、试用/确认或重置恢复；桌面仅在托盘控制中心放了 2 个内置布局按钮。
- **最小返修与复核**：
  - 修复 `load_or_init()`：当 `custom_variants_disabled == true` 且 `safe_mode == false`、`consecutive_failures < 3` 时，仅当 `active_variant_id` 为非内置自定义变体时才回退至安全桌面，保留已确认的内置 `split_top_bar_dock`；新增单测验证该重启路径。
  - 在 `apps/auto-os-config`（`desktop_page.at` / `desktop_store.at` 及其宿主桥，或在明确登记的设置页入口并同步更新计划说明）接入真实变体复制/检查/预览/试用/恢复流程，并补真实走查证据。

---

## 4. 本轮独立实测记录与测试纪律核验

- **机器占用检查**：启动 `cargo test` 前查 `ps`，首次观测到其他代理正在跑 `cargo test -p auto-test-cases -- --test-threads=1`；先完成只读审查与预构建 Python 套件，复查确认 `CARGO IDLE` 后再启动本案隔离 `CARGO_TARGET_DIR` 下的 Rust 单测。

### 4.1 实际执行的模块与套件汇总

| 测试模块 / 实际范围 | 结果（执行/跳过/排除） | 编译准备 | 发现 | 测试耗时 | 清理 | 总墙钟 |
|---|---|---|---|---|---|---|
| `AUTO_OS_ROOT=.wt/os-123/auto-os cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness -- --nocapture` | **1 passed / 0 failed / 0 skipped**（289 filtered out） | 22.42s（debug incremental） | 未单列 | 1.80s | 含在总计 | 24.327s |
| `cargo test -p shell-pack` | **19 passed / 0 failed / 0 ignored**（+0 doctest） | ~13.6s（debug incremental） | 未单列 | 0.03s | 含在总计 | 13.726s |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_variants` | **4 passed / 0 failed / 0 ignored**（1221 filtered out） | ~0.34s（热缓存） | 未单列 | 0.04s | 含在总计 | 0.379s |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib shell_projection` | **9 passed / 0 failed / 0 ignored**（1216 filtered out） | ~0.35s（热缓存） | 未单列 | 0.00s | 含在总计 | 0.349s |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host` | **43 passed / 0 failed / 0 ignored**（1182 filtered out） | ~0.32s（热缓存） | 未单列 | 0.37s | 含在总计 | 0.695s |
| `python3 -B scripts/tests/test_desktop_ux_07.py -v`（预构 debug 二进制） | **5 passed / 0 failed / 0 skipped** | 0s（预构） | 含在总计 | 0.071s | 含在总计 | 0.071s |
| 前序回归 `test_desktop_ux_{06,05,04,03,02,01}.py`（预构 debug 二进制） | **40 passed / 0 failed**（6+5+5+6+7+11） | 0s（预构） | 含在总计 | 0.704s（0.188/0.050/0.022/0.131/0.137/0.176） | 含在总计 | 0.704s |
| 独立反例：`ui-desktop --internal-variant-preview <bad_syntax_pkg>` | **FAIL（复现 F-02：`admitted: true` 误放行非法语法/类型/空格绕过）** | 0s | — | <0.02s | 含在总计 | <0.05s |
| 独立真窗重放：`Xvfb :199`（`011-calculator` + 切变体 + `[保留]` + 顶栏开控制中心 + `[回退]` + `Ctrl+Alt+Shift+R`） | **核心不崩溃/保窗，但实证 F-01（顶栏裁切标题栏/网格/小组件 + 横幅穿透误勾待办 + 控制中心右下锚位）** | 0s（预构） | — | 16.133s（人工实机交互回放，非日常单测） | 含在 `finally:`（Xvfb/ui-desktop 已回收） | 16.133s |

### 4.2 新增测试用例耗时与 `<= 10.000s` 门禁核验

| 新增 Case ID | 测试行为与 Oracle | Profile | 实测耗时 | `<= 10s` 门禁 |
|---|---|---|---|---|
| `shell-pack::desktop_interactions::shell_variant_split_top_bar_dock_moves_bar_to_top_and_renders_bottom_dock` | 投影切换 `bottom_dock_bar`→`split_top_bar_dock`，验顶栏 `y<60` 与底坞 `Calc` `y>700` | debug | <= 0.03s（含于 19 项总 0.03s） | PASS |
| `desktop_variants::tests::ac01_builtin_variants_work_area_and_stale_artifact_rejection` | 双内置规格、`work_area` 与陈旧生成物摘要拒绝 | debug | <= 0.04s（含于 4 项总 0.04s） | PASS |
| `desktop_variants::tests::ac02_admission_rejects_syntax_type_version_asset_bounds_occlusion_and_vm_env` | 静态准入负控（注：仅测硬编码样例，漏检 F-02 反例） | debug | <= 0.04s | PASS（逻辑受 F-02 阻塞） |
| `desktop_variants::tests::ac03_isolated_preview_zero_real_writes_revocation_stale_gen_and_budget` | 内存预览零写、敏感拒读、撤权递增代次、预算超限 | debug | <= 0.04s | PASS（逻辑受 F-02 阻塞） |
| `desktop_variants::tests::ac04_ac05_trial_timeout_disk_full_powercut_and_crash_loop_safe_mode` | 篡改拒试、15s 超时、写满回滚、重启恢复、断电回退、3 崩溃隔离 | debug | <= 0.04s | PASS（漏测 F-03 重启分支） |
| `desktop_host::tests::ux07_variant_trial_confirm_timeout_safe_hotkey_preserves_windows_and_theme` | 宿主切变体、确认、`Ctrl+Alt+Shift+R` 安全恢复与窗口/主题保留 | debug | <= 0.37s（含于 43 项总 0.37s） | PASS |
| `test_desktop_ux_07::test_v01_builtin_variants_work_area_and_stale_artifact_gate` | CLI `--ux07-op v01` 与双 `variant.json` 校验 | debug | 0.0048s | PASS |
| `test_desktop_ux_07::test_v02_admission_diagnostics_and_real_auto_shell_pack_refusal` | CLI `--ux07-op v02` + 真实 `auto-ui-tool` 拒收 `AUTO_SHELL_PACK` | debug | 0.0149s | PASS（受 F-02 阻塞） |
| `test_desktop_ux_07::test_v03_isolated_child_preview_budget_revocation_and_zero_orphans` | 真实剥离环境子进程 `--internal-variant-preview` 零孤儿核验 | debug | 0.0098s | PASS（受 F-02 阻塞） |
| `test_desktop_ux_07::test_v04_trial_confirm_timeout_disk_full_powercut_and_restart` | CLI `--ux07-op v04` 试用/超时/写满/重启/断电 | debug | 0.0408s | PASS（受 F-03 阻塞） |
| `test_desktop_ux_07::test_v05_crash_loop_quarantine_safe_mode_and_recovery` | CLI `--ux07-op v05` 3 崩溃/双坏/恢复键 | debug | 0.0159s | PASS（受 F-03 阻塞） |

- 日常测试中无隐式 Cargo/rustc 编译调用，全部采用预构 debug 制品（PASS）。

---

## 5. 规范增量与待定收口门禁

- **规范增量审查（暂不放行发布，待 F-01～F-03 修复后复核）**：
  - `SD-01`（`docs/specs/shell/ace-desktop-and-app-compatibility.md` §2）：方向正确，但需待 `F-01` 修复顶栏几何与 `__dock_position` 兼容后重新核验。
  - `SD-02`（`docs/specs/shell/desktop-variants.md`）：当前正文宣称了真实 Auto 语法/类型准入检查与资源预算超限终止子进程，与本轮实测（`F-02`）不符；须在修复 `F-02`/`F-03` 后使代码行为与 `SD-02` 严格一致。
  - `supersedes_spec_components` / `new_spec_components` / `touched_goals`：待复审通过后按实际交付组件路径填报；严禁写入 `.autoos/specs.json`。
- **下一步动作**：退回 `executing`（重开 `T-02`、`T-03`、`T-04`、`T-05`，保留 `T-01` 完成项，当前进度 `1/7`），由 `work` 在同一 `.wt/os-123` 专树定点修复 `F-01`～`F-03`、重新编译签录制品并自测后提交二审。
