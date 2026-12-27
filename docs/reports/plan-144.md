# PLAN-144 · StarryOS 桌面会话实测

[执行计划](../plans/archive/144-starryos-desktop-session.md) · [复跑入口](../../experiments/starryos/session/README.md) · [K-03](../roadmaps/autoos-kernel-ports.md#k-03)

**交付范围**　2026-12-27，x86_64 QEMU/KVM、StarryOS、Alpine 和 Weston。原 D06 r05 单独使用时 Shell 启动失败。补充同源编译的 Shell 入口后，同一次启动完成桌面、应用、PTY、本地服务和退出。[独立复审](../reviews/plan-144.md)通过，已合入 main。实验使用来宾 root，未验证普通用户、登录、重启持久化、物理输出接管或 zCore 桌面。

## 2026-12-27 · T-01 制备前调查

- [PLAN-125](plan-125.md) 的 QEMU 6.2.0、q35、KVM、2 vCPU、3 GiB、1024×768、OVMF 和 Alpine 离线包仍可用。EFI `139fa3c1…`、a8.deps.sha256 `d97eedf3…`，基础盘 `fa10d5b0…`。沿用 Weston DRM/pixman。上游 [Wayland 样例](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96/apps/starry/wayland)提供合成器和输入基础，实际桌面验收以本计划取证为准。
- [D06 r05](plan-109-freeze.json) 有 35 个载荷，含 ui-desktop、auto-ui-tool、六个应用、PTY 库和设置后端。冻结版本的宿主以 `--launch-installed` 早分派，必须另启完整宿主确认工具子进程和桌面绘制。
- [Aunix 对照](plan-109.md) 的 Notes 保存重开、Explorer 文件操作、AutoTerm 交互、Launcher 搜索和配置保存分别有记录。独立窗内容空白、Explorer 工作目录传递及主题高亮尚有限制。这里只复用分项对照。单应用 K-01 和 zCore K-02 的验证结果不计入本会话。

## T-02～03 · 复用输入与定位首败

实施树基面 `8cef80e`。制备见[复跑说明](../../experiments/starryos/session/README.md)。使用 Windows 主机、WSL Ubuntu-22.04、Linux x86_64、Rust stable 1.97.1、GCC 静态开发构建及 QEMU/KVM q35。StarryOS 与 K-01 使用同一份 EFI。两轮均无外部网卡。Weston 使用 DRM 与 pixman，VirtIO 画面 1024×768。QEMU 每轮独立 ESP、vars.fd 和根盘写层。KVM 权限仅给运行该进程的 WSL 用户组，未修改设备权限。对照和实验来宾相互隔离。

| 观察 | 首轮 r1，`c4d1295` | 第二轮 r2，`ecc9757` |
|---|---|---|
| 根盘 SHA-256 | `ba6ac072742f8240cba869430156a1df87ac0af252c36862be36c414b8fb043e` | `2b797df9aeb354765bd9365b2f178e4c7d03885fe28aa5bf29f377f5c97f4ba4` |
| 载荷 | 459 个 K-01 依赖，35 个发行文件和 12 项菜单 | 原文件不变，仅增加 Shell 工具、摘要文件并修改会话脚本。退出后 47 件再验一致 |
| 桌面 | PID 193 发起子进程 198，工具报 `unknown arguments: ["--internal-desktop-shell", "--autodesk-broker=autodesk-broker-193"]`，退出 2。窗口只有底色 | PID 196 启动 201，broker 报 `shell attached`，1280×800 视口、5 条路由、桌面 44 个绘制操作、任务栏 23 个。点击后有新帧 |
| 退出 | Launcher 和 RQHost 进程消失后交互 shell 的两次 wait 返回 127，socket 路径残留。此轮失败 | 非交互父进程立即 wait，三个状态可核对。关窗前调用退出函数返回 1，拒绝提前清理。关窗后退出成功 |

冻结的 `ui-desktop` 来自 auto-os `2170bb77e`。[PLAN-100](../plans/archive/100-m35-aunix-desktop-release-adoption.md) 已记录同摘要的 checked-av 工具 `d5a2dc02…`。旧工具可接纳 RQ 应用，内部 Shell 分派在更晚的 auto-ui `7f88ea671` 才加入。对照冻结源码 `9263a5d1f` 的 `crates/auto-ui-tools/src/bin/auto_ui_tool.rs`，实测工具不能接受相同参数。因此当前定位在工具版本。原版 D06 r05 的 Shell 能力仍有缺口。

[制备脚本](../../experiments/starryos/session/shell_entry.py) 在独立导出目录核对 Cargo.lock、shell-pack 源文件和运行入口，原样取 `run_desktop_shell`，函数 SHA-256 为 `1efbf435d7215e0f839d00a322157ab60e8974b1dfcf9d6cdf5260e2db890a99`。用原版 shell-pack 创建桌面、任务栏、切换器、通知中心和仪表盘。入口 ELF 为 `215a7a087410e3fe74bb1f38f9296254e22cf3bfb29e27f0bb0ff12ac28e17ea`，仅桌面宿主使用。未修改四个来源仓、D06 包或上游内核。该工具只支持内部 Shell 调用。

## T-04～07 · 单次完整交互 r2

| 验收 | 关键证据 |
|---|---|
| V-02 | Weston 182、RQHost 188、桌面 196、Shell 201 同时在场。Launcher 219 → 222 由原安装入口以 RQ 模式启动。RQHost 接纳并生成 480×320 首帧。见 desktop、bar、taskbar、launcher 四帧 |
| V-03 | Launcher 222 派生 Notes 238 → 239 和 Explorer 257 → 258，两个独立窗口。Explorer 筛选 `run`，切回 Notes 搜索 `starry`，dual.png 显示两窗各自保留输入。Notes 保存标题 `starry143` 和正文 `round2k03`，关闭后 PID 239 消失，Explorer 258 可继续筛选 `os`。经 Launcher 重新启动 284 → 285，reopen.png 回读两字段。inbox.db 三次 SHA-256 均为 `1a6be410a3e06c368ef5566086b0c128c9fb75c565087402a157282e4f076669` |
| V-04 | Launcher 222 → 307 → AutoTerm 308，加载包内 libautoterm_core.so。子进程 309 的 fd 0 指向 /dev/pts/0，tty 与 stty size 回显设备、25 行和 82 列。Ctrl-C 中断 sleep 60（330），后续命令写出 `/tmp/k03pty`，串口读回 `pty143`。exit 37 产生退出提示，PID 309 消失。关窗后 /dev/pts 仅余 ptmx |
| V-05 | 配置后端 PID 342 的初次 GET 返回 default，PUT top 成功，非法 left 返回 HTTP 400，配置字节不变。SIGTERM 后 wait，回环连接被拒。重启为 345 后读回 top，再写 bottom 并比较备份和旧内容。两次健康检查均实收 HTTP 200。覆盖服务 API，未操作设置 GUI |
| V-06 | 关闭全部应用后再关闭 Launcher。显式 RQHost 记录末窗关闭退出，Launcher 端记录 EOF 和 `HostLost revision=43`。两个 wait 均为 0。桌面与 Weston 也各自退出 0。退出前已核对进程表，仅在确认进程消失后清除私有 socket 与锁文件，运行目录已移除。最后只有 init、控制台和 ps，自此才关闭 QEMU |

窗口大于输出时用 Super 加拖动移出遮挡区，再点击标题栏。安装态 Launcher 以独立菜单启动应用。开发登记目录为空，Shell 显示预设快捷方式，未声称从 Shell 图标进入 ACE 应用。图标占位、标题继承和重启范围等见[兼容性台账](../plans/DEBTS.md#starryos-session-143)。

## 制备、实测时间和证据

下列秒数均为墙钟。人工观察含截图检查及操作之间的停顿。新增自动用例和人工会话分开记录。仅执行定向验证，没有统一测试、统一测试资源等待、auto-lang 测试或发行构建。对照使用已归档的 Aunix 分项结果及 K-01 依赖，未重新启动 Aunix。

| 阶段 | 实测秒数及结果 |
|---|---|
| 制备 | D06 复制与校验 123.844。静态配置探针 17.848。r1 / r2 私有镜像 16.219 / 9.855。早期基础盘复制 4.837、单独摘要 11.277 |
| 补充构建 | 导出四仓 2.901。首次跨盘缓存等待后中止 151.717，校验锁文件所需的依赖并转到私有缓存 11.755。完整工具关闭默认特性后在发行模块等出现 E0425、E0658，160.061 秒失败。准备 Shell 专用入口 1.291，离线 dev 增量编译 37.503，通过 |
| V-01 | 10/10 制备单测通过，0.160，含启动及发现 7.947。额外错误摘要、缺摘要、变更源文件、检出保护 4/4 被拒，2.990。各例含清理，逐项见计划 §9 |
| V-02～06 | r1 交互 519.651，失败保留。r2 交互 227.136，通过。QEMU 启动前的主机校验未单独计时。V-05 两次 `time sh /opt/k03/config.sh` 为 0.14 / 0.17，含启动、请求、重启和回收。首轮 34 次、第二轮 33 次 QMP 操作工具内部最长分别 4.070317 和 3.946677，另有首轮初始观察一帧。关窗退出和清理包含在会话内 |
| 复核 | 68 张 PNG 尺寸、摘要与动作次序核对 0.064。提取并校验四份来宾日志 0.027。r1、r2、制备记录复制及校验分别 1.038、1.459、1.050。Windows 复核三份清单、进程链、ELF、数据库和退出记录 0.025 |

证据位于 `D:/autostack/plan-artifacts/plan-143/{prep,r1,r2}`，重放根为 WSL `~/os143`。r2 下保留 `argv`、`commands`、`events.jsonl`、`actions.jsonl`、截图、串口及 Weston、桌面、Launcher、RQHost 原始日志。串口 SHA-256 为 `3380d4987a5c63f89b3c9f0ee5ce267ed707118c7ca65961398045ade239d34b`，48 项清单本身为 `46af1fef55b725712013235797c1618068963fca87131a7f97e9dfe393056f77`。首轮 46 项和制备 11 项单独保留。

## 交付核对

2026-12-28，StarryOS 实验原登记为 PLAN-143，远端该号已由 ACS-22 使用。正式归档为 PLAN-144 r1，原提交、来宾数据和实测目录沿用实验编号。原终审对象 `2f8f06a`，复审提交 `79ca94a`，解决文书同名后交付 `d5747cb7ee36a4cdbf71ff94325d4139b81e5595`。验收、程序和冻结输入不变。

独立复审重跑制备 10/10（0.960 秒）及反例 4/4（3.767 秒）。合入前子模块体检 3.522 秒，复核 105 项摘要和进程链 0.171 秒。沿用两轮实测，首轮原工具失败记录保留。
