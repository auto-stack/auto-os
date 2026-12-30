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
