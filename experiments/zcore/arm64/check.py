"""Offline verification of the frozen files and raw per-process evidence."""
import argparse
import os
from pathlib import Path
import re
import time
import hashlib
import math
import struct

from common import (is_linux, budget, logs, framed, split_uart, HERE, P, UP, PINS, SOURCE, LANG, LLD, CMDLINE, BOOT_MENU,
                    EMBEDDED, EXTERNAL, SWAPPED,
                    CASES, TCG_CASES, LIMITS, TOOLS, QEMU, QEMU_SHA, require, read, sha, media, command)


def check_elf(data, expected):
    require(len(data) >= 64 and data[:7] == b"\x7fELF\x02\x01\x01", "ELF64 LE")
    kind, machine, version, entry, table = struct.unpack_from("<HHIQQ", data, 16)
    require(machine == 183, "EM_AARCH64")
    require(kind == 2 and version == 1, "ET_EXEC")
    eh, size, count = struct.unpack_from("<HHH", data, 52)
    require(eh == 64 and table >= eh and size == 56 and count
            and table + count * size <= len(data), "program headers")
    executable = False
    for i in range(count):
        typ, flags, offset, addr, _, filesz, memsz, align = struct.unpack_from(
            "<IIQQQQQQ", data, table + size * i)
        require(typ not in (2, 3), "dynamic ELF")
        if typ == 1:
            require(filesz <= memsz and offset + filesz <= len(data)
                    and addr + memsz <= 1 << 64 and (align <= 1 or
                    (align & (align - 1) == 0 and (addr - offset) % align == 0)), "PT_LOAD")
            executable |= bool(flags & 1 and addr <= entry < addr + filesz)
    require(executable and entry % 4 == 0, "executable entry")
    require(hashlib.sha256(data).hexdigest() == expected, "ELF SHA-256")
    return entry


def qmp(r, paused=False):
    """Reconstruct transactions from the alternating raw request/response stream."""
    require(r["pid"] > 0 and r["peer"][:2] == [r["pid"], r["uid"]], "QMP peer")
    lines = r["qmp"]
    require(lines and isinstance(lines[0].get("QMP", {}).get("version"), dict), "QMP greeting")
    replies, used = [], set()
    pending = None
    for packet in lines[1:]:
        if "event" in packet:
            require(not set(packet).intersection(("id", "return", "error", "execute")), "QMP event")
            continue
        tid = packet.get("id", "")
        if pending is None:
            require(set(packet) == {"execute", "id"} and tid not in used
                    and re.fullmatch("[0-9a-f]{16}", tid), "QMP request ID")
            used.add(tid)
            pending = packet
        else:
            require(set(packet) == {"return", "id"} and pending["id"] == tid, "QMP reply ID")
            replies.append((pending["execute"], packet["return"]))
            pending = None
    commands = ["qmp_capabilities", "query-name", "query-kvm", "query-status",
                "query-gic-capabilities"]
    if not paused:
        commands += ["cont", "query-status"]
    require(not pending and [k for k, _ in replies] == commands, "QMP sequence")
    values = [v for _, v in replies]
    require(values[0] == {} and values[1] == {"name": "os153-" + r["token"]}, "QMP round")
    kvm = values[2]
    require(kvm.get("present") is True and kvm.get("enabled") is (r["mode"] in ("aunix", "kvm")), "QMP KVM")
    require(values[3]["status"] == "prelaunch" and values[3]["running"] is False, "prelaunch")
    require(isinstance(values[4], list) and values[4], "GIC capabilities")
    if not is_linux(r["mode"]):
        require(any(g.get("version") == 2 and g.get("emulated") is True
                    for g in values[4]), "GICv2 emulation")
    if not paused:
        require(values[5] == {} and values[6]["running"] is True and
                values[6]["status"] == "running", "not running")


def verified(ref):
    path = Path(ref["path"])
    require(path.is_relative_to(P) and path.resolve(strict=True) == path
            and sha(path) == ref["sha256"], f"changed file {path}")
    return path


OLD_TOOLS = Path("/home/zpm/autostack/.wt/os-153/auto-os/experiments/zcore/arm64/tools.sha512")
TOOLS_LOCK = "19544a7dcf7d36f4d645a96e5fa21d82a198772d0cd0f1ca645565102f27f639"


MUSL_ALIAS = TOOLS / "usr/bin/musl-gcc"


def inventory_input(path, digest):
    """Allow relocation only for the retired, pinned PLAN-153 index."""
    original = Path(path)
    require(original.is_absolute() and ".." not in original.parts
            and str(original) == str(path), "noncanonical inventory path")
    require(not any(parent.is_symlink() for parent in original.parents), "linked inventory parent")
    target = original
    if original == MUSL_ALIAS:
        # This package entry alone is a relative alias in the frozen inputs.
        target = original.with_name("aarch64-linux-musl-gcc")
        require(original.is_symlink() and os.readlink(original) == target.name,
                "historical musl alias")
    else:
        require(not original.is_symlink(), "linked inventory input")
        if original == OLD_TOOLS:
            require(digest == TOOLS_LOCK, "historical tool index")
            if not original.exists():
                target = HERE / "tools.sha512"
    require(not target.is_symlink() and target.resolve(strict=True) == target and target.is_file(),
            "non-regular inventory input")
    require(sha(target) == digest, f"input: {target}")
    if original == OLD_TOOLS and target != original:
        print(f"relocated {original} -> {target} sha256={digest}")


def inputs(m):
    require(m["limits"] == LIMITS, "timeouts changed")
    inv = read(verified(m["inventory"]))
    require(inv["commits"] == {str(k): v for k, v in PINS.items()}, "source identity")
    for path, digest in inv["inputs"].items():
        inventory_input(path, digest)
    for tool in inv["tools"]:
        require(sha(tool["path"]) == tool["sha256"], tool["path"])
    h, stage = m["hello"], m["stage"]
    require(h["source"] == sha(LANG / SOURCE) and h["lock"] == sha(LANG / "Cargo.lock")
            and h["inventory"] == m["inventory"]["sha256"]
            and h["sha256"] == stage["files"]["bin/hello-ac.elf"], "different Auto ELF")
    require(h == read(P / "hello/manifest.json") and h["linker"] == sha(LLD)
            and Path(h["path"]).name == "hello-ac.elf", "wrong AC artifact")
    check_elf(verified(h).read_bytes(), h["sha256"])
    for key, root in [("files", Path(stage["root"])), ("native", HERE / "native")]:
        for name, digest in stage[key].items():
            require(sha(root / name) == digest, name)
    if "aunix" in m:
        a = m["aunix"]
        verified(a["payload"])
        require(a["payload"] == stage["payload"] and a["distro"] == PINS[P / "auto-os-distro"]
                and a["lock"] == sha(P / "auto-os-distro/flake.lock")
                and a["desktop"] == sha(P / "auto-os-distro/modules/desktop-cosmic.nix"), "Aunix lock")
        bundle = Path(a["bundle"])
        require(set(a["sha256"]) == {"Image", "root.raw", "initrd", "manifest.json"}, "Aunix files")
        for name, digest in a["sha256"].items():
            require(sha(bundle / name) == digest, name)
        meta = read(bundle / "manifest.json")
        source = Path(a["export"]) / "source.json"
        require(meta["source"] == read(source) and sha(source) == a["source_sha256"]
                and meta["source"]["sha256"]["guest.nix"] == sha(HERE / "aunix/guest.nix")
                and meta["profile"] == "cosmic" and meta["system"] == "aarch64-linux"
                and meta["init"] == a["init"], "Aunix identity")
    if "zcore" in m:
        z = m["zcore"]
        for key in ("firmware", "esp", "embedded", "external", "swapped", "diff"):
            verified(z[key])
        require(z["variant"] in ("vanilla", "adapted") and
                (z["variant"] == "vanilla") == (not z["patches"]) ==
                (Path(z["diff"]["path"]).stat().st_size == 0), "zCore variant")
        for name, digest in z["patches"].items():
            require(sha(HERE / "patches" / name) == digest, name)
        require(z["files"] == stage["files"] and z["cmdline"] == CMDLINE, "mixed inputs")
        if framed(m, "kvm"):
            require(z.get("boot_menu") == BOOT_MENU, "firmware menu")
        require(z["make"] == ["make", "-C", "zCore", "kernel", "ARCH=aarch64", "PLATFORM=qemu",
                              "LINUX=1", "TEST=1", "SMP=1", "MODE=debug", "LIBOS="], "bare build")
        require(set(z["boot"]) == {"os", "EFI/Boot/Boot.json", "EFI/Boot/bootaa64.efi"}
                and z["offset"] % 4096 == 0, "wrong ESP")
        root = Path(z["esp"]["path"]).parent / "readback"
        for name, digest in z["boot"].items():
            require(sha(root / name) == digest, name)
        fw = UP / "prebuilt/firmware/aarch64"
        require(z["firmware"]["sha256"] == sha(fw / "QEMU_EFI.fd")
                and z["boot"]["EFI/Boot/bootaa64.efi"] == sha(fw / "aarch64_uefi.efi")
                and read(root / "EFI/Boot/Boot.json") == dict(read(fw / "Boot.json"), cmdline=CMDLINE),
                "EFI inputs")
        image = Path(z["embedded"]["path"]).read_bytes()
        with (root / "os").open("rb") as elf:
            elf.seek(z["offset"])
            require(elf.read(len(image)) == image, "kernel SFS")
        require(len({z[k]["sha256"] for k in ("embedded", "external", "swapped")}) == 3,
                "aliased SFS")
        for key, marker in [("embedded", EMBEDDED), ("external", EXTERNAL), ("swapped", SWAPPED)]:
            disk = Path(z[key]["path"])
            require((disk.parent / (key + "-readback/marker")).read_text() == marker + "\n"
                    and (marker + "\n").encode() in disk.read_bytes(), "SFS marker")
        for name, digest in stage["files"].items():
            require(sha(Path(z["embedded"]["path"]).parent / "embedded-readback" / name)
                    == digest, f"embedded {name}")


HELLO = "48656c6c6f2c20776f726c64210a"


def result(start, end):
    require(start["pid"] > 0 and end["child"] > 0 and start["pid"] != end["child"]
            and end["waited"] == end["child"], "wrong child")
    require(end["stdout_eof"] == 1 and end["stderr_eof"] == 1, "missing EOF")
    require(end["stdout_hex"] == HELLO, "stdout mismatch")
    require(end["stderr_hex"] == "", "stderr mismatch")
    require(end["signal"] == 0, "fatal signal")
    require(end["status"] == 0 and end["rc"] == 0, "nonzero exit")


def record(log, name, fmt):
    rows = [line for line in log.splitlines() if line.startswith(name + " ")]
    require(len(rows) == 1, f"expected one {name}")
    match = re.fullmatch(name + " " + fmt, rows[0])
    require(match, f"malformed {name}")
    return {k: (v if k in ("nonce", "case", "path", "marker", "sha256") or k.endswith("_hex")
                else int(v)) for k, v in match.groupdict().items()}


def supervision(log, token, case, files):
    require("OS153_ERROR" not in log, "supervisor failure")
    nonce = r"nonce=(?P<nonce>[0-9a-f]{32}) "
    s = record(log, "OS153_START", nonce + r"case=(?P<case>\w+) marker=(?P<marker>\w+) "
               r"pid=(?P<pid>\d+) path=(?P<path>[\w./-]+) sha256=(?P<sha256>[0-9a-f]{64})")
    t = record(log, "OS153_TIMER", nonce + r"sleep_ns=20000000 elapsed_ns=(?P<elapsed>\d+)")
    e = record(log, "OS153_END", nonce + r"child=(?P<child>\d+) waited=(?P<waited>\d+) "
               r"status=(?P<status>\d+) rc=(?P<rc>-?\d+) signal=(?P<signal>\d+) "
               r"stdout_hex=(?P<stdout_hex>[a-f0-9]*) stdout_eof=(?P<stdout_eof>[01]) "
               r"stderr_hex=(?P<stderr_hex>[a-f0-9]*) stderr_eof=(?P<stderr_eof>[01])")
    require(log.index("OS153_START ") < log.index("OS153_TIMER ") < log.index("OS153_END ")
            and t["elapsed"] >= 20_000_000, "timer/order")
    require(s["nonce"] == t["nonce"] == e["nonce"] == token and s["case"] == case, "guest replay")
    name = "bin/hello-ac.elf" if case == "hello" else "bin/" + case
    require(s["path"] == name and s["sha256"] == files[name], "guest SHA/path")
    marker(s["marker"], EMBEDDED)
    return s, e


def linux_serial(log):
    # systemd may reset the terminal just before a record. Consume only
    # complete, leading VT controls. Never rewrite the record or stream bytes.
    return re.sub(r"^(?:\x1b(?:\[[0-?]*[ -/]*[@-~]|\]104\x1b\\|[78]))+(?=OS(?:103 |153_|156_))",
                  "", log, flags=re.M)


def linux(m, log, r, prefix="OS153"):
    a = m["aunix"]
    nonce = r["token"]
    root = a["sha256"]["root.raw"]
    require(r["base_before"] == r["base_after"] == root, "Aunix base")
    info = r["overlay"]
    require(info["format"] == "qcow2" and info["backing-filename-format"] == "raw"
            and info["backing-filename"] == a["bundle"] + "/root.raw"
            and not info.get("snapshots"), "wrong qcow2 backing")
    system = re.escape(a["init"].removesuffix("/init"))
    witness = rf"OS103 {nonce} aarch64 {system} empty 6\.18\.57 [0-9a-f]{{8}}(?:-[0-9a-f]{{4}}){{3}}-[0-9a-f]{{12}}"
    lines = [line for line in log.splitlines() if line.startswith("OS103 ")]
    require(len(lines) == 1 and re.fullmatch(witness, lines[0]), "Linux boot identity")
    expected = [lines[0], f"OS153_AUNIX nonce={nonce} root=/dev/vda payload=/dev/vdb ro=1 pid1_machine=183",
                "OS153_MEDIA supervise_sha256=" + m["stage"]["files"]["bin/supervise"] +
                " hello_sha256=" + m["hello"]["sha256"]]
    cursor = 0
    for line in expected:
        require(log.splitlines().count(line) == 1 and log.find(line, cursor) >= 0, line)
        cursor = log.index(line, cursor) + len(line)
    require(log.find(prefix + "_START ") > cursor, "Aunix ordering")
    power_down(log, prefix)


def power_down(log, prefix="OS153"):
    # OS103's service exits before the rest of the VM has shut down.
    ordered(log, prefix + "_END ", "System Power Off", "reboot: Power down")


def ordered(log, *parts):
    pos = 0
    for part in parts:
        index = log.find(part, pos)
        require(index >= 0, f"missing or unordered: {part}")
        pos = index + len(part)


def wake(log):
    polls = re.findall(r"OS153_SLEEP ready=(true|false) now=(\d+) deadline=(\d+) "
                       r"irq30=(\d+) irq33=(\d+)$", log, re.M)
    require(len(polls) >= 2 and all(p[0] == "false" for p in polls[:-1])
            and polls[-1][0] == "true", "sleep did not block")
    start, deadline, ticks, uart = map(int, polls[0][1:])
    end, target, last, rx = map(int, polls[-1][1:])
    require(start < deadline == target <= end and last >= ticks + 3 and rx == uart > 0,
            "timer IRQ/PL011 wake")


def termination(log, s, e, entry):
    parent, pid = s["pid"], e["child"]
    root_rc = int(s["case"] != "hello")
    events = re.findall(r"\] (OS153_(?:LOAD|EXIT|WAIT|FATAL)\b.*)$", log, re.M)
    require(len(events) == 4, "missing or conflicting child evidence")
    load = re.fullmatch(rf'OS153_LOAD pid={pid} path={re.escape(s["path"])} '
                        rf'entry={entry:#x} sp=(0x[0-9a-f]+)', events[0])
    require(load and int(load[1], 16) > 0 and int(load[1], 16) % 16 == 0, "ELF entry/SP")
    if e["signal"]:
        require(e["signal"] == 4 and e["rc"] == -1 and e["status"] == 4
                and events[1] == f"OS153_FATAL pid={pid} signal=4 esr=0x2000000", "fatal cause")
    else:
        require(0 <= e["rc"] <= 255 and e["status"] == e["rc"] << 8
                and events[1] == f'OS153_EXIT pid={pid} code={e["rc"]}', "kernel exit mismatch")
    require(events[2:] == [f'OS153_WAIT parent={parent} pid={pid} status={e["status"]}',
                           f"OS153_EXIT pid={parent} code={root_rc}"], "kernel wait mismatch")
    root = f'process "root"({parent}) exited with code {root_rc}'
    errors = [line for line in log.splitlines() if " ERROR " in line]
    require(len(errors) == root_rc and all(line.endswith(root) for line in errors),
            "unexpected kernel error")
    # This fixture has exactly one parent and one child. Do not accept
    # internally consistent OS153 records that contradict the raw calls.
    fork = f"fork: {parent} -> {pid}"
    require(re.findall(r"\] (fork: .*)$", log, re.M) == [fork], "fork PID mismatch")
    waits = re.findall(r"\] (wait4:.*)$", log, re.M)
    require(len(waits) == 1 and waits[0].startswith(f"wait4: target=Pid({pid}), "),
            "wait4 target mismatch")
    # wait4 may already be blocked before execve or may start after exit.
    ordered(log, fork, waits[0], events[2])
    child_calls = []
    if not e["signal"]:
        if s["case"] == "exit7":
            child_calls.append('exit: code=7')
        child_calls.append(f'exit_group: code={e["rc"]}')
    parent_call = f"exit_group: code={root_rc}"
    calls = re.findall(r"\] (exit(?:_group)?:.*)$", log, re.M)
    require(calls == [*child_calls, parent_call], "exit syscall mismatch")
    ordered(log, fork, f'execve: path: "{s["path"]}"', events[0],
            "write: fd=FileDesc(1)", *child_calls, events[1], events[2],
            f"<= Ok({pid})", parent_call, events[3], root, "shutdown...")


def boot_log(m, d, serial):
    z = m["zcore"]
    log = (d / "kernel.log").read_text()
    ordered(serial, "Current EL: 1", "Detect QEMU device", "loading kernel to memory",
            "kernel entry: 0xffff000040080000", CMDLINE, "uart_base: 0x9000000",
            "gic_base: 0x8000000", "exit boot services", "jump to kernel", "OS153_READY")
    require(not re.search(r"panic|unsupported trap|failed to handle page fault|LibOS(?!156(?:probe|xxxxx)\.so\.1\b)", log, re.I),
            "kernel fault")
    size = Path(z["embedded"]["path"]).stat().st_size
    ordered(log, "Primary CPU 0 init early", "IRQ register handler 33", "IRQ register handler 30",
            CMDLINE, "OS153_RAM ", "initialized kernel page table", "found a block device",
            f"OS153_SFS embedded_bytes={size} readonly=1", "Opening the rootfs",
            'Run Linux process: args=["/bin/supervise"]', "set user page_table",
            "nanosleep: deadline=", "OS153_SLEEP ready=false", "OS153_SLEEP ready=true", "fork: ")
    ram = re.findall(r"OS153_RAM regions=\[([0-9a-f]+)\.\.60000000\] "
                     r"added_pages=(\d+) free_bytes=(\d+)$", log, re.M)
    require(len(ram) == 1, "physical memory")
    bottom, pages, free = int(ram[0][0], 16), int(ram[0][1]), int(ram[0][2])
    require(bottom >= 0x40080000 + size and bottom + 4096 * pages == 0x60000000
            and 0 < pages * 4096 <= free <= 512 << 20, "page accounting")
    return log


def kernel(m, d, serial, s, e):
    log = boot_log(m, d, serial)
    wake(log)
    path = Path(m["stage"]["root"]) / s["path"]
    entry = check_elf(path.read_bytes(), s["sha256"])
    termination(log, s, e, entry)


def marker(actual, expected):
    require(actual == expected, "root marker")


def wrong_disk(s):
    # The same marker predicate must reject the claim that the swapped disk booted.
    marker(s["marker"], EMBEDDED)
    try:
        marker(s["marker"], SWAPPED)
    except ValueError as exc:
        require(str(exc) == "root marker", "wrong rejection")
        return
    raise ValueError("accepted external disk")


def verify_capture(m, mode, d, r):
    require(r["logs"] == {n: sha(d / n) for n in logs(m, mode)}, "changed logs")
    if framed(m, mode):
        require(r.get("console") == "serial.raw", "wrong PL011 capture")
        require(split_uart((d / "serial.raw").read_bytes()) ==
                ((d / "serial.log").read_bytes(), (d / "kernel.log").read_bytes()), "PL011 replay")


def timing(r, mode):
    stages = ("setup", "handshake", "guest", "cleanup")
    for field in (*stages, "elapsed"):
        n = r.get(field)
        require(type(n) in (int, float) and math.isfinite(n) and n >= 0,
                f"invalid {field} duration")
    require(0 < r["handshake"] <= LIMITS["qmp"] and 0 < r["guest"] <= budget(mode),
            "incomplete run")
    require(r["cleanup"] <= LIMITS["cleanup"], "cleanup timeout")
    # The outer wall clock includes extra checks (notably the Aunix base
    # digest). It must cover all disjoint phases and the inner boot clock.
    require(sum(r[k] for k in stages) <= r["elapsed"]
            and 0 < r["stop"] - r["start"] <= r["elapsed"] * 1e9, "inconsistent duration")


def process(m, digest, d, label, mode, case, tools=TOOLS):
    r = read(d / "process.json")
    require((r["label"], r["mode"], r["case"]) == (label, mode, case)
            and r["manifest"] == digest and r["limits"] == LIMITS, "wrong run")
    require(re.fullmatch(r"[0-9a-f]{32}", r["token"]), "nonce format")
    require(not {"error", "timeout", "terminated"} & r.keys(), "failed boot")
    require(r["uid"] == os.getuid() and r["exe"] == str(tools / "usr/bin/qemu-system-aarch64") and r["exe_sha"] == QEMU_SHA
            and r["cwd"] == str(d) and r["actual_argv"] == r["argv"] == command(m, mode, r["token"], tools),
            "wrong QEMU process or argv")
    require(r["returncode"] == 0, "incomplete run")
    timing(r, mode)
    qmp(r)
    verify_capture(m, mode, d, r)
    copies = media(m, label, mode)
    if is_linux(mode):
        copies["layer.qcow2"] = None
    require(set(copies) == set(r["copies"]), "wrong disk set")
    for name, src in copies.items():
        path = d / name
        require(path.resolve(strict=True) == path and path.stat().st_nlink == 1 and
                path.stat().st_ino == r["copies"][name], name)
        if src is not None:
            require(sha(path) == src["sha256"], name)
    return r


def one(m, digest, d, label, mode, case):
    r = process(m, digest, d, label, mode, case)
    log = (d / "serial.log").read_bytes().decode("utf-8", errors="replace").replace("\r", "")
    if is_linux(mode):
        log = linux_serial(log)
        linux(m, log, r)
    else:
        require(r["challenge"] == r["token"] + " " + case + "\n" and
                log.count("OS153_READY") == 1 and log.index("OS153_READY") < log.index("OS153_START "),
                "missing challenge")
    s, e = supervision(log, r["token"], case, m["stage"]["files"])
    if not is_linux(mode):
        kernel(m, d, log, s, e)
    if case == "hello":
        result(s, e)
        if label == "wrong-disk":
            wrong_disk(s)
    else:
        control(case, s, e)
    return r


def control(case, s, e):
    """Keep all unrelated oracles intact. A boot failure never counts as rejection."""
    expected = {
        "extra": (HELLO + "00", "", 0, 0, 0, "stdout mismatch"),
        "stderr": (HELLO, "48", 0, 0, 0, "stderr mismatch"),
        "exit7": (HELLO, "", 1792, 7, 0, "nonzero exit"),
        "fault": (HELLO, "", 4, -1, 4, "fatal signal"),
    }[case]
    observed = tuple(e[k] for k in ("stdout_hex", "stderr_hex", "status", "rc", "signal"))
    require(observed == expected[:-1], f"{case}: unexpected negative outcome {observed}")
    try:
        result(s, e)
    except ValueError as error:
        require(str(error) == expected[-1], f"{case}: wrong rejection: {error}")
        return
    raise ValueError(f"accepted {case}")


def distinct(seen, last, r):
    require(r["start"] > last, "boot order")
    for tag, key in [("pid", r["pid"]), ("nonce", r["token"]),
                     *(("inode", ino) for ino in r["copies"].values())]:
        require((tag, key) not in seen, f"reused {tag}")
        seen.add((tag, key))
    return r["stop"]


def suite(m, digest, root, name="native"):
    cases = {"native": CASES, "tcg": TCG_CASES, "aunix": CASES[:1],
             "aunix-tcg": [("linux-diag", "aunix-tcg", "hello")]}[name]
    if name == "native":
        require({"aunix", "zcore"} <= set(m), "incomplete matrix inputs")
    require(read(root / "suite.json") == dict(manifest=digest, suite=name,
            cases=list(map(list, cases)), limits=LIMITS), "wrong suite")
    require({p.name for p in root.iterdir()} == {"suite.json", *(label for label, _, _ in cases)},
            "missing or extra attempt")
    seen, last = set(), 0
    for label, mode, case in cases:
        start = time.monotonic()
        r = one(m, digest, root / label, label, mode, case)
        last = distinct(seen, last, r)
        outcome = {"wrong-disk": "rejected root marker", "extra": "rejected stdout",
                   "stderr": "rejected stderr", "exit7": "rejected exit", "fault": "rejected signal"}
        print(label, mode, r["pid"], outcome.get(label, "pass"),
              f'boot={r["elapsed"]:.6f} verify={time.monotonic()-start:.6f}', flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--suite", choices=("native", "tcg", "aunix", "aunix-tcg"), default="native")
    args = parser.parse_args()
    start = time.monotonic()
    m = read(args.manifest)
    inputs(m)
    print(f"inputs={time.monotonic()-start:.6f}")
    print("suite=" + args.suite)
    suite(m, sha(args.manifest), args.run, args.suite)
    print(f"verified={time.monotonic()-start:.6f}")
