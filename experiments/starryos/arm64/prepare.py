"""PLAN-163 explicit build & offline StarryOS ARM64 image preparer.

All Rust/C compilation and ext4 rootfs assembly happen ONLY here.
Runners, checkers, controls, and unit tests are strictly build-free.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess as sp
import time

from profile163 import (
    ALPINE_TAR, ALPINE_TAR_SHA, FROZEN_ELF_RELS, HELLO_SHA, HERE, P, P162,
    P162_MANIFEST, ROOT_SHA, STARRY_FEATURES, STARRY_NIGHTLY, STARRY_TARGET,
    TGOSKITS, TGOSKITS_COMMIT, fresh, plain, ref, require, scope, sha, source,
    transform, write,
)
import profile162 as p162


def _run(cmd: list[str], log_path: Path, *, cwd: Path | None = None, env: dict | None = None):
    with log_path.open("wb") as f:
        r = sp.run(cmd, cwd=cwd, env=env, stdout=f, stderr=sp.STDOUT)
    if r.returncode != 0:
        tail = log_path.read_text("utf-8", "replace")[-2000:]
        raise RuntimeError(f"command failed ({r.returncode}): {cmd}\n{tail}")


def _starry_env() -> dict[str, str]:
    rustup = P / "rustup"
    cargo = P / "cargo"
    wrapper_bin = P / "bin"
    tc_bin = rustup / "toolchains" / f"{STARRY_NIGHTLY}-aarch64-unknown-linux-gnu/bin"
    require(tc_bin.is_dir(), f"missing isolated toolchain: {tc_bin}")
    require((wrapper_bin / "aarch64-linux-musl-gcc").is_file(), "missing musl gcc wrapper")
    env = dict(os.environ)
    env["RUSTUP_HOME"] = str(rustup)
    env["CARGO_HOME"] = str(cargo)
    env["RUSTUP_TOOLCHAIN"] = STARRY_NIGHTLY
    env["PATH"] = f"{wrapper_bin}:{tc_bin}:{cargo / 'bin'}:{env.get('PATH', '')}"
    env["AX_ARCH"] = "aarch64"
    env["AX_TARGET"] = STARRY_TARGET
    env["AX_LOG"] = "warn"
    env["AX_PLATFORM"] = "aarch64-qemu-virt"
    env["LIBCLANG_PATH"] = "/usr/lib/aarch64-linux-gnu"
    env["BINDGEN_EXTRA_CLANG_ARGS"] = (
        "-I/usr/lib/gcc/aarch64-linux-gnu/13/include -I/usr/include/aarch64-linux-gnu"
    )
    return env


def _verify_tgoskits() -> tuple[str, str]:
    head = sp.check_output(["git", "-C", str(TGOSKITS), "rev-parse", "HEAD"], text=True).strip()
    require(head == TGOSKITS_COMMIT, f"tgoskits commit mismatch: {head} != {TGOSKITS_COMMIT}")
    status = sp.check_output(
        ["git", "-C", str(TGOSKITS), "status", "--porcelain", "--untracked-files=no"], text=True
    ).strip()
    require(status == "", f"dirty tgoskits checkout:\n{status}")
    diff = sp.check_output(["git", "-C", str(TGOSKITS), "diff"], text=True)
    require(diff == "", "non-empty tgoskits diff")
    return head, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _build_starryos(dest: Path, env: dict[str, str]) -> tuple[Path, Path, str]:
    encoded_rustflags = "\x1f".join([
        "-Crelocation-model=pic",
        "-Clink-args=-pie",
        "-Clink-args=--gc-sections",
        "-Clink-args=-znorelro",
        "-Clink-args=-znostart-stop-gc",
        "-Clink-args=-Tlinker.x",
        "-Clink-args=-u _head",
    ])
    benv = dict(env, CARGO_ENCODED_RUSTFLAGS=encoded_rustflags)
    benv.pop("RUSTFLAGS", None)
    _run(
        [
            "cargo", "build", "--release",
            "--manifest-path", str(TGOSKITS / "Cargo.toml"),
            "-p", "starryos", "--bin", "starryos",
            "--target", STARRY_TARGET,
            "--features", STARRY_FEATURES,
        ],
        dest / "build-starryos.log",
        cwd=TGOSKITS,
        env=benv,
    )
    elf_src = TGOSKITS / "target" / STARRY_TARGET / "release/starryos"
    require(elf_src.is_file(), f"missing built ELF: {elf_src}")
    elf_dst = dest / "starryos.elf"
    bin_dst = dest / "starryos.bin"
    shutil.copyfile(elf_src, elf_dst)

    objcopy = (
        P / "rustup/toolchains"
        / f"{STARRY_NIGHTLY}-aarch64-unknown-linux-gnu/lib/rustlib/aarch64-unknown-linux-gnu/bin/llvm-objcopy"
    )
    require(objcopy.is_file(), f"missing llvm-objcopy: {objcopy}")
    _run(
        [str(objcopy), "--binary-architecture=aarch64", "--strip-all", "-O", "binary",
         str(elf_dst), str(bin_dst)],
        dest / "objcopy.log",
        env=env,
    )
    hdr = bin_dst.read_bytes()[:64]
    require(len(hdr) == 64 and hdr[0x38:0x3C] == b"ARMd", "starryos.bin missing ARM64 Image ARMd magic")
    elf_dst.chmod(0o400)
    bin_dst.chmod(0o400)
    rustc_v = sp.check_output(["rustc", "-vV"], env=env, text=True).strip()
    return elf_dst, bin_dst, rustc_v


def _build_session163(dest: Path) -> Path:
    out = dest / "session163"
    _run(
        ["aarch64-linux-gnu-gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror",
         "-o", str(out), str(plain(HERE / "guest/session163.c"))],
        dest / "build-session163.log",
    )
    out.chmod(0o555)
    return out


def _build_rootfs(dest: Path, session_bin: Path, p162_m: dict) -> tuple[Path, dict[str, str]]:
    require(sha(plain(ALPINE_TAR)) == ALPINE_TAR_SHA, "alpine minirootfs sha256 mismatch")
    sfs_root = P162 / "formal06-kernel/sfs-root"
    require((sfs_root / "nix/store").is_dir() and (sfs_root / "run/os153").is_dir(), "missing frozen P162 sfs-root")

    old_umask = os.umask(0o022)
    try:
        stage = dest / "rootfs-stage"
        stage.mkdir(mode=0o755)
        stage.chmod(0o755)
        _run(["tar", "-xzf", str(ALPINE_TAR), "-C", str(stage)], dest / "untar-alpine.log")

        shutil.copytree(sfs_root / "nix", stage / "nix", symlinks=True)
        (stage / "run").mkdir(mode=0o755, exist_ok=True)
        (stage / "run").chmod(0o755)
        shutil.copytree(sfs_root / "run/os153", stage / "run/os153", symlinks=True)

        # Verify every frozen ARM64 ELF is byte-identical to PLAN-162 / PLAN-160 / PLAN-153
        frozen_digests = {}
        for rel in FROZEN_ELF_RELS:
            p = stage / "run/os153" / rel
            require(p.is_file() and not p.is_symlink(), f"missing frozen ELF {rel}")
            h = sha(p)
            frozen_digests[rel] = h
        require(frozen_digests["bin/hello-ac.elf"] == HELLO_SHA, "hello-ac.elf sha256 mismatch")

        # Cross-check against P162 manifest stage elf digests and frozen Counter release digest
        p162_elfs = p162_m["stage"]["elfs"]
        for key, rel in (
            ("adopt", "bin/adopt"),
            ("auto-ui-tool", "bin/auto-ui-tool"),
            ("ui-desktop", "bin/ui-desktop"),
            ("wfi_probe", "bin/wfi_probe"),
            ("compositor_multi", "bin/compositor_multi"),
            ("notes_pad", "bin/notes_pad"),
        ):
            require(frozen_digests[rel] == p162_elfs[key]["sha256"], f"frozen ELF mismatch vs P162: {key}")
        require(
            frozen_digests["packages/counter/bin/autonix-counter"]
            == "0c54dbdc95d107f94335a96656198980469d19ab9aef2cfbf2a70701ce23c1fb",
            "frozen autonix-counter sha256 mismatch",
        )
        require(
            frozen_digests["packages-bad/counter/bin/autonix-counter"]
            == "740976b1d6c03e602315bfcf950f1160019f79b22915ae635480caf5128617c2",
            "frozen counter-bad sha256 mismatch",
        )

        # Install PLAN-163 unified supervisor
        sess_dst = stage / "run/os153/bin/session163"
        shutil.copyfile(session_bin, sess_dst)
        sess_dst.chmod(0o555)
        frozen_digests["bin/session163"] = sha(sess_dst)

        # Writable /data/session and /tmp; non-root UID 1000 cannot write / or /run/os153
        for d in (stage / "tmp", stage / "data", stage / "data/session"):
            d.mkdir(exist_ok=True)
            d.chmod(0o1777 if d.name == "tmp" else 0o777)

        # Replace Alpine /sbin/init symlink with our minimal StarryOS boot script
        init_p = stage / "sbin/init"
        if init_p.exists() or init_p.is_symlink():
            init_p.unlink()
        init_p.write_text(
            "#!/bin/sh\n"
            "/run/os153/bin/session163\n"
            "RC=$?\n"
            "sync\n"
            "echo \"OS163_INIT_EXIT rc=$RC\"\n"
            "poweroff -f\n",
            encoding="utf-8",
        )
        init_p.chmod(0o755)
    finally:
        os.umask(old_umask)

    img = dest / "rootfs-init.img"
    with img.open("wb") as f:
        f.truncate(512 * 1024 * 1024)
    _run(
        ["/usr/sbin/mke2fs", "-q", "-t", "ext4", "-F", "-L", "starry163", "-d", str(stage), str(img)],
        dest / "mkfs-ext4.log",
    )
    _run(["/usr/sbin/e2fsck", "-fn", str(img)], dest / "e2fsck.log")
    shutil.rmtree(stage)
    img.chmod(0o400)
    return img, frozen_digests


def main():
    ap = argparse.ArgumentParser(description="PLAN-163 explicit StarryOS ARM64 builder")
    ap.add_argument("--out", required=True, help="Fresh directory under P163")
    args = ap.parse_args()

    scope()
    t0 = time.monotonic()
    dest = fresh(Path(args.out))

    # Verify P162 manifest & Aunix root pin
    p162_m_sha = sha(plain(P162_MANIFEST))
    p162_m = p162.load(P162_MANIFEST)
    require(p162_m["aunix"]["sha256"]["root.raw"] == ROOT_SHA, "Aunix root.raw pin mismatch")

    head, diff_sha = _verify_tgoskits()
    env = _starry_env()
    elf_dst, bin_dst, rustc_v = _build_starryos(dest, env)
    sess_bin = _build_session163(dest)
    img_dst, frozen_digests = _build_rootfs(dest, sess_bin, p162_m)

    manifest = dict(
        plan="PLAN-163",
        prep_seconds=round(time.monotonic() - t0, 3),
        source=source(),
        p162_manifest=dict(path=str(P162_MANIFEST), sha256=p162_m_sha, bytes=P162_MANIFEST.stat().st_size),
        aunix=p162_m["aunix"],
        tgoskits=dict(
            commit=head,
            patch_count=0,
            diff_sha256=diff_sha,
            nightly=STARRY_NIGHTLY,
            rustc=rustc_v,
            target=STARRY_TARGET,
            features=STARRY_FEATURES,
        ),
        starryos=dict(
            elf=ref(elf_dst),
            bin=ref(bin_dst),
            alpine=ref(ALPINE_TAR),
            rootfs_init=ref(img_dst),
            session163=ref(sess_bin),
            frozen_elfs=frozen_digests,
        ),
    )
    write(dest / "manifest.json", transform(manifest, True))
    print(f"PLAN-163 prepared in {manifest['prep_seconds']}s -> {dest / 'manifest.json'}")
    print(f"  starryos.bin sha256 = {manifest['starryos']['bin']['sha256']}")
    print(f"  rootfs-init  sha256 = {manifest['starryos']['rootfs_init']['sha256']}")


if __name__ == "__main__":
    main()
