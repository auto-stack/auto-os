# Autonix 默认软件与 Install 发行集成

**发行设计 · 2026-12-05**

AutoMan 维护 `auto install`、图形 App、Install FeaturePack 和各宿主适配的产品设计。AutoOS 负责桌面调用方身份与 Launcher、设置入口装配，发行仓负责 Live 和安装目标的软件组合。 [AutoMan 产品设计](../../../auto-man/docs/design/auto-install-product.md) · [AutoMan 交付路线](../../../auto-man/docs/roadmaps/auto-install-roadmap.md)

## 2.1 ISO 默认软件组合

ISO 默认组合的门槛是：安装后能联网、输入中英文、处理常见文件、编辑文本和维护系统。多数用户第一天需要的能力直接提供；体积大、面向特定职业、版本依赖明显或依赖额外硬件的能力交给 Install。默认组合同时进入安装目标，不能只在 Live 会话里出现。

| 能力 | 默认选择 | 范围与约束 |
|---|---|---|
| 桌面与设置 | COSMIC 桌面、Launcher、显示/网络/声音设置、锁屏与通知 | AutoOS 会话在 M3 单独替换 |
| 浏览网页 | Firefox | 默认一个浏览器；其他选择进入 Install |
| 文件与文本 | COSMIC Files、Terminal、Edit；Neovim 的 vim/nvim | 图形文本编辑与终端编辑各有入口；保留原 nano 救援用途和用户 init |
| 阅读与媒体 | COSMIC Reader、Player、Screenshot；补齐图片查看和图形解压 | 先验证已有能力；图片缺口首选 Loupe，Files 不能图形解压 ZIP 时以 File Roller 单一补位，不堆叠同类替代品 |
| 中文使用 | Noto 中英文字体；Fcitx5 + 中文拼音组件 | 实测输入、提交、关闭重开；锁屏密码输入与桌面 IME 隔离另验；AutoIME Linux 未准入前不替代 |
| CLI 基础 | Git、curl/wget、ripgrep、fd、jq、file、which、tree、less、zip/unzip、常见 tar/gzip/bzip2/xz/zstd | 已由系统提供的命令不重复包装，目标普通用户 PATH 可用 |
| 连接与诊断 | OpenSSH、iproute2、iputils、lsof、psmisc、btop及已有日志/磁盘工具 | 当前开发镜像沿用普通用户安装密码SSH、root禁止的策略；不固定IP |
| 系统基础 | Nix、已批准 nix-ld 默认、网络/证书/字体/运行依赖、更新恢复工具 | 不以完整开发工具链作为运行普通应用的前提 |
| Install 入口 | “软件与环境”入口及必需运行组件 | S1准入后进入默认组合；S0不冒充已有客户端。Live 的 Install AutoOS 是系统安装器，两者分开 |

Auto 应用通过 Linux 准入及各产品验收后，按稳定能力/应用 ID 逐个替换当前可用程序。公共 GTK/Qt 库或单个 GNOME 应用不等于 GNOME 桌面；不启用 GNOME/KDE 会话来补齐软件。

现有应用来源以[锁定 nixpkgs 的 COSMIC 模块](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de1/nixos/modules/services/desktop-managers/cosmic.nix)为准；包在闭包中存在不等于功能已通过，S0仍要实际验证查看、播放、解压和输入。

保留无障碍能力，屏幕阅读器默认关闭，由用户明确启用并保留选择。区分 Orca 已安装与已启用，不复制开发者 home 到 ISO，也不在每次登录时强制覆盖需要无障碍功能的用户。VMware 开发组合继续禁系统挂起、保留锁屏；真机/设备电源策略独立验收。

## 清单与发行接入

发行仓的机器可读软件组合及Nix映射同时被Live/target装配和软件清单导出消费，不在文档、模块、Install页面分别手写包列表。S0交付预装清单及只读入口；S1才接用户安装；S2增加套件/项目环境状态。尚未支持的目录项不能显示为可安装或安装成功。

服务安装和服务启用是两个动作。随应用交付的后端沿用桌面按需启动和 `GET /api/health` 约定。开机常驻、系统级权限、账号登录或防火墙规则由 AutoOS 通过宿主能力接入，分别显示已安装、已启用与运行状态。首版服务验收覆盖应用配套后端。 [AutoOS daemon 约定](../../AGENTS.md#3-app-仓结构约定)

Autonix 实装用 Nix 用户 profile 验收。系统组件与服务变更由 AutoOS 和发行仓按 NixOS 代际管理。发行配置迁移到 Auto 表达的前置是 Auto→Nix 的实际交付。 [发行集成路线](../roadmaps/autonix-software-install.md)

首批发行基础由 [AutoOS PLAN-088](../plans/088-autonix-software-baseline.md)承接。AutoMan 的安装 CLI、图形界面和 WinGet 计划见[跨仓编号映射](../../../auto-man/docs/roadmaps/auto-install-roadmap.md#首批计划与交接)。
