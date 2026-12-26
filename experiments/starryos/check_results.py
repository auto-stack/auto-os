#!/usr/bin/env python3
"""Check the captured StarryOS evidence. A visual review is still required."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from PIL import Image

NATIVE = "11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8"
COUNTER = "407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f"
OUTPUT = "OS125_NATIVE rc=0 stdout_hex=48656c6c6f2c20776f726c64210a stderr_hex="
# Reviewed RGB title strips from the three visible counts in the first guest.
# The window moves between launches. These are relative to its 480px client area.
COUNTS = (
    "ba045bbbbc2b3a406502ad72463dcb6803ad963df0581bc8d449bde00d50a32e",
    "2192b73560ea1d1f9f30da7ffc3236f6e85d89421ba53e137a54fb8f0d3ee3ec",
    "85cf338b0dd7547f3c9c2078587ad61c0d61ead15425639e158d4c3b0b0f8adb",
)


def counter(frame):
    start = frame.convert("L").tobytes().find(b"\xff" * 480)
    if start == -1:
        return None, None
    y, x = divmod(start, frame.width)
    strip = frame.crop((x + 85, y + 22, x + 185, y + 46)).convert("RGB")
    digest = hashlib.sha256(strip.tobytes()).hexdigest()
    return (x, y), COUNTS.index(digest) if digest in COUNTS else None


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def check_native(log):
    lines = log.splitlines()
    require([s for s in lines if s.startswith("OS125_NATIVE ")] == [OUTPUT], "native result")
    require(lines.count("OS125_NATIVE_PASS") == 1, "native completion")


def check_ipc(log):
    peers = re.findall(r"^OS125_IPC pid=(\d+) uid=(\d+) peer_pid=(\d+) peer_uid=(\d+) expected_pid=(\d+)$",
                       log, re.MULTILINE)
    require(len(peers) == 2, "peer credentials")
    for pid, uid, other, other_uid, expected in peers:
        require(uid == other_uid and int(uid) > 0 and pid != other and other == expected,
                "incorrect peer identity")
    require(peers[0][:2] == peers[1][2:4] and peers[1][:2] == peers[0][2:4], "asymmetric peers")
    for line in ("OS125_IPC flock=contended", "OS125_IPC flock=reacquired",
                 "OS125_IPC uds=bidirectional mmap=shared", "OS125_IPC_PASS",
                 "OS125_VERIFY mode=independent rc=0", "OS125_VERIFY mode=rq rc=0",
                 "OS125_VERIFY bad_digest=rejected rc=1", "OS125_VERIFY_PASS"):
        require(line in log.splitlines(), line)


def check_session(log, run):
    require(re.findall(r"^OS125_BEGIN run=(.+)$", log, re.M) == [run], "run id")
    require("Welcome to Starry OS!" in log and "target = x86_64-unknown-none" in log
            and NATIVE + "  hello-ac.elf" in log, "guest or AC identity")
    require("OS125_GUEST_FAILED" not in log and "ARCEOS_PANIC_EMERGENCY" not in log,
            "guest reported failure")
    guest = log[log.index(f"OS125_BEGIN run={run}"):]
    for name in ("bin/ui-desktop", "hello-ac.elf", "libexec/autoos/tools-checked-av/bin/auto-ui-tool",
                 "share/autoos/packages/counter/bin/autonix-counter",
                 "share/autoos/packages/counter/package-manifest.json",
                 "share/autoos/packages/counter/share/applications/autonix-counter.desktop",
                 "share/autoos/releases/counter.release.json"):
        require(f"{name}: OK" in guest.splitlines(), "missing file verification " + name)
    check_native(log)
    check_ipc(log)
    require("OS125_WESTON pid=" in log and "weston --backend=drm-backend.so --renderer=pixman" in guest,
            "missing compositor")
    pos = log.index("OS125_WESTON pid=")
    seen = set()
    for mode, phase in (("independent", "first"), ("independent", "reopen"),
                        ("rq", "first"), ("rq", "reopen"), ("rq", "interrupt")):
        tag = f"mode={mode} phase={phase}"
        start = log.index(f"OS125_OPEN {tag}\n", pos)
        end = log.index(f"OS125_CLOSED {tag}\n", start)
        section = log[start:end]
        ready = re.search(rf"^OS125_READY {tag} launcher=(\d+) child=(\d+) auto=(\d*)$", section, re.M)
        require(ready, "missing ready record " + tag)
        launcher, child, auto = ready.groups()
        require(child not in seen and child != launcher, "expected a new process")
        seen.add(child)
        require(f"spawned launcher_pid={launcher} child_pid={child} app_id=counter render_mode={mode} "
                in section and f"elf_sha256={COUNTER}" in section, "wrong launch " + tag)
        require(f"[render] render-mode: {mode} (CLI)" in section, "unconfirmed mode " + tag)
        require(f"OS125_EXIT {tag} rc=0\n" in section, "bad exit " + tag)
        require(re.search(rf"^OS125_REAPED pid={child} waits=[0-5]$", section, re.M),
                "unconfirmed child exit " + tag)
        if phase == "interrupt":
            host = re.search(r"^OS125_EXPLICIT pid=(\d+)$", log[pos:start], re.M)
            require(host and not auto and host[1] not in seen, "explicit RQHost")
            marker = f"OS125_SIGTERM pid={host[1]} child={child}\n"
            before, signal, after = section.partition(marker)
            require(signal and "[rqhost] adopt counter" in before
                    and "[rqhost] first frame `counter`" in before
                    and "OS125_HOST_EXIT rc=143" in after and "exit=HostLost" in after,
                    "missing peer loss after SIGTERM")
            require("render-mode: independent" not in section, "unexpected fallback")
            host_pid = host[1]
        elif mode == "rq":
            require(auto and auto not in seen and f"pid={auto} listening after" in section, "auto RQHost")
            for role, pid in (("launcher", launcher), ("adopted", auto)):
                require(f"OS125_WAIT role={role} pid={pid} rc=0" in section.splitlines(),
                        "missing wait status " + role)
            seen.add(auto)
            host_pid = auto
        else:
            require(not auto and "rqhost session host absent" not in section, "unexpected RQHost")
        if mode == "rq":
            require(re.search(rf"^OS125_SOCKET host={host_pid} child={child} path=/root/[^/]+/autoos-rq/autodesk-rqhost\.sock$",
                              section, re.M), "missing RQ socket " + tag)
            require(re.search(rf"^OS125_REAPED pid={host_pid} waits=[0-5]$", section, re.M),
                    "unconfirmed host exit " + tag)
        pos = end
    require(f"OS125_END run={run}\nOS125_GUEST_DONE" in log[pos:], "incomplete guest")


def read_frames(directory, run):
    frames = {}
    for line in (directory / "events.jsonl").read_text().splitlines():
        event = json.loads(line)
        name = event["frame"]
        require(event["run"] == run and Path(name).name == name and name not in frames, "wrong frame")
        data = (directory / name).read_bytes()
        require(data.startswith(b"\x89PNG\r\n\x1a\n") and hashlib.sha256(data).hexdigest() == event["sha256"],
                "frame mismatch " + name)
        frames[name] = dict(event, png=data)
    return frames


def check_frames(frames):
    last = 0
    for mode in ("independent", "rq"):
        steps = [("initial", 0), ("plus1", 1), ("plus2", 2), ("reset", 0),
                 ("closed", None), ("reopen", 0), ("end", None)]
        # The explicit host starts after the automatic host has exited.
        # Only the final visible zero is mandatory. Redraw diagnostics vary.
        if mode == "rq":
            steps.append(("interrupt", 0))
        for step, expected in steps:
            name = f"{mode}-{step}.png"
            require(name in frames, "missing frame " + name)
            frame = frames[name]
            require(frame["time_ns"] > last, "frame order")
            last = frame["time_ns"]
            with Image.open(io.BytesIO(frame["png"])) as screenshot:
                require(screenshot.size == (1024, 768), "wrong scanout " + name)
                origin, number = counter(screenshot)
            if expected is None:
                require(origin is None and (frame.get("click") or frame.get("close")),
                        "window still visible or no close event " + name)
            else:
                require(number == expected, "wrong visible count " + name)
                if step in ("plus1", "plus2", "reset"):
                    click = frame.get("click")
                    dx = 133 if step == "reset" else 177
                    require(click and abs(click[0] - origin[0] - dx) < 9 and
                            abs(click[1] - origin[1] - 72) < 9, "missing input " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--run", required=True)
    parser.add_argument("--negative-controls", action="store_true", help="also mutate this log in memory")
    args = parser.parse_args()
    try:
        log = (args.directory / "serial.log").read_text(encoding="utf-8", errors="replace")
        log = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", log)
        check_session(log, args.run)
        frames = read_frames(args.directory, args.run)
        check_frames(frames)
        if args.negative_controls:
            for name, altered in (
                ("missing RQ", log[:log.index("OS125_OPEN mode=rq")] + log[log.index("OS125_END run="):]),
                ("wrong run", log.replace("OS125_BEGIN run=", "OS125_BEGIN run=other-")),
                ("upstream only", "WAYLAND_TEST_PASSED\n"),
                ("extra byte", log.replace("210a stderr_hex=", "210a00 stderr_hex=")),
                ("nonzero exit", log.replace("OS125_NATIVE rc=0", "OS125_NATIVE rc=1")),
                ("wrong peer", re.sub(r"peer_uid=\d+", "peer_uid=0", log)),
                ("missing socket", log.replace("OS125_SOCKET", "NO_SOCKET")),
                ("missing exit", log.replace("OS125_REAPED", "NO_REAPED")),
                ("missing wait", log.replace("OS125_WAIT role=adopted", "NO_WAIT")),
            ):
                try:
                    check_session(altered, args.run)
                except ValueError:
                    print(f"Rejected {name}")
                else:
                    raise ValueError(f"accepted invalid evidence: {name}")
            key = "rq-interrupt.png"
            other = frames["rq-plus2.png"]
            for name, changed, reason in (
                ("missing interrupt frame", {k: v for k, v in frames.items() if k != key},
                 "missing frame " + key),
                ("early interrupt frame", frames | {key: dict(frames[key], time_ns=0)}, "frame order"),
                ("wrong interrupt count", frames | {
                    key: dict(frames[key], png=other["png"], sha256=other["sha256"])},
                 "wrong visible count " + key),
            ):
                try:
                    check_frames(changed)
                except ValueError as exc:
                    require(str(exc) == reason, f"unexpected rejection of {name}: {exc}")
                    print(f"Rejected {name}")
                else:
                    raise ValueError(f"accepted invalid evidence: {name}")
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f"REJECT: {exc}", file=sys.stderr)
        return 1
    print("Guest records and frame inventory verified. Inspect counts, close and reopen visually.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
