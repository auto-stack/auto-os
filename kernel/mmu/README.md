# AutoKernel MMU（模块化框架核 / Framekernel）

面向具备通用 MMU 的 SoC 与 PC（`riscv64` → `aarch64` → `x86_64`），采用 **Modular Framekernel**（借鉴 Asterinas 的安全抽象边界 + ArceOS 的编译期可裁剪组件化 + Zircon 的能力对象模型 + io_uring 风格异步完成环）：

- **最小 TCB 内核框架**：仅由受审计底层管理页表域（Domain）、物理页帧、中断与上下文切换。
- **统一并发层次**：进程（Domain + CSpace）→ 核态载体线程（Carrier）→ 用户态绿线程（Scheduler Activations / Upcall）→ 无栈协程（`ak_async` Poll/Waker + `ak_ring` Completion Ring）。
- **可插拔 Linux Personality**：以独立模块承接 ELF 装载、POSIX fd/VFS、Linux syscall 表，不污染核心内核原语，可按产品裁剪关闭。
- **Kernel-Auto 编程接口**：复用 `kernel/core/` 的 `ak_hook_ctx_t` 有界 fuel 策略接口，在调度、ACS 能力审计与低功耗休眠路径支持类型安全的可编程扩展。

## 当前交付

- `crates/autokernel-core-abi`：零外部依赖 `#![no_std]` Rust crate，与 `kernel/core/include/autokernel/*.h` 保持 **逐字节 `#[repr(C)]` ABI 一致**（含布局大小断言、54/64 位单调时钟回绕数学、零堆泛型 `CompletionRing<N>`、能力代际派生与 Hook fuel 校验单测）。

```bash
cargo test --offline --manifest-path kernel/mmu/Cargo.toml
```
