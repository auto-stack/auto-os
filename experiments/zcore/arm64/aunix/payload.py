"""Pack and read back only the native Aunix payload for a read-only virtio disk."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import P, scope, sha, require


def pack(source, out):
    scope()
    require(source.is_relative_to(P) and source.resolve(strict=True) == source
            and out.parent == P, "outside guest scope")
    names = ("bin/supervise", "bin/hello-ac.elf", "marker")
    with tempfile.TemporaryDirectory(dir=P, prefix="aunix-") as work:
        root = Path(work, "files")
        (root / "bin").mkdir(parents=True)
        for name in names:
            path = source / name
            require(path.resolve(strict=True) == path and path.is_file(), f"unsafe input: {path}")
            shutil.copyfile(path, root / name)
            (root / name).chmod(0o444 if name == "marker" else 0o555)
        require((root / "marker").read_bytes() in (b"OS153_EMBEDDED", b"OS153_EMBEDDED\n"),
                "wrong marker")
        with out.open("xb") as disk:
            disk.truncate(16 * 1024 * 1024)
        subprocess.run(["mke2fs", "-q", "-t", "ext4", "-O", "^has_journal", "-L", "os153",
                        "-d", root, out], check=True)
        out.chmod(0o400)
        subprocess.run(["e2fsck", "-fn", out], check=True)
        for name in names:
            data = subprocess.check_output(["debugfs", "-R", f"cat /{name}", out])
            require(data == (source / name).read_bytes(), f"readback mismatch: {name}")
            print(sha(source / name), name)
    print(sha(out), out)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pack(args.source, args.out)
