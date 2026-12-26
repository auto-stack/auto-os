/* Primary QEMU workload. Task calls and IRQs share one time cursor and
 * the same Auto TCBs. No task is allowed to spin after publishing a wait. */
#include "context.h"

#define MASK54 ((UINT64_C(1) << 54) - 1)
#define HALF54 (UINT64_C(1) << 53)
#define START 65534u
#define QUANTUM 240000u
#define LAST_IRQ 8u

static volatile uint32_t irq_count, ack_count, ticks, clock_on;
static volatile uint32_t send_returned, spin_done, progress, request;
static uint64_t boundary = QUANTUM;

/* Both task-side accounting and the physical IRQ run under PS=2.
 * Read a coherent 54-bit TG0/T0 count. Never reload the counter. */
static uint64_t capture(void)
{
    if (ps_read() != 2) fail("CLOCK LOCK");
    TIMER(0x0c) = BIT(31);
    uint32_t budget = 1024;
    while ((TIMER(0x0c) & BIT(31)) && --budget) {}
    if (!budget) fail("CAPTURE");
    return (((uint64_t)TIMER(8) << 32) | TIMER(4)) & MASK54;
}

static inline int reached(uint64_t now)
{
    return ((now - boundary) & MASK54) < HALF54;
}

/* Commit each crossed deadline once, in order, even across the Auto
 * clock's 16-bit wrap. Do not dispatch partway through the batch. */
static void settle(uint64_t now)
{
    uint32_t budget = 64;
    while (reached(now)) {
        if (!budget--) fail("CATCHUP LIMIT");
        boundary = (boundary + QUANTUM) & MASK54;
#ifdef OS126_SKIP_TICK
        if (boundary == 2 * QUANTUM && irq_count == 1) continue;
#endif
        uint32_t value = checked(fn_tick());
        ++ticks;
        if (value != ((START + ticks) & 65535)) fail("CLOCK");
    }
}

typedef struct {
    char kind[2];
    uint32_t count, ticks, irq, soft, from, to, pc, sp, result, depth, wakes;
} Event;
static Event events[24];
static uint32_t used;

static void record(char kind, uint32_t count, uint32_t from, uint32_t to, uint32_t pc, uint32_t sp)
{
    if (used >= sizeof events / sizeof events[0]) fail("EVENTS");
    Event *e = &events[used++];
    e->kind[0] = kind;
    e->count = count;
    e->ticks = ticks;
    e->irq = irq_count;
    e->soft = soft_count;
    e->from = from;
    e->to = to;
    e->pc = pc;
    e->sp = sp;
    e->result = checked(fn_result(2));
    e->depth = checked(fn_depth());
    e->wakes = checked(fn_wakes(2));
}

void observe_yield(uint32_t id, Frame *frame)
{
    record('Y', 0, id, running, frame->pc, frame->a[1]);
}

static void report(void)
{
    interrupts(0);
    for (uint32_t i = 0; i < used; ++i) {
        Event *e = &events[i];
        uart("OS126 OWN STEP ");
        uart(e->kind);
#define FIELD(key) uart(" " #key "="); uart_hex(e->key)
        FIELD(count); FIELD(ticks); FIELD(irq); FIELD(soft);
        FIELD(from); FIELD(to); FIELD(pc); FIELD(sp);
        FIELD(result); FIELD(depth); FIELD(wakes);
#undef FIELD
        uart("\n");
    }
}

static _Noreturn void reject_run(const char *reason)
{
    report();
    fail(reason);
}

/* Publication -> switch is atomic. The outgoing frame retains the
 * original PS, not the interrupt mask of the scheduler itself. */
static void switch_locked(uint32_t prior)
{
    uint32_t id = running, seq = soft_count, sp = stack_pointer();
    volatile uint32_t local = 0xab120000u | seq;
    if (prior || lock_depth != 1 || ps_read() != 2) fail("SWITCH LOCK");
#ifdef OS126_NO_YIELD
    if (!seq) leave(prior);
    else
#endif
    if (os126_yield(prior, local)) reject_run("SOFT FRAME");
    if (seq == soft_count) reject_run("NO YIELD");
    if (ps_read() || lock_depth || running != id || sp != stack_pointer() ||
        local != (0xab120000u | seq)) fail("SOFT RETURN");
    guards();
}

/* Return the actual wake result to the caller. A nonblocking receive
 * with buffered data does not enter the switch path. */
static int task_wait(int delay, int sleep)
{
    uint32_t prior = enter();
    if (prior || lock_depth != 1) fail("NESTED BLOCK");
    if (clock_on) settle(capture());
    int result = checked(sleep ? fn_sleep(running, delay) : fn_wait(running, delay));
    if (result == -2) {
        switch_locked(prior);
        prior = enter();
        result = checked(fn_result(running));
        if (result == -2) fail("SPURIOUS WAKE");
    }
    leave(prior);
    return result;
}

/* Coalesce nested sends until the outermost restore. An already
 * pending timer owns the next dispatch and any remaining compensation. */
static void task_exit(uint32_t prior)
{
    if (lock_depth == 1 && request) {
        request = 0;
        if ((!clock_on || !(TIMER(0x78) & 1)) && checked(fn_dispatch()) != (int)running) {
            switch_locked(prior);
            return;
        }
    }
    leave(prior);
}

/* The count sampled under the lock defines the send's position in
 * time. Timeout wins at an already crossed boundary. An inner send
 * defers rescheduling until the outer section ends. */
static void task_send(uint32_t value)
{
    uint32_t prior = enter();
    uint64_t now = clock_on ? capture() : 0;
#ifdef OS126_STALE_SEND
    if (value != 43)
#endif
    settle(now);
    if (checked(fn_send(value, 0))) fail("SEND");
#ifdef OS126_STALE_SEND
    if (value == 43) settle(now);
#endif
    record('M', (uint32_t)now, running, running, 0, stack_pointer());
#ifdef OS126_BAD_SOFT
    if (value == 41) frames[1]->a[13] ^= 1;
#endif
    request = 1;
    task_exit(prior);
}

/* Program an absolute future boundary, including the fractional period
 * left at unlock. Re-check a deadline that passes during programming. */
static void rearm(void)
{
    for (unsigned attempt = 0; attempt < 4; ++attempt) {
        TIMER(0x14) = (uint32_t)(boundary >> 32);
        TIMER(0x10) = (uint32_t)boundary;
        TIMER(0) = FREE_RUNNING | ALARM;
        uint64_t check = capture();
        if (!reached(check) || (TIMER(0x78) & 1)) return;
        TIMER(0) = FREE_RUNNING;
        if (TIMER(0x78) & 1) return;
        settle(check);
    }
    fail("ALARM LATE");
}

Frame *os126_on_timer(Frame *f)
{
    uint32_t id = running;
    if (lock_depth || ps_read() != 2 || !(TIMER(0x78) & 1) ||
        TIMER(0) != FREE_RUNNING || irq_count >= LAST_IRQ) fail("IRQ STATE");
    check_stack(f, id, stack_pointer());
    frames[id - 1] = f;
    uint64_t now = capture();
    ++irq_count;
    TIMER(0x7c) = 1;
    __asm__ volatile("memw" ::: "memory");
    if ((TIMER(0x78) | TIMER(0x74)) & 1) fail("ACK");
    ++ack_count;
    uint32_t before = ticks;
    settle(now);
#ifdef OS126_DOUBLE_TICK
    if (before == ticks) {
        checked(fn_tick());
        ++ticks;
    }
#endif
    if (irq_count == LAST_IRQ) TIMER(0) = 0;
    else rearm();
    Frame *next = dispatch_frame();
    record('I', (uint32_t)now, id, running, f->pc, f->a[1]);
    if (irq_count == 1 && ticks != 3) reject_run("TICK LOSS");
    if (before > ticks || (irq_count == 3 && before != ticks)) reject_run("TICK DUP");
    spin_done = 1;
    return next;
}

/* Long sections use actual counter values, with a fractional tail.
 * Target 10% into a period and reject samples beyond 90%.
 * Poll sparsely to bound the amount of MMIO traffic in the trace. */
static void hold_until(uint32_t period)
{
    uint32_t target = period * QUANTUM + QUANTUM / 10;
    for (unsigned i = 0; i < 30000; ++i) {
        uint64_t now = capture();
        if (now >= target) {
            if (now >= target + 8 * (QUANTUM / 10) || !(TIMER(0x78) & 1)) {
                uart("OS126 OWN WINDOW target=");
                uart_hex(target);
                uart(" now=");
                uart_hex((uint32_t)now);
                uart(" status=");
                uart_hex(TIMER(0x78));
                uart("\n");
                reject_run("WINDOW");
            }
            return;
        }
        for (unsigned k = 0; k < 2048; ++k) __asm__ volatile("nop");
    }
    fail("TIMER STUCK");
}

static void long_section(uint32_t send_at, uint32_t message, uint32_t release)
{
    uint32_t outer = enter();
    uint32_t inner = enter();
    uint32_t before = irq_count;
    if (outer || inner != 2 || running != 1) fail("NEST");
    if (message) {
        hold_until(send_at);
        task_send(message);
    }
    hold_until(release);
    leave(inner);
    if (ps_read() != 2 || lock_depth != 1 || irq_count != before ||
        !(TIMER(0x78) & 1)) fail("EARLY");
    task_exit(outer);
    if (irq_count != before + 1 || ticks != release || ps_read() || running != 1)
        fail("RELEASE");
}

static void spin_to_alarm(uint32_t tag)
{
    spin_done = 0;
    int rc = low_spin(&progress, &spin_done, tag);
    if (rc || !spin_done || progress < 2 || running != 1 || ps_read()) fail("SPIN");
}

_Noreturn void low_task(void)
{
    volatile uint32_t local = 0x11223344;
    if (irq_count || ticks || soft_count != 1 || running != 1) fail("FIRST");
    task_send(41);
    if (irq_count || ticks || soft_count != 3 || local != 0x11223344 ||
        checked(fn_result(2)) != -2) fail("IMMEDIATE");
    send_returned = 1;
    uint32_t prior = enter();
    task_send(45);
    if (soft_count != 3 || ps_read() != 2 || !request) fail("NESTED SEND");
    task_exit(prior);
    if (soft_count != 5 || irq_count || ticks || request) fail("OUTER SEND");
    send_returned = 2;
    clock_on = 1;
    timer_start(FREE_RUNNING, QUANTUM);
    long_section(0, 0, 3);       /* sleep deadline 3, across 65535 -> 0 */
    long_section(5, 42, 7);      /* message before deadline 6 */
    long_section(10, 43, 10);    /* message after deadline 9 */
    long_section(0, 0, 12);      /* still blocked, next alarm at 13 */
    spin_to_alarm(19);
    long_section(16, 44, 16);    /* direct handoff before deadline 17 */
    long_section(0, 0, 18);      /* old deadline must not wake new wait */
    spin_to_alarm(27);
    fail("LOW END");
}

static void expect(int sleep, int delay, int result, int wakes, uint32_t tick, int depth)
{
    volatile uint32_t local = 0x55667788;
    int got = task_wait(delay, sleep);
    uint32_t prior = enter();
    if (prior || local != 0x55667788 || running != 2 || ticks != tick ||
        checked(fn_wakes(2)) != wakes) reject_run("WAKE");
    if (got != result || checked(fn_depth()) != depth) reject_run("RACE");
    leave(prior);
}

_Noreturn void high_task(void)
{
    expect(0, 3, 41, 1, 0, 0);
    if (irq_count || soft_count != 2 || send_returned) fail("HANDOFF");
    expect(0, 3, 45, 2, 0, 0);
    if (irq_count || soft_count != 4 || send_returned != 1) fail("OUTER HANDOFF");
    expect(1, 3, -3, 3, 3, 0);
    if (send_returned != 2) fail("SLEEP");
    expect(0, 3, 42, 4, 7, 0);
    expect(0, 2, -3, 5, 10, 1);
    if (task_wait(0, 0) != 43 || task_wait(0, 0) != -1) fail("LATE FIFO");
    expect(0, 3, -3, 6, 13, 0);
    expect(0, 4, 44, 7, 16, 0);
    expect(0, 3, -3, 8, 19, 0);
    if (soft_count != 10 || irq_count != LAST_IRQ || ack_count != LAST_IRQ ||
        checked(fn_dispatch()) != 2 || (TIMER(0) & BIT(31))) fail("FINAL");
    guards();
    report();
    uart("OS126 OWN YIELD=10 IRQ=8 ACK=8 TICKS=19 WAKES=8 FIFO=43,empty\n");
    uart("OS126 OWN PASS\n");
    for (;;) __asm__ volatile("nop");
}
