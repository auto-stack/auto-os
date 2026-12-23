#!/usr/bin/env python3
"""Product probes for verify_spark_windows: business evidence gathered inside a real window.

A probe starts once its cell owns a window. It drives the product through real
X input (XTEST) and window configuration, reads effects from the file system
and /proc, and returns its own verdict with observations. The runner records
that verdict as the business column; a probe that cannot observe a fact
reports it and the verdict is 失败 or 未验, never a guess.
"""

import hashlib
import os
import time
from collections import Counter
from pathlib import Path

from Xlib import X, display as xdisplay, error as xerror
from Xlib.ext import xtest

RETURN, CTRL, SHIFT = 0xFF0D, 0xFFE3, 0xFFE1
FIRST_KEYCODE, LAST_KEYCODE = 8, 255
KEY_DELAY = 0.03

XError = xerror.XError


def sha256(path):
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


def wait_for(check, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.05)
    return None


class Keyboard:
    """Keysym to keycode through the server's own mapping, so no layout is assumed."""

    def __init__(self, session):
        self.session = session
        self.first = FIRST_KEYCODE
        self.mapping = session.get_keyboard_mapping(self.first, LAST_KEYCODE - self.first + 1)

    def key(self, keysym):
        for index, syms in enumerate(self.mapping):
            for shift in (0, 1):
                if len(syms) > shift and syms[shift] == keysym:
                    return self.first + index, bool(shift)
        raise ValueError(f"no keycode for keysym {keysym:#x}")

    def tap(self, keysym):
        code, shifted = self.key(keysym)
        hold = self.key(SHIFT)[0] if shifted else None
        if hold:
            xtest.fake_input(self.session, X.KeyPress, hold)
        xtest.fake_input(self.session, X.KeyPress, code)
        xtest.fake_input(self.session, X.KeyRelease, code)
        if hold:
            xtest.fake_input(self.session, X.KeyRelease, hold)
        self.session.sync()

    def chord(self, modifier, keysym):
        base, code = self.key(modifier)[0], self.key(keysym)[0]
        xtest.fake_input(self.session, X.KeyPress, base)
        xtest.fake_input(self.session, X.KeyPress, code)
        xtest.fake_input(self.session, X.KeyRelease, code)
        xtest.fake_input(self.session, X.KeyRelease, base)
        self.session.sync()

    def type(self, text):
        for char in text:
            self.tap(ord(char))
            time.sleep(KEY_DELAY)
        self.tap(RETURN)


def ink(window, save_to=None):
    """Pixels that differ from the window's background colour, and the image digest.

    With PIL present the frame is also written to `save_to` as evidence of what the window showed.
    """
    geometry = window.get_geometry()
    try:
        image = window.get_image(0, 0, geometry.width, geometry.height, X.ZPixmap, 0xFFFFFFFF)
    except Exception as exc:  # an unmapped or redirected window has no readable pixels
        return {"error": str(exc)}
    raw = image.data
    pixels = [raw[i:i + 4] for i in range(0, len(raw) - 3, 4)]
    background = Counter(pixels).most_common(1)[0][0]
    result = {"width": geometry.width, "height": geometry.height, "sha256": hashlib.sha256(raw).hexdigest(),
              "background": background.hex(), "lit": sum(1 for pixel in pixels if pixel != background)}
    if save_to is not None:
        try:
            from PIL import Image
        except ImportError:
            pass
        else:
            Image.frombytes("RGB", (geometry.width, geometry.height), raw, "raw", "BGRX").save(save_to)
            result["png"] = str(save_to)
    return result


def descendants(roots):
    """Pids below any root, from one /proc pass: pid -> (ppid, comm)."""
    table = {}
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                with open(f"/proc/{name}/stat") as handle:
                    fields = handle.read().rsplit(") ", 1)[1].split()
                if fields[0] != "Z":
                    table[int(name)] = (int(fields[1]), open(f"/proc/{name}/comm").read().strip())
            except (OSError, IndexError, ValueError):
                continue
    found, frontier = set(roots), list(roots)
    while frontier:
        frontier = [pid for pid, (ppid, _) in table.items() if ppid in frontier and pid not in found]
        found.update(frontier)
    return {pid: table[pid] for pid in found if pid in table}


def process_facts(pid):
    facts = {"pid": pid}
    for name, target in (("cwd", "cwd"), ("exe", "exe")):
        try:
            facts[name] = os.readlink(f"/proc/{pid}/{target}")
        except OSError:
            facts[name] = None
    try:
        facts["stdin"] = os.readlink(f"/proc/{pid}/fd/0")
        with open(f"/proc/{pid}/stat") as handle:
            facts["start_ticks"] = handle.read().rsplit(") ", 1)[1].split()[19]
    except (OSError, IndexError):
        facts["stdin"] = facts["start_ticks"] = None
    return facts


def shell_process(pids, cwd):
    """The PTY child of the app: a descendant reading a /dev/pts device on stdin."""
    best = None
    for pid in descendants(pids):
        facts = process_facts(pid)
        if facts["stdin"] and facts["stdin"].startswith("/dev/pts/"):
            facts["in_cwd"] = facts["cwd"] == str(cwd)
            if best is None or facts["in_cwd"]:
                best = facts
    return best


def loaded_library(pids, name):
    for pid in pids:
        try:
            with open(f"/proc/{pid}/maps") as handle:
                paths = sorted({line.split()[-1] for line in handle if name in line})
        except OSError:
            continue
        if paths:
            return {"pid": pid, "path": paths[0], "sha256": sha256(paths[0])}
    return None


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def focus(session, window):
    """Give the terminal pane keyboard focus by a real click at the window's centre.

    The top strip is the tab bar, so a click near the origin selects a tab instead of the pane.
    """
    root = session.screen().root
    geometry = window.get_geometry()
    x, y = geometry.width // 2, geometry.height // 2
    session.warp_pointer(x, y, src_window=root)
    session.sync()
    xtest.fake_input(session, X.ButtonPress, 1, x=x, y=y)
    xtest.fake_input(session, X.ButtonRelease, 1, x=x, y=y)
    session.sync()
    try:
        session.set_input_focus(window, X.RevertToParent, X.CurrentTime)
    except XError:
        pass
    session.sync()
    time.sleep(0.2)


def term(display, pids, state, out):
    """Type into the focused terminal: cwd, visible output, resize, Ctrl+C, exit 37, default shell.

    `out` is a short ASCII directory for the files the typed commands write, so every effect is
    found wherever the shell really starts. The explicit working directory handed to the app
    through AUTOTERM_CWD is its `中文 目录` child, which `pwd` must report back.
    """
    out = Path(out)
    explicit = out / "中文 目录"
    explicit.mkdir(parents=True, exist_ok=True)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    files = {name: str(out / name) for name in ("pwd.txt", "stty.txt", "proof.txt", "stty2.txt", "int.txt")}
    started = time.monotonic()
    verdict = {"status": "失败", "done": True, "observations": {}}
    facts = verdict["observations"]
    session = xdisplay.Display(display)
    try:
        window = session.create_resource_object("window", min(w["id"] for w in state["windows"].values()))
        geometry = window.get_geometry()
        keys = Keyboard(session)
        time.sleep(1.5)
        facts["frame_at_start"] = ink(window, out / "frames" / "frame_at_start.png")
        focus(session, window)

        def typed(text, effect, attempts=4):
            """Type a command until its effect appears; focus is re-taken before each attempt."""
            for _ in range(attempts):
                keys.type(text)
                if wait_for(effect, 4.0) is not None:
                    return True
                keys.type("true")
                focus(session, window)
            return False

        shell = shell_process(pids, explicit)
        facts["shell"] = shell
        facts["engine_library"] = loaded_library(pids, "libautoterm_core")
        checks = {
            "explicit_cwd": bool(shell and shell["in_cwd"]),
            "default_shell": bool(shell and shell["exe"] and shell["exe"].endswith(os.path.basename(
                os.environ.get("SHELL", "bash")))),
            "engine_loaded": bool(facts["engine_library"] and facts["engine_library"]["path"]),
        }
        checks["typed_command_ran"] = typed(
            f"pwd > {files['pwd.txt']}; stty size > {files['stty.txt']}; printf ok > {files['proof.txt']}",
            lambda: Path(files["proof.txt"]).is_file() and Path(files["stty.txt"]).is_file())
        facts["proof"] = read(files["proof.txt"])
        facts["pwd"] = read(files["pwd.txt"])
        facts["stty"] = read(files["stty.txt"])
        checks["pwd_in_cwd"] = facts["pwd"] == str(explicit)
        # The terminal repaints after the command's effect lands; wait for the frame to carry more ink.
        start_lit = facts["frame_at_start"].get("lit", 0)

        def more_ink():
            facts["frame_after_output"] = ink(window, out / "frames" / "frame_after_output.png")
            return facts["frame_after_output"].get("lit", -1) > start_lit

        checks["output_visible"] = wait_for(more_ink, 3.0) is not None
        window.configure(width=geometry.width + 160, height=geometry.height + 120)
        session.sync()
        time.sleep(1.0)
        keys.type(f"stty size > {files['stty2.txt']}")
        checks["resize_command_ran"] = wait_for(lambda: Path(files["stty2.txt"]).is_file()) is not None
        facts["stty_after_resize"] = read(files["stty2.txt"])
        checks["resize_took_effect"] = bool(facts["stty_after_resize"]) and facts["stty_after_resize"] != facts["stty"]
        keys.type("sleep 30")
        time.sleep(0.8)
        keys.chord(CTRL, ord("c"))
        time.sleep(0.4)
        is_fish = bool(shell and shell.get("exe") and Path(shell["exe"]).name == "fish")
        rc_var = "$status" if is_fish else "$?"
        keys.type(f"echo INT_RC={rc_var} > {files['int.txt']}")
        checks["interrupt_command_ran"] = wait_for(lambda: Path(files["int.txt"]).is_file()) is not None
        facts["interrupt"] = read(files["int.txt"])
        checks["ctrl_c_interrupts"] = facts["interrupt"] == "INT_RC=130"
        facts["frame_before_exit"] = ink(window, out / "frames" / "frame_before_exit.png")
        keys.type("exit 37")
        gone = shell and wait_for(lambda: not Path(f"/proc/{shell['pid']}").exists(), 6.0) is not None
        time.sleep(0.6)
        facts["frame_after_exit"] = ink(window, out / "frames" / "frame_after_exit.png")
        checks["shell_exited"] = bool(gone)
        checks["exit_status_visible"] = facts["frame_after_exit"].get("sha256") != facts["frame_before_exit"].get("sha256")
        checks["no_pty_child_left"] = not [pid for pid in descendants(pids)
                                          if (process_facts(pid)["stdin"] or "").startswith("/dev/pts/")]
        facts["checks"] = dict(checks)
        verdict["status"] = "已验" if all(checks.values()) else "失败"
    finally:
        session.close()
    facts["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    return verdict


PROBES = {"term": term}
