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
            checker = ipc_check if name in ("uds","rights","map","lock","joint") else elf_check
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
    if strict or "digest_time" in r:
        phases = sum(r[k] for k in ("setup", "handshake", "guest", "cleanup"))
        require(phases + duration("digest_time") <= r["elapsed"], "digest timing")


def static_calls(log, obs):
    """The standalone static controls have one child and one kernel thread."""
    from events import trace
    pid = obs["child"]
    calls = trace(log)
    require(set(calls) == {pid} and len({row[3] for row in calls[pid]}) == 1,
            "static syscall actor")
    child = [(nr, args, result) for nr, args, result, _ in calls[pid]]
    execs = [i for i, (nr, _, _) in enumerate(child) if nr == 221]
    require(len(execs) == 1 and child[execs[0]][2] == "Ok(0)" and
            all(nr in (24, 25, 57) for nr, _, _ in child[:execs[0]]), "static exec syscall")
    program = child[execs[0]+1:]
    writes = [(1, len(obs["stdout"]))]
    if obs["stderr"]:
        writes.append((2, len(obs["stderr"])))
    require([(nr, args[0], args[2], result) for nr, args, result in program[:len(writes)]] ==
            [(64, fd, size, f"Ok({size})") for fd, size in writes], "static write syscall")
    # UDF traps without an exit call. The exit7 fixture uses exit. Both
    # exit paths report ENOSYS after marking the process dead.
    # legacy.termination checks the actual exit and wait.
    tail = [(nr, args[0], result) for nr, args, result in program[len(writes):]]
    expected = [] if obs["signal"] else [
        (93 if obs["case"] == "exit7" else 94, obs["rc"], "Err(ENOSYS)")]
    require(tail == expected, "static exit syscall")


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
                static_calls(kernel_log,obs)
        else:
            from events import check
            legacy.wake(kernel_log.partition("fork: ")[0])
            check(m,kernel_log,found)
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
