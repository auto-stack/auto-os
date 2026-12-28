# PLAN-122 (UX-06) r2 · Linux 独立正式复审（第 1 次）

2026-12-28 · 第 1 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/archive/122-desktop-ux-06-tray-aunix-session.md) · [实施报告](../reports/plan-122.md)

**结论：`needs_fix`（退回 `executing` 返修，不放行合并）。** 本轮独立复审在冻结基线与已签录 debug 制品上完整复跑了全部 Rust 单测（`test_shell_pack_lib_freshness` 1/1、`shell-pack` 18/18、`desktop_tray` 3/3、`shell_projection` 9/9、`desktop_host` 42/42）、Python 套件（`test_desktop_ux_06.py` 6/6 与回归 `05` 5/5、`04` 5/5、`03` 6/6、`02` 7/7、`01` 11/11）、本机真实只读探针 `ui-desktop --ux06-op probe_host_env`，以及独立私有显示 `Xvfb :199`（1280×800×24）真窗 X11 输入重放与逐帧截图审计：

- **已实证有效且诚实的部分**：
  - 本机只读探测 `probe_local_linux_devices()` 与真实宿主完全一致：`nmcli`（`wlP9s9:connected`、`vpn_active=true`）、`wpctl`（`Volume: 1.00`, `muted=false`, USB Audio 头戴耳机）、`/sys/class/power_supply` 为空（`has_battery=false`、`battery` 权属 `unavailable` 不绘制电量图标）、`fcitx5-remote` 缺失（`fcitx5_present=false`）。
  - `session_policy.rs` 四站 fail-closed 门禁（Stage 1 嵌套永不替代 Stage 2 独占 seat、`standalone_login_allowed()` 默认拒绝）、首次引导 vs 旧账户保护、宿主内仅退 AutoOS 与独立会话未保存/抑制器拦截、锁屏/启动故障保持锁定并退回 COSMIC 均按合同实现；`docs/reports/plan-122.md` 诚实保持 Windows x64 移交 `PLAN-124`、裸机隔离 seat / 已安装 Aunix x64 ISO 为 `PendingHardwareOrDistro`、缺 COSMIC/Fcitx5/实体无线/蓝牙/USB 硬件项保留未验，且 `DEBTS.md#ace-desktop-interactions` 保持 `open` 未触碰。
  - `shell/shell.at` 与 `auto-ui/crates/auto-ui-runtime/assets/shell.at` 逐字节一致，任务栏深色高对比度样式清晰无裁切，`Escape` 与外点关闭控制中心/时钟弹层可正确还焦至 `011-calculator`（`focus=1`）；全部新增测试耗时远低于 10.000 s 门禁、全 debug profile、零 `specs.json` 写入。
- **阻塞性缺陷（`F-01`～`F-03`）**：代码深审与 `Xvfb :199` 真窗反例回放证实，真宿主 `desktop_host.rs` 运行态存在两处违背能力权属与真实回读铁律的**内存伪造控制成功**缺陷，以及多处与规范增量 `SD-01` / `SD-02` 不一致的接线与交互缺口：
  1. **`F-01`（Blocker · AC-01 / AC-03）**：宿主内 Linux 模式下 `audio` 明确声明为 `[只读]`，但点击控制中心「静音 (100%)」触发 `DesktopHostMsg::TrayToggleMute`（`desktop_host.rs:1287-1305`）既不校验权属、也不调用 `wpctl` 或回读服务，直接在内存中伪造 `apply_audio_receipt` 将 UI 改为「取消静音」与任务栏 `VPN · 静音`，而本机 `wpctl get-volume @DEFAULT_AUDIO_SINK@` 实测前后均为 `Volume: 1.00`（未静音）。
  2. **`F-02`（Blocker · AC-01 / AC-02）**：本机无 Fcitx 5 实例（`fcitx5_present=false`）且 `input_source` 声明为 `[只读]`，但点击任务栏 `US` 或控制中心「输入源: US」（`TrayInputCycle`，`desktop_host.rs:1260-1269, 3134-3141`）无视只读权属且不连接任何真实引擎（Linux `sync_focused_ime` 未读取 `self.tray.ime`，`process_key` 在真宿主零调用），直接在内存中把任务栏切换显示为 `拼` / `英`，导致输入来源显示与真实引擎严重背离。
  3. **`F-03`（Blocker · SD-01 / SD-02 / AC-01 / AC-03 / AC-05）**：规范增量声明的多处宿主接线与交互合同尚未闭环——(a) 隐私采集与锁屏在 `desktop_host.rs` 未与 PLAN-121（`notifications`）和 PLAN-119（`widgets_host`）双向同步；(b) `SD-01` §1 必列的 `bluetooth` 入口在 `rebuild_capability_matrix()` 中缺失；(c) 键盘与点击热区缺陷：时钟弹层打开时 `ArrowUp`/`ArrowDown`/`Enter` 仍操作隐藏列表且 `Enter` 误拉起设置，控制中心 `Enter` 忽略 `selected_section` 硬编码 `"settings"`；两弹层硬编码 `card_h`（408/248）远大于实际内容高度（~245/~95 px），导致卡片下方与任务栏之间 ~150 px 空白壁纸区域吞掉外点关闭；点击时钟打开时钟弹层却错误高亮 `VPN · ...` 控制中心按钮。

---

## 1. 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity subagent），严格只读审计代码与构建产物，未修改任何源码（`*.rs`、`*.at`、`*.py`）、未触碰 `/home/zpm/autostack/{auto-os,auto-ui}` 主检出（`spark-desktop-parity` WIP）及 `/home/zpm/文档/ChatGPT/auto-os`，未修改 `docs/plans/DEBTS.md#ace-desktop-interactions`（保持 `open`），未执行远端推送；仅在 `.wt/os-122/auto-os` 新增本复审文档作独立 doc-only 提交，并经临时短命 worktree 更新 `auto-os` `main` 共享计划状态。
- **批准计划快照**：`auto-os` `main@1f0a0ec126a3ad50b2a3b1d4714738ccf4836b34`（`docs/plans/122-desktop-ux-06-tray-aunix-session.md`，`plan_revision: 2`，原 `status: execution_done`，`current_step: 5/7`）。`# [PLAN-122]` 至 `## 9. 复审记录`（LF 规范化）UTF-8 语义指纹 SHA-256 为 `8117164b9f787b075338634b9766c41b44e532be0c3917024b4a8ef7e7836d5a`。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-122`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-122-dev` | `40d2b537bd5c762f01b5bb9415c3c6735def56b1` | `446551add73ee7113373e2eec45da31f40af8916` | clean（本复审文档另作 doc-only 提交） |
| `auto-ui` | `os-122-dev` | `b08edd81df17d2387cddb230099eefce7e91b237` | `837e028fafc6536d2909e68486c88faaa3685d7f` | clean |

- **复核候选制品（`/home/zpm/autostack/plan-artifacts/plan-122/target/debug`）**：
  - `ui-desktop`: `e8ffd26ab6b0c15280ff17872eb5f57ecd8cc729466b53d107a93b23e00a5d4e`
  - `auto-ui-tool`: `eb227c9b8c4d73df7243dc52c8070f9ff002a9bd6ed283df81ce3853bf02174f`
  - `auto`: `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`
- **仓规与一致性检查**：
  - `.autoos/specs.json` 写检查：`auto-os`（`40d2b53..446551a`）与 `auto-ui`（`b08edd81..837e028f`）均 0 处修改（PASS）。
  - `auto-os/shell/shell.at` 与 `auto-ui/crates/auto-ui-runtime/assets/shell.at` 逐字节一致（`diff -u` 空），`test_shell_pack_lib_freshness` PASS。
  - `docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open`（PASS）。

---

## 2. 验收映射（AC-01～AC-05 / V-01～V-05）

| AC / V | 纯库 / `--ux06-op` / 单测验证 | 真宿主代码审查 + `Xvfb :199` 实机反例验证 | 当前结论 | 阻塞项 |
|---|---|---|---|---|
| **AC-01 / V-01** 实测权属、键盘、还焦、设置深链；拒绝/超时/断服务不假报成功；宿主内不重复托盘且退出仅关 AutoOS | PASS（`desktop_tray::ac01`、`shell-pack` 18/18、`desktop_host` 42/42、`test_desktop_ux_06::test_v01`） | **FAIL**：任务栏按钮、还焦（`Escape`/外点 `focus=1`）、无电池隐藏与托盘去重有效；但真宿主 `TrayToggleMute` 与 `TrayInputCycle` 均无视 `[只读]` 权属并伪造状态变更；`bluetooth` 权属入口缺失；时钟弹层拦截 `Enter` 误开设置、控制中心 `Enter` 忽略 `selected_section` 且弹层下方 ~150 px 空白壁纸吞掉外点 | **FAIL** | **F-01, F-02, F-03** |
| **AC-02 / V-02** 输入来源显示与引擎一致，候选/正文只落一次，密码与锁屏零泄露，无遗留捕获 | PASS（`desktop_tray::ac02`、`test_desktop_ux_06::test_v02`；Windows 系统输入按 r2 移交 `PLAN-124`） | **FAIL**：本机无 Fcitx 5（`fcitx5_present=false`）却允许点击 `US` 切到 `拼`/`英`，显示与真实引擎完全背离；`reconcile_focus` 已挂 `tray.ime.on_focus_change`，但 `desktop_host.rs` 未同步锁屏到 `tray.set_locked`，Linux `sync_focused_ime` 亦未与 `tray.ime` 联动 | **FAIL** | **F-02, F-03** |
| **AC-03 / V-03** 设备状态与真实服务/物理结果一致，断连可重试，显示可回退，阻止项受尊重，隐私提示始终可达 | PASS（`probe_host_env` 实读 `nmcli`/`wpctl`/无电池；`desktop_tray::ac03`、`test_desktop_ux_06::test_v03`；缺实体无线/蓝牙/USB 硬件项诚实保留未验） | **FAIL**：`Xvfb :199` 实测点击「静音 (100%)」后 UI 显示 `VPN · 静音` / `取消静音`，但真实 `wpctl get-volume @DEFAULT_AUDIO_SINK@` 仍为 `Volume: 1.00`；`TrayPrivacyStop` 未同步清除 PLAN-121 / PLAN-119 隐私标志，`NotesPrivacy`/`IslandPrivacy` 亦未同步至托盘红点 | **FAIL** | **F-01, F-03** |
| **AC-04 / V-04** 设计 04 §4 四站门禁按序通过，嵌套成功不替代独占 seat | PASS（`session_policy.rs` + `test_desktop_ux_06::test_v04`；Stage 2～4 硬件/发行前置诚实保持 `PendingHardwareOrDistro`） | **PASS（策略门禁已验 / 硬件实机保留 `PendingHardwareOrDistro`）**：`StagedSessionPolicy` 严格阻断跳站，仅 Stage 1 通过时 `standalone_login_allowed() == false` | **PASS（保留硬件门禁）** | 无 |
| **AC-05 / V-05** 新旧用户策略、未保存/抑制拦截、故障保持锁定回可信登录器/COSMIC；缺硬件前置保留未验，不以 A/B 代签 | PASS（`session_policy.rs` + `test_desktop_ux_06::test_v05`；已安装 Aunix x64 全天实机诚实保持 `PendingHardwareOrDistro`） | **PARTIAL**：策略与报告诚实边界合格，但 `SD-02` §2 声明的真宿主锁屏联动（`PLAN-121` + `PLAN-119` + `tray.set_locked`）尚未接线 | **PARTIAL / NEEDS FIX** | **F-03** |

---

## 3. 本轮独立实测记录与耗时（Test Discipline 审计）

所有自动化单测均在隔离 `CARGO_TARGET_DIR=/home/zpm/autostack/plan-artifacts/plan-122/target`（debug profile）下复跑，全部新增单测远低于 10.000 s 门禁，无测试内隐式编译；独立真窗回放运行于空闲私有显示 `Xvfb :199` 并在 `finally` 中完整回收，事后核查 0 残留进程。

| 检查项 | 结果与计数 | 实测耗时 | 备注 |
|---|---|---|---|
| `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed (289 filtered) | 1.79 s（测试体） | `shell-pack/src/lib.rs` 最新 |
| `cargo test -p shell-pack` | 18 passed, 0 failed | 0.03 s（测试体） | 含 `shell_tray_input_status_and_clock_buttons_emit_bus_cmds` |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_tray` | 3 passed, 0 failed (1217 filtered) | < 0.01 s（测试体） | AC-01～AC-03 纯库状态机 |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib shell_projection` | 9 passed, 0 failed (1211 filtered) | < 0.01 s（测试体） | wire 尾字段兼容编解码 |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host` | 42 passed, 0 failed (1178 filtered) | 0.36 s（测试体） | 含 `tray_toggle_clock_input_cycle_and_focus_restore`（上述 5 组总计 21 s 含增量编译） |
| `scripts/tests/test_desktop_ux_06.py -v` | 6 passed, 0 failed | 0.202 s | 复用签录 debug `ui-desktop` |
| `scripts/tests/test_desktop_ux_05.py -v` | 5 passed, 0 failed | 0.039 s | 回归保护 PASS |
| `scripts/tests/test_desktop_ux_04.py -v` | 5 passed, 0 failed | 0.021 s | 回归保护 PASS |
| `scripts/tests/test_desktop_ux_03.py -v` | 6 passed, 0 failed | 0.146 s | 回归保护 PASS |
| `scripts/tests/test_desktop_ux_02.py -v` | 7 passed, 0 failed | 0.144 s | 回归保护 PASS |
| `scripts/tests/test_desktop_ux_01.py -v` | 11 passed, 0 failed | 0.171 s | 回归保护 PASS |
| `ui-desktop --ux06-op probe_host_env` | PASS（与本机实测一致） | < 0.10 s | `nmcli`: `wlP9s9:connected` + `vpn_active=true`；`wpctl`: `100%`, `muted=false`；`/sys/class/power_supply`: 空（`has_battery=false`）；`fcitx5_present=false`；摘要 `VPN · 100%` |
| 独立私有显示 `Xvfb :199` 真窗回放 + 5 张截图目视审计 | **检出 `F-01`、`F-02`、`F-03`** | 15 s（墙钟，含首帧等待与清理） | `011-calculator` 首帧后实点 `US` 误切 `拼`（`F-02`）；实点 `VPN · 100%` 开控制中心 + `ArrowDown` 移至 `selected_section=1`；实点「静音 (100%)」后 UI 变 `取消静音` / `VPN · 静音`，同期 `wpctl get-volume @DEFAULT_AUDIO_SINK@` 仍为 `Volume: 1.00`（`F-01`）；外点 `(180,180)` 与时钟 `Escape` 正确还焦 `focus=1`；截图证实卡片下方 ~150 px 空白与时钟打开误高亮控制中心钮（`F-03`） |

---

## 4. 阻塞性缺陷详情（Findings Package）

### `F-01`（Blocker · AC-01 / AC-03 / T-01, T-03）· 真宿主控制中心「静音」无视只读权属并伪造音频静音回执，与真实 PipeWire 状态背离

- **违反契约**：PLAN-122 §2（「每个动作依次核能力与权属、请求授权、等待回执、向原服务回读」）、§7 AC-01（「所有入口均有实测权属……拒绝、超时、设备消失均不假报成功」）、AC-03（「设备状态与真实服务和物理结果一致」）。
- **相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_tray.rs:856-874`（宿主内 Linux 下 `capabilities["audio"].ownership = CapabilityOwnership::ReadOnly`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:1287-1305`（`DesktopHostMsg::TrayToggleMute`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:4444-4452`（控制中心渲染「静音」按钮）
- **复现输入与实测对照**：
  1. 在 Spark Linux ARM64 宿主运行 `ui-desktop --shared-windows --ace-launch 011-calculator`（`Xvfb :199`, `1280x800`）。
  2. 点击任务栏 `VPN · 100%` 打开控制中心，卡片下方明确展示 `音频 [只读] — PipeWire / WirePlumber 实时回读`。
  3. 点击卡片内「静音 (100%)」按钮，前后分别执行 `wpctl get-volume @DEFAULT_AUDIO_SINK@`。
  - **预期**：若 `audio` 为 `ReadOnly`，不得修改内存静音态，应拒绝并提示只读/引导设置（或若按宿主授权真实执行 `wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle`，须将 `audio` 标为 `Controllable` 且仅以执行后真实 `wpctl get-volume` 回读结果刷新 UI；失败不得改 UI）。
  - **实际**：`DesktopHostMsg::TrayToggleMute` 未检查 `ownership` 且未执行任何 `wpctl` 命令，直接伪造 `apply_audio_receipt(next_gen, vol, next_muted, sink)`；日志输出 `action=audio_mute_toggle, detail="muted", status_summary="VPN · 静音"`，按钮变为「取消静音」，而实测 `wpctl_before="Volume: 1.00"`、`wpctl_after="Volume: 1.00"`（物理音频仍未静音）。
- **最小修复与复验要求**：
  - 所有控制中心/托盘写动作统一经过权属闸门：非 `Controllable` 严格拒绝写入、保持状态不变并给出明确 `last_status_notice`（可附转设置入口）；若对 Linux 宿主授权真实 `wpctl` 控制，须实调命令并在成功后再以真实回读更新状态（失败/离线维持原态并报错误）。
  - 新增 `desktop_host` 单测覆盖 `ReadOnly` 拒绝不改状态与 `Unavailable` 不假报成功，并在真窗 Xvfb 回放核对 UI 状态与 `wpctl get-volume` 一致。

### `F-02`（Blocker · AC-01 / AC-02 / T-01, T-02）· 无 Fcitx 5 实例且 `input_source` 声明 `[只读]` 时，点击任务栏/面板仍内存空切 `US -> 拼 -> 英`，显示与真实引擎不一致

- **违反契约**：PLAN-122 §5.2、§7 AC-01（「所有入口均有实测权属……不假报成功」）、AC-02（「输入来源显示与引擎一致」）。
- **相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_tray.rs:815-832`（`fcitx5_available == false` 时 `input_source` 权属为 `ReadOnly`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:1260-1269`（`DesktopHostMsg::TrayInputCycle`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:3134-3141`（`DesktopBusCmd::TrayInputCycle`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:1829-1841`（Linux `sync_focused_ime` 未消费或同步 `self.tray.ime`）
- **复现输入与实测对照**：
  1. 在无 `fcitx5-remote` 的 Spark Linux 宿主运行 `ui-desktop --shared-windows --ace-launch 011-calculator`（`Xvfb :199`）。
  2. 点击任务栏右侧 `US` 按钮，再打开控制中心。
  - **预期**：当 `input_source` 权属为 `ReadOnly`（`fcitx5_available == false` 且非可控独立会话）时，不得伪造切换到 `拼` / `英`，任务栏应保持与真实引擎一致的 `US`（或真实探测到的宿主布局），并给出诚实只读提示（如引导宿主/输入设置）；仅当 `Controllable` 且真实 `fcitx5-remote` 切换并回读成功时才更新显示方案。
  - **实际**：任务栏立刻变成 `拼`（`[ux-tray] action=input_cycle, input_scheme="拼"`），控制中心同时显示按钮 `输入源: 拼` 与下方说明 `输入源 [只读] — 宿主系统输入法托管（未检测到 Fcitx 5 运行实例）`，自相矛盾且与真实输入引擎背离。
- **最小修复与复验要求**：
  - `TrayInputCycle`（总线命令与面板按钮共用单一处理函数）先检查 `capabilities["input_source"].ownership`：`ReadOnly` / `Unavailable` 时不修改 `ime.scheme`，记录明确只读提示与 trace（例如 `input_cycle_readonly`）；`Controllable` 且 `fcitx5_available == true` 时实调 `fcitx5-remote -t`（或等价引擎命令）并回读 `fcitx5-remote -n` 同步 `ime.scheme`，失败回退不假切。
  - 更新 `desktop_host` 单测分别覆盖：(a) 无 Fcitx 5 / `ReadOnly` 下点击 `TrayInputCycle` 保持 `US` 且给只读提示；(b) `AunixStandalone` / `Controllable` 模式下可按合同切换并同步投影；并在真窗 Xvfb 重放验证。

### `F-03`（Blocker · SD-01 / SD-02 / AC-01, AC-03, AC-05 / T-01, T-03, T-05）· 规范声明的隐私/锁屏跨面联动、`bluetooth` 权属项与弹层键盘/热区/高亮缺陷

- **违反契约**：`docs/specs/shell/tray-controls.md`（SD-01）§1（7 项必列权属含 `bluetooth`）、§3（「停止投屏同步通知 PLAN-121 与 PLAN-119 隐私标志」）；`docs/specs/release/aunix-desktop-session.md`（SD-02）§2（「锁屏同步通知中心 PLAN-121 与活动岛 PLAN-119 进入脱敏态并撤销活跃 IME 组合」）；PLAN-122 AC-01（键盘导航、设置深链与外点关闭还焦）。
- **相关路径与缺陷明细**：
  1. **隐私与锁屏跨面零同步**：
     - `desktop_host.rs:1276-1285`（`TrayPrivacyStop`）仅修改 `self.tray.privacy_consumers`，未在 `kind == "screen_share"`（或 `"share"`）时同步清除 `self.notifications.set_privacy_flag("share", false, ...)` 与 `self.widgets_host.set_privacy_flag("share", false, ...)`。
     - `desktop_host.rs:2920-2927`（`NotesPrivacy`）与 `3103-3106`（`IslandPrivacy`）处理 `"share"` / `"lock"` 时未同步更新 `self.tray`（`set_privacy_consumer` / `stop_privacy_consumer` / `set_locked`），导致真宿主投屏或锁屏总线事件无法驱动任务栏隐私红点与 `tray.lockscreen` / `ime.cancel_composition()`。
  2. **`bluetooth` 权属入口缺失**：
     - `desktop_tray.rs:811-930`（`rebuild_capability_matrix`）仅插入 6 项，漏掉 `SD-01` §1 明确要求的 `bluetooth` 入口（应据实探测或按会话标为 `Unavailable` / `HostSettings` / `Controllable`，附 `os-config:bluetooth` 深链）。
  3. **键盘导航、时钟弹层交互与命中热区缺陷**：
     - `desktop_host.rs:1011-1035`：`if self.tray.panel_open || self.tray.clock_popover_open` 将 `ArrowDown`/`ArrowUp`/`Enter` 同样作用于时钟弹层，在时钟弹层按 `Enter` 会意外启动设置；且控制中心按 `Enter` 忽略 `self.tray.selected_section`，始终调用 `launch_named(..., "settings")` 而未使用选中项的 `settings_target` 及发 `settings_deeplink` trace。
     - `desktop_host.rs:2333-2342` 与 `4377-4510`：`view_desktop` 用硬编码 `card_h`（408 / 248）定位卡片 `top`，但实际渲染内容仅 ~245 / ~95 px（`Xvfb :199` 截图 `02_tray_open.png`、`05_clock_open.png` 实证），卡片底部悬空距任务栏 ~150 px，而 `tray_card_contains` 判定矩形向下延伸至 `vh - 52`，导致点击该 ~150 px 空白壁纸无法关闭弹层。应使用底对齐（`align_y(Bottom)` + `bottom: 52.0`）并使 `tray_card_contains` 与实际紧凑高度一致。
     - `desktop_host.rs:3467`：`tray_open: self.tray.panel_open || self.tray.clock_popover_open` 导致点击时钟打开日历弹层时错误高亮任务栏的 `VPN · ...` 控制中心按钮（截图 `05_clock_open.png` 实证）；`__wm_tray_open` 应仅反映 `self.tray.panel_open`（或为时钟弹层单独投影高亮）。
- **最小修复与复验要求**：
  - 补齐 `TrayPrivacyStop` ↔ `NotesPrivacy`/`IslandPrivacy` 的 `"share"` / `"lock"` 双向同步（含锁屏撤销 IME 组合）并加 `desktop_host` 集成单测。
  - 在 `rebuild_capability_matrix` 补齐 `bluetooth` 项（含真实只读探测或诚实 `Unavailable`/`HostSettings` 说明）。
  - 收窄 `ArrowUp`/`ArrowDown`/`Enter` 仅在 `self.tray.panel_open` 生效，`Enter` 按 `selected_section` 对应 `settings_target` 路由并记录 trace；修正卡片底对齐与 `tray_card_contains` 热区；修正时钟打开时不误高亮控制中心按钮；重跑 `Xvfb` 截图复核。

---

## 5. 规范增量与文档审查（Frozen Document Delta）

| 文件 | 审查结论 | 说明 |
|---|---|---|
| `docs/specs/shell/tray-controls.md`（SD-01） | **暂缓批准（随 `F-01`～`F-03` 返修后复核）** | 文本准确清晰，但其中 §1 `bluetooth`、§1 权属诚实门禁、§2 输入来源与引擎一致、§3 停止投屏同步 PLAN-121/PLAN-119 隐私标志尚未在真宿主代码兑现 |
| `docs/specs/release/aunix-desktop-session.md`（SD-02） | **暂缓批准（随 `F-03` 返修后复核）** | Stage 1～4 门禁与 `PendingHardwareOrDistro` 边界诚实准确；待补齐 §2 锁屏与 PLAN-121/PLAN-119 同步接线后即可签收 |
| `docs/reports/plan-122.md` | **需返修同步更新** | 报告对 Windows r2 移交、Stage 2～4 `PendingHardwareOrDistro` 及本机缺 COSMIC/Fcitx5/实体无线硬件均诚实披露；但 §2.2 将 A 实点 `US -> 拼` 记作 PASS 需随 `F-02` 修复重测更新，并补录 `F-01`/`F-03` 返修后的新真窗回放与截图证据 |
| 计划台账元数据（merge 时发布） | **未变更** | `supersedes_spec_components` / `new_spec_components` / `touched_goals` 与路线图更新留待第 2 次复审通过后由 merge 统一落盘 |

---

## 6. 挂起收尾门禁与下一步

- **当前状态**：PLAN-122 退回 `executing`（重开受影响任务 `T-01`、`T-02`、`T-03`、`T-05`，保留未受影响的 `T-04`，完成进度 `1/7`）。
- **下一步**：由 `work` 在同一专树 `/home/zpm/autostack/.wt/os-122` 按 `F-01`～`F-03` 执行有界返修（含同步 `shell.at` / 重生 `shell-pack` 若改动投影字段、补齐 `desktop_host` 单测、重编译 debug 制品并重跑 `test_desktop_ux_06.py` + `05..01` 回归 + 真窗 Xvfb 截图核验），提交后交付第 2 次独立复审（T-06）。
- **显式待硬件/后续计划项（非本轮阻断）**：Windows x64 宿主托盘与系统输入（移交 `PLAN-124`）、`DEBTS.md#ace-desktop-interactions`（保持 `open` 至 `PLAN-124`）、Aunix 独立会话 Stage 2～4 裸机隔离 seat 双输出与已安装 x64 ISO 全天流程（保持 `PendingHardwareOrDistro`）。

---

# PLAN-122 (UX-06) r2 · 第二轮返修后的 Linux 独立正式复审（第 2 次 / Final Pass）

2026-12-28 · 第 2 次 · `review_scope: final` · `verdict: pass` · [计划](../plans/archive/122-desktop-ux-06-tray-aunix-session.md) · [实施报告](../reports/plan-122.md)

**结论：`pass`（`status: reviewed`，放行进入 T-07 `merge` 阶段）。** 本轮独立复审针对第 1 次复审登记的 `F-01`、`F-02`、`F-03` 完整审计了 R2 返修提交（`auto-ui@5d435023`、`auto-os@59c46f0`），在隔离 `CARGO_TARGET_DIR` 与最新 debug 制品上独立复跑了全部 6 组 Rust 单测、全部 6 组 Python 套件（`test_desktop_ux_06.py` + `05`～`01` 回归）、本机只读探针 `probe_host_env`，并在独立私有显示 `Xvfb :199` 上完整复放全部 R1 反例与逐帧截图审计，确认 **`F-01`～`F-03` 全部真实闭环、零回归、零夸大签收**。

---

## 1. R2 冻结基线与制品核验

- **批准计划快照**：`auto-os` `main@382822b`（`docs/plans/122-desktop-ux-06-tray-aunix-session.md`，`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`）。
- **R2 冻结 `reviewed_commit`（本复审未改动任何代码文件）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-122`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-122-dev` | `40d2b537bd5c762f01b5bb9415c3c6735def56b1` | `59c46f0b8091c8184b83dc27a86842be80e0bc01` | clean（本复审文档另作 doc-only 提交） |
| `auto-ui` | `os-122-dev` | `b08edd81df17d2387cddb230099eefce7e91b237` | `5d435023869c245713a6d2a5d9649904228fedde` | clean |

- **R2 签录 debug 制品 SHA-256（`/home/zpm/autostack/plan-artifacts/plan-122/target/debug`）**：
  - `ui-desktop`: `3ef95f967293cc785e567db0cd02752d90229fbfaf13a43479f47ab9c8476df5`
  - `auto-ui-tool`: `fa24abf8e77cb69b7d5ce351fa3dd2b5f8f18fed8c48c453920bdb076e3b5c7e`
  - `auto`: `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`
- **仓规与一致性复核**：
  - `.autoos/specs.json` 写检查：`auto-os`（`40d2b53..59c46f0`）与 `auto-ui`（`b08edd81..5d435023`）均为 0 处写入（PASS）。
  - `auto-os/shell/shell.at` 与 `auto-ui/crates/auto-ui-runtime/assets/shell.at` 逐字节一致，`test_shell_pack_lib_freshness` PASS。
  - `docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open` 至 `PLAN-124`（PASS）。

---

## 2. R1 缺陷逐项闭环验证（`F-01`～`F-03`）

| 编号 | R2 代码修复核验 | 独立反例复放与目视实证 | 结论 |
|---|---|---|---|
| **`F-01`**（音频静音权属门禁与真实 `wpctl` 回读） | `desktop_tray.rs` 新增 `try_toggle_mute()` 强制校验 `capabilities["audio"].ownership == Controllable`；非可控拒绝写入并写只读提示；Linux 可控路径实调 `wpctl set-mute` 并仅以 `wpctl get-volume` 真实回读刷新；控制中心按钮在只读态清晰显示 `音频: 100% (只读)` | 独立 `Xvfb :199` 实点 `音频: 100% (只读)`：日志输出 `action=audio_mute_denied, detail="readonly", status_summary="VPN · 100%"`；按钮与任务栏保持未静音，底部给出只读提示；同期 `wpctl get-volume @DEFAULT_AUDIO_SINK@` 实测前后均为 `Volume: 1.00`；`desktop_host` 单测同验只读拒改与 `AunixStandalone` 可控切换 | **CLOSED** |
| **`F-02`**（输入源只读门禁与 `fcitx5-remote` 回读） | `desktop_tray.rs` 新增 `try_cycle_input_source()`，`desktop_host.rs` 任务栏与面板按钮收敛到同一 `handle_tray_input_cycle()`；`ReadOnly`（本机 `fcitx5_present == false`）绝不改写 `ime.scheme`；`Controllable` + Fcitx 5 在线时实调 `fcitx5-remote -t` 并回读 `fcitx5-remote -n` | 独立 `Xvfb :199` 实点任务栏 `US`：日志输出 `action=input_cycle_readonly, detail="readonly", input_scheme="US"`；任务栏保持 `US`，控制中心按钮诚实显示 `输入源: US (只读)` 并在底部给出宿主只读提示；`desktop_host` 单测同验只读保 `US` 与独立可控态切换 | **CLOSED** |
| **`F-03`**（`bluetooth` 权属、三面隐私/锁屏双向同步、键盘/热区/高亮） | (1) `probe_local_linux_devices()` 新增 `/sys/class/bluetooth` 只读探测（本机实测存在 `hci0`，`bluetooth_present=true`），`rebuild_capability_matrix()` 补齐 `bluetooth`（共 7 项与 `SD-01` §1 对齐）；(2) `desktop_host.rs` 新增 `sync_privacy_flag_across_surfaces()` 贯通 `NotesPrivacy`、`IslandPrivacy`、`TrayPrivacyStop("screen_share")` 在托盘/PLAN-121/PLAN-119 间双向同步，锁屏同步触发 `tray.set_locked(true)` 与取消 IME 预编辑（`desktop_host` 集成单测全覆）；(3) `ArrowUp`/`ArrowDown`/`Enter` 收窄至仅 `panel_open` 生效，`Enter` 路由 `selected_section` 对应 `settings_target` 并发 `settings_deeplink` trace；两弹层底对齐 `bottom: 80.0` + 紧凑 `tray_card_contains`；`tray_open` 仅反映 `panel_open` | 独立 `Xvfb :199` + 3 张新截图实证：控制中心底对齐紧贴任务栏上方无空白、7 项含 `蓝牙 [转宿主设置]`；时钟弹层打开时 `VPN · 100%` **不再**误高亮紫色；时钟弹层内按 `ArrowDown` 与 `Return` 零泄漏（`clock_keys_isolated=true`）；点击卡顶上方 `(1100, 580)` 立即 `outside_click` 关闭并还焦 `focus=1` | **CLOSED** |

> 非阻塞提示：`desktop_widgets_host.rs:315` 当前匹配 `"share" | "screen_sharing"`（已覆盖全部规范总线动词及 `TrayPrivacyStop` 传入的 `"screen_sharing"`），后续如需支持直接发 `"screen_share"` 别名可顺手补入，不构成本案阻塞。

---

## 3. R2 独立复跑测试账本与耗时

| 检查项 | 结果与计数 | 实测耗时 | 门禁 |
|---|---|---|---|
| `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed (289 filtered) | 1.80 s | PASS |
| `cargo test -p shell-pack` | 18 passed, 0 failed | 0.02 s | PASS |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_tray` | 3 passed, 0 failed (1217 filtered) | < 0.01 s | PASS |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib shell_projection` | 9 passed, 0 failed (1211 filtered) | < 0.01 s | PASS |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_notifications` | 7 passed, 0 failed (1213 filtered) | 0.01 s | PASS |
| `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host` | 42 passed, 0 failed (1178 filtered) | 0.32 s | PASS（上述 6 组含增量编译共 34 s） |
| `scripts/tests/test_desktop_ux_06.py -v` | 6 passed, 0 failed | 0.184 s | PASS |
| `scripts/tests/test_desktop_ux_05.py -v` | 5 passed, 0 failed | 0.052 s | PASS |
| `scripts/tests/test_desktop_ux_04.py -v` | 5 passed, 0 failed | 0.027 s | PASS |
| `scripts/tests/test_desktop_ux_03.py -v` | 6 passed, 0 failed | 0.139 s | PASS |
| `scripts/tests/test_desktop_ux_02.py -v` | 7 passed, 0 failed | 0.140 s | PASS |
| `scripts/tests/test_desktop_ux_01.py -v` | 11 passed, 0 failed | 0.200 s | PASS |
| `ui-desktop --ux06-op probe_host_env` | PASS（含 `bluetooth_present=true` 与 7 项权属） | < 0.10 s | PASS |
| 独立私有 `Xvfb :199` R2 真窗反例重放 + 3 张截图审计 | **PASS**（全部 R1 反例闭环，事后 0 残留进程） | 16 s（墙钟） | PASS |

---

## 4. 最终规范增量与放行意见（Approved Document Delta & Closeout Gates）

- **批准规范增量与报告**：
  - `docs/specs/shell/tray-controls.md`（SD-01）：**APPROVED**（与 R2 实装 7 项权属矩阵、权属诚实门禁、输入源/设备回读及三面隐私停止同步严格一致）。
  - `docs/specs/release/aunix-desktop-session.md`（SD-02）：**APPROVED**（Stage 1～4 门禁、三面锁屏同步、故障保持锁定 + COSMIC 回退及 `PendingHardwareOrDistro` 边界均与代码一致，未修改 M3/M3.5 已签结果）。
  - `docs/reports/plan-122.md`：**APPROVED**（R2 实测证据、诚实缺口与 r2 移交边界完整准确）。
- **合并前交接给 T-07 `merge` 的挂起收尾项**：
  1. 串行合入 `auto-ui@os-122-dev`（`5d435023`）至 `master` 及 `auto-os@plan-122-dev`（含本复审 doc-only 提交）至 `main`。
  2. 在归档时按实际交付更新 `docs/roadmaps/autoos-desktop-experience.md#ux-06` 的状态、基线版本、限制与报告链接，并填充 `new_spec_components` / 归档链接与任务计数（7/7）。
  3. 保持以下显式跨计划/硬件边界不被误签为已完成：
     - Windows x64 宿主托盘与 Windows 系统输入验收移交 `PLAN-124 (UX-08)`；
     - `docs/plans/DEBTS.md#ace-desktop-interactions` 保持 `open` 至 `PLAN-124`；
     - Aunix 独立会话 Stage 2～4（裸机隔离 DRM/KMS 双屏 seat、已安装 Aunix x64 ISO 全天流程与可信登录器实机恢复）以及本机缺失的真实 COSMIC 会话、Fcitx 5 + AutoInput 实装插件、实体 Wi-Fi 射频/门户与 USB 外盘硬件项保持诚实 `PendingHardwareOrDistro` / 待对应会话与硬件补测。
