---
plan_id: PLAN-085
status: archived
feature_name: linux-developer-usability
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-01

plan_revision: 3
supersedes_spec_components: [auto-os-distro/docs/specs/developer-defaults.md]
new_spec_components: []
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: []                   # 受影响的 specs 路径，如 [auto-lang/vm]
current_step: 4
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
本轮交付源码配置、当前机器网络排障，并按用户补充授权通过 SSH 更新当前 VM 与验证 Kimi；不重建/覆盖 PLAN-084 ISO。用户本轮未要求第二次 ISO 构建。

## 3. 技术栈

沿用 NixOS 26.05 锁定源码和 WSL Nix；无 auto-lang/应用仓改动，无编译器回归。

## 4. 需求分析与背景调查

- 用户本轮授权设置默认 vim 别名、排查 Kimi 启动以及 Windows SSH 连接；明确 Kimi 来自 curl -fsSL https://code.kimi.com/kimi-code/install.sh | bash。
- revision 2：用户已配置 SSH 公钥并明确授权登录 visus@192.168.29.131 执行任务，提供本次 sudo 提权凭据。凭据不落文件/日志/Git；先备份 /etc/nixos，再仅更新共享模块、rebuild、以普通用户重新连接验证 Kimi。已观察原共享模块与旧79e1435一致；保留用户 configuration.nix 中自己加入的 Neovim/SSH 和账户/硬件设置。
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
现有机器更新共享模块后 nixos-rebuild switch --flake /etc/nixos#autoos，重新登录以加载 NIX_LD 环境；本轮在用户 VM 以普通用户执行 kimi --version/--help，仍缺库时按实际错误补充。不登录 Kimi 账号或发起模型请求。
revision 3：用户报告直接SSH登录仍需source。现场复现普通登录 shell=-bash、flags=imBHs，PATH无Kimi；远程命令shell自动读取.bashrc因而原G-02漏测。当前无.bash_profile/.bash_login/.profile，.bashrc只有Kimi PATH。以visus身份创建不覆盖既有文件的~/.bash_profile，读取现有~/.bashrc，不改其内容；这是用户登录配置，不把/home/visus写入发行版默认值。补充真实交互SSH和远程命令两种路径验证，不重建系统或ISO。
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
| AC-03 | work | 文档包含查询IP、宿主VMnet8检查、Windows ssh命令、Kimi应用与重新登录说明；记录本次宿主连通性实测，不重装或重分区，原ISO保持不变 |
| AC-04 | review | 独立复核源码提交、规范增量和 work 证据 |
| AC-05 | merge | 按原 M1/084 依赖合入，不冒充本轮重建ISO或安装验证 |
| AC-06 | work | SSH 更新前备份配置，保留用户账户/硬件/根配置，rebuild 成功；新SSH远程命令及直接交互登录中vim alias、Kimi --version/--help均可用，无需手动source；不运行模型任务 |

## 8. 执行步骤

无原生 TODO 工具，按本节/进度消息维护。

- [x] T-01 建立实施树并核对锁定模块（owner_stage: work；AC-01～02）
- [x] T-02 修改共享默认配置与说明（owner_stage: work；依赖 T-01；AC-01～03）
- [x] T-03 包准备、相关检查及 SSH 应用（owner_stage: work；依赖 T-02；AC-01～03、06）
- [x] T-04 独立最终复审（owner_stage: review；依赖 T-03；AC-04）
- [ ] T-05 合入与归档（owner_stage: merge；依赖 T-04；AC-05）

## 9. 复审记录

2026-12-01 stage:new / revision:1 / outcome:pass / next:work。用户授权覆盖本次修复；无必须再问的产品决策。

### 2026-12-01 work 交付（revision 2）

- stage: work / outcome: pass / next_responsible_role: review；T-01～03、AC-01～03/06 完成，work-owned 未关闭项为空。T-04/05、AC-04/05 保留独立复审及合入门槛。
- 唯一实施树 D:/autostack/.wt/os-085/auto-os-distro，branch codex/plan-085-linux-usability；base ad7ba405e672f38da07685646c9c8180353370d8；配置提交24c61cf20a6d31f070ba848c6332eaf8b4f3e4f9，最终文档提交afd459f（工作树干净）。最终提交仅更新实际验证说明，不影响24c61cf上的配置/包证据。
- 修改共享模块：shellAliases.vim=nvim、programs.nix-ld.enable=true；未启用可能改变 init 加载约定的 Neovim 模块。当前包仍为原 Neovim。nixpkgs lock未变。
- Nix 实际求值 G-01 通过：Live/target 均 alias=nvim、nix-ld enable、标准loader、NIX_LD路径、默认基础库及iproute2；target SSH enable/password=true、root=no。
- 相关包已独立准备：nix-ld 2.0.6、ld-library-path、bash、iproute2；原 --offline 准备因 nix-ld 尚无本地缓存失败并枚举其源构建依赖，未启动大规模编译；改为正常二进制替代，仅下载 nix-ld 29.6 KiB、解包67.8 KiB成功，耗时约6.6s。payload独立构建成功=/nix/store/hgn1l4vqrpjm9h50n6z31dr1s452dcsj-autoos-target-config。
- 通过公钥 SSH 登录 visus；真实运行原 kimi --version 复现 stub-ld 错误，exit1。用户明确授权后才应用 guest 配置。
- 备份路径 /var/backups/autonix/plan085.r6OnBG（root0700），含原 /etc/nixos 和原system指针。仅install共享模块；原hash门槛cc63c332e7d8b7bf10e547f44eb365dd3d181747e3d53221b3de1bdead20c13a在写前核对。sudo口令仅交互输入，未落文件/仓库。
- 用户机 nixos-rebuild switch --flake /etc/nixos#autoos 成功，02:44:08Z～02:44:28Z约20s；旧代/nix/store/h85wmzinxigpndzv9xf02xbp5y5jp84v-nixos-system-nixos-26.05.19800101.dirty，新代/nix/store/4y0n4kqv9mvcasdlwamjqpbj6vla1i8m-nixos-system-nixos-26.05.19800101.dirty；SSH会话正常退出，能重新公钥登录。
- 新SSH会话 G-02：ens160=192.168.29.131/24；vim alias=nvim；NIX_LD与库路径已生效；kimi --version=2.8.1，--help正常退出，sshd active。额外vim --version=NVIM v0.12.4；无PTY交互shell产生job-control提示，不影响版本命令成功。
- 用户 configuration.nix SHA-256保持8df399a97ca02807a2348115e6b2493f7390d7754b564c01a4509bad77d8c346；hardware-configuration.nix保持5c4fa72bdfdf517a544d67387c045dcd5b6e2ac29312bf38cff81a7082496f83；lock保持aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba。未改用户根配置、硬件、账户/密码、SSH授权键、Kimi程序和配置；未登录Kimi或调用模型。
- Windows宿主VMnet8经用户管理员操作修复为192.168.29.1/24。复测直连路由、ping1ms、TCP22及OpenSSH_10.5 banner成功；不将这个特定子网写入发行版默认值。
- 原PLAN-084 ISO未改动，本轮未重建ISO、未重装或重分区VM。

| 实际范围 | 结果/计数 | 准备/构建 | 发现 | 测试 | 清理 | 总耗时 |
|---|---|---|---|---|---|---|
| G-01 Live/target相关配置求值 | pass，1个完整检查，无跳过 | 准备好的锁定输入，无测试内构建 | 无枚举 | 4.454121396s | 无临时副作用 | 4.454121396s |
| G-02真实VM新SSH会话的别名/加载环境/Kimi启动/配置保持 | pass，1个完整检查，无跳过 | guest rebuild单独约20s | 无枚举 | 1.4025247s，含SSH连接与命令 | 退出SSH已含总计 | 1.4025247s |
| 最终git diff --check | pass，exit0 | 无 | 无 | 0.0234027s | 无 | 0.0234027s |

| 新case ID | 行为/oracle | profile | 当前耗时 | <=10s |
|---|---|---|---|---|
| G-01（一次性验收） | 实际Nix值/基础库/包/SSH认证设置符合契约 | 锁定Nix离线求值 | 4.454121396s | pass |
| G-02（一次性验收） | 真实公钥SSH、vim别名、Kimi2.8.1版本和help退出成功，配置hash不变 | 已部署用户VM，普通用户 | 1.4025247s | pass |

无新增永久测试套件，无跨仓统一回归。包准备/系统更新单列，未作为每日测试隐式编译。原始证据仅在D:/autostack/plan-artifacts/plan-085/auto-os；guest-verify.log SHA-256=72fde4f80325bc97f124e9f3e329560b7e4ef28830656db783f8e5b1b1b3b687；local-report.json SHA-256=4fa1253e63934e5691a029030dfcc642c61a61dfb98166c399438cd72ff23b02。

### 2026-12-01 revision 3：直接 SSH 登录 PATH 修复

- stage: work / plan_revision:3 / outcome:pass / next:review。同一worktree/分支；最终文档提交55856eec2b6dfdead804c90181b668cf4f5308ab，代码树干净。原 Nix 配置和包未改，复用其既有证据，无理由重跑构建或完整回归。
- 复现：`ssh host command` 可找到Kimi，真实无远程命令、带PTY的SSH登录 shell=-bash、flags=imBHs，PATH不含Kimi。用户账户确实是Bash。原G-02只覆盖远程命令模式，未证明直接登录，这项覆盖缺口已修复。
- 实施：确认.bash_profile/.bash_login/.profile均不存在后，以visus创建权限0600的~/.bash_profile，条件读取原~/.bashrc。noclobber防止覆盖并发新文件，.bashrc先复制到/tmp/autonix-plan085-24c61cf/bashrc.before-login-fix并cmp确认保持。无sudo、无系统/ISO重建，无口令或账号配置变化。
- 真正的新SSH登录自动完成：启动`ssh -tt visus@192.168.29.131`且不传远程命令，由其标准输入在登录完成后执行检查。实际输出LOGIN_MODE=-bash、LOGIN_SHELL=yes；command-v返回/home/visus/.kimi-code/bin/kimi，版本2.8.1、help退出成功、vim alias=nvim。不在检查前手工source，不用bash -lc代替SSH登录。正则只匹配实际输出整行，不把回显命令当结果。
- 原远程命令模式重新连接亦找到Kimi并输出2.8.1；.bashrc与备份逐字节一致。
- 文档加入登录模式差异及现有账户配置，说明home配置不随ISO分发、不覆盖其他账户已有profile。个人设置重启后保留，但未宣称所有未来新用户已经具备初始化策略。

| 本轮检查范围 | 结果/计数 | 准备 | 发现 | 执行 | 清理 | 总耗时 |
|---|---|---|---|---|---|---|
| G-03 真实新建交互SSH登录/定位Kimi/版本/help/vim | pass，1个完整case，无跳过 | 验证脚本已准备，无构建 | 无枚举 | 包含SSH创建/退出 | 含在总计 | 0.9249164s |
| G-04 SSH远程命令/Kimi版本/.bashrc完整性 | pass，1个完整case，无跳过 | 无构建 | 无枚举 | 包含SSH创建/退出 | 含在总计 | 0.5380479s |
| git diff --check（文档） | pass，exit0 | 无 | 无 | 0.082125s | 无 | 0.082125s |

| 新case | oracle | profile | 耗时 | <=10s |
|---|---|---|---|---|
| G-03 | 无手工source的实际-bash登录输出、Kimi2.8.1和help退出成功 | 已修复用户配置、真实SSH PTY | 0.9249164s | pass |
| G-04 | 远程命令启动Kimi且原bashrc保持 | 真实SSH远程命令 | 0.5380479s | pass |

原始证据D:/autostack/plan-artifacts/plan-085/auto-os/login-report.json，SHA-256=3a9a0e6757ccb012e12da11f9f3a50b980bc597171364012cc3561c8eff55f93。无新增永久测试，无统一回归；所有work-owned AC已满足，独立review/merge仍待执行。

### 2026-12-01 final review · PLAN-085:r3

- stage:review / review_scope:final / outcome:pass / next:merge；当前Codex实施会话复审，未声称独立上下文。直接检查本树提交diff、完整Spec、已有实际运行证据和输入身份。
- reviewed_commit=55856eec2b6dfdead804c90181b668cf4f5308ab；base=ad7ba405e672f38da07685646c9c8180353370d8；worktree/branch同§9、干净。锁SHA-256=aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba；修改后developer-defaults.md SHA-256=b2d568bbea91f3fcc5e710a84b8d01e875ca24cf0f4305644b1b9ae4bf5c0b31。
- AC-01 pass：共享模块仅追加vim alias/nix-ld，target未变，复用G-01实际求值4.454121396s。AC-02 pass：相关包/payload已独立准备、G-02真实VM/Kimi启动1.4025247s，未声称模型调用。AC-03 pass：网络说明和VMnet8现场记录一致，未将固定子网写入镜像、原ISO不变。AC-06 pass：根/硬件/lock hash不变且备份路径明确；原远程命令覆盖不足已由G-03真实无远程命令SSH登录0.9249164s、G-04远程模式0.5380479s关闭，个人profile范围如实保留。AC-04 pass：代码/Spec与工作证据一致，无work-owned缺口。
- SD-01在084规则上增加别名/加载器和登录/网络边界；执行日记及本地历史链接由086统一整理为最终规范，不将本轮个人home设置误作ISO全用户默认值。无ledger写入；touched_goals为空因目标定义未改。
- 本复审无新增或重跑产品测试，复用同源输入证据；上述G-01～04均<10s。未构建新ISO，最终ISO/主线检查归086。pending_closeout_gates为AC-05/T-05及086整合、归档清理；原M1未关闭。

### merge · PLAN-085:r3（2026-12-01）

- prepared：r3 final pass绑定55856eec2b6dfdead804c90181b668cf4f5308ab与SD-01；084依赖通过，086扩展后再统一交付。
- landed：distro main ff-only到989f015541d1c68eb1d2682771badd055de34d43，origin/main回读相同；候选1ae5ebd后的唯一改动为M1阶段复审记录。085 range-diff映射24c61cf→90847a4、afd459f→20e4b10、55856ee→cad858f，三补丁完全相等，原历史由已推送autonix-preview-20261201→87813f6保留。
- canonical_verified：main developer-defaults.md SHA-256=45c541319afc5906f9b08212615f97ff7250fa50f2424111d729824fea74b7db，iso-build.md=24857ca3279b60fa69ff92e1456fdb3fcce6bf89a8da2cdacf986433a8c82de3；原别名/nix-ld/网络及用户配置边界在最终规范保留，086增加真实vim和系统Bash规则，未将个人home打包。
- AC-05交付通过，completion_kind:delivered；统一门复用086的最终同源结果，未重复启动；不声称本计划重建ISO。M1全量开放。archived/cleaned回执待实际归档/清理后补齐，此时cleanup pending。

### 实际归档检查

本文件已由git mv移入docs/plans/archive/085-linux-developer-usability.md，原路径消失；status=archived，implementation/review已完成4/5，T-05清理收尾仍pending。归档随本次专属簿记提交进入产品根main后才执行清理。distro delivery=989f015541d1c68eb1d2682771badd055de34d43及最终规范已核对；没有将旧SD-01覆盖回主线。

### 清理回执（部分完成，scratch清理受自动审批阻塞）

- archived已验证：393ce2896c1ec392c196141e09ef5202a97c64bc将本归档提交到产品根main，文件受Git跟踪；distro交付及规范已核对。
- 实施树HEAD=55856ee、干净；移除前pwsh wt-guard clean。git worktree remove、删除临时分支与空os-085组成功；旧提交由已推送87813f6 tag保留且range-diff等价。Linux导出24c61cf在绝对父目录/无symlink/lock核对后删除。现有VM及/var/backups/autonix/plan085.r6OnBG保留，个人profile不改。
- cleaned尚未完成：登记scope D:/autostack/plan-artifacts/plan-085/auto-os，14文件105287 bytes仍保留。安全核对后的scratch递归清理被自动审批以blocked by policy拦截，尚未执行这部分删除；未改工具绕过。关键证据已折入Plan。
- hold=AUTONIX-MERGE-CLEANUP-POLICY；owner=auto-os PLAN-085 merge closeout；registry已登记；解除条件为允许的清理操作重新核对精确scope后删除并补回执。stage:merge / outcome:blocked（仅scratch cleanup），交付/归档保持完成，T-05收尾pending、4/5；后续仅补清理，不重跑源码交付。

## 10. 待澄清事项

revision3的直接交互SSH登录PATH缺口已由G-03/G-04实际关闭；原G-02仅远程命令的覆盖边界保留为历史，无待解决work问题。

本次用户机Kimi2.8.1版本和帮助页已实际启动；Kimi账号登录/模型请求以及其他版本的完整兼容性不在本轮验收。公钥SSH已成功；未单独执行SSH密码认证或重启验证，不将其冒充原M1全部通过。无阻止work交接的问题。
