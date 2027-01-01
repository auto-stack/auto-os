"""Build the host a2c v2 microkernel adapter and emit generated.c outside the checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quote(path: Path) -> str:
    return json.dumps(path.as_posix(), ensure_ascii=False)


here = Path(__file__).resolve().parent
repo = here.parents[4]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("artifacts", type=Path, help="dedicated external generator directory")
args = parser.parse_args()
out = args.artifacts.resolve()
lang = Path(os.environ.get("AUTO_LANG_ROOT", str(repo.parent / "auto-lang"))).resolve()
if not (lang / "crates/a2x-c/Cargo.toml").is_file():
    parser.error("set AUTO_LANG_ROOT to the auto-lang checkout")
if out.is_relative_to(repo) or out.is_relative_to(lang):
    parser.error("build artifacts must be outside both checkouts")

out.mkdir(parents=True, exist_ok=True)
cargo = out / "Cargo.toml"
if any(out.iterdir()) and not (
    cargo.is_file() and 'name = "k2-emit"' in cargo.read_text(encoding="utf-8")
):
    parser.error("expected an empty or k2-emit artifact directory")

manifest = f"""[workspace]
[package]
name = "k2-emit"
version = "0.1.0"
edition = "2021"

[[bin]]
name = "k2-emit"
path = {quote(here / 'emit_v2.rs')}

[dependencies]
"""
for name in ("a2x-c", "a2x-core", "foreign-contract", "source-query"):
    manifest += f"ace-{name} = {{ path = {quote(lang / 'crates' / name)} }}\n"
cargo.write_text(manifest, encoding="utf-8")
compiler_lock = lang / "Cargo.lock"
(out / "Cargo.lock").write_bytes(compiler_lock.read_bytes())

# Reuse existing s3-emit cargo target dir if available to avoid recompiling auto-lang deps!
target_dir = out / "target"
cached_target = Path("/home/zpm/autostack/plan-artifacts/plan-126/out/unified-r01/kernel_gen/target")
if cached_target.is_dir():
    target_dir = cached_target

start = time.perf_counter_ns()
subprocess.run(["cargo", "build", "--offline", "--target-dir", target_dir], cwd=out, check=True)
built = time.perf_counter_ns()
exe = target_dir / "debug" / ("k2-emit.exe" if sys.platform == "win32" else "k2-emit")
subprocess.run([exe, here, out], cwd=out, check=True)
emitted = time.perf_counter_ns()

fileset = json.loads((out / "manifest.json").read_bytes())
expected = {"generated.c", "a2x_c_runtime.h", "foreign_imports.h", "foreign_runtime.c"}
outputs = {name: digest(out / name) for name in expected}
if (fileset["recipe"] != "ac-a2c/hir-foreign-scalar-import-v1"
        or len(fileset["files"]) != len(expected)
        or outputs != {f["path"]: f["sha256"] for f in fileset["files"]}):
    raise SystemExit("unexpected a2c v2 recipe or output bytes")

receipt = {
    "kernel_v2_sha256": digest(here / "../../../core/kernel_v2.at"),
    "build_ns": built - start,
    "emit_ns": emitted - built,
    "outputs_sha256": outputs,
}
(out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
