#!/usr/bin/env python3
"""PLAN-127 V-02. Verify one boot.sh evidence bundle without starting a guest."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import shlex
import sys

REVISION = "8de51f4ee053bcaaf435897febf648bcb4d45479"
OVMF = "e411ef46168de96e67d702e5c58c8c0425123947e94b5bef27ecd9ff58da9895"
RBOOT = "3fe3af6fc20513321dddfcbf22c66f57c40d1b29c1ee2baeba280a887971eb88"
KERNEL = "esp/EFI/zCore/zcore.elf"
IMAGE = "esp/EFI/zCore/x86_64.img"
CONFIG = "esp/EFI/Boot/rboot.conf"
EFI = "esp/EFI/Boot/BootX64.efi"
STDOUT = b"Hello, world!\n".hex()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def once(text, token):
    require(text.count(token) == 1, f"missing or repeated {token!r}")
    return text.index(token)


def ordered(text, *tokens):
    positions = [once(text, token) for token in tokens]
    require(positions == sorted(positions), f"event order near {tokens[0]!r}")


def check_argv(text, run, input_device="virtio"):
    # The bundle can be copied. All original VM paths must still identify
    # exactly the same absolute run directory and its ESP.
    require(len(text.splitlines()) == 1, "multiple QEMU commands")
    argv = shlex.split(text)
    out = PurePosixPath(argv[argv.index("-serial") + 1].removeprefix("file:")).parent
    require(out.is_absolute() and out.name == run and ".." not in out.parts, "QEMU run path")
    firmware = argv[argv.index("-drive") + 1].split("file=")[-1]
    require(firmware.startswith("/") and firmware.endswith("/rboot/OVMF.fd"), "QEMU firmware")
    cpu = (["-accel", "kvm", "-cpu", "host,migratable=no,+invtsc"]
           if "-accel" in argv else ["-cpu", "Haswell,+smap,-check,+fsgsbase"])
    ram = argv[argv.index("-m") + 1]
    require(re.fullmatch(r"[1-9]\d*[MG]?", ram), "QEMU memory")
    graphics = []
    if "-vga" in argv:
        require(input_device in {"virtio", "ps2"}, "unknown input device")
        graphics = ["-vga", "virtio"]
        if input_device == "virtio":
            graphics.extend(["-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci"])
        graphics.extend(["-qmp", f"unix:{out}/qmp,server=on,wait=off"])
    else:
        require(input_device != "ps2", "missing guest display")
    require(argv == [
        "qemu-system-x86_64", "-machine", "q35", *cpu, "-smp", "1", "-m", ram,
        "-no-reboot", "-display", "none", "-monitor", "none", "-nic", "none", *graphics,
        "-serial", f"file:{out}/serial.log", "-serial", f"file:{out}/serial2.log",
        "-debugcon", f"file:{out}/kernel.log",
        "-drive", f"format=raw,if=pflash,readonly=on,file={firmware}",
        "-drive", f"if=virtio,format=raw,readonly=on,file=fat:{out}/esp",
    ], "QEMU invocation differs from boot.sh")
    return firmware


def check_boot(root, cmd, kernel_sha, image_sha, efi_sha=RBOOT, *, log="info", input_device="virtio"):
    require(log in {"info", "warn", "error"} and cmd.startswith(f"LOG={log}:"), "boot log level")
    require((root / "revision").read_bytes() == (REVISION + "\n").encode(), "revision")
    require((root / "qemu.rc").read_bytes() == b"0\n", "QEMU status")
    firmware = check_argv((root / "qemu.argv").read_text(), root.name, input_device)
    hashes = {}
    for row in (root / "boot.sha256").read_text().splitlines():
        sha, name = row.split("  ", 1)
        require(re.fullmatch("[0-9a-f]{64}", sha) and name not in hashes, "invalid boot manifest")
        hashes[name] = sha
    require(set(hashes) == {EFI, CONFIG, KERNEL, IMAGE, firmware}, "boot manifest files")
    require(hashes[KERNEL] == kernel_sha and hashes[IMAGE] == image_sha, "kernel or image hash")
    require(hashes[EFI] == efi_sha, "rboot hash")
    require(hashes[firmware] == OVMF, "OVMF hash")
    conf = root / "rboot.conf"
    require(hashes[CONFIG] == digest(conf), "rboot.conf hash")
    settings = [line for line in conf.read_text().splitlines() if line and not line.startswith("#")]
    require(settings == [
        "physical_memory_offset=0xFFFF800000000000", r"kernel_path=\EFI\zCore\zcore.elf",
        "resolution=800x600", r"initramfs=\EFI\zCore\x86_64.img", "cmdline=" + cmd,
    ], "rboot configuration or run ID")
    # Archived text-only evidence binds the two caller-supplied digests to
    # the manifest. With a retained ESP verify the actual bytes as well.
    if (root / "esp").exists():
        for name in (EFI, CONFIG, KERNEL, IMAGE):
            require(digest(root / name) == hashes[name], f"ESP hash mismatch for {name}")
        return "verified"
    return "manifest-only"


def check_serial(serial, cmd):
    once(serial, "OS127_RUN=")
    once(serial, "OS127_NATIVE")
    ordered(serial, "BdsDxe: starting Boot", "bootloader is running",
            r"opening file: \EFI\Boot\rboot.conf", f'cmdline: "{cmd}",',
            r"opening file: \EFI\zCore\zcore.elf", r"opening file: \EFI\zCore\x86_64.img",
            "mapping ELF", "exit boot services", "OS127_NATIVE pid=")
    match = re.fullmatch(
        r"\nOS127_NATIVE pid=([1-9]\d*) wait_status=0 rc=0 signal=0 stdout_hex="
        + STDOUT + r" stderr_hex= matched=1\n",
        serial.split("exit boot services", 1)[1])
    require(match, "native status, signal, stdout, stderr or duplicate guest output")
    return match[1]


def check_kernel(log, cmd, child):
    once(log, "OS127_RUN=")
    once(log, "Run Linux process:")
    once(log, "execve:")
    once(log, "wait4:")
    once(log, 'exited with code')
    fork = re.findall(r"linux_syscall::task\] fork: (\d+) -> (\d+)$", log, re.M)
    require(len(fork) == 1 and fork[0][1] == child and fork[0][0] != child, "fork PID")
    parent = fork[0][0]
    ordered(log, "zcore] Boot options: BootOptions {", f'cmdline: "{cmd}",',
            'root_proc: "/bin/supervise",', "zcore::fs] Opening the rootfs...",
            'zcore_loader::linux] Run Linux process: args=["/bin/supervise"],',
            "zcore::utils] executor run!", 'openat: dir_fd=FileDesc(-100), path="/tmp/os127.out"',
            'openat: dir_fd=FileDesc(-100), path="/tmp/os127.err"', f"fork: {parent} -> {child}\n",
            "dup2: from FileDesc(3) to FileDesc(1)\n", "dup2: from FileDesc(4) to FileDesc(2)\n",
            'execve: path: "/bin/hello-ac.elf",', "write: fd=FileDesc(1), base=0x2023d8, len=0xe\n",
            "Received signal: SIGNALED | TASK_TERMINATED | JOB_TERMINATED | PROCESS_TERMINATED",
            f'zcore::utils] process "root"({parent}) exited with code 0\n', "shutdown...")
    require(log.rstrip().endswith("shutdown..."), "trailing kernel output")
    require(log.count("dup2:") == 2 and log.count("exit_group:") == 2 and
            log.count("exit_group: code=0\n") == 2, "descriptor redirection or exit_group")
    # Parent wait4 may begin before or after the child's execve.
    wait = once(log, f"wait4: target=Pid({child}),")
    read = log.index("pread:")
    require(log.index("fork:") < wait < read, "wait4 timing")
    start = log.index("execve:")
    first_exit, last_exit = log.index("exit_group:"), log.rindex("exit_group:")
    require(start < first_exit < log.index("Received signal:") < read < last_exit, "exit timing")
    require(f"<= Ok({child})\n" in log[max(wait, first_exit):read], "wait4 result")
    require(log[start:first_exit].count("write:") == 1 and
            "<= Ok(14)\n" in log[start:first_exit], "child write")
    reads = re.findall(r"pread: fd=FileDesc\((\d+)\), base=0x[0-9a-f]+, len=128, offset=(\d+)\n"
                       r"\[[^\n]* linux_syscall\] <= Ok\((\d+)\)\n", log[read:last_exit])
    require(log.count("pread:") == 3 and reads == [("3", "0", "14"), ("3", "14", "0"),
            ("4", "0", "0")], "stdout/stderr capture or EOF")


def check(root, kernel_sha, image_sha, efi_sha=RBOOT):
    run = root.name
    require(re.fullmatch(r"[a-zA-Z0-9._-]+", run), "invalid run ID")
    cmd = f"LOG=info:OS127_RUN={run}:ROOTPROC=/bin/supervise"
    serial = (root / "serial.log").read_text(encoding="utf-8")
    kernel = (root / "kernel.log").read_text(encoding="utf-8")
    require(not re.search(r"panic|ERROR|unsupported trap|unknown syscall|failed to handle|"
                          r"StarryOS|Starry OS|LibOS|OS125_|OS127_(?:PROBE|LAUNCH)",
                          serial + kernel, re.I), "mixed evidence or kernel failure")
    child = check_serial(serial, cmd)
    check_kernel(kernel, cmd, child)
    esp = check_boot(root, cmd, kernel_sha, image_sha, efi_sha)
    print(f"OS127_NATIVE_PASS run={run} pid={child} stdout_bytes=14 stderr_bytes=0 rc=0 esp={esp}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--kernel-sha256", required=True)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--efi-sha256", default=RBOOT)
    args = parser.parse_args()
    try:
        check(args.run_dir.absolute(), args.kernel_sha256, args.image_sha256, args.efi_sha256)
    except (OSError, ValueError, IndexError) as exc:
        print(f"OS127_NATIVE_FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
