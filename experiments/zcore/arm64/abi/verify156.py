"""Decode the cold boot evidence independently of QEMU launch."""
import math
from pathlib import Path
import re
from profile156 import (ab, legacy, TOOLS, CASES, require, read)
import supervision
import elf_check
import ipc_check


def guests(m, mode, case, token, log):
    files = dict(m["stage"]["guest"])
    files.update({k:v for k,v in m["stage"]["files"].items() if k.startswith("bin/")})
    found = supervision.verify(log,token,case,ab.is_linux(mode),files)
    for name,r in found.items():
        if name in supervision.STATIC:
            if name == "hello":
                legacy.result(r,r)
            else:
                legacy.control(name,r,r)
        elif name not in supervision.EXEC:
            checker = ipc_check if name in ("uds","rights","map","lock","joint","lifetime") else elf_check
            r["details"] = checker.verify(name,token,r["child"],r["stdout"].decode("ascii"),mode)
            if name == "load":
                elf_check.verify_images(m,r,r["details"],mode)
    return found


def validate_batch(batch):
    require(isinstance(batch, dict) and batch.keys() == {"id", "tokens"} and
            isinstance(batch["tokens"], dict) and
            batch["tokens"].keys() == {label for label, _, _ in CASES}, "batch slots")
    values = [batch["id"], *batch["tokens"].values()]
    require(all(isinstance(v, str) and re.fullmatch("[0-9a-f]{32}", v) for v in values)
            and len(set(values)) == len(values), "batch identities")


def timing(r, mode, strict):
    # The old Aunix and A/B diagnostic captures predate observer/digest
    # instrumentation. A full batch always has both measurements.
    def duration(name):
        value = r.get(name)
        require(type(value) in (int, float) and math.isfinite(value) and value > 0,
                "invalid "+name)
        return value

    require(type(r["start"]) is int and type(r["stop"]) is int, "monotonic timestamps")
    end = duration("observer_end") if strict or "observer_end" in r else r["guest"]
    require(end <= r["guest"], "observer after shutdown")
    if not ab.is_linux(mode):
        require(duration("ready") < end, "challenge timing")
    # run.boot starts its monotonic_ns interval *during* setup, before
    # launching QEMU. The interval must still fit every subsequent phase.
    phases = r["handshake"] + r["guest"] + r["cleanup"]
    if strict or "digest_time" in r:
        phases += duration("digest_time")
        require(r["setup"] + phases <= r["elapsed"], "digest timing")
    require(phases * 1e9 <= r["stop"] - r["start"], "monotonic interval")


def service(log):
    """Match systemd's own unit records, without rewriting the guest stream."""
    unit = "os153-native.service"
    # Parallel shutdown can emit systemd's terminal reset and OSC 3008 context
    # end immediately before the first Stopped line. Consume only complete
    # leading VT/OSC controls and intra-line SGR color codes.
    leading = re.compile(
        r"^(?:\x1b(?:\[[0-?]*[ -/]*[@-~]|\]104\x1b\\|\]3008;[0-9A-Za-z=;._-]+\x1b\\|[78]))+")
    records = [(m.start(), re.sub(r"\x1b\[[0-9;]*m", "", leading.sub("", m[0])).strip())
               for m in re.finditer(r"^.*os153-native\.service.*$", log, re.M)]
    require(len(records) == 2 and records[0][1] == f"Starting {unit}..." and
            re.fullmatch(r"\[ *OK *\] Stopped os153-native\.service\.", records[1][1]) and
            records[0][0] < log.find("OS156_START ") < log.find("OS156_END ") <
            records[1][0] < log.find("System Power Off"), "Aunix service")


def one(m,digest,d,label,mode,case,*,batch=None):
    r = legacy.process(m,digest,d,label,mode,case,TOOLS)
    require(r.get("no_monitor") is True, "diagnostic monitor")
    if batch is not None:
        require(r.get("batch_id") == batch["id"], "wrong batch")
        require(r["token"] == batch["tokens"][label], "wrong batch challenge")
    timing(r, mode, batch is not None)
    log = (d/"serial.log").read_bytes().decode("utf-8",errors="replace").replace("\r","")
    if ab.is_linux(mode):
        log = legacy.linux_serial(log)
        legacy.linux(m,log,r,"OS156")
        service(log)
    else:
        require(r["challenge"] == r["token"]+" "+case+"\n","challenge")
    found = guests(m,mode,case,r["token"],log)
    if not ab.is_linux(mode):
        kernel_log = legacy.boot_log(m,d,log)
        if label == "wrong-disk":
            legacy.wrong_disk(found["hello"])
        if case in supervision.STATIC:
            obs = found[case]
            legacy.wake(kernel_log)
            source = Path(m["stage"]["root"])/obs["path"]
            entry = legacy.check_elf(source.read_bytes(),obs["sha256"])
            legacy.termination(kernel_log,obs,obs,entry)
            if m["zcore"]["variant"] != "ab":
                from collections import defaultdict
                from events import execs, static_calls, trace
                spans = defaultdict(list)
                calls = trace(kernel_log,spans)
                static_calls(calls,obs)
                execs(kernel_log,calls,spans,obs,r["token"])
        else:
            from events import check
            legacy.wake(kernel_log.partition("fork: ")[0])
            check(m,kernel_log,found,r["token"])
    print(label,mode,r["pid"]," ".join(found),f'boot={r["elapsed"]:.6f}',flush=True)
    return r


def suite(m,digest,root,name):
    cases = CASES if name == "full" else CASES[:1]
    require(name in ("aunix","full"),"not an acceptance suite")
    meta = read(root/"suite.json")
    batch = None
    if name == "full":
        batch = meta.pop("batch", None)
        validate_batch(batch)
    require(meta == dict(manifest=digest,suite=name,cases=list(map(list,cases)),
                         limits=ab.LIMITS), "wrong suite")
    require({p.name for p in root.iterdir()} == {"suite.json", *(c[0] for c in cases)},
            "missing or extra attempt")
    seen,last = set(),0
    for label,mode,case in cases:
        r = one(m,digest,root/label,label,mode,case,batch=batch)
        last = legacy.distinct(seen,last,r)
