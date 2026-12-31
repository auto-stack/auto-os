"""Explicit PLAN-159 (K-05 D) payload and kernel preparation.

Zero implicit builds exist in run.py, check.py, controls.py, or unit tests.
Only this script compiles Rust/C artifacts and publishes frozen manifests.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess as sp
import time

from profile159 import (
    BUNDLE, FORBIDDEN_X11, HELLO_SHA, HELLO_SRC, HERE, LD, LIMITS, LOCK_153,
    NIX_DEJAVU, NIX_FONTCONFIG, NIX_FREETYPE, NIX_GLIBC, NIX_PATCHELF,
    NIX_WAYLAND, NIX_XKB, P, P153, P156, PINNED_SRC, PREFIX, ROOT_SHA,
    RUNTIME_RPATH, STORE, ab, fresh, load, plain, read, ref, require, scope,
    sha, source, transform, tree, write,
)

CC = "23jyj7s1b10awhkkilbfxsaq3g9i1gdi-gcc-wrapper-15.3.0"
LDWRAP = "s9niqs1smi2c86ydxiibhsjb3d0j2nfn-binutils-wrapper-2.46"
CORE = "3l7ygqcc6v0rbi9d4j1m6phi6sz86j98-coreutils-9.11"
NIX_PATH = ":".join(f"/nix/store/{x}/bin" for x in (CC, LDWRAP, CORE))

# Runtime dlopen()ed libraries in iced/winit/smithay-client-toolkit/fontconfig.
EXTRA_DLOPEN = [
    f"{NIX_WAYLAND}/libwayland-client.so.0",
    f"{NIX_WAYLAND}/libwayland-cursor.so.0",
    f"{NIX_XKB}/libxkbcommon.so.0",
    f"{NIX_FONTCONFIG}/libfontconfig.so.1",
    f"{NIX_FREETYPE}/libfreetype.so.6",
]

FONTS_CONF = f"""<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>{NIX_DEJAVU}/share/fonts/truetype</dir>
  <cachedir>/tmp/os159-fc-cache</cachedir>
  <match target="pattern">
    <test qual="any" name="family"><string>sans-serif</string></test>
    <edit name="family" mode="assign" binding="same"><string>DejaVu Sans</string></edit>
  </match>
</fontconfig>
"""


def call(*cmd, cwd=None, env=None):
    print("+", *cmd, flush=True)
    sp.run(cmd, cwd=cwd, env=env, check=True)


def check_pinned_repos():
    for name, expected in PINNED_SRC.items():
        repo = P / "src" / name
        require(repo.is_dir() and not repo.is_symlink(), f"missing repo {repo}")
        head = sp.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
        require(head == expected, f"{name} commit {head} != {expected}")
        dirty = sp.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True).strip()
        require(not dirty, f"{name} working tree dirty")


def read_elf_meta(path: Path) -> dict:
    raw = path.read_bytes()
    require(len(raw) >= 64 and raw[:4] == b"\x7fELF" and raw[4] == 2 and raw[5] == 1, f"ELF64 LE {path}")
    machine = struct.unpack_from("<H", raw, 18)[0]
    require(machine == 0x00B7, f"expected EM_AARCH64 in {path}, got {machine:#x}")
    out = sp.check_output(["readelf", "-lWd", str(path)], text=True, env=dict(os.environ, LC_ALL="C"))
    m_interp = re.search(r"\[Requesting program interpreter:\s*([^\]]+)\]", out)
    interp = m_interp.group(1).strip() if m_interp else None
    needed = re.findall(r"\(NEEDED\)\s+Shared library:\s+\[([^\]]+)\]", out)
    m_rpath = re.search(r"\((?:RUNPATH|RPATH)\)\s+Library (?:runpath|rpath):\s+\[([^\]]+)\]", out)
    runpath = m_rpath.group(1).strip().split(":") if m_rpath else []
    for lib in needed:
        for bad in FORBIDDEN_X11:
            require(bad not in lib, f"forbidden X11 NEEDED {lib} in {path}")
    return dict(machine="AArch64", interp=interp, needed=needed, runpath=runpath,
                size=len(raw), sha256=sha(path))


def patch_elf_nix(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    dst.chmod(0o755)
    # Strip host debug/symbol bloat so frozen Aunix + zCore payloads stay compact and fast to hash.
    call("strip", "--strip-all", str(dst))
    # Run Nix patchelf inside bwrap so it uses its own Nix glibc cleanly.
    rel_pe = "/nix/" + str(NIX_PATCHELF.relative_to(P156 / "root-nix"))
    call(
        "bwrap", "--unshare-all", "--die-with-parent",
        "--ro-bind", str(STORE), "/nix/store",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--bind", str(dst.parent), "/work",
        "--clearenv", "--setenv", "LC_ALL", "C",
        rel_pe, "--set-interpreter", LD, "--set-rpath", RUNTIME_RPATH,
        f"/work/{dst.name}",
    )
    meta = read_elf_meta(dst)
    require(meta["interp"] == LD, f"bad PT_INTERP {meta['interp']} on {dst}")
    return meta


def resolve_store_file(store_path: str) -> tuple[str, Path]:
    cur = store_path
    for _ in range(16):
        require(cur.startswith("/nix/store/"), f"store path escaped: {cur}")
        host = STORE / cur.removeprefix("/nix/store/")
        if host.is_symlink():
            target = os.readlink(host)
            if target.startswith("/nix/store/"):
                cur = os.path.normpath(target)
            else:
                cur = os.path.normpath(str(Path(cur).parent / target))
        else:
            require(host.is_file(), f"missing store file {cur}")
            return cur, host
    raise ValueError(f"symlink loop for {store_path}")


def resolve_nix_closure(elfs: list[Path], extra_paths: list[str]) -> dict[str, dict]:
    """Recursively resolve every NEEDED .so from Nix STORE and verify exact match with Aunix root.raw."""
    search_dirs = RUNTIME_RPATH.split(":")
    queue: list[str] = list(extra_paths)
    seen_store_paths: dict[str, dict] = {}

    def find_in_dirs(soname: str, dirs: list[str]) -> str:
        for d in dirs + search_dirs:
            cand = STORE / (d.removeprefix("/nix/store/") + "/" + soname)
            if cand.exists() or cand.is_symlink():
                return d.rstrip("/") + "/" + soname
        raise ValueError(f"cannot resolve {soname} in Nix store")

    # Seed with ld-linux-aarch64.so.1 and every ELF's NEEDED
    queue.append(LD)
    for elf in elfs:
        meta = read_elf_meta(elf)
        for lib in meta["needed"]:
            queue.append(find_in_dirs(lib, meta["runpath"]))

    while queue:
        store_path = queue.pop(0)
        if store_path in seen_store_paths:
            continue
        real_store, real_path = resolve_store_file(store_path)
        # Verify exact bytes against Aunix root.raw using the resolved regular file path.
        raw = sp.check_output(["debugfs", "-R", f"cat {real_store}", str(BUNDLE / "root.raw")])
        digest = sha(real_path)
        require(hashlib.sha256(raw).hexdigest() == digest, f"Aunix root.raw mismatch for {store_path}")
        meta = read_elf_meta(real_path)
        seen_store_paths[store_path] = dict(
            sha256=digest,
            size=meta["size"],
            needed=meta["needed"],
            real=real_store,
        )
        for lib in meta["needed"]:
            if lib == "ld-linux-aarch64.so.1":
                queue.append(LD)
            else:
                queue.append(find_in_dirs(lib, meta["runpath"]))
    return seen_store_paths


def compile_c_tools(dest: Path) -> Path:
    out = fresh(dest / "c-bins")
    gen = fresh(dest / "wl-gen")
    proto = Path("/usr/share/wayland-protocols")
    for rel in ("stable/xdg-shell/xdg-shell", "unstable/xdg-decoration/xdg-decoration-unstable-v1"):
        stem = Path(rel).name
        call("wayland-scanner", "server-header", str(proto / f"{rel}.xml"), str(gen / f"{stem}.h"))
        call("wayland-scanner", "private-code", str(proto / f"{rel}.xml"), str(gen / f"{stem}.c"))
    for hdr in ("wayland-server.h", "wayland-server-core.h", "wayland-server-protocol.h",
                "wayland-util.h", "wayland-version.h"):
        shutil.copyfile(Path("/usr/include") / hdr, gen / hdr)

    bwrap_base = [
        "bwrap", "--unshare-all", "--die-with-parent",
        "--ro-bind", str(STORE), "/nix/store",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--ro-bind", str(HERE / "guest"), "/src",
        "--ro-bind", str(gen), "/gen",
        "--bind", str(out), "/out",
        "--clearenv", "--setenv", "PATH", NIX_PATH, "--setenv", "LC_ALL", "C",
        "--setenv", "NIX_DONT_SET_RPATH_aarch64_unknown_linux_gnu", "1",
        "--chdir", "/out", f"/nix/store/{CC}/bin/gcc",
    ]
    wl_rpath = f"{NIX_WAYLAND}:/nix/store/cgwyj8pmqc6rabgcpmg2ypmzcirha049-libffi-3.8.0/lib:{NIX_GLIBC}"
    call(
        *bwrap_base, "-std=gnu11", "-g", "-Og", "-march=armv8-a",
        "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
        "-fPIE", "-pie", "-I/gen",
        f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{wl_rpath}",
        "/src/compositor.c", "/gen/xdg-shell.c", "/gen/xdg-decoration-unstable-v1.c",
        f"{NIX_WAYLAND}/libwayland-server.so.0", "-o", "/out/compositor",
    )
    for name in ("probe_dev", "supervise"):
        call(
            *bwrap_base, "-std=gnu11", "-g", "-Og", "-march=armv8-a",
            "-Wall", "-Wextra", "-Werror", "-fPIE", "-pie",
            f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{NIX_GLIBC}",
            f"/src/{name}.c", "-o", f"/out/{name}",
        )
    return out


def build_counter_and_launcher(dest: Path, jobs: int) -> dict:
    auto_ui = P / "src/auto-ui"
    t_ui = P / "target-ui"
    t_cnt = P / "target-counter"
    t_ui.mkdir(exist_ok=True)
    t_cnt.mkdir(exist_ok=True)
    env = dict(os.environ, CARGO_NET_OFFLINE="true", LC_ALL="C")

    t0 = time.monotonic()
    call(
        "cargo", "build", "--offline", "--locked", "--release",
        "-j", str(jobs),
        "--manifest-path", str(auto_ui / "Cargo.toml"),
        "--target-dir", str(t_ui),
        "-p", "auto-ui-tools", "--bin", "emit-aunix-a2r-app",
        env=env,
    )
    launcher_host = t_ui / "release/emit-aunix-a2r-app"
    require(launcher_host.is_file(), "missing host emit-aunix-a2r-app")
    t_launcher = time.monotonic() - t0

    crate_dir = fresh(dest / "counter-crate")
    emit_json = dest / "emit.json"
    call(
        str(launcher_host), "emit",
        "--package-target", "spark-arm64-dev",
        "--project", str(auto_ui / "examples/ui/002-counter"),
        "--app-id", "counter",
        "--out-crate", str(crate_dir),
        "--workspace", str(auto_ui),
        "--json-out", str(emit_json),
        env=env,
    )
    # Strip X11 opt-in from generated temporary crate so Counter is strictly pure Wayland.
    cargo_toml = crate_dir / "Cargo.toml"
    text = cargo_toml.read_text()
    require('features = ["linux-x11"]' in text, "expected spark-arm64-dev linux-x11 feature")
    text = text.replace(', features = ["linux-x11"]', "")
    cargo_toml.write_text(text)

    t1 = time.monotonic()
    call(
        "cargo", "build", "--offline", "--release",
        "-j", str(jobs),
        "--manifest-path", str(cargo_toml),
        "--target-dir", str(t_cnt),
        env=env,
    )
    counter_host = t_cnt / "release/autonix-counter"
    require(counter_host.is_file(), "missing autonix-counter")
    t_counter = time.monotonic() - t1

    bins = fresh(dest / "rust-bins")
    launcher_meta = patch_elf_nix(launcher_host, bins / "emit-aunix-a2r-app")
    counter_meta = patch_elf_nix(counter_host, bins / "autonix-counter")

    stage_tmp = fresh(dest / "pkg-stage")
    pkg_dir = dest / "packages/counter"
    pkg_dir.parent.mkdir(parents=True)
    rel_out = dest / "releases/counter.release.json"
    rel_out.parent.mkdir(parents=True)
    call(
        str(launcher_host), "finalize",
        "--package-target", "spark-arm64-dev",
        "--staging", str(stage_tmp),
        "--app-id", "counter",
        "--elf", str(bins / "autonix-counter"),
        "--build-record", str(crate_dir / "build-record.json"),
        "--release-out", str(rel_out),
        "--target-dir", str(pkg_dir),
        env=env,
    )
    # Verify good package with host tool before creating tampered copy.
    call(
        str(launcher_host), "verify",
        "--package-target", "spark-arm64-dev",
        "--pkg", str(pkg_dir),
        "--release", str(rel_out),
        env=env,
    )

    # Create controlled 1-byte tampered bad package (flip 1 bit at last byte of ELF).
    bad_dir = dest / "packages/counter-bad"
    shutil.copytree(pkg_dir, bad_dir)
    bad_elf = bad_dir / "bin/autonix-counter"
    bad_elf.chmod(0o644)
    data = bytearray(bad_elf.read_bytes())
    offset = len(data) - 1
    data[offset] ^= 0x01
    bad_elf.write_bytes(data)
    bad_elf.chmod(0o555)
    bad_sha = sha(bad_elf)
    require(bad_sha != counter_meta["sha256"], "tamper did not change sha256")

    return dict(
        launcher=bins / "emit-aunix-a2r-app",
        launcher_meta=launcher_meta,
        counter=pkg_dir / "bin/autonix-counter",
        counter_meta=counter_meta,
        pkg_good=pkg_dir,
        pkg_bad=bad_dir,
        release=rel_out,
        tamper=dict(offset=offset, good_sha256=counter_meta["sha256"], bad_sha256=bad_sha),
        build_seconds=dict(launcher=t_launcher, counter=t_counter),
    )


def install(src: Path, dst: Path, mode: int = 0o555):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src.resolve(strict=True), dst)
    dst.chmod(mode)


def payload(dest: Path, jobs: int) -> dict:
    check_pinned_repos()
    prior_lock = P153 / "batch02/manifest.json"
    require(sha(prior_lock) == LOCK_153, "PLAN-153 baseline lock")
    prior = read(prior_lock)
    require(sha(HELLO_SRC) == HELLO_SHA, "static hello-ac.elf")
    sources = source()

    c_bins = compile_c_tools(dest)
    rust = build_counter_and_launcher(dest, jobs)

    elfs = [
        c_bins / "compositor",
        c_bins / "probe_dev",
        c_bins / "supervise",
        rust["launcher"],
        rust["counter"],
    ]
    elf_meta = {e.name: read_elf_meta(e) for e in elfs}
    for name, meta in elf_meta.items():
        require(meta["interp"] == LD, f"wrong PT_INTERP in {name}: {meta['interp']}")

    closure = resolve_nix_closure(elfs, EXTRA_DLOPEN)

    # Assemble sfs-root (for zCore) and vdb (for Aunix KVM /run/os153).
    sfs = fresh(dest / "sfs-root")
    vdb = fresh(dest / "vdb")
    for d in ("dev", "tmp"):
        (sfs / d).mkdir()

    # Copy Nix shared library closure into sfs-root (Aunix already has /nix/store in root.raw).
    for store_path in sorted(closure):
        _, real_host = resolve_store_file(store_path)
        install(real_host, sfs / store_path.lstrip("/"), 0o555)

    # Copy DejaVuSans.ttf font into sfs-root (verify exact match with Aunix root.raw).
    font_store = f"{NIX_DEJAVU}/share/fonts/truetype/DejaVuSans.ttf"
    font_host = STORE / font_store.removeprefix("/nix/store/")
    font_raw = sp.check_output(["debugfs", "-R", f"cat {font_store}", str(BUNDLE / "root.raw")])
    font_sha = sha(font_host.resolve(strict=True))
    require(hashlib.sha256(font_raw).hexdigest() == font_sha, "DejaVuSans.ttf mismatch")
    install(font_host, sfs / font_store.lstrip("/"), 0o444)

    # Install identical /run/os153 tree into both sfs-root/run/os153 and vdb/.
    for base in (sfs / PREFIX.strip("/"), vdb):
        for name in ("compositor", "probe_dev", "supervise"):
            install(c_bins / name, base / "bin" / name, 0o555)
        install(rust["launcher"], base / "bin/emit-aunix-a2r-app", 0o555)
        install(HELLO_SRC, base / "bin/hello-ac.elf", 0o555)
        fc = base / "etc/fonts.conf"
        fc.parent.mkdir(parents=True, exist_ok=True)
        fc.write_text(FONTS_CONF)
        fc.chmod(0o444)
        install(rust["release"], base / "releases/counter.release.json", 0o444)
        for pkg_name, pkg_src in (("counter", rust["pkg_good"]), ("counter-bad", rust["pkg_bad"])):
            for f in sorted(pkg_src.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(pkg_src)
                    mode = 0o555 if rel.parts[0] == "bin" else 0o444
                    install(f, base / "packages" / pkg_name / rel, mode)
    # Also place zCore ROOTPROC at /bin/supervise (identical bytes).
    install(c_bins / "supervise", sfs / "bin/supervise", 0o555)

    for root in (sfs, vdb):
        for d in [root, *root.rglob("*")]:
            if d.is_dir():
                d.chmod(0o755)

    # Pack payload.ext4 for Aunix KVM vdb.
    vdb_bytes = sum(f.stat().st_size for f in vdb.rglob("*") if f.is_file())
    ext4_mib = max(64, (vdb_bytes >> 20) + 48)
    disk = dest / "payload.ext4"
    with disk.open("xb") as f:
        f.truncate(ext4_mib << 20)
    call("mke2fs", "-q", "-t", "ext4", "-O", "^has_journal", "-L", "os159", "-d", str(vdb), str(disk))
    disk.chmod(0o400)
    call("e2fsck", "-fn", str(disk))
    for check_rel in (
        "bin/supervise", "bin/compositor", "bin/emit-aunix-a2r-app", "bin/hello-ac.elf",
        "packages/counter/bin/autonix-counter", "packages/counter-bad/bin/autonix-counter",
        "releases/counter.release.json",
    ):
        raw = sp.check_output(["debugfs", "-R", f"cat /{check_rel}", str(disk)])
        require(hashlib.sha256(raw).hexdigest() == sha(vdb / check_rel), f"ext4 readback {check_rel}")

    require(source() == sources, "guest sources changed during build")
    aunix_meta = dict(prior["aunix"], bundle=str(BUNDLE), payload=ref(disk))
    aunix_meta.pop("export", None)
    require(aunix_meta["sha256"]["root.raw"] == ROOT_SHA, "Aunix root.raw pin")

    return dict(
        plan=159,
        prior=LOCK_153,
        pinned_src=PINNED_SRC,
        sources=sources,
        limits=LIMITS,
        elfs=elf_meta,
        closure=closure,
        font=dict(path=font_store, sha256=font_sha),
        tamper=rust["tamper"],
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
    parser.add_argument("--variant", choices=["d", "development"], default="d")
    parser.add_argument("--reuse-sfs", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    scope()
    dest = fresh(args.out)
    if args.action == "payload":
        m = payload(dest, args.jobs)
    else:
        import kernel
        m = load(args.payload)
        require(m["sources"] == source() and "zcore" not in m, "wrong payload manifest")
        m["zcore"] = kernel.build(dest, m, args.variant, reuse_sfs=args.reuse_sfs)
    m["seconds"] = time.monotonic() - t0
    write(dest / "manifest.json", transform(m, True))
    print(dest, sha(dest / "manifest.json"), f"{m['seconds']:.3f}s", flush=True)
