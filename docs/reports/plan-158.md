# PLAN-158 r1（原实施编号 PLAN-156）· Spark ARM64 GNU 与进程通信执行记录

[归档计划](../plans/archive/158-spark-zcore-arm64-linux-abi.md) · [独立终审](../reviews/plan-158.md#review-03) · [K-05 C](../roadmaps/autoos-kernel-ports.md#k-05)

**2026-12-31 · 第三轮独立终审通过并归档交付。** 因 `origin/main@c852d9b` 已将 ACS-15 归档为 `PLAN-156` 并占用 `docs/reports/plan-156.md`，本计划合入时协调归档编号为 `PLAN-158`（`docs/plans/.next-id` 推进至 `159`），保留 ACS-15 原件不动；代码标记 `OS156_*`、分支历史与证据根 `~/autostack/plan-artifacts/plan-156/auto-os` 保持原样。原始执行与[历次复审](../reviews/plan-158.md)保留作对照。以下 T-01～T-09 记录截至第一次交接。

在 Spark 的 `~/autostack/.wt/os-156/auto-os`、`plan-156-dev` 基于 `71997c5c9e83deaa71b4066aa193f3cb210374a8` 执行。本报告以 P 指 `~/autostack/plan-artifacts/plan-156/auto-os`，A 指相邻 PLAN-153 的只读来源。P/logs 下同名 .cmd 和 .time 分别记录参数和含启动、收尾的墙钟纳秒。未拆分计时的阶段不单列。整机时限按用户批准的 §10。

## T-01 · 恢复归档输入

2026-12-30。Spark AArch64，系统 6.11.0-1014-nvidia，内存 121 GiB，可用盘约 2.5 TiB。当前账号已有 /dev/kvm 读写权限，未改 ACL。P 已在保留清单登记。19:12:47 起等 auto-lang 三个任务的 m8-aace-cli 构建，19:14:38 全机复查未见竞争任务。经过 110.47 秒，期间完成路径校验和测试编写。见 idle01～06。

[复算入口](../../experiments/zcore/arm64/abi/replay153.py) 固定 A/batch02/manifest.json 身份。39 项输入中只重定位已失效的实施树 tools.sha512，锚定原路径与文件摘要，逐项保留旧检查。原清单及证据未改。以下为本轮对旧原件的复算，没有发起新的冷启动。

| 日志 | 实际检查 | 墙钟秒 | 结果 |
|---|---|---:|---|
| paths01 | 当前文件、伪摘要、改一字节、其他缺项 | 0.068964570 | 4/4，逐项 0.000129083、0.000046574、0.000388559、0.000035647 秒 |
| replay-native02 | 原执行 10 轮 | 7.765750378 | 10/10 |
| replay-review153-01 | 第一次独立重跑 | 6.477979577 | 10/10 |
| replay-review153-02 | 修复后重跑 | 6.616083680 | 10/10 |
| replay-delivery153 | 合入验收 | 6.706569575 | 10/10 |

均为独立离线命令，未跳过。旧输入版本与 §3 一致，ARM64 七补丁目录 Git 树 9c9c11e265e7ef7b6992bb23ef75d1be26d278b3。区分早期执行证据和新版内核的验证结果。

## T-02 · Aunix GNU 对照

P/logs/bootstrap（75.265118260 秒）按 A 单独复制工具、Nix 输入、依赖和源码。整机闸门记录见 bootstrap-idle、boot01.load、prep01.load、payload01～03.load。其他 Cargo 构建及测试期间等待，后四份有负载的采样跨度分别为 40.40、28.23、40.47、64.68 秒。payload02 等待结束时仍忙，未启动制备。

- payload01（1.140281260 秒）首次失败。静态监督器局部数组的隐式补零引入未链接的 memset，改为逐字节写入。readelf 还显示默认 wrapper 加入 GCC 目录和无用的 libpthread.so.0，改用目标专属 NIX_DONT_SET_RPATH 与 --as-needed，保留 -pthread。
- payload03（0.687676878 秒）在隔离挂载中制备。清单 SHA-256 为 `f9dc56bed430bbc833e8f246957b113c84f4994e5e7952c6ec31f5597a892d13`，正常主程序为 `db7d12997a80104475b8340a5e323a61c46912f49fc1fea3fb0d5828f48d96c1`。命令及版本、链接对象、重定位和版本表保存在制备日志。主 PIE 需要 libos156probe.so.1 与 libc.so.6，私库无额外依赖。libc 需要原路径 ld-linux-aarch64.so.1。基盘 debugfs 导出和 Nix 目录两件散列逐项相同。监督器静态无解释器和动态重定位，vdb 逐件回读。

P/aunix01/linux，QEMU PID 2504180，KVM present/enabled 均 true。基盘前后 SHA-256 均为 §3 固定值。准备 14.030407、QMP 0.420956、来宾含关机 99.007194、清理 0.000011、整轮 122.403542、整条命令 122.484416 秒。ac01 在 0.086771392 秒内以串口、过程及盘副本复算 16 个场景。原始命令同计划 §6.2，输入改为 payload03。新载荷输入准入另核。

| 项目 | Aunix 实测，原件见 serial.log 及 process.json |
|---|---|
| V-02 | PID 790。屏障处四件的地址和 proc 映射一致，另有 vDSO。ld.so 在 Linux 按页取基址。缺解释器和错架构返回 2、8，均可继续读写 fd 3 的 16 字节。缺库关闭错误管道，ld.so 报 libos156xxxxx.so.1 不存在，stderr 按 supervision.MISSING 的整行比较，退出 127 |
| V-03～05 | PID 794、797、800、803。良库三线程隔离，故障库检出串值。join 确实等待，两个掩码区分。相对和绝对超时均为 -110，随后 WAKE 返回 0 |
| V-06～07 | PID 806、818。807 两次存活检查为 0，退出为 1792，另核 UDF 和定向回收。819 退出，820 的父改为 818，回收为 2304，复等 -10 |
| V-08～12 | PID 821、824、826、828、831。异 UID 拒绝后同 UID 重连，传 fd、截断、断开、两类映射、锁竞争和两轮接管均满足 ipc_check 完整协议，清尾 ECHILD |
| V-13 | 789，stdout 14 字节，stderr 0，双 EOF、正常 0 |

## T-03 · 七补丁原样装载

- ab01，13.818478817 秒，含 make dev 11.989819174 秒。按 §6.2 使用 payload03。清单 `62ee8e5610e2374eb4648f7fd2e56834fd54b154f01e642f597eb284f6dde870`。git diff 与隔离索引重放及 A 原件三方相同，SHA-256 e307324f…460a56。SFS 8759808 字节，RAM 0x40d6d000..0x60000000，新增 127635 页，free_bytes=524884440。
- before01，16.744189632 秒。独立进程 TCG hello/load 2517669、2517871，4.869277、3.491747 秒。KVM hello/load 2518037、2518088，5.371970、2.937707 秒。两次 hello 均通过，内嵌标记、定时唤醒、双流、退出、回收及关机完整。abcheck01（0.147731529 秒）首报 kernel fault，经核是旧检查器不区分大小写，把 libos156probe.so.1 当作 LibOS。仅排除该特定库名后，abcheck02（0.191872773 秒）两份原件重验通过。
- 两次 load 在独立内核中均读到原路径解释器，递归加载时 `zircon-object/src/util/elf_loader.rs:200:81` 对 Invalid sh type 解包 panic，未到动态程序入口。QEMU 进程返回 0 不能代替来宾通过。其余动态项未达。证据在 P/before01/{tcg,kvm}-{hello,load} 下的 serial.raw、kernel.log、serial.log、process.json。此批为 T-04 的撤回对照。

## T-04 · 直接执行 GNU PIE

ac02 用 0.283413747 秒追加制备工具、实际符号和版本闭包、唯一变异、SFS 暂存及 vdb 回读检查，并复算 aunix01。Aunix 的 10945564672 字节原盘整盘摘要由启动器在 QEMU 前后分别计算。离线每轮核这两个值和实际 backing 路径，另从当前盘读取解释器及 libc 校验。制备与验收分离。

| 制备 / 同名 r 前缀运行 | 制备秒 / 整条运行秒 | 首个可归因结果 |
|---|---:|---|
| g01 / rg01 | 3.286921 / 6.230000 | 跳过旧节解析，直接进解释器 0x25dd40，PIE 入口 0x201ec0。首次装载私库以 0x21028 字节 MAP_FIXED，EINVAL，ld.so 退出 127 |
| g02 / rg02 | 2.479587 / 6.695696 | 使用 K-02 0005 页长处理。两库均有 RX 与 RW 映射。293 号 rseq 未实现，旧分派杀进程，状态 65280 |
| g03 / rg03 | 2.252375 / 6.224391 | 只针对 rseq 返回 ENOSYS，glibc 继续执行，到达 main。日志显示 6 次 mprotect 仍为空成功，保留该轮作为保护修复前的对照 |
| g04 / rg04 | 3.275043 / 26.696832 | 补真正的保护更新、子区域 RELRO、EL0 不可访问的保留页。直接读库、检查辅助向量、拒绝两个错误 exec、加载器缺库退出 127、静态 Auto 五轮。check-g04 在缺库项误认 libos156xxxxx.so.1 为 LibOS，增加与良库同样的精确文件名例外 |

check-g04b 等待约 169 秒后对上述原件复算通过（0.417454134 秒，五轮）。g05 以 c 模式从干净上游索引重放 0001～0008，完整差异与 g04 同为 `3b4698d0fb0276a5720dc79a9a547ac955670245b0b3e026ada85ad3732da26c`。每次构建仍以自己的内核摘要为准。T-04 单项命令为计划的 kernel 制备与 diagnose，g01～04 用 development，g05 用 c，--mode kvm --case 分别为 load、load、load、load,nointerp,wrongarch,nolib,hello 和下一步的 tls。单轮复算在 P/one.py 直接调用 verify156.one，交付接口为 check.py --suite diagnose。休眠、制备及运行时限分别记录在各自 .load、.time 与 process.json。g01 制备前等待约 113 秒。

## T-05 · TLS、pthread、futex

- 0008 上的 rg05/tls（运行命令 6.027677 秒）在 clone3 被杀，状态 65280。t01 只加 clone3 的 ENOSYS 回退。rt01（4.504238 秒）捕获 ARM64 clone 的 x0=0x3d0f00，x3=0xd2e8a0，x4=0xd2e250，未支持标志触发 panic。
- 参考 K-02 0010 的 TID 与启动顺序，保留 ARM64 参数序，按标志写入并清零。t02 制备 1.279425 秒失败，移动 child_tid 后取地址，改成转移前保存。该轮闸门等待约 152 秒。t03 制备 2.446581 秒，rt03 运行 12.227802 秒。TLS 主线程与两个工作线程的 TP 和四个变量正确。futex 对照在 elf.c:404 退出 124，op=0x89 意外立即返回，0x8a 掩码 2 得 ENOSYS。t03more 两轮（11.934970 秒）中，badtls 检出串值，threads 的 join 虽然返回正确，内核却在 CLEAR 前多次返回 0，且 CLEAR 唤醒数为 0，不能签收。
- check-t03（0.634761 秒）复算 TLS 原件。t04 进入制备前等待 226.837 秒。rt04 四次 KVM 共 25.174528 秒，队列、掩码 2 不匹配、掩码 1 唤醒及 join 的清零唤醒均到达，但绝对等待的轮询没有未就绪样本。rt04/futex/kernel.log 中时钟采样 3930416304 ns，目标 3935416304 ns，首轮轮询已到 3936025264 ns。检查时不能凭用户态 ETIMEDOUT 签收。保留 5 ms 和 IRQ 要求，降低逐调用打印的重复量，保留原始调用和带线程的结果、实际页表切换以及 A、B 监督器的返回行。
- 19:50:41～20:21:09 期间 auto-lang 1535、1537 等构建或测试占用，check-t04.load 的时间跨度 1828.54 秒，含一次重新排队。离线复算 check-t04 实际 0.849018 秒，按预期报 timeout without timer interrupt。t05 制备 3.353291 秒。rt05 运行 17.269137 秒，check-t05 离线 0.775978 秒。KVM PID 2754149、2754372、2754440、2754480 依次通过 futex、threads、tls、badtls。错误掩码 2 唤醒 0，掩码 1 唤醒 1。两种超时的 IRQ30 计数分别为 1082→1086、1091→1093。两次退出清零均唤醒一个真实等待者。映射与用户报告的 TP 交叉匹配，坏件命中同一隔离检查。T-05 实现提交 8f8c001。

## T-06 · 进程回收

- p00 两次 KVM（7.892212 秒）使用 t05。GNU fork 的 0x1200011 先报 EINVAL，prctl 仅占位。p01 用 2.433255 秒在子 VMAR 设置 CHILD_SETTID，保留 CHILD_CLEARTID。rp01/adopt 的 subreaper 读回 -1、-1，1102 的父一直是已退出的 1087，托管者等孙进程得到 ECHILD。rp01/wait 的定向 WNOHANG 返回 EAGAIN，任意子进程 WNOHANG 处阻塞，随后 ARM 计数器乘 10⁹ 溢出，30 秒期限后仅清理本轮。该失败命令共 34.433870 秒。
- p02 用 3.329871 秒重制。按子表和终止状态判断 WNOHANG。父引用可迁移，退出先释放文件表并向最近的存活 subreaper 或根移交子表，再发布退出状态。计时改以计数器商求秒、余数求纳秒。rp02 共 14.680136 秒。adopt 回读 0→1，1087 先退出，1102 的父从 1087 变为 1054，后者回收状态 2304。wait 回报两次 0、1083 的 1792、1098 的信号 4、先收 1129 再收 1114（1280、768），复等 ECHILD。另两轮是原件和静态 UDF。
- check-p02 等待其他计划构建约 698 秒。首次离线复算用 0.648417 秒，检查器遗漏分段开头监督器创建探针的边，误报 fork tree。补查该边，保留所有后代、原始 syscall 和状态要求。check-p02b 等待约 250 秒后获用户并行开发诊断授权，同一批原件四轮复算通过，0.957129 秒。自此仅单项开发复算、增量制备和分项诊断可与其他计划并行，仍记整机快照。正式制备与统一验收继续等空闲。
- 实现提交 5c2101a。增加整段退出、信号、等待和游离调用检查后，check-p02c 同四轮通过，0.979732 秒。

## T-07 · 凭据、路径流和打开文件描述

- i00（10.787227 秒）在 p02 上启动 uds 和 rights，两者同在 nr=144 setgid(1000) 报 unknown syscall，已有四种读身份调用是固定值。i01 增加进程身份及 fork、exec 的传递，制备 3.927149 秒。ri01（6.685348 秒）在 ipc.c:75 发现新目录所有者错误。i02 制备 3.100175 秒，ri02（6.244750 秒）中两个私有目录 0700 及属主、降权后 setuid(0) 返回 EPERM 均达到。nr=198 创建 Unix 流报 ENOSYS。
- i03 编译 1.293141 秒，E0509，带 Drop 的连接状态不能从默认实例移动，改为显式字段初始化。i04 制备 3.761861 秒，diff 与保存的补丁一致。ri04 两轮共 7.645490 秒。uds 的 1080 保持 root，与 1054 互见真实身份后无数据 EOF。1100 在降权 fork 和 exec 后与 1054 互见 1000、长度 12，完成 ABC 和 EOF，check-i04 --case uds 为 0.668139 秒。
- ri04/rights 中 nr=211 先返回 EBADF，合法队首 A 的对象 1100 由 1054 的 fd 5 交给 1082 的 fd 5。dup 得 6，exec 关闭 5 保留 6，共享偏移 2，验证端读 XY。第二对象 1120 入队后，独立打开竟然能加锁。ipc.c:197 期待 EWOULDBLOCK 而 nr=32 返回 0，进程退出时队列记录 DISCARD。此处保留为 T-08 的锁反例，V-09 整项尚未通过。

## T-08 · 共享段、锁和接管

- 使用 b25d96b 对应的 i04。m00（37.845119 秒）保留三轮。map 在 ipc.c:393 未读到第二页 909，独立打开和偏移映射各为单独副本。lock 及 joint 都在 ipc.c:197 发现 nr=32 误准入。joint 的原监听者仍等连接，来宾 30 秒截止，清理该轮。未计通过。
- m01 增量制备 4.166596 秒，rm01 四轮共 16.150899 秒。rights 的 1120 截断以及 1122 未收即断开，两者释放前对手均为 EAGAIN，释放后原对手成功。map 的文件 6 对应两个独立打开 1099、1101，三视图共享 VMO 1100，第二页 offset=4096。新 inode 7 的共享与私有 VMO 分别为 1103、1104。错位在 GNU 接口即返回 EINVAL，未进入 mmap syscall，本次没有把它计作内核错误路径的独立覆盖。lock 的 1079 在第二持有者 1103 退出并被收后仍有效，父关闭最后副本后 1080 接管。joint 两轮对应 1103、1106 及 1128、1131 四个 VMO，传递对象为 1105、1130，两轮均读回预定值并清理。
- check-m01 的协议、凭据和传递检查 0.765430 秒。追加对象与 syscall 核验后 check-m01b（0.741408 秒）把载入器对 0x302000 的更早去映射计入了 frame。按每个进程从真实映射开始追踪活跃区间，复用同地址前要求已有视图已解除。check-m01c 四轮全过，0.779585 秒。0012 组合 diff 为 13df92c7d074f55a7d24f605eb74399358d8d62f6f0e2b3846ea4b7ea65bee55。

## T-09 · 冻结、正式验收与离线反例

[复跑命令](../../experiments/zcore/arm64/abi/README.md)和[补丁依赖、撤回表](../../experiments/zcore/arm64/abi/patches/README.md)。本阶段开始时，T-01～08 的本地提交依次为 a95a0ea、3873bb1、e3af5a5、cebc832、8f8c001 和 0368bc5、5c2101a、b25d96b、cf30337。fff676c 固定正式批次的 10 个独立随机挑战、各轮内核退出、分段计时断言及隔离副本变异。代码基线不包含任何 review 或 merge 动作。

- 20:52:30 起排队，其他计划仍在运行 gen-next、aac1053-compile 等。等待中按开发诊断授权，使用 **m01** 单独复核静态 extra、stderr、exit7 和 TCG 的 futex。m02 三次 KVM 命令 11.014206 秒，check-m02 用 0.759865 秒。m03 TCG 轮次 6.199606 秒，整命令 6.817770 秒，check-m03 用 0.685248 秒。均到达相应判据。未计入正式批次。
- 计时单位为秒。所有实际命令以 P/logs/<名称>.cmd 为准，工作目录默认是实施树根。每条 .time 从启动包装内命令至命令结束，.load 记录占用快照。开发诊断的制备标识为单个字母加数字，对应 r 前缀的是该版本启动日志，其他命令按文中名称查找。开发轮返回 0 只表示 QEMU 有序回收，具体结果须看串口和检查结论。来宾每次重新冷启动，参数及加速证据见各轮 process.json，make 参数与耗时见相应制备目录 make.log。

### 制备和输入

c01.load 从 20:52:30.762 到 21:01:18.725 等待 527.963 秒。空闲复查时 61 GiB 可用。私有开发源保存在 P/src/adapted-dev，在 P/src/adapted 重新 clone 固定提交后从空白差异重放 0001～0012。制备 c01 共 14.106593 秒，make dev 用 12.176473 秒。完整 diff 与 T-08 一致，使用 payload03 的全部输入，无第二套来宾程序。制备日志、逐项 Git、工具、源码与镜像身份见 c01 及其清单、P/logs/c01。以下均为 SHA-256。

| 输入 | 摘要 |
|---|---|
| c01/manifest.json | `2915e8f7427c411076dcdd0b18149025c7c0b31e141f186d3a172456ab66dbb9` |
| c01/readback/os | `fd6df718488e2b99aba1f4f098fa6e0c9b49dc99faad9fa45856de0169e93a10` |
| c01/embedded.img | `065e11fa674dc1e26507451947954a665e372e1f93dc6678be2a0b6deab8dfe7` |
| c01/esp.img | `554546578fbb5cfeace9c74639f4635a654bfaada9369490532d9fb22673f190` |
| payload03/payload.ext4 | `85ea2d6b0faa0b8d6ebd820ae0c337e277eb81f0cb155f516f595df2054d188c` |
| 私库 | `40aa54543348156592ed07f34f1f5061186e75ce59e0bb6e98273272604fb3c0` |
| 故意共享变量的同名库 | `5f2dd3761a16c04c590575cd0bb06131c69050f85280b85fce1c85196b265bb0` |

- unit153 与 unit156 执行计划 §6.2 两条 unittest。原有 51/51，新模块 8/8，命令墙钟 0.088367493、0.089554882 秒，最长单项分别为 0.025228512、0.018145430 秒。包含原四个路径检查，PL011 连续分片与二进制、内核错误匹配、按线程配对的交错调用及拒绝。日志逐项列出耗时。
- inputs01（1.078847937 秒）调用 input_controls.py。先验原件和同内容副本，再以 EM_X86_64、漏 libc 的传递依赖 ld.so、同名不同 TLS 私库、重新登记摘要的真实旧 SFS 分别得到 EM_AARCH64、guest closure、dependency/TLS、embedded SFS files，原件不变。与 T-01 错误摘要、另一缺项等覆盖 V-01。实际 badtls 和 nolib 的来宾运行另验。

<a id="full01"></a>

### full01 · 同一清单的正式十轮

**10/10 通过，0 跳过、0 补轮、0 强制退出。** 21:01:34.951 开始前复查整机，未见竞争任务。批次 `807f35b208fc77fef4f0ba7f47aee5f9`，P/full01/suite.json 的 SHA-256 为 `6c8e51dff2291b5d0339a591219cceff824ff3339acdad75f1e06fbf7cc01337`。下表与逐项判据使用同一批原件。执行与复算命令分别对应 logs/full01、check-full01、controls01、summary01 及其 .cmd、.time、.load。以下路径从实施树根解析。

```bash
P="$HOME/autostack/plan-artifacts/plan-156/auto-os"
D=experiments/zcore/arm64/abi
M="$P/c01/manifest.json"
python3 -B "$D/run.py" --suite full --manifest "$M" --out "$P/full01"
timeout 9.96s python3 -B "$D/check.py" --manifest "$M" --run "$P/full01"
timeout 9.96s python3 -B "$D/controls.py" --manifest "$M" --run "$P/full01" --out "$P/controls01"
timeout 9.96s python3 -B "$D/summary.py" "$P/full01" --out "$P/summary01.json"
```

正式整条命令 **189.534716196 秒**，包含各轮自动验据。以下单位为秒。关机栏为观察到监督器结束标记至 QEMU 自然退出，已包含在来宾列中，不重复相加。各阶段按 §10 逐轮判定。QMP 查询的 present 在十轮均为 true，仅 reference 的 enabled 为 false。进程 UID 1001，QMP 对端、真实 argv、工作目录、令牌、QEMU SHA 及 GIC 能力均已复核。每行的目录在 P/full01 下，有 process.json、qemu.log 和 serial.log，zCore 另有 serial.raw 与 kernel.log。

| 目录 | QEMU PID | 准备 | QMP | 来宾 | 其中关机 | 清理 | 摘要 | 整轮 | 结果 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| linux | 2919849 | 12.998829 | 0.158092 | 98.954262 | 91.262391 | 0.000012 | 5.351783 | 117.463070 | Aunix KVM 16/16 |
| reference | 2924428 | 0.078027 | 0.049071 | 18.359643 | 0.031806 | 0.000014 | 0.010286 | 18.497131 | zCore TCG 16/16 |
| cold1 | 2925262 | 0.065098 | 0.047363 | 11.667828 | 0.031735 | 0.000011 | 0.006441 | 11.786805 | KVM 1 16/16 |
| cold2 | 2925425 | 0.075754 | 0.047718 | 12.159598 | 0.015388 | 0.000013 | 0.010550 | 12.293727 | KVM 2 16/16 |
| cold3 | 2925771 | 0.078608 | 0.046158 | 11.552441 | 0.031667 | 0.000009 | 0.006409 | 11.683698 | KVM 3 16/16 |
| wrong-disk | 2926162 | 0.074623 | 0.046027 | 3.212123 | 0.015319 | 0.000008 | 0.001895 | 3.334724 | 拒绝外盘身份 |
| extra | 2926215 | 0.072778 | 0.045982 | 3.223135 | 0.015437 | 0.000010 | 0.001906 | 3.343866 | 尾加 00 |
| stderr | 2926221 | 0.077352 | 0.047451 | 3.146984 | 0.007292 | 0.000013 | 0.003231 | 3.275096 | stderr 48 |
| exit7 | 2926307 | 0.075771 | 0.046134 | 3.218896 | 0.015682 | 0.000011 | 0.001877 | 3.342750 | 正常退出 7 |
| fault | 2926462 | 0.072688 | 0.047416 | 3.130653 | 0.015356 | 0.000012 | 0.003178 | 3.254016 | UDF 信号 4 |

Aunix 的监督器结束后还有约 91 秒正常关机，包含 os103-password.service 的停止等待。已核服务收尾、System Power Off、reboot: Power down、基盘启动前后摘要与独立写层。zCore 逐轮从 EFI 引导，单核用户态 GICv2，记录 OS153_SLEEP 的实际阻塞和 IRQ30 唤醒、IRQ33、标记及首进程退出、shutdown。reference 中 RAM 为 0x40d9a000..0x60000000，新增 127590 页，free_bytes=524700120。

### 用例、状态及原件定位

以下五列为各完整轮次监督器回收的实际来宾 PID。每行绑定同名 OS156_CASE、IO、RESULT，用同一套检查器复算。右侧时间仅取 zCore 四轮各自的内核 fork 到 OS153_WAIT 时间差，顺序为 reference、cold1、cold2、cold3，单位秒。Aunix 没有单场景时钟。16 个场景在同一次引导内完成，单场景时间不包含整机准备、盘复核和关机。整轮时限见上表。

| 场景 | linux | reference | cold1 | cold2 | cold3 | zCore 各轮 fork 至回收 |
|---|---:|---:|---:|---:|---:|---|
| hello | 785 | 1054 | 1054 | 1054 | 1054 | 0.052994 / 0.031624 / 0.031004 / 0.030662 |
| load | 786 | 1069 | 1069 | 1069 | 1069 | 0.179487 / 0.177545 / 0.178446 / 0.178917 |
| nointerp | 787 | 1099 | 1099 | 1099 | 1099 | 0.050782 / 0.071514 / 0.075314 / 0.075048 |
| wrongarch | 788 | 1112 | 1112 | 1112 | 1112 | 0.044653 / 0.074475 / 0.075607 / 0.075480 |
| nolib | 789 | 1125 | 1125 | 1125 | 1125 | 0.078553 / 0.090559 / 0.091814 / 0.091617 |
| tls | 790 | 1142 | 1142 | 1142 | 1142 | 0.509669 / 0.399807 / 0.408701 / 0.400560 |
| badtls | 793 | 1178 | 1178 | 1178 | 1178 | 0.583637 / 0.553818 / 0.423681 / 0.415588 |
| threads | 796 | 1215 | 1215 | 1215 | 1215 | 0.663629 / 0.382088 / 0.589279 / 0.457286 |
| futex | 799 | 1257 | 1257 | 1257 | 1257 | 0.568724 / 0.388511 / 0.392058 / 0.383899 |
| wait | 802 | 1292 | 1292 | 1292 | 1292 | 1.346393 / 0.429691 / 0.436475 / 0.418777 |
| adopt | 814 | 1383 | 1383 | 1383 | 1383 | 0.625771 / 0.357158 / 0.353260 / 0.348349 |
| uds | 817 | 1447 | 1447 | 1447 | 1447 | 1.263171 / 0.732831 / 0.724407 / 0.697877 |
| rights | 820 | 1533 | 1533 | 1533 | 1533 | 1.120255 / 0.859074 / 0.959209 / 0.804847 |
| map | 822 | 1607 | 1607 | 1607 | 1607 | 0.830852 / 0.506366 / 0.506572 / 0.479877 |
| lock | 824 | 1663 | 1663 | 1663 | 1663 | 1.297725 / 0.579911 / 0.581557 / 0.554872 |
| joint | 827 | 1732 | 1732 | 1732 | 1732 | 1.663912 / 0.915404 / 0.904625 / 0.994930 |

同一内核多次从零开始会再次分配相同来宾 PID。以外层 QEMU PID、冷启挑战、独立盘和 QMP 事务区分，不以 PID 数值差异推断冷启。以下列出原始事件的具体例子，除特别标明外取 cold1。五个完整轮次均已核协议中的全部成功和拒绝路径。

| 验收 | 实测 | 结论 |
|---|---|---|
| AC-01 · V-01/02/14 | T-01 四批历史 40 轮复算、ab01 双模式撤回、c01 清单与实际 diff、两端文件清单及实际装载对象。原件和未改副本均接受 | 通过 |
| AC-02 · V-02 | PT_INTERP 直达同一 ld.so，主 PIE、栈、辅助向量、私库构造和函数返回均符合。1099、1112 分别返回 ENOENT、ENOEXEC，原 CLOEXEC fd 3 仍读写。1125 成功 exec 后错误管道 EOF，加载器在 stderr 指出 libos156xxxxx.so.1，退出 127，未达 main | 通过 |
| AC-03 · V-03～05 | 1142 及 1168、1171 的 TP 和 TLS 隔离，1178 的同名坏库出现预期串值。无 SIGHAND 请求 EINVAL。1215 对存活线程 tryjoin 返回 EBUSY，1247、1250 两次 join 得 1001、1002，先阻塞后清零唤醒。1257 的两种唤醒均为 1、等待返回 0、空唤醒 0，掩码 2 得 0。错值、零掩码、两类到期和 IRQ30 样本均符合 | 通过 |
| AC-04 · V-06/07 | 1292 的两种 WNOHANG 均 0。1318 等待状态 1792，1333 为 UDF 信号 4，逆序回收 1364、1349 的 1280、768，复等 ECHILD。1383 的 prctl 读回 0→1。1428 在 1413 存活时不能被 1383 等到，随后切换父进程并被 1383 回收为 2304 | 通过 |
| AC-05 · V-08/12 | 1447 降权后恢复 root 得 EPERM，重复绑定 EADDRINUSE。保留原身份的 1473 被接受连接，双方凭据分别为 0 和 1000，拒绝交付，零字节 EOF。1493 降权后经 exec 继承身份，重连完成 ABC 和 EOF。联合会话两轮也都验双方身份 | 通过 |
| AC-06 · V-09～12 | 1533 错 fd 得 EBADF。对象 1579 到 1561，X→XY，偏移为 2，标记项被 exec 关掉，dup 保留。1599 截断、1601 断开后释放，fd 位图 31/31/15。1607 的共享视图读回 1271、1272 和页二 909，私写 777 不改共享及原文件，重建全零，错位和超长拒绝。1663 核独立打开、复制、显式解锁、退出仍有副本及最后关闭。1732 整组在 1759 持锁时竞争失败，经 8101～8104 往返并回收后接管，与 1787 完成 8201～8204 并清理 | 通过 |
| AC-07 · V-13/14 | 五轮原静态 ELF 的 stdout 均为 `48656c6c6f2c20776f726c64210a`，14 字节，stderr 空、双 EOF、退出 0。五次单独负控均自然关机。换盘时内嵌身份成立、外盘身份被拒，其余四件分别得到 15 字节且末字节为零、stderr 48、原始状态 1792、原始状态 4。另验退出调用和首进程预期状态 | 通过 |

### 离线复算、隔离副本及拒绝位置

- check-full01 共 1.182955598 秒，10/10。controls01 包装共 2.664227862 秒，原件 10/10、未变隔离副本 10/10，输入变异 4/4、证据变异 51/51。无跳过。均在 10 秒内。已改日志同步重算关联通道及索引，校验变动实际到达断言。未改磁盘先按 inode、SHA-256 读验，复用时查设备、inode、大小、模式及时间，再核原证据未变化。
- P/controls01/accepted.json 的证据索引摘要 `cb107336dbef15378c879edcd28acedd90665f371eb84a18d53a049a50c633ae`。inputs.json 和 results.json 保存各项前后摘要或改动位置、预期、实际和耗时，results.json 文件 SHA-256 为 `6857718cfe9128fff41e39f47539c6eb3dd985bbc5ef08e8eff36fe24317bbaf`。P/summary01.json 含十轮阶段、过程文件及日志摘要，SHA-256 为 `25390ab1b8aaad2850044709e503e06758251c60f83c749df93f2d6bf92d94aa`。正式验证结束后约等 31 秒才生成这份只读汇总，命令耗时 0.049542055 秒。
- 各普通单测以外层墙钟为上限，发现、单项准备及清理未再单独计时。下表取 unit156 单测计时、inputs.json 的准入断言耗时和 results.json 的逐项变异复算耗时，均为离线 Python。共同准备和清理包含在上文各自独立包装时间中。历史原件与当前实际冷启分别列示，非当前复审结论。

| 新检查 | 断言或实际拒绝位置 | 秒 | 结果 |
|---|---|---:|---|
| AbiOracle.test_interleaved_calls | 按线程配对，拒绝缺失、串 PID 和重叠 | 0.000282376 | 通过 |
| Capture.test_runtime_fault | 接受特定私库名，拒绝 panic 或 LibOS | 0.012032969 | 通过 |
| Capture.test_uart_binary | 保留非分隔字节 | 0.000043356 | 通过 |
| Capture.test_uart_fragments | 逐段拆分与非法嵌套判定 | 0.018145430 | 通过 |
| Historical.test_changed_byte | 旧索引单字节变化 | 0.000931553 | 通过 |
| Historical.test_digest | 错误旧摘要 | 0.000046748 | 通过 |
| Historical.test_no_basename_fallback | 拒绝同名回退 | 0.000039884 | 通过 |
| Historical.test_pinned | 唯一旧路径同摘要重定位 | 0.000178321 | 通过 |
| architecture | `EM_AARCH64` | 0.014759976 | 预期拒绝 |
| missing-dependency | `guest closure` | 0.056687372 | 预期拒绝 |
| old-sfs | `embedded SFS files` | 0.008123667 | 预期拒绝 |
| same-name-library | `dependency/TLS /run/os153/lib/libos156probe.so.1` | 0.016753971 | 预期拒绝 |
| adopt-parent | `getppid` | 0.034747415 | 预期拒绝 |
| ancillary-byte | `ancillary delivery` | 0.036626219 | 预期拒绝 |
| backing-file | `wrong qcow2 backing` | 0.000745358 | 预期拒绝 |
| base-change | `Aunix base` | 0.000833144 | 预期拒绝 |
| conflicting-exit | `exit status` | 0.032884388 | 预期拒绝 |
| cross-batch | `wrong batch` | 0.000305436 | 预期拒绝 |
| digest-overrun | `digest timing` | 0.000289054 | 预期拒绝 |
| duplicate-case | `load executable` | 0.006067916 | 预期拒绝 |
| duplicate-end | `extra supervisor records` | 0.006399894 | 预期拒绝 |
| duplicate-round | `wrong suite` | 0.000071452 | 预期拒绝 |
| early-takeover | `lock timeline` | 0.038986654 | 预期拒绝 |
| exec-errno | `nointerp exec errno` | 0.006080795 | 预期拒绝 |
| foreign-challenge | `wrong batch challenge` | 0.000281055 | 预期拒绝 |
| foreign-peer | `peer credentials` | 0.035628477 | 预期拒绝 |
| foreign-view | `shared offsets or private isolation` | 0.037455636 | 预期拒绝 |
| guest-replay | `supervisor start, nonce or marker` | 0.006000225 | 预期拒绝 |
| hello-exit | `hello static result` | 0.006058077 | 预期拒绝 |
| kernel-exit | `exit status` | 0.031680276 | 预期拒绝 |
| kvm-disabled | `QMP KVM` | 0.000096282 | 预期拒绝 |
| late-observer | `observer after shutdown` | 0.000231087 | 预期拒绝 |
| late-ready | `challenge timing` | 0.001583719 | 预期拒绝 |
| linux-maps | `mapping source /run/os153/lib/libos156xxxxx.so.1` | 0.001471357 | 预期拒绝 |
| linux-power | `missing or unordered: reboot: Power down` | 0.001232974 | 预期拒绝 |
| mapped-file | `mapped library source` | 0.032077306 | 预期拒绝 |
| omit-round | `wrong suite` | 0.000100792 | 预期拒绝 |
| omitted-case | `wrongarch executable` | 0.006067260 | 预期拒绝 |
| over-cleanup | `cleanup timeout` | 0.000086473 | 预期拒绝 |
| over-guest | `incomplete run` | 0.000087610 | 预期拒绝 |
| over-handshake | `incomplete run` | 0.000093850 | 预期拒绝 |
| pl011-replay | `PL011 replay` | 0.005680613 | 预期拒绝 |
| qemu-exit | `incomplete run` | 0.000100730 | 预期拒绝 |
| qmp-id | `QMP reply ID` | 0.000099464 | 预期拒绝 |
| qmp-peer | `QMP peer` | 0.000091691 | 预期拒绝 |
| qmp-presence | `QMP KVM` | 0.000095194 | 预期拒绝 |
| qmp-round | `QMP round` | 0.000106920 | 预期拒绝 |
| raw-exec | `exec syscall` | 0.032032029 | 预期拒绝 |
| raw-exit | `exit syscall` | 0.031954098 | 预期拒绝 |
| raw-mask | `wake counts and masks` | 0.033893714 | 预期拒绝 |
| reuse-pid | `reused pid` | 0.039111139 | 预期拒绝 |
| shutdown | `missing or unordered: shutdown...` | 0.031926308 | 预期拒绝 |
| static-exit | `static exit syscall` | 0.008663503 | 预期拒绝 |
| static-write | `static write syscall` | 0.008954092 | 预期拒绝 |
| stderr-eof | `hello result, stream length or EOF` | 0.006024943 | 预期拒绝 |
| stdout-eof | `hello result, stream length or EOF` | 0.006095625 | 预期拒绝 |
| swapped-drive | `external.img` | 0.009915836 | 预期拒绝 |
| tcg-enabled | `QMP KVM` | 0.000095867 | 预期拒绝 |
| timeout | `failed boot` | 0.000083610 | 预期拒绝 |
| tls-value | `shared-DSO TLS contamination` | 0.008572037 | 预期拒绝 |
| wait-status | `WNOHANG, direct reap or duplicate wait` | 0.008676095 | 预期拒绝 |
| wake-count | `futex wake count or wait return` | 0.008641217 | 预期拒绝 |
| wrong-manifest | `wrong run` | 0.000083946 | 预期拒绝 |

### 文档和工作树检查

变更涉及 8 份 Markdown。doc01（0.086206 秒）把独立工作树内无相邻检出的旧跨仓链接也作为新增链接检查，在 auto-os-distro 的 OS-151.md 停止。doc02（0.131396 秒）完整列出 60 处不可直接解析的旧引用，包括跨仓相对路径和已移动的旧计划。doc03（0.178338 秒）对照 71997c5，逐项确认这些引用已存在、且均不在变更行上。新增或修改行中 77 处相对引用均可解析。共核 328 处可达路径、67 个文档锚点和 22 段 Bash 语法。核 T-01～09、V-01～14、AC-01～07 及 git diff --check。未改无关链接。命令及输出在 P/logs/doc01～03，最终检查脚本为 P/doc_check.py。

### 交接范围

本地实施的测试结论绑定 fff676c、c01 和 full01。独立复审须在本工作树稳定提交上重查调用链、全部补丁和遗留问题，另取新目录等待空闲后重跑完整矩阵与所有反例。未合入、归档、推送或启动复审。未修改系统权限、全局工具、其他仓源码或桌面检出。

下一步优先在复审中复核共享对象的释放和进入内核的边界。通过后再为 K-05 D 核实真实 Counter 的 GNU 闭包、显示和输入依赖，先建 Aunix 窗口对照。E 再衔接 RQHost、事件循环及窗口生命周期。当前不覆盖完整权限、SMP、硬件或功耗，见[兼容性债务](../plans/DEBTS.md#zcore-arm64-156)和 [WFI 债务](../plans/DEBTS.md#zcore-arm64-153)。

<a id="repair01"></a>

## r1 首轮返工 · F-01～F-04

**2026-12-30 · work 通过，待重新独立复审。** 从 [复审退回记录](../reviews/plan-158.md) 对应的 `668a47c1cd46ff407975e3f11d0efb292b6a8d0d` 出发，仍在 Spark 的原实施树、原分支工作。路径准入提交 `76772bb`，统一制备和正式验收的代码提交 `e1946239630b6b78b485cd0890a122b35a4db537`。以下 B 指 `P/repair01`。原 c01、full01、review156-01 与 PLAN-153 原件均保留。上方报告中的“待独立复审”和批次数字是首次实施时的记录。

### 修复依据与撤回对照

1. **F-04 · T-01。** 原实现仅对回退目标检查实际路径。`links-before` 重现已有链接和含 `..` 的路径被误收。现在[旧输入检查](../../experiments/zcore/arm64/check.py)先核原址、父目录与规范形式，再决定是否允许唯一缺项按固定摘要重定位。包内已有的 `musl-gcc` 只接受固定相对目标。未创建链接。以同一份 `P/review156-01/links.py` 重跑，`links-after` 接受合法重定位，拒绝伪摘要、原址链接及父级回退。9 项路径测试通过。四批旧原件共 40 轮按原顺序复算，全部在 10 秒内完成。此处使用 T-01 刚修复的检查代码，后续增量没有再改旧输入或旧复算入口。
2. **F-01 · T-04、T-05。** 旧测试只看到线程成功完成，没有核实栈上的每次内存建议。`B/old-stack.py` 取 full01/cold1 的真实 TLS 子进程 1142，旧的两次 0x66 和两次 4 均返回成功，新断言以 `stack guard advice` 拒绝。补丁 [0013](../../experiments/zcore/arm64/abi/patches/0013-guards.patch) 只在裸 ARM64 上将不支持的 MADV_GUARD_INSTALL 返回 EINVAL。glibc 2.42-100 首次在同一线程和同一 64 KiB 范围执行 mprotect(PROT_NONE)，后续也能先禁用整个栈再开放可写后缀。内核读回每页权限。对独占私有匿名栈的 MADV_DONTNEED 撤销页表映射并核实范围内已提交页归零。[检查器](../../experiments/zcore/arm64/abi/stack_check.py)把两种安装方式、栈地址、clone、释放区间、清零退出和复用逐个关联。dev01 的 tls、threads、futex 单独冷启和 dev01-full 诊断留存原始记录。
3. **F-02 · T-06、T-08。** 原 map、joint 主动解除映射，避开了 GNU 子区和父区的强引用环。新 [lifetime 探针](../../experiments/zcore/arm64/abi/guest/ipc.c)先 fork、重新执行，再建文件。两端独立 open 和 MAP_SHARED，关 fd、去名后子进程写入，正常退出或触发 UDF。父进程 wait 后仍能读回 9111、9112，写到 9211、9212，最后也带着两份映射退出。`k12/kernel.patch` 与 c01 逐字节相同。prelife 能跑完，却不能证明释放。仅加 `B/observe.patch` 后，obs01-lifetime 显示 VMO 1141、1159 在最后回收后仍各有两个强引用。`check-observer` 在 `post-wait references` 拒绝。补丁 [0014](../../experiments/zcore/arm64/abi/patches/0014-exit-vmar.patch) 在线程全部停止后清空根 VMAR，再发布终止通知，两种 wait 都等通知后再取状态。登记表通过弱引用观察，不持有被测对象。dev01-lifetime 中回收后的读数由 `2,2,2,2,2` 变为 `1,1,1,0,0`。后两次观测分别对应最后两个对象。
4. **F-03 · T-09。** 旧复算能配对调用和返回，却漏核了实际返回值、调用者、时间和收尾。[原始事件](../../experiments/zcore/arm64/abi/events.py)与 [IPC 事件](../../experiments/zcore/arm64/abi/ipc_events.py)改按角色核实 exec 的参数指针、路径、环境和轮次，核描述符寿命、映射偏移、线程和排队事件。静态程序保持原字节和 argv，监督器也为它传递本轮环境令牌。dev02-stderr 单独检验了这条路径。[过程检查](../../experiments/zcore/arm64/abi/verify156.py)核实单调时间区间覆盖握手、来宾、清理和摘要，另核准备与总时长。Aunix 要求 os153-native.service 的正式启动和成功停止记录包围监督器运行，并先于系统断电。

### 取证条件、制备与复跑

`B/logs/` 下每条命令有原样参数 `.cmd`、负载 `.load`、代码及工作树状态 `.head`、输出及纳秒 `.time`。`B/gate` 采集整机 uptime、free 和进程列表，`B/record` 分开记录排队和命令。未发现共享租约。T-01 先等前一批外部任务，正式阶段又遇到其他计划的构建和测试。等待期间只并行进行已授权的开发诊断和文档整理，没有干预其他用户或任务。统一制备和正式批次均在空闲采样后启动。其间有外部任务新启动，例如载荷开始后出现 PLAN-1535 构建，Aunix 关机期间有 ace-av 和 lang-1535 作业（见 logs 下的 c02.load、full-during.snapshot）。未中断已启动的串行批次，下一入口再次检查。当前账号已有 KVM 权限，全程未改 ACL。制备前可用盘约 2.3 TiB。

历次准入检查等待合计 725.246 秒，按首次采样至首次空闲采样的墙钟差计算。其余需要等待的入口在首次采样时空闲。

| 入口 | 等待起 | 等待止 | 秒 |
|---|---|---|---:|
| hist-native02 | 2026-12-30T22:59:19.908+08:00 | 2026-12-30T23:05:29.922+08:00 | 370.013 |
| payload | 2026-12-30T23:46:42.790+08:00 | 2026-12-30T23:51:49.482+08:00 | 306.692 |
| c02 | 2026-12-30T23:51:55.910+08:00 | 2026-12-30T23:52:29.283+08:00 | 33.373 |
| unit153 | 2026-12-30T23:52:43.939+08:00 | 2026-12-30T23:52:50.015+08:00 | 6.076 |
| check | 2026-12-30T23:55:46.315+08:00 | 2026-12-30T23:55:55.407+08:00 | 9.092 |

开发中 `B/before` 保留原检查与制备代码和新增 lifetime 输入，`B/before-dev`、`B/diag`、`B/static` 及同名日志记录对照路径。复现旧行为时在独立私有副本按顺序应用 0001～0012 后引入 `B/observe.patch`，以 development 配合 `--suite diagnose --mode kvm --case lifetime`，只用于诊断。正式制备前保留增量树到 `P/src/adapted-dev02`，从 `8de51f4` 重新独立 clone，用固定 Rust nightly-2026-09-01、GCC 15.3.0、glibc 2.42-100、QEMU 8.2.2 和 §3 锁定的输入。清单 c02 采用与前轮相同的 Aunix 基盘和静态原件。A、B 七补丁起点复算一致，C 继承 0008～0012 并增补 0013～0014。全量重放的实际 diff 与隔离索引及 dev02 逐字节相同。T-02、T-03 的首次对照继续保留，T-06、T-07 的回归纳入新十轮。

**制品交叉核对。** 编表时 `rollup01` 额外假设开发版与正式版的所有文件都相同，在监督器摘要处停止。两份监督器以 `-g` 编译，分别把 `payload-dev2` 和 `payload` 的生成头目录写进 .debug_line_str。首个不同字节在文件偏移 26658，位于 .debug_line。`rollup02` 核实源码、生成头、工具链和其余文件一致，两个 PT_LOAD 的文件区间分别为 `[0, 0x4db4)`、`[0x4f00, 0x5008)`，至 0x5008 的字节完全相同。正式批次另核 Aunix vdb 与 zCore SFS 的监督器**全文件**摘要相同，保留原准入标准。汇总脚本两版为 `B/rollup-v1.py`、`B/rollup.py`，成功用时 0.090315502 秒。

| 冻结项 | SHA-256 |
|---|---|
| `payload/manifest.json` | `0f95283a3fbbf7b9ae63be4186960455647d8c511ef3a11c805e305f072d1560` |
| `c02/manifest.json` | `5fa2c95c1407d942fcc1056417b00df7ba04f316d14e0fc7e416eb8519f3b968` |
| `Aunix root.raw` | `99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236` |
| `Aunix payload.ext4` | `bd40a74940d621d78b8e63cbd677b17f7cac9883f87efbafb56fcc6ace4c863f` |
| `c02/kernel.patch` | `f0d6fa334fe080f1a8bfe5a52265374c1c26e0d5368fcd817295de70fd8f34e0` |
| `0013-guards.patch` | `d18c6fbaf738571612cf23ea22dec2d024e5455d04fc7875af63316396bd566a` |
| `0014-exit-vmar.patch` | `30acf9704deda4cda29438865421b891c277c79d52c79508b6791547044c3854` |
| `c02/embedded.img` | `c440d7ea3823141566aaa9d03dd63a787f479e1211b1a247e4a9a1740a73a1ac` |
| `c02/esp.img` | `16227a3bd650ba18b6c2d6f8386fcc4c5233fc3be70a846774b775cf5422cb39` |
| `zCore os` | `d5d861c914f3dc3068c2b9081b47c837a1a577bc90a89052a6b227f7eb04c014` |
| `bin/exit7` | `d503ffe52d478799ee245c1cf79eb3f08d7f0cc27e5553b7303da0a5adc6adf1` |
| `bin/extra` | `550560dec88537e69ab25fbef83d19ba2f9797bdba52b66da8dd6e4a67949a18` |
| `bin/fault` | `d17e55a5967245ee99472e0b637fdcc24ed05a54e197d85afdfbc9da9fdc5380` |
| `bin/hello-ac.elf` | `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d` |
| `bin/stderr` | `9c9987722edfff483a36d8ebb18b2af162cf8162173580dea68d8fe99e2f82f6` |
| `bin/supervise` | `cc2087ea8981a895c9b8b603f112fbb184d573e31f9c2441f32127ae0b3abf1e` |
| `nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1` | `59c7c3632ea58c57300ce9a0aed04afec1b236d0d1609af1b38859b62cc60b08` |
| `nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/libc.so.6` | `d9dd89e0d66017fca3aa229cfe311b5ff819c03a691c844749185d0c07043868` |
| `run/os153/bad/bin/probe` | `d0800121bfce6a9cbf4ef33a395f92c83e190cf6f73220fd2e2e7df726d74bfc` |
| `run/os153/bad/lib/libos156probe.so.1` | `5f2dd3761a16c04c590575cd0bb06131c69050f85280b85fce1c85196b265bb0` |
| `run/os153/bin/nointerp` | `5647c91c86b1a2f527a6a10638bae6cd5009bbc0b290623a44130e6cc1841b18` |
| `run/os153/bin/nolib` | `62312a6df391097a2c9c203800f6595a31e9e511c3f4ff0a97e7d072449318b3` |
| `run/os153/bin/probe` | `fbd2ed7ca98889eebb67e270a555f91f76ad83fc7b1214056ee04c8e55228181` |
| `run/os153/bin/wrongarch` | `00b6163db0c44d8d7b0139f0e7f83578522ac6a58391e06cd03ed852af08351c` |
| `run/os153/lib/libos156probe.so.1` | `40aa54543348156592ed07f34f1f5061186e75ce59e0bb6e98273272604fb3c0` |

命令模板见[复跑说明](../../experiments/zcore/arm64/abi/README.md)。本批 `B/official` 和 `B/offline02` 逐项等空闲并要求实施树干净，具体参数见对应日志。复跑时另取输出名，保留来源批次，禁止覆盖原件。制备命令只负责显式编译及冻结，正式运行与离线检查都不编译。每个离线命令外层用 `timeout 9.94s`，连同启动和退出按 10.000 秒核实。开发、正式和离线结果各自记录。

### 逐项验收

| 验收 | 新批实测及对应拒绝 |
|---|---|
| AC-01 · V-01、V-02、V-14 | 固定 A、B 与 GNU 闭包，核对两盘程序、加载器及库。4 项输入变异按目标拒绝。每次使用独立 QMP、进程和盘副本，重新拆分 PL011，复算原件和未变副本均通过 |
| AC-02 · V-02 | GNU 直接装载，入口、栈、辅助向量、构造、BSS、动态映射与原始调用吻合。缺解释器 ENOENT，错架构 ENOEXEC，拒绝后原 CLOEXEC 文件仍可用。缺库由 ld.so 拒绝，退出 127 |
| AC-03 · V-03～05 | 正确 TLS 隔离，坏库串值被发现。无效 clone、tryjoin 忙、join 值和 TID 清零通过。普通和掩码唤醒、空唤醒、错值、非法掩码及相对和绝对超时符合预期。新增线程栈核验见下 |
| AC-04 · V-06、V-07 | WNOHANG 两路、定向等待、退出 7、信号 4、再次回收 ECHILD、托管开关及三代父子关系一致，回收孙进程状态 2304 |
| AC-05 · V-08、V-12 | Unix 双向凭据和 UID/GID 1000 对照成立。拒绝回升权限、重复 bind 和异身份握手，能按同身份重连并在原实例退出后接管 |
| AC-06 · V-09～12 | fd 传递后可读写，偏移共享，坏 fd、截断、断开、CLOEXEC 与引用回滚符合预期。按名、按传入 fd 和第二页共享，私有写隔离，超长拒绝。dup、关一份、解锁、持有者退出、EOF、重建连接和锁接管均通过。主动解除与 lifetime 两种自动清理路径均通过 |
| AC-07 · V-13、V-14 | 五轮完整引导各执行原 hello，stdout 恰为 `48656c6c6f2c20776f726c64210a` 共 14 字节，stderr 空、双 EOF、状态 0。另五轮实际 KVM 分别核错外盘仍取内嵌标记、尾随 00、stderr 48、退出 7 原始 1792、UDF 信号 4。所有轮次均自然退出 |

**离线首错与重试。** 首次 `controls` 在 61 个证据变异后中断。构造 joint EOF 反例时，fork 行尾模式缺少多行标志，错误地从整份内核串口找到了 0 个子进程。实际为 1732→1759、1787，后者 nr=63 返回 0。提交 `29356062a3c1ebeadbe6fd3e19150e214941de70` 只给 [repair_controls.py](../../experiments/zcore/arm64/abi/repair_controls.py) 这条定位表达式补 `re.M`。它不在制备、来宾或正式检查器的调用链内。内核、载荷、冻结清单、十轮运行代码及接受与拒绝判据完全未变。保留 `B/controls` 和错误栈，待空闲后用 `controls02` 从头重跑所有输入和证据变异。完整实机十轮此前已经一次通过，未发生引导中断、跳轮或补轮。下表汇总成功反例命令的逐项时间，第一次的分项留在原目录同名 JSON。

逐轮从实际 QMP 回复核实 present=true，Aunix 及 8 轮 zCore KVM 均 enabled=true，reference 的 TCG 为 false。十个 QEMU PID 互异且与各自 QMP 对端一致，执行区间无重叠，返回 0。Aunix 基盘前后摘要一致，服务成功停止并完成系统断电。zCore 均核实 GICv2、UEFI、内嵌 SFS、真实睡眠和定时唤醒、首进程退出与 shutdown。原始记录位于 `B/full/<轮次>/` 下的 process.json、serial.log、qemu.log 以及 zCore 的 serial.raw、kernel.log。

| zCore | 0x66 返回 EINVAL | 保护段 | 释放 | 正常 / UDF / 父 PID | 两个 VMO | 依时序的强引用数 |
|---|---:|---:|---:|---|---|---|
| reference | 4 | 7 | 8 | 1844 / 1871 / 1815 | 1899 / 1920 | 1,1,1,0,0 |
| cold1 | 4 | 7 | 8 | 1844 / 1872 / 1815 | 1902 / 1920 | 1,1,1,0,0 |
| cold2 | 4 | 7 | 8 | 1844 / 1872 / 1815 | 1902 / 1920 | 1,1,1,0,0 |
| cold3 | 4 | 7 | 8 | 1844 / 1872 / 1815 | 1902 / 1920 | 1,1,1,0,0 |

保留原有 51 个证据变异及其拒绝原因，新增 29 项。首轮复审误收的 13 项全部按目标拒绝，另保留已知负控和静态轮挑战对照。F-01 增补 8 种栈证据变化，F-02 增补 6 种过早释放及泄漏对照。跨批样本取自 `P/full01/cold2`（批次 `807f35b208fc77fef4f0ba7f47aee5f9`），将 nointerp 的 fork 至 wait 全段移入本批 cold1 的隔离副本。重算通道、原始串口和日志摘要后，整批以 `exec challenge` 拒绝。变异偏移、复原、来源与索引见 `B/controls02/`，原件及未变隔离副本完整复算通过。

### 修复后正式十轮计时

批次 `4101f59df751e2a0e4770e7f2c56e39b`，`full/suite.json` 的索引 SHA-256 为 `b9f815c080d96f7b7e3cf9b80f38c815a138dd7948d1839328c36ba9fc7e15c3`。运行命令 `full` 含每轮复核，墙钟 175.973985298 秒。

下表单位为秒。QMP 握手上限 10，来宾上限分别为 Aunix KVM 180、zCore TCG 60、zCore KVM 30，清理上限 5。各阶段独立判定。关机取观察到监督器结束至 QEMU 退出的时长，已计入来宾。

| 目录 | 模式 | QEMU PID | 准备 | QMP | 来宾 | 其中关机 | 清理 | 摘要复核 | 整轮 | 分段计时 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| linux | aunix | 3809420 | 5.555808 | 0.234165 | 98.786192 | 91.306071 | 0.000010 | 5.690078 | 110.266318 | 限内 |
| reference | tcg | 3822645 | 0.073201 | 0.047947 | 13.481182 | 0.015536 | 0.000009 | 0.006861 | 13.609259 | 限内 |
| cold1 | kvm | 3823203 | 0.074408 | 0.047161 | 11.244522 | 0.015429 | 0.000013 | 0.011644 | 11.377827 | 限内 |
| cold2 | kvm | 3824206 | 0.067090 | 0.047594 | 11.271955 | 0.003176 | 0.000009 | 0.006915 | 11.393611 | 限内 |
| cold3 | kvm | 3824756 | 0.070807 | 0.048622 | 11.374552 | 0.015503 | 0.000012 | 0.011370 | 11.505437 | 限内 |
| wrong-disk | kvm | 3825180 | 0.067478 | 0.046973 | 3.110639 | 0.007296 | 0.000029 | 0.003207 | 3.228389 | 限内 |
| extra | kvm | 3825905 | 0.071040 | 0.046614 | 3.144245 | 0.007257 | 0.000009 | 0.001846 | 3.263810 | 限内 |
| stderr | kvm | 3826410 | 0.069424 | 0.047010 | 3.262066 | 0.007277 | 0.000012 | 0.003163 | 3.381760 | 限内 |
| exit7 | kvm | 3827027 | 0.073779 | 0.047321 | 3.214062 | 0.007320 | 0.000015 | 0.003091 | 3.338339 | 限内 |
| fault | kvm | 3827728 | 0.067713 | 0.046916 | 3.214293 | 0.007290 | 0.000013 | 0.003269 | 3.332282 | 限内 |

### 完整引导内的 17 个场景

各轮列出监督器实际回收的子进程 PID。末列依次为 reference、cold1、cold2、cold3 各自从 fork 到 OS153_WAIT 的内核时钟差，单位为秒。Aunix 无逐场景时钟。

| 场景 | linux | reference | cold1 | cold2 | cold3 | zCore 四轮用时 |
| --- | --- | --- | --- | --- | --- | --- |
| hello | 784 | 1054 | 1054 | 1054 | 1054 | 0.059612 / 0.029975 / 0.030301 / 0.029945 |
| load | 785 | 1069 | 1069 | 1069 | 1069 | 0.202233 / 0.173336 / 0.167117 / 0.168236 |
| nointerp | 786 | 1099 | 1099 | 1099 | 1099 | 0.050257 / 0.071330 / 0.068236 / 0.069408 |
| wrongarch | 787 | 1112 | 1112 | 1112 | 1112 | 0.040907 / 0.070667 / 0.068607 / 0.068752 |
| nolib | 788 | 1125 | 1125 | 1125 | 1125 | 0.076367 / 0.085453 / 0.085583 / 0.083546 |
| tls | 789 | 1142 | 1142 | 1142 | 1142 | 0.714056 / 0.405470 / 0.407705 / 0.396591 |
| badtls | 792 | 1178 | 1178 | 1178 | 1178 | 0.709685 / 0.413810 / 0.402340 / 0.410401 |
| threads | 795 | 1215 | 1215 | 1215 | 1215 | 0.692763 / 0.359841 / 0.364030 / 0.352114 |
| futex | 798 | 1257 | 1257 | 1257 | 1257 | 0.500200 / 0.365251 / 0.366121 / 0.357521 |
| wait | 801 | 1292 | 1292 | 1292 | 1292 | 0.477756 / 0.347378 / 0.353217 / 0.341138 |
| adopt | 813 | 1383 | 1383 | 1383 | 1383 | 0.335768 / 0.295782 / 0.295398 / 0.290956 |
| uds | 816 | 1447 | 1447 | 1447 | 1447 | 0.665756 / 0.607251 / 0.602893 / 0.617077 |
| rights | 819 | 1533 | 1533 | 1533 | 1533 | 0.762961 / 0.755973 / 0.740043 / 0.753192 |
| map | 821 | 1607 | 1607 | 1607 | 1607 | 0.429601 / 0.428574 / 0.440414 / 0.430283 |
| lock | 823 | 1663 | 1663 | 1663 | 1663 | 0.500793 / 0.468805 / 0.477970 / 0.461751 |
| joint | 826 | 1732 | 1732 | 1732 | 1732 | 0.674371 / 0.771778 / 0.778311 / 0.776840 |
| lifetime | 829 | 1815 | 1815 | 1815 | 1815 | 0.906996 / 0.849455 / 0.861998 / 0.837093 |

### 其他整机命令的已记录阶段

按命令标识和轮次查找。分段计时仅表示用时，开发诊断的探针结论另记。

| 命令及轮次 | 模式 | QEMU PID | 准备 | QMP | 来宾 | 其中关机 | 清理 | 摘要复核 | 整轮 | 分段计时 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dev-prelife/lifetime | kvm | 3517089 | 0.069534 | 0.046022 | 4.600674 | 0.063738 | 0.000013 | 0.004323 | 4.720646 | 限内 |
| obs01-lifetime/lifetime | kvm | 3520109 | 0.073228 | 0.047106 | 4.760881 | 0.063928 | 0.000013 | 0.004508 | 4.885813 | 限内 |
| dev01-lifetime/lifetime | kvm | 3523628 | 0.078155 | 0.063354 | 4.816487 | 0.031579 | 0.000013 | 0.004608 | 4.962703 | 限内 |
| dev01-tls/tls | kvm | 3524501 | 0.080519 | 0.048457 | 3.568681 | 0.015411 | 0.000013 | 0.004133 | 3.701880 | 限内 |
| dev01-threads/threads | kvm | 3524851 | 0.075283 | 0.046727 | 3.731781 | 0.007351 | 0.000013 | 0.004098 | 3.857990 | 限内 |
| dev01-futex/futex | kvm | 3525126 | 0.075834 | 0.046488 | 3.565841 | 0.015551 | 0.000010 | 0.002580 | 3.690809 | 限内 |
| dev01-full/full | kvm | 3659667 | 0.079789 | 0.046134 | 9.790973 | 0.031518 | 0.000029 | 0.013944 | 9.931005 | 限内 |
| dev02-stderr/stderr | kvm | 3733095 | 0.078251 | 0.055650 | 3.349713 | 0.015525 | 0.000012 | 0.003599 | 3.487303 | 限内 |

### 包装命令墙钟

按启动先后列出 logs 下的 .time，参数见同名 .cmd。计时含命令启动、准备、子进程、断言与清理，不含启动前等待空闲。普通离线命令限 10.000 秒。退出码另列，保留此前失败记录。

| 命令标识 | 类别 | 退出码 | 墙钟秒 | 计时规则 |
| --- | --- | --- | --- | --- |
| links-before | 离线 | 1 | 0.064753776 | 限内 |
| links-after | 离线 | 0 | 0.067021063 | 限内 |
| path-tests | 离线 | 0 | 0.056646380 | 限内 |
| dev-payload | 制备 | 0 | 14.407401259 | — |
| dev-k12 | 制备 | 0 | 4.116490629 | — |
| dev-prelife | 整机 | 0 | 5.304591848 | 分阶段 |
| obs01 | 制备 | 0 | 3.113250907 | — |
| obs01-lifetime | 整机 | 0 | 5.480668334 | 分阶段 |
| dev01 | 制备 | 0 | 3.662991326 | — |
| dev01-lifetime | 整机 | 0 | 5.594622156 | 分阶段 |
| dev01-tls | 整机 | 0 | 4.356951238 | 分阶段 |
| dev01-threads | 整机 | 0 | 4.462944687 | 分阶段 |
| dev01-futex | 整机 | 0 | 4.318989405 | 分阶段 |
| hist-native02 | 离线 | 0 | 9.709950767 | 限内 |
| hist-review153-01 | 离线 | 0 | 7.173469002 | 限内 |
| hist-review153-02 | 离线 | 0 | 6.544594025 | 限内 |
| hist-delivery153 | 离线 | 0 | 6.571851841 | 限内 |
| dev01-full | 整机 | 0 | 10.670620633 | 分阶段 |
| check-dev01 | 离线 | 0 | 0.747601481 | 限内 |
| check-observer | 离线 | 1 | 0.863494583 | 限内 |
| old-stack | 离线 | 0 | 0.057793657 | 限内 |
| dev-payload2 | 制备 | 0 | 13.197189275 | — |
| dev02 | 制备 | 0 | 2.797199083 | — |
| dev02-stderr | 整机 | 0 | 4.112909371 | 分阶段 |
| check-dev02 | 离线 | 0 | 0.696177534 | 限内 |
| payload | 制备 | 0 | 6.352522676 | — |
| c02 | 制备 | 0 | 14.595213203 | — |
| unit153 | 离线 | 0 | 0.076553845 | 限内 |
| unit156 | 离线 | 0 | 0.093046777 | 限内 |
| full | 整机 | 0 | 175.973985298 | 分阶段 |
| check | 离线 | 0 | 1.197072949 | 限内 |
| controls | 离线 | 1 | 3.197807944 | 限内 |
| controls02 | 离线 | 0 | 4.112352727 | 限内 |
| summary | 离线 | 0 | 0.041729053 | 限内 |
| rollup01 | 离线 | 1 | 0.077175723 | 限内 |
| rollup02 | 离线 | 0 | 0.090315502 | 限内 |

### 离线逐项计时

单测 13 项，输入反例 4 项，证据反例 80 项。证据索引 `6795142eecfbe6b60a5ccda3faa9415af5bfe6f6dfa803630693128e66da895d`。单项记录取自 `logs/unit156`、`controls02/inputs.json` 与 `controls02/results.json`。共同准备与清理计入 `unit156`、`controls02` 各自的命令墙钟。

| 类别 | 项目 | 检查目标或实际拒绝理由 | 秒 | 结果 |
| --- | --- | --- | --- | --- |
| 单测 | AbiOracle.test_interleaved_calls | 按线程配对，拒绝进程串线、缺失及重叠 | 0.000334047 | 通过 |
| 单测 | Capture.test_runtime_fault | 区分缺库、内核 panic 和 LibOS | 0.011905332 | 通过 |
| 单测 | Capture.test_uart_binary | 保留串口二进制数据 | 0.000044528 | 通过 |
| 单测 | Capture.test_uart_fragments | 拆帧并拒绝非法嵌套 | 0.018245676 | 通过 |
| 单测 | Historical.test_changed_byte | 拒绝单字节替换 | 0.000623902 | 通过 |
| 单测 | Historical.test_digest | 拒绝错误摘要 | 0.000079920 | 通过 |
| 单测 | Historical.test_missing_under_link | 拒绝父目录为链接的缺失路径 | 0.000052096 | 通过 |
| 单测 | Historical.test_no_basename_fallback | 拒绝不同目录的同名文件 | 0.000085647 | 通过 |
| 单测 | Historical.test_noncanonical | 拒绝非规范路径 | 0.000049392 | 通过 |
| 单测 | Historical.test_only_packaged_musl_target | 拒绝非发行包约定的 musl 链接目标 | 0.000128960 | 通过 |
| 单测 | Historical.test_original_link | 拒绝原位置的有效链接和悬空链接 | 0.000220719 | 通过 |
| 单测 | Historical.test_pinned | 允许固定历史路径按原摘要重定位 | 0.000159695 | 通过 |
| 单测 | Historical.test_relocation_link | 拒绝指向链接的重定位目标 | 0.000151808 | 通过 |
| 输入 | architecture | `EM_AARCH64` | 0.010413670 | 预期拒绝 |
| 输入 | missing-dependency | `guest closure` | 0.057826884 | 预期拒绝 |
| 输入 | old-sfs | `embedded SFS files` | 0.008643306 | 预期拒绝 |
| 输入 | same-name-library | `dependency/TLS /run/os153/lib/libos156probe.so.1` | 0.014507473 | 预期拒绝 |
| 证据 | adopt-parent | `getppid` | 0.038570551 | 预期拒绝 |
| 证据 | ancillary-byte | `ancillary delivery` | 0.040639908 | 预期拒绝 |
| 证据 | backing-file | `wrong qcow2 backing` | 0.000750517 | 预期拒绝 |
| 证据 | base-change | `Aunix base` | 0.000850501 | 预期拒绝 |
| 证据 | conflicting-exit | `exit status` | 0.034672763 | 预期拒绝 |
| 证据 | cross-batch | `wrong batch` | 0.000273056 | 预期拒绝 |
| 证据 | digest-overrun | `digest timing` | 0.000304610 | 预期拒绝 |
| 证据 | discard-false-success | `stack DECOMMIT proof` | 0.038068389 | 预期拒绝 |
| 证据 | discard-range | `stack discard range` | 0.038128388 | 预期拒绝 |
| 证据 | discard-reuse | `stack DECOMMIT proof` | 0.037932868 | 预期拒绝 |
| 证据 | dup | `lock duplicate` | 0.042345248 | 预期拒绝 |
| 证据 | duplicate-case | `load executable` | 0.006485901 | 预期拒绝 |
| 证据 | duplicate-end | `extra supervisor records` | 0.006830110 | 预期拒绝 |
| 证据 | duplicate-round | `wrong suite` | 0.000075328 | 预期拒绝 |
| 证据 | early-takeover | `lock timeline` | 0.043252678 | 预期拒绝 |
| 证据 | eof | `joint stream` | 0.043188293 | 预期拒绝 |
| 证据 | exec-errno | `nointerp exec errno` | 0.006521996 | 预期拒绝 |
| 证据 | exec-fd | `failed exec descriptor` | 0.034921741 | 预期拒绝 |
| 证据 | exit-fatal-early | `post-wait references` | 0.044680722 | 预期拒绝 |
| 证据 | exit-fatal-last | `post-wait references` | 0.044761393 | 预期拒绝 |
| 证据 | exit-fatal-leak | `post-wait references` | 0.044790387 | 预期拒绝 |
| 证据 | exit-normal-early | `post-wait references` | 0.044775250 | 预期拒绝 |
| 证据 | exit-normal-last | `post-wait references` | 0.044732898 | 预期拒绝 |
| 证据 | exit-normal-leak | `post-wait references` | 0.044752768 | 预期拒绝 |
| 证据 | foreign-challenge | `wrong batch challenge` | 0.000292242 | 预期拒绝 |
| 证据 | foreign-peer | `peer credentials` | 0.039496221 | 预期拒绝 |
| 证据 | foreign-view | `shared offsets or private isolation` | 0.041694988 | 预期拒绝 |
| 证据 | guard-false-success | `stack guard advice` | 0.038107237 | 预期拒绝 |
| 证据 | guard-missing | `stack guard fallback` | 0.038012388 | 预期拒绝 |
| 证据 | guard-no-proof | `stack GUARD proof` | 0.037805363 | 预期拒绝 |
| 证据 | guard-pages | `stack GUARD proof` | 0.037978676 | 预期拒绝 |
| 证据 | guard-range | `stack guard mprotect` | 0.038047028 | 预期拒绝 |
| 证据 | guest-replay | `supervisor start, nonce or marker` | 0.006654956 | 预期拒绝 |
| 证据 | hello-exit | `hello static result` | 0.006476284 | 预期拒绝 |
| 证据 | kernel-exit | `exit status` | 0.034603721 | 预期拒绝 |
| 证据 | known-negative | `exec syscall` | 0.034534697 | 预期拒绝 |
| 证据 | kvm-disabled | `QMP KVM` | 0.000098337 | 预期拒绝 |
| 证据 | late-observer | `observer after shutdown` | 0.000242226 | 预期拒绝 |
| 证据 | late-ready | `challenge timing` | 0.001618571 | 预期拒绝 |
| 证据 | linux-maps | `mapping source /run/os153/lib/libos156xxxxx.so.1` | 0.002082574 | 预期拒绝 |
| 证据 | linux-power | `missing or unordered: reboot: Power down` | 0.001229704 | 预期拒绝 |
| 证据 | map-fd | `file mmap syscall` | 0.034976062 | 预期拒绝 |
| 证据 | mapped-file | `mapped library source` | 0.035606706 | 预期拒绝 |
| 证据 | offset | `sender shared offset` | 0.040854325 | 预期拒绝 |
| 证据 | omit-round | `wrong suite` | 0.000110769 | 预期拒绝 |
| 证据 | omitted-case | `wrongarch executable` | 0.006502988 | 预期拒绝 |
| 证据 | one-ns | `monotonic interval` | 0.005751191 | 预期拒绝 |
| 证据 | over-cleanup | `cleanup timeout` | 0.000088241 | 预期拒绝 |
| 证据 | over-guest | `incomplete run` | 0.000090624 | 预期拒绝 |
| 证据 | over-handshake | `incomplete run` | 0.000097265 | 预期拒绝 |
| 证据 | page | `view mapping` | 0.041619211 | 预期拒绝 |
| 证据 | pl011-replay | `PL011 replay` | 0.006229178 | 预期拒绝 |
| 证据 | prctl | `subreaper calls` | 0.038644006 | 预期拒绝 |
| 证据 | qemu-exit | `incomplete run` | 0.000098704 | 预期拒绝 |
| 证据 | qmp-id | `QMP reply ID` | 0.000101999 | 预期拒绝 |
| 证据 | qmp-peer | `QMP peer` | 0.000134705 | 预期拒绝 |
| 证据 | qmp-presence | `QMP KVM` | 0.000099729 | 预期拒绝 |
| 证据 | qmp-round | `QMP round` | 0.000107232 | 预期拒绝 |
| 证据 | queue | `timeout queue` | 0.037578416 | 预期拒绝 |
| 证据 | raw-exec | `exec syscall` | 0.035079006 | 预期拒绝 |
| 证据 | raw-exit | `exit syscall` | 0.034505529 | 预期拒绝 |
| 证据 | raw-mask | `wake counts and masks` | 0.037512111 | 预期拒绝 |
| 证据 | reuse-pid | `reused pid` | 0.044452094 | 预期拒绝 |
| 证据 | service | `Aunix service` | 0.001719947 | 预期拒绝 |
| 证据 | shutdown | `missing or unordered: shutdown...` | 0.034294887 | 预期拒绝 |
| 证据 | splice | `exec challenge` | 0.084582991 | 预期拒绝 |
| 证据 | static-exit | `static exit syscall` | 0.008862445 | 预期拒绝 |
| 证据 | static-token | `exec challenge` | 0.008797996 | 预期拒绝 |
| 证据 | static-write | `static write syscall` | 0.008811227 | 预期拒绝 |
| 证据 | stderr-eof | `hello result, stream length or EOF` | 0.006539579 | 预期拒绝 |
| 证据 | stdout-eof | `hello result, stream length or EOF` | 0.006581901 | 预期拒绝 |
| 证据 | swapped-drive | `external.img` | 0.010006964 | 预期拒绝 |
| 证据 | tcg-enabled | `QMP KVM` | 0.000099200 | 预期拒绝 |
| 证据 | tid | `gettid actor` | 0.036904586 | 预期拒绝 |
| 证据 | timeout | `failed boot` | 0.000086624 | 预期拒绝 |
| 证据 | tls-value | `shared-DSO TLS contamination` | 0.009225982 | 预期拒绝 |
| 证据 | wait-status | `WNOHANG, direct reap or duplicate wait` | 0.009261855 | 预期拒绝 |
| 证据 | wake-count | `futex wake count or wait return` | 0.009273536 | 预期拒绝 |
| 证据 | write | `static write syscall` | 0.034701772 | 预期拒绝 |
| 证据 | wrong-manifest | `wrong run` | 0.000086576 | 预期拒绝 |

### 交接与限制

阶段证据绑定 `e194623` 与离线反例定位补正 `2935606`。本轮只改本仓实施树和本计划私有目录，未改其他检出。正式数据位于 `B/full`，十轮索引为 `B/summary.json`，输入和证据反例在 `B/controls02`。重新复算时从实施树根运行，使用新建输出目录并保存墙钟。下例的 P、D 与复跑说明一致。实机代码标识另存于 `B/boot-code`，离线修正提交见 `B/code`。

```bash
B="$P/repair01"
M="$B/c02/manifest.json"
timeout 9.94s python3 -B "$D/check.py" --manifest "$M" --run "$B/full"
timeout 9.94s python3 -B "$D/controls.py" --manifest "$M" --run "$B/full" \
  --foreign "$P/full01" --out "$P/fresh-offline01"
```

本轮文档检查 `docs01` 用时 0.142472913 秒。对照 668a47c 检查 7 份 Markdown、345 处可达引用、76 个锚点及 15 段 Bash 语法，50 处新增或改行引用均可解析。60 处旧引用仍无法从独立实施树直接解析，均未改动。计划 r1 的 §5、§6.1、§7、§10 与退回时一致，原独立复审报告不变。补记后用同一命令再核，记录见 `B/logs/docs02.time`。

下一步由独立复审者在本实施树最终提交上复核两份增量及既有补丁、退出对象和跨批拒绝证据，另用新目录等空闲后重跑。保留 [OS153-INVENTORY-PATH](../plans/DEBTS.md#os153-inventory-path)、[受测 ABI 范围](../plans/DEBTS.md#zcore-arm64-156)和 [WFI](../plans/DEBTS.md#zcore-arm64-153) 的待办。没有验证 SMP、任意 madvise、完整权限、通用文件写回、Counter 或 RQ 窗口。无规范增量。

截至本次核对，远端跟踪引用 `origin/main@c852d9b` 已归档另一份 ACS-15 同号计划，且占用 `docs/reports/plan-156.md`。合入前须协调编号和报告路径，再核主线组合、子模块和落地主检出。保持本次 r1 及证据身份，未合入、归档或推送。

<a id="repair02"></a>

## r1 二轮有界返工 · F-05

**2026-12-31 · work 通过，交独立第三轮终审。** 自[二审退回提交](../reviews/plan-158.md#review-02) `d2eba7eb7a10dbf50b20cdd3080051e9f9373db9` 出发，仅修复 T-09 的 F-05（代码提交 `b887472a35e025dc42c19f654f6834409e83f6f7`），内核补丁（0001～0014）、载荷与冻结清单 `P/repair01/c02/manifest.json` 完全未变。证据根 `P/repair02`。

| 发现 | 违反不变量 | 适用路径 | 修复与永久单测 | 当前结果 |
|---|---|---|---|---|
| F-05 | Aunix 停服记录校验须接受 systemd 合法行首 VT/OSC 3008 复位控制，仍拒绝 `Failed!`、非控制文本或乱序 | `verify156.py::service` 与 Aunix 串口校验 | 仅剥离行首完整 VT/OSC（CSI、OSC 104、OSC 3008、ESC 7/8）与行内 SGR；`test_zcore_arm64_abi.py` 新增 `AbiOracle.test_aunix_service_vt_prefix`（`0.000400 s`） | 通过，复算 `P/review156-02/full/linux` 通过 |

| `P/repair02/logs` 标识 | 覆盖范围 | 退出码 | 墙钟秒 | 结论 |
|---|---|---:|---:|---|
| `unit153` | `tests/test_zcore_arm64.py`（51/51） | 0 | 0.079279 | 通过（≤10s） |
| `unit156` | `tests/test_zcore_arm64_abi.py`（14/14，含新增 F-05 单测 `0.000400s`） | 0 | 0.110260 | 通过（≤10s） |
| `replay-f05-aunix` | 复算此前触发 F-05 的 `P/review156-02/full/linux`（17/17 场景、PID 838564） | 0 | 0.071611 | 通过（≤10s） |
| `check-repair01` | 复算冻结批次 `P/repair01/full`（10/10） | 0 | 1.770308 | 通过（≤10s） |
| `controls-repair01` | 复算 `P/repair01/full`（`--foreign P/full01`）4 输入 + 80 证据变异（含 `service` 负控） | 0 | 4.357273 | 通过（≤10s） |

下一步由独立新上下文执行第三轮终审，并在全新目录完成连续十轮整机冷启动矩阵与跨批离线反例。

<a id="delivery"></a>

## 合入、编号协调与归档复验

- **独立三审通过**：独立只读子代理（`b99191bf-ca04-441d-99a6-1e06885cae2b`）于 `P/review156-03` 完成第三轮独立终审（[三审报告](../reviews/plan-158.md#review-03)），签发 `pass`。批次 `3cfc12855280094ca9c2c8148222ffac` 全十轮冷启动 `196.597 s`（Aunix `112.226 s`、TCG `28.794 s`、KVM 三连 `13.214/12.138/11.441 s`、五轮静态负控 `3.385～3.541 s`），14 份补丁干净重放 `1.205 s`，单测 `51/51 + 14/14`，复算 `2.073 s`，跨批反例 4+80 项（`--foreign P/repair01/full`）`4.060 s`，原始审计 `0.648 s`，整机空闲等待 `6671.856 s` 另记。
- **编号与路径协调**：因 `origin/main@c852d9b` 已将 ACS-15 归档为 `docs/plans/archive/156-acs15-install-and-lookup-brick-closeout.md` 与 `docs/reports/plan-156.md` 并将 `.next-id` 置为 `158`（且 `e140f88` 已占 `PLAN-157`），本计划在变基合入 `origin/main@e140f88` 时协调为唯一归档编号 **PLAN-158**（`docs/plans/archive/158-spark-zcore-arm64-linux-abi.md`、`docs/reports/plan-158.md`、`docs/reviews/plan-158.md`，`.next-id` 推进至 `159`）。ACS-15 原件零改动；代码标记 `OS156_*`、分支历史与私有证据根 `P=~/autostack/plan-artifacts/plan-156/auto-os` 保持原样。
- **变基等价性与落地**：变基前 26 个提交（`5bdeb87..33ac2b5`）归档至 `P/landing156/pre-rebase.bundle`（SHA-256 `1a5ad0b2811f411fb4f3dd89df0605cc1d933695e3b4af2bdfae2f8a902f0720`，`git bundle verify` 通过）。重放至 `0f39586` 后交付提交为 `a55d368f555da7c38edde91b341ae67291e6a261`（关键映射：`539d1c3 -> 0d2b0ef`、`cafc041 -> c0f3a35`、`33ac2b5 -> a55d368`），`experiments/` 与 `tests/` 相对 `33ac2b5` 逐字节一致。变基后复跑 `unit153`（51/51，`0.082 s`）、`unit156`（14/14，`0.097 s`）、`check.py` 对 `review156-03/full`（`2.142 s`）与 `repair01/full`（`1.876 s`）均通过。
- **主检出子模块体检**：在 `~/autostack/spark-k05/auto-os` 快进合入 `a55d368` 并同步 `origin/main` 推进的 `apps/auto-acs-studio` 与 `apps/auto-os-config` 子模块后，`bash scripts/check-app-submodules.sh` 通过（`31/31 healthy`，`0.464 s`）。`scripts/verify-app-links.py --metadata-only` 报 `apps/auto-os-config` 与 `apps.pins.json` 不一致，核实为 `origin/main@e140f88` 既有主线漂移，本计划未改动 `apps.pins.json` 或任何 app 子模块。无 SD 增量。
- **归档、受控清理与清理后复算**：归档提交 `c6873cee60580e6bafce6328c52a46f9293e77eb`。核实祖先关系、工作树清洁（含忽略项）及零符号链接扫描后，移除 `.wt/os-156/auto-os`、空组 `.wt/os-156` 与本地分支 `plan-156-dev`，并在 `plan-artifacts/.retention/policy.json` 将 `plan-156/auto-os` 登记为 `held`（`OS-156-ABI-HOLD`）。清理后于主检出 `~/autostack/spark-k05/auto-os` 完成复算：`unit153` 51/51（`0.095 s`）、`unit156` 14/14（`0.125 s`）、`check.py` 复算 `review156-03/full`（`1.320 s`）与 `repair01/full`（`1.246 s`）均为 10/10，四批 PLAN-153 历史原件 40/40（`native02` 首次冷读 `9.945 s` 保护超时保留，重试 `8.797 s`；其余三批 `7.344 / 7.233 / 7.294 s`；等待 PLAN-1533 约 `176 s` 另记），[OS153-INVENTORY-PATH](../plans/DEBTS.md#os153-inventory-path) 关闭。[zcore-arm64-156](../plans/DEBTS.md#zcore-arm64-156) 与 [zcore-arm64-153](../plans/DEBTS.md#zcore-arm64-153) 继续保留 `open`。
