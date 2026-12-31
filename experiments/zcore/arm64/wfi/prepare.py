"""Explicit preparation for PLAN-161: build wfi_probe, stage WFI SFS, clean-replay 30-patch zCore kernel."""
import argparse
import importlib.util as _ilu
import os
from pathlib import Path
import shutil
import subprocess as sp
import time

from profile161 import (
    HERE, P, P160, P160_MANIFEST, P160_MANIFEST_SHA, RQ, STORE, WIN,
    fresh, load, p159, plain, ref, require, scope, sha, source, transform, tree, write,
)
import kernel as k161

_sp = _ilu.spec_from_file_location("prep159", WIN / "prepare.py")
prep159 = _ilu.module_from_spec(_sp)
_sp.loader.exec_module(prep159)


def build_wfi_probe(dest: Path) -> Path:
    out = fresh(dest / "wfi-bin")
    sp.run(
        [
            "bwrap", "--unshare-all", "--die-with-parent",
            "--ro-bind", str(STORE), "/nix/store",
            "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
            "--ro-bind", str(HERE / "guest"), "/src",
            "--bind", str(out), "/out",
            "--clearenv",
            "--setenv", "PATH", prep159.NIX_PATH,
            "--setenv", "LC_ALL", "C",
            "--setenv", "NIX_DONT_SET_RPATH_aarch64_unknown_linux_gnu", "1",
            "--chdir", "/out",
            f"/nix/store/{prep159.CC}/bin/gcc",
            "-std=gnu11", "-g", "-O2", "-march=armv8-a",
            "-Wall", "-Wextra", "-Werror", "-fPIE", "-pie",
            f"-Wl,--as-needed,--enable-new-dtags,-z,now,-rpath,{p159.NIX_GLIBC}",
            "/src/wfi_probe.c", "-o", "/out/wfi_probe",
        ],
        check=True,
    )
    elf = out / "wfi_probe"
    elf.chmod(0o755)
    return elf


def stage_wfi_sfs(dest: Path, probe_elf: Path) -> dict:
    root = fresh(dest / "wfi-sfs-root")
    for sub in ("bin", "dev", "tmp"):
        d = root / sub
        d.mkdir(mode=0o755)
        d.chmod(0o755)
    shutil.copy2(probe_elf, root / "bin/wfi_probe")
    (root / "bin/wfi_probe").chmod(0o755)
    src_sfs = P160 / "payload10/sfs-root"
    nix_glibc_rel = p159.NIX_GLIBC.lstrip("/")
    shutil.copytree(src_sfs / nix_glibc_rel, root / nix_glibc_rel)
    for cur, dirs, _ in os.walk(root):
        Path(cur).chmod(0o755)
        for dn in dirs:
            (Path(cur) / dn).chmod(0o755)
    return dict(root=str(root), probe=ref(probe_elf), files=tree(root))


def main():
    ap = argparse.ArgumentParser(description="Prepare PLAN-161 WFI probe and clean-replay 30-patch zCore kernel")
    ap.add_argument("--dest", required=True, type=Path, help="fresh output directory under P161")
    args = ap.parse_args()

    t0 = time.monotonic()
    scope()
    dest = fresh(args.dest)
    require(sha(plain(P160_MANIFEST)) == P160_MANIFEST_SHA, "frozen PLAN-160 manifest")
    m160 = load(P160_MANIFEST)

    probe_elf = build_wfi_probe(dest)
    wfi_stage = stage_wfi_sfs(dest, probe_elf)
    z = k161.build(dest, wfi_stage)

    manifest = dict(
        plan="PLAN-161",
        source=source(),
        p160_manifest=ref(P160_MANIFEST),
        wfi_stage=wfi_stage,
        aunix=m160["aunix"],
        rq_stage=m160["stage"],
        zcore=z,
        prep_seconds=round(time.monotonic() - t0, 3),
    )
    write(dest / "manifest.json", transform(manifest, True))
    print(f"PLAN-161 prepared at {dest} in {manifest['prep_seconds']:.3f}s os_sha256={z['os_sha256'][:16]}...")


if __name__ == "__main__":
    main()
