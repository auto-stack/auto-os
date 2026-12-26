# PLAN-117 · 第二轮返修与 Linux 实机复验

2026-12-26，Spark Linux ARM64。依据共享主检出 [PLAN-117](../plans/117-desktop-ux-01-window-regression.md) r2 和 `git show 76fec93:docs/reviews/plan-117-review-02.md` 的 R2-01～05，承接[首轮返修](plan-117-repair-01.md)。专树内的计划文件是建立时快照。此次只做 T-02～04，T-05 和 T-06 由复审、合入阶段接手。

## 候选与复验路径

原组 `G=/home/zpm/autostack/.wt/os-117`，AutoOS `plan-117-dev` 从 `acf9c43` 到 `5b8f0121bcb95f3ed276a3ecf1bd451f6b63b9c0`，AutoUI `os-117-dev` 从 `fdd54c16` 经 `ec6ad1e1` 到 `5696537bc18d954be74c7db3fa9e6e22eb727dea`。两仓各自提交，未调整 app、Shell 源码、gitlink 和其他计划。上一候选及清单保存在 `Q/pre`。本轮第一版 `ec6ad1e1` 的候选、运行时及测试记录另存 `Q/revA`。证据根 `P=/home/zpm/autostack/plan-artifacts/plan-117`，`Q=$P/repair-02`，`V=$P/review-02`。文内未加前缀的原始文件均相对 Q。初始检查 0.493 s，旧候选摘要 0.600 s。九个依赖检出如下，26 个递归 gitlink 逐项比对 `pins` 与二审一致，均分离且清洁。

- `auto-down` · `ec81459e1beb996235032d3f077124276cb858ab`
- `auto-get` · `0b49579e97f08d701b1271f3b40519bd17c5209c`
- `auto-jade` · `acf9780bd427dfb47a1fc849935574c0ce2ac2b7`
- `auto-lang` · `9f5d791fd376bc279acd7a9b56ce62fc7d9faf3c`
- `auto-lookup` · `536787cb1b5a82cd1d801b20361c61be415e33be`
- `auto-man` · `599270eb59ebb91496cabc829ef39daa451a41d1`
- `auto-musk` · `54e9b1689058a704fce691631739361c4067884f`
- `auto-parser` · `1f0973b43a43837f3229ef71b751ac5a1a14ff1c`
- `auto-web` · `f5ea2536d59ec9147fb449eab28cabcbab81c5ae`

| 第一版制品 | BLAKE3 | SHA-256 |
|---|---|---|
| `auto-ui-tool` | `a8562f8526c42fc57e4ee45b95ed77e7e7132701438c488f83d8b9e87330f31b` | `83b67f1f518729fdc4f824a2fccc11e03299c2518d96d4ecf162680a5ffb720e` |
| `ui-desktop` | `c72b0380cf01ba28bf8bac36929c2f0913b95e3c68ad00c63928feeeec35d542` | `f2844b7428b04e5275a8b162e6b89105e41170b9c6e2e6e4157e1a1ba125836a` |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

| 最终制品 | BLAKE3 | SHA-256 |
|---|---|---|
| `auto-ui-tool` | `b0c989a92fe79bf0aca26d38c0179e9eb98922aecd98057113a4de9443ca5018` | `0111cf797f1ca248381d4d1e02ea6d7cb0874cc33ad47ad8ba71628c93cb8b77` |
| `ui-desktop` | `7c94c49227739b51f4fec72e161ec9491b112ac103d98b0271db0bb6ab6bd6ce` | `f9e899996fdf12f38b4db003b8957ee3a827c8e557fb060e04368a987624b823` |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

`AUTO_LANG_ROOT`、`AUTO_UI_ROOT`、`AUTO_MAN_ROOT`、`AUTO_OS_ROOT` 分别指向原组同名真实检出，`CARGO_TARGET_DIR=$P/target`。已有 AutoMan CLI 及同组生成的 Shell 未变，复用 [Shell 生成一致性](plan-117-repair-01.md#回归范围与耗时) 证据。本轮重编工具、宿主和包含新增断言的 Shell 测试。两仓复用现有包，AutoUI 在运行时显式依赖静态 Atom，Linux X11 功能启用 iced_winit 和已有 libloading。首次手填 OS 锁文件中多列了可选依赖，`--locked` 拒绝（0.219 s）。`cargo tree --offline -p os-desktop --features auto-ui-runtime/linux-x11 --depth 0` 解析 0.390 s，仅新增 auto-atom 一行。加 `--locked -i iced_winit --depth 2` 确认实际使用 0.14.1（0.215 s）。

```bash
# 组内原检出，Q/env.sh 给出完整变量。增量开启，按下列次序执行，日常测试不启动 GUI。
cd "$G/auto-ui"
cargo build --offline --locked -p auto-ui-tools --bin auto-ui-tool --features linux-x11,auto-ui-runtime/mpv-widget,ace-vue
cd "$G/auto-os"
cargo build --locked --offline -p os-desktop --bin ui-desktop --features auto-ui-runtime/linux-x11
BIN="$P/target/debug"
"$BIN/ui-desktop" --ace-stamp-candidate "$BIN"
cd "$G/auto-ui"
cargo test --offline --locked --no-run -p auto-ui-runtime -p shell-pack --lib --features auto-ui-runtime/linux-x11,auto-ui-runtime/desktop-rq-present,auto-ui-runtime/mpv-widget,auto-ui-runtime/ace-bridge
rustc --edition=2024 --test crates/patches/iced_wgpu/src/window/desktop_output.rs -o "$Q/output-test"
cd "$G/auto-os"
cargo test --locked --offline -p os-desktop --bin ui-desktop --features auto-ui-runtime/linux-x11 --no-run
# 不继承实际账户、桌面与存储。XDG 路径取短名以满足 Linux 域套接字长度。
env -u DISPLAY -u WAYLAND_DISPLAY -u AUTO_OS_ROOT HOME="$Q/test-home" TMPDIR="$Q/tmp" XDG_RUNTIME_DIR="$P/r2" python3 -B "$Q/runner.py" cases2.json
```

## 受影响范围

第一版整机占用检查见 revA 下的  `preparation.log`、`prep-tests.log`、`short.log`。首轮轮询 40 秒仍忙，下一轮 139.695 秒后启动工具制备，OS 锁校正后再等 49.807 秒，测试制备等 107.305 秒，联合执行前等 73.7 秒。中间处理脚本及发起命令间隔另计。未抢占并发工作。Debug 工具 56.404 s、宿主 24.555 s、签录 30.326 s、SHA-256 0.513 s。运行时及 Shell 共用 test 制备 56.474 s，OS 9.205 s，独立输出 0.228 s。未在语言仓跑测试或生成文档。

最终版同命令执行。工具 27.021 s、宿主 16.441 s、签录 27.470 s、SHA-256 0.376 s。测试制备等其他冒烟任务 44.875 s 后开始，运行时和 Shell 合计 37.340 s、OS 8.503 s、输出 0.207 s。构建及测试联合前整机检查约 0.06 s 和 0.086 s，均未额外排队。

联合运行从预编译日志取二进制，`--list` 后按 `--exact --test-threads=1` 逐例启动。运行时选 desktop_host、desktop_config、shell_projection 和 desktop_protocol 的 shell_client、native_projector、rqhost，OS 选 p064、p113、p117，Shell、输出和列明的 Python 脚本全选，另做子模块自测。各项含子进程启动与回收，清理未独立计时。第一版 207 个 ID，192 完整通过，15 个 Bash 通过但本机无 pwsh，PowerShell 子例跳过。零失败。联合内部 9.019261 s，含 Python 外壳 9.075 s。与原 193 项取差集新增 14 项，最长 0.054802 s。

| 模块 | 执行 / 未选 | 完整通过 | 失败 | 部分跳过 | 发现 s | 执行含回收 s | 总计 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| `auto_ui_runtime-e637bc41536a4236` | 131 / 1546 | 131 | 0 | 0 | 0.015821 | 4.676009 | 4.691831 |
| `shell_pack-480defe3dc90e0cb` | 14 / 0 | 14 | 0 | 0 | 0.004529 | 0.110555 | 0.115085 |
| `ui_desktop-0ddbc2e19e2395b6` | 18 / 32 | 18 | 0 | 0 | 0.005841 | 0.087067 | 0.092909 |
| `output` | 4 / 0 | 4 | 0 | 0 | 0.001406 | 0.005446 | 0.006853 |
| `test_desktop_ux_01` | 11 / 0 | 11 | 0 | 0 | 0.006207 | 0.748282 | 0.754490 |
| `test_app_links` | 12 / 0 | 12 | 0 | 0 | 0.001216 | 1.560148 | 1.561365 |
| `test_desktop_launcher` | 16 / 0 | 1 | 0 | 15 | 0.002441 | 1.764038 | 1.766480 |
| `submodule-self` | 1 / 0 | 1 | 0 | 0 | 0.000001 | 0.026967 | 0.026968 |

最终版 208 个 ID，193 完整通过，15 个跳过 PowerShell 子例，失败 0。联合内部 8.171723 s，含启动与退出 8.215 s。配置和实机操作的额外检查单列。

| 最终模块 | 执行 / 未选 | 完整通过 | 失败 | 部分跳过 | 发现 s | 执行含回收 s | 总计 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| `auto_ui_runtime-e637bc41536a4236` | 132 / 1546 | 132 | 0 | 0 | 0.016226 | 4.381502 | 4.397729 |
| `shell_pack-480defe3dc90e0cb` | 14 / 0 | 14 | 0 | 0 | 0.005667 | 0.095621 | 0.101290 |
| `ui_desktop-0ddbc2e19e2395b6` | 18 / 32 | 18 | 0 | 0 | 0.005087 | 0.063826 | 0.068913 |
| `output` | 4 / 0 | 4 | 0 | 0 | 0.001325 | 0.005195 | 0.006521 |
| `test_desktop_ux_01` | 11 / 0 | 11 | 0 | 0 | 0.010210 | 0.663279 | 0.673489 |
| `test_app_links` | 12 / 0 | 12 | 0 | 0 | 0.001241 | 1.282864 | 1.284106 |
| `test_desktop_launcher` | 16 / 0 | 1 | 0 | 15 | 0.002306 | 1.607881 | 1.610189 |
| `submodule-self` | 1 / 0 | 1 | 0 | 0 | 0.000001 | 0.027079 | 0.027080 |

### 本轮新增用例

Rust 均为 test，脚本均为 Python 3 -B。下表为 `cases2.json` 的单项墙时，含准备、断言和退出，最终 15 项最长 0.048679 s，每项均通过 10 秒门限。另扩展原 `ui::desktop_config::tests::legacy_migration_requires_absent_file_and_cold_start`，损坏数组不可触发迁移（两版 0.039051 / 0.032116 s），以及 `tests::desktop_interactions::running_icons_stay_next_to_workspace_controls_without_overlap`，真实底板必须先绘且包含两个图标（两版 0.005350 / 0.005930 s）。

| ID | 行为与判据 | 第一版 s | 最终版 s | 结果 |
|---|---|---:|---:|---|
| `test_desktop_ux_01.HostTrace.test_physical_hold_crosses_focus_without_new_press` | 独立按放区间拒绝重编号和复投，要求回焦后有重复及释放 | 0.054802 | 0.045684 | ok |
| `test_desktop_ux_01.HostTrace.test_picker_must_not_commit_a_covered_switcher` | 拒绝双层、暗改窗序，接受单层原序返回 | 0.054393 | 0.048679 | ok |
| `ui::desktop_config::tests::damaged_atom_never_replaces_the_snapshot_or_file_and_can_recover` | 坏数组、坏注释保持原文及快照，修复后恢复保存 | 0.049104 | 0.035506 | ok |
| `ui::desktop_config::tests::escaped_atom_config_reloads_and_round_trips_a_quoted_selection` | 合法转义引号热读与选图后由 AtomParser 读回 | 0.023661 | 0.027372 | ok |
| `ui::desktop_config::tests::ordinary_save_preserves_unknown_fields_and_removes_only_the_optional_key` | 通用保存保留未知键，正确移除可选键和处理 u64 版本 | 0.026488 | 0.023318 | ok |
| `ui::desktop_config::tests::packed_wallpaper_save_preserves_neighbours_comments_and_nested_values` | 同行首中末、注释、CRLF、嵌套值和重开后读值 | 0.038995 | 0.028524 | ok |
| `ui::desktop_config::tests::wallpaper_edit_refuses_ambiguous_or_structured_target_without_writing` | 重复键或复合目标拒写，原文不动 | 0.038718 | 0.017919 | ok |
| `ui::iced::renderer::desktop_host::desktop_rq::tests::taskbar_edges_block_covered_clients_and_own_both_button_releases` | 真实 FrameReady，左右键边缘命中及对应松手均不漏给下层 | 0.011606 | 0.012258 | ok |
| `ui::iced::renderer::desktop_host::desktop_rq::tests::taskbar_follows_front_frame_across_resize_scale_and_overlays` | 缩放、前帧变动和浮层下的限位与边外路由 | 0.011555 | 0.011352 | ok |
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::settings_picker_retires_switcher_before_routing_enter_or_late_selection` | 两窗预选后热请求，Enter 与迟到的选择不改焦点和 MRU | 0.012144 | 0.007998 | ok |
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::settings_picker_waits_for_shell_menu_and_keeps_exposed_origin` | 等待菜单收起，不重开，保持原露桌态 | 0.009162 | 0.005320 | ok |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_external_release_rearms_only_the_released_key` | 按真实 X 键位只重置已松开的键 | 0.007677 | 0.006521 | ok |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_late_or_failed_focus_query_cannot_retire_another_press` | 过期或失败的查询不能撤销新按压 | 0.009014 | 0.008823 | ok |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_release_away_allows_immediate_repress_before_focus_reply` | 失焦期间先按住再松开，回焦快照尚未返回就再次按下必须配对送达 | 未加入 | 0.007347 | ok |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_unmarked_repeat_cannot_transfer_text_or_revive_a_shortcut` | 未标记的重复跨回焦后同窗、换窗、换区和 D/N 不复活 | 0.006816 | 0.007524 | ok |


## Linux 实机

在本机独立 Xvfb X11 显示 `:172`、`:173`、`:174`（1920×1200×24，禁 TCP，不复位）使用 XTest。显示由各驱动自行创建，以锁文件 PID、进程身份和显示号校验归属。独立 HOME、XDG、VM 存储、`AUTOOS_DESKTOP_CONFIG`、`NOTES_DATA_DIR`、Auto 生成目录及缓存。每次启动都先跑 `bash scripts/check-app-submodules.sh` 与 `python3 -B scripts/verify-app-links.py`，29 个有效入口不缺 pac.at，25 项完整验证。入口如下。

```bash
AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 AUTO_OS_ACE_ENGINE=ace \
 AUTO_OS_RQ_METRICS=1 AUTO_OS_RQ_TRACE=1 AUTO_OS_UX_TRACE=1 \
 bash scripts/desktop.sh iced --shared-windows --candidate-dir "$P/target/debug"
```

默认为 1280×800 逻辑像素，`WINIT_X11_SCALE_FACTOR` 分别为 1 和 1.25。以 GB10 Vulkan 580.82.09、Rust ACE 真实进程和同窗 RQ 呈现。Xvfb 无实体显示器刷新或触控证据。下列为独立端到端操作，含上层候选检查、应用动态生成和用户操作等待，不并入日常用例。可在同机从组内 OS 根加载 `source "$Q/env.sh"`，以 `python3 -uB "$Q/config.py" B-new` 等重放，参数须为不存在的子目录，同一显示号的驱动串行运行。截图和宿主日志在各子目录，驱动输出另存同名 .out。

### R2-01、R2-02 · T-03、04 / AC-04

首轮以行首和引号位置猜测属性，同行邻项及合法转义未覆盖，结构完整性也不能由末尾大括号证明。本次 `desktop_config/source.rs` 用静态 AtomParser 读完整块。扫描只为目标值取原文范围、处理已有注释及旧表示。锁内重新读盘，按范围替换，完整复解析并核对期望属性与子节点后原子写入。异常读取不迁移，歧义和复合目标拒写。没有引入执行式求值或修改设置仓。

- `config.py B`。1.25 倍初值同二审 B，深色为组内 assets/icons_dark.png，浅色为 assets/aunix/basalt-tide-wallpaper-v1.png。右击 (75,72)、选 (96,253)、点 (610,840)，每次等 1.25 s。换图前后用原文仅替换两处深图路径，和实存字节逐字节比较。Packed、Middle、Last、Separated 四种均相等，保存后 SHA-256 前缀依次为 512aa8f925d8a8ec、e777b4ad9a284084、c2babe4f2eadfac8、de022e9c65672b8a。保留 dock_pinned、notes_enabled、行尾及块注释和未知转义键。重读断言另见静态解析器单测。
- `B/BrokenArray.at` 中以未闭合数组替代未知值。显式选择后 `BrokenSaved.at` 仍为 350 B、481f53e4618ef007，面板保留。非法 UTF-8 为 344 B、1b67b76eab190200。坏数组、缺右括号、文件消失时都保留深图。合法 `custom_keep : "A\"B"` 与无转义对照均正确进入浅色。恢复后可继续选图。
- 按二审区域 (900,145)～(1420,560) 取 RGB SHA-256 前缀。深色及切到空浅槽为 83f9950f83ea2d7f，浅色及切到空深槽为 4b19d11c0df63fac，旧单值仍显示深图。图标区域 (15,10)～(145,748) 初值及清空为 7c6fecdfe5782256，计算器和便笺单选分别为 aece78224a233e12、081c4f0c9bb69532。单击未拉起应用，双击后 1600×1000 调至 1280×800，新建二区、移窗、切区后槽 1 计算器显示 7。B-audit.log 的 49 个状态、11 个输入、6 次选择面返回及图像校验通过，耗时 0.060 s。最终版 `config174.py B2` 和 B2-audit.log 复核 49 状态、11 输入、6 次返回，耗时 0.067 s。六组 Saved.at 与 B 逐字节相等。

### 版本与场景对应

- 第一版 `auto-os 5b8f012` 和 `auto-ui ec6ad1e1` 对应 B、A、A2、VK、O。A 的初次启动含便笺后端生成 52.525 s、增量 dev 编译区间 52.556～114.885 s 和组合校验。从发出双击后等待便笺首帧 159.485 s，计算器 6.665 s。第二轮切区后，驱动设置“中”并立刻回读不等，在发送 Ctrl+V 前中断。驱动退出 1，宿主正常退出 0。此轮不记完整业务通过。保留 `live.py` 与 A.out。改为读取剪贴板确认就绪后才发送，原文不匹配仍中断。A2 (`live2.py`) 从已制备目录等待 73.031 s 和 3.498 s。重放 329 状态、712 输入、104 次往返，0.210 s。回焦后重复丢弃 15、23、22 次，热切 200 次 P50/P95/P99 为 27.518/34.441/36.630 ms，发现 F6 立即重按被吞，见下文。
- 最终版 `auto-os 5b8f012` 和 `auto-ui 5696537b` 对应 B2、F、S、VKfinal。只追加 X11 旧按压释放核实及回归。机器占用检查 A2 前等 161.12 s，F 前等 127.49 s，包含前置脚本排队和独立取证。在 F 前另一等待计时器也被进程筛选器计入，手工终止该自建 sleep，尚未启动桌面，计时器状态 130。最终配置对照 B2 使用独立 `:174`、独立存储和 HOME，与 F 冷启动并行，结束后才开始热态计时。各驱动墙时见后表。为避免覆盖，S 用 `finalscale.py`，以 F 作为 1 倍对照。原排队的 Scale 未执行，不计通过。
- 错工具对照直接将 `AUTO_UI_TOOL_BIN` 指向同组 debug/auto，执行 `"$BIN/ui-desktop" --apps-dir "$G/auto-os/apps" --shared-windows`。两版分别要求 BLAKE3 前缀 a8562f8526c42fc5 和 b0c989a92fe79bf0，实际为 7101ee57193457d2。均在启动子进程前拒绝，退出 1。见 mismatch、mismatch-final 下的 replay.log。

### 最终版应用与工作区 · T-02～04 / AC-01～04

- F 的 `final.py` 以 1280×800、1 倍启动。X 窗口 0x400002 及唯一宿主 61194，双击 (57,545) 和 (34,55)。便笺 62863 为槽 1、代 1、表面 6，矩形 (52,36,870,608)。计算器 72143 为槽 2、代 1、表面 7，矩形 (90,74,392,530)。便笺后端于 42.268 s 生成，42.298 s 进入编译，42.530 s 编译结束，63.378 s 后端就绪。缓存情况下首帧等待分别 67.464 与 3.616 s。并行 B2 期间的冷开仅作记录，不与其他轮做性能排名。
- 便笺新建并粘贴“甲乙”，End、Left 留中间光标。点 2、+、3、= 后计算器为 5。Ctrl+Tab 预选、Enter 切回便笺，Esc 取消与外点后未误触下层。点击 (220,750) 追加二区，右击栏项 (320,750) 移窗，切到二区，最小化再从栏恢复，回一区，二区再回一区。粘贴“中”并保存。只读打开 inbox.db 执行 `select title from notes` 得“甲中乙”。按住鼠标换区、空区输入、关窗重开、跨区激活、连续露桌与两种壁纸返回都保留独立截图和状态。
- 热态取样与前次同法。以 2 ms 间隔读取 X 根窗 (657,377) 标记像素，在两区间做 100 对 Ctrl+Alt+方向键，记录方向键按下至目标像素首次出现。F/perf.log 200 项 P50/P95/P99/max 为 28.298/34.659/37.424/42.955 ms。Xvfb、strace 和轮询计入读数，不能外推实体刷新、动画或其他平台。不在本案判后续性能门限。
- F 退出 0。F-audit.log 全轨迹回读 0.279 s。337 状态、725 输入、104 次往返。包含 5 次切换器、3 次移窗、1 次最小化恢复、3 次空区输入、1 次跨区松键、1 次从空区松键、20 次按放配对、5 次选择面关闭和同区、跨区各一次重激活。槽 2 退出后重开变为槽 3、代 2、PID 81008、表面 8。重新激活不增进程。重开前的旧按压没有转投。未见双焦点、身份混用或面板下层误提交。

### R2-03 · T-02、03 / AC-02、03

上一轮宿主和检查器都在失焦时忘掉按压，且相信事件的 repeat 标志。X11 回焦后的首个重复可能与新按压同形。本次按物理键保留失效的原序号并撤销归属，在窗口线程用实际 Xlib 连接核对原有按压。按 winit 的物理码转换，不按键盘布局或字符猜测。只返回已松开的旧序号，旧轮次回调不能删除其他按压。不打开额外显示连接，非 Xlib 句柄不调用 Xlib。

- 在 `scripts/tests/test_desktop_ux_01.py` 中，失焦只取消旧归属。`check_refocus_hold` 独立读取驱动单次按放包围的行，不从产品分配的序号切分区间。要求首按目标、失焦、回焦目标、回焦后的重复以及最终松手。该反例在首次重复前已转移焦点或消费快捷键，之后只能丢弃。用 `V/A4/Check.log` 2889～3198 与 `V/A2/Start.log` 4709～4941 回灌，均报缺少物理释放却有第二次 down。完整 A4 还在 3272 行报面板重叠。三项旧轨迹反控共 0.115 s，见 old-oracle.log。
- A2 在 X11 根窗松开 F6，等 320 ms 还焦后 480、40 ms 再按成功。但 0 ms 时，第二次按下被归为 225 的重复并丢弃。此处没有转投，确实漏了一次新按。第一次查询发生在回焦之后，旧键若已再次按下，仅凭该快照不能区分。这也是即使 A2-audit.log 的轨迹检查通过，仍需继续返修的原因。
- 最终修订在失焦期间用已有的 30 ms 宿主 Tick，仅在仍有未结束的原按压时核实释放，两次查询至少间隔 50 ms。回焦仍立即核实。未保存其他键位，不记录键值、字符或键盘快照。验证驱动的物理键位检查仅针对其自己注入的键，生产轨迹未扩展到输入内容。查询失败或完全落在两次采样之间的松开再按仍无法可靠区分，此时保守抑制到下次释放。未验证 Wayland 和 Windows 回焦。
- 复验时启动 X11 自动重复，数字 7 延时 480 ms、12 Hz（同区复验为 18 Hz）。从便笺按下后 130 ms 点 (320,750) 到计算器，留 1,250 ms，再失焦给根窗 330 ms，回焦按住约 1,200 ms 才释放。另以 18 Hz 按住 Ctrl+Alt+D，620 ms 后确认露桌，失焦约 270 ms，回焦再按住 1,250 ms。详见 `final.py` 和 `F/intervals.jsonl`，每行是日志名、场景、按下前行数、释放排空后行数、源槽和回焦目标。按日志原行执行 `check_refocus_hold(lines[start:end], source=source, destination=dest)`。另在 `check_trace` 中强制两轮与两应用输入、移窗、切换器、恢复、露桌、空区按下和松开、重开、按放配对、跨区释放、菜单输入、两种选择面返回、同区及跨区重激活。

最终 F 的 Check.log 第 6874～7119 行、7128～7326 行、7894～8182 行分别为跨区 7、露桌 D 和同区 7。驱动核对 X 键位，回焦后 15、23、21 次重复都未交给应用或触发新快捷键。数字区 (165,172)～(468,258) 在 Five、Stay、ReFocus、AfterD、StaySame、ReSame、OriginalBar 七图均为 39e54f88e55e2f35，仍显示 5。D 保持露桌至下一次主动按压。F6 窗外释放后先等 320 ms 再回焦，分别加 480、0、40、0、0、0、0 ms 重按。7 组都得到新序号和应用按放对，五次立即重按分别为 226、230、232、234、236。Ctrl 和 Alt 先松的 D/N 也能重新触发，N1～3 区数依次为 4、5、6。

### R2-04 · T-02、03 / AC-02～04

热请求和桌面菜单共用同一打开入口，直接撤销切换器快照，避免先发布回焦。旧选择确认无快照可提交。桌面菜单或其他面板仍占有输入时先保留请求，等 Shell 确认关闭再打开。检查器拒绝多个互斥面板和窗口集合未变时的返回顺序漂移。

同区两窗，计算器在前，Ctrl+Tab 预选便笺。将 wallpaper_request 改为 "5" 或 "6"，等 1.5 s，Enter 后依次使用 Esc、外点 (311,532) 两种对照。检查 Pick、DoublePanel、Enter、End 的面板互斥、借用露桌、应用无焦点及焦点恢复。R2-03 的画面摘要也覆盖两次返回后的计算值。

F 两次均从 MRU [2,1] 进入预选。DoublePanel5、Enter5、DoublePanel6、Enter6 都只有选择面，临时露桌，无焦点和可切入窗口。End5 与 End6 均恢复槽 2、非露桌和 [2,1]。

### R2-05 · T-03、04 / AC-03、04

旧输入保留区固定 56 像素，没包含底板边距和实际内容。现从 CHROME_WID 的可见前帧取底板，统一窗口限位、左右键命中与松手消费。Shell 测试锁定首绘底板包含窗口图标，首帧前 56 仅作布局预留。缩放与调整尺寸均跟随新前帧。F 与 S 均先展开 Paste，再拖到屏幕底部。记录的 ux-state 依投影变化输出，单独拖动不会立即更新，故矩形取下一次点击变更焦点的状态，同时比对截图。

- F 拖动 (170,89)→(170,286)，最终 (90,197,392,530)，下边恰在 y=727，未再伸至 744。左点 (268,737) 和 (268,750) 都回便笺，点 (320,750) 回计算器。右击 (320,737) 与 (320,750) 均出栏菜单。y=727、781 在底板，782、783 已在背景。BarDrag、EdgeResult、L727、L781、L782、L783 的结果区 (165,295)～(468,381) SHA-256 前缀均为 a4d41bee5b40e391。y=726 在栏外，左点可命中计算器的 0，结果区变为 935768966a000a16，保留阳性对照。
- S 用 `finalscale.py` 在 1.25 倍、1600×1000 复验。宿主 92562，便笺 95970 与计算器 112628 的首帧分别等 72.700 和 3.496 s。展开 Paste 后仍为 5，拖到底部后逻辑矩形仍为 (90,197,392,530)。物理坐标 (335,921) 和 (335,938) 均回槽 1，右击 (400,921) 和 (400,938) 均出栏菜单。y=909、977 在底板，978 已在背景。区域 (207,372)～(584,460) 的 Before、Left909、Left977、Left978 均为 b0f651da3a6fee05，Left907 可达应用，变为 53f76196fce1a709。S-audit.log 共 18 状态、15 输入，回读 0.187 s。

### 143 与 InvalidSurface 取证

- 原 C 的宿主 2471598 到末次日志写入约 255.34 s，1,245 次 rq-present，D 的 2488388 约 90.46 s、26 次。对照 `review-01/runA.log` 约 370.1 s、1,402 次后正常退出。以宿主启动整数秒和日志 mtime 估算，缺失终止后等待信息，不能由这些差异推出统一的宿主超时或帧数上限。也不能用宿主时长代替外层会话寿命。上轮 R3（3384447）两次配置失败后退出 1，R4（3385516）在约 47 s 后报 X 连接中断。R3 时显示仍在，之后才断开，不能把后一次断显作为前一次首错的证据。
- `VK/GPU1.log` 到 `GPU6.log` 为单独的调试观测。两版分别对应 `VK` 与 `VKfinal`。在隔离的 `:173`、单独 HOME 下，`ICED_BACKEND=wgpu VK_LOADER_DEBUG=error,warn`，`probe173.py` 保留 desktop_main 和候选，仅通过 desktop_program 用 GDB 启动同一 ui-desktop（`-nx --batch --return-child-result -iex "set auto-load off" -x "$Q/probe.gdb" --args`）。不附加到其他进程。按可执行文件中 ash 的 create_swapchain 符号，核对 ARM64 间接调用返回后、转换为 Rust Result 前的首条指令，读取 VkResult。两版分别重新定位，偏移均为 88 字节，见 `revA/probe-site.log` 和 `probe-site.log`。换制品必须重新定位。调试样本不计时延。
- 按 1.25、1.25、1、1、1.25、1 重开，每次出帧后依次调为 1184×718、1600×1000、1280×800、1480×920、1280×800。两组合计 12 次首次创建、60 次调整的 `vkCreateSwapchainKHR` 返回值全部为 0，12 个宿主均正常退出。相同的 libEGL DRI3 警告在成功样本也存在。设备和窗口尺寸记录不支持将首错单独归于缩放档或超限。
- 依据本机锁定源码 `wgpu-hal 27.0.4/src/vulkan/device.rs:552–574` 和 `wgpu-core 27.0.3/src/device/global.rs:2034–2048`，Vulkan 表面丢失、初始化失败、原生窗口占用都可能到达相同的 InvalidSurface。首审 B 和上一轮 R3 缺同次 VkResult，正常返回不能区分历史原因。待同症状时将该值、前后 X 存活、宿主及显示的信号来源和等待状态对齐。保留已有输出闸门，不添加无限重试，不把后端降级当作硬件首帧。
- 本轮 `outputs173.py O` 与 VK 使用各自的显示生命周期和数据根。O 的信号实验绑定 `ec6ad1e1` 的已签录制品，最终键位识别修订未改输出、启动和清理代码。O 在 A2 热态计时后开始，和后半段功能走查分显示并行，时长不相加。旧存储在文件缺席时迁出 `011-calculator`，旧单值重开不被改写。两档正常重开 6/6 出帧并退出 0。分别在创建和运行时请求 8250×275，均因超过设备上限 8192 明确退出 1，后者已经首帧并运行计算器。限制 `WGPU_BACKEND=dx12` 时默认后端有可见替代输出，退出 0，无 wgpu 首帧。再指定 `ICED_BACKEND=wgpu` 时创建上下文失败退出 1。均无取未配置纹理的 panic 或退出 101。
- `O.trace` 用 `strace -f --seccomp-bpf -tt -e trace=exit_group,wait4,kill,tgkill -e signal=SIGTERM,SIGHUP,SIGINT,SIGKILL,SIGABRT,SIGSEGV` 记录。TermHost 在单一可见窗口和 Shell 出现后校验本次父链、制品路径及 X 窗口 PID。17:37:18.602，监督进程 17032 只向自建宿主 25148 发 SIGTERM，宿主记录 SI_USER、si_pid=17032，随后死于信号 15，25125 和 25122 经等待均退出 143，Shell 25613 已消失。同显示下 AfterTerm 正常出帧和退出。另一对照仅结束自建 Xvfb 17035，显示进程退出 0，观察端报告 ConnectionClosedError，宿主 X connection broken，启动链退出 1。此实验重现了 143 的一种真实路径，也将其与断显区分开。未取得历史 C、D 的信号来源，不能反推同因。

## 驱动与启动耗时

含准备、操作、等待和退出回收，各驱动实耗依次为 B 88.002 s、A 211.144 s、A2 257.310 s、VK 58.156 s、O 112.572 s、F 259.657 s、B2 83.588 s、VKfinal 63.500 s、S 107.793 s。显示退出等待均返回 0。F 与 B2 分显示并行，VKfinal 在 F 热测后与 S 有重叠。A 在粘贴前中断，O 含主动失败对照。最终 Rust 格式检查 0.056 s，依赖、子模块、差异及制品摘要核对 1.013 s。

启动分项如下，单位秒。每次按顺序先跑两道健康闸门。启动墙时从发起到 wait，含观察、交互和关闭，不与驱动总墙时累加。

| 会话 | 子模块 | 来源 | 启动至退出 | 启动链返回 |
|---|---:|---:|---:|---:|
| 错工具 · 第一版 | 0.407 | 0.199 | 1.132 | 1 |
| 错工具 · 最终版 | 0.325 | 0.166 | 1.102 | 1 |
| B/B | 0.6111 | 0.35582 | 84.9904 | 0 |
| A/Check | 0.65382 | 0.39585 | 209.9707 | 0 |
| A2/Check | 0.5747 | 0.3378 | 255.6318 | 0 |
| VK/GPU1 | 0.55194 | 0.28335 | 9.8546 | 0 |
| VK/GPU2 | 0.34366 | 0.17931 | 8.9362 | 0 |
| VK/GPU3 | 0.3511 | 0.16463 | 8.9569 | 0 |
| VK/GPU4 | 0.33237 | 0.16872 | 8.4661 | 0 |
| VK/GPU5 | 0.34386 | 0.16222 | 8.4419 | 0 |
| VK/GPU6 | 0.3381 | 0.18182 | 8.9886 | 0 |
| VKfinal/GPU1 | 0.32472 | 0.17926 | 8.8856 | 0 |
| VKfinal/GPU2 | 0.33424 | 0.1723 | 8.9563 | 0 |
| VKfinal/GPU3 | 0.34011 | 0.19594 | 9.1983 | 0 |
| VKfinal/GPU4 | 0.56635 | 0.27901 | 9.635 | 0 |
| VKfinal/GPU5 | 0.61442 | 0.26676 | 13.1591 | 0 |
| VKfinal/GPU6 | 0.55667 | 0.26913 | 8.8802 | 0 |
| O/Cold | 0.5599 | 0.30414 | 5.8941 | 0 |
| O/Old | 0.6077 | 0.29454 | 5.7117 | 0 |
| O/Over | 0.59485 | 0.32688 | 4.4568 | 1 |
| O/LiveResize | 0.58841 | 0.34198 | 10.9314 | 1 |
| O/Restart1 | 0.58979 | 0.36854 | 5.8117 | 0 |
| O/Restart2 | 0.61928 | 0.35991 | 5.844 | 0 |
| O/Restart3 | 0.61513 | 0.32526 | 5.7658 | 0 |
| O/Restart4 | 0.60641 | 0.30425 | 5.7857 | 0 |
| O/Restart5 | 0.61997 | 0.34665 | 5.8114 | 0 |
| O/Restart6 | 0.59678 | 0.3239 | 5.7735 | 0 |
| O/NoVulkan | 0.62724 | 0.35994 | 14.1417 | 0 |
| O/WgpuOnly | 0.59782 | 0.30859 | 3.979 | 1 |
| O/TermHost | 0.58777 | 0.3385 | 5.6457 | 143 |
| O/AfterTerm | 0.61729 | 0.33823 | 5.8457 | 0 |
| O/Disconnect | 0.72478 | 0.4061 | 5.8038 | 1 |
| B2/B | 0.56816 | 0.3456 | 81.5463 | 0 |
| F/Check | 0.6064 | 0.29261 | 258.4889 | 0 |
| S/Scale | 1.04065 | 0.53813 | 105.4911 | 0 |

## 交接与未覆盖面

- T-02～04 的 Linux 证据对应 AC-01～04。R2-01～05 已按二审反例修复，交由独立复审。规范增量限于 [SD-01](../specs/shell/rqhost-assembly-and-fidelity.md) 和 [SD-02](../specs/shell/showdesk-ux-polish.md)。用本轮两仓搭配重建，不能只换工具、宿主或锁文件。回退以首轮的两仓组合 `acf9c43`、`fdd54c16` 为单位，保留用户配置，禁止覆盖为测试样本。该组合有二审已知缺陷，不能用回退替代验收。
- 本轮只走 X11 共享窗，未测实体屏、真实拼音预编辑、Wayland 或 Windows x64 125% / 175%。V-03 走按住鼠标后切区。未改动的启动器、设置、平铺、四张 mini 及空曲库通知沿用[最初 V-04 记录](plan-117.md)，不把已有缺口记为本次恢复。仍按[路线](../roadmaps/autoos-desktop-experience.md#ux-01)分工。历史 143、InvalidSurface 首错和断显见[组合债](../plans/DEBTS.md#ace-desktop-interactions)，不销账。
- T-05 在原组独立复验两类配置、外部按放区间、立即重按、两窗预选与设置热请求、两档边界、失败对照及两份规范。T-06 未启动。无其他计划、应用仓写入、合入或推送。
