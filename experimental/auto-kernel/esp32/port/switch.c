#include <stddef.h>
#include "kernel.h"
#include "machine.h"

/* Layout shared with entry.S. call0 has no live register windows. */
typedef struct {
    uint32_t a[16], pc, ps, sar, lbeg, lend, lcount;
    uint32_t scompare1, br, acclo, acchi, m[4], threadptr, pad;
} Frame;
_Static_assert(sizeof(Frame) == 128 && offsetof(Frame, pc) == 64 &&
               offsetof(Frame, threadptr) == 120, "entry.S frame");

typedef struct {
    volatile uint32_t guard;
    uint32_t words[991];
    Frame initial;
} Stack;
_Static_assert(sizeof(Stack) == 4096, "task stack");
#define GUARD 0xace12655u
static _Alignas(16) Stack stacks[2];
static Frame *frames[2];
#define ROUNDS 8u
/* High blocks for two ticks waiting for a message, then sleeps for
 * three. Stop one tick before the final sleep deadline, on the low task. */
#define CYCLE 5u
#define TICKS (ROUNDS * CYCLE - 1)
#define TAG(n) ((n) + 8u)
static volatile uint32_t running, irq_count, progress[2], resumed[2];
static volatile uint32_t lock_depth, deferred, ack_count;
extern uint32_t irq_stack_bottom[], irq_stack_top[];
extern char low_spin_begin[], low_spin_end[], high_spin_begin[], high_spin_end[];
extern char unlock_begin[], unlock_end[];
extern int low_spin(volatile uint32_t *, volatile uint32_t *, uint32_t);
extern int high_spin(volatile uint32_t *, volatile uint32_t *, uint32_t);
extern _Noreturn void os126_launch(Frame *first);

typedef struct {
    uint32_t pc, sp, isr_sp, from, to, iterations;
    uint32_t tick, wakes, depth, result, counter;
} Sample;
static volatile Sample samples[TICKS];

static uint32_t enter(void)
{
    uint32_t prior = lock_irq();
    ++lock_depth;
    return prior;
}

static void leave(uint32_t prior)
{
    if (!lock_depth || ps_read() != 2) fail("LOCK");
    --lock_depth;
    unlock_irq(prior);
}

static inline uint32_t stack_pointer(void)
{
    uint32_t sp;
    __asm__ volatile("mov %0, a1" : "=a"(sp));
    return sp;
}

static void guards(void)
{
    if (stacks[0].guard != GUARD || stacks[1].guard != GUARD ||
        *(volatile uint32_t *)irq_stack_bottom != GUARD) fail("GUARD");
}

static int32_t checked(a2x_result r)
{
    if (r.trap || port_fault) fail("KERNEL");
    return r.value;
}

/* A frame address is a port resource. Only Auto selects the next task. */
static Frame *dispatch_frame(void)
{
    int32_t next = checked(fn_dispatch());
    if (next < 1 || next > 2) fail("DISPATCH");
    running = next;
    return frames[next - 1];
}

/* One uninterrupted counter. Only ALARM_EN is re-armed, never LOAD or
 * the counter enable. Keep the stop outside the measured interval. */
static void acknowledge(uint32_t n)
{
    uint32_t cfg = TIMER(0);
    if (cfg != PERIODIC || TIMER(0x10) != PERIOD ||
        !(TIMER(0x78) & 1)) fail("IRQ SOURCE");
    /* Capture without reloading. The counter must already be in its
     * next period, even when the IRQ was deferred by the outer lock. */
    TIMER(0x0c) = BIT(31);
    uint32_t budget = 1024;
    while ((TIMER(0x0c) & BIT(31)) && --budget) {}
    uint32_t counter = TIMER(0x04);
    if (!budget || TIMER(0x08) != 0 || counter >= PERIOD) fail("OVERRUN");
    samples[n - 1].counter = counter;
    TIMER(0x7c) = 1;
    __asm__ volatile("memw" ::: "memory");
    if ((TIMER(0x74) | TIMER(0x78)) & 1) fail("IRQ ACK");
    ++ack_count;
    if (n == TICKS) {
        TIMER(0) = 0;
    } else {
#ifndef OS126_NO_REARM
        TIMER(0) = cfg | ALARM;
#endif
    }
    __asm__ volatile("memw" ::: "memory");
}

static void check_frame(Frame *f, uint32_t id, uint32_t n, uint32_t isr_sp)
{
    guards();
    Stack *stack = &stacks[id - 1];
    if ((uint32_t)f < (uint32_t)stack + 16 || (uint32_t)(f + 1) > (uint32_t)(stack + 1) ||
        f->a[1] != (uint32_t)(f + 1) || ((f->a[1] | isr_sp) & 15) ||
        isr_sp <= (uint32_t)irq_stack_bottom || isr_sp > (uint32_t)irq_stack_top || f->ps != 0)
        fail("STACK");
    if (n % CYCLE == 1) {
        if (id != 2 || f->pc < (uint32_t)unlock_begin || f->pc >= (uint32_t)unlock_end ||
            deferred != n / CYCLE + 1 || checked(fn_depth()) != 0 || checked(fn_result(2)) != -2)
            fail("DEFERRED");
        return;
    }
    uint32_t begin = (uint32_t)(id == 1 ? low_spin_begin : high_spin_begin);
    uint32_t end = (uint32_t)(id == 1 ? low_spin_end : high_spin_end);
    uint32_t tag = TAG(n);
    if (f->pc < begin || f->pc >= end || progress[id - 1] <= 1 ||
        f->sar != tag || f->scompare1 != tag || f->lcount != tag ||
        f->lbeg != tag + 32 || f->lend != tag + 64 ||
        f->a[8] != tag || f->a[13] != tag + 13)
        fail("INTERRUPTED FRAME");
}

/* Each group: blocked receive, deadline race, blocked sleep, still
 * asleep (low continues), then sleep expiry. These are test stimuli, not task selection. */
Frame *os126_on_timer(Frame *frame)
{
    uint32_t id = running;
    uint32_t n = irq_count + 1;
    if (ps_read() != 2 || n > TICKS || id < 1 || id > 2) fail("IRQ STATE");
    if (lock_depth) {
        if ((TIMER(0x78) & 1) && lock_depth == 1) fail("EARLY IRQ");
        fail("LOCK");
    }
    acknowledge(n);
    uint32_t sp = stack_pointer();
    check_frame(frame, id, n, sp);
    frames[id - 1] = frame;
    volatile Sample *s = &samples[n - 1];
    s->pc = frame->pc;
    s->sp = frame->a[1];
    s->isr_sp = sp;
    s->from = id;
    s->iterations = n % CYCLE == 1 ? 0 : progress[id - 1];

    int32_t msg = 11 + n / CYCLE;
    int first = n % CYCLE == 2 && ((n / CYCLE) & 1);
#ifdef OS126_LATE_SEND
    if (n == CYCLE + 2) first = 0;
#endif
    if (first && checked(fn_send(msg, 2)) != 0) fail("ISR SEND");
    s->tick = checked(fn_tick());
    if (n % CYCLE == 2 && !first && checked(fn_send(msg, 2)) != 0) fail("ISR SEND");
    s->wakes = checked(fn_wakes(2));
    s->depth = checked(fn_depth());
    s->result = checked(fn_result(2));
    if (s->tick != ((65534u + n) & 65535u)) fail("TICK");
    Frame *next = dispatch_frame();
    s->to = running;
    irq_count = n;
    resumed[running - 1] = 1;
#ifdef OS126_BREAK_LOW
    if (n == 3) next->a[13] ^= 1;  /* corrupt the first low frame */
#elif defined(OS126_BREAK_FRAME)
    if (n == 3 * CYCLE) next->a[13] ^= 1;  /* corrupt the suspended high task */
#endif
    return next;
}

static void print_sample(const volatile Sample *s)
{
    uart("OS126 OWN FRAME pc=");
    uart_hex(s->pc);
    uart(" sp=");
    uart_hex(s->sp);
    uart(" isr=");
    uart_hex(s->isr_sp);
    uart(" spins=");
    uart_hex(s->iterations);
    uart(" from=");
    uart_hex(s->from);
    uart(" to=");
    uart_hex(s->to);
    uart(" tick=");
    uart_hex(s->tick);
    uart(" wakes=");
    uart_hex(s->wakes);
    uart(" result=");
    uart_hex(s->result);
    uart(" depth=");
    uart_hex(s->depth);
    uart(" counter=");
    uart_hex(s->counter);
    uart("\n");
}

static void report(void)
{
    interrupts(0);
    for (uint32_t i = 0; i < irq_count; ++i) print_sample(&samples[i]);
    uart("OS126 OWN TG0_T0=");
    uart_hex(irq_count);
    uart(" ACK=");
    uart_hex(ack_count);
    uart(" DEFERRED=");
    uart_hex(deferred);
    uart("\n");
}

static _Noreturn void reject_run(const char *why)
{
    report();
    fail(why);
}

static void context(int rc, uint32_t id, uint32_t n, uint32_t returned)
{
    if (rc == 1 && irq_count == 1 && !(TIMER(0x78) & 1)) reject_run("PERIOD");
    if (irq_count != returned || running != id || !resumed[id - 1] ||
        progress[id - 1] - samples[n - 1].iterations > 1)
        reject_run("RESUME");
    guards();
    if (rc == 3) reject_run(id == 1 ? "CONTEXT LOW A13" : "CONTEXT HIGH A13");
    if (rc) reject_run("CONTEXT");
}

static _Noreturn void low_task(void)
{
    volatile uint32_t local = 0x11223344;
    uint32_t sp = stack_pointer();
    for (uint32_t n = 1; ;) {
        uint32_t prior = enter();
        if (prior || irq_count != n || running != 1 || local != 0x11223344 ||
            sp != stack_pointer() || checked(fn_dispatch()) != 1 ||
            checked(fn_wakes(2)) != (int32_t)(2 * (n / CYCLE) + (n % CYCLE != 1))) reject_run("LOW");
        /* After timeout the late ISR message and task message must
         * survive in FIFO order. A direct delivery must leave no copy. */
        if (n % CYCLE == 3 && !((n / CYCLE) & 1) &&
            (checked(fn_wait(1, 0)) != (int32_t)(11 + n / CYCLE) ||
             checked(fn_wait(1, 0)) != (int32_t)(22 + n / CYCLE)))
            reject_run("FIFO");
        if (checked(fn_wait(1, 0)) != -1 || checked(fn_depth()) != 0) reject_run("EMPTY");
        if (n == TICKS) {
            if (ack_count != TICKS || deferred != ROUNDS || (TIMER(0) & BIT(31)))
                reject_run("COUNTS");
            leave(prior);
            report();
            uart("OS126 OWN CONTEXT=OK FIFO=OK RACES=OK\nOS126 OWN PASS\n");
            for (;;) __asm__ volatile("nop");
        }
        resumed[0] = 0;
        leave(prior);
        /* Tick 4 of each cycle returns to this same low frame. */
        uint32_t returned = n + (n % CYCLE == 3 ? 1 : 2);
        int rc = low_spin(&progress[0], &resumed[0], TAG(n + 1));
        context(rc, 1, n + 1, returned);
        n = returned;
    }
}

/* Provoke an alarm inside a real two-level queue transaction. Hold a
 * temporary message across the inner unlock, then consume it and publish
 * the wait. Only the outer PS restore may expose the completed state. */
static void wait_pending(uint32_t round)
{
    uint32_t outer = enter();
    uint32_t inner = enter();
    if (outer || inner != 2 || lock_depth != 2 || irq_count != CYCLE * round ||
        checked(fn_send(99, 0)) != 0) reject_run("NEST");
    if (!round) timer_start();
    uint32_t budget = 0x100000;
    while (!(TIMER(0x78) & 1) && --budget) {}
    if (!budget || !(TIMER(0x74) & 1) || irq_count != CYCLE * round) reject_run("PENDING");
#ifdef OS126_BREAK_CRITICAL
    leave(outer);
#else
    leave(inner);
#endif
    if (ps_read() != 2 || lock_depth != 1 || irq_count != CYCLE * round ||
        !(TIMER(0x78) & 1) || checked(fn_wait(2, 0)) != 99 ||
        checked(fn_wait(2, 2)) != -2 || checked(fn_depth()) != 0)
        reject_run("CRITICAL");
    ++deferred;
    leave(outer);
    if (!irq_count && (TIMER(0x74) & TIMER(0x78) & 1)) {
        uart("OS126 OWN PENDING=1 COUNT=0\n");
        fail("IRQ");
    }
}

static _Noreturn void high_task(void)
{
    volatile uint32_t local = 0x55667788;
    uint32_t sp = stack_pointer();
    for (uint32_t round = 0; round < ROUNDS; ++round) {
        wait_pending(round);
        uint32_t prior = enter();
        uint32_t n = CYCLE * round + 2;
        if (prior || running != 2 || irq_count != n || local != 0x55667788 ||
            sp != stack_pointer() || checked(fn_wakes(2)) != (int32_t)(2 * round + 1))
            reject_run("HIGH");
        if (round & 1) {
            if (checked(fn_result(2)) != (int32_t)(11 + round) || checked(fn_depth()) != 0)
                reject_run("RACE");
        } else {
            if (checked(fn_result(2)) != -3 || checked(fn_depth()) != 1)
                reject_run("RACE");
            if (checked(fn_send(22 + round, 0)) != 0 || checked(fn_send(33, 0)) != -1)
                reject_run("FULL");
        }
        /* This diagnostic parks in the register probe until the next
         * interrupt exit. There is no task-side software yield. */
        if (checked(fn_sleep(2, 3)) != -2) reject_run("SLEEP");
        resumed[1] = 0;
        leave(prior);
        int rc = high_spin(&progress[1], &resumed[1], TAG(n + 1));
        context(rc, 2, n + 1, n + 3);
        prior = enter();
        if (checked(fn_result(2)) != -3 || checked(fn_depth()) != 0 ||
            checked(fn_wakes(2)) != (int32_t)(2 * round + 2)) reject_run("EXPIRY");
        leave(prior);
    }
    reject_run("HIGH END");
}

_Noreturn void os126_run(void)
{
    *irq_stack_bottom = GUARD;
    for (int i = 0; i < 2; ++i) {
        stacks[i].guard = GUARD;
        Frame *f = &stacks[i].initial;  /* BSS was cleared at reset */
        f->a[1] = (uint32_t)(&stacks[i] + 1);
        f->pc = (uint32_t)(i ? high_task : low_task);
        frames[i] = f;
    }
    if (checked(fn_reset(65534)) != 0)
        fail("INIT");
    os126_launch(dispatch_frame());
}
