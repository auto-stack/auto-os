# x86_64 QEMU 上的独立 zCore

[PLAN-142](../../docs/plans/archive/142-zcore-x86-64-native-counter.md) · [实测和限制](../../docs/reports/plan-142.md) · [待解决问题](../../docs/plans/DEBTS.md#zcore-qemu-142)

在 OVMF → rboot → zCore Linux 裸机模式下使用 PLAN-125 的 D06 r05 原件。原生 AC 程序与 Counter 的独立窗、RQ 窗均有实测通过记录。补丁仅供实验。QEMU 使用只读 FAT、副本中的 SFS 和来宾 framebuffer，无宿主图形服务或网络。一次启动只运行一个 ROOTPROC。

本实验在独立复审后由 PLAN-127 换号为 PLAN-142。命令、脚本注释、OS127 日志、历史工作路径和原始证据沿用执行时的编号。

Spark 端请先读 [zCore ARM64 接手说明](../../docs/guides/spark-zcore-arm64-handoff.md)，执行见 [PLAN-153 ARM64 入口](arm64/README.md)。以下命令仅适用于 x86_64，不能直接用于 ARM64 来宾。

## 单独准备

在 Linux x86_64 使用独立目录。需要 Git、GNU Make、GCC 11.4、Python 3.10、Rust nightly-2026-09-01（rust-src、llvm-tools-preview、x86_64-unknown-uefi）、QEMU 6.2 和 qemu-img。实测为 WSL Ubuntu 22.04，KVM，CPU host，单核 3 GiB。主机须能访问 /dev/kvm。这里以 OS 指向实施检出，K1 含 [PLAN-125 冻结输入](../starryos/README.md) 的 inputs 和 gnu-replay。无需启动宿主桌面。

```bash
set -euo pipefail
S="$OS/experiments/zcore"
export Z="$HOME/os127-rebuild/zcore" RUSTUP_TOOLCHAIN=nightly-2026-09-01
B=$(dirname "$Z")
mkdir -p "$B"
git clone https://github.com/rcore-os/zCore.git "$Z"
git -C "$Z" checkout --detach 8de51f4ee053bcaaf435897febf648bcb4d45479
git -C "$Z" submodule update --init rboot
test "$(git -C "$Z/rboot" rev-parse HEAD)" = bf91bac237c76ecb1fa766090f893dbaf15f73a3
(cd "$Z" && cargo build --locked -p xtask)
make -C "$Z/rboot" build MODE=debug
build_kernel() {
    make -C "$Z/zCore" kernel MODE=debug ARCH=x86_64 LINUX=1 TEST=1 SMP=1 "$@"
}
build_kernel
cp "$Z/target/x86_64/debug/zcore" "$B/vanilla.elf"
bash "$S/prepare_tools.sh" "$B/tools"
mkdir -p "$Z/rootfs"
bash "$S/stage.sh" "$K1/inputs" "$K1/gnu-replay" "$B/tools" "$Z/rootfs/x86_64"
(cd "$Z" && target/debug/xtask image --arch x86_64)
cp "$Z/zCore/x86_64.img" "$B/full.img"
python3 "$S/negative_image.py" "$B/full.img" \
    "$K1/inputs/payload/share/autoos/packages/counter/bin/autonix-counter" "$B/negative.img"
(cd "$B" && sha256sum vanilla.elf full.img negative.img \
    zcore/rboot/target/x86_64-unknown-uefi/debug/rboot.efi > prepared.sha256)
```

[装配检查](stage.md)会拒绝清单、文件、路径或权限不符的树。预编译件由独立脚本生成，probe 的调试路径固定为首轮路径。打包前务必先完成装配，xtask 会使用构建时的源码目录，不能用更换当前目录切换目标。请勿运行清空 rootfs 的重建命令。保留本地生成的摘要，后续启动只读取准备记录。不同构建路径、时间或目录顺序可能改变 ELF 或 SFS 摘要，需重新记录并对照锁定的内部文件。

## 引导和复测

```bash
export KVM=1 RAM=3G GRAPHIC=on LIMIT=90
pin() { awk -v file="$1" '$2==file {print $1}' "$B/prepared.sha256"; }
export EFI_SHA256=$(pin zcore/rboot/target/x86_64-unknown-uefi/debug/rboot.efi)
boot_guest() {
    local run=$1 image=$2 entry=$3
    IMAGE="$B/$image" IMAGE_SHA256=$(pin "$image") \
        bash "$S/boot.sh" "$B/$run" "/bin/$entry"
}
export KERNEL="$B/vanilla.elf" KERNEL_SHA256=$(pin vanilla.elf)
boot_guest vanilla full.img supervise
# 原版留证后再应用补丁，保证 kernel.patch 与实测内核一致。
for p in "$S"/patches/*.patch; do git -C "$Z" apply --index --whitespace=error "$p"; done
git -C "$Z" diff --cached --check
build_kernel GRAPHIC=on
cp "$Z/target/x86_64/debug/zcore" "$B/adapted.elf"
(cd "$B" && sha256sum adapted.elf >> prepared.sha256)
export KERNEL="$B/adapted.elf" KERNEL_SHA256=$(pin adapted.elf)
check_run() {
    local checker=$1 run=$2 image=$3
    shift 3
    python3 -B "$S/check_$checker.py" "$B/$run" --kernel-sha256 "$KERNEL_SHA256" \
        --image-sha256 "$(pin "$image")" --efi-sha256 "$EFI_SHA256" "$@"
}
for run in nat1 nat2; do
    boot_guest "$run" full.img supervise
    check_run native "$run" full.img
done
for c in exit7 group7 fault extra stderr; do
    boot_guest "reject-$c" full.img "check-$c"
    grep ' matched=0' "$B/reject-$c/serial.log"
done
for c in basic pair rights flock epoll eventfd socketpair subreaper devices; do
    boot_guest "probe-$c" full.img "probe?$c"
    grep '^OS127_PROBE ' "$B/probe-$c/serial.log"
done
for m in independent rq; do
    boot_guest "verify-$m" full.img "launch?$m?verify"
    check_run verify "verify-$m" full.img --mode "$m"
    boot_guest "bad-$m" negative.img "launch?$m?verify"
    check_run verify "bad-$m" negative.img --mode "$m" --negative
    # 该基础盘未启动合成器。安装态联验使用下一节的会话盘。
done
```

每次使用新目录，上一轮记录不可覆盖。boot.sh 的退出码只代表 QEMU 进程。用 [原生监督](native/README.md)、[分项探针](probes/README.md)、[安装入口](launch/README.md) 区分两条输出流、命令、父子进程、退出状态和真实接口效果。Python 检查器只读取单次证据，无隐式编译。原始 ESP 在场时重算四件摘要，文本归档显示 `esp=manifest-only`，仍须核对外部制备清单。完整的图形启动是独立集成诊断，耗时及失败见报告。不得把预检或启动日志作为窗口验收。

## 安装态会话

使用前面已编译的 `adapted.elf`、同一组 `S`、`Z`、`K1`、`B` 和辅助函数。再准备 Pillow、pkg-config、libwayland-dev、wayland-protocols 和 wayland-scanner。制备和启动分开。先从锁定的 358 个文件重建基础目录，加入七个辅助程序和一个经摘要校验的服务器库。不要改动已有的原生程序、客户端、宿主、包清单或启动器。

```bash
bash "$S/stage.sh" "$K1/inputs" "$K1/gnu-replay" "$B/tools" "$B/staged"
bash "$S/prepare_session.sh" "$B/staged" "$B/combined"
bash "$S/pack_aux.sh" "$B/combined" "$B/session.img"
python3 "$S/negative_image.py" "$B/session.img" \
  "$K1/inputs/payload/share/autoos/packages/counter/bin/autonix-counter" "$B/session-bad.img"
(cd "$B" && sha256sum session.img session-bad.img >> prepared.sha256)
```

实测从已制备的 366 件盘复制后更新两个辅助程序，也可使用以下增量入口。脚本只允许指定的辅助程序，拒绝覆盖，逐件回读并比较其余文件。新镜像另行登记摘要。只在预制阶段执行这一步。

```bash
bash "$S/refresh_aux.sh" "$B/session.img" "$B/next.img" \
  session="$B/combined/bin/session" compositor="$B/combined/bin/compositor"
```

V-02 与 V-03 同盘独立冷启。每次更换运行编号，原生和安装检查保持默认输入及 info。通信检查另用 PS/2。ipc-dyn 和 adopt-dyn 直接由 PLAN-125 的 ipc.c 和 supervise.c 链接冻结的 GNU 运行库。使用原探针验证通过 SCM_RIGHTS 接收的描述符。

```bash
boot_guest n1 session.img supervise
check_run native n1 session.img
boot_guest iv1 session.img 'launch?independent?verify'
check_run verify iv1 session.img --mode independent
boot_guest rb1 session-bad.img 'launch?rq?verify'
check_run verify rb1 session-bad.img --mode rq --negative
# 交换 independent 和 rq，换新编号分别复验正反例。
INPUT=ps2 boot_guest ip1 session.img ipc-dyn
INPUT=ps2 boot_guest fd1 session.img 'probe?rights'
check_run ipc ip1 session.img --rights-dir "$B/fd1" --rights-image-sha256 "$(pin session.img)"
check_run controls ip1 session.img --mode ipc
```

图形会话使用[单窗口合成器](display/README.md)，QEMU 的 QMP 套接字路径需适合 Linux 的 Unix 地址长度。合成器只接收来宾 Wayland 图像并输出到 fb0。脚本读取真实屏幕、发送相对鼠标事件，显式模式在首帧验证后按下 F8。来宾监督进程只对自己创建的显式宿主发 SIGTERM。分别以 independent、rq、explicit 三种模式和新的运行编号执行，第二轮仍从新的 ESP 启动。

```bash
id=w1
mode=independent
LOG=warn INPUT=ps2 boot_guest "$id" session.img "session?$mode" &
job=$!
driver=0
python3 -B "$S/drive_session.py" "$B/$id" "$mode" || driver=$?
wait "$job"
test "$driver" = 0
check_run session "$id" session.img --mode "$mode"
check_run controls "$id" session.img --mode "$mode"
```

离线检查同时核对引导、身份、连接、窗口归属、输入和回收。截图数字使用 K-01 已验的三个 RGB 摘要。反例在临时副本上逐项变更，保留原件。只看 QEMU 退出码、窗口首帧或 HostLost 字符串都会漏掉失败。来宾日志中的 `failed to read client connection` 在连接关闭时也会出现，必须核对先后顺序、帧、程序退出和 wait。

## T-07 冷启与计时

在制备时记录补丁全量差异，与本次内核的摘要一起保管。运行时不得重新生成预期值。WSL 可将测试脚本原样放到本地文件系统，避免 Python 导入多次跨盘等待。下列命令在准备工作完成后执行一次，保留同目录下的 K-01 像素判据。

```bash
git -C "$Z" diff --binary HEAD > "$B/kernel.patch"
(cd "$B" && sha256sum kernel.patch >> prepared.sha256)
export PATCH_SHA256=$(pin kernel.patch)
H="$B/harness"
mkdir -p "$H/zcore" "$H/starryos"
(
    cd "$S/.."
    cp zcore/{boot.sh,*.py} "$H/zcore/"
    cp starryos/check_results.py "$H/starryos/"
    sha256sum zcore/{boot.sh,*.py} starryos/check_results.py > "$H/pins"
    cd "$H" && sha256sum -c pins
)
```

[run_case.py](run_case.py) 每次只跑一例，使用已制备的 KERNEL、KERNEL_SHA256、EFI_SHA256 和 PATCH_SHA256。每例从新目录复制 ESP，实测包含启动前校验、QEMU、输入、关机、驱动退出、复读 ESP 和全部断言。IPC 例包含两次独立引导和联合检查。使用外层进程墙钟判定 10.000 秒上限，脚本同时输出纳秒分项。不要将整轮计作单例。每轮依次运行下列项目，两轮使用不同前缀，保留所有失败目录。

```bash
round=r1  # 第二轮改为 r2
for case_id in native verify-independent verify-rq bad-independent bad-rq ipc independent rq explicit; do
    image=session.img
    if [[ $case_id == bad-* ]]; then image=session-bad.img; fi
    id="$round-$case_id"
    time IMAGE="$B/$image" IMAGE_SHA256=$(pin "$image") \
        python3 -B "$H/zcore/run_case.py" "$case_id" "$B/$id" --discard-esp
done
for mode in independent rq explicit ipc; do
    time python3 -B "$H/zcore/check_controls.py" "$B/$round-$mode" --mode "$mode" \
        --kernel-sha256 "$KERNEL_SHA256" --image-sha256 "$(pin session.img)" --efi-sha256 "$EFI_SHA256"
done
```

`--discard-esp` 在检查器复读验证后删除本例生成的 ESP 副本，清理用时包含在单例预算内，保留制备原件、清单、日志和截图。连续冷启时可把输出目录放在可用空间充足的 Linux tmpfs，完成后将记录复制到持久目录。后续离线检查显示 `esp=manifest-only`。需要现场保留每份 ESP 时省略此选项。

自动宿主必须由启动器探测成功，来宾报告监听用时不超过 5000 毫秒。检查器另验客户端控制与应用连接、宿主的 Wayland 对端、末窗关闭和两个进程的 wait。移除探测连接、把用时改成 5001 毫秒或追加超时记录，均须拒绝。PS/2 按下和松开以合成器回报为准，数字变化仍以真实 QMP 截图为准。未改变冻结的启动器期限、客户端握手、关窗和重开行为。

## 单独定位图形接口

按 [Weston 9 说明](weston/README.md) 预制一个单独目录，使用 `bash "$S/pack_aux.sh" "$D" "$B/weston.img"` 打包。此工具单独编译锁定 xtask 的 SFS 写入函数，使用其 dev 构建产物，避免覆盖主盘。若默认运行库报告内核版本过旧，在该目录的新副本中仅替换以下三件后同样打包。保留两份原始输出。

```bash
cp -a "$D" "$B/weston-gnu"
cp "$K1/gnu-replay/lib64/ld-linux-x86-64.so.2" "$B/weston-gnu/lib64/"
cp "$K1/gnu-replay/opt/autoos-gnu/lib/"{libc.so.6,libm.so.6} "$B/weston-gnu/usr/lib/x86_64-linux-gnu/"
bash "$S/pack_aux.sh" "$B/weston-gnu" "$B/weston-gnu.img"
(cd "$B" && sha256sum weston.img weston-gnu.img >> prepared.sha256)
boot_guest compositor weston.img weston-init
boot_guest compositor-gnu weston-gnu.img weston-init
```

仅在合成器创建 display、建立套接字、接管真实输出和输入之后再做同一来宾内联验。两种模式均需重放 [K-01 操作和验收](../../docs/reports/plan-125.md)。
