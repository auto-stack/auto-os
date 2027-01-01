#!/usr/bin/env bash
# Build & verify AutoKernel MMU ARM64 Framekernel Phase 2 (`autokernel-mmu-arm64.elf`)
# linking the exact same `kernel/core/` primitives as MCU RTOS:
#   1. Build kernel ELF (-ffreestanding -nostdlib -mgeneral-regs-only) + audit closure & real `wfi`
#   2. Build 2 standalone W^X EL0 ELF64 user binaries (`alpha.elf` with pure-EL0 green threads + `rogue.elf`)
#   3. Pack 64 KiB VirtIO-MMIO raw disk image (`ak_disk.img`) with superblock + both ELF64 binaries
#   4. Cold-boot on BOTH QEMU ARM64 TCG AND Spark Hardware ARM64 KVM (`-accel kvm -cpu host`)
#   5. Verify zero leaked frames (`leaked_pages=0`), W^X ELF rejection, Upcall, EL0 green-thread switches,
#      hardware EL0 Data Abort isolation, real GICv3 CNTV WFI, AND host read-back of persisted disk sector 127!
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
mmu=$PWD
kroot=$(dirname "$mmu")
out=$(realpath -m "${1:-/home/zpm/autostack/plan-artifacts/autokernel-mmu/arm64-p2}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
mkdir -p "$out/obj" "$out/user" "$out/logs"

CC=${AARCH64_CC:-aarch64-linux-gnu-gcc}
OBJDUMP=${AARCH64_OBJDUMP:-aarch64-linux-gnu-objdump}
NM=${AARCH64_NM:-aarch64-linux-gnu-nm}
SIZE=${AARCH64_SIZE:-aarch64-linux-gnu-size}

QEMU=${QEMU_AARCH64:-/home/zpm/autostack/plan-artifacts/plan-153/auto-os/tools/usr/bin/qemu-system-aarch64}
QEMU_LIBDIR=/home/zpm/autostack/plan-artifacts/plan-153/auto-os/tools/usr/lib/aarch64-linux-gnu
QEMU_SHARE=/home/zpm/autostack/plan-artifacts/plan-153/auto-os/tools/usr/share/qemu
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

# 1. Build ARM64 Framekernel ELF (linking unmodified kernel/core/src/{ak_ring,ak_async}.c!)
"$CC" -c "$mmu/arch/aarch64/boot.S" -o "$out/obj/boot.o"
for src in \
    "$kroot/core/src/ak_ring.c" \
    "$kroot/core/src/ak_async.c" \
    "$mmu/arch/aarch64/uart.c" \
    "$mmu/arch/aarch64/gicv3.c" \
    "$mmu/arch/aarch64/mmu.c" \
    "$mmu/arch/aarch64/virtio_blk.c" \
    "$mmu/src/palloc.c" \
    "$mmu/src/elf64.c" \
    "$mmu/src/domain.c" \
    "$mmu/src/syscall.c" \
    "$mmu/src/main.c"; do
    base=$(basename "$src" .c)
    "$CC" "${common_cflags[@]}" -c "$src" -o "$out/obj/${base}.o"
done

"$CC" -nostdlib -static -no-pie -Wl,--build-id=none -Wl,--no-warn-rwx-segments \
    -Wl,-T,"$mmu/arch/aarch64/link.ld" \
    -Wl,-Map,"$out/autokernel-mmu-arm64.map" \
    "$out/obj/boot.o" \
    "$out/obj/ak_ring.o" \
    "$out/obj/ak_async.o" \
    "$out/obj/uart.o" \
    "$out/obj/gicv3.o" \
    "$out/obj/mmu.o" \
    "$out/obj/virtio_blk.o" \
    "$out/obj/palloc.o" \
    "$out/obj/elf64.o" \
    "$out/obj/domain.o" \
    "$out/obj/syscall.o" \
    "$out/obj/main.o" \
    -o "$out/autokernel-mmu-arm64.elf"

echo "=== AutoKernel MMU ARM64 Phase 2 Bare-Metal ELF Size (-nostdlib) ==="
"$SIZE" "$out/autokernel-mmu-arm64.elf"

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

# 2. Build 2 standalone W^X EL0 user ELF64 binaries (`alpha.elf` & `rogue.elf`)
"$CC" -c "$mmu/user/gt_switch.S" -o "$out/user/gt_switch.o"
"$CC" "${common_cflags[@]}" -c "$mmu/user/alpha_elf.c" -o "$out/user/alpha_elf.o"
"$CC" "${common_cflags[@]}" -c "$mmu/user/rogue_elf.c" -o "$out/user/rogue_elf.o"

"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/alpha_elf.o" "$out/user/gt_switch.o" -o "$out/user/alpha.elf"
"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/rogue_elf.o" -o "$out/user/rogue.elf"

# 3. Pack raw 64 KiB VirtIO-MMIO disk image (`ak_disk.base.img`)
/usr/bin/python3 - "$out/user/alpha.elf" "$out/user/rogue.elf" "$out/ak_disk.base.img" <<'PY'
import struct, sys
from pathlib import Path

alpha = Path(sys.argv[1]).read_bytes()
rogue = Path(sys.argv[2]).read_bytes()
out_img = Path(sys.argv[3])

SECTOR = 512
TOTAL_SECTORS = 128
WITNESS_SECTOR = 127

alpha_sec = 1
alpha_n = (len(alpha) + SECTOR - 1) // SECTOR
rogue_sec = alpha_sec + alpha_n
rogue_n = (len(rogue) + SECTOR - 1) // SECTOR
assert rogue_sec + rogue_n < WITNESS_SECTOR, f"ELFs too large: {rogue_sec + rogue_n}"

img = bytearray(TOTAL_SECTORS * SECTOR)
sb = struct.pack("<6I", 0x4B444B41, alpha_sec, len(alpha), rogue_sec, len(rogue), WITNESS_SECTOR)
img[0:len(sb)] = sb
img[alpha_sec * SECTOR : alpha_sec * SECTOR + len(alpha)] = alpha
img[rogue_sec * SECTOR : rogue_sec * SECTOR + len(rogue)] = rogue
out_img.write_bytes(img)
print(f"DISK_PACK_OK alpha={len(alpha)}B@sec{alpha_sec} rogue={len(rogue)}B@sec{rogue_sec} witness=sec{WITNESS_SECTOR}")
PY

run_qemu() {
    local mode=$1
    shift
    local log="$out/logs/qemu_${mode}.log"
    local err="$out/logs/qemu_${mode}.err"
    local disk="$out/ak_disk_${mode}.img"
    cp "$out/ak_disk.base.img" "$disk"
    rm -f "$log" "$err"
    local t0 t1
    t0=$(date +%s%3N)
    LD_LIBRARY_PATH="${QEMU_LIBDIR}:${LD_LIBRARY_PATH:-}" \
        timeout 10 "$QEMU" \
        -L "$QEMU_SHARE" -no-user-config -nodefaults \
        -machine virt,gic-version=3,its=off -m 128M \
        -display none -monitor none -nic none -no-reboot \
        -serial "file:$log" \
        -global virtio-mmio.force-legacy=false \
        -drive "id=akdisk,if=none,format=raw,file=$disk" \
        -device "virtio-blk-device,drive=akdisk" \
        "$@" \
        -kernel "$out/autokernel-mmu-arm64.elf" </dev/null >"$err" 2>&1
    t1=$(date +%s%3N)
    echo "=== QEMU ARM64 ${mode} ($((t1 - t0)) ms) ==="
    cat "$log"
    grep -q "AUTOKERNEL_MMU_ARM64_PASS alpha_rc=0 rogue_ec=0x0000000000000024 rogue_far=0x0000000020000000 faults_contained=1 wx_rejected=1 upcalls=1 gt_sw=4 " "$log"
    grep -q "blk_w=1 leaked_pages=0 " "$log"
    grep -q "timer_irqs=1 wfi=1 el1_coro=2" "$log"

    # Verify host read-back of VirtIO-MMIO persisted disk witness sector 127!
    /usr/bin/python3 - "$disk" "$mode" <<'PY'
import struct, sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
sec = data[127 * 512 : 128 * 512]
tag = sec[:25]
caller_id, gt_sw, upcall_val, magic = struct.unpack("<4Q", sec[32:64])
assert tag == b"AUTOKERNEL_MMU_P2_DISK_OK", f"bad tag: {tag!r}"
assert (caller_id, gt_sw, upcall_val, magic) == (1, 4, 888, 0xA070C0DE20270002), (
    caller_id, gt_sw, upcall_val, hex(magic)
)
print(f"DISK_WITNESS_VERIFIED mode={sys.argv[2]} sector=127 caller={caller_id} gt_sw={gt_sw} upcall_val={upcall_val} magic={hex(magic)}")
PY
}

run_qemu tcg -accel tcg -cpu cortex-a72
if [[ -r /dev/kvm && -w /dev/kvm ]]; then
    run_qemu kvm -accel kvm -cpu host
else
    echo "KVM not accessible; skipped KVM run"
fi

echo "VERIFY_MMU_ARM64_OK elf=$out/autokernel-mmu-arm64.elf"
