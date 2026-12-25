# AutoOS 与 Aunix 桌面体验路线

2026-12-25 · [目标设计](../design/13-desktop-experience.md) · [交互原型](../design/prototypes/desktop/index.html)

**全部为候选。** UX 编号用于跟踪设计的交付顺序，尚未取 Plan 号。后续由 Spark 端在 AutoOS 主检出取号立项，发行时间待定。原型用于评审，交付证据来自对应平台的实际桌面。

先做 [UX-01](#ux-01)。随后分开推进 [网格与小组件](#ux-02)、[工作区与切换](#ux-04)、[通知](#ux-05) 和 [平台入口](#ux-06)。各仓可先独立验证布局算法、任务来源和系统适配。涉及同一宿主、投影协议和 Shell 源文件的变更逐项合入、回放。默认桌面的接口稳定后再开放 [Auto 定制](#ux-07)，最后[联验](#ux-08)。

<a id="ux-01"></a>

## UX-01 · 复现缺口，打通两窗、两桌面

AutoOS 负责 [Shell 源码](../../shell) 与真实场景。AutoUI 负责 [宿主命令与投影](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs)、[窗口可见性与输入](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_rq.rs)。先锁定两仓提交、工具版本与应用组合，在隔离配置上复现。

| 对照项 | 既有证据与要复验的差异 |
| --- | --- |
| 图标、壁纸、任务栏 | [UI-278 追加实测](../../../auto-ui/docs/reports/plan-278.md)已恢复图标双击、壁纸与栏上入口。复验启动、窗口缩放、明暗切换、实际平铺结果和重开 |
| 小组件、通知 | [旧 Dashboard](../specs/shell/dashboard.md)有活视图。[UI DEBT-024、025](../../../auto-ui/docs/plans/DEBTS.md)记录了启动卡片、空通知和关面板后铃铛仍高亮。分别由 UX-03、05 验恢复 |
| 工作区、切窗 | [旧行为](../specs/shell/showdesk-ux-polish.md)包含分区可见性与最近使用顺序。当前 `sync_shell_projection` 只投影工作区 1，最近窗口列表为空。[组件脚本](../../scripts/tests/test_v_shell_age.py)能验命令与首帧，尚需验证宿主消费 |

**建议首个 Plan** 只做 Windows 共享窗口中的两窗往返。打开便笺与计算器，从任务栏切回便笺，新建工作区并移入计算器，往返两次。每步核对前台窗口、任务栏、可见帧和实际键入目标。切回后保留草稿与计算结果，最小化再激活恢复原窗。记录首次失败和修复重放。命名、转场、跨会话恢复留到 UX-04。

<a id="ux-02"></a>

## UX-02 · 统一网格与旧布局迁移

接 UX-01 的工作区身份。AutoOS 管理编辑、撤销和布局版本，AutoUI 共用布局、绘制与命中坐标，Explorer 提供已授权的目录视图。沿用[入口与资料的区别](../design/strategy/desktop-organization-deskbox-reference.md)。

用旧图标顺序、隐藏项、[每壁纸位置和明暗双槽](../specs/shell/showdesk-wallpaper.md)、Dashboard 启用项与跨度做迁移样本。验 1×1 快捷方式、4×4 与 8×3 橱窗、独立组件混排。冲突可取消，缩屏仍可找回对象，重启不重复导入，可恢复原配置。移除资料橱窗后原目录与文件不变。

<a id="ux-03"></a>

## UX-03 · 恢复活小组件与活动岛

接 UX-02 的占格和实例标识。AutoUI 先验证编译路径能挂载 `view mini`、转交输入与释放资源。AutoOS 负责摆放、展开和活动切换，各应用提供状态与动作。

先验时钟跨分钟更新、待办在小组件勾选后主窗同步，再验播放器在桌面、活动岛和主窗间保持同一进度。关闭一面不打断另两面，隐藏时停止无效绘制，提供方退出可重连。接入下载须复用 [ACS-07](autoos-capability-system.md) 的任务身份。

<a id="ux-04"></a>

## UX-04 · 工作区、切换体验与动效

接 UX-01，布局记忆接 UX-02。AutoOS 定义工作与休闲的布局、常用入口、窗口归属和提醒偏好。AutoUI 管理焦点、预览、输入法和合成时序。

验跨区找回已有窗口、显式移窗、撤销切换、连按反向、预览时目标关闭及移除非空工作区。每区独立恢复最近窗口，隐藏窗口无残影、不收键。以同机冷暖两组记录输入到首帧、转场帧间隔与丢帧，按设计预算验收。减少动态效果时任务结果与焦点一致。

<a id="ux-05"></a>

## UX-05 · 通知中心

接 UX-01 的投影与焦点。AutoUI 和 AutoOS 先让一款真实应用的通知可达、可清除，关闭按钮、外点和 Esc 同步复位铃铛。再接 [ACS-07](autoos-capability-system.md) 的 AutoGet、AutoMan 摘要与提醒，任务执行与取消授权归提供方。

同一任务多次更新只留一条，活动岛与中心状态一致。免打扰不弹横幅，锁屏隐藏正文，重启不重复。点击回到原工作区和任务，来源消失时给出说明。清除通知不取消任务。

<a id="ux-06"></a>

## UX-06 · 托盘与 Aunix 系统会话

接 UX-01 的面板路由。AutoOS 负责快捷入口，auto-os-config 负责完整设置，AutoUI 与 AutoInput 负责平台输入，auto-os-distro 负责会话和恢复。

1. **宿主内桌面**按可用能力区分查看状态、打开宿主设置和可直接控制。验证拒绝、设备缺席和服务失联，动作后重新读取状态。
2. **Aunix COSMIC**复验[输入法切换与锁屏](../../../auto-input/docs/specs/autoime/linux-fcitx5-cosmic.md)、Wi-Fi 连接失败与重试、音频输出和电源。复用现有会话，避免重复托盘与通知。
3. **Aunix 自有会话**在[合成器与会话能力](../design/04-rqhost-platform-and-compositor.md)就绪后，独立验登录、联网、输入、通知、锁屏解锁、休眠唤醒、注销和故障恢复。保留已验证的可用会话入口。

<a id="ux-07"></a>

## UX-07 · Auto 定制与回滚

接 UX-02 至 06 的稳定接口。AutoOS 提供默认样式与另一套布局，AutoUI 负责 [Shell 编译与生成物一致性](../../../auto-ui/crates/auto-ui-tools/src/rust_ui.rs)，AutoLang 负责语言检查，设置提供预览与恢复。

用同一套用户数据切换两份 Auto 源码，验证栏位、组件与快捷操作可独立重排。语法错误、版本不符、越权、启动超时或崩溃均能返回上次可用布局，保留应用窗口和数据。默认桌面不依赖用户包或旧 VM。

<a id="ux-08"></a>

## UX-08 · 跨平台联验

UX-01 至 07 分项通过后，AutoOS 汇总同版制品、配置样本、输入记录、画面与持久化回读。分别记录 Windows 共享窗口、Vue 适用表面、Aunix COSMIC 与自有会话的通过、失败和未覆盖项。引擎切换沿 [AACE 交接路线](../design/strategy/aace-m85-delivery.md)另验。

新用户与升级用户各走一遍整理桌面、切换工作、处理通知、断网恢复和回滚。覆盖[发行明暗原图](../../../auto-os-distro/docs/specs/branding.md)、缩放、键盘全程、读屏、减少动态效果与长时资源回收。对照 UX-01 逐项附复现步骤和结果，未通过项在[债务台账](../plans/DEBTS.md)标明责任、影响与关闭条件。
