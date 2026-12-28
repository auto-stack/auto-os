# PLAN-151 · StarryOS 普通用户桌面阶段实测

[计划](../plans/archive/151-starryos-desktop-usability.md) · [复跑步骤](../../experiments/starryos/usability/README.md) · [宿主来源和用例](../../experiments/starryos/usability/README-desktop.md) · [未决事项](../plans/DEBTS.md#starryos-usability-151)

**2026-12-28，[独立复审](../reviews/plan-151.md)通过，已合入两仓并归档，9/9。** StarryOS x86_64 的首个独立装配目标已通过本地验收。r01 复现了图标遮挡，最终 r02 两份包逐字节一致，从新盘进入普通用户桌面，同盘再启动后读回笔记、终端文件和设置，顶部 Dock 不再遮挡默认图标。设置页高亮与即时移动仍有偏差。见 [r02 实测](#r02-修复后的验收)及[逐项判定](#实施结论)。前五轮仅为实验对照。

下面的原实验、r01 和 r02 各自保留完整边界。发行锁以 r02 为准。

## T-09 合入记录

2026-12-28，用户授权同步、合入、归档和推送。远端 ACS-04 已占用 PLAN-147（其报告、终审和归档均保留原文）。主检出同步 `d01c04f` 时保留远端计数器，按 `scripts/new-plan.sh` 暂取 150（`11f5509`）。等候期间远端 ACS RC2 归档该号。同步 `30cdc82`、保留 ACS 两份原件和更新的组合 pin 后，用同一脚本领取 151 并推送登记 `2511cf6`。K-03B 的 r2、验收范围和实验数据不变，合入标识以 PLAN-151 为准。

| 仓库 | 终审原件 → 变基结果 | main 交付提交 |
|---|---|---|
| auto-os | `4d6d85b` → `966747a`，独立终审 `be0a16f` → `9fc5b5e`，台账 `af2e3d2` → `b2394b0` | `61e5ce3bdec64994ec04e65812f0ab1fe0a993a4` |
| auto-os-distro | `771925c` → `7c728c8`，`37dc93d` → `0cd73e2`，上游 `dba2406` | `99b075d4aa540b60b8dc219141125db6d74b2afe` |

两侧先变基再快进。AutoOS 的 13 笔中 10 笔补丁相同，另 3 笔涉及报告、终审路径和文档上下文。发行仓 2 笔补丁相同。改号前后 18 + 3 份脚本、测试、Rust 与候选锁逐字节一致，变基后两份正文与原件一致，随后仅调整文档编号、路径与交付状态。冻结 D06 索引和 Linux 安装契约不变，交付完整保留 `30cdc82` 的应用 gitlink 和 ACS 归档。两份原始实施增量 Git bundle 及 range-diff 保存在 Windows 实验目录的 `terminal-review-147/`，分别依赖 `943a557` 和 `936e5b7`。

SD-01 以发行仓 [README](../../../auto-os-distro/README.md#starryos-x86_64-独立目标)（blob `67846d8`）、[部署约定](../../../auto-os-distro/docs/plans/OS-151.md)（`e054f84`）、[安装入口](../../../auto-os-distro/scripts/starryos-session.py)（`4fa72d0`）及[外部锁](../../../auto-os-distro/software/starryos-session-x86_64.json)（`72761d7`）为准。交付物限于 StarryOS x86_64 QEMU/KVM 离线候选。未签名或发布系统镜像，未验收自有合成器直驱、zCore 桌面或正式登录。

### 合入检查与复用证据

Windows 主检出体检 `pwsh -NoProfile -File scripts/check-app-submodules.ps1` 先后耗时 3.501800、7.978338 和 4.102876 秒。最后两次已对齐上游的 auto-acs-studio `ec99361` 和 auto-scape `a81ee7d`。26 个 gitlink 和 31 个 manifest 仓库条目正常，无豁免。原有 105 份未跟踪文件逐件核对摘要，保留 auto-scape 的 .am/state.at。

16:35:05.646～18:11:26.244（UTC+8），合入阶段观察整机占用 5780.598 秒，包含等待、同步和解决冲突的时间。没有执行租约，按 Windows CIM 的进程、启动时间、父链、命令行及 WSL 进程核对。期间先后有其他仓 prepare-gen1（1324）、auto-jade（31356）、图形测试（18900）、前端一致性测试（18216）以及 auto-musk 测试（29136、13976）等。未出现整机空闲窗口。没有并行启动构建或统一验收。根据 auto-plan-merge 对未变代码、配置和输入的复用规则，本轮采用整机空闲时已完成的[独立终审](../reviews/plan-151.md)完整记录。

| 本轮核对项目 | 结果 | 外层秒 |
|---|---|---:|
| 原件与 Git 映射 | 两份增量 bundle 验证通过，保留两次改号记录 | 0.955237 |
| 两次变基及未跟踪文件核账 | 原件匹配，21 个非文档路径无变化 | 1.431774、12.809115 |
| 链接与锚点 | 两次调整均修复旧台账锚点后复核，135/32、136/32 | 0.090148、0.170416 |
| 测试源、测试程序、r02 ELF、终审日志、安装清单及候选锁 | SHA-256、两份日志和部署收据一致 | 0.708 |
| 冻结菜单与原 D06 | D06 stage 的 d06.json 与原件一致，12 份派生菜单按已验 manifest 逐一核对。直接找原包的两个路径未命中（0.200、0.060），派生菜单由会话生成 | 0.130 |
| 终审日志 | 匹配 68 个用例名和计时，SHA-256 为 `4c197aa3e236359e1fd893be4d320df698f57552c9e8bb98059a55290da72b06` | 0.012099 |
| 最终基线 | 首次使用旧号查找计划失败。改用 151 重核批准稿 §1～8、10、工作区、提交、测试依赖和原件，符合终审 | 2.064533 |
| 两仓快进与落地核对 | 交付提交、SD-01 四个路径、136 条链接与 32 个锚点通过 | 0.998998、0.720634 |

以上为本轮文档、来源和部署收据核账。未单列的阶段包含在各自计时中，无新增用例。复用终审的 Python 58/58（8 组 7.110054 秒）和 Rust 10/10（外层 0.300 秒），联合实测 7.412952271 秒，无跳过或排除，最慢单例 stuck 1.234199 秒。复用重启审计 0.388 秒、实包检查 12.399 秒和制盘 23.360 秒，以及工作阶段 r8、r9 两轮来宾和 46 帧原件。合入阶段未重新运行这些用例、构建或启动 QEMU。详见终审的逐例计时和下文的实测记录。

## 原实验环境与可复现输入

x86_64 QEMU/KVM q35，2 vCPU，3 GiB 内存，VirtIO GPU 1440×900，Weston DRM/pixman，无外网卡。沿用 [K-01](plan-125.md) 的 EFI 与固件、[前序底盘](plan-144.md)及[冻结 D06 r05](plan-109-freeze.json)。在独立目录复制底盘，嵌入 OpenRC 脚本、用户会话、六个 pac 和前端入口、主题、位图及适配程序，基盘只读，写层为 QCOW2。每轮重建 ESP、变量存储和 QEMU 进程。来宾内不发送启动桌面的串口命令。

原登记号为 145，终审时为 PLAN-147，交付时改为 PLAN-151。以下提交按实测时版本列出，原始提交可从本机 `before-acs.bundle` 核查。实施基面 `d3f273f`。制盘与 QMP `825fcf3`，启动与回收 `b73703e`、`266c391`，桌面入口 `119eab8`，会话菜单与布局 `2edb47c`，复盘检查 `0cdb13e`。原始目录和旧应用的源仓未改。实验使用编译好的开发入口，保留 root 管理的 Weston 和隔离的诊断控制台。桌面、Shell、配置服务、RQHost、应用及 PTY 用户为 auto，UID/GID 1000。

## 原实验运行结果

时间为 QEMU 启动至进程返回，含手动观察、输入、诊断和关机。不能作为启动延迟。制盘另计，d1、d2、d3 分别为 32.703、30.045、36.388 秒。

| 磁盘和轮次 | 全程秒数 | 帧 | 观察 |
|---|---:|---:|---|
| d1 r1 | 127.794 | 2 | 对照。旧入口自动进入普通用户桌面，11 个默认图标。拒绝重复启动。空闲 RQHost 收到 TERM 返回 143，监督脚本判失败，保留 rc=1 |
| d2 r2 | 293.576 | 35 | 六个真实入口，Launcher 开 Notes、Explorer，桌面开 AutoTerm。关闭末窗后 RQHost 退出 0。应用标题继承“启动器”，Counter 文字被挡 |
| d2 r3 | 83.067 | 4 | 同盘新进程，先读文件再打开应用。标题 starry145 和正文 persistk03b 读回。设置服务为 top，终端文件为 pty145 |
| d3 r4 | 332.743 | 49 | 修复后全链。六个应用均启动，Launcher 派生的三个子应用标题正确。拒绝重入，逐窗退出，桌面、RQHost、Weston 均为 0 |
| d3 r5 | 91.679 | 9 | 同盘新进程，先核验三份私有文件再打开 Notes 和设置。未开 RQ 窗。受控回收空闲宿主，记录 K03B_RQ_IDLE_STOP，最终 rc=0 |

### 应用、窗口及退出

- r4 的 Weston 196 启动后，用户会话 203 管理配置服务 210、RQHost 216 和桌面 220。桌面派生 Shell 231。HOME、运行目录权限 0700，Wayland socket 0600。重复调用 /test_runner.sh 返回 1，原会话继续可用。
- 六个快捷方式来自协议允许的应用集合，注册表显示 6 条，其中 3 条自身声明桌面可见。Shell 显式给六个安装项生成快捷方式。注册表默认标记与桌面投影数量分开核验。Counter 使用计算器图标。保留原始菜单，另给 Launcher 六个只读副本，唯一变化是 Exec 首词指向适配程序。该程序匹配完整参数、去掉继承的标题与桌面存储变量，再原地执行 D06 安装校验器。
- 桌面点击 Launcher 267 → 269。RQHost 记录 adopt、首帧、850×550、最大化 1440×833、还原、拖动调整至 950×680。最小化后使用 Weston 的 Super+Tab 切回。关闭末窗后服务端正常退出，客户端仍记录 HostLost。此项不证明异常掉线和正常关闭可区分。
- Launcher 269 派生 Notes 286 → 288、Explorer 380 → 381、AutoTerm 418 → 420。入口记录的 exec_pid 和原校验器 launcher_pid 逐对一致。实际标题为“备忘录”“文件管理器”“终端”。Notes 最大化保存，恢复后用标题栏移动、Super+右键缩放、最小化和切换恢复。关闭 Notes 后 Explorer 仍能刷新主目录并筛出终端写入的 proof.txt（10 字节）。窗口管理由 Weston 提供。
- AutoTerm 读出 uid=1000 和 /dev/pts/0。用户通过 PTY 发出设置请求。关闭 RQ 窗后，又从桌面打开 Counter 567 → 568 和系统设置 600 → 601。实际点击设置页底部、顶部，GET 及配置文件分别出现 bottom、top。重新打开设置的初始高亮为底部，任务栏仍在下方。该偏差未关闭。
- 活跃 RQ 会话以末窗关闭和回收码 0 为准。仅当未接入任何客户端且收尾日志完整等于单行 serving 时接受受控 TERM、143，并记录 idle。配置服务由监督进程终止并 wait，预期 143。r4、r5 的客户端退出后均检查了进程表，无本会话业务进程残留。

### 重启证据

r4 关机前同步。r5 在打开应用前读回同一份数据，未重放输入。打开 Notes 后再次核对，截图 readnote.png 显示 starry145b、secondboot 和 Saved。三份文件均为 UID/GID 1000 且权限 0600。

| 文件 | 重启前后相同的 SHA-256 |
|---|---|
| ~/.local/share/autoos/notes/inbox.db | `626747d2af053b6e48c549005af44aef653ed3b64c8d503f18fd7c6f9c1c43cf` |
| ~/.config/autoos/apps/desktop/config.at | `58ff5c5679d2cdabf252af95c50136320ed98b35835754d7f81d50568b4b6eaa` |
| ~/proof.txt | `e9828408e53246147001fca509cbdd640eacb379a15204cbf2817eb8ee802e95` |

## 原实验验证与限制

- 定向检查通过 27 项，制盘反例 4、BusyBox 监督脚本 6、QMP 9、Rust 宿主 8。外层分别 0.239、3.445、0.559、0.035 秒。另用四组反例检查换盘、变更数据、不明 143 和关会话失败，均被拒绝，外层 0.155 秒。两组重启证据复核 0.061、0.555 秒。未执行正式发行版本的统一验收。
- 原始证据保留在 Ubuntu-22.04 的 `~/os145`。Windows `D:/autostack/plan-artifacts/plan-145/r1` 至 `r5` 保留 99 帧和原始记录共 159 件。五份 SHA256SUMS 均复核通过。初次截屏可能早于首帧。r4 的合并点击未等到页面完成，首个 saved.png 实际仍为空，后续分开操作，以 persist.png 和二次冷启动为准。r5 的 readback.png 只有桌面，以 readnote.png 为准。
- T-06 预检。原 D06 检查器通过，索引为 `bbbede5c0438f08bf8a4363a260bd2b4491126478793b3fcd70ff8792776db50`，6 应用、35 件。现有校验器逐项限定文件集合与主程序哈希。对照 d3 的新宿主和六份会话菜单，原索引均不含。原件验证与实验覆盖层的独立校验无法证明正式交付。后续由发行装配纳入入口、资源、服务和依赖，在新候选的统一清单下重做两次冷启动。保持 D06 原始基线供回归。

## OS-151 r01 从零装配

[发行入口及命令](../../../auto-os-distro/docs/plans/OS-151.md) · [锁定清单](../../../auto-os-distro/software/starryos-session-x86_64.json) · [来源](../../scripts/starryos_sources.py) · [制盘](../../scripts/starryos_disk.py)

本轮在 `plan-147-dev` 执行。auto-os 基面 `943a557`，宿主 `51774c4`，收集、安装和会话 `ace957a`。auto-os-distro 基面 `936e5b7`，目标 `771925c`。两仓的装配代码都来自独立实施树。跨仓指针及说明与主计划同步，未更新 D06 原包、gitlink、AutoUI 或 auto-os-config。Ubuntu-22.04 的 `~/os145` 保留所有原始文件。Windows 证据根为 `D:/autostack/plan-artifacts/plan-145`，`r01/` 保留两次构建和测试日志、候选收据、清单及摘要。

| 对象 | SHA-256 |
|---|---|
| K-01 原始 Alpine | `fa10d5b080ab2ace86d63ecae5d1d42f09fae90ed0e3951f0282bb345a08d50e` |
| r01 桌面开发 ELF | `7c0876c8b8736d0d7e0878c8d93446e8d9085dedfb0e04b0a47786cabb39601e` |
| 原 D06 工具兼 RQHost | `d5a2dc0250438a44920fc59509088862b09661e4a9eebdf9684fba32d5036853` |
| A、B 的 manifest.json | `923dd1cdc787759f3e614e1335fb76c35802184e5118e3984c5452dfe205b953` |
| A、B 的 starryos-x86_64-r01.tar | `498b331b8b4e4bee090a0cc9724471fef609fc3d078274a24746ae47969c2691` |
| final1/base.img | `fc59fb5bba5fbadeff9dac97e2998c0f1c7504d9e434fe6fba34f5907bd38a1b` |
| final1/overlay.sha256 | `603922ef930044d961f46a49a51114032b08851da3a5ad9759fa1036bb1100e4` |

两次分别收集原始 K-01、D06 r05、注册表及相同的宿主 ELF，临时目录互不复用。A 在 `candidate-a`，核对清单、外部来源、归档头和宿主后，单独登记发行锁。B 在 `candidate-b`，由锁校验输出。两个归档均为 4,418,846,720 字节，逐字节相同。563 项中 19 项 0555、544 项 0444。559 个来宾文件和 4 个底盘与引导文件之外仅有清单本身。六份派生菜单位于独立会话目录。原 35 件和 12 份菜单的清单摘要 `9532a77362ef682a2ac75483263b358b9ec997ba534181d6ce96f20471d3cfc5` 未变。此处验证固定 ELF 条件下的可重复打包。没有验证编译器跨目录可复现、文件系统元数据可复现或签名发布。

| 实际命令或步骤 | 外层秒数 | 判据 |
|---|---:|---|
| propose | 23.741 | 从冻结输入得到待核对的建议收据与 A 包 |
| 独立核对 A 的归档头与清单 | 0.032 | 逐项确认类型、尺寸、模式和名字 |
| pack | 24.353 | B 包哈希、长度、清单和宿主匹配外部锁 |
| cmp A B | 2.961 | 包字节相同，另核清单也相同 |
| check B | 7.230 | 逐件核对全部 563 项 |
| install B | 37.983 | 只用归档、部署代码、锁定值和主机工具，在新目录装入 559 项并逐件回读尺寸、模式与摘要，建立空写层 |

上述命令是产物制备与实盘部署，含各自工作目录清理。安全拒绝路径的自动化用例独立计时。两次开机均使用 `boot.sh K01 ~/os145/final1 NEW_RUN --bundle`，内核和固件取自盘目录，pflash 仅写入私有 0600 副本。检测到包时不回退到外置内核。没有装入旧盘、旧 Shell、额外 HTTP 工具或启动脚本。OpenRC 校验 51 项会话覆盖内容，另在运行目录校验原 47 项，再以 UID/GID 1000 启动桌面、配置服务和 RQHost。Weston 与诊断控制台仍属 root。

### r6 首次启动与写入

从 QEMU 开始计时，监测到 `K03B_SESSION` 用时 28.592 秒（轮询间隔约 0.2 秒），33.491 秒截到完整桌面。首次截图时间是可见桌面的上界。39 个动作回执对应 39 张实际屏幕，含人工检查在内 QEMU 共运行 204.118 秒。54 件证据复制后全量复核 0.322 秒。自启无需控制台输入。再次执行入口得到 `K03B_REFUSED_ALREADY_STARTED` 和 1。HOME、XDG 运行目录为 1000:1000、0700，套接字为 0600。

- 初始 Dock 位于底部，六个图标可辨。桌面 223 派生 Shell 228，启动 Launcher 250→253，经 RQHost 215 记录 adopt 和首帧。Launcher 再经已安装入口派生 Notes 269→270、Explorer 331→332 和 AutoTerm 367→369。独立窗标题分别对应备忘录、文件管理器、终端。默认窗未超出 1440×900。
- Notes 经最大化、新建、编辑、保存和还原写入 `starry147` 与 `releasek03`。Explorer 首次查找 proof 为空。AutoTerm 中 `id; tty; echo check147 > proof.txt` 显示 UID 1000 与 /dev/pts/0。退出终端后 Notes 可继续筛选、移动、调整大小、最小化与切回。`noteback.png` 可见已保存的原文。`proof.png` 显示同一目录下 9 字节的 proof.txt。
- Launcher RQ 窗最大化后内容区 1440×833，还原至 850×550，再移动和缩放至 950×680。最小化、切回、关闭见 rqmin、rqback、rqlast。末窗关闭后 RQHost 与 Launcher 均从进程表消失，服务端记录末窗退出，客户端仍显示 HostLost。随后从图标启动独立 Counter 462→464，点击加号显示 1。
- 设置 492→494 中点击顶部、底部、顶部，三次均由 API 与 config.at 回读同值。当前会话的 Dock 未即时移动。仅用设置页写值。关闭应用和桌面后 desktop、RQHost、config、Weston 分别为 0、0、143、0。配置服务 143 来自监督进程的受控 TERM。未见剩余业务进程，`K03B_CLOSED rc=0` 后同步关机，QEMU 返回 0。

### r7 关机后的复核与 r01 的失败

14:06:22 准备开第二轮时观察到其他仓已开启新一轮比较，随后的 PLAN-157、age-2d-window 和浏览器验收持续占用。14:15:57 等待空闲并再次核验后启动，间隔约 575 秒。QEMU 自身实测 466.633 秒（含人工查看和故障分析），17.564 秒出现会话收据，22.179 秒首次截屏。8 张截图，23 件证据复核 0.152 秒。未打开 RQ 窗，受控 TERM 后 wait 143 和 K03B_RQ_IDLE_STOP 均出现。桌面及 Weston 各返回 0，config 返回 143，监督会话与 QEMU 均为 0。

`verify_restart.py r6 r7 --candidate-lock ...` 通过，核验体 0.043953 秒，外层 0.131 秒。新进程沿用同一写层，先诊断再以双击打开 Notes。未在第二轮输入旧数据，`readnote.png` 显示标题和正文。设置页打开前后 API 均为 top。三个文件均由 1000:1000 持有，模式 0600，SHA-256 如下。

| 文件 | r6 与 r7 相同 |
|---|---|
| inbox.db | `7aa313cdb91e9dcce23085528683d4097ea655d47c5cb96ef44c50aeb9475bf9` |
| config.at | `58ff5c5679d2cdabf252af95c50136320ed98b35835754d7f81d50568b4b6eaa` |
| proof.txt | `52ccb0061db2fc8f4780ec2f81ad76e7b90dc59dc428c38f850632a8174283c0` |

**r01 未通过完整画面检查。** `reboot.png` 与 `layout.png` 中 Dock 位于顶部，但遮住 Launcher 和设置各一部分。`k03b-desktop.json` 记录了下移一行的六个位置，桌面日志显示 33 个格。冻结 native projector 中空列高度折叠，每行只贡献 8 像素间距。宿主单测只断言 Dock 出现在预期边缘和存储布局，没有断言图标与任务栏的实际交叠。r02 增加渲染对照并重做装配。另有独立问题，`dock.png` 的设置页仍高亮底部。原始输入和两轮产物留存。

## 两个候选的自动化验证

Windows 于 13:30:08 首次看到并发构建，包含 auto-ui-runtime nextest、window2d 和 auto-musk 156。随后又观测到 2D、GPU 与离线比较任务。按用户要求等整机空闲，开发工作与等待有重叠。Windows 进程、父进程、命令行和 WSL 分别检查。13:59:48 查为空闲，14:00:08 启动前复查通过。首次检查到准入约 30 分钟，单独记账。制包 B 前遇到 PID 14436，14:01:26 再次通过。14:02:41 无竞争任务，启动 r6。其间其他仓重新开工。未终止外部任务。

r01 使用 Python 3.10，WSL Ubuntu-22.04，`python3 -B` 串行，测试临时目录 `~/os145/check`。八组外层连续实测 5.628728 秒，共 58 项通过，无跳过或过滤。会话脚本以 BusyBox 和替身验证监督逻辑。时间均为秒，测试内含各自准备、子进程和清理，未单独测量的阶段用 — 标记。制包、安装和人工 QEMU 会话分别计时。

| 脚本或目标 | 结果 | 准备或构建 | 枚举 | 执行 | 清理 | 外层 |
|---|---:|---:|---:|---:|---:|---:|
| session/test_prepare.py D06_PACK | 10/10 | — | — | 0.026 | — | 0.378 |
| usability/test_image.py | 4/4 | — | — | 0.006 | — | 0.327 |
| usability/test_guest.py | 6/6 | — | — | 3.095075 | — | 3.300 |
| usability/test_input.py | 9/9 | — | — | 0.190 | — | 0.683 |
| usability/test_candidate.py | 6/6 | — | — | 0.005 | — | 0.204 |
| scripts/test_starryos_sources.py | 8/8 | — | — | 0.003 | — | 0.317 |
| scripts/test_starryos_disk.py | 6/6 | — | — | 0.007 | — | 0.235 |
| 发行仓 scripts/test-starryos-session.py | 9/9 | — | — | 0.014 | — | 0.168 |
| Rust 宿主单测，离线 dev | 9/9 | 2.251291 | 0.002623 | 0.090958 | — | 0.093610，不含制备 |

Rust 复用本轮开发阶段的同一源码及测试程序，r01 候选使用该次 8.215747 秒增量构建得到的开发 ELF。[九项明细](../../experiments/starryos/usability/README-desktop.md)包含首帧 Dock 命中区和图标避让。rustfmt 检查 0.240 秒。另有定向开发运行，来源 8 项 0.119 秒，制盘 6 项 0.192 秒，发行归档 9 项 0.159 秒。下表取正式串行运行，新增 Python 用例均通过 10.000 秒门限。旧用例中最长的会话超时回收反例 `stuck` 为 1.219950 秒。

r02 使用相同 WSL 串行命令。宿主修复后两次定向测试各 10/10 通过，合计耗时分别为 0.239224 和 0.081370 秒，制备与枚举见[完整明细](../../experiments/starryos/usability/README-desktop.md)。新增 `tests::top_icons_clear_rendered_dock` 对照冻结版的真实绘制指令与命中区，要求旧版恰好遮挡 Launcher 和设置，新版六个图标均未交叠。两轮各用 0.003468、0.003812 秒。最终开发宿主增量制备 2.279540 秒。14:31 起观察到 window2d、auto-musk 和 age-examples 占用，14:35:44 复查空闲后启动 r02 的八组检查，5.194153 秒，58/58 通过，无跳过、过滤或超时。

| r02 目标 | 结果 | 准备 | 枚举 | 执行 | 清理 | 外层秒数 |
|---|---:|---:|---:|---:|---:|---:|
| test_prepare.py D06_PACK | 10/10 | — | — | 0.023 | — | 0.229 |
| test_image.py | 4/4 | — | — | 0.001 | — | 0.198 |
| test_guest.py | 6/6 | — | — | 3.078857 | — | 3.203 |
| test_input.py | 9/9 | — | — | 0.127 | — | 0.684 |
| test_candidate.py | 6/6 | — | — | 0.002 | — | 0.274 |
| test_starryos_sources.py | 8/8 | — | — | 0.004 | — | 0.248 |
| test_starryos_disk.py | 6/6 | — | — | 0.004 | — | 0.174 |
| test-starryos-session.py | 9/9 | — | — | 0.013 | — | 0.173 |

| 测试类与方法 | 检查内容 | r01 秒 | r02 秒 |
|---|---|---:|---:|
| `Candidate.test_capture` | 正确候选收据与引导内容一致 | 0.001322 | 0.000622 |
| `Candidate.test_control` | 对照会话缺少装配来源时拒绝 | 0.000954 | 0.000445 |
| `Candidate.test_firmware` | 引导摘要缺失时拒绝 | 0.000822 | 0.000367 |
| `Candidate.test_manifest` | 拒绝清单变化 | 0.000682 | 0.000313 |
| `Candidate.test_overlay` | 拒绝覆盖层变化 | 0.000706 | 0.000308 |
| `Candidate.test_self_report` | 本地收据不能代替外部锁 | 0.000581 | 0.000356 |
| `Sources.test_changed_file` | 拒绝已变化的来源文件 | 0.000836 | 0.000990 |
| `Sources.test_changed_runtime_manifest` | 拒绝变更 K-01 依赖清单 | 0.000421 | 0.000438 |
| `Sources.test_duplicate_guest_path` | 拒绝重复的来宾路径 | 0.000232 | 0.000257 |
| `Sources.test_existing_linux_link` | 拒绝来源路径中的链接 | 0.000224 | 0.000220 |
| `Sources.test_extra_source` | 拒绝未登记的会话来源 | 0.000330 | 0.000328 |
| `Sources.test_installed_modes` | 核对 ELF、脚本与资源权限 | 0.000403 | 0.000442 |
| `Sources.test_reused_work` | 拒绝重用非空工作目录 | 0.000516 | 0.000830 |
| `Sources.test_traversal_and_aliases` | 拒绝越界或歧义路径 | 0.000305 | 0.000255 |
| `Preflight.test_duplicates_and_conflicts` | 拒绝重复文件和目录冲突 | 0.002473 | 0.001015 |
| `Preflight.test_existing_disk_untouched` | 已有磁盘不被覆盖 | 0.001209 | 0.000863 |
| `Preflight.test_invalid_target` | 拒绝错误目标或权限字段 | 0.000816 | 0.000558 |
| `Preflight.test_linked_input` | 拒绝链接输入 | 0.000493 | 0.000404 |
| `Preflight.test_readback_checks_mode_length_and_bytes` | 分别拒绝错误模式、长度和内容 | 0.000960 | 0.000804 |
| `Preflight.test_source_pins` | 拒绝错误底盘和 qemu-img | 0.000490 | 0.000463 |
| `Archive.test_bad_manifest` | 清单摘要须匹配锁定值 | 0.001255 | 0.001740 |
| `Archive.test_changed_bytes` | 重算包摘要仍能识别篡改的成员 | 0.004252 | 0.003279 |
| `Archive.test_extra` | 拒绝附加旧 Shell | 0.001368 | 0.001148 |
| `Archive.test_link` | 拒绝归档链接 | 0.001326 | 0.000942 |
| `Archive.test_missing` | 拒绝缺失成员 | 0.001011 | 0.000923 |
| `Archive.test_outside_and_duplicates` | 越界与重复成员均拒绝 | 0.000738 | 0.000598 |
| `Archive.test_repeat_and_install` | 乱序输入生成相同包并按权限解包 | 0.001647 | 0.001949 |
| `Archive.test_self_report_cannot_replace_pin` | 拒绝归档尾部变化 | 0.000960 | 0.000878 |
| `Archive.test_wrong_permissions` | 拒绝错误归档权限 | 0.001100 | 0.000994 |

## r02 修复后的验收

r01 作为故障对照保留。AutoOS `3cf387f` 针对冻结 AutoUI `9263a5d` 的空行处理调整内置布局。七行共预留 56 像素间隔，识别旧版默认值，保留自定义及壁纸布局。冻结的桌面背景命中逻辑仍排除底部 56 像素。此适配不覆盖任意布局、分辨率或其他 AutoUI 版本。

发行仓 `37dc93d` 锁定 `starryos-x86_64-r02.tar`，长度 4,418,846,720 字节。以 r01 相同路径规则和固定输入重新制包，两次使用独立空目录。新旧 563 项逐条比较仅 `rootfs/opt/k03b/k03b-desktop` 和 `rootfs/opt/k03b/overlay.sha256` 变化。没有替换原 D06 入口或运行时。原始日志位于 `~/os145` 及证据根 `r02/`。

| 标识 | SHA-256 |
|---|---|
| r02 宿主 ELF | `2325cca52e33299ec8dfc6bad757194a0e085cfa212e03ff84641636bab482ac` |
| 归档 | `5b5d672d7f7d5dd01064cb0b711be6d665a2e983aefcdb5ebce96381e9360df3` |
| manifest.json | `f348cd38a0645de1d38ec96025a269a7b4a5ebf967d9258e4c568434276ca4ca` |
| final2/base.img | `07592c434b32c66b0ab594386e8e8ccc8a52da1bcf3dcf5b7630ad1d7c3c0afe` |
| final2/overlay.sha256 | `699e3acd02683376df96a37dad732b66269c902dea3eb8f163202b4f1b42a1b1` |

r02-a 的 propose 用时 21.521 秒，逐项核对变化 0.024 秒。约 14:36:21 起等待 PLAN-157 比较、Vitest 和 autographics 编译完成，14:46:30 空闲后启动第二组制备。r02-b 的 pack 为 25.066 秒，两归档 cmp 3.001 秒，清单也相同。check 6.169 秒验证 563 项，install 17.429 秒，向新目录 final2 安装并回读 559 项。14:47:29 等待浏览器测试，14:47:34 空闲后启动首轮。以上制备、等待和来宾操作分别计时。

### r8 首轮复验

与 r6 同样执行 V-02～04，39 张截图，54 件证据复制与校验 0.415 秒。19.356 秒收到会话记录，25.955 秒实际截到完整的底部 Dock 和六个图标，均从 QEMU 开始计。含交互及观察共运行 154.921 秒。UID/GID 1000、0700 运行目录、0600 通信端点，重入返回 1。自动启动的宿主 224 派生编译壳 229，启动器 254→256 使用 RQ 并收到首帧。Notes 272→273、Explorer 318→319、AutoTerm 346→348 使用独立窗口。设置 454→455 和 Counter 425→426 从 Shell 图标启动。

- 通过 Notes 最大化、新建、保存、恢复，写入 `starry147r2`、`sessionr02`。切换至文件管理器后，筛选 proof 初始为空。启动 AutoTerm 并执行 `id; tty; echo checkr02 > proof.txt`，终端退出后 Notes 可筛选、移动、缩放、最小化、切回及关闭。Explorer 刷新能找到 9 字节的 proof.txt。
- RQ Launcher 记录 adopt、首帧和窗口尺寸 850×550、1440×833、850×550、950×680。末窗关闭，服务端自然退出，客户端记 HostLost。后续 Counter 独立窗口点加号显示 1。屏幕复核还比对两轮相同区域的 rqmax、rqmove、rqmin、rqback、plus、settop、bottom、top，像素相同。笔记和终端使用新文本，单独核对。
- 在设置页选择顶部、底部、顶部，三次服务回读值相符。此时 Dock 仍在底部。关闭应用和桌面后 desktop、RQHost、config、Weston 依次返回 0、0、143、0，未见遗留客户端。会话和 QEMU 均为 0。

### r9 同盘重启和读回

r8 关机后 14:50:21 首次检查发现其他仓在构建和测试，包含 auto-edit 双窗、age-2d、auto-musk 157。15:47:04 查询空闲，15:47:22 启动前复查通过。两次启动之间等待约 57 分钟，未重复制盘。QEMU 到会话收据约 12.892 秒，17.623 秒已截到完整桌面。含交互共运行 58.478 秒，7 帧及日志共 22 件证据核对 0.168 秒。

`reboot.png` 中 Dock 位于顶部，首行图标完整可见。宿主 212 记录 dock=top，Shell 收到 6 个图标、81 个格子。先查文件与 HTTP，再双击 Notes 和系统设置。未输入原文或重发设置。`readnote.png` 同时可见 `starry147r2`、`sessionr02`，终端文件读回 `checkr02`。设置页打开前后均读到 top，三个文件均为 1000:1000、0600，摘要一致。

| 文件 | r8 与 r9 的 SHA-256 |
|---|---|
| inbox.db | `db1973a082832d1798b69140292e8839a1ac723a7a52e81d4860acab380431ef` |
| config.at | `58ff5c5679d2cdabf252af95c50136320ed98b35835754d7f81d50568b4b6eaa` |
| proof.txt | `d04e0eb12a6f86ea1bddb498ff7998f57f9967f0770d81a21030bc0c12ce4a7e` |

未打开 RQ 窗，服务日志只有监听回执。关桌面后记录 K03B_RQ_IDLE_STOP，RQHost、config 均按受控 TERM 收到 143，desktop、Weston、会话和 QEMU 均为 0。`verify_restart.py r8 r9 --candidate-lock ...` 核验体 0.065290 秒，外层 0.181 秒，核实两轮引导、候选、同盘、私有文件、独立进程、46 帧摘要及退出状态。r8 和 r9 的 `actions.jsonl` 逐帧列出实际输入、等待与耗时。r8、r9 各次截屏操作最长为 7.830373 和 4.379698 秒，包含输入、等待及记录。两轮后再次读取 K-01 Alpine、EFI、两份固件、D06 r05 包、原索引和注册表清单，七个输入摘要均未变，原件回读 10.335 秒，计入制备核账。

Windows 本地交付件为 `D:/autostack/plan-artifacts/plan-145/r02/starryos-x86_64-r02.tar`，从 WSL 的 `~/os145/r02-b` 复制用时 35.476 秒，另在 Windows 重算 SHA-256 及记录用时 2.408 秒，符合发行仓外部锁。解包和制盘应使用 Linux 文件系统上的新目录。

### 实施结论

| 验收 | 工作阶段判定与证据 |
|---|---|
| AC-01 | 通过。来源锁定，自动进入一个 UID 1000 会话，重复启动拒绝，活跃和空闲两种回收路径均验证。 |
| AC-02 | 通过。六个默认快捷方式、独立菜单、对应标题、实际 ELF、1440×900 输出和顶部布局有屏幕及进程证据。 |
| AC-03 | 通过。Launcher 为 RQ，Notes 等为独立窗口，两种窗口都能切换、移动、调整大小、最小化、恢复、最大化和退出。 |
| AC-04 | 通过。首轮写入，重启后先读回再开应用，笔记、终端文件、设置值和 Dock 实际位置一致。 |
| AC-05 | 通过。由发行仓锁定 r02，两次装配字节相同，脱离旧会话盘安装，空目标在同一写层完成 r8、r9。 |

仍有可见偏差。`r9/dock.png` 中冻结版设置页初始高亮底部，侧面可见 Shell 的任务栏在顶部。首次写入设置时运行中的 Shell 不即时移动，重启后才生效。以上与末窗 HostLost、非正式自动登录、任意布局和其他分辨率的边界列入[债务台账](../plans/DEBTS.md#starryos-usability-151)。工作阶段没有重编第三仓设置应用，独立复审和交付另行记录。
