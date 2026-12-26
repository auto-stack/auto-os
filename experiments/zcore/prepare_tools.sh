#!/usr/bin/env bash
# Explicit, offline preparation. The guest runs and evidence checks do not compile.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd -P)
out=${1:?unused build directory}
mkdir -- "$out"
cd -- "$out"
mkdir -p native/repro probes launch
flags=(-std=c11 -Wall -Wextra -Werror -Os -ffreestanding -fno-stack-protector
       -fPIE -static-pie -nostdlib -mgeneral-regs-only -fno-asynchronous-unwind-tables
       -Wl,--build-id=none)
gcc "${flags[@]}" "$src/launch/launch.c" -o launch/launch
gcc "${flags[@]}" "$src/native/supervise.c" -o native/repro/supervise
for test in extra stderr exit7 group7 fault; do
    gcc -nostdlib -static-pie -Wl,--build-id=none "-D${test^^}" "$src/native/negative.S" \
        -o "native/repro/$test"
    gcc "${flags[@]}" "-DPROGRAM=\"/bin/$test\"" "$src/native/supervise.c" \
        -o "native/repro/check-$test"
done
(
    cd probes
    cp "$src/probes/probe.c" .
    gcc -std=c11 -Og -g -Wall -Wextra -Werror -ffreestanding -fno-stack-protector \
        "-fdebug-prefix-map=$PWD=/home/visus/os127/probes" \
        -fPIE -nostdlib -static -Wl,--build-id=none probe.c -o probe
)
sha256sum native/repro/* probes/probe launch/launch
