#!/usr/bin/env python3
"""Stage a prebuilt Windows Notes development service or a single-book Reader grant.

Both commands require a new private directory. Neither builds dependencies, starts
a Notes process nor changes the installed daemon or the user's default policy.
"""
import argparse
import hashlib
import json
import re
import secrets
import subprocess
import tempfile
import uuid
from pathlib import Path

OPERATIONS = ["capture", "read", "list_by_book", "update", "receipt", "import", "delete"]
ROUTES = {"capture", "get", "list", "update", "receipt", "import", "delete"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_hash(data):
    # AutoWeb's assembly manifest uses FNV-1a for source identity.
    h = 0xcbf29ce484222325
    for byte in data:
        h = ((h ^ byte) * 0x100000001b3) & 0xffffffffffffffff
    return h


def check_sources(args, assembly):
    require(re.fullmatch("[0-9a-f]{40}", args.commit), "supply the complete Notes commit")
    listing = subprocess.check_output([
        "git", "-C", str(args.notes_root), "ls-tree", "-r", args.commit,
        "--", "pac.at", "src/back"
    ], text=True)
    expected = {}
    for line in listing.splitlines():
        meta, name = line.split("\t", 1)
        if name == "pac.at" or name.endswith(".at"):
            expected[name] = meta.split()[-1]
    actual = {f.relative_to(args.generated).as_posix(): f.read_bytes()
              for f in (args.generated / "src/back").rglob("*.at")}
    actual["pac.at"] = (args.generated / "pac.at").read_bytes()
    require(actual.keys() == expected.keys() and "src/back/fp_ext.at" in actual,
            "wrong Notes input set")
    for name, data in actual.items():
        blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        require(blob == expected[name], "stale source " + name)
    bound = {s["source_id"][8:]: s["content_hash"] for s in assembly["sources"]
             if s["source_id"].startswith("project/src/back/")}
    require(bound == {k: source_hash(v) for k, v in actual.items() if k != "pac.at"},
            "generated assembly differs from Notes sources")
    return {k: digest(v) for k, v in actual.items()}


def stage(args, folder):
    exe = args.service.read_bytes()
    require(digest(exe) == args.sha256.lower(), "service digest mismatch")
    require(digest(args.generator.read_bytes()) == args.generator_sha256.lower(),
            "generator digest mismatch")
    member = args.service.stem
    require(re.fullmatch(r"auto-notes-[a-f0-9]{8}-back", member), "wrong service member")
    workspace = args.generated / "rust-workspace"
    crate = workspace / member
    manifest = (crate / "generation.json").read_bytes()
    assembly = json.loads(manifest)["assembly"]
    sources = check_sources(args, assembly)
    main = (crate / "src/main.rs").read_text(encoding="utf-8")
    fp = assembly["consumer_fingerprint"]
    require(re.fullmatch("[a-f0-9]{16}", fp) and f'Some("{fp}")' in main and fp.encode() in exe,
            "service does not match generated assembly")
    for route in sorted(ROUTES):
        path = "/api/fp/v1/" + route
        require(f'"{path}"' in main and path.encode() in exe, "missing route " + path)
    receipt = dict(profile="dev", interface="notes.fpack/1", commit=args.commit,
                   member=member, sha256=digest(exe), generator_sha256=args.generator_sha256.lower(),
                   generation_sha256=digest(manifest), consumer_fingerprint=fp,
                   lock_sha256=digest((workspace / "Cargo.lock").read_bytes()),
                   sources=sources, routes=sorted(ROUTES))
    service = folder / "notes-service.exe"
    service.write_bytes(exe)
    require(digest(service.read_bytes()) == receipt["sha256"], "staged service read-back failed")
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def grant(args, folder):
    require(re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", args.book_id)
            and uuid.UUID(args.book_id).int != 0,
            "expected a single lowercase Reader book UUID without the book: prefix")
    entry = dict(principal="fp-reader", cred=secrets.token_hex(32), operations=OPERATIONS,
                 book_scopes=["book:" + args.book_id])
    (folder / "fp-policy.json").write_text(json.dumps({"entries": [entry]}) + "\n", encoding="utf-8")
    (folder / "data").mkdir(mode=0o700)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("stage")
    for key in ("notes-root", "generated", "generator", "service"):
        pack.add_argument("--" + key, type=Path, required=True)
    for key in ("commit", "generator-sha256", "sha256"):
        pack.add_argument("--" + key, required=True)
    commands.add_parser("grant").add_argument("--book-id", required=True)
    args = parser.parse_args()
    try:
        require(not args.out.exists() and not args.out.is_symlink(), "output already exists")
        with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
            folder = Path(tmp) / "ready"
            folder.mkdir(mode=0o700)
            (stage if args.command == "stage" else grant)(args, folder)
            folder.rename(args.out)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(args.command, args.out)


if __name__ == "__main__":
    main()
