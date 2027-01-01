#!/usr/bin/env bash
# Build & verify AutoKernel MMU ARM64 Minimal Framekernel (`autokernel-mmu-arm64.elf`)
# linking the exact same `kernel/core/` primitives as MCU RTOS:
#   1. Cross/native freestanding AArch64 C11 + asm build (-ffreestanding -nostdlib -mgeneral-regs-only)
#   2. Zero libc / zero host symbol closure audit + `wfi` disassembly verification
#   3. Live cold-boot on QEMU ARM64 TCG (-machine virt,gic-version=3 -cpu cortex-a72)
#   4. Live cold-boot on Spark ARM64 Hardware KVM (-machine virt,gic-version=3 -accel kvm -cpu host)
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
mmu=$PWD
kroot=$(dirname "$mmu")
out=$(realpath -m "${1:-/home/zpm/autostack/plan-artifacts/autokernel-mmu/arm64-p1}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
mkdir -p "$out/obj" "$out/logs"

CC=${AARCH64_CC:-aarch64-linux-gnu-gcc}
OBJDUMP=${AARCH64_OBJDUMP:-aarch64-linux-gnu-objdump}
NM=${AARCH64_NM:-aarch64-linux-gnu-nm}
SIZE=${AARCH64_SIZE:-aarch64-linux-gnu-size}

QEMU=${QEMU_AARCH64:-/home/zpm/autostack/plan-artifacts/plan-153/auto-os/tools/usr/bin/qemu-system-aarch64}
QEMU_LIBDIR=/home/zpm/autostack/plan-artifacts/plan-153/auto-os/tools/usr/lib/aarch64-linux-gnu
if [[ ! -x "$QEMU" ]]; then
    QEMU=$(command -v qemu-system-aarch64)
fi

common_cflags=(
    -std=c11 -O2 -g -ffreestanding -nostdlib -fno-pie -fno-stack-protector -fno-builtin
    -mgeneral-regs-only -Wall -Wextra -Werror
    -I"$kroot/core/include"
    -I"$mmu/arch/aarch64"
    -I"$mmu/src"
)

# Compile assembly & kernel C sources (including unmodified kernel/core/src/{ak_ring,ak_async}.c!)
"$CC" -c "$mmu/arch/aarch64/boot.S" -o "$out/obj/boot.o"
for src in \
    "$kroot/core/src/ak_ring.c" \
    "$kroot/core/src/ak_async.c" \
    "$mmu/arch/aarch64/uart.c" \
    "$mmu/arch/aarch64/gicv3.c" \
    "$mmu/arch/aarch64/mmu.c" \
    "$mmu/src/domain.c" \
    "$mmu/src/syscall.c" \
    "$mmu/src/main.c"; do
    base=$(basename "$src" .c)
    "$CC" "${common_cflags[@]}" -c "$src" -o "$out/obj/${base}.o"
done

# Compile self-contained EL0 user programs with -fPIE -fno-jump-tables (pure PC-relative!)
"$CC" "${common_cflags[@]}" -fPIE -fno-jump-tables -c "$mmu/src/user_progs.c" -o "$out/obj/user_progs.o"

"$CC" -nostdlib -static -no-pie -Wl,--build-id=none -Wl,--no-warn-rwx-segments -Wl,-T,"$mmu/arch/aarch64/link.ld" \
    -Wl,-Map,"$out/autokernel-mmu-arm64.map" \
    "$out/obj/boot.o" \
    "$out/obj/ak_ring.o" \
    "$out/obj/ak_async.o" \
    "$out/obj/uart.o" \
    "$out/obj/gicv3.o" \
    "$out/obj/mmu.o" \
    "$out/obj/domain.o" \
    "$out/obj/syscall.o" \
    "$out/obj/main.o" \
    "$out/obj/user_progs.o" \
    -o "$out/autokernel-mmu-arm64.elf"

echo "=== AutoKernel MMU ARM64 Bare-Metal ELF Size (-nostdlib) ==="
"$SIZE" "$out/autokernel-mmu-arm64.elf"

# Symbol closure & real hardware WFI instruction audit
if "$NM" -u "$out/autokernel-mmu-arm64.elf" | grep -q .; then
    echo "UNRESOLVED SYMBOLS IN MMU ELF:" >&2
    "$NM" -u "$out/autokernel-mmu-arm64.elf" >&2
    exit 1
fi
"$OBJDUMP" -d "$out/autokernel-mmu-arm64.elf" >"$out/autokernel-mmu-arm64.asm"
if ! grep -qE 'd503207f[[:space:]]+wfi' "$out/autokernel-mmu-arm64.asm"; then
    echo "MISSING REAL WFI INSTRUCTION" >&2
    exit 1
fi
echo "MMU_ARM64_CLOSURE_PASS unresolved=0 real_wfi=present"

QEMU_SHARE=/home/zpm/autostack/plan-artifacts/plan-153/auto-os/tools/usr/share/qemu
run_qemu() {
    local mode=$1
    shift
    local log="$out/logs/qemu_${mode}.log"
    local err="$out/logs/qemu_${mode}.err"
    rm -f "$log" "$err"
    local t0 t1
    t0=$(date +%s%3N)
    LD_LIBRARY_PATH="${QEMU_LIBDIR}:${LD_LIBRARY_PATH:-}" \
        timeout 10 "$QEMU" \
        -L "$QEMU_SHARE" -no-user-config -nodefaults \
        -machine virt,gic-version=3,its=off -m 128M \
        -display none -monitor none -nic none -no-reboot \
        -serial "file:$log" \
        "$@" \
        -kernel "$out/autokernel-mmu-arm64.elf" </dev/null >"$err" 2>&1
    t1=$(date +%s%3N)
    echo "=== QEMU ARM64 ${mode} ($((t1 - t0)) ms) ==="
    cat "$log"
    grep -q "AUTOKERNEL_MMU_ARM64_PASS alpha_rc=0 rogue_ec=0x0000000000000024 rogue_far=0x0000000020000000 faults_contained=1 " "$log"
    grep -q "timer_irqs=1 wfi=1 el1_coro=2" "$log"
}

run_qemu tcg -accel tcg -cpu cortex-a72
if [[ -r /dev/kvm && -w /dev/kvm ]]; then
    run_qemu kvm -accel kvm -cpu host
else
    echo "KVM not accessible; skipped KVM run"
fi

echo "VERIFY_MMU_ARM64_OK elf=$out/autokernel-mmu-arm64.elf"
