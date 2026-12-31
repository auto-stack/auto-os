"""Pinned, relocatable PLAN-159 (K-05 D) inputs and helpers.

No builds, network access, or writes at import time.
"""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ARM = HERE.parent
ABI = ARM / "abi"
if str(ARM) not in sys.path:
    sys.path.append(str(ARM))
import common as ab
from common import sha, read, write, require

P = Path.home() / "autostack/plan-artifacts/plan-159/auto-os"
P153 = Path.home() / "autostack/plan-artifacts/plan-153/auto-os"
P156 = Path.home() / "autostack/plan-artifacts/plan-156/auto-os"
TOOLS = P156 / "tools"
STORE = P156 / "root-nix/store"
BUNDLE = STORE / "04b0kbv9n7jplm5cr87vh4x3ia5fxprl-os103-cosmic"
ROOT_SHA = "99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236"
HELLO_SHA = "83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d"
HELLO_SRC = P153 / "hello/native/hello-ac.elf"
LOCK_153 = "2c0735a04a996b297588554c660671f0cc7a125c2cc8dbcc3350edda97e57a63"
C_DIFF = "f0d6fa334fe080f1a8bfe5a52265374c1c26e0d5368fcd817295de70fd8f34e0"

NIX_GLIBC = "/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib"
NIX_WAYLAND = "/nix/store/78mcrrlm8l6bazh1295722kf5hx9f220-wayland-1.25.0/lib"
NIX_FFI = "/nix/store/cgwyj8pmqc6rabgcpmg2ypmzcirha049-libffi-3.8.0/lib"
NIX_GCC_LIB = "/nix/store/pfs8y9z5d56gzqjyc90vc642lgz5qy58-gcc-15.3.0-lib/lib"
NIX_XKB = "/nix/store/mghmimvv6b3g5n2xfcywjyrzgfpk1scp-libxkbcommon-1.13.1/lib"
NIX_FREETYPE = "/nix/store/47k8lc0pnknl10l607dr6yfpqarm3ixd-freetype-2.14.3/lib"
NIX_FONTCONFIG = "/nix/store/x4f67cifw76wqyx4vc3abpfk9pvljmqw-fontconfig-2.17.1-lib/lib"
NIX_EXPAT = "/nix/store/bd87dzz2jvmk15av5lvvbjbhadq04g3x-expat-2.8.5/lib"
NIX_ZLIB = "/nix/store/wfc7fszkgqbdp58mc41zzzq3hf0i3p5d-zlib-1.3.2/lib"
NIX_PNG = "/nix/store/yvf4wk6y7mxkaq3yy3fijbyrgpykbwh0-libpng-apng-1.6.58/lib"
NIX_BROTLI = "/nix/store/xjw623s1cfn9ddswgwvjas3ks5rxq3dz-brotli-1.2.0-lib/lib"
NIX_BZ2 = "/nix/store/myd134z2akfprv4pp79dk1h42acfz2fb-bzip2-1.0.8/lib"
NIX_XZ = "/nix/store/0vaay23s063jqncj8abyf1gxqqz24cw6-xz-5.8.4/lib"
NIX_OPENSSL = "/nix/store/ni00zi1wcfkc594bjr008ccfv7584fqd-openssl-3.6.5/lib"
NIX_DEJAVU = "/nix/store/jccj92icfp8g4rf4sbyjg1w9piiickwi-dejavu-fonts-minimal-2.37"
NIX_XKB_DATA = "/nix/store/77rf5xg2szjglbp9faj7pw32q2ayyfip-xkeyboard-config-2.47"
NIX_PATCHELF = STORE / "mkwyj88yi4v8v01b23gym8kvcbcx1g2r-patchelf-0.15.2/bin/patchelf"

LD = NIX_GLIBC + "/ld-linux-aarch64.so.1"
RUNTIME_RPATH = ":".join([
    NIX_GLIBC, NIX_GCC_LIB, NIX_WAYLAND, NIX_FFI, NIX_XKB,
    NIX_FONTCONFIG, NIX_FREETYPE, NIX_EXPAT, NIX_ZLIB, NIX_PNG,
    NIX_BROTLI, NIX_BZ2, NIX_XZ, NIX_OPENSSL,
])
FORBIDDEN_X11 = ("libX11", "libxcb", "libxkbcommon-x11")

PINNED_SRC = {
    "auto-ui": "5c27078bae4ece765a2c86436734424bb83d3d08",
    "auto-lang": "7a59952971fa5990d7da6f979082a1c702efd1f9",
    "auto-down": "ec81459e1beb996235032d3f077124276cb858ab",
    "auto-web": "f5ea2536d59ec9147fb449eab28cabcbab81c5ae",
    "auto-parser": "ec94e23571cce8c454720160e29eb6a81109a027",
}

# Approved §10 per-stage non-transferable wall-clock budgets (seconds).
LIMITS = dict(qmp=10, aunix=180, tcg=60, kvm=30, cleanup=5)
CMDLINE = "LOG=warn:ROOTPROC=/bin/supervise"
PREFIX = "/run/os153/"
ZCORE_RAM = "1G"
AUNIX_RAM = "2G"
WIDTH = 800
HEIGHT = 600

CASES = [
    ("aunix", "aunix", "full"),
    ("tcg", "tcg", "full"),
    ("kvm1", "kvm", "full"),
    ("kvm2", "kvm", "full"),
    ("kvm3", "kvm", "full"),
]


def scope():
    os.umask(0o077)
    require(P.resolve(strict=True) == P and P.stat().st_uid == os.getuid() and
            P.stat().st_mode & 0o777 == 0o700, "private plan root")
    require(sha(TOOLS / "usr/bin/qemu-system-aarch64") == ab.QEMU_SHA and
            sha(TOOLS / "usr/bin/qemu-img") == ab.IMG_SHA, "QEMU/IMG")


def fresh(path: Path) -> Path:
    require(path != P and path.is_relative_to(P) and path.parent.resolve(strict=True) == path.parent
            and path.name not in ("", ".", ".."), "outside plan scope")
    path.mkdir(mode=0o700)
    return path


def plain(path: Path) -> Path:
    require(path.resolve(strict=True) == path and path.is_file(), f"unsafe file {path}")
    return path


def tree(root: Path) -> dict[str, str]:
    require(root.resolve(strict=True) == root and root.is_dir(), f"unsafe tree {root}")
    files = {}
    for p in sorted(root.rglob("*")):
        require(not p.is_symlink(), f"link {p}")
        if not p.is_dir():
            files[str(p.relative_to(root))] = sha(plain(p))
    return files


def source() -> dict[str, str]:
    return {**tree(HERE / "guest"), "sha256.h": sha(ARM / "native/sha256.h")}


def ref(path: Path) -> dict[str, str]:
    return {"path": str(path), "sha256": sha(plain(path))}


def transform(obj, save: bool):
    if isinstance(obj, dict):
        return {k: transform(v, save) for k, v in obj.items()}
    if isinstance(obj, list):
        return [transform(v, save) for v in obj]
    if isinstance(obj, str):
        if save and obj.startswith(str(P) + "/"):
            return "@plan/" + str(Path(obj).relative_to(P))
        if not save and obj.startswith("@plan/"):
            path = P / obj[6:]
            require(path.is_relative_to(P) and ".." not in path.parts, "unsafe reference")
            return str(path)
    return obj


def load(path: Path) -> dict:
    require(plain(path).is_relative_to(P), "manifest outside plan")
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "duplicate field")
        return dict(pairs)
    data = json.loads(path.read_bytes(), object_pairs_hook=unique)
    return transform(data, False)
