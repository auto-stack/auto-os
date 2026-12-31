---
roadmap_id: K-05
plan_id: PLAN-159
status: archived
feature_name: spark-zcore-arm64-counter-window
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-158]
created_at: 2026-12-31
updated_at: 2026-12-31
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 9
total_steps: 9
---

# [PLAN-159] Spark ARM64 上的 zCore Counter 独立窗（K-05 D）

## 0. 变更摘要

承接 [K-05 D](../../roadmaps/autoos-kernel-ports.md#k-05) 与[设计 06 r11](../../design/06-low-power-devices-and-kernel-roadmap.md#spark-counter-window)。[PLAN-153](153-spark-zcore-arm64-native.md) 已交付静态 Auto ELF，[PLAN-158（原 PLAN-156）](158-spark-zcore-arm64-linux-abi.md) 已交付 GNU 动态装载、线程、进程回收与本地 IPC。本期（K-05 D）冻结同一套 AArch64 纯 Wayland `autonix-counter` 安装包与 `emit-aunix-a2r-app` / 安装校验入口，在 Aunix ARM64 KVM 与独立引导的 ARM64 zCore（TCG 参照 + KVM 正式验收）上验证真实显示输出、真实 QMP 输入交互（`0 → 1 → 2 → Reset 0 → 关窗 → 新进程重开 0`）、安装预检与单字节篡改拒绝，以及 A/B 静态原件回归。RQHost 窗口、自动拉起与断连留给下一计划 K-05 E。

## 1. 目标

1. 冻结同一份 AArch64 纯 Wayland（无 X11 `NEEDED`）`autonix-counter` 安装包、发行记录、安装校验/启动入口、GNU/Wayland/字体运行库闭包，以及基于 `experiments/zcore/display/compositor.c` 构建的 ARM64 单窗 Wayland 合成器。
2. 在 Aunix ARM64 KVM（COSMIC/Wayland 或单窗对照）中以同一冻结包完成 `--verify-only`、单字节篡改拒绝及独立窗真实交互（`0 → 1 → 2 → Reset 0 → 关窗 → 重开 0`），建立基准像素、日志与退出回收对照。
3. 在独立 ARM64 zCore（14 份基线补丁 `0001～0014` 之上按首错增量适配）接通 QEMU `virt` VirtIO-MMIO GPU（`/dev/fb0` 含刷新）与 VirtIO-MMIO Tablet/Keyboard（`/dev/input/event0` + GIC-400 SPI 中断），并补齐 Wayland 事件循环与图形应用所需的 Linux 系统调用（`memfd_create` / seals、`epoll_*`、`eventfd2`、`timerfd_*`、`socketpair`、目录类型、`ioctl`、按需只读页映射等）。
4. 在同一清单下完成独立 ARM64 zCore TCG 对照与连续三次 zCore KVM 冷启动独立窗交互、安装预检与坏包拒绝、静态 `hello-ac.elf` 回归及离线证据变异反例，为 K-05 E（RQ 窗及 ≤10.000 s 收紧门禁）提供可复用底座。不修改 `docs/specs/release/linux-app-launch.md` 公共合同，不改其他仓源码或脏工作树，不宣称多窗口桌面、DRM/硬件加速、SMP、低功耗或实机驱动可用。

## 2. 架构方案

```text
固定源码（auto-ui / auto-lang / auto-os）与 P156 Nix glibc-2.42-100 / wayland-1.25.0 闭包
  → 一次制备 → 冻结 AArch64 autonix-counter 包 + release 清单 + 校验启动器 + ARM64 compositor + 静态 hello
  ├─ Aunix KVM   原基盘 root.raw + 独立写层 + 只读 vdb → 纯 Wayland Counter 独立窗基线与预检正反例
  └─ zCore ARM64 14 补丁起点（0001～0014）→ 按首错追加图形/输入/事件循环补丁 → 内嵌只读 SFS + EFI 盘
       │  QEMU virt: virtio-gpu-device (/dev/fb0) + virtio-tablet-device (/dev/input/event0) + virtio-blk-device
       │  来宾内单进程 libwayland-server 合成器 (wl_shm → /dev/fb0, /dev/input/event0 → wl_pointer)
       ├─ 独立探针   fb0 写入与 QMP 截屏、event0 QMP 绝对坐标/点击、epoll/memfd/eventfd/timerfd/socketpair
       ├─ TCG 参照   Cortex-A72 + GICv2 → 独立窗交互与预检功能对照
       └─ KVM 正式   host + 用户态 GICv2 → 预检正反例、独立窗 0→1→2→Reset 0→关窗→重开 0（连续冷启）+ 静态回归
宿主仅通过 QMP 注入输入（input-send-event）与读取来宾显存（screendump），禁止透传宿主 Wayland/X11
```

## 3. 技术栈

- 只读基线来源：`P153=$HOME/autostack/plan-artifacts/plan-153/auto-os`，`P156=$HOME/autostack/plan-artifacts/plan-156/auto-os`。
- 本计划私有根：`P=$HOME/autostack/plan-artifacts/plan-159/auto-os`（当前账号独占 `0700`，在 `plan-artifacts/.retention/policy.json` 登记，禁止覆盖既有目录或跨仓符号链接）。

| 输入 | 固定身份与复核方式 |
|---|---|
| AutoOS 主线 | `auto-os@385c2c9b1b3ac86230ba5708f0e88169699479a7`（含 PLAN-153 `0001～0007` 树 `9c9c11e265e7ef7b6992bb23ef75d1be26d278b3` 与 PLAN-158 `0008～0014` 树 `9ab4e7ca01faecf91f12f67a232e2632dec48e0d`） |
| zCore 起点 | 上游 `8de51f4ee053bcaaf435897febf648bcb4d45479` + 14 份基线补丁（完整 diff SHA-256 `f0d6fa334fe080f1a8bfe5a52265374c1c26e0d5368fcd817295de70fd8f34e0`，同 `P156/repair01/c02/kernel.patch`）；`nightly-2026-09-01`、`MODE=debug`、`ARCH=aarch64 PLATFORM=qemu LINUX=1 TEST=1 SMP=1 LIBOS=` |
| 静态 Auto 原件 | `P153/hello/native/hello-ac.elf`（2464 B，SHA-256 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`）及原四项静态负例 |
| Aunix 基盘 | `auto-os-distro@1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，`P153/root-nix/store/04b0kbv9n7jplm5cr87vh4x3ia5fxprl-os103-cosmic/root.raw`（SHA-256 `99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236`） |
| Counter 与工具源 | 隔离克隆干净提交：`auto-ui@5c27078bae4ece765a2c86436734424bb83d3d08`（`master`）、`auto-lang@7a59952971fa5990d7da6f979082a1c702efd1f9`（`master`）、`auto-down@ec81459e1beb996235032d3f077124276cb858ab`、`auto-web@f5ea2536d59ec9147fb449eab28cabcbab81c5ae`、`auto-parser@ec94e23571cce8c454720160e29eb6a81109a027`。只读克隆至 `P/src/`，严禁触碰兄弟目录未提交 WIP |
| Nix GNU / Wayland 运行库 | 复用 `P156/root-nix/store` 锁定包：`glibc-2.42-100`（`ld-linux-aarch64.so.1`、`libc.so.6`）、`wayland-1.25.0`（`libwayland-server.so.0`、`libwayland-client.so.0`、`libwayland-cursor.so.0`、`libwayland-egl.so.1`）、`libffi-3.8.0`、`libxkbcommon-1.13.1`、`gcc-15.3.0-lib`、`freetype-2.14.3`、`fontconfig-2.17.1-lib`/`etc`、`dejavu-fonts-minimal-2.37`、`noto-fonts-cjk-sans-2.004`、`expat-2.8.5`、`zlib-1.3.2`、`libpng-apng-1.6.58`、`brotli-1.2.0-lib`、`bzip2-1.0.8`。实际链接闭包以 T-01 `readelf -d` 递归展开并冻结摘要为准 |
| QEMU 与工具 | 私有 QEMU 8.2.2（`819ec102…`）与 `qemu-img`（`a264dc2f…`）；确认支持 `virtio-gpu-device`、`virtio-tablet-device`、`virtio-keyboard-device`、QMP `screendump` 与 `input-send-event`。宿主 `wayland-scanner 1.22.0` 与 `wayland-protocols 1.45` 用于生成 `xdg-shell` / `xdg-decoration` 协议头 |

## 4. 需求分析与背景调查

1. **前置交付与可复用资产**：
   - [PLAN-158（K-05 C）](158-spark-zcore-arm64-linux-abi.md) 已验证 ARM64 zCore 直接执行 GNU PIE、共享库 `DT_RUNPATH`、pthread/TLS/futex、进程回收与 subreaper、Unix 流套接字、`SO_PEERCRED`、`SCM_RIGHTS`、共享映射与 `flock`。
   - [PLAN-142（K-02 x86_64）](142-zcore-x86-64-native-counter.md) 已验证同一套架构思路：在 zCore 来宾内以 [compositor.c](../../../experiments/zcore/display/compositor.c) 提供单窗 `libwayland-server`，经 `/dev/fb0` 输出、经 `/dev/input/event0` 接收 QMP 指针事件，客户端与启动器执行原始安装态 ELF；其 [0011～0014 补丁](../../../experiments/zcore/patches/) 提供了 `memfd`、`epoll`、`eventfd`、`timerfd`、`socketpair`、目录项类型及大只读段按需缺页等参考实现（移植到 ARM64 时按首错逐项验证，不直接照搬 x86_64 寄存器/PS2/APIC 逻辑）。
2. **zCore ARM64 现况勘察（基于 `P156/src/adapted`）**：
   - `drivers/src/virtio/gpu.rs`（`VirtIoGpu`）与 `drivers/src/virtio/input.rs`（`VirtIoInput`）已在源码树中，分别实现 `DisplayScheme`（`need_flush() == true`、`flush()`）与 `InputScheme`（`handle_irq()`、`EventListener<InputEvent>`）。
   - `linux-object/src/fs/mod.rs:165-192` 已在 `drivers::all_display()` 非空时自动注册 `/dev/fb0`、`/dev/input/eventX`、`/dev/input/mouseX`。
   - 缺口 1：`kernel-hal/src/bare/arch/aarch64/drivers.rs` 目前仅扫描 `VIRTIO_BASE` 第 0 槽的 `VirtIoBlk`，未枚举 QEMU `virt` 全部 `virtio-mmio` 槽位（`0x0a000000 + i * 0x200`，GIC-400 SPI 中断 `48 + i`），也未注册 `VirtIoGpu` 与 `VirtIoInput` 及其 IRQ。
   - 缺口 2：`linux-object/src/fs/devfs/fbdev.rs:write_at()` 写入显存后未调用 `if self.display.need_flush() { self.display.flush() }`，导致 VirtIO-GPU 不会向 QEMU 刷新扫描输出帧。
   - 缺口 3：`linux-syscall` 在 ARM64 14 补丁上尚缺 `memfd_create`、`epoll_create1/ctl/pwait`、`eventfd2`、`timerfd_create/settime`、`socketpair`、`ppoll`、`ioctl(FBIOGET_*)` 及 Wayland/Iced-tiny-skia 实际触发的其余系统调用（以 T-03/T-04 真实来宾首错为准）。
   - 缺口 4：zCore SFS 容量与内存——目前 `PLAN-158` 1 GiB RAM 中内核可用约 500 MiB，SFS 8.7 MiB。引入 `autonix-counter`（纯 Wayland `iced_tiny_skia`）、启动器、Wayland/字体运行库后，需实测 SFS 体积与来宾内存占用；若 1 GiB 不足，按需在设计范围内调整单核 RAM（如 2 GiB，记录实测空闲页数与增量）。
3. **纯 Wayland Counter 与安装校验入口**：
   - `auto-ui-runtime/Cargo.toml` 默认不启用 `linux-x11` 即为纯 Wayland + `iced_tiny_skia` 软件渲染（经 `wl_shm` 提交帧，零 GPU/Vulkan/X11 依赖）。
   - 使用与 [Linux 安装态合同](../../specs/release/linux-app-launch.md) 及 [counter-iteration.md](../../../../auto-ui/docs/guides/counter-iteration.md) 一致的 `emit-aunix-a2r-app`（`--package-target spark-arm64-dev`，含 `verify` 与 `launch-dev --render-mode independent`）或轻量化纯 Wayland 启动器，以 `packages/counter/package-manifest.json` + `counter.release.json` + `bin/autonix-counter` 的真实安装态校验先于子进程创建（`spawns == 0` 拒绝单字节篡改）。在 T-01 实测确认目标工具与 Counter ELF 的实际 `PT_INTERP` 与 `NEEDED` 闭包并锁定。
4. **用户已批准授权（2026-12-31）**：
   - 范围：闭环 K-05 核心五阶段（完成 D 独立窗与 E RQ 窗并归档推送）；StarryOS ARM64 与选板实机留作独立分支线；WFI 债务 `zcore-arm64-153` 单独跟踪。
   - 时限：详见 §10 专项计时规则。

## 5. 详细设计

### 5.1 制备、冻结与双端载荷

1. 新实验目录 `D=experiments/zcore/arm64/window`。仅 `D/prepare.py` 执行显式编译（使用开发/调试或受控目标工具链配置，明确记录构建参数、锁文件与耗时）；所有运行、检查、单测与反例脚本零隐式编译。
2. **AArch64 Counter 与运行库闭包**：
   - 从固定提交的只读隔离克隆构建 `emit-aunix-a2r-app` 与 `002-counter` 目标包（`aarch64-unknown-linux-gnu`，纯 Wayland，禁用 `linux-x11`），通过 Nix `gcc-wrapper-15.3.0` / `glibc-2.42-100` 链接或 `patchelf`/原生 Nix 链接确保 `PT_INTERP` 指向固定 `/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1`、`NEEDED` 全部解析自锁定 Nix store 路径，零 X11 依赖，两端（Aunix 与 zCore）逐字节执行同一 `autonix-counter` 与安装校验启动器。
   - 构建 ARM64 单窗合成器 `compositor`（基于 `experiments/zcore/display/compositor.c` 适配 ARM64 与可配置分辨率/协议日志标签 `OS159_DISPLAY`，链接锁定 Nix `libwayland-server.so.0` + `libffi.so.8` + `glibc-2.42-100`）。
   - 冻结一份只读良包 `counter/` + `counter.release.json`，以及一份单字节篡改 ELF 的独立受控坏包 `counter-bad/`（仅改 1 字节填充/内容，记录精确差异偏移与双摘要）。
   - 保留 `P153/hello/native/hello-ac.elf` 静态原件，不重新编译。
3. **Aunix KVM 对照**：
   - 复用固定 Aunix `root.raw`（独立 qcow2 写层，启动前后校验完整基盘 SHA-256 不变），只读 `vdb` 携带同一份冻结 `counter`、`counter-bad`、校验启动器、`hello-ac.elf` 与 `compositor`（或在 COSMIC Wayland 会话内直接运行同一冻结包，同时记录真实画面、PID、`/proc/<pid>/maps`、点击序列 `0 → 1 → 2 → Reset 0 → 关窗 → 重开 0`、退出码与零残留）。
4. **zCore ARM64 适配与设备装配**：
   - 补丁存放在 `D/patches/`（编号从 `0015` 起按序累积于 `0001～0014` 之上），每次从干净上游 `8de51f4` 独立索引重放并校验全量二进制 diff。
   - **驱动补丁**：枚举 QEMU `virt` `virtio-mmio` 槽位（跳过空槽，按 `device_id` 识别 `VirtIoBlk`/`VirtIoGpu`/`VirtIoInput`），在 GIC-400 注册 `VirtIoInput` 对应 SPI IRQ，在 `FbDev::write_at` 与必要 ioctl 路径调用 `display.flush()`，并输出可校验的设备初始化日志（分辨率、格式、输入设备号与 IRQ）。
   - **事件循环与图形 ABI 补丁**：按真实首错逐项补齐 `memfd_create` + seals、`epoll_create1/ctl/pwait`、`eventfd2`、`timerfd_create/settime`、`socketpair`、`ppoll`/`pselect6`、`getdents64` d_type、`fstat`/`statx`/`faccessat`、`clock_gettime` 及按需只读文件页映射等。每份补丁须有修改前首错日志与相邻正例对照。
   - **QEMU 设备参数**：zCore ARM64 图形配置采用 `-machine virt,gic-version=2[,kernel-irqchip=off]`、`-device virtio-gpu-device`、`-device virtio-tablet-device`、`-device virtio-keyboard-device`、`-display none`、`-nic none`、`-qmp unix:qmp.sock,server=on,wait=off`、`-serial stdio`；宿主只经 QMP `input-send-event` 注入鼠标绝对坐标/点击（与按键）并经 `screendump` 截屏读回 PPM/PNG 校验像素与数字变化。

### 5.2 独立窗交互与取证契约

- 启动顺序：来宾监督器创建独占 0700 运行目录（UID/GID 1000），先启动 ARM64 `compositor`，等待串口打印 `OS159_DISPLAY ready`（含分辨率、fb0/event0 就绪状态）。
- 预检正反例：先以 `--verify-only` 验证良包（退出 0，无子进程），再以同一命令验证 `counter-bad`（退出非 0，明确摘要不符错误，无子进程）。
- 独立窗完整流程：
  1. 以安装态入口启动 `counter`（`--render-mode independent`），等待 `OS159_DISPLAY frame` 首帧提交（记录客户端 PID、UID 1000、缓冲区尺寸、内容区原点与关闭钮中心），通过 QMP `screendump` 截取 `frame_0.png`（初始值 `0`）。
  2. 通过 QMP `input-send-event` 依次点击 `+` 两次（每次等新帧提交并截屏 `frame_1.png`、`frame_2.png`），点击 `Reset` 一次（等新帧提交并截屏 `frame_reset.png`），再点击合成器右上角关闭钮（按下并释放于按钮内，合成器发送 `xdg_toplevel.close`，客户端正常退出 0 且由监督器 `wait` 回收，截屏 `frame_closed.png`）。
  3. 用同一只读良包第二次启动 `counter`（新进程 PID ≠ 首次 PID），等待首帧提交并截屏 `frame_reopen.png`（状态回到 `0`，与 `frame_0.png` 内容区像素一致），再次点击关闭钮正常退出并回收。
  4. 核对窗口内 `Counter: 0 / 1 / 2 / 0 / 0` 真实渲染差异（通过客户区数字区域像素摘要/差异校验：0 ≠ 1 ≠ 2，Reset 0 == 初始 0 == 重开 0，且确认无 RQHost 进程或 RQ socket 创建）。
- 静态回归：每轮完整批次仍执行原 `hello-ac.elf`（14 字节 `48656c6c6f2c20776f726c64210a`、stderr 空、双 EOF、退出 0）。

### 规范增量

无 SD 增量。`docs/specs/release/linux-app-launch.md` 公共安装与启动合同保持不变，本期仅在 ARM64 实验目录验证既有合同。交付后同步更新设计 06、K-05 D 路线状态、复跑说明、执行报告、独立复审报告与 `DEBTS.md`。

## 6. 测试设计

*(以下用例立项时均未执行，按任务依次取得实测证据。)*

### 6.1 用例与判据

| 编号 / 验收 | 正例与原始观测 | 必须区分的反例或边界 |
|---|---|---|
| V-01 · AC-01 冻结输入 | 校验 14 补丁基线 + D 新增补丁从干净上游 `8de51f4` 逐份 `--whitespace=error` 重放一致；校验 `autonix-counter`、启动器、`compositor`、Nix 运行库闭包均为 ELF64 AArch64、零 X11 `NEEDED`、双端 SHA-256 一致、SFS 与 EFI 回读吻合 | 篡改清单架构、替换 Counter 1 字节、引入 X11 `NEEDED`、使用旧 SFS 或未重放补丁，准入检查在启动前拒绝 |
| V-02 · AC-02 驱动与事件探针 | 在独立 zCore（TCG 与 KVM）验证 `VirtIoGpu` `/dev/fb0` 写入后经 QMP `screendump` 读回精确测试色块像素；验证 QMP `input-send-event` 经 `VirtIoInput` + GIC-400 SPI IRQ 投递至 `/dev/input/event0`；验证 `memfd`+seals、`epoll`、`eventfd`、`timerfd`、`socketpair` 最小探针通过 | 未刷新显存（黑屏）、未接通输入中断（读空）、非法 seal/epoll fd 误成功均须被探针与检查器拒绝 |
| V-03 · AC-03 安装预检 | 两端对只读良包执行 `--verify-only` 退出 0 且零应用子进程；启动记录与包/发行清单摘要一致 | 单字节篡改 `counter-bad` 在两端均于创建子进程前非零拒绝（`spawns == 0`），不出现窗口或进程执行日志 |
| V-04 · AC-04 Aunix 独立窗对照 | Aunix ARM64 KVM 以同一冻结包完成独立窗 `0 → 1 → 2 → Reset 0 → 关窗 → 新 PID 重开 0 → 关窗`，记录各步截图、点击、PID、`/proc/<pid>/maps`（含纯 Wayland 库映射，无 X11）、退出 0 与基盘不变 | 缺画面变化、未启动真实冻结 ELF、带 `DISPLAY` 或残留进程均判失败 |
| V-05 · AC-04 zCore 独立窗（TCG + KVM） | 同一冻结包与清单在独立 zCore TCG（1 轮）与 zCore KVM（连续 3 次全新冷启动）完成完整独立窗序列 `0 → 1 → 2 → Reset 0 → 关窗 → 新 PID 重开 0 → 关窗`，核对 `OS159_DISPLAY` 首帧/点击/关闭、QMP 截屏像素（`0 ≠ 1 ≠ 2`，`Reset == 初值 == 重开`）、UID 1000、PID 变化、真实 `wait` 退出 0、无 RQHost 接管及正常关机 | 启动失败、无首帧、点击不生效、数字不递增或复位失败、关闭钮拖出取消误关闭、重开复用旧状态/旧 PID、合成器或客户端未回收均判失败 |
| V-06 · AC-05 静态原件回归 | 每轮完整 zCore（TCG + KVM 3 轮）执行原 `hello-ac.elf`，stdout 精确 14 字节 `48656c6c6f2c20776f726c64210a`、stderr 空、双 EOF、退出 0 | 保留原静默伪零/错输出拒绝断言 |
| V-07 · AC-06 离线证据复算与反例 | 离线复算器校验全部轮次 QMP 布尔字段（`present=true`，仅 TCG `enabled=false`）、互异 QEMU PID、PL011 重拆、分阶段时限、全套截图摘要、像素状态机、事件顺序与关机 | 在隔离副本逐次变异：错清单、跨批拼接、重复 PID、KVM `enabled=false`、删除/互换截图（如用 `frame_0` 冒充 `frame_1`）、篡改点击事件、删除重开新 PID、删去坏包拒绝记录、伪造超限阶段计时——每项确认变异生效并按目标断言拒绝 |

### 6.2 批次、命令与阶段责任

- 正式批次串行执行（均等整机空闲并留存负载快照，不中断其他计划）：
  1. `aunix`：Aunix ARM64 KVM（V-03 预检正反例 + V-04 独立窗完整序列 + V-06 静态 `hello` + 正常断电）
  2. `tcg`：zCore ARM64 TCG（V-02 探针 + V-03 预检正反例 + V-05 独立窗完整序列 + V-06 静态 `hello` + 正常关机）
  3. `kvm1`、`kvm2`、`kvm3`：zCore ARM64 KVM 连续三次全新冷启动（同 `tcg` 全量要求，独立 QEMU 进程、QMP、随机挑战、新盘副本）
- 阶段责任：`work` 完成 T-01～T-09 与全部正反例、报告及文档更新；`review` 由独立只读上下文在稳定提交上复查补丁/代码并在新目录独立重跑完整矩阵与离线反例；`merge` 核对主线同步、子模块健康、归档链接、清理实施树及清理后主检出复算并推送 `origin/main`。

<a id="ac"></a>

## 7. 验收标准

| ID | 必须同时满足的结果 | 覆盖 |
|---|---|---|
| AC-01 | 冻结 AArch64 纯 Wayland `autonix-counter`、校验启动器、ARM64 `compositor`、Nix 运行库闭包与增量补丁可独立重放且双端逐字节一致 | V-01 |
| AC-02 | ARM64 zCore 接通 `VirtIoGpu`（`/dev/fb0`+刷新）、`VirtIoInput`（`/dev/input/event0`+IRQ）及图形事件循环最小系统调用，实机探针与反例成立 | V-02 |
| AC-03 | 两端对只读良包预检通过（零子进程），对单字节篡改坏包在创建子进程前拒绝 | V-03 |
| AC-04 | 同一冻结 Counter 在 Aunix KVM、zCore TCG 与连续三次 zCore KVM 冷启动中均完成真实独立窗交互（`0 → 1 → 2 → Reset 0 → 关窗 → 新 PID 重开 0`），具备真实 QMP 输入、截屏像素区分与回收证据 | V-04、V-05 |
| AC-05 | 静态 Auto `hello-ac.elf` 回归在完整运行中保持 14 字节精确输出、空 stderr 与正常退出 | V-06 |
| AC-06 | 满足 §10 专项时限与离线 ≤10.000 s 门禁，离线复算器与隔离变异反例全部生效，无隐式编译，文档与债务更新齐备 | V-01～V-07、§10 |

## 8. 执行步骤

所有九项均为 `owner_stage: work`，已获用户授权。唯一实施树 `~/autostack/.wt/os-159/auto-os`，分支 `plan-159-dev`，私有根 `P=~/autostack/plan-artifacts/plan-159/auto-os`（在 `policy.json` 登记）。其他仓只读克隆至 `P/src/`，禁止跨仓链接或改动兄弟目录 WIP。

- [x] T-01 冻结 ARM64 Counter、校验启动器、单窗合成器与运行库闭包。在 `P` 登记私有范围并从固定提交隔离制备 AArch64 纯 Wayland `autonix-counter` 良包/坏包、校验启动器与 ARM64 `compositor`，记录 `readelf -lWd` 全量 Nix 库闭包与 SHA-256，编写 `D/prepare.py`（payload）与输入准入检查。V-01、AC-01。
- [x] T-02 建立 Aunix ARM64 KVM 对照。在 Aunix KVM 独立写层 + 只读 `vdb` 上运行冻结良包/坏包预检、独立窗完整交互（`0 → 1 → 2 → Reset 0 → 关窗 → 重开 0`）与静态 `hello`，冻结像素与日志基线。V-03、V-04、V-06、AC-03～AC-05。
- [x] T-03 适配 zCore ARM64 VirtIO-MMIO GPU 与 Input 驱动。基于 14 补丁起点在 `D/patches/` 新增 `0015-virtio-display-input.patch`，枚举 QEMU `virt` VirtIO-MMIO 槽位、注册 `VirtIoGpu`/`VirtIoInput` 及 GIC-400 SPI 中断并在 `FbDev::write_at` 调用 `flush()`，以最小来宾探针在 TCG/KVM 实证 `/dev/fb0` 色块经 QMP `screendump` 读回、QMP `input-send-event` 经 `/dev/input/event0` 到达。V-02、AC-02。
- [x] T-04 适配 Wayland 事件循环与图形 ABI 补丁。基于 T-03 按实机首错在 `D/patches/` 增量补齐 `memfd_create`+seals、`epoll_*`、`eventfd2`、`timerfd_*`、`socketpair`、`ppoll`、目录项类型及只读文件缺页等，以最小探针逐项验证正反例。V-02、AC-02。
- [x] T-05 跑通来宾单窗 Wayland 合成器与安装预检。在 zCore 内嵌 SFS 装配 ARM64 `compositor`、冻结 Counter 良包/坏包、校验启动器与 Nix 运行库闭包；实证 `OS159_DISPLAY ready` 及良包/坏包 `--verify-only` 正反例。V-01、V-03、AC-01、AC-03。
- [x] T-06 跑通 zCore ARM64 Counter 独立窗完整交互（首帧、点击、复位、关窗、重开）。解决 Counter 实际运行首错，在 zCore KVM 与 TCG 上通过 QMP `input-send-event` + `screendump` 实证 `0 → 1 → 2 → Reset 0 → 关窗 → 新 PID 重开 0` 与进程回收。V-05、AC-04。
- [x] T-07 实现正式运行器、离线复算器与隔离变异反例。新增 `D/run.py`、`D/check.py`、`D/controls.py`、`tests/test_zcore_arm64_window.py`，覆盖像素状态机区分、QMP 布尔/PID/PL011、事件顺序、时限断言与全套离线变异反例（每条离线命令 ≤10.000 s）。V-07、AC-06。
- [x] T-08 干净重放补丁并执行正式全套验收批次。在整机空闲下从干净上游 `8de51f4` 重放全部补丁冻结最终清单，串行完成 Aunix KVM + zCore TCG + 连续 3 次 zCore KVM 正式批次、离线复算、隔离反例与单测，全部满足 §10 时限。V-01～V-07、AC-01～AC-06。
- [x] T-09 编写复跑说明、执行报告与文档更新。提交 `D/README.md`、`D/patches/README.md`、`docs/reports/plan-159.md` 及设计 06、K-05 路线与 `DEBTS.md` 更新，自查链接与工作树清洁，转 `execution_done` 交独立复审。AC-06。

## 9. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2026-12-31 | new | PLAN-159 | 1 | pass | work（已获用户授权闭环 K-05 D/E 及 §10 专项计时，立即创建 `.wt/os-159` 并从 T-01 开始） |
| 2026-12-31 | work | PLAN-159 | 1 | execution_done | review（9/9 任务完成，正式 5 轮批次 `formal01`、离线复算 0.741 s、14 项变异反例 1.383 s、单测 5/5 0.171 s 全部通过） |
| 2026-12-31 | review | PLAN-159 | 1 | pass | merge（独立只读复审 `52db1e1` 零阻断通过，独立五轮 `review159-01`、离线复算 0.721 s、反例 14/14 1.401 s、7 帧视觉核验全通，见[终审报告](../../reviews/plan-159.md#review-01)） |
| 2026-12-31 | merge | PLAN-159 | 1 | archived | 已合入 `main`、归档、清理 `.wt/os-159` 并完成主检出复算；保留 `OS-159-HOLD` 供 K-05 E 复用 |

2026-12-31 · stage: new · PLAN-159 r1 · 源基线 `auto-os@385c2c9b1b3ac86230ba5708f0e88169699479a7`（已推送 `origin/main`），承接已归档的 PLAN-158（K-05 C）。已核对文档结构、任务与验收编号、相对路径及 §3 固定源提交。尚未执行任何实施或复审。

2026-12-31 · stage: work · PLAN-159 r1 · 基线 `a605df027d38826f190a7aadbe16a9ae80891171`，语义摘要 `b22f69a1507578dd7185cf647f85320c2e215eaefe9598a88c83550d785ca979`。于 `~/autostack/.wt/os-159/auto-os`（分支 `plan-159-dev`）启动实施，私有根 `P=~/autostack/plan-artifacts/plan-159/auto-os` 已登记。当前会话具备 `/dev/kvm` 读写权限，未变更 ACL。

## 10. 待澄清事项

- **2026-12-31 用户批准 K-05 D/E 范围、时限与推送规则**：
  1. 范围：闭环 K-05 核心五阶段（完成 D 独立窗与 E RQ 窗并归档推送）；StarryOS ARM64 与选板实机留作独立分支线；WFI 债务 `zcore-arm64-153` 保持独立跟踪。
  2. 专项计时（本期 K-05 D）：整机冷启动及其运行包装按每轮 **QMP ≤ 10 s、Aunix KVM ≤ 180 s、zCore TCG ≤ 60 s、zCore KVM ≤ 30 s、回收 ≤ 5 s** 分阶段判定（不可借用余量，保留各阶段与总墙钟）；普通离线单测、离线复算与反例包装命令仍严格 **≤ 10.000 s**。下一计划 K-05 E 将进一步把 zCore KVM 每例收紧至 **≤ 10.000 s** 且自动 RQHost 监听 **≤ 5 s**。
  3. 推送：PLAN-158 已推送 `origin/main`；本计划经独立复审、合入、归档与清理后按同样口径推送 `origin/main`。
- **实施期技术核实**：T-01 实测确认纯 Wayland `autonix-counter` 与安装校验启动器的完整 `NEEDED` 闭包与实际 SFS/RAM 需求；T-03/T-04 按真实首错锁定新增补丁清单。若遇超出本计划授权范围的架构变更（如修改 `auto-ui`/`auto-lang` 产品源码或更改公共启动规范），先停下说明原因并另获确认。
