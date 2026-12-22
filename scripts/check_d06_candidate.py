#!/usr/bin/env python3
"""Verify the sealed OS-108 D06 release candidate against its freeze record.

Usage:
  check_d06_candidate.py FREEZE.json --stage STAGE_DIR [--iso ISO] [--pack PACK]
                          [--distro DISTRO_TREE] [--rollback ROLLBACK_ROOT]

Every supplied input must match the freeze record:
- the D06 index digest, file set and every payload digest;
- the six app identities (source, ELF, manifest, release) and native pieces;
- the host, 12 menus, 2 autostarts and empty service lists;
- the pack archive and ISO digests when their paths are given;
- the distro tree files (lock, flake, profiles, release modules, gates) when given;
- the D04 rollback inputs listed by its SHA256SUMS when given.

Read-only: never executes a contained program and never writes near the candidate.
Exit 0 only when everything supplied matches; mixed-generation freeze records are
rejected before any input is read.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

SCHEMA = "auto.os-d06-freeze/1"
INDEX_SCHEMA = "auto.os-d06/1"
PREVIOUS_INDEX_SCHEMA = "auto.os-d04/1"
PLATFORM = "x86_64-linux"
GENERATION = "D06"
PREVIOUS_GENERATION = "D04"
APPS = ("counter", "notes", "explorer", "term", "launcher", "config")
D04_APPS = ("counter", "notes")
D04_PATHS = {
    "bin/ui-desktop",
    "libexec/autoos/tools-checked-av/bin/auto-ui-tool",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON field: {key}")
        result[key] = value
    return result


def digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path, expected=None):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), f"missing or linked: {path}")
    raw = path.read_bytes()
    if expected is not None:
        require(sha256_bytes(raw) == expected, f"digest mismatch: {path}")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def check_hex(value, message):
    require(isinstance(value, str) and len(value) == 64
            and all(ch in "0123456789abcdef" for ch in value), message)


def check_shape(freeze):
    """Static freeze-record contract and two-generation separation."""
    require(freeze.get("schema") == SCHEMA, "unsupported freeze schema")
    require(freeze.get("generation") == GENERATION, "freeze is not a D06 record")
    require(freeze.get("platform") == PLATFORM, "unexpected freeze platform")
    require(isinstance(freeze.get("candidate"), str) and freeze["candidate"],
            "missing candidate id")
    distro = freeze["distro"]
    check_hex(distro.get("flake_lock_sha256"), "missing distro flake.lock digest")
    require(isinstance(distro.get("files"), dict) and distro["files"], "missing distro file set")
    for rel, sha in distro["files"].items():
        check_hex(sha, f"bad distro file digest: {rel}")
    require("flake.lock" in distro["files"], "distro file set lacks flake.lock")
    index = freeze["index"]
    require(index.get("schema") == INDEX_SCHEMA, "freeze index schema is not D06")
    check_hex(index.get("sha256"), "missing index digest")
    require(isinstance(index.get("payload_files"), int) and index["payload_files"] >= 31
            and index.get("menus") == 12 and index.get("autostart") == 2,
            "unexpected index fixture counts")
    sm = freeze["software_manager"]
    require(sm.get("host") == "libexec/autoos/bin/auto-install-ui-host"
            and sm.get("cli") == "libexec/autoos/bin/autonix-install"
            and sm.get("catalog") == "share/autoos/software/install-catalog.json"
            and sm.get("policy") == "share/autoos/software/policy.json",
            "unexpected software manager paths")
    for key in ("host_sha256", "cli_sha256", "catalog_sha256", "policy_sha256"):
        check_hex(sm.get(key), f"missing software manager {key}")
    require(isinstance(sm.get("catalog_revision"), str) and sm["catalog_revision"],
            "missing software catalog revision")
    desk = sm.get("desktop") or {}
    require(desk.get("file") == "autonix-install.desktop"
            and desk.get("exec") == "@STORE@/bin/autonix-install catalog", "unexpected software menu contract")
    check_hex(desk.get("sha256"), "missing software menu digest")
    iso = freeze["iso"]
    check_hex(iso.get("sha256"), "missing ISO digest")
    require(isinstance(iso.get("size"), int) and iso["size"] > 0, "missing ISO size")
    pack = freeze["pack"]
    check_hex(pack.get("sha256"), "missing pack digest")
    require(isinstance(pack.get("size"), int) and pack["size"] > 0, "missing pack size")
    host = freeze["host"]
    require(host.get("ui_desktop") == "bin/ui-desktop", "unexpected host path")
    check_hex(host.get("ui_desktop_sha256"), "missing host digest")
    check_hex(host.get("rqhost_tool_sha256"), "missing rqhost tool digest")
    native = freeze["native"]
    require(native.get("term_engine_file")
            == "share/autoos/packages/term/lib/libautoterm_core.so", "unexpected engine path")
    require(native.get("config_back_file")
            == "libexec/autoos/bin/auto-os-config-back-server", "unexpected config back path")
    require(native.get("config_back_port") == 17701
            and native.get("config_back_port_env") == "AUTOOS_BACK_PORT",
            "unexpected config back port contract")
    check_hex(native.get("term_engine_sha256"), "missing term engine digest")
    check_hex(native.get("config_back_sha256"), "missing config back digest")
    apps = freeze["apps"]
    require(set(apps) == set(APPS), "freeze does not carry the six D06 apps")
    for app_id, app in apps.items():
        require(app.get("package_dir") == f"share/autoos/packages/{app_id}",
                f"{app_id}: unexpected package dir")
        require(app.get("entry") == f"bin/autonix-{app_id}", f"{app_id}: unexpected entry")
        require(app.get("services") == [] and app.get("render_modes") == ["independent", "rq"],
                f"{app_id}: unexpected service or render contract")
        for key in ("source_sha256", "elf_sha256", "manifest_sha256", "release_sha256"):
            check_hex(app.get(key), f"{app_id}: missing {key}")
    installed = freeze["installed"]
    require(installed.get("d06_index_sha256") == index["sha256"],
            "installed index digest differs from the candidate index")
    require(str(installed.get("store_name", "")).endswith("-autonix-m35-release"),
            "unexpected installed output name")
    check_hex(installed.get("ui_desktop_sha256"), "missing installed host digest")
    require(installed["ui_desktop_sha256"] == host["ui_desktop_sha256"],
            "installed host differs from the frozen host")

    previous = freeze["previous_generation"]
    require(previous.get("name") == PREVIOUS_GENERATION, "unexpected previous generation")
    require(previous["index"].get("schema") == PREVIOUS_INDEX_SCHEMA,
            "previous index schema is not D04")
    require(set(previous.get("apps", {})) == set(D04_APPS),
            "previous generation apps are not D04")
    rollback = previous["rollback"]
    check_hex(rollback.get("sha256sums_sha256"), "missing rollback SHA256SUMS digest")
    require(isinstance(rollback.get("required"), dict) and rollback["required"],
            "missing rollback input list")
    for rel, meta in rollback["required"].items():
        check_hex(meta.get("sha256"), f"bad rollback digest: {rel}")
        require(isinstance(meta.get("size"), int), f"bad rollback size: {rel}")
    # Two-generation separation: the D06 host, ISO and distro commit must differ
    # from D04; a freeze record that carries D04 identities is refused.
    require(previous["index"].get("sha256") != index["sha256"],
            "D06 and D04 index digests are identical (mixed generations)")
    require(iso["sha256"] != previous["iso"].get("sha256"),
            "D06 ISO digest equals the D04 ISO (mixed generations)")
    require(host["ui_desktop_sha256"] != previous["host"].get("ui_desktop_sha256"),
            "D06 host ui-desktop equals the D04 host (mixed generations)")
    require(distro.get("commit") and distro["commit"] != previous.get("distro_commit"),
            "D06 distro commit equals the D04 distro commit (mixed generations)")
    require(pack["sha256"] != previous["pack"].get("sha256"),
            "D06 pack digest equals the D04 pack (mixed generations)")
    for app_id in D04_APPS:
        # These two products are carried unchanged from D04; their identity must match.
        require(apps[app_id]["elf_sha256"] == previous["apps"][app_id].get("elf_sha256"),
                f"{app_id}: carried ELF differs from the D04 record")
    d04_elfs = {previous["host"]["ui_desktop_sha256"], previous["host"]["rqhost_tool_sha256"]}
    d04_elfs.update(app["elf_sha256"] for app in previous["apps"].values())
    for app_id in set(APPS) - set(D04_APPS):
        require(apps[app_id]["elf_sha256"] not in d04_elfs,
                f"{app_id}: ELF is a D04 binary (mixed generations)")
    return apps


def check_stage(stage, freeze):
    """Sealed pack stage: index, file set, payload digests, identities, menus."""
    stage = Path(stage)
    require(stage.is_dir() and not stage.is_symlink(), f"missing or linked stage: {stage}")
    raw = (stage / "d06.json").read_bytes() if (stage / "d06.json").is_file() else None
    require(raw is not None, f"missing stage index: {stage / 'd06.json'}")
    require(sha256_bytes(raw) == freeze["index"]["sha256"],
            "stage d06 index digest differs from the freeze record")
    index = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    require(index.get("schema") == INDEX_SCHEMA, "stage index schema is not D06")
    require(index.get("platform") == PLATFORM, "unexpected stage platform")
    payload = stage / "payload"
    require(payload.is_dir() and not payload.is_symlink(), "missing stage payload")
    files = {}
    for directory, dirs, names in os.walk(payload):
        for name in dirs + names:
            path = Path(directory) / name
            require(not path.is_symlink(), f"linked stage path: {path}")
            if not path.is_dir():
                require(path.is_file(), f"non-regular stage file: {path}")
                files[path.relative_to(payload).as_posix()] = path
    declared = {}
    for key, meta in index["files"].items():
        require(key.startswith("payload/"), f"file key outside payload: {key}")
        declared[key[len("payload/"):]] = meta
    require(files.keys() == declared.keys(),
            f"stage file set differs: {sorted(files.keys() ^ declared.keys())}")
    for rel, path in files.items():
        meta = declared[rel]
        require(path.stat().st_size == meta["size"], f"stage size mismatch: {rel}")
        require(digest(path) == meta["sha256"], f"stage digest mismatch: {rel}")

    apps = index["apps"]
    require(set(apps) == set(APPS), "stage does not carry the six D06 apps")
    for app_id, app in apps.items():
        frozen = freeze["apps"][app_id]
        require(app["services"] == [], f"{app_id}: unexpected services")
        require(app["render_modes"] == ["independent", "rq"], f"{app_id}: render modes differ")
        require(app["package_dir"] == frozen["package_dir"], f"{app_id}: package dir differs")
        require(app["entry"] == frozen["entry"], f"{app_id}: entry differs")
        for key in ("source_sha256", "elf_sha256", "manifest_sha256", "release_sha256"):
            require(app[key] == frozen[key], f"{app_id}: {key} differs from the freeze record")
        entry = files[f"{app['package_dir']}/{app['entry']}"]
        require(digest(entry) == frozen["elf_sha256"], f"{app_id}: ELF digest mismatch")
        with entry.open("rb") as stream:
            header = stream.read(20)
        require(header[:4] == b"\x7fELF" and header[4] == 2 and header[5] == 1
                and header[18:20] == b"\x3e\x00", f"{app_id}: not a little-endian x86-64 ELF64")
        manifest = read_json(files[f"{app['package_dir']}/package-manifest.json"])
        release = read_json(files[app["release_file"]])
        require(sha256_bytes((files[f"{app['package_dir']}/package-manifest.json"]).read_bytes())
                == frozen["manifest_sha256"], f"{app_id}: manifest digest mismatch")
        require(digest(files[app["release_file"]]) == frozen["release_sha256"],
                f"{app_id}: release digest mismatch")
        require(manifest["app_id"] == app_id and release["app_id"] == app_id,
                f"{app_id}: identity mismatch")
        require(manifest["elf_sha256"] == frozen["elf_sha256"]
                and release["elf_sha256"] == frozen["elf_sha256"], f"{app_id}: ELF identity mismatch")
        require(manifest["source_sha256"] == frozen["source_sha256"]
                and release["source_sha256"] == frozen["source_sha256"],
                f"{app_id}: source identity mismatch")
        require(manifest["services"] == [] and release["services"] == [],
                f"{app_id}: unexpected services")

    host = index["host"]
    require(host["ui_desktop"] == "bin/ui-desktop", "unexpected host path")
    require(digest(files["bin/ui-desktop"]) == freeze["host"]["ui_desktop_sha256"],
            "host ui-desktop digest differs from the freeze record")
    require(digest(files[host["rqhost_tool"]]) == freeze["host"]["rqhost_tool_sha256"],
            "rqhost tool digest differs from the freeze record")
    require(host.get("rqhost_wellknown_default") == "autodesk-rqhost",
            "unexpected rqhost well-known name")

    native = index["native"]
    require(native["term_engine"]["file"] == freeze["native"]["term_engine_file"]
            and native["term_engine"]["sha256"] == freeze["native"]["term_engine_sha256"]
            and native["term_engine"].get("exports") == 22,
            "term engine identity differs from the freeze record")
    require(native["config_back"]["file"] == freeze["native"]["config_back_file"]
            and native["config_back"]["sha256"] == freeze["native"]["config_back_sha256"]
            and native["config_back"].get("port") == 17701
            and native["config_back"].get("port_env") == "AUTOOS_BACK_PORT",
            "config back identity differs from the freeze record")
    for rel in (freeze["native"]["term_engine_file"], freeze["native"]["config_back_file"]):
        require(digest(files[rel]) == freeze["native"][
            "term_engine_sha256" if rel.endswith(".so") else "config_back_sha256"],
            f"native digest mismatch: {rel}")
        with files[rel].open("rb") as stream:
            header = stream.read(20)
        require(header[:4] == b"\x7fELF" and header[4] == 2 and header[5] == 1
                and header[18:20] == b"\x3e\x00", f"native piece is not x86-64 ELF64: {rel}")

    menus = index["menus"]
    matrix = {(app, mode) for app in APPS for mode in ("independent", "rq")}
    require(len(menus) == len(matrix), "unexpected menu count")
    seen = set()
    for menu in menus:
        key = (menu["app_id"], menu["render_mode"])
        require(key in matrix and key not in seen, f"unexpected or duplicate menu: {key}")
        seen.add(key)
        require(menu["file"] == f"autonix-{key[0]}-{key[1]}.desktop", f"menu name mismatch: {key}")
    require(seen == matrix, "menu matrix incomplete")
    autostarts = index["autostart"]
    require(len(autostarts) == 2, "unexpected autostart count")
    names = {entry["file"] for entry in autostarts}
    require(names == {"autoos-rqhost.desktop", "autoos-config-back.desktop"},
            f"unexpected autostart entries: {sorted(names)}")

    sm = freeze["software_manager"]
    stage_sm = index["software_manager"]
    for key in ("host", "cli", "catalog", "policy"):
        require(stage_sm.get(key) == sm[key], f"software manager {key} path differs from the freeze record")
        require(stage_sm.get(f"{key}_sha256") == sm[f"{key}_sha256"],
                f"software manager {key} digest differs from the freeze record")
        require(digest(files[sm[key]]) == sm[f"{key}_sha256"],
                f"software manager {key} file digest mismatch")
    require(stage_sm.get("catalog_revision") == sm["catalog_revision"],
            "software catalog revision differs from the freeze record")
    require(stage_sm.get("desktop") == sm["desktop"], "software menu differs from the freeze record")
    ELF_MAGIC = bytes([0x7f]) + b"ELF"
    X86_64 = bytes([0x3e, 0x00])
    for rel in (sm["host"], sm["cli"]):
        with files[rel].open("rb") as stream:
            header = stream.read(20)
        require(header[:4] == ELF_MAGIC and header[4] == 2 and header[5] == 1
                and header[18:20] == X86_64, f"software manager binary is not x86-64 ELF64: {rel}")
    catalog = read_json(files[sm["catalog"]])
    require(catalog.get("schema") == "auto-install-catalog/1"
            and catalog.get("revision") == sm["catalog_revision"], "software catalog contract drift")
    policy = read_json(files[sm["policy"]])
    require(isinstance(policy.get("entries"), list) and policy["entries"], "software policy drift")
    return index


def check_file(path, size, sha256, label):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), f"missing or linked {label}: {path}")
    require(path.stat().st_size == size, f"{label} size mismatch: {path}")
    require(digest(path) == sha256, f"{label} digest mismatch: {path}")


def check_distro(root, freeze):
    """Distro tree files: lock, flake, profiles and release gates."""
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), f"missing or linked distro tree: {root}")
    for rel, sha in freeze["distro"]["files"].items():
        path = root / rel
        require(path.is_file() and not path.is_symlink(), f"missing distro file: {rel}")
        require(digest(path) == sha, f"distro file digest mismatch: {rel}")
    lock = read_json(root / "flake.lock")
    require(digest(root / "flake.lock") == freeze["distro"]["flake_lock_sha256"],
            "distro flake.lock digest differs from the freeze record")
    require(lock["nodes"]["nixpkgs"]["locked"] == freeze["distro"]["nixpkgs"],
            "distro flake.lock nixpkgs pin differs from the freeze record")
    target = (root / "profiles/target.nix").read_text(encoding="utf-8")
    require("m35-release.nix" in target, "target profile no longer imports the release module")
    require("m35-integrated.nix" not in target,
            "target profile mixes in the D04 generation module")
    return lock


def check_rollback(root, freeze):
    """D04 old-generation restore inputs listed by its SHA256SUMS."""
    root = Path(root)
    previous = freeze["previous_generation"]
    sums = root / previous["rollback"]["path"]
    require(sums.is_file() and not sums.is_symlink(), f"missing rollback SHA256SUMS: {sums}")
    require(digest(sums) == previous["rollback"]["sha256sums_sha256"],
            "rollback SHA256SUMS digest differs from the freeze record")
    sums_rel = previous["rollback"]["path"]
    count = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split(" *", 1)
        if rel == sums_rel:
            # A checksum list cannot carry its own digest; the freeze record pins it.
            continue
        path = root / rel
        require(path.is_file() and not path.is_symlink(), f"missing rollback input: {rel}")
        require(digest(path) == expected, f"rollback input digest mismatch: {rel}")
        count += 1
    require(count >= previous["rollback"]["entries"] - 1,
            "rollback input list too short")  # entries counts the list including its self line
    for rel, meta in previous["rollback"]["required"].items():
        check_file(root / rel, meta["size"], meta["sha256"], "rollback input")
    require(previous["iso"]["sha256"] == previous["rollback"]["required"][
        "hold/iso/aunix-26.05-x86_64-linux.iso"]["sha256"], "D04 ISO identity drifted")
    require(previous["pack"]["sha256"] == previous["rollback"]["required"][
        "hold/d04-pack/os106-d04-r01.tar.zst"]["sha256"], "D04 pack identity drifted")
    require(previous["index"]["sha256"] == previous["rollback"]["required"][
        "hold/d04-pack/d04.json"]["sha256"], "D04 index identity drifted")
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("freeze", type=Path)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--iso", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--distro", type=Path)
    parser.add_argument("--rollback", type=Path)
    args = parser.parse_args(argv)
    freeze = read_json(args.freeze)
    check_shape(freeze)
    index = check_stage(args.stage, freeze)
    if args.pack is not None:
        check_file(args.pack, freeze["pack"]["size"], freeze["pack"]["sha256"], "pack archive")
    if args.iso is not None:
        check_file(args.iso, freeze["iso"]["size"], freeze["iso"]["sha256"], "ISO")
    if args.distro is not None:
        check_distro(args.distro, freeze)
    if args.rollback is not None:
        entries = check_rollback(args.rollback, freeze)
        print(f"rollback: {entries} D04 inputs match SHA256SUMS")
    print(json.dumps({
        "candidate": freeze["candidate"],
        "generation": GENERATION,
        "index_sha256": index["sha256"] if "sha256" in index else freeze["index"]["sha256"],
        "apps": len(index["apps"]), "payload_files": len(index["files"]),
        "checked": [name for name, value in (
            ("stage", args.stage), ("pack", args.pack), ("iso", args.iso),
            ("distro", args.distro), ("rollback", args.rollback)) if value is not None],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as error:
        print(f"REJECT: {error}", file=sys.stderr)
        raise SystemExit(1)
