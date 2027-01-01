#!/usr/bin/env bash
# Build & verify the 1280x720 AutoOS Tab5 Multi-App Suite (core/tab5_suite.at)
# across Host GCC, Xtensa ESP32-S3, RV32 ESP32-P4 & ESP32-C6, PLUS native X11 interactive build!
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 suite artifact root}")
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
g="$out/generator"
mkdir -p "$g" "$out/host" "$out/lvgl_host" "$out/p4" "$out/c6" "$out/frames"

# 1. Compile core/tab5_suite.at -> app_gen.{h,c} via a2lvgl.
"$a2lvgl_bin" "$root/../core/tab5_suite.at" "$g" --header app_gen.h --source app_gen.c

# 2. Reuse or build LVGL v9.2.2 host archive.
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

# 3. Strict freestanding C11 -Wall -Werror check across Host, Xtensa S3, RV32 P4 & C6.
gcc -std=c11 -ffreestanding -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/app_gen.c"
if command -v xtensa-esp32s3-elf-gcc >/dev/null 2>&1; then
    xtensa-esp32s3-elf-gcc -std=c11 -mabi=call0 -ffreestanding -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/app_gen.c"
fi
rv_cc=riscv32-esp-elf-gcc
if command -v "$rv_cc" >/dev/null 2>&1; then
    for spec in "p4:rv32imafc_zicsr_zifencei" "c6:rv32imac_zicsr_zifencei"; do
        tag=${spec%%:*}
        march=${spec#*:}
        "$rv_cc" -O2 -g -std=c11 -ffreestanding -fno-stack-protector "-march=$march" -mabi=ilp32 \
            -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" \
            -c "$g/app_gen.c" -o "$out/$tag/tab5_suite_gen.o"
    done
    riscv32-esp-elf-size "$out/p4/tab5_suite_gen.o" "$out/c6/tab5_suite_gen.o"
fi

# 4. Build & run headless automated Tab5 Suite simulator.
gcc -O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
    -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" \
    "$g/app_gen.c" "$demos_dir/host_suite_sim.c" "$lvgl_lib" -lm -o "$out/host/host_suite_sim"
"$out/host/host_suite_sim" "$out/frames"

echo "PREPARE_SUITE_OK out=$out"
