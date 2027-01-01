"""PLAN-165 explicit offline builder for Track 2 Phase 2 `auto-compositor`
and frozen Aunix / StarryOS ARM64 KVM test images.

All Rust/C compilation and ext4 assembly happen ONLY here.
Runners, checkers, controls, and Python unit tests are strictly build-free.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess as sp
import time

from profile165 import (
    ALPINE_TAR, ALPINE_TAR_SHA, HERE, NIX_GLIBC_LIB, NIX_WL_STORE_HOST,
    NIX_WL_STORE_REL, NIX_XKB_STORE_HOST, NIX_XKB_STORE_REL, P, P162,
    P163_MANIFEST, P163_MANIFEST_SHA, REPO_ROOT, ROOT_SHA, STARRY_BIN_SHA,
    fresh, plain, ref, require, scope, sha, source, transform, write,
)
import profile163 as p163


def _run(cmd: list[str], log_path: Path, *, cwd: Path | None = None, env: dict | None = None):
    with log_path.open("wb") as f:
        r = sp.run(cmd, cwd=cwd, env=env, stdout=f, stderr=sp.STDOUT)
    if r.returncode != 0:
        tail = log_path.read_text("utf-8", "replace")[-2000:]
        raise RuntimeError(f"command failed ({r.returncode}): {cmd}\n{tail}")


def _build_compositor(dest: Path) -> tuple[Path, list[str], str]:
    sfs_nix = P162 / "formal06-kernel/sfs-root/nix/store"
    gcc_libs = sorted(sfs_nix.glob("*-gcc-*-lib/lib"))
    require(bool(gcc_libs), "missing frozen gcc lib in P162 sfs-root")
    nix_gcc_rel = f"/nix/store/{gcc_libs[0].parent.name}/lib"

    comp_dir = REPO_ROOT / "host/compositor"
    target_dir = P / "comp-target"
    env = dict(os.environ, CARGO_TARGET_DIR=str(target_dir))
    env["CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_RUSTFLAGS"] = (
        f"-C link-arg=-Wl,--dynamic-linker={NIX_GLIBC_LIB}/ld-linux-aarch64.so.1 "
        f"-C link-arg=-Wl,-rpath,{NIX_GLIBC_LIB}:{nix_gcc_rel}"
    )

    _run(["cargo", "test", "--offline"], dest / "cargo-test.log", cwd=comp_dir, env=dict(os.environ, CARGO_TARGET_DIR=str(target_dir)))
    _run(
        ["cargo", "build", "--release", "--offline", "--target", "aarch64-unknown-linux-gnu"],
        dest / "cargo-build.log",
        cwd=comp_dir,
        env=env,
    )
    src_bin = target_dir / "aarch64-unknown-linux-gnu/release/auto-compositor"
    require(src_bin.is_file(), f"missing built auto-compositor: {src_bin}")
    dst_bin = dest / "auto-compositor"
    shutil.copyfile(src_bin, dst_bin)
    dst_bin.chmod(0o555)

    dyn = sp.check_output(["readelf", "-d", str(dst_bin)], text=True)
    needed = []
    for ln in dyn.splitlines():
        if "(NEEDED)" in ln and "[" in ln and "]" in ln:
            needed.append(ln.split("[", 1)[1].split("]", 1)[0])
    for forbidden in ("libwayland", "libdrm", "libgbm", "libseat", "libinput", "libxkbcommon", "libcosmic", "weston"):
        require(not any(forbidden in lib for lib in needed), f"forbidden dynamic dep {forbidden} in {needed}")
    require("libc.so.6" in needed, f"expected libc.so.6 in {needed}")

    rustc_v = sp.check_output(["rustc", "-vV"], text=True).strip()
    return dst_bin, needed, rustc_v


def _build_guest_c(dest: Path) -> dict[str, Path]:
    wl_dir = dest / "wl-gen"
    wl_dir.mkdir(mode=0o700)
    xdg_xml = Path("/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml")
    dmabuf_xml = Path("/usr/share/wayland-protocols/unstable/linux-dmabuf/linux-dmabuf-unstable-v1.xml")
    require(xdg_xml.is_file() and dmabuf_xml.is_file(), "missing wayland-protocols XML")
    _run(["wayland-scanner", "client-header", str(xdg_xml), str(wl_dir / "xdg-shell.h")], dest / "wl-xdg-h.log")
    _run(["wayland-scanner", "private-code", str(xdg_xml), str(wl_dir / "xdg-shell.c")], dest / "wl-xdg-c.log")
    _run(["wayland-scanner", "client-header", str(dmabuf_xml), str(wl_dir / "linux-dmabuf.h")], dest / "wl-db-h.log")
    _run(["wayland-scanner", "private-code", str(dmabuf_xml), str(wl_dir / "linux-dmabuf.c")], dest / "wl-db-c.log")

    wl_rpath = f"{NIX_GLIBC_LIB}:{NIX_WL_STORE_REL}"
    xkb_rpath = f"{NIX_GLIBC_LIB}:{NIX_WL_STORE_REL}:{NIX_XKB_STORE_REL}"
    ld_flag = f"-Wl,--dynamic-linker={NIX_GLIBC_LIB}/ld-linux-aarch64.so.1"

    out = {}

    drm_client = dest / "drm_client"
    _run(
        [
            "aarch64-linux-gnu-gcc", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{wl_dir}", "-I/usr/include",
            str(plain(REPO_ROOT / "experiments/compositor/arm64/guest/drm_client.c")),
            str(wl_dir / "xdg-shell.c"),
            f"-L{NIX_WL_STORE_HOST}", "-lwayland-client",
            ld_flag, f"-Wl,-rpath,{wl_rpath}", "-o", str(drm_client),
        ],
        dest / "build-drm-client.log",
    )
    drm_client.chmod(0o555)
    out["drm_client"] = drm_client

    tc = dest / "text_clip_client"
    _run(
        [
            "aarch64-linux-gnu-gcc", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{wl_dir}", "-I/usr/include",
            str(plain(HERE / "guest/text_clip_client.c")),
            str(wl_dir / "xdg-shell.c"),
            f"-L{NIX_WL_STORE_HOST}", f"-L{NIX_XKB_STORE_HOST}",
            "-lwayland-client", "-lxkbcommon",
            ld_flag, f"-Wl,-rpath,{xkb_rpath}", "-o", str(tc),
        ],
        dest / "build-text-clip.log",
    )
    tc.chmod(0o555)
    out["text_clip_client"] = tc

    db = dest / "dmabuf_client"
    _run(
        [
            "aarch64-linux-gnu-gcc", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{wl_dir}", "-I/usr/include",
            str(plain(HERE / "guest/dmabuf_client.c")),
            str(wl_dir / "xdg-shell.c"), str(wl_dir / "linux-dmabuf.c"),
            f"-L{NIX_WL_STORE_HOST}", "-lwayland-client",
            ld_flag, f"-Wl,-rpath,{wl_rpath}", "-o", str(db),
        ],
        dest / "build-dmabuf-client.log",
    )
    db.chmod(0o555)
    out["dmabuf_client"] = db

    al = dest / "alpha_client"
    _run(
        [
            "aarch64-linux-gnu-gcc", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{wl_dir}", "-I/usr/include",
            str(plain(HERE / "guest/alpha_client.c")),
            str(wl_dir / "xdg-shell.c"),
            f"-L{NIX_WL_STORE_HOST}", "-lwayland-client",
            ld_flag, f"-Wl,-rpath,{wl_rpath}", "-o", str(al),
        ],
        dest / "build-alpha-client.log",
    )
    al.chmod(0o555)
    out["alpha_client"] = al

    sess = dest / "session165"
    _run(
        [
            "aarch64-linux-gnu-gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror",
            "-o", str(sess), str(plain(HERE / "guest/session165.c")),
        ],
        dest / "build-session165.log",
    )
    sess.chmod(0o555)
    out["session165"] = sess
    return out


def _build_images(dest: Path, comp_bin: Path, bins: dict[str, Path]) -> tuple[Path, Path]:
    require(sha(plain(ALPINE_TAR)) == ALPINE_TAR_SHA, "alpine tar sha256")
    sfs_root = P162 / "formal06-kernel/sfs-root"
    require((sfs_root / "nix/store").is_dir() and (sfs_root / "run/os153").is_dir(), "missing P162 sfs-root")

    old_umask = os.umask(0o022)
    try:
        # 1. Aunix payload.ext4
        a_stage = dest / "aunix-stage"
        (a_stage / "bin").mkdir(parents=True, mode=0o755)
        for name, src in (
            ("auto-compositor", comp_bin),
            ("drm_client", bins["drm_client"]),
            ("text_clip_client", bins["text_clip_client"]),
            ("dmabuf_client", bins["dmabuf_client"]),
            ("alpha_client", bins["alpha_client"]),
            ("session165", bins["session165"]),
            ("supervise", bins["session165"]),
        ):
            dst = a_stage / "bin" / name
            shutil.copyfile(src, dst)
            dst.chmod(0o555)
        aunix_img = dest / "aunix-payload.ext4"
        with aunix_img.open("wb") as f:
            f.truncate(64 * 1024 * 1024)
        _run(
            ["/usr/sbin/mke2fs", "-q", "-t", "ext4", "-F", "-L", "os165pay", "-d", str(a_stage), str(aunix_img)],
            dest / "mkfs-aunix.log",
        )
        _run(["/usr/sbin/e2fsck", "-fn", str(aunix_img)], dest / "e2fsck-aunix.log")
        shutil.rmtree(a_stage)

        # 2. StarryOS 384 MiB Alpine + frozen Nix + auto-compositor + Phase 2 clients ext4 image
        s_stage = dest / "starry-stage"
        s_stage.mkdir(mode=0o755)
        s_stage.chmod(0o755)
        _run(["tar", "-xzf", str(ALPINE_TAR), "-C", str(s_stage)], dest / "untar-alpine.log")
        shutil.copytree(sfs_root / "nix", s_stage / "nix", symlinks=True)
        (s_stage / "run/os153/bin").mkdir(parents=True, mode=0o755)
        for name, src in (
            ("auto-compositor", comp_bin),
            ("drm_client", bins["drm_client"]),
            ("text_clip_client", bins["text_clip_client"]),
            ("dmabuf_client", bins["dmabuf_client"]),
            ("alpha_client", bins["alpha_client"]),
            ("session165", bins["session165"]),
        ):
            dst = s_stage / "run/os153/bin" / name
            shutil.copyfile(src, dst)
            dst.chmod(0o555)
        (s_stage / "tmp").mkdir(exist_ok=True)
        (s_stage / "tmp").chmod(0o1777)
        init_p = s_stage / "sbin/init"
        if init_p.exists() or init_p.is_symlink():
            init_p.unlink()
        init_p.write_text(
            "#!/bin/sh\n"
            "/run/os153/bin/session165\n"
            "RC=$?\n"
            "sync\n"
            "echo \"OS165_INIT_EXIT rc=$RC\"\n"
            "poweroff -f\n",
            encoding="utf-8",
        )
        init_p.chmod(0o755)

        starry_img = dest / "starry-rootfs-init.img"
        with starry_img.open("wb") as f:
            f.truncate(384 * 1024 * 1024)
        _run(
            ["/usr/sbin/mke2fs", "-q", "-t", "ext4", "-F", "-L", "starry165", "-d", str(s_stage), str(starry_img)],
            dest / "mkfs-starry.log",
        )
        _run(["/usr/sbin/e2fsck", "-fn", str(starry_img)], dest / "e2fsck-starry.log")
        shutil.rmtree(s_stage)
    finally:
        os.umask(old_umask)

    aunix_img.chmod(0o400)
    starry_img.chmod(0o400)
    return aunix_img, starry_img


def main():
    ap = argparse.ArgumentParser(description="PLAN-165 explicit Phase 2 compositor builder")
    ap.add_argument("--out", required=True, help="Fresh directory under P165")
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    dest = fresh(Path(args.out))

    p163_sha = sha(plain(P163_MANIFEST))
    require(p163_sha == P163_MANIFEST_SHA, f"P163 manifest pin mismatch: {p163_sha}")
    p163_m = p163.load(P163_MANIFEST)
    require(p163_m["aunix"]["sha256"]["root.raw"] == ROOT_SHA, "Aunix root.raw pin")
    starry_bin = plain(Path(p163_m["starryos"]["bin"]["path"]))
    require(sha(starry_bin) == STARRY_BIN_SHA, "StarryOS bin pin")

    comp_bin, needed, rustc_v = _build_compositor(dest)
    bins = _build_guest_c(dest)
    aunix_img, starry_img = _build_images(dest, comp_bin, bins)

    aunix_cfg = dict(p163_m["aunix"])
    aunix_cfg["payload"] = ref(aunix_img)

    manifest = dict(
        plan="PLAN-165",
        prep_seconds=round(time.monotonic() - t0, 3),
        source=source(),
        p163_manifest=dict(path=str(P163_MANIFEST), sha256=p163_sha, bytes=P163_MANIFEST.stat().st_size),
        aunix=aunix_cfg,
        compositor=dict(
            bin=ref(comp_bin),
            needed=needed,
            rustc=rustc_v,
            drm_client=ref(bins["drm_client"]),
            text_clip_client=ref(bins["text_clip_client"]),
            dmabuf_client=ref(bins["dmabuf_client"]),
            alpha_client=ref(bins["alpha_client"]),
            session165=ref(bins["session165"]),
        ),
        starryos=dict(
            bin=p163_m["starryos"]["bin"],
            tgoskits_commit=p163_m["tgoskits"]["commit"],
            tgoskits_patch_count=p163_m["tgoskits"]["patch_count"],
            rootfs_init=ref(starry_img),
        ),
    )
    write(dest / "manifest.json", transform(manifest, True))
    print(f"PLAN-165 prepared in {manifest['prep_seconds']}s -> {dest / 'manifest.json'}")
    print(f"  auto-compositor sha256 = {manifest['compositor']['bin']['sha256']} needed={needed}")
    print(f"  aunix-payload   sha256 = {manifest['aunix']['payload']['sha256']}")
    print(f"  starry-rootfs   sha256 = {manifest['starryos']['rootfs_init']['sha256']}")


if __name__ == "__main__":
    main()
