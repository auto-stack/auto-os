#!/usr/bin/env python3
"""Capture the QEMU scanout and inject VirtIO input via a local QMP socket."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import tempfile
import time

from PIL import Image


class Monitor:
    def __init__(self, sock):
        self.sock = sock
        self.stream = sock.makefile("rb")
        if "QMP" not in json.loads(self.stream.readline()):
            raise RuntimeError("no QMP greeting")
        self.request("qmp_capabilities")

    def request(self, name, **kwargs):
        cmd = {"execute": name, "arguments": kwargs}
        self.sock.sendall(json.dumps(cmd).encode() + b"\n")
        while True:
            response = json.loads(self.stream.readline())
            if "event" in response:
                continue
            if "return" not in response:
                raise RuntimeError(response)
            return response["return"]

    def capture(self, path):
        self.request("screendump", filename=str(path))
        with Image.open(path) as image:
            return image.convert("RGB")

    def pointer(self, xy, size, click):
        if any(x < 0 or x >= bound for x, bound in zip(xy, size)):
            raise ValueError("coordinates outside scanout")
        self.request("input-send-event", events=[
            {"type": "abs", "data": {"axis": axis, "value": round(32767 * x / (bound - 1))}}
            for axis, x, bound in zip("xy", xy, size)])
        time.sleep(.2)
        if click:
            for down in (True, False):
                self.request("input-send-event", events=[
                    {"type": "btn", "data": {"down": down, "button": "left"}}])
                time.sleep(.12)


def record(target, frame, *, click=None, move=None, close=False):
    with target.open("xb") as out:
        frame.save(out, format="PNG")
    event = dict(time_ns=time.time_ns(), run=target.parent.name, frame=target.name,
                 size=frame.size, click=click, move=move, close=close,
                 sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    with (target.parent / "events.jsonl").open("a", encoding="utf-8") as log:
        print(json.dumps(event), file=log)
    return event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket")
    parser.add_argument("output", type=Path, help="new PNG in run directory")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--click", nargs=2, type=int)
    action.add_argument("--move", nargs=2, type=int)
    action.add_argument("--close", action="store_true", help="send Alt+F4")
    parser.add_argument("--settle", type=float, default=.75)
    args = parser.parse_args()
    target = args.output
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        parser.error("use a new output path")
    with socket.socket(socket.AF_UNIX) as sock, tempfile.TemporaryDirectory() as tmp:
        sock.settimeout(8)
        sock.connect(args.socket)
        monitor = Monitor(sock)
        framebuffer = Path(tmp) / "screen.ppm"
        if args.click or args.move:
            monitor.pointer(args.click or args.move, monitor.capture(framebuffer).size, bool(args.click))
        elif args.close:
            monitor.request("send-key", keys=[{"type": "qcode", "data": k} for k in ("alt", "f4")])
        time.sleep(args.settle)
        frame = monitor.capture(framebuffer)
        print(json.dumps(record(target, frame, click=args.click, move=args.move, close=args.close)))


if __name__ == "__main__":
    main()
