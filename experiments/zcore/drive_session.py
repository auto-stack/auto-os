#!/usr/bin/env python3
"""Drive one boot.sh integration session. No build, machine launch or rendering."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import socket
import sys
import time

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "starryos"))
from check_results import counter


def wait_for(condition, seconds):
    until = time.monotonic() + seconds
    while not condition():
        if (root / "qemu.rc").exists():
            raise RuntimeError("guest stopped")
        if time.monotonic() >= until:
            raise TimeoutError("waiting for " + condition.__name__)
        time.sleep(.012)


def serial():
    path = root / "serial.log"
    return path.read_text(errors="replace") if path.exists() else ""


def record(filename, *data):
    with (root / filename).open("a") as out:
        print(json.dumps([time.time(), *data]), file=out)


def request(name, **args):
    cmd = {"execute": name, "arguments": args}
    connection.sendall(json.dumps(cmd).encode() + b"\n")
    while True:
        response = json.loads(stream.readline())
        if "event" in response:
            continue
        record("qmp.jsonl", cmd, response)
        if "error" in response:
            raise RuntimeError(response)
        return response["return"]


def show(step, expected):
    # Initial Wayland buffers may have been committed before the first draw.
    until = time.monotonic() + 8
    while time.monotonic() < until:
        dump = root / "live.ppm"
        request("screendump", filename=str(dump))
        path = root / (step + ".png")
        with Image.open(dump) as image:
            image.load()
            origin, number = counter(image)
            image.save(path)
        record("captures.jsonl", step, hashlib.sha256(path.read_bytes()).hexdigest())
        if number == expected and (origin is None) == (expected is None):
            print(step, origin, number, flush=True)
            return
        time.sleep(.025)
    raise RuntimeError(f"{step}: unexpected Counter state {origin}, {number}")


def move(x, y):
    # Q35 relative PS/2 mouse, starting at the compositor's screen center.
    global px, py
    while (px, py) != (x, y):
        dx = max(-60, min(60, x - px))
        dy = max(-60, min(60, y - py))
        request("input-send-event", events=[
            {"type": "rel", "data": {"axis": axis, "value": delta}}
            for axis, delta in zip("xy", (dx, dy))])
        px += dx
        py += dy
        time.sleep(.016)


def click(x, y):
    move(x, y)
    # Wait for the guest to receive each edge, then let show() observe
    # rendering. A QMP reply alone only acknowledges input injection.
    for down in (True, False):
        edge = f"OS127_DISPLAY button={int(down)} x={x} y={y}\n"
        before = serial().count(edge)
        request("input-send-event", events=[
            {"type": "btn", "data": {"button": "left", "down": down}}])
        wait_for(lambda: serial().count(edge) > before, 3)


def drive(mode):
    # A serial read can end in the middle of the first frame record.
    def first_frame():
        return re.search(r"OS127_DISPLAY frame=1 pid=\d+ uid=\d+ x=\d+ y=\d+ "
                         r"width=480 height=\d+ close=\d+,\d+\n", serial())
    wait_for(first_frame, 95)
    if f"OS127_SESSION mode={mode} " not in serial():
        raise RuntimeError("wrong guest mode")
    if mode == "explicit":
        show("active", 0)
        # The guest owns and signals the host. It may shut down immediately.
        request("input-send-event", events=[{"type": "key", "data": {
            "key": {"type": "qcode", "data": "f8"}, "down": True}}])
        return
    bounds = re.search(r"frame=1 pid=\d+ uid=\d+ x=(\d+) y=(\d+) width=480 "
                       r"height=\d+ close=(\d+),(\d+)", serial())
    if not bounds:
        raise RuntimeError("unexpected surface bounds")
    x, y, cx, cy = map(int, bounds.groups())
    show("zero", 0)
    for step, dx, number in [("one", 177, 1), ("two", 177, 2), ("reset", 133, 0)]:
        click(x + dx, y + 72)
        show(step, number)
    click(cx, cy)
    move(cx + 64, cy)  # park clear of the next window
    wait_for(lambda: "OS127_DISPLAY unmapped" in serial(), 10)
    show("closed", None)
    wait_for(lambda: len(re.findall(r"frame=1 pid=[^\n]+close=\d+,\d+\n", serial())) >= 2, 95)
    show("reopened", 0)
    click(cx, cy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("mode", choices=["independent", "rq", "explicit"])
    args = parser.parse_args()
    root = args.directory.resolve()
    px, py = 400, 300
    if any((root / f).exists() for f in ("qmp.jsonl", "captures.jsonl")):
        raise FileExistsError("use a fresh boot directory")
    wait_for(lambda: (root / "qmp").is_socket(), 15)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(5)
        connection.connect(str(root / "qmp"))
        with connection.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("missing QMP greeting")
            request("qmp_capabilities")
            drive(args.mode)
