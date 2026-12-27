#!/usr/bin/env bash
# Build M-03/M-04 Tab5 Auto app + LVGL v9.2.2 host simulator and ESP32-P4/C6 freestanding check.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 UI artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

lvgl=${LVGL_ROOT:-/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2}
test -f "$lvgl/lvgl.h"
u="$root/ui"
g="$out/generator"
mkdir -p "$out/host" "$out/lvgl_host" "$out/p4" "$out/c6"

# 1. Emit unmodified C from core/app_shell.at (a2c) and core/tab5_ui.at (a2lvgl).
time python3 -B "$u/generator/prepare_app.py" "$g"

# 2. Build LVGL v9.2.2 core library for Linux host (zero FreeRTOS, LV_OS_NONE).
lvgl_cflags=(-O2 -std=c11 -I"$u" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE)
if [[ ! -f "$out/lvgl_host/liblvgl.a" ]]; then
    mapfile -t lv_srcs < <(find "$lvgl/src" -name "*.c" | sort)
    printf '%s\n' "${lv_srcs[@]}" | xargs -P "$(nproc)" -I{} bash -c '
        src="$1"; out_dir="$2"; shift 2
        rel="${src#*/lvgl-9.2.2/src/}"
        obj="$out_dir/${rel//\//_}.o"
        gcc "$@" -c "$src" -o "$obj"
    ' _ {} "$out/lvgl_host" "${lvgl_cflags[@]}"
    ar rcs "$out/lvgl_host/liblvgl.a" "$out/lvgl_host/"*.o
fi

# 3. Build host simulator + dropped-event negative control.
app_cflags=(-O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types
            -I"$u" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE
            -I"$root/port/generator" -I"$g")
printf '#include "a2x_c_runtime.h"\n#include "foreign_imports.h"\n' | gcc -I"$g" -std=c11 -ffreestanding -Wall -Werror -x c -fsyntax-only -
gcc -std=c11 -ffreestanding -Werror -fsyntax-only "$g/generated.c"
# Strict freestanding C11 -Wall -Werror check on a2lvgl-generated UI (M-05).
gcc -std=c11 -ffreestanding -Wall -Werror -I"$u" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/tab5_ui_gen.c"
if command -v xtensa-esp32s3-elf-gcc >/dev/null 2>&1; then
    xtensa-esp32s3-elf-gcc -std=c11 -mabi=call0 -ffreestanding -Wall -Werror -I"$u" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/tab5_ui_gen.c"
fi
gcc "${app_cflags[@]}" "$g/generated.c" "$g/tab5_ui_gen.c" "$u/app_port.c" "$u/tab5_ui.c" "$u/host_lvgl_sim.c" \
    "$out/lvgl_host/liblvgl.a" -lm -o "$out/host/host_lvgl_sim"
gcc "${app_cflags[@]}" -DOS126_UI_DROP_EVENTS "$g/generated.c" "$g/tab5_ui_gen.c" "$u/app_port.c" "$u/tab5_ui.c" "$u/host_lvgl_sim.c" \
    "$out/lvgl_host/liblvgl.a" -lm -o "$out/host/host_lvgl_drop"

# 4. Cross-compile the exact same Auto generated.c + a2lvgl tab5_ui_gen.c + app_port.c + tab5_ui.c for Tab5 ESP32-P4 & C6 (freestanding ilp32).
rv_cc=riscv32-esp-elf-gcc
if command -v "$rv_cc" >/dev/null 2>&1; then
    for spec in "p4:rv32imafc_zicsr_zifencei" "c6:rv32imac_zicsr_zifencei"; do
        tag=${spec%%:*}
        march=${spec#*:}
        rv_flags=(-O2 -g -std=c11 -ffreestanding -fno-stack-protector "-march=$march" -mabi=ilp32
                  -I"$u" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE
                  -I"$root/port/generator" -I"$g"
                  -Werror=implicit-function-declaration -Werror=incompatible-pointer-types)
        printf '#include "a2x_c_runtime.h"\n#include "foreign_imports.h"\n' | "$rv_cc" -I"$g" -std=c11 -ffreestanding "-march=$march" -mabi=ilp32 -Wall -Werror -x c -fsyntax-only -
        "$rv_cc" -std=c11 -ffreestanding "-march=$march" -mabi=ilp32 -Werror -fsyntax-only "$g/generated.c"
        "$rv_cc" -std=c11 -ffreestanding "-march=$march" -mabi=ilp32 -Wall -Werror -I"$u" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/tab5_ui_gen.c"
        "$rv_cc" "${rv_flags[@]}" -c "$g/generated.c"    -o "$out/$tag/generated.o"
        "$rv_cc" "${rv_flags[@]}" -c "$g/tab5_ui_gen.c"  -o "$out/$tag/tab5_ui_gen.o"
        "$rv_cc" "${rv_flags[@]}" -c "$u/app_port.c"     -o "$out/$tag/app_port.o"
        "$rv_cc" "${rv_flags[@]}" -c "$u/tab5_ui.c"      -o "$out/$tag/tab5_ui.o"
    done
fi
echo "PREPARE_UI_OK out=$out"
