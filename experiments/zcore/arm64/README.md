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
