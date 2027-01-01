"""Independent timeline for the two long-mask counter origins."""
from identity import require

TURN = 1 << 54
PERIOD = 240000
ORIGINS = {name: TURN - period * PERIOD - PERIOD // 2
           for name, period in (("batch", 131), ("wrap", 196))}
EXTRA = "hi next_hi next_lo arm_hi arm_lo wake_tick".split()
SPINS = {"batch": {2, 3, 4, 5, 10, 11}, "wrap": {2, 3, 4, 9, 10}}

# kind, paid ticks, source, destination, result, FIFO depth, wakes.
STEPS = [
    ("Y", 0, 2, 1, -2, 0, 0),
    ("I", 64, 1, 1, -2, 0, 0), ("I", 128, 1, 1, -2, 0, 0),
    ("I", 130, 1, 2, -3, 0, 1), ("Y", 130, 2, 1, -2, 0, 1),
    ("I", 131, 1, 1, -2, 0, 1), ("I", 132, 1, 2, -3, 0, 2),
    ("Y", 132, 2, 1, -2, 0, 2),
    ("I", 196, 1, 1, -2, 0, 2), ("M", 262, 1, 1, -3, 1, 3),
    ("I", 262, 1, 2, -3, 1, 3), ("Y", 262, 2, 1, -2, 0, 3),
    ("I", 326, 1, 1, -2, 0, 3), ("M", 392, 1, 1, 72, 0, 4),
    ("I", 392, 1, 2, 72, 0, 4), ("Y", 392, 2, 1, -2, 0, 4),
    ("I", 393, 1, 1, -2, 0, 4), ("I", 394, 1, 2, -3, 0, 5),
]
# B = Auto bulk advance, D = Auto dispatch. IRQs 6 and 8 return to the
# low task before the second advance and its send. No tick on ACK 7 or 9.
CALLS = ["DRSYDRA", "BDR", "BDR", "TTDRWYDR", "TDR", "TDRWYDR",
         "BDRBM", "DRWWWYDR", "BDRBM", "DRWYDR", "TDR", "TDRD"]
TAIL = ["OS126 OWN YIELD=5 IRQ=11 ACK=11 TICKS=394 WAKES=5 FIFO=71,empty", "OS126 OWN PASS"]


def scenario(name):
    if name == "batch":
        return STEPS, CALLS, TAIL
    # The low task polls an empty queue between IRQ 1 and IRQ 2. It must
    # be preempted synchronously even though the poll itself never blocks.
    steps = STEPS[:2] + [
        ("P", 130, 1, 1, -3, 0, 1), ("Y", 130, 1, 2, -3, 0, 1),
        ("Y", 130, 2, 1, -2, 0, 1), ("I", 130, 1, 1, -2, 0, 1),
    ] + STEPS[5:]
    calls = CALLS[:1] + ["BDRBWDYDRWYDR", "DR"] + CALLS[4:]
    return steps, calls, ["OS126 OWN YIELD=6 IRQ=10 ACK=10 TICKS=394 WAKES=5 FIFO=71,empty", TAIL[1]]


class Clock:
    """Reconstruct elapsed counts on a linear timeline, separately from the guest cursor."""
    def __init__(self, name):
        self.origin = ORIGINS[name]
        # Record the actual time of each wake inside Auto, including the
        # deadline *inside* the 66-tick send batch after masked wrap.
        self.deadlines = [129, 132, 197 if name == "wrap" else 262, 392, 394]
        self.alarms = [self.origin + PERIOD]
        self.paid = self.previous = self.wraps = 0
        self.irq_batches = []
        self.task_batches = []
        self.polls = []
        self.poll_expected = name == "wrap"
        self.long_irqs = (1, 5, 7) if self.poll_expected else (1, 6, 8)
        self.guard = PERIOD // (3 if self.poll_expected else 10)
        self.last = 10 if self.poll_expected else 11
        self.arm = 0

    def observe(self, kind, f):
        def wide(hi, lo):
            require(f[hi] < 1 << 22, f"out of range {hi}")
            return (f[hi] << 32) | f[lo]

        raw = wide("hi", "count")
        cursor = wide("next_hi", "next_lo")
        armed_at = wide("arm_hi", "arm_lo")
        wakes = f["wakes"]
        stamp = (65534 + self.deadlines[wakes - 1]) % 65536 if wakes else 0xffffffff
        require(f["wake_tick"] == stamp, f"wrong wake timestamp for wake {wakes}")
        irq = f["irq"]
        if kind == "Y":
            require(raw == 0 and armed_at == self.arm, "yield changed clock")
        else:
            now = (raw - self.origin) % TURN
            require(self.previous <= now < 395 * PERIOD, "time reversed or wrong wrap")
            if raw < (self.origin + self.previous) % TURN:
                self.wraps += 1
            self.previous = now
            elapsed, phase = divmod(now, PERIOD)
            owed = elapsed - self.paid
            lag = now - (self.alarms[-1] - self.origin) % TURN
            if kind in ("M", "P"):
                require(lag < 0 and armed_at == self.arm, "task call outside continuation gap")
                if kind == "M":
                    self.task_batches.append(owed)
                else:
                    self.polls.append(owed)
                self.paid = elapsed
            else:
                require(lag >= 0, f"early IRQ {irq}")
                if irq in self.long_irqs:
                    require(owed == 130 and phase >= PERIOD // 10, f"short mask {irq}")
                else:
                    require(lag < PERIOD // 10, f"late IRQ {irq}")
                batch = min(owed, 64)
                self.irq_batches.append(batch)
                self.paid += batch
                if irq < self.last:
                    arm = (armed_at - self.origin) % TURN
                    require(now <= arm < (elapsed + 1) * PERIOD, f"rearm sample {irq}")
                    self.arm = armed_at
                    target = arm + self.guard if owed > batch else (self.paid + 1) * PERIOD
                    self.alarms.append((self.origin + target) % TURN)
                else:
                    require(self.arm == armed_at, "unexpected final rearm")
        require(f["ticks"] == self.paid, f"wrong batch at IRQ {irq}")
        require(cursor == (self.origin + (self.paid + 1) * PERIOD) % TURN,
                f"unpaid boundary lost at IRQ {irq}")

    def summary(self):
        first = [64, 0] if self.poll_expected else [64, 64, 2]
        require(self.polls == ([66] if self.poll_expected else []), "poll compensation")
        require(self.wraps == 1 and self.irq_batches == first + [1, 1, 64, 0, 64, 0, 1, 1]
                and self.task_batches == [66, 66] and self.paid == 394, "incomplete catch-up")
        return {"wake_offsets": self.deadlines, "ticks": self.paid,
                "counter_wraps": self.wraps, "origin": self.origin,
                "irq_batches": self.irq_batches, "send_batches": self.task_batches,
                "poll_batches": self.polls, "alarms": self.alarms}
