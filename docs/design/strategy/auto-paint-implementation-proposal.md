# Auto Paint 后续实施拆分与首个计划合同草案

日期：2026-11-14。状态：**未编号实施提案；尚未登记正式 PAINT 计划**。

主设计：[像素、普通绘画与 AI 协作 v0.2](auto-paint-product-design.md)。研究：[竞品与来源](../../research/apps/paint-competitive-research-20261114.md) · [本地 Aseprite 源码与 36 文件指纹](../../research/apps/aseprite-source-analysis-20261114.md)。

本轮授权范围为调研与设计，未开始绘图功能实现。以下把设计变成可登记、可执行的合同草案，便于后续在应用独立 clone 取号；不在 AutoOS 预占应用编号，也不把设计完成标为功能完成。

## 1. 仓库与交付规则

- 应用主改面：`D:/autostack/auto-paint`，复用独立 clone main，一 app 一写入者；实施与独立复审顺序进行。
- 本轮只读可见文件，Git 访问受限、目录不可写，不能确认 app HEAD、远端和 WIP；下次执行第一步必须重新确认，不强制 reset、checkout 或拉取覆盖。
- `auto-os/apps/auto-paint` 仅作组合检出，不在里面补写设计或业务。应用提交/push 与 OS pin 升级分为明确步骤，后者由装配任务负责。
- 不创建 junction/symlink，不改 `.gitmodules`，不写旧 `.autoos/specs.json`，不补手工 Spec 索引。
- 框架缺口先查公开 SDK 与真实 owner；另立 owner 前置计划。应用业务纯 `.at`，不手写 Rust 或修生成代码交付。

## 2. 工作包与依赖

工作包名称是提案标识，不是正式 Plan ID。

| 工作包 | 交付边界 | 前置 | 明确不捆绑 |
|---|---|---|---|
| PAINT-PROBE | 真实双端画布/输入/I/O/命令探针与决策 | 重新核对当前 app 与 SDK | 不直接扩成完整编辑器 |
| PAINT-STATIC | 双工作区、静态图层、选区、工程和 PNG 垂直切片 | PROBE 通过且框架前置已落地 | 动画、专业笔刷、生成 AI、3D |
| PAINT-AI-COMMAND | 查询、目标、预览/提交、幂等、自然语言精确编辑 | STATIC 事务和目标 | 不要求图像模型 |
| PAINT-ANIMATION | 帧/cel、时长、洋葱皮、标签、图集 | STATIC | 不阻塞专业笔刷工作包 |
| PAINT-BRUSH | 压感、防抖、笔刷设置与保护/蒙版 | STATIC、相应输入探针 | 拟真流体、完整笔刷格式兼容 |
| PAINT-AI-IMAGE | 任务、快照、蒙版、候选、冲突、一个真实 provider | STATIC + AI-COMMAND 共同服务 | 不等全部动画完成，不承诺实时生成 |
| 专题后续 | tilemap、像素 AI、拟真材质、格式互通、3D 贴图 | 对应能力与需求 | 不合成一个巨型计划 |

推荐执行起点：PROBE。STATIC 完成后，ANIMATION 与 BRUSH 在任务依赖上可独立排期，但同一 clone 仍遵守一个写入者，不能据此擅自并发改 app。

## 3. 首个正式计划的目标

拟议标题：**双工作区绘图核心与 AI 编辑接缝可行性验证**。

目标：用小型 `.at` 探针证明一条能从真实输入到像素更新、保存和重开、结构化命令与事务的共同路径，并明确 VM / Vue 能力差异、缺项 owner 和最小后续实现范围。

退出结果可以是“路线可用，冻结下一阶段合同”，也可以是“某关键能力缺失，登记真实前置并停止相应功能实施”。不能把所有必需项 SKIP 后记为通过。

### 非目标

不修改现有 16×16 保存语义，不迁移真实用户数据，不更新 OS gitlink，不添加新模型供应商账号，不接入付费实时生成，不实现完整 Aseprite 或 Procreate 功能，不跑语言仓无关 Cargo 测试。

## 4. 有界探针矩阵

| 探针 | 输入 | 应观察结果 | 失败如何处理 |
|---|---|---|---|
| C01 输入路径 | 同一带 timestamp 的鼠标/笔路径；出界、失焦、取消 | 坐标转换、完整路径、捕获/结束语义；设备支持位 | 记录缺失 SDK 和真实 owner，不能用 click 网格冒充连续笔画 |
| C02 表面更新 | 512²→2048² 两种缓冲；修改小区域；对比连续缓冲与分块候选 | UI 节点数不随像素数增长；真实绘制、缓存与上传数据；读/写/失效范围分开 | 明确只能整图更新时的成本；不把 Aseprite Tilemap 当作分块存储证据 |
| C03 图层透明 | 两层半透明、透明边缘、橡皮清 alpha | 独立 CPU 图像 oracle 与实际导出；alpha 约定一致 | 不以白底肉眼截图替代 alpha 验证 |
| C04 编解码与文件 | PNG、坏数据、多工程、中文空格路径、保存失败 | 正确读写，失败不假成功；可用替换机制的实际保证 | 无 SDK 则 owner 前置；不宣称写后回读等于掉电原子保存 |
| C05 历史事务 | 一笔、填充、扩边/新层/解除关联、重复幂等键、中途失败 | 每次一事务；图像和结构共同回滚；Undo/Redo 不重执行外部效果 | 不用全图字符串快照掩盖大图预算问题 |
| C06 AI 接缝 | 固定候选 artifact、旧 revision、越界 patch、取消、目标正在绘制 | 正常应用器验证蒙版/关联组；推理在事务外；busy/stale 和迟到结果处理明确 | 假后端只测试状态机；明确未证明真实模型可用 |
| C07 性能 | 主设计 §14 fixture；相同 SDK/设备配置 | 帧时间 p50/p95、采样完整率、peak RAM/VRAM、文件耗时 | 失败保留数据并调整承诺，不用单函数微基准替代端到端 |
| C08 可修正笔画 | 彩色底图上的 L 形、回折、重复点；半透明形状预览 | pixel-perfect 局部恢复不破坏底色；旧预览无残影/加深；取消零历史 | 不能只 append 或擦透明代替回退 |
| C09 状态身份 | 保存→编辑→Undo→Redo，并保留旧 AI 候选 | content_state_id 判 dirty，单调 revision 判并发；旧候选不能复活 | 不以 revision 等值代替内容保存状态 |
| C10 干净输出 | viewport 外内容、halo、网格/洋葱皮/候选打开时导出 | 最终内容完整，读写范围精确，导出排除覆盖层 | 不截取编辑 framebuffer 冒充 PNG 作品 |

先做 512² 小样闭环再扩到设计 fixture；每个探针限定实现时间和资源预算，在 T00 冻结。设备传感器没有测试硬件时标为未验证，不能算支持压感；鼠标路径仍应可独立完成。

## 5. 可直接登记的执行步骤

| 步骤 | 操作与候选路径 | 验证与证据 |
|---|---|---|
| T00 基线 | 在独立 clone 核对 AGENTS、HEAD、WIP、现行 Spec、工具链和公开 SDK | 记录精确 commit/tool/CLI、环境、profile 和已有资源；任何 WIP 不覆盖 |
| T01 正式取号与合同 | 使用 app 自身取号机制；若无脚本先核对其当前计划制度；新增 `docs/plans/<编号>-drawing-core-capability-probe.md` | 合法 drafting 状态、依赖/AC/owner 明确；README/roadmap 留反链 |
| T02 设计落位 | 根据 app 目录惯例落位 `docs/design/paint-product-design.md`、研究与本合同，AutoOS 保留指针 | 链接与现行 Spec 不冲突；明确 target-state，不改成已实现 |
| T03 输入/表面 | 在正式计划拥有的隔离探针目录实现 C01/C02 | 两个正式 profile 启动并记录实际画面、输入与资源；失败非零 |
| T04 图像/历史/I/O | 实现 C03/C04/C05 及 C08/C09/C10 的最小支持子集，复用可用 SDK | 独立像素 oracle、跨进程重开、尾点/预览恢复、状态身份、干净导出；未支持分支登记明确前置 |
| T05 AI 应用器 | 以固定候选 artifact 验 C06，不依赖图像服务 | 蒙版外逐字节不变；冲突/取消/重复提交拒绝错误效果；不跨网络持有文档写事务 |
| T06 性能和决策 | 记录 C07，输出 `docs/plans/evidence/<编号>/drawing-core-decision.md` | 每项 supported / limited / missing / unverified；给出前置 owner 和 STATIC 最小边界 |
| T07 独立复审 | 停止实现写入，用独立上下文检查合同与反例 | 不只读执行者总结；复跑关键输入、真实文件与负控 |
| T08 应用交付 | 按 app 流程更新已证实的 Spec/README/roadmap、归档和提交/push | 不更新 OS pin；不得把 probe 数据说成完整绘图 App 验收 |

步骤中的路径为拟议新增位置，下次正式计划核对当前仓库后冻结。未取得真实框架能力前不写无法执行的“必绿”命令。

## 6. 正式计划验收条件候选

- AC01：基线与两端能力矩阵可追溯，代码和文档状态明确；需要的真实 owner 前置已经登记。
- AC02：真实连续输入→像素变化→工程保存→跨进程重开→再次编辑→PNG 验证闭环；基础像素精确性与透明图层 oracle 通过。
- AC03：选区、锁定、取消、失焦、坏数据、保存失败和幂等反例能检测错误，失败非零，无必需 skip 冒充通过。
- AC03 补充：本地源码反例 SX01–SX08 映射到本计划实际支持子集与后续 owner；必需的 preview 回退、保存状态与 revision 区分、区域写入原子性和干净输出必须有真实 oracle，不能以“竞品已实现”代替自测。
- AC04：固定 AI 候选经过相同命令事务；越界与 stale 被拒绝，Undo/Redo 不重运行后端；如未接真实模型，不声称生成质量或模型能力已验。
- AC05：输出真实资源结果、当前限制、STATIC 可承诺范围和未解决问题；未通过关键能力时不继续包装完成。
- AC06：独立复审后按四阶段流程交付应用文档与证据；OS 只留指针，不承接 app 正文或擅自升级装配。

## 7. 后续 Spec 增量候选

| 规范主题 | 计划需要写清什么 | 最早沉淀阶段 |
|---|---|---|
| workspace | 新建/打开/切换、转换与有损提示 | STATIC |
| document | ID、revision、layer/frame/cel、目标与历史 | STATIC；动画再扩 |
| input-surface | 采样、捕获、坐标、图块、跨端差异 | PROBE 已证明子集 / 对应 owner |
| project-format | 版本、容器、迁移、保存/恢复和限额 | STATIC |
| pixel-tools | 像素对齐、色板、alpha、转换与导出 | STATIC；高级工具再扩 |
| ai-command | 小投影、命令预览/提交、权限、幂等 | AI-COMMAND |
| ai-jobs | 输入快照、可写蒙版、候选、成本、取消/冲突 | AI-IMAGE |

这些都是未来 current-state 规范的候选，不在本轮把 target-state 一次性灌入 `docs/specs`。
