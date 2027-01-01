# Known debt and verification limits

<a id="os153-inventory-path"></a>

## OS153-INVENTORY-PATH · 归档后的 ARM64 证据复算（closed，2026-12-31）

- 2026-12-30，[PLAN-158（原立项编号 PLAN-156）](archive/158-spark-zcore-arm64-linux-abi.md)立项盘点。以 `~/autostack/plan-artifacts/plan-153/auto-os` 为根，检查 `inventory/manifest.json` 的 `inputs`。39 项中仅 `~/autostack/.wt/os-153/auto-os/experiments/zcore/arm64/tools.sha512` 随实施树清理而缺失。[旧检查器 inputs](../../experiments/zcore/arm64/check.py) 按原绝对路径逐项读取，会在此处中断。当前主检出同相对路径文件的 SHA-256 与原记录均为 `19544a7dcf7d36f4d645a96e5fa21d82a198772d0cd0f1ca645565102f27f639`。此处核对了清单与文件，未重跑历史批次。
- K-05 维护者在 PLAN-156 T-01 提供可复现的只读复算入口，记录唯一旧路径、固定版本的仓内相对路径及摘要。拒绝替换内容、其他缺项或任意路径回退。原清单、归档证据和已清理工作树保持原状。能从现有主检出完整复算四批历史记录并验证上述拒绝路径，更新复跑说明后方可关闭。此项与 WFI 唤醒分开跟踪。
- [T-01 复算](../reports/plan-158.md)已按原摘要验证四批 40 轮，并拒绝错误摘要、字节替换和任意同名缺项。见[新入口](../../experiments/zcore/arm64/abi/replay153.py)。
- 2026-12-31 关闭：F-04 返工后同时核原址、回退路径与路径组件，仅允许固定包内 `musl-gcc` 别名；经[独立终审](../reviews/plan-158.md#review-03)落地并移除 `.wt/os-156` 后，已于主检出 `~/autostack/spark-k05/auto-os` 复跑 14/14 ABI 单测（含 9 项路径拒绝对照，`0.125 s`）与四批 PLAN-153 历史原件 40/40（`native02` `8.797 s`、`review153-01` `7.344 s`、`review153-02` `7.233 s`、`delivery153` `7.294 s`），满足全部关闭条件。

<a id="compositor-drm-164"></a>

## Spark 上的原生 DRM/KMS Wayland 合成器 Phase 1–2 兼容范围（open，实机硬件平面与系统会话边界）

[PLAN-164](archive/164-spark-native-drm-wayland-compositor.md) · [PLAN-165](archive/165-spark-compositor-phase2.md) · [报告 165](../reports/plan-165.md) · [独立终审 165](../reviews/plan-165.md#review-01) · [复现命令](../../experiments/compositor/phase2/README.md)

- **已在 PLAN-165（Phase 2）关闭项**：
  1. **透明全屏直出判定收紧（原 PLAN-164 复审非阻断备注）**：已撤除 `wayland.rs` 中 `|| e.fullscreen` 捷径，实现 `wl_region::{add, subtract}` 与 `wl_surface::set_opaque_region`，并在 Aunix 与 StarryOS 上实证未设 `opaque_region` 的全屏 `ARGB8888` 表面被拒绝直出（`translucent_fs_rejects=1`），补设覆盖 `opaque_region` 后经 `ATOMIC_TEST_ONLY` 切入直出；
  2. **`linux-dmabuf` 零拷贝直出**：已交付 `zwp_linux_dmabuf_v1` v3 + `DRM_IOCTL_PRIME_FD_TO_HANDLE` + `ADDFB2` + `ATOMIC_TEST_ONLY` 零拷贝主平面直出（Aunix 与 StarryOS 双核 `dmabuf_direct_commits=2`、`--force-composite` 像素逐位一致）；
  3. **XKB 键盘文本输入、跨客户端剪贴板与原子 DPMS**：已交付纯 Rust XKB v1 键图 + 多键盘 `evdev` + `wl_keyboard`（真实 `libxkbcommon-1.13.1` 解码 `aUtOS-165`）、`wl_data_device_manager` v3 管道剪贴板传输，以及 `F11`/`F12` 真实原子 `ACTIVE=0/1` DPMS 休眠零提交与唤醒像素逐位恢复。
- **仍留待实机选板与后续集成验证项（open）**：
  - **硬件多平面实机验证**：`drm.rs` 与 `planner.rs` 已实现 `PRIMARY`/`CURSOR`/`OVERLAY` 多平面枚举、64×64 硬件光标原子快路径及 Overlay 预检并通过 16/16 离线 Rust 单测；但 Spark QEMU `virtio-gpu-pci` 在 Linux 6.18 与 StarryOS 上均仅暴露 `count_planes=1`（主平面，软件光标安全回退 `sw_cursor_fallbacks >= 1`）。真实硬件 Cursor / Video Overlay 平面及 GPU EGL/Vulkan/GBM 显式同步围栏（`IN_FENCE_FD`/`OUT_FENCE_FD`）留待选定 ARM64 实机 SoC 后验证；
  - **系统级会话与扩展协议**：未覆盖 `libinput` 多点触控手势、IME（`zwp_text_input_v3`）、多显示器热插拔/旋转/高分屏分数缩放、`seatd`/`logind` 多会话切换与实机整机功耗对比。

<a id="starryos-arm64-163"></a>

## Spark 上的 StarryOS ARM64 K-01 → K-03 兼容范围（open）

[PLAN-163](archive/163-spark-starryos-arm64-replay.md) · [执行报告](../reports/plan-163.md) · [独立终审](../reviews/plan-163.md#review-01) · [复现命令](../../experiments/starryos/arm64/README.md)

- **Spark KVM GICv3 ITS 与 NVMe 中断路径边界**：在 Spark Linux KVM + QEMU 8.2.2 上，默认启用 GICv3 ITS（`its=on`）时，StarryOS ARM64（`rcore-os/tgoskits@79fe5091`，0 补丁）驱动 NVMe MSI-X 会触发宿主机 `KVM_SET_DEVICE_ATTR failed: Group 4 attr 0x1: Bad address` 并导致块设备初始化失败。配置 `-machine virt,gic-version=3,its=off` 后，NVMe 走 GICv3 SPI INTx 路径在原生 ARM64 KVM 下稳定高速运行（零补丁，裸启至正常关机 `0.215 s`，全部 KVM 冷启 `1.300～7.457 s`）。未来若在 ARM64 StarryOS 启用 MSI-X / ITS 高队列并发或实机 PCIe 设备，需另行验证上游 `arm-gic-driver` ITS 初始化路径。
- **图形合成与异步刷屏边界**：当前验证复用 `1024×600` 来宾软件合成器 `compositor_multi`（经 StarryOS `/dev/fb0` + `virtio-gpu-pci` 与 `/dev/input/event{0,1}`），在 Aunix KVM、StarryOS TCG 与连续两轮 StarryOS KVM 上实现双窗像素逐位一致；未覆盖上游 Weston DRM/KMS 路径、硬件 GPU 加速、桌面 Shell/Launcher 图标、多显示器、网络栈或实机板级驱动。TCG 模式沿用 `-icount shift=auto,sleep=on` 避免冻结 `auto-ui-tool` 100 ms 墙钟超时，KVM 路径严格禁用 `-icount`。
- **只读根盘与权限隔离边界**：StarryOS 将 512 MiB NVMe ext4 挂载为可写根盘 `/`；`session163` 启动后立即降权至 UID/GID 1000 并验证向 `/` 写入被拒（`EACCES`）、向 `/data/session` 持久化写入跨全新 QEMU 冷重启读回一致（含 `ftruncate`/`fsync`/`unlink`/`sync`）。未覆盖双分区独立只读根盘、完整多用户登录（PAM/systemd）或不可信多租户隔离。

<a id="zcore-arm64-162"></a>

## Spark 上的 zCore ARM64 可写块盘与多应用桌面会话兼容范围（open）

[PLAN-162](archive/162-spark-zcore-arm64-writable-session.md) · [执行报告](../reports/plan-162.md) · [独立终审](../reviews/plan-162.md#review-01) · [复现命令](../../experiments/zcore/arm64/session/README.md) · [补丁说明](../../experiments/zcore/arm64/session/patches/README.md)

- **可写块盘与文件系统边界**：补丁 `0031-arm64-writable-data-sfs.patch` 在单核 ARM64 zCore 上保留 VirtIO-Blk 0（`rootfs.sfs`）为 `ReadOnlyFs`/`ReadOnlyINode` 只读根盘（向 `/` 写入干净返回 `errno=5`），自动挂载第二块 VirtIO-Blk 1（`data.sfs`）经 512 B 扇区对齐写穿透 `RwVirtioBlkDev` 至 `/data`，并实现真实 `VIRTIO_BLK_T_FLUSH = 4` 与 `sys_sync`/`sys_fsync`/`sys_fdatasync` 刷盘（跨全新 QEMU 冷重启读回与 `ftruncate`/`rename`/`unlink` 全过）。当前为单核同步写穿透 SFS（无日志/崩溃事务恢复、无写回页缓存、无中断驱动块 I/O、无 ext4/F2FS），未来若接入多核 SMP 或高吞吐写回缓存需另行引入 IRQ-safe 块队列与崩溃一致性测试。
- **多窗口合成与会话边界**：`compositor_multi.c`（`1024×600`）验证了多应用并发（左槽自动 RQHost `autonix-counter` + 右槽持久化 `notes_pad`）、焦点切换与独立关窗回收；仍属来宾软件 `fb0` 合成，未覆盖完整桌面 Shell/Launcher 图标、DRM/KMS 物理直显、硬件 GPU 加速、动态窗口拖拽缩放、高分屏或实机板级驱动。
- **冻结 `auto-ui-tool` 100 ms `recv_wait` 与单核 TCG 时钟边界**：诊断 `diag-p161-tcg-ctrl4` 与 `diag-tcg-x925-*` 实证冻结 PLAN-160 `auto-ui-tool`（`rqhost.rs:454`）的硬编码 100 ms 墙钟超时在单核 QEMU TCG（指令速率慢约 20×）下会与默认真实墙钟 `CNTVCT_EL0` 冲突。`run.py` 仅对 TCG 模式启用官方指令耦合虚拟时钟 `-icount shift=auto,sleep=on`（3/3 稳定通过）；KVM 正式路径始终使用真实硬件时钟且 `check.py` 显式禁止 KVM 参数包含 `-icount`。若后续更新 `auto-ui-tool`，建议适度放宽或可配置 `serve_adopt_once` 探针读超时以惠及纯仿真环境。

<a id="zcore-arm64-160"></a>

## Spark 上的 zCore ARM64 Counter RQ 窗与 K-05 闭环边界（open）

[PLAN-160](archive/160-spark-zcore-arm64-counter-rq.md) · [执行报告](../reports/plan-160.md) · [独立终审](../reviews/plan-160.md#review-01) · [复现命令](../../experiments/zcore/arm64/rq/README.md) · [补丁说明](../../experiments/zcore/arm64/rq/patches/README.md)

- **单窗与输入/合成边界**：K-05 E 在单核 ARM64 zCore（28 份实验补丁 `0001`–`0028`）上以软件合成单窗 Wayland + `virtio-gpu-device` + `virtio-tablet-device`（`event0`）+ `virtio-keyboard-device`（`event1`）验证了独立窗、自动 RQHost 窗（实施监听 66～95 ms / 复审 68～84 ms）、`adopt` 后代子进程回收与显式 `SIGTERM` 断连（`HostLost`）。未覆盖多窗口合成、DRM/KMS 物理直显、硬件 GPU 加速、SMP、高分屏缩放或实机板级驱动。
- **块设备与页缓存边界**：补丁 `0028` 通过 64 KiB 连续 DMA 多扇区 split-virtqueue `VirtIoBlk` 与 256 MiB 上限 `RoPageCache`（16 页预读）将全部 20 次 KVM 冷启单测收敛至 `1.524～4.803 s`（独立复审 `1.045～4.493 s`）。该块路径仍仅用于单核轮询只读 SFS（未注册 GIC 中断），若未来启用写回缓存、可写持久化、中断驱动块 I/O 或超出 rayboot 1 GiB 线性映射上限，需另行引入 IRQ-safe 锁与引导器演进。
- **信号与退出边界**：补丁 `0026`/`0027` 实现 `UnixStream::shutdown` 与进程退出时经 `Weak<UnixStream>` 唤醒阻塞的 `accept_until`/`recv_until` 线程（保持跨进程共享 fd 语义不被提前破坏）；当前面向 `SMP=1` 协作异步调度，若未来开启 `SMP > 1` 需在持有 `state`/`lanes` 锁内复检 `cancel()` 状态。自动 RQHost 模式下 `ui-desktop` 以 `Stdio::null()` 派生守护进程，验证通过 `compositor` `SO_PEERCRED` PID 与 `adopt` 后代回收交叉核实。既有 [WFI 唤醒问题](#zcore-arm64-153)、StarryOS ARM64 复验与实机选板均作为独立后续路线跟踪。

<a id="zcore-arm64-159"></a>

## Spark 上的 zCore ARM64 Counter 独立窗兼容范围（open）

[PLAN-159](archive/159-spark-zcore-arm64-counter-window.md) · [执行报告](../reports/plan-159.md) · [独立终审](../reviews/plan-159.md#review-01) · [复现命令](../../experiments/zcore/arm64/window/README.md) · [补丁说明](../../experiments/zcore/arm64/window/patches/README.md)

- **图形与输出边界**：当前验证基于 QEMU `virt` 单核、`virtio-gpu-device`（800×600 `/dev/fb0` + 显式 `flush()`）、`virtio-tablet-device`（`/dev/input/event0` + GIC-400 SPI IRQ）以及来宾内单窗 `libwayland-server` 软件合成器。未覆盖多窗口合成、DRM/KMS 物理输出、硬件 GPU/Vulkan/GLES 加速、SMP、高分屏缩放或实机面板驱动。Counter 默认 480×680 窗口在 800×600 屏幕裁去底部空白区，所有按钮与显示文本完整可见可点。
- **只读根盘与内存边界**：因预构 `aarch64_uefi.efi`（rayboot）仅建立 1 GiB 线性映射，zCore 固定 `-m 1G` 并使用 `0x4000_0000..0x7000_0000`（768 MiB），通过只读 VirtIO-Blk `rootfs.sfs` 与有界 $O(1)$ 4 KiB 页缓存（上限 160 MiB）承载运行库与二进制；若未来载荷超过单核 1 GiB 映射上限，需另行演进引导器或外挂块设备策略。
- **事件循环与退出边界**：补丁 `0016`/`0020`/`0024` 覆盖 Wayland `wl_shm` 所需的 `memfd` 固定 VMO、`epoll`/`eventfd2`/`timerfd`/`socketpair` 与 `exit_group`/`kill(SIGTERM/SIGKILL)` 唤醒阻塞兄弟线程。`epoll_pwait` 仍采用 1 ms 定时轮询而非统一对象等待表，`STATX`/`CLOSE_RANGE` 通过标准 `ENOSYS` 回退，不包含完整信号投递或不可信多租户隔离。RQHost 窗口、自动拉起与 ≤10.000 s 收紧门禁留待 K-05 E 独立验证，既有 [WFI 唤醒问题](#zcore-arm64-153)继续单独跟踪。

<a id="zcore-arm64-156"></a>

## Spark 上的 zCore ARM64 GNU 兼容范围（open）

[PLAN-158（原 PLAN-156）](archive/158-spark-zcore-arm64-linux-abi.md) · [执行记录](../reports/plan-158.md) · [独立终审](../reviews/plan-158.md#review-03) · [复现命令](../../experiments/zcore/arm64/abi/README.md)

- [F-01、F-02 返工](../reports/plan-158.md#repair01)及[第三轮独立终审](../reviews/plan-158.md#review-03)已经覆盖指定 libc 的保护回退、私有匿名栈页释放与复用，以及关 fd、去名后带共享映射正常退出和 UDF 两种情况。0013 仍不直接实现 MADV_GUARD_INSTALL，不支持通用 madvise。后续若要扩大内存建议或退出语义，需以相应映射类型、页面重访与并发终止验证权限、页内容和每个对象的最后释放。
- 共享页限单核 RamFS、固定长度、同时存在的映射。V-10/V-12 在 fork 后用独立打开或接收的描述符建图，V-10 的文件读取只核私有写隔离。0012 以弱引用查找 VMO，最后视图解除后不会把脏页写回 inode。若后续消费者需普通 I/O 一致性，先复现写共享页、pread、最后解除、按名重开和重新映射的差异，补写回与失效链路。另用先映射后 fork、截断和非对齐裸调用补验。当前错位在 glibc 入口被拒，内核裸调用尚未独立验证。
- 线程覆盖同一进程的 futex、pthread 与单线程 fork，UDF 只核信号 4。跨进程共享 futex、进程组、完整信号递送、健壮锁和多线程 exec 等需各自的真实竞争、异常退出和回收对照。后代托管复现使用三代进程及最近存活托管者，未覆盖并发退出竞态。
- 本地 IPC 覆盖单个普通 fd、路径流、非阻塞独占竞争和受控降权。若 D/E 需要更多能力，先以实际调用和故障复现确认事件循环、阻塞锁、多个控制项、权限、命名空间或设备依赖，再用真实客户和宿主的拒绝、清理及接管验收。此实现没有提供完整的权限隔离，不运行不可信负载。不得据此判断完整桌面或发行环境兼容。原有 [WFI 唤醒问题](#zcore-arm64-153)继续单独跟踪。

<a id="zcore-arm64-153"></a>

## Spark 上的 zCore ARM64 空闲唤醒（closed，2026-12-31）

[PLAN-153](archive/153-spark-zcore-arm64-native.md) · [PLAN-161](archive/161-spark-zcore-arm64-wfi-wakeup.md) · [执行报告](../reports/plan-161.md) · [独立终审](../reviews/plan-161.md#review-01) · [复现命令](../../experiments/zcore/arm64/wfi/README.md)

- **WFI 与用户态 GICv2（closed，2026-12-31）**　历史 [PLAN-153](archive/153-spark-zcore-arm64-native.md) 在 `gic-version=2,kernel-irqchip=off` 下复现 `WFI` 卡死，曾以 `0007-test-idle.patch` 的 `spin_loop()` 暂代。2026-12-31 [PLAN-161](archive/161-spark-zcore-arm64-wfi-wakeup.md) 实证定位根因：在 Spark Linux 6.11 KVM + QEMU 8.2.2 上，无论 `CNTP`（IRQ 30，`diag-wfi01`）还是 `CNTV`（IRQ 27）+ `ISB` + 修正 GICv2 spurious EOI（`diag-wfi02`），甚至独立 Tianocore `QEMU_EFI.fd`（`-boot menu=off,strict=on`，零 zCore 代码），在用户态 GICv2（`!irqchip_in_kernel`）下都会因缺少内核态 VGIC 而在 `kvm_vcpu_halt()` 永久停滞。增量补丁 `0029`–`0030` 新增 ARM64 GICv3 驱动（`GICD`+`GICR`+`ICC_*_EL1`，启动期经 `GICD_PIDR2` 自动探测 GICv2/GICv3）、统一 `CNTV`（IRQ 27）并彻底撤除 `0007` 的 `spin_loop()` 权宜分支恢复真实 `cortex_a::asm::wfi()`（反汇编确证 `d503207f wfi`）。经正式验收 `formal03` 与独立终审 `review161-01`（各 28 次冷启，零外部刺激）验证：Spark 内核态 KVM GICv3（`gic-version=3,kernel-irqchip=on`）3 轮 20×50 ms 空闲定时唤醒全过（`1.831～1.944 s`），宿主机空闲 CPU 占空比从轮询基线 **83.1%** 降至 **1.96%–4.90%**；同份二进制在 GICv3 TCG（`15.39%`/`17.14%`）与自动回退 GICv2 TCG（`25.83%`/`24.79%`）同样全过，并完整通过 PLAN-160 23 冷启 Counter RQ 窗回归（18/18 KVM 例 `1.008～4.854 s` ≤ `10.000 s`，自动监听 `66～102 ms` ≤ `5000 ms`）与 12/12 变异反例。低功耗深睡与实体板驱动继续按后续板级路线单独验证。
- **KVM 验证缺口（已补齐）**　首次 linux01、up01/cold1、native01 在 QMP 前因设备访问被拒。恢复时当前会话已有权限。native02 的 Aunix KVM、适配版独立 zCore TCG、三次连续 KVM 冷启和真实反例均通过，保留历史失败。复跑前检查当前账号权限。
- **固定上游 ARM64 故障（实验范围已适配）**　K-05 维护者按[补丁顺序](../../experiments/zcore/arm64/patches/README.md)可复现内核栈、用户 SP、固定映射、故障伪零和 KVM 日志异常。锁定版本的原版仍有这些问题。适配版已核对两种加速器的正例及错盘、退出 7、非法指令等全部反例。后续换基线时逐项撤回并重验，完整信号分派、通用二进制串口与可写根盘不在本期合同内。

<a id="starryos-usability-147"></a>
<a id="starryos-usability-151"></a>

## StarryOS 普通用户会话与正式装配（open）

[PLAN-151](archive/151-starryos-desktop-usability.md) · [阶段报告](../reports/plan-151.md) · [复现](../../experiments/starryos/usability/README.md)。前序实验见[会话装配](#starryos-session-143)。

- **StarryOS r02 装配来源已通过独立复审。** [独立目标](../../../auto-os-distro/docs/plans/OS-151.md) 统一锁定装配。r8、r9 脱离旧盘从新目录启动，复验了 1440×900 的菜单、图标、标题、窗口、普通用户及跨重启保存。原 D06 r05 未改，依然不能单独承担桌面 Shell。冻结开发 ELF 的跨路径重新编译、签名发布和其他分辨率均未验证。
- **Dock 设置页高亮和即时切换（open）**　r8 在系统设置内点击顶部、底部、顶部。API 回读与文件更新正常，当次 Shell 仍在底部。r9 重开机时文件、API、宿主和实际位置均为顶部，六个默认图标避开 Dock，但点开设置仍高亮底部。见 r8/top.png、r9/reboot.png 和 r9/dock.png。旧 r7 首行被挡的部分已在 r02 修复。设置应用需核对冻结前端首次加载，桌面需核对实时更新、自定义布局和底部命中区。双向切换与冷启动的高亮、API、文件和实际位置均一致后关闭。
- **退出与权限边界（open）**　r8 末窗关闭后服务端和客户端均消失，RQHost wait 为 0，客户端仍记 HostLost。r9 仅监听时受控 TERM 和 wait 143 可辨。需验证异常断连与正常退出能单独分类。Weston、设备和诊断控制台仍属 root。自动登录仅用于隔离的 QEMU，正式登录、重登、权限隔离与故障恢复另验。
- **退出记录的自动校验不完整（open）**　[PLAN-151 终审](../reviews/plan-151.md)复核了 r8、r9 原始日志，四个受监督角色的 PID、退出原因和回收记录一致。[verify_restart.py](../../experiments/starryos/usability/verify_restart.py) 的 `facts()` 只取各角色首条 WAIT 的状态码，并检查存在成功关闭行。用 r8 和 r9 的副本及 r02 锁重放，分别将 r9 的 rq WAIT 从 `term=1` 改成 `term=0`、将 desktop WAIT 的 PID 从 212 改成 999、在 `K03B_CLOSED rc=0` 前插入 `K03B_CLOSED rc=1`，三次均被接受。关闭条件为逐角色核对启动 PID、TERM 和唯一 WAIT，要求唯一成功关闭记录，拒绝上述三种矛盾及重复或缺失的 WAIT，原样 r8、r9 仍能通过。

<a id="starryos-session-143"></a>

## StarryOS 的桌面会话装配（部分解决）

K-03A 以下记录为原基线。K-03B r02 已在独立目标内补齐 Shell、菜单、图标与标题，验证了 1440×900 输出和普通用户会话。原工具与后续未决范围见[最新记录](#starryos-usability-151)。

[PLAN-144](archive/144-starryos-desktop-session.md) · [实测与输入](../reports/plan-144.md) · [复跑](../../experiments/starryos/session/README.md)。AutoOS 装配负责人维护来宾和同源工具对照，桌面呈现由 AutoUI 与应用入口共同核对。

- **发行工具缺少 Shell 子进程入口。** 用 D06 r05 的原工具启动桌面，`--internal-desktop-shell` 返回 2，只有空宿主。保留原工具给 RQHost，单独装入 `k03-shell` 后可显示并交互。冻结版完整工具在 Linux 关闭默认特性构建时亦有 E0425 和 E0658。关闭条件为正式制品同时具备 Shell 和 RQHost 入口，在同一发行校验下复跑 V-02～06，不再需要额外工具。
- **桌面显示及入口。** 1024×768 输出时默认 1280×800 窗口部分遮挡，需用 Super 拖动。主题包缺失，七个 lucide 图标显示占位。空开发注册表仍投影 11 个默认快捷方式。经安装态 Launcher 打开的 Notes、Explorer 和 AutoTerm 标题沿用“启动器”。关闭条件为正式装配的快捷方式与可用应用一致，图标可辨，当前输出下可操作且标题反映对应应用。会话中使用安装入口直接启动 Launcher，未验证 Shell 图标到 ACE 应用的路径。
- **会话所有权与权限。** 交互 shell 过迟 wait 曾返回 127。实验监督进程立即等待并在末窗退出后清理仅本次使用的 socket 与锁。最后一个 RQ 窗口手动关闭时客户端可记 HostLost，服务端记录末窗退出，实测两进程均为 0。当前以 root 在一次性来宾内验证。正式会话需确认普通用户私有目录的生命周期、重登、正常关闭和异常断连可区分，启动失败可回收。具体复现见报告 r1 和 r2。

<a id="zcore-qemu-142"></a>

## zCore 独立内核的通信、图形和进程兼容性（open）

[PLAN-142](archive/142-zcore-x86-64-native-counter.md) · [实测与编号](../reports/plan-142.md) · [复现命令](../../experiments/zcore/README.md)。AutoOS 内核适配负责人维护 x86_64 实验补丁、来宾装配与回归，内核接口对应 rcore-os/zCore 的 Linux 层及驱动。未向上游提交修改。

- **上游差异与兼容范围**　上游 8de51f4 的固定地址取指、退出状态、非零身份、Unix 流、传 fd、共享映射和事件循环缺口均有来宾复现。14 个实验补丁只覆盖当前 x86_64 单核路径。`clone(0x4111)` 已挂起父线程至 exec 或退出，地址空间仍隔离。未覆盖共享 VM 传回 exec 错误、只读文件映射中途截断后的 SIGBUS。mprotect、共享 futex、完整权限模型、阻塞锁、通用信号和 SO_SNDTIMEO 等不完整。不能据此运行不受信任的负载。升级或替换补丁时重放双流、异常退出、安装正反例、锁竞争、对端、传 fd 与进程回收。
- **图形路径**　历史的无首帧阻断已解除。原版 Weston 路径尚缺 signalfd4 和 DRM 设备。已验证的是来宾内单窗口软件合成、fb0 和 PS/2。独立窗 480×680 在 800×600 屏幕裁掉底部，控件完整。保留全窗可视、DRM 和多窗口的范围差异。扩大支持前另验分辨率、输入、缓冲生命周期和额外设备。
- **自动宿主就绪，独立复审通过**　k27 与 full26 的 a28 在 `/bin/session?rq` 超过 5 秒。0014 修正父线程等待、ELF 读取与单核锁路径。k30 与 full31 连续两轮的四次监听为 152、118、121、143 毫秒，控制和应用通道、显示、末窗回收及显式断连均通过。旧超时、5001 毫秒和缺启动器探测均被拒绝。T-08 已复查，原监听和握手期限不变。
- **验证成本，独立复审通过**　保留 r1 显式首帧串口穿插、f1 自动窗口 13.954 秒与 f2 联合 IPC 10.618 秒的失败。按[计时入口](../../experiments/zcore/README.md#t-07-冷启与计时)让来宾一次写出完整短记录，逐例新建并在复读校验后清理 ESP。g1、g2 连续两轮最慢 9.228746416 秒，包含退出与清理。余量约 0.77 秒，负载变化仍需关注。若后续复现超限或就绪失败，按同一口径重新打开对应问题，不用均值或拆分断言验收。

<a id="starryos-qemu-125"></a>

## StarryOS 的 QEMU 机型与首帧兼容性（open）

- **范围** [PLAN-125](archive/125-starryos-x86-64-native-counter.md) x86_64，TGOSKits `79fe5091`，QEMU 6.2、OVMF edk2-stable202508-r1、D06 r05。证据见[执行报告](../reports/plan-125.md)。首期使用 q35 和可见画面检查。
- **旧机型** 同一图形内核、1 GiB、单核、NVMe 原生盘、无 VirtIO 图形，`-machine pc` 缺 ACPI MCFG，`somehal::driver` 记录 `TableNotFound("MCFG")`，随后在 `drivers/rdrive/src/lib.rs:110` 报 `rdrive not init`。只切到 `-machine q35` 通过原生双流。AutoOS 装配固定 q35。若需要支持旧机型，由上游平台层处理缺表路径，原配置冷启通过 V-02 后再扩支持范围。未改内核。
- **首帧和输入** 运行[实验](../../experiments/starryos/README.md)，在 `OS125_READY` 后立即取图。RQ 偶见“窗口未登记”，`trial` 移入鼠标后显示计数，`a3`、`a4` 也观察到画面晚于进程就绪。另在 `a1` 首次点独立窗关闭钮后窗口仍可见，再次点按正常退出。尚未定位至应用、合成器或虚拟设备。现有检查等待真实数字、正常退出和窗口消失。AutoOS 联合 AutoUI 跟踪，在同版来宾重复冷启无需鼠标唤醒且首次关窗稳定生效，并保留输入、首帧和回收时序后关闭此项。
- **最小 init 的孤儿进程回收** 不使用 supervise.c 时，a6 的自动宿主 281 关窗后未显示在 ps，/proc/281/status 也已消失，kill -0 仍持续成功超过 5 秒。缺少 wait 状态，不能据此认定回收成功或定性为内核错误。复现时可在同一来宾会话内跳过实验的 supervise.c，直接运行 ui-desktop 启动 RQ 再关窗。首期用 PR_SET_CHILD_SUBREAPER 托管并核实 waitpid，保留启动器自动拉起行为。后续在产品会话管理器验证同等回收保证，或由上游解释并修复最小 init 下的差异，重复关窗确认宿主 wait 状态、PID 消失且能重新接管后关闭。

<a id="auto-tools-manifest-coverage"></a>

## AutoTools 独立检出与清单覆盖（open）

2026-12-26，PLAN-125 合入体检发现，远端 `bfedf5c` 在 `apps.manifest` 新增 active 的 `../auto-tools`，而[产品路线](../roadmaps/auto-tools.md)记录源仓待发布。在没有该独立检出的机器运行 `pwsh -NoProfile -File scripts/check-app-submodules.ps1`，30 项中缺 `auto-tools/pac.at`，退出 1。该项尚无 gitlink，初始化现有子模块无法补齐。AutoTools 维护者发布原仓后，在兄弟目录检出真实仓库，核对 `pac.at` 及两端口后重跑体检，入口齐全且退出 0 时关闭。见[PLAN-125 集成记录](../reports/plan-125.md#集成基线与合入检查)。

<a id="ace-desktop-interactions"></a>

## ACE 桌面交互回归与组合验证缺口（open）

- **退出跟踪** 同版 Linux C、D 会话出现两次退出码 143，来源未定。复验时按 PLAN-117 报告的 C/D 入口重复启停、观察宿主及驱动进程树，查清信号来源后复核退出和回收。E 重放与 F 正常退出记录不替代原因核实。[PLAN-117 返修](../reports/plan-117-repair-01.md)另录观察端 exit 1 与外层 143 不同的对照，以及显示服务会话 143 后 R4 断显。AutoOS 验收环境负责人在 T-05 复放 C/D、隔离和同会话启停，核对显示、驱动、宿主三层的信号发送者、调度端终止记录及 wait。未取得历史发送者，继续 open。
- **Linux 输出重开** 首次复审 B 在 1.25 倍因 InvalidSurface 后取未配置纹理而 panic 101。返修后以两档重开，A3/R3 在 1 倍仍可遇同类首错，重建一次失败后明确退出 1。AutoUI Linux iced_wgpu 负责查明首错，AutoOS 配合保留显示和驱动环境。按返修报告同序做超限、恢复、正常重开，须能解释或修复限内首错、两档稳定出首帧、故障可诊断且无未配置取帧或进程残留后再关，T-05、T-06 复核。
- **PLAN-117 Linux 增量** [实测与重放](../reports/plan-117.md)覆盖编译 Shell、两窗跨区、输入归属和面板关闭。四张卡仍是状态入口，空曲库后通知列表仍空，平铺选择与真实矩形分列。原 Windows 记录和联合验收关闭条件保留。
- **PLAN-117 二轮返修** [二审反例和实机复验](../reports/plan-117-repair-02.md)补充配置保真、回焦时真实按压、切换器与壁纸选择面互斥、栏边缘和退出取证。历史 143 仍需同次信号发送方与父进程等待记录。输出首错需捕获同次 Vulkan 原始错误并复验修复。保留上列关闭条件。
- **PLAN-117 三审与 Linux r2 合入** [第三次正式复审](../reviews/plan-117-review-03.md)与[交付报告](../reports/plan-117-delivery.md)确认 Linux 共享窗 R2-01～05 及 AC-01～04 全部通过并随 AutoUI `5757db65`、AutoOS `main` 归档。143 信号对照将历史 `runC`/`runD` 无 bash `Terminated` 形态收敛至整进程组 `SIGTERM`（历史 `si_pid` 仍缺）；`diag-wgpu`/`diag-wgpu2` 现场复现 `libGLX_nvidia.so.0 vkCreateDevice` 偶发失败（解释静默软件回退）及限内 `InvalidSurface`（实证 F-08 零 panic 101、明确退出 1），随后 22/22 连续 WGPU 启动正常。143、GB10+Xvfb 偶发 Vulkan 首错及暂缓的 Windows x64 125%/175% 全部维持 `open`，不销账。

- **归属** AutoOS 组合验收，关联 [PLAN-075](archive/075-ace-age-single-window-desktop-composition.md) 的 Windows 单窗合成与 [UI DEBT-024、025](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/plans/debts.md)。
- **立项分工** [PLAN-117](archive/117-desktop-ux-01-window-regression.md) 复现并恢复两窗两区（Linux r2 已归档），[PLAN-118](archive/118-desktop-ux-02-grid-migration.md)～[PLAN-123](123-desktop-ux-07-auto-customization.md)（均已修订至 r2）统一先在 Spark Linux ARM64 共享窗（及对应 Aunix 路径）依次验收四活 mini、MRU/切区、通知收清、托盘与变体；**PLAN-117～123 全部 Windows x64 共享窗验收统一集中到 [PLAN-124](124-desktop-ux-08-joint-acceptance.md)（V-00）收口**，核同版录像和事件日志后再判定是否关闭。调整平台顺序不改变 `open` 状态。
- **历史证据** [UI-278 T-11](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/docs/plans/archive/278-m35-windows-ui-desktop-acceptance.md) 在 Windows 验证了四张状态卡和点卡开窗，记录了通知列表为空、面板自关后铃铛仍高亮。
- **现状** 设计快照引用 `6cc5cf6e6`，立项时未能在 AutoUI 远端解析该短号。另核 [AutoUI 1940ef376b 宿主源码](https://github.com/auto-stack/auto-ui/blob/1940ef376b292372411b740cf748c8a5ebf4ce7a/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs)，仍绘制状态卡，只投影工作区 1，最近窗口和通知列表均为空。本轮未实机复测。
- **复现步骤** 子模块体检通过后在隔离账户运行 `pwsh -File scripts/desktop.ps1 -Track iced`，检查时钟卡是否走时，开便笺和计算器尝试新建工作区并切窗，用空曲库触发音乐应用的 `notify`，核对通知及 Esc、关闭按钮后的铃铛高亮。
- **关闭条件** 同一固定组合留存真窗录像和事件日志，证明四个 mini 随状态更新、跨区切换与最近窗口焦点正确、通知可收可清且所有关闭路径均复位高亮。

<a id="ux-composition-inputs"></a>

## UX-COMPOSITION-INPUTS · Explorer 组合版本与登记不一致（open）

- **PLAN-117 专树与合入复核** [执行记录](../reports/plan-117.md)核实 Explorer 与 Calculator 的已交付 gitlink，按原提交校正两项登记。[交付报告](../reports/plan-117-delivery.md)在变基至 `origin/main@ecffc20` 后重跑组合体检：配合只读兄弟检出 `auto-tools@339b0b45`，`check-app-submodules.sh` 31/31（`0.352 s`）、`verify-app-links.py --metadata-only`（`0.056 s`）与全验 26/26（`0.177 s`）均通过；按关闭条件与独立 `auto-tools` 覆盖约束暂保持 `open`。

- **归属与影响** AutoOS 组合维护者，关联 [PLAN-117](archive/117-desktop-ux-01-window-regression.md) T-01、[PLAN-118](archive/118-desktop-ux-02-grid-migration.md) 资料橱窗和 [PLAN-124](124-desktop-ux-08-joint-acceptance.md)。候选身份尚不能签收。历史 [OS102-APP-LINKS](#os102-app-links) 的关闭结论保留。
- **复现** 在 `4862b01` 运行 `python3 -B scripts/verify-app-links.py --metadata-only` 退出 1，报 `Incorrect gitlink apps/auto-explorer`。对比 `git ls-tree -r 4862b01` 和该提交的 `apps.pins.json`，25 项中仅 Explorer 不同，gitlink 为 `62ed98b4bc3c1dc77f07e3e035a67127299104ac`，登记为 `0afd1d5b93d35a4d8c59ec5e8194425cd3862d15`。该差异独立于是否已初始化。
- **[PLAN-114](archive/114-acs-release-catalog.md) 复核** 在 `47448fe` 上按同一命令重放，首个失败为 `apps/auto-calc`。逐项比对 25 个 gitlink，除上述 Explorer 之外，Calc 实际为 `98f1233`，登记为 `6858886`。沿用本项关闭条件，正式快照待同版组合核定。
- **环境** 立项主检出另有 25 个子模块未初始化，`bash scripts/check-app-submodules.sh` 退出 1。环境仅有 python3，脚本报告的 0 个 repo 不可信，按 manifest 实数为 29 个 active repo。嵌套和兄弟入口另核，见 OS101-SOURCES。未启动桌面或改 pin。
- **关闭条件** 先按交付依据核定目标版本，同步登记与实际 gitlink，在最新同版组合重跑元数据和完整来源校验并保留错 pin 反控。把实际子模块体检结果与 OS101-SOURCES 的计数限制分列，不能用本次原型测试代替。

<a id="acs-text-selection"></a>

## ACS-TEXT-SELECTION · 原生选区命中、刷新与跨端复制范围（open）

- **归属** [AutoUI PLAN-293](../../../auto-ui/docs/plans/archive/293-default-display-text-selection.md)（已归档 9/9，`f23e505f`，[规范](../../../auto-ui/docs/specs/ui/text-selection.md)）已完成框架侧选区、坐标/滚动、修订失效与块内全选修复；AutoOS 组合装配与 Windows/Aunix 实机粘贴待复核。跨块选择由 ACS-20B 接续，分项关闭。关联 [AutoLang 481](../../../auto-lang/docs/plans/archive/481-autoui-text-selection-copy.md)、[ACS-20](../roadmaps/autoos-capability-system.md#acs-20) 与[定向复现](../reports/autolens-selection-audit.md)。
- **复现** AutoUI `6cc5cf6e6` 的 Iced 模拟器中，160×24 的 SelectableText 位于 (100,80)，从 (110,90) 拖至 (168,90)，按下和复制均被忽略，原点对照可选。选中 `hello` 后保留控件缓存原位换成 `a` 或 `中文`，再次 Ctrl+C 在 `selection.rs:62` 触发 panic，换成 `other` 则错拷新内容。部分组件路径不传递显式可选设置。Vue 011 样本在禁选父级下无法选中普通文字，Ctrl+A 越过当前文字块。
- **关闭条件** 先把偏移、换文和等长复用放入原生回归。单独验证缺省与显式设置、Ctrl+A 范围、跨节点、窗口切换、受保护文字及编辑器优先权。在 Vue、原生独立窗和共享桌面核对真实跨应用粘贴内容、次数与取消行为。分平台记录未覆盖项。

<a id="acs-lens-notes"></a>

## ACS-LENS-NOTES · 浏览器区域采集与 Notes 的联验缺口（open）

- **归属** AutoScape 与 AutoNotes 核对实现，AutoOS 负责组合验收。关联 [AutoScape 044](../../../auto-scape/docs/plans/archive/044-autolens-and-hybrid-vector-memory.md)、[048](../../../auto-scape/docs/plans/archive/048-live-web-page-loops.md) 和 [ACS-21](../roadmaps/autoos-capability-system.md#acs-21)。
- **复现** 对照[源码与替身](../reports/autolens-selection-audit.md#notes)。AutoScape `8020c14` 的区域 SVG 路径先写文件再处理记忆，选文隐私测试未覆盖该路径。测试替身返回顶层数字 ID，Notes `4e3d47e` 用嵌套回执，正文与附件分步提交。此为静态核对，当前组合的浏览器 `c53af8d` 尚无该模块。
- **关闭条件** 在隔离数据根分别验证隐私选区和区域采集的文件、索引、网络请求。普通会话对真实 Notes 核对正文和附件回执、空批注、格式、拒绝、超时与同 ID 重试，重开后只存在一份有效记录。未验证路径不登记为已接入。
- **阶段进展（PLAN-139 / PLAN-140 / PLAN-141 / PLAN-150 · Spark Linux ARM64 宿主合同与 `auto-scape` pin 升级已验真，保持 open 待双实仓 GUI 联验闭环）** AutoOS 宿主侧已通过 [PLAN-139](archive/139-acs-lens-cap-extraction.md)（`acs.lens/1` 写前隐私门禁 + `derived_svg_card` 显式归类）、[PLAN-140](archive/140-acs-lens-text-handoff.md)（`acs.lens-handoff/1` 无附件纯文字 Notes 收存合同）与 [PLAN-141](archive/141-acs-lens-image-and-ocr.md)（`acs.lens-image/1` 复用 ACS-13 真实像素截图 + Notes `4e3d47e` 嵌套回执与先暂存后提交、空批注、超时回滚、同 `request_id` 幂等及重开磁盘 SHA-256 核验）完成 Spark 宿主侧契约验收；[PLAN-150](archive/150-acs-v06-rc2-four-end-sync.md) 已将 AutoOS 组合 `apps/auto-scape` pin 升级至 `a81ee7d1cb`（补齐区域采集写前隐私门禁、显式 URL scheme 白名单 + 双重百分号解码 + 敏感路径/参数拦截 + 错误脱敏、`derived_svg_card` 显式归类、`create_new(true)` `0o600` 原子落盘及 `web_clipper.rs` 兼容 Notes `note.note_id`/`note.id` 嵌套回执；Spark Linux ARM64 `autoscape_acs_debts` 4/4、`plan044` 2/2、`plan072` 4/4 全过，并由 `verify_acs_v06_rc2_parity.py` V-04 回归验真）。本项继续保持 `open`，待在真实桌面会话中完成 `auto-scape` + `auto-notes` 双实仓 GUI 端到端联验后关闭。

<a id="acs-downloads-contract"></a>

## ACS-DOWNLOADS-CONTRACT · 浏览器默认下载路径与托管规格不一致（closed · PLAN-130）

- **归属** AutoOS 托管合同，关联 [OS-082](archive/082-auto-get-explorer-desktop-integration.md)、[OS-083](archived/083-autoscape-autosget-handoff-consumer.md)、[AutoScape-017](../../../auto-scape/docs/plans/archived/017-download-product-integration.md)、[ACS-01](../roadmaps/autoos-capability-system.md#acs-01) 与 [PLAN-130](archive/130-acs-downloads-reconciliation.md)。
- **复现** 在 AutoOS `84d43ee` 对照[下载托管规格](../specs/communication/downloads-featurepack-hosting.md)的 AutoScape 权限行与[签发脚本](../../scripts/fp_provision_downloads_policy.ps1)的 `$ownerOps` 和浏览器条目。规格仍写仅交接，脚本自 `8cef867` 已签发提交与本主体任务管理权限。组合 pin `auto-scape c53af8d` 的[现行规格](../../../auto-scape/docs/specs/browser-downloads.md)也已改为直接提交。
- **关闭证据（PLAN-130 · 2026-12-26）** 以组合固定提交 `auto-get 0b49579`、`auto-scape c53af8d`、`auto-explorer 62ed98b` 在 Spark Linux ARM64 编译真实 `downloads-service` 并运行 `scripts/tests/verify_acs_downloads.py --case all`（V-01..V-06 全过，单例 `0.50s–1.03s`）：
  1. 浏览器直提 `/api/submit`、下载中心同 `task_id` 接续（`pause`/`resume`/`receipt`）、Explorer 跨主体 4 项操作全返 `403 permission_denied` 与目录范围拒绝全部实证；
  2. 旧 handoff-only 策略下直提返回 `403 permission_denied`（0 任务），旧 `/api/handoff/*` 兼容路由仍在；运行跨平台 `scripts/fp_provision_downloads_policy.py`（与 `.ps1` 同构）原地升级后 3 组 64-hex 凭据零变化，同一旧凭据热读即直提成功；
  3. 故障注入 TCP 代理丢弃 `/api/submit` 回复后同 `request_id` 重试收敛到同一 `task_id`（任务数 1、落盘数 1），异参返回 `409 conflict`；浏览器中途退出服务仍完成 1 份落盘；`DOWNLOADS_HOSTED=1` 严检全部通过；
  4. 已更新[下载托管规格](../specs/communication/downloads-featurepack-hosting.md)区分默认直提与旧兼容协议及升级路径；实测发现的超时回退竞态按关闭条件单列为下方 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`。

<a id="acs-downloads-unknown-fallback-dup"></a>

## ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP · 提交结果未知超时回退时服务先落盘可致浏览器改名双份文件（open）

- **归属** `auto-scape` 产品下载客户端（`auto-scape@c53af8d:src/downloads.rs:1682-1696`），由 AutoOS [PLAN-130](archive/130-acs-downloads-reconciliation.md)（ACS-01 · V-04）结合真实服务实测与源码核查发现。
- **复现与平台边界** 在 Spark Linux ARM64 上运行 `verify_acs_downloads.py --case unknown_race` 对真实 `downloads-service`（`auto-get 0b49579`）核查两种 `submit_unknown` 竞态：
  - 竞态 A（浏览器回退先写 `target`）：**Spark 真实服务实测**确认服务遵守 no-clobber 以 `destination_exists` 失败，磁盘仅 1 份文件无静默覆盖；
  - 竞态 B（服务先完成 `target` 后浏览器超时放行）：**Spark 真实服务实测**确认 `downloads-service` 已落盘 `race-b.bin`；**静态核查 `auto-scape@c53af8d:src/downloads.rs:1682-1696`** 确认 `resolve_deadline` 到期后无条件调用 `release(state, candidate, "service_unavailable")` 而不先检查目标文件是否存在，脚本在 Linux 以模拟改名写入展示该风险（真实 Windows WebView2 `deferral.Complete()` 自动改名 `race-b (1).bin` 实机复现归 Windows 目标主机签收边界）。
- **关闭条件** `auto-scape` 在 `submit_unknown` 超过 `RESOLVE_LIMIT_MS` 放行浏览器回退前，先核对目标文件是否已由服务落盘（或最终探测服务 `/api/list` / 目标文件存在性）；若已落盘则取消浏览器传输而非放行自动改名，补 Windows 真实 `autoscape_downloads_view` 回归用例并更新组合 pin。
- **阶段进展（PLAN-150 · AutoOS 组合 pin 已升级至 `auto-scape@a81ee7d1cb` 且 Spark Linux ARM64 单测通过，保持 open 待 Windows WebView2 编译/实机签收）** [PLAN-150](archive/150-acs-v06-rc2-four-end-sync.md) 已将 AutoOS 组合 `apps/auto-scape` pin 从 `c53af8d` 升级至 `a81ee7d1cb`（`src/downloads.rs` 实现非阻塞 `Phase::ProbingTimeout` 后台探测、本地目标文件非零且 mtime 新鲜度校验 `local_target_freshly_landed`、全活动态及新鲜已完成任务 `updated_at` 门禁、`CancelBrowserTaskConfirmed(Task)` 对账与 `Err(Unknown)` 快速重试仍遵守 `resolve_deadline` 回落探测；Spark Linux ARM64 `tests/autoscape_acs_debts.rs` 4/4 通过）。因 `#[cfg(windows)]` `advance()` 分支在 Linux ARM64 仅静态核查，本项继续保持 `open`，待 Windows 实机 `rustc` 编译与真实 WebView2 `autoscape_downloads_view` 回归后关闭。

## OS-062 r3 范围更新（2026-12-13）

以下十四条保留原始失败和关闭条件。Windows 采用 AutoUI 181–185、AutoLang 1325 / 1332、AutoOS 096、AutoLang 1324 及本计划 §6 的实际复验，覆盖生成、编译、文件收发、合并后端、Vue 以及写失败恢复。原 Linux 专项与其他平台尚未证明的差异由 M3 按新计划判定。详见 [范围与证据](archive/062-linux-native-rqhost-admission.md)。

## OS062-NOTES-NATIVE-LIST · Linux Notes 有存档时列表为空（M3 重新核定）

- **归属** OS-062 Notes 原生界面，优先核对列表读回、`NavTree` 渲染和布局。 [PLAN-062 T-07](archive/062-linux-native-rqhost-admission.md)
- **复现** NixOS COSMIC 的 Notes 独立窗内中文输入并保存。用户截图显示顶栏与 Notes widget，便笺列表区域为空。对隔离测试库只读核验有 5 条 active 记录，其中 1 条正文非空。
- **关闭条件** 同一有存档的数据目录在独立窗和 RQHost 均能显示并选择已保存记录，重开后能从列表打开并继续保存。保存失败与恢复的专项验收保持待测。

## OS062-NOTES-WAIT · Notes 旧等待语法阻断 Rust 生成（Windows 已复核，Linux 转 M3）

- **归属** auto-notes 产品源码，AutoOS 消费迁移后固定提交。 [PLAN-062 T-04](062-linux-native-rqhost-admission.md#8-执行步骤)
- **复现** Notes `99840140` 配 auto-lang `1179d4aac2` 在 Linux 运行 `auto build -r rust`，UI 模块校验报告 20 条旧 `.await` 诊断。`notes_store.at` 有 139 处该文本命中。语言 PLAN-1299 已统一 Future 等待语法为 `.wait`。
- **进展与关闭条件** Notes 本地候选 `6479472` 已迁移 139 个实际等待点，`565cb09` 的 Windows/Linux 干净生成均越过原诊断并进入 Rust 编译。原生发射和 Windows 产品回归仍需闭合，之后按原合同完成双模式与安装态。

## OS062-JSON-AS-BOOL · Rust API 装配拒绝 JSON 布尔转换（Windows 已复核，Linux 转 M3）

- **归属** auto-lang 标准库声明、A2R 宿主与装配。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** 固定 SDK `1179d4aac2` 下，用 `auto build -r rust` 生成含 `use auto.json` 及 `return json.as_bool(json.parse(text))` 的普通 Rust 后端 API 端点。在无 Notes 依赖的 Linux 最小项目和真实 Notes 的 Windows/Linux 后端均得到 `STDASSEMBLY.SIGNATURE_DRIFT`。`stdlib/auto/json.at` 声明 `int`，`stdlib/auto/json.rs.at` 映射到 `0/1`，`auto-host-runtime` 的 A2R facade 实际返回 `bool`。
- **关闭条件** 以有明确兼容约定的固定 SDK 通过最小端点正例及受影响的标准库消费者，再以同一 Notes 提交重跑 Windows/Linux Rust 生成与编译。保留严格装配校验和 Notes 原产品行为。
- **候选证据** AutoLang PLAN-1325 的 `6615fcfe` 在两端最小 API 各 12/12，Notes 真后端预检从调用点取得 6 份 `JsonValue.as_bool` 签名证明。OS-062 固定 SDK `9e45b3ee` 包含 `38ad29b55e` 回移适配，Notes `565cb09` 的 72 个后端源单元均通过严格装配，包含 30 份签名证明。双端完整生成均越过原装配错误，Rust 编译仍待原生发射修复。 [AutoLang PLAN-1325](../../../auto-lang/docs/plans/1325-json-as-bool-assembly-abi.md)

## OS062-NOTES-ACE-BACKEND · PLAN-1320 后的 Notes 后端发射阻断（Windows 已复核，Linux 转 M3）

- **归属** AutoLang 的 Web/A2R 发射校验、Notes 后端源兼容。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** Notes `6479472` 用 AutoLang `6615fcfe` 的实际共享生成/装配函数预检。Windows/Linux 各 72 项中 64 通过，其余为 5 个 `fp_todo_*` 端点调用 `http.post_bearer` 的 async 签名不符，`assets.at`、`db.at` 的 `str` 与 `repository.at` 的 `tag` 不被当前 profile 接受。
- **关闭条件** 绑定可发布的同源工具链，验证上述原 API 行为和端点/模块发射，之后完成完整 Notes Rust 生成、编译和产品运行门。

## OS062-NOTES-WINDOWS-GATES · Notes 当前 Windows 产品回归入口受阻（Windows 已复核，Linux 转 M3）

- **归属** Notes、AutoUI、AutoMan 的当前产品运行合同。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** Notes `6479472` 的 Windows `auto build -r vue --gen-only` 到达 `App.vue has no complete factory`。现有 `tests/ace_acceptance.py` 在迁移前后都因 `FpEditDraft(v)` 缺少可推断的 payload 类型失败 2/3。当前 Windows CLI 退役 `-r vm`，公开 `-r av` 拒绝应用清单现有 `api: "rust"`。
- **关闭条件** 明确当前工具链上受支持的同源性回归入口和依赖组合，恢复受影响的 Windows Vue、原生与 Rust 产品门，验证编辑、保存、失败保稿和重开。任何原有验收义务的替换须有对应的新入口和行为证据。
- **复测** 用 SDK `9e45b3ee`、Notes `565cb09` 重建 Windows `ace-vue` 工具后，两条失败仍可重放。临时按原 API 的入参类型显式注解 18 个 store handler，确认 ACE 随后在 `/api/assets/v1/upload` 拒绝 `Upload`。该诊断副本仅证明类型缺口之后还有完整产品能力门。

## OS062-NOTES-NATIVE-RUST-EMIT · Notes 原生 Rust 发射阻断（Windows 已复核，Linux 转 M3）

- **归属** AutoUI Native Rust UI 生成器，AutoOS T-04 消费固定工具和真实 Notes 源。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** Notes `565cb09` 与固定 SDK `9e45b3ee` 从干净源码执行 `auto build -r rust`，Windows/Linux 均生成前后端并报同样的 Rust 错误。`crates/auto-ui-compiler/src/ui_gen/rust.rs` 的 `ast_expr_to_rust` 将 Notes API 的 `.wait` 表达式发射为 `/* expr */`。`child_callback_bindings` 按组件类型将 `src/front/app.at` 的 `FpNoteEditor` 编辑、新建实例绑定合并，产生三条 `native callback binding must name a declared parent message`。开发态直依赖 `auto-host-runtime` 已另修于 `9c46f020`，Linux manifest 诊断证明补依赖后两类错误仍在。
- **关闭条件** 原生 UI 发射正确表达 Future 等待的结果、顺序及错误传播。编辑、新建的独立实例各调用原来声明的 App 回调。先用对应的最小源复现验证实际生成 Rust 能编译运行，再从同一 Notes 提交做双端干净全构建，复核初始化、编辑、新建、保存、失败保稿和重开。
- **修复交付** [AutoUI PLAN-179](../../../auto-ui/docs/plans/archived/179-native-rust-waits-and-child-callbacks.md) 独立终审通过并在 AutoUI `2d806438` 合入。OS-062 固定 UI 已回移终审修复 `976c4efd`。
- **消费复测** AutoUI `2bd97d6d`、AutoLang `9e45b3ee`、Notes `565cb09` 和 AutoTodo `6539eb15` 在双端生成逐字一致的 Notes Rust 主源。各 139 个等待均绑定到实际调用，双实例分别绑定编辑与新建，原两类发射错误消失。完整 UI、合并后端类型及运行证据见下条。

## OS062-NOTES-NATIVE-RUST-PRODUCT · Notes 的 Rust 产品编译阻断（Windows 已复核，Linux 转 M3）

- **归属** AutoUI Native Rust 类型和值发射、AutoLang 合并后端发射，以及 Notes 的完整产品回归。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** 采用上一条固定组合，一并带上 `workitemsfp` 后执行原生生成和 `cargo check --offline`。Windows/Linux 各报 132 条诊断。代表性独立错误为前端保留了裸 `json.encode`，声明为 `str` 的编辑器正文 prop 在发射时被升级为 JSON 值，合并后端在同步端点里发射了九处 HTTP `.await`，资源端点缺少 `UploadRequest` 和 `FileResponse` 类型。还见记录成员和 `String` 借用不匹配。编辑器正文类型错位在回移前生成物已可复现。
- **关闭条件** 修复各真实发射面并验证 JSON 值、业务拒绝、编辑器输入、HTTP 调用和资源行为，完整编译同一 Notes 固定源。再完成 Windows 同源产品回归、Linux 双模式实窗与持久化，以及固定源 Nix 安装态。
- **根因分工** 80 条前端诊断归 [AutoUI PLAN-181](../../../auto-ui/docs/plans/181-notes-native-frontend-codegen.md)。49 条合并后端诊断归 [AutoLang PLAN-1329](../../../auto-lang/docs/plans/1329-notes-merged-backend-assembly.md)。3 条资源包装诊断由两仓按类型生产和消费分工。因此共 132 条，按错误码、正文、行和列比对，两平台完全一致。
- **入口复跑** Windows 严格 Vue 和 Rust 生成在 `asset_upload` 的 AutoWeb 混合状态检查拒绝。同源 Linux 原生前端虽写出诊断工程，合并层改坏 `~UploadReceipt` 仍会丢掉实际后端吸收。Windows ACE 发现阶段遗漏 `FpEditDraft` 的推断依据。各候选、证据和关闭门见 [OS-062 同源重放](062-linux-native-rqhost-admission.md#2026-12-11-同源候选产品重放)。
- **原生编译复测** 固定 Notes `565cb09`、AutoTodo `6539eb15`、AutoUI `388c70e3`、AutoLang `cf671e6033`、AutoWeb `25128c4` 和 AutoMan `81f4537` 的 Windows/Linux 原生干净编译均成功。产品行为、目标平台运行与干净安装仍按关闭条件验收。Windows 的 Vue 分离后端由 AutoWeb `ca116d5` 校正所有权，合并 ACE 仍在上传契约停住。

## OS062-NOTES-ACE-MERGED-UPLOAD · Windows ACE 同源回归被 Upload 拒绝（Windows 已复核，Linux 转 M3）

- **归属** AutoUI 进程内 ACE/AV 后端及其资源接口。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **修复计划** 用户已授权 [AutoUI PLAN-182](../../../auto-ui/docs/plans/182-ace-av-merged-upload.md) 原拓扑补齐上传。
- **复现** 固定迁移后 Notes `565cb09`，在带 ACE 的 Windows 同源工具链跑 `tests/ace_acceptance.py`。用例 1 过、2 败，拓扑报告 `merged (in-process backend, zero TCP)`，`native_proxy/av_backend.rs` 明确拒绝 `/api/assets/v1/upload` 的 Upload。
- **关闭条件** 在原进程内零 TCP 合同下实现和验证支持的资源传输，保留严格装配、附件与 Notes 数据语义，再复跑同源产品门。
- **当前证据** PLAN-182 的 Windows AV 最小复现已通过实际落盘、冲突、拒绝和清理，Notes 同源入口已越过上传。Linux 最小复现待跑。

## OS062-NOTES-ACE-MERGED-FILE · Windows ACE 合并后端拒绝附件读取（Windows 已复核，Linux 转 M3）

- **归属** AutoUI 原生 ACE/AV 资源传输。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** 固定 Notes `565cb09` 重放 Windows `ace_acceptance.py`。搭载已验证的 PLAN-182 上传候选后，合并后端明确拒绝 `/api/assets/v1/:aid/raw` 的 `FileResponse`。结果仍为 1 过、2 败。
- **关闭条件** 在保持进程内、零 TCP 和严格装配的条件下，真实复用文件读取合同及原有权限，验证 GET、HEAD、Range 和文件流，再复跑 Notes 的原始 ACE 门。
- **候选证据** [AutoUI PLAN-183](../../../auto-ui/docs/plans/183-ace-av-merged-file-response.md) Windows 文件与上传最小复现 3/3。仍需 Linux 和 Windows Notes 产品门复验。

## OS062-NOTES-ACE-MERGED-STDLIB · 真实合并应用的受检标准库绑定（Windows 已复核，Linux 转 M3）

- **归属** AutoUI ACE/AV 后端入口及 AutoLang 受检标准库。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)
- **复现** Notes 固定 565cb09。进程内资源适配、上下文 tag、List 与多行字面量的最小复现均已通过；Windows 原始 ACE 同源用例 1 过、2 败，失败均在 Bind 报告 unknown module auto。Linux 实际 Notes 合并后端诊断复现同一根因。仓中声明依赖 JSON、SQLite、环境变量、时间及 HTTP。已授权由 [AutoUI PLAN-185](../../../auto-ui/docs/plans/185-checked-merged-rust-backend.md) 独立修复。Notes 的 `api: "rust"` 声明提供了复用原 AutoWeb 受检装配和路由的入口。
- **关闭条件** 复用受检标准库与既有宿主能力，验证当前公开 ABI、严格装配及进程内资源拓扑，Windows 原版 ACE 同源用例通过。

## OS062-NOTES-VUE-CHILD-STORE · Windows ACE Vue 嵌套侧栏看不到 App 数据（Windows 已复核，Linux 转 M3）

- **归属** AutoUI 受检 Vue 渲染与 Store 传播。 [PLAN-181](../../../auto-ui/docs/plans/181-notes-native-frontend-codegen.md)
- **复现** 生产前端及生成的 Rust 后端均通过编译。启动 Windows 浏览器实跑 `tests/smoke.spec.ts`，5 过、8 败。HTTP 返回 6 条种子笔记，App 的模型为 6/1/5，NavTree 同名 Store 仍为 0/0/0。侧栏因此为空，依赖列表行的编辑及删除测试失败。
- **关闭条件** 最小受检包复现父子组件共享 Store 的初载、读取和双向事件。保持实例自己的局部状态和 Store 事务约定，重放 Notes 的列表、筛选、编辑、提交、删除与重开。
- **正式回放** AutoUI `07f7ee46` 重新生成 Notes 的同源 Vue 生产包，13 个冒烟和 2 个强杀重开阶段均通过，同一笔记 revision 2→3。独立复审和固定版本交付按 PLAN-181 跟踪。

## OS062-NOTES-STORE-TEXT · 标签拒绝回归中的 Store 文本所有权（Windows 已复核，Linux 转 M3）

- **归属** AutoLang AGE Store 参数及 A2X JS 发射。 [PLAN-1329](../../../auto-lang/docs/plans/1329-notes-merged-backend-assembly.md)
- **复现** 用 Windows 同源 Vue 生成、Rust 分离后端和 Notes 的 R9-2，用正确的负向响应触发 TagAdded。实际浏览器上报字符串重复释放；编译候选 fd60c5c104 仍复现。生成器的调用和清理都持有同一文本句柄，保留异常路径也会触发清理。
- **关闭条件** 同一编译和产品路径验证 Store 文本的调用、悬挂、正常完成和异常清理，保留 R9-2 对正文 revision 与错误行为的门。复验原 Windows 烟测和重开保稿两阶段。

## OS062-LINUX-BUILD-STORAGE · E: 空间耗尽使 WSL 构建中断（M3 重新核定）

- **复现** WSL 的 Nix Notes 开发包已进入 derivation，底层出现 I/O 错误并将文件系统改为只读。宿主 E: 仅余约 8 MiB，WSL 虚拟磁盘和既有 COSMIC 客体盘都在该卷。现有客体的根文件系统和 COSMIC 会话仍可只读核验。
- **恢复进展** 用户授权移动闲置历史镜像，哈希核对后迁移 ISO `cd7bc1df` 及清单，共回收约 3.5 GiB。当前客体镜像保持原位。暂存 Nix 输入已迁入既有 COSMIC 客体且校验通过，Linux 构建改在客体执行。WSL 仍报 I/O 错误。
- **替代构建环境** 在 C: 建立校验后的独立 Ubuntu 22.04.5 WSL2，锚定 Rust 1.98.0。旧 WSL 无法启动用户进程，COSMIC 客体仍在 E:。
- **关闭条件** 恢复可用宿主空间，在健康的 Linux 构建环境从已校验的固定输入生成 NixOS 可用闭包，再按 OS-062 运行两格。发行固定源与干净安装仍须完成各自的验收。 [PLAN-062](archive/062-linux-native-rqhost-admission.md)

## OS062-LINUX-ACE-VUE · auto-ui-tool 默认 feature 的 Linux 编译缺口（M3 重新核定）

- **归属** AutoUI 工具与 Node 桌面装配。 [PLAN-062 T-04](062-linux-native-rqhost-admission.md#8-执行步骤)
- **复现** OS-062 的 Linux 工具构建默认启用 `ace-vue`，`ace_node_desktop` 对 Windows-only AC/A2R guest 的引用未通过编译。以 `--no-default-features` 构建的工具已生成 Counter 的 Rust 工程，并运行到 Notes 源校验。
- **关闭条件** 在 AutoUI 声明的 Linux 支持组合验证默认 feature 构建和所支持的入口，按平台检查 guest 选择并复核 Windows 原路径。若缺口实际阻断 OS-062 原合同中的必需入口，由 AutoUI 据最小复现收敛该入口所需适配。

## OS097-AUNIX-INSTALL-RECHECK · Aunix 修正候选的安装复验（待发行验收）

- **归属** auto-os-distro 发行验收。 [PLAN-097](archive/097-aunix-branding-corrections.md)
- **现有证据** 候选 `d88bb21` 在 QEMU/KVM UEFI 中自动打开 Install Aunix，关闭后可从 Launcher 重开。已验证目标装配和安装器脚本。旧 Xvfb 补充诊断遇到 GLX 缺失及软件渲染启动超时。
- **关闭条件** 用绑定源码及 SHA-256 的发行候选，按发行仓 `docs/verification/M1-CHECKLIST.md` 在 VMware UEFI 上从空盘完成安装，断开 ISO 从目标盘启动，验证登录及 Live 启动项隔离。

## OS093-CALAMARES-ABOUT-CONTRAST · Aunix 安装器 About 标签对比度低（open）

- **归属** auto-os-distro 安装器品牌。 [PLAN-093](archive/093-aunix-branding.md)
- **复现** 在 VMware 以候选 ISO 进入 Live，打开 Install Aunix 并等待欢迎页渲染。1280×800 截图左下角的 About 标签在墨绿侧栏上约为 1.30:1，进度和完成页也可见。已检查其他安装导航文字和发布说明入口，安装全流程通过。
- **关闭条件** 在同一入口复验 About 的默认、悬停和键盘焦点可见状态，按普通大小文本核对至少 4.5:1，并实际打开 About 对话框。

## OS-LINUX-COSMIC-LOCK-INPUT · 锁屏及桌面部分按键被拦截（open，关闭Orca后桌面输入已恢复，待锁屏复验）

- **Owner / 验证归属**：auto-os-distro Linux平台，M1的V-05/AC-07锁屏/解锁及实际输入验收。本轮先做现场诊断；没有修改发行版源码、升级组件或重开已归档086，若需源码修复另立Plan。
- **复现**：2026-12-01晚用户截图，visus锁屏密码框光标仍动，部分字符`wznj.;/7890-`可输入、其他字符无效，无法输入完整密码。Windows切ENG、点击密码框、按松左右Ctrl/Alt/Shift/Win后用户反馈仍复现。SSH仍可正常登录，区别于此前整机s2idle失联。
- **现场证据**：22:13～22:18CST SSH确认sshd active、uptime约7h；visus的Wayland会话3仍active，cosmic-session1260/compositor1320/locker1438均存活。1438是用户会话内locker，不是首次登录greeter；实际二进制报告`cosmic-greeter 0.1.0 (git commit epoch-1.2.0)`，Nix包名为1.2.0。用户xkb_config及系统X11布局均us/pc104，无fcitx/ibus进程。一次只读EVIOCGKEY快照中左右Ctrl/Alt/Shift/Super均false；仅输出修饰键布尔值，未读取/记录密码或普通键事件。
- **红字边界**：22:10:22两条locker日志均为`SleepVerbNotSupported: Sleep verb 'suspend' is disabled by config`；最近相关日志未出现实际PM suspend进入。它证明挂起被拒绝，不能据此认定输入缺陷根因，禁挂起和保留锁屏策略继续保持。当前`loginctl LockedHint=no`也不能替代实际锁屏画面判断。
- **排查方向**：需区分宿主/VMware送键、来宾设备事件、compositor路由/状态、locker文本控件。上游[#589](https://github.com/pop-os/cosmic-greeter/issues/589)报告焦点/Enter/Backspace问题，[#2702](https://github.com/pop-os/cosmic-comp/issues/2702)报告输入法grab；本机只有部分字符失效且无输入法进程，均未证明是同一根因，不能直接套用修补或重启compositor。
- **恢复尝试**：22:17:22通过同一visus的SSH执行一次`loginctl unlock-session 3`，exit0；桌面/锁屏进程PID保持，无重启、杀进程或注销。随后/run/user/1000/cosmic-greeter-3.lock已消失，同秒PAM对话channel closed，符合locker收到Unlock后终止当前认证对话；这几条PAM错误不能反推为用户又输错密码。用户随后确认已回桌面但仍丢相同按键，因此不是密码框独有问题。本轮没有编译/产品回归或ISO/系统模块修改。
- **分层采样**：经用户配合，在/dev/input/event0以只读、非独占方式统计公开测试键，A/B/C/W/Z/7的keydown各3次全部到达内核；其他键事件丢弃、不保存，未采集真实密码。用户完成后Ctrl+C结束本诊断进程，finally输出6项计数并关闭fd，KeyboardInterrupt是主动结束观测，非产品故障。没有抓取独占键盘、注入按键或把人工观测伪装为自动回归pass。此样本证明测试键在内核之后被拦截/丢失，不支持将其直接归因于宿主未送键。
- **Orca干预与用户验证**：进一步发现用户会话Orca50.2 PID1506已自启动，org.a11y.Status.ScreenReaderEnabled=true。其[官方结构导航按键](https://help.gnome.org/orca/commands_structural_navigation.html)占用大量字母与1～6，和7890仍可输入的模式高度相符。22:23:10经用户会话D-Bus将ScreenReaderEnabled设false；cosmic-session日志Stopping screen reader，Orca进程退出，1260/1320/1438及用户应用保留，无需kill/restart compositor。用户随后明确反馈“现在全部都能正常输入了”；先前单独SSH解锁不能恢复输入，关闭Orca后则恢复，确认本次桌面丢键与Orca的按键拦截有关。谁在何时开启、其导航拦截为何扩展到密码框的细节仍未定位，不直接归因于某个上游代码缺陷。
- **持久性与范围**：at-spi2-core2.60.7进程实际DCONF_PROFILE=/nix/store/21fxlgwi4hnv4kcy85is3xy7jpv9kbhr-cosmic-session-1.2.0/etc/dconf/profile/cosmic，内容user-db:cosmic、user-db:user；按此profile读取/org/gnome/desktop/a11y/applications/screen-reader-enabled=false，运行D-Bus也false，证实本次关闭已写入visus的COSMIC用户配置。直接SSH的默认dconf profile为空不能代替此查询。实际gsettings-desktop-schemas50.1该键默认false，不能据已有账户运行true断言ISO默认启用；谁在何时开启尚未定位。用户确认恢复后新SSH只读回查（0.4494503s）仍为D-Bus false、实际COSMIC profile false、无Orca进程、sshd active且桌面PID不变；无构建或新增自动测试。AT-SPI总线IsEnabled未关闭，辅助功能软件未卸载，系统挂起禁用及锁屏保留策略不变。关闭状态已持久化，但尚未通过注销/重启验证；后续实际锁屏/密码解锁及重复验证仍pending，不标记本债已关闭。
- **关闭条件**：保留会话前提下定位丢键边界，证明桌面输入与锁屏完整密码输入/解锁均正常；使用公开非秘密测试串采样，不记录真实密码。修复需绑定实际COSMIC/VMware版本并完成重复锁屏/解锁验证，不能以一次SSH解锁、重启后暂时恢复或只保留SSH可达关闭缺陷。

## OS086-VMWARE-S2IDLE-RESUME · 来宾睡眠后无法唤醒（open，已规避）

- **Owner / Plan**：auto-os-distro Linux平台；[PLAN-086](archive/086-installed-login-defaults-iso.md)。2026-12-01现场，Windows上的VMware Workstation26.0.0 build25388281，NixOS26.05/Linux6.18.57、COSMIC Idle1.2.0、UEFI/e1000e/3D虚拟机。
- **已确认现象**：上一启动日志11:07:25依次为logind请求suspend、systemd冻结user.slice、systemd-sleep执行suspend、内核`PM: suspend entry (s2idle)`；此后无正常resume记录。SSH、Tools心跳及控制台输入恢复均失败。用户明确授权后一次hard reset恢复，用户数据/配置校验值保留。
- **触发源与根因边界**：CosmicIdle用户配置目录为空，虚拟机识别为接通电源；对应epoch-1.2.0源码默认接电空闲30min、熄屏15min，并监听Wayland seat idle。桌面空闲触发为高置信解释，SSH执行命令不会自动重置该桌面输入计时；日志没有唯一标识发起者，不能冒充已证明具体调用方。`source ~/.bashrc`仅设置PATH，不包含挂起命令。
- **未定位部分**：日志止于进入s2idle，不能区分睡眠进入阶段卡住与唤醒事件/恢复阶段失败，未证明具体内核、虚拟设备或VMware组件缺陷。已冻结user.slice及进入睡眠是正常流程的一部分，不以此单独证明死锁；没有内核dump/唤醒调用栈。
- **当前规避**：VMware模块四种AllowSleep*=false（实际键为AllowSuspend/AllowHibernation/AllowHybridSleep/AllowSuspendThenHibernate），当前VM及PLAN086最终ISO均包含；CanSuspend/CanHibernate现场返回no。锁屏保留。此举关闭触发路径，**不等于已修复或验收睡眠恢复能力**。
- **关闭条件**：在独立可恢复测试VM中确定触发者及失败阶段，绑定内核/VMware/虚拟硬件版本，完成挂起与唤醒后桌面、输入、网络、SSH、Tools恢复验证并保留诊断证据；不在用户工作VM上重复挂起取证。若产品长期不支持来宾睡眠，则在对应支持规范中明确排除，不能仅凭禁用选项把底层恢复缺陷标为已修复。


## PLAN-060 批回归记录（2026-11-05，batch regress due check）

- **VERIFY-APP-LINKS-STALE（open，owner=本仓 verifier 维护）**：
  `scripts/verify-app-links.py` 以 `docs/reports/v0.6-app-import.json` 的
  **固化 import SHA 表**为 gitlink 断言源——任何后续 pin 前进（053 calc 起、
  056–059 批、060 批三产品）都会在此失败（当前首断点
  `Incorrect gitlink apps/auto-calc`）；脚本自 `57b2910` 未随 pin 前进更新，
  属预存陈旧（060 落地 dd6c1d7 前即失败，与本批无关——本批断言面在
  auto-calc，非 060 三产品）。关闭条件：verifier 数据源改为
  "manifest+SOURCE-IMPORT 溯源 + pin 变更由各批收据登记"或每次 pin 落地
  同步刷新 import 表（owner 裁定其一）。过渡期组合完整性以
  `check-app-submodules.ps1`（exit 0）+ 各批健康门为准。
- **060-.batch 腿实录**：check-app-submodules（main）exit 0（唯一 MISMATCH
  =apps/auto-charts 他会话 WIP）；verify-app-links 失败如上（预存）；
  本批自身门（三产品原门+主题套件 5/5×3+组合腿）全绿见
  archive/060 收据与 docs/specs/apps/product-theme-batch-060.md。

## PLAN-876 桌面入口迁移（2026-10-28，本仓首次按新归属登记）

- **OS876-APP-EXE（closed，2026-10-28 phase）**：`028-launcher` / `036-tetris` /
  `037-klondike` / `038-minesweeper` 在 `pac.at` 声明 `desktop_exe:`，但 clone 不携带
  产物（各仓 README 明写 `auto build -r rust` 生成）。**裁定：四者在 `apps.manifest`
  显式 `"launch": "vm"`**（解释态定版，双击可开）；desktop-health 的
  `declared_exe_missing` 现排除 `launch:"vm"` 条目（单测
  `vm_launch_is_not_reported_as_missing_artifact`）。出产物后删掉该字段即回到原生，
  无需改代码。
  **验收（main `1cf6b9f`）**：boot `registry=30 desktop_visible=29 skip=no_pac_at:0
  declared_exe_missing=- apps_empty=0 orphan_icons=0`；MCP `launch 038-minesweeper`
  → `[session] launch_app(inproc)`，窗口正常（截图 `tmp/autoui-screenshot-1793181690813.png`）；
  `cargo test -p os-desktop` = 7 passed（含 vm 过滤单测）。
- **OS876-SUBMODULE（closed-with-cause + guard，2026-10-28 phase）**：24 个 app
  子模块工作树曾被清空（只剩 `.git` + 索引成批 `D `），致注册表 30→4、`faces=0`。
  已恢复（取证 `auto-lang/tmp/autoos-apps-state-20261028-152823.txt`、备份
  `D:\autostack\tmp\auto-os-apps-stale-20261028-152844`）。**根因（证据重建）**：
  2026-10-22 产品目录改名（`57b2910`，24 个 gitlink 改名）后，`.git/modules/apps/`
  仍留旧名模块（`011-calculator`…）且其 `config.worktree` 指向新路径；改名后的
  重新登记/半程 checkout 让索引保留条目而工作树未落盘——即"索引满、文件空"的
  批量 `D ` 签名（模块 reflog 仅 `clone` + 本次恢复的 `reset`，无正常检出记录）。
  5 个无 `.git` 的残留目录（10-13 时间戳）是同批迁移未清完的另一形态。
  **守门**：新增 `scripts/check-app-submodules.{ps1,sh}`（三面检测：未初始化/指针
  不匹配、批量暂存删除、manifest active repo 缺 pac.at；`-SelfTest` 自证），并在
  `AGENTS.md` §2 submodule 纪律登记；运行期面为 `[desktop-health] apps_empty= /
  skip=no_pac_at:`。残留观察：旧名模块目录仍在 `.git/modules/apps/`（不影响运行，
  未清理以保全 git 数据）。
- **OS876-TERM-TICK（open，跨计划）**：`auto-term` 重启后 `handler_App_Tick` 持续报
  `RuntimeError("future_all/race: empty or invalid future list")`（crash ip=0x22da）。
  auto-lang `docs/plans/KNOWN-DEBT-AND-RISKS.md` 的 P723-D1 是同一现象的旧记录；
  修复归终端 app + VM future 语义，本计划只登记指针。
- **OS876-USE-DIAG（open，转派）**：`widgets-gallery` 启动多条
  `[AUTO-USE-DIAG] P-15 use 模块 '{ package' 解析失败`（`use { package "official"
  ... }` 形态）。属语言侧 `use` 语法/plan 664 解析线，本计划不修；闭合需在 auto-lang
  侧定位后回填本行。
- **OS876-DOC-SWEEP（closed，2026-10-28）**：`apps/auto-syslog/README.md` 旧入口命令
  已改（该文件实为 auto-os 仓内跟踪文件，`kind: local`，非子模块）；`ui_desktop boot`
  叙述同步改为 desktop host。全仓当前面已不含旧 example 形态入口命令（引用 = 0）。

## Plan 051 合入后真实 VM 检查（2026-10-28）

- **OS051-RUN-VIDEO（open）**：迁后三仓构建并启动桌面成功，但 `030-video-player` 在 `apps/auto-video/src/front/playlist.at:124:8` 报 undefined variable，阻止该应用构建。尚未定位导入/样式解析原因，也未与旧组合对照；不可直接认定迁移回归。闭合需定位原因并验证实际视频入口与媒体交互。
- **OS051-RUN-MEDIA（open）**：Music `/api/media/scan`、Photos `/api/photos/scan` 的 back proxy 返回 404 no-route；空媒体视图不能充当扫描成功。闭合需核对后端路由/调用契约并完成真实有内容的扫描验证；尚未与旧组合对照。
- **OS051-RUN-STACK（closed）**：真实独立 `auto run -r vm` 暴露 UI 工具 Windows 主栈 1 MiB 导致 `0xc00000fd`；auto-ui `5a89bfd` 加入工具 owner 的 64 MiB 主栈链接策略，普通 Cargo 重建及 PE 检查通过，相同入口真实按钮运算 `2+3=5`。桌面内计算器也通过；不代表所有 app 通过。

输入提交、命令、产物/截图 hash、证据路径与范围见 [051 实测收据](attachments/051/runtime-check.md)。原始证据仅本地保留。


## v0.6 应用独立化（2026-10-04）

- **V06-APP-001（既有基线/范围外）**：当前开发组缺少旧 manifest 引用的 Musk 与 Jade Garden 外部应用根；注册表产生对应跳过警告。四大主力应用按用户决定暂不迁移；完整 v0.5 恢复后对齐实际仓与入口。新 21 项产品入口不受此项影响。
- **V06-APP-002（运行验证范围）**：未执行 21 项完整 GUI/后端/媒体交互；本机无可用 Auto CLI/桌面二进制。本轮验收为仓库组织与接线，不把路径探针称为双端运行验收。下一阶段逐 app 使用 autoui-verifier 验证。
- **V06-APP-003（知识/发布工程）**：Notes 暂以固定 AutoDown 子模块携带 engine 源码，StyleKit 为固定 vendor 快照。统一 package/install 成熟后可改为版本依赖；本轮不改包管理协议。终端历史证据日志很大， fresh-clone 验证以浅/过滤/稀疏模式获取同一 pin，正式配置不改。
- **V06-APP-004（恢复任务）**：五个 OS 目录转 gitlink，隐藏 v0.5 修改须先导入对应产品 source-sync，再合产品开发线并更新 OS pin；禁止用旧目录覆盖新产品，父仓文件/目录冲突按应用处理。临时计划编号待主机恢复后登记，避免占用不可见计划 ID。

## OS053-OUTPROC-CARRIER（2026-11-03，PLAN-053 review G-2）——✅ 已闭（PLAN-055，2026-11-05）

桌面组合式 outproc 应用的主题策略推送端到端（attach→推→applied 回读→
重连重推→stale 分列）协议两端点已实现并有单测（帧 17/18 roundtrip、
Hello `theme-policy/1` caps、零装载 adopt、`theme_pushed_rev` 判定），
但无 outproc app 二进制载体可端到端实证（calc 为 vue/vm 单产品；外部
自采纳客户端的 Hello 未达桌面 broker——Plan-500/694 代 spawn 机制）。
**闭环条件**：存在 outproc 载体 app 后按
`plan-artifacts/plan-053` probe-t05 四腿重测（该 scope 已按 delete-at-
merge 删除；重测脚本逻辑见 PLAN-053 归档页 §9 回合2 记录）。owner：
宿主主题域后继计划。

**闭环（PLAN-055 T-03/T-06）**：真实载体 = auto-clock a2r exe（嵌入包
digest 与宿主 catalog/Spec 三重同一 `9fa07742…`），隔离 probe 四腿全绿
（attach 推送/变更广播/重连取最新/受控 stale 分列）+ 具名拒绝保旧恢复腿
+ 真实 OS 事件窗口腿（G-1 同批闭合，备份/finally 精确恢复读回 1/1）。
协议修复随批：Hello 双尾段歧义（surfaces 段恒显式规则）。证据：
PLAN-055 归档页 §9 T-03/T-06/修复轮收据 + 宿主页 SD-05/G-2 节
（053 probe scope 不复活，本批 probe 为独立新证据）。

## 2026-11-03 主题后继认领（已关闭，2026-11-05）

[PLAN-055](055-clock-theme-and-host-evidence-closure.md) drafting r1、0/11认领053的G-1真实OS事件hold与OS053-OUTPROC-CARRIER（G-2）闭环；真实clock为第二产品/载体候选，T-01先有界核验现生成→adopt/broker可行性，036正式渠道随后消费。协议单测/standalone config轮询不代真实载体；系统设置仍须执行到该腿时获具体窗口许可。当前未实测/修复、两项不标closed，不释放原持有。054八产品装配不承担该主题工作。

**关闭（2026-11-05）**：PLAN-055 交付 r1（T-06 窗口获准执行+finally 精确
恢复；G-1/G-2 双闭，见上行与宿主页），正式 pin `3495671`，计划 archived。

## THEME-PRODUCT-ROLLOUT（2026-11-03，仅立约）

manifest 28实际入口的主题差额现全量登记在[Design03](../design/03-product-theme-rollout.md)：053/calc已有限交付、055/clock待做；余26分056生产力八、057工具六、058媒体三、059Reader一、060游戏三、061外部五。新计划均drafting0/9，未实施，不标closed。Musk/Jade等外部入口与syslog local保留分母；多产品clone领先OS pin且Reader/jade-edit有WIP，不能用旧pin/Demo覆盖。056最终pin等054交付再叠主题，Reader等007正式表面；其他批次无此全局前置。036仍在实施/复审修复，完整交付后再消费其新发行渠道；仅所需outproc腿接055，G-1/G-2仍归055，不释放原持有。


## RQ-W-066-REMAINDER（2026-11-10，OPEN/已立约未实施）

[OS068 r1](068-windows-rq-remaining-fixes-and-full-acceptance.md)认领066 canonical全部R-01..07余项：7Demo源红、041解析/编辑IME、chat links生成、N8的018/025/029、全产品业务六格、release终值/物理上屏/GPU/高刷及旧驱动路径。066归档保持，不重开，不据其AC-02 partial签完整Windows M1。关闭须068全部required逐ID/预算/设备证据、独立终审和正式交付；缺设备或仅owner记录不能关。068最终重建等语言1003正式C，989消费完整结果；不让989顺手修生产。

## AutoIME Windows 试用反馈（2026-11-25，已归入 078）

以下四项安装版反馈由 PLAN-078（归档于 `docs/plans/archived/078-autoime-windows-daily-use-closeout.md`）统一承接，均已按验收证据关闭（2026-11-25）：V-01 显式触发/排序（`s`→是、`SQ`→SQLite）、V-02/V-04 跨进程学习与失败撤销（689 检查）、V-05 个人术语 CLI 与事务（manager 34/34）、V-06 横排候选/边框/点击（fixture 29/369）。交付包 9CC83C36… 与已安装 DLL/引擎/部署工具逐字节一致，`run-t07` 27/27。

### AUTOIME-EN-TRIGGER · 中文模式的英文术语触发与排序（closed 2026-11-25）

用户输入 `s` 时第一候选是 `SQLite`，第二项是「是」。多次选择「是」后，它才升为首选。`experimental/autoime/shared/resources/autoime_en.dict.yaml` 中该条为 `SQLite<TAB>sqlite<TAB>700`，主方案挂载 `table_translator@autoime_en`，设置 `enable_completion: true`、`initial_quality: 0.1`。因此输入小写 `s` 即可按码前缀召回，合并后的实际排序仍能超过中文候选。现象限于已复现输入，不能据配置值推断所有英文词都优先。码表小写 `sqlite` 与提交文本 `SQLite` 是两个字段。

用本机已安装的 librime 1.13.1 和随包 `autoime_pinyin` 0.2.0 复现。方案 SHA-256 前缀 `F398176CE7E1`，英文码表 `0F4FD81D0ADF`。以安装包 `data` 为共享资源，将 `resources` 的 YAML/TXT 复制到全新临时用户目录，逐键调用 `process_key` 并枚举前五，每例先清空组合。大写字母以现有 KeyRouter 的大写 keysym 与 Shift mask 回放。全程未选词、未读取日常用户词库。13 例诊断进程退出 0，准备到引擎会话就绪 2.764 s，含清理总计 2.781 s。以下为主要证据：

| 输入 | 候选表现 |
|---|---|
| `s` | `SQLite`、是、说、上、时 |
| `sq` | `SQLite`、事情、申请、时期、社区 |
| `sql` / `sqlite` | `SQLite` 首选 |
| `SQ` / `Sq` / `SQLite` | 组合收到原样大小写，无候选 |
| `autoos` / `ros` | 分别为 `AutoOS` / `ROS 2` 首选 |
| `AutoOS` / `AutoScape` | 无候选 |
| `autoscape` | 前五为 啊、阿、吖、锕、嗄，无 `AutoScape` |
| `nihao` | 你好首选 |

归并时优先处理触发条件和默认排序。中文模式下 `s` 不触发英文术语，普通中文输入优先，无需个人学习才能改正主路径。英文术语至少匹配两个输入字符，并优先采用显式声明的区分大小写的触发码，例如 `SQ` 可匹配 `SQLite`，`s` 和大小写不符的前缀不可匹配这条触发码。现有小写码与新触发码如何兼容需一并决定。主方案 `speller/alphabet` 当前只列小写，现有 `ros → ROS 2`、`autoos → AutoOS` 已有首选回归用例。批次应明确保留哪些完整旧码及有意调整哪些排序断言。关闭时在空用户库验证中文优先、单字符无术语补全、正确/错误大小写成对输入，以及中文全拼、简拼、确切旧术语码和显式短语控制。

**用户补充的必修项：空用户词库下，中文模式新组合输入 `s` 时，「是」必须为第一候选，SQLite 不出现。** 不能靠用户先选几次，也不能为 `s` 写入个人显式短语。定向验证已用 1.13.1 安装版引擎在新临时词库中执行。复制默认方案，单独将 `autoime_en.enable_completion` 改为 `false`，用独立方案 ID 加载，`s` 前五为「是、说、上、时、谁」，`sq` 无 SQLite，`sqlite`、`ros`、`autoos`、`nihao` 原首选保持。这是先修当前困扰的可行改动。它让所有英文别名只接受完整码，后续 `SQ` 等显式前缀与大小写规则仍需单独验证。试验未部署到日常安装。

### AUTOIME-CANDIDATE-LAYOUT · 横排候选与边框（closed 2026-11-25）

用户希望候选从左到右排列，浅色背景上也能看清边界。当前 `experimental/autoime/windows/ime/candidate_window.cpp` 按候选数分行，鼠标仅用 Y 坐标换算行索引。背景为 `#FAFAFA`，蓝色 `#2B6CF0` 用于当前项高亮，`Paint` 没有绘制外框。

期望默认横排候选，预编辑可独占顶行。加可辨识的蓝色细边框与微蓝的白灰底，保留当前项与普通项的辨识度。显示区不足时按工作区换行或作等价布局处理，仍保留当前页标签、顺序及全部候选的可选性。绘制、点击命中及高亮共用候选矩形，保留快照版本检查、编辑器焦点和光标锚定。关闭时覆盖长术语、窄工作区、屏幕边缘、高 DPI、键盘与鼠标选同一项，最终在浅色和深色宿主背景验收。协调 [076](076-autoime-segment-selection-learning.md) 的“分词”按钮及点击区域，主题配置后续再规划。

### AUTOIME-TERM-MANAGEMENT · 术语来源、学习与编辑入口（closed 2026-11-25）

| 数据 | 现在的位置与行为 |
|---|---|
| 内置英文术语 | `experimental/autoime/shared/resources/autoime_en.dict.yaml`，安装包中的对应文件在 `resources/`。内含 `SQLite`、`AutoOS`，未收录 `AutoScape`。主方案里 `autoime_en.enable_user_dict: false`。 |
| 内置中文项目术语 | `experimental/autoime/shared/resources/autoime_terms.dict.yaml`，逐音节拼音码，独立 translator 同样关闭用户学习。 |
| 普通拼音学习 | 主 `script_translator` 使用 `autoime_user`。英文模式直输由宿主接收，重复输入 `AutoScape` 不会将它写入内置英文术语表。选择已有英文别名也不会通过该 translator 学习英文词频。 |
| 个人显式短语 | `%LOCALAPPDATA%\AutoIME\rime\custom_phrase.txt`。已有 `autoime-config phrases list/add/remove/import/export`，修改通过 072 的部署事务生效。码支持小写字母，提交文字保留大小写。 |

现在快速加入个人候选可用 `autoime-config phrases add --code autoscape --text AutoScape`，用 `autoscape` 查候选。该入口是精确短码匹配，不提供 `AutoScape` 大小写前缀触发，也不编辑共享术语表。维护内置默认条目应从仓库作者源修改并重新部署，安装目录资源和运行时编译产物由部署管理。见 [072 归档](archived/072-autoime-ace-phrase-manager.md) 与[短语管理规范](../specs/autoime/phrase-management.md)。

归并时决定是否为用户提供可查看、增删、导入导出的独立术语覆盖层，复用 072 的部署与校验，并评估 [074](074-autoime-av-phrase-ui.md) 是否承接界面。若加入英文学习，需另定义明确的学习动作、读音或触发码、去重及撤销规则，避免把无关的英文直输或宿主文本写入词库。验收候选的大小写、排序、重启持久性及升级后个人数据保留。该议题与 076 的中文分段整词学习分别验收。

### AUTOIME-LEARNING-SHARING · 跨进程学习不可见与补充词学习缺口（closed 2026-11-25）

用户在一个窗口多次选 `s → 是` 后，「是」升为首选，另一个窗口的 `s` 首选仍为 SQLite。Windows TSF 由宿主进程加载 AutoIME DLL 并调用本进程的 librime。默认进程指向同一用户目录 `%LOCALAPPDATA%\AutoIME\rime`，主拼音 translator 以 `autoime_user.userdb` 保存学习。`EnsureReady` 持有的跨进程部署锁覆盖资源准备、编译与发布，学习库的读取/写入没有共用引擎服务。073 的 `t12_learning_persist` 已验证主拼音词能在正常关闭重开后保留，尚不能证明并行宿主能即时共享。

同版本真实引擎与资源，两个独立进程共用新建的隔离用户目录。进程 A 先打开词库并持有两个 Rime session，进程 B 随后启动。在 A 的一个会话内确认 8 次 `s → 是`，第一次选第 2，后续均为第 1。重输 `s` 的结果如下。

| 观察位置 | 首选 | 证据 |
|---|---|---|
| A 的原会话及已打开的另一会话 | 是 | 清空组合后重新输入 `s`，两会话读取一致 |
| B，及 A 开着时新启动的 C | SQLite | 两进程仍能提供候选，同时 `level_db.cc:259` 报 `autoime_user.userdb/LOCK` 已被另一程序使用 |
| A 退出，B 留在原会话 | SQLite | 已打开的 B 会话没有自动读回本次学习 |
| A/B/C 正常结束后新进程重新打开 | 是 | 同一隔离词库的学习仍有效 |

该回放复现了相同的排序差异和词库锁失败。用户报告的两个实际窗口所属进程及方案版本未采集。关闭需覆盖两个真实宿主同时打开、双方交替选词、同码新组合同步可见、关闭其中一个后继续学习及全关重开，并保留既有词库。评估每用户单一词库所有者及各宿主独立组合会话的方案，避免多个写入者竞争同一 LevelDB 文件。不在本条预定必须采用哪种进程架构。

**简拼、全拼和混输共享普通词条的学习收益。** 相同词与读音通过不同音节匹配路径进入不同候选池，竞争词与名次可以不同。空用户库中，`lx` 选「李显」3 次后，`lx` 第 79 → 1、混输 `lix` 第 13 → 1、全拼 `lixian` 第 2 → 1。反向对照中，从 `lixian` 选 3 次也使 `lx` 与 `lix` 升至第 1，正常关闭重开后保留。

**「是的」当前有例外。** 默认候选来自启用额外公共词频的 `script_translator@autoime_words`。该 translator 配置 `enable_user_dict: false`，样例在全拼、简拼本来也已是第 1。用同一个隔离库做对照，仅在另一诊断方案中去掉该补充 translator，保留主拼音 translator 及其 `autoime_user`。默认方案选 `sd → 是的` 5 次后，诊断方案 `sd`/`shid`/`shide` 仍为第 199/31/7。通过诊断方案的主 translator 用 `sd` 选同一词 3 次，三种输入均升为第 1。说明默认补充词的选择在这次回放中没有传到主学习库，简拼本身支持对同一自然词的跨拼法学习。关闭时应保留空词库下的公共词频收益，并验证补充词的实际选择也更新共享个人词频，覆盖跨拼法、跨宿主与重启，和 [076](076-autoime-segment-selection-learning.md) 的整词学习使用一致的词条身份。

诊断使用仓库 `rime_api.h` 绑定本机安装的 librime 1.13.1 和资源 0.2.0。冷目录自动部署后逐键 `process_key`，以数字键选首页，页外用 `select_candidate`，逐例核对提交文本及无重复提交。双进程与重开 5.660 s，简拼学习和跨拼法对照 4.298 s，关英文补全与主/补充 translator 对照 6.680 s，均含准备和清理，退出码 0。顺序执行，未使用实际用户词库，未改代码、运行时配置或安装包。

### AUTOIME-OWNER-INTEGRITY · 共享所有者完整性边界（open）

PLAN-078 交付的管道 DACL 修复使普通权限（Medium/Low IL）的同用户进程可连接由提升权限宿主以 High IL 启动的共享所有者；kDeploy 会让该 High IL 进程解析调用方指定的 Rime YAML，形成 Medium→High 的同用户信任跨越（未证明可利用，需 librime 解析缺陷）。
**Owner**：用户/后续计划（AutoIME 引擎启动路径）。
**Closure**：所有者以 Medium 令牌启动，或启动时主动降低 IL 并给管道 Medium 完整性标签，使 Medium→High 路径消失；在此之前保持 open。

## OS-082 下载服务身份核验（closed，2026-12-02，AutoUI PLAN-141）

- **OS082-DAEMON-IDENTITY** · AutoGet GET-004 F-04。原缺口：受管宿主仅核对健康接口版本，缺乏对本机监听进程的身份绑定，同接口版本的非受管监听者可拿到凭据。
- **关闭实证（AutoUI PLAN-141 V-01–V-04）**：
  - AutoUI 在 `ManifestDaemon` 增加 `strict_identity: bool`（要求 `health_interface` 与非空 `bin`），于 `daemon_instance.rs` / `osconfig_daemon.rs` / `session.rs` / `desktop_backends.rs` 实现 Windows `GetExtendedTcpTable` 唯一 `127.0.0.1` 监听 PID + 进程存活 + `GetProcessTimes` 创建时刻（防 PID 复用）+ `QueryFullProcessImageNameW` 映像路径核验与 `MoveFileExW` 原子标记写入；核验通过后投递 `AUTO_GET_DAEMON_PID`，拒绝时受管 VM 代理具名拒启，原生子进程经 `host_strip_env` 强制剔除陈旧继承键。
  - AutoOS 在 `apps.manifest` 为 `auto-get` 启用 `"strict_identity": true`，同步 `[patch.crates-io]` 使 `os-desktop` 链接最新 `auto-ui-runtime`（`os-desktop` 29/29 通过，`ui-desktop.exe` 真实启动存活）。
  - 隔离验证全通过：V-01（多宿主并发唯一 spawn、真实 `downloads-service.exe` 监听 PID == `AUTO_GET_DAEMON_PID` != 宿主 PID）、V-02（无 marker / 陈旧 marker / PID 不匹配 / PID 复用 / 通配占用 / 查询失败全部具名拒绝、同接口伪服务凭据请求数 = 0）、V-03（退出换代重启 `generation` 递增、陈旧继承键在真实子进程剔除、未登记 App 拒绝、非严格 daemon 兼容回归）、V-04（下载中心 & Explorer 受管 VM 代理正控 4.070s、伪服务负控含真实 `auto-scape.exe` 浏览器接管且伪服务零请求 9.168s、真实 `auto-scape.exe` + `auto-get c3ff7e2` `downloads-service.exe` 交接确认并逐字节落盘 65,536 字节与主体隔离 8.046s）。
  - 下游 017 T-03 条件：消费本交付后的 AutoUI/AutoOS、三主体 `fp-policy.json` 及刷新至含 GET-007 `/api/handoff/*` 路由的 `downloads-service.exe` 发布件（`auto-get c3ff7e2` 及以上）。

## PLAN-064 ACE 迁移收尾上游边界（2026-12-05）

- **OS064-AC-PKG-COLON（closed，2026-12-05）**：`shell/{switcher,notification_center,dashboard}.at` 在 `AUTO_UI_ENGINE=ac` 包轨曾因 Windows 不允许文件名含 `:` 而报 `app::app.acmod.dll` `os error 123`。已在 `auto-ui@5fb02719`（`crates/auto-ui-runtime/src/ui/ace_ac_guest.rs` `sanitize_module_stem`）修复，由 `scripts/tests/test_v_shell_age.py --strict-shell` 21/21 复验通过（`switcher`/`notification_center`/`dashboard` 全三端 `ace`/`ac`/`a2r`）。
- **OS064-A2R-DESKTOP-STORAGE（open）**：**Owner**：`auto-lang` `ace-a2x-rust` / `PLAN-1172` 有状态服务线。**复现**：`shell/desktop.at:632,644` `MenuRemove` 调用 `storage.set("shell.desktop.hidden", ...)` 在 `AUTO_UI_ENGINE=a2r` 报 `a2x.unsupported-stmt`（`Eval` 超出 A2R 纯计算子集）；当前 `desktop.at` 已在 `ace`（AV）端完成 2-click 行为与状态验证。**关闭条件**：A2R 降级/桥接 widget `storage` 宿主调用后，`shell/desktop.at` 在 `AUTO_UI_ENGINE=a2r` 通过 `MenuRemove` dispatch 与状态回读验证。
- **OS064-UIGALLERY-VUE-ONLY（open / by-design boundary）**：**Owner**：`auto-os` / `apps/auto-ui-gallery`。**复现**：`ui-gallery/pac.at` 声明 `render: "vue"`，且 `src/front/app.at` 直接引入 Vue SFC `AppViewport.vue` 与动态 Vue demo 加载器。**关闭条件**：作为文档化的 Vue 模式容器保留（由 `scripts/tests/test_galleries_ace.py` 验证 `vite build` + `AUTO_UI_ENGINE=vm` 拒绝），或若未来规划全量 AGE 迁移时再立项重做 ACE 原生视口。
- **OS064-VUE-HOST-API-GLUE（open）**：**Owner**：`auto-ui` Vue desktop host（`crates/auto-ui-tools/src/vue.rs:7286-7296`）。**复现**：legacy Vue `generate_desktop_host` 对缺少 `src/back/api.ts` 的多文件后端应用（如 `013-todo`、`015-notes`）跳过集成。**关闭条件**：Vue desktop host 为多文件 `src/back/*.at` 后端生成/桥接 API 胶水，或退役 legacy `generate_desktop_host` 并由 `AUTO_UI_ACE_VUE=1` ACE-Vue 宿主全面接管。

## PLAN-095 Windows A2R 应用审计（2026-12-10）

- **OS095-A2R-STARTUP-COVERAGE（open）**：28 个启用 ACE 的应用在固定提交上实跑，6 个达到 A2R 首帧。其余 22 个的首个失败分别落在受检 ACE/AV 后端、前端绑定、A2R 降阶或生成 Rust 编译。Launcher 冷启动约 176 秒，在生成 Rust 中将 `A2xDyn` 传给 `a2x_str_display_i32`，Video Player、Photo Gallery 同样复现。**Owner**：源码诊断由对应 app 或 ACE 源码层承接，生成 Rust 由 auto-lang A2R 承接，后端宿主和组合由 auto-ui / AutoOS 承接。**关闭条件**：在带修复的固定候选和 app pin 上完成同口径审计，全部 28 个应用达到首帧。逐项复现入口见 [PLAN-095 审计报告](../reports/plan-095-a2r-audit.md)。
  - [AutoLang PLAN-1326](../../../auto-lang/docs/plans/archive/1326-a2r-desktop-dyn-display.md) 沿用 PLAN-095 的 app pin 修复动态显示类型。Video Player 和 Photo Gallery 在定向和全量都达到首帧。Launcher 的该调用已改用动态助手，两次冷编译仍到达 240 秒预算。全量原始值为 6/28，Syslog 和 Calculator 均在原参数补跑恢复，合计确认 8/28。
  - 2026-12-11 [AutoLang PLAN-1327](../../../auto-lang/docs/plans/archive/1327-a2r-codegen-record-pack-and-av-backend-builtins.md) 固定候选全量首帧 9/28，候选 SHA-256 与提交回读均通过。剩余 12 个 AV 后端诊断、3 个前端源码诊断、1 个应用在全量首帧窗口内无输出和 3 个冷启动超时。Minesweeper 全量零帧，同参数单独冷跑达到 19 帧。Launcher、Jade Edit、File Manager 分别生成约 63.5、53.9、79.8 MB Rust，均达到 240 秒上限。源码复现见 [PLAN-096](archive/096-os-apps-source-cleanup-and-config-backend.md) 和 PLAN-1327 审计逐项诊断，编译规模复现见 [AutoLang PLAN-1328](../../../auto-lang/docs/plans/archive/1328-a2r-module-size-and-compile-time.md)。全量报告与复跑入口位于 D:/autostack/plan-artifacts/plan-1327/audit-28-final.md。
  - 2026-12-11 PLAN-1327 r3 已交付。合并候选同 pin 审计全量 9/28，Sys Monitor 两次同配置冷跑均出首帧，累计确认 10/28。Launcher 全量 240.173 秒到冷启动预算，Jade Edit 与 File Manager 本轮分别进入后端源码与 Rust 诊断。三例各自生成 Rust 的 SHA-256 与历史快照相同。源码与后端继续归 PLAN-096，生成体量和冷编译归 PLAN-1328。[交付报告](../../../auto-lang/docs/plans/reports/1327-delivery.md) · [逐应用审计](../../../plan-artifacts/plan-1327/phase4-product-merge/report.md)
  - 2026-12-11 PLAN-096 已归档。用交付候选 `1327-f` 和原 28 个 pin 全量出首帧 12/28，切换七个交付 pin 后全量 15/28，AutoMusk 两次同配置冷跑恢复，累计确认 16/28。相对 PLAN-1327 新增 Terminal、Solitaire、Tetris、Chat、Reader、设置六项。其中 Chat 在原 pin 组已通过，另外五项在交付 pin 组通过。Todo 原 pin 出首帧，交付 pin 与 Notes、Launcher、File Manager 均耗尽 240 秒启动预算，冷启动证据已写入 PLAN-1328。其余八项保留各自的源码、检查或后端编译诊断。两组各 28 条记录的候选及输入回读均通过。[可复跑报告](../../../plan-artifacts/plan-096/audit-28-after-delivery/report.md) · [PLAN-1328](../../../auto-lang/docs/plans/archive/1328-a2r-module-size-and-compile-time.md)
  - 2026-12-12 PLAN-1328 已归档。按原 28 个交付 pin，单轮首帧 19/28，原 16 项全保持，新增 Launcher、Todo、Notes。File Manager 在 50.856 秒生成 DLL，旧 E0382 未复现，固定 pin 的 `src/back/downloads.at:185` 后端 `let task` 仍被 AGE 局部名规则拒绝。关闭该子项须让固定源码通过 AGE 装配并出首帧。其余 8 项及起停异常保留在逐项审计中。 [PLAN-1328 交付报告](../../../auto-lang/docs/plans/reports/1328-delivery.md) · [审计与复跑](../../../plan-artifacts/plan-1328/report.md)
- **OS095-A2R-CALC-FRAME-PUBLICATION（open）**：Calculator 在 A2R 会话的四次直接消息中，Rust 客体的 Equals 回执为 `5`，帧证据仍为 `0`。三次直接消息后点击等号复现 `Invalid expression`，四次按钮点击显示 `5`。**Owner**：auto-ui 桌面会话与 auto-lang A2R 投影。**关闭条件**：同一候选下三条重放路径的运算结果和发布帧均显示 `5`，保留客体派发计数与帧证据。命令和输入见 [Calculator 交互复验](../reports/plan-095-a2r-audit.md#calculator-交互复验)。

## OS075-RQ-LOAD · Windows 高负载输入和桌面退出（观察中）

- 范围为 [PLAN-075](archive/075-ace-age-single-window-desktop-composition.md) 的 Windows Iced 交互及退出时延。负责人为 AutoOS 桌面与 AutoUI RQ 维护者。
- 在同机并行构建时运行 N8 计算器 2+3=，原样本 inputgpup5b8 在等号后 654 ms 仍显示 2+3，缺少后续采样。三轮相同节奏复跑在原时点和延后采样均为 5。另有桌面收到关闭到进程结束约 10 秒的样本，r5a 显式原生窗口对照一次超过 15 秒。重试和普通窗口回收实测见[报告](../reports/plan-075-delivery.md)。
- 关闭条件为记录高负载时每次输入、应用结果、呈现及退出各阶段时间，定位固定截图差异和长尾，验证无漏键、无残留进程，并在相同负载下完成重复验证。保留对应诊断直至复核完成。

## OS103-ARM64-LOADER · Spark 开发包在 Aunix ARM64 的动态库搜索（目标编译闭包已双层验证，待正式发行接入后关闭）

- **复现** 见 [OS-103 实验指南](../guides/aunix-arm64-kvm.md)。在同锁来宾的 COSMIC/Wayland 下清除 DISPLAY 和 WAYLAND_SOCKET，直接执行 spark-arm64-dev Counter 两次均退出 101，报 NoWaylandLib。仅补 Wayland 时退出 101，报 XKBNotFound。nix-ld 能装载 ELF 的直接依赖，但默认搜索范围未涵盖这两个运行时动态库。
- **PLAN-111 实验进展（2026-12-23）** 在同锁 `auto-os-distro@1097f41c` / `nixpkgs cd4ea8d57de1` 上改用 Spark → Aunix/ARM64 目标编译闭包（`PT_INTERP=/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1`、`DT_RUNPATH` 含 10 个锁定库），无包装、无 `NIX_LD_LIBRARY_PATH`、无全局加载器改动，在两个新写层（`desktop-apps-01` PID `3590`、`desktop-apps-02` PID `23327→23408`）均直接原生启动并完成 `0→1→2→0` 与重开；五款 A2R 目标包亦完成双模式来宾装载与恢复验证，保留 `raw103`（`101 NoWaylandLib`）、错架构（`ENOEXEC`）、篡改与缺侧车反控。详见 [plan-111.md](../reports/plan-111.md)。
- **影响和责任** AutoUI 打包与 AutoOS 发行负责人。宿主原生 `spark-arm64-dev` 开发包仍需进程级 `NIX_LD_LIBRARY_PATH`；目标编译闭包方案仅在 PLAN-111 实验中验证，未纳入正式 ARM64 发行配置。原 x64 包和 OS-099 规则不变。
- **关闭条件** 若后续批准正式 ARM64 发行接入，在正式产品打包与发行闭包中采纳目标编译或等价声明方案并保留错架构与缺库反控后方可关闭。

## OS101-SOURCES · Spark 组合检出与历史校验口径（待环境与工具负责人核对）

- 关联 [OS-101 清单](../reports/m35-linux-product-inventory.md)。基于 `5b82222d` 执行 `bash scripts/check-app-submodules.sh` 退出 1，顶层 23 个及 Notes 内层 auto-down 未初始化。Bash 版调用 python，只有 python3 时错误报告 0 个登记 repo，且直接数 pac.at 会漏嵌套入口。当前只读调查未改子模块。
- `python3 -B scripts/verify-app-links.py --metadata-only` 退出 1。旧校验拒绝 auto-get 的官方 SSH URL，历史导入报告的 23 个现役仓版本均已与当前 pin 不同，另含已退役 auto-kanban。新清单按当前登记和 Git 树核定，保留旧结果。
- 2026-12-20 [OS-100 合入复核](archive/100-m35-aunix-desktop-release-adoption.md#h3-spark)已按原 pin 补齐 Spark 主检出，25 个仓内入口及 Notes 嵌套依赖均在且匹配。显式提供 Python 3 后浅层脚本仍为 24/28，漏计 auto-term/app 与 auto-os-config/auto，混入本地 syslog，未覆盖三个兄弟入口。jade-garden 在，auto-musk、jade-edit 未检出。覆盖计数和历史校验仍待工具负责人处理。
- 关闭条件为组合负责人在授权环境核清所需来源并复核子模块健康，工具负责人独立校准 Bash 的 Python 检测、嵌套与兄弟入口计数、历史版本核验和仓库归属判据，保留错误来源、错误 pin、空检出的拒绝测试。未经验证不得宣称真实产品可构建或已完成迁移。

<a id="os102-app-links"></a>

## OS102-APP-LINKS · 应用元数据校验与现有登记不一致（closed 2026-12-21，PLAN-1401）

- **归属**　AutoOS 应用装配和子模块维护者，关联 [OS-100](archive/100-m35-aunix-desktop-release-adoption.md)、[OS-101](archive/101-m35-linux-product-inventory.md) 与 [OS-102](archive/102-m35-aunix-wayland-acceptance.md)。UI-278 发现，OS-102 在干净专树独立复现。
- **复现**　`5b82222d965a369ebbf27f53a517cd2f1ded22dc` 上运行 `python -B scripts/verify-app-links.py --root "$PWD" --metadata-only`，exit 1。`.gitmodules` 的 25 项中 `apps/auto-get` 使用 `git@github.com:auto-stack/auto-get.git`，脚本第 25 行只收 HTTPS。另按 `git ls-tree -r HEAD` 比较 `docs/reports/v0.6-app-import.json` 的 24 项，23 项 gitlink 已更新，原 auto-kanban 不在当前集合，现有 auto-scape、auto-get 未在旧清单。首个断言之后的检查未运行，这些静态差异不能计作已执行失败，也不能将历史导入凭据直接覆盖为现状。
- **修复与关闭验证**　(1) `.gitmodules` 中 `apps/auto-get` 改为 `https://github.com/auto-stack/auto-get.git`；(2) 保留历史 `docs/reports/v0.6-app-import.json` 原样，新增当前组合 pin 表 `apps.pins.json`（`schema: autoos-app-pins/1`，25 个现役子模块 + `retired: ["auto-kanban"]`）；(3) `scripts/verify-app-links.py` 存在 `apps.pins.json` 时校验现役 25 个 gitlink、`.gitmodules` HTTPS URL、`apps.manifest` 映射、退役项禁止回归及历史清单对账，缺失时保留旧回放路径；(4) `scripts/tests/test_app_links.py` 新增 7 个 `CurrentPinsVerification` 用例（共 12/12 OK，2.580s）。实测 `python -B scripts/verify-app-links.py --root "$PWD" --metadata-only` exit 0（`result: pass`、`pinSource: apps.pins.json`、`totalAppSubmodules: 25`）。
- **关闭条件**　维护者核定可移植 URL 与版本依据，区分历史导入和当前组合 pin。用同一候选重验原命令，核清每个新增、移除和更新的产品，保留错仓、错路径、重复 ID 与非预期 pin 的拒绝。OS-101 及 W3 两端按实际采用版本复核，入口总数相同不能替代来源一致性。

<a id="os102-b08a-term-shell"></a>

## OS102-B08A-TERM-SHELL · AutoTerm 缺省 shell 回落 `/bin/bash` 在 Aunix NixOS 失败（closed 2026-12-21，auto-term 485e7fa）

- **归属** AutoTerm 引擎默认 shell 解析（`auto-term/crates/autoterm-core/src/ffi.rs` `spawn_session`），关联 [OS-102](archive/102-m35-aunix-wayland-acceptance.md) 与 [Term-030](archive/030-m3-shared-linux-pty.md)。OS-102 r05 审计发现。
- **复现** 来宾 stock Aunix 无 `/bin/bash`（仅 `/bin/sh` → nix store bash，`SHELL=/run/current-system/sw/bin/bash`）。`autonix-auto-term` 未设 `AUTOTERM_CONFIG` profile 时 `autoterm_engine_spawn_ex("", [], "", 100, 30)` 回落 `/bin/bash`，日志 `[term-engine] spawn "/bin/bash" 失败 ... ENOENT`，`pty_children_count=0`（`r05-b08a/b08a-verify-receipt.json` `check_b_autoterm_positive`）。设 `AUTOTERM_CONFIG` profile 指向 `/run/current-system/sw/bin/bash` 后同包同引擎实开 PTY 通过（`r05-b08a/audit/audit-autoterm-profile-receipt.json`）。
- **关闭条件** AutoTerm 在未配置 profile 时按受支持平台序解析默认 shell（`$SHELL` 可执行 / `/run/current-system/sw/bin/bash` / PATH 查找，而非硬编码 `/bin/bash`），在同版 stock Aunix 无环境覆盖下实开 PTY 并通过交互、Ctrl+C 与退出 37 验证；保留坏 cwd/缺库拒绝。



- **关闭证据（2026-12-21）**：`auto-term 485e7fa` 将 Linux 默认 shell 解析改为 `$SHELL`（可执行时）→ `/bin/bash` → `/run/current-system/sw/bin/bash` → `/bin/sh` → `bash`。r2 `libautoterm_core.so` `75aa2f18...` 在 stock Aunix `$SHELL=/run/current-system/sw/bin/bash` 与 `$SHELL` unset 两例均实开 bash PTY（`r05-b08a/r2-latest/b08a-stock-e2e-receipt.json 2ca363ac...` check_2/check_3），`linux_pty` 7/7、`pty_lifecycle` 1/1、`engine_ffi_integration` 5/5 与父进程 `exit 37` 均过。

<a id="os102-b08a-config-term-page"></a>

## OS102-B08A-CONFIG-TERM-PAGE · Config 的 AutoTerm 终端页在 Aunix A2R 未验证可达（closed 2026-12-21，auto-ui dacbe4d7d）

- **归属** `auto-os-config` A2R 前端/AutoUI MCP 动作投递，关联 [OS-102](archive/102-m35-aunix-wayland-acceptance.md) 与 [Config-018](archive/018-m3-settings-persistence-and-pty.md)。OS-102 r05 审计发现。
- **复现** 来宾 stock Aunix 启动 `r05-b08a/pkgs/os-config/bin/autonix-os-config` + `auto-os-config-back-server`（9 模块含 autoterm，`registry.rs` 声明 `view: autoterm_page`）。快照含 AutoTerm 侧栏文本，但经 MCP `autoui_action press` 侧栏节点（`vnode_5206199591269546002` / `vnode_4646730659010561686`）返回 `status: ok, delivery: sent=1 delivered=0`，`sidebar.store.active_id` 仍 `desktop`（同样按 `浅色` 按钮 `delivered=0`、`dark_mode` 未变）。未能进入 `autoterm_page`，`mapped_libautoterm_core=false`，未产生 PTY（`r05-b08a/audit/audit-config-pty-receipt.json`）。`auto-os-config-back-server` 无 `/api/term*` 端点（仅 `auto/src/back/api.at` 有 `termSpawn..termIsExited` 走 `Term.engine_*`）。
- **关闭条件** 在 stock Aunix（现场或可靠交互注入）从 Config 真实点击 AutoTerm 模块进入终端页并 New Session，确认实际库映射 `libautoterm_core.so`、PTY 子进程及 fd0、交互输入、Ctrl+C、退出 37 与释放回收；若 `autoui_action press` 在 A2R 构建仍 `delivered=0`，由 AutoUI 维护者单独定位该注入面并保留复现。
- **关闭证据（2026-12-21）**：`auto-ui dacbe4d7d` 修 `json!` 动态值字段保持（`id` 不再被启发式转 i32）。r2 `autonix-os-config 59c1845d...` 经 MCP press 侧栏 `vnode_4646730659010561686` → `active_id=autoterm`/`active_view_name=autoterm_page` → New Session → `term_handle=1`、PTY bash、`B08A_CFG=42`、`24 80`、`30 100`、Ctrl+C、`exit 37`、Close/重开/回收全过（`r05-b08a/r2-latest/b08a-stock-e2e-receipt.json 2ca363ac...` check_5）；缺库例 check_6 亦过。

<a id="os102-a2r-dynamic-list-arith"></a>

## OS102-A2R-DYNAMIC-LIST-ARITH · A2R 发射对 `__at_idx` 参数内强转误判致 Explorer 编译失败（closed 2026-12-21，auto-ui f68ca88e4）

- **归属** auto-ui 编译器 `crates/auto-ui-compiler/src/ui_gen/rust.rs`，关联 [OS-102](archive/102-m35-aunix-wayland-acceptance.md)。
- **复现** auto-ui `d613af878`（含 Plan 030 `bc918b217`/`2533efae5`）发射 `auto-explorer b88dcdd` 后 `cargo build --release --target x86_64-unknown-linux-gnu` 报 11 错：3 处 `bytes + __at_idx(&(self.d_size), (i) as i64)` 的 `serde_json::Value + int`（E0277），8 处 `(__at_idx(&(self.d_isdir), (ix) as i64))` 的 `Value as i64`（E0605）。根因是 `ends_with(" as i64)")` 守卫把索引参数内强转当成表达式外层强转，跳过 `__at_num` 包裹。基线 `fc1a1622` 发射同一源码可正常生成 `__at_num(&(__at_idx(...)))`。
- **修复与验证** 新增 `is_outer_int_cast` 剥离平衡外层括号后再判断是否外层强转，替换三处守卫；新增回归测试 `dynamic_list_index_arith_wraps_in_at_num_despite_arg_cast`。`plan039_a2r_gap_codegen_tests` 28/28 通过；用修复后 emitter 重新发射并交叉构建 Explorer（ELF `5138ecf4...`）成功，来宾 stock Aunix 实开首帧（`r06-b07/r06-stock-audit.json de3ebeafa...`）。修复提交 `f68ca88e4` 已合入 auto-ui master 并推送 origin。

<a id="b07a-s5ba-launcher-explorer"></a>

## B07A-S5BA-LAUNCHER-EXPLORER · Launcher 图标视觉复检留待集成镜像（narrowed，open）

- **归属** `auto-launcher`、`auto-explorer` 产品与 OS-106/108 集成镜像，关联 [OS-102](archive/102-m35-aunix-wayland-acceptance.md) B07-A / S5b-A。
- **进展（r11–r14，2026-12-21）**：
  - `027-file-manager`（`autonix-explorer` `191beb8f…`，`auto-ui@2543cb151` + `auto-explorer@851199c`）：工具栏图标、横向 `row` 快速访问、`根目录 (/)`、真实 `/home/visus` 16 条目均已验证，**用户实机目视确认 `"1. explorer: 正常了。"`**；缺省环境负控 `NEG_RC=101`（`CLEAN`）。
  - `028-launcher`：CLI 负控基于 `r06` `deb560c6…`（`NEG_RC=101`，`CLEAN`）；`r12/r13` 经 `ui-desktop` 宿主实测已去标题栏（`decorations: false`），**用户实点成功拉起 `012-clock` 与 `027-file-manager`**；图标空白根因 `package_view.rs:847` 已由 `auto-ui@9263a5d1f` 修复（单测 `1/1 PASS`）。
  - 按 2026-12-21 用户裁定 #3，`ui-desktop` 未来用于替换 COSMIC 而非在 COSMIC 内运行，故 `auto-ui@9263a5d1f` 图标视觉复检收窄留待 `OS-106`/`OS-108` 集成镜像执行。
- **关闭条件** 在 `OS-106`/`OS-108` 集成镜像或替换 COSMIC 的桌面会话中目视复核 `028-launcher` 应用图标正常渲染且启动/聚焦无回归。

<a id="os102-b09a-media-rq-residual"></a>

## OS102-B09A-MEDIA-RQ-RESIDUAL · B09-A 媒体/缩放实测后的残余未验（open）

- **归属** OS-102 / auto-ui B09 验收与 UI-261 B06，关联 [OS-102](archive/102-m35-aunix-wayland-acceptance.md) 与 [UI-286](../..//auto-ui/docs/plans/archive/286-m3-graphics-media-devices.md)。
- **进展（r07–r10，2026-12-21）** 已在 Aunix x86-64 来宾实测 `mpv_engine` 11/11、`mpv_contract` 15/15（libmpv 2.5.0 `6566e17e...`：播放推进、seek 3.20→3.20s、暂停、音量/倍速、EOF、坏源 -13、`audio_output_is_delegated_to_mpv` → pipewire opus 48kHz mono，ES1371/CT2518）、`plan286_scale_media_lifecycle` 5/5（两档缩放/中文栅格化/无库降级）；Wayland 真窗探针两档后端均为软件（`tiny-skia Cpu`、`wgpu llvmpipe/lavapipe Vulkan Cpu`，GPU `vmwgfx 15AD:0405`，无硬件 Vulkan）。r08 补齐 `rqhost` 隔离探针（`r08-b09-rq/r08-b09-rq.log` SHA-256 `cf52b451…`：`rqhost` 映射 `libwayland-client.so.0.25.0`，`autonix-counter` rq 客户端零 Wayland/EGL/Vulkan/DRI/mpv 映射，`adopt`/`first frame`/`末窗关闭——daemon 退出`/零残留）。**r10 已闭合原残余 (1) 与 (5)**：已解锁 COSMIC 下 `150%` `wgpu/llvmpipe`（`scale-150-wgpu.json` `8fc77b29…`，`clicks=3`、`redraws=2034`）与 `100%` `tiny-skia`（`scale-100-tiny.json` `0264c90e…`，`clicks=3`、`redraws=731`）均通过真实指针命中。
- **仍缺** (2) RQ 窗口内媒体播放/缩放输入现场核验（r08 仅 Counter 隔离探针）；(3) `libmpv` 在 `~/.nix-profile` 而非 H3 闭包/系统路径，安装态闭包供应未定；(4) 产品 A2R 窗口（AutoTerm/Video）解码端到端未验。
- **关闭条件** 在解锁的 COSMIC/VMware 现场按 UI-261/UI-286 完成真实指针命中与 RQ 媒体窗，列出设备/驱动/软件回退标识；明确 `libmpv` 随闭包交付路径；产品 A2R 窗视频加载/暂停/恢复/退出与计数口径一致。

<a id="os107-rqhost-not-restarted"></a>

## OS107-RQHOST-NOT-RESTARTED · RQHost 末窗退出后 RQ 菜单入口在同一登录会话内失效（open，已修复待镜像点选）

- **归属** `auto-ui-tool rqhost` 生命周期与桌面 autostart 单元，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 首败 4。
- **复现** 安装机 `Aunix-D04`（用户配置 `bcg1ijhz…`）登录后 autostart RQHost 就位；打开任一 RQ 窗再关闭，宿主按「末窗关闭——daemon 退出」退出（单元退出码未单独取）。此后同一会话内自启动器点选 `autonix-*-rq.desktop` 无窗、无进程，安装入口 CLI 报 `connect autodesk-rqhost: Connection refused`。重启前后各复现一次。
- **修复（2026-12-22，用户授权改产品源）** auto-os `43486da`：`ui-desktop` 启动器在 rq 派发前探测会话宿主管道，缺席则以独立进程组拉起同 OUT 的 `auto-ui-tool rqhost` 并等待就绪（预算 5000 ms，失败只记日志不拦截）。安装机原生构建重验：宿主缺席→拉起并在 60/50 ms 后监听、Counter/Notes RQ 开窗；宿主在位与 `--verify-only` 不拉起。
- **关闭条件** 安装镜像以含 `43486da` 的 auto-os 重建后，末窗关闭后下一次 RQ 菜单**启动器点选**能自动拉起宿主并出窗（或宿主改为会话常驻），保留 HostLost 零残留语义。当前重验用的是同一 CLI 入口加原生开发构建，安装 OUT 未重建。

<a id="os107-rq-socket-residue"></a>

## OS107-RQ-SOCKET-RESIDUE · RQHost 退出后 socket 与 lock 文件留在 autoos-rq（open）

- **归属** `auto-ui-tool rqhost` 管道清理，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ①。
- **复现** 宿主正常退出或 SIGTERM 后，`$XDG_RUNTIME_DIR/autoos-rq/` 下对应 `*.sock` 与 lock 文件保留，监听数为 0；新宿主同名启动可覆盖。
- **关闭条件** 宿主退出路径清理自身管道文件，重启后目录无遗留；HostLost 收据不变。

<a id="os107-notes-default-layout"></a>

## OS107-NOTES-DEFAULT-LAYOUT · Notes 默认窗下列表、编辑区与正文不可见（open）

- **归属** `auto-notes` 布局，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ②。
- **复现** Aunix-D04 1280×800：独立窗默认 848×520 与 RQ 初窗 480×320 下 FeaturePack 区占满，列表、编辑区、正文均不可见，须最大化才能编辑；150% 缩放下最大化后列表与正文仍不可见。A2R 固定版与 AV（`auto-notes@380ee25`）相同。AV 两格在默认窗口尺寸下 Quick card 也不显示附件行（最大化后显示），2026-12-22 复现。
- **关闭条件** 默认尺寸下三区可见可操作，150% 缩放可用；A2R 与 AV 各留一例截图。

<a id="os107-ime-composition-follows-focus"></a>

## OS107-IME-COMPOSITION-FOLLOWS-FOCUS · 未完成的输入法组合跟随焦点落入下一输入框（open）

- **归属** `auto-ui` 文本输入与 IME 焦点处理，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ③。
- **复现** Aunix-D04 fcitx5 拼音：在正文起预编辑（如 `jiao'dian`）后点搜索框，后续组合提交落在搜索框（A2R 独立窗得「焦点测试」，AV RQ 得 `jiaodian`），正文未收到。仅见于同窗不同输入框之间，未观察到跨实例。
- **关闭条件** 焦点离开原输入框时预编辑提交或取消到原框，新焦点框不接收；A2R 与 AV 各一例。

<a id="os107-notes-retry-after-write-failure"></a>

## OS107-NOTES-RETRY-AFTER-WRITE-FAILURE · Notes 写失败后权限恢复仍无法 Retry 保存（closed，测试误点）

- **归属** `auto-notes` 保存路径的失败态，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 首败 3。
- **复现** 数据目录改 `0555` 后保存得「Save failed. Retry or discard.」，草稿保留；目录恢复 `755` 后原样 Retry 连续三次仍失败，追加编辑再存亦失败；Discard 后重编辑可存。正文、修订与草稿均未损坏。
- **复核（2026-12-22）** r3 的 Retry 点在失败横幅文字上：横幅出现后 Save 按钮自 (1032,180) 左移到 (970,180)，该时段后端零写入。点真正的 Save 按钮后权限恢复即可保存（两变体：原样重试 05:27:13、追加正文再存 05:27:40，库 `783561ae…`），修订连续，草稿保留与过期修订拒写语义不变。非产品缺陷，关闭。
- **遗留观察** 只读期间后端日志有 `storage_error op=next_req_seq phase=begin err=second_writer`，未定位，不影响保存结果。

<a id="os107-cosmic-settings-abort-on-scale"></a>

## OS107-COSMIC-SETTINGS-ABORT-ON-SCALE · 改缩放后关闭 COSMIC Settings SIGABRT（open，环境）

- **归属** 上游 `cosmic-settings`（Aunix 26.05 镜像），关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ④。
- **复现** Aunix-D04 在 COSMIC Settings 改显示缩放 100%→150%→100% 后关闭 Settings 进程，进程 SIGABRT 并转储 core；缩放本身生效。
- **关闭条件** 镜像升级后同操作不再崩溃，或上游问题号登记并注明不影响缩放生效。

<a id="os107-dev-profile-av-toolchain"></a>

## OS107-DEV-PROFILE-AV-TOOLCHAIN · 开发配置不足以直接跑 AV（open）

- **归属** auto-os `profiles/dev.nix` 与 AV 交付，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ⑤、首败 1/2。
- **复现** 开发配置 `79fjrjax…` 只有 `rustc/cargo/zig/git`：合并后端首次编译依次报 `linker cc not found`、`ar not found`、`openssl-sys` 构建失败、缺 `grammars/auto-source.at`；镜像自带与 H2/H3 交付的 `auto` 无 ACE 执行器（`ace.host/executor-unregistered`）；`auto run` 需要包索引检出。OS-107 以用户级 `cc`/`ar` 垫片、交入 OpenSSL、源包、交叉构建 `auto c493429a…` 与索引检出绕过，未改系统配置。
- **r6 补充（2026-12-22）** 以当前源交叉构建 `auto`（`auto-man@f990b4c`，默认特性含 `ace-candidate`）与 `auto-ui-tool`（`auto-ui@9263a5d1f`）后执行器就位，首次编译 2 分 12 秒跑通；仍需绕过三处：`auto-man/crates/auto/build.rs` 按宿主 cfg 输出 MSVC 专用 `/STACK`、交叉构建的 `auto-ui-tool` 内嵌构建机绝对路径（须 `AUTO_WEB_ROOT`/`AUTO_LANG_ROOT`）、索引需 `devices.at`；另外 AV 交付仍需用户级 `cc`/`ar` 垫片与 OpenSSL 头。
- **关闭条件** 开发配置（或 AV 交付包）自带含 ACE 执行器的 `auto`、链接器/ar、OpenSSL 开发件与完整源 SDK，`auto run -r av` 在干净开发配置一次跑通。

<a id="os107-notes-av-saved-label"></a>

## OS107-NOTES-AV-SAVED-LABEL · AV Notes RQ 窗未保存草稿显示「Saved」标签（open，观察）

- **归属** `auto-notes@380ee25` AV 状态标签，关联 [OS-107](archive/107-m3-counter-installed-matrix.md)。
- **复现** AV RQ 窗正文有未保存改动时，标签仍读 `Saved`（截图 `avnrq-06`）；AV 独立窗与 A2R 固定版正确显示未保存状态（`avn-08`）。
- **关闭条件** AV 版标签随脏态变化，与 A2R 一致。

<a id="os107-notes-attachment-unverified"></a>

## OS107-NOTES-ATTACHMENT-UNVERIFIED · Notes 附件在安装态与 AV 格未验（closed，四格各一例）

- **归属** OS-107 验收范围，关联 [OS-107](archive/107-m3-counter-installed-matrix.md)。
- **现状** 安装态 `services=[]`，后端编入 ELF，无 HTTP 资源端点（`/api/assets/*` 404），Quick card 只有 Refresh；AV 格未做。附件上传与哈希读回无入口可测，未计入通过。
- **补验（2026-12-22）** 四格各一例：A2R 独立窗、A2R RQ（安装态数据根）、AV 独立窗、AV RQ（开发默认数据根）。上传统一经同源独立 Notes HTTP 后端针对该格数据根执行（201，`raw` 200，SHA-256 `8e7c1dab…` 服务重启前后一致，笔记修订不变，停止后端口清退），再在该格窗口 Quick card 读到附件行。关闭。
- **口径** 界面内上传入口缺失由 `OS107-NOTES-ATTACHMENT-NO-UI-ENTRY` 持有；本条关闭只表示「上传后读回正确」在四格有证据。

<a id="os107-notes-attachment-no-ui-entry"></a>

## OS107-NOTES-ATTACHMENT-NO-UI-ENTRY · Notes 界面无附件上传入口（open，观察）

- **归属** `auto-notes` 前端，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ⑧。
- **复现** A2R 与 AV 四格的 Quick card 只有 Refresh，附件行只有下载链接；AV 合并拓扑为 in-process、零 TCP，没有任何上传通道。本案的上传只能停会话后经独立 HTTP 后端写入数据根。
- **关闭条件** 产品定义附件来源（界面选择或系统入口）并在四格可达；若产品裁定 Notes 不提供上传，则改写 §6 的附件验收到只含读回。

<a id="os107-notes-asset-orphan-on-conflict"></a>

## OS107-NOTES-ASSET-ORPHAN-ON-CONFLICT · 附件上传幂等冲突后留下孤儿对象（open，观察）

- **归属** `auto-notes` 资源服务，关联 [OS-107](archive/107-m3-counter-installed-matrix.md) 观察 ⑩。
- **复现** 安装态数据根：同 `operation_id` 同内容重放不产生重复行；同 `operation_id` 不同内容得 409 `request_conflict`，但 `assets/objects` 留下一个 18 B 对象（`63b17ae0…`）与暂存文件。
- **关闭条件** 冲突拒绝路径回滚已落盘对象与暂存文件，或证明由既定清扫回收；补一条负控用例。

<a id="os107-auto-man-stack-flag-host-cfg"></a>

## OS107-AUTO-MAN-STACK-FLAG-HOST-CFG · auto-man 的 build.rs 按宿主 cfg 输出 MSVC 专用 /STACK（open）

- **归属** `auto-man/crates/auto/build.rs`，关联 [OS-107](archive/107-m3-counter-installed-matrix.md)。
- **复现** 从 Windows 主机交叉构建 Linux `auto`：`#[cfg(all(target_os = "windows", target_env = "msvc"))]` 在构建脚本里取的是宿主 cfg，向 Linux 链接行输出 `/STACK:67108864`，zig 链接报 `unrecognized file extension`。OS-107 以链接包装器丢弃该参数绕过，未改 auto-man 源。
- **关闭条件** 构建脚本改读 `CARGO_CFG_TARGET_OS`/`CARGO_CFG_TARGET_ENV`，Windows 主机交叉构建 Linux `auto` 无需包装。

<a id="os107-ui-desktop-preexisting-failing-test"></a>

## OS107-UI-DESKTOP-PREEXISTING-FAILING-TEST · ui-desktop 测试二进制既有 1 项失败（open）

- **归属** auto-os `host/desktop`，关联 [OS-107](archive/107-m3-counter-installed-matrix.md)。
- **复现** Windows 主机 `cargo test -p os-desktop --bin ui-desktop`：45 过 1 败，败项 `entry_migration::tests::v04_registry_discovery_excludes_kanban_even_with_sibling_repo`；在未含本案改动的 `5503433` 上同样失败，疑与本机 sibling 仓布局有关。
- **关闭条件** 用例对 sibling 仓布局免疫或改为显式夹具，同命令全绿。

## EXPLORER-010-VUE · Vue 生成器未解析下载组件引用的后端类型（open）

- **归属** AutoUI 的 Vue 包生成，关联 [Explorer PLAN-010](https://github.com/auto-stack/auto-explorer/blob/main/docs/plans/archive/010-quick-filters-preview.md) 与 Explorer-007。Windows x64，AutoGet `0b49579`，debug auto-ui-tool SHA-256 `13e77f3a210671b408ca428909fba1f975e190958431bd04fd726eaaf7bdacc6`。
- **复现** 在独立 Explorer 根目录执行 `auto-ui-tool gen-vue .`。原版 `851199c` 与本次实现 `c5fa198` 都报 `source.module-missing: module fpack::fp_download_list: unknown module back.api`。组件使用 `back.api: FpTaskView`，检查 Vue 入口预处理及外部组件依赖收集、后端契约装配顺序。ACE 桌面入口未见此错误。
- **关闭条件** 保留 AutoGet 真实依赖及类型，原应用成功生成、运行 Vue。验证目录筛选、多选和预览，复跑下载组件与桌面入口。

## EXPLORER-010-ACE · 文件操作首次回放偶发未见重命名结果（open）

- **归属** auto-explorer 测试和 ACE 调试态启动。与 [Explorer PLAN-010](https://github.com/auto-stack/auto-explorer/blob/main/docs/plans/archive/010-quick-filters-preview.md) 同一环境。
- **复现** 在 Windows、合并后端和独立缓存下运行 `python -B tests/ace_acceptance.py -v --durations=4`。筛选消息已预热，文件操作消息首次运行时 test_02 在 20.766 s 未见 `dst_dir/note_renamed.txt`。同版单测重放和全套热缓存复跑均通过，首败原因未确定。
- **关闭条件** 在独立冷、热缓存分别复核脚本消息和异步响应顺序。保留失败时的事件和隔离文件树，确认复制、重命名、移动和重启回读的原断言稳定通过。

## EXPLORER-012-ACE · 测试宿主 `script_settled` 间歇不收敛与 `SendInput` 共享桌面丢键（open）

- **归属** AutoUI `--internal-vm-exec-ace` 验证脚本结算与测试宿主。关联 Explorer [PLAN-012 归档](https://github.com/auto-stack/auto-explorer/blob/920a8d1bdc996839f742e82ccbe11697456e62bb/docs/plans/archive/012-explorer-layout.md) 与[独立复审](https://github.com/auto-stack/auto-explorer/blob/920a8d1bdc996839f742e82ccbe11697456e62bb/docs/reviews/plan-012.md)。debug `auto-ui-tool.exe` SHA-256 `13e77f3a210671b408ca428909fBA1F975E190958431BD04FD726EAAF7BDACC6`（以复审文档记录的小写 hex 为准），auto-ui `9263a5d`、auto-lang `6766cd8`。
- **复现与事实** 在 Windows x64 对 `test_quick_filters.py` 的 `test_selection_over_window`（123 项、`hold_ms=8100`、条件未改）在源绑定 FAST-HIT 缓存上多次运行出现 `deadline reached (script_settled=false)`，但 5 个目标 handler 均 `Ok` 结算且保留证据里全部功能断言值正确。未改动基线 `auto-explorer@cf8fc0d` 正式套件 4 跑 1 过 3 败，候选同样间歇失败（偶发整套 3/3 通过）；单独 A/B 显示两边 `InvertSel` 约 5.1–5.6s 已结算而 `script_settled` 后续仍偶发不收敛。放宽诊断 `hold_ms=16000` 回放两边原断言全过。另在共享桌面并发其他窗口测试时，`SendInput` 偶发出现返回值=2 但键盘事件未进入本窗口应用分发（Explorer 布局套件单跑与复跑均通过）。Explorer 侧不改正式测试 `hold_ms` 掩盖该现象。
- **关闭条件** 定位 `script_settled` 中阻塞的子条件（`http_pending` / `consumed_events` 计数 / 在途定时 Tick）并在宿主侧修复收敛；在不改 `test_quick_filters.py` 原样本与 `hold_ms=8100` 的前提下连续 3 轮正式套件 3/3 通过；共享桌面并发窗口测试下 `SendInput` 用例稳定投递或提供隔离输入车道。

## EXPLORER-013-SENDINPUT · 产品双面板物理 Win32 SendInput 车道待空闲会话补测（open）

- **归属** Explorer 验证宿主共享桌面输入与窗口焦点，关联 [PLAN-013 归档](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/plans/archive/013-dual-pane.md)、[独立复审](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/reviews/plan-013.md) 与[交付报告](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/reports/plan-013.md)。debug `auto-ui-tool.exe` SHA-256 `3b63eeaca156948cd772c581750c369ff3216fb68a6c835c46598ec1d8a7df4b`。
- **现状** AC-02 由宿主输入车道（`autoui_keyboard` Tab 走 `key_bindings` → `ActionTarget::Event`、`autoui_action` VNode `press`）实测通过；物理 Win32 `SendInput` 产品用例 `test_ac01_ac02_real_tab_click_sendinput_physical` 默认 opt-in 关闭并显式跳过（`skipped` 未计入通过）。本项执行窗口内机器长时间 `LockApp` 锁屏，解锁后用户即在前台使用其他应用且 DPI 由 200% 变 125%，按 ROADMAP 空闲时段规则未执行物理注入。锁定前探针 `real_ev.json`/`real4_ev.json` 仅为 `probe/pane_probe.at` 宿主能力证据，非产品 `app.at` 实测。
- **复现/补测方式** 在解锁且用户离座空闲的 Windows 会话（避免抢占活跃前台），设置 `PLAN013_RUN_PHYSICAL_SENDINPUT=1` 后先 `python -B tests/test_dual_pane.py --prepare`，再运行 `python -B tests/test_dual_pane.py -v RealWindowInputTests.test_ac01_ac02_real_tab_click_sendinput_physical`（当前源码提交 `4ba66f4`，后续以当时归档后 `main` 为准并记录实际提交）。若固定逻辑坐标命中偏移须先校准坐标再跑。
- **关闭条件** 在解锁空闲会话以 `PLAN013_RUN_PHYSICAL_SENDINPUT=1` 连续 3 轮物理用例通过（Tab、R/L 点击切侧与选中、搜索框输入聚焦、输入态 `Ctrl+D`/`Ctrl+M` 零跨栏传输、含清理墙钟 ≤10s 且 `lazy_compiles=0`），结果回填本债与 Explorer 报告。

## EXPLORER-013-A2R · Linux ARM64 A2R 冲突三选真窗落盘与跳过保源未实测（open，平台环境缺口）

- **归属** A2R 宿主车道与 Explorer VM 冲突分支，关联 [PLAN-013 归档](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/plans/archive/013-dual-pane.md) AC-04 与[交付报告](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/reports/plan-013.md) §4。
- **现状** AC-04 的 A2R 跳过、保留两者（`keepboth`）与明确覆盖在真窗上的落盘及跳过保源哈希**未实测、不计通过**（本机无 Linux ARM64 A2R 工具/就绪包，Windows legacy A2R 已退役）。已覆盖证据限于 `src/front/plan013_pure_probe.at` 直接调用生产纯函数 `conflict_decision`/`keepboth_candidate` 的探针结果与 `PasteLoop`/`PasteOne`/`PasteConflictResolve` 静态代码核对（含 `keepboth` 候选全占用补计 `paste_failed` 修复，VM 分支未真窗运行）。独立复审在 AC-06「记录复核证据与缺口」口径下判非阻断边界；若交付负责人将 A2R 真窗落盘视为不可豁免硬门，须先补环境实测或走正式范围修订决策，不得补写为已通过。
- **关闭条件** 在具备 Linux ARM64 A2R 工具与包的宿主上以归档后 Explorer 版本真窗验证跳过（目标旧文件哈希不变、源不变）、保留两者（`a (2).txt`/`a (12).txt` 落盘与 `.env (2)` 命名）、明确覆盖（新内容落盘）及同路径/自嵌先于冲突弹窗拦截，且全部用例墙钟与结果记入补测报告；或经用户正式范围决策更新 AC-04 文本。

## EXPLORER-013-BATCH-E2E · 产品 UI 500 项全队列端到端与提交中途异步竞态验证补强（open）

- **归属** Explorer 验证与后续 PLAN-016 后台任务衔接，关联 [PLAN-013 归档](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/plans/archive/013-dual-pane.md) 与[交付报告](https://github.com/auto-stack/auto-explorer/blob/4ba66f4c827f09533b6d9b68c3025933aa05451d/docs/reports/plan-013.md) §4。
- **现状** 501 拒绝与 500 放行边界由 `sel_count` 标量 fixture 注入直接验证 `CopyToOtherPane` 守卫分支（500 时传 1 个焦点项）；500 个真实文件落盘由 `plan013_batch_probe.at` 按 ≤80 项分块调后端 `fs_transfer_batch` 验证 `done=500 failed=0`（前端产品 `StartJob` 内同样采用 80 项分块 + `json.stringify` 聚合，但产品全 500 队列未经真实 UI `sel_paths` 端到端跑完）。另 ACE 非 VM `StartJob` 单次 handler 同步跑完所有分块，提交后切目录/收起干扰在本车道于批次完成后注入（固定 `fixed_target` 代码层跨 `.wait` 捕获已核对），未做执行中途异步干扰实测。
- **关闭条件** 在解释器 `SelectAll`/队列构建耗时显著降低或具备宿主并发输入测试通道后，补产品真实 500 条 `sel_paths` 经 `CopyToOtherPane`/`StartJob` 全落盘核对，以及任务执行中途焦点切换/导航到 X/收起双栏仍只写原目标 R 且 X 零写入的动态验证，单用例墙钟满足当时测试纪律（PLAN-016 后台任务接口落地时可合并补测）。

<a id="os105-after-m8"></a>

## OS105-AFTER-M8 · 非首发产品 89 行移交（开放，M8 完成后处理）

**2026-12-22 用户裁定**　24 个非首发入口（两条 Jade 合计一个产品）在 M8 实现完成后再由各产品仓规划和执行。保留失败 6、阻塞 1、未验 82，未验含 21 × 3 种窗口组合、10 项 AV 独立窗子集及原范围外 9 项。它们不进入 M3、M3.5 或 M8 的完成条件，不预先验收、抹除失败或改为通过。首发三款 9 行和 S5b-K 分别见 [联合排期](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#spark)。

**复现与来源**　[OS-105 报告](../reports/plan-105.md) 和 [原始 JSON](../reports/plan-105-spark-ledger.json) 的 Git blob 为本文下表的依据。JSON blob 为 `b6a1d11db7e09f42cf1a246332385ba399378057`，绑定 auto-os `09a90ca8188110ce11389f715ca0488a2a4f85bb`。从 1 开始枚举 `rows`，取 `batch != "首发"` 且 `status != "已验"`。每格写原序号和原状态，横线表示本表未收录。以 backend、window 字段区分 AV-RQ 和 A2R-RQ，按原 scenario、reason、recheck、来源和版本复查。与 [OS-102 r09](archive/102-m35-aunix-wayland-acceptance.md) 的 W3b 48 键分开计量。

| 入口 | 责任仓 | AV 独立 | AV RQ | A2R 独立 | A2R RQ | 原生 | M8 完成后优先核实 |
|---|---|---|---|---|---|---|---|
| 011-calculator | auto-calc | — | 3 未验 | 4 未验 | 5 未验 | — | 算式、除零及恢复 |
| 012-clock | auto-clock | 6 失败 | 8 未验 | 9 未验 | 10 未验 | — | 旧 engine / states 断言，按 package 与 package_states 复核 |
| 013-todo | auto-todo | — | 13 未验 | 14 未验 | 15 未验 | — | 待办增删、状态与重开 |
| 014-weather | auto-weather | 16 未验 | 18 未验 | 19 未验 | 20 未验 | — | 实网地理编码跳过，补并发搜索、断网与重试 |
| 016-calendar | auto-calendar | 25 失败 | 26 未验 | 27 未验 | 28 未验 | — | 更新标题未变及 ListIndex，先对照 37d88a34 |
| 017-chat | auto-chat | 29 未验 | 31 未验 | 32 未验 | 33 未验 | — | 补实际收发、断线提示与重连去重 |
| 018-book-reader | auto-reader | 34 未验 | 36 未验 | 37 未验 | 38 未验 | — | 补导入、搜索、翻页、重开与坏文件 |
| 020-music-player | auto-music | 39 失败 | 41 未验 | 42 未验 | 43 未验 | — | libmpv 引擎未创建，核真实播放、切歌及设备恢复 |
| 023-realworld | auto-blog | 44 未验 | 46 未验 | 47 未验 | 48 未验 | — | 补草稿提交失败与恢复 |
| 024-charts | auto-charts | 49 失败 | 51 未验 | 52 未验 | 53 未验 | — | 切图时子实例卸载后仍收到旧事件，核上游 b3069350 |
| 025-sys-monitor | auto-monitor | 54 未验 | 56 未验 | 57 未验 | 58 未验 | — | 补拒绝态及关窗停止采样 |
| 026-database | auto-database | 59 未验 | 61 未验 | 62 未验 | 63 未验 | — | 先核只读合同与写入、事务回滚要求的冲突，保留拒写验证 |
| 029-photo-gallery | auto-photos | — | 83 未验 | 84 未验 | 85 未验 | — | 相册场景、拒绝与恢复 |
| 030-video-player | auto-video | 86 失败 | 88 未验 | 89 未验 | 90 未验 | — | 无引擎或时长为零，核首帧、定位、坏流与释放 |
| 031-paint | auto-paint | 91 未验 | 93 未验 | 94 未验 | 95 未验 | — | 补导出只读失败后画布保留 |
| 036-tetris | auto-tetris | 96 未验 | 98 未验 | 99 未验 | 100 未验 | — | 补显式暂停恢复和重开 |
| 037-klondike | auto-solitaire | 101 未验 | 103 未验 | 104 未验 | 105 未验 | — | 补有效移牌、非法移动及新局 |
| 038-minesweeper | auto-minesweeper | — | 108 未验 | 109 未验 | 110 未验 | — | 扫雷完整交互与重开 |
| 039-syslog | auto-os | 111 未验 | 113 未验 | 114 未验 | 115 未验 | — | 补真实宿主注入、关窗停采及重开回读 |
| auto-get | auto-get | 116 失败 | 118 未验 | 119 未验 | 120 未验 | — | c04 预生成 api.ts 与子模块相对依赖 |
| auto-musk | auto-musk | 121 未验 | 122 未验 | 123 未验 | 124 未验 | — | 补源码检出，锁定服务版本后验失联恢复 |
| auto-scape | auto-scape | — | — | — | — | 125 未验 | 单列原生进程、本地页导航、坏地址及进程回收 |
| jade-edit | auto-jade | 130 未验 | 131 未验 | 132 未验 | 133 未验 | — | 入口已改到 auto-jade，结合编辑器版本核保存与只读恢复 |
| jade-garden | auto-down | 134 阻塞 | 136 未验 | 137 未验 | 138 未验 | — | 离线缺 serde_yaml，按锁准备后端与 JADE_GARDEN_DAEMON_BIN |

**接收与关闭条件**　M8 完成后由 auto-os 清单负责人对比当前支持范围、仓名、包、服务与锁，向产品仓分派并登记实际计划号。先用 Calculator、Todo、Photo Gallery、Minesweeper 的 12 格核共用入口，再按依赖补批次。各仓先复现历史失败或缺件，复核相应版本，按真实业务、拒绝、恢复和退出逐格交证。关闭须可追到原 89 行与新版本的重验通过或有据的范围调整，保留首败和重放。无后续证据保持开放。

<a id="os108-c05-explorer-term-handoff"></a>

## OS108-C05-EXPLORER-TERM-HANDOFF · Launcher → Explorer → AutoTerm 目录参数链未落地（closed，2026-12-22 Phase 2）

- **归属** `auto-explorer`（文件关联/指定目录移交）与交接项 C05-A，关联 [OS-108](archive/108-m3-release-candidate-freeze.md) §6 与 T-01 上游差额 ①。候选 `d06-r02`，Explorer 包源 `90b67024…`（`auto-explorer@b88dcdd`）、Term 包源 `629ffe73…`（`auto-term@485e7fa`）。
- **复现** 安装机 `r02`：Explorer 独立窗可开并列出主目录；`auto-explorer@b88dcdd` 源码无终端关联/指定目录移交实现，Launcher 安装目录（6 项）与 `ui-desktop --launch-installed` 均只拉起单应用，无法从 Explorer 向 AutoTerm 传中文/空格目录，C05-A 的 `pwd`/`stty`/`proof.txt`/exit 37 链条在本候选无路径可测。
- **关闭条件** Explorer 提供"在终端打开/指定目录移交"并在安装机经真实关联传中文与空格目录，复核 `pwd`/`stty`/写入 `proof.txt`/Explorer 读回/中断/退出 37/缺库/重开与回收（C05-A）。
- **关闭记录（2026-12-22，候选 `d06-r03`）** Explorer `dc4605ad…` 右键菜单「在终端打开」经 `ui-desktop --launch-installed term … -- --cwd <dir>` 传目录，AutoTerm `e9f63d0e…` 的默认 shell 分支尊重 `--cwd`；r03 安装机上普通用户从 Launcher 启动 Explorer，在 `/home/d06test/测试 目录` 打开 AutoTerm，`pwd` 与 `cat proof.txt` 结果正确（计划 §9 Phase 2）。C05-A 其余项（`stty`、中断、退出 37、缺库、重开与回收）仍归 [OS-109](archive/109-m3-installed-system-acceptance.md)。Explorer 主线并入一事见 `OS108-EXPLORER-A2R-EMITTER-GAPS`。

<a id="os108-handoff-os109-open-items"></a>

## OS108-HANDOFF-OS109-OPEN-ITEMS · 集中验收交接项中用户级业务待 OS-109（closed 2026-12-23，未决项已归口 OS109-HANDOFF-OPEN-ITEMS 并具名转交 PLAN-1419）

- **归属** [OS-109](archive/109-m3-installed-system-acceptance.md)（J02）与交接项 D05-A/C04-A/C06-A/C07-A/B09-A，关联 [OS-108](archive/108-m3-release-candidate-freeze.md) §6/§9 T-02。
- **现状** D06 冻结候选（Phase 2 后为 `d06-r03`）完成安装态身份/菜单/启动/RQ 回位/config 后端等候选身份验证与路线图 W4 两条退出流程；D05-A 的 profile 安装/更新/卸载基本路径已走通，但 V-05（关窗后任务继续、缺源重登对账）与 V-07（热键不变）未执行；C04-A 的文件关联/中文目录/205 项比对/冲突取消/下载与缺服务/目录移交、C06-A 的增删刷新/二次聚焦/迟到回执/双用户重登/卸载失效、C07-A 的双根隔离/故障/系统生效与重启持久化、B09-A 的 RQ 媒体窗/`libmpv` H3 闭包/Video 端到端均为 OS-109 待核，未在 OS-108 执行，不得记为通过。
- **关闭条件** OS-109 按冻结记录 `docs/reports/plan-108-freeze.json`（候选 `d06-r03`）逐项签收，或由 OS-109 范围裁定并同步交接表。
- **OS-109 签收进度（2026-12-23，同版 `d06-r03` 空盘重装）**　已核：D05-A V-04（profile 安装/更新/卸载）、V-05（分离任务后台完成、崩溃后 `interrupted` 与重试）、V-07（菜单与命令同入口，菜单集合不变）、V-08（宿主桥同一 `task_id`，只读主体与错 schema 拒绝）；C03-A 中文预编辑/取消/提交、保存、搜索命中与无命中、两窗口重开回读；C05-A 目录参数链（`pwd`/`stty`/写出文件/Ctrl-C/`exit 37`/无残留）；B09-A 的 Counter 两窗口真实指针命中。**仍开放**：C07-A 首败见 `OS109-CONFIG-FRESH-USER-NO-DEFAULTS`；C04-A 的 205 项比对、冲突取消、链接保护、下载与缺服务、目录移交；C06-A 的二次聚焦、迟到回执、双用户重登、卸载失效；C03-A 附件/冲突拒写/写失败重试；B09-A 缩放与媒体。逐项见 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 T-02。
- **关闭记录（2026-12-23，OS-109 归档）** OS-109 经 `d06-r05` 重冻复验与八批补做收口（C07-A 原首败已闭环；B09-A 两档缩放、C04-A 符号链接删除保护/同名拒绝/重命名/受控下载与缺下载服务/205 项逐个比对与自身嵌套拒绝、AutoTerm/Notes/Launcher/设置 RQ 窗业务均已实测通过）。按 2026-12-23 用户具名裁定，所有剩余未验、本机不可测、契约/缺陷阻断与新记债项统一归口 `OS109-HANDOFF-OPEN-ITEMS` 并具名转交 PLAN-1419（均保持未验/受阻/开放，未记通过）。

<a id="os108-launcher-api-comment"></a>

## OS108-LAUNCHER-API-COMMENT · Launcher `src/back/api.at` 首屏注释列数与实现不符（open，低）

- **归属** `auto-launcher` 产品源，关联 [OS-108](archive/108-m3-release-candidate-freeze.md) 复审 F-2。
- **复现** `src/back/api.at` 第 5 行注释写"每行 `id\ttitle\texec`"；实现与 `src/front/app.at` 按 5 列 `id\tmode\tlauncher\tpackages_root\trelease` 解析，安装机实测列出 6 项并可启动。注释不影响功能；冻结候选包源 `ab7ea70d…` 含该注释，本批不改以免改变包身份。
- **关闭条件** 随下次 Launcher 改动更正注释并重出包（届时按冻结流程重冻）。

<a id="os108-iso-build-env-wsl"></a>

## OS108-ISO-BUILD-ENV-WSL · ISO 构建环境留在 WSL（open，观察）

- **归属** 发行处理人与用户环境决策，关联 [OS-108](archive/108-m3-release-candidate-freeze.md) 现场注记。
- **现状** 两代 ISO 均在 WSL Ubuntu-22.04（Nix 2.35.3）构建；用户提出是否迁到 Spark Linux/独立 x86-64 宿主隔离构建环境，尚未裁定；WSL 虚拟盘占 E: 空间。不阻断 D06 冻结。
- **关闭条件** 用户裁定是否建立独立 Linux x86-64 构建宿主并迁移 ISO 构建；若迁移，在下个发版计划按新宿主复建并重冻。

<a id="os108-d06-exit-flows-blocked"></a>

## OS108-D06-EXIT-FLOWS-BLOCKED · D06 退出判断两条跨应用流程未完成（closed，2026-12-22 Phase 2）

- **归属** OS-108 / auto-explorer / auto-term / auto-man（软件管理 x86-64），关联 [OS-108](108-m3-release-candidate-freeze.md) 与 [路线图 W4 退出判断](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-4)。
- **复现** r02 候选安装机：① Launcher 可启动 Explorer，但 `auto-explorer@b88dcdd` 无"在终端打开/指定目录移交"实现、AutoTerm 无起始目录参数，无法完成「从 Launcher 启动 Explorer，在所选目录打开 AutoTerm 并核对文件结果」；② 镜像内软件管理仅只读 `autonix-software`（`list`/`show`，`writable_install_supported=false`），`auto`/`auto-man-install-ui` ABSENT，Man-007 交付的 `auto-man-install-ui` 仅 Spark ARM64 包，D05-A 的 V-04/05/07/08（用户 profile 安装/更新/卸载、预装只读、同一任务、崩溃重登、重试、旧代数据保护）未执行。
- **影响** 路线图要求两条流程在 OS-108 冻结前用普通用户完成；无替代场景与审批依据前 AC-02 未满足，T-06 归档暂停（冻结候选 `d06-r02` 与三棵专树合并保留，未归档、未清理）。
- **关闭条件** 用户裁定（2026-12-22）选 (a)「按路线图补齐后重走冻结」：在 Spark 开新计划补齐 Explorer→AutoTerm 指定目录链与 x86-64 软件管理客户端，重打包/重建 ISO/重装完成两条流程后重走冻结与复审（保留 `d06-r02` 候选、合并代码与 `plan-artifacts/plan-108`；OS-108 保持 executing，T-06 暂停）。
- **关闭记录（2026-12-22）** 用户随后裁定「不用新计划，直接在当前计划里添加新的 Phase」：Phase 2（T-07/T-08/T-09）在 r03 安装机上以普通用户完成两条流程——流程 1 经 GUI 全链闭合；流程 2 经命令行入口 `autonix-install`（与菜单同一包装）与 HTTP 宿主桥完成安装/更新/卸载、预装项只读与拒绝项。重走冻结（候选 `d06-r03`，auto-os `4bc8ea2`）、门禁 rc=0、反控 10/10。**范围注记**：图形界面点选安装未实现（见 `OS108-INSTALL-UI-STATIC-GUI`），D05-A V-05/V-07 未执行（归 `OS108-HANDOFF-OS109-OPEN-ITEMS`），Explorer 主线因 `OS108-EXPLORER-A2R-EMITTER-GAPS` 暂不并入「在终端打开」，候选以 r03 的源提交为准。

<a id="os108-explorer-a2r-emitter-gaps"></a>

## OS108-EXPLORER-A2R-EMITTER-GAPS · PLAN-013 后的 Explorer 主线打不出 Aunix A2R 包；rust-ui 发射器与 A2R 运行时缺口（open）

- **2026-12-23 排期（仍开放）**　[UI-287](../../../auto-ui/docs/reports/plan-287.md) 已提供离线修复。由 [OS-112](archive/112-m35-spark-arm64-joint-revalidation.md) 核新候选 ARM64 业务，Win 在 [1420](../../../auto-lang/docs/plans/1420-m35-joint-milestone-signoff.md) 核 x86-64 差额，保留 D06 历史版本。

- **归属** `auto-ui`（rust-ui 发射器 `crates/auto-ui-compiler/src/ui_gen/rust.rs` 与 A2R 运行时），按用户裁定（2026-12-22）**在 auto-ui 立计划处理，不在 auto-lang**；关联 [OS-108](archive/108-m3-release-candidate-freeze.md) §9 T-06、[PLAN-013](../../../auto-explorer/docs/plans/archive/013-dual-pane.md) 与 `OS108-HANDOFF-OS109-OPEN-ITEMS`。
- **复现** `auto-explorer` 主线 `0b3152a`（已含 PLAN-013）用 `auto-ui@9263a5d1` 的 `emit-aunix-a2r-app`（`rust-ui` 发射器）打包 `explorer`：① `src/front/plan013_pure_probe.at`、`plan013_batch_probe.at` 各是一个 `widget App`，与主应用合并进同一 crate，183 个编译错误；② `json.stringify(...)` 在 A2R 运行时不存在（发射器只支持 `json.encode`）；③ `json.parse` 结果的动态字段直接比较/传参（`chunk.total >= 0`、`format_size(chunk.total)`）发射成 `String`；④ 窗格 `col` 上的 `onfocus` 被 A2R 以"事件不在已识别词表"拒绝；⑤ 地址栏/分栏输入框的事件绑定发射出 `on_change` 类型不匹配与 `String: From<i32>`（未定位到源行）。PLAN-013 仅在开发态 `auto-ui-tool` 验证，未出过 A2R 包。
- **影响** `auto-explorer` 主线自 PLAN-013 起无法产出 Aunix 发行二进制；D06 冻结候选 `d06-r03` 的 Explorer 包（ELF `fa4f8266b371…`）源为 `dc4605ad…`（基于 013 之前的 `b88dcdd`，标签 `os-108-explorer-r03-source`），主线上的「在终端打开」与 013 双窗格均未进入发行候选。
- **现场保留** `auto-explorer` 分支 `codex/os-108-explorer`（未并入）：`9601bfe`「在终端打开」已 rebase 到 013 后的主线（三处窗格右键菜单各加一项）；`981ea23` 把两个探针应用挪到 `tests/probes/` 并改 `tests/test_dual_pane.py` 路径；`886dabe` 是**未完成的迁就性改写**（`json.encode`、`chunk.total.to_int()`、删除三处 `onfocus`，后者会丢窗格焦点跟随），仅供参考，不得直接合并。
- **关闭条件** auto-ui 计划补齐上述发射器/运行时缺口（探针应用不并入入口 crate、`json.stringify`、动态字段的数值用途、`col` 的 `onfocus`、输入框事件绑定），PLAN-013 的源码不改写即可出包；随后把「在终端打开」并入 Explorer 主线、重出包、在安装机复验流程 1（含右窗格），并按冻结流程重冻。

<a id="os108-install-ui-static-gui"></a>

## OS108-INSTALL-UI-STATIC-GUI · 软件管理图形界面仍是静态视图，点选安装/卸载未实现（open）

- **归属** `auto-man` `crates/auto-man-install-ui`（Man-007 交付范围），关联 [OS-108](archive/108-m3-release-candidate-freeze.md) §9 Phase 2 T-08 口径注记与 [OS-109](archive/109-m3-installed-system-acceptance.md) D05-A。
- **现状** D06 候选内的软件管理入口是命令行 `autonix-install`（桌面菜单「软件」以终端方式打开其 `catalog`）与 HTTP 宿主桥 `auto-install-ui-host`（`:17851`）。`apps/install-ui` 的界面只改按钮状态文本，不调用宿主桥，图形点选安装/更新/卸载未实现；路线图流程 2 在本候选由命令行 + 宿主桥完成。
- **关闭条件** 图形界面接上宿主桥的 `plan/submit/run/tasks`，普通用户在安装机仅用鼠标完成安装、更新、卸载并看到任务终态；菜单入口改为该界面。

<a id="os108-term-title-launcher"></a>

## OS108-TERM-TITLE-LAUNCHER · 经 Launcher→Explorer 拉起的 AutoTerm 窗口标题显示「启动器」（open，低）

- **归属** `auto-term` / `auto-ui` 狗宿主窗口标题来源，关联 [OS-108](archive/108-m3-release-candidate-freeze.md) §9 Phase 2 观察 ②。
- **现状** r03 安装机上，AutoTerm 由「启动器→Explorer→在终端打开」链拉起时窗口标题为「启动器」（疑似继承上游应用标题）；由菜单直接启动时标题正常。仅标题，cwd 与终端功能正常。
- **关闭条件** AutoTerm 窗口标题取自身应用名，不随拉起方变化；随下次 AutoTerm/宿主改动修正并在安装机复核。

<a id="os109-config-fresh-user-no-defaults"></a>

## OS109-CONFIG-FRESH-USER-NO-DEFAULTS · 空白安装的新用户没有设置模块的 `config.at`，设置应用读不到也存不了（closed 2026-12-23）

- **归属** `auto-os-config`（Config-018 交付范围）与发行包 `auto-os-config` 的安装段，关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 T-02 首败、交接项 C07-A。
- **复现** `d06-r03` 空盘安装、普通用户首登后启动「系统设置」（`ui-desktop --launch-installed config`，两种窗口同）。后端 `auto-os-config-back-server`（autostart，`:17701`）`/api/health` 正常、`/api/modules` 列 9 模块；`GET /api/config/desktop|autoterm|ai-daemon|ai-client|auto-musk` 均返回 404 `could not read apps/desktop/config.at (/home/<user>/.config/autoos/apps/desktop/config.at): No such file or directory`（各自路径类推），集合模块返回 400 `is a collection, not a single file`。界面点「浅色」主题后面板变空并显示 `Save failed`。`~/.config/autoos/{apps,*.at}` 在空白安装中不存在，`share/autoos/packages/config` 不带默认 `config.at`。Config-018 的 V-01～04 在已有配置文件的开发机上通过，未覆盖新用户。
- **影响** 普通用户在全新安装上无法通过设置应用读写任何模块（C07-A 的切页编辑、复读、恢复、持久化均无法开始）；应用未误报成功。
- **关闭条件** 发行包为每个单文件模块提供默认 `config.at` 并在首读缺失时落盘（或后端以默认内容应答），集合模块有可读的空集合；在 D06 同版空盘安装机上以普通用户完成切页编辑、复读、重开与重启持久化后复核 C07-A。

- **关闭记录（2026-12-23）** 修复 auto-os-config [PLAN-020](../../../auto-os-config/docs/plans/archive/020-fresh-user-config-defaults.md)（`36ca54f` 默认模板回落 + `a94390e` 不要求 `Content-Type`——首败第二层：原生轨 `http.put` 不带该头，后端 415）。重冻为 `d06-r05`（[plan-109-freeze.json](../reports/plan-109-freeze.json)，门禁 rc=0），新空盘安装机 36/36 身份一致，普通用户在设置应用点主题保存成功、切页编辑成功、重开与重启后文件与接口读回一致。遗留的界面复读问题另记 `OS109-CONFIG-THEME-READBACK`。
<a id="os109-bare-rollback-hostname"></a>

## OS109-BARE-ROLLBACK-HOSTNAME · 裸 `nixos-rebuild switch --rollback` 在安装机上退出 1（open，低，沿 D02）

- **归属** `auto-os-distro` 安装后 flake 的属性名（`nixosConfigurations.autoos` 对主机名 `nixos`），关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 T-03 R01、发行仓 Distro-002 同名技术债。
- **复现** D06 空盘安装机：`sudo nixos-rebuild switch --rollback` → rc=1，`flake 'path:/etc/nixos' does not provide attribute 'nixosConfigurations."nixos"…'`；加 `--flake /etc/nixos#autoos` rc=0。`INSTALL.zh-CN.txt` L39 已写显式参数。
- **关闭条件** 安装器生成的 flake 同时暴露按主机名命名的属性（或安装说明/包装脚本固定带 `--flake …#autoos`），在安装机上裸命令 rc=0。

<a id="os109-handoff-open-items"></a>

## OS109-HANDOFF-OPEN-ITEMS · OS-109 具名转交 PLAN-1419 的未验/受阻交接项（open，2026-12-23 用户裁定）

- **归属** [OS-109](archive/109-m3-installed-system-acceptance.md)（J02，已归档）与 PLAN-1419；承接 `OS108-HANDOFF-OS109-OPEN-ITEMS` 的全部未决部分。
- **已通过范围（`d06-r03` 基线 + `d06-r05` 重冻复验 + 八批补做）** 11 个安装/恢复键（I01～05、U01、R01～03、F01～02）；D05-A V-04/05/07/08；C03-A 中文预编辑/取消/提交、保存、搜索、两窗重开及 Notes RQ 窗业务；C04-A 中文目录列出、「在终端打开」、符号链接删除保护、同名拒绝、空目录粘贴对照、关窗清退、重命名、受控下载与缺下载服务、205 项逐个比对与自身嵌套粘贴拒绝；C05-A 目录参数链与 AutoTerm RQ 窗业务；C06-A Launcher RQ 窗业务；C07-A 原首败已由 auto-os-config PLAN-020 修复并于 `d06-r05` 新空盘重验保存/切页/重开/重启持久化及 RQ 窗业务；B09-A Counter 两窗口指针命中/键盘与 200%/150% 两档缩放。
- **转交 PLAN-1419 的未决项（按 2026-12-23 用户裁定停止在 OS-109 补批，全部保持未验/受阻，不得记为通过）**：
  1. **本机不可测（无 SDK/工具链/视频设备/libmpv）**：B08-A 三套 PTY 测试套（`linux_pty`/`pty_lifecycle`/`autoterm-engine-ffi-tests`；安装机仅核同版 `libautoterm_core.so` 22 导出与 AutoTerm 实开 PTY，同版库复用口径，非测试套通过）；AV 开发配置运行；B09-A 视频设备与 `libmpv`。
  2. **契约待确认或产品缺陷阻断**：Explorer `--cwd`（`OS109-EXPLORER-CWD-IGNORED`）；Launcher 空目录与重复 ID（`OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT`）；二次激活开新实例（`OS109-SECOND-ACTIVATION-NEW-INSTANCE`）。
  3. **其余本机未执行或被现象阻断**：C03-A 的 Notes 两窗冲突拒写（受 `OS109-OBS` ⑬ 独立窗内容区空白阻断）、附件读回、写失败重试与服务缺失恢复；C06-A 的迟到回执、拒绝不入历史、双用户重登与卸载失效；C07-A 的双根/多 Store 隔离、备份与主写故障、系统生效其余子项与 Config 内 PTY（受 `OS109-OBS` ⑥ 控件重叠阻断）；C04-A 的 Explorer RQ 窗内业务；C05-A 的 AutoTerm 缺库拒绝。
  - 另两项 `d06-r05` 重验暴露的新设置缺陷（`OS109-CONFIG-THEME-READBACK`、`OS109-CONFIG-SYSTEM-INFO-EMPTY`）按同日裁定不出 `d06-r06`，一并记债转交 PLAN-1419 裁定。
- **关闭条件** 由 PLAN-1419 在联签阶段逐项处置（补验通过、缺陷修复后重验或出具具名范围例外），并同步交接表。

<a id="os109-launcher-list-ignores-packages-root"></a>

## OS109-LAUNCHER-LIST-IGNORES-PACKAGES-ROOT · 启动器的应用清单不随 `--packages-root` 变化（open，待确认契约）

- **归属** auto-launcher 清单来源与 `ui-desktop --launch-installed` 的 `--packages-root` 参数，关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 第七批；Launcher-005 V-01 的「空目录和重复 ID 有不同结果」。
- **复现** `d06-r05` 安装机：`--packages-root` 指向只含启动器一个包的目录，启动器列表仍是完整已装清单；指向把 `counter` 复制成两份的目录，列表无变化也无重复项；指向空目录则启动被拒（`package 'launcher' not found`）。证据 `c06-empty-02.png`、`c06-dup-01.png`。
- **关闭条件** 明确启动器清单的事实源（发行清单还是包目录）；若应以包目录为准则修复，若以发行清单为准则更正 Launcher-005 V-01 的验法，并在安装机上验出空目录与重复 ID 的不同结果。

<a id="os109-config-system-info-empty"></a>

## OS109-CONFIG-SYSTEM-INFO-EMPTY · 安装机上设置后端的系统信息全为空值（open）

- **归属** auto-os-config 后端 `system_info_json()`（`auto-os-config-back`），关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 第六批；Config-018 C07 的系统信息项。
- **复现** `d06-r05` 安装机、普通用户：`curl 127.0.0.1:17701/api/system-info` 返回 `os_version/kernel/hostname/cpu_name` 均 `n/a`、`cpu_cores: 0`、`memory_*: 0`、`disks: []`、`gpus: []`，只有 `os_name: linux` 与 `arch: x86_64` 有值；设置应用的 System Overview 页相应显示 `n/a`、`0 logical cores`、`0 / 0 MB free`。证据 `c07a/rq-lc-r05.txt`、`rqc-02.png`。
- **关闭条件** 定位采集在 NixOS 最小安装环境下失效的原因（依赖的外部命令缺失或读取路径不同），改为不依赖外部命令或补齐运行时依赖，并在安装机复验有真实值。
- **裁定（2026-12-23）** 维持开放记债，不在 OS-109 重出 `d06-r06`，具名转交 PLAN-1419 联签阶段裁定处置。

<a id="os109-rq-expand-closes-window"></a>

## OS109-RQ-EXPAND-CLOSES-WINDOW · RQ 窗标题栏的展开按钮点了是关窗（open）

- **归属** `auto-ui-tool rqhost`（auto-lang RQ 宿主）的窗饰按钮映射，关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 第五批。
- **复现** `d06-r05` 安装机：启动 Notes RQ 窗（`autonix-notes-rq.desktop`），点标题栏右侧的展开（双向箭头）图标——窗口立即关闭，宿主日志为「末窗关闭——daemon 退出」，应用日志 `exit=HostLost`；单击与双击各复现一次。因此 RQ 窗目前无法最大化，只能拖边框放大。证据 `notes-rq-03.png`、`notes-rq-04.png`、`c07a/notes-rq-r05.txt`。
- **关闭条件** 展开按钮执行最大化/还原；关窗（×）时应用以正常退出而非 `HostLost` 收尾。修复后在安装机对 Notes、文件管理器各复验一次。

<a id="os109-config-theme-readback"></a>

## OS109-CONFIG-THEME-READBACK · 设置应用重开后主题高亮不反映已保存值（open）

- **归属** auto-os-config 前端（`auto/src/front/desktop_store.at`/`desktop_page.at`），关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 C07-A 重验。
- **复现** `d06-r05` 空盘安装、普通用户：设置 → 显示 → 点「浅色」（保存成功，`apps/desktop/config.at` 为 `dark_theme : "false"`、`theme_source : "manual"`），关闭重开或重启后再开：主题按钮仍高亮「深色」。代码走查：`Init` 用 `cfgField(.body,"dark_theme")` 判定，`"false"` 应得 light，实机不符，原因待定位；同文件里布尔被写成字符串 `"false"`，是否相关待查。证据 `c07a-r05-08.png`、`c07a-r05-10.png`、`c07a/r05-save-1.txt`。
- **关闭条件** 定位并修复（或说明读取契约），修复后在同版安装机复验「保存 → 重开 → 高亮与文件一致」。
- **裁定（2026-12-23）** 维持开放记债，不在 OS-109 重出 `d06-r06`，具名转交 PLAN-1419 联签阶段裁定处置。

<a id="os109-second-activation"></a>

## OS109-SECOND-ACTIVATION-NEW-INSTANCE · 已运行的应用再次启动会开第二个实例（open，待确认契约）

- **归属** auto-ui（`ui-desktop --launch-installed` 启动链）与各应用，关联 [OS-109](archive/109-m3-installed-system-acceptance.md) 交接项 C06-A「二次激活聚焦」。
- **现状** 2026-12-23 `d06-r05` 安装机：Counter、Launcher 各在运行中再次经同一路径启动，进程数 1 → 2，各开新窗，未聚焦已有窗口；Launcher 第二实例的 MCP 端口 9247 被占后回退 9248。安装菜单与 Dock 图标走同一启动链，用户视角即「点两次图标出两个窗口」。
- **关闭条件** 确认契约：承诺单实例聚焦则修复后同版复验；不承诺则记录依据后关闭。

<a id="os109-explorer-cwd-ignored"></a>

## OS109-EXPLORER-CWD-IGNORED · Explorer 独立窗忽略 `--cwd`（open，待确认契约）

- **归属** auto-explorer（`packages/explorer`），关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 交接项补做。
- **现状** 2026-12-23 `d06-r03` 安装机：`ui-desktop --launch-installed explorer -- --cwd /home/j02test/c04test/dst` 启动的 `autonix-explorer` 命令行带该参数，窗口却落在 `home/j02test`（`c04-42.png`）。同版 Explorer→AutoTerm 的 `--cwd` 目录移交正常，故缺口限于 Explorer 自身对启动参数的处理；是否属承诺行为需 auto-explorer 侧确认契约。
- **关闭条件** 确认契约：承诺则修复后在同版安装机复验指定目录打开并关闭；不承诺则记录依据后关闭。

<a id="os109-observations"></a>

## OS109-OBS · OS-109 安装机观察（open，观察）

- **归属** `auto-os-distro` 安装器与 `auto-ui` 宿主窗口标题，关联 [OS-109](archive/109-m3-installed-system-acceptance.md) §9 T-01/T-02。
- **现状** ①安装器 Unfree software 页显示 “Unfree software Loading failed.”，不影响 Next（Live 联网状态下同样出现）；②经 Launcher→Explorer 链拉起的 **Explorer** 窗口标题也显示「启动器」（`OS108-TERM-TITLE-LAUNCHER` 同源，范围含 Explorer）；③首登向导 Accessibility 页 Screen reader 开关显示为开，但目标态无 `orca` 进程（仅显示层可疑）；④200% 缩放下 1280×800 的 COSMIC 设置窗内容被裁切，Scale 下拉不可达（2026-12-23 B09-A 补做时发现，改 `outputs.ron` 并重登绕过）；⑤Explorer 仅选中 1 项时状态栏显示「3 项已选 · 22 B」（含已删除的符号链接），计数口径可疑（2026-12-23 C04-A 补做）；⑥设置应用 AutoTerm 页控件重叠（标签压在输入框上、按钮无可见文字），点「New Session」无可见会话（2026-12-23 r05 C07-A 重验）；⑦Explorer 列表不随外部文件变化刷新，F5 无效，须重进目录（2026-12-23 r05 C04-A 补做）；⑧Explorer 未配置下载服务时点下载无针对该动作的即时提示，只有面板常驻警示，行为上未静默成功（2026-12-23 r05）；⑨设置应用 RQ 窗默认尺寸下卡片被压成竖排文字、内容裁切，须放大（2026-12-23 r05）；⑩Explorer 独立窗 Ctrl+V 无反应，粘贴只能点提示条上的「粘贴到此处」；⑪Explorer 的「已复制/已粘贴」提示条压在状态栏文字上（2026-12-23 r05）；⑫Launcher RQ 窗启动应用后内容变空白并留下不消失的「打开启动器」提示（2026-12-23 r05）；⑬Notes 独立窗（约 850×515）点「New note」后内容区空白，看不到笔记条目与编辑区，键入的文字不显示，而数据库里笔记确已建出；该窗也拖不动（2026-12-23 r05 两窗试验，RQ 窗无此现象）。
- **关闭条件** 逐项确认是否缺陷并在下次镜像/宿主改动时修正、安装机复核；非缺陷则记录依据后关闭。


## EXPLORER-014-AC04-PERF · AC-04 冷排序/过滤与首屏性能未达目标及测量口径/样本限制（open）

- **归属** Explorer PLAN-014（大目录加载与交互性能），关联[归档 Plan](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/plans/archive/014-large-directories.md)、[独立复审](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reviews/plan-014.md) 与[交付报告](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reports/plan-014.md)。工具 debug `auto-ui-tool.exe` SHA-256 `3b63eeaca156948cd772c581750c369ff3216fb68a6c835c46598ec1d8a7df4b`。
- **现状** 独立复审三轮默认完整 `tests/test_large_directory.py` 全绿且逐例 ≤10s（`lazy=0`、`owner_fails=0`），AC-04 测量与报告纪律验收通过（`all_targets_met` 7 组 × 3 轮全部 `false`，无冒称通过），但**性能指标本身多数未达**：真实 `NavTo` 500 `ms_first_meta` 162/170/179ms 未达 150ms；5000 `first` 冷派生 p50/p95 约 442–456ms 未达 400ms；5000 size sort/hidden/filter 冷派生未达 80ms；10000 size sort 冷单样本 1470/1477/1479ms、10000 filter 919/946/967ms 未达 100ms（热缓存命中各组达标）。口径为进程内 `last_derive_ms`（不含宿主 `package_view`/帧提交外部时间），与 A 外部点击到截图帧上界不同；样本 `(nc,nh,w)` 多处 `nc=1` 或 `nh=1`（p50/p95 退化为单样本）小于 A n=20；`filter` 用 `"file-0"` 宽前缀（5000/10000 各匹配 4500/9000 非隐藏项）；A 语料文件尺寸均 ≤96B（≤510）故 size 冷样本走 `packed_dir_size_sort` 计数快路径，普通 >510B 文件与 epoch mtime date 走归并回退；A 无 10000 基线、5000 组引用 500 外部值跨规模参考。测试窗口进程默认固定 CPU 亲和性掩码 `0xF0`（逻辑核 4–7，降低 VMware 跨 vCPU 抖动）；复审员无亲和对照轮 36/36 仍 ≤10s（1 例遇外部 rustc 内层超时，已保留记录）。
- **复现/补测方式** 在 Windows ACE debug 工具与源绑定预热缓存就绪环境（先 `python -B tests/test_large_directory.py --prepare` 完成预热收敛，勿在测试体内构建），运行 `python -B tests/test_large_directory.py -v PerfMetricsTests` 或全套 `python -B tests/test_large_directory.py -v`，读取 `formal/test_large_directory_metrics.json` 中各组 `cold_internal_ms`/`hot_internal_ms`/`targets_met`/`all_targets_met`/`view_total_verified`；可用 `PLAN014_CPU_AFFINITY_MASK=0` 诊断轮作调度敏感性参考（不替代默认正式结果）。
- **关闭条件** 对真实大文件尺寸与普通过滤词（或完整披露快/慢路径全分布）在统一 A 外部规程（或经用户正式批准的统一口径与 n≥20 样本量）上实测达到 AC-04 目标 ms（500/5000 首屏 ≤150/400ms、5000 sort/hidden/filter ≤80ms、10000 sort/filter ≤100ms），分位数基于足量独立样本且全套用例 ≤10s/`lazy=0`，结果回填本债与 Explorer 报告；若调整目标须用户正式范围决策。

## EXPLORER-014-META-ENRICH · 480 项后真实属性不自动补齐与占位 `d_isdir` 分类偏差（open）

- **归属** Explorer PLAN-014 非 VM 增量加载模型，关联[交付报告](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reports/plan-014.md) §5、[独立复审](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reviews/plan-014.md) §8 与 `SPEC.md` §1.11（提交 `2a1dc5d0c517cc8ad93af6117c745ce083008958`）。
- **现状** F-02 修复后非 VM `running` 定时器自动推进的是已入 `d_name` 的**名称发布计数 `d_total`**（`+2000`/250ms，末片停表），但 `EnrichChunk(meta_limit)` 在产品代码中**没有任何 UI 绑定**（仅测试/`Scen*` 调用）。真实 UI 下第 480 项（`meta_ready` 游标）之后的 `size`/`mtime`/`is_dir` 仍为占位（`size_str="--"`、`d_isdir=false`），不仅影响大小显示，还影响 `filter_kind` 种类过滤和目录优先排序分类；即使显式调用 `EnrichChunk` 补齐属性，也需后续派生刷新才按真实 `is_dir` 重分类。独立复审确认此为已披露边界且不再阻断本计划按已披露口径验收，但必须在产品台账跟踪。
- **复现/补测方式** 用真实非 VM `NavTo` 打开 8001 或 10000 A 语料目录，等自然定时完成（`d_total==d_real_total`、`load_active=false`），检查窗口 `size_str` 与 `EnrichChunk(0)` 后未刷新视图的旧 `view_total`：>480 下标 `size_str` 为 `--`、`d_isdir` 为 `false` 占位，UI 中无按钮/定时消息调用 `EnrichChunk`。动态证据见复审 Round 2 `review-evidence/round2/` 探针与 Review §8 F-03。
- **关闭条件** 为非 VM 产品接入符合宿主 `InstrSteps`/单帧预算的有界属性补齐调度（可见区/空闲分片 `EnrichChunk` 或后端属性页调度）并在补齐后触发必要派生刷新；实测万项目录 UI 自动加载完成后全量 `size`/`mtime`/`is_dir` 真实非占位、种类过滤与 size/date 全序与 Python `os.stat` oracle 一致，且不与交互争抢帧预算（或用户正式范围修订明确手动分页入口并关闭）。

## EXPLORER-014-CONCURRENT-PARK · 多实例并发挂起限制致 `NavTo` 并发乱序回包未动态触发（open）

- **归属** Explorer 验证与 AutoUI 宿主并发 park/resume 机制，关联[交付报告](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reports/plan-014.md) §5 与[独立复审](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reviews/plan-014.md) §8 F-04 裁定。
- **现状** `NavTo` 与 `EnrichChunk` 的 `.wait` 回包均已实现 `req_seq + panel_id` 双守卫（`lp_tok != req_seq || nav_pid != panel_id`、`m_tok != req_seq || m_pid != panel_id`），`FocusPane*` 按槽独立保存 `l_req_seq`/`r_req_seq` 且实测 `l_panel_id != r_panel_id`（`P-L`/`P-R`）、顺序多目录切换零串写；但测试环境外部注入两条同时 `.wait` 挂起的根 `NavTo` 时第 2 条挂起超过 11s 不结算（宿主多实例并发 park 限制），因此**并发乱序到达下 `stale_dropped_total` 动态递增与迟到回包实时丢弃未做动态触发实测**。独立复审在已披露边界口径下判非阻断。
- **复现/补测方式** 通过 ACE MCP `autoui_msg` 并发发送两个不同目录的根 `NavTo`（或在左面板挂起 `NavTo` 后切到右面板发起挂起导航）观测两条 park 事件恢复结算时延；参考 Plan §9 执行记录与 Review §8 边界说明。
- **关闭条件** 宿主多实例并发 park/resume 支持两条在途 `.wait` 在超时上限内正常结算后，在动态测试中制造目录 A 慢枚举先发、目录 B 后发先回（或逆序）乱序完成序列，实测后发导航 `req_seq`/`panel_id` 不被旧回包串写、旧回包触发 `stale_dropped_total` 可观测增量、UI 最终目录/面包屑/选中项与最新导航一致且 `lazy=0`、用例 ≤10s。

## EXPLORER-014-ORDER-BOUNDARY · 排序/计数语义与部分验证方法精度边界（open）

- **归属** Explorer 大目录派生规则与测试观测方法，关联[交付报告](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reports/plan-014.md) §4–§5 与[独立复审](https://github.com/auto-stack/auto-explorer/blob/2a1dc5d0c517cc8ad93af6117c745ce083008958/docs/reviews/plan-014.md) §8。
- **现状** (a) `name` 快路径结果是**字典序目录优先**而非数字段自然序（如 `file-10` 排在 `file-2` 前）；(b) `filter_kind=="全部"`（`fk==0`）极简过滤分支不累计 `total_bytes`（`fk!=0` 分支才累计），`d_path`/`d_ext`/`d_type`/`d_nkey` 平行大数组不维护内容（行路径/扩展名/类型/隐藏由窗口现算、`SelectResults` 按前缀现算）；(c) 正式 `ScenDualRight` 聚焦左暂停下右导航与选择隔离（右搜索隔离由 Round 1/2 独立探针证据覆盖）；`view_total=5001` 超上限拒绝测试使用配平 `view_d_total=0` 的已披露标量注入（真实完成后非隐藏全量全选由 500 自然定时回归覆盖）；500 全序 oracle 在 `meta_ready=500` 显式补齐后验证；缩略图预算用例目录候选窗口样本较小。物理 `SendInput` 未重测（关联既有 `EXPLORER-013-SENDINPUT`），Linux ARM64 A2R 包未出（关联既有 `OS108-EXPLORER-A2R-EMITTER-GAPS`），Vue `fpack` 既有阻断；PLAN-011–017 全套统一回归按 ROADMAP 留七项全归档后独立执行一次。
- **复现/补测方式** 静态核对 `src/front/app.at` `RefreshView` `name` 分支、`fk==0` 过滤分支与测试 `ScenDualRight`/`test_ac03_select_all_cap_5000_refusal`/`_check_oracle` 源码；探针证据见 Review §8 与 `review-evidence/round2/`。
- **关闭条件** 若产品规范要求数字段自然序则接入有界自然键索引或用户正式确认字典序并关闭子项 (a)；将 `total_bytes` 与平行数组取舍正式写入契约或补齐实现并更新 SPEC（子项 b）；为右搜索隔离与超 5000 上限补充 10s 预算内稳定真实消息级正式用例、收敛注入/外部探针依赖（子项 c）；既有平台/物理输入/统一回归项按各自台账与 ROADMAP 节点关闭后回填 Explorer 报告。

<a id="os113-final"></a>

## OS113-SPARK-FINAL · 首发应用的两项 Linux 回归和两款来宾交互缺口（closed）

- **2026-12-24 闭环**　[OS-113](archive/113-m35-spark-final-repairs-and-revalidation.md)（r1，`8/8` 已归档）、[交付报告](../reports/plan-113.md)、[独立终审](../reviews/plan-113-review.md)（`final pass`）与 [S5b-K 矩阵](../reports/plan-113-s5bk-matrix.json) 已完成。
- **处置结果**　(1) Launcher AV 第 72、75 行及 77/79/负控/`v05_installed` 由 `auto-launcher@49a4b79d8478` 修复并复验通过；(2) Config A2R 第 143、145 行及 139/141/5 侧车负控/V-03 扩展对照由 `auto-os-config@30ca3d95b20a` + `auto-os@00ffb145bd80` 修复并复验通过；(3) Aunix/ARM64 来宾 `015-notes` 与冻结 `027-file-manager@73807229`（tree `7d3ba5c1`，`apps/auto-explorer` gitlink 保持 `0afd1d5`）在 `a2r-independent` / `a2r-rq` 四窗完成真实中文交互、拒写保旧保稿、冲突跳过、接收器实参、断连与重开验收，密封 `os-config` 完成实时 PTY 映射，Linux `win-20` 20/20、ARM64 `s5bk` `10 pass + 10 excluded`（`reconcile_s5bk.py rc=0`、`audit-matrix rc=0`、5/5 反控 `rc=1`）。
- **保留的非阻断注记**　冻结 `73807229` Linux 行 64 debug-AV 4 次 harness 瞬态重放如实留痕（OS-112 同源已验 `pass` `41.328s`）、`desktop-biz-rq-01` 外层 20 分钟超时（全部断言/截图在超时前完成且 `root.raw` 不变）、`desktop-c4-01` `cosmic-term` 空剪贴板致 `015-notes` 中文种子改经 `a2r-independent` UI MCP 建档。已交 `1420 T-04`（不改写历史签收）。
- **联合收尾**　`v0.6-M3.5` 采用 `a1b0c78` 的应用组合，Config 交付提交为 `0b9445f5`。Explorer 标签按第 2.2 节复建为 `95b196f8d0`，与实测树完全相同，组合指针保持 `0afd1d5`。Windows 同号的 [AutoScape 共享窗口](archive/113-autoscape-desktop-shared-window-launch.md) 从 `f57d9ea` 变基至 `9bb3799`，与 Spark 首发修复分别追溯。见[跨仓清单](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#joint-tag)。

## OS110-RUST-UI-CODEGEN · rust-ui 发射器为 Notes 与 Explorer 生成的 A2R 代码无法编译（closed，Spark）

- **2026-12-24 复核关闭**　[UI-287](../../../auto-ui/docs/reports/plan-287.md) 两款离线发射与链接零编译错误。[OS-112 第 3 节](../reports/plan-112.md) 和 [OS-113 第 2～4 节](../reports/plan-113.md) 给出包身份及五款真窗 20/20，Notes 与冻结 Explorer（树 `7d3ba5c1`）各自两格 A2R 通过。Launcher、Config 回归在 OS-113 复验通过，AutoTerm 原任务保留。仅覆盖上述 Spark 候选。

- **归属** auto-ui 的 `rust-ui` 代码生成（`crates/auto-ui-tools/src/a2r_linux_pkg.rs`），关联 [OS-110](archive/110-m35-spark-window-validation.md)、[UI-285](../../../auto-ui/docs/reports/plan-285.md)、[Explorer-018](../../../auto-explorer/docs/plans/archive/018-m35-spark-window-file-operations.md)。
- **复现** Spark ARM64，以 auto-ui `f68ca88e4bc42ed1c1d7827548397a1b6d16d25c` 构建 `emit-aunix-a2r-app`，`emit --package-target spark-arm64-dev --emitter auto`（回落 `rust-ui`）发射 `auto-notes@d58f3bcb68ef` 与 `auto-explorer@c99c24677e06` 后 `cargo build --locked --offline` 分别报 5 个与 3 个错误：Notes 四处 `&String == String`、一处 `&str` 无 `unwrap_or_default`；Explorer 两处 `&String` 传入 `&Value`、一处 `String` 传入 `i32`。改用 `a084f29692` 的工具，Notes 错误相同，Explorer 另有 12 处 `__at_idx` 的 E0605 转换错误，`f68ca88e` 已修掉这一类。材料见 OS-110 的 `packages/015-notes/build.json` 与 `packages/027-file-manager/build.json`。Launcher、Config、AutoTerm 在同一工具下 0 错误。
- **关闭条件** 两款在采用提交上发射后 0 错误，`scripts/verify_spark_windows.py package` 产出包身份，各自两格 A2R 真窗通过；复验 Launcher、Config、AutoTerm 不回归。

## OS110-TERM-EXPLICIT-CWD · AutoTerm 真窗启动的默认标签页忽略 `AUTOTERM_CWD`（closed，Spark）

- **2026-12-24 复核关闭**　[1445](../../../auto-lang/docs/reports/plan-1445.md) 核实 `--cwd` 优先及三种窗口各 13/13，包含 `explicit_cwd` 和 `pwd_in_cwd`。[OS-112](../reports/plan-112.md) 在 `auto-term@65a115a9` 复验三窗，保留原首败。

- **归属** auto-term 启动路径（`app/term.rs` 的 `config_spawn_cwd` 已定义优先级，默认标签页却经不带目录的 `engine_spawn` 继承宿主目录），关联 [TERM-031](../../../auto-term/docs/reports/plan-031.md)、[OS-110](archive/110-m35-spark-window-validation.md)。
- **复现** `auto-term@c6aeaafaba5a` 在 AV 独立窗、A2R 独立窗与 A2R RQ 窗内设置 `AUTOTERM_CWD` 指向已存在的“中文 目录”，探针键入 `pwd` 回报的是 AV 工具的 `src/front` 或 `launch-dev` 的工作目录。同一枚 `libautoterm_core.so`（`d8a187a3…`）经 `verify_term_031.py` V-02 直接以目录调用 `spawn_ex` 时目录正确。其余交互在三种真窗内通过：默认 shell、键入、可见输出、调整大小、Ctrl+C 得 130、`exit 37` 后 shell 退出且无残留 PTY 子进程。
- **关闭条件** 默认标签页按 `--cwd`、`AUTOTERM_CWD`、配置 `starting_directory` 的顺序启动，三种窗口内探针的 `explicit_cwd` 与 `pwd_in_cwd` 通过。

## OS110-TERM-SIDECAR-UNBOUND · 包校验不覆盖附加动态库，应用静默加载被替换的引擎库（closed，Spark）

- **2026-12-24 复核关闭**　[1445](../../../auto-lang/docs/reports/plan-1445.md) 将引擎库纳入包身份。[OS-112](../reports/plan-112.md) 和 [OS-113](../reports/plan-113.md) 已核正常加载、篡改拒绝、删除拒绝、覆盖变量拒绝、恢复后加载，保留各轮拒绝证据。

- **归属** auto-ui 打包器与 auto-term 加载路径。[包规范 §7](../../../auto-ui/docs/specs/runtime/linux-a2r-app-package.md)已声明外部 release 身份不涵盖附加动态库，由产品另行绑定；目前只有 OS-110 的验证入口做了绑定。
- **复现** 复制封装好的 AutoTerm 包，去掉只读位后把 `lib/libautoterm_core.so` 换成 `6d964c2dff` 构建的旧库（`6c52400c…`）：`emit-aunix-a2r-app verify` 退出 0，直接 `launch-dev` 开窗并加载旧库，无任何告警。删除该库时 `verify` 同样退出 0，应用报 `[term-engine] cannot load …`。只读位（0555）能挡住直接覆盖。`scripts/verify_spark_windows.py run` 在启动前核对侧车摘要，对替换与删除都具名拒绝，恢复后重试通过。
- **关闭条件** 产品在加载前核对同版库摘要，或把库纳入包身份；替换、删除、恢复三种变体在产品入口上各有拒绝与恢复证据。

## OS110-AV-TOOL-OUTLIVES-CLI · `auto run -r av` 被终止后 `auto-ui-tool` 应用进程残留（open，观察）

- **归属** auto-man 的 `auto run` 与 auto-ui-tools 的 `--internal-vm-exec-ace` 进程生命周期，关联 [OS-107](archive/107-m3-counter-installed-matrix.md)。
- **复现** 以 SIGTERM 结束 `auto run -r av --av-window independent` 后，其派生的 `auto-ui-tool` 不随父进程退出，被重挂到会话的子收割者下持续运行。OS-110 首轮正式运行的十个 AV 格各留一个，此前共 36 个（清单 `r1/leaked-before-cleanup.txt`），已按可执行文件路径与 PID 清理。验证入口现按运行中见过的进程回收，并记录 `cleanup.reclaimed`。
- **关闭条件** CLI 退出时回收其派生的应用进程，或在入口文档中写明由调用方回收并给出命令；`ps` 按 `auto-ui-tool` 过滤不再随验证次数增长。

## OS110-AV-WGPU-DEVICE-LOST · Xvfb 上的 AV 窗口偶发图形设备丢失（open，观察）

- **归属** auto-ui 的 iced/wgpu 后端与本机环境（桌面会话同时运行上百个 wgpu 客户端）。
- **复现** 同一条 AV 独立窗命令连续运行，一次以 `RequestDeviceError … Core(Device(Lost))` 与 `GraphicsAdapterNotFound { backend: "tiny-skia", reason: DidNotMatch { preferred_backend: "wgpu" } }` 退出 1，下一次通过；带引擎库的 AutoTerm AV 窗另见 `In Surface::configure: Invalid surface` 后 panic。OS-110 试跑阶段见过上述失败，但当时格的输出未留存；登记材料 `run-attempts/` 与 `run-formal-attempt1-reparent-leak/` 里只有之后通过或因其他原因失败的记录，本条的原始输出待下次复现时保存。
- **关闭条件** 稳定复现后定位设备丢失来源，或让回退后端按偏好生效；在相同负载下连续十格不出现该失败。

## EXPLORER-015-COLWIDTH-UI-ENTRY · 大小列宽仅有模型入口无可见调节控件，浏览恢复为模型窗口锚点（open）

- **归属** Auto Explorer PLAN-015（本版路线 E）尺寸列宽与位置恢复的交互入口边界。交付说明见[PLAN-015 报告](https://github.com/auto-stack/auto-explorer/blob/5b4ecb10ce01ed856cc04711ea33faaa133d0be4/docs/reports/plan-015.md)与[独立复审](https://github.com/auto-stack/auto-explorer/blob/5b4ecb10ce01ed856cc04711ea33faaa133d0be4/docs/reviews/plan-015.md)（`reviewed_commit` `f01356f009ad162265fb3bdb4fe07701d95ae292`，归档 merge 提交 `5b4ecb10ce01ed856cc04711ea33faaa133d0be4`）。
- **复现** 在交付提交上查看列表大小列表头与行样式：列宽字段 `col_w_size`（56..200px，默认 80）和 `col_size_style` 已按目录持久化并经 `SetColWidth(int)` 消息与跨进程恢复验证（`test_ac02_*`），但表头只有排序按钮没有调用 `SetColWidth` 的可见 `-`/`+` 按钮或像素拖拽手柄（预览宽度已有 `-`/`+` 按钮，大小列宽没有 UI 控件）。另外 ACE checked 包面 `scroll` 不绑定 `controller`/`onscroll`（PLAN-013/SPEC §1.5 已证 `scroll_to` 返回 true 而 `scroll_state` 恒 0），历史位置恢复用模型 `view_win_start` 窗口偏移 + `scroll_anchor_path` 作滚动位置事实源，像素级垂直滚动偏移不可读。
- **关闭条件** 为大小列宽提供可见表头调节按钮或等价可达入口绑定活动侧 `SetColWidth`（或正式产品裁决只保留模型接口并同步修订 `SPEC.md` §1.5/README 不暗示有 UI 控件），补真实 UI 入口点击/键盘测试验证活动侧修改与同目录两侧隔离；像素级滚动恢复须宿主开放包面 `scroll` 控制器/`onscroll` 后再补像素偏移核对。

## EXPLORER-015-VM-A2R-VUE-LANES · VM 原生统计/图片分支、Linux A2R 与 Vue 预览/大小统计车道未实测（open）

- **归属** Auto Explorer PLAN-015 多宿主验证覆盖缺口（Windows ACE 非 VM 包面车道已实测 24 例与独立 3 轮复验通过）。关联既有平台阻断/缺口债 `EXPLORER-013-A2R`、`EXPLORER-010-VUE`（本条只覆盖 PLAN-015 新增预览/按需大小统计逻辑在对应车道的专项验证，不重复裁定基线整体阻断状态）。
- **复现** 在 Windows 非 VM 车道运行 `tests/test_navigation_preview.py` 全部命中非 VM 分支。`src/front/app.at` 中 `PreviewRun` 的 VM `image.thumb(pth, 512)` 图片大图分支、`PreviewSizeStep` 的 VM 每步 ≤8 目录 `fs.read_dir`/`file.is_dir`/`file.size` 同步分支未在 VM 轨（`auto run -r vm`/桌面装载）执行；Linux A2R 真窗与 Vue 生成/前端交互未在本计划验证。非 VM 后端 `fs_dir_size_page` 不跟随链接、1500 项截断与 ACL 拒绝部分失败逻辑已实测，但其他轨道的原生调用/渲染分支未获得通过证据。
- **关闭条件** 在 VM、Linux A2R 可用构建与 Vue 可用生成链分别运行本计划导航锚点、目录偏好、预览类型/竞态与按需大小统计的等价用例（链接/拒绝目录用该平台可构造夹具，断言 `pv_dir_reads=0` 初始零递归与 `partial` 非总值标记），记录真实结果与失败/阻断原因；被平台发射器阻断的分支须如实保留未通过状态并链接具体阻断债。

## EXPLORER-015-PHYS-KEYS-UTF8-8KB · 快速查看物理 F3/Alt+P 键鼠与 8192 多字节跨边界样本未实测（open）

- **归属** Auto Explorer PLAN-015 真实物理输入与文本截断边界样本缺口。沿用共享桌面不抢前台纪律，本专项主用 MCP `autoui_fixture`/`autoui_state` 与场景驱动（PLAN-014 同车道先例），不将其等同于物理键鼠抓帧。
- **复现** `F3` 快速查看键仅在 `bind { "F3" -> .QuickViewToggle }` 静态声明并经 `QuickViewToggle`/`QuickViewOpen` 消息车道验证（`test_ac03_quick_view_*`），`Alt+P` 沿用既有 `actions` 声明未在本计划注入物理 `SendInput` 按键核对前台命中、浮层像素渲染与关闭后物理焦点。文本 8192 上限测试 `test_ac03_types_text_binary_fallback_feedback` 的 `long.txt` 为 `"0123456789"*2000` 纯 ASCII（字节数=字符数），断言 `len(preview_text)<=8192` 对 ASCII 成立，但未构造多字节 UTF-8 字符跨第 8192 字节边界的样本核对宿主 `File.read_text_range`/`fs_text` 截断与解码行为。
- **关闭条件** 在不影响用户工作的空闲会话用受控前台窗口补测物理 `F3`（开→下一项→关）与 `Alt+P` 的键鼠命中、高亮与焦点返回并保存截图/状态证据；新增含第 8192 字节附近多字节 UTF-8 字符的样本验证预览正文不产生非法截断乱码或按规格回退并展示明确注脚。

## EXPLORER-016-DUALPANE-PREPARE-BUDGET · PLAN-013 双面板套件因 `ClearSelFilter` 惰性闭包超宿主缓存落盘预算无法预热（open）

- **归属** Auto Explorer PLAN-016（本版路线图 F 项）引入的跨计划回归，用户 2026-12-24 裁决登记为债务、并入 011–017 统一全套回归，不作为 PLAN-016 合并门槛。交付说明见 [PLAN-016 报告](https://github.com/auto-stack/auto-explorer/blob/faa2ad62b7f809bd7b0eb38f81ac330ba2a8e5dc/docs/reports/plan-016.md)与[独立复审](https://github.com/auto-stack/auto-explorer/blob/faa2ad62b7f809bd7b0eb38f81ac330ba2a8e5dc/docs/reviews/plan-016.md)（`reviewed_commit` `b232b6b11ac1f91d6c44fa7d31dd585f97c16b75`）。
- **复现** 在含 PLAN-016 的 Explorer 提交上以全新缓存目录运行 `python -B tests/test_dual_pane.py --prepare`：`ClearSelFilter` 每趟重编（约 14 秒/进程），缓存保存报 `batch transient (staged 4289250 + CAS tmp 4289250) exceeds budget 8388608`，即单 handler 批 4,289,250 字节超过 4,194,304 的有效上限；预热 8 趟不收敛，套件 24 例 12 败 1 跳。机理：PLAN-016 的流式搜索实现经 `ClearSelFilter → ResetFilters → SearchEnsureSide/ExitTreeSearch → TsLoadSession/TsSaveSession` 等静态调用链进入该入口的惰性闭包。已做的缓解是把 `ResetFilters` 改走等价的空查询路径（不再经 `SetSearch → RunTreeSearch → SearchStep → TsApplyPage`），闭包由 5,725,248 降到 4,289,250 字节。另有其既有缓存目录命名空间写满（约 267MB/256MiB）一层，换新目录即消除。PLAN-014/015 套件在同一代码上未跑。
- **关闭条件** 收缩 `ClearSelFilter` 闭包至落盘预算内（例如把 `ExitTreeSearch → SearchEnsureSide → TsLoadSession/TsSaveSession` 链路拆出该入口，或压缩会话存取函数体积），使 `tests/test_dual_pane.py --prepare` 在全新缓存目录下 8 趟内收敛到 `lazy=0`，并随后在 011–017 统一回归中记录 `test_dual_pane.py`、`test_large_directory.py`、`test_navigation_preview.py` 的实际结果。

## EXPLORER-016-VM-A2R-VUE-LANES · 流式搜索与后台文件任务的 VM 内联分支、Linux A2R 与 Vue 车道未实测（open）

- **归属** Auto Explorer PLAN-016 多宿主验证覆盖缺口（Windows ACE 非 VM 包面车道已实测 28 例与独立复审 3 例定向复现）。既有平台阻断值 `EXPLORER-013-A2R`、`EXPLORER-010-VUE`；本条只覆盖 PLAN-016 新增的流式搜索页引擎与后台任务步进逻辑在对应车道的专项验证，不重复裁定基线整体阻断状态。
- **复现** 在 Windows 非 VM 车道运行 `tests/test_search_transfers.py` 全部命中后端 `fs_search_page`/`fs_transfer_item`/`fs_verify_paths` 与 `.wait` 挂起语义；`src/front/app.at` 的 `SearchStep`/`JobExecItem` VM 内联分支（单层 `fs.read_dir` 切片与内联 `fs.copy_recursive`/`fs.rename`）、Linux A2R 真窗口与 Vue 生成/前端交互未在本计划验证。Vue 轨按 SPEC 降级为仅本目录过滤并提示。
- **关闭条件** 在 VM、Linux A2R 可用构建与 Vue 可用生成链分别运行本计划对等键点（首批早于全量、改词/换根/取消零旧回写、在途取消、冲突三选、失败项重试、重启核验），记录真实结果与失败/阻断原因。

## EXPLORER-016-INFLIGHT-KILL-JOURNAL · 后端调用在途时进程被杀，已落盘未记日志的移动项仅被检测不改判（open）

- **归属** Auto Explorer PLAN-016 SD-02 重启恢复的已知边界，已在[报告](https://github.com/auto-stack/auto-explorer/blob/faa2ad62b7f809bd7b0eb38f81ac330ba2a8e5dc/docs/reports/plan-016.md)「剩余限制」如实声明；PLAN-016 明示不承诺进程退出后自动续传。
- **复现** 移动任务进行中、某项的 `fs_transfer_item` 已在磁盘完成改名而日志尚未保存时结束进程；重启后 `JobRestoreVerify` 把该项标为 `cancelled` 并计入 `job_cut_src_miss`，不误报成功，也不自动改判为已完成。对应用例 `test_ac04_restart_midway_move_journal_sources_kept_no_auto_resume` 改为在「无在途且日志已落盘」的静止点结束进程。
- **关闭条件** 若产品决定对这类项做磁盘对账改判（目标存在且源缺失时记为已完成）或改为逐项即时落日志，需同步修订 SPEC §4 重启恢复语义并补在途被杀的专项用例；否则在统一回归中保持此边界的显式声明。
## OS-087-AUTOUI-INSTANCE-MARKER-COEXIST · broker 先行启动的无 AutoUI 实例标记快查服务会被 AutoUI `strict_identity` 拒接（open，观察）

- **归属** AutoOS `ql-broker` 独立按需启动与 AutoUI `resolve_manifest_host_shared_for_app`（`apps.manifest` `daemon.strict_identity: true`）的受管实例标记所有权边界，关联 [PLAN-087](archived/087-system-quick-lookup-featurepack.md) 与 [quick-lookup 规范 §4](../specs/communication/quick-lookup-featurepack.md)。
- **复现** 在无服务监听时先运行 `ql-broker ensure`（独立安装路径 spawn，无 AutoUI 受管实例标记），再运行预构建 `autoui_daemon_driver.exe` 调用 `resolve_manifest_host_shared_for_app(..., "auto-lookup", "auto-input")`：返回 `INVALID|…端口 <p> 缺少受管实例标记…占用者存活，未 spawn`；broker 占用的服务进程与监听 PID 不变。反向顺序（AutoUI 先启动受管实例，再跑 broker `ensure`）则 broker 核验映像与数据哈希后复用同一 PID（`spawned=false`）。TSF 与 Reader 选区快查不依赖 AutoUI session launch 凭据注入，两条顺序均工作；仅「其他 App 依赖 AutoUI `consumer_credentials` 会话注入，而服务已被 broker 无标记先行启动」这一组合受影响。
- **关闭条件** 统一由同一受管入口先托管该服务，或由 AutoUI 严格身份机制在不伪造其私有实例标记的前提下增加可验证的同源安装实例标识；补充先 broker 后 AutoUI 顺序下两个消费方 App ID 仍获得 `verified=1` 与各自凭据的测试。

## OS-087-PHYSICAL-KEY-INJECTION-FILTER · 共享会话外部键盘过滤吞掉合成物理键导致宿主硬件键注入路径不可用（open，环境/验证通道）

- **归属** Windows 会话键盘输入注入通道与宿主验收测试方法，关联 [PLAN-087](archived/087-system-quick-lookup-featurepack.md)（T-04 宿主、V-01/V-03）与 AutoInput `windows/ime/tests/run-quick-lookup.ps1`、`host-acceptance.ps1`。
- **复现** 在本开发会话（Windows 11 10.0.26300，存在其他自动化工具的 `dsh-cua-windows.exe` 等全局输入/前台自动化组件）运行未改动的 AutoInput `host-acceptance.ps1` 基线 `ros -> ROS 2` 失败；三层插桩显示 `WH_KEYBOARD_LL` 可见注入事件但目标线程 `WH_KEYBOARD`/`WH_GETMESSAGE`/`WndProc` 计数为 0。在自有 `--multiInst` Notepad 保持前台（`GetForegroundWindow()==hwnd`）与选区（UIA 读回 `sel=4`）下，发送正确 40 字节 `INPUT` 的 `SendInput`（含 `KEYEVENTF_SCANCODE`）返回 1（成功），但紧接着 `GetAsyncKeyState(VK_CONTROL)`/`GetKeyState` 仍为 0，TIP 无任何 `lookup_handoff` 日志；`PostMessage(WM_KEYDOWN)` 也不触发 TSF `ITfKeyEventSink`。另会话空闲锁屏曾将 `SPI_GETFOREGROUNDLOCKTIMEOUT` 置为 `0x7FFFFFFF` 导致普通 `SetForegroundWindow` 间歇失败；外部代理 `cargo`/`rustc` 并发编译高峰（实测 14 个 `rustc`、CPU 89.5%，原始观测见 [load-storm-observation.json](evidence/087/load-storm-observation.json)）会把 bridge 触发到 panel-host 收到 intent 拉长到 >15s。
- **当前处理** PLAN-087 宿主快查验证改用微软官方 `ITfKeystrokeMgr` 模拟接口（`SimulatePreservedKey(kLookupKeyId)` 与 `KeyDown`）在宿主真实焦点 `ITfContext` 上触发（Notepad 通过只挂到其 TIP 线程、立即卸载的预编译测试 `WH_CALLWNDPROC` 钩子进入该线程调用），完整走 TIP `OnPreservedKey`/`OnKeyDown` → `OpenQuickLookupFromContext` 只读选区/敏感拒绝/去重 → `ql-broker` → 共享面板链路；Escape 走面板真实 widget MCP `autoui_keyboard`；面板 MCP 控件与 T-03 Escape 已有独立证据。所有计时用例仅在编译进程采样为 0 的静默窗口执行并保留全部负载污染尝试记录。
- **关闭条件** 在不受外部 `WH_KEYBOARD_LL` 注入过滤/输入锁影响、可稳定取得前台的干净 Windows 会话中，恢复 `run-quick-lookup.ps1`/`host-acceptance.ps1` 硬件 `Ctrl+Shift+L` 键路径四阶段与 `ros -> ROS 2` 基线 100% 通过并记录 `WH_KEYBOARD_LL` 到线程队列零吞键差值核验，使 TSF 模拟桥接仅作为并发桌面 CI 的可选测试适配器。
