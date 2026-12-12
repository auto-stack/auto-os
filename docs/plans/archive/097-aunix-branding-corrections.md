---
plan_id: PLAN-097
status: archived
feature_name: Aunix 品牌与 Live 安装入口修正
author: [Codex]
created_at: 2026-12-13
updated_at: 2026-12-13
plan_revision: 1
current_step: 5
total_steps: 5
supersedes_spec_components: [auto-os-distro/docs/specs/branding.md, auto-os-distro/docs/specs/iso-build.md]
new_spec_components: []
touched_goals: []
affects: [auto-os-distro/branding, auto-os-distro/installer, auto-os-distro/profiles, auto-os-distro/flake.nix]
---

# PLAN-097 Aunix 品牌与 Live 安装入口修正

## 0. 变更摘要

从当前品牌预览修正发行标志、主壁纸、产品名称、介质标识以及 Live 默认安装入口。第二阶段的应用和系统组件继续按原路线逐项迁移。独立核对镜像体积和可缩减的大项。

## 1. 目标

实际交付使用用户指定的 Auto 标准图形与两张原壁纸。Live 登录后自动打开 Install Aunix，仅展示该安装入口，同时允许用户关闭后手动再开。首启、安装器、OS 身份和介质均使用 Aunix 的发行标识。

## 2. 架构方案

重用已交付的素材清单、Calamares 包装器与 Nix 的 Live/target 配置。共享素材同源。安装器自动启动由 Live 的 COSMIC 会话管理，当前安装流程保留。

## 3. 技术栈

锁定的 NixOS 26.05、COSMIC 1.2.0、Calamares、XDG desktop/autostart、VMware。对已有原图做原样纳入及确定性导出。沿用 PLAN-093 已生成的登录和安装器插画。

## 4. 需求分析与背景调查

2026-12-13 用户要求修正现有 ISO，指定 `D:/autostack/docs/icon` 为标准图形来源，`D:/Down/stella-os/wallpapers/purple.png` 与 `songyu.png` 为主壁纸。用户同时询问 Live 应用归属、后续输入法和设置替换及 ISO 瘦身。应用、输入法及设置在本批维持阶段性配置。

[PLAN-093 归档](093-aunix-branding.md) 的实物预览为 3,804,708,864 字节，构建源码 `c37ee8e2`，发行仓 main 为 `48e7b77`。上一版用文本提示生成了两张替代壁纸，旧 SVG 为自行绘制。旧 ISO 的卷标是 Aunix，Publisher/App ID 仍为 NIXOS。现有代码仅有手动桌面入口。确认用户所见第二入口的实际来源，并在交付候选上核对公开应用菜单。

## 5. 详细设计

- 用标准 SVG 的品牌图形派生共享图标、头像、GRUB 标志、BIOS/UEFI 启动画面和 Calamares 侧栏标。图形几何取自用户文件，配合 Aunix 文字。两张桌面主图原样打包，主题和缩略图跟随实际 URI。「悬岩潮汐」继续作为第二套深色。
- 以 Aunix 作为发布和终端用户可见名称。Nix 系统技术 ID、软件及文档的上游归属仍用于兼容和署名。检查引导和介质生成处、默认桌面、登录、安装器帮助及 /etc/os-release。
- Live 用户的 COSMIC 启动自动运行同一个 Install Aunix 包装器。等 Xwayland 会话可用后启动，运行中避免重复打开。关窗后保留手动入口。安装目标继续手动登录，且无 Live 安装器。
- 记录预览的 SquashFS 和主要包体积。后续体积承诺应以实际构建和安装条件为依据。

### 规范增量

| delta_id | 操作 | 目标 | 交付规则 | AC |
| --- | --- | --- | --- | --- |
| SD-01 | modify | auto-os-distro/docs/specs/branding.md | 标准 Auto 图形、两张指定原图、Aunix 可见标识和源文件验证 | AC-01、AC-02 |
| SD-02 | modify | auto-os-distro/docs/specs/iso-build.md | Live 自动打开唯一安装入口，安装目标隔离 | AC-03 |

## 6. 测试设计

- V-01 核对源图与共享文件 SHA-256、标准图形的路径来源、预览和预设。运行品牌清单检查。
- V-02 用 Nix 求值及目标 payload 验证 Live/target 隔离。运行安装器脚本回归。实际候选 ISO 抽查启动、元数据和桌面入口。
- V-03 从独立 VM 启动 ISO，观察自动弹出一个安装器。关闭后手动重开，再确认安装目标无相同自动启动项。已有 ISO 和日用 VM 用于对照。

## 7. 验收标准

| ID | owner_stage | 预期 |
| --- | --- | --- |
| AC-01 | work | 主壁纸字节与用户两份文件一致，相关标志可追到 Auto 标准矢量。 |
| AC-02 | work | 实际候选的启动、品牌资产和产品名称一致。记录用户所见旧入口的检查结果。 |
| AC-03 | work | Live 自动与手动安装入口均可用，只有一个图形安装选项，已安装系统无此入口。 |
| AC-04 | review | 独立复核实际提交、素材、ISO 和验证证据。 |
| AC-05 | merge | 登记交付身份与归档。 |

## 8. 执行步骤

使用 `D:/autostack/.wt/os-097/auto-os-distro`，分支 `codex/plan-097-aunix-branding`。计划留在产品根 main，有原生任务工具时登记任务 ID。

- [x] T-01 修正素材与品牌标识
  - owner_stage: work。使用 V-01。覆盖 AC-01、AC-02。
- [x] T-02 接入唯一 Live 安装器
  - owner_stage: work。使用 V-02，覆盖 AC-03。
- [x] T-03 检验候选 ISO 与 Live 实机
  - owner_stage: work。执行 V-02/V-03，记录应用归属和镜像体积。
- [x] T-04 独立复审
  - owner_stage: review。复核 AC-01～03。
- [x] T-05 归档交付
  - owner_stage: merge。核对证据和源码。

## 9. 复审记录

2026-12-13 · stage: new · PLAN-097 r1 · outcome: pass · next: work T-01。

2026-12-13 · work · `D:/autostack/.wt/os-097/auto-os-distro` · base `48e7b770be6cee72f0edf39f4ac5ca466c34720f` · commit `d88bb21287598cf2985b10818864aa32a892ccdc`。旧 ISO 实际 `system-path/share/applications` 同时发布 `autoos-install.desktop` 和 Calamares 的 `calamares.desktop`。后者自带安装入口，现从包装包中移除。工作树提交提供单一 `install-aunix.desktop`，仅 Live 额外配置自动启动。

V-01 通过。品牌清单 30 项，两张主 PNG 与用户原文件及构建出的桌面素材摘要逐字节相同。标准 Auto 的三段 SVG 几何与共享图标、单色标及启动字标逐段相同。配置门及 `nix flake check --no-build` 通过。包装脚本五例通过（0.58 s），覆盖临时 X11 授权恢复、自动启动参数剥离和竞争入口锁。延迟 Xwayland 补充用例先模拟两次连接失败，随后打开一次且恢复 ACL（0.570 s）。安装器先漏传测试参数，纠正后使用锁定上游脚本与已有 target payload，四个路径通过（0.20 s）。候选 ISO 构建及实机仍由 T-03 跟踪。

旧介质 3,804,708,864 字节，其中 SquashFS 3,748,757,504 字节。按 SquashFS 内普通文件逻辑字节归因，COSMIC Reader 经 Tesseract 引用的全语言 OCR 模型约 1,015 MiB，已压缩的 Linux firmware 约 824 MiB，LLVM 库约 540 MiB，Firefox 约 385 MiB，Mesa 约 264 MiB，MBROLA 全声音约 259 MiB，全 locale 约 222 MiB。逻辑体积不等于压缩镜像的可节省量。后续构建对照以中英文 OCR、硬件范围、可选浏览器／语言与语音数据及最低安装依赖为独立变量。

2026-12-13 · stage: work · PLAN-097 r1 · outcome: pass · AC-01～03 · next: independent review。生产源码 `d88bb21287598cf2985b10818864aa32a892ccdc`，实施树最新提交 `97d325f` 只修旧 X11 测试夹具，生产文件相同。V-02 实际读回 ISO Publisher/App ID 均为 AUNIX、BIOS/UEFI 条目齐全、UEFI Logo 与官方图形导出逐字节一致。启动引用的系统闭包只公开 `Install Aunix`，自动启动生成器得到 `After=graphical-session.target`、COSMIC 条件和正确的 Exec。实际 target payload `zs6s6pchwiss8kg573dkqxjvbhz9ylvh-autoos-target-config` 复核两份 PNG 字节和 Live 隔离。

V-03 在独立无硬盘 QEMU/KVM UEFI 来宾完成。未点应用前出现 Aunix Installer，关闭后通过 Launcher 搜索 `install`，由唯一图形安装入口再次打开。外观页显示三套主题缩略图，桌面默认是紫雷原图。证据 `D:/autostack/plan-artifacts/plan-097/vm/` 内 `new-uefi.png`、`new-live.png`、`new-search.png`、`new-reopen.png`、`new-appearance.png`。本案验证 Live 启动与目标装配，未对空盘执行安装。旧 Xvfb 补充诊断分别遇到缺 GLX（13.55 s）和软件渲染下 10 s 内未出现窗口（14.23 s），记录在 `plan-097/x11/`。实际 Live 窗口证据用于 V-03。

候选文件 `D:/autostack/builds/autonix/PLAN-097/d88bb21287598cf2985b10818864aa32a892ccdc/aunix-26.05-x86_64-linux.iso` 共 3,813,998,592 字节。WSL Nix 产物与 Windows 导出副本独立核对 SHA-256，均为 `57d794f570063baeeb983bc6d8d681e3ad6fedc323b70b79d12b1515a1a48757`。旧预览及日用 VMware 实例保留。

2026-12-13 · stage: review · PLAN-097 r1 · outcome: pass · `fbfd3cda02798b392582023e11b352157674a078` · AC-01～04 · next: merge T-05。[正式复审](../../reviews/plan-097-review.md)

2026-12-13 · stage: merge · PLAN-097 r1 · outcome: delivered · AC-05。main 上的 PLAN-001 文档归档已保留。重放后的三笔补丁与原分支等价，候选 ISO derivation 一致。发行仓本地 main 已快进至 `d9c4104ca0a337a5179ddce3710a65e1d2b46b37`，交付规范与复审版本一致。实际构建分支 `codex/plan-097-aunix-branding` 及所属工作树延后清理，作为候选原始提交的追溯入口。本次无新标签。[交付报告](../../reports/plan-097-delivery.md)

## 10. 待澄清事项

最小 ISO 的目标大小、离线要求和硬件范围留给单独的瘦身决策。若当前实物无法复现额外入口，在证据中注明经过检查的机制和实际入口。
