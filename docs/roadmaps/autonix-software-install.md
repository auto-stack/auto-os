# Autonix 默认软件与 Install 路线图

**2026-12-02 · 产品设计 r1 · 规划，不代表功能已交付。**

细化[软件安装设计 r2](../design/08-software-installation.md)，承接已有发行版M1～M4。S0～S4是软件能力交付批次，不新增发行里程碑或长期分支。当前发行源码为 [auto-os-distro/main](https://github.com/auto-stack/auto-os-distro)，已整合NixOS + COSMIC预览及开发默认；原M1安装/更新/回退全量门槛仍开放。

## 1. 最终体验

第一次从安装好的系统启动，就能联网、输入中英文、浏览网页、查看图片/PDF、编辑文本、播放基础媒体、压缩解压和维护系统。用户打开Install，按“应用”或“开发与工作环境”选择额外能力；装好Rust或Python AI套件后可开始工作，不必逐个查包名或先手写Nix。

ISO以一个默认实现覆盖每类基础能力。完整编译工具链、大型办公/创作软件、GPU AI、容器及数据库按需选择。Auto应用及Install客户端通过Linux准入和自身功能验收后进入默认组合，不把开发仓或Windows运行结果当成可预装Linux应用。

## 2. 批次与完成门槛

| 批次 | 交付 | 必须观察到的结果 | 依赖/归属 | 状态 |
|---|---|---|---|---|
| **S0 默认软件基线** | 单源软件清单、Live/target装配、中文输入、只读清单入口、新预览ISO | 真实软件功能及锁屏密码输入可用；镜像/target/payload清单身份一致；可选SDK不进ISO | distro主改面，M1组合增强；不等待PLAN-062 | 已立项 [PLAN-088](../plans/088-autonix-software-baseline.md)，drafting 0/9 |
| **S1 Install 单应用** | “软件与环境”页面、同一核心/API、一个Nix用户安装适配 | 真实安装/卸载未预装软件；预装项显示系统管理；失败、重开、外部改动后状态真实 | PLAN-062 Linux客户端准入；AutoMan核心/适配有实际接口；M4功能可提前试做 | 待立项 |
| **S2 工作环境套件** | Rust、Python、Python AI CPU；Auto SDK待Linux工具准入后接入 | Rust项目编译/测试及sccache；Python环境重开；AI import/CPU运算/notebook；共享成员和卸载保数据 | S1目录/任务/状态契约，M4 | 待立项，按环境拆Plan |
| **S3 Auto 应用制品** | 签名静态索引、真实Release制品、AutoMan激活/升级/回退、Launcher及后端 | 无源码/编译器机器安装Kanban；失败恢复旧版并读原画板；验签/下载/并发负例通过 | auto-man制品核心、产品发布及Linux准入；保留设计r1验收，服务M2/M4 | 待立项，可与S2并行 |
| **S4 配置恢复与扩展** | 导出/恢复选择、Auto配置入口、系统服务/驱动、GPU AI及更多环境 | 干净机器恢复组合；版本/锁可追溯；系统、服务、用户数据边界明确；GPU实算 | M3 Auto→Nix；各后台状态/恢复及额外硬件准入 | 待立项，按能力拆Plan |

S0不交付可写Install；先让机器可用，并提供后续Install可消费的真实基线。S1不能用网页mock、SSH脚本截图或静态软件卡片代替目标系统中的原生安装入口。S3不能以AutoMan源码依赖管理命令代替签名预编译应用安装。

S1原生界面依赖受阻时，可以先实现/验证同一核心的CLI/API，界面验收仍pending。S2环境构建与S3制品核心可在消费方可运行时并行，不要求所有环境完成后才能安装首个Auto应用。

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
2. **S1 用户选择**：应用使用Nix用户profile；页面回读真实包身份，区分系统管理、用户和外部安装项。
3. **S2 套件与项目**：版本化套件定义/选择与项目环境分开。项目固定输入；移除套件不误删其他显式选择或项目数据。
4. **S3 原生激活**：AutoMan记录Auto包实际版本，用户数据保持私有可变。Nix与Auto包不共用一个虚假的全局原子事务状态。
5. **S4 Auto入口**：用户继续通过Install操作；可导出的产品选择用Auto表达并生成后台输入。生成失败不应用半成品，恢复仍回读各后台真实状态。

## 5. 各仓职责与缺口

| 仓库 | 当前基础 | 后续缺口/准入 |
|---|---|---|
| auto-os | 主导Plan、设计、Launcher/daemon约定 | Install页面与状态；真实实现后沉淀规范，不把目标设计当运行事实 |
| auto-os-distro | main=989f015，COSMIC模块、payload、ISO脚本和默认项门 | S0组合/中文输入/清单；后续Nix用户适配装配，再后才接系统服务变更 |
| auto-man | 管理CLI、锁/解析/工具编排 | 适配接口、Auto制品验签/事务/持久状态、CLI/UI同源；正式立项前确认实际owner并复用源码 |
| auto-ui及产品仓 | Rust/RQHost与现有应用代码 | PLAN-062的真实Linux运行/输入/保存/重开/打包；每个页面/应用各自验收 |
| 产品发布端 | 各仓源码与独立产品身份 | 固定目标真实制品、后端/数据兼容、官方签名索引；无源码安装为硬门 |

本轮只设计和立首计划，未修改其他仓代码或组合gitlink。S0不把未交付的AutoUI或AutoMan制品能力变成隐含前置；S1～S4也不能跳过各自准入门。

## 6. 执行纪律

本轮仅建立PLAN-088；后续编号、工作树和时间表在前置能力可复用时重新立项，不预分配。沿用main、短期Plan分支、里程碑和不可移动标签，不为S0～S4建长期分支。

S0的新镜像/硬盘安装证据可以按身份映射回M1已有V/AC，不自动勾完更新/系统回退等剩余项。S1早期试用不等于M4完成，M4仍负责正式发布与维护/恢复的一致体验。

参考：[发行版路线](https://github.com/auto-stack/auto-os-distro/blob/main/ROADMAP.md)、[ISO规范](https://github.com/auto-stack/auto-os-distro/blob/main/docs/specs/iso-build.md)、[Nix profile](https://nix.dev/manual/nix/2.34/command-ref/new-cli/nix3-profile)、[Nix开发环境](https://nix.dev/manual/nix/2.26/command-ref/new-cli/nix3-develop)。
