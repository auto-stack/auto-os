#!/usr/bin/env bash
# One-command offline verification for the unified AutoKernel family:
#   1. kernel/core/ C11 freestanding + host unit tests
#   2. kernel/rtos/ v2 microkernel + unified core adapter + S3/P4/C6 symbol closure + 5-task Tab5 sim + 10k stress
#   3. kernel/rtos/ 4-task bare-metal RV32 (-nostdlib P4/C6/C3) + live QEMU esp32c3 PIP proof
#   4. kernel/mmu/ Rust no_std autokernel-core-abi layout & behavior tests
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../.."
kroot=$PWD
out=$(realpath -m "${1:-/home/zpm/autostack/plan-artifacts/autokernel-reorg/verify}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
mkdir -p "$out"

t0=$(date +%s)
echo "=== [1/3] AutoKernel Core + RTOS v2 + Unified Adapter + Cross-Arch Closure + 10k Stress ==="
bash "$kroot/rtos/scripts/prepare_kernel_v2.sh" "$out/kernel-v2"

echo ""
echo "=== [2/3] AutoKernel RTOS Bare-Metal RV32 (-nostdlib P4/C6/C3) + Live QEMU esp32c3 PIP Proof ==="
bash "$kroot/rtos/scripts/prepare_rv32_v2.sh" "$out/rv32-v2"

echo ""
echo "=== [3/3] AutoKernel MMU Rust no_std Core-ABI Mirror Tests ==="
cargo test --offline --manifest-path "$kroot/mmu/Cargo.toml" --target-dir "$out/mmu-target"

dt=$(( $(date +%s) - t0 ))
echo ""
echo "AUTOKERNEL_VERIFY_ALL_PASS stages=3/3 total_sec=${dt}s out=$out"
