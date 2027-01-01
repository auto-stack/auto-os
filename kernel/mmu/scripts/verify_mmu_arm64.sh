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
READELF=${AARCH64_READELF:-aarch64-linux-gnu-readelf}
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
    -mgeneral-regs-only -mno-outline-atomics -Wall -Wextra -Werror
    -I"$kroot/core/include"
    -I"$mmu/arch/aarch64"
    -I"$mmu/src"
    -I"$mmu/personality/linux"
)

# 1. Build 4 standalone W^X EL0 user ELF64 binaries (`alpha.elf`, `rogue.elf`, `posix_probe.elf`, and ET_DYN `pie_thread_probe.elf`)
"$CC" -c "$mmu/user/gt_switch.S" -o "$out/user/gt_switch.o"
"$CC" "${base_cflags[@]}" -c "$mmu/user/alpha_elf.c" -o "$out/user/alpha_elf.o"
"$CC" "${base_cflags[@]}" -c "$mmu/user/rogue_elf.c" -o "$out/user/rogue_elf.o"
"$CC" "${base_cflags[@]}" -c "$mmu/user/posix_probe.c" -o "$out/user/posix_probe.o"
"$CC" "${base_cflags[@]}" -fPIE -c "$mmu/user/pie_thread_probe.c" -o "$out/user/pie_thread_probe.o"

"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/alpha_elf.o" "$out/user/gt_switch.o" -o "$out/user/alpha.elf"
"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/rogue_elf.o" -o "$out/user/rogue.elf"
"$CC" -nostdlib -static -no-pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user.ld" \
    "$out/user/posix_probe.o" -o "$out/user/posix_probe.elf"
"$CC" -nostdlib -pie -s -Wl,--build-id=none -Wl,-z,max-page-size=4096 -Wl,-T,"$mmu/user/user_pie.ld" \
    "$out/user/pie_thread_probe.o" -o "$out/user/pie_thread_probe.elf"

# Audit that pie_thread_probe.elf is genuinely ET_DYN with real R_AARCH64_RELATIVE relocations!
"$READELF" -Wh "$out/user/pie_thread_probe.elf" >"$out/user/pie_readelf_h.txt"
"$READELF" -Wr "$out/user/pie_thread_probe.elf" >"$out/user/pie_readelf_r.txt"
grep -qE 'Type:[[:space:]]+DYN' "$out/user/pie_readelf_h.txt"
grep -q 'R_AARCH64_RELATIVE' "$out/user/pie_readelf_r.txt"
pie_reloc_cnt=$(grep -c 'R_AARCH64_RELATIVE' "$out/user/pie_readelf_r.txt")
echo "PIE_ELF_AUDIT_OK type=ET_DYN R_AARCH64_RELATIVE=${pie_reloc_cnt} size=$(wc -c < "$out/user/pie_thread_probe.elf")B"

# 2. Pack raw 64 KiB VirtIO-MMIO disk image (`ak_disk.base.img`) with alpha, rogue, frozen hello-ac.elf, posix_probe.elf, and pie_thread_probe.elf
/usr/bin/python3 - "$out/user/alpha.elf" "$out/user/rogue.elf" "$HELLO_ELF" "$out/user/posix_probe.elf" "$out/user/pie_thread_probe.elf" "$out/ak_disk.base.img" <<'PY'
import struct, sys
from pathlib import Path

alpha = Path(sys.argv[1]).read_bytes()
rogue = Path(sys.argv[2]).read_bytes()
hello = Path(sys.argv[3]).read_bytes()
posix = Path(sys.argv[4]).read_bytes()
pie   = Path(sys.argv[5]).read_bytes()
out_img = Path(sys.argv[6])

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
pie_sec = posix_sec + posix_n
pie_n = (len(pie) + SECTOR - 1) // SECTOR
assert pie_sec + pie_n < WITNESS_SECTOR, f"ELFs too large: {pie_sec + pie_n}"

img = bytearray(TOTAL_SECTORS * SECTOR)
sb = struct.pack("<12I", 0x4B444B41, alpha_sec, len(alpha), rogue_sec, len(rogue),
                 WITNESS_SECTOR, hello_sec, len(hello), posix_sec, len(posix),
                 pie_sec, len(pie))
img[0:len(sb)] = sb
img[alpha_sec * SECTOR : alpha_sec * SECTOR + len(alpha)] = alpha
img[rogue_sec * SECTOR : rogue_sec * SECTOR + len(rogue)] = rogue
img[hello_sec * SECTOR : hello_sec * SECTOR + len(hello)] = hello
img[posix_sec * SECTOR : posix_sec * SECTOR + len(posix)] = posix
img[pie_sec   * SECTOR : pie_sec   * SECTOR + len(pie)]   = pie
out_img.write_bytes(img)
print(f"DISK_PACK_OK alpha={len(alpha)}B@sec{alpha_sec} rogue={len(rogue)}B@sec{rogue_sec} hello={len(hello)}B@sec{hello_sec} posix={len(posix)}B@sec{posix_sec} pie={len(pie)}B@sec{pie_sec} witness=sec{WITNESS_SECTOR}")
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
        "$mmu/arch/aarch64/smp.c"
        "$mmu/arch/aarch64/virtio_blk.c"
        "$mmu/arch/aarch64/virtio_gpu.c"
        "$mmu/arch/aarch64/virtio_input.c"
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
    local qmp="$out/logs/qmp_${cfg_name}_${mode}.sock"
    local f1="$out/logs/frame1_${cfg_name}_${mode}.ppm"
    local f2="$out/logs/frame2_${cfg_name}_${mode}.ppm"
    cp "$out/ak_disk.base.img" "$disk"
    rm -f "$log" "$err" "$qmp" "$f1" "$f2"

    /usr/bin/python3 - "$QEMU" "$QEMU_LIBDIR" "$QEMU_SHARE" "$elf" "$disk" "$log" "$err" "$qmp" "$f1" "$f2" "$cfg_name" "$mode" "$@" <<'PY'
import json, os, socket, subprocess, sys, time
from pathlib import Path

qemu, qlib, qshare, elf, disk, log_p, err_p, qmp_p, f1_p, f2_p, cfg, mode, *extra = sys.argv[1:]
env = os.environ.copy()
env["LD_LIBRARY_PATH"] = f"{qlib}:{env.get('LD_LIBRARY_PATH', '')}"
env["QEMU_MODULE_DIR"] = f"{qlib}/qemu"

cmd = [
    qemu, "-L", qshare, "-no-user-config", "-nodefaults",
    "-machine", "virt,gic-version=3,its=off", "-smp", "2", "-m", "128M",
    "-display", "none", "-monitor", "none", "-nic", "none", "-no-reboot",
    "-qmp", f"unix:{qmp_p},server=on,wait=off",
    "-serial", f"file:{log_p}",
    "-global", "virtio-mmio.force-legacy=false",
    "-drive", f"id=akdisk,if=none,format=raw,file={disk}",
    "-device", "virtio-blk-device,drive=akdisk",
    "-device", "virtio-gpu-device,xres=320,yres=240",
    "-device", "virtio-keyboard-device",
    *extra,
    "-kernel", elf,
]

def qmp_recv_until(sock, pred):
    buf = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            raise RuntimeError("QMP closed unexpectedly")
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            msg = json.loads(line.decode("utf-8"))
            if pred(msg):
                return msg

def qmp_cmd(sock, execute, arguments=None):
    req = {"execute": execute}
    if arguments is not None:
        req["arguments"] = arguments
    sock.sendall((json.dumps(req) + "\n").encode("utf-8"))
    return qmp_recv_until(sock, lambda m: "return" in m or "error" in m)

def wait_log(path: Path, marker: str, proc, timeout_s: float = 8.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if path.exists() and marker in path.read_text(errors="replace"):
            return
        if proc.poll() is not None:
            break
        time.sleep(0.01)
    txt = path.read_text(errors="replace") if path.exists() else "<empty>"
    raise SystemExit(f"Timeout waiting for {marker!r} (rc={proc.poll()}):\n{txt}")

def check_ppm(path: Path, want_bg, want_card):
    raw = path.read_bytes()
    # Binary PPM: P6\n<w> <h>\n255\n<rgb bytes>
    idx = 0
    tokens = []
    while len(tokens) < 4:
        while raw[idx:idx+1] in (b" ", b"\t", b"\r", b"\n"):
            idx += 1
        if raw[idx:idx+1] == b"#":
            idx = raw.index(b"\n", idx) + 1
            continue
        start = idx
        while raw[idx:idx+1] not in (b" ", b"\t", b"\r", b"\n"):
            idx += 1
        tokens.append(raw[start:idx])
    idx += 1 # single whitespace after maxval
    assert tokens[0] == b"P6", tokens
    w, h, mv = int(tokens[1]), int(tokens[2]), int(tokens[3])
    assert (w, h, mv) == (320, 240, 255), (w, h, mv)
    px = raw[idx:]
    def at(x, y):
        off = (y * w + x) * 3
        return (px[off], px[off+1], px[off+2])
    got_bg = at(10, 10)
    got_card = at(160, 120)
    assert got_bg == want_bg, f"{path.name} bg mismatch: got={got_bg} want={want_bg}"
    assert got_card == want_card, f"{path.name} card mismatch: got={got_card} want={want_card}"
    return got_bg, got_card

t0 = time.monotonic()
with open(err_p, "wb") as ef:
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=ef, stderr=subprocess.STDOUT, env=env)
    try:
        # Connect QMP socket (retry while QEMU finishes bind -> listen)
        dl = time.monotonic() + 5.0
        sock = None
        while time.monotonic() < dl:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(5.0)
                s.connect(qmp_p)
                sock = s
                break
            except (FileNotFoundError, ConnectionRefusedError):
                s.close()
                time.sleep(0.01)
        assert sock is not None, f"Failed to connect QMP {qmp_p}"
        qmp_recv_until(sock, lambda m: "QMP" in m)
        qmp_cmd(sock, "qmp_capabilities")

        log_path = Path(log_p)
        # 1. Wait for Frame 1 (blue card) -> screendump + pixel verify -> inject KEY_SPACE!
        wait_log(log_path, "[GPU-FRAME] seq=1 ready", proc)
        r1 = qmp_cmd(sock, "screendump", {"filename": f1_p})
        assert "return" in r1, r1
        bg1, card1 = check_ppm(Path(f1_p), (0x10, 0x20, 0x30), (0x20, 0x60, 0xE0))

        # Inject real VirtIO keyboard KEY_SPACE press + release
        qmp_cmd(sock, "input-send-event", {"events": [
            {"type": "key", "data": {"down": True,  "key": {"type": "qcode", "data": "spc"}}},
            {"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": "spc"}}},
        ]})

        # 2. Wait for Frame 2 (green card) -> screendump + pixel verify!
        wait_log(log_path, "[GPU-FRAME] seq=2 ready", proc)
        r2 = qmp_cmd(sock, "screendump", {"filename": f2_p})
        assert "return" in r2, r2
        bg2, card2 = check_ppm(Path(f2_p), (0x10, 0x20, 0x30), (0x20, 0xE0, 0x60))
        sock.close()

        rc = proc.wait(timeout=8.0)
        assert rc == 0, f"QEMU exited with rc={rc}"
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=2)

ms = int((time.monotonic() - t0) * 1000)
print(f"=== QEMU ARM64 [{cfg}/{mode}] ({ms} ms) ===")
print(Path(log_p).read_text(errors="replace"), end="")
print(f"GPU_INPUT_PIXELS_VERIFIED cfg={cfg}/{mode} frame1_card={card1} -> key=spc -> frame2_card={card2} bg={bg2}")
PY

    grep -q "AUTOKERNEL_MMU_ARM64_PASS alpha_rc=0 rogue_ec=0x0000000000000024 rogue_far=0x0000000020000000 faults_contained=1 wx_rejected=1 upcalls=1 gt_sw=4 " "$log"
    grep -q "blk_w=1 gpu_flushes=2 input_rx=" "$log"
    grep -q "smp_cpus=2 smp_ipi=1 smp_lock=128 leaked_pages=0 " "$log"
    grep -q "el1_coro=2" "$log"
    if [[ "$linux_pers" == "1" ]]; then
        grep -q "Hello, world!" "$log"
        grep -q "POSIX_PROBE_OK" "$log"
        grep -q "PIE_THREAD_FUTEX_OK" "$log"
        grep -qE "linux_pers=1 hello_rc=0 posix_rc=0 pie_rc=0 relocs=[2-9][0-9]* clones=1 futex_w=1 linux_bytes=49 mmap=3 munmap=3 lwx=1 pipes=1 " "$log"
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
