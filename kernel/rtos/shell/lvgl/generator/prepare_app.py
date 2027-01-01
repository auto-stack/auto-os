"""Build a2c (app_shell.at) and a2lvgl (tab5_ui.at) emitters and emit unmodified C outside the checkout."""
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
if not (lang / "crates/a2x-c/Cargo.toml").is_file():
    parser.error("set AUTO_LANG_ROOT to the auto-lang checkout")

if "AUTO_UI_ROOT" in os.environ:
    ui_repo = Path(os.environ["AUTO_UI_ROOT"]).resolve()
else:
    ui_repo = repo.parent / "auto-ui"
if not (ui_repo / "crates/auto-ui-compiler/src/bin/a2lvgl.rs").is_file():
    parser.error("set AUTO_UI_ROOT to the auto-ui checkout containing a2lvgl")

if out.is_relative_to(repo) or out.is_relative_to(lang) or out.is_relative_to(ui_repo):
    parser.error("build artifacts must be outside all checkouts")

out.mkdir(parents=True, exist_ok=True)
cargo = out / "Cargo.toml"
if any(out.iterdir()) and not (
    cargo.is_file() and 'name = "tab5-app-emit"' in cargo.read_text(encoding="utf-8")
):
    parser.error("expected an empty or tab5-app-emit artifact directory")
manifest = f"""[workspace]
[package]
name = "tab5-app-emit"
version = "0.1.0"
edition = "2021"

[[bin]]
name = "tab5-app-emit"
path = {quote(here / 'emit_app.rs')}

[dependencies]
"""
for name in ("a2x-c", "a2x-core", "foreign-contract", "source-query"):
    manifest += f"ace-{name} = {{ path = {quote(lang / 'crates' / name)} }}\n"
cargo.write_text(manifest, encoding="utf-8")
compiler_lock = lang / "Cargo.lock"
(out / "Cargo.lock").write_bytes(compiler_lock.read_bytes())

tab5_ui_at = (here / "../../../core/tab5_ui.at").resolve()
sources = (
    "../../../core/app_shell.at",
    "../../../core/tab5_ui.at",
    "emit_app.rs",
    "../../port/generator/observe.h",
    "../app_port.c",
    "prepare_app.py",
)
receipt = {
    "auto_lang_root": str(lang),
    "auto_lang_lock_sha256": digest(compiler_lock),
    "auto_lang_head": version("git", "-C", lang, "rev-parse", "HEAD"),
    "auto_ui_root": str(ui_repo),
    "auto_ui_head": version("git", "-C", ui_repo, "rev-parse", "HEAD"),
    "rustc": version("rustc", "--version"),
    "cargo": version("cargo", "--version"),
    "inputs_sha256": {name: digest(here / name) for name in sources},
}

# 1. Emit app_shell.at via a2c.
start = time.perf_counter_ns()
subprocess.run(["cargo", "build", "--offline", "--target-dir", out / "target"], cwd=out, check=True)
built = time.perf_counter_ns()
exe = out / "target/debug" / ("tab5-app-emit.exe" if sys.platform == "win32" else "tab5-app-emit")
subprocess.run([exe, here, out], cwd=out, check=True)
emitted = time.perf_counter_ns()

fileset = json.loads((out / "manifest.json").read_bytes())
expected = {"generated.c", "a2x_c_runtime.h", "foreign_imports.h", "foreign_runtime.c"}
outputs = {name: digest(out / name) for name in expected}
if (fileset["recipe"] != "ac-a2c/hir-foreign-scalar-import-v1"
        or len(fileset["files"]) != len(expected)
        or outputs != {f["path"]: f["sha256"] for f in fileset["files"]}):
    raise SystemExit("unexpected a2c recipe or output bytes")

# 2. Emit tab5_ui.at via a2lvgl (M-05 compiler backend in auto-ui-compiler).
lvgl_start = time.perf_counter_ns()
subprocess.run(
    [
        "cargo", "run", "--offline",
        "--manifest-path", str(ui_repo / "Cargo.toml"),
        "-p", "auto-ui-compiler", "--bin", "a2lvgl", "--",
        str(tab5_ui_at), str(out),
        "--header", "tab5_ui_gen.h",
        "--source", "tab5_ui_gen.c",
    ],
    check=True,
)
lvgl_end = time.perf_counter_ns()

outputs["tab5_ui_gen.h"] = digest(out / "tab5_ui_gen.h")
outputs["tab5_ui_gen.c"] = digest(out / "tab5_ui_gen.c")

receipt.update({
    "app_at_sha256": digest(out / "app_shell.at"),
    "tab5_ui_at_sha256": digest(tab5_ui_at),
    "build_ns": built - start,
    "emit_ns": emitted - built,
    "a2lvgl_ns": lvgl_end - lvgl_start,
    "generator_sha256": digest(exe),
    "lock_sha256": digest(out / "Cargo.lock"),
    "manifest_sha256": digest(out / "manifest.json"),
    "outputs_sha256": outputs,
})
(out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
