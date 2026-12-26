"""QEMU RV32 proof of synchronous blocking, preemption, catch-up and 54-bit counter wrap."""
import re

import batches
from audit_rv32 import require
import blocking as s3_blocking

IRQ_RV32 = "riscv_cpu_do_interrupt: hart:0, async:1,"
WRITE_RV32 = re.compile(r"addr 0x6001f0([0-9a-f]{2}) value 0x([0-9a-f]+) size 4 name 'timer\.esp\.timg'")


def irq_pc(section):
    m = re.search(r"epc:0x([0-9a-f]+)", section.splitlines()[0])
    require(m is not None, f"missing RV32 epc in {section[:120]}")
    return int(m[1], 16)


def writes(section):
    return [(int(off, 16), int(val, 16)) for off, val in WRITE_RV32.findall(section)]


def scenario(name):
    if name == "masked":
        return [], ["RWYRMYRWYRMYRSYRA"], ["OS126 OWN FAIL IRQ"]
    if name == "lowbad":
        steps = s3_blocking.STEPS[:18]
        calls = s3_blocking.CALLS[:5] + ["TRWYR"]
        return steps, calls, ["OS126 OWN FAIL CONTEXT LOW S3"]
    return s3_blocking.scenario(name)


def evidence(events, steps, addr, sections, name, clock):
    fields = s3_blocking.FIELDS + batches.EXTRA if clock else s3_blocking.FIELDS
    pattern = re.compile("OS126 OWN STEP ([YMIP])" + "".join(rf" {k}=([0-9a-f]{{8}})" for k in fields))
    spins = batches.SPINS[name] if clock else (5, 8)
    irq = soft = 0
    counts, targets = [], [addr["high_task"]]
    saved = {1: addr["low_task"]}
    for i, (kind, ticks, src, dst, result, depth, wakes) in enumerate(steps):
        match = pattern.fullmatch(events[i])
        require(match and match[1] == kind, f"step {i} expected {kind}, got {events[i] if i < len(events) else 'EOF'}")
        f = dict(zip(fields, (int(x, 16) for x in match.groups()[1:])))
        irq += int(kind == "I")
        actual = tuple(f[k] for k in s3_blocking.FIELDS if k not in {"count", "pc", "sp"})
        require(actual == (ticks, irq, soft, src, dst, result & 0xffffffff, depth, wakes),
                f"step {i} state {f}")
        bottom = addr["stacks"] + (src - 1) * 4096
        require(bottom + 160 <= f["sp"] <= bottom + 4096 and f["sp"] % 16 == 0, f"stack {i}")
        if kind == "I":
            pc = irq_pc(sections[irq])
            region = "low_spin" if irq in spins else "unlock"
            require(pc == f["pc"] and addr[region + "_begin"] <= pc < addr[region + "_end"],
                    f"IRQ {irq} PC 0x{pc:x} outside {region} [0x{addr[region+'_begin']:x}, 0x{addr[region+'_end']:x})")
        elif kind == "Y":
            require(f["pc"] == addr["yield_resume"] and f["count"] == 0, f"yield PC {i}")
            soft += 1
        else:
            require(f["pc"] == 0, "task call is not an interrupt")
        if clock:
            clock.observe(kind, f)
        elif kind != "Y":
            boundary = s3_blocking.STEPS[i][1]
            delta = f["count"] - boundary * s3_blocking.PERIOD
            if not boundary:
                require(delta == 0, "clock advanced during initial handoff")
            elif kind == "I" and irq in (5, 8):
                require(0 <= delta < s3_blocking.PERIOD // 10, f"alarm drift {delta}")
            else:
                require(s3_blocking.PERIOD // 10 <= delta < s3_blocking.PERIOD, f"wrong elapsed {i}: {delta}")
            counts.append(f["count"])
        if kind in ("I", "Y"):
            saved[src] = f["pc"]
            targets.append(saved[dst])
    require(counts == sorted(counts), "time reversed")
    if name in ("skip", "duplicate"):
        targets.pop()
    return targets


def check(name, events, blocks, addr):
    steps, calls, tail = scenario(name)
    require(len(events) == len(steps) + len(tail) and events[len(steps):] == tail,
            f"{name}: incomplete or unexpected terminal {events[-2:]}")
    pos = blocks.index("0x40000000:")
    for key in ("os126_start", "os126_boot", "os126_schedule", "fn_choose", "port_observe",
                "task2", "task1", "os126_run", "os126_launch", "os126_restore", "os126_mret", "high_task"):
        pos = blocks.index(f"0x{addr[key]:x}:", pos)
    own = blocks[blocks.index(f'0x{addr["os126_start"]:x}:'):]
    parts = own.split(IRQ_RV32)
    require(len(parts) == len(calls), f"{name}: wrong physical IRQ count {len(parts)-1} != {len(calls)-1}")
    clock = batches.Clock(name) if name in batches.ORIGINS else None
    targets = evidence(events, steps, addr, parts, name, clock)
    mret = own.index(f'0x{addr["os126_mret"]:x}:')
    start = own.rindex("\nIN:", 0, mret)
    begin = int(re.search(r"\n0x([0-9a-f]+):", own[start:mret+12])[1], 16)
    require(addr["os126_restore"] <= begin <= addr["os126_mret"], "mret block")
    ops = {addr["fn_wait"]: "W", addr["fn_sleep"]: "S", addr["fn_send"]: "M",
           addr["fn_tick"]: "T", addr["os126_yield"]: "Y", addr["timer_start"]: "A", begin: "R"}
    if clock:
        ops.update({addr["fn_advance"]: "B", addr["fn_dispatch"]: "D"})
    actual = []
    enable = 0xc0050400
    origin = clock.origin if clock else 0
    alarms = clock.alarms if clock else [s3_blocking.PERIOD * k for k in (1, 4, 8, 11, 13, 14, 17, 19)]
    setup = [(0, 0x50000), (0, 0x51000), (0x1c, origin >> 32), (0x18, origin & 0xffffffff),
             (0x20, 1), (0x10, alarms[0] & 0xffffffff), (0x14, alarms[0] >> 32),
             (0x7c, 1), (0x70, 1), (0, enable)]
    for n, part in enumerate(parts):
        matches = list(re.finditer(r"^Trace 0: .*?\[[0-9a-f]+/([0-9a-f]+)/", part, re.M))
        pcs = [int(m[1], 16) for m in matches]
        order = "".join(ops.get(pc, "") for pc in pcs)
        require(order == calls[n], f"{name} IRQ {n} execution {order}, expected {calls[n]}")
        actual.extend(pcs[i + 1] for i, pc in enumerate(pcs) if pc == begin and i + 1 < len(pcs))
        mmio = [w for w in writes(part) if w != (0x0c, 1 << 31)]
        if not n:
            require(mmio == ([] if name in ("noyield", "softbad") else setup), f"{name}: counter setup {mmio}")
            continue
        require(pcs[0] == addr["os126_vectors"] + 0x10, f"vector {n}: 0x{pcs[0]:x}")
        expected = [(0x7c, 1)]
        if n == len(alarms):
            expected.append((0, 0))
        else:
            expected += [(0x14, alarms[n] >> 32), (0x10, alarms[n] & 0xffffffff), (0, enable)]
        require(mmio == expected, f"{name} IRQ {n} alarm/ACK {mmio}")
        if begin in pcs:
            after = part[matches[pcs.index(begin)].start():]
            require(all(w == (0x0c, 1 << 31) for w in writes(after)), "task reprogrammed clock")
    if name not in ("masked", "lowbad"):
        require(actual == targets, f"{name}: wrong mret targets {actual} != {targets}")
    timing = clock.summary() if clock else {"ticks": sum(c.count("T") for c in calls)}
    return {**timing, "mret_targets": [f"{pc:08x}" for pc in actual], "calls_by_irq": calls,
            "irqs": len(parts) - 1, "yields": sum(c.count("Y") for c in calls),
            "wakes": steps[-1][-1] if steps else 0}
