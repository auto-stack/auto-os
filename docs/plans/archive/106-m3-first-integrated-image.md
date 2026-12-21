---
plan_id: PLAN-106
status: archived
feature_name: "M3 D04 · 首份 Counter 与 Notes 集成镜像"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-21
plan_revision: 2
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 6
total_steps: 6
---

# PLAN-106 · M3 D04 · 首份 Counter 与 Notes 集成镜像

## 0. 变更摘要

**Windows 主办。** 将 Counter 和真实 Notes、公开桌面入口、宿主与所需服务装入首份集成镜像，向 C02 交两款应用的干净安装机。

## 1. 目标

在专用 UEFI 空白测试盘安装后，移除介质并用普通用户启动两款预编译包。保留开发配置与无编译工具的用户配置。

## 2. 架构方案

本文件为 AutoOS 持有的跨仓联合计划。Windows 发行负责人主写 auto-os-distro，AutoOS 负责应用清单与验收交接，不在 Spark 修改发行配置。开工先核发行仓主线、锁和 OS-100 所用 `6151fbd` 的祖先关系及实质差异，未核实前不复用旧包。

## 3. 技术栈

NixOS、flake、VMware UEFI、COSMIC、Wayland、ELF。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-3) · [状态与执行顺序](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../../specs/release/m35-desktop-adoption.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-100](100-m35-aunix-desktop-release-adoption.md) 已交 H1～H3 非图形包装与回退，[OS-102](../102-m35-aunix-wayland-acceptance.md) 负责 H4。D01、B05 已验基础，H3 无法替代安装与真实菜单。

**前置和交接。** 先检查发行原料与 [MAN-009 · B07](../../../../auto-man/docs/plans/archived/009-m3-public-av-a2r-rq.md) 的公开入口。[NOTES-010 · C03](../../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md) 先交 Notes 候选与服务要求，Counter 来自 UI-277。采用 Spark 桌面包前核 OS-102 H4，交 [OS-107 · C02](../../../../auto-os/docs/plans/107-m3-counter-installed-matrix.md) 用于两款应用实测，无需等待安装机验收结果。

## 5. 详细设计

1. 按独立清单核 `flake.nix`、`flake.lock`、`modules/software-baseline.nix`、`software/catalog.nix`、运行库、字体、输入法、RQHost、应用、服务和桌面项。保留 Windows 制备回退。
2. 生成离线包装与真实 ISO，核包装前后 ELF 和外部索引。包目录只读，普通用户数据目录可写，服务按实际配置装配，禁止首次启动现编或访问开发树。
3. 只在登记的专用测试虚拟机和确认空白的测试盘执行安装。保留原机、旧镜像、断介质启动与恢复入口，普通用户核菜单和错误路径。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m35-desktop-adoption.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

在 OS 专树执行 `python3 -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py` 并复用 `scripts/check_m35_h3_matrix.py` 的已验参数。在目标发行检出按锁执行 `nix flake show --offline`，从本次输出确认 ISO 与安装属性后按发行仓 D01 手册构建。用 `sha256sum`、`readelf -h` 和 `findmnt /` 核身份。

- **V-01**　验包清单与实际 ELF、服务一致，旧件、空壳及错架构拒绝。
- **V-02**　ISO 启动、空盘安装、断开 ISO 后启动、普通账户登录，菜单及命令行均选中本机只读包。
- **V-03**　缺服务或坏包用隔离副本验证拒绝和恢复，确认没有回退源码启动或修改有效版本。
- **V-04**　把 ISO、安装代、启动项、工具链、应用及配置的实际身份与 H4 交 OS-107。验证两款应用可在同一代重开。

### 集中验收交接

T-02 采用阶段件并核 Counter 包、releases/counter.release.json、Notes 的 NOTES_DATA_DIR、XDG 数据库、资源进程、动态库及版本。T-03 空盘安装，T-04 交 OS-107 两款同版输入。使用 Spark 桌面包须先核 H4，不等 C03 的安装结果。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| B07-A | [Man-009 · B07](../../../../auto-man/docs/plans/archived/009-m3-public-av-a2r-rq.md) | P-02/P-03 的 x86-64 正路径。OS-102 先按 H3 最小包核 AV 工程与 A2R 安装包各两窗。OS-106 核包、菜单与发行记录，OS-107 在安装机复测 Counter 计数、双实例、断连和重开。 |
| C03-A | [Notes-010 · C03](../../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md) | UI-261 核输入与文件服务，OS-106 装 Notes 并核服务、数据根和库。OS-107 核四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复，连同 Counter 交八格。OS-109 核同版回归。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 两款应用和必要服务可从正式入口启动。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 错误不破坏旧代，安装机可供后续独立复验。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-106/auto-os`，分支 `codex/os-106`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-106/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [x] T-01 · work · 核 §4 前置，对齐 H3、H4 与两款输入。 V-01，AC-01。
- [x] T-02 · work · 接 T-01，组装并核对发行配置与镜像。 V-02，AC-02。同步核本案集中验收交接项。
- [x] T-03 · work · 接 T-02，执行测试盘安装、坏件拒绝与恢复。 V-02、03，AC-02、03。
- [x] T-04 · work · 接 T-03 和 §4 现场条件，交安装标识、两种配置及菜单回执。 V-04，AC-03。
- [x] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-106.md`。AC-04。
- [x] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-106.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-106 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `c2af5d7019eb903e33f9c2d1230534907be15fb7144c814c961fbb0b0b1bfd5c`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 B07-A、C03-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

### 2026-12-21 · stage: work · PLAN-106 r2 · T-01 · Windows 前置与两款输入核对

- **专树与材料**　`D:/autostack/.wt/os-106/auto-os`（`codex/os-106`，基面 auto-os `389104ba6cef7662556ac4c96cc6bcb69bc5d337`）、`D:/autostack/.wt/os-106/auto-os-distro`（`codex/os-106-distro`，基面 auto-os-distro `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`）。材料根 `D:/autostack/plan-artifacts/plan-106/`，按 `auto-os/`、`auto-os-distro/`、`auto-ui/` 分仓和轮次。主检出仅作计划簿记。
- **主仓与锁**　auto-os-distro main `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee` 是 OS-100 `6151fbd72a5c5162f44d02f5760a7b2a1819c9f6` 的严格祖先（3 提交、7 文件、274 增 0 删：仅 `software/m35-desktop.nix`、`software/install-m35.py`、`scripts/check-m35.py`、`scripts/test-m35.py`、`flake.nix` 两个测试属性、`docs/plans/OS-100.md`、README 一行；未改默认配置/ISO/profile）。故主线在 OS-100 分支之后仅多该测试接线的反向差异，可复用 H2/H3 已核文件。`flake.lock` SHA-256 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`（v7、nixpkgs 26.05.12297.cd4ea8d57de1）与 [OS-100 H1](100-m35-aunix-desktop-release-adoption.md) 一致；`flake.nix` 当前 SHA-256 `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317`。
- **H3/H4 输入**　H2 `os100-h2-r01.tar.zst` `319694224` B、SHA-256 `1af730990aa1ceeeabdd3047d78d3e2a2d7ae470eefa95b989fd57fda151ee5b`；H3 回执 `h3/h3.json` SHA-256 `f72ab585354ab61681f19af8dfe85e9fc4a9ae2942359769db8c728ffe153eac`（A OUT `b487nqvr7j6yw93rq5iwxky8ahwlp3lx-aunix-m35-desktop-A`、B `k5hl418nf8qcgm5nigfv7rykhvii48v1-aunix-m35-desktop-B`，各 30 路径）；OS-102 H4 正式收据[Aunix x86-64](../../../../plan-artifacts/plan-102/auto-os/r08/h4-receipt.json) SHA-256 `d3c11c2efb8fe5513d9b2aa67dce133cc761aeb2462df45f2c01d80446e4ba3b`（`signed_h4_minimal_pair`，禁止复用其现场结论代替 D04 安装态）。本机 `python3 -B -m unittest discover -s scripts/tests -p test_m35_release_candidate.py`：7/7 通过、2 项 InstalledInputs 因未设 H2 环境跳过；完整实包复验在来宾进行。
- **Counter 输入**　[UI-277](../../../../auto-ui/docs/plans/archive/277-m35-spark-counter-four-modes.md) 阶段件与 B07 输入即 H2/H3 代 A：source `c1f155e256dc26a52322994d558421a71bf7d73378aaad137aeaf8d7b1780470`、ELF `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f`、release `8feb40e226c770caa8751d8eee86f79928c483d7eeee4bd6afa29c3e99029ff7`、manifest `f7fcf899ea90826b71a95adc0e2ba76bb185c5743a03763dfe6f0d07c5d2a184`；`ui-desktop` `6aa42b62046e9811f51ef1c997d39e9075f998b6e63e6fe01dcf04bb7bfad7b5`。H2/H3 同一 `ui-desktop` 已验证 `--launch-installed` 对 `notes|015-notes` 注入 `NOTES_DATA_DIR=$XDG_DATA_HOME/autoos/notes`，数据根/库与 [Notes-010](../../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md) 合同一致。
- **Notes 输入**　采用 Notes-010 已归档候选：`auto-notes` `380ee2567b08c214a8f1ab25700442587fae67c9`（`src` 树 `afcf38d5ba12cb66ff76d4efc0b9b97ce2eac6e2`，比 H2 旧 Notes source `4bbb821…` 含 sidebar/fp_editor 两项修复）；`workitemsfp` 同级 `auto-todo` `6333ada05566ac695027a28d76051090da1025e6`。Windows 交叉制备 `autonix-notes` x86-64：`auto-ui` 固定 `ac3c05360866e6d8ab20044afc0f137890d9c9e5`，宿主机具 `emit-aunix-a2r-app.exe` 由本提交构建，产物落 `D:/autostack/plan-artifacts/plan-106/auto-ui/r01/`，与 H2 A 的 Counter、宿主和工具共同封入 D04 离线包；采用前核 source/ELF/manifest/release 与动态库。
- **产物**　D04 离线包与 ISO 身份、坏件/恢复与安装态结果在 T-02～T-04 追加。本轮未改动系统默认配置或依赖锁，未建链接。

### 2026-12-21 · stage: work · PLAN-106 r2 · T-02～T-04 · 集成镜像、空盘安装、坏件拒绝与两种配置

**T-01 更正**　上文"Notes 输入"所记宿主 `auto-ui` `ac3c05360` 的 rust-ui 发射器有 `&String == String`（E0277/E0599）回归，制备失败。实际制备固定为 Notes-010 已验工具链：`auto-ui` `7dafbb88ad4677e88e9c7a5f58bf9b7eb0b3df40`、`auto-lang` `6fa63e219dfdfcbc88a9a9011cb82c95f01eddeb`、`auto-web` `10db13179af1f1cf35ba9f5ca7d05bd9e37082f0`、`auto-down` `48cd962f`、`auto-todo` `6333ada0`；Zig `x86_64-linux-gnu.2.42` 交叉，sysroot `plan-artifacts/plan-153/sysroot-openssl`。

- **D04 离线包（T-02）**　`os106-d04-r01.tar.zst` 94,589,853 B、SHA-256 `c0ae7ebd8b0f5c4d8456c1af072d994de27c00678599598126847b81790e0a03`；外部索引 `d04.json`（`auto.os-d04/1`）SHA-256 `1a1e703964d22d3aa3dfb6ec2bce8046e17858caebb61478ed2f349f51a9f569`。Notes x86-64：source `330c26a2c74ba0dfcaf7cb915911293ad7bd78e154cd35f95bc2887ca4c0fb1d`、ELF `af43b87ef220367fe4d44e158140001cd79c1e302e1982b2fa5a49d75105fbbe`、manifest `e73f8d20596af636e276c1a47ca71d8643986612ad54ce0136a8798c55b209a5`、release `61f299f2b4dc98ea9671079da686516e02551105fdd95efa4ded3c8f7ae18331`；宿主 `ui-desktop` `6aa42b62046e9811f51ef1c997d39e9075f998b6e63e6fe01dcf04bb7bfad7b5`、`auto-ui-tool` `d5a2dc0250438a44920fc59509088862b09661e4a9eebdf9684fba32d5036853`。Counter 沿用 H2/H3 代 A（ELF `40786096…`、release `8feb40e2…`、manifest `f7fcf899…`）。
- **发行仓接入（T-02）**　auto-os-distro `codex/os-106-distro` 基面 `1097f41`，提交 `c39c7e5`→`dfb6828`→`093a141`→`be180fb`：`software/m35-integrated.nix`（`requireFile` 固定归档与索引摘要，`runCommand` 调 `install-m35-integrated.py` 逐件校验后安装，另置 `bin/auto-ui-tool` PATH 入口）、`modules/m35-integrated.nix`（`systemPackages`、`/share/autoos` 链接、nix-ld 库、RQHost autostart）、`profiles/target.nix` 导入、`flake.nix`（包、payload 副本、`isoImage.storeContents`、摘要字段、`dev-probe`）、`scripts/check-config.py`（live 无集成件；target 有集成件与 autostart、`/share/autoos`、七项 nix-ld 库；live/target 无编译器；dev 为 target 超集且保集成件）、`scripts/test-config.py`（+11 负控）、`scripts/test-m35-integrated.py`（6 例）、`scripts/check-m35-integrated.py`。WSL 门禁：`nix eval .#lib.configSummary | check-config.py` PASS；`test-config.py` 全部通过；`test-m35-integrated.py` 6/6（Windows 跳过 1 例 POSIX 执行位）；`nix flake check --offline --no-build` 通过（`target-probe`、`dev-probe`）。
- **ISO（T-02）**　源提交 `093a141525804bb6192636bb036bc6ccd8294d64`，`nix build .#packages.x86_64-linux.cosmic-iso`：`aunix-26.05-x86_64-linux.iso` 4,304,627,712 B、SHA-256 `b0549a801f1133c657cdc812dc62a7903e26158a8c8cb35ae57feb58bdb580b0`，`flake.lock` `aef717f9…`，Nix 2.35.3，nixpkgs `26.05.12297.cd4ea8d57de1`。`be180fb`/`84f0add` 新增 `profiles/dev.nix`（不参与 Live 与安装态求值，但随 `autoos-target-config` 进入 payload，ISO drv 因此改变）与门禁、文案修正；求值出的系统配置与运行行为不变，未据此重建或重装 ISO，故本安装机 `/etc/nixos/autoos/profiles/dev.nix` 系 T-04 以同字节文件手工置入。
- **空盘安装（T-03）**　VMware Workstation `Aunix-D04.vmx`（UEFI、8 GB、4 vCPU、60 GB VMDK、VNC 5989）。旧安装分区表已清零（`dd` 首部，Calamares 分区页显示"未分区空间 60.00 GiB"），从 ISO 启动 Live 无密码进桌面并自动打开安装器；Erase disk → EFI 1 GiB + ext4 59 GiB；账户 `d04test`（`wheel`）。断开 ISO 后从硬盘启动，systemd-boot 唯一条目 `Generation 1 Aunix Yarara 26.05.19800101.dirty (Linux 6.18.57)`，`init=/nix/store/bcg1ijhzqsn08g8pw5554d5lpimdmcbp-nixos-system-nixos-26.05.19800101.dirty/init`；`/`=`/dev/sda2 ext4 rw`、`/boot`=`/dev/sda1 vfat`、`/nix/store` `ro`；安装代 `/nix/store/bcg1ijhzqsn08g8pw5554d5lpimdmcbp-…`；集成 OUT `skl5xfxhsa102kiw7zvjarmlapam3ji6-autonix-m35-integrated`；`/run/current-system/sw/bin/auto-ui-tool` 在 PATH；`rustc/cargo/zig/gcc/node/python3/auto` 均不在用户 PATH。
- **安装态探针（T-03，V-02/03）**　`probe_d04.py all` rc=0（输出 SHA-256 `746426b9…`）。identity：13 个 payload 文件哈希全对、4 菜单与索引模板一致、autostart 在位、包目录 `0555` 只读、用户数据目录可写、`--verify-only` 四格 rc=0；`--render-desktop-entry` 渲染 `/run/current-system/...` 而安装菜单绑定 `/nix/store/<OUT>/...`，按设计仅比较参数结构，不要求路径相等。拒绝（隔离副本）：`bad-elf-digest`、`wrong-arch`（machine=0x00b7）、`missing-release`、`release-source-mismatch`、`missing-service-binding`（`demo-svc` 无 provider）五例均 rc=1 拒绝；`bound-service-control` 注入 provider 后 rc=0；`original-intact-and-valid` 原件未改且 rc=0，无源码回退启动。启动：Counter/Notes × independent × {CLI 默认解析, `gio launch` 真实菜单} 四次均 `spawned`，子进程 ELF 与索引一致、`AUTO_OS_ELF_SHA256` 注入、映射 `libwayland-client`、加载器为 `nix-ld`、`remaining_processes=[]`；Notes `NOTES_DATA_DIR=<HOME>/.local/share/autoos/notes` 且 `inbox.db` 生成。RQ：`gio launch autonix-counter-rq.desktop` 经默认 autostart RQHost（pid 2546，`serving on autodesk-rqhost`）`adopt counter`、`window opened 480x320`、`first frame`；客户端不断映射 Wayland；客户端断开后宿主回收窗口并"末窗关闭——daemon 退出"（RQHost 既定生命周期）。
- **菜单回执（T-04）**　COSMIC 启动器列出 `counter`×2、`notes`×2（Nix (System)）；从启动器点开 Counter（标题"计数器"）点 `+` 后 0→1；点开 Notes（标题"备忘录"，空库）。VNC 方向键经 VMware 映射成 `/`，故键盘加计数（0→1→2）留 OS-107 现场核。
- **两种配置（T-04，V-04）**　用户配置 `profiles/target.nix`（即上述 Generation 1）。开发配置 `profiles/dev.nix`（SHA-256 `26a3f415c9070899819b80e09ead09346ad9e5d5101dd1c0592afd8519eff34b`，提交 `be180fb`）导入 target 并追加 `rustc`、`cargo`、`zig`、`git`；`auto` CLI 不在 Nix 包内，由运行 AV 场景的开发树提供。在安装机把同字节文件置于 `/etc/nixos/autoos/profiles/dev.nix`、改 `configuration.nix` 导入后 `nixos-rebuild switch --flake /etc/nixos#autoos` → Generation 2 `79fjrjaxh0zzqr1q8r3g10c4vz0p4gh5`：`rustc 1.95.0`、`cargo 1.95.0`、`zig`、`git` 在位；集成 OUT、四菜单与 autostart 哈希不变；verify-only 4/4；启动仍选 `/run/current-system/sw/share/autoos/packages/<id>` 只读包，无编译。`nixos-rebuild switch --flake /etc/nixos#autoos --rollback` → 回到 Generation 1，`configuration.nix` 复原：无 `rustc/cargo/zig`，集成件、菜单、verify-only 与两款重开结果同安装态。
- **材料**　`D:/autostack/plan-artifacts/plan-106/`（`auto-os-distro/iso/<commit>/`、`auto-os-distro/r01|r02/`、`auto-ui/r01/`、`auto-os/r02/`、`tools/`），约 23 GB；测试 VM 在 `E:/AutoOS/vms/PLAN-106/`。收尾按规则折叠后删除，VM 处置在 T-06 记录。
- **T-05 独立复审**　未参与实施的独立 agent 上下文按"verify, don't trust"复核，记录于 [docs/reviews/plan-106.md](../../reviews/plan-106.md)：AC-01～AC-04 全部现场重测通过（ISO 全量 `sha256sum` 重算、实机四格 `--verify-only` 重跑、拒绝 7 例、两代与 `dev.nix` 哈希、WSL 门禁复跑 check-config PASS / test-config 34/34 / m35 6/6 / `nix flake check`），SD-01 无公共接口变更成立，`auto-ui-tool` PATH 入口与 `--render-desktop-entry` 路径差均裁定为合理设计。复审发现 6 项均不阻塞：第 1 项（payload 表述）与第 5 项（文案）已更正/修正（发行仓 `84f0add`）；第 2 项 `build-iso.log` 末尾清单辅助步骤的 `KeyError` 栈为首次导出缺环境变量所致、ISO 本体已成功、manifest 完整；第 3、4、6 项为记录注记。冻结提交 `84f0adde0cc4a585a8ee2c85936989a094289488` 上重跑：check-config PASS、test-config 34/34、test-m35-integrated 6/6、`nix flake check` 通过。
- **T-06 合并与收尾**　发行仓 `codex/os-106-distro` 以 `--no-ff` 合入 main `655f416`（冻结 `84f0adde0cc4a585a8ee2c85936989a094289488`，13 文件 756 增 2 删）；auto-os `codex/os-106`（复审 + 交付报告 [docs/reports/plan-106.md](../../reports/plan-106.md)）合入 main `e1cdb4b`。排期引用：语言仓 [v06-m3-m35-execution.md](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) 行 2 改"已归档 6/6"，[v06-m3-delivery-roadmap.md](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md) 链接改归档路径。
- **守卫清理**　`wt-guard.ps1` 对 `.wt/os-106/` 下 8 个专树（auto-os、auto-os-distro、auto-ui、auto-lang、auto-web、auto-down、auto-notes、auto-todo）均 clean 后 `git worktree remove`，删分支 `codex/os-106`、`codex/os-106-distro`，组目录已删。树内无链接。
- **材料对账**　实际使用过的输出路径：`D:/autostack/plan-artifacts/plan-106/`（30,037 文件 28,305,431,175 B）、WSL `/var/tmp/os106-src{,2,3,4}`、`os106-export`、`os106-summary*.json`、`os106-integrated*.out` 等（已删）、WSL Nix store 中的构建派生件（留作缓存）、测试 VM `E:/AutoOS/vms/PLAN-106/`（24 GB，VMware 已软关机）；未使用 `E:/AutoOS/artifacts`。材料按折叠后删除：30,014 文件 23,899,475,412 B 删除，保留具名持有 `plan-106/hold/`（22 文件 4,405,955,763 B，`SHA256SUMS` 全核）：`iso/`（最终 ISO、SHA256SUMS、manifest.json）、`d04-pack/`（`os106-d04-r01.tar.zst` 与 `d04.json`，发行仓 `requireFile` 重建输入，别无副本）、`receipts/`（探针、身份、两配置、回滚与构建日志 JSON/文本）、`screenshots/`（9 张）。登记于语言仓 `.retention/policy.json`（`deleted_scopes` + `holds`）。
- **安装机处置**　`E:/AutoOS/vms/PLAN-106/Aunix-D04.vmx` 保留并关机，供 OS-107 独立复验（账户 `d04test`，Generation 1；ISO 已断开）。VM 沿用该目录既有惯例而非 plan-artifacts，已在持有登记注明。
- **未在本案范围**　Counter 键盘计数、双实例、断连重开矩阵与 Notes 四格中文预编辑由 OS-107 在本安装机实跑；AV 工程在开发配置的运行属 OS-107 §5.2。

## 10. 待澄清事项

由发行负责人确认目标盘、现行构建属性和 H4。无可识别的专用空盘或可恢复基线时只做只读核对。
