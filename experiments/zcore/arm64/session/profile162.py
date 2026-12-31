"""Shared constants, paths, and helpers for PLAN-162 Spark ARM64 zCore writable block & multi-app session."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ARM = HERE.parent
ABI = ARM / "abi"
WIN = ARM / "window"
RQ = ARM / "rq"
WFI = ARM / "wfi"
for p in (ARM, ABI, WIN, RQ, WFI):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import common as ab
import profile159 as p159
import profile160 as p160
import profile161 as p161

P153 = p161.P153
P156 = p161.P156
P159 = p161.P159
P160 = p161.P160
P161 = p161.P
P = Path.home() / "autostack/plan-artifacts/plan-162/auto-os"

TOOLS = p161.TOOLS
STORE = p161.STORE
BUNDLE = p161.BUNDLE
ROOT_SHA = p161.ROOT_SHA
HELLO_SHA = p161.HELLO_SHA
P160_MANIFEST = p161.P160_MANIFEST
P160_MANIFEST_SHA = p161.P160_MANIFEST_SHA
P161_MANIFEST = P161 / "formal02-kernel/manifest.json"
P161_MANIFEST_SHA = "f5fecee11f4c7342e228f956e97b76c4c7fda9bccb8d8eb013a3dd9565bbfc0b"

E_DIFF_28 = p161.E_DIFF_28
WFI_DIFF_30 = p161.WFI_DIFF_30
SESSION_DIFF_31 = "2b3f481ade3bed44aa4f7e173bee117c8c9a8b61f3331345b66927cf9dce8309"

CMDLINE = "LOG=warn:ROOTPROC=/bin/session"
ZCORE_RAM = "1G"
AUNIX_RAM = "4096"
WIDTH = 1024
HEIGHT = 600
BG_RGB = (0x18, 0x25, 0x38)

# Relative button coordinates inside Counter (Slot 0) and NotesPad (Slot 1) windows.
BTN_COUNTER_PLUS = (167, 72)
BTN_NOTES_ADD = (115, 210)
BTN_NOTES_SAVE = (305, 210)

# User-approved §10 timing & idle budgets:
LIMITS = dict(
    qmp=10,
    aunix=180,
    tcg=60,
    kvm_boot=10.0,
    rq_listen_ms=5000,
    wfi_kvm=10.0,
    cleanup=5,
    max_kvm_duty_pct=35.0,
    wfi_rounds=20,
    min_elapsed_ms=950.0,
    min_step_ms=35.0,
    min_timer_irqs=100,
    min_wfi_calls=100,
)


def scope():
    os.umask(0o077)
    require(
        P.resolve(strict=True) == P
        and P.stat().st_uid == os.getuid()
        and P.stat().st_mode & 0o777 == 0o700,
        "private plan-162 root",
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
            ("@plan162/", str(P) + "/"),
            ("@plan161/", str(P161) + "/"),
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
    return {
        f"guest/{name}": sha(plain(HERE / "guest" / name))
        for name in ("compositor_multi.c", "notes_pad.c", "session162.c")
    }
