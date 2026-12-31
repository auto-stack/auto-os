"""Explicit payload and kernel preparation for PLAN-160 (K-05 E).

Reuses frozen PLAN-159 pure-Wayland Counter package, tampered counter-bad,
release manifest, hello-ac.elf, and compositor byte-for-byte; builds frozen
pure-Wayland AArch64 `auto-ui-tool` (rqhost) and `ui-desktop` (--launch-installed),
plus guest C helpers (`adopt`, `ipc_probe`, `session`).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import time

from profile160 import (
    BUNDLE, D_DIFF_24, FORBIDDEN_X11, HELLO_SHA, HERE, LD, LIMITS, LOCK_153,
    P, P153, P156, P159, P159_BAD_COUNTER_SHA, P159_COMPOSITOR_SHA,
    P159_COUNTER_SHA, P159_MANIFEST, P159_MANIFEST_SHA, PINNED_SRC, ROOT_SHA,
    RUNTIME_RPATH, STORE, TOOLS, WIN, ab, fresh, load, p159, plain, read, ref,
    require, scope, sha, source, transform, tree, write,
)
import importlib.util as _ilu
_sp = _ilu.spec_from_file_location("prep159", WIN / "prepare.py")
prep159 = _ilu.module_from_spec(_sp)
_sp.loader.exec_module(prep159)


def verify_pinned_clones():
    for name, commit in PINNED_SRC.items():
        repo = P / "src" / name
        require(repo.is_dir(), f"missing pinned clone {repo}")
        got = sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo).decode().strip()
        require(got == commit, f"{name} commit {got} != {commit}")
        dirty = sp.check_output(["git", "status", "--porcelain"], cwd=repo)
        require(not dirty, f"{name} clone is dirty")


def build_c_helpers(dest: Path) -> Path:
    out = fresh(dest / "c-bins")
    bwrap_base = [
        "bwrap", "--unshare-all", "--die-with-parent",
        "--ro-bind", str(STORE), "/nix/store",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--ro-bind", str(HERE / "guest"), "/src",
        "--bind", str(out), "/out",
        "--clearenv",
        "--setenv", "PATH", prep159.NIX_PATH,
        "--setenv", "LC_ALL", "C",
        "--setenv", "NIX_DONT_SET_RPATH_aarch64_unknown_linux_gnu", "1",
        "--chdir", "/out",
        f"/nix/store/{prep159.CC}/bin/gcc",
    ]
    for name in ("adopt", "ipc_probe", "session"):
        prep159.call(
            *bwrap_base, "-std=gnu11", "-g", "-O2", "-march=armv8-a",
            "-Wall", "-Wextra", "-Werror", "-fPIE", "-pie",
            f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{p159.NIX_GLIBC}",
            f"/src/{name}.c", "-o", f"/out/{name}",
        )
    return out


def build_rqhost_and_desktop(dest: Path, jobs: int) -> dict:
    # Build pure-Wayland release auto-ui-tool (rqhost daemon) from P160/src/auto-ui.
    # Reuse P159/target-ui read-only? Use P160/target-ui seeded or fresh so P159 stays untouched.
    t_ui = P / "target-ui"
    t_desk = P / "target-desktop"
    t_ui.mkdir(exist_ok=True)
    t_desk.mkdir(exist_ok=True)
    env = dict(os.environ, CARGO_NET_OFFLINE="true", LC_ALL="C")

    t0 = time.monotonic()
    prep159.call(
        "cargo", "build", "--offline", "--locked", "--release",
        "-j", str(jobs),
        "--manifest-path", str(P / "src/auto-ui/Cargo.toml"),
        "--target-dir", str(t_ui),
        "-p", "auto-ui-tools", "--bin", "auto-ui-tool",
        env=env,
    )
    rqtool_host = t_ui / "release/auto-ui-tool"
    require(rqtool_host.is_file(), "missing auto-ui-tool")
    t_rqtool = time.monotonic() - t0

    # Stage clean auto-os workspace at P160/src/desktop-stage + tracked ARM64 host/desktop files
    # so relative paths (`../../../auto-ui`, `../../../auto-lang`) resolve cleanly to pinned clones.
    desk_root = P / "src/desktop-stage"
    if desk_root.exists():
        shutil.rmtree(desk_root)
    shutil.copytree(P / "src/auto-os", desk_root, ignore=shutil.ignore_patterns(".git", "target"))
    for rel in ("host/desktop/src/linux_pkg.rs", "host/desktop/src/ace_host.rs"):
        shutil.copyfile(HERE.parents[3] / rel, desk_root / rel)
    desk_stage = desk_root / "host/desktop"

    t1 = time.monotonic()
    prep159.call(
        "cargo", "build", "--offline", "--release",
        "-j", str(jobs),
        "--manifest-path", str(desk_stage / "Cargo.toml"),
        "--target-dir", str(t_desk),
        "--bin", "ui-desktop",
        env=env,
    )
    desktop_host = t_desk / "release/ui-desktop"
    require(desktop_host.is_file(), "missing ui-desktop")
    t_desktop = time.monotonic() - t1

    bins = fresh(dest / "rust-bins")
    rqtool_meta = prep159.patch_elf_nix(rqtool_host, bins / "auto-ui-tool")
    desktop_meta = prep159.patch_elf_nix(desktop_host, bins / "ui-desktop")

    return dict(
        rqtool=bins / "auto-ui-tool",
        rqtool_meta=rqtool_meta,
        desktop=bins / "ui-desktop",
        desktop_meta=desktop_meta,
        build_seconds=dict(rqtool=t_rqtool, desktop=t_desktop),
    )


def payload(dest: Path, jobs: int) -> dict:
    scope()
    verify_pinned_clones()
    require(sha(P159_MANIFEST) == P159_MANIFEST_SHA, "PLAN-159 frozen manifest mismatch")
    m159 = p159.load(P159_MANIFEST)
    prior_lock = P153 / "batch02/manifest.json"
    require(sha(prior_lock) == LOCK_153, "PLAN-153 inventory lock")
    prior = read(prior_lock)
    hello = p159.HELLO_SRC
    require(sha(hello) == HELLO_SHA, "static hello-ac.elf")

    # Verify byte-for-byte PLAN-159 frozen artifacts to reuse.
    sfs159 = Path(m159["stage"]["root"])
    p159_counter = sfs159 / "run/os153/packages/counter/bin/autonix-counter"
    p159_manifest_pkg = sfs159 / "run/os153/packages/counter/package-manifest.json"
    p159_desktop_ent = sfs159 / "run/os153/packages/counter/share/applications/autonix-counter.desktop"
    p159_bad_counter = sfs159 / "run/os153/packages/counter-bad/bin/autonix-counter"
    p159_bad_manifest = sfs159 / "run/os153/packages/counter-bad/package-manifest.json"
    p159_bad_desktop = sfs159 / "run/os153/packages/counter-bad/share/applications/autonix-counter.desktop"
    p159_release = sfs159 / "run/os153/releases/counter.release.json"
    require(sha(p159_counter) == P159_COUNTER_SHA, "PLAN-159 counter sha")
    require(sha(p159_bad_counter) == P159_BAD_COUNTER_SHA, "PLAN-159 bad counter sha")
    p159_comp = sfs159 / "run/os153/bin/compositor"
    require(sha(p159_comp) == P159_COMPOSITOR_SHA, "PLAN-159 compositor sha")
    rel_obj = read(p159_release)
    rel_obj["signature_status"] = "digest-only-unsigned-m3-w2"
    rel_bytes = (json.dumps(rel_obj, indent=2) + "\n").encode()

    sources = source()
    c_bins = build_c_helpers(dest)
    rust = build_rqhost_and_desktop(dest, jobs)

    elf_paths = {
        "adopt": c_bins / "adopt",
        "ipc_probe": c_bins / "ipc_probe",
        "session": c_bins / "session",
        "compositor": p159_comp,
        "auto-ui-tool": rust["rqtool"],
        "ui-desktop": rust["desktop"],
        "autonix-counter": p159_counter,
    }
    elf_meta = {}
    for name, path in elf_paths.items():
        if name == "auto-ui-tool":
            elf_meta[name] = rust["rqtool_meta"]
        elif name == "ui-desktop":
            elf_meta[name] = rust["desktop_meta"]
        else:
            elf_meta[name] = prep159.read_elf_meta(path)
        require(elf_meta[name]["machine"] == "AArch64", f"arch {name}")
        require(elf_meta[name]["interp"] == LD, f"interp {name}")
        for lib in elf_meta[name]["needed"]:
            for bad in FORBIDDEN_X11:
                require(bad not in lib, f"forbidden X11 {lib} in {name}")

    extra_dlopen = [
        f"{p159.NIX_WAYLAND}/libwayland-client.so.0",
        f"{p159.NIX_WAYLAND}/libwayland-cursor.so.0",
        f"{p159.NIX_XKB}/libxkbcommon.so.0",
        f"{p159.NIX_FONTCONFIG}/libfontconfig.so.1",
        f"{p159.NIX_FREETYPE}/libfreetype.so.6",
    ]
    closure = prep159.resolve_nix_closure(list(elf_paths.values()), extra_dlopen)
    font_store = f"{p159.NIX_DEJAVU}/share/fonts/truetype/DejaVuSans.ttf"
    font_host = STORE / font_store.removeprefix("/nix/store/")
    require(font_host.is_file(), "missing DejaVuSans.ttf")
    font_raw = sp.check_output(["debugfs", "-R", f"cat {font_store}", str(BUNDLE / "root.raw")])
    font_sha = sha(font_host.resolve(strict=True))
    require(hashlib.sha256(font_raw).hexdigest() == font_sha, "DejaVuSans.ttf mismatch")

    fonts_conf = (
        '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n'
        '<fontconfig>\n'
        f'  <dir>{p159.NIX_DEJAVU}/share/fonts</dir>\n'
        '  <cachedir>/tmp/os160-fc-cache</cachedir>\n'
        '</fontconfig>\n'
    ).encode()

    vdb = fresh(dest / "vdb")
    sfs = fresh(dest / "sfs-root")
    for d in ("bin", "dev", "tmp", "run/os153"):
        (sfs / d).mkdir(parents=True, exist_ok=True)

    # Install binaries in both SFS (/run/os153/bin/...) and Aunix vdb (/bin/...).
    for name, src in (
        ("session", c_bins / "session"),
        ("adopt", c_bins / "adopt"),
        ("ipc_probe", c_bins / "ipc_probe"),
        ("compositor", p159_comp),
        ("auto-ui-tool", rust["rqtool"]),
        ("ui-desktop", rust["desktop"]),
        ("hello-ac.elf", hello),
    ):
        prep159.install(src, vdb / "bin" / name, 0o555)
        prep159.install(src, sfs / "run/os153/bin" / name, 0o555)
    # zCore ROOTPROC=/bin/session; Aunix os153-native.service runs /run/os153/bin/supervise.
    prep159.install(c_bins / "session", sfs / "bin/session", 0o555)
    prep159.install(c_bins / "session", vdb / "bin/supervise", 0o555)

    # Packages layout for ui-desktop --packages-root:
    #   packages/counter/{package-manifest.json, bin/autonix-counter}
    #   packages-bad/counter/{package-manifest.json, bin/autonix-counter}
    for root_dir in (vdb, sfs / "run/os153"):
        prep159.install(p159_counter, root_dir / "packages/counter/bin/autonix-counter", 0o555)
        prep159.install(p159_manifest_pkg, root_dir / "packages/counter/package-manifest.json", 0o444)
        prep159.install(p159_desktop_ent, root_dir / "packages/counter/share/applications/autonix-counter.desktop", 0o444)
        prep159.install(p159_bad_counter, root_dir / "packages-bad/counter/bin/autonix-counter", 0o555)
        prep159.install(p159_bad_manifest, root_dir / "packages-bad/counter/package-manifest.json", 0o444)
        prep159.install(p159_bad_desktop, root_dir / "packages-bad/counter/share/applications/autonix-counter.desktop", 0o444)
        rel_f = root_dir / "releases/counter.release.json"
        rel_f.parent.mkdir(parents=True, exist_ok=True)
        rel_f.write_bytes(rel_bytes)
        rel_f.chmod(0o444)
        fc = root_dir / "etc/fonts.conf"
        fc.parent.mkdir(parents=True, exist_ok=True)
        fc.write_bytes(fonts_conf)
        fc.chmod(0o444)

    # Nix runtime closure + font + minimal XKB keymap files into SFS
    for store_path in sorted(closure):
        _, real_host = prep159.resolve_store_file(store_path)
        prep159.install(real_host, sfs / store_path.lstrip("/"), 0o555)
    prep159.install(font_host, sfs / font_store.lstrip("/"), 0o444)
    xkb_src = STORE / p159.NIX_XKB_DATA.removeprefix("/nix/store/") / "share/X11/xkb"
    for rel_xkb in (
        "rules/evdev", "keycodes/evdev", "keycodes/aliases",
        "types/complete", "types/basic", "types/mousekeys", "types/pc",
        "types/iso9995", "types/level5", "types/extra", "types/numpad",
        "compat/complete", "compat/basic", "compat/iso9995", "compat/mousekeys",
        "compat/accessx", "compat/misc", "compat/xfree86", "compat/level5",
        "compat/caps", "compat/ledcaps", "compat/lednum", "compat/ledscroll",
        "symbols/pc", "symbols/us", "symbols/inet", "symbols/srvr_ctrl",
        "symbols/keypad", "symbols/altwin", "symbols/eurosign", "symbols/latin",
    ):
        src_f = xkb_src / rel_xkb
        if src_f.is_file():
            dst_rel = (p159.NIX_XKB_DATA + "/share/X11/xkb/" + rel_xkb).lstrip("/")
            prep159.install(src_f, sfs / dst_rel, 0o444)

    for root_dir in (sfs, vdb):
        for d in [root_dir, *root_dir.rglob("*")]:
            if d.is_dir():
                d.chmod(0o755)

    disk = dest / "payload.ext4"
    vdb_bytes = sum(p.stat().st_size for p in vdb.rglob("*") if p.is_file())
    size_mib = max(128, (vdb_bytes >> 20) + 64)
    with disk.open("xb") as f:
        f.truncate(size_mib * 1024 * 1024)
    prep159.call("mke2fs", "-q", "-t", "ext4", "-O", "^has_journal", "-L", "os160", "-d", str(vdb), str(disk))
    prep159.call("e2fsck", "-fn", str(disk))
    disk.chmod(0o400)
    for rel in (
        "bin/supervise", "bin/session", "bin/adopt", "bin/ipc_probe",
        "bin/compositor", "bin/auto-ui-tool", "bin/ui-desktop", "bin/hello-ac.elf",
        "packages/counter/bin/autonix-counter",
        "packages-bad/counter/bin/autonix-counter",
    ):
        raw = sp.check_output(["debugfs", "-R", f"cat {rel}", str(disk)])
        require(hashlib.sha256(raw).hexdigest() == sha(vdb / rel), f"ext4 readback {rel}")

    require(source() == sources, "guest sources changed during build")
    aunix_meta = dict(prior["aunix"], bundle=str(BUNDLE), payload=ref(disk))
    aunix_meta.pop("export", None)
    require(aunix_meta["sha256"]["root.raw"] == ROOT_SHA, "Aunix root.raw pin")

    return dict(
        plan=160,
        prior_153=LOCK_153,
        prior_159=P159_MANIFEST_SHA,
        pinned_src=PINNED_SRC,
        sources=sources,
        limits=LIMITS,
        elfs=elf_meta,
        closure=closure,
        font=dict(path=font_store, sha256=font_sha),
        tamper=m159["tamper"],
        build_seconds=rust["build_seconds"],
        hello=dict(sha256=HELLO_SHA),
        stage=dict(root=str(sfs), files=tree(sfs), vdb=tree(vdb)),
        aunix=aunix_meta,
    )


if __name__ == "__main__":
    t0 = time.monotonic()
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["payload", "kernel"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--payload", type=Path)
    parser.add_argument("--variant", choices=["e", "development"], default="e")
    parser.add_argument("--reuse-sfs", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    scope()
    dest = fresh(args.out)
    if args.action == "payload":
        m = payload(dest, args.jobs)
    else:
        import kernel as k160
        m = load(args.payload)
        require(m["sources"] == source() and "zcore" not in m, "wrong payload manifest")
        m["zcore"] = k160.build(dest, m, args.variant, reuse_sfs=args.reuse_sfs)
    m["seconds"] = time.monotonic() - t0
    write(dest / "manifest.json", transform(m, True))
    print(dest, sha(dest / "manifest.json"), f"{m['seconds']:.3f}s", flush=True)
