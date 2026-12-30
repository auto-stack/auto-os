"""Reconstruct one PLAN-156 run from de-framed PL011 text.

The manifest supplies file identities and the requested case fixes program
order. The ELF and IPC oracles consume the resulting stdout and live maps.
"""

from collections import deque
import re

FULL = ("hello", "load", "nointerp", "wrongarch", "nolib", "tls", "badtls",
        "threads", "futex", "wait", "adopt", "uds", "rights", "map", "lock", "joint", "lifetime")
HELLO = b"Hello, world!\n"
STATIC = {"hello": (HELLO, b"", 0), "extra": (HELLO + b"\0", b"", 0),
          "stderr": (HELLO, b"H", 0), "exit7": (HELLO, b"", 1792), "fault": (HELLO, b"", 4)}
EXEC = {"nointerp": 2, "wrongarch": 8, "nolib": 0}
BIN = "/run/os153/bin/"
PROBE = BIN + "probe"
DSO = "/run/os153/lib/libos156probe.so.1"
BAD = "/run/os153/bad/bin/probe"
G = "/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/"
LOADER = G + "ld-linux-aarch64.so.1"
LIBC = G + "libc.so.6"
MISSING = (BIN + "nolib: error while loading shared libraries: libos156xxxxx.so.1: "
           "cannot open shared object file: No such file or directory\n").encode()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def path_for(name):
    if name in STATIC:
        return "bin/hello-ac.elf" if name == "hello" else "bin/" + name
    if name in EXEC:
        return BIN + name
    return BAD if name == "badtls" else PROBE


def files_for(hashes, linux):
    required = {"bin/supervise", DSO, BAD, "/run/os153/bad/lib/libos156probe.so.1",
                LOADER, LIBC, *(path_for(name) for name in FULL)}
    if not linux:
        required.update(path_for(name) for name in STATIC)
    # Static controls are only needed on zCore. Check every transitive
    # runtime dependency on both kernels, including controlled bad files.
    required.update(key for key in hashes if key.startswith("/"))
    require(required <= hashes.keys(), f"missing supervisor hashes {required - hashes.keys()}")
    require(all(re.fullmatch("[0-9a-f]{64}", hashes[k]) for k in required), "digest format")
    return {key: hashes[key] for key in required}


def mappings(report, stdout):
    expected = {PROBE, DSO, LOADER, LIBC, "linux-vdso.so.1"}
    seen, executable = {}, {}
    previous = 0
    require(report.endswith("\n"), "missing live maps")
    for line in report.splitlines():
        match = re.fullmatch(r"([0-9a-f]+)-([0-9a-f]+) ([-r][-w][-x][ps]) ([0-9a-f]+) "
                             r"([0-9a-f]+:[0-9a-f]+) ([0-9]+) *(.*)", line)
        require(match, "malformed live mapping")
        start, end, perms, offset, device, ino, path = match.groups()
        lo, hi = int(start, 16), int(end, 16)
        require(previous <= lo < hi and not (lo | hi | int(offset, 16)) % 4096, "map range")
        previous = hi
        if not path or path.startswith("["):
            require(int(ino) == 0 and ("x" not in perms or path == "[vdso]"), "anonymous mapping")
            if "x" in perms:
                executable["linux-vdso.so.1"] = (lo, hi)
            continue
        require(path in expected and path.startswith("/") and int(ino) > 0, f"mapping source {path}")
        ident = (device, int(ino))
        require(seen.setdefault(path, ident) == ident, "split mapping identity")
        if "x" in perms:
            require(path not in executable, "duplicate executable mapping")
            executable[path] = (lo, hi)
    require(expected == executable.keys(), "missing executable mapping")
    require(len(set(seen.values())) == len(seen), "aliased mapping identity")
    # The child's snapshots are computed from /proc/self/maps before it
    # notifies us. They must agree with the observer, even after relocation.
    reported = {}
    for row in stdout.decode("ascii").splitlines():
        if row.startswith("object "):
            _, name, *fields = row.split()
            require(len(fields) == 9 and name not in reported, "duplicate or incomplete object")
            pc, left, right = map(int, fields[-3:])
            require(left <= pc < right, "function outside mapping")
            reported[name] = (left, right)
    require(reported == executable, "child and observer mapping mismatch")


def take(lines, pattern, reason):
    require(lines, "incomplete supervisor log: " + reason)
    match = re.fullmatch(pattern, lines.popleft())
    require(match, reason)
    return match.groups()


def inventory(lines, files, phase):
    seen = {}
    while lines and lines[0].startswith("OS156_FILE "):
        path, digest = take(lines, rf"OS156_FILE {phase} (\S+) ([a-f0-9]{{64}})", "file phase")
        require(path not in seen and files.get(path) == digest, f"file identity {phase} {path}")
        seen[path] = digest
    require(seen == files, f"missing {phase} file")


def content(lines, stream):
    raw = bytearray()
    while lines and lines[0].startswith("OS156_IO " + stream + " "):
        data, = take(lines, rf"OS156_IO {stream} {len(raw)} ((?:[0-9a-f]{{2}}){{1,384}})",
                     f"{stream} offset or encoding")
        raw.extend(bytes.fromhex(data))
    return bytes(raw)


def exec_result(lines, name):
    if name not in EXEC:
        return None
    child, error, proof, size = map(int, take(
        lines, r"OS156_EXEC child=(\d+) errno=(\d+) cloexec_fd=(\d+) bytes=(\d+) eof=1",
        "exec pipe"))
    require(error == EXEC[name], f"{name} exec errno")
    require((proof >= 3 and size == 16) if error else (proof == size == 0),
            f"{name} close-on-exec")
    return child, proof


def expected(name, stdout, stderr, status):
    if name in STATIC:
        require((stdout, stderr, status) == STATIC[name], f"{name} static result")
    elif name == "nolib":
        require(not stdout and stderr == MISSING and status == 127 << 8, "loader rejection")
    else:
        require(not stderr and status == 0, f"{name} stderr or exit")
        require(bool(stdout) == (name not in EXEC), f"{name} stdout presence")


def observation(lines, parent, name, files, linux):
    path = path_for(name)
    digest = files[path]
    take(lines, rf"OS156_CASE case={name} path={re.escape(path)} sha256={digest}",
         f"{name} executable")
    exec_record = exec_result(lines, name)
    live = content(lines, "maps").decode("ascii")
    stdout, stderr = content(lines, "stdout"), content(lines, "stderr")
    if linux and name == "load":
        mappings(live, stdout)
    else:
        require(not live, "unexpected maps")
    child, waited, status, rc, signal = map(int, take(
        lines, rf"OS156_RESULT case={name} child=(\d+) waited=(\d+) status=(\d+) "
               rf"rc=(-?\d+) signal=(\d+) maps_len={len(live)} "
               rf"stdout_len={len(stdout)} stdout_eof=1 stderr_len={len(stderr)} "
               rf"stderr_eof=1 sha256={digest}", f"{name} result, stream length or EOF"))
    require(child == waited > 0 and child != parent, f"{name} wrong child")
    require(exec_record is None or child == exec_record[0], f"{name} exec identity")
    require((rc, signal) == ((-1 if status & 255 else status >> 8), status & 127),
            f"{name} inconsistent status")
    expected(name, stdout, stderr, status)
    # Include the legacy fields for the A/B static controls and kernel checks.
    return dict(case=name, marker="OS153_EMBEDDED", pid=parent, child=child, waited=waited,
                status=status, rc=rc, signal=signal, path=path, sha256=digest,
                proof_fd=exec_record[1] if exec_record else None,
                stdout=stdout, stderr=stderr, stdout_hex=stdout.hex(), stderr_hex=stderr.hex(),
                stdout_eof=1, stderr_eof=1, maps=live)


def verify(serial: str, token: str, case: str, linux: bool, hashes: dict[str, str]) -> dict[str, dict]:
    """Validate one run, returning one record per child for the case-specific oracles."""
    require(re.fullmatch("[0-9a-f]{32}", token), "nonce format")
    require(case == "full" or case in FULL or case in STATIC, "unknown case")
    require(not linux or case == "full", "Aunix case")
    if not linux:
        require(serial.count("OS153_READY") == 1 and
                serial.find("OS156_START ") > serial.index("OS153_READY"), "handshake")
    lines = deque(line for line in serial.splitlines() if "OS156_" in line)
    parent, = take(lines, rf"OS156_START nonce={token} case={case} marker=OS153_EMBEDDED "
                   r"pid=([1-9][0-9]*)", "supervisor start, nonce or marker")
    elapsed, = take(lines, rf"OS156_TIMER nonce={token} sleep_ns=20000000 elapsed_ns=(\d+)",
                    "timer")
    require(int(elapsed) >= 20_000_000, "early wake")
    files = files_for(hashes, linux)
    inventory(lines, files, "before")
    names = FULL if case == "full" else (case,)
    records = {name: observation(lines, int(parent), name, files, linux) for name in names}
    require(len({r["child"] for r in records.values()}) == len(names), "reused child PID")
    inventory(lines, files, "after")
    root_rc = int(case in STATIC and case != "hello")
    take(lines, rf"OS156_END nonce={token} rc={root_rc}", "supervisor end")
    require(not lines, "extra supervisor records")
    return records
