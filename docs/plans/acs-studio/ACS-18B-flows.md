---
roadmap_id: ACS-18B
plan_id: null
status: drafting
feature_name: acs-studio-flows
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-25
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-acs-studio/ACS-18A"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-acs-studio/flows]
current_step: 0
total_steps: 3
---

# ACS-18B · 事件连线、模拟试跑与草稿交换

## 0. 变更摘要

v0.6 实施草案 r1 · ACS Studio。由 Spark 在[独立产品仓](https://github.com/auto-stack/auto-acs-studio)取号。本稿仅保留范围，不记录执行进度。[登记与交接](README.md) · [交付范围](../../roadmaps/autoos-capability-system.md#acs-18)

## 1. 目标

用户能把操作连接成可解释的有序流程，安全查看每一步样本结果，保存后在另一版本重新打开并处理不兼容项。

## 2. 架构方案

用可独立存储的页面布局、操作节点和字段映射描述组合。校验后仅交给内置样本执行器。导入与试跑分开，导入不执行，失败时保留原稿。

## 3. 技术栈

AutoUI 编辑器、Auto 的类型和版本检查、内存样本解释器、受限的本地文件读写及版本化 JSON。无脚本求值、外部插件加载或实际服务调用。

## 4. 需求分析与背景调查

设计 12 §3～5 和 `docs/design/prototypes/acs.html` 已示意五条样本流程。原型 `acs-design-sample/1` 主要保存顺序和布局，无法表达完整字段映射、资源寿命和权限。正式草稿须有独立版本及兼容说明。

依据 [设计 11 r7](../../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r2](../../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。当前只做计划，未实施。

前置为[ACS-18A](ACS-18A-bricks.md)。产品仓的独立 clone 在 main 上单写者执行和复审。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块内开发。

## 5. 详细设计

1. 选择输出字段和输入槽，支持断开重接、无 UI 操作和仅布局草稿。记录实例、操作与接口版本、顺序、字段类型、空值、大小、来源、权限需求和临时资源寿命。先限定有序无环流程。目标版本、作用域或必填字段不符时指出具体端点。
2. 提供截图 → 剪贴板 → 笔记 → 通知、快查 → 笔记、下载 → 文件定位三条内置模板。执行时逐步显示输入、结果、错误和可供诊断的步骤记录。内置模板绑定随包的版本化样本契约，不依赖本机提供方。真实提供方未安装或未获权时如实提示，模拟结果不改变真实状态。使用模拟权限和合成数据，取消、撤权或失败终止下游。旧回调失效，未知结果不自动重试写操作。
3. 只导出结构、引用和权限需求，不导出授权、业务正文、主机绝对路径或可执行载荷。限定文件大小、节点与深度。导入先解析到临时模型，重算兼容性，缺少样本契约或字段不兼容时标出节点并禁止试跑，允许修复。损坏或未知格式不覆盖当前草稿。

### 规范增量

- SD-01 · 拟在产品仓新增 `docs/specs/acs-studio/flows.md`。记录按字段连线、样本执行状态机、取消和撤权语义，以及草稿导入、导出与版本兼容。对应 AC-01～03。

**文档回填。** 按实测范围更新[ACS 路线](../../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

以下测试入口为拟新增的产品仓脚本。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · `python3 tests/studio_flows.py --case graph`。真实交互连接、断开、重接并重排布局。图片接 URL、同为文本但作用域不同、环、缺字段、失效文件引用均定位到端点并禁止运行。
- V-02 · `python3 tests/studio_flows.py --case simulate`。在未安装真实提供方的会话中逐步比对三条模板的固定输入输出，同时核对真实可用性不变。注入查词未命中、下载失败、取消、撤权、迟到回调和重复点击。核对步骤计数，真实网络、服务、剪贴板、截图、通知及业务文件的操作均为零。
- V-03 · `python3 tests/studio_flows.py --case exchange`。分别将纯布局、纯操作、混合草稿导出、清空、重启、导入，比较规范化布局与字段映射。用缺样本契约、旧版本、原型格式、超限、损坏文件和夹带授权的样本验证错误定位、原稿保护和零自动执行。

## 7. 验收标准

- AC-01 · 正确映射可重接，任何不兼容的节点均可定位，布局变化不破坏流程。（V-01）
- AC-02 · 三条流程可重放，失败停止且无实际业务副作用。（V-02）
- AC-03 · 三类草稿可独立保存且跨会话等价，缺项可修复，导入不会继承权限或执行。（V-03）

## 8. 执行步骤

- [ ] T-01 · owner_stage: work · 依赖 §4 · 在 `src/front/pages/composer.at` 加入事件与字段选择器，新增 `src/front/flows/graph.at` 和 `tests/studio_flows.py` 的映射、类型与版本反例。V-01 / AC-01
- [ ] T-02 · owner_stage: work · 依赖 T-01 · 新增 `src/front/flows/simulator.at`、`resources/samples/`，按运行标识和顺序执行内置样本，接入逐步记录、停止、取消和撤权。V-02 / AC-02
- [ ] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/flows/draft.at`，在 `src/back/api.at` 限定用户选择的草稿文件读写，实现先校验再替换与往返对照。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `roadmap_id: ACS-18B` · `plan_revision: 1` · `outcome: pass` 仅指完成草案。下一步由 Spark 在主办仓取号，核对 §4 前置后进入 work T-01。尚无执行、复审或发行结论。

## 10. 待澄清事项

T-01 由 Studio 负责人冻结正式草稿版本、资源上限和原型导入策略。无损转换无法证明时明确拒绝原型格式，原文件必须保留。
