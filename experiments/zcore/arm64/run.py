"""One private QEMU per boot. All preparation is explicit and outside this runner."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import struct
import subprocess as sp
import sys
import time

from common import (is_linux, budget, logs, framed, split_uart, HERE, TOOLS, IMG, QEMU, QEMU_SHA, IMG_SHA, CASES,
                    TCG_CASES, LIMITS, env, fresh, sha, require, read, write, scope, command, media)
import check

sys.path.insert(0, str(HERE.parents[2] / "scripts"))
from probe_arm64_guest import QMP, connect, remaining


class Monitor(QMP):
    def ask(self, name, **args):
        if not args and name not in ("query-gic-capabilities",):
            return self.command(name)
        token = secrets.token_hex(8)
        msg = dict(execute=name, id=token)
        if args:
            msg["arguments"] = args
        self.record.append(msg)
        import json
        self.sock.settimeout(remaining(self.deadline))
        self.sock.sendall(json.dumps(msg).encode() + b"\r\n")
        reply = self.read()
        while "event" in reply:
            reply = self.read()
        require(reply.get("id") == token and "return" in reply, f"{name}: {reply}")
        return reply["return"]

    def start(self, r):
        require("QMP" in self.read(), "greeting")
        self.command("qmp_capabilities")
        self.command("query-name")
        self.command("query-kvm")
        self.command("query-status")
        self.ask("query-gic-capabilities")
        check.qmp(r, paused=True)
        self.command("cont")
        self.command("query-status")
        check.qmp(r)


def copy_media(m, d, r, tools=TOOLS):
    for name, src in media(m, r["label"], r["mode"]).items():
        target = d / name
        shutil.copyfile(src["path"], target)
        target.chmod(0o400)
        require(sha(target) == src["sha256"], name)
        r["copies"][name] = target.stat().st_ino
    if is_linux(r["mode"]):
        base = Path(m["aunix"]["bundle"]) / "root.raw"
        r["base_before"] = sha(base)
        require(r["base_before"] == m["aunix"]["sha256"]["root.raw"], "changed Aunix base")
        sp.run([tools / "usr/bin/qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw", "-b", base, "layer.qcow2"],
               cwd=d, env=env(tools), check=True)
        import json
        r["overlay"] = json.loads(sp.check_output(
            [tools / "usr/bin/qemu-img", "info", "--output=json", "-f", "qcow2", "layer.qcow2"], cwd=d, env=env(tools)))
        r["copies"]["layer.qcow2"] = (d / "layer.qcow2").stat().st_ino


def wait_guest(proc, d, r, mon):
    start = time.monotonic()
    deadline = start + budget(r["mode"])
    if not is_linux(r["mode"]):
        while proc.poll() is None:
            if b"OS153_READY" in (d / r["console"]).read_bytes():
                r["ready"] = time.monotonic() - start
                r["challenge"] = r["token"] + " " + r["case"] + "\n"
                for ch in r["challenge"].encode():
                    proc.stdin.write(bytes([ch]))
                    proc.stdin.flush()
                    time.sleep(.002)
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(.02)
    try:
        if r.get("no_monitor"):
            # Read only the passive serial capture. The guest initiates its own
            # shutdown. Keep the same deadline for the entire guest phase.
            with (d / r["console"]).open("rb") as capture:
                suffix = b""
                while True:
                    data = suffix + capture.read()
                    if b"OS156_END " in data:
                        r["observer_end"] = time.monotonic() - start
                        break
                    if proc.poll() is not None:
                        break
                    suffix = data[-10:]
                    time.sleep(min(0.01, remaining(deadline)))
        proc.wait(timeout=remaining(deadline))
    except (sp.TimeoutExpired, TimeoutError):
        r["timeout"] = True
        if not r.get("no_monitor", False):
            mon.deadline = time.monotonic() + 1
            mon.ask("human-monitor-command", **{"command-line": "info registers"})
        raise


def boot(m, d, label, mode, case, manifest_sha, tools=TOOLS, *, batch=None):
    start = time.monotonic()
    token = secrets.token_hex(16) if batch is None else batch["tokens"][label]
    argv = command(m, mode, token, tools)
    r = dict(token=token, label=label, mode=mode, case=case, argv=argv, limits=LIMITS,
             manifest=manifest_sha, uid=os.getuid(), qmp=[], copies={}, start=time.monotonic_ns())
    if m.get("plan") == 156:
        r["no_monitor"] = True
        if batch is not None:
            r["batch_id"] = batch["id"]
    r["console"] = "serial.raw" if framed(m, mode) else "serial.log"
    proc = None
    try:
        copy_media(m, d, r, tools)
        r["setup"] = time.monotonic() - start
        launched = time.monotonic()
        with (d / r["console"]).open("xb") as serial, (d / "qemu.log").open("xb") as log, \
                socket.socket(socket.AF_UNIX) as sock:
            proc = sp.Popen(argv, cwd=d, stdin=sp.PIPE, stdout=serial, stderr=log,
                            env=dict(env(tools), HOME=str(d), TMPDIR=str(d)), start_new_session=True)
            r["pid"] = proc.pid
            deadline = launched + LIMITS["qmp"]
            connect(sock, d / "qmp.sock", proc, deadline)
            r["peer"] = list(struct.unpack("iII", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)))
            child = Path("/proc") / str(proc.pid)
            r["actual_argv"] = [os.fsdecode(v) for v in (child / "cmdline").read_bytes().split(b"\0")[:-1]]
            r["exe"] = str((child / "exe").resolve(strict=True))
            r["exe_sha"] = sha(child / "exe")
            r["cwd"] = str((child / "cwd").resolve(strict=True))
            require(r["exe"] == argv[0] and r["exe_sha"] == QEMU_SHA and r["actual_argv"] == argv
                    and r["cwd"] == str(d), "wrong process")
            mon = Monitor(sock, deadline, r["qmp"])
            mon.start(r)
            r["handshake"] = time.monotonic() - launched
            try:
                wait_guest(proc, d, r, mon)
            finally:
                r["guest"] = time.monotonic() - launched - r["handshake"]
    except Exception as exc:
        r["error"] = repr(exc)
        raise
    finally:
        cleanup = time.monotonic()
        if proc:
            if proc.poll() is None:
                r["terminated"] = True
                proc.terminate()
                try:
                    proc.wait(timeout=LIMITS["cleanup"])
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            proc.stdin.close()
            r["returncode"] = proc.returncode
        r["cleanup"] = time.monotonic() - cleanup
        digest_start = time.monotonic()
        if is_linux(mode):
            r["base_after"] = sha(Path(m["aunix"]["bundle"]) / "root.raw")
        if framed(m, mode) and (d / "serial.raw").is_file():
            try:
                uart, debug = split_uart((d / "serial.raw").read_bytes())
                (d / "serial.log").write_bytes(uart)
                (d / "kernel.log").write_bytes(debug)
            except ValueError as exc:
                r["error"] = str(exc)
        r["logs"] = {n: sha(d / n) for n in logs(m, mode) if (d / n).exists()}
        r["digest_time"] = time.monotonic() - digest_start
        r["stop"] = time.monotonic_ns()
        r["elapsed"] = time.monotonic() - start
        write(d / "process.json", r)
        print(label, r.get("pid"), r.get("returncode"), r.get("error", ""), r["elapsed"], flush=True)


def main():
    scope()
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--suite", required=True,
                        choices=("native", "aunix", "upstream", "diagnose", "tcg", "aunix-tcg"))
    parser.add_argument("--only", choices=[c[0] for c in CASES])
    args = parser.parse_args()
    require(args.suite != "diagnose" or args.only, "missing --only")
    require(not args.only or args.suite in ("diagnose", "tcg"), "only for diagnostics")
    digest = sha(args.manifest)
    m = read(args.manifest)
    require(sha(QEMU) == QEMU_SHA and sha(IMG) == IMG_SHA, "QEMU")
    check.inputs(m)
    cases = {"aunix-tcg": [("linux-diag", "aunix-tcg", "hello")],
             "tcg": [c for c in TCG_CASES if not args.only or c[0] == args.only],
             "native": CASES, "aunix": CASES[:1], "upstream": CASES[1:3],
             "diagnose": [c for c in CASES if c[0] == args.only]}[args.suite]
    require(cases, "unknown case")
    if args.suite == "native":
        require({"aunix", "zcore"} <= set(m), "incomplete matrix inputs")
    if args.suite == "upstream":
        require(m["zcore"]["variant"] == "vanilla", "requires pristine upstream")
    out = fresh(args.out)
    write(out / "suite.json", dict(manifest=digest, suite=args.suite, cases=cases, limits=LIMITS))
    failures = []
    for label, mode, case in cases:
        d = fresh(out / label)
        try:
            boot(m, d, label, mode, case, digest)
            if args.suite in ("native", "aunix", "aunix-tcg"):
                check.one(m, digest, d, label, mode, case)
        except Exception as exc:
            failures.append((label, repr(exc)))
            print(failures[-1], flush=True)
            if args.suite != "upstream":
                raise
    require(not failures, str(failures))


if __name__ == "__main__":
    main()
