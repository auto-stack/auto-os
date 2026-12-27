"""Verify M-03/M-04 Tab5 Auto app + LVGL v9.2.2 host simulation, PNG frames, and P4/C6 cross-compile."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
import zlib

from elftools.elf.elffile import ELFFile


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def ppm_to_png(ppm_path: Path, png_path: Path):
    data = ppm_path.read_bytes()
    header_end = 0
    tokens = []
    i = 0
    while len(tokens) < 4:
        while data[i:i+1] in (b" ", b"\n", b"\r", b"\t"):
            i += 1
        j = i
        while data[j:j+1] not in (b" ", b"\n", b"\r", b"\t"):
            j += 1
        tokens.append(data[i:j])
        i = j
    header_end = i + 1
    require(tokens[0] == b"P6" and tokens[3] == b"255", f"bad ppm {ppm_path}")
    w, h = int(tokens[1]), int(tokens[2])
    rgb = data[header_end:]
    require(len(rgb) == w * h * 3, f"ppm pixel size mismatch {len(rgb)}")

    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xffffffff
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    png_path.write_bytes(png)
    return {"width": w, "height": h, "sha256": sha256(png).hexdigest()}


def check_rv32_obj(path: Path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        require(elf["e_machine"] == "EM_RISCV" and elf.elfclass == 32 and elf.little_endian, f"not RV32: {path}")
        require((elf["e_flags"] & 0x6) == 0, f"not ilp32 soft-float: {path}")
        undef = {s.name for s in elf.get_section_by_name(".symtab").iter_symbols()
                 if s.name and s["st_shndx"] == "SHN_UNDEF"}
        forbidden = [s for s in undef if s in {"malloc", "free", "printf", "puts", "fopen", "vTaskStartScheduler"}]
        require(not forbidden, f"forbidden host/RTOS symbol in {path.name}: {forbidden}")
    return {"sha256": sha256(path.read_bytes()).hexdigest(), "undef_count": len(undef)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("round", help="round name (e.g. r01)")
    args = parser.parse_args()
    out = args.artifacts.resolve()
    rdir = out / args.round
    rdir.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter_ns()

    run1_dir = rdir / "run1"
    run2_dir = rdir / "run2"
    drop_dir = rdir / "drop"
    for d in (run1_dir, run2_dir, drop_dir):
        d.mkdir()

    r1 = subprocess.run([out / "host/host_lvgl_sim", run1_dir], capture_output=True, text=True, timeout=15)
    require(r1.returncode == 0 and r1.stdout.startswith("OS126-UI PASS "), f"run1 failed: {r1.returncode} {r1.stdout} {r1.stderr}")
    r2 = subprocess.run([out / "host/host_lvgl_sim", run2_dir], capture_output=True, text=True, timeout=15)
    require(r2.returncode == 0 and r2.stdout == r1.stdout, f"nondeterministic replay: {r1.stdout!r} vs {r2.stdout!r}")

    drop = subprocess.run([out / "host/host_lvgl_drop", drop_dir], capture_output=True, text=True, timeout=10)
    require(drop.returncode != 0 and "control screen after Enter click" in drop.stderr,
            f"negative control not caught: rc={drop.returncode} err={drop.stderr}")

    frames = {}
    for name in ("frame_01_splash", "frame_02_control_light", "frame_03_control_dark_90", "frame_04_after_100_wakes"):
        p1 = run1_dir / f"{name}.ppm"
        p2 = run2_dir / f"{name}.ppm"
        require(p1.read_bytes() == p2.read_bytes(), f"frame bytes differ across runs: {name}")
        frames[name] = ppm_to_png(p1, rdir / f"{name}.png")

    cross = {}
    for chip in ("p4", "c6"):
        for obj in ("generated.o", "tab5_ui_gen.o", "app_port.o", "tab5_ui.o"):
            cross[f"{chip}/{obj}"] = check_rv32_obj(out / chip / obj)

    summary = {
        "status": "PASS",
        "elapsed_ns": time.perf_counter_ns() - start,
        "sim_output": r1.stdout.strip(),
        "negative_control": drop.stderr.strip(),
        "frames": frames,
        "rv32_cross_compile": cross,
        "generator": json.loads((out / "generator/receipt.json").read_bytes()),
    }
    (rdir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"UI-sim PASS ({summary['elapsed_ns'] / 1e9:.3f}s) {summary['sim_output']}")
    print(f"N-ui-drop PASS ({summary['negative_control']})")
    print(f"RV32-cross PASS ({len(cross)} objects verified soft-float ilp32, zero host/RTOS deps)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
