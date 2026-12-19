#!/usr/bin/env python3
"""Check an OS-100 H2 pair against a separately received SHA-256.

Only byte-preserving layouts are eligible. A transformed Nix output needs
fresh producer evidence. Never execute a candidate while checking its files.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

APPS = {"counter": "counter", "notes": "015-notes"}
MODES = ("independent", "rq")
TOOLS = ("tools-normal", "tools-checked-av")
SHARE = "share/autoos"
CHECKED = "libexec/autoos/tools-checked-av"
PROVIDER = f"{CHECKED}/ui980/out"
DESKTOP = "bin/ui-desktop"
SCHEMA = "auto.os-h2/1"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON field: {key}")
        result[key] = value
    return result


def read_json(path, expected=None):
    require(not path.is_symlink() and path.is_file(), f"missing or linked: {path}")
    data = path.read_bytes()
    if expected is not None:
        require(hashlib.sha256(data).hexdigest() == expected, f"digest mismatch: {path}")
    return json.loads(data, object_pairs_hook=unique)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory(root):
    """Walk actual files, never join untrusted manifest paths to the root."""
    require(root.is_dir() and not root.is_symlink(), f"missing or linked: {root}")
    files = {}
    for directory, dirs, names in os.walk(root, onerror=raise_io_error):
        for name in dirs + names:
            path = Path(directory) / name
            require(not path.is_symlink(), f"linked path: {path}")
            if not path.is_dir():
                require(path.is_file(), f"non-regular file: {path}")
                files[path.relative_to(root).as_posix()] = path
    return files


def raise_io_error(error):
    raise error


def package(app):
    return f"{SHARE}/packages/{app}"


def release(app):
    return f"{SHARE}/releases/{app}.release.json"


def binaries():
    return {
        DESKTOP,
        *(f"{package(app)}/bin/autonix-{app}" for app in APPS),
        *(f"libexec/autoos/{tool}/bin/{name}" for tool in TOOLS for name in ("auto", "auto-ui-tool")),
    }


def payload():
    return binaries() | {
        *(f"{package(app)}/package-manifest.json" for app in APPS),
        *(f"{package(app)}/share/applications/autonix-{app}.desktop" for app in APPS),
        *(release(app) for app in APPS),
        f"{PROVIDER}/libf0_text_provider.so",
        f"{PROVIDER}/libf0_text_provider.a",
        f"{PROVIDER}/f0-build-stamp.txt",
    }


def launch_args(root, app, mode):
    return ["--launch-installed", app, "--render-mode", mode,
            "--packages-root", f"{root}/{SHARE}/packages",
            "--release-manifest", f"{root}/{release(app)}"]


def expectations(generation):
    """Portable H4 inputs, relative to a single immutable generation."""
    counter = [0, 1, 2] if generation == "A" else [0, 2, 3]
    return [{
        "product": product, "app_id": app, "entry": entry, "mode": mode,
        "argv": [f"@ROOT@/{DESKTOP}", *launch_args("@ROOT@", app, mode)],
        "menu": f"autonix-{app}-{mode}.desktop" if entry == "menu" else None,
        "rqhost": f"@ROOT@/{CHECKED}/bin/auto-ui-tool" if mode == "rq" else None,
        "expected": ({"start_plus_up": counter} if app == "counter" else
                     {"save_reopen": "OS-100 备忘录回读", "data": "autoos/notes/inbox.db"}),
    } for app, product in APPS.items() for mode in MODES for entry in ("cli", "menu")]


def load_index(pair, sha256):
    require(not pair.is_symlink(), "linked candidate pair")
    index = read_json(pair / "h2.json", sha256)
    require(index["schema"] == SCHEMA and set(index["generations"]) == {"A", "B"}, "expected H2 A/B")
    a, b = (index["generations"][g] for g in "AB")
    require(a["batch_id"] != b["batch_id"], "repeated batch")
    for gen, row in zip("AB", (a, b)):
        require(row["entries"] == expectations(gen), f"{gen}: incomplete or wrong launch matrix")
        require(set(row["files"]) == payload(), f"{gen}: incomplete payload")
        for app in APPS:
            require(row["apps"][app]["source_sha256"] == index["pins"]["sources"][gen][app],
                    f"{gen}: {app} source mismatch")
    counter = f"{package('counter')}/bin/autonix-counter"
    require(a["files"][counter] != b["files"][counter], "identical Counter ELF")
    require(a["apps"]["counter"]["source_sha256"] != b["apps"]["counter"]["source_sha256"],
            "identical Counter source")
    require(a["apps"]["notes"]["source_sha256"] == b["apps"]["notes"]["source_sha256"],
            "Notes source drift")
    return index


def check(pair, sha256, generation):
    index = load_index(pair, sha256)
    row = index["generations"][generation]
    files = inventory(pair / generation)
    require(set(files) == payload(), f"{generation}: file set differs: {sorted(set(files) ^ payload())}")
    for name, path in files.items():
        require(digest(path) == row["files"][name], f"{generation}: digest mismatch: {name}")
        if os.name == "posix" and name in binaries():
            require(path.stat().st_mode & 0o111, f"{generation}: not executable: {name}")
    return row


def menu_args(text, app, mode):
    lines = text.strip().splitlines()
    require(lines and lines[0] == "[Desktop Entry]", "expected desktop entry")
    fields = unique((key.strip(), val) for key, val in
                    (line.split("=", 1) for line in lines[1:] if line))
    for key, value in {"Type": "Application", "X-AutoOS-AppId": app, "X-AutoOS-Engine": "a2r",
                       "X-AutoOS-RenderMode": mode}.items():
        require(fields[key] == value, f"menu mismatch: {key}")
    return shlex.split(fields["Exec"])


def preflight(root, launcher, app, mode, menus=None):
    """Use a trusted native B05 verifier. No application is spawned."""
    args = launch_args(root, app, mode)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("AUTO_OS_", "AUTO_SERVICE_", "NOTES_"))}
    env.update(AUTO_OS_PACKAGES_ROOT=str(root / "missing"),
               AUTO_OS_RELEASE_MANIFEST=str(root / "missing.json"))

    def invoke(argv, extra_env):
        proc = subprocess.run([launcher, *argv], capture_output=True, text=True,
                              env={**env, **extra_env}, timeout=10)
        require(proc.returncode == 0, f"B05: {proc.stderr.strip()}")
        return proc

    menu = invoke([*args, "--render-desktop-entry"], {}).stdout
    rendered = menu_args(menu, app, mode)
    require(rendered == [str(launcher), *args], "B05 rendered Exec mismatch")
    if menus is not None:
        file = menus / f"autonix-{app}-{mode}.desktop"
        require(not file.is_symlink() and file.is_file(), f"missing menu: {file}")
        actual = menu_args(file.read_text(encoding="utf-8"), app, mode)
        require(actual == [str(root / DESKTOP), *args], f"installed Exec mismatch: {file}")
    target = root / package(app) / "bin" / f"autonix-{app}"
    identity = f"app_id={app} render_mode={mode} target={target} elf_sha256={digest(target)} "
    for argv, overrides in [(rendered[1:], {}), (args[:4], {
            "AUTO_OS_PACKAGES_ROOT": args[5], "AUTO_OS_RELEASE_MANIFEST": args[7]})]:
        log = invoke([*argv, "--verify-only"], overrides).stderr
        require("[auto-os-launch] verified " in log and identity in log
                and "[auto-os-launch] spawned " not in log, "B05 verified identity mismatch")
    return menu


def preflight_all(root, launcher, menus=None):
    # Read-only B05 processes, each checks explicit arguments and env resolution.
    with ThreadPoolExecutor(max_workers=4) as pool:
        checks = [pool.submit(preflight, root, launcher, app, mode, menus)
                  for app in APPS for mode in MODES]
        return [job.result() for job in checks]


def selected(pair, sha256):
    state = read_json(pair / "current.json")
    require(state["h2_sha256"] == sha256 and state["generation"] in ("A", "B"), "wrong selection")
    gen = state["generation"]
    require(check(pair, sha256, gen)["batch_id"] == state["batch_id"], "wrong selected batch")
    return gen


def select(pair, sha256, generation):
    """Switch only an isolated H2 view. Preserve the previous pointer on error."""
    row = check(pair, sha256, generation)
    current = pair / "current.json"
    if current.exists() or current.is_symlink():
        selected(pair, sha256)
    state = dict(generation=generation, batch_id=row["batch_id"], h2_sha256=sha256)
    stream = tempfile.NamedTemporaryFile(dir=pair, delete=False)
    staging = Path(stream.name)
    try:
        with stream:
            stream.write(json.dumps(state, sort_keys=True).encode() + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staging, current)
    finally:
        staging.unlink(missing_ok=True)
    return generation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "preflight", "select", "current"))
    parser.add_argument("--pair", required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="external H2 index SHA-256")
    parser.add_argument("--generation", choices=("A", "B"))
    parser.add_argument("--launcher", type=Path, help="trusted native build of the same B05 revision")
    parser.add_argument("--menus", type=Path, help="installed .desktop directory to compare")
    args = parser.parse_args()
    pair = args.pair.absolute()
    if args.action != "preflight" and (args.menus or args.launcher):
        parser.error("use preflight for launcher or installed menu checks")
    if args.action == "current":
        print(selected(pair, args.sha256))
        return
    if not args.generation:
        parser.error("--generation required")
    if args.action == "select":
        print(select(pair, args.sha256, args.generation))
        return
    row = check(pair, args.sha256, args.generation)
    if args.action == "preflight":
        if not args.launcher:
            parser.error("preflight requires --launcher")
        launcher = args.launcher.resolve(strict=True)
        for menu in preflight_all(pair / args.generation, launcher, args.menus):
            print(menu)
    print(json.dumps({"batch_id": row["batch_id"], "files": len(row["files"]),
                      "action": args.action}))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"H2 rejected: {error}")
