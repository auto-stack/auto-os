"""Build the host a2c adapter and emit an unmodified fileset outside the checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def version(*args):
    return subprocess.check_output(args, text=True).strip()


def quote(path):
    return json.dumps(path.as_posix(), ensure_ascii=False)


here = Path(__file__).resolve().parent
repo = here.parents[4]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("artifacts", type=Path, help="dedicated external generator directory")
args = parser.parse_args()
out = args.artifacts.resolve()
if "AUTO_LANG_ROOT" in os.environ:
    lang = Path(os.environ["AUTO_LANG_ROOT"]).resolve()
else:
    lang = repo.parent / "auto-lang"
    if not lang.exists():
        lang = Path("D:/autostack/auto-lang")
if not (lang / "crates/a2x-c/Cargo.toml").is_file():
    parser.error("set AUTO_LANG_ROOT to the auto-lang checkout")
if out.is_relative_to(repo) or out.is_relative_to(lang):
    parser.error("build artifacts must be outside both checkouts")

# Only the adapter and its target directory live in scratch. Cargo reads sources
# from the actual checkouts. Seed dependency resolution from the compiler lock
# so unrelated new registry cache entries cannot upgrade this build.
out.mkdir(parents=True, exist_ok=True)
cargo = out / "Cargo.toml"
if any(out.iterdir()) and not (
    cargo.is_file() and 'name = "s3-emit"' in cargo.read_text(encoding="utf-8")
):
    parser.error("expected an empty or s3-emit artifact directory")
manifest = f"""[workspace]
[package]
name = "s3-emit"
version = "0.1.0"
edition = "2021"

[[bin]]
name = "s3-emit"
path = {quote(here / 'emit.rs')}

[dependencies]
"""
for name in ("a2x-c", "a2x-core", "foreign-contract", "source-query"):
    manifest += f"ace-{name} = {{ path = {quote(lang / 'crates' / name)} }}\n"
cargo.write_text(manifest, encoding="utf-8")
compiler_lock = lang / "Cargo.lock"
(out / "Cargo.lock").write_bytes(compiler_lock.read_bytes())
sources = ("choose.at", "../../../core/kernel.at", "emit.rs", "observe.h", "../observe.c", "prepare.py")
receipt = {
    "auto_lang_root": str(lang),
    "auto_lang_lock_sha256": digest(compiler_lock),
    "auto_lang_head": version("git", "-C", lang, "rev-parse", "HEAD"),
    "rustc": version("rustc", "--version"),
    "cargo": version("cargo", "--version"),
    "inputs_sha256": {name: digest(here / name) for name in sources},
}
start = time.perf_counter_ns()
subprocess.run(["cargo", "build", "--offline", "--target-dir", out / "target"], cwd=out, check=True)
built = time.perf_counter_ns()
exe = out / "target/debug" / ("s3-emit.exe" if sys.platform == "win32" else "s3-emit")
subprocess.run([exe, here, out], cwd=out, check=True)
emitted = time.perf_counter_ns()

# Preserve all four original outputs for provenance. The freestanding link
# explicitly compiles generated.c only, never the host foreign_runtime.c.
fileset = json.loads((out / "manifest.json").read_bytes())
expected = {"generated.c", "a2x_c_runtime.h", "foreign_imports.h", "foreign_runtime.c"}
outputs = {name: digest(out / name) for name in expected}
if (fileset["recipe"] != "ac-a2c/hir-foreign-scalar-import-v1"
        or len(fileset["files"]) != len(expected)
        or outputs != {f["path"]: f["sha256"] for f in fileset["files"]}):
    raise SystemExit("unexpected a2c recipe or output bytes")
if receipt["inputs_sha256"] != {name: digest(here / name) for name in sources}:
    raise SystemExit("generator inputs changed during preparation")
receipt.update({
    "combined_sha256": digest(out / "combined.at"),
    "build_ns": built - start,
    "emit_ns": emitted - built,
    "generator_sha256": digest(exe),
    "lock_sha256": digest(out / "Cargo.lock"),
    "manifest_sha256": digest(out / "manifest.json"),
    "outputs_sha256": outputs,
})
(out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
