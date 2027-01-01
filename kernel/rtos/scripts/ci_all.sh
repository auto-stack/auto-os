#!/usr/bin/env bash
# One-command full-stack offline CI gate for PLAN-126 (AutoOS + AutoUI a2lvgl + M5Stack Tab5).
#
# Usage:
#   bash experimental/auto-kernel/esp32/scripts/ci_all.sh [OUT_DIR]
#
# Stages:
#   1. auto-ui a2lvgl compiler unit tests (10/10)
#   2. AutoOS v1 + LVGL unified 2-task regression (Host/S3/P4/C6)
#   3. AutoOS v2 16-task Microkernel + PIP + 4-task Chinese Tab5 OS + 10,000-event zero-leak stress + S3/P4/C6 audit
#   4. AutoOS v2 4-task bare-metal RV32 (-nostdlib, P4/C6/C3) + live QEMU esp32c3 preemption & PIP proof
#   5. M5Stack Tab5 ESP32-P4 offline ESP-IDF v5.5.2 firmware + merged 16 MiB flash.bin
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:-/home/zpm/autostack/plan-artifacts/plan-126/out/ci-latest}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

if [[ -f /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh ]]; then
    # shellcheck disable=SC1091
    source /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh
fi
export AUTO_LANG_ROOT=${AUTO_LANG_ROOT:-/home/zpm/autostack/auto-lang}
export AUTO_UI_ROOT=${AUTO_UI_ROOT:-/home/zpm/autostack/.wt/os-126/auto-ui}
export IDF_COMPONENT_MANAGER=0

mkdir -p "$out"
t_all=$(date +%s)

run_stage() {
    local idx=$1 name=$2
    shift 2
    local t0=$(date +%s)
    echo ""
    echo "================================================================"
    echo "[CI $idx/5] $name"
    echo "================================================================"
    "$@"
    local dt=$(( $(date +%s) - t0 ))
    echo "[CI $idx/5] PASS (${dt}s)"
}

# Stage 1: a2lvgl compiler tests
run_stage 1 "auto-ui a2lvgl compiler test suite" \
    cargo test --offline --manifest-path "$AUTO_UI_ROOT/Cargo.toml" -p auto-ui-compiler --test a2lvgl

# Stage 2: AutoOS v1 unified regression (reuse existing artifact dir or build fresh)
run_stage 2 "AutoOS v1 + LVGL unified 2-task regression" \
    bash -c '
        if [[ ! -f "'"$out"'/unified/host/host_unified_sim" ]]; then
            bash "'"$root"'/scripts/prepare_unified.sh" "'"$out"'/unified"
        fi
        /usr/bin/python3 -B "'"$root"'/scripts/verify_unified.py" "'"$out"'/unified"
    '

# Stage 3: AutoOS v2 Microkernel + 5-task Chinese Tab5 OS (incl. C6 Wi-Fi) + 10k-event stress + S3/P4/C6 audit
run_stage 3 "AutoOS v2 Microkernel + 5-task Tab5 OS (C6 Wi-Fi) + 10k-event zero-leak stress" \
    bash "$root/scripts/prepare_kernel_v2.sh" "$out/kernel-v2"

# Stage 4: AutoOS v2 4-task bare-metal RV32 (-nostdlib P4/C6/C3) + QEMU esp32c3 live proof
run_stage 4 "AutoOS v2 4-task bare-metal RV32 (-nostdlib) + QEMU esp32c3 PIP proof" \
    bash "$root/scripts/prepare_rv32_v2.sh" "$out/rv32-v2"

# Stage 5: Tab5 ESP32-P4 ESP-IDF v5.5.2 offline firmware + 16 MiB flash.bin
# Reuse /home/zpm/autostack/plan-artifacts/plan-126/out/tab5-fw-v2 if building into default ci-latest
# to keep incremental ESP-IDF builds fast (~8s instead of ~45s cold).
fw_out="$out/tab5-fw"
if [[ "$out" == "/home/zpm/autostack/plan-artifacts/plan-126/out/ci-latest" && -d /home/zpm/autostack/plan-artifacts/plan-126/out/tab5-fw-v2/build ]]; then
    fw_out="/home/zpm/autostack/plan-artifacts/plan-126/out/tab5-fw-v2"
fi
run_stage 5 "M5Stack Tab5 ESP32-P4 offline ESP-IDF firmware + 16 MiB flash.bin" \
    bash "$root/scripts/prepare_tab5_fw.sh" "$fw_out"

total_dt=$(( $(date +%s) - t_all ))
echo ""
echo "================================================================"
echo "CI_ALL_PASS stages=5/5 total_sec=${total_dt}s out=$out fw=$fw_out"
echo "================================================================"
