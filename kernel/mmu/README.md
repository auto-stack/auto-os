# AutoKernel MMU（模块化框架核 / Framekernel）

面向具备通用 MMU 的 SoC 与 PC（`aarch64` / `riscv64` / `x86_64`），采用 **Modular Framekernel** 架构，并与 `kernel/rtos/` 直接共享同一套 `kernel/core/` 零堆原语。

## 当前交付（AK-03 + AK-04 可插拔 Linux Personality）

1. **`crates/autokernel-core-abi`**（Rust `#![no_std]` 零外部依赖）：与 `kernel/core/include/autokernel/*.h` 保持逐字节 `#[repr(C)]` ABI 一致，含布局大小断言、54/16/64 位单调时钟回绕数学、`CompletionRing<N>`、能力降权与 CRC-16 单元测试。
2. **`arch/aarch64/` + `src/` + `user/` + `personality/linux/`（全量 23.3 KiB / 裁剪 20.9 KiB `.text`，`-ffreestanding -nostdlib`）**：
   - **可插拔 Linux Personality（`CONFIG_LINUX_PERSONALITY=1/0`）**：开启时与原生域共存运行冻结的直接 AC 静态 **`hello-ac.elf`**（`sha256=83e2380f...`，精确输出 14 B `Hello, world!\n`、`hello_rc=0`、回收 24 页零泄漏）；关闭时整模块不编译不链接（`linux_personality_symbols=0`，立省 `2,368 B .text`）。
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
