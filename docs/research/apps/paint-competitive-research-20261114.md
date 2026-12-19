# Auto Paint 竞品研究：Aseprite、Paint、天生会画、Procreate 与 AI 工作流

核查日期：2026-11-14。范围：官方产品页、官方手册、公开源码 / 格式说明；结论为产品设计输入。

关联：[产品设计 v0.2](../../design/strategy/auto-paint-product-design.md) · [实施拆分提案](../../design/strategy/auto-paint-implementation-proposal.md) · [媒体与创作总览](media-creative.md#paint)。

同日补充：用户已将 Aseprite 克隆至 `D:/github/aseprite`。已完成[首轮本地源码分析](aseprite-source-analysis-20261114.md)，36 个文件与提交 `9cf3c128f582044689656422c96d2d6904ce66f4` 的 blob 一致；设计据此升为 v0.2。以下保留初次官网研究范围，涉及后续已解决的读取缺口以源码分析为准。

## 1. 证据边界

本轮核查四个指定产品，并补充 Krita 的笔输入设计、Krita AI Diffusion 的生成协作工作流。后者为第三方插件，不等于 Krita 官方内置 AI。

已做：阅读官方功能说明、界面布局说明、文档与部分源码/格式；读取本地 Auto Paint 的现行 Spec 和实现。未做：安装竞品、手写笔实测、同硬件性能横评、全量源码与许可审计、付费模型调用。功能存在与交互流程可据资料判断；手感、稳定性、时延和兼容质量仍未知。

没有把任一产品宣称为所有场景的“最好”。Aseprite 是用户指定的像素主标杆；MSPaint 是普通绘画早期主标杆；天生会画 / Procreate 是进阶体验主标杆。Krita 和 AI 插件仅作专题补充。

官网和 main 分支是本次访问时资料，不构成已锁定依赖版本。实施若引用算法、库或格式解析代码，另固定 commit / 版本与组件范围。

## 2. Aseprite：像素资产的完整生产流程

### 2.1 观察

官方把图层、逐帧动画、标签、播放和洋葱皮放在显著位置，同时提供调色板、alpha、pixel-perfect、像素旋转、重复平铺和自定义笔刷。输出包括图像序列、GIF、PNG+JSON 精灵图集，CLI 能参与批量导出。[R01][R02][R03]

这里的启发是：用户制作的是有颜色、结构、时间和游戏用途的素材；“每格可以点颜色”只是起点。界面上的时间轴与图层应服务同一份作品，而非导出时临时拼帧。

### 2.2 模型与源码观察

`src/doc/sprite.h` 可见 Sprite 聚合图像规格、图层、调色板、帧、标签及 tileset 等领域对象；官方文件规范把 Cel 明确定位到指定 layer/frame，并支持关联 cel 与压缩内容。[R04][R05] 这为 Auto Paint 采用 layer×frame→cel 的模型提供参考，不要求复刻其整个 C++ 类层次。

官方 Lua API 暴露 Sprite、Layer、Frame、Cel、Selection 等领域对象。[R06] 对 Auto Paint 的启发是提供结构化编辑服务，使脚本和 AI 有准确目标，而非依靠截图点击完成全部操作。

源码仓 README 说明整体源码与官方二进制按其 EULA 分发，部分独立模块另有许可。[R07] 本研究把它作为可见源码参考，不默认将整个应用当宽松开源库复制。初次网页读取未取得 transaction/intertwine；后续已从本地读到，并核实 doc/render 模块的 MIT 许可和 app 工具文件的 EULA 标记，详见源码报告。[R23]

### 2.3 我们采用什么

先做透明像素编辑、选区、图层、调色板与 PNG，再做帧/cel、标签、洋葱皮、图集和 tilemap。保留像素精确预览和 100% 小图观察；应用外壳沿 AutoUI 主题与无障碍设计。

成本集中在像素算法、跨帧/图层结构、格式和输出语义，而不只是工具按钮。`.aseprite` 兼容应限定子集并有文件 fixture，不宣称打开一个文件就完成互通。

## 3. Microsoft Paint：日常工具和局部 AI 入口

### 3.1 观察

微软当前产品页列出画笔、铅笔、填充、吸管、文字、颜色、裁剪/翻转/旋转/缩放、剪贴板与图层等工具；图层可独立编辑、合并和重排。[R08] 官方此前也公开了图层及透明支持。[R09]

它适合作为第一阶段的任务基线：用户能打开图片、涂画、添说明、调整大小和输出。应学习熟悉的操作和较低学习成本，不应拿早年单层 Paint 的限制作为我们数据模型的目标。

### 3.2 AI 工作流

官方 Cocreator 让用户边画草图边以文本提供方向，在侧面查看生成结果并调节创造程度；选中结果后应用回画布。生成式填充从现有矩形/自由选区进入，描述要补入的内容；对象选择也以画布对象为入口。[R10]

这是对“AI 随当前操作出现”的直接参考。Auto Paint 应让选区浮条、草图和图层携带上下文，再展示候选；不必把每个 AI 动作都变成长对话。

微软该页对部分功能列出 Copilot+ PC、特定硬件和版本条件；本轮不推断任何普通 PC 均能使用。其限制说明“模型能力”和“应用入口”要分开设计，不能因为按钮相似就假定部署方式相同。[R10]

### 3.3 我们采用什么

普通画布先闭合打开、连续绘制、选区、裁剪、文字、图层、可靠工程与 PNG。AI 采用局部入口和候选回流，但用户应用默认形成可撤销新图层，不把结果直接烧入原稿。

本轮没有测量其当前笔刷时延、色彩准确性、撤销容量或项目格式，不能给出与 Auto Paint 的性能排名。

## 4. 华为天生会画：自然绘画、国风与手笔协同

### 4.1 观察

官方产品页重点展示专业笔刷、拟真纸张、笔刷定制、不同画风和手笔协同；同时列出水墨、水彩、纸张纹理、绘画辅助、快捷手势和练习内容。[R11] 笔刷编辑说明还呈现试画、自定义参数与双重笔刷等设计。[R12]

对我们最有价值的方向是把材质、笔刷和创作练习组织为用户可理解的工具，尤其可为国风概念图提供水墨、纸纹与落款相关体验。它的设备配合具有参考价值，但设备专属悬停、旋转等交互应先查询实际能力。

### 4.2 动画与架构取舍

官方介绍有把图层/图层组转换为动画帧的工作流，适合让绘画用户快速接触动画；其页面也展示帧导出与文字功能。[R11][R13] Auto Paint 可以借鉴易发现的“启用动画”入口，但像素生产长期需要一帧多层，不应把简化 UI 映射写成不可扩展底层约束。

官方的层数、分辨率、帧率和时延数据具有机型和版本条件。本研究不将这些值作为自测成绩，也不据此判断所有平台的真实手感。

### 4.3 我们采用什么

先实现可靠笔输入、基础笔刷与试画区，再做压感/防抖和纸张笔刷。国风资源作为可选内容包；流体扩散、复杂颜料行为属于后续引擎专题。触控板、鼠标、数位板都要保留完成相同任务的入口。

## 5. Procreate：减少打断的绘画体验

### 5.1 观察

官方界面把绘画、涂抹、橡皮、图层、颜色放在主工具区，侧栏调整笔刷大小与不透明度，并强调画面优先。[R14] 这适合作为“常用动作够近、复杂动作暂藏”的布局参考，而不意味着桌面端也应去掉菜单和快捷键。

Brush Studio 有即时试画区，可在调整参数时观察响应；压力、倾斜等作为可映射输入影响笔刷。[R15] 图层保护提供锁定、Alpha Lock 和蒙版等不同方式，让用户控制可编辑区域。[R16]

### 5.2 动画和 3D

Animation Assist 提供时间轴、洋葱皮和播放，适合轻量逐帧创作。[R17] 3D Painting 以导入模型后的表面绘画为核心，并保留材质层与预览灯光。[R18] 这支持我们把“3D 贴图绘画”视为 Paint 的合理扩展，同时把建模、雕刻、场景搭建划给其他编辑环境。

### 5.3 我们采用什么

采用画面优先、即时试画、图层保护与手绘连续性的原则。桌面端将大小、不透明度、取色、撤销提供快捷键/鼠标替代；不以平板独有手势为唯一通路。

本轮未检查其内部绘图引擎、工程格式解析、逐像素重放保证，亦未验证 Auto Paint 导入其笔刷/项目的可行性。

## 6. Krita 与 Krita AI Diffusion：专题补充

Krita 官方输入传感器说明区分压力、倾斜、旋转、速度、距离和时间等因素。[R19] 对我们来说，这说明输入字段应可扩展、带支持位，而不是第一版只记录整数坐标，之后每新增一类笔刷就重做输入模型。

第三方 Krita AI Diffusion 官方项目说明使用 ComfyUI 后端，可连接本地或远端服务；它还明确将主体分割交给另一个插件，不能把其能力归到所有安装默认具备。[R20]

其工作流把生成结果先作为预览，用户应用后再加入新图层；Live 模式以速度换质量，使用固定种子降低输入不变时的跳变。[R21] 局部生成说明区分选区、上下文范围、填充、扩展、移除等操作，上下文面积会影响计算成本。[R22]

我们采用：独立任务、明确读/写范围、候选回流为图层、本地/远程 provider 分离，以及实时模式的节流。不能把某个插件的界面直接当成 `.at` 可用库，也不能据其生成动画入口推断模型已能自动稳定补帧。

## 7. 面向同任务的对照矩阵

下表是官方资料覆盖和本稿设计映射，不是实机横评得分。未列功能不表示竞品没有该能力。

| 任务 | 主参照 | 观察重点 | Auto Paint 的验收方向 |
|---|---|---|---|
| 32×32 透明图标 | Aseprite | 精确笔触、色板、透明度、原尺寸预览 | 连续线/填充/透明/重开/PNG 像素 oracle |
| 日常截图加说明 | Paint | 工具发现、选择、文字、裁剪、文件 | 一次任务闭环；中文文字与原图保护 |
| 8 帧角色动画 | Aseprite，Procreate 补充 | 时间轴、层与帧、时长、洋葱皮 | 多层每帧、关联 cel、图集元数据一致 |
| 数位笔素描 | Procreate，天生会画 | 大小/不透明度、压力、取色、试画 | 采样、取消、防抖、两端质量与帧预算 |
| 国风概念图 | 天生会画 | 纸纹、墨色、笔刷、练习入口 | 材质可控，逐步验证画笔而非堆预设 |
| 精确局部换色 | Auto Paint 领域命令设计 | 明确图层/选区与调色板映射 | 可验证像素变化、一事务撤销 |
| 局部生成 / 草图协作 | Paint、Krita AI Diffusion | 选区浮条、上下文、候选、回到画布 | 蒙版外不变、冲突拒绝、取消、重做不重推理 |
| 3D 贴图绘画 | Procreate | 模型导入、材质/贴图、2D 与 3D 联动 | 后续单立接缝探针，不加入二维首期 |

## 8. 对旧研究的调整

2026-10-22 的媒体专题曾提出“先做图片标注，再决定专业绘画 / 考虑集成 Krita”。本次用户已经明确两个工作区及标杆，故产品方向更新为：自有 Paint 的共同文档与命令核心、像素和普通绘画工作区，按阶段扩展；Krita 留作专题参考或用户可调用的外部工具，不再是专业能力的默认整包嵌入路线。

图像标注仍作为普通画布任务存在；无限白板、对象图解和矢量排版保持边界，避免为了兼容旧建议把所有编辑范式合并。

## 9. 采用、延期与待验证

| 决定 | 内容 |
|---|---|
| 采用 | 一个 App 两工作区；图层与帧分离；共享事务；可移植工程；PNG；局部 AI 入口；可撤销候选 |
| 早做 | 指针/笔采样、双端表面、透明合成、保存错误、领域目标与版本、低成本 AI 命令 |
| 延期 | 复杂拟真颜料、完整格式互通、全套 tilemap、实时生成、3D、自动稳定补帧 |
| 待实测 | 画布/纹理 SDK、编码器、共享笔刷载体、项目容器、笔压、峰值内存、首个生成服务 |

建议同任务试用使用固定 fixture：32×32 道具、64×64 角色八帧、2048×2048 八层草图、带前景保护蒙版的局部补画。每次记录软件版本、设备、步骤、文件结果、错误与恢复；商业界面截图与演示不能代替真实保存和性能证据。

## 10. 来源目录

以下均在 2026-11-14 核查；“手册”代表原厂/项目文档，“源码”代表已读取指定入口，不代表全库审核。官方网页有机型/版本脚注时按其范围理解。

| ID | 来源 | 证据类型 / 用途 |
|---|---|---|
| R01 | [Aseprite 官网](https://aseprite.org/) | 产品与功能：颜色、笔触、动画、输出 |
| R02 | [Aseprite Animation](https://www.aseprite.org/docs/animation/) | 手册：逐帧动画 |
| R03 | [Aseprite CLI](https://www.aseprite.org/docs/cli/) | 手册：批量与导出自动化 |
| R04 | [Sprite 领域对象源码](https://github.com/aseprite/aseprite/blob/main/src/doc/sprite.h) | 源码：图层、帧、调色板等模型 |
| R05 | [Aseprite 文件规范](https://github.com/aseprite/aseprite/blob/main/docs/ase-file-specs.md) | 格式：layer/frame/cel、关联内容 |
| R06 | [Aseprite API](https://aseprite.org/api/) | 手册：Lua 与领域对象 |
| R07 | [Aseprite README / License](https://github.com/aseprite/aseprite/blob/main/README.md#license) | 官方分发与模块许可入口 |
| R08 | [Microsoft Paint](https://www.microsoft.com/en-us/windows/paint) | 产品：工具、图层、文件与 AI |
| R09 | [微软图层与透明公告](https://blogs.windows.com/windows-insider/2023/09/18/paint-app-update-adding-support-for-layers-and-transparency-begins-rolling-out-to-windows-insiders/) | 官方历史公告；不据旧公告推断当前版本号 |
| R10 | [Paint 的 Copilot+ PC 功能](https://support.microsoft.com/en-us/windows/ai/ai-apps/use-copilot-pc-features-in-paint) | 手册：Cocreator、填充、选择、条件 |
| R11 | [华为天生会画](https://consumer.huawei.com/cn/mobileservices/gopaint/) | 产品：笔刷、纸张、交互、动画 |
| R12 | [天生会画笔刷编辑](https://consumer.huawei.com/cn/support/content/zh-cn16042008/) | 官方检索内容：笔刷参数、双重笔刷；入口可能重定向 |
| R13 | [HarmonyOS 天生会画新功能](https://consumer.huawei.com/cn/support/content/zh-cn16058720/) | 官方检索内容：图层/帧与手笔协同；直接打开重定向搜索，证据较弱 |
| R14 | [Procreate Interface](https://help.procreate.com/procreate/handbook/interface-gestures/interface) | 手册：工具和侧栏布局 |
| R15 | [Procreate Brush Studio](https://help.procreate.com/procreate/handbook/brushes/brush-studio) | 手册：参数、输入映射、试画区 |
| R16 | [Procreate Mask](https://help.procreate.com/procreate/handbook/layers/layers-mask) | 手册：图层锁定、Alpha Lock、蒙版 |
| R17 | [Procreate Animation](https://help.procreate.com/procreate/handbook/animation) | 手册：Animation Assist |
| R18 | [Procreate 3D Painting](https://help.procreate.com/procreate/handbook/3d-painting) | 手册：模型表面绘画与材质 |
| R19 | [Krita Sensors](https://docs.krita.org/en/reference_manual/brushes/brush_settings/tablet_sensors.html) | 手册：压力、倾斜、速度等 |
| R20 | [Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion) | 项目 README：独立后端、部署和能力边界 |
| R21 | [Krita AI First Steps](https://docs.interstice.cloud/basics/) / [文档源](https://github.com/Acly/krita-ai-diffusion/blob/main/docs/src/content/docs/basics.mdx) | 项目手册：预览、新图层、Live 与工作区 |
| R22 | [Selection Fill 文档源](https://github.com/Acly/krita-ai-diffusion/blob/main/docs/src/content/docs/selections.mdx) | 项目手册：蒙版、上下文、局部操作与计算范围 |
| R23 | [本地 Aseprite 源码报告](aseprite-source-analysis-20261114.md) | 36 文件匹配固定 HEAD；工具管线、尾点回退、区域事务、关联和保存状态 |

初次网页研究未取得的 Aseprite transaction/intertwine 文件已在同日本地分析中读取并核对；部分华为帮助入口仍会跳转，相关具体行为要在实际设备/可用手册复核。本轮仍未编译/运行竞品，未把静态源码结论写成运行测试成绩。
