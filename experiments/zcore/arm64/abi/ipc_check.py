"""Check complete, ordered PLAN-156 V-08..12 guest transcripts.

Only the in-guest barriers fix this order. The kernel may report a waiting
reader before a remote write, and different processes may reuse fd numbers.
"""
import re


def verify(case, token, pid, stdout: str, mode):
    """Validate one case and return its direct child PIDs in fork order."""
    def require(ok, message):
        if not ok:
            raise ValueError(f"{case} IPC: {message}")

    require(mode in ("aunix", "tcg", "kvm"), "unknown platform")
    guest = "linux" if mode == "aunix" else "zcore"
    require(case in ("uds", "rights", "map", "lock", "joint", "lifetime"), "unknown case")
    require(re.fullmatch("[0-9a-f]{32}", token), "nonce")
    require(type(pid) is int and 1 < pid < 2**31, "parent PID")
    lines = stdout.split("\n")
    require(lines[0] == f"IPC {case} nonce={token} pid={pid} mode={guest}", "header")
    require(lines[-2:] == [f"DONE {case} pid={pid} uid=1000 gid=1000 wait=ECHILD", ""],
            "cleanup or output boundary")
    body = iter(lines[1:-2])
    children = []

    def expect(pattern):
        text = next(body, None)
        m = None if text is None else re.fullmatch(pattern, text)
        require(m, f"expected {pattern}, got {text!r}")
        return tuple(map(int, m.groups()))

    def child(value):
        require(1 < value < 2**31 and value != pid and value not in children, "child PID")
        children.append(value)

    # The transcript contains only positive PIDs, descriptors and slot masks
    # as variable fields. No leading zero or non-ASCII Unicode digit is valid.
    num = "([1-9][0-9]{0,9})"
    if case == "uds":
        root, = expect(f"reject-client pid={num} peer={pid}/1000/1000 bytes=0 eof=1")
        child(root)
        expect(f"reject-server pid={pid} peer={root}/0/0 setuid0=EPERM bind=EADDRINUSE")
        client, = expect(f"client pid={num} peer={pid}/1000/1000 len=12 exec=1000/1000")
        child(client)
        expect(f"server pid={pid} peer={client}/1000/1000 len=12 stream=ABC eof=1 wait={client}/0")
    elif case == "rights":
        receiver, marked, kept = expect(
            f"recv pid={num} peer={pid} fd={num} dup={num} cmsg=1/1/20/24 byte=A file=XY cloexec=1/0")
        child(receiver)
        expect(f"exec pid={receiver} closed={marked} kept={kept} offset=2")
        expect(f"send pid={pid} peer={receiver} bad=EBADF reply=B file=XY offset=2")
        expect("queue action=T before=EWOULDBLOCK after=0")
        sock, gate, before, truncated, after = expect(
            f"receiver pid={receiver} socket={num} gate={num} ctrunc=1 queued-close=1 "
            f"table={num}/{num}/{num}")
        fds = {sock, gate, marked, kept}
        require(len(fds) == 4 and min(fds) >= 3 and max(fds) < 12, "receiver fd identity")
        active = (1 << gate) | (1 << sock) | 6  # barrier, socket, stdout, stderr
        require(before < 1 << 12 and before & active == active, "missing active fd")
        require(not before & ((1 << marked) | (1 << kept)), "stale transferred fd")
        require(before == truncated and after == before ^ (1 << sock), "receiver fd leak")
        expect("queue action=D before=EWOULDBLOCK after=0")
    elif case == "lifetime":
        for i, role in enumerate(("normal", "fatal")):
            kid, = expect(f"view pid={num} role={role} unlinked=1 wrote={9111+i}")
            child(kid)
            # Linux can also record the core bit on UDF.
            status = ("(?:4|132)" if guest == "linux" else "4") if i else "0"
            expect(f"survivor pid={pid} wait={kid} status={status} read={9111+i}")
        expect(f"last pid={pid} live=9211/9212")
    elif case == "map":
        reader, = expect(f"reader pid={num} offset=4096 page2=909 read=1271 wrote=1272")
        child(reader)
        expect(f"writer pid={pid} peer={reader} unlinked=1 read=1272 page2=909")
        expect("fresh bytes=8192 zero=1 private=777 shared=0 file=0 misaligned=EINVAL")
        expect("short declared=8193 actual=8192 admitted=0")
    elif case == "lock":
        first, = expect(f"contender pid={num} busy=EWOULDBLOCK dup-close=EWOULDBLOCK "
                        "unlocked=0 exit=held")
        child(first)
        expect(f"holder pid={pid} first={first} local=EWOULDBLOCK other=0 after-exit=0")
        second, = expect(f"handoff owner={num} surviving=EWOULDBLOCK last-close=0")
        child(second)
    else:
        first, = expect(f"claim owner={num} next={pid} busy=EWOULDBLOCK")
        child(first)
        expect(f"session=1 server={first} peer={pid}/1000/1000 named=8102 rights=8104")
        expect(f"session=1 client={pid} peer={first}/1000/1000 named=8101 rights=8103 eof=1")
        expect(f"takeover pid={pid} wait={first}/0 acquired=0")
        second, = expect(f"session=2 server={pid} peer={num}/1000/1000 named=8202 rights=8204")
        child(second)
        expect(f"session=2 client={second} peer={pid}/1000/1000 named=8201 rights=8203 eof=1")
        expect(f"clean wait={second}/0 lock=0")
    require(next(body, None) is None, "extra IPC records")
    return children
