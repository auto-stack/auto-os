"""Independent CPU0 execution, TG0 writes and Auto queue/timeout oracles."""
import re

from identity import require


# The normal run stops on the low task after the eighth receive race.
LIMITS = {"periodic": 39, "masked": 0, "early": 1, "lost": 1, "late": 7, "lowbad": 3, "corrupt": 15}
IRQ = "xtensa_cpu_do_interrupt(EXC_IRQ)"
FIELDS = "pc sp isr spins from to tick wakes result depth counter".split()
FRAME = re.compile("OS126 OWN FRAME" + "".join(rf" {k}=([0-9a-f]{{8}})" for k in FIELDS))


def writes(section):
    return [(int(a, 16), int(v, 16)) for a, v in re.findall(
        r"^memory_region_ops_write cpu 0 .*? addr 0x6001f0([0-9a-f]{2}) value 0x([0-9a-f]+) size 4 ",
        section, re.M)]


def irq_pc(section):
    m = re.fullmatch(r" level = 2, cintlevel = 0, pc = ([0-9a-f]{8}), a0 = [0-9a-f]{8}, "
                     r"ps = 00000000, intset = 00080000, intenable = 00080000, ccount = [0-9a-f]{8}",
                     section.split("\n", 1)[0])
    require(m, "expected unmasked CPU0 interrupt 19 at level 2")
    return int(m[1], 16)


def check_frame(line, n, pc, addr, late):
    match = FRAME.fullmatch(line)
    require(match, f"missing frame {n}")
    f = dict(zip(FIELDS, (int(value, 16) for value in match.groups())))
    round_id, step = divmod(n - 1, 5)
    # Phase 4 is deliberately not an alternation: the high task is
    # still sleeping and the interrupted low task must stay on CPU.
    src, dst, wakes = ((2, 1, 0), (1, 2, 1), (2, 1, 1), (1, 1, 1), (1, 2, 2))[step]
    require((f["from"], f["to"]) == (src, dst), f"dispatch {n}")
    bottom = addr["stacks"] + 4096 * (src - 1)
    require(bottom + 144 <= f["sp"] <= bottom + 4096 and (f["sp"] | f["isr"]) % 16 == 0
            and addr["irq_stack_bottom"] < f["isr"] <= addr["irq_stack_top"], f"stack {n}")
    deferred = step == 0
    region = "unlock" if deferred else ("low_spin" if src == 1 else "high_spin")
    require(f["pc"] == pc and addr[region + "_begin"] <= pc < addr[region + "_end"],
            f"wrong interrupted PC {n}")
    require(f["spins"] == 0 if deferred else f["spins"] > 1, f"progress {n}")
    require(0 < f["counter"] < 10000, f"counter overrun {n}")
    require((f["tick"], f["wakes"]) == ((65534 + n) & 65535, 2 * round_id + wakes), f"tick / wake count {n}")
    # Timeout -> late message enqueued, then the producer fills the last
    # slot. Direct handoff -> empty, including on the following tick.
    timeout = (step in (1, 2) and round_id % 2 == 0) or (late and n == 7)
    depth = (1 if step == 1 else 2) if timeout else 0
    result = -2 if step in (0, 2, 3) else -3
    if step == 1 and not timeout:
        result = 11 + round_id
    require((f["result"], f["depth"]) == (result & 0xffffffff, depth), f"result / depth {n}")
    return src, dst


def check(name, events, blocks, addr):
    sequence = ["os126_start", "os126_boot", "os126_schedule", "fn_choose", "port_observe",
                "task2", "task1", "os126_run", "os126_launch", "os126_restore", "os126_rfi",
                "high_task", "wait_pending", "timer_start"]
    pos = blocks.index("0x40000400:")
    for symbol in sequence:
        pos = blocks.index(f"0x{addr[symbol]:x}:", pos)
    own = blocks[blocks.index(f'0x{addr["os126_start"]:x}:'):]
    count = LIMITS[name]
    sections = own.split(IRQ)
    require(len(sections) == count + 1, f"{name}: IRQ count {len(sections)-1}")

    # Observe MMIO independently of guest counters. One counter load,
    # one alarm threshold, no stop/restart or task-side reprogramming.
    enable = 0xe0050400  # EN | INCREASE | AUTORELOAD | divider 40 | ALARM_EN
    setup = [(0, 0x50000), (0, 0x51000), (0x1c, 0), (0x18, 0), (0x20, 1),
             (0x10, 10000), (0x14, 0), (0x7c, 1), (0x70, 1), (0, enable)]
    require(writes(sections[0]) == setup, f"{name}: unexpected timer setup")

    # Find the TB ending in RFI. Each EXC_IRQ section must execute it
    # exactly once, except when the ISR traps an illegal early unlock.
    rfi = own.index(f'0x{addr["os126_rfi"]:x}:')
    last = own.rindex("\nIN:", 0, rfi)
    begin = int(re.search(r"\n0x([0-9a-f]+):", own[last:rfi+12])[1], 16)
    require(addr["os126_restore"] <= begin <= addr["os126_rfi"], "bad RFI block")
    saved = {1: addr["low_task"], 2: addr["high_task"]}
    targets = []
    races = []
    calls = {addr["fn_" + op]: op for op in ("tick", "send", "dispatch")}
    acks = switches = 0
    dst = 2
    trace = re.compile(r"^Trace 0: .*?\[[0-9a-f]+/([0-9a-f]+)/", re.M)
    for n, section in enumerate(sections):
        matches = list(trace.finditer(section))
        pcs = [int(block[1], 16) for block in matches]
        if n:
            pc = irq_pc(section)
            require(pcs and pcs[0] == addr["os126_vectors"] + 0x180, f"IRQ {n} vector")
            mmio = writes(section)
            if name == "early":
                require(addr["unlock_begin"] <= pc < addr["unlock_end"] and not mmio
                        and begin not in pcs, "expected ISR rejection before ACK or return")
                break
            expected = [(0x0c, 1 << 31), (0x7c, 1)]
            if name != "lost":
                expected.append((0, 0 if n == LIMITS["periodic"] else enable))
            require(begin in pcs, f"IRQ {n}: no return")
            before_rfi = section[:matches[pcs.index(begin)].start()]
            require(mmio == expected and writes(before_rfi) == mmio,
                    f"{name}: tick {n} capture / ACK / rearm {mmio}")
            # Count executions in the IRQ only, excluding task-mode sends
            # after RFI. Check the actual order independently of the UART.
            operations = [calls[x] for x in pcs[:pcs.index(begin)] if x in calls]
            order = ["tick", "dispatch"]
            if n % 5 == 2:
                send_first = n % 10 == 7 and name != "late"
                order.insert(0 if send_first else 1, "send")
                races.append({"irq": n, "calls": operations})
            require(operations == order, f"IRQ {n} Auto calls {operations}")
            acks += 1
            require(n <= len(events), f"missing frame {n}")
            src, dst = check_frame(events[n - 1], n, pc, addr, name == "late")
            switches += int(src != dst)
            saved[src] = pc
        # Match the actual next execution to the selected task's last saved PC.
        require(pcs.count(begin) == 1 and pcs[-1] != begin, f"IRQ {n} RFI execution")
        target = pcs[pcs.index(begin) + 1]
        require(target == saved[dst], f"IRQ {n} wrong return PC {target:08x}")
        targets.append(f"{target:08x}")

    if name == "masked":
        require(f'0x{addr["os126_timer_irq"]:x}:' not in own, "masked ISR reached")
        tail = ["OS126 OWN PENDING=1 COUNT=0", "OS126 OWN FAIL IRQ"]
    elif name == "early":
        tail = ["OS126 OWN FAIL EARLY IRQ"]
    else:
        deferred = (count + 4) // 5
        tail = [f"OS126 OWN TG0_T0={count:08x} ACK={acks:08x} DEFERRED={deferred:08x}"]
        if name == "periodic":
            tail += ["OS126 OWN CONTEXT=OK FIFO=OK RACES=OK", "OS126 OWN PASS"]
        else:
            reason = {"lost": "PERIOD", "late": "RACE", "lowbad": "CONTEXT LOW A13",
                      "corrupt": "CONTEXT HIGH A13"}[name]
            tail += [f"OS126 OWN FAIL {reason}"]
    require(events[acks:] == tail, f"{name}: unexpected result {events[acks:]}")
    return {"rfi2_targets": targets, "irqs": count, "acks": acks, "races": races,
            "switches": switches, "same_task": acks - switches,
            "restored_frames": max(0, len(targets) - 2), "counter_loads": 1}
