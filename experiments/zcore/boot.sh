#!/usr/bin/env bash
# Run one already-built bare-metal Linux guest. A QEMU exit is not a verdict.
set -euo pipefail
: "${Z:?zCore checkout}" "${KERNEL:?zCore ELF}" "${IMAGE:?SFS image}"
out=${1:?unused absolute output directory}
init=${2:?guest ROOTPROC path, with optional ?arg}
run=${out##*/}
[[ $run =~ ^[a-zA-Z0-9._-]+$ ]]
[[ $out == /* && $init =~ ^/[a-zA-Z0-9_/.?=+-]+$ && $out != *,* ]]
[[ $(git -C "$Z" rev-parse HEAD) == 8de51f4ee053bcaaf435897febf648bcb4d45479 ]]
[[ $(git -C "$Z/rboot" rev-parse HEAD) == bf91bac237c76ecb1fa766090f893dbaf15f73a3 ]]
boot=${RBOOT_EFI:-$Z/rboot/target/x86_64-unknown-uefi/debug/rboot.efi}
mkdir -m 700 "$out"
esp=$out/esp/EFI
mkdir -p "$esp/Boot" "$esp/zCore"
cp "$boot" "$esp/Boot/BootX64.efi"
cp "$KERNEL" "$esp/zCore/zcore.elf"
cp --sparse=always "$IMAGE" "$esp/zCore/x86_64.img"
sed -e 's|^initramfs=.*|initramfs=\\EFI\\zCore\\x86_64.img|' \
    -e "s|^cmdline=.*|cmdline=LOG=${LOG:-info}:OS127_RUN=$run:ROOTPROC=$init|" \
    "$Z/zCore/rboot.conf" > "$esp/Boot/rboot.conf"
cp "$esp/Boot/rboot.conf" "$out/"
# Hash the private copies once before boot. Keep the post-run verification
# independent: the checkers re-read the ESP and the caller supplies its pins.
: "${KERNEL_SHA256:?expected ELF hash}" "${IMAGE_SHA256:?expected SFS hash}"
[[ $KERNEL_SHA256 =~ ^[0-9a-f]{64}$ && $IMAGE_SHA256 =~ ^[0-9a-f]{64}$ ]]
(
    cd "$out"
    python3 - "$KERNEL_SHA256" "$IMAGE_SHA256" \
        "${EFI_SHA256:-3fe3af6fc20513321dddfcbf22c66f57c40d1b29c1ee2baeba280a887971eb88}" \
        "$Z/rboot/OVMF.fd" <<'PY_HASH' >boot.sha256
import hashlib
import sys

kernel, image, efi, firmware = sys.argv[1:]
for name, expected in [
    ("esp/EFI/Boot/BootX64.efi", efi),
    ("esp/EFI/Boot/rboot.conf", None),
    ("esp/EFI/zCore/x86_64.img", image),
    ("esp/EFI/zCore/zcore.elf", kernel),
    (firmware, "e411ef46168de96e67d702e5c58c8c0425123947e94b5bef27ecd9ff58da9895"),
]:
    digest = hashlib.sha256()
    with open(name, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    print(digest.hexdigest(), name, sep="  ")
    if expected is not None and digest.hexdigest() != expected:
        sys.exit("SHA256 mismatch: " + name)
PY_HASH
)
git -C "$Z" diff --binary HEAD >"$out/kernel.patch"
git -C "$Z" rev-parse HEAD > "$out/revision"
cpu=(-cpu Haswell,+smap,-check,+fsgsbase)
if [[ ${KVM:-0} == 1 ]]; then cpu=(-accel kvm -cpu host,migratable=no,+invtsc); fi
display=()
if [[ ${GRAPHIC:-off} == on ]]; then
    display=(-vga virtio)
    if [[ ${INPUT:-virtio} == virtio ]]; then
        display+=(-device virtio-keyboard-pci -device virtio-tablet-pci)
    else
        [[ $INPUT == ps2 ]]
    fi
    display+=(-qmp "unix:$out/qmp,server=on,wait=off")
fi
argv=(qemu-system-x86_64 -machine q35 "${cpu[@]}" -smp 1 -m "${RAM:-1G}" -no-reboot
    -display none -monitor none -nic none "${display[@]}"
    -serial "file:$out/serial.log" -serial "file:$out/serial2.log"
    -debugcon "file:$out/kernel.log"
    -drive "format=raw,if=pflash,readonly=on,file=$Z/rboot/OVMF.fd"
    -drive "if=virtio,format=raw,readonly=on,file=fat:$out/esp")
printf '%q ' "${argv[@]}" >"$out/qemu.argv"
printf '\n' >>"$out/qemu.argv"
date -u +%FT%T.%NZ >"$out/start"
rc=0
timeout -k 3 "${LIMIT:-60}" "${argv[@]}" >"$out/qemu.log" 2>&1 || rc=$?
date -u +%FT%T.%NZ >"$out/stop"
echo "$rc" >"$out/qemu.rc"
exit "$rc"
