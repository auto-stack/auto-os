---
roadmap_id: K-05
plan_id: PLAN-153
status: archived
feature_name: spark-zcore-arm64-native
author: [Codex]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-103, PLAN-142]
created_at: 2026-12-29
updated_at: 2026-12-30
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 7
total_steps: 7
---

# [PLAN-153] Spark ARM64 上独立启动 zCore 并运行 Auto 原生程序

## 0. 变更摘要

承接 [K-05 A、B](../../roadmaps/autoos-kernel-ports.md#k-05)。在 Spark 编译一次 ARM64 Auto 程序，先用 Aunix 来宾建立预期，再交给独立引导的 zCore。验证同一份 ELF 能否在两个内核上直接运行。r1 通过独立终审，已合入 main 并归档。任务及证据见 §8 和[执行报告](../../reports/plan-153.md)。

## 1. 目标

1. 重建可复跑的 Spark 工具环境，记录制品来源，保留未打补丁的 zCore 对照。
2. 使用单 vCPU 启动 zCore Linux 兼容环境，分开验证 TCG 和 KVM。定位从固件到用户程序的首次失败。
3. 以 Aunix KVM 的结果为对照，在 zCore KVM 连续三次冷启动中核对同一 ELF 的输出、错误流和退出原因。

本期止于静态原生程序。完整 GNU 用户空间、多线程与窗口 IPC、Counter 独立窗和 RQ 窗归入 K-05 C～E。StarryOS ARM64、SMP、实体板、整机安装和性能承诺另行验收。

## 2. 架构方案

```text
linux_hello.at → ace-linux-hello --aarch64 → hello-ac.elf（冻结一次）
  ├─ Aunix ARM64 / KVM                   → Linux 对照
  └─ zCore Linux / UEFI / 内嵌 SFS
       ├─ TCG / Cortex-A72 / GICv2       → 单核启动与功能定位
       └─ KVM / host / 用户态 GICv2      → 单核冷启动验收 × 3
```

每个来宾在执行前核对同一摘要。宿主将实际进程、QMP 会话、启动输入和来宾串口绑定到本轮标识，离线检查器独立复算结果。TCG 与 KVM 共用相同的 zCore 启动制品，分开记录加速器、CPU 型号和中断控制器。Aunix 沿用自身已验证的机器配置。

## 3. 技术栈

| 输入 | 首选固定版本 | 核对内容 |
|---|---|---|
| Spark | AArch64、4 KiB 页、QEMU 8.2.2 `virt` | `/dev/kvm`、QEMU 程序与模块、GIC 能力、实际 argv。私有工具按 [PLAN-112](../../reports/plan-112.md) 核对来源和摘要 |
| Auto | `auto-lang@823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f` | 保持 `Cargo.lock`，核对 Rust、链接器、源码和输出。工作目录必须干净 |
| Aunix | `auto-os-distro@1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee` | [原 ARM64 入口](../../guides/aunix-arm64-kvm.md)锁定的 Nix 输入、内核、根盘和启动参数。使用隔离写层 |
| zCore | [8de51f4ee053bcaaf435897febf648bcb4d45479](https://github.com/rcore-os/zCore/tree/8de51f4ee053bcaaf435897febf648bcb4d45479) | `nightly-2026-09-01`、rust-src、llvm-tools-preview、ARM64 宿主可执行的 musl 工具、UEFI 和 SFS。原版与适配版分开构建 |

## 4. 需求分析与背景调查

- 需求依据为[设计 06 r8 §1.2](../../design/06-low-power-devices-and-kernel-roadmap.md#spark-arm64)、[交接与接收记录](../../guides/spark-zcore-arm64-handoff.md#spark-receipt)、[PLAN-103](../../reports/plan-103-delivery.md)、[PLAN-113](../../reports/plan-113.md) 和 [PLAN-142 §6](142-zcore-x86-64-native-counter.md#6-测试设计)。沿用 [PLAN-125](../../reports/plan-125.md) 的原生输出标准。x86_64 的固定地址取指失败仅是定位线索。
- Spark 接收时能用其他计划留存的 QEMU 创建暂停的实例。默认 KVM 请求 GICv2 失败，改为用户态 GICv2 后 QMP 报告加速已启用。尚未验证 EFI、IRQ、时钟或用户态。缺少指定 nightly、musl、`ld.lld`，Nix 与 Aunix 旧镜像是否可复用也须核实。
- 历史编译器 `4e0745ae687d2c1aa8840a87ed1ae39a87e0bb93` 在 Spark 本地缺失。经比对，新基线的 `ace-linux-hello.rs` 与 `linux_hello.at` 的 Git blob 分别为 `1f108f7882d5cf979d2352694ad2baa1af414f8b` 和 `a9c3571caa1af8d9918aa815c45a9ed2eb6330ff`，均与旧版相同。按新提交冻结整个编译环境，重新建立 ARM64 基准，禁止拿旧 x86 制品摘要签收。
- [既有 ARM64 探针](../../../scripts/probe_arm64_guest.py) 的 `connect`、`QMP.verify` 和 `observe` 提供对端和运行状态检查。其 `machine`、`validate_bundle`、`witness` 绑定 Linux 来宾配置。[原生检查器](../../../experiments/zcore/check_native.py) 固定 x86 OVMF、rboot 和装载条件。分别提取适用的检查原则，保留旧用例原有断言。
- 立项阶段已授权同步、设计、路线与计划登记。本轮 work 的写入范围限 `auto-os` 新实验目录、计划及其证据文档。其他仓以干净固定版本只读参与。zCore 只改隔离实验副本，保留可重放补丁。Windows 继续暂停内核开发，Spark 现有桌面工作和其他计划产物不作构建输入。涉及发布、全局安装、改兄弟仓或新增 GICv3 驱动时重新确认范围。

## 5. 详细设计

### 5.1 工具和输入

工具、原始源码、补丁、固件、应用、镜像和每轮输出分目录。清单记录来源提交、文件 SHA-256、版本、实际参数和构建日志。以 `file`、`readelf -h` 确认工具本身能在 Spark 执行，再用 `-dumpmachine` 和小样本检查输出目标。只读参考 PLAN-1523 的 QEMU 工具版本，正式复验使用本计划独立准备的副本。不得向 Nix 暴露主检出或用户目录。

[旧制备脚本](../../../scripts/prepare_arm64_guest.py)的 Counter 专用清单保持不变。先恢复可核对的 Aunix 基盘，必要时按固定版本在私有环境重建。在隔离副本中引入本实验的来宾监督入口和只读载荷，记录新增内容及其摘要。核对 Linux 来宾身份、内核和基盘，启动前后基盘摘要相同。缺基盘且无法重建时保留 A 未通过，可独立定位 B 的启动问题。

### 5.2 独立引导与故障定位

按 [Makefile](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/Makefile#L219-L270) 显式选择 `ARCH=aarch64 PLATFORM=qemu LINUX=1 SMP=1 MODE=debug`，关闭 LibOS。记录 `QEMU_EFI.fd`、`EFI/Boot/bootaa64.efi`、`Boot.json`、`disk/os` 和 cmdline 的最终内容摘要。根盘路径以 [fs.rs](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/src/fs.rs#L17-L80) 为准。内嵌 SFS 与外盘分别放不同标记，来宾报告实际读取结果。换内嵌内容后须重建内核并复核最终启动副本。

| 观察顺序 | 通过信号 | 失败时先检查 |
|---|---|---|
| 固件与内核入口 | 可区分固件、启动器和 zCore 本体的早期输出 | 核对装载地址、入口、semihosting 与 PL011 的输出路径。必要时补最小串口诊断 |
| 内存及中断 | 记录有效可用页、连续定时中断和一次阻塞后定时唤醒 | 先看内嵌镜像占用和内核 512 MiB 物理区间，再对比 IRQ、GICD 和 GICC。QEMU 配 1 GiB 不代表内核可用 1 GiB |
| 根盘和进程 | 读回预期标记，BusyBox 或最小静态首进程正常进入用户态 | 核对 SFS、首进程路径、ELF 映射、取指和异常寄存器 |
| Auto 执行 | 捕获执行结果、两条流的 EOF 及真实子进程退出 | 按 `execve`、装载、取指、系统调用、信号和回收顺序保存首错 |

先保存上游原版的结果，再按最小复现修补。旧补丁树 `86335bf7ec27a335f3658fdcb9f1e97bcb2d5350` 仅供查阅，不整组移入。每个实验补丁注明原因、关联反例与撤回后的差异。若 KVM 独有的中断故障可以稳定复现，再评估 GICv3 方案。

### 5.3 每轮取证

使用独立 QEMU 进程、私有 Unix QMP 套接字、串口、磁盘副本和随机轮次标识。禁用联网、端口转发、共享宿主目录及默认 `/tmp/serial.out`。启动前绑定 QMP 对端 PID、UID、轮次名和请求 ID。保存 `query-kvm` 和 `query-status`，执行 `cont` 后确认运行状态。通过独立的轮次输入或串口问答取得本轮来宾回显，不因更换轮次而重新编译 ELF 或改变冻结根盘。

来宾内 ARM64 监督程序校验将执行的只读文件，记录子 PID、执行路径和 `execve` 失败信息。优先用两个独立临时文件捕获 stdout、stderr。先以 `wait4` 回收指定 PID，保存原始状态字、退出码和信号，再分别用 `pread64` 从偏移 0 读到 EOF。若使用管道，须在子进程运行时并发排空两条流，并核对 EOF 与回收结果。

[原监督程序](../../../experiments/zcore/native/supervise.c)记录过故障后等待状态仍为 0 的情况。zCore 还须从内核日志独立核对同一 PID 的装载与正常退出路径，出现异常终止、证据冲突或缺失时判失败。保留原始字节、失败、超时、退出及清理结果。每次超时只回收本轮进程，复跑另建目录，任何失败中断连续通过计数。

### 规范增量

无。首期实验验证既有原生执行语义，未改变发布、安装或 ABI 合同。按实测更新设计 06、K-05 和交接入口，报告分别列出上游与适配版、TCG 与 KVM。已复现缺陷或验证缺口按[债务台账](../DEBTS.md)记录复现步骤、责任、关闭条件及本计划编号。

## 6. 测试设计

**PLAN-153 r1 专项计时规则（2026-12-30 用户批准）**　正式整机验收及其包装命令按既有冻结分阶段时限判定。QMP 握手 10 秒，Aunix 来宾 180 秒，zCore TCG 来宾 60 秒，zCore KVM 来宾 30 秒，回收清理 5 秒。保留准备、各阶段、每轮和整套的实际墙钟耗时。普通离线单测仍须逐例不超过 10.000 秒，含准备和清理。全部真实冷启动、正常关机、基盘前后核验、进程与 QMP 取证、正反例及连续三次 KVM 均须保留。规则仅适用于本计划的正式整机验收及其包装命令。

以下为执行期命令。`P` 为本计划私有目录，`R` 为其中新建的空轮次目录的绝对路径，`LANG_SRC` 为 §3 的干净编译器检出。先核对实际工具和输出目录，所有命令以失败即停方式执行。

```bash
set -euo pipefail
export ARM64_GUEST_SCOPE="$HOME/autostack/plan-artifacts/plan-153/auto-os"
P="$ARM64_GUEST_SCOPE"
test -d "$P"
test -d "$R"
[[ "$R" == "$P/"* ]]
[[ "$(realpath -e "$R")" == "$R" ]]
test -z "$(ls -A "$R")"
test "$(git -C "$LANG_SRC" rev-parse HEAD)" = 823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f
test -z "$(git -C "$LANG_SRC" status --porcelain)"
mkdir "$R/native"
(
  cd "$LANG_SRC"
  export CARGO_TARGET_DIR="$R/cargo-target"
  ACE_LINUX_ELF_LINKER="$(command -v ld.lld)"
  export ACE_LINUX_ELF_LINKER
  test -x "$ACE_LINUX_ELF_LINKER"
  cargo run --locked -p ace-native --example ace-linux-hello -- \
    crates/native/tests/cases/linux_hello.at "$R/native" --aarch64
)
readelf -h -l -d "$R/native/hello-ac.elf"
sha256sum "$R/native/hello-ac.elf"
```

目标内核的两组关键参数如下。专用启动器另加固件、磁盘、私有串口和 QMP，保存最终 argv。先以 TCG 检查原版，再用相同输入尝试 KVM。上游 `ACCEL=1` 只影响 x86 路径。

```text
-machine virt,gic-version=2                    -accel tcg -cpu cortex-a72 -smp 1 -m 1G -S -nic none
-machine virt,gic-version=2,kernel-irqchip=off -accel kvm -cpu host       -smp 1 -m 1G -S -nic none
```

| 用例 | 通过条件 | 必须拒绝或单列的情况 |
|---|---|---|
| V-01 输入 | 工具能在 AArch64 宿主执行。ELF64、小端、`EM_AARCH64=183`，无 `PT_INTERP` 或动态依赖，入口落入可执行装载段 | 错架构、入口越界、单字节替换、误用同目录 `hello.abc` |
| V-02 Aunix | 独立 ARM64 Linux KVM 来宾直接执行，记录实际 ELF 摘要与 V-05 的完整结果 | 宿主执行、仅旧 A2R 截图或换包 |
| V-03 启动 | 两种加速器下分别核对 §5.2 的内核入口、IRQ、唤醒、根盘和用户进程 | 只见固件或 banner、仅换外盘仍读旧内嵌镜像、LibOS |
| V-04 轮次 | QMP 对端、轮次、运行状态和来宾回显一致。KVM 要求 `present=true` 且 `enabled=true`，TCG 要求 `enabled=false` | 重放前轮日志、错 PID、仅 `prelaunch`、将 TCG 标作 KVM |
| V-05 执行 | 监督进程确认子进程成功执行同一摘要文件，stdout 恰为 `48656c6c6f2c20776f726c64210a`（14 字节），stderr 为空，正常退出 0，无信号。zCore 内核退出记录吻合 | 多一字节、stderr 非空、正确输出后退出 7、信号死亡、故障后伪零状态、缺 EOF 或回收了错误子进程 |
| V-06 重复性 | 同批固定输入，Aunix KVM 至少一次、zCore TCG 至少一次、zCore KVM 连续三次从新进程和新盘副本冷启，逐轮满足对应检查 | 恢复快照、重用运行中实例、漏掉失败、混用原版与补丁版凑次数 |

V-01、V-04 的伪造记录用离线单测验证。V-03 的错盘和 V-05 的错误程序在真实来宾生成，另立反例清单，记录预期拒绝原因。执行前冻结各阶段超时，保留实际耗时，本期不借用窗口的 10 秒指标。

以下为实际入口，均在 AutoOS 实施树根运行。`M` 指向已复核的输入清单，`OUT` 是全新的验收目录。

```bash
python3 -B -m unittest discover -s tests -p test_zcore_arm64.py -v
python3 -B experiments/zcore/arm64/run.py --manifest "$M" --out "$OUT" --suite native
python3 -B experiments/zcore/arm64/check.py --manifest "$M" --run "$OUT"
```

<a id="ac"></a>

## 7. 验收标准

- AC-01 · V-01 通过。可从固定提交与工具重建，清单能区分宿主工具、目标 ELF、原版与适配版。
- AC-02 · V-02、V-04、V-05 在 Aunix KVM 通过，保存来宾身份和精确双流，无需替换程序。
- AC-03 · zCore 独立内核在 TCG 和 KVM 均通过 V-03、V-04，原版首错和必要的最小补丁可复查。
- AC-04 · zCore 通过 V-05、V-06，与 Aunix 实际执行同一 SHA-256 的 ELF，跨来宾逐字节和退出状态一致。
- AC-05 · 全部反例按预期拒绝，独立检查器能从原始记录复算各项结果。报告列出失败、复现命令和未覆盖项，归档不扩大支持承诺。

## 8. 执行步骤

已获准从含本计划的 Spark `main` 建 `plan-153-dev`，路径 `~/autostack/.wt/os-153/auto-os`。主检出维护计划，构建和制盘在独立 Linux 目录。工作树内不建链接。上游源码和 SFS 制备留在 `P` 下的实验副本，使用私有 0700 目录，统一制备和验收前核实整机空闲。若接入任务系统，以以下 T 编号逐项登记。每步在此记录提交、命令、耗时及证据路径。

- [x] T-01 · work · 无前置。新增 `experiments/zcore/arm64/README.md` 与 `prepare.py`。核实 §3 工具、干净输入和 QEMU 能力，盘点 Aunix 基盘及重建条件，生成清单并执行 V-01 工具检查。关联 AC-01。
- [x] T-02 · work · 依赖 T-01。按 §6 编译并冻结唯一 `hello-ac.elf`，新增 `experiments/zcore/arm64/check.py` 和 `tests/test_zcore_arm64.py` 的 ELF 检查及 V-01 反例。关联 AC-01、AC-05。
- [x] T-03 · work · 依赖 T-02。先确认或重建 Aunix 基盘。新增 `experiments/zcore/arm64/run.py` 的 Aunix 路径与 `experiments/zcore/arm64/native/supervise.c`。执行 V-02、V-04、V-05，建立 A 的对照记录。关联 AC-02。
- [x] T-04 · work · 依赖 T-01、T-02。实现 `prepare.py` 和 `run.py` 的上游原版制盘与引导。若 T-03 缺少基盘，可先建共用入口，按单写者顺序接入两个来宾。复核内嵌 SFS、早期日志、中断和用户进程，在 TCG、KVM 依次执行 V-03、V-04，保存首处分歧。关联 AC-03。
- [x] T-05 · work · 依赖 T-03、T-04。用 ARM64 监督入口复跑 V-03～V-05。确需修补时在 `experiments/zcore/arm64/patches/` 新增最小补丁和复现说明。原版已通过则保留无补丁结果。关联 AC-03、AC-04。
- [x] T-06 · work · 依赖 T-05。完善 `check.py`、单测和真实反例，执行 §6 全套，冻结连续冷启与全部失败记录，新增 `docs/reports/plan-153.md`。关联 AC-01～AC-05。
- [x] T-07 · work · 依赖 T-06。从干净树离线复算并核对复跑说明、报告与债务，按实际结果更新设计 06 和 K-05，准备独立复审材料。关联 AC-05。

**实施记录（按时间顺序，首批阻塞已在后续补验解决）** · P、分支和基线见 §9。T-01 完成三仓干净独立检出，核对两个 Git blob，私有 nightly、31 个 Ubuntu 包和 QEMU 两个二进制与预期一致。旧基盘未保留，按 OS-103 同锁 COSMIC 制备。私有 Nix dry-run 28.475 s，350 项待建、936 项缓存。首次下载 128.033 s 停滞，保留原日志并经 HTTP/1.1 重试。10:50 起全机 PLAN-1520 正在编译，按 10 秒复查后再制备。等待期间的定向离线检查仅用合成样本，ELF 7/7（0.046 s）、QMP 10/10（0.033 s），不计来宾成绩。

T-01 · `15a61f7` 及后续日志修复。11:15:50 首次空闲时发现前台已切换，zpm 打开 /dev/kvm 为 EACCES（P/logs/kvm-access01）。权限按现场记录，KVM 仍须逐实例签收。11:16:07 起继续等 PLAN-1520 boot-2，11:31:14 空闲。两段约 1546 s、905 s（含中间工作，P/logs/occupancy）。首轮主机权限检查、次轮日志打开模式失败均留在 inventory-fail01/02。修正后 `prepare.py inventory` 0.930 s，清单 SHA-256 `d0681b388ec6acfaf8c2931be23b719d61ab00b45583c3d43eaff8b913476984`。Aunix 缓存 936/936 签名有效，重试 692.808 s。QEMU 8.2.2 报告 virt、kvm、tcg，原生 GCC 13.3.0、LLD 18.1.3、musl 样本 ELF64 ARM 无动态依赖。V-01 工具项通过，不含来宾加速结论。

T-02 · 11:31:20 起 `prepare.py hello --out "$P/hello"`（32.005 s 墙钟，Cargo 31.833 s，dev），清单 SHA-256 `35837161d68b858a4d3b79abd74227ca6c93d0347163826f61da11e001796817`。唯一 AC ELF 2464 B，入口 0x210248，三段静态可执行文件 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`。V-01 实件与四项逐一变异 0.021 s，拒绝 EM_X86_64、入口 0、尾字节翻转、同目录 305 B hello.abc（P/logs/real-elf）。编译器工作树与锁未变。AC-01 生成和检查通过。

T-03 · 制备成功，V-02 受阻。Aunix 同锁 COSMIC 加串口监督服务，350 项构建和原入口校验 216.697 s，根盘 SHA-256 `99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236`。监督器及反例、只读载荷制盘和回读 0.285 s。P/linux01 首次 `--suite aunix` 含校验共 17.565 s，QEMU 在 QMP 前报 `failed to initialize kvm: Permission denied`，基盘前后相同。未改宿主权限，未用宿主代跑。Aunix KVM 无法启动期间按 T-04 依赖先独立定位 zCore。离线 Capture 8/8，0.034 s。

T-04 · 上游对照与诊断，KVM 项未过。SFS 首轮 5.744 s，nightly 的 rlib 元数据占位文件导致直接指定 rlib 失败，见 P/sfs-fail01。改用 crate 搜索后原锁成功，打包回读 0.555 s，原版 debug 构建制盘 29.656 s。P/up01 依序 TCG 5.284 s（PID 3993719，QMP running，enabled=false），KVM 0.094 s（PID 3993763，权限拒绝）。TCG 固件、Rayboot、内核页表、首进程成功，首次 write 在 get_file_like 初始化 u128 时 panic，即使 QEMU 返回 0。P/dbg2/trace 记录未对齐地址 0xffff00004091a508。

T-04 · 独立 TCG 诊断，不计 KVM 或 Aunix。P/r01 修复内核栈后串口回显、标记、摘要和阻塞唤醒可见，子进程因 SP 未对齐 exit_group(70)。P/r02 修复用户栈后 0x230460 写故障，wait4 伪零。P/r03 修复固定地址后首次得到准确 14 字节及双 EOF，但 P/r03-exit7 与 r03-fault 真实反例仍报伪零。各次启动 5.578、5.359、5.425、5.257、5.230 s。详见报告及 P/logs/adapt*。T-03、T-04 未签收，后续材料限独立诊断。

T-03/T-04 部分结果 · `1c185ab` 制盘及来宾入口，`2e51e69` 上游对照与前三处修复，`5371600` 退出语义和内核取证，`6dedd0d` 增加轮次变异。仅在私有副本复现。P/r04 对 exit7 和 fault 分别得到 1792、4，r05 确认只读内嵌盘、可用页、IRQ 30/33 和阻塞唤醒。独立诊断 `--suite tcg` 重新采集至 P/tcg02，共 29.801 s，正例与五个反例均符合预期。P/linux-tcg01 使用 `--suite aunix-tcg` 诊断同锁 Linux 监督路径，启动至回收 169.029 s。保留原检查器对终端前缀的拒绝，修正后原件复算通过。两端均为 TCG，实际执行同一 ELF，stdout 14 字节且相同、stderr 为空、精确回收并正常退出 0。见[报告](../../reports/plan-153.md)与[复跑命令](../../../experiments/zcore/arm64/README.md)。

首次失败批次 · P/batch01/manifest.json 及 P/native01，按 §6 执行。11:48:36 空闲时启动，Aunix KVM 在 QMP 前因设备权限拒绝退出，共 18.377 s。默认检查器 6.300 s 拒绝缺轮次的批次。干净树 P/logs/clean01 单测 39/39 共 0.063 s，Aunix 与 zCore 两个 TCG 诊断分别复算 6.101、0.434 s。P/evidence01/SHA256SUMS 记录 181 项。AC-01 通过，AC-02～05 未签收。KVM 连续冷启 0/3。T-03、T-04 受阻，T-05～T-07 的可独立诊断与文档已保留，待补 KVM 和完整矩阵。恢复顺序见[验证债务](../DEBTS.md#zcore-arm64-153)。

T-03 补验通过 · 2026-12-29 16:14:46 恢复执行，检查前已存在 zpm:rw-，O_RDWR 打开 /dev/kvm，KVM API 12（P/logs/kvm-access02）。本轮获准临时添加当前用户 ACL 并在验证后撤销，已有访问权故未更改。原始证据 181 项复核一致。空闲后用原清单 P/linux/manifest.json 在 P/linux02 运行 `--suite aunix`，命令总计 119.167 s，其中 QEMU 轮次 112.685 s，QMP 0.513 s，来宾 99.485 s，正常断电，基盘前后相同。PID 326546，QMP 同 PID、UID 1001、present 和 enabled 均 true、cont 后 running。监督 PID 783，回收 PID 784，原摘要、14 字节、空 stderr、双 EOF 及零状态。离线复算 6.608 s。AC-02 通过，V-02、V-04、V-05 见 P/logs/linux02、verify-linux02。

T-04 补验完成 · 上游原版的失败对照已在两种加速器实测，V-03 完整通过仍须 T-05。P/up02/cold1 以指定用户态 GICv2 进入 running，30 s 后停在 UEFI，CPU PC 0x7bb1b95c，只有 101 字节控制序列。旧适配版 P/kvm-diag01 同样超时。P/fw03～05 寄存器采样可影响固件等待，fw06 仅查状态、fw07 关闭菜单和 fw08 仅设倒计时均未在 7 s 内进入内核。fw09 用 `-boot menu=on,splash-time=0` 进入 Rayboot。原版 fw10、fw11 仅改该参数，不采样寄存器、不注入输入或 IRQ，QMP 确认 KVM 已启用且运行。分别在 0.631、0.960 s 观察到同一异常，保存后用 QMP quit 结束诊断。PC 0xffff000040254798 对应 kernel-hal/src/bare/debug_console.rs 的 HLT #0xf000。P/logs/up-verify 复核原版 TCG 与两次 KVM 的命令、盘、QMP 对端和首错，0.386 s。与原版 TCG 在 write 的 panic 分开保留，均不计成功冷启。

T-05 完成 · T-03、T-04 补验提交为 `22f36e0`、`6df84b1`。新增 0006 PL011 日志分帧与 0007 ARM64 测试调度器空闲轮询。[补丁说明](../../../experiments/zcore/arm64/patches/README.md)记录逐项复现。P/kvm-diag06 在睡眠阻塞至 30 秒超时，PC 0xffff000040260c58 紧邻 WFI，P/irq01、irq02 证明寄存器采样会改变观察结果。两次制盘分别从 16:35:19、17:03:02 等整机空闲约 1574、1499 秒，P/k06、k07 增量 debug 制盘 3.261、1.785 秒。P/m07 同一清单运行 `--suite diagnose`，KVM cold1（PID 395823）1.388 秒、TCG reference（PID 395873）2.060 秒。两端均在 128458 个有效页、只读内嵌盘、真实 IRQ 30 及 33、阻塞后唤醒、相同子 PID 1039 装载和正常回收、双流与双 EOF 上通过 V-03～05。P/logs/pair07 复算 0.270 秒，unitK07 单测 45/45 共 0.067 秒。诊断未计入连续三次验收。空闲轮询仅适用于 baremetal-test，未验证 WFI 节能唤醒。

T-06 完成 · `3cb79a1` 干净树，17:28:27 整机空闲，按 §6 执行，P/batch02/manifest.json SHA-256 为 `2c0735a04a996b297588554c660671f0cc7a125c2cc8dbcc3350edda97e57a63`。P/native02 十轮 135.922 秒。Aunix KVM 107.948 秒（来宾 97.414 秒，含 VT 服务关机等待）、zCore TCG 2.018 秒、KVM 冷启动 PID 398442、398447、398525 依次 1.180、1.605、1.563 秒。正例均为原 SHA-256、14 字节、空 stderr、双 EOF、正常退出 0。五个 KVM 真实反例分别拒绝错误盘标记、多字节、非空 stderr、退出 7 和信号 4。P/logs/native-check02 复算 5.758 秒，P/logs/summary02 提取与比对 5.788 秒。AC-01～05 已取得全部证据。两份索引复核通过，P/evidence02/SHA256SUMS 共 437 项。见[正式十轮记录](../../reports/plan-153.md#41-同一清单的十轮验收)。

T-07 完成 · 以 T-06 提交 `82acf4b1e2b428bc80f6a8d1d643ce7723f43f8d` 的干净树执行 §6 的单测与默认复算。P/logs/clean03 与 clean-unit03 记录 45/45 共 0.075 秒、原始十轮复算 5.712 秒、两份证据索引、四个固定源码目录、累计补丁原件、工作树无链接、文档链接及差异检查。设计 06 §1.2、K-05 A/B、交接、债务和报告已同步。复审材料见[复跑说明](../../../experiments/zcore/arm64/README.md#在-spark-恢复本次执行)。本轮设备原有 ACL 前后一致，未新增、撤除或修改任何授权。

review 独立核验 r1 与实施提交，复算正反例并独立重放同一矩阵。merge 在同步后的组合上复核改动和受影响验收、运行应用子模块体检，按复审结果处理报告与归档。任何必验项受阻时保留未完成状态。

## 9. 复审记录

- 2026-12-29 · `stage: new` · PLAN-153 r1 · `outcome: pass` · `next: work`。用户要求在 Spark 完成设计、路线和计划登记。基线为 `auto-os@b9fbb5b79b0faaef215b0653c6ea20609085fe9b` 的交接文档、PLAN-142 §6～7，以及本次同批提交的设计 06 r8 §1.2、K-05 A/B、本文 §1～8。此条只记录计划就绪，工作、独立复审和合入均未开始。

- 2026-12-29 · `stage: work` · r1 · 从远端 main `f69d179e3163c5d8c98ed1176a98633e7f4c5033` 创建 `~/autostack/.wt/os-153/auto-os`，分支 `plan-153-dev`。T-01 开始。P 为 `~/autostack/plan-artifacts/plan-153/auto-os`，权限 0700。用户授权执行至 T-07 和本地提交，未授权全局安装、外仓修改、GICv3、复审、合入或推送。

- 2026-12-29 · `stage: work` · r1 · `outcome: blocked` · `next: work`。实施代码至 `6dedd0d`，输入固定为 §3，详见 §8。T-01、T-02 完成。执行用户打开 /dev/kvm 返回 EACCES，尚无本轮 KVM 客体运行证据。恢复当前用户正常的设备访问后从 T-03 补验，继续 T-04～T-07。尚未进入独立复审。

- 2026-12-29 · `stage: work` · PLAN-153 r1 · `outcome: pass` · `next: review`（待用户另行启动）。`~/autostack/.wt/os-153/auto-os`，`plan-153-dev`，基线 `f69d179`，执行代码 `3cb79a1`，含正式报告的干净核验提交 `82acf4b1e2b428bc80f6a8d1d643ce7723f43f8d`。依赖为 §3 的 zCore 8de51f4、auto-lang 823efda、auto-os-distro 1097f41、nightly-2026-09-01 及 QEMU 8.2.2。T-01～07、V-01～06、AC-01～05 通过，正式十轮 135.922 秒，干净树单测 0.075 秒、默认复算 5.712 秒。完整命令、逐例耗时、失败记录与证据索引见 §8 及[报告](../../reports/plan-153.md)。独立复审、复审重放、合入前组合与子模块检查均待后续执行。未合入、归档或推送。

- 2026-12-30 · `stage: review` · r1 · `review_scope: final` · `reviewed_commit: 34d4461038852b2b4bbc63851e54fa949d38494e` · `outcome: needs_fix` · `next: work`。独立复审者 final153，基线 f69d179。独立 native 十轮实测通过，AC-01～04 保留。原始系统调用冲突和缺失、超限清理时间未被拒绝，影响 V-05、AC-05，重开 T-06、T-07，5/7。见[初审结论](../../reviews/plan-153.md#第一轮终审)，复审文档单独提交 `9575569`。

- 2026-12-30 · `stage: work` · r1 修复一轮 · `outcome: pass` · `next: review`。实施树、基线和 §3 依赖不变。`b6500d6963b9cf81a544ad15479cca1013c1817b` 仅改离线核验、测试和说明，未改动内核、ELF、时限及启动入口。T-06 修复 F-01、F-02，新增关机终态核验。T-07 在该干净树重放两组各 12 项独立反例和对照，全部符合预期（0.805、0.694 秒）。两套真实十轮复算 5.605、5.628 秒，旧 zCore TCG、Aunix KVM 和 Aunix TCG 专项分别为 0.374、5.240、5.221 秒。51/51 单测 0.067 秒，整机等待 65.444 秒。见 P/review153-01/work2。AC-01～04 原始结果沿用，AC-05 的缺陷已定位修复。待复审者再次独立重跑，判定完整验收及时间要求。

- 2026-12-30 · `stage: review` · r1 · `review_scope: final` · `reviewed_commit: 450b5561d75b6033a8fda7b4b6503fb71897a01c` · `outcome: needs_fix` · `next: work`。同一独立复审者 final153，基线 f69d179，第二轮复审文档 `9b339bd`。F-01、F-02 关闭，AC-01～05 功能实测通过。两轮均超过通用测试成本上限，F-03 未通过，重开 T-06、T-07，5/7。前轮误收源于只核对汇总事件及漏查清理时限，六项新增永久测试与新旧批次针对性变异已覆盖。剩余耗时来自完整系统运行，未出现原缺陷回归。见[第二轮独立复审](../../reviews/plan-153.md#第二轮终审)。本地提交，未合入、归档或推送。

- 2026-12-30 · `stage: work` · r1 计时复核 · `outcome: pass` · `next: review`。用户批准 §6 的专项计时规则并要求保留完整矩阵及正常关机。复核 `bc247cd` 与 `450b556` 的运行与检查代码、测试、七份补丁及联合清单均未变。T-06、T-07 恢复至 7/7。P/delivery153/timing.log 复查原批和两轮复审共 30 个来宾，分阶段均在限内。单测 51/51 共 0.101 秒，最长单项 0.013839 秒以内。三批默认复算分别 5.782、5.804、5.847 秒，四份索引逐项通过。未裁剪、替换或拼接任何轮次。

- 2026-12-30 · `stage: review` · r1 · `review_scope: final` · `reviewed_commit: c31c2282263aa78ae7c6c1c59f8592c8f730f0af` · `outcome: pass` · `next: merge`。原独立终审者 final153 按用户批准的 §6 专项规则复核三套真实矩阵及 51 项普通单测。F-03 关闭，F-01、F-02 保持关闭。T-01～07、V-01～06、AC-01～05 全部通过，7/7。见[第三轮终审](../../reviews/plan-153.md#第三轮终审)，文档单独提交 `04154b8`。用户授权通过后合入 main、归档、推送。

- 2026-12-30 · `stage: merge` · PLAN-153 r1 · 7/7 · `prepared` → `landed` → `canonical_verified`。用户批准专项计时并授权通过后合入、归档与推送。主线包含 PLAN-154 和任务栏提交 `88a49a3756939f98d7996eaaf160ef6d8baf1df2`。23 项 range-diff 全部等价，完整 Git 差异逐字节一致。终审基线 `c31c228` 对应 `12e4fa7`，终审报告 `04154b8` 对应 `cf2df8b`。交付 `9dcbb53a3bfd272ac1506f76d0c670c152aed967` 已快进合入 main，33 个改动文件复核一致。组合单测 51/51，整套 126.774 秒、复算 5.683 秒，KVM 三连启及全部反例通过。子模块体检 31 个入口完整。无新增规范或目标。[合入复验](../../reports/plan-153.md#8-合入复验)及[独立复审](../../reviews/plan-153.md#第三轮终审)记录证据与限制。

- 2026-12-30 · `stage: merge` · PLAN-153 r1 · `archived` → `cleaned` · `outcome: pass`。归档提交 `7f1041691b7b08be005b316ebce08356ad4bad40`，7/7。主检出复查 62 处工作流引用与 98 处改动链接（0.034、0.158 秒），应用健康与固定依赖 0.774 秒，51 项单测 0.063 秒。四套真实十轮原件分别复算 5.574、5.559、5.586、5.641 秒。已核实祖先、工作树清洁、无忽略产物及跨平台 wt-guard 链接扫描，通过后移除已合入的工作树、空组和本地实施分支。P 按 OS-153-WFI 保留，含失败、冻结输入、四套矩阵及变基前提交包。责任与关闭条件见[台账](../DEBTS.md#zcore-arm64-153)。

## 10. 待澄清事项

F-03 的计时适用范围已由用户明确，见 §6。本期无待澄清事项。

ARM64 测试调度器空闲轮询仅支持本期引导与原生程序验证。恢复 WFI 的条件见[债务台账](../DEBTS.md#zcore-arm64-153)。K-05 C～E 另行立项。若后续需全局安装、跨仓源码改动、GICv3 驱动或扩大范围，先说明原因并取得用户确认。
