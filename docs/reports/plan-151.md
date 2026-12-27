# PLAN-147 · StarryOS 普通用户桌面阶段实测

[计划](../plans/147-starryos-desktop-usability.md) · [复跑步骤](../../experiments/starryos/usability/README.md) · [宿主来源和用例](../../experiments/starryos/usability/README-desktop.md) · [未决事项](../plans/DEBTS.md#starryos-usability-147)

**2026-12-28，工作阶段 5/9。** 通过了 QEMU 中普通用户桌面的自启、应用交互及同盘重启回读。第二组实验解决了启动器标题继承、图标布局和空闲 RQHost 回收。仍需解决正式装配以及 Dock 读值与显示不一致。没有完成独立复审和发行验收。

## 环境与可复现输入

x86_64 QEMU/KVM q35，2 vCPU，3 GiB 内存，VirtIO GPU 1440×900，Weston DRM/pixman，无外网卡。沿用 [K-01](plan-125.md) 的 EFI 与固件、[前序底盘](plan-144.md)及[冻结 D06 r05](plan-109-freeze.json)。在独立目录复制底盘，嵌入 OpenRC 脚本、用户会话、六个 pac 和前端入口、主题、位图及适配程序，基盘只读，写层为 QCOW2。每轮重建 ESP、变量存储和 QEMU 进程。来宾内不发送启动桌面的串口命令。

原登记号为 145，现为 PLAN-147。以下提交按实测时版本列出，原始提交可从本机 `before-acs.bundle` 核查。实施基面 `d3f273f`。制盘与 QMP `825fcf3`，启动与回收 `b73703e`、`266c391`，桌面入口 `119eab8`，会话菜单与布局 `2edb47c`，复盘检查 `0cdb13e`。原始目录和旧应用的源仓未改。实验使用编译好的开发入口，保留 root 管理的 Weston 和隔离的诊断控制台。桌面、Shell、配置服务、RQHost、应用及 PTY 用户为 auto，UID/GID 1000。

## 运行结果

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

## 验证与限制

- 定向检查通过 27 项，制盘反例 4、BusyBox 监督脚本 6、QMP 9、Rust 宿主 8。外层分别 0.239、3.445、0.559、0.035 秒。另用四组反例检查换盘、变更数据、不明 143 和关会话失败，均被拒绝，外层 0.155 秒。两组重启证据复核 0.061、0.555 秒。未执行正式发行版本的统一验收。
- 原始证据保留在 Ubuntu-22.04 的 `~/os145`。Windows `D:/autostack/plan-artifacts/plan-145/r1` 至 `r5` 保留 99 帧和原始记录共 159 件。五份 SHA256SUMS 均复核通过。初次截屏可能早于首帧。r4 的合并点击未等到页面完成，首个 saved.png 实际仍为空，后续分开操作，以 persist.png 和二次冷启动为准。r5 的 readback.png 只有桌面，以 readnote.png 为准。
- T-06 预检。原 D06 检查器通过，索引为 `bbbede5c0438f08bf8a4363a260bd2b4491126478793b3fcd70ff8792776db50`，6 应用、35 件。现有校验器逐项限定文件集合与主程序哈希。对照 d3 的新宿主和六份会话菜单，原索引均不含。原件验证与实验覆盖层的独立校验无法证明正式交付。后续由发行装配纳入入口、资源、服务和依赖，在新候选的统一清单下重做两次冷启动。保持 D06 原始基线供回归。
