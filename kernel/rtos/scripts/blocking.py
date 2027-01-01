"""QEMU proof of synchronous blocking, serialized sends and absolute tick catch-up."""
import re

import batches
from identity import require
from periodic import IRQ, irq_pc, writes

PERIOD = batches.PERIOD
FIELDS = "count ticks irq soft from to pc sp result depth wakes".split()

# kind, total logical ticks, source, destination, high result, FIFO depth, wakes.
# Y = software switch, M = task send, I = hardware IRQ.
STEPS = [
    ("Y", 0, 2, 1, -2, 0, 0),
    ("M", 0, 1, 1, 41, 0, 1), ("Y", 0, 1, 2, 41, 0, 1),
    ("Y", 0, 2, 1, -2, 0, 1),
    ("M", 0, 1, 1, 45, 0, 2), ("Y", 0, 1, 2, 45, 0, 2),
    ("Y", 0, 2, 1, -2, 0, 2), ("I", 3, 1, 2, -3, 0, 3),
    ("Y", 3, 2, 1, -2, 0, 3), ("M", 5, 1, 1, 42, 0, 4), ("I", 7, 1, 2, 42, 0, 4),
    ("Y", 7, 2, 1, -2, 0, 4), ("M", 10, 1, 1, -3, 1, 5), ("I", 10, 1, 2, -3, 1, 5),
    ("Y", 10, 2, 1, -2, 0, 5), ("I", 12, 1, 1, -2, 0, 5), ("I", 13, 1, 2, -3, 0, 6),
    ("Y", 13, 2, 1, -2, 0, 6), ("M", 16, 1, 1, 44, 0, 7), ("I", 16, 1, 2, 44, 0, 7),
    ("Y", 16, 2, 1, -2, 0, 7), ("I", 18, 1, 1, -2, 0, 7), ("I", 19, 1, 2, -3, 0, 8),
]
# Expected executed entrypoints between successive physical IRQs.
# R includes initial launch, software returns and hardware returns.
CALLS = ["RWYRMYRWYRMYRSYRA", "TTTRWYRTTM", "TTRWYRTTTM", "RWWWYR", "TTR",
         "TRWYRTTTM", "RWYR", "TTR", "TR"]


def scenario(name):
    if name in batches.ORIGINS:
        return batches.scenario(name)
    steps, calls = STEPS.copy(), CALLS.copy()
    if name == "noyield":
        return [], ["RW"], ["OS126 OWN FAIL NO YIELD"]
    if name == "softbad":
        return steps[:3], ["RWYRMYR"], ["OS126 OWN FAIL SOFT FRAME"]
    if name == "skip":
        steps[7] = ("I", 2, 1, 1, -2, 0, 2)
        return steps[:8], calls[:1] + ["TT"], ["OS126 OWN FAIL TICK LOSS"]
    if name == "duplicate":
        steps[13] = ("I", 11, 1, 2, -3, 1, 5)
        return steps[:14], calls[:3] + ["T"], ["OS126 OWN FAIL TICK DUP"]
    if name == "stale":
        steps[12:14] = [("M", 10, 1, 1, 43, 0, 5), ("I", 10, 1, 2, 43, 0, 5)]
        return steps[:14], calls[:2] + ["TTRWYRMTTT", "R"], ["OS126 OWN FAIL RACE"]
    require(name == "own", "unknown blocking image")
    return steps, calls, ["OS126 OWN YIELD=10 IRQ=8 ACK=8 TICKS=19 WAKES=8 FIFO=43,empty",
                          "OS126 OWN PASS"]


def evidence(events, steps, addr, sections, name, clock):
    fields = FIELDS + batches.EXTRA if clock else FIELDS
    pattern = re.compile("OS126 OWN STEP ([YMIP])" + "".join(rf" {k}=([0-9a-f]{{8}})" for k in fields))
    spins = batches.SPINS[name] if clock else (5, 8)
    irq = soft = 0
    counts, targets = [], [addr["high_task"]]
    saved = {1: addr["low_task"]}
    for i, (kind, ticks, src, dst, result, depth, wakes) in enumerate(steps):
        match = pattern.fullmatch(events[i])
        require(match and match[1] == kind, f"step {i} expected {kind}")
        f = dict(zip(fields, (int(x, 16) for x in match.groups()[1:])))
        irq += int(kind == "I")
        actual = tuple(f[k] for k in FIELDS if k not in {"count", "pc", "sp"})
        require(actual == (ticks, irq, soft, src, dst, result & 0xffffffff, depth, wakes),
                f"step {i} state {f}")
        bottom = addr["stacks"] + (src - 1) * 4096
        require(bottom + 144 <= f["sp"] <= bottom + 4096 and f["sp"] % 16 == 0, f"stack {i}")
        if kind == "I":
            pc = irq_pc(sections[irq])
            region = "low_spin" if irq in spins else "unlock"
            require(pc == f["pc"] and addr[region+"_begin"] <= pc < addr[region+"_end"],
                    f"IRQ {irq} outside {region}")
        elif kind == "Y":
            require(f["pc"] == addr["yield_resume"] and f["count"] == 0, f"yield PC {i}")
            soft += 1
        else:
            require(f["pc"] == 0, "task call is not an interrupt")
        if clock:
            clock.observe(kind, f)
        elif kind != "Y":
            # Demand the actual count, even for failed images. IRQs 5 and
            # 8 follow fractional releases and must hit the original grid.
            boundary = STEPS[i][1]
            delta = f["count"] - boundary * PERIOD
            if not boundary:
                require(delta == 0, "clock advanced during initial handoff")
            elif kind == "I" and irq in (5, 8):
                require(0 <= delta < PERIOD // 10, f"alarm drift {delta}")
            else:
                require(PERIOD // 10 <= delta < PERIOD, f"wrong elapsed periods {i}: {delta}")
            counts.append(f["count"])
        if kind in ("I", "Y"):
            saved[src] = f["pc"]
            targets.append(saved[dst])
    require(counts == sorted(counts), "time reversed")
    if name in ("skip", "duplicate"):
        targets.pop()  # observation stopped before the rejected return
    return targets


def check(name, events, blocks, addr):
    steps, calls, tail = scenario(name)
    require(len(events) == len(steps)+len(tail) and events[len(steps):] == tail,
            f"{name}: incomplete or unexpected terminal {events[-2:]}")
    pos = blocks.index("0x40000400:")
    for key in ("os126_start", "os126_boot", "os126_schedule", "fn_choose", "port_observe",
                "task2", "task1", "os126_run", "os126_launch", "os126_restore", "os126_rfi", "high_task"):
        pos = blocks.index(f"0x{addr[key]:x}:", pos)
    own = blocks[blocks.index(f'0x{addr["os126_start"]:x}:'):]
    parts = own.split(IRQ)
    require(len(parts) == len(calls), "wrong physical IRQ count")
    clock = batches.Clock(name) if name in batches.ORIGINS else None
    targets = evidence(events, steps, addr, parts, name, clock)
    rfi = own.index(f'0x{addr["os126_rfi"]:x}:')
    start = own.rindex("\nIN:", 0, rfi)
    begin = int(re.search(r"\n0x([0-9a-f]+):", own[start:rfi+12])[1], 16)
    require(addr["os126_restore"] <= begin <= addr["os126_rfi"], "RFI block")
    ops = {addr["fn_wait"]: "W", addr["fn_sleep"]: "S", addr["fn_send"]: "M",
           addr["fn_tick"]: "T", addr["os126_yield"]: "Y", addr["timer_start"]: "A", begin: "R"}
    if clock:
        ops.update({addr["fn_advance"]: "B", addr["fn_dispatch"]: "D"})
    actual = []
    enable = 0xc0050400  # free-running, no automatic reload
    origin = clock.origin if clock else 0
    alarms = clock.alarms if clock else [PERIOD * k for k in (1, 4, 8, 11, 13, 14, 17, 19)]
    setup = [(0, 0x50000), (0, 0x51000), (0x1c, origin >> 32), (0x18, origin & 0xffffffff),
             (0x20, 1), (0x10, alarms[0] & 0xffffffff), (0x14, alarms[0] >> 32),
             (0x7c, 1), (0x70, 1), (0, enable)]
    for n, part in enumerate(parts):
        matches = list(re.finditer(r"^Trace 0: .*?\[[0-9a-f]+/([0-9a-f]+)/", part, re.M))
        pcs = [int(m[1], 16) for m in matches]
        order = "".join(ops.get(pc, "") for pc in pcs)
        require(order == calls[n], f"IRQ {n} execution {order}, expected {calls[n]}")
        actual.extend(pcs[i+1] for i, pc in enumerate(pcs) if pc == begin)
        mmio = [w for w in writes(part) if w != (0x0c, 1 << 31)]
        if not n:
            require(mmio == ([] if name in ("noyield", "softbad") else setup), "counter setup")
            continue
        require(pcs[0] == addr["os126_vectors"] + 0x180, f"vector {n}")
        expected = [(0x7c, 1)]
        if n == len(alarms):
            expected.append((0, 0))
        else:
            expected += [(0x14, alarms[n] >> 32), (0x10, alarms[n] & 0xffffffff), (0, enable)]
        require(mmio == expected, f"IRQ {n} absolute alarm or ACK {mmio}")
        if begin in pcs:
            after = part[matches[pcs.index(begin)].start():]
            require(all(w == (0x0c, 1 << 31) for w in writes(after)), "task reprogrammed clock")
    require(actual == targets, f"wrong return targets {actual} != {targets}")
    timing = clock.summary() if clock else {"ticks": sum(c.count("T") for c in calls)}
    return {**timing, "rfi2_targets": [f"{pc:08x}" for pc in actual], "calls_by_irq": calls,
            "irqs": len(parts)-1,
            "yields": sum(c.count("Y") for c in calls), "wakes": steps[-1][-1] if steps else 0}
