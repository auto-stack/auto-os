#!/usr/bin/env python3
"""Verify Route 3 Unified AutoOS RTOS (kernel.at) + AutoUI LVGL (tab5_suite.at) artifacts:
 - Freestanding symbol closure (zero FreeRTOS/libc leaks in P4, C6, and S3 objects)
 - Unified multi-task host simulation output & deterministic PPM->PNG frames."""
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

FORBIDDEN_UNDEF = {
    "printf", "fprintf", "puts", "fopen", "malloc", "calloc", "realloc", "free",
    "vTaskStartScheduler", "xTaskCreate", "xQueueCreate", "vTaskDelay",
}

def check_nm(nm_bin: str, obj: Path) -> list[str]:
    out = subprocess.check_output([nm_bin, "-u", str(obj)], text=True)
    bad = []
    for line in out.splitlines():
        parts = line.split()
        sym = parts[-1] if parts else ""
        if sym in FORBIDDEN_UNDEF:
            bad.append(f"{obj.name}:{sym}")
    return bad

def ppm_to_png(ppm_path: Path, png_path: Path) -> None:
    raw = ppm_path.read_bytes()
    idx = 0
    tokens = []
    while len(tokens) < 4:
        while idx < len(raw) and raw[idx] in b" \t\r\n":
            idx += 1
        start = idx
        while idx < len(raw) and raw[idx] not in b" \t\r\n":
            idx += 1
        tokens.append(raw[start:idx].decode("ascii"))
    idx += 1  # single whitespace byte after maxval
    w, h = int(tokens[1]), int(tokens[2])
    rgb = raw[idx:idx + w * h * 3]
    stride = w * 3
    scanlines = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(scanlines, 6)) + chunk(b"IEND", b"")
    png_path.write_bytes(png)

def main() -> int:
    if len(sys.argv) < 2:
        print("usage: verify_unified.py <unified_out_dir>", file=sys.stderr)
        return 2
    out = Path(sys.argv[1]).resolve()
    sim = out / "host/host_rtos_lvgl_sim"
    frames_dir = out / "frames"
    if not sim.is_file():
        print(f"missing simulator binary: {sim}", file=sys.stderr)
        return 1

    # 1. Re-run unified simulator and verify PASS marker
    run = subprocess.run([str(sim), str(frames_dir)], capture_output=True, text=True, check=True)
    line = run.stdout.strip()
    if not line.startswith("UNIFIED_RTOS_LVGL_PASS "):
        print(f"unexpected sim output: {line}", file=sys.stderr)
        return 1

    # 2. Convert PPM frames to PNG for visual inspection
    expected_ppms = [
        "unified_01_launcher.ppm",
        "unified_02_calculator.ppm",
        "unified_03_stopwatch.ppm",
        "unified_04_weather.ppm",
        "unified_05_minesweeper.ppm",
    ]
    pngs = []
    for name in expected_ppms:
        p = frames_dir / name
        if not p.is_file() or p.stat().st_size < 1280 * 720 * 3:
            print(f"invalid frame: {p}", file=sys.stderr)
            return 1
        png = p.with_suffix(".png")
        ppm_to_png(p, png)
        if png.is_file():
            pngs.append(png.name)

    # 3. Audit undefined symbols in freestanding P4, C6, and S3 objects
    leaks = []
    obj_names = ["generated.o", "observe.o", "app_gen.o", "rtos_ui_bridge.o"]
    for arch, nm_bin in (
        ("p4", "riscv32-esp-elf-nm"),
        ("c6", "riscv32-esp-elf-nm"),
        ("s3", "xtensa-esp32s3-elf-nm"),
    ):
        arch_dir = out / arch
        for name in obj_names:
            obj = arch_dir / name
            if not obj.is_file():
                print(f"missing object: {obj}", file=sys.stderr)
                return 1
            leaks.extend(check_nm(nm_bin, obj))

    if leaks:
        print(f"FORBIDDEN SYMBOL LEAKS: {leaks}", file=sys.stderr)
        return 1

    report = {
        "status": "PASS",
        "sim_line": line,
        "frames_png": pngs,
        "architectures_audited": ["host", "esp32s3", "esp32p4", "esp32c6"],
        "objects_per_arch": obj_names,
        "symbol_leaks": leaks,
    }
    (out / "verify_summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
