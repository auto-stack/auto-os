# AutoOS 设计文档索引

> 本目录承载 auto-os 仓的正式设计文档（架构级 L2 定案）。
> 计划范式与规约见 [AGENTS.md](../../AGENTS.md)；范式设计源见
> auto-lang `docs/design/autoplan-spec-ledger.md`。
> 桌面程序历史设计（Design 23/24/25、桌面协议 v1、应用轨道 21）仍存
> auto-lang `docs/design/autoui/`（成文地与 specs 沉淀地），本仓以跨仓
> 相对路径引用——裁定见 01 §1/§2。

**2026-12-24 · [AACE 与 Aunix 交接路线](strategy/aace-m85-delivery.md)**　M4～M8 只在 Spark 原生开发签收，M8.5-B、D 分别验证 KVM ARM64 和 VMware x64 来宾，E 统一替换。

| 编号 | 文档 | 主题 | 状态 |
|---|---|---|---|
| 18 | [AutoKernel 架构设计与现有 ESP32 RTOS 融合审计](18-autokernel-architecture-and-rtos-integration.md) | `kernel/{core, rtos, mmu}` 统一家族、四层并发、可裁剪 Linux/POSIX Personality、Kernel-Auto 策略引擎与 [AutoKernel M1–M3 演进路线](../roadmaps/autokernel-mmu.md) | **M1 已达成（`AK-01` → `AK-10`，`34eecf9`）** · **M2（`AK-11` → `AK-15`）已规划就绪** |
| 17 | [AACE 桌面与 AutoUI 真实应用齐平架构（RACE 退役前置）](17-aace-desktop-parity.md) | 正交双轨 `--ace-impl=rust\|auto` × `--ace-engine=ace\|a2r\|ac` 契约、AAV+AA2R 优先与 AAC 紧随策略、L0–L3 真实桌面源码阶梯及 RACE 物理退役门禁，及 [四波次交付路线](../roadmaps/autoos-aace-desktop-parity.md) | r1 定案（双轨推进中）· Wave 1 已立 [PLAN-157](../plans/157-aace-desktop-wave1-real-app-gap-audit-and-mvp.md) |
| 16 | [AutoTools 跨平台日常换算与开发者工具箱产品设计](16-auto-tools-product-design.md) | 承接自 AutoCalc D-01/D-04 剥离的在线/离线汇率（Frankfurter/ECB 代理 + 离线降级）、8 类 48 单位、12 合 1 开发者工具（Base64/URL/JSON/UnixTS/Color/Text + SHA-256/CRC32/UUID/JWT/Cron/Diff）与日期/房贷速算，及 [演进路线](../roadmaps/auto-tools.md) | v1.0.0 (M1–M4) 已在独立本地仓 `auto-tools` `339b0b4` 交付（56/56 Oracle + 6/6 全绿），已登记 `apps.manifest`（`17858/17859`），待远端建仓后推送并切子模块 pin |
| 15 | [AutoCalc 跨平台日常计算器产品与架构设计](15-auto-calc-product-design.md) | 聚焦 Standard/Scientific/Programmer 三模式商用旗舰跨平台计算器（任意精度 BigDecimal、64-bit 程序员 + IEEE-754 F32/F64 + Bit Grid、出版级排版、零网络）、`auto-tools` 与 `auto-math` 边界定案（D-01～D-04）及 [演进路线](../roadmaps/auto-calc.md) | v2.1 (M1–M6) 已在 `auto-calc` `98f1233` 交付并推进 OS pin（37/37 PASS） |
| 14 | [AutoLens 与 AutoUI 全局文字选择](14-autolens.md) | Screenshot Cap、Lens Cap、独立应用与[选区检查](../reports/autolens-selection-audit.md) | r1 · [ACS-20～22](../roadmaps/autoos-capability-system.md#acs-lens) 首项已立 [UI-293](../../../auto-ui/docs/plans/293-default-display-text-selection.md) |
| 13 | [AutoOS 与 Aunix 桌面体验](13-desktop-experience.md) | 统一网格、橱窗与活动岛、工作区、切窗、系统托盘、通知和 Auto 定制 · [交互原型](prototypes/desktop/index.html) | r1 提案 · [PLAN-117～124 已立项](../roadmaps/autoos-desktop-experience.md) |
| 12 | [ACS Studio](12-acs-capability-center.md) | 独立 AutoUI 系统应用 · 能力图鉴、五种接入指南、Brick 预览与拼装台 · [交互原型](prototypes/acs.html) | r4 · [产品仓设计](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/design/01-acs-studio.md) · [交付路线](../roadmaps/autoos-capability-system.md#acs-center) · [计划登记](../plans/acs-studio/README.md) |
| 11 | [ACS · AutoOS 系统能力体系](11-autoos-capability-system.md) | OS Service、Brick 与 APE 分工，[v0.6 能力清单与建设路线](../roadmaps/autoos-capability-system.md#v06-acs)，[官网与本机目录](11-autoos-capability-system.md#capability-directory) | r8 · [ACS-16～18 联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance) |
| 10 | [AGE × AutoUI 生产融合、桌面共享合成与 WebGPU 跨仓路线](10-v0.6-age-autoui-desktop-web-roadmap.md) | Track A（生产 UI+2D/3D 视口融合）、Track B（PLAN-075 桌面共享合成 + AGE 接入）、Track C（WebGPU-first + WASM 闭环 + A2Vue）及四项冻结裁定 D-01～D-04 | target-state r1，2026-12-10，L2 定案，未取新 Plan 号 |
| 08 | [Autonix 默认软件与 Install 接入](08-software-installation.md) | [Autonix 发行路线](../roadmaps/autonix-software-install.md) · [AutoMan 安装产品](../../../auto-man/docs/design/auto-install-product.md) | 发行基线由 AutoOS PLAN-088 跟踪 |
| 06 | [AutoOS 低功耗设备与内核路线](06-low-power-devices-and-kernel-roadmap.md) | Aunix 设备发行、Wayland／RQHost、[StarryOS 与 zCore 适配](../roadmaps/autoos-kernel-ports.md)、嵌入式图形和自研内核家族（[设计 18](18-autokernel-architecture-and-rtos-integration.md)） | r19 · 轨道 1（K-05 + PLAN-161~163）与轨道 2（PLAN-164~165）全部闭环；**自研 MMU 内核 M1（AK-01~AK-10）已达成**，M2（AK-11~AK-15）已规划；MCU RTOS（PLAN-126）待 Tab5 真机收口 |
| 05 | [AutoIME Windows 版详细设计](05-autoime-windows.md) | 独立仓迁移指针（正本已迁至 `auto-input`，本仓保留历史归档入口） | 已按 [PLAN-079](../plans/archived/079-auto-input-repository-migration.md) 迁出 |
| 04 | [RQHost三形态与Linux compositor](04-rqhost-platform-and-compositor.md) | 共享精确重放、双Host装配；Linux客户端与系统合成器分层、ACE/AGE未来接缝 | target-state r2；OS063草案r3，含多App性能合同，未实施 |
| 01 | [stage-b-desktop-migration.md](01-stage-b-desktop-migration.md) | Stage B 桌面域搬迁（auto-lang → auto-os）定案：资产/留架/委托/清障/裁定/验证/拆解 | 定案 2026-09-07（Plan 584）；同日二次裁定修订：shell 四件随迁（新增 §4-P7 路径化批次） |
| 02 | [local-app-communication-f01](02-local-app-communication-f01.md) | 本地broker/独立文本捕获服务；F0/F1架构、wire、身份、持久回执、资源与拆分边界 | Draft 2026-10-16；[AutoOS PLAN-049 r1](../plans/archived/049-local-communication-f01.md)，未实施 |
| 03 | [全产品主题推广](03-product-theme-rollout.md) | apps.manifest 28实际入口盘点、056–061六完整产品批次、036/055/054与教学线边界 | target-state r1，2026-11-03；仅规划，暂不实施 |

## v0.6 新方向 RFC（尚未冻结）

| 临时主题 | 文档 | 状态 |
|---|---|---|
| 应用通信 / AutoAI | [通信协议](strategy/auto-app-communication-v0.6.md) | Draft RFC 2026-10-04 |
| 系统级 DevTools | [观察、操作和诊断协议](strategy/system-devtools-v0.6.md) | Draft RFC 2026-10-04 |
| 两项共同分期 | [最小交付、应用依赖与容量](strategy/v0.6-foundations-roadmap.md) | 规划建议 2026-10-04 |
| 桌面组织演进 | [DeskBox 参考分析](strategy/desktop-organization-deskbox-reference.md) | 保留入口和资料目录分离的裁定，网格与橱窗细化见 [设计 13](13-desktop-experience.md) |

本轮没有分配不可见主力机的全局Plan编号；本文注册提案，不修改既有current-state Specs。

## 待立项功能

| 功能 | 设计 | 顺序 |
|---|---|---|
| 系统级表情包 | [表情包 Brick](09-sticker-featurepack.md) | AutoInput 先交付基础 Emoji，之后再立项实现共享动图库、聊天框联想和富内容交接。 |

## 操作约定

- [App子模块日常工作流程](strategy/app-submodule-workflow.md)：2026-10-04用户确认；apps为工作入口，v0.6-dev修改，提交/更新gitlink后detached。
