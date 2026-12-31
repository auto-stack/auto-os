"""Shared constants, paths, and helpers for PLAN-161 Spark ARM64 zCore WFI & GICv3."""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ARM = HERE.parent
ABI = ARM / "abi"
WIN = ARM / "window"
RQ = ARM / "rq"
for p in (ARM, ABI, WIN, RQ):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import common as ab
import profile159 as p159
import profile160 as p160

P153 = p160.P153
P156 = p160.P156
P159 = p160.P159
P160 = p160.P
P = Path.home() / "autostack/plan-artifacts/plan-161/auto-os"

TOOLS = p160.TOOLS
STORE = p160.STORE
BUNDLE = p160.BUNDLE
ROOT_SHA = p160.ROOT_SHA
HELLO_SHA = p160.HELLO_SHA
LOCK_153 = p160.LOCK_153

# Frozen PLAN-160 deliverables reused byte-for-byte in PLAN-161.
P160_MANIFEST = P160 / "formal01-kernel/manifest.json"
P160_MANIFEST_SHA = "5a92028c2d5542cf9a9e88c0940f0ececc908fc554e261068d16d6594c65408f"
P160_ROOTFS = P160 / "formal01-kernel/rootfs.sfs"
P160_ROOTFS_SHA = "d33665d3fedc17b00ad14f05744d1260dbe9d498463adad4f43f26bf5c9eced4"

# Patch replay digests: 28-patch PLAN-160 baseline + 2 incremental PLAN-161 patches (0029-0030).
E_DIFF_28 = "7c56d7ba9943290e47d00904b6ede48852b84a201a704505e655cc4c3fccfd22"
WFI_DIFF_30 = "12d80ae1ed85ed7d2657857b4e1c2dade2b7d7799d7939350d382631a5731962"

WFI_CMDLINE = "LOG=warn:ROOTPROC=/bin/wfi_probe"
RQ_CMDLINE = p160.CMDLINE
ZCORE_RAM = p160.ZCORE_RAM
AUNIX_RAM = p160.AUNIX_RAM
WIDTH = p160.WIDTH
HEIGHT = p160.HEIGHT

# User-approved §10 timing & idle CPU budgets:
LIMITS = dict(
    qmp=10,
    aunix=180,
    tcg=60,
    kvm_case=10.0,
    rq_listen_ms=5000,
    wfi_kvm=10.0,
    wfi_tcg=60.0,
    cleanup=5,
    max_kvm_duty_pct=35.0,
    max_tcg_duty_pct=35.0,
    wfi_rounds=20,
    wfi_step_ms=50,
    min_elapsed_ms=950.0,
    min_step_ms=35.0,
    min_timer_irqs=100,
    min_wfi_calls=100,
)

# WFI cold-boot verification matrix (all from the exact same zCore ELF):
WFI_CASES = (
    ("gic3-kvm-1", "kvm", 3),
    ("gic3-kvm-2", "kvm", 3),
    ("gic3-kvm-3", "kvm", 3),
    ("gic3-tcg", "tcg", 3),
    ("gic2-tcg", "tcg", 2),
)

KVM_CASES = p160.KVM_CASES
TCG_CASES = p160.TCG_CASES


def scope():
    os.umask(0o077)
    require(
        P.resolve(strict=True) == P
        and P.stat().st_uid == os.getuid()
        and P.stat().st_mode & 0o777 == 0o700,
        "private plan-161 root",
    )
    require(
        sha(TOOLS / "usr/bin/qemu-system-aarch64") == ab.QEMU_SHA
        and sha(TOOLS / "usr/bin/qemu-img") == ab.IMG_SHA,
        "QEMU/IMG",
    )


def require(ok, msg):
    ab.require(ok, msg)


def plain(path: Path) -> Path:
    return p159.plain(path)


def sha(path: Path) -> str:
    return ab.sha(path)


def read(path: Path):
    return ab.read(path)


def write(path: Path, data):
    ab.write(path, data)


def tree(root: Path) -> dict[str, str]:
    return p159.tree(root)


def fresh(path: Path) -> Path:
    require(
        path != P
        and path.is_relative_to(P)
        and path.parent.resolve(strict=True) == path.parent
        and not path.exists()
        and not path.is_symlink(),
        f"fresh dir {path}",
    )
    path.mkdir(mode=0o700)
    return path


def ref(path: Path) -> dict:
    p = plain(path)
    return dict(path=str(p), sha256=sha(p), bytes=p.stat().st_size)


def transform(value, encode: bool):
    if isinstance(value, dict):
        return {k: transform(v, encode) for k, v in value.items()}
    if isinstance(value, list):
        return [transform(v, encode) for v in value]
    if isinstance(value, str):
        for tag, base in (
            ("@plan161/", str(P) + "/"),
            ("@plan160/", str(P160) + "/"),
            ("@plan159/", str(P159) + "/"),
            ("@plan156/", str(P156) + "/"),
            ("@plan153/", str(P153) + "/"),
        ):
            src, dst = (base, tag) if encode else (tag, base)
            if value.startswith(src):
                return dst + value[len(src):]
    return value


def load(path: Path) -> dict:
    return transform(read(path), False)


def source() -> dict[str, str]:
    return {"guest/wfi_probe.c": sha(plain(HERE / "guest/wfi_probe.c"))}
