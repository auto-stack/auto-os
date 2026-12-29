# PLAN-153 · Spark ARM64 原生 ELF 阶段报告

2026-12-29 · r1 · [执行计划](../plans/153-spark-zcore-arm64-native.md) · [复跑说明](../../experiments/zcore/arm64/README.md) · [未完成项](../plans/DEBTS.md#zcore-arm64-153)

**两个独立 ARM64 来宾在 TCG 上执行了同一份静态 Auto ELF。KVM 验收仍阻塞。** 当前账号打开 `/dev/kvm` 返回 EACCES。接收时的 KVM prelaunch 记录不能算作本次执行。正式批次在 Aunix 启动前中断，zCore KVM 连续冷启为 0/3。计划保持 executing，T-01、T-02 已完成，T-03、T-04 待补 KVM 验证，T-05～T-07 尚未达到签收前提。本文记录可独立复算的阶段成果。

## 1. 验收逐项核对

| 验收 | 已验证 | 尚缺 |
|---|---|---|
| AC-01 · V-01 | 通过。固定三仓与工具，唯一 ELF 的格式、入口、装载段、源码及摘要通过。实件四个逐项变异均拒绝 | 无 |
| AC-02 · V-02/04/05 | Aunix 同锁基盘恢复，TCG 诊断通过。KVM 启动前后基盘摘要一致 | Aunix KVM 实际运行至少一次 |
| AC-03 · V-03/04 | 上游 TCG 首错可复现。适配版 TCG 有 UEFI、页表、IRQ、阻塞唤醒、盘标记、PL011 和子进程证据 | 原版及适配版 KVM 实际引导，验证用户态 GICv2 及计时 |
| AC-04 · V-05/06 | 两个 TCG 来宾的执行前摘要、输出、双 EOF、回收与退出吻合 | 正式同批 Aunix KVM、zCore TCG、zCore KVM 连续三次成功 |
| AC-05 · 反例与复算 | 39 个离线测试通过，zCore TCG 五个真实来宾反例均按预期拒绝。正式残批也被拒绝 | 在完整 native 批次中重跑真实反例并独立复算 |

## 2. 输入及存放

独立主检出 `~/autostack/spark-k05/auto-os` 同步至 `f69d179e3163c5d8c98ed1176a98633e7f4c5033`。实施树 `~/autostack/.wt/os-153/auto-os`，分支 `plan-153-dev`。下文均相对 `P=~/autostack/plan-artifacts/plan-153/auto-os`。所有制盘、构建、虚拟机和原始失败记录留在该私有目录。未动桌面并行检出或其他计划制品。

| 项目 | 固定输入与结果 |
|---|---|
| Auto | `823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f`，stable 1.100.1，LLD 18.1.3，原锁 dev，`linux_hello.at` 经 `ace-linux-hello --aarch64` 生成一次 |
| ELF | `hello/native/hello-ac.elf`，2464 B，小端 EM_AARCH64，ET_EXEC，三段 PT_LOAD，入口 0x210248，无解释器和动态依赖。SHA-256 为 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d` |
| Aunix | `auto-os-distro@1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，COSMIC、Linux 6.18.57。保留 OS-103 身份见证，增加串口监督服务及只读 vdb。root.raw 为 `99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236`，每次新建 qcow2 层 |
| zCore | `8de51f4ee053bcaaf435897febf648bcb4d45479`，nightly-2026-09-01，原锁，ARCH=aarch64、PLATFORM=qemu、LINUX=1、TEST=1、SMP=1、MODE=debug、LIBOS 关闭。上游与补丁版使用独立检出 |
| 虚拟机 | Spark AArch64、4 KiB 页，私有 QEMU 8.2.2。zCore 为 virt、1 GiB、单核、GICv2，TCG 用 cortex-a72，KVM 用 host 和 kernel-irqchip=off。Aunix 为 virt 四核 8 GiB。全部禁网，无宿主文件共享 |
| 清单 | `inventory/manifest.json` 保存工具、模块、来源和样本。`linux`、`original`、`m05` 分别冻结 Linux、原版、适配版。联合 `batch01/manifest.json` SHA-256 为 `a96cdf3a7bd0772349c4613c5d4cb9804c9451242b1f4b718e5343d69794ec4a` |

原版 `up/readback/os` SHA-256 为 `32408c209d9e709aed696669297bf79b5fceff9eb11672afbf99d9a0c5123c9f`。适配版 `k05/readback/os` 为 `ca3dda6cc08cb1a06487b7a48f37680e6dcddfa4161811807e9ac7dd7bac2cc5`。适配版内嵌偏移 2715648，SFS 长 5386752 字节，摘要 `bbd25c1c2add8d2e31cb769d0115064f6a0a41eaa85c05a290896705e328c93c`。两版制盘均以 mtools 回读 os、bootaa64.efi 和 Boot.json，逐字节核对内嵌镜像。固件、EFI、Boot.json、ESP、外盘、各程序和补丁的完整摘要在相应清单内。命令行为 `LOG=info:ROOTPROC=/bin/supervise`。

## 3. 失败与修补顺序

- 全机检查见 `logs/occupancy`。等待其他计划构建两段约 1546 秒、905 秒，期间继续独立准备。最初系统会话具备 KVM 访问权，后续前台切换后当前账号无设备 ACL，见 `logs/kvm-access01`。未改组、权限或他人会话。
- 私有 Nix dry-run 28.475 秒。下载首轮 128.033 秒停滞，保留 `aunix-fetch01.log`，HTTP/1.1 重试 692.808 秒，缓存签名 936/936，有效构建 350 项及基盘核验 216.697 秒。工具清单首两次的权限前置和日志模式问题留在 `inventory-fail01/02`，成功轮 0.930 秒。ELF 制备 32.005 秒，监督器与载荷盘 0.285 秒。
- `linux01/linux` 首次 Aunix KVM，PID 3987815，在 QMP 前报权限拒绝。SFS 首轮 5.744 秒，固定 nightly 的 rlib 元数据占位文件导致裸 rustc 找不到依赖，见 `sfs-fail01/pack.log`。使用锁定 xtask 产物的 crate 搜索目录，回读成功 0.555 秒。原版构建制盘 29.656 秒。
- `up01/reference` 上游 TCG，PID 3993719，5.284 秒。UEFI、Rayboot、EL1 内核、页表、首进程可见。首次 write 在 get_file_like 的 ahash 初始化 u128 时 panic，QEMU 仍返回 0。`dbg2/trace` 的目标地址 0xffff00004091a508 只对齐到 8，调度器入口在压入一个指针后直接分支到 Rust。`up01/cold1` 使用相同原版输入和用户态 GICv2，PID 3993763，0.094 秒即因 KVM 权限拒绝退出。
- [五份补丁和撤回差异](../../experiments/zcore/arm64/patches/README.md)依次保留在 `k01` 至 `k05` 的累计 diff 和构建日志中。r01 修内核栈后看到用户栈未对齐导致 exit_group(70)。r02 修用户栈后，固定地址 0x230460 写入失败但 wait4 伪零。r03 按链接地址映射后首次精确输出。r03-exit7、r03-fault 仍将退出 7 和 UDF 误报为 0。r04 修正后分别为 1792 和 4，r05 增加有效页数、真实中断计数、阻塞证据及内嵌盘写保护。单核 ARM64 的中断解码仅读取一次，未新增 GICv3 驱动。
- `linux-tcg01/linux-diag` 仅作 Aunix 服务诊断。systemd 在 OS153_MEDIA 前写入了终端复位序列，旧检查器拒绝，原始失败保存在 `logs/linux-tcg01`。现仅识别记录前完整的 VT 控制序列，保留正文精确检查。未经编辑的同一轮记录复算通过。原 OS-103 在 VT8 的交互服务关机等待约 90 秒，最终正常断电，未延长 180 秒来宾时限。
- `native01/linux` 在联合清单下复试，PID 4025430，QEMU 返回 1，报 `failed to initialize kvm: Permission denied`。含输入校验与基盘复核共 18.377 秒，未执行来宾指令。默认复算 6.300 秒，按 `missing or extra attempt` 拒绝残批，见 `logs/native01`、`logs/native-check01`。此后未拼接诊断轮次。

## 4. 来宾结果与反例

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

## 5. 复算和接续

在 `plan-153-dev@6dedd0d` 的干净树核实四个源码目录、补丁累计差异与工作树无链接，见 `logs/clean01`。单测 39/39，含启动 0.063 秒，最长单例 0.012 秒以内，详见 `logs/clean-unit01`。Aunix TCG 复算 6.101 秒，zCore TCG 复算 0.434 秒。`tcg01` 为新增日志绑定前的诊断，保留首批原件。`tcg02` 重新采集六轮，合计 29.801 秒，采用进程退出时保存的日志摘要。每次运行前先检查全机占用，来宾时限与计数遵循 r1。

[复跑命令](../../experiments/zcore/arm64/README.md#在-spark-恢复本次执行)覆盖准备、诊断、离线复算和正式批次。`P/evidence01/SHA256SUMS` 覆盖 181 项，文件自身 SHA-256 为 `8141cc098ada6c4eec79b9170dfcdefa41be7af515febbe8c6e3ec56498f913d`。编译与制盘输入另由冻结清单逐项校验。上游首错可在 P 内对 `up/readback/os` 执行以下只读回溯，地址来自 dbg2/trace 的返回地址减 4。

```bash
addr2line -e "$P/up/readback/os" -C -f 0xffff000040230fc4 0xffff00004011c578 \
  0xffff00004010f2cc 0xffff00004010f120 0xffff00004010f020 0xffff0000401277a8
```

恢复当前账号正常的 KVM 设备访问后，从 T-03 开始补验。先定位用户态 GICv2 配置下 KVM 与 TCG 的首处分歧，再按原定顺序运行整套。只有正式矩阵和反例全过，才能讨论 K-05 C 的动态装载和 IPC。尚无证据需要 GICv3。未验证窗口、多线程、实体板或性能。
