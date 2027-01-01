"""Shared constants, pinned inputs, and helpers for PLAN-164 Spark ARM64 DRM/KMS compositor."""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
ZCORE_ARM = REPO_ROOT / "experiments/zcore/arm64"
STARRY_ARM = REPO_ROOT / "experiments/starryos/arm64"
for p in (ZCORE_ARM, STARRY_ARM):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import common as ab
import profile163 as p163

P153 = p163.P153
P156 = p163.P156
P159 = p163.P159
P160 = p163.P160
P161 = p163.P161
P162 = p163.P162
P163 = p163.P
P = Path.home() / "autostack/plan-artifacts/plan-164/auto-os"

TOOLS = p163.TOOLS
ROOT_SHA = p163.ROOT_SHA
P163_MANIFEST = P163 / "formal07-kernel/manifest.json"
P163_MANIFEST_SHA = "0547e5241fc3ebaffa81b18f2c79a3ad6e3ee3c7b53903ce10449ea97a8883a1"
STARRY_BIN_SHA = "61e4114a5dcbb9d816b170ee2b174ef3db88e467bd5dae36a74a63354092d8e9"
ALPINE_TAR = p163.ALPINE_TAR
ALPINE_TAR_SHA = p163.ALPINE_TAR_SHA

NIX_GLIBC_LIB = "/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib"
NIX_WL_STORE_REL = "/nix/store/78mcrrlm8l6bazh1295722kf5hx9f220-wayland-1.25.0/lib"
NIX_WL_STORE_HOST = P156 / "root-nix/store/78mcrrlm8l6bazh1295722kf5hx9f220-wayland-1.25.0/lib"

STARRY_RAM = "2G"
AUNIX_RAM = p163.AUNIX_RAM
WIDTH = 1024
HEIGHT = 600
BG_RGB = (0x18, 0x25, 0x38)

BTN_COUNTER_PLUS = (167, 72)
BTN_NOTES_ADD = (115, 210)
BTN_NOTES_SAVE = (305, 210)

LIMITS = dict(
    qmp=10,
    aunix=180,
    kvm_boot=60.0,
    rq_listen_ms=5000,
    cleanup=5,
)

COMPOSITOR_SRCS = (
    "host/compositor/Cargo.toml",
    "host/compositor/src/main.rs",
    "host/compositor/src/planner.rs",
    "host/compositor/src/drm.rs",
    "host/compositor/src/input.rs",
    "host/compositor/src/wayland.rs",
    "experiments/compositor/arm64/guest/drm_client.c",
    "experiments/compositor/arm64/guest/session164.c",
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
        "private plan-164 root",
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
            ("@plan164/", str(P) + "/"),
            ("@plan163/", str(P163) + "/"),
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
    return {rel: sha(plain(REPO_ROOT / rel)) for rel in COMPOSITOR_SRCS}


def abs_coords(x: int, y: int) -> tuple[int, int]:
    return int(round(x * 32767 / (WIDTH - 1))), int(round(y * 32767 / (HEIGHT - 1)))
