---
plan_id: PLAN-080
status: drafting
feature_name: Windows AutoOS 桌面直连 AutoInput
author: [Codex]
created_at: 2026-11-26
updated_at: 2026-11-26
plan_revision: 1
current_step: 0
total_steps: 5
supersedes_spec_components: []
new_spec_components: [docs/specs/shell/desktop-input-method.md]
touched_goals: []
affects: []
---

# PLAN-080 Windows AutoOS 桌面直连 AutoInput

## 0. 变更摘要

Windows 上的 AutoOS 桌面增加可选择的 AutoInput 直连模式，使用现有 C++ 共享引擎 v1 命名管道。真实 AutoUI 文本控件从桌面收到预编辑、提交和取消，候选由桌面按光标位置显示。Windows 外部应用继续经现有 TSF DLL 使用同一引擎。

## 1. 目标

验证两个 AutoOS 文本目标和一个真实 Windows TSF 应用的双路径输入。桌面直连时一个物理按键只经过一个输入来源，组合随编辑目标隔离，成功上屏的学习在同一档案下可共享。桌面保留系统输入模式作为回退。首期验证 Windows x64，按真实宿主能力逐步开放支持的控件和 RQ 客户端。

本案采用已交付的 C++ 引擎。`AutoInput PLAN-001` 单独验证 ACE AV 对 librime 的真实调用，各自可开工和验收。引擎语言替换、TSF 注册或安装器改造、Linux/macOS 适配留在各自项目。 [AutoInput 探针归档](../../../auto-input/docs/plans/archived/001-windows-ace-av-librime-probe.md) · [产品设计](../../../auto-input/docs/design/auto-input-native-integration.md)

## 2. 架构方案

```text
Windows 原始输入 → AutoOS 宿主的焦点和输入源路由 → C++ AutoInput 所有者 v1
                         ↓                            ↓
                   AutoUI 编辑事务 ← 预编辑 / 候选 / 提交 / 取消
                         ↓
                编辑实际应用结果 → Confirm 或现有失败补偿
```

AutoOS 负责焦点、模式、桌面候选层和装配。AutoUI 的编辑器负责选区、正文和实际应用结果。RQ 端继续复用通用输入消息。窗口宽高、DPI 和工作区变换由宿主负责。Windows TSF 路径用同一已锁定引擎，通过现有协议接入自己的编辑会话。 [RQHost 装配](../specs/shell/rqhost-assembly-and-fidelity.md)

## 3. 技术栈

Windows x64、现有桌面 Host 和 AutoUI/RQ、AutoInput C++ 共享引擎。主改仓为 AutoOS，实施树 `D:/autostack/.wt/os-080/auto-os`，拟使用 `plan-080-dev`。实施与复审顺序复用同一树。AutoInput 依赖使用已独立检出的交付版本，按显式根、兄弟检出、主检出解析。AutoUI 引用其正式来源，T-01 绑定实际 commit。原始证据存入 `D:/autostack/plan-artifacts/plan-080/`。

## 4. 需求分析与背景调查

用户于 2026-11-26 要求桌面直连单独立项，先沿用现有 C++ 引擎。本次只登记计划与依赖边界。AutoOS 起草基线 `f75a3edc92e7329f734ae742044f186ab70a772b`。AutoUI 观察基线 `53194e0bd5ce7d9c0f7fe1e5782dc396a106444d`。AutoInput 查看 `f8b192f747a4133d7e054c98f15081a5cf2ebc14` 上的现有协议和设计。实际实施与验收绑定各仓的正式组成版本。

| 已读来源 | 取证结论 |
|---|---|
| `host/desktop/src/main.rs`、[已交付 RQ 组装约定](../specs/shell/rqhost-assembly-and-fidelity.md) | AutoOS 的生产入口可装配已发布 UI 宿主和 RQ 客户端。 |
| AutoUI `desktop_protocol/message.rs`、`session.rs`、`autodown_editor/widget.rs` | 有 `ImePreedit`、`ImeCommit`、`ImeCancelled` 上下行语义和真实文本组件。还需在所选产品路径验证字段级焦点、光标锚点、文字实际应用回执以及同键派生字符的抑制。 [AutoUI 输入桥规范](https://github.com/auto-stack/auto-ui/blob/master/docs/specs/runtime/rq-execution-input-and-host-services.md) |
| [AutoInput 协议](../../../auto-input/windows/engine/protocol.h)与[共享引擎设计](../../../auto-input/docs/design/07-auto-input-shared-engine.md) | v1 命名管道已支持归一化按键、会话、候选和一次性取提交。每个档案由一个所有者进程持有。当前失败补偿依据实际编辑结果，需核对 Windows 桌面能获得的真实回执。 |

## 5. 详细设计

模式仅在当前组合结束或取消后切换。首期以显式方式选择桌面直连，系统输入模式从既有 OS IME 桥收到组合事件。桌面直连只在声明支持的焦点文本控件处理键盘按键。已消费按键的派生字符事件和宿主 IME 重复输入一并抑制。敏感字段、引擎未就绪或不具备输入能力的控件按原路由处理。已消费后的结果未知则清理预编辑并取消等待，禁止重放按键或正文。

每次聚焦窗口和文本控件生成新代次，候选点击携带原代次及快照版本。切换焦点、关闭控件或引擎断线即释放组合。候选层从编辑器获得光标锚点，按工作区定位并保持编辑焦点。复用现有 `LiveInput` 和 RQ 事件，正文提交携带本地提交身份。进程内使用编辑器的实际应用结果，RQ 端须获得目标编辑器回执后才能确认学习。明确拒绝时按已验证的现有补偿语义处理，不确定时记录状态，不重复应用或自动删除既有学习。

T-01 先在一个真实文本面核对按键、焦点、光标和绘制的所有权，确认 v1 客户端可显式连接同一档案。若缺少可验证的字段焦点或 RQ 编辑回执，记录缺口、明确责任仓和对应接口交付前置。对应控件在该前置满足前使用系统输入路径，不能把消息已发送当作真实编辑验收。跨仓需要通用 AutoUI 能力时按 AutoUI 仓单独登记并回链，AutoOS 继续负责产品装配。

### 规范增量

| delta_id | add/modify/retire | 规范目标 | 前后规则 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | `docs/specs/shell/desktop-input-method.md` | 记录 Windows 桌面两种输入模式、活动焦点与代次、编辑及学习回执和回退 | 固定宿主输入路由和跨进程编辑的兼容边界 | AC-01–05 |

本案承接既有桌面输入目标，无新增目标 ID。

## 6. 测试设计

以下用例待实现和执行。T-01 核对当前生产入口和目标控件，T-02、T-03 提供定向回放与实机验收入口。所有自动化使用隔离桌面、合成文档和独立输入档案，C++ TSF 测试宿主与桌面连接同一档案的所有者。记录桌面客户端、引擎与已注册 DLL 身份。准备 Debug 产物单独计时，新增回放单例含启动和清理耗时不超过 10 秒。真实宿主走查另记时。

| 用例 | 场景与入口 | 可观察判据 | AC |
|---|---|---|---|
| V-01 双路由 | Windows 桌面入口，真实 AutoUI 控件分别选直连与系统模式。实际键入拼音、ASCII 和快捷键 | 两种模式分别出现预编辑和一次正文提交。直连键产生的字符不会再写正文。快捷键及敏感输入按宿主策略处理 | AC-01 |
| V-02 焦点与候选 | A 窗组合后切 B 或关闭 A，再回放 A 的旧候选点击及迟到提交。另在多 DPI 移动窗口 | A、B 正文无串写，旧代次或快照点击不生效，候选跟踪锚点且不抢焦点 | AC-02 |
| V-03 编辑回执 | 真实内嵌与受支持 RQ 路径各测选区替换、取消、提交成功、明确拒绝和重复回执 | 成功只应用一次且确认一次。明确拒绝或过期结果不产生成功回执。断线未知结果不重放。RQ 队列发送记录与正文应用回执可区分 | AC-02/03 |
| V-04 旧引擎共用 | 两个 AutoOS 文本目标与一个真实 TSF 应用交错输入，使用一份独立档案与已有 C++ 引擎 | 三者连接同一个 v1 所有者，组合隔离。一个目标完成已验证学习后，另一目标能读取同一词频结果 | AC-03 |
| V-05 未就绪与回退 | 冷启、运行中断开并重连、手动切回系统模式 | 未消费输入可直通，旧组合清理，后续新组合恢复。记录预热按键至候选快照 P95 与到桌面绘制的实际耗时，两者分别计量 | AC-04 |

## 7. 验收标准

| ID | owner_stage | 通过条件 |
|---|---|---|
| AC-01 | work | V-01 证明 Windows 桌面直连使用现有 C++ 引擎，系统输入模式仍可用，单键与正文均无双投递。 |
| AC-02 | work | V-02、V-03 证明字段代次、候选点击、选区、取消和真实编辑应用。列出实测支持的控件和 RQ 路径。 |
| AC-03 | work | V-03、V-04 证明只确认已成功编辑，与 TSF 兼容并共享同一档案。 |
| AC-04 | work | V-05 证明冷启、断线、重连和系统模式回退。预热引擎沿用 v1 既有按键到快照 P95 10 ms 预算，桌面绘制时间单独记录。 |
| AC-05 | review | 独立复核冻结提交、已测宿主范围、行为判据与 SD-01，纸面能力和真实宿主证据明确对应。 |

## 8. 执行步骤

实施前在可用的任务面板登记任务 ID。T-01 可立即核对现有集成链。

- [ ] T-01 固定 Windows 集成入口
  - owner_stage=work。明确生产宿主、真实编辑目标、C++ 引擎版本和档案，记录焦点、候选锚点、实际应用回执的来源及任何上游依赖。AC-01/02。
- [ ] T-02 接通桌面输入和候选
  - owner_stage=work。依赖 T-01。实现显式模式、v1 连接、焦点路由、预编辑与候选层，以 V-01、V-02 定向验证。AC-01/02。
- [ ] T-03 闭合编辑回执与回退
  - owner_stage=work。依赖 T-01、T-02 及 T-01 确认的必要接口。测 V-03–05，区分成功、拒绝和未知结果。AC-02–04。
- [ ] T-04 固定真机证据与规范草案
  - owner_stage=work。依赖 T-02、T-03。提交安装身份、支持范围、命令、实际结果及 SD-01 草案。AC-01–04。
- [ ] T-05 独立复核桌面直连
  - owner_stage=review。依赖 T-04。按冻结提交和已声明支持的宿主复核行为与回退。AC-05。

## 9. 复审记录

stage: new | repository: auto-os | plan_id: PLAN-080 | plan_revision: 1 | outcome: pass | next: work T-01 | tasks: T-01–05 | acceptance: AC-01–05

计划阶段完成合同和链接核对。运行时集成、回放及宿主实测待执行。

## 10. 待澄清事项

T-01 在现有桌面入口核实首个真实控件和 RQ 编辑回执接口。出现通用 AutoUI 缺口时，记录准确负责仓、上游交付项及阻塞的验收面。
