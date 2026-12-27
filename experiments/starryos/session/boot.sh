#!/usr/bin/env bash
# Private KVM boot for an interactive session. Send commands to ./console.
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo 'usage: boot.sh K01 DISK_DIR NEW_RUN' >&2; exit 2; }
o=$(realpath "$1")
disk=$(realpath "$2")
test -r /dev/kvm && test -w /dev/kvm || { echo 'KVM unavailable' >&2; exit 1; }
mkdir "$3"
cd "$3"
mkdir -p esp/EFI/BOOT
cp "$o/kernel.efi" esp/EFI/BOOT/BOOTX64.EFI
cp "$o/firmware/x64/vars.fd" vars.fd
q=$o/tools/usr
cat > boot.sha256 <<EOF
139fa3c18ed3f59b9321423a6f68d6f6242919e67bc282c43d6191352e65e838  esp/EFI/BOOT/BOOTX64.EFI
7040790ac50efcce1c14fa10a3a1464d650b1ee43d611b8297d639fc14658299  $o/firmware/x64/code.fd
5d2ac383371b408398accee7ec27c8c09ea5b74a0de0ceea6513388b15be5d1e  vars.fd
5ed3c1bb3c9b40aa56d736c03e0d4510749d17c73669219e97a92c8bd70ee66b  $q/bin/qemu-system-x86_64
EOF
sha256sum -c boot.sha256
(cd "$disk"; sha256sum -c image.sha256)
cp "$disk"/{image,overlay}.sha256 .
mkfifo console
exec 3<>console
trap 'rm -f console' EXIT
args=(-L "$q/share/qemu" -L "$q/share/seabios" -L "$q/lib/ipxe/qemu"
      -accel kvm -cpu host -machine q35 -m 3G -smp 2 -no-reboot
      -display none -vga none -nic none -monitor none -serial stdio
      -device virtio-gpu-pci,xres=1024,yres=768 -device virtio-tablet-pci -device virtio-keyboard-pci
      -qmp unix:qmp,server=on,wait=off
      -device nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65
      -drive "id=disk0,if=none,format=raw,file=$disk/session.img,snapshot=on"
      -drive "if=pflash,format=raw,unit=0,readonly=on,file=$o/firmware/x64/code.fd"
      -drive if=pflash,format=raw,unit=1,file=vars.fd -drive format=raw,file=fat:rw:esp)
printf '%q ' "${args[@]}" > argv
date +%s.%N > started
LD_LIBRARY_PATH="$q/lib/x86_64-linux-gnu" QEMU_MODULE_DIR="$q/lib/x86_64-linux-gnu/qemu" \
    "$q/bin/qemu-system-x86_64" "${args[@]}" <&3 >serial.log 2>qemu.log
date +%s.%N > ended
