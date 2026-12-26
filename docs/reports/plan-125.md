# PLAN-125 · StarryOS x86_64 来宾实测

2026-12-26 · [计划](../plans/archive/125-starryos-x86-64-native-counter.md) · [制备及复跑](../../experiments/starryos/README.md) · [已知限制](../plans/DEBTS.md#starryos-qemu-125)

在 x86_64 QEMU/KVM 上由 OVMF 引导 StarryOS。直接 AC 的静态 ELF 和 D06 r05 的 A2R Counter 均使用原件。来宾内启动 Weston、启动器、应用及 RQHost。宿主通过私有 QMP 注入鼠标、读取 VirtIO GPU 画面，保留串口和进程证据。支持范围是 q35、单应用和最小图形会话。未验证完整桌面、安装盘、其他架构、实机或 zCore。复审发现与重放证据见下文和[独立复审](../reviews/plan-125.md)。

## 验收和原始数据

本机完整证据在 `D:/autostack/plan-artifacts/plan-125/`。以下目录均相对此根。构建和大磁盘另存于 Ubuntu-22.04 的 `/home/visus/plan-125/`，上游检出在 `/var/tmp/autoos-125-visus/{tgoskits,controls}`。AutoOS 基面 `117a1b1`，实施分支 `plan-125-dev`。不修改应用、协议、编译器、内核或产品组合 pin。

| 用例 | 本轮观察 | 证据 |
|---|---|---|
| V-01 / AC-01 | 比对 D06 的 6 应用、35 个载荷。从中选取 6 件，另加原生 ELF。两端逐项校验，错架构、错摘要均在发布输入前拒绝。 | `inputs/{inputs.json,SHA256SUMS}`、`native/`、`control/` |
| V-02 / AC-02 | Aunix 和 StarryOS 最小盘、图形盘均退出 0。stdout 十六进制 `48656c6c6f2c20776f726c64210a`，14 字节，stderr 空。脚本先分别重定向，再将两份原始字节可逆地编码到串口。 | `native/linux.{stdout,stderr,status,readelf}`、`aunix/serial.log`、`starry/minimal/serial.log` 及每轮图形串口 |
| V-03 / AC-03 | 独立和 RQ 预检通过，副本改 1 字节后退出 1，匹配 `elf_sha256 mismatch`。UID 1000 的双方分别核对 PID、UID，双向 UDS、共享写回、锁竞争被拒及释放后重新加锁通过。 | 串口 `OS125_VERIFY`、`OS125_IPC`、`/proc` 映射和每轮 `*.deps.sha256` |
| V-04 / AC-04 | 两端独立窗可见 0 → 1 → 2 → Reset 0，关窗退出 0，重开新 PID 从 0 开始。无 RQHost 接管。 | `aunix/08–14*.png`、`starry/*/independent-*.png` |
| V-05 / AC-04 | RQ 同序列通过。自动宿主和客户端随末窗关闭回收。显式宿主按接管、首帧、定向 SIGTERM、宿主退出 143、客户端 HostLost 退出 0 的顺序核验。无独立窗回退。正常关窗也可出现 HostLost，单凭该字符串无法判定断连通过。 | `aunix/16–23*.png`、`starry/*/rq-*.png`、`OS125_SOCKET`、`OS125_SIGTERM` 和进程表 |
| V-06 / AC-05 | 从 Alpine 基础盘重新制备。逐帧检查数字条带、输入位置、关窗及重开。对真实日志移除 RQ、改编号、仅留上游标记、增加输出字节、改变退出码、改对端、删套接字记录、删 PID 回收记录、删自动宿主等待记录，原有 9 个反例全部拒绝。复审后另加中断前缺图、时序错误及画面计数错误 3 项。 | 终版 `events.jsonl`、`serial.log`、`interactions.log`、`validation.log` |

## 身份与对照

- 上游 [TGOSKits 79fe5091](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96)，Rust nightly-2026-11-13、GCC 11.4.0、QEMU 6.2.0，固件 edk2-stable202508-r1，tgosimages v0.0.19 Alpine x86_64。图形 EFI SHA-256 为 `139fa3c18ed3f59b9321423a6f68d6f6242919e67bc282c43d6191352e65e838`。日志包含 `target = x86_64-unknown-none`、`Welcome to Starry OS!`。系统调用兼容层的 uname 为 Linux starry 10.0.0。详见 `control/versions.txt`、`control/qemu.argv`。
- AutoLang `4e0745ae68` 的 `linux_hello.at` 经 ace-native dev 构建。2376 字节，x86_64 ET_EXEC，入口 `0x201218`，无 PT_DYNAMIC 和 PT_INTERP。SHA-256 为 `11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8`。Counter 摘要为 `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f`。七件清单摘要为 `5cd05abed2978d7981d55e54593fb75aaa3fa51f51ce7a3637673d7a9d85972e`。
- StarryOS 用 2 vCPU、3 GiB、NVMe、VirtIO GPU/Tablet/Keyboard、1024×768、Weston 14.0.2 DRM/pixman、tiny-skia。119 个预取 APK 在来宾离线验签，103 个安装。实际 argv 含上游追加的 `virtio-net-pci` 和 `-netdev user`，离线安装不代表来宾断网。GNU 树 337 件，含 glibc 2.42、OpenSSL、Wayland、XKB 与字体。Weston 用 Alpine 系统库。应用会话使用 root 的私有 0700 目录，IPC 探针单独降为非零 UID。没有把 root 会话结果外推到完整的多用户桌面。
- Aunix 26.05 Live r05 在独立 QEMU 启动，Linux 6.18.57，COSMIC Wayland，nixos UID 1000，私有只读数据盘，使用 nix-ld。启动号 `dfd1f7f5-db18-4008-811d-b9341913e20d`。独立 PID 1907、1961，RQ 宿主/应用 2005/2008、2071/2081，显式 2123/2139。串口行 8–63、64–107、108–169、170–228。详见 `aunix/session.json`、`guest-commands.txt`、`vm-identity.json`、`evidence.sha256`。WSL 的 Sway/COSMIC 嵌套对照仅作定位。

## 集成成本与首败

命令入口见实验 README。上游 xtask 含工具准备、基础盘复制、内核构建和引导，耗时与已启动来宾上的单项交互分列。未启动 auto-lang 统一测试、docs_gen、VMware 或 AutoOS 发行构建。

| 模块 | 测量结果 |
|---|---|
| Auto 输入 | 首次 sccache 与增量编译冲突，0.2230801 秒。隔离 dev 重建 348.4979496 秒。D06 校验 1.4725505 秒，七件制备 2.1322119 秒，错摘要/架构 0.2818182 / 0.2136393 秒。WSL 原生对照 0.651138 秒。跨盘校验两次 11.418235、13.692774 秒，本地副本复核 1.4278713 秒。 |
| 上游 Rust | 初次缺 musl 目标，68.583 秒。安装后 `control/rust2.log`，TEST PASSED，rc 0。总 1003.952 秒，QEMU 10.33 秒。 |
| 上游 glibc | CPU max 默认软件模拟到 120 秒超时，总 189.451 秒。保留 max 追加 KVM，`control/glibc2.log`，7 项 RC=0，ALL TESTS COMPLETED，rc 0。总 119.263 秒，QEMU 23.85 秒。 |
| 上游 Wayland | 调试尝试先后遇到 musl specs、bindgen 头文件、LLVM 编译 sha2 出错。修复隔离工具路径后按计划使用上游标准内核 profile，编译 833 秒，`control/wayland4.log` 11/11，rc 0。总 971.936 秒，QEMU 99.92 秒。 |
| 最小来宾 | 旧机型缺 MCFG，记录于 `starry/no-virtio` 和 `machinepc`。单变量 q35 对照 `machine35` 通过。首版 `boot_native.py` 从基础盘复制到程序退出 33.053 秒，rc 0。超过自动用例时限，修复见下。 |
| Aunix 手工走查 | 含人工观察和截图，独立 30.100743 / 重开 19.361642 秒，RQ 44.015149 / 重开 13.581143 秒，定向中断 6.723700 秒。来宾原生和 IPC 未分开计时。 |
| 新增日常测试 | `python -B -m unittest discover` 同范围计时版，12/12，测试体合计 0.113 秒，含发现和进程开销 0.5588869 秒。最长 0.028480 秒。逐项见 `unit.log`。 |

## 冷启动记录

- `trial` 用直接装盘检查交互，`a1` 起通过上游 xtask 自动装配。a1 总 185.709 秒，QEMU 133.77 秒。首轮的 RQ 占位画面和 a1 关窗重试均保留供排查。早期日志缺宿主 socket 明细，不作为最终版检查凭据。
- `a2` 补齐监听端点、真实计数条带和双向回收检查，总 176.572 秒，QEMU 83.97 秒。标题栏最初缺中文，限定装饰层 fc-match 搜索 Noto CJK 后由 a3 验证显示“计数器”。
- `a3` 总 229.611 秒，QEMU 148.18 秒。独立 PID 229、255，RQ 为 280/284、320/324，显式 356/369。两次过早读取首帧分别耗时 1.347、1.331 秒，检查按预期失败。确认真实 0 后重试，独立首次/重开 3.230 / 1.032 秒，RQ 4.000 / 0.970 秒，断连取帧 0.599 秒。检查和 7 项反例共 1.195 秒。
- `a4` 总 228.574 秒，QEMU 90.59 秒。手工在宿主运行 fc-match 使暂存字体目录新增 .uuid。交互通过，依赖树多出一项，故排除该轮的同输入复跑结论。补入两棵暂存树的完整摘要门，实测拒绝该副本 0.266 秒。从锁定 Nix 输入重新制备 2.041 秒。
- `a5` 回到与 a3 相同的依赖摘要。初始 RQ 帧等候 4.422 秒超时，稍后读到 0，再点按通过。关窗后单次检查未确认 PID 消失，跳过 RQ 重开。该轮 rc 1，总 162.463 秒，排除。后续要求每个客户端和宿主分别在 5 次一秒等待内消失，否则记录 `/proc/<pid>/status` 并失败。复跑时等窗口有首帧后再操作。具体时序列入台账。
- `a6` 无托管对照总 143.375 秒，rc 1。首次 RQ 早取帧 4.483 秒失败，稍后看到 0 并完成点击。自动宿主在 ps 和 /proc 均不可见，kill -0 连续 5 秒仍成功。该轮没有证明回收，按失败保留。此后在启动器外加 Linux 子进程托管，保留实际自动启动路径，额外收取并比对 waitpid 的角色、PID、退出码以及 PID 消失。WSL 静态托管程序编译 0.554 秒，正常领养 0.093 秒，子进程非零与缺少子进程分别在 0.094、0.003 秒拒绝。

## 最终两轮 · 实施提交 `cdccbc8`

两次独立 xtask 冷启均从初始盘复制，退出 0。七件载荷和 GNU、APK 清单相同，后者 SHA-256 为 `d97eedf37ac2da032fc0671759ea7d517a3cd607f49bc8c4df030a4a7c9d7a55`。屏幕由 QMP screendump 获取，按数字区域 RGB 匹配后点击 VirtIO tablet。启动后等待画面可用再计逐窗工具成本。最后一轮显式宿主的 SIGTERM 由来宾脚本发出。两轮均无重试。

| 记录 | a7 | a8 |
|---|---|---|
| UTC 启动时间 2026-12-26 | 05:31:44.026565872 | 05:32:59.071550544 |
| 独立 PID，首次 / 重开 | 229 / 256 | 229 / 256 |
| 自动宿主与客户端，首次 / 重开 | 283→290 / 327→332 | 282→288 / 326→330 |
| 显式宿主与客户端 | 366→379 | 365→378 |
| xtask 总计 / QEMU，秒 | 102.179 / 52.15 | 65.594 / 43.02 |
| 独立首次 / 重开，秒 | 2.640 / 0.719 | 2.595 / 0.721 |
| RQ 首次 / 重开，秒 | 2.576 / 0.677 | 2.570 / 0.700 |
| 显式断连前取帧，秒 | 2.520 | 2.568 |
| 证据检查及 9 个反例，秒 | 0.375 | 0.260 |

每轮的启动、就绪等待、应用操作和收尾都包括在 QEMU 总时长中。终版 12 项单测复跑 0.083 秒，含 Python 进程 0.3818805 秒。合入阶段的统一回归见下文。

在 `starry/a7/` 和 `starry/a8/` 内分别执行 `sha256sum -c SHA256SUMS` 均通过。两份 SHA256SUMS 的摘要依次为 `b3c48bf4281d92f807d7ed5c5acc5b5761f689d4f28e134a4abb9774b1a36a3e` 和 `3536c56d6fae10d8d2afa46375bcc8da88eae5d2d8990a1d3996f26eb977702f`。两轮实施时的检查命令均为 `python3 -B check_results.py "$D" --run "$ID" --negative-controls`。此前调试轮的日志字段不全，不用于终版签收。QEMU 和临时本地镜像服务已关闭。

| [独立窗，第二次点击后](plan-125/independent-plus2.png) | [RQ 窗，第二次点击后](plan-125/rq-plus2.png) |
|---|---|
| ![a7 独立窗显示 2](plan-125/independent-plus2.png) | ![a7 RQ 窗显示 2](plan-125/rq-plus2.png) |

## 独立复审后的验证

首轮复审在 `c4a25a9` 复现中断画面漏检和最小来宾测试超时。修复 `1cd936f` 保留原来的应用输入、图形来宾、串口判断和所有对照。

- **显式 RQHost 中断**　以 `a7` 的临时副本执行检查器入口，读取通过 SHA-256 校验的同一份 PNG 字节。要求 `rq-interrupt.png` 属于本轮，在 `rq-end.png` 后出现且显示 0。完整记录、仅去掉 pending/hover 分别通过，耗时 0.3947620、0.3534026 秒。去掉中断全组、去掉最终帧、把时间置 1、换成计数 2 并同步摘要、改为 a8、仅删图片，分别以 rc 1 拒绝，含复制和清理依次用时 0.3615599、0.3620993、0.3687578、0.3698930、0.2545762、0.2382181 秒。详见 `repair-f1.log`。
- **原生程序**　按[来宾说明](../../experiments/starryos/README.md)在新目录启动。上游初始化的 Alpine 基础盘已安装 StarryOS console。最小盘只注入原生 ELF 和 native.sh。开机工具建私有串口和 QMP，不执行程序、不宣告通过。独立的 `probe_native.py` 检查目标和就绪状态，发送命令，核验本次 ELF、标准输出、标准错误和退出码，等命令返回后关机。`starry/minimal-review3/` 从复制基础盘到就绪 13.560 秒，程序检查进程 0.908 秒，连同等待虚拟机退出 0.986517 秒。总墙钟 14.548 秒。双流逐字节吻合，程序、脚本、检查器及开机会话均退出 0。原始记录清单摘要 `d7580db78900137d5398076fe27ae2f8abcfcbfd8be51eb11d3e0bb7b5155597`。
- **准备失败**　直接解压 v0.0.19 Alpine 镜像后没有 StarryOS 控制台，`minimal-review` 在 28.322 秒终止。已纠正基础盘路径，加入 inittab 预检，同一错盘 0.415 秒退出 2，未创建输出目录。中途 `minimal-review2` 尝试通过 ringbuf 写命令，未收到响应，5.541 秒拒绝。终版使用独立的串口输入管道。
- **图形冷启**　`review1` 从新副本经上游 xtask 引导，内核与 a7、a8 的依赖清单摘要均未变。全程 96.572 秒，QEMU 67.14 秒，退出 0。逐窗工具含进程开销依次为 2.888、1.005、2.844、1.011、2.819 秒。独立客户端 229、256，自动 RQ 宿主及客户端 283→287、327→331。每次重开均从 0 开始，首次均完成 0→1→2→0。自动宿主 wait 状态为 0。显式宿主 365 和客户端 378 断连前 `rq-interrupt.png` 显示 0，随后宿主退出 143、客户端报告 HostLost 并退出 0。首帧仍可能晚于进程就绪，本轮首次 RQ 在移入指针后可见，等候画面 4.925 秒，另计入上述 QEMU 全程。
- **重放**　用 `check_results.py --negative-controls` 分别复验 a7、a8、review1，阳性均通过，每次 12 个反例均拒绝，耗时 0.959、0.871、0.943 秒。原始日志、运行参数、退出码、画面、计时和依赖清单在 `starry/review1/`，SHA256SUMS 的摘要为 `8150236d4b73d2311724be50606f9c4d6ae4849af6e674f0a570db6fd6eeab35`。三轮清单逐项核对均通过。

## 集成基线与合入检查

独立终审覆盖 `bcfa4c6`。[两轮复审](../reviews/plan-125.md)均保留。同步远端 `bfedf5c` 后，5 个计划提交和 8 个实施及复审提交的 `git range-diff` 均为等价。对应修复为 `d114201`，受审实现为 `3ce86b7`，含终审的集成提交为 `027d4278dfdc348342682b1842da95a472dd68ed`。实验目录 Git 树 `3e8aa8e1ebfa0c0d28ee1fa2e72d87ea8c34b6e7` 未变。启动器、D06 校验器、冻结记录和实测输入均未改变，复用实测的 QEMU 记录。经用户确认单项豁免，快进合入 `b5ed4f10b3ca73e2a2730ca88e4c3c475402839b`，更新[内核路线 K-01](../roadmaps/autoos-kernel-ports.md#k-01)。

2026-12-26，13:48 至 14:07 间多次观察到其他工作树的 Cargo 任务。期间进行定向复现和独立的来宾实测。14:07:07 复核 Windows 和 WSL 占用后启动统一回归，无准备构建。以下时间含各入口进程和清理，未单独测量的阶段计入总数。详见证据根目录的 `merge-027d427*`。

| 入口 | 范围与结果 | 墙钟秒 |
|---|---|---|
| `python -B -m unittest discover -s experiments/starryos` 同范围逐项计时 | 12/12，0 跳过，发现 0.0617929 秒，执行 0.073 秒，最长 0.0174822 秒 | 0.3439825 |
| `check_results.py --negative-controls` | a7、a8、review1 原件通过，每轮 12 个反例均拒绝 | 0.5133129 / 0.4886780 / 0.5105884 |
| `check_d06_candidate.py`，PLAN-109 r05 的 stage 和 pack | 6 应用、35 载荷及归档摘要吻合 | 1.1061988 |
| `pwsh -NoProfile -File scripts/check-app-submodules.ps1` | 退出 1，30 个 active 入口中仅缺 [auto-tools](../plans/DEBTS.md#auto-tools-manifest-coverage)。独立对账 3.1317725 秒，新增登记前的 29 个入口全齐，26 个子模块指针正常，无暂存删除 | 5.0910684 |

2026-12-26 用户明确同意，仅在 PLAN-125 本次合入豁免 `auto-tools/pac.at` 缺件。体检保留原失败结果，其他检查如常执行。该缺口继续作为开放问题跟踪。

本计划未更改 `apps.manifest`、产品仓、子模块指针、内核、应用包及公共协议。未运行 AutoLang 全量回归。
