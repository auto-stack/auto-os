"""Shared constants, pinned inputs, and helpers for PLAN-165 Track 2 Phase 2 compositor suite."""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
ZCORE_ARM = REPO_ROOT / "experiments/zcore/arm64"
STARRY_ARM = REPO_ROOT / "experiments/starryos/arm64"
COMP_P1 = REPO_ROOT / "experiments/compositor/arm64"
for p in (ZCORE_ARM, STARRY_ARM, COMP_P1):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import common as ab
import profile163 as p163
import profile164 as p164

P153 = p164.P153
P156 = p164.P156
P159 = p164.P159
P160 = p164.P160
P161 = p164.P161
P162 = p164.P162
P163 = p164.P163
P164 = p164.P
P = Path.home() / "autostack/plan-artifacts/plan-165/auto-os"

TOOLS = p164.TOOLS
ROOT_SHA = p164.ROOT_SHA
P163_MANIFEST = p164.P163_MANIFEST
P163_MANIFEST_SHA = p164.P163_MANIFEST_SHA
STARRY_BIN_SHA = p164.STARRY_BIN_SHA
ALPINE_TAR = p164.ALPINE_TAR
ALPINE_TAR_SHA = p164.ALPINE_TAR_SHA

NIX_GLIBC_LIB = p164.NIX_GLIBC_LIB
NIX_WL_STORE_REL = p164.NIX_WL_STORE_REL
NIX_WL_STORE_HOST = p164.NIX_WL_STORE_HOST
NIX_XKB_STORE_REL = "/nix/store/mghmimvv6b3g5n2xfcywjyrzgfpk1scp-libxkbcommon-1.13.1/lib"
NIX_XKB_STORE_HOST = P156 / "root-nix/store/mghmimvv6b3g5n2xfcywjyrzgfpk1scp-libxkbcommon-1.13.1/lib"

STARRY_RAM = "2G"
AUNIX_RAM = p164.AUNIX_RAM
WIDTH = 1024
HEIGHT = 600
BG_RGB = (0x18, 0x25, 0x38)

EXPECTED_TYPED_TEXT = "aUtOS-165"

LIMITS = dict(
    qmp=10,
    aunix=180,
    kvm_boot=60.0,
    cleanup=5,
)

PHASE2_SRCS = (
    "host/compositor/Cargo.toml",
    "host/compositor/src/main.rs",
    "host/compositor/src/planner.rs",
    "host/compositor/src/drm.rs",
    "host/compositor/src/input.rs",
    "host/compositor/src/wayland.rs",
    "host/compositor/src/xkb.rs",
    "experiments/compositor/arm64/guest/drm_client.c",
    "experiments/compositor/phase2/guest/text_clip_client.c",
    "experiments/compositor/phase2/guest/dmabuf_client.c",
    "experiments/compositor/phase2/guest/alpha_client.c",
    "experiments/compositor/phase2/guest/session165.c",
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
        "private plan-165 root",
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
            ("@plan165/", str(P) + "/"),
            ("@plan164/", str(P164) + "/"),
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
    return {rel: sha(plain(REPO_ROOT / rel)) for rel in PHASE2_SRCS}


def abs_coords(x: int, y: int) -> tuple[int, int]:
    return int(round(x * 32767 / (WIDTH - 1))), int(round(y * 32767 / (HEIGHT - 1)))
