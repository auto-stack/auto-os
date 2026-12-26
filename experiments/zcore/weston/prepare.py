#!/usr/bin/env python3
"""Stage a standalone diagnostic tree from local Ubuntu 22.04 files."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weston", type=Path, help="extracted Ubuntu Weston 9 packages")
    parser.add_argument("init", type=Path, help="prebuilt static PIE")
    parser.add_argument("output", type=Path, help="new output directory")
    args = parser.parse_args()
    w = args.weston.resolve(strict=True)
    root = args.output
    root.mkdir()
    for name in ("bin", "dev", "etc", "proc", "root", "run", "sys", "tmp"):
        (root / name).mkdir()
    lib = Path("usr/lib/x86_64-linux-gnu")
    loader = Path("lib64/ld-linux-x86-64.so.2")
    pending = {
        Path("bin/weston-init"): args.init,
        Path("usr/bin/weston"): w / "usr/bin/weston",
        lib / "libweston-9/fbdev-backend.so": w / lib / "libweston-9/fbdev-backend.so",
        lib / "weston/kiosk-shell.so": w / lib / "weston/kiosk-shell.so",
        loader: Path("/") / loader,
    }
    seen = set()
    while pending:
        rel, source = pending.popitem()
        if rel in seen:
            continue
        seen.add(rel)
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        dest.chmod(0o755)
        print(f"{digest(source)}  {source} -> /{rel}")
        info = subprocess.check_output(["readelf", "-ldW", dest], text=True,
                                       env={**os.environ, "LC_ALL": "C"})
        if rel == Path("usr/bin/weston") and f"interpreter: /{loader}]" not in info:
            raise ValueError("unexpected Weston interpreter")
        for soname in re.findall(r"\(NEEDED\).*?\[(.*?)\]", info):
            if soname == loader.name:
                continue
            if not re.fullmatch(r"[a-zA-Z0-9_.+-]+", soname):
                raise ValueError(soname)
            paths = (w / lib / "weston", w / lib, Path("/") / lib,
                     Path("/lib/x86_64-linux-gnu"))
            source = next((p / soname for p in paths if (p / soname).is_file()), None)
            if source is None:
                raise FileNotFoundError(soname)
            relname = lib / ("weston" if source.parent == paths[0] else "") / soname
            if relname not in seen:
                pending[relname] = source
    # Follow the three distribution XKB aliases as ordinary copies.
    shutil.copytree("/usr/share/X11/xkb", root / "usr/share/X11/xkb", symlinks=False)
    if any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("unexpected link in output")
    print(f"Copied {len(seen)} ELF files and the Ubuntu XKB data")


if __name__ == "__main__":
    main()
