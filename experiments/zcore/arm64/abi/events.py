"""Pair original ARM64 syscall arguments with their returns by kernel thread.

The supervisor waits for each probe before it forks the next one. Bound each
subtree by that fork and the corresponding wait, never by UART timestamps.
"""
from collections import defaultdict
from pathlib import Path
import re
from profile156 import legacy, require, PROBE, PREFIX, LD, LIBC, SO, BAD
from supervision import EXEC


def trace(part, spans=None):
    """Keep selected syscall bodies for evidence emitted inside the call.

    Bodies can include another thread's work while the caller sleeps. Use
    only actor-tagged events there, except for synchronous exec/open paths.
    """
    calls = defaultdict(list)
    pending = {}
    lines = part.splitlines()
    for index,line in enumerate(lines):
        if "] OS156_CALL " in line:
            match = re.fullmatch(r"OS156_CALL pid=(\d+) thread=(\d+) nr=(\d+) args=\[([a-f0-9, ]+)\]",
                                 line.split("] ",1)[1])
            require(match, "raw syscall")
            pid,thread,nr = map(int,match.groups()[:3])
            args = [int(n,16) for n in match[4].split(", ")]
            require(len(args)==6 and thread not in pending, "overlapping syscall")
            pending[thread] = (pid,nr,args,index)
        elif "] OS156_RET " in line:
            match = re.fullmatch(r"OS156_RET pid=(\d+) thread=(\d+) nr=(\d+) result=(Ok\(\d+\)|Err\(\w+\))",
                                 line.split("] ",1)[1])
            require(match, "raw return")
            pid,thread,nr = map(int,match.groups()[:3])
            require(pending.get(thread,())[:2]==(pid,nr), "unpaired return")
            args,start = pending.pop(thread)[2:]
            if spans is not None and nr in (56,98,221,222):
                spans[pid,nr].append((args,match[4],thread,"\n".join(lines[start+1:index])))
            calls[pid].append((nr,args,match[4],thread))
    require(not pending,"missing return")
    return calls


def selected(calls,nr):
    return [(args,result) for n,args,result,_ in calls if n==nr]


def execs(part, calls, spans, r, token):
    """Bind each exec line to the caller's actual x1 and the reserved slot."""
    case, pid = r["case"], r["child"]
    env = f'"OS156={token}"'
    requests = [(pid,r["path"],env)]
    helpers = []
    if case in ("uds","rights"):
        role = case
        if case == "rights":
            sock,gate = re.search(rb" socket=(\d+) gate=(\d+) ",r["stdout"]).groups()
            marked,kept = re.search(rb" fd=(\d+) dup=(\d+) ",r["stdout"]).groups()
            role += ":" + b":".join((sock,gate,marked,kept)).decode("ascii")
        helpers.append((r["details"][-1],role))
    if case=="lifetime":
        for index,child in enumerate(r["details"]):
            # Identify the inherited channel from the helper's one-byte
            # barrier traffic, independently of the reexec environment.
            io = [(n,a[0],s) for n,a,s,_ in calls[child] if n in (63,64) and a[2]==1]
            require(len(io)==3, "view channel")
            rx,tx = io[0][1],io[1][1]
            require(min(rx,tx)>=3 and rx!=tx and io==[
                (63,rx,"Ok(1)"),(64,tx,"Ok(1)"),(63,rx,"Ok(1)")], "view channel")
            helpers.append((child,f"view:{index}:{rx}:{tx}"))
    runtime = f'"XDG_RUNTIME_DIR=/tmp/os156-{token}-{case}"'
    for child,role in helpers:
        requests.append((child,PROBE,f'{env}, {runtime}, "OS156_REEXEC={role}"'))
    require(part.count("] execve: ") == len(requests) ==
            sum(len(rows) for (_,nr),rows in spans.items() if nr==221), "exec challenge")
    for p,path,values in requests:
        require(len(spans[p,221])==1, "exec challenge")
        args,_,_,body = spans[p,221][0]
        expected = f'execve: path: "{path}", argv: {args[1]:#x}, envs: [{values}]'
        require(all(args[:3]) and any(line.endswith("] "+expected) for line in body.splitlines()),
                "exec challenge")
    return [p for p,_ in helpers]


def rejected_exec(own, proof):
    """Match supervise.c preserve/rejected on both sides of a failed exec."""
    pos = next(i for i,row in enumerate(own) if row[0]==221)
    before,after = own[:pos],own[pos+1:]
    require(len(before)>=6 and len(after)==7 and len({t for _,_,_,t in own})==1,
            "failed exec descriptor")
    pipe = before[-5][1][0]
    require(pipe>=3 and pipe!=proof and before[-4][1][2]==0x800c2 and
            after[2][1][3]==0, "failed exec descriptor")
    # write/pread lengths use x2. For fcntl, check F_GETFD in x1.
    def audit(rows):
        return [(n,a[0],a[2] if n in (64,67) else a[1] if n==25 else None,s)
                for n,a,s,_ in rows]
    check_fd = (25,proof,1,"Ok(1)")
    require(audit(before[-5:]) == [
        (25,pipe,1,"Ok(1)"), (56,before[-4][1][0],None,f"Ok({proof})"),
        (35,before[-4][1][0],None,"Ok(0)"), check_fd, (64,proof,32,"Ok(32)")] and
        audit(after)==[check_fd, (64,proof,1,"Ok(1)"), (67,proof,33,"Ok(33)"),
                       (64,pipe,16,"Ok(16)"), (57,proof,None,"Ok(0)"),
                       (57,pipe,None,"Ok(0)"), (94,0,None,"Err(ENOSYS)")],
        "failed exec descriptor")


def libraries(part, pid, own, spans, runtime, images=None):
    """For each loader open, both PT_LOAD mappings use its still-live fd."""
    rows = re.findall(rf"\] OS156_MAP pid={pid} path=(/\S+) addr=(0x\w+) len=(0x\w+) "
                      r"offset=(0x\w+) prot=(\d+)$",part,re.M)
    require([row[0] for row in rows]==[runtime,runtime,LIBC,LIBC],"mapped library source")
    # The interpreter opens and closes each DSO in turn, often recycling
    # exactly the same fd. Only follow file-backed mmap calls here.
    opened = iter(spans[pid,56])
    mapped = iter(spans[pid,222])
    leader = spans[pid,221][0][2]
    live = None
    i = 0
    installed = False
    for n,args,result,thread in own:
        if n==221:
            installed = True
        if n==56:
            body = next(opened)[3]
            if installed and result.startswith("Ok("):
                require(i<len(rows), "library open")
                path = rows[i][0]
                fd = int(result[3:-1])
                require(thread==leader and live is None and fd>=3 and args[2]==0x80000 and
                        f'] openat: dir_fd=FileDesc(-100), path="{path}", flags=CLOEXEC,' in body,
                        "library open")
                live = fd
        elif n==57 and live is not None:
            require(thread==leader and args[0]==live and result=="Ok(0)" and i in (2,4),
                    "library close")
            live = None
            if i==4:
                return
        elif n==222:
            body = next(mapped)[3]
            if not installed:
                continue
            if args[3]&0x20:  # MAP_ANONYMOUS
                require(f"] OS156_MAP pid={pid} " not in body, "file mmap syscall")
                continue
            require(i<len(rows),"file mmap syscall")
            path,addr,length,offset,prot = rows[i]
            va,size,off = (int(v,16) for v in (addr,length,offset))
            event = (f"] OS156_MAP pid={pid} path={path} addr={addr} len={length} "
                     f"offset={offset} prot={prot}")
            require(live is not None and thread==leader and args[4]==live and
                    result==f"Ok({va})" and args[0]==va and (args[1]+4095)&-4096==size and
                    args[2]==int(prot)==(5 if i%2==0 else 3) and args[3]==0x812 and
                    args[5]==off and event in body, "file mmap syscall")
            if images is not None and prot=="5":
                require(images[path][0]==va and off==0 and images[path][6]<va+size,
                        "executable library mapping")
            i += 1
    raise ValueError("incomplete library mappings")


def static_calls(calls, obs):
    """The static controls and full-run hello have one child and one kernel thread."""
    pid = obs["child"]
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


def check(m,log,found,token):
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
        require(not re.search(r"\] (?:OS156_(?:CALL|RET)|fork: |execve: )",gap),"orphan syscall")
        cursor = end
        legacy.ordered(part,f"wait4: target=Pid({pid}),")
        exits.append((pid,r["rc"]))
        require(re.findall(rf"\] OS153_EXIT pid={pid} code=(.*)$",part,re.M)==[str(r["rc"])],
                "exit status")
        legacy.ordered(part,f'execve: path: "{r["path"]}"', f"exit_group: code={r['rc']}\n",
                       f"OS153_EXIT pid={pid} code={r['rc']}\n")
        spans = defaultdict(list)
        calls = trace(part,spans)
        own = calls[pid]
        ret = {2:"Err(ENOENT)",8:"Err(ENOEXEC)",0:"Ok(0)"}[EXEC.get(name,0)]
        require([s for args,s in selected(own,221)]==[ret],"exec syscall")
        require([(a[0],s) for a,s in selected(own,94)]==[(r["rc"],"Err(ENOSYS)")],"exit syscall")
        helpers = execs(part,calls,spans,r,token)
        require(all(s==f"Ok({p})" for p,actor in calls.items() for _,s in selected(actor,172)),
                "getpid actor")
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
        if name=="hello":
            static_calls(calls,r)
            continue
        if reject:
            rejected_exec(own,r["proof_fd"])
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
        libraries(part,pid,own,spans,runtime,images if name=="load" else None)
        for client in helpers:
            libraries(part,client,calls[client],spans,runtime)
        require([s for _,s in selected(own,293)]==["Err(ENOSYS)"] and
                all(s=="Ok(0)" for _,s in selected(own,226)) and
                len(selected(own,226))>=6 and "mprotect: unimplemented" not in part,
                "GNU fallback or protection")
        if name in ("tls","badtls","threads","futex"):
            threads(part,r,own,spans)
            import stack_check
            stack_check.verify(part,r,calls)
        if name in ("wait","adopt"):
            processes(part,r,calls)
            kids = r["details"]["children"]
            if name=="wait":
                fatal.append((kids[1],4))
                exits.extend(zip((kids[0],kids[2],kids[3]),(7,3,5)))
            else:
                exits.extend(zip(kids,(0,9)))
        if name in ("uds","rights","map","lock","joint","lifetime"):
            from ipc_events import verify
            verify(part,r,calls)
            if name=="lifetime":
                exits.append((r["details"][0],0))
                fatal.append((r["details"][1],4))
            else:
                exits.extend((kid,0) for kid in r["details"])
    require(not re.search(r"\] (?:OS156_(?:CALL|RET)|fork: |execve: )",log[cursor:]),"late syscall")
    def pairs(pattern):
        return sorted(tuple(map(int,row)) for row in re.findall(pattern,log,re.M))
    require(pairs(r"\] OS153_EXIT pid=(\d+) code=(-?\d+)$")==sorted(exits),"exit status")
    require(pairs(r"\] OS153_FATAL pid=(\d+) signal=(\d+) ")==fatal,"fatal signal")
    require(sorted(pid for pid,_ in exits+fatal if pid!=parent)==
            sorted(int(v) for v in re.findall(r"\] OS153_WAIT parent=\d+ pid=(\d+) ",log)),
            "unmatched wait")


def threads(part,r,own,spans):
    name,pid,details = r["case"],r["child"],r["details"]
    expected = details["tids"][-2:]
    clones = re.findall(rf"\] OS156_CLONE pid={pid} tid=(\d+) sp=(0x\w+) tls=(0x\w+) "
                        r"ptid=(0x\w+) ctid=(0x\w+)$",part,re.M)
    registered = [[int(n,0) for n in fields] for fields in clones]
    require([c[0] for c in registered]==expected, "registered TIDs")
    # A leader's kernel thread ID differs from its Linux TID (= PID).
    # The surviving worker observes its TID again after the first join.
    leader = spans[pid,221][0][2]
    actors = ([leader] if name!="futex" else []) + expected
    if name=="threads":
        actors.append(expected[1])
    require({t for _,_,_,t in own}=={leader,*expected} and
            sorted((t,s) for n,_,s,t in own if n==178)==
            sorted((t,f"Ok({pid if t==leader else t})") for t in actors),"gettid actor")
    requests = selected(own,220)
    if name=="threads":
        require(requests, "invalid clone")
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
        require([(a[0],s) for c,a,s,t in own if c==93 and tid==t]==[(0,"Err(ENOSYS)")],
                "worker exit")
    if name in ("tls","badtls"):
        tp = [int(a) for a in re.findall(rb"^before (\d+) ",r["stdout"],re.M)]
        require(tp[1:]==[c[2] for c in registered],"TLS vs clone")
    require([(t,s) for n,_,s,t in own if n==96]==[(leader,f"Ok({pid})")],"leader clear TID")
    if name=="threads":
        tid,_,_,_,ct = registered[0]
        waits = [(args,res) for args,res in selected(own,98)
                 if args[0]==ct and args[1]&127==9 and args[2]==tid]
        require(len(waits)==1 and waits[0][1]=="Ok(0)","join blocking")
        legacy.ordered(part, f"thread={leader} nr=98 args=[{ct:x}, 109, {tid:x}, ",
                       f"OS156_CLEAR pid={pid} thread={tid} addr={ct:#x} wake=1",
                       f"thread={leader} nr=98 result=Ok(0)",
                       f"thread={expected[1]} nr=178 result=Ok({expected[1]})",
                       f"OS156_CLEAR pid={pid} thread={expected[1]} ")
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
        # Initial ordinary wakes may miss until the worker is queued. Once
        # a wake actually succeeds the one post-join wake must report zero.
        leader_ops = [(a[1],a[2],a[5]&0xffffffff,s) for a,s,t,_ in spans[pid,98]
                      if a[0]==addr and t==leader]
        miss = (129,1,1,"Ok(0)")
        retries = len(leader_ops)-12
        require(0<=retries<=100 and leader_ops==[miss]*retries+[
                (129,1,1,"Ok(1)"),miss,(138,1,2,"Ok(0)"),(138,1,1,"Ok(1)"),
                (138,1,1,"Ok(0)"),*ops[-7:]], "wake counts and masks")
        require([(t,a[1:],s) for a,s,t,_ in spans[pid,98] if a[0]==addr and t!=leader]==[
                (expected[0],[128,29,0,0,1],"Ok(0)"), (expected[1],[137,29,0,0,1],"Ok(0)")],
                "waiter identity")
        deadlines = re.findall(rf"OS156_FUTEX pid={pid} thread={leader} addr={addr:#x} mask=(\d+) "
                               r"reason=timeout deadline=(\d+) now=(\d+)",part)
        timed = [(a,body) for a,s,t,body in spans[pid,98]
                 if t==leader and a[0]==addr and s=="Err(ETIMEDOUT)"]
        users = re.findall(rb"^timeout (\d+) (\d+) (\d+) (\d+) (\d+) ",r["stdout"],re.M)
        require(len(deadlines)==len(timed)==len(users)==2,"missing timeout")
        for (mask,deadline,now),user,(args,body) in zip(deadlines,users,timed):
            op,start,arg,want,end = map(int,user)
            identity = f"pid={pid} thread={leader} addr={addr:#x} mask={mask}"
            queue = f"] OS156_QUEUE {identity} value=29"
            result = f"] OS156_FUTEX {identity} reason=timeout deadline={deadline} now={now}"
            require(args[1]==(op|128) and args[3] and not args[4] and
                    part.count(queue)==body.count(queue)==1 and
                    body.index(queue)<body.find("] OS153_SLEEP ")<body.find(result),
                    "timeout queue")
            require((int(mask)==(1 if op else 0xffffffff)) and
                    (int(deadline)==want if op else int(deadline)>=want) and
                    start<int(deadline)<=int(now)<=end,"deadline vs clock")
            samples = re.findall(r"OS153_SLEEP ready=(true|false) now=(\d+) deadline="+deadline+
                                 r" irq30=(\d+)",body[:body.index(result)])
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
        prctl = selected(calls[pid],167)
        require([(a[0],s) for a,s in prctl] == [(37,"Ok(0)"),(36,"Ok(0)"),(37,"Ok(0)")] and
                prctl[0][0][1] and prctl[1][0][1]==1 and prctl[2][0][1] and
                all(a[2:5]==[0,0,0] for a,s in prctl),"subreaper calls")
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
