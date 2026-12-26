# 12 · ACS Studio

产品设计 r4 · v0.6 八项计划已登记，应用待实施 · [产品仓应用设计](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/design/01-acs-studio.md)　|　[打开交互原型](prototypes/acs.html)　|　[体系设计](11-autoos-capability-system.md)　|　[交付路线](../roadmaps/autoos-capability-system.md#acs-center) · [跨仓登记表](../plans/acs-studio/README.md) · [ACS-RC 联合验收](../plans/116-acs-studio-delivery.md)

## 1. 一个面向用户和应用作者的系统应用

**ACS Studio 是 AutoOS 随系统交付的独立 AutoUI 应用。** 从 Launcher 搜索“ACS Studio”“系统能力”“ACS”或具体动作进入。用户可以找到本机能做的事，看到它在不同应用里的样子。应用作者可以在同一页选择接入方式、试用组件、查看接口，再把选中的能力组合成自己的应用片段。

例如，作者要为阅读器加一个查词面板。搜索“划词”后，能看见快查卡片和浮窗，了解哪些是已发布组件、哪些是布局建议。选用现有面板时查看组件参数，已有自己的词典界面时只看查询 API。把查询结果接到笔记，再把笔记接到待办，试跑未命中、无权限和重复提交，最后把选中的接入资料带回工程。

| 入口 | 用户要解决的问题 | 负责的内容 |
|---|---|---|
| ACS Studio | 如何使用、接入和组合一项能力 | 图鉴、样例、API 参考、拼装与导出 |
| 系统设置 | 这台机器允许谁使用、为什么不可用 | 本机状态、授权、配置和修复，链接到同一能力详情 |
| 官网 | 目标版本和平台支持什么 | 公开目录、示例和开发文档，离线安装包可带同版副本 |
| AutoUI Gallery | 组件如何布局、响应输入与渲染 | 基础控件和样式演示，Studio 复用适用的预览机制 |
| [Auto Store](../../../auto-store/docs/designs/auto-store.md) | 缺少提供方时如何获取 | 提供方安装与更新，正式可用前不展示虚假安装按钮 |

### 1.1 应用边界与发行身份

中英文展示名均为 **ACS Studio**。“系统能力中心”保留为中文说明和搜索别名。独立产品仓 [auto-stack/auto-acs-studio](https://github.com/auto-stack/auto-acs-studio) 已建立，主分支为 `main`。建议稳定应用 ID 为 `acs-studio`，由 ACS-17A 在实现时核对 ID 和端口。标题由 `pac.at` 提供，AutoOS 负责启动注册、组合版本与随包资源。Studio 作为能力的普通消费者按需打开，关闭窗口不会中断系统下载等已接受的任务。

[产品仓设计](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/design/01-acs-studio.md)维护窗口导航、组件实例、样本运行和草稿读写。AutoOS 在本文维护系统入口、能力契约和版本边界。四项应用计划已在产品仓登记，系统预装与真实桌面联验归 [OS-116 r2](../plans/116-acs-studio-delivery.md)。

[OS-114](../plans/archive/114-acs-release-catalog.md) 已交付[快照契约](../specs/release/acs-catalog.md)与[双版本样本](../reports/plan-114.md#handoff)。产品仓按 [ACS-17A · PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/001-acs-studio-app.md) 图鉴 → [ACS-17B · PLAN-002](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/002-acs-studio-guides.md) 指南 → [ACS-18A · PLAN-003](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/003-acs-studio-bricks.md) 组件与布局 → [ACS-18B · PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/004-acs-studio-flows.md) 连线与草稿推进。[OS-115](../plans/115-acs-local-discovery.md) 与 PLAN-001 先交换导航样本，真实联验须汇合 OS-115、[官网 PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md) 和产品仓 PLAN-004。

- **ACS-16** 提供版本快照、本机只读状态、设置和官网入口。设置或 Launcher 以能力键和目标视图定位。首次启动和已打开时均能跳转，未知键保留可搜索的目录。
- **ACS-17** 用同一套 AutoUI 源码实现独立窗口、离线图鉴和开发指南。小窗按列表 → 详情逐层返回，宽窗并排浏览。切换能力、返回与切换视图时保留筛选、焦点和未保存草稿。
- **ACS-18** 提供真实 Brick 的样本预览、布局与事件连线、模拟运行和草稿交换。浏览不加载第三方可执行代码。实机安装、升级、回滚和断网使用由 OS-116 联合验收。
- **ACS-19** 另行评估生成新工程、向已有工程应用补丁和真实业务执行。v0.6 的导出物为可检查的组合数据。

正式入口使用 `pac.at`、`src/front/app.at` 与 AutoUI 页面及状态，必要的本地读写经 `src/back/api.at` 限定。示意 HTML 只用于交互走查。系统不引入新的 ACS 常驻进程。

## 2. 能力图鉴与接入指南

**先按目的查找，再按交付方式筛选。** 支持按动作、产品、旧名、接口、包名搜索。默认显示当前版本所有已声明能力，区分本机可用、可选安装和平台限制。预览及规划内容单独标记。没有独立 App 的能力照常入列。详情显示“使用它”“接入应用”“加入拼装台”三个操作，“使用它”只导航到获准的已有入口。Studio 内的演示均用样本。

选定目标平台、宿主、工具链版本与应用类型后，逐项显示“已验证、限特定宿主、未提供、未核实、设计示例”。**不把五种接入方式当成每项能力都具备的五个接口。**

| 方式 | 指南必须给出 | 已有参考或待验证边界 |
|---|---|---|
| Service | 服务发现、身份、版本、请求与结果结构、错误、取消、重试与回执 | [AutoGet](../../../auto-get/docs/specs/downloads-service.md) 由受管代理调用。[快查](../specs/communication/quick-lookup-featurepack.md) 区分未命中和资源不可用 |
| 静态链接 | 语言、目标架构、构建依赖、锁定版本、初始化与释放、最小调用 | [AutoMan](../../../auto-man/crates/auto-man-install/Cargo.toml) 有宿主 Rust 库。Rust 源依赖、预编译静态库和 Auto 模块导入分开标记 |
| 动态链接 | 平台、架构、ABI 版本、制品身份、入口、卸载和不兼容处理 | [设置后端](../../../auto-os-config/auto-os-config-back/Cargo.toml) 声明 cdylib 与 rlib。已有宿主加载路径不保证任意应用可加载 |
| APE 插件 | 支持的宿主和扩展点、权限、激活、撤销、回滚与更新行为 | 参考 [APE 宿主契约](../../../auto-lang/docs/specs/ace-migration/ape-host.md)。能挂载面板不等于具备下载或读取笔记的权限 |
| UI Brick | 组件依赖、导出、属性、事件、宿主回调、尺寸和状态变体 | [下载组件](../../../auto-get/docs/specs/download-center-and-featurepack.md)有按钮、进度和列表。[安装](../../../auto-man/docs/specs/software/install-ui.md)已有搜索组件。设计稿变体与正式导出逐一对照 |

每个可复制示例带适用版本与来源。v0.6 提供可复制的依赖、导入、组件挂载与后端调用片段，以及已有工程的接入检查表。只有在目标组合中编译、运行且通过拒绝用例的样例才标为可运行。示例不能携带凭据、安装机绝对路径或个人内容。

## 3. 拼装台

拼装时分别处理两件事。用户可以只排布界面，或只连接操作。二者通过明确的事件和数据绑定相连。

| 编辑对象 | 用户动作 | 必须检查 |
|---|---|---|
| 页面 | 将 Brick 放进工具栏、主区、侧栏或浮层，切换紧凑、完整、空态、忙碌、错误和只读变体 | 宿主支持的区域、焦点、尺寸、每个实例的状态与卸载回收 |
| 操作 | 选择事件，把输出字段连接到下一步的输入，允许模拟无 UI 的 Service 操作 | 类型、可空、大小、权限范围、目标平台、版本和资源寿命。先支持有序步骤 |
| 执行 | 提供样本输入，逐步查看结果，选择在何处确认、失败停止或重试 | 不自动重试未知结果的写入，不因组件重绘重复提交。取消后丢弃旧回调 |

**操作方式。** 选中 Brick 后点目标槽位，使用上移、下移、换区和移除整理布局。连线时先选择输出字段，再选择兼容的输入，允许断开和重接。所有步骤都能通过键盘完成。当前 [AutoUI 的 Rust 生成器](../../../auto-ui/crates/auto-ui-compiler/src/ui_gen/rust.rs) 对 HTML5 拖放处理器报编译错误，原型的拖拽仅作交互参考。

例如“截图 → 剪贴板 → 笔记 → 通知”。图片交给笔记附件入口，保存成功产生笔记引用，通知只取得完成状态和获准的跳转目标。把图片直接接到仅接受 URL 的下载操作时应就地拒绝，指明双方需要的类型。快查结果写入笔记时还需选定文本字段、来源与目标，不能仅凭两个字符串同型就推断可写。

**v0.6 仅使用虚构样本。** 浏览和预览不读取剪贴板、不截图、不唤起 daemon。内置模板随包带有独立的模拟契约。本机没有提供方时仍能演示，真实可用性保持原状。未来开放真实试用时，由可信宿主按应用、动作、对象逐次核验权限，在写入、安装或对外发送前展示目标与影响。拼装台可代入目标应用的声明做兼容性检查，不能冒用其身份。导入的组合只作为数据，不执行脚本，不继承创建者授权。插件只能使用当前宿主明确提供的接口。

**保存与交换。** 组合草稿保存能力键、操作与版本、Brick 实例及布局、字段映射、所需权限和样本引用。导入时重算兼容性。样本契约缺失时禁用试跑并定位到节点，允许换用其他入口或保留草稿。v0.6 导出有版本的草稿文件。遇到未知格式时保留原稿并给出原因，原型的 `acs-design-sample/1` 只可经显式校验转换或提示不支持。桌面后台工作流、无人值守调度和任意代码执行不在首版范围。

## 4. 信息从哪里来

沿用 [Design 11 §9](11-autoos-capability-system.md#capability-directory) 的发行快照。产品仓维护接口、示例、包和变体，宿主提供版本与能力约束，AutoOS 核验并按版本发布。ACS Studio、设置和官网读取同一批公共事实。本机视图再叠加用户授权与安装状态。文档、注册表和安装结果不能相互冒充。

一个能力可有多个操作、多个提供方和多个 Brick。以“能力键、操作、接口版本、提供方、目标平台与宿主”为单位核验接入方式。UI 变体声明实际导出或标记为示意，关联参数、事件与演示状态。验证记录失效时保留文档，撤下可运行标记。产品已有契约继续生效，本页不引入另一套运行时注册表。

## 5. 原型走查

在工作区用浏览器打开 [acs.html](prototypes/acs.html)，无需构建和联网。图鉴包括 11 项建议能力和已接入的快查。内容为静态样本，引用本地文档需同级检出。它不探测本机，也不计入 [v0.6 正式应用的验收](../roadmaps/autoos-capability-system.md#acs-center)。

1. 在“下载”中暂停、继续或新建示例任务，切换三种形态。比较 Service 的请求结构和 Brick 的组件依赖。
2. 打开“系统设置”的动态库页，再看“软件安装”的静态库页。对照 APE 设计示例，核对各自适用范围。
3. 在拼装台载入“截图收存”。切换变体与分栏，拖动或用箭头把下载插到截图后，观察类型提示和试跑禁用。移除错误节点再模拟运行。
4. 导出组合，清空并重新导入。原型只保存顺序、形态、布局偏好和接口引用。它校验简化的类型与兼容字段，使用内置样本计算结果，未运行真实 Brick 或生成可执行 App。
