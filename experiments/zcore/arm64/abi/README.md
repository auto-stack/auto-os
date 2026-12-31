# Spark ARM64 上复跑 K-05 C

[PLAN-158 r1（原实施编号 PLAN-156）](../../../../docs/plans/archive/158-spark-zcore-arm64-linux-abi.md) · [执行报告](../../../../docs/reports/plan-158.md) · [独立终审](../../../../docs/reviews/plan-158.md#review-03) · [补丁顺序与撤回对照](patches/README.md) · [A、B 原件](../README.md)

这里验证同一套 AArch64 GNU PIE、私有 DSO 和 Nix 运行库在 Aunix Linux 与独立 zCore 上的装载、线程、回收和本地 IPC 行为。静态回归复用 PLAN-153 的 Auto ELF 和四个错误程序。正式判据见计划 §6、§7、§10。下文的 `11` 是示例批号，实际证据位置和结论以报告为准。

## 选择入口

所有路径都先完成下一节的环境设置、负载检查和日志函数定义，再按目的进入对应章节。

| 目的 | 入口 | 所需输入 |
|---|---|---|
| 只读复算已有正式证据 | 跳到「离线复算」 | 保持原位置的载荷、C 清单、工具、内核和完整十轮目录 |
| 从已有环境重跑 | 从「制备载荷」或「正式十轮」开始 | 已核实的私有环境，使用新输出名 |
| 首次恢复环境 | 复算 A、B，执行一次 `bootstrap.sh`，再制备 | Spark 上完整的 PLAN-153 制品和源码 |
| 定位单项失败 | `baseline` 或 `diagnose` | 对应内核清单，单独保留失败及成功对照 |

## 路径、权限与整机占用

在 Spark AArch64、4 KiB 页、Ubuntu 24.04 的 Bash 中执行。工作目录取 PLAN-156 实施树，工作树清理后，如已合入，可从含对应代码的独立主检出 `~/autostack/spark-k05/auto-os` 执行。保护 `~/autostack/auto-os` 的桌面工作。P153 只读，P 由当前账号独占，禁止跨仓文件系统链接。所有输出名须未使用，不能覆盖失败轮。

```bash
set -euo pipefail
umask 077
cd "$HOME/autostack/.wt/os-156/auto-os"
D=experiments/zcore/arm64/abi
P153="$HOME/autostack/plan-artifacts/plan-153/auto-os"
P="$HOME/autostack/plan-artifacts/plan-156/auto-os"
test "$(realpath -m "$P")" = "$P"
mkdir -p "$P"
test -O "$P"
test "$(stat -c %a "$P")" = 700
mkdir -p "$P/logs"
test "$(uname -m)" = aarch64
test "$(getconf PAGESIZE)" = 4096
git rev-parse HEAD
git status --short
```

**每次统一制备、统一验证和正式验收前都要等整机空闲。** 查已有协调记录，保存下列快照。若其他构建、测试或来宾还在运行，记录等待起止，重新采样后再决定。只有已获授权的开发期增量制备、单项诊断和单项开发复算可以并行，仍须留快照。不要停止别人的进程。等待时间与实际命令耗时分开记录。

```bash
snapshot=$(mktemp "$P/logs/load.XXXXXXXX")
{
  date -Is
  uptime
  free -h
  df -h "$P" "$P153"
  ps -eo pid,ppid,etime,comm,args
} | tee "$snapshot"
```

下列示例函数为每条命令保存工作目录、参数、合并输出、退出码和墙钟纳秒。先看负载再执行，函数本身不判断空闲。每次重试更换日志名。

```bash
plan156_record() {
  local log="$P/logs/$1" start stop status
  shift
  mkdir "$log" || return 1
  pwd > "$log/cwd"
  if [[ "$1" == python3 && "$3" != "$D/run.py" && "$3" != "$D/prepare.py" ]]; then
    set -- timeout 9.96s "$@"
  fi
  printf '%q ' "$@" > "$log/command"
  printf '\n' >> "$log/command"
  start=$(date +%s%N)
  if "$@" > "$log/output" 2>&1; then status=0; else status=$?; fi
  stop=$(date +%s%N)
  printf 'exit=%s start_ns=%s stop_ns=%s elapsed_ns=%s\n' \
    "$status" "$start" "$stop" "$((stop-start))" | tee "$log/time"
  return "$status"
}
```

## 还原固定输入

按计划 §3 对照固定摘要和 Git 树。四批旧证据逐条离线复算，无须 KVM。历史清单只允许对已失效的 `tools.sha512` 做同摘要重定位，原址及回退目标均核规范路径和每级父目录，仅允许旧包内已有的 `usr/bin/musl-gcc` 指向同目录 `aarch64-linux-musl-gcc`。详见 [replay153.py](replay153.py)。缺少其他文件时保留报错，按原锁恢复，禁止修改旧清单。

```bash
sha256sum "$P153/batch02/manifest.json" "$P153/hello/native/hello-ac.elf"
git rev-parse HEAD:experiments/zcore/arm64/patches
plan156_record old-native11 python3 -B "$D/replay153.py" --source "$P153" --batch native02
plan156_record old-review1-11 python3 -B "$D/replay153.py" --source "$P153" --batch review153-01/native
plan156_record old-review2-11 python3 -B "$D/replay153.py" --source "$P153" --batch review153-02/native
plan156_record old-delivery11 python3 -B "$D/replay153.py" --source "$P153" --batch delivery153/native
```

首次初始化前确认当前会话可读写 `/dev/kvm`，并具备 Python 3.12、Git、Make、宿主 AArch64 GCC/binutils、可用的 `bwrap` 和 e2fsprogs。权限不足时停止需要 KVM 的步骤，旧计划的临时 ACL 授权不沿用。不得自行全局安装或修改其他会话权限。

```bash
test -r /dev/kvm && test -w /dev/kvm || exit 1
plan156_record bootstrap11 bash "$D/bootstrap.sh"
```

[bootstrap.sh](bootstrap.sh) 仅在尚无工具和源码的私有根执行一次。它复制 QEMU 8.2.2、Cargo 缓存、Rust `nightly-2026-09-01` 和 Nix store，在副本中重定位 musl 配置，独立克隆上游 `8de51f4ee053bcaaf435897febf648bcb4d45479`，复制 SFS 打包器和 Nix 闭包清单。已有环境跳过此步。初始化中断时保留部分产物和首错，先查缺项，不清空 P。

## 制备载荷与基线对照

只有 [prepare.py](prepare.py) 显式编译。启动、检查、离线反例及缺缓存路径均不编译。确认磁盘余量、空闲和 KVM 权限后，按顺序执行。

```bash
export TMPDIR="$P/tmp"
test -r /dev/kvm && test -w /dev/kvm || exit 1
plan156_record payload11 python3 -B "$D/prepare.py" payload --source "$P153" --out "$P/payload11"
L="$P/payload11/manifest.json"
sha256sum "$L"
plan156_record aunix11 python3 -B "$D/run.py" --suite aunix --manifest "$L" --out "$P/aunix11"
plan156_record check-aunix11 python3 -B "$D/check.py" --suite aunix --manifest "$L" --run "$P/aunix11"
```

`payload` 在隔离的 Nix 环境用 GCC 15.3.0、binutils 2.46、glibc 2.42-100 构建 ARMv8-A 程序与库，宿主 GCC 构建裸系统调用监督器。编译和 `readelf` 输出保存在命令日志。检查 [准入条件](admission.py)、`gnu/`、`sfs-root/`、`vdb/` 和 `payload.ext4`。两端主程序都直接执行 `/run/os153/bin/probe`，依靠 PT_INTERP 和 RUNPATH 找库。不得手工调用加载器或注入搜索路径。清单中的 `@plan/` 相对于 P，保留清单指向的整个目录。

**七补丁基线只用于定位。** 首次从干净上游复现 T-03 时先制备 `ab`，再制备 `c`。若 `P/src/adapted` 已有 C 增量，用原有 A、B 清单复查基线，不要重置开发树。基线分别尝试 TCG 和 KVM 的 `hello`、`load`，记录四份原件。即使 QEMU 返回 0，仍须查看首个内核错误。用 `--case hello` 分开复核静态对照，动态失败按报告记录首错。

```bash
plan156_record ab11 python3 -B "$D/prepare.py" kernel --variant ab --payload "$L" --out "$P/ab11"
B="$P/ab11/manifest.json"
plan156_record before11 python3 -B "$D/run.py" --suite baseline --manifest "$B" --out "$P/before11"
plan156_record check-ab11 python3 -B "$D/check.py" --suite baseline --case hello \
  --manifest "$B" --run "$P/before11"
```

## 正式十轮

再次确认空闲。[kernel.py](kernel.py) 在固定上游的独立 Git 索引中按序重放七补丁和 C 增量，比对实际二进制 diff。私有源码只允许从一致前缀前进。保留 `kernel.patch`、打包与构建日志、三份 SFS 及回读目录、EFI 启动盘和回读的内核、配置、启动器。正式清单要求 `variant=c`。每条离线命令单独计时。

```bash
L="$P/payload11/manifest.json"
plan156_record c11 python3 -B "$D/prepare.py" kernel --variant c --payload "$L" --out "$P/c11"
M="$P/c11/manifest.json"
sha256sum "$M"
plan156_record test-ab11 python3 -B -m unittest discover -s tests -p 'test_zcore_arm64.py' -v
plan156_record test-abi11 python3 -B -m unittest discover -s tests -p 'test_zcore_arm64_abi.py' -v
```

单独复查全机快照和协调记录，确认空闲后启动正式批次。

```bash
test -r /dev/kvm && test -w /dev/kvm || exit 1
plan156_record full11 python3 -B "$D/run.py" --suite full --manifest "$M" --out "$P/full11"
```

| 顺序 | 目录 | 来宾与判据 |
|---|---|---|
| 1 | `linux` | Aunix KVM，`virt`、host、4 核 8 GiB，完整场景及正常断电 |
| 2 | `reference` | zCore TCG，`virt,gic-version=2`、cortex-a72、1 核 1 GiB，完整场景 |
| 3～5 | `cold1`、`cold2`、`cold3` | zCore KVM，`virt,gic-version=2,kernel-irqchip=off`、host、1 核 1 GiB，连续三次完整冷启动 |
| 6～10 | `wrong-disk`、`extra`、`stderr`、`exit7`、`fault` | 同一 zCore KVM 配置，逐轮验证换外盘仍读内嵌标记、stdout 多 0x00、stderr 写 0x48、退出 7、UDF 信号 4 |

十轮串行，共用同一份 C 清单。每轮启动新的 QEMU 进程，使用独立 QMP 和新盘副本或写层，不恢复快照。zCore 各轮共用同版固件、启动器和内嵌盘，使用 `-boot menu=on,splash-time=0`，要求 GICv2 可模拟。

前五轮各自依次运行 `hello load nointerp wrongarch nolib tls badtls threads futex wait adopt uds rights map lock joint lifetime`。lifetime 在两次独立打开并映射后关 fd、去名，检查正常和致命退出，父进程读写存活视图直到最后退出。静态原件要求 stdout 精确为 `Hello, world!\n` 的 14 字节、stderr 空、双 EOF、退出 0。缺解释器和错架构应由内核拒绝，缺库应在成功 exec 后由加载器拒绝，坏 TLS 库须实际装载并观测到串值。后五轮同样必须到达指定判据并正常关机。

**专项时限按轮独立判定。** QMP 10 秒，来宾含正常关机分别为 Aunix 180 秒、zCore TCG 60 秒、zCore KVM 30 秒，回收 5 秒。整机运行及其包装命令使用这些阶段时限，各阶段不得借用余量。保留准备、握手、来宾、监督器结束、关机、清理、摘要与整条命令墙钟。普通离线单测和离线测试包装命令各自最多 10.000 秒，含准备、子进程、断言和清理。以外层计时为准。

## 离线复算与证据

从已有批次复算时将 `M` 和 `R` 指向同批原件，先核对报告中的清单摘要和代码版本。只为本次检查日志、反例和索引另取新名字。保持原进程目录和盘副本 inode。这些命令不启动虚拟机。

```bash
M="$P/c11/manifest.json"
R="$P/full11"
plan156_record check-full11 python3 -B "$D/check.py" --manifest "$M" --run "$R"
plan156_record controls11 python3 -B "$D/controls.py" --manifest "$M" --run "$R" --foreign "$P/full01" --out "$P/controls11"
plan156_record summary11 python3 -B "$D/summary.py" "$R" --out "$P/summary11.json"
```

- `suite.json` 在首轮前固定清单摘要、批次 ID 和各轮独立随机挑战。逐轮核 `process.json` 的 PID、UID、cwd、实际 argv、QMP 对端、事务 ID、轮次、加速状态、盘副本和阶段耗时。核 `prelaunch → cont → running`，KVM 的 present/enabled 均为真，TCG 为真/假。
- Aunix 使用独立 qcow2 写层及只读 vdb。制备载荷和实际启动前后校验完整基盘。离线核前后摘要、backing 路径、基盘内的加载器及 libc、OS103 见证、PID 1、实际映射、`System Power Off` 和 `reboot: Power down`。
- zCore 保存 `serial.raw`，复算时核对静态、动态及助手 exec 的本轮 OS156 环境、角色和原始调用，重新拆分 PL011 并逐字节比对 `serial.log`、`kernel.log`。交叉核对 UEFI、SFS、IRQ 定时唤醒、监督器双流、原始 syscall 与进程事件、首进程退出和 shutdown。两端均保留 `qemu.log`。
- [controls.py](controls.py) 先复核原件及未改的隔离副本，再执行输入与证据变异。检查 `inputs.json`、`accepted.json`、各变异记录和 `results.json` 的目标、摘要变化及拒绝原因。`summary.py` 仅生成索引。命令日志、索引和负载快照留在批次目录外。
- `--foreign` 只为拼接反例提供另一批 cold2 的真实 nointerp 片段。先验来源批次、QMP 和串口摘要，替换目标 cold1 的整个子树并重封外层索引，要求因 exec 挑战不符而拒绝。可指定其他完整批次。省略该参数只做同批跨轮对照，不能代替跨批验证。旧 16 场景批次的完整复算应使用其记录的历史代码。
- [栈检查](stack_check.py) 从原始线程区间核对保护回退、页表读回、释放和复用。[退出检查](ipc_events.py) 核对存活引用从各子进程回收后的 1 降至最后的 0。显式解除的 map、joint 仍单独核验。

## 开发诊断与重试

开发期可用 `--variant development` 封存未整理成补丁的私有差异，仅用于诊断。下例使用已有的 C 清单，`--mode` 可改为 `tcg`。逗号分隔的用例各自独立启动。用 `check.py --suite diagnose --case load` 可单独复查某一项。

```bash
plan156_record diag11 python3 -B "$D/run.py" --suite diagnose --mode kvm --case hello,load \
  --manifest "$M" --out "$P/diag11"
plan156_record check-diag11 python3 -B "$D/check.py" --suite diagnose \
  --manifest "$M" --run "$P/diag11"
```

失败时保存命令、退出状态、首错、原始串口、QMP、补丁与前一版对照。超时只清理本轮进程。强制终止、启动失败、缺记录均不得计作预期拒绝。正式批次中断、超时或任一轮失败，连续计数归零，换全新目录从第 1 轮重来。改动载荷、内核或补丁后重新制备受影响的制品和清单。禁止续写旧批次、跨批拼接或用单项诊断、宿主 Linux、LibOS 替代整机验收。

结论仅适用于计划固定的 ARM64、单核 zCore 与所测 ABI 组合。Counter、RQHost、图形栈、发行包、SMP、硬件与功耗验证均不在本次复跑范围。
