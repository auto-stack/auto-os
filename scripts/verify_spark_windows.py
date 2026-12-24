#!/usr/bin/env python3
"""Run, check and render Spark window cells from an isolated directory (PLAN-110).

One cell is one entry x one window mode on one adopted product commit. The
runner proves the window layer only: a real ELF, a private session, a window
owned by the client's process tree, RQ adoption, exit and reclamation. It
never fills the business column. A cell stays 未验 there unless a product
probe returns its own verdict with evidence. `check` recomputes every
receipt's identity and verdict before trusting it and refuses tampered
versions, duplicate cells, zero execution, exit timeouts and leftover
private listeners. `render` reads the historical OS-105 ledger as read-only
input and prints a difference table beside the current grid.
"""

import argparse
import hashlib
import importlib
import json
import os
import platform
import random
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
import tomllib
from pathlib import Path

FORMAT = "auto-os/spark-window-receipt/1"
NEGATIVE_FORMAT = "auto-os/spark-window-negatives/1"
MODES = ("av-independent", "av-rq", "a2r-independent", "a2r-rq")
STAGES = ("emit", "compile", "load", "launch", "window", "interact", "exit", "cleanup")
VERDICTS = ("pass", "fail", "未验", "不适用")
BUSINESS = ("已验", "失败", "未验")
EXIT_KINDS = ("self", "stopped", "timeout", "none")
FIELDS = ("format", "entry", "mode", "scenario", "version", "platform", "session", "stages", "load",
          "window", "host", "business", "exit", "cleanup", "outcome", "log_sha256", "started_at",
          "finished_at", "identity_sha256")
IDENTITY = ("entry", "mode", "scenario", "version", "platform")
TOOL_NAMES = ("auto", "auto-ui-tool", "emit-aunix-a2r-app")
PACKAGE_KEYS = ("elf_sha256", "source_sha256", "manifest_sha256", "release_sha256")
AArch64 = 183
PACKAGE_TARGET = "spark-arm64-dev"
MIN_DISPLAY = 110
SETTLE_SECONDS = 1.0
KEEP = ("PATH", "LANG", "LC_ALL", "SHELL", "RUSTUP_HOME", "CARGO_HOME")
# Adoption is spoken by the RQ host ("[rqhost] adopt …") or, for an A2R client, by its own render line.
# The AV tool's "accepted request … op=run_ui" line is printed for every window and proves nothing.
ADOPTED = re.compile(r"\[rqhost\] adopt |采纳 rqhost daemon")
HOST_FIRST_FRAME = re.compile(r"\[rqhost\] first frame")
SHA = re.compile(r"[a-f0-9]{64}")
REV = re.compile(r"[a-f0-9]{40}")
SCENES = Path(__file__).resolve().parent / "spark_windows" / "scenes.json"
# Toolchains stay where the user installed them; an isolated HOME has no rustup default.
REAL_HOME = Path.home()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    return digest(Path(path).read_bytes())


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def run(argv, cwd=None, env=None, full=False):
    """Run one child and record it. A non-zero exit is a recorded fact, not an error."""
    t0 = time.monotonic()
    proc = subprocess.run([str(a) for a in argv], cwd=cwd and str(cwd), env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"argv": [str(a) for a in argv], "rc": proc.returncode,
            "elapsed_ms": round((time.monotonic() - t0) * 1000),
            "stdout_tail": proc.stdout if full else proc.stdout[-2000:], "stderr_tail": proc.stderr[-2000:]}


# ------------------------------------------------------------------ host facts

def elf(path):
    """ELF64 little-endian header facts, or None when the file is not an ELF image."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(20)
    except OSError:
        return None
    if len(head) < 20 or head[:4] != b"\x7fELF" or head[4] != 2 or head[5] != 1:
        return None
    return {"class": 64, "machine": int.from_bytes(head[18:20], "little")}


def proc_info(pid):
    info = {"pid": pid, "comm": None, "ppid": None, "exe": None, "state": None, "start": None}
    try:
        with open(f"/proc/{pid}/stat") as handle:
            fields = handle.read().rsplit(") ", 1)[1].split()
        info["state"] = fields[0]
        info["ppid"] = int(fields[1])
        info["start"] = int(fields[19])
        if fields[0] == "Z":
            return info
        with open(f"/proc/{pid}/comm") as handle:
            info["comm"] = handle.read().strip()
        info["exe"] = os.readlink(f"/proc/{pid}/exe")
    except (OSError, IndexError, ValueError):
        return None
    return info


def process_table():
    table = {}
    for name in os.listdir("/proc"):
        if name.isdigit():
            info = proc_info(int(name))
            if info and info["state"] != "Z":
                table[int(name)] = info
    return table


def tree(table, root):
    """Every live pid at or below root, root first. A reaped root yields an empty tree."""
    found, frontier = ({root} if root in table else set()), [root]
    while frontier:
        frontier = [pid for pid, info in table.items() if info["ppid"] in frontier and pid not in found]
        found.update(frontier)
    return sorted(found)


def unix_listeners():
    found = {}
    with open("/proc/net/unix") as handle:
        for line in handle.readlines()[1:]:
            parts = line.rstrip("\n").split(None, 7)
            if len(parts) == 8 and parts[5] == "01":
                found[parts[6]] = parts[7]
    return found


def socket_owners(inodes):
    owners = {inode: set() for inode in inodes}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            fds = os.listdir(f"/proc/{entry.name}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(f"/proc/{entry.name}/fd/{fd}")
            except OSError:
                continue
            inode = target[8:-1] if target.startswith("socket:[") else None
            if inode in owners:
                owners[inode].add(int(entry.name))
    return {inode: sorted(pids) for inode, pids in owners.items()}


def private_listeners(token, runtime):
    """Listeners of this cell: named by its token or created under its runtime directory."""
    unix = {inode: path for inode, path in unix_listeners().items()
            if path and (token in path or path.startswith(str(runtime)))}
    owners = socket_owners(unix)
    return sorted({"inode": inode, "path": path, "pids": sorted(owners[inode])}
                  for inode, path in unix.items())


def unrelated_listeners(token, runtime):
    """Listeners this run does not own: inode -> (address, port) for TCP, inode -> path for Unix."""
    with open("/proc/net/tcp") as handle:
        ipv4 = [line.split() for line in handle.readlines()[1:]]
    with open("/proc/net/tcp6") as handle:
        ipv6 = [line.split() for line in handle.readlines()[1:]]
    return {"unix": {inode: path for inode, path in unix_listeners().items() if path and token not in path},
            "tcp": {parts[9]: (parts[1].rsplit(":", 1)[0], int(parts[1].rsplit(":", 1)[1], 16))
                    for parts in ipv4 + ipv6 if parts[3] == "0A"}}


def listeners_kept(before, after, owned):
    """Whether the cell removed a listener that belonged to someone else.

    Only the owner of a socket can close it, and this cell only ends its own processes. A
    listener that disappeared is therefore this cell's doing only when one of the pids it
    observed held it; anything else was closed by its own owner and is reported separately.
    """
    holders = socket_owners(set(before["unix"]) | set(before["tcp"]))
    missing = [(kind, inode) for kind in ("unix", "tcp") for inode in before[kind] if inode not in after[kind]]
    removed = [{"kind": kind, "address": before[kind][inode], "holders": holders[inode]}
               for kind, inode in missing]
    return (not any(set(item["holders"]) & set(owned) for item in removed),
            [item for item in removed if not set(item["holders"]) & set(owned)])


def windows(display):
    try:
        return xlib_windows(display)
    except ImportError:
        return cli_windows(display)


def xlib_windows(display):
    from Xlib import display as xdisplay

    out = []
    session = xdisplay.Display(display)
    try:
        atom = session.intern_atom("_NET_WM_PID")
        for window in session.screen().root.query_tree().children:
            geometry = window.get_geometry()
            try:
                pid = window.get_full_property(atom, 0)
                owner = int(pid.value[0]) if pid else None
            except Exception:
                owner = None
            try:
                name = window_name(window.get_wm_name())
            except Exception:
                name = ""
            out.append({"id": window.id, "pid": owner, "name": name,
                        "width": geometry.width, "height": geometry.height})
    finally:
        session.close()
    return out


def window_name(raw):
    """python-xlib decodes _NET_WM_NAME as Latin-1; restore the UTF-8 title."""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    try:
        return raw.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return str(raw)


def cli_windows(display):
    env = dict(os.environ, DISPLAY=display)
    listing = subprocess.check_output(["xwininfo", "-root", "-tree"], env=env, text=True)
    out = []
    for match in re.finditer(r'^\s+(0x[0-9a-f]+) "([^"]*)":\s+\([^)]*\)\s+(\d+)x(\d+)', listing, re.M):
        prop = subprocess.run(["xprop", "-id", match[1], "_NET_WM_PID"], env=env, capture_output=True,
                              text=True).stdout
        pid = re.search(r"= (\d+)", prop)
        out.append({"id": int(match[1], 16), "pid": int(pid[1]) if pid else None, "name": match[2],
                    "width": int(match[3]), "height": int(match[4])})
    return out


def free_display():
    for number in range(MIN_DISPLAY, MIN_DISPLAY + 80):
        if not (Path(f"/tmp/.X{number}-lock").exists() or Path(f"/tmp/.X11-unix/X{number}").exists()):
            return f":{number}"
    raise ValueError("no free private display number")


def start_xvfb(log):
    display = free_display()
    number = display[1:]
    proc = subprocess.Popen(["Xvfb", display, "-screen", "0", "1280x800x24", "-nolisten", "tcp"],
                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 5
    while not Path(f"/tmp/.X11-unix/X{number}").exists():
        require(proc.poll() is None and time.monotonic() < deadline, "Xvfb did not start")
        time.sleep(0.05)
    return display, proc


# -------------------------------------------------------------------- sources

def load_scene(entry):
    scenes = json.loads(SCENES.read_bytes())
    require(entry in scenes, f"no scene for {entry}")
    return scenes[entry]


def load_sources(path):
    return json.loads((Path(path) / "SOURCES.json").read_bytes())


def source_identity(sources, name, pac=""):
    """Identity of one exported source. Its pac.at sits at the export root or in the registered subdirectory."""
    record = sources.get(name)
    require(record and REV.fullmatch(record["commit"]) and (Path(record["path"]) / pac / "pac.at").is_file(),
            f"source {name} is not exported in --sources")
    return {"repo": record["repo"], "commit": record["commit"]}


def scene_identity(scene, sources):
    """The product plus every sibling its sources import; a missing sibling is refused before any launch."""
    identity = source_identity(sources, scene["dir"], scene.get("pac", ""))
    for sibling in scene.get("siblings", ()):
        source_identity(sources, sibling)
    return identity


def prepare(args):
    """Export adopted commits with git archive. No build and no checkout is modified."""
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    index = out / "SOURCES.json"
    sources = json.loads(index.read_bytes()) if index.exists() else {}
    for spec in args.repo:
        name, _, where = spec.partition("=")
        repo = Path(where).resolve(strict=True)
        commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--verify",
                                          args.at[name] + "^{commit}"], text=True).strip()
        target, archive = out / name, out / f".{name}.tar"
        if target.exists():
            shutil.rmtree(target)
        target.mkdir()
        with open(archive, "wb") as handle:
            subprocess.run(["git", "-C", str(repo), "archive", commit], stdout=handle, check=True)
        subprocess.run(["tar", "-x", "-f", str(archive), "-C", str(target)], check=True)
        archive.unlink()
        sources[name] = {"repo": repo.name, "commit": commit, "path": str(target)}
        print(f"{name} {repo.name} {commit}")
    index.write_bytes(encode(sources))


# -------------------------------------------------------------------- package

def lock_packages(path):
    """(name, version, source) of every package in a Cargo.lock."""
    with open(path, "rb") as handle:
        return {(p["name"], p["version"], p.get("source", "")) for p in tomllib.load(handle)["package"]}


def package(args):
    """A2R pre-test build: emit, offline relock, compile, strip, finalize and verify."""
    out = Path(args.out).resolve()
    scene, sources = load_scene(args.entry), load_sources(args.sources)
    identity = scene_identity(scene, sources)
    tools = Path(args.tools).resolve()
    emit = tools / "emit-aunix-a2r-app"
    work = out / "work" / f"{args.entry}-{identity['commit'][:12]}"
    if work.exists():
        shutil.rmtree(work)
    # A sidecar crate declares path dependencies relative to its place inside the product tree.
    crate = work / scene["a2r"].get("crate_layout", "crate")
    for needed in scene["a2r"].get("crate_needs", ()):
        shutil.copytree(Path(args.sources).resolve() / scene["dir"] / needed, work / needed)
    project = Path(args.sources).resolve() / scene["a2r"]["project"]
    record = {"format": "auto-os/spark-a2r-package/1", "entry": args.entry, "product": identity,
              "tools": {name: file_sha(tools / name) for name in ("auto-ui-tool", "emit-aunix-a2r-app")},
              "package_target": PACKAGE_TARGET, "build_profile": "dev", "started_at": now()}
    sidecar = scene["a2r"].get("sidecar_lib")
    native_lib_args = []
    seal_in_progress.update(record=record, out=out, entry=args.entry, step="sidecar" if sidecar else "emit")
    t0 = time.monotonic()
    if sidecar:
        sidecar_meta, sidecar_image = build_sidecar_lib(args, scene, sidecar, sources)
        record["sidecar"] = sidecar_meta
        native_lib_args = ["--native-lib", f"{sidecar['install']}={sidecar_image}"]
    seal_in_progress["step"] = "emit"
    record["emit"] = run([emit, "emit", "--project", project, "--app-id", args.entry, "--out-crate", crate,
                          "--workspace", args.workspace, "--package-target", PACKAGE_TARGET,
                          "--emitter", scene["a2r"].get("emitter", "auto"), "--json-out", work / "emit.json",
                          *native_lib_args])
    require(record["emit"]["rc"] == 0, f"emit failed: {record['emit']['stderr_tail']}")
    seal_in_progress["step"] = "compile"
    record["emit_json"] = json.loads((work / "emit.json").read_bytes())
    env = dict(os.environ, CARGO_TARGET_DIR=str(Path(args.target_dir).resolve()), CARGO_INCREMENTAL="0")
    record["relock"] = run(["cargo", "metadata", "--manifest-path", crate / "Cargo.toml", "--offline",
                            "--format-version", "1"], cwd=crate, env=env)
    require(record["relock"]["rc"] == 0, f"offline relock failed: {record['relock']['stderr_tail']}")
    added = lock_packages(crate / "Cargo.lock") - lock_packages(Path(args.workspace) / "Cargo.lock")
    declared = {Path(need).name for need in scene["a2r"].get("crate_needs", ())}
    record["lock_audit"] = {"added": sorted(name for name, _, _ in added),
                            "ok": all(name.startswith(("autonix-", "a2r_biz")) or name in declared
                                      for name, _, _ in added)}
    require(record["lock_audit"]["ok"], f"lockfile changed existing packages: {sorted(added)}")
    bin_name = f"autonix-{args.entry}"
    built = run(["cargo", "build", "--locked", "--offline", "--message-format=json", "--bin", bin_name],
                cwd=crate, env=env, full=True)
    record["compile"] = {key: built[key] for key in ("argv", "rc", "elapsed_ms")}
    record["compile"]["stderr_tail"] = built["stderr_tail"][-6000:]
    messages = [json.loads(line) for line in built["stdout_tail"].split("\n") if line.startswith("{")]
    errors = [msg["message"]["rendered"] for msg in messages
              if msg.get("reason") == "compiler-message" and msg.get("message", {}).get("level") == "error"]
    require(built["rc"] == 0, "compile failed:\n" + "".join(errors)[-3000:] + built["stderr_tail"][-500:])
    exes = [msg["executable"] for msg in messages
            if msg.get("reason") == "compiler-artifact" and msg.get("executable")
            and msg.get("target", {}).get("name") == bin_name]
    require(exes, "no compiler artifact for the bin")
    stripped = work / bin_name
    shutil.copy2(exes[0], stripped)
    record["strip"] = run(["strip", "--strip-debug", stripped])
    require(record["strip"]["rc"] == 0, "strip failed")
    sealed = out / args.entry
    release = out / f"{args.entry}.release.json"
    record["finalize"] = run([emit, "finalize", "--staging", work / "staging", "--app-id", args.entry,
                              "--elf", stripped, "--build-record", crate / "build-record.json",
                              "--release-out", release, "--target-dir", sealed / "pkg",
                              "--package-target", PACKAGE_TARGET, *native_lib_args])
    require(record["finalize"]["rc"] == 0, f"finalize failed: {record['finalize']['stderr_tail']}")
    record["finalize_json"] = json.loads(record["finalize"]["stdout_tail"])
    record["verify"] = verify_package(emit, sealed / "pkg", release)
    require(record["verify"]["rc"] == 0, f"verify failed: {record['verify']['stderr_tail']}")
    elf_path = sealed / "pkg" / "bin" / bin_name
    record.update({
        "pkg": str(sealed / "pkg"), "release": str(release), "release_sha256": file_sha(release),
        "elf_sha256": file_sha(elf_path), "elf_machine": elf(elf_path),
        "source_sha256": record["finalize_json"]["source_sha256"],
        "manifest_sha256": record["finalize_json"]["manifest_sha256"],
        "a2r_lib_rs_sha256": record["emit_json"].get("a2r_lib_rs_sha256"),
        "emitter": record["emit_json"].get("emitter"), "build_profile": "dev",
        "total_ms": round((time.monotonic() - t0) * 1000), "finished_at": now(),
    })
    if sidecar:
        installed = sealed / "pkg" / sidecar["install"]
        require(installed.is_file() and not installed.is_symlink(), f"sealed sidecar library missing: {installed}")
        inst_header = elf(installed)
        require(inst_header and inst_header["machine"] == AArch64, "sealed sidecar library is not an aarch64 ELF")
        inst_sha = file_sha(installed)
        require(inst_sha == record["sidecar"]["sha256"], "sealed sidecar library digest mismatch")
        record["sidecar"]["mode"] = oct(installed.stat().st_mode & 0o777)
    require(record["elf_machine"] and record["elf_machine"]["machine"] == AArch64, "sealed ELF is not aarch64")
    (sealed / "build.json").write_bytes(encode(record))
    print(json.dumps({key: record[key] for key in ("entry", "emitter", "elf_sha256", "source_sha256",
                                                   "manifest_sha256", "total_ms")}, ensure_ascii=False))
    return 0


def build_sidecar_lib(args, scene, sidecar, sources=None):
    """Build the native sidecar library from its explicit adopted source repo before emit/finalize."""
    source_repo = sidecar.get("source_repo") or scene["dir"]
    sidecar_pac = sidecar.get("pac", scene.get("pac", "") if source_repo == scene["dir"] else "")
    if sources is not None:
        sidecar_identity = source_identity(sources, source_repo, sidecar_pac)
        source = Path(sources[source_repo]["path"]).resolve()
    else:
        sidecar_identity = {"repo": source_repo, "commit": None}
        source = Path(args.sources).resolve() / source_repo
    require(source.is_dir(), f"sidecar source directory missing: {source}")
    target_dir = Path(args.out).resolve() / "work" / ("target-" + sidecar["crate"])
    env = dict(os.environ, CARGO_TARGET_DIR=str(target_dir), CARGO_INCREMENTAL="0")
    built = run(["cargo", "build", "--locked", "--offline", "-p", sidecar["crate"]], cwd=source, env=env)
    require(built["rc"] == 0, f"sidecar build failed: {built['stderr_tail'][-1500:]}")
    image = target_dir / "debug" / Path(sidecar["artifact"]).name
    require(image.is_file() and not image.is_symlink(), f"sidecar artifact missing: {image}")
    header = elf(image)
    require(header and header["machine"] == AArch64, "sidecar library is not an aarch64 ELF")
    meta = {"source_repo": source_repo, "source_commit": sidecar_identity["commit"],
            "crate": sidecar["crate"], "install": sidecar["install"], "sha256": file_sha(image),
            "machine": header["machine"], "mode": oct(image.stat().st_mode & 0o777),
            "build": {key: built[key] for key in ("argv", "rc", "elapsed_ms")}}
    return meta, image


def verify_package(emit, pkg, release):
    return run([emit, "verify", "--pkg", pkg, "--release", release, "--package-target", PACKAGE_TARGET])


def load_package(package_dir, entry, identity):
    require(package_dir, "--package is required for a2r modes")
    record = json.loads((Path(package_dir) / entry / "build.json").read_bytes())
    require(record.get("format") == "auto-os/spark-a2r-package/1" and record["entry"] == entry,
            f"no sealed package for {entry}")
    require(record["product"] == identity, "package was sealed from another product commit")
    if record.get("failed"):
        return record
    require(file_sha(record["release"]) == record["release_sha256"], "release identity changed after sealing")
    if record.get("sidecar"):
        lib = Path(record["pkg"]) / record["sidecar"]["install"]
        require(lib.is_file() and file_sha(lib) == record["sidecar"]["sha256"], "sidecar library changed after sealing")
    return record


# ----------------------------------------------------------------------- run

def isolated_env(cell, display, tool, runtime):
    home, tmp = cell / "home", cell / "tmp"
    for path in (home, tmp):
        path.mkdir(parents=True, exist_ok=True)
    os.chmod(runtime, stat.S_IRWXU)
    env = {name: os.environ[name] for name in KEEP if name in os.environ}
    env.setdefault("RUSTUP_HOME", str(REAL_HOME / ".rustup"))
    env.setdefault("CARGO_HOME", str(REAL_HOME / ".cargo"))
    env.update({
        "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"), "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(runtime), "TMPDIR": str(tmp), "DISPLAY": display, "XDG_SESSION_TYPE": "x11",
        "AUTO_UI_ALLOW_XVFB": "1", "AUTO_UI_TOOL_BIN": str(tool),
    })
    env.pop("WAYLAND_DISPLAY", None)
    return env


def start_rqhost(env, tool, token, runtime, log):
    env["AUTO_RQHOST_WELLKNOWN"] = token
    proc = subprocess.Popen([str(tool), "rqhost", "--pipe", token], env=env, stdin=subprocess.DEVNULL,
                            stdout=log, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        found = private_listeners(token, runtime)
        if found:
            return proc, found[0]
        require(proc.poll() is None, f"rqhost exited with {proc.returncode}")
        time.sleep(0.05)
    proc.kill()
    proc.wait()
    raise ValueError("rqhost did not listen")


def client_command(mode, tools, scene, sources, env, pkg=None, release=None):
    window = mode.split("-", 1)[1]
    if mode.startswith("av-"):
        argv = [tools / "auto", "run", "-r", "av", "--av-window", window]
        cwd = Path(sources) / scene["av"]["cwd"]
        env.update({"AUTO_UI_ENGINE": "ace", "AUTO_UI_SCRIPT": scene["av"].get("script", "10:close"),
                    "ICED_BACKEND": "wgpu"})
    else:
        argv = [tools / "emit-aunix-a2r-app", "launch-dev", "--package-target", PACKAGE_TARGET, "--pkg", pkg,
                "--release", release, "--render-mode", window]
        cwd = Path(sources)
    return [str(a) for a in argv], cwd


def observe(client, display, token, runtime, log_path, timeout, hold, probe=None, probe_args=(), owned_roots=None,
            host_log=None):
    """Poll the client tree, its windows and listeners until it ends or has been held long enough.

    In an RQ cell the host compositor owns the window, so its tree counts as the client's own
    and its log carries the adoption and first-frame lines.
    """
    owned_roots = owned_roots or [client.pid]
    started = time.monotonic()
    state = {"first_frame_ms": None, "windows": {}, "processes": {}, "client_pids": set(), "adopted": False,
             "host_first_frame": False, "timed_out": False, "stopped_after_hold": False, "probed": False,
             "probe": None}
    offset, lines = 0, []
    while True:
        elapsed = time.monotonic() - started
        table = process_table()
        pids = tree(table, client.pid)
        if not pids:
            break
        owners = sorted(set(pids).union(*(tree(table, root) for root in owned_roots[1:])))
        for pid in owners:
            if pid in table:
                state["processes"].setdefault(pid, table[pid])
        state["client_pids"].update(pids)
        for window in windows(display):
            if window["pid"] in owners and window["id"] not in state["windows"]:
                state["first_frame_ms"] = state["first_frame_ms"] or round(elapsed * 1000)
                state["windows"][window["id"]] = window
        text = read_from(log_path, offset)
        offset += len(text.encode())
        if host_log is not None:
            host_text = read_from(host_log, 0)
            state["host_first_frame"] = state["host_first_frame"] or bool(HOST_FIRST_FRAME.search(host_text))
            text += host_text
        lines.extend(text.splitlines()[-400:])
        state["adopted"] = state["adopted"] or bool(ADOPTED.search(text))
        if probe is not None and state["first_frame_ms"] is not None and not state["probed"]:
            state["probed"] = True
            try:
                state["probe"] = probe(display, pids, dict(state), *probe_args) or {}
            except Exception as exc:  # a probe failure is a failed business verdict, never a lost cell
                state["probe"] = {"status": "失败", "done": True, "observations": {"error": repr(exc)[:300]}}
        if state["probe"] and state["probe"].get("done"):
            state["stopped_after_hold"] = True
            break
        if state["first_frame_ms"] is not None and elapsed - state["first_frame_ms"] / 1000 > hold:
            state["stopped_after_hold"] = True
            break
        if elapsed > timeout:
            state["timed_out"] = True
            break
        time.sleep(0.1)
    state["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    state["lines"] = lines[-400:]
    return state


def read_from(path, offset):
    """Text of a log from a byte offset, or empty while the file does not exist yet."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            handle.seek(offset)
            return handle.read()
    except OSError:
        return ""


def stop(client, seen=()):
    """End one client tree and reclaim every process the cell ever owned.

    A child whose parent died first is re-parented and leaves the tree, so reclamation
    follows the pids observed during the run, not only the tree as it stands at the end.
    """
    forced = False
    if client.poll() is None:
        try:
            os.killpg(client.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            client.wait(timeout=5)
        except subprocess.TimeoutExpired:
            forced = True
    owned = {pid: info["start"] for pid, info in seen.items()}
    owned.update({pid: None for pid in tree(process_table(), client.pid)})
    table = process_table()
    # A pid seen earlier may since have been reused; only the same process (same start time) is ours.
    owned = {pid: start for pid, start in owned.items()
             if pid in table and (start is None or table[pid]["start"] == start)}
    for pid in owned:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    client.wait()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and any(pid in process_table() for pid in owned):
        time.sleep(0.05)
    table = process_table()
    return {"forced": forced, "reclaimed": len(owned), "leftover_pids": sorted(pid for pid in owned if pid in table),
            "leftover_detail": [table[pid] for pid in owned if pid in table]}


def execute(root, entry, mode, sources, tools, package=None, timeout=120.0, hold=4.0, probe=None,
            probe_args=(), serve=True, endpoint=None, extra_env=()):
    """Run one cell. A cell directory left without a receipt by a failed setup is removed."""
    scene = load_scene(entry)
    commit = source_identity(load_sources(sources), scene["dir"], scene.get("pac", ""))["commit"]
    cell = Path(root).resolve() / f"cell-{entry}-{mode}-{commit[:12]}"
    try:
        return _execute(root, entry, mode, sources, tools, package, timeout, hold, probe, probe_args, serve,
                        endpoint, extra_env)
    except BaseException:
        if cell.is_dir() and not (cell / "receipt.json").exists():
            shutil.rmtree(cell, ignore_errors=True)
        raise


def _execute(root, entry, mode, sources, tools, package=None, timeout=120.0, hold=4.0, probe=None,
             probe_args=(), serve=True, endpoint=None, extra_env=()):
    """Run one cell in a private Xvfb session and return (receipt, cell_dir)."""
    require(mode in MODES, f"unknown mode {mode}")
    require(platform.system() == "Linux" and platform.machine() == "aarch64", "run on a Linux/aarch64 host")
    extra_env = dict(extra_env)
    tools, root = Path(tools).resolve(), Path(root).resolve()
    scene = load_scene(entry)
    identity = scene_identity(scene, load_sources(sources))
    cell = root / f"cell-{entry}-{mode}-{identity['commit'][:12]}"
    require(not cell.exists(), f"cell already exists: {cell}")
    cell.mkdir(parents=True)
    token = f"os110-{os.getpid()}-{random.getrandbits(32):08x}"
    # Unix socket names are limited to 108 bytes, so the runtime dir stays short and private.
    runtime = Path("/tmp") / token
    shutil.rmtree(runtime, ignore_errors=True)
    runtime.mkdir(mode=0o700)
    built = load_package(package, entry, identity) if mode.startswith("a2r-") else None
    # A package whose emit or compile failed is still a cell: its receipt records the failed stage
    # and that nothing was launched, instead of leaving the grid silently incomplete.
    failed = bool(built and built.get("failed"))
    with open(root / "session.log", "a") as session_log:
        display, xvfb = start_xvfb(session_log)
    client = host = None
    state = None
    try:
        env = isolated_env(cell, display, tools / "auto-ui-tool", runtime)
        env.update(extra_env)
        checked = None
        if built is not None and not failed:
            checked = verify_package(tools / "emit-aunix-a2r-app", built["pkg"], built["release"])
            require(checked["rc"] == 0, f"sealed package refused before launch: {checked['stderr_tail']}")
        if mode.endswith("-rq"):
            env["AUTO_RQHOST_WELLKNOWN"] = endpoint or token
        before = unrelated_listeners(token, runtime)
        with open(cell / "client.log", "w") as log:
            argv = []
            if not failed:
                if mode.endswith("-rq") and serve:
                    with open(cell / "rqhost.log", "w") as host_log:
                        host, host_listener = start_rqhost(env, tools / "auto-ui-tool",
                                                           env["AUTO_RQHOST_WELLKNOWN"], runtime, host_log)
                argv, cwd = client_command(mode, tools, scene, sources, env, built and built["pkg"],
                                           built and built["release"])
                env.update(extra_env)
                if probe is not None and "AUTO_UI_SCRIPT" not in extra_env:
                    env.pop("AUTO_UI_SCRIPT", None)
                client = subprocess.Popen(argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=log,
                                          stderr=subprocess.STDOUT, start_new_session=True)
        started_at = now()
        if client is not None:
            owned_roots = [client.pid] + ([host.pid] if host is not None else [])
            state = observe(client, display, token, runtime, cell / "client.log", timeout, hold, probe, probe_args,
                            owned_roots, cell / "rqhost.log" if host is not None else None)
            ended = stop(client, state["processes"])
            kind = "timeout" if state["timed_out"] else "stopped" if state["stopped_after_hold"] else "self"
        else:
            state = {"first_frame_ms": None, "windows": {}, "processes": {}, "client_pids": set(), "adopted": False,
                     "host_first_frame": False, "timed_out": False, "stopped_after_hold": False, "probed": False,
                     "probe": None, "elapsed_ms": 0, "lines": []}
            ended, kind = {"forced": False, "reclaimed": 0, "leftover_pids": [], "leftover_detail": []}, "none"
        if host is not None and host.poll() is None:
            host.terminate()
            try:
                host.wait(timeout=5)
            except subprocess.TimeoutExpired:
                host.kill()
                host.wait()
        # A listener can be bound by a child between two polls; let late binds land before the last scan.
        time.sleep(SETTLE_SECONDS)
        leftover = private_listeners(token, runtime)
        after = unrelated_listeners(token, runtime)
    finally:
        if client is not None:
            stop(client, state["processes"] if state else ())
        if host is not None and host.poll() is None:
            host.kill()
            host.wait()
        xvfb.terminate()
        xvfb.wait(timeout=5)
        shutil.rmtree(runtime, ignore_errors=True)
    (cell / "windows.json").write_bytes(encode(list(state["windows"].values())))
    (cell / "client-tail.log").write_bytes(("\n".join(state["lines"]) + "\n").encode())
    expected = None if failed else load_expectation(tools, built)
    seen = [image_of(item) for item in state["processes"].values()]
    window_pids = {window["pid"] for window in state["windows"].values()}
    load = {"clients": [item for item in seen if item["pid"] in state["client_pids"] and item["sha256"] == expected],
            "owners": [item for item in seen if item["pid"] in window_pids],
            "expected_client_sha256": expected,
            # An RQ host compositor owns the window; otherwise the client image owns it.
            "expected_owner_sha256": owner_expectation(tools, expected) if mode.endswith("-rq") else expected,
            "package_verify": checked,
            "package_failure": built.get("detail") if failed else None}
    adopted = bool(state["adopted"])
    sealed = bool(built) and not failed
    stages = {"emit": ("pass" if built.get("failed_step") != "emit" else "fail") if failed else
                   "pass" if sealed else "不适用",
              "compile": "pass" if sealed else "fail" if failed else "不适用", "interact": "未验"}
    kept, closed_by_others = listeners_kept(before, after, state["processes"])
    facts = {
        "load": good_image(load["clients"], expected) and good_image(load["owners"], load["expected_owner_sha256"])
                and (built is None or all(item["exe"].startswith(str(built["pkg"])) for item in load["clients"])),
        "launch": bool(state["windows"]) and (not mode.endswith("-rq") or (host is not None and adopted)),
        "window": state["first_frame_ms"] is not None,
        "exit": client is not None and not ended["forced"] and (
            (kind == "self" and client.returncode == 0) or (kind == "stopped" and client.returncode in (0, -15))),
        "cleanup": not ended["leftover_pids"] and not leftover and kept
                   and (host is None or host.poll() is not None),
    }
    stages.update({name: "pass" if ok else "fail" for name, ok in facts.items()})
    verdict = state["probe"] or {}
    observed = verdict.get("observations")
    business = {"status": verdict.get("status", "未验") if observed else "未验", "evidence": None}
    receipt = {
        "format": FORMAT, "entry": entry, "mode": mode, "scenario": scene["scenario"],
        "version": {"product": identity, "tools": {name: file_sha(tools / name) for name in TOOL_NAMES},
                    "package": {key: built[key] for key in PACKAGE_KEYS} if sealed else None},
        "platform": {"host": "Spark", "isa": platform.machine(), "protocol": "X11", "kernel": platform.release()},
        "session": {"display": display, "xvfb_pid": xvfb.pid, "token": token, "isolated": True,
                    "env": dict(sorted(extra_env.items()))},
        "stages": stages, "load": load,
        "window": {"first_frame_ms": state["first_frame_ms"],
                   "owned": sorted(state["windows"].values(), key=lambda item: item["id"])},
        "host": None if not mode.endswith("-rq") else {
            "pid": host.pid if host else None, "served": bool(host), "adopted": adopted,
            "first_frame": bool(state["host_first_frame"]), "listener": host_listener if host else None},
        "business": business,
        "exit": {"kind": kind, "rc": client.returncode if client is not None else None,
                 "timed_out": state["timed_out"], "forced": ended["forced"], "elapsed_ms": state["elapsed_ms"]},
        "cleanup": {"leftover_pids": ended["leftover_pids"], "leftover_detail": ended["leftover_detail"],
                    "reclaimed": ended["reclaimed"], "leftover_listeners": leftover,
                    "unrelated_kept": kept, "closed_by_their_owners": closed_by_others},
        "outcome": "fail", "log_sha256": file_sha(cell / "client.log"), "started_at": started_at,
        "finished_at": now(),
    }
    if business["status"] in ("已验", "失败"):
        business["evidence"] = {"run": identity_digest(receipt), "probe": probe.__name__,
                                "observations": observed}
        stages["interact"] = "pass" if business["status"] == "已验" else "fail"
    receipt["identity_sha256"] = identity_digest(receipt)
    receipt["outcome"] = outcome_of(receipt)
    (cell / "receipt.json").write_bytes(encode(receipt))
    return receipt, cell


def load_expectation(tools, built):
    """The image a window owner must have loaded: the sealed ELF, or the AV tool that hosts the app."""
    return built["elf_sha256"] if built else file_sha(Path(tools) / "auto-ui-tool")


def owner_expectation(tools, expected):
    """The image that owns an RQ window: the compositor the runner started from --tools."""
    return file_sha(Path(tools) / "auto-ui-tool")


def image_of(item):
    """The ELF a live process runs: its machine and content digest."""
    return {"pid": item["pid"], "exe": item["exe"], "machine": (elf(item["exe"]) or {}).get("machine"),
            "sha256": file_sha(item["exe"]) if item["exe"] and Path(item["exe"]).is_file() else None}


def good_image(items, expected):
    return bool(items) and all(item["machine"] == AArch64 and item["sha256"] == expected for item in items)


def identity_digest(receipt):
    return digest(encode({key: receipt[key] for key in IDENTITY}))


def outcome_of(receipt):
    stages = receipt["stages"]
    return "pass" if all(stages[name] == "pass" for name in ("load", "launch", "window", "exit", "cleanup")) else "fail"


def probe_function(name):
    if not name:
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    module = importlib.import_module("spark_window_probes")
    require(hasattr(module, name), f"unknown probe {name}")
    return getattr(module, name)


def run_cell(args):
    receipt, cell = execute(args.root, args.entry, args.mode, args.sources, args.tools, args.package, args.timeout,
                            args.hold, probe_function(args.probe), tuple(args.probe_arg),
                            extra_env=dict(spec.split("=", 1) for spec in args.env))
    print(json.dumps({"cell": str(cell), "outcome": receipt["outcome"], "stages": receipt["stages"],
                      "exit": receipt["exit"], "business": receipt["business"]["status"]}, ensure_ascii=False))
    return 0 if receipt["outcome"] == "pass" else 1


# --------------------------------------------------------------------- check

def check_receipt(receipt):
    """Recompute the verdict from the recorded facts; a stored pass is never trusted alone."""
    require(receipt.get("format") == FORMAT, "unknown receipt format")
    require(set(receipt) == set(FIELDS), f"unexpected receipt fields: {sorted(set(receipt) ^ set(FIELDS))}")
    require(receipt.get("identity_sha256") == identity_digest(receipt), "tampered receipt identity")
    require(receipt["mode"] in MODES, "unknown mode")
    require(receipt["scenario"], "missing scenario")
    require(REV.fullmatch(receipt["version"]["product"]["commit"]), "product commit must be a full revision")
    for name, sha in receipt["version"]["tools"].items():
        require(SHA.fullmatch(sha), f"tool {name} digest is not a SHA-256")
    package = receipt["version"]["package"]
    a2r = receipt["mode"].startswith("a2r-")
    require(package is None or all(SHA.fullmatch(package[key]) for key in PACKAGE_KEYS), "bad package identity")
    require(receipt["platform"]["isa"] == "aarch64", "receipt is not an aarch64 record")
    session = receipt["session"]
    require(session["isolated"] is True and int(session["display"][1:]) >= MIN_DISPLAY,
            "cell did not use a private display")
    stages, owned = receipt["stages"], receipt["window"]["owned"]
    require(sorted(stages) == sorted(STAGES) and all(value in VERDICTS for value in stages.values()),
            "stages must cover exactly the window-layer stages")
    owners, load, exits, cleanup, host = (receipt["load"]["owners"], receipt["load"], receipt["exit"],
                                          receipt["cleanup"], receipt["host"])
    client_sha, owner_sha = load["expected_client_sha256"], load["expected_owner_sha256"]
    facts = {
        "load": good_image(load["clients"], client_sha) and good_image(owners, owner_sha)
                and (package is None or client_sha == package["elf_sha256"])
                and (receipt["mode"].endswith("-rq") or owner_sha == client_sha),
        "launch": bool(owned) and (not receipt["mode"].endswith("-rq") or host["served"]),
        "window": receipt["window"]["first_frame_ms"] is not None and bool(owned)
                  and all(w["pid"] in {item["pid"] for item in owners} for w in owned),
        "exit": exits["kind"] in EXIT_KINDS and not exits["timed_out"] and not exits["forced"]
                and ((exits["kind"] == "self" and exits["rc"] == 0) or
                     (exits["kind"] == "stopped" and exits["rc"] in (0, -15))),
        "cleanup": not cleanup["leftover_pids"] and not cleanup["leftover_listeners"] and cleanup["unrelated_kept"],
    }
    for name, ok in facts.items():
        require(ok or stages[name] == "fail", f"{name} is recorded as pass without its facts")
    if receipt["mode"].endswith("-rq"):
        require(host is not None, "an RQ cell needs a host record")
        require(host["adopted"] or stages["launch"] == "fail", "RQ cell passed launch without adoption")
        require(host["served"] or stages["launch"] == "fail", "RQ cell passed launch without a serving host")
    else:
        require(host is None, "an independent cell must not record an RQ host")
    # An AV cell has nothing to seal. An A2R cell either carries a sealed package with both
    # pre-launch stages passed, or records the stage that failed and launched nothing.
    if not a2r:
        require(package is None and stages["emit"] == "不适用" and stages["compile"] == "不适用",
                "an AV cell must not carry a package or pass emit and compile")
    elif package is not None:
        require(stages["emit"] == "pass" and stages["compile"] == "pass", "sealed package with a failed seal stage")
    else:
        require("fail" in (stages["emit"], stages["compile"]) and not owned and exits["kind"] == "none",
                "an A2R cell without a sealed package must record the failed stage and no launch")
    business = receipt["business"]
    require(business["status"] in BUSINESS, "unknown business status")
    evidence = business["evidence"]
    if business["status"] == "已验":
        require(isinstance(evidence, dict) and evidence.get("run") == receipt["identity_sha256"]
                and evidence.get("probe") and evidence.get("observations"), "已验 business needs its own evidence")
    if business["status"] == "失败":
        require(stages["interact"] == "fail", "a failed business verdict cannot pass interact")
    require(stages["interact"] == ("pass" if business["status"] == "已验" else
                                   "fail" if business["status"] == "失败" else "未验"),
            "interact stage disagrees with the business column")
    require(receipt["outcome"] == outcome_of(receipt), "outcome disagrees with the stages")
    require(receipt["outcome"] == "fail" or exits["elapsed_ms"] > 0, "zero execution cannot pass")
    return receipt


def check(args):
    """Every receipt under one root, with the cross-cell rules."""
    paths = sorted(Path(args.root).resolve().glob("cell-*/receipt.json"))
    require(paths, "no receipts: zero execution cannot be delivered")
    tools, seen, receipts = {}, {}, []
    for path in paths:
        receipt = check_receipt(json.loads(path.read_bytes()))
        for name, sha in receipt["version"]["tools"].items():
            require(tools.setdefault(name, sha) == sha, f"tool {name} changed inside one run root")
        key = (receipt["entry"], receipt["mode"], receipt["version"]["product"]["commit"])
        require(key not in seen, f"duplicate cell {key}")
        seen[key] = receipt
        receipts.append(receipt)
    return receipts


def check_main(args):
    receipts = check(args)
    passed = sum(item["outcome"] == "pass" for item in receipts)
    print(json.dumps({"receipts": len(receipts), "pass": passed, "fail": len(receipts) - passed,
                      "business": {item["entry"]: item["business"]["status"] for item in receipts
                                   if item["business"]["status"] != "未验"}}, ensure_ascii=False))
    return 0 if passed == len(receipts) else 1


# -------------------------------------------------------------------- render

def old_rows(ledger, entry, mode):
    backend, window = mode.split("-")
    return sorted((row["scenario"], row["status"], row["adopted"][:12]) for row in ledger.get("rows", [])
                  if row.get("entry") == entry and row.get("backend") == backend and row.get("window") == window)


def render(args):
    root = Path(args.root).resolve()
    receipts = {(item["entry"], item["mode"]): item for item in check(args)}
    entries = list(json.loads(SCENES.read_bytes()))
    ledger = json.loads(Path(args.ledger).resolve(strict=True).read_bytes()) if args.ledger else {"rows": []}
    grid = ["| 入口 | 模式 | 产品提交 | 首帧（毫秒） | 退出 | 窗口 | 宿主采纳 | 业务 | 窗口层 |",
            "|---|---|---|---|---|---|---|---|---|"]
    for entry in entries:
        for mode in MODES:
            item = receipts.get((entry, mode))
            if item is None:
                grid.append(f"| `{entry}` | {mode} | — | — | — | — | — | — | 未执行 |")
                continue
            grid.append(
                f"| `{entry}` | {mode} | `{item['version']['product']['commit'][:12]}` "
                f"| {item['window']['first_frame_ms']} | {item['exit']['kind']} rc={item['exit']['rc']} "
                f"| {len(item['window']['owned'])} "
                f"| {'—' if item['host'] is None else item['host']['adopted']} | {item['business']['status']} "
                f"| **{item['outcome']}** |")
    diff = ["| 入口 | 模式 | OS-105 台账（场景 · 结论 · 采用提交） | OS-110 窗口层 | OS-110 业务 |",
            "|---|---|---|---|---|"]
    for entry in entries:
        for mode in MODES:
            rows = old_rows(ledger, entry, mode)
            item = receipts.get((entry, mode))
            diff.append(
                f"| `{entry}` | {mode} | {'；'.join(f'{s} · {st} · `{a}`' for s, st, a in rows) or '无行'} "
                f"| {item['outcome'] if item else '未执行'} | {item['business']['status'] if item else '—'} |")
    return ["# Spark 首发窗口层 · OS-110", "",
            f"运行根 `{root}`。回执 {len(receipts)} 份。业务列只来自产品探针，窗口层结果不填充业务列。", "",
            "## 五款四模式", ""] + grid + ["", "## 与 OS-105 台账的差异", "",
            "台账为只读输入，绑定其 `os_revision` 与当时的 pin；本表只并列结论，不改写历史。", ""] + diff


def render_main(args):
    print("\n".join(render(args)))


# ----------------------------------------------------------------- negatives

def copy_package(built, target):
    shutil.copytree(built["pkg"], target)
    return target, Path(built["release"])


def patch_identity(pkg, release_path, target_dir, **changes):
    """Write a self-consistent identity that still disagrees with the sealed ELF."""
    manifest = json.loads((pkg / "package-manifest.json").read_bytes())
    release = json.loads(release_path.read_bytes())
    manifest.update(changes)
    release.update(changes)
    raw = (json.dumps(manifest, indent=2) + "\n").encode()
    (pkg / "package-manifest.json").write_bytes(raw)
    release["manifest_sha256"] = digest(raw)
    release_out = target_dir / release_path.name
    release_out.write_bytes(encode(release))
    return release_out


def negatives(args):
    """Rejection controls on real sealed material and a real session."""
    root, tools = Path(args.root).resolve(), Path(args.tools).resolve()
    scene = load_scene(args.entry)
    sources = load_sources(args.sources)
    identity = scene_identity(scene, sources)
    built = load_package(args.package, args.entry, identity)
    emit = tools / "emit-aunix-a2r-app"
    out = root / f"negatives-{args.entry}-{identity['commit'][:12]}"
    require(not out.exists(), f"negatives already recorded: {out}")
    out.mkdir(parents=True)
    controls = []

    def refuse(name, expectation, action):
        result = action()
        observed = {"rc": result.get("rc"), "detail": (result.get("stderr_tail") or result.get("reason") or "")[-600:]}
        controls.append({"name": name, "expect": expectation, "observed": observed,
                         "refused": result["rc"] != 0 if "rc" in result else result["refused"]})
        return result

    refuse("wrong-release", "launch-dev refuses a release of another app", lambda: run(
        [emit, "launch-dev", "--package-target", PACKAGE_TARGET, "--pkg", built["pkg"],
         "--release", Path(args.other_release).resolve(strict=True), "--render-mode", "independent"]))
    arch, release = copy_package(built, out / "wrong-arch")
    refuse("wrong-arch", "verify refuses a self-consistent x86_64 identity over an aarch64 ELF", lambda: verify_package(
        emit, arch, patch_identity(arch, Path(built["release"]), out, arch="x86_64", abi="x86_64-unknown-linux-gnu")))
    stale, release = copy_package(built, out / "stale-elf")
    with open(stale / "bin" / f"autonix-{args.entry}", "ab") as handle:
        handle.write(b"\0")
    refuse("stale-elf", "verify refuses an ELF changed after sealing",
           lambda: verify_package(emit, stale, release))
    decoy = socket_decoy(decoy_path := Path("/tmp") / f"os110-decoy-{random.getrandbits(32):08x}.sock")
    receipt, _ = execute(out, args.entry, "av-rq", args.sources, tools, None, args.timeout, args.hold,
                         serve=False, endpoint=f"os110-absent-{random.getrandbits(32):08x}")
    decoy_alive = decoy.poll() is None
    decoy.kill()
    decoy.wait()
    decoy_path.unlink(missing_ok=True)
    controls.append({"name": "wrong-rq-endpoint", "expect": "no host at the endpoint: cell fails, decoy listener kept",
                     "observed": {"outcome": receipt["outcome"], "adopted": receipt["host"]["adopted"],
                                  "unrelated_kept": receipt["cleanup"]["unrelated_kept"], "decoy_alive": decoy_alive},
                     "refused": receipt["outcome"] == "fail" and not receipt["host"]["adopted"] and decoy_alive
                     and receipt["cleanup"]["unrelated_kept"]})
    source = next((path for path in sorted(Path(args.root).resolve().glob("cell-*/receipt.json"))
                   if json.loads(path.read_bytes())["outcome"] == "pass"), None)
    forged = json.loads(source.read_bytes()) if source else json.loads(json.dumps(receipt))
    forged["business"] = {"status": "已验", "evidence": None}
    try:
        check_receipt(forged)
        result = {"refused": False}
    except ValueError as exc:
        result = {"refused": True, "reason": str(exc)}
    controls.append({"name": "first-frame-only", "expect": "a window-only receipt cannot claim 已验 business",
                     "observed": result, "refused": result["refused"]})
    record = {"format": NEGATIVE_FORMAT, "entry": args.entry, "product": identity,
              "package": {key: built[key] for key in PACKAGE_KEYS}, "controls": controls}
    (out / "negatives.json").write_bytes(encode(record))
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0 if all(item["refused"] for item in controls) else 1


def socket_decoy(path):
    """An unrelated listener that no cell owns and none may remove."""
    return subprocess.Popen([sys.executable, "-c",
                             "import socket,time,sys;s=socket.socket(socket.AF_UNIX);s.bind(sys.argv[1]);"
                             "s.listen(1);time.sleep(600)", str(path)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    run_parser = commands.add_parser("run", help="one entry x one mode in a private session")
    check_parser = commands.add_parser("check", help="recompute and validate every receipt under --root")
    render_parser = commands.add_parser("render", help="Markdown grid and difference table")
    negative_parser = commands.add_parser("negatives", help="rejection controls on real material")
    package_parser = commands.add_parser("package", help="A2R emit, compile, strip, finalize, verify (pre-test build)")
    prep_parser = commands.add_parser("prepare", help="export adopted commits with git archive")
    for item in (run_parser, check_parser, render_parser, negative_parser):
        item.add_argument("--root", type=Path, required=True)
    for item in (run_parser, negative_parser, package_parser):
        item.add_argument("--sources", type=Path, required=True)
        item.add_argument("--tools", type=Path, required=True)
    for item in (run_parser, negative_parser, package_parser):
        item.add_argument("--package", type=Path, help="directory written by `package`")
    for item in (run_parser, negative_parser, package_parser):
        item.add_argument("--entry", required=True)
    run_parser.add_argument("--mode", required=True)
    run_parser.add_argument("--timeout", type=float, default=120.0)
    run_parser.add_argument("--hold", type=float, default=4.0)
    run_parser.add_argument("--probe", help="probe name from scripts/spark_window_probes.py")
    run_parser.add_argument("--probe-arg", action="append", default=[])
    run_parser.add_argument("--env", action="append", default=[], help="KEY=VALUE recorded with the cell")
    render_parser.add_argument("--ledger", type=Path)
    negative_parser.add_argument("--timeout", type=float, default=60.0)
    negative_parser.add_argument("--hold", type=float, default=2.0)
    negative_parser.add_argument("--other-release", required=True)
    package_parser.add_argument("--workspace", type=Path, required=True)
    package_parser.add_argument("--target-dir", type=Path, required=True)
    package_parser.add_argument("--out", type=Path, required=True)
    prep_parser.add_argument("--repo", action="append", required=True, help="name=path")
    prep_parser.add_argument("--at", action="append", required=True, help="name=revision")
    prep_parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        args.at = dict(spec.split("=", 1) for spec in args.at)
    table = {"run": run_cell, "check": check_main, "render": render_main, "negatives": negatives,
             "package": package, "prepare": prepare}
    try:
        return table[args.command](args)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.CalledProcessError) as exc:
        record_failed_seal(exc)
        print(f"verify_spark_windows rejected: {exc}", file=sys.stderr)
        return 1


# The seal in progress, so a failed `package` still leaves its entry, step and error behind.
seal_in_progress = {}


def record_failed_seal(exc):
    if not seal_in_progress.get("record"):
        return
    record, out, entry = (seal_in_progress[key] for key in ("record", "out", "entry"))
    record.update({"failed": True, "failed_step": seal_in_progress["step"], "detail": str(exc)[-3000:],
                   "finished_at": now()})
    (out / entry).mkdir(parents=True, exist_ok=True)
    (out / entry / "build.json").write_bytes(encode(record))


if __name__ == "__main__":
    sys.exit(main())
