# AutoKernel 架构设计与现有 ESP32 RTOS 融合审计

> **状态**：**M1 正式达成（`AK-01` → `AK-10`，`main @ 34eecf9`） · M2 已规划（`AK-11` → `AK-15`）** · 2027-01-02  
> **关联设计**：[06-low-power-devices-and-kernel-roadmap.md](06-low-power-devices-and-kernel-roadmap.md#4-自研内核与兼容范围) · [11-autoos-capability-system.md](11-autoos-capability-system.md) · [AutoKernel 里程碑与 M2 演进路线](../roadmaps/autokernel-mmu.md) · [MCU RTOS 演进路线](../roadmaps/autoos-mcu-rtos-lvgl.md)

---

## 1. 设计目标与核心裁定

AutoKernel 面向从超低功耗 MCU 到 SoC 终端再到 PC 的全谱系硬件，围绕五个核心目标设计：

1. **彻底轻量化**：抛弃 Linux 历史包袱，保持最小受信任计算基（TCB），按需零开销静态装配。
2. **多级架构自动裁剪（MCU → SoC → PC）**：通过编译期特性/模块装配自动适配无 MMU 实时核与有 MMU 通用核，不在同一调度器里用 `#ifdef` 强行揉合互斥语义。
3. **MMU 级别原生 POSIX / Linux 兼容**：以可插拔 `linux-personality` 模块承接 ELF 装载、fd/VFS 与 Linux ABI，允许专用设备彻底裁掉兼容层。
4. **超越 eBPF 的内核可编程接口（Kernel-Auto）**：利用自有 Auto 语言静态类型与有界 fuel 契约，在调度、休眠门禁、ACS 能力审计与 IPC 过滤路径提供安全、可验证的内核扩展，而非受限的 C 字节码虚拟机。
5. **四层统一并发模型**：系统级原生贯通 **进程（Domain + CSpace）→ 核态载体线程（Carrier）→ 用户态有栈绿线程（Scheduler Activations / Upcall）→ 无栈协程（Stackless Poll + Waker + Completion Ring）**。

### 核心架构裁定：一套家族、双核分立、共享中间原语

结合现有 ESP32 RTOS（`plan-126-dev @ c80b91b`）实测经验与国际新一代内核（Asterinas Framekernel、ArceOS 组件化、Zircon 能力对象、seL4 Microkit、Embassy 无栈执行器、Linux `io_uring`）的技术参照，**不把 MCU RTOS 和 MMU 内核硬塞进同一个内核本体，也不让它们割裂为两套互不相通的孤岛**，而是采用三层结构：

```text
kernel/
├── core/   # 【共享原语层】no_std / freestanding C11 (+ Rust 同源 ABI)
│           #   ak_types (状态码 + 8B 能力句柄 ak_cap_t)
│           #   ak_time  (54位硬件回绕 + 16位tick + 64位ns单调时钟)
│           #   ak_ring  (32B SQE/CQE 有界完成环，支撑多源等待/跨核RPC/Upcall)
│           #   ak_async (零堆 O(1) Stackless 协程执行器 + Waker)
│           #   ak_abi   (16B 跨核封包 ak_msg_hdr_t + CRC16 + 32B 统一 Trace)
│           #   ak_hook  (48B Kernel-Auto 有界 fuel 可编程策略 Hook)
│
├── rtos/   # 【MCU 实时核本体】零堆、确定性 O(1) 抢占、单核/协处理器
│           #   core/kernel_v2.at (a2c → freestanding C11, 2048 B 静态槽位)
│           #   port/{common, arch/{riscv32, xtensa}} + rtos_core_adapter.{h,c}
│           #   bridge/ (RTOS ↔ LVGL 桥接与 10k 压测)
│           #   boards/m5stack-tab5/ (ESP32-P4 + C6 固件与 FreeRTOS 对照基线)
│           #   shell/ (嵌入式 Tab5 OS 8 应用与 a2lvgl 控件库，彻底剥离内核目录)
│
└── mmu/    # 【MMU 模块化框架核】Framekernel，面向 SoC/PC (ARM64 M1 已达成 → M2 深化 → M3 RV64/x86_64)
            #   crates/autokernel-core-abi (零依赖 #![no_std] Rust 逐字节镜像 core/)
            #   arch/aarch64/ (39-bit CoW 页表、GICv3 SMP、VirtIO-Blk/GPU/Input/Net)
            #   src/ (palloc、ELF64 EXEC/PIE/PT_INTERP、AKFS、net_stack、domain 并发调度)
            #   personality/linux/ (CONFIG_LINUX_PERSONALITY=1/0 零残留可裁剪 POSIX/Linux ABI)
```

---

## 2. 现有 ESP32 RTOS（`plan-126-dev @ c80b91b`）深度扫描与融合审计

对原 `experimental/auto-kernel/`（122 个文件）逐模块扫描后，确认**现有 RTOS 基座质量极高、完全值得收编复用**，同时识别出 **9 项因早期单点实现未考虑全栈统一而产生的架构缺口**。

### 2.1 现有 RTOS 已验证的高价值资产（直接保留与提升）

| 资产 | 原路径 | 新归属 | 复用价值 |
|---|---|---|---|
| **AutoOS v2 微内核** | `experimental/auto-kernel/core/kernel_v2.at` | `kernel/rtos/core/kernel_v2.at` | 650 行纯 Auto 经 `a2c` 编译为严格 freestanding C11，仅占 2048 B 静态 DRAM，具备 16 任务、31 优先级、8 IPC 队列、8 计数信号量、8 递归 PIP 互斥锁、8 软件定时器与 tickless `k2_next_deadline`/`k2_advance` |
| **54 位无库除法时钟数学** | `experimental/auto-kernel/esp32/port/clock54.h` | 提升至 `kernel/core/include/autokernel/ak_time.h` | 零 `__udivdi3` 运行时依赖，精确处理 54 位硬件计数回绕，已无缝升格为全家族共享原语 |
| **双架构裸机汇编移植** | `esp32/port/{riscv32, *.S}` | `kernel/rtos/port/arch/{riscv32, xtensa}/` | 已在 ESP32-S3（Xtensa 24/24）、ESP32-P4/C6/C3（RV32 CLIC/PLIC/INTC `-nostdlib` + QEMU 4 任务真实抢占与 PIP 实证）全绿通过 |
| **Tab5 生产固件与 8 应用壳** | `core/tab5_os/` + `esp32/tab5_fw/` | `kernel/rtos/shell/tab5_os/` + `kernel/rtos/boards/m5stack-tab5/` | 已实现 CJK 字体子集、虚拟键盘、多外设 BSP 与 ESP32-C6 SDIO2 无线协处理器驱动，仅待真机刷测 |

### 2.2 统一接口融合缺口矩阵（9 项审计发现）

| # | 审计发现（缺口） | 现有代码位置与证据 | 对全栈融合的影响 | 融合方案与当前落地状态 |
|---|---|---|---|---|
| **G-01** | **目录边界混杂：内核与 UI 应用耦合在同一目录** | 原 `experimental/auto-kernel/core/` 同时混放 `kernel_v2.at` 与 `tab5_os/apps/*.at`、`widgets_gallery.at`；`esp32/` 混放架构汇编、LVGL 仿真与 Tab5 固件 | 无法把 `kernel/` 作为独立内核家族演进，MMU 核无落脚点 | **已落地**：按 `kernel/{core, rtos, mmu}` 彻底分层，UI 移至 `rtos/shell/`，板级固件移至 `rtos/boards/m5stack-tab5/` |
| **G-02** | **16 位 tick 时钟与硬编码 512 字扁平槽表** | `kernel_v2.at` 固定 `0..65535` 逻辑 tick（最大单次休眠 `32767` tick）与固定槽位偏移（`16 + (tid-1)*8`） | 无法直接表达 MMU 64 位单调纳秒、长周期低功耗休眠或动态资源池 | **已落地适配层**：保留 `kernel_v2.at` 2048 B 零开销实时核，通过 `ak_time.h` + `ak_rtos_advance_ns()` 向上提供统一 64 位 `ak_ns_t` 契约并自动分段跨越 16 位回绕 |
| **G-03** | **裸整数 ID 缺乏能力权限与代际防复用（ABA）** | `fn_k2_q_send(qid, val, isr)`、`fn_k2_mtx_lock(tid, mid, to)` 均传裸 `0..7` 整数 | 无法接入 ACS 能力模型；对象重置后旧持有者仍可误操作新对象 | **已落地适配层**：`ak_types.h` 定义 8 B `ak_cap_t(slot, gen, kind, domain, rights)`，`rtos_core_adapter.c` 实现权限校验、单调降权派生（`ak_cap_derive`）与代际吊销（`AK_EREVOKED`） |
| **G-04** | **单对象阻塞模型 + 手写多源轮询胶水** | `kernel_v2.at` 每个 TCB 仅存单一 `wait_obj`；`rtos_ui_bridge_v2.c#L280-L299` 中 Task 2 被迫阻塞在 `K2_Q_SENSOR` 上再顺带轮询 `K2_Q_HEARTBEAT` | 缺少类似 `epoll` / `io_uring` / Zircon Port 的多源等待原语，无法统一 MCU 事件聚合与 MMU 异步 I/O | **已落地核心与适配**：`ak_ring.h/.c` 实现 32 B `ak_sqe_t`/`ak_cqe_t` 零堆完成环，`ak_rtos_drain_to_cring()` 验证多队列统一聚合投递 |
| **G-05** | **两套割裂执行模型：裸机有栈抢占 vs Tab5 FreeRTOS 内手写协作状态机** | `v2_baremetal.c` 跑真实 4×4 KiB 独立栈与硬件中断抢占；而 `tab5_fw/main/main.c#L364-L376` 实际跑在 ESP-IDF FreeRTOS 任务里每 5 ms 调 `autoos_v2_ui_step()`，原 `rtos_ui_bridge_v2.c` 手写协作切换与双队列轮询 | 缺少一等公民 **Stackless 协程执行器**，导致协作逻辑与业务桥接纠缠 | **已闭环（AK-02）**：`rtos_ui_bridge_v2.c` 全面迁至共享 `ak_executor_t`（5 个 `ak_poll_t` 无栈任务）+ `ak_cring_t`（统一聚合 `K2_Q_SENSOR` + `K2_Q_HEARTBEAT`），10k 压测零泄漏全过 |
| **G-06** | **跨核与变长消息协议临时拼凑（P4 ↔ C6 Wi-Fi 绕过队列传字符串）** | 原 `rtos_ui_bridge_v2.h` 队列仅传单个 `int32`（`K2_WIFI_CMD_*`），SSID/密码绕过队列直写结构体字段 | 无法平滑扩展到异构双核（Tab5 P4↔C6 SDIO2、手表 SoC↔MCU 协处理器 RPMsg）及 MMU 跨进程 IPC | **已闭环（AK-02）**：新增零堆 freestanding [ak_xcore_rpc.{h,c}](../../kernel/rtos/bridge/ak_xcore_rpc.h)（`ak_msg_hdr_t` + CRC-16/CCITT + `ak_sring_t/ak_cring_t`），Wi-Fi 指令与 SSID/密码全部经 CRC 帧投递并闭合 S3/P4/C6 零 libc 符号审计 |
| **G-07** | **缺乏内核可编程策略 Hook 边界** | `kernel_v2.at` 调度挑选与休眠逻辑完全硬编码，无策略注入点或执行预算限制 | 无法实现目标 4（超越 eBPF 的 Kernel-Auto 策略编程，如动态休眠门禁、ACS 拦截、定制调度） | **已落地合同与接入**：`ak_hook.h` 定义 48 B `ak_hook_ctx_t` 与强制 `fuel_budget` 熔断，`rtos_core_adapter.c` 已接入 `AK_HOOK_IPC_FILTER` 与 `AK_HOOK_IDLE_ENTER` 并实测拦截/改写/超额熔断 |
| **G-08** | **单核 M-mode 扁平内存与汇编硬编码芯片寄存器** | `port/arch/riscv32/entry.S#L100-L109` 与 `#L171-L180` 直接把 P4 CLIC / C6 PLIC / C3 INTC 物理地址写死在汇编中，且全程 `MPP=3` 无 PMP/MPU 保护域 | 扩展到更多 MCU 芯片（STM32/nRF/RP2350）或开启 PMP 任务栈保护及 MMU SMP 核成本高 | **规划至 AK-02/AK-03**：抽离统一 `ArchHal`（中断阈值、上下文帧、可选 PMP 域）；MMU 核在 `kernel/mmu/arch/` 独立实现 Sv39/ARMv8 页表与多核 SMP |
| **G-09** | **`a2c` 外来接口尚限于 3 个标量函数** | `port/common/generator/emit_v2.rs#L20-L35` 固定 `wide_scalars: false`、`repr_c: false`、`typed_handles: false`，仅靠 `port_load/port_store/port_observe(i32, i32)` 读写 512 字槽 | 目前无法直接用 Auto 源码表达 `ak_cap_t` / `ak_cqe_t` / 64 位时钟结构体，必须经 C11 适配层桥接 | **渐进演进**：现阶段以 `kernel/core/`（C11）+ `autokernel-core-abi`（Rust `#[repr(C)]`）双端锁死 ABI 零开销过渡；待 `auto-lang` 放开 `repr_c` 与 `wide_scalars` 后逐步将 `core/` 逻辑回迁为纯 Auto 单源生成 |

---

## 3. 两种内核如何共享与协同（跨层映射表）

| 抽象概念 | `kernel/core/` 共享定义 | `kernel/rtos/`（MCU 实现） | `kernel/mmu/`（SoC/PC Framekernel 实现） |
|---|---|---|---|
| **错误与状态** | `ak_status_t`（`0 .. -10`） | `kernel_v2.at` 直接返回 `0 .. -4`，适配层补齐 `-5 .. -10` | 系统调用与内核内部统一返回 `AkStatus` |
| **句柄与权限** | `ak_cap_t`（8 B，含 `gen` 与 `rights`） | 静态槽位表 + 16 位代际号（零堆） | 每进程多级 CSpace 能力表 + ACS 策略校验 |
| **时间与休眠** | `ak_time.h`（54/16/64 位回绕安全） | TG0 54 位计数器 + `k2_next_deadline` + Light/Deep-sleep | ARM `CNTV` / RV64 `stimecmp` + `WFI` / tickless |
| **异步与多源等待** | `ak_sring_t` / `ak_cring_t`（32 B SQE/CQE） | 聚合多队列/定时器事件；承载 P4↔C6 跨核 RPC | 用户态共享内存异步系统调用环 + 绿线程 Upcall 投递 |
| **并发原语** | `ak_async.h`（`ak_poll_t` + `ak_waker_t`） | 有栈抢占任务（高实时）+ 无栈 `ak_executor_t`（UI/网络） | 进程（Domain）+ 核态 Carrier + 用户态绿线程 + 无栈协程 |
| **可编程策略** | `ak_hook_ctx_t`（48 B + `fuel_budget`） | 编译期 `a2c` 策略 Hook（休眠门禁、IPC 过滤） | Kernel-Auto 可验证原生 Hook（调度/ACS/包过滤） |
| **POSIX / Linux** | 不进入 `core/` | 永不引入 | 可插拔 `linux-personality` crate（独立编译开关） |

---

## 4. 分期演进路线（M1 已达成：AK-01 → AK-10；M2 已规划：AK-11 → AK-15）

1. **AK-01（已完成，本分支实证）**：建立 `kernel/{core, rtos, mmu}` 统一代码家族；落地 freestanding C11 `kernel/core/` 原语、Rust `#![no_std]` `autokernel-core-abi` 逐字节镜像、现有 ESP32 RTOS 完整迁入与 `rtos_core_adapter` 融合测试；保留 Host/S3/P4/C6/C3 符号闭合、10k 压测与 RV32 QEMU 实跑 100% 通过。
2. **AK-02（仿真与内核侧已闭环，待 Tab5 实物收口）**：
   - 已将 `rtos_ui_bridge_v2.c` 全面迁至共享 `ak_executor_t`（5 个 Stackless 协程任务）+ `ak_cring_t`（统一聚合传感器与心跳队列）；
   - 已交付零堆 freestanding `ak_xcore_rpc.{h,c}`（`ak_msg_hdr_t` + CRC-16 + `ak_sring_t/ak_cring_t`），覆盖 Wi-Fi 命令与 SSID/密码帧收发及单比特篡改拒收（S3/P4/C6 零 libc 符号泄漏、Tab5 仿真与 10k 压测全过）；
   - 余项：待 M5Stack Tab5 实物接入完成冷启、360 MHz 对齐与可选 PMP 任务栈保护（闭合 PLAN-126 真机段）。
3. **AK-03（Phase 1–2 全部实证落地，`kernel/mmu/` ARM64 模块化 Framekernel）**：
   - **Phase 1–2 已闭环**：Spark ARM64 QEMU（**TCG 62 ms** 与 **硬件 KVM GICv3 63 ms** 双过）冷启自研 **20.4 KiB** `-nostdlib` 框架核，零修改复用 `kernel/core/src/{ak_ring.c, ak_async.c}`；
   - 实证动态 4 KiB 物理页帧分配与零泄漏回收（`palloc.c`，`rogue` 故障回收 8 页 + `alpha` 退出回收 11 页 → `leaked_pages=0`）、VirtIO-MMIO v2 DMA 块设备驱动（`virtio_blk.c`）、从磁盘真实装载两份独立静态 W^X ELF64 用户二进制（`alpha.elf`、`rogue.elf`）并拒绝伪造 RWX ELF（`wx_rejected=1`）、能力门禁写盘与宿主机扇区 127 持久回读验签；
   - 实证四层并发贯通：隔离保护域（硬件 EL0 Data Abort `EC=0x24, FAR=0x20000000` 击杀与 `AK_EREVOKED` 吊销）+ 核态 GICv3 `CNTV` WFI 载体 + 纯 EL0 用户态有栈绿线程切换（`gt_switch.S`, `gt_sw=4`）与内核完成环 **Upcall 投递（`upcalls=1`）** + 共享 `kernel/core/` 无栈协程执行器（`el1_coro=2`）及 Kernel-Auto 有界 fuel Hook。
4. **AK-04（可插拔 `linux-personality` 首版已实证闭环）**：
   - 在 `kernel/mmu/personality/linux/` 落地独立可裁剪 Linux AArch64 Personality（`CONFIG_LINUX_PERSONALITY=1/0`）：构造标准 Linux 初始栈（`argc/argv/envp/auxv` + `AT_PAGESZ=4096`）、按页表核验用户指针并承接 `write`/`exit`/`exit_group`/`clock_gettime`/`getpid`/`brk`；
   - **实证跨四核同源 ELF 执行**：在 Spark ARM64 QEMU（TCG `66 ms` & 硬件 KVM `70 ms`）上与原生 `alpha.elf` / `rogue.elf` 共存运行与 Aunix / zCore / StarryOS 逐字节同源冻结的直接 AC 静态 **`hello-ac.elf`**（`sha256=83e2380f...`），输出精确 14 B `Hello, world!\n`、`hello_rc=0`、回收全部 24 页（`leaked_pages=0`）；
   - **实证编译期零残留裁剪**：关闭 `CONFIG_LINUX_PERSONALITY=0` 后 `linux_personality.c` 彻底不参与编译链接（`nm` 核验 `linux_personality_symbols=0`，`.text` 由 `23,342 B` 缩至 `20,974 B`，立省 `2,368 B`），原生域在 TCG/KVM 仍全过。
5. **AK-05（Phase 1–2 全部实证闭环：POSIX 扩展 + VirtIO-GPU/Input 图形交互闭环）**：
   - **Phase 1（Linux/POSIX Personality 扩展）**：在 `kernel/mmu/personality/linux/` 补齐动态 `mmap`/`munmap`（严格 W^X 拒载 `lwx=1` 与即时页帧回收）、`brk` 动态堆、每域 16 槽 FD 表、`pipe2`/`dup`/`dup3`/`read`/`write`/`close` 与只读 VFS（`openat`/`fstat` `/etc/autokernel-release`）；独立纯 Linux ABI 二进制 `posix_probe.elf` 与冻结 `hello-ac.elf` 双过，`CONFIG_LINUX_PERSONALITY=0` 仍可零符号残留裁剪（`.text` 立省 `6,459 B`）。
   - **Phase 2（VirtIO-MMIO v2 GPU 2D 扫描输出 + VirtIO-MMIO v2 键盘输入）**：落地 `virtio_gpu.c`（`320×240 B8G8R8X8` 2D 资源创建/绑定/刷屏）与 `virtio_input.c`（键盘 `eventq`），通过能力门禁系统调用（`AK_SYS_FB_PRESENT`/`AK_SYS_INPUT_POLL`，未授权域 `rogue.elf` 拒显 `AK_EPERM`）在 **QEMU TCG（184 ms）与 Spark 硬件 KVM（188 ms）** 双端通过实时 QMP `screendump` 逐像素交互闭环：蓝卡 `(32,96,224)` → QMP 注入真键盘 `KEY_SPACE` → EL0 WFI 唤醒重绘绿卡 `(32,224,96)`，全程 `leaked_pages=0`、宿主机磁盘回读与 PSCI 关机全绿。
6. **AK-06（已实证闭环：真多核 ARM64 SMP + `ET_DYN` PIE 重定位 + Linux 多线程 `clone`/`futex`/`TPIDR_EL0` TLS）**：
   - **真多核 ARM64 SMP（`smp.c` + `gicv3.c` + `boot.S`）**：在 QEMU `-smp 2`（TCG `187~202 ms` 与 Spark 硬件 KVM `181~231 ms`，全量与裁剪 4 组全过）通过 PSCI `CPU_ON_64 (0xC4000003)` 实启副核 CPU 1，独立开启 39 位 MMU 与 GICv3 每核 Redistributor（`stride=0x20000`），实证 `WFI` 休眠 + `ICC_SGI1R_EL1` SGI 0 核间中断唤醒（`smp_cpus=2, smp_ipi=1`）及双核并发 `ak_spinlock_t` 自旋锁竞争（`64 + 64 == 128` 零丢失）；
   - **真 `ET_DYN` PIE ELF64 装载（`elf64.c`）**：支持 `ET_DYN` 位置无关可执行文件（`AK_ELF_PIE_BIAS=0x0060_0000`）、解析 `PT_DYNAMIC`/`DT_RELA` 并原地应用 `R_AARCH64_RELATIVE` 重定位（`readelf -Wh/-Wr` 双审计通过），同时解析 `PT_INTERP` 并严格维持 W^X；
   - **多线程 Linux Personality（`domain.c` + `linux_personality.c` + `pie_thread_probe.elf`）**：地址空间升级为引用计数 `ak_aspace_t`，新增 `clone(CLONE_VM|CLONE_THREAD|CLONE_SETTLS)`、每线程独立硬件 `TPIDR_EL0` TLS、`futex(FUTEX_WAIT/FUTEX_WAKE)` 与 `gettid`；实证 `pie_thread_probe.elf` 跨线程 TLS 隔离（`0x1111AAAA` vs `0x2222BBBB`）、`futex` 阻塞唤醒、子线程 `SYS_exit` 保持共享页表存活（`freed_pages=0`）、主线程 `SYS_exit_group` 归零释放（`leaked_pages=0`），关闭 `CONFIG_LINUX_PERSONALITY=0` 仍保持 `linux_personality_symbols=0`（立省 `8,084 B .text`）。
7. **AK-07（已实证闭环：真多核并行 EL0 调度 + 核间 IPI/TLB Shootdown + `PT_INTERP` 两阶段动态链接装载）**：
   - **真多核并行 EL0 调度**：将全局 `g_current_domain` 升级为每核 `g_cpu_current[AK_MAX_CPUS]`，引入 `DOM_RUNNING`、`g_sched_lock` 及 SMP 安全的 `palloc`/`uart`；CPU 1 不再仅做启动自检，而是直接进入并行 EL0 调度循环，在 TCG 与 Spark 硬件 KVM 上与 CPU 0 真正并发执行 `rogue.elf`（含 CPU 1 硬件 EL0 Data Abort 隔离与回收）、`dyn-app` 及 `pie-probe` 克隆子线程（`cpu1_runs>=1~5, cpu1_sys>=5~31, smp_ipi>=6~13`），并在 `munmap` 实证全核 Inner-Shareable TLB Shootdown（`tlbi vmalle1is`, `tlb_sd=1`）；
   - **`PT_INTERP` 两阶段动态链接器装载 + 完整 Linux `auxv`**：`elf64.c` 支持自定义偏置装载与 `PT_INTERP` 路径/`AT_PHDR` 解析；内核按需同步将 `/lib/ld-ak.so`（`ld-ak.elf`）映射至 `0x0080_0000` 并向初始栈压入完整 `AT_PHDR`/`AT_PHENT`/`AT_PHNUM`/`AT_PAGESZ`/`AT_BASE`/`AT_ENTRY`；独立动态链接器在纯 EL0 校验 `auxv` 及内存 `PHDR` 后移交控制权至 `dyn_app.elf`（`DYN_INTERP_AUXV_OK`, `interp=1, relocs=4`, `leaked_pages=0`）；关闭 `CONFIG_LINUX_PERSONALITY=0` 立省 `9,483 B .text`（`38,297 B → 28,814 B`）。
8. **AK-08（已实证闭环：持久文件系统 `AKFS` + 硬件 CoW `fork` + `execve` + `wait4` + POSIX 信号）**：
   - 落地基于 VirtIO-MMIO v2 块设备的持久化分层文件系统 `akfs.{h,c}`（支持目录树、新建/截断/读写持久化落盘、`getdents64`/`chdir`/`getcwd`/`unlinkat`/`newfstatat`/`lseek`）；
   - 落地 ARMv8-A 硬件 `PTE_COW` 写时复制页表与页帧引用计数（`palloc_retain_page` / `mmu_clone_cow_table` / `mmu_handle_cow_fault`），补齐 `fork`、`execve`、`wait4` 与 `rt_sigaction`/`kill`/`rt_sigreturn` 信号投递；在 TCG 与硬件 KVM 上实证 `/tmp/persist.txt` 持久落盘与 `EXECVE_CHILD_OK`/`PROC_FS_COW_SIG_OK` 零页泄漏闭环。
9. **AK-09（已实证闭环：VirtIO-MMIO v2 Net 网卡驱动 + Ethernet/ARP/IPv4/ICMP/UDP 协议栈 + Linux 套接字）**：
   - 落地 `virtio_net.{h,c}`（16 槽 RX/TX DMA 环 + 硬件 MAC 读取）与零堆 `net_stack.{h,c}`（Ethernet II / ARP 应答 / IPv4 RFC791 校验和 / ICMP Echo / UDP 套接字环 / Loopback `127.0.0.1`），并在 `linux_personality.c` 接入 `socket`/`bind`/`getsockname`/`sendto`/`recvfrom`/`ppoll`；
   - 经 QEMU `-netdev dgram` 与宿主机真实二层以太网对端完成 `10.0.2.15:8888 ↔ 10.0.2.2:7777` `AK_NET_PING / AK_NET_PONG` 实发实收（TCG & 硬件 KVM 双过，`leaked_pages=0`）。
10. **AK-10（已实证闭环 — MMU OS 内核里程碑 M1 正式达成！）**：
    - 升级 `virtio_blk` 多扇区 DMA 读与 `linux_personality` 完整 glibc 静态运行时契约（16 KiB 用户栈、`AT_RANDOM` 栈金丝雀、`uname`/`fcntl`/`ioctl`/`writev`/`sendfile`/`readlinkat`/`mprotect`/`prlimit64`/`getrandom`/`set_robust_list`/`rseq`/`CLONE_CHILD_SETTID`/`WNOHANG` 及 `/proc/self/exe` 映射）；
    - 在 **QEMU TCG（237 ms）与 Spark 硬件 ARM64 KVM（~220 ms）** 双核 `-smp 2` 上，与原生能力隔离 AutoUI M1 多组件桌面（`320×240` 状态栏+徽标+双遥测卡+交互动作卡 QMP 逐像素验签）、故障隔离域 `rogue`、冻结 `hello-ac.elf`、动态 `PT_INTERP` 链接器、多线程 `pie-probe` 及 VirtIO-Net 套接字探针**同核并发跑通未经修改的 `1.91 MiB` 上游 ARM64 `/bin/busybox sh`**（执行 `uname -srm` 输出 `AutoKernel 1.0.0-m1 aarch64`、重定向写盘 `/tmp/bb.txt`、跨核 CoW `fork` + `execve("/proc/self/exe")` 运行 `cat` 与 `ls`，`forks=3, execs=2, cow=45, bb_rc=0`），宿主离线回读校验 `/tmp/persist.txt` 与 `/tmp/bb.txt` 双双持久化，全部物理页零泄漏（`leaked_pages=0`），且 `CONFIG_LINUX_PERSONALITY=0` 仍保持零符号裁剪（`.text` `64,199 B → 43,054 B`，立省 **21,145 B**）。

---

## 5. 下一里程碑（M2：AK-11 → AK-15 规划摘要）

M1 已验证“轻量化同源核心 + 多核隔离 + 持久存储/图形/输入/网络 + 真实上游静态 BusyBox”的完整闭环；M2 将聚焦生产级动态生态、TCP 与本地 IPC、多核抢占与按需缺页、共享内存多窗口合成与可验证动态策略虚拟机（详细分期、模块设计与硬验收门禁见 [AutoKernel 里程碑与演进路线](../roadmaps/autokernel-mmu.md#3-m2-详细实施计划ak-11--ak-15)）：

1. **AK-11（上游 `musl` 动态链接生态 + `AKFS v2` + 文件 `mmap`）**：补齐 `mkdirat`/文件映射 `mmap`/`MAP_FIXED`/真页表 `mprotect`，跑通真实上游 `/lib/ld-musl-aarch64.so.1` + 自建 `.so` 动态多线程程序；
2. **AK-12（完整 TCP 协议栈 + `AF_UNIX` + `epoll`）**：RFC 793 TCP 状态机与宿主机真实 HTTP/TCP 长连接收发、`AF_UNIX` 本地流套接字与 `epoll_create1`/`epoll_ctl`/`epoll_pwait`；
3. **AK-13（4 核抢占式 SMP + 硬件按需缺页）**：扩展至 `-smp 4`、每核独立 10 ms CNTV 周期时间片真抢占（打破 EL0 忙循环）+ 工作窃取调度 + VMA 按需零页分配（Demand Zero Paging）；
4. **AK-14（VirtIO-Tablet 鼠标 + 共享内存 VMO 零拷贝双窗原生合成）**：新增 `virtio-tablet-device` 驱动与能力门禁共享 VMO 系统调用，实现独立 EL0 合成域与双 EL0 AutoUI 客户端 `640×480` 零拷贝合成、键鼠切换焦点与故障自愈；
5. **AK-15（可验证 Kernel-Auto 策略字节码 VM + 统一 `arch_hal.h` — M2 验收收口）**：落地寄存器策略 VM 与静态验证器（禁止死循环/越界/超燃料，支持 EL0 动态加载至 IPC/网络包过滤/休眠门禁），并抽离 `kernel/mmu/arch/arch_hal.h` 为 M3 多架构移植（RV64/x86_64）与物理板卡适配收口。
