---
plan_id: PLAN-107
status: archived
feature_name: "M3 C02 · Counter 与 Notes 安装机八格"
author: [Codex, ZCode]
created_at: 2026-12-20
updated_at: 2026-12-22
plan_revision: 6
supersedes_spec_components: [docs/specs/release/linux-app-launch.md]
new_spec_components: []
touched_goals: []
affects: [auto-os/desktop]
current_step: 6
total_steps: 6
---

# PLAN-107 · M3 C02 · Counter 与 Notes 安装机八格

## 0. 变更摘要

**Windows 主办。** 先用 Counter 校准四条入口，再复验 Notes 四格，先排除共用宿主、菜单和包的错误。

## 1. 目标

同一套交互在 AV 开发、A2R 安装各自的独立窗和 RQ 下完成。两款共八格逐格核事件与回收。

## 2. 架构方案

从 [UI-277](../../../../auto-ui/docs/guides/spark-counter-matrix.md) 迁移用例和预期。用 OS 的 `host/desktop/src/ace_host.rs` 与 `private_rqhost.rs` 追踪实际窗口所有者。

## 3. 技术栈

COSMIC、Wayland、ui-desktop、RQHost、AV、ELF。Windows 侧组织候选，现场为专用 Aunix x86-64 虚拟机和普通用户会话。Spark 交同源输入与复建方法。

## 4. 需求分析与背景调查

[联合排期](../../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-3) · [状态与执行顺序](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../../specs/release/linux-app-launch.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-099](099-m3-linux-launch-and-package-consumption.md) 已验证基础包消费，OS-100 交 H3，UI-277 交 X11。以上均未覆盖本次安装机八格。

**前置和交接。** 接 Man-009 的入口与 Notes-010 的数据和服务合同。OS-106 提供安装机后实跑，中文和文件服务采用 UI-261 的现场基线。交 OS-108 后续联验。

## 5. 详细设计

1. 固定 `002-counter` 的源码、实际安装 ID、构建记录、包内二进制和菜单命令。核安装目录只读且桌面启动未触发编译。
2. AV 在单独开发配置运行。双实例分别计数，切焦点并尝试键盘激活，插入一次宿主丢失。
3. 按同样手势重开，核窗口计数、旧消息隔离、进程树和端点归零。

### 规范增量

SD-01 · 沿用 `docs/specs/release/linux-app-launch.md`。r3～r5 仅验证既有合同；r6 经用户授权修复首败 4 后，启动器新增「RQ 宿主缺席时自动拉回」的公共行为，已作为规范增量写入该规范 §2，`supersedes_spec_components` 记该文件，无新规范组件。AC-02、03 的结果记入报告。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

按[W3 八格及判据](../../../../auto-lang/docs/design/strategy/v06-m3-wave3.md#acceptance)执行。Notes 使用 015-notes，核显式覆盖与 XDG 默认目录、真实存储进程和资源服务。中文预编辑取消或切窗不串字，拒写及过期 revision 不覆盖旧值，重试后核搜索、草稿、附件哈希与端口清退。

均待执行。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

在 Counter 项目运行 `auto run -r av` 和 `auto run -r av --av-window rq`，再以安装清单中真实 ID 运行 `ui-desktop --launch-installed <id> --render-mode independent` 与 `--render-mode rq`。对照菜单实启和 `readelf -h`、`sha256sum`。

- **V-01**　确认实际安装 ID、二进制与后端，故意换错摘要的隔离副本应被拒绝。
- **V-02**　Counter 四格由键鼠使状态从 0 到 1。双实例分别达到 2、1，缩放与切焦点不得串写。
- **V-03**　终止本案专属 RQHost 后错误可诊断，重启不重放旧事件。退出不残留子进程或端点。
- **V-04**　重启系统后以普通用户从菜单启动同版包。AV 改动后重跑与固定 A2R 的结果可区分。

### 集中验收交接

T-02 核 Counter 与 Notes 的入口和键鼠，T-03 核隔离、故障、拒写与附件，T-04 重启回读。交 OS-108 两款各四格共八格，逐格标明实例、进程、数据和端点。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| B07-A | [Man-009 · B07](../../../../auto-man/docs/plans/archive/009-m3-public-av-a2r-rq.md) | P-02/P-03 的 x86-64 正路径。OS-102 先按 H3 最小包核 AV 工程与 A2R 安装包各两窗。OS-106 核包、菜单与发行记录，OS-107 在安装机复测 Counter 计数、双实例、断连和重开。 |
| C03-A | [Notes-010 · C03](../../../../auto-notes/docs/plans/archive/010-m3-notes-installed-recovery.md) | UI-261 核输入与文件服务，OS-106 装 Notes 并核服务、数据根和库。OS-107 核四格中文预编辑、取消、保存、搜索、附件、冲突拒写与重启恢复，连同 Counter 交八格。OS-109 核同版回归。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 和 §6 交接表两款八格实跑，Counter 计数及 Notes 正文、搜索与附件读回正确。核 §6 集中验收交接项及其适用范围。
- AC-03 · work · V-03、04 重连、重开和失效入口的结果可复核。
- AC-04 · review · 独立复核实际生产与消费路径、差异、负控和 SD-01。未解决的必验缺口保持开放。
- AC-05 · merge · 复核冻结版本与受影响验证集。合入后核对报告、规范影响、交接、归档及本案材料和专树清理。

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

获准后使用独立专树 `D:/autostack/.wt/os-107/auto-os`，分支 `codex/os-107`。主检出仅做计划簿记。材料登记到 `D:/autostack/plan-artifacts/plan-107/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [x] T-01 · work · 核 §4 前置，建立已安装清单和样本对应表。 V-01，AC-01。
- [x] T-02 · work · 接 T-01，校准公开入口和键鼠路径。 V-02，AC-02。同步核本案集中验收交接项。
- [x] T-03 · work · 接 T-02，逐格复核双实例与故障恢复。 V-02、03，AC-02、03。（r6 补完首败 3、4 与四格附件，见 §9）
- [x] T-04 · work · 接 T-03，完成两款重启回读、交接八格与全部负控。V-04，AC-03。
- [x] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-107.md`。AC-04。（r6 重审，有条件通过，处置后 pass）
- [x] T-06 · merge · 接 T-05，在冻结提交验证并交 `docs/reports/plan-107.md`，更新排期引用，归档和守卫清理。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-107 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-01）

用户确认两台主机、四种系统与架构组合。原计划 r1 文本 SHA-256 为 `24945895be68705a91a820100fe8095fe021e17c8c7fce1e2fc5f153e9f30d8b`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 B07-A、C03-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

### 2026-12-21/22 · stage: work · PLAN-107 r3 · T-01～T-04（Windows 主办，Aunix x86-64 安装机实跑）

**现场。** OS-106 交付的安装机 `E:/AutoOS/vms/PLAN-106/Aunix-D04.vmx`（VMware Workstation UEFI，8 GB、4 vCPU，VNC 5989），`nogui` 开机。普通账户 `d04test` 经 COSMIC greeter 登录图形会话（`wayland-1`），SSH 同账户。图形输入走 VNC 键鼠事件（本案自写 RFB 客户端：Hextile 取帧、按键/指针/拖动），应用经真实菜单（COSMIC 启动器点选、`gio launch <desktop>`）和安装入口 CLI 启动，逐进程记在 user systemd 单元里。材料目录 `D:/autostack/plan-artifacts/plan-107/auto-os/`（`tools/`、`receipts/`、`screenshots/`、`db/`）。重启前 boot id `2af959bd…`，重启后 `1d106239…`（`journalctl --list-boots`，`receipts/retake-review-boots.txt`；重启 00:28:54–00:29:06）。

**T-01 · V-01 · AC-01。** 安装代 `bcg1ijhz…`（Generation 1，用户配置），集成 OUT `skl5xfxhsa102kiw7zvjarmlapam3ji6-autonix-m35-integrated`。实机摘要与 D04 索引逐一相同：Counter ELF `40786096…`（53,836,064 B）、manifest `f7fcf899…`、release `8feb40e2…`、source `c1f155e2…`；Notes ELF `af43b87e…`（66,669,064 B）、manifest `e73f8d20…`、release `61f299f2…`、source `330c26a2…`；`ui-desktop` `6aa42b62…`、`auto-ui-tool` `d5a2dc02…`、`d04.json` `1a1e7039…`。两款 ELF 为 ELF64 x86-64 PIE（`file` 实测），包目录 `0555 root`，`/nix/store` `ro` 挂载；用户 PATH 无 `rustc/cargo/zig/auto/gcc/node/python3/sqlite3/readelf`，无 `.cargo/.rustup` 开发缓存。四份菜单 Exec 绑定 OUT 内 `ui-desktop --launch-installed <id> --render-mode <mode> --packages-root … --release-manifest …`，autostart 为 `auto-ui-tool rqhost`。负控在隔离副本 `/tmp/os107-reject-*` 上 `--verify-only`：原样副本 rc=0；release 坏摘要、manifest 坏摘要、ELF 第 18 字节改 `0xb7`、缺 release、release source 失配五例均 rc=1 并具名报错；原件摘要不变且 rc=0（`receipts/t01-v01-reject.txt`）。
- **首败 1（AV 入口）。** H2/H3 交付的 x86-64 `auto`（`19c40bf0…`，`--features core` 构建）与 12-09 的 `auto`（`91230e0f…`）执行 `auto run -r av` 均报 `ace.host/executor-unregistered`（无 ACE 执行器）。处置：在主机以钉定源 `auto-lang@664b9adc` 交叉构建 `auto` 默认特性（含 `ace-candidate`；`zig cc` 链接，主机 rustc 1.98，4 分 43 秒，`xbuild-auto.log`），得 `auto` `c493429a…`（62,559,200 B，`0.1.0+v0.6-pre-1277-legacy-retire-57-g664b9ad`）。
- **首败 2（AV 入口）。** `auto run` 需要包索引检出，空 HOME 下尝试 `git clone` SSH 索引失败。处置：交入主机索引检出（`1d34e1d`）到 `~/.auto/auto-man/index/default`。
- **开发配置。** `configuration.nix` 改导入 `profiles/dev.nix`（实机 SHA-256 `26a3f415…`）后 `sudo nixos-rebuild switch --flake /etc/nixos#autoos` 13 秒到 `79fjrjax…`：`rustc 1.95.0`、`cargo 1.95.0`、`zig 0.16.0`、`git` 在位；四菜单、autostart、`auto-ui-tool` wrapper 摘要在两种配置下相同（`01730ff6…`、`ffa20fbc…`、`bd26248d…`、`a6e973e1…`、`a16b7f24…`）。开发配置切换在 00:21:54–00:22:07（`av-dev-switch.txt`，rc=0，`auto=MISSING`）；把 `configuration.nix` 第 11 行改回 `target.nix` 后 `switch --flake` 00:28:19–00:28:38 回 `bcg1ijhz…`（新代次 Generation 3，`av-user-rollback.txt`，四工具 MISSING、五摘要不变）。本案未以 `--rollback` 回退。T-04 之后为跑 AV 再切开发配置（Generation 4），复审时机器处于该代。
- **AV 输入。** 002-counter 与 `packages/themes` 取自 `auto-ui@e5df9779`（H2 钉定版；两路径到 HEAD `9263a5d1` 无变化），tar `f6d10444…`；工具用镜像自带 checked-av `auto-ui-tool d5a2dc02…` 与 ui980 预备件；Notes 取 `auto-notes@380ee25`（`f57da615…`）+ `vendor/auto-down@c39ac7f9` + `auto-todo@6333ada0`，源 SDK `auto-lang@6fa63e219d`（crates/packages/stdlib/grammars/vendor）与 `auto-web@10db13179a`。

**T-02 · V-02 · AC-02 · Counter 四格。**
- **C02-3 A2R 独立窗。** `gio launch autonix-counter-independent.desktop`：子进程为只读包 ELF；入口参数与 OS-106 已核的同 OUT `ui-desktop --launch-installed`（ELF 摘要绑定）相同，本案未另取注入环境直据。初值 0 → 点 `+` 1 → 键盘 ↑ 2 → ↓ 1 → Home 0 → 点 `+` 1 → Reset 0 → 点 `−` −1 → 连点三次 `+` 2（序列 0,1,2,1,0,1,0,−1,2，与 UI-277 预期一致）。关窗后子进程归零，重开恢复初值 0。
- **C02-4 A2R 独立 RQ。** 本案专属宿主 `auto-ui-tool rqhost --pipe os107c02`，客户端以安装入口 CLI 加 `AUTO_RQHOST_WELLKNOWN=os107c02` 启动，宿主日志 `adopt counter -> os107c02-app-1/-2`。双实例甲乙：乙 `−` 到 −1，甲 `+` 到 1、`−` 到 0；键盘激活甲 ↑ 到 1；切焦点后乙 ↓ 到 −2，甲仍 1（不串写）。关甲（客户端日志 `exit=Closed revision=3`，23:54:43，`receipts/retake-review-exits.txt`，同代宿主继续服务），乙读回 −2，点 `+` 到 −1；重开为 c，c 初值 0、乙仍 −1。向本案宿主发 SIGTERM：两客户端约 3 毫秒内 `host lost → exit`、`exit=HostLost`，无末窗关闭记录，无残留进程与监听。新 PID 同名再开，c 仍由 0 起到 1（旧事件不重放）；c 关闭后宿主日志「末窗关闭——daemon 退出」、`os107-c02-host.service` 随之结束（23:57:26，同上收据；单元退出码未单独取）。同名缺宿主启动 rc=1（`connect os107c02: Connection refused`）。
- **C02-1 AV 独立窗。** 开发配置下 `auto run -d 002-counter -r av --av-window independent`（`auto c493429a…` + 镜像 checked-av 工具 + ui980，`AUTO_UI_ENGINE=ace`、`AUTO_UI_BACK_TOPOLOGY=merged`，`backend in-process`）：0 → 点 `+` 1 → ↑ 2 → ↓ 1 → 连点两次 3 → Home 0。改源（初值改 7、标签改 `AV-107`）重跑显示 `AV-107: 7`，同版固定 A2R 仍为 `Counter: 0`，两者可区分；关窗后 `auto`/`auto-ui-tool` 进程归零。
- **C02-2 AV 独立 RQ。** 专属宿主 `os107av`，两实例：乙 `+` 到 1，甲连点到 2，键盘 ↑ 到 3；切焦点乙 ↓ 到 0，甲仍 3。宿主 SIGTERM 后两客户端 `HostLost`、`auto-ui-tool` 与 `auto` 进程、监听全归零；重启宿主后 c 由 0 到 1，末窗关闭宿主 rc=0。

**T-03 · V-02/03 · AC-02/03 · Notes 四格。**
- **C03-3 A2R 独立窗。** 真实只读包 ELF（`af43b87e…`），数据根沿用 OS-106 已核的 `NOTES_DATA_DIR` 规则，库 `inbox.db` 在 XDG 默认目录；进程内后端，监听的 `127.0.0.1:9247` 是 UI MCP 服务而非 Notes HTTP。fcitx5 拼音：标题预编辑 `zhong'wen`（候选窗可见）提交「中文」；`qu'xiao` 预编辑按 Escape 取消，标题不变；正文「正文测试 body-107」。正文起预编辑后点搜索框：搜索框未接到组合文字。Save 后库读到修订 2。搜索「测试」命中该笔记，`zzzz` 无命中。**过期修订拒写**：双实例甲乙各持修订 2 草稿，甲先存成修订 3，乙再存得「Save failed. Retry or discard.」，草稿保留，库仍为甲的修订 3；乙 Discard 读回服务端正文后再编辑保存成修订 4。**写失败**：数据目录改 `0555` 后保存得同样提示，草稿保留，库仍修订 4；目录恢复 `755` 后原样重试三次仍失败（见首败 3），Discard 后重编辑可存。
- **C03-4 A2R 独立 RQ。** 专属宿主 `os107n`。RQ 窗初开 480×320，列表与编辑区不可见，最大化后可编辑：预编辑提交「正文」、`qu'xiao` 取消不入正文、保存到修订 8。向宿主发 SIGTERM：客户端 1 毫秒内 `HostLost`，无残留进程、监听与端口，库无遗留 journal；重启宿主后重开读回修订 8。
- **C03-1 AV 独立窗。** 开发配置下 `auto run -d auto-notes -r av --av-window independent`，受检 ACE 包会话 `topology: merged (in-process backend, zero TCP)`；合并后端在安装机上首次需全量编译（`os107-av-i.service` 内存峰值 1.7G，多次重跑）；首次编译的时长与 crate 数为现场所见，未留收据，不作证据。标题预编辑提交「中文」、Escape 取消；正文「正文测试 AV-body-107」；Save 后库修订 2，位于开发默认目录 `~/.local/share/auto-notes/data/inbox.db`，与安装态库不是同一份（符合 Notes-010 记录的数据根规则）。
- **C03-2 AV 独立 RQ。** 专属宿主 `os107av`，受检会话同上。窗内切换拼音后预编辑候选窗出现；中文搜索「测试」定位到刚保存的「中文」笔记；自 RQ 窗保存到修订 4。
- **首败 3（Notes 写失败后重试）。** 数据目录只读导致保存失败后，即使权限恢复，原样 Retry 与追加编辑再存均连续失败（`Save failed. Retry or discard.`），只有 Discard 后重编辑才能保存。正文、修订与草稿均未损坏。未在本案修改产品源。
- **观察 ⑦（复审更正）。** AV Notes 的「Saved」标签见于 AV **RQ** 窗（`avnrq-06`，正文有未保存改动仍显示 Saved）；AV 独立窗脏态正确显示 `Unsaved changes`（`avn-08`）。
- **附件。** 安装态 `services=[]`，Notes 后端编入 ELF，未暴露 HTTP 资源端点（`/api/assets/v1/upload`、`/list`、`/api/v1/status` 均 404），界面 Quick card 只有 Refresh 无上传入口。附件上传与哈希读回在安装态**未触达，保持待验**。

**T-04 · V-04 · AC-03 · 重启、菜单与缩放。** 回到用户配置后 `systemctl reboot`，普通用户登录，autostart RQHost 回到会话。启动器点选：Counter 独立窗 0 → 连点两次 2 → 键盘 ↑ 3；Counter RQ 两实例在默认宿主 `autodesk-rqhost` 上分别为 2 与 1，切焦点不串写；Notes 独立窗读回「中文」及正文，库 SHA-256 `c6369a82…` 与重启前相同（修订 8）。COSMIC 设置改缩放 150%：RQ 两窗随缩放放大，乙 `+` 到 2、甲 `+` 到 3，真实指针命中正确实例；改回 100%。缩放腿只覆盖 Counter RQ 两窗，独立窗与 Notes 在 150% 下只留观察 ②（Notes 最大化后列表与正文仍不可见），未做交互计数。启动器点选 Notes RQ 时默认宿主已随上一个 RQ 窗关闭退出，未出窗、无进程（见首败 4）；另起专属宿主后同一菜单文件可开。
- **首败 4（RQ 入口失效）。** 末窗关闭后 RQHost 按既定生命周期退出，自启动单元不再拉起；同一登录会话内后续 RQ 菜单启动均失败（CLI 可见 `connect autodesk-rqhost: Connection refused`，启动器点选无窗无进程），重新登录后才恢复。重启前后各复现一次。
- **其他观察。** ① 宿主退出（正常或 SIGTERM）后 `$XDG_RUNTIME_DIR/autoos-rq/` 下 `*.sock` 与 lock 文件保留，监听数为 0。② Notes 默认独立窗 848×520 与 RQ 初窗 480×320 下列表、编辑区、正文不可见（FeaturePack 区占满），须最大化才能编辑；150% 缩放下最大化后列表与正文仍不可见；A2R 与 AV 相同。③ 输入法组合中的文字会跟随焦点：在正文起预编辑后点搜索框，搜索框当时为空，但后续组合提交落到搜索框（A2R 独立窗「焦点测试」、AV RQ「jiaodian」），正文未收到；仅发生在同窗不同输入框之间，未观察到跨实例。④ 改缩放后关闭 COSMIC Settings 进程 SIGABRT 并转储 core。⑤ 开发配置只有 `rustc/cargo/zig/git`：合并后端首次编译依次报 `linker cc not found`、`ar not found`、`openssl-sys` 构建失败、缺 `grammars/auto-source.at`；本案以用户级 `cc`/`ar` 垫片（`zig cc`/`zig ar`，`--target=x86_64-unknown-linux-gnu` 转写）、交入 OpenSSL 头与库、补 `grammars/`、`vendor/` 源后通过，未改系统配置。⑥ 图形会话空闲后显示器被关闭（DRM `enabled=disabled`），VNC 取不到帧；以 `/dev/uinput` 虚拟键盘轻点唤醒，测试期间按间隔保持唤醒。
- **耗时与资源。** 启动器点选 Counter RQ：scope 启动到首帧约 98 毫秒，Notes RQ 约 211 毫秒。内存峰值（systemd 记录）：Counter 独立窗 114.9M、Counter RQ 客户端 22.6M/8.8M、Notes 独立窗 104.2M、autostart RQHost 112.6M。
- **复审补证（T-05）。** 独立复审指出首版记录中 boot id、`exit=Closed`、专属宿主末窗退出无收据文件；经 `journalctl` 持久日志补取为 `receipts/retake-review-{boots,exits}.txt`，上述三处已改为引用该收据。日志另显示 12-21 21:39–22:51 有一更早的启动（boot `8f5abce7…`，归属未核），T-01 取证自 23:06 的启动起。
- **材料对账。** 主机侧实际使用的输出目录只有 `D:/autostack/plan-artifacts/plan-107/auto-os/`（含交叉构建 `xbuild/` 约 2 GB target、`av/` 交付包、`db/` 库副本、`screenshots/`、`receipts/`、`tools/`）。安装机侧：`~/os107/`（工具、AV 源与 SDK、用户级 `cc/ar` 垫片、uinput 唤醒件）、`~/.auto/auto-man/index/default`、`~/.cargo/registry`（后端依赖）、`~/.local/share/auto-notes/`（AV 开发库）、`/tmp` 隔离副本已当场删除；测试 VM 仍为 `E:/AutoOS/vms/PLAN-106/`。T-06 统一处置。

### 2026-12-22 · stage: review · PLAN-107 r4 · outcome: conditional-pass → 处置后 pass · next: merge（T-06）

**T-05 · AC-04。** 未参与实施的独立上下文复审（[docs/reviews/plan-107.md](../../reviews/plan-107.md)，提交 `77d6b95`）：全文核读 27/47 份收据、33/204 张截图、12 份库转储并复算 8 份库副本 SHA-256 与修订链 2→3→4→5→6→8、重启前后 `c6369a82…`；首帧 97.3/210.8 ms、HostLost +1.95/+2.71/+0.93 ms、切换 13/19 秒、内存峰值五项与 §9 吻合；9 条 `OS107-*` 债务与证据相符。结论有条件通过：§9 首版有 4 组断言无收据文件（`exit=Closed`、专属宿主末窗退出、boot id、首次编译时长）及一处叙述与收据不符（`--rollback`），一处债务窗口写错。

**处置（`fea9ab6`）。** 前两项经安装机持久日志补证为 `retake-review-{exits,boots}.txt`：`exit=Closed revision=3`（23:54:43，`os107-c02-a`）、`os107-c02-host` 两次末窗退出（23:48:48、23:57:26；单元退出码未取，已改口径）、两枚 boot id 与重启时刻 00:28:54–00:29:06。编译时长降为无收据的现场所见；ELF 绑定与 `NOTES_DATA_DIR` 注入注明沿用 OS-106 同 OUT 入口；`auto` 源更正为 `auto-lang@664b9adc`。`--rollback` 句删除，改为收据所示切换时刻与代次；缩放腿注明只覆盖 Counter RQ 两窗；`OS107-NOTES-AV-SAVED-LABEL` 更正为 AV RQ 窗。未重跑场景，产品代码零改动。

### 2026-12-22 · stage: merge · PLAN-107 r4 · outcome: 归档撤回（AC-02 附件未验，r5 更正）

**T-06 · AC-05。** 冻结提交：债务 `db88f86`、复审 `77d6b95`、处置与报告 `fea9ab6`，`--no-ff` 合入 auto-os `main` 为 `9129c5e`。受影响验证集：仅文档，无产品源码与配置改动，无构建与测试需跑。SD-01：无规范增量、无公共行为变化，`supersedes/new_spec_components` 为空。交付报告 [docs/reports/plan-107.md](../../reports/plan-107.md)。

**范围裁定。** AC-02 的附件读回在安装态与 AV 格无可达入口，未验，不计入通过，由 `OS107-NOTES-ATTACHMENT-UNVERIFIED` 持有。首败 1、2（AV 入口缺 `auto` 执行器与索引）以交入件绕过，首败 3、4 为产品缺陷，均具名登记未修复；本案无产品源修改授权，修复归各产品负责人。

**现场处置。** 安装机 `Aunix-D04` 删除本案材料（`~/os107` 3.1G、`~/.auto`、`~/.cargo` 362M、`~/.cache/{auto-lang,zig}`、`~/.local/share/auto-notes`、`/tmp` 隔离副本、`autoos-rq` 残留 socket、根单元 `os107-keep-awake` 与唤醒件），`configuration.nix` 改回 `target.nix` 重建 8 秒到 `bcg1ijhz…`（Generation 5），四工具与 `auto` MISSING，四菜单、autostart、`auto-ui-tool` wrapper 摘要不变，安装态库 `c6369a8275b0…` 未变，无应用进程与监听，随后 `systemctl poweroff` 软关机（`receipts/restore*.txt`）。VM 留 `E:/AutoOS/vms/PLAN-106/`。

**材料对账与清理。** 主机侧输出目录仅 `D:/autostack/plan-artifacts/plan-107/`（`auto-os/` 下 `xbuild/` 2.0G target、`av/` 交付包、`db/`、`screenshots/` 约 90 张与拼接表、`receipts/` 约 55 份、`tools/`）；证据已按本节与 r3 记录折叠为摘要，原始件随目录删除。`.wt/os-107/` 组内 `auto-os`（分支 `codex/os-107`）与 detached 构建Sibling `auto-man`、`auto-lang`、`auto-web`、`auto-down` 经 `wt-guard.ps1` 检查 clean 后移除。

### 2026-12-22 · stage: work · PLAN-107 r5 · 归档撤回，回到 execution_done（T-03 附件部分未完成）

r4 的归档与排期「已归档 6/6」口径不成立，更正如下：

- **AC-02 未满足。** AC-02 明文要求 Notes「附件读回正确」。附件上传与哈希读回在安装态与 AV 格均无可达入口，未验、未执行，不能计入通过；债务登记不等于验证，也不等于范围裁定。T-03 的附件部分保持未勾，等待范围裁定或产品提供入口后补验。
- **首败 3、4 未修复。** Notes 写失败后 Retry 仍失败、RQHost 末窗退出后入口失效，是本案实跑中出现的首败，只具名登记，未修复、未重验。集中验收通过条件要求「首败需具名修复和重验」，该条同样未满足。
- **不受影响的部分。** T-01、T-02、T-04 与八格的正文/搜索/计数/隔离/断连/重启回读证据、V-01～V-04、T-05 复审及其处置、合并 `9129c5e`、现场清理均成立，不重做。
- **待裁定。** (a) 附件与首败 3、4 是否由本案继续（需 auto-notes / auto-ui 产品源修改授权与新的工作树、安装机重开），还是 (b) 明确裁定移出 OS-107 范围并交具名计划承接。裁定前本计划不归档。

### 2026-12-22 · stage: work · PLAN-107 r6 · 用户裁定「授权修改产品源」后补完 T-03 剩余项（首败 3、4 与附件）

**现场与树。** 两次开机：05:16–05:49 一次（首败 3、首败 4、安装态附件；收据 `ff3-*`、`ff4-*`、`att-00`～`att-04`、`restore-00`～`04`，05:49 关机），05:54 再开一次（boot `9d01a751…`，AV 入口复建与 AV/A2R RQ 附件；`av-*`、`att-av-00`、`attrq-*`、`restore-10`～`12`，06:34 关机）。图形经 VNC 取帧。产品改动在专树组 `D:/autostack/.wt/os-107/`（`auto-os` 分支 `codex/os-107`，基 `main@5503433`；`auto-notes@380ee25` 零改动；detached 构建 sibling `auto-ui@9263a5d1f`、`auto-lang@aaafd66a`、`auto-web@41f490c`、`auto-down@48cd962`、`auto-todo@6333ada0`，本轮新增 `auto-man@f990b4c`）。材料目录按平铺规约改为 `D:/autostack/plan-artifacts/plan-107/`（`tools/`、`src/`、`receipts/` 50 份、`screenshots/` 49 张、`logs/`、`xbuild/` 交叉构建 target 14 GB 可删缓存）。安装机侧 `~/os107/`。

**首败 3（Notes 写失败后重试）——判定为测试误点，撤回缺陷登记。** 失败横幅出现后 Save 按钮从 (1032,180) 左移到 (970,180)，r3 的「Retry 三次仍失败」点在横幅文字上：该时段后端日志零写入、库未变（`ff3-05/06`）。数据目录改 `0555` 保存得「Save failed. Retry or discard.」且草稿保留、库不变；恢复 `755` 后点真正的 Save 按钮即「Saved」，库 05:27:13 写入（变体 1）；再现失败→恢复→追加正文「w」→Save，05:27:40 写入，库 SHA-256 `783561ae…`（变体 1 `ff3-11`、`ff3-12`；变体 2 `ff3-13`、`ff3-14`）。只读期间后端日志为 `storage_error op=next_req_seq phase=begin err=second_writer` ×2 与 `op=write phase=schema err=second_writer`。产品源未改。

**首败 4（RQHost 末窗退出后 RQ 入口失效）——修复并重验。** 修复前复现：默认宿主已退出时同一菜单 Exec 报 `connect autodesk-rqhost: Connection refused`（`ff4-01`）。修复 `43486da`（`host/desktop/src/linux_pkg.rs`，纯增 203 行）：启动器在 `verify_only` 之后、派发前对 `render_mode = rq` 调 `ensure_session_rqhost`——wellknown 管道在位则直接放行，否则经 `AUTO_OS_RQHOST_LAUNCHER` → 当前可执行文件同级 `auto-ui-tool` → `rqhost::resolve_auto_cli()` 解析启动器，以独立进程组拉起 `auto-ui-tool rqhost`，退避 50 ms 起倍增（上限 400 ms）等管道就绪，预算 5000 ms；解析不到启动器或超时只记日志并放行，不拦截启动。首个原生构建（05:40）解析不到 `auto-ui-tool` 时仍硬失败退出 rc=1（`ff4-21`，中间迭代，与最终行为相反），05:41 改为放行并重建（4.9 秒，`vm-build-23`）后以 `~/os107/out/bin` 布局重验：宿主缺席 → 日志 `spawned … listening after 60/50 ms`，Counter RQ、Notes RQ 开窗（A、B，B 在真实末窗关闭 `exit=HostLost` 后）；宿主在位不拉起（单元 C）；`--verify-only` 不拉起（`ff4-20`、`ff4-22`～`ff4-27`）。主机单测 `rqhost_ensure_tests` 4 项、`cargo test -p os-desktop --bin ui-desktop linux_pkg` 8 项通过；同测试二进制 45 过 1 败（复审首轮冷并行曾 44 过 2 败，`p054_private_owner_exit_without_drop_does_not_cascade` 偶发，复跑即 45/1），败项 `entry_migration::tests::v04_registry_discovery_excludes_kanban_even_with_sibling_repo` 在未改动的 `5503433` 上同样失败（环境相关，非本案引入）。复审 R6-5 后补 `9dc342e`：两个拉起辅助函数在非 Linux 宿主加 `cfg_attr(allow(dead_code))`，Windows 构建不再新增 2 条 `never used` 警告，`linux_pkg` 过滤仍 8 项通过。**边界**：安装 OUT 未重建，重验用的是与菜单相同的 CLI 入口加原生开发构建，不是启动器点选；镜像重建后的点选验证由 `OS107-RQHOST-NOT-RESTARTED` 收窄持有。

**附件（AC-02，四格各一例）。** 四格界面均无上传入口（Quick card 只有 Refresh），上传统一经同一源码的独立 Notes HTTP 后端针对该格的数据根执行，再在该格窗口读回：
- *A2R 独立窗*（安装态数据根 `~/.local/share/autoos/notes`，端口 17819）：`附件-OS107.txt` 54 B 上传 201；`list` 得 `a-1`，`raw` 200，SHA-256 `8e7c1dab…` 上传前后与服务重启后三处相同；笔记修订 11 不变；服务停止后监听 0、进程 0；同 operation_id 同内容重放不产生重复行；同 operation_id 不同内容得 409 `request_conflict`（`att-00`～`att-04`）。最大化窗口 Quick card 列出「附件-OS107.txt /api/assets/v1/a-1/download」，Recent「中文」（`att-03`）。
- *A2R RQ*（默认宿主 `autodesk-rqhost`）：Quick card 列出同一附件与 Recent「中文」（`attrq-03`）。由 `systemd-run` 单元经 `gio launch` 启动未出窗且无日志，改为直接执行菜单 Exec 的同一命令行后开窗。
- *AV 入口复建*：r3 首败 1、2 的根因是交付的 `auto` 无 ACE 执行器。本轮在主机交叉构建当前源：`auto`（`auto-man@f990b4c`，默认特性含 `ace-candidate`，168,719,304 B，`6507c112…`）与 `auto-ui-tool`（`auto-ui@9263a5d1f`，`56c814ba…`），主机 `rustc --version` 1.98、zig 0.15.1 链接（构建工具链版本为主机现场所见，收据未留存），OpenSSL 取 `plan-153` sysroot（只读使用），日志 `xbuild-14`。绕过项三处：`auto-man/crates/auto/build.rs` 按宿主而非目标 cfg 输出 MSVC 专用 `/STACK`；`auto-ui-tool` 内嵌构建机绝对路径（`auto-web` 的 `CARGO_MANIFEST_DIR`），须设 `AUTO_WEB_ROOT`、`AUTO_LANG_ROOT`；索引检出除 `index.at` 外还需 `devices.at`。开发配置下 `auto run -d <auto-notes> -r av --av-window independent` 进入受检会话 `topology: merged (in-process backend, zero TCP)`，合并后端 `cargo` 报 `Finished … in 2m 12s`（journal 06:11:31；自下载起到 `topology:` 行 06:11:53 约 2 分 28 秒，`av-03`、`av-04`）。
- *AV 独立窗*（开发默认数据根 `~/.local/share/auto-notes/data`，与安装态库不同）：新建笔记并关窗后，独立后端上传 `附件-OS107-AV.txt` 54 B 得 201，`raw` 200，`8e7c1dab…` 重启前后相同，修订 1 不变，HASH_EQUAL（`att-av-00`）；重开 AV 独立窗，Quick card 列出「附件-OS107-AV.txt /api/assets/v1/a-1/download」（`avn-07`）。
- *AV RQ*（专属宿主 `os107av`）：Quick card 列出同一附件（`avnrq-01`）。

**观察。** ⑧ AV 合并拓扑为零 TCP，附件上传没有进程内入口，只能停会话后经独立后端写入；⑨ AV 两格在默认窗口尺寸下 Quick card 不显示附件行，最大化后才显示；AV 的 Recent 对无标题笔记为空；⑩ 同 operation_id 不同内容被拒后，`assets/objects` 留下一个 18 B 孤儿对象（`63b17ae0…`）与暂存文件；⑪ 显示器休眠后 VNC 无帧且会话会自动锁屏，用 `/dev/uinput` 虚拟键盘（`tools/wake.c`）唤醒后输入口令解锁。

**误删记录。** 首张截图路径误写为 `/d/autostack/...`，被 Python 解析成 `D:\d\autostack\plan-artifacts\plan-107\`；清理 `D:\d` 时连带删除了先于本案存在的 `D:\d\autostack\plan-artifacts\plan-019\ag-examples`（非本案产物，不可恢复；规范位置的 `D:\autostack\plan-artifacts\plan-019\auto-forge` 完好）。已向用户披露。

**安装机恢复（`restore-10`～`restore-12`）。** 用户配置 `bcg1ijhz…`，`rustc/cargo/zig/auto/cc` MISSING，四菜单、autostart、`auto-ui-tool` 摘要不变（`01730ff6…`、`ffa20fbc…`、`bd26248d…`、`a6e973e1…`、`a16b7f24…`）。安装态库现为 `69984a6f…`（修订 11，正文 `正文测试 body-107 正文END-RQA-WRITE B-RETRY A-OK2 B-OKzhongwenRQ-107zrqw`，含 `assets/`、`assets-staging/`）；r3 的基线 `c6369a82…`/修订 8 无法恢复。删除 `~/os107`（4.0G）、`~/.cargo` 362M、`~/.cache/zig` 142M、`~/.auto`、`~/.local/share/auto-notes`、用户级 `cc/ar` 垫片；`/tmp/os107-dev.nix` 随重启清除，`~/.ssh` 空目录，`/tmp/t.c`、`t.o`、`tmp*` 归属未核未动。06:34 `systemctl poweroff`。

**材料对账。** 主机侧实际输出目录仅 `D:/autostack/plan-artifacts/plan-107/`；误建的 `D:\d\autostack\` 已删（见误删记录）；`plan-153/sysroot-openssl` 与 `wsl-glibc235-bins` 只读使用未改。VM 仍留 `E:/AutoOS/vms/PLAN-106/`。

### 2026-12-22 · stage: review · PLAN-107 r6 · outcome: 有条件通过 → 处置后 pass · next: merge（T-06）

**T-05 · AC-04 重审。** 未参与实施的独立上下文复审（[docs/reviews/plan-107.md](../../reviews/plan-107.md) r6 节）：全文开读 30 份收据、8 张截图、交叉构建与原生构建日志与工具源码，逐行读 `43486da` 的 diff，现场重算两枚交叉构建产物的 SHA-256 与字节数，在专树实跑 `cargo test -p os-desktop --bin ui-desktop`（8/0 与 45/1），14 条 `OS107-*` 债务状态逐条核对。结论有条件通过，必须处置项四条、建议两条。

**处置。** R6-1：§9 披露 05:40 首个原生构建为硬失败的中间迭代，`--verify-only` 负控改引 `ff4-20`。R6-3：变体 2 收据改引 `ff3-13`、`ff3-14`。R6-4/R6-6：现场段拆为两次开机，「rustc 1.98」注明为主机现场所见，编译时长改用 journal 原行。R6-2：启动器新增的公共行为写入 `docs/specs/release/linux-app-launch.md` §2，SD-01 与 frontmatter 同步。R6-5：`9dc342e` 为两个辅助函数加非 Linux 宿主的 `allow(dead_code)`，Windows 构建不再新增警告，`linux_pkg` 过滤 8 项通过。债务台账 RQHost 条目的 `rc=0` 口径回改。未重跑场景。

### 2026-12-22 · stage: merge · PLAN-107 r6 · outcome: 归档

**T-06 · AC-05。** 冻结提交 `9dc342e`（`43486da` 修复 + 非 Linux 宿主 `dead_code` 处置），`--no-ff` 合入 auto-os `main` 为 `208ffeb`；auto-notes 无产品改动，`codex/os-107` 分支零提交删除。受影响验证集：`host/desktop/src/linux_pkg.rs` 一个文件，冻结提交上 `cargo test -p os-desktop --bin ui-desktop` 45 过 1 败（败项为既有 `entry_migration` 用例，债务在案），`linux_pkg` 过滤 8 项通过；安装机原生构建与重验见 r6 记录。SD-01：规范增量已写入 `docs/specs/release/linux-app-launch.md` §2，`supersedes_spec_components` 记该文件，无新规范组件，`touched_goals` 为空。交付报告 [docs/reports/plan-107.md](../../reports/plan-107.md)，独立复审 [docs/reviews/plan-107.md](../../reviews/plan-107.md)。

**清理。** `.wt/os-107/` 组内八个工作树（`auto-os`、`auto-notes`、`auto-ui`、`auto-lang`、`auto-web`、`auto-down`、`auto-todo`、`auto-man`）逐一 `wt-guard.ps1` 输出 clean 后移除，组目录删除；证据已折叠为本节及 r6 记录的摘要，`D:/autostack/plan-artifacts/plan-107/`（含 14 GB 交叉构建 target）整体删除；`.retention/policy.json` 无本案 scope 与持有项，无需刷新。auto-lang 排期 `v06-m3-m35-execution.md` 与 `v06-m3-delivery-roadmap.md` 指向归档路径。未推送远端。

## 10. 待澄清事项

若安装 ID 与示例目录名不同，由 OS 负责人按实际清单确定，不能临时修改包名凑齐四格。
