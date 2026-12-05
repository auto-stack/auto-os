# AutoOS 设计文档索引

> 本目录承载 auto-os 仓的正式设计文档（架构级 L2 定案）。
> 计划范式与规约见 [AGENTS.md](../../AGENTS.md)；范式设计源见
> auto-lang `docs/design/autoplan-spec-ledger.md`。
> 桌面程序历史设计（Design 23/24/25、桌面协议 v1、应用轨道 21）仍存
> auto-lang `docs/design/autoui/`（成文地与 specs 沉淀地），本仓以跨仓
> 相对路径引用——裁定见 01 §1/§2。

| 编号 | 文档 | 主题 | 状态 |
|---|---|---|---|
| 08 | [Autonix 默认软件与 Install 接入](08-software-installation.md) | [Autonix 发行路线](../roadmaps/autonix-software-install.md) · [AutoMan 安装产品](../../../auto-man/docs/design/auto-install-product.md) | 发行基线由 AutoOS PLAN-088 跟踪 |
| 01 | [stage-b-desktop-migration.md](01-stage-b-desktop-migration.md) | Stage B 桌面域搬迁（auto-lang → auto-os）定案：资产/留架/委托/清障/裁定/验证/拆解 | 定案 2026-09-07（Plan 584）；同日二次裁定修订：shell 四件随迁（新增 §4-P7 路径化批次） |

## v0.6 新方向 RFC（尚未冻结）

| 临时主题 | 文档 | 状态 |
|---|---|---|
| 应用通信 / AutoAI | [通信协议](strategy/auto-app-communication-v0.6.md) | Draft RFC 2026-10-04 |
| 系统级 DevTools | [观察、操作和诊断协议](strategy/system-devtools-v0.6.md) | Draft RFC 2026-10-04 |
| 两项共同分期 | [最小交付、应用依赖与容量](strategy/v0.6-foundations-roadmap.md) | 规划建议 2026-10-04 |
| 桌面组织演进 | [DeskBox 参考分析](strategy/desktop-organization-deskbox-reference.md) | 参考分析+用户裁定 2026-10-15：桌面=app 入口组织面+资料盒子（背书实际目录）；功能细化暂缓，待桌面整理窗口按文启动 plan |

本轮没有分配不可见主力机的全局Plan编号；本文注册提案，不修改既有current-state Specs。

## 操作约定

- [App子模块日常工作流程](strategy/app-submodule-workflow.md)：2026-10-04用户确认；apps为工作入口，v0.6-dev修改，提交/更新gitlink后detached。
