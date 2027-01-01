# AutoKernel MMU（模块化框架核 / Framekernel）

面向具备通用 MMU 的 SoC 与 PC（`aarch64` / `riscv64` / `x86_64`），采用 **Modular Framekernel** 架构，并与 `kernel/rtos/` 直接共享同一套 `kernel/core/` 零堆原语。

## 当前交付（AK-03 ~ AK-07 全闭环）

1. **`crates/autokernel-core-abi`**（Rust `#![no_std]` 零外部依赖）：与 `kernel/core/include/autokernel/*.h` 保持逐字节 `#[repr(C)]` ABI 一致，含布局大小断言、54/16/64 位单调时钟回绕数学、`CompletionRing<N>`、能力降权与 CRC-16 单元测试。
2. **`arch/aarch64/` + `src/` + `user/` + `personality/linux/`（全量 37.4 KiB / 裁剪 28.1 KiB `.text`，`-ffreestanding -nostdlib`）**：
   - **真多核并行 EL0 调度 + 核间 IPI 唤醒 + TLB Shootdown（`smp.c` + `domain.c` + `main.c`）**：
     - 经 PSCI `CPU_ON_64 (0xC4000003)` 在 QEMU `-smp 2`（TCG & Spark 硬件 KVM 双端）拉起副核 CPU 1，并进入真双核并发 EL0 调度器（每核 `g_cpu_current[cpu]`、`DOM_RUNNING` 互斥状态、SMP 自旋锁保护 `palloc`/`uart`/调度与引用计数 `ak_aspace_t`）；
     - CPU 0 与 CPU 1 真正并发执行不同保护域与同进程多线程（全量与裁剪双配置均在 CPU 1 实跑 `rogue.elf` 硬件 EL0 故障隔离；全量下 CPU 1 还实跑 `dyn-app` 动态链接器与 `pie-probe` 的克隆子线程），以 GICv3 SGI 0 核间中断唤醒（`smp_ipi>=6~13`），并在 `munmap` 执行全核 Inner-Shareable TLB Shootdown（`tlbi vmalle1is`, `tlb_sd=1`）。
   - **真实 `ET_DYN` PIE + `PT_INTERP` 两阶段动态链接装载与多线程 Linux Personality（`CONFIG_LINUX_PERSONALITY=1/0`）**：
     - 装载器统一支持 `ET_EXEC`、`ET_DYN` PIE（`0x0060_0000`，`R_AARCH64_RELATIVE`）及 **`PT_INTERP` 两阶段动态链接器装载**（`/lib/ld-ak.so` 映射至 `0x0080_0000`，构造完整 Linux `auxv`：`AT_PHDR`/`AT_PHENT`/`AT_PHNUM`/`AT_PAGESZ`/`AT_BASE`/`AT_ENTRY`），严格维持 W^X；
     - 独立 `ld-ak.elf` 在纯 EL0 解析 `auxv` 与内存 `PHDR` 表并移交控制权至 `dyn_app.elf`（`DYN_INTERP_AUXV_OK`, `interp=1, relocs=4`）；与冻结 `hello-ac.elf`、`posix_probe.elf`、`pie_thread_probe.elf`（跨核 `clone`/`TPIDR_EL0`/`futex`）共存运行，全程 `leaked_pages=0`；关闭 `CONFIG_LINUX_PERSONALITY=0` 仍零符号残留裁剪（立省 `9,483 B .text`）。
   - **真实 VirtIO-MMIO v2 三驱动闭环（Blk + GPU 2D + Keyboard）**：支持 `320×240 B8G8R8X8` 2D 扫描输出与能力门禁刷新（`AK_SYS_FB_PRESENT`）及键盘输入轮询（`AK_SYS_INPUT_POLL`），TCG 与 Spark 硬件 KVM 均通过 QMP `screendump` 逐像素交互闭环（蓝卡 `(32,96,224)` → `KEY_SPACE` → 绿卡 `(32,224,96)`）。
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
