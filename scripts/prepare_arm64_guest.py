#!/usr/bin/env python3
"""Export only committed experiment files and the selected Aunix closure inputs."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from probe_arm64_guest import SCOPE, capture, digest, new_round, require, write_json

DISTRO = "1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee"
ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = "experiments/aunix-arm64"
INPUTS = (
    "flake.nix", "flake.lock", "profiles/target.nix", "modules/desktop-cosmic.nix",
    "modules/branding.nix", "modules/software-baseline.nix", "modules/input-method.nix",
    "modules/vmware-guest.nix", "software/catalog.nix", "branding/shared", "branding/UPSTREAM.md",
)


def committed(repo, revision, paths):
    require(repo.resolve(strict=True) == repo, "noncanonical checkout")
    git = ("git", "--no-replace-objects", "-C", str(repo))
    require(capture(*git, "rev-parse", "--show-toplevel").strip() == str(repo)
            and capture(*git, "rev-parse", "HEAD").strip() == revision, "wrong checkout")
    require(not capture(*git, "status", "--porcelain", "--untracked-files=all"), "dirty checkout")
    entries = capture(*git, "ls-tree", "-rz", revision, "--", *paths)
    blobs = {}
    for line in entries.rstrip("\0").split("\0"):
        meta, name = line.split("\t")
        mode, kind, identity = meta.split()
        require(mode in ("100644", "100755") and kind == "blob", f"not a regular blob: {name}")
        data = subprocess.check_output([*git, "cat-file", "blob", identity], timeout=10)
        require((repo / name).resolve(strict=True) == repo / name
                and (repo / name).read_bytes() == data, f"changed input: {name}")
        blobs[name] = data
    for name in paths:
        require(any(p == name or p.startswith(name + "/") for p in blobs), f"missing: {name}")
    return blobs


def verified_counter(expected):
    folder = SCOPE / "candidate"
    package = folder / "counter"
    receipt = folder / "counter.release.json"
    manifest = package / "package-manifest.json"
    elf = package / "bin/autonix-counter"
    for path in (receipt, manifest, elf):
        require(path.resolve(strict=True) == path and path.is_file(), "unsafe Counter input")
    require(digest(receipt) == expected, "Counter release digest mismatch")
    release = json.loads(receipt.read_bytes())
    data = json.loads(manifest.read_bytes())
    require(release["schema"] == "auto.release/1"
            and release["signature_status"] == "spark-arm64-dev-unsigned"
            and release["manifest_sha256"] == digest(manifest), "wrong Counter release")
    require(data["schema"] == "auto.app/1" and data["engine"] == "a2r"
            and data["app_id"] == "counter" and data["arch"] == "aarch64"
            and data["abi"] == "aarch64-unknown-linux-gnu"
            and data["entry"] == "bin/autonix-counter" and "independent" in data["render_modes"]
            and re.fullmatch("[0-9a-f]{64}", data["source_sha256"])
            and all(data[k] == release[k] for k in ("app_id", "arch", "abi", "entry", "services",
                                                    "render_modes", "source_sha256", "elf_sha256")),
            "wrong Counter manifest")
    payload = elf.read_bytes()
    require(hashlib.sha256(payload).hexdigest() == data["elf_sha256"]
            and payload[:6] == b"\x7fELF\x02\x01" and payload[18:20] == b"\xb7\x00", "wrong Counter ELF")
    info = capture("readelf", "-lWd", str(elf))
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", info)
    require("Requesting program interpreter: /lib/ld-linux-aarch64.so.1]" in info
            and "libc.so.6" in needed, "missing ARM64 loader or dependencies")
    return payload, dict(release_sha256=expected, source_sha256=data["source_sha256"], needed=needed)


def inputs(counter):
    dist = committed(SCOPE / "auto-os-distro", DISTRO, INPUTS)
    rev = capture("git", "-C", str(ROOT), "rev-parse", "HEAD").strip()
    experiment = committed(ROOT, rev, [EXPERIMENT + "/" + f for f in ("flake.nix", "guest.nix")])
    files = {"upstream/" + path: value for path, value in dist.items()}
    files["flake.lock"] = dist["flake.lock"]
    files.update({Path(path).name: data for path, data in experiment.items()})
    url = json.loads(files["flake.lock"])["nodes"]["nixpkgs"]["locked"]["url"]
    require(all(url.encode() in files[k] for k in ("flake.nix", "upstream/flake.nix")),
            "lock and flake URLs differ")
    source = {"distro": DISTRO, "experiment": rev}
    if counter:
        files["counter"], source["counter"] = verified_counter(counter)
    source["sha256"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    return source, files


def verify(directory, source):
    require(directory.parent == SCOPE and directory.resolve(strict=True) == directory,
            "outside OS-103")
    expected = dict(source["sha256"])
    actual = {}
    for path in directory.rglob("*"):
        require(not path.is_symlink(), "link in export")
        if path.is_dir():
            continue
        require(path.is_file() and path.stat().st_nlink == 1, "non-regular export")
        if path == directory / "source.json":
            continue
        actual[path.relative_to(directory).as_posix()] = digest(path)
    require(actual == expected and json.loads((directory / "source.json").read_bytes()) == source,
            "export differs from committed inputs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--counter-release-sha256")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    source, files = inputs(args.counter_release_sha256)
    if not args.verify:
        new_round(args.out)
        for name, data in files.items():
            path = args.out / name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        write_json(args.out / "source.json", source)
    verify(args.out, source)
    print(json.dumps({"source_sha256": digest(args.out / "source.json"), "files": len(files),
                      "experiment": source["experiment"], "distro": DISTRO}))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
