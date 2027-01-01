/* AutoOS v2 Microkernel Bare-Metal 4-Task RV32 Preemptive Runtime & Verification.
 *
 * Links ONLY: entry.o + v2_baremetal.o + observe_v2.o + generated.o (-nostdlib).
 * Zero FreeRTOS, zero libc, zero ROM calls!
 *
 * Runs 4 concurrent bare-metal RISC-V tasks with 4 independent guarded stacks,
 * real TG0/T0 hardware timer interrupts calling fn_k2_tick(), real software timer
 * auto-posting into IPC Queue 0, real synchronous os126_yield() blocking, and
 * real Priority Inheritance Protocol (PIP) under hardware preemption! */
#include <stddef.h>
#include <stdint.h>
#include "machine.h"
#include "kernel_v2.h"

typedef struct {
    uint32_t x[32];
    uint32_t mepc;
    uint32_t mstatus;
    uint32_t pad[2];
} Frame;
_Static_assert(sizeof(Frame) == 144 && offsetof(Frame, mepc) == 128 &&
               offsetof(Frame, mstatus) == 132, "entry.S RV32 frame");

#define RV32_TASK_MSTATUS ((3u << 11) | (1u << 7))
#define GUARD_WORD        0xace12655u
#define NUM_TASKS         4u
#define TICK_PERIOD       20000u  /* TG0/T0 counts per logical tick under divider 40 */

typedef struct {
    volatile uint32_t guard;
    uint32_t words[987];
    Frame initial;
} Stack;
_Static_assert(sizeof(Stack) == 4096, "4 KiB task stack");

extern uint32_t bss_start[], bss_end[];
extern uint32_t irq_stack_bottom[], irq_stack_top[];
extern char yield_resume[];
extern _Noreturn void os126_launch(Frame *first);
extern int os126_yield(uint32_t prior, uint32_t tag);

static _Alignas(16) Stack stacks[NUM_TASKS];
static Frame *frames[NUM_TASKS];
static volatile uint32_t running = 0;
static volatile uint32_t lock_depth = 0;
static volatile uint32_t irq_count = 0;
static volatile uint32_t yield_count = 0;
static volatile uint32_t timer_armed = 0;
static uint64_t next_alarm = TICK_PERIOD;

/* Scenario verification markers across all 4 tasks */
static volatile uint32_t low_got_mtx = 0;
static volatile uint32_t low_saw_pip = 0;
static volatile uint32_t pip_beat_mid = 0;
static volatile uint32_t mid_ran = 0;
static volatile uint32_t high_done_mtx = 0;
static volatile uint32_t sem_worker_done = 0;
static volatile uint32_t high_second_tmr = 0;
static volatile int32_t g_foreign_fault = 0;

void ace_foreign_fail(int32_t status)
{
    g_foreign_fault = status ? status : -99;
    fail("FOREIGN");
}

static void put(char ch)
{
    while (((UART_STAT >> 16) & 0xffu) >= 120u) {}
    UART_FIFO = (unsigned char)ch;
}

void uart(const char *s)
{
    while (*s) put(*s++);
}

static void uart_dec(uint32_t v)
{
    char buf[12];
    int n = 0;
    if (v == 0u) {
        put('0');
        return;
    }
    while (v > 0u) {
        buf[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n > 0) put(buf[--n]);
}

void uart_hex(uint32_t value)
{
    for (int i = 28; i >= 0; i -= 4) put("0123456789abcdef"[(value >> i) & 15]);
}

void interrupts_off(void)
{
    lock_irq();
    soc_irq_disable_all();
    io_barrier();
}

_Noreturn void fail(const char *reason)
{
    uint32_t ld = lock_depth;
    uint32_t thr = REG(OS126_THR_ADDR);
    uint32_t ms = mstatus_read();
    interrupts_off();
    uart("OS126 V2_RV32 FAIL ");
    uart(reason);
    uart(" tid="); uart_dec(running);
    uart(" ld="); uart_dec(ld);
    uart(" irq="); uart_dec(irq_count);
    uart(" yld="); uart_dec(yield_count);
    uart(" thr="); uart_hex(thr);
    uart(" ms="); uart_hex(ms);
    uart("\n");
    for (;;) __asm__ volatile("nop");
}

static int32_t chk(a2x_result r)
{
    if (r.trap != A2X_TRAP_NONE || port_fault != 0u || g_foreign_fault != 0) {
        fail("K2_TRAP");
    }
    return r.value;
}

static void check_guards(void)
{
    for (uint32_t i = 0; i < NUM_TASKS; ++i) {
        if (stacks[i].guard != GUARD_WORD) fail("TASK_GUARD");
    }
    if (*(volatile uint32_t *)irq_stack_bottom != GUARD_WORD) fail("IRQ_GUARD");
}

static uint32_t enter(void)
{
    uint32_t prior = lock_irq();
    ++lock_depth;
    return prior;
}

static void leave(uint32_t prior)
{
    if (!lock_depth || !irq_locked()) fail("LOCK");
    --lock_depth;
    unlock_irq(prior);
}

static Frame *dispatch_next(void)
{
    int32_t tid = chk(fn_k2_dispatch());
    if (tid < 1 || tid > (int32_t)NUM_TASKS) fail("DISPATCH");
    running = (uint32_t)tid;
    return frames[tid - 1];
}

static void yield_locked(uint32_t prior)
{
    uint32_t id = running;
    uint32_t tag = 0x56320000u | (id << 8) | (yield_count & 0xffu);
    if (prior || lock_depth != 1 || !irq_locked()) fail("YIELD_STATE");
    if (os126_yield(prior, tag) != 0) fail("YIELD_FRAME");
    if (running != id || irq_locked() || lock_depth != 0u) fail("YIELD_RET");
    check_guards();
}

void timer_start(uint32_t mode, uint64_t origin, uint64_t alarm)
{
    soc_tg0_clk_enable();
    TIMER(0) = 40u << 13;
    TIMER(0) |= BIT(12);
    TIMER(0x1c) = (uint32_t)(origin >> 32);
    TIMER(0x18) = (uint32_t)origin;
    TIMER(0x20) = 1;
    TIMER(0x10) = (uint32_t)alarm;
    TIMER(0x14) = (uint32_t)(alarm >> 32);
    TIMER(0x7c) = 1;
    TIMER(0x70) = 1;
    soc_irq_route_tg0(1);
    TIMER(0) = mode | ALARM;
    io_barrier();
}

Frame *os126_on_yield(Frame *frame)
{
    uint32_t id = running;
    if (id < 1 || id > NUM_TASKS || !irq_locked() || lock_depth != 1) fail("ON_YIELD");
    check_guards();
    frames[id - 1] = frame;
    --lock_depth;
    ++yield_count;
    return dispatch_next();
}

Frame *os126_on_timer(Frame *frame)
{
    uint32_t id = running;
    if (id < 1 || id > NUM_TASKS || lock_depth != 0u || !irq_locked()) fail("ON_TIMER");
    check_guards();
    frames[id - 1] = frame;

    /* Ack TG0/T0 hardware alarm */
    TIMER(0x7c) = 1;
    io_barrier();
    ++irq_count;

    /* Drive AutoOS v2 microkernel 1-tick step (fires software timers + wakes sleepers!) */
    (void)chk(fn_k2_tick());

    if (timer_armed && irq_count < 24u) {
        next_alarm += TICK_PERIOD;
        TIMER(0x14) = (uint32_t)(next_alarm >> 32);
        TIMER(0x10) = (uint32_t)next_alarm;
        TIMER(0) = FREE_RUNNING | ALARM;
    } else {
        TIMER(0) = 0;
    }
    return dispatch_next();
}

/* ==================== 4 Concurrent Bare-Metal RV32 Tasks ==================== */

/* Task 4 (tid=4, prio=24, High):
 * Waits on Q0 (fed by periodic Software Timer 0), contends on MTX0 held by Task 1
 * -> triggers real PIP boost (Task 1 prio 4 -> 24), then wakes Task 3 via SEM0! */
static _Noreturn void task4_high(void)
{
    /* Wait for Software Timer 0 first periodic fire (payload 401 into Q0 at tick +2) */
    uint32_t p = enter();
    if (chk(fn_k2_q_recv(4, 0, 20)) == -2) {
        yield_locked(p);
    } else {
        leave(p);
    }
    p = enter();
    int32_t msg1 = chk(fn_k2_task_result(4));
    if (msg1 != 401 || !low_got_mtx) fail("T4_MSG1");

    /* Contend on MTX0 held by Task 1 -> MUST boost Task 1 from prio 4 to 24 (PIP)! */
    int32_t lrc = chk(fn_k2_mtx_lock(4, 0, 20));
    if (lrc != -2) fail("T4_MTX_BLOCK");
    if (chk(fn_k2_task_prio(1)) != 24 || chk(fn_k2_pi_boosts()) != 1) fail("T4_PIP_BOOST");
    yield_locked(p);

    /* Resumed as new owner of MTX0 after boosted Task 1 unlocked it! */
    p = enter();
    if (chk(fn_k2_mtx_owner(0)) != 4 || !low_saw_pip || !pip_beat_mid) fail("T4_MTX_OWN");
    if (chk(fn_k2_mtx_unlock(4, 0)) != 0) fail("T4_MTX_UNLK");
    high_done_mtx = 1;
    /* Wake Task 3 (prio 18) via Counting Semaphore 0! */
    if (chk(fn_k2_sem_give(0)) != 0) fail("T4_SEM_GIVE");

    /* Wait for second Software Timer 0 periodic fire (401 at tick +4) to verify auto-reload! */
    if (chk(fn_k2_q_recv(4, 0, 20)) == -2) {
        yield_locked(p);
    } else {
        leave(p);
    }
    p = enter();
    if (chk(fn_k2_task_result(4)) != 401) fail("T4_MSG2");
    high_second_tmr = 1;
    /* Sleep so Task 2 can run final assertions & emit PASS */
    if (chk(fn_k2_sleep(4, 100)) == -2) yield_locked(p);
    fail("T4_END");
}

/* Task 3 (tid=3, prio=18, Timer/Semaphore Worker):
 * Blocks on SEM0 until Task 4 releases MTX0 and gives SEM0, then sends 303 to Q1! */
static _Noreturn void task3_sem_worker(void)
{
    uint32_t p = enter();
    if (chk(fn_k2_sem_take(3, 0, 50)) == -2) {
        yield_locked(p);
    } else {
        leave(p);
    }
    p = enter();
    if (!high_done_mtx) fail("T3_ORDER");
    if (chk(fn_k2_q_send(1, 303, 0)) != 0) fail("T3_Q1_SEND");
    sem_worker_done = 1;
    if (chk(fn_k2_sleep(3, 100)) == -2) yield_locked(p);
    fail("T3_END");
}

/* Task 2 (tid=2, prio=12, Medium Contender):
 * Sleeps 2 ticks (wakes at exact same tick as Task 4!), MUST NOT preempt boosted Task 1!
 * Runs only after Task 1, Task 4, and Task 3 complete, verifies Q1=303 and prints PASS! */
static _Noreturn void task2_medium(void)
{
    uint32_t p = enter();
    if (chk(fn_k2_sleep(2, 2)) == -2) {
        yield_locked(p);
    } else {
        leave(p);
    }

    /* By the time Task 2 runs, boosted Task 1 MUST already have finished & unlocked MTX0! */
    mid_ran = 1;
    p = enter();
    if (!low_saw_pip || !pip_beat_mid || !high_done_mtx || !sem_worker_done) fail("T2_INVERSION");
    int32_t q1_val = chk(fn_k2_q_recv(2, 1, 0));
    if (q1_val != 303) fail("T2_Q1_VAL");
    leave(p);

    /* Wait until Task 4 observes the 2nd periodic software timer fire */
    while (!high_second_tmr) {
        __asm__ volatile("nop");
    }

    interrupts_off();
    timer_armed = 0;
    TIMER(0) = 0;
    check_guards();

    uart("OS126 V2_RV32 PASS tasks=4 irq=");
    uart_dec(irq_count);
    uart(" yield=");
    uart_dec(yield_count);
    uart(" sw=");
    uart_dec((uint32_t)chk(fn_k2_switches()));
    uart(" pip_boosts=");
    uart_dec((uint32_t)chk(fn_k2_pi_boosts()));
    uart(" pip_beat_mid=");
    uart_dec(pip_beat_mid);
    uart(" tmr_fires=");
    uart_dec((uint32_t)chk(fn_k2_timer_fires()));
    uart(" clock=");
    uart_dec((uint32_t)chk(fn_k2_clock()));
    uart(" q1=");
    uart_dec((uint32_t)q1_val);
    uart(" guards=ok\n");
    for (;;) __asm__ volatile("nop");
}

/* Task 1 (tid=1, prio=4, Low Mutex Holder + Idle Spin):
 * Acquires MTX0, starts real TG0/T0 hardware timer, gets preempted by Task 4 at tick +2,
 * resumes IMMEDIATELY under PIP boost (prio 24 > Task 2 prio 12!), unlocks MTX0 -> yields to Task 4! */
static _Noreturn void task1_low(void)
{
    uint32_t p = enter();
    if (chk(fn_k2_mtx_lock(1, 0, 0)) != 0) fail("T1_MTX");
    low_got_mtx = 1;
    timer_armed = 1;
    next_alarm = TICK_PERIOD;
    leave(p);

    /* Start TG0/T0 outside the threshold-masked critical section (soc_irq_route_tg0 unmasks THR). */
    timer_start(FREE_RUNNING, 0, next_alarm);

    /* Spin until real hardware TG0/T0 IRQ preempts us -> Task 4 contends on MTX0 -> boosts us to prio 24! */
    for (uint32_t spin = 0; spin < 2000000u; ++spin) {
        p = enter();
        int32_t cur_p = chk(fn_k2_task_prio(1));
        if (cur_p == 24) {
            low_saw_pip = 1;
            pip_beat_mid = (mid_ran == 0u) ? 1u : 0u;
            /* Unlock MTX0 -> restores our prio 24 -> 4 and wakes Task 4 (prio 24)! */
            if (chk(fn_k2_mtx_unlock(1, 0)) != 0) fail("T1_UNLK");
            if (chk(fn_k2_task_prio(1)) != 4) fail("T1_PRIO_RESTORE");
            yield_locked(p);
            break;
        }
        leave(p);
        __asm__ volatile("nop");
    }
    if (!low_saw_pip) fail("T1_NO_PIP");

    /* Stay ready as lowest-priority idle task so dispatch always has a runnable task */
    for (;;) __asm__ volatile("nop");
}

static void init_task_frame(uint32_t idx, void (*entry_fn)(void))
{
    stacks[idx].guard = GUARD_WORD;
    Frame *f = &stacks[idx].initial;
    for (int r = 0; r < 32; ++r) f->x[r] = 0;
    f->x[2] = (uint32_t)(&stacks[idx] + 1);
    f->mepc = (uint32_t)entry_fn;
    f->mstatus = RV32_TASK_MSTATUS;
    frames[idx] = f;
}

_Noreturn void os126_boot(void)
{
    for (volatile uint32_t *p = bss_start; p < bss_end; ++p) *p = 0;
    soc_irq_disable_all();
    REG(OS126_THR_ADDR) = OS126_THR_UNMASKED;
    REG(OS126_WDT_WPROT) = WDT_WKEY;
    REG(OS126_WDT_CFG0) &= ~BIT(31);
    REG(OS126_WDT_WPROT) = 0;

    uart("OS126 V2_RV32 BOOT CHIP=" OS126_CHIP_NAME " ARCH=riscv32 TASKS=4\n");

    *irq_stack_bottom = GUARD_WORD;
    init_task_frame(0, task1_low);
    init_task_frame(1, task2_medium);
    init_task_frame(2, task3_sem_worker);
    init_task_frame(3, task4_high);

    /* Initialize AutoOS v2 Microkernel right before 16-bit 65535 -> 0 wrap! */
    if (chk(fn_k2_reset(65534)) != 0) fail("RESET");
    if (chk(fn_k2_task_create(1, 4)) != 1) fail("C1");
    if (chk(fn_k2_task_create(2, 12)) != 2) fail("C2");
    if (chk(fn_k2_task_create(3, 18)) != 3) fail("C3");
    if (chk(fn_k2_task_create(4, 24)) != 4) fail("C4");

    if (chk(fn_k2_q_init(0, 8)) != 0) fail("Q0");
    if (chk(fn_k2_q_init(1, 8)) != 0) fail("Q1");
    if (chk(fn_k2_sem_init(0, 0, 4)) != 0) fail("SEM0");
    if (chk(fn_k2_mtx_init(0)) != 0) fail("MTX0");
    /* Software Timer 0: every 2 ticks, periodic, auto-posts 401 into Q0! */
    if (chk(fn_k2_tmr_start(0, 2, 1, 0, 401)) != 0) fail("TMR0");

    os126_launch(dispatch_next());
}
