---
plan_id: PLAN-086
status: drafting
feature_name: installed-login-defaults-iso
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-01

plan_revision: 1
supersedes_spec_components: [auto-os-distro/docs/specs/developer-defaults.md]
new_spec_components: []
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: []                   # 受影响的 specs 路径，如 [auto-lang/vm]
current_step: 0
total_steps: 6
---

# [PLAN-086] installed-login-defaults-iso

## 0. 变更摘要

将安装后普通用户密码SSH、vim入口、Bash登录读取用户bashrc固化到下一份ISO。

## 1. 目标

新ISO安装后，使用安装时设置的普通账户/密码SSH登录；root SSH禁止。vim实际入口运行Neovim。默认Bash交互登录能读取用户.bashrc，无需个人手工创建profile；保留自定义登录配置控制权。
不内嵌固定账户/通用密码/主机私钥，不更改磁盘分区或固定NAT子网，不声称完整M1安装验收已通过。

## 2. 架构方案

复用已有target SSH模块；pkgs.neovim.override { vimAlias=true; }提供实际vim命令，保留原shell别名。
在共享programs.bash.interactiveShellInit尾部，仅对login shell、无.bash_profile/.bash_login/.profile且存在可读.bashrc的账户读取用户rc。普通非login shell沿Bash原生读取；已有个人profile继续自行管理rc。系统/etc/bashrc已有防重入标记，用户rc引用/etc/bashrc时不会递归。
此系统级规则随安装payload进入目标，不依赖构建者或visus的home文件；nix-ld继续保留。

## 3. 技术栈

锁定现有NixOS26.05、Nix2.35.3、COSMIC、WSL/VMware。无auto-lang或应用仓代码改动。

## 4. 需求分析与背景调查

- 用户本轮要求未来ISO安装即有上述三项；本会话授权已覆盖SSH登录、sudo更新测试VM。普通密码指安装时设置的用户密码，不推断需要内置弱口令。
- auto-os主检出其他设计/研究/计划WIP不纳入提交。distro基线55856eec2b6dfdead804c90181b668cf4f5308ab，原085实施树干净；唯一新树D:/autostack/.wt/os-086/auto-os-distro，分支codex/plan-086-installed-login。
- specs依据：distro/docs/specs/developer-defaults.md及PLAN084/085实测。target SSH默认已在源码，但当前已装VM仍用旧target模块和用户手动SSH配置，更新时只备份/修改共享模块，避免重复目标SSH定义。
- 锁定上游bash.nix：/etc/profile先执行系统init再读取/etc/bashrc；登录shell最后才读个人profile。interactiveShellInit在/etc/bashrc内执行；全局防重入变量已存在。
- 锁定neovim wrapper有vimAlias参数，原pkgs.neovim=wrapNeovim neovim-unwrapped {}，本次仅开bin入口，不改用户init加载方式。
- 当前VM visus个人.bash_profile已由085创建；本计划测试无个人profile的临时HOME，不移走用户现有文件。密码SSH用已授权visus密码测试，凭据不落文件/日志。
- E盘约10.2GiB、D盘55.8GiB。计划在D盘plan-artifacts中新建16GiB稀疏ext4工作盘（不覆盖已有文件），WSL root loop挂载作Nix build-dir，ISO导出D:/autostack/builds/autonix/PLAN-086。E盘仅新增store ISO约3.6GiB及小依赖，要求至少8GiB余量；保留旧镜像，不删其他用户文件。若本机无法使用该build-dir，先记录实际原因并改用等价独立工作盘，不静默降低空间要求。

## 5. 详细设计

修改modules/desktop-cosmic.nix和默认行为规范，target密码SSH原配置保持。默认账户仍由安装器交互创建；无新账户或凭证写入镜像。
准备包/目标payload后检查实际vim命令与生成的/etc/bashrc。经备份在现有VM应用共享模块，测试：无rc可登录、有rc无profile加载一次、自定义profile不重复加载、非登录交互shell沿原路径加载。真实SSH强制密码认证验证普通用户可登录；既有公钥登录与Kimi启动继续可用。
构建提交后git archive快照，Nix root客户端显式指定独立ext4 build-dir并沿用build-iso入口。导出校验、源码/lock/ISO指纹齐全；完成后卸载本次loop盘，保留新交付ISO与计划证据，旧介质不修改。独立review/merge后续进行。

### 规范增量

| ID | action | target | before/after | AC |
|---|---|---|---|---|
| SD-01 | modify | auto-os-distro/docs/specs/developer-defaults.md | 个人profile修复 → 系统默认无自定义登录文件时读取bashrc；vim从仅别名升级为实际入口；新ISO包含密码SSH/nix-ld与新默认 | AC-01～04 |

## 6. 测试设计

无新增永久套件；一次性配置/alias检查、临时HOME Bash四种状态和真实密码SSH分别<=10s，依赖在独立构建阶段准备，不在检查中隐式编译。ISO/系统部署为用户明确要求的构建操作单列耗时。仅相关检查，不运行跨仓统一回归。
运行验证使用当前安装VM，不能冒充新ISO全新硬盘安装；M1完整安装/更新/回退保持原计划归属。

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | 实际target求值SSH enable/password/PAM=true、root=no、22放行；Bash默认登录规则有效；真实vim包入口输出Neovim |
| AC-02 | work | 系统级规则在无rc/有rc/自定义profile/非login四种状态符合预期，rc仅加载一次；用户现有文件保留；真实SSH密码登录成功 |
| AC-03 | work | 实际安装payload含新模块；新ISO构建成功，双端摘要一致，提交/lock/路径明确，旧ISO未覆盖 |
| AC-04 | work | 文档准确描述安装密码来源、个人profile优先与已执行/未执行验证边界，无固定密码/个人home进入镜像 |
| AC-05 | review | 独立复核最终提交、产物及work证据 |
| AC-06 | merge | 协调084/085/M1依赖合入与归档，不冒充原M1整体通过 |

## 8. 执行步骤

无原生TODO工具，以本节及进度消息维护。

- [ ] T-01 建立实施树与独立构建空间（owner_stage: work；AC-03）
- [ ] T-02 修改默认登录与vim入口及规范（owner_stage: work；依赖T-01；AC-01、04）
- [ ] T-03 准备相关包并验证系统配置、Bash状态与密码SSH（owner_stage: work；依赖T-02；AC-01、02）
- [ ] T-04 构建导出ISO并双端校验（owner_stage: work；依赖T-03；AC-03、04）
- [ ] T-05 独立最终复审（owner_stage: review；依赖T-04；AC-05）
- [ ] T-06 合入与归档（owner_stage: merge；依赖T-05；AC-06）

## 9. 复审记录

2026-12-01 stage:new / revision:1 / outcome:pass / next:work。使用auto-plan:new/work，用户授权覆盖配置、测试部署及新ISO构建，无需再次确认同一范围。

## 10. 待澄清事项

无阻止执行的产品决策。新ISO完整空盘安装不在本轮伪造验收；临时工作盘能力须先验证，空间不足不删除其他产物。
