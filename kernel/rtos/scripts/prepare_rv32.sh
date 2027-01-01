#!/usr/bin/env bash
# Explicit RISC-V build phase for M5Stack Tab5 (ESP32-P4 + ESP32-C6) and RV32 QEMU (ESP32-C3).
# Run from an activated ESP-IDF v5.5.2 shell with riscv32-esp-elf and qemu-system-riscv32 on PATH.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 RV32 artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

p="$root/port"
rv="$p/riscv32"
g="$out/generator"
cc=riscv32-esp-elf-gcc
ar=riscv32-esp-elf-ar
readelf=riscv32-esp-elf-readelf
objdump=riscv32-esp-elf-objdump
mkdir -p "$out/baseline" "$out/port"

python3 -B scripts/audit_rv32.py begin "$out"

# 1. FreeRTOS unicore baselines for Tab5 (esp32p4 + esp32c6) and RV32 QEMU (esp32c3).
for spec in "esp32p4:16MB" "esp32c6:4MB" "esp32c3:4MB"; do
    chip=${spec%%:*}
    sz=${spec#*:}
    time bash baseline/build_target.sh "$chip" "$out/baseline/$chip"
    (
        cd "$out/baseline/$chip/build"
        esptool.py --chip "$chip" merge_bin --fill-flash-size "$sz" -o ../flash.bin @flash_args
    )
done

# 2. Generate Auto kernel C library (same core/kernel.at + choose.at as Xtensa).
time python3 -B port/generator/prepare.py "$g"

builtin=$(realpath "$("$cc" -print-file-name=include)")
common_flags=(-I"$rv" -I"$p" -I"$p/generator" -I"$g"
              -std=c11 -Og -g -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types
              -ffile-prefix-map="$root"=esp32
              -ffile-prefix-map="$out/port"=artifacts/port
              -ffile-prefix-map="$g"=artifacts/generator
              -ffile-prefix-map="$builtin"=riscv32-include)
# Strict freestanding C11 check on unmodified a2c headers & generated.c (OS126-A2C).
printf '#include "a2x_c_runtime.h"\n#include "foreign_imports.h"\n' | "$cc" -I"$g" -march=rv32imafc_zicsr_zifencei -mabi=ilp32 -std=c11 -ffreestanding -Wall -Werror -x c -fsyntax-only -
"$cc" -march=rv32imafc_zicsr_zifencei -mabi=ilp32 -std=c11 -ffreestanding -Werror -fsyntax-only "$g/generated.c"

build_chip_base() {
    local chip=$1 macro=$2 march=$3 ld=$4 flash_sz=$5 pad=$6
    local dir="$out/port/$chip"
    mkdir -p "$dir"
    cd "$dir"
    local target=("-march=$march" -mabi=ilp32 -ffreestanding -fno-stack-protector "-D$macro")
    "$cc" "${common_flags[@]}" "${target[@]}" -c "$rv/entry.S" -o entry.o
    "$cc" "${common_flags[@]}" "${target[@]}" -c "$rv/spin.S" -o spin.o
    for src in "$rv/boot.c" "$rv/context.c" "$rv/blocking.c" "$p/schedule.c" "$p/observe.c" "$g/generated.c"; do
        "$cc" "${common_flags[@]}" "${target[@]}" -c "$src" -o "$(basename "$src" .c).o"
    done
    # Forbidden statically resolved FreeRTOS dependency negative control.
    echo 'void vTaskStartScheduler(void) {}' | "$cc" "${target[@]}" -x c -c - -o injected.o
    "$ar" rcs injected.a injected.o

    link_rv() {
        local name=$1 boot=$2 scenario=$3
        shift 3
        "$cc" "-march=$march" -mabi=ilp32 -nostdlib -Wl,-Map,"$name.map" -T "$rv/$ld" \
            entry.o spin.o "$boot" context.o "$scenario" schedule.o observe.o generated.o "$@" -o "$name.elf"
        "$readelf" -h -l -s -W "$name.elf" >"$name.readelf"
        "$objdump" -d "$name.elf" >"$name.dis"
    }

    link_rv own boot.o blocking.o
    link_rv forbidden boot.o blocking.o -Wl,-u,vTaskStartScheduler injected.a

    local pad_args=()
    if [[ "$pad" == "yes" ]]; then
        pad_args=(--pad-to-size "$flash_sz")
    fi
    esptool.py --chip "$chip" elf2image --elf-sha256-offset 0x20 --flash_size "$flash_sz" \
        --flash_mode dio --flash_freq 40m "${pad_args[@]}" -o own.bin own.elf

    # Wrong ABI (hard-float ilp32f) negative control object on FPU-capable chips or C3.
    if [[ "$chip" == "esp32p4" || "$chip" == "esp32c3" ]]; then
        "$cc" "${common_flags[@]}" -march=rv32imafc_zicsr_zifencei -mabi=ilp32f -ffreestanding \
            -c "$p/observe.c" -o hardfp.o
    fi

    # Full QEMU RV32 verification suite on esp32c3.
    if [[ "$chip" == "esp32c3" ]]; then
        "$cc" "${common_flags[@]}" "${target[@]}" -DOS126_MASK_IRQ -c "$rv/boot.c" -o masked_boot.o
        "$cc" "${common_flags[@]}" "${target[@]}" -DOS126_MASK_IRQ -c "$rv/blocking.c" -o masked.o
        link_rv masked masked_boot.o masked.o
        local images=(masked)
        variant_rv() {
            local name=$1 macro_v=$2
            "$cc" "${common_flags[@]}" "${target[@]}" "-D$macro_v" -c "$rv/blocking.c" -o "$name.o"
            link_rv "$name" boot.o "$name.o"
            images+=("$name")
        }
        variant_rv batch OS126_BATCH
        variant_rv wrap OS126_WRAP_MASKED
        variant_rv noyield OS126_NO_YIELD
        variant_rv softbad OS126_BAD_SOFT
        variant_rv lowbad OS126_BREAK_LOW
        variant_rv skip OS126_SKIP_TICK
        variant_rv duplicate OS126_DOUBLE_TICK
        variant_rv stale OS126_STALE_SEND
        for name in "${images[@]}"; do
            esptool.py --chip "$chip" elf2image --elf-sha256-offset 0x20 --flash_size "$flash_sz" \
                --flash_mode dio --flash_freq 40m --pad-to-size "$flash_sz" -o "$name.bin" "$name.elf"
        done
    fi
}

build_chip_base esp32p4 OS126_CHIP_ESP32P4 rv32imafc_zicsr_zifencei boot_p4.ld 16MB no
build_chip_base esp32c6 OS126_CHIP_ESP32C6 rv32imac_zicsr_zifencei  boot_c6.ld 4MB  no
build_chip_base esp32c3 OS126_CHIP_ESP32C3 rv32imc_zicsr_zifencei   boot_c3.ld 4MB  yes

cd "$root"
python3 -B scripts/audit_rv32.py seal "$out"
