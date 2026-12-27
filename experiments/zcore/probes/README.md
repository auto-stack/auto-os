# PLAN-142 · x86_64 Linux 接口探针

[`probe.c`](probe.c) 只使用 Linux ABI 头文件和原始系统调用。入口从初始栈读取参数，代码和数据按 PC 相对寻址。这样在检查固定地址 ET_EXEC 装载问题时，仍可独立观察内核接口。原生应用的验收使用[计划](../../../docs/plans/archive/142-zcore-x86-64-native-counter.md)中冻结的原件。

## 单独制备

在 Linux x86_64 的专用构建目录执行。将 `OS` 与 `Z` 指向实施检出和隔离的 zCore 源码目录。准备步骤和运行步骤分开计时。调试信息包含构建路径，跨机比较时请用同一个二进制文件。

```bash
cp "$OS/experiments/zcore/probes/probe.c" ./probe.c
gcc -std=c11 -Og -g -Wall -Wextra -Werror -ffreestanding -fno-stack-protector \
  -fPIE -nostdlib -static -Wl,--build-id=none probe.c -o probe
sha256sum probe.c probe
readelf -rlW probe
nm -u probe
install -Dm755 probe "$Z/rootfs/x86_64/bin/probe"
```

装盘前确认没有 PT_INTERP、未定义符号和待处理重定位。安装后在隔离的 zCore 根目录用 `cargo image --arch x86_64` 重新生成 SFS。选同一件 ELF 做 Linux 对照。使用[引导脚本](../boot.sh)时设置并导出 `Z`、`KERNEL`、`IMAGE`，将 `OUT` 指向已有的绝对路径，每轮使用新的子目录。

```bash
timeout 5 ./probe pair
timeout 5 ./probe rights
# zCore 每次使用一个选择器
bash "$OS/experiments/zcore/boot.sh" "$OUT/pair" '/bin/probe?pair'
bash "$OS/experiments/zcore/boot.sh" "$OUT/rights" '/bin/probe?rights'
```

## 观测值

串口输出每行以 `OS127_PROBE` 开头。负值沿用内核原始的 `-errno`。每个顶层用例先输出 `<名称>.begin=<pid>`，结束时输出 `<名称>.pass=1` 或 `0`。程序最后输出 `cases=<顶层用例数>`。退出码 0 表示所选用例通过，1 表示至少一项失败，2 表示选择器未知，3 表示探针无法完整写出记录。缺项、超时、内核异常与进程中途退出均不能通过。判读时同时检查各项值、进程退出和程序尾标。

| `argv[1]` | 通过所需的观察 |
|---|---|
| `uid` | 以 root 启动时执行 `setuid(1000)`，随后实际 UID 和有效 UID 一致且非零。普通用户保留原 UID。 |
| `socket` | 能创建和关闭 AF_UNIX 流套接字。连接、身份和传 FD 由 `rights` 检查。 |
| `flock` | 同一文件两次独立打开，先取得独占锁，竞争方收到 `-11`，显式解锁后竞争方获得锁。 |
| `mmap` | 独立打开同一普通文件，映射两个不同的地址并关闭 FD。写入一个映射时，另一个读到 1271，反向读到 1272。 |
| `pair` | 非零 UID，子进程在 fork 后创建文件并持锁。父进程独立打开，被拒后读到 1271，子进程读到 1272。持有者不显式解锁即退出，父进程回收后可获锁。管道仅同步两个进程的观测时序。 |
| `rights` | 父子连接路径套接字，双方核对 `SO_PEERCRED` 的长度、对端 PID、非零 UID 和 GID。父进程在 fork 后创建文件，保留独立读端并删除路径。随字节 A 发送 `SCM_RIGHTS`，子进程通过所收 FD 读到 X（88）、追加 Y（89）、回复 B（66）。父进程回收子进程并读回 XY。 |
| `wait` | 子进程 `exit_group(7)`，父进程取回同一 PID、原始状态 1792，再次等待收到 `-10`。 |
| `subreaper` | 设置托管后读回 1，回收子进程和被接管的孙进程，后者原始退出状态 2304。 |
| `epoll`、`eventfd`、`socketpair` | 分别检查管道可读事件及标签 127、计数器读回 127、Unix 流套接字对单字节传输。 |
| `fb`、`input`、`drm`、`shm` | 分别核对 fb0 分辨率与行长、event0 协议版本、card0 可读写打开、在 /dev/shm 独占建文件并清理。 |
| `devices` | 汇总上述四个设备与目录检查，单项值分别输出。 |
| `basic` 或无参数 | 依次执行 `uid socket flock mmap devices wait` 共六项。若进程中断，单独执行后续各项。 |

`pair` 和 `rights` 即使降权未生效也继续记录可到达的接口，身份不合格时整体必定失败。未建立连接时，对端检查和 FD 传递记为未执行。设备探针只验证列出的前置条件，仍须在图形来宾中验证渲染、实际鼠标与键盘输入和应用交互。

[上游该提交的分派代码](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/lib.rs#L123-L135)未接入若干调用，未知调用可能[直接终止进程](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/lib.rs#L331-L342)。将 `epoll`、`eventfd`、`socketpair` 分开执行，超时由进程外的运行器控制。验证 IPC 时还要复跑 [K-01 完整探针](../../starryos/autoos-counter/ipc.c)。
