#!/usr/bin/env python3
"""PLAN-127 V-04/V-05. Validate one completed guest and its QMP captures."""
import argparse
from datetime import datetime
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import sys

from PIL import Image

from check_native import RBOOT, check_boot, digest, once, ordered, require
from check_verify import COUNTER, TARGET

# Keep the reviewed K-01 title-strip hashes and pixel locator as the only
# oracle for visible application state. Never derive a reference from a run.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "starryos"))
from check_results import counter

TOOL = "/opt/autoos/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
LAUNCHER = "/opt/autoos/bin/ui-desktop"
STEPS = {"zero": 0, "one": 1, "two": 2, "reset": 0, "closed": None, "reopened": 0}
PID = r"([1-9]\d*)"
FRAME = (rf"OS127_DISPLAY frame=1 pid={PID} uid={PID} x=(\d+) y=(\d+) "
         r"width=(\d+) height=(\d+) close=(\d+),(\d+)")


def only(pattern, text, label):
    matches = list(re.finditer(pattern, text))
    require(len(matches) == 1, f"missing or repeated {label}")
    return matches[0]


def check_lifecycle(serial, mode):
    # Both writers emit the trailing newline separately. Only split
    # complete startup records whose PID and UID are checked below.
    serial = re.sub(r"(?m)^(OS127_SESSION spawn pid=[0-9]+ path=/bin/compositor)(OS127_DISPLAY ready socket=wayland-0 pid=[0-9]+ uid=[0-9]+)\n\n",
                    r"\1\n\2\n", serial, count=1)
    explicit = mode == "explicit"
    automatic = mode == "rq"
    require("did not listen within" not in serial, "launcher reported a readiness timeout")
    render = "independent" if mode == "independent" else "rq"
    rounds = 1 if explicit else 2
    used = set()

    def remember(*pids):
        for pid in pids:
            require(pid not in used, f"duplicate process identity {pid}")
            used.add(pid)

    uid, init = only(rf"OS127_SESSION mode={mode} uid={PID} pid={PID}",
                     serial, "user session").groups()
    compositor = only(rf"OS127_SESSION spawn pid={PID} path=/bin/compositor\b",
                      serial, "compositor launch")[1]
    require(uid == "1000", "wrong session uid")
    remember(init, compositor)
    ordered(serial, f"OS127_SESSION mode={mode}", f"spawn pid={compositor} path=/bin/compositor",
            f"OS127_SESSION round=1 mode={mode}", f"OS127_SESSION finished mode={mode}",
            f"OS127_SESSION wait role=compositor pid={compositor} status=15 rc=143")
    # The launcher observes the socket path directly. A server may log
    # readiness after the first round has started, but before its first frame.
    first_frame = serial.index("OS127_DISPLAY frame=1 pid=")
    require(once(serial, f"OS127_DISPLAY ready socket=wayland-0 pid={compositor} uid={uid}") <
            first_frame, "compositor not ready at first frame")
    require(serial.count("OS127_DISPLAY ready ") == 1 and
            serial.count("OS127_DISPLAY frame=1 ") == rounds and
            serial.count("OS127_DISPLAY close ") == (0 if explicit else rounds) and
            serial.count("OS127_DISPLAY unmapped ") == rounds and
            serial.count("OS127_SESSION mode=") == 1 and
            serial.count("OS127_SESSION spawn pid=") == rounds + 1 + explicit and
            serial.count("OS127_SESSION wait role=") == rounds + 1 + explicit and
            serial.count("OS127_SESSION finished") == 1, "unexpected session records")
    require(serial.count("OS127_SESSION stop host=") == int(explicit) and
            serial.count("[autodesk-client] exit=") == (rounds if render == "rq" else 0) and
            serial.count("OS125_WAIT role=") == 2 * rounds * automatic and
            serial.count("rqhost session host absent") == rounds * automatic and
            serial.count("[render] render-mode:") == rounds and
            serial.count("[auto-os-launch] spawned launcher_pid=") == rounds,
            "unexpected host, wait, render or client count")
    if render == "independent":
        require("[rqhost]" not in serial and "[rqhost-client]" not in serial,
                "independent client attached to RQ")
    if explicit:
        fixed_host = only(rf"OS127_SESSION spawn pid={PID} path={re.escape(TOOL)}\b",
                          serial, "explicit host")[1]
        remember(fixed_host)
        require(once(serial, f"spawn pid={fixed_host} path={TOOL}") <
                once(serial, "[rqhost] serving on autodesk-rqhost") < first_frame,
                "explicit host not serving at first frame")
    parts = serial.split("OS127_SESSION round=")
    require(len(parts) == rounds + 1, "incorrect round count")
    points, origins, connections = [], [], []
    for i, part in enumerate(parts[1:], 1):
        require(part.startswith(f"{i} mode={mode}"), "wrong round number or mode")
        cmd = "/bin/adopt-dyn" if automatic else LAUNCHER
        wrapper = only(rf"OS127_SESSION spawn pid={PID} path={re.escape(cmd)}\b",
                       part, "session child")[1]
        # The child may start printing before the launcher finishes its
        # multi-write log line. Only the exact known child messages can
        # interrupt that record. Keep them and verify the entire launch.
        render_line = f"[render] render-mode: {render} (CLI)"
        theme_line = "[native-theme] 嵌入包注册 owner=auto-ui pkg=themes v=0.2.0 digest=9fa07742dc68… families=2"
        part = re.sub(r"(?m)^(\[auto-os-launch\] spawned launcher_pid=.*)"
                      + "(" + re.escape(render_line) + "(?:\n" + re.escape(theme_line) + r")?)\n(.+)$",
                      r"\1\3\n\2", part, count=1)
        once(part, f"\n{render_line}\n")
        launched = only(rf"(?m)^\[auto-os-launch\] spawned launcher_pid={PID} child_pid={PID} "
                        rf"app_id=counter render_mode={render} target={re.escape(TARGET)} "
                        rf"elf_sha256={COUNTER} config_dir=/tmp/home127/\.config/autoos/counter "
                        r"data_dir=/tmp/home127/\.local/share/autoos/counter$",
                        part, "frozen Counter invocation")
        launcher, child = launched.groups()
        remember(launcher, child)
        if automatic:
            remember(wrapper)
            ready = only(rf"rqhost session host absent; spawned {re.escape(TOOL)} "
                         rf"pid={PID} listening after (\d+)ms\b", part, "automatic RQHost")
            host, elapsed = ready.groups()
            require(int(elapsed) <= 5000, "automatic RQHost exceeded 5000ms")
            connections.append(("autoos-rq/autodesk-rqhost.sock", launcher, host, "probe"))
            remember(host)
            require(part.index(f"pid={host} listening after") < launched.start(),
                    "counter launched before ready host")
        else:
            require(wrapper == launcher, "wrong launcher process")
            host = fixed_host if explicit else child
        frame = only(FRAME, part, "first application surface")
        require(frame.groups()[:2] == (host, uid), "wrong Wayland peer")
        x, y, w, h, cx, cy = map(int, frame.groups()[2:])
        require(w == 480 and h > 100 and 0 <= x <= 800-w and 26 <= y <= 600-100
                and (cx, cy) == (x + w - 13, y - 13), "window geometry")
        origins.append((x, y))
        connections.append(("wayland-0", host, compositor, "display"))
        if render == "rq":
            connections.append(("autoos-rq/autodesk-rqhost.sock", child, host, "client"))
        ordered(part, f"spawn pid={wrapper} path={cmd}", launched[0], render_line, frame[0])
        unmapped = only(r"OS127_DISPLAY unmapped frames=[1-9]\d*", part, "window removal")
        if explicit:
            signal = once(part, f"OS127_SESSION stop host={host} sig=15")
            require(frame.start() < signal < unmapped.start(), "SIGTERM outside visible frame")
            for token in ("[rqhost] adopt counter ->", "[rqhost] window opened for `counter`",
                          "[rqhost] first frame `counter`"):
                require(once(part, token) < signal, "missing RQ content before SIGTERM")
            require(signal < once(part, f"wait role=explicit-host pid={host} status=15 rc=143"),
                    "unconfirmed explicit host termination")
            require("host lost" not in part[:signal] and
                    signal < once(part, "[autodesk-client] exit=HostLost revision=0") <
                    once(part, f"wait role=launcher pid={launcher} status=0 rc=0"),
                    "no client exit on HostLost")
            require("OS127_DISPLAY button=" not in part and "OS127_DISPLAY close" not in part,
                    "explicit run closed manually")
            continue
        clicks = ([(x + 177, y + 72), (x + 177, y + 72), (x + 133, y + 72)] if i == 1 else [])
        clicks.append((cx, cy))
        points.extend(clicks)
        events = re.findall(r"OS127_DISPLAY button=(\d+) x=(\d+) y=(\d+)", part)
        require(events == [(str(b), str(mx), str(my)) for mx, my in clicks for b in (1, 0)],
                "missing or incorrect guest pointer events")
        close = once(part, f"OS127_DISPLAY close x={cx} y={cy}")
        require(frame.start() < part.index("OS127_DISPLAY button=") and
                part.rindex("OS127_DISPLAY button=1 ") < close < unmapped.start(),
                "window lifecycle order")
        role = "supervisor" if automatic else "launcher"
        waited = once(part, f"OS127_SESSION wait role={role} pid={wrapper} status=0 rc=0")
        require(close < waited, "session child not waited after close")
        if automatic:
            # PLAN-125's client also reports EOF/HostLost after deliberately
            # closing the final auto-host window. Earlier disconnects fail.
            eof = only(rf"\[autodesk-client\] exit=(Closed|HostLost) revision={3 if i == 1 else 0}\b",
                       part, "RQ exit after window close")
            require(close < eof.start() < waited and "host lost" not in part[:close],
                    "unexpected automatic host loss")
            for name, pid in (("launcher", launcher), ("adopted", host)):
                pos = once(part, f"OS125_WAIT role={name} pid={pid} rc=0")
                require(close < pos < waited, "unconfirmed RQ child reaping")
    return points, origins, connections, uid


def check_peers(kernel, connections, uid):
    # Auto-launchers can establish additional readiness connections. The
    # installed client itself must connect to its selected server, and the
    # surface must come from that host on the compositor's socket.
    if all(role == "display" for _, _, _, role in connections):
        require('unix connected path="/tmp/os127-runtime/autoos-rq/' not in kernel,
                "independent run used RQ")
    for name, client, server, role in connections:
        prefix = f'unix connected path="/tmp/os127-runtime/{name}" client=[{client}, '
        records = [line.split(prefix, 1)[1] for line in kernel.splitlines() if prefix in line]
        expected = f"{uid}, {uid}] server=[{server}, {uid}, {uid}]"
        require(records and all(s == expected for s in records), "wrong or missing peer " + name)
        if role == "client":
            app = re.findall(rf'unix connected path="/tmp/os127-runtime/autoos-rq/'
                             rf'autodesk-rqhost-app-[1-9]\d*\.sock" client=\[{client}, ([^\n]+)',
                             kernel)
            require(app and all(s == expected for s in app), "missing RQ application channel")
            require(f'connected path="/tmp/os127-runtime/wayland-0" client=[{client}, ' not in kernel,
                    "RQ client fell back to compositor")


def check_frames(root, origins, explicit):
    steps = {"active": 0} if explicit else STEPS
    for step, expected in steps.items():
        with Image.open(root / (step + ".png")) as frame:
            require(frame.format == "PNG" and frame.size == (800, 600), f"{step} screenshot")
            origin, count = counter(frame)
            if step == "closed":
                # No other surfaces. Only the cursor can remain on the framebuffer.
                background = frame.convert("RGB").getcolors(1024) or []
                require(origin is None and any(rgb == (24, 37, 56) and n >= 800*600-64
                                               for n, rgb in background),
                        "client still visible after close")
            else:
                require(origin == origins[step == "reopened"] and count == expected,
                        f"{step}: wrong window or K-01 count")
    return list(steps)


def rows(path):
    for row in path.read_text(encoding="utf-8").splitlines():
        data = json.loads(row)
        require(isinstance(data, list) and len(data) == 3, f"malformed {path.name}")
        yield data


def timestamp(root, name):
    text = (root / name).read_text().strip()
    m = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.(\d{9})Z", text)
    require(m, f"missing UTC timestamp {name}")
    return datetime.fromisoformat(m[1] + "+00:00").timestamp() + int(m[2]) / 1e9


def check_inputs(root, clicks, steps):
    begin, end = timestamp(root, "start"), timestamp(root, "stop")
    argv = shlex.split((root / "qemu.argv").read_text())
    path = PurePosixPath(argv[argv.index("-serial") + 1].removeprefix("file:")).parent
    require(argv[argv.index("-qmp") + 1] == f"unix:{path}/qmp,server=on,wait=off", "QMP path")
    explicit = not clicks
    last = begin
    x, y = 400, 300
    pressed = stop = False
    index = 0
    captures = iter(rows(root / "captures.jsonl"))
    observed = {}
    ordered_steps = []
    for n, (ts, cmd, reply) in enumerate(rows(root / "qmp.jsonl")):
        require(last <= ts <= end and reply == {"return": {}}, "QMP time or command failure")
        last = ts
        verb, args = cmd["execute"], cmd["arguments"]
        require(n or verb == "qmp_capabilities", "QMP handshake")
        if verb == "qmp_capabilities":
            require(n == 0 and args == {}, "QMP capabilities")
            continue
        if verb == "screendump":
            require(not pressed and not stop and args == {"filename": str(path / "live.ppm")},
                    "wrong screen source")
            captured_at, step, sha = next(captures)
            require(last <= captured_at <= end and re.fullmatch(r"[0-9a-f]{64}", sha),
                    "capture not paired with QMP reply")
            last = captured_at
            if not ordered_steps or ordered_steps[-1] != step:
                ordered_steps.append(step)
            require(step in steps and ordered_steps == steps[:len(ordered_steps)],
                    "unexpected capture order")
            if not explicit:
                require(index == min(steps.index(step), 4), f"input out of order at {step}")
            observed[step] = sha
            continue
        require(verb == "input-send-event" and set(args) == {"events"} and args["events"],
                "unapproved QMP operation")
        for event in args["events"]:
            kind, data = event["type"], event["data"]
            if explicit:
                require(not stop and "active" in observed and kind == "key" and
                        data["key"] == {"type": "qcode", "data": "f8"} and data["down"] is True,
                        "expected one F8 press after active frame")
                stop = True
            elif kind == "rel":
                delta = data["value"]
                require(type(delta) is int and abs(delta) <= 127 and data["axis"] in ("x", "y")
                        and not pressed, "unsupported relative motion")
                if data["axis"] == "x":
                    x += delta
                else:
                    y += delta
                require(0 <= x < 800 and 0 <= y < 600, "motion past framebuffer edge")
            else:
                require(kind == "btn" and data["button"] == "left" and data["down"] is (not pressed)
                        and index < len(clicks) and (x, y) == clicks[index],
                        "wrong QMP click or coordinates")
                require(steps[index if index != 4 else 5] in observed, "click before capture")
                if pressed:
                    index += 1
                pressed = not pressed
    require(next(captures, None) is None and ordered_steps == steps, "incomplete capture series")
    require(not pressed and stop == explicit and index == len(clicks), "incomplete QMP sequence")
    for step, sha in observed.items():
        require(digest(root / (step + ".png")) == sha, "changed image " + step)


def check(args):
    root = args.run_dir.absolute()
    cmd = f"LOG={args.log}:OS127_RUN={root.name}:ROOTPROC=/bin/session?{args.mode}"
    esp = check_boot(root, cmd, args.kernel_sha256, args.image_sha256, args.efi_sha256,
                     log=args.log, input_device=args.input)
    serial = (root / "serial.log").read_text(encoding="utf-8")
    kernel = (root / "kernel.log").read_text(encoding="utf-8")
    require("zcore::memory] Heap init end" in kernel and not re.search(
        r"unsupported trap|panicked|OS125_BEGIN|StarryOS|Starry OS|LibOS|failed to handle page fault|"
        r"OS127_DISPLAY failed=|OS127_NATIVE|OS127_PROBE|exited with code -?[1-9]|Broken pipe",
        serial + kernel, re.I), "kernel or guest error")
    once(serial, "OS127_RUN=")
    ordered(serial, "BdsDxe: starting Boot", "bootloader is running",
            r"opening file: \EFI\Boot\rboot.conf", f'cmdline: "{cmd}",',
            r"opening file: \EFI\zCore\zcore.elf", r"opening file: \EFI\zCore\x86_64.img",
            "mapping ELF", "exit boot services", "OS127_SESSION mode=")
    if args.log == "info":
        ordered(kernel, f'cmdline: "{cmd}",', "zcore::fs] Opening the rootfs...",
                "Run Linux process:", 'execve: path: "/bin/compositor",',
                'exited with code 0', "shutdown...")
    clicks, origins, peers, uid = check_lifecycle(serial, args.mode)
    check_peers(kernel, peers, uid)
    steps = check_frames(root, origins, args.mode == "explicit")
    check_inputs(root, clicks, steps)
    print(f"OS127_SESSION_PASS run={root.name} mode={args.mode} esp={esp} "
          f"frames={len(steps)} clicks={len(clicks)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--mode", choices=["independent", "rq", "explicit"], required=True)
    parser.add_argument("--kernel-sha256", required=True)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--efi-sha256", default=RBOOT)
    parser.add_argument("--input", choices=["ps2"], default="ps2")
    parser.add_argument("--log", choices=["info", "warn"], default="warn")
    try:
        check(parser.parse_args())
    except (OSError, ValueError, TypeError, IndexError, KeyError, StopIteration) as exc:
        print(f"OS127_SESSION_FAIL {exc}", file=sys.stderr)
        sys.exit(1)
