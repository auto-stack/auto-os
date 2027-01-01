# AutoOS 现有内核适配路线

2026-12-30 · [设计 06 §1.1](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports) · [Linux 安装态应用合同](../specs/release/linux-app-launch.md)

**x86_64 先验证 StarryOS，再验证 zCore。ARM64 从 Spark 上的 zCore 原生程序开始。** 应用层用两份现有程序回答两个问题。Auto 编译器生成的静态程序能否直接执行？带动态库、图形和输入依赖的 AutoUI 应用能否完成一次真实交互？Linux 继续作为发行主线和行为对照。这里只跟踪现有内核的适配，ESP32 RTOS 与自研 MMU 内核沿用[设计 06 §4](../design/06-low-power-devices-and-kernel-roadmap.md#4-自研内核与兼容范围)的里程碑。

| 阶段 | 交付范围 | 启动条件 | 状态 |
|---|---|---|---|
| [K-01](#k-01) | StarryOS x86_64 QEMU，Auto 原生程序和 AutoUI Counter | 使用已冻结的 Linux 应用与上游 QEMU 配置 | [PLAN-125](../plans/archive/125-starryos-x86-64-native-counter.md) 已通过 · [报告](../reports/plan-125.md) · [复审](../reviews/plan-125.md) |
| [K-02](#k-02) | zCore 独立内核，复用首期应用与对照 | K-01 已通过，[可复跑用例](../../experiments/starryos/README.md)已交付 | [PLAN-142](../plans/archive/142-zcore-x86-64-native-counter.md) 已通过并归档 · [报告](../reports/plan-142.md) · [复审](../reviews/plan-142.md) |
| [K-03](#k-03) | AutoOS 桌面、应用与本地服务 | 对应内核通过应用验收，先在 StarryOS 上开展 | [PLAN-144](../plans/archive/144-starryos-desktop-session.md) · Weston 会话已归档，[K-03B](#k-03b) 普通用户会话已归档 |
| [K-04](#k-04) | Aunix 系统启动、登录与恢复 | StarryOS 完成 K-03，发行仓锁定系统输入 | 候选 |
| [K-05](#k-05) | Spark ARM64 来宾与后续设备 | K-02 提供行为基线，Aunix 提供同架构 Linux 对照 | 核心五阶段 A～E、轨道 1 全部三项（[PLAN-161](../plans/archive/161-spark-zcore-arm64-wfi-wakeup.md) / [PLAN-162](../plans/archive/162-spark-zcore-arm64-writable-session.md) / [PLAN-163](../plans/archive/163-spark-starryos-arm64-replay.md)）与轨道 2 Phase 1–2（[PLAN-164](../plans/archive/164-spark-native-drm-wayland-compositor.md) / [PLAN-165](../plans/archive/165-spark-compositor-phase2.md)）全部终审归档；后续转向轨道 3（自研 MMU 内核原型）与实机选板 |

K-01、K-02 已归档。K-03 先复用 K-01 的 x86_64 QEMU 和 D06 r05 载荷。StarryOS 上的 Weston 会话、自有合成器直驱输出和 zCore 会话分别记录。K-04 仍为候选。K-05 核心五阶段（A～E）已全部独立终审并归档（[PLAN-160 报告](../reports/plan-160.md) · [终审通过](../reviews/plan-160.md#review-01)）。

<a id="k-01"></a>

## K-01 · 在 StarryOS 上运行两个真实程序

AutoOS 负责装配与验证。用同一份 x86_64 `hello-ac.elf` 在 Aunix 和 QEMU 引导的 StarryOS 来宾中执行，逐字节对比输出和退出状态。再用 [D06 Counter](../reports/plan-109-freeze.json) 验证动态加载、本地进程通信和窗口交互。独立窗与 RQ 窗分别从零开始，用来宾输入连续递增、复位、关闭、重开。保留应用摘要、来宾内核身份、串口、截图和进程记录。

**已通过**　2026-12-26 在 TGOSKits `79fe5091`、QEMU/KVM q35、最小 Weston 会话下完成。Aunix 和 StarryOS 的原生输出均为 14 字节，独立窗及 RQ 窗均从 0 增至 2，复位、重开后回到 0。自动宿主回收和显式断连均通过。保留[机型、首帧与会话回收限制](../plans/DEBTS.md#starryos-qemu-125)。本次结果只覆盖 K-01。

**退出条件**为 [PLAN-125 §7](../plans/archive/125-starryos-x86-64-native-counter.md#7-验收标准) 全部通过。仅看到 shell、上游演示、静态首帧或其中一个窗口模式时，分项记录结果。首期只声明指定内核、架构与应用组合的能力。

<a id="k-02"></a>

## K-02 · 在 zCore 上复测相同工作负载

[PLAN-142](../plans/archive/142-zcore-x86-64-native-counter.md) 固定 x86_64、ELF 摘要和交互步骤，使用 [zCore 的 Linux 兼容模式](https://github.com/rcore-os/zCore/blob/master/README-arch.md)独立引导来宾。上游原版在固定地址 ELF 上取指失败。[本地适配版](../../experiments/zcore/README.md)可直接运行原生程序，并由冻结的安装入口分别启动 Counter 独立窗和 RQ 窗。两种模式都已观察到 0 → 1 → 2 → 重置 0、关闭和新进程重开为 0。

来宾以 UID 1000 运行，使用 Unix 套接字、对端凭据、传 fd、共享映射和事件循环。来宾内 Wayland 合成器写入 fb0，PS/2 接收 QMP 输入。自动 RQHost 在末窗关闭后由监督进程回收，显式宿主收到 SIGTERM 后客户端报告 HostLost 并退出。T-07 连续两轮共 20 次冷启，自动宿主四次监听耗时 118～152 毫秒，完整单例最长 9.229 秒。T-08 已[独立复核](../reviews/plan-142.md)冻结输入、运行记录和反例。详见[阶段实测](../reports/plan-142.md)与[兼容范围](../plans/DEBTS.md#zcore-qemu-142)。

上游 x86_64 裸机路径使用 Make、rboot 和 SFS。先用原版内核定位固定地址 ELF、动态装载和系统调用差异，再分别核验 framebuffer、输入与合成器。使用原包和来宾内的窗口，保留上游与适配版的分项证据。

**退出条件**为独立内核通过与 K-01 相同的应用测试。仅在宿主 LibOS 成功、关闭身份检查或改用另一种传输的实验均单独记录。若缺少必要的内核接口或显示驱动，登记阻断并安排修复，保持对应项未通过。

<a id="k-03"></a>

## K-03 · 从单个窗口扩展到桌面会话

**StarryOS 初次会话实测**　[PLAN-144](../plans/archive/144-starryos-desktop-session.md) 在 x86_64 QEMU 的 Weston 中完成首次桌面会话验证，已通过[独立复审](../reviews/plan-144.md)。冻结工具缺少 Shell 入口，补充同源编译的 Shell 程序后完成同次启动、双窗读写、PTY、设置服务重启和退出。范围限于 root 实验会话。普通用户进展见下文，自有合成器直驱与 zCore 桌面尚未验证。见[实测报告](../reports/plan-144.md)、[复跑入口](../../experiments/starryos/session/README.md)及[已知限制](../plans/DEBTS.md#starryos-session-143)。

先在 StarryOS 来宾的 Wayland 会话启动 AutoOS Shell 与 RQHost。用 Launcher 启动 Notes 和 Explorer，验证切窗与输入归属、保存后重开、关闭一个应用后另一个仍可操作。再接 AutoTerm 的 PTY 和设置服务的本地请求，验证服务重启后恢复。每个内核单独保留结果，复用 [Aunix 已验业务](../reports/plan-109.md)作为对照。

**退出条件**为一次完整的启动、并发操作、数据回读和会话退出，且进程、窗口和输入均可核对。使用 Weston 的会话与 AutoOS 自有合成器接管物理输出分别验收。

<a id="k-03b"></a>

### K-03B · 普通用户的 StarryOS 桌面

[PLAN-151](../plans/archive/151-starryos-desktop-usability.md) 从一次性 root 会话推进到开机自动进入普通用户桌面。先验证可写系统盘、Shell 图标与安装菜单，再核对独立窗、RQ 窗、笔记、终端和设置。以同盘关机再开机后读回用户内容和可重复装配为退出条件。自有合成器直驱和 zCore 桌面仍分别验收。

**[独立复审通过](../reviews/plan-151.md)，已归档。**　[独立发行目标](../../../auto-os-distro/docs/plans/OS-151.md) 以 K-01 和冻结 D06 r05 为输入，r02 两次制包一致。[新盘实测](../reports/plan-151.md#r02-修复后的验收)验证了六个应用、两种窗口、同盘关机重启的业务数据和顶部 Dock。设置页高亮、运行中即时移动、末窗状态、退出记录校验及登录边界保留在[债务台账](../plans/DEBTS.md#starryos-usability-151)。

<a id="k-04"></a>

## K-04 · 组合 Aunix 用户空间和 StarryOS

由发行仓准备隔离系统盘，从 [StarryNixOS 的 Stage-2 验收记录](https://github.com/rcore-os/tgoskits/blob/dev/apps/starry/nixos/compatibility.md#L50-L103)起步。比对双方 Nix 输入和系统服务，逐步加入用户登录、设备发现、D-Bus、会话管理及已验应用。先确认系统初始化的挂载错误是否影响所选配置，再验正常重启、数据保留和回到已知可用的 Linux 版本。

**退出条件**为锁定的系统盘可冷启至目标会话，普通用户完成 K-03，重启和恢复后读回同一数据。安装器、在线升级和硬件认证分别确定支持范围。

<a id="k-05"></a>

## K-05 · 在 ARM64 上复验并选择设备

[设计 06 §1.2](../design/06-low-power-devices-and-kernel-roadmap.md#spark-arm64)把 ARM64 的构建与验证放在 Spark。Windows 端保留 x86_64 回归。K-05 A～E 五阶段及轨道 1 全部三项深化（[PLAN-161 真实 WFI 唤醒与 GICv3 适配](../plans/archive/161-spark-zcore-arm64-wfi-wakeup.md)、[PLAN-162 zCore 可写块盘与多应用桌面会话](../plans/archive/162-spark-zcore-arm64-writable-session.md)、[PLAN-163 StarryOS ARM64 K-01 → K-03 零补丁复验](../plans/archive/163-spark-starryos-arm64-replay.md)）均已通过独立终审并归档。

| 阶段 | 依赖与工作 | 退出条件 | 状态 |
|---|---|---|---|
| A · ARM64 对照 | 从 [Aunix 记录](../reports/plan-113.md)恢复 Linux 来宾，锁定工具、固件与 Auto 编译输入 | 生成静态 AArch64 ELF，Aunix KVM 来宾直接执行，留下制品摘要、双流和退出记录 | [PLAN-153](../plans/archive/153-spark-zcore-arm64-native.md) Aunix KVM 通过，已归档 |
| B · zCore 独立启动 | 复用 A 的原生程序，先用单核 TCG 定位，再以 KVM 验收 | 同一 ELF 在独立 zCore 上结果一致，连续三次 KVM 冷启动通过，[首期正反例](../plans/archive/153-spark-zcore-arm64-native.md#ac)全部满足 | TCG 通过，KVM 冷启 3/3，五项真实反例通过，已归档 |
| [C · Linux 兼容接口](../design/06-low-power-devices-and-kernel-roadmap.md#spark-linux-abi) | 沿用 A、B 的同架构对照，锁定 GNU 加载器、库和动态探针 | 同一套制品在 Aunix KVM、zCore TCG 和连续三次 zCore KVM 冷启中通过动态装载、TLS、线程、futex、进程回收、Unix 对端身份、传 fd、共享映射、单实例锁的正反例及联合验证 | [PLAN-158 r1（原 PLAN-156）](../plans/archive/158-spark-zcore-arm64-linux-abi.md#ac) [终审通过](../reviews/plan-158.md#review-03)，已归档（[报告](../reports/plan-158.md) · [受测边界](../plans/DEBTS.md#zcore-arm64-156)） |
| [D · Counter 独立窗](../design/06-low-power-devices-and-kernel-roadmap.md#spark-counter-window) | C 通过后，核实 ARM64 安装入口、显示设备、合成器和输入回路 | 同一应用在 Aunix 与 zCore 均有真实画面和输入，0 → 1 → 2 → 复位 0，关闭后由新进程重开为 0 | [PLAN-159 r1](../plans/archive/159-spark-zcore-arm64-counter-window.md#ac) [终审通过](../reviews/plan-159.md#review-01)，已归档（[报告](../reports/plan-159.md) · [受测边界](../plans/DEBTS.md#zcore-arm64-159)） |
| [E · Counter RQ 窗](../design/06-low-power-devices-and-kernel-roadmap.md#spark-counter-rq) | 复用 D 的制品和操作，增加 RQHost 自动启动、显式断连、末窗回收 | 复跑 [K-02 用例](../reports/plan-142.md)，两轮各 9 例、10 次冷启，自动监听 ≤ 5 秒，含准备与清理每例 ≤ 10.000 秒 | [PLAN-160 r1](../plans/archive/160-spark-zcore-arm64-counter-rq.md#ac) [终审通过](../reviews/plan-160.md#review-01)，已归档（[报告](../reports/plan-160.md) · [受测边界](../plans/DEBTS.md#zcore-arm64-160)）— **K-05 A～E 全部闭环** |

A、B 已共同交付。C 先在 Aunix 取得直接装载和进程通信的预期，再在只含 A、B 补丁的 zCore 上复现差异。验收时保留静态回归和正常关机。C 的接口验证不计作出窗。D、E 根据前一阶段实测分别立项，E 的窗口时限保持不变。

**其他验证线与轨道 1 深化序列。** 核心五阶段（A～E）闭环后，轨道 1 按以下顺序推进：
1. **zCore ARM64 WFI 空闲唤醒与 GICv3 适配**（[PLAN-161 r1](../plans/archive/161-spark-zcore-arm64-wfi-wakeup.md) [终审通过](../reviews/plan-161.md#review-01)，已归档 · [报告](../reports/plan-161.md)）：已撤除 `0007` 轮询权宜、恢复真实 `WFI`、交付 GICv3 自动探测驱动、复跑 28 冷启全量回归（KVM 空闲 CPU 占空比 **1.96%–4.90%**，18/18 RQ KVM 例 `1.008～4.854 s`）并正式关闭 [WFI 债务](../plans/DEBTS.md#zcore-arm64-153)。
2. **zCore ARM64 可写块盘与多应用桌面会话**（[PLAN-162 r1](../plans/archive/162-spark-zcore-arm64-writable-session.md) [终审通过](../reviews/plan-162.md#review-01)，已归档 · [报告](../reports/plan-162.md) · [受测边界](../plans/DEBTS.md#zcore-arm64-162)）：增量补丁 `0031` 补齐第二块可写 VirtIO-Blk SFS 数据盘（`/data`）与真实 `VIRTIO_BLK_T_FLUSH` 落盘刷写、只读根盘 `/` 防 panic 拒写及 `1024×600` 多窗口 Wayland 合成器，在 Aunix KVM、zCore TCG 与连续两轮 zCore KVM GICv3 双冷启（KVM `1.611～5.514 s` ≤ `10.000 s`、自动 RQHost `123～276 ms`、WFI 占空比 `2.94%–3.92%`、跨平台双窗像素逐字节一致、12/12 变异反例拦截）中完成 K-03 级多应用持久化会话闭环。
3. **StarryOS ARM64 复验**（[PLAN-163 r1](../plans/archive/163-spark-starryos-arm64-replay.md) [终审通过](../reviews/plan-163.md#review-01)，已归档 · [报告](../reports/plan-163.md) · [受测边界](../plans/DEBTS.md#starryos-arm64-163)）：基于上游锁定 `rcore-os/tgoskits@79fe5091`（**0 份上游内核补丁**），在 Spark ARM64 KVM（`virt,gic-version=3,its=off`）与 TCG 下逐字节复用 K-05 冻结 ARM64 载荷，连续两轮 KVM（`1.300～7.457 s`，自动 RQHost `100–131 ms`）+ 1 轮 TCG 完成 K-01 原生 ELF/包预检/IPC/WFI、K-02 独立窗与显式 `HostLost`、K-03 双窗并发与跨全新 QEMU 冷重启 NVMe ext4 持久化闭环（与现场 Aunix ARM64 KVM 像素逐位一致，18/18 隔离变异反例全部拦截）。至此轨道 1 全部闭环。

**轨道 2 · 原生 Wayland＋RQHost 合成器会话（去 COSMIC / 去 Weston，DRM/KMS 物理输出）**：
- **Phase 1（[PLAN-164 r1](../plans/archive/164-spark-native-drm-wayland-compositor.md) [终审通过](../reviews/plan-164.md#review-01)，已归档 · [报告](../reports/plan-164.md)）**：交付独立纯 Rust 原生 Wayland + Linux DRM/KMS Atomic Modesetting 合成器 `host/compositor`（`auto-compositor`，零 COSMIC/Weston/`/dev/fb0`/`libdrm.so`/`libwayland-server.so`）。同一份冻结 ARM64 二进制在 **Aunix ARM64 KVM（Linux 6.18 `/dev/dri/card0`）** 与 **StarryOS ARM64 KVM（`tgoskits@79fe5091` 0 补丁 `/dev/dri/card0`）** 上均通过 7 次冷启验收（`57.616 s` / 独立复审 `62.770 s`）：实证全屏直出（`DRM_MODE_ATOMIC_TEST_ONLY` `direct_commits=2`）→ 弹窗合成回退 → 恢复直出 → 静止 `idle_commits=0`、`--force-composite` 跨内核逐像素一致、自动 RQHost Counter（`147–277 ms`）+ NotesPad 双路共存、`SIGKILL` 崩溃隔离及连续两轮跨冷重启 NVMe ext4 持久化（18/18 变异反例全拦）。
- **Phase 2（[PLAN-165 r1](../plans/archive/165-spark-compositor-phase2.md) [终审通过](../reviews/plan-165.md#review-01)，已归档 · [报告](../reports/plan-165.md) · [受测边界](../plans/DEBTS.md#compositor-drm-164)）**：在 `host/compositor` 保持 `NEEDED=['libgcc_s.so.1', 'libc.so.6']` 零外库扩展基础上，完成纯 Rust XKB v1 键图与 `wl_keyboard` 文本输入（真实 `libxkbcommon-1.13.1` 解码 `aUtOS-165`）、`wl_data_device_manager` v3 跨客户端管道剪贴板、真实 `PRIME` + `zwp_linux_dmabuf_v1` 零拷贝主平面直出（`dmabuf_direct_commits=2`）与 `--force-composite` 逐像素一致、`wl_region` + `set_opaque_region` 严格透明全屏直出拦截/放行、多平面枚举/硬件光标预检与软件回退，以及 `F11`/`F12` 真实原子 `ACTIVE=0/1` DPMS 休眠零提交与唤醒恢复（Aunix + StarryOS 6 次冷启 `46.792 s` / 独立复审 `34.971 s`，18/18 变异反例全拦，16/16 Rust 单测零告警）。至此轨道 2 虚拟机阶段全部闭环；后续转向轨道 3（自研 MMU 进程内核原型 `riscv64 virt`）及实机选板硬件平面/功耗验证。
