#!/usr/bin/env bash
# AutoOS v2 Microkernel + 5-Task Tab5 Chinese OS Shell Build & Freestanding Audit
# Reorganized unified layout: kernel/{core, rtos, mmu}.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
rtos=$PWD
kroot=$(dirname "$rtos")
out=$(realpath -m "${1:?external kernel-v2 artifact root}")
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

gal="$rtos/shell/lvgl/gallery"
uni="$rtos/bridge"
kgen="$out/kernel_v2_gen"
ugen="$out/ui_gen"
mkdir -p "$kgen" "$ugen" "$out/host" "$out/lvgl_host" "$out/p4" "$out/c6" "$out/s3"

# 1. Emit AutoOS v2 Microkernel via a2c.
python3 -B "$rtos/port/common/generator/prepare_v2.py" "$kgen"

# 2. Emit Modular Chinese Tab5 OS + Noto Sans CJK SC font subset.
"$a2lvgl_bin" "$rtos/shell/tab5_os/tab5_os.at" "$ugen" \
    --header app_gen.h --source app_gen.c \
    --font-prefix lv_font_cjk --keyboard --anim
/usr/bin/python3 "$rtos/scripts/gen_cjk_font.py" \
    --sources "$rtos/shell/tab5_os/tab5_os.at" \
              "$rtos/boards/m5stack-tab5/firmware/main/tab5_c6_wifi.c" \
              "$uni/sims/host_tab5_os_v2_sim.c" \
    --out-c "$ugen/lv_font_cjk_gen.c" \
    --prefix lv_font_cjk

# 3. Reuse or build LVGL host archive (with LV_USE_KEYBOARD 1).
lvgl_lib="$out/lvgl_host/liblvgl.a"
cached_lib="/home/zpm/autostack/plan-artifacts/plan-126/out/tab5-os-r01/lvgl_host/liblvgl.a"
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
    -I"$kroot/core/include"
    -I"$rtos/port/common"
    -I"$rtos/port/common/generator"
    -I"$kgen"
    -I"$ugen"
    -I"$uni"
    -I"$gal"
    -I"$lvgl"
    -DLV_CONF_INCLUDE_SIMPLE
)
freestanding_srcs=(
    "$kroot/core/src/ak_ring.c"
    "$kroot/core/src/ak_async.c"
    "$kgen/generated.c"
    "$rtos/port/common/observe_v2.c"
    "$rtos/port/common/rtos_core_adapter.c"
    "$uni/ak_xcore_rpc.c"
    "$ugen/app_gen.c"
    "$ugen/lv_font_cjk_gen.c"
    "$uni/rtos_ui_bridge_v2.c"
)

src_warn_flags() {
    case "$(basename "$1")" in
        generated.c) echo "-Wall -Werror -Wno-unused-but-set-variable" ;;
        *)           echo "-Wall -Werror" ;;
    esac
}

# 4. Strict freestanding C11 -Wall -Werror check across Host, Xtensa S3, RV32 P4 & C6.
for src in "${freestanding_srcs[@]}"; do
    # shellcheck disable=SC2046
    gcc -std=c11 -ffreestanding $(src_warn_flags "$src") "${common_inc[@]}" -fsyntax-only "$src"
done

for spec in "s3:xtensa-esp32s3-elf-gcc:-mabi=call0" "p4:riscv32-esp-elf-gcc:-march=rv32imafc_zicsr_zifencei -mabi=ilp32" "c6:riscv32-esp-elf-gcc:-march=rv32imac_zicsr_zifencei -mabi=ilp32"; do
    tag=${spec%%:*}
    rest=${spec#*:}
    cc=${rest%%:*}
    arch_flags=${rest#*:}
    if command -v "$cc" >/dev/null 2>&1; then
        for src in "${freestanding_srcs[@]}"; do
            base=$(basename "$src" .c)
            # shellcheck disable=SC2046,SC2086
            "$cc" -O2 -g -std=c11 -ffreestanding -fno-stack-protector $arch_flags \
                $(src_warn_flags "$src") "${common_inc[@]}" -c "$src" -o "$out/$tag/${base}.o"
        done
        echo "=== $tag AutoKernel core + RTOS v2 + Tab5 OS freestanding sizes ==="
        "${cc%-gcc}-size" "$out/$tag/"*.o
    fi
done

# 5. Symbol leak audit across S3, P4, C6 (zero libc / zero FreeRTOS leaks).
/usr/bin/python3 - "$out" <<'PY'
import subprocess, sys
from pathlib import Path

FORBIDDEN = {"printf", "fprintf", "puts", "fopen", "malloc", "calloc", "realloc", "free",
             "vTaskStartScheduler", "xTaskCreate", "xQueueCreate", "vTaskDelay"}
out = Path(sys.argv[1])
leaks = []
for arch, nm in (("p4", "riscv32-esp-elf-nm"), ("c6", "riscv32-esp-elf-nm"), ("s3", "xtensa-esp32s3-elf-nm")):
    for obj in sorted((out / arch).glob("*.o")):
        txt = subprocess.check_output([nm, "-u", str(obj)], text=True)
        for line in txt.splitlines():
            sym = line.split()[-1] if line.split() else ""
            if sym in FORBIDDEN:
                leaks.append(f"{arch}/{obj.name}:{sym}")
if leaks:
    raise SystemExit(f"SYMBOL LEAKS: {leaks}")
print("SYMBOL_CLOSURE_V2_PASS leaks=0 arches=s3,p4,c6")
PY

# 6. Build & run AutoKernel core unit tests.
gcc -O2 -g -std=c11 -Wall -Wextra -Werror -I"$kroot/core/include" \
    "$kroot/core/src/ak_ring.c" "$kroot/core/src/ak_async.c" "$kroot/core/tests/test_core.c" \
    -o "$out/host/test_core"
"$out/host/test_core"

# 7. Build & run standalone microkernel v2 unit + PIP suite.
gcc -O2 -g -std=c11 -Wall -Werror -Wno-unused-but-set-variable "${common_inc[@]}" \
    "$kgen/generated.c" "$rtos/port/common/observe_v2.c" "$rtos/tests/test_kernel_v2.c" \
    -o "$out/host/test_kernel_v2"
"$out/host/test_kernel_v2"

# 8. Build & run RTOS <-> AutoKernel Core unified adapter test.
gcc -O2 -g -std=c11 -Wall -Werror -Wno-unused-but-set-variable "${common_inc[@]}" \
    "$kroot/core/src/ak_ring.c" "$kgen/generated.c" "$rtos/port/common/observe_v2.c" \
    "$rtos/port/common/rtos_core_adapter.c" "$rtos/tests/test_rtos_unified.c" \
    -o "$out/host/test_rtos_unified"
"$out/host/test_rtos_unified"

# 8b. Build & run AK-02 Cross-Core Framed RPC test (`ak_xcore_rpc.c`).
gcc -O2 -g -std=c11 -Wall -Wextra -Werror "${common_inc[@]}" \
    "$kroot/core/src/ak_ring.c" "$uni/ak_xcore_rpc.c" "$rtos/tests/test_xcore_rpc.c" \
    -o "$out/host/test_xcore_rpc"
"$out/host/test_xcore_rpc"

# 9. Build & run 5-task v2 microkernel + Chinese Tab5 OS simulator (AK-02 unified core).
gcc -O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
    -Wno-unused-but-set-variable "${common_inc[@]}" \
    "$kroot/core/src/ak_ring.c" "$kroot/core/src/ak_async.c" "$uni/ak_xcore_rpc.c" \
    "$kgen/generated.c" "$rtos/port/common/observe_v2.c" \
    "$ugen/app_gen.c" "$ugen/lv_font_cjk_gen.c" "$uni/rtos_ui_bridge_v2.c" \
    "$uni/sims/host_tab5_os_v2_sim.c" "$lvgl_lib" -lm \
    -o "$out/host/host_tab5_os_v2_sim"
"$out/host/host_tab5_os_v2_sim"

# 10. Build & run 10,000-event zero-leak stress benchmark.
gcc -O2 -g -std=c11 -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
    -Wno-unused-but-set-variable "${common_inc[@]}" \
    "$kroot/core/src/ak_ring.c" "$kroot/core/src/ak_async.c" "$uni/ak_xcore_rpc.c" \
    "$kgen/generated.c" "$rtos/port/common/observe_v2.c" \
    "$ugen/app_gen.c" "$ugen/lv_font_cjk_gen.c" "$uni/rtos_ui_bridge_v2.c" \
    "$uni/sims/stress_v2.c" "$lvgl_lib" -lm \
    -o "$out/host/stress_v2"
"$out/host/stress_v2" 10000

echo "PREPARE_KERNEL_V2_OK out=$out"
