# PLAN-117（UX-01）交付报告

2026-12-26（UTC+8） · `plan_revision: 2` · `status: archived` · [归档计划](../plans/archive/117-desktop-ux-01-window-regression.md) · [第三次正式复审（pass）](../reviews/plan-117-review-03.md) · [桌面体验路线](../roadmaps/autoos-desktop-experience.md#ux-01) · [组合债台账](../plans/DEBTS.md#ace-desktop-interactions)

## 1. 实际交付范围

按 r2 用户指示，本案在 **Spark Linux ARM64 共享桌面窗口（X11 / Xvfb + GB10 Vulkan + 生产 Rust ACE）** 范围内完成两窗两区与桌面交互回归修复并归档：

- **两窗两区与窗口身份**：打通编译 Shell（`shell/{shell,desktop,switcher}.at`）与 AutoUI 宿主（`desktop_host.rs`、`desktop_rq.rs`、`crates/shell-pack`）的工作区新增、切区、移窗（`send_to`）、每区 MRU、最小化再激活、临时显示桌面往返与同版投影修订；关窗重开按槽位与代次隔离，错工具摘要在孵化前拒绝。
- **输入、焦点与面板路由**：修正回焦物理持键跨焦点串键（含窗外释放后立即重按按需核实）、切换器与设置热请求壁纸选择面互斥、桌面菜单与待办选择面串行退让、任务栏底板统一限位与边缘防点击穿透（1.0× 与 1.25×）。
- **配置无损写回与图形输出防护**：基于 `auto-atom` 静态解析的壁纸与配置原位无损保存（保邻项、注释、转义、CRLF、嵌套块；坏语法/重复键/非标量/坏 UTF-8 拒写且不替换运行画面）；Linux `iced_wgpu` 输出状态机阻断 `InvalidSurface` 后的未配置取帧 `panic 101`。
- **规范增量**：随合入发布 SD-01（[`rqhost-assembly-and-fidelity.md`](../specs/shell/rqhost-assembly-and-fidelity.md)）与 SD-02（[`showdesk-ux-polish.md`](../specs/shell/showdesk-ux-polish.md)），两份规范增量经第三次独立复审签收且合入前复核逐字节一致。

## 2. 跨仓提交与 `range-diff` 映射

按跨仓串行合入规则，先合入 **AutoUI (`master`)**，再合入 **AutoOS (`main`)**。两仓变基前后的完整映射如下：

### AutoUI（`os-117-dev` → `master` `5757db65c142b8e14a629b9466d0c84cad3a742c`）

基线由 `054fe4b4` 变基至 `master@7628a783`，`git range-diff 054fe4b4..5696537b 7628a783..5757db65` **7/7 提交全部为 `=` 精确等价**，随后在专树执行 `git checkout master && git merge --ff-only os-117-dev` 快进合入：

| 复审前提交（`os-117-dev`） | 变基合入提交（`master`） | `range-diff` | 摘要 |
|---|---|---|---|
| `eb176965` | `c7a0a2b2` | `=` | reconcile shared workspace windows, input and compiled shell surfaces |
| `49c1407e` | `d41659b2` | `=` | pin dock spacing and click targets in the regenerated shell |
| `92f2414c` | `fc66d60f` | `=` | guard Linux desktop presentation on valid surface configuration |
| `69276db6` | `c46a1f8c` | `=` | keep configuration, key ownership and desktop overlays consistent across workspaces |
| `fdd54c16` | `47794d54` | `=` | require a fresh outside click before dismissing the wallpaper picker |
| `ec6ad1e1` | `ca4fee94` | `=` | preserve Atom settings and isolate interrupted keys, overlays and taskbar input |
| `5696537b` | `5757db65` | `=` | retire released X11 presses before an immediate refocus keydown |

### AutoOS（`plan-117-dev` → `main`）

基线由 `117a1b1` 变基至 `origin/main@ecffc20`（`1fa8b0b` 中已被 `origin/main` 收录的 `apps.pins.json` 块干净消解，其余 8 个实施/报告提交经 `range-diff` 与主线上下文等价），随后按顺序补入第三次正式复审提交、变基后 1 行 `Cargo.lock` 依赖对齐及本交付归档提交：

| 复审前提交（`plan-117-dev` / `main`） | 变基后提交（`plan-117-dev` → `main`） | 说明 |
|---|---|---|
| `1fa8b0b` | `31de882` | 对齐 manifest / 校验测试（`apps.pins.json` 已在 `origin/main` 落地） |
| `bef924c` | `b8aa69c` | Linux 共享窗启动入口与 X11 构建 |
| `e703b3d` | `3b5a00d` | 接通工作区与 MRU 动作及宿主轨迹校验 |
| `682ce79` | `0c1cd54` | 任务栏图标间距与工作区按钮可读性 |
| `236d649` | `8bc6409` | 初轮 Linux 实测报告、SD-01/SD-02、路线与债台账 |
| `96e0bf2` | `d7bc64c` | 首轮返修：菜单锚点、选区与真实焦点切换校验 |
| `acf9c43` | `96be05b` | 首轮返修报告与输出诊断 |
| `5b8f012` | `5ba979b` | 二轮返修：外部按放区间与双层面板归属测试 |
| `53f1813` | `5d6f25f` | 二轮返修报告、SD-01/SD-02 刷新与剩余输出诊断 |
| `0caaf67`（复审 #3） | `9e9e8f1` | 摘入第三次正式独立复审（`verdict: pass`） |
| — | `f143688` | 对齐 `auto-lang@f660cce03c`（`auto-host-runtime` 增 1 行 `"blake3"` 依赖） |
| — | 归档交付提交 | 本交付报告、路线与 `DEBTS.md` 同步、归档计划及链接回查 |

### 规范合同核对（`canonical_verified`）

- `docs/specs/shell/rqhost-assembly-and-fidelity.md`：git blob `e51fba05eb5674546bbc8311ea914859aba70091`（与复审通过版 `53f1813` 完全一致）
- `docs/specs/shell/showdesk-ux-polish.md`：git blob `e99895f430e6e4297adda8b4d6e5d4e38d4edb35`（与复审通过版 `53f1813` 完全一致）
- 未创建或修改遗留 `specs.json`。

## 3. 变基后刷新验证与计时

因两仓变基（且 `auto-ui@master` 同步至 `auto-lang@f660cce03c`、`origin/main` 含 `auto-acs-studio` 与兄弟仓 `auto-tools@339b0b45`），合入前按 `test-discipline.md` 在普通 `dev`/`test`（`CARGO_INCREMENTAL=1`、`--offline --locked`）刷新全部制品、健康门、208 项联合回归与实窗冒烟（证据见 `plan-artifacts/plan-117/merge-01`）：

### 变基后签录制品（`ace-candidate.json`）

| 制品 | BLAKE3 | SHA-256 | 预备墙时 s |
|---|---|---|---:|
| `auto-ui-tool` | `ae53ab31abc86724e968e2b7780661cc018f82e39225650ee98cdd94974c5d3e` | `2c5a2a123534924544f75e55532f51b72a721c126f3755e3d090f06a4b944851` | 66.880 |
| `ui-desktop` | `c0e312e2a830bfa58bc984ef6294d3afbbc9293530f59121a6b37089396e70dd` | `e82cd6c930d3d715e7de83d40ea3e57535a4895049133608ea80e3a2df6eee72` | 45.793 |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | 复用（stamp `28.132`） |

其余测试二进制预备：`prep_ui_tests` `76.510 s`、`prep_output_test` `0.225 s`、`prep_os_tests` `12.354 s`。

### 组合健康门与实窗冒烟

- `bash scripts/check-app-submodules.sh`：`31/31` 通过（含 `auto-acs-studio` 与只读兄弟检出 `auto-tools@339b0b45`），耗时 `0.352 s`。
- `python3 -B scripts/verify-app-links.py --metadata-only`：通过，耗时 `0.056 s`。
- `python3 -B scripts/verify-app-links.py`：`26/26` 全验通过，耗时 `0.177 s`。
- 私有 `Xvfb :175` 实窗冒烟：错工具摘要反控拒启退出 `1`；共享桌面冷启 `LIVE_BOOT_OK` 耗时 `5.980 s`（唯一 X11 顶层窗 `0x400002`、`first wgpu present`、干净退出 `0`）。

### 变基后 208 项联合回归（`merge-01/cases-merge.json`）

整机占用核验等待 `0.016 s`，所有用例单进程 `--exact --test-threads=1` 独立测时，**208 执行（193 全过、15 仅 Bash 通过且因缺 `pwsh` 跳过 PowerShell 子例、0 失败）**，全集最大单例 `0.819517 s`（既有 `ensure_ready_spawns_with_backoff`），全案 56 项新增用例最大 `0.512593 s`（`picker_ignores_opening_release_and_requires_a_fresh_outside_click`），全部远低于 `≤10.000 s` 门限：

| 模块 | 执行 / 排除 | 结果 | 发现 s | 执行 s | 合计 s |
|---|---|---|---:|---:|---:|
| `auto_ui_runtime`（desktop_host/config/projection + protocol） | 132 / 1548 | 132 过 / 0 败 | 0.013302 | 4.411613 | 4.424915 |
| `shell_pack` | 14 / 0 | 14 过 / 0 败 | 0.005311 | 0.102224 | 0.107535 |
| `ui_desktop`（p064/p113/p117） | 18 / 54 | 18 过 / 0 败 | 0.004630 | 0.081710 | 0.086340 |
| `output-test` | 4 / 0 | 4 过 / 0 败 | 0.002005 | 0.004590 | 0.006594 |
| `test_desktop_ux_01.py` | 11 / 0 | 11 过 / 0 败 | 0.056236 | 0.675657 | 0.731892 |
| `test_app_links.py` | 12 / 0 | 12 过 / 0 败 | 0.027888 | 1.265160 | 1.293048 |
| `test_desktop_launcher.py` | 16 / 0 | 1 全过 / 15 缺 pwsh 跳 PS / 0 败 | 0.030286 | 1.551966 | 1.582251 |
| `check-app-submodules.sh --self-test` | 1 / 0 | 1 过 / 0 败 | 0.000000 | 0.033285 | 0.033285 |
| **联合总计**（另计占用等待 `0.016 s`） | **208 / 1602** | **193 全过 / 15 部分跳过 / 0 败** | **0.139658** | **8.126205** | **8.267186** |

完整实机多场景重放（`Config2`、`Live4`、`Scale1`、`Probe2`、二审 3 条反例拒绝、143 信号对照及 `InvalidSurface`/`vkCreateDevice` 追查）详见[第三次正式复审报告](../reviews/plan-117-review-03.md)。

## 4. 剩余限制与开放债务

1. **Windows x64 125% / 175% 与 `test_v_shell_age.py --strict-shell`**：按 r2 用户指示继续暂缓，未以 Linux 结果签收 Windows，保留在 [`DEBTS.md#ace-desktop-interactions`](../plans/DEBTS.md#ace-desktop-interactions)（`open`）。
2. **历史退出码 143**：第三次复审经 `HYP_A_HOST_ONLY` / `HYP_B_PGID` 信号对照将历史 `runC`/`runD` 日志形态收敛至外层会话对整进程组发送 `SIGTERM`，但历史现场无 `si_pid` 与调度器外层日志，继续保留 `open`。
3. **Spark GB10 + Xvfb 偶发 Vulkan 初始化失败**：第三次复审现场复现了 `libGLX_nvidia.so.0 vkCreateDevice` 偶发失败（静默回退软件后端）及限内 `InvalidSurface`（证实 F-08 零 `panic 101`、零孤儿进程、明确退出 `1`），随后 22/22 连续 WGPU 启动正常；底层驱动/Xvfb 偶发首错仍留于 `DEBTS.md#ace-desktop-interactions`（`open`）。
4. **物理显示器刷新、硬件键盘、原生 Wayland、真实中文输入法预编辑**：未在本轮覆盖；四张静态状态卡、空曲库通知、平铺矩形布局与跨平台联验保持分属 PLAN-118～124。
5. **组合来源与 `auto-tools` 独立检出**：[`DEBTS.md#ux-composition-inputs`](../plans/DEBTS.md#ux-composition-inputs) 与 [`DEBTS.md#auto-tools-manifest-coverage`](../plans/DEBTS.md#auto-tools-manifest-coverage) 维持 `open` 至各自关闭条件达成。

## 5. 过程记录索引

- 执行与返修：[初轮执行报告](plan-117.md) · [首轮返修报告](plan-117-repair-01.md) · [第二轮返修报告](plan-117-repair-02.md)
- 独立复审：[首次复审（needs_fix）](../reviews/plan-117-review.md) · [二次复审（needs_fix）](../reviews/plan-117-review-02.md) · [第三次复审（pass）](../reviews/plan-117-review-03.md)
- 归档计划：[PLAN-117 归档正文](../plans/archive/117-desktop-ux-01-window-regression.md)
