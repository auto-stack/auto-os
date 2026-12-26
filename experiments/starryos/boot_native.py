#!/usr/bin/env python3
"""Boot a disposable Alpine copy with the same built StarryOS EFI image."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from check_results import NATIVE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kernel", "ovmf", "rootfs", "elf", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--kvm", action="store_true")
    args = parser.parse_args()
    if hashlib.sha256(args.elf.read_bytes()).hexdigest() != NATIVE:
        parser.error("unexpected AC ELF")
    init = subprocess.run(["debugfs", "-R", "cat /etc/inittab", args.rootfs],
                          check=True, capture_output=True)
    if b"::respawn:-/usr/libexec/starry/console" not in init.stdout.splitlines():
        parser.error("use the TGOSKits-prepared Alpine disk with the StarryOS console")
    out = args.output.resolve()
    out.mkdir(mode=0o700)
    esp = out / "esp/EFI/BOOT"
    esp.mkdir(parents=True)
    shutil.copyfile(args.kernel, esp / "BOOTX64.EFI")
    shutil.copyfile(args.ovmf / "vars.fd", out / "vars.fd")
    shutil.copyfile(args.rootfs, out / "root.img")
    for source, name in ((args.elf, "hello-ac.elf"),
                         (Path(__file__).parent / "autoos-counter/native.sh", "native.sh")):
        dest = out / name
        shutil.copyfile(source, dest)
        dest.chmod(0o755)
        subprocess.run(["debugfs", "-w", "-R", f"write {dest.name} /{dest.name}", "root.img"],
                       cwd=out, check=True)
    cpu = ["-accel", "kvm", "-cpu", "host"] if args.kvm else ["-accel", "tcg", "-cpu", "max"]
    # Match the graphics case's hardware even on the native-only disk.
    # The legacy pc chipset lacks the ACPI MCFG table needed by rdrive.
    cmd = ["qemu-system-x86_64", *cpu, "-machine", "q35", "-m", "3G", "-smp", "2",
           "-display", "none", "-vga", "none", "-nic", "none",
           "-device", "virtio-gpu-pci,xres=1024,yres=768",
           "-device", "virtio-tablet-pci", "-device", "virtio-keyboard-pci",
           "-serial", "stdio", "-monitor", "none", "-no-reboot",
           "-qmp", "unix:qmp,server=on,wait=off",
           "-device", "nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65",
           "-drive", "id=disk0,if=none,format=raw,file=root.img",
           "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={(args.ovmf / 'code.fd').resolve()}",
           "-drive", "if=pflash,format=raw,unit=1,file=vars.fd",
           "-drive", "format=raw,file=fat:rw:esp"]
    # Leave the console available for independent commands after boot.
    print(f"Wait for the root prompt in {out / 'serial.log'}", flush=True)
    console = out / "console.in"
    os.mkfifo(console, 0o600)
    try:
        with console.open("r+b", buffering=0) as uart, (out / "serial.log").open("xb") as log:
            subprocess.run(cmd, cwd=out, stdin=uart, stdout=log, check=True, timeout=300)
    finally:
        console.unlink()


if __name__ == "__main__":
    main()
