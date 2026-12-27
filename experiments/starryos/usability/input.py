#!/usr/bin/env python3
"""Send QMP input to a running Weston guest and record a new scanout."""
import argparse
from contextlib import closing, contextmanager, nullcontext
import fcntl
import json
import math
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from observe import Monitor, record
from session.input import perform as session_action


DRAGS = ("plain-drag", "drag", "resize")
SUPER = {"key": {"type": "qcode", "data": "meta_l"}}


def type_keys(text):
    """Translate printable US keyboard characters to session keys: chords."""
    names = dict(zip(" -=[]\\;',./`", (
        "spc", "minus", "equal", "bracket_left", "bracket_right", "backslash",
        "semicolon", "apostrophe", "comma", "dot", "slash", "grave_accent")))
    shifted = dict(zip('!@#$%^&*()_+{}|:"<>?~', "1234567890-=[]\\;',./`"))
    result = []
    for c in text:
        if not " " <= c <= "~":
            raise ValueError("type requires printable US keyboard characters")
        base = shifted.get(c, c.lower())
        result.append(("shift-" if base != c else "") + names.get(base, base))
    return "keys:" + ",".join(result)


def parse(action, size):
    kind, _, value = action.partition(":")
    if not value:
        raise ValueError(action)
    if kind in ("click", "move", "double", *DRAGS):
        coords = tuple(map(int, value.split(",")))
        bounds = size * (2 if kind in DRAGS else 1)
        if len(coords) != len(bounds) or any(not 0 <= x < n for x, n in zip(coords, bounds)):
            raise ValueError(f"{action} requires pixel coordinates inside {size}")
        return kind, coords
    if kind == "scroll":
        direction, sep, number = value.partition(",")
        count = int(number) if sep else 1
        if direction in ("up", "down") and count > 0:
            return kind, ("wheel-" + direction, count)
    if kind == "switch" and int(value) > 0:
        return kind, int(value)
    if kind == "type":
        return "keys", type_keys(value)
    if kind == "keys" and all(value.split(",")):
        return kind, action
    raise ValueError(action)


@contextmanager
def held(monitor, **data):
    # Release in reverse order, even if a drag or an inner release fails.
    def send(down):
        event = {"type": "key" if "key" in data else "btn", "data": dict(data, down=down)}
        monitor.request("input-send-event", events=[event])
        time.sleep(.07)

    try:
        send(True)
        yield
    finally:
        send(False)


def perform(monitor, size, kind, value):
    if kind == "keys":
        session_action(monitor, value)
        return
    if kind == "switch":
        with held(monitor, **SUPER):
            for _ in range(value):
                session_action(monitor, "keys:tab")
        time.sleep(.3)
        return
    if kind == "scroll":
        button, count = value
    else:
        monitor.pointer(value[:2], size, False)
        if kind == "move":
            return
        button, count = "left", 2 if kind == "double" else 1
    if kind in DRAGS:
        x, y, u, v = value
        with nullcontext() if kind == "plain-drag" else held(monitor, **SUPER):
            with held(monitor, button="right" if kind == "resize" else "left"):
                # Give clients a separate motion to start a grab before the final position.
                monitor.pointer(((x + u) // 2, (y + v) // 2), size, False)
                monitor.pointer((u, v), size, False)
    else:
        for _ in range(count):
            with held(monitor, button=button):
                pass


@contextmanager
def connect(run):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(3)
        sock.connect(str(run / "qmp"))
        monitor = Monitor(sock)
        with closing(monitor.stream):
            yield monitor


def capture(monitor, ppm, expected):
    frame = monitor.capture(ppm)
    ppm.unlink()
    if min(frame.size) < 2 or (expected and frame.size != expected):
        raise RuntimeError(f"unexpected scanout {frame.size}, expected {expected}")
    return frame


def run(args):
    start = time.monotonic()
    directory = args.run.resolve(strict=True)
    if not args.name or Path(args.name).name != args.name:
        raise ValueError("use a new frame name inside the run directory")
    target = directory / (args.name + ".png")
    if (directory / "events.jsonl").is_symlink():
        raise ValueError("unexpected events.jsonl link")
    event = dict(time_ns=time.time_ns(), frame=target.name, actions=args.actions,
                 settle=args.settle, timings=[])
    # Serialize writers before input as well as saving with record()'s exclusive open.
    with open(directory / "actions.jsonl", "a", encoding="utf8",
              opener=lambda path, flags: os.open(path, flags | os.O_NOFOLLOW)) as log:
        fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(target):
            raise FileExistsError(target)
        try:
            with connect(directory) as monitor, tempfile.TemporaryDirectory() as tmp:
                ppm = Path(tmp) / "screen.ppm"
                size = args.expect
                if args.actions:
                    size = capture(monitor, ppm, size).size
                    event["size"] = size
                    # Reject bad coordinates anywhere in the batch before sending input.
                    commands = [parse(action, size) for action in args.actions]
                    for i, command in enumerate(commands):
                        if i:
                            capture(monitor, ppm, size)
                        began = time.monotonic()
                        try:
                            perform(monitor, size, *command)
                        finally:
                            event["timings"].append(dict(action=args.actions[i],
                                                         elapsed=time.monotonic() - began))
                time.sleep(args.settle)
                frame = capture(monitor, ppm, size)
                event["size"] = frame.size
                record(target, frame)
        except BaseException as exc:
            event["error"] = repr(exc)
            if exc.__context__ is not None:
                # Preserve the original action failure if cleanup also failed.
                event["traceback"] = traceback.format_exc()
            raise
        finally:
            event["elapsed"] = time.monotonic() - start
            print(json.dumps(event), file=log)
    return event


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="directory containing the qmp socket")
    parser.add_argument("name", help="new frame name without .png")
    parser.add_argument("actions", nargs="*", help=(
        "move/click/double:x,y, plain-drag/drag/resize:x,y,u,v (left/Super-left/Super-right), "
        "scroll:down,2 or scroll:up at current position, switch:2, keys:ctrl-a,ret, type:notes. "
        "Omit all actions to capture only."))
    parser.add_argument("--settle", type=float, default=.65)
    parser.add_argument("--expect", metavar="WIDTHxHEIGHT", help="require this scanout before input")
    args = parser.parse_intermixed_args(argv)
    if not math.isfinite(args.settle) or args.settle < 0:
        parser.error("--settle must be finite and nonnegative")
    if args.expect is not None:
        try:
            width, height = map(int, args.expect.split("x"))
        except ValueError:
            parser.error("--expect requires WIDTHxHEIGHT")
        args.expect = (width, height)
    print(json.dumps(run(args)))


if __name__ == "__main__":
    main()
