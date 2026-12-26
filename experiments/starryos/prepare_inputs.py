#!/usr/bin/env python3
"""Verify the frozen D06 pack and a separately pinned Auto ELF, then stage K-01."""

import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_d06_candidate as d06

FREEZE = ROOT / "docs/reports/plan-109-freeze.json"
NATIVE = "hello-ac.elf"
ELF_HEADER = struct.Struct("<16sHHIQQQIHHHHHH")
PROGRAM_HEADER = struct.Struct("<IIQQQQQQ")


def check_native(path, expected):
    """Require a static x86-64 ET_EXEC with a file-backed executable entry."""
    d06.check_hex(expected, "invalid native SHA-256")
    d06.require(path.is_file() and not path.is_symlink(), f"missing or linked native ELF: {path}")
    size = path.stat().st_size
    with path.open("rb") as stream:
        d06.require(size >= ELF_HEADER.size, "native ELF header truncated")
        ident, kind, machine, version, entry, phoff, _, _, ehsize, entsize, count, *_ = (
            ELF_HEADER.unpack(stream.read(ELF_HEADER.size))
        )
        d06.require(ident[:7] == b"\x7fELF\x02\x01\x01" and kind == 2 and machine == 62
                    and version == 1, "expected little-endian x86_64 ET_EXEC")
        d06.require(ehsize == ELF_HEADER.size and entsize == PROGRAM_HEADER.size
                    and phoff >= ehsize and count > 0 and phoff + count * entsize <= size,
                    "invalid native program header table")
        stream.seek(phoff)
        found_entry = False
        for _ in range(count):
            typ, flags, offset, addr, _, filesz, memsz, _ = PROGRAM_HEADER.unpack(stream.read(entsize))
            d06.require(typ not in (2, 3), "native ELF has PT_DYNAMIC or PT_INTERP")
            if typ == 1:  # PT_LOAD
                d06.require(filesz <= memsz and offset + filesz <= size, "invalid native PT_LOAD")
                if flags & 1 and addr <= entry < addr + filesz:
                    found_entry = True
        d06.require(entry and found_entry, "native entry outside executable PT_LOAD")
    d06.require(d06.digest(path) == expected, "native ELF digest mismatch")


def prepare(pack_dir, native, native_sha256, out):
    d06.require(not out.exists() and not out.is_symlink(), f"output already exists: {out}")
    d06.require(not out.resolve().is_relative_to(pack_dir.resolve()), "output inside frozen pack")
    check_native(native, native_sha256)
    freeze = d06.read_json(FREEZE)
    d06.check_shape(freeze)
    d06.require(freeze["candidate"] == "d06-r05", "expected D06 r05")
    archive = freeze["pack"]
    d06.check_file(pack_dir / archive["file"], archive["size"], archive["sha256"], "pack archive")
    stage = pack_dir / "stage"
    index = d06.check_stage(stage, freeze)
    counter = index["apps"]["counter"]
    folder = counter["package_dir"]
    executables = {NATIVE, index["host"]["ui_desktop"], index["host"]["rqhost_tool"],
                   f"{folder}/{counter['entry']}"}
    files = {NATIVE: native_sha256}
    for key, meta in index["files"].items():
        rel = key.removeprefix("payload/")
        if rel in executables or rel == counter["release_file"] or rel.startswith(folder + "/"):
            files[rel] = meta["sha256"]

    # Only publish a complete, re-hashed copy. The source directory remains read-only.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".starry-") as temp:
        bundle = Path(temp) / "inputs"
        for rel, expected in sorted(files.items()):
            source = native if rel == NATIVE else stage / "payload" / rel
            dest = bundle / "payload" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            d06.require(d06.digest(dest) == expected, f"staged digest mismatch: {rel}")
            dest.chmod(0o755 if rel in executables else 0o644)
        manifest = {
            "schema": "autoos.starry.inputs/1",
            "candidate": freeze["candidate"],
            "platform": freeze["platform"],
            "index_sha256": freeze["index"]["sha256"],
            "pack_sha256": archive["sha256"],
            "files": files,
        }
        (bundle / "inputs.json").write_bytes((json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode())
        (bundle / "SHA256SUMS").write_bytes(
            "".join(f"{digest}  {rel}\n" for rel, digest in sorted(files.items())).encode("ascii")
        )
        bundle.rename(out)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", required=True, type=Path, help="D06 r05 directory with stage/ and archive")
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--native-sha256", required=True, help="expected digest from the trusted Auto build")
    parser.add_argument("--out", required=True, type=Path, help="new directory under an existing parent")
    args = parser.parse_args()
    try:
        manifest = prepare(args.pack_dir, args.native, args.native_sha256, args.out)
    except (ValueError, OSError, KeyError, TypeError, struct.error) as error:
        print(f"REJECT: {error}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
