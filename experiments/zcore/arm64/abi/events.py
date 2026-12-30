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
    # A child may exit while its parent is inside wait4. Match both events
    # to the same subtree and reject contradictory or orphaned records.
    exits = [(parent,0)]
    fatal = []
    cursor = 0
    for name,r in found.items():
        pid = r["child"]
        start = log.index(f"] fork: {parent} -> {pid}\n",cursor)
        end = log.index(f"] OS153_WAIT parent={parent} pid={pid} status={r['status']}\n",start)
        part = log[start:end]
        gap = log[cursor:start]
        require(not re.search(r"\] (?:OS156_(?:CALL|RET)|fork: )",gap),"orphan syscall")
        cursor = end
        legacy.ordered(part,f"wait4: target=Pid({pid}),")
        exits.append((pid,r["rc"]))
        require(re.findall(rf"\] OS153_EXIT pid={pid} code=(.*)$",part,re.M)==[str(r["rc"])],
                "exit status")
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
        if name in ("tls","badtls","threads","futex"):
            threads(part,r,own)
        if name in ("wait","adopt"):
            processes(part,r,calls)
            kids = r["details"]["children"]
            if name=="wait":
                fatal.append((kids[1],4))
                exits.extend(zip((kids[0],kids[2],kids[3]),(7,3,5)))
            else:
                exits.extend(zip(kids,(0,9)))
        if name in ("uds","rights","map","lock","joint"):
            from ipc_events import verify
            verify(part,r,calls)
            exits.extend((kid,0) for kid in r["details"])
    require(not re.search(r"\] (?:OS156_(?:CALL|RET)|fork: )",log[cursor:]),"late syscall")
    def pairs(pattern):
        return sorted(tuple(map(int,row)) for row in re.findall(pattern,log,re.M))
    require(pairs(r"\] OS153_EXIT pid=(\d+) code=(-?\d+)$")==sorted(exits),"exit status")
    require(pairs(r"\] OS153_FATAL pid=(\d+) signal=(\d+) ")==fatal,"fatal signal")
    require(sorted(pid for pid,_ in exits+fatal if pid!=parent)==
            sorted(int(v) for v in re.findall(r"\] OS153_WAIT parent=\d+ pid=(\d+) ",log)),
            "unmatched wait")


def threads(part,r,own):
    name,pid,details = r["case"],r["child"],r["details"]
    expected = details["tids"][-2:]
    clones = re.findall(rf"\] OS156_CLONE pid={pid} tid=(\d+) sp=(0x\w+) tls=(0x\w+) "
                        r"ptid=(0x\w+) ctid=(0x\w+)$",part,re.M)
    registered = [[int(n,0) for n in fields] for fields in clones]
    require([c[0] for c in registered]==expected, "registered TIDs")
    requests = selected(own,220)
    if name=="threads":
        args,result = requests.pop(0)
        require(args[0]==0x10100 and args[1] and result=="Err(EINVAL)", "invalid clone")
    require(len(requests)==2 and [s for a,s in selected(own,435)]==["Err(ENOSYS)"],
            "pthread fallback")
    clears = re.findall(rf"\] OS156_CLEAR pid={pid} thread=(\d+) addr=(0x\w+) wake=(\d+)$",part,re.M)
    require(len(clears)==2,"missing thread exit")
    for (args,result),(tid,sp,tls,pt,ct) in zip(requests,registered):
        require(args[:5]==[0x3d0f00,sp,pt,tls,ct] and pt==ct and min(pt,tls,sp)>0
                and result==f"Ok({tid})","clone arguments")
        require(any(int(t)==tid and int(a,16)==ct and int(n)<=1 for t,a,n in clears),"TID clear")
        require(any(c==93 and a[0]==0 and tid==t for c,a,s,t in own),"worker exit")
    if name in ("tls","badtls"):
        tp = [int(a) for a in re.findall(rb"^before (\d+) ",r["stdout"],re.M)]
        require(tp[1:]==[c[2] for c in registered],"TLS vs clone")
    require(len(selected(own,96))==1 and selected(own,96)[0][1]==f"Ok({pid})","leader clear TID")
    if name=="threads":
        tid,_,_,_,ct = registered[0]
        waits = [(args,res) for args,res in selected(own,98)
                 if args[0]==ct and args[1]&127==9 and args[2]==tid]
        require(len(waits)==1 and waits[0][1]=="Ok(0)","join blocking")
        legacy.ordered(part, f"nr=98 args=[{ct:x}, 109, {tid:x}, ",
                       f"OS156_CLEAR pid={pid} thread={tid} addr={ct:#x} wake=1",
                       "nr=98 result=Ok(0)", f"OS156_CLEAR pid={pid} thread={expected[1]} ")
    if name=="futex":
        addr = details["address"]
        ops = [(a[1],a[2],a[5]&0xffffffff,s) for a,s in selected(own,98) if a[0]==addr]
        require(ops.count((128,29,1,"Ok(0)"))==1 and ops.count((137,29,1,"Ok(0)"))==1,
                "real waits")
        require(ops.count((129,1,1,"Ok(1)"))==1 and
                [item for item in ops if item[0]==138]==
                [(138,1,2,"Ok(0)"),(138,1,1,"Ok(1)"),(138,1,1,"Ok(0)"),(138,1,0,"Err(EINVAL)")],
                "wake counts and masks")
        require(ops[-7:]==[(128,30,0,"Err(EAGAIN)"),(137,29,0,"Err(EINVAL)"),
                           (138,1,0,"Err(EINVAL)"),(128,29,1,"Err(ETIMEDOUT)"),
                           (129,1,0,"Ok(0)"),(137,29,1,"Err(ETIMEDOUT)"),(129,1,0,"Ok(0)")],
                "timeout syscall results")
        deadlines = re.findall(rf"OS156_FUTEX pid={pid} thread=\d+ addr={addr:#x} mask=(\d+) "
                               r"reason=timeout deadline=(\d+) now=(\d+)",part)
        require(len(deadlines)==2,"missing timeout")
        users = re.findall(rb"^timeout (\d+) (\d+) (\d+) (\d+) (\d+) ",r["stdout"],re.M)
        for (mask,deadline,now),user in zip(deadlines,users):
            op,start,arg,want,end = map(int,user)
            require((int(mask)==(1 if op else 0xffffffff)) and
                    (int(deadline)==want if op else int(deadline)>=want) and
                    start<int(deadline)<=int(now)<=end,"deadline vs clock")
            samples = re.findall(r"OS153_SLEEP ready=(true|false) now=(\d+) deadline="+deadline+
                                 r" irq30=(\d+)",part)
            require(len(samples)>=2 and samples[0][0]=="false" and samples[-1][0]=="true" and
                    int(samples[0][1])<int(deadline)<=int(samples[-1][1]) and
                    int(samples[-1][2])>int(samples[0][2]),"timeout without timer interrupt")
        for tid,mask in zip(expected,(0xffffffff,1)):
            queue = f"OS156_QUEUE pid={pid} thread={tid} addr={addr:#x} mask={mask} value=29"
            wake = f"OS156_WAKE pid={pid} thread={tid} addr={addr:#x} mask={mask}"
            finish = f"OS156_FUTEX pid={pid} thread={tid} addr={addr:#x} mask={mask} reason=wake"
            middle = [f"nr=98 args=[{addr:x}, 8a, 1, 0, 0, 2]", "nr=98 result=Ok(0)",
                      f"nr=98 args=[{addr:x}, 8a, 1, 0, 0, 1]"] if mask==1 else []
            require(part.count(queue)==part.count(wake)==part.count(finish)==1,"waiter identity")
            legacy.ordered(part,queue,*middle,wake,finish)
    elif name=="threads":
        first = registered[0]
        leader = next(t for n,a,s,t in own if n==96)
        identity = f"pid={pid} thread={leader} addr={first[4]:#x} mask=4294967295"
        legacy.ordered(part, f"OS156_QUEUE {identity} value={first[0]}",
                       f"OS156_WAKE {identity}", f"OS156_FUTEX {identity} reason=wake")


def processes(part,r,calls):
    pid = r["child"]
    children = r["details"]["children"]
    forked = [tuple(map(int,row)) for row in re.findall(r"\] fork: (\d+) -> (\d+)$",part,re.M)]
    waits = [tuple(map(int,row)) for row in re.findall(
        r"\] OS153_WAIT parent=(\d+) pid=(\d+) status=(\d+)$",part,re.M)]
    expected = [(pid,c) for c in children]
    if r["case"]=="adopt":
        expected[-1]=(children[0],children[1])
    require(forked==[(r["pid"],pid), *expected] and set(calls)=={pid,*children},"fork tree")
    for parent,child in expected:
        require(sum(a[0]==0x1200011 and s==f"Ok({child})"
                    for a,s in selected(calls[parent],220))==1,"fork syscall")
    if r["case"]=="wait":
        a,b,c,d = children
        outcomes = [(a,1792),(b,4),(d,1280),(c,768)]
        require(r["details"]["fault_status"]==4 and
                f"OS153_FATAL pid={b} signal=4 esr=0x2000000" in part,"UDF signal")
        legacy.ordered(part,f"OS153_EXIT pid={c} code=3", f"OS153_EXIT pid={d} code=5",
                       f"OS153_WAIT parent={pid} pid={d} ", f"OS153_WAIT parent={pid} pid={c} ")
        want = [(a,1,"Ok(0)"),(-1,1,"Ok(0)"),(a,0,f"Ok({a})"),(a,0,"Err(ECHILD)"),
                (-1,1,"Err(ECHILD)"),(b,0,f"Ok({b})"),(d,0,f"Ok({d})"),(c,0,f"Ok({c})"),
                (-1,1,"Err(ECHILD)")]
    else:
        a,b = children
        outcomes = [(a,0),(b,2304)]
        want = [(b,1,"Err(ECHILD)"),(a,0,f"Ok({a})"),(b,0,f"Ok({b})"),(-1,1,"Err(ECHILD)")]
        require([(a[0],s) for a,s in selected(calls[pid],167)] ==
                [(37,"Ok(0)"),(36,"Ok(0)"),(37,"Ok(0)")],"subreaper calls")
        require([s for a,s in selected(calls[b],173)]==[f"Ok({a})",f"Ok({pid})"],"getppid")
        legacy.ordered(part, f"OS156_REAPER pid={pid} cmd=37 enabled=false",
                       f"OS156_REAPER pid={pid} cmd=36 enabled=true",
                       f"OS156_REAPER pid={pid} cmd=37 enabled=true",
                       "nr=260 result=Err(ECHILD)", f"OS156_ADOPT child={b} old={a} new={pid}",
                       f"OS153_WAIT parent={pid} pid={a} status=0", f"OS153_EXIT pid={b} code=9")
    require(waits==[(pid,c,s) for c,s in outcomes],"reap status")
    observed = [(a[0]&0xffffffff,a[2],s) for a,s in selected(calls[pid],260)]
    require(observed==[(target&0xffffffff,flags,s) for target,flags,s in want],"wait4 call order")
    for c,status in outcomes:
        if status!=4:
            require([a[0] for a,s in selected(calls[c],94)]==[status>>8],"child exit")
            legacy.ordered(part,f"OS153_EXIT pid={c} code={status>>8}",f"OS153_WAIT parent={pid} pid={c} ")
