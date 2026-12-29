# Spark 上的 AArch64 原生 ELF

[PLAN-153 r1](../../../docs/plans/153-spark-zcore-arm64-native.md) · [K-05 A/B](../../../docs/roadmaps/autoos-kernel-ports.md#k-05)

在 `plan-153-dev` 实施树运行。先查全机编译、测试与虚拟机占用，空闲后串行制备。所有输出使用独立的 0700 目录。失败时保留原目录，用新名字重试。检查与运行入口不编译。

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

上游对照依次试 TCG 和 KVM，即便前者失败也保留后者。命令只做引导与取证，退出码不能代替应用判据。临时故障定位可用 `--suite diagnose --only reference` 或 `--only cold1`。检查每轮的 `process.json`、`serial.log`、`qemu.log` 与 zCore 的 `kernel.log`。各阶段时限为 QMP 10 s、Aunix 180 s、TCG 60 s、KVM 30 s、终止回收 5 s。时限在运行前确定，保留每轮实际耗时，本期未引入窗口性能指标。

`sfs.rs` 使用锁定的 xtask 依赖执行同一序列化函数，避免下载替代固件或生成通用根目录。将 `aarch64.img` 嵌入内核后，用 mtools 写入独立 FAT 镜像，读回三件文件并按页核验内嵌字节。外盘只含不同标记。QEMU 不暴露宿主目录、主机网络、图形前端或默认监视器。关闭默认设备，单独提供 PL011、EFI 启动盘和 VirtIO MMIO 外盘。Aunix 使用四核 8 GiB 的原版 virt 配置，COSMIC 设备保留，验证只覆盖静态进程。
