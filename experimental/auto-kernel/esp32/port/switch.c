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
static volatile uint32_t running, irq_count, progress[2], high_ran;
volatile uint32_t resumed;
extern uint32_t irq_stack_bottom[], irq_stack_top[];
extern char low_spin_begin[], low_spin_end[], high_spin_begin[], high_spin_end[];
extern int low_spin(volatile uint32_t *, uint32_t);
extern int high_spin(volatile uint32_t *, uint32_t);
extern _Noreturn void os126_launch(Frame *first);

typedef struct {
    uint32_t pc, sp, isr_sp, from, to, iterations;
} Sample;
static volatile Sample samples[2];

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

/* Called on the dedicated interrupt stack with INTLEVEL=2. Save evidence
 * before touching the interrupted stack again. No UART in the normal ISR. */
Frame *os126_on_timer(Frame *frame)
{
    uint32_t id = running;
    uint32_t isr_sp = stack_pointer();
    if (!(TIMER(0x78) & 1) || irq_count >= 2 || id < 1 || id > 2) fail("IRQ SOURCE");
    TIMER(0x7c) = 1;
    TIMER(0) = 0;
    __asm__ volatile("memw" ::: "memory");
    if ((TIMER(0x74) | TIMER(0x78)) & 1) fail("IRQ ACK");

    guards();
    Stack *stack = &stacks[id - 1];
    if ((uint32_t)frame < (uint32_t)stack + 16 || (uint32_t)(frame + 1) > (uint32_t)(stack + 1) ||
        frame->a[1] != (uint32_t)(frame + 1) || ((frame->a[1] | isr_sp) & 15) ||
        isr_sp <= (uint32_t)irq_stack_bottom || isr_sp > (uint32_t)irq_stack_top)
        fail("STACK");
    uint32_t begin = (uint32_t)(id == 1 ? low_spin_begin : high_spin_begin);
    uint32_t end = (uint32_t)(id == 1 ? low_spin_end : high_spin_end);
    uint32_t tag = id == 1 ? 9 : 23;
    if (frame->pc < begin || frame->pc >= end || progress[id - 1] <= 1 ||
        frame->sar != tag || frame->scompare1 != tag || frame->lcount != tag ||
        frame->lbeg != tag + 32 || frame->lend != tag + 64 ||
        frame->a[13] != tag + 13 || frame->ps != 0)
        fail("INTERRUPTED FRAME");

    frames[id - 1] = frame;
    volatile Sample *s = &samples[irq_count];
    s->pc = frame->pc;
    s->sp = frame->a[1];
    s->isr_sp = isr_sp;
    s->from = id;
    s->iterations = progress[id - 1];
    if (checked(fn_tick()) != (int32_t)irq_count) fail("TICK");
    if (irq_count == 0 && checked(fn_send(11, 2)) != 0) fail("ISR SEND");
    Frame *next = dispatch_frame();
    s->to = running;
    ++irq_count;
    if (irq_count == 2) {
        resumed = 1;
#ifdef OS126_BREAK_FRAME
        next->a[13] ^= 1;  /* negative control: damage a saved, live value */
#endif
    }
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
    uart("\n");
}

static _Noreturn void low_task(void)
{
    volatile uint32_t local = 0x11223344;
    uint32_t sp = stack_pointer();
    if (running != 1 || irq_count || high_ran) fail("LOW START");
    int rc = low_spin(&progress[0], timer_arm());
    interrupts(0);
    if (!irq_count && (TIMER(0x74) & TIMER(0x78) & 1)) {
        uart("OS126 OWN PENDING=1 COUNT=0\n");
        TIMER(0x7c) = 1;
        fail("IRQ");
    }
    if (irq_count != 2 || !high_ran || running != 1 || !resumed) fail("ORDER");
    print_sample(&samples[0]);
    print_sample(&samples[1]);
    /* Depending on EPC2, the interrupted iteration can finish one
     * outstanding store or branch back once with the old flag. */
    if (rc || local != 0x11223344 || sp != stack_pointer() ||
        progress[0] - samples[0].iterations > 1) fail("CONTEXT");
    guards();
    if (checked(fn_wait(1, 0)) != 11 || checked(fn_wait(1, 0)) != 22 ||
        checked(fn_wait(1, 0)) != -1 || checked(fn_depth()) != 0 ||
        checked(fn_wakes(2)) != 1 || checked(fn_dispatch()) != 1)
        fail("FIFO");
    uart("OS126 OWN TG0_T0=2 ACK=2 DISPATCH=1,2,1 CONTEXT=OK FIFO=11,22,empty\n");
    uart("OS126 OWN PASS\n");
    for (;;) __asm__ volatile("nop");
}

static _Noreturn void high_task(void)
{
    if (running != 2 || irq_count != 1 || samples[0].iterations != progress[0] ||
        checked(fn_result(2)) != -3 || checked(fn_wakes(2)) != 1)
        fail("HIGH START");
    if (checked(fn_depth()) != 1 || checked(fn_send(22, 0)) != 0 ||
        checked(fn_send(33, 0)) != -1) fail("HIGH QUEUE");
    high_ran = 1;
    /* Park until the next scheduling interrupt. The second tick must still
     * leave us blocked, so dispatch must restore the suspended low frame. */
    if (checked(fn_sleep(2, 2)) != -2) fail("HIGH SLEEP");
    high_spin(&progress[1], timer_arm());
    fail("HIGH RESUMED");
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
    if (checked(fn_reset(65535)) != 0 || checked(fn_wait(2, 1)) != -2)
        fail("INIT");
    os126_launch(dispatch_frame());
}
