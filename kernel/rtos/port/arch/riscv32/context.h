#pragma once
#include <stddef.h>
#include "../kernel.h"
#include "machine.h"

/* RV32 integer context saved on the task's own stack. Shared with entry.S.
 * x[0] is reserved (0), x[1]=ra, x[2]=sp, x[10]=a0, x[19]=s3 (tag reg). */
typedef struct {
    uint32_t x[32];
    uint32_t mepc;
    uint32_t mstatus;
    uint32_t pad[2];
} Frame;
_Static_assert(sizeof(Frame) == 144 && offsetof(Frame, mepc) == 128 &&
               offsetof(Frame, mstatus) == 132, "entry.S RV32 frame");

/* Initial mstatus for M-mode tasks: MPP=3 (Machine), MPIE=1, FS=0 (no FPU). */
#define RV32_TASK_MSTATUS ((3u << 11) | (1u << 7))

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
    __asm__ volatile("mv %0, sp" : "=r"(sp));
    return sp;
}
