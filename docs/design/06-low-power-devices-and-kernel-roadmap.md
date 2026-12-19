# AutoOS 低功耗设备与内核路线

**目标设计 r1 · 2026-11-24 · 长期规划**

AutoOS 面向需要复杂应用能力、又受电池、内存和散热约束的设备。首个市场切入点是厂商控制应用的专用触控平板、便携终端和控制屏。这些设备需要触控、多应用或进程隔离、本地存储、联网和可靠更新，适合用同一业务流程直接对比出厂 Android。手表和眼镜沿用 AutoUI 的应用与交互模型，按各自硬件和负载决定运行哪些系统服务。

## 1. 三种部署形态

| 形态 | 系统边界 | 演进方向 |
|---|---|---|
| 宿主内外壳 | AutoOS 在 Windows、Linux 或 macOS 桌面会话内运行，宿主负责系统和物理显示 | 延续跨平台应用及桌面体验。各平台支持程度以对应交付为准。 |
| 独立系统外壳 | AutoOS 随设备启动，接入 Linux 或其他现有内核，负责应用会话、系统服务与设备体验 | Linux 设备发行是近期产品主线。以 zCore、Asterinas 等为候选，按应用和驱动能力验证非 Linux 内核组合。 |
| 自有内核系统 | AutoOS 外壳和 Auto 自研内核共同组成系统 | MCU 上先做 `a2c` RTOS 与 `a2lv`／LVGL 外壳，随后在具备通用 MMU 的平台验证独立进程与系统服务。 |

讨论中的 **Aunix** 指 AutoOS 搭配裁剪 Linux 的设备发行方向。现有 **Autonix** 发布基线引用 NixOS＋COSMIC，设备镜像的装配方式及发布命名随具体交付确定。Linux RQHost 准入先在 COSMIC 会话验证应用，AutoOS 原生 Wayland 合成器承担后续独立会话与物理输出。 [Autonix 基线记录](../../../auto-lang/docs/design/57-auto-ros2-sdk.md) · [OS062 Linux RQHost 准入](../plans/archive/062-linux-native-rqhost-admission.md) · [AutoOS 合成器设计](04-rqhost-platform-and-compositor.md#4-linux-compositor不是第三种窗口flag)

## 2. 低功耗 Linux 设备发行

在固定板型上，使用有可维护板级支持的 Linux，保留启动链、触屏、显示、存储、联网和业务所需的硬件加速。启动必需的驱动可内建或由 initramfs 提供，选配设备使用与内核构建绑定的模块和固件，无关的旧驱动通过 Kconfig 排除。镜像封装可以从 Buildroot 或等效的板级构建流程起步。先用板厂系统确认哪些驱动和电源状态可用，再按发布依赖收缩用户空间和内核配置。 [Linux Kbuild](https://docs.kernel.org/kbuild/makefiles.html) · [Buildroot 手册](https://buildroot.org/downloads/manual/manual.html)

| 设备 | 初期系统形态 | 低功耗机制 |
|---|---|---|
| 专用平板与触控终端 | ARM64 Linux＋AutoOS。多窗口设备使用原生 Wayland 合成器，固定全屏界面可用 LVGL 直显 | 硬件视频解码、按需重绘、遮挡降频、设备休眠与触摸或按键唤醒 |
| 手表 | Linux 主处理器承担复杂应用，常开协处理器可运行 RTOS | 协处理器处理采样、计步、抬腕和简单表盘，主处理器按需唤醒 |
| 眼镜 | 提示型眼镜保留本地显示、输入和时延敏感处理，复杂任务可交给手机或计算盒。独立式设备按需配置 GPU、ISP、编解码器和 NPU | 控制显示点亮时间和工作负载，按实际延迟与能耗选择本地处理或外接计算 |

专用设备镜像优先装配预编译应用、精简系统服务和必要硬件支持。厂商自管应用时，Android 应用运行时和框架由业务兼容需求决定；有 APK 依赖的产品另行评估。量产交付需要可恢复启动、签名更新和回滚。几十 MB 或 **小于 100 MB 的压缩启动镜像**可作为首版探索预算，模块与固件、安装占用、运行内存和能耗各有独立口径。Tiny Core 17.1 的 x86-64 图形 ISO 约 42 MB，约 7.1 MB 的压缩内核属于量级参考。 [Tiny Core 发布文件](https://mirrors.aliyun.com/tinycorelinux/17.x/x86_64/release/) · [内核与模块体积](https://mirrors.aliyun.com/tinycorelinux/17.x/x86_64/release/distribution_files/) · [Android 系统架构](https://source.android.com/docs/core/architecture) · [RAUC 更新与回滚](https://rauc.io/)

第一块板优先验证显示、触摸、硬解、设备电源管理和深睡唤醒。保持面板亮度、分辨率、刷新率、无线状态和业务步骤一致，对比出厂 Android 与 Aunix。观察空闲与业务峰值内存、熄屏待机功耗、唤醒到交互时间和单项业务能耗；报告启动镜像与模块固件体积。界面空闲、后台轮询、传感器上报和无线同步的频率需要一并纳入测量。 [Linux 设备电源管理](https://docs.kernel.org/driver-api/pm/devices.html) · [Android 设备功耗测量](https://source.android.com/docs/core/power/component)

手表和眼镜的协处理器路线依赖设备的缓冲、唤醒和通信能力。对支持异构多核的 SoC，可以参考 OpenAMP `remoteproc`／RPMsg 和商用可穿戴平台的常开设计。设备侧角色可以先限定为传感器批处理、唤醒和简易显示，再按功耗收益扩展。 [OpenAMP](https://openamp.readthedocs.io/en/v2026.04.0/protocol_details/components.html) · [Snapdragon W5+](https://www.qualcomm.com/wearables/products/snapdragon-w5-plus-gen-1-wearable-platform) · [Snapdragon AR2](https://www.qualcomm.com/xr-vr-ar/products/ar-series/snapdragon-ar2-gen-1-platform)

## 3. AutoUI 绘制与物理显示

AutoUI 的组件、交互和应用状态可以跨平台复用。绘制与显示是两个决策。CPU、GPU 或 2D 引擎先生成像素；显示控制器通过 DRM/KMS 扫描输出缓冲区，并可在硬件能力允许时实时混合多个平面。面板仍按自身显示模式工作，降低刷新率和面板自刷新需另验。

| 绘制路径 | 适用条件与边界 |
|---|---|
| Iced＋wgpu/Vulkan 或 wgpu/GLES | 板上驱动成熟、分辨率较高或有复杂多窗口场景。按实际 Iced 功能和目标驱动验证 GLES 兼容、内存与能耗。 |
| `a2lv`／LVGL＋DRM/KMS | 固定全屏或小屏设备。先用软件绘制建立基线，合适时加 EGL/OpenGL ES 或 LVGL 已提供的硬件绘制后端。 |
| 厂商 2D／2.5D 后端 | VG-Lite、NemaGFX 按实际能力加速矢量绘制，RGA、PPA 等适合缩放、旋转、搬运和混合。板级适配走现有驱动或加速库，按操作保留软件回退。独立 2D 引擎只有通过驱动提供相应标准 API 或由专门集成调用时，相关硬件能力才会被使用。 |

NPU 用于识别等推理服务，视频解码由编解码硬件承担；这些服务产生的内容可以进入显示路径。软件绘制适合小且低频变化的区域，高分辨率滚动和混合可能由 GPU 以更低能耗完成。按同一场景实测选择。 [wgpu 27 后端](https://docs.rs/crate/wgpu/27.0.1/features) · [LVGL DRM 直显](https://lvgl.io/docs/open/9.4/details/integration/embedded_linux/drivers/drm.html) · [LVGL 绘制后端](https://lvgl.io/docs/open/main-modules/draw/draw_units) · [Rockchip RGA](https://github.com/airockchip/librga/blob/main/docs/Rockchip_Developer_Guide_RGA_EN.md) · [ESP32-P4 PPA](https://lvgl.io/docs/open/integration/chip_vendors/espressif/hardware_accelerator_ppa)

现有 RQHost 的默认渲染器为 tiny-skia，桌面宿主的媒体构建仍启用 `mpv-widget`。运行时选择与发行镜像的编译依赖分别核算。首块板可用同一套设置页、列表滚动和视频叠字，比较 GPU、软件与 LVGL 直显的空闲功耗、任务能耗、触摸到显示延迟、内存和缓冲区拷贝次数。 [RQHost 默认后端](../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/rqhost.rs#L1748) · [桌面宿主依赖](../../host/desktop/Cargo.toml#L16) · [AutoUI 后端设计](../../../auto-lang/docs/design/08-ui-systems.md)

### 3.1 原生 Wayland 合成器与 RQHost

AutoOS 原生 Linux 会话计划由自有 Wayland 合成器替代 `cosmic-comp`，兼顾系统窗口管理和 RQHost。复用 Smithay 的 Wayland、DRM 与 seat 基础设施，AutoOS 负责窗口策略、显示分配和设备功耗策略。标准 Wayland 应用提交像素缓冲区，RQ 应用提交绘制命令并由宿主重放，两路在输出阶段汇合。COSMIC 内的嵌套验证覆盖协议及两路应用共存，物理平面分配由控制输出的合成器在 DRM/KMS 会话验证。 [AutoOS 原生宿主路线](../../../auto-lang/docs/plans/reports/509-smithay-route-verdict.md) · [RQHost 与 compositor 边界](04-rqhost-platform-and-compositor.md) · [Smithay DrmCompositor](https://smithay.github.io/smithay/smithay/backend/drm/compositor/index.html)

```text
Wayland 应用 → 像素缓冲区导入 ──────────────┐
RQ 应用     → 绘制命令 → 宿主重放成缓冲区 ──┼→ 统一场景 → 输出路径选择 → DRM/KMS
视频解码器  → 独立视频缓冲区 ───────────────┘
```

**输出层保留独立缓冲区。** 全屏内容、视频和光标保留各自的缓冲区及可见区域、层序、像素格式、modifier 和同步信息，由输出层按物理输出分配。普通 RQ 控件可合绘到同一缓冲区。RQ 绘制命令需要先栅格化，能参与直出的产物是板上能导出或导入为 DRM framebuffer 的缓冲区。Smithay 现有文档中的默认直出描述以 Wayland buffer 为主，RQ 导出、格式协商与 renderer 互操作需要单独验证。 [Smithay 缓冲区资格](https://smithay.github.io/smithay/smithay/backend/drm/compositor/index.html) · [Linux 像素缓冲区交换](https://docs.kernel.org/userspace-api/dma-buf-alloc-exchange.html)

**先验证直出，再分配多个平面。** 从单个不透明全屏 surface 的主平面直出开始，下一步做视频平面配合 UI 或光标平面。用 KMS atomic test 检查实际组合，覆盖缩放、旋转、重叠与格式限制。组合不满足约束时用 GPU 合成；静态内容可以缓存合成结果，减少重复提交与显存读写。`dma-buf` 支持和同步围栏、buffer release、设备挂起恢复一起验收，避免通过整帧回读或拷贝把收益抵消。 [Linux DRM/KMS](https://docs.kernel.org/gpu/drm-kms.html) · [Linux DMA-BUF 同步](https://docs.kernel.org/driver-api/dma-buf.html) · [Android Hardware Composer](https://source.android.com/docs/core/graphics/hwc)

**功耗和正确性一起验收。** 用实际 KMS 状态或宿主日志核实平面分配，以同板同场景强制 GPU 合成作对照。覆盖全屏切换、视频叠字、弹窗出现和消失、遮挡、分辨率或旋转变化及挂起恢复。检查屏幕内容、触摸延迟、掉帧、拷贝次数和整机能耗。处理内容变化和刷新同步的同时，检查静止、熄屏和后台窗口是否持续唤醒 CPU 或 GPU。 [Weston 平面分配观测](https://wayland.pages.freedesktop.org/weston/toc/libweston/log.html)

## 4. 自研内核与兼容范围

| 阶段 | 首个可验证目标 |
|---|---|
| MCU 基线 | 带屏 ESP32 先用现有 RTOS 跑通 `a2lv`／LVGL、触摸、启动器和设置持久化。记录内存、交互延迟和待机基线。NuttX／openvela 可作为嵌入式 POSIX 接口和应用隔离的对照。 |
| Auto RTOS | 用 `a2c` 实现定时器、抢占式调度、同步和消息队列；板级启动及上下文切换可先用少量 C／汇编。验证 freestanding 生成物依赖，在自研内核上运行同一批应用。 |
| 有 MMU 的自研内核 | 在 QEMU `riscv64 virt` 运行两个独立加载的用户态应用。实现独立地址空间、系统调用与故障回收，证明一个应用非法访问时另一个仍能读写数据、使用定时器或 IPC。进程生命周期先由 `spawn` 起步。 |
| 独立系统与兼容 | 先落实应用启动、文件、时钟、消息和设备能力查询等 AutoOS 服务。由真实第三方源码决定增加哪些 POSIX API；有明确的二进制需求时，再按目标程序实现 Linux ABI 并用相同程序对拍行为。 |

MCU 可以逐步引入受保护执行，板型决定保护能力。NuttX 在 ESP32-S3 上已有平坦、受保护及独立 ELF 构建模式，可为自研 RTOS 提供实物参考。RV64 实验验证独立进程及通用页表语义。教学线路可以用 rCore-Tutorial 的 RISC-V 进阶章节，或采用 zCore 展示 Zircon 与 Linux 系统接口。 [NuttX ESP32-S3](https://nuttx.apache.org/docs/latest/platforms/xtensa/esp32s3/index.html#memory-protection-and-build-modes) · [openvela](https://github.com/open-vela) · [rCore 教程](https://rcore-os.cn/rCore-Tutorial-Book-v3/) · [zCore](https://github.com/rcore-os/zCore)

现有内核的替换实验可以独立开展。**Asterinas** 适合在 x86-64 QEMU 验证经重新装配的 AutoOS 应用及图形依赖，其公开兼容表可用于选择工作负载，Linux 内核模块按自身驱动体系解决。**BlueKernel** 可参考小型 Rust 系统的 POSIX 接口与板级实现，**ArceOS** 可参考可组合的内核组件。若未来需要独立实现兼容层，**Zircon＋Starnix** 展示了在用户态承接 Linux ABI 的路径。 [Asterinas 发布说明](https://asterinas.github.io/2026/10/13/announcing-asterinas-0.19.0.html) · [Asterinas 兼容表](https://asterinas.github.io/book/kernel/linux-compatibility/index.html) · [BlueKernel](https://github.com/vivoblueos/kernel) · [ArceOS](https://github.com/arceos-org/arceos) · [Starnix](https://fuchsia.googlesource.com/fuchsia/+/HEAD/docs/concepts/starnix/README.md)

## 5. 建议交付顺序

1. **触控平板参考镜像。** 在一块 ARM64 触屏板完成启动、应用交互、持久化、熄屏深睡和唤醒。与出厂系统做同业务、同硬件对照，确认较少内存或较低能耗怎样影响产品配置。
2. **原生 Wayland＋RQHost 会话。** 嵌套验证两路应用共存，实机验证 DRM/KMS 物理输出、全屏直出、视频叠加以及 GPU 回退。在此基础上按设备启用证明有收益的专用加速。
3. **ESP32 自研 RTOS，可与平板线并行。** 同一个小型 AutoUI 应用在 Linux 和 MCU 上完成启动、交互、保存与恢复。随后优先验证手表协处理器上的独立传感、唤醒或轻量显示职责。
4. **有 MMU 的内核实验与教学系统。** 平行推进自研 RV64 进程隔离验证和 Asterinas 等现有内核替换实验。以应用和隔离证据决定是否扩到更多 POSIX 或 Linux ABI，按具体设备与实际依赖制定实施计划。

这些是候选交付与验收口径。实际板型、镜像预算、功耗约束和驱动组合在后续实施计划中冻结，体系能力以对应实测与发布为准。
