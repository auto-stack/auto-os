---
plan_id: PLAN-084
status: drafting
feature_name: neovim-ssh-defaults-iso
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-01

plan_revision: 1
supersedes_spec_components: []
new_spec_components: [auto-os-distro/docs/specs/developer-defaults.md]
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: []                   # 受影响的 specs 路径，如 [auto-lang/vm]
current_step: 0
total_steps: 6
---

# [PLAN-084] neovim-ssh-defaults-iso

## 0. 变更摘要

Autonix 默认加入 Neovim、安装后启用 SSH，重新构建 ISO。

## 1. 目标

Neovim 默认可用；目标 SSH 开机启动、TCP 22 放行、普通账户密码认证允许、root 登录禁止。不设默认密码，不更改现有虚拟盘，不覆盖旧 ISO。

## 2. 架构方案

共享 modules/desktop-cosmic.nix 加 Neovim；profiles/target.nix 加 SSH。原 Calamares payload 已复制两模块并导入目标配置。Live 原认证策略不变。
配置源暂为 Nix；Auto→Nix 是 ROADMAP M3 的待交付入口，本次不实现生成器，也不创建无消费者的 Auto 样板或两份手工事实源。

## 3. 技术栈

现有锁定 NixOS 26.05、Nix、WSL Ubuntu-22.04、x86_64 COSMIC；不更新 flake.lock。

## 4. 需求分析与背景调查

- 用户本轮授权默认配置修改及 ISO 构建；不需再次确认。仅 work 交付，独立 review/merge 保留后续阶段。
- 产品根 D:/autostack/auto-os 其他设计/研究/计划 WIP 保持原样。
- distro main E:/AutoOS/src/auto-os-distro=5100ce1；完整预览源码 plan-001-dev=79e1435598b0367481919e1a7486d83e599ee358，均干净。新树基于预览，不提前合入原 M1。
- 唯一实施树 D:/autostack/.wt/os-084/auto-os-distro；分支 codex/plan-084-neovim-ssh。不改旧 M1 worktree。
- flake.nix 已暴露 cosmic-live、target-probe、target-payload 和 cosmic-iso。installer/patch_calamares.py 将目标模块拷入 /etc/nixos 并使用 #autoos 安装。
- ROADMAP 的 M3 Auto 配置线待实现；未见可执行生成入口。distro 无现成默认工具规范，SD-01 新增。
- E: 约余 20.5 GiB，WSL ext4 同在 E:；复用缓存并检查守卫，不自动删其他产物。

## 5. 详细设计

共享 systemPackages 追加 neovim。目标 services.openssh.enable/openFirewall=true，ports=[22]，settings.PasswordAuthentication=true、PermitRootLogin="no"、UsePAM=true。使用安装器创建的账户/密码，不内嵌凭证。
实际求值检查包、开机服务、防火墙及认证；实际构建 payload 并检查安装目标携带内容。构建使用提交后的 git archive 快照，沿用 scripts/build-iso.sh，导出 E:/AutoOS/artifacts/PLAN-084/<source-commit>/，双端核对 SHA-256。

### 规范增量

| delta_id | action | docs/specs target | before/after rule | rationale | AC |
|---|---|---|---|---|---|
| SD-01 | add | auto-os-distro/docs/specs/developer-defaults.md | 无默认工具/SSH规范 → 共享 Neovim，安装后 SSH 普通密码允许、root 禁止，Auto 配置源待实现 | 固定运行默认值和配置归属 | AC-01、AC-02、AC-04 |

## 6. 测试设计

不新增每日测试套件；沿用 scripts/check-config.sh，补充一次实际求值和 payload 核对，记录耗时。ISO 构建/导出是用户要求的产物交付操作，单列耗时。
检查不冒充实际 SSH 登录；本次不重装/更新现有 VM。真实新装 SSH 认证未执行时如实记录。M1 原有完整运行验收继续保留。
实施者自检；独立 review 后续在同一实施树核验，不自动创建代理。

## 7. 验收标准

| ID | owner_stage | 可观察结果及验证 |
|---|---|---|
| AC-01 | work | 实际 Nix 求值：Live/target 有 Neovim；目标 SSH 启用、multi-user.target 开机依赖、22 放行、密码认证/PAM 开启、root=no；原 COSMIC/Live 权限检查通过 |
| AC-02 | work | 实际 target-payload 包含变更的共享/目标模块；无默认密码/密钥，flake.lock 未变 |
| AC-03 | work | 新 ISO 真实构建成功，非空，双端 SHA-256 一致；源提交/lock/大小/路径齐全，旧产物不覆盖 |
| AC-04 | work | 文档说明默认项、配置应用/连接验证、Auto→Nix 路线边界、产品根计划指针及已安装 VM 不自动更新 |
| AC-05 | review | 独立复核最终提交、Spec delta 和 work AC；不虚报 M1 或实际认证完成 |
| AC-06 | merge | review 后协调原 M1 依赖合入主线与归档，不提前关闭原 M1 |

## 8. 执行步骤

无原生 TODO 工具时，以本节和进度消息维护任务。

- [ ] T-01 冻结实施基线与构建环境（owner_stage: work；AC-01～03）
  - 创建唯一 distro worktree，确认 Nix/缓存/空间及无冲突构建。
- [ ] T-02 修改默认配置及文档（owner_stage: work；依赖 T-01；AC-01、02、04）
  - 修改 modules/desktop-cosmic.nix、profiles/target.nix；新增 docs/specs/developer-defaults.md。
- [ ] T-03 求值及安装 payload 核对（owner_stage: work；依赖 T-02；AC-01、02）
  - 运行原 check-config，核对实际生效配置和实际 payload，保留执行边界。
- [ ] T-04 构建导出 ISO 与双端校验（owner_stage: work；依赖 T-03；AC-03、04）
  - 提交后建立 WSL 快照，build-iso，Windows 回读 SHA-256，记录源码与锁定身份、耗时。
- [ ] T-05 独立最终复审（owner_stage: review；依赖 T-04；AC-05）
- [ ] T-06 主线合入与归档（owner_stage: merge；依赖 T-05；AC-06）

## 9. 复审记录

2026-12-01 stage:new / revision:1 / outcome:pass / next:work。范围已由用户授权，无必须先询问的新决策。

## 10. 待澄清事项

无阻止本轮执行的用户决策。空间守卫或依赖失败则记录实际错误，保留旧产物；不擅自删除历史 ISO/虚拟盘。
