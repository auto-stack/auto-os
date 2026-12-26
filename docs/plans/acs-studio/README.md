# ACS Studio · v0.6 跨仓计划登记与验收交接

[版本范围](../../roadmaps/autoos-capability-system.md#acs-center) · [产品设计](../../design/12-acs-capability-center.md) · [目录契约](../../design/11-autoos-capability-system.md#capability-directory) · [联合发布路线](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)

**v0.6 八项计划（共 25 项任务）已全部完成并归档。** AutoOS 负责 10 项，AutoLang 官网负责 3 项，[ACS Studio 产品仓](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/README.md)负责 12 项。联合验收报告见 [docs/reports/acs-studio-v06.md](../../reports/acs-studio-v06.md)（Windows AMD64 / Aunix Linux AMD64 / KVM ARM64 如实列为待目标平台实机签收）。表中保留首次登记提交。

[AutoOS 6954e49](https://github.com/auto-stack/auto-os/tree/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio) 固定原始范围和验收条件。[6035a25 的交接稿](https://github.com/auto-stack/auto-os/tree/6035a25fef459c9ae641c23b40801c7f4813ab10/docs/plans/acs-studio) 补充独立仓路径与分工。本目录八份旧稿均已改为正文指针。

## 跨仓登记表

| 路线与范围 | 主办仓 | 正式 Plan / 正文 | 直接前置 | 登记状态 | 登记提交 | 任务数 | 下游交付 |
|---|---|---|---|---|---|---:|---|
| ACS-16A 版本目录与发行快照 | auto-os | [PLAN-114](../archive/114-acs-release-catalog.md) | 无 | archived · [报告](../../reports/plan-114.md) | [a79f28ed8b](https://github.com/auto-stack/auto-os/commit/a79f28ed8bc6dfc0810729c214466717aff0e028) | 3/3 | 16B、16C、17A 共用快照、校验器、双版本样本和独立预期（已交付） |
| ACS-16B 本机可用性、设置与启动定位 | auto-os | [PLAN-115](../archive/115-acs-local-discovery.md) | [ACS-16A · PLAN-114](../archive/114-acs-release-catalog.md) | archived · [报告](../../reports/plan-115.md) | [a79f28ed8b](https://github.com/auto-stack/auto-os/commit/a79f28ed8bc6dfc0810729c214466717aff0e028) | 3/3 | 与 17A 交换导航样本，向 RC 交付只读状态、启动与激活协议（已交付） |
| ACS-16C 中英文官网能力目录 | auto-lang | [PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/archive/1465-acs-website.md) | [ACS-16A · PLAN-114](../archive/114-acs-release-catalog.md) | archived · `auto-lang@d23ececfd3` | [42c6bbcdbb](https://github.com/auto-stack/auto-lang/commit/42c6bbcdbb5618478c9d86666090f3f75cabee07) | 3/3 | 向 RC 交付按版本、平台检索的双语页面和快照一致性检查（已交付） |
| ACS-17A 独立 AutoUI 应用与离线图鉴 | auto-acs-studio | [PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/001-acs-studio-app.md) | [ACS-16A · PLAN-114](../archive/114-acs-release-catalog.md) | archived · `auto-acs-studio@18f8f8c` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 17B 交付独立窗口、离线图鉴与详情入口（已交付） |
| ACS-17B 五种接入指南与可验证示例 | auto-acs-studio | [PLAN-002](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/002-acs-studio-guides.md) | [ACS-17A · PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/001-acs-studio-app.md) | archived · `auto-acs-studio@32190fc` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 18A 交付逐方式验证的示例、组件版本和宿主限制（已交付） |
| ACS-18A 真实 Brick 预览与页面拼装 | auto-acs-studio | [PLAN-003](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/003-acs-studio-bricks.md) | [ACS-17B · PLAN-002](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/002-acs-studio-guides.md) | archived · `auto-acs-studio@34258b7` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 18B 交付下载与快查同窗预览、键盘布局、实例及事件约束（已交付） |
| ACS-18B 事件连线、模拟试跑与草稿交换 | auto-acs-studio | [PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/004-acs-studio-flows.md) | [ACS-18A · PLAN-003](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/003-acs-studio-bricks.md) | archived · `auto-acs-studio@e907729` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 RC 交付同版应用、字段校验、模拟试跑、失败停止和草稿往返记录（已交付） |
| ACS-RC 系统预装与 v0.6 联合验收 | auto-os | [PLAN-116](../archive/116-acs-studio-delivery.md) | [ACS-16B · PLAN-115](../archive/115-acs-local-discovery.md)、[ACS-16C · PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/archive/1465-acs-website.md)、[ACS-18B · PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/004-acs-studio-flows.md) | archived · [报告](../../reports/plan-116.md) | [ad338c4173](https://github.com/auto-stack/auto-os/commit/ad338c4173d89a7edb5942519c5e51999c7d4a9e) | 4/4 | 已交付 Spark ARM64 预装、路由、四端对账与回滚证据及 [联合报告](../../reports/acs-studio-v06.md)，交 M13 后多平台签收 |

## 实施顺序

[ACS-16A · PLAN-114](../archive/114-acs-release-catalog.md) 已交付[快照规范](../../specs/release/acs-catalog.md)、[双版本夹具与独立预期](../../../scripts/tests/fixtures/acs/)及[核验命令](../../reports/plan-114.md#handoff)。本机、官网和应用三路可并行接入同一版本的公开文件与摘要。16B 与 17A 先交换导航样本，无需互相等待。RC 需要三路全部交付。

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

## 产品仓与责任边界

2026-12-26，Spark 在 `~/autostack/auto-acs-studio` 独立检出 `main` [初始化取号与规范管理](https://github.com/auto-stack/auto-acs-studio/commit/9acd692a4c737bddd3fb8128f2285419c544fecf)，在 [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) 登记 PLAN-001～004。Windows 独立检出为 `D:/autostack/auto-acs-studio`。按[应用设计](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/design/01-acs-studio.md)顺序实施，计划正文归产品仓。应用 ID 和端口由 [ACS-17A · PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/001-acs-studio-app.md) 的 T-01 核对，桌面注册、组合与发行由 [PLAN-116 r2](../116-acs-studio-delivery.md) 负责。立项不改变安装清单。

RC 的三项直接前置为 [ACS-16B · auto-os/PLAN-115](../115-acs-local-discovery.md)、[ACS-16C · auto-lang/PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md) 和 [ACS-18B · auto-acs-studio/PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/004-acs-studio-flows.md)。四项产品计划依次交付，PLAN-004 汇总同版应用及前三案证据。缺任一路不得签收。

## 跨计划验收

| 交接点 | 必须能复查的结果 |
|---|---|
| PLAN-114 → PLAN-115、PLAN-1465、PLAN-001 | 公开字段、身份、证据规则、错误样本和预期清单。平台代办、宿主内置、按需服务及未安装可选提供方都有样例 |
| PLAN-115 ↔ PLAN-001 | 同一能力键的首次打开、已有窗口定位、未知键及旧客户端退回。开发使用样本，RC 使用真实应用和受管桌面 |
| PLAN-002 → PLAN-003 → PLAN-004 | 真实组件版本和导出、样本回调、布局实例及字段约束。示例、可运行接口和模拟流程有明确标识 |
| PLAN-115、PLAN-1465、PLAN-004 → PLAN-116 → 联合验收 | 同版发行输入、产品与框架提交、测试命令、安装物、平台、实际执行路径、业务断言、失败与恢复记录。缺失的目标逐项列出 |

**验证口径。** §6 中新增的命令是各案要实现的测试入口。按[应用工作流程](../../design/strategy/app-submodule-workflow.md)使用独立产品检出。AutoUI 页面用同源用例核验仓规要求的 Vue、VM 行为，另在目标宿主复核实际采用的 AV、A2R、独立窗口或 RQ 路径。核对执行的实际后端，已退役或目标不支持的路径注明依据和缺口。浏览器演示、编译成功或看到首帧均不足以通过业务验收。

**交付时点。** [平台路线](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#stage)保持 M4～M8 在 Spark 验证 AACE、M8.5 按 A → B → C → D → E 验证及切换、M9～M13 按期验收。RC 汇总同版证据，进入 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)。

**发行边界。** Studio 使用真实组件配合虚构样本。用户主动复制代码片段与保存草稿可以写入指定目标。预览和试跑不读取个人剪贴板、不写真实笔记、不下载、不安装。ACS-19 的工程生成、工程改写与真实业务执行仍为后续候选。
