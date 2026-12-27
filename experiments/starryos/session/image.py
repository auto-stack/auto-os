#!/usr/bin/env python3
"""Build a new, private K-03 disk from K-01 inputs. Never edit a prior disk."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BASE = "fa10d5b080ab2ace86d63ecae5d1d42f09fae90ed0e3951f0282bb345a08d50e"
DEPS = "d97eedf37ac2da032fc0671759ea7d517a3cd607f49bc8c4df030a4a7c9d7a55"
APPS = "9532a77362ef682a2ac75483263b358b9ec997ba534181d6ce96f20471d3cfc5"


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def verify(path, expected):
    if not path.is_file() or path.is_symlink() or digest(path) != expected:
        raise ValueError(f"missing or changed input: {path}")


def manifest(path, expected):
    verify(path, expected)
    return [line.split("  ", 1) for line in path.read_text().splitlines()]


def build(stage, k01, tgoskits, out, shell_tool=None, shell_sha256=None):
    if out.exists() or out.is_symlink():
        raise ValueError(f"refusing existing output: {out}")
    files = {}
    for sha, rel in manifest(tgoskits / "target/os125/a8.deps.sha256", DEPS):
        src = k01 / ("overlay" if rel.startswith("usr/") else "gnu-replay") / rel
        verify(src, sha)
        files[rel] = src
    for sha, rel in manifest(stage / "SHA256SUMS", APPS):
        src = stage / "payload" / rel
        verify(src, sha)
        files["opt/k03/sw/" + rel] = src
    files["opt/k03/SHA256SUMS"] = stage / "SHA256SUMS"
    files["opt/k03/config_http"] = stage.parent / "config_http"
    for name in ("session.sh", "config.sh"):
        files["opt/k03/" + name] = HERE / name
    for name in ("title-fonts.conf", "fc-match"):
        files["opt/autoos-tests/" + name] = HERE.parent / "autoos-counter" / name
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".k03-disk-") as tmp:
        root = Path(tmp)
        if shell_tool is not None or shell_sha256 is not None:
            if not shell_tool or not shell_sha256:
                raise ValueError("require both --shell-tool and --shell-sha256")
            verify(shell_tool, shell_sha256)
            files["opt/k03/bin/k03-shell"] = shell_tool.absolute()
            (root / "shell.sha256").write_text(f"{shell_sha256}  bin/k03-shell\n")
            files["opt/k03/shell.sha256"] = root / "shell.sha256"
        disk = root / "session.img"
        shutil.copyfile(tgoskits / "target/axbuild/rootfs/rootfs-x86_64-alpine.img", disk)
        verify(disk, BASE)
        lines, seen = [], {"/", "/opt", "/usr", "/usr/local"}
        for rel, src in sorted(files.items()):
            target = Path("/") / rel
            if not re.fullmatch(r"[A-Za-z0-9.+_/-]+", str(src)) or not src.is_file():
                raise ValueError(f"use plain absolute Linux paths: {src}")
            for p in reversed(target.parents):
                if str(p) not in seen:
                    seen.add(str(p))
                    lines.append(f"mkdir {p}")
            lines.append(f"write {src} {target}")
            if rel.endswith(("/fc-match", "/config_http", "/ld-linux-x86-64.so.2")) or "/bin/" in rel:
                lines.append(f"set_inode_field {target} mode 0100555")
        result = subprocess.run(["debugfs", "-w", "-f", "-", disk], input="\n".join(lines) + "\n",
                                text=True, capture_output=True, check=True)
        errors = [s for s in result.stderr.splitlines() if not s.startswith("debugfs ")]
        if errors or result.stdout.count("Allocated inode:") != len(files):
            raise RuntimeError(f"debugfs: {errors[:5]} {result.stdout[-200:]}")
        receipt = "".join(f"{digest(path)}  {rel}\n" for rel, path in sorted(files.items()))
        (root / "overlay.sha256").write_text(receipt)
        (root / "image.sha256").write_text(f"{digest(disk)}  session.img\n")
        root.rename(out)
    print(f"prepared {out} with {len(files)} files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("stage", "k01", "tgoskits", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--shell-tool", type=Path)
    parser.add_argument("--shell-sha256")
    build(**vars(parser.parse_args()))
