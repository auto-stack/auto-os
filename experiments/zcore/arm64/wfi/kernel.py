"""Explicit zCore ARM64 kernel preparation, disassembly check, and build-free verifier for PLAN-161."""
import hashlib
import importlib.util as _ilu
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import time

from profile161 import (
    ABI, ARM, E_DIFF_28, HERE, P, P160_ROOTFS, P160_ROOTFS_SHA, RQ,
    RQ_CMDLINE, WFI_CMDLINE, WFI_DIFF_30, WIN, ab, fresh, plain, read, ref,
    require, scope, sha, tree,
)

_sk = _ilu.spec_from_file_location("k160", RQ / "kernel.py")
k160 = _ilu.module_from_spec(_sk)
_sk.loader.exec_module(k160)
k159 = k160.k159

UP = P / "src/upstream"
WORK = P / "src/adapted"
FIRMWARE = UP / "prebuilt/firmware/aarch64"
RUST = k160.RUST
PACK = k160.PACK
MAKE = k160.MAKE
BOOT = k160.BOOT

PINS = {
    PACK: k160.PINS[PACK],
    UP / "Cargo.lock": "70c7e35dc97a58ef748015cbe9cea3aa357f8146401c21e6cc6cee408f8371d8",
    RUST / "rustc": k160.PINS[RUST / "rustc"],
    RUST / "cargo": k160.PINS[RUST / "cargo"],
    k159.TOOLS / "usr/bin/mtools": k160.PINS[k159.TOOLS / "usr/bin/mtools"],
    k159.TOOLS / "usr/sbin/mkfs.fat": k160.PINS[k159.TOOLS / "usr/sbin/mkfs.fat"],
    FIRMWARE / "QEMU_EFI.fd": "38e32d62f220387a81be8396df0f7af02e44a44fcc76e0b64db4ba2068aa2444",
    FIRMWARE / "aarch64_uefi.efi": "f4e03e0a18cde6a52c93dd2f39fc3d5dd7ea95f45d7cdb2ae8482eb23ee39502",
    FIRMWARE / "Boot.json": "ee1c6598e4a41a1f7e7ceb1ae095e306e674bf69440390f636f21e462e901d3e",
}

WFI_INSN_RE = re.compile(r"^\s*([0-9a-f]+):\s+d503207f\s+wfi\b")
YIELD_INSN_RE = re.compile(r"^\s*([0-9a-f]+):\s+d503203f\s+yield\b")


def environment():
    e = k160.environment()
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
    w_p = sorted((HERE / "patches").glob("*.patch"))
    require(
        len(ab_p) == 7 and len(c_p) == 7 and len(d_p) == 10 and len(e_p) == 4 and len(w_p) == 2,
        f"30-patch series expected (got {len(ab_p)}+{len(c_p)}+{len(d_p)}+{len(e_p)}+{len(w_p)})",
    )
    paths = ab_p + c_p + d_p + e_p + w_p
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
    require(hashlib.sha256(base28).hexdigest() == E_DIFF_28, "E 28-patch baseline replay")
    full30 = indexed(UP, paths)
    require(hashlib.sha256(full30).hexdigest() == WFI_DIFF_30, "PLAN-161 30-patch replay")
    return full30


def parse_wait_for_interrupt_disasm(disasm_text: str) -> dict:
    """Parse objdump -d --demangle output and verify executor::arch::wait_for_interrupt executes real wfi."""
    sections = {}
    cur = None
    for line in disasm_text.splitlines():
        if line.endswith(">:") and "wait_for_interrupt" in line:
            cur = line.split("<", 1)[1][:-2]
            sections[cur] = [line]
        elif cur is not None:
            if not line.strip():
                cur = None
            else:
                sections[cur].append(line)
    exec_key = "executor::arch::wait_for_interrupt"
    require(exec_key in sections, f"missing {exec_key} in disassembly")
    lines = sections[exec_key]
    wfi_addrs = []
    yield_addrs = []
    for l in lines:
        m = WFI_INSN_RE.match(l)
        if m:
            wfi_addrs.append("0x" + m.group(1))
        ym = YIELD_INSN_RE.match(l)
        if ym:
            yield_addrs.append("0x" + ym.group(1))
    require(len(wfi_addrs) >= 1, f"{exec_key} contains no real wfi (d503207f) instruction")
    require(len(yield_addrs) == 0, f"{exec_key} unexpectedly contains yield/spin_loop: {yield_addrs}")
    joined = "\n".join(lines) + "\n"
    return dict(
        symbol=exec_key,
        wfi_addrs=wfi_addrs,
        yield_addrs=yield_addrs,
        insn_lines=len(lines) - 1,
        sha256=hashlib.sha256(joined.encode()).hexdigest(),
        text=joined,
    )


def disasm_check(elf: Path) -> dict:
    elf = plain(elf)
    out = sp.check_output(
        ["objdump", "-d", "--demangle", "--disassemble=executor::arch::wait_for_interrupt", str(elf)],
        env=environment(),
    ).decode("utf-8", "replace")
    if "wait_for_interrupt" not in out:
        # Fallback to symbol grep if exact demangled filter not supported by binutils version.
        syms = sp.check_output(["nm", "--demangle", str(elf)], env=environment()).decode("utf-8", "replace")
        raw_sym = None
        for line in syms.splitlines():
            parts = line.split(None, 2)
            if len(parts) == 3 and parts[2].strip() == "executor::arch::wait_for_interrupt":
                raw_sym = parts[0]
                break
        require(raw_sym is not None, "cannot locate executor::arch::wait_for_interrupt symbol")
        addr = int(raw_sym, 16)
        out = sp.check_output(
            ["objdump", "-d", "--demangle", f"--start-address={hex(addr)}", f"--stop-address={hex(addr + 0x100)}", str(elf)],
            env=environment(),
        ).decode("utf-8", "replace")
    return parse_wait_for_interrupt_disasm(out)


def prepare_source(dest: Path, paths: list[Path]) -> bytes:
    target = replay(paths)
    if WORK.exists():
        shutil.rmtree(WORK)
    run(dest, "clone", "git", "clone", "--no-hardlinks", UP, WORK)
    baseline(WORK)
    run(dest, "apply", "git", "apply", "--index", "--whitespace=error", *paths, cwd=WORK)
    actual = indexed(WORK)
    require(actual == target, "clean 30-patch replay mismatch")
    with (dest / "kernel.patch").open("xb") as out:
        out.write(actual)
    return actual


def _pack_esp(dest: Path, disk: Path, cmdline: str, name: str, readback_name: str) -> tuple[Path, dict]:
    config = read(FIRMWARE / "Boot.json")
    config["cmdline"] = cmdline
    (disk / "EFI/Boot/Boot.json").write_text(json.dumps(config, indent=2) + "\n")
    esp = dest / name
    mib = max(64, (disk.joinpath("os").stat().st_size >> 20) + 32)
    run(dest, f"fat-{name}", "mkfs.fat", "--invariant", "-F", "32", "-C", esp, str(1024 * mib))
    run(dest, f"copy-{name}", "mcopy", "-i", esp, "-s", disk / "EFI", disk / "os", "::/")
    esp.chmod(0o400)
    back = fresh(dest / readback_name)
    run(dest, f"back-{name}", "mcopy", "-i", esp, "-s", "::/EFI", "::/os", back)
    require(tree(disk) == tree(back), f"EFI readback {name}")
    return esp, tree(back)


def build(dest: Path, wfi_stage: dict) -> dict:
    inputs()
    require(dest != P and dest.is_relative_to(P) and dest.resolve(strict=True) == dest, "dest")
    paths = series()
    actual = prepare_source(dest, paths)

    # Pack minimal WFI probe SFS image
    wfi_root = Path(wfi_stage["root"])
    require(wfi_root.is_relative_to(P) and tree(wfi_root) == wfi_stage["files"], "wfi stage changed")
    wfi_sfs = dest / "wfi-rootfs.sfs"
    wfi_back = fresh(dest / "wfi-rootfs-readback")
    run(dest, "pack-wfi-sfs", PACK, wfi_root, wfi_sfs, wfi_back)
    require(tree(wfi_back) == wfi_stage["files"], "WFI SFS readback")
    run(dest, "resize-wfi-sfs", "qemu-img", "resize", "-f", "raw", wfi_sfs, "+2M")
    wfi_sfs.chmod(0o400)

    # Pack stub image for zCore Makefile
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

    dis = disasm_check(disk / "os")
    (dest / "wait_for_interrupt.disasm").write_text(dis["text"])
    dis_meta = {k: v for k, v in dis.items() if k != "text"}
    dis_meta["file"] = ref(dest / "wait_for_interrupt.disasm")

    esp_wfi, boot_wfi = _pack_esp(dest, disk, WFI_CMDLINE, "esp-wfi.img", "readback-wfi")
    esp_rq, boot_rq = _pack_esp(dest, disk, RQ_CMDLINE, "esp-rq.img", "readback-rq")
    require(boot_wfi["os"] == boot_rq["os"], "both ESPs must carry identical kernel ELF")
    require(sha(plain(P160_ROOTFS)) == P160_ROOTFS_SHA, "frozen PLAN-160 rootfs.sfs")

    z = dict(
        variant="wfi-gicv3",
        wfi_files=wfi_stage["files"],
        boot_wfi=boot_wfi,
        boot_rq=boot_rq,
        os_sha256=boot_wfi["os"],
        disasm=dis_meta,
        firmware=ref(FIRMWARE / "QEMU_EFI.fd"),
        esp_wfi=ref(esp_wfi),
        esp_rq=ref(esp_rq),
        wfi_rootfs=ref(wfi_sfs),
        rq_rootfs=ref(P160_ROOTFS),
        wfi_cmdline=WFI_CMDLINE,
        rq_cmdline=RQ_CMDLINE,
        boot_menu=ab.BOOT_MENU,
        make=MAKE,
        pack=ref(PACK),
        diff=ref(dest / "kernel.patch"),
        patches={p.name: sha(p) for p in paths},
    )
    verify(z)
    return z


def verify(z: dict):
    inputs()
    require(z["variant"] == "wfi-gicv3", "variant")
    paths = series()
    require(z["patches"] == {p.name: sha(p) for p in paths}, "30-patch identity")
    esp_wfi = Path(z["esp_wfi"]["path"])
    esp_rq = Path(z["esp_rq"]["path"])
    dest = esp_wfi.parent
    require(
        esp_wfi.is_relative_to(P) and esp_wfi.name == "esp-wfi.img"
        and z["esp_wfi"] == ref(esp_wfi) and esp_wfi.stat().st_mode & 0o777 == 0o400,
        "esp-wfi.img",
    )
    require(
        esp_rq.is_relative_to(P) and esp_rq.name == "esp-rq.img"
        and esp_rq.parent == dest and z["esp_rq"] == ref(esp_rq)
        and esp_rq.stat().st_mode & 0o777 == 0o400,
        "esp-rq.img",
    )
    patch = dest / "kernel.patch"
    require(z["diff"] == ref(patch), "frozen private diff")
    target = replay(paths)
    require(patch.read_bytes() == target, "30-patch replay mismatch")
    require(
        z["make"] == MAKE and z["boot_menu"] == ab.BOOT_MENU
        and z["wfi_cmdline"] == WFI_CMDLINE and z["rq_cmdline"] == RQ_CMDLINE,
        "cfg",
    )
    require(z["firmware"] == ref(FIRMWARE / "QEMU_EFI.fd"), "firmware")
    for esp, back_name, boot_key, cmdline in (
        (esp_wfi, "readback-wfi", "boot_wfi", WFI_CMDLINE),
        (esp_rq, "readback-rq", "boot_rq", RQ_CMDLINE),
    ):
        back = dest / back_name
        require(
            tree(back) == z[boot_key]
            and z[boot_key].keys() == BOOT
            and z[boot_key]["EFI/Boot/bootaa64.efi"] == PINS[FIRMWARE / "aarch64_uefi.efi"]
            and read(back / "EFI/Boot/Boot.json") == dict(read(FIRMWARE / "Boot.json"), cmdline=cmdline),
            f"EFI boot files {back_name}",
        )
        with TemporaryDirectory(dir=P / "tmp") as tmp:
            sp.run(["mcopy", "-i", esp, "-s", "::/EFI", "::/os", tmp], check=True, env=environment())
            require(tree(Path(tmp)) == z[boot_key], f"EFI disk contents {esp.name}")
    require(z["boot_wfi"]["os"] == z["boot_rq"]["os"] == z["os_sha256"], "identical os ELF")

    # Static WFI disassembly check directly against frozen readback-wfi/os AND recorded disasm
    dis = disasm_check(dest / "readback-wfi/os")
    dis_rec = z["disasm"]
    require(
        dis_rec["symbol"] == dis["symbol"]
        and dis_rec["wfi_addrs"] == dis["wfi_addrs"]
        and len(dis_rec["wfi_addrs"]) >= 1
        and dis_rec["yield_addrs"] == []
        and dis_rec["sha256"] == dis["sha256"]
        and dis_rec["file"] == ref(dest / "wait_for_interrupt.disasm")
        and parse_wait_for_interrupt_disasm((dest / "wait_for_interrupt.disasm").read_text())["sha256"] == dis["sha256"],
        "WFI static disassembly",
    )

    wfi_sfs = dest / "wfi-rootfs.sfs"
    require(z["wfi_rootfs"] == ref(wfi_sfs) and wfi_sfs.stat().st_mode & 0o777 == 0o400, "wfi-rootfs.sfs")
    entries, folders = k159.sfs_contents(wfi_sfs.read_bytes())
    require(entries == z["wfi_files"] and {"dev", "tmp"} <= folders, "wfi-rootfs SFS files")
    require(
        z["rq_rootfs"] == ref(P160_ROOTFS) and z["rq_rootfs"]["sha256"] == P160_ROOTFS_SHA,
        "frozen PLAN-160 rq_rootfs",
    )
