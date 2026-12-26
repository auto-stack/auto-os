#!/usr/bin/env python3
"""Boot a disposable Alpine copy with the same built StarryOS EFI image."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import threading

NATIVE = "11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kernel", "ovmf", "rootfs", "elf", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--kvm", action="store_true")
    args = parser.parse_args()
    if hashlib.sha256(args.elf.read_bytes()).hexdigest() != NATIVE:
        parser.error("unexpected AC ELF")
    out = args.output.resolve()
    out.mkdir(mode=0o700)
    esp = out / "esp/EFI/BOOT"
    esp.mkdir(parents=True)
    shutil.copyfile(args.kernel, esp / "BOOTX64.EFI")
    shutil.copyfile(args.ovmf / "vars.fd", out / "vars.fd")
    shutil.copyfile(args.rootfs, out / "root.img")
    for source in (args.elf, Path(__file__).parent / "autoos-counter/native.sh"):
        dest = out / source.name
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
           "-device", "nvme,drive=disk0,serial=tgoskits,max_ioqpairs=64,msix_qsize=65",
           "-drive", "id=disk0,if=none,format=raw,file=root.img",
           "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={(args.ovmf / 'code.fd').resolve()}",
           "-drive", "if=pflash,format=raw,unit=1,file=vars.fd",
           "-drive", "format=raw,file=fat:rw:esp"]
    with (out / "serial.log").open("wb") as log, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=out) as vm:
        timer = threading.Timer(180, vm.kill)
        timer.start()
        data = bytearray()
        sent = False
        try:
            while chunk := vm.stdout.read1(4096):
                log.write(chunk)
                log.flush()
                data.extend(chunk)
                if not sent and b"root@starry:" in data:
                    vm.stdin.write(b"uname -a; sha256sum /hello-ac.elf; sh /native.sh /hello-ac.elf\r")
                    vm.stdin.flush()
                    sent = True
                if b"OS125_NATIVE_PASS" in data or b"OS125_NATIVE_FAIL" in data:
                    break
        finally:
            timer.cancel()
            if vm.poll() is None:
                vm.terminate()
        if not sent or NATIVE.encode() not in data or b"OS125_NATIVE_PASS" not in data:
            raise SystemExit(f"native boot failed, see {log.name}")
        print(f"native passed, see {log.name}")


if __name__ == "__main__":
    main()
