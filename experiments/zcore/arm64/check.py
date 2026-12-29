"""Offline verification of the frozen files and raw per-process evidence."""
import argparse
import os
from pathlib import Path
import re
import time
import hashlib
import struct

from common import (HERE, P, UP, PINS, SOURCE, LANG, CMDLINE, EMBEDDED, EXTERNAL, SWAPPED,
                    CASES, LIMITS, QEMU, QEMU_SHA, require, read, sha, media, command)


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
    require(kvm.get("present") is True and kvm.get("enabled") is (r["mode"] != "tcg"), "QMP KVM")
    require(values[3]["status"] == "prelaunch" and values[3]["running"] is False, "prelaunch")
    require(isinstance(values[4], list) and values[4], "GIC capabilities")
    if not paused:
        require(values[5] == {} and values[6]["running"] is True and
                values[6]["status"] == "running", "not running")


def verified(ref):
    path = Path(ref["path"])
    require(path.is_relative_to(P) and path.resolve(strict=True) == path
            and sha(path) == ref["sha256"], f"changed file {path}")
    return path


def inputs(m):
    require(m["limits"] == LIMITS, "timeouts changed")
    inv = read(verified(m["inventory"]))
    require(inv["commits"] == {str(k): v for k, v in PINS.items()}, "source identity")
    for path, digest in inv["inputs"].items():
        require(sha(path) == digest, f"input: {path}")
    for tool in inv["tools"]:
        require(sha(tool["path"]) == tool["sha256"], tool["path"])
    h, stage = m["hello"], m["stage"]
    require(h["source"] == sha(LANG / SOURCE) and h["lock"] == sha(LANG / "Cargo.lock")
            and h["inventory"] == m["inventory"]["sha256"]
            and h["sha256"] == stage["files"]["bin/hello-ac.elf"], "different Auto ELF")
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
    require(s["marker"] == EMBEDDED, "root marker")
    return s, e


def linux(m, log, r):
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
    require(log.find("OS153_START ") > cursor, "Aunix ordering")


def one(m, digest, d, label, mode, case):
    r = read(d / "process.json")
    require((r["label"], r["mode"], r["case"]) == (label, mode, case)
            and r["manifest"] == digest and r["limits"] == LIMITS, "wrong run")
    require(r["uid"] == os.getuid() and r["exe"] == str(QEMU) and r["exe_sha"] == QEMU_SHA
            and r["cwd"] == str(d) and r["actual_argv"] == r["argv"] == command(m, mode, r["token"]),
            "wrong QEMU process or argv")
    require("error" not in r and "timeout" not in r and "terminated" not in r
            and r["returncode"] == 0 and 0 < r["handshake"] <= LIMITS["qmp"]
            and 0 < r["guest"] <= LIMITS[mode] and r["stop"] > r["start"], "incomplete run")
    qmp(r)
    for name, src in media(m, label, mode).items():
        path = d / name
        require(path.resolve(strict=True) == path and path.stat().st_nlink == 1 and
                path.stat().st_ino == r["copies"][name] and sha(path) == src["sha256"], name)
    log = (d / "serial.log").read_bytes().decode("utf-8", errors="replace").replace("\r", "")
    if mode == "aunix":
        linux(m, log, r)
    else:
        require(r["challenge"] == r["token"] + " " + case + "\n" and
                log.count("OS153_READY") == 1 and log.index("OS153_READY") < log.index("OS153_START "),
                "missing challenge")
    s, e = supervision(log, r["token"], case, m["stage"]["files"])
    if mode != "aunix":
        kernel(m, d, log, s, e)
    if case == "hello":
        result(s, e)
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


def suite(m, digest, root):
    require({"aunix", "zcore"} <= set(m), "incomplete matrix inputs")
    require(read(root / "suite.json") == dict(manifest=digest, suite="native",
            cases=list(map(list, CASES)), limits=LIMITS), "wrong suite")
    require({p.name for p in root.iterdir()} == {"suite.json", *(label for label, _, _ in CASES)},
            "missing or extra attempt")
    seen, last = set(), 0
    for label, mode, case in CASES:
        start = time.monotonic()
        r = one(m, digest, root / label, label, mode, case)
        require(r["start"] > last, "boot order")
        last = r["stop"]
        for tag, key in [("pid", r["pid"]), ("nonce", r["token"]), *r["copies"].items()]:
            require((tag, key) not in seen, f"reused {tag}")
            seen.add((tag, key))
        print(label, mode, r["pid"], "pass" if label in [x[0] for x in CASES[:5]] else "rejected",
              f'boot={r["elapsed"]:.6f} verify={time.monotonic()-start:.6f}', flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    start = time.monotonic()
    m = read(args.manifest)
    inputs(m)
    print(f"inputs={time.monotonic()-start:.6f}")
    suite(m, sha(args.manifest), args.run)
    print(f"verified={time.monotonic()-start:.6f}")
