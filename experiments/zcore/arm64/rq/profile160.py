"""Shared constants, paths, and helpers for PLAN-160 (K-05 E) ARM64 Counter RQ window."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ARM = HERE.parent
ABI = ARM / "abi"
WIN = ARM / "window"
for p in (ARM, ABI, WIN):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import common as ab
import profile159 as p159

P153 = p159.P153
P156 = p159.P156
P159 = p159.P
P = Path.home() / "autostack/plan-artifacts/plan-160/auto-os"
TOOLS = p159.TOOLS
STORE = p159.STORE
BUNDLE = p159.BUNDLE
ROOT_SHA = p159.ROOT_SHA
HELLO_SHA = p159.HELLO_SHA
LOCK_153 = p159.LOCK_153

# Frozen PLAN-159 deliverables reused byte-for-byte in PLAN-160.
P159_MANIFEST = P159 / "formal01-kernel/manifest.json"
P159_MANIFEST_SHA = "8ff7b6cd211ad1ad19139c2036eb898100e6e219d60891b44af98da93181fbb1"
P159_COUNTER_SHA = "0c54dbdc95d107f94335a96656198980469d19ab9aef2cfbf2a70701ce23c1fb"
P159_BAD_COUNTER_SHA = "740976b1d6c03e602315bfcf950f1160019f79b22915ae635480caf5128617c2"
P159_COMPOSITOR_SHA = "ddb878b0de5f7ca1825a963b55256c7ce36bcb72f92566234bf2e98cc8afbd85"
D_DIFF_24 = "c6c7da94ea82f25859b8cb13b314430d2ed37510dafaea103d4bcbbf9bb7e3dd"

LD = p159.LD
RUNTIME_RPATH = p159.RUNTIME_RPATH
FORBIDDEN_X11 = p159.FORBIDDEN_X11

PINNED_SRC = dict(
    p159.PINNED_SRC,
    **{"auto-os": "157d18e076549d4ab5654aa24dfe73a17e7a3d06"},
)

# User-approved §10 timing budgets (seconds):
# - Every zCore KVM case <= 10.000 s end-to-end (setup + QMP + guest + assert + cleanup)
# - Auto-RQHost listen readiness <= 5.000 s (5000 ms)
# - Per-stage limits: QMP <= 10 s, Aunix KVM <= 180 s, zCore TCG <= 60 s, cleanup <= 5 s
LIMITS = dict(qmp=10, aunix=180, tcg=60, kvm_case=10.0, rq_listen_ms=5000, cleanup=5)
CMDLINE = "LOG=warn:ROOTPROC=/bin/session"
PREFIX = "/run/os153/"
ZCORE_RAM = "1G"
AUNIX_RAM = "4096"
WIDTH = 800
HEIGHT = 600

# K-02 parity: 9 cases (10 cold boots because `ipc` runs ipc + rights separately).
KVM_CASES = (
    "native",
    "ipc",
    "verify-independent",
    "verify-rq",
    "bad-independent",
    "bad-rq",
    "independent",
    "rq",
    "explicit",
)
TCG_CASES = ("rq", "explicit")


def scope():
    os.umask(0o077)
    require(
        P.resolve(strict=True) == P
        and P.stat().st_uid == os.getuid()
        and P.stat().st_mode & 0o777 == 0o700,
        "private plan-160 root",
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
            ("@plan160/", str(P) + "/"),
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
    repo = HERE.parents[3]
    out = {
        f"guest/{name}": sha(plain(HERE / "guest" / name))
        for name in ("adopt.c", "ipc_probe.c", "session.c")
    }
    for rel in ("host/desktop/src/linux_pkg.rs", "host/desktop/src/ace_host.rs"):
        out[rel] = sha(plain(repo / rel))
    return out
