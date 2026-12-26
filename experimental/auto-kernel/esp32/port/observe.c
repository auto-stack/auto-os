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
