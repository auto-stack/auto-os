"""Explicit SFS and zCore ARM64 preparation for PLAN-159, plus build-free verifier."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess as sp
from tempfile import TemporaryDirectory
import time

from profile159 import (
    ARM, ABI, HERE, P, P156, TOOLS, C_DIFF, CMDLINE, ab,
    fresh, plain, read, ref, require, scope, sha, tree,
)

UP = P / "src/upstream"
WORK = P / "src/adapted"
FIRMWARE = UP / "prebuilt/firmware/aarch64"
RUST = P156 / "rustup/toolchains" / (ab.NIGHTLY + "-aarch64-unknown-linux-gnu") / "bin"
PACK = P156 / "pack"
AB_DIFF = "e307324f08d29726bdd03994f676209a2a501f07ecce6456323df525aa460a56"
MAKE = [
    "make", "-C", "zCore", "kernel", "ARCH=aarch64", "PLATFORM=qemu",
    "LINUX=1", "TEST=1", "SMP=1", "MODE=debug", "LIBOS=",
]
BOOT = {"os", "EFI/Boot/Boot.json", "EFI/Boot/bootaa64.efi"}
PINS = {
    PACK: "86ca846d9eb47b520e04c31c91ca4333e914f856f9c81157ca68411d1a31ceec",
    UP / "Cargo.lock": "70c7e35dc97a58ef748015cbe9cea3aa357f8146401c21e6cc6cee408f8371d8",
    RUST / "rustc": "2ba0acb2e074728e6cc118f351d0ce8d6c5a52d35fb35c63f01d2fc0bdf7a875",
    RUST / "cargo": "0b86a6cb3977741e621b3c9d05e6ae1b4f5d5ff347db3d2177410fce4b2bdbc3",
    TOOLS / "usr/bin/mtools": "06d4c3bcde52ccdc3ac880a52912a1f5d9fb095150e286efdacd78cce7cea562",
    TOOLS / "usr/sbin/mkfs.fat": "a02cdf6eaeec07461b6593cc8ebb573a3d3999360968174a8edda0e179a44541",
    FIRMWARE / "QEMU_EFI.fd": "38e32d62f220387a81be8396df0f7af02e44a44fcc76e0b64db4ba2068aa2444",
    FIRMWARE / "aarch64_uefi.efi": "f4e03e0a18cde6a52c93dd2f39fc3d5dd7ea95f45d7cdb2ae8482eb23ee39502",
    FIRMWARE / "Boot.json": "ee1c6598e4a41a1f7e7ceb1ae095e306e674bf69440390f636f21e462e901d3e",
}


def environment():
    return dict(
        PATH=f"{RUST}:{TOOLS}/usr/bin:{TOOLS}/usr/sbin:/usr/bin:/bin",
        HOME=str(P156 / "home"), TMPDIR=str(P / "tmp"), LC_ALL="C",
        LD_LIBRARY_PATH=str(TOOLS / "usr/lib/aarch64-linux-gnu"),
        GIT_OPTIONAL_LOCKS="0", CARGO_HOME=str(P156 / "cargo"),
        RUSTUP_HOME=str(P156 / "rustup"), RUSTUP_TOOLCHAIN=ab.NIGHTLY,
        CARGO_NET_OFFLINE="true",
    )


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
    require((TOOLS / "usr/bin/mcopy").resolve(strict=True) == TOOLS / "usr/bin/mtools", "mcopy")


def series(variant: str = "d") -> list[Path]:
    require(variant in ("d", "development"), "kernel variant")
    ab_p = sorted((ARM / "patches").glob("*.patch"))
    c_p = sorted((ABI / "patches").glob("*.patch"))
    d_p = sorted((HERE / "patches").glob("*.patch"))
    require(len(ab_p) == 7 and len(c_p) == 7, "14-patch A/B/C baseline")
    require(len(d_p) >= 1, "missing D patches")
    paths = ab_p + c_p + d_p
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
    base7 = indexed(UP, paths[:7])
    require(hashlib.sha256(base7).hexdigest() == AB_DIFF, "A/B patch replay")
    base14 = indexed(UP, paths[:14])
    require(hashlib.sha256(base14).hexdigest() == C_DIFF, "C 14-patch replay")
    return indexed(UP, paths)


def prepare_source(dest: Path, variant: str, paths: list[Path]) -> bytes:
    target = replay(paths)
    if not WORK.exists():
        run(dest, "clone", "git", "clone", "--no-hardlinks", UP, WORK)
    baseline(WORK)
    actual = indexed(WORK)
    if not actual:
        run(dest, "apply", "git", "apply", "--index", "--whitespace=error", *paths, cwd=WORK)
        actual = indexed(WORK)
    elif variant == "d" and actual != target:
        for i in range(len(paths) - 1, 13, -1):
            if indexed(UP, paths[:i]) == actual:
                run(dest, "extend", "git", "apply", "--index", "--whitespace=error", *paths[i:], cwd=WORK)
                actual = indexed(WORK)
                break
    require(variant == "development" or actual == target, "private diff differs from patch replay")
    with (dest / "kernel.patch").open("xb") as out:
        out.write(actual)
    return actual


def sfs_contents(image: bytes) -> tuple[dict[str, str], set[str]]:
    mv = memoryview(image)
    require(len(mv) >= 8192 and struct.unpack_from("<I", mv)[0] == 0x2F8DBE2B, "SFS header")
    seen, contents, directories = set(), {}, set()

    def block(index: int) -> memoryview:
        start = index * 4096
        require(0 < index and start + 4096 <= len(mv) and index not in seen, "SFS block")
        seen.add(index)
        return mv[start:start + 4096]

    def visit(ino: int, path: str):
        inode = block(ino)
        size, kind, links, count = struct.unpack_from("<IHHI", inode)
        require(kind in (1, 2) and links and count == (size + 4095) // 4096, "SFS inode")
        direct = list(struct.unpack_from("<12I", inode, 12))
        indirect, double = struct.unpack_from("<II", inode, 60)
        if count > 12:
            direct.extend(struct.unpack("<1024I", block(indirect)))
        if count > len(direct):
            for idx in struct.unpack("<1024I", block(double)):
                if idx == 0:
                    break
                direct.extend(struct.unpack("<1024I", block(idx)))
                if len(direct) >= count:
                    break
        require(count <= len(direct), "SFS file size")
        if kind == 1:
            h = hashlib.sha256()
            rem = size
            for i in direct[:count]:
                take = 4096 if rem >= 4096 else rem
                h.update(block(i)[:take])
                rem -= take
            contents[path] = h.hexdigest()
            return
        data = b"".join(block(i).tobytes() for i in direct[:count])[:size]
        directories.add(path)
        require(len(data) >= 520 and len(data) % 260 == 0, "SFS directory")
        names = set()
        for i, (target, raw) in enumerate(struct.iter_unpack("<I256s", data)):
            name = raw.split(b"\0", 1)[0].decode("utf-8")
            require(name and name not in names and "/" not in name, "SFS entry")
            names.add(name)
            if i < 2:
                require(name == (".", "..")[i], "SFS parent entries")
            else:
                visit(target, path + "/" + name if path else name)

    visit(1, "")
    return contents, directories


def build(dest: Path, m: dict, variant: str = "d", reuse_sfs: Path | None = None) -> dict:
    inputs()
    require(dest != P and dest.is_relative_to(P) and dest.resolve(strict=True) == dest, "dest")
    paths = series(variant)
    actual = prepare_source(dest, variant, paths)
    root = Path(m["stage"]["root"])
    require(root.is_relative_to(P) and tree(root) == m["stage"]["files"], "payload changed")
    require(all((root / d).is_dir() for d in ("dev", "tmp")), "missing SFS mount points")

    rootfs = dest / "rootfs.sfs"
    if reuse_sfs is not None:
        import shutil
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

    # Keep the linked-in fallback image minimal (~64 KiB) so zCore ELF & UEFI boot stay tiny;
    # zCore mounts the frozen read-only rootfs.sfs over VirtIO-Blk (verified by SFS magic).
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
    data = rootfs.read_bytes()
    entries, folders = sfs_contents(data)
    require(entries == files and {"dev", "tmp"} <= folders, "rootfs SFS files")
