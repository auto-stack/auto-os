#!/usr/bin/env bash
# Build & verify the 1280x720 AutoOS Widgets Gallery (M-05 Wave 2: all 20 Category 2 LVGL widgets).
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 gallery artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

lvgl=${LVGL_ROOT:-/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2}
test -f "$lvgl/lvgl.h"
ui_repo=${AUTO_UI_ROOT:-/home/zpm/autostack/.wt/os-126/auto-ui}
test -f "$ui_repo/crates/auto-ui-compiler/src/bin/a2lvgl.rs"

gal="$root/ui/gallery"
g="$out/generator"
mkdir -p "$g" "$out/host" "$out/lvgl_host" "$out/p4" "$out/c6"

# 1. Emit unmodified widgets_gallery_gen.{h,c} from core/widgets_gallery.at via a2lvgl.
cargo run --offline --manifest-path "$ui_repo/Cargo.toml" -p auto-ui-compiler --bin a2lvgl -- \
    "$root/../core/widgets_gallery.at" "$g" \
    --header widgets_gallery_gen.h --source widgets_gallery_gen.c

# 2. Build full-widget LVGL v9.2.2 host archive (LV_OS_NONE, zero FreeRTOS).
lvgl_cflags=(-O2 -std=c11 -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE)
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

# 3. Strict freestanding C11 -Wall -Werror check on generated widgets_gallery_gen.c across Host, Xtensa S3, RV32 P4/C6.
gcc -std=c11 -ffreestanding -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/widgets_gallery_gen.c"
if command -v xtensa-esp32s3-elf-gcc >/dev/null 2>&1; then
    xtensa-esp32s3-elf-gcc -std=c11 -mabi=call0 -ffreestanding -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" -fsyntax-only "$g/widgets_gallery_gen.c"
fi

# 4. Build host gallery simulator.
gcc -O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
    -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" \
    "$g/widgets_gallery_gen.c" "$gal/host_gallery_sim.c" "$out/lvgl_host/liblvgl.a" -lm -o "$out/host/host_gallery_sim"

# 5. Cross-compile unmodified widgets_gallery_gen.c for ESP32-P4 & ESP32-C6 (freestanding soft-float ilp32).
rv_cc=riscv32-esp-elf-gcc
if command -v "$rv_cc" >/dev/null 2>&1; then
    for spec in "p4:rv32imafc_zicsr_zifencei" "c6:rv32imac_zicsr_zifencei"; do
        tag=${spec%%:*}
        march=${spec#*:}
        "$rv_cc" -O2 -g -std=c11 -ffreestanding -fno-stack-protector "-march=$march" -mabi=ilp32 \
            -Wall -Werror -I"$gal" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$g" \
            -c "$g/widgets_gallery_gen.c" -o "$out/$tag/widgets_gallery_gen.o"
    done
fi
echo "PREPARE_GALLERY_OK out=$out"
