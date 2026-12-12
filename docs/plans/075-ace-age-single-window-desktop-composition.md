---
plan_id: PLAN-075
status: executing
feature_name: ACE／AGE 桌面单窗口共享合成
author: [Codex]
created_at: 2026-11-24
updated_at: 2026-12-12
plan_revision: 2
depends_on: [PLAN-064]
current_step: 0
total_steps: 6
supersedes_spec_components: [docs/specs/shell/rqhost-assembly-and-fidelity.md, docs/specs/shell/desktop-app-launch.md]
new_spec_components: []
touched_goals: []
---

# PLAN-075 · ACE／AGE 桌面单窗口共享合成

## 0. 变更摘要

2026-11-24 将单窗口虚拟桌面的共享 GPU 合成和窗口遮挡纳入 ACE／AGE UI 交付后的计划。首验环境选 Windows，便于和既有独立 RQHost、虚拟桌面证据对照。开工前复查新生产路径已经实现的部分，有等价实证就复用；实施聚焦尚存差额。

### 2026-12-12 r2 实施依据

用户授权检查并启动实施。OS064 已结项，Windows PLAN-1324 v12 的 ACE 宿主和真实应用是当前开发基线。保留 AGE 正式发布、共享 wgpu 及资源验收要求，未验证的组合不得据此宣称通过。下文 11 月资料仅作历史对照。独立 RQHost 保持多原生窗能力。

当前桌面经 DesktopHostState::launch_or_activate 启动 auto-ui-tool，子进程开 Iced 顶层窗口。宿主只通过 SetWindowPos 定位。v12 计算器与扫雷分别为 HWND 33948980 和 30344482。旧 isolated_processes_windows_slots 仅用于显式原生对照。Shell 已有 broker 回放，应用还没有。更新宿主和子进程，使用既有 desktop adopt、无窗 HeadlessFrameSource 与 DisplayList 回放，不改变公开协议。保留同一正式启动入口、应用数据管道、单实例语义和独立原生对照。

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

AutoOS 拥有桌面会话、窗口策略和输出装配。AutoUI 拥有 RQ 协议、提交验证和重放。共享设备与队列在桌面输出宿主保持单一所有权。每个 App 有自己的状态、资源与表面身份；特效临时目标、视频或嵌入缓冲由实际功能需要授权。Aunix 原生 Wayland 多输出、KMS 平面分配与低功耗设备后端沿 [设计 06](../design/06-low-power-devices-and-kernel-roadmap.md) 推进。

## 3. 技术栈

沿用 ACE／AGE 交付后的正式应用入口、资源与渲染后端。首验用实际发布制品的 wgpu 路径，复用桌面启动器、RQ broker 和隔离验收脚本。从代码和运行时身份检查当前后端，再决定选择器、调度与可见性优化从哪个接缝实施。

## 4. 需求分析与背景调查

- 当前 OS 仓主线 `cdb4883`。[桌面启动 Spec](../specs/shell/desktop-app-launch.md) 与 [RQHost 装配 Spec](../specs/shell/rqhost-assembly-and-fidelity.md) 区分桌面内 broker 与独立 RQHost。当前 [桌面入口](../../host/desktop/src/main.rs) 只有在配置启用时才孵化 [私有 RQHost](../../host/desktop/src/private_rqhost.rs)。仅凭同名进程在场，无法判断普通桌面窗口走哪条链。
- 当前 UI 仓主线 `d2f6069c`。[公开入口与宿主服务 Spec](../../../auto-ui/docs/specs/runtime/rq-execution-input-and-host-services.md) 给出独立 `rq` 与桌面 `desktop` 的路由。现有 [虚拟桌面视图](../../../auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/host.rs#L6799) 已跳过隐藏、最小化和其他工作区窗口，普通窗口之间的遮挡、局部重绘以及 AGE 换轨后的具体呈现身份待 T-01 核验。
- 语言仓调查时为 `e9951b370`。[OS034 内存样本](../../../auto-lang/docs/plans/reports/assets/034/memory-matrix.txt) 测的是共享 daemon 下 1／2／5 个原生窗的 Windows `PrivateUsage`。它说明原生窗存在每窗增量，可作对照，正式基线用当前发布产物重测。
- 依赖是 [OS064](064-ace-desktop-and-app-migration-batches.md) 的桌面／产品迁移交付，以及 [ACE／AGE R1](../../../auto-lang/docs/design/strategy/age-m2-three-route-strategy.md) 的 **OS 正式 UI 组合**及 [语言 986](../../../auto-lang/docs/plans/986-ace-m2-release.md) 的相应发布或等价正式落地记录。A 期样板、单应用通过或候选构建只是准备证据。本计划是这些交付的下游，开工时固定实际版本与证据。
- 用户授权登记后继 Plan，并要求在 ACE／AGE UI 路线交付后实施。本轮是起草。AutoOS 主责，T-01 先核现有组合。若差额涉及通用 RQ 重放或资源所有权，再确定 AutoUI 同组参与范围；若需要改动已发布协议或应用语义，先按设计复议。

## 5. 详细设计

**启动和所有权。** 普通桌面启动走桌面自身 broker，应用接收其本次会话的端点并落为虚拟窗口。就绪、失败、重连及关闭沿当前协议的已交语义处理。记录应用 PID、会话、逻辑表面、原生输出、设备及呈现身份。从默认入口检查普通应用没有为自身呈现而增建原生窗口或 renderer，也没有为这条路径额外孵化私有 standalone daemon。保留显式独立窗正控，防止用裁掉独立能力来满足测量。

**遮挡和更新。** 从上层不透明区域得出窗口的可见区域。完全遮挡时省去可被遮挡的内容绘制与由它单独触发的上屏提交，部分遮挡只绘制需要的区域。窗口移动、缩放、关闭、解遮挡和切回工作区时重绘新露出区域并呈现最新合法内容。继续消费协议和应用业务更新；提交、ACK 和缓冲归还采用已有的有界规则，避免隐藏窗口等待一帧上屏时卡住资源。半透明、阴影和模糊沿真实效果的采样依赖做保守裁剪；其正确性随像素对照验收。

**资源与预算。** 区分共享设备／队列、输出缓冲、App 命令和素材、效果临时缓冲。关闭后等待在途引用释放，再核对应 owner 的活资源；正常的缓存保留需有归属和上限。按固定分辨率、缩放、刷新率、同一源与真实应用组合，测 1／4／8 个窗口以及全部露出、部分遮挡、完全遮挡三种有区分力的负载。报告宿主和应用进程私有内存、工作集、按可用接口测到的 GPU 内存、实际绘制与提交量及端到端延迟。T-01 冻结样本、身份、合理的回归界限和缺失指标的替代观测；用户认可量级保留为宿主参考。

### 规范增量

| ID | 动作 | 目标 | 前后规则与依据 | AC |
|---|---|---|---|---|
| SD-01 | modify | `docs/specs/shell/rqhost-assembly-and-fidelity.md` | 两 Host 的既有区分补充已验证的桌面共享呈现、遮挡、资源回收与性能口径。以同一实际运行身份归档。 | AC-01／02／03 |
| SD-02 | modify | `docs/specs/shell/desktop-app-launch.md` | 依据交付记录桌面默认连接与宿主所有权、显式独立模式及原入口兼容边界。 | AC-01／03 |

## 6. 测试设计

以 OS 正式桌面入口和 AGE 正式应用入口验证。沿用 [Windows RQ 观测入口](../../scripts/rq-final-acceptance/README.md) 与冻结发布产物的目录和进程隔离。证据目录为 `D:/autostack/plan-artifacts/plan-075/`。如需复用专用脚本，由 T-01 按发布基线核实命令并固定产物。以下用例待执行。

| 用例 | 对应 | 实际路径与区分性观测 |
|---|---|---|
| V-01 | AC-01 | 桌面启动多个真实 RQ App。窗口、输出、设备、renderer 和呈现的运行时身份表明同一桌面链已处理多个逻辑窗。显式独立窗作为应创建原生窗的正控，错误端点应具名失败。 |
| V-02 | AC-02 | 下层 App 连续更新，分别被全遮、半遮和露出。用宿主 draw／present 与区域记录核实隐藏部分的绘制量，用截图或输出读回证实露出后是最新内容。移动、背景更新及半透明／现有模糊效果有区分性对照。 |
| V-03 | AC-03 | 固定轻 App 和含图片、文字或媒体的重 App。关闭、重开与中途退出期间，再运行一个仍活跃的 App。追踪 owner、GPU fence 或相应完成凭证与资源回落，检查关闭／复开互不干扰。 |
| V-04 | AC-03 | 同机同画质采集 1／4／8 窗发布数据。报告基线和每个样本的 CPU 私有内存、工作集、GPU 内存的可观测范围、绘制／呈现量及输入延迟。用独立窗或禁用遮挡的同源控制区分每窗呈现成本和遮挡收益。 |

实施者同树验证，最终复审用独立上下文核对交付提交、实际代码、用例和规范增量。Windows 用例在 Windows 实验环境运行，Linux 设备场景随各自承接计划执行。

V-01 增补：Windows 正式 Iced 桌面启动及 Shell 激活经相同派发入口。对照启动前后 EnumWindows 按 PID 统计可见顶层窗口，桌面恰好 1，每个普通 ACE 子进程 0。必须同时有独立 PID、不同逻辑槽位、首帧与真实内容。切换焦点、拖动、缩放、最小化恢复、点击计算器并核验结果。关闭/重开隔离，旧代际迟到帧不能覆盖新窗。端点故障不可静默弹独立窗口。独立对照保留原生判据。开发期测量与 V-04 发布数据分列。

## 7. 验收标准

| ID | owner_stage | 完成条件 |
|---|---|---|
| AC-01 | work | 同一桌面的普通 RQ App 共享一套输出呈现及 wgpu 设备。真实启动、窗口和进程身份可区分虚拟窗与原生窗。独立入口正控、错误端点反控通过。 |
| AC-02 | work | 在完全遮挡、局部遮挡和解遮挡中观察到符合可见区域的绘制行为，像素和帧内容与参照一致；透明依赖正确，后台业务与协议保持进展。 |
| AC-03 | work | 同源发布构建提供 V-03／04 数据与可重复命令。创建 1／4／8 个普通窗口时，呈现面和 GPU 设备数量保持对应首验桌面输出的固定值。关闭后在途资源随完成事件释放并符合冻结回归界限。公开真实结果与 200–300 MiB 的基线量级如何对应。 |
| AC-04 | review | 独立复审在冻结提交上验证 AC-01～03 与拟议规范，记录适用范围、真实测量口径与任何偏差。 |
| AC-05 | merge | 已审规范增量进入 canonical 文档，Plan 与证据摘要归档，按仓规核对并清理工作树及计划材料。 |

## 8. 执行步骤

实施组 C:/Users/zhaop/.codex/worktrees/os-075/ 下 auto-os（codex/os-075-auto-os，9b90145）、auto-ui（codex/os-075-auto-ui，073c6f3b）。只读依赖 auto-lang 774b20ef4d、auto-web ca1fd8a、auto-down 84f67df。制品 D:/autostack/plan-artifacts/plan-075/。样本按 OS068 的 N1 calc、N4 加 clock/todo/charts、N8 加 reader/monitor/photos/video。开发基线 Windows x64，GPU 及正式制品身份须实测登记。

- [ ] T-01 核验发布基线与实现差额
  - owner_stage 为 work。核 OS064／AGE R1／发布记录，冻结入口、版本、样本和基线。核 OS `host/desktop/src/{main,private_rqhost}.rs` 与 UI 的桌面 broker、replay 和实际 output。若现有生产路径已经满足某项，附运行证据并复用。关联 AC-01～03。
- [ ] T-02 收敛桌面共享呈现
  - owner_stage 为 work。按 T-01 结果复用单窗口会话，处理默认路由、共享 wgpu 和显式独立入口。运行 V-01 并核实际设备、输出和 App 身份。关联 AC-01。
- [ ] T-03 实现并验证窗口可见性
  - owner_stage 为 work。在桌面场景／宿主重放边界实现缺失的遮挡、变更及露出处理。执行 V-02，补充必要的负控和像素对照。关联 AC-02。
- [ ] T-04 验证进程资源与发布性能
  - owner_stage 为 work。执行 V-03／04，记录命令、运行身份和观测样本。若试验发现新增 App 仍带一套呈现链或超出冻结界限，回到对应任务修复。关联 AC-03。
- [ ] T-05 独立复审
  - owner_stage 为 review。检查适用边界、实际代码和 V-01～04，确认 SD-01／02 和交付提交。关联 AC-04。
- [ ] T-06 落地规范与归档
  - owner_stage 为 merge。合入已审变更、更新 canonical 规范和归档记录，并按工作树守卫及材料制度收尾。关联 AC-05。

## 9. 复审记录

2026-11-24 · `stage: new` · `PLAN-075 r1` · `outcome: blocked`（等待原计划约定的 ACE／AGE 正式桌面前置）。草案核对入口、现状与用例覆盖。下一步在前置交付并确认实施合同后执行 T-01。T-01～06 和 AC-01～05 都待执行。

2026-12-12 · stage work · r2 · executing。查验 PLAN-1324 及现有生产路径，开始 T-01/02。初版设计中指向的旧 host.rs 绘制入口已经退役。窗口管理以 iced/renderer/desktop_host.rs 为准。

## 10. 待澄清事项

T-01 依据完成后的正式路径确定共享资源和遮挡还有多少实现差额、验收使用的 SKU 和 GPU 观测工具。需要改变公开协议、支持范围或追加量产性能硬门时再单独请用户裁定。首验 Windows 是规划取舍，可用证据核对后确定。
