# PLAN-117 · Linux 共享桌面执行记录

本页保留首次 work 的候选及基线。首次复审后的 F-01～08 处理、最终版本和未结问题见[返修与复验](plan-117-repair-01.md)。

2026-12-26，执行 [UX-01](../plans/117-desktop-ux-01-window-regression.md) r2。只含 work。Windows x64 125% 和 175% 按用户指示暂缓。本文结果不覆盖 Windows、物理显示器、Wayland、发行镜像、AACE 或多应用主题策略广播。

## 版本与组合

- 工作组 `/home/zpm/autostack/.wt/os-117`。AutoOS `plan-117-dev` 从 `117a1b1` 到 `1fa8b0b`（组合）、`bef924c`（入口）、`e703b3d`（交互与检查）、`682ce79`（间距和对比度）。[AutoUI](../../../auto-ui/README.md#autoos-plan-117) `os-117-dev` 从 `054fe4b4` 经 `eb176965` 到 `49c1407e`，含与本组 Auto 源逐字匹配的编译包。AutoLang `9f5d791fd3`、AutoMan `599270e`、AutoParser `1f0973b`、AutoWeb `f5ea253`、AutoGet `0b49579`。均使用同组兄弟检出。共享计划在主检出维护。
- Explorer 登记从 `0afd1d5` 校准到 `62ed98b4bc3c1dc77f07e3e035a67127299104ac`。核过已有升级历史 `8523362 → 4c8fcf2 → 81b8300 → c08acdf`。本次 main 又含 Calculator `ae1c0b9` 升级，登记从 `6858886` 校准到 `98f1233fdb3189649874d3346c0f48b169c984d7`。两者旧登记均为新提交祖先，交付提交均在对应远端 main。沿用父仓已交付 gitlink，没有改应用源码、分支或远端 URL。
- 初始 25 个未初始化，旧脚本在只有 python3 时误报 0 个入口。主检出和专树均初始化。专树 `git submodule update --init --checkout --jobs 5` 489.643 s，另补 Notes `4e3d47e3` 的 vendor/auto-down `c39ac7f`。递归 26 个检出均为独立 detached 状态。外部四入口为 auto-jade `acf9780`、auto-down `ec81459`、auto-lookup `536787c`、auto-musk `54e9b168`。主检出初始化时间未单计，完整验收以专树为准。
- 体检 `bash scripts/check-app-submodules.sh` 首败 0.222 s，补齐顶层后因嵌套缺失仍拒绝 1.034 s，补齐后 0.539 s。按清单解析到 29 个 active repo，缺失 0。元数据 `python3 -B scripts/verify-app-links.py --metadata-only` 先后因 Calculator、Explorer 拒绝，耗时 0.122、0.123 s，两项对齐后 0.067 s。去除 `--metadata-only` 后 25/25 通过 0.227 s，递归状态检查 0.343 s。再次启动前 0.439、0.182 s。运行注册表 32，`skip=no_pac_at:0`、`apps_empty=0`。另有原生 exe 缺失提示，涉及 Launcher、扫雷、Scape、纸牌、俄罗斯方块。此处只验 ACE 入口。
- 调试制品与原始记录位于本机 `/home/zpm/autostack/plan-artifacts/plan-117/`。候选 `target/debug/ace-candidate.json` 的 BLAKE3 为宿主 `50223b39179e8d9931737fa9cd0b5b027d0d6be5eb6c55af5b9b87e72ba6f517`，工具 `61f9bdec496bebc01a0276b2a21869617991c3534db6169b76dca94ad0157e83`，CLI `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e`。回退时同换工具、宿主、CLI 和清单。保留原生窗入口及未改写的用户配置。

## 构建与复验入口

在 Spark Linux ARM64、NVIDIA GB10 Vulkan 580.82.09、隔离 Xvfb :117、1280×800、窗口 scale 1 上实测。XTest 发送事件给真实 X11 宿主，使用独立 HOME、XDG、存储、Notes 数据和生成目标。运行引擎为 Rust ACE，桌面内渲染 RQ。Xvfb 没有物理刷新率证据。记录 `base2.log`、`run.log`、`runB.log`、`runC.log`、`runD.log`、`runE.log` 分别对应共用 Linux 入口的未修交互对照、首次修复、修订版、最终制品及两次同版重放。测试脚本只回放已产生的轨迹，不启动真实应用。用以下入口复核。

```bash
# 在同一工作组设置三个仓库根及专用的 CARGO_TARGET_DIR、TMPDIR，应用运行另设独立 HOME。
# AutoMan
cargo build --offline --locked -p auto --bin auto
# AutoUI
cargo build --offline --locked -p auto-ui-tools --bin auto-ui-tool --features linux-x11,auto-ui-runtime/mpv-widget,ace-vue
cargo test --offline --locked --no-run -p auto-ui-runtime -p shell-pack --lib --features auto-ui-runtime/linux-x11,auto-ui-runtime/desktop-rq-present,auto-ui-runtime/mpv-widget,auto-ui-runtime/ace-bridge
# AutoOS
cargo build --locked --offline -p os-desktop --bin ui-desktop --features auto-ui-runtime/linux-x11
cargo test --locked --offline -p os-desktop --bin ui-desktop --features auto-ui-runtime/linux-x11 --no-run
BIN="$CARGO_TARGET_DIR/debug"
"$BIN/ui-desktop" --ace-stamp-candidate "$BIN"
bash scripts/check-app-submodules.sh
python3 -B scripts/verify-app-links.py
AUTO_DESKTOP_RQHOST=0 AUTO_OS_UX_TRACE=1 AUTO_OS_ACE_ENGINE=ace bash scripts/desktop.sh iced --shared-windows --candidate-dir "$BIN"
python3 -B scripts/tests/test_desktop_ux_01.py -v
PYTHONPATH=scripts/tests python3 -B -c 'import sys; from test_desktop_ux_01 import check_trace; print(check_trace(sys.stdin,require_loops=2,require_inputs=["015-notes","011-calculator"],require=["move","switcher","restore","desktop","empty_input","reopen"]))' < "$P/runE.log"
```

宿主输入日志只记目标槽位，不记录正文。回放检查窗口代次、PID、栏序、可见集、MRU 和路由。它无法独立证明应用收到输入，须同时核对屏幕及保存结果。新应用首次调用的产品后端准备与每日用例隔离，不能混入 10 s 单例耗时。

## 现场记录与验收边界

1. **V-01 / AC-01**　旧 Linux 默认独立窗，无法验证共享合成。共用同一入口后，未改交互的宿主 2224741 在 `preCalc5.png` 呈现 5，但 Ctrl+Tab 无切换面、加区未更改工作区（`preMRU.png`、`preAdd.png`）。首次 Notes 因隔离生成根缺失退出，创建指定目录后冷后端生成 43.341 s，Cargo 约 57.72 s，ready 131.666 s。A 版再次准备后端 66.384 s。将 AUTO_UI_TOOL_BIN 指向同一候选中的 CLI，B/C 均在主窗及 Shell 前报摘要不匹配。没有降级启动。
2. **V-02 / AC-02**　先打开 Notes，在隔离标题框经剪贴板输入“甲乙”，End、Left 将光标放在两字中间。图标双击打开 Calculator，以真实按键按钮算 2+3。Ctrl+Tab 后第二项预选，Enter 回笔记，再次召唤 Esc 保持原焦点。点栏激活、右键从工作区 1 移至 2、菜单切区、最小化、点栏恢复及 Ctrl+Alt+左右往返。C 首次复用已有笔记标题导致非空前缀，保留原图 `CInserted.png`。选中全部隔离样本文字后重新从两字开始。见 `CReady.png`、`CResult.png`、`Crest.png`、`CReadback.png`。恢复显示 5，往返后在原光标插入“中”，保存并只读查询 inbox.db 的 notes.title 确认“甲中乙”。A、B 也已回读。
3. **V-03 / AC-03**　主机 2471598，仅一个映射顶层窗 0x200002。Notes 2472098 槽 1 代 1 表面 6，Calculator 2479903 槽 2 代 1 表面 7。按住便笺标题栏从 (183,49) 移至 (205,64)，切到 2 再移动并松开。没有把拖动带到计算器。切换器外点击数字键及通知外点击计算器关闭钮均只撤面板，窗口保留。露桌两次区数不变。空区 3 按 7 的投递槽为空，返回 2 仍为 5，再按 7 才到计算器（`CemptyReturn.png`、`CTab.png`，首次 620 ms 截图仍为 5，后续才见 7，未签收业务响应预算）。真实拼音预编辑未测，当时单例只验鼠标释放和迟到组合输入，普通键另见返修记录。C 记录 241 次投影、37 个输入、103 个完整往返，回放 0.047 s，未发现错误投递。该进程在额外键盘探测后退出 143，无 panic 日志，信号来源未定。C 未覆盖此后的重开，不将中断当成正常退出。B 版槽 2 关闭后 2469477 为槽 3 代 2，回放 246 个状态、17 个输入、103 轮、0.034 s。A 版 33 个状态、12 个输入、3 轮、0.040 s。
4. **V-04 / AC-04**　A 在空曲库（本地音乐 0）看到“暂无通知”，未单独证实 notify 到达宿主。Dashboard 仍为时钟、系统监视器、音乐、待办四张入口卡。真实 Launcher 2395082 和设置 2396041 都收到首帧，设置运行期触发独立 debug 后端准备，时长未单计，运行产生的忽略目录已转移到专用记录根。B 验证配置变动从暗色默认岩岸壁纸切到浅色与 `assets/icons_dark.png` 的测试副本再返回。B 在 1280×800 → 1120×736 → 1280×800 往返，scale=1。窗口大小与 DPI 分开记录。C 实测两枚任务项中心 x=268/320。grid 和 master-stack 改变选中名，矩形仍为 (52,36,870,608)、(90,74,392,530)，不计平铺通过。
5. **后续边界**　图标底部空间不足与原网格沿用交 [118](../plans/archive/118-desktop-ux-02-grid-migration.md)，静态卡交 [119](../plans/archive/119-desktop-ux-03-widgets-island.md)，平铺、切区动画、冷启动及延迟交 [120](../plans/archive/120-desktop-ux-04-workspaces-motion.md)，空通知交 [121](../plans/archive/121-desktop-ux-05-notifications-acs.md)。复验从同一启动命令分别双击图标、点击仪表盘、双窗点两种布局、启动空曲库再点铃铛。原[组合债](../plans/DEBTS.md#ace-desktop-interactions)仍 open。仅本案回归有改动，不启动上述计划。

### 同机性能基线

冷启动按发出双击前至宿主记录客户端首帧轮询，含 XTest 驱动启动和最多约 120 ms 轮询量化。B 的 Notes / Calc 为 65.712 / 3.513 s，C 为 66.450 / 3.513 s。C Notes 运行期后端 ready 为 62.378 s。C 启动前体检 0.310/0.159 s，D 体检另计。编译、签录、运行期准备和交互分别计时。

两窗各驻一区，在 X11 根窗口 (657,377) 轮询 2×2 区域首像素，以两个稳定颜色为终点。先双向预热，按 Ctrl+Alt 和方向键时取单调时钟，检测到目标像素后停 90 ms 再反向，100 个往返共 200 样本。无截图逻辑进入产品。B 版 P50/P95/P99/最大 25.188/33.720/35.466/35.923 ms，采集 23.918 s。C 版 27.560/32.650/34.927/36.246 ms，采集 24.090 s。仅比较同机同显示的画面变化，未测物理显示延迟、帧率、1/4/8 窗全矩阵或应用完成时间。`perfB.log`、`perfC.log` 保留样本。这些人工运行采样不计入日常自动用例。


### 最终制品的同版重放与退出

- C 之后再走启动脚本的 D 轮，主机 2488388、Notes 2488910 在首帧后会话与另一个驱动进程都以 143 退出。驱动没有完成后段操作。C、D 均无可归因的 panic 记录。退出码与 SIGTERM 一致，尚不知发送源。后续复审应独立记录进程寿命与退出原因。不能用后一次成功断言问题已消失。
- E 使用同一清单与二进制，直接运行 `"$BIN/ui-desktop" --apps-dir "$AUTO_OS_ROOT/apps" --shared-windows`。等待同机构建 30 s 后启动，`runE.log` 实机流程 112 s。X11 窗 0x200002 仅一扇，宿主 2517179。双击到首帧 Notes 65.183 s、Calculator 3.517 s。Notes 2517562 始终为槽 1 代 1，计算器由 2520845 槽 2 代 1 关闭后变为 2521639 槽 3 代 2。观察 `ESwitch.png`、`Erestored.png`、`ESaved.png`、`EEmpty.png`、`EReturn.png`、`EReopen.png` 及 SQLite 只读结果。按住标题栏切区后笔记矩形 (77,45,870,608)，旧区不可见。完整回放 0.032 s 通过，37 次状态、18 次输入，要求的双向两轮、移窗、切换器、恢复、露桌、空区输入、重开均命中。E 结束于测试脚本退出，未测宿主自身退出码。
- F 设置 `WINIT_X11_SCALE_FACTOR=1.25` 并追加 `--ace-launch 011-calculator` 重开，`runF.log` 记录真实 scale 1.25。物理窗 1600×1000 调至 1280×800，逻辑视口 1024×640。Ctrl+Alt+N、Ctrl+Alt+Shift+右、Ctrl+Alt+右后在 2 键入 7，显示 7。配置深浅档与壁纸从暗到亮再到暗，`Flight.png`、`Fdark.png` 可对照。应用保留自己的主题。发送 WM_DELETE_WINDOW 后观察到 rq-retire、rq-release 和 `[ui-desktop] exit ok (code 0)`，宿主 2522892 正常退出，X11 无剩余窗，全程 19 s。D/E/F 启动体检依次 0.341/0.387/0.344 s，D/E 完整来源 0.169/0.212 s。
- T-01～T-04 按 r2 的 Linux 范围交接。SD-01、SD-02 对应规范改动仅在实施树，review 复核，merge 发布。T-05、T-06 均未开展。复核首轮五份文档 12 个新增链接、候选与用例身份 0.040 s，OS/UI diff 检查 0.073/0.009 s，26 个递归子模块的独立 HEAD、干净状态与 gitlink 0.232 s。


## 测试记录

以下为最终 C，来自 `tests3.json`、`result3.log`。Rust 由上述 --no-run 的可执行文件 --list 后以 --exact 和 --test-threads=1 逐例执行。筛选 AutoUI 的 desktop_host、shell_projection、desktop_config、desktop_protocol 下的 shell_client 和 native_projector，OS 二进制筛 p064_、p113_、p117_。Python 用 `python3 -B -m unittest -v <完整 ID>`，Bash 入口以真实脚本和受控工具夹具验证，不调用构建器。单例包含进程往返、夹具、断言及清理，清理未单独计时。准备与测试分开计，表中各行总计不含准备或资源排队。

| 模块 | 执行和排除 | 准备 s | 发现 s | 测试含清理 s | 总计 s |
|---|---|---:|---:|---:|---:|
| AutoUI 桌面、配置、投影及编译客户端 | 96 个登记项通过，余 1557 未选 | 与 shell-pack 合并 | 0.007286 | 2.027478 | 2.034765 |
| shell-pack 全库 | 10/10 通过 | 9.794 | 0.004378 | 0.077782 | 0.082161 |
| ui-desktop 064 / 113 / 117 | 18/50 通过，32 未选 | 复用 16.768 | 0.002431 | 0.070390 | 0.072822 |
| test_desktop_ux_01 | 4/4 通过 | 无 | 0.003596 | 0.373266 | 0.376862 |
| test_app_links | 12/12 通过 | 无 | 0.002172 | 1.238289 | 1.240462 |
| test_desktop_launcher | 16 个 Bash 用例通过，15 个含 PowerShell 子例跳过 | 无 | 0.004260 | 1.759098 | 1.763359 |
| 子模块脚本 --self-test | 1/1 通过 | 无 | 0.000001 | 0.030795 | 0.030797 |

AutoUI 原有 `ui::shell_projection::tests::overlay_snapshots_writes_fingerprint_and_event_tags` 在 --list 重复登记，同名筛选会重复运行。按 95 个唯一名称计，本轮合计 156 个不同测试 ID 覆盖 Linux 路径，无失败。非 Linux 子例按实际跳过，未安装 pwsh。最终联合运行计时 5.603403 s，含 Python 进程启动 5.632 s，等待 0 s。最终健康门 0.310 s，完整来源 0.159 s。Windows `test_v_shell_age.py --strict-shell` 和两档真窗均未跑。

### 新增用例

下表使用 test profile 或 Python 3，无发布构建。逐例均通过 ≤10.000 s。

| 完整 ID | 核验内容 | 端到端秒 |
|---|---|---:|
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::cancelled_input_does_not_spill_into_the_next_workspace` | 切区后丢弃旧组合与匹配的鼠标释放 | 0.005534 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_records_are_exact_and_slots_are_not_app_ids` | 合法动词按槽位解析，拒绝多余参数、零值及旧记录 | 0.006518 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_switch_keeps_ids_and_has_no_phantom_desktop` | 相邻区边界与露桌不生成普通区 | 0.008563 |
| `tests::desktop_interactions::move_menu_uses_window_slot_for_both_pinned_and_running_icons` | 固定和运行图标共用真实槽位且菜单仅出现一次 | 0.014493 |
| `tests::desktop_interactions::notification_outside_press_releases_the_panel_only_once` | 外点关闭通知只发一次命令 | 0.005260 |
| `tests::desktop_interactions::running_icons_stay_next_to_workspace_controls_without_overlap` | 双图标间距 ≥44 px，逐一点击命中不同槽位 | 0.007297 |
| `tests::desktop_interactions::switcher_distinguishes_card_space_row_edge_and_outside_press` | 卡片内空白保留、行尾命中、边角取消 | 0.010408 |
| `tests::desktop_interactions::switcher_highlight_tracks_pick_click_and_escape` | 预选、前进、点击、确认与取消的强调色和命令 | 0.006257 |
| `tests::desktop_interactions::workspace_add_reprojects_without_following_and_escape_releases_chrome` | 加区不跟随，投影切区并由 Esc 释放菜单 | 0.010242 |
| `ace_host::tests::p117_shared_candidate_checks_running_host_and_shell_tool_before_launch` | 真实宿主和工具摘要检查，替换任一即拒绝 | 0.005891 |
| `tests::p117_window_modes_preserve_defaults_and_refuse_conflicts` | 验证默认模式、共享窗、独立窗与冲突 | 0.002270 |
| `test_desktop_ux_01.Assembly.test_nested_and_external_entries_cannot_be_masked_by_extra_folders` | 真实本地子模块、外部缺项、坏清单不误判 | 0.240639 |
| `test_desktop_ux_01.HostTrace.test_empty_desk_and_reopen` | 空区无接收者，拒绝已退代次 | 0.044239 |
| `test_desktop_ux_01.HostTrace.test_panel_mru_and_single_focus` | 拒绝焦点、MRU 或面板与可见性不一致 | 0.043617 |
| `test_desktop_ux_01.HostTrace.test_same_count_switch_and_round_trip` | 等窗数跨区往返，拒绝旧投影及串键 | 0.044690 |
| `test_desktop_launcher.DesktopLauncher.test_bash_shared_windows_candidate_and_vue_conflict` | Bash 候选直启、显式 RQHost 和 Vue 冲突退出 | 0.098291 |

### 构建、首败及复用

- 旧锁文件拒绝 0.215 s，按本组 Linux 依赖刷新后重跑 --locked。原入口向 CLI 传递不支持的 mpv 特性 0.038 s，改为只给图形进程所需特性。AutoMan CLI 56.201 s，生成器 test 制备 100.437 s，初版工具 23.645 s，Linux 宿主 52.497 s，签录 28.181 s。初次构建前等待约 203 s。生成器各次使用 `rust_ui::tests::regen_shell_pack`（显式 --ignored）及 `rust_ui::tests::test_shell_pack_lib_freshness`（均 --exact，每次各 1 项，288 未选），耗时依次 1.790/1.575、1.668/1.637、1.546/1.541、1.551/1.548、1.546/1.537 s。只修改 Auto 源，生成文件逐字检查。
- A 版工具、宿主、签录 43.438/23.763/27.508 s，准备前等 183 s，启动前等 152 s。第一轮 --no-run 64.118/19.197 s，制备等 41 s，执行等 10 s。联合执行 5.331660 s，外层 5.372 s。运行时 45 个登记项（含 p064_ 兼容样本）1.919212 s，Shell 8 项 0.070938 s，OS 18 项 0.066757 s，轨迹、应用、启动、体检 4/12/16/1 项依次 0.351763/1.310860/1.585137/0.024700 s。无失败。各轮 PowerShell 同前。此前独立入口夹具 0.252 s。
- B 版加测配置和投影。制备 40.755/16.768 s，工具、宿主、签录 34.954/9.385/27.802 s。临时计时器拼接错误两次在发现前退出 0.071/0.059 s，分别等待 30/111 s，修正并核语法后再跑。B 版 96/9/18/4/12/16/1 项依次 2.061686/0.069993/0.088079/0.331928/1.335207/1.616552/0.036865 s，联合 5.542631 s，外层 5.587 s。无失败。错工具拒绝 1.135 s。
- 实测发现居中列把两枚任务栏图标挤到一起。新增间距测试在 B 上首败 0.015 s（准备 10.228 s），加号中心 x=220，首项 x=758。改为按图标本身排布，C 单例 0.012 s 通过。工具、宿主、签录 15.050/0.289/27.503 s。只改变 Shell 源和同组编译包与测试，宿主和 CLI 输入未变。资源等待单列于上，未监测的独立发现、清理和早期构建阶段不折算。
