# ACS · AutoOS 系统能力清单与建设路线

r10 · [v0.6 范围](#v06-acs)　|　[设计 11](../design/11-autoos-capability-system.md)　|　[AutoLens 与文字选择](#acs-lens)　|　[ACS Studio 实施计划](#acs-center)　|　[打开原型](../design/prototypes/acs.html)

本页按 **OS Capabilities** 跟踪系统能力。每项分别记录后台 **Service**、可嵌入 UI **Brick** 和实际宿主。服务的部署与调用方式按需选择，详见[术语约定](../design/11-autoos-capability-system.md#os-service)。

**首批 P0 重点（剪贴板 ACS-12、截图 ACS-13、系统日志 ACS-14）已在 AutoOS 宿主侧完成三项交付与 §8.4 联合验收归档**（[PLAN-127](../plans/archive/127-acs-clipboard-service.md) / [PLAN-128](../plans/archive/128-acs-screenshot-service.md) / [PLAN-129](../plans/archive/129-acs-syslog-and-p0-joint.md)，Spark Linux ARM64 全量自动验证通过，Windows AMD64 与 Aunix Wayland 实机桌面分别待目标主机签收）。既有下载对账（ACS-01）与多依赖验证（ACS-02）可继续推进。文件选择、任务视图、通知和提醒列入第二批。

**[AutoLens 路线](#acs-lens)已确定三层分工。** ACS-13 提供截图，ACS-21 从 AutoScape 抽取 Lens Cap，ACS-22 交付独立应用。[AutoUI PLAN-293](../../../auto-ui/docs/plans/archive/293-default-display-text-selection.md)（ACS-20A，框架实现 `f23e505f` / 归档 `e4b0f97f`）已在 Spark Linux ARM64 完成普通显示文字默认可选、块内全选与复制并落盘规范。新增路线不改变下方 v0.6 已承诺范围。

本页记录跨应用接入与优先级。产品仓的路线继续负责产品功能，AutoOS 的计划负责装配与联合验收。ACS 编号仅作路线引用，不占用 Plan 号。未明确决定的项目均为建议。

## 1. 基线与读法

以 [apps.manifest](../../apps.manifest)（AutoOS `c08acdf`）核对产品、接口与宿主。当前 **30 个 active 注册入口，6 个显式 daemon 对象，其中 4 个声明了版本化的 `.fpack/1` 服务接口**。另两个是 Musk、Jade Garden 的产品后端。设置保留独立的历史入口。应用数、daemon 数和系统能力数没有一一对应关系。

| 状态 | 本页采用的证据 |
|---|---|
| 已接入 | 有具体宿主、接口或平台与交付记录。只承认记录中的组合 |
| 部分 | 核心或产品已有实现，跨宿主装配、权限或平台仍有未验部分 |
| 在途 | 已有计划，区分草案与执行。交付条件见原计划 |
| 候选 | 有具体场景和最小试验，未承诺实现 |
| 保留 | 继续由产品、库或平台维护，出现新的共享需求再评估 |

本次为静态核对。组合 gitlink、独立 clone 和已安装制品分别记录，不用本地最新源码替代发行验收。基线举例为 AutoGet `d601ef9`、AutoScape `c53af8d`、Notes `4e3d47e`、Todo `6333ada`、设置 `0b9445f`。Windows 本地交付不自动覆盖 Linux、Web 或所有 Vue、VM、原生组合。

<a id="v06-acs"></a>

### v0.6 交付范围

**确定交付 [ACS-16～18](#acs-center)**，包括版本能力目录、ACS Studio 的图鉴与开发指南、Brick 预览与拼装台。已列入[联合路线](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)，尚待实施与验收。

下表的 **8 项基础能力、3 项跨应用能力** 继续按各自路线提议或既有承诺推进。收录到 Studio 不改变其交付状态，模拟试跑也不能证明对应系统接口已发布。现状见 §2。

| 层次 | 系统能力 | v0.6 最小可验收结果 | 责任方与依赖 |
|---|---|---|---|
| 基础 | 设置 | 修改一项系统偏好，重开仍生效。写入失败保留原值 | auto-os-config、AutoOS，ACS-03 的通用嵌入页可后交 |
| 基础 | 文本输入 | 在两个真实宿主中切换中英文、选词和提交，切换焦点不串输入 | AutoInput、AutoUI，分别验平台输入通道，不强绑桌面直连 |
| 基础 | 剪贴板 | 文本、图片跨应用往返，清空后已保存内容仍可打开 | ACS-12。文件引用按平台单列，历史记录可后交 |
| 基础 | 截图 | 框选后复制或另存，取消不改剪贴板，拒绝时不落盘 | ACS-13。允许平台代办，标注、OCR 和滚动截图可后交 |
| 基础 | 文件选择与打开 | 打开、另存、取消和定位文件，明确访问范围 | AutoUI、Explorer，ACS-06 的分享流程可后交 |
| 基础 | 通知 | 能辨认来源，点击回到原应用，来源缺席时有说明 | Shell [已有通知跳转](../specs/shell/showdesk-ux-polish.md)，ACS-07 的统一任务中心与提醒调度可后交 |
| 基础 | 系统日志 | 按来源与级别筛选，从一次失败找到对应步骤，日志不含业务正文 | ACS-14。先验当前会话，长期存档与导出单验 |
| 基础 | 软件安装与维护 | 在支持平台用真实软件完成安装、查询、升级和卸载，失败后可读回实际状态 | ACS-04、AutoMan 与发行仓，限定已验提供方。嵌入式商店另验 |
| 跨应用 | 下载 | 浏览器发起、中心续管、文件管理器定位，重试不重复落盘 | ACS-01。各入口只操作获准任务 |
| 跨应用 | 笔记 | 截图粘贴后保存重开，Reader 选文可摘录并按书回读 | AutoNotes、Reader、ACS-02。附件导入和笔记接口分验 |
| 跨应用 | 待办与日程 | Notes 创建行动项，Todo 可核对。Calendar 在授权范围内维护日程 | AutoTodo、Notes、Calendar、ACS-02。两种作用域分别验，不默认互通全部数据 |

**平台和取舍。** 8 项基础能力以 Windows 桌面与 Aunix 安装后会话为目标，允许复用平台设施。平台工具可用、应用能调用 Service、宿主能嵌入 Brick 分栏签收。例如通过 COSMIC 工具截图，只能证明相应用户动作，尚不足以发布 AutoOS 截图 API。3 项跨应用能力先按 Windows 确认完整链路，Aunix 随入选应用逐项验收，保留已有 Notes 承诺。资源不足时优先保证基础操作、截图到笔记及出错可诊断，缩小扩展入口范围。

已交付的快查可作为额外示例，保留平台范围。AI、贴图、全局知识搜索、媒体会话、第三方 APE 动态替换和全量 Brick 改名继续各自路线。窗口合成、受管启动、授权、恢复和通信按实际依赖验证，不另计入用户可见的 11 项。

**交付时点。** 沿用 M3/M3.5 已签收范围。[AACE 与 Aunix 交接](../design/strategy/aace-m85-delivery.md)规定 M4～M8 在 Spark 上验证候选，M8.5 再做生产替换。ACS Studio 按目标宿主逐项验收，不能从既有阶段反推新应用已交付。M13 后随正式候选核定支持表。

<a id="acs-16"></a>

### ACS-16 · 版本能力目录

由 AutoOS 生成**逐版本、逐平台**的公开快照。官网展示可交付范围，设置和 ACS Studio 从随包副本读取同样的事实，再叠加当前机器的安装、权限与运行状态。设计依据见[设计 11 §9](../design/11-autoos-capability-system.md#capability-directory)。当前已归档 `v0.6.0-rc1`（[PLAN-116](../plans/archive/116-acs-studio-delivery.md)，11 项能力 / 17 条记录）与刷新后的正式快照 `v0.6.0-rc2`（[PLAN-149](../plans/archive/149-acs-release-catalog-v06-rc2.md) · [PLAN-150](../plans/archive/150-acs-v06-rc2-four-end-sync.md) · [报告](../reports/plan-150.md)，`data_class: "release"`，21 项能力 / 47 条记录），并已完成 **AutoOS / 中英文官网（`auto-lang@adf2edb0db`）/ 系统设置（`ui-desktop --acs-eval-status`）/ ACS Studio（`auto-acs-studio@ec99361d69`）四端字节级同步与对账**；Spark Linux ARM64 实证条目均附真实归档报告 SHA-256，Windows AMD64 与 Aunix Linux AMD64 如实保持 `pending_verification`。

<a id="acs-center"></a>

### ACS Studio · v0.6 交付与实施计划

**ACS-16、ACS-17、ACS-18 已纳入 [v0.6 联合路线](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)**，三个主办仓全部 **8 份正式计划、25 项任务已全部完成并归档**（Spark Linux ARM64 端到端与四端对账已通过独立复审，Windows AMD64 / Aunix Linux AMD64 / KVM ARM64 如实列为待目标平台实机签收，见[联合验收报告](../reports/acs-studio-v06.md)与[预装交付规范](../specs/release/acs-studio-delivery.md)）。独立系统应用 **[ACS Studio](../design/12-acs-capability-center.md)** 由 AutoUI 实现，随系统安装，可从 Launcher 单独打开。[离线原型](../design/prototypes/acs.html) 的 12 个样本只用来走查交互，正式目录逐项对账实际发行组合。

| 路线 | v0.6 须交付 | 验收界限 |
|---|---|---|
| ACS-16 版本能力目录 | 发行快照、设置 → 系统能力、Launcher 搜索和中英文官网独立目录 | 随包离线可查，升级回滚跟随本机。区分平台、安装、权限和健康，浏览不批量启动服务。官网与本机逐项核对 |
| <a id="acs-17"></a>ACS-17 图鉴与接入指南 | 独立应用、按名称或动作搜索、应用和能力互查、API 参考与示例 | 对 Service、静态链接、动态链接、APE、UI Brick 分别展示适用版本与限制。首批核对下载、设置、快查和安装，缺失路径给出原因 |
| <a id="acs-18"></a>ACS-18 Brick 预览与拼装台 | 真实组件的多形态预览、页面排布、事件连线、样本试跑和组合草稿导入导出 | 截图收存、查词写笔记、下载后定位三条样本可重放。错误类型不可运行，取消或撤权中止，试跑不产生真实业务操作 |

<a id="acs-register"></a>

#### 计划登记与实施顺序

| 路线与范围 | 主办仓 | 正式 Plan / 正文 | 直接前置 | 登记状态 | 登记提交 | 任务数 | 下游交付 |
|---|---|---|---|---|---|---:|---|
| ACS-16A 版本目录与发行快照 | auto-os | [PLAN-114](../plans/archive/114-acs-release-catalog.md) | 无 | archived · [报告](../reports/plan-114.md) | [a79f28ed8b](https://github.com/auto-stack/auto-os/commit/a79f28ed8bc6dfc0810729c214466717aff0e028) | 3/3 | 16B、16C、17A 共用快照、校验器、双版本样本和独立预期（已交付） |
| ACS-16B 本机可用性、设置与启动定位 | auto-os | [PLAN-115](../plans/archive/115-acs-local-discovery.md) | [ACS-16A · PLAN-114](../plans/archive/114-acs-release-catalog.md) | archived · [报告](../reports/plan-115.md) | [a79f28ed8b](https://github.com/auto-stack/auto-os/commit/a79f28ed8bc6dfc0810729c214466717aff0e028) | 3/3 | 与 17A 交换导航样本，向 RC 交付只读状态、启动与激活协议（已交付） |
| ACS-16C 中英文官网能力目录 | auto-lang | [PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/archive/1465-acs-website.md) | [ACS-16A · PLAN-114](../plans/archive/114-acs-release-catalog.md) | archived · `auto-lang@d23ececfd3` | [42c6bbcdbb](https://github.com/auto-stack/auto-lang/commit/42c6bbcdbb5618478c9d86666090f3f75cabee07) | 3/3 | 向 RC 交付按版本、平台检索的双语页面和快照一致性检查（已交付） |
| ACS-17A 独立 AutoUI 应用与离线图鉴 | auto-acs-studio | [PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/001-acs-studio-app.md) | [ACS-16A · PLAN-114](../plans/archive/114-acs-release-catalog.md) | archived · `auto-acs-studio@18f8f8c` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 17B 交付独立窗口、离线图鉴与详情入口（已交付） |
| ACS-17B 五种接入指南与可验证示例 | auto-acs-studio | [PLAN-002](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/002-acs-studio-guides.md) | [ACS-17A · PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/001-acs-studio-app.md) | archived · `auto-acs-studio@32190fc` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 18A 交付逐方式验证的示例、组件版本和宿主限制（已交付） |
| ACS-18A 真实 Brick 预览与页面拼装 | auto-acs-studio | [PLAN-003](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/003-acs-studio-bricks.md) | [ACS-17B · PLAN-002](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/002-acs-studio-guides.md) | archived · `auto-acs-studio@34258b7` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 18B 交付下载与快查同窗预览、键盘布局、实例及事件约束（已交付） |
| ACS-18B 事件连线、模拟试跑与草稿交换 | auto-acs-studio | [PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/004-acs-studio-flows.md) | [ACS-18A · PLAN-003](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/003-acs-studio-bricks.md) | archived · `auto-acs-studio@adf35b2` | [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) | 3/3 | 向 RC 交付同版应用、字段校验、模拟试跑、失败停止和草稿往返记录（已交付） |
| ACS-RC 系统预装与 v0.6 联合验收 | auto-os | [PLAN-116](../plans/archive/116-acs-studio-delivery.md) | [ACS-16B · PLAN-115](../plans/archive/115-acs-local-discovery.md)、[ACS-16C · PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/archive/1465-acs-website.md)、[ACS-18B · PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/archive/004-acs-studio-flows.md) | archived · [报告](../reports/plan-116.md) | [ad338c4173](https://github.com/auto-stack/auto-os/commit/ad338c4173d89a7edb5942519c5e51999c7d4a9e) | 4/4 | 已交付 Spark ARM64 预装、路由、四端对账与回滚证据及[联合报告](../reports/acs-studio-v06.md)，交 M13 后多平台签收 |

**并行与交接。** 16A 已交付基础契约、两版测试输入和独立预期，16B、16C、17A 可并行。正式快照留待 RC 核定同版发行证据后生成。16B 与 17A 先交换导航样本，开发时可用测试接收端，RC 必须换成已安装的真实窗口。应用仓按 17A → 17B → 18A → 18B 单写者顺序推进。RC 是三条路线的共同验收，纳入 M13 后冻结版本复验。缺任何一条分支均不得标记完成。按[平台路线](../design/strategy/aace-m85-delivery.md)分别记录 Spark、Windows、Aunix 的实际结果。

**登记约定。** 以主办仓和计划号共同定位。上表保留首次登记提交，交付状态以主办仓正式计划和归档报告为准。详见[跨仓登记表与验收分工](../plans/acs-studio/README.md)。[PLAN-116 r2](../plans/116-acs-studio-delivery.md) 接收 auto-os/PLAN-115、auto-lang/PLAN-1465 和 auto-acs-studio/PLAN-004。

**ACS-19 新项目与已有工程接入**已在产品仓 `auto-acs-studio` 完成落地并归档（`PLAN-005` / `PLAN-006`，已随 [PLAN-150](../plans/archive/150-acs-v06-rc2-four-end-sync.md) 升级 AutoOS 组合 pin 至 `auto-acs-studio@ec99361d69`，Spark Linux ARM64 实测通过生成可编译/可原生启动 AutoUI 工程、保护用户修改的受控合并差异预览、显式授权执行门禁与 `v0.6.0-rc2` 21 项能力目录同步），在 `v0.6.0-rc2` 目录中以 `preview` 收录（`studio-codegen`）；Windows / Aunix 目标宿主实机签收留待后续联合发行推进。

## 2. 已有能力与已规划能力

### 2.1 跨应用领域能力

| 域 · 责任方 | 当前可用面与证据 | 下一项跨应用验收 |
|---|---|---|
| 下载 · AutoGet | **已接入，托管契约已对账**（[PLAN-130](../plans/archive/130-acs-downloads-reconciliation.md)）。[下载中心与组件](../../../auto-get/docs/specs/download-center-and-featurepack.md)、[Explorer/AutoScape 托管](../specs/communication/downloads-featurepack-hosting.md)、[AutoScape 原生前端](../../../auto-scape/docs/specs/browser-downloads.md)共用 `downloads.fpack/1` | ACS-01 已关闭 `ACS-DOWNLOADS-CONTRACT`（默认直提与旧 `/api/handoff/*` 兼容分层明确，Spark Linux ARM64 真实 `downloads-service` 7/7 通过）；超时回退竞态单列 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP` 归 `auto-scape` 跟进 |
| 笔记、摘录与回执 · AutoNotes | **已接入**。[Notes v0](../specs/communication/featurepack-v0.md) 与[产品契约](../../../auto-notes/docs/specs/notes/featurepack-service-and-editor.md)支持 Reader 按书捕获、编辑和回读 | ACS-02 在增加第二项依赖后复测摘录与跳回。旧 `host.credential` 在扩大消费方前核对授权粒度 |
| 工作项、关联与日程 · AutoTodo | **已接入**。[OS-092/094](../specs/communication/work-items-featurepack-hosting.md)、[Notes 行动项](../../../auto-notes/docs/specs/notes/work-items-panel.md)、[Calendar 日程](../../../auto-calendar/docs/specs/calendar/work-items-panel.md) | ACS-02 复测两种作用域、宿主冷启动和断线恢复。提醒只引用工作项，不建另一份待办 |
| 系统设置 · auto-os-config | **已交付模块级协调**（[PLAN-132](../plans/archive/132-acs-settings-reuse.md) · [规范](../specs/shell/acs-settings-reuse.md)），承接[历史入口](../../../auto-os-config/auto/pac.at)与 [OS-096](../plans/archive/096-os-apps-source-cleanup-and-config-backend.md)。`acs.settings/1` 提供字段级 ACL、双轨修订冲突/合并、跨界面刷新与离线维护 | Spark Linux ARM64 已验设置中心与嵌入页多进程双向刷新、冲突提示、未授权拒绝与离线维护；Windows/Aunix 实窗实时联动与通用设置 Brick UI 待目标主机与后续批次签收 |
| 安装、更新与卸载 · AutoMan | **AutoMan 核心与 AutoOS 宿主协调已归档**。[核心与 CLI](../../../auto-man/docs/specs/software/install-provider.md)与[安装界面](../../../auto-man/docs/specs/software/install-ui.md)已交付 `auto.install/1`（006/007/008/010 归档）；AutoOS [PLAN-147](../plans/archive/147-acs-install-entries.md)（`acs.install/1`）已交付三类入口统一协调、目标绑定确认与系统安装器分离。独立 [Auto Store](../../../auto-store/docs/designs/auto-store.md)另行立项 | 按[产品路线](../../../auto-man/docs/roadmaps/auto-install-roadmap.md)与[发行路线](autonix-software-install.md)在目标主机分别签收 Autonix Nix / Windows WinGet+AutoPacs 实装与独立 Auto Store 图形窗口 |
| 离线快查 · AutoLookup | **已接入 · 宿主协调已归档**。[OS-087](../plans/archived/087-system-quick-lookup-featurepack.md)已交付 Windows [快查服务和面板](../specs/communication/quick-lookup-featurepack.md)；AutoOS [PLAN-148](../plans/archive/148-acs-quick-lookup-dual-host.md)（`acs.lookup/1`）已完成 Spark Linux ARM64 离线来源、双宿主选区切换与单源故障隔离验真 | Windows TSF 实机浮窗与 Aunix Wayland 实窗弹窗保持目标主机签收边界 |
| 文字与图像采集 · Lens | **AutoOS 宿主侧已归档（ACS-21A/B/C + ACS-22）**。[PLAN-139](../plans/archive/139-acs-lens-cap-extraction.md) / [PLAN-140](../plans/archive/140-acs-lens-text-handoff.md) / [PLAN-141](../plans/archive/141-acs-lens-image-and-ocr.md) / [PLAN-143](../plans/archive/143-acs-standalone-autolens.md) 已交付 `acs.lens/1`、`acs.lens-handoff/1`、`acs.lens-image/1`、`acs.lens-app/1` 并于 Spark Linux ARM64 实测通过；[AutoScape 044](../../../auto-scape/docs/plans/archive/044-autolens-and-hybrid-vector-memory.md) 改链与独立 `auto-lens` GUI 仓待产品仓推进 | 独立 `auto-lens` 产品仓 GUI 窗口、真实离线 OCR 模型精度样与 Windows/Aunix 实机窗口签收 |
| 贴图、动图与素材引用 · 提供方待定 | **候选，有[设计 09](../design/09-sticker-featurepack.md)**。Windows [Emoji 文本面板](../../../auto-input/docs/specs/autoime/emoji-panel.md)已有产品证据，媒体库另计 | ACS-09 由 AutoInput 与 Chat 验证同一素材原件、离线联想、草稿与接收端播放。插入不自动发送 |
| AI 推理与预算 · AutoAI | **部分**。[客户端、aaid 与管理工具](../../../auto-ai/README.md)已有独立体系。认证材料、预算和模型选择归提供方 | ACS-10 验证编辑器和对话宿主的并发、取消与用量隔离。业务 Agent 编排留在产品内 |

### 2.2 平台能力与基础设施

这些能力也需要长期跟踪。平台接口和会话服务可以直接服务多个产品，按原负责仓演进，按需提供 UI。

| 领域 | 目前的归属和边界 | ACS 需要跟踪的结果 |
|---|---|---|
| 发现、启动、授权与恢复 · 已交付（多依赖协调） | AutoOS 多依赖服务发现与冷启动协调器（[PLAN-131](../plans/archive/131-acs-multi-dependency-discovery.md) · [规范](../specs/shell/acs-multi-dependency-discovery.md)）已扩展 `apps.manifest` 可选 `daemon_deps`（`015-notes`/`016-calendar`/`018-book-reader`）与 `acs.discovery/1` 内核锁/原子标记/健康探活，保留原单依赖应用与 AutoUI [daemon 托管](../../../auto-ui/docs/specs/runtime/featurepack-daemon-hosting.md)兼容 | Spark Linux ARM64 已验三样本应用真实子进程顺序与并发冷启动（每作用域单实例）、可选降级、错版本/错主体/旧或异域实例拒绝、死 PID 换代回收与单依赖兼容；Windows AMD64 原生桌面 GUI 冷启与 `GetExtendedTcpTable` 反查待目标主机签收 |
| 窗口、渲染、输入路由与桌面会话 | AutoUI、AGE 与 AutoOS 的 [RQHost](../specs/shell/rqhost-assembly-and-fidelity.md)、[Windows 验收](../specs/shell/windows-rq-complete-delivery.md)和[常驻小组件](../specs/shell/dashboard.md) | 保留会话协议的高频路径。验宿主退出、焦点归还和资源释放。渲染协商位不逐项列为领域服务 |
| 输入法、候选、符号与个人词库 | AutoInput 独立维护 [Windows](../../../auto-input/docs/specs/autoime/windows-daily-use.md) 与 [Linux Fcitx 5](../../../auto-input/docs/specs/autoime/linux-fcitx5-cosmic.md)。[OS-080](../plans/080-windows-desktop-autoinput-direct.md) 直连为草案 | 独立输入不依赖桌面在线。快查与贴图仅接获准宿主，原始按键与未提交文本不成为通用数据源 |
| 主题、偏好与状态持久化 | AutoUI 正式主题包、[宿主主题策略](../specs/shell/host-theme-policy-and-delivery.md)、[状态文件约定](../specs/shell/state-files.md)及 `acs.settings/1`（[PLAN-132](../plans/archive/132-acs-settings-reuse.md)）显式本地覆盖求值（`default → shared → local_override`）与跨界面通知 | Spark Linux ARM64 已验共享变更刷新未覆盖字段、保留显式覆盖与独立默认；真实多宿主组件/插件窗口实机联动待目标主机签收 |
| 剪贴板 · 已交付（会话策略） | AutoOS 宿主会话剪贴板服务（[PLAN-127](../plans/archive/127-acs-clipboard-service.md) · [规范](../specs/shell/acs-clipboard.md)）已交付类型化错误、多格式单条目、revision 固定、文件引用最小权限、图片接管与默认关闭的会话隔离历史；AutoUI 保留[文本桥](../../../auto-ui/crates/auto-ui-runtime/src/ui/clipboard.rs)和 [Windows 媒体桥](../../../auto-ui/crates/auto-ui-runtime/src/ui/clipboard_native.rs) | Spark Linux ARM64 已验全量单测与真实 `ui-desktop` 端到端往返；Windows AMD64 `CF_HDROP`/`CF_DIBV5` 跨进程媒体互操作与 Aunix 纯 Wayland 实机粘贴待目标主机签收 |
| 显示文字选择 · 已归档（20A + 20B 框架与宿主侧） | [AutoUI PLAN-293](../../../auto-ui/docs/plans/archive/293-default-display-text-selection.md)（ACS-20A）与 [PLAN-297](../../../auto-ui/docs/plans/archive/297-cross-block-and-pickup-text-selection.md)（ACS-20B）框架侧已归档；AutoOS 宿主侧 [PLAN-145](../plans/archive/145-acs-composite-text-surface.md)（`acs.text-surface/1`）已交付共享桌面复合表面、零误触取字与专用引擎隔离 | Spark Linux ARM64 已验 `auto-ui` 原生跨块/取字测试及 `acs.text-surface/1` 全部 10 类检查矩阵；Aunix 纯 Wayland 实机粘贴与各独立产品仓图形窗口目视走查待目标平台签收 |
| 截图 · 已交付（会话服务） | AutoOS 宿主会话截图服务（[PLAN-128](../plans/archive/128-acs-screenshot-service.md) · [规范](../specs/shell/acs-screenshot.md)）已交付多屏混合 DPI/负坐标框选、不可逆遮盖像素合成、ACS-12 复制出口、直接另存/收存 Notes/聊天草稿、取消恢复焦点与失败重选 | Spark Linux ARM64 已验合成双屏帧缓冲与真实 PNG 像素解码及 ACS-12 联动；Windows AMD64 原生桌面快捷键/GDI+DXGI 抓屏与 Aunix Wayland `xdg-desktop-portal` 实机抓屏待目标主机签收 |
| 系统日志 · 已交付（会话服务） | AutoOS 结构化系统日志服务（[PLAN-129](../plans/archive/129-acs-syslog-and-p0-joint.md) · [规范](../specs/shell/acs-syslog.md)）已交付允许字段白名单、宿主强归因、非阻塞限速与环满可用、主体隔离查询、导出前预览及按用户本地轮转，并保留镜像至 [AutoUI 日志环](../../../auto-ui/crates/auto-ui-runtime/src/ui/syslog.rs)与[系统日志查看器](../specs/apps/syslog-app.md) | Spark Linux ARM64 已通过 ACS-14 专项与 §8.4 三项联合验收（无插件）；Windows AMD64 与 Aunix Wayland 实机组合待目标主机签收，资源采样仍归 Monitor |
| 应用通信与自动化 | [通信 RFC](../design/strategy/auto-app-communication-v0.6.md)、[broker 实验](../specs/communication/broker-session.md)和[捕获探针](../specs/communication/capture-inbox-probe.md) | 探针验证的回执语义可参考。产品数据仍由产品持有。CLI、自动化与 Agent 均按实际主体授权 |
| 插件发现、升级、撤销和热更 | [APE](../../../auto-lang/docs/specs/ace-migration/ape-host.md)及各扩展宿主负责。包与扩展点的兼容性独立于业务接口 | ACS-08 只读接入验证。安装插件不默认为任何服务开通访问 |
| 设备与系统管理 | 网络、声音、显示、电源、锁屏、无障碍、系统更新沿[发行设计](../design/08-software-installation.md)与宿主平台落地 | 先区分平台已有能力和 AutoOS 已接入的接口。面向应用优先提供状态或打开系统设置，逐项确认变更授权 |

## 3. 从现有应用提取什么

按注册 ID 逐一审视 30 个入口。下表按建议职责分组，每个入口出现一次。产品仓和启动方式仍以 manifest 为准。候选的前提是有两个真实消费场景，或必须由系统仲裁的资源。

| 当前注册入口 | 建议共享的最小职责 | 留在产品内的部分 |
|---|---|---|
| `os-config`、`028-launcher` | 设置模块与打开设置项、查找并激活应用、默认打开方式。供安装页和文件管理器调用 | 桌面入口布局、设置中心导航与排序 |
| `auto-get`、`auto-scape`、`027-file-manager` | 复用下载服务。从 AutoScape 抽取结构提取与来源描述到 Lens Cap。从 Explorer 提取选择、保存、打开所在目录与授权文件引用 | 浏览器会话、网页选区适配、混合记忆、文件树、历史与下载任务管理各归原主 |
| `015-notes`、`018-book-reader`、`023-realworld` | 笔记接收摘录，Reader 提供可回跳的书内定位，Blog 提供用户确认的草稿或导出动作 | 书库、阅读进度、发布流程和正文存储 |
| `013-todo`、`016-calendar`、`012-clock` | 优先从 Clock 提取定时触发。任务、日程、闹钟都可请求提醒，系统负责时区、休眠补偿和去重 | 待办修订、日历布局、闹钟与计时器界面 |
| `039-syslog`、`025-sys-monitor` | 提取只读诊断摘要和资源采样，为设置与任务详情提供失败原因 | 日志全文、诊断工作台与进程控制 |
| `017-chat`、`auto-musk` | 通知和分享的首批消费者，AI 推理由 AutoAI 提供。Musk 可按授权发布工作区动作 | 会话、收件人、聊天记录、Agent 编排与授权上下文 |
| `jade-garden`、`jade-edit` | 知识条目引用、按来源查询与预览，供快查和笔记使用。编辑器及差异比较先做可嵌入包 | 知识库写入、私有索引与文档会话。产品 daemon 保持原职责 |
| `029-photo-gallery`、`031-paint` | 图像缩略图、预览、裁剪和标注先做库与组件，供 Explorer 和 Notes 试用 | 完整图库、画布和撤销栈。确认存在跨应用缓存压力后再评估共享缓存 |
| `020-music-player`、`030-video-player` | 系统媒体会话、音频焦点、播放键与当前播放视图，先复用平台接口 | 解码、播放列表和媒体库 |
| `auto-term`、`026-database` | 可嵌入终端、数据预览与只读查询视图。跨应用任务执行只考虑具名、受控动作 | 不开放任意命令、任意 SQL 或用户连接资料作为通用服务 |
| `011-calculator`、`024-charts`、`014-weather` | 表达式求值、图表组件、天气小组件供 Launcher、Dashboard 组合。天气跨应用请求确有重复再讨论缓存 | 优先保留库、数据提供方与 UI，暂不新增常驻服务 |
| `036-tetris`、`037-klondike`、`038-minesweeper` | 作为主题、输入与窗口兼容性消费者 | 游戏状态和规则保留在应用内 |
| `auto-lookup` | 离线查询 API、释义面板和选区入口，首批由 Reader 与 AutoInput 消费 | 词典资源发布、来源标注和版本管理 |

清单外的 AutoMan、AutoInput、AutoAI 见 §2。AutoEdit 的编辑、差异比较可按 [Design 38](../../../auto-lang/docs/design/38-autoui-features-and-system-services.md) 走跨宿主复用，独立于 OS 服务化。原看板能力沿 AutoTodo 工作项追踪，避免恢复第二个任务主库。

## 4. 建设顺序与退出条件

路线编号保持稳定，优先级由批次决定。各项按实际依赖推进，基础功能不等待插件与完整通信框架。

### 第一批 · P0 日常操作与故障诊断

| 路线项 · 待立项 | 责任与前置 | 完成时应看到 |
|---|---|---|
| **ACS-12 剪贴板** · P0 · **已归档**（[PLAN-127](../plans/archive/127-acs-clipboard-service.md)） | AutoOS 宿主会话策略（`3772aa5` / [规范](../specs/shell/acs-clipboard.md) / [报告](../reports/plan-127.md)），复用 AutoUI 文本桥 | Spark Linux ARM64 已验类型化错误、多格式与 PNG 接管、清空后 Notes 附件完好、文件引用最小权限、revision 固定防误粘、默认关闭的会话隔离历史、面板故障隔离与无内容审计；Windows AMD64 媒体桥互操作与 Aunix 纯 Wayland 实机粘贴待目标主机签收 |
| **ACS-13 截图** · P0 · **已归档**（[PLAN-128](../plans/archive/128-acs-screenshot-service.md)） | AutoOS 宿主会话服务（`87b53e4` / [规范](../specs/shell/acs-screenshot.md) / [报告](../reports/plan-128.md)），复制出口已接 ACS-12 | Spark Linux ARM64 已验双屏混合 DPI/负坐标框选、不可逆遮盖纯像素 PNG 合成、四类出口（不改剪贴板的直接另存/收存 Notes/草稿与 ACS-12 复制）、取消恢复焦点、拒绝零落盘与失败重选；Windows AMD64 实机抓屏与 Aunix Wayland portal 抓屏待目标主机签收 |
| **ACS-14 系统日志** · P0 · **已归档**（[PLAN-129](../plans/archive/129-acs-syslog-and-p0-joint.md)） | AutoOS 宿主结构化日志服务（`1c800e1` / [规范](../specs/shell/acs-syslog.md) / [报告](../reports/plan-129.md)），接入 ACS-12/13 与 §8.4 联合验收 | Spark Linux ARM64 已验允许字段白名单、宿主归因与 `HostIngest`、非阻塞限速/环满可用、主体隔离查询、导出前预览、按用户本地轮转及 §8.4 无插件联合验收（0 敏感/路径/内容哈希泄露）；Windows AMD64 与 Aunix Wayland 实机组合待目标主机签收 |

先定 ACS-14 的最小事件字段，与 ACS-12 的真实图文往返并行。ACS-13 同步验证选区和取消，再接复制出口。三个基础入口通过后，另验历史面板、截图标注与日志轮转，避免增强功能拖延基础使用。

<a id="acs-lens"></a>

### AutoLens · 先让看得见的文字可以复制

依据[设计 14](../design/14-autolens.md)。**ACS-20A/20B 框架侧已在 AutoUI 归档（[PLAN-293](../../../auto-ui/docs/plans/archive/293-default-display-text-selection.md) / [PLAN-297](../../../auto-ui/docs/plans/archive/297-cross-block-and-pickup-text-selection.md)）；AutoOS 宿主侧 ACS-20B、ACS-21A/B/C 与 ACS-22 均已归档（[PLAN-145](../plans/archive/145-acs-composite-text-surface.md) / [PLAN-139](../plans/archive/139-acs-lens-cap-extraction.md) / [PLAN-140](../plans/archive/140-acs-lens-text-handoff.md) / [PLAN-141](../plans/archive/141-acs-lens-image-and-ocr.md) / [PLAN-143](../plans/archive/143-acs-standalone-autolens.md)，Spark Linux ARM64 端到端通过）。** [框架路线](../../../auto-ui/docs/design/autoui/display-text-selection-roadmap.md)维护默认选择与跨块取字的分工。本页负责系统组合验收。独立 `auto-lens` 产品仓 GUI 与 Windows / Aunix 实机窗口签收待后续推进。图像入口复用 ACS-13，普通复制不需要截图或 Lens。

| 路线与顺序 | 主办仓、前置 | 最小可验收结果 |
|---|---|---|
| <a id="acs-20"></a>**ACS-20A 显示文字选择** | [AutoUI PLAN-293](../../../auto-ui/docs/plans/archive/293-default-display-text-selection.md) · **框架已归档 9/9**（`f23e505f` / [规范](../../../auto-ui/docs/specs/ui/text-selection.md) / [报告](../../../auto-ui/docs/reports/plan-293.md)）。沿用 ACS-12 平台写入路径 | Spark Linux ARM64 已验证非原点/滚动命中、换文失效、默认可选与显式 false、Chromium 147 实机互粘及 RQHost 剪贴板代理；Windows AMD64 / Aunix 纯 Wayland 实机粘贴与 AutoOS 组合联验待签收 |
| **ACS-20B 复合表面与范围** | **框架与 AutoOS 宿主侧已归档**（[AutoUI PLAN-297](../../../auto-ui/docs/plans/archive/297-cross-block-and-pickup-text-selection.md) `8659b40cb` + [AutoOS PLAN-145](../plans/archive/145-acs-composite-text-surface.md) / [规范](../specs/shell/acs-text-surface.md) / [报告](../reports/plan-145.md) / [验真脚本](../../scripts/tests/verify_acs_text_surface.py)）；Aunix 纯 Wayland 实机粘贴与各独立产品仓图形窗口目视走查待目标平台签收 | Spark Linux ARM64 已验 `auto-ui` `text_surface`（10/10）+ `plan297_cross_block_and_pickup`（5/5）及 `acs.text-surface/1` V-01..V-06：复用 `auto_ui_runtime::ui::iced::text_surface` 与 ACS-12 单次复制，通过跨节点阅读顺序（表格 `\t`/跨行 `\n`/重叠去重/全选区有序 `content_rev` 复检）、按钮/菜单/排序表头/窗题/弹窗/提示/通知/Canvas/图表零误触取字与自动恢复、焦点/IME/终端（保留 `Ctrl+Shift+C`）/编辑器/Reader（绝不伪造批注定位）隔离、`PasswordField` fail-closed、虚拟化已回收行剔除、单活动窗口隔离、只读零触盘与 `.corrupt.bak` 隔离（注：`plan297_web_checked_parity` 依赖 `node`，Spark 未装，已在 Windows AMD64 通过） |
| <a id="acs-21"></a>**ACS-21A 抽取 Lens Cap** | **AutoOS 仓侧已归档**（[PLAN-139](../plans/archive/139-acs-lens-cap-extraction.md) / `41fcece` / [规范](../specs/shell/acs-lens-cap.md) / [报告](../reports/plan-139.md) / [验真脚本](../../scripts/tests/verify_acs_lens.py)）；AutoScape 改链共享实现与独立 `auto-lens` 仓交付待产品仓跟进 | Spark Linux ARM64 已对编译后 `ui-desktop` 验过 V-01..V-06：浏览器菜单/MCP/Lens 三通道同输入产出与 044/048 完全一致的标题、多链接、围栏代码块、双语 Top-10 关键词、240 字摘要与 SHA-256 `source_hash`（`live_ocr=false`）；纯提取完全离线、无 UI、零索引写入且隔离环境零触盘；旧 SVG 显式归类为 `derived_svg_card`（XML 1.0 清洗转义与 `0o600` 权限）；InPrivate 与敏感 URL 写前拦截（0 目录/0 文件落盘）；调用方白名单、无内容审计（非法 caller 脱敏）、FIFO/TOCTOU 防护与篡改 `.corrupt.bak` 隔离全部闭环 |
| **ACS-21B 跨应用文字交接** | **AutoOS 仓侧已归档**（[PLAN-140](../plans/archive/140-acs-lens-text-handoff.md) / `06802f8` / [规范](../specs/shell/acs-lens-handoff.md) / [报告](../reports/plan-140.md) / [验真脚本](../../scripts/tests/verify_acs_lens_handoff.py)）；AutoUI/AutoScape/AutoLens/Notes 实窗前端联验待产品仓与目标主机推进 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：`autoui_text` 与 `autoscape_web` 两类来源各只签发 128-bit 一次性选区快照（`reads_prior_window_history=false`）；空选区、TTL/时钟倒退、跨主体、错接收方、撤权、切窗/销毁/修订刷新、跨应用劫持与 InPrivate/密码字段/敏感 URL 全量负例闭环拒绝；已交付快照在源刷新/销毁后字节级不可变；无附件 Notes 纯文字收存（`attachments_count=0`、无定位器诚实 `null` 不伪造回跳、`request_id` 幂等与重开核对）、并发锁与五类篡改 `.corrupt.bak` 隔离全部通过 |
| **ACS-21C 图像与识别** | **AutoOS 仓侧已归档**（[PLAN-141](../plans/archive/141-acs-lens-image-and-ocr.md) / `47cd97c` / [规范](../specs/shell/acs-lens-image.md) / [报告](../reports/plan-141.md) / [验真脚本](../../scripts/tests/verify_acs_lens_image.py)）；真实离线 OCR 模型精度样与 AutoScape/Notes 实仓组合 pin 待后续推进（见 [DEBTS](../plans/DEBTS.md#acs-lens-notes)） | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：真实复用 ACS-13 一次性确认截图授权（双屏混合 DPI `100%+150%`、负坐标与逐像素不可逆遮盖，拒权/取消零落盘零锁）及本地 PNG/WebP 严格校头（支持 26 字节 `VP8L`，严拒 SVG/FIFO/错帧）；缺省 `live_ocr=false` 返回 `ocr_unavailable` 不伪造 OCR 且原图可存；挂接离线 OCR 强制 `offline_only=true` 拒远端上传（`remote_upload_forbidden`），框对齐且避开遮盖区，原识别/校对/批注分离且默认复制原文；Notes 嵌套回执与分步附件提交支持空批注、超时回滚、全载荷 `request_id` 幂等与重开 SHA-256 核验 |
| <a id="acs-22"></a>**ACS-22 独立 AutoLens** | **AutoOS 仓侧已归档**（[PLAN-143](../plans/archive/143-acs-standalone-autolens.md) / `c94a631` / [规范](../specs/shell/acs-lens-app.md) / [报告](../reports/plan-143.md) / [验真脚本](../../scripts/tests/verify_acs_lens_app.py)）；独立 `auto-lens` 产品仓 GUI 窗口与 Windows/Aunix 实机窗口签收待产品仓与目标主机推进 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：Launcher 独立注册（`app_id="auto-lens"`、`requires_autoscape=false`、`global_capture_history=false`）且在 AutoScape 关闭时独立启动；同窗多来源 `select_text`（ACS-21B/21A）、`capture_region`（ACS-21C/ACS-13）与 `open_local_image`（PNG/WebP）三大入口全通；原文/OCR/摘要/校对/批注分离，图像校对与批注撤销同步上游且不改写原文或已提交 Notes；复制真实走 ACS-12 默认永远复制原文；另存原子写 `0o600`（取消零落盘）；Notes 收存文字与图像幂等防重并重开核验 SHA-256；替换项与关闭窗口彻底清理未保存草稿与上游临时文件（零全局历史）；严格 SemVer 升级（`1.0.0→1.1.0`）、失败/不兼容拒绝与无损回滚（`1.1.0→1.0.0`）全部通过 |

**启动与交接。** 先做 20A。AutoUI 修复旧区间错拷、panic 和坐标命中，统一默认选择。AutoOS 用[设置页字段名](../../apps/auto-os-config/auto/src/front/config_editor.at)和[通知正文](../../shell/notification_center.at)验证真实组合，核对实际加载的视图、焦点、换文及跨应用粘贴。21A 可在独立仓冻结兼容样例，21C 不阻塞文字路径。版本目录按 ACS-16 分别核对截图、文字提取、OCR 可用性和应用安装状态，Studio 示例只使用合成输入。

<a id="acs-01"></a>

### 第一批并行项 · 让既有服务可核对

| 路线项 · 状态 | 责任与前置 | 完成时应看到 |
|---|---|---|
| **ACS-01 下载对账** · **已归档**（[PLAN-130](../plans/archive/130-acs-downloads-reconciliation.md)） | AutoOS 主责（`db0aad9` / [托管规格](../specs/communication/downloads-featurepack-hosting.md) / [报告](../reports/plan-130.md) / [升级脚本](../../scripts/fp_provision_downloads_policy.py)），固定组合 `auto-get 0b49579`、`auto-scape c53af8d`、`auto-explorer 62ed98b` | Spark Linux ARM64 已对真实 `downloads-service` 验过 V-01..V-07：浏览器直提与中心同 ID 接续、Explorer 跨主体拒绝、旧策略拒绝+兼容路由+凭据保留热升级、丢回复同 `request_id` 幂等（1 任务 1 文件）、浏览器退出续传、托管严检与策略签发防碰撞；`ACS-DOWNLOADS-CONTRACT` 已关闭，超时回退竞态（结合真实服务落盘与 `auto-scape` 源码核查）单列 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`；Windows WebView2/TCP 表实机保持目标主机边界 |
| **ACS-02 发现与多依赖** · **已归档**（[PLAN-131](../plans/archive/131-acs-multi-dependency-discovery.md)） | AutoOS 主责（`af18286` / [规范](../specs/shell/acs-multi-dependency-discovery.md) / [报告](../reports/plan-131.md) / [验真脚本](../../scripts/tests/verify_acs_discovery_multidep.py)），兼容 AutoUI 原单依赖启动链 | Spark Linux ARM64 已对编译后 `ui-desktop` 与真实 OS HTTP 子进程验过 V-01..V-06：零预启顺序及并发冷启 Notes/Calendar/Reader（内核 `File::try_lock` 保证每作用域单活跃实例 `spawn_count == 1`）、缺可选项降级不拖垮主功能、错版本/错主体/未受管/异域实例明确拒绝、死 PID 陈旧标记回收换代（`generation == 2`）、原单依赖应用（`027-file-manager`/`auto-get`）完全保留、真实 `apps.manifest` 静态审计通过并显式对账 `verify_autotodo_assembly.py` 预启边界；Windows AMD64 原生桌面 GUI 冷启与 `GetExtendedTcpTable` 核验保持目标主机签收边界 |
| **ACS-03 设置复用** · **已归档**（[PLAN-132](../plans/archive/132-acs-settings-reuse.md)） | AutoOS 主责（`7ca5c46` / [规范](../specs/shell/acs-settings-reuse.md) / [报告](../reports/plan-132.md) / [验真脚本](../../scripts/tests/verify_acs_settings.py)），对齐 `auto-os-config` 模块布局与 `state-files.md` 写安全契约 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-07：设置中心（`os-config`）与嵌入页（`018-book-reader`/`auto-term`）读写同一模块双向刷新、同字段冲突精确提示与不交字段锁内合并、未授权/跨模块/私有字段闭环拒绝且零侧信道泄露、被配置产品完全离线时仍可维护允许的本地设置并上线即见、6 进程并发内核锁无损串行、显式本地覆盖保留及损坏态 `.corrupt.bak` 留证；Windows/Aunix 实窗实时重绘保持目标主机签收边界 |

ACS-01 先对照 [OS 签发脚本](../../scripts/fp_provision_downloads_policy.ps1)、[浏览器用例](../../../auto-scape/tests/autoscape_downloads_view.rs)和服务任务回执，确认哪些结果需修改代码。ACS-02 可独立核查[工作项装配检查](../../scripts/tests/verify_autotodo_assembly.py)覆盖的启动方式与真实桌面路径。

<a id="acs-07"></a>

### 第二批 · 增加真实消费者

| 路线项 · 状态 | 责任与前置 | 完成时应看到 |
|---|---|---|
| **ACS-04 安装入口** · **AutoOS 宿主协调已归档**（[PLAN-147](../plans/archive/147-acs-install-entries.md)）；AutoMan 006/007/008/010 已归档 | AutoOS 宿主协调（`88bf74e` / [规范](../specs/shell/acs-install.md) / [报告](../reports/plan-147.md) / [验真脚本](../../scripts/tests/verify_acs_install.py)）对接 `auto.install/1` 与 [088](../plans/archive/088-autonix-software-baseline.md)/[Design 08](../design/08-software-installation.md)；真机 Nix/WinGet/AutoPacs 实装与独立 Auto Store 窗口按目标主机签收 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：CLI/管理窗/嵌入入口共享同一计划、任务、幂等索引与清单；SHA-256 `confirmation_digest` 绑定目标与 `catalog_gen`/`state_token` 防同修订篡改与并发任务冲突；关闭窗口不取消任务且重开权威回读；`drive` 严限 `auto-man`/`desktop-host` 且写入前复核实时目录与归属，失败/取消/中断绝不标已安装；`retry` 仅返新 Plan；`System`/`External` 只读、系统安装器（`SystemInstaller`/`autonix-installer`）全链路分离，错接口/只读调用方零后端触碰 |
| **ACS-05 快查双宿主** · **已归档**（[PLAN-148](../plans/archive/148-acs-quick-lookup-dual-host.md)） | AutoLookup-001 → [OS-087](../specs/communication/quick-lookup-featurepack.md) + AutoOS 宿主协调（`b9ff4a7` / [规范](../specs/shell/acs-lookup.md) / [报告](../reports/plan-148.md) / [验真脚本](../../scripts/tests/verify_acs_lookup.py)） | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：离线词典（`en-zh`/`zh-reference`）与 `autojade` 全离线 provenance、严拒远端查询与未授权管理访问、实时策略与单调 `grant_epoch`、单源故障隔离（`unavailable`/`corrupt`/`timeout` 不拖垮健康源）与 `peer_unverified` 隔离、`018-book-reader` 与 `auto-input` 双宿主隔离/IME 与原始按键拒绝/非抢焦与焦点归还/选区切换及重复完成丢弃零清空、`reveal` 健康与版本严检、16 进程并发 `0o600` 原子落盘与无内容审计；Windows TSF 浮窗与 Aunix Wayland 实窗保持目标主机签收边界 |
| **ACS-06 文件与分享** · **已归档**（[PLAN-133](../plans/archive/133-acs-file-and-share.md)） | AutoOS 主责（`b8a599e` / [规范](../specs/shell/acs-file-and-share.md) / [报告](../reports/plan-133.md) / [验真脚本](../../scripts/tests/verify_acs_fileshare.py)），覆盖 Explorer（`027-file-manager`）、Reader（`018-book-reader`）、AutoScape（`auto-scape`）、Chat（`017-chat`）与 Notes（`015-notes`） | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-07：单/多选与另存仅签发 128-bit CSPRNG 对象引用（`parent_dir_granted == false`，兄弟/父目录与跨主体均拒绝）、Explorer 定位不扩权、取消零落盘零签发、打开方式按目标重签交接、权限过期/时钟倒退与主动撤销闭环拒绝、分享至 Chat/Notes 强制先入待确认草稿（禁止自确认、确认后独立落盘且防重发、取消/过期即清暂存）、全链路防符号链接/TOCTOU 与无内容审计；Windows `IFileDialog` 与 Aunix Wayland `xdg-desktop-portal` 实机弹窗交互保持目标主机签收边界 |
| **ACS-07 任务、通知与提醒** · **宿主能力已归档**（[PLAN-146](../plans/archive/146-acs-notifications-and-tasks.md)）；[Shell 视觉接入已立项](../plans/archive/121-desktop-ux-05-notifications-acs.md) | AutoOS 宿主服务（`25f783e` / [规范](../specs/shell/acs-notifications.md) / [报告](../reports/plan-146.md) / [验真脚本](../../scripts/tests/verify_acs_notifications.py)）已解阻 `PLAN-121` T-03/T-04；Shell UI 联验与自有锁屏随 [PLAN-119](../plans/archive/119-desktop-ux-03-widgets-island.md)/[121](../plans/archive/121-desktop-ux-05-notifications-acs.md)/[122](../plans/archive/122-desktop-ux-06-tray-aunix-session.md) 推进 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：按主体隔离的 `principal\|event_id` 通知与 FIFO 水位、严格防冒充（System/TaskProvider/ReminderProvider/app_id）、面板打开不改未读与 `9+` 角标、筛选清除+单调 `batch_id` 撤销（保留新到消息）、严格零触盘 `no_persist`、重启零重播、锁屏/共享/全屏/分区免打扰抑制与脱敏（恒零抢焦）、`auto-get`/`auto-man` 同局部 ID 任务隔离与不可逆终态单次提醒、授权取消（清通知零取消调用）以及 Clock/Calendar/Todo 提供方 UTC 跨时区/睡眠补偿/稍后/改期/删除零误报 |

### 第三批 · 可替换扩展与更多领域

| 路线项 · 状态 | 责任与前置 | 完成时应看到 |
|---|---|---|
| **ACS-08 APE 只读样板** · **已归档**（[PLAN-134](../plans/archive/134-acs-ape-readonly-sample.md)） | AutoOS 主责（`8495e04` / [规范](../specs/shell/acs-ape-readonly-sample.md) / [报告](../reports/plan-134.md) / [验真脚本](../../scripts/tests/verify_acs_ape_sample.py)），对齐 AutoScape、APE `ui.status/v1` 与 ACS-01 最小授权边界 | Spark Linux ARM64 已对编译后 `ui-desktop` 验过 V-01..V-06：五重权限交集严格收口（`ui.render` 不隐式读数、未授权/未识别与写代办全拒绝、零凭据/URL/路径/任务明细泄露）、内置面板与可选状态项同主体活动计数实时一致、热更增权滞留待批/回滚拒已撤版本/撤权/崩溃隔离/全局禁用与服务重启后零陈旧回调、禁用全部插件内置下载 100% 正常，并完成独立进程开关插件实测对照（Plugins ON 较 OFF `VmRSS +572~576 KiB`、单次受检渲染 `avg 9.0~18.1 us`）；Windows/Aunix AutoScape 原生状态栏与真实 `.apepkg` 运行时加载保持目标主机签收边界 |
| **ACS-09 贴图与共享素材** · **已归档**（[PLAN-135](../plans/archive/135-acs-stickers-and-shared-media.md)） | AutoOS 主责（`5bc808c` / [规范](../specs/shell/acs-stickers.md) / [报告](../reports/plan-135.md) / [验真脚本](../../scripts/tests/verify_acs_stickers.py)），按 [Design 09](../design/09-sticker-featurepack.md) 切分独立文本 Emoji 与共享贴图库并复用 [ACS-06](../specs/shell/acs-file-and-share.md) 对象引用与先入草稿契约 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：离线文本 Emoji 完全独立于贴图服务且一次提交复合 Unicode（ZWJ `👨‍👩‍👧‍👦` / 肤色 `👍🏽`）；共享贴图库实校验 `GIF87a/GIF89a` 动画帧与 PNG/WebP 原字节去重保存、默认离线（`online_search_enabled == false`）按个人收藏与常用优先；输入「晚安」`>= 500ms` 本地离线联想并在改草稿/换会话/按 `Esc` 后闭环失效（`association_stale`）；`auto-input` 与 `017-chat` 经 ACS-06 共用同一原件（`parent_dir_granted == false`），入草稿不自动发送、支持撤销清暂存、源引用撤销后用户确认发送接收方仍校验原 SHA-256 与 2 帧动画可播放；不支持目标可显式导出原始 `.gif`（取消零落盘）；Windows/Aunix 实窗输入法浮层与聊天动图播放器保持目标主机签收边界 |
| **ACS-10 AI 与授权搜索** · **已归档**（[PLAN-136](../plans/archive/136-acs-ai-and-authorized-search.md)） | AutoOS 主责（`ce096c3` / [规范](../specs/shell/acs-search-ai.md) / [报告](../reports/plan-136.md) / [验真脚本](../../scripts/tests/verify_acs_search_ai.py)），覆盖 AutoAI、Launcher、Notes、Jade 与各数据提供方分来源查询 | Spark Linux ARM64 已对编译后 `ui-desktop` 多进程验过 V-01..V-06：分来源提供方写入白名单与 `(caller, source_id)` + `SourceShared/PrincipalScoped` 双层鉴权、默认纯本地查询零上传（尝试上传审计并拒绝 `local_upload_forbidden`）、撤权同步清除对应缓存（`purged_cache_entries` 归零）、AI 默认关闭（`ai_not_enabled`）须显式启用、流式输出随时可取消并即时退还预留配额且满足 `used + reserved + remaining == limit` 严格守恒、全量持久化不变量校验与 `.corrupt.bak` 留证；Windows/Aunix 实窗 Launcher/AutoAI 渲染与外部推理后端保持目标主机签收边界 |
| **ACS-11 媒体与文档输出** · **已归档**（[PLAN-137](../plans/archive/137-acs-media-focus-and-print-output.md)） | AutoOS 主责（`4975ae8` / [规范](../specs/shell/acs-media-and-print.md) / [报告](../reports/plan-137.md) / [双轨验真脚本](../../scripts/tests/verify_acs_media_print.py)），拆分为媒体焦点（`acs.media-focus/1`）与纯库预览/平台打印队列（`acs.print-output/1`）两项独立验收 | Spark Linux ARM64 已对编译后 `ui-desktop` 完成两项独立验收：（1）`--track media`（M-01..M-04）：Music/Video 单焦点仲裁与按需释放（`release_focus`）、媒体键仅作用于当前持焦点会话（背景会话零副作用）、仅拔出活跃输出设备时安全暂停保进度且换设备/恢复后无损续播；（2）`--track print`（P-01..P-04）：图片与文档预览先走纯库零队列副作用、作业强绑定 `owner_principal` 与同载荷幂等去重、严格假脱机状态机且 `outcome_unknown` 永不自动二次打印（`unknown_outcome_no_auto_reprint`，仅用户显式确认可关联重打）；Windows SMTC/MPRIS 硬件按键与实体 CUPS/Windows Spooler 纸张驱动保持目标主机签收边界 |

**后备需求**包括跨应用拖放、归档解压、备份恢复与同步、受管账号和凭据、离线资源及无障碍辅助。先验证平台接口、敏感数据范围和第二个真实调用者。只需系统选择器或进程内算法时直接复用。跨设备同步须另有冲突与删除恢复设计，不能从本地共享直接推导。

<a id="acs-15"></a>

### 横向迁移 · Brick 命名

**ACS-15 Brick 命名迁移** · [术语已定](../design/11-autoos-capability-system.md#brick) · **已关闭（AutoOS 仓侧 [PLAN-138](../plans/archive/138-acs-brick-naming-migration.md) / `b0e65f1` + 全部 5/5 组产品仓迁移归档：`notes-brick` [PLAN-152](../plans/archive/152-acs15-notes-brick-pilot.md) / [报告](../reports/plan-152.md)、`download-brick` [PLAN-154](../plans/archive/154-acs15-download-brick-pilot.md) / [报告](../reports/plan-154.md)、`todo-brick` [PLAN-155](../plans/archive/155-acs15-todo-brick-pilot.md) / [报告](../reports/plan-155.md)、`install-brick` + `lookup-brick` [PLAN-156](../plans/archive/156-acs15-install-and-lookup-brick-closeout.md) / [报告](../reports/plan-156.md) / [规范](../specs/shell/acs-brick-migration.md) / [验真脚本](../../scripts/tests/verify_acs_brick_migration.py)，叠加首版统一的 `sticker-brick` [PLAN-135](../plans/archive/135-acs-stickers-and-shared-media.md) 完成 6/6 收口）**。本仓已完成 6 组 Brick 规范表与新旧别名桥接（`acs.brick-migration/1`、`pending_external_product_repos == []`）、`scripts/brick_provision_downloads_policy.py` 跨平台转发入口（6 份旧 `fp_provision_*` 脚本完整保留）及全仓兼容与禁 `.brick/*` 自动化门禁；5/5 组产品仓均已完成零破坏迁移、兼容复核与组合 pin/宿主适配更新（Spark Linux ARM64 端到端验真通过；Windows AMD64 实机 TSF/WinGet/WebView2 与 Aunix 纯 Wayland 实窗保持目标主机签收边界）。

| 现有 UI 包 | 对外名称 · 规范包名 | 提供方 → 消费方 | 必须保住的行为 |
|---|---|---|---|
| [notesfp](../../../auto-notes/src/front/components/package.at) *(已迁 `notes-brick` · [PLAN-152](../plans/archive/152-acs15-notes-brick-pilot.md))* | Notes Brick · `notes-brick` | AutoNotes (`88289d9`) → Reader (`1618841`) | 编辑、保存与按书回读，同一摘录不重复创建（旧别名 `notesfp`/`FpNoteEditor`/`fp_host` 与 `notes.fpack/1` 兼容保留） |
| [downloadsfp](../../../auto-get/src/front/components/package.at) *(已迁 `download-brick` · [PLAN-154](../plans/archive/154-acs15-download-brick-pilot.md))* | Download Brick · `download-brick` | AutoGet (`8159d54`) → Explorer (`4980c46`)、AutoScape、ACS Studio (`712780b`) | 提交、进度和定位文件；旧别名 `downloadsfp`/`FpDownload*` 与 `downloads.fpack/1` 兼容保留，AutoScape 原生客户端继续访问同一任务 |
| [workitemsfp](../../../auto-todo/src/front/components/package.at) *(已迁 `todo-brick` · [PLAN-155](../plans/archive/155-acs15-todo-brick-pilot.md))* | Todo Brick · `todo-brick` | AutoTodo (`962805e`) → Notes (`bba32d0`)、Calendar (`2baf180`) | 行动项和日程两种视图均可用，权限范围不变（旧别名 `workitemsfp`/`FpWorkItemsPanel`/`FpScheduleTasksPanel` 与 `work-items.fpack/1` 兼容保留） |
| [installfp](../../../auto-man/apps/install-ui/src/front/components/pac.at) *(已迁 `install-brick` · [PLAN-156](../plans/archive/156-acs15-install-and-lookup-brick-closeout.md))* | Install Brick · `install-brick` | AutoMan (`f7d7108`) → 嵌入宿主（AutoOS `acs_install`） | 搜索、只读权限和安装确认不变（旧别名 `installfp`/`FpInstallSearch` 与 `auto.install/1` 兼容保留，宿主同时接受 `install-brick` 与 `installfp` 调用方） |
| [lookupfp](../../../auto-lookup/src/front/components/package.at) *(已迁 `lookup-brick` · [PLAN-156](../plans/archive/156-acs15-install-and-lookup-brick-closeout.md))* | Lookup Brick · `lookup-brick` | AutoLookup (`50607ab`) → Reader、AutoInput、ACS Studio (`712780b`)、AutoOS `lookup-panel` | 选区、释义和来源一致，面板关闭后恢复焦点（旧别名 `lookupfp`/`FpLookupPanel*`、`lookupfp_dir`/`lookupfp_panel_sha256` 与 `quick-lookup.fpack/1` 兼容保留） |

1. **术语与入口。** 本仓设计、路线及 ACS Studio 原型采用 Brick。后续由 AutoUI、AutoLang 同步框架术语，各产品仓更新在用文档、示例和显示文案。Sticker Brick 优先在首次发行前统一。既有路径迁移时同步修订入链，保留归档原文与旧名检索。
2. **包和导出。** 先用 Reader 验证 pac 包名、依赖别名、组件导入、锁文件与生成代码，再推广到其他组合。表中包名尚未发布。替换 `Fp*` 时按实际职责命名，保留按钮、行等 Widget 的粒度。优先让新旧入口引用同一实现。若工具链无法兼容别名，按成组固定版本切换并保留上一组合的回退路径。
3. **服务与工具。** 盘点 `*.fpack/1`、`notes-fpack`、`/api/fp/`、环境键、签发脚本、托管检查和测试夹具。现行协议继续兼容，服务接口独立演进，不引入 `.brick/1`。快查继续识别已交付的 `quick-lookup.fpack/1`。脚本更名先保留旧调用入口。
4. **验收与退场。** 各产品按独立 clone 流程交付，AutoOS 最后更新组合 pin。逐组核对旧版和新版宿主、Vue 与 VM 以及适用的原生路径，验证权限拒绝、升级与回滚。全仓复查旧词及缩写，每个残留都能归入兼容接口或历史记录。活跃 UI 名称与示例均完成迁移后关闭该项。

## 5. 维护办法

1. **发生变化时更新。** 新消费者、版本拒绝策略、平台准入、提供方更换或退役时，由对应 Plan 更新本页状态与证据。每轮发行复核未覆盖平台，按“能力 × 宿主 × 平台 × 版本”记录，避免一个入口通过就整域标绿。
2. **只跟踪跨仓结果。** 领域接口、组件版本、测试和制品在所属仓维护。组合按 [App 工作流程](../design/strategy/app-submodule-workflow.md)消费固定提交。已知缺陷与验证缺口进入 [DEBTS](../plans/DEBTS.md)。候选落地时再按主改面仓取号。
3. **共同验收。** 每条交付附调用方、版本或摘要、授权范围、冷启动与恢复、负例和可复跑入口。读写类核对真实存储与回执，纯 UI 核对焦点、卸载与实例隔离。至少记录冷启动和首次结果耗时、空闲资源、失败与重复副作用数。性能阈值由首批对照实测确定。
4. **与版本路线衔接。** 按 [v0.6 跨仓影响表](../../../auto-lang/docs/v06-plan-impact-2026-12-13.md)和[版本路线](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md)交接实际宿主、原生依赖和调用样本。M6 关注互操作，M8 在 Spark 复验候选、M8.5 验生产替换，M13 再对接 IPC。ACS 不重排其里程碑。
5. **停止或降级。** 试验证明只有静态复用价值时保留组件或库。平台服务已满足需求时保留薄适配器。替换旧服务前确认数据迁移、旧调用兼容、任务交接和回滚。没有可验证收益时不扩展到更多宿主。
