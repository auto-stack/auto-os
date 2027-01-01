# AutoKernel — AutoOS 自研内核家族

> 架构裁定：**一套家族、双核分立、共享中间原语**（参见 [18-autokernel-architecture-and-rtos-integration.md](../docs/design/18-autokernel-architecture-and-rtos-integration.md) 与 [06-low-power-devices-and-kernel-roadmap.md](../docs/design/06-low-power-devices-and-kernel-roadmap.md#4-自研内核与兼容范围)）。

## 目录布局

```text
kernel/
├── core/   # 共享层：零堆 freestanding C11 原语（ak_types / ak_time / ak_ring / ak_async / ak_abi / ak_hook）
├── rtos/   # MCU 实时核本体：AutoOS v2 微内核（kernel_v2.at + a2c）、RV32/Xtensa 裸机移植、Tab5 BSP 与 LVGL 外壳
└── mmu/    # MMU 模块化框架核（Framekernel）：面向 SoC/PC（RV64 → ARM64 → x86_64），与 core/ 逐字节同源 ABI
```

## 设计边界

| 维度 | `kernel/core/`（共享） | `kernel/rtos/`（MCU 实时核） | `kernel/mmu/`（SoC/PC 框架核） |
|---|---|---|---|
| **目标硬件** | 跨架构纯逻辑 | ESP32-P4 / C6 / C3 / S3 等 MCU | RV64 / ARM64 / x86_64（带 MMU） |
| **内存模型** | 严格零堆、定长静态缓冲 | 2048 B 静态槽位，零 `malloc`，可选 PMP/MPU | Framekernel 最小 TCB、页表域、VMO、能力表 |
| **并发模型** | Completion Ring + Stackless Poll/Waker | O(1) 固定优先级抢占 + PIP + Stackless 任务 | Carrier 线程 + 用户态绿线程 Upcall + 进程隔离 |
| **可编程扩展** | `ak_hook_ctx_t` 有界 fuel 合同 | 编译期 `a2c` 策略 Hook（休眠/IPC 门禁） | Kernel-Auto 可验证策略扩展（调度/ACS/网络） |
| **POSIX / Linux** | 无 | 永不引入（保持确定性与极小体积） | 可插拔 `linux-personality` 模块按需装配 |

## 一键离线验证

```bash
bash kernel/rtos/scripts/verify_autokernel.sh /home/zpm/autostack/plan-artifacts/autokernel-reorg/verify
```
