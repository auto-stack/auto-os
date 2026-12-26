# PLAN-117 r2 · 第二轮返修后的 Linux 正式复审（第 3 次）

2026-12-26（UTC+8） · 第 3 次 · `review_scope: final` · `verdict: pass` · [归档计划](../plans/archive/117-desktop-ux-01-window-regression.md) · [首次复审](plan-117-review.md) · [二次复审](plan-117-review-02.md)

**通过（Linux r2 范围内放行，交 T-06 merge 收口）。** R2-01～R2-05 全部修复项与新增对抗用例均在原专树、已签录 debug 制品与隔离 Linux X11 显示上独立复验通过，AC-01～AC-04 满足批准的 r2 Linux 验收契约，SD-01/SD-02 规范增量与实测一致。Windows x64 125%/175% 按 r2 用户指示继续暂缓；GB10+Xvfb 偶发 Vulkan 初始化失败（`vkCreateDevice`/`InvalidSurface`）与历史两次退出码 143 均取得进一步因果定位，但按组合债规则继续保持 `open`、不销账。

## 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity / Gemini），无本案实施与前两轮返修上下文，独立读代码、核制品、写脚本并在私有显示 `:175` 执行真实 GUI 交互与信号/输出探查。仅复审 PLAN-117，未修改产品源码、测试代码、子模块指针或 `specs.json`，未合入、未推送、未触碰主检出已有 PLAN-126 历史。
- **批准计划快照**：共享主检出 `/home/zpm/文档/ChatGPT/auto-os`（`main@01ad53eb20ca9e3373aae028135b2eab7332f875`）的 `docs/plans/117-desktop-ux-01-window-regression.md`（blob `194872bdf18a168f36d2b726a309a7391252c544`）。由 `# [PLAN-117]` 到 `## 9. 复审记录` 标题行（含换行）的 UTF-8 原字节 SHA-256 为 `965ca9dd24ad2595ab76b40b2382ec66e1a36c9f43d8d11aa0f79b73b5dee98f`，与批准的 r2 语义指纹一致。工作交接以 `git show 53f1813:docs/reports/plan-117-repair-02.md` 为准。

| 原树（相对 `/home/zpm/autostack/.wt/os-117`） | 分支 | base / 二审 | reviewed_commit |
|---|---|---|---|
| `auto-os` | `plan-117-dev` | `117a1b11839b0a24a3636dac5c5a6a661235b075` / `acf9c43` | `53f1813462d381e70eaa666da19752093a56a143`（代码 `5b8f012`） |
| `auto-ui` | `os-117-dev` | `054fe4b4638af8a74a3d0902b0bef375d4e460ca` / `fdd54c16` | `5696537bc18d954be74c7db3fa9e6e22eb727dea`（含 `ec6ad1e1`） |

- **9 个只读依赖仓与 26 个递归子模块**：`auto-down@ec81459e1beb`、`auto-get@0b49579e97f0`、`auto-jade@acf9780bd427`、`auto-lang@9f5d791fd376`、`auto-lookup@536787cb1b5a`、`auto-man@599270eb59eb`、`auto-musk@54e9b1689058`、`auto-parser@1f0973b43a43`、`auto-web@f5ea2536d59e` 全部 detached 且干净。26 个递归子模块与 `repair-02/pins` 逐项一致且干净。核对 `auto-ui/README.md` 已包含 AutoOS PLAN-117 跨仓反链。
- **制品与证据根**：`P=/home/zpm/autostack/plan-artifacts/plan-117`，本轮独立证据在 `R3=$P/review-03`（短 IPC 路径 `$P/r3`、`r3c`、`r3l`、`r3s`、`r3p`、`r3d`）。初核 1.119 s、裁决前复核 0.850 s，全树与三件已签录制品均未漂移：

| 候选制品（`$P/target/debug`） | `ace-candidate.json` BLAKE3 | 独立重算 SHA-256 |
|---|---|---|
| `auto-ui-tool` | `b0c989a92fe79bf0aca26d38c0179e9eb98922aecd98057113a4de9443ca5018` | `0111cf797f1ca248381d4d1e02ea6d7cb0874cc33ad47ad8ba71628c93cb8b77` |
| `ui-desktop` | `7c94c49227739b51f4fec72e161ec9491b112ac103d98b0271db0bb6ab6bd6ce` | `f9e899996fdf12f38b4db003b8957ee3a827c8e557fb060e04368a987624b823` |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

- **运行环境与覆盖边界**：Spark Linux ARM64、NVIDIA GB10 Vulkan 580.82.09、私有 `Xvfb :175`（1920×1200×24、`-nolisten tcp -noreset`）、XTest 注入、真实 Rust ACE 进程与编译 Shell、独立 HOME/XDG/配置/存储/SQLite 数据根。未覆盖物理显示器刷新、硬件键盘、原生 Wayland、真实中文输入法预编辑及已暂缓的 Windows x64 125%/175%。

## R2-01～R2-05 与 AC 独立复验

### 1. R2-01 / R2-02 · 配置解析与无损保存（AC-04）

审计 `auto-ui/crates/auto-ui-runtime/src/ui/desktop_config/source.rs`、`desktop_config.rs` 并对照 `auto-lang/crates/auto-atom/src/parser.rs` 语法。确认使用 `AtomParser` 做全块静态解析、按词法位置仅替换标量目标值、写前完整复解析校验 `props` 与 `kids` 一致性，无执行式求值。

独立驱动 `R3/r3_config.py Config2`（1.25×，先通过 `check-app-submodules.sh` 与 `verify-app-links.py`，3 个会话 `B`/`Restart`/`Cold` 均退出 0）：
- **R2-01 无损保存**：`Packed`、`Middle`、`Last`、`Separated` 及本轮新增对抗样本 `Complex`（CRLF 换行、带引号键与中间块注释 `"wallpaper_path_dark" /* } */: /* : */`、嵌套子块 `child { ... }`、对象数组 `extra: [{...}]`、行尾 `#` 注释与 `// eof`）五组选图保存后，与“原文仅替换目标深色路径为浅色路径”**逐字节相等**（`Complex` SHA-256 前缀 `354bbf1645d0036c`）。随后重开 `Restart` 直接从 `ComplexSaved.at` 冷启，背景摘要 `4b19d11c0df63fac` 与浅图一致，证明重启后读值不丢项。
- **R2-02 语法与损坏拒写**：合法转义 `custom_keep : "A\"B"` 与 `wallpapers_dir : "a\\b/\"c\" # //"` 热读后立即切换浅色（`4b19d11c0df63fac`）。损坏数组 `BrokenArray`（350 B / `481f53e4618ef007`）、未闭合块注释 `BadComment`（354 B / `ee3340eda21de745`）、重复键 `DupKey`（418 B / `a45f605834c9af21`）、非标量目标 `StructVal`（361 B / `cbf696c76e3ba27a`）以及非法 UTF-8、截断、缺席文件，均保持上一有效画面；前四项显式点击选图后全部拒绝写盘、磁盘原字节不变、选择面保持打开。
- **F-01 / F-06 / F-07 对照**：双向空槽（`EmptyLight` 保 `83f9950f83ea2d7f`，`EmptyDark` 保 `4b19d11c0df63fac`）、旧单值 `Single`、冷启动缺席迁移 `Cold`（从旧存储迁入 `011-calculator`）及单击选中/清除（`CalcMark` `aece78224a233e12`、`NoteMark` `081c4f0c9bb69532`、`Clear` 回到 `7c6fecdfe5782256`，不启动应用）全部通过。

### 2. AC-01～03 与 R2-03 / R2-04 / R2-05（1.0× `Live4` + 1.25× `Scale1`）

先记录试跑：`Live1` 因独立脚本漏设 `CARGO_HOME`/`RUSTUP_HOME` 导致便笺首次后端构建失败（`VM_SESSION_FATAL`）；`Live2` 与 `Live3` 分别因新增对抗步骤的测试坐标/断言误设早退（已保留日志不隐藏）。补齐环境与坐标后 `Live4`（1.0×，234.6924 s，退出 0）与 `Scale1`（1.25×，96.5209 s，退出 0）全项通过：
- **AC-01 装配与双应用实况**：唯一可见 X11 顶层窗 `0x400002`（`AutoOS Desktop`），便笺与计算器真实进程启动、重激活无新增进程。便笺新建粘贴 `"甲乙"` → 两轮跨区往返 → 插入 `"中"` 保存，只读不可变 SQLite `select title from notes` 回读 `[('甲中乙',)]`；计算器 `2+3=5` 贯穿全程。错工具对照（`Probe2/mismatch.log`，`AUTO_UI_TOOL_BIN` 指向同组 `auto`，1.1284 s）在启动子进程前明确报 `blake3 期望 b0c989a92fe79bf0 实得 7101ee57193457d2` 并退出 1。
- **AC-02 / R2-03 物理持键跨焦点与立即重按**：
  - 全轨迹 `test_desktop_ux_01.check_trace` 通过（146 状态、328 输入、3 轮、5 切换器、3 移窗、1 最小化恢复、9 露桌、10 菜单、6 选择面、22 键配对、1 重开、1 跨区释放、1 空区释放、1 同区及 1 跨区重激活，耗时 0.0038 s）。
  - 外部按放区间 `check_refocus_hold` 全部通过：`ReFocus`（跨区持 `7`、回焦丢弃 14 次重复）、`DHoldBack`（持 `Ctrl+Alt+D` 跨失焦回焦丢弃 22 次重复且维持露桌，后续主动按压退出）、`ReSame`（同区持 `7`、回焦丢弃 21 次重复）。计算器结果区 `(165,172,468,258)` 在 `Five`/`Stay`/`ReFocus`/`AfterD`/`StaySame`/`ReSame`/`OriginalBar` 七图全部稳定 `39e54f88e55e2f35`。
  - 窗外松开 `F6` 立即重按：320 ms 离焦后 480/0/40/0/0/0/0 ms 重按 7 组、以及本轮新增的 120 ms 短离焦后 0 ms 重按 2 组，**9/9 均生成新 `seq` 并向焦点应用配对投递 `down`/`up`**。已知边界（完全落在 50 ms 离焦轮询间隙内或查询失败时保守抑制至下次释放）已在 SD-01 与报告明示。
- **R2-04 面板互斥与设置热请求**：
  - 同区双窗计算器在前（`mru=['2','1']`），`Ctrl+Tab` 打开切换器后外写 `wallpaper_request`（`"5"`、`"6"`），均立刻撤销切换器（`switcher=false, picker=true, desktop=true, focus=null`）；按 `Enter` 无效；分别经 `Esc` 与外点 `(311,532)` 关闭后精确恢复 `focus=2, mru=['2','1'], desktop=false`。
  - **新增对抗（桌面菜单叠加壁纸请求）**：空白右键打开菜单（`menu=true`）期间外写 `wallpaper_request : "9"`，等待 1.5 s 保持 `menu=true, picker=false` 不重叠；按 `Esc` 收菜单后待办选择面自动开启（`picker=true, menu=false, desktop=true`）；再按 `Esc` 恢复 `focus=2, mru=['2','1']`。
- **R2-05 任务栏边缘命中与窗口限位**：
  - **1.0×（`Live4`）**：计算器展开 Paste 拖到底部后逻辑矩形为 `[90, 197, 392, 530]`，底边限位于 `y=727`。左点 `y=737`（图标上沿）与 `750`（中心）切焦便笺；`y=727`/`781`（底板边距）与 `782`/`783`（栏下背景）均不穿透；结果区 `(165,295,468,381)` 在 `BarDrag`/`EdgeResult`/`L727`/`L781`/`L782`/`L783` 六图均为 `a4d41bee5b40e391`。阳性对照 `y=726`（栏外 1 px）命中计算器 `0`，变为 `935768966a000a16`。
  - **1.25×（`Scale1`）**：轨迹 18 状态 / 15 输入通过。左点物理 `y=921`/`938` 切焦便笺，`909`/`977`/`978` 不穿透，结果区 `(207,372,584,460)` 在 `ScaledBefore`/`ScaledLeft909`/`ScaledLeft977`/`ScaledLeft978` 均为 `b0f651da3a6fee05`；阳性对照 `y=907` 命中计算器，变为 `53f76196fce1a709`。右键 `921`/`938` 出栏菜单、`978` 出背景菜单、`907` 落回计算器。

## 退出码 143 与 `InvalidSurface` 深度追查

### 1. 退出码 143 信号路径区分（`Probe2`）

| 对照实验 | 发送方式 | 退出状态 | 日志含 `Terminated` | 含 `[ui-desktop] exit` | 与历史 `runC`/`runD` 比对 |
|---|---|---|---:|---:|---|
| `HYP_A_HOST_ONLY` | 仅向 `ui-desktop`（PID `536192`）发 `SIGTERM` | `143` | **是**（`bash` 包装层打印） | 否 | **不符**（`runC.log`/`runD.log` 末尾均无 `Terminated`） |
| `HYP_B_PGID` | 向 `scripts/desktop.sh` 整进程组发 `SIGTERM` | `-15`（shell 等价 `143`） | **否** | 否 | **高度吻合**（帧间截断、无 `Terminated`、无宿主退出行，且能同步终止同会话驱动如 `runD`） |

`scripts/desktop.sh:28-133` 以非 `exec` 子 shell 运行宿主：仅杀宿主时存活的 bash 会向 stderr 输出 `Terminated`，而历史 `runC.log`/`runD.log` 均无此行，且 `runD` 的伴随驱动同样返回 143。本轮对照排除了“仅宿主单独收到 SIGTERM 而启动脚本存活”以及“仅断开 X 显示（返回 1）”两种路径，将历史 143 进一步收敛至**外层执行会话/调度器对整进程组发出的 `SIGTERM`**。因历史现场缺失发送方 `si_pid` 与外层超时日志，无法倒推唯一发送者，组合债继续保留 `open`。

### 2. `InvalidSurface` 与 `vkCreateDevice` 偶发失效实况追查

本轮在无 GDB 减速的常规启动中**现场复现了此前历史日志中的两种偶发图形故障**：
1. **静默回退软件后端根因（`Config1` + `diag-wgpu`）**：`18:58:13` 的 `Config1` 默认后端无 `[desktop-rq] device ready` 与 `first wgpu present`（与历史 `repair-01/A3/R4.log`、`review-02/Output/Old.log` 形态一致）。`18:58:59` 立即以 `ICED_BACKEND=wgpu VK_LOADER_DEBUG=error,warn` 运行 `diag-wgpu`，捕获底层明确错误：
   `[Vulkan Loader] ERROR | DRIVER: terminator_CreateDevice: Failed in ICD libGLX_nvidia.so.0 vkCreateDevice call`（两档 limits 均失败）。证实此前无 WGPU 日志的静默回退是由 `libGLX_nvidia.so.0` 的 `vkCreateDevice` 偶发失败触发 `iced_renderer` 软件降级所致。
2. **限内 `InvalidSurface` 现场复现与 F-08 防护实证（`diag-wgpu2`）**：`18:59:31` 在隔离 `XDG_*` 与全新 `:175` 上，`vkCreateDevice` 成功（GB10 Vulkan 580.82.09），随即在合规尺寸 `1600x1000` 上复现 `Surface::configure -> Invalid surface` 两次；**F-08 输出状态机按设计释放旧面、限重建一次、锁存终态、阻断 `get_current_texture` panic 101、收回子进程并明确退出 1**（零 101、零残留进程）。
3. **后续连续稳定与压测**：紧接其后从 `19:00:25` 至 `19:24:21`，共 **22 次连续 WGPU 启动全部正常出帧**——包括 `diag-vkresult2` GDB 探针 4/4（`vkCreateSwapchainKHR return=0`）、`Config2` 3/3、`Live1..4` 4/4、`Scale1` 1/1、以及 `Probe2` 的 `Stress1..10` 10/10（1.25×/1.0× 交替高速重开 + 30 次实时 resize，`invalid_surface=0`）。此外 `Probe2/OverLimit`（8250×275 > 8192）准确报超限并退出 1，无 101 panic。
4. **结论与债处理**：Spark GB10（统一内存常驻 41.9 GiB VLLM）+ Xvfb（无 DRI3）环境下，`libGLX_nvidia.so.0` 存在偶发瞬态初始化失效（`vkCreateDevice` 或 `vkCreateSwapchainKHR`）。F-08 已确保失效时零 panic 101、零孤儿进程、可诊断退出 1；底层 NVIDIA Vulkan/Xvfb 偶发首错仍留于 `DEBTS.md#ace-desktop-interactions`（`open`，不销账），后续需在无 GDB 减速下借助轻量截获器在复现瞬间记录同次 `VkResult`。

## 独立回归测试与计时（Test Discipline）

复用第二轮返修在普通 `dev`/`test`（`CARGO_INCREMENTAL=1`）下预备的 4 份测试二进制（未触发任何构建、无 `--release`、日常用例经审计无可达隐式编译或 `auto-lang` 测试/文档生成）。启动前校验整机占用：首次避让 `plan-1493`（`m6_c1_workload_cost.py`）与 `plan-1482`（`cargo build`），正式启动前占用等待 `0.015 s` 后放行。4 份测试程序独立 SHA-256 核验 `1.432 s`（见 `R3/test-bins.sha256.json`）。所有用例以 `--exact --test-threads=1` 单进程独立测时，短 `XDG_RUNTIME_DIR=$P/r3`，无 `DISPLAY`/`WAYLAND_DISPLAY`/`AUTO_OS_ROOT`。

| 测试模块 / 实际范围 | 结果（执行 / 排除） | 预备/构建 s | 发现 s | 执行含清理 s | 总计墙时 s |
|---|---|---:|---:|---:|---:|
| `auto_ui_runtime-e637bc41536a4236`（desktop_host/config/projection + protocol） | 132 过 / 0 败（排除 1538） | 复用（0） | 0.032084 | 4.769410 | 4.801494 |
| `shell_pack-480defe3dc90e0cb`（全选） | 14 过 / 0 败（排除 0） | 复用（0） | 0.004798 | 0.096431 | 0.101230 |
| `ui_desktop-0ddbc2e19e2395b6`（p064/p113/p117） | 18 过 / 0 败（排除 32） | 复用（0） | 0.005953 | 0.060475 | 0.066428 |
| `repair-02/output-test`（全选） | 4 过 / 0 败（排除 0） | 复用（0） | 0.001103 | 0.004036 | 0.005139 |
| `test_desktop_ux_01.py`（全选） | 11 过 / 0 败（排除 0） | 无（0） | 0.045921 | 0.626101 | 0.672022 |
| `test_app_links.py`（全选） | 12 过 / 0 败（排除 0） | 无（0） | 0.043950 | 1.411575 | 1.455525 |
| `test_desktop_launcher.py`（全选） | 1 全过 / 15 仅 Bash 过（缺 pwsh 跳过 PS 子例） / 0 败 | 无（0） | 0.045923 | 1.581492 | 1.627415 |
| `check-app-submodules.sh --self-test` | 1 过 / 0 败（排除 0） | 无（0） | 0.000000 | 0.024540 | 0.024540 |
| **联合总计**（另计占用等待 `0.015 s`） | **208 执行：193 全过、15 部分跳过、0 失败** | **0（复用）** | **0.179732** | **8.574059** | **8.755129** |

- **全案 56 项新增用例 ≤10.000 s 门限**：对照基线 `117a1b1` / `054fe4b4` 盘点全部新增 56 项（`auto-os` 14 + `auto-ui` 42；初轮 16 + 首返 25 + 二返 15），全部通过且最长仅 `1.005368 s`（`picker_ignores_opening_release_and_requires_a_fresh_outside_click`）。第二轮返修新增 15 项逐例实测如下（最长 `0.053626 s`）：

| 第二轮返修新增用例 ID | 验证行为与判据 | Profile | 复审实测 s | ≤10s 门限 |
|---|---|---|---:|---|
| `test_desktop_ux_01.HostTrace.test_physical_hold_crosses_focus_without_new_press` | 外部按放区间拒重编号/复投，要求回焦重复与释放 | Python 3 -B | 0.053626 | Pass |
| `test_desktop_ux_01.HostTrace.test_picker_must_not_commit_a_covered_switcher` | 拒双层重叠与窗序漂移，接受单层原序恢复 | Python 3 -B | 0.032429 | Pass |
| `ui::desktop_config::tests::damaged_atom_never_replaces_the_snapshot_or_file_and_can_recover` | 坏数组/坏注释保快照与原文，修复后可恢复保存 | Rust test (dev) | 0.035578 | Pass |
| `ui::desktop_config::tests::escaped_atom_config_reloads_and_round_trips_a_quoted_selection` | 转义引号热读与选图后经 `AtomParser` 读回 | Rust test (dev) | 0.027531 | Pass |
| `ui::desktop_config::tests::ordinary_save_preserves_unknown_fields_and_removes_only_the_optional_key` | 通用保存保未知键/注释、删可选键与 `u64` 版本 | Rust test (dev) | 0.025165 | Pass |
| `ui::desktop_config::tests::packed_wallpaper_save_preserves_neighbours_comments_and_nested_values` | 同行首中末、注释、CRLF、嵌套值与重开读值 | Rust test (dev) | 0.028394 | Pass |
| `ui::desktop_config::tests::wallpaper_edit_refuses_ambiguous_or_structured_target_without_writing` | 重复键或非标量目标拒写、原文不动 | Rust test (dev) | 0.025530 | Pass |
| `ui::iced::renderer::desktop_host::desktop_rq::tests::taskbar_edges_block_covered_clients_and_own_both_button_releases` | 前帧底板左右键边缘命中与释放不穿透 | Rust test (dev) | 0.015722 | Pass |
| `ui::iced::renderer::desktop_host::desktop_rq::tests::taskbar_follows_front_frame_across_resize_scale_and_overlays` | 缩放/调尺寸/浮层下的限位与边外路由 | Rust test (dev) | 0.008143 | Pass |
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::settings_picker_retires_switcher_before_routing_enter_or_late_selection` | 预选时热请求撤销切换器，Enter/迟到确认不改序 | Rust test (dev) | 0.010834 | Pass |
| `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::settings_picker_waits_for_shell_menu_and_keeps_exposed_origin` | 菜单占有输入时挂起请求并保持露桌归属 | Rust test (dev) | 0.005852 | Pass |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_external_release_rearms_only_the_released_key` | 按 X11 物理键位仅重置已松开的键 | Rust test (dev) | 0.005965 | Pass |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_late_or_failed_focus_query_cannot_retire_another_press` | 过期或失败的查询不能撤新按压 | Rust test (dev) | 0.005714 | Pass |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_release_away_allows_immediate_repress_before_focus_reply` | 失焦期松键后回焦立刻重按可配对送达 | Rust test (dev) | 0.007312 | Pass |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::x11_unmarked_repeat_cannot_transfer_text_or_revive_a_shortcut` | 未标记重复跨回焦不转投文本或不复活快捷键 | Rust test (dev) | 0.005831 | Pass |

- **检查器灵敏度反控**：以现版 `test_desktop_ux_01.py` 回灌二审真实失败日志 `review-02/A4/Check.log`（2889～3199 行与全文）和 `review-02/A2/Start.log`（4709～4942 行），三条均在 `0.006 s` 内精确拒绝（`second down without physical release`、`overlapping modal input owners`）。
- **未重跑 / 沿用说明**：未重跑 `test_shell_pack_lib_freshness`（Shell 源码 `shell/*.at` 与编译包自首轮返修后未变，沿用 `acf9c43` 证据）；未重跑热切 200 次性能统计（沿用同版 `repair-02` `F/perf.log` 的 P50/P95/P99/max = 28.298/34.659/37.424/42.955 ms）；启动器/设置/平铺/四张静态卡/空通知沿用 `236d649:docs/reports/plan-117.md` 的基线分工；Windows 侧严格脚本与 125%/175% 实测按 r2 指示暂缓。

## 验收映射与冻结文档增量

| 验收 / 复审项 | 结论 | 核心证据 |
|---|---|---|
| AC-01（单窗双应用与候选校验） | **Pass（Linux）** | `Live4` 单顶层窗、`('甲中乙',)` SQLite 回读、`5`、`Probe2/mismatch.log` 拒错工具 |
| AC-02（两轮往返、MRU 与露桌） | **Pass（Linux）** | `Live4` 3 轮往返、切换器/移窗/最小化恢复、R2-03 & R2-04 复验通过 |
| AC-03（零错投/零穿透/单焦点） | **Pass（Linux）** | `Live4` + `Scale1` + `check_trace` + `check_refocus_hold` 全过，9/9 F6 立即重按，双档栏边界零穿透 |
| AC-04（配置/外观/重开/债留存） | **Pass（Linux）** | `Config2`（R2-01/02 + `Complex` + `Restart` + `Cold`）、`diag-wgpu2`/`Probe2` F-08 无 101，组合债保 open |
| R2-01～R2-05 | **全部闭环** | 5/5 独立复现原场景与扩展对抗例均通过 |

| 冻结文档增量（`auto-os@53f1813`） | Blob | 复审裁决 |
|---|---|---|
| SD-01 · [共享合成 §4](../specs/shell/rqhost-assembly-and-fidelity.md) | `e51fba05eb5674546bbc8311ea914859aba70091` | **批准随 T-06 发布**。X11 回焦键位核实与底板命中限位描述与实测一致 |
| SD-02 · [P041](../specs/shell/showdesk-ux-polish.md) | `e99895f430e6e4297adda8b4d6e5d4e38d4edb35` | **批准随 T-06 发布**。切换器/菜单与壁纸热请求顺序、静态 Atom 无损编辑及拒写规则与实测一致 |
| 路线与台账（`autoos-desktop-experience.md` / `DEBTS.md`） | `a318672b...` / `bcab125c...` | **批准范围**。无 `specs.json` 写入；`supersedes_spec_components` 维持两份现行源、`new_spec_components: []`、`touched_goals: []` |

## 遗留边界与 T-06 合入前待办

1. **T-06 merge 专属关门项**：按跨仓串行合入规则依次落地 `auto-ui` (`os-117-dev@5696537b`) 与 `auto-os` (`plan-117-dev@53f1813`)，正式发布 SD-01/SD-02、同步 UX-01 路线最终状态与 `DEBTS.md` 链接、写入交付报告并归档 PLAN-117，按 `wt-guard.sh` 规范清理工作树。
2. **持续跟踪的开放项（不阻断本案 Linux r2 复审，不销账）**：
   - Windows x64 125% / 175% 及 `test_v_shell_age.py --strict-shell` 实测（按 r2 指示暂缓，单列补验）。
   - Spark GB10 + Xvfb 下 `libGLX_nvidia.so.0` 偶发 `vkCreateDevice` / `InvalidSurface` 底层首错与历史两次 143 外层进程组发送方归因（已在 `DEBTS.md#ace-desktop-interactions` 保持 `open`）。
   - 物理屏刷新、Wayland、真实拼音预编辑、四张活卡/通知/平铺（分属 PLAN-118～124）。
