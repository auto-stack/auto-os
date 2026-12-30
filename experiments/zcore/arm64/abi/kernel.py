"""Explicit SFS and zCore preparation, plus a build-free verifier.

Only build() writes the private incremental source tree. All archived checks
use the frozen boot files and a separate index on the pinned upstream tree.
"""
import hashlib
import json
from pathlib import Path
import struct
import subprocess as sp
from tempfile import TemporaryDirectory
import time

from profile156 import ARM, HERE, P, TOOLS, ab, fresh, plain, read, ref, require, scope, sha, tree

UP = P / "src/upstream"
WORK = P / "src/adapted"
FIRMWARE = UP / "prebuilt/firmware/aarch64"
RUST = P / "rustup/toolchains" / (ab.NIGHTLY + "-aarch64-unknown-linux-gnu") / "bin"
PACK = P / "pack"
AB_DIFF = "e307324f08d29726bdd03994f676209a2a501f07ecce6456323df525aa460a56"
MAKE = ["make", "-C", "zCore", "kernel", "ARCH=aarch64", "PLATFORM=qemu",
        "LINUX=1", "TEST=1", "SMP=1", "MODE=debug", "LIBOS="]
BOOT = {"os", "EFI/Boot/Boot.json", "EFI/Boot/bootaa64.efi"}
MARKERS = {"embedded": ab.EMBEDDED, "external": ab.EXTERNAL, "swapped": ab.SWAPPED}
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
    return dict(PATH=f"{RUST}:{TOOLS}/usr/bin:{TOOLS}/usr/sbin:/usr/bin:/bin",
                HOME=str(P / "home"), TMPDIR=str(P / "tmp"), LC_ALL="C",
                LD_LIBRARY_PATH=str(TOOLS / "usr/lib/aarch64-linux-gnu"),
                GIT_OPTIONAL_LOCKS="0", CARGO_HOME=str(P / "cargo"),
                RUSTUP_HOME=str(P / "rustup"), RUSTUP_TOOLCHAIN=ab.NIGHTLY,
                CARGO_NET_OFFLINE="true")


def run(dest, name, *args, cwd=P):
    start = time.monotonic()
    with (dest / (name + ".log")).open("x") as out:
        print(list(map(str, args)), cwd, file=out, flush=True)
        result = sp.run(args, cwd=cwd, env=environment(), stdout=out, stderr=sp.STDOUT)
        print("exit", result.returncode, "seconds", time.monotonic() - start, file=out)
    result.check_returncode()


def git(repo, *args, env=None):
    return sp.check_output(["git", *args], cwd=repo, env=env or environment())


def baseline(repo):
    require(repo.resolve(strict=True) == repo and git(repo, "rev-parse", "HEAD").decode().strip()
            == ab.PINS[ab.UP], "zCore commit")
    require(sha(plain(repo / "Cargo.lock")) == PINS[UP / "Cargo.lock"], "zCore Cargo.lock")


def inputs():
    scope()
    baseline(UP)
    require(not git(UP, "status", "--porcelain"), "modified upstream")
    for path, digest in PINS.items():
        require(sha(plain(path)) == digest, f"pinned input {path.name}")
    require((TOOLS / "usr/bin/mcopy").resolve(strict=True) == TOOLS / "usr/bin/mtools",
            "mcopy target")


def series(variant):
    require(variant in ("ab", "c", "development"), "kernel variant")
    paths = sorted((ARM / "patches").glob("*.patch"))
    require(len(paths) == 7 and [p.name[:4] for p in paths] ==
            [f"{i:04d}" for i in range(1, 8)], "A/B patch list")
    if variant != "ab":
        paths.extend(sorted((HERE / "patches").glob("*.patch")))
    require(variant != "c" or len(paths) > 7, "missing C patches")
    require(len(set(p.name for p in paths)) == len(paths), "patch name collision")
    return [plain(p) for p in paths]


def indexed(repo, patches=None):
    # A temporary object database also keeps repeated offline checks from
    # adding blobs to the clean reference clone. Capture new source files,
    # even when the developer hasn't staged them into their normal index.
    with TemporaryDirectory(dir=P / "tmp") as tmp:
        e = dict(environment(), GIT_INDEX_FILE=tmp + "/index", GIT_OBJECT_DIRECTORY=tmp,
                 GIT_ALTERNATE_OBJECT_DIRECTORIES=str(repo / ".git/objects"))
        git(repo, "read-tree", "HEAD", env=e)
        if patches is None:
            git(repo, "add", "--all", env=e)
        else:
            git(repo, "apply", "--cached", "--whitespace=error", *patches, env=e)
        return git(repo, "diff", "--cached", "--binary", "HEAD", env=e)


def replay(paths):
    base = indexed(UP, paths[:7])
    require(hashlib.sha256(base).hexdigest() == AB_DIFF, "A/B patch replay")
    return base if len(paths) == 7 else indexed(UP, paths)


def prepare_source(dest, variant, paths):
    target = replay(paths)
    if not WORK.exists():
        run(dest, "clone", "git", "clone", "--no-hardlinks", UP, WORK)
    baseline(WORK)
    actual = indexed(WORK)
    if not actual:
        run(dest, "apply", "git", "apply", "--index", "--whitespace=error", *paths, cwd=WORK)
        actual = indexed(WORK)
    elif variant == "c" and actual != target:
        # Advance only an exact prefix. Never reset or overwrite caller edits.
        for i in range(len(paths) - 1, 6, -1):
            if indexed(UP, paths[:i]) == actual:
                run(dest, "extend", "git", "apply", "--whitespace=error", *paths[i:], cwd=WORK)
                actual = indexed(WORK)
                break
    require(variant == "development" or actual == target, "private diff differs from patch replay")
    with (dest / "kernel.patch").open("xb") as out:
        out.write(actual)
    return actual


def images(dest, stage):
    root = Path(stage["root"])
    require(root.is_relative_to(P) and tree(root) == stage["files"], "payload changed")
    require(all((root / d).is_dir() for d in ("dev", "tmp")), "missing SFS mount points")
    refs = {}
    for name, marker in MARKERS.items():
        source = root
        if name != "embedded":
            source = fresh(dest / name)
            (source / "marker").write_text(marker + "\n")
        image = dest / (name + ".img")
        back = fresh(dest / (name + "-readback"))
        run(dest, name, PACK, source, image, back)
        require(tree(back) == tree(source) and (back / "marker").read_bytes() ==
                (marker + "\n").encode(), "SFS readback")
        run(dest, name + "-size", "qemu-img", "resize", "-f", "raw", image, "+5M")
        image.chmod(0o400)
        refs[name] = ref(image)
    return refs


def build(dest: Path, m: dict, variant: str) -> dict:
    inputs()
    require(dest != P and dest.is_relative_to(P) and dest.resolve(strict=True) == dest,
            "kernel destination")
    paths = series(variant)
    actual = prepare_source(dest, variant, paths)
    refs = images(dest, m["stage"])
    embedded = Path(refs["embedded"]["path"])
    user_image = WORK / "zCore/aarch64.img"
    require(not user_image.is_symlink(), "linked image")
    # Leave the mtime unchanged for identical input. Cargo tracks include_bytes!.
    if not user_image.exists() or sha(user_image) != refs["embedded"]["sha256"]:
        user_image.write_bytes(embedded.read_bytes())
    run(dest, "make", *MAKE, cwd=WORK)
    baseline(WORK)
    require(indexed(WORK) == actual, "source changed during build")
    disk = WORK / "zCore/disk"
    require(tree(disk).keys() == BOOT and sha(disk / "os") ==
            sha(plain(WORK / "target/aarch64/debug/zcore")), "Make output")
    config = read(FIRMWARE / "Boot.json")
    config["cmdline"] = ab.CMDLINE
    (disk / "EFI/Boot/Boot.json").write_text(json.dumps(config, indent=2) + "\n")
    esp = dest / "esp.img"
    mib = max(64, (disk.joinpath("os").stat().st_size >> 20) + 16)
    run(dest, "fat", "mkfs.fat", "--invariant", "-F", "32", "-C", esp, str(1024 * mib))
    run(dest, "copy", "mcopy", "-i", esp, "-s", disk / "EFI", disk / "os", "::/")
    esp.chmod(0o400)
    back = fresh(dest / "readback")
    run(dest, "back", "mcopy", "-i", esp, "-s", "::/EFI", "::/os", back)
    require(tree(disk) == tree(back), "EFI readback")
    offset = (back / "os").read_bytes().find(embedded.read_bytes())
    z = dict(variant=variant, files=m["stage"]["files"], boot=tree(back),
             firmware=ref(FIRMWARE / "QEMU_EFI.fd"), esp=ref(esp), offset=offset,
             cmdline=ab.CMDLINE, boot_menu=ab.BOOT_MENU, make=MAKE, pack=ref(PACK),
             diff=ref(dest / "kernel.patch"), patches={p.name: sha(p) for p in paths}, **refs)
    verify(z, m["stage"]["files"], development=variant == "development")
    return z


def sfs_contents(image):
    """Read regular files back from the actual SFS bytes, including indirect pages.

    Layout is fixed by the pinned rcore-fs-sfs/src/structs.rs. SFS metadata
    reports 0777 regardless of host mode. Immutability is enforced by the
    embedded block device, not by permissions of the extracted host copy.
    """
    require(len(image) >= 8192 and struct.unpack_from("<I", image)[0] == 0x2f8dbe2b,
            "SFS header")
    seen, contents, directories = set(), {}, set()

    def block(index):
        start = index * 4096
        require(0 < index and start + 4096 <= len(image) and index not in seen, "SFS block")
        seen.add(index)
        return image[start:start + 4096]

    def visit(ino, path):
        inode = block(ino)
        size, kind, links, count = struct.unpack_from("<IHHI", inode)
        require(kind in (1, 2) and links and count == (size + 4095) // 4096, "SFS inode")
        direct = list(struct.unpack_from("<12I", inode, 12))
        indirect, double = struct.unpack_from("<II", inode, 60)
        if count > 12:
            direct.extend(struct.unpack("<1024I", block(indirect)))
        if count > len(direct):
            for idx in struct.unpack("<1024I", block(double)):
                direct.extend(struct.unpack("<1024I", block(idx)))
                if len(direct) >= count:
                    break
        require(count <= len(direct), "SFS file size")
        data = b"".join(block(i) for i in direct[:count])[:size]
        if kind == 1:
            contents[path] = hashlib.sha256(data).hexdigest()
            return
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


def check_images(z, dest, files):
    require(z["files"] == files and z["pack"] == ref(PACK), "SFS payload identity")
    for name, marker in MARKERS.items():
        path = dest / (name + ".img")
        require(z[name] == ref(path) and path.stat().st_mode & 0o777 == 0o400, "SFS image")
        data = path.read_bytes()
        entries, folders = sfs_contents(data)
        want = {"marker": hashlib.sha256((marker + "\n").encode()).hexdigest()}
        if name == "embedded":
            require(entries == files and {"dev", "tmp"} <= folders, "embedded SFS files")
            offset = z["offset"]
            require(type(offset) is int and offset >= 0 and offset % 4096 == 0, "SFS offset")
            with (dest / "readback/os").open("rb") as kernel:
                kernel.seek(offset)
                require(kernel.read(len(data)) == data, "SFS embedded bytes")
        else:
            require(entries == want and folders == {""}, "external SFS contents")
        require(entries.get("marker") == want["marker"] and
                tree(dest / (name + "-readback")) == entries, "SFS readback or marker")


def verify(z: dict, files: dict, development=False):
    """Check the immutable package, never a newer incremental build."""
    inputs()
    variant = z["variant"]
    require(variant != "development" or development, "development kernel forbidden")
    paths = series(variant)
    if development:
        # An earlier diagnostic may predate later C patches. Even here it
        # must be a contiguous prefix containing the seven A/B patches.
        count = len(z["patches"])
        require(7 <= count <= len(paths) and (variant != "c" or count > 7), "bad patch prefix")
        paths = paths[:count]
    require(z["patches"] == {p.name: sha(p) for p in paths}, "kernel patch identity")
    esp = Path(z["esp"]["path"])
    dest = esp.parent
    require(esp.is_relative_to(P) and esp.name == "esp.img" and z["esp"] == ref(esp)
            and esp.stat().st_mode & 0o777 == 0o400, "EFI image")
    patch = dest / "kernel.patch"
    require(z["diff"] == ref(patch), "frozen private diff")
    target = replay(paths)
    require(variant == "development" or patch.read_bytes() == target, "kernel patch replay")
    require(z["make"] == MAKE and z["boot_menu"] == ab.BOOT_MENU and z["cmdline"] == ab.CMDLINE,
            "bare-metal configuration")
    back = dest / "readback"
    require(z["firmware"] == ref(FIRMWARE / "QEMU_EFI.fd") and
            tree(back) == z["boot"] and z["boot"].keys() == BOOT and
            z["boot"]["EFI/Boot/bootaa64.efi"] == PINS[FIRMWARE / "aarch64_uefi.efi"] and
            read(back / "EFI/Boot/Boot.json") == dict(read(FIRMWARE / "Boot.json"), cmdline=ab.CMDLINE),
            "EFI boot files")
    with TemporaryDirectory(dir=P / "tmp") as tmp:
        sp.run(["mcopy", "-i", esp, "-s", "::/EFI", "::/os", tmp], check=True, env=environment())
        require(tree(Path(tmp)) == z["boot"], "EFI disk contents")
    check_images(z, dest, files)
