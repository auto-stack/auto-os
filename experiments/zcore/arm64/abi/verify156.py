"""Decode the cold boot evidence independently of QEMU launch."""
import time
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


def one(m,digest,d,label,mode,case):
    r = legacy.process(m,digest,d,label,mode,case,TOOLS)
    require(r.get("no_monitor") is True, "diagnostic monitor")
    log = (d/"serial.log").read_bytes().decode("utf-8",errors="replace").replace("\r","")
    if ab.is_linux(mode):
        log = legacy.linux_serial(log)
        legacy.linux(m,log,r,"OS156")
    else:
        require(r["challenge"] == r["token"]+" "+case+"\n","challenge")
    found = guests(m,mode,case,r["token"],log)
    if not ab.is_linux(mode):
        kernel_log = legacy.boot_log(m,d,log)
        legacy.wake(kernel_log.split("fork: ",1)[0])
        if label == "wrong-disk":
            legacy.wrong_disk(found["hello"])
        if case in supervision.STATIC:
            obs = found[case]
            legacy.kernel(m,d,log,obs,obs)
        else:
            from events import check
            check(m,kernel_log,found)
    print(label,mode,r["pid"]," ".join(found),f'boot={r["elapsed"]:.6f}',flush=True)
    return r


def suite(m,digest,root,name):
    cases = CASES if name == "full" else CASES[:1]
    require(name in ("aunix","full"),"not an acceptance suite")
    require(read(root/"suite.json") == dict(manifest=digest,suite=name,
            cases=list(map(list,cases)),limits=ab.LIMITS), "wrong suite")
    require({p.name for p in root.iterdir()} == {"suite.json", *(c[0] for c in cases)},
            "missing or extra attempt")
    seen,last = set(),0
    for label,mode,case in cases:
        r = one(m,digest,root/label,label,mode,case)
        last = legacy.distinct(seen,last,r)
