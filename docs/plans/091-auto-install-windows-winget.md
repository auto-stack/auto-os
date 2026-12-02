---
plan_id: PLAN-091
status: drafting
feature_name: auto-install Windows 用户安装与 FeaturePack 双入口
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
depends_on: [] # 可独立调查；集成消费 089 的公共契约与 090 的共享组件
current_step: 0
total_steps: 7
supersedes_spec_components: []
new_spec_components: [docs/specs/software/install-windows.md]
touched_goals: []
---

# PLAN-091 Windows 原生安装与 FeaturePack

## 0. 变更摘要

交付 Windows x64 普通用户可用的 auto-install 独立 App 和桌面内嵌 FeaturePack。Windows 使用 WinGet；与 Autonix 共用产品 ID、搜索、确认、任务接口与界面组件。安装与卸载只面向可核实身份和归属的用户级条目。 [产品设计](../design/08-software-installation.md) · [路线图](../roadmaps/autonix-software-install.md)

## 1. 目标

在干净 Windows 测试账户，无 WSL、Nix、源码或 SDK，打开独立应用或在已装 AutoOS 桌面内调用同版组件，安装一款应用并运行。升级、卸载、重开和中断恢复均从 Windows 重新盘点。首批范围是 Windows x64 用户应用，系统安装、开发套件和其他架构留给各自准入。

## 2. 架构方案

AutoOS 负责 WinGet 适配、来源/范围/归属核验与后台任务；auto-install 负责 App 及构建时固定版本的 FeaturePack。调用方提交可信目录 ID 和预览凭据，后台检查接口版本、主体、操作授权和实际宿主状态。两个入口使用同一用户的任务记录，关闭面板仍可从 App 查到任务。 [089 公共接口](089-install-nix-user-backend.md) · [090 产品与组件](090-install-launcher-and-manager.md)

## 3. 技术栈

复用 Auto UI、受管宿主与 Rust 平台适配。T-01 在目标系统比较可取得结构化身份的 WinGet 接口与精确参数 CLI；选择能可靠盘点和对账的入口，记录所需运行组件与最低实测版本。产品不依赖英文终端表格列宽或搜索首个结果。

## 4. 需求分析与背景调查

2026-12-02 用户确认 Windows 和其他平台属于产品目标，本轮授权为修订设计与计划。窗口与授权沿用已交付的 Notes/下载托管规范；既有应用的通过记录不代表 Install 已通过。规划时 auto-os HEAD 为 6b01d2e，本地未发现 auto-install 产品 clone，本会话通过 Get-Command 未找到 winget。执行时选择具备 WinGet 的隔离 Windows 测试目标。 [组件契约](../specs/communication/featurepack-v0.md) · [宿主授权](../specs/communication/downloads-featurepack-hosting.md)

WinGet 支持精确 ID、来源及安装范围过滤；盘点也会列出以其他方式安装的软件。仅凭盘点命中无法证明本产品有权卸载。按包/安装器验证实际范围和版本；需要提升权限、只有机器范围或无法可靠识别时给出具体原因。 [微软安装文档](https://learn.microsoft.com/en-us/windows/package-manager/winget/install) · [微软盘点文档](https://learn.microsoft.com/en-us/windows/package-manager/winget/list)

## 5. 详细设计

T-01 在隔离 Windows x64 普通账户中冻结系统版本、WinGet 版本、可信源及一个有两份可获得版本的真实用户级样本。记录安装前快照、精确安装身份、运行入口、升级和卸载后的盘点方法。若所选入口无法辨别用户/机器范围或版本变化，只把该组合标为不可写，另测同范围可验证样本。

预览绑定产品 ID、provider、source、安装器身份、版本和用户范围。后端提交前再次校验；外部安装只读、来源歧义禁写。操作完成后记录实际版本和状态；失败、待重启或无法盘点须如实呈现。安装中途退出可能留下部分变更，重开先盘点，再允许重试。WinGet 适配不承诺 Nix 代际回退。

OS 实施树拟 D:/autostack/.wt/os-091/auto-os，分支 codex/plan-091-windows-install。Windows 适配拟放 host/install，产品组件从 090 固定版本消费。确需产品侧修改时在独立 D:/autostack/auto-install clone 与 090 顺序交接，同一时间一个写入者。桌面选一个已登记的真实宿主做嵌入验证。

### 规范增量

| ID | 动作 | 目标 | 规则与理由 | 验收 |
|---|---|---|---|---|
| SD-01 | add | docs/specs/software/install-windows.md | 记录实测 WinGet 平台与范围、安装归属、任务回读、独立 App 与嵌入入口的授权/数据边界 | AC-01～04 |

## 6. 测试设计

以下是待执行用例。先准备版本固定的产物，真实宿主安装单列集成作业。快速契约测试使用明确的宿主响应，逐例记录耗时。最终复审在同一实施树独立验证。

| 用例 | 验收 | 操作与判据 |
|---|---|---|
| V-01 | AC-01 | 在测试账户用独立 App 选定用户包，安装 v1 并运行，再升级 v2、卸载。每步由 WinGet 回读并与实际运行结果核对；用户数据保留 |
| V-02 | AC-02 | WinGet 缺失、只提供机器安装器、同名异源、外部已装、旧预览或宿主拒绝授权。不可用项说明原因；不启动未获授权的写操作或改用其他提供方 |
| V-03 | AC-03 | 从已授权桌面组件确认安装，关闭视图后在 App 查到同一任务并见真实完成；重复提交只写一次。只读宿主、版本不兼容的写请求在后台拒绝 |
| V-04 | AC-04 | 受控中断后重开，对比安装盘点与任务状态；外部修改或无法核实时不报成功，不自动重放卸载 |

## 7. 验收标准

| ID | owner_stage | 判据 |
|---|---|---|
| AC-01 | work | 普通用户在无开发工具的 Windows 上通过真实应用完成 V-01，两版可运行，卸载后用户数据仍在 |
| AC-02 | work | V-02 的缺失/歧义/提升权限/外部归属可区分，保留原应用与权限范围 |
| AC-03 | work | 两个 Windows 原生入口使用同一版组件与任务；重复提交、未授权调用及版本错误按 V-03 处理 |
| AC-04 | work | V-04 中断及失败按实际盘点对账，记录目标/来源/版本、日志与边界 |
| AC-05 | review | 在冻结的源码和产物上复核 AC-01～04、规范和 Windows 专属证据 |
| AC-06 | merge | 线性合入，复核产品 pin/规范和路线支持状态，归档并按规约清理本计划实施树 |

## 8. 执行步骤

执行前在可用的 TODO 工具登记以下 ID。

- [ ] T-01 选定 Windows 样本及可核实的接口（owner_stage: work；AC-01/02）
  - 记录两个可用版本、scope、来源、操作和回读命令，先做真实探测；可独立于 088/062 开始。
- [ ] T-02 接入 WinGet 和任务恢复（owner_stage: work；AC-01/02/04）
  - 依赖 T-01 和 089 公共契约；实现软件映射、受控调用、幂等和 Windows 事实回读。
- [ ] T-03 交付 Windows 双入口（owner_stage: work；AC-03）
  - 消费 090 同版组件与 T-02 后台，交付独立启动与已授权嵌入入口，验证用户确认和焦点恢复。
- [ ] T-04 执行真实生命周期与反例（owner_stage: work；AC-01～04）
  - 运行 V-01～04，保存两版运行、双入口、失败和保护外部安装的证据。
- [ ] T-05 沉淀实测支持范围（owner_stage: work；AC-01～04）
  - 完成 SD-01、记录产物和组件身份、同步路线。
- [ ] T-06 冻结版本复审（owner_stage: review；AC-05）
- [ ] T-07 合入与归档（owner_stage: merge；AC-06）

## 9. 复审记录

2026-12-02 stage:new / revision:1 / outcome:pass / next:T-01。合同就绪，Windows 软件和 GUI 验证均未执行。

## 10. 待澄清事项

目标 Windows 版本、测试账户、双版本样本和可核实身份的接口在 T-01 记录。产品仓和首个消费宿主由 090 冻结；不等待 Linux 镜像构建。其他平台使用同一契约分别立项。
