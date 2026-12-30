"""Pair original ARM64 syscall arguments with their returns by kernel thread.

The supervisor waits for each probe before it forks the next one. Bound each
subtree by that fork and the corresponding wait, never by UART timestamps.
"""
from collections import defaultdict
from pathlib import Path
import re
from profile156 import legacy, require, PROBE, PREFIX, LD, LIBC, SO, BAD
from supervision import EXEC


def trace(part):
    calls = defaultdict(list)
    pending = {}
    for line in part.splitlines():
        if "] OS156_CALL " in line:
            match = re.fullmatch(r"OS156_CALL pid=(\d+) thread=(\d+) nr=(\d+) args=\[([a-f0-9, ]+)\]",
                                 line.split("] ",1)[1])
            require(match, "raw syscall")
            pid,thread,nr = map(int,match.groups()[:3])
            args = [int(n,16) for n in match[4].split(", ")]
            require(len(args)==6 and thread not in pending, "overlapping syscall")
            pending[thread] = (pid,nr,args)
        elif "] OS156_RET " in line:
            match = re.fullmatch(r"OS156_RET pid=(\d+) thread=(\d+) nr=(\d+) result=(Ok\(\d+\)|Err\(\w+\))",
                                 line.split("] ",1)[1])
            require(match, "raw return")
            pid,thread,nr = map(int,match.groups()[:3])
            require(pending.get(thread,())[:2]==(pid,nr), "unpaired return")
            args = pending.pop(thread)[2]
            calls[pid].append((nr,args,match[4],thread))
    require(not pending,"missing return")
    return calls


def selected(calls,nr):
    return [(args,result) for n,args,result,_ in calls if n==nr]


def check(m,log,found):
    parent = next(iter(found.values()))["pid"]
    root = f'process "root"({parent}) exited with code 0'
    require(" ERROR " not in log and log.count(root)==1, "root process")
    legacy.ordered(log,f"OS153_EXIT pid={parent} code=0",root,"shutdown...")
    children = [r["child"] for r in found.values()]
    require([int(i) for i in re.findall(rf"\] fork: {parent} -> (\d+)$",log,re.M)]==children,
            "supervisor forks")
    require([(int(i),int(s)) for i,s in re.findall(
        rf"\] OS153_WAIT parent={parent} pid=(\d+) status=(\d+)$",log,re.M)]
        == [(r["child"],r["status"]) for r in found.values()],"supervisor waits")
    cursor = 0
    for name,r in found.items():
        pid = r["child"]
        start = log.index(f"] fork: {parent} -> {pid}\n",cursor)
        end = log.index(f"] OS153_WAIT parent={parent} pid={pid} status={r['status']}\n",start)
        part = log[start:end]
        cursor = end
        legacy.ordered(part,f"wait4: target=Pid({pid}),")
        require(part.count(f"] OS153_EXIT pid={pid} code={r['rc']}\n")==1,"exit status")
        legacy.ordered(part,f'execve: path: "{r["path"]}"', f"exit_group: code={r['rc']}\n",
                       f"OS153_EXIT pid={pid} code={r['rc']}\n")
        calls = trace(part)
        own = calls[pid]
        ret = {2:"Err(ENOENT)",8:"Err(ENOEXEC)",0:"Ok(0)"}[EXEC.get(name,0)]
        require([s for args,s in selected(own,221)]==[ret],"exec syscall")
        require([a[0] for a,s in selected(own,94)]==[r["rc"]],"exit syscall")
        loads = re.findall(rf"\] OS153_LOAD pid={pid} path=(\S+) entry=(0x\w+) sp=(0x\w+)$",part,re.M)
        if EXEC.get(name):
            require(not loads,"failed exec committed")
        else:
            require(len(loads)==1 and loads[0][0]==r["path"],"exec path")
            if name == "hello":
                entry = legacy.check_elf((Path(m["stage"]["root"])/r["path"]).read_bytes(),r["sha256"])
                require(int(loads[0][1],16)==entry and int(loads[0][2],16)%16==0,"static entry")
        reject = re.findall(rf"\] OS156_REJECT pid={pid} path=(\S+) errno=(\w+)$",part,re.M)
        require(reject == ([(r["path"],ret[4:-1])] if EXEC.get(name) else []),"exec rejection")
        if name=="hello" or reject:
            continue
        entry = re.findall(rf"\] OS156_LOAD pid={pid} pc=(0x\w+) base=(0x\w+) interpreter=(0x\w+) "
                           r"sp=(0x\w+) entry=(0x\w+) ld=(\S+)$",part,re.M)
        require(len(entry)==1 and entry[0][-1]==LD,"interpreter identity")
        pc,base,ld,sp,main = (int(v,16) for v in entry[0][:-1])
        require((pc,sp)==tuple(int(v,16) for v in loads[0][1:]) and
                sp%16 == base%65536 == ld%65536 == 0 and 0<base<main<ld<pc<sp,"initial PC/SP")
        if name=="load":
            data = r["details"]
            images = data["images"]
            require((images[PROBE][0],images[PROBE][6],images[LD][0],images[LD][6],data["sp"],
                     data["hwcap"]) == (base,main,ld,pc,sp,(3,0)), "kernel vs userspace load")
        if name == "nolib":
            require("libos156xxxxx.so.1" in part and f"OS156_MAP pid={pid} " not in part, "absent DSO")
            continue
        runtime = (BAD if name=="badtls" else PREFIX)+"lib/"+SO
        rows = re.findall(rf"\] OS156_MAP pid={pid} path=(\S+) addr=(0x\w+) len=(0x\w+) "
                          r"offset=(0x\w+) prot=(\d+)$",part,re.M)
        dsos = [row for row in rows if row[0].startswith(("/run/os153/","/nix/store/"))]
        require([row[0] for row in dsos]==[runtime,runtime,LIBC,LIBC],"mapped library source")
        for path,addr,length,offset,prot in dsos:
            va,size,off = (int(v,16) for v in (addr,length,offset))
            require(sum(1 for a,s in selected(own,222) if s==f"Ok({va})" and
                        a[0]==va and (a[1]+4095)&-4096==size and (a[2],a[5])==(int(prot),off)
                        and a[3]&0x12==0x12)==1,"file mmap syscall")
            if name=="load" and prot=="5":
                require(images[path][0]==va and off==0 and images[path][6]<va+size,
                        "executable library mapping")
        require([s for _,s in selected(own,293)]==["Err(ENOSYS)"] and
                all(s=="Ok(0)" for _,s in selected(own,226)) and
                len(selected(own,226))>=6 and "mprotect: unimplemented" not in part,
                "GNU fallback or protection")
