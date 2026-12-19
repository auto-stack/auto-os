#!/usr/bin/env python3
"""Spark producer for OS-100. Assemble two complete X4 receipts and a locked desktop.

Run from the pinned worktree group. The pins file comes from source preparation
and the independent build logs. Never use this producer to approve received files.
"""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import m35_release_candidate as h2
from m35_release_candidate import digest, inventory, read_json, require

OS = Path(__file__).resolve().parents[1]
REPOS = {"auto-os", "auto-ui", "auto-man", "auto-lang", "auto-down", "auto-web"}
EMITTERS = {"counter": "checked-a2r", "notes": "rust-ui"}


def verify_sources(pins):
    require(set(pins["repos"]) == REPOS, "incomplete repo set")
    for name, spec in pins["repos"].items():
        root = OS.parent / name
        rev = spec["rev"]
        if name == "auto-os":
            # A later commit with only packaging scripts must not change the desktop.
            subprocess.run(["git", "-C", root, "diff", "--exit-code", "--quiet", rev, "--",
                            "host/desktop", "apps.manifest", "Cargo.toml", "Cargo.lock"], check=True)
        else:
            head = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True)
            require(head.strip() == rev, f"{name}: revision mismatch")
        if name != "auto-down":
            require(digest(root / "Cargo.lock") == spec["cargo_lock_sha256"], f"{name}: lock mismatch")
    for app in ("auto-notes", "auto-todo"):
        obj = f"{pins['repos']['auto-os']['rev']}:apps/{app}"
        rev = subprocess.check_output(["git", "-C", OS, "rev-parse", obj], text=True)
        require(rev.strip() == pins["gitlinks"][app], f"{app}: gitlink mismatch")


def batch_metadata(batch, pins, gen):
    require(batch["schema"] == "auto.aunix-batch-manifest/1", "expected full X4 batch")
    require(batch["inputs_sha256"] == pins["inputs"][gen], f"{gen}: wrong X4 inputs")
    require(batch["sdk_manifest_sha256"] == pins["sdk_manifest_sha256"], "wrong SDK")
    repos = {name: {k: v for k, v in data.items() if k != "root"}
             for name, data in batch["repos"].items()}
    require(repos == pins["repos"], "X4 source or lock drift")
    entries = batch["components"]
    require(set(entries) == set(h2.APPS).union(h2.TOOLS), "incomplete X4 components")
    for key, item in entries.items():
        require(item["required"] is True and item["status"] == "ok", f"{key}: not required and complete")
        if key in h2.APPS:
            require(item["kind"] == "a2r-app" and item["app_id"] == key
                    and item["emitter"] == EMITTERS[key], f"{key}: wrong app or emitter")
            require(item["manifest_rel"] == f"apps/{key}/{key}/package-manifest.json"
                    and item["release_rel"] == f"apps/{key}/{key}.release.json", f"{key}: wrong package path")
            require(item["source_sha256"] == pins["sources"][gen][key], f"{key}: unexpected source")
            require(item["host_tool_sha256"] == pins["host_tool_sha256"], f"{key}: host tool drift")
            audit = item["lockfile_audit"]
            additions = ["a2r_biz", "autonix-counter"] if key == "counter" else ["autonix-notes"]
            require(audit["workspace_lock_sha256"] == repos["auto-ui"]["cargo_lock_sha256"]
                    and audit["added_packages"] == additions, f"{key}: generated lock drift")
        else:
            require(item["kind"] == key and item["manifest_rel"] == f"tools/{key}/manifest.json",
                    f"{key}: wrong tool path")
    return entries


def check_tools(root, tool, pins, env, cross):
    bundle = root / "tools" / tool
    checked = tool == "tools-checked-av"
    manifest = read_json(bundle / "manifest.json")
    require(manifest["checked_av"] is checked and manifest["cross_mode"] == "x1x2"
            and manifest["target"] == "x86_64-unknown-linux-gnu"
            and manifest["zig_target"] == "x86_64-linux-gnu.2.42", f"{tool}: wrong profile")
    for key in ("sdk_manifest_sha256", "toolchain_fingerprint"):
        require(manifest[key] == pins[key], f"{tool}: wrong {key}")
    for repo in ("auto-ui", "auto-man"):
        prefix = repo.replace("-", "_")
        src = pins["repos"][repo]
        require(manifest[f"{prefix}_rev"] == src["rev"]
                and manifest[f"{prefix}_cargo_lock_sha256"] == src["cargo_lock_sha256"],
                f"{tool}: {repo} identity drift")
    files = inventory(bundle)
    del files["manifest.json"]
    require(files.keys() == manifest["files"].keys(), f"{tool}: wrong files")
    for name, path in files.items():
        record = manifest["files"][name]
        require(path.stat().st_size == record["size"] and digest(path) == record["sha256"],
                f"{tool}: wrong file: {name}")
    if checked:
        info = env.verify_ui980_bundle(bundle / "ui980", manifest["rustc"], cross_mod=cross)
        for key in ("cdylib_sha256", "staticlib_sha256", "staticlib_member_count",
                    "provider_digest", "shim_digest", "rustc_identity"):
            require(info[key] == manifest["prepared_ui980"][key], f"ui980: wrong {key}")
    else:
        require(manifest["prepared_ui980"] is None, "normal bundle claimed checked AV")
    return {key: manifest[key] for key in
            ("auto_ui_tools_features", "auto_man_features", "rustc", "zig")}


def assemble(root, desktop, out, pins, gen, x4, cross):
    inventory(root)  # Reject links before allowing any helper to read nested paths.
    batch = read_json(root / "batch-manifest.json", pins["batches"][gen])
    entries = batch_metadata(batch, pins, gen)
    x4.verify_batch_candidate(root)
    tools = {}
    for tool in h2.TOOLS:
        tools[tool] = check_tools(root, tool, pins, x4.prep_mod, cross)
        tools[tool]["manifest_sha256"] = entries[tool]["manifest_sha256"]
    apps = {}
    for app in h2.APPS:
        item = entries[app]
        record = read_json(root / item["release_rel"])
        require(record["app_id"] == app and record["services"] == []
                and record["render_modes"] == list(h2.MODES), f"{app}: wrong service or modes")
        for key in ("manifest_sha256", "source_sha256", "elf_sha256"):
            require(record[key] == item[key], f"{app}: {key} mismatch")
        require(digest(root / f"apps/{app}/{app}/bin/autonix-{app}") == item["elf_sha256"],
                f"{app}: unexpected ELF")
        apps[app] = dict(record, release_sha256=item["release_sha256"],
                         lockfile_audit=item["lockfile_audit"], emitter=item["emitter"])
    # Keep build logs, fixture projects and absolute host paths out of installed inputs.
    paths = {h2.DESKTOP: desktop}
    for app in h2.APPS:
        paths[h2.release(app)] = root / entries[app]["release_rel"]
        directory = root / "apps" / app / app
        for rel, src in inventory(directory).items():
            paths[f"{h2.package(app)}/{rel}"] = src
    for name in h2.payload():
        if name.startswith("libexec/autoos/"):
            paths[name] = root / "tools" / name.removeprefix("libexec/autoos/")
    require(paths.keys() == h2.payload(), "unexpected installed files")
    elf = {}
    for name, src in paths.items():
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        dest.chmod(0o755 if name in h2.binaries() else 0o644)
        if name in h2.binaries() or name.endswith(".so"):
            info = x4.prep_mod.verify_target_elf(dest, cross_mod=cross)
            if name in h2.binaries():
                require(info["interp"] == "/lib64/ld-linux-x86-64.so.2", f"{name}: bad interpreter")
            require(not info["rpath"] and not info["runpath"], f"{name}: unexpected search path")
            elf[name] = {key: info[key] for key in ("interp", "needed", "max_glibc_version", "arch")}
    hashes = {name: digest(out / name) for name in paths}
    require(hashes[h2.DESKTOP] == pins["desktop_sha256"], "wrong desktop")
    return dict(batch_id=batch["batch_id"], tools=tools, apps=apps, files=hashes, elf=elf,
                entries=h2.expectations(gen))


def prepare(args):
    args.out = args.out.absolute()
    pins = read_json(args.pins)
    verify_sources(pins)
    require(not args.desktop.is_symlink() and digest(args.desktop) == pins["desktop_sha256"],
            "desktop identity mismatch")
    sys.path[:0] = [str(OS.parent / name / "scripts") for name in ("auto-ui", "auto-lang")]
    import aunix_cross
    import build_aunix_batch

    require(not args.out.exists() and not args.out.is_symlink(), "use a fresh H2 directory")
    require(not args.out.resolve().is_relative_to(OS.parent), "use an external H2 directory")
    with tempfile.TemporaryDirectory(dir=args.out.parent) as work:
        pair = Path(work) / "pair"
        rows = {}
        for gen, root in (("A", args.a), ("B", args.b)):
            rows[gen] = assemble(root, args.desktop, pair / gen, pins, gen,
                                 build_aunix_batch, aunix_cross)
            h2.preflight_all(pair / gen, args.launcher.resolve(strict=True))
        index = dict(schema=h2.SCHEMA, pins=pins, generations=rows)
        manifest = pair / "h2.json"
        manifest.write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        seal = digest(manifest)
        for gen in "AB":
            h2.check(pair, seal, gen)
        pair.rename(args.out)
        print(f"{seal}  {args.out / 'h2.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("a", "b", "pins", "desktop", "launcher", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    try:
        prepare(parser.parse_args())
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"H2 preparation failed: {error}")
