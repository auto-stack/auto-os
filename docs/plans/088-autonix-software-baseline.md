---
plan_id: PLAN-088
status: drafting
feature_name: Autonix 默认软件基线与 Install 软件清单
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 3
current_step: 0
total_steps: 9
supersedes_spec_components: [auto-os-distro/docs/specs/developer-defaults.md, auto-os-distro/docs/specs/iso-build.md]
new_spec_components: [auto-os-distro/docs/specs/software-baseline.md]
touched_goals: []
affects: [auto-os-distro/software, auto-os-distro/modules, auto-os-distro/flake.nix, auto-os-distro/installer, auto-os-distro/scripts]
---

# PLAN-088：Autonix 默认软件基线与 Install 软件清单

## 0. 变更摘要

落实[Autonix 默认软件设计](../design/08-software-installation.md)和[软件路线S0](../roadmaps/autonix-software-install.md)：从一份组合源装配Live/安装目标，补齐日常应用、中文输入和维护工具，导出带搜索展示元数据的真实清单，供后续[AutoMan PLAN-006 后台](../../../auto-man/docs/plans/006-install-cli-and-nix-provider.md)及 [PLAN-007 图形界面](../../../auto-man/docs/plans/007-install-app-and-featurepack.md)消费，并交付新预览ISO。

本轮只建立实施合同，不实现代码或创建实施树。可写Install、用户profile适配、开发套件、Auto制品分发分别在S1～S3立项；本计划只读清单不等于应用商店。

## 1. 目标

1. 新镜像安装后普通账户能联网、输入中英文、编辑文本、读图片/PDF、播放基础媒体、鼠标解压ZIP和维护系统。
2. 同一清单决定预装能力、Live-only项和可选项分类，并提供稳定id、title、summary、keywords/category、item_kind、来源/范围/支持状态；装配、导出、未来Install查询共享源，实际Nix配置和payload可对账。
3. 提供普通用户可用的只读清单入口，显示实际包身份、来源、版本/输出路径、范围和Live/target角色，不冒充全机用户软件扫描器。
4. 保留已有SSH/Neovim/Bash/nix-ld/VMware禁挂起与锁屏契约，新ISO的source/lock/SHA明确且旧产物、用户VM不被覆盖。

非目标：可写Install GUI/CLI、用户profile适配、AutoMan签名/解析/事务核心、SDK/AI模型/GPU/容器/数据库套件、Auto→Nix、AutoUI Linux准入、全量替换COSMIC、真机/ARM/离线保证、完整M1关闭和公开发布。

## 2. 架构方案

主改面为auto-os-distro；auto-os维护主计划及产品设计/路线。新增发行software/下的单源清单与必要解析（首选software/catalog.nix），由软件模块及flake只读导出共同消费。稳定ID记录能力、provider、image_role、scope、支持平台、Nix映射和支持状态。包版本来自既有flake.lock，不在文档手写另一份版本表。

COSMIC模块已有应用从实际environment.systemPackages对账，不重复维护第二套corePkgs。Neovim沿用pkgs.neovim.override { vimAlias = true; }，不能用未包装的同名包误判真实vim入口。图形补位和中文输入使用明确模块。

新增只读入口，建议autonix-software list --json，读取构建生成的/etc/autonix/software-catalog.json。读取不触发网络、Nix/Cargo或ensure-built；不接受install/uninstall动作。可选定义若导出，须明确尚未支持安装，不显示假installed/available；S1另接真实可写安装。

flake.nix的target-payload和installer/target-flake.nix必须携带新增模块及所有被引用清单/解析源。Calamares仍现场生成用户、硬件及磁盘配置，不复制Live账户/权限或构建者home。

## 3. 技术栈

锁定现有NixOS26.05、COSMIC、x86_64/VMware UEFI/NAT、WSL Ubuntu22.04与Nix；不为本计划升级flake.lock。Fcitx5中文拼音、已选COSMIC应用和必要单应用补位；沿用Bash/Python配置门，不引入完整Auto/Rust开发工具链作为列清单的运行前提。

Auto生成器未交付前，Nix为唯一可执行组合源。JSON仅作自动生成的只读投影，不手工双写，不放无消费者的Auto配置样板。

## 4. 需求分析与背景调查

### 授权与范围

2026-12-02用户要求继续设计ISO/Install划分、规划Roadmap并做首个计划。本轮授权为设计/路线/计划，不执行代码、安装包、VM操作或ISO构建，不新开代理。后续明确执行本计划时再进入work，核资源/来源及独立测试目标；不能以本次规划视作已执行授权或验收。

revision2授权：用户进一步确认“Launcher搜索安装为主、轻量管理页为辅”，要求更新设计/路线及首批计划。增加搜索展示元数据的单源消费合同，关联089后台与090界面；保持S0软件/安装/输入验收、9任务/10 AC、drafting0/9不变，不把GUI并入088或提前执行代码。

本Plan在auto-os main由scripts/new-plan.sh autonix-software-baseline取号，取前.next-id=088、active/archive/archived最大087，经WSL flock串行后得到088、推进089。此前087占号/WIP保留，不纳入其正文或其他设计/研究。实施证据scope仅D:/autostack/plan-artifacts/plan-088/auto-os/，work时登记retention；当前未创建该scope或实施树。

### 已核实输入

| 输入 | 当前身份/事实 | 约束 |
|---|---|---|
| distro main | E:/AutoOS/src/auto-os-distro，989f015541d1c68eb1d2682771badd055de34d43，干净 | 从当时核实后的main派生，不回旧M1树 |
| flake.lock | SHA-256 aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba，锁nixpkgs cd4ea8d57de1发布源 | 候选包以锁定集求值，不凭最新版网页判定可用 |
| developer-defaults.md | SHA-256 45c541319afc5906f9b08212615f97ff7250fa50f2424111d729824fea74b7db | 原认证/Bash/vim/nix-ld/睡眠规则保留 |
| iso-build.md | SHA-256 24857ca3279b60fa69ff92e1456fdb3fcce6bf89a8da2cdacf986433a8c82de3 | 扩展既有装配和构建门，不另做安装器 |
| desktop-cosmic.nix | 已有Firefox、Git/nano/Neovim/curl/wget/pciutils/usbutils、Noto、Bash和nix-ld | 软件定义接单源，保持现有行为 |
| 锁定COSMIC模块 | 自带Files/Edit/Player/Reader/Screenshot/Terminal、dconf及Orca能力 | 先实测能力/MIME，不能凭包名认定图片/PDF可用 |
| flake.nix / target-flake.nix | payload当前复制两共享模块、target profile及目标flake/lock，导入现场configuration.nix | 新路径及递归引用必须完整进入payload |
| check-config.{sh,py} / test-config.py | 已有默认/权限隔离门，测试消费独立求值JSON | 加软件/输入/角色对账并保留合法/非法控制、pipefail |
| PLAN-062 | drafting，Linux独立应用/RQHost四格未通过 | 不打包未准入Auto应用；图形Install仍受其约束 |
| AutoMan现状 | 管理/工具基础不等于Nix软件市场；auto-man/src/lib.rs的pkg是auto-ui-tools::pkg转发，后者当前面向项目工具包管理器 | 不调用源码工具安装来假装应用profile适配；此Plan不改auto-man/auto-ui/auto-lang |

[DEBTS](DEBTS.md)中s2idle恢复仍open；Orca关闭后桌面输入恢复，锁屏复验未闭环。不能通过关闭锁屏、覆盖有意启用无障碍的用户或删中文输入要求过关。

磁盘预算必须重做：前轮E盘仅约4.6GiB，D盘承担过独立临时盘/导出；本轮未探测现有空间。T-01预算包括WSL store、临时压缩、导出、空白安装盘实际增长和余量。不足时具名阻塞，不擅删旧ISO/VM、迁移用户磁盘/WSL或静默降低空间守卫。

## 5. 详细设计

### 5.1 第一批组合

| 类别 | 必需结果/首选映射 | 装配范围 |
|---|---|---|
| desktop-base | 现有COSMIC Files/Terminal/Edit/Reader/Player/Screenshot与Firefox；图片能力缺口首选Loupe，Files图形解压不满足时用File Roller单一补位 | shared |
| cli-base | 现有包，加ripgrep/fd/jq/file/which/tree/less/zip/unzip、tar/gzip/bzip2/xz/zstd、iproute2/iputils/lsof/psmisc/btop | shared；系统已有工具不重复包装 |
| text-input | 现有Noto + Fcitx5拼音，首选fcitx5-chinese-addons，兼容前端按锁定模块消费 | shared，不打包开发者home |
| service-policy | target SSH及共享Bash/vim/nix-ld、VMware禁睡保留锁屏 | 原scope，不扩成Live通用凭据 |
| live-only | Calamares、Install AutoOS入口、分区安装辅助和临时权限 | 仅Live |
| install-optional | Rust/Python/Python AI CPU/Auto SDK等稳定目录身份 | 不预装完整工具链、PyTorch/GPU/容器/数据库；不宣称已有安装能力 |

T-01有界调查只在锁定COSMIC现成能力与上述补位中选择，记录包属性、MIME、真实功能及闭包增量，不降低图片/PDF/图形解压要求。中文输入或锁屏隔离若需升级依赖/改协议才能满足，带复现及受影响AC返回needs_replan，不盲升或暗减范围。

### 5.2 单源、数据与执行路径

清单至少包含id、title、summary、keywords/category、item_kind（application/environment/system-component）、provider、image_role（shared/live-only/optional）、scope、平台、Nix映射及支持状态；同源输出供搜索和详情使用，不在UI再写包表。导出记录实际求值版本/输出路径、source/lock身份及当前角色。optional、目录支持或软件位于store中均不是用户installed状态；真实 profile 与外部安装由 AutoMan PLAN-006 回读。未知大小明确空缺，不生成假百分比/评分/营销字段。

拟新增software/catalog.nix、必要解析辅助、modules/software-baseline.nix、modules/input-method.nix、scripts/test-software-catalog.py、docs/specs/software-baseline.md。T-01冻结实际文件，不要求建议路径全部建立；不在JSON和模块双写列表。

生产路径：单源清单 → 软件/输入模块 → Live及target-probe真实配置 → flake导出与/etc/autonix → target-payload全部源 → 定制Calamares → 现场目标。各消费者的包身份和角色须对账，漏文件/错误分类不能等装完才发现。只读入口对缺文件/损坏返回明确错误，不发起后台构建。

### 5.3 实施入口

唯一实施树拟为D:/autostack/.wt/os-088/auto-os-distro，branch codex/plan-088-software-baseline，从实际main建立。需要Nix输入时由提交git archive导出Linux真实源码目录，记录身份与权限，不直接把Windows工作树当作Linux原生checkout；无junction/symlink，无另一份review树。

auto-os main只维护共享Plan及路线进度；distro canonical文档在其唯一实施树准备/复审。T-01为当前唯一dependency-ready任务；T-02依赖映射/空间冻结，T-05依赖代码/测试冻结，T-06依赖独立空盘目标/空间可用。无新app clone、无组合gitlink更新。

### 规范增量

| delta_id | action | docs/specs target | before/after rule | rationale | AC |
|---|---|---|---|---|---|
| SD-01 | add | auto-os-distro/docs/specs/software-baseline.md | 无默认目录契约 → 分类/搜索元数据单源、生成清单、只读入口、角色/实际功能边界 | Autonix 的平台映射供 AutoMan PLAN-006/007 共用，目录不冒充安装事实 | AC-01～04/07 |
| SD-02 | modify | auto-os-distro/docs/specs/iso-build.md | 固定两模块payload → 新清单/模块完整源闭包及角色门 | 防止仅修Live、目标漏配置 | AC-02/03/06 |
| SD-03 | modify | auto-os-distro/docs/specs/developer-defaults.md | 已有开发默认 → 加基础软件/中英文/无障碍默认，原策略保留 | 开箱可用并保留用户选择 | AC-04/05 |

当前只提出delta，实施后从真实代码沉淀canonical；不把目标设计冒充已交付Spec。touched_goals为空因未改目标定义，不写legacy specs.json或索引。

## 6. 测试设计

下列验证均NOT_RUN。统一门/准备作业前检查全机测试与编译占用，等待他方结束而不停止其任务。新增自动case及可执行包装器每个完整wall time<=10s，含准备/子进程/清理，逐项记录失败及超限诊断。依赖在独立debug/dev准备阶段完成，测试体无隐式编译。显式ISO构建/导出、人工安装/GUI操作另列，不冒充<=10s自动case。

| ID | AC / 实际入口 | 区分性输入与oracle | 覆盖边界 |
|---|---|---|---|
| V-01 | AC-01/02；导出与check-config | shared/角色/实际版本路径对账；可选SDK不预装；换用 Windows 目标时不能选中该 Nix 映射；同一id的标题/关键词/类型跨Live/target及只读导出一致，缺id/必要搜索元数据拒绝 | 独立预备真实Nix JSON，不在测试内构建，不以optional伪装installed |
| V-02 | AC-01/03/08；清单门 | 重复ID、未知Nix映射、缺必需能力、角色泄漏分别拒绝；恢复合法输入通过；shell失败传播 | 未知包在Nix求值报错，与JSON负例分开，不以mock替代可解析性 |
| V-03 | AC-03；真实payload、原test-installer.py | 新增源/flake/lock字节一致、目标flake独立求值；锁定上游4条成功/失败路径保持 | mock OS不代替磁盘安装 |
| V-04 | AC-02/05；预备system closure及只读CLI | 真vim/用户init、工具代表功能；清单可读、缺失/损坏拒绝、无网络/构建/profile修改 | 不只grep包名 |
| V-05 | AC-06；build-iso及只读提取 | source/lock/size/SHA齐全，双端摘要相同；ISO内源/清单对账；旧产物未覆盖 | 显式构建/导出另计时，不更新锁 |
| V-06 | AC-04/05；新ISO与独立空盘目标 | Live和新装后断ISO启动的target：PNG/JPEG/PDF、合成短音视频、鼠标解压ZIP核内容、编辑保存、中英文输入提交/关闭重开、网络/SSH按原scope通过 | 合成非私密语料；逐项实际GUI，不用旧VM更新代替 |
| V-07 | AC-04/05；目标新用户锁屏 | Orca默认未启用；英文密码完整输入并解锁；中英切换后重复锁屏/解锁；SSH保持、禁睡规则不变 | 不记录密码，不主动suspend，不覆盖现有visus配置或禁锁屏过门 |
| V-08 | AC-07/09/10；文档/归档实际状态 | 设计与S0范围一致，S1仍未交付，链接/格式正确，交付/清理后再更新状态 | 文档检查单计时，无跨仓Cargo门 |

复用既有test-config、test-installer、test-launcher与flake check --no-build，按影响刷新输入，不运行语言/UI全局门。源/锁/配置未变的证据可具名复用；新软件、输入和新装目标必须有新实测。实际安装证据可映射回M1，不给未跑更新/回退项打勾。

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | 单源驱动装配/搜索元数据导出，平台无关 ID 唯一、Autonix/Nix 映射单列、类型/标题/关键词/角色/来源/范围正确一致；合法通过，重复ID/缺元数据/错误映射/缺能力失败；不把目录当安装状态 |
| AC-02 | work | Live/target具备§5.1必需能力，无GNOME/KDE桌面；完整SDK/AI/容器/数据库不预装；只读入口可用且不隐式构建 |
| AC-03 | work | 新增源完整进入payload且字节一致，目标flake独立求值，安装器成功/失败边界保留；target无Live权限/账户 |
| AC-04 | work | 新ISO Live及从该ISO空盘安装、断ISO启动的目标逐项通过文件/媒体/中文输入/锁屏完整密码，不以配置或旧VM代替 |
| AC-05 | work | 原SSH/Bash/vim用户init/nix-ld/禁睡保持，默认Orca未启用、用户选择保留，个人home/密码/密钥不入镜像 |
| AC-06 | work | 新ISO真实构建/导出、双端SHA、source/lock/大小/路径齐全；空间预算和独立测试盘有实据，旧ISO/VM受保护 |
| AC-07 | work | canonical规范/README/发行路线准确，root路线按实测更新；不声称可写Install、SDK或完整M1已交付 |
| AC-08 | work | 新增自动case/包装器<=10s，准备/显式构建/人工验证单列；失败/未跑不隐去，无测试内隐式编译 |
| AC-09 | review | 同一树复核冻结提交/身份、全部work AC及Spec/闭包/角色负例；记录实际上下文，不默认开代理 |
| AC-10 | merge | 线性合入distro main，核canonical/远端；产品根Plan归档入Git、证据折入并清理登记scope/树，M1其余门保持 |

## 8. 执行步骤

实施时有原生TODO工具则登记下列ID；否则以本节/进度消息跟踪。当前只完成new，不预先勾work/review/merge。

- [ ] T-01 冻结映射、源码与空间预算（owner_stage: work；AC-01/02/06）
  - 核实际main/lock/唯一树；有界盘点COSMIC功能、补位/Fcitx路径及包/闭包/盘预算，确认独立空盘目标，不写未知VM。
- [ ] T-02 建立清单与共享装配（owner_stage: work；依赖T-01；AC-01/02/05）
  - 新增单源/必要模块及搜索元数据，保留已有默认/用户边界；同一ID供装配、只读导出及未来搜索消费，不为界面复制包表。
  - 导出平台无关产品 ID 与带 OS/架构/来源的宿主映射；Windows 端可独立提供映射，无需读取本 ISO 或求值 Nix。
- [ ] T-03 打通只读入口与目标源闭包（owner_stage: work；依赖T-02；AC-02/03）
  - 接flake、/etc/autonix和只读命令，payload/目标flake含全部新引用，不伪造安装能力。
- [ ] T-04 完成负例和实际配置/安装器门（owner_stage: work；依赖T-03；AC-01/03/05/08）
  - 独立准备后执行V-01～04及原受影响门，记录逐case时长/失败与身份，冻结代码。
- [ ] T-05 构建校验新预览ISO（owner_stage: work；依赖T-04；AC-06）
  - 空间/占用门后显式构建导出，双端摘要、内部源对账，按提交隔离旧产物。
- [ ] T-06 验证Live与全新硬盘目标（owner_stage: work；依赖T-05；AC-04/05/06）
  - 独立空白目标安装、断ISO启动，V-06/07实际功能/输入/锁屏；保护现有VM，受阻具名pending。
- [ ] T-07 沉淀规范与路线状态（owner_stage: work；依赖T-06；AC-07/08）
  - 同树落实SD-01～03、README/ROADMAP指针，root记录S0真实进度，准备准确交接。
- [ ] T-08 最终复审（owner_stage: review；依赖T-07；AC-09）
  - 核冻结源码/ISO/目标身份和全部AC/Spec，记录实际结论，不因有ISO跳过运行门。
- [ ] T-09 合入、归档与清理（owner_stage: merge；依赖T-08；AC-10）
  - rebase+ff-only，核canonical/远端、Plan归档提交；fresh wt-guard后移树，折入证据并按retention清理，不删用户ISO/VM。

## 9. 复审记录

2026-12-02 stage:new / plan_id:PLAN-088 / plan_revision:1 / outcome:pass / next:work。应用auto-plan:new，r2设计、S0～S4路线与本合同已成文；这只是计划就绪自检，不是实现或独立最终review通过。status=drafting、0/9，运行验证均NOT_RUN；未创建实施树、未运行Nix/Cargo/VM或安装/构建ISO。下个入口T-01，执行前核资源、来源和写入者。

首计划选S0：发行基线已可构建，可独立交付软件/清单；AutoUI Linux及原生Install未准入。先有可用基础镜像与真实数据，再由S1消费，不暗加未实现GUI/制品核心前置。原设计r1的签名Auto应用/后端/更新回退验收保留在S3。

new阶段文档自检：设计/路线/本Plan共3文件、13条本地链接可解析；0～10编号章节齐全、9个唯一T-ID、10条具名AC、仅一份088与.next-id=089一致，pass，完整0.1631905s；git diff --check通过。此为文档检查，没有执行产品测试、编译或构建，不为§6的未来验证填PASS。

### 2026-12-02 revision2衔接

stage:new / revision:2 / outcome:pass / next:T-01。用户批准交互方向后新增§5.2展示字段及安装事实边界，刷新SD-01、V-01、AC-01和T-02，关联089/090。r1的new检查是历史记录；仍drafting0/9，无实现或运行PASS。Install独立原生搜索面板/轻量管理归090，Nix写操作归089，套件页归S2。

本轮文档门pass：设计/路线/088～090共5文件、32本地链接及090设计锚点可解析，三Plan各9任务/10 AC、0～10章节、drafting0/9与唯一编号/next-id091一致；完整0.1570874s，git diff --check通过。无产品测试/编译/VM操作。

2026-12-02 stage:new / revision:3 / outcome:pass / next:T-01。按跨平台范围更新 SD-01、V-01、AC-01、T-02，088 只交付 Autonix 基线和目录映射。

2026-12-05 · 安装产品计划迁至 AutoMan。原 AutoOS 089/090 的消费者分别对应 AutoMan 006/007。此处更新引用，§5～8 的发行基线合同继续以 PLAN-088 r3 为准。

## 10. 待澄清事项

无必须先询问用户的产品划分决策。未知的是T-01实际main/锁变化、查看器/Fcitx能力、空间和空盘预算，均有owner/关闭方法；不足即具名阻塞或明确修订，不把AC-04静默降为求值。后续 Install 专项计划见 [AutoMan 路线](../../../auto-man/docs/roadmaps/auto-install-roadmap.md)。
