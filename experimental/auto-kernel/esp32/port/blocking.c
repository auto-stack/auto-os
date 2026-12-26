/* Primary QEMU workload. Task calls and IRQs share one time cursor and
 * the same Auto TCBs. No task is allowed to spin after publishing a wait. */
#include "context.h"
#include "clock54.h"

#define START 65534u
/* Two diagnostic phases and continuation delays exercise the same port.
 * Leave time for a complete task handoff in the polling scenario. */
#ifdef OS126_WRAP_MASKED
#define OS126_BATCH
#define CONTINUATION (QUANTUM / 3)
#define ORIGIN ((UINT64_C(1) << 54) - 196u * QUANTUM - QUANTUM / 2)
#define LAST_IRQ 10u
#define SWITCHES 6u
#elif defined(OS126_BATCH)
#define CONTINUATION (QUANTUM / 10)
#define ORIGIN ((UINT64_C(1) << 54) - 131u * QUANTUM - QUANTUM / 2)
#define LAST_IRQ 11u
#define SWITCHES 5u
#else
#define CONTINUATION (QUANTUM / 10)
#define ORIGIN UINT64_C(0)
#define LAST_IRQ 8u
#define SWITCHES 10u
#endif

static volatile uint32_t irq_count, ack_count, clock_on;
static volatile uint32_t spin_done, progress, request;
static uint64_t boundary = (ORIGIN + QUANTUM) & MASK54;
static volatile uint64_t ticks;
#ifdef OS126_BATCH
static uint64_t arm_sample;
#else
static volatile uint32_t send_returned;
#endif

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

/* boundary is the first UNPAID tick, even while a short continuation
 * alarm is armed. Consume a single snapshot, never chase a moving clock.
 * A task must settle through its own timestamp before changing a TCB.
 * Auto visits at most two outstanding deadlines even for a full lap. */
static void settle(uint64_t now, int in_irq)
{
    uint64_t elapsed = (now - (boundary - QUANTUM)) & MASK54;
    if (elapsed >= HALF54) fail("CLOCK RANGE");
    if (elapsed < QUANTUM) return;
    if (elapsed >= 5 * QUANTUM) {
        uint64_t count;
        if (in_irq && elapsed >= (IRQ_BATCH + 1) * QUANTUM) {
            count = IRQ_BATCH;
            boundary = (boundary + IRQ_BATCH * QUANTUM) & MASK54;
        } else {
            uint32_t fraction;
            count = periods(elapsed, &fraction);
            boundary = (now - fraction + QUANTUM) & MASK54;
        }
        int32_t value = checked(fn_advance(count & 65535, count >= 65536));
        ticks += count;
        if (value != ((START + ticks) & 65535)) fail("BATCH CLOCK");
        return;
    }
    /* Preserve tick-by-tick execution for ordinary interrupts. */
    while (reached(now, boundary)) {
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
#ifdef OS126_BATCH
    uint32_t hi, next_hi, next_lo, arm_hi, arm_lo, wake_tick;
#endif
    uint32_t count, ticks, irq, soft, from, to, pc, sp, result, depth, wakes;
} Event;
static Event events[24];
static uint32_t used;

static void record(char kind, uint64_t count, uint32_t from, uint32_t to, uint32_t pc, uint32_t sp)
{
    if (used >= sizeof events / sizeof events[0]) fail("EVENTS");
    Event *e = &events[used++];
    e->kind[0] = kind;
    e->count = (uint32_t)count;
#ifdef OS126_BATCH
    e->wake_tick = checked(fn_wake_tick(2));
    e->hi = count >> 32;
    e->next_hi = boundary >> 32;
    e->next_lo = boundary;
    e->arm_hi = arm_sample >> 32;
    e->arm_lo = arm_sample;
#endif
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
#ifdef OS126_BATCH
        FIELD(hi); FIELD(next_hi); FIELD(next_lo); FIELD(arm_hi); FIELD(arm_lo); FIELD(wake_tick);
#endif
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

/* Return the actual wake result to the caller. A nonblocking receive
 * may still need to preempt the caller if it caught up a timeout. */
static int task_wait(int delay, int sleep)
{
    uint32_t prior = enter();
    if (prior || lock_depth != 1) fail("NESTED BLOCK");
    uint64_t before = ticks;
    uint64_t now = clock_on ? capture() : 0;
    if (clock_on) settle(now, 0);
    int result = checked(sleep ? fn_sleep(running, delay) : fn_wait(running, delay));
    if (result == -2) {
        switch_locked(prior);
        prior = enter();
        result = checked(fn_result(running));
        if (result == -2) fail("SPURIOUS WAKE");
    } else if (before != ticks) {
        /* A poll may settle a higher-priority timeout between IRQs. */
        record('P', now, running, running, 0, stack_pointer());
        request = 1;
        task_exit(prior);
        return result;
    }
    leave(prior);
    return result;
}

/* The count sampled under the lock defines the send's position in
 * time. Timeout wins at an already crossed boundary. An inner send
 * defers rescheduling until the outer section ends. */
static void task_send(uint32_t value)
{
    uint32_t prior = enter();
    uint64_t now = clock_on ? capture() : 0;
    if (clock_on) {
#ifdef OS126_STALE_SEND
        if (value != 43)
#endif
            settle(now, 0);
    }
    if (checked(fn_send(value, 0))) fail("SEND");
#ifdef OS126_STALE_SEND
    if (value == 43) settle(now, 0);
#endif
    record('M', now, running, running, 0, stack_pointer());
#ifdef OS126_BAD_SOFT
    if (value == 41) frames[1]->a[13] ^= 1;
#endif
    request = 1;
    task_exit(prior);
}

/* A late programming attempt must not start another batch on this IRQ
 * stack. Schedule a short continuation without moving the accounting grid.
 * The next interrupt re-samples time, so a task that already caught up
 * between batches will not cause a duplicate tick. */
static void rearm(void)
{
    uint64_t now = capture();
    for (unsigned attempt = 0; attempt < 4; ++attempt) {
        uint64_t target = reached(now, boundary) ?
                          (now + CONTINUATION) & MASK54 : boundary;
#ifdef OS126_BATCH
        arm_sample = now;
#endif
        TIMER(0x14) = (uint32_t)(target >> 32);
        TIMER(0x10) = (uint32_t)target;
        TIMER(0) = FREE_RUNNING | ALARM;
        now = capture();
        if (!reached(now, target) || (TIMER(0x78) & 1)) return;
        TIMER(0) = FREE_RUNNING;
        if (TIMER(0x78) & 1) return;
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
    uint64_t before = ticks;
    settle(now, 1);
    if (ticks - before > IRQ_BATCH) fail("IRQ BUDGET");
#ifdef OS126_DOUBLE_TICK
    if (before == ticks) {
        checked(fn_tick());
        ++ticks;
    }
#endif
    if (irq_count == LAST_IRQ) TIMER(0) = 0;
    else rearm();
    Frame *next = dispatch_frame();
    record('I', now, id, running, f->pc, f->a[1]);
#ifndef OS126_BATCH
    if (irq_count == 1 && ticks != 3) reject_run("TICK LOSS");
    if (before > ticks || (irq_count == 3 && before != ticks)) reject_run("TICK DUP");
#endif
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
        uint64_t now = (capture() - ORIGIN) & MASK54;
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
    uint64_t expected = ticks + IRQ_BATCH;
    if (expected > release) expected = release;
    task_exit(outer);
    if (irq_count != before + 1 || ticks != expected || ps_read() || running != 1)
        fail("RELEASE");
}

static void spin_to_alarm(uint32_t tag)
{
    spin_done = 0;
    int rc = low_spin(&progress, &spin_done, tag);
    if (rc || !spin_done || progress < 2 || running != 1 || ps_read()) fail("SPIN");
}

#ifdef OS126_BATCH
/* The low task really runs between two IRQs. Finish the outstanding
 * ticks at the send's sample, then keep the outer mask until the
 * continuation is pending. It must ACK without consuming a second tick. */
static void between_batches(uint32_t message, uint32_t at)
{
    uint32_t prior = enter();
    uint32_t before = irq_count;
    if (prior || ticks + 66 != at || (TIMER(0x78) & 1)) fail("INTERLEAVE");
    task_send(message);
    if (ticks != at || !request) fail("SEND TIME");
    unsigned budget = 100000;
    while (!(TIMER(0x78) & 1) && --budget) {}
    if (!budget) fail("NO CONTINUATION");
    task_exit(prior);
    if (irq_count != before + 1 || ticks != at || ps_read() || running != 1)
        fail("CONTINUATION");
}
#endif

_Noreturn void low_task(void)
{
#ifdef OS126_BATCH
    if (irq_count || ticks || soft_count != 1 || running != 1) fail("FIRST");
    clock_on = 1;
    arm_sample = ORIGIN;
    timer_start(FREE_RUNNING, ORIGIN, boundary);
    long_section(0, 0, 130);
#ifdef OS126_WRAP_MASKED
    /* A nonblocking empty poll pays the last 66 ticks. The high task
     * must run and re-block before this call can return to the low one. */
    if (task_wait(0, 0) != -1 || irq_count != 1 || soft_count != 3 ||
        ticks != 130 || checked(fn_result(2)) != -2) reject_run("POLL DISPATCH");
#else
    spin_to_alarm(11);           /* continuation 64 -> 128 */
#endif
    spin_to_alarm(12);           /* IRQ pays 2, or 0 after the poll */
    spin_to_alarm(13);           /* grid 131 */
    spin_to_alarm(14);           /* regular alarm at 132 */
    long_section(0, 0, 262);     /* IRQ pays 64, 66 still owed */
    between_batches(71, 262);    /* deadline reached -> timeout and enqueue */
    long_section(0, 0, 392);
    between_batches(72, 392);    /* before deadline -> direct delivery */
    spin_to_alarm(15);           /* cancelled deadline at 393 */
    spin_to_alarm(16);           /* new wait expires at 394 */
#else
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
    timer_start(FREE_RUNNING, ORIGIN, boundary);
    long_section(0, 0, 3);       /* sleep deadline 3, across 65535 -> 0 */
    long_section(5, 42, 7);      /* message before deadline 6 */
    long_section(10, 43, 10);    /* message after deadline 9 */
    long_section(0, 0, 12);      /* still blocked, next alarm at 13 */
    spin_to_alarm(19);
    long_section(16, 44, 16);    /* direct handoff before deadline 17 */
    long_section(0, 0, 18);      /* old deadline must not wake new wait */
    spin_to_alarm(27);
#endif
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
#ifdef OS126_BATCH
    expect(1, 129, -3, 1, 130, 0);
    expect(0, 2, -3, 2, 132, 0);
#ifdef OS126_WRAP_MASKED
    /* The first unpaid deadline after wrap is inside the 66-tick batch. */
    expect(0, 65, -3, 3, 262, 1);
#else
    expect(0, 130, -3, 3, 262, 1);
#endif
    if (task_wait(0, 0) != 71 || task_wait(0, 0) != -1) fail("BATCH FIFO");
    expect(0, 131, 72, 4, 392, 0);
    expect(0, 2, -3, 5, 394, 0);
#else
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
#endif
    if (soft_count != SWITCHES || irq_count != LAST_IRQ || ack_count != LAST_IRQ ||
        checked(fn_dispatch()) != 2 || (TIMER(0) & BIT(31))) fail("FINAL");
    guards();
    report();
#ifdef OS126_WRAP_MASKED
    uart("OS126 OWN YIELD=6 IRQ=10 ACK=10 TICKS=394 WAKES=5 FIFO=71,empty\n");
#elif defined(OS126_BATCH)
    uart("OS126 OWN YIELD=5 IRQ=11 ACK=11 TICKS=394 WAKES=5 FIFO=71,empty\n");
#else
    uart("OS126 OWN YIELD=10 IRQ=8 ACK=8 TICKS=19 WAKES=8 FIFO=43,empty\n");
#endif
    uart("OS126 OWN PASS\n");
    for (;;) __asm__ volatile("nop");
}
