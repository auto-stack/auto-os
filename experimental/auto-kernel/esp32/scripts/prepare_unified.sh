#!/usr/bin/env bash
# Route 3: Build & verify Unified AutoOS RTOS (core/kernel.at via a2c) +
# AutoUI Tab5 6-App Suite (core/tab5_suite.at via a2lvgl) + LVGL v9.2.2
# across Host GCC, Xtensa ESP32-S3, RV32 ESP32-P4, and RV32 ESP32-C6.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 unified artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

if [[ -f /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh ]]; then
    # shellcheck disable=SC1091
    source /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh
fi
export AUTO_LANG_ROOT=${AUTO_LANG_ROOT:-/home/zpm/autostack/auto-lang}

lvgl=${LVGL_ROOT:-/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2}
test -f "$lvgl/lvgl.h"
ui_repo=${AUTO_UI_ROOT:-/home/zpm/autostack/.wt/os-126/auto-ui}
a2lvgl_bin="$ui_repo/target/debug/a2lvgl"
if [[ ! -x "$a2lvgl_bin" ]]; then
    cargo build --offline --manifest-path "$ui_repo/Cargo.toml" -p auto-ui-compiler --bin a2lvgl
fi

gal="$root/ui/gallery"
uni="$root/unified"
kgen="$out/kernel_gen"
ugen="$out/ui_gen"
mkdir -p "$kgen" "$ugen" "$out/host" "$out/lvgl_host" "$out/p4" "$out/c6" "$out/s3" "$out/frames"

# 1. Emit AutoOS RTOS kernel (core/kernel.at + choose.at -> generated.c) via a2c.
python3 -B "$root/port/generator/prepare.py" "$kgen"

# 2. Emit AutoUI Tab5 6-App Suite (core/tab5_suite.at -> app_gen.{h,c}) via a2lvgl.
"$a2lvgl_bin" "$root/../core/tab5_suite.at" "$ugen" --header app_gen.h --source app_gen.c

# 3. Reuse or build LVGL v9.2.2 host archive.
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

common_inc=(
    -I"$root/port"
    -I"$root/port/generator"
    -I"$kgen"
    -I"$ugen"
    -I"$uni"
    -I"$gal"
    -I"$lvgl"
    -DLV_CONF_INCLUDE_SIMPLE
)
freestanding_srcs=(
    "$kgen/generated.c"
    "$root/port/observe.c"
    "$ugen/app_gen.c"
    "$uni/rtos_ui_bridge.c"
)

# 4. Strict freestanding C11 -Wall -Werror audit across Host, Xtensa S3, RV32 P4 & C6.
# Note: a2c-emitted generated.c binds ignored `let _ = port_store(...)` locals.
src_warn_flags() {
    case "$(basename "$1")" in
        generated.c) echo "-Wall -Werror -Wno-unused-but-set-variable" ;;
        *)           echo "-Wall -Werror" ;;
    esac
}

for src in "${freestanding_srcs[@]}"; do
    # shellcheck disable=SC2046
    gcc -std=c11 -ffreestanding $(src_warn_flags "$src") "${common_inc[@]}" -fsyntax-only "$src"
done

if command -v xtensa-esp32s3-elf-gcc >/dev/null 2>&1; then
    for src in "${freestanding_srcs[@]}"; do
        base=$(basename "$src" .c)
        # shellcheck disable=SC2046
        xtensa-esp32s3-elf-gcc -O2 -g -std=c11 -mabi=call0 -ffreestanding -fno-stack-protector \
            $(src_warn_flags "$src") "${common_inc[@]}" -c "$src" -o "$out/s3/${base}.o"
    done
    xtensa-esp32s3-elf-size "$out/s3/"*.o
fi

if command -v riscv32-esp-elf-gcc >/dev/null 2>&1; then
    for spec in "p4:rv32imafc_zicsr_zifencei" "c6:rv32imac_zicsr_zifencei"; do
        tag=${spec%%:*}
        march=${spec#*:}
        for src in "${freestanding_srcs[@]}"; do
            base=$(basename "$src" .c)
            # shellcheck disable=SC2046
            riscv32-esp-elf-gcc -O2 -g -std=c11 -ffreestanding -fno-stack-protector \
                "-march=$march" -mabi=ilp32 $(src_warn_flags "$src") "${common_inc[@]}" \
                -c "$src" -o "$out/$tag/${base}.o"
        done
        echo "=== $tag unified freestanding object sizes ==="
        riscv32-esp-elf-size "$out/$tag/"*.o
    done
fi

# 5. Build & run unified host multi-task RTOS + LVGL simulator.
gcc -O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
    "${common_inc[@]}" \
    "${freestanding_srcs[@]}" \
    "$uni/host_rtos_lvgl_sim.c" \
    "$lvgl_lib" -lm -o "$out/host/host_rtos_lvgl_sim"

"$out/host/host_rtos_lvgl_sim" "$out/frames"

echo "PREPARE_UNIFIED_OK out=$out"
