"""Explicit SFS and zCore ARM64 kernel preparation & build-free verifier for PLAN-160 (K-05 E)."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import time

from profile160 import (
    ABI, ARM, CMDLINE, D_DIFF_24, HERE, P, P156, WIN, ab,
    fresh, plain, read, ref, require, scope, sha, tree,
)
import importlib.util as _ilu
_sk = _ilu.spec_from_file_location("k159", WIN / "kernel.py")
k159 = _ilu.module_from_spec(_sk)
_sk.loader.exec_module(k159)

UP = P / "src/upstream"
WORK = P / "src/adapted"
FIRMWARE = UP / "prebuilt/firmware/aarch64"
RUST = k159.RUST
PACK = k159.PACK
MAKE = k159.MAKE
BOOT = k159.BOOT
PINS = {
    PACK: k159.PINS[k159.PACK],
    UP / "Cargo.lock": "70c7e35dc97a58ef748015cbe9cea3aa357f8146401c21e6cc6cee408f8371d8",
    RUST / "rustc": k159.PINS[RUST / "rustc"],
    RUST / "cargo": k159.PINS[RUST / "cargo"],
    k159.TOOLS / "usr/bin/mtools": k159.PINS[k159.TOOLS / "usr/bin/mtools"],
    k159.TOOLS / "usr/sbin/mkfs.fat": k159.PINS[k159.TOOLS / "usr/sbin/mkfs.fat"],
    FIRMWARE / "QEMU_EFI.fd": "38e32d62f220387a81be8396df0f7af02e44a44fcc76e0b64db4ba2068aa2444",
    FIRMWARE / "aarch64_uefi.efi": "f4e03e0a18cde6a52c93dd2f39fc3d5dd7ea95f45d7cdb2ae8482eb23ee39502",
    FIRMWARE / "Boot.json": "ee1c6598e4a41a1f7e7ceb1ae095e306e674bf69440390f636f21e462e901d3e",
}


def environment():
    e = k159.environment()
    e["TMPDIR"] = str(P / "tmp")
    return e


def run(dest: Path, name: str, *args, cwd: Path = P):
    start = time.monotonic()
    with (dest / (name + ".log")).open("x") as out:
        print(list(map(str, args)), cwd, file=out, flush=True)
        result = sp.run(args, cwd=cwd, env=environment(), stdout=out, stderr=sp.STDOUT)
        print("exit", result.returncode, "seconds", time.monotonic() - start, file=out)
    result.check_returncode()


def git(repo: Path, *args, env=None) -> bytes:
    return sp.check_output(["git", *args], cwd=repo, env=env or environment())


def baseline(repo: Path):
    require(
        repo.resolve(strict=True) == repo
        and git(repo, "rev-parse", "HEAD").decode().strip() == ab.PINS[ab.UP],
        "zCore commit",
    )
    require(sha(plain(repo / "Cargo.lock")) == PINS[UP / "Cargo.lock"], "zCore Cargo.lock")


def inputs():
    scope()
    baseline(UP)
    require(not git(UP, "status", "--porcelain"), "modified upstream")
    for path, digest in PINS.items():
        require(sha(plain(path)) == digest, f"pinned input {path.name}")
    require((k159.TOOLS / "usr/bin/mcopy").resolve(strict=True) == k159.TOOLS / "usr/bin/mtools", "mcopy")


def series(variant: str = "e") -> list[Path]:
    require(variant in ("e", "development"), "kernel variant")
    ab_p = sorted((ARM / "patches").glob("*.patch"))
    c_p = sorted((ABI / "patches").glob("*.patch"))
    d_p = sorted((WIN / "patches").glob("*.patch"))
    e_p = sorted((HERE / "patches").glob("*.patch")) if (HERE / "patches").is_dir() else []
    require(len(ab_p) == 7 and len(c_p) == 7 and len(d_p) == 10, "24-patch A/B/C/D baseline")
    paths = ab_p + c_p + d_p + e_p
    require(len({p.name for p in paths}) == len(paths), "patch name collision")
    return [plain(p) for p in paths]


def indexed(repo: Path, patches: list[Path] | None = None) -> bytes:
    with TemporaryDirectory(dir=P / "tmp") as tmp:
        e = dict(
            environment(),
            GIT_INDEX_FILE=tmp + "/index",
            GIT_OBJECT_DIRECTORY=tmp,
            GIT_ALTERNATE_OBJECT_DIRECTORIES=str(repo / ".git/objects"),
        )
        git(repo, "read-tree", "HEAD", env=e)
        if patches is None:
            git(repo, "add", "--all", env=e)
        else:
            git(repo, "apply", "--cached", "--whitespace=error", *patches, env=e)
        return git(repo, "diff", "--cached", "--binary", "HEAD", env=e)


def replay(paths: list[Path]) -> bytes:
    base24 = indexed(UP, paths[:24])
    require(hashlib.sha256(base24).hexdigest() == D_DIFF_24, "D 24-patch replay")
    return base24 if len(paths) == 24 else indexed(UP, paths)


def prepare_source(dest: Path, variant: str, paths: list[Path]) -> bytes:
    target = replay(paths)
    if not WORK.exists():
        run(dest, "clone", "git", "clone", "--no-hardlinks", UP, WORK)
    baseline(WORK)
    actual = indexed(WORK)
    if not actual:
        run(dest, "apply", "git", "apply", "--index", "--whitespace=error", *paths, cwd=WORK)
        actual = indexed(WORK)
    elif variant == "e" and actual != target:
        for i in range(len(paths) - 1, 23, -1):
            if indexed(UP, paths[:i]) == actual:
                run(dest, "extend", "git", "apply", "--index", "--whitespace=error", *paths[i:], cwd=WORK)
                actual = indexed(WORK)
                break
    require(variant == "development" or actual == target, "private diff differs from patch replay")
    with (dest / "kernel.patch").open("xb") as out:
        out.write(actual)
    return actual


def build(dest: Path, m: dict, variant: str = "e", reuse_sfs: Path | None = None) -> dict:
    inputs()
    require(dest != P and dest.is_relative_to(P) and dest.resolve(strict=True) == dest, "dest")
    paths = series(variant)
    actual = prepare_source(dest, variant, paths)
    root = Path(m["stage"]["root"])
    require(root.is_relative_to(P) and tree(root) == m["stage"]["files"], "payload changed")
    require(all((root / d).is_dir() for d in ("dev", "tmp")), "missing SFS mount points")

    rootfs = dest / "rootfs.sfs"
    if reuse_sfs is not None:
        src_sfs = plain(reuse_sfs)
        require(src_sfs.is_relative_to(P), "reuse_sfs outside private root")
        shutil.copyfile(src_sfs, rootfs)
    else:
        back_sfs = fresh(dest / "rootfs-readback")
        run(dest, "pack-sfs", PACK, root, rootfs, back_sfs)
        require(tree(back_sfs) == m["stage"]["files"], "SFS readback")
        run(dest, "resize-sfs", "qemu-img", "resize", "-f", "raw", rootfs, "+5M")
    rootfs.chmod(0o400)
    rootfs_ref = ref(rootfs)

    stub_dir = fresh(dest / "stub-sfs")
    (stub_dir / "dev").mkdir()
    (stub_dir / "tmp").mkdir()
    stub_img = dest / "stub.img"
    stub_back = fresh(dest / "stub-readback")
    run(dest, "pack-stub", PACK, stub_dir, stub_img, stub_back)
    stub_img.chmod(0o400)

    user_image = WORK / "zCore/aarch64.img"
    require(not user_image.is_symlink(), "linked image")
    if not user_image.exists() or sha(user_image) != sha(stub_img):
        user_image.write_bytes(stub_img.read_bytes())

    run(dest, "make", *MAKE, cwd=WORK)
    baseline(WORK)
    require(indexed(WORK) == actual, "source changed during build")
    disk = WORK / "zCore/disk"
    require(
        tree(disk).keys() == BOOT
        and sha(disk / "os") == sha(plain(WORK / "target/aarch64/debug/zcore")),
        "Make output",
    )
    config = read(FIRMWARE / "Boot.json")
    config["cmdline"] = CMDLINE
    (disk / "EFI/Boot/Boot.json").write_text(json.dumps(config, indent=2) + "\n")
    esp = dest / "esp.img"
    mib = max(64, (disk.joinpath("os").stat().st_size >> 20) + 32)
    run(dest, "fat", "mkfs.fat", "--invariant", "-F", "32", "-C", esp, str(1024 * mib))
    run(dest, "copy", "mcopy", "-i", esp, "-s", disk / "EFI", disk / "os", "::/")
    esp.chmod(0o400)
    back = fresh(dest / "readback")
    run(dest, "back", "mcopy", "-i", esp, "-s", "::/EFI", "::/os", back)
    require(tree(disk) == tree(back), "EFI readback")
    z = dict(
        variant=variant,
        files=m["stage"]["files"],
        boot=tree(back),
        firmware=ref(FIRMWARE / "QEMU_EFI.fd"),
        esp=ref(esp),
        rootfs=rootfs_ref,
        cmdline=CMDLINE,
        boot_menu=ab.BOOT_MENU,
        make=MAKE,
        pack=ref(PACK),
        diff=ref(dest / "kernel.patch"),
        patches={p.name: sha(p) for p in paths},
    )
    verify(z, m["stage"]["files"], development=variant == "development")
    return z


def verify(z: dict, files: dict, development: bool = False):
    inputs()
    variant = z["variant"]
    require(variant != "development" or development, "development kernel forbidden")
    paths = series(variant)
    require(z["patches"] == {p.name: sha(p) for p in paths}, "kernel patch identity")
    esp = Path(z["esp"]["path"])
    dest = esp.parent
    require(
        esp.is_relative_to(P) and esp.name == "esp.img"
        and z["esp"] == ref(esp) and esp.stat().st_mode & 0o777 == 0o400,
        "EFI image",
    )
    patch = dest / "kernel.patch"
    require(z["diff"] == ref(patch), "frozen private diff")
    target = replay(paths)
    require(variant == "development" or patch.read_bytes() == target, "kernel patch replay")
    require(z["make"] == MAKE and z["boot_menu"] == ab.BOOT_MENU and z["cmdline"] == CMDLINE, "cfg")
    back = dest / "readback"
    require(
        z["firmware"] == ref(FIRMWARE / "QEMU_EFI.fd")
        and tree(back) == z["boot"]
        and z["boot"].keys() == BOOT
        and z["boot"]["EFI/Boot/bootaa64.efi"] == PINS[FIRMWARE / "aarch64_uefi.efi"]
        and read(back / "EFI/Boot/Boot.json") == dict(read(FIRMWARE / "Boot.json"), cmdline=CMDLINE),
        "EFI boot files",
    )
    with TemporaryDirectory(dir=P / "tmp") as tmp:
        sp.run(["mcopy", "-i", esp, "-s", "::/EFI", "::/os", tmp], check=True, env=environment())
        require(tree(Path(tmp)) == z["boot"], "EFI disk contents")
    rootfs = dest / "rootfs.sfs"
    require(z["rootfs"] == ref(rootfs) and rootfs.stat().st_mode & 0o777 == 0o400, "SFS image")
    entries, folders = k159.sfs_contents(rootfs.read_bytes())
    require(entries == files and {"dev", "tmp"} <= folders, "rootfs SFS files")
