#!/usr/bin/env python3
"""Offline QMP controls. Run with python3 -B and TMPDIR on private scratch."""
from contextlib import nullcontext, redirect_stdout
import fcntl
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from usability import input as driver


class Guest(driver.Monitor):
    """Emulate QMP replies but exercise the real PPM, PNG and absolute-axis code."""
    def __init__(self):
        self.size = (64, 48)
        self.calls = []
        self.events = []
        self.fail_motion = False
        self.fail_release = False
        self.change_mode = False

    def request(self, name, **args):
        self.calls.append(name)
        if name == "screendump":
            Image.new("RGB", self.size).save(args["filename"], format="PPM")
        elif name == "send-key":
            self.events.append(tuple(k["data"] for k in args["keys"]))
        elif name == "input-send-event":
            if args["events"][0]["type"] == "abs":
                if self.fail_motion and self.events:
                    raise RuntimeError("failed motion")
                if self.change_mode:
                    self.size = (128, 96)
                self.events.append(tuple(e["data"]["value"] for e in args["events"]))
            else:
                data = args["events"][0]["data"]
                if self.fail_release and data.get("button") and not data["down"]:
                    raise RuntimeError("failed release")
                self.events.append((data.get("button") or data["key"]["data"], data["down"]))
        else:
            raise AssertionError(name)


class Input(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.duration, time.perf_counter_ns())
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.run_dir = Path(scratch.name)
        self.guest = Guest()
        for stub in (patch.object(driver, "connect", return_value=nullcontext(self.guest)),
                     patch.object(driver.time, "sleep")):
            stub.start()
            self.addCleanup(stub.stop)

    def duration(self, start):
        elapsed = (time.perf_counter_ns() - start) / 1e9
        print(f"{self.id()} {elapsed:.9f}s", file=sys.stderr)
        self.assertLessEqual(elapsed, 10)

    def invoke(self, *actions, name="frame"):
        with redirect_stdout(io.StringIO()):
            driver.main([str(self.run_dir), name, *actions, "--settle", "0"])

    def last(self, log):
        return json.loads((self.run_dir / log).read_text().splitlines()[-1])

    def test_scanout_and_timing(self):
        for w, h in ((1440, 900), (1280, 900), (1024, 768), (853, 521)):
            self.guest.size = w, h
            name = f"{w}x{h}"
            actions = ["move:37,41", f"click:{w-1},{h-1}"]
            self.invoke("--expect", name, *actions, name=name)
            self.assertEqual(self.guest.calls[0], "screendump")
            self.assertEqual(self.guest.events[-4:], [
                (round(37 * 32767 / (w - 1)), round(41 * 32767 / (h - 1))),
                (32767, 32767), ("left", True), ("left", False)])
            event = self.last("actions.jsonl")
            self.assertEqual(event["actions"], actions)
            self.assertEqual([t["action"] for t in event["timings"]], actions)
            self.assertGreaterEqual(event["elapsed"], sum(t["elapsed"] for t in event["timings"]))
            frame = self.last("events.jsonl")
            self.assertEqual(frame["size"], [w, h])
            image = (self.run_dir / f"{name}.png").read_bytes()
            self.assertEqual(frame["sha256"], hashlib.sha256(image).hexdigest())

    def test_capture_only_and_exclusive_output(self):
        self.invoke()
        path = self.run_dir / "frame.png"
        before = path.read_bytes()
        with self.assertRaises(FileExistsError):
            self.invoke("click:1,1")
        with self.assertRaises(ValueError):
            self.invoke("click:1,1", name="../outside")
        self.assertEqual(self.guest.calls, ["screendump"])
        self.assertEqual(before, path.read_bytes())
        self.assertEqual(self.last("actions.jsonl")["timings"], [])

    def test_concurrent_writer(self):
        with (self.run_dir / "actions.jsonl").open("a") as log:
            fcntl.flock(log, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                self.invoke("click:1,1")
        self.assertFalse(self.guest.calls)

    def test_preflight_before_input(self):
        for i, bad in enumerate(("resize:10,10,64,47", "click:-1,0", "scroll:up,0",
                                 "switch:-1", "type:标题", "unknown:1")):
            with self.assertRaises(ValueError):
                self.invoke("click:1,1", bad, name=str(i))
        with self.assertRaisesRegex(RuntimeError, "unexpected scanout"):
            self.invoke("click:1,1", "--expect", "1440x900")
        self.assertFalse(self.guest.events)
        self.assertFalse(list(self.run_dir.glob("*.png")))

    def test_mode_change_stops_next_action(self):
        self.guest.change_mode = True
        with self.assertRaisesRegex(RuntimeError, "unexpected scanout"):
            self.invoke("move:0,0", "click:1,1")
        self.assertEqual(self.guest.events, [(0, 0)])
        self.assertEqual(len(self.last("actions.jsonl")["timings"]), 1)

    def test_drag_modes(self):
        for kind, button in (("plain-drag", "left"), ("drag", "left"), ("resize", "right")):
            self.guest.events.clear()
            self.invoke(f"{kind}:0,0,63,47", name=kind)
            expected = [(button, True), (round(31 * 32767 / 63), round(23 * 32767 / 47)),
                        (32767, 32767), (button, False)]
            if kind != "plain-drag":
                expected = [("meta_l", True), *expected, ("meta_l", False)]
            self.assertEqual(self.guest.events, [(0, 0), *expected])

    def test_release_on_failure(self):
        self.guest.fail_motion = True
        with self.assertRaisesRegex(RuntimeError, "failed motion"):
            self.invoke("resize:0,0,50,30")
        self.assertEqual(self.guest.events, [(0, 0), ("meta_l", True), ("right", True),
                                             ("right", False), ("meta_l", False)])
        event = self.last("actions.jsonl")
        self.assertIn("failed motion", event["error"])
        self.assertGreaterEqual(event["elapsed"], event["timings"][0]["elapsed"])

    def test_failed_release_keeps_first_error_and_releases_super(self):
        self.guest.fail_motion = self.guest.fail_release = True
        with self.assertRaisesRegex(RuntimeError, "failed release"):
            self.invoke("drag:0,0,50,30")
        self.assertEqual(self.guest.events[-1], ("meta_l", False))
        self.assertIn("failed motion", self.last("actions.jsonl")["traceback"])

    def test_double_scroll_and_keyboard(self):
        self.invoke("double:0,0", "scroll:down,2", "scroll:up", "switch:2",
                    "keys:ctrl-a,ret", "type:Hi 1>/a-b.")
        click = [("left", True), ("left", False)]
        wheel = [("wheel-down", True), ("wheel-down", False)]
        self.assertEqual(self.guest.events, [
            (0, 0), *click, *click, *wheel, *wheel, ("wheel-up", True), ("wheel-up", False),
            ("meta_l", True), ("tab",), ("tab",), ("meta_l", False), ("ctrl", "a"), ("ret",),
            ("shift", "h"), ("i",), ("spc",), ("1",), ("shift", "dot"), ("slash",),
            ("a",), ("minus",), ("b",), ("dot",)])


if __name__ == "__main__":
    unittest.main(verbosity=0)
