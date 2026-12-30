"""Cross-check kernel objects, process ancestry and GNU IPC transcripts."""
import re
from profile156 import require, legacy, PROBE, LD, SO, PREFIX, LIBC
from events import selected


def numbers(part, pattern):
    return [tuple(map(int, row)) for row in re.findall(r"\] " + pattern + "$", part, re.M)]


def verify(part, r, calls):
    pid, case, kids = r["child"], r["case"], r["details"]
    require(set(calls) == {pid, *kids} and
            numbers(part, r"fork: (\d+) -> (\d+)") == [(r["pid"],pid), *((pid,k) for k in kids)],
            "IPC ancestry")
    require(numbers(part, r"OS153_WAIT parent=(\d+) pid=(\d+) status=(\d+)") ==
            [(pid,k,0) for k in kids], "IPC wait status")
    main = calls[pid]
    require([(a[0],s) for a,s in selected(main,220)] == [(0x1200011,f"Ok({k})") for k in kids],
            "IPC fork")
    require([(a[0]&0xffffffff,a[2],s) for a,s in selected(main,260)] ==
            [(k,0,f"Ok({k})") for k in kids] + [(0xffffffff,1,"Err(ECHILD)")], "IPC wait4")
    for k in kids:
        require([a[0] for a,s in selected(calls[k],94)] == [0], "IPC child exit")
        legacy.ordered(part, f"OS153_EXIT pid={k} code=0", f"OS153_WAIT parent={pid} pid={k} ")
    require([(n,a[0],s) for n,a,s,_ in main if n in (144,146)] ==
            [(144,1000,"Ok(0)"),(146,1000,"Ok(0)")] +
            ([(146,0,"Err(EPERM)")] if case=="uds" else []), "identity transition")
    for nr in range(174,178):
        results = [s for _,s in selected(main,nr)]
        require(results[:2]==["Ok(0)","Ok(1000)"] and set(results[1:])=={"Ok(1000)"}, "identity")
    require([(a[2],s) for a,s in selected(main,35)][-2:]==[(512,"Ok(0)")]*2, "runtime cleanup")
    if case in ("uds","rights"):
        client = kids[-1]
        child = calls[client]
        require([s for _,s in selected(child,221)] == ["Ok(0)"] and
                re.findall(rf"\] OS153_LOAD pid={client} path=(\S+) ",part)==[PROBE] and
                re.findall(rf"\] OS156_LOAD pid={client} .* ld=(\S+)$",part,re.M)==[LD],
                "credential reexec")
        paths = re.findall(rf"\] OS156_MAP pid={client} path=(\S+) ",part)
        require([p for p in paths if p.startswith(("/nix/store/",PREFIX))]==
                [PREFIX+"lib/"+SO]*2+[LIBC]*2, "client mapped libraries")
        for nr in range(174,178):
            values = [s for _,s in selected(child,nr)]
            require(values and set(values)=={"Ok(1000)"}, "client credentials")
    if case in ("uds","rights","joint"):
        peers(part,case,pid,kids,calls)
    if case in ("rights","joint"):
        rights(part,case,pid,kids,calls,r["stdout"])
    if case in ("map","joint"):
        views(part,case,pid,kids,calls)
    if case in ("rights","lock","joint"):
        locks(part,case,pid,kids,calls)


def peers(part,case,pid,kids,calls):
    observed = numbers(part, r"OS156_PEER pid=(\d+) fd=(\d+) peer=(\d+) uid=(\d+) gid=(\d+) len=(\d+)")
    expect = []
    for k in kids:
        uid = 0 if case=="uds" and k==kids[0] else 1000
        expect.extend([(pid,k,uid,uid,12),(k,pid,1000,1000,12)])
    require(sorted((p,k,u,g,n) for p,_,k,u,g,n in observed)==sorted(expect), "peer credentials")
    for p,actor in calls.items():
        require([(a[0],a[1],a[2],s) for a,s in selected(actor,209)] ==
                [(fd,1,17,"Ok(0)") for owner,fd,*_ in observed if owner==p], "getsockopt")
    servers = [kids[0],pid] if case=="joint" else [pid]
    clients = [pid,kids[1]] if case=="joint" else kids
    for p in servers:
        binds = [s for a,s in selected(calls[p],200)]
        require(binds==["Ok(0)"]+(["Err(EADDRINUSE)"] if case=="uds" else []) and
                [s for a,s in selected(calls[p],201)]==["Ok(0)"],"listener")
        accepted = [int(s[3:-1]) for n,a,s,_ in calls[p] if n in (202,242) and s.startswith("Ok(")]
        require(len(accepted)==(2 if case=="uds" else 1), "accept")
    for p in clients:
        require([s for a,s in selected(calls[p],203)]==["Ok(0)"], "connect")
    if case=="uds":
        root,client = kids
        for n in range(174,178):
            require({s for a,s in selected(calls[root],n)}=={"Ok(0)"}, "root helper")
        for p in (pid,root,client):
            require(not selected(calls[p],211) and not selected(calls[p],212),"unexpected transfer")
        # Only count stream I/O between SO_PEERCRED and close. Each process
        # can recycle the same descriptor for a later connection.
        for p,fd,peer,*_ in observed:
            actor = calls[p]
            ix = [i for i,(n,a,s,_) in enumerate(actor) if n==209 and a[0]==fd]
            pos = ix[-1] if p==pid and peer==client else ix[0]
            flow = []
            for n,a,s,_ in actor[pos+1:]:
                if a[0]!=fd:
                    continue
                if n==57:
                    break
                if n in (63,64):
                    flow.append((n,s))
            read,write,eof = (63,"Ok(1)"),(64,"Ok(1)"),(63,"Ok(0)")
            require(flow==([eof] if p==root else [] if peer==root else
                           [write,read,write] if p==client else [read,write,read,eof]), "ABC or EOF")


def rights(part,case,pid,kids,calls,stdout):
    rows = re.findall(r"\] OS156_SCM pid=(\d+) op=(\w+) socket=(\d+) fd=(-?\d+) "
                      r"object=(\d+) byte=(\d+) cloexec=(\d+)$",part,re.M)
    events = [(int(p),op,*map(int,rest)) for p,op,*rest in rows]
    require(len(events)==part.count("] OS156_SCM "), "ancillary log")
    expected = ([(pid,"send",65),(kids[0],"recv",65),(pid,"send",84),
                 (kids[0],"truncate",84),(pid,"send",68)] if case=="rights" else
                [(kids[0],"send",67),(pid,"recv",67),(pid,"send",67),(kids[1],"recv",67)])
    require([(p,op,byte) for p,op,_,_,_,byte,_ in events]==expected, "ancillary delivery")
    for p,op,sock,fd,obj,byte,cloexec in events:
        require((op=="truncate" and fd==-1 or op!="truncate" and fd>=3) and
                cloexec==int(op=="recv") and obj>0, "ancillary descriptor")
    ids = [row[4] for row in events]
    require(ids[::2][:2]==ids[1::2] and len(set(ids[::2]))==len(ids[::2]), "rights object")
    require(re.findall(r"OS156_DISCARD object=(\d+)",part) ==
            ([str(ids[-1])] if case=="rights" else []), "unreceived right")
    for p,actor in calls.items():
        sent = [(sock,0x4000,"Ok(1)") for q,op,sock,*_ in events if p==q and op=="send"]
        if case=="rights" and p==pid:
            sent.insert(0,(sent[0][0],0x4000,"Err(EBADF)"))
        require([(a[0],a[2],s) for a,s in selected(actor,211)]==sent, "sendmsg rollback")
        require([(a[0],a[2],s) for a,s in selected(actor,212)] ==
                [(sock,0x40000000,"Ok(1)") for q,op,sock,*_ in events if p==q and op!="send"],
                "recvmsg flags")
    if case=="rights":
        receiver = calls[kids[0]]
        marked,kept = map(int,re.search(rb" fd=(\d+) dup=(\d+) ",stdout).groups())
        require(marked==events[1][3] and [(a[0],s) for a,s in selected(receiver,23)]==
                [(marked,f"Ok({kept})")], "received descriptor")
        require([(a[0],s) for a,s in selected(receiver,62) if a[2]==1]==[(kept,"Ok(2)")],
                "shared offset")
        scans = [(a[0],s) for a,s in selected(receiver,25) if a[1]==1]
        masks = list(map(int,re.search(rb" table=(\d+)/(\d+)/(\d+)",stdout).groups()))
        require(scans[-36:]==[(i,"Ok(0)" if mask&(1<<i) else "Err(EBADF)")
                               for mask in masks for i in range(12)], "receiver fd table")
        require(scans[-38:-36]==[(marked,"Err(EBADF)"),(kept,"Ok(0)")],"descriptor exec")


def views(part,case,pid,kids,calls):
    rows = re.findall(r"\] OS156_VIEW pid=(\d+) fd=(\d+) inode=(\d+) object=(\d+) vmo=(\d+) "
                      r"shared=(true|false) addr=(0x\w+)$",part,re.M)
    table = [(*map(int,a),shared=="true",int(addr,16)) for *a,shared,addr in rows]
    count = 5 if case=="map" else 8
    require(len(table)==part.count("] OS156_VIEW ")==count,"view count")
    if case=="map":
        a,b,c,d,e = table
        require([row[0] for row in table]==[pid,kids[0],kids[0],pid,pid] and
                a[2]==b[2]!=d[2] and a[3]!=b[3] and b[2:5]==c[2:5] and
                a[4]==b[4] and d[2:4]==e[2:4] and len({a[4],d[4],e[4]})==3 and
                [row[5] for row in table]==[True]*4+[False], "shared offsets or private isolation")
    else:
        require(len({v[4] for v in table})==len({v[2] for v in table})==4, "session reuse")
        transfers = re.findall(r"OS156_SCM .*?object=(\d+) byte=67",part)
        for i,(owner,client) in enumerate(((kids[0],pid),(pid,kids[1]))):
            a,b,c,d = table[i*4:i*4+4]
            require((a[0],b[0],c[0],d[0])==(owner,client,owner,client) and
                    a[2]==b[2] and a[3]!=b[3] and a[4]==b[4] and c[2:5]==d[2:5] and
                    str(c[3])==transfers[2*i] and all(r[5] for r in (a,b,c,d)), "session views")
    for p,actor in calls.items():
        actual = [(a,s) for a,s in selected(actor,222) if a[3] in (1,2)]
        want = []
        for i,(owner,fd,_,_,_,shared,addr) in enumerate(table):
            if owner!=p:
                continue
            length = 8192 if case=="map" and i in (0,1,3) else 4096
            offset = 4096 if case=="map" and i==2 else 0
            want.append(([0,length,3,1 if shared else 2,fd,offset],f"Ok({addr})"))
        require(actual==want, "mmap argument or result")
        # The loader may have earlier unmapped its padding at the same VA.
        live = {}
        started = False
        for n,a,s,_ in actor:
            if n==222 and a[3] in (1,2):
                addr = int(s[3:-1])
                require(addr not in live, "overlapping views")
                live[addr] = a[1]
                started = True
            if started and n==215:
                require(live.pop(a[0],None)==a[1] and s=="Ok(0)", "unmap lifetime")
        require(not live,"unreleased view")


def locks(part,case,pid,kids,calls):
    # Reconstruct owners from acquisition, explicit unlock and last drop.
    # A successful takeover requires a real release on the same inode.
    pattern = (r"\] OS156_(?:LOCK pid=(\d+) fd=(\d+) inode=(\d+) object=(\d+) "
               r"op=(\d+) result=(Ok\(\(\)\)|Err\(EAGAIN\))|UNLOCK object=(\d+))$")
    held, keys, sequence, raw = {}, {}, [], {p:[] for p in calls}
    for p,fd,inode,obj,op,result,dropped in re.findall(pattern,part,re.M):
        if dropped:
            key = int(dropped)
            require(key in keys and held.get(keys[key])==key,"last lock release")
            del held[keys[key]]
            sequence.append(("drop",key))
            continue
        p,fd,inode,obj,op = map(int,(p,fd,inode,obj,op))
        require(keys.setdefault(obj,inode)==inode and op in (6,8), "lock object")
        if op==8:
            require(held.pop(inode,None)==obj,"unlock owner")
            event = "unlock"
        elif inode in held:
            require(held[inode]!=obj,"spurious contention")
            event = "busy"
        else:
            held[inode] = obj
            event = "claim"
        require(result==("Err(EAGAIN)" if event=="busy" else "Ok(())"), "lock timeline")
        sequence.append((event,obj))
        raw[p].append((fd,op,result if event=="busy" else "Ok(0)"))
    require(not held and len(sequence)==part.count("] OS156_LOCK ")+part.count("] OS156_UNLOCK "),
            "lock leak")
    for p,actor in calls.items():
        require([(a[0],a[1],s) for a,s in selected(actor,32)]==raw[p], "flock syscall")
    objects = list(keys)
    if case=="rights":
        require(len(objects)==4 and len(set(keys.values()))==2,"held file pair")
        expected = []
        for i in (0,2):
            a,b = objects[i:i+2]
            expected.extend([("claim",a),("busy",b),("drop",a),("claim",b),("drop",b)])
            legacy.ordered(part, f"object={a} op=6 result=Ok(())", f"object={a} byte={84 if i==0 else 68}",
                           f"object={b} op=6 result=Err(EAGAIN)",
                           f"object={a} byte=84 cloexec=0" if i==0 else f"OS156_DISCARD object={a}",
                           f"OS156_UNLOCK object={a}", f"object={b} op=6 result=Ok(())")
    elif case=="lock":
        require(len(objects)==4 and len(set(keys.values()))==2,"lock file identity")
        a,b,c,d = objects
        expected = [("claim",a),("busy",b),("claim",c),("drop",c),("busy",d),("busy",d),
                    ("unlock",a),("claim",d),("drop",d),("claim",b),("unlock",b),("claim",a),
                    ("busy",b),("drop",a),("claim",b),("drop",b)]
        legacy.ordered(part,f"OS153_EXIT pid={kids[0]} ",f"OS156_UNLOCK object={d}",
                       f"OS153_WAIT parent={pid} pid={kids[0]} ",f"object={b} op=6 result=Ok(())",
                       f"OS153_WAIT parent={pid} pid={kids[1]} ",f"object={b} op=6 result=Err(EAGAIN)",
                       f"OS156_UNLOCK object={a}",f"object={b} op=6 result=Ok(())")
    else:
        require(len(objects)==3 and len(set(keys.values()))==1,"takeover inode")
        a,b,c = objects
        expected = [("claim",a),("busy",b),("drop",a),("claim",b),("drop",b),("claim",c),("drop",c)]
        legacy.ordered(part,f"OS156_UNLOCK object={a}",f"OS153_WAIT parent={pid} pid={kids[0]} ",
                       f"object={b} op=6 result=Ok(())", f"OS153_WAIT parent={pid} pid={kids[1]} ",
                       f"OS156_UNLOCK object={b}", f"object={c} op=6 result=Ok(())")
    require(sequence==expected, "lock reference order")
