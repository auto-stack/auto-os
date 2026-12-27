#!/usr/bin/env python3
"""Stage the sealed D06 r05 payload and its installed menus for StarryOS."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import check_d06_candidate as d06

FREEZE = ROOT / "docs/reports/plan-109-freeze.json"
PREFIX = "/run/current-system/sw"


def render(menu):
    """Reproduce auto-os-distro@936e5b7b3 software/install-m35-release.py."""
    app, mode = menu["app_id"], menu["render_mode"]
    command = (
        f"@STORE@/bin/ui-desktop --launch-installed {app} --render-mode {mode}"
        f" --packages-root @STORE@/share/autoos/packages"
        f" --release-manifest @STORE@/share/autoos/releases/{app}.release.json"
    )
    template = (
        "[Desktop Entry]\nType=Application\nVersion=1.0\n"
        f"Name={app}\nExec={command}\nTerminal=false\n"
        f"X-AutoOS-AppId={app}\nX-AutoOS-Engine=a2r\nX-AutoOS-RenderMode={mode}\n"
    )
    d06.require(menu["exec"] == command and d06.sha256_bytes(template.encode()) == menu["sha256"],
                f"menu template mismatch: {menu['file']}")
    return template.replace("@STORE@", PREFIX).encode()


def check_catalog(directory):
    """Check the actual installed entries as read by auto-launcher@1e379d9d3."""
    catalog = {}
    for path in sorted(directory.iterdir()):
        # src/back/api.at impl_catalog reads only these files, up to 8192 bytes.
        if not path.name.startswith("autonix-") or "-independent.desktop" not in path.name:
            continue
        fields = {}
        for line in path.read_bytes()[:8192].decode().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                d06.require(key not in fields, f"duplicate menu field: {key}")
                fields[key] = value
        app = fields.get("X-AutoOS-AppId")
        d06.require(app in d06.APPS and app not in catalog
                    and path.name == f"autonix-{app}-independent.desktop"
                    and fields.get("X-AutoOS-RenderMode") == "independent",
                    f"wrong Launcher identity: {path.name}")
        # src/front/app.at rebuilds this argv from the menu, with literal spaces.
        argv = fields.get("Exec", "").split(" ")
        d06.require(argv == [
            f"{PREFIX}/bin/ui-desktop", "--launch-installed", app, "--render-mode", "independent",
            "--packages-root", f"{PREFIX}/share/autoos/packages",
            "--release-manifest", f"{PREFIX}/share/autoos/releases/{app}.release.json",
        ], f"wrong Launcher command: {path.name}")
        catalog[app] = argv
    d06.require(set(catalog) == set(d06.APPS), "incomplete Launcher catalog")
    return catalog


def copy_source(src, dst):
    # Never follow links into a different input tree. Check the copied bytes
    # locally below, so the large WSL-mounted source only has to be read once.
    d06.require(src.is_dir() and not src.is_symlink(), f"missing or linked source: {src}")
    dst.mkdir()
    for path in src.iterdir():
        d06.require(not path.is_symlink(), f"linked source: {path}")
        if path.is_dir():
            copy_source(path, dst / path.name)
        else:
            d06.require(path.is_file(), f"non-regular source: {path}")
            shutil.copyfile(path, dst / path.name)


def publish(stage, out, freeze):
    d06.require(stage.is_dir() and not stage.is_symlink(), "missing or linked D06 stage")
    d06.read_json(stage / "d06.json", freeze["index"]["sha256"])
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".k03-") as temp:
        bundle = Path(temp) / "stage"
        payload = bundle / "payload"
        bundle.mkdir()
        shutil.copyfile(stage / "d06.json", bundle / "d06.json")
        copy_source(stage / "payload", payload)
        index = d06.check_stage(bundle, freeze)
        d06.require(len(index["files"]) == freeze["index"]["payload_files"] == 35,
                    "expected all 35 D06 files")
        files = {}
        for key, meta in index["files"].items():
            rel = key.removeprefix("payload/")
            # Same executable and shared-library modes as the D06 installer.
            executable = "bin" in Path(rel).parts or rel.endswith(".so")
            (payload / rel).chmod(0o755 if executable else 0o644)
            files[rel] = meta["sha256"]

        menus = payload / "share/applications"
        menus.mkdir()
        for menu in index["menus"]:
            path = menus / menu["file"]
            data = render(menu)
            path.write_bytes(data)
            path.chmod(0o644)
            expected = d06.sha256_bytes(data)
            d06.require(d06.digest(path) == expected, f"menu copy mismatch: {path.name}")
            files[path.relative_to(payload).as_posix()] = expected
        receipt = {
            "candidate": freeze["candidate"], "prefix": PREFIX,
            "index_sha256": freeze["index"]["sha256"], "pack_sha256": freeze["pack"]["sha256"],
            "payload_files": len(index["files"]), "menus": len(index["menus"]),
            "launcher_argv": check_catalog(menus),
        }
        (bundle / "inputs.json").write_bytes((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
        (bundle / "SHA256SUMS").write_bytes(
            "".join(f"{sha}  {rel}\n" for rel, sha in sorted(files.items())).encode("ascii")
        )
        d06.require(not out.exists() and not out.is_symlink(), f"output already exists: {out}")
        bundle.rename(out)
    return receipt


def prepare(pack, out):
    d06.require(not out.exists() and not out.is_symlink(), f"output already exists: {out}")
    d06.require(not out.resolve().is_relative_to(pack.resolve()), "output inside frozen pack")
    d06.require(pack.is_dir() and not pack.is_symlink(), "missing or linked pack")
    freeze = d06.read_json(FREEZE)
    d06.check_shape(freeze)
    d06.require(freeze["candidate"] == "d06-r05", "expected d06-r05")
    archive = freeze["pack"]
    d06.check_file(pack / archive["file"], archive["size"], archive["sha256"], "pack archive")
    return publish(pack / "stage", out, freeze)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path, help="D06 r05 pack directory")
    parser.add_argument("out", type=Path, help="new stage under an existing private directory")
    args = parser.parse_args()
    try:
        result = prepare(args.pack, args.out)
    except (ValueError, OSError, KeyError, TypeError) as error:
        sys.exit(f"REJECT: {error}")
    print(f"{result['candidate']} payload={result['payload_files']} menus={result['menus']} "
          f"launcher={len(result['launcher_argv'])} prefix={PREFIX}")
