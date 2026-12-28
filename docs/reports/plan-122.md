# PLAN-122 (UX-06) 实施与验证报告：系统托盘、设备控制与 Aunix 独立会话

- **计划**：`PLAN-122`（`roadmap_id: UX-06`，`plan_revision: 2`）
- **验证宿主**：`spark-805f`（Linux ARM64 `aarch64`，`XDG_SESSION_TYPE=x11`，`XDG_CURRENT_DESKTOP=ubuntu:GNOME`）
- **开发专树**：`/home/zpm/autostack/.wt/os-122`（`auto-os` 分支 `plan-122-dev`；`auto-ui` 分支 `os-122-dev`）
- **隔离数据与构建根**：`/home/zpm/autostack/plan-artifacts/plan-122`（零污染主检出与宿主 `~/.config`）

---

## 1. 交付范围与代码变更摘要

### 1.1 `auto-ui`（分支 `os-122-dev`）
1. **统一托盘、IME 与设备控制状态机**：新增 [`crates/auto-ui-runtime/src/ui/desktop_tray.rs`](../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_tray.rs)
   - `SessionMode`（`HostEmbeddedLinux` / `HostEmbeddedWindows` / `CosmicClient` / `AunixStandalone`）与逐项 `CapabilityOwnership`（`Controllable` / `ReadOnly` / `HostSettings` / `Unavailable`），宿主内与 COSMIC 客户端自动开启 `tray_dedup_active`，退出 AutoOS 仅结束 AutoOS 进程、不影响宿主会话。
   - **真实 Linux 本地只读探测**（`probe_local_linux_devices()`）：实调 `nmcli -t -f DEVICE,TYPE,STATE device status`、`wpctl get-volume @DEFAULT_AUDIO_SINK@`、`wpctl status`、`/sys/class/power_supply`、`fcitx5-remote -n`。无电池时 `has_battery = false` 且 `battery` 权属为 `Unavailable`（不绘制电量图标）；未检测到 Fcitx 5 时如实标记 `fcitx5_available = false`。
   - **输入 / IME 状态机**（`ImeEngineState` + `compute_candidate_rect`）：区分 `UsKeyboard (US)` / `ChinesePinyin (拼)` / `ChineseAsciiSubmode (英)`；候选框支持 DPI 缩放与右/下边界自动翻转；数字选词与指针点击共用 `select_candidate()` 单臂；切换焦点取消活跃组合；密码框强制 `PasswordBypass`（零预编辑/零学习/零历史）；失联直通未消费键并凭 `consumed_unknown_seqs` 禁止重放未知消费键。
   - **设备控制与隐私状态机**：网络状态（有线/Wi-Fi/飞行/热点/VPN/门户/无外网/在线/失败，凭据仅走可信对话框）；音频音量/静音/切输出 + 拔耳机自动静音防外放（`on_headphone_unplug`）；按代次防反序迟到回执（`apply_network_receipt` / `apply_audio_receipt` 返回 `StaleReceiptDropped`）；麦克风/摄像头/屏幕共享隐私消费者常显与一键停止；风险显示变更 15 秒倒计时自动回退；外置卷忙碌拒退/安全移除；休眠阻止项尊重与唤醒重枚举；服务离线降级为 `Unavailable` 而不假报成功。
2. **投影与编译壳接入**：
   - 更新 [`crates/auto-ui-runtime/src/ui/shell_projection.rs`](../../../auto-ui/crates/auto-ui-runtime/src/ui/shell_projection.rs)（向后兼容 wire 尾字段新增 `tray_input_label` / `tray_status_summary` / `tray_privacy_active` / `tray_open` / `tray_has_battery`），同步更新 `shell.at` 与重生 `shell-pack/src/lib.rs`。
   - 更新 [`crates/auto-ui-runtime/src/ui/iced/renderer/desktop_workspaces.rs`](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_workspaces.rs)：`has_panel()` 与 `dismiss_panel()` 覆盖托盘控制中心/时钟弹层/锁屏，`reconcile_focus()` 联动 `tray.ime.on_focus_change(next)`。
   - 更新 [`crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs`](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs)：接线 `tray_toggle` / `tray_input_cycle` / `tray_clock_toggle` / `tray_close` 总线命令；右下角渲染高对比度控制中心卡片（含输入源切换、静音切换、`os-config` 设置深链、隐私停止按钮、显示 15s 确认/回退栏、逐项权属清单）与时钟/日历/时区/提醒弹层；支持键盘 `ArrowUp`/`ArrowDown`/`Enter`/`Escape` 与外点关闭并恢复打开前窗口焦点；窗口宽度 `< 960px` 时自动进入窄屏折叠模式。

### 1.2 `auto-os`（分支 `plan-122-dev`）
1. **任务栏系统托盘与可点击时钟**：更新 `shell/shell.at` 右侧托盘区，挂载输入源切换按钮（`__wm_tray_input`）、控制中心/设备状态按钮（`__wm_tray_status`，激活态 `bg-primary text-primary-foreground`、隐私采集红态 `bg-error/25 text-error`）及可点击两行时钟（`tray_clock_toggle`）。
2. **Aunix 独立会话分阶段策略与门禁**：新增 `host/desktop/src/session_policy.rs` 并接入 `host/desktop/src/main.rs`（`--ux06-op`）：
   - 实现设计 04 §4 四站失败即阻断门禁（Stage 1 嵌套 Wayland+RQ 共存 -> Stage 2 隔离 seat 双输出/热插拔/IME -> Stage 3 剪贴板/隐私/系统服务/可信锁屏 -> Stage 4 `auto-os-distro` 并列登录项与上一代回退），严格禁止以 Stage 1 嵌套成功或宿主内/COSMIC 结果签收独立会话。
   - 实现新用户引导 vs 旧用户偏好保留、未保存文档/休眠抑制器关机拦截、以及锁屏/合成器异常时保持锁定并经可信登录器切回 COSMIC 的恢复策略。
3. **测试与规范文档**：
   - 新增 `scripts/tests/test_desktop_ux_06.py`（6 项自动化测试覆盖实时宿主探针 + V-01～V-05 状态机与策略验证）。
   - 新增规范增量 `docs/specs/shell/tray-controls.md`（SD-01）与 `docs/specs/release/aunix-desktop-session.md`（SD-02）。

---

## 2. 分段实测结果（严格区分 A / B / C 与 Windows 移交边界）

### 2.1 本机真实环境探针（`ui-desktop --ux06-op probe_host_env`）
- `session_mode`: `host_embedded_linux`（`XDG_SESSION_TYPE=x11`，`XDG_CURRENT_DESKTOP=ubuntu:GNOME`，`tray_dedup_active=true`）
- `nmcli`: **已实读**（`nmcli_present=true`，`wifi_devices=["wlP9s9:connected"]`，`vpn_active=true`）
- `wpctl`（PipeWire / WirePlumber）: **已实读**（`wpctl_present=true`，`audio_volume_pct=100`，`audio_muted=false`，`audio_sinks=["*   48. USB Audio 头戴耳机              [vol: 1.00]"]`）
- `/sys/class/power_supply`: **空**（`has_battery=false`，`battery` 权属 `unavailable` —— 实机验证工作站无电池不绘制电量图标）
- `fcitx5-remote`: **未安装/未运行**（`fcitx5_present=false` —— 如实报告 `input_source` 为宿主托管只读，未伪造 Fcitx 5 或 AutoInput 插件存在）
- 任务栏实测状态摘要：`VPN · 100%`

- **本地蓝牙只读探测**（`/sys/class/bluetooth`）：实测工作站存在蓝牙控制器（`bluetooth_present=true`），宿主内模式下如实列为 `蓝牙 [转宿主设置]`（`os-config:bluetooth`），补齐 `SD-01` §1 全部 7 项能力入口。
- **权属闸门与诚实回读（R2 修复 `F-01` / `F-02`）**：
  - `try_toggle_mute()` 严格校验 `capabilities["audio"].ownership`：非 `Controllable`（如宿主内 `ReadOnly`）绝不改写内存静音态，仅输出只读提示；`Controllable` 时在 Linux 上调用真实 `wpctl set-mute` 并完全以 `wpctl get-volume` 真实回读刷新 UI。
  - `try_cycle_input_source()`（任务栏与控制中心按钮共用单臂）严格校验 `capabilities["input_source"].ownership`：本机无 Fcitx 5（`ReadOnly`）时绝不伪造切换 `US -> 拼 -> 英`，保持 `US` 并显示只读提示；`Controllable` 且 Fcitx 5 在线时实调 `fcitx5-remote -t` 并回读 `fcitx5-remote -n`。
- **隐私/锁屏三面双向同步与弹层交互修复（R2 修复 `F-03`）**：
  - 统一 `sync_privacy_flag_across_surfaces`（兼容 `share`/`screen_share`/`screen_sharing`/`sharing` 与 `lock`/`locked`），令 `NotesPrivacy`、`IslandPrivacy`、`TrayPrivacyStop` 在托盘（PLAN-122）、通知中心（PLAN-121）与活动岛（PLAN-119）之间双向同步，锁屏同步触发 `tray.set_locked(true)` 与活跃 IME 组合撤销。
  - `ArrowUp`/`ArrowDown`/`Enter` 仅在控制中心打开时生效（时钟弹层不再误触发设置），`Enter` 按 `selected_section` 对应 `settings_target` 路由并记录 `settings_deeplink` trace；两弹层改为底对齐 `bottom: 80px`（紧贴任务栏上方无遮挡、无 150px 空白热区），`tray_card_contains` 与紧凑高度严格对齐；`tray_open` 仅反映控制中心状态，打开时钟弹层不再误高亮 `VPN · 100%`。

### 2.2 分段验收矩阵（A / B / C / Windows）

| 分段 | 范围 | 实测结论 | 证据与 honest 缺口说明 |
| :--- | :--- | :--- | :--- |
| **A · 宿主内 Linux 共享窗** | 托盘入口、7 项权属矩阵、输入源只读门禁、控制中心卡片（音频只读门禁 vs `wpctl`）、时钟/日历弹层、键盘导航、Esc/紧贴卡顶外点还焦、退出仅关闭 AutoOS | **PASS（R2 实机 Xvfb + 截图核验）** | `run_t06_live_replay.py` 在私有 `Xvfb :198` (`1280x800`) 驱动真实 `ui-desktop --shared-windows --ace-launch 011-calculator`：实点 `US` 保持 `US` 并输出 `input_cycle_readonly`；实点 `VPN · 100%` 开底对齐控制中心（7 项含 `蓝牙`），点击 `音频: 100% (只读)` 输出 `audio_mute_denied(readonly)` 且 `wpctl_before == wpctl_after == "Volume: 1.00"`，`Escape` 还焦 `focus=1`；实点时钟开紧凑弹层（不高亮 `VPN · 100%`），点击卡顶上方 `(1100, 580)` 即关闭并还焦 `focus=1`；目视检查 `tray_open.png` / `clock_open.png` 确认底距清晰无重叠。 |
| **B · Linux 本地服务与 COSMIC 客户端** | `nmcli` / `wpctl` / `/sys/class/power_supply` 实读；IME/设备状态机/反序回执/拔耳机防外放/显示 15s 回退/隐私停止；COSMIC 会话实跑与 Fcitx 5 插件 | **部分实测 / 缺会话与硬件项保留未验** | 本机 `nmcli`/`wpctl`/无电池实读与 `desktop_tray` + `test_desktop_ux_06.py` V-01～V-03 全绿；**未在本机运行真实 COSMIC 桌面会话、Fcitx 5 + AutoInput 独立插件实装组合、实体 Wi-Fi 射频断连/门户或实体蓝牙/外置 USB 拔插**，均诚实记为待对应会话/硬件环境补测，不以状态机单测冒充实体无线与 COSMIC 实机。 |
| **C · Aunix 独立桌面会话** | `session_policy.rs` 设计 04 §4 四站门禁、新旧用户策略、未保存拦截、故障保持锁定 + COSMIC 回退；裸机隔离 DRM/KMS 双屏 seat 与已安装 Aunix x64 ISO 全天流程 | **策略门禁已验 / 硬件与发行实机 `PendingHardwareOrDistro`** | `test_desktop_ux_06.py` V-04/V-05 完整验证四站门禁阻断与回退合同；按 AC-04/AC-05 铁律，**裸机隔离 seat 双输出、已安装 Aunix x64 ISO 全天流程与可信登录器实机恢复保留未验（`PendingHardwareOrDistro`）**，严禁以 A/B 结果代签 C。 |
| **Windows x64** | 宿主托盘与 Windows 系统输入路径 | **按 r2 移交 PLAN-124** | 依据 `plan_revision: 2` 统一移交 `PLAN-124 (UX-08)` 在 Windows x64 实机执行，本案不以 Linux 结果签收 Windows；`DEBTS.md#ace-desktop-interactions` 保持 `open`。 |

---

## 3. 自动化测试与回归账本

1. `cargo test -p auto-ui-tools --lib test_shell_pack_lib_freshness`：**1/1 PASS**（1.80s）
2. `cargo test -p shell-pack`：**18/18 PASS**（0.03s，含新增 `shell_tray_input_status_and_clock_buttons_emit_bus_cmds`）
3. `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_tray`：**3/3 PASS**（0.01s）
4. `cargo test -p auto-ui-runtime --features linux-x11 --lib shell_projection`：**9/9 PASS**（0.01s）
5. `cargo test -p auto-ui-runtime --features linux-x11 --lib desktop_host`：**42/42 PASS**（0.41s，含新增 `tray_toggle_clock_input_cycle_and_focus_restore`）
6. `UI_DESKTOP_BIN=... python3 -B scripts/tests/test_desktop_ux_06.py -v`：**6/6 PASS**（0.18s）
7. 前序全套回归（同一 `ui-desktop` 候选二进制）：
   - `test_desktop_ux_05.py`：**5/5 PASS**
   - `test_desktop_ux_04.py`：**5/5 PASS**
   - `test_desktop_ux_03.py`：**6/6 PASS**
   - `test_desktop_ux_02.py`：**7/7 PASS**
   - `test_desktop_ux_01.py`：**11/11 PASS**
8. 实机共享窗回放（R2）：`python3 -B /home/zpm/autostack/plan-artifacts/plan-122/run_t06_live_replay.py`：**PASS**（`t06_live_replay_receipt.json`，截图 `tray_open.png` / `clock_open.png` 已复验，确认 `F-01`/`F-02`/`F-03` 全部闭环，私有 `Xvfb :198` 已干净回收）。
9. 复审返修（R2）自检闭环：针对第 1 次复审 `F-01`～`F-03` 补齐 `desktop_host::tray_toggle_clock_input_cycle_and_focus_restore` 对只读拒绝、独立模式可控、7 项能力（含 `bluetooth`）、时钟弹层隔离方向键与紧凑热区、以及三面隐私/锁屏双向同步的集成断言（`desktop_host` 42/42、`desktop_notifications` 7/7 全绿）。
