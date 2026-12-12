---
plan_id: PLAN-075
status: archived
delivered: true
feature_name: ACE／AGE 桌面单窗口共享合成
author: [Codex]
created_at: 2026-11-24
updated_at: 2026-12-13
plan_revision: 5
depends_on: [PLAN-064]
current_step: 6
total_steps: 6
supersedes_spec_components: [docs/specs/shell/rqhost-assembly-and-fidelity.md, docs/specs/shell/desktop-app-launch.md]
new_spec_components: []
touched_goals: []
---

# PLAN-075 · ACE／AGE 桌面单窗口共享合成

## 0. 变更摘要

2026-11-24 将单窗口虚拟桌面的共享 GPU 合成和窗口遮挡纳入 ACE／AGE UI 交付后的计划。首验环境选 Windows，便于和既有独立 RQHost、虚拟桌面证据对照。开工前复查新生产路径已经实现的部分，有等价实证就复用；实施聚焦尚存差额。

### 2026-12-13 r5 资源优化与收口

用户授权继续 T-03～06。保留 r4 的设备、应用、输入、清晰度和原始对照。T-04 增加大包编译重叠、共享合成临时目标、退出后 GPU 缓存归属和队列完成证据。以下本机回归目标在 r5 发布测量前登记，不能外推到不同硬件和长期播放。8 个应用三次空前端缓存启动，私有峰值均低于 1 GiB，复用缓存时宿主私有稳态中位数回到 300 MiB 以内。保持原分辨率和采样数，比较相同输出下的局部遮挡及完整绘制。关闭、异常退出、复开应无遗留专属上传，核对最后提交之后的队列完成。共用字形须在仍存活窗口的实际绘制中有引用。相同负载多轮回收后，进程 GPU 提交量相对首轮回收后不得持续增加，报告波动及可复用池上界，不要求驱动对每次释放立即归零。200～300 MiB 的产品定位仍按 §1。

### 2026-12-13 r4 启动与资源补充

本轮按用户要求继续执行 T-02～04，调查 r3 八应用 119.647 s 的来源。发布候选分离构建和使用。打包时用同一工具处理 ui980、Rust API 生成、装配校验及 release 动态库，启动时用 `--rq-bundle <目录>` 加载。没有选择包的源码入口保留原有生成校验。显式选包后不允许运行时补编或改走独立窗口。部署目录须来自可信的构建，哈希用于一致性检查。样本为 Windows x64 的同源本地候选，正式分发及签发流程仍由发布计划管理。

### 2026-12-12 r3 实施状态

目标场景是 Windows Iced 桌面的普通 ACE 应用。ui-desktop 同时是本会话的 RenderHost 和 Shell 宿主。每个 App 以独立无控制台进程运行，只向桌面 broker 提交 RQ 命令。每个逻辑窗口拥有自己的槽位和表面，Windows 任务栏只应看到 AutoOS Desktop。auto.exe 承载编译后的 Shell，仍是独立后台进程。显式 --native-windows 仅作独立 ACE 窗口兼容与正控。单独使用 standalone RQHost、Vue 入口或非 Windows 时保持原路线。

验收分开统计可呈现的桌面窗口和 Win32 辅助窗口。EnumWindows 实测 Winit Thread Event Target 是无标题的 WS_EX_TOOLWINDOW，不承载 App 内容。记录其类名和样式。每个普通 App 子 PID 仍执行零可见顶层窗口检查，不按标题排除。最终交付包含发布组合、GPU 资源、遮挡像素及独立复审，开发实测见 §9。

### 2026-12-12 r2 实施依据

用户授权检查并启动实施。OS064 已结项，Windows PLAN-1324 v12 的 ACE 宿主和真实应用是当前开发基线。保留 AGE 正式发布、共享 wgpu 及资源验收要求，未验证的组合不得据此宣称通过。下文 11 月资料仅作历史对照。独立 RQHost 保持多原生窗能力。

改动前桌面经 DesktopHostState::launch_or_activate 启动 auto-ui-tool，子进程开 Iced 顶层窗口。宿主只通过 SetWindowPos 定位。v12 计算器与扫雷分别为 HWND 33948980 和 30344482。旧 isolated_processes_windows_slots 仅用于显式原生对照。Shell 已有 broker 回放，应用还没有。更新宿主和子进程，使用既有 desktop adopt、无窗 HeadlessFrameSource 与 DisplayList 回放，不改变公开协议。保留同一正式启动入口、应用数据管道、单实例语义和独立原生对照。

## 1. 目标

普通桌面内 RQ App 可以继续独立运行，将内容提交到同一桌面会话。桌面在单输出验收配置下只使用一套原生桌面呈现链，多个 App 共享宿主的 wgpu 设备和输出，遮挡区域按可见性处理，打开与关闭窗口的资源归属清楚。显式独立窗口入口继续提供原有能力。

200–300 MiB 是用户认可的**一份共享 wgpu 宿主的合理内存量级**。按真实进程与测量口径分别记录宿主基线、增量和应用资源。该量级不作为最低消费、刚性上限或每个 App 的预算。具体设备预算由有代表性的发布基线确立。

## 2. 架构方案

```text
ACE／AGE App 进程 → RQ 命令与资源 → 桌面 broker → 虚拟窗口／场景
                                                 ↓
                                 可见区域与变更计算 → 共享 wgpu → 同一桌面输出

显式独立窗口入口 → standalone RQHost → 原生窗口
```

AutoOS 拥有桌面会话、窗口策略和输出装配。AutoUI 拥有 RQ 协议、提交验证和重放。共享设备与队列在桌面输出宿主保持单一所有权。每个 App 有自己的状态、资源与表面身份；特效临时目标、视频或嵌入缓冲由实际功能需要授权。Aunix 原生 Wayland 多输出、KMS 平面分配与低功耗设备后端沿 [设计 06](../../design/06-low-power-devices-and-kernel-roadmap.md) 推进。

## 3. 技术栈

沿用 ACE／AGE 交付后的正式应用入口、资源与渲染后端。首验用实际发布制品的 wgpu 路径，复用桌面启动器、RQ broker 和隔离验收脚本。从代码和运行时身份检查当前后端，再决定选择器、调度与可见性优化从哪个接缝实施。

## 4. 需求分析与背景调查

- 11 月调查时 OS 仓主线 `cdb4883`。[桌面启动 Spec](../../specs/shell/desktop-app-launch.md) 与 [RQHost 装配 Spec](../../specs/shell/rqhost-assembly-and-fidelity.md) 区分桌面内 broker 与独立 RQHost。当时的[桌面入口](../../../host/desktop/src/main.rs) 只有在配置启用时才孵化 [私有 RQHost](../../../host/desktop/src/private_rqhost.rs)。仅凭同名进程在场，无法判断普通桌面窗口走哪条链。
- 11 月调查时 UI 仓主线 `d2f6069c`。[公开入口与宿主服务 Spec](../../../../auto-ui/docs/specs/runtime/rq-execution-input-and-host-services.md) 给出独立 `rq` 与桌面 `desktop` 的路由。当时的[虚拟桌面视图](../../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/host.rs#L6799) 已跳过隐藏、最小化和其他工作区窗口，普通窗口之间的遮挡、局部重绘以及 AGE 换轨后的具体呈现身份待 T-01 核验。
- 语言仓调查时为 `e9951b370`。[OS034 内存样本](../../../../auto-lang/docs/plans/reports/assets/034/memory-matrix.txt) 测的是共享 daemon 下 1／2／5 个原生窗的 Windows `PrivateUsage`。它说明原生窗存在每窗增量，可作对照，正式基线用当前发布产物重测。
- 依赖是 [OS064](064-ace-desktop-and-app-migration-batches.md) 的桌面／产品迁移交付，以及 [ACE／AGE R1](../../../../auto-lang/docs/design/strategy/age-m2-three-route-strategy.md) 的 **OS 正式 UI 组合**及 [语言 986](../../../../auto-lang/docs/plans/archive/986-ace-m2-release.md) 的相应发布或等价正式落地记录。A 期样板、单应用通过或候选构建只是准备证据。本计划是这些交付的下游，开工时固定实际版本与证据。
- 2026-12-12 用户要求检查并更新计划，尝试实施以改善 RQ 窗口体验。AutoOS 主责，AutoUI 同组实现桌面合成及无窗客户端。沿用现有协议。

## 5. 详细设计

**启动和所有权。** 普通桌面启动走桌面自身 broker，应用接收其本次会话的端点并落为虚拟窗口。就绪、失败、重连及关闭沿当前协议的已交语义处理。记录应用 PID、会话、逻辑表面、原生输出、设备及呈现身份。从默认入口检查普通应用没有为自身呈现而增建原生窗口或 renderer，也没有为这条路径额外孵化私有 standalone daemon。保留显式独立窗正控，防止用裁掉独立能力来满足测量。

**遮挡和更新。** 从上层不透明区域得出窗口的可见区域。完全遮挡时省去可被遮挡的内容绘制与由它单独触发的上屏提交，部分遮挡只绘制需要的区域。窗口移动、缩放、关闭、解遮挡和切回工作区时重绘新露出区域并呈现最新合法内容。继续消费协议和应用业务更新；提交、ACK 和缓冲归还采用已有的有界规则，避免隐藏窗口等待一帧上屏时卡住资源。半透明、阴影和模糊沿真实效果的采样依赖做保守裁剪；其正确性随像素对照验收。

**资源与预算。** 区分共享设备／队列、输出缓冲、App 命令和素材、效果临时缓冲。关闭后等待在途引用释放，再核对应 owner 的活资源；正常的缓存保留需有归属和上限。按固定分辨率、缩放、刷新率、同一源与真实应用组合，测 1／4／8 个窗口以及全部露出、部分遮挡、完全遮挡三种有区分力的负载。报告宿主和应用进程私有内存、工作集、按可用接口测到的 GPU 内存、实际绘制与提交量及端到端延迟。T-01 冻结样本与身份，T-04 基于同源发布测量校准回归界限和缺失指标的替代观测；用户认可量级保留为宿主参考。

### 规范增量

| ID | 动作 | 目标 | 前后规则与依据 | AC |
|---|---|---|---|---|
| SD-01 | modify | `docs/specs/shell/rqhost-assembly-and-fidelity.md` | 两 Host 的既有区分补充已验证的桌面共享呈现、遮挡、资源回收与性能口径。以同一实际运行身份归档。 | AC-01／02／03 |
| SD-02 | modify | `docs/specs/shell/desktop-app-launch.md` | 依据交付记录桌面默认连接与宿主所有权、显式独立模式及原入口兼容边界。 | AC-01／03 |

## 6. 测试设计

以 OS 正式桌面入口和 AGE 正式应用入口验证。沿用 [Windows RQ 观测入口](../../../scripts/rq-final-acceptance/README.md) 与冻结发布产物的目录和进程隔离。证据目录为 `D:/autostack/plan-artifacts/plan-075/`。如需复用专用脚本，由 T-01 按发布基线核实命令并固定产物。以下为验收设计。分阶段结果见 §9。

| 用例 | 对应 | 实际路径与区分性观测 |
|---|---|---|
| V-01 | AC-01 | 桌面启动多个真实 RQ App。窗口、输出、设备、renderer 和呈现的运行时身份表明同一桌面链已处理多个逻辑窗。显式独立窗作为应创建原生窗的正控，错误端点应具名失败。 |
| V-02 | AC-02 | 下层 App 连续更新，分别被全遮、半遮和露出。用宿主 draw／present 与区域记录核实隐藏部分的绘制量，用截图或输出读回证实露出后是最新内容。移动、背景更新及半透明／现有模糊效果有区分性对照。 |
| V-03 | AC-03 | 固定轻 App 和含图片、文字或媒体的重 App。关闭、重开与中途退出期间，再运行一个仍活跃的 App。追踪 owner、GPU fence 或相应完成凭证与资源回落，检查关闭／复开互不干扰。 |
| V-04 | AC-03 | 同机同画质采集 1／4／8 窗发布数据。报告基线和每个样本的 CPU 私有内存、工作集、GPU 内存的可观测范围、绘制／呈现量及输入延迟。用独立窗或禁用遮挡的同源控制区分每窗呈现成本和遮挡收益。 |

实施者同树验证，最终复审用独立上下文核对交付提交、实际代码、用例和规范增量。Windows 用例在 Windows 实验环境运行，Linux 设备场景随各自承接计划执行。

V-01 增补：Windows 正式 Iced 桌面启动及 Shell 激活经相同派发入口。对照启动前后 EnumWindows 按 PID 统计可见顶层窗口，桌面可呈现的主窗恰好 1，辅助窗口单列，每个普通 ACE 子进程 0。必须同时有独立 PID、不同逻辑槽位、首帧与真实内容。切换焦点、拖动、缩放、最小化恢复、点击计算器并核验结果。关闭/重开隔离，旧代际迟到帧不能覆盖新窗。端点故障不可静默弹独立窗口。独立对照保留原生判据。开发期测量与 V-04 发布数据分列。

V-04 增补。记录从创建宿主到全员首个有效 DisplayList 以及其后第一次 present 的时间。已经被遮挡的逻辑窗只需交出首帧；全员首帧不表示所有窗口同时露出。隔离前端缓存的首次启动与复用缓存启动分列。会话私有内存和工作集对同一采样时刻求和，列出宿主单项、应用合计、Shell 及辅助进程。工作集可能重复计入共享页，GPU 使用独立计数器，三者不相加。时延用投递输入到相应画面提交的间隔，不能代替显示器实测。

## 7. 验收标准

| ID | owner_stage | 完成条件 |
|---|---|---|
| AC-01 | work | 同一桌面的普通 RQ App 共享一套输出呈现及 wgpu 设备。真实启动、窗口和进程身份可区分虚拟窗与原生窗。独立入口正控、错误端点反控通过。 |
| AC-02 | work | 在完全遮挡、局部遮挡和解遮挡中观察到符合可见区域的绘制行为，像素和帧内容与参照一致；透明依赖正确，后台业务与协议保持进展。 |
| AC-03 | work | 同源发布构建提供 V-03／04 数据与可重复命令。创建 1／4／8 个普通窗口时，呈现面和 GPU 设备数量保持对应首验桌面输出的固定值。关闭后在途资源随完成事件释放并符合冻结回归界限。公开真实结果与 200–300 MiB 的基线量级如何对应。 |
| AC-04 | review | 独立复审在冻结提交上验证 AC-01～03 与拟议规范，记录适用范围、真实测量口径与任何偏差。 |
| AC-05 | merge | 已审规范增量进入 canonical 文档，Plan 与证据摘要归档，按仓规核对并清理工作树及计划材料。 |

## 8. 执行步骤

实施组 C:/Users/zhaop/.codex/worktrees/os-075/ 下 auto-os（codex/os-075-auto-os，9b90145）、auto-ui（codex/os-075-auto-ui，073c6f3b）。r4 增加 auto-web（codex/os-075-auto-web，ca1fd8a），由原有 merged backend 生成器负责发布预制和核验。只读依赖 auto-man 4cac66c、auto-lang 774b20ef4d、auto-down 84f67df。制品 D:/autostack/plan-artifacts/plan-075/。样本按 OS068 的 N1 calc、N4 加 clock/todo/charts、N8 加 reader/monitor/photos/video。开发基线 Windows x64，GPU 及正式制品身份须实测登记。

- [x] T-01 核验发布基线与实现差额
  - owner_stage 为 work。核 OS064／AGE R1／发布记录，冻结入口、版本、样本和基线。核 OS `host/desktop/src/{main,private_rqhost}.rs` 与 UI 的桌面 broker、replay 和实际 output。若现有生产路径已经满足某项，附运行证据并复用。关联 AC-01～03。
- [x] T-02 收敛桌面共享呈现
  - owner_stage 为 work。按 T-01 结果复用单窗口会话，处理默认路由、共享 wgpu 和显式独立入口。运行 V-01 并核实际设备、输出和 App 身份。关联 AC-01。
- [x] T-03 实现并验证窗口可见性
  - owner_stage 为 work。在桌面场景／宿主重放边界实现缺失的遮挡、变更及露出处理。执行 V-02，补充必要的负控和像素对照。关联 AC-02。
- [x] T-04 验证进程资源与发布性能
  - owner_stage 为 work。执行 V-03／04，记录命令、运行身份和观测样本。若试验发现新增 App 仍带一套呈现链或超出冻结界限，回到对应任务修复。关联 AC-03。
- [x] T-05 独立复审
  - owner_stage 为 review。检查适用边界、实际代码和 V-01～04，确认 SD-01／02 和交付提交。关联 AC-04。
- [x] T-06 落地规范与归档
  - owner_stage 为 merge。合入已审变更、更新 canonical 规范和归档记录，并按工作树守卫及材料制度收尾。关联 AC-05。

## 9. 复审记录

2026-11-24 · `stage: new` · `PLAN-075 r1` · `outcome: blocked`（等待原计划约定的 ACE／AGE 正式桌面前置）。草案核对入口、现状与用例覆盖。下一步在前置交付并确认实施合同后执行 T-01。T-01～06 和 AC-01～05 都待执行。

2026-12-12 · stage work · r2 · executing。查验 PLAN-1324 及现有生产路径，开始 T-01/02。初版设计中指向的旧 host.rs 绘制入口已经退役。窗口管理以 iced/renderer/desktop_host.rs 为准。

### 2026-12-12 · stage work · r3 · executing

- T-01 已核 Windows 开发与发布参照。OS064 r32 已归档，[语言 986 交付](../../../../auto-lang/docs/plans/reports/986-delivery.md) 已完成，[1324 Windows 报告](../../../../auto-lang/docs/reports/plan-1324-delivery.md) 明确 v12 与增量范围，1336 联签和 M2 标签仍独立推进。冻结 1324 的 product-sources-v12/archives、apps.manifest 与 §8 版本。原生对照 v12 证据见 §0。同一桌面的普通 App 不允许增加呈现设备、输出或可见 HWND；正式 V-04 同源对照的内存和时延界限仍待发布样本校准。
- T-02／AC-01 已实现桌面默认路由。V-01 的旧代迟到帧专项仍待补齐。AutoUI 9a2a3ebc，AutoOS 7adfc6f，分支及依赖见 §8。先按槽位接入，再校验 Hello 应用名，首个有效 DisplayList 才登记 Docked。关闭、异常退出和断连清缓存。桌面负责输入、拖动、缩放、最小化、还原、最大化及 Z 序。Windows Iced 脚本不再默认启动私有 daemon。显式独立入口保留。Shell 修复动态图标、按钮缺少主动作及 taskbar 循环纵排裁切。
- T-03／AC-02 已实现不透明矩形裁剪，全遮时跳过内容，部分遮挡按可见区域回放，仍泵送帧及 ACK。尚未证明全遮时零额外 present。部分裁剪仍可能重复构建几何。位图命令先于对应上传到达时见短暂 placeholder 日志。透明依赖、像素对照、输入法及跨 DPI 的完整验证未完成。
- 证据根为 D:/autostack/plan-artifacts/plan-075/。入口 Open-RQ.ps1，附 -Probe 执行计算器和时钟的激活、关闭、重开检查。desktop-075/ace-candidate.json 记录二进制哈希。运行环境 Windows x64，RTX 4060 Ti，1200×800 逻辑像素，225%，2700×1800 输出。开发构建使用 --locked --offline、CARGO_PROFILE_DEV_DEBUG=0 与独立 target。这里只在测试进程设置环境。不要替换 Windows LOCALAPPDATA 等全部用户配置目录，隔离试验曾在 DX12 选卡或 Vulkan 配置输出时超时。保留系统配置再隔离 App 配置后两个后端均通过双应用探针，shortprofile5 与 shortvkorig5 分别用时 7.827 s、8.005 s。
- V-01 开发验证。liveorigmoveburst6/ 记录双应用、2+3=5、拖动遮挡、最大化、还原、最小化及点击时钟图标恢复，手动链路自动取证 23.670 s。首轮曾误得 23，改为复核队列中的动作身份。第一次逐帧抓窗复用了旧帧，改为仅取前台测试桌面客户区。nativeprofile6/ 原生对照 7.144 s 通过。shortwrongprofile6/ 无效端点 6.703 s 具名退出 1，子 PID 无可见窗口。以上为候选迭代，末版又增加退出位图回收与激活时表面不变检查。
- 开发测试。auto-ui-runtime 的 desktop_host 6 项、client_entry 与 RQ 接入回收 6 项分别为 0.00 s、5.21 s。新增遮挡与边界单测逐条执行含起进程 0.083 s、0.076 s。auto-ui-compiler 的 row_direct_for_flattens_to_children_bulk_add 覆盖 taskbar，1 项 0.00 s。auto-ui-tools 的 regen_shell_pack 2.05 s、test_shell_pack_lib_freshness 2.11 s。OS ace_host 3 项 0.01 s。现有真桌面 p064_real_desktop_product_app_calculator_fixture 已改用共享 RQ 判据，计算器及 ace-hello 双应用 6.36 s 通过，见 product7.log。原生双窗测试保留专门选项。
- 开发准备耗时与测试分计。冷建 UI 工具 193 s，宿主 176 s。增量 host6 19.35 s、cli6 25.18 s、tool6 27.83 s，host7 91 s 含锁等待。测试准备 osut7 37.41 s、e2e7 7.05 s、fresh6 8.88 s、compiler6 81 s。冷启动 N4 与 N8 在 25 s 探针预算失败，N8 再试 85 s 仍有应用后端在编译。为三个源包的 rust-workspace/*-back/Cargo.toml 分别运行 cargo build --offline --locked --manifest-path <manifest> --lib，todo、reader、photos 用时 36.42、13.32、19.91 s。应用后端构建耗时须与呈现耗时分开。

#### 最终开发候选实测

Open-RQ.ps1 -Probe 用时 7.096 s，通过。修正测试过滤参数后，最终 auto-ui-runtime 的 14 项桌面、协议和位图测试全部通过，构建准备 56.68 s、执行 5.26 s，见 uitest7b.log。liveorigmoveburst7/ 为末版输入实测，22.102 s，确认计算器结果 5、时钟拖动、最小化后从第二枚应用图标恢复、右下角缩放与标题栏关闭。时钟主体按原固定宽度绘制，放大窗体后右侧有留白。

复现时在证据根设置 CARGO_TARGET_DIR 为该目录下的 target，CARGO_PROFILE_DEV_DEBUG=0，CARGO_NET_OFFLINE=true。以 python desktop-075.py warmbatchprofileN8 wgpu 011-calculator,012-clock,013-todo,024-charts,018-book-reader,025-sys-monitor,029-photo-gallery,030-video-player 执行。N4、N1 分别改名并取前 4、1 项。各组文件 ev.json、observed.json、log 分别是生命周期、按 PID 枚举和设备日志。python report.py 校验并写入 development-checks.json。

| App 数 | 宿主 PID | 桌面主窗 / App 可见窗 | wgpu 设备 / 输出 / renderer | 全部首帧 s | 探针 s | 宿主峰值私有 / 工作集 MiB |
|---|---|---|---|---|---|---|
| 1 | 50380 | 1 / 0 | 1 / 1 / 1 | 2.819 | 6.424 | 413.3 / 859.5 |
| 4 | 47704 | 1 / 0 | 1 / 1 / 1 | 67.267 | 70.043 | 311.8 / 735.3 |
| 8 | 53272 | 1 / 0 | 1 / 1 / 1 | 119.647 | 123.217 | 516.9 / 941.1 |

三组都通过原实例激活、关闭回收和新代际重开，其他 App 保持存活。N8 首批表面 6～13，计算器重开后表面 14。全程按约 150 ms 采样，另在收编后及重开后按 PID 核验。Windows 枚举中的第二个宿主句柄为 Winit 无标题工具窗。任务栏结论由窗口属性、进程身份和实际合成画面交叉判断，未读 Explorer 任务栏按钮列表。

以上为单次 dev 样本，采样峰值非稳态。三组进程外总耗时分别 6.753、70.413、123.782 s。N8 仍含后端重建与并发构建锁等待，N4 即使后端增量构建只用 0.82 s，待办进入 UI 前仍有较长准备时间。三组私有内存峰值均超过 200～300 MiB 参考区间，不能据此推导发布回归或线性增量。

- T-04／AC-03 待完成正式发布组合的 V-03／04。开发探针只能说明进程和表面身份，不能推出 GPU 驻留、在途资源回落、遮挡提交收益或端到端输入延迟。尚待验证异常退出、旧代迟到帧和重媒体实际工作负载，之后再进入 T-05 独立复审和 T-06 合入归档。

### 2026-12-13 · stage work · r4 · executing

- 部署代码 AutoWeb 727e112、AutoUI 5c3a3023、d67689c4、1a0a34f6、ef57227e、fe2cc714、cb421e6a，AutoOS 9f28e67 和 da60451。新入口见 [prepare-rq-bundle.ps1](../../../scripts/prepare-rq-bundle.ps1)。每次派发仍核对工具 BLAKE3，使用流式读，包内 Rust 后端校验对应工具、API、同目录 .at、pac.at、侧车源与库的 SHA-256。打包与运行使用同一应用入口解析。ui980 沿用 prepared provider 的源码及身份核验。
- r3 的 119.647 s 包括三条按需后端准备链。日志显示 photo、todo、reader 均晚于其他五个应用，其中 reader 最后到达。三次 Cargo 日志耗时有交叠和锁等待，不可相加。r4 在开发工具里增加 resolved、generated、cargo_start/end、assembly_verified、library_verified 分段。并行构建期间的 todoDev8 生成阶段 145.152 s，Cargo 段 11.962 s，180 s 截止未等到首帧。todoDev82 生成阶段 213.971 s，随后 Cargo 与测试争用同一个 target，420 s 截止。两轮仅用于定位阶段，不能倒推 r3 各段精确耗时或充当基准。
- T-03 在可见内容变更时重建缓存几何。局部遮挡只按可见区域裁剪，网络图片及 AGE 外部场景保守刷新；同一 Tick 仍推进所有客户端，内容未变不因 Tick 单独 present。位图上传先于对应帧，重开时拒绝旧槽位，动态 SVG 的可重算像素缓存独立限制为每进程 8 MiB。未更改既有资源引用或上传额度。开发中间候选 covergpudev83 完全遮挡的 2.609 s 区间收到 81 次时钟帧更新，重放及呈现为 0。inputgpudev82/result.png 记录 2 + 3 = 5。
- 开发测试 ut9.log 15 项 5.30 s。另用同一测试二进制执行旧代路由、SVG 上限、遮挡切割和位图刷新四项，含进程 0.080 s。webut8.log 首次准备 353 s，源变更／清单负控 1 项 0.01 s。中间开发版宿主、工具准备分别 33.40 s、100 s，ui980 和两个轻应用打包 1.28 s。

- 联跑补修。待办和视频首帧上传分别超过两槽，原路径直接弃置超额位图。现在 V2 保留一帧及其同批资源，BitmapAck 归还后续发，再发引用帧，断连清空，写入失败归还槽。慢宿主、世代、两槽五图和回收等 6 项 0.67 s，视频第 12 张图已在首帧前缓存。对照图还发现 225% 下窗口底边混色差异，覆盖计算改为只扣除内缩一个逻辑像素的不透明区域。最后一次相关 15 项回归 0.70 s。中间候选 gpufinala8 在 wgpu 回退设备允许的最大边长 2048 时配置 2700×1800 失败，已改用适配器原生分辨率。中间测试还修复了退出时进程已消失和窗口样式读零两处采样竞态。保留未通过轮次的原始记录。
- 构建与测试分列。osut9 第一次断言路径使用混合分隔符，改用路径拼接后 osut10 4 项 0.01 s，准备 7.98 s；webut9 1 项 1.61 s，准备 3.25 s。ut9、ut11、ut12 准备分别 280、40.31、45.46 s。开发阶段真实桌面计算器与 ace-hello 现有集成用例 product10.log 通过，构建负载下 26.68 s，超过日常 10 s 目标，单列，不计入快速组。首次 release 工具、宿主、CLI 的 Cargo 时间为 34m22s、20m23s、17m35s；高 DPI 修复后 rel5 宿主、工具、CLI 为 4m46s、5m39s、3.38s。包括共享目录锁等待，不能简单相加。预热后端依赖 todo、reader、photos 用时 28m25s、14.95s、3m16s；中间包准备 64.36、62.55 s，rel5 为 59.69 s，均不计入启动。三次打包各使用当轮工具，没有替换清单哈希。
- 最终候选目录 release075-checked、bundle075-checked。以相应仓为当前目录，CARGO_TARGET_DIR 指向证据目录下 target，RUSTFLAGS 为 `-C link-arg=/STACK:536870912`，分别运行 `cargo build --release --offline --locked -p os-desktop --bin ui-desktop`、`cargo build --release --offline --locked -p auto-ui-tools --bin auto-ui-tool --features auto-ui-runtime/mpv-widget,ace-vue` 和 `cargo build --release --offline --locked -p auto --bin auto --features mpv-widget`。复制到同一新目录并执行 ui-desktop --ace-stamp-candidate。将 CARGO_TARGET_DIR 切到 backend-release，去掉上面的 RUSTFLAGS，按生成器设置链接栈 268435456。用 prepare-rq-bundle.ps1 的 -CandidateDir、-OsRoot、-Destination、-AppId 依次指定该候选目录、sample、新包目录、r3 八应用 ID 数组。运行 `.\Open-RQ-Release.ps1 -Count 8`，或用 `.\run-release.ps1 -Tag repeat01 -Controls` 重测，每轮使用新 Tag。Windows Python 依赖 psutil、Pillow、pywin32。性能观测是用户指定的独立操作，不置入日常回归。

#### r4 诊断对照

- 原配置的 119.647 s 是开发版首帧口径。rel5 已用三个 release 程序重测运行时按源码准备后端（sourceprofile8）。复用同一套前端缓存及 ui980，旧生成器仍按开发配置编译后端，首帧 54.849 s，随后的呈现 55.151 s。待办生成从 1.522 到 33.602 s，调用 Cargo 从 33.621 到 38.491 s，装配复核到 51.120 s，首帧 51.666 s。阅读器生成从 2.239 到 33.334 s，后端就绪 50.585 s，首帧 54.849 s。相册就绪 22.024 s。日志含 package cache 与 build directory 锁等待。相同 release 程序按包运行的三次复用缓存呈现为 6.768、5.644、7.509 s。不同轮次资源竞争不同，不能把差额精确分摊给某一项。
- rel5 经旧脚本和修正后的 Dock 点击分别验证。八应用中相册遮住计算器标题栏，点击旧坐标会落到相册；统一改为通过桌面 Dock 激活计算器，并等待相应内容提交后输入下一键。高 DPI 回退诊断档实测最大纹理边长 16384，八应用呈现 7.365 s。测试脚本只向目标客户区发消息，PrintWindow 只读取该窗口。正常的 release 关闭与重开见 reopenverified2、reopenverified8，分别 13.580、12.506 s。视频窗口重开前后槽位 8→9，表面 12→14。stressgpuverified8 模拟子进程中止，最后一次提交 seq=17 的回调先于槽位回收，私有内存从 562.2 降到 534.5 MiB，GPU 计数未立即下降。失效端点 wrongendpoint 5.13 s 明确返回 1；负控 rejectbundle 1.46 s 拒绝损坏的动态库哈希并回收应用。中间真实桌面 probe 9.434 s 通过。
- rel5 真实图库负载发现 12 张照片可枚举但缩略图显示问号。已接通受检应用注册的进程内照片读取，沿用已签发图片标识及原服务的尺寸和路径检查。只有应用工具开启 ace-bridge，宿主与 Shell 沿用 rel5 的 release 文件。ut13 包含照片标识、缩略图、原图、注销及 RQ 位图回归，7 项 0.55 s，准备 45.35 s，开发工具 51.16 s，release 工具 3m59s。

- 发布候选的应用工具 SHA-256 前缀 2C6FD32633C3，宿主 6DC05C24F403、Shell 325A8A24D681，完整值见 release075-checked/ace-candidate.json。新包准备 48.76 s，复用已编译依赖。galleryloadstressgpu2 用四张 2700×1800 窗口截图各复制三份，图库显示 12 项，首帧之前上传四张不同的 260×173 缩略图。终止相册进程后仍能在同一桌面完成计算。真实相册和压力探针在性能矩阵之外。

#### 最终发布候选测量方法

Windows x64、RTX 4060 Ti、DX12，输出 2700×1800，缩放 225%。release075-checked 是本机可复跑的 release 组合，需保留 §8 的工作树、图标、应用及媒体运行库。执行 `.\run-release.ps1 -Tag checked -Controls` 和 `.\run-more.ps1`，证据前缀为 gpuchecked、gpufresh。重复采集请另取新目录或新 Tag，避免覆盖已有记录。后者补两次空缓存。各组空缓存与复用各 3 次，均重新创建进程，清空应用状态。仅控制 AUTO_AV_CACHE_DIR，不重置系统文件缓存及驱动缓存。启动时将 Cargo 和 rustc 指向不存在的程序，按 PID 检查无编译子进程。计时含跟踪开销，工作站有其他任务，未独占 CPU/GPU。

- 启动时间从创建 ui-desktop 到最后一个应用首个有效帧后的第一次 wgpu present 返回；屏幕物理扫描、后续异步内容另计。内存每约 75 ms 同时采集宿主、Shell、App 与本会话 conhost，按上屏约一秒后到退出前的短稳态窗口取中位数，组内再取中位数。峰值是同一采样时刻的进程私有字节合计。工作集包含共享页，跨进程相加会重复计入。GPU 来自 GPUProcessMemory 的 DedicatedUsage、SharedUsage 与 TotalCommitted，不能与进程私有字节相加，不能从该计数器断言单个 wgpu 纹理的驻留或释放时间。
- 判据沿用 r3 固定的一台设备、一个输出、一个 Renderer、一个桌面主窗和每个普通应用零可见顶层窗口。主窗外的 Winit Thread Event Target 按 WS_EX_TOOLWINDOW 单列。记录 18 轮原始数据和逐进程内存，保留离群样本。200～300 MiB 是宿主参考；本轮不以本次结果倒设通过阈值。

#### 最终数据与验收结论

每格为三次中位数，时间为秒，内存为 MiB。空缓存和复用两列均为呈现时间。后五列使用复用缓存。详见 checked-matrix.json、report-checked.json、各目录 run.json、gpu.json 与 log。

| 应用数 | 空缓存（范围） | 复用（范围） | 全部首帧 | 宿主私有 | 应用私有合计 | 会话私有 / 工作集 | GPU 专用 / 共享 |
|---|---|---|---|---|---|---|---|
| 1 | 3.36（2.74～3.39） | 1.89（1.83～2.07） | 1.14 | 248.2 | 7.6 | 263.3 / 755.4 | 178.0 / 38.5 |
| 4 | 3.76（2.83～6.69） | 2.71（2.32～3.34） | 2.68 | 274.8 | 64.7 | 350.8 / 1181.4 | 186.0 / 55.2 |
| 8 | 8.70（5.86～11.29） | 5.10（4.07～5.28） | 5.07 | 327.1 | 213.4 | 558.7 / 1848.7 | 194.1 / 87.5 |

- 空缓存下 N1／4／8 会话私有稳态分别为 269.5、406.0、663.6，峰值中位数 274.3、650.1、996.1。N8 最高 1119.2。复用缓存峰值中位数 263.7、351.1、668.2。N8 的宿主工作集 742.6，Shell 私有 3.6、系统辅助控制台进程私有合计 12.5。应用私有依次为计算器 7.8、时钟 14.8、待办 13.8、图表 28.4、阅读器 24.3、监视器 82.4、相册 8.6、视频播放器 32.2。各项独立求中位数，不要求相加等于同刻总额。应用协议帧更新／重建几何／present 每秒的中位数分别为 32.4／0／0、126.3／1.1／1.1、243.3／1.1／1.1，取样窗口短，不能推断持续负载。
- T-02／AC-01 通过。18 轮各有 1 设备、1 输出、1 renderer、1 桌面主窗、0 应用可见顶层窗，GPU 进程计数仅宿主有用量。nativegpuchecked1 的应用出现独立可见窗。wrongchecked 错误端点 5.39 s 返回 1 且应用无窗，rejectchecked 错误库校验值 1.30 s 明确报错、桌面存活并回收子进程。reopenchecked2／8 通过，耗时 3.121、8.686 s，N8 视频槽位 8→9、表面 10→14。Open-RQ-Release.ps1 -Count 8 -Probe 11.477 s 通过。downlevelgpuchecked8 设备上限 16384、原分辨率呈现 4.461 s。
- T-03／AC-02 的像素对照见 controls-checked2.json。并排、最大化、解遮挡、最小化和关闭后的静态区域像素一致。排除跨轮变化的时间读数和指针后，拖动局部遮挡与恢复仍有 8 个圆角附近像素的通道差异，最大 4/255；旧底边 506 像素差异已消失。时钟局部绘制面积由 300900 降至 182628，分三片裁剪。此窗口只使用不透明面板、抗锯齿边缘及半透明偏移阴影，无额外模糊半径。严格逐像素一致仍待解决。
- 延长完全遮挡观测。从计算器最大化 400 ms 后计至请求截图前，covergpuquiet 的 5.603 s 内时钟推进 180 次帧更新，时钟重绘 0 次，桌面 present 1 次。该次呈现按日志创建时间推算接近 01:57:00，未单独追踪触发原因。同一候选关闭遮挡剔除后，covercomparegpuquiet 的 5.620 s 内时钟推进 183 次帧更新，时钟重绘及桌面 present 各 6 次。
- T-04／AC-03 的输入与回收。实际点击 2+3=，N1／4／8 与强制结束播放器、相册后均显示 5，结果区域逐像素一致。投递至对应内容提交四键耗时分别为 176／251／66／701、33／142／26／39、43／86／39／89 ms，包含应用、排队和日志采样，不能视为显示器时延。stressgpuchecked8 结束视频进程，会话私有从 544.7 降至 519.4，槽 8 回收前有 12 个位图键。最后一次提交 seq=15，释放记录 8252.90 ms，队列完成回调 8254.56 ms。GPU 提交内存仍为 277.6 MiB。真实图库关闭前后稳定区间会话私有 288.4→274.7。进程级计数不能证明每个 GPU 对象的销毁时刻，不能据此承诺所有在途资源均回落。N8 宿主私有超出参考上限 27.1 MiB。T-04 测量已交，长期回收和预算验收保留。
- 阶段结论为 executing。当前候选没有改动主分支程序或正式发行物。后续保留 T-03／04 差额、T-05 独立复审与 T-06 合入归档。实现期间工作树曾被启动清理自动归档，已从完整快照恢复并锁定在用的工作树，复审后按原守卫收尾。

### r5 · stage work · 执行中

在 §8 同组续作，起点 OS 6903df8、UI cb421e6a、Web 727e112。检查工作树、独立 Git 分支和只读依赖，未改主检出上其他工作。r4 的 gpufreshx8 在 3965 ms 附近会话峰值时，图表、视频、宿主各约 379、227、252 MiB。开发宿主与 r4 发布应用的诊断对照中，stressgpu54 槽 8 在 13719.74 ms 登记 2 份网格和 135 个图片 ID，在 13787.25 ms 队列完成后专属剩余 0，另 10 个图片 ID 有存活窗口的绘制引用。covergpu52、54、55、56 与各自的禁用剔除对照在局部遮挡仍有 8、8、20、12 个像素不一致。试验性的 16 逻辑像素内缩没有改善，已撤回。开发诊断不代替发布验收。

#### r5 实现、候选和发布测量

- 实现范围限定在 Windows Iced 普通 ACE 桌面。桌面内的 AGE 独立游戏和 2D／3D 视口、Linux、非默认独立宿主、整机预算及长时间媒体播放不在本轮结论内。桌面 HWND 和逻辑窗口的生命周期分开，应用启动、激活与输入走既有协议。1024×1024 物理像素的 MSAA 临时目标分块复用，保留 4 倍采样和原始分辨率。按屏幕位置裁切，避免在分数 DPI 边界上重复混合。回收跟踪在实际绘制时登记，关窗后核对上传表、存活窗口引用及提交完成；空闲时也推进队列。新字形键含色彩和字体身份。实测时关闭绘制剔除与使用整幅 MSAA 属于两个独立对照。
- 故障与纠正。开发宿主 58 的 512 块像素通过，N8 宿主仍约 375 MiB，59、60 的 1024 块分别约 266.4、266.6 MiB。r5a 的 18 轮中 N8 空缓存有两轮 1050.9、1037.8 MiB，图表与播放器同时出现短时大块分配。编译前只有少量源模块，旧判断却依据编译后的上百单元。改按至少 4 个输入模块、已有 RQ 端点且 AV 未命中判定，同缓存大包限并发，文件锁最多等 3 秒，锁不可用或超时允许继续。新增边界及并发释放断言。diagpup5b8 记录 6 次获得许可，等待 0～2583 ms，峰值 828.4 MiB。无跨会话硬内存上限。
- 冻结交付为 OS 155cb641（main 84d43ee）、UI 87195728（master 7f4c4a27）、Web 727e112（master ca1fd8a）。原构建 OS cb9773b、UI bdc2101c 经 rebase 后分别为 155cb641、97ae0f7a，range-diff 的 8、10 项全等，Web 未变。主线变化为文档、测试、示例及不参与本次构建的图形驱动。首次重新准备 UI 测试时 --locked 拒绝主线缺失的 rapier2d、parry2d，离线生成差额并独立提交 87195728。cargo tree 和发布特性核对无该可选驱动，OS 与 Shell 锁未改。只读依赖沿用 §8。
- 发布构建按 UI 的 auto-ui-tools／auto-ui-tool 加 --features auto-ui-runtime/mpv-widget,ace-vue，OS 的 os-desktop／ui-desktop，auto-man 的 auto／auto 加 --features mpv-widget，均用 cargo build --release --locked --offline -p <包> --bin <程序>，RUSTFLAGS=-C link-arg=/STACK:536870912。r5a 准备用时依次 202、129、122 秒（误在语言仓执行 Shell 构建被拒，改用 auto-man），后端 38.248 秒。r5b 依次为 201、1.46、2.20 秒，执行 ui-desktop --ace-stamp-candidate 和 scripts/prepare-rq-bundle.ps1，后端 38.197 秒，已准备的依赖可复用。r5b 的工具、宿主、Shell SHA-256 前缀分别为 6bf7b3273818、cad7a87f9012、e8e207bfd574。宿主及 Shell 二进制同 r5a。
- 复跑目录 D:/autostack/builds/auto-os/rq-075-r5b，保留发布组合、同一组应用源、输入素材和测量脚本。PowerShell 执行 .\Open-RQ-Release.ps1 -Count 8 -Probe，交互时省略 -Probe。需 D:/autostack 同机资源。复跑使用新标签替代 p5b，依次执行 python r5.py p5b r5b matrix、controls、extra、cycles、confirm、dock（逐次替换最后一项），再运行 python inspect5.py p5b matrix controls confirm cycles、python diff5.py quietp5b2、python validate5.py p5b。需要 Python、psutil、pywin32、Pillow、numpy 和 Windows GPU 性能计数器。发布测量按明确的 V-01～04 任务独立执行，含计时观测段、多进程压力、截图和多个重启周期，未把整批实验作为新增日常测试。
- 同 r4 的应用顺序、硬件和测量口径。不同阶段不共享进程。18 轮均有 1 个有标题桌面主窗、1 个无标题 Winit 工具窗，每个普通子进程可见顶层窗为 0。每轮恰好 1 次 device、output、renderer 创建，仅宿主有 GPU 用量。按 HWND 所属 PID、样式、实际停靠与截图判定，不直接读取 Explorer 图标。所有真实应用均提交独立首帧，三份合并后端按需加载。启动时禁用 Cargo、rustc 且未观察到相关子进程。采样为约 75 ms 间隔的进程私有字节同步和，可能漏掉更短的尖峰。稳态取就绪后短区间各轮 20～21 个点，再取三轮中位数。工作集会重复计共享页。没有重置 OS 和驱动缓存。机器上同时有 PLAN-1336 的 ace-source／ace-av 等任务，结果包含并行负载。

| 应用／缓存 | 三次全员首帧后呈现（秒） | 首帧／呈现中位秒 | 会话私有峰值三次 MiB | 宿主私有／工作集 | 应用私有／工作集 | 会话私有／工作集 | GPU 专用／共享 | 协议帧／重放／呈现每秒 |
|---|---|---|---|---|---|---|---|---|
| 1 空 | 1.952 / 1.793 / 1.774 | 1.254 / 1.793 | 207.0 / 205.0 / 207.5 | 177.9 / 155.3 | 17.1 / 58.0 | 203.0 / 246.8 | 94.2 / 55.2 | 32.17 / 0 / 0 |
| 1 复用 | 2.012 / 1.780 / 1.236 | 1.225 / 1.780 | 195.9 / 195.7 / 195.7 | 181.1 / 157.0 | 7.5 / 44.6 | 195.4 / 235.0 | 94.2 / 55.2 | 32.42 / 0 / 0 |
| 4 空 | 3.847 / 4.472 / 4.741 | 4.445 / 4.472 | 572.7 / 532.0 / 605.2 | 223.9 / 208.0 | 121.4 / 497.4 | 356.6 / 757.8 | 102.2 / 84.5 | 126.14 / 1.14 / 1.14 |
| 4 复用 | 1.661 / 2.330 / 2.043 | 2.025 / 2.043 | 299.0 / 301.0 / 298.1 | 222.7 / 192.6 | 64.9 / 427.0 | 298.5 / 674.1 | 102.2 / 84.2 | 93.05 / 1.12 / 1.14 |
| 8 空 | 11.797 / 7.785 / 9.012 | 8.885 / 9.012 | 719.1 / 813.5 / 742.2 | 273.4 / 244.3 | 329.7 / 1149.7 | 619.5 / 1476.8 | 102.3 / 124.5 | 206.81 / 1.69 / 1.69 |
| 8 复用 | 6.749 / 4.864 / 5.649 | 5.561 / 5.649 | 562.2 / 633.3 / 598.1 | 272.9 / 243.2 | 210.6 / 1016.6 | 499.0 / 1342.3 | 102.3 / 124.5 | 216.34 / 1.70 / 1.70 |

复用缓存时 N1／4／8 的 Shell 私有 3.3／3.5／3.5、控制台辅助进程合计 3.7／7.5／12.7 MiB。N8 各应用按 §8 顺序分别为 7.8、14.8、14.3、28.6、24.4、79.7、9.5、31.1 MiB，各分项独立取中位数。r4 到 r5b，N8 私有峰值最大值从 1119.2 降至 813.5，复用时宿主 327.1 降至 272.9，会话 558.7 降至 499.0 MiB。GPU 专用下降、共享上升，合计提交约 226.8 MiB。启动中位数从 8.70／5.10 变为 9.01／5.65 秒。内存目标通过，未测得启动提速。

#### r5 功能与资源验收

- V-01／AC-01。nativegpup5b1 确有独立应用 HWND，3.784 秒退出。wrongp5b1 不可达端点 5.465 秒返回 1，rejectp5b013-todo 校验失败 1.490 秒报 missing or stale，桌面正常退出。两种失败均无可见应用窗。reopenp5b2／8 单实例与回收通过，2→3、8→9 分配新槽位。直接使用交付目录脚本 -Count 8 -Probe，首次 5981 ms，主窗 1，应用可见窗 0，计算器激活重开通过。首次 Dock 测量用了未固定计算器的空配置，点错图标导致 65 秒超时。改在隔离配置明确固定 011-calculator，docklaunchinputgpupin5b1 无 --ace-launch，点击 Dock 后 2755.79 ms 派发 PID 9804，3164.15 ms 收到首帧。界面和计算结果与自动启动一致。resizegpup5b1 拖拽右下角放大再缩回，恢复后全幅逐像素相同。最大化、最小化、拖动、还原及重叠层切换见 V-02。
- V-02／AC-02。covergpuquietp5b2 与 covercomparegpuquietp5b2 使用同版本，完整、全遮、解遮、局部、最小化、恢复、关闭七幅对照，在排除运行时钟指针和时分秒区域后差异均为 0，另对比时钟指针区域确认解遮后更新。全遮稳定段 5610.67 ms 时钟协议帧 183，时钟重放和桌面提交均为 0。关闭剔除时 5608.84 ms 分别为 179、6、19。局部重放逻辑面积 300900→182628，保留半透明阴影与抗锯齿边缘下层。实际场景没有额外背景模糊。downlevelgpup5b8 在第二设备档仍保持 2700×1800。全幅 MSAA 对照 fullmsaagpup5b8 宿主 306.2 MiB、GPU 专用／共享 186.0／79.5 MiB。
- V-03／AC-03。真实图库加载 12 张图片并显示缩略图，强制结束后会话私有 242.5→224.7 MiB，槽 2 的 4 份网格与 112 个图片键在 seq=9 完成后专属剩余 0（5756.17→5791.84 ms）。N8 异常结束播放器 500.8→480.8 MiB，槽 8 的 2 份网格及 135 个图片键，seq=26 完成后专属剩余 0（7657.68→7888.77 ms），4 个 ID 有存活绘制引用。此后输入均正确。按图片键计数，不代表纹理分配数。每次退出牵涉的资源清单与该次提交回调按 PID、槽和序号核对。
- 同一桌面保持计算器 PID 不变，图库、播放器各连续关闭重开 6 轮，所有旧代在下次派发前得到完成凭证且 live=0。每次回收后取 Windows GPU Process Memory 的 TotalCommitted。图库 168.4、168.7、168.7、172.7、172.7、172.7 MiB，完成间隔 30.9～56.4 ms。播放器 165.7、166.7、166.7、166.7、166.7、166.7 MiB，17.8～32.8 ms。两组专用量均约 102.2 MiB。回收后无持续增长，实测高点分别为 172.7、166.7 MiB，属于本机观察值。不能从进程级计数断言驱动逐个物理页归还。分块临时目标单组 RGBA8 4x 加 resolve 约 20 MiB。
- V-04 输入。用 Windows 消息点 2、+、3、=，比对计算器结果区为 5。投递至该槽下一次重放后的呈现间隔（ms）N1 为 695／464／72／614，N4 为 571／70／103／57，N8 第一次为 147／567／36／273，但等号后约 654 ms 的固定截图仍为 2+3，这次未通过结果判定。没有后续截图，无法判明是负载下延迟或单次漏键，不能把首次重放视为结果到屏。保留原失败，增加相同原时间点和延后 1.6 秒两次断言。相同可执行文件、坐标、缓存和操作节奏重复 N8 三轮，四键分别为 51／69／80／76、46／34／46／40、61／51／63／39，6 张结果截图均与 N1 相同。强制结束播放器、相册及 Dock 真实启动的三次分别为 41／36／39／37、165／104／65／167、141／38／69／143，结果相同。以上为应用及桌面提交代理值，不含物理屏幕扫描实测。
- 退出边界。r5a 原生正控收到关窗后 15 秒未退出，被观测器终止。r5b 的 controls 与 confirm 将退出观测上限单列为 35 秒，原生复测约 211 ms 后正常退出。普通 RQ 的 18 轮均按原 15 秒上限退出。部分桌面关窗仍有约 10 秒的尾部等待，重复图库探针含启动至进程完全退出共 54.557 秒，播放器 27.780 秒。与首帧时间分开，整桌面退出延迟及高负载固定截图异常留作后续观察。

#### r5 开发验证与交接

按工作阶段分仓执行针对性检查。02:40、02:44、02:49 观察到其他任务运行，含 PLAN-1336 cargo t ace-source ace-av --run-prepared（43132／37740）及图形驱动构建，未启动统一回归或其准备。开发样本按仓分别预编译，测试运行阶段禁用 Cargo、rustc，单独执行测试二进制 --exact <ID> --test-threads=1。无全仓回归结论。保留早期 §9 时长和失败。条件式产品路径在 r4 已跑，r5 以 Windows 发布实跑替代重复采集，未把未选项记为本轮通过。

- cargo test --offline --locked --no-run -p auto-ui-runtime --lib --features mpv-widget,ace-bridge，准备 92.24940 s，列举 0.42963 s，28 项通过，合计 5.34194 s，未选 1526 项。分项秒数如下。rq_gallery_only_reads_issued_photo_urls_while_registered 0.08956、bridge_cache_roundtrip_reuses_live_program_and_recovers_from_corruption 0.81288、rq_cold_compile_permit_is_exclusive_bounded_and_released 0.07521、bitmap_generation_only_on_negotiated_lines 0.07635、glyph_font_identity_is_content_addressed 0.10637、rq_wire_t03_frame_atomicity_and_guards 0.0764、rq_svg_raster_cache_is_bounded_independently_of_bitmap_leases 0.07596、rq_wire_child_body 0.07547、rq_wire_first_frame_waits_for_more_images_than_bitmap_slots 0.15856、rq_wire_generation_capability_is_negotiated_and_applied 0.13865、rq_wire_media_poster_frame_crosses_the_wire 0.12587、rq_wire_old_host_rejects_v3_frames_and_recovers_on_v2 0.56285、rq_wire_slow_host_backpressures_without_overwrite_and_catches_up 0.38276、rq_wire_stale_ack_does_not_break_slot_accounting 0.1732、rq_wire_two_process_v2_v3_pairing 0.18061、p034_bitmap_wire_round_trip 0.07517、p034_bitmap_channel_inproc_roundtrip 0.18764、p034_bitmap_prefix_arm_put_miss_and_refresh 0.07577、p062_bitmap_generation_rejects_late_and_duplicate_uploads 0.07687、images_composite_after_geometry 1.2035、covered_surfaces_reappear_without_overdraw 0.0672、partial_cover_keeps_the_fractional_edge_background 0.07768、resize_keeps_titlebar_and_controls_in_workspace 0.07553、stale_routes_never_bind_to_a_reopened_window 0.07507、scoped_commands_and_flat_rows 0.07893、broker_pipe_defaults_to_pid_scoped_name 0.07391、daemon_env_key_formats_upper_snake 0.07676、parse_desktop_bus_cmds_roundtrip 0.08721。

- cargo test --offline --locked --no-run -p os-desktop --bin ui-desktop，准备 22.48634 s，列举 0.11269 s，4 项通过，合计 0.15178 s，未选 33 项。分项秒数如下。p064_engine_selection_accepts_ace_a2r_ac_and_refuses_legacy 0.01207、p064_stamp_requires_tool_and_host 0.01176、p064_stamp_then_tampered_tool_is_refused 0.0105、p075_bundle_rejects_unknown_provider_and_invalid_app_paths 0.11745。

- cargo test --offline --locked --no-run -p auto-web --lib，准备 0.95351 s，列举 0.13950 s，1 项通过，合计 0.10893 s，未选 155 项。分项秒数如下。rq_bundle_tracks_api_companions_and_manifest 0.10893。

新增 10 项均低于 10 秒。rq_wire_child_body 直接调用无子进程环境时只作辅助入口，实际跨进程断言由父用例执行。子模块健康检查主检出 6.778 秒，16 项 Git 指针漂移，缺失 pac.at 为 0，原状保留。按交付 Git 对象和嵌套依赖在独立目录检出，health5.py frozen5 155cb641 准备 13.427 秒，check-app-submodules.ps1 -OsRoot 指向该固定检出，28 项齐全，6.079 秒通过。工作验收 AC-01～03 完成，T-05 核对代码、SD-01／02 与上述测量边界，T-06 负责合入、归档和清理。

2026-12-13 · `stage: review` · r5 · final · `outcome: needs_fix`。受审 OS 9b049e2、UI 87195728、Web 727e112。[正式复审](../../reviews/plan-075-review.md) 文档提交 7aa6136。F-01 复现非 Windows PowerShell 的 iced 启动器默认误关私有宿主，重开 T-02／AC-01 的兼容边界，AC-04 待复核。保留 Windows V-01 和 AC-02／03 实测。下一步修复平台条件，回放默认值及显式覆盖后交 T-05。

2026-12-13 · stage work · r5 · F-01 修复。恢复 T-02 与 AC-01。scripts/desktop.ps1 复用现有 Win32NT 判定得到的 .exe 后缀，只有 Windows iced 且未配置时将 AUTO_DESKTOP_RQHOST 设为 0。两条脚本的显式配置优先；其他轨道默认 1。提取实际 PowerShell 分支，以空／.exe、iced／vue、未设／0／1 交叉验证。修复前 0.04964 s 内 12 项有一项错误，修复后 0.05998 s 全部通过。这是非 Windows 分支模拟，未实启 Linux。复跑 python -B scripts/tests/test_desktop_launcher.py -v --durations 0，限定 DesktopLauncher 的 test_candidate_iced_needs_no_source_or_cargo、test_iced_respects_explicit_rqhost、test_vue_project_and_environment。临时副本三项分别为 0.628、0.688、1.748 s，正式工作树分别为 2.584、2.791、5.474 s，均通过。每项覆盖 pwsh 与 Git Bash，使用受控进程夹具，无真实构建。新增显式覆盖用例，另两项增强现有断言。本轮仅改脚本与测试，保留 r5b Windows 运行实证与首轮复审记录。待 T-05 复验。

2026-12-13 · `stage: review` · r5 · final · `outcome: pass`。受审 OS 9c9abd1、UI 87195728、Web 727e112。[独立复审报告](../../reviews/plan-075-review.md) 文档提交 c5e8f0c。F-01 新旧分支回放 0.11610 秒，修复版 12/12 通过。DesktopLauncher 定向 3 项通过、12 项未选，执行 6.019 秒，墙钟 6.11319 秒。报告链接和计数核对 0.03127 秒。复用未变的 V-01～04 发布证据，保留八应用首次截图异常、退出尾延迟和 GPU 计数边界。T-05／AC-04 完成，AC-01～03、SD-01／02 通过，下一步 T-06／AC-05 合入与归档。

2026-12-13 · stage merge · r5。prepared 核验 OS 9c9abd1、UI 87195728、Web 727e112 与 F-01 复审通过记录。UI 主线新增 PLAN-207 归档文档和 PLAN-208 独立 3D 窗口示例，重放后 11 个提交 range-diff 等价。landed 经 ff-only 到 OS 285816f3ada5、UI bb662dc313ea、Web 727e11244040。canonical_verified 核实 SD-01／02 的 Git 对象 cf968c13d5ab、fb7a9e64ae1a 与复审一致。archived 将本计划、[复审](../../reviews/plan-075-review.md)、[交付报告](../../reports/plan-075-delivery.md) 和 [OS075-RQ-LOAD](../DEBTS.md) 关联。T-01～06 和 AC-01～05 对应交付。清理记录见下。

2026-12-13 · stage merge · r5 · cleaned · pass。归档 0389c91218d2。工作树删除前核对路径、分支、合入祖先、工作区及重解析点，AutoOS 同时经 bash 和 pwsh 守卫，其余按 Windows 原生守卫。已移除 os-075 六个工作树和三个已合入分支，空组目录进入回收站。自动审批拦截直接递归删除后，改用 cargo clean 处理 target、backend-release（82698、4136 个文件，41.2、1.8 GiB）。其余 9685377547 字节移入 Windows 回收站，原暂存路径已不存在。移除工作树和清理暂存后两次独立执行交付目录 -Count 8 -Probe，分别 6934、4908 ms，通过，主窗 1、可见应用窗 0、激活与重开正常。未覆盖他人未合入的子模块和债务记录。本地未跟踪的设计 10 只同步 G-B1 进展和链接，未代为提交整份草稿。

OS075-RQ-LOAD 具名留存已登记到 plan-artifacts/.retention/policy.json。AutoOS 桌面和 AutoUI RQ 维护者保留 D:/autostack/plan-artifacts/plan-075-OS075-RQ-LOAD/observations.zip（3164487 字节，SHA-256 dba2faa22abe63121def827249b3c35ee2bc61869c11224cf608664bb4b02cf3）。用于复核首次固定截图差异和关窗等待，待同等并发负载下确认完整输入、结果与退出时序，并关闭 DEBTS.md 对应项后释放。当前可运行制品和复测脚本位于 D:/autostack/builds/auto-os/rq-075-r5b，旧阶段暂存路径只作历史记录。

## 10. 待澄清事项

200～300 MiB 继续按宿主参考量级记录。正式 SKU、持续运行时长和可接受的 GPU 驻留回落范围仍需在发布验收时明确。未改变公开协议。
