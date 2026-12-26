#!/usr/bin/env python3
"""Create a separate SFS negative control using the original Counter's first block."""
import hashlib
import mmap
import sys
from pathlib import Path

src, counter, dst = map(Path, sys.argv[1:])
elf = counter.read_bytes()
if hashlib.sha256(elf).hexdigest() != "407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f":
    raise SystemExit("unexpected Counter")
with src.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as img:
    pos = img.find(elf[:4096])
    if pos < 0 or pos % 4096 or pos != img.rfind(elf[:4096]):
        raise SystemExit("expected one matching first block in SFS")
    pos += 15  # ELF e_ident padding. Keep magic, class, ABI and entry intact.
    with dst.open("xb") as out:
        out.write(img[:pos])
        out.write(bytes([img[pos] ^ 1]))
        out.write(img[pos + 1:])
    print("offset", pos, "source", hashlib.sha256(img).hexdigest(),
          "negative", hashlib.sha256(dst.read_bytes()).hexdigest())
