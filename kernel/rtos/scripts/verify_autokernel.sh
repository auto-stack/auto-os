#!/usr/bin/env bash
# One-command offline verification for the unified AutoKernel family:
#   1. kernel/core/ C11 freestanding + host unit tests + kernel/rtos/ v2 + S3/P4/C6 closure + 10k stress
#   2. kernel/rtos/ 4-task bare-metal RV32 (-nostdlib P4/C6/C3) + live QEMU esp32c3 PIP proof
#   3. kernel/mmu/ Rust no_std autokernel-core-abi layout & behavior tests
#   4. kernel/mmu/ ARM64 bare-metal Framekernel (-nostdlib) + live QEMU ARM64 TCG & Hardware KVM proof
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../.."
kroot=$PWD
out=$(realpath -m "${1:-/home/zpm/autostack/plan-artifacts/autokernel-reorg/verify}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
mkdir -p "$out"

t0=$(date +%s)
echo "=== [1/4] AutoKernel Core + RTOS v2 + Unified Adapter + Cross-Arch Closure + 10k Stress ==="
bash "$kroot/rtos/scripts/prepare_kernel_v2.sh" "$out/kernel-v2"

echo ""
echo "=== [2/4] AutoKernel RTOS Bare-Metal RV32 (-nostdlib P4/C6/C3) + Live QEMU esp32c3 PIP Proof ==="
bash "$kroot/rtos/scripts/prepare_rv32_v2.sh" "$out/rv32-v2"

echo ""
echo "=== [3/4] AutoKernel MMU Rust no_std Core-ABI Mirror Tests ==="
cargo test --offline --manifest-path "$kroot/mmu/Cargo.toml" --target-dir "$out/mmu-target"

echo ""
echo "=== [4/4] AutoKernel MMU ARM64 Framekernel (-nostdlib) + Live QEMU TCG & Hardware KVM Proof ==="
bash "$kroot/mmu/scripts/verify_mmu_arm64.sh" "$out/mmu-arm64"

dt=$(( $(date +%s) - t0 ))
echo ""
echo "AUTOKERNEL_VERIFY_ALL_PASS stages=4/4 total_sec=${dt}s out=$out"
