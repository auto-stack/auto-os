#include <stddef.h>
#if !defined(__XTENSA__) && !defined(__riscv)
#include <stdio.h>
#endif
#include "a2x_c_runtime.h"
#include "observe.h"

/* Private ABI of this generated library, not an Auto public export ABI. */
extern a2x_result fn_choose(int32_t low, int32_t high);
_Static_assert(sizeof(int32_t) == 4 && sizeof(a2x_trap_code) == 4, "OS126 lane width");
_Static_assert(sizeof(a2x_result) == 8 && _Alignof(a2x_result) == 4, "OS126 result layout");
_Static_assert(offsetof(a2x_result, value) == 0 && offsetof(a2x_result, trap) == 4,
               "OS126 result field order");

static const struct { int32_t a, b, id, priority; } checks[] = {
    {3, 7, 2, 7}, {8, 2, 1, 8}, {0, 0, 1, 0},
    {-2, -1, -1, -1}, {-1, -2, -1, -1}, {INT32_MIN, INT32_MAX, 2, INT32_MAX}
};

static int32_t ready[2] = {2, 4};
static volatile unsigned trace;

static void task1(void) { trace = (trace << 4) | 1; ready[0] = -1; }
static void task2(void) { trace = (trace << 4) | 2; ready[1] = -1; }

/* Finite boot scheduler. Only the generated Auto function ranks tasks.
 * No independent stacks/context switch or preemption in this probe. */
int os126_schedule(void)
{
    for (unsigned i = 0; i < sizeof checks / sizeof *checks; ++i) {
        a2x_result r = fn_choose(checks[i].a, checks[i].b);
        if (r.trap || r.value != checks[i].id || last_id != r.value ||
            last_priority != checks[i].priority || observations != i + 1)
            return (int)i + 1;
    }
    for (unsigned i = 0; i < 3; ++i) {
        a2x_result r = fn_choose(ready[0], ready[1]);
        if (r.trap || observations != 7 + i || last_id != r.value) return 7;
        switch (r.value) {
        case 1: task1(); break;
        case 2: task2(); break;
        case -1: return i == 2 && trace == 0x21 && last_priority == -1 ? 0 : 8;
        default: return 9;
        }
    }
    return 10;
}

#if !defined(__XTENSA__) && !defined(__riscv)
int main(void)
{
    int rc = os126_schedule();
    if (!rc) puts("OS126 HOST ABI=6 DISPATCH=2,1,idle");
    return rc;
}
#endif
