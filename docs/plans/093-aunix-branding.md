---
plan_id: PLAN-093
status: drafting
feature_name: Aunix 品牌素材准备与发行验证
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
current_step: 0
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

| 来源 | 已知事实及使用方式 |
| --- | --- |
| [ISO 实物盘点](../research/aunix-branding.md#预览-iso-实物盘点) | 已直接读取镜像、EFI FAT 和 SquashFS。预览标签 `autonix-preview-20261201` 指向 `87813f68880952f600ae45a1c93c415d4844a918`，ISO SHA-256 为 `cbda58944925364bb32a1003256933dfc5fc7acd523fe69b281e1dbc9b555446`。品牌工作起点对应本地 `aunix-pre-branding-20261202`，提交 `989f015541d1c68eb1d2682771badd055de34d43`。 |
| [发行装配规范](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/docs/specs/iso-build.md) | `flake.nix` 显式复制两个共享模块、target profile 和 flake/lock。锁定 nixpkgs 提交 `cd4ea8d57de16f4810bc5f14207bac45fbf19f67`，lock SHA-256 为 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`。现有规范覆盖装配和开发默认，发行素材的权属、命名、覆盖和验收合同待新增。 |
| [AutoOS 主题规范](../specs/shell/host-theme-policy-and-delivery.md)与[壁纸规范](../specs/shell/showdesk-wallpaper.md) | 后续 AutoOS 宿主已有主题选择、覆盖和壁纸选择语义。当前阶段为发行素材和 COSMIC 的适配，AutoOS 运行时适配随会话迁移推进。 |
| 两张用户参考图 | 项目提供 PNG 均为 1672×941。浅色为米白品茶图，SHA-256 `20c7ee3bc95933c38d915d7117d30793435a0d36e9de9c5318519e39df452611`。深色为紫雷剑士图，SHA-256 `654121e5878a987e24c0cab2c1e48f18609afe9c7d458542b32d9801fdd9d3f6`。当前附件在临时目录。T-01 先保全原始字节和证据，区分可授权母版和评审参考。 |
| [「悬岩潮汐」素材说明](../../assets/aunix/README.md) | 已有 GPT 生成 PNG、完整提示词和色板。原图 SHA-256 为 `58ea8b345e27e418e9e870ff86bb88370bcd5c823d7f17286d177bac440be6eb`。该结果可供选图，work 仍须完成本轮生成与验收。 |
| [PLAN-088](088-autonix-software-baseline.md) | 同一发行仓的默认软件与 Install 清单计划，也改 `flake.nix` 和 target payload。两项制作可并行。接入之前核对最新主线并协调共享文件，复审绑定实际合成后的提交和同一份输出。 |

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

以下用例均为 NOT_RUN。记录源提交、锁、候选图或 ISO 摘要、实际入口和截图。自动快检复用既有配置、安装器和镜像检查脚本，构建及 GUI 验证作为独立作业记录。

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

- [ ] T-01 冻结素材清单和验证入口
  - `owner_stage: work`。核对基线标签、三张参考图字节、ISO 实物清单和锁定消费者。逐项冻结来源状态、文件槽位、GPT 参考输入与测试环境。复核空间及 VMware 测试目标。覆盖 AC-01 和后续入口。
- [ ] T-02 用 GPT 生成壁纸衍生图与安装插图
  - `owner_stage: work`。依赖 T-01。保留原画，以 GPT 图片生成或编辑完成登录构图和安装器插图，选图并导出各用途和缩略图。登记真实生成记录。覆盖 AC-01、AC-02。
- [ ] T-03 完成发行标识与文档素材
  - `owner_stage: work`。依赖 T-01，可与 T-02 并行。交付主题色板、字体、Logo、字标、各规格图标、启动物料及双语欢迎／帮助稿。把 T-02 的相关选图纳入统一清单。覆盖 AC-01、AC-03。
- [ ] T-04 接入 COSMIC、Live 和目标 payload
  - `owner_stage: work`。依赖 T-02、T-03。落地发行资产、品牌共享模块及 Greeter 资源，接入现有 Calamares 和引导，验证可读配置、已有默认和实际 payload。覆盖 AC-04、AC-05。
- [ ] T-05 验证已安装 VM
  - `owner_stage: work`。依赖 T-04。通过隔离账号和 VM 克隆运行 V-02、V-03，记录截图和实际主题切换回读。覆盖 AC-03～05。
- [ ] T-06 验证候选 ISO 与空盘安装
  - `owner_stage: work`。依赖 T-05。通过现有 `scripts/build-iso.sh` 构建独立候选，运行 V-04、V-05。覆盖 AC-04、AC-06。
- [ ] T-07 独立复审素材及发行接入
  - `owner_stage: review`。复核选图来源、实际消费、发布摘要和拟沉淀规范，记录当前实施提交和结论。覆盖 AC-07。
- [ ] T-08 合入规范并归档计划
  - `owner_stage: merge`。归档已复审交付，核对产品根和发行仓链接、既有标签、产物和清理凭据。覆盖 AC-08。

## 9. 复审记录

2026-12-02 · stage: new · PLAN-093 r1 · outcome: pass · next: work T-01 · 新增 T-01～T-08、AC-01～AC-08。当前为 drafting 0/8，生产素材及运行门待执行。

## 10. 待澄清事项

- 发布名称和标志的最终授权及 Aunix／Autonix 近似名称核查，供公开发布时裁定。内测素材使用 Aunix 工作名并保留可替换的字标。
- 原两张图的母版、题字和参考图的再分发状态由 T-01 核对。需要替代时保留风格方向，供 T-02 选择可追溯的输入继续制作。
- 第二套深色在实际 COSMIC 的选中方式及壁纸联动由 T-01 验证。模板映射或导入途径以实际版本可重做、可验收为准。
