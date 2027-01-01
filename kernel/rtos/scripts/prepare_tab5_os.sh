#!/usr/bin/env bash
# Build & verify Modular Chinese AutoOS Tab5 OS Shell (core/tab5_os/tab5_os.at)
# with Noto Sans CJK SC font subset + Touch Virtual Keyboard + Smooth Animations
# + AutoOS RTOS Kernel (core/kernel.at) across Host, Xtensa S3, RV32 P4 & C6.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 tab5-os artifact root}")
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

# 1. Emit or reuse AutoOS RTOS kernel (core/kernel.at -> generated.c).
cached_kgen="/home/zpm/autostack/plan-artifacts/plan-126/out/unified-r01/kernel_gen"
if [[ ! -f "$kgen/generated.c" ]]; then
    if [[ -f "$cached_kgen/generated.c" ]]; then
        cp "$cached_kgen/generated.c" "$cached_kgen/a2x_c_runtime.h" "$cached_kgen/foreign_imports.h" "$kgen/"
    else
        python3 -B "$root/port/generator/prepare.py" "$kgen"
    fi
fi

# 2. Compile modular Chinese Tab5 OS Shell + Noto Sans CJK SC font subset.
"$a2lvgl_bin" "$root/../core/tab5_os/tab5_os.at" "$ugen" \
    --header app_gen.h --source app_gen.c \
    --font-prefix lv_font_cjk --keyboard --anim
/usr/bin/python3 "$root/scripts/gen_cjk_font.py" \
    --sources "$root/../core/tab5_os/tab5_os.at" "$root/tab5_fw/main/tab5_c6_wifi.c" "$root/unified/host_tab5_os_v2_sim.c" \
    --out-c "$ugen/lv_font_cjk_gen.c" \
    --prefix lv_font_cjk

# 3. Build LVGL v9.2.2 host archive (with LV_USE_KEYBOARD 1 enabled in ui/gallery/lv_conf.h).
lvgl_lib="$out/lvgl_host/liblvgl.a"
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
    "$ugen/lv_font_cjk_gen.c"
    "$uni/rtos_ui_bridge.c"
)

src_warn_flags() {
    case "$(basename "$1")" in
        generated.c) echo "-Wall -Werror -Wno-unused-but-set-variable" ;;
        *)           echo "-Wall -Werror" ;;
    esac
}

# 4. Strict freestanding C11 -Wall -Werror audit across Host, Xtensa S3, RV32 P4 & C6.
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
        echo "=== $tag Chinese Tab5 OS freestanding object sizes ==="
        riscv32-esp-elf-size "$out/$tag/"*.o
    done
fi

# 5. Build & run Chinese Tab5 OS headless simulator + convert PPM -> PNG.
gcc -O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
    "${common_inc[@]}" \
    "${freestanding_srcs[@]}" \
    "$uni/host_tab5_os_sim.c" \
    "$lvgl_lib" -lm -o "$out/host/host_tab5_os_sim"

"$out/host/host_tab5_os_sim" "$out/frames"

/usr/bin/python3 - "$out/frames" <<'PY'
import sys
from pathlib import Path
from PIL import Image

frames = Path(sys.argv[1])
for ppm in sorted(frames.glob("os_*.ppm")):
    with Image.open(ppm) as im:
        im.save(ppm.with_suffix(".png"))
print("PNG_EXPORT_OK count=", len(list(frames.glob("os_*.png"))))
PY

echo "PREPARE_TAB5_OS_OK out=$out"
