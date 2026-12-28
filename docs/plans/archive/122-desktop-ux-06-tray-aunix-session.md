---
roadmap_id: UX-06
plan_id: PLAN-122
status: archived
feature_name: desktop-ux-06-tray-aunix-session
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-28
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-117", "auto-os/PLAN-120", "auto-os/PLAN-121"]
supersedes_spec_components: []
new_spec_components: [auto-os/shell/tray-controls, auto-os/release/aunix-desktop-session]
touched_goals: []
affects: [auto-os/shell, auto-os/release, auto-os/autoime]
current_step: 7
total_steps: 7
---

# [PLAN-122] UX-06 · 系统托盘、设备控制与 Aunix 独立会话

## 0. 变更摘要

把右侧托盘接到真实输入源、网络、音频与电源状态。先在现有宿主处理查看、转设置和获准控制，再验证 COSMIC，最后在具备合成器与可信会话的 Aunix 上独立完成一天的登录、使用、锁屏和退出。三段分开记录结果。

## 1. 目标

**范围**　托盘固定与溢出、快捷控制和完整设置跳转，设备及隐私反馈，独立会话的桌面策略、系统服务装配、登录与恢复验收。

**非目标**　不把 Windows 虚拟窗当系统 Shell，不在 COSMIC 客户端抢占 seat、通知或热键。不替代 [PLAN-080](../080-windows-desktop-autoinput-direct.md)、重写输入引擎、设备服务、认证器或通用 RQ Replay。不开启默认换桌面、公开发行或新架构 ISO。

## 2. 架构方案

AutoOS 按会话类型向 `shell/shell.at` 提供实际能力。每个动作依次核能力与权属、请求授权、等待回执、向原服务回读。`auto-os-config` 提供同源详情。AutoUI 负责平台输入和表面，AutoInput 负责引擎，发行仓负责可安装与可恢复的会话。可信提示和救援路径独立于用户 Shell。

## 3. 技术栈

Auto / AutoUI、现有 RQHost，Aunix COSMIC / Wayland、Fcitx 5、NetworkManager、PipeWire / WirePlumber。自有会话按[设计 04 §4](../../design/04-rqhost-platform-and-compositor.md)分阶段验证 Wayland server、seat、DRM/KMS 与输出，后端选型以嵌套探针为准。按 r2 约定，本案先在 Linux 宿主内共享窗、Aunix COSMIC 与自有会话验收；Windows x64 宿主托盘与 Windows 系统输入验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。

## 4. 需求分析与背景调查

立项依据为 auto-os `4862b01` 的[设计 13 §3、7、8、10](../../design/13-desktop-experience.md)、[UX-06 路线](../../roadmaps/autoos-desktop-experience.md#ux-06)和[交互原型](../../design/prototypes/desktop/index.html)。HTML 仅供评审。用户本轮授权在 auto-os 主检出登记、校验并推送计划与路线，未授权启动实施或变更外仓。

- `shell/shell.at` 有托盘预留与时钟，`desktop_host.rs::pump_shell` 的 Shutdown 退出宿主，不能直接等同系统关机。[OS-102](102-m35-aunix-wayland-acceptance.md)、[OS-109](../../reports/plan-109.md)、[OS-112](../../reports/plan-112.md) 可借用安装、回退和 RQ 证据方法，未证明已经拥有系统 seat。
- `auto-os-distro@936e5b7` 的 `modules/desktop-cosmic.nix` 启用 COSMIC greeter、NetworkManager 和音频服务，`modules/input-method.nix` 列 `keyboard-us`（默认）、`pinyin`，Orca 需按用户设置实启。[AutoInput PLAN-022](https://github.com/auto-stack/auto-input/blob/main/docs/specs/autoime/linux-fcitx5-cosmic.md)验证独立插件组合，不能推定每张镜像有插件。Windows 直连已取号且仍 drafting。
- 具备 UX-01 路由即可启动 A。B 复用现有发行设施。C 接 UX-04 的窗口与输入、UX-05 的通知，逐站核合成器、系统服务和发行交件。A/B 不等 C 的底层实现。

**交付前置**　[PLAN-117](117-desktop-ux-01-window-regression.md)、[PLAN-120](120-desktop-ux-04-workspaces-motion.md)、[PLAN-121](121-desktop-ux-05-notifications-acs.md)。依赖按最终验收列出，分段起点见 §8。遵守[跨仓分工与串行合入规则](../../roadmaps/autoos-desktop-experience.md#ux-owners)。通用能力由主改仓登记并互链，AutoOS 只验产品接入和组合。

## 5. 详细设计

1. **A · 宿主内。** `shell/shell.at` 常显当前区、实际输入、通知、时间和恢复路径。托盘协议、应用提供方、可嵌入视图分别登记，支持钉住、键盘、溢出与应用菜单。窄屏先折叠文字。时间开日历、时区与提醒，控制中心到 `auto-os-config/auto/src/front/desktop_page.at`、`desktop_store.at` 及相应设置模块。逐项标明可控、只读、转宿主、不可用。Windows 退出只结束 AutoOS，OS-080 未交付用系统路径。
2. **输入。** 沿 AutoUI `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs::sync_focused_ime` 与 `desktop_rq.rs` 核焦点、插入点和变换。区分方案中文、ASCII 子模式和 US 键盘，支持来源、方案、标点及设置。候选随缩放、移窗、边缘翻转，数字与点击同项。失焦撤组合，失联未消费键直通，已消费未知结果不重放，密码区不产生预编辑、学习或历史。`auto-input/linux/fcitx5/` 仅在实际安装并激活后验证。
3. **B · COSMIC 设备。** 经授权适配服务或转宿主设置，杜绝两套托盘与通知。网络区分有线、无线、飞行、热点、VPN 和门户。列 SSID、安全、信号及扫描、授权、连接、无互联网、在线、失败，凭据只交可信系统对话框。音量、静音、切输出、蓝牙配对和电量以设备回读为准。拔耳机防突然外放。麦克风、摄像头及共享提示常显使用者与停止入口。按屏亮度、缩放、排列有风险操作倒计时恢复，外盘可安全移除。无电池不画电量，休眠前查阻止项，唤醒重新枚举。
4. **C · 自有会话。** AutoOS 在 `host/desktop/src/main.rs` 与拟新增 `host/desktop/src/session_policy.rs` 装配会话策略。先核既有平台交件，缺底座由 auto-os 合成器主线按设计 04 登记，通用适配归 auto-ui，禁止直接切系统会话。先在嵌套环境验标准 Wayland 和 RQ 共存、configure/ack、帧与 buffer 释放。再到隔离 seat 验双输出、热插拔、丢设备、键鼠触控与 IME。之后验剪贴板、隐私层、系统服务、可信锁屏与授权。全部通过才由 `auto-os-distro` 提供并列登录项和上一代回退。
5. **登录、风险与回退。** 新用户选择语言、输入布局、缩放、网络和辅助功能，旧用户优先已有主题、背景和输入配置。认证、解锁、切用户由可信会话执行。锁屏只给获准时间、输入源、辅助、电量与电源项。关机、重启、注销先核未保存与抑制请求。设备重连按请求及代次拒绝迟到回执。服务异常退只读或设置。锁屏或合成器异常保持保护，回可信登录器选 COSMIC 或已验系统代际，禁止暴露未锁桌面。

### 规范增量

- SD-01 · 拟新增 `docs/specs/shell/tray-controls.md`，由托盘预留位扩展到按会话授权的输入、设备与失败回读。AC-01～AC-03。
- SD-02 · 拟新增 `docs/specs/release/aunix-desktop-session.md`，从 COSMIC 客户端证据扩到自有会话进入条件、可信面和恢复。AC-04、AC-05。不修改已签 M3/M3.5 结果。

**文档交接**　交付后按实测更新[本项路线](../../roadmaps/autoos-desktop-experience.md#ux-06)的状态、版本、限制及报告链接。行为调整另核设计 13，复审时据实填写规范字段。

## 6. 测试设计

以下均待执行。按 r2 约定，本案聚焦 Linux 宿主内共享窗、Aunix COSMIC 与 Aunix 自有会话验收；Windows x64 宿主内入口与 Windows 系统输入验收（`pwsh -File scripts/desktop.ps1 -Track iced`）统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。work 保留候选摘要、隔离数据、操作、原始结果与首败重放，review 独立复验。按[共同验证要求](../../roadmaps/autoos-desktop-experience.md#ux-checks)体检组合、分列宿主和引擎，未跑项不得判通过。

A 用 `AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 bash scripts/desktop.sh iced --candidate-dir <已核目录>`（隔离 HOME/XDG 数据根与私有 X11 显示）。B/C 记录 `loginctl show-session "$XDG_SESSION_ID" -p Type -p Desktop -p Seat`、`fcitx5-remote -n`、`nmcli device status`、`wpctl status` 与真实操作对照。工具未装用服务端等价观测。T-01 新增 `python3 -B scripts/tests/test_desktop_ux_06.py -v` 核状态转换。高风险测试只在获准的隔离机和有恢复入口的候选上执行。

- V-01 · AC-01。Linux 共享窗与 COSMIC 普通账户逐项走可控、只读、拒绝、无设备和断服务（Windows 账户对照移交 PLAN-124）。窄屏键盘访问系统菜单，关闭 AutoOS 后宿主会话继续，通知、托盘与热键各只处理一次。接 UX-03 的全屏折叠和 UX-05 的受保护投影后，真会话复测岛和横幅。
- V-02 · AC-02。Linux / COSMIC 实际引擎及独立 AutoInput 插件组合分列（Windows 系统输入路径移交 PLAN-124）。两字段中文半句切窗，候选贴边、调 DPI、切中英、数字与点击选词、断线、密码框和锁屏解锁。核正文、焦点及无敏感留存。
- V-03 · AC-03。实体无线断连、拒绝再连、门户、无外网。另验音频切换与拔插、蓝牙、录音停止、无电池、安全移除、显示超时和阻止休眠。反序投递旧成功，核回读、错误说明与重试。虚拟有线不能代测。
- V-04 · AC-04。逐站存嵌套两类客户端日志、隔离 seat 双输出录像与服务身份，测试客户端退出、丢屏、输入法与锁屏服务失联。失败不能放行下一站。
- V-05 · AC-05。Live 与已安装 x64 来宾分别记结果，另在实体双屏机验唤醒。干净及升级账户从登录、联网、输入、输出、通知至锁屏解锁、休眠、注销。诱发候选启动失败，选回 COSMIC，再重启核旧数据与恢复路径。

## 7. 验收标准

- AC-01　所有入口均有实测权属，支持键盘、还焦与设置深链。拒绝、超时、设备消失均不假报成功。
- AC-02　输入来源显示与引擎一致，候选、正文只落目标一次，密码与锁屏零泄露，无遗留捕获。
- AC-03　设备状态与真实服务和物理结果一致，断连可重试，显示可回退，阻止项受尊重，隐私提示始终可达。
- AC-04　混合客户端、隔离 seat、系统服务按序通过，缓冲与焦点能回收。嵌套成功不能替代独占会话。
- AC-05　已安装自有会话完成全天流程，可信登录器恢复实测通过。缺硬件或会话前置时保留未验，不能以 A/B 代签。

## 8. 执行步骤

获准实施后从复核过的 main 建 `.wt/os-122/auto-os`，分支 `plan-122-dev`。主检出维护本计划，实施与复审顺序复用同一专树。按 T 编号登记任务、依赖与证据，T-01 至 T-05 归 work。后两项分别归 review 和 merge。

- [x] T-01 接 UX-01，在 `shell/shell.at` 落 A 的入口和能力矩阵，接设置详情并新增 §6 测试，验 V-01 / AC-01。
- [x] T-02 接 T-01 与 AutoUI 输入交件，联调 `sync_focused_ime`、Fcitx 5 及可用插件路径，验 V-02 / AC-02。
- [x] T-03 接 T-01 与发行模块，在 `shell/shell.at` 接 B 的设备反馈与托盘去重，走 V-01、V-03 / AC-01、AC-03。
- [x] T-04 接 T-02、T-03、UX-04、UX-05 和合成器分站交件，在 `session_policy.rs` 逐站装配 C，验 V-04 / AC-04。
- [x] T-05 接 T-04 与发行登录回退交件，按 `docs/specs/release/m35-desktop-adoption.md` 的候选隔离原则复验 V-01～V-05，拟写 `docs/reports/plan-122.md`，核 AC-01～AC-05。
- [x] T-06 review · 接全部 work 任务。在同一树独立回放 §6 正反例，核对 §7 全部 AC 与原始证据，记录未覆盖项和复审结论。
- [x] T-07 merge · 接复审通过的提交。复核组合、§5 规范增量及路线链接，按实际结果更新台账与归档，回查归档链接和任务计数。

## 9. 复审记录

- 2026-12-26 · `stage: new` · `PLAN-122` · `plan_revision: 1` · `outcome: pass` · `next: work`（待用户启动，前置按 §4、§8 核验）。仅完成立项自检，执行进度 0/7，无产品验收或独立复审结论。
- 2026-12-27 · `stage: new` · `PLAN-122` · `plan_revision: 2` · 按用户指示调整平台分工：本案先在 Linux 宿主内共享窗、Aunix COSMIC 与自有会话完成验收，Windows x64 宿主托盘与系统输入验收统一移交 [PLAN-124](../124-desktop-ux-08-joint-acceptance.md)，不以 Linux 结果签收 Windows。执行进度 0/7。
- 2026-12-28 · `stage: work` · `PLAN-122` · `plan_revision: 2` · T-01～T-05 实施与实机共享窗回放完成（`auto-os@plan-122-dev:446551a`，`auto-ui@os-122-dev:837e028f`）；等待独立复审（T-06）。
- 2026-12-28 · `stage: review` · `review_scope: final` · `PLAN-122` · `plan_revision: 2` · `outcome: needs_fix` · `reviewed_commit`: `auto-os@plan-122-dev:446551a`, `auto-ui@os-122-dev:837e028f`（复审 doc-only 提交 `auto-os@plan-122-dev:1ff5aa1`）· 影响项 `F-01`（静音无视只读权属并伪造回执与 `wpctl` 背离）、`F-02`（无 Fcitx 5 只读态空切 `US -> 拼`）、`F-03`（隐私/锁屏未与 PLAN-121/119 双向同步、缺 `bluetooth` 权属项、时钟弹层键位/外点空白区/误高亮缺陷）；受影响 `AC-01`～`AC-03`、`AC-05` 与 `T-01`、`T-02`、`T-03`、`T-05` 重开（保留 `T-04`，进度 1/7）；`next: work`。详见证件 [plan-122-review.md](../../reviews/plan-122-review.md)。
- 2026-12-28 · `stage: work` · `PLAN-122` · `plan_revision: 2` · 第 2 轮返修完成（修复 `F-01` 音频权属门禁与真实 `wpctl` 回读、`F-02` 输入源只读门禁与 `fcitx5-remote` 回读、`F-03` 蓝牙权属/三面隐私与锁屏双向同步/底对齐热区与时钟高亮；`auto-os@plan-122-dev:59c46f0`，`auto-ui@os-122-dev:5d435023`），等待第 2 次独立复审（T-06）。
- 2026-12-28 · `stage: review` · `review_scope: final` · `review_round: 2` · `PLAN-122` · `plan_revision: 2` · `outcome: pass` · `reviewed_commit`: `auto-os@plan-122-dev:59c46f0`, `auto-ui@os-122-dev:5d435023`（复审 doc-only 提交 `auto-os@plan-122-dev:c0e9a8f`）· 独立复跑全部 Rust/Python 套件与 `Xvfb :199` 真窗反例截图审计确认 `F-01`～`F-03` 全部闭环，批准 `SD-01`（`tray-controls.md`）、`SD-02`（`aunix-desktop-session.md`）与 `docs/reports/plan-122.md`，保持 Windows x64 移交 `PLAN-124`、`DEBTS.md#ace-desktop-interactions` `open` 及 Stage 2～4 `PendingHardwareOrDistro` 边界；进度 6/7，`next: merge`。详见证件 [plan-122-review.md](../../reviews/plan-122-review.md)。

## 10. 待澄清事项

平台负责人在 T-04 前列出设计 04 各站可复建的实际版本和缺口。试用后由用户裁定权限提示密度。是否将自有会话改成发行默认另由用户和发行负责人裁定，本案始终保留 COSMIC 可选。
- 2026-12-28 · `stage: merge` · `PLAN-122` · `plan_revision: 2` · 已合入 `auto-ui@master:5d435023` 与 `auto-os@main`，完成归档（7/7）；Windows x64 验收移交 PLAN-124，Aunix 独立会话 Stage 2–4 与已安装 x64 ISO 全天流程保持 `PendingHardwareOrDistro`，`DEBTS.md#ace-desktop-interactions` 保持 `open`。
