#!/usr/bin/env bash
# Route 4: Offline ESP-IDF v5.5.2 esp32p4 build for M5Stack Tab5 Ready-to-Flash Firmware.
# Generates core/kernel.at (a2c) + core/tab5_suite.at (a2lvgl), compiles tab5_fw with
# LVGL v9.2.2 + real Tab5 BSP (MIPI-DSI + PPA + PI4IOE + GT911/ST7123 + LEDC + NVS),
# and produces a merged 16 MiB flash.bin ready for single-cable USB-C flashing.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 tab5 firmware output directory}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

if [[ -f /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh ]]; then
    # shellcheck disable=SC1091
    source /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh
fi
export AUTO_LANG_ROOT=${AUTO_LANG_ROOT:-/home/zpm/autostack/auto-lang}
export IDF_COMPONENT_MANAGER=0

lvgl=${LVGL_ROOT:-/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2}
test -f "$lvgl/lvgl.h"
ui_repo=${AUTO_UI_ROOT:-/home/zpm/autostack/.wt/os-126/auto-ui}
a2lvgl_bin="$ui_repo/target/debug/a2lvgl"
if [[ ! -x "$a2lvgl_bin" ]]; then
    cargo build --offline --manifest-path "$ui_repo/Cargo.toml" -p auto-ui-compiler --bin a2lvgl
fi

gen_dir="$out/gen"
kgen="$gen_dir/kernel_gen"
ugen="$gen_dir/ui_gen"
mkdir -p "$kgen" "$ugen"

# 1. Emit AutoOS v2 Microkernel (core/kernel_v2.at -> generated.c) via a2c.
cached_kgen="/home/zpm/autostack/plan-artifacts/plan-126/out/kernel-v2-r01/gen"
if [[ ! -f "$kgen/generated.c" ]]; then
    if [[ -f "$cached_kgen/generated.c" ]]; then
        cp "$cached_kgen/generated.c" "$cached_kgen/a2x_c_runtime.h" "$cached_kgen/foreign_imports.h" "$kgen/"
    else
        python3 -B "$root/port/generator/prepare_v2.py" "$kgen"
    fi
fi

# 2. Emit Modular Chinese AutoOS Tab5 OS Shell (core/tab5_os/tab5_os.at -> app_gen.{h,c})
#    with Noto Sans CJK SC font subset + auto-popup virtual keyboard + smooth view animations.
"$a2lvgl_bin" "$root/../core/tab5_os/tab5_os.at" "$ugen" \
    --header app_gen.h --source app_gen.c \
    --font-prefix lv_font_cjk --keyboard --anim
/usr/bin/python3 "$root/scripts/gen_cjk_font.py" \
    --sources "$root/../core/tab5_os/tab5_os.at" "$root/tab5_fw/main/tab5_c6_wifi.c" "$root/unified/host_tab5_os_v2_sim.c" \
    --out-c "$ugen/lv_font_cjk_gen.c" \
    --prefix lv_font_cjk

# 3. Offline ESP-IDF v5.5.2 esp32p4 build.
fw_dir="$root/tab5_fw"
idf=(
    idf.py
    -C "$fw_dir"
    -B "$out/build"
    -D "SDKCONFIG=$out/sdkconfig"
    -D "SDKCONFIG_DEFAULTS=$fw_dir/sdkconfig.defaults"
    -D "AUTO_GEN_DIR=$gen_dir"
    -D "LVGL_ROOT=$lvgl"
)

if [[ ! -d "$out/build" ]]; then
    "${idf[@]}" set-target esp32p4
fi
"${idf[@]}" build

# 4. Produce a single merged 16 MiB flash.bin for one-command flashing tomorrow.
(
    cd "$out/build"
    esptool.py --chip esp32p4 merge_bin --fill-flash-size 16MB -o "$out/flash.bin" @flash_args
)

echo "=== AutoOS M5Stack Tab5 Firmware Size Summary ==="
riscv32-esp-elf-size "$out/build/autoos_tab5.elf"
ls -lh "$out/build/autoos_tab5.bin" "$out/flash.bin"
echo "TAB5_FW_OK elf=$out/build/autoos_tab5.elf flash_bin=$out/flash.bin"
echo "Flash command (USB-C): esptool.py --chip esp32p4 -p /dev/ttyACM0 -b 460800 write_flash 0x0 $out/flash.bin"
