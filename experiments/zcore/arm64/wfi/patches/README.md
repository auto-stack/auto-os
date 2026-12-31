# PLAN-161 zCore ARM64 增量补丁（`0029`–`0030`）

本目录仅存放叠加在历史 28 份基线补丁（`0001`–`0028`，严禁篡改）之上的 2 份增量补丁，均以 `git apply --cached --whitespace=error` 从上游 `zCore@8de51f4e81fb38a40eb1146b7cc5bc857df4e49a` 干净重放：

- 28 份基线补丁（`0001`–`0028`）合并 diff SHA-256：`7c56d7ba9943290e47d00904b6ede48852b84a201a704505e655cc4c3fccfd22`
- 30 份完整补丁（`0001`–`0030`）合并 diff SHA-256：`12d80ae1ed85ed7d2657857b4e1c2dade2b7d7799d7939350d382631a5731962`

## 补丁清单

| 补丁 | 涉及文件 | 变更说明 |
|---|---|---|
| `0029-arm64-gicv3-and-cntv.patch` | `drivers/src/irq/{gic_v3.rs, mod.rs, gic_400.rs}`、`kernel-hal/src/bare/arch/aarch64/{drivers.rs, interrupt.rs, mod.rs, timer.rs, trap.rs, vm.rs}`、`kernel-hal/src/common/context.rs` | 新增 ARM GICv3 驱动（`GICD` 64 KiB + CPU0 `GICR` `0x080a_0000` 128 KiB + `ICC_*_EL1` 系统寄存器）；启动期先读 `GICD_PIDR2` `0x0fe8` 再读 `0xffe8` 自动识别 GICv2/GICv3；统一 EL1 `trap.rs` 与 EL0 `context.rs` 的 `pending_irq()` 分发；修正 GICv2 spurious IRQ（`>= 1020`）误写 `GICC_EOIR` 缺陷；定时器统一至 EL1 Virtual Timer `CNTV_TVAL_EL0`/`CNTV_CTL_EL0`（PPI IRQ 27，与 `CNTVCT_EL0` 同源）并关闭 UEFI 遗留 `CNTP`；启动日志输出 `OS161_GIC rev=... driver=gicv2|gicv3 timer_irq=27`。 |
| `0030-arm64-real-wfi-and-telemetry.patch` | `vendor/preemptive-scheduler/src/arch/aarch64/mod.rs`、`vendor/preemptive-scheduler/src/lib.rs`、`kernel-hal/src/bare/arch/aarch64/cpu.rs` | 撤除 `0007-test-idle.patch` 引入的 `#[cfg(feature = "baremetal-test")] core::hint::spin_loop()` 轮询权宜分支，无条件执行真实 `cortex_a::asm::wfi()`；在 `intr_on()`（`msr daifclr, #2`）后补齐 `isb` 屏障；统计 `WFI_CALLS` 并在 `cpu::reset()` 关机前输出 `OS161_IRQ_SUMMARY gic=... timer_irqs=... uart_irqs=... wfi_calls=...`。 |
