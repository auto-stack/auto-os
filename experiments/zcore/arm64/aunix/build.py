"""Build OS-103's locked COSMIC image with a serial native-test service."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE.parent), str(ROOT / "scripts")]
from common import P, scope
import probe_arm64_guest as probe
from prepare_arm64_guest import INPUTS, committed, verify
from probe_arm64_guest import DESKTOP, DISTRO, LOCK, SCOPE, digest, new_round, require, write_json

BASE = "f69d179e3163c5d8c98ed1176a98633e7f4c5033"


def inputs():
    distro = committed(SCOPE / "auto-os-distro", DISTRO, INPUTS)
    files = {"upstream/" + path: data for path, data in distro.items()}
    files["flake.lock"] = distro["flake.lock"]
    # Keep the original guest and flake intact, adding just one module.
    for name in ("flake.nix", "guest.nix", "session.sh", "os111-session.sh"):
        path = "experiments/aunix-arm64/" + name
        data = subprocess.check_output(["git", "--no-replace-objects", "show", f"{BASE}:{path}"],
                                       cwd=ROOT)
        require((ROOT / path).read_bytes() == data, f"changed OS-103 input: {name}")
        files["os103.nix" if name == "guest.nix" else name] = data
    files["guest.nix"] = (HERE / "guest.nix").read_bytes()
    sums = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    require(sums["flake.lock"] == LOCK and sums["upstream/modules/desktop-cosmic.nix"] == DESKTOP,
            "unexpected Aunix lock or desktop")
    return dict(distro=DISTRO, experiment=BASE, sha256=sums), files


def build(out, dry_run):
    scope()
    require(SCOPE == P, "set ARM64_GUEST_SCOPE to the PLAN-153 directory")
    source, files = inputs()
    if dry_run:
        new_round(out)
        for name, data in files.items():
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        write_json(out / "source.json", source)
    verify(out, source)
    # arm64_private.sh gives Nix only the export, private home/tmp and store.
    env = dict(HOME=str(Path.home()), PATH="/usr/bin:/bin", ARM64_GUEST_SCOPE=str(SCOPE), F=str(out))
    argv = ["bash", "scripts/arm64_private.sh", "nix", "build", "--no-link",
            "--no-write-lock-file", "--dry-run" if dry_run else "--print-out-paths",
            f"path:{out}#packages.aarch64-linux.cosmic"]
    print(json.dumps(argv), flush=True)
    result = subprocess.check_output(argv, env=env, text=True, cwd=ROOT)
    if dry_run:
        return
    verify(out, inputs()[0])
    store = result.strip()
    require(re.fullmatch(r"/nix/store/[0-9a-z]{32}-os103-cosmic", store), "unexpected output")
    # Read the identical store outside bwrap. Only the host prefix changes.
    probe.STORE = SCOPE / "root-nix/store"
    bundle = probe.STORE / Path(store).name
    source_sha = digest(out / "source.json")
    meta, sums = probe.validate_bundle(bundle, "cosmic", source_sha)
    receipt = dict(bundle=str(bundle), sha256=sums, init=meta["init"], source_sha256=source_sha,
                   distro=DISTRO, lock=LOCK, desktop=DESKTOP, export=str(out))
    write_json(SCOPE / "aunix-base.json", receipt)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    build(args.export, args.dry_run)
