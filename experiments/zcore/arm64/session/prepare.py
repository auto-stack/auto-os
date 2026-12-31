"""Explicit preparation for PLAN-162: build multi-window compositor, notes_pad, session162,
stage dual-end Aunix/zCore payloads (reusing frozen PLAN-160/161 binaries), and build 31-patch zCore.
"""
import argparse
import importlib.util as _ilu
import os
from pathlib import Path
import shutil
import subprocess as sp
import time

from profile162 import (
    HERE, P, P160, P160_MANIFEST, P160_MANIFEST_SHA, P161, P161_MANIFEST,
    P161_MANIFEST_SHA, STORE, WIN, fresh, load, p159, plain, ref, require,
    scope, sha, source, transform, tree, write,
)
import kernel as k162

_sp = _ilu.spec_from_file_location("prep159", WIN / "prepare.py")
prep159 = _ilu.module_from_spec(_sp)
_sp.loader.exec_module(prep159)


def compile_guest_bins(dest: Path) -> Path:
    out = fresh(dest / "c-bins")
    gen = fresh(dest / "wl-gen")
    proto = Path("/usr/share/wayland-protocols")
    for rel in ("stable/xdg-shell/xdg-shell", "unstable/xdg-decoration/xdg-decoration-unstable-v1"):
        stem = Path(rel).name
        prep159.call("wayland-scanner", "server-header", str(proto / f"{rel}.xml"), str(gen / f"{stem}.h"))
        prep159.call("wayland-scanner", "private-code", str(proto / f"{rel}.xml"), str(gen / f"{stem}.c"))
    prep159.call(
        "wayland-scanner", "client-header",
        str(proto / "stable/xdg-shell/xdg-shell.xml"),
        str(gen / "xdg-shell-client.h"),
    )
    for hdr in (
        "wayland-server.h", "wayland-server-core.h", "wayland-server-protocol.h",
        "wayland-client.h", "wayland-client-core.h", "wayland-client-protocol.h",
        "wayland-util.h", "wayland-version.h",
    ):
        shutil.copyfile(Path("/usr/include") / hdr, gen / hdr)

    bwrap_base = [
        "bwrap", "--unshare-all", "--die-with-parent",
        "--ro-bind", str(STORE), "/nix/store",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--ro-bind", str(HERE / "guest"), "/src",
        "--ro-bind", str(gen), "/gen",
        "--bind", str(out), "/out",
        "--clearenv", "--setenv", "PATH", prep159.NIX_PATH, "--setenv", "LC_ALL", "C",
        "--setenv", "NIX_DONT_SET_RPATH_aarch64_unknown_linux_gnu", "1",
        "--chdir", "/out", f"/nix/store/{prep159.CC}/bin/gcc",
    ]
    wl_rpath = f"{p159.NIX_WAYLAND}:/nix/store/cgwyj8pmqc6rabgcpmg2ypmzcirha049-libffi-3.8.0/lib:{p159.NIX_GLIBC}"
    prep159.call(
        *bwrap_base, "-std=gnu11", "-g", "-O2", "-march=armv8-a",
        "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
        "-fPIE", "-pie", "-I/gen",
        f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{wl_rpath}",
        "/src/compositor_multi.c", "/gen/xdg-shell.c", "/gen/xdg-decoration-unstable-v1.c",
        f"{p159.NIX_WAYLAND}/libwayland-server.so.0", "-o", "/out/compositor_multi",
    )
    prep159.call(
        *bwrap_base, "-std=gnu11", "-g", "-O2", "-march=armv8-a",
        "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
        "-fPIE", "-pie", "-I/gen",
        f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{wl_rpath}",
        "/src/notes_pad.c", "/gen/xdg-shell.c",
        f"{p159.NIX_WAYLAND}/libwayland-client.so.0", "-o", "/out/notes_pad",
    )
    prep159.call(
        *bwrap_base, "-std=gnu11", "-g", "-O2", "-march=armv8-a",
        "-Wall", "-Wextra", "-Werror", "-fPIE", "-pie",
        f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{p159.NIX_GLIBC}",
        "/src/session162.c", "-o", "/out/session162",
    )
    for fn in ("compositor_multi", "notes_pad", "session162"):
        (out / fn).chmod(0o755)
    return out


def stage_dual_payloads(dest: Path, cbins: Path) -> tuple[dict, Path]:
    """Copy frozen PLAN-160 sfs-root & vdb, add /data mountpoint + PLAN-161 wfi_probe + PLAN-162 bins."""
    src_sfs = P160 / "payload10/sfs-root"
    src_vdb = P160 / "payload10/vdb"
    wfi_probe = plain(P161 / "formal02-kernel/wfi-bin/wfi_probe")

    sfs = dest / "sfs-root"
    vdb = dest / "vdb"
    shutil.copytree(src_sfs, sfs)
    shutil.copytree(src_vdb, vdb)

    # Create /data mountpoint in sfs-root for writable VirtIO-Blk SFS
    (sfs / "data").mkdir(exist_ok=True, mode=0o755)

    # Install PLAN-162 binaries + PLAN-161 wfi_probe into both sfs-root and vdb
    for dst_name, src_path in (
        ("compositor_multi", cbins / "compositor_multi"),
        ("notes_pad", cbins / "notes_pad"),
        ("wfi_probe", wfi_probe),
    ):
        for target in (sfs / "run/os153/bin" / dst_name, vdb / "bin" / dst_name):
            target.unlink(missing_ok=True)
            shutil.copy2(src_path, target)
            target.chmod(0o755)

    # Replace /bin/session (zCore ROOTPROC) and /run/os153/bin/supervise (Aunix init entry) with session162
    for target in (
        sfs / "bin/session",
        sfs / "run/os153/bin/session",
        vdb / "bin/session",
        vdb / "bin/supervise",
    ):
        target.unlink(missing_ok=True)
        shutil.copy2(cbins / "session162", target)
        target.chmod(0o755)

    for root_dir in (sfs, vdb):
        for d in [root_dir, *root_dir.rglob("*")]:
            if d.is_dir():
                d.chmod(0o755)

    # Build Aunix payload.ext4
    disk = dest / "payload.ext4"
    vdb_bytes = sum(p.stat().st_size for p in vdb.rglob("*") if p.is_file())
    size_mib = max(128, (vdb_bytes >> 20) + 64)
    with disk.open("xb") as f:
        f.truncate(size_mib * 1024 * 1024)
    prep159.call("mke2fs", "-q", "-t", "ext4", "-O", "^has_journal", "-L", "os162", "-d", str(vdb), str(disk))
    prep159.call("e2fsck", "-fn", str(disk))
    disk.chmod(0o400)

    elfs = {
        name: prep159.read_elf_meta(vdb / "bin" / name)
        for name in ("compositor_multi", "notes_pad", "session", "adopt", "auto-ui-tool", "ui-desktop", "wfi_probe")
    }
    stage = dict(
        root=str(sfs),
        vdb_root=str(vdb),
        files=tree(sfs),
        vdb=tree(vdb),
        elfs=elfs,
    )
    return stage, disk


def main():
    ap = argparse.ArgumentParser(description="Prepare PLAN-162 multi-app payloads and 31-patch zCore kernel")
    ap.add_argument("--dest", required=True, type=Path)
    args = ap.parse_args()

    t0 = time.monotonic()
    scope()
    dest = fresh(args.dest)
    require(sha(plain(P160_MANIFEST)) == P160_MANIFEST_SHA, "frozen PLAN-160 manifest")
    require(sha(plain(P161_MANIFEST)) == P161_MANIFEST_SHA, "frozen PLAN-161 manifest")
    m160 = load(P160_MANIFEST)

    cbins = compile_guest_bins(dest)
    stage, payload_ext4 = stage_dual_payloads(dest, cbins)
    z = k162.build(dest, stage)

    aunix_meta = dict(m160["aunix"], payload=ref(payload_ext4))
    manifest = dict(
        plan="PLAN-162",
        source=source(),
        p160_manifest=ref(P160_MANIFEST),
        p161_manifest=ref(P161_MANIFEST),
        stage=stage,
        aunix=aunix_meta,
        zcore=z,
        prep_seconds=round(time.monotonic() - t0, 3),
    )
    write(dest / "manifest.json", transform(manifest, True))
    print(f"PLAN-162 prepared at {dest} in {manifest['prep_seconds']:.3f}s os_sha256={z['os_sha256'][:16]}...")


if __name__ == "__main__":
    main()
