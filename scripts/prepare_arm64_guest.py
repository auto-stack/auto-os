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

from probe_arm64_guest import DISTRO, LOCK, SCOPE, capture, digest, new_round, require, write_json

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = "experiments/aunix-arm64"
BUNDLE_MANIFEST_SCHEMA = "auto-os/arm64-guest-bundle-manifest/1"
SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VALID_KINDS = ("app", "tool", "service", "sidecar")
VALID_BUILD_KINDS = ("spark-to-aunix-arm64-target", "spark-arm64-dev")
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


def _safe_rel(value, label):
    require(isinstance(value, str) and value and not value.startswith("/") and "\\" not in value,
            f"unsafe {label}: {value}")
    parts = value.split("/")
    require(all(SAFE_NAME_RE.fullmatch(part) for part in parts), f"unsafe {label}: {value}")
    return "/".join(parts)


def _inside_scope(path_str, label):
    require(isinstance(path_str, str) and path_str, f"missing {label}")
    path = Path(path_str)
    require(path.is_absolute() and ".." not in path.parts, f"non-absolute {label}: {path_str}")
    root = SCOPE.resolve(strict=True)
    resolved = path.resolve(strict=True)
    require(resolved == path and resolved.is_relative_to(root), f"{label} outside scope: {path}")
    require(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
            f"unsafe {label}: {path}")
    return path


def _inspect_arm64_elf(path, expected_sha, expected_interp=None, required_needed=("libc.so.6",)):
    payload = path.read_bytes()
    actual_sha = hashlib.sha256(payload).hexdigest()
    require(actual_sha == expected_sha, f"ELF digest mismatch for {path.name}")
    require(payload[:6] == b"\x7fELF\x02\x01" and payload[18:20] == b"\xb7\x00",
            f"wrong ELF architecture for {path.name}")
    info = capture("readelf", "-lWd", str(path))
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", info)
    interp_match = re.search(r"Requesting program interpreter:\s*([^\]]+)\]", info)
    interp = interp_match.group(1) if interp_match else None
    if expected_interp is not None:
        require(interp == expected_interp,
                f"wrong interpreter for {path.name}: {interp} != {expected_interp}")
    for lib_name in required_needed:
        require(lib_name in needed, f"missing library {lib_name} in {path.name}")
    return payload, interp, needed


def verified_app_bundle_manifest(manifest_path):
    mpath = _inside_scope(str(manifest_path), "bundle manifest")
    manifest = json.loads(mpath.read_bytes())
    require(isinstance(manifest, dict) and manifest.get("schema") == BUNDLE_MANIFEST_SCHEMA,
            "wrong bundle manifest schema")
    require(manifest.get("distro_commit") == DISTRO, "wrong distro_commit in bundle manifest")
    require(manifest.get("nixpkgs_lock_sha256") == LOCK, "wrong nixpkgs_lock_sha256 in bundle manifest")
    artifacts = manifest.get("artifacts")
    require(isinstance(artifacts, dict) and artifacts, "empty artifacts in bundle manifest")

    staged_files = {}
    sanitized_artifacts = {}
    seen_entries = set()
    for name, spec in sorted(artifacts.items()):
        require(SAFE_NAME_RE.fullmatch(name), f"unsafe artifact name: {name}")
        require(isinstance(spec, dict), f"invalid artifact entry: {name}")
        kind = spec.get("kind")
        build_kind = spec.get("build_kind")
        require(kind in VALID_KINDS, f"invalid kind for {name}: {kind}")
        require(build_kind in VALID_BUILD_KINDS, f"invalid build_kind for {name}: {build_kind}")
        require(spec.get("arch") == "aarch64" and spec.get("abi") == "aarch64-unknown-linux-gnu",
                f"wrong arch/abi for {name}")
        entry = _safe_rel(spec.get("entry"), f"entry for {name}")
        require(entry not in seen_entries, f"duplicate entry: {entry}")
        seen_entries.add(entry)
        elf_sha = spec.get("elf_sha256")
        source_sha = spec.get("source_sha256")
        require(isinstance(elf_sha, str) and SHA256_RE.fullmatch(elf_sha),
                f"invalid elf_sha256 for {name}")
        require(isinstance(source_sha, str) and SHA256_RE.fullmatch(source_sha),
                f"invalid source_sha256 for {name}")

        path = _inside_scope(spec.get("path"), f"artifact path for {name}")
        required_needed = tuple(spec.get("required_needed", ["libc.so.6"]))
        expected_interp = spec.get("expected_interp")
        payload, interp, needed = _inspect_arm64_elf(path, elf_sha, expected_interp, required_needed)

        release_sha = spec.get("release_sha256")
        if kind == "app":
            app_id = spec.get("app_id")
            require(isinstance(app_id, str) and SAFE_NAME_RE.fullmatch(app_id),
                    f"invalid app_id for {name}")
            if spec.get("release_path") or spec.get("manifest_path"):
                rpath = _inside_scope(spec.get("release_path"), f"release_path for {name}")
                pmpath = _inside_scope(spec.get("manifest_path"), f"manifest_path for {name}")
                require(isinstance(release_sha, str) and SHA256_RE.fullmatch(release_sha)
                        and digest(rpath) == release_sha, f"release digest mismatch for {name}")
                rel = json.loads(rpath.read_bytes())
                pm = json.loads(pmpath.read_bytes())
                require(rel.get("manifest_sha256") == digest(pmpath),
                        f"manifest digest mismatch for {name}")
                require(rel.get("app_id") == pm.get("app_id") == app_id
                        and rel.get("arch") == pm.get("arch") == "aarch64"
                        and rel.get("abi") == pm.get("abi") == "aarch64-unknown-linux-gnu"
                        and rel.get("elf_sha256") == pm.get("elf_sha256") == elf_sha
                        and rel.get("source_sha256") == pm.get("source_sha256") == source_sha,
                        f"receipt mismatch for {name}")

        sidecars = spec.get("sidecars", [])
        require(isinstance(sidecars, list), f"invalid sidecars for {name}")
        staged_files["os111/raw/" + entry] = payload
        sanitized_artifacts[name] = {
            "kind": kind,
            "app_id": spec.get("app_id"),
            "track": spec.get("track"),
            "build_kind": build_kind,
            "arch": "aarch64",
            "abi": "aarch64-unknown-linux-gnu",
            "entry": entry,
            "elf_sha256": elf_sha,
            "source_sha256": source_sha,
            "release_sha256": release_sha,
            "interp": interp,
            "needed": needed,
            "wrap": bool(spec.get("wrap", False)),
            "render_modes": list(spec.get("render_modes", [])),
            "sidecars": sidecars,
        }

    # Verify every declared sidecar exists and matches its hash.
    for name, art in sanitized_artifacts.items():
        for sc in art["sidecars"]:
            sc_entry = _safe_rel(sc.get("entry"), f"sidecar entry for {name}")
            sc_sha = sc.get("elf_sha256")
            matches = [a for a in sanitized_artifacts.values()
                       if a["kind"] == "sidecar" and a["entry"] == sc_entry]
            require(len(matches) == 1 and matches[0]["elf_sha256"] == sc_sha,
                    f"missing or mismatched sidecar {sc_entry} for {name}")

    sanitized_manifest = {
        "schema": BUNDLE_MANIFEST_SCHEMA,
        "distro_commit": DISTRO,
        "nixpkgs_lock_sha256": LOCK,
        "build_host": manifest.get("build_host", {}),
        "toolchain": manifest.get("toolchain", {}),
        "artifacts": sanitized_artifacts,
    }
    staged_files["os111-manifest.json"] = (
        json.dumps(sanitized_manifest, indent=2, sort_keys=True) + "\n"
    ).encode()
    return staged_files, sanitized_manifest


def inputs(counter, app_bundle_manifest=None):
    dist = committed(SCOPE / "auto-os-distro", DISTRO, INPUTS)
    rev = capture("git", "-C", str(ROOT), "rev-parse", "HEAD").strip()
    experiment = committed(
        ROOT, rev,
        [EXPERIMENT + "/" + f for f in ("flake.nix", "guest.nix", "session.sh", "os111-session.sh")],
    )
    files = {"upstream/" + path: value for path, value in dist.items()}
    files["flake.lock"] = dist["flake.lock"]
    files.update({Path(path).name: data for path, data in experiment.items()})
    url = json.loads(files["flake.lock"])["nodes"]["nixpkgs"]["locked"]["url"]
    require(all(url.encode() in files[k] for k in ("flake.nix", "upstream/flake.nix")),
            "lock and flake URLs differ")
    source = {"distro": DISTRO, "experiment": rev}
    if counter:
        files["counter"], source["counter"] = verified_counter(counter)
    if app_bundle_manifest:
        extra, os111_meta = verified_app_bundle_manifest(app_bundle_manifest)
        files.update(extra)
        source["os111_artifacts"] = sorted(os111_meta["artifacts"].keys())
    source["sha256"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    return source, files


def verify(directory, source):
    require(directory.parent == SCOPE and directory.resolve(strict=True) == directory,
            "outside guest scope")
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
    parser.add_argument("--app-bundle-manifest", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    source, files = inputs(args.counter_release_sha256, args.app_bundle_manifest)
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
