---
plan_id: PLAN-093
status: archived
completion_kind: delivered
feature_name: Aunix 品牌素材准备与发行验证
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
current_step: 8
total_steps: 8
supersedes_spec_components: [auto-os-distro/docs/specs/iso-build.md]
new_spec_components: [auto-os-distro/docs/specs/branding.md]
touched_goals: []
affects: [auto-os-distro/modules, auto-os-distro/profiles, auto-os-distro/installer, auto-os-distro/flake.nix, auto-os-distro/branding]
---

# PLAN-093 Aunix 品牌素材准备与发行验证

## 0. 变更摘要

在第二阶段为现有 NixOS + COSMIC 会话准备 Aunix 品牌素材。三套主题以现有国风主浅色、主深色和「悬岩潮汐」为起点。**新增位图创作和需要重构图的衍生版使用 OpenAI GPT 图片生成能力**，成品经选图、导出和来源登记后进入同一份发行素材目录。先在已安装 VM 验证主题和系统默认，再用候选 ISO 验证介质与全新安装。

## 1. 目标

1. 交付三套桌面主题及发行所需的系统标志、登录画面、启动介质、Calamares、帮助和发布素材。对现有第三方图标、字体、光标、声音及文档逐项确认保留或替换。
2. 保留能核验 GPT 图片生成或编辑的提示词、输入、输出身份与审核记录。三套主图沿用已选方向，适合二次使用的素材统一从审阅过的母版导出。
3. Live 与安装目标从同一套素材和默认配置装配。新用户能看到发行默认，已有用户能继续使用自己的配置。候选镜像覆盖当前 UEFI 与 BIOS 启动入口及 VMware UEFI 空盘安装。

发行品牌接入与 COSMIC 应用、Config、Launcher、Desktop 和 compositor 的替换并行。AutoOS 会话迁移、新 Install/商店、闭包瘦身和正式发行版本由后续计划承接。候选 ISO 只签收本计划的品牌触点。

## 2. 架构方案

产品根 `auto-os` 持有主计划、已查实的来源和素材方向。发行仓 `auto-os-distro` 持有经选定的母版、派生文件、资产清单和 Nix 装配，后续 AutoOS 会话沿用同一素材。拟新增 `branding/` 与共享品牌模块，由 `profiles/live.nix`、`profiles/target.nix` 共同导入。实际目录及默认配置入口由 T-01 按锁定版本验证后确定。

桌面默认和 Greeter 内嵌回退分别接入。系统级图标保留正常 XDG 继承及上游组件身份。Live 专有的引导主题、Calamares 品牌目录和安装入口通过 Live 配置及现有安装器包装器消费。安装目标所需模块、素材和依赖随 `target-payload` 进入现场 `/etc/nixos`。

## 3. 技术栈

- 图像制作使用 ChatGPT/Codex 的 **内置 ImageGen（GPT 图片生成与编辑）**。实际位图生成调用为必需证据。保留确认可用的原画供后续版式使用。缩放、编码、尺寸导出和图标栅格化可用确定性工具。
- SVG 作为发行 Logo 和小尺寸图标的可编辑源。字标、题字和界面可翻译文案单独制作。第三方字体、图标等用现有可审计的上游包和随附许可。
- NixOS 26.05、COSMIC 1.2.0、锁定 nixpkgs、Calamares NixOS 扩展、x86_64。沿用发行仓配置求值、payload、安装器测试和构建入口，以及 VMware 或同等支持启动模式的测试 VM。

## 4. 需求分析与背景调查

2026-12-02 用户要求建立计划跟踪 Aunix 品牌素材的准备与生成，明确要求使用 GPT 图片生成能力。会话已明确在第二阶段推进，保留两张上一版国风主图，并将「悬岩潮汐」用于墨绿／近黑的第二套深色。此前已授权并完成源码基线本地标签及 ISO 只读盘点。本轮登记计划。制作、配置接入和候选镜像验证由 work 执行。

2026-12-02 用户以 `/goal 完成计划OS-093` 授权 r1 范围内的实施、独立复审、有限修复、合入和归档清理。Aunix 用于内测候选，公开发行名称及素材授权仍按 §10 裁定。

| 来源 | 已知事实及使用方式 |
| --- | --- |
| [ISO 实物盘点](../../research/aunix-branding.md#预览-iso-实物盘点) | 已直接读取镜像、EFI FAT 和 SquashFS。预览标签 `autonix-preview-20261201` 指向 `87813f68880952f600ae45a1c93c415d4844a918`，ISO SHA-256 为 `cbda58944925364bb32a1003256933dfc5fc7acd523fe69b281e1dbc9b555446`。品牌工作起点对应本地 `aunix-pre-branding-20261202`，提交 `989f015541d1c68eb1d2682771badd055de34d43`。 |
| [发行装配规范](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/docs/specs/iso-build.md) | `flake.nix` 显式复制两个共享模块、target profile 和 flake/lock。锁定 nixpkgs 提交 `cd4ea8d57de16f4810bc5f14207bac45fbf19f67`，lock SHA-256 为 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`。现有规范覆盖装配和开发默认，发行素材的权属、命名、覆盖和验收合同待新增。 |
| [AutoOS 主题规范](../../specs/shell/host-theme-policy-and-delivery.md)与[壁纸规范](../../specs/shell/showdesk-wallpaper.md) | 后续 AutoOS 宿主已有主题选择、覆盖和壁纸选择语义。当前阶段为发行素材和 COSMIC 的适配，AutoOS 运行时适配随会话迁移推进。 |
| 两张用户参考图 | 项目提供 PNG 均为 1672×941。浅色为米白品茶图，SHA-256 `20c7ee3bc95933c38d915d7117d30793435a0d36e9de9c5318519e39df452611`。深色为紫雷剑士图，SHA-256 `654121e5878a987e24c0cab2c1e48f18609afe9c7d458542b32d9801fdd9d3f6`。当前附件在临时目录。T-01 先保全原始字节和证据，区分可授权母版和评审参考。 |
| [「悬岩潮汐」素材说明](../../../assets/aunix/README.md) | 已有 GPT 生成 PNG、完整提示词和色板。原图 SHA-256 为 `58ea8b345e27e418e9e870ff86bb88370bcd5c823d7f17286d177bac440be6eb`。该结果可供选图，work 仍须完成本轮生成与验收。 |
| [PLAN-088](../088-autonix-software-baseline.md) | 同一发行仓的默认软件与 Install 清单计划，也改 `flake.nix` 和 target payload。两项制作可并行。接入之前核对最新主线并协调共享文件，复审绑定实际合成后的提交和同一份输出。 |

ISO 中 `cosmic-bg` 默认 Orion JPG 与 Greeter 内嵌 JPEG 字节一致，加载路径各自独立。Live 自动登录与安装目标手动登录分属两个 profile。UEFI 启用 GRUB 品牌主题并带备用背景，BIOS 使用 ISOLINUX 独立背景。Calamares 实际选择 `branding: nixos`，还有 NixOS 雪花、蓝侧栏、三张幻灯片、支持链接以及独立的 Live 入口。锁定配置未启用 Plymouth。

## 5. 详细设计

### 交付素材

| 项目 | 工作范围与供货要求 |
| --- | --- |
| 主浅色与主深色 | 浅色沿用米白品茶及橙红／米白黄，深色沿用紫雷剑士及靛紫／近黑。每套交付桌面壁纸、同源缩略图和明暗对应色板。登录用构图预留表单和状态区。现有原画的再分发、题字印章和参考来源无法核实时，保留视觉方向，使用经核验输入重新生成可用版本。 |
| 第二套深色 | 「悬岩潮汐」使用墨绿／近黑。作为可明确选中的额外深色主题。工作阶段先验证 COSMIC 的实际导入／切换路径及壁纸和主题关联，再落发行默认。 |
| 标志与登录 | 发行标、文字标、单色和小尺寸图标，覆盖 About、默认头像、安装入口和启动装饰。交付适合首次登录回退和锁屏的画面。GPT 可生成头像、插画和构图样稿，定稿标志提供编辑源、单色版和小尺寸导出。用 Aunix 工作名出内测样稿。 |
| 启动介质与安装器 | UEFI GRUB 标志、主题和备用背景，BIOS 使用 4:3 出图及独立菜单。准备 Calamares 欢迎图、窗口／侧栏图标、安装中插画、完成页和链接，核对发行名称、ISO 文件名／卷标和相关菜单字段。BIOS 与 UEFI 的背景分别适配。 |
| 文档和保留素材 | Aunix 欢迎语、入门、安装和恢复入口、署名与许可证。截图在选定实现上重拍。覆盖现有壁纸、字体、图标、光标、声音和上游文档，清单记录每项为替换、合规保留或实际未启用及其原因。 |

每张进入交付的图片记录母版、派生用途、尺寸、格式、SHA-256、作者或项目来源、输入素材来源、使用及再分发状态。**实际完成至少包含使用 GPT 生成或重构的登录用途图，以及面向安装器的图像素材**，记录实际工具、生成日期、提示词、参考图及角色、选中的原始输出路径或稳定记录与最终文件映射。若原图和生成衍生同时保留，各自列证据。清单跟随可发布字节，运行时与构建阶段读取本地素材。

### 生产接入与复验

1. 以锁定 COSMIC 的系统默认和用户配置优先级为准，验证三套壁纸、主题和字体的消费方式。新账号获默认，已有用户的主题、壁纸和字体选择继续生效。内嵌 Greeter 资源经 Nix 包进入真实登录，登出重进或重启目标的观察结果分别记录。
2. Live 与安装目标共享品牌版本和资产摘要。公开名称、Logo、About 和帮助使用同一套物料。ISO 卷标随引导配置变更并验证启动。系统识别字段、上游署名和安全配置按真实消费者职责维持。
3. `target-payload` 包含安装目标引用的所有模块和素材。Live 安装器素材及临时账户配置留在 Live 侧。利用独立克隆 VM 验证默认、新旧用户和回退，通过后用同一配置构建候选 ISO，进行启动与空盘安装。

### 规范增量

| delta_id | action | docs/specs target | before/after rule | rationale | acceptance IDs |
| --- | --- | --- | --- | --- | --- |
| SD-01 | add | auto-os-distro/docs/specs/branding.md | 发行素材零散 → 统一登记来源、图像生成证据、默认与覆盖、各发行触点 | COSMIC 与后续会话复用品牌素材 | AC-01～05 |
| SD-02 | modify | auto-os-distro/docs/specs/iso-build.md | payload 固定路径 → 含品牌共享模块及引用素材，Live 专有项单列 | 验证介质和新装目标一致 | AC-04、AC-06 |

## 6. 测试设计

下表定义回放入口，执行结果见 §9。记录源提交、锁、候选图或 ISO 摘要、实际入口和截图。自动快检复用既有配置、安装器和镜像检查脚本，构建及 GUI 验证作为独立作业记录。

| ID | AC 与输入 | 实际入口与可见结果 |
| --- | --- | --- |
| V-01 | AC-01、02。资产清单含一张实交付 GPT 图、一个复用原图及一个去掉关键来源字段的受控样本 | 检查清单和文件字节，可从生成提示、输入、工具记录追到实际输出与派生版。缺文件、摘要不匹配或缺来源记录的样本被发现。 |
| V-02 | AC-03。三套主题，16:9 和 4:3 桌面及一个高 DPI 设置，含中英文、等宽样例、Emoji 和系统提示 | 现有安装目标的隔离测试账号通过实际 COSMIC 设置切换。截图能读出表单、焦点和状态，壁纸与所选主题对应。实际字体回读与视觉结果可对账。 |
| V-03 | AC-04、05。干净账号与有自定义壁纸及字体的已有账号，加无用户壁纸的 Greeter 路径 | 以候选 Nix 配置暂时激活隔离 VM。在新账号读到默认，旧账号设置仍有效。登录前回退、锁屏、切换用户、重启后登录分别回读。用现有配置门回归账户、SSH 和禁睡保留锁屏。 |
| V-04 | AC-04、06。候选 Live/target 求值、实际 payload 和去掉一个被引用资源的隔离测试副本 | 求值、安装器和构建前核对。正式 payload 目标依赖齐全且哈希对应，故障副本因缺文件或不可解析失败。Live 专有资源和账户规则未进入目标。 |
| V-05 | AC-06。候选 ISO 的 UEFI 与 BIOS 启动、UEFI 安装至空白盘 | 实际对照启动标志、Live 桌面、Calamares 欢迎／安装中／完成页。断开 ISO 后首次单独从磁盘启动，看到 systemd-boot 候选条目、能手动登录和锁屏，目标默认素材与清单一致。复核旧 ISO 摘要。 |

## 7. 验收标准

| ID | owner_stage | 通过口径 |
| --- | --- | --- |
| AC-01 | work | ISO 盘点中的每个发行触点都有具体处置及可验证文件，交付字节可由清单追到出处、许可状态和修改。 |
| AC-02 | work | GPT 图片生成或编辑实际完成登录用途图和安装器图像，最终入包文件能回溯实际生成记录与产物。 |
| AC-03 | work | 三套主题可用实际界面切换，视觉方向符合约定，截图覆盖裁切、文字、状态、字体和图标可读性。 |
| AC-04 | work | Live 和安装目标同源，新账号默认生效，旧账号自定义保留。安装 payload 的目标素材引用完整。 |
| AC-05 | work | 在隔离的已安装 VM 实测 Greeter、锁屏及重新登录，保留原有网络、SSH、认证和开发默认行为。 |
| AC-06 | work | 带 source/lock/SHA 的候选 ISO 通过两个引导入口及一次独立 UEFI 空盘装机。断开 ISO 后验证目标品牌及可用性。 |
| AC-07 | review | 在同一实施树独立复核 AC-01～06、证据与候选提交绑定、跨仓边界及可沉淀规范。 |
| AC-08 | merge | 归档实际交付和验证版本，更新两个仓的路线关联，保留已存在的标签和旧预览产物。 |

## 8. 执行步骤

有 native TODO 工具时，在 work 开始前登记以下任务 ID。当前首先执行 T-01。拟用 `D:/autostack/.wt/os-093/auto-os-distro`、分支 `codex/plan-093-aunix-branding`，从已确认的发行 main 建立。计划状态留在 auto-os 主检出。work 读取实际提交并明确 PLAN-088 共享文件的接入次序。计划证据归 `D:/autostack/plan-artifacts/plan-093/`，执行时建立实际目录。

- [x] T-01 冻结素材清单和验证入口
  - `owner_stage: work`。核对基线标签、三张参考图字节、ISO 实物清单和锁定消费者。逐项冻结来源状态、文件槽位、GPT 参考输入与测试环境。复核空间及 VMware 测试目标。覆盖 AC-01 和后续入口。
  - 三张参考图及旧 ISO 的 SHA-256 与 §4 一致。原品茶／剑士各保全于证据目录，作为文字方向审阅参考。已核对锁定版 COSMIC 配色导入、壁纸配置、Greeter 内嵌资源、引导和安装器入口。实验使用专用 VMware 虚拟机和空白磁盘。
- [x] T-02 用 GPT 生成壁纸衍生图与安装插图
  - `owner_stage: work`。依赖 T-01。保留原画，以 GPT 图片生成或编辑完成登录构图和安装器插图，选图并导出各用途和缩略图。登记真实生成记录。覆盖 AC-01、AC-02。
  - 已生成独立登录图、安装插画及品茶／紫雷重绘，悬岩潮汐原始字节复用。母版、提示词、输出身份和各派生图的 SHA-256 记录在发行实施树的 `branding/manifest.json`。
- [x] T-03 完成发行标识与文档素材
  - `owner_stage: work`。依赖 T-01，可与 T-02 并行。交付主题色板、字体、Logo、字标、各规格图标、启动物料及双语欢迎／帮助稿。把 T-02 的相关选图纳入统一清单。覆盖 AC-01、AC-03。
  - 发行 SVG、单色标和 16～256 px 图标、三套色板及缩略图、独立启动背景、Calamares 插画和双语帮助已入实施提交。实际显示与字体仍由 T-05/T-06 验收。
- [x] T-04 接入 COSMIC、Live 和目标 payload
  - `owner_stage: work`。依赖 T-02、T-03。落地发行资产、品牌共享模块及 Greeter 资源，接入现有 Calamares 和引导，验证可读配置、已有默认和实际 payload。覆盖 AC-04、AC-05。
  - `7b138cc` 对应的 payload、Calamares 和运行时构件已构建并核对。系统配置、安装目标和旧用户 GUI 行为继续走 V-02/V-03/V-05。
- [x] T-05 验证已安装 VM
  - `owner_stage: work`。依赖 T-04。通过隔离账号和 VM 克隆运行 V-02、V-03，记录截图和实际主题切换回读。覆盖 AC-03～05。
  - 独立 VMware 已安装系统以旧配置启动，写入对照账号壁纸和字体后再升级。已在真实 Greeter、锁屏和新账号 COSMIC 外观界面核对，截图和文件摘要见 §9。
- [x] T-06 验证候选 ISO 与空盘安装
  - `owner_stage: work`。依赖 T-05。通过现有 `scripts/build-iso.sh` 构建独立候选，运行 V-04、V-05。覆盖 AC-04、AC-06。
- [x] T-07 独立复审素材及发行接入
  - `owner_stage: review`。复核选图来源、实际消费、发布摘要和拟沉淀规范，记录当前实施提交和结论。覆盖 AC-07。
- [x] T-08 合入规范并归档计划
  - `owner_stage: merge`。归档已复审交付，核对产品根和发行仓链接、既有标签、产物和清理凭据。覆盖 AC-08。

## 9. 复审记录

2026-12-02 · stage: new · PLAN-093 r1 · outcome: pass · next: work T-01 · 新增 T-01～T-08、AC-01～AC-08。当前为 drafting 0/8，生产素材及运行门待执行。

2026-12-02 · stage: goal · plan_id: PLAN-093 · plan_revision: r1 · round: 1 · from: drafting · to: work · status: executing · outcome: pass · worktree: `D:/autostack/.wt/os-093/auto-os-distro` · branch: `codex/plan-093-aunix-branding` · commit: `989f015541d1c68eb1d2682771badd055de34d43`（实施基线） · next: work · 授权来自 `/goal 完成计划OS-093`，覆盖 r1 完整交付。

2026-12-02 · work 检查点 · T-01/T-02 · 发行仓主检出为 `E:/AutoOS/src/auto-os-distro`，远端 main 及本地基线标签均核至 989f015，旧预览标签剥离到 87813f6，lock 和旧 ISO SHA-256 与 §4 一致。PLAN-088 r3 为 drafting，发行仓未见 088 实施树，合入前再核共享文件。锁定 COSMIC Settings 的配色导入与壁纸写入是独立路径，发行预设拟沿用两路；系统默认通过同源共享配置，用户主动选择才写个人配置。VMware 验证仅使用 OS-093 新建空盘虚拟机。参考图位于 `D:/autostack/plan-artifacts/plan-093/inputs/`，SHA-256 见 §4。ImageGen 的登录／安装原图 SHA-256 分别为 `c7b04fcb5edb3ea40edaa927c136c6497edaa028a3f5f7e41367e55267fec5fa1` 和 `de16994d7528148171ea0b057dff9259f524ec07c975ba81253c5197d06cf61b`。

2026-12-02 · work 检查点 · T-03 · 发行树检查点 `28ed11b28a35f5d94bc545f15cad9eb82ff8989b`。素材清单正例 `python scripts/check-branding.py branding` 验证 31 项（0.2598251 s），登录母版缺提示词样本被拒绝（0.1194868 s，exit 1）。使用锁定 COSMIC Settings CLI 实际导入三份生成 RON，见证据目录 `current-prep.log`。Nix 原配置门已过，T-04 构建与 payload 查验继续。T-05/T-06 的 Aunix 运行验收均待执行。

2026-12-02 · work 检查点 · T-04 · 发行树 `7b138ccf9823d5686e28877c52ab13b2b78e3954`。实际 `target-payload` 的共享素材 diff、brand 模块、锁与署名逐字节一致，Live 目录和 Live profile 均缺席。Calamares 实际扩展选中 `aunix` 且欢迎图与素材吻合；Greeter ELF 内登录 JPEG 与头像 PNG 各匹配一次（0.078701 s）。V-04 删除 tide 后对真实 target toplevel 求值明确报缺失且 exit 1（6.237 s）。

本轮现有检查均以已准备的真实源和 payload 执行。安装器生成器 4 个通过（0.242 s），启动器行为 4 个通过（0.230 s），配置门反例套件通过（0.673 s），共享素材 diff 通过（0.219 s）。首次安装器回归调用漏文件参数，随后以锁定上游 `modules/nixos/main.py` 与实际 payload 重跑通过。另有形态核对、构建与 GUI 作业，详见证据目录。

2026-12-02 · work 检查点 · T-05 · 候选源码 `c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6`。对照 VM 的旧 ISO 先在独立空盘生成安装配置。旧安装器经慢缓存续跑后复现 `Path "/tmp" is world-writable or a symlink`。以安全挂载点完成对照安装并从硬盘启动，随后发现 Windows 管道为测试密码附加 CR，已通过同一只读旧介质修正测试账号后回到硬盘。发行改动将 Calamares 的 `TMPDIR` 固定到 Live 管理的 root 所有 `/run/autoos-installer`，该临时目录不进入安装目标。真实 GRUB 主题已构建。最终 launcher 回归 4 个通过（含 WSL 启动共 3.229 s），验证调用者传入的 TMPDIR 被覆盖。镜像构建及标准 Calamares 全流程仍由 T-06 验证。

V-02/V-03 · 已安装闭包 `p6ain7cf9p01f53g12i2vnpg25d4fl34-nixos-system-nixos-26.05.19800101.dirty`。新账号初次桌面为 Violet Thunder。真实外观按钮切换 Tea House（1920×1080、100%）、Basalt Tide（1280×960、100%）和 Violet Thunder（1920×1080、150%）后，用户配置的 mode、主题名和壁纸路径逐项匹配。截图显示中英文、等宽及彩色 Emoji，Fontconfig 回读 Noto Sans、Noto Sans Mono、Noto Sans CJK SC、Noto Color Emoji。旧账号壁纸及 UI 字体摘要分别为 `5f03ee1fb7a8d7085e5c3a6170b1dea376ff66eb631e07668acf98279f76c781`、`97fc7a41f950e26017ebffa3f34af079b95dfd1736b9b1cd3c09c5700085ef84`，升级前后相同。重启后的 Greeter 显示新回退图和默认头像，旧账号实际显示自定义地球图、上锁后仍沿用并可解锁，注销后在 Greeter 切到 fresh 并成功登录。NetworkManager 和 SSH 均 active，登录所用账号正常通过密码 SSH，CanSuspend/CanHibernate 均为 `no`，Vim 入口存在。目标共享摘要文件的 SHA-256 为 `b494778880dd2c547e912bf16c71109a6a367fce7feab50fa8182eac2df719d3`。截图在证据目录的 `vms/installed/`。

2026-12-02 · T-06 尝试 1 · `c37ee8e2` 的 Windows 源码快照生成初测镜像，Linux Nix 输出与 Windows 导出 SHA-256 均为 `a795a2d7471808b304aba28ec77145230c0f9b6813d93a58f3f1246dc2b48977`，3,804,708,864 字节。WSL 对 NTFS 分片文件执行 `cmp` 返回 EIO，随后用两端独立 SHA-256 完成同字节导出核验。该镜像 BIOS/UEFI 均进 Live，GRUB/ISOLINUX 标志、初测安装器欢迎和进度图可见，`/run/autoos-installer/calamares-root-*` 实际作为 ext4 安装根。空盘安装达到 95%，开始重编 COSMIC Settings 后 VM 无法正常应答 SSH，已停止该独立测试机。初测镜像转入本计划 scratch，保留旧公开预览产物。

2026-12-02 · T-06 尝试 2 预检 · 同一提交从 Git 归档直接还原到 WSL ext4，素材按 Git 非执行位构建。正例和错误构建快照的对照已验证。初测 Live 的素材在 Nix store 为 0555，安装器复制后的普通文件为 0644，导致目标请求新 derivation。修正后 Live 与 target-probe 求值均为 `47hysz5alkgq8nyaxwf43lg6sbgkf42j-cosmic-settings-1.2.0.drv` 和 `9mi5s0qn96ba3b51cgs13i9yc1wk8zsm-cosmic-greeter-1.2.0.drv`。Settings derivation 与初测安装器实际请求的目标构件一致。正在以同一提交构建最终候选，V-05 重新从两个引导入口与另一块空盘执行。旧预览 SHA-256 仍为 §4 记录值。T-05 截图摘要索引 `installed-evidence.sha256` 的 SHA-256 为 `6c494e20f0479da58449df7354949f89220386f63aafe8c7aa70846cbcbd6f8c`。

2026-12-02 · stage: work · PLAN-093 r1 · outcome: pass · commit: `c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6` · V-01～V-05 已取得验收证据 · next: final review。执行使用 `D:/autostack/.wt/os-093/auto-os-distro`、`codex/plan-093-aunix-branding`。独立复审前冻结配置和素材。

V-04 · 最终 Linux 文件模式的 `target-payload` 为 `0ydh5zdvqq2gaspj237qlxqylqngzw3d-autoos-target-config`。真实 payload 的共享素材递归对比、锁、署名、缺席 Live 专有路径及无意外执行位均通过（1.111346 s）。最终构建的配置检查与 `nix flake check --no-build` 通过。已有配置反例套件 14 例通过（0.673 s，单例最长 0.110540 s）。最终源码变更的 launcher 四个调用组合总计 3.229 s，含 WSL 启动、固定 TMPDIR 和 X11 ACL 的退出后清理断言，每例受该墙钟时间上界约束。素材正反例及缺引用文件反例用时见前文。Nix 包编译是候选镜像构建准备，单独计时。

V-05 · `scripts/build-iso.sh` 从 Git 归档在 ext4 构建，时长 16m54.512s，Nix 2.35.3。ISO 大小 3,804,708,864 字节，SHA-256 `1eee085cc74da9ebd3642db62e57ce1e01ac4b80dd2854737153a20ac871cc1e`，Windows 导出含独立哈希校验 32.2922 s。锁 SHA-256 与 §4 相同。介质路径 `D:/autostack/builds/autonix/PLAN-093/c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6/aunix-26.05-x86_64-linux.iso`，同目录有 `SHA256SUMS` 和 `manifest.json`。实际 El Torito 含 BIOS 和 UEFI，卷标 `AUNIX_26_05_X86_64`，提取的 EFI／BIOS 背景、GRUB 标和主题逐字节与提交一致。旧 ISO SHA-256 与 §4 相同。

V-05 · 最终导出的同一份 ISO 在 VMware Workstation 的 BIOS／UEFI 进入 Live，两个菜单标志和默认壁纸均可见。UEFI 走现场标准桌面入口 `Install Aunix`，核对欢迎、两张进度图和 All done 页面。56 GiB 新盘原表为空，安装创建 1 GiB EFI＋55 GiB ext4，2026-12-02 19:18:09 至 19:21:07（约 178 s）。Calamares 从 `/run/autoos-installer` 建安全安装根，日志显示 Settings 和 Greeter 直接复制到目标，安装器输出 `installation finished!`。来宾只临时使用签名验证缓存及网络镜像，出货镜像和安装目标未携带测试缓存配置。Calamares 日志 SHA-256 `d9391822e4fab733a9e899e84ea9e0fda3c6e205874f51122a28810647475dc2`。

V-05 · 来宾关机后关闭虚拟光驱，从独立硬盘启动。systemd-boot 实际菜单为 Aunix，`bootctl list` 确认 `nixos-generation-1.conf` 已选中。`/dev/sda2` ext4 挂载为根，块设备列表无光驱。Greeter 显示 Aunix 登录图与头像，手工登录后为 Violet Thunder，经面板锁屏、实际密码解锁回桌面。通过核验新主机密钥的密码 SSH 回读 Aunix、技术 ID `nixos`、`LOGO=aunix`、目标闭包 `2diclvaxgxgn1hvj056afayia2ijxq7w-nixos-system-nixos-26.05.19800101.dirty`、共享素材摘要 `b494778880dd2c547e912bf16c71109a6a367fce7feab50fa8182eac2df719d3`、锁一致、SSH／NetworkManager active、Vim、Noto Sans、禁睡及 Live 账户和安装器均缺席。读回日志 SHA-256 `c5ae4309e3182c4d0bb41ebacb7051aaedc97e1dac96f8849ce84fbdea38009e`。18 件证据文件的摘要索引 `final-v05-evidence.sha256` 的 SHA-256 为 `e955d8012579a4bd11e3db1df88afd93ad83e1a631573ce015be644368b3ba2a`。

2026-12-02 · stage: goal · plan_id: PLAN-093 · plan_revision: r1 · round: 1 · from: work · to: review · status: execution_done · outcome: pass · commit: `c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6` · next: final review。

### 独立复审

2026-12-02 · stage: review · review_scope: final · reviewer_identity: `/root/os093_final_review` · PLAN-093 r1 · outcome: pass · reviewed_commit: `c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6` · base_commit: `989f015541d1c68eb1d2682771badd055de34d43` · worktree_path: `D:/autostack/.wt/os-093/auto-os-distro` · branch: `codex/plan-093-aunix-branding` · lock: `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba` · nixpkgs: `cd4ea8d57de16f4810bc5f14207bac45fbf19f67` · next: merge。复审使用独立上下文，进入同一冻结实施树。重算摘要、复跑小型检查并直接阅读原始截图和日志。构建与 VMware 操作复用 work 记录。未重建、未控制来宾、未触发安装器 About 按钮。

| 验收 | 复审结果与证据 |
| --- | --- |
| AC-01 / T-01～03 | pass。31 个素材路径、尺寸、SHA-256 和来源，检查第三方使用范围及各品牌入口。 |
| AC-02 / T-02 | pass。直接核对四张内置 ImageGen 原始 PNG 对应的生成身份、提示词、图像字节和最终路径，悬岩潮汐保持原始字节。 |
| AC-03 / T-03、T-05 | pass。核验品茶 16:9、潮汐 4:3、紫雷 HiDPI 与字体的截图及用户配置回读。 |
| AC-04 / T-04～06 | pass。共享摘要独立重算匹配，复核真实目标 payload、Live 专有内容缺席和新旧用户记录。 |
| AC-05 / T-04、T-05 | pass。核对重启、旧用户锁屏、切换账号及默认的实际画面与服务回读。 |
| AC-06 / T-06 | pass。独立重算两个 ISO，检查实际候选 VMX 与源镜像路径，审阅两种固件、欢迎、安装进度及完成原图，验证无光驱时的 systemd-boot、登录及锁屏记录。 |
| AC-07 / T-07 | pass。实施树干净，远端基线仍为 `989f015`，Scope 及 SD-01/02 合格。AC-08 由合入阶段执行。 |

| 复审执行范围 | 结果 | 墙钟时间 |
| --- | --- | --- |
| `python scripts/check-branding.py branding` | 31/31 | 0.2537279 s |
| 缺提示词、缺文件、错误摘要反例 | 3/3 拒绝 | 0.0281364 / 0.0133116 / 0.0153969 s |
| `test-launcher.py` 真实包装脚本及模拟外部命令 | 4/4，验证覆盖来宾会话 TMPDIR 和退出后 X11 ACL 恢复 | 0.3440884 s |
| launcher 单例复核，root ACL 不存在／已存在，各含退出码 0/17 | 4/4 | 0.0344161 / 0.0297496 / 0.0222920 / 0.0325731 s |
| `test-config.py` 预备真实求值 | 14/14，Python 0.494562837 s，单例最长 0.081655223 s | 0.6799104 s |
| `test-installer.py` 锁定上游生成器与实际 payload | 4/4 | 0.2137082 s |
| payload、Calamares 配置及图片、解包媒体五件资产 | 逐项匹配 | 0.3876102 / 0.0471429 s |
| 产物的共享素材摘要、原始生成记录、两个证据索引 | 摘要匹配，原始 ImageGen 4/4，截图和日志 29/29 | 0.159755 / 0.0176209 / 0.0744609 s |
| 历史与候选 ISO 原生 SHA-256 | 两份均匹配 | 6.8957732 / 7.0068934 s |

复审的快速检查使用已准备的输入，无编译。脚本计时包含其实际调用，未另测各阶段。新脚本或新增断言通过 ≤10 s 门限。

SD-01 `auto-os-distro/docs/specs/branding.md` 新件 SHA-256 `06b87fab5fc14c063352105da812f63f93340dcca74aa12f106afaaef9927dce`。SD-02 `auto-os-distro/docs/specs/iso-build.md` 源 SHA-256 从 `24857ca3279b60fa69ff92e1456fdb3fcce6bf89a8da2cdacf986433a8c82de3` 到 `22cd1c3617afaef3b83a7c8aaf5cdcc01eaddd2aa97a4eea35a5011c0feb049c`。品牌、共享资产和 Live 边界有代码及运行证据。本计划未变更既有目标。旧账本未写入。

复审观察 `OS093-CALAMARES-ABOUT-CONTRAST` 为侧栏底部 About 小字在墨绿背景上的低对比，约 1.30:1。已核对可读的欢迎页、步骤导航、发布说明入口、安装进度和完成页。列入债务台账。公开分发前还需在资产授权审计补齐 GRUB 字体随附声明。本次 GRUB 由锁定 DejaVu Sans Mono 2.37 用 `grub-mkfont -s 16` 生成 PF2，SHA-256 `8d137b527a851822a8ade9c784e8803496d1da0525d1c407941323adad07b4eb`。源字体为 Bitstream Vera 衍生，DejaVu 改动属公有领域。 [DejaVu 许可](https://github.com/dejavu-fonts/dejavu-fonts/blob/version_2_37/LICENSE)

2026-12-02 · stage: goal · plan_id: PLAN-093 · plan_revision: r1 · round: 1 · from: review · to: merge · status: reviewed · outcome: pass · commit: `c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6` · next: merge T-08。

### 合入检查点

2026-12-02 · stage: merge · PLAN-093:r1 · prepared · 复审源码 `c37ee8e2bbb9a0d256db596ceb9c0f3794d2d3e6`，交付 `48e7b770be6cee72f0edf39f4ac5ca466c34720f` 的额外变更仅为 `ROADMAP.md` 和 `docs/releases/2026-12-02-aunix-brand-preview.md`。对其他路径执行 `git diff --exit-code` 为 0，复用绑定到同一代码、锁、规范与素材的构建和运行证据。App 子模块健康检查 29 条均正常，0 缺失（3.2979 s）。无新增测试或重建。

2026-12-02 · stage: merge · landed · 发行 `main` 从 `989f015541d1c68eb1d2682771badd055de34d43` 经 `git merge --ff-only` 到 `48e7b770be6cee72f0edf39f4ac5ca466c34720f`。实施树 rebase 未改变提交。远端 `main` 回读吻合。现有预览标签 `autonix-preview-20261201` 和 `m1-nix-cosmic-preview` 分别剥离至 `87813f68880952f600ae45a1c93c415d4844a918` 和 `79e1435598b0367481919e1a7486d83e599ee358`。Git 全局 `push.followTags=true` 使本地基线标签 `aunix-pre-branding-20261202` 随本次推送进入发行仓远端，回读剥离至原基线 `989f015541d1c68eb1d2682771badd055de34d43`。

2026-12-02 · stage: merge · canonical_verified · 发行仓实际 `main` 上 `docs/specs/branding.md` 与 `docs/specs/iso-build.md` 的 SHA-256 分别为 `06b87fab5fc14c063352105da812f63f93340dcca74aa12f106afaaef9927dce` 和 `22cd1c3617afaef3b83a7c8aaf5cdcc01eaddd2aa97a4eea35a5011c0feb049c`，与独立复审一致。发行仓 M2 与产品根 README、品牌调研、债务台账互链。产品根在本地 `main` 只提交 OS-093 路线与簿记，保留原工作区。两张权属待核的原图已在 `D:/autostack/assets/aunix/references/` 留存，哈希与 §4 一致，用于内部评审。

2026-12-02 · stage: merge · archive_verified · completion_kind: delivered · 计划已移入 `docs/plans/archive/093-aunix-branding.md`，原 active 路径消失。状态为 archived，T-01～T-07 已完成，T-08 的 worktree 与证据清理仍待核实。八个任务 ID 与 7/8 一致，21 条相关本地文件链接从实际归档及文档位置解析通过（0.002785 s）。合入阶段未写旧账本或生成索引。

### 归档清理完成

2026-12-02 · stage: merge · PLAN-093:r1 · cleaned · 产品根归档检查点 `a5745191cf487126ec41ee0c2cb16c57ab88a1f8` 已提交。本轮双重 wt-guard 均无 reparse point，实施树干净且完整落在交付提交。标准 `git worktree remove`、`git branch -d` 和空组移除均已核实。OS-093 测试 VM 与缓存进程已停止，WSL 临时挂载已卸载。

已将 4,308 件临时文件共 48,917,573,508 字节从登记范围移至 Windows 回收站，无保留 hold。自动审批拒绝了永久递归删除。检查三个卷的现有用量和容量后，将五件大文件分卷移动到临时目录（44.688142 s），使用系统可恢复回收（1.787835 s）。原 scratch 与两个临时路径均已消失，并在 `D:/autostack/plan-artifacts/.retention/policy.json` 回读登记状态为 deleted。候选 ISO 位于 builds/autonix，原素材留在内部参考目录。

最终 ISO 全文件重算仍为 `1eee085cc74da9ebd3642db62e57ce1e01ac4b80dd2854737153a20ac871cc1e`（4.001170 s），同目录 `manifest.json` 已写入交付提交 `48e7b770be6cee72f0edf39f4ac5ca466c34720f`，SHA-256 `2c364386a80d1f8ddf79684dbe6a9a2745caf08e3a2dbe7ff4d39169d3f96547`。可用性及旧制品检查沿用独立复审。AC-08 通过。发行仓的品牌候选和两个仓的路线记录已交付。

2026-12-02 · stage: goal · plan_id: PLAN-093 · plan_revision: r1 · round: 1 · from: merge · to: archived · status: archived · completion_kind: delivered · outcome: pass · delivery_commit: `48e7b770be6cee72f0edf39f4ac5ca466c34720f` · next: done。

## 10. 待澄清事项

- 发布名称和标志的最终授权及 Aunix／Autonix 近似名称核查，供公开发布时裁定。内测素材使用 Aunix 工作名并保留可替换的字标。
- 原两张图的再分发状态待权利人确认。内测产物已采用仅按文字方向生成的替代构图，保全原图作为评审参考。
- 第二套深色的选择和壁纸联动已在 T-05 实测。
