# Aunix 发行品牌与素材盘点

2026-12-02 · 第二阶段准备

第一步已形成 NixOS + COSMIC 预览基线。第二步依次替换 COSMIC 应用、Config、Launcher、Desktop 等系统界面，最后替换 compositor。**发行品牌可在第二步独立推进**，先给现有会话提供默认素材，第三步再由 AutoOS 桌面和应用沿用同一套素材。Install、商店、系统瘦身和最终 ISO 仍按第四步路线推进。

发行源码基线为 `auto-os-distro/main` 的 `989f015541d1c68eb1d2682771badd055de34d43`，已建立本地附注标签 `aunix-pre-branding-20261202`。实物样本为 12 月 1 日的预览 ISO，原构建提交为 `87813f68880952f600ae45a1c93c415d4844a918`，已有标签 `autonix-preview-20261201`。两者锁定同一 nixpkgs `cd4ea8d57de16f4810bc5f14207bac45fbf19f67`，发行动作相关的 `flake.nix` 差异仅为扩展配置检查摘要。 [预览记录](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/docs/releases/2026-12-01-preview.md)

## 预览 ISO 实物盘点

镜像实测 3,804,708,864 字节，SHA-256 为 `cbda58944925364bb32a1003256933dfc5fc7acd523fe69b281e1dbc9b555446`，与发布清单一致。用 xorriso 检查 ISO9660 和两个 El Torito 启动项，用 mtools 读取 `boot/efi.img`，再从 `nix-store.squashfs` 读取由启动配置指向的 Live 系统及其包。安装目标的系统设置以锁定 Nix 求值和介质实际携带的安装配置为准。启动和桌面呈现仍待 GUI 验收。

| 位置 | 从 ISO 或锁定配置读到的素材 | Aunix 需要准备或确认 |
| --- | --- | --- |
| ISO 外层与下载物 | ISO9660 卷标 `nixos-autoos-cosmic-26.05-x86_64`，Publisher Id 与 App Id 均为 `NIXOS`，文件名同样以 `nixos-autoos-cosmic` 开头。 | 定名前可以准备命名规则和下载文案。发布时同步镜像文件名、卷标、元数据和摘要。上游脚本硬编码 Publisher/App Id，列为单独的打包项。卷标涉及启动盘查找，改动后需实启。 [ISO 生成脚本](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/nixos/lib/make-iso9660-image.sh) |
| UEFI GRUB | `EFI/BOOT/grub.cfg` 使用 `NixOS … Installer`，启用 `grub-theme/theme.txt`。主题引用 319×100 的 `logo.png`、1×1 的背景和菜单装饰。另有 1920×1080 的 `efi-background.png`，上游走无 GRUB 主题分支时调用。EFI FAT 镜像里的 `grub.cfg` 与 ISO 树里的版本字节一致。 | Aunix 横版标志、GRUB 主题和无主题分支用背景。分开检查当前启用主题与备用背景，并保留菜单操作和可读性。 [锁定 ISO 模块](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/nixos/modules/installer/cd-dvd/iso-image.nix) |
| BIOS ISOLINUX | `isolinux/isolinux.cfg` 实际包含 `MENU TITLE NixOS` 与安装项标题，引用独立的 `isolinux/background.png`，尺寸 800×600。 | 准备 4:3 启动背景和 Aunix 标题。分别在 BIOS 和 UEFI 验证，通过其中一个入口只覆盖对应启动方式。 |
| 系统身份、About 与终端欢迎语 | Live `/etc/os-release` 含 `NAME=NixOS`、`ID=nixos`、`LOGO=nix-snowflake`、NixOS vendor 及主页、支持、文档和问题反馈地址。`/etc/issue` 显示 NixOS 欢迎语并指向 `nixos-help`。安装目标的求值身份也是 NixOS。 | 准备统一的发行名称、Logo ID、About 和欢迎文案及对应链接。更新显示字段时核对兼容性识别字段和上游署名。About 的实际展示字段待 UI 回读。 [锁定版本模块](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/nixos/modules/misc/version.nix) |
| 桌面壁纸与选择器 | `cosmic-bg` 的 `share/cosmic/com.system76.CosmicBackground/v1/all` 对所有输出使用 `orion_nebula_nasa_heic0601a.jpg`，缩放配置为 `Zoom`。壁纸包实装七张 JPG，包括 Orion、ESA 恒星育婴室、地球、浮游生物、卫星、蜘蛛星云及 System76 的 Webb 灵感壁纸。 | 准备三套主题的桌面图、预览和回退策略。检查不同屏幕比例、多屏、新账号默认及选择器显示。保留的上游图逐张核对许可。 [壁纸逐图来源](https://github.com/pop-os/cosmic-wallpapers/blob/epoch-1.2.0/README.md#sources) |
| 首次登录、锁屏与首次欢迎 | 从 ISO 的 `cosmic-greeter` 1.2.0 二进制中找到内嵌 3840×2160 JPEG，SHA-256 为 `7500f702f0488d4a8df2c5abeb7ca9107a7ca7998e0441727cbaf79465b02388`，与壁纸包中的 Orion 文件字节一致。Live 默认自动登录，安装目标默认手动登录。介质还打包了 `Initial Setup` 及布局预览，桌面入口标记 `NoDisplay=true`，实际是否出现需观察首次会话。 | 准备首次登录回退图、锁屏背景裁切、发行版默认头像及欢迎文案。桌面壁纸与 Greeter 内嵌图需要分别接入。新用户无壁纸配置、已有账号锁屏和切换用户分别验收。 [Greeter 的内嵌资源](https://github.com/pop-os/cosmic-greeter/blob/epoch-1.2.0/src/common.rs#L92-L94) |
| 主题、字体和图标 | 镜像内置 `cosmic-dark`、`cosmic-light` 及各自的 Builder 配置。镜像带 Pop GTK 和 Cosmic、Pop、Adwaita、hicolor 等图标，`Cosmic` 继承 `Pop,hicolor`，Pop 包实际含 `pop-os-logo-icon.svg` 等发行标。NixOS 雪花有彩色、白色及多个大小。Noto 已随镜像，Fontconfig 无衬线、等宽、衬线通用首选均为对应的 DejaVu 字体。 | 准备主浅色橙红／米白黄、主深色靛紫／黑色及墨绿／近黑的第二套深色。给 About、安装入口和其他发行标识分配独立图标。第三方会话名称、应用图标和通用回退按实际用途及许可保留。实际桌面、GTK/Qt 应用、终端的呈现和字体回退再分别检查。 |
| Live 安装器与入口 | `autoos-install.desktop` 显示 `Install AutoOS`，描述为 `Install NixOS with the COSMIC desktop`，图标名 `calamares`。镜像内扩展的 `settings.conf` 选择 `branding: nixos`。欢迎图和窗口图为 `nix-snowflake.svg`，侧栏为 `white.png` 加蓝色配色。安装中 `show.qml` 引用三张 `gfx-landing-*.png` 介绍可复现、声明式及可靠性。产品、帮助、问题反馈、发行说明和捐赠链接都指向上游。 | 准备 Live 入口图标和文案、安装器介绍和窗口图标、侧栏标志及配色、三张安装中插图或对应的新版文案、支持链接和完成页。当前 Desktop 选择项仍可准确写 COSMIC；安装流程和磁盘逻辑沿用现有实现。 |
| 文档与已安装系统的引导 | Live 菜单含 `NixOS Manual`，图标为 `nix-snowflake`，执行 `nixos-help`。介质实际携带的 `autoos-target-config` 包只有两个共享模块、目标 profile、flake 和锁文件。锁定求值中双方均未启用 Plymouth，已安装目标 `target-probe` 默认用 systemd-boot。 | 准备 Aunix 入门、安装和恢复说明、上游出处与许可证清单。将新的品牌模块和被引用的素材纳入目标 payload，空盘安装后验证首次启动及 systemd-boot 条目。Plymouth 可等产品明确需要时立项。 [发行装配规范](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/docs/specs/iso-build.md) |

优先在已安装 VM 校验三套主题和登录回退，用同一发行模块为 Live 与安装目标提供默认值。启动和安装器素材并行准备，在候选 ISO 一次集中验证 UEFI、BIOS、Live 桌面、安装器及空盘安装后的首次启动。记录每个可见面的截图或读取结果，并保留旧预览 ISO 和已安装的日用 VM 作为对照。

## 当前触点与替换范围

| 触点 | 锁定基线和风险 | 第二阶段准备 |
| --- | --- | --- |
| 发行名、标志和系统身份 | 两目标的发行身份均为 `ID=nixos`、`NAME=NixOS`。Live ISO 文件名和卷标以 `nixos-autoos-cosmic` 开头。对外名称还会出现在 About、登录提示、启动菜单、下载页和发行说明。 | 先确定对外拼写并检查近似名称，再做主标、文字标、单色小图及中英文展示名称。机器使用的 `ID`、兼容识别字段、安装器会话 ID 和历史产物单独核验。 [NixOS 版本模块](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/nixos/modules/misc/version.nix) |
| 桌面壁纸、缩略图与回退 | 两目标均安装 `cosmic-wallpapers`。锁定 nixpkgs 把 COSMIC 背景的 Orion 回退路径指向该包的 store 文件，切换默认图后仍需测试回退。壁纸仓逐文件列出不同来源和条款。 | 核对主浅色、主深色与第二套深色的壁纸和主题对应关系，再确认桌面默认、选择器缩略图、新用户、多屏与回退。若决定移除原包，先检查背景模块的直接依赖及其闭包引用。 [锁定的背景包](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/pkgs/by-name/co/cosmic-bg/package.nix) · [逐图来源](https://github.com/pop-os/cosmic-wallpapers#sources) |
| 登录、锁屏和首次欢迎 | 两目标使用 COSMIC Greeter 1.2.0，Live 自动登录，安装目标关闭自动登录。Greeter 将回退图 `res/background.jpg` 编入程序，包中也包含 COSMIC Initial Setup。 | 先试登录静态背景、默认头像与欢迎文案，核对首次登录前、登录后锁屏及切换用户。背景采用低干扰裁切或遮罩，打包替换内嵌图需同步校验认证、键盘布局和无障碍操作。 [发行 Live 配置](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/profiles/live.nix) · [Greeter 1.2.0 回退资源](https://github.com/pop-os/cosmic-greeter/blob/epoch-1.2.0/src/common.rs#L92-L94) |
| 系统与应用图标 | 两目标包含 `cosmic-icons`、`pop-icon-theme`、`nixos-icons`、Adwaita 和 hicolor。COSMIC 图标仓对图像和脚本采用不同条款。安装器入口目前引用 `calamares` 图标。 | 首批绘制发行标、About、安装器入口、发行版默认头像。通用状态、文件类型和动作图标先使用合规回退并记录来源。随应用替换逐个换品牌图标，保持 `.desktop` 身份和 XDG 回退语义。 [COSMIC 图标许可](https://github.com/pop-os/cosmic-icons#copying-or-reusing) · [XDG 图标主题规范](https://specifications.freedesktop.org/icon-theme/latest/) |
| 明暗主题、光标与声音 | 发行共享模块未设置品牌配色。两目标有 fallback cursor 和 freedesktop 声音主题。COSMIC、AutoUI、GTK、Qt 和终端存在各自的消费入口。 | 先验证宿主背景、表面、文字、强调色、焦点、边框和错误色，保留用户设置覆盖权。光标与通知声先盘点后按许可保留。高对比度、图标可见性及状态提示在实际界面验证。 [AutoOS 现有主题规范](../specs/shell/host-theme-policy-and-delivery.md) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/) |
| 默认字体、字形回退和 Emoji | 共享模块显式安装 Noto、Noto CJK Sans、Noto Color Emoji。实际 Fontconfig 通用别名的首选无衬线、等宽和衬线分别为 DejaVu Sans、DejaVu Sans Mono、DejaVu Serif。显式选择字体的应用另查。 | 试用 Noto Sans、Noto Sans CJK SC、Noto Sans Mono 及 Noto Color Emoji，保留各地区合适的 CJK 回退和第三方许可证。核对实际字体文件、适用的保留字体名称条款、中英文输入、数字符号、终端列宽和 HiDPI。 [Noto Sans](https://github.com/google/fonts/blob/main/ofl/notosans/OFL.txt) · [Noto CJK Sans](https://github.com/notofonts/noto-cjk/blob/main/Sans/LICENSE) · [Noto Sans Mono](https://github.com/google/fonts/blob/main/ofl/notosansmono/OFL.txt) · [Noto Emoji](https://github.com/googlefonts/noto-emoji#license) |
| Live 安装器与启动画面 | Live 使用定制的 Calamares NixOS 扩展和 `Install AutoOS` 入口。实际产物选择 `branding: nixos`，欢迎图和窗口图引用 `nix-snowflake.svg`，还带有侧栏标志、安装幻灯片和上游帮助链接。启动菜单、引导背景和可选 splash 需按实际介质可见项检查。 | 可提前准备现有安装器的标志、欢迎/完成页、说明与 Live 入口文案，并用实机确认独立灰度切换。第四步交付新 Install/商店及最终 ISO。 [安装器补丁](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/installer/patch_calamares.py) · [锁定 ISO 模块](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/nixos/modules/installer/cd-dvd/iso-image.nix) |
| 文档、网站和样例 | 预览 docs/README 使用 Autonix，Live 入口使用 AutoOS，历史制品保留原始身份。截图、插画、示例文件、演示视频、音效和译文也可能是独立素材。 | 先写项目自己的双语欢迎语、用户入门、安装/恢复入口和版权页。新截图用干净测试机与合成数据重拍。软件许可、上游出处、历史发行说明和描述性的技术名称保留。 [发行 README](https://github.com/auto-stack/auto-os-distro/blob/989f015541d1c68eb1d2682771badd055de34d43/README.md) |

## 商标与再分发

- **发行身份和上游署名。** COSMIC 政策允许社区发行版用名称指称该桌面环境，前提是避免误导及暗示 System76 背书。NixOS 官方图形的版权许可与其作为发行身份使用的商标问题要分别处理。Aunix 的默认品牌触点优先使用自己的识别素材，可在技术说明写当前基于 NixOS、采用 COSMIC 会话。 [COSMIC 商标政策](https://github.com/pop-os/cosmic-epoch/blob/master/TRADEMARK.md) · [NixOS 官方品牌素材](https://github.com/NixOS/branding) · [NixOS 基金会商标公告](https://discourse.nixos.org/t/announcing-nixos-trademark/78585)
- **保留和修改上游素材。** COSMIC 图标仓为图像标注 CC BY-SA 4.0，并对脚本单列 GPL-3.0。壁纸按具体文件核对作者、来源、版权和修改义务。保留的上游字体应随发行提供相应版权及许可文本。NixOS 自带 artwork 同样按文件的贡献者记录确认。 [COSMIC 图标](https://github.com/pop-os/cosmic-icons#copying-or-reusing) · [COSMIC 壁纸](https://github.com/pop-os/cosmic-wallpapers#sources) · [NixOS artwork 贡献者](https://github.com/NixOS/nixos-artwork/blob/master/CONTRIBUTORS.md)
- **名称检查。** 当前采用用户给出的 Aunix 作工作名。旧拼写 `Autonix` 已有同名的开发工具和二维码分析软件。发布前按实际发行市场检索 Aunix、Autonix 及近似拼写，核对软件与相关服务范围、权利人和状态，再确定文字标和外部渠道身份。本次只确认了公开的同名用例。 [Autonix 开发工具](https://autonix.dev/) · [Autonix 二维码平台](https://www.autonix.io/) · [WIPO 全球品牌数据库](https://www.wipo.int/en/web/global-brand-database)
- **素材记录。** 每个进入镜像或发布物的品牌文件记录实际路径/消费者、来源版本、作者或权利人、版权与许可、修改及署名要求、摘要和上架状态。应用、编解码器、驱动与固件的再分发义务仍由软件闭包另行审计。

## 首批准备与接入验收

1. 主浅色沿用上一版的米白品茶图及橙红、米白黄配色。主深色沿用紫雷剑士图及靛紫、黑色配色。第二套深色使用[悬岩潮汐](../../assets/aunix/basalt-tide-wallpaper-v1.png)与[墨绿、近黑色板](../../assets/aunix/theme-v1.json)。第二套的文件已放入[首批素材目录](../../assets/aunix/README.md)，可用于评审桌面和登录背景裁切。
2. 中英文欢迎文案可以先使用“欢迎使用 Aunix”和“Welcome to Aunix”，安装入口统一采用“安装 Aunix”和“Install Aunix”作为定名前的评审文字。
3. 发行仓可为 Live 与安装目标提供同源默认素材。桌面背景使用当版 COSMIC 支持的系统默认配置，用户已有的壁纸、主题和字体配置保持优先。若登录回退需在打包时替换，改动归发行仓并绑定锁定版本。共享模块出现在 Live 和安装目标的导入图中，当前 `target-payload` 按路径逐项复制，接入时须覆盖新模块及其引用的素材。
4. 在同一锁定版本上，检查 Live 自动登录、安装前欢迎页、安装后首次手动登录、已有用户锁屏和再次登录。验证暗亮模式、4:3/16:9 裁切、双屏与高 DPI，并用已自定义主题的用户检查升级后的优先级。对 About、引导菜单和安装器截图逐项回读，再核对 ISO 中实际打包的图像与许可证。阶段三换成 AutoOS 会话后可复跑相同的可见面检查。

## 已验证的品牌候选

OS-093 交付 Aunix 内测候选。品茶和紫雷按原有文字方向生成替代位图，悬岩潮汐复用项目原图。发行仓记录了实际素材身份、双固件 Live 启动、UEFI 空盘安装、拔除介质后的硬盘启动及新旧用户验证。 [OS-093 交付记录](../plans/archive/093-aunix-branding.md) · [发行仓候选说明](https://github.com/auto-stack/auto-os-distro/blob/48e7b770be6cee72f0edf39f4ac5ca466c34720f/docs/releases/2026-12-02-aunix-brand-preview.md)
