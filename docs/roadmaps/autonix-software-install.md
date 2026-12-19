# Autonix 默认软件与 Install 发行集成路线

**2026-12-05 · 发行规划**

[AutoMan 安装路线](../../../auto-man/docs/roadmaps/auto-install-roadmap.md)是安装 CLI、图形 App 与 Install Brick、平台适配和后续套件的交付总表。这里记录 Autonix 的镜像装配与验证。 [默认软件设计](../design/08-software-installation.md)

| 发行工作 | 前置与验收 |
|---|---|
| **S0 默认软件基线** | [AutoOS PLAN-088](../plans/088-autonix-software-baseline.md)交付 Live/target 同源软件组合、中文输入、生成清单和新 ISO。用空白磁盘安装并断开 ISO，实测日常软件、重开和锁屏输入。状态为草案。 |
| **S1 Nix 用户安装** | [AutoMan PLAN-006](../../../auto-man/docs/plans/006-install-cli-and-nix-provider.md)消费 088 的测试环境与真实清单。系统预装项保持系统管理，Nix 用户安装通过实际代际回读。 |
| **S1 COSMIC 图形接入** | [AutoMan PLAN-007](../../../auto-man/docs/plans/007-install-app-and-featurepack.md)在 [AutoOS PLAN-062](../plans/062-linux-native-rqhost-admission.md)准入后联验原生 App 和嵌入入口。首次集成使用 COSMIC 系统菜单中的独立窗口。 |
| **后续发行集成** | 开发套件、签名 Auto 制品、服务与配置恢复按 AutoMan 路线供给。官方索引、原生 CLI 和官网目录见 [AutoPacs 官方制品发布计划](../../../auto-pacs/docs/roadmaps/auto-pacs-roadmap.md)。AutoOS 和发行仓各自验收系统服务、驱动、GPU 及 Auto→Nix 配置。 |

ISO 与硬盘安装结果按镜像身份回填现有发行验证。M1 安装、更新和系统回退按发行仓路线分别取证。 [发行版路线](https://github.com/auto-stack/auto-os-distro/blob/main/ROADMAP.md)

原 AutoOS 089～091 的迁移结果见[AutoMan 首批计划与交接](../../../auto-man/docs/roadmaps/auto-install-roadmap.md#首批计划与交接)。
