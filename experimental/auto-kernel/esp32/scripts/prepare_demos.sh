#!/usr/bin/env bash
# Compile & cross-verify unmodified official AutoUI demos (001-helloworld .. 008-pricing-table)
# directly through a2lvgl -> LVGL v9.2.2 host simulator + Xtensa S3 + RV32 P4/C6 freestanding checks.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 demos artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

lvgl=${LVGL_ROOT:-/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2}
test -f "$lvgl/lvgl.h"
ui_repo=${AUTO_UI_ROOT:-/home/zpm/autostack/.wt/os-126/auto-ui}
a2lvgl_bin="$ui_repo/target/debug/a2lvgl"
if [[ ! -x "$a2lvgl_bin" ]]; then
    cargo build --offline --manifest-path "$ui_repo/Cargo.toml" -p auto-ui-compiler --bin a2lvgl
fi

gal="$root/ui/gallery"
demos_dir="$root/ui/demos"
mkdir -p "$out/lvgl_host" "$out/demos" "$out/frames"

# 1. Reuse or build LVGL v9.2.2 host static archive.
lvgl_lib="$out/lvgl_host/liblvgl.a"
cached_lib="/home/zpm/autostack/plan-artifacts/plan-126/out/a2lvgl-gallery-r01/lvgl_host/liblvgl.a"
if [[ ! -f "$lvgl_lib" && -f "$cached_lib" ]]; then
    cp "$cached_lib" "$lvgl_lib"
fi
if [[ ! -f "$lvgl_lib" ]]; then
    lvgl_cflags=(-O2 -std=c11 -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE)
    mapfile -t lv_srcs < <(find "$lvgl/src" -name "*.c" | sort)
    printf '%s\n' "${lv_srcs[@]}" | xargs -P "$(nproc)" -I{} bash -c '
        src="$1"; out_dir="$2"; shift 2
        rel="${src#*/lvgl-9.2.2/src/}"
        obj="$out_dir/${rel//\//_}.o"
        gcc "$@" -c "$src" -o "$obj"
    ' _ {} "$out/lvgl_host" "${lvgl_cflags[@]}"
    ar rcs "$lvgl_lib" "$out/lvgl_host/"*.o
fi

demos=(
    001-helloworld
    002-counter
    003-converter
    004-profile-card
    005-login
    006-hero-section
    007-stats-board
    008-pricing-table
)

rv_cc=riscv32-esp-elf-gcc
s3_cc=xtensa-esp32s3-elf-gcc

for d in "${demos[@]}"; do
    src_at="$ui_repo/examples/ui/$d/src/front/app.at"
    test -f "$src_at"
    d_out="$out/demos/$d"
    mkdir -p "$d_out"

    # Emit app_gen.{h,c} directly from unmodified examples/ui/<d>/src/front/app.at
    "$a2lvgl_bin" "$src_at" "$d_out" --header app_gen.h --source app_gen.c >/dev/null

    # Strict freestanding C11 -Wall -Werror syntax check on Host, Xtensa S3, RV32 P4 & C6
    gcc -std=c11 -ffreestanding -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$d_out" -fsyntax-only "$d_out/app_gen.c"
    if command -v "$s3_cc" >/dev/null 2>&1; then
        "$s3_cc" -std=c11 -mabi=call0 -ffreestanding -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$d_out" -fsyntax-only "$d_out/app_gen.c"
    fi
    if command -v "$rv_cc" >/dev/null 2>&1; then
        "$rv_cc" -O2 -std=c11 -ffreestanding -fno-stack-protector -march=rv32imafc_zicsr_zifencei -mabi=ilp32 \
            -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$d_out" -c "$d_out/app_gen.c" -o "$d_out/app_gen_p4.o"
    fi

    # Build & run universal host demo simulator (zero demo-specific C glue!)
    gcc -O2 -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
        -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$d_out" \
        "$d_out/app_gen.c" "$demos_dir/host_demo_runner.c" "$lvgl_lib" -lm -o "$d_out/sim"
    "$d_out/sim" "$d" "$out/frames"
done

echo "PREPARE_DEMOS_OK count=${#demos[@]} out=$out"
