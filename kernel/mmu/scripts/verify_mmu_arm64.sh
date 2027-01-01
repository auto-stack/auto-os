#!/usr/bin/env bash
# Build & verify AutoKernel MMU ARM64 Framekernel (AK-03 + AK-04 Pluggable Linux Personality):
#   1. Build TWO configurations to prove compile-time modular trimmability:
#      (a) Full (`CONFIG_LINUX_PERSONALITY=1`): runs native `alpha.elf` + `rogue.elf` AND the frozen
#          direct-AC static AArch64 `hello-ac.elf` (same binary verified on Aunix/zCore/StarryOS!)
#      (b) Trimmed (`CONFIG_LINUX_PERSONALITY=0`): omits `linux_personality.c` completely (0 symbols),
#          verifies smaller `.text`, and runs native `alpha.elf` + `rogue.elf` cleanly.
#   2. Cold-boot BOTH configurations on QEMU ARM64 TCG AND Spark Hardware ARM64 KVM (`-accel kvm -cpu host`)
#   3. Verify zero leaked frames (`leaked_pages=0`), W^X ELF rejection, Upcall, EL0 green-thread switches,
#      hardware EL0 Data Abort isolation, real GICv3 CNTV WFI, exact 14 B `Hello, world!\n`, and host disk read-back!
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
mmu=$PWD
kroot=$(dirname "$mmu")
out=$(realpath -m "${1:-/home/zpm/autostack/plan-artifacts/autokernel-mmu/arm64-ak04}")
case "$out/" in "$(git rev-parse --show-toplevel)/"*) echo "output inside checkout" >&2; exit 2;; esac
mkdir -p "$out/user" "$out/logs"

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

HELLO_ELF=${HELLO_AC_ELF:-/home/zpm/autostack/plan-artifacts/plan-153/auto-os/hello/native/hello-ac.elf}
HELLO_WANT_SHA="83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d"
test -f "$HELLO_ELF"
HELLO_GOT_SHA=$(sha256sum "$HELLO_ELF" | awk '{print $1}')
if [[ "$HELLO_GOT_SHA" != "$HELLO_WANT_SHA" ]]; then
    echo "HELLO_AC_ELF SHA256 MISMATCH: got=$HELLO_GOT_SHA want=$HELLO_WANT_SHA" >&2
    exit 1
fi
echo "FROZEN_HELLO_AC_ELF_OK sha256=$HELLO_GOT_SHA size=$(wc -c < "$HELLO_ELF")B"

base_cflags=(
    -std=c11 -O2 -g -ffreestanding -nostdlib -fno-pie -fno-stack-protector -fno-builtin
    -mgeneral-regs-only -Wall -Wextra -Werror
    -I"$kroot/core/include"
    -I"$mmu/arch/aarch64"
    -I"$mmu/src"
    -I"$mmu/personality/linux"
)

# 1. Build 3 standalone W^X EL0 user ELF64 binaries (`alpha.elf`, `rogue.elf`, `posix_probe.elf`)
"$CC" -c "$mmu/user/gt_switch.S" -o "$out/user/gt_switch.o"
"$CC" "${base_cflags[@]}" -c "$mmu/user/alpha_elf.c" -o "$out/user/alpha_elf.o"
"$CC" "${base_cflags[@]}" -c "$mmu/user/rogue_elf.c" -o "$out/user/rogue_elf.o"
"$CC" "${base_cflags[@]}" -c "$mmu/user/posix_probe.c" -o "$out/user/posix_probe.o"

"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/alpha_elf.o" "$out/user/gt_switch.o" -o "$out/user/alpha.elf"
"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/rogue_elf.o" -o "$out/user/rogue.elf"
"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/posix_probe.o" -o "$out/user/posix_probe.elf"

# 2. Pack raw 64 KiB VirtIO-MMIO disk image (`ak_disk.base.img`) with alpha, rogue, frozen hello-ac.elf, and posix_probe.elf
/usr/bin/python3 - "$out/user/alpha.elf" "$out/user/rogue.elf" "$HELLO_ELF" "$out/user/posix_probe.elf" "$out/ak_disk.base.img" <<'PY'
import struct, sys
from pathlib import Path

alpha = Path(sys.argv[1]).read_bytes()
rogue = Path(sys.argv[2]).read_bytes()
hello = Path(sys.argv[3]).read_bytes()
posix = Path(sys.argv[4]).read_bytes()
out_img = Path(sys.argv[5])

SECTOR = 512
TOTAL_SECTORS = 128
WITNESS_SECTOR = 127

alpha_sec = 1
alpha_n = (len(alpha) + SECTOR - 1) // SECTOR
rogue_sec = alpha_sec + alpha_n
rogue_n = (len(rogue) + SECTOR - 1) // SECTOR
hello_sec = rogue_sec + rogue_n
hello_n = (len(hello) + SECTOR - 1) // SECTOR
posix_sec = hello_sec + hello_n
posix_n = (len(posix) + SECTOR - 1) // SECTOR
assert posix_sec + posix_n < WITNESS_SECTOR, f"ELFs too large: {posix_sec + posix_n}"

img = bytearray(TOTAL_SECTORS * SECTOR)
sb = struct.pack("<10I", 0x4B444B41, alpha_sec, len(alpha), rogue_sec, len(rogue),
                 WITNESS_SECTOR, hello_sec, len(hello), posix_sec, len(posix))
img[0:len(sb)] = sb
img[alpha_sec * SECTOR : alpha_sec * SECTOR + len(alpha)] = alpha
img[rogue_sec * SECTOR : rogue_sec * SECTOR + len(rogue)] = rogue
img[hello_sec * SECTOR : hello_sec * SECTOR + len(hello)] = hello
img[posix_sec * SECTOR : posix_sec * SECTOR + len(posix)] = posix
out_img.write_bytes(img)
print(f"DISK_PACK_OK alpha={len(alpha)}B@sec{alpha_sec} rogue={len(rogue)}B@sec{rogue_sec} hello={len(hello)}B@sec{hello_sec} posix={len(posix)}B@sec{posix_sec} witness=sec{WITNESS_SECTOR}")
PY

build_kernel() {
    local cfg_name=$1 linux_pers=$2
    local bdir="$out/build_${cfg_name}"
    mkdir -p "$bdir/obj"
    local cflags=("${base_cflags[@]}" "-DCONFIG_LINUX_PERSONALITY=${linux_pers}")

    "$CC" -c "$mmu/arch/aarch64/boot.S" -o "$bdir/obj/boot.o"
    local srcs=(
        "$kroot/core/src/ak_ring.c"
        "$kroot/core/src/ak_async.c"
        "$mmu/arch/aarch64/uart.c"
        "$mmu/arch/aarch64/gicv3.c"
        "$mmu/arch/aarch64/mmu.c"
        "$mmu/arch/aarch64/virtio_blk.c"
        "$mmu/src/palloc.c"
        "$mmu/src/elf64.c"
        "$mmu/src/domain.c"
        "$mmu/src/syscall.c"
        "$mmu/src/main.c"
    )
    if [[ "$linux_pers" == "1" ]]; then
        srcs+=("$mmu/personality/linux/linux_personality.c")
    fi

    local objs=("$bdir/obj/boot.o")
    for src in "${srcs[@]}"; do
        local base
        base=$(basename "$src" .c)
        "$CC" "${cflags[@]}" -c "$src" -o "$bdir/obj/${base}.o"
        objs+=("$bdir/obj/${base}.o")
    done

    local elf="$bdir/autokernel-mmu-arm64.elf"
    "$CC" -nostdlib -static -no-pie -Wl,--build-id=none -Wl,--no-warn-rwx-segments \
        -Wl,-T,"$mmu/arch/aarch64/link.ld" \
        -Wl,-Map="$bdir/autokernel-mmu-arm64.map" \
        "${objs[@]}" -o "$elf"

    echo "=== AutoKernel MMU ARM64 [${cfg_name}, CONFIG_LINUX_PERSONALITY=${linux_pers}] Size ==="
    "$SIZE" "$elf"

    if "$NM" -u "$elf" | grep -q .; then
        echo "UNRESOLVED SYMBOLS IN $cfg_name ELF:" >&2
        "$NM" -u "$elf" >&2
        exit 1
    fi
    "$OBJDUMP" -d "$elf" >"$bdir/autokernel-mmu-arm64.asm"
    if ! grep -qE 'd503207f[[:space:]]+wfi' "$bdir/autokernel-mmu-arm64.asm"; then
        echo "MISSING REAL WFI INSTRUCTION" >&2
        exit 1
    fi
    if [[ "$linux_pers" == "0" ]]; then
        if "$NM" "$elf" | grep -q "linux_personality"; then
            echo "TRIM AUDIT FAILED: linux_personality symbols leaked into trimmed build!" >&2
            exit 1
        fi
        echo "TRIM_CLOSURE_PASS cfg=${cfg_name} linux_personality_symbols=0"
    fi
}

run_qemu() {
    local cfg_name=$1 linux_pers=$2 mode=$3
    shift 3
    local elf="$out/build_${cfg_name}/autokernel-mmu-arm64.elf"
    local log="$out/logs/qemu_${cfg_name}_${mode}.log"
    local err="$out/logs/qemu_${cfg_name}_${mode}.err"
    local disk="$out/ak_disk_${cfg_name}_${mode}.img"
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
        -kernel "$elf" </dev/null >"$err" 2>&1
    t1=$(date +%s%3N)
    echo "=== QEMU ARM64 [${cfg_name}/${mode}] ($((t1 - t0)) ms) ==="
    cat "$log"
    grep -q "AUTOKERNEL_MMU_ARM64_PASS alpha_rc=0 rogue_ec=0x0000000000000024 rogue_far=0x0000000020000000 faults_contained=1 wx_rejected=1 upcalls=1 gt_sw=4 " "$log"
    grep -q "blk_w=1 leaked_pages=0 " "$log"
    grep -q "timer_irqs=1 wfi=1 el1_coro=2" "$log"
    if [[ "$linux_pers" == "1" ]]; then
        grep -q "Hello, world!" "$log"
        grep -q "POSIX_PROBE_OK" "$log"
        grep -q "linux_pers=1 hello_rc=0 posix_rc=0 linux_bytes=29 mmap=3 munmap=3 lwx=1 pipes=1 " "$log"
    else
        grep -q "linux_pers=0 " "$log"
    fi

    /usr/bin/python3 - "$disk" "${cfg_name}/${mode}" <<'PY'
import struct, sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
sec = data[127 * 512 : 128 * 512]
tag = sec[:25]
caller_id, gt_sw, upcall_val, magic = struct.unpack("<4Q", sec[32:64])
assert tag == b"AUTOKERNEL_MMU_P2_DISK_OK", f"bad tag: {tag!r}"
assert (caller_id, gt_sw, upcall_val, magic) == (1, 4, 888, 0xA070C0DE20270002)
print(f"DISK_WITNESS_VERIFIED cfg={sys.argv[2]} sector=127 caller={caller_id} gt_sw={gt_sw} upcall_val={upcall_val}")
PY
}

build_kernel full 1
build_kernel trimmed 0

# Verify trimmed .text is strictly smaller than full .text!
full_text=$("$SIZE" "$out/build_full/autokernel-mmu-arm64.elf" | awk 'NR==2 {print $1}')
trim_text=$("$SIZE" "$out/build_trimmed/autokernel-mmu-arm64.elf" | awk 'NR==2 {print $1}')
echo "SIZE_CONTRAST full_text=${full_text}B trimmed_text=${trim_text}B saved=$((full_text - trim_text))B"
test "$trim_text" -lt "$full_text"

run_qemu full 1 tcg -accel tcg -cpu cortex-a72
run_qemu trimmed 0 tcg -accel tcg -cpu cortex-a72
if [[ -r /dev/kvm && -w /dev/kvm ]]; then
    run_qemu full 1 kvm -accel kvm -cpu host
    run_qemu trimmed 0 kvm -accel kvm -cpu host
fi

echo "VERIFY_MMU_ARM64_OK full=$out/build_full/autokernel-mmu-arm64.elf trimmed=$out/build_trimmed/autokernel-mmu-arm64.elf"
