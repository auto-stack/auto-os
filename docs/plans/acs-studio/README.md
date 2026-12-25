# ACS Studio · v0.6 跨仓计划登记与验收交接

[版本范围](../../roadmaps/autoos-capability-system.md#acs-center) · [产品设计](../../design/12-acs-capability-center.md) · [目录契约](../../design/11-autoos-capability-system.md#capability-directory) · [联合发布路线](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)

**v0.6 共 8 项，25 个执行任务。** AutoOS 与官网已登记 4 份正式计划，Studio 产品仓的 4 份草案待取号。正式计划初始状态为 `drafting`，完成数均为 0。此表记录登记时点，执行进度只写在主办仓正式正文。原稿按 [AutoOS 6954e49](https://github.com/auto-stack/auto-os/tree/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio) 固定范围，已取号的旧路径只保留指针。

## 跨仓登记表

| 路线与范围 | 主办仓 | 正式 Plan / 正文 | 直接前置 | 登记状态 | 登记提交 |
|---|---|---|---|---|---|
| ACS-16A 版本目录与发行快照 | auto-os | [PLAN-114](../114-acs-release-catalog.md) | 无 | drafting | [a79f28ed8b](https://github.com/auto-stack/auto-os/commit/a79f28ed8bc6dfc0810729c214466717aff0e028) |
| ACS-16B 本机可用性、设置与启动定位 | auto-os | [PLAN-115](../115-acs-local-discovery.md) | [ACS-16A · PLAN-114](../114-acs-release-catalog.md) | drafting | [a79f28ed8b](https://github.com/auto-stack/auto-os/commit/a79f28ed8bc6dfc0810729c214466717aff0e028) |
| ACS-16C 中英文官网能力目录 | auto-lang | [PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md) | [ACS-16A · PLAN-114](../114-acs-release-catalog.md) | drafting | [42c6bbcdbb](https://github.com/auto-stack/auto-lang/commit/42c6bbcdbb5618478c9d86666090f3f75cabee07) |
| ACS-17A 独立 AutoUI 应用与离线图鉴 | auto-acs-studio | [未取号 · 草案](../acs-studio/ACS-17A-app.md) | [ACS-16A · PLAN-114](../114-acs-release-catalog.md) | 草案待取号 | — |
| ACS-17B 五种接入指南与可验证示例 | auto-acs-studio | [未取号 · 草案](../acs-studio/ACS-17B-guides.md) | [ACS-17A（待取号）](../acs-studio/ACS-17A-app.md) | 草案待取号 | — |
| ACS-18A 真实 Brick 预览与页面拼装 | auto-acs-studio | [未取号 · 草案](../acs-studio/ACS-18A-bricks.md) | [ACS-17B（待取号）](../acs-studio/ACS-17B-guides.md) | 草案待取号 | — |
| ACS-18B 事件连线、模拟试跑与草稿交换 | auto-acs-studio | [未取号 · 草案](../acs-studio/ACS-18B-flows.md) | [ACS-18A（待取号）](../acs-studio/ACS-18A-bricks.md) | 草案待取号 | — |
| ACS-RC 系统预装与 v0.6 联合验收 | auto-os | [PLAN-116](../116-acs-studio-delivery.md) | [ACS-16B · PLAN-115](../115-acs-local-discovery.md)、[ACS-16C · PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md)、[ACS-18B（待取号）](../acs-studio/ACS-18B-flows.md) | drafting | [ad338c4173](https://github.com/auto-stack/auto-os/commit/ad338c4173d89a7edb5942519c5e51999c7d4a9e) |

## 实施顺序

实施启动后先由 [ACS-16A · PLAN-114](../114-acs-release-catalog.md) 的 T-01 核定发行输入，制作两版、两平台的独立测试数据与预期结果。待基础契约和样本交付后，本机、官网和应用三路并行。16B 与 17A 先交换导航样本，无需互相等待。RC 需要三路全部交付。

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

## 独立产品仓与取号条件

2026-12-26 已确认独立产品仓 [auto-stack/auto-acs-studio](https://github.com/auto-stack/auto-acs-studio) 和默认分支 `main`，Windows 独立检出位于 `D:/autostack/auto-acs-studio`。此前仓库不可见的问题已解除。[应用设计](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/design/01-acs-studio.md)与本表互链。四项尚未预占编号，应用 ID 和端口待 ACS-17A 核对，系统装配归 OS-116。

1. 在 Spark 复用或克隆 `git@github.com:auto-stack/auto-acs-studio.git` 到 `~/autostack/auto-acs-studio`。核对 `origin`、`main`、读写权限和现有计划，避免覆盖并行工作。
2. 在 Spark 的独立主检出核对并补齐仓规、取号脚本与本仓取号簿。确认活动和归档目录没有冲突后按顺序取号。四个 slug 依次为 `acs-studio-app`、`acs-studio-guides`、`acs-studio-bricks`、`acs-studio-flows`。
3. 逐份转入完整正文，提交计划及取号簿，替换草案为指针。补齐产品仓 README、两张登记表和 RC 的 `depends_on`，把 `auto-acs-studio/ACS-18B` 换成正式引用。三路未齐前不得签收 RC。

## 跨计划验收

| 交接点 | 必须能复查的结果 |
|---|---|
| 16A → 16B、16C、17A | 公开字段、身份、证据规则、错误样本和预期清单。平台代办、宿主内置、按需服务及未安装可选提供方都有样例 |
| 16B ↔ 17A | 同一能力键的首次打开、已有窗口定位、未知键及旧客户端退回。开发使用样本，RC 使用真实应用和受管桌面 |
| 17B → 18A → 18B | 真实组件版本和导出、样本回调、布局实例及字段约束。示例、可运行接口和模拟流程有明确标识 |
| RC → 联合验收 | 同版发行输入、产品与框架提交、测试命令、安装物、平台、实际执行路径、业务断言、失败与恢复记录。缺失的目标逐项列出 |

**验证口径。** §6 中新增的命令是各案要实现的测试入口。按[应用工作流程](../../design/strategy/app-submodule-workflow.md)使用独立产品检出。AutoUI 页面用同源用例核验仓规要求的 Vue、VM 行为，另在目标宿主复核实际采用的 AV、A2R、独立窗口或 RQ 路径。核对执行的实际后端，已退役或目标不支持的路径注明依据和缺口。浏览器演示、编译成功或看到首帧均不足以通过业务验收。

**交付时点。** [平台路线](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#stage)保持 M4～M8 在 Spark 验证 AACE、M8.5 按 A → B → C → D → E 验证及切换、M9～M13 按期验收。RC 汇总同版证据，进入 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)。

**发行边界。** Studio 使用真实组件配合虚构样本。用户主动复制代码片段与保存草稿可以写入指定目标。预览和试跑不读取个人剪贴板、不写真实笔记、不下载、不安装。ACS-19 的工程生成、工程改写与真实业务执行另案安排。
