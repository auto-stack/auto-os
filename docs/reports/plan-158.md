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
