#!/usr/bin/env python3
"""Operate a single already-open Counter window, using only guest pixels and QMP."""
import argparse
from pathlib import Path
import socket
import tempfile
import time

from check_results import counter
from observe import Monitor, record


def interact(monitor, ppm, directory, mode, phase):
    def save(step, image, **action):
        record(directory / f"{mode}-{step}.png", image, **action)

    def read():
        frame = monitor.capture(ppm)
        if frame.size != (1024, 768):
            raise RuntimeError("unexpected VirtIO scanout")
        location, count = counter(frame)
        return frame, location, count

    # A spawned process may not yet have presented anything. Do not send
    # input to the desktop while waiting for its first client surface.
    started = time.monotonic()
    while True:
        frame, origin, count = read()
        if count is not None or time.monotonic() - started >= 2:
            break
        time.sleep(.15)
    if count is None and origin:
        # Weston may initially have a pending redraw. Log it before entering
        # the window. Never click a control until its initial count is visible.
        save(phase + "-pending", frame)
        move = (origin[0] + 202, origin[1] + 80)
        monitor.pointer(move, frame.size, False)
        while time.monotonic() - started < 4:
            time.sleep(.15)
            frame, origin, count = read()
            if count is not None:
                break
        save(phase + "-hover", frame, move=move)
    if count != 0:
        raise RuntimeError("expected a visible initial zero")
    x, y = origin
    save("initial" if phase == "first" else phase, frame)
    if phase == "interrupt":
        return
    if phase == "first":
        for step, dx, expected in (("plus1", 177, 1), ("plus2", 177, 2), ("reset", 133, 0)):
            click = (x + dx, y + 72)
            monitor.pointer(click, frame.size, True)
            for _ in range(5):
                time.sleep(.15)
                frame, current, count = read()
                if current == origin and count == expected:
                    break
            save(step, frame, click=click)
            if current != origin or count != expected:
                raise RuntimeError(f"visible count mismatch at {step}")
    close = (x + 462, y - 17)
    monitor.pointer(close, frame.size, True)
    for _ in range(6):
        time.sleep(.12)
        frame, current, _ = read()
        if current is None:
            break
    save("closed" if phase == "first" else "end", frame, click=close)
    if current is not None:
        raise RuntimeError("window did not close")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket")
    parser.add_argument("directory", type=Path)
    parser.add_argument("mode", choices=["independent", "rq"])
    parser.add_argument("phase", choices=["first", "reopen", "interrupt"])
    args = parser.parse_args()
    started = time.monotonic()
    args.directory.mkdir(parents=True, exist_ok=True)
    with socket.socket(socket.AF_UNIX) as sock, tempfile.TemporaryDirectory() as tmp:
        sock.settimeout(3)
        sock.connect(args.socket)
        interact(Monitor(sock), Path(tmp) / "screen.ppm", args.directory, args.mode, args.phase)
    print(f"{args.mode} {args.phase} {time.monotonic() - started:.6f}s")


if __name__ == "__main__":
    main()
