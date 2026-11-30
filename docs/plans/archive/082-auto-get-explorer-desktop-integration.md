---
plan_id: PLAN-082
status: archived
completion_kind: delivered
feature_name: AutoGet 桌面装配与 Explorer 下载首接
author: [Codex]
created_at: 2026-11-28
updated_at: 2026-11-30
plan_revision: 2
current_step: 7
total_steps: 7
depends_on: ["auto-get/PLAN-004", "auto-ui/PLAN-133"]
supersedes_spec_components: []
new_spec_components: [docs/specs/communication/downloads-featurepack-hosting.md]
touched_goals: []
---

# PLAN-082 · AutoGet 桌面装配与 Explorer 下载首接

## 0. 变更摘要

将 AutoGet 纳入 Windows AutoOS 桌面，Explorer 首次接入紧凑下载组件。两个入口共用一个下载服务和任务库，按各自身份使用全局管理和普通任务权限。

## 1. 目标

- AutoOS 从桌面冷启「下载中心」和「文件管理器」，按 manifest 拉起一个 AutoGet daemon。
- 桌面下载中心与 Explorer 分别获得受管凭据。Explorer 发起的真实 HTTP 下载同时出现在全局中心及 Explorer 卡片列表，保存并定位到文件管理器允许的目标目录。
- Reader 多 daemon 与 AutoScape 浏览器接管沿各自后续计划。Notes 单 daemon 与已有桌面应用启动纳入回归。

## 2. 架构方案

AutoOS 持有登记、发布物装配和 policy 签发。AutoUI 宿主从可信的消费 App 注册 ID 选择受管凭据引用。AutoGet 持有下载服务、管理窗口、FeaturePack 与稳定发布件。Explorer 以独立产品后端消费同一服务，只拥有自己任务的权限。

| 责任 | 交付边界 |
|---|---|
| AutoOS | `apps.manifest` 与 gitlink、应用清单、运行配置、每用户 policy、真实桌面组合验收 |
| AutoGet | [PLAN-004](../../../../auto-get/docs/plans/archived/004-desktop-hosting-provider.md) 固定可托管启动、隔离代理、可获取的稳定发布件 |
| AutoUI | [PLAN-133](../../../../auto-ui/docs/plans/archived/133-managed-vm-backend-process.md)提供桌面受管 VM 后端的独立进程入口。按消费 App ID 选择不同凭据、正常投递与 Notes 兼容由本计划 T-01 交接框架 owner |
| Explorer | 真实文件管理器入口、`downloadsfp` 路径依赖、普通代理、文件定位和既有功能回归。以产品 owner 计划交付 |

OS 实施树为 `D:/autostack/.wt/os-082/auto-os`、`codex/os-082-dev`。产品修改走对应独立 clone 与计划，装配只消费已验交付版本。AutoUI 采用独立计划工作树。跨仓均使用真实检出。

## 3. 技术栈

复用 Windows AutoOS 桌面注册表和 AutoUI daemon ensure，使用 AutoGet `downloads.fpack/1`、`downloadsfp`、各 App 的独立进程代理与本机回环测试源。使用 manifest 权威端口、受管 policy 文件和可溯源服务发布件。

## 4. 需求分析与背景调查

| 来源 | 已核事实 |
|---|---|
| [AutoGet PLAN-003](../../../../auto-get/docs/plans/archived/003-download-center-featurepack.md)，本地 `5c15cee` | 已交付独立 Vue/VM 窗口、验证宿主、跨主体授权及共享任务测试。桌面生产装配与发布件仍需接入 |
| [apps.manifest](../../../apps.manifest)，AutoOS `e1ab981` | AutoGet 当前未登记。Explorer 的稳定 ID 是 `027-file-manager`。Notes 的 `015-notes` 使用单一 `host.credential`。AutoGet 现有 17830/17831 与音乐播放器冲突，隐式 17839 地址与数据库应用冲突 |
| [AutoUI 托管规范](../../../../auto-ui/docs/specs/runtime/featurepack-daemon-hosting.md)，AutoUI `882df947` | `host_backend_env` 从被依赖的 daemon 定义读一套凭据，`ensure_daemon_if_declared` 当前按单依赖名。凭据只在独立后端进程投递 |
| [Explorer pac.at](../../../../auto-explorer/pac.at)，Explorer `8505ef2` | 当前无 daemon，已有独立仓和桌面登记。真实目录浏览的 Vue 路由依赖 VM 代理链，接入不能替换或虚化原有读盘动作 |
| [Notes 系统契约](../../specs/communication/featurepack-v0.md) 与[子模块工作流程](../../design/strategy/app-submodule-workflow.md) | 有真实双宿主及 health/错占位验证先例。子模块应钉独立产品仓已经验收且远端可取的 SHA |

2026-11-30 用户授权执行 OS-082。AutoUI [PLAN-134](../../../../auto-ui/docs/plans/archived/134-consumer-scoped-daemon-credentials.md) 和 Explorer [PLAN-007](../../../../auto-explorer/docs/plans/007-downloads-featurepack.md) 承接实现。

## 5. 详细设计

- 以 `auto-get` 登记桌面应用及 daemon。17852/17853/17854 为前端、代理、服务候选；与 AutoGet 004 合同同处确认，检查完整清单、相关 `pac.at`、当前监听及安装环境。服务使用稳定相对 bin、数据根与 `health_interface: downloads.fpack/1`。代理和服务端口分离，桌面不会把 `/api/dc/*` 路由误接到下载 daemon。
- 保留现有单 `host.credential` 合同。AutoUI 新增按可信注册 App ID 索引的受管配置选择，只在明确选择该机制的 daemon 启用。AutoGet 管理主体与 `027-file-manager` 普通主体分开。未知/未配置 App 不获得凭据，不能退回管理员。切换或重开宿主清除冲突继承环境。密钥值只进入目标代理进程。
- 由 OS 受管脚本生成、保留和校验两个独立主体，引用各自来源 App ID。仅 AutoGet 管理主体授予必要 `global_operations`。Explorer 普通 policy 范围限定已授权目标目录，创建意图保留幂等 ID。已存在 Notes 配置不迁移。
- Explorer 真实文件管理器添加 URL 下载入口与紧凑列表。由宿主通过已授权路径提交，完成后能定位真实文件。当前目录超出 scope 时具名拒绝，保留 Explorer 原目录导航及传输能力。选用已交付的组件构建时 pin。
- 两 App 同时冷启仅一个服务实例。关闭任一发起窗口后后台任务可继续，重开仍见相同任务。受控重启服务后验证持久状态和已完成输出。错误端口占用、缺 policy 或错接口时具名失败，不给错误服务投递凭据。关闭整个桌面宿主的行为和 Notes 已知生命周期边界分别记录。

| delta_id | 动作 | 目标 | 验收 |
|---|---|---|---|
| SD-01 | add | `docs/specs/communication/downloads-featurepack-hosting.md` | 记录装配、端口、双身份、Explorer 产品闭环和版本身份 | AC-01–03 |

## 6. 测试设计

先准备绑定源码的桌面、服务和两个 App 产物，再执行隔离 profile 的实际桌面入口。用例不隐式编译，不运行 auto-lang Cargo 测试。

| 用例 | 入口与预期 |
|---|---|
| C-01 | 桌面两窗口竞争冷启 → 单 `downloads.fpack/1` listener / 共享 data root。错端口和错版拒绝，错误进程不退出、不收到凭据 |
| C-02 | Explorer 从真实 UI 提交两个主体 fixture 中的普通任务。全局窗口以来源 App 筛到同一 ID，普通代理无法读/控制其他主体或写越权路径，退回路径无管理员泄漏 |
| C-03 | 关闭发起窗口、重开及受控服务重启，核对任务回执、最终字节和 Explorer 的真实文件定位。已有传输和 Notes 单依赖入口回归 |
| C-04 | 固定各产品交付 SHA、实际子模块 gitlink 和发布物 SHA。执行 `pwsh -File scripts/check-app-submodules.ps1` 和桌面 registry boot，AutoGet 与现有 App 均可发现 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | C-01、C-04 通过，AutoGet 图标可启动，注册和 pin 对齐，单 daemon 生命周期由真实桌面证明 |
| AC-02 | work | C-02 通过，管理与普通两套凭据只投递到各自受管后端，隔离与可用性都有真实断言 |
| AC-03 | work | C-03 通过，两个产品 App 共享一个任务和输出，关闭/reopen/恢复与 Notes 回归有证据 |
| AC-04 | review | 对照所有产品交付版本、负控制和 SD-01 独立复核 |
| AC-05 | merge | 验证组合 pin 和受管配置，沉淀交付规范、归档并清理 |

## 8. 执行步骤

有原生 TODO 工具时先登记 T-01 至 T-07。

- [x] T-01 定稿入口与跨仓前置
  - owner_stage: work。以当前 manifest、`host_backend_env`、两个 App 生产启动链复现实证。冻结端口与产物；以具名计划把 AutoUI/Explorer 改动交 owner。AC-01–03。
- [x] T-02 完成托管前置交接
  - owner_stage: work。接收 AutoGet 004、AutoUI 选择投递能力、Explorer 接入的可复审产物。清楚标出版本、验证命令和不可替代的依赖证据。依赖 T-01。
- [x] T-03 登记 App 与受管 policy
  - owner_stage: work。修改 `apps.manifest`、`.gitmodules`、产品 gitlink、README 及所需签发入口。待 T-02 各产品交付和远端可取后更新干净组合检出。C-01、C-04。
- [x] T-04 从生产入口接回下载服务
  - owner_stage: work。以真实桌面启动器验证两应用、两权限和共享实例。C-01、C-02。
- [x] T-05 完成联合验收和回归
  - owner_stage: work。运行 C-01–04，记录产物、测试用例与版本绑定，交 T-06。
- [x] T-06 独立复审
  - owner_stage: review。核验 AC-01–04 与规范增量。
- [x] T-07 沉淀与归档
  - owner_stage: merge。按版本落规范、完成合入与清理。AC-05。

## 9. 复审记录

- 2026-11-28 · stage new · PLAN-082 r1 · pass · next work T-01。完成设计前置调查。端口候选、代理承载形式和实际组合行为均需工作阶段验证。
- 2026-11-30 · PLAN-082 r2 · 加入 AutoUI PLAN-133。AutoGet PLAN-004 据真实桌面回执记录 AC-02 blocked，等待该框架入口交付。本计划的按消费 App 分配凭据仍由 T-01 定案。

- 2026-11-30 · work · T-01。组合树 D:/autostack/.wt/os-082/auto-os，codex/os-082-dev，基线 6881fb4。UI-133 交付 9e6ef8e12f75450825f229360eea6bd9f716dd70，GET-004 交付 a37d90e145c77fe2bc85a3dc5a58a30dd63d6635。依赖固定 auto-lang fa42d2fa2c、auto-web 5d97406、auto-down 456c86a。端口为 17840/17841（Explorer）和 17852/17853/17854（AutoGet）。本机实施前无冲突监听。UI-133 固定为 UI-134 实施基线，GET-004 原样检出重建服务。

- 2026-11-30 · work · T-02–T-05。AutoOS 组合提交 b5474ba9588446ce56c8a84335ceab9dd46536a3，AutoUI 运行时代码 553e352cdb3c43ea9169f0120e2d6733065ffab5，以 UI-133 为父提交，8 项宿主用例通过。Explorer PLAN-007 交付 422a53ede91bc769e28211b2d91af27b985c36c7，已推送远端 main 并回读，组合 gitlink 对齐。AutoGet 组合 gitlink 为 a37d90e145c77fe2bc85a3dc5a58a30dd63d6635。
- 2026-11-30 · work · 发布件。由固定源码重建并验证 22 件，真实健康接口 downloads.fpack/1。发布清单 SHA-256 df1b93f4e1758224f216e11544b849d3585fea73342c87505a0c369c05b92866，服务 SHA-256 373c2871b7022e39bbcdb4e587987fe2bc723f80f3fbd559293e7b3c5187c2cd。安装脚本已在组合树验证。子模块健康闸门覆盖 29 条仓库登记，全部 pac.at 存在。
- 2026-11-30 · work · 联合验收。Windows 实际 Vue 桌面入口 auto run --desktop，隔离测试用户配置、加载已固定源码的两个产品 App。Explorer 提交 tsk_18661e8f028f8ee192a636fb 后在服务返回文件内容之前关闭窗口。下载完成后按 Explorer 来源筛选，下载中心显示同一 ID。重开文件管理器，从主目录点击定位，真实目录选中 os082-ef19a77e2f.bin。目标字节 SHA-256 0b721f8a7d83b21869d3a7fd0127a9e532ec40fab0c9160ac46c86bdefa9af67。代理端口 17841、17853 各有独立 PID，共用 17854 的单一服务监听。桌面和服务重启后回读同一 ID、完成状态和同一哈希。
- 2026-11-30 · work · 隔离与回归。Explorer 调用另一主体任务和提交到越权目录均明确返回 permission_denied。错版监听者存活且只收到两次无凭据 GET /api/health。路由配置无凭据，重复签发保留两套有效密钥。Explorer VM verify_p6 21 项通过。AutoUI 8 项含旧单凭据路径，完整 Notes 产品与本次两窗口未同开。
- 2026-11-30 · work · 回执位于 D:/autostack/plan-artifacts/plan-082/auto-os-auto-get/desktop/，desktop-lifecycle-receipt.json SHA-256 a2c71a1cec01a5356bb988118a84360f34f9433a3643aae523661f85bf7a6da2。组合分支待独立复审和合入。AutoUI 在本机用固定提交构建，UI-133 与 UI-134 的远端可获取性留作发布前置。

- 2026-11-30 · review · final · PLAN-082:r2 · needs_fix · F-082-01。UI-134 已发布到 GitHub，标记 auto-ui-plan-134 为 2fe9d519。复审组合 b5474ba 时，以干净的两个产品 gitlink 执行原安装器，两个 App 均无桌面 API 客户端。生产 Vue 注册表会跳过导入 API 且缺少生成件与项目客户端的 App。原联合走查使用已生成构建件。重开 T-03、T-05，安装 AutoGet 发布包中同源客户端，为 Explorer 提供与接口一致的项目客户端，再以干净组合复验。

- 2026-11-30 · 复审 · PLAN-082:r2 · final pass。实现和复审为同一会话，按候选提交重查代码和产物。复审提交 79b319c33bc84d9d543550e2dd4246d897185f08，基线 6881fb44720b2dafee5b0c49462e521618366f34。UI-134 已在 GitHub 发布，标记 auto-ui-plan-134 精确指向 2fe9d5192497e108edd9ab8069a3a8f873942ed7，包含 UI-133 9e6ef8e1。组成仓 AutoGet a37d90e145c77fe2bc85a3dc5a58a30dd63d6635 与 Explorer e58488df84a1cb6fb10a77445e35cbfc3e07a78f 已远端回读。F-082-01 已修复，安装器验证包内 daemon 与 API 客户端后复制。Explorer 仅追加已验证客户端与维护文字，与复审使用客户端内容一致（SHA-256 e952132585e7a8337c8d7e399399a260329da50b336ba13e183b0715d4ef5569）。干净检出组合通过子模块健康闸门，29 条清单项齐全。SD-01 规范 Git blob 22f94dfeb2e8bf926dd1bb074251fe4a7778032f。
- 2026-11-30 · 复审用例与计时。C-01 在真实桌面遇到错版监听只访问健康端点，0.102 秒，启动准备 12.839 秒。C-02/C-03 用真实桌面下载任务 tsk_b7997b8d9a8beb3ce50a44bf，关闭发起窗口后传完，中心来源筛选同 ID，重开后定位和实际字节通过。冒读、跨主体取消及越权目录均具名拒绝。UI 用例 9.631 秒，启动准备 26.119 秒。服务更换 PID 后同 ID、状态和哈希复核 0.395 秒，重启准备 13.224 秒。Notes 旧单凭据实际发布件 f57d004d 从真实桌面路由验证 notes.fpack/1，0.471 秒，启动准备 57.69 秒。发布包客户端篡改拒装且原有文件保留，1.117 秒。Explorer VM 传输回归复用源未变的 21/21 结果。本会话未运行 auto-lang Cargo 测试。AC-01–04 通过，AC-05 等待主干装配、归档和清理。

- 2026-11-30 · merge · PLAN-082:r2。AutoOS main 快进至 78ea44c7acbb18a598a2e23562dfe9d80801314e。规范 Git blob 22f94dfeb2e8bf926dd1bb074251fe4a7778032f，落地 SHA-256 f62ce6af11269fbbd6ea3c2ae866c20f5ead33485749c5a8d5c44ece0c904157。主检出两个 gitlink 物理同步，AutoGet 远端对象传输停滞后从已验证的独立 clone 复制相同对象，origin 保持 GitHub。主干安装器校验包内 22 件并安装 daemon 与 API 客户端，主检出子模块健康闸门 29 条通过。归档路径按 AutoOS AGENTS，T-07 的归档后主干复验和清理待记录。

- 2026-11-30 · 归档后主干复验通过。从 AutoOS main d077891569186a0b3b543c35fde0944d24be3a92 的清单和 gitlink 重新检出 Explorer e58488df84a1cb6fb10a77445e35cbfc3e07a78f 与 AutoGet a37d90e145c77fe2bc85a3dc5a58a30dd63d6635。Windows Vue 桌面使用已发布 UI-134 的等价构建 auto-ui-tool.exe（SHA-256 9ae8079b775f0255910ea7b36d1831cd4d53bd69d5fa78caac2a2f2c757b5b32）。独立测试用户目录，实际由 Explorer 提交 tsk_381ce93404b980625bed26ee，发起窗口关闭后下载完成。AutoGet 按 Explorer 来源显示同一 ID，重新打开 Explorer 时点击定位并选中 os082-3c03954da1.bin。服务 PID 63832 → 28652，重启后仍是同一任务和 SHA-256 0b721f8a7d83b21869d3a7fd0127a9e532ec40fab0c9160ac46c86bdefa9af67。UI 流程 9.472 秒（启动准备 21.238 秒），重启读回 0.294 秒（启动准备 14.843 秒）。主干复验回执 SHA-256 2b8621ffac8117ad42778062efa17defb616b597967407b373dc975262a0a703，合入阶段仅重跑此范围，无新增日常测试。

- 2026-11-30 · cleaned。共享 os-082 组经 PowerShell 与 Git Bash 双 guard 检查，8 个检出、两个已合入开发分支和组目录已移除。已登记的 plan-082 证据全部折叠入归档后删除，临时 junction 只移除链接本身。无保留范围。

## 10. 待澄清事项

- 归档后主干实机复验已完成。GET-004 的同接口服务身份绑定缺口记入 OS082-DAEMON-IDENTITY。Reader 接入沿产品路线处理。
