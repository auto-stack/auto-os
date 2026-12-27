#!/usr/bin/env python3
"""Verify official AutoUI demos 001-008 via a2lvgl + LVGL v9.2.2 host simulator and export PNGs."""
import pathlib
import subprocess
import sys

def ppm_to_png(ppm_path: pathlib.Path, png_path: pathlib.Path) -> None:
    try:
        from PIL import Image
        with Image.open(ppm_path) as im:
            im.save(png_path)
    except Exception:
        import struct, zlib
        raw = ppm_path.read_bytes()
        parts = raw.split(None, 3)
        w, h = int(parts[1]), int(parts[2])
        rgb = parts[3]
        stride = w * 3
        scan = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(h))
        def chunk(tag: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        png = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scan, 6))
            + chunk(b"IEND", b"")
        )
        png_path.write_bytes(png)

def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_demos.py <out_dir>", file=sys.stderr)
        return 2
    out = pathlib.Path(sys.argv[1]).resolve()
    root = pathlib.Path(__file__).resolve().parent.parent
    res = subprocess.run(["bash", str(root / "scripts/prepare_demos.sh"), str(out)], check=True, text=True, capture_output=True)
    print(res.stdout, end="")

    frames = sorted((out / "frames").glob("*.ppm"))
    for ppm in frames:
        png = ppm.with_suffix(".png")
        ppm_to_png(ppm, png)
    print(f"EXPORTED_PNGS count={len(frames)} dir={out / 'frames'}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
