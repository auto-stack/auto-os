#!/usr/bin/env python3
"""Build only in a private, unlinked copy of the pinned K-03A source export."""
from pathlib import Path
import argparse
import hashlib
import os
import subprocess
import time

HERE = Path(__file__).resolve().parent
SOURCES = "cdb74928f0081b6f35fa06fe73afff0c7702575a49fdce6f6c01dfee1845cca0"
SHELL = "1efbf435d7215e0f839d00a322157ab60e8974b1dfcf9d6cdf5260e2db890a99"
BIN = "k03b-desktop"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def generate(work):
    src = work / "src"
    ui = src / "auto-ui"
    output = ui / "crates/shell-pack/src/bin" / (BIN + ".rs")
    if any((p / ".git").exists() for p in (ui, *ui.parents)):
        raise ValueError("expected a private K-03A source export outside any checkout")
    if any(p.is_symlink() for p in (src, work / "cargo-local", work / "target")):
        raise ValueError("private directories must not be links")
    if not (work / "cargo-local/config.toml").is_file():
        raise ValueError("missing private offline Cargo cache")
    if digest((work / "src.sha256").read_bytes()) != SOURCES:
        raise ValueError("wrong K-03A source inventory")
    # Verify the full export, including dependencies and Cargo configuration.
    # The new private bin is the only entry excluded on incremental rebuilds.
    files = []
    for p in src.rglob("*"):
        if p.is_symlink():
            raise ValueError(f"linked input: {p}")
        if p.is_file() and p != output:
            files.append(p)
    mark = hashlib.sha256()
    for p in sorted(files, key=os.fspath):
        mark.update(f"{digest(p.read_bytes())}  ./{p.relative_to(src)}\n".encode())
    if mark.hexdigest() != SOURCES:
        raise ValueError(f"unexpected source tree: {mark.hexdigest()}")
    tool = (ui / "crates/auto-ui-tools/src/run_vm.rs").read_bytes()
    shell = b"".join(tool.splitlines(keepends=True)[53:99])
    if digest(shell) != SHELL:
        raise ValueError("changed internal Shell entry")
    host = (HERE / "desktop.rs").read_bytes().replace(b"\r\n", b"\n")
    tests = (HERE / "desktop_tests.rs").read_bytes().replace(b"\r\n", b"\n")
    code = host + b"\n" + shell + b"\n" + tests
    if not output.exists() or output.read_bytes() != code:
        tmp = output.with_suffix(".tmp")
        with tmp.open("xb") as stream:
            stream.write(code)
        tmp.replace(output)
    print(f"tree={SOURCES} host={digest(host)} shell={SHELL} tests={digest(tests)} "
          f"generated={digest(code)}", flush=True)
    return ui


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--prepare-tests", action="store_true")
    args = parser.parse_args()
    work = args.work.resolve(strict=True)
    start = time.monotonic()
    ui = generate(work)
    env = dict(os.environ, CARGO_HOME=str(work / "cargo-local"),
               CARGO_TARGET_DIR=str(work / "target"), CARGO_INCREMENTAL="1",
               CARGO_PROFILE_DEV_DEBUG="0", CARGO_PROFILE_TEST_DEBUG="0")
    action = ["test", "--no-run"] if args.prepare_tests else ["build"]
    command = ["cargo", "+stable", *action, "--locked", "--offline", "-j", "6",
               "-p", "shell-pack", "--bin", BIN]
    print(f"verified in {time.monotonic() - start:.6f}s; {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=ui, env=env, check=True)
    if not args.prepare_tests:
        exe = work / "target/debug" / BIN
        print(f"{digest(exe.read_bytes())}  {exe}")
    print(f"total {time.monotonic() - start:.6f}s")


if __name__ == "__main__":
    main()
