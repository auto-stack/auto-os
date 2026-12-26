#include "context.h"

typedef struct {
    volatile uint32_t guard;
    uint32_t words[991];
    Frame initial;
} Stack;
_Static_assert(sizeof(Stack) == 4096, "task stack");
#define GUARD 0xace12655u
static _Alignas(16) Stack stacks[2];
Frame *frames[2];
volatile uint32_t running, lock_depth, soft_count;
extern uint32_t irq_stack_bottom[], irq_stack_top[];
extern _Noreturn void os126_launch(Frame *first);

uint32_t enter(void)
{
    uint32_t prior = lock_irq();
    ++lock_depth;
    return prior;
}

void leave(uint32_t prior)
{
    if (!lock_depth || ps_read() != 2) fail("LOCK");
    --lock_depth;
    unlock_irq(prior);
}

void guards(void)
{
    if (stacks[0].guard != GUARD || stacks[1].guard != GUARD ||
        *(volatile uint32_t *)irq_stack_bottom != GUARD) fail("GUARD");
}

int32_t checked(a2x_result r)
{
    if (r.trap || port_fault) fail("KERNEL");
    return r.value;
}

/* A frame address is a port resource. Only Auto selects the next task. */
Frame *dispatch_frame(void)
{
    int32_t next = checked(fn_dispatch());
    if (next < 1 || next > 2) fail("DISPATCH");
    running = next;
    return frames[next - 1];
}

void check_stack(Frame *f, uint32_t id, uint32_t isr_sp)
{
    if (id < 1 || id > 2) fail("TASK ID");
    guards();
    Stack *stack = &stacks[id - 1];
    if ((uint32_t)f < (uint32_t)stack + 16 || (uint32_t)(f + 1) > (uint32_t)(stack + 1) ||
        f->a[1] != (uint32_t)(f + 1) || ((f->a[1] | isr_sp) & 15) ||
        isr_sp <= (uint32_t)irq_stack_bottom || isr_sp > (uint32_t)irq_stack_top || f->ps != 0)
        fail("STACK");
}

Frame *os126_on_yield(Frame *frame)
{
    uint32_t id = running;
    if (ps_read() != 2 || lock_depth != 1 || frame->pc != (uint32_t)yield_resume ||
        frame->a[13] != frame->a[3]) fail("YIELD LOCK");
    check_stack(frame, id, stack_pointer());
    frames[id - 1] = frame;
    --lock_depth;
    Frame *next = dispatch_frame();
    if (running == id) fail("YIELD TARGET");
    observe_yield(id, frame);
    ++soft_count;
    return next;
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
