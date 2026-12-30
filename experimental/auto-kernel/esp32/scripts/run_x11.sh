#!/usr/bin/env bash
# Build (and optionally launch) a native interactive X11 LVGL v9.2.2 desktop window
# for ANY AutoUI `.at` app (e.g. `tab5-suite`, `002-counter`, `005-login`, `007-stats-board`,
# or a custom `/path/to/app.at`).
#
# Usage:
#   ./scripts/run_x11.sh <demo-or-path> [--build-only]
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD

target=${1:?usage: run_x11.sh <tab5-suite|001-helloworld..008-pricing-table|path/to/app.at> [--build-only]}
build_only=${2:-}

lvgl=${LVGL_ROOT:-/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2}
ui_repo=${AUTO_UI_ROOT:-/home/zpm/autostack/.wt/os-126/auto-ui}
a2lvgl_bin="$ui_repo/target/debug/a2lvgl"
if [[ ! -x "$a2lvgl_bin" ]]; then
    cargo build --offline --manifest-path "$ui_repo/Cargo.toml" -p auto-ui-compiler --bin a2lvgl
fi

if [[ "$target" == "tab5-os" ]]; then
    src_at="$root/../core/tab5_os/tab5_os.at"
    label="AutoOS Tab5 Chinese OS Shell (CJK + Keyboard + Anim)"
elif [[ "$target" == "tab5-suite" ]]; then
    src_at="$root/../core/tab5_suite.at"
    label="AutoOS Tab5 Multi-App Suite"
elif [[ -f "$ui_repo/examples/ui/$target/src/front/app.at" ]]; then
    src_at="$ui_repo/examples/ui/$target/src/front/app.at"
    label="AutoUI LVGL: $target"
elif [[ -f "$target" ]]; then
    src_at=$(realpath "$target")
    label="AutoUI LVGL: $(basename "$target")"
else
    echo "unknown target: $target" >&2
    exit 2
fi

slug=$(echo "$target" | tr '/.' '__')
out="/home/zpm/autostack/plan-artifacts/plan-126/out/x11-preview/$slug"
x11_lvgl="/home/zpm/autostack/plan-artifacts/plan-126/out/x11-preview/lvgl_x11"
mkdir -p "$out" "$x11_lvgl"

gal="$root/ui/gallery"
demos_dir="$root/ui/demos"

# Build LVGL v9.2.2 with LV_USE_X11=1 + LV_USE_KEYBOARD=1 + LV_COLOR_DEPTH=32.
lvgl_x11_lib="$x11_lvgl/liblvgl_x11.a"
if [[ ! -f "$lvgl_x11_lib" ]] || ! grep -q "LV_USE_KEYBOARD 1" "$x11_lvgl/lv_conf.h" 2>/dev/null; then
    cat > "$x11_lvgl/lv_conf.h" <<'EOF'
#include "lv_conf_base.h"
#undef LV_COLOR_DEPTH
#define LV_COLOR_DEPTH 32
#undef LV_DRAW_SW_SUPPORT_RGB888
#define LV_DRAW_SW_SUPPORT_RGB888 1
#undef LV_DRAW_SW_SUPPORT_XRGB8888
#define LV_DRAW_SW_SUPPORT_XRGB8888 1
#undef LV_DRAW_SW_SUPPORT_ARGB8888
#define LV_DRAW_SW_SUPPORT_ARGB8888 1
#undef LV_USE_IMAGE
#define LV_USE_IMAGE 1
#undef LV_USE_KEYBOARD
#define LV_USE_KEYBOARD 1
#define LV_USE_X11 1
#define LV_X11_DIRECT_EXIT 1
#define LV_X11_DOUBLE_BUFFER 1
EOF
    cp "$gal/lv_conf.h" "$x11_lvgl/lv_conf_base.h"
    x11_cflags=(-O2 -std=gnu11 -I"$x11_lvgl" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE)
    mapfile -t lv_srcs < <(find "$lvgl/src" -name "*.c" | sort)
    printf '%s\n' "${lv_srcs[@]}" | xargs -P "$(nproc)" -I{} bash -c '
        src="$1"; out_dir="$2"; shift 2
        rel="${src#*/lvgl-9.2.2/src/}"
        obj="$out_dir/${rel//\//_}.o"
        gcc "$@" -c "$src" -o "$obj"
    ' _ {} "$x11_lvgl" "${x11_cflags[@]}"
    ar rcs "$lvgl_x11_lib" "$x11_lvgl/"*.o
fi

extra_srcs=()
if [[ "$target" == "tab5-os" ]]; then
    "$a2lvgl_bin" "$src_at" "$out" --header app_gen.h --source app_gen.c \
        --font-prefix lv_font_cjk --keyboard --anim >/dev/null
    /usr/bin/python3 "$root/scripts/gen_cjk_font.py" \
        --sources "$src_at" "$root/tab5_fw/main/tab5_c6_wifi.c" "$root/unified/host_tab5_os_v2_sim.c" --out-c "$out/lv_font_cjk_gen.c" --prefix lv_font_cjk >/dev/null
    extra_srcs+=("$out/lv_font_cjk_gen.c")
else
    "$a2lvgl_bin" "$src_at" "$out" --header app_gen.h --source app_gen.c >/dev/null
fi

gcc -O2 -std=gnu11 -DAUTO_LVGL_X11=1 -I"$x11_lvgl" -I"$lvgl" -DLV_CONF_INCLUDE_SIMPLE -I"$out" \
    "$out/app_gen.c" "${extra_srcs[@]}" "$demos_dir/host_demo_runner.c" "$lvgl_x11_lib" -lX11 -lm -o "$out/preview_x11"

echo "X11_PREVIEW_BUILT bin=$out/preview_x11 target=$target"
if [[ "$build_only" != "--build-only" ]]; then
    exec "$out/preview_x11" "$label"
fi
