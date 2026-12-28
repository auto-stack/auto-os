# AutoOS 与 Aunix 桌面体验路线

2026-12-27 · [目标设计 r1](../design/13-desktop-experience.md) · [交互原型](../design/prototypes/desktop/index.html) · [组合债](../plans/DEBTS.md#ace-desktop-interactions)

**已在 auto-os 主检出取号：PLAN-117（UX-01）已在 Linux 共享窗范围完成复审、合入并归档；按 2026-12-27 用户裁定，UX-01～07（PLAN-117～123）统一先在 Spark Linux ARM64 共享窗（及对应 Aunix 路径）实施与验收，全部 Windows x64 验收统一集中到 [PLAN-124（UX-08）](../plans/124-desktop-ux-08-joint-acceptance.md) 收口（不以 Linux 结果签收 Windows）。其余七案（PLAN-118～124，均已更新至 r2）仍为 drafting，尚未实施。** 共 54 项任务，其中实施与验证 38 项、独立复审 8 项、合入归档 8 项。 以 `4862b01` 的设计 13 和原路线为起点。UX 是设计编号，PLAN 是交付编号。原型只用于比较视觉与交互，产品沿用 Auto、AutoUI、编译 Shell 和当前宿主。发行时间未定。

## 执行顺序与并行范围

下表的前置列与各案 `depends_on` 一致，列出最终验收所需的系列计划。可并行的早期任务以起点列和各案 §8 为准，外部交件单列。

| 方向 | 正式计划 | 验收前置 | 最早可做 | 另需核验 |
|---|---|---|---|---|
| [UX-01](#ux-01) | [PLAN-117](../plans/archive/117-desktop-ux-01-window-regression.md) · 两窗两区与桌面交互回归修复（Linux r2 已归档） | 无 | Linux 基线已合入；Windows 125%/175% 补验统一移交 PLAN-124 | 同版 AutoUI、Notes、Calc 及可复建组合 |
| [UX-02](#ux-02) | [PLAN-118](../plans/archive/118-desktop-ux-02-grid-migration.md) · 统一网格、应用与资料橱窗及旧布局迁移（Linux r2 已归档；[报告](../reports/plan-118.md) / [复审](../reviews/plan-118-review.md)） | 117 | Linux 基线已合入；Windows 125%～200% 补验统一移交 PLAN-124 | Explorer Seam B 只读代理与原子持久化已实证 |
| [UX-03](#ux-03) | [PLAN-119](../plans/archive/119-desktop-ux-03-widgets-island.md) · 可交互小组件、活动岛与共享业务状态（r2 · Linux 已完成，Windows 移交 124） | 118 | 已完成归档（[报告](../reports/plan-119.md) · [复审](../reviews/plan-119-review.md)） | 编译 mini 与四个应用状态回执 |
| [UX-04](#ux-04) | [PLAN-120](../plans/archive/120-desktop-ux-04-workspaces-motion.md) · 虚拟桌面、窗口管理与切换动效（r2 · Linux 已完成，Windows 移交 124） | 117、118 | 已完成归档（[报告](../reports/plan-120.md) · [复审](../reviews/plan-120-review.md)） | 实际多窗、合成测点、Launcher |
| [UX-05](#ux-05) | [PLAN-121](../plans/archive/121-desktop-ux-05-notifications-acs.md) · 通知中心与 ACS 任务、通知及提醒接入（r2 · Linux 已完成，Windows 移交 124） | 117、119、120 | 已完成归档（[报告](../reports/plan-121.md) · [复审](../reviews/plan-121-review.md)） | ACS-07 摘要与提醒宿主接线、上游调度方按 §10 挂待 |
| [UX-06](#ux-06) | [PLAN-122](../plans/archive/122-desktop-ux-06-tray-aunix-session.md) · 系统托盘、设备控制与 Aunix 独立会话（r2 · Linux 已完成归档，Windows 移交 124） | 117、120、121 | 已完成归档（[报告](../reports/plan-122.md) · [复审](../reviews/plan-122-review.md)）；独立会话 Stage 2–4 保持 `PendingHardwareOrDistro` | 设计 04 分站交件、可信登录与退回 COSMIC |
| [UX-07](#ux-07) | [PLAN-123](../plans/archive/123-desktop-ux-07-auto-customization.md) · Auto 桌面变体、隔离预览与安全回滚（r2 · Linux 已完成归档，Windows 移交 124） | 118、119、120、121、122 | 已完成归档（[报告](../reports/plan-123.md) · [复审](../reviews/plan-123-review.md)） | 受限编译、进程隔离、可信恢复 |
| [UX-08](#ux-08) | [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md) · 跨平台体验、性能、稳定性、无障碍与 Windows 总验收（r2） | 117、118、119、120、121、122、123 | 117 后可备样；七案 Linux/Aunix 通过后统一执行 117～123 Windows x64 补验与总联验 | 同版制品、Windows x64 实体环境、Aunix 设备与用户试用 |

1. **先恢复基线。** 117 先核[来源与 pin](../plans/DEBTS.md#ux-composition-inputs)，以两窗两区的真实输入、呈现和应用回读固定首败和比较样本。同步记录卡片、通知、平铺和旧配置，不把这些观察写成修复完成。
2. **分开推进。** 117 通过后，118 网格、120 切换状态、121 基础通知、122 平台探测可并行。118 的矩形与实例接口同时供 119 和 120 使用。119 先交共享视图，由 121 接真实下载，避免互等。外仓可独立准备受检编译、任务摘要、提醒与设备适配。
3. **按依赖集成。** 建议共享文件依次合入 118 → 119 → 120 → 121 → 122。119、120 间无强依赖，可交换顺序。每次重建同源编译包并重放受影响的上游路径。122 的宿主和 COSMIC 验证先行，自有会话须等下文各站。
4. **定制、Windows 补验与联验。** 123 先内置、后隔离用户包（先验 Linux/Aunix）。124 的测量方案与夹具可提早准备，待 117～123 的 Linux/Aunix 分项全部通过后，在 124 统一执行 **PLAN-117～123 全套 Windows x64 共享窗补验（V-00）** 与跨平台总联验。关键故障回原责任方修复后重测。

<a id="ux-owners"></a>

## 跨仓责任与技术边界

| 主改仓 | 负责交付与边界 |
|---|---|
| auto-os | [五个 Auto 面](../../shell)、[桌面入口与装配](../../host/desktop/src)、窗口与会话产品策略、配置迁移、组合收据。八份正文只在这里维护 |
| auto-ui | 通用命令、投影、RQ 表面与输入、编译包和生成物、辅助技术、资源回收。`desktop_host.rs`、`desktop_rq.rs`、协议、`crates/shell-pack` 与 OS 侧消费这些接口的文件逐项合入，同一文件同时只由一人修改 |
| auto-lang | 语言前门、类型检查、诊断、编译限制和引擎交付。OS 计划只留指针，不引入语言层对桌面的反向依赖。不改其 crates 时不在该仓跑 Cargo 测试或 docs_gen |
| auto-input 与 auto-os-config | 前者管输入引擎、插件、候选与学习，Windows 直连复用 [PLAN-080](../plans/080-windows-desktop-autoinput-direct.md)。后者管设置读写、详情、变体编辑与恢复，OS 快捷入口只消费授权状态 |
| auto-os-distro | 发行原图、COSMIC 与输入模块、安装、会话选择及系统回退。沿用[已有恢复依据](../reports/plan-109.md)，不提前改默认登录 |
| 应用与服务仓 | Notes、Calc 提供业务验收，Explorer 提供只读资料，Launcher 提供搜索，Clock、Todo、Music、Monitor 提供 mini，Clock、Calendar、Todo 提供提醒输入，AutoGet、AutoMan 持有各自任务与授权 |

通用能力或应用改动先查主改仓现有计划，缺项由主改仓取号，在双方计划或 README 互链并标明验收责任。桌面专树遵守 [AGENTS.md](../../AGENTS.md)。应用开发与复审在同一独立 clone 的 main 顺序进行，交付、验证、推送后才核干净的 detached 组合检出，按需同步 gitlink 与 `apps.pins.json`。路径按环境覆盖、兄弟检出、主检出解析，不建文件系统链接。本轮不变更外仓或组合版本。

- **ACE / AACE。** [M5 联合记录](https://github.com/auto-stack/auto-lang/blob/8e918cc8fc1e32db2c3cd3ea5f648acbc3e9692d/docs/reports/plan-1467.md)为 Spark Linux ARM64 有条件签收，产品仍用 Rust ACE。Windows 的 UX 修复沿现用 RACE。M4～M8 不加异机 AACE 门。[M8.5](../design/strategy/aace-m85-delivery.md) 保持 A Spark 原生 → B KVM Aunix ARM64 → C Windows x64 → D VMware Aunix x64 → E 正式替换。每站同版重验并可回退，保留 M13 后发布验收。
- **AGE / RQHost。** [B1](../reports/plan-075-delivery.md)仅证明普通 ACE 共享合成。遵守[设计 10](../design/10-v0.6-age-autoui-desktop-web-roadmap.md)的 A2+B1 → B2 和 A2+C1 → C2，不能把普通节点脚本、游戏视口或 Vue 当作彼此的验收。独立会话按[设计 04](../design/04-rqhost-platform-and-compositor.md)从混合嵌套、隔离 seat 与输出、系统服务到安装登录与回退逐站验证。
- **ACS。** [ACS-07](autoos-capability-system.md#acs-07)的桌面消费归 121。下载权限对账、调度、安装授权和工作项存储仍在原主线。[ACS Studio 登记表](../plans/acs-studio/README.md)的八项计划已在 `e3f4796` 对齐。目录、发现和 Studio 预装不授予任务控制权。

<a id="ux-checks"></a>

## 共同验证要求

- 实施前确认仓库、分支、各提交、工具链、构建锁、应用来源、引擎和恢复件。启动桌面或合入前运行 `pwsh -File scripts/check-app-submodules.ps1` 或 `bash scripts/check-app-submodules.sh`，核 `python3 -B scripts/verify-app-links.py --metadata-only` 与完整组合检查。嵌套入口及兄弟仓按 manifest 独立复核。记录实际失败，来源不清不能进入产品签收。
- 保留旧用户原始副本，分列新装、升级、重启和降级。显式配置优先，深色紫雷 `purple.png`、浅色茶舍 `songyu.png` 和双槽不变，悬岩潮汐可选。按[主题合同](../specs/shell/host-theme-policy-and-delivery.md)核热切、低功耗实色与减少动态。HTML 的单击、画布缩放和模拟设备不作为生产默认。
- 复用 [V-SHELL-AGE 与 Vue 验证范围](../specs/shell/ace-desktop-and-app-compatibility.md)，分别记录 AV、AC、A2R 和 Vue 的适用面与缺口。编译 Shell 必须使用受检生成物，拒绝旧 VM 和解释式 `AUTO_SHELL_PACK`。检查真实输入 → 命令 → 状态 → 画面与焦点 → 业务回读。证据按候选、平台、用例和时间对应，不含凭据或用户正文。
- 每案按设计 §3.1、§6.3 预留对比度、命中、键盘、响应和动效回归，最终阈值见 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md) §7。实际呈现与代理测点分开。先记失败再重放，漏测不计通过。组合债只在 124 核全同版证据后处理。

## 从旧 AutoVM 到编译桌面

以 AutoLang `167dd0a4c0` 的 `crates/auto-ui-runtime/src/ui/{session.rs,iced/renderer.rs}` 为历史对照，现版以 AutoUI `1940ef376b` 和本仓源码为准。立项阶段复验了交互原型的五种视口和三套主题，以下产品差距来自源码及已有报告，仍需按 117 录制真窗基线。

| 用户动作 | 旧实现与现状 | 处理方式 |
|---|---|---|
| 切窗、移窗、显示桌面 | 旧版有分区与 MRU，现有槽位可升降，宿主仍投影单区，切换器层未接通 | 117 恢复路由和可见性，120 重构预览与窗口策略，新增模板、手势和可中断动效 |
| 在桌面整理内容 | 旧版有位置表、壁纸双槽和 Dashboard 固定框，编译宿主仍按固定栏高算行数 | 118 保留旧键，重构几何与迁移，新增两类橱窗和暂存 |
| 直接操作组件 | 旧版无窗会话可升格，当前状态卡仅能开应用 | 119 重建编译挂载与生命周期，新增岛和多视图回执 |
| 处理任务和消息 | 旧版有来源和历史，现有宿主发空表，关闭可见性分散 | 121 恢复收清与还焦，重构已读、过滤和历史，接入 ACS |
| 管理设备和登录 | 现有托盘预留位与 COSMIC 客户端不具备系统会话所有权 | 122 复用 [UI-261 输入与文件服务](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/plans/archive/261-m3-desktop-input-and-file-services.md) 的适用路径，新增按权限控制和独立会话验收 |
| 换外壳、验证升级 | 已有固定编译面、局部脚本和单宿主记录 | 123 新增受检变体与恢复，124 新增同版跨平台与用户试用证据 |

## 分项交接

<a id="ux-01"></a>

### UX-01 · [PLAN-117](../plans/archive/117-desktop-ux-01-window-regression.md) · 复现缺口，打通两窗、两桌面

**Linux 共享窗范围已完成第三次独立复审并合入归档**（AutoUI `master@ecf95d0f`、AutoOS `main@90336f0`），详见[交付报告](../reports/plan-117-delivery.md)、[第三次正式复审](../reviews/plan-117-review-03.md)及过程记录（[初次走查](../reports/plan-117.md)、[首轮返修](../reports/plan-117-repair-01.md)、[第二轮返修](../reports/plan-117-repair-02.md)）；SD-01（[`rqhost-assembly-and-fidelity.md`](../specs/shell/rqhost-assembly-and-fidelity.md)）与 SD-02（[`showdesk-ux-polish.md`](../specs/shell/showdesk-ux-polish.md)）已随合入发布。Windows x64 125%/175% 验收已按 2026-12-27 r2 裁定统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)；历史 143 与 Spark GB10+Xvfb 偶发 `vkCreateDevice`/`InvalidSurface` 仍在[组合台账](../plans/DEBTS.md#ace-desktop-interactions)保持 `open`。接入需配套编译 Shell、AutoUI 和经核验的组合；平铺、活卡、通知和跨平台放行保持原分工。

AutoOS 负责 [Shell 源码](../../shell) 与真实场景。AutoUI 负责 [宿主命令与投影](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs)、[窗口可见性与输入](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_rq.rs)。先锁定两仓提交、工具版本与应用组合，在隔离配置上复现。

| 对照项 | 既有证据与要复验的差异 |
| --- | --- |
| 图标、壁纸、任务栏 | [UI-278 追加实测](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/reports/plan-278.md)已恢复图标双击、壁纸与栏上入口。复验启动、窗口缩放、明暗切换、实际平铺结果和重开 |
| 小组件、通知 | [旧 Dashboard](../specs/shell/dashboard.md)有活视图。[UI DEBT-024、025](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/plans/debts.md)记录了启动卡片、空通知和关面板后铃铛仍高亮。分别由 UX-03、05 验恢复 |
| 工作区、切窗 | [旧行为](../specs/shell/showdesk-ux-polish.md)包含分区可见性与最近使用顺序。AutoUI `1940ef376b` 的 `sync_shell_projection` 只投影工作区 1，最近窗口列表为空。[组件脚本](../../scripts/tests/test_v_shell_age.py)能验命令与首帧，尚需验证宿主消费 |

**首案** 聚焦共享窗口中的两窗往返（r2 已先在 Spark Linux ARM64 共享窗完成验收并归档，Windows x64 125%/175% 补验统一移交 UX-08 / PLAN-124）。打开便笺与计算器，从任务栏切回便笺，新建工作区并移入计算器，往返两次。每步核对前台窗口、任务栏、可见帧和实际键入目标。切回后保留草稿与计算结果，最小化再激活恢复原窗。记录首次失败和修复重放。命名、转场、跨会话恢复留到 UX-04。

<a id="ux-02"></a>

### UX-02 · [PLAN-118](../plans/archive/118-desktop-ux-02-grid-migration.md) · 统一网格与旧布局迁移（Linux r2 已归档）

接 UX-01 的工作区身份。AutoOS 管理编辑、撤销和布局版本，AutoUI 共用布局、绘制与命中坐标，Explorer 提供已授权的目录视图。沿用[入口与资料的区别](../design/strategy/desktop-organization-deskbox-reference.md)。

用旧图标顺序、隐藏项、[每壁纸位置和明暗双槽](../specs/shell/showdesk-wallpaper.md)、Dashboard 启用项与跨度做迁移样本。验 1×1 快捷方式、4×4 与 8×3 橱窗、独立组件混排。冲突可取消，缩屏仍可找回对象，重启不重复导入，可恢复原配置。移除资料橱窗后原目录与文件不变。

<a id="ux-03"></a>

### UX-03 · [PLAN-119](../plans/archive/119-desktop-ux-03-widgets-island.md) · 恢复活小组件与活动岛（Linux 已完成归档 · Windows 移交 PLAN-124）

接 UX-02 的占格和实例标识。AutoUI 先验证编译路径能挂载 `view mini`、转交输入与释放资源。AutoOS 负责摆放、展开和活动切换，各应用提供状态与动作。

先验时钟跨分钟更新、待办在小组件勾选后主窗同步，再验播放器在桌面、活动岛和主窗间保持同一进度。关闭一面不打断另两面，隐藏时停止无效绘制，提供方退出可重连。下载联调由 UX-05 负责，须复用 [ACS-07](autoos-capability-system.md#acs-07) 的任务身份。

<a id="ux-04"></a>

### UX-04 · [PLAN-120](../plans/archive/120-desktop-ux-04-workspaces-motion.md) · 工作区、切换体验与动效

接 UX-01，布局记忆接 UX-02。AutoOS 定义工作与休闲的布局、常用入口、窗口归属和提醒偏好。AutoUI 管理焦点、预览、输入法和合成时序。

验跨区找回已有窗口、显式移窗、撤销切换、连按反向、预览时目标关闭及移除非空工作区。每区独立恢复最近窗口，隐藏窗口无残影、不收键。以同机冷暖两组记录输入到首帧、转场帧间隔与丢帧，按设计预算验收。减少动态效果时任务结果与焦点一致。

<a id="ux-05"></a>

### UX-05 · [PLAN-121](../plans/archive/121-desktop-ux-05-notifications-acs.md) · 通知中心（Linux 已完成归档 · Windows 移交 PLAN-124）

接 UX-01 的投影与焦点。AutoUI 和 AutoOS 先让一款真实应用的通知可达、可清除，关闭按钮、外点和 Esc 同步复位铃铛。再接 [ACS-07](autoos-capability-system.md#acs-07) 的 AutoGet、AutoMan 摘要与提醒，任务执行与取消授权归提供方。

同一任务多次更新只留一条，活动岛与中心状态一致。免打扰不弹横幅，锁屏隐藏正文，重启不重复。点击回到原工作区和任务，来源消失时给出说明。清除通知不取消任务。

<a id="ux-06"></a>

### UX-06 · [PLAN-122](../plans/archive/122-desktop-ux-06-tray-aunix-session.md) · 托盘与 Aunix 系统会话（Linux 已完成归档 · Windows 移交 PLAN-124）

接 UX-01 的面板路由。AutoOS 负责快捷入口，auto-os-config 负责完整设置，AutoUI 与 AutoInput 负责平台输入，auto-os-distro 负责会话和恢复。

1. **宿主内桌面**按可用能力区分查看状态、打开宿主设置和可直接控制。验证拒绝、设备缺席和服务失联，动作后重新读取状态。
2. **Aunix COSMIC**复验[输入法切换与锁屏](https://github.com/auto-stack/auto-input/blob/main/docs/specs/autoime/linux-fcitx5-cosmic.md)、Wi-Fi 连接失败与重试、音频输出和电源。复用现有会话，避免重复托盘与通知。
3. **Aunix 自有会话**在[合成器与会话能力](../design/04-rqhost-platform-and-compositor.md)就绪后，独立验登录、联网、输入、通知、锁屏解锁、休眠唤醒、注销和故障恢复。保留已验证的可用会话入口。

<a id="ux-07"></a>

### UX-07 · [PLAN-123](../plans/archive/123-desktop-ux-07-auto-customization.md) · Auto 定制与回滚

接 UX-02 至 06 的稳定接口。AutoOS 提供默认样式与另一套布局，AutoUI 负责 [Shell 编译与生成物一致性](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/crates/auto-ui-tools/src/rust_ui.rs)，AutoLang 负责语言检查，设置提供预览与恢复。

用同一套用户数据切换两份 Auto 源码，验证栏位、组件与快捷操作可独立重排。语法错误、版本不符、越权、启动超时或崩溃均能返回上次可用布局，保留应用窗口和数据。默认桌面不依赖用户包或旧 VM。

<a id="ux-08"></a>

### UX-08 · [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md) · 跨平台联验与 Windows 集中收口

UX-01 至 07 的 Linux/Aunix 分项通过后，AutoOS 汇总同版制品、配置样本、输入记录、画面与持久化回读，并**统一执行 PLAN-117～123 全部暂缓的 Windows x64 共享窗验收（V-00，含 125%/175% 与 `--strict-shell`）**。分别记录 Windows 共享窗口、Vue 适用表面、Aunix COSMIC 与自有会话的通过、失败和未覆盖项。引擎切换沿 [AACE 交接路线](../design/strategy/aace-m85-delivery.md)另验。

新用户与升级用户各走一遍整理桌面、切换工作、处理通知、断网恢复和回滚。覆盖[发行明暗原图](https://github.com/auto-stack/auto-os-distro/blob/936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77/docs/specs/branding.md)、缩放、键盘全程、读屏、减少动态效果与长时资源回收。对照 UX-01 逐项附复现步骤和结果，未通过项在[债务台账](../plans/DEBTS.md)标明责任、影响与关闭条件。
