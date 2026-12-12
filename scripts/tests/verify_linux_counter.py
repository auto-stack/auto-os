"""Check Linux Counter desktop and interaction receipts against a frozen review.

Run on the original Linux host. A reviewer records the displayed count and
SHA-256 of each frame from actual input, in action order. No UI injection,
application startup, or default profile access occurs during replay.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check_mode(root, frames, expected, mode):
    rq = mode == "rq"
    trial = expected[mode]
    desk = root / trial["desktop"]
    receipt = read(desk / "receipt.json")
    package = Path(expected["package"])
    menu = package / "share/applications/autonix-counter.desktop"
    commands = [shlex.split(line[5:]) for line in menu.read_text().splitlines()
                if line.startswith("Exec=")]
    cmd = receipt["command"]
    require(cmd in commands and cmd[1:] == ["--render-mode", mode], "wrong desktop mode")
    require(receipt["package"] == str(package) and
            Path(cmd[0]).samefile(package / "bin/autonix-counter"), "wrong package")
    require(receipt["title"] in ("Counter", "计数器") and receipt["close"] == "cosmic"
            and receipt["exit"] == 0 and receipt["remaining"] == receipt["residual"] == [],
            "desktop lifecycle")
    require(receipt["sha"] == digest(desk / "app.log"), "changed desktop log")
    require(receipt["first_frame"] is rq, "wrong frame producer")
    actual = {}
    for file in receipt["executables"]:
        exe = Path(file)
        with exe.open("rb") as src:
            require(src.read(6) == b"\x7fELF\x02\x01", "not a 64-bit little-endian ELF")
        actual[exe.name] = digest(exe)
    wanted = {".counter-wrapped": expected["counter_sha256"]}
    if rq:
        wanted[".auto-wrapped"] = expected["host_sha256"]
    require(actual == wanted and len(receipt["executables"]) == len(wanted), "wrong ELF")

    seen = set()
    for run in (trial["first"], trial["reopen"]):
        folder = root / run
        start, end = read(folder / "info.json"), read(folder / "exit.json")
        log = (folder / "app.log").read_text()
        require(start["cmd"] == cmd and start["window"] > 0 and
                f"[render] render-mode: {mode} (CLI)" in log, "wrong run mode")
        members = set(start["members"])
        require(start["pid"] in members and len(members) == len(wanted)
                and not seen.intersection(members), "process ownership")
        seen.update(members)
        if rq:
            require(all(token in log for token in ("adopt counter ->", "first frame `counter`",
                                                   "末窗关闭")), "incomplete RQ lifecycle")
        else:
            require("Running with Iced backend" in log and "[rqhost]" not in log, "fallback")
        require(end["exit"] == 0 and end["residual"] == [], "unclean close")

    samples = trial["observations"]
    require([s["value"] for s in samples] == [0, 1, 2, 1, 0, 1, 0], "wrong count")
    require([s["action"] for s in samples] == [
        "open", "increment", "increment", "decrement", "reset",
        trial["resize_action"], "reopen"
    ] and trial["resize_action"] in ("resize+increment", "increment+resize"), "input order")
    require(len({s["frame"] for s in samples}) == len(samples), "reused frame")
    for sample in samples:
        frame = frames / sample["frame"]
        with frame.open("rb") as src:
            require(src.read(8) == b"\x89PNG\r\n\x1a\n", "missing PNG")
        require(digest(frame) == sample["sha256"], "reviewed frame changed")
    return {"mode": mode, "pids": sorted(seen), "values": [s["value"] for s in samples]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("review", type=Path, help="frozen observations and expected hashes")
    args = parser.parse_args()
    try:
        expected = read(args.review)
        results = [check_mode(args.runs, args.review.parent, expected, mode)
                   for mode in ("independent", "rq")]
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        print(f"Counter rejected: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
