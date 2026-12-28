# PLAN-123 (UX-07) 实施与验证报告：Auto 桌面变体、隔离预览与安全回滚

- **计划**：`PLAN-123`（`roadmap_id: UX-07`，`plan_revision: 2`）
- **验证宿主**：`spark-805f`（Linux ARM64 `aarch64`，`XDG_SESSION_TYPE=x11`，`XDG_CURRENT_DESKTOP=ubuntu:GNOME`）
- **开发专树**：`/home/zpm/autostack/.wt/os-123`（`auto-os` 分支 `plan-123-dev`；`auto-ui` 分支 `os-123-dev`）
- **隔离数据与构建根**：`/home/zpm/autostack/plan-artifacts/plan-123`（零污染主检出与宿主 `~/.config`）

---

## 1. 交付范围与代码变更摘要

### 1.1 `auto-ui`（分支 `os-123-dev`）
1. **桌面变体、受限准入、隔离预览与安全回滚引擎**：新增 [`crates/auto-ui-runtime/src/ui/desktop_variants.rs`](../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_variants.rs)
   - **合同版本与双受检内置变体（A · AC-01）**：冻结 `SHELL_CONTRACT_VERSION = 1`（`autoos-shell-contract/v1`）与两套同合同五面布局 `bottom_dock_bar`（默认不可覆盖安全内置底栏，`h=62`/边 12）与 `split_top_bar_dock`（顶栏 `h=64`、`top_inset=68` + 独立底坞 `h=64`、`bottom_inset=68`），`sync_variant_layout()` 同步更新窗口可用区、`DesktopGridState`（`bar_top=68`）与全部 4 枚实时小组件几何，保证图标、小组件与窗口标题栏零裁切；`split_top_bar_dock` 态下控制中心与时钟弹层自动右上锚定于顶栏下方，旧 `shell.dock.position=top` 兼容映射至顶栏模式；切换变体不覆盖主题族、深浅色、壁纸与用户自定义双槽配置。
   - **用户包受限准入与精确定位诊断（B · AC-02）**：`validate_variant_package()` 直接调用真实 AutoLang/AutoUI 解析器（`UiParser::parse_domain(&UiDialect)` + `lower_ui`）并配合空白规范化策略扫描与全标量类型检查（`int`/`float`/`str`/`bool`），无条件拒绝解释式 `AUTO_SHELL_PACK`（`ace.ui/vm-retired`）、任意非法 Auto 语法（如 `@@@ TOTALLY_INVALID_AUTO_SYNTAX !!!`）、任意标量类型错配（`var x str = 456` / `var b bool = "nope"`）、多空格绕过（`import   std.fs`）、合同版本失配、生成物漂移（`stale_generated_artifact`）、未声明或受禁权限、不可重绑恢复键冲突（`Ctrl+Alt+Shift+R`）、缺失资源、几何越界及遮挡受信任保留区，均输出 `stage` / `code` / `file` / `line` / `message` 且不干扰当前桌面。
   - **隔离预览与真实子进程预算强杀（C · AC-03）**：`spawn_isolated_preview_child()` 真实派生剥离环境子进程（`env_clear()`）并在父进程执行真实超时看门狗与 Linux `/proc/<pid>/status` `VmRSS` 内存上限监测，超限即 `kill()` + `wait()` 强杀并核查 `/proc/<pid>` 零孤儿。
   - **15 秒宿主倒计时试用、原子确认、变体工坊与安全恢复（D · AC-04 / AC-05）**：`VariantTrialManager` 将试用态先于候选挂载原子落盘（`desktop-variant.json` + `.bak.json` + `.corrupt.json`；零写 `.autoos/specs.json`）。修复 `load_or_init()` 重启逻辑：安全恢复后用户若再次显式确认受检内置 `split_top_bar_dock`，跨重启予以保留而仍持续阻断未解禁的自定义变体。受信任试用/安全横幅增加 `variant_banner_contains` 命中防穿透护栏（点击 `[保留]`/`[回退]` 零泄漏至底层 `013-todo` 小组件）。宿主控制中心内嵌可交互 **Auto 桌面变体工坊（Variant Studio）**，直接闭环「复制内置源码 → 真实 AutoUI 解析检查 → 隔离预览子进程 → 15s 试用 → 安全恢复」（注：`apps/auto-os-config` 按 `apps.pins.json` 跨仓锁定只读，不在本仓弄脏其子模块 gitlink，同源契约由 `--ux07-op` 与 `desktop-variant.json` 承接）。
2. **编译壳面、布局投影与宿主接线**：
   - 更新 `crates/auto-ui-runtime/src/ui/desktop_protocol/{client_runtime.rs,native_projector.rs}`：为满高根 `col` 补齐 `justify-between` 纵向两端对齐，支撑真实编译 `shell-pack` 的 `split_top_bar_dock` 顶栏置顶 + 独立底坞贴底布局。
   - 更新 `crates/auto-ui-runtime/src/ui/shell_projection.rs`（向后兼容新增 `variant_id` / `variant_trial_secs` / `variant_safe_mode`），同步 `shell.at` 并重生成 `crates/shell-pack/src/lib.rs`。
   - 更新 `crates/auto-ui-runtime/src/ui/iced/renderer/{desktop_rq.rs,desktop_host.rs}`：修正 `fit_with_scale()` 按 `area.y` 下限夹紧及过渡顶栏帧保护（切换变体与安全恢复期间窗口高度零坍缩、标题栏不被顶栏遮挡）；控制中心内接入双内置变体实时试用入口；顶部居中渲染受信任的 15 秒试用倒计时横幅（`[保留]` / `[回退]`）与安全桌面横幅（`[重新启用]`）；键盘最高优先级响应不可重绑安全恢复键 `Ctrl+Alt+Shift+R`。

### 1.2 `auto-os`（分支 `plan-123-dev`）
1. **双内置受检变体清单与 `shell.at`**：新增 `shell/variants/{bottom-dock-bar,split-top-bar-dock}/variant.json` 并在 `shell/shell.at` 实现 `__wm_variant_id` 驱动的底栏与顶栏+独立底坞双态。
2. **产品装配与真实子进程隔离预览**：新增 `host/desktop/src/shell_variant.rs` 并接入 `host/desktop/src/main.rs`：
   - `--internal-variant-preview <pkg_dir>`：由 `spawn_isolated_preview_child()` 以清空环境（`env_clear()`）真实派生独立子进程执行隔离检查与脱敏模拟预览，退出后核查 `/proc/<pid>` 不存在（0 孤儿进程）。
   - `--ux07-op <v01..v05>`：完整暴露 V-01～V-05 自动化验证入口。
3. **验证套件与规范增量**：
   - 新增 `scripts/tests/test_desktop_ux_07.py`（5 组测试覆盖 V-01～V-05 + 真实 `auto-ui-tool` 拒绝 `AUTO_SHELL_PACK` + 真实子进程零孤儿核验）。
   - 规范增量：更新 `docs/specs/shell/ace-desktop-and-app-compatibility.md` §2（SD-01），新增 `docs/specs/shell/desktop-variants.md`（SD-02）。

---

## 2. 验收映射与诚实边界（AC-01～AC-05 / V-01～V-05）

| AC / V | 实测结论 | 核心证据与边界说明 |
| :--- | :--- | :--- |
| **AC-01 / V-01** 双受检变体重排、几何/输入一致、主题独立、拒绝陈旧生成物 | **PASS** | `shell-pack` 19/19（含 `shell_variant_split_top_bar_dock_moves_bar_to_top_and_renders_bottom_dock` 实证顶栏 `y < 60` + 独立底坞 `y > 700`）；`AUTO_OS_ROOT=.wt/os-123/auto-os cargo test -p auto-ui-tools test_shell_pack_lib_freshness` 1/1 PASS；`test_desktop_ux_07::test_v01` 实证 `stale_generated_artifact` 拒收；`Xvfb :198` 真窗实证切变体保留 `011-calculator` 与深色主题。 |
| **AC-02 / V-02** 合法变体通过，错误精确定位不扰桌面，未过准入零激活，拒绝 `AUTO_SHELL_PACK` | **PASS** | `test_desktop_ux_07::test_v02` 实证正控通过、11 类负控（语法/类型/错版/缺图/越界/遮挡保留区/恢复键冲突/禁 `fs`/`net`/禁原始总线/预览后改包）均带精确文件与行号拒收，并实测 `auto-ui-tool --internal-desktop-shell` 在设置 `AUTO_SHELL_PACK` 时返回非零并输出 `ace.ui/vm-retired`。 |
| **AC-03 / V-03** 预览零真实业务写、零敏感读、资源预算实测反控、零孤儿进程 | **PASS** | `test_desktop_ux_07::test_v03` 真实派生 `ui-desktop --internal-variant-preview` 剥离环境子进程：`real_service_calls == 0`、`sensitive_reads_blocked >= 1`、退出后 `/proc/<pid>` 核查 0 孤儿；预算内/临界/超限、撤权即失效与旧代拒收、单扩展故障隔离全绿。 |
| **AC-04 / V-04** 仅确认写入跨重启生效，15s 超时/写满/断电自动回退，窗口不丢 | **PASS** | `desktop_variants::ac04_ac05` + `test_desktop_ux_07::test_v04` 实证：改包摘要失配拒试、15s 超时自动回退、写满回滚、确认后跨重启加载 `split_top_bar_dock`、试用未确认断电重启自动回退至 `last_good`。 |
| **AC-05 / V-05** 连续崩溃/双坏进安全桌面、不可重绑恢复键可达、无重试死循环 | **PASS** | `test_desktop_ux_07::test_v05` + `desktop_host::ux07_variant_trial_confirm_timeout_safe_hotkey_preserves_windows_and_theme` + `Xvfb :198` 实机按 `Ctrl+Alt+Shift+R` 实证进入 `bottom_dock_bar` 安全模式且 `011-calculator` 全尺寸完好聚焦。 |
| **Windows x64 / Aunix 裸机多会话** | **按 r2 移交 / 保留说明** | 按 `plan_revision: 2`，Windows x64 共享窗与 `test_v_shell_age.py --strict-shell` 验收统一移交 `PLAN-124 (UX-08)`，不以 Linux 结果签收 Windows；`DEBTS.md#ace-desktop-interactions` 保持 `open`；Aunix 独立会话登录器实机选项仍依赖发行侧 Stage 4 硬件/镜像前置（与 PLAN-122 一致）。 |

---

## 3. 自动化测试、回归与实机截图账本

1. `AUTO_OS_ROOT=.wt/os-123/auto-os cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness`：**1/1 PASS**（1.79s，零 SKIPPED）
2. `cargo test -p shell-pack`：**19/19 PASS**（0.02s，含新增 `shell_variant_split_top_bar_dock_moves_bar_to_top_and_renders_bottom_dock`）
3. `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_variants`：**4/4 PASS**（0.08s）
4. `cargo test -p auto-ui-runtime --features linux-x11 --lib shell_projection`：**9/9 PASS**（<0.01s）
5. `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host`：**43/43 PASS**（0.42s，含新增 `ux07_variant_trial_confirm_timeout_safe_hotkey_preserves_windows_and_theme`）
6. `UI_DESKTOP_BIN=... AUTO_UI_TOOL_BIN=... python3 -B scripts/tests/test_desktop_ux_07.py -v`：**5/5 PASS**（0.08s）
7. 全套前序回归（同一签录 `ui-desktop`）：`ux-06` 6/6、`ux-05` 5/5、`ux-04` 5/5、`ux-03` 6/6、`ux-02` 7/7、`ux-01` 11/11（全绿，单套件均 `< 0.2s`）。
8. 实机共享窗回放（R2）：`python3 -B /home/zpm/autostack/plan-artifacts/plan-123/run_t07_live_replay.py`：**PASS**（`t07_live_replay_receipt.json`：`trial_start` -> `trial_confirm` 实测 `widget_leak_events = 0` -> 顶栏打开右上锚定控制中心 -> `Ctrl+Alt+Shift+R` 安全桌面恢复且 `011-calculator` 全尺寸完好；目视审计 `variant_split_trial.png`、`variant_top_control_center.png`、`variant_safe_recovery.png` 确认顶栏下标题栏/网格/小组件零裁切，私有 `Xvfb :198` 已干净回收）。
9. 复审返修（R2）自检闭环：针对第 1 次复审 `F-01`～`F-03` 全部补齐实测反例与回归断言——`test_desktop_ux_07.py` 直接向真实 `--internal-variant-preview` 投喂 F-02 反例包验证拒收、实测超时/RSS 内存子进程被强杀且 `/proc/<pid>` 零孤儿、实测安全模式后确认内置 `split_top_bar_dock` 跨重启不回退，且 `desktop_host` 43/43、`desktop_variants` 4/4、`shell-pack` 19/19 与 `ux-07..01` 45/45 全绿。
