---
plan_id: PLAN-085
status: drafting
feature_name: linux-developer-usability
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-01

plan_revision: 1
supersedes_spec_components: [auto-os-distro/docs/specs/developer-defaults.md]
new_spec_components: []
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: []                   # 受影响的 specs 路径，如 [auto-lang/vm]
current_step: 0
total_steps: 5
---

# [PLAN-085] linux-developer-usability

## 0. 变更摘要

补全 Autonix 开发默认体验：vim 全局 shell alias 指向 nvim；启用 nix-ld；记录 IP 查询与 VMware 宿主 SSH 排障。

## 1. 目标

用户在默认交互 shell 中运行 vim 使用 Neovim。通用 Linux ELF 配置具备 nix-ld 加载器和锁定上游基础库；针对官方 Kimi 安装脚本报 stub-ld 错误提供明确应用步骤与验证边界。
确认现有 ip 命令，不为此默认添加 net-tools；不固定虚拟机 IP、不自动安装 Kimi、不读取认证凭证。

## 2. 架构方案

复用原共享桌面模块，设置 environment.shellAliases.vim="nvim"、programs.nix-ld.enable=true。沿用当前 pkgs.neovim，保持用户配置加载方式。
网络问题分离宿主 VMnet8 和虚拟机 sshd；不把宿主网卡错误归因于发行版包管理器。
本轮只交付源码配置和当前机器的网络排障；不自动更新虚拟机、不重建/覆盖 PLAN-084 ISO。用户本轮未要求第二次 ISO 构建。

## 3. 技术栈

沿用 NixOS 26.05 锁定源码和 WSL Nix；无 auto-lang/应用仓改动，无编译器回归。

## 4. 需求分析与背景调查

- 用户本轮授权设置默认 vim 别名、排查 Kimi 启动以及 Windows SSH 连接；明确 Kimi 来自 curl -fsSL https://code.kimi.com/kimi-code/install.sh | bash。
- PLAN-084 实施树干净，ad7ba405e672f38da07685646c9c8180353370d8 已交付 ISO；本计划基于该提交建立独立树 D:/autostack/.wt/os-085/auto-os-distro，分支 codex/plan-085-linux-usability。不改原 084 记录或产物。
- 产品根其他设计/研究/计划 WIP 不纳入提交。独立 review/merge 后续进行，不自动创建代理。
- 锁定上游 nixos/modules/programs/nix-ld.nix：enable 设置 environment.ldso、NIX_LD、NIX_LD_LIBRARY_PATH 及 14 项基础库；不代表所有第三方程序都兼容。
- 锁定上游 Neovim 模块 enable 可能改变用户 init 文件加载约定；本次以 shellAliases 实现用户明确要求的 alias，避免无关配置迁移。
- 官方 Nix FAQ/社区 nix-ld README 确认 stub-ld 是 FHS 加载器不匹配；Kimi 官方文档确认安装脚本下载 kimi 二进制。官网页面为当前事实，不冒充已检查用户本机 ELF 版本。
- VMware Tools 报告 VM=192.168.29.131；Windows VMnet8 原为 DHCP APIPA 169.254.6.124，无 192.168.29/24 路由。vmnetnat.conf 网关192.168.29.2/24，vmnetdhcp.conf 宿主保留192.168.29.1。
- 用户已在管理员 PowerShell 执行 New-NetIPAddress；本会话复测地址192.168.29.1/24、直连路由存在、ping 1ms、TCP22连接及SSH-2.0-OpenSSH_10.5 banner，均通过。未请求/输入用户密码，未宣称已认证登录。
- 可用空间 E: 约10.6 GiB；本轮不启动另一份 ISO 构建。

## 5. 详细设计

共享 modules/desktop-cosmic.nix 添加两项声明；不添加庞大通用库清单，先用锁定上游 nix-ld 默认库。网络文档优先 ip -br -4 addr 和 ip route；NAT 宿主默认无需端口转发，同一虚拟网段前提明确。
现有机器需编辑已导入配置后 nixos-rebuild switch --flake /etc/nixos#autoos，重新登录以加载 NIX_LD 环境；kimi --version/--help 为实际用户机后续验证，仍缺库时按真实错误补充。
独立构建相关运行包与 target-payload，实际运行 shell alias 和 nix-ld/help；以实际求值确认 Live/target 新选项及原 SSH 边界，无伪造真实 Kimi 登录/联网会话。

### 规范增量

| ID | action | target | before/after | AC |
|---|---|---|---|---|
| SD-01 | modify | auto-os-distro/docs/specs/developer-defaults.md | 补充 vim alias、nix-ld 默认、IP/宿主路由排障、Kimi 应用步骤与验证边界 | AC-01～03 |

## 6. 测试设计

无新增永久测试套件；一次性配置检查 G-01 <=10s，预构建独立准备的包用于 shell/加载器检查 G-02 <=10s。记录准备与验证分开耗时，不在日常检查里隐式构建。
仅执行相关 Nix/文档检查，无跨仓统一回归。独立最终 review 使用同一树后续进行。

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | 实际求值 Live/target vim alias=nvim、nix-ld enable/loader/env/基础库存在；原 target SSH 认证边界不变 |
| AC-02 | work | 实际包/配置 payload 构建成功；预构建 shell 正确展开 alias，nix-ld 可启动；默认 iproute2 可用；不宣称未执行的用户机 Kimi 测试 |
| AC-03 | work | 文档包含查询IP、宿主VMnet8检查、Windows ssh命令、Kimi应用与重新登录说明；记录本次宿主连通性实测，不碰原ISO/虚拟盘 |
| AC-04 | review | 独立复核源码提交、规范增量和 work 证据 |
| AC-05 | merge | 按原 M1/084 依赖合入，不冒充本轮重建ISO或安装验证 |

## 8. 执行步骤

无原生 TODO 工具，按本节/进度消息维护。

- [ ] T-01 建立实施树并核对锁定模块（owner_stage: work；AC-01～02）
- [ ] T-02 修改共享默认配置与说明（owner_stage: work；依赖 T-01；AC-01～03）
- [ ] T-03 包准备、相关检查及提交（owner_stage: work；依赖 T-02；AC-01～03）
- [ ] T-04 独立最终复审（owner_stage: review；依赖 T-03；AC-04）
- [ ] T-05 合入与归档（owner_stage: merge；依赖 T-04；AC-05）

## 9. 复审记录

2026-12-01 stage:new / revision:1 / outcome:pass / next:work。用户授权覆盖本次修复；无必须再问的产品决策。

## 10. 待澄清事项

用户机 Kimi 的具体版本/完整依赖尚未现场检查，不据截图承诺完整兼容；当前确认的 stub-ld 阻塞通过 nix-ld 配置解决，后续按真实启动结果继续排查。SSH 已连到服务，但用户密码认证由用户自行完成。
