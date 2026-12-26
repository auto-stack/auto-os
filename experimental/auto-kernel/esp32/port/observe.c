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

// Raw, statically allocated storage. Slot meanings belong to the Auto core.
// A failed access leaves data intact and latches a fault until the harness resets it.
enum { SLOT_COUNT = 32 };
static volatile int32_t slots[SLOT_COUNT];
volatile uint32_t port_fault;

int32_t port_load(int32_t slot, int32_t unused)
{
    (void)unused;
    if ((uint32_t)slot >= SLOT_COUNT) {
        port_fault = 1;
        return 0;
    }
    return slots[slot];
}

int32_t port_store(int32_t slot, int32_t value)
{
    if ((uint32_t)slot >= SLOT_COUNT) {
        port_fault = 1;
        return 0;
    }
    slots[slot] = value;
    return value;
}
