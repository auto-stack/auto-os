# PLAN-153 · Spark ARM64 原生 ELF 执行报告

2026-12-29 · r1 · [执行计划](../plans/153-spark-zcore-arm64-native.md) · [复跑说明](../../experiments/zcore/arm64/README.md) · [验证边界与债务](../plans/DEBTS.md#zcore-arm64-153)

**K-05 A、B 的静态 ELF 功能验收通过。独立复审仍有测试耗时问题，尚未合入。** 详见[第二轮复审](../reviews/plan-153.md#第二轮终审)。 正式批次 `native02` 从同一份清单启动十个新进程。Aunix ARM64 KVM 一次、独立 zCore TCG 一次和 zCore KVM 连续三次均直接执行同一份 2464 字节的 Auto ELF。五个正例均输出 `Hello, world!\n`，stderr 为空，正常退出 0。随后五个 KVM 真实反例均被预期判据拒绝。测试内核在空闲时启用中断轮询，低功耗 WFI 唤醒仍需另验。

## 1. 验收逐项核对

| 验收 | 结论与证据 |
|---|---|
| AC-01 · V-01 | 通过。固定三仓和工具，核对唯一 ELF 的格式、入口、装载段、源码及摘要。实件错架构、坏入口、改一字节和误用 hello.abc 全部拒绝，见 logs/real-elf |
| AC-02 · V-02/04/05 | 通过。linux02 和正式批次分别启动 Aunix KVM，基盘前后相同。来宾 OS103、只读载荷、执行前摘要、子进程和双流见 §3.1、§4.1 |
| AC-03 · V-03/04 | 通过。原版两端首错见 §3，适配版两端均核对 EFI 交接、可用页、PL011、IRQ、阻塞唤醒、内嵌 SFS 和首进程 |
| AC-04 · V-05/06 | 通过。同一清单、同一 ELF，三次 KVM 冷启均为独立进程和磁盘副本。内核装载与退出、指定 PID 回收、双 EOF、输出与 Aunix 完全一致 |
| AC-05 · 全部反例 | 通过。45 项离线测试、真实错盘及四个错误程序、残批拒绝及完整批次复算，见 §4～5 |

## 2. 输入及存放

独立主检出 `~/autostack/spark-k05/auto-os` 同步至 `f69d179e3163c5d8c98ed1176a98633e7f4c5033`。实施树 `~/autostack/.wt/os-153/auto-os`，分支 `plan-153-dev`。下文均相对 `P=~/autostack/plan-artifacts/plan-153/auto-os`。所有制盘、构建、虚拟机和原始失败记录留在该私有目录。未动桌面并行检出或其他计划制品。

| 项目 | 固定输入与结果 |
|---|---|
| Auto | `823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f`，stable 1.100.1，LLD 18.1.3，原锁 dev，`linux_hello.at` 经 `ace-linux-hello --aarch64` 生成一次 |
| ELF | `hello/native/hello-ac.elf`，2464 B，小端 EM_AARCH64，ET_EXEC，三段 PT_LOAD，入口 0x210248，无解释器和动态依赖。SHA-256 为 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d` |
| Aunix | `auto-os-distro@1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，COSMIC、Linux 6.18.57。保留 OS-103 身份见证，增加串口监督服务及只读 vdb。root.raw 为 `99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236`，每次新建 qcow2 层 |
| zCore | `8de51f4ee053bcaaf435897febf648bcb4d45479`，nightly-2026-09-01，原锁，ARCH=aarch64、PLATFORM=qemu、LINUX=1、TEST=1、SMP=1、MODE=debug、LIBOS 关闭。上游与补丁版使用独立检出 |
| 虚拟机 | Spark AArch64、4 KiB 页，私有 QEMU 8.2.2。zCore 为 virt、1 GiB、单核、GICv2，TCG 用 cortex-a72，KVM 用 host 和 kernel-irqchip=off。Aunix 为 virt 四核 8 GiB。全部禁网，无宿主文件共享 |
| 清单 | `inventory/manifest.json` 保存工具、模块、来源和样本。`linux`、`original`、`m05` 分别冻结 Linux、原版和前五份补丁版。首次失败的联合 `batch01/manifest.json` SHA-256 为 `a96cdf3a7bd0772349c4613c5d4cb9804c9451242b1f4b718e5343d69794ec4a` |

原版 `up/readback/os` SHA-256 为 `32408c209d9e709aed696669297bf79b5fceff9eb11672afbf99d9a0c5123c9f`。前五份补丁版 `k05/readback/os` 为 `ca3dda6cc08cb1a06487b7a48f37680e6dcddfa4161811807e9ac7dd7bac2cc5`。适配版内嵌偏移 2715648，SFS 长 5386752 字节，摘要 `bbd25c1c2add8d2e31cb769d0115064f6a0a41eaa85c05a290896705e328c93c`。两版制盘均以 mtools 回读 os、bootaa64.efi 和 Boot.json，逐字节核对内嵌镜像。固件、EFI、Boot.json、ESP、外盘、各程序和补丁的完整摘要在相应清单内。命令行为 `LOG=info:ROOTPROC=/bin/supervise`。

## 3. 失败与修补顺序

- 全机检查见 `logs/occupancy`。等待其他计划构建两段约 1546 秒、905 秒，期间继续独立准备。最初系统会话具备 KVM 访问权，后续前台切换后当前账号无设备 ACL，见 `logs/kvm-access01`。未改组、权限或他人会话。
- 私有 Nix dry-run 28.475 秒。下载首轮 128.033 秒停滞，保留 `aunix-fetch01.log`，HTTP/1.1 重试 692.808 秒，缓存签名 936/936，有效构建 350 项及基盘核验 216.697 秒。工具清单首两次的权限前置和日志模式问题留在 `inventory-fail01/02`，成功轮 0.930 秒。ELF 制备 32.005 秒，监督器与载荷盘 0.285 秒。
- `linux01/linux` 首次 Aunix KVM，PID 3987815，在 QMP 前报权限拒绝。SFS 首轮 5.744 秒，固定 nightly 的 rlib 元数据占位文件导致裸 rustc 找不到依赖，见 `sfs-fail01/pack.log`。使用锁定 xtask 产物的 crate 搜索目录，回读成功 0.555 秒。原版构建制盘 29.656 秒。
- `up01/reference` 上游 TCG，PID 3993719，5.284 秒。UEFI、Rayboot、EL1 内核、页表、首进程可见。首次 write 在 get_file_like 的 ahash 初始化 u128 时 panic，QEMU 仍返回 0。`dbg2/trace` 的目标地址 0xffff00004091a508 只对齐到 8，调度器入口在压入一个指针后直接分支到 Rust。`up01/cold1` 使用相同原版输入和用户态 GICv2，PID 3993763，0.094 秒即因 KVM 权限拒绝退出。
- [前五份补丁和撤回差异](../../experiments/zcore/arm64/patches/README.md)依次保留在 `k01` 至 `k05` 的累计 diff 和构建日志中。r01 修内核栈后看到用户栈未对齐导致 exit_group(70)。r02 修用户栈后，固定地址 0x230460 写入失败但 wait4 伪零。r03 按链接地址映射后首次精确输出。r03-exit7、r03-fault 仍将退出 7 和 UDF 误报为 0。r04 修正后分别为 1792 和 4，r05 增加有效页数、真实中断计数、阻塞证据及内嵌盘写保护。单核 ARM64 的中断解码仅读取一次，未新增 GICv3 驱动。
- `linux-tcg01/linux-diag` 仅作 Aunix 服务诊断。systemd 在 OS153_MEDIA 前写入了终端复位序列，旧检查器拒绝，原始失败保存在 `logs/linux-tcg01`。现仅识别记录前完整的 VT 控制序列，保留正文精确检查。未经编辑的同一轮记录复算通过。原 OS-103 在 VT8 的交互服务关机等待约 90 秒，最终正常断电，未延长 180 秒来宾时限。
- `native01/linux` 在联合清单下复试，PID 4025430，QEMU 返回 1，报 `failed to initialize kvm: Permission denied`。含输入校验与基盘复核共 18.377 秒，未执行来宾指令。默认复算 6.300 秒，按 `missing or extra attempt` 拒绝残批，见 `logs/native01`、`logs/native-check01`。此后未拼接诊断轮次。

### 3.1 KVM 恢复与固件定位

16:14:46 复查前，当前会话已有 `user:zpm:rw-`，以 O_RDWR 打开设备并取得 KVM API 12，见 `logs/kvm-access02`。用户允许临时增加本账号 ACL、结束后撤销新增项。因已有权限，未增删 ACL，也未切换会话。

`linux02/linux` 复用 `linux/manifest.json`。PID 326546 与 QMP 对端一致，UID 1001，present、enabled、cont 后 running 均为 true。OS103 报告新根，监督 PID 783 等到子进程 784 返回 0，20 ms 睡眠实测 20228672 ns。原始双流及摘要通过，写层独立，基盘启动前后相同。总计 119.167 秒，其中输入检查在启动前，轮次 112.685 秒（创建与核对 6.326 秒、QMP 0.513 秒、来宾 99.485 秒、清理 0.000013 秒以内，另含结束后复核基盘）。离线检查共 6.608 秒。

原版 zCore 与前五份补丁版均出现过 UEFI 等待和内核首次输出异常。以下定位保持原版固件、内核、启动盘和外盘不变。原始探针的 `process.json` 保存所有 QMP 请求和响应。诊断实例观察到异常或达到观察时限后退出，未计入通过次数。

| 证据 | 条件和现象 |
|---|---|
| up02/cold1、kvm-diag01/cold1 | 指定用户态 GICv2 实际进入 running，串口只有 101 字节。各在 30 秒超时，PC 0x7bb1b95c，未进入 Rayboot。宿主终止和 QEMU 返回 0 均不能代表成功 |
| logs/fw01、logs/fw02 | 临时探针先后误用了模块属性和 HMP 返回类型，保留两次探针自身的失败，未当作内核结论 |
| fw03、fw04、fw05 | 读取寄存器时能越过固件等待。fw03 在 3.16 秒时启动盘仅读 1536 字节，5.87 秒进入内核异常。观察动作可能影响 vCPU 等待，正式批次不使用寄存器轮询 |
| fw06、fw07、fw08 | 只查 query-status、菜单关闭加零等待、只传两字节零等待，在约 7 秒观察期内均未越过固件。新进程分别留档 |
| fw09 | `-boot menu=on,splash-time=0` 使 ArmVirt 读取零等待。约 1 秒进入内核，GIC IRQ 27 跟踪在 qemu.log。临时汇总脚本查找 gic.trace 未命中，实际追踪在标准错误 |
| fw10、fw11 | 回到原版 argv，仅增加上述菜单参数，无跟踪、无寄存器轮询。PID 343624、343654，0.631 和 0.960 秒观察到相同首错。EL1 的 `0xffff000040254798` 对应 debug_console.rs:20 的 `hlt #0xf000`。见 logs/up-verify |

复现原版 KVM 异常可用新版本 `prepare.py freeze` 和 `--suite diagnose --only cold1`。手工反查用 `addr2line -Cf -e "$P/up/readback/os" 0xffff000040254798`。旧清单未设置 boot_menu，保留原先行为。新清单明示启动参数，两端共用，固件字节不变。补丁 0006 去掉 ARM64 上的 semihosting 指令，将内核日志片段用 02 和 03 包围后从 PL011 发出。保留未加工的 serial.raw 和拆出的 serial.log、kernel.log，复算时重做拆分并比对。该方式只用于本实验的文本记录。

### 3.2 KVM 的阻塞与定时中断

`k06` 增量制盘 3.261 秒，冻结 `m06` 0.043 秒。`kvm-diag06/cold1` 经 PL011 完成随机串问答，监督 PID 1028 已报告内嵌盘和正确摘要。随后阻塞，首次睡眠记录为 now=906424832、deadline=926424384、IRQ 30 为 54、IRQ 33 为 39。30 秒超时后才读取寄存器，PC 为 0xffff000040260c58，恰在调度器 WFI 后。结束前残留 panic 片段，未取得完整异常原因。进程回收后宿主命令共 30.410 秒。

对同一启动制品启用 gic_set_irq 和 gic_acknowledge_irq 跟踪。`irq01/qemu.log` 在 6 秒观察期末仍停在 IRQ 30 拉高，未见就绪。`irq02/irq` 加入寄存器采样后，首次多次命中上述 PC，IRQ 30 从 56 增至 62，IRQ 33 维持 39，20 ms 睡眠结束且输出正确。这个差异说明观测会改变结果，尚不能确定缺陷归属。两轮均只用于定位。

```bash
objdump -d --start-address=0xffff000040260c44 --stop-address=0xffff000040260c68 "$P/k06/readback/os"
addr2line -Cf -e "$P/k06/readback/os" 0xffff000040260c54
```

补丁 0007 只在 ARM64 的 baremetal-test 调度器空闲时启用中断轮询。应用仍执行 nanosleep，内核必须先阻塞，再经过至少三次 IRQ 30 且没有新串口中断，最后到期唤醒。正式命令无跟踪和寄存器轮询。该路径消耗 CPU，不能用于证明 WFI、节能或实体板唤醒。

两次整机等待分别从 16:35:19 到 17:01:33、17:03:02 到 17:28:01，约 1574 秒和 1499 秒。见 `evidence02/occupancy`。空闲后构建 `k07` 1.785 秒、冻结 `m07` 0.027 秒。KVM 与 TCG 专项诊断分别为 1.388、2.060 秒，`logs/pair07` 逐轮检查 0.270 秒。单测 45/45 共 0.067 秒，含三份 PL011 记录分别改动且重算摘要后的拒绝。诊断与正式轮次分开。

## 4. 正式批次与历史诊断

### 4.1 同一清单的十轮验收

`3cb79a1` 的干净实施树于 17:28:27 检查全机空闲后执行，联合清单 `batch02/manifest.json` 冻结 0.026 秒，SHA-256 为 `2c0735a04a996b297588554c660671f0cc7a125c2cc8dbcc3350edda97e57a63`。使用 `k07/readback/os`（`8aa6ff243a84288cf79f7130f1ce4c927a712c1f3fbc61d1bde9ed30c98311d2`）与 `k07/esp.img`（`944a1ae61ddc2bc285316f10ba4eafce3214a75316d1b4ff2c6ef6207fa6b31a`）。七份补丁累计 diff 为 `e307324f08d29726bdd03994f676209a2a501f07ecce6456323df525aa460a56`，制盘前在独立索引重放并比较。内嵌 SFS 偏移和摘要与 §2 一致，UEFI 和 Rayboot 字节未变。

每轮均用不同 QEMU PID、随机标识、私有 QMP 及盘副本。检查 /proc 实际程序、argv、工作目录和 Unix 对端 PID、UID 1001。逐个核对 QMP 请求 ID、轮次名、prelaunch、cont 和 running。十轮均 present=true，reference 为 enabled=false，其余九轮 enabled=true。zCore 的 GICv2 能力为 emulated=true、kernel=false。原始记录在 `native02/<轮次>/process.json`，含逐轮绝对启动输入、实际耗时及日志摘要。

表中 PID 为宿主 QEMU 和来宾内的监督进程 → 子进程。各阶段用秒，清理用微秒。总计含盘副本、输入复核、握手、来宾、回收及落盘，Aunix 另含结束后的基盘复核。

| 轮次 | QEMU | 来宾 PID | 准备 | QMP | 来宾 | 清理 μs | 总计 | 验证结果 |
|---|---:|---|---:|---:|---:|---:|---:|---|
| linux | 396970 | 785 → 786 | 5.159 | 0.187 | 97.414 | 11.9 | 107.948 | KVM 通过 |
| reference | 398401 | 1028 → 1039 | 0.074 | 0.050 | 1.892 | 26.1 | 2.018 | TCG 通过 |
| cold1 | 398442 | 1028 → 1039 | 0.069 | 0.048 | 1.062 | 21.1 | 1.180 | KVM 通过 |
| cold2 | 398447 | 1028 → 1039 | 0.071 | 0.048 | 1.485 | 17.4 | 1.605 | KVM 通过 |
| cold3 | 398525 | 1028 → 1039 | 0.067 | 0.048 | 1.446 | 14.7 | 1.563 | KVM 通过 |
| wrong-disk | 398530 | 1028 → 1039 | 0.069 | 0.048 | 1.265 | 9.3 | 1.383 | 拒绝外盘为根 |
| extra | 398541 | 1028 → 1039 | 0.066 | 0.047 | 1.140 | 8.2 | 1.254 | 拒绝多 00 |
| stderr | 398593 | 1028 → 1039 | 0.069 | 0.048 | 1.613 | 9.7 | 1.731 | 拒绝 stderr 的 48 |
| exit7 | 398598 | 1028 → 1039 | 0.066 | 0.047 | 1.224 | 13.9 | 1.340 | 拒绝退出 7，状态 1792 |
| fault | 398638 | 1028 → 1039 | 0.066 | 0.047 | 1.031 | 20.3 | 1.145 | 拒绝信号 4，状态 4 |

| zCore 正例 | IRQ 30 | IRQ 33 | 20 ms 睡眠实测 ns |
|---|---|---|---:|
| reference | 90 → 109 | 39 → 39 | 25063824 |
| cold1 | 58 → 78 | 39 → 39 | 26274640 |
| cold2 | 65 → 85 | 39 → 39 | 26318176 |
| cold3 | 65 → 85 | 39 → 39 | 26570608 |

五个正例的执行路径为 `bin/hello-ac.elf`。来宾监督器执行前和回收后均按 §2 的 ELF 摘要核验。指定子进程经 wait4 回收，原始状态、退出码和信号均为 0。逐字节还原两条流并比较，stdout 均为 `48656c6c6f2c20776f726c64210a`（14 字节），stderr 均为空，两条流均读到 EOF。每轮原始十六进制和 nonce 见串口，提取的文件与逐轮摘要见 `evidence02/{*.stdout,*.stderr,records.json}`。

Aunix 的只读载荷位于 vdb，基盘 SHA-256 前后不变。20 ms 睡眠实测 20355216 ns。os103-password.service 在关机时等待约 90 秒，来宾最终自行断电。此轮在 r1 的 180 秒来宾上限内，超过 10 秒，未按后续窗口时限验收。zCore 的 4 个正例均观测到 EL1、0xffff000040080000 入口、0x09000000 串口、0x08000000 GIC、有效页 128458、只读内嵌 SFS 和 PL011 问答。内核分别记录 fork、execve、入口 0x210248、SP 0x2b0f40、子进程 1039 正常退出 0、父进程 1028 回收同一 PID 后退出 0 及关机。

wrong-disk 只替换外盘，仍读到 OS153_EMBEDDED，拒绝外盘标记 OS153_REPLACED。其余四个反例均在同一内嵌盘直接执行各自的错误程序。extra 的 stdout 长 15 字节，stderr 用例写一个 0x48 字节。exit7 输出正确后内核记录 code=7。fault 输出正确后 UDF 产生 ESR 0x02000000，内核记录 FATAL、signal=4，监督器观察到原始状态 4、rc=-1。四轮监督器均退出 1，QEMU 正常结束。每轮同时满足非目标项并命中指定拒绝原因。

`logs/native02` 的运行命令共 135.922 秒，含首次磁盘输入校验和逐轮检查。默认复算 `logs/native-check02` 共 5.758 秒，独立还原双流及重复复算 `logs/summary02` 共 5.788 秒。时限自制备前固定，QMP 10 秒、Aunix 180 秒、zCore TCG 60 秒、KVM 30 秒、清理 5 秒。

### 4.2 早期 TCG 专项诊断

两端真实 QEMU 均由私有 Unix 套接字的 SO_PEERCRED、进程 argv、可执行文件摘要和轮次名绑定。QMP 记录从 prelaunch 经 cont 到 running，以下均为 present=true、enabled=false。原始证据为各轮的 process.json、serial.log、qemu.log 和 zCore 的 kernel.log。时间为进程轮次墙钟，含制备盘副本、握手、运行和回收，分段可查 process.json。

| 目录 | QEMU PID | 秒 | 观察与判断 |
|---|---:|---:|---|
| linux-tcg01/linux-diag | 4017100 | 169.029 | 监督 PID 926、子 PID 928，来宾 156.874 秒，两次基盘核验均一致，OS103 见证新根盘，vdb 只读。通过 TCG 诊断 |
| tcg02/reference | 4021788 | 4.938 | zCore 监督 PID 1028、子 PID 1039，入口 0x210248，SP 0x2b0f40，内核正常退出 0 |
| tcg02/wrong-disk | 4021853 | 4.898 | 外盘换成 OS153_REPLACED，实际仍读 OS153_EMBEDDED。拒绝已切换根盘的断言 |
| tcg02/extra | 4021941 | 4.966 | stdout 多一个 00 字节，拒绝 |
| tcg02/stderr | 4021977 | 4.906 | stderr 含 48，拒绝 |
| tcg02/exit7 | 4022072 | 4.937 | 输出正确，内核退出 7，原始等待状态 1792，拒绝 |
| tcg02/fault | 4022118 | 4.931 | 输出正确，UDF 触发 ESR 0x02000000，内核记录信号 4，等待状态 4，拒绝 |

两端正例均返回 `48656c6c6f2c20776f726c64210a`，即 Hello, world! 后接 LF，共 14 字节。stderr 为 0 字节，两个文件读取至 EOF，wait4 返回指定 PID，状态、退出码和信号均为 0。`evidence01/` 下从原始十六进制记录还原的两对文件经 cmp 相同。stdout SHA-256 为 `d9014c4624844aa5bac314773d6b689ad467fa4e1d1a50a1b8a99d5a95f72ff5`。

zCore 正例的固件交接至 0xffff000040080000。内核将物理区间 [0x40a36000, 0x60000000) 交给分配器，新增 128458 页，含初始堆的空闲字节为 528255448。20 ms nanosleep 的未就绪与恢复轮询之间，IRQ 30 从 80 增至 94，IRQ 33 保持 39，来宾实测 24632720 ns。PL011 已完成一次性随机串往返，独立 semihosting 日志保存内核事件。1 GiB 机型内存与内核使用的 512 MiB 物理窗口分别核对。

## 5. 离线复算和验证边界

在 `plan-153-dev@6dedd0d` 的干净树核实四个源码目录、补丁累计差异与工作树无链接，见 `logs/clean01`。单测 39/39，含启动 0.063 秒，最长单例 0.012 秒以内，详见 `logs/clean-unit01`。Aunix TCG 复算 6.101 秒，zCore TCG 复算 0.434 秒。`tcg01` 为新增日志绑定前的诊断，保留首批原件。`tcg02` 重新采集六轮，合计 29.801 秒，采用进程退出时保存的日志摘要。每次运行前先检查全机占用，来宾时限与计数遵循 r1。

[复跑命令](../../experiments/zcore/arm64/README.md#在-spark-恢复本次执行)覆盖准备、诊断、离线复算和正式批次。`P/evidence01/SHA256SUMS` 覆盖 181 项，文件自身 SHA-256 为 `8141cc098ada6c4eec79b9170dfcdefa41be7af515febbe8c6e3ec56498f913d`。编译与制盘输入另由冻结清单逐项校验。上游首错可在 P 内对 `up/readback/os` 执行以下只读回溯，地址来自 dbg2/trace 的返回地址减 4。

```bash
addr2line -e "$P/up/readback/os" -C -f 0xffff000040230fc4 0xffff00004011c578 \
  0xffff00004010f2cc 0xffff00004010f120 0xffff00004010f020 0xffff0000401277a8
```

正式证据 `P/evidence02/SHA256SUMS` 覆盖 437 项，自身 SHA-256 为 `08d0fe77f50e2df7d994e1ddc42f61b1e1976c68d0b8ac24c9c7560be5136c52`。两份索引已逐项核对。使用本次检查器复算旧 Aunix KVM、Aunix TCG 和 zCore TCG 专项分别用时 5.400、5.329、1.033 秒。来宾验证结束后再次检查设备，`logs/kvm-access03` 与恢复前的用户、ACL、属主、模式及 API 一致，本次没有新增授权需要撤销。

T-07 从干净提交 `82acf4b1e2b428bc80f6a8d1d643ce7723f43f8d` 重验，见 `logs/clean03` 和 `logs/clean-unit03`。45/45 单测通过，含启动 0.075 秒，最长单例 0.011447 秒以内。默认检查器复算原始十轮共 5.712 秒，单轮复算最长 0.040 秒以内。两份索引、源码提交及清洁状态、累计补丁、工作树无链接、文档链接和 git diff --check 全部通过。

独立复审需在同一实施树核对补丁与原件，再用全新目录重放十轮。首期结论限本次静态 ELF、单核裸机测试内核和指定虚拟硬件。WFI 阻塞及通用信号、可写根盘的边界见[台账](../plans/DEBTS.md#zcore-arm64-153)。K-05 C 优先验证动态装载、TLS、线程和 Unix IPC，D/E 再验证 Counter 独立窗及 RQ 窗。未运行 Windows x86_64 回归，未验证 GICv3、SMP、实板或功耗。

## 6. 首轮复审后的修复

[独立复审](../reviews/plan-153.md)以 `34d4461` 为初审对象。新跑十轮的进程和退出记录真实一致，但初版检查器忽略原始系统调用与 OS153 汇总记录的矛盾，也未核验清理上限。修复提交 `b6500d6` 交叉核对派生、等待、末线程退出或致命异常与父退出，要求从完整 Aunix 关机记录和每阶段耗时复算。工具链、内核补丁、ELF、启动命令和时限均未变化。

干净树 51/51 单测通过（0.067 秒），两批真实记录均通过，针对每批的两个原件对照和十个异常输入均得到预期结果。原件、复现脚本、工作阶段的两轮修复验证和分项计时在 `P/review153-01`，索引 477 项，SHA-256 为 `254a2fdeb95d12c34ccbae52df18acdb48380d519901a840c672ad147328f532`。失败、修复和新跑结果分别保留。

## 7. 修复后的独立复审

复审对象 `450b556` 的新批次 `P/review153-02/native` 覆盖十个新进程。51 项单测通过，三次 KVM 冷启分别用时 1.246090、1.171762、1.191129 秒。五项真实反例及十项隔离异常全部拒绝。F-01、F-02 关闭。Aunix 正常断电耗时 107.409518 秒，完整命令 125.429 秒，均超过 auto-plan-review 引用的通用新增测试成本上限。详见[计时问题及重放条件](../reviews/plan-153.md#f-03--新增系统验收用例与整套命令耗时)。保留所有原始失败与计时，不截短关机。

已在 Spark 独立主检出准备合入前体检。26 个顶层子模块按原 gitlink 初始化，另备五个独立清单依赖。首次体检发现 auto-notes 的 vendor/auto-down 未初始化。按原 pin c39ac7f 补齐并核实来源，复查 31 个入口均有 pac.at，体检脚本 0.484 秒，含身份检查 0.901 秒。日志见 P/close153/health01.log、health02.log。未升级 gitlink 或改变外仓源码。后续实际合入前仍需复查当时的组合。
