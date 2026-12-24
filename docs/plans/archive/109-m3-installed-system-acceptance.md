---
plan_id: PLAN-109
status: archived
feature_name: "M3 J02 · 空盘安装、系统更新与恢复验收"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-23
plan_revision: 2
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 6
total_steps: 6
---

# PLAN-109 · M3 J02 · 空盘安装、系统更新与恢复验收

## 0. 变更摘要

**Windows 主办。** 以 D06 冻结版从空盘安装到业务恢复全程复验。与 1418 并行，向 1419 回交同版系统结论。

## 1. 目标

普通用户拔掉安装介质后能登录、使用首发应用、变更软件、升级和回到旧代，数据仍可用。

## 2. 架构方案

本文件为 AutoOS 持有的跨仓联合计划。Windows 发行负责人主写 auto-os-distro，AutoOS 负责应用清单与验收交接，不在 Spark 修改发行配置。开工先核发行仓主线、锁和 OS-100 所用 `6151fbd` 的祖先关系及实质差异，未核实前不复用旧包。

## 3. 技术栈

VMware UEFI、NixOS、COSMIC、输入法、RQHost、安装与系统代管理。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-6) · [状态与执行顺序](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../../specs/release/m35-desktop-adoption.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[M3 安装验收约定](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-6) 沿用 D01、D02 的 I01～05、U01、R01～03、F01～02 原始定义。OS-102 的现场材料可按冻结身份复核，不能跳过安装生命周期。

**前置和交接。** 硬前置 [OS-108 · D06](108-m3-release-candidate-freeze.md) 冻结。和 [1418](../../../../auto-lang/docs/plans/1418-m3-language-candidate-acceptance.md) 并行，二者均交 [1419](../../../../auto-lang/docs/plans/1419-m3-joint-milestone-signoff.md)。缺任何必测结论均不联签。

## 5. 详细设计

1. 从专用空盘、UEFI 引导和实际介质摘要开始。核安装目标，断开 ISO、重启、锁屏解锁及输入法。保留救援和恢复路径。
2. 以普通账户执行 C02～07 原检查、D05 的安装更新卸载、文件关联和两条跨应用流程。建测试用户数据基线，跨重启比对真实内容与权限。
3. 执行发行合同规定的更新、两类回退、故障恢复和再进新代。故障只在隔离副本注入，区分系统代与用户 profile。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m35-desktop-adoption.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

以 D06 提供的 D01/D02 原命令和镜像输入为准，在目标机核 `findmnt /`、`readlink -f /run/current-system`、`bootctl status`、`nix profile list`，按各产品的安装入口验证。逐检查保留身份、过程、结果、失败恢复和证据来源。

- **V-01**　固定 ISO、虚拟磁盘、锁与代际。拒绝错介质、非空或归属不明的盘，不对实际用户设备操作。
- **V-02**　按 I01～I05 完成安装、断介质启动、登录和实际业务。复验 AV 开发配置、纯 A2R 用户配置及两种窗口；核预装项只读。
- **V-03**　按 U01、R01～03、F01～02 核更新、启动项回退、系统恢复和失败保护。对比 Notes、设置、文件及非预装用户软件状态。
- **V-04**　逐项核查 11 个安装与恢复键及所有产品业务键，复算身份。混入旧版结果或缺重启回读时不能交通过。

### 集中验收交接

T-02 在 D06 冻结介质上空盘安装重放，T-03 按更新、两类回退和失败恢复复核，T-04 同时核 11 个 I/U/R/F 键与各应用业务键。复核 OS-107 两款八格，Counter 的 B07-A 安装正例和 Notes 的 C03-A 均需同版。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| D05-A | [Man-007 · D05](../../../../auto-man/docs/plans/archived/007-install-app-and-featurepack.md) | V-04/05/07/08 在无源码和 SDK 的 COSMIC 普通账户验 Nix 包、菜单与命令同入口、热键不变、真实用户 profile 安装更新卸载、预装只读、同一任务、崩溃重登、重试和旧代数据保护。 |
| C03-A | [Notes-010 · C03](../../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md) | UI-261 核输入与文件服务，OS-106 装 Notes 并核服务、数据根和库。OS-107 核四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复，连同 Counter 交八格。OS-109 核同版回归。 |
| C04-A | [Explorer-009 · C04](../../../../auto-explorer/docs/plans/archive/009-m3-explorer-a2r-file-flows.md) | Explorer 菜单、文件关联、中文目录、205 项逐个比对、冲突取消、权限与链接保护、受控下载与缺服务、重开和指定目录移交。 |
| C05-A | [Term-031 · C05](../../../../auto-term/docs/plans/archived/031-m3-terminal-installed-shell.md) | Launcher → Explorer → AutoTerm 经真实关联传中文和空格目录，核 pwd、stty、写入 proof.txt 及 Explorer 读回，核中断、退出 37、缺库、重开和进程回收。 |
| C06-A | [Launcher-005 · C06](../../../../auto-launcher/docs/plans/archive/005-m3-launcher-activation-and-refresh.md) | 安装目录增删刷新、启动与二次聚焦、空目录与冲突 ID、迟到回执、拒绝不入历史、双用户重登和卸载失效。与 C05-A 共享联动场景并分列判据。 |
| C07-A | [Config-018 · C07](../../../../auto-os-config/docs/plans/archive/018-m3-settings-persistence-and-pty.md) | 真实配置服务、双根和多 Store 隔离、备份与主写故障、断服、系统生效与重启持久化，验终端尺寸、缺库、关闭和重建。 |
| B08-A | [Term-030 · B08](../../../../auto-term/docs/plans/archived/030-m3-shared-linux-pty.md) | 同版 x86-64 libautoterm_core.so 核加载路径、哈希与 22 个导出，跑 linux_pty、pty_lifecycle、autoterm-engine-ffi-tests，AutoTerm 与 Config 实开 PTY、交互、断连、缺库拒绝、回收，父进程核 exit 37。 |
| B09-A | [UI-286 · B09](../../../../auto-ui/docs/plans/archive/286-m3-graphics-media-devices.md) | UI-261 核 COSMIC 两档缩放下的真实指针命中与焦点，OS-102 核 Wayland 独立窗及 RQ 的设备与软件回退标识、缩放输入、视频和音频设备、libmpv 实际装载、暂停恢复与退出。缺设备须列明。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 从空盘到同版安装业务有完整过程证据。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 规定的升级、回退、失败恢复和数据回读完成，交 J03 的候选一致。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-109/auto-os`，分支 `codex/os-109`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-109/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [x] T-01 · work · 核 §4 前置，核介质、测试盘和验收键。 V-01，AC-01。（2026-12-23，见 §9）
- [x] T-02 · work · 接 T-01，执行安装、登录及业务。 V-02，AC-02。同步核本案集中验收交接项。（2026-12-23，见 §9；C07-A 首败开放）
- [x] T-03 · work · 接 T-02，执行更新、故障和回退重验。 V-02、03，AC-02、03。（2026-12-23，见 §9）
- [x] T-04 · work · 接 T-03 和 §4 现场条件，复核键全集并交 1419。 V-04，AC-03。（2026-12-23，见 §9）
- [x] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-109.md`。AC-04。
- [x] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-109.md`，更新排期引用，归档和守卫清理。AC-05。（2026-12-23，见 §9；`auto-lang` 排期文件按裁定留待 PLAN-1419 统一更新）

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-109 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `87454d61b07e8919882f45d324f21799f96dc90ea72d8af29784ba9ce60fb72c`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 D05-A、C03-A、C04-A、C05-A、C06-A、C07-A、B08-A、B09-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

**2026-12-22 · [排期同步](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md)**　Win 接 OS-108 正式冻结清单后与 1418 并行，双方向 1419 交同版结果。OS-106、107 已归档。非首发 89 行在 M8 完成后处理。保留 x86-64 安装、平台与回退门槛，ARM64 来宾单交 OS-111。 本次未执行，既有验收要求与进度不变。

### 2026-12-23 · stage: work · PLAN-109 r2 · T-01 前置核对（V-01）

专树 `D:/autostack/.wt/os-109/auto-os`，分支 `codex/os-109`，基线 auto-os `main@0f869dd`（OS-108 归档提交）。材料 `D:/autostack/plan-artifacts/plan-109/`（`auto-os/t01`、`auto-os/t02`、`tools`、`vm`）。

- **冻结输入复核（rc=0）**。`scripts/check_d06_candidate.py docs/reports/plan-108-freeze.json --stage <r03 stage> --iso <r03 ISO> --pack os108-d06-r03.tar.zst --distro D:/autostack/auto-os-distro --rollback plan-106` → `rollback: 22 D04 inputs match SHA256SUMS`、`apps 6 / payload_files 35 / index 473ca797…`（`auto-os/t01/gate-r03-rerun.txt`）。ISO 本机重算 4,426,297,344 B `c9e0ed0f69d259f09a676f0c9a39520b675c8cd709d070fee4f0e0f35a19d0b8`，与冻结记录、`SHA256SUMS`、`manifest.json`（`source_commit 70bc845e…`）一致。冻结记录在专树与主检出同为 SHA-256 `fd84932b…`。
- **发行仓**。`auto-os-distro main@70bc845ec7328b89aeee55a910b119200d80a37c`（即冻结提交本身，工作树干净，`main` 领先远端 10 个提交未推送）；`flake.lock` `aef717f9…` 与冻结记录一致。
- **更正 OS-108 的祖先结论**。§2 要求核 `6151fbd` 的祖先关系：实测 `git merge-base --is-ancestor 6151fbd main` **不成立**（rc=1），合并基为 `1097f41`；`6151fbd` 在侧支 `origin/codex/plan-100-windows-h1`（OS-100 H1 接入说明：`m35-desktop-{a,b}` 测试包、`install-m35.py`、`check-m35.py`），主线自 `1097f41` 之后改走 `m35-integrated`（D04）→ `m35-release`（D06），这些文件在主线上已不存在。结论：D06 候选不沿用 `6151fbd` 的包或入口，OS-100 双代测试包不作本案输入；OS-108 §9 “`6151fbd` 为 `main` 严格后代（计数 6）”的表述不准确，以本条为准（仅文档事实更正，不改冻结候选）。
- **测试机**。OS-108 的安装 VM 已在归档清理时删除，本案新建 `D:/autostack/plan-artifacts/plan-109/vm/PLAN-109/Aunix-D06.vmx`：VMware Workstation 21、UEFI（Secure Boot 关）、4 vCPU、8 GiB、新建 61 GiB 可增长空白 VMDK（`vmware-vdiskmanager -c`，SATA）、NAT、VNC 5990。首次 `vmrun start` 因自动分配的 PCI 槽位与 PCIe 根端口冲突致 vmx 崩溃（`E1000PCI: failed to register`），显式指定槽位后正常。未触碰 `E:/AutoOS/vms` 既有 VM。
- **Live 基线与介质身份**。Live 系统 `/nix/store/fd9pkmgy…-nixos-system-aunix-live-26.05.19800101.dirty`，UEFI 引导（`/sys/firmware/efi` 存在）；`/dev/sda` 61 GiB “VMware Virtual SATA Hard Drive”，`sfdisk -d` 无分区表、`wipefs` 无签名、首 512 B SHA-256 `076a27c7…`；VM 内 `sha256sum /dev/sr0` = `c9e0ed0f…`（4,426,297,344 B），介质即冻结 ISO（`auto-os/t02/i01-live-baseline.json`、`i01-iso-digest-in-vm.json`）。
- **I01 · 写盘前取消**。Live 自动打开安装器（`t02-boot-04.png`），走完 Welcome→Location（Asia/Shanghai）→Keyboard（English US）→Users→Desktop（COSMIC）→Unfree→Partitions（`/dev/sda` 61.00 GiB，EFI，Erase disk）到 Summary（GPT：1024 MiB FAT32 boot + 61437 MiB ext4 root），未按 Install 即 Cancel→Yes（`t02-inst-14/15/16.png`）。取消后 `sfdisk -d /dev/sda` 仍无分区表、首 512 B 摘要 `076a27c7…` 不变、`pgrep -x calamares` rc=1（`i01-post-cancel.json`）。
- **观察（未充通过）**。①安装器 Unfree software 页显示 “Unfree software Loading failed.”，不影响 Next；②VNC 合成输入：每命令新建连接即断会丢事件（丢字/丢点击），驱动改为动作后驻留再断开、并用单连接完成清字段；Shift 大写在 xcb 安装器内未生效，账户名与口令用小写；误触 Switch Keyboard 下拉后其弹出窗拦截右下区域点击，改用侧栏跳转与最大化窗口绕开。均为取证工具侧现象，不计产品缺陷。

### 2026-12-23 · stage: work · PLAN-109 r2 · T-02 安装、登录与业务（V-02）

同一台 VM、同一枚 r03 ISO。普通账户 `j02test`（uid 1000，wheel/networkmanager），口令不写入材料。

- **I02 · 完整安装**。重开安装器（Applications→Install Aunix），Welcome→Location（Asia/Shanghai）→Keyboard（English US）→Users→Desktop（COSMIC）→Unfree→Partitions（Erase `/dev/sda`）→Summary（GPT：1024 MiB FAT32 + 61437 MiB ext4）→Install，**272 s** 后 `All done.`（`t02-inst-46.png`，`i02-install-{start,end}.txt`）。安装后目标盘（经 Live 侧读取，`i02-target-after-install.json`）：GPT `2bbd17c3…`，`sda1` 1 GiB vfat「EFI」、`sda2` 60 GiB ext4「root」；ESP 内 `EFI/{BOOT/BOOTX64.EFI,systemd/systemd-bootx64.efi,nixos/*-6.18.57-*}`；目标 `/nix/var/nix/profiles/system` → `/nix/store/2q385iq07w21ckpfpqz6rjhxscnmcviw-nixos-system-nixos-26.05.19800101.dirty`（**G0**，gen 1）；目标 `/etc/nixos/{configuration.nix,hardware-configuration.nix,flake.nix,flake.lock,autoos/}`，锁 `aef717f9…`；目标账户仅 `root`、`j02test`，无 Live 的 `nixos`。
- **I03 · 脱介质启动**。`vmrun stop soft` 后在 vmx 断开光驱（`sata0:1.present/startConnected=FALSE`）冷启：systemd-boot 直接进入安装代，COSMIC Greeter 列出 `j02 test`、未自动登录（`t02-i03-boot-01.png`）；口令登录进入 COSMIC 桌面（首登向导 Accessibility/Workspaces 点 Skip）。回读（`i03-i05-battery.txt`）：`/`=`/dev/sda2 ext4`、`/boot`=`/dev/sda1 vfat`；`/proc/cmdline` 的 `init=` 指向 G0；`/dev/sr0` 不存在（无介质）；`bootctl list` 唯一条目 `nixos-generation-1.conf`（Generation 1，selected）；UEFI 2.70、Secure Boot disabled、systemd-boot 260.5。
- **I04 · 配置与权限隔离**。`/etc/nixos/flake.lock` SHA-256 `aef717f9…`（与冻结记录一致）；`nix flake show /etc/nixos --offline` 解析出 `nixosConfigurations.autoos`（rc=0）；`configuration.nix` 导入 `./autoos/profiles/target.nix`，硬件引用为本盘 UUID（`de7c5bd7…`/`3991-86DC`），`/etc/nixos` 无 `/mnt/*`、Windows 或用户家目录路径；会话 `Type=wayland Desktop=COSMIC Service=greetd`，`cosmic-greeter` 为 display-manager，gdm/sddm/lightdm/xdm 均 not-found；`services.displayManager.autoLogin.enable = mkForce false`；`j02test` shadow 有哈希，无密码 SSH 的 `sudo -k; sudo -n true` 拒（`a password is required`），带口令 sudo rc=0；宿主侧与机内 `ssh root@` 均 `Permission denied`（`PermitRootLogin no`）；`install-aunix` 不在目标系统；polkit 仅 NixOS 默认 `10-nixos.rules`；`autonix-software list` 目标态 50 项，`install-aunix/gparted/partition-manager` 标 `live-only not-in-this-role`，`dev-*` 标 `not-installed-catalog-only`。
- **I05 · 基本功能**。VNC 键鼠在 Greeter、桌面、向导、应用内均生效；终端可用（SSH 与 GUI 终端）；显示 `card0-Virtual-1 connected 1280x800`；`curl https://releases.nixos.org/` HTTP/2 200（0.82 s）；音频 PipeWire 1.6.6 + WirePlumber，ES1371 虚拟声卡 sink/source 就绪，`speaker-test -l1 -t sine -f 440` rc=0；`loginctl lock-session` 后出现锁屏、口令解锁回到原桌面（`t02-i05-lock-01/unlock-01.png`）；`systemctl --failed` 与 `--user --failed` 均 0 行；会话 `State=active`。Fcitx5 进程在、`fcitx5-remote` 返回 1、Noto Sans CJK 在册。
- **安装态身份（同 OS-108 方法，`probe-identity.txt`）**。`identity 36/36 match`（35 载荷 + `d06.json` 逐文件与 r03 stage 字节相等），额外文件即 12 菜单 + 2 自启动 + 4 个安装入口包装；`--verify-only` 12 格 rc=0，六款 ELF 摘要逐一等于冻结记录（Counter `40786096…`、Notes `af43b87e…`、Explorer `fa4f8266…`、AutoTerm `f348fa36…`、Launcher `0aad83c9…`、设置 `5b55ccbc…`）；`rustc/cargo/zig/gcc/node/auto/python3` ABSENT。
- **Counter 两模式（B09-A/UI-261 同版复核）**。独立窗：鼠标点 `+`×2 → 2，点 `−` → 1，`↑` → 2，`↓` → 1（`t02-app-counter-ind-01..06.png`）；RQ 窗：0 → 点 `+`×2 → 2 → `↑` → 3（`t02-app-counter-rq-01/02.png`），与 H4「A 0→1→2 / B 0→2→3」一致；关最后 RQ 窗后 `auto-ui-tool rqhost` 随之退出，下次 RQ 启动由启动器重新拉起（`launch-notes-rq.txt`：`rqhost session host absent; spawned … listening after 54ms`）。真实指针命中与键盘在两种窗口均生效。
- **Notes 两模式（C03-A 同版复核）**。默认窗 848×520 不见列表/编辑区，须最大化（既有债 `OS107-NOTES-DEFAULT-LAYOUT` 仍在）。独立窗：正文键入 `os109 ime`，Ctrl+Space 起拼音，`ceshi` 出现预编辑与候选 `1.测试 2.侧室…`，Esc 取消后正文保持 `os109 ime`，再 `ceshi`+`1`、`zhongwen`+空格 提交为 `os109 ime 测试中文`；保存后库 `~/.local/share/autoos/notes/inbox.db` 记录 `n-1` rev 2→3；搜索 `zzzz` → `No matching notes`，`ime` → 命中该笔记（`t02-app-notes-*.png`，`notes/inbox-ind-0*.db`）。RQ 窗（480×320 同样须最大化）：重开读回同一笔记，正文续写经预编辑提交为 `…中文rq测试`，保存 rev 4，库 SHA-256 `188c95f5a659fb374b7d78acaeb56f517620a1e855fe08c334855c52523cda46`。附件、冲突拒写、写失败重试本轮未执行。
- **C05-A/C06-A · Launcher → Explorer → AutoTerm 目录链**。Launcher 独立窗列出已安装清单（config/counter/explorer/launcher/notes/term…），键入 `exp` 回车启动 Explorer（`ppid` = launcher 进程）；Explorer 落在 `home/j02test`，中文目录「测试 目录」正常列出，行末菜单含 打开/在终端打开/重命名/复制/剪切/全选/反向选择/清除选择/收藏此目录/删除；点「在终端打开」后 `ui-desktop --launch-installed term … -- --cwd /home/j02test/测试 目录` 拉起 AutoTerm（`ppid` = explorer），提示符 `j02test@nixos:~/测 试 目录`；终端内 `pwd`=`/home/j02test/测试 目录`、`stty size`=`25 82`、`cat proof.txt`=`proof os109`、`cp proof.txt proof2.txt` 后 SSH 侧读到同摘要 `db84fd35…`；`sleep 30` 中 Ctrl-C 出 `^C` 回提示符；`exit 37` 后窗内显示 `[AutoTerm exit: 37]`，关窗后无残留 shell/进程（`t02-app-launcher-0*.png`、`t02-app-explorer-0*.png`、`t02-app-term-0*.png`）。**观察**：经 Launcher→Explorer 链拉起的 Explorer 窗口标题同样显示「启动器」（与 `OS108-TERM-TITLE-LAUNCHER` 同源，范围含 Explorer）。205 项逐个比对、冲突取消、下载与缺服务、目录移交、Launcher 二次聚焦/迟到回执/双用户重登本轮未执行。
- **D05-A · 软件管理**（`flow2-software.txt`、`flow2-ro.txt`、`flow2-v05.txt`）。菜单 `autonix-install.desktop` 的 `Exec` 与 `sw/bin/autonix-install` 包装指向同一 `libexec/autoos/bin/autonix-install`（V-07 入口一致，热键/菜单前后 13 个 `autonix-*.desktop` 集合摘要 `d8a4504a…` 不变）；`autonix-software` 预装项 `neovim-vim` 的 install/uninstall 计划均返回 `not_managed`（只读）；普通用户无 sudo `install hello`（Nix 2.34.9 用户 profile，`hello` 2.12.3 → `Hello, world!`）→ `update hello` → 宿主桥 `/api/tasks` 读到同一 `task_id`（`job_c588335f…`/`job_7d7c54f0…`）；只读主体 `cred=ro` 被拒 `permission_denied: unknown caller credential`，`interface_version auto.install/9` 被拒 `invalid_schema`，停宿主后端口释放；**V-05**：`submit --detach` 后由后台 `systemd-run` 跑完（`succeeded`），新进程重查同一 job、任务数 3→4 不重发；`timeout -s KILL 0.4` 杀掉执行器模拟崩溃，任务如实记 `interrupted`（提示 `the previous attempt stopped before its result was known; run plan again`），`hello` 保留，重试 `update`/`uninstall` 均 `succeeded`。
- **C07-A · 设置应用——首败（开放）**。应用「系统设置」独立窗可开、后端 `auto-os-config-back-server`（autostart，`:17701` `/api/health {"ok":true}`）在线、`/api/modules` 列 9 模块。点「浅色」主题后面板变空并显示 **`Save failed`**（`t02-app-config-ind-02.png`）。定位：`GET /api/config/{desktop,autoterm,ai-daemon,ai-client,auto-musk}` 全部 `404 {"error":"could not read apps/desktop/config.at (/home/j02test/.config/autoos/apps/desktop/config.at): No such file or directory"}`——空白安装的用户没有 `~/.config/autoos/apps/*` 与 `ai-*.at`，发行包 `share/autoos/packages/config` 也不带默认 `config.at`，四个集合模块返回 `400 is a collection`（`config-first-failure.txt`）。应用没有误报成功，但新用户无法读写任何设置模块。归属 auto-os-config，记债务 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS`。
- **本轮未执行（保持待验，不得记通过）**：AV 开发配置运行（目标机无 SDK，须在开发配置机另做）；A2R 用户配置的 Notes 附件/冲突拒写/写失败重试；C04-A 的 205 项逐个比对、同名取消、符号链接删除保护、受控下载与缺 `AUTO_GET_DAEMON`、目录移交；C06-A 的二次聚焦、空目录/冲突 ID、迟到回执、双用户重登、卸载失效；C07-A 的双根与多 Store 隔离、备份与主写故障、系统生效与重启持久化、Config 内 PTY；B08-A 的 `linux_pty`/`pty_lifecycle`/`autoterm-engine-ffi-tests` 全套（仅核到 `libautoterm_core.so` 随包、AutoTerm 实开 PTY）；B09-A 的两档缩放、视频/音频设备与 `libmpv`；Explorer/Term/Launcher/设置的 RQ 窗业务。

### 2026-12-23 · stage: work · PLAN-109 r2 · T-03 更新、回退与失败恢复（V-03）

同一台 VM。VMware 快照 `g0-installed`（空盘安装后）与 `g0-baseline-before-u01`（U01 前）。证据目录 `/root/os109-evidence`（配置备份 `nixos-g0`、`*.sha256`、各步日志），主机侧 `auto-os/t03/`。

- **U01 · 声明式更新跨重启**（`u01-prep.txt`、`u01-switch.txt`、`u01-after-reboot.txt`）。G0=`2q385iq0…` gen 1，`command -v hello` 无；备份 `/etc/nixos` 后在 `environment.systemPackages` 加入 `pkgs.hello`（锁仍 `aef717f9…`，`stateVersion "26.05"`）；`nixos-rebuild switch --flake /etc/nixos#autoos` **rc=0，55 s** → **G1**=`/nix/store/2wg6m8i51vfgcw0ps9037n7iw6ids3x0-nixos-system-nixos-26.05.19800101.dirty` gen 2，`hello` → `Hello, world!`，G0 保留，`--failed` 0。重启（boot id `10debbc2…`）后默认进入 Generation 2，`hello` 仍可用，锁不变，六款 ELF 与 `/api/health` 不变。
- **R01 · 运行中回退**（`r01-rollback.txt`）。裸 `nixos-rebuild switch --rollback` **rc=1**（按主机名 `nixos` 查找 `nixosConfigurations."nixos"` 不存在——D02 记录的技术债仍在）；`--rollback --flake /etc/nixos#autoos` **rc=0，16 s** → `/run/current-system` 回到 G0 `2q385iq0…`，新终端 PATH 无 `hello`（store 内副本仍在，属预期），`/etc/nixos` 仍含 `pkgs.hello`，网络 200、应用 `--verify-only` rc=0。
- **R02 · 启动菜单回退**（`r02-reswitch.txt`、`r02-bootmenu*.png`、`r02-after.txt`）。再次 `switch` rc=0（24 s；配置与 gen 2 相同，系统路径同为 `2wg6m8i5…`，未新增代际）。重启在 systemd-boot 菜单（`r02-bootmenu.png`：Generation 2 高亮、`Boot in 5s.`）按 `↓` 选 **Generation 1** 回车；boot id `d0fc8028…`，登录后 `/run/current-system`=`2q385iq0…`（G0），`/nix/var/nix/profiles/system`=`2wg6m8i5…`（默认仍 gen 2，两者分别记录），`hello` 不在 PATH，桌面、网络、六款 `--verify-only`、用户数据均正常。
- **R03 · 配置源恢复**（`r03-restore-switch.txt`、`r03-after.txt`）。从 G0 备份恢复 `/etc/nixos`：`R03_DIFF_CLEAN=OK`、`pkgs.hello` 计数 0、锁 `aef717f9…`；`switch --flake /etc/nixos#autoos` rc=0（35 s）得 **gen 3 → `2q385iq0…`**（与 G0 同路径）；重启后默认进入 Generation 3，`R03_CONFIG_CLEAN=OK`，`stateVersion "26.05"`，账户 `j02test` uid 1000，`--failed` 0/0；用户哨兵、Notes 库（`188c95f5…`）、`测试 目录/proof*.txt` 四项 `sha256sum -c` 全 OK，权限 644/700 不变。
- **数据边界**。三次代际切换、两次重启、一次菜单旧代启动后：系统代（`/run/current-system`、profile、boot 条目）、配置源（`/etc/nixos`）、用户数据（家目录哨兵、Notes 库、终端写出文件、`~/.local/state/autonix/auto-install` profile 代 1～4）四类状态分别核对，回退只改系统代，不动配置源与用户数据；恢复配置源后重建才回到原集合。
- **F01 · 安装下载失败**（一次性 VM `vm/PLAN-109-F01/`，另一块 61 GiB 空盘，VNC 5991；`f01-*.txt`、`t03-f01-*.png`）。联网时 `cache.nixos.org` 解析成功、`nix-cache-info` HTTP 200，证明介质外有必需下载；`nmcli networking off` 后 `nmcli networking`=`disabled`、`getent hosts cache.nixos.org` 无地址输出、`ens160 unmanaged`（`t03-f01-offline-proof.png`，图中 `resolve-rc=1`；脚本收据 `f01-offline.json` 同命令记 `resolve-rc=0` 无地址、`curl-rc=0` 伴 `http=000`，返回码口径反常，复审 F-3——离线事实以截图、`nmcli disabled`、`http=000` 与安装器 `Could not resolve host` 互证为准）；离线走完安装器并 Install，**105 s** 后弹 `Installation Failed · nixos-install failed · … unable to download 'https://cache.nixos.org/nix-cache-info': Could not resolve host: cache.nixos.org`，未到 Finish（`t03-f01-inst-end2.png`）。失败后目标盘状态（`f01-failed-state.txt`）：GPT 与两分区已建，仍挂在 `/run/autoos-installer/calamares-root-6uwvj5cu{,/boot,…}` 8 个挂载点——分区未自动还原。恢复：`nmcli networking on`（`enabled`/`connected`/解析恢复），按记录步骤卸载残留挂载、`wipefs -a`、`sfdisk --delete` 回到无分区表（首 512 B `bfec8abd…`），重装 **740 s** 到 `All done.`（`t03-f01-reinstall-end2.png`；双 VM 并行时下载慢于首台），断 ISO 冷启进入 COSMIC Greeter（用户 `test`，`t03-f01-coldboot.png`）。

- **F02 · 构建失败保护**（WSL `Ubuntu-22.04`，Nix 2.35.3；`f02-wsl-run2.txt`，夹具 `~/os109-f02/`）。隔离源快照取 r03 实际构建用的 `src.tar`（`flake.lock` `aef717f9…`、`flake.nix` `89d92775…` 与冻结记录一致）；隔离导出目录 `/mnt/e/AutoOS/artifacts-os109-f02/70bc845ec…/` 放三件套副本（ISO `c9e0ed0f…` 4,426,297,344 B、`SHA256SUMS` `58375d54…`、`manifest.json` `d089921a…`，与原目录逐项摘要相同）。对照：`scripts/check-config.sh` PASS、`nix flake check --no-build` rc=0。注入：在 `profiles/target.nix` 模块闭括号 `}` 之后追加一行 `environment.systemPackages = lib.mkForce [ pkgs.os109ThisPackageDoesNotExist ];`，以原入口 `AUTOOS_SOURCE_COMMIT=70bc845ec… AUTOOS_EXPORT_DIR=<隔离目录> bash scripts/build-iso.sh` → **rc=1，1 s**，因追加位置在闭括号之后，失败形态是**语法错误**，于配置求值点定位到 `…-source/profiles/target.nix:30:30`（`f02.sh` 的 `fault-build.log`）。失败后三件套 `sha256sum -c` 全 OK，导出目录仍只有原三件（无 `.partial`、无新 ISO、`manifest.json` 未被改写），`flake.lock` 不变。恢复夹具后 `check-config.sh` 与 `flake check` 再次 rc=0；原交付目录 `plan-108/auto-os-distro/iso/70bc845…/` 三件摘要不变。**首跑作废**：首轮夹具在非登录 shell 下 `nix: command not found`，属依赖准备失败，不作反例；该轮原始输出**未留档**（被后续完整运行覆写，现存 `f02-wsl.txt` 为一轮完整的对照→故障→修复序列，复审 F-2）。

### 2026-12-23 · stage: work · PLAN-109 r2 · T-04 键全集复核与交 1419（V-04）

被测身份全程同一：ISO `c9e0ed0f…`（主机与 VM 内各算一次）、发行提交 `70bc845ec…`、锁 `aef717f9…`、冻结记录 `docs/reports/plan-108-freeze.json`（候选 `d06-r03`，门禁 rc=0）、安装态 36/36 逐文件与六款 ELF 相等；G0 `2q385iq0…`。主机侧原始记录在 `D:/autostack/plan-artifacts/plan-109/`（`auto-os/t01`～`t03`、`vm/shots`），不入库。

| 键 | 结果 | 同版证据 |
|---|---|---|
| I01 取消不写盘 | 通过 | 首扇区 `076a27c7…` 前后一致、取消后无分区表 |
| I02 空盘安装 | 通过 | `All done.` 272 s；GPT/ESP/`systemd-boot`；G0 gen 1 |
| I03 断介质启动与登录 | 通过 | `/dev/sr0` 不存在，`/`=/dev/sda2，Greeter→COSMIC，重启持久（boot id 三次变更） |
| I04 配置与权限隔离 | 通过 | 锁一致、`nixosConfigurations.autoos`、autoLogin off、root SSH 拒、sudo 需口令、Live 项 `not-in-this-role` |
| I05 基本功能 | 通过 | 键鼠/终端/显示/HTTP2 200/`speaker-test` rc=0/锁屏解锁/failed 0；IME 拼音在应用内实测 |
| U01 更新跨重启 | 通过 | `2q385iq0…`→`2wg6m8i5…`，`hello` 重启后可用，锁不变 |
| R01 运行中回退 | 通过（裸命令首败保留） | `--rollback --flake` rc=0 回 G0；裸 `--rollback` rc=1（`OS109-BARE-ROLLBACK-HOSTNAME`） |
| R02 菜单回退 | 通过 | systemd-boot 选 Generation 1，运行系统 G0、默认 profile 仍 gen 2 |
| R03 配置源恢复 | 通过 | `R03_DIFF_CLEAN=OK`，gen 3→G0 路径，用户四文件 `sha256sum -c` OK |
| F01 安装下载失败 | 通过 | 离线 105 s `nixos-install failed … Could not resolve host`；分区未自动还原（已记）；恢复后重装 740 s、脱盘启动 |
| F02 构建失败保护 | 通过 | rc=1 定位求值点，三件套与锁不变，修复后求值通过 |

应用业务键（按 §6 分工）：D05-A V-04/05/07/08 通过；C03-A 预编辑/取消/提交/保存/搜索/两窗重开通过，附件/冲突/写失败待验；C05-A 目录链通过（缺库拒绝与 RQ 窗未做）；C06-A 仅经目录链间接覆盖，专项待验；C04-A 仅中文目录列出与「在终端打开」，其余待验；C07-A **首败开放**（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`）；B08-A 仅同版库随包与 AutoTerm 实开 PTY，测试套未跑；B09-A 仅 Counter 两窗口指针命中与键盘，缩放/媒体待验（2026-12-23 复开机只读补核，`t02/b09-ro.json`：目标态 `/nix/store` 无 mpv/libmpv 输出路径、已装应用 ELF 无 mpv 链接；VM 无 `/dev/video*`，仅 ENS1371 音频设备）。**两档缩放补做通过**（2026-12-23，`b09-200-counter.png`、`b09-150-apps.png`、`b09-150-term.png`、`b09-150-counter.png`、`t02/b09-outputs.ron`）：COSMIC Displays 切 **200%** 后 Counter 独立窗随缩放重排，点 `+`×2 与 `↑` 命中，计数 3；注销重登切 **150%** 后 AutoTerm 字号与栅格随缩放（58×14）、键盘输入回显，Counter 点 `+`×3 与 `↑` 命中，计数 4；桌面、面板、Dock 同步缩放。**观察**：200% 下 1280×800 的 COSMIC 设置窗内容被裁切（Scale 下拉在可视区外），须改 `~/.local/state/cosmic-comp/outputs.ron` 并重登才能切回（记 `OS109-OBS` ④）。视频设备、`libmpv` 在本机无可验对象，保持待验；OS-107 四格中的 Counter A2R 两格与 Notes A2R 两格同版复核通过。未执行项汇总于 `OS109-HANDOFF-OPEN-ITEMS`。

**交 1419 的结论**：11 个安装/恢复键在 `d06-r03` 上全部有可复算证据；应用业务有 1 个未修复首败（设置应用对新用户不可用）和一组未执行项。按 §7「首败需具名修复和重验」，本案**不具备归档条件**，T-06 的归档保持挂起，待 auto-os-config 修复并重冻后在同版复验 C07-A，并补齐或由 1419 具名裁定未执行项。auto-lang 侧排期文件（`v06-m3-m35-execution.md`、`1418` 计划）当前有他人未提交修改，本案不改写，交 1419 的指针以本节与 `docs/reports/plan-109.md` 为准。

- **T-05 · review（2026-12-23）· outcome: blocked**。独立复审见 `docs/reviews/plan-109.md`（`reviewed_commit: 9ca6505`，final scope）。复审现场重跑门禁 rc=0，装机只读回读（G0/G1 代际、锁、六款 ELF、C07-A 404 仍复现）与证据逐项一致；11 个安装/恢复键及已执行应用业务键全部成立，诚实性审计通过。**F-1（高，阻断归档）**：C07-A 首败（`OS109-CONFIG-FRESH-USER-NO-DEFAULTS`）未修复——后续步骤依赖 auto-os-config 具名修复、可能的 D06 重冻与用户对未执行项的裁定（§10 ①②），故判 blocked 而非 needs_fix。F-2～F-5 记录口径注记已回填上文 T-03（F-2 作废首轮未留档、F-3 F01 返回码口径、F-4 语法错误形态、F-5 `probe-identity.txt` 尾行 rc=1 为远程末尾 `ls` 退出码，与 36/36 身份判定无关）；F-6 OS-108 祖先更正经复审独立复现成立。**归档前须闭合**：C07-A 修复 → 重冻 D06 → 同版空盘机普通用户重验 C07-A → `OS109-HANDOFF-OPEN-ITEMS` 补做或 1419 具名裁定；届时只需复核新候选身份、C07-A 重验与门禁，再走 AC-05。

- **交接项补做 · C04-A（2026-12-23，同一台机、同一候选；`c04-*.png`，夹具 `~/c04test`）**。①**符号链接删除保护通过**：选中 `dst/link-a`（指向 `../a.txt`）→ 行末菜单「删除」→ 确认对话框「确认删除项目？」→「确认删除」；事后仅链接消失，`a.txt`（`cca1ffcb…`）与 `dst/a.txt`（`7e4fa2eb…`）摘要不变。②**同名拒绝通过**：复制 `a.txt`，进入已有同名文件的 `dst` 粘贴 → 提示「已存在同名项目: a.txt」，未覆盖、未弹覆盖询问，`dst/a.txt` 摘要不变。③对照：粘贴到空目录成功（`empty dir/a.txt` = `cca1ffcb…`），空目录显示「此目录为空」。④**关窗清退通过**：点关闭后 `autonix-explorer` 进程退出，重新启动为新进程（pid 变化）。⑤**发现**：以 `ui-desktop --launch-installed explorer -- --cwd <目录>` 启动时，参数已传入（进程命令行含 `--cwd /home/j02test/c04test/dst`），但窗口落在 `home/j02test` 而非指定目录（`c04-42.png`），记 `OS109-EXPLORER-CWD-IGNORED`。⑥观察：仅选中 1 项时状态栏显示「3 项已选 · 22 B」（含已删除的链接），计数口径可疑（`OS109-OBS` ⑤）。取证工具注记：VNC 跨命令重连会丢点击，双击、行末菜单须在同一连接内完成；窗口未最大化时行末「…」列在可视区外。**C04-A 仍未执行**：205 项逐个比对、重命名、受控下载与缺 `AUTO_GET_DAEMON`、指定目录移交（受 ⑤ 影响）、拒写的其他形态。

- **T-06 续 · C07-A 首败修复与重冻（2026-12-23，用户裁定：立计划修复、继续补做、排期文件暂不动、暂不推送）**。
  - **修复**（auto-os-config [PLAN-020](../../../../auto-os-config/docs/plans/archive/020-fresh-user-config-defaults.md)，`36ca54f` + `a94390e`，独立复审两次 pass with notes）。首败实为两层：①空白安装的用户没有 `config.at`，后端 `GET /api/config/*` 404；②原生轨设置应用的 `http.put` **不带 `Content-Type`**，后端 axum `Json` 以 415 拒绝（r04 装机复验时用 `strace` 抓到，`c07a/r05-strace-put.txt` 留有 r05 上的同形请求与 200 响应）。修法都在后端：五个单文件模块内嵌空体默认模板，缺文件时回落、`meta.default` 标明、首次保存建父目录；带体端点改用不要求 `Content-Type` 的 `AnyJson` 提取器。前端未改。
  - **重冻 D06 → `d06-r05`**。后端以 OS-108 同一交叉环境重构建（Zig 0.15.1、`x86_64-linux-gnu.2.42`、sysroot `plan-153/sysroot-openssl`；auto-lang `e8fbe95a9e`），ELF `770aeabb…` → `4f3eb662…`。包 `os108-d06-r05.tar.zst`（139,063,520 B，`5d9f8343…`）相对 r03 **只有后端一个文件不同**，索引 `bbbede5c…`，35 载荷/12 菜单/2 自启动不变。中途的 r04（`42582d2`，只含第①层修复）装机复验仍 `Save failed`，据此才抓到第②层，r04 不是候选。发行仓 `936e5b7b…`（main，`42582d2` 之上），WSL 门禁全过（check-config、test-config、16 项 test-m35-release、flake check，锁仍 `aef717f9…`）；ISO `3f950260…` 4,426,297,344 B。冻结记录 [plan-109-freeze.json](../../reports/plan-109-freeze.json)，门禁 `scripts/check_d06_candidate.py` **rc=0**（stage/pack/iso/distro/rollback，`c07a/r05-gate.txt`）。r04 的包、ISO、发行仓提交保留为过程材料。
  - **同版空盘安装**（新 VM `vm/PLAN-109-R05/`，另一块 61 GiB 空盘，VNC 5993）：Live 自动开安装器，Erase `/dev/sda` → `All done.`（06:59:32Z 起，07:12:59Z 轮询见到，≤ 807 s）；断介质冷启进 Greeter，账户 `j02 r05`，系统 `d6x0bcax…`，安装态身份 **36/36** 与 r05 stage 逐文件相等（`c07a/r05-probe-identity.txt`），后端为 r05 ELF，锁 `aef717f9…`。
  - **C07-A 重验**。全新用户（`~/.config/autoos` 不存在）：五模块 GET 均 200 且 `meta.default: true`，四个集合 200 `[]`，GET 不落文件；设置应用打开正常，点「浅色」**不再 `Save failed`**，`apps/desktop/config.at` 连同父目录建立（`c07a-r05-02.png`、`c07a/r05-save-1.txt`）；切到 Dock 页选「顶部」，新字段合并进文件、原字段保留、`.bak` 生成；关闭重开、**重启**（boot id `b17b889e…`）后文件与接口读回一致（`c07a/r05-reboot.txt`）；非法值仍 400。
  - **重验中发现的新缺陷（开放）**：重开或重启后，设置界面主题按钮高亮仍是「深色」，与已保存的 `dark_theme : "false"` 不一致（`c07a-r05-08.png`、`c07a-r05-10.png`）；文件里布尔被写成字符串 `"false"`。记 `OS109-CONFIG-THEME-READBACK`。另：AutoTerm 页控件重叠、「New Session」点击无可见会话（Config 内 PTY 仍待验，`OS109-OBS` ⑥）。
  - **B09-A 两档缩放与 C04-A 四项的补做证据取自 r03 安装机**；r05 相对 r03 只换后端，这两项不涉及设置后端，结论沿用。

- **交接项补做 · 第二批（2026-12-23，`d06-r05` 安装机 `j02r05`）**。①**Explorer 重命名通过**：行末菜单「重命名」→ 对话框预填旧名 → 改为 `renamed-by-explorer.txt` → 盘上旧名消失、新文件 10 B 内容不变（`c04-r05-06..08.png`、`c07a/c04-rename.txt`）。②**AutoTerm RQ 窗业务通过**：经安装菜单 `autonix-term-rq.desktop` 的 Exec 启动，日志「采纳 rqhost daemon」、引擎库随包加载；窗内 `echo`、`stty size`（26 82）、`exit 5` → `[AutoTerm exit: 5]`；关窗后应用进程与 `auto-ui-tool rqhost` 均退出（`rq-term-01/02.png`、`c07a/rq-term-*.txt`）。③**二次激活不聚焦（发现）**：经 `ui-desktop --launch-installed` 再次启动已在运行的 Counter 或 Launcher，均新起第二个进程、第二个窗口（`c06-focus.txt`、`c06-focus-launcher.txt`），Launcher 第二实例的 MCP 端口回退到 9248；是否承诺单实例聚焦待 auto-ui/应用侧确认，记 `OS109-SECOND-ACTIVATION-NEW-INSTANCE`。④观察：Explorer 列表不随外部文件变化自动刷新，F5 也无效，须点侧栏重进目录（`OS109-OBS` ⑦）。

- **交接项补做 · 第三批（2026-12-23，`d06-r05` 安装机）**。**受控下载与缺下载服务通过（附观察）**：会话环境无 `AUTO_GET_DAEMON`；Explorer 下载面板显示「未配置下载服务地址」与「暂无下载任务」；输入链接点「下载到当前目录」后任务列表仍为空、家目录与 `Downloads` 无新文件，未静默成功（`c04-dl-02/03.png`、`c07a/c04-download.txt`）。观察：点击后没有针对该动作的即时提示，只有面板常驻的警示（`OS109-OBS` ⑧）。

- **交接项补做 · 第四批（2026-12-23，`d06-r05` 安装机）**。**Explorer、Launcher、设置的 RQ 窗启动与清退通过，窗内业务未执行**：三者与 Notes 一样经各自 `autonix-*-rq.desktop` 的 Exec 启动，日志均为「rq 模式：采纳 rqhost daemon」，四个 RQ 窗同时渲染（`rq-four-01.png`）；结束后四个应用进程全部退出，会话自启动的 `auto-ui-tool rqhost` 仍在（`c07a/rq-four.txt`）。这三款的 RQ 窗内业务操作本轮没有做，仍属待验。观察：设置应用 RQ 窗在默认尺寸下卡片被压成竖排文字、内容裁切，须放大才可用（`OS109-OBS` ⑨）。

- **交接项补做 · 第五批（2026-12-23，`d06-r05` 安装机）**。①**Notes 的 RQ 窗业务通过**：经 `autonix-notes-rq.desktop` 启动，点「New note」建出 `n-1`，在编辑区键入正文，出现「Unsaved changes」，点「Save」与「Pin note」后 `inbox.db` 为 `revision 2`、正文与 `pinned=1` 一致；「Delete」为两步确认，落库 `state=trashed`（软删除）；关窗后重开列表显示「No notes yet」，与库一致；请求表留 `create`/`update` 两条（`notes-rq-05..14.png`、`c07a/notes-rq-r05.txt`、`c07a/r05-notes-inbox.db`）。②**Explorer 205 项逐个比对通过**：夹具 `~/c04bulk/big` 205 个文件（9572 B）经行末菜单「复制」→ 侧栏「桌面」→「粘贴到此处」，副本 `~/Desktop/c04bulk/big` 205 个文件，`sha256sum -c` 205/205 一致，逐文件清单摘要两端相同（`b2d8ba75…`；`c04bulk-02..08.png`、`c07a/c04-205-r05.txt`）。③对照通过：把目录粘贴到其自身子目录被拒，提示「不能将文件夹放入自身内部: c04bulk」，盘上无变化。④**发现**：RQ 窗标题栏的「展开/最大化」按钮点了不是放大而是关窗——宿主日志随即「末窗关闭——daemon 退出」，应用以 `HostLost` 退出，Notes 上两次复现（单击、双击各一），记 `OS109-RQ-EXPAND-CLOSES-WINDOW`；RQ 窗默认 480×320 下 Notes 列被压成约 30 px 竖条，拖边框放大后才可用。⑤观察：Explorer 独立窗里 Ctrl+V 无反应，粘贴只能点提示条上的「粘贴到此处」；提示条压在状态栏文字上（`OS109-OBS` ⑩⑪）。

- **交接项补做 · 第六批（2026-12-23，`d06-r05` 安装机）**。①**Launcher 的 RQ 窗业务通过（附观察）**：搜索框键入 `counter` 回车，拉起 Counter 独立窗（进程 `autonix-counter --render-mode independent`），点 `+`×2 计数为 2，关 Counter 后进程退出（`rql-01..04.png`）。观察：启动完成后 Launcher RQ 窗内容变空白，并留下一块不消失的「打开启动器」提示（`rql-05.png`）。②**设置的 RQ 窗业务通过（附发现）**：拖边框放大后完整渲染，切页到 System Overview 正常，关窗后应用退出（`rqc-01/02.png`）；主题高亮仍为「深色」而文件是 `dark_theme : "false"`，与独立窗同一现象。点主色调红色后 `apps/desktop/config.at` 无变化（未追查主色调的存储位置）。③**发现**：安装机上 `GET /api/system-info` 全为空值——OS、内核、主机名、CPU 均 `n/a`，核心数与内存为 0，磁盘与 GPU 为空，设置应用的 System Overview 相应全显示 `n/a`/`0 / 0 MB free`（`c07a/rq-lc-r05.txt`），记 `OS109-CONFIG-SYSTEM-INFO-EMPTY`。

- **交接项补做 · 第七批（2026-12-23，`d06-r05` 安装机）**。**C06-A 的空目录与重复 ID 未能验成（发现）**：沿 Launcher-005 V-01 的做法给 `ui-desktop --launch-installed launcher` 换 `--packages-root`。①指向空目录时启动被拒（`linux_pkg.resolve: package 'launcher' not found`，因为启动器自身的包也得在该目录下）；②目录里只放启动器一个包（等价「没有可启动应用」）时启动器正常起来，但列表仍是完整的已装清单（config、counter、explorer、launcher…），不是空；③目录里把 counter 复制成两份（重复 ID）时列表同样无变化、无重复项。结论：启动器的应用清单不取自传入的 `--packages-root`，空目录与重复 ID 在安装机上造不出不同结果，记 `OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT`（待确认清单来源契约；与 `OS109-EXPLORER-CWD-IGNORED` 同类）。证据 `c06-empty-02.png`、`c06-dup-01.png`、`c07a/c06-empty.txt`、`c07a/c06-dup.txt`。顺带确认：第二个启动器实例的 MCP 端口由 9247 回退到 9248。C06-A 的迟到回执、拒绝不入历史、双用户重登、卸载失效本轮未做，仍待验。

- **交接项补做 · 第八批（2026-12-23，`d06-r05` 安装机）**。**C03-A 的两窗冲突拒写未验成（附观察）**：先后经安装菜单开两个 Notes 独立窗，准备让两窗装着同一修订再先后保存。实测第一个窗点「New note」后内容区没有出现笔记条目和编辑区（空白），在其上键入的文字也看不到；第二个窗（缩小后）正常显示该笔记为「Saved」。数据库侧第一个窗的点击是生效的（`requests` 依次有 `ui-new-3`、`ui-new-4`，建出 `n-2`、`n-3`），即**输入被处理但界面没有跟上**；第一个窗也拖不动。因为看不到编辑区，冲突场景没有做成，仍待验。证据 `c03-conf-01..11.png`、`c07a/c03-two-windows.txt`。观察记入 `OS109-OBS` ⑬。

### 2026-12-23 · stage: merge · PLAN-109 r2 · T-06 · 用户裁定、归档复审与守卫清理（AC-05）

- **用户具名裁定（2026-12-23）**：① `OS109-CONFIG-THEME-READBACK` 与 `OS109-CONFIG-SYSTEM-INFO-EMPTY` 维持开放记债，不在 OS-109 重出 `d06-r06`，具名转交 PLAN-1419 联签阶段裁定（原阻塞首败 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` 已于 `d06-r05` 闭环）；② 本机不可测项（B08-A 三套 PTY 测试套、AV 开发配置、B09-A 视频设备与 `libmpv`）与契约/缺陷阻断项（`OS109-EXPLORER-CWD-IGNORED`、`OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT`、`OS109-SECOND-ACTIVATION-NEW-INSTANCE`）具名转交 PLAN-1419；③ 其余本机待验/受阻项（Notes 两窗冲突拒写及 `OS109-OBS` ⑬ 阻断、Notes 附件/写失败重试/服务缺失恢复；C06-A 迟到回执/拒绝不入历史/双用户重登/卸载失效；C07-A 双根多 Store 隔离/备份与主写故障/系统生效其余子项与 Config 内 PTY；Explorer RQ 窗内业务；AutoTerm 缺库拒绝）停止在 OS-109 补批并具名转交 PLAN-1419，均保持未验/受阻，不记通过；④ `auto-lang` 侧排期文件暂不改动，留待 PLAN-1419 统一更新；本轮归档提交留本地，暂不 push。
- **报告与债务**：刷新 `docs/reports/plan-109.md` 对齐 `d06-r05`、八批补做与用户裁定（消除旧 `d06-r03` / 首败开放残留表述）；`docs/plans/DEBTS.md` 中 `OS108-HANDOFF-OS109-OPEN-ITEMS` 关闭并归口 `OS109-HANDOFF-OPEN-ITEMS`，所有 `OS109-*` 债务链接更新至 `archive/109-m3-installed-system-acceptance.md`。
- **AC-05 归档复审**：见 `docs/reviews/plan-109.md` 文末「归档复审（AC-05）」，结论 **pass with notes（归档放行）**；`docs/reports/plan-109-freeze.json` 与 `auto-os-distro/r05/d06-r05-freeze.json` SHA-256 一致（`9bc0fa22…`），`scripts/check_d06_candidate.py` 清理前后均 `rc=0`。
- **VM 与材料清理**：清理前实查 `vmrun list` 发现 `PLAN-109-R05/Aunix-R05.vmx` 仍在运行，先执行 `vmrun stop ... soft`（`rc=0`）并复核仅余无关的 `AutoOS-COSMIC.vmx` 且无 `*.lck`；对 6 个待删目录逐个执行 `pwsh -NoProfile -File D:/autostack/wt-guard.ps1` 全 `clean`（`rc=0`）后删除 **9,528 文件 / 54,772,399,043 B（约 51.0 GiB）**（`vm/PLAN-109`、`vm/PLAN-109-R04`、`vm/PLAN-109-R05`、`auto-os-distro/iso/42582d2b…`、`auto-os-distro/r04`、`c07a`）。具名持有 **559 文件 / 5,335,529,280 B（约 5.0 GiB）**（`auto-os-distro/iso/936e5b7b…`、`auto-os-distro/r05`、`auto-os`、`tools`、`vm/shots`）待 PLAN-1418 / PLAN-1419 签收后释放。
- **专树与分支**：`D:/autostack/.wt/os-109` 不存在；已合并分支 `codex/os-109`（`fc7c510`）已 `git branch -d` 删除。
- **终态**：`status: archived`；移入 `docs/plans/archive/109-m3-installed-system-acceptance.md`。

## 10. 待澄清事项

- ~~由发行负责人在执行前确认隔离虚拟机、空白盘与可恢复快照。~~ 2026-12-23 已落实：专用 VM `plan-109/vm/PLAN-109/`（新建 61 GiB 空盘，快照 `g0-installed`、`g0-baseline-before-u01`）与一次性 F01 VM；未触碰用户既有 VM 与盘（归档收尾已软关机并按守卫清理）。
- ~~待用户裁定：①C07-A 首败 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS` 的修复归属与是否触发 D06 重冻；②`OS109-HANDOFF-OPEN-ITEMS` 中未执行项是由本案继续补做，还是由 1419 具名范围裁定；③auto-lang 排期文件的更新时机。~~ 2026-12-23 已全部裁定闭合：①已由 `auto-os-config` PLAN-020 修复并重冻 `d06-r05`、同版空盘重验闭环，新发现的主题复读与系统信息空值记债转交 1419、不出 `r06`；②全部本机不可测、契约/缺陷阻断与其余待验/受阻项停止补批并具名转交 PLAN-1419（见 `OS109-HANDOFF-OPEN-ITEMS`）；③`auto-lang` 排期文件暂不改动，留待 PLAN-1419 统一更新。
