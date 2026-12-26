# AutoOS

**用 Auto 构建桌面、应用与工作环境。**

中文 · [English](README.en.md)

AutoOS 是 [Auto](https://github.com/auto-stack/auto-lang) 语言生态的桌面与系统产品。
它把窗口管理、应用、配置、终端和 AI 工作工具组织在同一个环境中，逐步走向
**AI + Lang + OS**：让知识、任务与工具形成连贯、可理解、可掌控的工作体验。

当前主要形态是 **OS over OS**：在已有操作系统中运行一个虚拟桌面，与宿主桌面
并行，复用宿主的内核、驱动和系统服务。下一阶段将推进基于 Linux 的独立发行版，
复用同一套桌面与应用架构。完整发行版仍在规划中。

![AutoOS 浅色虚拟桌面，包含应用图标、任务栏与常驻小组件](docs/images/readme/desktop-light.png)

**v0.6 应用组合**：`apps.manifest` 承担运行注册，git submodule 固定产品源码版本。
本仓组合 21 个独立产品仓与 3 个已有应用入口；来源、固定 SHA 和基线范围见
[`docs/reports/v0.6-app-import.json`](docs/reports/v0.6-app-import.json)。教学 Demo 保留在
auto-lang，独立产品组合不要求与展示 Demo 一一对应。

**v0.6 系统能力**　[ACS Studio](docs/design/12-acs-capability-center.md) 将作为独立 AutoUI 系统应用交付。通过版本目录查找能力、了解接入方式、预览和拼装 Brick。实施范围与验收见 [ACS-16～18](docs/roadmaps/autoos-capability-system.md#acs-center)。

**AutoLens 建设路线**　[三层架构设计](docs/design/14-autolens.md)将系统截图、Lens 采集能力与独立应用分开。AutoUI 先统一显示文字的选择与复制。见 [ACS-20～22](docs/roadmaps/autoos-capability-system.md#acs-lens) 和[选区检查报告](docs/reports/autolens-selection-audit.md)。

*真实虚拟桌面截图，2026-10-01。截图中的应用内容为演示状态；[截图来源](docs/images/readme/SOURCES.md)。*

## 虚拟桌面

AutoOS 在一个宿主窗口中容纳多个应用窗口，提供统一的桌面体验：

- **窗口与工作区**：聚焦、拖拽、缩放、最小化、切换工作区，以及多窗口布局。
- **启动与切换**：桌面图标、应用启动器、任务栏与快捷入口。
- **桌面表面**：深浅主题、壁纸、通知中心和桌面设置。
- **常驻小组件**：应用通过 `view mini` 提供可交互的小视图，与主窗口共享状态；
  桌面可为支持的应用孵化会话，再升格为完整窗口。

![AutoOS 深色启动器，展示应用入口与分类](docs/images/readme/launcher-dark.png)

![AutoOS 多窗口工作布局，左侧编辑器、右侧待办与日历](docs/images/readme/productivity-dark.png)

桌面与应用界面由 AutoUI 描述，提供 Vue/Web 和 iced/Desktop 运行路径。
一致性以布局、交互和主题为目标；各应用的接入范围、平台能力与文本渲染仍有差异。

## 架构

**桌面 Shell 负责窗口语义，宿主负责渲染与合成。** 窗口管理器本身是一个
AutoUI 特权应用（**WM-as-App**），窗口边框、任务栏、启动器等桌面表面用 Auto
编写。宿主处理输入、渲染、会话与平台接入，使桌面体验可以随宿主演进而复用。

```mermaid
flowchart TB
    apps["系统应用与工作工具"]
    shell["AutoOS Shell · 窗口 / 工作区 / 任务栏 / 小组件"]
    ui["AutoUI · 组件 / 状态 / 事件 / 主题"]
    runtime["AutoLang · VM / 转译 / AppSession / 渲染协议"]
    host["宿主 · 渲染 / 合成 / 输入 / 平台适配"]
    current["当前：宿主操作系统中的虚拟桌面"]
    linux["规划：Linux 原生合成宿主与独立发行版"]
    services["共享配置 / 应用后端 / AI 服务"]
    apps --> ui
    shell --> ui
    apps <--> services
    ui --> runtime --> host
    host --> current
    host -.-> linux
```

| 层次 | 职责与归属 |
|---|---|
| 产品与桌面 | 本仓 `shell/`、桌面应用、画廊、应用集成清单和产品文档 |
| 语言与框架 | `auto-lang` 的编译器、AutoVM、AutoUI、代码生成、会话和渲染/合成基础设施 |
| 应用与服务 | 独立项目及本仓应用；按需使用共享配置、终端引擎、AI 服务或自己的后端 |
| 平台适配 | 当前复用宿主的窗口系统、进程、文件与设备能力；Linux 原生宿主是后续方向 |

**执行方式与显示方式分层。** AutoVM 支撑解释运行与开发迭代，a2r 支撑 Auto →
Rust 的原生编译路径。应用可按接入方式以子树嵌入或通过 RenderQueue/桌面端点
连接合成宿主。当前 [apps.manifest](apps.manifest) 的 10 个条目均声明
`launch: vm`；原生生成与跨进程协议已有基础，但不能据此认定所有应用都已完成原生集成。

**应用按清单组装。** `apps.manifest` 是伞形应用清单，桌面还会发现 `apps/` 中
带 `pac.at` 的应用。独立仓通常以兄弟检出接入，也可由 submodule 承载（如
`apps/auto-kanban`）；相同 id 去重，容器中的检出优先。展示名来自应用的
`pac.at`（`title` / `title_zh`）。有独立后端的应用可声明 daemon 依赖，桌面
在启动前探测健康状态，并按配置拉起后端、注入连接地址。

详见 [桌面迁移与职责边界](docs/design/01-stage-b-desktop-migration.md)、
[虚拟桌面架构](https://github.com/auto-stack/auto-lang/blob/master/docs/design/autoui/virtual-desktop.md)
与 [当前应用启动约定](docs/specs/shell/desktop-app-launch.md)。

## Apps

桌面既包含系统工具，也接入独立的工作应用。下表对应当前 `apps.manifest`；
具体功能与成熟度以各项目说明和验证结果为准。

### 既有与系统应用

| 应用 | 用途 | 源码 |
| Kanban（`kanban`，已退役） | 已迁入 `013-todo`（PLAN-092）；独立仓 [auto-kanban](https://github.com/auto-stack/auto-kanban) 仅保留历史源码 |
| AutoMusk（`auto-musk`） | Coding Agent、开发与计划工作台 | [auto-musk](https://github.com/auto-stack/auto-musk) |
| Jade Garden（`jade-garden`） | 知识库、笔记与知识工作 | [auto-down](https://github.com/auto-stack/auto-down)，`jade-garden/front/auto/` |
| AutoTerm（`auto-term`） | 桌面终端，接入进程内终端引擎 | [auto-term](https://github.com/auto-stack/auto-term)，`app/` |
| AutoJade（`jade-edit`） | AutoDown 文档编辑器 | [auto-jade](https://github.com/auto-stack/auto-jade) |
| System Log（`039-syslog`） | 查看桌面宿主的系统日志 | [apps/auto-syslog](apps/auto-syslog) |

### 独立产品仓

独立产品组合（具体 Git SHA、来源快照和旧基线范围见
[`docs/reports/v0.6-app-import.json`](docs/reports/v0.6-app-import.json)）：

| 应用 | 产品仓 | AutoOS 路径 | 端口 |
|---|---|---|---|
| 计算器 | [auto-calc](https://github.com/auto-stack/auto-calc) | `apps/auto-calc` | 17810 |
| 时钟 | [auto-clock](https://github.com/auto-stack/auto-clock) | `apps/auto-clock` | 17812 |
| 待办 | [auto-todo](https://github.com/auto-stack/auto-todo) | `apps/auto-todo` | 17814 / 17815 |
| 天气 | [auto-weather](https://github.com/auto-stack/auto-weather) | `apps/auto-weather` | 17816 |
| 便笺 | [auto-notes](https://github.com/auto-stack/auto-notes) | `apps/auto-notes` | 17818 / 17819 |
| 日历 | [auto-calendar](https://github.com/auto-stack/auto-calendar) | `apps/auto-calendar` | 17820 |
| 聊天 | [auto-chat](https://github.com/auto-stack/auto-chat) | `apps/auto-chat` | 17822 / 17823 |
| 图书阅读器 | [auto-reader](https://github.com/auto-stack/auto-reader) | `apps/auto-reader` | 17824 / 17825 |
| 博客与文章社区 | [auto-blog](https://github.com/auto-stack/auto-blog) | `apps/auto-blog` | 17826 / 17827 |
| 视频播放器 | [auto-video](https://github.com/auto-stack/auto-video) | `apps/auto-video` | 17828 / 17829 |
| 音乐播放器 | [auto-music](https://github.com/auto-stack/auto-music) | `apps/auto-music` | 17830 / 17831 |
| 图库与图片查看器 | [auto-photos](https://github.com/auto-stack/auto-photos) | `apps/auto-photos` | 17832 / 17833 |
| 画板 | [auto-paint](https://github.com/auto-stack/auto-paint) | `apps/auto-paint` | 17834 |
| 系统监视器 | [auto-monitor](https://github.com/auto-stack/auto-monitor) | `apps/auto-monitor` | 17836 / 17837 |
| 数据库管理工具 | [auto-database](https://github.com/auto-stack/auto-database) | `apps/auto-database` | 17838 |
| 文件与资源浏览器 | [auto-explorer](https://github.com/auto-stack/auto-explorer) | `apps/auto-explorer` | 17840 / 17841 |
| 通用启动器 | [auto-launcher](https://github.com/auto-stack/auto-launcher) | `apps/auto-launcher` | 17842 |
| 俄罗斯方块 | [auto-tetris](https://github.com/auto-stack/auto-tetris) | `apps/auto-tetris` | 17844 / 17845 |
| 纸牌接龙 | [auto-solitaire](https://github.com/auto-stack/auto-solitaire) | `apps/auto-solitaire` | 17846 / 17847 |
| 扫雷 | [auto-minesweeper](https://github.com/auto-stack/auto-minesweeper) | `apps/auto-minesweeper` | 17848 |
| 下载中心 | [auto-get](https://github.com/auto-stack/auto-get) | `apps/auto-get` | 17852 / 17853 / 17854 |
| 图表工坊 | [auto-charts](https://github.com/auto-stack/auto-charts) | `apps/auto-charts` | 17850 |
| AutoScape 浏览器 | [auto-scape](https://github.com/auto-stack/auto-scape) | `apps/auto-scape` | — |
| 快查 | [auto-lookup](https://github.com/auto-stack/auto-lookup) | `../auto-lookup` | 17856 / 17857 |
| ACS Studio | [auto-acs-studio](https://github.com/auto-stack/auto-acs-studio) | `apps/auto-acs-studio` | 17860 / 17861 |

### AutoTodo 工作项工作台

AutoTodo 的多视图工作台、两类看板迁移和嵌入面板已进入产品规划。
系统托管、旧入口迁移及独立 Kanban 退役见 [PLAN-092](docs/plans/archive/092-autotodo-assembly-and-kanban-retirement.md)。

### 文件浏览器优化计划

截至 2026-12-25，[auto-explorer 的 PLAN-011 至 017](https://github.com/auto-stack/auto-explorer/blob/main/docs/ROADMAP.md) 已全部归档。[PLAN-013 双文件面板](https://github.com/auto-stack/auto-explorer/blob/main/docs/plans/archive/013-dual-pane.md) 已交付，PLAN-017 完成了后续方向评估。应用仓的[独立全套回归](https://github.com/auto-stack/auto-explorer/blob/main/docs/ROADMAP.md#独立全套回归)已满足执行条件，结果待确认。AutoOS 负责组合版本与桌面集成验证。

### 下载中心装配

Windows 桌面使用 AutoGet 子模块固定的发布版本。用
`pwsh -File scripts/install-autoget-release.ps1 -ReleaseDir <AutoGet 发布件目录>`
校验并安装下载服务及桌面 API 客户端，然后用 `pwsh -File scripts/fp_provision_downloads_policy.ps1`
为当前用户签发下载中心与文件管理器各自的访问凭据。文件管理器默认可下载到
`%USERPROFILE%/Downloads` 及其子目录，下载中心自己的任务默认保存到其中的
`AutoGet`。从桌面启动后，下载中心可按 Explorer 来源查看这些任务。

Windows 上可用 `pwsh -File apps/auto-scape/scripts/build-auto-os.ps1` 构建 AutoScape，再从桌面启动器打开。构建依赖和本机镜像参数见 [AutoScape](https://github.com/auto-stack/auto-scape#autoos-application)。

已有看板、终端、配置分别固定在 `apps/auto-kanban`、`apps/auto-term`、`apps/auto-os-config`。
终端的实际应用根为 `apps/auto-term/app`，配置为 `apps/auto-os-config/auto`，通过 manifest 保留启动 ID。
系统日志 `apps/auto-syslog` 保留为 OS 内部组件。四大主力 app 沿既有外部接入配置，
不在此次旧基线导入中迁移或改名；其中旧 Jade 配置仍待完整 v0.5 基线恢复后对齐。

### 检出与验证

```sh
git clone --branch main --recurse-submodules https://github.com/auto-stack/auto-os.git
cd auto-os
python scripts/verify-app-links.py
```

已有检出使用 `main` 作为日常开发分支，并运行 `git submodule update --init --recursive`。
不要以 `--remote` 更新代替固定版本初始化；组合更新应先发布产品提交再提交 gitlink。
产品仓保留 `v0.6-dev` 和 `source-sync` 作为历史引用；新的日常开发统一使用 `main`。
子模块默认 detached HEAD 是 Git 的正常固定版本检出，修改前先进入对应 app 并快进 `main`，不在 detached HEAD 上留未记录工作。

### 桌面入口

Windows：设置 `AUTO_LANG_ROOT` 为实际 AutoLang 检出，运行 `scripts/desktop.ps1 -Track vue`
或 `scripts/desktop.ps1 -Track iced`。Git Bash/Linux 使用 `scripts/desktop.sh vue|iced`。
两轨主根固定为本仓 `apps/`，manifest 提供嵌套应用根及外部应用，画廊保持原入口。
使用 `-DryRun` / `--dry-run` 可核对路径。不会以 examples/ui 的教学副本优先覆盖产品。

本轮交付仓库/源码组合接线，不表示新产品能力、合并后的全部业务功能或 21 项双端 UI 已验收。
应用所需后端、媒体库、AutoDown 引擎及原生 exe 的准备方式见各仓 README。

桌面还包括容器发现的 [系统监视器](apps/auto-monitor)、
[UI 画廊](ui-gallery) 与 [组件画廊](widgets-gallery)，并通过启动入口接入
[设置中心 auto-os-config](https://github.com/auto-stack/auto-os-config)。
设置中心组织应用、角色、技能与模型等共享配置。
[AutoShell](https://github.com/auto-stack/auto-shell) 提供结构化命令与 Auto 脚本能力，
属于相关工具生态，与桌面 Shell、AutoTerm 各有职责。

画廊中的文件管理、待办、日历、媒体等示例也是应用孵化与框架验证的载体；
示例出现在桌面或截图中，不等于已成为完整交付的系统应用。

## 下一阶段：Linux 发行版

下一版的重要方向是把 AutoOS 从宿主中的虚拟桌面推进为 **Linux 上的原生桌面与
独立发行版**：复用 Linux 内核、驱动和必要系统服务，由 AutoOS 提供桌面外壳、
应用与工作环境。这承接 **Language as OS（LaOS）** 的理念——用 Auto 组织系统
部件，让运行环境适配不同平台。

已有起点是 **Smithay 合成宿主 Stage 1**：嵌套合成循环、纹理呈现和桌面首帧已
完成早期验证。它证明宿主接缝可以继续向 Linux 演进，完整 Linux 桌面会话与
发行版仍需后续建设。

基于 NixOS 26.05 和 COSMIC 的 Aunix 品牌候选已完成 VMware 引导和空盘安装验收。
三套主题和发行素材可供后续 AutoOS 会话复用。 [OS-093 交付记录](docs/plans/archive/093-aunix-branding.md)
· [发行路线](https://github.com/auto-stack/auto-os-distro/blob/main/ROADMAP.md)

| 工作方向 | 下一阶段需要推进的内容 |
|---|---|
| 原生桌面会话 | 在 Linux 合成宿主复用桌面 Shell，完善窗口、输入和显示接入 |
| 应用与生态兼容 | 完善 AutoUI 原生应用接入，推进 Wayland/X11 客户端的窗口与输入集成 |
| 系统与服务集成 | 梳理启动、配置、终端、AI 服务和应用后端的 Linux 部署与生命周期 |
| 发行与维护 | 确定基础系统、依赖与打包方式，逐步形成可复现镜像、安装与升级流程 |
| 使用质量 | 继续完善桌面交互、应用稳定性和 Web/桌面一致性，验证实际使用场景 |

正式发行的基础配置、支持范围和发布日期由后续计划确定。当前原生宿主路线采用 Smithay。
OpenHarmony 集成与自有内核属于更长期方向。

参考 [Linux 宿主当前进展](https://github.com/auto-stack/auto-lang/blob/master/docs/specs/auto-cosmic/project.md)
与 [AutoOS 历史和展望](https://github.com/auto-stack/auto-lang/blob/master/website/zh/articles/autoos-history.md)。

## 开发与启动

本仓是产品集成仓。语言SDK与桌面入口载体在 `auto-lang`，UI实现/工具在
`auto-ui`，CLI在 `auto-man`。源码开发时将这三仓按原目录名放在同一父目录，
再准备对应特性的依赖（例如 `auto-down`）和应用仓；后端、媒体与终端等能力
仍需各项目的运行依赖。脚本不会从PATH或语言仓旧target选择CLI。

Windows PowerShell（在本仓根目录）：

```powershell
# 原生虚拟桌面（iced / VM）
./scripts/desktop.ps1 -Track iced

# Web 虚拟桌面（Vue，脚本默认轨道）
./scripts/desktop.ps1 -Track vue

# 只检查依赖路径与启动命令
./scripts/desktop.ps1 -Track iced -DryRun
```

Bash 入口：

```bash
bash scripts/desktop.sh iced
bash scripts/desktop.sh vue
bash scripts/desktop.sh iced --dry-run
```

源码模式默认从Man/UI（iced再加语言宿主）依次构建，使用各仓自己的Cargo
配置和 `--locked`，统一输出到 `<OS根>/.auto/desktop-runtime/target`。
构建失败立即停止，成功后缺少所需exe也拒绝启动，不运行旧target中的程序。
`-BuildRoot` / `--build-root`（或 `AUTO_DESKTOP_BUILD_ROOT`）可指定专用输出根；
`-LangRoot/-UiRoot/-ManRoot`（Bash对应 `--lang-root/--ui-root/--man-root`）
优先于 `AUTO_LANG_ROOT/AUTO_UI_ROOT/AUTO_MAN_ROOT`，再找OS兄弟、主检出。
显式错误根立即报错；源码三仓必须同级且保留仓目录名，以符合Cargo相对依赖。

已有一组构建产物时可跳过构建：

```powershell
./scripts/desktop.ps1 -Track iced -CandidateDir D:/autostack/.verify/desktop/bin
```

```bash
bash scripts/desktop.sh iced --candidate-dir D:/autostack/.verify/desktop/bin
```

候选目录平铺 `ui_desktop.exe`、`auto.exe`、`auto-ui-tool.exe`（非Windows去掉
`.exe`）；iced不要求源码检出，Vue仍需语言仓 `examples/desktop-host` 项目，
且只要求auto和tool。CandidateDir与BuildRoot互斥。脚本显式把
`AUTO_UI_TOOL_BIN`指向本轮工具；统一邻接布局使rqhost/进程外shell的CLI查找
命中同组auto。`-DryRun`同样支持候选模式，只打印，不创建目录/构建/启动。

候选模式只选择可执行文件，不生成安装包、核验三仓版本或补齐资源；使用者
须提供匹配版本和完整运行资源。脚本测试通过也不代表真实桌面首帧或app交互
已验收。显式mpv配置保持；退出时恢复调用者环境与目录，不修改系统PATH。

启动合同见[desktop-bootstrap](docs/specs/shell/desktop-bootstrap.md)。

这些是开发启动入口，Bash 脚本的存在不代表 Linux 发行版已经交付。
`auto-lang` 定位顺序为 `AUTO_LANG_ROOT` → 兄弟目录 `../auto-lang` →
`D:/autostack/auto-lang`。不使用 junction/symlink。若需要 Kanban 的本地
submodule 检出，可在主检出运行 `git submodule update --init apps/auto-kanban`。

## 仓库与文档

```text
auto-os/
├── shell/               # AutoUI 桌面表面与窗口管理界面
├── apps/                # 本仓桌面应用与应用 submodule
├── apps.manifest        # 伞形应用与启动/后端声明
├── assets/              # 深浅主题图标及其他桌面资源
├── ui-gallery/          # UI 示例与应用孵化画廊
├── widgets-gallery/     # 组件文档画廊
├── scripts/             # 桌面启动与工程工具
└── docs/                # 设计、模块规范、计划与截图
```

- [设计索引](docs/design/00-intro.md) · [模块规范](docs/specs) · [桌面程序台账](docs/plans/autos-desktop-program.md)
- [B类应用基本能力总跟踪表](docs/plans/b-apps-basic-capabilities.md)：九个应用的独立计划、基础门及 A 类等待 Nix＋COSMIC 的共同前置
- [应用产品化调研资料库](docs/research/apps/README.md)：下一版应用组合、竞品与开源实现、设计取舍和实现路线（初期研究，2026-10-22）
- [窗口与桌面小组件](docs/specs/shell/dashboard.md) · [桌面图标](docs/specs/shell/showdesk-icons.md) · [壁纸](docs/specs/shell/showdesk-wallpaper.md)
- [图标生成工具](scripts/slice_icons.py)：修改图标源图后生成切片；`python scripts/slice_icons.py --verify` 校验资产
- [工程协作规约](AGENTS.md)：auto-plan 流程、跨仓解析与 worktree 安全规则
- [Auto Lang 网站介绍源码](https://github.com/auto-stack/auto-lang/tree/master/website/zh/autoos) · [Auto Lang v0.5 说明与后续展望](https://github.com/auto-stack/auto-lang/blob/master/website/docs/releases/v0.5.md)
