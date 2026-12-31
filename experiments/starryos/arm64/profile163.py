"""Shared constants, pinned inputs, and helpers for PLAN-163 Spark ARM64 StarryOS replay."""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent.parent
ZCORE_ARM = EXPERIMENTS / "zcore/arm64"
ZCORE_SESS = ZCORE_ARM / "session"
for p in (ZCORE_ARM, ZCORE_SESS):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import common as ab
import profile162 as p162

P153 = p162.P153
P156 = p162.P156
P159 = p162.P159
P160 = p162.P160
P161 = p162.P161
P162 = p162.P
P = Path.home() / "autostack/plan-artifacts/plan-163/auto-os"

TOOLS = p162.TOOLS
ROOT_SHA = p162.ROOT_SHA
HELLO_SHA = p162.HELLO_SHA
P162_MANIFEST = P162 / "formal06-kernel/manifest.json"
P162_MANIFEST_SHA = "e773ed17166a5c2e3168cc55ed94cddf50f60dc21812b089b55ee0a6560773b8"

TGOSKITS = P / "tgoskits"
TGOSKITS_COMMIT = "79fe50912188a2067acfe85d2a0b1c706cb39c96"
STARRY_NIGHTLY = "nightly-2026-11-13"
STARRY_TARGET = "aarch64-unknown-none-softfloat"
STARRY_FEATURES = (
    "ax-runtime/rtc,ax-runtime/display,"
    "ax-driver/serial,ax-driver/nvme,ax-driver/virtio-gpu,ax-driver/virtio-input"
)
ALPINE_TAR = P / "downloads/alpine-minirootfs-3.23.8-aarch64.tar.gz"
ALPINE_TAR_SHA = "3f1bd6811370264cc363bb991ff15ac67621b239ea6e25ff2eb22af3d0641473"

STARRY_RAM = "2G"
AUNIX_RAM = p162.AUNIX_RAM
WIDTH = 1024
HEIGHT = 600
BG_RGB = (0x18, 0x25, 0x38)

BTN_COUNTER_PLUS = (167, 72)
BTN_COUNTER_RESET = (124, 72)
BTN_NOTES_ADD = (115, 210)
BTN_NOTES_SAVE = (305, 210)

# User-approved §10 timing budgets (strictly tightened around measured Spark ARM64 baselines):
LIMITS = dict(
    qmp=10,
    aunix=180,
    tcg=180,
    kvm_boot=60.0,
    rq_listen_ms=5000,
    cleanup=5,
    wfi_rounds=20,
    min_elapsed_ms=950.0,
    min_step_ms=35.0,
)

# Frozen ARM64 ELFs copied byte-identically from P162/formal06-kernel/sfs-root/run/os153
FROZEN_ELF_RELS = (
    "bin/hello-ac.elf",
    "bin/adopt",
    "bin/ipc_probe",
    "bin/wfi_probe",
    "bin/ui-desktop",
    "bin/auto-ui-tool",
    "bin/compositor_multi",
    "bin/notes_pad",
    "packages/counter/bin/autonix-counter",
    "packages-bad/counter/bin/autonix-counter",
)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def plain(path: Path) -> Path:
    require(path.exists() and not path.is_symlink(), f"missing or symlink: {path}")
    return path


def scope():
    os.umask(0o077)
    require(
        P.resolve(strict=True) == P
        and P.stat().st_uid == os.getuid()
        and P.stat().st_mode & 0o777 == 0o700,
        "private plan-163 root",
    )
    require(
        sha(TOOLS / "usr/bin/qemu-system-aarch64") == ab.QEMU_SHA
        and sha(TOOLS / "usr/bin/qemu-img") == ab.IMG_SHA,
        "QEMU/IMG sha256",
    )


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
            ("@plan163/", str(P) + "/"),
            ("@plan162/", str(P162) + "/"),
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
    return {"guest/session163.c": sha(plain(HERE / "guest/session163.c"))}


def abs_coords(x: int, y: int) -> tuple[int, int]:
    return int(round(x * 32767 / (WIDTH - 1))), int(round(y * 32767 / (HEIGHT - 1)))
