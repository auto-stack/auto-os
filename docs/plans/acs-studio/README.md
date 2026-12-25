# ACS Studio · v0.6 实施计划与 Spark 交接

[版本范围](../../roadmaps/autoos-capability-system.md#acs-center) · [产品设计](../../design/12-acs-capability-center.md) · [目录契约](../../design/11-autoos-capability-system.md#capability-directory) · [联合发布路线](../../../../auto-lang/docs/roadmap-v0.6.md#v06-joint-acceptance)

**当前为 8 份实施草案，共 25 项执行任务。** 以 ACS 路线号检索。用户已确认纳入 v0.6，正式 Plan 由 Spark 统一取号。此处 `plan_id` 留空，`depends_on` 使用路线号，未占用任何仓的数字编号。

## 从哪里开始

先做 **[ACS-16A](ACS-16A-release-catalog.md) 的 T-01**，核定发行输入，制作两版、两平台的独立测试数据与预期结果。随后本机、官网和应用可以并行推进。应用建仓和两端导航样本的对接可提前准备。

```mermaid
flowchart LR
  A["16A 发行快照"] --> B["16B 设置与启动"]
  A --> C["16C 双语官网"]
  A --> D["17A 独立应用"]
  D --> E["17B 接入指南"] --> F["18A Brick 预览与布局"] --> G["18B 连线与试跑"]
  B --> H["RC 装配与联验"]
  C --> H
  G --> H
```

## 取号清单

| 计划正文 | 主办仓 | 建议 slug | 前置 | 正式 Plan 与提交 |
|---|---|---|---|---|
| [ACS-16A](ACS-16A-release-catalog.md) 版本目录与发行快照 | auto-os | `acs-release-catalog` | 无 | 待取号 |
| [ACS-16B](ACS-16B-local-discovery.md) 本机可用性、设置与启动定位 | auto-os | `acs-local-discovery` | 16A | 待取号 |
| [ACS-16C](ACS-16C-website.md) 中英文官网能力目录 | auto-lang | `acs-website` | 16A | 待取号 |
| [ACS-17A](ACS-17A-app.md) 独立 AutoUI 应用与离线图鉴 | auto-acs-studio（拟） | `acs-studio-app` | 16A | 待取号 |
| [ACS-17B](ACS-17B-guides.md) 五种接入指南与可验证示例 | auto-acs-studio（拟） | `acs-studio-guides` | 17A | 待取号 |
| [ACS-18A](ACS-18A-bricks.md) 真实 Brick 预览与页面拼装 | auto-acs-studio（拟） | `acs-studio-bricks` | 17B | 待取号 |
| [ACS-18B](ACS-18B-flows.md) 事件连线、模拟试跑与草稿交换 | auto-acs-studio（拟） | `acs-studio-flows` | 18A | 待取号 |
| [ACS-RC](ACS-RC-delivery.md) 系统预装与 v0.6 联合验收 | auto-os | `acs-studio-delivery` | 16B、16C、18B | 待取号 |

1. Spark 核对主办仓、主检出、现有计划和同名工作。AutoOS 在 main 用 `bash scripts/new-plan.sh <slug>`，其他仓依各自脚本。先落实 Studio 产品仓的真实远端、主分支和仓内计划约定，再为产品部分取号。
2. 将对应草案转入主办仓正式计划，保留路线号、任务、验收标准和版本。按实际位置重算相对链接、依赖、执行路径和登记日期。主办仓拥有执行正文，协作仓 README 或计划保留反链和验收分工。
3. 记录实际编号、路径、登记提交和后续证据。取号后用正式文件跟踪执行，草案留作范围基线。各仓的编号、状态和执行记录分别管理，避免维护两套进度。

## 跨计划验收

| 交接点 | 必须能复查的结果 |
|---|---|
| 16A → 16B、16C、17A | 公开字段、身份、证据规则、错误样本和预期清单。平台代办、宿主内置、按需服务及未安装可选提供方都有样例 |
| 16B ↔ 17A | 同一能力键的首次打开、已有窗口定位、未知键及旧客户端退回。开发使用样本，RC 使用真实应用和受管桌面 |
| 17B → 18A → 18B | 真实组件版本和导出、样本回调、布局实例及字段约束。示例、可运行接口和模拟流程有明确标识 |
| RC → 联合验收 | 同版发行输入、产品与框架提交、测试命令、安装物、平台、实际执行路径、业务断言、失败与恢复记录。缺失的目标逐项列出 |

**验证口径。** §6 中新增的命令是各案要实现的测试入口。按[应用工作流程](../../design/strategy/app-submodule-workflow.md)使用独立产品检出。AutoUI 页面用同源用例核验仓规要求的 Vue、VM 行为，另在目标宿主复核实际采用的 AV、A2R、独立窗口或 RQ 路径。核对执行的实际后端，已退役或目标不支持的路径注明依据和缺口。浏览器演示、编译成功或看到首帧均不足以通过业务验收。

**发行边界。** Studio 使用真实组件配合虚构样本。用户主动复制代码片段与保存草稿可以写入指定目标。预览和试跑不读取个人剪贴板、不写真实笔记、不下载、不安装。ACS-19 的工程生成、工程改写与真实业务执行另案安排。
