#!/usr/bin/env python3
"""Record keyboard/pointer actions and the real scanout of an open K-03 guest."""
import argparse
import json
from pathlib import Path
import socket
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from observe import Monitor, record


def perform(monitor, action):
    kind, _, value = action.partition(":")
    if kind in ("click", "move"):
        x, y = map(int, value.split(","))
        monitor.pointer((x, y), (1024, 768), kind == "click")
    elif kind == "drag":
        x, y, u, v = map(int, value.split(","))
        monitor.pointer((x, y), (1024, 768), False)
        def hold(down):
            key = {"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": "meta_l"}}}
            btn = {"type": "btn", "data": {"down": down, "button": "left"}}
            for event in ([key, btn] if down else [btn, key]):
                monitor.request("input-send-event", events=[event])
                time.sleep(.15)
        hold(True)
        try:
            time.sleep(.12)
            monitor.pointer((u, v), (1024, 768), False)
        finally:
            hold(False)
    elif kind == "switch":
        def meta(down):
            monitor.request("input-send-event", events=[{"type": "key", "data": {
                "down": down, "key": {"type": "qcode", "data": "meta_l"}}}])
        meta(True)
        try:
            for _ in range(int(value)):
                perform(monitor, "keys:tab")
        finally:
            meta(False)
        time.sleep(.3)
    elif kind in ("keys", "type"):
        groups = value.split(",") if kind == "keys" else list(value)
        names = {" ": "spc", "-": "minus", "/": "slash", ".": "dot", ">": "shift-dot"}
        for group in groups:
            keys = names.get(group, group).split("-")
            monitor.request("send-key", keys=[{"type": "qcode", "data": k} for k in keys],
                            **{"hold-time": 55})
            time.sleep(.125)
    else:
        raise ValueError(action)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("name")
    parser.add_argument("actions", nargs="*")
    parser.add_argument("--settle", type=float, default=.65)
    args = parser.parse_args()
    run = args.run.resolve()
    path = run / (args.name + ".png")
    if path.exists() or path.parent != run:
        parser.error("use a new frame name")
    start = time.monotonic()
    with socket.socket(socket.AF_UNIX) as sock, tempfile.TemporaryDirectory() as tmp:
        sock.settimeout(3)
        sock.connect(str(run / "qmp"))
        monitor = Monitor(sock)
        for action in args.actions:
            perform(monitor, action)
        time.sleep(args.settle)
        frame = monitor.capture(Path(tmp) / "screen.ppm")
        if frame.size != (1024, 768):
            raise RuntimeError("unexpected scanout")
        record(path, frame)
    with (run / "actions.jsonl").open("a", encoding="utf8") as log:
        event = {"frame": path.name, "actions": args.actions, "settle": args.settle,
                 "elapsed": time.monotonic() - start}
        print(json.dumps(event), file=log)
        print(event)


if __name__ == "__main__":
    main()
