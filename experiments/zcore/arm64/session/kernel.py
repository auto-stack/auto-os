"""Explicit zCore ARM64 31-patch kernel & SFS builder and build-free verifier for PLAN-162."""
import hashlib
import importlib.util as _ilu
import json
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import time

from profile162 import (
    ABI, ARM, CMDLINE, E_DIFF_28, HERE, P, RQ, SESSION_DIFF_31, WFI,
    WFI_DIFF_30, WIN, ab, fresh, plain, read, ref, require, scope, sha, tree,
)

_sk = _ilu.spec_from_file_location("k161", WFI / "kernel.py")
k161 = _ilu.module_from_spec(_sk)
_sk.loader.exec_module(k161)
k159 = k161.k159

UP = P / "src/upstream"
WORK = P / "src/adapted"
FIRMWARE = UP / "prebuilt/firmware/aarch64"
RUST = k161.RUST
PACK = k161.PACK
MAKE = k161.MAKE
BOOT = k161.BOOT

PINS = {
    PACK: k161.PINS[PACK],
    UP / "Cargo.lock": "70c7e35dc97a58ef748015cbe9cea3aa357f8146401c21e6cc6cee408f8371d8",
    RUST / "rustc": k161.PINS[RUST / "rustc"],
    RUST / "cargo": k161.PINS[RUST / "cargo"],
    k159.TOOLS / "usr/bin/mtools": k161.PINS[k159.TOOLS / "usr/bin/mtools"],
    k159.TOOLS / "usr/sbin/mkfs.fat": k161.PINS[k159.TOOLS / "usr/sbin/mkfs.fat"],
    FIRMWARE / "QEMU_EFI.fd": "38e32d62f220387a81be8396df0f7af02e44a44fcc76e0b64db4ba2068aa2444",
    FIRMWARE / "aarch64_uefi.efi": "f4e03e0a18cde6a52c93dd2f39fc3d5dd7ea95f45d7cdb2ae8482eb23ee39502",
    FIRMWARE / "Boot.json": "ee1c6598e4a41a1f7e7ceb1ae095e306e674bf69440390f636f21e462e901d3e",
}


def environment():
    e = k161.environment()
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


def series() -> list[Path]:
    ab_p = sorted((ARM / "patches").glob("*.patch"))
    c_p = sorted((ABI / "patches").glob("*.patch"))
    d_p = sorted((WIN / "patches").glob("*.patch"))
    e_p = sorted((RQ / "patches").glob("*.patch"))
    w_p = sorted((WFI / "patches").glob("*.patch"))
    s_p = sorted((HERE / "patches").glob("*.patch"))
    require(
        len(ab_p) == 7 and len(c_p) == 7 and len(d_p) == 10
        and len(e_p) == 4 and len(w_p) == 2 and len(s_p) == 1,
        f"31-patch series expected (got {len(ab_p)}+{len(c_p)}+{len(d_p)}+{len(e_p)}+{len(w_p)}+{len(s_p)})",
    )
    paths = ab_p + c_p + d_p + e_p + w_p + s_p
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
    base28 = indexed(UP, paths[:28])
    require(hashlib.sha256(base28).hexdigest() == E_DIFF_28, "E 28-patch baseline")
    base30 = indexed(UP, paths[:30])
    require(hashlib.sha256(base30).hexdigest() == WFI_DIFF_30, "PLAN-161 30-patch baseline")
    full31 = indexed(UP, paths)
    require(hashlib.sha256(full31).hexdigest() == SESSION_DIFF_31, "PLAN-162 31-patch replay")
    return full31


def prepare_source(dest: Path, paths: list[Path]) -> bytes:
    target = replay(paths)
    if WORK.exists():
        shutil.rmtree(WORK)
    run(dest, "clone", "git", "clone", "--no-hardlinks", UP, WORK)
    baseline(WORK)
    run(dest, "apply", "git", "apply", "--index", "--whitespace=error", *paths, cwd=WORK)
    actual = indexed(WORK)
    require(actual == target, "clean 31-patch replay mismatch")
    with (dest / "kernel.patch").open("xb") as out:
        out.write(actual)
    return actual


def build(dest: Path, stage: dict) -> dict:
    inputs()
    require(dest != P and dest.is_relative_to(P) and dest.resolve(strict=True) == dest, "dest")
    paths = series()
    actual = prepare_source(dest, paths)

    # 1. Pack read-only rootfs.sfs (with /data mountpoint!)
    root = Path(stage["root"])
    require(root.is_relative_to(P) and tree(root) == stage["files"], "stage changed")
    require(all((root / d).is_dir() for d in ("dev", "tmp", "data")), "missing /dev,/tmp,/data mount points")
    rootfs = dest / "rootfs.sfs"
    back_sfs = fresh(dest / "rootfs-readback")
    run(dest, "pack-sfs", PACK, root, rootfs, back_sfs)
    require(tree(back_sfs) == stage["files"], "rootfs SFS readback")
    run(dest, "resize-sfs", "qemu-img", "resize", "-f", "raw", rootfs, "+5M")
    rootfs.chmod(0o400)

    # 2. Pack writable data-init.sfs template (8 MiB raw SFS image)
    data_stage = fresh(dest / "data-init-stage")
    (data_stage / ".init").write_text("plan162-data-sfs\n")
    data_init = dest / "data-init.sfs"
    data_back = fresh(dest / "data-init-readback")
    run(dest, "pack-data-sfs", PACK, data_stage, data_init, data_back)
    require(tree(data_back) == tree(data_stage), "data-init SFS readback")
    run(dest, "resize-data-sfs", "qemu-img", "resize", "-f", "raw", data_init, "8M")
    data_init.chmod(0o400)

    # 3. Pack stub image & compile 31-patch zCore kernel
    stub_dir = fresh(dest / "stub-sfs")
    (stub_dir / "dev").mkdir()
    (stub_dir / "tmp").mkdir()
    stub_img = dest / "stub.img"
    stub_back = fresh(dest / "stub-readback")
    run(dest, "pack-stub", PACK, stub_dir, stub_img, stub_back)
    stub_img.chmod(0o400)

    user_image = WORK / "zCore/aarch64.img"
    require(not user_image.is_symlink(), "linked image")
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

    # Static WFI disassembly check
    dis = k161.disasm_check(disk / "os")
    (dest / "wait_for_interrupt.disasm").write_text(dis["text"])
    dis_meta = {k: v for k, v in dis.items() if k != "text"}
    dis_meta["file"] = ref(dest / "wait_for_interrupt.disasm")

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
        variant="session-rw-gicv3-wfi",
        files=stage["files"],
        data_init_files=tree(data_stage),
        boot=tree(back),
        os_sha256=tree(back)["os"],
        disasm=dis_meta,
        firmware=ref(FIRMWARE / "QEMU_EFI.fd"),
        esp=ref(esp),
        rootfs=ref(rootfs),
        data_init=ref(data_init),
        cmdline=CMDLINE,
        boot_menu=ab.BOOT_MENU,
        make=MAKE,
        pack=ref(PACK),
        diff=ref(dest / "kernel.patch"),
        patches={p.name: sha(p) for p in paths},
    )
    verify(z, stage["files"])
    return z


def verify(z: dict, files: dict):
    inputs()
    require(z["variant"] == "session-rw-gicv3-wfi", "variant")
    paths = series()
    require(z["patches"] == {p.name: sha(p) for p in paths}, "31-patch identity")
    esp = Path(z["esp"]["path"])
    dest = esp.parent
    require(
        esp.is_relative_to(P) and esp.name == "esp.img"
        and z["esp"] == ref(esp) and esp.stat().st_mode & 0o777 == 0o400,
        "esp.img",
    )
    patch = dest / "kernel.patch"
    require(z["diff"] == ref(patch), "frozen private diff")
    target = replay(paths)
    require(patch.read_bytes() == target, "31-patch replay mismatch")
    require(z["make"] == MAKE and z["boot_menu"] == ab.BOOT_MENU and z["cmdline"] == CMDLINE, "cfg")
    require(z["firmware"] == ref(FIRMWARE / "QEMU_EFI.fd"), "firmware")

    back = dest / "readback"
    require(
        tree(back) == z["boot"]
        and z["boot"].keys() == BOOT
        and z["boot"]["os"] == z["os_sha256"]
        and z["boot"]["EFI/Boot/bootaa64.efi"] == PINS[FIRMWARE / "aarch64_uefi.efi"]
        and read(back / "EFI/Boot/Boot.json") == dict(read(FIRMWARE / "Boot.json"), cmdline=CMDLINE),
        "EFI boot files",
    )
    with TemporaryDirectory(dir=P / "tmp") as tmp:
        sp.run(["mcopy", "-i", esp, "-s", "::/EFI", "::/os", tmp], check=True, env=environment())
        require(tree(Path(tmp)) == z["boot"], "EFI disk contents")

    dis = k161.disasm_check(back / "os")
    dis_rec = z["disasm"]
    require(
        dis_rec["symbol"] == dis["symbol"]
        and dis_rec["wfi_addrs"] == dis["wfi_addrs"]
        and len(dis_rec["wfi_addrs"]) >= 1
        and dis_rec["yield_addrs"] == []
        and dis_rec["sha256"] == dis["sha256"]
        and dis_rec["file"] == ref(dest / "wait_for_interrupt.disasm")
        and k161.parse_wait_for_interrupt_disasm((dest / "wait_for_interrupt.disasm").read_text())["sha256"] == dis["sha256"],
        "WFI static disassembly",
    )

    rootfs = dest / "rootfs.sfs"
    require(z["rootfs"] == ref(rootfs) and rootfs.stat().st_mode & 0o777 == 0o400, "rootfs.sfs")
    entries, folders = k159.sfs_contents(rootfs.read_bytes())
    require(entries == files and {"dev", "tmp", "data"} <= folders, "rootfs SFS files/mountpoints")

    data_init = dest / "data-init.sfs"
    require(z["data_init"] == ref(data_init) and data_init.stat().st_mode & 0o777 == 0o400, "data-init.sfs")
    require(data_init.stat().st_size == 8 * 1024 * 1024, "data-init.sfs size 8 MiB")
    d_entries, _ = k159.sfs_contents(data_init.read_bytes())
    require(d_entries == z["data_init_files"], "data-init SFS contents")
