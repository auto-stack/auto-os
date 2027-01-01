# AutoOS 低功耗设备与内核路线

**目标设计 r19 · 2027-01-02**。x86_64 已依次验证 [StarryOS](../roadmaps/autoos-kernel-ports.md#k-01) 和 [zCore](../roadmaps/autoos-kernel-ports.md#k-02) 的应用用例。ARM64 已在 [Spark 上完成轨道 1 全部闭环（K-05 A～E、PLAN-161 真实 WFI+GICv3、PLAN-162 zCore 可写块盘多窗会话、PLAN-163 StarryOS ARM64 零补丁复验）](#spark-arm64)，并完成[轨道 2 Phase 1–2（PLAN-164 / PLAN-165 原生纯 Rust DRM/KMS Wayland＋RQHost 合成器 `host/compositor`）](#31-原生-wayland-合成器与-rqhost)。自研内核采用「一套代码家族、双核分立、共享 `kernel/core/` 原语」架构（[设计 18](18-autokernel-architecture-and-rtos-integration.md)）：MCU RTOS（[PLAN-126](../plans/126-esp32-rtos-phase1.md) / `AK-01..02`）已在 S3/P4/C6 与 RV32 QEMU 闭环（仅待 Tab5 上板实测）；**MMU 框架核已完成首个可用里程碑 M1（`AK-03..AK-10`，`main @ 34eecf9`）**，M2（`AK-11..AK-15`）已规划就绪（见[AutoKernel 里程碑路线](../roadmaps/autokernel-mmu.md)）。

AutoOS 面向需要复杂应用能力、又受电池、内存和散热约束的设备。首个市场切入点是厂商控制应用的专用触控平板、便携终端和控制屏。这些设备需要触控、多应用或进程隔离、本地存储、联网和可靠更新，适合用同一业务流程直接对比出厂 Android。手表和眼镜沿用 AutoUI 的应用与交互模型，按各自硬件和负载决定运行哪些系统服务。

## 1. 三种部署形态

| 形态 | 系统边界 | 演进方向 |
|---|---|---|
| 宿主内外壳 | AutoOS 在 Windows、Linux 或 macOS 桌面会话内运行，宿主负责系统和物理显示 | 延续跨平台应用及桌面体验。各平台支持程度以对应交付为准。 |
| 独立系统外壳 | AutoOS 随设备启动，接入 Linux 或其他现有内核，负责应用会话、系统服务与设备体验 | Linux 继续承担产品发行和兼容性对照。StarryOS 与 zCore 按架构分别验证应用、会话和发行能力。 |
| 自有内核系统 | AutoOS 外壳和 Auto 自研内核共同组成系统 | MCU 上先做 `a2c` RTOS 与 `a2lv`／LVGL 外壳，随后在具备通用 MMU 的平台验证独立进程与系统服务。 |

**Aunix** 已有基于 NixOS 26.05 与 COSMIC 的 Linux 基线。x86_64 完成了空盘安装、脱介质启动和应用交互，ARM64 来宾完成了五款 A2R 应用的独立窗与 RQ 窗验证。现阶段 RQHost 作为 Wayland 客户端工作，AutoOS 原生合成器的独立会话与物理输出另行验收。[x86_64 装机记录](../reports/plan-109.md) · [ARM64 应用记录](../reports/plan-113.md) · [合成器设计](04-rqhost-platform-and-compositor.md)

<a id="kernel-ports"></a>

### 1.1 复用 Linux 用户空间适配现有内核

**首个问题是换掉内核后，同一份 Auto 程序能否运行、同一个 AutoUI 窗口能否接收点击并重绘。** 在同一指令集内固定应用二进制，在 Aunix 来宾中记录行为，再用 QEMU 全系统模式启动目标内核。每次分别记录内核、根文件系统、动态库、显示后端和应用身份。这样可以将指令集变化、缺库、系统调用差异和窗口输入问题分开定位。

| 适配对象 | 选型依据与约束 |
|---|---|
| x86_64 首期 [StarryOS](https://github.com/rcore-os/tgoskits/tree/dev/os/StarryOS) | 采用清华 rCore 社区的 TGOSKits 集成仓。StarryOS 复用 ArceOS 组件，提供面向 Linux 的进程、虚存、文件与系统调用。上游分别提供 [glibc 动态装载](https://github.com/rcore-os/tgoskits/tree/dev/apps/starry/glibc-dynamic-smoke)、[Alpine 上的 Weston](https://github.com/rcore-os/tgoskits/blob/dev/apps/starry/wayland/README_CN.md) 和 [NixOS Stage-2](https://github.com/rcore-os/tgoskits/tree/dev/apps/starry/nixos) 用例。三者使用各自的装配。AutoOS 首期实测见下文。 |
| x86_64 第二期、ARM64 首期 [zCore](https://github.com/rcore-os/zCore) | 使用能独立引导的内核及其 Linux 兼容接口。进入窗口兼容阶段时核对 [Unix 域套接字](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/net.rs#L38-L65) 和 [文件锁](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/file/fd.rs#L126-L143)。调研版本的流式本地套接字仍在注释中，文件锁检查描述符后直接返回成功。复验要观察第二个实例确实被拒，持有者退出后可以接管。LibOS 可辅助定位问题，交付记录单列独立内核结果。 |

**兼容边界分三层。** 应用层分别验直接 AC 生成的静态 ELF 和 A2R 动态链接的 Counter。独立窗由应用连接 Wayland，RQ 窗由应用通过本地 IPC 交给来宾中的 RQHost 显示。保留[包身份校验](../specs/release/linux-app-launch.md)、对端用户检查、共享映射和单实例互斥。会话层再验证桌面外壳、多应用与本地服务。发行层单独验证系统初始化、登录、设备管理、持久化和恢复。任何一层的结果只覆盖实测组合。

**首期实测**　[PLAN-125](../plans/archive/125-starryos-x86-64-native-counter.md) 在 TGOSKits `79fe5091`、x86_64 QEMU/KVM、q35 和 Weston DRM/pixman 下通过。与 Aunix 使用同一份直接 AC 原生 ELF 和 D06 r05 Counter。来宾原生程序输出与退出状态一致，独立窗和 RQ 窗均可递增、复位和重开。自动宿主由会话子进程托管器回收，显式宿主断连后客户端报告 `HostLost` 并退出。该结果限于单应用的最小图形会话。安装盘与 ARM64 分别验证。见[实测报告](../reports/plan-125.md)、[独立复审](../reviews/plan-125.md)和[平台限制](../plans/DEBTS.md#starryos-qemu-125)。

**会话实测**　[PLAN-144](../plans/archive/144-starryos-desktop-session.md) 在 StarryOS 的 Weston 会话中同时运行 AutoOS Shell 和 RQHost。原 D06 r05 工具缺少 Shell 入口。本次已通过[独立复审](../reviews/plan-144.md)的会话在原包旁增加一个从冻结源码编译的 Shell 程序，保留原来的 RQHost 和应用。Launcher 以 RQ 窗启动，按发行菜单派生独立应用窗口。已验证 Notes 与 Explorer 的输入归属、重开读回、AutoTerm 的 PTY、设置服务重启和会话退出。限于 x86_64 QEMU 的 root 实验环境。详见[报告](../reports/plan-144.md)及[装配限制](../plans/DEBTS.md#starryos-session-143)。自有合成器直驱和 zCore 会话仍需单独验证。

**StarryOS 普通用户桌面**　[PLAN-151](../plans/archive/151-starryos-desktop-usability.md) 将 [x86_64 离线装配](../../../auto-os-distro/docs/plans/OS-151.md) 独立于 Linux 发行入口。发行仓锁定底盘、内核、固件、离线运行时、桌面、RQHost 与冻结应用。AutoOS 在新盘逐项回读，以私有写层承载用户数据。OpenRC 启动 Weston 后由 UID 1000 运行 Shell 和应用。[r02 两次制包及同盘重启](../reports/plan-151.md#r02-修复后的验收)已通过[独立复审](../reviews/plan-151.md)。Dock 位置冷启动生效，默认图标避让。设置高亮、即时切换与正式登录仍见[未决项](../plans/DEBTS.md#starryos-usability-151)。

原版 [rCore](https://github.com/rcore-os/rCore) 已停止维护。StarryOS 的成绩只记在其自身名下。rCore 教程、uCore 与 Asterinas 保留为教学或技术参照。现有内核适配与 §4 的自研内核各有独立目标，分期与进展统一见[现有内核适配路线](../roadmaps/autoos-kernel-ports.md)。

<a id="spark-arm64"></a>

### 1.2 Spark 上的 ARM64 内核对照

**先回答一个问题。** 能在 Aunix ARM64 来宾中运行的 Auto 原生程序，换成独立引导的 zCore 后，能否直接执行并给出相同结果？Spark 负责 ARM64 构建、制盘和来宾验证。Windows 暂停这条开发线，保留 x86_64 专项回归和历史原件。两种架构复用源码与行为标准，分开固定二进制、工具链和运行记录。

| 环节 | 选择与依据 | 需要看到的结果 |
|---|---|---|
| 生成与对照 | 同一份 `linux_hello.at` 用直接 AC 路径生成一次静态 AArch64 ELF。Aunix 与 zCore 从各自核验过的只读载荷执行同一制品 | 两个来宾执行前均校验相同 SHA-256。监督进程分别记录子进程、标准输出、标准错误和退出原因 |
| 独立启动 | zCore 使用 Linux 兼容模式、UEFI、单 vCPU 和内嵌 SFS，先保留上游原版。固件、启动器、配置、内核与实际根盘一起锁定 | 早期日志、定时中断与唤醒、首个用户进程、根盘标记逐项可见。宿主 Linux 和 LibOS 的记录只用于诊断 |
| 中断与加速 | 先以 TCG、Cortex-A72、GICv2 建立参照，再用相同启动制品切到 KVM、host CPU 和 QEMU 用户态 GICv2 | 从目标 QEMU 实例核对加速状态，并在来宾中验证中断和进程执行。TCG 单列功能结果，KVM 承担正式验收 |
| [Linux 兼容接口](#spark-linux-abi) | 同一套 GNU 动态程序先在 Aunix 上建立预期，再在 zCore 上复验 | 验证装载与线程隔离，跟踪进程、连接、文件与映射从创建到释放的全过程 |
| 扩展到窗口 | C 通过后再按 ARM64 锁定实际应用包、显示、输入和运行库 | D 验独立窗的真实交互，E 验 RQ 窗的通信、宿主启动与回收 |

[接收探针](../guides/spark-zcore-arm64-handoff.md#spark-receipt)确认了 GIC-400 的地址布局。[PLAN-153 实测](../reports/plan-153.md)在 Aunix KVM、独立 zCore TCG 及连续三次 zCore KVM 冷启动中直接执行同一份静态 Auto ELF，输出和退出状态一致。错盘、错误双流、非零退出和异常终止均被拒绝。zCore 使用单核、用户态 GICv2 和相同的 UEFI 启动制品，跳过固件菜单等待，内核经 PL011 输出。适配覆盖两处栈对齐、固定地址映射、终止语义和启动取证。

**2026-12-31 WFI 空闲唤醒与 GICv3 闭环（关闭 `#zcore-arm64-153`）**：[PLAN-161 r1](../plans/archive/161-spark-zcore-arm64-wfi-wakeup.md)（[执行报告](../reports/plan-161.md) · [独立终审](../reviews/plan-161.md#review-01)）通过对照实证将用户态 GICv2（`kernel-irqchip=off`）的 `WFI` 卡死定位至 Linux KVM `!irqchip_in_kernel` 无内核态 VGIC（`CNTP`、`CNTV` 乃至独立 `QEMU_EFI.fd` 均复现），增量合入 `0029`–`0030` 补齐 ARM64 GICv3 驱动（`GICD`+`GICR`+`ICC_*_EL1`，启动期按 `GICD_PIDR2` 自动探测 GICv2/GICv3）、统一 `CNTV`（IRQ 27）并撤除 `0007` 轮询权宜恢复真实 `cortex_a::asm::wfi()`（反汇编确证 `d503207f wfi`）。Spark 原生内核态 KVM GICv3 下 20×50 ms 重复空闲唤醒 3 轮冷启全过（`1.831～1.944 s`），空闲 CPU 占空比从轮询基线 **83.1%** 降至 **1.96%–4.90%**，同份二进制在 GICv3/GICv2 TCG 及 PLAN-160 完整 23 冷启 Counter RQ 回归中全过（全部 18 次 KVM 例 `1.008～4.854 s` ≤ `10.000 s`，自动监听 `66～102 ms`），正式关闭 [验证债务](../plans/DEBTS.md#zcore-arm64-153)。低功耗深睡与实体板驱动仍另行验收。

**2026-12-31 可写块盘持久化与多应用桌面会话闭环（对标 K-03）**：[PLAN-162 r1](../plans/archive/162-spark-zcore-arm64-writable-session.md)（[执行报告](../reports/plan-162.md) · [独立终审](../reviews/plan-162.md#review-01) · [受测边界](../plans/DEBTS.md#zcore-arm64-162)）在 `0001`–`0030` 零改动基础上增量合入 `0031-arm64-writable-data-sfs.patch`，保留只读根盘 `rootfs.sfs`（`ReadOnlyFs`/`ReadOnlyINode` 干净拒写 `errno=5`），自动挂载第二块可写 VirtIO-Blk SFS 数据盘至 `/data`（512 B 写穿透 + 真实 `VIRTIO_BLK_T_FLUSH = 4` + `sys_sync`/`fsync`/`fdatasync` 刷盘），并交付 `1024×600` 多窗口 Wayland 合成器（`compositor_multi.c`）与可持久化应用 `notes_pad.c`。在 Aunix KVM、zCore TCG 与连续两轮 zCore KVM GICv3 双冷启（正式 `formal08` 与独立复审 `review162-01` 各 9 次冷启）中验证双窗并发（自动 RQHost `autonix-counter` + `notes_pad`）、焦点切换、独立关窗回收及跨全新 QEMU 冷重启 `data.sfs` 原子落盘读回与逐像素一致；全部 KVM 冷启 `1.611～5.514 s`（≤ `10.000 s`）、自动 RQHost 监听 `123～276 ms`（≤ `5000 ms`）、WFI 空闲占空比 `2.94%–3.92%`（≤ `35%`），12/12 隔离变异反例全部拦截。

**2026-12-31 StarryOS ARM64 K-01 → K-03 零补丁复验闭环（轨道 1 收官）**：[PLAN-163 r1](../plans/archive/163-spark-starryos-arm64-replay.md)（[执行报告](../reports/plan-163.md) · [独立终审](../reviews/plan-163.md#review-01) · [受测边界](../plans/DEBTS.md#starryos-arm64-163)）基于上游锁定提交 `rcore-os/tgoskits@79fe5091`（与 x86_64 PLAN-125 同源，**0 份上游内核补丁**），在 Spark ARM64 KVM（`-machine virt,gic-version=3,its=off -accel kvm -cpu host -smp 2`）与 TCG 下直接引导 `aarch64-unknown-none-softfloat` 内核及 Alpine 3.23.8 + 冻结 Nix/AutoOS NVMe ext4 根盘，逐字节复用冻结 AArch64 `hello-ac.elf`、`autonix-counter`、`counter-bad`、`ui-desktop`、`auto-ui-tool`、`adopt`、`ipc_probe`、`wfi_probe`、`compositor_multi`、`notes_pad`。正式批次 `formal06`（`87.197 s`）与独立复审 `review163-01`（`81.545 s`）各 10 次冷启全过：K-01 原生 14 B、4 项包预检、UID 1000 `ipc`/`rights` 及 `wfi_probe`（20×50 ms，单步 `50.1–53.5 ms`）全过；K-02 独立窗 2 轮（`0→1→2→Reset 0→关窗→重开 0`）与显式 `F8 → SIGTERM → HostLost` 清屏全过；K-03 连续两轮 KVM + 1 轮 TCG 完成双窗并发（自动 RQHost KVM `100–131 ms`、TCG `704–757 ms`，`adopt bad_desc=0`）及跨全新 QEMU 冷重启 NVMe ext4 落盘读回与现场 Aunix KVM 像素逐位一致，18/18 隔离变异反例全部拦截。至此轨道 1（zCore 与 StarryOS ARM64 适配深化）全部闭环归档；后续转向实机选板与自有合成器/发行集成。分期和当前状态见 [K-05](../roadmaps/autoos-kernel-ports.md#k-05)。

<a id="spark-linux-abi"></a>

#### K-05 C · 两个内核执行同一套 GNU 动态程序

**第三轮独立终审通过，已归档。** [PLAN-158 r1（原实施编号 PLAN-156）](../plans/archive/158-spark-zcore-arm64-linux-abi.md)先把窗口启动依赖拆成能单独复现的 Linux 接口，再用同一组进程把它们串起来。保留 A、B 的静态 Auto 程序作回归。C 的新增载荷是带私有共享库的 AArch64 GNU PIE 和测试助手。它们可以验证用户态 ABI，不能据此宣布 AutoUI、Wayland 或完整 GNU 用户空间已经可用。

**保留 Aunix 的加载路径。** [PLAN-111](../reports/plan-111.md) 在 Aunix 目标编译时使用固定 Nix 解释器和运行库搜索路径。PLAN-153 基盘中仍有同版 glibc。C 让两端直接执行同一 ELF，保留绝对 `PT_INTERP`，按各对象的 `DT_RUNPATH` 查找直接依赖。Aunix 读取原基盘与只读载荷盘，zCore 从内嵌 SFS 的相同绝对路径读取同字节文件。比较进程实际映射和函数结果，禁止借宿主库、手工启动解释器或靠环境变量补库。[加载器搜索规则](https://man7.org/linux/man-pages/man8/ld.so.8.html)

| 边界 | 本期验证的语义 | 能区分错误实现的观察 |
|---|---|---|
| 内核与 GNU 加载器 | 内核分别映射主程序和解释器，按主程序构造初始栈，先进入解释器。由 GNU 加载器完成动态重定位、装库和 TLS 初始化 | 缺解释器时调用者能在旧进程映像中继续运行。缺私有库时解释器已经执行，但进不了主程序。[Linux ELF 装载](https://github.com/torvalds/linux/blob/v6.12/fs/binfmt_elf.c) |
| 线程与等待 | 每个线程有自己的线程指针和 TLS。退出线程清除 TID 并唤醒等待者。进程退出由直接父进程或指定的后代回收者收取 | 两个并存的线程阻塞再恢复仍读到各自的值。唤醒数、超时、等待状态和第二次回收能互相核对。[glibc 的 join 路径](https://codebrowser.dev/glibc/glibc/nptl/pthread_join_common.c.html) |
| 本地通信 | 非零身份的进程经路径型 Unix 流套接字相连。内核提供连接时的对端凭据。用户态比对身份后才交付数据 | 双方读到真实对端，错误身份在传数据前被拒。传 fd 后，发送者关闭原描述符，接收者仍能操作已去名的文件。[Unix 套接字](https://man7.org/linux/man-pages/man7/unix.7.html) |
| 文件、映射和锁 | 描述符表项保存关闭标记，打开文件描述保存偏移及锁归属，共享映射按文件对象和页偏移关联。三者分别管理寿命 | 关 fd 后映射仍互见，私有写入不外泄。复制 fd 后关一份仍持锁，独立打开者直到解锁或最后引用释放才能接管。[映射](https://man7.org/linux/man-pages/man2/mmap.2.html) · [文件锁](https://man7.org/linux/man-pages/man2/flock.2.html) |

**与应用的接点。** [Linux 启动规范](../specs/release/linux-app-launch.md)保留 RQ 会话入口。AutoUI 的 [transport.rs](https://github.com/auto-stack/auto-ui/blob/8909a68b721e85bf21a348e9486b166a57be5c3b/crates/auto-ui-runtime/src/ui/desktop_protocol/transport.rs) 在连接和接受两侧核对 UID，以非阻塞独占锁争用单实例。[shm.rs](https://github.com/auto-stack/auto-ui/blob/8909a68b721e85bf21a348e9486b166a57be5c3b/crates/auto-ui-runtime/src/ui/desktop_protocol/shm.rs) 按名称打开普通文件，先查长度，再映射共享段。C 分开验收这条路径和 `SCM_RIGHTS` 传递路径，再验证所收 fd 能直接映射。单独通过传 fd 不能说明按名重开可用。真实安装、窗口、事件循环及宿主就绪时限留给 D、E。

zCore 的起点是 [A、B 七份补丁](../../experiments/zcore/arm64/patches/README.md)。按 Aunix 对照与 ARM64 首错逐项加补丁，保留改动前的复现和修复后的反例。[K-02](../reports/plan-142.md) 的 x86_64 寄存器、图形驱动和调度优化不随通用逻辑移植。单核、用户态 GICv2 与测试调度器的空闲轮询限制继续有效。

**2026-12-31 终审交付。** 在 A、B 七补丁上增加[七份 ARM64 补丁](../../experiments/zcore/arm64/abi/patches/README.md)，从干净源码重放。GNU PIE 使用 glibc 2.42-100，主程序依赖私库和 libc，libc 再依赖固定解释器。[返工十轮](../reports/plan-158.md#repair01)与[第三轮独立终审十轮](../reviews/plan-158.md#review-03)中，Aunix KVM、zCore TCG 和连续三次 zCore KVM 都完成了 17 个场景。另五轮单独检验外盘与静态错误程序。栈保护与释放按原始调用和页表结果核实。新增退出场景中，正常和致命退出均保留对端读写能力，最后一方被回收后共享对象的强引用归零。联合验证使用同一组进程先按名建图，再按收到的 fd 建图，确认关 fd 后仍能双向更新，清理后第二实例重建连接并接管。当前共享仅覆盖同时存在的固定大小文件视图，未证明写回、跨进程 futex 或完整权限模型。见[复跑说明](../../experiments/zcore/arm64/abi/README.md)、[执行报告](../reports/plan-158.md)和[债务](../plans/DEBTS.md#zcore-arm64-156)。

<a id="spark-counter-window"></a>

#### K-05 D · ARM64 Counter 独立窗（独立终审通过，已归档）

[PLAN-159 r1](../plans/archive/159-spark-zcore-arm64-counter-window.md)（[执行报告](../reports/plan-159.md) · [独立终审](../reviews/plan-159.md#review-01)）承接 K-05 C，冻结同一份 AArch64 纯 Wayland `autonix-counter` 安装包与安装校验入口，在 14 份基线补丁之上增量合入 10 份 ARM64 图形、输入、事件循环与按需分页补丁（`0015`～`0024`），经 VirtIO-MMIO GPU（`/dev/fb0` 含刷新）、VirtIO-MMIO 输入（`/dev/input/event0` + GIC-400 SPI IRQ）、只读 VirtIO-Blk SFS 页缓存与来宾内单窗 Wayland 合成器，在 Aunix ARM64 KVM（guest 12.643 s / 复审 12.807 s）、独立 zCore ARM64 TCG（38.032 s / 复审 35.741 s）及连续三次 zCore KVM 冷启动（9.691～11.151 s / 复审 9.852～11.499 s）中全部通过真实独立窗交互（`0 → 1 → 2 → Reset 0 → 关窗 → 新 PID 重开 0`，跨平台像素一致）、预检正反例及静态 `hello-ac.elf` 回归。

<a id="spark-counter-rq"></a>

#### K-05 E · ARM64 Counter RQ 窗（独立终审通过，已归档，K-05 A～E 闭环）

[PLAN-160 r1](../plans/archive/160-spark-zcore-arm64-counter-rq.md)（[执行报告](../reports/plan-160.md) · [独立终审](../reviews/plan-160.md#review-01) · [受测边界](../plans/DEBTS.md#zcore-arm64-160)）逐字节复用 PLAN-159 的纯 Wayland AArch64 `autonix-counter`、`counter-bad`、`compositor` 与 `hello-ac.elf`，补齐 `host/desktop/src/{linux_pkg.rs, ace_host.rs}` 的 AArch64 ELF/ABI 包校验，新增冻结纯 Wayland `auto-ui-tool`（`rqhost`）与 `ui-desktop`，并在 24 份基线补丁之上增量合入 4 份 ARM64 补丁（`0025`–`0028`：边界加固、`UnixStream::shutdown`、进程退出时 `Weak<UnixStream>` 唤醒阻塞线程以及 64 KiB 多扇区 DMA `VirtIoBlk` + 16 页预读）。正式验收 `formal02/suite` 与独立终审 `review160-01/suite` 在 Aunix KVM（16.769 s / 18.480 s）、zCore TCG（`rq` 29.010 s / 32.010 s、`explicit` 16.747 s / 18.631 s）及连续两轮 zCore KVM × 9 例 / 20 次冷启动中全部通过，每例端到端 **1.524～4.803 s**（复审 **1.045～4.493 s**，均 ≤ 10.000 s），4 次 KVM 自动 RQHost 监听 **66～95 ms**（复审 **68～84 ms**，均 ≤ 5000 ms），跨平台像素逐像素一致，16/16 隔离变异反例全部拦截。至此 K-05 核心五阶段（A～E）全部闭环归档。

## 2. 低功耗 Linux 设备发行

在固定板型上，使用有可维护板级支持的 Linux，保留启动链、触屏、显示、存储、联网和业务所需的硬件加速。启动必需的驱动可内建或由 initramfs 提供，选配设备使用与内核构建绑定的模块和固件，无关的旧驱动通过 Kconfig 排除。镜像封装可以从 Buildroot 或等效的板级构建流程起步。先用板厂系统确认哪些驱动和电源状态可用，再按发布依赖收缩用户空间和内核配置。 [Linux Kbuild](https://docs.kernel.org/kbuild/makefiles.html) · [Buildroot 手册](https://buildroot.org/downloads/manual/manual.html)

| 设备 | 初期系统形态 | 低功耗机制 |
|---|---|---|
| 专用平板与触控终端 | ARM64 Linux＋AutoOS。多窗口设备使用原生 Wayland 合成器，固定全屏界面可用 LVGL 直显 | 硬件视频解码、按需重绘、遮挡降频、设备休眠与触摸或按键唤醒 |
| 手表 | Linux 主处理器承担复杂应用，常开协处理器可运行 RTOS | 协处理器处理采样、计步、抬腕和简单表盘，主处理器按需唤醒 |
| 眼镜 | 提示型眼镜保留本地显示、输入和时延敏感处理，复杂任务可交给手机或计算盒。独立式设备按需配置 GPU、ISP、编解码器和 NPU | 控制显示点亮时间和工作负载，按实际延迟与能耗选择本地处理或外接计算 |

专用设备镜像优先装配预编译应用、精简系统服务和必要硬件支持。厂商自管应用时，Android 应用运行时和框架由业务兼容需求决定；有 APK 依赖的产品另行评估。量产交付需要可恢复启动、签名更新和回滚。几十 MB 或 **小于 100 MB 的压缩启动镜像**可作为首版探索预算，模块与固件、安装占用、运行内存和能耗各有独立口径。Tiny Core 17.1 的 x86-64 图形 ISO 约 42 MB，约 7.1 MB 的压缩内核属于量级参考。 [Tiny Core 发布文件](https://mirrors.aliyun.com/tinycorelinux/17.x/x86_64/release/) · [内核与模块体积](https://mirrors.aliyun.com/tinycorelinux/17.x/x86_64/release/distribution_files/) · [Android 系统架构](https://source.android.com/docs/core/architecture) · [RAUC 更新与回滚](https://rauc.io/)

第一块板优先验证显示、触摸、硬解、设备电源管理和深睡唤醒。保持面板亮度、分辨率、刷新率、无线状态和业务步骤一致，对比出厂 Android 与 Aunix。观察空闲与业务峰值内存、熄屏待机功耗、唤醒到交互时间和单项业务能耗；报告启动镜像与模块固件体积。界面空闲、后台轮询、传感器上报和无线同步的频率需要一并纳入测量。 [Linux 设备电源管理](https://docs.kernel.org/driver-api/pm/devices.html) · [Android 设备功耗测量](https://source.android.com/docs/core/power/component)

手表和眼镜的协处理器路线依赖设备的缓冲、唤醒和通信能力。对支持异构多核的 SoC，可以参考 OpenAMP `remoteproc`／RPMsg 和商用可穿戴平台的常开设计。设备侧角色可以先限定为传感器批处理、唤醒和简易显示，再按功耗收益扩展。 [OpenAMP](https://openamp.readthedocs.io/en/v2026.04.0/protocol_details/components.html) · [Snapdragon W5+](https://www.qualcomm.com/wearables/products/snapdragon-w5-plus-gen-1-wearable-platform) · [Snapdragon AR2](https://www.qualcomm.com/xr-vr-ar/products/ar-series/snapdragon-ar2-gen-1-platform)

## 3. AutoUI 绘制与物理显示

AutoUI 的组件、交互和应用状态可以跨平台复用。绘制与显示是两个决策。CPU、GPU 或 2D 引擎先生成像素；显示控制器通过 DRM/KMS 扫描输出缓冲区，并可在硬件能力允许时实时混合多个平面。面板仍按自身显示模式工作，降低刷新率和面板自刷新需另验。

| 绘制路径 | 适用条件与边界 |
|---|---|
| Iced＋wgpu/Vulkan 或 wgpu/GLES | 板上驱动成熟、分辨率较高或有复杂多窗口场景。按实际 Iced 功能和目标驱动验证 GLES 兼容、内存与能耗。 |
| `a2lv`／LVGL＋DRM/KMS | 固定全屏或小屏设备。先用软件绘制建立基线，合适时加 EGL/OpenGL ES 或 LVGL 已提供的硬件绘制后端。 |
| 厂商 2D／2.5D 后端 | VG-Lite、NemaGFX 按实际能力加速矢量绘制，RGA、PPA 等适合缩放、旋转、搬运和混合。板级适配走现有驱动或加速库，按操作保留软件回退。独立 2D 引擎只有通过驱动提供相应标准 API 或由专门集成调用时，相关硬件能力才会被使用。 |

NPU 用于识别等推理服务，视频解码由编解码硬件承担；这些服务产生的内容可以进入显示路径。软件绘制适合小且低频变化的区域，高分辨率滚动和混合可能由 GPU 以更低能耗完成。按同一场景实测选择。 [wgpu 27 后端](https://docs.rs/crate/wgpu/27.0.1/features) · [LVGL DRM 直显](https://lvgl.io/docs/open/9.4/details/integration/embedded_linux/drivers/drm.html) · [LVGL 绘制后端](https://lvgl.io/docs/open/main-modules/draw/draw_units) · [Rockchip RGA](https://github.com/airockchip/librga/blob/main/docs/Rockchip_Developer_Guide_RGA_EN.md) · [ESP32-P4 PPA](https://lvgl.io/docs/open/integration/chip_vendors/espressif/hardware_accelerator_ppa)

现有 RQHost 的默认渲染器为 tiny-skia，桌面宿主的媒体构建仍启用 `mpv-widget`。运行时选择与发行镜像的编译依赖分别核算。首块板可用同一套设置页、列表滚动和视频叠字，比较 GPU、软件与 LVGL 直显的空闲功耗、任务能耗、触摸到显示延迟、内存和缓冲区拷贝次数。 [RQHost 默认后端](../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/rqhost.rs#L1748) · [桌面宿主依赖](../../host/desktop/Cargo.toml#L16) · [AutoUI 后端设计](../../../auto-lang/docs/design/08-ui-systems.md)

### 3.1 原生 Wayland 合成器与 RQHost

AutoOS 原生 Linux 会话计划由自有 Wayland 合成器替代 `cosmic-comp`，兼顾系统窗口管理和 RQHost。复用 Smithay 的 Wayland、DRM 与 seat 基础设施，AutoOS 负责窗口策略、显示分配和设备功耗策略。标准 Wayland 应用提交像素缓冲区，RQ 应用提交绘制命令并由宿主重放，两路在输出阶段汇合。COSMIC 内的嵌套验证覆盖协议及两路应用共存，物理平面分配由控制输出的合成器在 DRM/KMS 会话验证。 [AutoOS 原生宿主路线](../../../auto-lang/docs/plans/reports/509-smithay-route-verdict.md) · [RQHost 与 compositor 边界](04-rqhost-platform-and-compositor.md) · [Smithay DrmCompositor](https://smithay.github.io/smithay/smithay/backend/drm/compositor/index.html)

```text
Wayland 应用 → 像素缓冲区导入 ──────────────┐
RQ 应用     → 绘制命令 → 宿主重放成缓冲区 ──┼→ 统一场景 → 输出路径选择 → DRM/KMS
视频解码器  → 独立视频缓冲区 ───────────────┘
```

**输出层保留独立缓冲区。** 全屏内容、视频和光标保留各自的缓冲区及可见区域、层序、像素格式、modifier 和同步信息，由输出层按物理输出分配。普通 RQ 控件可合绘到同一缓冲区。RQ 绘制命令需要先栅格化，能参与直出的产物是板上能导出或导入为 DRM framebuffer 的缓冲区。Smithay 现有文档中的默认直出描述以 Wayland buffer 为主，RQ 导出、格式协商与 renderer 互操作需要单独验证。 [Smithay 缓冲区资格](https://smithay.github.io/smithay/smithay/backend/drm/compositor/index.html) · [Linux 像素缓冲区交换](https://docs.kernel.org/userspace-api/dma-buf-alloc-exchange.html)

**先验证直出，再分配多个平面。** 从单个不透明全屏 surface 的主平面直出开始，下一步做视频平面配合 UI 或光标平面。用 KMS atomic test 检查实际组合，覆盖缩放、旋转、重叠与格式限制。组合不满足约束时用 GPU 合成；静态内容可以缓存合成结果，减少重复提交与显存读写。`dma-buf` 支持和同步围栏、buffer release、设备挂起恢复一起验收，避免通过整帧回读或拷贝把收益抵消。 [Linux DRM/KMS](https://docs.kernel.org/gpu/drm-kms.html) · [Linux DMA-BUF 同步](https://docs.kernel.org/driver-api/dma-buf.html) · [Android Hardware Composer](https://source.android.com/docs/core/graphics/hwc)

**功耗和正确性一起验收。** 用实际 KMS 状态或宿主日志核实平面分配，以同板同场景强制 GPU 合成作对照。覆盖全屏切换、视频叠字、弹窗出现和消失、遮挡、分辨率或旋转变化及挂起恢复。检查屏幕内容、触摸延迟、掉帧、拷贝次数和整机能耗。处理内容变化和刷新同步的同时，检查静止、熄屏和后台窗口是否持续唤醒 CPU 或 GPU。 [Weston 平面分配观测](https://wayland.pages.freedesktop.org/weston/toc/libweston/log.html)

**2027-01-01 轨道 2 Phase 1–2 实测交付（[PLAN-164](../plans/archive/164-spark-native-drm-wayland-compositor.md) · [PLAN-165](../plans/archive/165-spark-compositor-phase2.md) · [复审 165](../reviews/plan-165.md#review-01) · [受测边界](../plans/DEBTS.md#compositor-drm-164)）**：已在 `host/compositor` 交付独立纯 Rust 原生 Wayland + Linux DRM/KMS Atomic Modesetting 合成器 `auto-compositor`（`856,928 B`，`NEEDED` 仅 `libc.so.6` + `libgcc_s.so.1`，零 COSMIC / Weston / `/dev/fb0` / `libdrm.so` / `libwayland-server.so` / `libxkbcommon.so`，16/16 离线 Rust 单测通过）。同一份冻结 ARM64 二进制在 **Aunix ARM64 KVM（Linux 6.18 `/dev/dri/card0`）** 与 **StarryOS ARM64 KVM（零补丁 `tgoskits@79fe5091` `/dev/dri/card0`）** 上均通过 Phase 1（7 次冷启 `formal03` `57.616 s` / 复审 `62.770 s`）与 Phase 2（6 次冷启 `formal01` `46.792 s` / 复审 `review165-01` `34.971 s`）：实证全屏主平面直出与真实 `PRIME` + `zwp_linux_dmabuf_v1` 零拷贝直出（`dmabuf_direct_commits=2`）→ 弹窗合成回退 → 恢复直出 → 静止 `idle_commits=0`、`--force-composite` 跨模式与跨内核逐像素一致、透明全屏 `ARGB8888` 拒直出与 `set_opaque_region` 放行、多平面枚举/硬件光标预检与软件回退、纯 Rust XKB v1 物理键盘文本输入（`aUtOS-165`）与 `wl_data_device_manager` 管道剪贴板、标准 Wayland + 自动 RQHost 共存与 `SIGKILL` 故障隔离、StarryOS 两轮跨冷重启持久化，以及 `F11`/`F12` 真实原子 `ACTIVE=0/1` DPMS 休眠零提交与唤醒恢复（两阶段各 18/18 隔离变异反例全部拦截）。后续面向实机选板扩展 GPU EGL/Vulkan 渲染零拷贝、硬件视频叠加/光标实板平面与实机功耗对比。

## 4. 自研内核与兼容范围

**维护一个自研内核代码家族，构建两种系统形态。** MCU 首版运行静态装配的单核 RTOS，有通用 MMU 的 SoC 和 PC 共用进程型内核路线。两种形态复用能保持相同语义的代码、测试和 AutoOS 应用服务接口。调度策略、地址空间、进程生命周期和驱动后端按各自的机制实现。具体板卡、资源预算和首批应用由各实施阶段冻结。

### 4.1 公开内核提供的设计参照

| 项目 | 公开实现能说明什么 | AutoOS 的取舍 |
|---|---|---|
| FreeRTOS、Zephyr、RT-Thread | FreeRTOS 提供小型实时调度与同步机制。Zephyr 提供设备模型、板级配置和电源管理，其 POSIX 应用通常与内核组成同一个固件镜像。RT-Thread 的内核对象与设备服务有明确归属。 | 用 FreeRTOS 做单核抢占和超时的行为对照，用 Zephyr 检查设备初始化、依赖与休眠，用 RT-Thread 参考系统服务组织。[FreeRTOS 调度](https://developer.freertos.org/Documentation/02-Kernel/02-Kernel-features/01-Tasks-and-co-routines/04-Task-scheduling) · [Zephyr POSIX 模型](https://docs.zephyrproject.org/latest/services/portability/posix/overview/index.html) · [Zephyr 电源管理](https://docs.zephyrproject.org/latest/services/pm/index.html) · [RT-Thread 内核设计](https://www.rt-thread.io/document/site/programming-manual/basic/basic/) |
| NuttX／openvela、Tock、BlueKernel | NuttX 有可裁剪 VFS、POSIX 接口及平坦、受保护和独立 ELF 构建，openvela 用它组合产品系统。Tock 展示用 MCU 硬件约束隔离应用的办法。BlueKernel 提供 Rust 内核与 POSIX 接口的另一种实现。 | NuttX 是 MCU 到类 Unix 的主参考。ESP32-S3 的独立 ELF 模式使用芯片专用的 Flash／PSRAM 映射与权限机制，隔离能力按板型和威胁模型验收。有隔离需求的 MCU 可借鉴 Tock 的保护边界。[NuttX ESP32-S3](https://nuttx.apache.org/docs/latest/platforms/xtensa/esp32s3/index.html#memory-protection-and-build-modes) · [NuttX 文件系统](https://nuttx.apache.org/docs/latest/os/filesystem/index.html) · [openvela](https://github.com/open-vela) · [Tock](https://book.tockos.org/doc/design) · [BlueKernel](https://github.com/vivoblueos/kernel) |
| OpenHarmony 与 Linux NOMMU | OpenHarmony 开放方案按设备等级提供 LiteOS-M、LiteOS-A 与 Linux。Linux 同一源码体系保留无 MMU 配置，其 `fork` 和 `mmap` 等行为受硬件约束。华为商用 HarmonyOS NEXT 的公开描述另有自身内核路线。 | 两种做法都可共享上层平台能力。按内存保护、实时性和隔离要求选择构建形态，以公开实现判断机制和边界。[OpenHarmony 内核](https://github.com/openharmony/docs/blob/master/en/readme/kernel.md) · [LiteOS-A 与 LiteOS-M](https://github.com/openharmony/docs/blob/master/en/device-dev/kernel/kernel-small-overview.md) · [HarmonyOS NEXT 公告](https://www.huawei.com/cn/news/2024/9/hc-harmony-os-innovation) · [Linux NOMMU](https://docs.kernel.org/admin-guide/mm/nommu-mmap.html) |
| ArceOS／StarryOS、rCore 系列 | ArceOS 的模块基础可供 unikernel 和 StarryOS 宏内核使用，AxVisor 也在其基础上构建。rCore-Tutorial 将 RISC-V 页表、进程和 VirtIO 拆成可复现阶段，zCore 展示另一套内核接口。 | 学习同一代码家族如何组合不同系统，也借鉴教学验证序列。AutoOS 的自研产物由自身实现和正式测试确认。[ArceOS](https://github.com/arceos-org/arceos) · [StarryOS](https://github.com/rcore-os/tgoskits/tree/dev/os/StarryOS) · [AxVisor](https://github.com/arceos-hypervisor/axvisor) · [rCore 教程](https://rcore-os.cn/rCore-Tutorial-Book-v3/) · [zCore](https://github.com/rcore-os/zCore) |
| QNX、seL4／LionsOS、Zircon／Starnix、Asterinas | QNX 和 seL4 体系展示将服务移到隔离域后的组织方式。Zircon 提供进程、地址空间和 IPC，Starnix 单独承接 Linux 用户态接口。Asterinas 用 Rust 将内核底层约束与 Linux 兼容实现分层。 | 从第一版明确上下文、资源和权限边界。MMU 版可先将关键 I/O 放在内核或受信任服务中，按故障隔离、吞吐及延迟实测逐项迁出。Linux 兼容层按真实应用扩展，驱动支持单独实证。[QNX 微内核](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/kernel.html) · [seL4 Microkit](https://docs.sel4.systems/projects/microkit/) · [LionsOS](https://www.lionsos.org/docs/) · [Zircon](https://fuchsia.googlesource.com/fuchsia/+/HEAD/docs/concepts/kernel/README.md) · [Starnix](https://fuchsia.dev/fuchsia-src/concepts/starnix) · [Asterinas 论文](https://www.usenix.org/conference/atc25/presentation/peng-yuke) · [Asterinas 兼容表](https://asterinas.github.io/book/kernel/linux-compatibility/index.html) |
| FreeBSD、Redox | FreeBSD 的同一系统支持 ARM64 和 x86-64，并将 Linux 二进制兼容作为可选能力。Redox 以 Rust 微内核和用户态系统服务构建类 Unix 桌面。 | 用 FreeBSD 对照跨硬件移植与兼容层的维护边界，用 Redox 对照用户态驱动和系统服务的装配成本。[FreeBSD 平台](https://www.freebsd.org/platforms/) · [FreeBSD Linux 兼容](https://docs.freebsd.org/en/books/handbook/linuxemu/) · [Redox 微内核](https://github.com/redox-os/book/blob/master/src/microkernels.md) · [Redox 用户态服务](https://github.com/redox-os/book/blob/master/src/user-space.md) |

### 4.2 源码、构建形态与兼容边界

| 装配边界 | 共享部分 | 依目标实现 |
|---|---|---|
| 应用和系统服务 | AutoUI 的应用状态与交互语义，时钟、设置、消息和设备能力查询等服务接口及行为测试。通过适配层支持 Aunix、Windows 仿真和自研内核。 | MCU 静态绑定本地实现，MMU 形态可经系统调用或 IPC 调用服务。储存语义以具体服务合同为准，硬件能力由目标明确报告。[AutoOS 系统能力设计](11-autoos-capability-system.md) |
| 可移植内核机制 | 优先验证单调时间、超时比较、有界队列、事件记录和诊断。等待队列及调度数据结构在中断、并发和对象生命周期语义一致时共享。 | MCU 需要有界的内存使用、允许阻塞的上下文和唤醒路径；MMU 形态增加进程地址空间、权限、用户内存访问校验和故障回收。SMP 以及跨核同步可由 MMU 形态按实际目标引入。 |
| 架构和板级接入 | 共享时钟、异常与中断控制、任务上下文、设备 I/O 的接口语义。 | 启动、汇编保存恢复、系统调用入口、MPU／PMP 或页表及 TLB、DMA 和电源域依架构或板型实现。SoC 和 PC 共用进程模型，通过不同的引导、枚举、显示和设备驱动接入。[RISC-V 特权架构](https://docs.riscv.org/reference/isa/priv/supervisor.html) |

首批固件以编译期装配为主，用 Auto 实现内核主体。`a2c` 先证明裸机链接、启动和中断场景所需的生成物合同。架构入口可以用小段 C／汇编，来源与依赖按所选工具链记录。Windows 仿真用宿主时钟或虚拟时钟运行同一份可移植机制，CPU 上下文与真实抢占由 QEMU 和实机验证。[a2c 现有认证入口](../../../auto-lang/docs/specs/auto-test-case/a2c-hir-scalar-certification.md) · [ESP32-S3 QEMU](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/tools/qemu.html)

原生 AutoOS 服务接口先随实际应用建立。第三方源码通过按需补齐的 POSIX API 重新编译，Linux 二进制 ABI 单独考察系统调用、对象语义、文件接口与所需应用。混合 SoC 上，Linux 主核与 Auto RTOS 协处理器可同时承担产品任务。首个协作场景建议采用传感批处理和唤醒，让 Linux 实机验证复杂应用和驱动，协处理器实机验证时延和待机收益。[OpenAMP](https://openamp.readthedocs.io/en/v2026.04.0/openamp/overview.html) · [Linux 内核驱动接口](https://docs.kernel.org/process/stable-api-nonsense.html)

### 4.3 自研内核候选里程碑

[PLAN-126 · ESP32 RTOS 第一阶段实施计划](../plans/126-esp32-rtos-phase1.md)覆盖 MCU 基线、独立启动、FreeRTOS 对照、Auto/a2c 与 C／汇编分工，以及 Windows 原生、QEMU 和同板实机的验收。

| 阶段 | 状态与首个可验证结果 |
|---|---|
| MCU 基线与工具链 | ✅ **内核/仿真闭环（待 Tab5 真机）**：`kernel/rtos/` 收编 AutoOS v2 RTOS，与 `kernel/core/` 共享原语、协程执行器及 CRC-16 跨核 RPC，Host/S3/P4/C6 零 libc 闭包、10k 压测与 RV32 QEMU 全绿。 |
| 自研 MMU 内核 **M1**（`AK-03` → `AK-10`） | ✅ **已达成（`34eecf9`）**：ARM64 模块化框架核（62.7 KiB 全量 / 42.0 KiB 零残留裁剪 `.text`），双核真并行 SMP EL0 + 硬件 CoW `fork`/`execve`/`wait4`/信号 + 持久 `AKFS` + VirtIO-Blk/GPU/Input/Net 四驱动 + **未修改上游 `1.91 MiB` `/bin/busybox sh`** 与原生 AutoUI 桌面同核并发，TCG & Spark 硬件 KVM 24/24 冷启零页泄漏。详见[设计 18](18-autokernel-architecture-and-rtos-integration.md)与[AutoKernel 路线](../roadmaps/autokernel-mmu.md)。 |
| 自研 MMU 内核 **M2**（`AK-11` → `AK-15`） | 🧭 **已规划**：真实上游 `ld-musl-aarch64.so.1` 动态多库与多线程 + 完整 TCP/`AF_UNIX`/`epoll` + 4 核抢占式 SMP 与按需缺页 + VirtIO-Tablet 键鼠双窗共享 VMO 零拷贝合成 + 可验证 Kernel-Auto 策略字节码引擎 + 统一 `arch_hal.h`。 |
| 多架构与物理板 **M3**（`AK-16`+） | ⬜ **待 M2 完成后开启**：基于 `arch_hal.h` 移植 RV64 与 x86_64，并在固定 ARM64 SoC 物理板（含 DRM/KMS 与 ESP32 协处理器）及 PC 虚拟机实测。 |

ESP32 和 MMU 原型可在各自移植面独立推进。共享接口的决策用两个目标的真实运行证据确认。OpenHarmony 式独立实现仍是演进选项。如果共享某模块会破坏实时上限、隔离语义，或需要长期维护两套逻辑混在同一模块中，就将该机制按形态拆开，继续共享上层接口及适用测试。

首个自研交付以「定时中断唤醒任务、发送有界消息、更新 LVGL 界面、空闲后恢复」为闭环。实时路径先用固定优先级和预分配资源，按 FreeRTOS 对照超时、优先级、队列满和中断唤醒的可观察行为。`a2c` 的板级验证确认 MMIO 访问、临界区、调用约定、链接脚本和启动期运行时依赖。两套固件在同板、同应用和同显示条件下测量 Flash、峰值 RAM、观测到的最坏中断唤醒延迟及休眠／唤醒能耗。等第二个目标提出具体需求，再抽取跨目标复用模块。

## 5. 建议交付顺序

**第二期实测**　[PLAN-142](../plans/archive/142-zcore-x86-64-native-counter.md) 在 x86_64 QEMU 上以 rboot 引导本地适配的 zCore Linux 裸机模式。与首期使用同一份原生程序、安装态 Counter、启动器和 RQHost。来宾内单窗口 Wayland 合成器使用共享内存、fb0 和 PS/2 输入。原生双流、两种窗口的递增、复位、关闭重开，以及自动宿主回收和显式宿主断连均已连续两轮通过。每次冷启仍从独立副本运行。自动宿主须在 5 秒内就绪，每例的 10 秒预算覆盖输入、证据验证和清理。K-02 已通过独立复审，合入并归档。见[阶段报告](../reports/plan-142.md)和[限制](../plans/DEBTS.md#zcore-qemu-142)。

**现有内核适配独立推进。** x86_64 两项应用验证和 Spark 的 [ARM64 静态程序对照](#spark-arm64)已完成，ARM64 接下来验证 Linux 兼容接口。下列设备与自研内核里程碑不阻塞该实验。

1. **触控平板参考镜像。** 在一块 ARM64 触屏板完成启动、应用交互、持久化、熄屏深睡和唤醒。与出厂系统做同业务、同硬件对照，确认较少内存或较低能耗怎样影响产品配置。
2. **原生 Wayland＋RQHost 会话。** Phase 1（[PLAN-164](../plans/archive/164-spark-native-drm-wayland-compositor.md)）与 Phase 2（[PLAN-165](../plans/archive/165-spark-compositor-phase2.md)）已在 Aunix ARM64 KVM 与 StarryOS ARM64 KVM（0 补丁）上以纯 Rust `host/compositor` 实证 DRM/KMS 物理输出、全屏与 `linux-dmabuf` 零拷贝直出、透明全屏严格门禁、多平面预检/光标回退、XKB 键盘与管道剪贴板、双路应用共存、`SIGKILL` 隔离、跨冷重启持久化与原子 DPMS 休眠唤醒；后续结合实机选板扩展 GPU EGL/Vulkan 渲染零拷贝、硬件视频叠加平面与实机功耗对比。
3. **ESP32 自研 RTOS，可与平板线并行。** 按 §4.3 建立同板 FreeRTOS 对照，完成同一小型 AutoUI 应用及真实抢占验证。随后优先验证手表协处理器上的独立传感、唤醒或轻量显示职责。
4. **自研 MMU 内核与设备扩围。** 先验证 RV64 进程隔离与 MCU 代码复用，再按实机需求走 ARM64 板与 x86-64 虚拟机。以真实应用决定 POSIX 与 Linux ABI 的覆盖范围。

这些是候选交付与验收口径。实际板型、镜像预算、功耗约束和驱动组合在后续实施计划中冻结，体系能力以对应实测与发布为准。
