---
plan_id: PLAN-086
status: archived
feature_name: installed-login-defaults-iso
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-01

plan_revision: 3
supersedes_spec_components: [auto-os-distro/docs/specs/developer-defaults.md]
new_spec_components: [auto-os-distro/docs/specs/iso-build.md]
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: []                   # 受影响的 specs 路径，如 [auto-lang/vm]
current_step: 5
total_steps: 6
---

# [PLAN-086] installed-login-defaults-iso

## 0. 变更摘要

将安装后普通用户密码SSH、vim入口、Bash登录读取用户bashrc固化到下一份ISO。

## 1. 目标

新ISO安装后，使用安装时设置的普通账户/密码SSH登录；root SSH禁止。vim实际入口运行Neovim。默认Bash交互登录能读取用户.bashrc，无需个人手工创建profile；保留自定义登录配置控制权。
不内嵌固定账户/通用密码/主机私钥，不更改磁盘分区或固定NAT子网，不声称完整M1安装验收已通过。
revision2：用户提供11:07:25的system suspend广播，解释后续SSH/Tools失联。将VMware开发默认设为禁止suspend/hibernate/hybrid/suspend-then-hibernate，保持锁屏；防止来宾系统睡眠中断SSH。用户Escape后停止全部控制台输入，等待用户自行唤醒后经SSH应用。

## 2. 架构方案

复用已有target SSH模块；pkgs.neovim.override { vimAlias=true; }提供实际vim命令，保留原shell别名。
在共享programs.bash.interactiveShellInit尾部，仅对login shell、无.bash_profile/.bash_login/.profile且存在可读.bashrc的账户读取用户rc。普通非login shell沿Bash原生读取；已有个人profile继续自行管理rc。系统/etc/bashrc已有防重入标记，用户rc引用/etc/bashrc时不会递归。
此系统级规则随安装payload进入目标，不依赖构建者或visus的home文件；nix-ld继续保留。
VMware专用模块增加systemd.sleep.settings.Sleep四个Allow*为false；它不控制宿主机或VMware外部挂起操作。镜像r1已构建校验，保留为历史，r2新提交/新目录重建。

## 3. 技术栈

锁定现有NixOS26.05、Nix2.35.3、COSMIC、WSL/VMware。无auto-lang或应用仓代码改动。

## 4. 需求分析与背景调查

- 用户本轮要求未来ISO安装即有上述三项；本会话授权已覆盖SSH登录、sudo更新测试VM。普通密码指安装时设置的用户密码，不推断需要内置弱口令。
- revision3：用户明确要求复审并合入主分支，确保以后ISO默认包含配置。范围含084/085/086的顺序复审收口、将main缺少的现有M1预览构建基线一并整合、修正README/路线/构建入口文档；原M1完整验收不减项、不归档。复审在当前实施会话内从实际源码/产物重新构建证据，声明上下文限制，不声称独立会话。原ISO源提交87813f6以不可移动预览tag保留；功能分支按既有纪律rebase到main再ff-only合入。
- 后续挂起无法通过无损唤醒恢复，用户明确选择“允许强制重启并修复”，已告知内存未保存状态可能丢失；授权仅对PLAN-001做一次hard reset，恢复SSH后应用防挂起配置，不重装、不格式化。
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
| SD-02 | add | auto-os-distro/docs/specs/iso-build.md | main只有规划文档 → 主线具备锁定构建/Live/安装payload/目标默认的单源装配和默认项构建门；已有M1整体验收仍开放 | AC-08 |

## 6. 测试设计

原运行验证为一次性配置/alias、临时HOME Bash四种状态和真实密码SSH，均<=10s，依赖在独立构建阶段准备。revision3新增scripts/test-config.py，使用预先求值JSON验证14个合法/非法默认项及管道边界，逐case及包装器均<=10s；测试不调用Nix或编译。ISO/系统部署为显式产物操作单列，未运行跨仓统一回归。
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
| AC-07 | work | VMware配置中四种系统睡眠均被禁止，生成sleep.conf正确；唤醒后通过SSH应用并查询CanSuspend/CanHibernate不可用，不执行实际睡眠测试；新ISO含同一模块 |
| AC-08 | work | main整合候选保留现有ROADMAP/M1验收记录，具有flake/安装payload/构建入口；核心Nix文件与已验证ISO配置一致，求值所指ISO derivation与既有产物相同，文档清楚说明默认行为及预览边界 |

## 8. 执行步骤

无原生TODO工具，以本节及进度消息维护。

- [x] T-01 建立实施树与独立构建空间（owner_stage: work；AC-03）
- [x] T-02 修改默认登录、vim、防挂起规范与main构建说明（owner_stage: work；依赖T-01；AC-01、04、07、08）
  - flake.lib.configSummary与check-config默认项门覆盖SSH、Bash、Neovim、nix-ld和睡眠策略；规范与README描述同一链路，移除执行日记和失效分支说明。
- [x] T-03 准备相关包并验证系统配置、Bash状态、密码SSH及main整合候选（owner_stage: work；依赖T-02；AC-01、02、07、08）
- [x] T-04 构建导出ISO并双端校验（owner_stage: work；依赖T-03；AC-03、04；AC07运行检查因挂起待用户恢复，独立完成构建）
- [x] T-05 独立最终复审（owner_stage: review；依赖T-04；AC-05）
- [ ] T-06 合入与归档（owner_stage: merge；依赖T-05；AC-06）

## 9. 复审记录

2026-12-01 stage:new / revision:1 / outcome:pass / next:work。使用auto-plan:new/work，用户授权覆盖配置、测试部署及新ISO构建，无需再次确认同一范围。

### work T-01～03

- 唯一实施树D:/autostack/.wt/os-086/auto-os-distro，branch codex/plan-086-installed-login；base55856eec2b6dfdead804c90181b668cf4f5308ab；代码提交d9c5bafce2f7ed32596275723a0aea438368936c，工作树干净。实际源码快照/home/visus/AutoOS-builds/PLAN-086来自git archive，lock未改。
- 新vim入口实际包/nix/store/g5h072l0syjvidma4zmvcspw983y33dd-neovim-0.12.4；独立准备下载13.3MiB/解包43.2MiB，并构建包装/提供器。G-01检查真实vim输出及临时HOME/init.lua能加载，证明未接管用户配置，0.115836953s通过。
- 用户VM共享配置写前hash938049a70bb45e35f0cb6e2d831d5f48344e4a9e1665946f9b1bd867485e41e2已核对；/etc/nixos备份/var/backups/autonix/plan086.UGLsok(root0700)。仅更新共享模块，03:02:47Z～03:03:09Z约22s完成rebuild，新代/nix/store/yw8vsj158kwwa0bvpf185rwbx4w3abdf-nixos-system-nixos-26.05.19800101.dirty。用户个人profile、bashrc、根配置、硬件和lock均保持原hash。
- G-02～05实际在更新后VM执行，临时HOME不含visus个人文件：no-rc通过0.019230s；rc-only通过0.019313s；custom-profile通过0.019358s；non-login通过0.018439s。用户rc包含再次引用/etc/bashrc，仍恰好执行1次；无rc时执行0次。临时目录各自核对前缀/非链接后删除，清理含在计时内。
- G-06真实密码SSH：禁公钥认证并限定password，核对已信任主机键，成功获得-bash登录shell，Kimi2.8.1、实际/run/current-system/sw/bin/vim、NVIM0.12.4均通过，完整SSH创建/认证/命令/退出0.575433648s。凭据交互输入为准备阶段，仅内存传递，不落源文件或输出。额外人工密码登录也成功，但未单独精确计时，不冒充自动case数据。
- G-07真实target-payload逐字节核对共享模块/target/lock，并运行原test-installer.py四个既有路径全部通过（两个用户名、安装失败、复制失败），合计0.169432252s。payload=/nix/store/jjd599w2aqb5x004qmzzbvj87mchxanj-autoos-target-config。target实际求值确认ssh/password/PAM=true、root=no、22放行；defaultUserShell=Bash。
- 构建空间适配记录：最初/var/tmp下build-dir被Nix以world-writable父目录拒绝，未伪报成功；改为root安全路径/autonix-build-086。独立WSL调用之间的临时挂载不可依赖，最终在同一root脚本内mount/检查ext4、设置NIX_REMOTE=local（本进程本地store）及build-dir，再构建，EXIT trap卸载。最终启动日志明确/autonix-build-086来自/dev/loop0/ext4，临时盘文件在D盘，非E盘root。
- 完整ISO作业03:04:59Z启动，NIX_CONFIG build-dir=/autonix-build-086/builds，AUTOOS_MIN_FREE_GIB=8、AUTOOS_EXPORT_DIR=/mnt/d/autostack/builds/autonix/PLAN-086；默认脚本门槛仍20，仅此作业按独立临时盘及导出盘预算取8。E盘只新增store输出，原产物不删。

### revision 2 ISO交付与当时运行阻塞（后续已关闭）

- 最终源码87813f68880952f600ae45a1c93c415d4844a918，branch/worktree保持唯一，干净。相比r1仅改vmware-guest睡眠策略和文档；shared/target模块字节未变，G-01～06的Vim/rc/密码SSH证据明确复用，不重复执行无关检查。
- 最终ISO：D:/autostack/builds/autonix/PLAN-086/87813f68880952f600ae45a1c93c415d4844a918/nixos-autoos-cosmic-26.05.19800101.dirty-x86_64-linux.iso；3804708864 bytes；SHA-256=cbda58944925364bb32a1003256933dfc5fc7acd523fe69b281e1dbc9b555446。Linux SHA256SUMS与Windows Get-FileHash一致；manifest.json同目录，LATEST.json指向该提交。
- Nix2.35.3/flake.lock保持不变，锁SHA-256=aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba。r2完整构建+导出03:18:02Z～03:22:58Z约296s，Windows回读4.4371244s。独立D盘16GiB工作卷已验证无loop挂载后删除，旧ISO均保留。结束时D约38.52GiB、E约4.62GiB；不启动新大构建，不删除其他用户产物。
- G-07 r2实际payload=/nix/store/xq9vg3k027ms3h078hzij21zf6vnczz3-autoos-target-config；共享、VMware、target和lock逐字节核对，既有上游安装器4/4路径通过0.123229718s。
- G-08 r2直接只读挂载最终ISO，unsquashfs提取共享、VMware、target三模块与源码逐字节一致；含挂载/卸载/临时目录清理完整0.102595s。不是只检查构建源码。
- G-09配置检查0.0961994s：Live/target四种Allow*均false，生成[Sleep]四项=false；有效的systemd模块设置，无生成凭证或个人home。
- 当前VM原本的桌面空闲挂起发生于11:07:25CST，后续SSH/Tools不可用，不将其归因于source PATH。用户Escape后停止CUA。随后用户反馈不知道如何恢复，已提供Ctrl+G后Shift/Enter或VM->Power->PowerOn步骤。
- 无损尝试仅一次目标MAC的WOL、vmrun unpause以及vmrun start gui，命令返回但未恢复SSH；未reset/强制关机，未改VMX或虚拟盘。等待用户唤醒。apply-sleep.sh已准备好，能备份后只更新VMware模块并rebuild、查询CanSuspend/CanHibernate；未执行，不能把G-09配置证据冒充现场禁用睡眠已通过。
- stage:work / revision:2 / outcome:blocked（仅AC-07现场应用/查询受VM挂起阻塞）；Plan保持executing。T-01/02/04完成3/6；T-03未关闭；独立review/merge仍待后续。ISO交付本身已完成，fresh ISO完整空盘安装未执行，manifest如实标pending。

| 当前检查范围 | 结果/计数 | 准备/构建 | 发现 | 测试 | 清理 | 总耗时 |
|---|---|---|---|---|---|---|
| G-01真实vim/用户init/target选项 | pass，复用r1的1个case | 已独立准备包 | 无枚举 | 已含总计 | 临时HOME含在总计 | 0.115836953s（复用） |
| G-02～05临时HOME Bash四种状态 | pass，4/4，复用r1 | 系统部署单列22s | 无枚举 | 各case完整计时 | 含在各case | 0.019230/0.019313/0.019358/0.018439s（复用） |
| G-06真实密码SSH登录 | pass，1个，复用r1 | 交互凭据准备不落盘 | 无枚举 | SSH创建/认证/命令/退出完整计时 | 含在总计 | 0.575433648s（复用） |
| G-07最终payload及既有安装器 | pass，1个完整检查、4/4既有路径 | 独立构建payload | 无枚举 | 0.123229718s | 含在总计 | 0.123229718s |
| G-08最终ISO内部模块核对 | pass，1个完整检查 | ISO构建单列296s | 无枚举 | 提取和字节比对 | 卸载/目录清理已含 | 0.102595s |
| G-09生成的防挂起设置 | pass，1个配置检查 | Nix求值已在独立准备 | 无枚举 | 0.0961994s | 无 | 0.0961994s |
| Windows最终ISO摘要回读 | pass，双端一致 | 已导出ISO | 无 | 4.4371244s | 无 | 4.4371244s |
| AC-07当前VM防睡眠部署/CanSleep查询 | NOT_RUN，等待唤醒 | 新配置/脚本已备 | 不适用 | NOT_RUN | 不适用 | NOT_RUN |

新增一次性case G-01～09均已列出各自实际耗时，均<=10s，无新增永久套件或跨仓统一回归。r1 ISO与初次读ISO（清理未纳入旧计时0.318918s）保留历史但不代替最终G-08；最终测试包含清理。
证据仅D:/autostack/plan-artifacts/plan-086/auto-os：build-r2.log SHA-256=6c82790d0597d3b53e6333be9f6a1d4c82453e16f0194657b0852070199ea7e2；hash-r2-report.json=9242ffa891bcba03cb2d256ff95335d5968c39d1ee38a804d2c5505397d7d3e7；sleep-check.json=6ecfd767059689dc2b64221aa504aa88bae3f8031bef38fef67e7a778c5cafe8。关键事实已沉淀本计划，原始证据不进Git。

### 2026-12-01 work最终交接：恢复及防挂起现场验证

（以下为revision2已完成的运行交接；revision3根据用户本轮主线交付要求继续，原运行证据未变化部分复用。）

- stage:work / plan_revision:2 / outcome:pass / next_responsible_role:review。T-01～04与AC-01～04/07完成，4/6；T-05/06与AC-05/06保持独立review/merge门槛。最终源码87813f68880952f600ae45a1c93c415d4844a918，唯一实施树/分支保持不变、干净；新ISO及SHA记录见§9，未再改镜像。
- 用户先反馈Ctrl+G/按键无法恢复，随后明确选择允许强制重启并修复。仅对E:/AutoOS/vms/PLAN-001/AutoOS-COSMIC.vmx执行一次vmrun reset ... hard，命令成功；没有重装或格式化。SSH恢复，visus普通账户/授权键继续可用；uptime确认本次新启动。
- 写前核对VMware模块原hash=b47984dbf734d6e74e777dd2884e8a0e265139111b658fe4928742ab7ef3f9f5；备份完整/etc/nixos至/var/backups/autonix/plan086-sleep.wdTDfO(root0700)，仅替换vmware-guest.nix。03:29:52Z～03:30:08Z约16s完成rebuild，新代/nix/store/phymhzcfk1x5z6cq4kr0shwg5537bp3i-nixos-system-nixos-26.05.19800101.dirty。
- 实际systemd/sleep.conf四个Allow*=false；root与普通visus查询CanSuspend、CanHibernate均为s "no"。未执行实际睡眠动作，避免再度失联。锁屏配置未改。
- G-10完整新SSH连接/服务/CanSleep/Kimi/vim/用户配置hash检查通过1.9310727s（含连接/命令/退出）：sshd=active，CanSuspend=no、CanHibernate=no，Kimi2.8.1，/run/current-system/sw/bin/vim存在。VMware新模块hash2857006cfbf1545d0d0a7cbd8e221bba3c521d528b578257285a3d2165234336；configuration.nix/hardware/flake.lock保持原hash。
- r2中原唯一阻塞AC-07已实际关闭，work-owned未关闭项为空；不再按前述历史blocked记录交接。用户Escape后没有继续调用任何CUA工具，后续恢复仅CLI且事先取得明确hard reset授权。

| 新case | 行为/oracle | profile | 完整耗时 | <=10s |
|---|---|---|---|---|
| G-10 | 实际新SSH会话：sshd active、两项CanSleep=no、Kimi版本/实际vim入口/用户配置保持 | 已部署VM、普通用户；构建已独立完成 | 1.9310727s | pass |

G-10无编译/枚举/额外清理，SSH进程退出含在总计；现场系统部署单列约16s，强制重启/等待启动单列为恢复操作，未伪造测试时长。其余本轮测试范围/计数/各case时长沿§9表，新增一次性G-01～10均<=10s，无新增永久测试套件，无跨仓统一回归。
证据D:/autostack/plan-artifacts/plan-086/auto-os/guest-sleep-report.json，SHA-256=8ada8847cf5cc6c276bb1c00ed73de8a151892928b702ac041f68431c6ca9b22。凭据仅交互输入，不入文件或仓库。

### 2026-12-01 revision 3 work 修复与冻结

- stage:work / plan_revision:3 / outcome:pass / next:review。T-02/03完成，work-owned AC-01～04/07/08全部完成；冻结提交1ae5ebd10cd33163c8b34ab54ea4a62209436b9d，同一086树/分支、干净。
- F-MAIN：原5356aae分叉后的15个预览/默认配置提交rebase到main5100ce1ac323f51d40ea26819376f17a04c40f3a；range-diff除首个.gitignore新增块被main既有规则吸收外，其余14个补丁完全相等。最终模块/profiles/installer/configuration.nix/autoos-cosmic-vmware.nix与原87813f6逐字节无差异；main已有ROADMAP及M1完整进度记录保留。
- F-DOC：改README/INSTALL/ROADMAP为主线构建说明；developer-defaults转为持久行为规范，新增iso-build单源装配规范和预览发布身份；未将M1整体标完成。attachments全部忽略，无ledger或原始附件入库。原ISO源87813f68880952f600ae45a1c93c415d4844a918由本地annotated tag autonix-preview-20261201固定，待merge推送。
- 新flake只扩展lib.configSummary，不改镜像参数；check-config改用显式require（Python -O仍有效）并以pipefail传播错误。新增test-config.py消费独立求值JSON，不调用真实Nix或编译；14/14通过，测试本体完整0.215786829s，Windows/WSL外层调用4.3593743s，均<10s。
- 冻结快照/home/visus/AutoOS-builds/review-1ae5ebd来自git archive；显式预备真实summary/ISO out/payload out，无编译，准备单独耗时未观测。ISO out=/nix/store/7x4f69ryzp6g79h7njb5491nh464fmhj-nixos-autoos-cosmic-26.05.19800101.dirty-x86_64-linux.iso；payload=/nix/store/xq9vg3k027ms3h078hzij21zf6vnczz3-autoos-target-config，均等于已交付87813f6产物。因配置及依赖同一，没有重建/改写ISO。

### 2026-12-01 final review · PLAN-086:r3

- stage:review / review_scope:final / outcome:pass / next:merge；reviewer_identity=当前Codex会话，非独立上下文、没有另起代理。复审从冻结源码、实际求值/旧镜像身份、负例和原始源绑定运行记录重建结论；不冒充独立会话复审。
- reviewed_commit=1ae5ebd10cd33163c8b34ab54ea4a62209436b9d；base_commit=5100ce1ac323f51d40ea26819376f17a04c40f3a；worktree=D:/autostack/.wt/os-086/auto-os-distro；branch=codex/plan-086-installed-login；执行检查前后均干净/HEAD未变。依赖084=ad7ba405e672f38da07685646c9c8180353370d8、085=55856eec2b6dfdead804c90181b668cf4f5308ab已final pass，最终range映射纳入合并记录。
- spec_inputs：旧SD-01文档见085冻结hash；新developer-defaults.md SHA-256=45c541319afc5906f9b08212615f97ff7250fa50f2424111d729824fea74b7db（Git blob648bd57d403258806b80837160edb8d0c8952954），新增iso-build.md SHA-256=24857ca3279b60fa69ff92e1456fdb3fcce6bf89a8da2cdacf986433a8c82de3（blob69488df0bd56772242493a35b9eeeb96de676897）；lock保持aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba。SD-01/02均为docs/specs当前行为，符合已授权范围；touched_goals为空因目标定义未改，无索引写入。

| AC | 结果 | 证据/覆盖边界 |
|---|---|---|
| AC-01 | pass | 真实check-config、target求值确认SSH开机/PAM/密码/22/root=no、实际Neovim包和默认Bash规则；复用G-01真实vim用户init |
| AC-02 | pass | 复用同字节模块的G-02～05四种HOME/Bash状态与G-06真实密码SSH；个人profile未打包或覆盖 |
| AC-03 | pass | 已构建87813f6 ISO双端SHA/大小、G-07/08真实payload/ISO内容；候选求值得到同一store输出，未用mock声称fresh安装 |
| AC-04 | pass | README/INSTALL/两规范无固定密码或个人home；5文件16本地链接及diff格式检查pass0.1576578s；Auto→Nix/M1边界明确 |
| AC-05 | pass | 本冻结提交及Spec/实际产物已复核；当前上下文限制如实披露 |
| AC-07 | pass | 四种Sleep默认false进入Live和target；复用G-09/10生成配置与真实VM CanSuspend/CanHibernate=no；未改锁屏，未执行睡眠 |
| AC-08 | pass | 完整构建/安装链和main基线保留；实际ISO/payload同一；F-MAIN/F-DOC关闭，M1仍executing5/10 |
| AC-06 | pending merge-owned | ff-only、远端、归档清理尚待实际完成，不预填pass |

| 本次实际检查范围 | 结果/计数 | 准备/发现 | 执行/清理与完整耗时 |
|---|---|---|---|
| scripts/test-config.py final-summary.json | 14/14，无跳过 | 真实JSON独立求值；无测试内Nix/编译；无枚举 | 本体含临时清理0.215786829s；外层WSL调用4.3593743s |
| scripts/check-config.sh | pass；真实Nix求值及全部默认/隔离断言 | 锁定源已备，不编译 | Linux4.90s；外层调用6.8009544s |
| scripts/test-installer.py 固定上游 + xq9 payload | 4/4旧路径，无跳过 | 上游/包已独立准备，无枚举/编译 | Linux0.06s，含临时清理；外层0.3171383s |
| scripts/test-launcher.py | 4/4旧路径，无跳过 | 模拟OS命令，不启动真实GUI/构建 | Linux0.07s，含清理；外层0.3088783s |
| nix flake check --no-build | 全部3包及2配置求值pass | 无构建；继承boot.zfs.forceImportRoot警告 | Linux20.50s，既有旧门，未伪报成新增<=10s case |
| 文档链接/格式 | 5文件16本地链接pass | 无编译/枚举 | 0.1576578s |

占用等待单列：曾观察AutoIME配置程序构建、AutoUI136测试编译、lang-1172的cargo t ace-native ace-source ace-abi及其musl准备；未启动竞争统一门，期间仅源码/文档检查与无编译的校验器定点测试。13:38:50CST进程复查无cargo/rustc/nextest后才启动本仓统一门。跨多轮等待未独立计时，不虚构总秒数；没有运行跨仓Cargo门。旧X11 GUI探针字节未变，复用M1既有证据，本次未重跑。

| 新case（scripts/test-config.py） | 行为/oracle | 完整秒数 | 结果 |
|---|---|---|---|
| valid | 合法真实summary通过 | 0.013483029 | pass |
| live-ssh-policy-is-separate | Live认证值改变不套用target禁止root规则 | 0.011320116 | pass |
| reject-root-key-login | target prohibit-password仍不满足禁止所有root SSH | 0.011071253 | pass |
| reject-disabled-ssh | target服务关闭必须拒绝 | 0.011534635 | pass |
| reject-disabled-password | 普通密码关闭必须拒绝 | 0.011357010 | pass |
| reject-disabled-pam | PAM关闭必须拒绝 | 0.011389191 | pass |
| reject-closed-port | 防火墙未放22必须拒绝 | 0.011424184 | pass |
| reject-suspend | AllowSuspend=true必须拒绝 | 0.011456403 | pass |
| reject-missing-bash-rule | 缺失Bash默认规则必须拒绝 | 0.012641605 | pass |
| reject-disabled-nix-ld | 关闭加载器必须拒绝 | 0.012441098 | pass |
| reject-missing-vim-command | 缺真实vim包必须拒绝 | 0.013273809 | pass |
| reject-root-with-python-O | Python优化不能绕过root SSH断言 | 0.053863304 | pass |
| pipeline-accept | 实际shell入口接收合法JSON、正常返回 | 0.013881590 | pass |
| pipeline-reject | 实际shell入口传播非法JSON检查失败 | 0.013490566 | pass |
| wrapper | 上述准备/子进程/断言/清理全程 | 0.215786829 | pass |

新case均使用系统Python/dev脚本和预备JSON，无编译，<=10s。新增校验器hash=7ab7ebc2ad26ad37539e4aff6533f1819254b6c235a01ca4251ee08d41d4f988，测试脚本hash=708daba843f9847b6195d917a1ea0e9be073bbc718a89686cb57b176779a7387。原始config-case-report.json SHA-256=0ae2a7993754056355e2b9dbb9068fbd186ae371ce241e7b657a4c8421c005fe，final-summary.json=b232a35299d523421c7d00d58aaec39b87d7ca6e5be504d3cac1aa59547bd1e1，均暂存本Plan scope，关键结果已完整折入本节，merge后删除。

### merge · PLAN-086:r3（2026-12-01）

- prepared：final pass冻结1ae5ebd10cd33163c8b34ab54ea4a62209436b9d，SD-01/02源hash如上；delivery_commit=989f015541d1c68eb1d2682771badd055de34d43。差异严格仅docs/plans/001-nixos-cosmic-iso.md阶段复审记录；git diff --exit-code排除该文件后0，代码、锁、脚本、规范均未变。086实施树wt-guard无reparse，干净。
- landed：distro main从5100ce1ac323f51d40ea26819376f17a04c40f3a执行git merge --ff-only codex/plan-086-installed-login成功，HEAD=989f015541d1c68eb1d2682771badd055de34d43；git push --atomic origin main refs/tags/autonix-preview-20261201成功，ls-remote同main tip，annotated tag peeled=87813f68880952f600ae45a1c93c415d4844a918。原main没有改写或merge commit。
- rebase映射（旧→新）：9c95412→196b61f；8436c9a→72307a9；0ce7ca4→c23f0fb；2a2dc1a→03ea8e6；088353c→c67a85e；91f973f→1424f29；cd7bc1d→2c2313b；79e1435→44b71b8；abab206→abf945b；ad7ba40→cc17c00；24c61cf→90847a4；afd459f→20e4b10；55856ee→cad858f；d9c5baf→2d481ff；87813f6→80f4e96。range-diff首项仅main已有.gitignore不重复创建，其他14项完全相等；运行模块/安装器最终byte diff=0。
- canonical_verified：实际main的developer-defaults.md SHA-256=45c541319afc5906f9b08212615f97ff7250fa50f2424111d729824fea74b7db、iso-build.md=24857ca3279b60fa69ff92e1456fdb3fcce6bf89a8da2cdacf986433a8c82de3，与review值一致；交付commit下代码/锁/检查脚本与已通过统一门1ae5ebd无差异。真实ISO及payload求值身份相等，因此复用现有ISO内容/摘要，不重复20.50s求值或296s构建。
- AC-06主线交付通过；M1仅阶段pass且5/10继续，底层s2idle债保持open，锁屏保留。completion_kind:delivered。没有legacy ledger/索引发布；产品根只提交本计划簿记，其他WIP/已有ahead历史不纳入distro推送。
- archived/cleaned：下面实际归档提交和清理回执待补；仅本Plan登记的auto-os scratch scope可在证据折入后删除，原ISO、M1树、VM磁盘、guest配置备份保留。

### 实际归档检查

本文件已由git mv移入docs/plans/archive/086-installed-login-defaults-iso.md，原路径消失；status=archived，implementation/review已完成5/6，T-06清理收尾仍pending。采用用户AGENTS.md规定archive/，不套用技能模板archived/。本次专属簿记提交归档后再清理，parent main其他WIP保留。distro README已有这三个归档的路径指针，DEBTS的关联链接同步到本归档；睡眠恢复债未关闭。

### 清理回执（部分完成，scratch清理受自动审批阻塞）

- archived已验证：393ce2896c1ec392c196141e09ef5202a97c64bc将084/085/086本归档及DEBTS链接提交到产品根main；原路径消失，归档受Git跟踪。distro main与origin/main=989f015541d1c68eb1d2682771badd055de34d43；原ISOtag远端peeled=87813f6。
- 三树分别复查原HEAD ad7ba40/55856ee、delivery989f015且干净；每树紧前pwsh wt-guard clean、无reparse。标准git worktree remove逐个成功；086分支以-d删除，084/085原历史已由tag保存且range-diff等价，以-D删除本地临时分支；只移除三个空组目录。旧M1 plan-001-dev树仍在79e1435，main树干净。
- Linux临时源码只删本轮7项：abab206、ad7ba40、24c61cf、PLAN-086、PLAN-086-r2、merge-8202250、review-1ae5ebd；对所有路径先验证真实父目录/home/visus/AutoOS-builds、无symlink、lock SHA正确，再删除，全部成功。Nix全局store/缓存、其他M1输入未清理；无GC。已有最终ISO/manifest/LATEST和所有旧ISO、VM磁盘及guest恢复备份保留；最终ISO尺寸仍3804708864 bytes，源87813f6与当前运行装配相同。没有新构建或重启。
- scratch登记scope仍在：084=6文件116834 bytes；085=14文件105287 bytes；086=56文件610458 bytes，共76文件832579 bytes。全部关键命令、身份、结果、逐case时长已折入三个Plan；原始证据无需产品问题hold。最初批量工作树清理命令被自动审批拒绝，缩小为逐树标准Git清理后成功；scratch递归删除的批量与单目录核对命令仍被拒绝，返回仅blocked by policy，未执行删除，无更详细原因，也未改工具绕过。
- 具名操作hold=AUTONIX-MERGE-CLEANUP-POLICY；owner=auto-os PLAN-084/085/086 merge closeout（registry各scope分别登记）；reason=上述自动审批阻塞；closure=允许的安全清理操作重新确认精确scope后删除，刷新registry并将各Plan的收尾task/cleaned回执补齐。底层s2idle产品债独立保持open，本操作hold不代表产品未交付。
- stage:merge / plan_revision:3 / outcome:blocked（仅scratch cleanup）；prepared/landed/canonical_verified/archived已完成，cleaned部分完成。T-06收尾保持pending，5/6，不将未清理报告为pass。后续恢复仅完成这项清理，无需重建或重跑已通过的相同源码门。

## 10. 待澄清事项

revision2的挂起阻塞已关闭：用户明确允许强制重启，恢复SSH后已应用防挂起配置并通过G-10。无work-owned待决问题。revision3最终复审已通过；主线合入、远端与归档清理待merge。新ISO完整空盘安装不在本轮伪造验收。工作盘已安全卸载删除，旧产物保留。

### 本轮初审发现

- F-MAIN（AC-08，已关闭于1ae5ebd复审）：初审distro main=5100ce1仅文档，缺少flake与模块。整合原M1预览构建代码并保留其开放验收，未将M1全量误报完成。
- F-DOC（AC-04/08、SD-01，已关闭于1ae5ebd复审）：初审README仍称实现仅在plan-001-dev，规范包含过时运行叙述/绝对本地计划链接；现已转为持久行为规范和主线构建说明。
- stage:review / scope:final初审 / outcome:needs_fix / next:work。仅修复本轮交付文档与整合，无运行配置改动；最终复审将在修复后的冻结提交执行。该发现不否定既有ISO与运行检查结果。
