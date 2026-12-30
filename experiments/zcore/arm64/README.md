# Spark 上的 AArch64 原生 ELF

[PLAN-153 r1](../../../docs/plans/archive/153-spark-zcore-arm64-native.md) · [K-05 A/B](../../../docs/roadmaps/autoos-kernel-ports.md#k-05)

在包含 PLAN-153 的 AutoOS 仓库根运行。先查全机编译、测试与虚拟机占用，空闲后串行制备。所有输出使用独立的 0700 目录。失败时保留原目录，用新名字重试。检查与运行入口不编译。

## 工具和源码

在 Spark Ubuntu 24.04 arm64，使用已有的 stable 1.100.1 (20ddd0171)、GCC、binutils、bwrap、e2fsprogs 和 Python 3.12。先登记私有目录，按 [PLAN-103 的私有环境](../../../docs/guides/aunix-arm64-kvm.md) 核对 Ubuntu 索引。已存的 deb 可用 `tools.sh unpack` 离线重放。脚本校验 noble 和 noble-updates 的 InRelease、Packages 与 31 个 SHA-512，仅在解包副本重定位 musl GCC 的 specs。原生 gcc 的三元组仍是 aarch64-linux-gnu，用静态样本另验输出。实际来宾监督器使用裸系统调用。

```bash
set -euo pipefail
umask 077
export ARM64_GUEST_SCOPE="$HOME/autostack/plan-artifacts/plan-153/auto-os"
P="$ARM64_GUEST_SCOPE"
D="$PWD/experiments/zcore/arm64"
mkdir -p "$P"/{src,logs,root-nix/var/nix,tmp,home}
export TMPDIR="$P/tmp"
git clone --no-hardlinks --no-checkout "$HOME/autostack/auto-lang" "$P/src/auto-lang"
git -C "$P/src/auto-lang" checkout --detach 823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f
git clone --no-hardlinks --no-checkout "$HOME/autostack/auto-os-distro" "$P/auto-os-distro"
git -C "$P/auto-os-distro" remote set-url origin git@github.com:auto-stack/auto-os-distro.git
git -C "$P/auto-os-distro" checkout --detach 1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee
git init "$P/src/upstream"
git -C "$P/src/upstream" remote add origin https://github.com/rcore-os/zCore.git
git -C "$P/src/upstream" fetch --depth=1 origin 8de51f4ee053bcaaf435897febf648bcb4d45479
git -C "$P/src/upstream" checkout --detach FETCH_HEAD
bash "$D/tools.sh" fetch
(
  export CARGO_HOME="$P/cargo" RUSTUP_HOME="$P/rustup" CARGO_NET_GIT_FETCH_WITH_CLI=true
  rustup toolchain install nightly-2026-09-01 --profile minimal --component rust-src,llvm-tools-preview --no-self-update
  cd "$P/src/upstream"
  cargo +nightly-2026-09-01 fetch --locked
)
python3 -B "$D/prepare.py" inventory --out "$P/inventory"
```

## 冻结程序与制盘

首次 `inventory` 核对宿主工具、自有模块、编译样本和固件。下面各项制备保存运行参数、耗时、退出状态与清单。若有重试，在后续命令中选用相应的成功清单。保留失败目录。Aunix 的导出与基盘构建见[同锁制备](aunix/README.md)，在进入 `freeze --aunix` 前完成。载荷盘由 `payload` 自动制备。

```bash
prep() { python3 -B "$D/prepare.py" "$@"; }
prep hello --out "$P/hello"
readelf -hld "$P/hello/native/hello-ac.elf"
sha256sum "$P/hello/native/hello-ac.elf"
prep payload --out "$P/stage"
S="$P/stage/manifest.json"
prep freeze --payload "$S" --aunix --out "$P/linux"
python3 -B "$D/run.py" --manifest "$P/linux/manifest.json" --out "$P/linux01" --suite aunix
prep sfs --payload "$S" --out "$P/sfs"
I="$P/sfs/manifest.json"
prep vanilla --images "$I" --out "$P/up"
prep freeze --payload "$S" --zcore "$P/up/manifest.json" --out "$P/original"
python3 -B "$D/run.py" --manifest "$P/original/manifest.json" --out "$P/up01" --suite upstream
```

上游对照依次试 TCG 和 KVM，即便前者失败也保留后者。命令只做引导与取证，退出码不能代替应用判据。临时故障定位可用 `--suite diagnose --only reference` 或 `--only cold1`。检查每轮的 `process.json`、`serial.log`、`qemu.log` 与 zCore 的 `kernel.log`。新清单在两种 zCore 配置上均显式传递 `-boot menu=on,splash-time=0`，用同一份固件跳过 UEFI 倒计时。应用 0006 后不传 semihosting 参数，保留 `serial.raw`。检查器按 PL011 分帧协议重建用户与内核日志，并核对两份日志及原件的摘要。

各阶段时限为 QMP 10 s、Aunix 180 s、TCG 60 s、KVM 30 s、终止回收 5 s。时限在运行前确定，保留每轮实际耗时，本期未引入窗口性能指标。

`sfs.rs` 使用锁定的 xtask 依赖执行同一序列化函数，避免下载替代固件或生成通用根目录。将 `aarch64.img` 嵌入内核后，用 mtools 写入独立 FAT 镜像，读回三件文件并按页核验内嵌字节。外盘只含不同标记。QEMU 不暴露宿主目录、主机网络、图形前端或默认监视器。关闭默认设备，单独提供 PL011、EFI 启动盘和 VirtIO MMIO 外盘。Aunix 使用四核 8 GiB 的原版 virt 配置，COSMIC 设备保留，验证只覆盖静态进程。

## 适配版和正式验收

执行脚本前在 Spark 检查 `uptime`、`free -h` 和全机 `ps -eo pid,ppid,etime,comm,args`，有其他编译、测试或虚拟机占用时等待。确认当前账号对 `/dev/kvm` 有读写权。每套件只用一个冻结清单。当前轮次、失败和制品摘要见[执行报告](../../../docs/reports/plan-153.md)。已有批次恢复时直接使用下节的原件。

在全新的制备目录完成上游对照后执行以下命令。`adapted` 从上游独立克隆，在实验副本按序应用[补丁](patches/README.md)。增量构建前把补丁重放到单独的 Git 索引，对比完整 diff。任何补丁或内嵌盘变更都须重建并使用新清单。

```bash
set -euo pipefail
prep adapted --images "$I" --out "$P/adapted01"
prep freeze --payload "$S" --aunix --zcore "$P/adapted01/manifest.json" --out "$P/joint01"
M="$P/joint01/manifest.json"
OUT="$P/native-fresh01"
python3 -B -m unittest discover -s tests -p test_zcore_arm64.py -v
python3 -B "$D/run.py" --manifest "$M" --out "$OUT" --suite native
python3 -B "$D/check.py" --manifest "$M" --run "$OUT"
```

`native` 依次运行 Aunix KVM、zCore TCG、zCore KVM 三次冷启，最后以同一 zCore KVM 配置换外盘、增加 stdout 字节、写 stderr、退出 7、执行 UDF。每轮独立进程、盘副本、QMP 和随机标识。重跑从新的 OUT 开始。不能把不同目录的通过次数拼在一起。监督器先核验来宾中的文件，分别捕获两个已取消目录链接的临时文件，等指定子进程结束后从偏移 0 读到 EOF，再次核对载荷。检查器交叉核对内核加载、退出或异常、回收与首进程退出，拒绝故障后伪零。错误程序必须在来宾内实际产生预期的错误，启动失败不算反例成功。

## 在 Spark 恢复本次执行

归档后原工作树已清理。PLAN-156 为 inventory 中原实施树的 tools.sha512 增加唯一的同摘要定位。下列新入口在仓库根运行。每个 batch 独立调用一次，保留原清单和检查判据。

```bash
for batch in native02 review153-01/native review153-02/native delivery153/native; do
  python3 -B experiments/zcore/arm64/abi/replay153.py --source "$HOME/autostack/plan-artifacts/plan-153/auto-os" --batch "$batch" || exit 1
done
```

在仓库根执行。离线复算保留原件，不启动 QEMU。先核对执行、复审及合入证据索引自身的摘要与[执行报告](../../../docs/reports/plan-153.md)及[复审记录](../../../docs/reviews/plan-153.md)一致。两种空格分隔格式须分组校验。第一份封存历史诊断和失败批次，第二份还覆盖 KVM 定位、正式十轮的原始记录和逐轮输出。冻结输入、基盘、盘副本、QMP 完整事务、退出与实际双流由默认检查器另行复核。

```bash
set -euo pipefail
export ARM64_GUEST_SCOPE="$HOME/autostack/plan-artifacts/plan-153/auto-os"
P="$ARM64_GUEST_SCOPE"
D="$PWD/experiments/zcore/arm64"
M="$P/batch02/manifest.json"
(
  cd "$P"
  sha256sum evidence0{1,2}/SHA256SUMS review153-0{1,2}/SHA256SUMS delivery153/SHA256SUMS
  sha256sum --quiet -c evidence0{1,2}/SHA256SUMS
  sha256sum --quiet -c review153-0{1,2}/SHA256SUMS delivery153/SHA256SUMS
)
python3 -B -m unittest discover -s tests -p test_zcore_arm64.py -v
for batch in native02 review153-01/native review153-02/native delivery153/native; do
  python3 -B "$D/check.py" --manifest "$M" --run "$P/$batch"
done
```

整机空闲且当前会话可读写 KVM 时，可用同一清单重新采集。OUT 必须是尚不存在的目录。Aunix 关机可能等待 OS-103 的本地 VT 服务约 90 秒。保留 180 秒上限，不能提前关机或计入未完成轮次。

```bash
test -r /dev/kvm && test -w /dev/kvm || exit 1
OUT="$P/native-review01"
test ! -e "$OUT"
python3 -B "$D/run.py" --manifest "$M" --out "$OUT" --suite native
python3 -B "$D/check.py" --manifest "$M" --run "$OUT"
```

以下命令复算历史诊断。两种 TCG 专项均要求 enabled=false。仅定位单个程序时，TCG 套件可加 `--only exit7` 等用例名，单例不通过完整套件复算。原始 serial.log 保留系统终端控制符。process.json 中的 qmp 数组记录 QMP 事务。

```bash
python3 -B "$D/check.py" --manifest "$P/linux/manifest.json" --suite aunix --run "$P/linux02"
python3 -B "$D/check.py" --manifest "$P/linux/manifest.json" --suite aunix-tcg --run "$P/linux-tcg01"
python3 -B "$D/check.py" --manifest "$P/m05/manifest.json" --suite tcg --run "$P/tcg02"
```

复现 KVM 首错时每次选用全新目录。下例用新清单复现原版内核的 HLT 异常。将 M 改为 `$P/original/manifest.json` 可观察更早的固件等待，改为 `$P/m06/manifest.json` 可观察已切换到 PL011 后的 WFI 阻塞。失败原件见报告。

```bash
python3 -B "$D/prepare.py" freeze --payload "$P/stage/manifest.json" \
  --zcore "$P/up/manifest.json" --out "$P/up-menu01"
M="$P/up-menu01/manifest.json"
python3 -B "$D/run.py" --manifest "$M" --out "$P/up-menu-kvm01" --suite diagnose --only cold1
```

## 进程与终止证据

在此单父子程序中，检查器逐项匹配完整的 fork PID、wait4 目标及返回值、原始 exit/exit_group 与 OS153_LOAD、EXIT、FATAL、WAIT 事件。父进程可以在子进程 execve 之前阻塞等待。exit7 必须经末线程 exit(7) 转入 exit_group(7)，UDF 必须留下致命原因且不能出现子进程正常退出。Aunix 在 OS153_END 后须出现 System Power Off 和 reboot: Power down。各阶段须有有限、非负且与总耗时相容的计时，清理上限为 5 秒。使用[复审记录](../../../docs/reviews/plan-153.md)中的隔离副本步骤可复核冲突、缺行与截断反例。

## K-05 C 的独立证据

[GNU ABI 复跑指南](abi/README.md)使用 PLAN-156 的独立私有根、清单及监督器。这里的 PLAN-153 静态四批证据继续走原判据，完整动态与 IPC 批次另行验收。
