#!/usr/bin/env bash
# Explicit build phase. Run from an activated ESP-IDF v5.5.2 shell.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
p="$root/port"
g="$out/generator"
x=xtensa-esp32s3-elf
mkdir -p "$out/port"
python3 -B scripts/identity.py begin "$out"
time bash baseline/build.sh "$out/baseline"
(
    cd "$out/baseline/build"
    esptool.py --chip esp32s3 merge_bin --fill-flash-size 8MB -o ../flash.bin @flash_args
)
time python3 -B port/generator/prepare.py "$g"
cd "$out/port"
# Map each root separately. The SDK can be installed under the artifact root
# or outside it; DWARF paths feed the ELF hash embedded in the ROM image.
builtin=$(realpath "$("$x-gcc" -print-file-name=include)")
flags=(-I"$p" -std=c11 -Og -g -Wall -Werror=implicit-function-declaration -Werror=incompatible-pointer-types
       -I"$p/generator" -I"$g" -ffile-prefix-map="$root"=esp32
       -ffile-prefix-map="$out/port"=artifacts/port -ffile-prefix-map="$g"=artifacts/generator
       -ffile-prefix-map="$builtin"=xtensa-include)
# Strict freestanding C11 check on unmodified a2c headers & generated.c (OS126-A2C).
printf '#include "a2x_c_runtime.h"\n#include "foreign_imports.h"\n' | gcc -I"$g" -std=c11 -ffreestanding -Wall -Werror -x c -fsyntax-only -
gcc -std=c11 -ffreestanding -Werror -fsyntax-only "$g/generated.c"
printf '#include "a2x_c_runtime.h"\n#include "foreign_imports.h"\n' | "$x-gcc" -I"$g" -std=c11 -mabi=call0 -ffreestanding -Wall -Werror -x c -fsyntax-only -
"$x-gcc" -std=c11 -mabi=call0 -ffreestanding -Werror -fsyntax-only "$g/generated.c"
host=("$p/schedule.c" "$p/observe.c" "$g/generated.c")
gcc "${flags[@]}" "${host[@]}" -o host
gcc "${flags[@]}" "${host[@]}" "$root/scripts/wrong_return.c" -Wl,--wrap=port_observe -o wrong_return
replay=("$root/host/replay.c" "$p/observe.c" "$g/generated.c")
gcc "${flags[@]}" "${replay[@]}" -o replay
gcc "${flags[@]}" "${replay[@]}" -DOS126_BAD_DISPATCH -Wl,--wrap=fn_dispatch -o bad_dispatch
target=(-mabi=call0 -ffreestanding -fno-stack-protector)
"$x-gcc" "${target[@]}" -c "$p/entry.S" -o entry.o
"$x-gcc" "${target[@]}" -c "$p/spin.S" -o spin.o
for src in "$p/boot.c" "$p/context.c" "$p/blocking.c" "$p/switch.c" \
           "$p/schedule.c" "$p/observe.c" "$g/generated.c"; do
    "$x-gcc" "${flags[@]}" "${target[@]}" -c "$src" -o "$(basename "$src" .c).o"
done
# Real wrong-ABI object, and a statically resolved forbidden dependency.
"$x-gcc" "${flags[@]}" -ffreestanding -mabi=windowed -c "$p/observe.c" -o windowed.o
echo 'void vTaskStartScheduler(void) {}' | "$x-gcc" "${target[@]}" -x c -c - -o injected.o
"$x-ar" rcs injected.a injected.o
"$x-gcc" "${flags[@]}" "${target[@]}" -DOS126_MASK_IRQ -c "$p/boot.c" -o masked.o

link() {
    local name=$1 boot=$2 scenario=$3
    shift 3
    "$x-gcc" -mabi=call0 -nostdlib -Wl,-Map,"$name.map" -T "$p/boot.ld" \
        entry.o spin.o "$boot" context.o "$scenario" schedule.o observe.o generated.o "$@" -o "$name.elf"
    "$x-readelf" -h -l -s -W "$name.elf" >"$name.readelf"
    "$x-objdump" -d "$name.elf" >"$name.dis"
}
link own boot.o blocking.o
link forbidden boot.o blocking.o -Wl,-u,vTaskStartScheduler injected.a
link periodic boot.o switch.o
link masked masked.o switch.o
images=(own periodic masked)
variant() {
    local source=$1 name=$2 macro=$3
    "$x-gcc" "${flags[@]}" "${target[@]}" "-D$macro" -c "$p/$source.c" -o "$name.o"
    link "$name" boot.o "$name.o"
    images+=("$name")
}
variant switch lowbad OS126_BREAK_LOW
variant switch corrupt OS126_BREAK_FRAME
variant switch early OS126_BREAK_CRITICAL
variant switch lost OS126_NO_REARM
variant switch late OS126_LATE_SEND
variant blocking batch OS126_BATCH
variant blocking wrap OS126_WRAP_MASKED
variant blocking noyield OS126_NO_YIELD
variant blocking softbad OS126_BAD_SOFT
variant blocking skip OS126_SKIP_TICK
variant blocking duplicate OS126_DOUBLE_TICK
variant blocking stale OS126_STALE_SEND
for name in "${images[@]}"; do
    esptool.py --chip esp32s3 elf2image --elf-sha256-offset 0x20 --flash_size 8MB \
        --flash_mode dio --flash_freq 40m --pad-to-size 8MB -o "$name.bin" "$name.elf"
done
python3 -B "$root/scripts/identity.py" seal "$out"
