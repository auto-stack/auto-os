# AutoKernel（MCU RTOS + MMU Framekernel）里程碑与演进路线

> **当前状态**：**M1 正式达成（AK-01 → AK-10 全闭环，提交 `34eecf9`）** · **M2 规划就绪（AK-11 → AK-15，待开启实施）**  
> **更新时间**：2027-01-02  
> **架构正本**：[18-autokernel-architecture-and-rtos-integration.md](../design/18-autokernel-architecture-and-rtos-integration.md) · [06-low-power-devices-and-kernel-roadmap.md](../design/06-low-power-devices-and-kernel-roadmap.md) · [kernel/mmu/README.md](../../kernel/mmu/README.md)

---

## 1. 里程碑总览（M1 → M3）

| 里程碑 | 定位 | 阶段范围 | 状态 | 核心交付标尺 |
|---|---|---|---|---|
| **M1** | **首个可用多核 MMU 框架核（POSIX + 原生四外设 + 真实 BusyBox）** | `AK-01` → `AK-10` | ✅ **已达成（`34eecf9`）** | 62.7 KiB 全量 / 42.0 KiB 裁剪 `-nostdlib` ARM64 框架核，共享 MCU `kernel/core/` 原语；2 核真并行 SMP EL0 + 硬件 CoW `fork`/`execve`/`wait4`/信号 + 持久 `AKFS` + VirtIO-Blk/GPU/Input/Net 四驱动 + **未修改上游 `1.91 MiB` `/bin/busybox sh`** 与原生 AutoUI 桌面同核并发，TCG & Spark 硬件 KVM 24/24 冷启零页泄漏 |
| **M2** | **全功能动态生态、TCP 网络、多窗口共享内存合成与可验证 Kernel-Auto 策略引擎** | `AK-11` → `AK-15` | 🧭 **已规划（待开启 `/goal`）** | 真实上游 `ld-musl-aarch64.so.1` 动态多库与多线程 + 完整 TCP/`AF_UNIX`/`epoll` + 4 核抢占式 SMP 与按需缺页 + VirtIO-Tablet 键鼠双窗共享 VMO 零拷贝合成 + 动态加载/静态验证 Kernel-Auto 策略字节码 + 统一 `arch_hal.h` |
| **M3** | **多架构扩展（RV64 / x86_64）与真实 SoC / PC 物理板级启动** | `AK-16`+ | ⬜ 远期规划 | 基于 M2 `arch_hal.h` 移植 RISC-V 64（Sv39 + PLIC/SBI）与 x86_64（4 级页表 + APIC/UEFI），并在真实 ARM64 SoC 平板（含 DRM/KMS 与 ESP32 协处理器）及 PC 虚拟机完成冷启与功耗实测 |

---

## 2. M1 实现内容全景总结（AK-01 → AK-10）

### 2.1 架构与代码家族（零堆同源共享）

- **`kernel/core/`**：纯 freestanding C11 共享原语层（`ak_types.h` 8 B 能力句柄、`ak_time.h` 54/16/64 位回绕时钟、`ak_ring.{h,c}` 32 B 完成环、`ak_async.{h,c}` 无栈协程执行器、`ak_abi.h` CRC-16 跨核封包、`ak_hook.h` 48 B 有界 fuel Hook），**零修改**同时链接进 MCU RTOS（Xtensa/RV32）与 MMU Framekernel（ARM64）。
- **`kernel/rtos/`**：收编 ESP32 AutoOS v2 RTOS（`kernel_v2.at` → 2048 B DRAM），通过 `rtos_core_adapter.{h,c}`、`rtos_ui_bridge_v2.c`（共享 `ak_executor_t` + `ak_cring_t`）及 `ak_xcore_rpc.{h,c}`（CRC-16 跨核帧）完成全栈对齐，Host/S3/P4/C6 零 libc 符号闭合、10k 压测与 RV32 QEMU 实跑全绿。
- **`kernel/mmu/`**：ARM64 模块化框架核 + Rust `#![no_std]` 零依赖 ABI 镜像（`crates/autokernel-core-abi`）。

### 2.2 M1 已实证的六大核心子系统

1. **内存管理与硬件隔离**：39 位 4 KiB 硬件页表（`TTBR0_EL1 + ASID`、严格 `W^X + PXN`、内核与 MMIO 严格 EL1-Only）、SMP 安全位图页帧池（`palloc.c` 含 CoW 引用计数）、ARMv8-A 硬件 `PTE_COW` 写时复制缺页处理（`mmu_clone_cow_table`/`mmu_handle_cow_fault`）、非 CoW 越界立即硬件击杀与代际能力吊销（`EC=0x24, FAR=0x20000000`, `AK_EREVOKED`），所有进程/线程退出后均保持 **`leaked_pages=0`**。
2. **多核并行与四层统一并发**：PSCI `CPU_ON_64` 拉起 CPU 1 加入真双核并发 EL0 调度器（每核 `g_cpu_current[cpu]`、`DOM_RUNNING`、`g_sched_lock`、GICv3 SGI 0 核间中断唤醒、`tlbi vmalle1is` 全核 TLB Shootdown）；四层并发全贯通（硬件保护域 + GICv3 CNTV/WFI 核态载体 + 纯 EL0 有栈绿线程 `gt_switch.S` 与内核 Upcall 投递 + EL1 无栈协程执行器与有界 fuel Hook）。
3. **ELF64 装载与可插拔 Linux/POSIX Personality（`CONFIG_LINUX_PERSONALITY=1/0`）**：
   - 统一支持 `ET_EXEC`、`ET_DYN` PIE（`R_AARCH64_RELATIVE` 重定位）及 **`PT_INTERP` 两阶段动态链接装载**（`/lib/ld-ak.so` + 完整 Linux `auxv` 含 `AT_PHDR`/`AT_BASE`/`AT_ENTRY`/`AT_RANDOM`）；
   - 覆盖完整进程与线程生命周期：`clone(CLONE_VM|CLONE_THREAD|CLONE_SETTLS)` + 硬件 `TPIDR_EL0` TLS + `futex(WAIT/WAKE)`、硬件 CoW `fork`、`execve`（含 `/proc/self/exe`）、`wait4`（含 `WNOHANG`）、`rt_sigaction`/`kill`/`rt_sigreturn`、`mmap`/`munmap`/`mprotect`（严格 W^X）、`brk`、`pipe2`/`dup`/`dup3`/`fcntl`/`sendfile`/`uname`/`ioctl`/`getrandom`；
   - **实证真实生态**：与原生域同核并发跑通冻结直接 AC `hello-ac.elf` 与**未修改 `1.91 MiB` 上游 ARM64 `/bin/busybox sh`**（执行 `uname -srm`、`echo ... > /tmp/bb.txt`、`cat`、`ls`，触发 45 次硬件 CoW 缺页与 510+510 页零泄漏回收）；
   - **编译期零残留裁剪**：关闭 `CONFIG_LINUX_PERSONALITY=0` 后 `nm` 核验 `linux_personality_symbols=0`，`.text` 由 `64,199 B` 缩至 `43,054 B`（立省 **21,145 B**）。
4. **持久分层文件系统 `AKFS`**：基于 VirtIO-MMIO v2 块设备（支持 64 扇区多块 DMA 读）的可读写持久文件系统，支持目录树、`openat(O_CREAT|O_TRUNC)`、读写落盘、`getdents64`/`chdir`/`getcwd`/`unlinkat`/`newfstatat`/`lseek`，宿主机离线回读验证 `/tmp/persist.txt` 与 `/tmp/bb.txt` 双双持久化。
5. **现代 VirtIO-MMIO v2 四驱动闭环**：
   - **VirtIO-Blk**：多扇区 DMA 读、能力门禁持久见证扇区写回与 `AKFS` 刷盘；
   - **VirtIO-GPU 2D + VirtIO-Input**：`320×240 B8G8R8X8` AutoUI M1 多组件桌面（顶部状态栏、AutoOS 徽标、双遥测卡与交互卡），QMP `screendump` 逐像素验证真键盘 `KEY_SPACE` 触发蓝卡→绿卡切换；
   - **VirtIO-Net + 零堆协议栈**：16 槽 RX/TX 网卡驱动 + Ethernet II/ARP/IPv4/ICMP/UDP/Loopback + Linux 套接字系统调用，经 QEMU `-netdev dgram` 与宿主机真二层以太网对端完成 `AK_NET_PING ↔ AK_NET_PONG` 实发实收。
6. **M1 验收基线**：连续 5 轮 M1 双核压测（20 次冷启）+ 全栈 4/4 回归（Core + RTOS + Rust ABI + ARM64 TCG/KVM）= **24/24 次 M1 冷启 100% 通过**（单次冷启 `190–237 ms`）。

---

## 3. M2 详细实施计划（AK-11 → AK-15）

**M2 目标**：在保持 M1 轻量化、零泄漏与可裁剪（`CONFIG_LINUX_PERSONALITY=0` 零符号残留）铁律的前提下，从“静态 BusyBox + UDP + 单原生桌面”跃升至 **“真实上游动态链接库生态 + TCP/AF_UNIX/epoll + 4 核抢占式 SMP 与按需缺页 + 共享内存多窗口键鼠合成 + 动态可验证 Kernel-Auto 策略引擎”**。

### AK-11：真实上游 `musl` 动态链接生态与 `AKFS v2` + 文件映射 `mmap`

- **问题域**：M1 已实证自研 `ld-ak.so` 的 `PT_INTERP` 两阶段装载与静态 `busybox`，但尚未装载真实上游动态链接器 `ld-musl-aarch64.so.1` 及由 `aarch64-linux-musl-gcc` 编译的动态多库/多线程 ELF。
- **核心改动**：
  1. 升级 **`AKFS v2`**（`akfs.{h,c}`）：支持 `mkdirat` 动态创建目录、64 槽位 inode、大文件动态扩容与按页偏移读（支撑文件映射 `mmap`）；
  2. 升级 **`mmu.c` + `linux_personality.c`**：支持 `mmap(fd)` 文件映射、`MAP_FIXED` 覆盖映射、`mprotect` 真实修改 L3 页表读写/执行权限（仍严格拒绝 `PROT_WRITE|PROT_EXEC`）；
  3. 补齐 `ld-musl-aarch64.so.1` 所需系统调用与 `auxv` 契约（如 `set_tid_address`/`futex` 私有标志、`membarrier`、`/etc/ld-musl-aarch64.path` 检索、`clock_gettime`/`nanosleep`），从 `AKFS` 打包真实上游 `/lib/ld-musl-aarch64.so.1` 及动态链接测试程序（含独立自建 `.so` 共享库与 `pthread_create`/`pthread_mutex`）。
- **验收标准**：
  - `readelf -Wl` 确认测试程序为真实动态 ELF（`PT_INTERP=/lib/ld-musl-aarch64.so.1`，动态依赖自建 `libakdemo.so` 与 `libc.so`）；
  - TCG & Spark 硬件 KVM 双端成功运行该动态多线程程序并输出校验标记，`leaked_pages=0`；
  - `CONFIG_LINUX_PERSONALITY=0` 零符号裁剪继续通过。

### AK-12：完整 TCP 协议栈、`AF_UNIX` 本地套接字与事件驱动 `epoll`

- **问题域**：M1 仅有 UDP/ICMP/ARP 与非阻塞 `ppoll`，尚无法承接真实 HTTP/TCP 长连接服务以及 Wayland/本地服务所需的 `AF_UNIX` 流式套接字与 `epoll` 事件多路复用。
- **核心改动**：
  1. 在 `net_stack.{h,c}` 新增 **轻量 RFC 793 TCP 状态机**（`CLOSED`/`LISTEN`/`SYN_RCVD`/`SYN_SENT`/`ESTABLISHED`/`FIN_WAIT`/`CLOSE_WAIT`/`LAST_ACK`）、TCP 校验和、序列号/确认号管理、重传退避及滑动缓冲；
  2. 新增 **`AF_UNIX`（`SOCK_STREAM`）本地内核套接字对/命名路径绑定**（依托 `socket`/`bind`/`listen`/`accept4`/`connect`/`shutdown`/`setsockopt`/`getsockopt`）；
  3. 新增 **`epoll_create1` / `epoll_ctl` / `epoll_pwait`**（统一监听 `FD_SOCKET`、`FD_UNIX`、`FD_PIPE_R` 的 `EPOLLIN`/`EPOLLOUT` 就绪态与阻塞唤醒）。
- **验收标准**：
  - 宿主机 Python 真实 TCP 客户端经 QEMU `-netdev dgram` 与内核内 EL0 HTTP/TCP 服务端完成真实 **SYN/SYN-ACK/ACK 三次握手 → `GET /status` → `HTTP/1.1 200 OK` 响应 → FIN 四次挥手**；
  - 跨进程 `AF_UNIX` 服务端/客户端 + `epoll_pwait` 实证双向流通信；
  - TCG & KVM 全绿，`leaked_pages=0`。

### AK-13：4 核抢占式 SMP 调度器与硬件按需缺页（Demand Zero Paging）

- **问题域**：M1 为 2 核 SMP 且依赖 EL0 主动 `yield`/syscall 切换，且 `mmap`/`brk`/用户栈为立即分配物理页；真实多任务桌面与服务需要时间片硬件抢占、4 核扩展与按需缺页省内存。
- **核心改动**：
  1. 将 `AK_MAX_CPUS` 扩展至 **4 核（`-smp 4`）**：`boot.S`/`link.ld` 分配每核独立 EL1 栈，`smp.c` 循环 PSCI `CPU_ON_64` 拉起 CPU 1/2/3 并初始化各自 GICv3 Redistributor（`stride=0x20000`）；
  2. 开启 **每核独立 GICv3 `CNTV` 10 ms 周期时间片抢占中断**：`ak_on_irq` 捕获 EL0 时钟中断后安全触发重调度，实现真正的 **非协作时间片抢占**（实证 EL0 死循环计算任务被硬件定时器抢占而不饿死其它核/任务！）+ 工作窃取调度；
  3. 引入 **VMA 表与硬件按需零页（Demand Zero Paging）**：`mmap(MAP_ANONYMOUS)` 与大 `brk`/栈仅登记 VMA 区间，在首次 EL0 访存缺页（Translation Fault）时动态分配 4 KiB 零页并映射，区分合法缺页与 `rogue` 非法访存（仍立即击杀）。
- **验收标准**：
  - `-smp 4` 下 `smp_cpus=4`，4 个核心均产生真实 EL0 执行与系统调用计数；
  - 专用 `preempt_probe` 实证纯计算忙循环被硬件 CNTV IRQ 抢占；
  - 专用大区间 `mmap`（如 256 KiB 只触碰 2 页）实证仅消耗 2 个物理帧（`demand_pg>=2`），退出后 `leaked_pages=0`；
  - TCG & 硬件 KVM 连续压测零死锁、零竞态。

### AK-14：VirtIO-Tablet 鼠标输入与共享内存 VMO 零拷贝多窗口原生合成器

- **问题域**：M1 仅有单原生域通过系统调用直接刷全屏帧缓冲，尚未实现“多个隔离 EL0 AutoUI 客户端各自渲染 + 共享内存 VMO 零拷贝交给独立合成域合成 + 真实键鼠切换焦点”的微内核/框架核图形架构。
- **核心改动**：
  1. 新增 **`virtio_tablet`（VirtIO-MMIO v2 `virtio-tablet-device`）** 驱动，支持绝对坐标 `ABS_X`/`ABS_Y` 与鼠标左键 `BTN_LEFT` 事件；
  2. 新增能力门禁 **共享内存对象 VMO 系统调用**（`AK_SYS_VMO_CREATE`、`AK_SYS_VMO_MAP`、`AK_SYS_VMO_GRANT`、`AK_SYS_FB_COMMIT_VMO`），引用计数共享页帧跨保护域映射（严格隔离、销毁自动回收）；
  3. 升级分辨率至 **`640×480 B8G8R8X8`**，构建 **独立 EL0 原生合成域（`compositor.elf`） + 两个独立 EL0 AutoUI 客户端域（`win_a.elf`、`win_b.elf`）**：客户端各自向共享 VMO 渲染窗口内容并经 Completion Ring + Upcall 通知合成域合成与绘制光标；QMP 注入真实 **鼠标移动+点击切换焦点窗 + 键盘输入**，并实证强杀任一客户端后合成器零崩溃且自动回收窗口与 VMO 帧。
- **验收标准**：
  - QMP `screendump` 逐像素验证 `640×480` 同屏双窗布局、鼠标点击焦点高亮切换、键盘触发焦点窗变色；
  - 客户端故障隔离与 VMO 引用计数归零回收（`leaked_pages=0`）；
  - TCG & 硬件 KVM 双端全绿。

### AK-15：可验证 Kernel-Auto 策略字节码引擎 + 统一 `arch_hal.h`（M2 收口验收）

- **问题域**：M1 的 Kernel-Auto Hook 仍为内核态静态编译 C 回调，尚未实现用户态可动态装载、经内核静态验证器安全检查并受燃料预算约束的可编程扩展；同时多架构移植需要把 ARM64 依赖收口至清晰的 `arch_hal.h`。
- **核心改动**：
  1. 在 `kernel/core/` 与 `kernel/mmu/` 落地 **Kernel-Auto 极简安全指令集虚拟机（`ak_vm.{h,c}`）与静态验证器（`ak_verify.c`）**：
     - 寄存器机（`r0..r7` + 只读 `ctx` 字段访问 + 有界算术/比较/前向跳转，静态禁止向后跳转消除死循环 + 强制指令条数与燃料上限 + 越界访问静态拒载）；
     - 新增能力门禁系统调用 `AK_SYS_HOOK_LOAD(point, bytecode, len)`，允许授权域动态下发策略程序挂载到 `AK_HOOK_IPC_FILTER`、`AK_HOOK_NET_FILTER`（XDP 风格包过滤）与 `AK_HOOK_IDLE_ENTER`；
  2. 抽离 **`kernel/mmu/arch/arch_hal.h`**（统一页表、中断/IPI、计时器/WFI、SMP 启动、TrapFrame 接口），`arch/aarch64/` 成为首个标准实现，确保内核上层 `src/` 与 `personality/` 零直接 ARM64 内联汇编依赖；
  3. **M2 终验**：4 核 TCG & Spark 硬件 KVM 连续 5 轮压测（20 次冷启，含 `busybox` + `musl` 动态多线程 + TCP HTTP + `AF_UNIX`/`epoll` + 双窗共享 VMO 键鼠合成 + Kernel-Auto 动态加载策略与恶意字节码拒载反例）+ 全栈 4/4（含 MCU RTOS）回归 + 零残留裁剪审计。
- **验收标准**：
  - 静态验证器实证拒绝含向后环路/越界读/非法操作码的恶意字节码（`vm_rejected>=3`）；
  - 合法动态策略字节码在运行时实证拦截特定 UDP/TCP 端口或改写 IPC（`vm_execs>=2`）；
  - `src/` 与 `personality/` 零裸 `mrs`/`msr`/`tlbi`/`hvc` 硬编码，完全经 `arch_hal.h` 抽象；
  - 24/24 M2 冷启 + 全栈 4/4 全绿，`leaked_pages=0` → **正式宣告 MMU OS 内核里程碑 M2 达成**。

---

## 4. M2 之后的演进方向（M3 预览）

- **多架构横向移植**：沿用 M2 冻结的 `arch_hal.h`，补齐 `arch/riscv64/`（Sv39 + OpenSBI + PLIC）与 `arch/x86_64/`（4 级页表 + APIC + UEFI/Multiboot2）；
- **真实物理硬件落地**：ARM64 SoC 实机板卡启动（Device Tree 枚举 + 物理 DRM/KMS + eMMC/NVMe + 与 ESP32 协处理器通过 `ak_xcore_rpc` 实机联动）；
- **Auto 语言直编内核策略与服务**：将 `ak_vm` 字节码直接接入 `auto-lang` 编译器后端，实现“写 Auto 函数 → 静态验证 → 热注入内核策略点”的完整体验。
