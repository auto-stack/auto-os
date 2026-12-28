#!/usr/bin/env bash
# Boot a K-03B private persistent disk. OpenRC starts the UI before any console input.
set -euo pipefail
umask 077
[[ $# == 3 || ( $# == 4 && "$4" == --bundle ) ]] || { echo 'usage: boot.sh K01 DISK_DIR NEW_RUN [--bundle]' >&2; exit 2; }
o=$(realpath "$1")
disk=$(realpath "$2")
test -r /dev/kvm && test -w /dev/kvm || { echo 'KVM unavailable' >&2; exit 1; }
[[ "$disk" =~ ^/[a-zA-Z0-9_./+-]+$ && -O "$disk" && "$disk" != "$o" ]]
for f in user.qcow2 base.img image.sha256 overlay.sha256; do
    [[ -f "$disk/$f" && ! -L "$disk/$f" && -O "$disk/$f" ]]
done
exec 9<"$disk/user.qcow2"
flock -n 9 || { echo 'disk already in use' >&2; exit 1; }
mkdir "$3"
cd "$3"
mkdir -p esp/EFI/BOOT
fw=$o
if [[ $# == 4 || -e $disk/boot || -e $disk/candidate.json ]]; then
    fw=$disk/boot
    for f in boot/kernel.efi boot/firmware/x64/{code,vars}.fd candidate.json manifest.json; do
        [[ -f "$disk/$f" && "$(realpath "$disk/$f")" == "$disk/$f" ]]
    done
    cp "$disk"/{candidate,manifest}.json .
fi
cp "$fw/kernel.efi" esp/EFI/BOOT/BOOTX64.EFI
cp "$fw/firmware/x64/vars.fd" vars.fd
# The packaged template stays read-only. Pflash writes the per-boot copy.
chmod 0600 vars.fd
q=$o/tools/usr
cat > boot.sha256 <<EOF
139fa3c18ed3f59b9321423a6f68d6f6242919e67bc282c43d6191352e65e838  esp/EFI/BOOT/BOOTX64.EFI
7040790ac50efcce1c14fa10a3a1464d650b1ee43d611b8297d639fc14658299  $fw/firmware/x64/code.fd
5d2ac383371b408398accee7ec27c8c09ea5b74a0de0ceea6513388b15be5d1e  vars.fd
5ed3c1bb3c9b40aa56d736c03e0d4510749d17c73669219e97a92c8bd70ee66b  $q/bin/qemu-system-x86_64
dbdcc219f59d18686a5a4e569206916b6b8d1be188f9adf320251372518d1db3  $q/bin/qemu-img
EOF
sha256sum -c boot.sha256
(cd "$disk"; sha256sum -c image.sha256)
cp "$disk"/{image,overlay}.sha256 .
# A fixed backing path prevents a moved layer from silently using a different image.
lib=$q/lib/x86_64-linux-gnu
LD_LIBRARY_PATH="$lib" QEMU_MODULE_DIR="$lib/qemu" "$q/bin/qemu-img" info --output=json "$disk/user.qcow2" > layer.json
python3 - "$disk" <<'PY'
import json, sys
from pathlib import Path
i = json.loads(Path('layer.json').read_text())
base = Path(sys.argv[1]) / 'base.img'
if (i['format'] != 'qcow2' or i['backing-filename'] != 'base.img'
    or i['backing-filename-format'] != 'raw' or i['virtual-size'] != base.stat().st_size):
    raise SystemExit('disk does not match the private K-03B backing image')
PY
mkfifo console
exec 3<>console
trap 'rm -f console' EXIT
args=(-L "$q/share/qemu" -L "$q/share/seabios" -L "$q/lib/ipxe/qemu"
      -accel kvm -cpu host -machine q35 -m 3G -smp 2 -no-reboot
      -display none -vga none -nic none -monitor none -serial stdio
      -device virtio-gpu-pci,xres=1440,yres=900 -device virtio-tablet-pci -device virtio-keyboard-pci
      -qmp unix:qmp,server=on,wait=off
      -device nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65
      -drive "id=disk0,if=none,format=qcow2,file=$disk/user.qcow2"
      -drive "if=pflash,format=raw,unit=0,readonly=on,file=$fw/firmware/x64/code.fd"
      -drive if=pflash,format=raw,unit=1,file=vars.fd -drive format=raw,file=fat:rw:esp)
printf '%q ' "${args[@]}" > argv
date +%s.%N > started
rc=0
LD_LIBRARY_PATH="$q/lib/x86_64-linux-gnu" QEMU_MODULE_DIR="$q/lib/x86_64-linux-gnu/qemu" \
    "$q/bin/qemu-system-x86_64" "${args[@]}" <&3 >serial.log 2>qemu.log || rc=$?
date +%s.%N > ended
printf '%s\n' "$rc" > exit-code
exit "$rc"
