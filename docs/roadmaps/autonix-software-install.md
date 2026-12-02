# auto-install 跨平台路线与 Autonix 默认软件

**2026-12-02 · 产品设计 r3 · 规划，不代表功能已交付。**

细化[软件安装设计 r4](../design/08-software-installation.md)，其中 Autonix 发行线承接已有 M1～M4。S0～S4是软件能力交付批次，不新增发行里程碑或长期分支。当前发行源码为 [auto-os-distro/main](https://github.com/auto-stack/auto-os-distro)，已整合NixOS + COSMIC预览及开发默认；原M1安装/更新/回退全量门槛仍开放。

## 1. 最终体验

在 Windows、Autonix 和后续宿主，独立 auto-install App 与宿主内的 FeaturePack 共用界面和任务。每个平台用自己的包管理器验证并单独记录可用能力。

Autonix 第一次从安装好的系统启动，就能联网、输入中英文、浏览网页、查看图片/PDF、编辑文本、播放基础媒体、压缩解压和维护系统。Install以Launcher搜索安装为主、轻量管理页为辅；按名称或用途搜索、查看详情并提交操作，管理页查看已安装及任务。Rust/Python AI套件在S2交付后可直接开始工作，不必逐个查包名或先手写Nix。

ISO以一个默认实现覆盖每类基础能力。完整编译工具链、大型办公/创作软件、GPU AI、容器及数据库按需选择。Auto应用及Install客户端通过Linux准入和自身功能验收后进入默认组合，不把开发仓或Windows运行结果当成可预装Linux应用。

## 2. 批次与完成门槛

| 批次 | 交付 | 必须观察到的结果 | 依赖/归属 | 状态 |
|---|---|---|---|---|
| **S0 默认软件基线** | 单源软件清单、Live/target装配、中文输入、只读清单入口、新预览ISO | 真实软件功能及锁屏密码输入可用；镜像/target/payload清单身份一致；可选SDK不进ISO | distro主改面，M1组合增强；不等待PLAN-062 | 已立项 [PLAN-088](../plans/088-autonix-software-baseline.md)，drafting 0/9 |
| **S1-L Autonix 单应用** | 搜索面板/详情、已安装/任务页，同一核心/API及Nix用户适配 | 安装/更新/卸载、预装系统管理；键鼠同路；关闭视图不取消任务，重开/失败/外部变化状态真实 | 089 的 Nix 实装门依赖 088，090 的 Linux 联验依赖 089 及 PLAN-062；M4功能提前试做 | 已立项 [089后台](../plans/089-install-nix-user-backend.md) / [090界面](../plans/090-install-launcher-and-manager.md)，均drafting |
| **S1-W Windows 单应用** | WinGet 用户级安装、Windows App 与宿主内的同版 FeaturePack | 普通账户安装、运行、升级、卸载；跨入口回读与权限拒绝可复现 | 依赖公共契约和组件，不以 ISO、062 或 Linux GUI 为前置 | [091](../plans/091-auto-install-windows-winget.md)，drafting |
| **S2 工作环境套件** | Rust、Python、Python AI CPU；Auto SDK待Linux工具准入后接入 | Rust项目编译/测试及sccache；Python环境重开；AI import/CPU运算/notebook；共享成员和卸载保数据 | S1目录/任务/状态契约，M4 | 待立项，按环境拆Plan |
| **S3 Auto 应用制品** | 签名静态索引、真实Release制品、AutoMan激活/升级/回退、Launcher及后端 | 无源码/编译器机器安装Kanban；失败恢复旧版并读原画板；验签/下载/并发负例通过 | auto-man制品核心、产品发布及Linux准入；保留设计r1验收，服务M2/M4 | 待立项，可与S2并行 |
| **S4 配置恢复与扩展** | 导出/恢复选择、Auto配置入口、系统服务/驱动、GPU AI及更多环境 | 干净机器恢复组合；版本/锁可追溯；系统、服务、用户数据边界明确；GPU实算 | M3 Auto→Nix；各后台状态/恢复及额外硬件准入 | 待立项，按能力拆Plan |

S0不交付可写Install；先让机器可用，并提供后续Install可消费的真实基线。S1不能用网页mock、SSH脚本截图或静态软件卡片代替目标系统中的原生安装入口。S3不能以AutoMan源码依赖管理命令代替签名预编译应用安装。

S1原生界面依赖受阻时，可以先实现/验证同一核心的CLI/API，界面验收仍pending。S2环境构建与S3制品核心可在消费方可运行时并行，不要求所有环境完成后才能安装首个Auto应用。

### 首批计划及交付顺序

| 计划 | 交付边界 | 前置与当前入口 |
|---|---|---|
| [088 r3](../plans/088-autonix-software-baseline.md) | ISO基础软件、生成清单、只读入口；补齐搜索元数据，不提供写安装 | 当前可先执行T-01来源/空间/映射盘点，0/9 |
| [089 r2](../plans/089-install-nix-user-backend.md) | AutoOS的Nix用户适配、计划/任务/对账、共享库与JSON CLI；不做界面或Auto制品核心 | 消费088实际清单；可先做有界接口/代际验证，0/9 |
| [090 r2](../plans/090-install-launcher-and-manager.md) | 独立原生Install搜索/详情、已安装/任务，消费089；为未来桌面Launcher复用留同源入口 | 共享 App/FeaturePack 可先开发；Autonix 实机签收依赖088/089及062，0/9 |
| [091 r1](../plans/091-auto-install-windows-winget.md) | Windows x64 WinGet 适配、独立 App 与宿主内嵌入验证 | 后端盘点与样本调查可先行；双入口联验需 089 公共契约和 090 同版组件 |

macOS、其他 Linux 发行版分别建立适配计划。每条线先选定 OS/架构、包管理器和可写范围，再交付原生 App 和嵌入入口，验证安装、升级、卸载、外部项保护及中断回读。开发套件也按平台分别验收。

Autonix 客户端在COSMIC中独立运行，不等待自有桌面/合成器，也不接管COSMIC的全局Launcher。首版只交付搜索、已安装和任务；开发环境页随S2出现。排行榜/评论/推荐流/账号体系不进入首批。

## 3. 软件组合

| 组合 | 软件/能力 | 处置 |
|---|---|---|
| ISO基础桌面 | COSMIC及Files/Terminal/Edit/Reader/Player/Screenshot，Firefox、Neovim，图片查看和图形解压 | PLAN-088先盘点锁定闭包；仅补真实缺口，不重复安装同类程序 |
| ISO输入与维护 | 中英文字体、Fcitx5拼音、基础CLI/网络/诊断；已批准SSH、Bash、nix-ld、电源策略 | PLAN-088；不复制用户home/密码，Orca默认关闭但保留无障碍选择 |
| 可选应用 | 未预装Helix首候选；其他IDE/浏览器、密码管理器、AI CLI等 | S1；最终支持列表由实际适配验证，不以本表宣称已支持 |
| 优先套件 | Rust、Python、Python AI CPU，随后Auto SDK | S2；实际可用环境，模型权重和用户凭据另行处理 |
| 后续套件 | Web、容器、数据库、办公、创作、游戏、GPU AI | S2/S4按频率、硬件和服务影响拆分，不给全目录统一承诺日期 |

确切基础软件和分类理由见设计§2.1～2.2；运行规范在实现通过后由发行仓docs/specs维护。本文是交付路线，不与可执行清单竞争为包列表事实源。

## 4. 配置与状态演进

1. **S0 单源装配**：发行清单/Nix映射驱动系统包与清单导出；Live安装器、分区工具和临时权限不进target。
2. **S1 用户选择**：Autonix 应用使用 Nix 用户 profile，Windows 使用 WinGet 的用户范围；页面回读真实包身份，区分系统管理、用户和外部安装项。
3. **S2 套件与项目**：版本化套件定义/选择与项目环境分开。项目固定输入；移除套件不误删其他显式选择或项目数据。
4. **S3 原生激活**：AutoMan记录Auto包实际版本，用户数据保持私有可变。Nix与Auto包不共用一个虚假的全局原子事务状态。
5. **S4 Auto入口**：用户继续通过Install操作；可导出的产品选择用Auto表达并生成后台输入。生成失败不应用半成品，恢复仍回读各后台真实状态。

## 5. 各仓职责与缺口

| 仓库 | 当前基础 | 后续缺口/准入 |
|---|---|---|
| auto-os | 主导Plan、设计、Launcher/daemon约定 | 089宿主适配/产品任务，090搜索/管理；同一核心供CLI/UI，不把目标设计当运行事实 |
| auto-os-distro | main=989f015，COSMIC模块、payload、ISO脚本和默认项门 | S0组合/中文输入/清单；后续Nix用户适配装配，再后才接系统服务变更 |
| auto-install（拟独立产品仓） | 沿用现有 FeaturePack 组件及托管约定 | 同版独立 App 和可嵌入组件；AutoOS 交付宿主接入与平台分派，distro 负责 Linux 装配 |
| auto-man | 管理CLI、锁/解析/工具编排 | S3 Auto制品验签/事务/持久激活；S1不拿配置文件安装冒充应用安装，不在框架硬编码Nix产品规则 |
| auto-ui及产品仓 | Rust/RQHost与现有应用代码 | PLAN-062的真实Linux运行/输入/保存/重开/打包；每个页面/应用各自验收 |
| 产品发布端 | 各仓源码与独立产品身份 | 固定目标真实制品、后端/数据兼容、官方签名索引；无源码安装为硬门 |

本轮只设计和立首计划，未修改其他仓代码或组合gitlink。S0不把未交付的AutoUI或AutoMan制品能力变成隐含前置；S1～S4也不能跳过各自准入门。

## 6. 执行纪律

用户已确认 Launcher 式交互及跨平台 App/FeaturePack。本轮修订 088～090，把 Windows 091 纳入首批；均drafting，没有执行代码、创建实施树或构建。后续S2～S4的编号与时间表仍待实际前置就绪后立项，不预分配。沿用main、短期Plan分支、里程碑和不可移动标签，不为S0～S4建长期分支。

S0的新镜像/硬盘安装证据可以按身份映射回M1已有V/AC，不自动勾完更新/系统回退等剩余项。S1早期试用不等于M4完成，M4仍负责正式发布与维护/恢复的一致体验。

参考：[发行版路线](https://github.com/auto-stack/auto-os-distro/blob/main/ROADMAP.md)、[ISO规范](https://github.com/auto-stack/auto-os-distro/blob/main/docs/specs/iso-build.md)、[Nix profile](https://nix.dev/manual/nix/2.34/command-ref/new-cli/nix3-profile)、[Nix开发环境](https://nix.dev/manual/nix/2.26/command-ref/new-cli/nix3-develop)。
