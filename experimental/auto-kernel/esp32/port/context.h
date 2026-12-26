#pragma once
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

extern volatile uint32_t running, lock_depth, soft_count;
extern Frame *frames[2];
extern char yield_resume[];
extern char low_spin_begin[], low_spin_end[], high_spin_begin[], high_spin_end[];
extern char unlock_begin[], unlock_end[];
extern int low_spin(volatile uint32_t *, volatile uint32_t *, uint32_t);
extern int high_spin(volatile uint32_t *, volatile uint32_t *, uint32_t);

_Noreturn void low_task(void);
_Noreturn void high_task(void);
uint32_t enter(void);
void leave(uint32_t prior);
void guards(void);
int32_t checked(a2x_result r);
void check_stack(Frame *f, uint32_t id, uint32_t isr_sp);
Frame *dispatch_frame(void);
void observe_yield(uint32_t id, Frame *frame);
int os126_yield(uint32_t prior, uint32_t tag);

static inline uint32_t stack_pointer(void)
{
    uint32_t sp;
    __asm__ volatile("mov %0, a1" : "=a"(sp));
    return sp;
}
