#!/usr/bin/env python3
"""Build the private D06 software-rendering overlay from pinned Nix outputs.

Run on Linux with a fresh OUTPUT directory. An exported copy of /nix/store
may be supplied with --store. Source /opt/autoos-gnu/env.sh only for the
client, its launcher and RQHost, never for Weston or the guest session.
"""

import argparse
import hashlib
from pathlib import Path
import tempfile


PREFIX = Path("opt/autoos-gnu")
LOADER = "ld-linux-x86-64.so.2"
ENV = """export LD_LIBRARY_PATH=/opt/autoos-gnu/lib
export FONTCONFIG_FILE=/opt/autoos-gnu/fonts.conf
export XKB_CONFIG_ROOT=/opt/autoos-gnu/share/xkeyboard-config-2
export XCOMPOSEFILE=/opt/autoos-gnu/share/X11/locale/en_US.UTF-8/Compose
export XDG_DATA_DIRS=/opt/autoos-gnu/share:/usr/local/share:/usr/share
export LOCPATH=/opt/autoos-gnu/lib/locale
export LANG=C.UTF-8
export ICED_BACKEND=tiny-skia
"""
FONTS = """<?xml version="1.0"?>
<fontconfig>
  <dir>/opt/autoos-gnu/share/fonts</dir>
  <cachedir prefix="xdg">fontconfig</cachedir>
  <alias><family>sans-serif</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>monospace</family><prefer><family>DejaVu Sans Mono</family></prefer></alias>
</fontconfig>
"""


def install(source, dest, executable=False):
    # Store entries such as SONAME aliases become ordinary guest files.
    data = source.read_bytes()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as out:
        out.write(data)
    dest.chmod(0o755 if executable else 0o644)
    return hashlib.sha256(data).hexdigest()


def copy_entry(source, relative, output):
    target = output / PREFIX / relative
    if source.is_dir():
        # Directory pins hash a sorted list of SHA256, two spaces and relative name.
        records = []
        for path in sorted(source.rglob("*")):
            if path.is_file():
                name = path.relative_to(source)
                digest = install(path, target / name)
                records.append(f"{digest}  {name}\n")
        return hashlib.sha256("".join(records).encode()).hexdigest()
    if relative.name == LOADER:
        target = output / "lib64" / LOADER
    return install(source, target, relative.parent == Path("lib"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--store", type=Path, default=Path("/nix/store"))
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error(f"choose a fresh output path: {args.output}")

    pins = Path(__file__).with_suffix(".sha256").read_text().splitlines()
    with tempfile.TemporaryDirectory(dir=args.output.parent) as work:
        overlay = Path(work) / "root"
        for row in pins:
            expected, path = row.split()
            store_path = Path(path).relative_to("/nix/store")
            source = args.store / store_path
            if not source.exists():
                parser.error(f"missing pinned Nix input: {source}")
            relative = store_path.relative_to(store_path.parts[0])
            if copy_entry(source, relative, overlay) != expected:
                parser.error(f"SHA-256 mismatch: {source}")

        (overlay / PREFIX / "env.sh").write_text(ENV)
        (overlay / PREFIX / "fonts.conf").write_text(FONTS)
        overlay.rename(args.output)


if __name__ == "__main__":
    main()
