# AutoKernel MMU（模块化框架核 / Framekernel）

面向具备通用 MMU 的 SoC 与 PC（`aarch64` / `riscv64` / `x86_64`），采用 **Modular Framekernel** 架构，并与 `kernel/rtos/` 直接共享同一套 `kernel/core/` 零堆原语。

## 当前交付（AK-03 ~ AK-10 全闭环 — MMU OS 内核里程碑 M1 达成）

1. **`crates/autokernel-core-abi`**（Rust `#![no_std]` 零外部依赖）：与 `kernel/core/include/autokernel/*.h` 保持逐字节 `#[repr(C)]` ABI 一致，含布局大小断言、54/16/64 位单调时钟回绕数学、`CompletionRing<N>`、能力降权与 CRC-16 单元测试。
2. **`arch/aarch64/` + `src/` + `user/` + `personality/linux/`（全量 62.7 KiB / 裁剪 42.0 KiB `.text`，`-ffreestanding -nostdlib`）**：
   - **真实未修改上游 `/bin/busybox sh` 运行闭环（AK-10 M1）**：从 `AKFS` 装载并执行未修改的 `1.91 MiB` Ubuntu/Debian ARM64 静态 `/bin/busybox`（`sh -c 'uname -srm; echo BUSYBOX_M1_OK > /tmp/bb.txt; cat /tmp/bb.txt; ls /tmp/bb.txt'`），实证输出 `AutoKernel 1.0.0-m1 aarch64`、shell 重定向写盘、跨核 CoW `fork` + `execve("/proc/self/exe")`（`forks=3, execs=2, cow=45`）、`sendfile`/`fcntl`/`dup3`/`uname`/`getrandom` 及全部 510+510 页零泄漏回收（`leaked_pages=0`），宿主离线回读验证 `/tmp/bb.txt` 与 `/tmp/persist.txt` 双双持久化。
   - **持久文件系统 `AKFS` + CoW `fork`/`execve`/`wait4`/信号（AK-08）**：基于 VirtIO-MMIO v2 块设备（支持多扇区 DMA）的可读写分层文件系统 `akfs.c`；硬件 ARMv8-A `PTE_COW` 写时复制页表与引用计数页帧回收；完整支持 `fork`/`execve`/`wait4`/`getcwd`/`chdir`/`getdents64`/`rt_sigaction`/`kill`/`rt_sigreturn`。
   - **真实 VirtIO-MMIO v2 四驱动全闭环（Blk + GPU 2D + Keyboard + Net，AK-05/AK-09/AK-10）**：
     - **`virtio_net.c` + `net_stack.c`**：现代 VirtIO-MMIO v2 网卡驱动 + 零堆 Ethernet II / ARP / IPv4 / ICMP / UDP + Loopback 协议栈 + Linux 套接字系统调用（`socket`/`bind`/`getsockname`/`sendto`/`recvfrom`/`ppoll`），经 QEMU `-netdev dgram` 与宿主机真二层以太网对端完成 `AK_NET_PING ↔ AK_NET_PONG` 实发实收；
     - **`virtio_gpu.c` + `virtio_input.c`**：`320×240 B8G8R8X8` AutoUI M1 多组件桌面（顶部状态栏、AutoOS 徽标、双遥测卡片与交互动作卡），TCG 与 Spark 硬件 KVM 均通过 QMP `screendump` 逐像素校验（蓝卡 `(32,96,224)` → 真键盘 `KEY_SPACE` → 绿卡 `(32,224,96)`）。
   - **真双核并行 EL0 调度 + 核间 IPI + TLB Shootdown + `PT_INTERP` 两阶段动态链接（AK-06/AK-07）**：
     - PSCI `CPU_ON_64` 拉起 CPU 1 加入并行 EL0 调度器，与 CPU 0 并发执行保护域、跨核多线程与 CoW 子进程（`cpu1_runs>=1~9, cpu1_sys>=5~83, smp_ipi>=6~19, tlb_sd=1`）；
     - 装载器同时支持 `ET_EXEC`、`ET_DYN` PIE（`R_AARCH64_RELATIVE`）及 `PT_INTERP` 两阶段动态链接（`/lib/ld-ak.so` + 完整 Linux `auxv` 含 `AT_RANDOM`/`AT_PHDR`/`AT_BASE`/`AT_ENTRY`）；关闭 `CONFIG_LINUX_PERSONALITY=0` 仍保持 `linux_personality_symbols=0`（立省 `21,145 B .text`）。
   - **共享原语同源链接**：直接链接与 ESP32 RTOS 完全相同的 `kernel/core/src/{ak_ring.c, ak_async.c}` 与头文件，零未解析符号、零 libc。
   - **动态页帧分配与零泄漏回收（`palloc.c` + `mmu.c`）**：位图 4 KiB 物理页帧池 + 动态 L1/L2/L3 硬件页表（`TTBR0_EL1 + ASID`、严格 `W^X + PXN`、内核与 MMIO 严格 EL1-Only）；域退出或故障击杀后自动回收全部用户页与页表页（实测 `freed_pages=8 + 11 -> leaked_pages=0`）。
   - **VirtIO-MMIO v2 块设备 + 真实 ELF64 独立装载（`virtio_blk.c` + `elf64.c`）**：内核冷启后经真实 VirtIO-MMIO v2 DMA 从 `ak_disk.img` 读取超级块与两份独立编译的静态 W^X ELF64 用户程序（`alpha.elf`、`rogue.elf`），实证拒绝伪造 RWX ELF（`wx_rejected=1`、零页泄漏），并经能力门禁写回持久见证扇区 127（宿主离线回读验签通过，未授权域 `rogue.elf` 拒写 `AK_EPERM`）。
   - **四层统一并发实证（`domain.c` + `user/gt_switch.S`）**：
     1. 隔离保护域（`alpha.elf` / `rogue.elf`，硬件 EL0 Data Abort `EC=0x24, FAR=0x20000000` 隔离击杀与能力代际吊销 `AK_EREVOKED`）；
     2. 核态载体调度与真实 GICv3 `CNTV` IRQ 27 + `d503207f wfi` 休眠唤醒；
     3. 用户态有栈绿线程（`gt_switch.S` 纯 EL0 切换 `gt_sw=4`，零系统调用）+ 内核至 EL0 异步完成 **Upcall 投递（`upcalls=1`）**；
     4. 共享 `kernel/core/` 无栈协程执行器（EL1 内 `el1_coro=2`）与有界 fuel Kernel-Auto 策略 Hook（`AK_HOOK_IPC_FILTER` / `AK_HOOK_IDLE_ENTER`）。

## 验证命令

```bash
# 仅跑 ARM64 MMU（构建 + ELF64 装盘 + TCG & 硬件 KVM + 宿主机磁盘回读）
bash kernel/mmu/scripts/verify_mmu_arm64.sh /home/zpm/autostack/plan-artifacts/autokernel-mmu/arm64-p2

# 跑全栈 4/4（Core + RTOS S3/P4/C6/10k + RV32 QEMU + MMU Rust ABI + MMU ARM64 TCG/KVM）
bash kernel/rtos/scripts/verify_autokernel.sh /home/zpm/autostack/plan-artifacts/autokernel-mmu/verify-all
```
