"""PLAN-156 F-01. Verify the pinned AArch64 glibc pthread stack lifecycle."""
import re
from typing import NamedTuple

from profile156 import require


PAGE = 4096
GUARD = 65536
USABLE = 8 * 1024 * 1024
MAP_STACK = 0x20000


class Call(NamedTuple):
    nr: int
    args: list
    result: str
    tid: int
    start: int
    stop: int


def intervals(part, pid, own):
    """events.trace paired these in return order. Calls on different threads
    may overlap, so bind an event to the actual interval of its own actor."""
    pending = {}
    rows = []
    for m in re.finditer(r'\] OS156_(CALL|RET) pid=(\d+) thread=(\d+) nr=(\d+) ', part):
        tid = int(m[3])
        if m[1] == 'CALL':
            pending[tid] = m.start()
        else:
            nr, args, result, thread = own[len(rows)]
            require((pid, thread, nr) == (int(m[2]), tid, int(m[4])), 'stack syscall actor')
            rows.append(Call(nr, args, result, tid, pending.pop(tid), m.start()))
    require(len(rows) == len(own) and not pending, 'stack syscall intervals')
    return rows


def proof(part, call, kind, pid, base, size):
    line = (f'] OS156_{kind} pid={pid} thread={call.tid} addr={base:#x} '
            f'len={size:#x} pages={size // PAGE}\n')
    require(part.count(line, call.start, call.stop) == 1, 'stack ' + kind + ' proof')


def verify(part, r, calls):
    pid = r['child']
    require(set(calls) == {pid}, 'stack process')
    rows = intervals(part, pid, calls[pid])
    leader = next(c.tid for c in rows if c.nr == 221)
    tids = r['details']['tids'][-2:]
    # The invalid clone in "threads" uses a static buffer, not MAP_STACK.
    clones = [c for c in rows if c.nr == 220 and c.result.startswith('Ok(')]
    require([c.result for c in clones] == [f'Ok({t})' for t in tids], 'stack workers')
    maps = [c for c in rows if c.nr == 222 and c.args[3] & MAP_STACK]
    reuse = r['case'] == 'futex'
    require(len(maps) == (1 if reuse else 2), 'pthread stack count')
    protections = [c for c in rows if c.nr == 226 and c.start > maps[0].stop]
    advice = [c for c in rows if c.nr == 233]
    attempts = [c for c in advice if c.args[2] == 0x66]
    discards = [c for c in advice if c.args[2] == 4]
    require('madvise unimplemented' not in part and
            len(attempts) == sum(c.args[2] == 3 for c in maps) and
            all(c.result == 'Err(EINVAL)' for c in attempts), 'stack guard advice')
    require(len(advice) == len(attempts) + len(discards) and
            len(discards) == len(tids) == 2, 'stack discard count')
    require(len(protections) == len(maps), 'stack guard fallback')

    bases = []
    for i, (mapping, protect) in enumerate(zip(maps, protections)):
        prot = mapping.args[2]
        require(mapping.tid == leader and (prot == 3 or i > 0 and prot == 0) and
                mapping.args == [0, GUARD + USABLE, prot, MAP_STACK | 0x22, (1 << 64)-1, 0]
                and mapping.result.startswith('Ok('), 'stack mmap')
        base = int(mapping.result[3:-1])
        require(base > 0 and base % PAGE == 0 and
                all(abs(base - other) >= GUARD + USABLE for other in bases), 'stack range')
        bases.append(base)
        if prot == 3:
            # glibc first probes MADV_GUARD_INSTALL on a writable stack.
            attempt = attempts[i]
            require(attempt.tid == leader and attempt.args[:2] == [base, GUARD] and
                    mapping.stop < attempt.start < attempt.stop < protect.start,
                    'stack guard request')
            expected = [base, GUARD, 0]
        else:
            # Once it remembers EINVAL it can reserve PROT_NONE directly.
            expected = [base + GUARD, USABLE, 3]
        require(protect.tid == leader and mapping.stop < protect.start and
                protect.args[:3] == expected and protect.result == 'Ok(0)' and
                protect.stop < clones[i].start, 'stack guard mprotect')
        proof(part, protect, 'GUARD', pid, base, GUARD)
        for c in rows:
            if c.start > mapping.stop and c.nr in (215, 222):
                addr = int(c.result[3:-1]) if c.nr == 222 and c.result.startswith('Ok(') else c.args[0]
                require(addr >= base + GUARD + USABLE or addr + c.args[1] <= base,
                        'stack replaced or unmapped')

    last_clear = -1
    for i, (tid, clone) in enumerate(zip(tids, clones)):
        base = bases[0 if reuse else i]
        sp, ptid, tls, ctid = clone.args[1:5]
        require(clone.tid == leader and sp % 16 == 0 and ptid == ctid and
                base + GUARD < sp < ptid < tls < base + GUARD + USABLE and
                (not reuse or last_clear < clone.start), 'clone stack')
        created = part.find(f'] OS156_CLONE pid={pid} tid={tid} ', clone.start, clone.stop)
        worker = [c for c in rows if c.tid == tid]
        require(created >= 0 and worker and created < worker[0].start and
                worker[-1].nr == 93, 'stack thread lifetime')
        drop = [c for c in discards if c.tid == tid]
        require(len(drop) == 1 and drop[0].stop < worker[-1].start, 'stack discard owner')
        # glibc 2.42-100 start_thread at 0x92988 sets FP = entry SP - 32.
        # 0x92c24 and 0x92e9c round down and retain 128 KiB below that page.
        size = ((sp - 32 - base) & -PAGE) - 0x20000
        require(size > GUARD and drop[0].args[:3] == [base, size, 4] and
                drop[0].result == 'Ok(0)', 'stack discard range')
        proof(part, drop[0], 'DECOMMIT', pid, base, size)
        last_clear = part.find(f'] OS156_CLEAR pid={pid} thread={tid} ', worker[-1].start,
                               worker[-1].stop)
        require(last_clear >= 0, 'stack thread exit')
    require(part.count('] OS156_GUARD ') == len(maps) and
            part.count('] OS156_DECOMMIT ') == len(discards), 'extra stack proof')


def controls(c):
    """The futex probe has one stack and two successive, distinct users."""
    pid = c.child('futex')
    kernel = 'kernel.log'
    log = c.files[c.root / 'cold1' / kernel]
    leader, base = re.findall(rb'OS156_CALL pid=' + pid +
                              rb' thread=(\d+) nr=233 args=\[(\w+), 10000, 66,', log)[0]
    actor = b'pid=' + pid + b' thread=' + leader
    result = b'OS156_RET ' + actor + b' nr=233 result='
    c.replace('guard-false-success', 'stack guard advice', kernel,
              result + b'Err(EINVAL)', result + b'Ok(0)')
    protect = b'OS156_CALL ' + actor + b' nr=226 args=[' + base + b', 10000, 0,'
    start = log.rindex(b'\n', 0, log.index(protect)) + 1
    end = log.index(b'\n', log.index(b'OS156_RET ' + actor + b' nr=226 ', start)) + 1
    require(log[start:end].count(b'] OS156_CALL ') == 1, 'interleaved guard fallback')
    c.replace('guard-missing', 'stack guard fallback', kernel, log[start:end], b'')
    c.replace('guard-range', 'stack guard mprotect', kernel,
              protect, protect.replace(b', 10000,', b', f000,'))
    c.regex('guard-no-proof', 'stack GUARD proof', kernel,
            rb'^[^\n]*\] OS156_GUARD ' + actor + rb' [^\n]+\n', lambda m: b'')
    c.regex('guard-pages', 'stack GUARD proof', kernel,
            rb'OS156_GUARD ' + actor + rb' [^\n]+ pages=16$', lambda m: m[0][:-2] + b'15')

    first, second = re.findall(rb'OS156_CLONE pid=' + pid + rb' tid=(\d+) ', log)
    for key, tid in (('discard-false-success', first), ('discard-reuse', second)):
        c.regex(key, 'stack DECOMMIT proof', kernel,
                rb'^[^\n]*\] OS156_DECOMMIT pid=' + pid + rb' thread=' + tid +
                rb' [^\n]+\n', lambda m: b'')
    c.regex('discard-range', 'stack discard range', kernel,
            rb'(OS156_CALL pid=' + pid + rb' thread=' + first +
            rb' nr=233 args=\[' + base + rb', )\w+, 4,', lambda m: m[1] + b'1000, 4,')
