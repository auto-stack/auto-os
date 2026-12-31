---
roadmap_id: K-05
plan_id: PLAN-158
status: archived
feature_name: spark-zcore-arm64-linux-abi
author: [Codex]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-153]
created_at: 2026-12-30
updated_at: 2026-12-31
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 9
total_steps: 9
---

# [PLAN-158]（原实施编号 PLAN-156）Spark ARM64 上的 zCore GNU 动态装载、线程与进程通信

## 0. 变更摘要

承接 [K-05 C](../../roadmaps/autoos-kernel-ports.md#k-05) 与[设计 06 r9](../../design/06-low-power-devices-and-kernel-roadmap.md#spark-linux-abi)。[PLAN-153](153-spark-zcore-arm64-native.md) 已验证静态 Auto ELF。下一步用同一份动态程序检验两种内核能否装入相同的 GNU 运行库，并保持线程、进程和跨进程资源的正确行为。

**r1 已通过第三轮独立终审、快进落地主线并归档（`archived`）。** 因 `origin/main@c852d9b` 已将 ACS-15 归档为同号 `PLAN-156` 并占用 `docs/reports/plan-156.md`，本计划合入时协调为唯一归档编号 `PLAN-158`（`.next-id` 推进至 `159`），ACS-15 原件零改动；代码标记 `OS156_*` 与证据目录 `plan-artifacts/plan-156/auto-os` 保持原样。[首轮](../../reviews/plan-158.md) F-01～F-04 与[二轮](../../reviews/plan-158.md#review-02) F-05 均已修复关闭，[第三轮独立终审](../../reviews/plan-158.md#review-03)与[交付报告](../../reports/plan-158.md#delivery)记录全部实测与落地证据。

## 1. 目标

1. 固定 ARM64 GNU 动态链接程序、私有共享库、解释器和递归依赖。逐件验证 Aunix 与独立 zCore 实际使用的文件，分别定位内核装载失败和用户态解析失败。
2. 验证 TLS 隔离、pthread 创建与等待、futex 的阻塞与唤醒、父子进程及后代托管回收。能从线程号、等待状态和内核事件还原过程。
3. 以非零身份验证路径型 Unix 流、对端凭据、文件描述符传递、按名及按所收 fd 共享映射、单实例锁的竞争与接管。分项通过后，在同一组进程复验组合行为。
4. 保留 A、B 的静态原件、冷启动和反例标准，为 D、E 给出实测边界。C 不运行 Counter、RQHost 或图形栈，不改发行包、宿主应用、编译器和 Windows 基线。不承诺通用 Linux ABI、SMP、低功耗、硬件或不受信任负载的隔离。

## 2. 架构方案

```text
固定源码与工具 → 一次制备 → 清单、动态 PIE、私有 DSO、助手、坏件、静态回归原件
  ├─ Aunix KVM   原内核、initrd、基盘独立写层 + 只读 vdb → Linux 行为对照
  └─ zCore       七补丁起点 → 按首错追加补丁 → 内嵌只读 SFS、EFI 启动盘
       ├─ TCG    Cortex-A72 + GICv2                         → 同件功能对照
       └─ KVM    host + 用户态 GICv2                         → 连续三次冷启
每轮独立监督器 → 子进程双流、状态和对象交接记录 + 原始串口、QMP → 离线复算
```

先在 Aunix 内建立每个用例的期望，保留失败对照，再跑只含 A、B 补丁的 zCore。单项定位可用裸调用小程序。C 的正式正例必须走 GNU 动态进程、真实 pthread 和跨进程调用。宿主 Linux、LibOS、仅加载器自检及往期记录均不计当前通过。

## 3. 技术栈

`P153=$HOME/autostack/plan-artifacts/plan-153/auto-os`，仅作只读来源。版本基于 [A、B 制备说明](../../../experiments/zcore/arm64/README.md)、[基盘制备](../../../experiments/zcore/arm64/aunix/README.md)及现场清单。

| 输入 | 固定身份及复核方法 |
|---|---|
| 参照清单 | `P153/batch02/manifest.json` SHA-256 `2c0735a04a996b297588554c660671f0cc7a125c2cc8dbcc3350edda97e57a63`。逐层核 inventory、源提交、工具、固件、磁盘、补丁和载荷。该摘要只标识旧输入 |
| Spark 与虚拟机 | AArch64，4 KiB 页，私有 QEMU 8.2.2，沿用 [common.py](../../../experiments/zcore/arm64/common.py) 的 QEMU 和 qemu-img 摘要、设备与禁网约束。Aunix 用 `-machine virt -accel kvm -cpu host -smp 4 -m 8192`。zCore 仅单核 1 GiB，配置见 §6 |
| Aunix | `auto-os-distro@1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，`P153/aunix-base.json` 与联合清单对读。`04b0kbv9n7jplm5cr87vh4x3ia5fxprl-os103-cosmic/root.raw` SHA-256 `99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236`，保留同锁 Image、initrd、init 和来源清单 |
| GNU | 同一 Nix 输入的 `23jyj7s1b10awhkkilbfxsaq3g9i1gdi-gcc-wrapper-15.3.0`、`s9niqs1smi2c86ydxiibhsjb3d0j2nfn-binutils-wrapper-2.46`、`nszd9lbafzjxyzmn5gnbw528057as0h5-glibc-2.42-100-dev` 和下列运行库。私有挂载呈现原 Nix 路径，记录真实编译器、链接器、头文件、启动对象及依赖摘要 |
| 静态 Auto | `auto-lang@823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f` 的 `linux_hello.at` → `P153/hello/native/hello-ac.elf`，2464 字节，SHA-256 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`。直接复用原件及原负例 |
| zCore | [8de51f4ee053bcaaf435897febf648bcb4d45479](https://github.com/rcore-os/zCore/tree/8de51f4ee053bcaaf435897febf648bcb4d45479) + [ARM64 0001～0007](../../../experiments/zcore/arm64/patches/README.md)，Git 补丁目录树 `9c9c11e265e7ef7b6992bb23ef75d1be26d278b3`。`nightly-2026-09-01`、锁定 Cargo 依赖、rust-src、llvm-tools-preview 和原 musl 工具。`ARCH=aarch64 PLATFORM=qemu LINUX=1 TEST=1 SMP=1 MODE=debug LIBOS=` |

运行时固定目录 `G=/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib`。立项时已用 `debugfs` 从基盘逐件只读导出到摘要管道，与私有 store 的普通文件一致。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `$G/ld-linux-aarch64.so.1` | 231520 | `59c7c3632ea58c57300ce9a0aed04afec1b236d0d1609af1b38859b62cc60b08` |
| `$G/libc.so.6` | 2257840 | `d9dd89e0d66017fca3aa229cfe311b5ff819c03a691c844749185d0c07043868` |

立项时以上两件为最低输入。T-02 已按实际链接结果、版本化符号及运行映射冻结主 PIE、私库、libc 和解释器，详见[载荷及其对照](../../reports/plan-158.md)。

## 4. 需求分析与背景调查

### 4.1 现有交付与消费路径

- Spark 独立主检出从 `4a714e4` 快进至 `5bdeb87c9869704cfcd734ece903ac3ca20ef189`。已将该检出的 auto-calendar、auto-notes、auto-todo 三个干净子模块同步到父仓指定提交。现有活动计划未占用本实验目录。实施前重查编号、依赖和写入者。保护 `~/autostack/auto-os` 的桌面工作和其他计划制品，遵循 [AGENTS.md](../../../AGENTS.md)。
- [PLAN-103](../../reports/plan-103-delivery.md) 提供 ARM64 来宾路径。[PLAN-111](../../reports/plan-111.md) 已比较宿主 GNU 入口和目标 Nix 入口。[PLAN-113](../../reports/plan-113.md) 的 A2R 交互用于理解依赖，实际基盘固定为[PLAN-153 交付](../../reports/plan-153.md)的版本。静态执行及[独立复审](../../reviews/plan-153.md)覆盖单父子进程，未验 GNU 动态装载。
- [Linux 安装态合同](../../specs/release/linux-app-launch.md)保留安装前校验、RQ 会话入口和自动宿主等待。只读核对 `auto-ui@8909a68b721e85bf21a348e9486b166a57be5c3b` 的 `crates/auto-ui-runtime/src/ui/desktop_protocol/`。`linux_ipc.rs::runtime_root/open_private` 要求显式私有运行目录，`transport.rs::check_peer/try_claim_pipe` 分别比对有效 UID、竞争非阻塞独占锁，`shm.rs::Mapping::open` 先查长度再按名映射，创建者负责去名。`SCM_RIGHTS` 另承接 [K-02 传 fd 探针](../../../experiments/zcore/probes/README.md)，不把它写成 RQ 现有共享段协议。
- [PLAN-142](../../reports/plan-142.md) 的 [14 份补丁](../../../experiments/zcore/patches)仅供按缺口比较。0004～0008 涉及解释器、映射、回退、辅助向量和 stat，0009、0010 涉及栈和 TID，0003、0011、0012 含锁、IPC、映射逻辑。0011 混有图形和 x86 路径，0013、0014 有专用调度及冷启改动。旧 [probe.c](../../../experiments/zcore/probes/probe.c) 使用 x86 汇编，[check_ipc.py](../../../experiments/zcore/check_ipc.py) 对 fd 和身份有固定预期。重用行为，按 ARM64 ABI 重做观测。参考 [K-02 局限](../DEBTS.md#zcore-qemu-142)，不继承 x86 通过结论。

### 4.2 在七补丁源码上发现的差异

下表为静态检查，未把潜在故障计为来宾复现。路径相对 `P153/src/adapted`，其 `git diff HEAD --binary` 与 `P153/k07/kernel.patch` 的 SHA-256 均为 `e307324f08d29726bdd03994f676209a2a501f07ecce6456323df525aa460a56`。

| 入口 | 观察及影响 |
|---|---|
| `linux-object/src/loader/{mod,abi}.rs`、`zircon-object/src/util/elf_loader.rs` | `LinuxElfLoader::load` 遇解释器重写 argv 并递归，当前辅助向量缺 `AT_RANDOM`。静态 ET_EXEC 的地址修正不覆盖 PIE。两件 GNU 文件均有 `DT_RELR` 和 `p_align=0x10000` 的 LOAD，libc 的 TLS 文件长 0x28、内存长 0x90。需区分段对齐和 4 KiB 页 |
| `linux-syscall/src/{lib,task}.rs`、`aarch64_syscall.h.in`（同目录） | `sys_execve` 先关闭 CLOEXEC、清空 VMAR，再加载。AArch64 clone 已用 x3 传 TLS、x4 传 child_tid。`sys_clone` 只认几种标志，线程启动后才写 TID，未知组合可能 panic。表中有 clone3、rseq、statx，未实现调用可能走 `unknown_syscall` 结束进程 |
| `linux-syscall/src/misc.rs::sys_futex`、`linux-object/src/{process,thread}.rs` | 操作按位截断，`WAIT_BITSET(9)` 可被解成 `WAKE(1)`，掩码参数被忽略。按进程虚址取队列，已有 `exit_linux` 清零唤醒路径。`wait_child` 无状态时返回 EAGAIN，`wait_child_any` 可忽略 WNOHANG 而阻塞，prctl 占位返回 0 |
| `linux-syscall/src/{net,lib}.rs` | AF_UNIX 流创建仍在注释中，缺对端凭据和传 fd 的收发闭环。sendmsg、部分身份调用仅返回 0。成功返回不能证明有连接、身份变化或对象转交 |
| `linux-syscall/src/{file/fd,vm}.rs`、`linux-object/src/fs/{file,mod}.rs` | `sys_flock` 只核 fd，`dup` 复制偏移，`get_vmo` 每次另建对象，`sys_mprotect` 为空成功。`/tmp` 挂 RamFS，`/dev/shm` 是 RandomINode。需单独查真实读写和阻塞结果 |

[旧清单有一处绝对路径失效](../DEBTS.md#os153-inventory-path)。[common.py](../../../experiments/zcore/arm64/common.py) 固定 P153，[payload.py](../../../experiments/zcore/arm64/aunix/payload.py) 仅打包三个文件，[check.py](../../../experiments/zcore/arm64/check.py) 的 `check_elf` 排斥动态 ELF，`termination` 只接受四个事件。C 单设实验目录和清单，保留旧检查的约束与原始证据。

## 5. 详细设计

### 5.1 制备、引导和取证

1. 新目录记为 `D=experiments/zcore/arm64/abi`。T-01 核对旧清单自身及固定源。只有 `inventory/manifest.json` 的已知旧 `tools.sha512` 路径可按固定相对路径和 §4 债务所列摘要重定位。其他缺失、路径穿越、链接、摘要不一致一律拒绝。保留映射记录，不修改历史清单，不重建旧工作树。新增清单使用根标识、相对路径和摘要，能在实施树清理后复核。
2. 经核对的工具和基盘在新私有目录独立制备或复制。使用隔离 Nix 环境，锁定构建参数、开发配置、运行库和完全展开的依赖。用 GNU 编译器一次生成 `-fPIE -pie -pthread` 主程序（ET_DYN，带 PT_INTERP）及 `-fPIC -shared` 私有库，选择基线 ARMv8-A 指令。冻结新助手、每个坏件及与良件的唯一预期差异。禁用宿主 CPU 特化、`LD_PRELOAD`、`LD_LIBRARY_PATH`、nix-ld 和手工 `ld.so 程序`。
3. Aunix 复用 [guest.nix](../../../experiments/zcore/arm64/aunix/guest.nix) 的 `os153-native`，新 vdb 保留 `/run/os153/bin/supervise <nonce> linux`、静态原件和 marker，加入明确白名单内的测试文件。`ro,noload,nodev,nosuid` 挂载，根盘隔离写层，前后验基盘。zCore 保留 `/bin/supervise` 首进程、相同的 `/run/os153` 测试路径和原 Nix 路径。SFS 预置 `/dev`、`/tmp` 挂载点，载荷仅用普通文件。逐项核实权限、长度、摘要、SFS 展开、最终内核内嵌字节及 EFI 三件回读。外盘单独标记。记录内核实际可用页，不能用 QEMU 配额估算。
4. 新监督器沿用[裸调用监督](../../../experiments/zcore/arm64/native/supervise.c)，自身静态，按轮次、用例、实际 PID 启动隔离子进程，执行前后逐项验文件。分别捕获 stdout、stderr，以去名临时文件从偏移 0 读至双 EOF，保留字节、长度、原始 wait 状态、信号和退出原因。多写者按记录分界，PL011 只传编码后的文本。用例输出与内核取证分开，禁止在检查时从待验输出反推期望。失败轮留存全部原件，新目录重试。

### 5.2 GNU 装载与线程

- `execve` 直接接收 PIE 路径。提交新映像前完成主程序、解释器和地址范围检查。对本期缺解释器和错架构拒绝路径保留旧映像、执行路径及 CLOEXEC 表项。成功时按各自 load bias 映射主程序与解释器，保证段对齐、文件尾和 BSS 清零、栈 16 字节对齐。入口 PC 为解释器入口，`AT_BASE` 指解释器，`AT_ENTRY/PHDR/PHENT/PHNUM` 来自主程序。保留原始 argv、env、`AT_EXECFN`、`AT_PAGESZ`、真实身份、可读的 16 字节 `AT_RANDOM` 和结束项。按实际 CPU 提供能力，不虚报指令集。由 ld.so 执行重定位和 TLS 初始化。对照 [execve](https://man7.org/linux/man-pages/man2/execve.2.html)、[辅助向量](https://man7.org/linux/man-pages/man3/getauxval.3.html)及 [Linux 装载实现](https://github.com/torvalds/linux/blob/v6.12/fs/binfmt_elf.c)。
- 解释器为 §3 的 `$G/ld-linux-aarch64.so.1`。主程序直接依赖唯一命名的 `libos156probe.so.1`，私有库放在 `/run/os153/lib`。按对象核 [RUNPATH 非传递规则](https://man7.org/linux/man-pages/man8/ld.so.8.html)，拒绝外部路径。以 `dl_iterate_phdr`、函数地址所属段和文件摘要关联实际加载对象。Aunix 成功装载后在屏障处暂停子进程，由监督者只读核对 `/proc/<pid>/maps` 后放行。zCore 另核同 PID 装载与文件映射事件。短命的缺库负件按 V-02 的 exec 边界和加载器诊断判断。特殊内核映射单列。仅按实测处理 mmap、mprotect、fstatat 和探测性调用。存在合法回退的可选调用须观察到正确错误及后续成功调用，禁止统一返回成功或吞掉错误。
- [AArch64 clone](https://codebrowser.dev/glibc/glibc/sysdeps/unix/sysv/linux/aarch64/clone.S.html) 保留 `flags,sp,ptid,tls,ctid` 参数序，依据实测标志区分 fork、pthread 和 glibc 回退。按标志在子线程执行用户代码前设置所需 TID、栈、[TPIDR_EL0](https://codebrowser.dev/glibc/glibc/sysdeps/aarch64/nptl/tls.h.html) 与清零地址，核上下文保存恢复。线程退出只结束本线程，[join](https://codebrowser.dev/glibc/glibc/nptl/pthread_join_common.c.html) 能等待清零并取得返回值。
- futex 分离命令、私有位和时钟位。原子比较、入队和唤醒避免遗漏。核对 [WAIT 的相对超时](https://man7.org/linux/man-pages/man2/FUTEX_WAIT.2const.html)、[WAIT_BITSET 的绝对时限和掩码](https://man7.org/linux/man-pages/man2/FUTEX_WAIT_BITSET.2const.html)、[WAKE 实际唤醒数](https://man7.org/linux/man-pages/man2/FUTEX_WAKE.2const.html)。覆盖进程内等待和 join 所用非私有操作。跨进程共享 futex、PI 和通用 robust list 不在本期声明内。

### 5.3 进程和资源寿命

| 资源 | 持有、转交与释放 |
|---|---|
| 后代与等待 | 在单线程调用者上验证 fork、exec、exit 和 wait4。进程退出时释放持有资源，保留待收状态直至一次有效回收。区分存活、非子进程、已回收、普通退出和信号终止。中间父进程退出时把仍存活的孙进程交给最近的存活 subreaper。[等待语义](https://man7.org/linux/man-pages/man2/wait.2.html) · [后代托管](https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html) |
| 凭据和连接 | 在单线程子进程设置 GID、UID，fork/exec 后复验。正常会话私有目录由 1000 拥有，显式指定 `XDG_RUNTIME_DIR`，在其 `autoos-rq` 下使用 0700 目录与 0600 文件。zCore 可在来宾 RamFS 建私有根，缺 XDG 不回退。服务端凭据取自 listen，客户端取自 connect，校验先于传递。拒绝后释放连接，原监听者仍可用。[Unix 套接字](https://man7.org/linux/man-pages/man7/unix.7.html) |
| 描述符 | 按 AArch64 LP64 头文件核 `msghdr/cmsghdr`、长度及对齐。带一个数据字节传一个普通文件描述符。发送时引用打开文件描述，入队后队列持有，接收端分配本地 fd。共享偏移，`FD_CLOEXEC` 属于各自表项。发送失败、截断、断开、成功 exec 或最后关闭分别释放对应引用。[收取控制消息](https://man7.org/linux/man-pages/man2/recvmsg.2.html) |
| 共享段 | 以文件系统、inode 与页偏移区分共享页。按名打开先查长度。映射持有页，关 fd 或去名不能使现有映射失效。私有写入隔离。解除映射及退出后释放引用，不能让同名新文件接收旧页。[mmap](https://man7.org/linux/man-pages/man2/mmap.2.html) |
| 单实例 | 同文件上的不同 open 独立竞争。重复描述符共享锁，显式解锁或最后持有引用消失才能接管。锁文件留在原处，排除删除重建换 inode 的假接管。[flock](https://man7.org/linux/man-pages/man2/flock.2.html) |

范围限上述真实调用。保留 [WFI 债务](../DEBTS.md#zcore-arm64-153)。不据此宣称完整内存权限、文件截断后 SIGBUS、通用信号、阻塞锁、全套凭据与权限模型、`/dev/shm`、memfd、事件循环或 vfork 共享 VM 已可用。若实际载荷依赖其中某项，在 §10 记录首错和最小依赖，不能绕开必要调用。

### 规范增量

无 SD 增量。`docs/specs/release/linux-app-launch.md` 的安装、启动和会话合同不变。C 只交付固定组合的实验兼容性，不修改应用协议和发行目标。实测后单独更新设计 06、K-05 C、复跑说明、报告与债务。仅通过的项目改为已交付，D、E 仍分别立项。

## 6. 测试设计

**两次实施与中间的独立复审记录见 §9。返工后已按原标准在新目录完成全套。** 测试按输入、真实来宾和离线反例分层。V-02～V-12 的正常与拒绝路径均须在每次完整来宾运行中实际触发。用例独立进程隔离，期望失败的子进程由外层核对后回收。除明确的预期错误外，要求每个用例的完整输出匹配对应协议、stderr 空、正常退出 0。对 PID、虚址、fd 号、CPU 能力与调度顺序核关系，不能把 Aunix 某次实值硬编码给 zCore。

### 6.1 用例与判据

| 编号 / 验收 | 正例与原始观测 | 必须区分的反例或边界 |
|---|---|---|
| V-01 · AC-01 输入 | 四批旧证据独立复算。逐级验新清单、源、工具、ELF64 小端 EM_AARCH64、段界、运行库、两盘布局和摘要 | 隔离副本分别改旧路径目标一字节、引入另一缺项、换架构、漏传递依赖、替换同名库、混用旧 SFS。制备或准入在对应层拒绝，不能留下可用的半成品 |
| V-02 · AC-02 装载 | 直接 exec 主 PIE，§5.2 所列入口、栈、auxv、参数与映射一致。库构造器执行一次，主程序调用库函数对本轮输入计算约定值，检查初始化数据与零填充 | 两个专用坏件各改一项，将解释器路径或私有 NEEDED 名换成等长且不存在的值。前者 exec 返回 ENOENT，原代码能读写原 CLOEXEC fd。后者通过成功 exec 关闭带 CLOEXEC 的错误通道，ld.so 的 stderr 指名缺库，正常非零退出，无私有库构造或 main 入口记录。另将 e_machine 改为 EM_NONE，要求 ENOEXEC 且原映像和 CLOEXEC fd 仍可用。先用 Aunix 冻结缺库退出码及诊断 |
| V-03 · AC-03 TLS | 主线程和两个同时存活的 pthread 从主模块与 DSO 各读初值及零区，写三组不同值。屏障、阻塞和恢复前后逐线程 TP、地址和值稳定，各线程互异，主线程保留自己写入的值 | 坏件仅将 DSO 内部变量改为进程共享，保留同一组访问函数，通过独立目录与对应 RUNPATH 选中。先核坏库已装入，再由屏障定序写读，避免数据竞争。原检查器须报告串值，加载失败不计 |
| V-04 · AC-03 线程 | 主 TID=PID，两个不同工作 TID 同属该 PID。一个线程退出后另一个继续工作，join 分别返回约定结果。保持线程存活时先验 `pthread_tryjoin_np` 返回 EBUSY，再由另一线程安排退出，取得 join 实际阻塞和返回的记录。zCore 核 TID 登记、等待、退出清零和唤醒 | 用有效栈但缺 CLONE_SIGHAND 的 CLONE_THREAD 请求触发 EINVAL，无新增可执行线程，随后正常创建仍可用。拒绝伪造 join、线程退出杀死全组或串用 TID |
| V-05 · AC-03 futex | 对齐的 32 位字，进程内 WAIT/WAKE 使用 PRIVATE 标志，WAIT 期望值匹配。以屏障配合有界重试，保持字值不变，记录 WAKE(1) 实际返回 1、等待方返回 0、再唤醒 0。另验 WAIT_BITSET 掩码 1。由 Aunix 线程阻塞栈或等效等待证据、zCore 入队事件确认已等待后，WAKE_BITSET 用掩码 2 返回 0，再用掩码 1 返回 1 | 错值 EAGAIN，匹配但不唤醒则相对 WAIT 与绝对单调时钟 WAIT_BITSET 均到期 ETIMEDOUT，到期后 WAKE=0。记录起止和截止点，拒绝提前返回。零掩码 EINVAL。未入队时的空唤醒不算掩码验证。zCore 交叉核入队、出队原因和定时中断 |
| V-06 · AC-04 回收 | 用管道保持唯一子进程存活，`wait4(pid)` 及 `wait4(-1)` 加 WNOHANG 均返回 0。放行后收同 PID 的 exit(7) 原始 1792。另起进程执行 UDF，按信号 4 解码并单记 core 位 | 对已收 PID 再等及无子进程时均 ECHILD。另设两个子进程按指定 PID 逆退出顺序回收不同状态。拒绝错 PID、双收、把信号或线程退出报为进程成功 |
| V-07 · AC-04 后代 | 非首进程执行 PR_GET/SET/GET_CHILD_SUBREAPER，读回 0→1。屏障固定三代，中间父退出后孙进程 getppid 指向托管者，后者收齐父和孙的实际 PID，孙 exit(9) 原始 2304 | 中间父存活时托管者等孙为 ECHILD。收完再等 ECHILD。拒绝 prctl 仅返回成功、孙仍归错误父进程或由虚拟机关机代收 |
| V-08 · AC-05 凭据及流 | root 子进程先 setgid 后 setuid 到 1000，核实际与有效值及 fork/exec 继承。路径流 bind/listen/connect/accept，双方 SO_PEERCRED 长度与 ucred 相符，交叉核 PID、UID、GID。双向 A/B/C 后对端 EOF | 降权后尝试 setuid(0) 得 EPERM。重复 bind 得 EADDRINUSE，旧监听者仍可用。另由保留原身份的独立 root 助手连接 1000 的监听者，保持原目录权限。双方分别读到对方的 UID 0 或 1000，用户态拒绝交付，不传 fd 或业务数据。同 UID 随后重连成功。仅 connect 权限失败不算 |
| V-09 · AC-06 传 fd | fork 后才建文件，写 X、回卷、另开验证端并 unlink。传 A + SCM_RIGHTS，发送后关闭原 fd，再让接收端读 X、写 Y、回 B，验证端读 XY。另以 dup 核共享偏移为 2，接收用 MSG_CMSG_CLOEXEC，成功 exec 只关标记项，保留对照项 | 坏 fd 发送得 EBADF，随后合法消息是队首。无控制缓冲接收只得数据与 MSG_CTRUNC，无新 fd。另测已入队未收时断开。两例都先传持锁 fd，发送者关闭全部副本，独立打开者此时仍须竞争失败。截断或断开后才能获锁。另核 fd 表前后无泄漏 |
| V-10 · AC-06 映射 | fork 后两端独立打开同一两页普通文件，两端 MAP_SHARED，第二端额外以 offset=4096 映射第二页，再关所有 fd。按屏障双向读回 1271→1272，另映的第二页哨兵独立且不变。去名后原映射仍可用，全部解除后同名新文件 ftruncate 至两页无旧值 | MAP_PRIVATE 写入不影响共享视图和原文件，非页对齐偏移得 EINVAL。按名消费者对声明长于实际文件的段在 mmap 前拒绝。不能靠管道回送值、继承同一映射或文件重读代替可见性 |
| V-11 · AC-06 单实例 | 同 inode 独立 open。持有者 LOCK_EX 加 LOCK_NB 成功，竞争者得 EWOULDBLOCK。复制持锁 fd 并关一份仍冲突，LOCK_UN 后重取。另一轮不解锁直接退出，回收后原竞争者重取 | 同进程二次独立 open 也冲突，另一文件不受影响。持有者退出但另有存活副本时继续被拒，关最后副本才成功。拒绝始终成功、提前释放和换文件重取 |
| V-12 · AC-05、AC-06 联合 | 参考 [GNU IPC 用例](../../../experiments/starryos/autoos-counter/ipc.c)。会话进程持锁，动态客户端连入并验身份，先按名映射互见，再传去名文件的 fd 并据此映射，关 fd 后跨进程双向更新不同标记。断开、等待、清理，第二实例接管并完成新一轮往返 | 在前一实例活动期间第二实例不能抢占。断开后必须 EOF，无旧连接、旧共享数据、遗留锁或待收子进程。拒绝只拼接分项日志 |
| V-13 · AC-07 静态 | 每次完整运行执行原 `hello-ac.elf`，stdout 精确为 `48656c6c6f2c20776f726c64210a`，14 字节，stderr 空，双 EOF、正常退出 0，zCore 内核记录吻合 | 另做五次真实 zCore KVM 冷启。换外盘仍读内嵌标记并拒绝外盘身份。其余分别为 stdout 尾加 00、stderr 写 48、退出 7、UDF 信号 4。复用 [原拒绝条件](../../../experiments/zcore/arm64/check.py)，不接受启动失败 |
| V-14 · AC-07 取证与复算 | 同批完整复算 §6.2 全部轮次，原件和未变隔离副本均接受 | 离线逐次变异轮次名、QMP ID/PID、加速器、盘、映射来源、TLS 值、唤醒数、父子关系、凭据、控制消息、锁时序、双流 EOF、退出或关机。另测冲突的原始 syscall 与摘要事件、超时、漏例、重复或跨批拼接。每个变异核实已生效，必须因对应断言失败 |

V-01 的损坏清单与 V-02、V-03 的来宾负件分开。后者在制备时列为独立受控输入，冻结不同摘要和唯一变更，不得因正例准入检查先拦住而假报目标反例通过。所有拒绝均要有同环境、可达同阶段的合法对照。V-14 在隔离副本改语义时重算外层日志索引，防止只测到校验和变化。禁止修改原证据。

### 6.2 批次、命令与证据

正式批次按下表串行执行。同一清单含明确区分的良件和负件，zCore 所有轮次共用同一内核、固件、启动器和内嵌盘。每次都是新 QEMU 进程、随机轮次标识、私有 QMP、全新盘副本或写层，不恢复快照。任何中断、超时或失败都保留并打断连续计数，整批换目录重来。

| 顺序 | 配置 | 轮内要求 |
|---|---|---|
| 1 | Aunix KVM | V-02～V-12 含全部来宾反例，V-13 静态正例，正常关机 |
| 2 | zCore `-machine virt,gic-version=2 -accel tcg -cpu cortex-a72 -smp 1 -m 1G` | 同上，核独立内核事件 |
| 3～5 | zCore `-machine virt,gic-version=2,kernel-irqchip=off -accel kvm -cpu host -smp 1 -m 1G` | 连续三次，每次均满足第 2 轮全部要求 |
| 6～10 | 同一 zCore KVM 配置 | V-13 五个独立反例各一轮，均须运行到预期拒绝点并正常关机 |

每轮保存真实程序、摘要、PID、UID、cwd、argv、QMP 对端和完整请求响应，核请求 ID、轮次名、来宾回显、`prelaunch → cont → running`、`query-kvm` 的布尔字段及 GIC 能力。KVM 要求 present 与 enabled 均为 true，TCG 要求 present=true、enabled=false。两种 zCore 配置均要求 GICv2 可模拟、UEFI `-boot menu=on,splash-time=0`、PL011 原件与重拆分一致、内嵌盘身份、一次实际阻塞及定时唤醒。保留 A、B 的 IRQ 和睡眠判据，另标识动态探针产生的事件，禁止靠读取寄存器刺激唤醒。

Aunix 核对 os103 见证、PID 1 架构、vda/vdb、装载文件、父子记录、服务收尾、`System Power Off` 和 `reboot: Power down`。zCore 以进程、线程、文件对象、连接、轮次和用例标识关联内核原始 syscall、装载、退出、异常和回收。核因果顺序，允许父进程先等待或子进程先退出，不允许缺失、重复、串案或冲突。核首进程预期结果、shutdown 和 QEMU 自然退出。超时只清理本轮进程，强制终止不计成功。留存首次失败、修复、撤回对照、完整命令、工具版本、路径、逐过程耗时和证据索引。

**复跑示例。** 运行目录为实施树根，实际批号见[执行记录](../../reports/plan-158.md)，操作见[复跑说明](../../../experiments/zcore/arm64/abi/README.md)。进入每次统一制备或验证前检查整机 `uptime`、`free -h`、`ps -eo pid,ppid,etime,comm,args` 和已有协调记录，其他构建、测试或来宾在用时等待并记录。T-01 离线复算与 KVM 无关。制备前核磁盘、当前会话 KVM 权限和 §10 的时限决定。只在制备阶段显式编译，使用 debug/dev 和可用的增量缓存。检查、运行及缓存缺失分支都不得编译。

```bash
set -euo pipefail
umask 077
P153="$HOME/autostack/plan-artifacts/plan-153/auto-os"
P="$HOME/autostack/plan-artifacts/plan-156/auto-os"
D=experiments/zcore/arm64/abi
sha256sum "$P153/batch02/manifest.json" "$P153/hello/native/hello-ac.elf"
git rev-parse HEAD:experiments/zcore/arm64/patches
for batch in native02 review153-01/native review153-02/native delivery153/native; do
  python3 -B "$D/replay153.py" --source "$P153" --batch "$batch"
done
# 以下从 T-02 开始，先核对本计划整机计时授权和当前会话权限。
test -r /dev/kvm && test -w /dev/kvm || exit 1
python3 -B "$D/prepare.py" payload --source "$P153" --out "$P/payload01"
L="$P/payload01/manifest.json"
python3 -B "$D/run.py" --suite aunix --manifest "$L" --out "$P/aunix01"
python3 -B "$D/prepare.py" kernel --variant ab --payload "$L" --out "$P/ab01"
python3 -B "$D/run.py" --suite baseline --manifest "$P/ab01/manifest.json" --out "$P/before01"
```

`payload` 产出含 Aunix 输入的独立清单、ELF 检查结果（`readelf -hW -lW -dW -rW -VW`）和目标文件。`baseline` 逐一尝试 TCG 与 KVM，前者失败仍保留后者。诊断可按模式和用例单独冷启，禁止计入正式结果。每次更改制品都用新名称再制备，核对不变输入。最终清单包含 Aunix、zCore 和全部测试输入。以下命令中的编号仅为示例。

```bash
python3 -B "$D/prepare.py" kernel --variant c --payload "$L" --out "$P/c01"
M="$P/c01/manifest.json"
python3 -B -m unittest discover -s tests -p 'test_zcore_arm64.py' -v
python3 -B -m unittest discover -s tests -p 'test_zcore_arm64_abi.py' -v
python3 -B "$D/run.py" --suite full --manifest "$M" --out "$P/full01"
python3 -B "$D/check.py" --manifest "$M" --run "$P/full01"
python3 -B "$D/controls.py" --manifest "$M" --run "$P/full01" --foreign "$P/review156-01/full" --out "$P/controls01"
```

**阶段责任。** work 完成全部实施任务及 V-01～V-14，逐例记录命令、输入、期望与实测、耗时、状态、首错和证据位置。review 在同一实施树的稳定提交上独立追溯补丁与实际消费者，复算并从新目录重跑完整矩阵和反例，输出 `docs/reviews/plan-156.md`。修复回 work，相关证据重新取得。merge 在获授权后核对主线组合、子模块健康、受影响回归、归档链接及清理后证据复算。三个阶段均不得拿旧结果顶替新执行。未跑或时限未决的必验项保持未通过。

<a id="ac"></a>

## 7. 验收标准

| ID | 必须同时满足的结果 | 覆盖 |
|---|---|---|
| AC-01 | A、B 证据可从主检出复算。C 的输入可追溯，同一 ELF、坏件、库及实际装入对象逐件一致。七补丁起点和 C 新增差异可独立重放 | V-01、V-02、V-14 |
| AC-02 | 真实直接装载正确，内核拒绝和动态加载器拒绝发生在各自阶段，旧映像保留或替换符合预期 | V-02 |
| AC-03 | TLS 隔离、pthread 创建和 join、futex 真阻塞、唤醒计数和超时均成立，误用与串值被检出 | V-03～V-05 |
| AC-04 | 正常与信号状态可区分，WNOHANG、定向等待、后代托管及一次性回收完整 | V-06、V-07 |
| AC-05 | 双向 Unix 流凭据真实，非零同身份通过，异身份确实在握手处拒绝，连接可正确结束和重建 | V-08、V-12 |
| AC-06 | 传 fd、两类共享映射及独占锁在复制、关闭、拒绝、断开和退出时均满足 §5.3。联合用例无残留 | V-09～V-12 |
| AC-07 | 同一清单全十轮、静态回归、全部真实及离线反例、正常关机、计时、独立复算、失败留档及范围说明齐备 | V-01～V-14、§6.2 |

## 8. 执行步骤

所有九项均为 `owner_stage: work`，已获授权。在 `~/autostack/spark-k05/auto-os` 确认含 r1 的最新基线，使用唯一实施树 `~/autostack/.wt/os-156/auto-os`、分支 `plan-156-dev`。私有根为 §6.2 的 P，当前账号独占、0700、目录及文件禁止覆盖。zCore 仅改 P 内独立实验副本，补丁保存到 D 下。其他仓只读，禁用跨仓链接。任务以本节为准，有原生任务跟踪器时按同一 ID 登记。每项完成后回填提交、命令、逐例结果及证据路径。

以下勾选反映首轮返工后的状态，各项下原实测保留为历史。T-01 修复 F-04，T-04、T-05 修复 F-01，T-08 修复 F-02 并复验联合 EOF 和锁的 dup。若改动退出链，同步回归 T-06。T-09 负责 F-03 的原始调用、跨批、计时及服务收尾核验，重新冻结和整批取证。保留 T-02、T-03 的基线和 T-06、T-07 的实测行为，托管参数及传 fd 偏移的验据问题归 T-09。

- [x] T-01 恢复基线。依赖实施授权。核 §3、清单和工作目录，新增 `D/replay153.py` 受控解析唯一旧路径，沿用 [旧检查器](../../../experiments/zcore/arm64/check.py) 全部语义，补 `tests/test_zcore_arm64_abi.py` 的路径拒绝对照。按 §6.2 单独复算四批，记录平台、权限、可用空间和时限决定。更新复跑说明与路径债务。V-01 旧输入部分，AC-01。
  - 2026-12-30 · [T-01 记录](../../reports/plan-158.md)。4 项路径测试、四次旧证据复算（40 轮）均通过，原件不变。
  - 2026-12-30 · 返工 F-04。原始模拟误收已复现，修复后 9 项路径单测和相同反例通过。四批旧证据 40/40，墙钟 9.710、7.173、6.545、6.572 秒，详见 P/repair01/logs/hist-*。
- [x] T-02 建立 Aunix 对照。依赖 T-01 及 §10 的整机计时决定。新增 `D/guest/` 下的监督器、PIE、DSO、助手与负件源码，`D/{prepare,run,check}.py` 支持独立私有根和 Aunix。按 §6.2 制备载荷、执行 `aunix`，冻结场景、屏障、协议、预期错误与实际库闭包。若 Linux 对照失败先修探针。V-01～V-13 的 Aunix 部分，AC-01～AC-07。
  - 2026-12-30 · [T-02 实测](../../reports/plan-158.md)。payload03、aunix01、ac01，16 个场景及自然断电通过。
- [x] T-03 建立 zCore 改动前记录。依赖 T-02。用 [sfs.rs](../../../experiments/zcore/arm64/sfs.rs) 与 [prepare.py](../../../experiments/zcore/arm64/prepare.py) 的装配规则在 D 实现 `kernel --variant ab` 和 `baseline`。从固定上游重放七补丁，逐字节核 diff，换入新 SFS。两种加速器分别留下静态回归、最早失败和未达项目。V-01、V-02、V-13、V-14，AC-01、AC-02、AC-07。
  - 2026-12-30 · [T-03 实测](../../reports/plan-158.md)。ab01、before01，静态通过，两种加速器动态首错一致。
- [x] T-04 适配 GNU 装载。依赖 T-03。新增 `D/patches/`，按 §4.2 的 `sys_execve`、`LinuxElfLoader::load`、ELF 映射与系统调用分派逐项定位。`kernel --variant c` 从固定基线按序重放，复验 V-02 的所有入口和 V-13 正例，核两端装载文件。AC-01、AC-02。
  - 2026-12-30 · [T-04 实测](../../reports/plan-158.md)。rg04 五轮成功，g05 重放 0008-gnu。
  - 2026-12-30 · 返工。0013 对未实现的栈保护建议返回 EINVAL，dev01-full 的装载与静态路径通过。
  - 2026-12-30 · `e194623` / `2935606` [正式复验](../../reports/plan-158.md#repair01)。每次完整引导均通过装载及三项拒绝。
- [x] T-05 适配线程。依赖 T-04。核 `linux-syscall/src/{task,misc,lib}.rs`、`kernel-hal/src/common/context.rs`、`linux-object/src/{thread,process}.rs` 及 `zircon-object/src/signal/futex.rs`。按 §5.2 复跑 TLS、clone、join、超时及掩码对照。V-03～V-05，AC-03。
  - 2026-12-30 · [诊断记录](../../reports/plan-158.md)。rt03 和 t03more 定位掩码及 join 误判。rt05 四轮通过，详见 8f8c001 及后续验证。
  - 2026-12-30 · 返工。full01 的 TLS 空成功被拒。dev01 的 tls、threads、futex 冷启及单次完整诊断核对了保护、释放和复用。
  - 2026-12-30 · `e194623` / `2935606` [正式复验](../../reports/plan-158.md#repair01)。四轮完整 zCore 启动逐栈核验保护与释放，8 项变异全部命中拒绝条件。
- [x] T-06 适配进程回收。依赖 T-05。核 `sys_wait4/sys_exit/sys_exit_group`、`wait_child/wait_child_any`、prctl 和父子表变化，扩展 `D/check.py` 区分线程、进程和跨代等待。V-06、V-07、V-13，AC-04、AC-07。
  - 2026-12-30 · [T-06 实测](../../reports/plan-158.md)。rp02 四轮、check-p02b 通过。
- [x] T-07 适配本地通信。依赖 T-06。按 §5.3 核 `linux-syscall/src/{lib,net}.rs`、`linux-object/src/net/`、`linux-object/src/process.rs` 和 fd 表。验证身份、连接、传递引用和拒绝回滚。V-08、V-09，AC-05、AC-06。V-09 的锁联合验证由 T-08 完成。
  - 2026-12-30 · [T-07 实测](../../reports/plan-158.md)。ri04 凭据与流通过，传递、坏 fd 及 exec 达标。队列持锁场景复现假成功，由 T-08 关闭。
- [x] T-08 适配共享映射和单实例锁。依赖 T-07。核 `sys_mmap`、`get_vmo`、`dup`、`sys_flock` 与退出释放。执行 V-09～V-12 的全部分项及联合对照，记录对象持有和最后释放。AC-05、AC-06。
  - 2026-12-30 · [T-08 实测](../../reports/plan-158.md)。rm01 的 rights、map、lock、joint 及 check-m01c 全部通过。
  - 2026-12-30 · 返工。obs01-lifetime 实测两个对象泄漏，0014 修复后相同退出路径的强引用归零。dev01-full 同时核了回收、锁与联合 EOF。
  - 2026-12-30 · `e194623` / `2935606` [正式复验](../../reports/plan-158.md#repair01)。五轮完整引导均通过 lifetime、回收及联合场景，6 项退出引用变异被拒。
- [x] T-09 冻结并验收。依赖 T-08。完成 `D/controls.py`、检查器与离线单测。从干净副本重放完整补丁，按 §6.2 新目录串行跑全套。提交 `D/README.md`、补丁与首错索引、`docs/reports/plan-156.md` 及设计、路线和债务的实测更新。V-01～V-14、AC-01～AC-07 均满足后方可转 execution_done，交独立复审。
  - 2026-12-30 · fff676c，[T-09 实测](../../reports/plan-158.md#full01)。c01 干净重放通过，full01、check-full01、controls01 通过。
  - 2026-12-30 · 返工。F-03 补充原始调用、挑战、单调时间与服务收尾检查，dev02-stderr 核了静态轮挑战。
  - 2026-12-30 · `e194623` / `2935606` [正式复验](../../reports/plan-158.md#repair01)。验证 13 项误收、原负控和静态挑战，完成 c02、full、check、controls02 及 summary。
  - 2026-12-31 · `b887472` [F-05 有界返工](../../reports/plan-158.md#repair02)。仅修复 `verify156.service()` 剥离行首完整 VT/OSC 3008 控制序列并增补永久单测（14/14），`P/review156-02/full/linux`、`P/repair01/full` 复算与 4+80 项反例全通过。

T-04～T-08 每次先复现最小失败，只提交必要差异。每份补丁记录所依赖的前序、来源、可重放命令、撤回后现象及相邻正例。已有行为若已通过则只补证据。诊断入口示例为 `python3 -B "$D/run.py" --suite diagnose --mode tcg --case load --manifest "$M" --out "$P/diag01"`，按用例更换模式、编号与输出目录。分项不能替代 T-09。

## 9. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2026-12-30 | new | PLAN-156 | 1 | pass | work，待用户下达实施指令，从 T-01 开始。整机时限见 §10 |
| 2026-12-30 | work | PLAN-156 | 1 | pass | execution_done，停在独立复审前，未合入、归档或推送 |
| 2026-12-30 | review | PLAN-156 | 1 | needs_fix | executing，回 work 处理 [F-01～F-04](../../reviews/plan-158.md)，不进入 merge |
| 2026-12-30 | work | PLAN-156 | 1 | pass | 返工 execution_done，交独立复审，未合入、归档或推送 |
| 2026-12-31 | review | PLAN-156 | 1 | needs_fix | executing，回 work 仅修复 T-09 的 [F-05](../../reviews/plan-158.md#review-02)，不进入 merge |
| 2026-12-31 | work | PLAN-156 | 1 | pass | 二轮返工 execution_done（F-05 修复提交 `b887472`），交独立第三轮终审 |
| 2026-12-31 | review | PLAN-156 | 1 | pass | reviewed（第 3 次终审通过，[三审报告](../../reviews/plan-158.md#review-03)），进入 merge 协调同号 ACS-15 编号并落地归档 |
| 2026-12-31 | merge | PLAN-158（原 PLAN-156） | 1 | pass | archived → cleaned（快进落地 `a55d368`，归档 `c6873ce`，协调为 PLAN-158；实施树与分支已受控清理，主检出复算通过，P 登记 `OS-156-ABI-HOLD`） |

表中 new 行只记录立项。用户指定 K-05 C 范围，源基线为 `auto-os@5bdeb87c9869704cfcd734ece903ac3ca20ef189` 的设计 06 §1.2、路线 K-05 与 PLAN-153 归档交付，取号提交 `1da30f0`。立项稿以包含本文件第 0～10 节、设计 06 r9 与路线 C 的同次 Git 提交为准。实际 work 入口记录该提交及与最新 main 的差异。技能来源 `~/.agents/skills/`，`auto-plan-new/SKILL.md`、其 `references/verification-contract.md`、`auto-plan-design/SKILL.md` 的 SHA-256 前缀分别为 `55c8253975c1`、`73ea4ef36cd8`、`4270e3824115`。立项检查已核对文档结构、任务与验收编号、相对链接和锚点、示例命令的 shell 语法及 §3 所列制品身份。未进行执行验收或独立复审。

2026-12-30 · stage: work · r1 · 基线 `71997c5c9e83deaa71b4066aa193f3cb210374a8`，在 §8 指定的独立实施树、分支和私有目录启动 T-01。当前会话已有 KVM 访问权限，没有变更 ACL。

2026-12-30 · stage: work · PLAN-156 r1 · outcome: pass · T-01～T-09、V-01～V-14、AC-01～AC-07 全部满足。实施树 `~/autostack/.wt/os-156/auto-os`，分支 `plan-156-dev`。实测代码 `fff676c50d64b03750e1fd6e30339c4c8f8dc122`，随后只补文档。§3 锁定版本未变，zCore 8de51f4 加 A、B 七补丁与 C 的 0008～0012，GNU glibc 2.42-100，Aunix 1097f41，静态原件来自 auto-lang 823efda。会话未变更 ACL。

| 范围 | 实际结果及墙钟秒 |
|---|---|
| 原证据与诊断 | 旧清单四批 40/40 复算，分别为 7.766、6.478、6.616、6.707。T-02～08 开发命令、失败、等待及重试见[报告](../../reports/plan-158.md) |
| 统一制备与离线检查 | 等空闲 527.963，干净重放及制备 14.107。unit153 51/51 用 0.088，unit156 8/8 用 0.090，inputs01 4/4 用 1.079 |
| full01 | 整条 189.535，10/10 自然退出。Aunix KVM 117.463、TCG 18.497，三轮 KVM 11.787、12.294、11.684，另有五轮静态反例。无跳过 |
| 离线复核 | check-full01 十轮 1.183，controls01 原件及未改副本、4 项输入与 51 项证据变异共 2.664。逐例时限、准备与清理及未单独观测的时间见[分项表](../../reports/plan-158.md#full01) |

上述为 work 首次交接，要求从稳定提交独立复核、重新取证。merge、归档、远端交付均未执行。[已知局限](../DEBTS.md#zcore-arm64-156)与 WFI 债务保留。无 SD 或规范台账增量。

2026-12-30 · stage: review · PLAN-156 r1 · review_scope: final · outcome: needs_fix · [独立复审报告](../../reviews/plan-158.md)（仅文档提交 `1dd592e9ad7962454108a0d30caee25c156ac2ef`）。独立复审者 `independent156`，获批基线 `71997c5`，reviewed_commit: `569b660a60d23ee10f27abe07e692ad02253aa08`。同一 c01 清单，证据根 `P/review156-01`。

整机等待合计 4552.448 秒。12 份补丁重放一致，七补丁对照 17.495 秒，静态两次成功，动态两次复现相同首错。新十轮 191.699 秒，正常关机，连续三次 KVM 分别 12.271、11.710、11.582 秒，§10 分段均合规。单测 51/51、8/8（0.073、0.075 秒），新批复算 1.204 秒，4 项输入和 51 项证据反例 2.672 秒。历史复算两次触及 9.94 秒保护截止点，保留首错，同限重试后四批 40/40。补充整批反例在实施和复审样本各误收 13 项（4.913、4.884 秒）。报告初次链接、内容、示例和差异检查 0.068 秒，分项及失败记录见报告和证据目录。

重开 T-01、T-04、T-05、T-08、T-09，保留 T-02、T-03、T-06、T-07，进度 4/9。影响 V-01～V-14 的准入、取证或整批签收，AC-01～AC-07 的结论逐项见报告。修复后在新目录按 §6、§10 重新验证并独立复审。远端已有同号 ACS-15 归档，合入前另行协调编号与报告路径。未合入、归档或推送。

2026-12-30 · stage: work · r1 首轮返工。自 `668a47c1cd46ff407975e3f11d0efb292b6a8d0d` 在 §8 的实施树修复 F-01～F-04，保持 §10。证据为 `P/repair01`，不改原件、不改 ACL，只在本地提交。

2026-12-30 · stage: work · PLAN-156 r1 · outcome: pass · [F-01～F-04 修复和整批证据](../../reports/plan-158.md#repair01)。实施树 `~/autostack/.wt/os-156/auto-os`，分支 `plan-156-dev`，路径检查 `76772bb`，制备和十轮实测 `e1946239630b6b78b485cd0890a122b35a4db537`，离线 EOF 反例定位补正后 `29356062a3c1ebeadbe6fd3e19150e214941de70`。T-01～T-09、V-01～V-14、AC-01～AC-07 满足本阶段要求。§3 锁定版本不变，zCore 8de51f4 加 0001～0014，Aunix 1097f41，auto-lang 823efda 原 ELF，glibc 2.42-100，Rust nightly-2026-09-01。无 SD 增量，未改 ACL。

| 返工结果 | 本次记录，单位为秒 |
|---|---|
| T-01 | 9 项路径检查，四批 40/40。native02、review153-01、review153-02、delivery153 依次 9.709951、7.173469、6.544594、6.571852 |
| T-04～08 | GNU 栈保护与释放、进程终止后回收、托管和 IPC 取证通过。T-02、T-03 保留已通过的基线。开发单项诊断及撤回对照见报告 |
| T-09 | 重新制备载荷 6.352523、内核 14.595213。正式 10/10 共 175.973985，连续 KVM 三次整轮 11.377827、11.393611、11.505437，均正常关机，§10 分段合规 |
| T-09 离线 | 51/51、13/13 单测 0.076554、0.093047。原件复算 1.197073。首个离线反例命令定位 joint 子进程失败（3.197808），仅修反例定位，重跑 4 个输入及 80 个证据反例全部按预期拒绝 4.112353，证据索引 0.041729，交叉统计 0.090316。等待、单项计时及失败保留在报告和 `P/repair01/logs` |

下一步在稳定提交上独立复审，另取新目录重跑。主线等价性、同号 ACS-15 计划与报告路径冲突、组合健康、落地主检出复算及后续交付留给合入阶段。此次停在独立复审前。

2026-12-31 · stage: review · PLAN-156 r1 · review_scope: final（第 2 次终审）· outcome: needs_fix · [二审报告](../../reviews/plan-158.md#review-02)（仅文档提交 `5596950c68bac5a1765d5af0c5594fda5f74f441`）。独立复审者 `Antigravity (Gemini Neon High)`，基线 `71997c5`，`reviewed_commit: 30b1612c8b1bafae249a20f4051b66cd8661c2ed`，清单 `P/repair01/c02/manifest.json`，证据根 `P/review156-02`。14 份补丁重放一致（1.023 秒），单测 51/51、13/13（0.084、0.101 秒），F-04/F-01/F-02 复现对照、`work-check`（1.910 秒）、`work-controls`（4.401 秒，4+80 项）及四批历史原件 40/40（首次 `native02` 冷读触及 9.94 秒保护截止保留，同限重试 8.242/6.655/6.661/6.687 秒）均通过。新十轮第 1 轮 Aunix（PID 838564，17/17 场景通过、正常关机 119.983 秒）触发修复回归 **F-05**：`verify156.service()` 未剥离 systemd 停服行首 VT/OSC 3008 控制序列而误拒合法日志。仅重开 T-09（8/9），保留 T-01～T-08 与冻结制品 `c02`。

**连续两次终审未通过诊断（按 `verification-contract.md`）**

| 剩余不变量 | 此前检查漏检原因 | 受影响路径/状态 | 断言与测试调整 | 当前状态 |
|---|---|---|---|---|
| Aunix `os153-native.service` 停服判定须对 systemd 并发停服时序稳定，不误拒合法终端复位/OSC 3008 前缀，也不放过 `Failed!` 或任意文本 | F-03 新增 `verify156.service()` 时仅剥离 SGR 颜色码 `\x1b\[[0-9;]*m`；此前四次 Aunix 冷启中 systemd 的 VT/OSC 3008 复位前缀恰好落在其他并行停服单元行，且单测未覆盖带真实控制前缀的 `Stopped` 行 | `experiments/zcore/arm64/abi/verify156.py::service` 与 Aunix 串口校验；`check.py::linux_serial` 已有同源行首 VT 处理 | 仅剥离行首完整 VT/OSC（CSI、OSC 104、OSC 3008、ESC 7/8）与行内 SGR 颜色码；在 `test_zcore_arm64_abi.py` 增加正反永久单测并复算 `review156-02/full/linux` | 已修复（`b887472`） |

2026-12-31 · stage: work · PLAN-156 r1（二轮返工）· outcome: pass · [F-05 修复记录](../../reports/plan-158.md#repair02)。代码提交 `b887472a35e025dc42c19f654f6834409e83f6f7`，冻结制品 `P/repair01/c02/manifest.json` 与 0001～0014 补丁未变。证据根 `P/repair02`：`unit153` 51/51（0.079 秒）、`unit156` 14/14（0.110 秒，新增 `test_aunix_service_vt_prefix` 0.000400 秒）、`replay-f05-aunix`（0.072 秒，此前失败原件通过）、`check-repair01` 10/10（1.770 秒）、`controls-repair01` 4+80/84（4.357 秒）。交独立新上下文执行第三轮终审。

2026-12-31 · stage: review · PLAN-156 r1 · review_scope: final（第 3 次终审）· outcome: pass · [独立三审报告](../../reviews/plan-158.md#review-03)（仅文档提交 `cafc0415ee65308fba91017bd2a6efd475f8e1ee`）。独立终审者 `Independent Final Reviewer`（子代理 `b99191bf-ca04-441d-99a6-1e06885cae2b`），`reviewed_commit: 539d1c3c2172887fca629f770dcde98146df16a4`，语义基线 `d5664aa1070d17e42d3932a543c6ec54b0be77f31c1c6cda9676275dda44f30d`，证据根 `P/review156-03`（整机空闲等待 6671.856 秒另记）。14 份补丁重放一致（1.205 秒），单测 51/51、14/14（0.090、0.081 秒），全新连续十轮（批次 `3cfc12855280094ca9c2c8148222ffac`，196.597 秒，Aunix 112.226、TCG 28.794、KVM 三连 13.214/12.138/11.441 及五轮静态反例全限内通过），复算 2.073 秒，跨批反例 4+80 项（`--foreign P/repair01/full`）4.060 秒，原始审计 `raw-audit-2` 0.648 秒并复验 `R2/full/linux` 通过。F-01～F-05 全关闭，AC-01～AC-07 全通过，无 SD 增量。转 `reviewed` 进入 merge。

2026-12-31 · stage: merge · PLAN-158 r1（原实施编号 PLAN-156）· `prepared` → `landed` → `canonical_verified` → `archived`（清理待执行）。主线 `origin/main@e140f88` 包含已归档的 ACS-15 同号计划 `156-acs15-install-and-lookup-brick-closeout.md` 及 `docs/reports/plan-156.md`；合入时保留 ACS-15 原件零改动，将本计划协调为唯一归档编号 `PLAN-158`（`.next-id` 推进至 `159`），代码与 `OS156_*` / `plan-artifacts/plan-156/auto-os` 保持原样。变基前 26 个提交（`5bdeb87..33ac2b5`）归档为 `P/landing156/pre-rebase.bundle`（SHA-256 `1a5ad0b2811f411fb4f3dd89df0605cc1d933695e3b4af2bdfae2f8a902f0720`）；重放至 `0f39586` 后快进合入 `main` 于 `a55d368f555da7c38edde91b341ae67291e6a261`（`539d1c3→0d2b0ef`、`cafc041→c0f3a35`、`33ac2b5→a55d368`），`experiments/` 与 `tests/` 逐字节一致。变基复验单测 51/51（`0.082 s`）、14/14（`0.097 s`）、`check.py` 对 `review156-03/full`（`2.142 s`）与 `repair01/full`（`1.876 s`）全通过；主检出同步子模块后 `check-app-submodules.sh` 31/31 healthy（`0.464 s`；`verify-app-links.py` 检出的 `apps/auto-os-config` 漂移源于 `origin/main@e140f88` 既有提交，本计划未改）。无 SD 增量。详见[交付复验](../../reports/plan-158.md#delivery)与[三审报告](../../reviews/plan-158.md#review-03)。下一步执行受控清理与清理后主检出复算。

2026-12-31 · stage: merge · PLAN-158 r1（原实施编号 PLAN-156）· `archived` → `cleaned` · `outcome: pass`。归档提交 `c6873cee60580e6bafce6328c52a46f9293e77eb`（9/9）。已验证 `plan-156-dev` 全部提交为 `main` 祖先、工作树干净无忽略产物且组目录零符号链接（`find /home/zpm/autostack/.wt/os-156 -type l` 为空），移除 `/home/zpm/autostack/.wt/os-156/auto-os`、空组目录 `.wt/os-156` 及已合入分支 `plan-156-dev`。在 `~/autostack/plan-artifacts/.retention/policy.json` 将 `plan-156/auto-os` 登记为 `status: held`（`OS-156-ABI-HOLD`，`worktree_removed: true`，保留冻结制品、十轮矩阵、`pre-rebase.bundle` 与失败记录以服务 [zcore-arm64-156](../DEBTS.md#zcore-arm64-156) 与 K-05 D/E 复现）。清理后于主检出 `~/autostack/spark-k05/auto-os` 复算：`post-unit153` 51/51（`0.095 s`）、`post-unit156` 14/14（`0.125 s`）、`post-check-r3` 10/10（`1.320 s`）、`post-check-r1` 10/10（`1.246 s`）及四批 PLAN-153 历史原件 40/40（`native02` 首次冷读 `9.945 s` 保护超时保留，重试 `8.797 s`；其余三批 `7.344 / 7.233 / 7.294 s`；等待 PLAN-1533 约 `176 s` 另记），并关闭 [OS153-INVENTORY-PATH](../DEBTS.md#os153-inventory-path)。未推送远端、未改动 `~/autostack/auto-os` 桌面 WIP。

## 10. 待澄清事项

- 2026-12-30 用户允许开发阶段并行做单项离线复算、增量构建和单例诊断。统一制备、正式全套及三次冷启动继续等整机空闲。

- **2026-12-30 用户批准本计划专项计时规则。** [PLAN-153 r1 的特批](153-spark-zcore-arm64-native.md#6-测试设计)仅适用于该计划，交付复验中 Aunix 正常断电全轮用时 107.610210 秒。PLAN-156 r1 的整机基线、诊断、正式验收及其运行包装命令按每轮 QMP 10 秒、Aunix 180 秒、zCore TCG 60 秒、zCore KVM 30 秒、回收 5 秒分阶段判定。约束适用于每次启动，不能合并或借用余量。记录准备、握手、来宾、关机、清理、摘要复核和整条命令墙钟。普通离线新增单测和离线测试包装命令仍逐项 ≤10.000 秒，含准备、子进程、断言和清理。不提前断电、不跳反例、不以旧授权签收。
- **实施期技术核实已完成。** T-02 以目标工具实测冻结完整 GNU 闭包、加载失败诊断和实际 pthread 调用。T-03 以两种加速器确认首错、内存余量和日志承载能力。详见[执行报告](../../reports/plan-158.md)。缺原件时先按原锁恢复，无法恢复则保留阻断，不能默换版本。
- **范围变化由用户决定。** 全局安装、改其他仓源码、变更主基线或验收语义、GICv3、图形窗口及其他扩围均须先说明原因并另获确认。原 ACL 授权不自动延用。
