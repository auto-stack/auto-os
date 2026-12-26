# x86_64 QEMU 上的独立 zCore

[PLAN-127](../../docs/plans/127-zcore-x86-64-native-counter.md) · [实测和限制](../../docs/reports/plan-127.md) · [待解决问题](../../docs/plans/DEBTS.md#zcore-qemu-127)

在 OVMF → rboot → zCore Linux 裸机模式下使用 PLAN-125 的 D06 r05 原件。原生 AC 程序通过，两种 Counter 模式的安装预检通过，窗口仍受阻。补丁仅供实验。QEMU 使用只读 FAT、副本中的 SFS 和来宾 framebuffer，无宿主图形服务或网络。一次启动只运行一个 ROOTPROC。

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
for p in "$S"/patches/*.patch; do git -C "$Z" apply --whitespace=error "$p"; done
git -C "$Z" diff --check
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
    boot_guest "live-$m" full.img "launch?$m?launch"
done
```

每次使用新目录，上一轮记录不可覆盖。boot.sh 的退出码只代表 QEMU 进程。用 [原生监督](native/README.md)、[分项探针](probes/README.md)、[安装入口](launch/README.md) 区分两条输出流、命令、父子进程、退出状态和真实接口效果。两个 Python 检查器只读取单次证据，无隐式编译。原始 ESP 在场时重算四件摘要，文本归档显示 `esp=manifest-only`，仍须核对外部制备清单。完整的图形启动是独立集成诊断，耗时及失败见报告。不得把预检或启动日志作为窗口验收。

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
