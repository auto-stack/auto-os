#!/usr/bin/env python3
"""Prepare the real compiled K-03 Shell entry in a private git-archive export."""
import hashlib
from pathlib import Path
import sys

# auto-ui 9263a5d1f, as recorded by D06 r05. Do not pull in the app emitter
# or change frozen manifests. The only added code parses the two host flags.
PINS = {
    "Cargo.lock": "44f468eee5636feba70f16600a9ae017fea36a621260fc3b30026fd816633343",
    "crates/auto-ui-tools/src/run_vm.rs": "c263a48b306381e505e48e60f59acb229e104e1ea0c9285ee5a3973881df1997",
    "crates/shell-pack/src/lib.rs": "bfe0e70e625577dd42daf632209a1b0d2e20884c57f0c111a9892e7d395b5b2b",
}
MAIN = b"""
fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if let [flag, broker] = args.as_slice() {
        if flag == "--internal-desktop-shell" {
            if let Some(pipe) = broker.strip_prefix("--autodesk-broker=").filter(|s| !s.is_empty()) {
                if let Err(err) = run_desktop_shell(pipe) {
                    eprintln!("[desktop-shell] {err}");
                    std::process::exit(1);
                }
                return;
            }
        }
    }
    eprintln!("K-03 supplemental tool only accepts the desktop shell invocation");
    std::process::exit(2);
}
"""


def generate(root):
    root = root.resolve(strict=True)
    if any((parent / ".git").exists() for parent in [root, *root.parents]):
        raise ValueError("use a private git-archive export outside any checkout")
    for name, expected in PINS.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"unexpected source: {name}")
    src = (root / "crates/auto-ui-tools/src/run_vm.rs").read_bytes()
    entry = b"".join(src.splitlines(keepends=True)[53:99])
    if hashlib.sha256(entry).hexdigest() != "1efbf435d7215e0f839d00a322157ab60e8974b1dfcf9d6cdf5260e2db890a99":
        raise ValueError("Shell function changed")
    path = root / "crates/shell-pack/src/bin/k03-shell.rs"
    path.parent.mkdir(exist_ok=True)
    with path.open("xb") as dest:
        dest.write(entry + MAIN)
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
