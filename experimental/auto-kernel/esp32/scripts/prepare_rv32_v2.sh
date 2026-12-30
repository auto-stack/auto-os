#!/usr/bin/env bash
# Direction C: Build & run AutoOS v2 4-Task Bare-Metal RV32 Preemptive Microkernel
# across ESP32-P4, ESP32-C6, and ESP32-C3 (-nostdlib, zero libc/FreeRTOS/ROM calls),
# and cold-boot the ESP32-C3 Flash image on qemu-system-riscv32!
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
root=$PWD
out=$(realpath -m "${1:?external PLAN-126 rv32-v2 artifact root}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac

if [[ -f /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh ]]; then
    # shellcheck disable=SC1091
    source /home/zpm/autostack/plan-artifacts/plan-126/sdk/activate-local.sh
fi
export AUTO_LANG_ROOT=${AUTO_LANG_ROOT:-/home/zpm/autostack/auto-lang}

p="$root/port"
rv="$p/riscv32"
g="$out/kernel_v2_gen"
cc=riscv32-esp-elf-gcc
size_bin=riscv32-esp-elf-size
mkdir -p "$g" "$out/port" "$out/logs"

cached_kgen="/home/zpm/autostack/plan-artifacts/plan-126/out/kernel-v2-r01/gen"
if [[ ! -f "$g/generated.c" ]]; then
    if [[ -f "$cached_kgen/generated.c" ]]; then
        cp "$cached_kgen/generated.c" "$cached_kgen/a2x_c_runtime.h" "$cached_kgen/foreign_imports.h" "$g/"
    else
        python3 -B "$p/generator/prepare_v2.py" "$g"
    fi
fi

common_flags=(
    -I"$rv" -I"$p" -I"$p/generator" -I"$g"
    -std=c11 -O2 -g -ffreestanding -fno-stack-protector
    -Wall -Werror -Wno-unused-but-set-variable
)

build_chip() {
    local chip=$1 macro=$2 march=$3 ld=$4 flash_sz=$5 pad=$6
    local dir="$out/port/$chip"
    mkdir -p "$dir"
    local tflags=("-march=$march" -mabi=ilp32 "-D$macro")
    "$cc" "${common_flags[@]}" "${tflags[@]}" -c "$rv/entry.S" -o "$dir/entry.o"
    "$cc" "${common_flags[@]}" "${tflags[@]}" -c "$rv/v2_baremetal.c" -o "$dir/v2_baremetal.o"
    "$cc" "${common_flags[@]}" "${tflags[@]}" -c "$p/observe_v2.c" -o "$dir/observe_v2.o"
    "$cc" "${common_flags[@]}" "${tflags[@]}" -c "$g/generated.c" -o "$dir/generated.o"

    "$cc" "-march=$march" -mabi=ilp32 -nostdlib -Wl,-Map,"$dir/v2_own.map" -T "$rv/$ld" \
        "$dir/entry.o" "$dir/v2_baremetal.o" "$dir/observe_v2.o" "$dir/generated.o" \
        -o "$dir/v2_own.elf"

    local pad_args=()
    if [[ "$pad" == "yes" ]]; then
        pad_args=(--pad-to-size "$flash_sz")
    fi
    esptool.py --chip "$chip" elf2image --elf-sha256-offset 0x20 --flash_size "$flash_sz" \
        --flash_mode dio --flash_freq 40m "${pad_args[@]}" \
        -o "$dir/v2_own.bin" "$dir/v2_own.elf" >/dev/null

    echo "=== $chip bare-metal AutoOS v2 4-task ELF size (-nostdlib) ==="
    "$size_bin" "$dir/v2_own.elf"
}

build_chip esp32p4 OS126_CHIP_ESP32P4 rv32imafc_zicsr_zifencei boot_p4.ld 16MB no
build_chip esp32c6 OS126_CHIP_ESP32C6 rv32imac_zicsr_zifencei  boot_c6.ld 4MB  no
build_chip esp32c3 OS126_CHIP_ESP32C3 rv32imc_zicsr_zifencei   boot_c3.ld 4MB  yes

# Cold-boot esp32c3 4-task bare-metal AutoOS v2 image on qemu-system-riscv32!
/usr/bin/python3 - "$out" <<'PY'
import re, subprocess, sys, time
from pathlib import Path

out = Path(sys.argv[1])
image = out / "port/esp32c3/v2_own.bin"
uart = out / "logs/c3_v2_own.uart"
logf = out / "logs/c3_v2_own.log"
uart.unlink(missing_ok=True)
rom_dir = Path("/home/zpm/autostack/plan-artifacts/plan-126/tools/qemu/share/qemu")
if not (rom_dir / "esp32c3-rom.bin").is_file():
    # Fallback search in tools/
    found = list(Path("/home/zpm/autostack/plan-artifacts/plan-126/tools").rglob("esp32c3-rom.bin"))
    if not found:
        raise SystemExit("esp32c3-rom.bin not found")
    rom_dir = found[0].parent

cmd = [
    "qemu-system-riscv32", "-machine", "esp32c3", "-L", str(rom_dir),
    "-display", "none", "-monitor", "none",
    "-serial", f"file:{uart}",
    "-drive", f"file={image},if=mtd,format=raw,readonly=on",
    "-no-reboot",
    "-icount", "shift=5,align=off,sleep=off",
]
with logf.open("wb") as lf:
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline and proc.poll() is None:
            data = uart.read_bytes() if uart.exists() else b""
            if re.search(rb"OS126 V2_RV32 (?:PASS|FAIL)[^\n]*\r?\n", data):
                break
            time.sleep(0.02)
        else:
            print(uart.read_text(errors="replace") if uart.exists() else "<no uart>", file=sys.stderr)
            raise SystemExit(f"QEMU timeout waiting for OS126 V2_RV32 PASS (exit={proc.poll()})")
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=2)

text = uart.read_text(errors="replace")
for line in text.splitlines():
    if line.startswith("OS126 ") or "ESP-ROM:" in line or "entry 0x" in line:
        print(line)
if "OS126 V2_RV32 PASS " not in text or "pip_boosts=1" not in text or "pip_beat_mid=1" not in text or "guards=ok" not in text:
    print(text, file=sys.stderr)
    raise SystemExit("QEMU AutoOS v2 bare-metal verification FAILED")
print("QEMU_RV32_V2_VERIFIED_OK")
PY

echo "PREPARE_RV32_V2_OK out=$out"
