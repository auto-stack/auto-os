# AutoKernel MMU（模块化框架核 / Framekernel）

面向具备通用 MMU 的 SoC 与 PC（`aarch64` / `riscv64` / `x86_64`），采用 **Modular Framekernel** 架构，并与 `kernel/rtos/` 直接共享同一套 `kernel/core/` 零堆原语。

## 当前交付

1. **`crates/autokernel-core-abi`**（Rust `#![no_std]` 零外部依赖）：与 `kernel/core/include/autokernel/*.h` 保持逐字节 `#[repr(C)]` ABI 一致，含布局大小断言、54/16/64 位单调时钟回绕数学、`CompletionRing<N>`、能力降权与 CRC-16 单元测试。
2. **`arch/aarch64/` + `src/`（Phase 1 实证可冷启 ARM64 最小框架核，22.9 KiB `.text`，`-ffreestanding -nostdlib`）**：
   - 直接链接与 ESP32 RTOS **完全相同的 `kernel/core/src/{ak_ring.c, ak_async.c}` 与头文件**，零未解析符号、零 libc。
   - 真实 ARMv8-A 39 位 VA 4 KiB 硬件页表（`TTBR0_EL1 + ASID`、用户页硬件 `W^X + PXN`、内核与 MMIO 严格 EL1-Only）。
   - 两个硬件隔离 EL0 保护域（`alpha` 与 `rogue`）：实证能力降权拒写（`AK_EPERM`）、Kernel-Auto `AK_HOOK_IPC_FILTER` 策略拦截/改写、基于共享 `ak_cring_t` 的跨地址空间完成环通信、硬件 EL0 Data Abort（`ESR=0x92000006, EC=0x24, FAR=0x20000000`）隔离击杀与能力代际吊销（`AK_EREVOKED`），以及真实 ARM64 GICv3 + `CNTV` IRQ 27 + 真实 `wfi`（反汇编确证 `d503207f wfi`）受 `AK_HOOK_IDLE_ENTER` 门禁休眠唤醒与 PSCI 干净关机。

## 验证命令

```bash
# Rust no_std Core-ABI 镜像单测
cargo test --offline --manifest-path kernel/mmu/Cargo.toml

# ARM64 MMU 框架核构建 + 符号/WFI审计 + QEMU TCG & Spark 硬件 KVM 双冷启实跑
bash kernel/mmu/scripts/verify_mmu_arm64.sh /home/zpm/autostack/plan-artifacts/autokernel-mmu/arm64-p1
```
