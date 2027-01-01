/* Static 512-word (2048 B) backing store for AutoOS v2 Microkernel (core/kernel_v2.at).
 * Strictly freestanding C11, zero dynamic allocation, bounded access with fault latch. */
#include "observe.h"
#include <stdint.h>

volatile int32_t last_id, last_priority;
volatile uint32_t observations;

int32_t port_observe(int32_t id, int32_t priority)
{
    last_id = id;
    last_priority = priority;
    ++observations;
    return id;
}

enum { SLOT_COUNT_V2 = 512 };
static volatile int32_t slots_v2[SLOT_COUNT_V2];
volatile uint32_t port_fault;

int32_t port_load(int32_t slot, int32_t unused)
{
    (void)unused;
    if ((uint32_t)slot >= SLOT_COUNT_V2) {
        port_fault = 1u;
        return 0;
    }
    return slots_v2[slot];
}

int32_t port_store(int32_t slot, int32_t value)
{
    if ((uint32_t)slot >= SLOT_COUNT_V2) {
        port_fault = 1u;
        return 0;
    }
    slots_v2[slot] = value;
    return value;
}
