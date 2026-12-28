# Spec: 系统托盘、输入源与按会话授权的设备控制合同（PLAN-122 SD-01）

> Source of truth for `DesktopTrayHost` (`auto-ui/crates/auto-ui-runtime/src/ui/desktop_tray.rs`), compiled Shell taskbar tray entries (`shell/shell.at`), IME input state & candidate geometry, and real Linux device readback.
> Delivered by PLAN-122 (UX-06); Linux host-embedded & real local device probes verified first, Windows x64 tray/IME acceptance consolidated in PLAN-124 (UX-08).

## 1. 会话模式与能力权属矩阵（AC-01）

- 宿主按运行环境判定 `SessionMode`：`HostEmbeddedLinux`、`HostEmbeddedWindows`、`CosmicClient`、`AunixStandalone`。
- 每个系统入口（`input_source`、`network`、`audio`、`bluetooth`、`battery`、`display`、`session_exit`）必须显式标注权属：`Controllable`（可控）、`ReadOnly`（只读）、`HostSettings`（转宿主设置）或 `Unavailable`（不可用），并映射至 `os-config` 深链目标。
- 宿主内模式与 `CosmicClient` 下启用 `tray_dedup_active = true`，绝不与宿主桌面并存两套系统托盘或抢占 seat、通知与系统热键；退出操作严格仅关闭 AutoOS 宿主，不影响底层用户桌面会话。
- 应用托盘支持固定（最多 4 枚，超出自动进溢出抽屉）、键盘访问、关闭还焦，以及窄屏（`< 960 px`）文字折叠为紧凑图标。
- 点击任务栏时钟发 `tray_clock_toggle` 打开日历/时区/提醒弹层；无硬件电池（`/sys/class/power_supply` 无 Battery）时标记 `battery = Unavailable` 并隐藏电量图标。

## 2. 输入源与 IME 行为合同（AC-02）

- 区分 `UsKeyboard`（`US`）、`ChinesePinyin`（`拼`）与 `ChineseAsciiSubmode`（`英`）三种形态，如实探针 `fcitx5-remote -n` 与 AutoInput 插件在场状态，不假设未装镜像具备插件。
- `compute_candidate_rect` 按 DPI 缩放并随光标/视口边缘自动上翻/左翻，确保候选框绝不裁切出屏；数字选词与鼠标点击走同一 `select_candidate` 提交臂，只向目标窗口落字一次。
- 失焦（`reconcile_focus` → `on_focus_change`）与锁屏（`set_session_locked(true)`）立刻取消活跃组合并清空预编辑；密码框（`password_field = true`）零预编辑、零学习、零历史留存；引擎断连时未消费键直通，已消费未知结果按序号围栏永不重放。

## 3. 设备控制、隐私指示与失败回读（AC-03）

- Linux 宿主实读 `nmcli`、`wpctl`（PipeWire/WirePlumber）与 `/sys/class/power_supply`；网络凭据严格走可信系统对话框（`credential_prompt_trusted_only = true`）。
- 所有异步设备回执按 `(domain, generation)` 围栏，乱序迟到旧成功回执一律以 `StaleReceiptDropped` 丢弃；服务失联即降级 `Unavailable` 并转只读/设置，绝不假报成功。
- 耳机拔出（`on_headphone_unplug`）自动静音防止突然外放；麦克风、摄像头与投屏采集在托盘与控制中心常显使用者与一键停止入口（停止投屏同步通知 PLAN-121 与 PLAN-119 隐私标志）；风险显示变更（缩放/分辨率/排列）启动 15 秒倒计时自动回退；外置卷忙碌时拒绝拔出；休眠尊重活跃 `sleep_inhibitors`，唤醒递增代次重新枚举设备。
