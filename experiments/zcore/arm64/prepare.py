"""Explicit, source-bound preparation. No lazy builds in run.py or check.py."""
import argparse
import os
import platform
import shutil
import subprocess as sp
import time
from pathlib import Path

from common import (P, HERE, UP, DISTRO, LANG, PINS, TOOLS, SOURCE, EXAMPLE, QEMU, IMG,
                    LLD, NIGHTLY, QEMU_SHA, IMG_SHA, env, fresh, read, require, scope, sha, write)


def output(*cmd, cwd=P, environment=None):
    return sp.check_output(cmd, cwd=cwd, text=True, env=environment or env()).strip()


def clean(repo):
    require(output("git", "rev-parse", "HEAD", cwd=repo) == PINS[repo] and
            not output("git", "status", "--porcelain", cwd=repo), f"dirty/wrong {repo}")


def zenv():
    return dict(env(), CARGO_HOME=str(P / "cargo"), RUSTUP_HOME=str(P / "rustup"),
                RUSTUP_TOOLCHAIN=NIGHTLY, CARGO_NET_GIT_FETCH_WITH_CLI="true")


def run(cmd, dest, cwd=P, environment=None):
    start = time.monotonic()
    with dest.open("x") as f:
        print(list(map(str, cmd)), cwd, file=f, flush=True)
        ret = sp.run(cmd, cwd=cwd, env=environment or env(), stdout=f, stderr=sp.STDOUT)
        print("exit", ret.returncode, "seconds", time.monotonic()-start, file=f)
    ret.check_returncode()


def tool(path):
    header = output("readelf", "-h", path)
    require("AArch64" in header, f"not a native tool: {path}")
    return dict(path=str(path), sha256=sha(path), file=output("file", "-L", path),
                elf=header, version=output(path, "--version").splitlines()[0])


def inventory(dest):
    for repo in PINS:
        clean(repo)
    for name, blob in [(SOURCE, "a9c3571caa1af8d9918aa815c45a9ed2eb6330ff"),
                       (EXAMPLE, "1f108f7882d5cf979d2352694ad2baa1af414f8b")]:
        require(output("git", "hash-object", name, cwd=LANG) == blob, name)
    require(os.sysconf("SC_PAGE_SIZE") == 4096 and platform.machine() == "aarch64", "Spark host")
    require(sha(QEMU) == QEMU_SHA and sha(IMG) == IMG_SHA, "PLAN-112 QEMU")
    run(["bash", HERE / "tools.sh", "verify"], dest / "packages.log")
    accels = output(QEMU, "-accel", "help").split()
    require({"kvm", "tcg"} <= set(accels) and "virt" in output(QEMU, "-machine", "help").split(),
            "virt accelerators")
    native = [QEMU, IMG, LLD, TOOLS / "usr/bin/nix", Path(shutil.which("gcc")),
              Path(shutil.which("strip")), Path(shutil.which("ld"))]
    for e in (env(), zenv()):
        for name in ("rustc", "cargo"):
            native.append(Path(output("rustup", "which", name, environment=e)))
    require("1.100.1" in output("rustc", "-V") and
            "0dfb098f3" in output("rustc", "-V", environment=zenv()), "rust versions")
    modules = sorted((TOOLS / "usr/lib/aarch64-linux-gnu/qemu").glob("*.so"))
    require(modules, "QEMU modules")
    gcc = TOOLS / "usr/bin/musl-gcc"
    sample = dest / "musl.elf"
    (dest / "sample.c").write_text("int main(void) { return 0; }\n")
    run([gcc, "-static", dest / "sample.c", "-o", sample], dest / "musl.log")
    elf = output("readelf", "-hld", sample)
    require("AArch64" in elf and "INTERP" not in elf and "NEEDED" not in elf, "musl sample")
    files = [LANG / f for f in (SOURCE, EXAMPLE, "Cargo.lock")]
    files += [UP / "Cargo.lock", UP / "rust-toolchain.toml", DISTRO / "flake.lock",
              DISTRO / "modules/desktop-cosmic.nix", HERE / "tools.sha512", gcc,
              TOOLS / "usr/lib/aarch64-linux-musl/musl-gcc.specs", *modules]
    files += sorted((UP / "prebuilt/firmware/aarch64").iterdir())
    return dict(host=platform.uname()._asdict(), pages=4096, accelerators=accels,
                kvm_access=os.access("/dev/kvm", os.R_OK | os.W_OK),
                commits={str(k): v for k, v in PINS.items()}, tools=[tool(p) for p in native],
                inputs={str(p): sha(p) for p in files}, musl_target=output(gcc, "-dumpmachine"),
                sample=elf, sample_sha=sha(sample), rust=output("rustc", "-vV"),
                nightly=output("rustc", "-vV", environment=zenv()),
                components=output("rustup", "component", "list", "--installed", environment=zenv()))


def verify_tools(manifest):
    data = read(manifest)
    for path, digest in data["inputs"].items():
        require(sha(path) == digest, f"changed {path}")
    for item in data["tools"]:
        require(sha(item["path"]) == item["sha256"], item["path"])


def hello(dest):
    from check import check_elf
    clean(LANG)
    verify_tools(P / "inventory/manifest.json")
    native = fresh(dest / "native")
    e = dict(env(), CARGO_TARGET_DIR=str(dest / "cargo-target"), ACE_LINUX_ELF_LINKER=str(LLD))
    run(["cargo", "run", "--locked", "-p", "ace-native", "--example", "ace-linux-hello",
         "--", SOURCE, native, "--aarch64"], dest / "cargo.log", LANG, e)
    clean(LANG)
    path = native / "hello-ac.elf"
    path.chmod(0o555)
    check_elf(path.read_bytes(), sha(path))
    return dict(sha256=sha(path), path=str(path), source=sha(LANG / SOURCE),
                linker=sha(LLD), lock=sha(LANG / "Cargo.lock"),
                readelf=output("readelf", "-hld", path), inventory=sha(P / "inventory/manifest.json"))



def ref(path):
    return dict(path=str(path), sha256=sha(path))


def files(root):
    return {str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()}


def payload(dest):
    from common import EMBEDDED
    import sys
    h = read(P / "hello/manifest.json")
    require(sha(h["path"]) == h["sha256"], "changed Auto ELF")
    stage = dest / "payload"
    run(["bash", HERE / "native/build.sh", h["path"], stage], dest / "supervisor.log")
    (stage / "marker").write_text(EMBEDDED + "\n")
    (stage / "marker").chmod(0o444)
    image = P / f"{dest.name}-payload.ext4"
    run([sys.executable, "-B", HERE / "aunix/payload.py", "--source", stage, "--out", image],
        dest / "payload.log", environment=dict(env(), ARM64_GUEST_SCOPE=str(P)))
    return dict(files=files(stage), root=str(stage), native=files(HERE / "native"), payload=ref(image))


def sfs(dest, stage):
    from common import EXTERNAL, SWAPPED, EMBEDDED
    clean(UP)
    run(["cargo", "build", "--locked", "-p", "xtask", "--message-format=json"],
        dest / "xtask.log", UP, zenv())
    import json
    libs = {}
    for line in (dest / "xtask.log").read_text().splitlines():
        if line.startswith('{"reason":"compiler-artifact"'):
            item = json.loads(line)
            for path in item["filenames"]:
                if path.endswith(".rlib"):
                    libs[item["target"]["name"]] = path
    args = []
    for dep in ("rcore_fs", "rcore_fs_sfs", "rcore_fs_fuse"):
        args += ["-L", f"crate={Path(libs[dep]).parent}", "--extern", dep]
    for parent in sorted((UP / "target/debug/build").glob("*/*/out")):
        args += ["-L", f"dependency={parent}"]
    run(["rustc", "--edition=2021", *args, HERE / "sfs.rs", "-o", dest / "pack"],
        dest / "pack.log", UP, zenv())
    root = Path(stage["root"])
    require(files(root) == stage["files"], "changed stage")
    images = {}
    for name, marker in (("embedded", EMBEDDED), ("external", EXTERNAL), ("swapped", SWAPPED)):
        tree = dest / name
        if name == "embedded":
            tree = root
        else:
            fresh(tree)
            (tree / "marker").write_text(marker + "\n")
        image = dest / (name + ".img")
        back = fresh(dest / (name + "-readback"))
        run([dest / "pack", tree, image, back], dest / (name + ".log"))
        require(files(tree) == files(back) and (back / "marker").read_text().strip() == marker,
                "SFS readback")
        run([IMG, "resize", "-f", "raw", image, "+5M"], dest / (name + "-size.log"))
        image.chmod(0o400)
        images[name] = ref(image)
    clean(UP)
    return dict(**images, files=stage["files"], pack=ref(dest / "pack"))


def kernel(dest, images, variant):
    from common import CMDLINE
    clean(UP)
    work = P / "src" / variant
    if not work.exists():
        run(["git", "clone", "--no-hardlinks", str(UP), str(work)], dest / "clone.log")
    require(output("git", "rev-parse", "HEAD", cwd=work) == PINS[UP], "zCore baseline")
    patches = sorted((HERE / "patches").glob("*.patch")) if variant == "adapted" else []
    if not output("git", "status", "--porcelain", cwd=work) and patches:
        run(["git", "apply", "--index", "--whitespace=error", *patches], dest / "apply.log", work)
    diff = sp.check_output(["git", "diff", "--binary", "HEAD"], cwd=work)
    (dest / "kernel.patch").write_bytes(diff)
    require(bool(diff) == (variant == "adapted"), "wrong variant")
    if patches:
        # Verify the entire private diff against a replay on the pinned tree.
        e = dict(env(), GIT_INDEX_FILE=str(dest / "index"))
        run(["git", "read-tree", "HEAD"], dest / "index.log", UP, e)
        run(["git", "apply", "--cached", "--whitespace=error", *patches], dest / "replay.log", UP, e)
        require(sp.check_output(["git", "diff", "--cached", "--binary", "HEAD"], cwd=UP, env=e)
                == diff, "patch series differs from private source")
    src = Path(images["embedded"]["path"])
    require(sha(src) == images["embedded"]["sha256"], "embedded SFS")
    shutil.copyfile(src, work / "zCore/aarch64.img")
    make = ["make", "-C", "zCore", "kernel", "ARCH=aarch64", "PLATFORM=qemu",
            "LINUX=1", "TEST=1", "SMP=1", "MODE=debug", "LIBOS="]
    run(make, dest / "make.log", work, zenv())
    require(sha(work / "Cargo.lock") == sha(UP / "Cargo.lock"), "zCore lock")
    disk = work / "zCore/disk"
    upstream = UP / "prebuilt/firmware/aarch64"
    require(sha(disk / "os") == sha(work / "target/aarch64/debug/zcore")
            and sha(disk / "EFI/Boot/bootaa64.efi") == sha(upstream / "aarch64_uefi.efi"),
            "Make output")
    import json
    config = read(disk / "EFI/Boot/Boot.json")
    config["cmdline"] = CMDLINE
    (disk / "EFI/Boot/Boot.json").write_text(json.dumps(config, indent=2) + "\n")
    esp = dest / "esp.img"
    size_mib = max(64, (disk.joinpath("os").stat().st_size >> 20) + 16)
    run(["mkfs.fat", "--invariant", "-F", "32", "-C", esp, str(1024 * size_mib)], dest / "fat.log")
    run(["mcopy", "-i", esp, "-s", disk / "EFI", disk / "os", "::/"], dest / "copy.log")
    copy = fresh(dest / "readback")
    run(["mcopy", "-i", esp, "-s", "::/EFI", "::/os", copy], dest / "back.log")
    require(files(disk) == files(copy), "ESP readback")
    kernel = (copy / "os").read_bytes()
    image = src.read_bytes()
    offset = kernel.find(image)
    require(offset >= 0 and offset % 4096 == 0, "embedded image absent/misaligned")
    esp.chmod(0o400)
    return dict(variant=variant, boot=files(copy), firmware=ref(upstream / "QEMU_EFI.fd"),
                esp=ref(esp), cmdline=CMDLINE, offset=offset, diff=ref(dest / "kernel.patch"),
                patches={p.name: sha(p) for p in patches}, make=make, **images)


def freeze(stage, z, linux):
    from common import BOOT_MENU, LIMITS
    data = dict(inventory=ref(P / "inventory/manifest.json"), hello=read(P / "hello/manifest.json"),
                stage=stage, limits=LIMITS)
    if linux:
        data["aunix"] = dict(read(P / "aunix-base.json"), payload=stage["payload"])
    if z:
        require(z["files"] == stage["files"], "mixed payload")
        data["zcore"] = dict(z, boot_menu=BOOT_MENU)
    return data


def main():
    scope()
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["inventory", "hello", "payload", "sfs", "vanilla",
                                           "adapted", "freeze"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--payload", type=Path)
    parser.add_argument("--images", type=Path)
    parser.add_argument("--zcore", type=Path)
    parser.add_argument("--aunix", action="store_true")
    args = parser.parse_args()
    start = time.monotonic()
    stage = {"inventory": inventory, "hello": hello, "payload": payload}
    dest = fresh(args.out)
    if args.stage in stage:
        result = stage[args.stage](dest)
    elif args.stage in ("vanilla", "adapted"):
        result = kernel(dest, read(args.images), args.stage)
    elif args.stage == "sfs":
        result = sfs(dest, read(args.payload))
    else:
        result = freeze(read(args.payload), read(args.zcore) if args.zcore else None, args.aunix)
    result["seconds"] = time.monotonic() - start
    write(dest / "manifest.json", result)
    print(args.stage, sha(dest / "manifest.json"), result["seconds"])


if __name__ == "__main__":
    main()
