# Spark 接手 zCore 独立内核开发

2026-12-28 · [内核适配路线 K-05](../roadmaps/autoos-kernel-ports.md#k-05) · [x86_64 复现入口](../../experiments/zcore/README.md) · [已知限制](../plans/DEBTS.md#zcore-qemu-142)

**交出时的状态（2026-12-28）**　Windows 端暂停内核开发，保留 x86_64 专项回归能力和历史原件。Spark 端接收本仓后，负责核实现场、决定是否以及如何立项。本次交接未在 Spark 验证 ARM64 zCore，也没有创建实施分支或新计划。没有搬运磁盘、在 Spark 安装工具或启动来宾。

要回答的核心问题是，同一份 ARM64 Auto 原生 ELF 和同一套 AutoUI 应用，能否在 Aunix 与独立启动的 zCore Linux 兼容环境中给出一致结果。Spark 原生 Linux、Aunix 来宾、zCore LibOS、zCore 独立内核各有不同的证据范围。请在记录中分别标明宿主、来宾、加速器和应用架构。

<a id="spark-receipt"></a>

## Spark 接收记录 · 2026-12-29

接收时核对了 `b567065` 的交接资料，立项前已同步 `auto-os/main` 至 `b9fbb5b`，下列 14 份补丁的 Git 树未变。后续以[设计 06 §1.2](../design/06-low-power-devices-and-kernel-roadmap.md#spark-arm64)、[K-05](../roadmaps/autoos-kernel-ports.md#k-05) 和 [PLAN-153](../plans/archive/153-spark-zcore-arm64-native.md) 为准。文末问题保留交接时的原意。

Spark 为 Ubuntu 24.04.3、Linux `6.11.0-1014-nvidia`、AArch64、4 KiB 页，`/dev/kvm` 可读写，KVM API 为 12。接收时从 auto-lang PLAN-1523 保留的私有工具中运行 QEMU 8.2.2。默认路径没有系统级 QEMU，rustup 只有 stable，现场未发现所需的 musl 编译器和 `ld.lld`。后续在本计划的私有目录核实工具，避免依赖其他任务的缓存寿命。

以下探针使用 `virt`、单 vCPU、`-S -nodefaults -nic none`，没有挂载固件或磁盘。通过 QMP 检查 `query-status`、`query-kvm`、`query-gic-capabilities`，用 `info qtree` 和 `info mtree` 核实设备类型及地址。

| 加速器与 CPU | 机器选项 | 观察到的结果 |
|---|---|---|
| KVM、host | `gic-version=2` | 初始化失败，`KVM does not support GICv2 emulation` |
| KVM、host | `gic-version=3` 或 `host` | 均能初始化，使用内核 GICv3，缺少 GICv2 CPU 接口 |
| TCG、cortex-a72 | `gic-version=2` | GICv2 可用，KVM 的 `enabled=false` |
| KVM、host | `gic-version=2,kernel-irqchip=off` | `present=true` 且 `enabled=true`，QEMU 提供 `arm_gic` |

最后一行的 GICD、GICC、PL011、VirtIO MMIO 和 RAM 起始地址依次为 `0x08000000`、`0x08010000`、`0x09000000`、`0x0a000000`、`0x40000000`。成功探针均停在 `prelaunch`，未执行来宾指令。中断、时钟、启动器、SFS 和 Auto 程序仍需真实运行验证。

## PLAN-153 交付结果 · 2026-12-30

K-05 A、B 已通过[独立终审](../reviews/plan-153.md#第三轮终审)，合入 main 并归档。Spark 主检出为 `~/autostack/spark-k05/auto-os`。[执行报告](../reports/plan-153.md)区分了上游原版、适配版、失败批次及正式十轮。私有目录 `~/autostack/plan-artifacts/plan-153/auto-os` 中的 `batch02/manifest.json`、`native02` 和 `evidence02` 分别保存联合输入、原始进程与来宾记录、输出及摘要索引。合入复验原件位于同级 `delivery153/native`。复跑前先查[旧清单路径问题](../plans/DEBTS.md#os153-inventory-path)。[原复跑说明](../../experiments/zcore/arm64/README.md#在-spark-恢复本次执行)中的离线输入检查依赖已移除的实施树路径，须先解决定位问题，保留旧清单。确认整机空闲且当前会话能访问 KVM 后再选新目录重跑。

适配版使用用户态 GICv2、UEFI 零等待、PL011 分帧和测试调度器轮询。在空闲路径恢复 WFI 时应复查 IRQ 30 的投递。寄存器采样可能使阻塞消失，不能据此签收。正式验收已覆盖同一 ELF、两种加速器、三次 zCore KVM 连续冷启及五项真实反例。[K-05 C 的设计](../design/06-low-power-devices-and-kernel-roadmap.md#spark-linux-abi)及 [PLAN-158 r1（原实施编号 PLAN-156）](../plans/archive/158-spark-zcore-arm64-linux-abi.md)已通过[第三轮独立终审](../reviews/plan-158.md#review-03)并归档（[执行报告](../reports/plan-158.md)）。Counter 两种窗口留给 D、E。

## 接收时从哪里读起

在 Spark 的 auto-os 主检出按现有协作流程同步 main，保留本地工作。确认本文件与下方补丁树可读，再判断是否需要额外传送原件。以下是只读定位命令，历史提交用来比对源码，当前主检出无需回退。浅克隆若缺少历史对象，先补足所需历史。

```bash
git status --short --branch
git log -1 --oneline
git merge-base --is-ancestor 717bbd127bac8910a65908eca9b3581995429b36 HEAD
git rev-parse 717bbd1:experiments/zcore/patches
git diff --stat 717bbd1 HEAD -- experiments/zcore experiments/starryos/check_results.py
git ls-files 'experiments/zcore/patches/*.patch'
```

交接前的补丁树为 `86335bf7ec27a335f3658fdcb9f1e97bcb2d5350`，含 0001～0014。用下面的资料判断可复用范围。

| 资料 | 已证明什么 | 接手时注意 |
|---|---|---|
| [PLAN-142](../plans/archive/142-zcore-x86-64-native-counter.md) · [实测](../reports/plan-142.md) · [终审](../reviews/plan-142.md) | 本地适配版 zCore 在 x86_64 单核 QEMU/KVM 完成原生、独立窗和 RQ 窗 | 原执行号 127，串口仍用 OS127。上游原版和本地补丁版分开记录。原始复现材料保留在 Windows 的 `D:/autostack/plan-artifacts/plan-127` 和 WSL 的 `~/os127`，Git 同步不会带过去 |
| [PLAN-125](../reports/plan-125.md) · [冻结清单](../reports/plan-109-freeze.json) | 原生输出、Counter 操作与安装态身份验证的参照 | 旧二进制、GNU 树、动态加载器和像素摘要绑定 x86_64 环境。Spark 需要自己的输入清单 |
| [PLAN-103](../reports/plan-103-delivery.md) · [ARM64 操作说明](aunix-arm64-kvm.md) · [PLAN-113](../reports/plan-113.md) | Spark 曾用 QEMU 8.2.2、virt、host CPU 和 KVM 运行 ARM64 Linux。Aunix 后续矩阵有 10 项 A2R 通过，10 项 AV 排除 | 当时宿主页为 4096 字节。旧私有工具已清理，现场版本和权限须重查。原生宿主与来宾的不同包不能充当同 ELF 对照 |
| [PLAN-151](../reports/plan-151.md) · [发行仓入口](../../../auto-os-distro/docs/plans/OS-151.md) | StarryOS x86_64 会话与包校验可供参考 | r02 的 563 项属于 StarryOS。即使在 ARM 宿主完成包校验，也没有验证 zCore 启动或 ARM64 应用 |

对应仓库为 [rcore-os/zCore 固定版本](https://github.com/rcore-os/zCore/tree/8de51f4ee053bcaaf435897febf648bcb4d45479)，使用独立源码目录。按提交读取原版文件，再对照 AutoOS 补丁。x86 的 rboot 锁为 `bf91bac237c76ecb1fa766090f893dbaf15f73a3`。上游 [Rust 工具链](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/rust-toolchain.toml) 为 nightly-2026-09-01。请保留一份未打补丁的上游对照。

## Spark 需要核实的现场条件

```bash
uname -smr
lscpu
getconf PAGESIZE
ls -l /dev/kvm
test -r /dev/kvm && test -w /dev/kvm && echo 'KVM device accessible'
qemu-system-aarch64 --version
qemu-system-aarch64 -accel help
qemu-system-aarch64 -machine help
qemu-img --version
rustup show
python3 --version
df -h "$HOME"
```

以上只能盘点工具。真正的 KVM 证据来自目标来宾自己的私有 QMP 会话，`query-kvm` 的 `present` 与 `enabled` 都为真，保留实际 argv 和对应串口。可参考 [ARM64 探针](../../scripts/probe_arm64_guest.py) 的取证逻辑。其 `run` 校验 Linux/NixOS 镜像，`check` 还会要求 Nix，不能原样签收 zCore。若另测 TCG，性能与通过状态分列。ARM64 宿主不能用 KVM 直接加速 x86_64 来宾。

**工具本身也有架构。** [xtask 的 musl 下载逻辑](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/xtask/src/arch.rs#L38-L61)按目标架构取工具包。先查解包后编译器、strip 等程序的 `file` 和 `readelf -h`，再看编译器 `-dumpmachine`。文件名中的 aarch64 只能说明目标意图。若工具为 x86_64 宿主构建，记录缺件，评估原生工具或可复现的替换来源。不要把宿主工具无法执行归因为来宾 ELF 故障。

## 锁定源码中的启动差异

[上游 Linux 裸机 CI](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/.github/workflows/test.yml#L214-L252) 有 aarch64 矩阵。可检索 `cargo libc-test --arch aarch64`、`cargo image --arch aarch64` 和 `scripts/linux_libc_test.py --arch aarch64 --fast`。这是上游制备和测试的线索，未在 Spark 复跑。上游 [Cargo 别名](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/.cargo/config.toml)会运行 release xtask，Make 默认也为 release。日常开发应显式分离调试制备与测试。上游 rootfs 生成会写目录和创建链接，应在独立 Linux 临时区核查，不在 AutoOS 工作树里运行。

| 核对点 | 锁定版本的实际行为与风险 |
|---|---|
| 独立启动 | [Makefile](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/Makefile#L219-L270) 裸机默认架构仍为 x86_64。ARM 路径需明确 `ARCH=aarch64 PLATFORM=qemu LINUX=1 SMP=1 MODE=debug`，不启用 LIBOS。ARM 默认用 virt、cortex-a72、1 GiB。这里的 `ACCEL=1` 只给 x86 分支追加加速参数。KVM 要另核 `-accel kvm -cpu host` 的可用性 |
| 固件与入口 | [内核构建段](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/Makefile#L343-L354)将预置 EFI、Boot.json 和内核放入 `zCore/disk/EFI/Boot/bootaa64.efi`、同目录的 `Boot.json` 和 `zCore/disk/os`，QEMU 用 `QEMU_EFI.fd`。另一个 [image 入口](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/xtask/src/linux/image.rs#L7-L40)会下载 rayboot 固件并重新写启动目录。记录最终实际加载的文件和 cmdline，不能只信下载日志 |
| 根盘身份 | ARM 裸机默认启用 [link-user-img](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/Makefile#L99-L133)。[Linux 根盘代码](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/src/fs.rs#L17-L80)优先取内嵌镜像。QEMU 虽挂了 `aarch64.img`，只换外盘可能仍读到旧内容。核对制盘、内核内嵌和启动副本三者，用不同标记文件验证实际来源。更换正反例输入时也要检查内核是否随之更新 |
| 中断与内存 | [ARM 驱动](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/kernel-hal/src/bare/arch/aarch64/drivers.rs)使用 PL011、GIC-400 和 VirtIO MMIO 块设备。对照 [QEMU virt](https://www.qemu.org/docs/master/system/arm/virt.html) 核实 Spark 可用的虚拟 GIC 版本。[配置](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/kernel-hal/src/bare/arch/aarch64/config.rs)限定的物理内存区间为 512 MiB，需结合内嵌镜像和可分配页实测。增加 QEMU 的 `-m` 不足以证明内核能使用更多内存 |
| 共享宿主 | 上游 Makefile 带固定串口文件 `/tmp/serial.out` 和 8000、2222、6969 端口转发。AutoOS 的原实验使用无网络来宾。Spark 需要单独的输出、串口、QMP 和磁盘副本，检查最终 argv 中没有意外的网络转发或共享路径 |

## 复用 K-02 时要分开的证据

- **原生程序。** [PLAN-125 的编译入口](../../experiments/starryos/README.md)所用 auto-lang 提交 `4e0745ae687d2c1aa8840a87ed1ae39a87e0bb93` 的 [ace-linux-hello](../../../auto-lang/crates/native/examples/ace-linux-hello.rs) 支持在输出目录参数后加 `--aarch64`。源仍为 `crates/native/tests/cases/linux_hello.at`。核验静态 ELF64、EM_AARCH64（183）、装载段、入口和摘要。Aunix 与 zCore 直接执行同一文件，分别捕获 stdout、stderr 和退出状态。期望 `Hello, world!` 加 LF 共 14 字节，stderr 为空、退出 0。记录内核和进程身份，区分取指、装载、系统调用与后续 IPC 故障。
- **补丁和来宾工具。** [14 份补丁](../../experiments/zcore/patches)是 x86 实验记录。0001、0002、0004、0006、0007、0009、0010 有 x86 裸机条件。0003、0005、0008 可作通用层审阅线索。0011 混有 Linux IPC、x86 上下文与 PS/2，0012～0014 混有单核调度和 x86 冷启优化。按行为比较原版与适配版，不能把整组应用成功当成 ARM 支持。[原生监督](../../experiments/zcore/native/supervise.c)、[启动器](../../experiments/zcore/launch/launch.c)和[探针](../../experiments/zcore/probes/probe.c)使用 x86 寄存器或调用号。对照 [ARM64 调用表](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/aarch64_syscall.h.in)，注意 clone 参数、TLS、child_tid、信号与 wait。
- **线程。** 单 vCPU 可以降低调度变量，仍须验证多线程。上游[已知回归清单](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/scripts/linux_libc_test.py#L55-L88)列有 pthread_tsd、TLS、取消和读写锁等挂起记录。保留跳过项与失败原文，不以 fast 套件通过推断线程完整。
- **安装与窗口。** [装配](../../experiments/zcore/stage.md)的 7 件载荷和 337 件 GNU 文件、[安装器](../../host/desktop/src/linux_pkg.rs)的 ABI 校验均针对 x86_64。ARM 需明确应用、启动器、RQHost、动态加载器与库的配套来源，遵循[安装契约](../specs/release/linux-app-launch.md)。开发包直启与已安装入口分别记录。上游 `GRAPHIC=on` 没给 ARM 添加显示和输入设备。原[单窗合成器](../../experiments/zcore/display/README.md)依赖 fb0 和事件设备，驱动、画面输出与输入回路均需实证。不要沿用 x86 的 PS/2 假设。
- **判定。** [原用例](../../experiments/zcore/run_case.py)和[反例检查](../../experiments/zcore/check_controls.py)给出行为标准。分别保留独立窗与 RQ 窗的 0 → 1 → 2 → 复位 0、关闭和新进程重开。核对 UID、Unix 套接字对端、传 fd、共享映射、单实例互斥、真实画面与输入。自动 RQHost 监听不超过 5 秒，末窗回收和显式宿主断开分测。原 T-07 为连续两轮、每轮 9 例 10 次冷启，自动化单例最多 10.000 秒，含准备和清理。保留超时、跳过及首错，诊断计时与验收分列。

## 交出时留给 Spark 端的决定

请由 Spark 端根据当前 KVM、GIC、固件、可用内存、交叉工具和 ARM64 应用制品的实况，判断哪些工作可直接开展、哪些需要上游或跨仓改动。接手记录应说明实测与未测、首个阻断点、可复现输入、建议范围和验收条件。若决定立项，在 auto-os 依 [AGENTS.md](../../AGENTS.md) 取号，关联 K-05。StarryOS、zCore、Aunix 及实板分别记账，保留已归档的 K-01 与 K-02 结论。
