"""Shared input identities. No builds, network or writes at import time."""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = Path.home() / "autostack/plan-artifacts/plan-153/auto-os"
TOOLS = P / "tools"
QEMU = TOOLS / "usr/bin/qemu-system-aarch64"
IMG = TOOLS / "usr/bin/qemu-img"
LLD = TOOLS / "usr/lib/llvm-18/bin/ld.lld"
LANG = P / "src/auto-lang"
UP = P / "src/upstream"
DISTRO = P / "auto-os-distro"
PINS = {
    LANG: "823efda9ec4a796a0b6b88d2a1cdbb0a3e66152f",
    UP: "8de51f4ee053bcaaf435897febf648bcb4d45479",
    DISTRO: "1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee",
}
NIGHTLY = "nightly-2026-09-01"
SOURCE = "crates/native/tests/cases/linux_hello.at"
EXAMPLE = "crates/native/examples/ace-linux-hello.rs"
QEMU_SHA = "819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2"
IMG_SHA = "a264dc2fcce08f2ac88bc62756c91421619eb5980c02efe30a32cc3a239752ea"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def scope():
    os.umask(0o077)
    require(P.resolve(strict=True) == P and P.stat().st_uid == os.getuid()
            and P.stat().st_mode & 0o777 == 0o700, "unsafe artifact scope")
    require(os.getenv("ARM64_GUEST_SCOPE", str(P)) == str(P), "wrong plan scope")


def fresh(path):
    require(path.is_relative_to(P) and path.parent.resolve(strict=True) == path.parent
            and path.name not in ("", ".", ".."), "outside plan")
    path.mkdir(mode=0o700)
    return path


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    with path.open("x") as f:
        print(json.dumps(data, indent=2, sort_keys=True), file=f)


def env(tools=TOOLS):
    lib = tools / "usr/lib/aarch64-linux-gnu"
    return dict(os.environ, LD_LIBRARY_PATH=str(lib), QEMU_MODULE_DIR=str(lib / "qemu"),
                LC_ALL="C", TMPDIR=str(tools.parent / "tmp"),
                PATH=f"{tools}/usr/bin:{tools}/usr/sbin:" + os.environ["PATH"])

# Fixed before boot. Per-stage wall clocks, including failed runs, are recorded.
LIMITS = dict(qmp=10, aunix=180, tcg=60, kvm=30, cleanup=5)
CASES = [
    ("linux", "aunix", "hello"),
    ("reference", "tcg", "hello"),
    ("cold1", "kvm", "hello"),
    ("cold2", "kvm", "hello"),
    ("cold3", "kvm", "hello"),
    ("wrong-disk", "kvm", "hello"),
    *((case, "kvm", case) for case in ("extra", "stderr", "exit7", "fault")),
]
# Diagnostic records never enter the native matrix or the cold-boot count.
TCG_CASES = [(label, "tcg", case) for label, _, case in [CASES[1], *CASES[5:]]]
CMDLINE = "LOG=info:ROOTPROC=/bin/supervise"
# ArmVirt reads etc/boot-menu-wait only when the menu selector is enabled.
BOOT_MENU = "menu=on,splash-time=0"
EMBEDDED = "OS153_EMBEDDED"
EXTERNAL = "OS153_EXTERNAL"
SWAPPED = "OS153_REPLACED"


def is_linux(mode):
    return mode in ("aunix", "aunix-tcg")


def budget(mode):
    return LIMITS["aunix" if is_linux(mode) else mode]


def framed(m, mode):
    return not is_linux(mode) and "0006-pl011.patch" in m["zcore"].get("patches", {})


def logs(m, mode):
    names = ["serial.log", "qemu.log"]
    if not is_linux(mode):
        names.append("kernel.log")
    if framed(m, mode):
        names.append("serial.raw")
    return names


def split_uart(raw):
    """Check every boundary, then coalesce adjacent debug fragments."""
    framing = raw.translate(None, bytes(range(2)) + bytes(range(4,256)))
    if framing == b"\x02\x03" * (len(framing)//2):
        blocks = raw.replace(b"\x03\x02", b"").split(b"\x02")
        pairs = [block.split(b"\x03",1) for block in blocks[1:]]
        return (blocks[0] + b"".join(tail for _,tail in pairs),
                b"".join(chunk for chunk,_ in pairs))
    # Retain the exact first-error diagnostic for malformed framing.
    serial, kernel = bytearray(), bytearray()
    debug = False
    for byte in raw:
        if byte == 2:
            require(not debug, "nested PL011 frame")
            debug = True
        elif byte == 3:
            require(debug, "orphan PL011 terminator")
            debug = False
        else:
            (kernel if debug else serial).append(byte)
    require(not debug, "truncated PL011 frame")
    return bytes(serial), bytes(kernel)


def media(m, label, mode):
    if is_linux(mode):
        return {"payload.ext4": m["aunix"]["payload"]}
    return {"esp.img": m["zcore"]["esp"],
            "external.img": m["zcore"]["swapped" if label == "wrong-disk" else "external"]}


def command(m, mode, token, tools=TOOLS):
    linux = is_linux(mode)
    accel = "tcg" if mode in ("tcg", "aunix-tcg") else "kvm"
    machine = {"aunix": "virt", "aunix-tcg": "virt", "kvm": "virt,gic-version=2,kernel-irqchip=off",
               "tcg": "virt,gic-version=2"}[mode]
    args = [str(tools / "usr/bin/qemu-system-aarch64"), "-L", str(tools / "usr/share/qemu"), "-no-user-config", "-nodefaults",
            "-machine", machine, "-accel", accel, "-cpu", "host" if accel == "kvm" else "cortex-a72",
            "-S", "-smp", "4" if linux else "1", "-m", "8192" if linux else "1G",
            "-nic", "none", "-name", "os153-" + token, "-display", "none", "-monitor", "none",
            "-no-reboot", "-qmp", "unix:qmp.sock,server=on,wait=off", "-serial", "stdio"]
    if linux:
        a = m["aunix"]
        return args + ["-kernel", a["bundle"] + "/Image", "-initrd", a["bundle"] + "/initrd",
                       "-append", f"console=ttyAMA0 root=fstab init={a['init']} os103.round={token} os153={token}",
                       "-drive", "file=layer.qcow2,format=qcow2,if=none,id=root",
                       "-device", "virtio-blk-pci,drive=root",
                       "-drive", "file=payload.ext4,format=raw,if=none,id=payload,readonly=on",
                       "-device", "virtio-blk-pci,drive=payload",
                       "-device", "virtio-gpu-pci", "-device", "virtio-keyboard-pci",
                       "-device", "virtio-tablet-pci"]
    args += ["-bios", m["zcore"]["firmware"]["path"]]
    if not framed(m, mode):
        args += ["-chardev", "file,id=kernel-log,path=kernel.log",
                 "-semihosting-config", "enable=on,target=native,chardev=kernel-log"]
    if "boot_menu" in m["zcore"]:
        require(m["zcore"]["boot_menu"] == BOOT_MENU, "unexpected firmware menu")
        args += ["-boot", BOOT_MENU]
    return args + ["-drive", "if=none,id=boot,file=esp.img,format=raw,readonly=on",
                   "-device", "virtio-blk-pci,drive=boot,bootindex=1",
                   "-drive", "file=external.img,if=none,format=raw,id=x0,readonly=on",
                   "-device", "virtio-blk-device,drive=x0,bus=virtio-mmio-bus.0"]
