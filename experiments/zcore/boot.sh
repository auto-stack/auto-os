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
( cd "$out" && sha256sum esp/EFI/{Boot,zCore}/* "$Z/rboot/OVMF.fd" > boot.sha256 )
# Take the expected digests from the completed preparation step, never from
# the files passed to this invocation. Verify the actual private boot copies.
: "${KERNEL_SHA256:?expected ELF hash}" "${IMAGE_SHA256:?expected SFS hash}"
[[ $KERNEL_SHA256 =~ ^[0-9a-f]{64}$ && $IMAGE_SHA256 =~ ^[0-9a-f]{64}$ ]]
(
    cd "$out"
    sha256sum --quiet -c - <<EOF
$KERNEL_SHA256  esp/EFI/zCore/zcore.elf
$IMAGE_SHA256  esp/EFI/zCore/x86_64.img
${EFI_SHA256:-3fe3af6fc20513321dddfcbf22c66f57c40d1b29c1ee2baeba280a887971eb88}  esp/EFI/Boot/BootX64.efi
e411ef46168de96e67d702e5c58c8c0425123947e94b5bef27ecd9ff58da9895  $Z/rboot/OVMF.fd
EOF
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
