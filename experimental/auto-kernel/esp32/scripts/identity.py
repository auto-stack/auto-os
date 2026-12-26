"""Bind both builds to their inputs. Verification never prepares a missing build."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = json.loads((ROOT / "baseline/target.json").read_bytes())
OBJECTS = ["entry.o", "spin.o", "boot.o", "context.o", "blocking.o", "schedule.o", "observe.o", "generated.o"]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(ok, what):
    if not ok:
        raise ValueError(what)


def rom():
    return Path(shutil.which("qemu-system-xtensa")).resolve().parents[1] / "share/qemu/esp32s3_rev0_rom.bin"


def inputs():
    src = {str(f.relative_to(ROOT)): digest(f) for folder in ("baseline", "port", "scripts", "host", "../core")
           for f in (ROOT / folder).rglob("*") if f.is_file() and "__pycache__" not in f.parts}
    tools = {}
    for exe in ("xtensa-esp32s3-elf-gcc", "qemu-system-xtensa", "gcc", "esptool.py"):
        path = Path(shutil.which(exe) or exe)
        version = subprocess.check_output([exe, "version" if exe == "esptool.py" else "--version"],
                                          text=True).splitlines()[0]
        tools[exe] = {"sha256": digest(path), "version": version}
    require(TARGET["xtensa"] in tools["xtensa-esp32s3-elf-gcc"]["version"], "wrong Xtensa GCC")
    require(TARGET["qemu"] in tools["qemu-system-xtensa"]["version"], "wrong Espressif QEMU")
    require(tools["esptool.py"]["version"].endswith("v" + TARGET["esptool"]), "wrong esptool")
    return {"source": src, "tools": tools, "rom": digest(rom())}


def artifacts(out):
    gen = out / "generator"
    receipt = json.loads((gen / "receipt.json").read_bytes())
    for rel, expected in receipt["inputs_sha256"].items():
        require(digest(ROOT / "port/generator" / rel) == expected, f"stale generator input {rel}")
    for rel, expected in receipt["outputs_sha256"].items():
        require(digest(gen / rel) == expected, f"changed a2c output {rel}")
    require(digest(gen / "manifest.json") == receipt["manifest_sha256"], "changed a2c manifest")
    require(digest(gen / "combined.at") == receipt["combined_sha256"], "wrong Auto source")
    require(digest(gen / "Cargo.lock") == receipt["lock_sha256"], "wrong generator dependencies")
    paths = [gen / "receipt.json", out / "baseline/flash.bin", out / "baseline/sdkconfig"]
    paths += [out / "baseline/build" / f for f in ("config/sdkconfig.json", "project_description.json",
              "flash_args", "os126_freertos.elf", "os126_freertos.bin", "os126_freertos.map",
              "bootloader/bootloader.bin", "partition_table/partition-table.bin")]
    variants = ("masked", "corrupt", "lowbad", "early", "lost", "late",
                "batch", "wrap", "noyield", "softbad", "skip", "duplicate", "stale")
    images = ("own", "periodic", *variants)
    paths += [out / "port" / f for f in OBJECTS + ["switch.o", "replay", "bad_dispatch", "injected.a",
              "injected.o", "windowed.o", "host", "wrong_return"]]
    paths += [out / "port" / f"{name}.o" for name in variants]
    paths += [out / "port" / f"{name}.bin" for name in images]
    paths += [out / "port" / f"{name}.{ext}" for name in (*images, "forbidden")
              for ext in ("elf", "map", "dis", "readelf")]
    return {str(p.relative_to(out)): digest(p) for p in paths}


def check(out):
    manifest = json.loads((out / "prepared.json").read_bytes())
    require(inputs() == manifest["inputs"], "stale source or tools, rerun prepare.sh")
    require(artifacts(out) == manifest["artifacts"], "changed artifact, rerun prepare.sh")
    return manifest


if __name__ == "__main__":
    action, directory = sys.argv[1:]
    dest = Path(directory)
    pending = dest / "inputs.json"
    if action == "begin":
        pending.write_text(json.dumps(inputs(), indent=2))
    elif action == "seal":
        baseline = json.loads(pending.read_bytes())
        require(inputs() == baseline, "inputs changed during preparation")
        (dest / "prepared.json").write_text(json.dumps({
            "inputs": baseline, "artifacts": artifacts(dest),
            "commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip(),
        }, indent=2, sort_keys=True) + "\n")
    else:
        raise SystemExit("expected begin or seal")
