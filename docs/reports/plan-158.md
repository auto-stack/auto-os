# PLAN-156 r1 · Spark ARM64 GNU 与进程通信执行记录

[计划](../plans/156-spark-zcore-arm64-linux-abi.md) · [K-05 C](../roadmaps/autoos-kernel-ports.md#k-05)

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
